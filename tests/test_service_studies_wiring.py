from __future__ import annotations

from pathlib import Path

import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ArtifactRef,
    ClaimNode,
    HealthStatus,
    InvariantResult,
    ParameterSplit,
    RegimeCoverage,
    RunCard,
    RunStatus,
    ToleranceCheck,
    VerificationReceipt,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore


def _write_signed_receipt(
    workspace: Path,
    *,
    receipt_id: str,
    run_id: str | None,
    passed: bool,
    created_at: str,
    results: list[InvariantResult],
) -> Path:
    receipt = VerificationReceipt(
        receipt_id=receipt_id,
        contract_id="default-physics-check",
        contract_sha256="a" * 64,
        run_id=run_id,
        passed=passed,
        created_at=created_at,
        results=results,
    )
    receipt = receipt.model_copy(update={"receipt_sha256": receipt.compute_digest()})
    receipts_dir = workspace / ".research" / "receipts"
    receipts_dir.mkdir(parents=True, exist_ok=True)
    path = receipts_dir / f"{receipt_id}.json"
    path.write_text(receipt.model_dump_json(indent=2), encoding="utf-8")
    return path


@pytest.mark.unit
def test_reverse_claim_join_merges_and_deduplicates_study_and_run_claim_ids(
    tmp_path: Path,
) -> None:
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-01",
            name="Primary Floquet Sweep",
            started_at="2026-01-01T10:00:00+00:00",
            logic_hash="abcdef1234567890",
            claim_ids=["C-01"],
            parameters=ParameterSplit(physical={"f_d_GHz": 7.0}, numerical={"N_t": 30}),
            observables={"n_ion": 12.5},
        )
    )
    store.log_run(
        RunCard(
            run_id="run-02",
            name="Duffing Baseline",
            started_at="2026-01-01T10:05:00+00:00",
            logic_hash="abcdef1234567890",
            claim_ids=[],
            parameters=ParameterSplit(physical={"f_d_GHz": 7.5}, numerical={"N_t": 30}),
            observables={"n_ion": 40.0},
        )
    )

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            title="Primary ionization threshold",
            artifacts=[
                ArtifactRef(run_id="run-01", role="run"),
                ArtifactRef(run_id="run-01", file="figs/ion.png", role="figure"),
            ],
        ),
        actor="test",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-02",
            title="Resonance identification",
            artifacts=[ArtifactRef(run_id="run-01", role="run")],
        ),
        actor="test",
    )
    eng.upsert_node(
        ClaimNode(
            id="S-01",
            title="Duffing comparison",
            artifacts=[ArtifactRef(run_id="run-02", role="run")],
        ),
        actor="test",
    )

    svc = WorkbenchService(tmp_path)
    studies = svc.list_studies(filter_mode="active", include_thumbnails=False)["studies"]
    assert len(studies) == 1
    assert studies[0]["claim_ids"] == ["C-01", "C-02", "S-01"]

    detail = svc.get_study_detail(studies[0]["study_id"], include_thumbnails=False)
    assert detail is not None
    assert detail["claim_ids"] == ["C-01", "C-02", "S-01"]
    rows_by_id = {row["run_id"]: row for row in detail["runs"]}
    assert rows_by_id["run-01"]["claim_ids"] == ["C-01", "C-02"]
    assert rows_by_id["run-02"]["claim_ids"] == ["S-01"]


