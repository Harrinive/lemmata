"""Behavioral tests for Lemmata Workbench Phase 1 redesign."""

from __future__ import annotations

import importlib.util
import json
import os
import socket
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.acpira_bridge import (
    AcpiraLocalBridge,
    ReusableThreadingHTTPServer,
    bridge_state_path,
    focus_session_in_acpira,
    send_quote_to_acpira,
    start_verify_in_acpira,
)
from lemmata_cli.view_server import (
    RpcMethodNotFoundError,
    create_view_server,
    dispatch_canvas_rpc,
)
from lemmata_cli.workbench_mcp import (
    RefactorOperationInput,
    build_workbench_mcp_server,
)
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ANALYTICAL_GROUNDED_VERIFIED_KINDS,
    ArtifactRef,
    CardTemplate,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClusterJobSpec,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    RunCard,
    RunStatus,
    VerificationReceipt,
    WorkActivity,
    save_conventions,
)
from lemmata_hpc import CommandResult, SrunxHpcAdapter
from lemmata_kg import (
    KnowledgeGraphEngine,
    list_active_work,
    parse_claim_markdown,
    record_activity,
    render_claim_markdown,
    unlink_activity_claim,
    update_activity_state,
)
from lemmata_runs import LemmataRunStore
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = REPO_ROOT / "plugins" / "lemmata"


def _write_passing_receipt(root: Path, run_id: str) -> VerificationReceipt:
    import tempfile

    from lemmata_core import VerificationContract
    from lemmata_verify import PhysicsVerificationGate

    assert root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    if not (root / "lemmata" / "conventions.yaml").exists():
        save_conventions(ConventionLock(), root / "lemmata" / "conventions.yaml")
    receipt = PhysicsVerificationGate(root).verify_contract(
        VerificationContract(contract_id="test-check", title="Convergence"),
        metrics={"convergence": {40: 0.487, 80: 0.487}},
        run_id=run_id,
    )
    return receipt


