from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from lemmata_cli.doctor import run_doctor
from lemmata_cli.scaffolder import init_physics_project
from lemmata_cli.view_server import dispatch_canvas_rpc
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    DEFAULT_EVENTS_REL,
    LEGACY_EVENTS_REL,
    ClaimKind,
    ClaimNode,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    LayoutPaths,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    MarkdownClaimStore,
    parse_claim_markdown,
    render_claim_markdown,
)
from lemmata_kg.curator import (
    DEFAULT_STATE_REL,
    CurationDelta,
    CuratorState,
    EdgeProposalDelta,
    apply_curation_delta,
    load_curator_state,
    save_curator_state,
)


@pytest.mark.unit
def test_events_log_default_path_legacy_migration_and_concurrent_appends(tmp_path: Path) -> None:
    assert LayoutPaths().events_log == DEFAULT_EVENTS_REL == ".research/events.jsonl"

    ws_read = tmp_path / "ws_read"
    legacy_store = MarkdownClaimStore(ws_read, events_rel=LEGACY_EVENTS_REL)
    legacy_store.append_event("upsert_node", "agent", {"claim_id": "C-01"})
    legacy_store.append_event("add_edge", "agent", {"source": "C-01", "target": "A-01"})
    legacy_path = ws_read / LEGACY_EVENTS_REL
    new_path = ws_read / DEFAULT_EVENTS_REL
    assert legacy_path.is_file()
    assert not new_path.exists()

    store = MarkdownClaimStore(ws_read)
    assert store.events_path == new_path
    assert store.latest_event_seq() == 2
    assert new_path.is_file()
    assert legacy_path.is_file()
    assert store.verify_chain().valid is True
    assert len(store.read_events()) == 2

    ev3 = store.append_event("upsert_node", "agent", {"claim_id": "C-02"})
    assert ev3.seq == 3
    assert store.verify_chain().valid is True
    assert len(store.read_events()) == 3
    assert len(MarkdownClaimStore(ws_read, events_rel=LEGACY_EVENTS_REL).read_events()) == 2

    reopened = MarkdownClaimStore(ws_read)
    assert len(reopened.read_events()) == 3
    assert reopened.latest_event_seq() == 3

    ws_append = tmp_path / "ws_append"
    legacy_only = MarkdownClaimStore(ws_append, events_rel=LEGACY_EVENTS_REL)
    legacy_only.append_event("upsert_node", "agent", {"claim_id": "L-01"})
    legacy_only.append_event("upsert_node", "agent", {"claim_id": "L-02"})
    migrated_store = MarkdownClaimStore(ws_append)
    appended = migrated_store.append_event("upsert_node", "agent", {"claim_id": "L-03"})
    assert appended.seq == 3
    chain = migrated_store.verify_chain()
    assert chain.valid is True
    assert chain.event_count == 3
    assert (ws_append / LEGACY_EVENTS_REL).is_file()

    ws_conc = tmp_path / "ws_concurrent"
    conc_store = MarkdownClaimStore(ws_conc)

    def _worker(worker_idx: int) -> list[int]:
        seqs: list[int] = []
        for step in range(10):
            ev = conc_store.append_event(
                "upsert_node",
                f"worker-{worker_idx}",
                {"claim_id": f"C-{worker_idx}-{step}"},
            )
            seqs.append(ev.seq)
        return seqs

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_worker, i) for i in range(8)]
        all_seqs = [seq for fut in futures for seq in fut.result()]

    assert sorted(all_seqs) == list(range(1, 81))
    conc_chain = conc_store.verify_chain()
    assert conc_chain.valid is True
    assert conc_chain.event_count == 80
    assert conc_chain.errors == []


