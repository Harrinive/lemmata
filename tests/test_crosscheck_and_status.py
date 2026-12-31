"""Behavioral tests for Option 1: unified claim status and revision-pinned crosschecks."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.view_server import dispatch_canvas_rpc
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    VISUAL_LAYOUT_FIELDS,
    ArtifactRef,
    ClaimCrosscheck,
    ClaimKind,
    ClaimNode,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    VerificationContract,
    parse_claim_status,
    save_conventions,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    crosscheck_context_sha256,
    is_claim_protected,
    load_crosschecks,
    parse_claim_markdown,
    record_crosscheck,
    render_claim_markdown,
)
from lemmata_kg.observation import load_state as load_obs_state
from lemmata_kg.review_findings import save_review_findings
from lemmata_verify import PhysicsVerificationGate

WORKBENCH_DIR = Path(__file__).resolve().parents[1] / "plugins" / "lemmata"


def _mcp_tools(root: Path) -> dict[str, Any]:
    srv = build_workbench_mcp_server(root)
    return {name: tool.fn for name, tool in srv._tool_manager._tools.items()}  # type: ignore[attr-defined]


def _legacy_semantic_sha256(node: ClaimNode, raw_status: str) -> str:
    semantic = node.model_dump(
        mode="json",
        exclude={
            *VISUAL_LAYOUT_FIELDS,
            "summary",
            "spine_order",
            "tags",
            "curated_by",
            "user_locked",
            "created_at",
            "updated_at",
        },
    )
    semantic["status"] = raw_status
    payload = json.dumps(semantic, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@pytest.mark.unit
def test_canonical_status_serialization_and_legacy_read_compatibility(tmp_path: Path) -> None:
    assert parse_claim_status(None) is EpistemicStatus.DRAFT
    assert parse_claim_status("") is EpistemicStatus.DRAFT
    assert parse_claim_status("draft") is EpistemicStatus.DRAFT
    assert parse_claim_status("working") is EpistemicStatus.DRAFT
    assert parse_claim_status("proposed") is EpistemicStatus.DRAFT
    assert parse_claim_status("verified") is EpistemicStatus.ACCEPTED
    assert parse_claim_status("accepted") is EpistemicStatus.ACCEPTED
    with pytest.raises(ValueError, match="Invalid status"):
        parse_claim_status("bogus_status")

    default_node = ClaimNode(id="C-DEF", title="Default draft", statement="Initial draft result.")
    assert default_node.status is EpistemicStatus.DRAFT
    rendered = render_claim_markdown(default_node)
    assert "status: draft" in rendered

    accepted_node = ClaimNode(
        id="C-ACC",
        kind=ClaimKind.ANALYTIC,
        title="Accepted theorem",
        statement="Exact identity holds.",
        status=EpistemicStatus.ACCEPTED,
    )
    assert "status: accepted" in render_claim_markdown(accepted_node)

    eng = KnowledgeGraphEngine(tmp_path)
    eng.store.claims_dir.mkdir(parents=True, exist_ok=True)
    eng.store.claim_path("C-LEG-WORK").write_text(
        "---\nid: C-LEG-WORK\nkind: numeric\ntitle: Legacy working\nstatus: working\ncurated_by: agent\n---\n\nWorking body.\n",
        encoding="utf-8",
    )
    eng.store.claim_path("C-LEG-PROP").write_text(
        "---\nid: C-LEG-PROP\nkind: numeric\ntitle: Legacy proposed\nstatus: proposed\ncurated_by: agent\n---\n\nBody.\n",
        encoding="utf-8",
    )
    eng.store.claim_path("C-LEG-VER").write_text(
        "---\nid: C-LEG-VER\nkind: analytic\ntitle: Legacy verified\nstatus: verified\n---\n\nProof.\n",
        encoding="utf-8",
    )
    eng.rebuild_index()
    leg_work = eng.get_node("C-LEG-WORK")
    leg_prop = eng.get_node("C-LEG-PROP")
    leg_ver = eng.get_node("C-LEG-VER")
    assert leg_work is not None and leg_work.status is EpistemicStatus.DRAFT
    assert leg_prop is not None and leg_prop.status is EpistemicStatus.DRAFT
    assert leg_ver is not None and leg_ver.status is EpistemicStatus.ACCEPTED

    parsed_work, _ = parse_claim_markdown(eng.store.claim_path("C-LEG-WORK").read_text(encoding="utf-8"))
    parsed_prop, _ = parse_claim_markdown(eng.store.claim_path("C-LEG-PROP").read_text(encoding="utf-8"))
    assert parsed_work.status is EpistemicStatus.DRAFT
    assert parsed_prop.status is EpistemicStatus.DRAFT

    legacy_work_mark = _legacy_semantic_sha256(leg_work, "working")
    legacy_prop_mark = _legacy_semantic_sha256(leg_prop, "proposed")
    assert is_claim_protected(leg_work, {"C-LEG-WORK": legacy_work_mark}) == (False, "")
    assert is_claim_protected(leg_work, {"C-LEG-WORK": _legacy_semantic_sha256(leg_work, "proposed")}) == (False, "")
    assert is_claim_protected(leg_prop, {"C-LEG-PROP": legacy_prop_mark}) == (False, "")
    assert is_claim_protected(leg_prop, {"C-LEG-PROP": _legacy_semantic_sha256(leg_prop, "working")}) == (False, "")
    assert is_claim_protected(leg_prop, {"C-LEG-PROP": "unrelated-older-hash"}) == (
        True,
        "human edit detected (semantic_sha256 drifted from curator watermark)",
    )
    assert is_claim_protected(leg_ver, {"C-LEG-VER": _legacy_semantic_sha256(leg_ver, "verified")}) == (
        True,
        "claim is accepted",
    )

    eng.store.append_event(
        "independent_review",
        "lemmata-verifier",
        {
            "claim_id": "C-LEG-WORK",
            "published_sha256": legacy_work_mark,
            "verdict": "working",
            "rationale": "Needs finer grid.",
        },
    )
    eng.store.append_event(
        "independent_review",
        "lemmata-verifier",
        {
            "claim_id": "C-LEG-PROP",
            "published_sha256": legacy_prop_mark,
            "verdict": "proposed",
            "rationale": "Check boundary term.",
        },
    )
    nodes_by_id = {n.id: n for n in eng.list_nodes()}
    cc_legacy = load_crosschecks(tmp_path, nodes_by_id, eng.list_edges(), load_obs_state(tmp_path))
    assert cc_legacy["C-LEG-WORK"].outcome == "discrepancy"
    assert "finer grid" in cc_legacy["C-LEG-WORK"].note
    assert cc_legacy["C-LEG-PROP"].outcome == "discrepancy"
    assert "boundary term" in cc_legacy["C-LEG-PROP"].note

    tools = _mcp_tools(tmp_path)
    res = tools["record_claims"](
        claims=[
            {
                "id": "C-MCP-LEG-PROP",
                "kind": "analytic",
                "title": "Legacy proposed status input",
                "statement": "Recorded using legacy proposed label.",
                "status": "proposed",
            },
            {
                "id": "C-MCP-LEG-WORK",
                "kind": "analytic",
                "title": "Legacy working status input",
                "statement": "Recorded using legacy working label.",
                "status": "working",
            },
        ],
        workspace=str(tmp_path),
    )
    assert set(res["created"]) == {"C-MCP-LEG-PROP", "C-MCP-LEG-WORK"}
    mcp_leg_prop = eng.get_node("C-MCP-LEG-PROP")
    mcp_leg_work = eng.get_node("C-MCP-LEG-WORK")
    assert mcp_leg_prop is not None and mcp_leg_prop.status is EpistemicStatus.DRAFT
    assert mcp_leg_work is not None and mcp_leg_work.status is EpistemicStatus.DRAFT

    svc = WorkbenchService(tmp_path)
    feed_ver = svc.get_knowledge_feed(status_filter="verified")
    ver_ids = [it["id"] for grp in feed_ver["groups"] for it in grp["items"]]
    assert ver_ids == ["C-LEG-VER"]
    expected_draft_ids = {"C-LEG-WORK", "C-LEG-PROP", "C-MCP-LEG-PROP", "C-MCP-LEG-WORK"}
    for legacy_filter in ("draft", "working", "proposed"):
        feed_filtered = svc.get_knowledge_feed(status_filter=legacy_filter)
        filtered_ids = {it["id"] for grp in feed_filtered["groups"] for it in grp["items"]}
        assert expected_draft_ids.issubset(filtered_ids)
        assert "C-LEG-VER" not in filtered_ids


@pytest.mark.unit
def test_unified_no_auto_accept_across_all_claim_kinds_and_verifier_crosscheck(
    tmp_path: Path,
) -> None:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz"),
        tmp_path / "lemmata/conventions.yaml",
    )
    (tmp_path / "notes").mkdir(parents=True, exist_ok=True)
    (tmp_path / "notes" / "proof.tex").write_text("% exact derivation\n", encoding="utf-8")
    receipt = PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id="c-pass", title="Converged check"),
        metrics={"gap_ghz": 0.42},
        run_id="run-pass-1",
    )
    assert receipt.has_non_vacuous_pass()

    tools = _mcp_tools(tmp_path)
    eng = KnowledgeGraphEngine(tmp_path)

    # Interactive MCP record_claims caps ACCEPTED (and legacy verified) -> WORKING for ALL 4 kinds
    for kind in ("analytic", "assumption", "numeric", "question"):
        cid = f"MCP-{kind.upper()}"
        res = tools["record_claims"](
            claims=[
                {
                    "id": cid,
                    "kind": kind,
                    "title": f"Interactive {kind}",
                    "statement": "Claim written by agent.",
                    "status": "accepted" if kind in ("analytic", "numeric") else "verified",
                    "artifacts": [{"file": "notes/proof.tex"}],
                    **(
                        {"run_id": "run-pass-1", "receipt_id": receipt.receipt_id}
                        if kind == "numeric"
                        else {}
                    ),
                }
            ],
            workspace=str(tmp_path),
        )
        assert res["created"] == [cid]
        node = eng.get_node(cid)
        assert node is not None and node.status is EpistemicStatus.DRAFT
        assert any("downgraded" in w for w in res["warnings"])

    for kind in (ClaimKind.ANALYTIC, ClaimKind.ASSUMPTION, ClaimKind.NUMERIC, ClaimKind.QUESTION):
        cid = f"ENG-{kind.value.upper()}"
        saved = eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=kind,
                title=f"Direct {kind.value}",
                statement="Direct agent upsert.",
                status=EpistemicStatus.ACCEPTED,
                artifacts=[ArtifactRef(file="notes/proof.tex")],
            ),
            actor="agent",
        )
        assert saved.status is EpistemicStatus.DRAFT

    # Researcher actor CAN accept non-question claims directly
    human_saved = eng.upsert_node(
        ClaimNode(
            id="H-ACC",
            kind=ClaimKind.ANALYTIC,
            title="Researcher accepted",
            statement="Directly accepted by researcher.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    assert human_saved.status is EpistemicStatus.ACCEPTED

    # Independent verifier loop (`publish_reviewed_claim`) can accept AND records a ClaimCrosscheck
    cycle = eng.begin_review_cycle()
    eng.upsert_node(
        ClaimNode(
            id="V-CLEAN",
            kind=ClaimKind.NUMERIC,
            title="Verifier clean claim",
            statement="Gap = 0.42 GHz.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="notes/proof.tex", run_id="run-pass-1")],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="V-DISC",
            kind=ClaimKind.NUMERIC,
            title="Verifier discrepancy claim",
            statement="Gap = 0.99 GHz.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="notes/proof.tex", run_id="run-pass-1")],
        ),
        actor="agent",
    )
    pending = eng.pending_review_claims(cycle)
    assert {"V-CLEAN", "V-DISC"}.issubset(pending.keys())

    assert eng.publish_reviewed_claim(
        "V-CLEAN",
        pending["V-CLEAN"],
        cycle,
        status=EpistemicStatus.ACCEPTED,
        rationale="Independent recomputation agrees within 1e-6.",
    )
    assert eng.publish_reviewed_claim(
        "V-DISC",
        pending["V-DISC"],
        cycle,
        status=EpistemicStatus.DRAFT,
        rationale="Sign mismatch in off-diagonal coupling.",
    )
    eng.finish_review_cycle(cycle)

    v_clean = eng.get_node("V-CLEAN")
    v_disc = eng.get_node("V-DISC")
    assert v_clean is not None and v_clean.status is EpistemicStatus.ACCEPTED
    assert v_disc is not None and v_disc.status is EpistemicStatus.DRAFT

    nodes_map = {n.id: n for n in eng.list_nodes()}
    cc_map = load_crosschecks(tmp_path, nodes_map, eng.list_edges(), load_obs_state(tmp_path))
    assert cc_map["V-CLEAN"].outcome == "clean"
    assert cc_map["V-CLEAN"].actor == "lemmata-verifier"
    assert "1e-6" in cc_map["V-CLEAN"].note
    assert cc_map["V-DISC"].outcome == "discrepancy"
    assert "Sign mismatch" in cc_map["V-DISC"].note


@pytest.mark.unit
def test_crosscheck_orthogonal_lifecycle_isolation_and_protected_claims(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-WORK",
            kind=ClaimKind.ANALYTIC,
            title="Working lemma",
            statement="Shift scales as $g^2 / \\Delta$.",
            status=EpistemicStatus.DRAFT,
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-ACC",
            kind=ClaimKind.ANALYTIC,
            title="Accepted theorem",
            statement="Protected accepted statement.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-STALE",
            kind=ClaimKind.NUMERIC,
            title="Explicitly stale sweep",
            statement="Old sweep result.",
            status=EpistemicStatus.STALE,
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-OPEN",
            kind=ClaimKind.QUESTION,
            title="Open question",
            statement="Where is the threshold?",
        ),
        actor="agent",
    )
    for retired_id, retired_status in (
        ("C-REF", EpistemicStatus.REFUTED),
        ("C-SUP", EpistemicStatus.SUPERSEDED),
        ("C-QUAR", EpistemicStatus.QUARANTINED),
    ):
        eng.upsert_node(
            ClaimNode(
                id=retired_id,
                kind=ClaimKind.NUMERIC,
                title=f"Retired {retired_status.value}",
                statement="No longer active.",
                status=retired_status,
            ),
            actor="human",
        )

    # Record baseline file bytes to prove crosschecks NEVER touch claims/*.md or claim_observations.json
    eng.reconcile_claims()
    acc_md_path = eng.store.claim_path("C-ACC")
    work_md_path = eng.store.claim_path("C-WORK")
    obs_path = tmp_path / ".lemmata" / "claim_observations.json"
    acc_bytes_before = acc_md_path.read_bytes()
    work_bytes_before = work_md_path.read_bytes()
    obs_bytes_before = obs_path.read_bytes() if obs_path.exists() else None

    tools = _mcp_tools(tmp_path)

    # 1. Crosscheck-only via record_claims on working, protected accepted, and stale claims (omitting title/statement!)
    cc_only = tools["record_claims"](
        claims=[
            {
                "id": "C-WORK",
                "crosscheck": {"outcome": "clean", "note": "Re-derived via Schrieffer-Wolff."},
            },
            {
                "id": "C-ACC",
                "crosscheck": {"outcome": "clean", "note": "Independent check matches accepted formula."},
            },
            {
                "id": "C-STALE",
                "crosscheck": {"outcome": "discrepancy", "note": "Peak shifted by 12 MHz."},
            },
        ],
        workspace=str(tmp_path),
    )
    assert set(cc_only["crosschecked"]) == {"C-WORK", "C-ACC", "C-STALE"}
    assert cc_only["routed_to_proposals"] == []
    assert WorkbenchService(tmp_path).list_knowledge_proposals() == []
    assert cc_only["created"] == []
    assert cc_only["updated"] == []
    assert acc_md_path.read_bytes() == acc_bytes_before
    assert work_md_path.read_bytes() == work_bytes_before
    assert (obs_path.read_bytes() if obs_path.exists() else None) == obs_bytes_before

    # Verify isolated store format and events log
    cc_file = tmp_path / ".lemmata" / "crosschecks.json"
    assert cc_file.is_file()
    raw_store = json.loads(cc_file.read_text(encoding="utf-8"))
    assert raw_store["version"] == 1
    assert set(raw_store["claims"].keys()) == {"C-WORK", "C-ACC", "C-STALE"}
    assert any(ev.action == "record_crosscheck" for ev in eng.store.read_events())

    # 2. Combined crosscheck + substantive content edit on protected accepted claim:
    #    records the crosscheck directly AND routes the content edit to a proposal (file untouched!)
    combined = tools["record_claims"](
        claims=[
            {
                "id": "C-ACC",
                "title": "Accepted theorem",
                "statement": "Proposed revised wording for accepted theorem.",
                "crosscheck": {"outcome": "discrepancy", "note": "Factor of 2 missing in boundary term."},
            }
        ],
        workspace=str(tmp_path),
    )
    assert combined["crosschecked"] == ["C-ACC"]
    assert len(combined["routed_to_proposals"]) == 1
    assert len(WorkbenchService(tmp_path).list_knowledge_proposals()) == 1
    assert acc_md_path.read_bytes() == acc_bytes_before
    nodes_map = {n.id: n for n in eng.list_nodes()}
    cc_after = load_crosschecks(tmp_path, nodes_map, eng.list_edges(), load_obs_state(tmp_path))
    assert cc_after["C-ACC"].outcome == "discrepancy"
    assert "Factor of 2" in cc_after["C-ACC"].note

    # 3. Rejects question, refuted, superseded, and quarantined claims
    for bad_id in ("Q-OPEN", "C-REF", "C-SUP", "C-QUAR"):
        with pytest.raises(ValueError):
            record_crosscheck(tmp_path, bad_id, outcome="clean", note="Should fail")
        bad_mcp = tools["record_claims"](
            claims=[{"id": bad_id, "crosscheck": {"outcome": "clean", "note": "Should fail"}}],
            workspace=str(tmp_path),
        )
        assert "error" in bad_mcp
        assert bad_mcp["error_type"] == "ValueError"

    # 4. Self-crosscheck guard: creating a brand-new claim with crosscheck in the same
    #    record_claims call (or as a second entry in the same batch) creates the claim as
    #    working, skips recording the crosscheck, and emits a clear warning.
    self_cc = tools["record_claims"](
        claims=[
            {
                "id": "C-NEW-1",
                "kind": "analytic",
                "title": "New derivation cannot self-crosscheck",
                "statement": "Derived inline.",
                "crosscheck": {"outcome": "clean", "note": "Self-checked inline."},
            },
            {
                "id": "C-NEW-2",
                "kind": "analytic",
                "title": "Second new derivation",
                "statement": "Also derived inline.",
            },
            {
                "id": "C-NEW-2",
                "crosscheck": {"outcome": "clean", "note": "Second entry in same batch."},
            },
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in self_cc
    assert set(self_cc["created"]) == {"C-NEW-1", "C-NEW-2"}
    assert "crosschecked" not in self_cc
    assert any("C-NEW-1" in w and "skipped crosscheck" in w for w in self_cc["warnings"])
    assert any("C-NEW-2" in w and "skipped crosscheck" in w for w in self_cc["warnings"])
    nodes_after_new = {n.id: n for n in eng.list_nodes()}
    cc_after_new = load_crosschecks(
        tmp_path, nodes_after_new, eng.list_edges(), load_obs_state(tmp_path)
    )
    assert "C-NEW-1" not in cc_after_new
    assert "C-NEW-2" not in cc_after_new

    # Subsequent independent call on the now-existing claim succeeds normally
    indep_cc = tools["record_claims"](
        claims=[
            {
                "id": "C-NEW-1",
                "crosscheck": {"outcome": "clean", "note": "Fresh subagent verified derivation."},
            }
        ],
        workspace=str(tmp_path),
    )
    assert indep_cc["crosschecked"] == ["C-NEW-1"]
    cc_after_indep = load_crosschecks(
        tmp_path, nodes_after_new, eng.list_edges(), load_obs_state(tmp_path)
    )
    assert cc_after_indep["C-NEW-1"].outcome == "clean"


@pytest.mark.unit
def test_crosscheck_revision_pinning_accept_preservation_and_legacy_fallback(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="A-UP",
            kind=ClaimKind.ASSUMPTION,
            title="Upstream regime",
            statement="Assume $E_J / E_C = 4.0$ with cutoff $N = 60$.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="B-MID",
            kind=ClaimKind.NUMERIC,
            title="Downstream frequency",
            statement="Bare gap is $0.487$ GHz.",
            status=EpistemicStatus.DRAFT,
            conventions_sha256="conv-v1",
            artifacts=[ArtifactRef(file="solver.py", logic_hash="logic-v1")],
        ),
        edges=[KnowledgeEdge(source="B-MID", target="A-UP", kind=EdgeKind.ASSUMES)],
        actor="agent",
    )
    eng.reconcile_claims()

    def _current_cc() -> dict[str, ClaimCrosscheck]:
        nodes = {n.id: n for n in eng.list_nodes()}
        return dict(load_crosschecks(tmp_path, nodes, eng.list_edges(), load_obs_state(tmp_path)))

    # Pin clean crosscheck on working B-MID
    cc = record_crosscheck(tmp_path, "B-MID", outcome="clean", note="Matches ED solver.")
    assert "B-MID" in _current_cc()
    assert _current_cc()["B-MID"].revision == cc.revision

    # 1. Editorial upstream edit on A-UP preserves B-MID's crosscheck!
    a_node_v1 = eng.get_node("A-UP")
    assert a_node_v1 is not None
    a_node_ed = a_node_v1.model_copy(
        update={"statement": "Assume $E_J / E_C = 4.0$ with cutoff $N = 60$ (clarified wording)."}
    )
    eng.upsert_node(a_node_ed, actor="human", editorial=True)
    assert "B-MID" in _current_cc()
    assert _current_cc()["B-MID"].outcome == "clean"

    # 2. Substantive upstream edit on A-UP expires B-MID's crosscheck; reverting restores it!
    a_node_sub = a_node_ed.model_copy(
        update={"statement": "Assume $E_J / E_C = 8.0$ with cutoff $N = 120$."}
    )
    eng.upsert_node(a_node_sub, actor="human")
    sub_change_id = eng.last_change_id
    assert sub_change_id is not None
    eng.reconcile_claims()
    assert "B-MID" not in _current_cc()

    eng.revert_change(sub_change_id, actor="researcher")
    eng.reconcile_claims()
    assert "B-MID" in _current_cc()
    assert _current_cc()["B-MID"].outcome == "clean"

    # 3. Clicking Accept on clean WORKING B-MID PRESERVES crosscheck.outcome == "clean"
    eng.accept_claim("B-MID", actor="researcher")
    assert eng.get_node("B-MID").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert "B-MID" in _current_cc()
    assert _current_cc()["B-MID"].outcome == "clean"

    # 4. Clicking Accept on explicitly STALE claim (mark_claim_stale) PRESERVES clean crosscheck
    eng.mark_claim_stale("B-MID", reason="Recheck sign", actor="researcher")
    assert eng.get_node("B-MID").status is EpistemicStatus.STALE  # type: ignore[union-attr]
    record_crosscheck(tmp_path, "B-MID", outcome="clean", note="Sign rechecked and confirmed.")
    eng.accept_claim("B-MID", actor="researcher")
    assert eng.get_node("B-MID").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert _current_cc()["B-MID"].outcome == "clean"

    # 5. Code logic_hash / conventions drift expires crosscheck; re-checking & accepting preserves new clean check
    eng.flag_logic_hash_change("logic-v1", "logic-v2", actor="curator")
    assert "B-MID" not in _current_cc()
    record_crosscheck(tmp_path, "B-MID", outcome="clean", note="Verified under logic-v2.")
    assert _current_cc()["B-MID"].outcome == "clean"
    eng.accept_claim("B-MID", actor="researcher")
    assert eng.get_node("B-MID").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert _current_cc()["B-MID"].outcome == "clean"

    # 6. Derived-stale claim: upstream changes substantively, agent crosschecks B-MID clean, researcher accepts -> preserved!
    eng.upsert_node(a_node_sub, actor="human")
    eng.reconcile_claims()
    assert eng.get_claim_staleness("B-MID").level == "direct"
    assert "B-MID" not in _current_cc()
    record_crosscheck(tmp_path, "B-MID", outcome="clean", note="Still valid at E_J/E_C=8.0.")
    res_confirm = eng.accept_claim("B-MID", actor="researcher")
    assert res_confirm["confirmed_staleness"] is True
    assert eng.get_claim_staleness("B-MID").level == "fresh"
    assert _current_cc()["B-MID"].outcome == "clean"

    # 7. Editing B-MID's own statement expires its crosscheck
    b_now = eng.get_node("B-MID")
    assert b_now is not None
    eng.upsert_node(
        b_now.model_copy(update={"statement": "Bare gap revised to $0.512$ GHz."}),
        actor="human",
    )
    assert "B-MID" not in _current_cc()

    # Verify crosscheck_context_sha256 is deterministic and excludes status
    nodes_now = {n.id: n for n in eng.list_nodes()}
    edges_now = eng.list_edges()
    obs_now = load_obs_state(tmp_path)
    sha_acc = crosscheck_context_sha256("B-MID", nodes_now, edges_now, obs_now)
    nodes_alt = dict(nodes_now)
    nodes_alt["B-MID"] = nodes_now["B-MID"].model_copy(update={"status": EpistemicStatus.DRAFT})
    assert crosscheck_context_sha256("B-MID", nodes_alt, edges_now, obs_now) == sha_acc

    eng.upsert_node(
        ClaimNode(
            id="C-LEGACY-REV",
            kind=ClaimKind.NUMERIC,
            title="Legacy finding claim",
            statement="Peak is 9.",
            status=EpistemicStatus.DRAFT,
        ),
        actor="agent",
    )
    leg_text = eng.store.claim_path("C-LEGACY-REV").read_text(encoding="utf-8")
    save_review_findings(
        tmp_path,
        {"C-LEGACY-REV": leg_text},
        {"C-LEGACY-REV": ("error", "Independent script yields 7, not 9.")},
    )
    cc_with_legacy = _current_cc()
    assert cc_with_legacy["C-LEGACY-REV"].outcome == "discrepancy"
    assert "yields 7" in cc_with_legacy["C-LEGACY-REV"].note
    assert cc_with_legacy["C-LEGACY-REV"].actor == "lemmata-verifier"


@pytest.mark.unit
def test_batch_accept_claims_rpc_undo_counts_and_outdated_proposals(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    for cid, title in (("C-1", "Claim one"), ("C-2", "Claim two"), ("C-3", "Claim three")):
        eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.ANALYTIC,
                title=title,
                statement=f"Statement for {cid}.",
                status=EpistemicStatus.DRAFT,
            ),
            actor="agent",
        )
    eng.upsert_node(
        ClaimNode(
            id="C-ALREADY",
            kind=ClaimKind.ASSUMPTION,
            title="Already accepted",
            statement="Accepted baseline.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-1",
            kind=ClaimKind.QUESTION,
            title="Open question",
            statement="Unresolved?",
        ),
        actor="agent",
    )

    # Record clean crosschecks on C-1 and C-2 (via view_server RPC for C-1, engine helper for C-2)
    rpc_cc = dispatch_canvas_rpc(
        tmp_path,
        "kg.record_crosscheck",
        {
            "claim_id": "C-1",
            "outcome": "clean",
            "note": "Checked by independent agent.",
            "actor": "acpira",
            "session_id": "sess-cc-1",
        },
    )
    assert rpc_cc["claim_id"] == "C-1"
    assert rpc_cc["crosscheck"]["outcome"] == "clean"
    assert rpc_cc["crosscheck"]["session_id"] == "sess-cc-1"
    record_crosscheck(tmp_path, "C-2", outcome="clean", note="Also clean.")
    record_crosscheck(tmp_path, "C-3", outcome="discrepancy", note="Needs fix.")

    svc = WorkbenchService(tmp_path)
    graph_before = svc.get_knowledge_graph()
    assert graph_before["counts"]["draft"] == 4
    assert graph_before["counts"]["accepted"] == 1
    assert graph_before["counts"]["clean_draft"] == 2
    assert "working" not in graph_before["counts"]
    assert "clean_working" not in graph_before["counts"]
    nodes_before = {n["id"]: n for n in graph_before["nodes"]}
    assert nodes_before["C-1"]["crosscheck"]["outcome"] == "clean"
    assert nodes_before["C-3"]["crosscheck"]["outcome"] == "discrepancy"
    assert "crosscheck" not in nodes_before["Q-1"]

    feed_before = svc.get_knowledge_feed()
    assert feed_before["counts"]["clean_draft"] == 2
    feed_items = {it["id"]: it for grp in feed_before["groups"] for it in grp["items"]}
    assert feed_items["C-1"]["crosscheck"]["outcome"] == "clean"

    with pytest.raises(ValueError, match="Question claim 'Q-1' cannot be accepted"):
        dispatch_canvas_rpc(tmp_path, "kg.accept_claims", {"claim_ids": ["C-1", "Q-1"]})
    c1_pre = eng.get_node("C-1")
    assert c1_pre is not None and c1_pre.status is EpistemicStatus.DRAFT

    # Batch accept via view_server RPC accepts C-1 and C-2, skips C-ALREADY, in one reversible change
    batch_res = dispatch_canvas_rpc(
        tmp_path,
        "kg.accept_claims",
        {"claim_ids": ["C-1", "C-2", "C-ALREADY"]},
    )
    assert batch_res["accepted_ids"] == ["C-1", "C-2"]
    assert batch_res["skipped_ids"] == ["C-ALREADY"]
    assert isinstance(batch_res["change_id"], str) and batch_res["change_id"].startswith("chg-")
    assert eng.get_node("C-1").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_node("C-2").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]

    graph_mid = svc.get_knowledge_graph()
    assert graph_mid["counts"]["accepted"] == 3
    assert graph_mid["counts"]["clean_draft"] == 0
    nodes_mid = {n["id"]: n for n in graph_mid["nodes"]}
    assert nodes_mid["C-1"]["crosscheck"]["outcome"] == "clean"
    assert nodes_mid["C-2"]["crosscheck"]["outcome"] == "clean"

    rev = eng.revert_change(batch_res["change_id"], actor="researcher")
    assert set(rev["restored_nodes"]) == {"C-1", "C-2"}
    c1_reverted = eng.get_node("C-1")
    c2_reverted = eng.get_node("C-2")
    assert c1_reverted is not None and c1_reverted.status is EpistemicStatus.DRAFT
    assert c2_reverted is not None and c2_reverted.status is EpistemicStatus.DRAFT

    # Proposal `outdated` flag emitted alongside `concurrency_conflict`
    pr = eng.propose_refactor(
        "Edit C-1",
        "Propose update",
        [{"op": "update_node", "node_id": "C-1", "fields": {"statement": "Proposed new statement."}}],
    )
    props_fresh = svc.list_knowledge_proposals()
    p_fresh = next(p for p in props_fresh if p["proposal_id"] == pr.proposal_id)
    assert p_fresh["outdated"] is False
    assert p_fresh["concurrency_conflict"] is False

    # Mutate C-1 underneath the proposal -> outdated becomes True
    c1_now = eng.get_node("C-1")
    assert c1_now is not None
    eng.upsert_node(c1_now.model_copy(update={"statement": "Concurrent edit on C-1."}), actor="human")
    props_out = svc.list_knowledge_proposals()
    p_out = next(p for p in props_out if p["proposal_id"] == pr.proposal_id)
    assert p_out["outdated"] is True
    assert p_out["concurrency_conflict"] is True

    # Acpira runtime exposes both kg.accept_claims and kg.record_crosscheck
    payload = (
        "\n".join(
            json.dumps(req)
            for req in [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "rpc/kg.record_crosscheck",
                    "params": {
                        "params": {
                            "cwd": str(tmp_path),
                            "claim_id": "C-1",
                            "outcome": "clean",
                            "note": "Rechecked after concurrent edit.",
                        },
                        "from": "panel",
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "rpc/kg.accept_claims",
                    "params": {
                        "params": {"cwd": str(tmp_path), "claim_ids": ["C-1", "C-2"]},
                        "from": "panel",
                    },
                },
                {"jsonrpc": "2.0", "id": 4, "method": "shutdown", "params": {}},
            ]
        )
        + "\n"
    )
    proc = subprocess.run(
        [sys.executable, "runtime.py"],
        cwd=WORKBENCH_DIR,
        input=payload,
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
    assert by_id[2]["claim_id"] == "C-1"
    assert by_id[2]["crosscheck"]["outcome"] == "clean"
    assert by_id[3]["accepted_ids"] == ["C-1", "C-2"]


@pytest.mark.unit
def test_promote_open_question_in_place_to_numeric_retains_receipt_and_premise_tracking(
    tmp_path: Path,
) -> None:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz"),
        tmp_path / "lemmata/conventions.yaml",
    )
    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "scripts" / "sweep.py").write_text("print('ok')\n", encoding="utf-8")

    tools = _mcp_tools(tmp_path)
    eng = KnowledgeGraphEngine(tmp_path)

    setup = tools["record_claims"](
        claims=[
            {
                "id": "A-BASE",
                "kind": "assumption",
                "title": "Bare resonator coupling sets dispersive regime",
                "statement": "Baseline coupling g = 100 MHz with cutoff N = 60.",
                "cluster": "Readout",
                "artifacts": [{"file": "scripts/sweep.py"}],
            },
            {
                "id": "Q-SWEEP",
                "kind": "question",
                "title": "Where does readout ionization onset occur?",
                "statement": "Planned Floquet photon-number sweep for onset threshold.",
                "cluster": "Readout",
                "edges": [{"target": "A-BASE", "kind": "assumes"}],
            },
            {
                "id": "Q-UMBRELLA",
                "kind": "question",
                "title": "How does gate charge shift high-power dynamics?",
                "statement": "Umbrella question spanning multiple charge-dispersion checks.",
                "cluster": "Readout",
                "edges": [{"target": "A-BASE", "kind": "assumes"}],
            },
        ],
        workspace=str(tmp_path),
    )
    assert set(setup["created"]) == {"A-BASE", "Q-SWEEP", "Q-UMBRELLA"}
    q_before = eng.get_node("Q-SWEEP")
    assert q_before is not None and q_before.kind is ClaimKind.QUESTION
    assert q_before.status is EpistemicStatus.DRAFT

    receipt = PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id="c-ion", title="Ionization sweep check"),
        metrics={"n_crit": 42.5},
        run_id="run-q-sweep-1",
    )
    assert receipt.has_non_vacuous_pass()

    promoted = tools["record_claims"](
        claims=[
            {
                "id": "Q-SWEEP",
                "kind": "numeric",
                "title": "Readout ionization occurs at n_crit = 42.5 photons",
                "summary": "Floquet sweep locates onset at 42.5 photons.",
                "statement": "Branch tracking shows ionization crossing at $n_{\\mathrm{crit}} = 42.5$.",
                "run_id": "run-q-sweep-1",
                "receipt_id": receipt.receipt_id,
                "artifacts": [{"file": "scripts/sweep.py"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in promoted
    assert promoted["updated"] == ["Q-SWEEP"]
    assert promoted["created"] == []
    assert promoted["routed_to_proposals"] == []
    assert {n.id for n in eng.list_nodes()} == {"A-BASE", "Q-SWEEP", "Q-UMBRELLA"}
    assert not any(n.priority.value == "archived" for n in eng.list_nodes())

    node_after = eng.get_node("Q-SWEEP")
    assert node_after is not None
    assert node_after.kind is ClaimKind.NUMERIC
    assert node_after.status is EpistemicStatus.DRAFT
    assert node_after.title == "Readout ionization occurs at n_crit = 42.5 photons"
    assert node_after.summary == "Floquet sweep locates onset at 42.5 photons."
    assert "42.5" in node_after.statement
    assert node_after.cluster == "Readout"
    assert any(
        a.role == "verification_receipt"
        and a.run_id == "run-q-sweep-1"
        and a.file == f"lemmata/receipts/{receipt.receipt_id}.json"
        for a in node_after.artifacts
    )
    assert promoted["claim_effects"]["Q-SWEEP"]["status"] == "draft"
    assert promoted["claim_effects"]["Q-SWEEP"]["receipt_id"] == receipt.receipt_id

    followup = tools["record_claims"](
        claims=[
            {
                "id": "Q-SWEEP",
                "title": "Readout ionization occurs at n_crit = 42.5 photons",
                "statement": "Branch tracking confirms onset at $n_{\\mathrm{crit}} = 42.5$ across $N=60,80$.",
                "run_id": "run-q-sweep-1",
                "receipt_id": receipt.receipt_id,
            },
            {
                "id": "Q-UMBRELLA",
                "title": "How does gate charge shift high-power dynamics?",
                "statement": "Umbrella question refined to cover 21 n_g points.",
            },
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in followup
    q_sweep_after = eng.get_node("Q-SWEEP")
    q_umbrella_after = eng.get_node("Q-UMBRELLA")
    assert q_sweep_after is not None and q_sweep_after.kind is ClaimKind.NUMERIC
    assert q_umbrella_after is not None and q_umbrella_after.kind is ClaimKind.QUESTION

    sup = tools["record_claims"](
        claims=[
            {
                "id": "A-BASE-V2",
                "kind": "assumption",
                "title": "Updated coupling increases dispersive shift",
                "statement": "Revised coupling g = 140 MHz with cutoff N = 80.",
                "cluster": "Readout",
                "artifacts": [{"file": "scripts/sweep.py"}],
                "edges": [{"target": "A-BASE", "kind": "supersedes", "note": "updated hardware params"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in sup
    assert sup["claim_effects"]["Q-SWEEP"]["status"] == "stale"
    assert sup["claim_effects"]["Q-SWEEP"]["staleness_level"] == "direct"
    assert sup["claim_effects"]["Q-SWEEP"]["staleness_severity"] == "hard"
    assert any(
        c["kind"] == "upstream_superseded" and c["source_id"] == "A-BASE"
        for c in sup["claim_effects"]["Q-SWEEP"]["drift_causes"]
    )
    assert eng.get_claim_staleness("Q-SWEEP").level == "direct"
    assert eng.get_claim_staleness("Q-UMBRELLA").level == "fresh"