@pytest.mark.unit
def test_four_value_claim_kind_validation_and_fail_closed_verified_gate(tmp_path: Path) -> None:
    assert tuple(k.value for k in ClaimKind) == ("assumption", "analytic", "numeric", "question")
    assert (
        frozenset({ClaimKind.ASSUMPTION, ClaimKind.ANALYTIC}) == ANALYTICAL_GROUNDED_VERIFIED_KINDS
    )
    assert ClaimNode(id="C-DEF", title="Default kind").kind is ClaimKind.NUMERIC

    for legacy_kind in (
        "claim",
        "lemma",
        "derivation",
        "evidence",
        "negative_result",
        "regime",
        "source",
        "figure",
    ):
        with pytest.raises(ValidationError):
            ClaimNode.model_validate({"id": "C-BAD", "title": "Legacy", "kind": legacy_kind})
        with pytest.raises(ValueError):
            parse_claim_markdown(
                f"---\nid: C-BAD\nkind: {legacy_kind}\ntitle: Legacy\nstatus: proposed\n---\n\nBody.\n"
            )

    save_conventions(ConventionLock(), tmp_path / "lemmata" / "conventions.yaml")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "proofs.tex").write_text(
        "\\section{Proof}\nClosed form.\n", encoding="utf-8"
    )

    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools: dict[str, Any] = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]

    bad_mcp = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-LEGACY",
                "title": "Legacy kind rejected",
                "statement": "Must fail.",
                "kind": "lemma",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" in bad_mcp
    assert bad_mcp["error_type"] in {"ValueError", "ValidationError"}

    eng_gate = KnowledgeGraphEngine(tmp_path)
    for ok_kind in ("assumption", "analytic"):
        cid_ok = f"OK-{ok_kind.upper()}"
        res_ok = tools["record_claims"].fn(
            claims=[
                {
                    "id": cid_ok,
                    "title": f"Grounded {ok_kind}",
                    "statement": "Backed by workspace note.",
                    "kind": ok_kind,
                    "status": "verified",
                    "artifacts": [{"file": "notes/proofs.tex"}],
                }
            ],
            workspace=str(tmp_path),
        )
        assert res_ok["created"] == [cid_ok]
        assert eng_gate.get_node(cid_ok).status == EpistemicStatus.DRAFT
        assert any("downgraded" in w for w in res_ok["warnings"])

        cid_noart = f"NOART-{ok_kind.upper()}"
        res_ungrounded = tools["record_claims"].fn(
            claims=[
                {
                    "id": cid_noart,
                    "title": f"Ungrounded {ok_kind}",
                    "statement": "Missing backing file.",
                    "kind": ok_kind,
                    "status": "verified",
                    "artifacts": [],
                }
            ],
            workspace=str(tmp_path),
        )
        assert res_ungrounded["created"] == [cid_noart]
        assert eng_gate.get_node(cid_noart).status == EpistemicStatus.DRAFT
        assert any("downgraded" in w for w in res_ungrounded["warnings"])

    num_no_rcpt = tools["record_claims"].fn(
        claims=[
            {
                "id": "NUM-NORCPT",
                "title": "Default numeric without receipt",
                "statement": "Omitted kind defaults to numeric.",
                "status": "verified",
                "artifacts": [{"file": "notes/proofs.tex"}],
            }
        ],
        workspace=str(tmp_path),
    )
    n_norcpt = eng_gate.get_node("NUM-NORCPT")
    assert n_norcpt is not None
    assert n_norcpt.kind == ClaimKind.NUMERIC
    assert n_norcpt.status == EpistemicStatus.DRAFT
    assert any("downgraded" in w for w in num_no_rcpt["warnings"])

    _write_passing_receipt(tmp_path, run_id="run-pass-1")

    num_with_rcpt = tools["record_claims"].fn(
        claims=[
            {
                "id": "NUM-RCPT",
                "title": "Numeric with passing receipt",
                "statement": "Converged sweep.",
                "kind": "numeric",
                "status": "verified",
                "artifacts": [{"file": "notes/proofs.tex", "run_id": "run-pass-1"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert eng_gate.get_node("NUM-RCPT").status == EpistemicStatus.DRAFT
    assert any("downgraded" in w for w in num_with_rcpt["warnings"])

    q_even_with_rcpt = tools["record_claims"].fn(
        claims=[
            {
                "id": "Q-NEVER-VER",
                "title": "Open question cannot verify",
                "statement": "Even with a passing receipt.",
                "kind": "question",
                "status": "verified",
                "artifacts": [{"file": "notes/proofs.tex", "run_id": "run-pass-1"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert eng_gate.get_node("Q-NEVER-VER").status == EpistemicStatus.DRAFT
    assert any("downgraded" in w for w in q_even_with_rcpt["warnings"])


@pytest.mark.unit
def test_summary_roundtrip_staleness_migration_and_verbatim_takeaway(tmp_path: Path) -> None:
    node = ClaimNode(
        id="C-SUM",
        kind=ClaimKind.ANALYTIC,
        title="Soft-mode curvature bound",
        statement=(
            "Curvature vanishes quadratically with rail length $L^{-2}$.\n\n"
            "Full multi-sentence proof setup follows."
        ),
        status=EpistemicStatus.ACCEPTED,
    )
    rendered = render_claim_markdown(node)
    # New writes omit redundant `summary:` frontmatter; paragraph 1 of `statement` serves as takeaway
    assert "summary:" not in rendered
    parsed, _ = parse_claim_markdown(rendered)
    assert parsed.summary == ""
    assert parsed.statement == node.statement
    assert parsed.semantic_sha256() == node.semantic_sha256()

    # Legacy Markdown containing `summary:` frontmatter remains 100% read-compatible
    legacy_md = (
        "---\nid: C-LEGSUM\nkind: analytic\ntitle: Legacy summary claim\n"
        "summary: Legacy explicit summary.\nstatus: verified\n---\n\n\n"
    )
    parsed_leg, _ = parse_claim_markdown(legacy_md)
    assert parsed_leg.summary == "Legacy explicit summary."

    empty_node = ClaimNode(id="C-NOSUM", title="No summary", statement="")
    assert "summary:" not in render_claim_markdown(empty_node)

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(node, actor="human")
    eng.upsert_node(empty_node)
    eng.store.claim_path("C-LEGSUM").write_text(legacy_md, encoding="utf-8")
    eng.rebuild_index()
    eng.upsert_node(
        ClaimNode(
            id="C-CHILD",
            kind=ClaimKind.NUMERIC,
            title="Downstream numerical check",
            statement="Matches analytic scaling.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    eng.add_edge(KnowledgeEdge(source="C-CHILD", target="C-SUM", kind=EdgeKind.DEPENDS_ON))

    changed = node.model_copy(
        update={
            "statement": (
                "Curvature scales as $L^{-3}$ under pinned rails.\n\n"
                "Updated proof setup follows."
            )
        }
    )
    assert changed.semantic_sha256() != node.semantic_sha256()
    child_before = eng.store.claim_path("C-CHILD").read_bytes()
    eng.upsert_node(changed, actor="human")
    child = eng.get_node("C-CHILD")
    assert child is not None and child.status is EpistemicStatus.ACCEPTED
    assert eng.store.claim_path("C-CHILD").read_bytes() == child_before
    assert eng.get_claim_staleness("C-CHILD").level == "direct"

    svc = WorkbenchService(tmp_path)
    graph = svc.get_knowledge_graph()
    nodes_by_id = {n["id"]: n for n in graph["nodes"]}
    assert nodes_by_id["C-CHILD"]["status"] == "accepted"
    assert nodes_by_id["C-CHILD"]["effective_status"] == "stale"
    assert nodes_by_id["C-CHILD"]["staleness"]["level"] == "direct"
    assert nodes_by_id["C-SUM"]["takeaway"] == "Curvature scales as $L^{-3}$ under pinned rails."
    assert nodes_by_id["C-SUM"]["summary"] == "Curvature scales as $L^{-3}$ under pinned rails."
    assert nodes_by_id["C-LEGSUM"]["takeaway"] == "Legacy explicit summary."
    assert nodes_by_id["C-NOSUM"]["summary"] == ""
    assert nodes_by_id["C-NOSUM"]["takeaway"] == ""

    feed = svc.get_knowledge_feed()
    assert "items" not in feed
    feed_by_id = {it["id"]: it for grp in feed["groups"] for it in grp["items"]}
    assert feed_by_id["C-CHILD"]["status"] == "accepted"
    assert feed_by_id["C-CHILD"]["effective_status"] == "stale"
    assert feed_by_id["C-CHILD"]["is_stale"] is True
    assert feed_by_id["C-SUM"]["takeaway"] == "Curvature scales as $L^{-3}$ under pinned rails."
    assert feed_by_id["C-LEGSUM"]["takeaway"] == "Legacy explicit summary."
    assert feed_by_id["C-NOSUM"]["summary"] == ""
    assert feed_by_id["C-NOSUM"]["takeaway"] == ""

    db_path = tmp_path / ".lemmata" / "kg.sqlite"
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            DROP TABLE nodes;
            CREATE TABLE nodes (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                statement TEXT NOT NULL,
                status TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'supporting',
                priority_rationale TEXT NOT NULL DEFAULT '',
                spine_order INTEGER,
                regime_json TEXT NOT NULL,
                artifacts_json TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                conventions_sha256 TEXT,
                curated_by TEXT,
                user_locked INTEGER NOT NULL DEFAULT 0,
                semantic_sha256 TEXT NOT NULL,
                layout_x REAL,
                layout_y REAL,
                cluster TEXT,
                color TEXT,
                pinned_layout INTEGER NOT NULL DEFAULT 0,
                card_template TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
    migrated_eng = KnowledgeGraphEngine(tmp_path)
    reloaded = migrated_eng.get_node("C-LEGSUM")
    assert reloaded is not None
    assert reloaded.summary == "Legacy explicit summary."


@pytest.mark.unit
def test_artifact_ref_label_anchor_role_and_line_end_preservation(tmp_path: Path) -> None:
    (tmp_path / "theory").mkdir()
    (tmp_path / "theory" / "proofs.tex").write_text(
        "\\label{prop:soft}\nProof text.\n", encoding="utf-8"
    )
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "gap.py").write_text(
        "def compute_gap():\n    return 0.42\n", encoding="utf-8"
    )

    eng = KnowledgeGraphEngine(tmp_path)
    node = ClaimNode(
        id="C-ART",
        kind=ClaimKind.ANALYTIC,
        title="Grounded proposition with anchors",
        summary="Proposition 2 bounds the spectral gap.",
        statement="See Proposition 2 and numerical cross-check.",
        status=EpistemicStatus.ACCEPTED,
        artifacts=[
            ArtifactRef(
                file="theory/proofs.tex",
                line_start=12,
                line_end=48,
                role="canonical",
                label="Proof of Proposition 2",
                anchor="\\label{prop:soft}",
            ),
            ArtifactRef(
                file="scripts/gap.py",
                line_start=1,
                line_end=2,
                role="script",
                label="Soft-mode curvature script",
                anchor="def compute_gap",
            ),
            ArtifactRef(
                arxiv_id="2401.00001",
                role="canonical",
                label="Reference preprint",
                anchor="Sec. III",
            ),
        ],
    )
    eng.upsert_node(node)
    for db_file in eng.db_path.parent.glob("kg.sqlite*"):
        db_file.unlink()
    eng.rebuild_index()

    reloaded = eng.get_node("C-ART")
    assert reloaded is not None
    assert reloaded.artifacts == node.artifacts

    svc = WorkbenchService(tmp_path)
    graph_node = next(n for n in svc.get_knowledge_graph()["nodes"] if n["id"] == "C-ART")
    chips = graph_node["artifacts"]
    assert len(chips) == 3

    tex_chip = chips[0]
    assert tex_chip["path"] == "theory/proofs.tex"
    assert tex_chip["line_start"] == 12
    assert tex_chip["line_end"] == 48
    assert tex_chip["role"] == "canonical"
    assert tex_chip["human_label"] == "Proof of Proposition 2"
    assert tex_chip["anchor"] == "\\label{prop:soft}"
    assert tex_chip["vscode_uri"].endswith(":12")

    py_chip = chips[1]
    assert py_chip["role"] == "script"
    assert py_chip["line_end"] == 2
    assert py_chip["human_label"] == "Soft-mode curvature script"
    assert py_chip["anchor"] == "def compute_gap"

    arxiv_chip = chips[2]
    assert arxiv_chip["kind"] == "paper"
    assert arxiv_chip["role"] == "canonical"
    assert arxiv_chip["line_end"] is None
    assert arxiv_chip["human_label"] == "Reference preprint"
    assert arxiv_chip["anchor"] == "Sec. III"


@pytest.mark.unit
def test_delete_node_proposal_diff_apply_and_mcp_input(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    for cid in ("A", "B", "C", "D"):
        eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.ANALYTIC,
                title=f"Node {cid}",
                summary=f"Summary for {cid}.",
                statement=f"Statement {cid}.",
                status=EpistemicStatus.ACCEPTED,
            )
        )
    eng.add_edge(KnowledgeEdge(source="A", target="B", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="D", target="B", kind=EdgeKind.SUPPORTS))
    eng.add_edge(KnowledgeEdge(source="B", target="C", kind=EdgeKind.ASSUMES))
    eng.add_edge(KnowledgeEdge(source="A", target="C", kind=EdgeKind.CITES))

    b_path = eng.store.claim_path("B")
    a_before = eng.store.read_raw_markdown("A")

    pr = eng.propose_refactor(
        title="Delete obsolete node B",
        rationale="Node B is redundant.",
        operations=[{"op": "delete_node", "node_id": "B"}],
    )
    assert "--- a/lemmata/claims/B.md" in pr.unified_diff
    assert "+++ /dev/null" in pr.unified_diff
    assert "--- a/lemmata/claims/A.md" in pr.unified_diff
    assert "--- a/lemmata/claims/D.md" in pr.unified_diff
    assert b_path.is_file()
    assert eng.store.read_raw_markdown("A") == a_before

    svc = WorkbenchService(tmp_path)
    props = svc.list_knowledge_proposals()
    assert len(props) == 1
    assert any(
        row["op"] == "Delete" and row["field"] == "Claim" and "Node B" in row["target"]
        for row in props[0]["change_summaries"]
    )

    applied = eng.apply_proposal(pr.proposal_id, actor="human")
    assert "B" in applied
    assert not b_path.exists()
    assert eng.get_node("B") is None
    assert eng.list_edges(node_id="B") == []

    a_edges = eng.get_claim("A")
    assert a_edges is not None
    assert [(e.target, e.kind) for e in a_edges[1]] == [("C", EdgeKind.CITES)]
    d_edges = eng.get_claim("D")
    assert d_edges is not None and d_edges[1] == []
    assert eng.verify_event_log().valid is True

    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools: dict[str, Any] = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]
    pr_mcp = tools["propose_knowledge_refactor"].fn(
        title="Delete D via MCP",
        rationale="Exercise typed delete_node op.",
        operations=[RefactorOperationInput(op="delete_node", node_id="D")],
        workspace=str(tmp_path),
    )
    assert "error" not in pr_mcp
    assert "+++ /dev/null" in pr_mcp["unified_diff"]


@pytest.mark.unit
def test_curation_rpcs_via_dispatch_and_http_status_mapping(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-1",
            kind=ClaimKind.ASSUMPTION,
            title="Base premise",
            summary="Base premise holds.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            spine_order=1,
            cluster="Old Section",
        )
    )
    eng.upsert_node(
        ClaimNode(
            id="C-2",
            kind=ClaimKind.NUMERIC,
            title="Derived sweep",
            summary="Depends on C-1.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Old Section",
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-ARCH",
            kind=ClaimKind.NUMERIC,
            title="Archived claim",
            summary="Already superseded.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            cluster="Retired",
        )
    )
    eng.add_edge(KnowledgeEdge(source="C-2", target="C-1", kind=EdgeKind.DEPENDS_ON))

    c1_sha = eng.get_node("C-1").semantic_sha256()  # type: ignore[union-attr]

    moved = dispatch_canvas_rpc(
        tmp_path,
        "kg.move_claim_section",
        {"claim_id": "C-2", "cluster": "Moved Section"},
    )
    assert moved["cluster"] == "Moved Section"
    assert eng.get_node("C-2").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]

    renamed = dispatch_canvas_rpc(
        tmp_path,
        "kg.rename_section",
        {"old_cluster": "Old Section", "new_cluster": "Foundations"},
    )
    assert renamed["updated_ids"] == ["C-1"]
    assert renamed["updated_count"] == 1
    assert eng.get_node("C-1").cluster == "Foundations"  # type: ignore[union-attr]
    assert eng.get_node("C-1").semantic_sha256() == c1_sha  # type: ignore[union-attr]

    promoted = dispatch_canvas_rpc(
        tmp_path,
        "kg.set_claim_role",
        {"claim_id": "C-2", "priority": "core"},
    )
    assert promoted["priority"] == "core"
    assert promoted["spine_order"] is None
    assert eng.get_node("C-2").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]

    # Legacy `exploratory` normalizes silently to `supporting`
    demoted = dispatch_canvas_rpc(
        tmp_path,
        "kg.set_claim_role",
        {"claim_id": "C-2", "priority": "exploratory"},
    )
    assert demoted["priority"] == "supporting"
    assert demoted["spine_order"] is None

    with pytest.raises(RpcMethodNotFoundError):
        dispatch_canvas_rpc(tmp_path, "kg.set_verified", {"claim_id": "C-2"})

    stale_res = dispatch_canvas_rpc(
        tmp_path,
        "kg.mark_claim_stale",
        {"claim_id": "C-1", "reason": "Need re-check after convention edit"},
    )
    assert stale_res["trigger_id"] == "C-1"
    assert stale_res["severity"] == "hard"
    assert "C-2" in stale_res["directly_affected"]
    assert "C-2" in stale_res["transitively_affected"]
    assert eng.get_node("C-1").status is EpistemicStatus.STALE  # type: ignore[union-attr]
    assert eng.get_node("C-2").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    c2_stale = eng.get_claim_staleness("C-2")
    assert c2_stale.level == "direct"
    assert c2_stale.severity == "hard"
    assert eng.get_node("C-ARCH").status is EpistemicStatus.SUPERSEDED  # type: ignore[union-attr]

    with pytest.raises(ValueError):
        dispatch_canvas_rpc(tmp_path, "kg.mark_claim_stale", {"claim_id": "C-ARCH"})

    with pytest.raises(RpcMethodNotFoundError):
        dispatch_canvas_rpc(
            tmp_path,
            "kg.propose_remove_edge",
            {"source": "C-2", "target": "C-1", "kind": "depends_on"},
        )
    with pytest.raises(RpcMethodNotFoundError):
        dispatch_canvas_rpc(tmp_path, "kg.propose_delete_claim", {"claim_id": "C-ARCH"})

    rm_edge_res = dispatch_canvas_rpc(
        tmp_path,
        "kg.remove_edge",
        {"source": "C-2", "target": "C-1", "kind": "depends_on"},
    )
    assert rm_edge_res["removed"] is True
    assert rm_edge_res["source"] == "C-2"
    assert rm_edge_res["target"] == "C-1"
    assert rm_edge_res["kind"] == "depends_on"
    assert rm_edge_res["change_id"].startswith("chg-")
    assert eng.get_claim("C-2")[1] == []  # type: ignore[index]

    del_res = dispatch_canvas_rpc(tmp_path, "kg.delete_claim", {"claim_id": "C-ARCH"})
    assert del_res["deleted_id"] == "C-ARCH"
    assert del_res["removed_edges"] == 0
    assert del_res["change_id"].startswith("chg-")
    assert eng.get_node("C-ARCH") is None

    server = create_view_server(tmp_path, host="127.0.0.1", port=0)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/rpc/kg.mark_claim_stale",
            data=json.dumps({"claim_id": "NONEXISTENT"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req, timeout=5)
        assert exc_info.value.code == 404
        err_payload = json.loads(exc_info.value.read().decode("utf-8"))
        assert err_payload["error"] == "Claim 'NONEXISTENT' does not exist"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.unit
def test_reusable_http_server_binds_without_dns_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _forbid_getfqdn(name: str = "") -> str:
        raise AssertionError(f"unexpected socket.getfqdn({name!r})")

    monkeypatch.setattr(socket, "getfqdn", _forbid_getfqdn)
    server = ReusableThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    try:
        host, port = server.server_address[:2]
        assert host == "127.0.0.1"
        assert isinstance(port, int) and port > 0
        assert server.server_name == "127.0.0.1"
        assert server.server_port == port
    finally:
        server.server_close()


@pytest.mark.unit
def test_acpira_local_bridge_loopback_auth_and_clipboard_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_acpira_home = tmp_path / "acpira-home"
    monkeypatch.setenv("ACPIRA_HOME", str(fake_acpira_home))
    state_file = bridge_state_path()
    assert state_file == fake_acpira_home / "plugins" / ".data" / "lemmata" / "bridge.json"

    monkeypatch.delenv("ACPIRA_HOME", raising=False)
    plugin_data_dir = tmp_path / "custom-plugin-data"
    monkeypatch.setenv("ACPIRA_PLUGIN_DATA", str(plugin_data_dir))
    assert (
        bridge_state_path()
        == Path.home() / ".acpira" / "plugins" / ".data" / "lemmata" / "bridge.json"
    )
    monkeypatch.setenv("ACPIRA_HOME", str(fake_acpira_home))

    closed_quote = send_quote_to_acpira("Quote while closed", cwd=tmp_path)
    assert closed_quote["delivered"] is False
    assert closed_quote["via"] == "clipboard_fallback"

    closed_focus = focus_session_in_acpira("sess-missing")
    assert closed_focus["delivered"] is False
    assert closed_focus["via"] == "unavailable"
    assert closed_focus["session_id"] == "sess-missing"

    received_quotes: list[tuple[str, str | None, list[str] | None]] = []
    received_verifies: list[tuple[str, str, str | None]] = []
    received_focuses: list[str] = []

    def on_quote(text: str, cwd: str | None, claim_ids: list[str] | None = None) -> dict[str, Any]:
        received_quotes.append((text, cwd, claim_ids))
        return {"session_id": "sess-quote"}

    def on_verify(prompt: str, cwd: str, claim_id: str | None) -> dict[str, Any]:
        received_verifies.append((prompt, cwd, claim_id))
        return {"session_id": "sess-verify"}

    def on_focus(session_id: str) -> dict[str, Any]:
        received_focuses.append(session_id)
        return {"focused": True}

    bridge = AcpiraLocalBridge(
        on_quote=on_quote,
        on_verify=on_verify,
        on_focus=on_focus,
        state_path=state_file,
    )
    port, token = bridge.start()
    try:
        assert state_file.is_file()
        mode = stat.S_IMODE(state_file.stat().st_mode)
        assert mode == 0o600
        state_data = json.loads(state_file.read_text(encoding="utf-8"))
        assert state_data["port"] == port
        assert state_data["token"] == token
        assert state_data["pid"] == os.getpid()
        assert len(state_data["token"]) >= 20

        q_res = dispatch_canvas_rpc(tmp_path, "acpira.quote", {"text": "See C-01"})
        assert q_res["delivered"] is True
        assert q_res["via"] == "acpira"
        assert q_res["session_id"] == "sess-quote"
        assert received_quotes == [("See C-01", str(tmp_path.resolve()), None)]

        v_res = dispatch_canvas_rpc(
            tmp_path,
            "acpira.verify",
            {"prompt": "Verify convergence of C-01", "claim_id": "C-01"},
        )
        assert v_res["delivered"] is True
        assert v_res["via"] == "acpira"
        assert v_res["session_id"] == "sess-verify"
        assert received_verifies == [
            ("Verify convergence of C-01", str(tmp_path.resolve()), "C-01")
        ]

        f_res = dispatch_canvas_rpc(tmp_path, "acpira.focus", {"session_id": "sess-verify"})
        assert f_res["delivered"] is True
        assert f_res["via"] == "acpira"
        assert f_res["session_id"] == "sess-verify"
        assert f_res["focused"] is True
        assert received_focuses == ["sess-verify"]

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        unauth_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/quote",
            data=b'{"text": "hi"}',
            headers={"Content-Type": "application/json", "Authorization": "Bearer wrong-token"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_401:
            opener.open(unauth_req, timeout=2)
        assert exc_401.value.code == 401

        bad_host_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/quote",
            data=b'{"text": "hi"}',
            headers={
                "Content-Type": "application/json",
                "Host": "evil.example.com",
                "Authorization": f"Bearer {state_data['token']}",
            },
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_403:
            opener.open(bad_host_req, timeout=2)
        assert exc_403.value.code == 403
    finally:
        bridge.stop()

    assert not state_file.exists()
    after_stop = start_verify_in_acpira("Verify after stop", cwd=tmp_path, claim_id="C-01")
    assert after_stop["delivered"] is False
    assert after_stop["via"] == "clipboard_fallback"


@pytest.mark.unit
def test_runtime_wires_acpira_local_bridge_to_composer_and_verify_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    proj = tmp_path / "live-bridge-proj"
    proj.mkdir()
    fake_acpira_home = tmp_path / "acpira-runtime-home"
    monkeypatch.setenv("ACPIRA_HOME", str(fake_acpira_home))
    state_file = fake_acpira_home / "plugins" / ".data" / "lemmata" / "bridge.json"

    proc = subprocess.Popen(
        [sys.executable, "runtime.py"],
        cwd=WORKBENCH_DIR,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={
            **os.environ,
            "ACPIRA_HOME": str(fake_acpira_home),
            "LEMMATA_NO_LAUNCH_ACPIRA": "1",
        },
    )
    assert proc.stdin and proc.stdout

    host_calls: list[tuple[str, dict[str, Any]]] = []
    init_done = threading.Event()

    def _reader() -> None:
        assert proc.stdout and proc.stdin
        for line in proc.stdout:
            msg = json.loads(line)
            method = msg.get("method")
            if method == "session/list":
                host_calls.append((method, msg.get("params") or {}))
                proc.stdin.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": msg["id"],
                            "result": {"sessions": [{"id": "sess-proj-1", "cwd": str(proj)}]},
                        }
                    )
                    + "\n"
                )
                proc.stdin.flush()
            elif method == "session/start":
                host_calls.append((method, msg.get("params") or {}))
                proc.stdin.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": msg["id"],
                            "result": {"session": "sess-verify-99"},
                        }
                    )
                    + "\n"
                )
                proc.stdin.flush()
            elif method in {"ui/composer", "ui/open", "ui/toast", "ui/post", "rows/set"}:
                host_calls.append((method, msg.get("params") or {}))
                proc.stdin.write(
                    json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {"ok": True}}) + "\n"
                )
                proc.stdin.flush()
            elif msg.get("id") == 1:
                init_done.set()

    reader_thread = threading.Thread(target=_reader, daemon=True)
    reader_thread.start()

    try:
        proc.stdin.write(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": 1, "plugin": {"id": "lemmata"}},
                }
            )
            + "\n"
        )
        proc.stdin.flush()
        assert init_done.wait(timeout=8), "runtime initialize timed out"

        deadline = time.monotonic() + 5.0
        while not state_file.is_file() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert state_file.is_file(), "runtime did not publish bridge.json on initialize"

        quote_res = send_quote_to_acpira("Quote claim C-01", cwd=proj)
        assert quote_res["delivered"] is True
        assert quote_res["via"] == "acpira"
        assert quote_res["session"] == "sess-proj-1"

        verify_res = start_verify_in_acpira("Verify C-01 numerically", cwd=proj, claim_id="C-01")
        assert verify_res["delivered"] is True
        assert verify_res["via"] == "acpira"
        assert verify_res["session"] == "sess-verify-99"
        assert verify_res["claim_id"] == "C-01"
    finally:
        proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "shutdown", "params": {}}) + "\n"
        )
        proc.stdin.flush()
        proc.stdin.close()
        reader_thread.join(timeout=8)
        proc.wait(timeout=8)

    assert not state_file.exists(), "runtime did not clean up bridge.json on shutdown"

    composer_calls = [p for m, p in host_calls if m == "ui/composer"]
    assert len(composer_calls) == 1
    assert composer_calls[0]["session"] == "sess-proj-1"
    assert composer_calls[0]["attachments"][0]["kind"] == "text"
    assert composer_calls[0]["attachments"][0]["text"] == "Quote claim C-01"
    assert composer_calls[0]["session"] == "sess-proj-1"
    assert composer_calls[0]["replace"] is False

    start_calls = [p for m, p in host_calls if m == "session/start"]
    assert len(start_calls) == 1
    assert start_calls[0]["cwd"] == str(proj)
    assert start_calls[0]["prompt"] == "Verify C-01 numerically"
    assert start_calls[0]["category"] == "verify"

    open_calls = [p for m, p in host_calls if m == "ui/open"]
    assert any(p.get("session") == "sess-verify-99" for p in open_calls)

    toast_messages = [p.get("text", "") for m, p in host_calls if m == "ui/toast"]
    assert "Quoted in composer" in toast_messages
    assert any("C-01" in msg for msg in toast_messages)


