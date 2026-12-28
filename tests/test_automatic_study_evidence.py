from __future__ import annotations

import asyncio
import hashlib
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import VerificationContract, load_workspace_receipts
from lemmata_runs import LemmataRunStore
from lemmata_verify import PhysicsVerificationGate

pytestmark = pytest.mark.unit
TRACK_CMD = [sys.executable, "-m", "lemmata_runs.track_run"]
REPORT = 'METRICS_JSON: {"gap":0.12345678901234568}'


def _track(root: Path, output: str = REPORT, *, run_id: str = "sample", rc: int = 0) -> None:
    (root / "fixture.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "print(Path('fixture.txt').read_text())\n"
        "print('private debugging', file=sys.stderr)\n"
        "raise SystemExit(int(sys.argv[1]))\n"
    )
    (root / "fixture.txt").write_text(output)
    proc = subprocess.run(
        [
            *TRACK_CMD,
            run_id,
            "--study",
            "Fixture",
            "--params",
            "x=3",
            "--",
            "fixture.py",
            str(rc),
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert proc.returncode == rc, proc.stderr


def _log(root: Path, **kwargs: Any) -> dict[str, Any]:
    srv = build_workbench_mcp_server(root, include_cluster_tool=False)
    payload = asyncio.run(srv.call_tool("log_study_run", kwargs)).structured_content
    assert isinstance(payload, dict)
    return payload


def test_empty_verify_uses_full_precision_tracked_values_and_keeps_raw_output_private(
    tmp_path: Path,
) -> None:
    _track(tmp_path, f"debug output\n[1/2] step\n{REPORT}\nfinished")
    assert not (tmp_path / ".lemmata/run-stdout").exists()
    (record,) = (tmp_path / ".lemmata/run-metrics").glob("*.json")
    assert b"debug" not in record.read_bytes()
    assert not load_workspace_receipts(tmp_path)
    result = _log(tmp_path, source_files=["fixture.py"], verify={}, numerical_params={"N": 5})
    assert result["run_id"] == "sample"
    assert result["parameters"] == {"physical": {"x": 3}, "numerical": {"N": 5}}
    assert result["verified"] and result["verification"]["metrics_source"] == "track_run"
    (receipt,) = load_workspace_receipts(tmp_path)
    assert receipt.run_id == "sample" and receipt.is_current(tmp_path)
    expected = b'{"bound_values":null,"metrics":{"gap":0.12345678901234568}}'
    assert receipt.metrics_sha256 == hashlib.sha256(expected).hexdigest()
    assert not (tmp_path / "lemmata/claims").exists()


def test_tracking_does_not_bypass_verification_or_replace_explicit_values(tmp_path: Path) -> None:
    _track(tmp_path, 'JSON_VERIFY: {"convergence":[[10,1.2],[20,4.0]]}')
    first = _log(tmp_path, run_id="sample")
    assert not first["verified"] and not load_workspace_receipts(tmp_path)
    checked = _log(tmp_path, run_id="sample", verify={})
    assert not checked["verified"] and checked["overall_health"] == "fail"
    assert not checked["verification"]["convergence"]["passed"]
    manual = _log(tmp_path, run_id="sample", verify={"metrics": {"other": 1.0}})
    assert manual["verified"]
    assert "metrics_source" not in manual["verification"]


@pytest.mark.parametrize(
    "output",
    [
        "gap=1.0",
        '{"gap":1}',
        'LEMMATA_PROGRESS: {"completed":1}',
        "METRICS_JSON: {}",
        'METRICS_JSON: {"x":true}',
        'METRICS_JSON: {"x":1,"y":NaN}',
        'METRICS_JSON: {"x":1,"x":2}',
        'METRICS_JSON: {"x":',
        REPORT + "\n" + REPORT,
        "x" * 262144 + "\n" + REPORT,
    ],
    ids=[
        "text",
        "json",
        "progress",
        "empty",
        "flag",
        "nan",
        "duplicate",
        "partial",
        "two",
        "truncated",
    ],
)
def test_unusable_output_never_substitutes_for_verification(tmp_path: Path, output: str) -> None:
    _track(tmp_path, output)
    checked = _log(tmp_path, run_id="sample", verify={})
    assert not checked["verified"] and checked["overall_health"] == "unverified"
    assert not any(r.has_non_vacuous_pass() for r in load_workspace_receipts(tmp_path))


def test_retry_requires_identity_and_cannot_borrow_metrics(tmp_path: Path) -> None:
    _track(tmp_path)
    _track(tmp_path, "nothing", run_id="retry")
    error = _log(tmp_path, source_files=["fixture.py"], verify={})
    assert "run_id" in error["error"]
    assert not load_workspace_receipts(tmp_path)
    assert not _log(tmp_path, run_id="retry", verify={})["verified"]
    assert _log(tmp_path, run_id="sample", verify={})["verified"]
    _track(tmp_path, run_id="sample", rc=2)
    assert "error" in _log(tmp_path, run_id="sample", verify={})
    stored = LemmataRunStore(tmp_path).get_run("sample")
    assert stored is not None and stored.status == "failed"


@pytest.mark.parametrize("change", ["script", "conventions", "report", "symlink", "scope"])
def test_stale_or_unsafe_capture_is_rejected_before_receipt_creation(
    tmp_path: Path,
    change: str,
) -> None:
    _track(tmp_path)
    (report,) = (tmp_path / ".lemmata/run-metrics").glob("*.json")
    verify: dict[str, Any] = {}
    if change == "script":
        (tmp_path / "fixture.py").write_text("# changed\n")
    elif change == "conventions":
        conv = tmp_path / "lemmata/conventions.yaml"
        conv.parent.mkdir(parents=True, exist_ok=True)
        conv.write_text("{}\n")
    elif change == "report":
        report.write_text("{}")
    elif change == "symlink":
        target = report.rename(tmp_path / "renamed")
        report.symlink_to(target)
    else:
        verify["source_files"] = []
    assert "error" in _log(tmp_path, run_id="sample", verify=verify)
    assert not load_workspace_receipts(tmp_path)


def test_tracked_artifacts_survive_follow_up_without_adopting_nearby_plots(tmp_path: Path) -> None:
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs/unrelated.png").touch()
    (tmp_path / "files.py").write_text(
        "from pathlib import Path\n"
        "Path('runs/output.svg').write_text('<svg/>')\n"
        "Path('runs/output.json').write_text('{\\\"x\\\":1}')\n"
    )
    subprocess.run(
        [*TRACK_CMD, "files", "--study", "Files", "--", "files.py"],
        cwd=tmp_path,
        capture_output=True,
        timeout=10,
        check=True,
    )
    result = _log(tmp_path, source_files=["files.py"], figures=[], data_files=["runs/extra.csv"])
    assert result["run_id"] == "files"
    assert result["figures"] == ["runs/output.svg"]
    assert result["data_files"] == ["runs/output.json", "runs/extra.csv"]
    _log(tmp_path, run_id="files")
    assert len(LemmataRunStore(tmp_path).trace_figure(tmp_path / "runs/output.svg")) == 1
    _track(tmp_path)
    no_plots = _log(tmp_path, study="Fixture", verify={})
    assert no_plots["run_id"] == "sample" and not no_plots.get("figures")


def test_reused_id_and_unlinked_checks_do_not_verify_the_next_attempt(tmp_path: Path) -> None:
    _track(tmp_path)
    first = _log(tmp_path, run_id="sample", verify={})
    assert first["verified"]
    _track(tmp_path, "no report")
    PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id="manual", title="Manual check"),
        source_files=[tmp_path / "fixture.py"],
        metrics={"gap": 2.0},
    )
    second = _log(tmp_path, run_id="sample")
    assert second["receipt_id"] is None and not second["verified"]
    service = WorkbenchService(tmp_path)
    for verify in (None, dict[str, Any]()):
        _log(tmp_path, run_id="sample", verify=verify)
        detail = service.get_study_detail(first["study_id"], include_thumbnails=False)
        assert detail is not None and detail["passed_count"] == 0
        assert detail["runs"][0]["verification_source"] == "none"
        assert not detail["runs"][0]["inline_checks_passed"]


