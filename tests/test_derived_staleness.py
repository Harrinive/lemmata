from __future__ import annotations

import json
from pathlib import Path

import pytest
from lemmata_core import (
    AgentInvocationResult,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    LoopConfig,
    VerificationContract,
    save_conventions,
)
from lemmata_core.codehash import compute_python_logic_hash
from lemmata_kg import (
    KnowledgeGraphEngine,
    LensSpec,
    analyze_knowledge_graph,
    compute_research_frontier,
    project_lens,
    run_single_cycle,
)
from lemmata_kg.curator import run_stage_a
from lemmata_kg.staleness import claim_content_sha256
from lemmata_verify import PhysicsVerificationGate


def _require_node(eng: KnowledgeGraphEngine, cid: str) -> ClaimNode:
    node = eng.get_node(cid)
    assert node is not None, f"Expected claim node {cid!r}"
    return node


def _require_claim(eng: KnowledgeGraphEngine, cid: str) -> tuple[ClaimNode, list[KnowledgeEdge]]:
    claim = eng.store.read_claim(cid)
    assert claim is not None, f"Expected claim file {cid!r}"
    return claim


def _seed_chain(tmp_path: Path, ids: tuple[str, ...] = ("A", "B", "C", "D")) -> KnowledgeGraphEngine:
    kg = KnowledgeGraphEngine(tmp_path)
    for idx, cid in enumerate(ids):
        kg.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.ASSUMPTION if idx == 0 else ClaimKind.ANALYTIC,
                title=f"Claim {cid}",
                statement=f"Original statement {cid}.",
                status=EpistemicStatus.ACCEPTED,
            ),
            actor="human",
        )
    for prev_id, curr_id in zip(ids, ids[1:], strict=False):
        kg.add_edge(KnowledgeEdge(source=curr_id, target=prev_id, kind=EdgeKind.DEPENDS_ON))
    return kg


@pytest.mark.unit
def test_derived_staleness_never_rewrites_downstream_markdown_and_recovers_on_revert(
    tmp_path: Path,
) -> None:
    kg = _seed_chain(tmp_path, ("A", "B", "C", "D"))
    a_before = kg.store.claim_path("A").read_bytes()
    down_before = {cid: kg.store.claim_path(cid).read_bytes() for cid in ("B", "C", "D")}

    kg.upsert_node(
        _require_node(kg, "A").model_copy(update={"statement": "Revised premise A."}),
        actor="human",
    )
    chg_id = kg.list_change_history(limit=1)["changes"][0]["change_id"]
    for cid, raw in down_before.items():
        assert kg.store.claim_path(cid).read_bytes() == raw
        assert _require_claim(kg, cid)[0].status == EpistemicStatus.ACCEPTED

    smap = kg.get_staleness_map()
    assert smap["A"].level == "fresh"
    assert smap["B"].level == "direct"
    assert smap["B"].severity == "soft"
    assert smap["C"].level == "indirect"
    assert smap["C"].waiting_on == ["B"]
    assert smap["D"].level == "indirect"
    assert smap["D"].waiting_on == ["B"]

    kg.revert_change(chg_id, actor="researcher")
    smap_after_undo = kg.get_staleness_map()
    for cid in ("A", "B", "C", "D"):
        assert smap_after_undo[cid].level == "fresh"

    a_path = kg.store.claim_path("A")
    a_path.write_text(
        a_path.read_text(encoding="utf-8").replace("Original statement A.", "Offline edit."),
        encoding="utf-8",
    )
    assert kg.get_claim_staleness("B").level == "direct"
    assert kg.get_claim_staleness("C").level == "indirect"
    assert kg.get_claim_staleness("D").level == "indirect"

    a_path.write_bytes(a_before)
    smap_after_checkout = kg.get_staleness_map()
    for cid in ("A", "B", "C", "D"):
        assert smap_after_checkout[cid].level == "fresh"
    for cid, raw in down_before.items():
        assert kg.store.claim_path(cid).read_bytes() == raw


@pytest.mark.unit
def test_one_hop_early_cutoff_confirm_clears_indirect_undo_restores_and_edit_advances(
    tmp_path: Path,
) -> None:
    kg = _seed_chain(tmp_path, ("A", "B", "C", "D"))
    b_before = kg.store.claim_path("B").read_bytes()

    kg.upsert_node(
        _require_node(kg, "A").model_copy(update={"statement": "Updated A."}),
        actor="human",
    )
    smap = kg.get_staleness_map()
    assert smap["B"].level == "direct"
    assert smap["B"].severity == "soft"
    assert smap["B"].direct_root_ids == ["A"]
    assert smap["C"].level == "indirect"
    assert smap["C"].waiting_on == ["B"]
    assert smap["C"].direct_root_ids == ["A"]
    assert smap["D"].level == "indirect"
    assert smap["D"].waiting_on == ["B"]

    accept_res = kg.accept_claim("B", actor="researcher")
    assert accept_res["status"] == "accepted"
    assert accept_res["confirmed_staleness"] is True
    assert accept_res["cleared_indirect"] == ["C", "D"]
    assert isinstance(accept_res["change_id"], str) and accept_res["change_id"]
    assert kg.store.claim_path("B").read_bytes() == b_before
    for cid in ("A", "B", "C", "D"):
        assert kg.get_claim_staleness(cid).level == "fresh"

    noop = kg.accept_claim("B", actor="researcher")
    assert noop["confirmed_staleness"] is False
    assert noop["cleared_indirect"] == []

    kg.revert_change(accept_res["change_id"], actor="researcher")
    smap_restored = kg.get_staleness_map()
    assert smap_restored["B"].level == "direct"
    assert smap_restored["C"].level == "indirect"
    assert smap_restored["C"].waiting_on == ["B"]
    assert smap_restored["D"].level == "indirect"
    assert smap_restored["D"].waiting_on == ["B"]

    kg.upsert_node(
        _require_node(kg, "B").model_copy(update={"statement": "Revised B to match updated A."}),
        actor="human",
    )
    smap_adv = kg.get_staleness_map()
    assert smap_adv["A"].level == "fresh"
    assert smap_adv["B"].level == "fresh"
    assert smap_adv["C"].level == "direct"
    assert smap_adv["C"].severity == "soft"
    assert smap_adv["D"].level == "indirect"
    assert smap_adv["D"].waiting_on == ["C"]
    assert smap_adv["D"].direct_root_ids == ["B"]