def _load_runtime_module() -> Any:
    mod_name = "_lemmata_runtime_unit_test"
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(mod_name, WORKBENCH_DIR / "runtime.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.unit
def test_rename_cluster_matches_general_tag_derived_mixed_case_and_slug(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-GEN",
            kind=ClaimKind.ASSUMPTION,
            title="Untagged baseline",
            summary="Falls back to General.",
            status=EpistemicStatus.ACCEPTED,
            cluster=None,
            tags=[],
        ),
        actor="human",
    )
    # Write legacy Markdown with `tags:` directly on disk so tag-derived section fallback is exercised
    eng.store.claim_path("C-TAG").write_text(
        "---\nid: C-TAG\nkind: numeric\ntitle: Tag-grouped sweep\nstatus: verified\n"
        "tags:\n- Spectroscopy\n- extra\n---\n\nUses first tag as section.\n",
        encoding="utf-8",
    )
    eng.rebuild_index()
    eng.upsert_node(
        ClaimNode(
            id="C-MIX1",
            kind=ClaimKind.ANALYTIC,
            title="Mixed case one",
            summary="Explicit cluster title case.",
            status=EpistemicStatus.ACCEPTED,
            cluster="Old Section",
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-MIX2",
            kind=ClaimKind.ANALYTIC,
            title="Mixed case two",
            summary="Explicit cluster extra spaces.",
            status=EpistemicStatus.ACCEPTED,
            cluster="old   section",
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-KEEP",
            kind=ClaimKind.ANALYTIC,
            title="Explicit other cluster",
            summary="Has tag Spectroscopy but explicit cluster Keep Me.",
            status=EpistemicStatus.ACCEPTED,
            cluster="Keep Me",
            tags=["Spectroscopy"],
        ),
        actor="human",
    )

    gen_sha = eng.get_node("C-GEN").semantic_sha256()  # type: ignore[union-attr]

    gen_updated = eng.rename_cluster("General", "Core Theory")
    assert gen_updated == ["C-GEN"]
    c_gen = eng.get_node("C-GEN")
    assert c_gen is not None
    assert c_gen.cluster == "Core Theory"
    assert c_gen.status is EpistemicStatus.ACCEPTED
    assert c_gen.semantic_sha256() == gen_sha

    tag_updated = eng.rename_cluster("spectroscopy", "Experimental Data")
    assert tag_updated == ["C-TAG"]
    assert eng.get_node("C-TAG").cluster == "Experimental Data"  # type: ignore[union-attr]
    assert eng.get_node("C-KEEP").cluster == "Keep Me"  # type: ignore[union-attr]

    slug_updated = eng.rename_cluster("old-section", "Unified Section")
    assert slug_updated == ["C-MIX1", "C-MIX2"]
    assert eng.get_node("C-MIX1").cluster == "Unified Section"  # type: ignore[union-attr]
    assert eng.get_node("C-MIX2").cluster == "Unified Section"  # type: ignore[union-attr]

    graph_nodes = {n["id"]: n for n in WorkbenchService(tmp_path).get_knowledge_graph()["nodes"]}
    assert graph_nodes["C-GEN"]["topic"] == "Core Theory"
    assert graph_nodes["C-TAG"]["topic"] == "Experimental Data"
    assert graph_nodes["C-MIX1"]["topic"] == "Unified Section"
    assert graph_nodes["C-MIX2"]["topic"] == "Unified Section"
    assert graph_nodes["C-KEEP"]["topic"] == "Keep Me"


@pytest.mark.unit
def test_acpira_bridge_double_stop_preserves_second_bridge_and_failed_composer_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_file = tmp_path / "acpira" / "bridge.json"
    b2_quotes: list[tuple[str, str | None]] = []

    b1 = AcpiraLocalBridge(
        on_quote=lambda text, cwd, claim_ids=None: {"bridge": 1},
        on_verify=lambda prompt, cwd, cid: {"bridge": 1},
        state_path=state_file,
    )
    b1.start()
    b1.stop()
    assert not state_file.exists()

    b2 = AcpiraLocalBridge(
        on_quote=lambda text, cwd, claim_ids=None: b2_quotes.append((text, cwd)) or {"bridge": 2},
        on_verify=lambda prompt, cwd, cid: {"bridge": 2},
        state_path=state_file,
    )
    _, token2 = b2.start()
    try:
        b1.stop()
        assert state_file.is_file()
        assert json.loads(state_file.read_text(encoding="utf-8"))["token"] == token2
        delivered = send_quote_to_acpira("Still alive", cwd=tmp_path, state_path=state_file)
        assert delivered["delivered"] is True
        assert delivered["via"] == "acpira"
        assert delivered["bridge"] == 2
        assert b2_quotes == [("Still alive", str(tmp_path.resolve()))]
    finally:
        b2.stop()

    bad_state_dir = tmp_path / "dir_as_bridge_file"
    bad_state_dir.mkdir()
    failing_bridge = AcpiraLocalBridge(
        on_quote=lambda text, cwd, claim_ids=None: {},
        on_verify=lambda prompt, cwd, cid: {},
        state_path=bad_state_dir,
    )
    with pytest.raises(OSError):
        failing_bridge.start()
    assert failing_bridge.port is None
    assert failing_bridge.token is None
    assert failing_bridge._server is None
    assert failing_bridge._thread is None

    rt = _load_runtime_module()
    monkeypatch.setattr(rt.plugin, "engine_connected", False)
    rt_state = tmp_path / "rt" / "bridge.json"
    rt_bridge = AcpiraLocalBridge(
        on_quote=rt._handle_bridge_quote,
        on_verify=rt._handle_bridge_verify,
        state_path=rt_state,
    )
    rt_bridge.start()
    try:
        quote_fb = send_quote_to_acpira(
            "Quote when disconnected", cwd=tmp_path, state_path=rt_state
        )
        assert quote_fb["delivered"] is False
        assert quote_fb["via"] == "clipboard_fallback"

        verify_fb = start_verify_in_acpira(
            "Verify when disconnected", cwd=tmp_path, claim_id="C-1", state_path=rt_state
        )
        assert verify_fb["delivered"] is False
        assert verify_fb["via"] == "clipboard_fallback"

        monkeypatch.setattr(rt.plugin, "session_start", lambda **kwargs: "sess-v1")
        monkeypatch.setattr(rt.plugin, "ui_open", lambda sid: False)
        verify_open_fb = start_verify_in_acpira(
            "Verify when ui_open fails", cwd=tmp_path, claim_id="C-1", state_path=rt_state
        )
        assert verify_open_fb["delivered"] is False
        assert verify_open_fb["via"] == "clipboard_fallback"
    finally:
        rt_bridge.stop()


@pytest.mark.unit
def test_runtime_find_matching_session_id_ignores_unrelated_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rt = _load_runtime_module()
    ws_a = tmp_path / "workspace_a"
    ws_b = tmp_path / "workspace_b"
    ws_a.mkdir()
    ws_b.mkdir()

    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(
        rt.plugin,
        "session_list",
        lambda cwd=None: [{"id": "sess-other", "cwd": str(ws_b)}],
    )

    assert rt._find_matching_session_id(str(ws_a)) is None
    assert rt._find_matching_session_id(str(ws_b)) == "sess-other"
    assert rt._find_matching_session_id(None) == "sess-other"


@pytest.mark.unit
def test_sqlite_schema_mismatch_repopulates_all_columns_from_markdown(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-UP",
            kind=ClaimKind.ASSUMPTION,
            title="Upstream premise",
            summary="Upstream summary.",
            status=EpistemicStatus.ACCEPTED,
        )
    )
    # Write legacy Markdown with summary/spine_order/card_template on disk to verify full legacy schema reload
    eng.store.claim_path("C-FULL").write_text(
        "---\n"
        "id: C-FULL\n"
        "kind: analytic\n"
        "title: Full metadata claim\n"
        "summary: Exact gap scales as $E_J / E_C$.\n"
        "status: verified\n"
        "priority: core\n"
        "priority_rationale: Main theorem of manuscript.\n"
        "spine_order: 2\n"
        "curated_by: curator\n"
        "user_locked: true\n"
        "card_template: regime_summary\n"
        "edges:\n"
        "- target: C-UP\n"
        "  kind: depends_on\n"
        "---\n\n"
        "Detailed derivation body.\n",
        encoding="utf-8",
    )
    eng.rebuild_index()

    db_path = tmp_path / ".lemmata" / "kg.sqlite"
    with sqlite3.connect(str(db_path)) as conn:
        saved_fp = conn.execute(
            "SELECT value FROM meta WHERE key = 'claims_fingerprint'"
        ).fetchone()[0]
        conn.executescript(
            """
            DROP TABLE nodes;
            CREATE TABLE nodes (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                statement TEXT NOT NULL,
                status TEXT NOT NULL,
                regime_json TEXT NOT NULL,
                artifacts_json TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                conventions_sha256 TEXT,
                semantic_sha256 TEXT NOT NULL,
                layout_x REAL,
                layout_y REAL,
                cluster TEXT,
                color TEXT,
                pinned_layout INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            INSERT INTO nodes (
                id, kind, title, summary, statement, status, regime_json, artifacts_json,
                tags_json, conventions_sha256, semantic_sha256, layout_x, layout_y,
                cluster, color, pinned_layout, created_at, updated_at
            ) VALUES (
                'C-FULL', 'analytic', 'Stale title', '', 'Stale body', 'proposed',
                '{}', '[]', '[]', NULL, 'deadbeef', NULL, NULL, NULL, NULL, 0,
                '2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00'
            )
            """
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('claims_fingerprint', ?)",
            (saved_fp,),
        )

    reloaded_eng = KnowledgeGraphEngine(tmp_path)
    nodes_by_id = {n.id: n for n in reloaded_eng.list_nodes()}
    full = nodes_by_id["C-FULL"]
    assert full.title == "Full metadata claim"
    assert full.summary == "Exact gap scales as $E_J / E_C$."
    assert full.priority is ClaimPriority.CORE
    assert full.priority_rationale == "Main theorem of manuscript."
    assert full.spine_order == 2
    assert full.curated_by == "curator"
    assert full.user_locked is True
    assert full.card_template is CardTemplate.REGIME_SUMMARY
    assert any(
        e.source == "C-FULL" and e.target == "C-UP" and e.kind is EdgeKind.DEPENDS_ON
        for e in reloaded_eng.list_edges(node_id="C-FULL")
    )