@pytest.mark.unit
def test_render_claim_markdown_omits_unset_layout_fields_and_round_trips_set_values() -> None:
    minimal = ClaimNode(id="C-MIN", title="Minimal claim", statement="No layout fields set.")
    rendered = render_claim_markdown(minimal)
    for field_name in ("layout_x:", "layout_y:", "cluster:", "color:", "pinned_layout:"):
        assert field_name not in rendered

    parsed_min, _ = parse_claim_markdown(rendered)
    assert parsed_min.layout_x is None
    assert parsed_min.layout_y is None
    assert parsed_min.cluster is None
    assert parsed_min.color is None
    assert parsed_min.pinned_layout is False

    positioned = ClaimNode(
        id="C-POS",
        title="Positioned claim",
        statement="Explicit visual fields.",
        layout_x=0.0,
        layout_y=-42.5,
        cluster="dispersive",
        color="#2563eb",
        pinned_layout=True,
    )
    rendered_pos = render_claim_markdown(positioned)
    for field_name in ("layout_x:", "layout_y:", "cluster:", "color:", "pinned_layout:"):
        assert field_name in rendered_pos

    parsed_pos, _ = parse_claim_markdown(rendered_pos)
    assert parsed_pos.layout_x == 0.0
    assert parsed_pos.layout_y == -42.5
    assert parsed_pos.cluster == "dispersive"
    assert parsed_pos.color == "#2563eb"
    assert parsed_pos.pinned_layout is True

    legacy_md = (
        "---\n"
        "id: C-LEGACY\n"
        "kind: numeric\n"
        "title: Legacy frontmatter\n"
        "status: proposed\n"
        "layout_x: null\n"
        "layout_y: null\n"
        "cluster: null\n"
        "color: null\n"
        "pinned_layout: false\n"
        "edges: []\n"
        "---\n\n"
        "Legacy body.\n"
    )
    parsed_legacy, _ = parse_claim_markdown(legacy_md)
    assert parsed_legacy.layout_x is None
    assert parsed_legacy.layout_y is None
    assert parsed_legacy.cluster is None
    assert parsed_legacy.color is None
    assert parsed_legacy.pinned_layout is False


@pytest.mark.unit
def test_mcp_agent_owned_draft_allows_direct_updates_until_human_disk_edit(tmp_path: Path) -> None:
    srv = build_workbench_mcp_server(tmp_path)
    tools = srv._tool_manager._tools
    eng = KnowledgeGraphEngine(tmp_path)

    r1 = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-DRAFT",
                "title": "Draft flux sweep",
                "statement": "Initial estimate $f_{01} = 0.48$ GHz.",
            }
        ],
        workspace=str(tmp_path),
    )
    assert r1["routed_to_proposals"] == []
    assert r1["created"] == ["C-DRAFT"]
    assert eng.get_node("C-DRAFT").status == EpistemicStatus.PROPOSED

    tools["record_claims"].fn(
        claims=[
            {
                "id": "A-BASE",
                "kind": "assumption",
                "title": "Half-flux bias",
                "statement": "Flux bias fixed at $\\Phi_{\\mathrm{ext}} = 0.5\\,\\Phi_0$.",
            }
        ],
        workspace=str(tmp_path),
    )

    node1 = eng.get_node("C-DRAFT")
    assert node1 is not None
    assert node1.curated_by == "agent"
    assert node1.user_locked is False
    state1, _ = load_curator_state(tmp_path / DEFAULT_STATE_REL)
    assert state1.curator_last_semantic_sha256["C-DRAFT"] == node1.semantic_sha256()

    r2 = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-DRAFT",
                "title": "Draft flux sweep",
                "statement": "Refined estimate $f_{01} = 0.487$ GHz.",
            }
        ],
        workspace=str(tmp_path),
    )
    assert r2["routed_to_proposals"] == []
    assert r2["updated"] == ["C-DRAFT"]
    assert not list((tmp_path / ".research" / "proposals").glob("*.json"))
    node2 = eng.get_node("C-DRAFT")
    assert node2 is not None
    assert node2.curated_by == "agent"
    assert "0.487" in node2.statement

    batch_res = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-DRAFT",
                "title": "Draft flux sweep",
                "statement": "Batch-refined estimate $f_{01} = 0.4871$ GHz.",
            }
        ],
        edges=[{"source": "C-DRAFT", "target": "A-BASE", "kind": "depends_on"}],
        workspace=str(tmp_path),
    )
    assert batch_res["updated"] == ["C-DRAFT"]
    assert batch_res["routed_to_proposals"] == []
    assert batch_res["edges_added"] == 1
    assert any(
        e.source == "C-DRAFT" and e.target == "A-BASE" and e.kind is EdgeKind.DEPENDS_ON
        for e in eng.list_edges(node_id="C-DRAFT")
    )

    md_path = tmp_path / "knowledge" / "claims" / "C-DRAFT.md"
    edited_md = md_path.read_text(encoding="utf-8").replace(
        "Batch-refined estimate $f_{01} = 0.4871$ GHz.",
        "Researcher checked $f_{01} = 0.4872$ GHz manually.",
    )
    md_path.write_text(edited_md, encoding="utf-8")

    r3 = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-DRAFT",
                "title": "Draft flux sweep",
                "statement": "Agent wants to overwrite researcher edit.",
            }
        ],
        workspace=str(tmp_path),
    )
    assert len(r3["routed_to_proposals"]) == 1
    assert r3["routed_to_proposals"][0]["proposal_id"].startswith("kpr-")
    assert md_path.read_text(encoding="utf-8") == edited_md


