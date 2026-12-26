"""Regression tests for claim metadata submitted through the MCP boundary."""

from pathlib import Path

import pytest
from lemmata_cli.mcp_schemas import ClaimInput
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import ClaimKind, ClaimNode
from lemmata_kg import KnowledgeGraphEngine


@pytest.mark.unit
@pytest.mark.parametrize("kind", ["assumption", "analytic", "question"])
def test_omitted_kind_and_summary_survive_evidence_updates(tmp_path: Path, kind: str) -> None:
    server = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    record = server._tool_manager._tools["record_claims"].fn
    claim = {"id": "C-01", "title": "Level ordering", "statement": "Track the two states."}
    summary = "The branches exchange character."
    assert record(claims=[dict(claim, kind=kind, summary=summary)])["created"] == ["C-01"]
    (tmp_path / "sweep.py").write_text("pass\n")
    evidence = ClaimInput.model_validate(dict(claim, artifacts=[{"file": "sweep.py"}]))
    assert record(claims=[evidence])["updated"] == ["C-01"]
    graph = KnowledgeGraphEngine(tmp_path)
    node = graph.get_node("C-01")
    assert node is not None and node.kind.value == kind
    assert node.summary == summary
    assert node.artifacts[0].file == "sweep.py"
    assert record(claims=[dict(claim, kind="numeric", summary="Updated.")])["updated"] == ["C-01"]
    changed = graph.get_node("C-01")
    assert changed is not None and changed.kind == ClaimKind.NUMERIC
    assert changed.summary == "Updated."


@pytest.mark.unit
def test_protected_claim_summary_edit_does_not_propose_kind_change(tmp_path: Path) -> None:
    graph = KnowledgeGraphEngine(tmp_path)
    graph.upsert_node(
        ClaimNode(
            id="Q-01", kind=ClaimKind.QUESTION, title="Why?", statement="Explain.", user_locked=True
        ),
        actor="human",
    )
    server = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    record = server._tool_manager._tools["record_claims"].fn
    result = record(
        claims=[
            {"id": "Q-01", "title": "Why?", "statement": "Explain.", "summary": "Which mechanism?"}
        ]
    )
    entry = result["routed_to_proposals"][0]
    assert entry["proposal_id"]
    assert graph.get_node("Q-01").summary == ""
    proposal = graph.load_proposal(entry["proposal_id"])
    assert proposal is not None
    assert proposal.operations[0]["fields"] == {"summary": "Which mechanism?"}


@pytest.mark.unit
def test_claim_search_returns_flat_matches_from_grouped_feed(tmp_path: Path) -> None:
    server = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools = server._tool_manager._tools
    tools["record_claims"].fn(
        claims=[
            {"id": "C-01", "cluster": "One", "title": "Bare gap", "statement": "Low drive."},
            {"id": "C-02", "cluster": "Two", "title": "Dressed gap", "statement": "High drive."},
        ]
    )
    search = tools["query_knowledge"].fn
    assert {item["id"] for item in search()["items"]} == {"C-01", "C-02"}
    assert [item["id"] for item in search(query="bare")["items"]] == ["C-01"]
    assert search(query="absent")["items"] == []