@pytest.mark.unit
@pytest.mark.parametrize(
    "bridge_kind,bridge_priority,bridge_status",
    [
        (ClaimKind.ANALYTIC, ClaimPriority.SUPPORTING, EpistemicStatus.WORKING),
        (ClaimKind.ANALYTIC, ClaimPriority.ARCHIVED, EpistemicStatus.ACCEPTED),
        (ClaimKind.ANALYTIC, ClaimPriority.SUPPORTING, EpistemicStatus.REFUTED),
        (ClaimKind.ANALYTIC, ClaimPriority.SUPPORTING, EpistemicStatus.SUPERSEDED),
        (ClaimKind.ANALYTIC, ClaimPriority.SUPPORTING, EpistemicStatus.QUARANTINED),
        (ClaimKind.QUESTION, ClaimPriority.SUPPORTING, EpistemicStatus.WORKING),
    ],
)
def test_ineligible_bridge_traversal_reaches_first_verified_checkpoint(
    tmp_path: Path,
    bridge_kind: ClaimKind,
    bridge_priority: ClaimPriority,
    bridge_status: EpistemicStatus,
) -> None:
    kg = KnowledgeGraphEngine(tmp_path)
    kg.upsert_node(
        ClaimNode(id="A", kind=ClaimKind.ASSUMPTION, title="A", statement="Orig A", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    kg.upsert_node(
        ClaimNode(
            id="P",
            kind=bridge_kind,
            title="Bridge P",
            statement="Bridge",
            priority=bridge_priority,
            status=bridge_status,
        ),
        actor="human",
    )
    kg.upsert_node(
        ClaimNode(id="C", kind=ClaimKind.ANALYTIC, title="C", statement="Orig C", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    kg.upsert_node(
        ClaimNode(id="D", kind=ClaimKind.ANALYTIC, title="D", statement="Orig D", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    kg.add_edge(KnowledgeEdge(source="C", target="P", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="D", target="C", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="P", target="A", kind=EdgeKind.DEPENDS_ON))

    bytes_before = {cid: kg.store.claim_path(cid).read_bytes() for cid in ("P", "C", "D")}
    kg.upsert_node(
        _require_node(kg, "A").model_copy(update={"statement": "Changed A"}),
        actor="human",
    )
    for cid, raw in bytes_before.items():
        assert kg.store.claim_path(cid).read_bytes() == raw

    smap = kg.get_staleness_map()
    assert smap["P"].level == "fresh"
    assert smap["C"].level == "direct"
    assert smap["D"].level == "indirect"
    assert smap["D"].waiting_on == ["C"]


@pytest.mark.unit
def test_editorial_edits_preserve_freshness_preserve_prior_drift_and_ignore_invalidating_status(
    tmp_path: Path,
) -> None:
    kg = _seed_chain(tmp_path, ("A", "B", "C"))

    kg.upsert_node(
        _require_node(kg, "A").model_copy(update={"statement": "Original statement A (clarified)."}),
        actor="human",
        editorial=True,
    )
    kg.upsert_node(
        _require_node(kg, "A").model_copy(update={"statement": "Original statement A (polished again)."}),
        actor="human",
        editorial=True,
    )
    assert kg.get_claim_staleness("B").level == "fresh"
    assert kg.get_claim_staleness("C").level == "fresh"

    pr_ed = kg.propose_refactor(
        "Polish wording of A",
        "Clarify symbol notation without changing mathematical meaning",
        [
            {
                "op": "update_node",
                "node_id": "A",
                "editorial": True,
                "fields": {"statement": "Original statement A (PR wording tweak)."},
            }
        ],
    )
    kg.apply_proposal(pr_ed.proposal_id, actor="researcher")
    assert kg.get_claim_staleness("B").level == "fresh"
    assert kg.get_claim_staleness("C").level == "fresh"

    kg.upsert_node(
        _require_node(kg, "A").model_copy(update={"statement": "Substantive regime shift: N >= 200."}),
        actor="human",
        editorial=False,
    )
    assert kg.get_claim_staleness("B").level == "direct"
    assert kg.get_claim_staleness("B").severity == "soft"

    kg.upsert_node(
        _require_node(kg, "A").model_copy(update={"statement": "Substantive regime shift: $N \\ge 200$."}),
        actor="human",
        editorial=True,
    )
    assert kg.get_claim_staleness("B").level == "direct"
    assert kg.get_claim_staleness("C").level == "indirect"

    kg.accept_claim("B", actor="researcher")
    assert kg.get_claim_staleness("B").level == "fresh"

    for bad_status, expected_kind in (
        (EpistemicStatus.REFUTED, "upstream_refuted"),
        (EpistemicStatus.SUPERSEDED, "upstream_superseded"),
        (EpistemicStatus.QUARANTINED, "upstream_quarantined"),
        (EpistemicStatus.STALE, "upstream_stale"),
    ):
        kg.accept_claim("A", actor="researcher")
        kg.accept_claim("B", actor="researcher")
        assert kg.get_claim_staleness("B").level == "fresh"
        kg.upsert_node(
            _require_node(kg, "A").model_copy(update={"status": bad_status}),
            actor="human",
            editorial=True,
        )
        st_b = kg.get_claim_staleness("B")
        assert st_b.level == "direct"
        assert st_b.severity == "hard"
        assert any(c.kind == expected_kind for c in st_b.causes)


@pytest.mark.unit
def test_severity_tiers_frontier_sorting_organizer_and_loop_reverification(tmp_path: Path) -> None:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz"),
        tmp_path / "lemmata/conventions.yaml",
    )
    solver = tmp_path / "solver.py"
    solver.write_text("def energy(x):\n    return 2 * x\n", encoding="utf-8")
    pin = compute_python_logic_hash(solver)
    receipt = PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id="c1", title="C1"),
        metrics={"energy": 1.0},
        source_files=[solver],
    )

    kg = KnowledgeGraphEngine(tmp_path)
    for cid, kind, prio, arts in (
        ("S-UP", ClaimKind.ASSUMPTION, ClaimPriority.SUPPORTING, [ArtifactRef(file="solver.py")]),
        ("S-MID", ClaimKind.ANALYTIC, ClaimPriority.CORE, [ArtifactRef(file="solver.py")]),
        ("S-LEAF", ClaimKind.ANALYTIC, ClaimPriority.SUPPORTING, [ArtifactRef(file="solver.py")]),
        ("H-UP", ClaimKind.ASSUMPTION, ClaimPriority.SUPPORTING, [ArtifactRef(file="solver.py", logic_hash=pin)]),
        ("H-MID", ClaimKind.ANALYTIC, ClaimPriority.CORE, [ArtifactRef(file="solver.py")]),
        ("H-LEAF", ClaimKind.ANALYTIC, ClaimPriority.SUPPORTING, [ArtifactRef(file="solver.py")]),
        (
            "R-NUM",
            ClaimKind.NUMERIC,
            ClaimPriority.SUPPORTING,
            [ArtifactRef(file=f".lemmata/receipts/{receipt.receipt_id}.json", role="verification_receipt")],
        ),
        ("R-CHILD", ClaimKind.ANALYTIC, ClaimPriority.SUPPORTING, [ArtifactRef(file="solver.py")]),
    ):
        kg.upsert_node(
            ClaimNode(
                id=cid,
                kind=kind,
                title=f"Claim {cid}",
                statement=f"Statement {cid}.",
                status=EpistemicStatus.ACCEPTED,
                priority=prio,
                artifacts=arts,
            ),
            actor="human",
        )
    kg.add_edge(KnowledgeEdge(source="S-MID", target="S-UP", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="S-LEAF", target="S-MID", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="H-MID", target="H-UP", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="H-LEAF", target="H-MID", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="R-CHILD", target="R-NUM", kind=EdgeKind.DEPENDS_ON))

    kg.upsert_node(
        _require_node(kg, "S-UP").model_copy(update={"statement": "Tightened soft bound."}),
        actor="human",
    )
    kg.refute_claim("H-UP", "Counterexample falsified H-UP", actor="human")

    frontier = compute_research_frontier(tmp_path, engine=kg)
    stale_items = [item for item in frontier.verify_queue if item.reason == "stale_root"]
    assert [item.claim_id for item in stale_items] == ["H-MID", "S-MID"]
    assert stale_items[0].staleness_severity == "hard"
    assert any(c.kind == "upstream_refuted" for c in stale_items[0].drift_causes)
    assert stale_items[1].staleness_severity == "soft"
    assert any(c.kind == "upstream_edited" for c in stale_items[1].drift_causes)
    assert frontier.lens_ready is False

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert "S-MID" in audit.epistemic_tension_ids
    assert "H-MID" in audit.epistemic_tension_ids
    proj = project_lens(kg, LensSpec(id="main", title="Main", spine=["S-MID", "H-MID"]))
    assert set(proj.audit_blocked) >= {"S-MID", "H-MID"}

    solver.write_text("def energy(x):\n    return 2 + x\n", encoding="utf-8")
    stage_a = run_stage_a(tmp_path, engine=kg)
    assert "R-NUM" in stage_a.stale_flagged
    assert "R-CHILD" in stage_a.stale_flagged
    st_r_child = kg.get_claim_staleness("R-CHILD")
    assert st_r_child.level == "direct"
    assert st_r_child.severity == "hard"
    assert any(c.kind == "receipt_drift" for c in st_r_child.causes)
    assert run_stage_a(tmp_path, engine=kg).stale_flagged == []

    s_mid_before = kg.store.claim_path("S-MID").read_bytes()
    outcome = run_single_cycle(
        tmp_path,
        LoopConfig(
            max_wall_seconds=30,
            cycle_timeout_seconds=15,
            max_cluster_jobs=0,
            mode="autonomous",
            intent="verify_lens",
            target_id="S-MID",
        ),
        runner=lambda *args: AgentInvocationResult(0, "Confirmed S-MID still holds.", "", 0),
        verifier_runner=lambda *args: AgentInvocationResult(
            0,
            json.dumps({"verdict": "verified", "rationale": "Checked under updated S-UP.", "missing_checks": []}),
            "",
            0,
        ),
        system_context="",
    )
    assert outcome.verifier_verdict == "verified"
    assert outcome.commit_action == "direct"
    assert kg.store.claim_path("S-MID").read_bytes() == s_mid_before
    assert kg.get_claim_staleness("S-MID").level == "fresh"
    assert kg.get_claim_staleness("S-LEAF").level == "fresh"


@pytest.mark.unit
def test_bugfix_reconcile_ignores_supports_edges_and_apply_proposal_excludes_touched_peers(
    tmp_path: Path,
) -> None:
    kg = KnowledgeGraphEngine(tmp_path)
    for cid in ("A", "B", "C", "SUP-TARGET"):
        kg.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.ANALYTIC,
                title=f"Claim {cid}",
                statement=f"Original {cid}.",
                status=EpistemicStatus.ACCEPTED,
            ),
            actor="human",
        )
    kg.add_edge(KnowledgeEdge(source="B", target="A", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="C", target="B", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="A", target="SUP-TARGET", kind=EdgeKind.SUPPORTS))

    a_path = kg.store.claim_path("A")
    a_path.write_text(
        a_path.read_text(encoding="utf-8").replace("Original A.", "Edited on disk."),
        encoding="utf-8",
    )
    rec = kg.reconcile_claims()
    assert rec["stale_claim_ids"] == ["B"]
    assert kg.get_claim_staleness("SUP-TARGET").level == "fresh"
    assert kg.get_claim_staleness("B").level == "direct"
    assert kg.get_claim_staleness("C").level == "indirect"

    kg.accept_claim("B", actor="researcher")
    assert kg.get_claim_staleness("B").level == "fresh"
    assert kg.get_claim_staleness("C").level == "fresh"

    pr = kg.propose_refactor(
        "Jointly update A and B",
        "Keep B synchronized with A update",
        [
            {"op": "update_node", "node_id": "A", "fields": {"statement": "Joint v2 A."}},
            {"op": "update_node", "node_id": "B", "fields": {"statement": "Joint v2 B."}},
        ],
    )
    kg.apply_proposal(pr.proposal_id, actor="researcher")
    smap = kg.get_staleness_map()
    assert smap["A"].level == "fresh"
    assert smap["B"].level == "fresh"
    assert smap["C"].level == "direct"
    assert smap["C"].severity == "soft"
    assert smap["SUP-TARGET"].level == "fresh"


@pytest.mark.unit
def test_legacy_v1_claim_observations_migrates_losslessly_and_catches_pending_edits(
    tmp_path: Path,
) -> None:
    kg = _seed_chain(tmp_path, ("A", "B", "C"))
    kg.upsert_node(
        ClaimNode(
            id="SUP",
            kind=ClaimKind.ANALYTIC,
            title="Corroborated target",
            statement="Orig SUP.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    kg.add_edge(KnowledgeEdge(source="A", target="SUP", kind=EdgeKind.SUPPORTS))

    obs_path = tmp_path / ".lemmata" / "claim_observations.json"
    v1_payload = {
        "version": 1,
        "claims": {
            "A": {
                "content": claim_content_sha256(_require_node(kg, "A")),
                "status": "verified",
                "causal": [["A", "SUP"]],
            },
            "B": {
                "content": claim_content_sha256(_require_node(kg, "B")),
                "status": "verified",
                "causal": [["A", "B"]],
            },
            "C": {
                "content": claim_content_sha256(_require_node(kg, "C")),
                "status": "verified",
                "causal": [["B", "C"]],
            },
            "SUP": {
                "content": claim_content_sha256(_require_node(kg, "SUP")),
                "status": "verified",
                "causal": [],
            },
        },
    }
    obs_path.write_text(json.dumps(v1_payload, sort_keys=True) + "\n", encoding="utf-8")

    a_path = kg.store.claim_path("A")
    a_path.write_text(
        a_path.read_text(encoding="utf-8").replace("Original statement A.", "Offline v1->v2 edit."),
        encoding="utf-8",
    )
    b_before = kg.store.claim_path("B").read_bytes()

    restarted = KnowledgeGraphEngine(tmp_path)
    rec = restarted.reconcile_claims()
    assert rec["baseline_only"] is False
    assert rec["changed_claim_ids"] == ["A"]
    assert rec["stale_claim_ids"] == ["B"]
    assert rec["indirect_claim_ids"] == ["C"]

    migrated = json.loads(obs_path.read_text(encoding="utf-8"))
    assert migrated["version"] == 2
    assert kg.store.claim_path("B").read_bytes() == b_before
    smap = restarted.get_staleness_map()
    assert smap["B"].level == "direct"
    assert smap["B"].severity == "soft"
    assert smap["C"].level == "indirect"
    assert smap["C"].waiting_on == ["B"]
    assert smap["SUP"].level == "fresh"


@pytest.mark.unit
def test_confirming_child_while_parent_stays_explicit_stale_keeps_subtree_fresh_until_parent_edited(
    tmp_path: Path,
) -> None:
    kg = _seed_chain(tmp_path, ("A", "B", "C"))
    kg.upsert_node(
        ClaimNode(id="P", kind=ClaimKind.ANALYTIC, title="Bridge", statement="Draft.", status=EpistemicStatus.WORKING),
        actor="human",
    )
    kg.upsert_node(
        ClaimNode(id="B2", kind=ClaimKind.ANALYTIC, title="Claim B2", statement="B2.", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    kg.upsert_node(
        ClaimNode(id="C2", kind=ClaimKind.ANALYTIC, title="Claim C2", statement="C2.", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    kg.add_edge(KnowledgeEdge(source="P", target="A", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="B2", target="P", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="C2", target="B2", kind=EdgeKind.DEPENDS_ON))

    kg.upsert_node(
        ClaimNode(id="X", kind=ClaimKind.ASSUMPTION, title="Claim X", statement="Orig X.", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    kg.upsert_node(
        ClaimNode(id="D", kind=ClaimKind.ANALYTIC, title="Claim D", statement="Orig D.", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    kg.add_edge(KnowledgeEdge(source="D", target="X", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="B", target="D", kind=EdgeKind.DEPENDS_ON))

    kg.mark_claim_stale("A", reason="Parent needs recheck", actor="researcher")
    smap_stale = kg.get_staleness_map()
    assert smap_stale["A"].level == "direct"
    assert smap_stale["B"].level == "direct"
    assert smap_stale["C"].level == "indirect"
    assert smap_stale["C"].waiting_on == ["B"]
    assert smap_stale["B2"].level == "direct"
    assert smap_stale["C2"].level == "indirect"
    assert smap_stale["C2"].waiting_on == ["B2"]

    res_b = kg.accept_claim("B", actor="researcher")
    assert res_b["confirmed_staleness"] is True
    assert res_b["cleared_indirect"] == ["C"]
    res_b2 = kg.accept_claim("B2", actor="researcher")
    assert res_b2["confirmed_staleness"] is True
    assert res_b2["cleared_indirect"] == ["C2"]

    smap_confirmed = kg.get_staleness_map()
    assert _require_node(kg, "A").status == EpistemicStatus.STALE
    assert smap_confirmed["A"].level == "direct"
    assert smap_confirmed["B"].level == "fresh"
    assert smap_confirmed["C"].level == "fresh"
    assert smap_confirmed["B2"].level == "fresh"
    assert smap_confirmed["C2"].level == "fresh"

    kg.upsert_node(
        _require_node(kg, "X").model_copy(update={"statement": "Changed X."}),
        actor="human",
    )
    smap_diamond = kg.get_staleness_map()
    assert smap_diamond["D"].level == "direct"
    assert smap_diamond["B"].level == "indirect"
    assert smap_diamond["B"].waiting_on == ["D"]
    assert smap_diamond["C"].level == "indirect"
    assert smap_diamond["C"].waiting_on == ["D"]

    kg.accept_claim("D", actor="researcher")
    assert kg.get_claim_staleness("B").level == "fresh"
    assert kg.get_claim_staleness("C").level == "fresh"

    kg.upsert_node(
        _require_node(kg, "A").model_copy(update={"statement": "Substantively revised A."}),
        actor="human",
    )
    smap_edited = kg.get_staleness_map()
    assert smap_edited["B"].level == "direct"
    assert smap_edited["C"].level == "indirect"
    assert smap_edited["C"].waiting_on == ["B"]
    assert smap_edited["B2"].level == "direct"
    assert smap_edited["C2"].level == "indirect"
    assert smap_edited["C2"].waiting_on == ["B2"]


@pytest.mark.unit
def test_workbench_service_graph_feed_counts_and_rpc_apply_proposal_staleness(
    tmp_path: Path,
) -> None:
    from lemmata_cli.view_server import dispatch_canvas_rpc
    from lemmata_cli.workbench_service import WorkbenchService

    kg = KnowledgeGraphEngine(tmp_path)
    for cid, title in (
        ("S-UP", "Soft upstream"),
        ("S-MID", "Zeta soft child"),
        ("S-LEAF", "Soft indirect leaf"),
        ("H-UP", "Hard upstream"),
        ("H-MID", "Alpha hard child"),
        ("H-LEAF", "Hard indirect leaf"),
        ("FRESH", "Independent verified"),
    ):
        kg.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.ANALYTIC,
                title=title,
                statement=f"Statement for {cid}.",
                status=EpistemicStatus.ACCEPTED,
            ),
            actor="human",
        )
    kg.add_edge(KnowledgeEdge(source="S-MID", target="S-UP", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="S-LEAF", target="S-MID", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="H-MID", target="H-UP", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="H-LEAF", target="H-MID", kind=EdgeKind.DEPENDS_ON))

    kg.upsert_node(
        _require_node(kg, "S-UP").model_copy(update={"statement": "Soft revised S-UP."}),
        actor="human",
    )
    kg.refute_claim("H-UP", "Refuted H-UP", actor="human")

    svc = WorkbenchService(tmp_path)
    overview = svc.get_knowledge_overview_counts()
    assert overview == {
        "total": 7,
        "stale": 2,
        "stale_hard": 1,
        "stale_soft": 1,
        "stale_indirect": 2,
        "edges": 4,
    }

    graph = svc.get_knowledge_graph()
    assert graph["counts"]["stale"] == 2
    assert graph["counts"]["stale_hard"] == 1
    assert graph["counts"]["stale_soft"] == 1
    assert graph["counts"]["stale_indirect"] == 2
    assert graph["counts"]["accepted"] == 4
    assert graph["counts"]["refuted"] == 1

    gnodes = {n["id"]: n for n in graph["nodes"]}
    assert gnodes["H-MID"]["status"] == "accepted"
    assert gnodes["H-MID"]["effective_status"] == "stale"
    assert gnodes["H-MID"]["staleness"]["level"] == "direct"
    assert gnodes["H-MID"]["staleness"]["severity"] == "hard"
    assert gnodes["S-MID"]["status"] == "accepted"
    assert gnodes["S-MID"]["effective_status"] == "stale"
    assert gnodes["S-MID"]["staleness"]["level"] == "direct"
    assert gnodes["S-MID"]["staleness"]["severity"] == "soft"
    assert gnodes["S-LEAF"]["status"] == "accepted"
    assert gnodes["S-LEAF"]["effective_status"] == "accepted"
    assert gnodes["S-LEAF"]["staleness"]["level"] == "indirect"
    assert gnodes["S-LEAF"]["staleness"]["waiting_on"] == ["S-MID"]

    ordered_ids = [n["id"] for n in graph["nodes"]]
    assert ordered_ids.index("H-MID") < ordered_ids.index("S-MID")

    feed_stale = svc.get_knowledge_feed(status_filter="stale", group_by="status")
    stale_items = [it for grp in feed_stale["groups"] for it in grp["items"]]
    assert [it["id"] for it in stale_items] == ["H-MID", "S-MID"]
    assert all(it["is_stale"] is True and it["effective_status"] == "stale" for it in stale_items)
    assert feed_stale["groups"][0]["label"] == "Stale"

    acc = dispatch_canvas_rpc(tmp_path, "kg.accept_claim", {"claim_id": "S-MID"})
    assert acc["confirmed_staleness"] is True
    assert acc["cleared_indirect"] == ["S-LEAF"]

    pr_quiet = kg.propose_refactor(
        "Polish S-UP",
        "Wording tweak",
        [{"op": "update_node", "node_id": "S-UP", "fields": {"statement": "Soft revised S-UP (polished)."}}],
    )
    dispatch_canvas_rpc(
        tmp_path,
        "kg.apply_proposal",
        {"proposal_id": pr_quiet.proposal_id, "propagate_staleness": False},
    )
    assert kg.get_claim_staleness("S-MID").level == "fresh"
    assert kg.get_claim_staleness("S-LEAF").level == "fresh"

    pr_loud = kg.propose_refactor(
        "Change S-UP science",
        "New parameter regime",
        [{"op": "update_node", "node_id": "S-UP", "fields": {"statement": "Substantive regime change."}}],
    )
    dispatch_canvas_rpc(tmp_path, "kg.apply_proposal", {"proposal_id": pr_loud.proposal_id})
    assert kg.get_claim_staleness("S-MID").level == "direct"
    assert kg.get_claim_staleness("S-LEAF").level == "indirect"

    mark_rep = dispatch_canvas_rpc(
        tmp_path, "kg.mark_claim_stale", {"claim_id": "S-UP", "reason": "Manual audit"}
    )
    assert mark_rep["severity"] == "hard"
    assert mark_rep["directly_affected"] == ["S-MID"]
    assert mark_rep["indirectly_affected"] == ["S-LEAF"]

    import subprocess
    import sys

    plugin_dir = Path(__file__).resolve().parents[1] / "plugins" / "lemmata"
    pr_rt = kg.propose_refactor(
        "Polish S-UP via runtime",
        "Notation tweak",
        [{"op": "update_node", "node_id": "S-UP", "fields": {"statement": "Substantive regime change (rt)."}}],
    )
    rpc_payload = "\n".join(
        json.dumps(req)
        for req in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "rpc/kg.accept_claim",
                "params": {"params": {"cwd": str(tmp_path), "claim_id": "S-MID"}, "from": "panel"},
            },
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "rpc/kg.apply_proposal",
                "params": {
                    "params": {
                        "cwd": str(tmp_path),
                        "proposal_id": pr_rt.proposal_id,
                        "propagate_staleness": False,
                    },
                    "from": "panel",
                },
            },
            {"jsonrpc": "2.0", "id": 4, "method": "shutdown", "params": {}},
        ]
    ) + "\n"
    proc = subprocess.run(
        [sys.executable, "runtime.py"],
        cwd=plugin_dir,
        input=rpc_payload,
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    by_id = {
        r["id"]: r["result"]
        for r in (json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip())
    }
    assert by_id[2]["confirmed_staleness"] is True
    assert by_id[2]["cleared_indirect"] == ["S-LEAF"]
    assert by_id[3]["applied_ids"] == ["S-UP"]
    assert kg.get_claim_staleness("S-MID").level == "fresh"
    assert kg.get_claim_staleness("S-LEAF").level == "fresh"


@pytest.mark.unit
def test_mcp_editorial_staleness_claim_effects_and_query_preflight(tmp_path: Path) -> None:
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    (tmp_path / "notes.tex").write_text("Proof.\n", encoding="utf-8")
    srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools = srv._tool_manager._tools

    r0 = tools["record_claims"].fn(
        claims=[
            {
                "id": "A",
                "kind": "analytic",
                "title": "Base analytic bound",
                "statement": "Original bound A.",
                "status": "proposed",
                "artifacts": [{"file": "notes.tex"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert r0["created"] == ["A"]
    kg = KnowledgeGraphEngine(tmp_path)
    kg.upsert_node(
        ClaimNode(
            id="B",
            kind=ClaimKind.ANALYTIC,
            title="Child lemma B",
            statement="Follows from A.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        actor="human",
        edges=[KnowledgeEdge(source="B", target="A", kind=EdgeKind.DEPENDS_ON)],
    )
    kg.upsert_node(
        ClaimNode(
            id="C",
            kind=ClaimKind.ANALYTIC,
            title="Grandchild corollary C",
            statement="Follows from B.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        actor="human",
        edges=[KnowledgeEdge(source="C", target="B", kind=EdgeKind.DEPENDS_ON)],
    )

    r_ed = tools["record_claims"].fn(
        claims=[
            {
                "id": "A",
                "kind": "analytic",
                "title": "Base analytic bound",
                "statement": "Original bound A (clarified notation).",
                "status": "proposed",
                "artifacts": [{"file": "notes.tex"}],
                "editorial": True,
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in r_ed
    assert r_ed["updated"] == ["A"]
    assert "B" not in r_ed["claim_effects"]
    assert kg.get_claim_staleness("B").level == "fresh"
    assert kg.get_claim_staleness("C").level == "fresh"

    r_prot_ed = tools["record_claims"].fn(
        claims=[
            {
                "id": "B",
                "kind": "analytic",
                "title": "Child lemma B",
                "statement": "Follows from A. Added notation note.",
                "status": "verified",
                "artifacts": [{"file": "notes.tex"}],
                "editorial": True,
            }
        ],
        workspace=str(tmp_path),
    )
    assert len(r_prot_ed["routed_to_proposals"]) == 1
    prot_pid = r_prot_ed["routed_to_proposals"][0]["proposal_id"]
    kg.apply_proposal(prot_pid, actor="researcher")
    assert kg.get_claim_staleness("C").level == "fresh"

    pr_ed = tools["propose_knowledge_refactor"].fn(
        title="Clarify B wording",
        rationale="Fix notation typo",
        editorial=True,
        operations=[
            {
                "op": "update_node",
                "node_id": "B",
                "fields": {"statement": "Follows from A (symbol clarified)."},
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in pr_ed
    kg.apply_proposal(pr_ed["proposal_id"], actor="researcher")
    assert kg.get_claim_staleness("C").level == "fresh"

    b_bytes = kg.store.claim_path("B").read_bytes()
    r_sub = tools["record_claims"].fn(
        claims=[
            {
                "id": "A",
                "kind": "analytic",
                "title": "Base analytic bound",
                "statement": "New tighter bound A2.",
                "status": "proposed",
                "artifacts": [{"file": "notes.tex"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert r_sub["updated"] == ["A"]
    assert kg.store.claim_path("B").read_bytes() == b_bytes
    assert r_sub["claim_effects"]["B"]["status"] == "stale"
    assert r_sub["claim_effects"]["B"]["stored_status"] == "accepted"
    assert r_sub["claim_effects"]["B"]["staleness_level"] == "direct"
    assert r_sub["claim_effects"]["B"]["staleness_severity"] == "soft"
    assert any(c["kind"] == "upstream_edited" for c in r_sub["claim_effects"]["B"]["drift_causes"])

    preflight = tools["query_knowledge"].fn(
        workspace=str(tmp_path),
        query="Child lemma",
        include_conventions=True,
    )
    assert preflight["stale_count"] == 1
    assert any(c["id"] == "B" and c["status"] == "stale" for c in preflight["matching_claims"])


@pytest.mark.unit
def test_hooks_mentions_and_preflight_backtracks_surface_derived_staleness(
    tmp_path: Path,
) -> None:
    from lemmata_cli.workbench_service import WorkbenchService
    from lemmata_core.hooks.preflight_backtracks import main as preflight_main

    kg = KnowledgeGraphEngine(tmp_path)
    kg.upsert_node(
        ClaimNode(
            id="A-ROOT",
            kind=ClaimKind.ASSUMPTION,
            title="Dispersive regime assumption",
            statement="Weak coupling premise.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
        ),
        actor="human",
    )
    kg.upsert_node(
        ClaimNode(
            id="B-DERIVED",
            kind=ClaimKind.ANALYTIC,
            title="Dispersive frequency shift formula",
            statement="Derived shift from A-ROOT.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
        ),
        actor="human",
        edges=[KnowledgeEdge(source="B-DERIVED", target="A-ROOT", kind=EdgeKind.DEPENDS_ON)],
    )
    kg.upsert_node(
        ClaimNode(
            id="C-INDIRECT",
            kind=ClaimKind.ANALYTIC,
            title="Readout fidelity ceiling estimate",
            statement="Downstream consequence of B-DERIVED.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
        ),
        actor="human",
        edges=[KnowledgeEdge(source="C-INDIRECT", target="B-DERIVED", kind=EdgeKind.DEPENDS_ON)],
    )

    kg.upsert_node(
        _require_node(kg, "A-ROOT").model_copy(update={"statement": "Revised strong coupling premise."}),
        actor="human",
    )
    assert _require_node(kg, "B-DERIVED").status == EpistemicStatus.ACCEPTED

    svc = WorkbenchService(tmp_path)

    claim_entries = svc.search_mention_items("claims", "")
    ids_order = [it["id"] for it in claim_entries]
    assert ids_order.index("B-DERIVED") < ids_order.index("A-ROOT")
    by_id = {it["id"]: it for it in claim_entries}
    assert "stale" in by_id["B-DERIVED"]["detail"]
    assert by_id["B-DERIVED"]["icon"] == "bookmark"
    assert by_id["A-ROOT"]["icon"] == "check-circle"
    assert [it["id"] for it in svc.search_mention_items("claims", "stale")] == ["B-DERIVED"]

    draft = svc.resolve_mention_draft("claims", "B-DERIVED")
    assert draft is not None
    assert "Status: stale" in draft["text"]

    turn1 = svc.check_prompt_hooks(
        prompt_text="Recompute the dispersive frequency shift formula.",
        session_id="sess-derived-1",
        is_first_turn=True,
        quoted_claim_ids=["B-DERIVED"],
    )
    assert turn1 is not None
    assert "(analytic, stale)" in turn1["context"]
    assert "[B-DERIVED] (stale)" in turn1["context"]

    turn2 = svc.check_prompt_hooks(
        prompt_text="Check the dispersive frequency shift formula again.",
        session_id="sess-derived-2",
        is_first_turn=False,
    )
    assert turn2 is not None
    assert "B-DERIVED [stale]" in turn2["context"]

    import io
    from contextlib import redirect_stdout

    buf_b = io.StringIO()
    with redirect_stdout(buf_b):
        rc_b = preflight_main(
            ["--cwd", str(tmp_path), "--prompt", "Recompute dispersive frequency shift formula"]
        )
    assert rc_b == 0
    out_b = json.loads(buf_b.getvalue())
    assert out_b["matched_claims"] == [
        {"id": "B-DERIVED", "title": "Dispersive frequency shift formula", "status": "stale"}
    ]

    buf_c = io.StringIO()
    with redirect_stdout(buf_c):
        rc_c = preflight_main(
            ["--cwd", str(tmp_path), "--prompt", "Check readout fidelity ceiling estimate"]
        )
    assert rc_c == 0
    assert buf_c.getvalue().strip() == ""


@pytest.mark.unit
def test_working_claim_dead_premise_is_direct_without_cascading(tmp_path: Path) -> None:
    """Active non-question WORKING claims flag 1-hop superseded/refuted premises without cascading."""
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server
    from lemmata_kg.staleness import is_claim_staleness_eligible

    (tmp_path / "sim.py").write_text("init_scale = 1.0\n", encoding="utf-8")
    srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools = srv._tool_manager._tools

    # Build a working-claim exploration graph plus accepted downstream checkpoints
    seed = tools["record_claims"].fn(
        claims=[
            {
                "id": "A-01",
                "kind": "assumption",
                "title": "Founders start with extreme random memories",
                "statement": "Legacy round-0 initialization draws extreme random values.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "sim.py"}],
            },
            {
                "id": "F-01",
                "kind": "numeric",
                "title": "Early social signal stays saturated before turnover",
                "statement": "Direct dependent of legacy IC A-01.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "sim.py"}],
                "edges": [{"target": "A-01", "kind": "assumes"}],
            },
            {
                "id": "F-03",
                "kind": "numeric",
                "title": "Long-run survival plateaus after turnover",
                "statement": "Two-hop working dependent behind F-01.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "sim.py"}],
                "edges": [{"target": "F-01", "kind": "depends_on"}],
            },
            {
                "id": "Q-01",
                "kind": "question",
                "title": "How fast does memory decay under legacy IC?",
                "statement": "Open question linked to A-01.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "sim.py"}],
                "edges": [{"target": "A-01", "kind": "depends_on"}],
            },
            {
                "id": "F-SUP",
                "kind": "numeric",
                "title": "Corroborated summary on soft supports edge",
                "statement": "Linked via soft supports only.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "sim.py"}],
            },
        ],
        edges=[{"source": "A-01", "target": "F-SUP", "kind": "supports"}],
        workspace=str(tmp_path),
    )
    assert "error" not in seed

    kg = KnowledgeGraphEngine(tmp_path)
    kg.upsert_node(
        ClaimNode(
            id="F-ARCH",
            kind=ClaimKind.NUMERIC,
            title="Already archived check",
            statement="Retired earlier.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            artifacts=[ArtifactRef(file="sim.py")],
        ),
        actor="human",
        edges=[KnowledgeEdge(source="F-ARCH", target="A-01", kind=EdgeKind.ASSUMES)],
    )
    kg.upsert_node(
        ClaimNode(
            id="C-ACC",
            kind=ClaimKind.ANALYTIC,
            title="Accepted theorem behind working bridge",
            statement="Accepted checkpoint.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="sim.py")],
        ),
        actor="human",
        edges=[KnowledgeEdge(source="C-ACC", target="F-01", kind=EdgeKind.DEPENDS_ON)],
    )
    kg.upsert_node(
        ClaimNode(
            id="D-ACC",
            kind=ClaimKind.ANALYTIC,
            title="Accepted corollary behind C-ACC",
            statement="Accepted descendant.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="sim.py")],
        ),
        actor="human",
        edges=[KnowledgeEdge(source="D-ACC", target="C-ACC", kind=EdgeKind.DEPENDS_ON)],
    )
    assert is_claim_staleness_eligible(_require_node(kg, "F-01")) is False

    # 1. Soft upstream edit on A-01 MUST NOT stale WORKING drafts (preserves anti-cascade ruling).
    soft_upd = tools["record_claims"].fn(
        claims=[
            {
                "id": "A-01",
                "kind": "assumption",
                "title": "Founders start with extreme random memories",
                "statement": "Clarified legacy IC detail.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "sim.py"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in soft_upd
    smap_soft = kg.get_staleness_map()
    for cid in ("F-01", "F-03", "Q-01", "F-SUP", "F-ARCH"):
        assert smap_soft[cid].level == "fresh"
    assert smap_soft["C-ACC"].level == "direct"
    assert smap_soft["C-ACC"].severity == "soft"
    assert smap_soft["D-ACC"].level == "indirect"
    assert smap_soft["D-ACC"].waiting_on == ["C-ACC"]

    # Accept C-ACC to reset to clean baseline.
    kg.accept_claim("C-ACC", actor="researcher")
    assert kg.get_claim_staleness("C-ACC").level == "fresh"
    assert kg.get_claim_staleness("D-ACC").level == "fresh"

    # 2. Marking A-01 STALE (non-terminal) MUST NOT stale WORKING drafts either.
    kg.mark_claim_stale("A-01", reason="Check init scale", actor="researcher")
    assert kg.get_claim_staleness("F-01").level == "fresh"
    assert kg.get_claim_staleness("F-03").level == "fresh"

    # Restore A-01 to working via record_claims and confirm C-ACC.
    restored = tools["record_claims"].fn(
        claims=[
            {
                "id": "A-01",
                "kind": "assumption",
                "title": "Founders start with extreme random memories",
                "statement": "Clarified legacy IC detail.",
                "status": "working",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "sim.py"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in restored
    kg.accept_claim("C-ACC", actor="researcher")

    # 3. Superseding A-01 via record_claims surfaces 1-hop WORKING F-01 as direct/hard
    #    without rewriting F-01.md or cascading to 2-hop WORKING F-03.
    f1_before = kg.store.claim_path("F-01").read_bytes()
    sup = tools["record_claims"].fn(
        claims=[
            {
                "id": "A-02",
                "kind": "assumption",
                "title": "Founders start with blank social memories",
                "statement": "New round-0 initialization sets founder memories to zero.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "sim.py"}],
                "edges": [{"target": "A-01", "kind": "supersedes", "note": "removes synthetic cliff"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in sup
    assert kg.store.claim_path("F-01").read_bytes() == f1_before
    assert _require_node(kg, "F-01").status == EpistemicStatus.WORKING

    # record_claims claim_effects surfaces F-01 immediately.
    assert "F-01" in sup["claim_effects"]
    assert sup["claim_effects"]["F-01"]["status"] == "stale"
    assert sup["claim_effects"]["F-01"]["stored_status"] == "working"
    assert sup["claim_effects"]["F-01"]["staleness_level"] == "direct"
    assert sup["claim_effects"]["F-01"]["staleness_severity"] == "hard"
    assert any(
        c["kind"] == "upstream_superseded" and c["source_id"] == "A-01"
        for c in sup["claim_effects"]["F-01"]["drift_causes"]
    )
    assert "F-03" not in sup["claim_effects"]

    smap_sup = kg.get_staleness_map()
    assert smap_sup["F-01"].level == "direct"
    assert smap_sup["F-01"].severity == "hard"
    assert smap_sup["F-03"].level == "fresh"
    assert smap_sup["Q-01"].level == "fresh"
    assert smap_sup["F-SUP"].level == "fresh"
    assert smap_sup["F-ARCH"].level == "fresh"
    assert smap_sup["C-ACC"].level == "direct"
    assert smap_sup["C-ACC"].severity == "hard"
    assert smap_sup["D-ACC"].level == "indirect"
    assert smap_sup["D-ACC"].waiting_on == ["C-ACC"]

    # Accepting C-ACC clears C-ACC and D-ACC even while working F-01 stays direct stale.
    acc_res = kg.accept_claim("C-ACC", actor="researcher")
    assert acc_res["confirmed_staleness"] is True
    assert acc_res["cleared_indirect"] == ["D-ACC"]
    assert kg.get_claim_staleness("C-ACC").level == "fresh"
    assert kg.get_claim_staleness("D-ACC").level == "fresh"
    assert kg.get_claim_staleness("F-01").level == "direct"

    # 4. Pre-upgrade v2 claim_observations.json (no working_premise_baselines) migrates seamlessly.
    obs_path = tmp_path / ".lemmata" / "claim_observations.json"
    raw_obs = json.loads(obs_path.read_text(encoding="utf-8"))
    raw_obs.pop("working_premise_baselines", None)
    raw_obs["claims"]["A-01"]["status"] = "working"
    obs_path.write_text(json.dumps(raw_obs, sort_keys=True) + "\n", encoding="utf-8")
    assert kg.get_claim_staleness("F-01").level == "direct"
    assert kg.get_claim_staleness("F-03").level == "fresh"

    # 5. Refuting a working premise also flags 1-hop WORKING dependent without cascading.
    kg.upsert_node(
        ClaimNode(
            id="P-BASE",
            kind=ClaimKind.ASSUMPTION,
            title="Trial ansatz premise",
            statement="Initial ansatz.",
            status=EpistemicStatus.WORKING,
            artifacts=[ArtifactRef(file="sim.py")],
        ),
        actor="agent",
    )
    kg.upsert_node(
        ClaimNode(
            id="P-HOP1",
            kind=ClaimKind.NUMERIC,
            title="Direct ansatz check",
            statement="Depends on P-BASE.",
            status=EpistemicStatus.WORKING,
            artifacts=[ArtifactRef(file="sim.py")],
        ),
        actor="agent",
        edges=[KnowledgeEdge(source="P-HOP1", target="P-BASE", kind=EdgeKind.ASSUMES)],
    )
    kg.upsert_node(
        ClaimNode(
            id="P-HOP2",
            kind=ClaimKind.NUMERIC,
            title="Secondary follow-up",
            statement="Depends on P-HOP1.",
            status=EpistemicStatus.WORKING,
            artifacts=[ArtifactRef(file="sim.py")],
        ),
        actor="agent",
        edges=[KnowledgeEdge(source="P-HOP2", target="P-HOP1", kind=EdgeKind.DEPENDS_ON)],
    )
    kg.refute_claim("P-BASE", "Counterexample falsified P-BASE", actor="agent")
    assert kg.get_claim_staleness("P-HOP1").level == "direct"
    assert kg.get_claim_staleness("P-HOP1").severity == "hard"
    assert any(c.kind == "upstream_refuted" for c in kg.get_claim_staleness("P-HOP1").causes)
    assert kg.get_claim_staleness("P-HOP2").level == "fresh"


@pytest.mark.unit
def test_record_claims_edge_removal_and_model_ic_pivot_workflows(tmp_path: Path) -> None:
    """End-to-end IC/model pivot: edge removal, re-scoping diagnostics, inherited archive lineage, and PR protection."""
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    (tmp_path / "island.py").write_text("founder_init = 'zero'\n", encoding="utf-8")
    srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools = srv._tool_manager._tools

    # Path A: IC pivot keeping a true old-regime diagnostic (F-02) unrefuted as motivation
    tools["record_claims"].fn(
        claims=[
            {
                "id": "A-01",
                "kind": "assumption",
                "title": "Founders start with synthetic random social memories",
                "statement": "Legacy round-0 initialization.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "island.py"}],
            },
            {
                "id": "F-01",
                "kind": "numeric",
                "title": "Early signals stay elevated before founder turnover",
                "statement": "Measured under synthetic founder init.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "island.py"}],
                "edges": [{"target": "A-01", "kind": "assumes"}],
            },
            {
                "id": "F-02",
                "kind": "numeric",
                "title": "Synthetic founder memories create a sharp early-run cliff",
                "statement": "Social memory drops 35-fold once founders die off.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "island.py"}],
                "edges": [{"target": "A-01", "kind": "assumes"}],
            },
            {
                "id": "F-03",
                "kind": "numeric",
                "title": "Long-run dynamics stabilize after round 100",
                "statement": "Downstream consequence of F-01.",
                "cluster": "Current World Rules",
                "artifacts": [{"file": "island.py"}],
                "edges": [{"target": "F-01", "kind": "depends_on"}],
            },
        ],
        workspace=str(tmp_path),
    )

    # Supersede A-01 -> F-01 and F-02 surface as direct/hard stale; F-03 does not cascade.
    piv = tools["record_claims"].fn(
        claims=[
            {
                "id": "A-02",
                "kind": "assumption",
                "title": "Founders start with blank social memories",
                "statement": "Round-0 founders initialize with zero memory like newborns.",
                "cluster": "Current World Rules",
                "priority": "core",
                "regime": {"founder_init": "zero"},
                "artifacts": [{"file": "island.py"}],
                "edges": [{"target": "A-01", "kind": "supersedes", "note": "replaces synthetic IC"}],
            },
            {
                "id": "F-02b",
                "kind": "numeric",
                "title": "Blank-slate founders eliminate the early-run memory cliff",
                "statement": "Memory magnitude evolves smoothly across founder turnover.",
                "cluster": "Current World Rules",
                "priority": "core",
                "regime": {"founder_init": "zero"},
                "artifacts": [{"file": "island.py"}],
                "edges": [{"target": "A-02", "kind": "assumes"}],
            },
            {
                "id": "F-02",
                "kind": "numeric",
                "title": "Synthetic founder memories create a sharp early-run cliff",
                "statement": "Social memory drops 35-fold once founders die off under legacy IC.",
                "cluster": "Model Diagnostics",
                "priority": "supporting",
                "regime": {"founder_init": "synthetic_legacy"},
                "artifacts": [{"file": "island.py"}],
                "edges": [
                    {"target": "A-01", "kind": "assumes", "remove": True},
                    {"target": "A-02", "kind": "supports", "note": "motivates milder IC"},
                    {"target": "A-01", "kind": "cites"},
                ],
            },
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in piv
    assert piv["edges_removed"] == 1
    assert piv["claim_effects"]["F-01"]["status"] == "stale"
    assert piv["claim_effects"]["F-01"]["staleness_level"] == "direct"
    assert piv["claim_effects"]["F-02"]["status"] == "working"
    assert piv["claim_effects"]["F-02"]["staleness_level"] == "fresh"
    assert "F-03" not in piv["claim_effects"]

    kg = KnowledgeGraphEngine(tmp_path)
    f2_node, f2_edges = _require_claim(kg, "F-02")
    assert f2_node.status == EpistemicStatus.WORKING
    assert f2_node.cluster == "Model Diagnostics"
    assert f2_node.regime["founder_init"] == "synthetic_legacy"
    assert {(e.target, e.kind) for e in f2_edges} == {
        ("A-02", EdgeKind.SUPPORTS),
        ("A-01", EdgeKind.CITES),
    }

    # Path B: Retiring un-rerun old-IC claims (F-01, F-03) under superseded A-01 passes archive lineage
    ret = tools["record_claims"].fn(
        claims=[
            {
                "id": "F-01",
                "title": "Early signals stay elevated before founder turnover",
                "statement": "Measured under synthetic founder init.",
                "status": "superseded",
                "priority": "archived",
                "archive_reason": "Assumed legacy IC A-01 superseded by A-02.",
                "artifacts": [{"file": "island.py"}],
            },
            {
                "id": "F-03",
                "title": "Long-run dynamics stabilize after round 100",
                "statement": "Downstream consequence of F-01.",
                "status": "superseded",
                "priority": "archived",
                "archive_reason": "Depended on legacy IC branch F-01/A-01.",
                "artifacts": [{"file": "island.py"}],
            },
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in ret
    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.archived_without_lineage_ids == []
    assert audit.archived_stale_ids == []
    assert audit.priority_inversion_edges == []
    assert audit.reversed_supersedes_edges == []

    # Path C: Edge removal on a PROTECTED (accepted) claim routes safely to a Knowledge PR
    kg.accept_claim("F-02b", actor="researcher")
    prot_res = tools["record_claims"].fn(
        claims=[
            {
                "id": "F-02b",
                "title": "Blank-slate founders eliminate the early-run memory cliff",
                "statement": "Memory magnitude evolves smoothly across founder turnover.",
                "artifacts": [{"file": "island.py"}],
                "edges": [{"target": "A-02", "kind": "assumes", "remove": True}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in prot_res
    assert len(prot_res["routed_to_proposals"]) == 1
    pid = prot_res["routed_to_proposals"][0]["proposal_id"]
    # Edge still intact until human approves PR
    _, f2b_edges_before = _require_claim(kg, "F-02b")
    assert any(e.target == "A-02" and e.kind == EdgeKind.ASSUMES for e in f2b_edges_before)
    pr_obj = kg.load_proposal(pid)
    assert pr_obj is not None
    assert any(op.get("op") == "remove_edge" and op.get("target") == "A-02" for op in pr_obj.operations)
    kg.apply_proposal(pid, actor="researcher")
    _, f2b_edges_after = _require_claim(kg, "F-02b")
    assert not any(e.target == "A-02" and e.kind == EdgeKind.ASSUMES for e in f2b_edges_after)