@pytest.mark.unit
def test_curator_stage_c_new_edges_routes_protected_sources_to_proposals(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)

    c_ver = eng.upsert_node(
        ClaimNode(
            id="C-VER",
            title="Verified result",
            statement="Verified frequency.",
            status=EpistemicStatus.VERIFIED,
            curated_by="curator",
        ),
        actor="human",
    )
    c_lock = eng.upsert_node(
        ClaimNode(
            id="C-LOCK",
            title="Locked draft",
            statement="Locked note.",
            status=EpistemicStatus.PROPOSED,
            curated_by="curator",
            user_locked=True,
        )
    )
    c_human_edit = eng.upsert_node(
        ClaimNode(
            id="C-HEDIT",
            title="Curator draft edited by human",
            statement="Original curator prose.",
            status=EpistemicStatus.PROPOSED,
            curated_by="curator",
        )
    )
    c_agent_draft = eng.upsert_node(
        ClaimNode(
            id="C-AGENT",
            title="Unprotected agent draft",
            statement="Agent draft prose.",
            status=EpistemicStatus.PROPOSED,
            curated_by="agent",
        )
    )
    eng.upsert_node(ClaimNode(id="A-1", kind=ClaimKind.ASSUMPTION, title="Assumption 1"))
    eng.upsert_node(ClaimNode(id="A-2", kind=ClaimKind.ASSUMPTION, title="Assumption 2"))

    save_curator_state(
        CuratorState(
            curator_last_semantic_sha256={
                "C-VER": c_ver.semantic_sha256(),
                "C-LOCK": c_lock.semantic_sha256(),
                "C-HEDIT": c_human_edit.semantic_sha256(),
                "C-AGENT": c_agent_draft.semantic_sha256(),
            }
        ),
        tmp_path / DEFAULT_STATE_REL,
    )

    hedit_path = eng.store.claim_path("C-HEDIT")
    hedit_path.write_text(
        hedit_path.read_text(encoding="utf-8").replace(
            "Original curator prose.", "Human edited this file directly."
        ),
        encoding="utf-8",
    )

    protected_before = {
        cid: eng.store.read_raw_markdown(cid) for cid in ("C-VER", "C-LOCK", "C-HEDIT")
    }

    delta = CurationDelta(
        new_edges=[
            EdgeProposalDelta(source="C-VER", target="A-1", kind=EdgeKind.ASSUMES),
            EdgeProposalDelta(source="C-VER", target="A-2", kind=EdgeKind.DEPENDS_ON),
            EdgeProposalDelta(source="C-LOCK", target="A-1", kind=EdgeKind.ASSUMES),
            EdgeProposalDelta(source="C-HEDIT", target="A-1", kind=EdgeKind.DEPENDS_ON),
            EdgeProposalDelta(source="C-AGENT", target="A-1", kind=EdgeKind.DEPENDS_ON),
        ]
    )
    report = apply_curation_delta(tmp_path, delta, engine=eng)

    assert report.created_edges == 1
    assert len(report.proposals_created) == 3

    for cid, before_raw in protected_before.items():
        assert eng.store.read_raw_markdown(cid) == before_raw

    assert any(
        e.source == "C-AGENT" and e.target == "A-1" and e.kind is EdgeKind.DEPENDS_ON
        for e in eng.list_edges(node_id="C-AGENT")
    )

    proposals = [eng.load_proposal(pid) for pid in report.proposals_created]
    ver_pr = next(p for p in proposals if p is not None and p.affected_nodes == ["C-VER"])
    assert len(ver_pr.operations) == 2
    eng.apply_proposal(ver_pr.proposal_id, actor="researcher")
    ver_targets = {e.target for e in eng.list_edges(node_id="C-VER") if e.source == "C-VER"}
    assert ver_targets == {"A-1", "A-2"}


