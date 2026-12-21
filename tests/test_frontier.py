"""Behavior tests for deterministic research frontier, context packets, and preflight claim recall."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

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
from typer.testing import CliRunner

RUNNER = CliRunner()


def _seed_physics_graph(root: Path) -> KnowledgeGraphEngine:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz", fourier_sign="exp(-i*omega*t)"),
        root / "conventions.yaml",
    )
    (root / "solver.py").write_text("def gap():\n    return 0.42\n", encoding="utf-8")
    (root / "toy.py").write_text("def toy():\n    return 0.41\n", encoding="utf-8")
    append_backtrack(
        root / "knowledge" / "BACKTRACKS.md",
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
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            regime={"g_over_Delta": {"max": 0.1}},
            artifacts=[ArtifactRef(file="solver.py")],
            conventions_sha256="abc123",
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="L-01",
            kind=ClaimKind.LEMMA,
            title="Perturbative shift formula",
            statement="Second-order shift scales as $g^2 / \\Delta$.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        edges=[KnowledgeEdge(source="L-01", target="A-01", kind=EdgeKind.ASSUMES)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.CLAIM,
            title="Core spectrum scaling",
            statement="Transition frequency follows $\\omega_{01} \\approx 0.42$ GHz.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            priority_rationale="Central quantitative result.",
            spine_order=1,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        edges=[KnowledgeEdge(source="C-01", target="L-01", kind=EdgeKind.DEPENDS_ON)],
        auto_propagate=False,
    )
    # Disjoint stale branch to verify stale-root priority and parallel grouping
    eng.upsert_node(
        ClaimNode(
            id="L-STALE-ROOT",
            kind=ClaimKind.LEMMA,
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
            kind=ClaimKind.CLAIM,
            title="Downstream stale claim",
            statement="Built on stale root.",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.CORE,
            priority_rationale="Second core pillar.",
            spine_order=2,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        edges=[KnowledgeEdge(source="C-STALE-CHILD", target="L-STALE-ROOT", kind=EdgeKind.DEPENDS_ON)],
        auto_propagate=False,
    )
    # Physical obstruction + question with 2 competing proposed pictures
    eng.upsert_node(
        ClaimNode(
            id="N-01",
            kind=ClaimKind.NEGATIVE_RESULT,
            title="Unexpected avoided crossing at low drive",
            statement="Even at $\\Omega_d = 0.05$, a parasitic resonance splits the line.",
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.EXPLORATORY,
            artifacts=[ArtifactRef(file="toy.py")],
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            title="Mechanism behind strong-drive shift",
            statement="Does the shift come from Bloch-Siegert or parasitic junction modes?",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.EXPLORATORY,
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="P-01",
            kind=ClaimKind.CLAIM,
            title="Picture A: Bloch-Siegert counter-rotating shift",
            statement="Strong drive shifts $\\omega_{01}$ via counter-rotating terms.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.EXPLORATORY,
            artifacts=[ArtifactRef(file="toy.py")],
        ),
        edges=[KnowledgeEdge(source="P-01", target="Q-01", kind=EdgeKind.CITES)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="P-02",
            kind=ClaimKind.CLAIM,
            title="Picture B: Parasitic array mode hybridization",
            statement="Array mode hybridizes with qubit transition.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.EXPLORATORY,
            artifacts=[ArtifactRef(file="toy.py")],
        ),
        edges=[KnowledgeEdge(source="P-02", target="Q-01", kind=EdgeKind.CITES)],
        auto_propagate=False,
    )
    return eng


@pytest.mark.unit
def test_frontier_orders_stale_roots_then_ready_leaves_and_caps_explore(tmp_path: Path) -> None:
    eng = _seed_physics_graph(tmp_path)
    # Add 6 extra open questions to prove explore_queue is strictly capped at 5
    for idx in range(6):
        eng.upsert_node(
            ClaimNode(
                id=f"Q-EXTRA-{idx}",
                kind=ClaimKind.QUESTION,
                title=f"Secondary question {idx}",
                statement="Open exploration question.",
                status=EpistemicStatus.PROPOSED,
                priority=ClaimPriority.EXPLORATORY,
            ),
            auto_propagate=False,
        )

    front = compute_research_frontier(tmp_path, max_explore=5)
    assert front.lens_id == "auto"
    assert front.event_seq == eng.latest_event_seq()
    assert front.lens_ready is False

    verify_ids = [item.claim_id for item in front.verify_queue]
    # Root stale node appears before downstream stale child (which is not a root) and before ready leaf L-01
    assert verify_ids[0] == "L-STALE-ROOT"
    assert "C-STALE-CHILD" not in verify_ids
    # L-01 is ready (prereq A-01 is verified), whereas C-01 is NOT ready yet (prereq L-01 is proposed)
    assert "L-01" in verify_ids
    assert "C-01" not in verify_ids

    # Disjoint cones (L-STALE-ROOT and L-01) land in the same parallel group
    assert any({"L-STALE-ROOT", "L-01"}.issubset(set(grp)) for grp in front.parallel_groups)

    # Explore queue capped at 5, prioritizing unexplained negative result then competing pictures
    assert len(front.explore_queue) == 5
    assert front.explore_queue[0].claim_id == "N-01"
    assert front.explore_queue[0].reason == "unexplained_negative_result"
    assert front.explore_queue[1].claim_id == "Q-01"
    assert front.explore_queue[1].reason == "competing_pictures"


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

    # Default lens selection prefers explicit non-auto lens when present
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
    assert "contracts/" in pkt.write_fence.readonly_paths
    assert "A-01" in pkt.write_fence.protected_claim_ids

    # Global compass prevents topological myopia
    spine_ids = [row["id"] for row in pkt.core_spine]
    assert "C-01" in spine_ids
    assert any(bt["id"] == "BT-01" for bt in pkt.matching_backtracks)

    # Target cone retains full provenance (status, regime, artifacts, conventions_sha256, semantic_sha256)
    cone_by_id = {n["id"]: n for n in pkt.cone_nodes}
    assert {"C-01", "L-01", "A-01"}.issubset(cone_by_id.keys())
    assert cone_by_id["A-01"]["status"] == "verified"
    assert cone_by_id["A-01"]["regime"] == {"g_over_Delta": {"max": 0.1}}
    assert cone_by_id["A-01"]["conventions_sha256"] == "abc123"
    assert cone_by_id["A-01"]["artifacts"][0]["file"] == "solver.py"
    assert pkt.node_hashes["C-01"] == eng.get_node("C-01").semantic_sha256()  # type: ignore[union-attr]


def _call_tool_json(srv: object, name: str, args: dict[str, object]) -> dict[str, object]:
    res = asyncio.run(srv.call_tool(name, args))  # type: ignore[attr-defined]
    content = res.content if hasattr(res, "content") else res[0]
    first = content[0] if isinstance(content, list) else content
    return json.loads(first.text)


@pytest.mark.unit
def test_mcp_and_cli_expose_frontier_context_packet_and_preflight_claims(tmp_path: Path) -> None:
    _seed_physics_graph(tmp_path)
    srv = build_workbench_mcp_server(tmp_path)
    tools = srv._tool_manager._tools  # type: ignore[attr-defined]

    # Zero new MCP tools: query_knowledge and check_conventions_and_backtracks carry the new views
    preflight_data = _call_tool_json(
        srv,
        "check_conventions_and_backtracks",
        {"workspace": str(tmp_path), "topic": "stale root derivation"},
    )
    assert preflight_data["stale_count"] == 2
    assert any(c["id"] == "L-STALE-ROOT" for c in preflight_data["matching_claims"])  # type: ignore[index]

    front_data = _call_tool_json(
        srv,
        "query_knowledge",
        {"workspace": str(tmp_path), "include_frontier": True},
    )
    assert front_data["verify_queue"][0]["claim_id"] == "L-STALE-ROOT"  # type: ignore[index]

    pkt_data = _call_tool_json(
        srv,
        "query_knowledge",
        {"workspace": str(tmp_path), "focus_claim_id": "C-01", "as_context_packet": True},
    )
    assert pkt_data["target_id"] == "C-01"
    assert "contracts/" in pkt_data["write_fence"]["readonly_paths"]  # type: ignore[index]
    assert "query_knowledge" in tools

    cli_res = RUNNER.invoke(app, ["frontier", "--workspace", str(tmp_path), "--json"])
    assert cli_res.exit_code == 0, cli_res.output
    cli_data = json.loads(cli_res.stdout)
    assert cli_data["verify_queue"][0]["claim_id"] == "L-STALE-ROOT"


@pytest.mark.unit
def test_optimistic_concurrency_defers_modified_claim_and_allows_disjoint_claim(tmp_path: Path) -> None:
    from lemmata_kg.curator import DEFAULT_STATE_REL, CuratorState, save_curator_state

    eng = _seed_physics_graph(tmp_path)
    # Mark L-01 and P-01 as unprotected curator-owned drafts so protection cannot mask concurrency checks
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

    # Simulate a concurrent edit to L-01 after the worker read its context packet
    existing = eng.get_node("L-01")
    assert existing is not None
    conc = existing.model_copy(update={"statement": "Concurrent edit: includes fourth-order correction."})
    eng.upsert_node(conc, actor="concurrent_worker")
    # Update watermark so L-01 stays unprotected and only optimistic concurrency guards it
    watermarks["L-01"] = conc.semantic_sha256()
    save_curator_state(
        CuratorState(curator_last_semantic_sha256=watermarks),
        tmp_path / DEFAULT_STATE_REL,
    )

    srv = build_workbench_mcp_server(tmp_path)

    # 1. Updating L-01 with outdated expected_event_seq routes to a Knowledge PR without clobbering
    conflict_res = _call_tool_json(
        srv,
        "record_claim",
        {
            "workspace": str(tmp_path),
            "claim_id": "L-01",
            "title": "Perturbative shift formula",
            "statement": "Worker update based on old snapshot.",
            "kind": "lemma",
            "status": "proposed",
            "expected_event_seq": snap_seq,
            "expected_semantic_sha256": snap_sha,
        },
    )
    assert conflict_res["routed_to_proposal"] is True
    assert conflict_res["concurrency_conflict"] is True
    assert conflict_res["commit_action"] == "conflict_deferred"
    assert conflict_res["proposal"] is not None
    # Verify canonical claim still holds the concurrent edit verbatim
    after_conflict = eng.get_node("L-01")
    assert after_conflict is not None
    assert "fourth-order correction" in after_conflict.statement

    # 2. Updating an unprotected disjoint claim (P-01) with the SAME older snap_seq succeeds directly
    disjoint_res = _call_tool_json(
        srv,
        "record_claim",
        {
            "workspace": str(tmp_path),
            "claim_id": "P-01",
            "title": "Picture A: Bloch-Siegert counter-rotating shift",
            "statement": "Refined toy estimate confirms $\\delta\\omega \\propto \\Omega_d^2 / (4\\omega_{01})$.",
            "kind": "claim",
            "status": "proposed",
            "expected_event_seq": snap_seq,
        },
    )
    assert disjoint_res.get("routed_to_proposal") is not True
    assert disjoint_res["id"] == "P-01"
    updated_p01 = eng.get_node("P-01")
    assert updated_p01 is not None and "Refined toy estimate" in updated_p01.statement

    # 3. propose_knowledge_refactor surfaces concurrency_conflict when snapshot drifted
    pr_res = _call_tool_json(
        srv,
        "propose_knowledge_refactor",
        {
            "workspace": str(tmp_path),
            "title": "Refine L-01 derivation",
            "rationale": "Add limiting-case check.",
            "operations": [
                {"op": "update_node", "node_id": "L-01", "fields": {"append_statement": "Checked $g \\to 0$."}}
            ],
            "expected_event_seq": snap_seq,
        },
    )
    assert pr_res["concurrency_conflict"] is True
    assert pr_res["commit_action"] == "conflict_deferred"
    assert pr_res["proposal_id"]
