"""Regression tests for plan-first Compute Matrix, programmatic progress, study dedup, and activity semantics."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.mcp_compute import register_compute_tools
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ClaimKind,
    ClaimNode,
    EpistemicStatus,
    HealthStatus,
    InvariantResult,
    RunCard,
    RunStatus,
    VerificationReceipt,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    attach_claims_to_active_session,
    list_active_work,
    mark_active_session,
)
from lemmata_runs import LemmataRunStore

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_track_run_module() -> Any:
    mod_path = REPO_ROOT / "hooks" / "track_run.py"
    spec = importlib.util.spec_from_file_location("lemmata_hook_track_run", mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class _FakeMCP:
    def __init__(self) -> None:
        self.tools: dict[str, Any] = {}

    def tool(self) -> Any:
        def _dec(fn: Any) -> Any:
            self.tools[fn.__name__] = fn
            return fn

        return _dec


@pytest.mark.unit
def test_track_run_parses_progress_lines_and_tracks_execution(tmp_path: Path) -> None:
    mod = _load_track_run_module()

    p1 = mod.parse_progress_line("[12/50] Sweeping offset charge n_g=0.24")
    assert p1 is not None
    assert p1["completed"] == 12
    assert p1["total"] == 50
    assert p1["pct"] == 24.0
    assert "Sweeping offset charge" in p1["stage"]

    p2 = mod.parse_progress_line("Floquet sweep:  42%|████      | 21/50 [00:05<00:07]")
    assert p2 is not None
    assert p2["completed"] == 21
    assert p2["total"] == 50
    assert p2["pct"] == 42.0
    assert p2["stage"] == "Floquet sweep"

    p3 = mod.parse_progress_line('LEMMATA_PROGRESS: {"completed": 3, "total": 10, "stage": "Diagonalizing"}')
    assert p3 is not None
    assert p3["completed"] == 3
    assert p3["total"] == 10
    assert p3["pct"] == 30.0
    assert p3["stage"] == "Diagonalizing"

    assert mod.parse_progress_line("Finished diagonalization cleanly.") is None

    script = tmp_path / "sweep.py"
    script.write_text(
        "import sys\n"
        "for i in range(1, 4):\n"
        "    print(f'[{i}/3] step {i}', flush=True)\n",
        encoding="utf-8",
    )
    rc = mod.run_tracked("run-track-ok", [str(script)], workspace=tmp_path, min_write_interval=0.0)
    assert rc == 0
    prog_file = tmp_path / ".research" / "progress" / "run-track-ok.json"
    assert prog_file.is_file()
    data = json.loads(prog_file.read_text(encoding="utf-8"))
    assert data["state"] == "completed"
    assert data["completed"] == 3
    assert data["total"] == 3
    assert data["pct"] == 100.0
    assert data["exit_code"] == 0

    fail_script = tmp_path / "fail.py"
    fail_script.write_text("import sys\nprint('[1/4] starting', flush=True)\nsys.exit(2)\n", encoding="utf-8")
    rc_fail = mod.run_tracked("run-track-fail", [str(fail_script)], workspace=tmp_path, min_write_interval=0.0)
    assert rc_fail == 2
    fail_data = json.loads((tmp_path / ".research" / "progress" / "run-track-fail.json").read_text(encoding="utf-8"))
    assert fail_data["state"] == "failed"
    assert fail_data["exit_code"] == 2


@pytest.mark.unit
def test_study_deduplicates_script_edits_humanizes_slug_title_and_matches_source_receipt(
    tmp_path: Path,
) -> None:
    script = tmp_path / "scripts" / "01_bare_transmon_spectrum.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("print('v1')\n", encoding="utf-8")

    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-v1",
            name="stage1-bare-transmon-spectrum",
            scientific_intent=(
                "Compute exact charge-basis spectrum, cosine well depth, and offset-charge "
                "dispersion for the E_J/E_C=50 transmon across n_g in [0, 0.5]."
            ),
            logic_hash="aaaa1111bbbb2222",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            source_files=["scripts/01_bare_transmon_spectrum.py"],
            started_at="2026-12-24T07:38:27+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-v2",
            name="stage1-bare-transmon-spectrum",
            scientific_intent=(
                "Compute exact charge-basis spectrum, cosine well depth, and offset-charge "
                "dispersion for the E_J/E_C=50 transmon across n_g in [0, 0.5]."
            ),
            logic_hash="cccc3333dddd4444",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            source_files=["scripts/01_bare_transmon_spectrum.py"],
            started_at="2026-12-24T07:39:33+00:00",
        )
    )

    # Receipt created just before log_study_run with run_id=None and source_sha256 populated
    receipt = VerificationReceipt(
        receipt_id="rcpt-src-match",
        contract_id="default-physics-check",
        contract_sha256="a" * 64,
        run_id=None,
        passed=True,
        created_at="2026-12-24T07:39:30+00:00",
        source_sha256={"scripts/01_bare_transmon_spectrum.py": hashlib.sha256(script.read_bytes()).hexdigest()},
        results=[
            InvariantResult(
                name="convergence:N_cut",
                passed=True,
                status=HealthStatus.PASS,
                measured=1e-12,
                tolerance=1e-8,
                message="Converged.",
                observations=3,
            )
        ],
    )
    receipt = receipt.model_copy(update={"receipt_sha256": receipt.compute_digest()})
    rcpt_dir = tmp_path / ".research" / "receipts"
    rcpt_dir.mkdir(parents=True, exist_ok=True)
    (rcpt_dir / "rcpt-src-match.json").write_text(receipt.model_dump_json(indent=2), encoding="utf-8")

    svc = WorkbenchService(tmp_path)
    studies = svc.list_studies(filter_mode="active", include_thumbnails=False)["studies"]
    assert len(studies) == 1
    study = studies[0]
    assert study["title"] == "Stage 1: Bare Transmon Spectrum"
    assert study["run_count"] == 2
    assert study["converged_count"] == 2
    assert study["unchecked_count"] == 0


@pytest.mark.unit
def test_planned_and_running_study_lifecycle_updates_in_place_with_live_progress(
    tmp_path: Path,
) -> None:
    mcp = _FakeMCP()
    register_compute_tools(mcp, tmp_path, cluster_configured=False)
    log_study_run = mcp.tools["log_study_run"]

    planned = log_study_run(
        name="floquet-ng-sweep",
        study="Offset-Charge Floquet Sweep",
        scientific_intent="Sweep offset charge n_g across [0, 0.5] at 7.0 GHz.",
        status="planned",
        physical_params={"omega_d_GHz": 7.0},
        numerical_params={"n_cut_prod": 50},
        claim_ids=["Q-01"],
        workspace=str(tmp_path),
    )
    run_id = planned["run_id"]
    assert planned["status"] == "planned"
    assert planned["overall_health"] == "unverified"

    svc = WorkbenchService(tmp_path)
    studies = svc.list_studies(include_thumbnails=False)["studies"]
    assert len(studies) == 1
    assert studies[0]["title"] == "Offset-Charge Floquet Sweep"
    assert studies[0]["planned_count"] == 1
    assert studies[0]["running_count"] == 0
    assert studies[0]["unchecked_count"] == 0

    running = log_study_run(
        run_id=run_id,
        name="floquet-ng-sweep",
        status="running",
        workspace=str(tmp_path),
    )
    assert running["status"] == "running"
    assert running["overall_health"] == "unverified"

    # Programmatic progress file (as written by hooks/track_run.py) populates live_progress
    prog_path = tmp_path / ".research" / "progress" / f"{run_id}.json"
    prog_data = json.loads(prog_path.read_text(encoding="utf-8"))
    prog_data.update({"completed": 12, "total": 51, "pct": 23.5, "stage": "Sweeping n_g"})
    prog_path.write_text(json.dumps(prog_data), encoding="utf-8")

    studies_run = svc.list_studies(include_thumbnails=False)["studies"]
    assert len(studies_run) == 1
    assert studies_run[0]["running_count"] == 1
    assert studies_run[0]["live_progress"]["completed"] == 12
    assert studies_run[0]["live_progress"]["total"] == 51
    assert studies_run[0]["live_progress"]["stage"] == "Sweeping n_g"

    finished = log_study_run(
        run_id=run_id,
        name="floquet-ng-sweep",
        status="success",
        observables={"n_ion_min": 7.75},
        workspace=str(tmp_path),
    )
    assert finished["status"] == "success"
    assert finished["claim_ids"] == ["Q-01"]
    assert not (tmp_path / ".research" / "progress" / f"{run_id}.json").exists()

    studies_done = svc.list_studies(include_thumbnails=False)["studies"]
    assert len(studies_done) == 1
    assert studies_done[0]["run_count"] == 1
    assert studies_done[0]["running_count"] == 0
    assert studies_done[0]["planned_count"] == 0


@pytest.mark.unit
def test_verified_claim_does_not_stay_running_under_discuss_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", "none")
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            status=EpistemicStatus.PROPOSED,
            title="Open question",
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="A-01",
            kind=ClaimKind.ASSUMPTION,
            status=EpistemicStatus.VERIFIED,
            title="Verified Hamiltonian assumption",
        ),
        actor="agent",
    )

    mark_active_session(tmp_path, "sess-discuss", role="discuss")
    attach_claims_to_active_session(tmp_path, ["Q-01", "A-01"], session_id="sess-discuss")
    active = list_active_work(tmp_path)
    assert len(active) == 1
    assert active[0].claim_ids == ["Q-01"]

    # If a claim transitions from proposed -> verified mid-turn, it is detached cleanly
    eng.upsert_node(
        ClaimNode(
            id="A-02",
            kind=ClaimKind.ASSUMPTION,
            status=EpistemicStatus.PROPOSED,
            title="Draft assumption",
        ),
        actor="agent",
    )
    attach_claims_to_active_session(tmp_path, ["A-02"], session_id="sess-discuss")
    assert "A-02" in list_active_work(tmp_path)[0].claim_ids

    eng.upsert_node(
        ClaimNode(
            id="A-02",
            kind=ClaimKind.ASSUMPTION,
            status=EpistemicStatus.VERIFIED,
            title="Draft assumption",
        ),
        actor="agent",
    )
    attach_claims_to_active_session(tmp_path, ["A-02"], session_id="sess-discuss")
    assert "A-02" not in list_active_work(tmp_path)[0].claim_ids

    # A dedicated verify session CAN still attach to a verified claim
    mark_active_session(tmp_path, "sess-verify", role="verify")
    attach_claims_to_active_session(tmp_path, ["A-01"], session_id="sess-verify")
    by_id = {w.id: w for w in list_active_work(tmp_path)}
    assert by_id["sess-verify"].claim_ids == ["A-01"]