@pytest.mark.unit
def test_record_claims_batch_15_claims_20_edges_single_undo_entry(tmp_path: Path) -> None:
    srv = build_workbench_mcp_server(tmp_path)
    tools = srv._tool_manager._tools
    eng = KnowledgeGraphEngine(tmp_path)

    claims = [
        {
            "id": f"B-{idx:02d}",
            "title": f"Batch claim {idx:02d}",
            "statement": f"Physical statement for claim {idx:02d}.",
            "kind": "assumption" if idx == 1 else "numeric",
        }
        for idx in range(1, 16)
    ]
    edges = [
        {"source": f"B-{idx + 1:02d}", "target": f"B-{idx:02d}", "kind": "depends_on"}
        for idx in range(1, 15)
    ] + [
        {"source": f"B-{idx + 2:02d}", "target": f"B-{idx:02d}", "kind": "cites"}
        for idx in range(1, 7)
    ]
    assert len(claims) == 15
    assert len(edges) == 20

    res = tools["record_claims"].fn(claims=claims, edges=edges, workspace=str(tmp_path))
    assert len(res["created"]) == 15
    assert res["edges_added"] == 20
    assert res["routed_to_proposals"] == []

    hist = eng.list_change_history(limit=50)
    assert len(hist["changes"]) == 1
    batch_entry = hist["changes"][0]
    assert batch_entry["action"] == "batch_record"
    assert len(batch_entry["affected_nodes"]) == 15
    assert "before_files" not in batch_entry
    assert "after_hashes" not in batch_entry

    rev = eng.revert_change(batch_entry["change_id"], actor="researcher")
    assert len(rev["deleted_nodes"]) == 15
    assert eng.list_nodes() == []
    assert list((tmp_path / "knowledge" / "claims").glob("*.md")) == []

    state_after, _ = load_curator_state(tmp_path / DEFAULT_STATE_REL)
    assert state_after.curator_last_semantic_sha256 == {}


