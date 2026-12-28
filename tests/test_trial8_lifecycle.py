"""Run lifecycle regressions reproduced by Trial 8."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.mcp_compute import VerifyPhysicsInput, register_compute_tools
from lemmata_cli.mcp_verify import register_verify_tools
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ConventionLock,
    RunCard,
    RunProgress,
    VerificationContract,
    load_workspace_receipts,
    save_conventions,
)
from lemmata_runs import LemmataRunStore
from lemmata_verify import PhysicsVerificationGate


def _resolve_lemmata_cli() -> str:
    candidate = Path(sys.executable).resolve().parent / "lemmata"
    if candidate.is_file():
        return str(candidate)
    found = shutil.which("lemmata")
    assert found is not None, "lemmata CLI executable not found"
    return found


class _MCP:
    def __init__(self, workspace: Path) -> None:
        self.tools: dict[str, Any] = {}
        register_compute_tools(self, workspace, cluster_configured=False)
        register_verify_tools(self, workspace)

    def tool(self) -> Any:
        def register(tool: Any) -> Any:
            self.tools[tool.__name__] = tool
            return tool

        return register


@pytest.fixture
def sweep(tmp_path: Path) -> Path:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz"),
        tmp_path / "lemmata" / "conventions.yaml",
    )
    script = tmp_path / "sweep.py"
    script.write_text("print('1/2')\n", encoding="utf-8")
    return script


def _sidecar(root: Path, run_id: str) -> Path:
    return root / ".lemmata" / "progress" / f"{run_id}.json"


def _write_sidecar(root: Path, run_id: str, progress: RunProgress) -> None:
    path = _sidecar(root, run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"run_id": run_id, **progress.model_dump()}), encoding="utf-8")


@pytest.mark.unit
@pytest.mark.skipif(not hasattr(signal, "SIGHUP"), reason="POSIX signal")
def test_sighup_finalizes_tracker_and_preserves_live_status_until_exit(tmp_path: Path) -> None:
    script = tmp_path / "sleep.py"
    script.write_text(
        "import time\nfrom pathlib import Path\nPath('ready').touch()\ntime.sleep(60)\n",
        encoding="utf-8",
    )
    with subprocess.Popen(
        [_resolve_lemmata_cli(), "track", "run-live", "--study", "Sweep", "--", script.name],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as wrapper:
        try:
            deadline = time.monotonic() + 5
            while not (tmp_path / "ready").exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert (tmp_path / "ready").exists()
            assert WorkbenchService(tmp_path).get_studies_progress()["has_active_runs"]
            wrapper.send_signal(signal.SIGHUP)
            assert wrapper.wait(timeout=5) == 128 + signal.SIGHUP
        finally:
            if wrapper.poll() is None:
                wrapper.terminate()
                wrapper.wait(timeout=5)

    progress = json.loads(_sidecar(tmp_path, "run-live").read_text(encoding="utf-8"))
    assert (progress["state"], progress["exit_code"], progress["pid"]) == (
        "failed",
        -signal.SIGHUP,
        None,
    )
    card = LemmataRunStore(tmp_path).get_run("run-live")
    assert card is not None
    assert card.status == "failed"
    assert card.runtime_seconds == progress["elapsed_seconds"]
    assert not WorkbenchService(tmp_path).get_studies_progress()["has_active_runs"]


@pytest.mark.unit
@pytest.mark.skipif(not hasattr(signal, "SIGHUP"), reason="POSIX signal")
@pytest.mark.parametrize("signame", ["SIGHUP", "SIGKILL"])
def test_interrupt_after_success_reconciles_run_duration(
    tmp_path: Path, sweep: Path, signame: str
) -> None:
    driver = tmp_path / "driver.py"
    driver.write_text(
        "import os, signal\n"
        "from lemmata_runs import track_run\n"
        "discover = track_run._discover_new_artifacts\n"
        "def interrupt(*args):\n"
        f"    os.kill(os.getpid(), signal.{signame})\n"
        "    return discover(*args)\n"
        "track_run._discover_new_artifacts = interrupt\n"
        f"raise SystemExit(track_run.run_tracked('run-done', [{sweep.name!r}], study='Sweep'))\n",
        encoding="utf-8",
    )
    proc = subprocess.run([sys.executable, str(driver)], cwd=tmp_path, timeout=10, check=False)
    assert proc.returncode == (0 if signame == "SIGHUP" else -signal.SIGKILL)
    progress = json.loads(_sidecar(tmp_path, "run-done").read_text(encoding="utf-8"))
    assert progress["state"] == "completed"

    service = WorkbenchService(tmp_path)
    before = service.list_studies(include_thumbnails=False)["studies"][0]
    assert before["successful_count"] == 1
    assert before["running_count"] == 0

    tools = _MCP(tmp_path).tools
    adopted = tools["log_study_run"](
        source_files=[sweep.name],
        verify=VerifyPhysicsInput(metrics={"value": 1.0}),
    )
    assert adopted["run_id"] == "run-done"
    assert adopted["verified"]
    card = LemmataRunStore(tmp_path).get_run("run-done")
    assert card is not None
    assert card.runtime_seconds == progress["elapsed_seconds"]
    assert card.progress is not None
    assert card.progress.elapsed_seconds == progress["elapsed_seconds"]


@pytest.mark.unit
def test_stale_retry_rolls_into_verified_study_without_hiding_live_run(
    tmp_path: Path, sweep: Path
) -> None:
    with subprocess.Popen([sys.executable, "-c", "pass"]) as finished:
        assert finished.wait() == 0
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-stale",
            name="sweep",
            source_files=[sweep.name],
            status="running",
            tags=["study:First Sweep", "track_run_wrapper"],
            started_at="2026-12-26T01:00:00+00:00",
        )
    )
    _write_sidecar(
        tmp_path, "run-stale", RunProgress(state="running", pid=finished.pid, elapsed_seconds=12.5)
    )

    store.log_run(
        RunCard(
            run_id="run-success",
            name="sweep",
            source_files=[sweep.name],
            tags=["study:Final Sweep"],
            started_at="2026-12-26T01:01:00+00:00",
        )
    )
    tools = _MCP(tmp_path).tools
    result = tools["log_study_run"](
        run_id="run-success",
        verify=VerifyPhysicsInput(metrics={"value": 1.0}),
    )
    assert result["verified"]

    store.log_run(
        RunCard(
            run_id="run-live",
            name="sweep",
            source_files=[sweep.name],
            status="running",
            tags=["study:Still Active", "track_run_wrapper"],
            started_at=datetime.now(UTC).isoformat(),
        )
    )
    _write_sidecar(tmp_path, "run-live", RunProgress(state="running", pid=os.getpid()))

    service = WorkbenchService(tmp_path)
    studies = service.list_studies(include_thumbnails=False)["studies"]
    assert [study["title"] for study in studies] == ["Still Active", "Final Sweep"]
    live, final = studies
    assert (live["running_count"], final["running_count"]) == (1, 0)
    assert final["overall_health"] == "pass"
    assert (
        final["successful_count"]
        == final["effective_run_count"]
        == final["superseded_failed_count"]
        == 1
    )
    assert service.get_studies_progress()["studies"][final["study_id"]]["running_count"] == 0
    assert service.get_studies_progress()["has_active_runs"]
    detail = service.get_study_detail(final["study_id"], include_thumbnails=False)
    assert detail is not None
    stale, success = detail["runs"]
    assert (stale["status"], stale["runtime_seconds"], success["receipt_verified"]) == (
        "crashed",
        12.5,
        True,
    )
    assert store.get_run("run-stale").status == "running"

    independent = tools["log_study_run"](source_files=[sweep.name], observables={"value": 2.0})
    assert independent["run_id"] != "run-live"
    assert service.get_studies_progress()["has_active_runs"]


@pytest.mark.unit
def test_reverification_selects_current_evidence_and_preserves_drifted_receipt(
    tmp_path: Path, sweep: Path
) -> None:
    tools = _MCP(tmp_path).tools
    run = tools["log_study_run"](
        name="sweep",
        source_files=[sweep.name],
        verify=VerifyPhysicsInput(metrics={"value": 1.0}, convergence_values=[1.00002, 1.00001]),
    )
    run_id = run["run_id"]
    original_receipt = run["receipt_id"]
    sweep.write_text("print('new source')\n", encoding="utf-8")
    service = WorkbenchService(tmp_path)
    stale = service.get_study_detail(run["study_id"], include_thumbnails=False)
    assert stale is not None
    assert stale["receipt_verified_count"] == 0
    assert stale["runs"][0]["health"] == "unverified"

    refreshed = tools["verify_physics"](
        run_id=run_id,
        source_files=[sweep.name],
        metrics={"value": 1.0},
        convergence_values=[1.000003, 1.000001],
    )
    assert "receipt_drift_warning" not in refreshed
    new_receipt = refreshed["receipt"]["receipt_id"]
    assert new_receipt != original_receipt
    adopted = tools["log_study_run"](run_id=run_id)
    assert adopted["verified"]
    assert adopted["receipt_id"] == new_receipt
    assert {
        receipt.receipt_id: receipt.is_current(tmp_path)
        for receipt in load_workspace_receipts(tmp_path)
    } == {
        original_receipt: False,
        new_receipt: True,
    }
    current = service.get_study_detail(run["study_id"], include_thumbnails=False)
    assert current is not None
    assert current["receipt_verified_count"] == current["passed_count"] == 1
    assert current["runs"][0]["health"] == "pass"


@pytest.mark.unit
def test_default_conventions_allow_pass_and_report_only_actual_source_drift(tmp_path: Path) -> None:
    source = tmp_path / "sweep.py"
    source.write_text("x = 1\n", encoding="utf-8")
    tools = _MCP(tmp_path).tools
    run = tools["log_study_run"](
        source_files=[source.name],
        verify=VerifyPhysicsInput(metrics={"value": 1.0}, convergence_values=[1.00002, 1.00001]),
    )
    assert run["verified"]
    adopted = tools["log_study_run"](run_id=run["run_id"])
    assert adopted["verified"]
    assert "receipt_drift_warning" not in adopted
    assert not (tmp_path / "lemmata" / "conventions.yaml").exists()

    source.write_text("x = 2\n", encoding="utf-8")
    adopted = tools["log_study_run"](run_id=run["run_id"])
    assert not adopted["verified"]
    assert source.name in adopted["receipt_drift_warning"]
    assert "conventions.yaml" not in adopted["receipt_drift_warning"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("filename", "lock"),
    [
        ("lemmata/conventions.yaml", ConventionLock(frequency_unit="GHz")),
        ("custom.yaml", ConventionLock()),
    ],
)
def test_removed_conventions_lock_invalidates_bound_receipt(
    tmp_path: Path, filename: str, lock: ConventionLock
) -> None:
    path = tmp_path / filename
    save_conventions(lock, path)
    receipt = PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(
            contract_id="check-sweep", title="Check sweep", conventions_file=filename
        ),
        metrics={"value": 1.0},
    )
    assert receipt.has_non_vacuous_pass() and receipt.is_current(tmp_path)
    path.unlink()
    assert not receipt.is_current(tmp_path)