@pytest.mark.unit
def test_reversible_change_history_delete_remove_edge_seen_and_revert(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    c_base = ClaimNode(
        id="C-BASE",
        kind=ClaimKind.ASSUMPTION,
        title="Base assumption",
        summary="Weak coupling regime.",
        status=EpistemicStatus.ACCEPTED,
    )
    c_mid = ClaimNode(
        id="C-MID",
        kind=ClaimKind.ANALYTIC,
        title="Intermediate lemma",
        summary="Follows from weak coupling.",
        status=EpistemicStatus.ACCEPTED,
    )
    c_leaf = ClaimNode(
        id="C-LEAF",
        kind=ClaimKind.NUMERIC,
        title="Leaf numerical check",
        summary="Converged spectrum.",
        status=EpistemicStatus.ACCEPTED,
    )
    eng.upsert_node(c_base, actor="agent")
    eng.upsert_node(c_mid, actor="agent")
    eng.accept_claim("C-BASE", actor="researcher")
    eng.accept_claim("C-MID", actor="researcher")
    eng.upsert_node(c_leaf, actor="human")
    eng.add_edge(
        KnowledgeEdge(source="C-MID", target="C-BASE", kind=EdgeKind.DEPENDS_ON), actor="agent"
    )
    eng.add_edge(
        KnowledgeEdge(source="C-LEAF", target="C-MID", kind=EdgeKind.DEPENDS_ON), actor="agent"
    )

    # Pure no-op upsert and identical add_edge must NOT add duplicate history entries
    hist_before_noop = eng.list_change_history()
    eng.upsert_node(eng.get_node("C-BASE"), actor="agent")  # type: ignore[arg-type]
    eng.add_edge(
        KnowledgeEdge(source="C-MID", target="C-BASE", kind=EdgeKind.DEPENDS_ON), actor="agent"
    )
    hist_after_noop = eng.list_change_history()
    assert len(hist_after_noop["changes"]) == len(hist_before_noop["changes"])
    assert hist_after_noop["unseen_agent_changes"] == 4

    # Mark seen monotonically; researcher edits never increase unseen_agent_changes
    seen_res = dispatch_canvas_rpc(tmp_path, "kg.mark_changes_seen", {})
    assert seen_res["seen_change_seq"] == hist_after_noop["changes"][0]["seq"]
    assert seen_res["unseen_agent_changes"] == 0
    # Passing a smaller seq must never decrease seen_change_seq
    still_seen = dispatch_canvas_rpc(tmp_path, "kg.mark_changes_seen", {"up_to_seq": 1})
    assert still_seen["seen_change_seq"] == seen_res["seen_change_seq"]

    # Direct remove_edge + revert_change restores the edge cleanly
    dispatch_canvas_rpc(
        tmp_path,
        "kg.remove_edge",
        {"source": "C-LEAF", "target": "C-MID", "kind": "depends_on"},
    )
    assert eng.get_claim("C-LEAF")[1] == []  # type: ignore[index]
    hist_rm = dispatch_canvas_rpc(tmp_path, "kg.changes", {"limit": 10})
    assert hist_rm["unseen_agent_changes"] == 0
    rm_entry = hist_rm["changes"][0]
    assert rm_entry["action"] == "remove_edge"
    assert rm_entry["actor_kind"] == "researcher"
    assert rm_entry["seen"] is True

    rev_rm = dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": rm_entry["change_id"]})
    assert rev_rm["reverted_change_id"] == rm_entry["change_id"]
    assert "C-LEAF" in rev_rm["restored_nodes"]
    assert any(
        e.source == "C-LEAF" and e.target == "C-MID" and e.kind is EdgeKind.DEPENDS_ON
        for e in eng.list_edges(node_id="C-LEAF")
    )
    with pytest.raises(ValueError):
        eng.revert_change(rm_entry["change_id"])

    # Direct delete_claim removes C-MID AND strips incoming edge from C-LEAF; revert restores BOTH!
    del_res = dispatch_canvas_rpc(tmp_path, "kg.delete_claim", {"claim_id": "C-MID"})
    assert del_res["deleted_id"] == "C-MID"
    assert del_res["removed_edges"] == 2  # C-LEAF->C-MID incoming + C-MID->C-BASE outgoing
    assert eng.get_node("C-MID") is None
    assert eng.get_claim("C-LEAF")[1] == []  # type: ignore[index]

    rev_del = dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": del_res["change_id"]})
    assert set(rev_del["restored_nodes"]) == {"C-MID", "C-LEAF"}
    assert eng.get_node("C-MID") is not None
    assert any(
        e.source == "C-LEAF" and e.target == "C-MID" and e.kind is EdgeKind.DEPENDS_ON
        for e in eng.list_edges(node_id="C-LEAF")
    )
    assert any(
        e.source == "C-MID" and e.target == "C-BASE" and e.kind is EdgeKind.DEPENDS_ON
        for e in eng.list_edges(node_id="C-MID")
    )

    # Mark stale derives direct/indirect staleness on C-MID and C-LEAF; reverting restores all three to fresh
    dispatch_canvas_rpc(
        tmp_path, "kg.mark_claim_stale", {"claim_id": "C-BASE", "reason": "Check sign"}
    )
    assert eng.get_node("C-BASE").status is EpistemicStatus.STALE  # type: ignore[union-attr]
    assert eng.get_node("C-MID").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_node("C-LEAF").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    smap_marked = eng.get_staleness_map()
    assert smap_marked["C-MID"].level == "direct"
    assert smap_marked["C-MID"].severity == "hard"
    assert smap_marked["C-LEAF"].level == "indirect"
    assert smap_marked["C-LEAF"].waiting_on == ["C-MID"]
    stale_entry = eng.list_change_history(limit=1)["changes"][0]
    assert stale_entry["action"] == "mark_stale"
    eng.revert_change(stale_entry["change_id"], actor="researcher")
    assert eng.get_node("C-BASE").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_node("C-MID").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_node("C-LEAF").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    for cid in ("C-BASE", "C-MID", "C-LEAF"):
        assert eng.get_claim_staleness(cid).level == "fresh"

    # Agent creates a new claim -> unseen_agent_changes increments; reverting deletes the created file
    eng.upsert_node(
        ClaimNode(id="C-NEW", kind=ClaimKind.QUESTION, title="New open question"),
        actor="curator",
    )
    graph = WorkbenchService(tmp_path).get_knowledge_graph()
    assert graph["unseen_agent_changes"] == 1
    assert graph["change_history"][0]["action"] == "create_claim"
    assert graph["change_history"][0]["seen"] is False
    rev_create = eng.revert_change(graph["change_history"][0]["change_id"], actor="researcher")
    assert rev_create["deleted_nodes"] == ["C-NEW"]
    assert eng.get_node("C-NEW") is None
    assert eng.verify_event_log().valid is True


@pytest.mark.unit
def test_activity_ledger_merges_agents_slurm_local_runs_and_prunes_dead_pids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Agent activities (live running, waiting_input, dead PID, expired TTL)
    now_iso = datetime.now(UTC).isoformat(timespec="seconds")
    old_iso = (datetime.now(UTC) - timedelta(hours=2)).isoformat(timespec="seconds")

    record_activity(
        tmp_path,
        WorkActivity(
            id="sess-live",
            kind="agent",
            role="verify",
            state="running",
            claim_ids=["C-1"],
            title="Verify C-1",
            source="acpira",
            session_id="sess-live",
            updated_at=now_iso,
        ),
    )
    # Upsert merges claim_ids preserving order
    record_activity(
        tmp_path,
        WorkActivity(
            id="sess-live",
            kind="agent",
            role="verify",
            state="running",
            claim_ids=["C-2", "C-1"],
            title="Verify C-1",
            source="acpira",
            session_id="sess-live",
            updated_at=now_iso,
        ),
    )
    record_activity(
        tmp_path,
        WorkActivity(
            id="sess-wait",
            kind="agent",
            role="discuss",
            state="waiting_input",
            claim_ids=["C-2"],
            title="Discuss C-2",
            source="acpira",
            session_id="sess-wait",
            updated_at=now_iso,
        ),
    )
    record_activity(
        tmp_path,
        WorkActivity(
            id="loop-dead",
            kind="agent",
            role="explore",
            state="running",
            claim_ids=["C-3"],
            title="Dead worker",
            source="loop",
            pid=999_999_991,
            updated_at=now_iso,
        ),
    )
    record_activity(
        tmp_path,
        WorkActivity(
            id="sess-expired",
            kind="agent",
            role="discuss",
            state="running",
            claim_ids=["C-4"],
            title="Stale running chat",
            source="acpira",
            updated_at=old_iso,
        ),
    )

    # 2. Slurm job submitted with claim_ids via SrunxHpcAdapter (and preserved across poll_cluster_live!)
    script = tmp_path / "sweep.sbatch"
    script.write_text(
        "#!/bin/bash\n#SBATCH --job-name=gap-sweep\n#SBATCH --time=00:30:00\n#SBATCH --mem=4G\npython sim.py\n",
        encoding="utf-8",
    )

    def fake_runner(argv: Any, timeout: int, *, stdin_text: str | None = None) -> CommandResult:
        cmd_str = " ".join(str(x) for x in argv)
        marker_prefix = "__LEMMATA_SBATCH_BEGIN_"
        if marker_prefix in cmd_str:
            tok = cmd_str.split(marker_prefix, 1)[1].split("__", 1)[0]
            return CommandResult(
                returncode=0,
                stdout=f"__LEMMATA_SBATCH_BEGIN_{tok}__\nSubmitted batch job 77889\n__LEMMATA_SBATCH_END_{tok}__:0\n",
            )
        return CommandResult(returncode=0, stdout="")

    adapter = SrunxHpcAdapter(tmp_path, runner=fake_runner)
    job_status = adapter.submit(
        ClusterJobSpec(
            cluster="quest",
            name="gap-sweep",
            script_path=str(script),
            work_dir="$HOME/sweeps",
            claim_ids=["C-1", "C-5"],
        )
    )
    assert job_status.claim_ids == ["C-1", "C-5"]

    # Live Slurm poll refreshes state to running while preserving claim_ids, work_dir, script_path
    def fake_squeue(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout="77889|gap-sweep|RUNNING|short|0:12:04\n",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_squeue)
    polled = WorkbenchService(tmp_path).poll_cluster_live(cluster="quest")
    assert polled["jobs"][0]["state"] == "running"
    assert polled["jobs"][0]["claim_ids"] == ["C-1", "C-5"]
    assert polled["jobs"][0]["work_dir"] == "$HOME/sweeps"
    assert polled["jobs"][0]["script_path"] == str(script)

    # 3. Active local RunCard with claim_ids
    run_store = LemmataRunStore(tmp_path)
    run_store.log_run(
        RunCard(
            run_id="run-live-01",
            name="local_sweep_01",
            status=RunStatus.RUNNING,
            scientific_intent="Check convergence",
            claim_ids=["C-2"],
            tags=["study:Gap Convergence"],
        )
    )
    run_store.log_run(
        RunCard(
            run_id="run-done-02",
            name="local_sweep_02",
            status=RunStatus.SUCCESS,
            scientific_intent="Already done",
            claim_ids=["C-2"],
        )
    )

    active = list_active_work(tmp_path)
    by_id = {a.id: a for a in active}
    assert set(by_id) == {"sess-live", "sess-wait", "sess-expired", "slurm:quest:77889", "run:run-live-01"}
    assert by_id["sess-expired"].state == "running"
    assert "Liveness unknown" in by_id["sess-expired"].summary
    assert "loop-dead" not in by_id
    assert by_id["sess-live"].claim_ids == ["C-1", "C-2"]
    assert by_id["slurm:quest:77889"].kind == "compute"
    assert by_id["slurm:quest:77889"].state == "running"
    assert by_id["slurm:quest:77889"].claim_ids == ["C-1", "C-5"]
    assert by_id["run:run-live-01"].source == "local_run"
    assert by_id["run:run-live-01"].study_id and by_id["run:run-live-01"].study_id.startswith(
        "study-"
    )
    # Running entries sort before waiting_input
    states = [a.state for a in active]
    assert states.index("waiting_input") > max(i for i, s in enumerate(states) if s == "running")

    # Graph payload and activity.list RPC surface the merged live work
    graph = WorkbenchService(tmp_path).get_knowledge_graph()
    assert {a["id"] for a in graph["active_work"]} == set(by_id)
    rpc_list = dispatch_canvas_rpc(tmp_path, "activity.list", {})
    assert {a["id"] for a in rpc_list["activities"]} == set(by_id)

    # Unlinking one claim narrows claim_ids; unlinking the last drops the activity
    assert unlink_activity_claim(tmp_path, "sess-live", "C-1") is True
    assert next(a for a in list_active_work(tmp_path) if a.id == "sess-live").claim_ids == ["C-2"]
    unlink_res = dispatch_canvas_rpc(
        tmp_path, "activity.unlink", {"activity_id": "sess-live", "claim_id": "C-2"}
    )
    assert unlink_res["unlinked"] is True
    assert "sess-live" not in {a.id for a in list_active_work(tmp_path)}


@pytest.mark.unit
def test_runtime_activity_lifecycle_verify_turn_ended_prompt_and_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(id="C-01", kind=ClaimKind.NUMERIC, title="Primary dispersion relation"),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(id="C-02", kind=ClaimKind.ANALYTIC, title="Asymptotic gap bound"),
        actor="agent",
    )

    rt = _load_runtime_module()
    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(rt.plugin, "session_start", lambda **kwargs: "sess-v-1")
    monkeypatch.setattr(rt.plugin, "ui_open", lambda sid: True)
    monkeypatch.setattr(rt.plugin, "ui_composer", lambda text, **kwargs: True)
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        rt.plugin, "session_list", lambda cwd=None: [{"id": "sess-q-1", "cwd": str(tmp_path)}]
    )
    monkeypatch.setattr(rt.curator_scheduler, "schedule", lambda *args, **kwargs: None)

    # 1. Quote alone must NOT create a running activity before prompt submission
    rt._handle_bridge_quote("Look at [C-02]", str(tmp_path), claim_ids=["C-02"])
    assert list_active_work(tmp_path) == []

    # 2. Verify starts a running activity linked to C-01
    rt._handle_bridge_verify("Verify C-01", str(tmp_path), "C-01")
    active = list_active_work(tmp_path)
    assert len(active) == 1
    assert active[0].id == "sess-v-1"
    assert active[0].role == "verify"
    assert active[0].state == "running"
    assert active[0].claim_ids == ["C-01"]

    rt.on_turn_ended({"type": "turn.ended", "data": {"session": "sess-v-1", "cwd": str(tmp_path)}})
    assert list_active_work(tmp_path) == []
    all_after_turn = {a.id: a for a in list_active_work(tmp_path, include_inactive=True)}
    assert all_after_turn["sess-v-1"].state == "done"
    assert all_after_turn["sess-v-1"].claim_ids == ["C-01"]

    # 4. Submitting a prompt on sess-q-1 creates a discuss activity linked to quoted + mentioned claims
    rt.on_prompt({"cwd": str(tmp_path), "session": "sess-q-1", "text": "Can we refine [C-01]?"})
    by_id = {a.id: a for a in list_active_work(tmp_path)}
    assert by_id["sess-q-1"].role == "discuss"
    assert by_id["sess-q-1"].state == "running"
    assert by_id["sess-q-1"].claim_ids == ["C-02", "C-01"]

    rt.on_session_event({"type": "session.deleted", "data": {"session": "sess-v-1"}})
    assert "sess-v-1" not in {a.id for a in list_active_work(tmp_path, include_inactive=True)}


