"""Fast offline unit tests for the KG organization benchmark and Editorial Board synthesizer."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
)
from lemmata_kg import (
    ClaudeInvocationResult,
    CorpusFamily,
    KnowledgeGraphEngine,
    batch_corpus_families,
    count_plugin_source_dives,
    extract_dossiers_from_text,
    run_cold_referee_polish,
    run_editorial_board_synthesis,
    scan_research_corpus,
)

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from evals.kg_org_benchmark import (  # noqa: E402
    PROJECTS,
    collect_kg_org_metrics,
    evaluate_kg_org_hard_gates,
    export_review_bundle,
    prepare_spoiler_free_workspace,
    render_generated_kg_screenshots,
    run_kg_org_benchmark,
)
from evals.ui_hillclimb import CHROME_BINARY  # noqa: E402

FLUX_SOURCE = PROJECTS["fluxonium_tree"].default_source_dir
ANCILLA_SOURCE = PROJECTS["ancilla_opt"].default_source_dir


def _stream_json_reply(
    text: str,
    tool_uses: list[tuple[str, dict[str, Any]]] | None = None,
) -> str:
    """Build a minimal Claude Code `--output-format stream-json --verbose` JSONL payload."""
    lines: list[str] = []
    content: list[dict[str, Any]] = []
    for idx, (name, inp) in enumerate(tool_uses or []):
        content.append({"type": "tool_use", "id": f"tu-{idx}", "name": name, "input": inp})
    if text:
        content.append({"type": "text", "text": text})
    lines.append(
        json.dumps(
            {"type": "assistant", "timestamp_ms": 1000, "message": {"content": content}},
            ensure_ascii=False,
        )
    )
    if tool_uses:
        results = [
            {
                "type": "tool_result",
                "tool_use_id": f"tu-{idx}",
                "content": json.dumps({"ok": True}),
                "is_error": False,
            }
            for idx in range(len(tool_uses))
        ]
        lines.append(
            json.dumps(
                {"type": "user", "timestamp_ms": 1200, "message": {"content": results}},
                ensure_ascii=False,
            )
        )
    lines.append(json.dumps({"type": "result", "result": text}, ensure_ascii=False))
    return "\n".join(lines) + "\n"


def _make_valid_metrics(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "error_count": 0,
        "plugin_source_dive_count": 0,
        "total_claims": 16,
        "total_edges": 22,
        "priority_counts": {"core": 4, "supporting": 6, "exploratory": 3, "archived": 3},
        "status_counts": {"verified": 2, "proposed": 11, "superseded": 3},
        "core_share": 0.25,
        "priority_inflation": False,
        "missing_core_spine": False,
        "core_spine_connected": True,
        "core_subgraph_connected": True,
        "has_dependency_cycle": False,
        "reversed_supersedes_count": 0,
        "unmarked_refuted_count": 0,
        "question_as_prerequisite_count": 0,
        "caveat_as_supports_count": 0,
        "priority_inversion_count": 0,
        "antiparallel_edge_count": 0,
        "cluster_hygiene_issue_count": 0,
        "stub_or_boilerplate_count": 0,
        "long_core_title_count": 0,
        "epistemic_tension_count": 0,
        "misprioritized_archived_count": 0,
        "archived_stale_count": 0,
        "archived_without_lineage_count": 0,
        "missing_rationale_count": 0,
        "grounding_rate": 1.0,
        "family_coverage_rate": 0.92,
        "rendered_ui_passed": True,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# 1 & 2. Real-Repo Spoiler-Free Isolation Tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.skipif(not FLUX_SOURCE.is_dir(), reason="Optional external corpus A not configured")
def test_prepare_spoiler_free_fluxonium_tree(tmp_path: Path) -> None:
    dest = tmp_path / "flux_isolated"
    prepared = prepare_spoiler_free_workspace("fluxonium_tree", dest)

    assert prepared["project"] == "fluxonium_tree"
    assert prepared["spoiler_hits"] == 0
    assert prepared["spoiler_hit_locations"] == []
    assert prepared["files_copied"] > 50
    assert prepared["redacted_lines"] >= 4

    # Raw directories copied
    for raw_dir in ("Notes", "Exploration", "Obsolete", "Jupyter Notebooks", "Figures"):
        assert (dest / raw_dir).is_dir(), f"Expected raw dir {raw_dir} in isolated workspace"

    # Manuscript and ruling spoilers strictly excluded
    for forbidden in (
        "main.tex",
        "Sections",
        "Appendices",
        "AGENTS.md",
        "RULINGS.md",
        "research-log",
        "flux-jumps.canvas",
        "project-vocabulary.json",
        ".mcp.json",
        ".vscode",
        "CLAUDE.md",
    ):
        assert not (dest / forbidden).exists(), f"Spoiler entry leaked into workspace: {forbidden}"

    # Neutral workbench config initialized cleanly
    assert (dest / "lemmata" / "conventions.yaml").is_file()
    harness_cfg = yaml.safe_load((dest / "lemmata" / "config.yaml").read_text(encoding="utf-8"))
    assert harness_cfg["schema_version"] == 2
    assert harness_cfg["project_name"] == "research-corpus"
    assert (dest / "lemmata" / "claims").is_dir()
    assert list((dest / "lemmata" / "claims").glob("*.md")) == []

    # Known pointer files were redacted cleanly
    dmrg_circuit = dest / "Exploration/Spurious Mode DMRG/src/spurious_dmrg/circuit.py"
    if dmrg_circuit.is_file():
        txt = dmrg_circuit.read_text(encoding="utf-8")
        assert "Sections/parasitic-capacitances.tex" not in txt
        assert "[redacted-pointer]" in txt

    # Every copied Python file remains syntactically valid
    py_files = list(dest.rglob("*.py"))
    assert len(py_files) > 0
    for py_path in py_files:
        ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))


@pytest.mark.unit
@pytest.mark.skipif(not ANCILLA_SOURCE.is_dir(), reason="Optional external corpus B not configured")
def test_prepare_spoiler_free_ancilla_opt(tmp_path: Path) -> None:
    dest = tmp_path / "ancilla_isolated"
    prepared = prepare_spoiler_free_workspace("ancilla_opt", dest)

    assert prepared["project"] == "ancilla_opt"
    assert prepared["spoiler_hits"] == 0
    assert prepared["spoiler_hit_locations"] == []
    assert prepared["files_copied"] > 20
    assert prepared["redacted_lines"] >= 1

    # Raw corpus kept
    assert (dest / "Content" / "Content.tex").is_file()
    assert (dest / "Archive" / "old-notes").is_dir()
    assert (dest / "Code-and-Data").is_dir()
    assert (dest / "figs").is_dir()

    # Manuscript, authoring record, review notes, and OneNote PDFs excluded
    for forbidden in (
        "Manuscript",
        "Archive/old-manuscript",
        "Archive/manuscript-plan.md",
        "Archive/FILE_MAP.md",
        "AGENTS.md",
        "RULINGS.md",
        "PROGRESS.md",
        "WRITING_GUIDE.md",
        "Review Notes",
        "Slides",
        "project-vocabulary.json",
        "Content/Supplementary materials/internal-authoring-record.tex",
    ):
        assert not (dest / forbidden).exists(), f"Spoiler entry leaked: {forbidden}"

    assert not list(dest.glob("Scope-change-*"))
    assert not list(dest.glob("Manuscript-comments-*"))
    assert not list((dest / "Archive").glob("agents-*"))
    onenote_pdfs = [
        p for p in dest.rglob("*.pdf") if p.name.startswith("[Onenote]")
    ]
    assert onenote_pdfs == []

    # Draft introduction meta-comment block stripped from Content/Content.tex
    content_tex = (dest / "Content" / "Content.tex").read_text(encoding="utf-8")
    assert "Remark: status of this section" not in content_tex
    assert "Archive/old-manuscript" not in content_tex

    # Every copied Python file remains syntactically valid
    for py_path in dest.rglob("*.py"):
        ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))


@pytest.mark.unit
def test_prepare_spoiler_free_synthetic_redaction_and_filtering(tmp_path: Path) -> None:
    """Offline synthetic test ensuring redaction rules stay valid even without local source repos."""
    fake_src = tmp_path / "src_repo"
    (fake_src / "Notes").mkdir(parents=True)
    (fake_src / "Exploration").mkdir(parents=True)
    (fake_src / "Sections").mkdir(parents=True)
    (fake_src / "Sections" / "intro.tex").write_text("SECRET PAPER INTRO\n", encoding="utf-8")
    (fake_src / "RULINGS.md").write_text("SECRET RULING\n", encoding="utf-8")
    (fake_src / "Notes" / "theory.tex").write_text(
        "\\section{Model}\nSee Sections/framework.tex for details.\nKept physics line.\n",
        encoding="utf-8",
    )
    (fake_src / "Notes" / "audit.md").write_text(
        "# Audit\nChecked against RULINGS.md.\nNumeric gap is 1.2 GHz.\n",
        encoding="utf-8",
    )
    (fake_src / "Exploration" / "solver.py").write_text(
        '"""Solver.\nUses Sections/parasitic-capacitances.tex."""\n'
        "def gap(x: float) -> float:\n"
        "    # Compare to Appendices/finite-chain-gap.tex\n"
        "    return x * 2.0\n",
        encoding="utf-8",
    )
    (fake_src / "Notes" / "hashes.json").write_text(
        json.dumps({"Notes/theory.tex": "abc", "Sections/claims.tex": "leak", "main.tex": "leak"}),
        encoding="utf-8",
    )
    # Oversized binary (> 10 MB) skipped while small PDF kept
    (fake_src / "Exploration" / "huge.npz").write_bytes(b"\x00" * (10 * 1024 * 1024 + 64))
    (fake_src / "Notes" / "small_plot.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")

    dest = tmp_path / "isolated"
    prepared = prepare_spoiler_free_workspace("fluxonium_tree", dest, source_root=fake_src)

    assert prepared["spoiler_hits"] == 0
    assert prepared["files_skipped"] >= 1
    assert not (dest / "Sections").exists()
    assert not (dest / "RULINGS.md").exists()
    assert not (dest / "Exploration" / "huge.npz").exists()
    assert (dest / "Notes" / "small_plot.pdf").is_file()

    # Check syntax-preserving redactions
    tex_txt = (dest / "Notes" / "theory.tex").read_text(encoding="utf-8")
    assert "% [redacted-pointer]" in tex_txt
    assert "Kept physics line." in tex_txt

    md_txt = (dest / "Notes" / "audit.md").read_text(encoding="utf-8")
    assert "RULINGS.md" not in md_txt
    assert "Numeric gap is 1.2 GHz." in md_txt

    py_txt = (dest / "Exploration" / "solver.py").read_text(encoding="utf-8")
    assert "Sections/" not in py_txt
    assert "Appendices/" not in py_txt
    ast.parse(py_txt)

    hashes_obj = json.loads((dest / "Notes" / "hashes.json").read_text(encoding="utf-8"))
    assert hashes_obj == {"Notes/theory.tex": "abc"}


# ---------------------------------------------------------------------------
# 3. Plugin Source-Dive Detector
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_count_plugin_source_dives_flags_internals_and_allows_workspace() -> None:
    tool_calls: list[dict[str, Any]] = [
        {"name": "Read", "input": {"file_path": "Notes/impedance-method.tex"}},
        {"name": "Grep", "input": {"pattern": "flux jump", "path": "Exploration/"}},
        {
            "name": "mcp__lemmata__record_claims_batch",
            "input": {"claims": [{"title": "Gap scaling", "statement": "$\\Delta \\sim 1/N$"}]},
        },
        {"name": "Read", "input": {"file_path": "/tmp/user/.acpira/plugins/lemmata/run_mcp.py"}},
        {"name": "Read", "input": {"file_path": "~/.acpira/plugins/lemmata/manifest.json"}},
        {"name": "Bash", "input": {"command": "cat .lemmata/workspace_bin.json"}},
        {"name": "Read", "input": {"file_path": "packages/lemmata-cli/src/lemmata_cli/workbench_mcp.py"}},
        {"name": "Grep", "input": {"path": "packages/lemmata-cli/src/lemmata_cli/workbench_service.py"}},
        {"name": "Read", "input": {"file_path": "src/lemmata_kg/organizer.py"}},
        {"name": "Read", "input": {"file_path": "src/lemmata_core/models.py"}},
        {"name": "Bash", "input": {"command": "ls '/tmp/lemmata/packages'"}},
    ]

    assert count_plugin_source_dives(tool_calls[:3]) == 0
    assert count_plugin_source_dives(tool_calls) == 8


# ---------------------------------------------------------------------------
# 4. Deterministic Hard Gates
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_evaluate_kg_org_hard_gates_passes_well_formed_graph() -> None:
    passed, failures = evaluate_kg_org_hard_gates(_make_valid_metrics(), require_ui=True)
    assert passed is True
    assert failures == []


@pytest.mark.unit
@pytest.mark.parametrize(
    ("overrides", "expected_fragment"),
    [
        ({"priority_inflation": True, "core_share": 0.55}, "priority_inflation"),
        (
            {"priority_counts": {"core": 2, "supporting": 10}, "core_share": 0.16},
            "priority_inflation",
        ),
        ({"grounding_rate": 0.80}, "grounding_rate"),
        ({"has_dependency_cycle": True}, "has_dependency_cycle"),
        ({"plugin_source_dive_count": 1}, "plugin_source_dive_count"),
        ({"error_count": 2}, "error_count"),
        ({"core_spine_connected": False}, "core_spine_connected"),
        ({"core_subgraph_connected": False}, "core_subgraph_connected"),
        ({"reversed_supersedes_count": 1}, "reversed_supersedes_count"),
        ({"unmarked_refuted_count": 2}, "unmarked_refuted_count"),
        ({"question_as_prerequisite_count": 1}, "question_as_prerequisite_count"),
        ({"caveat_as_supports_count": 1}, "caveat_as_supports_count"),
        ({"antiparallel_edge_count": 1}, "antiparallel_edge_count"),
        ({"misprioritized_archived_count": 1}, "misprioritized_archived_count"),
        ({"archived_stale_count": 1}, "archived_stale_count"),
        ({"missing_rationale_count": 2}, "missing_rationale_count"),
        ({"family_coverage_rate": 0.60}, "family_coverage_rate"),
        ({"rendered_ui_passed": False}, "rendered_ui_passed"),
    ],
)
def test_evaluate_kg_org_hard_gates_detects_each_violation(
    overrides: dict[str, Any],
    expected_fragment: str,
) -> None:
    passed, failures = evaluate_kg_org_hard_gates(_make_valid_metrics(**overrides))
    assert passed is False
    assert any(expected_fragment in f for f in failures), f"Expected {expected_fragment!r} in {failures}"


# ---------------------------------------------------------------------------
# 5. Synthesizer Batching, Dossier Extraction & End-to-End Mocked Pipeline
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_batch_corpus_families_respects_size_and_lineage() -> None:
    families = [
        CorpusFamily(family_id=f"notes/a{i}", label=f"A{i}", lineage_hint="active_note", directory="Notes")
        for i in range(6)
    ] + [
        CorpusFamily(family_id=f"exp/e{i}", label=f"E{i}", lineage_hint="exploration_study", directory="Exploration")
        for i in range(3)
    ] + [
        CorpusFamily(family_id="obs/o0", label="O0", lineage_hint="obsolete_draft", directory="Obsolete")
    ]

    batches = batch_corpus_families(families, max_families_per_batch=4)
    assert all(1 <= len(b) <= 4 for b in batches)
    # Every family appears exactly once
    flattened = [f.family_id for b in batches for f in b]
    assert sorted(flattened) == sorted(f.family_id for f in families)
    # Each batch stays lineage-pure
    for batch in batches:
        assert len({f.lineage_hint for f in batch}) == 1


@pytest.mark.unit
def test_extract_dossiers_fenced_raw_and_malformed_fallback() -> None:
    f1 = CorpusFamily(
        family_id="notes/flux-jump",
        label="Flux Jump",
        lineage_hint="active_note",
        canonical_files=["Notes/flux-jump.tex"],
        excerpt="Theorem: flux jump occurs iff circuit has a linear inductive loop.",
    )
    f2 = CorpusFamily(
        family_id="exploration/side-app",
        label="Side App",
        lineage_hint="exploration_study",
        canonical_files=["Exploration/side-app.tex"],
        excerpt="Exploratory tree algorithm with unresolved error budget.",
        has_audit_or_validation=True,
    )

    # Case 1: Fenced JSON array
    fenced_reply = (
        "Completed inspection of both families.\n"
        "```json\n"
        + json.dumps(
            [
                {
                    "family_id": "notes/flux-jump",
                    "summary": "Derives the exact condition for flux jumps in inductive networks.",
                    "central_results": [{"result": "No-go without LIL", "file": "Notes/flux-jump.tex"}],
                    "verification_status": "verified",
                    "candidate_claims": [
                        {
                            "id_hint": "C-FLUX-JUMP",
                            "title": "LIL condition for flux jumps",
                            "kind": "analytic",
                            "statement": "Flux jumps require a linear inductive loop.",
                            "status": "proposed",
                            "artifacts": ["Notes/flux-jump.tex"],
                            "edges_hint": [],
                        }
                    ],
                    "reasons_this_branch_may_be_dead_or_tangential": [
                        "Foundational branch; only superseded drafts in v1-v3 are retired."
                    ],
                    "cross_family_dependencies": ["notes/connectivity"],
                },
                {
                    "family_id": "exploration/side-app",
                    "summary": "Speculative application to tree memory.",
                    "central_results": [],
                    "verification_status": "audit_caveats",
                    "candidate_claims": [],
                    "reasons_this_branch_may_be_dead_or_tangential": [
                        "Downstream application outside the main circuit theorem."
                    ],
                    "cross_family_dependencies": ["notes/flux-jump"],
                },
            ]
        )
        + "\n```\n"
    )
    dossiers, errs = extract_dossiers_from_text(fenced_reply, [f1, f2])
    assert errs == []
    assert [d.family_id for d in dossiers] == ["notes/flux-jump", "exploration/side-app"]
    assert all(not d.from_fallback for d in dossiers)
    assert dossiers[1].verification_status == "audit_caveats"

    # Case 2: Raw JSON surrounded by prose (no code fences)
    raw_reply = (
        "Here is the dossier JSON: "
        + json.dumps(
            {
                "family_id": "notes/flux-jump",
                "summary": "Raw JSON summary",
                "verification_status": "partial",
                "reasons_this_branch_may_be_dead_or_tangential": ["Needs finite-C check."],
            }
        )
        + " End of report."
    )
    raw_dossiers, raw_errs = extract_dossiers_from_text(raw_reply, [f1])
    assert raw_errs == []
    assert len(raw_dossiers) == 1
    assert raw_dossiers[0].summary == "Raw JSON summary"
    assert raw_dossiers[0].from_fallback is False

    # Case 3: Malformed / non-JSON fallback logs error and falls back cleanly to CorpusInventory
    bad_dossiers, bad_errs = extract_dossiers_from_text("Sorry, {broken json [not valid", [f1, f2])
    assert len(bad_errs) >= 1
    assert len(bad_dossiers) == 2
    assert all(d.from_fallback for d in bad_dossiers)
    assert "flux jump" in bad_dossiers[0].summary.lower()
    assert bad_dossiers[1].verification_status == "audit_caveats"


@pytest.mark.unit
def test_editorial_board_synthesis_pipeline_mocked_runner_and_bundle_export(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / "Notes").mkdir(parents=True)
    (ws / "Exploration").mkdir(parents=True)
    (ws / "Obsolete").mkdir(parents=True)
    (ws / "lemmata" / "claims").mkdir(parents=True)

    (ws / "Notes" / "core_theorem.tex").write_text(
        "\\title{Galvanic Tree Theorem}\n\\begin{theorem}Tree LIN avoids LIL flux jumps.\\end{theorem}\n",
        encoding="utf-8",
    )
    (ws / "Notes" / "impedance_audit.md").write_text(
        "# Numerical Audit\nVerdict: parasitic capacitance reduces chain gap.\n",
        encoding="utf-8",
    )
    (ws / "Exploration" / "tree_app.md").write_text(
        "# Tree Application\nExploratory fan-out protocol.\n",
        encoding="utf-8",
    )
    (ws / "Obsolete" / "old_draft_v1.md").write_text(
        "# Old Draft\nSuperseded planar loop coupling.\n",
        encoding="utf-8",
    )

    recorded_calls: list[list[str]] = []

    def fake_runner(
        argv: list[str],
        cwd: Path,
        _env: dict[str, str],
        _timeout_s: int,
    ) -> ClaudeInvocationResult:
        recorded_calls.append(argv)
        prompt = argv[2]

        # Stage 2 map worker (read-only)
        if "Workstream Map Analyst" in prompt:
            assert "--tools" in argv and "Read,Glob,Grep" in argv
            assert "--mcp-config" not in argv
            # Extract assigned family_ids from the embedded JSON payload
            inv_now = scan_research_corpus(cwd, max_families=50)
            assigned = [f for f in inv_now.families if f.family_id in prompt]
            if any("obsolete" in f.lineage_hint for f in assigned):
                # Deliberately return malformed JSON on one batch to verify fallback + error_count
                return ClaudeInvocationResult(0, _stream_json_reply("NOT VALID JSON"), "", 0.05)
            dossiers_payload = [
                {
                    "family_id": fam.family_id,
                    "summary": f"Summary of {fam.label}",
                    "central_results": [],
                    "verification_status": "partial",
                    "candidate_claims": [],
                    "reasons_this_branch_may_be_dead_or_tangential": ["Checked critically."],
                    "cross_family_dependencies": [],
                }
                for fam in assigned
            ]
            reply = f"```json\n{json.dumps(dossiers_payload)}\n```"
            return ClaudeInvocationResult(
                0,
                _stream_json_reply(reply, tool_uses=[("Read", {"file_path": "Notes/core_theorem.tex"})]),
                "",
                0.05,
            )

        # Stage 3 Chief Editor: write claims directly into KnowledgeGraphEngine
        if "Chief Editor" in prompt:
            assert "--mcp-config" in argv
            assert "--append-system-prompt" in argv
            eng = KnowledgeGraphEngine(cwd)
            claims = [
                ClaimNode(
                    id="C-CORE-01",
                    kind=ClaimKind.NUMERIC,
                    title="Tree LIN eliminates LIL flux jumps",
                    statement="A tree-structured linear inductive network prevents fluxoid jumps.",
                    status=EpistemicStatus.PROPOSED,
                    priority=ClaimPriority.CORE,
                    priority_rationale="Central structural theorem answering the main question.",
                    spine_order=1,
                    cluster="Inductive Spine",
                    artifacts=[ArtifactRef(file="Notes/core_theorem.tex", role="canonical")],
                ),
                ClaimNode(
                    id="C-CORE-02",
                    kind=ClaimKind.NUMERIC,
                    title="Parasitic capacitance softens floating chain gap",
                    statement="Parasitic capacitance yields collective softening of the chain gap.",
                    status=EpistemicStatus.PROPOSED,
                    priority=ClaimPriority.CORE,
                    priority_rationale="Primary physical constraint on scaling the tree.",
                    spine_order=2,
                    cluster="Inductive Spine",
                    artifacts=[ArtifactRef(file="Notes/impedance_audit.md", role="audit_log")],
                ),
                ClaimNode(
                    id="C-CORE-03",
                    kind=ClaimKind.NUMERIC,
                    title="Grounded boundary restores spectral gap",
                    statement="Grounding rails restores a uniform spectral gap across chain length.",
                    status=EpistemicStatus.PROPOSED,
                    priority=ClaimPriority.CORE,
                    priority_rationale="Resolves the softening obstruction along the spine.",
                    spine_order=3,
                    cluster="Inductive Spine",
                    artifacts=[ArtifactRef(file="Notes/core_theorem.tex", role="canonical")],
                ),
                ClaimNode(
                    id="C-SUPP-01",
                    kind=ClaimKind.NUMERIC,
                    title="Impedance audit benchmark",
                    statement="Audit checks confirm softening scaling.",
                    status=EpistemicStatus.PROPOSED,
                    priority=ClaimPriority.SUPPORTING,
                    cluster="Audits",
                    artifacts=[ArtifactRef(file="Notes/impedance_audit.md", role="audit_log")],
                ),
                ClaimNode(
                    id="C-SUPP-02",
                    kind=ClaimKind.ANALYTIC,
                    title="Inductive Hamiltonian reduction",
                    statement="Canonical transformation isolates qubit modes.",
                    status=EpistemicStatus.PROPOSED,
                    priority=ClaimPriority.SUPPORTING,
                    cluster="Methods",
                    artifacts=[ArtifactRef(file="Notes/core_theorem.tex", role="canonical")],
                ),
                ClaimNode(
                    id="C-SUPP-03",
                    kind=ClaimKind.ANALYTIC,
                    title="Mode normalization lemma",
                    statement="Normalized rail coordinates yield curvature ceiling.",
                    status=EpistemicStatus.PROPOSED,
                    priority=ClaimPriority.SUPPORTING,
                    cluster="Methods",
                    artifacts=[ArtifactRef(file="Notes/core_theorem.tex", role="canonical")],
                ),
                ClaimNode(
                    id="C-EXP-01",
                    kind=ClaimKind.NUMERIC,
                    title="Exploratory tree fan-out protocol",
                    statement="Tentative fan-out application on tree connectivity.",
                    status=EpistemicStatus.PROPOSED,
                    priority=ClaimPriority.SUPPORTING,
                    cluster="Applications",
                    artifacts=[ArtifactRef(file="Exploration/tree_app.md", role="canonical")],
                ),
                ClaimNode(
                    id="C-EXP-02",
                    kind=ClaimKind.NUMERIC,
                    title="Candidate GHZ routing extension",
                    statement="Open application extension under evaluation.",
                    status=EpistemicStatus.PROPOSED,
                    priority=ClaimPriority.SUPPORTING,
                    cluster="Applications",
                    artifacts=[ArtifactRef(file="Exploration/tree_app.md", role="canonical")],
                ),
                ClaimNode(
                    id="C-ARCH-01",
                    kind=ClaimKind.ANALYTIC,
                    title="Superseded planar loop coupling",
                    statement="Earlier planar loop architecture introduced unwanted LIL flux jumps.",
                    status=EpistemicStatus.SUPERSEDED,
                    priority=ClaimPriority.ARCHIVED,
                    priority_rationale="Superseded by tree-structured LIN in C-CORE-01.",
                    cluster="Retired Approaches",
                    artifacts=[ArtifactRef(file="Obsolete/old_draft_v1.md", role="dropped_note")],
                ),
            ]
            for node in claims:
                eng.upsert_node(node, actor="test-editor")
            for edge in (
                KnowledgeEdge(source="C-CORE-02", target="C-CORE-01", kind=EdgeKind.DEPENDS_ON),
                KnowledgeEdge(source="C-CORE-03", target="C-CORE-02", kind=EdgeKind.DEPENDS_ON),
                KnowledgeEdge(source="C-SUPP-01", target="C-CORE-02", kind=EdgeKind.SUPPORTS),
                KnowledgeEdge(source="C-SUPP-02", target="C-CORE-01", kind=EdgeKind.SUPPORTS),
                KnowledgeEdge(source="C-SUPP-03", target="C-CORE-03", kind=EdgeKind.SUPPORTS),
                KnowledgeEdge(source="C-EXP-01", target="C-CORE-01", kind=EdgeKind.DEPENDS_ON),
                KnowledgeEdge(source="C-EXP-02", target="C-EXP-01", kind=EdgeKind.DEPENDS_ON),
                KnowledgeEdge(source="C-CORE-01", target="C-ARCH-01", kind=EdgeKind.SUPERSEDES),
            ):
                eng.add_edge(edge, actor="test-editor")
            (cwd / "lemmata" / "BACKTRACKS.md").write_text(
                "## BT-01: Planar inductive loop coupling\nRuled out by LIL flux jumps.\n",
                encoding="utf-8",
            )
            return ClaudeInvocationResult(
                0,
                _stream_json_reply(
                    "Synthesized graph.",
                    tool_uses=[("mcp__lemmata__record_claims_batch", {"claims": []})],
                ),
                "",
                0.08,
            )

        # Stage 4 Pruner
        assert "Devil's Advocate Pruner" in prompt
        assert "--mcp-config" in argv
        return ClaudeInvocationResult(
            0,
            _stream_json_reply(
                "Audit clean.",
                tool_uses=[("mcp__lemmata__audit_knowledge_structure", {})],
            ),
            "",
            0.06,
        )

    tx_dir = tmp_path / "transcripts"
    synth = run_editorial_board_synthesis(
        ws,
        max_workers=2,
        max_families_per_batch=2,
        transcript_dir=tx_dir,
        runner=fake_runner,
        system_context="Mock upgraded organizer context",
    )

    assert synth.batch_count >= 2
    assert synth.dossier_count >= 3
    assert synth.fallback_dossier_count == 1
    assert synth.error_count >= 1  # Captures the malformed Stage-2 JSON parse error
    assert synth.plugin_source_dive_count == 0
    assert synth.lens_path is not None and Path(synth.lens_path).is_file()
    assert "stage3_chief_editor" in synth.transcript_paths
    assert "stage4_pruner" in synth.transcript_paths

    # Verify auto-written main-paper.yaml lens content
    lens_data = yaml.safe_load(Path(synth.lens_path).read_text(encoding="utf-8"))
    assert lens_data["id"] == "main-paper"
    assert lens_data["spine"] == ["C-CORE-01", "C-CORE-02", "C-CORE-03"]

    # Export review bundle and verify metrics + anonymized Markdown
    inventory = scan_research_corpus(ws, max_families=100)
    metrics = collect_kg_org_metrics(
        ws,
        project="fluxonium_tree",
        mode="contender_y",
        wall_seconds=synth.total_wall_seconds,
        tool_calls_count=synth.tool_calls_count,
        error_count=0,
        plugin_source_dive_count=0,
        ui_check={"passed": True, "screenshots": [str(tmp_path / "out/screenshots/workbench_knowledge_macro_dark.png")]},
        require_ui=True,
    )
    assert metrics["hard_gates_passed"] is True
    assert metrics["total_claims"] == 9
    assert metrics["core_spine_connected"] is True
    assert metrics["grounding_rate"] == 1.0

    out_dir = tmp_path / "out"
    metrics_path, bundle_path = export_review_bundle(ws, metrics, inventory, out_dir)
    assert metrics_path.is_file()
    assert bundle_path.is_file()
    bundle_text = bundle_path.read_text(encoding="utf-8")
    assert "C-CORE-01" in bundle_text
    assert "BT-01: Planar inductive loop coupling" in bundle_text
    assert "screenshots/workbench_knowledge_macro_dark.png" in bundle_text
    assert str(tmp_path) not in bundle_text  # Host path stripped from review bundle


# ---------------------------------------------------------------------------
# 6. Cold Referee Polish Pass, Two-Stage contender_x & Side Inspector UI Check
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_run_cold_referee_polish_fixes_audit_issues_and_refreshes_lens(tmp_path: Path) -> None:
    """Cold Referee dossier surfaces all new audit issues, figures, and audits; polish refreshes lens."""
    ws = tmp_path / "ws"
    (ws / "Notes").mkdir(parents=True)
    (ws / "Figures").mkdir(parents=True)
    (ws / "lemmata" / "claims").mkdir(parents=True)

    substantive = "Complete physical derivation with explicit bounds and symbol definitions.\n" * 8
    (ws / "Notes" / "theory.tex").write_text(substantive, encoding="utf-8")
    (ws / "Notes" / "numerical_audit.md").write_text(
        "# Numerical Audit\nVerdict: finite-size correction verified.\n" * 6,
        encoding="utf-8",
    )
    (ws / "Notes" / "empty_outline.tex").write_text("% stub\n", encoding="utf-8")
    (ws / "Figures" / "scaling_curve.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 240)

    # Seed an imperfect Stage-1 graph with reversed supersedes, unmarked refutes, disconnected core-only subgraph, and a stub
    eng = KnowledgeGraphEngine(ws)
    seed_nodes = [
        ClaimNode(
            id="C1",
            kind=ClaimKind.NUMERIC,
            title="Core theorem 1",
            statement="Main scaling law.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            priority_rationale="First spine pillar.",
            spine_order=1,
            cluster="Core Theory",
            regime={"coupling": "weak"},
            artifacts=[ArtifactRef(file="Notes/theory.tex", role="canonical")],
        ),
        ClaimNode(
            id="C2",
            kind=ClaimKind.NUMERIC,
            title="Core theorem 2",
            statement="Second scaling law.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            priority_rationale="Second spine pillar.",
            spine_order=2,
            cluster="Core Theory",
            artifacts=[ArtifactRef(file="Notes/theory.tex", role="canonical")],
        ),
        ClaimNode(
            id="C3",
            kind=ClaimKind.NUMERIC,
            title="Core theorem 3",
            statement="Third scaling law.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            priority_rationale="Third spine pillar.",
            spine_order=3,
            cluster="Core Theory",
            artifacts=[ArtifactRef(file="Notes/theory.tex", role="canonical")],
        ),
        ClaimNode(
            id="S1",
            kind=ClaimKind.ANALYTIC,
            title="Bridge derivation",
            statement="Connects C1 and C2.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Methods",
            artifacts=[ArtifactRef(file="Notes/numerical_audit.md", role="audit_log")],
        ),
        ClaimNode(
            id="NEG1",
            kind=ClaimKind.ANALYTIC,
            title="Counterexample to naive ansatz",
            statement="Rules out naive ansatz.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Counterexamples",
            artifacts=[ArtifactRef(file="Notes/theory.tex", role="canonical")],
        ),
        ClaimNode(
            id="OLD_REF",
            kind=ClaimKind.NUMERIC,
            title="Naive ansatz",
            statement="Supposed bound.",
            status=EpistemicStatus.PROPOSED,  # unmarked refuted!
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Disproved by NEG1.",
            cluster="Counterexamples",
            artifacts=[ArtifactRef(file="Notes/theory.tex", role="dropped_note")],
        ),
        ClaimNode(
            id="OLD_REV",
            kind=ClaimKind.NUMERIC,
            title="Retired draft",
            statement="Old framing.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Superseded by C1.",
            cluster="Counterexamples",
            artifacts=[ArtifactRef(file="Notes/theory.tex", role="draft_history")],
        ),
        ClaimNode(
            id="STUB1",
            kind=ClaimKind.NUMERIC,
            title="Empty stub",
            statement="Placeholder outline.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Stub file.",
            cluster="Counterexamples",
            artifacts=[ArtifactRef(file="Notes/empty_outline.tex", role="draft_history")],
        ),
    ]
    for n in seed_nodes:
        eng.upsert_node(n)
    for edge in (
        KnowledgeEdge(source="C1", target="S1", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="C2", target="S1", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="C3", target="C2", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="NEG1", target="OLD_REF", kind=EdgeKind.REFUTES),
        KnowledgeEdge(source="OLD_REV", target="C1", kind=EdgeKind.SUPERSEDES),  # reversed!
        KnowledgeEdge(source="C1", target="STUB1", kind=EdgeKind.SUPERSEDES),
    ):
        eng.add_edge(edge)

    # Write a stale pre-referee lens to verify ensure_main_paper_lens refreshes it when spine changes
    (ws / "lemmata" / "lenses").mkdir(parents=True, exist_ok=True)
    (ws / "lemmata" / "lenses" / "main-paper.yaml").write_text(
        "id: main-paper\ntitle: Stale Lens\nspine:\n- C1\n",
        encoding="utf-8",
    )

    seen_prompts: list[str] = []

    def fake_referee(
        argv: list[str],
        cwd: Path,
        _env: dict[str, str],
        _timeout_s: int,
    ) -> ClaudeInvocationResult:
        prompt = argv[2]
        seen_prompts.append(prompt)
        assert "Cold Referee" in prompt
        assert "reversed_supersedes_edges" in prompt
        assert "unmarked_refuted_ids" in prompt
        assert "stub_or_boilerplate_ids" in prompt
        assert "archived_stale_ids" in prompt
        assert "archived_without_lineage_ids" in prompt
        assert "antiparallel_edge_pairs" in prompt
        assert "long_core_title_ids" in prompt
        assert "Figures/scaling_curve.png" in prompt
        assert "Notes/numerical_audit.md" in prompt

        # Apply the polish fixes cleanly to the workspace claims
        local_eng = KnowledgeGraphEngine(cwd)
        local_eng.rebuild_index()
        # 1. Remove reversed supersedes on OLD_REV and add valid C1 -> OLD_REV
        old_rev = local_eng.get_node("OLD_REV")
        assert old_rev is not None
        local_eng.upsert_node(old_rev, edges=[])
        local_eng.add_edge(KnowledgeEdge(source="C1", target="OLD_REV", kind=EdgeKind.SUPERSEDES))
        # 2. Mark OLD_REF status=refuted
        old_ref = local_eng.get_node("OLD_REF")
        assert old_ref is not None
        local_eng.upsert_node(old_ref.model_copy(update={"status": EpistemicStatus.REFUTED}))
        # 3. Connect C2 -> C1 directly for core-only subgraph connectivity & attach figure + folded stub artifact
        c1 = local_eng.get_node("C1")
        assert c1 is not None
        local_eng.upsert_node(
            c1.model_copy(
                update={
                    "artifacts": [
                        *c1.artifacts,
                        ArtifactRef(file="Figures/scaling_curve.png", role="figure"),
                        ArtifactRef(file="Notes/empty_outline.tex", role="draft_history"),
                    ]
                }
            ),
            edges=[
                KnowledgeEdge(source="C1", target="S1", kind=EdgeKind.DEPENDS_ON),
                KnowledgeEdge(source="C1", target="OLD_REV", kind=EdgeKind.SUPERSEDES),
            ],
        )
        local_eng.add_edge(KnowledgeEdge(source="C2", target="C1", kind=EdgeKind.DEPENDS_ON))
        # 4. Delete stub claim file
        (cwd / "lemmata" / "claims" / "STUB1.md").unlink()
        return ClaudeInvocationResult(
            0,
            _stream_json_reply(
                "Polish complete.",
                tool_uses=[("mcp__lemmata__audit_knowledge_structure", {})],
            ),
            "",
            0.09,
        )

    tx_dir = tmp_path / "tx"
    res = run_cold_referee_polish(
        ws,
        model="sonnet",
        transcript_dir=tx_dir,
        timeout_s=120,
        runner=fake_referee,
        system_context="Mock upgraded context",
    )

    assert len(seen_prompts) == 1
    assert res.exit_code == 0
    assert res.error_count == 0
    assert res.plugin_source_dive_count == 0
    assert res.tool_calls_count == 1
    assert res.initial_issue_count > res.final_issue_count
    assert res.transcript_path is not None and Path(res.transcript_path).is_file()
    assert res.lens_path is not None and Path(res.lens_path).is_file()

    # Stale lens was refreshed to exact final core spine
    lens_data = yaml.safe_load(Path(res.lens_path).read_text(encoding="utf-8"))
    assert lens_data["spine"] == ["C1", "C2", "C3"]

    metrics = collect_kg_org_metrics(
        ws,
        project="fluxonium_tree",
        mode="contender_x",
        wall_seconds=res.wall_seconds,
        tool_calls_count=res.tool_calls_count,
        error_count=res.error_count,
        plugin_source_dive_count=res.plugin_source_dive_count,
    )
    assert metrics["reversed_supersedes_count"] == 0
    assert metrics["unmarked_refuted_count"] == 0
    assert metrics["question_as_prerequisite_count"] == 0
    assert metrics["caveat_as_supports_count"] == 0
    assert metrics["priority_inversion_count"] == 0
    assert metrics["antiparallel_edge_count"] == 0
    assert metrics["archived_stale_count"] == 0
    assert metrics["archived_without_lineage_count"] == 0
    assert metrics["long_core_title_count"] == 0
    assert metrics["stub_or_boilerplate_count"] == 0
    assert metrics["core_subgraph_connected"] is True


@pytest.mark.unit
def test_collect_metrics_and_review_bundle_surface_r2_audit_checks(tmp_path: Path) -> None:
    """collect_kg_org_metrics, hard gates, and export_review_bundle surface all 4 R2 audit checks."""
    ws = tmp_path / "ws"
    (ws / "Notes").mkdir(parents=True)
    (ws / "Notes" / "theory.tex").write_text(
        "Complete continuum scaling derivation and asymptotic boundary check.\n" * 6,
        encoding="utf-8",
    )

    eng = KnowledgeGraphEngine(ws)
    nodes = [
        ClaimNode(
            id="C1",
            kind=ClaimKind.ANALYTIC,
            title="A" * 78,  # exceeds 74 plain-text chars -> long_core_title_ids
            statement="Primary scaling law with $\\omega \\sim \\sqrt{K/M}$.",
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            priority_rationale="First spine pillar.",
            spine_order=1,
            cluster="Core Theory",
            artifacts=[ArtifactRef(file="Notes/theory.tex")],
        ),
        ClaimNode(
            id="C2",
            kind=ClaimKind.ANALYTIC,
            title="Continuum stiffness bound",
            statement="Stiffness scales monotonically with coupling density.",
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            priority_rationale="Second spine pillar.",
            spine_order=2,
            cluster="Core Theory",
            artifacts=[ArtifactRef(file="Notes/theory.tex")],
        ),
        ClaimNode(
            id="C3",
            kind=ClaimKind.ANALYTIC,
            title="Boundary mode stability",
            statement="Clamped edges stabilize the lowest band.",
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            priority_rationale="Third spine pillar.",
            spine_order=3,
            cluster="Core Theory",
            artifacts=[ArtifactRef(file="Notes/theory.tex")],
        ),
        *[
            ClaimNode(
                id=f"S{i}",
                kind=ClaimKind.ANALYTIC,
                title=f"Supporting identity {i}",
                statement=f"Lemma {i} statement.",
                status=EpistemicStatus.VERIFIED,
                priority=ClaimPriority.SUPPORTING,
                cluster="Methods",
                artifacts=[ArtifactRef(file="Notes/theory.tex")],
            )
            for i in range(1, 6)
        ],
        ClaimNode(
            id="A_BAD",
            kind=ClaimKind.NUMERIC,
            title="Remediated archived check",
            statement="Earlier diagnostic superseded after fix.",
            status=EpistemicStatus.STALE,  # archived + stale -> hard gate fail
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Superseded after remediation.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="Notes/theory.tex")],
        ),
    ]
    for node in nodes:
        eng.upsert_node(node)

    for edge in (
        KnowledgeEdge(source="C2", target="C1", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="C3", target="C2", kind=EdgeKind.DEPENDS_ON),
        # Antiparallel loop -> hard gate fail
        KnowledgeEdge(source="C1", target="S1", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="S1", target="C1", kind=EdgeKind.SUPPORTS),
        KnowledgeEdge(source="S2", target="C1", kind=EdgeKind.SUPPORTS),
        KnowledgeEdge(source="S3", target="C2", kind=EdgeKind.SUPPORTS),
        KnowledgeEdge(source="S4", target="C3", kind=EdgeKind.SUPPORTS),
        KnowledgeEdge(source="S5", target="C3", kind=EdgeKind.SUPPORTS),
        # Only cites -> archived_without_lineage_count == 1
        KnowledgeEdge(source="C1", target="A_BAD", kind=EdgeKind.CITES),
    ):
        eng.add_edge(edge)

    metrics = collect_kg_org_metrics(
        ws,
        project="synthetic-corpus",
        mode="contender_x",
        wall_seconds=1.2,
        tool_calls_count=3,
        error_count=0,
        plugin_source_dive_count=0,
        ui_check={"passed": True, "screenshots": []},
        require_ui=True,
    )
    assert metrics["archived_stale_count"] == 1
    assert metrics["archived_stale_ids"] == ["A_BAD"]
    assert metrics["archived_without_lineage_count"] == 1
    assert metrics["archived_without_lineage_ids"] == ["A_BAD"]
    assert metrics["antiparallel_edge_count"] == 1
    assert metrics["long_core_title_count"] == 1
    assert metrics["long_core_title_ids"] == ["C1"]
    assert metrics["hard_gates_passed"] is False
    assert any("archived_stale_count" in f for f in metrics["hard_gate_failures"])
    assert any("antiparallel_edge_count" in f for f in metrics["hard_gate_failures"])

    inv = scan_research_corpus(ws, max_families=50)
    _, bundle_path = export_review_bundle(ws, metrics, inv, tmp_path / "bundle_out")
    bundle_text = bundle_path.read_text(encoding="utf-8")
    assert "`archived_stale_count` / `archived_without_lineage_count` | `1` / `1`" in bundle_text
    assert "`antiparallel_edge_count` / `long_core_title_count` | `1` / `1`" in bundle_text


@pytest.mark.unit
def test_contender_x_two_stage_aggregation_and_no_referee_ablation(tmp_path: Path) -> None:
    """contender_x aggregates Chief Editor + Cold Referee telemetry by default and supports enable_referee=False."""
    fake_src = tmp_path / "src_repo"
    (fake_src / "Notes").mkdir(parents=True)
    (fake_src / "Exploration").mkdir(parents=True)
    (fake_src / "Obsolete").mkdir(parents=True)
    body = "Detailed self-contained physics derivation and convergence summary.\n" * 8
    (fake_src / "Notes" / "main_theory.tex").write_text(body, encoding="utf-8")
    (fake_src / "Exploration" / "extension.md").write_text("# Extension\n" + body, encoding="utf-8")
    (fake_src / "Obsolete" / "old_scheme.md").write_text("# Old Scheme\n" + body, encoding="utf-8")

    invocations: list[str] = []

    def fake_runner(
        argv: list[str],
        cwd: Path,
        _env: dict[str, str],
        _timeout_s: int,
    ) -> ClaudeInvocationResult:
        prompt = argv[2]
        if "Cold Referee" in prompt:
            invocations.append("referee")
            # Stage 2 fixes the direct core-to-core edge so core_subgraph_connected becomes True
            eng = KnowledgeGraphEngine(cwd)
            eng.rebuild_index()
            eng.add_edge(KnowledgeEdge(source="C2", target="C1", kind=EdgeKind.DEPENDS_ON))
            return ClaudeInvocationResult(
                0,
                _stream_json_reply(
                    "Refined.",
                    tool_uses=[("mcp__lemmata__audit_knowledge_structure", {})],
                ),
                "",
                0.25,
            )

        invocations.append("editor")
        eng = KnowledgeGraphEngine(cwd)
        claims = [
            ClaimNode(
                id="C1",
                kind=ClaimKind.NUMERIC,
                title="Core pillar 1",
                statement="Bound 1.",
                priority=ClaimPriority.CORE,
                priority_rationale="Spine 1",
                spine_order=1,
                cluster="Core Theory",
                artifacts=[ArtifactRef(file="Notes/main_theory.tex")],
            ),
            ClaimNode(
                id="C2",
                kind=ClaimKind.NUMERIC,
                title="Core pillar 2",
                statement="Bound 2.",
                priority=ClaimPriority.CORE,
                priority_rationale="Spine 2",
                spine_order=2,
                cluster="Core Theory",
                artifacts=[ArtifactRef(file="Notes/main_theory.tex")],
            ),
            ClaimNode(
                id="C3",
                kind=ClaimKind.NUMERIC,
                title="Core pillar 3",
                statement="Bound 3.",
                priority=ClaimPriority.CORE,
                priority_rationale="Spine 3",
                spine_order=3,
                cluster="Core Theory",
                artifacts=[ArtifactRef(file="Notes/main_theory.tex")],
            ),
            *[
                ClaimNode(
                    id=f"S{i}",
                    kind=ClaimKind.ANALYTIC,
                    title=f"Supporting lemma {i}",
                    statement=f"Lemma {i} body.",
                    priority=ClaimPriority.SUPPORTING,
                    cluster="Proofs",
                    artifacts=[ArtifactRef(file="Notes/main_theory.tex")],
                )
                for i in range(1, 5)
            ],
            ClaimNode(
                id="E1",
                kind=ClaimKind.NUMERIC,
                title="Exploratory extension",
                statement="Extension.",
                priority=ClaimPriority.SUPPORTING,
                cluster="Extensions",
                artifacts=[ArtifactRef(file="Exploration/extension.md")],
            ),
            ClaimNode(
                id="A1",
                kind=ClaimKind.NUMERIC,
                title="Retired old scheme",
                statement="Superseded.",
                status=EpistemicStatus.SUPERSEDED,
                priority=ClaimPriority.ARCHIVED,
                priority_rationale="Superseded by C1.",
                cluster="Retired",
                artifacts=[ArtifactRef(file="Obsolete/old_scheme.md")],
            ),
        ]
        for n in claims:
            eng.upsert_node(n)
        for e in (
            KnowledgeEdge(source="C1", target="S1", kind=EdgeKind.DEPENDS_ON),
            KnowledgeEdge(source="C2", target="S1", kind=EdgeKind.DEPENDS_ON),
            KnowledgeEdge(source="C3", target="C2", kind=EdgeKind.DEPENDS_ON),
            KnowledgeEdge(source="S2", target="C1", kind=EdgeKind.SUPPORTS),
            KnowledgeEdge(source="S3", target="C2", kind=EdgeKind.SUPPORTS),
            KnowledgeEdge(source="S4", target="C3", kind=EdgeKind.SUPPORTS),
            KnowledgeEdge(source="E1", target="C3", kind=EdgeKind.DEPENDS_ON),
            KnowledgeEdge(source="C1", target="A1", kind=EdgeKind.SUPERSEDES),
        ):
            eng.add_edge(e)
        return ClaudeInvocationResult(
            0,
            _stream_json_reply(
                "Editor done.",
                tool_uses=[
                    ("mcp__lemmata__survey_research_corpus", {}),
                    ("mcp__lemmata__record_claims_batch", {}),
                ],
            ),
            "",
            0.5,
        )

    # 1. Default contender_x runs BOTH Stage 1 (editor) and Stage 2 (referee)
    out_two = tmp_path / "run_two_stage"
    m_two = run_kg_org_benchmark(
        project="fluxonium_tree",
        mode="contender_x",
        out_dir=out_two,
        skip_ui=True,
        source_root=fake_src,
        runner=fake_runner,
    )
    assert invocations == ["editor", "referee"]
    assert m_two["tool_calls_count"] == 3
    assert "contender_x" in m_two["stage_wall_seconds"]
    assert "cold_referee_polish" in m_two["stage_wall_seconds"]
    assert m_two["wall_seconds"] >= 0.5
    assert m_two["core_subgraph_connected"] is True
    assert m_two["hard_gates_passed"] is True

    # 2. Ablation enable_referee=False skips Stage 2 (core_subgraph_connected stays False)
    invocations.clear()
    out_one = tmp_path / "run_no_referee"
    m_one = run_kg_org_benchmark(
        project="fluxonium_tree",
        mode="contender_x",
        out_dir=out_one,
        skip_ui=True,
        source_root=fake_src,
        enable_referee=False,
        runner=fake_runner,
    )
    assert invocations == ["editor"]
    assert m_one["tool_calls_count"] == 2
    assert "cold_referee_polish" not in m_one["stage_wall_seconds"]
    assert m_one["core_subgraph_connected"] is False
    assert m_one["hard_gates_passed"] is False


@pytest.mark.integration
@pytest.mark.skipif(not CHROME_BINARY.is_file(), reason="Local Google Chrome binary not present")
def test_render_generated_kg_screenshots_opens_side_inspector_on_large_graph(
    tmp_path: Path,
) -> None:
    ws = tmp_path / "large_ws"
    (ws / "Notes").mkdir(parents=True)
    (ws / "Notes" / "corpus.tex").write_text("Physics derivation text. " * 20, encoding="utf-8")

    eng = KnowledgeGraphEngine(ws)
    for i in range(1, 6):
        eng.upsert_node(
            ClaimNode(
                id=f"C-CORE-{i:02d}",
                kind=ClaimKind.NUMERIC,
                title=f"Core scaling theorem {i}",
                statement=f"Core statement {i} with $\\Delta_{i} \\sim 1/N$.",
                status=EpistemicStatus.PROPOSED,
                priority=ClaimPriority.CORE,
                priority_rationale=f"Core spine pillar {i}.",
                spine_order=i,
                cluster="Core Foundations",
                artifacts=[ArtifactRef(file="Notes/corpus.tex")],
            )
        )
    for i in range(2, 6):
        eng.add_edge(
            KnowledgeEdge(
                source=f"C-CORE-{i:02d}",
                target=f"C-CORE-{i - 1:02d}",
                kind=EdgeKind.DEPENDS_ON,
            )
        )
    clusters = ("Proofs", "Numerical Audits", "Extensions", "Retired Approaches")
    for idx in range(1, 61):
        pri = ClaimPriority.SUPPORTING if idx <= 30 else ClaimPriority.ARCHIVED
        cid = f"C-NODE-{idx:02d}"
        eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.ANALYTIC if pri == ClaimPriority.SUPPORTING else ClaimKind.NUMERIC,
                title=f"Workstream claim {idx}",
                statement=f"Claim body {idx} with parameter $\\alpha = {idx}$.",
                status=(
                    EpistemicStatus.SUPERSEDED
                    if pri == ClaimPriority.ARCHIVED
                    else EpistemicStatus.PROPOSED
                ),
                priority=pri,
                priority_rationale="Retired." if pri == ClaimPriority.ARCHIVED else "",
                cluster=clusters[idx % len(clusters)],
                artifacts=[ArtifactRef(file="Notes/corpus.tex")],
            )
        )
        target_core = f"C-CORE-{(idx % 5) + 1:02d}"
        if pri == ClaimPriority.ARCHIVED:
            eng.add_edge(KnowledgeEdge(source=target_core, target=cid, kind=EdgeKind.SUPERSEDES))
        else:
            eng.add_edge(KnowledgeEdge(source=cid, target=target_core, kind=EdgeKind.DEPENDS_ON))

    shots_dir = tmp_path / "shots"
    ui_check = render_generated_kg_screenshots(ws, shots_dir)
    assert ui_check["inspector_opened"] is True
    assert ui_check["selected_inspector_claim"] == "C-CORE-01"
    assert ui_check["passed"] is True
    assert ui_check["tier_metrics"]["main_scope"]["cardCount"] == 35
    assert (shots_dir / "workbench_knowledge_main_scope_dark.png").is_file()
    assert not (shots_dir / "workbench_knowledge_core_spine_dark.png").exists()
    assert (shots_dir / "workbench_knowledge_inspector_dark.png").is_file()


@pytest.mark.integration
@pytest.mark.skipif(not CHROME_BINARY.is_file(), reason="Local Google Chrome binary not present")
def test_render_generated_kg_screenshots_handles_zero_main_claims(tmp_path: Path) -> None:
    ws = tmp_path / "archived_only_ws"
    (ws / "Notes").mkdir(parents=True)
    (ws / "Notes" / "notes.tex").write_text("Archived notes. " * 12, encoding="utf-8")

    eng = KnowledgeGraphEngine(ws)
    for i in range(1, 5):
        eng.upsert_node(
            ClaimNode(
                id=f"C-ARCH-{i:02d}",
                kind=ClaimKind.NUMERIC,
                title=f"Archived branch {i}",
                statement=f"Archived check {i} at $\\phi = {i}$.",
                status=EpistemicStatus.SUPERSEDED,
                priority=ClaimPriority.ARCHIVED,
                priority_rationale="Superseded exploration.",
                cluster="Retired Ideas",
                artifacts=[ArtifactRef(file="Notes/notes.tex")],
            )
        )
    eng.add_edge(KnowledgeEdge(source="C-ARCH-02", target="C-ARCH-01", kind=EdgeKind.DEPENDS_ON))

    shots_dir = tmp_path / "shots_arch"
    ui_check = render_generated_kg_screenshots(ws, shots_dir)
    assert ui_check["inspector_opened"] is True
    assert ui_check["selected_inspector_claim"] == "C-ARCH-01"
    assert ui_check["passed"] is True
    assert ui_check["tier_metrics"]["main_scope"]["cardCount"] == 0

