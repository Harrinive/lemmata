"""Phase 1 tests for ADR 0009 two-layer Lab Notes (`lemmata/notes/*.md`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    NOTES_REL,
    LayoutPaths,
    LemmataConfig,
    is_initialized_workspace,
    load_lemmata_config,
)
from lemmata_gc import ReferenceAwareSweeper
from lemmata_kg import (
    KnowledgeGraphEngine,
    detect_changed_lab_notes,
    discover_lab_notes,
    is_lab_note_path,
    write_lab_note,
)


@pytest.mark.unit
def test_notes_layout_path_locked_and_workspace_detected(tmp_path: Path) -> None:
    cfg = LemmataConfig()
    assert cfg.paths.notes_dir == NOTES_REL == "lemmata/notes"
    assert cfg.curator.reasoning_effort == "medium"
    assert cfg.curator.max_output_tokens == 8192
    assert cfg.curator.trigger_on_milestones is True
    assert cfg.curator.figure_polish_mode == "always"

    with pytest.raises(ValueError, match="Unsupported paths.notes_dir"):
        LayoutPaths(notes_dir="custom/notes")

    assert is_initialized_workspace(tmp_path) is False
    write_lab_note(
        tmp_path,
        slug="floquet-ionization",
        title="Floquet Ionization Sweep",
        body="## Setup\n\nDetailed numerical setup and observations.",
    )
    assert is_initialized_workspace(tmp_path) is True
    assert load_lemmata_config(tmp_path / "lemmata" / "config.yaml").paths.notes_dir == NOTES_REL


@pytest.mark.unit
def test_discover_and_detect_changed_lab_notes(tmp_path: Path) -> None:
    note_a = write_lab_note(
        tmp_path,
        slug="2026-12-31-dispersion",
        title="Dispersive Shift Audit",
        body="## Convergence\n\nCutoff N=40, 60, 80 converged to 1e-6 GHz.\n\n## Caveats\n\nStray crossing near 7.4 GHz.",
    )
    assert note_a == (tmp_path / NOTES_REL / "2026-12-31-dispersion.md").resolve()
    assert is_lab_note_path("lemmata/notes/2026-12-31-dispersion.md") is True
    assert is_lab_note_path("lemmata/notes/.hidden.md") is False
    assert is_lab_note_path("lemmata/claims/C-01.md") is False

    # Hidden files and empty files are skipped
    (tmp_path / NOTES_REL / ".scratch.md").write_text("# Hidden\n", encoding="utf-8")
    (tmp_path / NOTES_REL / "empty.md").write_text("   \n", encoding="utf-8")

    notes = discover_lab_notes(tmp_path)
    assert len(notes) == 1
    assert notes[0].path == "lemmata/notes/2026-12-31-dispersion.md"
    assert notes[0].title == "Dispersive Shift Audit"
    assert "Convergence" in notes[0].headings
    assert "Caveats" in notes[0].headings

    changed1, watermarks1 = detect_changed_lab_notes(tmp_path, {})
    assert [n.path for n in changed1] == ["lemmata/notes/2026-12-31-dispersion.md"]

    # Unchanged watermark -> 0 changed notes
    changed2, _ = detect_changed_lab_notes(tmp_path, watermarks1)
    assert changed2 == []

    # Mutating note triggers SHA-256 change detection
    write_lab_note(
        tmp_path,
        slug="2026-12-31-dispersion",
        title="Dispersive Shift Audit",
        body="## Convergence\n\nUpdated with N=100 check.",
        overwrite=True,
    )
    changed3, watermarks3 = detect_changed_lab_notes(tmp_path, watermarks1)
    assert len(changed3) == 1
    assert watermarks3[changed3[0].path] != watermarks1[changed3[0].path]


@pytest.mark.unit
def test_many_to_many_lab_note_claims_infer_role_and_protect_in_gc(tmp_path: Path) -> None:
    write_lab_note(
        tmp_path,
        slug="readout-sweep",
        title="Readout Drive Sweep",
        body="## Threshold\n\nOnset near 42 photons.\n\n## Scaling\n\nInverse square-root decay.",
    )
    write_lab_note(
        tmp_path,
        slug="analytic-bound",
        title="Analytic Threshold Bound",
        body="## Perturbative Bound\n\nMatches numerical onset within 3%.",
    )

    mcp_srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools = {name: t.fn for name, t in mcp_srv._tool_manager._tools.items()}

    # 1 Lab Note -> 2 atomic claims, plus 1 synthesis claim -> 2 Lab Notes
    res = tools["record_claims"](
        claims=[
            {
                "id": "READ-01",
                "kind": "numeric",
                "title": "Readout onset occurs near 42 photons",
                "statement": "Numerical sweep finds onset near 42 photons.",
                "artifacts": [{"file": "lemmata/notes/readout-sweep.md", "anchor": "Threshold"}],
            },
            {
                "id": "READ-02",
                "kind": "numeric",
                "title": "Post-onset decay follows inverse square-root scaling",
                "statement": "Above threshold, gap closes as an inverse square root.",
                "artifacts": [{"file": "lemmata/notes/readout-sweep.md", "anchor": "Scaling"}],
            },
            {
                "id": "READ-03",
                "kind": "analytic",
                "title": "Perturbative bound explains numerical readout onset",
                "statement": "Analytic threshold agrees with the numerical sweep within 3%.",
                "artifacts": [
                    {"file": "lemmata/notes/readout-sweep.md", "anchor": "Threshold"},
                    {"file": "lemmata/notes/analytic-bound.md", "anchor": "Perturbative Bound"},
                ],
                "edges": [
                    {"target": "READ-01", "kind": "depends_on"},
                    {"target": "READ-02", "kind": "depends_on"},
                ],
            },
        ],
        workspace=str(tmp_path),
    )
    assert res["stripped_artifacts"] == []

    eng = KnowledgeGraphEngine(tmp_path)
    for cid in ("READ-01", "READ-02", "READ-03"):
        node = eng.get_node(cid)
        assert node is not None
        assert all(a.role == "lab_note" for a in node.artifacts)

    # Reference-aware GC protects claim-linked Lab Notes
    sweeper = ReferenceAwareSweeper(tmp_path)
    plan = sweeper.plan_cleanup(["lemmata/notes/readout-sweep.md", "lemmata/notes/analytic-bound.md"])
    assert plan.blocked
    blocked_names = {Path(c.path).name for c in plan.blocked}
    assert blocked_names == {"readout-sweep.md", "analytic-bound.md"}