@pytest.mark.unit
def test_turn_ended_marks_done_and_followup_prompt_revives_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(id="C-01", kind=ClaimKind.NUMERIC, title="Primary dispersion relation"),
        actor="agent",
    )

    rt = _load_runtime_module()
    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(rt.plugin, "session_start", lambda **kwargs: "sess-followup")
    monkeypatch.setattr(rt.plugin, "ui_open", lambda sid: True)
    monkeypatch.setattr(rt.plugin, "ui_composer", lambda text, **kwargs: True)
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.curator_scheduler, "schedule", lambda *args, **kwargs: None)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", "none")

    rt._handle_bridge_verify("Verify C-01", str(tmp_path), "C-01")
    active = list_active_work(tmp_path)
    assert len(active) == 1
    assert active[0].id == "sess-followup"
    assert active[0].state == "running"

    rt.on_turn_ended(
        {"type": "turn.ended", "data": {"session": "sess-followup", "cwd": str(tmp_path)}}
    )
    assert list_active_work(tmp_path) == []
    done_item = next(
        a for a in list_active_work(tmp_path, include_inactive=True) if a.id == "sess-followup"
    )
    assert done_item.state == "done"
    assert done_item.claim_ids == ["C-01"]

    act_path = tmp_path / ".lemmata" / "activity.json"
    raw = json.loads(act_path.read_text(encoding="utf-8"))
    old_ts = "2020-01-01T00:00:00+00:00"
    for entry in raw["activities"]:
        if entry["id"] == "sess-followup":
            entry["updated_at"] = old_ts
    act_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    rt.on_prompt(
        {"cwd": str(tmp_path), "session": "sess-followup", "text": "Please double-check step 2."}
    )
    revived = list_active_work(tmp_path)
    assert len(revived) == 1
    assert revived[0].id == "sess-followup"
    assert revived[0].state == "running"
    assert revived[0].claim_ids == ["C-01"]
    assert revived[0].updated_at != old_ts

    rt.on_turn_ended(
        {"type": "turn.ended", "data": {"session": "sess-followup", "cwd": str(tmp_path)}}
    )
    assert list_active_work(tmp_path) == []
    done_again = next(
        a for a in list_active_work(tmp_path, include_inactive=True) if a.id == "sess-followup"
    )
    assert done_again.state == "done"

    record_activity(
        tmp_path,
        WorkActivity(
            id="sess-explicit-wait",
            kind="agent",
            role="verify",
            state="waiting_input",
            claim_ids=["C-01"],
            title="Waiting on researcher",
            source="acpira",
            session_id="sess-explicit-wait",
        ),
    )
    rt.on_turn_ended(
        {"type": "turn.ended", "data": {"session": "sess-explicit-wait", "cwd": str(tmp_path)}}
    )
    waiting = list_active_work(tmp_path)
    assert len(waiting) == 1
    assert waiting[0].id == "sess-explicit-wait"
    assert waiting[0].state == "waiting_input"