@pytest.mark.unit
def test_revert_change_conflict_detection_force_override_and_watermark_sync(tmp_path: Path) -> None:
    srv = build_workbench_mcp_server(tmp_path)
    tools = srv._tool_manager._tools
    eng = KnowledgeGraphEngine(tmp_path)

    tools["record_claims"].fn(
        claims=[{"id": "C-SEQ", "title": "Sequence test", "statement": "Version 1."}],
        workspace=str(tmp_path),
    )
    chg1 = eng.list_change_history(limit=1)["changes"][0]["change_id"]

    tools["record_claims"].fn(
        claims=[{"id": "C-SEQ", "title": "Sequence test", "statement": "Version 2."}],
        workspace=str(tmp_path),
    )
    chg2 = eng.list_change_history(limit=1)["changes"][0]["change_id"]
    node_v2 = eng.get_node("C-SEQ")
    assert node_v2 is not None
    sha_v2 = node_v2.semantic_sha256()

    tools["record_claims"].fn(
        claims=[{"id": "C-SEQ", "title": "Sequence test", "statement": "Version 3."}],
        workspace=str(tmp_path),
    )
    chg3 = eng.list_change_history(limit=1)["changes"][0]["change_id"]
    raw_v3 = eng.store.read_raw_markdown("C-SEQ")

    with pytest.raises(ValueError):
        eng.revert_change(chg2, actor="researcher")
    assert eng.store.read_raw_markdown("C-SEQ") == raw_v3
    chg2_entry = next(
        e for e in eng.list_change_history(limit=20)["changes"] if e["change_id"] == chg2
    )
    assert chg2_entry["reverted"] is False

    eng.revert_change(chg3, actor="researcher")
    node_after_v3_rev = eng.get_node("C-SEQ")
    assert node_after_v3_rev is not None
    assert node_after_v3_rev.statement == "Version 2."
    state_synced, _ = load_curator_state(tmp_path / DEFAULT_STATE_REL)
    assert state_synced.curator_last_semantic_sha256["C-SEQ"] == sha_v2

    direct_followup = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-SEQ",
                "title": "Sequence test",
                "statement": "Version 2b directly after revert.",
            }
        ],
        workspace=str(tmp_path),
    )
    assert direct_followup["routed_to_proposals"] == []
    assert direct_followup["updated"] == ["C-SEQ"]
    chg_v2b = eng.list_change_history(limit=1)["changes"][0]["change_id"]

    md_path = eng.store.claim_path("C-SEQ")
    manual_md = md_path.read_text(encoding="utf-8").replace(
        "Version 2b directly after revert.", "Manual human edit on disk."
    )
    md_path.write_text(manual_md, encoding="utf-8")

    with pytest.raises(ValueError):
        eng.revert_change(chg_v2b, actor="researcher")
    assert md_path.read_text(encoding="utf-8") == manual_md

    forced = dispatch_canvas_rpc(
        tmp_path,
        "kg.revert_change",
        {"change_id": chg_v2b, "force": True},
    )
    assert forced["restored_nodes"] == ["C-SEQ"]
    restored_node = eng.get_node("C-SEQ")
    assert restored_node is not None and restored_node.statement == "Version 2."
    state_after_force, _ = load_curator_state(tmp_path / DEFAULT_STATE_REL)
    assert (
        state_after_force.curator_last_semantic_sha256["C-SEQ"] == restored_node.semantic_sha256()
    )

    raw_hist = json.loads(
        (tmp_path / ".research" / "change_history.json").read_text(encoding="utf-8")
    )
    assert all("after_hashes" in e for e in raw_hist["entries"])
    res_changes, _ = eng.list_researcher_changes_since(0)
    assert all("after_hashes" not in e and "before_files" not in e for e in res_changes)

    with pytest.raises(ValueError):
        eng.revert_change(chg1, actor="researcher")
    eng.revert_change(chg1, actor="researcher", force=True)
    assert eng.get_node("C-SEQ") is None
    state_after_del, _ = load_curator_state(tmp_path / DEFAULT_STATE_REL)
    assert "C-SEQ" not in state_after_del.curator_last_semantic_sha256


