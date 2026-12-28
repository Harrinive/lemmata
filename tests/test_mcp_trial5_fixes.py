"""Unit tests for Trial 5 MCP fixes: compact log_study_run, receipt drift warnings, and citation dedup."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    ClaimKind,
    ClaimNode,
    ConventionLock,
    EpistemicStatus,
    HealthStatus,
    ParameterSplit,
    RunCard,
    RunStatus,
    save_conventions,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore


def _get_tools(root: Path) -> dict[str, Any]:
    srv = build_workbench_mcp_server(root, include_cluster_tool=False)
    return {name: tool.fn for name, tool in srv._tool_manager._tools.items()}


@pytest.mark.unit
def test_log_study_run_returns_compact_payload_with_truncated_datasets_and_view_summaries(
    tmp_path: Path,
) -> None:
    h5_path = tmp_path / "runs" / "huge_sweep.h5"
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_path, "w") as fh:
        for i in range(60):
            fh.create_dataset(f"branch_{i:03d}/energy", data=np.linspace(0.0, 1.0, 16))

    script = tmp_path / "scripts" / "sweep.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("x = 1\n", encoding="utf-8")

    tools = _get_tools(tmp_path)
    from lemmata_cli.mcp_compute import VerifyPhysicsInput

    res = tools["log_study_run"](
        name="dense_sweep",
        study="Dense Sweep",
        scientific_intent="Verify compact return payload for large HDF5 sweeps",
        observables={"n_safe": 32.0},
        data_files=["runs/huge_sweep.h5"],
        source_files=["scripts/sweep.py"],
        verify=VerifyPhysicsInput(
            metrics={"n_safe": 32.0},
            convergence_values=[31.99, 32.0],
            convergence_cutoffs=[20, 30],
            convergence_tol=1e-1,
        ),
        workspace=str(tmp_path),
    )

    assert "error" not in res
    assert res["run_id"]
    assert res["study_id"]
    assert res["status"] == "success"
    assert res["overall_health"] == "pass"
    assert res["receipt_id"] is not None
    assert res["verified"] is True
    assert res["hdf5_dataset_count"] == 60
    assert len(res["hdf5_datasets"]) == 15
    assert res["truncated_datasets"] == 45

    serialized = json.dumps(res, separators=(",", ":"))
    assert len(serialized) < 6_000, f"Compact log_study_run payload unexpectedly large: {len(serialized)} bytes"

    # Full dataset list is still persisted on disk in the RunStore
    stored = LemmataRunStore(tmp_path).get_run(res["run_id"])
    assert stored is not None
    assert len(stored.hdf5_datasets) == 60


@pytest.mark.unit
def test_log_study_run_adopts_tracked_wrapper_and_env_run_id_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = tmp_path / "scripts" / "stage1.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("print('ok')\n", encoding="utf-8")

    store = LemmataRunStore(tmp_path)
    from datetime import UTC, datetime

    store.log_run(
        RunCard(
            run_id="run-wrapper-01",
            name="stage1",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.UNVERIFIED,
            source_files=["scripts/stage1.py"],
            claim_ids=["C-01"],
            parameters=ParameterSplit(physical={"E_J": 14.0}),
            tags=["study:Bare Spectrum", "track_run_wrapper"],
            started_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
    )

    tools = _get_tools(tmp_path)
    adopted = tools["log_study_run"](
        name="stage1",
        study="Bare Spectrum",
        observables={"omega_01_GHz": 5.30},
        source_files=["scripts/stage1.py"],
        workspace=str(tmp_path),
    )
    assert adopted["run_id"] == "run-wrapper-01"
    assert adopted["claim_ids"] == ["C-01"]
    stored_wrapper = store.get_run("run-wrapper-01")
    assert stored_wrapper is not None
    assert stored_wrapper.tags.count("study:Bare Spectrum") == 1
    assert "track_run_wrapper" in stored_wrapper.tags
    assert len(store.list_runs()) == 1

    # Explicit LEMMATA_TRACKED_RUN_ID env var is respected when run_id is omitted
    monkeypatch.setenv("LEMMATA_TRACKED_RUN_ID", "run-env-42")
    env_res = tools["log_study_run"](
        name="stage2",
        observables={"chi_MHz": -1.2},
        workspace=str(tmp_path),
    )
    assert env_res["run_id"] == "run-env-42"


@pytest.mark.unit
def test_citation_and_file_artifact_deduplication_updates_label_in_place(tmp_path: Path) -> None:
    script = tmp_path / "scripts" / "sweep.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("a = 1\nb = 2\nc = 3\nd = 4\ne = 5\n", encoding="utf-8")

    tools = _get_tools(tmp_path)

    # Create claim with v1 arXiv ID, Zotero key, and script artifact
    first = tools["record_claims"](
        claims=[
            {
                "id": "C-DEDUP",
                "title": "Ionization threshold comparison",
                "statement": "Matches literature Floquet model.",
                "kind": "analytic",
                "artifacts": [
                    {"arxiv_id": "2402.06615v1", "label": "Dumas 2024 (v1)"},
                    {"zotero_key": "ZK-ABC123", "label": "Koch 2007 draft"},
                    {"file": "scripts/sweep.py", "line_start": 1, "line_end": 3, "role": "script", "label": "initial sweep"},
                ],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in first

    # Update claim with v2 arXiv ID + DataCite arXiv DOI v3 + case-shifted Zotero key + updated script label
    second = tools["record_claims"](
        claims=[
            {
                "id": "C-DEDUP",
                "title": "Ionization threshold comparison",
                "statement": "Matches literature Floquet model with refined labels.",
                "kind": "analytic",
                "artifacts": [
                    {"arxiv_id": "2402.06615v2", "label": "Dumas et al. (2024) v2"},
                    {"doi": "10.48550/arXiv.2402.06615v3", "label": "Dumas et al. (2024), PRX 14, 041023"},
                    {"zotero_key": "zk-abc123", "label": "Koch et al. (2007), PRA 76, 042319"},
                    {"file": "scripts/sweep.py", "line_start": 1, "line_end": 5, "role": "script", "label": "final sweep"},
                ],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in second

    eng = KnowledgeGraphEngine(tmp_path)
    node = eng.get_node("C-DEDUP")
    assert node is not None
    assert len(node.artifacts) == 3

    by_kind = {
        ("arxiv" if a.arxiv_id else ("zotero" if a.zotero_key else "file")): a
        for a in node.artifacts
    }
    assert by_kind["arxiv"].arxiv_id == "2402.06615v3"
    assert by_kind["arxiv"].label == "Dumas et al. (2024), PRX 14, 041023"
    assert by_kind["zotero"].label == "Koch et al. (2007), PRA 76, 042319"
    assert by_kind["file"].line_end == 5
    assert by_kind["file"].label == "final sweep"

    # Protected claim PR routing also avoids proposing duplicate canonical citations
    eng.upsert_node(
        ClaimNode(
            id="C-LOCKED-CITE",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.VERIFIED,
            title="Locked citation claim",
            statement="Verified analytical baseline.",
            artifacts=list(node.artifacts),
            user_locked=True,
        ),
        actor="human",
    )
    pr_res = tools["record_claims"](
        claims=[
            {
                "id": "C-LOCKED-CITE",
                "title": "Locked citation claim",
                "statement": "Verified analytical baseline.",
                "kind": "analytic",
                "status": "verified",
                "artifacts": [
                    {"file": "scripts/sweep.py", "line_start": 1, "line_end": 5, "role": "script"},
                    {"arxiv_id": "2402.06615v1", "label": "Different label same paper"},
                ],
            }
        ],
        workspace=str(tmp_path),
    )
    assert len(pr_res["routed_to_proposals"]) == 1
    assert pr_res["routed_to_proposals"][0]["proposal_id"] is None


@pytest.mark.unit
def test_receipt_source_sha256_drift_warnings_on_verify_and_claim_recording(tmp_path: Path) -> None:
    save_conventions(ConventionLock(), tmp_path / "lemmata/conventions.yaml")
    shared = tmp_path / "scripts" / "shared_models.py"
    stage1 = tmp_path / "scripts" / "stage1.py"
    stage2 = tmp_path / "scripts" / "stage2.py"
    shared.parent.mkdir(parents=True, exist_ok=True)
    shared.write_text("ALPHA = 1.0\n", encoding="utf-8")
    stage1.write_text("from shared_models import ALPHA\n", encoding="utf-8")
    stage2.write_text("from shared_models import ALPHA\n", encoding="utf-8")

    tools = _get_tools(tmp_path)

    # 1. Verify Stage 1 cleanly (no drift)
    v1 = tools["verify_physics"](
        workspace=str(tmp_path),
        contract_id="stage1-check",
        metrics={"omega_01_GHz": 5.30},
        convergence_values=[5.301, 5.30001],
        convergence_cutoffs=[20, 30],
        convergence_tol=1e-2,
        source_files=["scripts/stage1.py", "scripts/shared_models.py"],
        run_id="run-s1",
    )
    assert v1["receipt"]["passed"] is True
    assert "receipt_drift_warning" not in v1
    rcpt1_id = v1["receipt"]["receipt_id"]

    # Record C-01 while receipt is current -> no drift warning
    c1_clean = tools["record_claims"](
        claims=[
            {
                "id": "C-01",
                "title": "Stage 1 bare spectrum",
                "statement": "Converged spectrum.",
                "kind": "numeric",
                "status": "proposed",
                "artifacts": [{"file": "scripts/stage1.py", "role": "script"}],
                "receipt_id": rcpt1_id,
                "run_id": "run-s1",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "receipt_drift_warning" not in c1_clean

    # 2. Edit shared helper post-receipt (Trial 5 failure mode!)
    shared.write_text("ALPHA = 1.0\nBETA = 2.0\n", encoding="utf-8")

    # verify_physics for Stage 2 immediately warns that prior Stage 1 receipt drifted
    v2 = tools["verify_physics"](
        workspace=str(tmp_path),
        contract_id="stage2-check",
        metrics={"n_crit": 40.0},
        convergence_values=[40.01, 40.001],
        convergence_cutoffs=[20, 30],
        convergence_tol=1e-1,
        source_files=["scripts/stage2.py", "scripts/shared_models.py"],
        run_id="run-s2",
    )
    assert v2["receipt"]["passed"] is True
    assert "receipt_drift_warning" in v2
    assert "scripts/shared_models.py" in v2["receipt_drift_warning"]
    assert rcpt1_id in v2["receipt_drift_warning"]

    # record_claims on C-01 (proposed or verified) surfaces actionable receipt_drift_warning and downgrades verified -> proposed
    c1_drifted = tools["record_claims"](
        claims=[
            {
                "id": "C-01",
                "title": "Stage 1 bare spectrum",
                "statement": "Updated statement after shared helper edit.",
                "kind": "numeric",
                "status": "verified",
                "receipt_id": rcpt1_id,
                "run_id": "run-s1",
            }
        ],
        workspace=str(tmp_path),
    )
    assert KnowledgeGraphEngine(tmp_path).get_node("C-01").status == EpistemicStatus.PROPOSED
    assert any("downgraded verified -> proposed" in w for w in c1_drifted["warnings"])
    assert "receipt_drift_warning" in c1_drifted
    assert "scripts/shared_models.py" in c1_drifted["receipt_drift_warning"]
    assert rcpt1_id in c1_drifted["receipt_drift_warning"]

    # Multi-claim update also surfaces receipt_drift_warning and appends to warnings
    batch_drifted = tools["record_claims"](
        claims=[
            {
                "id": "C-01",
                "title": "Stage 1 bare spectrum",
                "statement": "Batch update while receipt drifted.",
                "kind": "numeric",
                "status": "proposed",
                "run_id": "run-s1",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "receipt_drift_warning" in batch_drifted
    assert "scripts/shared_models.py" in batch_drifted["receipt_drift_warning"]
    assert any("scripts/shared_models.py" in w for w in batch_drifted["warnings"])

    # Missing receipt on a numeric claim referencing an unknown run_id also warns
    c_missing = tools["record_claims"](
        claims=[
            {
                "id": "C-MISSING",
                "title": "Numeric claim with missing receipt",
                "statement": "Run has no receipt.",
                "kind": "numeric",
                "status": "proposed",
                "run_id": "run-no-receipt",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "receipt_drift_warning" in c_missing
    assert "No matching current verification receipt" in c_missing["receipt_drift_warning"]

    # 3. Re-verifying Stage 1 clears the drift warning on subsequent claim updates
    v1_refresh = tools["verify_physics"](
        workspace=str(tmp_path),
        contract_id="stage1-check",
        metrics={"omega_01_GHz": 5.30},
        convergence_values=[5.301, 5.30001],
        convergence_cutoffs=[20, 30],
        convergence_tol=1e-2,
        source_files=["scripts/stage1.py", "scripts/shared_models.py"],
        run_id="run-s1",
    )
    assert "receipt_drift_warning" not in v1_refresh
    c1_refreshed = tools["record_claims"](
        claims=[
            {
                "id": "C-01",
                "title": "Stage 1 bare spectrum",
                "statement": "Refreshed after re-verification.",
                "kind": "numeric",
                "status": "proposed",
                "receipt_id": v1_refresh["receipt"]["receipt_id"],
                "run_id": "run-s1",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "receipt_drift_warning" not in c1_refreshed