@pytest.mark.unit
def test_mcp_knowledge_attaches_focused_and_recorded_claims_to_unmentioned_active_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lemmata_cli.mcp_knowledge import register_knowledge_tools
    from lemmata_kg import attach_claims_to_active_session, mark_active_session

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            title="High-Power Dispersive Readout Limit for a Transmon",
        ),
        actor="agent",
    )
    conv_path = tmp_path / "lemmata" / "conventions.yaml"
    conv_path.parent.mkdir(parents=True, exist_ok=True)
    conv_path.write_text("schema_version: 1\nhbar: '1'\n", encoding="utf-8")

    class _FakeMCP:
        def __init__(self) -> None:
            self.tools: dict[str, Any] = {}

        def tool(self) -> Any:
            def _dec(fn: Any) -> Any:
                self.tools[fn.__name__] = fn
                return fn

            return _dec

    fake_mcp = _FakeMCP()
    register_knowledge_tools(fake_mcp, tmp_path)

    rt = _load_runtime_module()
    monkeypatch.setattr(rt.plugin, "engine_connected", False)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.curator_scheduler, "schedule", lambda *args, **kwargs: None)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", "none")

    rt.on_prompt(
        {
            "cwd": str(tmp_path),
            "session": "sess-unmentioned",
            "text": "How hard can we drive dispersive readout?",
        }
    )
    assert list_active_work(tmp_path, include_inactive=True) == []

    pkt = fake_mcp.tools["query_knowledge"](
        workspace=str(tmp_path),
        as_context_packet=True,
        focus_claim_id="Q-01",
    )
    assert pkt["target_id"] == "Q-01"
    active = list_active_work(tmp_path)
    assert len(active) == 1
    assert active[0].id == "sess-unmentioned"
    assert active[0].state == "running"
    assert active[0].claim_ids == ["Q-01"]
    assert active[0].title == "Discuss: High-Power Dispersive Readout Limit for a Transmon"

    rec = fake_mcp.tools["record_claims"](
        claims=[
            {
                "id": "A-01",
                "title": "Bare transmon spectrum",
                "statement": "Bound states lie below $+E_J$.",
                "kind": "analytic",
                "artifacts": [{"file": "lemmata/conventions.yaml", "line_start": 1, "line_end": 2}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert rec["created"] == ["A-01"]
    batch_res = fake_mcp.tools["record_claims"](
        claims=[
            {
                "id": "C-01",
                "title": "Floquet ionization threshold",
                "statement": "Resonances appear well below $n_{\\mathrm{crit}}$.",
                "kind": "numeric",
                "artifacts": [{"file": "lemmata/conventions.yaml", "line_start": 1, "line_end": 2}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert batch_res["created"] == ["C-01"]
    active = list_active_work(tmp_path)
    assert len(active) == 1
    assert active[0].claim_ids == ["Q-01", "A-01", "C-01"]

    assert unlink_activity_claim(tmp_path, "sess-unmentioned", "Q-01") is True
    fake_mcp.tools["query_knowledge"](
        workspace=str(tmp_path),
        as_context_packet=True,
        focus_claim_id="Q-01",
    )
    active = list_active_work(tmp_path)
    assert active[0].claim_ids == ["A-01", "C-01"]

    rt.on_turn_ended(
        {"type": "turn.ended", "data": {"session": "sess-unmentioned", "cwd": str(tmp_path)}}
    )
    assert list_active_work(tmp_path) == []
    fake_mcp.tools["query_knowledge"](
        workspace=str(tmp_path),
        as_context_packet=True,
        focus_claim_id="Q-01",
    )
    assert list_active_work(tmp_path) == []

    mark_active_session(tmp_path, "sess-parallel-1")
    mark_active_session(tmp_path, "sess-parallel-2")
    assert attach_claims_to_active_session(tmp_path, ["Q-01"]) is None
    attached = attach_claims_to_active_session(
        tmp_path, ["Q-01"], session_id="sess-parallel-2"
    )
    assert attached is not None
    assert attached.id == "sess-parallel-2"
    assert attached.claim_ids == ["Q-01"]


@pytest.mark.unit
def test_prompt_hooks_inject_researcher_edits_once_per_session_watermark(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(id="C-1", kind=ClaimKind.ANALYTIC, title="Dispersion scaling"),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(id="C-2", kind=ClaimKind.NUMERIC, title="Threshold sweep"),
        actor="agent",
    )

    # Researcher deletes C-2 (seq recorded as researcher edit)
    eng.delete_claim("C-2", actor="researcher")

    svc = WorkbenchService(tmp_path)
    # First turn of sess-A sees the recent researcher deletion once
    first = svc.check_prompt_hooks(
        prompt_text="Continue analyzing the spectrum", session_id="sess-A"
    )
    assert first is not None
    assert "Recent researcher updates on the Knowledge Map" in first["context"]
    assert "Deleted 'Threshold sweep'" in first["context"]

    # Second turn of sess-A with no new researcher edits must NOT re-inject
    second = svc.check_prompt_hooks(prompt_text="Run the next check", session_id="sess-A")
    assert second is None

    # Agent edit is NOT injected; new researcher edit IS injected once
    eng.upsert_node(
        ClaimNode(id="C-3", kind=ClaimKind.NUMERIC, title="Agent-added check"),
        actor="agent",
    )
    eng.set_claim_priority("C-1", ClaimPriority.CORE, actor="researcher")
    third = svc.check_prompt_hooks(prompt_text="Summarize core results", session_id="sess-A")
    assert third is not None
    assert "Set 'Dispersion scaling' role to core" in third["context"]
    assert "Agent-added check" not in third["context"]

    fourth = svc.check_prompt_hooks(prompt_text="Anything else?", session_id="sess-A")
    assert fourth is None

    # Backdated researcher edit (> 15 min old) is skipped for a brand-new session
    hist_path = tmp_path / ".lemmata" / "change_history.json"
    raw_hist = json.loads(hist_path.read_text(encoding="utf-8"))
    stale_ts = (datetime.now(UTC) - timedelta(minutes=30)).isoformat(timespec="seconds")
    for entry in raw_hist["entries"]:
        entry["timestamp"] = stale_ts
    hist_path.write_text(json.dumps(raw_hist, indent=2), encoding="utf-8")

    fresh_sess = svc.check_prompt_hooks(prompt_text="Start fresh task", session_id="sess-B")
    assert fresh_sess is None


@pytest.mark.unit
def test_loop_single_cycle_tracks_live_activity_and_cluster_mcp_forwards_claim_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lemmata_core import AgentInvocationResult, LoopConfig
    from lemmata_kg import run_single_cycle

    eng = KnowledgeGraphEngine(tmp_path)
    (tmp_path / "notes.md").write_text("Analytic derivation.\n", encoding="utf-8")
    eng.upsert_node(
        ClaimNode(
            id="C-LOOP",
            kind=ClaimKind.ANALYTIC,
            title="Loop verification target",
            summary="Pending analytic check.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            artifacts=[ArtifactRef(file="notes.md")],
        ),
        actor="agent",
    )

    seen_during_worker: list[WorkActivity] = []
    seen_during_verifier: list[WorkActivity] = []

    def fake_worker(argv: Any, cwd: Path, env: Any, timeout: int) -> AgentInvocationResult:
        seen_during_worker.extend(list_active_work(tmp_path))
        return AgentInvocationResult(
            exit_code=0,
            stdout="Checked analytic steps.",
            stderr="",
            wall_seconds=0.1,
        )

    def fake_verifier(argv: Any, cwd: Path, env: Any, timeout: int) -> AgentInvocationResult:
        seen_during_verifier.extend(list_active_work(tmp_path))
        return AgentInvocationResult(
            exit_code=0,
            stdout='{"verdict": "verified", "rationale": "Consistent.", "missing_checks": []}',
            stderr="",
            wall_seconds=0.1,
        )

    outcome = run_single_cycle(
        tmp_path,
        LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, mode="step", intent="verify_lens", target_id="C-LOOP"),
        runner=fake_worker,
        verifier_runner=fake_verifier,
        system_context="",
    )
    assert outcome.verifier_verdict == "verified"
    assert len(seen_during_worker) == 1
    assert seen_during_worker[0].source == "loop"
    assert seen_during_worker[0].role == "verify"
    assert seen_during_worker[0].state == "running"
    assert seen_during_worker[0].claim_ids == ["C-LOOP"]
    assert len(seen_during_verifier) == 1
    assert seen_during_verifier[0].summary == "Running independent verifier"
    # After completion, activity transitions to done and leaves active list
    assert list_active_work(tmp_path) == []
    all_acts = list_active_work(tmp_path, include_inactive=True)
    assert any(a.id.startswith("loop-C-LOOP-") and a.state == "done" for a in all_acts)

    # Verify cluster_jobs MCP tool forwards claim_ids to ClusterJobSpec -> SrunxHpcAdapter.submit
    (tmp_path / "srunx.toml").write_text(
        '[cluster]\nname = "quest"\nssh_alias = "quest"\naccount = "p12345"\n',
        encoding="utf-8",
    )
    script = tmp_path / "run.sbatch"
    script.write_text(
        "#!/bin/bash\n#SBATCH --job-name=mcp-sweep\n#SBATCH --time=00:15:00\n#SBATCH --mem=2G\npython sim.py\n",
        encoding="utf-8",
    )
    captured_specs: list[ClusterJobSpec] = []

    def fake_submit(self: SrunxHpcAdapter, spec: ClusterJobSpec) -> Any:
        captured_specs.append(spec)
        from lemmata_core import ClusterJobStatus, JobState

        return ClusterJobStatus(
            job_id="99123",
            cluster=spec.cluster,
            name=spec.name,
            state=JobState.PENDING,
            claim_ids=list(spec.claim_ids),
        )

    monkeypatch.setattr(SrunxHpcAdapter, "submit", fake_submit)
    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools: dict[str, Any] = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]
    res = tools["cluster_jobs"].fn(
        action="submit",
        cluster="quest",
        script_path=str(script),
        claim_ids=["C-LOOP", "C-EXTRA"],
        workspace=str(tmp_path),
    )
    assert res["job_id"] == "99123"
    assert res["claim_ids"] == ["C-LOOP", "C-EXTRA"]
    assert len(captured_specs) == 1
    assert captured_specs[0].claim_ids == ["C-LOOP", "C-EXTRA"]


@pytest.mark.unit
def test_revert_change_atomicity_dangling_edge_cleanup_and_neighbor_edit_preservation(
    tmp_path: Path,
) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-BASE",
            kind=ClaimKind.ASSUMPTION,
            title="Base assumption",
            summary="Weak coupling.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-MID",
            kind=ClaimKind.ANALYTIC,
            title="Middle theorem",
            summary="Depends on base.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-CHILD",
            kind=ClaimKind.NUMERIC,
            title="Child sweep",
            summary="Original child summary.",
            statement="Original child statement.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    eng.add_edge(
        KnowledgeEdge(source="C-MID", target="C-BASE", kind=EdgeKind.DEPENDS_ON), actor="agent"
    )
    eng.add_edge(
        KnowledgeEdge(source="C-CHILD", target="C-MID", kind=EdgeKind.DEPENDS_ON), actor="agent"
    )

    # 1. Deleting C-MID strips C-CHILD->C-MID; editing C-CHILD afterward and reverting delete_claim
    # must restore C-MID ("added") AND re-add the edge WITHOUT overwriting C-CHILD's newer edits.
    del_res = eng.delete_claim("C-MID", actor="researcher")
    assert eng.get_node("C-MID") is None
    child_now = eng.get_node("C-CHILD")
    assert child_now is not None
    eng.upsert_node(
        child_now.model_copy(
            update={
                "statement": "Newer researcher statement that must survive revert.",
            }
        ),
        actor="researcher",
    )

    rev_del = eng.revert_change(del_res["change_id"], actor="researcher")
    assert set(rev_del["restored_nodes"]) == {"C-MID", "C-CHILD"}
    restored_mid = eng.get_node("C-MID")
    assert restored_mid is not None and restored_mid.title == "Middle theorem"
    updated_child_pair = eng.get_claim("C-CHILD")
    assert updated_child_pair is not None
    updated_child, child_edges = updated_child_pair
    assert updated_child.statement == "Newer researcher statement that must survive revert."
    assert any(
        e.source == "C-CHILD" and e.target == "C-MID" and e.kind is EdgeKind.DEPENDS_ON
        for e in child_edges
    )
    rev_entry = eng.list_change_history(limit=1)["changes"][0]
    assert rev_entry["node_actions"]["C-MID"] == "added"
    assert rev_entry["node_actions"]["C-CHILD"] == "updated"

    # 2. Reverting a create_claim deletes the claim, strips dangling incoming edges from other claims,
    # records the deleted claim's real title, and snapshotting lets double-revert restore both.
    eng.upsert_node(
        ClaimNode(id="C-NEW", kind=ClaimKind.QUESTION, title="Transient open question"),
        actor="agent",
    )
    create_chg_id = eng.list_change_history(limit=1)["changes"][0]["change_id"]
    eng.add_edge(
        KnowledgeEdge(source="C-CHILD", target="C-NEW", kind=EdgeKind.CITES), actor="agent"
    )

    rev_create = eng.revert_change(create_chg_id, actor="researcher")
    assert rev_create["deleted_nodes"] == ["C-NEW"]
    assert "C-CHILD" in rev_create["restored_nodes"]
    assert eng.get_node("C-NEW") is None
    assert all(e.target != "C-NEW" for e in eng.list_edges(node_id="C-CHILD"))
    rev_create_entry = eng.list_change_history(limit=1)["changes"][0]
    assert "Transient open question" in rev_create_entry["affected_titles"]

    # Reverting the revert brings back C-NEW and C-CHILD -> C-NEW
    eng.revert_change(rev_create_entry["change_id"], actor="researcher")
    assert eng.get_node("C-NEW") is not None
    assert any(
        e.source == "C-CHILD" and e.target == "C-NEW" and e.kind is EdgeKind.CITES
        for e in eng.list_edges(node_id="C-CHILD")
    )

    # 3. Corrupted snapshot validation fails BEFORE any partial disk writes.
    eng.mark_claim_stale("C-BASE", reason="Trigger cascade", actor="researcher")
    stale_chg_id = eng.list_change_history(limit=1)["changes"][0]["change_id"]
    hist_path = tmp_path / ".lemmata" / "change_history.json"
    raw_hist = json.loads(hist_path.read_text(encoding="utf-8"))
    for entry in raw_hist["entries"]:
        if entry["change_id"] == stale_chg_id:
            entry["before_files"]["C-MID"] = "---\nid: WRONG-ID\ntitle: Bad\n---\n\nCorrupt.\n"
    hist_path.write_text(json.dumps(raw_hist, indent=2), encoding="utf-8")

    c_base_before = eng.store.read_raw_markdown("C-BASE")
    with pytest.raises(ValueError, match="mismatch"):
        eng.revert_change(stale_chg_id, actor="researcher")
    assert eng.store.read_raw_markdown("C-BASE") == c_base_before
    stale_entry_after = next(
        e for e in eng.list_change_history(limit=20)["changes"] if e["change_id"] == stale_chg_id
    )
    assert stale_entry_after["reverted"] is False

    # 4. Zero-disk-change revert marks target reverted without emitting a broken empty revert entry.
    eng.upsert_node(
        ClaimNode(id="C-GONE", kind=ClaimKind.QUESTION, title="Already gone"),
        actor="agent",
    )
    gone_chg_id = eng.list_change_history(limit=1)["changes"][0]["change_id"]
    eng.store.delete_claim("C-GONE")
    before_count = len(eng.list_change_history(limit=100)["changes"])
    noop_rev = eng.revert_change(gone_chg_id, actor="researcher")
    assert noop_rev["deleted_nodes"] == []
    assert noop_rev["restored_nodes"] == []
    after_entries = eng.list_change_history(limit=100)["changes"]
    assert len(after_entries) == before_count
    assert next(e for e in after_entries if e["change_id"] == gone_chg_id)["reverted"] is True


@pytest.mark.unit
def test_scoped_conventions_and_logic_hash_revert_stale_accuracy_and_malformed_history(
    tmp_path: Path,
) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-TRIG",
            kind=ClaimKind.NUMERIC,
            title="Convention-pinned root",
            status=EpistemicStatus.ACCEPTED,
            conventions_sha256="conv-old",
            artifacts=[ArtifactRef(file="sim.py", logic_hash="hash-v1")],
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-DOWN",
            kind=ClaimKind.NUMERIC,
            title="Downstream derived claim",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    eng.add_edge(
        KnowledgeEdge(source="C-DOWN", target="C-TRIG", kind=EdgeKind.DEPENDS_ON), actor="agent"
    )

    # Conventions change flags C-TRIG on disk and derives direct/hard staleness on C-DOWN under ONE atomic change entry.
    before_len = len(eng.list_change_history(limit=50)["changes"])
    eng.flag_conventions_change("conv-new", actor="agent")
    after_changes = eng.list_change_history(limit=50)["changes"]
    assert len(after_changes) == before_len + 1
    conv_entry = after_changes[0]
    assert set(conv_entry["affected_nodes"]) == {"C-TRIG"}
    assert eng.get_node("C-TRIG").status is EpistemicStatus.STALE  # type: ignore[union-attr]
    assert eng.get_node("C-DOWN").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_claim_staleness("C-DOWN").level == "direct"
    assert eng.get_claim_staleness("C-DOWN").severity == "hard"

    eng.revert_change(conv_entry["change_id"], actor="researcher")
    assert eng.get_node("C-TRIG").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_node("C-DOWN").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_claim_staleness("C-TRIG").level == "fresh"
    assert eng.get_claim_staleness("C-DOWN").level == "fresh"

    # Logic hash change also snapshots trigger + derived observation state atomically.
    before_logic_len = len(eng.list_change_history(limit=50)["changes"])
    eng.flag_logic_hash_change("hash-v1", "hash-v2", actor="agent")
    logic_changes = eng.list_change_history(limit=50)["changes"]
    assert len(logic_changes) == before_logic_len + 1
    logic_entry = logic_changes[0]
    assert set(logic_entry["affected_nodes"]) == {"C-TRIG"}
    assert eng.get_claim_staleness("C-DOWN").level == "direct"
    assert eng.get_claim_staleness("C-DOWN").severity == "hard"
    eng.revert_change(logic_entry["change_id"], actor="researcher")
    assert eng.get_node("C-TRIG").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_node("C-DOWN").status is EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_claim_staleness("C-TRIG").level == "fresh"
    assert eng.get_claim_staleness("C-DOWN").level == "fresh"

    # mark_claim_stale on an ALREADY-stale root records own_drift on C-TRIG without rewriting C-DOWN.md.
    eng.upsert_node(
        eng.get_node("C-TRIG").model_copy(update={"status": EpistemicStatus.STALE}),  # type: ignore[union-attr]
        auto_propagate=False,
        actor="agent",
    )
    rep_already = eng.mark_claim_stale("C-TRIG", reason="Re-propagate", actor="researcher")
    assert "C-DOWN" in rep_already.directly_affected
    assert eng.get_claim_staleness("C-DOWN").level == "direct"
    stale_entry = eng.list_change_history(limit=1)["changes"][0]
    assert stale_entry["affected_nodes"] == ["C-TRIG"]
    assert list(stale_entry["node_actions"].keys()) == ["C-TRIG"]

    # No-op churn: identical upsert_node, identical set_claim_priority, and missing remove_edge op
    # do NOT append new events or rewrite files.
    events_before = eng.latest_event_seq()
    raw_before = eng.store.read_raw_markdown("C-DOWN")
    eng.upsert_node(eng.get_node("C-DOWN"), actor="agent")  # type: ignore[arg-type]
    eng.set_claim_priority("C-DOWN", ClaimPriority.SUPPORTING, actor="researcher")
    assert eng.latest_event_seq() == events_before
    assert eng.store.read_raw_markdown("C-DOWN") == raw_before

    noop_pr = eng.propose_refactor(
        title="Remove non-existent edge",
        rationale="Should be a no-op.",
        operations=[{"op": "remove_edge", "source": "C-DOWN", "target": "C-TRIG", "kind": "cites"}],
    )
    assert noop_pr.affected_nodes == []
    assert noop_pr.unified_diff == ""

    # Malformed entry in change_history.json does not break list_change_history or kg.graph.
    hist_path = tmp_path / ".lemmata" / "change_history.json"
    raw_hist = json.loads(hist_path.read_text(encoding="utf-8"))
    raw_hist["entries"].append({"change_id": "chg-bad", "seq": "not-an-int", "actor_kind": "alien"})
    hist_path.write_text(json.dumps(raw_hist, indent=2), encoding="utf-8")

    graph = WorkbenchService(tmp_path).get_knowledge_graph()
    assert len(graph["change_history"]) >= 1
    assert all(ch["change_id"] != "chg-bad" for ch in graph["change_history"])


@pytest.mark.unit
def test_activity_readonly_prune_merged_slurm_unlink_sqlite_uri_and_poll_race(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "proj#1?v=2%20test"
    ws.mkdir()

    old_iso = (datetime.now(UTC) - timedelta(hours=2)).isoformat(timespec="seconds")
    record_activity(
        ws,
        WorkActivity(
            id="sess-old",
            kind="agent",
            role="discuss",
            state="running",
            claim_ids=["C-1"],
            title="Old chat",
            source="acpira",
            updated_at=old_iso,
        ),
    )
    act_file = ws / ".lemmata" / "activity.json"
    raw_before = act_file.read_text(encoding="utf-8")

    naive_now = datetime.now(UTC).replace(tzinfo=None)
    assert [a.id for a in list_active_work(ws, now=naive_now)] == ["sess-old"]
    all_views = list_active_work(ws, include_inactive=True, now=naive_now)
    assert all_views[0].state == "running"
    assert "Liveness unknown" in all_views[0].summary
    assert all_views[0].updated_at == old_iso
    assert act_file.read_text(encoding="utf-8") == raw_before
    update_activity_state(ws, "sess-old", "done")
    assert list_active_work(ws, now=naive_now) == []

    # 2. Unlinking a merged Slurm job removes claim_ids from BOTH activity.json and cluster_jobs.json
    # (whitespace-tolerant) so it never resurrects.
    jobs_file = ws / ".lemmata" / "cluster_jobs.json"
    jobs_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "jobs": [
                    {
                        "job_id": "55555",
                        "cluster": "quest",
                        "name": "sweep-merged",
                        "state": "running",
                        "claim_ids": [" C-1 ", "C-2"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    record_activity(
        ws,
        WorkActivity(
            id="slurm:quest:55555",
            kind="compute",
            role="sweep",
            state="running",
            claim_ids=["C-1", "C-2"],
            title="sweep-merged",
            source="slurm",
            job_id="55555",
            cluster="quest",
        ),
    )
    assert unlink_activity_claim(ws, "slurm:quest:55555", "C-1") is True
    active_after_first = list_active_work(ws)
    assert len(active_after_first) == 1
    assert active_after_first[0].claim_ids == ["C-2"]

    # 3. poll_cluster_live re-reads cluster_jobs.json after SSH so concurrent unlinks aren't lost.
    def fake_squeue_with_concurrent_unlink(
        *args: Any, **kwargs: Any
    ) -> subprocess.CompletedProcess[str]:
        unlink_activity_claim(ws, "slurm:quest:55555", "C-2")
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout="55555|sweep-merged|RUNNING|short|0:05:00\n",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_squeue_with_concurrent_unlink)
    polled = WorkbenchService(ws).poll_cluster_live(cluster="quest")
    assert polled["jobs"][0]["job_id"] == "55555"
    assert not polled["jobs"][0].get("claim_ids")
    assert list_active_work(ws) == []

    # 4. SQLite URI handles '#', '?', '%' in workspace path, falls back to lemmata/runs.jsonl when
    # runs.sqlite has 0 rows, and ignores .lemmata/runs/*.json (matching service_base).
    run_store = LemmataRunStore(ws)
    run_store.log_run(
        RunCard(
            run_id="run-uri-01",
            name="special_path_run",
            status=RunStatus.RUNNING,
            scientific_intent="URI check",
            claim_ids=["C-1"],
        )
    )
    assert [a.id for a in list_active_work(ws)] == ["run:run-uri-01"]

    with sqlite3.connect(str(ws / ".lemmata" / "runs.sqlite")) as conn:
        conn.execute("DELETE FROM runs")
    assert [a.id for a in list_active_work(ws)] == ["run:run-uri-01"]

    orphan_dir = ws / ".lemmata" / "runs"
    orphan_dir.mkdir(parents=True, exist_ok=True)
    (orphan_dir / "orphan.json").write_text(
        RunCard(
            run_id="run-orphan-99",
            name="orphan",
            status=RunStatus.RUNNING,
            claim_ids=["C-1"],
        ).model_dump_json(),
        encoding="utf-8",
    )
    assert "run:run-orphan-99" not in {a.id for a in list_active_work(ws)}


@pytest.mark.unit
def test_runtime_verify_ui_open_failure_strict_mentions_quote_cap_and_hooks_watermarks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    for cid, title in (
        ("flux", "Lowercase short word claim"),
        ("FluxMap", "CamelCase four-plus claim"),
        ("C-01", "Hyphenated claim"),
        ("flux_01", "Underscored claim"),
        ("A", "Single letter claim"),
    ):
        eng.upsert_node(ClaimNode(id=cid, kind=ClaimKind.ANALYTIC, title=title), actor="agent")

    rt = _load_runtime_module()
    assert rt._extract_existing_claim_ids(tmp_path, "Compute the flux for A model") == []
    assert rt._extract_existing_claim_ids(tmp_path, "Check fluxmap in lowercase") == []
    assert rt._extract_existing_claim_ids(
        tmp_path, "Inspect [flux], [A], C-01., flux_01, and FluxMap."
    ) == ["flux", "A", "C-01", "flux_01", "FluxMap"]

    # _handle_bridge_verify records WorkActivity BEFORE ui_open and returns opened=False cleanly.
    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(rt.plugin, "session_start", lambda **kwargs: "sess-v-unopened")
    monkeypatch.setattr(rt.plugin, "ui_open", lambda sid: False)
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)

    v_res = rt._handle_bridge_verify("Verify C-01", str(tmp_path), "C-01")
    assert v_res == {
        "session": "sess-v-unopened",
        "claim_id": "C-01",
        "claim_ids": ["C-01"],
        "opened": False,
        "canonical_cwd": str(tmp_path),
    }
    assert any(a.id == "sess-v-unopened" for a in list_active_work(tmp_path))

    # _pending_quoted_claims caps at 64 entries.
    with rt._pending_quotes_lock:
        rt._pending_quoted_claims.clear()
    monkeypatch.setattr(rt.plugin, "ui_composer", lambda text, **kwargs: True)
    for idx in range(70):
        monkeypatch.setattr(
            rt.plugin,
            "session_list",
            lambda cwd=None, sid=f"sess-cap-{idx}": [{"id": sid, "cwd": str(tmp_path)}],
        )
        rt._handle_bridge_quote(f"Quote {idx}", str(tmp_path), claim_ids=["C-01"])
    with rt._pending_quotes_lock:
        assert len(rt._pending_quoted_claims) == 64
        assert "sess-cap-0" not in rt._pending_quoted_claims
        assert "sess-cap-69" in rt._pending_quoted_claims
        rt._pending_quoted_claims.clear()

    # Uninitialized non-Lemmata folders must not get `.lemmata/session_watermarks.json` created.
    plain_ws = tmp_path / "plain-non-lemmata"
    plain_ws.mkdir()
    assert WorkbenchService(plain_ws).check_prompt_hooks(prompt_text="Initial turn", session_id="sess-plain") is None
    assert not (plain_ws / ".lemmata").exists()

    # Initialized workspace: watermark recorded even before change_history.json exists, and >5 edits show overflow.
    fresh_ws = tmp_path / "hooks-long-lived"
    (fresh_ws / "lemmata").mkdir(parents=True)
    (fresh_ws / "lemmata" / "config.yaml").write_text("schema_version: 2\n", encoding="utf-8")
    svc = WorkbenchService(fresh_ws)
    assert svc.check_prompt_hooks(prompt_text="Initial turn", session_id="sess-long") is None
    wm_file = fresh_ws / ".lemmata" / "session_watermarks.json"
    assert wm_file.is_file()
    wm_data = json.loads(wm_file.read_text(encoding="utf-8"))
    assert wm_data["sessions"]["sess-long"]["last_seq"] == 0
    assert "initialized_at" in wm_data["sessions"]["sess-long"]

    eng2 = KnowledgeGraphEngine(fresh_ws)
    for i in range(7):
        eng2.upsert_node(
            ClaimNode(id=f"C-{i}", kind=ClaimKind.NUMERIC, title=f"Researcher claim {i}"),
            actor="researcher",
        )
    # Backdate all 7 edits past the 15-min new-session lookback window.
    hist2_path = fresh_ws / ".lemmata" / "change_history.json"
    raw_h2 = json.loads(hist2_path.read_text(encoding="utf-8"))
    old_ts = (datetime.now(UTC) - timedelta(minutes=30)).isoformat(timespec="seconds")
    for entry in raw_h2["entries"]:
        entry["timestamp"] = old_ts
    hist2_path.write_text(json.dumps(raw_h2, indent=2), encoding="utf-8")

    # Long-lived session still sees all 7 edits with overflow summary, while brand-new session skips them.
    ctx_long = svc.check_prompt_hooks(prompt_text="Next turn later", session_id="sess-long")
    assert ctx_long is not None
    assert "Researcher claim 6" in ctx_long["context"]
    assert "(+2 earlier updates)" in ctx_long["context"]
    assert svc.check_prompt_hooks(prompt_text="Brand new session", session_id="sess-new") is None

    # Bridge state fallback to ACPIRA_PLUGIN_DATA when canonical bridge_state_path() is absent.
    empty_home = tmp_path / "empty-acpira-home"
    fallback_data = tmp_path / "fallback-plugin-data"
    monkeypatch.setenv("ACPIRA_HOME", str(empty_home))
    monkeypatch.setenv("ACPIRA_PLUGIN_DATA", str(fallback_data))
    fb_bridge = AcpiraLocalBridge(
        on_quote=lambda text, cwd, claim_ids=None: {"source": "fallback"},
        on_verify=lambda prompt, cwd, cid: {},
        state_path=fallback_data / "bridge.json",
    )
    fb_bridge.start()
    try:
        res = send_quote_to_acpira("Fallback lookup", cwd=tmp_path)
        assert res["delivered"] is True
        assert res["source"] == "fallback"
    finally:
        fb_bridge.stop()


def _load_acpira_plugin_module() -> Any:
    mod_name = "_lemmata_acpira_plugin_unit_test"
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(mod_name, WORKBENCH_DIR / "acpira_plugin.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.unit
def test_acpira_session_uri_formats_and_filters_sessions() -> None:
    mod = _load_acpira_plugin_module()
    assert (
        mod.acpira_session_uri("  550e8400-e29b-41d4-a716-446655440000  ")
        == "acpira://session/550e8400-e29b-41d4-a716-446655440000"
    )
    assert mod.acpira_session_uri("sess/with spaces?x=1#frag") == (
        "acpira://session/sess%2Fwith%20spaces%3Fx%3D1%23frag"
    )
    assert mod.acpira_session_uri("") is None
    assert mod.acpira_session_uri("   \t\n ") is None
    assert mod.acpira_session_uri("plugin:lemmata:map") is None
    assert mod.acpira_session_uri("  plugin:lemmata:compute ") is None


@pytest.mark.unit
def test_plugin_ui_open_os_uri_launch_and_rpc_fallbacks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mod = _load_acpira_plugin_module()
    launched_cmds: list[list[str]] = []
    rpc_calls: list[tuple[str, dict[str, Any]]] = []
    next_returncode = 0

    def fake_run(cmd: list[str], *_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        launched_cmds.append(list(cmd))
        return subprocess.CompletedProcess(args=cmd, returncode=next_returncode)

    monkeypatch.delenv("LEMMATA_NO_LAUNCH_ACPIRA", raising=False)
    monkeypatch.setattr(mod.sys, "platform", "darwin")
    monkeypatch.setattr(
        mod.shutil, "which", lambda name: "/usr/bin/open" if name == "open" else None
    )
    monkeypatch.setattr(mod.subprocess, "run", fake_run)

    plugin = mod.Plugin("lemmata")

    def fake_request(
        method: str, params: dict[str, Any] | None = None, *, timeout: float = 5.0
    ) -> dict[str, Any]:
        rpc_calls.append((method, dict(params or {})))
        return {"ok": True}

    monkeypatch.setattr(plugin, "request", fake_request)

    # Disconnected: returns False with neither OS launch nor RPC.
    assert plugin.ui_open("sess-uuid-1") is False
    assert launched_cmds == []
    assert rpc_calls == []

    plugin.engine_connected = True

    # Blank session id: returns False with neither OS launch nor RPC.
    assert plugin.ui_open("   ") is False
    assert launched_cmds == []
    assert rpc_calls == []

    # Connected on macOS with `open` succeeding: uses URL handler and skips ui/open RPC.
    assert plugin.ui_open(" sess/abc 123 ") is True
    assert launched_cmds == [["open", "acpira://session/sess%2Fabc%20123"]]
    assert rpc_calls == []

    # OS launch failure (returncode == 1) falls back to ui/open RPC.
    launched_cmds.clear()
    next_returncode = 1
    assert plugin.ui_open("sess-fail-1") is True
    assert launched_cmds == [["open", "acpira://session/sess-fail-1"]]
    assert rpc_calls == [("ui/open", {"session": "sess-fail-1"})]

    # LEMMATA_NO_LAUNCH_ACPIRA=1 skips OS launch and falls back to ui/open RPC.
    launched_cmds.clear()
    rpc_calls.clear()
    next_returncode = 0
    monkeypatch.setenv("LEMMATA_NO_LAUNCH_ACPIRA", "1")
    assert plugin.ui_open("sess-optout-1") is True
    assert launched_cmds == []
    assert rpc_calls == [("ui/open", {"session": "sess-optout-1"})]

    # Hosted plugin:... views skip OS launch even when enabled and fall back to ui/open RPC.
    monkeypatch.delenv("LEMMATA_NO_LAUNCH_ACPIRA", raising=False)
    launched_cmds.clear()
    rpc_calls.clear()
    assert plugin.ui_open("plugin:lemmata:map") is True
    assert launched_cmds == []
    assert rpc_calls == [("ui/open", {"session": "plugin:lemmata:map"})]


@pytest.mark.unit
def test_prompt_hooks_inject_quoted_claim_context_and_dedupe_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            title="Fluxonium parity splitting",
            statement="Parity splitting vanishes at half-flux sweet spot when offset charge is symmetric.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[
                ArtifactRef(
                    file="notes/parity.tex",
                    line_start=42,
                    line_end=58,
                    anchor="Eq. 3",
                ),
                ArtifactRef(run_id="run-007"),
            ],
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-02",
            kind=ClaimKind.NUMERIC,
            title="Purcell decay bound",
            statement="Readout resonator Purcell rate stays below 1/(2 ms) across the sweep.",
            status=EpistemicStatus.STALE,
            artifacts=[ArtifactRef(file="scripts/purcell_sweep.py", line_start=12)],
        ),
        actor="agent",
    )

    rt = _load_runtime_module()
    composer_inserts: list[dict[str, Any]] = []
    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(
        rt.plugin,
        "ui_composer",
        lambda text, **kwargs: composer_inserts.append({"text": text, **kwargs}) or True,
    )
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        rt.plugin,
        "session_list",
        lambda cwd=None: [{"id": "sess-inline-1", "cwd": str(tmp_path)}],
    )
    monkeypatch.setattr(rt.curator_scheduler, "schedule", lambda *args, **kwargs: None)

    quote_res = rt.rpc_acpira_quote(
        {
            "cwd": str(tmp_path),
            "text": "(§1: Coherence & Readout)",
            "claim_ids": ["C-01", "C-02"],
        }
    )
    assert quote_res == {"delivered": True, "via": "acpira", "session": "sess-inline-1"}
    assert len(composer_inserts) == 1
    assert composer_inserts[0]["text"] is None
    assert composer_inserts[0]["session"] == "sess-inline-1"
    assert composer_inserts[0]["replace"] is False
    att_list = composer_inserts[0]["attachments"]
    assert len(att_list) == 1
    assert att_list[0]["kind"] == "text"
    assert att_list[0]["name"] == "§1: Coherence & Readout"
    assert "[C-01]" in att_list[0]["text"]
    assert "[C-02]" in att_list[0]["text"]
    assert att_list[0]["context"]["sourceId"] == "plugin:lemmata:sections"
    hook_out = rt.on_prompt(
        {
            "cwd": str(tmp_path),
            "session": "sess-inline-1",
            "text": "Compare (§1: Coherence & Readout) with the latest Purcell decay run.",
        }
    )
    assert hook_out is not None
    ctx = hook_out["context"]
    assert "Referenced Knowledge Map claims (quoted in this prompt):" in ctx
    assert (
        "[C-01] Fluxonium parity splitting (analytic, accepted) — lemmata/claims/C-01.md" in ctx
    )
    assert "Parity splitting vanishes at half-flux sweet spot" in ctx
    assert "Sources: notes/parity.tex:42-58 (Eq. 3), run:run-007" in ctx
    assert "[C-02] Purcell decay bound (numeric, stale) — lemmata/claims/C-02.md" in ctx
    assert "Source: scripts/purcell_sweep.py:12" in ctx
    assert "Relevant stale or refuted claims in lemmata/claims/:" not in ctx

    pasted_out = rt.on_prompt(
        {
            "cwd": str(tmp_path),
            "session": "sess-inline-2",
            "text": "Does (Fluxonium parity splitting [C-01]) hold at EJ/EC = 4?",
        }
    )
    assert pasted_out is not None
    assert "[C-01] Fluxonium parity splitting" in pasted_out["context"]
    assert "notes/parity.tex:42-58 (Eq. 3)" in pasted_out["context"]

    for idx in range(3, 12):
        eng.upsert_node(
            ClaimNode(
                id=f"C-{idx:02d}",
                kind=ClaimKind.NUMERIC,
                title=f"Extra claim {idx}",
                summary=f"Summary for extra claim {idx}.",
            ),
            actor="agent",
        )
    svc = WorkbenchService(tmp_path)
    capped = svc.check_prompt_hooks(
        prompt_text="Check (§9: Large section)",
        quoted_claim_ids=[f"C-{idx:02d}" for idx in range(1, 12)],
    )
    assert capped is not None
    assert "(+3 more quoted claims in lemmata/claims/)" in capped["context"]
    assert "[C-08]" in capped["context"]
    assert "[C-09]" not in capped["context"]


@pytest.mark.unit
def test_quote_prefers_viewed_or_recent_session_over_pinned_and_handles_nested_workspaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", "none")
    repo = tmp_path / "project_repo"
    sub = repo / "demos" / "benchmark" / "reference"
    sibling = tmp_path / "other_repo"
    sub.mkdir(parents=True)
    sibling.mkdir(parents=True)

    rt = _load_runtime_module()
    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.curator_scheduler, "schedule", lambda *args, **kwargs: None)

    # Acpira's session/list sorts pinned sessions first even when days older than active chats.
    sessions = [
        {
            "id": "sess-pinned-old",
            "cwd": str(repo),
            "pinned": True,
            "updatedAt": "2026-12-24T05:41:31.352Z",
        },
        {
            "id": "sess-recent-bg",
            "cwd": str(repo),
            "pinned": False,
            "updatedAt": "2026-12-28T03:52:54.250Z",
        },
        {
            "id": "sess-viewed",
            "cwd": str(repo),
            "pinned": False,
            "updatedAt": "2026-12-28T03:47:43.667Z",
        },
        {
            "id": "sess-home",
            "cwd": str(Path.home()),
            "pinned": False,
            "updatedAt": "2026-12-28T04:00:00.000Z",
        },
    ]
    monkeypatch.setattr(
        rt.plugin,
        "session_list",
        lambda cwd=None: [
            s for s in sessions if cwd is None or s["cwd"] == cwd
        ],
    )

    # 1. Before any UI switch event, recency beats stale pinned sessions.
    assert rt._find_matching_session_id(str(repo)) == "sess-recent-bg"

    # 2. A UI RPC (`workbench.overview`) records the session currently on screen; it wins over both
    #    pinned and more-recently-updated background sessions.
    _, overview = rt.plugin.dispatch(
        "rpc/workbench.overview",
        {"from": "ui", "params": {"session": "sess-viewed", "cwd": str(repo)}},
    )
    assert isinstance(overview, dict)
    assert rt._find_matching_session_id(str(repo)) == "sess-viewed"

    # 3. Background tool permissions and turn completions in another session must NOT steal focus.
    rt.on_permission({"session": "sess-recent-bg", "cwd": str(repo), "tool": "read_file"})
    rt.on_turn_ended({"type": "turn.ended", "data": {"session": "sess-recent-bg", "cwd": str(repo)}})
    assert rt._find_matching_session_id(str(repo)) == "sess-viewed"

    # 4. A nested subfolder workbench (e.g. benchmark/reference under project_repo) resolves to the
    #    parent repo's currently viewed session instead of dropping quotes with session=None.
    assert rt._find_matching_session_id(str(sub)) == "sess-viewed"

    # 5. Unrelated sibling projects must NOT match `project_repo` or `$HOME`.
    assert rt._find_matching_session_id(str(sibling)) is None

    # 6. Deleting the viewed session forgets it and falls back cleanly to the most recent live one.
    rt.on_session_event({"type": "session.deleted", "data": {"session": "sess-viewed", "cwd": str(repo)}})
    sessions[:] = [s for s in sessions if s["id"] != "sess-viewed"]
    assert rt._find_matching_session_id(str(repo)) == "sess-recent-bg"


@pytest.mark.unit
def test_ui_composer_checks_zero_pages_and_forwards_attachments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mod = _load_acpira_plugin_module()
    p = mod.Plugin("lemmata-test")
    p.engine_connected = True
    sent: list[tuple[str, dict[str, Any]]] = []

    def _fake_request(method: str, params: dict[str, Any] | None = None, *, timeout: float = 5.0) -> Any:
        sent.append((method, dict(params or {})))
        return {"pages": 0} if params and params.get("text") == "no-window" else {"pages": 1}

    monkeypatch.setattr(p, "request", _fake_request)

    assert p.ui_composer("no-window", session="sess-1") is False
    assert p.ui_composer(
        "Compare @claim",
        session="sess-1",
        attachments=[{"kind": "text", "name": "C-01.md", "text": "body"}],
    ) is True
    assert sent[-1] == (
        "ui/composer",
        {
            "text": "Compare @claim",
            "replace": False,
            "session": "sess-1",
            "attachments": [{"kind": "text", "name": "C-01.md", "text": "body"}],
        },
    )


@pytest.mark.unit
def test_mention_sources_search_resolve_and_structured_quotes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", "none")
    ws = tmp_path / "physics_proj"
    ws.mkdir()
    (ws / "figs").mkdir()
    # Minimal valid 1x1 PNG + a PDF figure
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
        b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    (ws / "figs" / "sweep_gap.png").write_bytes(png_bytes)
    (ws / "figs" / "spectrum.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")

    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Dispersive Readout",
            title="Half-flux parity splitting vanishes",
            statement="At external flux half-integer, parity splitting vanishes by symmetry.",
            artifacts=[
                ArtifactRef(file="notes/parity.tex", line_start=12, line_end=28, anchor="Eq. 2"),
                ArtifactRef(file="figs/sweep_gap.png", anchor="Parity gap vs flux"),
            ],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-02",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.DRAFT,
            cluster="Dispersive Readout",
            title="Purcell decay ceiling",
            summary="Numerical upper bound across cavity detuning.",
            artifacts=[ArtifactRef(file="figs/spectrum.pdf", anchor="Spectrum")],
        ),
        actor="agent",
    )

    # Non-Lemmata empty folder yields zero sources so bare `@` keeps listing workspace files directly.
    plain_dir = tmp_path / "plain_repo"
    plain_dir.mkdir()
    assert WorkbenchService(plain_dir).build_mention_sources() == []

    svc = WorkbenchService(ws)
    sources = svc.build_mention_sources()
    by_id = {s["id"]: s for s in sources}
    assert "claims" in by_id
    assert "figures" in by_id
    assert by_id["claims"]["searchMethod"] == "mentions.search"
    assert by_id["claims"]["resolveMethod"] == "mentions.resolve"
    assert "claim" in by_id["claims"]["aliases"]
    assert any(it["id"] == "C-01" for it in by_id["claims"]["items"])
    assert any(it["id"] == "figs/sweep_gap.png" for it in by_id["figures"]["items"])

    # Dynamic search + resolution
    rt = _load_runtime_module()
    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda *args, **kwargs: None)

    search_res = rt.rpc_mentions_search({"cwd": str(ws), "source": "claims", "query": "parity"})
    assert [it["id"] for it in search_res["items"]] == ["C-01"]

    claim_resolved = rt.rpc_mentions_resolve({"cwd": str(ws), "source": "claims", "id": "C-01"})
    cd = claim_resolved["draft"]
    assert cd["kind"] == "text"
    assert cd["name"] == "C-01"
    assert "notes/parity.tex:12-28 (Eq. 2)" in cd["text"]
    assert cd["context"]["sourceId"] == "plugin:lemmata:claims"

    # Raster figure resolves to Draft::Image (cropped inline preview pill); PDF resolves to Draft::File; traversal blocked
    png_resolved = rt.rpc_mentions_resolve(
        {"cwd": str(ws), "source": "figures", "id": "figs/sweep_gap.png"}
    )
    assert png_resolved["draft"]["kind"] == "image"
    assert png_resolved["draft"]["mimeType"] == "image/png"
    assert png_resolved["draft"]["name"] == "sweep_gap.png"

    pdf_resolved = rt.rpc_mentions_resolve(
        {"cwd": str(ws), "source": "figures", "id": "figs/spectrum.pdf"}
    )
    assert pdf_resolved["draft"]["kind"] == "file"
    assert pdf_resolved["draft"]["name"] == "figs/spectrum.pdf"
    assert pdf_resolved["draft"]["uri"].startswith("file://")

    assert rt.rpc_mentions_resolve({"cwd": str(ws), "source": "figures", "id": "../outside.png"}) == {}

    # Structured quotes for claim, figure (image + pdf), and edge
    claim_q = svc.build_quote_drafts("(Half-flux parity splitting vanishes [C-01])", claim_ids=["C-01"])
    assert len(claim_q) == 1 and claim_q[0]["kind"] == "text" and claim_q[0]["name"] == "C-01"

    fig_q = svc.build_quote_drafts('Figure "Gap" (figs/sweep_gap.png) from study "Flux sweep"')
    assert len(fig_q) == 1 and fig_q[0]["kind"] == "image" and fig_q[0]["name"] == "sweep_gap.png"

    edge_q = svc.build_quote_drafts("(C-01 → C-02, supports)")
    assert len(edge_q) == 1 and edge_q[0]["name"] == "C-01 → C-02"
    assert "Half-flux parity splitting vanishes" in edge_q[0]["text"]

    # Automatic plain-text fallback when running against stock pre-PR #24 Acpira (`-32602`: "`text` is needed")
    composer_calls: list[dict[str, Any]] = []

    def _legacy_request(method: str, params: dict[str, Any] | None = None, *, timeout: float = 5.0) -> Any:
        payload = dict(params or {})
        if method == "ui/composer":
            composer_calls.append(payload)
            if "text" not in payload:
                raise RuntimeError("`text` is needed")
            return {"pages": 1}
        return {}

    monkeypatch.setattr(rt.plugin, "request", _legacy_request)
    monkeypatch.setattr(
        rt.plugin, "session_list", lambda cwd=None: [{"id": "sess-legacy", "cwd": str(ws)}]
    )
    res = rt._handle_bridge_quote("(Half-flux parity [C-01])", str(ws), claim_ids=["C-01"])
    assert res == {"session": "sess-legacy"}
    assert len(composer_calls) == 2
    assert "text" not in composer_calls[0] and composer_calls[0]["attachments"][0]["name"] == "C-01"
    assert composer_calls[1]["text"] == "(Half-flux parity [C-01])"

    # Mentions push + dedup + clearing on non-Lemmata workspace
    pushed_mentions: list[list[dict[str, Any]]] = []
    monkeypatch.setattr(
        rt.plugin.mentions,
        "set",
        lambda srcs: pushed_mentions.append(srcs) or True,
    )
    rt._last_mentions_signature = "[]"
    rt._refresh_mentions_for_workspace(ws)
    rt._refresh_mentions_for_workspace(ws)  # deduped
    assert len(pushed_mentions) == 1
    assert {s["id"] for s in pushed_mentions[0]} >= {"claims", "figures"}
    rt._refresh_mentions_for_workspace(plain_dir)
    assert len(pushed_mentions) == 2
    assert pushed_mentions[1] == []
