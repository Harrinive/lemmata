"""Behavior tests for deterministic research frontier, context packets, and preflight claim recall."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.main import app
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    ArtifactRef,
    BacktrackEntry,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    append_backtrack,
    save_conventions,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    LensSpec,
    build_context_packet,
    compute_research_frontier,
    save_lens,
)
from lemmata_kg.curator import DEFAULT_STATE_REL, CuratorState, save_curator_state
from typer.testing import CliRunner

RUNNER = CliRunner()


def _seed_physics_graph(root: Path) -> KnowledgeGraphEngine:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz", fourier_sign="exp(-i*omega*t)"),
        root / "lemmata/conventions.yaml",
    )
    (root / "solver.py").write_text("def gap():\n    return 0.42\n", encoding="utf-8")
    (root / "toy.py").write_text("def toy():\n    return 0.41\n", encoding="utf-8")
    append_backtrack(
        root / "lemmata" / "BACKTRACKS.md",
        BacktrackEntry(
            id="BT-01",
            title="RWA fails at strong drive",
            regime={"omega_d_GHz": {"min": 0.4, "max": 2.0}},
            reason_ruled_out="Counter-rotating Bloch-Siegert shift breaks RWA.",
            reconsider_when="Using full Floquet basis.",
        ),
    )

    eng = KnowledgeGraphEngine(root)
    eng.upsert_node(
        ClaimNode(
            id="A-01",
            kind=ClaimKind.ASSUMPTION,
            title="Weak capacitive coupling",
            statement="Assume $g / \\Delta \\ll 1$.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            regime={"g_over_Delta": {"max": 0.1}},
            artifacts=[ArtifactRef(file="solver.py")],
            conventions_sha256="abc123",
        ),
        actor="human",
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="L-01",
            kind=ClaimKind.ANALYTIC,
            title="Perturbative shift formula",
            statement="Second-order shift scales as $g^2 / \\Delta$.",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        edges=[KnowledgeEdge(source="L-01", target="A-01", kind=EdgeKind.ASSUMES)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.NUMERIC,
            title="Core spectrum scaling",
            statement="Transition frequency follows $\\omega_{01} \\approx 0.42$ GHz.",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.CORE,
            priority_rationale="Central quantitative result.",
            spine_order=1,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        edges=[KnowledgeEdge(source="C-01", target="L-01", kind=EdgeKind.DEPENDS_ON)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="L-STALE-ROOT",
            kind=ClaimKind.ANALYTIC,
            title="Stale root derivation",
            statement="Depends on updated solver convention.",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="C-STALE-CHILD",
            kind=ClaimKind.NUMERIC,
            title="Downstream stale claim",
            statement="Built on stale root.",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.CORE,
            priority_rationale="Second core pillar.",
            spine_order=2,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        edges=[
            KnowledgeEdge(source="C-STALE-CHILD", target="L-STALE-ROOT", kind=EdgeKind.DEPENDS_ON)
        ],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            title="Mechanism behind strong-drive shift",
            statement="Does the shift come from Bloch-Siegert or parasitic junction modes?",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.SUPPORTING,
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="P-01",
            kind=ClaimKind.NUMERIC,
            title="Picture A: Bloch-Siegert counter-rotating shift",
            statement="Strong drive shifts $\\omega_{01}$ via counter-rotating terms.",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="toy.py")],
        ),
        edges=[KnowledgeEdge(source="P-01", target="Q-01", kind=EdgeKind.SUPPORTS)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="P-02",
            kind=ClaimKind.NUMERIC,
            title="Picture B: Parasitic array mode hybridization",
            statement="Array mode hybridizes with qubit transition.",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="toy.py")],
        ),
        edges=[KnowledgeEdge(source="P-02", target="Q-01", kind=EdgeKind.REFUTES)],
        auto_propagate=False,
    )
    return eng


def _call_tool_json(srv: Any, name: str, args: dict[str, Any]) -> dict[str, Any]:
    res = asyncio.run(srv.call_tool(name, args))
    content = res.content if hasattr(res, "content") else res[0]
    first = content[0] if isinstance(content, list) else content
    parsed = json.loads(first.text)
    assert isinstance(parsed, dict)
    return parsed


@pytest.mark.unit
def test_frontier_orders_stale_roots_then_ready_leaves_and_caps_explore(tmp_path: Path) -> None:
    eng = _seed_physics_graph(tmp_path)
    for idx in range(6):
        eng.upsert_node(
            ClaimNode(
                id=f"Q-EXTRA-{idx}",
                kind=ClaimKind.QUESTION,
                title=f"Secondary question {idx}",
                statement="Open exploration question.",
                status=EpistemicStatus.WORKING,
                priority=ClaimPriority.SUPPORTING,
            ),
            auto_propagate=False,
        )

    front = compute_research_frontier(tmp_path, max_explore=5)
    assert front.lens_id == "auto"
    assert front.event_seq == eng.latest_event_seq()
    assert front.lens_ready is False

    verify_ids = [item.claim_id for item in front.verify_queue]
    assert verify_ids[0] == "L-STALE-ROOT"
    assert "C-STALE-CHILD" not in verify_ids
    assert "L-01" in verify_ids
    assert "C-01" not in verify_ids
    assert any({"L-STALE-ROOT", "L-01"}.issubset(set(grp)) for grp in front.parallel_groups)

    assert len(front.explore_queue) == 5
    assert front.explore_queue[0].claim_id == "Q-01"
    assert front.explore_queue[0].reason == "competing_pictures"


@pytest.mark.unit
def test_frontier_respects_explicit_lens_over_core_priority(tmp_path: Path) -> None:
    eng = _seed_physics_graph(tmp_path)
    save_lens(
        tmp_path,
        LensSpec(id="focused", title="Focused Verified Lens", spine=["A-01"], appendix=[]),
    )
    front = compute_research_frontier(tmp_path, lens_id="focused")
    assert front.lens_id == "focused"
    assert front.lens_ready is True
    assert front.blocking_reasons == []

    front_default = compute_research_frontier(tmp_path)
    assert front_default.lens_id == "focused"
    assert front_default.lens_ready is True
    assert eng.latest_event_seq() > 0


@pytest.mark.unit
def test_context_packet_preserves_provenance_compass_and_write_fence(tmp_path: Path) -> None:
    eng = _seed_physics_graph(tmp_path)
    pkt = build_context_packet(tmp_path, target_id="C-01", query="strong drive Bloch-Siegert")

    assert pkt.target_id == "C-01"
    assert pkt.event_seq == eng.latest_event_seq()
    assert pkt.read_policy == "soft_fence"
    assert "lemmata/contracts/" in pkt.write_fence.readonly_paths
    assert "A-01" in pkt.write_fence.protected_claim_ids

    spine_ids = [row["id"] for row in pkt.core_spine]
    assert "C-01" in spine_ids
    assert any(bt["id"] == "BT-01" for bt in pkt.matching_backtracks)

    cone_by_id = {n["id"]: n for n in pkt.cone_nodes}
    assert {"C-01", "L-01", "A-01"}.issubset(cone_by_id.keys())
    assert cone_by_id["A-01"]["status"] == "accepted"
    assert cone_by_id["A-01"]["regime"] == {"g_over_Delta": {"max": 0.1}}
    assert cone_by_id["A-01"]["conventions_sha256"] == "abc123"
    assert cone_by_id["A-01"]["artifacts"][0]["file"] == "solver.py"
    c01 = eng.get_node("C-01")
    assert c01 is not None
    assert pkt.node_hashes["C-01"] == c01.semantic_sha256()


@pytest.mark.unit
def test_mcp_and_cli_expose_frontier_context_packet_and_preflight_claims(tmp_path: Path) -> None:
    _seed_physics_graph(tmp_path)
    srv = build_workbench_mcp_server(tmp_path)
    tool_names = {t.name for t in asyncio.run(srv.list_tools())}
    assert "query_knowledge" in tool_names

    preflight_data = _call_tool_json(
        srv,
        "query_knowledge",
        {
            "workspace": str(tmp_path),
            "query": "stale root derivation",
            "include_conventions": True,
        },
    )
    assert preflight_data["stale_count"] == 2
    assert any(c["id"] == "L-STALE-ROOT" for c in preflight_data["matching_claims"])

    front_data = _call_tool_json(
        srv,
        "query_knowledge",
        {"workspace": str(tmp_path), "include_frontier": True},
    )
    assert front_data["verify_queue"][0]["claim_id"] == "L-STALE-ROOT"

    pkt_data = _call_tool_json(
        srv,
        "query_knowledge",
        {"workspace": str(tmp_path), "focus_claim_id": "C-01", "as_context_packet": True},
    )
    assert pkt_data["target_id"] == "C-01"
    assert "lemmata/contracts/" in pkt_data["write_fence"]["readonly_paths"]

    cli_res = RUNNER.invoke(app, ["frontier", "--workspace", str(tmp_path), "--json"])
    assert cli_res.exit_code == 0, cli_res.output
    cli_data = json.loads(cli_res.stdout)
    assert cli_data["verify_queue"][0]["claim_id"] == "L-STALE-ROOT"


@pytest.mark.unit
def test_optimistic_concurrency_defers_modified_claim_and_allows_disjoint_claim(
    tmp_path: Path,
) -> None:
    eng = _seed_physics_graph(tmp_path)
    watermarks: dict[str, str] = {}
    for cid in ("L-01", "P-01"):
        node = eng.get_node(cid)
        assert node is not None
        updated = node.model_copy(update={"curated_by": "curator"})
        eng.upsert_node(updated, actor="curator")
        watermarks[cid] = updated.semantic_sha256()
    save_curator_state(
        CuratorState(curator_last_semantic_sha256=watermarks),
        tmp_path / DEFAULT_STATE_REL,
    )

    pkt = build_context_packet(tmp_path, target_id="L-01")
    snap_seq = pkt.event_seq
    snap_sha = pkt.node_hashes["L-01"]

    existing = eng.get_node("L-01")
    assert existing is not None
    conc = existing.model_copy(
        update={"statement": "Concurrent edit: includes fourth-order correction."}
    )
    eng.upsert_node(conc, actor="concurrent_worker")
    watermarks["L-01"] = conc.semantic_sha256()
    save_curator_state(
        CuratorState(curator_last_semantic_sha256=watermarks),
        tmp_path / DEFAULT_STATE_REL,
    )

    srv = build_workbench_mcp_server(tmp_path)

    conflict_res = _call_tool_json(
        srv,
        "record_claims",
        {
            "workspace": str(tmp_path),
            "claims": [
                {
                    "id": "L-01",
                    "title": "Perturbative shift formula",
                    "statement": "Worker update based on old snapshot.",
                    "kind": "analytic",
                    "status": "proposed",
                    "expected_event_seq": snap_seq,
                    "expected_semantic_sha256": snap_sha,
                }
            ],
        },
    )
    assert conflict_res["updated"] == []
    assert len(conflict_res["routed_to_proposals"]) == 1
    routed_entry = conflict_res["routed_to_proposals"][0]
    assert routed_entry["claim_id"] == "L-01"
    assert routed_entry["proposal_id"]
    proposal_obj = eng.load_proposal(routed_entry["proposal_id"])
    assert proposal_obj is not None and proposal_obj.concurrency_conflict is True
    after_conflict = eng.get_node("L-01")
    assert after_conflict is not None
    assert "fourth-order correction" in after_conflict.statement

    disjoint_res = _call_tool_json(
        srv,
        "record_claims",
        {
            "workspace": str(tmp_path),
            "claims": [
                {
                    "id": "P-01",
                    "title": "Picture A: Bloch-Siegert counter-rotating shift",
                    "statement": "Refined toy estimate confirms $\\delta\\omega \\propto \\Omega_d^2 / (4\\omega_{01})$.",
                    "kind": "numeric",
                    "status": "proposed",
                    "expected_event_seq": snap_seq,
                }
            ],
        },
    )
    assert disjoint_res["routed_to_proposals"] == []
    assert disjoint_res["updated"] == ["P-01"]
    updated_p01 = eng.get_node("P-01")
    assert updated_p01 is not None and "Refined toy estimate" in updated_p01.statement

    pr_res = _call_tool_json(
        srv,
        "propose_knowledge_refactor",
        {
            "workspace": str(tmp_path),
            "title": "Refine L-01 derivation",
            "rationale": "Add limiting-case check.",
            "operations": [
                {
                    "op": "update_node",
                    "node_id": "L-01",
                    "fields": {"append_statement": "Checked $g \\to 0$."},
                }
            ],
            "expected_event_seq": snap_seq,
        },
    )
    assert pr_res["concurrency_conflict"] is True
    assert pr_res["commit_action"] == "conflict_deferred"
    assert pr_res["proposal_id"]

    seq_before_stale = eng.latest_event_seq()
    eng.propagate_staleness("A-01", reason="Updated coupling assumption", actor="test")
    stale_conflict, stale_reason = eng.check_claim_concurrency(
        "C-01", expected_event_seq=seq_before_stale
    )
    assert stale_conflict is True
    assert "propagate_staleness" in stale_reason


@pytest.mark.unit
def test_frontier_explore_flags_only_proposed_bottleneck_assumptions(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="A-VER",
            kind=ClaimKind.ASSUMPTION,
            title="Verified opening definition",
            statement="Two-mode dispersive circuit Hamiltonian.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
        ),
        actor="human",
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="C-V1",
            kind=ClaimKind.NUMERIC,
            title="Downstream claim 1",
            statement="Built on A-VER.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
        edges=[KnowledgeEdge(source="C-V1", target="A-VER", kind=EdgeKind.ASSUMES)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="C-V2",
            kind=ClaimKind.NUMERIC,
            title="Downstream claim 2",
            statement="Also built on A-VER.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
        edges=[KnowledgeEdge(source="C-V2", target="C-V1", kind=EdgeKind.DEPENDS_ON)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="A-PROP",
            kind=ClaimKind.ASSUMPTION,
            title="Unverified perturbative approximation",
            statement="Neglects higher harmonic modes.",
            status=EpistemicStatus.WORKING,
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="C-P1",
            kind=ClaimKind.NUMERIC,
            title="Dependent estimate",
            statement="Relies on A-PROP.",
            status=EpistemicStatus.WORKING,
        ),
        edges=[KnowledgeEdge(source="C-P1", target="A-PROP", kind=EdgeKind.ASSUMES)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="A-STALE",
            kind=ClaimKind.ASSUMPTION,
            title="Stale boundary assumption",
            statement="Needs re-verification in verify queue.",
            status=EpistemicStatus.STALE,
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="C-S1",
            kind=ClaimKind.NUMERIC,
            title="Claim on stale assumption",
            statement="Relies on A-STALE.",
            status=EpistemicStatus.STALE,
        ),
        edges=[KnowledgeEdge(source="C-S1", target="A-STALE", kind=EdgeKind.ASSUMES)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="A-ISOLATED",
            kind=ClaimKind.ASSUMPTION,
            title="Unused proposed assumption",
            statement="No downstream claims yet.",
            status=EpistemicStatus.WORKING,
        ),
        auto_propagate=False,
    )

    front = compute_research_frontier(tmp_path, max_explore=10)
    bottlenecks = [item for item in front.explore_queue if item.reason == "untested_bottleneck"]
    assert [item.claim_id for item in bottlenecks] == ["A-PROP"]
    assert bottlenecks[0].blast_radius == 1


@pytest.mark.unit
def test_frontier_open_question_requires_directed_resolving_edge(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-VER",
            kind=ClaimKind.NUMERIC,
            title="Verified scaling theorem",
            statement="Established scaling law.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
        ),
        actor="human",
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-OPEN",
            kind=ClaimKind.QUESTION,
            title="Does the bound tighten on planar trees?",
            statement="Builds on C-VER without a verified answer yet.",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.SUPPORTING,
        ),
        edges=[KnowledgeEdge(source="Q-OPEN", target="C-VER", kind=EdgeKind.DEPENDS_ON)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-WRONG-DIR",
            kind=ClaimKind.QUESTION,
            title="Question citing verified node in reverse direction",
            statement="Outgoing supports edge does not answer the question.",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.SUPPORTING,
        ),
        edges=[KnowledgeEdge(source="Q-WRONG-DIR", target="C-VER", kind=EdgeKind.SUPPORTS)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-ANSWERED",
            kind=ClaimKind.QUESTION,
            title="Question directly answered by verified theorem",
            statement="Resolved by incoming supports edge from C-VER.",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.SUPPORTING,
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-REFUTED-BY-VER",
            kind=ClaimKind.QUESTION,
            title="Question resolved by verified refutation",
            statement="Resolved by incoming refutes edge from C-VER.",
            status=EpistemicStatus.WORKING,
            priority=ClaimPriority.SUPPORTING,
        ),
        auto_propagate=False,
    )
    eng.add_edge(KnowledgeEdge(source="C-VER", target="Q-ANSWERED", kind=EdgeKind.SUPPORTS))
    eng.add_edge(KnowledgeEdge(source="C-VER", target="Q-REFUTED-BY-VER", kind=EdgeKind.REFUTES))

    front = compute_research_frontier(tmp_path, max_explore=10)
    open_q_ids = {item.claim_id for item in front.explore_queue if item.reason == "open_question"}
    assert open_q_ids == {"Q-OPEN", "Q-WRONG-DIR"}
