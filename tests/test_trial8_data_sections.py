"""Regression coverage for the Knowledge Map section cycle audit."""

from pathlib import Path

import pytest
from lemmata_core import ClaimNode, EdgeKind, KnowledgeEdge
from lemmata_kg import KnowledgeGraphEngine, audit_graph_compact

pytestmark = pytest.mark.unit


def test_compact_audit_warns_about_section_cycle_without_a_claim_cycle(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    for cid, section in (
        ("C-01", "Bare spectrum"),
        ("C-02", "Driven results"),
        ("C-03", "Bare spectrum"),
        ("C-04", "Applications"),
    ):
        eng.upsert_node(ClaimNode(id=cid, title=cid, cluster=section), actor="agent")

    for source, target, kind in (
        ("C-02", "C-01", EdgeKind.DEPENDS_ON),
        ("C-03", "C-01", EdgeKind.DEPENDS_ON),
        ("C-03", "C-02", EdgeKind.CITES),
        ("C-04", "C-03", EdgeKind.DEPENDS_ON),
    ):
        eng.add_edge(KnowledgeEdge(source=source, target=target, kind=kind), actor="agent")

    clean = audit_graph_compact(tmp_path)
    assert clean["section_cycle_labels"] == []
    eng.add_edge(
        KnowledgeEdge(source="C-03", target="C-02", kind=EdgeKind.DERIVED_FROM), actor="agent"
    )
    audit = audit_graph_compact(tmp_path)
    assert audit["has_cycles"] is False
    assert audit["section_cycle_labels"] == ["Bare spectrum", "Driven results"]
    assert (
        "Inter-section causal cycle among: Bare spectrum, Driven results."
        " Revisit claim placement or cross-section causal links."
    ) in audit["warnings"]
