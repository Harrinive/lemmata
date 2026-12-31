"""Unit tests for Knowledge Map and Compute & Data multi-select batch RPCs and atomic undo."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.acpira_bridge import AcpiraLocalBridge, start_crosscheck_in_acpira
from lemmata_cli.view_server import dispatch_canvas_rpc
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    KnowledgeEdge,
    ParameterSplit,
    RunCard,
    RunStatus,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore
from PIL import Image

pytestmark = pytest.mark.unit


def _seed_claims(workspace: Path) -> KnowledgeGraphEngine:
    eng = KnowledgeGraphEngine(workspace)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            title="Bare qubit frequency sets dispersive baseline",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            cluster="Model",
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-02",
            title="Dispersive shift scales inversely with detuning",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Model",
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-03",
            title="Readout SNR peaks near optimal drive power",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Readout",
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-04",
            title="Archived exploratory branch",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.ARCHIVED,
            cluster="Scratch",
        ),
        actor="human",
    )
    eng.add_edge(
        KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.DEPENDS_ON),
        actor="human",
    )
    eng.add_edge(
        KnowledgeEdge(source="C-03", target="C-02", kind=EdgeKind.DERIVED_FROM),
        actor="human",
    )
    return eng


def test_kg_batch_move_role_merge_and_atomic_undo(tmp_path: Path) -> None:
    eng = _seed_claims(tmp_path)

    # Batch move section + atomic undo
    res_move = dispatch_canvas_rpc(
        tmp_path,
        "kg.move_claims_section",
        {"claim_ids": ["C-01", "C-03"], "cluster": "Unified"},
    )
    assert sorted(res_move["updated_ids"]) == ["C-01", "C-03"]
    assert res_move["change_id"]
    assert eng.get_node("C-01").cluster == "Unified"  # type: ignore[union-attr]
    assert eng.get_node("C-03").cluster == "Unified"  # type: ignore[union-attr]

    dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": res_move["change_id"]})
    assert eng.get_node("C-01").cluster == "Model"  # type: ignore[union-attr]
    assert eng.get_node("C-03").cluster == "Readout"  # type: ignore[union-attr]

    # Batch set role + atomic undo
    res_role = dispatch_canvas_rpc(
        tmp_path,
        "kg.set_claims_role",
        {"claim_ids": ["C-02", "C-03"], "priority": "core"},
    )
    assert sorted(res_role["updated_ids"]) == ["C-02", "C-03"]
    assert res_role["change_id"]
    assert eng.get_node("C-02").priority == ClaimPriority.CORE  # type: ignore[union-attr]
    assert eng.get_node("C-03").priority == ClaimPriority.CORE  # type: ignore[union-attr]

    dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": res_role["change_id"]})
    assert eng.get_node("C-02").priority == ClaimPriority.SUPPORTING  # type: ignore[union-attr]
    assert eng.get_node("C-03").priority == ClaimPriority.SUPPORTING  # type: ignore[union-attr]

    # Merge sections + atomic undo
    res_merge = dispatch_canvas_rpc(
        tmp_path,
        "kg.merge_sections",
        {"source_clusters": ["Model", "Readout"], "target_cluster": "Core Physics"},
    )
    assert res_merge["updated_count"] == 3
    assert res_merge["change_id"]
    for cid in ("C-01", "C-02", "C-03"):
        assert eng.get_node(cid).cluster == "Core Physics"  # type: ignore[union-attr]

    dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": res_merge["change_id"]})
    assert eng.get_node("C-01").cluster == "Model"  # type: ignore[union-attr]
    assert eng.get_node("C-03").cluster == "Readout"  # type: ignore[union-attr]


def test_kg_batch_mark_stale_delete_and_edges_with_undo(tmp_path: Path) -> None:
    eng = _seed_claims(tmp_path)

    # Batch mark stale skips archived C-04 cleanly and reverts atomically
    res_stale = dispatch_canvas_rpc(
        tmp_path,
        "kg.mark_claims_stale",
        {"claim_ids": ["C-01", "C-04"], "reason": "Recheck detuning"},
    )
    assert res_stale["marked_ids"] == ["C-01"]
    assert res_stale["skipped_ids"] == ["C-04"]
    assert res_stale["change_id"]
    c1_stale = eng.get_node("C-01")
    assert c1_stale is not None and c1_stale.status == EpistemicStatus.STALE

    dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": res_stale["change_id"]})
    c1_restored = eng.get_node("C-01")
    assert c1_restored is not None and c1_restored.status == EpistemicStatus.DRAFT

    # Add edge (2-claim manual linking) + batch remove edges + atomic undo
    res_add = dispatch_canvas_rpc(
        tmp_path,
        "kg.add_edge",
        {"source": "C-03", "target": "C-01", "kind": "supports", "note": "Agrees to 1%"},
    )
    assert res_add["added"] is True
    assert res_add["change_id"]
    assert any(
        e.source == "C-03" and e.target == "C-01" and e.kind == EdgeKind.SUPPORTS
        for e in eng.list_edges()
    )

    res_rm = dispatch_canvas_rpc(
        tmp_path,
        "kg.remove_edges",
        {
            "edges": [
                {"source": "C-03", "target": "C-01", "kind": "supports"},
                {"source": "C-03", "target": "C-02", "kind": "derived_from"},
            ]
        },
    )
    assert res_rm["removed_count"] == 2
    assert res_rm["change_id"]
    assert not any(e.source == "C-03" for e in eng.list_edges())

    dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": res_rm["change_id"]})
    assert len([e for e in eng.list_edges() if e.source == "C-03"]) == 2

    # Batch delete claims + atomic undo restores deleted claims and neighbor links
    res_del = dispatch_canvas_rpc(
        tmp_path,
        "kg.delete_claims",
        {"claim_ids": ["C-01", "C-02"]},
    )
    assert sorted(res_del["deleted_ids"]) == ["C-01", "C-02"]
    assert res_del["change_id"]
    assert eng.get_node("C-01") is None
    assert eng.get_node("C-02") is None

    dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": res_del["change_id"]})
    assert eng.get_node("C-01") is not None
    assert eng.get_node("C-02") is not None
    assert any(e.source == "C-02" and e.target == "C-01" for e in eng.list_edges())


def test_acpira_bridge_crosscheck_forwards_multiple_claim_ids(tmp_path: Path) -> None:
    captured: list[dict[str, Any]] = []

    def _on_verify(
        prompt: str,
        cwd: str,
        claim_id: str | None,
        *,
        claim_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        captured.append(
            {"prompt": prompt, "cwd": cwd, "claim_id": claim_id, "claim_ids": claim_ids}
        )
        return {"session": "sess-multi", "claim_ids": claim_ids}

    state_path = tmp_path / "bridge.json"
    bridge = AcpiraLocalBridge(
        on_quote=lambda text, cwd, claim_ids: {"ok": True},
        on_verify=_on_verify,
        state_path=state_path,
    )
    bridge.start()
    try:
        res = start_crosscheck_in_acpira(
            "Cross-check 2 claims",
            cwd=tmp_path,
            claim_id="C-01",
            claim_ids=["C-01", "C-02"],
            state_path=state_path,
        )
        assert res["delivered"] is True
        assert len(captured) == 1
        assert captured[0]["claim_id"] == "C-01"
        assert captured[0]["claim_ids"] == ["C-01", "C-02"]
    finally:
        bridge.stop()


def test_studies_and_runs_batch_rpcs_and_multi_quote_drafts(tmp_path: Path) -> None:
    fig_a = tmp_path / "figs" / "fig_a.png"
    fig_b = tmp_path / "figs" / "fig_b.png"
    fig_a.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (24, 24), color=(10, 40, 80)).save(fig_a)
    Image.new("RGB", (24, 24), color=(80, 40, 10)).save(fig_b)

    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="r1",
            name="detuning_0.5",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            logic_hash="aaaa1111bbbb",
            parameters=ParameterSplit(
                physical={"omega_q": 5.0, "detuning": 0.5},
                numerical={"ncut": 20},
            ),
            observables={"chi_mhz": -1.2, "t1_us": 40.0},
            tags=["study:Dispersive Sweep"],
            figures=["figs/fig_a.png"],
        )
    )
    store.log_run(
        RunCard(
            run_id="r2",
            name="detuning_1.0",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.WARN,
            logic_hash="cccc2222dddd",
            parameters=ParameterSplit(
                physical={"omega_q": 5.0, "detuning": 1.0},
                numerical={"ncut": 40},
            ),
            observables={"chi_mhz": -0.6, "t1_us": 55.0},
            tags=["study:Dispersive Sweep"],
            figures=["figs/fig_b.png"],
        )
    )
    store.log_run(
        RunCard(
            run_id="r3",
            name="baseline_run",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(physical={"omega_q": 5.2}, numerical={"ncut": 20}),
            observables={"chi_mhz": -1.0},
            tags=["study:Baseline Check"],
        )
    )

    listing = dispatch_canvas_rpc(tmp_path, "studies.list", {"filter": "active"})
    study_ids = [s["study_id"] for s in listing["studies"]]
    assert len(study_ids) == 2

    # Batch pin & archive studies
    pin_res = dispatch_canvas_rpc(
        tmp_path, "studies.batch_pin", {"study_ids": study_ids, "pinned": True}
    )
    assert pin_res["pinned"] is True
    pinned_list = dispatch_canvas_rpc(tmp_path, "studies.list", {"filter": "pinned"})
    assert len(pinned_list["studies"]) == 2

    arch_res = dispatch_canvas_rpc(
        tmp_path, "studies.batch_archive", {"study_ids": study_ids, "archived": True}
    )
    assert arch_res["archived"] is True
    active_after = dispatch_canvas_rpc(tmp_path, "studies.list", {"filter": "active"})
    assert len(active_after["studies"]) == 0
    dispatch_canvas_rpc(
        tmp_path, "studies.batch_archive", {"study_ids": study_ids, "archived": False}
    )

    # Batch pin runs + run diff
    run_pin_res = dispatch_canvas_rpc(
        tmp_path, "runs.set_pinned", {"run_ids": ["r1", "r2"], "pinned": True}
    )
    assert run_pin_res["run_ids"] == ["r1", "r2"]
    assert store.get_run("r1").pinned is True  # type: ignore[union-attr]
    assert store.get_run("r2").pinned is True  # type: ignore[union-attr]

    sweep_sid = next(s["study_id"] for s in listing["studies"] if "Dispersive" in s["title"])
    diff_res = dispatch_canvas_rpc(
        tmp_path, "runs.diff", {"study_id": sweep_sid, "run_ids": ["r1", "r2"]}
    )
    assert diff_res["constant_physical"] == {"omega_q": 5.0}
    assert diff_res["diff_physical_keys"] == ["detuning"]
    assert diff_res["diff_numerical_keys"] == ["ncut"]
    assert len(diff_res["unique_logic_hashes"]) == 2
    assert diff_res["observable_deltas"]["chi_mhz"]["delta"] == pytest.approx(0.6)

    # Multi-study and multi-figure quote drafts
    svc = WorkbenchService(tmp_path)
    st_drafts = svc.build_quote_drafts(
        "Studies (2)", quote={"kind": "studies", "study_ids": study_ids}
    )
    assert len(st_drafts) == 2
    fig_drafts = svc.build_quote_drafts(
        "Figures (2)", quote={"kind": "figures", "paths": ["figs/fig_a.png", "figs/fig_b.png"]}
    )
    assert len(fig_drafts) == 2
    assert all(d["kind"] == "image" for d in fig_drafts)
