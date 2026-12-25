"""Tests for math- and code-aware prose escape normalization across write and render paths."""

from __future__ import annotations

from pathlib import Path

import pytest
from lemmata_cli.mcp_knowledge import _record_or_propose_claim
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ClaimKind,
    ClaimNode,
    EdgeKind,
    KnowledgeEdge,
    normalize_prose_escapes,
    normalize_regime_values,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_kg.curator import load_curator_state


@pytest.mark.unit
def test_normalize_prose_escapes_unescapes_prose_while_preserving_latex_and_code() -> None:
    raw = (
        r"Leakage stays $< 10^{-5}$ at $7.0\text{ GHz}$).\n\n"
        r"Because levels rise above $25.3\text{ GHz}$ with $n_g \neq 0$, $\nu = 5$, "
        r"$\nabla \cdot \mathbf{E} = 0$, and $\tau \times \theta$, MIST dominates."
    )
    cleaned = normalize_prose_escapes(raw)
    assert r"\n\n" not in cleaned
    assert "\n\nBecause levels rise" in cleaned
    assert r"$n_g \neq 0$" in cleaned
    assert r"$\nu = 5$" in cleaned
    assert r"$\nabla \cdot \mathbf{E} = 0$" in cleaned
    assert r"$\tau \times \theta$" in cleaned
    assert r"\text{ GHz}" in cleaned


@pytest.mark.unit
def test_normalize_prose_escapes_handles_bullet_lists_tabs_and_bare_latex_macros() -> None:
    raw = (
        r"Bands over $n_g \in [0, 0.5]$:\n\n"
        r"- $|1\rangle \leftrightarrow |6\rangle$: $[6.56, 7.12]\text{ GHz}$.\n"
        r"- $|1\rangle \leftrightarrow |7\rangle$: $[7.36, 8.44]\text{ GHz}$.\r\n\r\n"
        r"Bare macros \nu, \nabla, \neq, \text{GHz}, \times stay intact; code `foo\nbar` stays intact; tab\t here."
    )
    cleaned = normalize_prose_escapes(raw)
    assert cleaned.splitlines() == [
        r"Bands over $n_g \in [0, 0.5]$:",
        "",
        r"- $|1\rangle \leftrightarrow |6\rangle$: $[6.56, 7.12]\text{ GHz}$.",
        r"- $|1\rangle \leftrightarrow |7\rangle$: $[7.36, 8.44]\text{ GHz}$.",
        "",
        r"Bare macros \nu, \nabla, \neq, \text{GHz}, \times stay intact; code `foo\nbar` stays intact; tab  here.",
    ]


@pytest.mark.unit
def test_normalize_prose_escapes_single_line_and_regime_values() -> None:
    assert normalize_prose_escapes(r"Line one\n\nLine two", single_line=True) == "Line one Line two"
    regime = normalize_regime_values(
        {"Band": r"$[6.0, 8.2]\text{ GHz}$\nworst-case", "Cutoff": 24}
    )
    assert regime == {"Band": r"$[6.0, 8.2]\text{ GHz}$ worst-case", "Cutoff": 24}


@pytest.mark.unit
def test_engine_refactor_and_workbench_service_normalize_literal_newlines(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    # Seed a legacy claim on disk with literal \n\n (simulating already-written claims)
    legacy_node = ClaimNode(
        id="C-01",
        kind=ClaimKind.NUMERIC,
        title=r"Legacy Title\nLine 2",
        summary=r"Summary line 1.\n\nSummary line 2.",
        statement=r"First paragraph at $7.0\text{ GHz}$.\n\nSecond paragraph with $n_g \neq 0$.",
        priority_rationale=r"Core rationale\ncontinued.",
        regime={"Band": r"$7.0\text{ GHz}$\nwindow"},
    )
    eng.store.write_claim(
        legacy_node,
        [
            KnowledgeEdge(
                source="C-01",
                target="C-01",
                kind=EdgeKind.CITES,
                note=r"Note line 1\nline 2",
            )
        ],
    )
    eng.rebuild_index()

    # WorkbenchService read path cleans legacy claims on the fly for the UI
    svc = WorkbenchService(tmp_path)
    graph = svc.get_knowledge_graph()
    node_payload = next(n for n in graph["nodes"] if n["id"] == "C-01")
    assert node_payload["title"] == "Legacy Title Line 2"
    # Takeaway / summary is now auto-derived from statement (with legacy summary fallback when statement is empty)
    assert r"\n\n" not in node_payload["summary"]
    assert r"First paragraph at $7.0\text{ GHz}$." in node_payload["summary"]
    assert r"$n_g \neq 0$" in node_payload["summary"]
    assert node_payload["priority_rationale"] == "Core rationale continued."
    assert node_payload["statement"] == (
        r"First paragraph at $7.0\text{ GHz}$." "\n\n" r"Second paragraph with $n_g \neq 0$."
    )
    assert node_payload["regime"]["Band"] == r"$7.0\text{ GHz}$ window"
    assert graph["edges"][0]["note"] == "Note line 1 line 2"

    # MCP write path normalizes before persisting to disk
    curator_state, _ = load_curator_state(tmp_path)
    _record_or_propose_claim(
        root=tmp_path,
        eng=eng,
        curator_state=curator_state,
        claim_id="C-02",
        title=r"Fresh Claim\nWith Escape",
        statement=r"Intro at $7.0\text{ GHz}$.\n\n- Item one ($n_g \neq 0$)\n- Item two",
        kind="numeric",
        status="proposed",
        regime={"OperatingWindow": r"$[7.20, 7.30]\text{ GHz}$\ncenter"},
    )
    fresh_md = (tmp_path / "knowledge" / "claims" / "C-02.md").read_text(encoding="utf-8")
    assert r"\n\n" not in fresh_md
    assert "Fresh Claim With Escape" in fresh_md
    assert "Intro at $7.0\\text{ GHz}$.\n\n- Item one ($n_g \\neq 0$)\n- Item two" in fresh_md

    # Refactor write path normalizes before persisting to disk
    prop = eng.propose_refactor(
        title="Append cleaned paragraph",
        rationale="Test normalization on append_statement",
        operations=[
            {
                "op": "update_node",
                "node_id": "C-01",
                "fields": {"append_statement": r"Third paragraph.\n\n- Bullet one\n- Bullet two"},
            }
        ],
    )
    eng.apply_proposal(prop.proposal_id)
    updated_md = (tmp_path / "knowledge" / "claims" / "C-01.md").read_text(encoding="utf-8")
    _, _, updated_body = updated_md.split("---", 2)
    assert r"\n\n" not in updated_body
    assert "Third paragraph.\n\n- Bullet one\n- Bullet two" in updated_body