def test_explicit_id_retry_keeps_parameters_and_replaces_the_report(tmp_path: Path) -> None:
    _track(tmp_path)
    assert _log(tmp_path, run_id="sample", verify={})["verified"]
    (tmp_path / "fixture.txt").write_text('METRICS_JSON: {"convergence":[[1,0],[2,1]]}')
    subprocess.run(
        [*TRACK_CMD, "sample", "--", "fixture.py", "0"],
        cwd=tmp_path,
        capture_output=True,
        timeout=10,
        check=True,
    )
    retry = _log(tmp_path, run_id="sample", verify={})
    assert retry["parameters"]["physical"] == {"x": 3}
    assert not retry["verified"] and retry["overall_health"] == "fail"


@pytest.mark.parametrize(
    "wrong",
    [
        {"study": "Unrelated"},
        {"source_files": ["other.py"]},
        {"physical_params": {"x": 4}},
        {"data_files": ["outside.csv"]},
        {"figures": ["other.svg"]},
    ],
)
def test_automatic_checks_cannot_be_moved_to_other_inputs(tmp_path: Path, wrong: dict) -> None:
    _track(tmp_path)
    store = LemmataRunStore(tmp_path)
    before = store.get_run("sample")
    (tmp_path / "other.py").write_text("print('other')")
    (tmp_path / "outside.csv").write_text("x\n2\n")
    (tmp_path / "other.svg").write_text("<svg/>")
    result = _log(tmp_path, run_id="sample", verify={}, **wrong)
    assert "error" in result
    assert store.get_run("sample") == before
    assert not load_workspace_receipts(tmp_path)


def test_no_figure_by_recency_alone(tmp_path: Path) -> None:
    (tmp_path / "figs").mkdir()
    (tmp_path / "figs/other.svg").write_text("<svg/>")
    (tmp_path / "figs/mine.svg").write_text("<svg/>")
    assert not _log(tmp_path, name="Data only").get("figures")
    (tmp_path / "plot.py").write_text("plt.savefig('figs/mine.svg')")
    linked = _log(tmp_path, name="Plot", source_files=["plot.py"])
    assert linked["figures"] == ["figs/mine.svg"]


@pytest.mark.parametrize("exit_code", [0, 2])
def test_retry_cannot_reuse_a_claim_receipt(tmp_path: Path, exit_code: int) -> None:
    _track(tmp_path)
    original = _log(tmp_path, run_id="sample", verify={})
    _track(tmp_path, "no report", rc=exit_code)
    record = build_workbench_mcp_server(tmp_path)._tool_manager._tools["record_claims"].fn
    claim = {"title": "Bound", "statement": "A tentative limit.", "id": "C-01"}
    explicit = record(claims=[dict(claim, receipt_id=original["receipt_id"])])
    assert "error" in explicit
    inferred = record(claims=[dict(claim, run_id="sample")])
    assert inferred["claim_effects"]["C-01"]["receipt_id"] is None