@pytest.mark.unit
def test_check_claim_concurrency_catches_revert_delete_neighbors_and_noop_staleness_is_silent(
    tmp_path: Path,
) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-A", kind=ClaimKind.ASSUMPTION, title="Root A", status=EpistemicStatus.VERIFIED
        )
    )
    eng.upsert_node(
        ClaimNode(
            id="C-B", kind=ClaimKind.NUMERIC, title="Child B", status=EpistemicStatus.VERIFIED
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-ISO", kind=ClaimKind.NUMERIC, title="Isolated", status=EpistemicStatus.VERIFIED
        ),
        actor="human",
    )
    eng.add_edge(KnowledgeEdge(source="C-B", target="C-A", kind=EdgeKind.DEPENDS_ON))

    seq_before_noop = eng.latest_event_seq()
    noop_report = eng.propagate_staleness("C-ISO", reason="no downstream")
    assert noop_report.directly_affected == []
    assert noop_report.transitively_affected == []
    assert eng.latest_event_seq() == seq_before_noop

    seq_before_del = eng.latest_event_seq()
    del_res = eng.delete_claim("C-A", actor="researcher")
    conflict_neighbor, _ = eng.check_claim_concurrency("C-B", expected_event_seq=seq_before_del)
    assert conflict_neighbor is True

    seq_before_rev_del = eng.latest_event_seq()
    eng.revert_change(del_res["change_id"], actor="researcher")
    conflict_restored_a, _ = eng.check_claim_concurrency(
        "C-A", expected_event_seq=seq_before_rev_del
    )
    conflict_restored_b, _ = eng.check_claim_concurrency(
        "C-B", expected_event_seq=seq_before_rev_del
    )
    assert conflict_restored_a is True
    assert conflict_restored_b is True

    eng.upsert_node(ClaimNode(id="C-TMP", title="Temporary node"))
    create_chg_id = eng.list_change_history(limit=1)["changes"][0]["change_id"]
    seq_before_rev_create = eng.latest_event_seq()
    eng.revert_change(create_chg_id, actor="researcher")
    conflict_deleted_tmp, _ = eng.check_claim_concurrency(
        "C-TMP", expected_event_seq=seq_before_rev_create
    )
    assert conflict_deleted_tmp is True

    eng.update_visual_layout("C-B", cluster="old-sec", actor="researcher")
    seq_before_rename = eng.latest_event_seq()
    eng.rename_cluster("old-sec", "new-sec", actor="researcher")
    conflict_renamed, _ = eng.check_claim_concurrency("C-B", expected_event_seq=seq_before_rename)
    assert conflict_renamed is True


@pytest.mark.unit
def test_doctor_legacy_events_warnings_and_readonly_behavior(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    init_physics_project(proj, init_git=False)

    legacy_store = MarkdownClaimStore(proj, events_rel=LEGACY_EVENTS_REL)
    legacy_store.append_event("upsert_node", "agent", {"claim_id": "C-OLD"})

    checks_both = {
        c.name: c
        for c in run_doctor(
            project_dir=proj,
            role="server",
            os_name="linux",
            acpira_home=tmp_path / ".acpira",
            ssh_config_path=tmp_path / "ssh_cfg",
        )
    }
    assert checks_both[DEFAULT_EVENTS_REL].status == "ok"
    assert checks_both[LEGACY_EVENTS_REL].status == "warn"
    assert "git rm knowledge/events.jsonl" in checks_both[LEGACY_EVENTS_REL].detail

    (proj / DEFAULT_EVENTS_REL).unlink()
    checks_legacy_only = {
        c.name: c
        for c in run_doctor(
            project_dir=proj,
            role="server",
            os_name="linux",
            acpira_home=tmp_path / ".acpira",
            ssh_config_path=tmp_path / "ssh_cfg",
        )
    }
    assert DEFAULT_EVENTS_REL not in checks_legacy_only
    assert checks_legacy_only[LEGACY_EVENTS_REL].status == "warn"
    assert "auto-migrate" in checks_legacy_only[LEGACY_EVENTS_REL].detail
    assert not (proj / DEFAULT_EVENTS_REL).exists()

    legacy_file = proj / LEGACY_EVENTS_REL
    legacy_file.write_text(
        legacy_file.read_text(encoding="utf-8").replace("C-OLD", "C-TAMPERED"),
        encoding="utf-8",
    )
    checks_tampered = {
        c.name: c
        for c in run_doctor(
            project_dir=proj,
            role="server",
            os_name="linux",
            acpira_home=tmp_path / ".acpira",
            ssh_config_path=tmp_path / "ssh_cfg",
        )
    }
    assert checks_tampered[LEGACY_EVENTS_REL].status == "missing"
    assert not (proj / DEFAULT_EVENTS_REL).exists()