@pytest.mark.unit
def test_receipt_join_updates_convergence_checked_counts_and_health_checks(
    tmp_path: Path,
) -> None:
    store = LemmataRunStore(tmp_path)
    tag = ["study:Receipt Join Study"]

    store.log_run(
        RunCard(
            run_id="run-conv-pass",
            name="Converged via receipt",
            started_at="2026-01-01T10:00:00+00:00",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            tags=tag,
            parameters=ParameterSplit(physical={"idx": 1}),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-nonconv-pass",
            name="Checked without convergence",
            started_at="2026-01-01T10:01:00+00:00",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            tags=tag,
            parameters=ParameterSplit(physical={"idx": 2}),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-warn-conv",
            name="Warned run with passing convergence receipt",
            started_at="2026-01-01T10:02:00+00:00",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.WARN,
            tags=tag,
            parameters=ParameterSplit(physical={"idx": 3}),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-latest-fail",
            name="Older pass superseded by newer fail",
            started_at="2026-01-01T10:03:00+00:00",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            tags=tag,
            parameters=ParameterSplit(physical={"idx": 4}),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-partial-cov",
            name="Explicit partial coverage preserved",
            started_at="2026-01-01T10:04:00+00:00",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            coverage=RegimeCoverage(total_points=3, converged_points=1),
            tags=tag,
            parameters=ParameterSplit(physical={"idx": 5}),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-existing-hc",
            name="Existing health checks preserved",
            started_at="2026-01-01T10:05:00+00:00",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            health_checks=[
                ToleranceCheck(
                    name="custom_check",
                    value=1e-6,
                    tolerance=1e-4,
                    status=HealthStatus.PASS,
                    detail="Explicit run card check",
                )
            ],
            tags=tag,
            parameters=ParameterSplit(physical={"idx": 6}),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-no-receipt",
            name="Unchecked run",
            started_at="2026-01-01T10:06:00+00:00",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            tags=tag,
            parameters=ParameterSplit(physical={"idx": 7}),
        )
    )

    conv_results = [
        InvariantResult(
            name="no_nan_inf",
            passed=True,
            status=HealthStatus.PASS,
            measured=0.0,
            tolerance=0.0,
            message="Finite values.",
            observations=5,
        ),
        InvariantResult(
            name="convergence:N_t",
            passed=True,
            status=HealthStatus.PASS,
            measured=1e-9,
            tolerance=1e-4,
            message="Converged across N_t=20..30.",
            observations=3,
        ),
    ]
    _write_signed_receipt(
        tmp_path,
        receipt_id="rcpt-conv-pass",
        run_id="run-conv-pass",
        passed=True,
        created_at="2026-01-01T10:00:30+00:00",
        results=conv_results,
    )
    _write_signed_receipt(
        tmp_path,
        receipt_id="rcpt-nonconv-pass",
        run_id="run-nonconv-pass",
        passed=True,
        created_at="2026-01-01T10:01:30+00:00",
        results=[
            InvariantResult(
                name="no_nan_inf",
                passed=True,
                status=HealthStatus.PASS,
                measured=0.0,
                tolerance=0.0,
                message="Finite values.",
                observations=4,
            )
        ],
    )
    _write_signed_receipt(
        tmp_path,
        receipt_id="rcpt-warn-conv",
        run_id="run-warn-conv",
        passed=True,
        created_at="2026-01-01T10:02:30+00:00",
        results=conv_results,
    )
    _write_signed_receipt(
        tmp_path,
        receipt_id="rcpt-older-pass",
        run_id="run-latest-fail",
        passed=True,
        created_at="2026-01-01T10:03:10+00:00",
        results=conv_results,
    )
    _write_signed_receipt(
        tmp_path,
        receipt_id="rcpt-newer-fail",
        run_id="run-latest-fail",
        passed=False,
        created_at="2026-01-01T10:03:40+00:00",
        results=[
            InvariantResult(
                name="convergence:N_t",
                passed=False,
                status=HealthStatus.FAIL,
                measured=0.2,
                tolerance=1e-4,
                message="Did not converge.",
                observations=3,
            )
        ],
    )
    _write_signed_receipt(
        tmp_path,
        receipt_id="rcpt-partial-cov",
        run_id="run-partial-cov",
        passed=True,
        created_at="2026-01-01T10:04:30+00:00",
        results=conv_results,
    )
    _write_signed_receipt(
        tmp_path,
        receipt_id="rcpt-existing-hc",
        run_id="run-existing-hc",
        passed=True,
        created_at="2026-01-01T10:05:30+00:00",
        results=conv_results,
    )
    _write_signed_receipt(
        tmp_path,
        receipt_id="rcpt-unlinked",
        run_id=None,
        passed=True,
        created_at="2026-01-01T10:06:30+00:00",
        results=conv_results,
    )

    svc = WorkbenchService(tmp_path)
    studies = svc.list_studies(filter_mode="active", include_thumbnails=False)["studies"]
    assert len(studies) == 1
    study = studies[0]
    assert study["run_count"] == 7
    assert study["converged_count"] == 2
    assert study["unchecked_count"] == 2

    detail = svc.get_study_detail(study["study_id"], include_thumbnails=False)
    assert detail is not None
    rows = {r["run_id"]: r for r in detail["runs"]}
    assert [hc["name"] for hc in rows["run-conv-pass"]["health_checks"]] == [
        "no_nan_inf",
        "convergence:N_t",
    ]
    assert rows["run-conv-pass"]["health_checks"][1]["value"] == pytest.approx(1e-9)
    assert rows["run-conv-pass"]["health_checks"][1]["detail"] == "Converged across N_t=20..30."
    assert [hc["name"] for hc in rows["run-existing-hc"]["health_checks"]] == ["custom_check"]
    assert rows["run-latest-fail"]["health_checks"][0]["status"] == "fail"
    assert rows["run-no-receipt"]["health_checks"] == []
    assert not (tmp_path / ".research" / "kg.sqlite").exists()


@pytest.mark.unit
def test_study_title_prefers_earliest_run_and_descriptive_name(tmp_path: Path) -> None:
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-01-primary",
            name="Broad 3-Photon |1> <-> |6> Transmon Ionization at 7.0 GHz",
            started_at="2026-01-01T10:00:00+00:00",
            logic_hash="40ab86c5a8deadbeef",
            overall_health=HealthStatus.PASS,
            scientific_intent=(
                "Isolate the broad 3-photon |1> <-> |6> transmon ionization resonance "
                "at f_d = 7.0 GHz, verify cutoff convergence, and cross-check cQED."
            ),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-02-diagnostic",
            name="Under-Resolved Low-Cutoff Diagnostic (N_t = 8) at 7.0 GHz",
            started_at="2026-01-01T10:05:00+00:00",
            logic_hash="40ab86c5a8deadbeef",
            overall_health=HealthStatus.WARN,
            scientific_intent=(
                "Demonstrate failure of under-resolved Hilbert-space truncation (N_t = 8) "
                "at f_d = 7.0 GHz to illustrate why convergence verification is required."
            ),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-sweep-1",
            name="sweep_0_0",
            started_at="2026-01-01T11:00:00+00:00",
            logic_hash="9988776655443322",
            scientific_intent="2D fluxonium sweet-spot sweep",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-sweep-2",
            name="sweep_0_1",
            started_at="2026-01-01T11:01:00+00:00",
            logic_hash="9988776655443322",
            scientific_intent="2D fluxonium sweet-spot sweep",
        )
    )

    svc = WorkbenchService(tmp_path)
    studies = {
        s["study_id"]: s
        for s in svc.list_studies(filter_mode="active", include_thumbnails=False)["studies"]
    }
    assert studies["study-40ab86c5a8"]["title"] == (
        "Broad 3-Photon |1> <-> |6> Transmon Ionization at 7.0 GHz"
    )
    assert studies["study-9988776655"]["title"] == "2D fluxonium sweet-spot sweep"

    detail = svc.get_study_detail("study-40ab86c5a8", include_thumbnails=False)
    assert detail is not None
    assert detail["title"] == "Broad 3-Photon |1> <-> |6> Transmon Ionization at 7.0 GHz"
