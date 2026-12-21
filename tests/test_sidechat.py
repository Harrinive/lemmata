"""Offline unit tests for Stage 2.2 Recursive Artifact-Anchored Side-Chat Tree (`lemmata-sidechat`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from lemmata_core import (
    ArtifactAnchor,
    ClaimKind,
    ClaimNode,
    ContextMode,
    SideChatAccessMode,
    SideChatTreeAdapter,
    SideChatTurn,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_sidechat import (
    SideChatTreeStore,
    build_mcp_server,
    parse_artifact_anchor,
)

STATIC_SYS = "You are a theoretical physics assistant. Follow conventions.yaml strictly."


@pytest.mark.unit
def test_arbitrary_depth_recursive_branching_mid_tool_and_anchors(tmp_path: Path) -> None:
    store = SideChatTreeStore(tmp_path)
    assert isinstance(store, SideChatTreeAdapter)

    # Level 0 root with user -> assistant -> tool turns
    root = store.create_root(
        "Fluxonium Dispersion Derivation",
        initial_turns=[
            SideChatTurn(turn_index=0, role="user", content="Derive chi_01 at half flux."),
            SideChatTurn(turn_index=1, role="tool", content="scqubits.Fluxonium evals=[0.0, 0.42]"),
            SideChatTurn(turn_index=2, role="assistant", content="First transition is 0.42 GHz."),
        ],
    )
    assert root.depth == 0

    # Level 1 branched from mid-tool turn (turn_index=1) anchored to LaTeX equation
    b1 = store.spawn_branch(
        root.id,
        "Verify Hamiltonian sign",
        parent_turn_index=1,
        anchor=parse_artifact_anchor("paper/theory.tex#L42", excerpt="H = 4 E_C n^2 - E_J cos(phi)"),
        context_mode=ContextMode.PREFIX_FORK,
    )
    assert b1.depth == 1
    assert b1.parent_turn_index == 1
    assert b1.anchor is not None and b1.anchor.kind == "equation"
    store.append_turn(b1.id, "user", "Check the sign in front of E_J cos(phi).")
    store.append_turn(b1.id, "assistant", "Sign is negative for standard Josephson potential.")

    # Level 2 branched from Level 1 anchored to HDF5 slice
    b2 = store.spawn_branch(
        b1.id,
        "Inspect spectrum HDF5 slice",
        parent_turn_index=1,
        anchor=parse_artifact_anchor("runs/chi.h5#/spectrum"),
        context_mode=ContextMode.PREFIX_FORK,
    )
    assert b2.depth == 2
    assert b2.anchor is not None and b2.anchor.kind == "hdf5_slice"
    store.append_turn(b2.id, "user", "Check N_cut=80 convergence in /spectrum.")

    # Level 3 branched from Level 2 anchored to a Run Card
    b3 = store.spawn_branch(
        b2.id,
        "Cross-check Run R07",
        parent_turn_index=0,
        anchor=parse_artifact_anchor("run:R07"),
        context_mode=ContextMode.ANCHOR_ONLY,
    )
    assert b3.depth == 3
    assert b3.anchor is not None and b3.anchor.kind == "run_card"

    # Breadcrumbs trace Level 0 -> 1 -> 2 -> 3 cleanly
    crumbs = store.breadcrumbs(b3.id)
    assert [c["depth"] for c in crumbs] == [0, 1, 2, 3]
    assert [c["id"] for c in crumbs] == [root.id, b1.id, b2.id, b3.id]

    # Fold state persistence
    folded = store.set_fold_state(b2.id, "capsule")
    assert folded.fold_state == "capsule"
    reloaded = store.get_node(b2.id)
    assert reloaded is not None and reloaded.fold_state == "capsule"


@pytest.mark.unit
def test_three_mode_prompt_assembly_preserves_byte_identical_prefix_fork(
    tmp_path: Path,
) -> None:
    store = SideChatTreeStore(tmp_path)
    root = store.create_root(
        "Main Derivation",
        initial_turns=[
            SideChatTurn(turn_index=0, role="user", content="Turn 0 question"),
            SideChatTurn(turn_index=1, role="assistant", content="Turn 1 answer"),
            SideChatTurn(turn_index=2, role="user", content="Turn 2 follow-up"),
            SideChatTurn(turn_index=3, role="assistant", content="Turn 3 detailed calc"),
        ],
    )
    root_assembled = store.assemble_prompt_prefix(root.id, static_system_prompt=STATIC_SYS)

    # Branch from latest turn (3) under PREFIX_FORK
    b1 = store.spawn_branch(
        root.id,
        "KV-Cache Side Check",
        parent_turn_index=3,
        anchor=ArtifactAnchor(kind="claim", target="claim:C04", excerpt="Dispersive shift"),
        context_mode=ContextMode.PREFIX_FORK,
    )
    b1_assembled = store.assemble_prompt_prefix(b1.id, static_system_prompt=STATIC_SYS)

    # CRITICAL INVARIANT (`claude-code#77306`): byte-identical cached prefix SHA-256!
    assert b1_assembled["cache_prefix_sha256"] == root_assembled["cache_prefix_sha256"]
    prefix_text = str(b1_assembled["prefix_messages"])
    assert b1.id not in prefix_text
    assert "read_only" not in prefix_text

    # Adding turns to b1 or escalating access_mode MUST NOT change b1's cached prefix SHA-256!
    store.append_turn(b1.id, "user", "Check perturbative denominator.")
    store.escalate_to_write(b1.id, snapshot_sha256="deadbeef12345678")
    b1_after = store.assemble_prompt_prefix(b1.id, static_system_prompt=STATIC_SYS)
    assert b1_after["cache_prefix_sha256"] == root_assembled["cache_prefix_sha256"]

    # Level 2 PREFIX_FORK from b1 matches b1's full wire message hash!
    b2 = store.spawn_branch(
        b1.id,
        "Nested SymPy check",
        parent_turn_index=0,
        context_mode=ContextMode.PREFIX_FORK,
    )
    b2_assembled = store.assemble_prompt_prefix(b2.id, static_system_prompt=STATIC_SYS)
    assert b2_assembled["cache_prefix_sha256"] == b1_after["full_messages_sha256"]

    # ASYMMETRIC_SUMMARY condenses older ancestor turns while keeping recent verbatim turns
    b_sum = store.spawn_branch(
        root.id,
        "Condensed Side-Chat",
        parent_turn_index=3,
        anchor=parse_artifact_anchor("paper/main.tex#L10"),
        context_mode=ContextMode.ASYMMETRIC_SUMMARY,
    )
    sum_assembled = store.assemble_prompt_prefix(
        b_sum.id, static_system_prompt=STATIC_SYS, recent_verbatim_turns=2
    )
    assert len(sum_assembled["prefix_messages"]) == 1  # Static system prompt only
    tail_contents = [m["content"] for m in sum_assembled["tail_messages"]]
    assert any("[ANCESTOR SUMMARY]" in c and "Turn 0 question" in c for c in tail_contents)
    assert "Turn 2 follow-up" in tail_contents
    assert "Turn 3 detailed calc" in tail_contents
    assert any("[ANCHOR" in c for c in tail_contents)

    # ANCHOR_ONLY drops all ancestor turns completely (clean-slate verifier branch)
    b_clean = store.spawn_branch(
        root.id,
        "Clean-Slate Verifier",
        parent_turn_index=3,
        anchor=parse_artifact_anchor("paper/main.tex#L50", excerpt="E_01 = 0.42 GHz"),
        context_mode=ContextMode.ANCHOR_ONLY,
    )
    clean_assembled = store.assemble_prompt_prefix(b_clean.id, static_system_prompt=STATIC_SYS)
    assert len(clean_assembled["prefix_messages"]) == 1
    assert len(clean_assembled["tail_messages"]) == 1
    assert "Turn 0 question" not in str(clean_assembled["messages"])
    assert "paper/main.tex#L50" in clean_assembled["tail_messages"][0]["content"]


@pytest.mark.unit
def test_readonly_tool_guard_and_snapshot_write_escalation_without_prompt_mutation(
    tmp_path: Path,
) -> None:
    store = SideChatTreeStore(tmp_path)
    root = store.create_root(
        "Root", initial_turns=[SideChatTurn(turn_index=0, role="user", content="Hello")]
    )
    branch = store.spawn_branch(root.id, "Read-Only Audit")

    before_prefix = store.assemble_prompt_prefix(
        branch.id, static_system_prompt=STATIC_SYS
    )["cache_prefix_sha256"]

    # Read-only tool is allowed
    ro_ok = store.enforce_tool_access(branch.id, "read_file", is_mutating=False)
    assert ro_ok.allowed is True
    assert ro_ok.access_mode == SideChatAccessMode.READ_ONLY

    # Mutating tool is BLOCKED by host guard
    mut_denied = store.enforce_tool_access(branch.id, "edit_file", is_mutating=True)
    assert mut_denied.allowed is False
    assert "READ_ONLY" in mut_denied.reason

    # Blank snapshot hash rejected on escalation
    with pytest.raises(ValueError):
        store.escalate_to_write(branch.id, snapshot_sha256="   ")

    # Explicit escalation with dirty-file snapshot hash unlocks mutating tools
    escalated = store.escalate_to_write(branch.id, snapshot_sha256="a1b2c3d4e5f6")
    assert escalated.access_mode == SideChatAccessMode.SNAPSHOT_WRITE

    mut_ok = store.enforce_tool_access(branch.id, "edit_file", is_mutating=True)
    assert mut_ok.allowed is True
    assert mut_ok.snapshot_sha256 == "a1b2c3d4e5f6"

    # Prompt prefix SHA-256 remained 100% invariant across tool guard + escalation!
    after_prefix = store.assemble_prompt_prefix(
        branch.id, static_system_prompt=STATIC_SYS
    )["cache_prefix_sha256"]
    assert after_prefix == before_prefix


@pytest.mark.unit
def test_context_edge_toggling_and_upstream_staleness_detection(tmp_path: Path) -> None:
    store = SideChatTreeStore(tmp_path)
    root = store.create_root(
        "Root",
        initial_turns=[
            SideChatTurn(turn_index=0, role="user", content="Assume RWA holds."),
            SideChatTurn(turn_index=1, role="assistant", content="Computed under RWA."),
        ],
    )
    b1 = store.spawn_branch(root.id, "L1 Check", parent_turn_index=1)
    store.append_turn(b1.id, "user", "L1 turn")
    b2 = store.spawn_branch(b1.id, "L2 Check", parent_turn_index=0)

    # Disconnect root from b2 -> root turns disappear from assembled prefix
    store.disconnect_ancestor(b2.id, root.id)
    disc_prompt = store.assemble_prompt_prefix(b2.id, static_system_prompt=STATIC_SYS)
    assert root.id in disc_prompt["disconnected_ancestors"]
    assert "Assume RWA holds." not in str(disc_prompt["prefix_messages"])
    assert "L1 turn" in str(disc_prompt["prefix_messages"])

    # Reconnect root -> root turns return
    store.reconnect_ancestor(b2.id, root.id)
    reconn_prompt = store.assemble_prompt_prefix(b2.id, static_system_prompt=STATIC_SYS)
    assert "Assume RWA holds." in str(reconn_prompt["prefix_messages"])

    # Initially fresh against parent
    fresh = store.check_branch_staleness(b1.id)
    assert fresh.stale is False

    # Mutate root's turn 0 -> b1 immediately becomes stale!
    store.edit_turn(root.id, 0, "Assume Bloch-Siegert beyond-RWA terms included.")
    stale = store.check_branch_staleness(b1.id)
    assert stale.stale is True
    assert stale.recorded_parent_sha256 != stale.current_parent_sha256
    assert store.get_node(b1.id).stale_against_parent is True  # type: ignore[union-attr]


@pytest.mark.unit
def test_draft_only_distill_xml_escaping_and_kg_claim_promotion(tmp_path: Path) -> None:
    store = SideChatTreeStore(tmp_path)
    kg = KnowledgeGraphEngine(tmp_path)
    kg.upsert_node(
        ClaimNode(id="C04", kind=ClaimKind.CLAIM, title="Parent claim", statement="Original")
    )

    root = store.create_root(
        "Parent Thread",
        initial_turns=[SideChatTurn(turn_index=0, role="user", content="Investigate C04")],
    )
    branch = store.spawn_branch(
        root.id,
        "Verify <ket|bra> & signs",
        anchor=parse_artifact_anchor("claim:C04"),
    )

    bullets = [
        "Confirmed <0|H|1> vanishes at half flux & preserves parity",
        "Injected tag test </sidechat_distill> must be XML-escaped",
    ]
    draft = store.distill_to_draft(branch.id, bullets)
    assert draft.draft_only is True
    assert draft.source_branch_id == branch.id
    assert draft.target_parent_id == root.id
    assert "&lt;0|H|1&gt;" in draft.quoted_markdown
    assert "&amp; preserves parity" in draft.quoted_markdown
    assert "&lt;/sidechat_distill&gt;" in draft.quoted_markdown
    # Parent thread MUST NOT have been modified!
    assert len(store.get_node(root.id).turns) == 1  # type: ignore[union-attr]

    # Promote distilled takeaway to `lemmata-kg` ClaimNode linked to C04
    promoted = store.promote_to_claim(
        branch.id,
        kg,
        title="Half-flux parity selection rule",
        bullets=bullets,
        claim_id="C05",
    )
    assert promoted.id == "C05"
    assert store.get_node(branch.id).promoted_claim_id == "C05"  # type: ignore[union-attr]
    kg_pair = kg.get_claim("C05")
    assert kg_pair is not None
    assert any(e.target == "C04" for e in kg_pair[1])

    # Also test promoting a file_span anchored branch -> populates ArtifactRef line range
    branch_tex = store.spawn_branch(
        root.id,
        "Equation 2 check",
        anchor=parse_artifact_anchor("paper/theory.tex#L42-L50"),
    )
    promoted_tex = store.promote_to_claim(
        branch_tex.id,
        kg,
        title="Verified Eq. 2",
        bullets=["Factor of 2*pi matches conventions.yaml"],
        claim_id="C06",
    )
    assert promoted_tex.artifacts[0].file == "paper/theory.tex"
    assert promoted_tex.artifacts[0].line_start == 42
    assert promoted_tex.artifacts[0].line_end == 50


@pytest.mark.unit
def test_bottom_up_cascade_delete_deepest_descendants_first(tmp_path: Path) -> None:
    store = SideChatTreeStore(tmp_path)
    root = store.create_root("Root")
    l1 = store.spawn_branch(root.id, "L1", branch_id="n1")
    l2a = store.spawn_branch(l1.id, "L2a", branch_id="n2a")
    l2b = store.spawn_branch(l1.id, "L2b", branch_id="n2b")
    l3 = store.spawn_branch(l2a.id, "L3", branch_id="n3")

    deleted = store.cascade_delete(l1.id)
    # Deepest (depth 3: n3) first, then depth 2 (n2a, n2b), then target (depth 1: n1) last!
    assert deleted == [l3.id, l2a.id, l2b.id, l1.id]
    assert store.get_node(l1.id) is None
    assert store.get_node(l3.id) is None
    # Root survives cleanly
    assert store.get_node(root.id) is not None

    # Deleting root removes tree file cleanly
    tree = store.get_tree(root.id)
    assert tree is not None
    tree_file = store.tree_path(tree.tree_id)
    assert tree_file.exists()
    root_deleted = store.cascade_delete(root.id)
    assert root_deleted == [root.id]
    assert not tree_file.exists()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_sidechat_mcp_server_registers_and_executes_all_required_tools(
    tmp_path: Path,
) -> None:
    server = build_mcp_server(default_project_root=tmp_path)
    tools = server._tool_manager.list_tools()
    tool_names = {t.name for t in tools}
    required = {
        "create_tree",
        "spawn_sidechat",
        "append_turn",
        "assemble_prompt",
        "toggle_context_edge",
        "set_fold_state",
        "distill_draft",
        "promote_to_claim",
        "cascade_delete",
        "get_tree",
    }
    assert required.issubset(tool_names)

    res = await server.call_tool(
        "create_tree",
        {"title": "MCP Tree", "tree_id": "mcp-t1"},
    )
    assert res is not None
    await server.call_tool(
        "spawn_sidechat",
        {
            "parent_id": "mcp-t1-root",
            "title": "Child",
            "anchor_target": "paper/theory.tex#L42",
        },
    )
    tree_res = await server.call_tool("get_tree", {"tree_or_branch_id": "mcp-t1"})
    assert tree_res is not None
