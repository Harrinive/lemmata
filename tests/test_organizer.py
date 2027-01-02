"""Behavior tests for prioritized Knowledge Graph organization (`lemmata_kg.organizer` & MCP tools)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    save_conventions,
)
from lemmata_kg import (
    ClaimProposalDelta,
    CurationDelta,
    CuratorState,
    KnowledgeGraphEngine,
    LensSpec,
    analyze_knowledge_graph,
    apply_curation_delta,
    load_lenses,
    parse_claim_markdown,
    project_lens,
    render_claim_markdown,
    save_lens,
    scan_research_corpus,
)
from lemmata_kg.curator import DEFAULT_STATE_REL, save_curator_state


@pytest.mark.unit
def test_artifact_role_round_trip_and_priority_staleness_isolation(tmp_path: Path) -> None:
    """ArtifactRef.role round-trips; priority changes never trigger false staleness yet protect human edits."""
    node_up = ClaimNode(
        id="C_UP",
        title="Foundational bound",
        statement="Exact algebraic bound on coupling degree.",
        status=EpistemicStatus.ACCEPTED,
        priority=ClaimPriority.SUPPORTING,
        artifacts=[ArtifactRef(file="notes/bound.tex", role="canonical")],
    )
    rendered = render_claim_markdown(node_up)
    assert "role: canonical" in rendered
    parsed, _ = parse_claim_markdown(rendered)
    assert parsed.artifacts[0].role == "canonical"

    engine = KnowledgeGraphEngine(tmp_path)
    saved_up = engine.upsert_node(node_up)
    engine.upsert_node(
        ClaimNode(
            id="C_DOWN",
            title="Downstream consequence",
            statement="Follows from foundational bound.",
            status=EpistemicStatus.ACCEPTED,
        ), actor="human"
    )
    engine.add_edge(KnowledgeEdge(source="C_DOWN", target="C_UP", kind=EdgeKind.DEPENDS_ON))

    sem_before = saved_up.semantic_sha256()

    # Promote narrative priority via upsert_node -> semantic_sha256 changes, downstream stays VERIFIED!
    promoted = engine.upsert_node(
        saved_up.model_copy(
            update={
                "priority": ClaimPriority.CORE,
                "priority_rationale": "Central theorem of the workspace.",
                "spine_order": 1,
            }
        )
    )
    assert promoted.semantic_sha256() != sem_before
    down = engine.get_node("C_DOWN")
    assert down is not None
    assert down.status == EpistemicStatus.ACCEPTED

    # Priority-only Knowledge PR also triggers zero false staleness on downstream claims
    pr = engine.propose_refactor(
        title="Adjust spine order",
        rationale="Reorder narrative spine",
        operations=[
            {
                "op": "update_node",
                "node_id": "C_UP",
                "fields": {"spine_order": 2, "priority_rationale": "Second step in spine."},
            }
        ],
    )
    engine.apply_proposal(pr.proposal_id, actor="human")
    down_after_pr = engine.get_node("C_DOWN")
    assert down_after_pr is not None
    assert down_after_pr.status == EpistemicStatus.ACCEPTED


@pytest.mark.unit
def test_version_series_collapsing_and_directory_grouping(tmp_path: Path) -> None:
    """Iterative drafts v1..v5 + supplementary folders collapse into one family; ignored dirs skipped."""
    # Version series for `foo`
    for name, body in (
        ("foo.tex", "\\title{Foo Draft 1}\n\\section{Intro}\nInitial sketch."),
        ("foo v2.tex", "\\title{Foo Draft 2}\n\\section{Main}\nRefined sketch."),
        ("foo v2.1.tex", "\\title{Foo Draft 2.1}\n\\section{Main}\nMinor fix."),
        ("foo v3 Skeleton.tex", "\\title{Foo Skeleton 3}\n\\section{Theorem}\nOld skeleton."),
        (
            "foo v4 Skeleton.tex",
            "\\title{Foo Main Theorem v4}\n\\begin{theorem}Strict scaling bound holds.\\end{theorem}",
        ),
        (
            "foo skeleton v5 plan.md",
            "# Foo v5 Revision Plan\n**Verdict:** Main theorem ready for integration.",
        ),
    ):
        (tmp_path / name).write_text(body, encoding="utf-8")

    # Compiled sibling PDF should stay supporting and NOT count as a figure
    (tmp_path / "foo v4 Skeleton.pdf").write_bytes(b"%PDF-1.4")

    # Supplementary directory for `foo`
    supp_dir = tmp_path / "Supplementary materials: foo v3"
    supp_dir.mkdir()
    (supp_dir / "supp-derivations.tex").write_text(
        "\\section{Auxiliary Lemma}\nSupporting algebra.", encoding="utf-8"
    )
    (supp_dir / "fig_bound.png").write_bytes(b"PNG")

    # Exploration subproject
    exp_dir = tmp_path / "Exploration" / "CircuitLattice"
    exp_dir.mkdir(parents=True)
    (exp_dir / "study_v1.tex").write_text("\\section{Old Study}", encoding="utf-8")
    (exp_dir / "study_v2.tex").write_text("\\section{Current Study}", encoding="utf-8")

    # Obsolete draft series
    obs_dir = tmp_path / "Obsolete"
    obs_dir.mkdir()
    (obs_dir / "legacy_metric_v1.tex").write_text("Old metric v1", encoding="utf-8")
    (obs_dir / "legacy_metric_v2.tex").write_text("Old metric v2", encoding="utf-8")

    # Jupyter notebook + top-level scripts grouped by script role
    nb_dir = tmp_path / "Jupyter Notebooks"
    nb_dir.mkdir()
    (nb_dir / "verify_scaling.ipynb").write_text(
        json.dumps({"cells": [{"cell_type": "markdown", "source": ["# Scaling Verification"]}]}),
        encoding="utf-8",
    )
    (tmp_path / "verify_theorem.py").write_text(
        '"""Verify bound numerically."""\ndef check_bound():\n    return True\n',
        encoding="utf-8",
    )
    (tmp_path / "plot_summary.py").write_text(
        '"""Plot summary figures."""\ndef make_plot():\n    pass\n',
        encoding="utf-8",
    )

    # Ignored directories and harness state must NOT appear as corpus families
    for ignored in (".git", ".venv", ".latex-out", ".lemmata", ".claude", "node_modules"):
        d = tmp_path / ignored
        d.mkdir(parents=True)
        (d / "noise.tex").write_text("Should never be scanned", encoding="utf-8")
    (tmp_path / "lemmata" / "claims").mkdir(parents=True)
    (tmp_path / "lemmata" / "claims" / "C1.md").write_text(
        "---\nid: C1\ntitle: Existing claim\n---\nBody\n", encoding="utf-8"
    )

    inv = scan_research_corpus(tmp_path)
    by_id = {f.family_id: f for f in inv.families}

    assert "foo" in by_id
    foo_fam = by_id["foo"]
    assert foo_fam.lineage_hint == "active_note"
    assert foo_fam.superseded_version_count == 4
    assert set(foo_fam.canonical_files) == {"foo v4 Skeleton.tex", "foo skeleton v5 plan.md"}
    assert "Supplementary materials: foo v3/supp-derivations.tex" in foo_fam.supporting_files
    assert "foo v4 Skeleton.pdf" in foo_fam.supporting_files
    # Only the actual PNG counts as figure (compiled sibling PDF excluded)
    assert foo_fam.figure_count == 1
    assert "Strict scaling bound holds." in foo_fam.excerpt

    assert "exploration/circuitlattice" in by_id
    assert by_id["exploration/circuitlattice"].lineage_hint == "exploration_study"
    assert by_id["exploration/circuitlattice"].superseded_version_count == 1

    assert "obsolete/legacy-metric" in by_id
    assert by_id["obsolete/legacy-metric"].lineage_hint == "obsolete_draft"
    assert by_id["obsolete/legacy-metric"].superseded_version_count == 1

    assert "notebooks/verification" in by_id
    assert by_id["notebooks/verification"].lineage_hint == "verification_script"
    assert "scripts/verification" in by_id
    assert "scripts/plotting" in by_id

    all_paths = [
        p
        for fam in inv.families
        for p in (*fam.canonical_files, *fam.supporting_files, *fam.superseded_files)
    ]
    assert not any("noise.tex" in p for p in all_paths)
    assert not any("lemmata/claims" in p for p in all_paths)


@pytest.mark.unit
def test_token_equalization_and_centrality_beat_volume_bias(tmp_path: Path) -> None:
    """A 40 KB cross-referenced theorem beats a 500 KB self-contained leaf application."""
    # Lean 40 KB foundational theorem + audit + verification script
    thm_dir = tmp_path / "SpectralTheorem"
    thm_dir.mkdir()
    thm_body = (
        "\\title{Spectral Bottleneck Theorem}\n"
        "\\begin{theorem}\\label{thm:bottleneck}Every bounded-degree embedding satisfies $d \\ge \\sqrt{N}$.\\end{theorem}\n"
        + ("Proof step details. " * 1800)
    )
    (thm_dir / "spectral_theorem.tex").write_text(thm_body, encoding="utf-8")
    (thm_dir / "spectral_theorem_audit.md").write_text(
        "# Audit\n**Verdict:** PASS — verified across $N \\le 200$.\n",
        encoding="utf-8",
    )
    (thm_dir / "verify_spectral.py").write_text(
        '"""Verify spectral bottleneck theorem."""\ndef run():\n    return True\n',
        encoding="utf-8",
    )

    # 3 other families referencing SpectralTheorem via \ref, markdown link, and filename
    (tmp_path / "extension_a.tex").write_text(
        "\\section{Extension A}\nBy Theorem~\\ref{thm:bottleneck}, the coupling bound follows.\n",
        encoding="utf-8",
    )
    (tmp_path / "extension_b.md").write_text(
        "# Extension B\nBuilds on [theorem](SpectralTheorem/spectral_theorem.tex).\n",
        encoding="utf-8",
    )
    exp_c = tmp_path / "Exploration" / "ExtensionC"
    exp_c.mkdir(parents=True)
    (exp_c / "notes.md").write_text(
        "# Extension C\nUses spectral_theorem results for numerical sweeps.\n",
        encoding="utf-8",
    )

    # Bloated 500 KB self-contained leaf application with zero incoming references
    leaf_dir = tmp_path / "BloatedLeafApp"
    leaf_dir.mkdir()
    leaf_body = (
        "\\title{Standalone Parameter Catalog}\n"
        "\\section{Exhaustive Tables}\n"
        + ("Catalog row entry with boilerplate numbers 1.2345 6.7890. " * 8800)
    )
    (leaf_dir / "leaf_catalog.tex").write_text(leaf_body, encoding="utf-8")

    excerpt_cap = 320
    inv = scan_research_corpus(tmp_path, excerpt_chars_per_family=excerpt_cap)
    by_id = {f.family_id: f for f in inv.families}

    thm_fam = by_id["spectraltheorem"]
    leaf_fam = by_id["bloatedleafapp"]

    # Token equalization holds strictly regardless of 40 KB vs 500 KB size disparity
    assert 30.0 <= thm_fam.total_kb <= 60.0
    assert leaf_fam.total_kb >= 450.0
    assert len(thm_fam.excerpt) <= excerpt_cap
    assert len(leaf_fam.excerpt) <= excerpt_cap

    # Structural signals & ranking defeat volume bias
    assert thm_fam.cross_family_in_degree == 3
    assert thm_fam.has_audit_or_validation is True
    assert leaf_fam.cross_family_in_degree == 0
    assert leaf_fam.has_audit_or_validation is False
    assert thm_fam.size_normalized_centrality > leaf_fam.size_normalized_centrality * 3.0

    fam_order = [f.family_id for f in inv.families]
    assert fam_order.index("spectraltheorem") < fam_order.index("bloatedleafapp")


@pytest.mark.unit
def test_corpus_scanner_scales_under_one_second_on_500_files(tmp_path: Path) -> None:
    """Scanning 520 files across workstreams finishes well under 1 second."""
    for fam_idx in range(26):
        d = tmp_path / "Exploration" / f"Study_{fam_idx:02d}"
        d.mkdir(parents=True)
        for v in range(1, 6):
            (d / f"draft_v{v}.tex").write_text(
                f"\\section{{Study {fam_idx} v{v}}}\nShort physics derivation.\n",
                encoding="utf-8",
            )
        for k in range(15):
            (d / f"plot_{k:02d}.png").write_bytes(b"PNG")

    t0 = time.monotonic()
    inv = scan_research_corpus(tmp_path, max_families=40)
    elapsed = time.monotonic() - t0

    assert inv.total_scanned_files == 520
    assert inv.total_families == 26
    assert elapsed < 1.0, f"Corpus scan took {elapsed:.3f}s (expected < 1.0s)"


@pytest.mark.unit
def test_audit_detects_priority_inflation_disconnected_core_cycles_and_grounding(
    tmp_path: Path,
) -> None:
    """Structural audit flags inflation, disconnected cores, dependency cycles, missing rationales, and broken paths."""
    (tmp_path / "real_note.tex").write_text("\\section{Real Note}", encoding="utf-8")
    eng = KnowledgeGraphEngine(tmp_path)

    # 6 claims, 4 at CORE -> core_share = 0.6667 > 0.35 (priority inflation!)
    eng.upsert_node(
        ClaimNode(
            id="C1",
            title="Core 1",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="Pillar 1",
            spine_order=1,
            artifacts=[ArtifactRef(file="real_note.tex")],
        ), actor="human"
    )
    eng.upsert_node(
        ClaimNode(
            id="C2",
            title="Core 2",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="",  # missing rationale!
            spine_order=2,
            artifacts=[ArtifactRef(file="real_note.tex")],
        ), actor="human"
    )
    eng.upsert_node(
        ClaimNode(
            id="C3_DISC",
            title="Disconnected Core 3",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="Isolated pillar",
            spine_order=3,
            artifacts=[ArtifactRef(file="does_not_exist.tex")],  # broken path!
        ), actor="human"
    )
    eng.upsert_node(
        ClaimNode(
            id="C4_SUP",
            title="Superseded Core 4",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.CORE,  # misprioritized!
            priority_rationale="Forgot to archive",
            spine_order=4,
            artifacts=[ArtifactRef(file="real_note.tex")],
        )
    )
    eng.upsert_node(
        ClaimNode(
            id="S1",
            title="Supporting Cycle Node",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="real_note.tex")],
        ), actor="human"
    )
    eng.upsert_node(
        ClaimNode(
            id="A1",
            title="Archived No Rationale",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="",  # missing rationale!
            artifacts=[],  # ungrounded!
        )
    )

    # Connect C1 <-> C2 via S1 (2 hops), plus cycle C2 -> S1 -> C2, leave C3_DISC and A1 disconnected
    eng.add_edge(KnowledgeEdge(source="C1", target="S1", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C2", target="S1", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="S1", target="C2", kind=EdgeKind.DERIVED_FROM))
    eng.add_edge(KnowledgeEdge(source="C4_SUP", target="C1", kind=EdgeKind.DEPENDS_ON))

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)

    assert audit.total_claims == 6
    assert audit.priority_inflation is True
    assert audit.missing_core_spine is False
    # Topological core order: C1 depends_on S1, S1 derived_from C2 => C2 precedes C1
    assert audit.core_spine_ids == ["C2", "C1", "C3_DISC", "C4_SUP"]
    assert audit.core_spine_connected is False
    assert audit.disconnected_core_ids == ["C3_DISC"]
    assert audit.has_dependency_cycle is True
    assert audit.cycle_nodes == ["C2", "S1"]
    assert audit.misprioritized_archived_ids == ["C4_SUP"]
    assert audit.missing_rationale_ids == []
    assert audit.ungrounded_claim_ids == ["A1", "C3_DISC"]
    assert audit.orphan_claim_ids == ["A1", "C3_DISC"]
    assert audit.grounding_rate == pytest.approx(4 / 6, abs=1e-3)
    assert audit.family_coverage_rate is None
    assert len(audit.issues) >= 5


@pytest.mark.unit
def test_audit_epistemic_tension_and_corpus_family_coverage(tmp_path: Path) -> None:
    """Epistemic tension flags unverified nodes in core cones; coverage tracks research families."""
    (tmp_path / "alpha.tex").write_text("\\section{Alpha Theorem}", encoding="utf-8")
    exp_beta = tmp_path / "Exploration" / "Beta"
    exp_beta.mkdir(parents=True)
    (exp_beta / "beta.md").write_text("# Beta Exploration", encoding="utf-8")
    obs_gamma = tmp_path / "Obsolete"
    obs_gamma.mkdir()
    (obs_gamma / "gamma.tex").write_text("\\section{Dropped Gamma}", encoding="utf-8")
    figs_dir = tmp_path / "figs"
    figs_dir.mkdir()
    (figs_dir / "tiny_fig.png").write_bytes(b"PNG")  # tiny pure-figure bundle excluded from coverage

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C_CORE",
            title="Core theorem",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="Main theorem",
            spine_order=1,
            artifacts=[ArtifactRef(file="alpha.tex")],
        ), actor="human"
    )
    eng.upsert_node(
        ClaimNode(
            id="L_VER",
            title="Verified lemma",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="alpha.tex")],
        ), actor="human"
    )
    eng.upsert_node(
        ClaimNode(
            id="L_STALE",
            title="Stale numerical audit",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="alpha.tex")],
        )
    )
    eng.upsert_node(
        ClaimNode(
            id="E_PROP",
            title="Pending finite-size check",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="alpha.tex")],
        )
    )
    eng.upsert_node(
        ClaimNode(
            id="X_PROP",
            title="Exploratory beta extension",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="Exploration/Beta/beta.md")],
        )
    )

    eng.add_edge(KnowledgeEdge(source="C_CORE", target="L_VER", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="L_VER", target="L_STALE", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="E_PROP", target="C_CORE", kind=EdgeKind.SUPPORTS))
    eng.add_edge(KnowledgeEdge(source="X_PROP", target="C_CORE", kind=EdgeKind.DEPENDS_ON))

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)

    # Transitive core cone includes L_STALE and E_PROP (tension), NOT X_PROP (downstream exploratory)
    assert audit.epistemic_tension_ids == ["E_PROP", "L_STALE"]
    assert audit.core_spine_connected is True
    assert audit.grounding_rate == 1.0
    assert set(audit.covered_families) == {"alpha", "exploration/beta"}
    assert audit.uncovered_families == ["obsolete/gamma"]
    assert audit.family_coverage_rate == pytest.approx(2 / 3, abs=1e-3)

    # Cover the obsolete family with an archived claim -> coverage reaches 1.0
    eng.upsert_node(
        ClaimNode(
            id="OLD_G",
            title="Dropped gamma framing",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Superseded by alpha theorem.",
            artifacts=[ArtifactRef(file="Obsolete/gamma.tex", role="dropped_note")],
        )
    )
    eng.add_edge(KnowledgeEdge(source="C_CORE", target="OLD_G", kind=EdgeKind.SUPERSEDES))

    audit2 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    assert audit2.uncovered_families == []
    assert audit2.family_coverage_rate == 1.0


@pytest.mark.unit
def test_narrative_lenses_load_save_and_non_mutating_projection(tmp_path: Path) -> None:
    """Lenses project multi-angle views without mutating canonical Markdown claim files."""
    eng = KnowledgeGraphEngine(tmp_path)
    nodes = [
        ClaimNode(
            id="C1",
            title="Main pillar 1",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="Spine 1",
            spine_order=1,
            cluster="theory",
        ),
        ClaimNode(
            id="C2",
            title="Main pillar 2",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            priority_rationale="Spine 2",
            spine_order=2,
            cluster="theory",
        ),
        ClaimNode(
            id="L1",
            title="Verified proof lemma",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="theory",
        ),
        ClaimNode(
            id="A_STALE",
            title="Stale assumption",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.SUPPORTING,
            cluster="numerics",
        ),
        ClaimNode(
            id="E1",
            title="Open application",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="applications",
        ),
        ClaimNode(
            id="OLD1",
            title="Dropped ansatz",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Replaced by C1",
            cluster="legacy",
        ),
        ClaimNode(
            id="OTHER1",
            title="Second-paper theorem",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="companion",
        ),
    ]
    for n in nodes:
        eng.upsert_node(n)

    eng.add_edge(KnowledgeEdge(source="C1", target="L1", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C2", target="A_STALE", kind=EdgeKind.ASSUMES))
    eng.add_edge(KnowledgeEdge(source="C1", target="OLD1", kind=EdgeKind.SUPERSEDES))

    # Snapshot canonical claim Markdown bytes before lens operations
    before_files = {
        p.name: p.read_text(encoding="utf-8")
        for p in sorted((tmp_path / "lemmata" / "claims").glob("*.md"))
    }

    # Zero-config auto lens works with no YAML files on disk
    lenses_initial = load_lenses(tmp_path)
    assert [ln.id for ln in lenses_initial] == ["auto"]
    auto_lens = lenses_initial[0]
    assert auto_lens.spine == ["C1", "C2"]
    assert set(auto_lens.appendix) == {"A_STALE", "L1"}

    proj_auto = project_lens(eng, auto_lens)
    assert proj_auto.core == ["C1", "C2"]
    assert proj_auto.supporting == ["L1"]
    assert proj_auto.audit_blocked == ["A_STALE"]
    assert proj_auto.exploratory == []
    assert proj_auto.archived == ["OLD1"]
    assert set(proj_auto.out_of_lens) == {"E1", "OTHER1"}

    # Save a custom companion-paper lens and verify reload + distinct projection
    custom_lens = LensSpec(
        id="companion-paper",
        title="Companion Paper Spine",
        spine=["OTHER1"],
        appendix=["L1"],
        deferred_clusters=[{"cluster": "theory", "reason": "Covered in primary paper"}],
    )
    saved_path = save_lens(tmp_path, custom_lens)
    assert saved_path == (tmp_path / "lemmata" / "lenses" / "companion-paper.yaml").resolve()

    all_lenses = load_lenses(tmp_path)
    assert {ln.id for ln in all_lenses} == {"auto", "companion-paper"}

    proj_custom = project_lens(eng, custom_lens)
    assert proj_custom.core == ["OTHER1"]
    assert proj_custom.supporting == ["L1"]
    assert proj_custom.audit_blocked == []
    assert "C1" in proj_custom.out_of_lens
    assert "C2" in proj_custom.out_of_lens

    # Canonical Markdown files MUST be byte-for-byte untouched!
    after_files = {
        p.name: p.read_text(encoding="utf-8")
        for p in sorted((tmp_path / "lemmata" / "claims").glob("*.md"))
    }
    assert after_files == before_files


@pytest.mark.unit
def test_mcp_record_claims_batch_grounding_protection_and_organizer_tools(tmp_path: Path) -> None:
    """MCP organizer tools survey corpus, batch-record with grounding/PR protection, and audit structure."""
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    save_conventions(ConventionLock(), tmp_path / "lemmata/conventions.yaml")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "main_v2.tex").write_text(
        "\\title{Main Result}\n\\begin{theorem}Key invariant holds.\\end{theorem}\n",
        encoding="utf-8",
    )
    (tmp_path / "notes" / "main_v1.tex").write_text("\\section{Old Draft}", encoding="utf-8")
    (tmp_path / "notes" / "verify_main.py").write_text(
        '"""Check invariant."""\ndef test_ok():\n    assert True\n',
        encoding="utf-8",
    )

    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]

    # 1. survey_research_corpus
    survey = tools["survey_research_corpus"].fn(workspace=str(tmp_path))
    assert "error" not in survey
    assert survey["total_families"] >= 1
    assert any(f["superseded_version_count"] == 1 for f in survey["families"])

    # 2. Seed one unprotected curator-owned claim and one human-edited protected claim
    eng = KnowledgeGraphEngine(tmp_path)
    curator_claim = eng.upsert_node(
        ClaimNode(
            id="C_CUR",
            title="Curator draft",
            statement="Initial curator summary.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            curated_by="curator",
            user_locked=False,
            artifacts=[ArtifactRef(file="notes/main_v2.tex")],
        ),
        actor="curator",
    )
    save_curator_state(
        CuratorState(curator_last_semantic_sha256={"C_CUR": curator_claim.semantic_sha256()}),
        tmp_path / DEFAULT_STATE_REL,
    )

    eng.upsert_node(
        ClaimNode(
            id="C_HUMAN",
            title="Human annotated theorem",
            statement="Original human statement.\n\nKeep my derivation caveat verbatim.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            priority_rationale="Human-selected core pillar",
            spine_order=1,
            artifacts=[ArtifactRef(file="notes/main_v2.tex")],
        ),
        actor="human",
    )
    human_md = tmp_path / "lemmata" / "claims" / "C_HUMAN.md"
    human_before = human_md.read_text(encoding="utf-8")

    # 3. record_claims: creates new claims (with forward-referenced edges), updates unprotected,
    #    routes protected human claim to PR, strips bogus paths, downgrades unverified `verified`.
    batch_res = tools["record_claims"].fn(
        claims=[
            {
                "id": "C_NEW_CORE",
                "title": "Main invariant theorem",
                "statement": "Key invariant holds across all parameters.",
                "status": "verified",  # no passing receipt -> downgraded to proposed
                "priority": "core",
                "artifacts": [
                    {"file": "notes/main_v2.tex", "role": "canonical"},
                    {"file": "notes/hallucinated.tex"},
                    {"file": "../../etc/passwd"},
                ],
                "edges": [{"target": "L_NEW_SUPP", "kind": "depends_on"}],
            },
            {
                "id": "L_NEW_SUPP",
                "title": "Verification script check",
                "kind": "numeric",
                "statement": "Numerical check in verify_main.py.",
                "priority": "supporting",
                "artifacts": [{"file": "notes/verify_main.py", "role": "script"}],
            },
            {
                "id": "C_CUR",
                "title": "Refined curator draft",
                "statement": "Updated summary with script link.",
                "priority": "supporting",
                "artifacts": [{"file": "notes/verify_main.py"}],
            },
            {
                "id": "C_HUMAN",
                "title": "Human annotated theorem",
                "statement": "Batch wants to add new confirmation.",
                "artifacts": [{"file": "notes/verify_main.py"}],
            },
        ],
        edges=[
            {"source": "C_NEW_CORE", "target": "C_HUMAN", "kind": "depends_on"},
            {"source": "C_NEW_CORE", "target": "MISSING_NODE", "kind": "supports"},
        ],
        workspace=str(tmp_path),
    )

    assert set(batch_res["created"]) == {"C_NEW_CORE", "L_NEW_SUPP"}
    assert batch_res["updated"] == ["C_CUR"]
    assert len(batch_res["routed_to_proposals"]) == 1
    assert batch_res["routed_to_proposals"][0]["claim_id"] == "C_HUMAN"
    assert batch_res["routed_to_proposals"][0]["proposal_id"].startswith("kpr-")
    assert batch_res["edges_added"] == 2
    assert set(batch_res["stripped_artifacts"]) == {"notes/hallucinated.tex", "../../etc/passwd"}
    assert any("downgraded" in w.lower() for w in batch_res["warnings"])
    assert any("MISSING_NODE" in w for w in batch_res["warnings"])

    # Protected human claim file was NEVER clobbered
    assert human_md.read_text(encoding="utf-8") == human_before

    # Created core claim has exact priority metadata and downgraded status
    eng.rebuild_index()
    c_new = eng.get_node("C_NEW_CORE")
    assert c_new is not None
    assert c_new.status == EpistemicStatus.DRAFT
    assert c_new.priority == ClaimPriority.CORE
    assert [a.file for a in c_new.artifacts] == ["notes/main_v2.tex"]
    assert c_new.artifacts[0].role == "canonical"

    # 4. audit_graph_compact & analyze_knowledge_graph reflect the recorded graph cleanly (MCP audit tool retired)
    assert "audit_knowledge_structure" not in tools
    from lemmata_kg import audit_graph_compact

    compact = audit_graph_compact(tmp_path)
    assert compact["total_claims"] == 4
    assert compact["core_spine_ids"] == ["C_HUMAN", "C_NEW_CORE"]
    full_audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    assert full_audit.core_spine_connected is True
    assert full_audit.grounding_rate == 1.0
    assert full_audit.family_coverage_rate == 1.0


@pytest.mark.unit
def test_curator_priority_support_and_human_priority_edit_protection(tmp_path: Path) -> None:
    """Curator writes priority on new claims, preserves it on partial updates, and protects human priority edits."""
    (tmp_path / "note.tex").write_text("\\section{Core}", encoding="utf-8")
    delta_create = CurationDelta(
        new_claims=[
            ClaimProposalDelta(
                id="C_PRI",
                title="Curated core claim",
                statement="Key scaling theorem.",
                priority=ClaimPriority.CORE,
                priority_rationale="Central workspace theorem.",
                spine_order=1,
                artifacts=[ArtifactRef(file="note.tex")],
            )
        ]
    )
    rep1 = apply_curation_delta(tmp_path, delta_create)
    assert rep1.created_claims == ["C_PRI"]

    eng = KnowledgeGraphEngine(tmp_path)
    node = eng.get_node("C_PRI")
    assert node is not None
    assert node.priority == ClaimPriority.CORE
    assert node.spine_order is None

    # Partial update omitting priority MUST preserve existing CORE priority
    delta_partial = CurationDelta(
        update_claims=[
            ClaimProposalDelta(
                id="C_PRI",
                append_statement="Additional check passed.",
            )
        ]
    )
    rep2 = apply_curation_delta(tmp_path, delta_partial)
    assert rep2.updated_claims == ["C_PRI"]
    node2 = eng.get_node("C_PRI")
    assert node2 is not None
    assert node2.priority == ClaimPriority.CORE
    assert node2.spine_order is None

    # Human edits priority directly in Markdown -> semantic_sha256 drifts -> curator routes to PR!
    md_path = tmp_path / "lemmata" / "claims" / "C_PRI.md"
    raw = md_path.read_text(encoding="utf-8")
    md_path.write_text(raw.replace("priority: core", "priority: supporting"), encoding="utf-8")
    edited_before = md_path.read_text(encoding="utf-8")

    delta_after_human = CurationDelta(
        update_claims=[
            ClaimProposalDelta(
                id="C_PRI",
                priority=ClaimPriority.CORE,
                append_statement="Curator tries to promote back.",
            )
        ]
    )
    rep3 = apply_curation_delta(tmp_path, delta_after_human)
    assert rep3.updated_claims == []
    assert len(rep3.proposals_created) == 1
    assert md_path.read_text(encoding="utf-8") == edited_before


@pytest.mark.unit
def test_workbench_mcp_advertises_self_contained_typed_schemas(tmp_path: Path) -> None:
    """MCP schemas for record_claims and propose_knowledge_refactor expose lean enums and fields."""
    from lemmata_cli.workbench_mcp import (
        RefactorOperationInput,
        UpdateNodeFieldsInput,
        build_workbench_mcp_server,
    )

    mcp_srv = build_workbench_mcp_server(tmp_path)
    assert "supersedes" in (mcp_srv.instructions or "")
    assert "quarantined" in (mcp_srv.instructions or "")

    tools = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]
    assert "record_claim" not in tools
    assert "record_claims_batch" not in tools
    rec_schema = json.dumps(tools["record_claims"].parameters)
    pr_schema = json.dumps(tools["propose_knowledge_refactor"].parameters)

    # All ClaimKind, EpistemicStatus, 3-tier ClaimPriority, EdgeKind enums and slim ArtifactInput keys appear
    for kind in ClaimKind:
        assert kind.value in rec_schema
    for status in EpistemicStatus:
        assert status.value in rec_schema
        assert status.value in pr_schema
    for priority in ClaimPriority:
        assert priority.value in rec_schema
        assert priority.value in pr_schema
    assert "exploratory" not in rec_schema
    assert "exploratory" not in pr_schema
    for ekind in EdgeKind:
        assert ekind.value in rec_schema
        assert ekind.value in pr_schema
    for art_key in (
        "file",
        "line_start",
        "line_end",
        "label",
        "anchor",
        "hdf5_path",
        "run_id",
        "zotero_key",
        "arxiv_id",
        "doi",
        "role",
    ):
        assert art_key in rec_schema

    # Retired bloat fields are absent from slim MCP write schemas
    for retired_key in ("card_template", "spine_order", "valence", "sha256", "logic_hash"):
        assert f'"{retired_key}"' not in rec_schema

    # Slim `UpdateNodeFieldsInput` fields appear in `propose_knowledge_refactor`
    for fkey in (
        "title",
        "statement",
        "append_statement",
        "status",
        "priority",
        "archive_reason",
        "cluster",
        "regime",
        "artifacts",
        "add_artifacts",
        "receipt_id",
    ):
        assert fkey in pr_schema, f"Missing update_node field {fkey!r} in propose_knowledge_refactor schema"

    # Typed RefactorOperationInput translates `archive_reason` -> `priority_rationale` on archived claims
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C_CLR",
            title="Ordered core claim",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
        )
    )
    pr = tools["propose_knowledge_refactor"].fn(
        title="Archive C_CLR with reason",
        rationale="Demoted to archived",
        operations=[
            RefactorOperationInput(
                op="update_node",
                node_id="C_CLR",
                fields=UpdateNodeFieldsInput(
                    priority="archived",
                    archive_reason="Superseded.",
                ),
            )
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in pr
    assert "+priority: archived" in pr["unified_diff"]
    assert "+priority_rationale: Superseded." in pr["unified_diff"]


@pytest.mark.unit
def test_canonical_files_cap_10_for_active_and_archive_vs_5_for_other_lineages(
    tmp_path: Path,
) -> None:
    """Active and archive note families list up to 10 canonical files; other lineages cap at 5."""
    # Active note directory with 8 distinct unversioned canonical notes
    active_dir = tmp_path / "Theory"
    active_dir.mkdir()
    for i in range(1, 9):
        (active_dir / f"topic_{i:02d}.tex").write_text(
            f"\\title{{Topic {i:02d} Result}}\n\\section{{Analysis {i:02d}}}\n"
            + ("Detailed derivation text for section body. " * 10),
            encoding="utf-8",
        )

    # Archive note directory with 7 distinct unversioned notes
    archive_dir = tmp_path / "Archive" / "Historical"
    archive_dir.mkdir(parents=True)
    for i in range(1, 8):
        (archive_dir / f"old_note_{i:02d}.md").write_text(
            f"# Archived Note {i:02d}\n" + ("Historical discussion text. " * 10),
            encoding="utf-8",
        )

    # Exploration directory with 7 distinct unversioned notes -> capped at 5 canonical, 2 supporting
    exp_dir = tmp_path / "Exploration" / "SideBranch"
    exp_dir.mkdir(parents=True)
    for i in range(1, 8):
        (exp_dir / f"study_{i:02d}.md").write_text(
            f"# Exploration Study {i:02d}\n" + ("Exploratory sweep notes. " * 10),
            encoding="utf-8",
        )

    # Scripts directory with 7 verification scripts -> capped at 5 canonical, 2 supporting
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    for i in range(1, 8):
        (scripts_dir / f"verify_case_{i:02d}.py").write_text(
            f'"""Verify case {i:02d}."""\ndef check_{i:02d}():\n    return True\n',
            encoding="utf-8",
        )

    inv = scan_research_corpus(tmp_path, excerpt_chars_per_family=600)
    by_id = {f.family_id: f for f in inv.families}

    assert len(by_id["theory"].canonical_files) == 8
    assert "Theory/topic_08.tex" in by_id["theory"].canonical_files
    assert "Topic 08 Result" in by_id["theory"].excerpt

    assert len(by_id["archive/historical"].canonical_files) == 7
    assert "Archive/Historical/old_note_07.md" in by_id["archive/historical"].canonical_files

    assert len(by_id["exploration/sidebranch"].canonical_files) == 5
    assert len(by_id["exploration/sidebranch"].supporting_files) == 2
    assert by_id["exploration/sidebranch"].total_files == 7

    assert len(by_id["scripts/verification"].canonical_files) == 5
    assert len(by_id["scripts/verification"].supporting_files) == 2
    assert by_id["scripts/verification"].total_files == 7


@pytest.mark.unit
def test_audit_eight_structural_semantic_checks_and_sharper_epistemic_tension(
    tmp_path: Path,
) -> None:
    """Audit detects all 8 structural/semantic defects and exempts contextual proposed nodes from tension."""
    substantive = "Detailed physics derivation and boundary conditions. " * 10
    (tmp_path / "main_theory.tex").write_text(substantive, encoding="utf-8")
    (tmp_path / "tiny_stub.tex").write_text("% empty stub\n", encoding="utf-8")
    (tmp_path / "paper_style.mplstyle").write_text("axes.linewidth: 1.0\n" * 20, encoding="utf-8")
    (tmp_path / "plot_style_helper.py").write_text("STYLE = {'dpi': 150}\n" * 20, encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    nodes = [
        # Core spine: C1 and C2 connected ONLY via supporting bridge S_BRIDGE (2-hop, not direct core-core!)
        ClaimNode(
            id="C1",
            kind=ClaimKind.NUMERIC,
            title="Core theorem 1",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="First spine pillar.",
            spine_order=1,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        ClaimNode(
            id="C2",
            kind=ClaimKind.NUMERIC,
            title="Core theorem 2",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="Second spine pillar.",
            spine_order=2,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        ClaimNode(
            id="S_BRIDGE",
            kind=ClaimKind.ANALYTIC,
            title="Supporting bridge derivation",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        # Contextual PROPOSED kinds inside core cone -> must NOT trigger epistemic tension
        ClaimNode(
            id="A_PROP",
            kind=ClaimKind.ASSUMPTION,
            title="Proposed physical assumption",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        # Stale assumption inside core cone -> MUST still trigger epistemic tension
        ClaimNode(
            id="A_STALE",
            kind=ClaimKind.ASSUMPTION,
            title="Stale assumption",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.SUPPORTING,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        # Open question and negative result for edge-semantics tests
        ClaimNode(
            id="Q_OPEN",
            kind=ClaimKind.QUESTION,
            title="Open scaling question",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="raw-folder-slug",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        ClaimNode(
            id="NEG_CAVEAT",
            kind=ClaimKind.ANALYTIC,
            title="Counterexample to naive ansatz",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Counterexamples",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        # Falsified target left unmarked (status=PROPOSED instead of REFUTED)
        ClaimNode(
            id="OLD_UNMARKED_REF",
            kind=ClaimKind.NUMERIC,
            title="Falsified naive ansatz",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Refuted by counterexample.",
            cluster="Counterexamples",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        # Archived draft emitting reversed supersedes -> active C1
        ClaimNode(
            id="OLD_REV_SUP",
            kind=ClaimKind.NUMERIC,
            title="Retired v1 draft",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Replaced by C1.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        # Cross-kind 2-node cycle: C2 --supersedes--> OLD_CYC and OLD_CYC --cites--> C2
        ClaimNode(
            id="OLD_CYC",
            kind=ClaimKind.NUMERIC,
            title="Old cyclic draft",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Replaced by C2.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        # Priority inversion: supporting node whose outgoing edges only point to archived
        ClaimNode(
            id="S_INV",
            kind=ClaimKind.ANALYTIC,
            title="Helper lemma only for archived draft",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="Extensions",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        ClaimNode(
            id="E_INV",
            kind=ClaimKind.NUMERIC,
            title="Supporting claim depending on question",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="Extensions",
            artifacts=[ArtifactRef(file="main_theory.tex")],
        ),
        # Stub and style-only claims
        ClaimNode(
            id="STUB_EMPTY",
            kind=ClaimKind.NUMERIC,
            title="Tiny empty stub note",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Empty outline stub.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="tiny_stub.tex")],
        ),
        ClaimNode(
            id="STUB_STYLE",
            kind=ClaimKind.ASSUMPTION,
            title="Matplotlib style config",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="Extensions",
            artifacts=[
                ArtifactRef(file="paper_style.mplstyle"),
                ArtifactRef(file="plot_style_helper.py"),
            ],
        ),
        # Claim with tiny stub PLUS substantive note -> NOT a stub claim
        ClaimNode(
            id="MIXED_OK",
            kind=ClaimKind.NUMERIC,
            title="Substantive note plus stub",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="Extensions",
            artifacts=[
                ArtifactRef(file="tiny_stub.tex"),
                ArtifactRef(file="main_theory.tex"),
            ],
        ),
    ]
    for n in nodes:
        eng.upsert_node(n)

    for edge in (
        # Core-to-core ONLY via supporting bridge S_BRIDGE
        KnowledgeEdge(source="C1", target="S_BRIDGE", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="C2", target="S_BRIDGE", kind=EdgeKind.DEPENDS_ON),
        # Core dependencies on contextual proposed assumption + stale assumption
        KnowledgeEdge(source="C1", target="A_PROP", kind=EdgeKind.ASSUMES),
        KnowledgeEdge(source="C1", target="A_STALE", kind=EdgeKind.ASSUMES),
        # 1. Reversed supersedes + 2-node cross-kind cycle
        KnowledgeEdge(source="OLD_REV_SUP", target="C1", kind=EdgeKind.SUPERSEDES),
        KnowledgeEdge(source="C2", target="OLD_CYC", kind=EdgeKind.SUPERSEDES),
        KnowledgeEdge(source="OLD_CYC", target="C2", kind=EdgeKind.CITES),
        # 2. Unmarked refuted target
        KnowledgeEdge(source="NEG_CAVEAT", target="OLD_UNMARKED_REF", kind=EdgeKind.REFUTES),
        # 3. Question used as prerequisite
        KnowledgeEdge(source="E_INV", target="Q_OPEN", kind=EdgeKind.DEPENDS_ON),
        # 4. Question emitting supports
        KnowledgeEdge(source="Q_OPEN", target="C2", kind=EdgeKind.SUPPORTS),
        # 5. Priority inversion: supporting node only targeting archived draft
        KnowledgeEdge(source="S_INV", target="OLD_CYC", kind=EdgeKind.SUPPORTS),
        KnowledgeEdge(source="E_INV", target="C1", kind=EdgeKind.SUPPORTS),
        # Keep remaining nodes non-orphan
        KnowledgeEdge(source="C1", target="STUB_EMPTY", kind=EdgeKind.SUPERSEDES),
        KnowledgeEdge(source="STUB_STYLE", target="E_INV", kind=EdgeKind.CITES),
        KnowledgeEdge(source="MIXED_OK", target="E_INV", kind=EdgeKind.DEPENDS_ON),
    ):
        eng.add_edge(edge)

    inv = scan_research_corpus(tmp_path)
    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True, corpus=inv)

    # Check 1: reversed supersedes + 2-node cross-kind cycle
    assert any("OLD_REV_SUP --supersedes--> C1" in e for e in audit.reversed_supersedes_edges)
    assert any("C2 --supersedes--> OLD_CYC" in e and "OLD_CYC --cites--> C2" in e for e in audit.reversed_supersedes_edges)
    assert not any("C1 --supersedes--> STUB_EMPTY" in e for e in audit.reversed_supersedes_edges)

    # Check 2: unmarked refuted target
    assert audit.unmarked_refuted_ids == ["OLD_UNMARKED_REF"]

    # Check 3: question as prerequisite
    assert audit.question_as_prerequisite_edges == ["E_INV --depends_on--> Q_OPEN"]

    # Check 4: question emitting supports
    assert audit.caveat_as_supports_edges == [
        "Q_OPEN --supports--> C2",
    ]

    # Check 5: priority inversion (supporting -> archived only)
    assert any("S_INV (supporting)" in e and "OLD_CYC(archived)" in e for e in audit.priority_inversion_edges)

    # Check 6: cluster hygiene (singleton + raw kebab-case slug)
    assert any("raw-folder-slug" in msg and "Singleton" in msg for msg in audit.cluster_hygiene_issues)
    assert any("raw-folder-slug" in msg and "kebab-case" in msg for msg in audit.cluster_hygiene_issues)

    # Check 7: stub / style-only claims (excludes MIXED_OK)
    assert audit.stub_or_boilerplate_ids == ["STUB_EMPTY", "STUB_STYLE"]

    # Check 8: core-only subgraph connectivity vs 2-hop core spine connectivity
    assert audit.core_spine_connected is True
    assert audit.disconnected_core_ids == []
    assert audit.core_subgraph_connected is False
    assert audit.core_subgraph_disconnected_ids == ["C2"]

    # Sharper epistemic tension: exempts PROPOSED ASSUMPTION, flags STALE + PROPOSED ANALYTIC/NUMERIC/QUESTION
    assert "A_STALE" in audit.epistemic_tension_ids
    assert "S_BRIDGE" in audit.epistemic_tension_ids
    assert "A_PROP" not in audit.epistemic_tension_ids

    # All non-empty new checks emit actionable messages in audit.issues
    joined_issues = "\n".join(audit.issues)
    for expected_phrase in (
        "Disconnected core-only subgraph",
        "Reversed or cyclic supersedes",
        "without status='refuted'",
        "Question nodes used as logical prerequisites",
        "Question nodes emitting supports",
        "Priority inversion",
        "Cluster hygiene",
        "Stub or style-only",
    ):
        assert expected_phrase in joined_issues

    # Adding a direct core-to-core edge resolves core_subgraph_connected
    eng.add_edge(KnowledgeEdge(source="C2", target="C1", kind=EdgeKind.DEPENDS_ON))
    audit_fixed = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit_fixed.core_subgraph_connected is True
    assert audit_fixed.core_subgraph_disconnected_ids == []


@pytest.mark.unit
def test_mcp_calibrated_verified_gate_and_batch_edge_warnings(tmp_path: Path) -> None:
    """Analytical/definitional kinds unlock verified via grounded files while claim/evidence stay receipt-gated."""
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    save_conventions(ConventionLock(), tmp_path / "lemmata/conventions.yaml")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "proofs.tex").write_text(
        "\\section{Identities}\nClosed-form algebraic identity and counterexample.\n" * 6,
        encoding="utf-8",
    )

    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]

    eng_gate = KnowledgeGraphEngine(tmp_path)
    # 1. Numerical claims stay strictly receipt-gated and questions can never be verified
    for strict_kind in ("numeric", "question"):
        cid = f"STRICT-{strict_kind.upper()}"
        res = tools["record_claims"].fn(
            claims=[
                {
                    "id": cid,
                    "title": f"Strict {strict_kind}",
                    "statement": "Claim that cannot self-verify without a receipt or resolution.",
                    "kind": strict_kind,
                    "status": "verified",
                    "artifacts": [{"file": "notes/proofs.tex"}],
                }
            ],
            workspace=str(tmp_path),
        )
        assert eng_gate.get_node(cid).status == EpistemicStatus.DRAFT
        assert any("downgraded" in w for w in res["warnings"])

    for analytical_kind in ("assumption", "analytic"):
        cid = f"ANA-{analytical_kind.upper()}"
        res = tools["record_claims"].fn(
            claims=[
                {
                    "id": cid,
                    "title": f"Grounded {analytical_kind}",
                    "statement": "Exact definition, identity, or counterexample from source notes.",
                    "kind": analytical_kind,
                    "status": "verified",
                    "artifacts": [{"file": "notes/proofs.tex"}],
                }
            ],
            workspace=str(tmp_path),
        )
        assert eng_gate.get_node(cid).status == EpistemicStatus.DRAFT
        assert any("downgraded" in w for w in res["warnings"])

    ungrounded_ana = tools["record_claims"].fn(
        claims=[
            {
                "id": "ANA-UNGROUNDED",
                "title": "Ungrounded analytic proof",
                "statement": "No valid backing file.",
                "kind": "analytic",
                "status": "verified",
                "artifacts": [{"file": "notes/nonexistent.tex"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert eng_gate.get_node("ANA-UNGROUNDED").status == EpistemicStatus.DRAFT
    assert any("downgraded" in w for w in ungrounded_ana["warnings"])

    # 4. record_claims returns immediate warnings + inline structural_warnings for bad edge semantics
    batch_res = tools["record_claims"].fn(
        claims=[
            {
                "id": "B-CORE",
                "title": "Active core claim",
                "statement": "Main theorem.",
                "kind": "numeric",
                "priority": "core",
                "artifacts": [{"file": "notes/proofs.tex"}],
            },
            {
                "id": "B-OLD",
                "title": "Archived draft",
                "statement": "Superseded draft.",
                "kind": "numeric",
                "status": "superseded",
                "priority": "archived",
                "archive_reason": "Superseded by B-CORE.",
                "artifacts": [{"file": "notes/proofs.tex"}],
            },
            {
                "id": "B-Q",
                "title": "Open research question",
                "statement": "Does scaling persist for arbitrary degree?",
                "kind": "question",
                "priority": "supporting",
                "artifacts": [{"file": "notes/proofs.tex"}],
            },
            {
                "id": "B-NEG",
                "title": "Explicit counterexample",
                "statement": "Counterexample ruling out naive bound.",
                "kind": "analytic",
                "status": "verified",
                "priority": "supporting",
                "artifacts": [{"file": "notes/proofs.tex"}],
            },
        ],
        edges=[
            {"source": "B-OLD", "target": "B-CORE", "kind": "supersedes"},
            {"source": "B-CORE", "target": "B-Q", "kind": "depends_on"},
            {"source": "B-Q", "target": "B-CORE", "kind": "supports"},
        ],
        workspace=str(tmp_path),
    )
    assert batch_res["edges_added"] == 3
    joined_warnings = "\n".join(batch_res["warnings"])
    assert "reversed_supersedes" in joined_warnings
    assert "question_as_prerequisite" in joined_warnings
    assert "caveat_as_supports" in joined_warnings
    assert batch_res.get("structural_warnings")


@pytest.mark.unit
def test_question_to_question_dependencies_allowed_while_non_question_to_question_warns(
    tmp_path: Path,
) -> None:
    import asyncio
    import json
    from typing import Any

    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    save_conventions(ConventionLock(), tmp_path / "lemmata/conventions.yaml")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "plan.tex").write_text(
        "\\section{Plan}\nDecomposed sweep questions.\n" * 4,
        encoding="utf-8",
    )

    mcp_srv = build_workbench_mcp_server(tmp_path)

    def _call_record_claims(claims: list[dict[str, object]]) -> dict[str, Any]:
        result = asyncio.run(
            mcp_srv.call_tool("record_claims", {"claims": claims, "workspace": str(tmp_path)})
        )
        return json.loads(result.content[0].text)

    q_only = _call_record_claims(
        [
            {
                "id": "Q-PARENT",
                "kind": "question",
                "title": "What governs high-power readout breakdown?",
                "statement": "Umbrella question for readout breakdown.",
                "cluster": "Readout",
            },
            {
                "id": "Q-SUB-1",
                "kind": "question",
                "title": "Where does bare branch crossing begin?",
                "statement": "Sub-question depending on umbrella question.",
                "cluster": "Readout",
                "edges": [{"target": "Q-PARENT", "kind": "depends_on"}],
            },
            {
                "id": "Q-SUB-2",
                "kind": "question",
                "title": "How does gate charge modulate the crossing?",
                "statement": "Follow-up sub-question derived from Q-SUB-1.",
                "cluster": "Readout",
                "edges": [
                    {"target": "Q-SUB-1", "kind": "derived_from"},
                    {"target": "Q-PARENT", "kind": "assumes"},
                ],
            },
        ],
    )
    assert "error" not in q_only
    assert not any("question_as_prerequisite" in w for w in q_only.get("warnings", []))

    audit_q_only = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit_q_only.question_as_prerequisite_edges == []

    bad_deps = _call_record_claims(
        [
            {
                "id": "N-DEP",
                "kind": "numeric",
                "title": "Numeric claim wrongly depending on open question",
                "statement": "Measured sweep output.",
                "cluster": "Readout",
                "artifacts": [{"file": "notes/plan.tex"}],
                "edges": [{"target": "Q-PARENT", "kind": "depends_on"}],
            },
            {
                "id": "L-DEP",
                "kind": "analytic",
                "title": "Analytic lemma wrongly derived from open question",
                "statement": "Perturbative estimate.",
                "cluster": "Readout",
                "artifacts": [{"file": "notes/plan.tex"}],
                "edges": [{"target": "Q-SUB-1", "kind": "derived_from"}],
            },
            {
                "id": "A-DEP",
                "kind": "assumption",
                "title": "Assumption wrongly assuming open question",
                "statement": "Model regime premise.",
                "cluster": "Readout",
                "artifacts": [{"file": "notes/plan.tex"}],
                "edges": [{"target": "Q-SUB-2", "kind": "assumes"}],
            },
        ],
    )
    assert "error" not in bad_deps
    joined_bad = "\n".join(bad_deps.get("warnings", []))
    assert "question_as_prerequisite" in joined_bad
    assert "N-DEP --depends_on--> Q-PARENT" in joined_bad
    assert "L-DEP --derived_from--> Q-SUB-1" in joined_bad
    assert "A-DEP --assumes--> Q-SUB-2" in joined_bad
    assert "Q-SUB-1 --depends_on--> Q-PARENT" not in joined_bad

    audit_mixed = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert set(audit_mixed.question_as_prerequisite_edges) == {
        "N-DEP --depends_on--> Q-PARENT",
        "L-DEP --derived_from--> Q-SUB-1",
        "A-DEP --assumes--> Q-SUB-2",
    }


@pytest.mark.unit
def test_mcp_rejects_empty_titles_and_warns_on_antiparallel_edges(tmp_path: Path) -> None:
    """Empty/whitespace titles are rejected at the MCP boundary with zero stub claims written."""
    from lemmata_cli.workbench_mcp import (
        BatchClaimInput,
        UpdateNodeFieldsInput,
        build_workbench_mcp_server,
    )
    from pydantic import ValidationError

    save_conventions(ConventionLock(), tmp_path / "lemmata/conventions.yaml")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "model.tex").write_text(
        "\\section{Dispersion}\nMode frequency scales as $\\omega \\sim \\sqrt{K/M}$.\n" * 6,
        encoding="utf-8",
    )

    # Pydantic input models reject empty/whitespace titles directly
    for bad_title in ("", "   ", "\n\t "):
        with pytest.raises(ValidationError):
            BatchClaimInput(title=bad_title, statement="Valid statement.")
        with pytest.raises(ValidationError):
            UpdateNodeFieldsInput(title=bad_title)

    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]
    claims_dir = tmp_path / "lemmata" / "claims"

    # record_claims rejects empty and whitespace-only titles without minting any file
    for bad_title in ("", "   "):
        err_res = tools["record_claims"].fn(
            claims=[{"title": bad_title, "statement": "Should never be written."}],
            workspace=str(tmp_path),
        )
        assert "error" in err_res
        assert err_res["error_type"] == "ValueError"
        assert "hint" in err_res
    assert not claims_dir.exists() or list(claims_dir.glob("*.md")) == []

    # record_claims rejects accidental `{}` probe and mixed batch atomically (zero files written)
    empty_probe = tools["record_claims"].fn(claims=[{}], workspace=str(tmp_path))
    assert "error" in empty_probe
    assert empty_probe["error_type"] == "ValueError"
    assert "hint" in empty_probe

    mixed_bad = tools["record_claims"].fn(
        claims=[
            {
                "id": "SHOULD_NOT_EXIST",
                "title": "Valid first entry",
                "statement": "Valid body.",
                "artifacts": [{"file": "notes/model.tex"}],
            },
            {"title": "   ", "statement": "Blank second entry."},
        ],
        workspace=str(tmp_path),
    )
    assert "error" in mixed_bad
    assert mixed_bad["error_type"] == "ValueError"
    assert not claims_dir.exists() or list(claims_dir.glob("*.md")) == []

    # propose_knowledge_refactor rejects blank PR title and blank update_node replacement title cleanly
    bad_pr_title = tools["propose_knowledge_refactor"].fn(
        title="   ",
        rationale="Blank PR title test.",
        operations=[{"op": "update_node", "node_id": "N1", "fields": {"priority": "supporting"}}],
        workspace=str(tmp_path),
    )
    assert "error" in bad_pr_title
    assert bad_pr_title["error_type"] == "ValueError"
    assert "hint" in bad_pr_title

    # Valid batch with an antiparallel (depends_on + reverse supports) pair warns immediately
    batch_ok = tools["record_claims"].fn(
        claims=[
            {
                "id": "M-THM",
                "title": "Mode frequency scaling",
                "statement": "Normal-mode frequency satisfies $\\omega = \\sqrt{K/M}$.",
                "kind": "analytic",
                "status": "verified",
                "priority": "core",
                "artifacts": [{"file": "notes/model.tex"}],
            },
            {
                "id": "M-LEM",
                "title": "Harmonic stiffness bound",
                "statement": "Restoring stiffness $K$ is bounded below by the local curvature.",
                "kind": "analytic",
                "status": "verified",
                "priority": "supporting",
                "artifacts": [{"file": "notes/model.tex"}],
            },
        ],
        edges=[
            {"source": "M-THM", "target": "M-LEM", "kind": "depends_on"},
            {"source": "M-LEM", "target": "M-THM", "kind": "supports"},
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in batch_ok
    assert batch_ok["edges_added"] == 2
    assert any("antiparallel_edge_pair" in w for w in batch_ok["warnings"])

    bad_upd_title = tools["propose_knowledge_refactor"].fn(
        title="Blank replacement title",
        rationale="Test blank title rejection in update_node.",
        operations=[{"op": "update_node", "node_id": "M-THM", "fields": {"title": "  "}}],
        workspace=str(tmp_path),
    )
    assert "error" in bad_upd_title
    assert bad_upd_title["error_type"] == "ValueError"
    assert "hint" in bad_upd_title


@pytest.mark.unit
def test_audit_r2_checks_archived_stale_lineage_antiparallel_and_core_title_length(
    tmp_path: Path,
) -> None:
    """Audit detects archived-stale, archived-without-lineage, antiparallel pairs, and >74-char core titles."""
    substantive = "Self-contained derivation of dispersion scaling and boundary criteria.\n" * 6
    (tmp_path / "notes.tex").write_text(substantive, encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    nodes = [
        # Core 1: exactly 74 plain-text chars -> MUST pass
        ClaimNode(
            id="C_EXACT_74",
            kind=ClaimKind.ANALYTIC,
            title="A" * 74,
            statement="Dispersion relation holds in the continuum limit.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="First core pillar.",
            spine_order=1,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        # Core 2: raw string > 74 chars due to LaTeX commands, but plain-text width <= 74 -> MUST pass
        ClaimNode(
            id="C_MATH_COMPACT",
            kind=ClaimKind.ANALYTIC,
            title=(
                "Frequency scaling $\\omega_{\\mathrm{eff}} \\sim \\sqrt{K_{\\mathrm{eff}} / "
                "M_{\\mathrm{eff}}}$ holds"
            ),
            statement="Effective mode frequency scales as the square root of stiffness over inertia.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="Second core pillar.",
            spine_order=2,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        # Core 3: 75 plain-text chars -> MUST be flagged in long_core_title_ids
        ClaimNode(
            id="C_TOO_LONG",
            kind=ClaimKind.NUMERIC,
            title="B" * 75,
            statement="Asymptotic gap converges across boundary conditions.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            priority_rationale="Third core pillar.",
            spine_order=3,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        # Supporting node with > 74 chars and STALE -> NOT flagged by long_core_title_ids or archived_stale_ids
        ClaimNode(
            id="S_LONG_STALE",
            kind=ClaimKind.ANALYTIC,
            title="S" * 95,
            statement="Active supporting check awaiting re-verification.",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.SUPPORTING,
            cluster="Methods",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="S_ASSUMPTION",
            kind=ClaimKind.ASSUMPTION,
            title="Continuum boundary assumption",
            statement="Local coupling remains short-range.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Methods",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="S_DERIV",
            kind=ClaimKind.ANALYTIC,
            title="Bulk curvature identity",
            statement="Bulk curvature equals summed local stiffness.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Methods",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="NEG_AUDIT",
            kind=ClaimKind.ANALYTIC,
            title="Counterexample to naive scaling",
            statement="Boundary mode breaks the naive power law.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Audits",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        # Archived + STALE + only incoming cites -> flagged by BOTH archived_stale_ids and archived_without_lineage_ids
        ClaimNode(
            id="A_STALE_NO_LINEAGE",
            kind=ClaimKind.NUMERIC,
            title="Old remediated diagnostic",
            statement="Superseded by updated analysis.",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Retired after remediation.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        # Archived + SUPERSEDED + incoming cites only -> flagged ONLY by archived_without_lineage_ids
        ClaimNode(
            id="A_CITES_ONLY",
            kind=ClaimKind.NUMERIC,
            title="Unlinked retired ansatz",
            statement="Replaced ansatz lacking supersedes edge.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Replaced by newer formulation.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        # Archived + SUPERSEDED + incoming supersedes -> clean!
        ClaimNode(
            id="A_SUP_OK",
            kind=ClaimKind.NUMERIC,
            title="Properly superseded draft",
            statement="Earlier draft version.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Superseded by C_EXACT_74.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        # Archived + REFUTED + incoming refutes -> clean!
        ClaimNode(
            id="A_REF_OK",
            kind=ClaimKind.NUMERIC,
            title="Properly refuted ansatz",
            statement="Naive power law.",
            status=EpistemicStatus.REFUTED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Refuted by NEG_AUDIT.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
    ]
    for n in nodes:
        eng.upsert_node(n)

    for edge in (
        KnowledgeEdge(source="C_MATH_COMPACT", target="C_EXACT_74", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="C_TOO_LONG", target="C_MATH_COMPACT", kind=EdgeKind.DEPENDS_ON),
        # Antiparallel pairs across depends_on, derived_from, and assumes
        KnowledgeEdge(source="C_EXACT_74", target="S_LONG_STALE", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="S_LONG_STALE", target="C_EXACT_74", kind=EdgeKind.SUPPORTS),
        KnowledgeEdge(source="C_MATH_COMPACT", target="S_DERIV", kind=EdgeKind.DERIVED_FROM),
        KnowledgeEdge(source="S_DERIV", target="C_MATH_COMPACT", kind=EdgeKind.SUPPORTS),
        KnowledgeEdge(source="C_TOO_LONG", target="S_ASSUMPTION", kind=EdgeKind.ASSUMES),
        KnowledgeEdge(source="S_ASSUMPTION", target="C_TOO_LONG", kind=EdgeKind.SUPPORTS),
        # Archived links: cites is NOT lineage; supersedes & refutes ARE lineage
        KnowledgeEdge(source="C_EXACT_74", target="A_STALE_NO_LINEAGE", kind=EdgeKind.CITES),
        KnowledgeEdge(source="C_EXACT_74", target="A_CITES_ONLY", kind=EdgeKind.CITES),
        KnowledgeEdge(source="C_EXACT_74", target="A_SUP_OK", kind=EdgeKind.SUPERSEDES),
        KnowledgeEdge(source="NEG_AUDIT", target="A_REF_OK", kind=EdgeKind.REFUTES),
    ):
        eng.add_edge(edge)

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)

    assert audit.archived_stale_ids == ["A_STALE_NO_LINEAGE"]
    assert audit.archived_without_lineage_ids == ["A_CITES_ONLY", "A_STALE_NO_LINEAGE"]
    assert audit.antiparallel_edge_pairs == [
        "C_EXACT_74 --depends_on--> S_LONG_STALE <-> S_LONG_STALE --supports--> C_EXACT_74",
        "C_MATH_COMPACT --derived_from--> S_DERIV <-> S_DERIV --supports--> C_MATH_COMPACT",
        "C_TOO_LONG --assumes--> S_ASSUMPTION <-> S_ASSUMPTION --supports--> C_TOO_LONG",
    ]
    assert audit.long_core_title_ids == ["C_TOO_LONG"]

    joined_issues = "\n".join(audit.issues)
    for phrase in (
        "Archived claims marked status='stale'",
        "Archived claims lacking incoming supersedes/refutes lineage",
        "Antiparallel dependency/support edge pairs",
        "Core claim titles exceeding 74 plain-text chars",
    ):
        assert phrase in joined_issues


@pytest.mark.unit
def test_audit_exempts_receipt_backed_proposed_numeric_claims_from_epistemic_tension(
    tmp_path: Path,
) -> None:
    """Proposed numeric claims with current passing verification receipts are not epistemic tension."""
    from lemmata_core import ConventionLock, VerificationContract, save_conventions
    from lemmata_verify import PhysicsVerificationGate

    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz"), tmp_path / "lemmata/conventions.yaml"
    )
    solver = tmp_path / "solver.py"
    solver.write_text("energy_ghz = 5.3037\n", encoding="utf-8")
    receipt = PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id="bare-spectrum", title="Bare spectrum"),
        metrics={"energy_ghz": 5.3037},
        source_files=[solver],
        run_id="run-stage1",
    )
    assert receipt.has_non_vacuous_pass()
    receipt_art = ArtifactRef(
        file=f".lemmata/receipts/{receipt.receipt_id}.json",
        run_id="run-stage1",
        role="verification_receipt",
    )

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C_CORE",
            kind=ClaimKind.NUMERIC,
            title="Receipt-backed core numeric result",
            statement="Bare spectrum converged to 3e-13 GHz.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            priority_rationale="Primary numerical finding.",
            spine_order=1,
            artifacts=[ArtifactRef(file="solver.py"), receipt_art],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C_NO_RECEIPT",
            kind=ClaimKind.NUMERIC,
            title="Unverified numeric claim",
            statement="Unchecked numerical estimate.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C_STALE_RECEIPT",
            kind=ClaimKind.NUMERIC,
            title="Stale numeric claim with receipt",
            statement="Needs re-verification despite prior receipt.",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="solver.py"), receipt_art],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C_REFUTED_RECEIPT",
            kind=ClaimKind.NUMERIC,
            title="Refuted numeric claim",
            statement="Falsified numerical claim.",
            status=EpistemicStatus.REFUTED,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="solver.py"), receipt_art],
        ),
        actor="agent",
    )
    eng.add_edge(KnowledgeEdge(source="C_CORE", target="C_NO_RECEIPT", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C_CORE", target="C_STALE_RECEIPT", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C_CORE", target="C_REFUTED_RECEIPT", kind=EdgeKind.DEPENDS_ON))

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert "C_CORE" not in audit.epistemic_tension_ids
    assert audit.epistemic_tension_ids == [
        "C_NO_RECEIPT",
        "C_REFUTED_RECEIPT",
        "C_STALE_RECEIPT",
    ]

    # Once solver.py drifts after the receipt, C_CORE's receipt is no longer current -> flagged again!
    solver.write_text("energy_ghz = 5.4000\n", encoding="utf-8")
    audit_drifted = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert "C_CORE" in audit_drifted.epistemic_tension_ids


@pytest.mark.unit
def test_archived_lineage_inherits_through_superseded_or_refuted_premises_only(
    tmp_path: Path,
) -> None:
    """Archived claims depending on a superseded/refuted premise inherit lineage; cycles/cites/active targets still fail."""
    (tmp_path / "notes.tex").write_text("Model premise revision.\n", encoding="utf-8")
    eng = KnowledgeGraphEngine(tmp_path)
    nodes = [
        ClaimNode(
            id="A_NEW",
            kind=ClaimKind.ASSUMPTION,
            title="Smooth pulse envelope replaces square step",
            statement="Active pulse shape assumption.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Active Model",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="A_OLD",
            kind=ClaimKind.ASSUMPTION,
            title="Square step pulse envelope",
            statement="Legacy pulse assumption.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Superseded by A_NEW.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="D_1",
            kind=ClaimKind.NUMERIC,
            title="Legacy leakage threshold under square pulse",
            statement="Assumed A_OLD.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Retired when A_OLD was superseded.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="D_2",
            kind=ClaimKind.NUMERIC,
            title="Legacy readout fidelity bound from D_1",
            statement="Depended on D_1.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Retired transitively under A_OLD.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="R_EVID",
            kind=ClaimKind.ANALYTIC,
            title="Counterexample refutes linear ansatz",
            statement="Disproves R_OLD.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Active Model",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="R_OLD",
            kind=ClaimKind.ASSUMPTION,
            title="Linear ansatz across full drive range",
            statement="Falsified premise.",
            status=EpistemicStatus.REFUTED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Refuted by R_EVID.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="D_R",
            kind=ClaimKind.ANALYTIC,
            title="Corollary derived from falsified linear ansatz",
            statement="Derived from R_OLD.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Retired when R_OLD was refuted.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        # Negative cases: MUST still be flagged in archived_without_lineage_ids
        ClaimNode(
            id="C_CYC1",
            kind=ClaimKind.NUMERIC,
            title="Unlined archived cycle node 1",
            statement="Points only to C_CYC2.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="C_CYC2",
            kind=ClaimKind.NUMERIC,
            title="Unlined archived cycle node 2",
            statement="Points only to C_CYC1.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="C_CITES_OLD",
            kind=ClaimKind.NUMERIC,
            title="Archived note citing A_OLD only",
            statement="Soft cites link is not hard premise lineage.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="C_DEP_ACTIVE",
            kind=ClaimKind.NUMERIC,
            title="Archived note assuming active A_NEW",
            statement="Active premise does not justify archiving.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
    ]
    for node in nodes:
        eng.upsert_node(node)

    for edge in (
        KnowledgeEdge(source="A_NEW", target="A_OLD", kind=EdgeKind.SUPERSEDES),
        KnowledgeEdge(source="D_1", target="A_OLD", kind=EdgeKind.ASSUMES),
        KnowledgeEdge(source="D_2", target="D_1", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="R_EVID", target="R_OLD", kind=EdgeKind.REFUTES),
        KnowledgeEdge(source="D_R", target="R_OLD", kind=EdgeKind.DERIVED_FROM),
        KnowledgeEdge(source="C_CYC1", target="C_CYC2", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="C_CYC2", target="C_CYC1", kind=EdgeKind.DEPENDS_ON),
        KnowledgeEdge(source="C_CITES_OLD", target="A_OLD", kind=EdgeKind.CITES),
        KnowledgeEdge(source="C_DEP_ACTIVE", target="A_NEW", kind=EdgeKind.ASSUMES),
    ):
        eng.add_edge(edge)

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.archived_without_lineage_ids == [
        "C_CITES_OLD",
        "C_CYC1",
        "C_CYC2",
        "C_DEP_ACTIVE",
    ]


@pytest.mark.unit
def test_audit_excludes_boilerplate_scaffold_families_from_uncovered(tmp_path: Path) -> None:
    """Scaffold boilerplate (`AGENTS.md`, `README.md`, `hooks/`, starter `notebooks/inspect_sweep.py`) is exempt."""
    (tmp_path / "AGENTS.md").write_text("# Workspace instructions\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Demo project\n", encoding="utf-8")
    (tmp_path / "hooks").mkdir()
    (tmp_path / "hooks" / "track_run.py").write_text("print('tracker')\n", encoding="utf-8")
    (tmp_path / "notebooks").mkdir()
    (tmp_path / "notebooks" / "inspect_sweep.py").write_text(
        "import marimo\napp = marimo.App()\n", encoding="utf-8"
    )
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "sim_transmon.py").write_text("x = 1\n", encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.NUMERIC,
            title="Core transmon simulation",
            statement="Verified transmon spectrum.",
            priority=ClaimPriority.CORE,
            priority_rationale="Primary simulation.",
            artifacts=[ArtifactRef(file="scripts/sim_transmon.py")],
        ),
        actor="agent",
    )

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    assert audit.uncovered_families == []
    assert audit.family_coverage_rate == 1.0

    # Adding a real user analysis notebook under notebooks/ MUST still be audited for coverage.
    (tmp_path / "notebooks" / "floquet_sweep_analysis.py").write_text(
        "def analyze():\n    return 42\n", encoding="utf-8"
    )
    audit2 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    assert "notebooks/simulation" in audit2.uncovered_families


@pytest.mark.unit
def test_frontier_competing_pictures_ignores_dependent_chain(tmp_path: Path) -> None:
    """Sequential dependent claims targeting a question are one chain, not competing pictures."""
    from lemmata_kg.frontier import compute_research_frontier

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            title="Readout stability limit",
            statement="Where does dispersive readout break down?",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ASSUMPTION,
            title="Full cosine model",
            statement="Hamiltonian definition.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
        ),
        actor="human",
    )
    for cid in ("C-02", "C-03", "C-04"):
        eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.NUMERIC,
                title=f"Sequential stage {cid}",
                statement=f"Result {cid}.",
                status=EpistemicStatus.DRAFT,
                priority=ClaimPriority.CORE,
            ),
            actor="agent",
        )
    eng.add_edge(KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C-03", target="C-02", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C-04", target="C-03", kind=EdgeKind.DEPENDS_ON))
    for cid in ("C-02", "C-03", "C-04"):
        eng.add_edge(KnowledgeEdge(source=cid, target="Q-01", kind=EdgeKind.SUPPORTS))

    front_chain = compute_research_frontier(tmp_path)
    q1_item = next(item for item in front_chain.explore_queue if item.claim_id == "Q-01")
    assert q1_item.reason == "open_question"

    # Adding an independent alternative picture P-ALT targeting Q-01 DOES flag competing_pictures.
    eng.upsert_node(
        ClaimNode(
            id="P-ALT",
            kind=ClaimKind.NUMERIC,
            title="Alternative parasitic-mode picture",
            statement="Independent explanation.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
        ),
        edges=[KnowledgeEdge(source="P-ALT", target="Q-01", kind=EdgeKind.SUPPORTS)],
        actor="agent",
    )
    front_competing = compute_research_frontier(tmp_path)
    q1_comp = next(item for item in front_competing.explore_queue if item.claim_id == "Q-01")
    assert q1_comp.reason == "competing_pictures"


@pytest.mark.unit
def test_readability_audit_flags_long_supporting_titles_compound_bundles_and_verbose_edge_notes(
    tmp_path: Path,
) -> None:
    """Audit flags long supporting titles, Title-Case 'and' bundles, and verbose edge notes."""
    from lemmata_kg.organizer import audit_graph_compact, compact_structure_warnings

    (tmp_path / "notes.tex").write_text("% proof notes\n", encoding="utf-8")
    eng = KnowledgeGraphEngine(tmp_path)
    nodes = [
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            title="Cut-vertices and bridges prevent fractional flux jumps",
            statement="Main theorem.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Core Results",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="L-01",
            kind=ClaimKind.ANALYTIC,
            title="Reciprocity Jump-Size Formula and Current-Division Bounds",
            statement="Method + result glued in Title Case.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Core Results",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="L-02",
            kind=ClaimKind.ANALYTIC,
            title="Kirchhoff spanning trees and Wheatstone bridges identify zero current shares",
            statement="Sentence case with proper nouns stays clean despite >74 chars? Wait: check length.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Core Results",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="L-03",
            kind=ClaimKind.ANALYTIC,
            title="Kirchhoff spanning trees and Wheatstone bridges find zero shares",
            statement="Short sentence-case title with proper nouns and 'and' must NOT be flagged.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Core Results",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="L-04",
            kind=ClaimKind.ANALYTIC,
            title="Prove no large tileable LIL-free 2D lattice exists",
            statement="Imperative meta-verb opening must be flagged.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Core Results",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
        ClaimNode(
            id="A-01",
            kind=ClaimKind.ANALYTIC,
            title="Obsolete Long Archived Title With Many Capitalized Words and Bundles Exceeding Seventy Four Characters",
            statement="Archived node is ignored by active title readability checks.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Replaced by C-01.",
            cluster="Retired",
            artifacts=[ArtifactRef(file="notes.tex")],
        ),
    ]
    for node in nodes:
        eng.upsert_node(node, actor="agent")

    for edge in (
        KnowledgeEdge(
            source="L-02",
            target="L-01",
            kind=EdgeKind.DERIVED_FROM,
            note=(
                "Classifies vanishing versus fractional current-pattern shares via "
                "2-connected blocks and Kirchhoff spanning-tree polynomials."
            ),
        ),
        KnowledgeEdge(
            source="L-03",
            target="L-02",
            kind=EdgeKind.DERIVED_FROM,
            note="Uses L-02 bound. Also repeats the derivation.",
        ),
        KnowledgeEdge(
            source="C-01",
            target="L-03",
            kind=EdgeKind.DERIVED_FROM,
            note="Applies Fig. 2 current-share bound.",
        ),
        KnowledgeEdge(
            source="C-01",
            target="A-01",
            kind=EdgeKind.SUPERSEDES,
            note="",
        ),
    ):
        eng.add_edge(edge)

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.long_core_title_ids == []
    assert audit.long_supporting_title_ids == ["L-02"]
    assert audit.compound_title_ids == ["L-01"]
    assert audit.meta_verb_title_ids == ["L-04"]
    assert audit.verbose_edge_notes == [
        "L-02 --derived_from--> L-01",
        "L-03 --derived_from--> L-02",
    ]

    warnings = compact_structure_warnings(audit, max_warnings=12)
    joined_warnings = "\n".join(warnings)
    assert "Supporting claim titles exceeding 74" in joined_warnings
    assert "Title-Case 'and' bundle titles" in joined_warnings
    assert "Imperative meta-verb titles" in joined_warnings
    assert "Verbose edge notes" in joined_warnings

    compact = audit_graph_compact(tmp_path, max_warnings=12)
    assert compact["long_supporting_title_ids"] == ["L-02"]
    assert compact["compound_title_ids"] == ["L-01"]
    assert compact["meta_verb_title_ids"] == ["L-04"]
    assert compact["verbose_edge_notes"] == [
        "L-02 --derived_from--> L-01",
        "L-03 --derived_from--> L-02",
    ]


@pytest.mark.unit
def test_scan_and_survey_surface_figure_files_including_latex_out(tmp_path: Path) -> None:
    """`scan_research_corpus` and `survey_research_corpus` surface `.png`/`.svg` figures,
    including compiled `.latex-out/` previews inside figure folders, without exposing `.tex`/`.pdf` noise."""
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    # 1. Standalone TikZ figure whose rendered PNG lives in `.latex-out/`
    fig1 = tmp_path / "Figures" / "fig1-overview"
    (fig1 / ".latex-out").mkdir(parents=True)
    (fig1 / "fig1-overview.tex").write_text("\\begin{tikzpicture}\\end{tikzpicture}\n", encoding="utf-8")
    (fig1 / ".latex-out" / "fig1-overview.png").write_bytes(b"\x89PNG\r\n\x1a\nfig1")
    (fig1 / ".latex-out" / "fig1-overview.pdf").write_bytes(b"%PDF-1.4\n")
    (fig1 / ".latex-out" / "noise.tex").write_text("build noise", encoding="utf-8")

    # 2. Study folder with > 8 audit/check files PLUS rendered plots (ensuring figure_files survives truncation)
    study = tmp_path / "Exploration" / "SweepStudy"
    (study / "output").mkdir(parents=True)
    (study / "README.md").write_text("# Sweep study\nSummary.\n", encoding="utf-8")
    for idx in range(10):
        (study / f"check_{idx:02d}.py").write_text("assert True\n", encoding="utf-8")
    (study / "output" / "spectrum.png").write_bytes(b"\x89PNG\r\n\x1a\nspectrum")
    (study / "output" / "spectrum.svg").write_text("<svg/>", encoding="utf-8")
    (study / "drafts").mkdir(parents=True)
    (study / "drafts" / "draft_plot.png").write_bytes(b"\x89PNG\r\n\x1a\ndraft")

    inv = scan_research_corpus(tmp_path, max_families=40)
    by_id = {f.family_id: f for f in inv.families}

    assert "figures/fig1-overview" in by_id
    fig1_fam = by_id["figures/fig1-overview"]
    assert fig1_fam.figure_files == ["Figures/fig1-overview/.latex-out/fig1-overview.png"]
    assert not any("noise.tex" in p for p in (*fig1_fam.canonical_files, *fig1_fam.supporting_files))

    assert "exploration/sweepstudy" in by_id
    study_fam = by_id["exploration/sweepstudy"]
    # Final output PNG deduplicates sibling SVG and ranks ahead of drafts/
    assert study_fam.figure_files == [
        "Exploration/SweepStudy/output/spectrum.png",
        "Exploration/SweepStudy/drafts/draft_plot.png",
    ]

    # MCP survey preserves `figure_files` even though `supporting_files` is capped at 8 check/audit files
    srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    survey = srv._tool_manager._tools["survey_research_corpus"].fn(workspace=str(tmp_path))
    survey_by_id = {f["family_id"]: f for f in survey["families"]}
    assert survey_by_id["figures/fig1-overview"]["figure_files"] == [
        "Figures/fig1-overview/.latex-out/fig1-overview.png"
    ]
    assert survey_by_id["exploration/sweepstudy"]["figure_files"] == [
        "Exploration/SweepStudy/output/spectrum.png",
        "Exploration/SweepStudy/drafts/draft_plot.png",
    ]

    # Truncated families still expose their renderable figure paths at the top level
    inv_trunc = scan_research_corpus(tmp_path, max_families=1)
    assert inv_trunc.truncated_families >= 1
    assert "Figures/fig1-overview/.latex-out/fig1-overview.png" in inv_trunc.truncated_figure_files


@pytest.mark.unit
def test_audit_flags_figure_sources_without_rendered_images_and_unillustrated_workspace(
    tmp_path: Path,
) -> None:
    """Audit flags claims citing figure captions/folders without renderable figures,
    accepts standalone TikZ `.tex` figures natively, and flags >=6 unillustrated active claims."""
    from lemmata_kg.organizer import compact_structure_warnings

    (tmp_path / "notes.tex").write_text("\\section{Notes}\nMain text.\n", encoding="utf-8")
    fig_dir = tmp_path / "Figures" / "fig1-model"
    (fig_dir / ".latex-out").mkdir(parents=True)
    (fig_dir / "caption.tex").write_text("\\caption{Model schematic.}\n", encoding="utf-8")
    (fig_dir / "fig1-model.tex").write_text(
        "\\documentclass[border=0pt]{standalone}\n\\begin{document}\nHi\n\\end{document}\n",
        encoding="utf-8",
    )
    (fig_dir / ".latex-out" / "fig1-model.png").write_bytes(b"\x89PNG\r\n\x1a\nfig1")

    eng = KnowledgeGraphEngine(tmp_path)
    # 1. Citing caption.tex (not standalone) instead of the image/standalone figure -> flagged
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            title="Coupling matrix fixes pairwise interaction strength",
            statement="Main statement.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Framework",
            artifacts=[
                ArtifactRef(file="notes.tex"),
                ArtifactRef(file="Figures/fig1-model/caption.tex"),
            ],
        ),
        actor="agent",
    )

    audit1 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit1.figure_source_without_image_ids == ["C-01"]
    assert audit1.figure_source_suggestions == {
        "C-01": "Figures/fig1-model/.latex-out/fig1-model.png"
    }
    assert any(
        "Figures/fig1-model/.latex-out/fig1-model.png" in w
        for w in compact_structure_warnings(audit1)
    )

    # 2. Attaching a standalone TikZ .tex figure is accepted cleanly (rendered on the fly by map)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            title="Coupling matrix fixes pairwise interaction strength",
            statement="Main statement.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Framework",
            artifacts=[
                ArtifactRef(file="notes.tex"),
                ArtifactRef(file="Figures/fig1-model/fig1-model.tex"),
            ],
        ),
        actor="agent",
    )
    audit_tex = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit_tex.figure_source_without_image_ids == []
    assert audit_tex.attached_figure_claim_count == 1
    assert audit_tex.unillustrated_workspace_figures is False

    # 3. Attaching the rendered PNG also clears the warning
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            title="Coupling matrix fixes pairwise interaction strength",
            statement="Main statement.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Framework",
            artifacts=[
                ArtifactRef(file="notes.tex"),
                ArtifactRef(file="Figures/fig1-model/.latex-out/fig1-model.png", role="figure"),
            ],
        ),
        actor="agent",
    )
    audit2 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit2.figure_source_without_image_ids == []
    assert audit2.attached_figure_claim_count == 1
    assert audit2.unillustrated_workspace_figures is False

    # 4. Graph with >= 6 active claims, none citing Figures/, zero attached figures -> warns
    ws2 = tmp_path / "ws_zero_figs"
    ws2.mkdir()
    (ws2 / "notes.tex").write_text("Main derivation text.\n", encoding="utf-8")
    (ws2 / "Figures").mkdir()
    (ws2 / "Figures" / "overview.png").write_bytes(b"\x89PNG\r\n\x1a\noverview")
    eng2 = KnowledgeGraphEngine(ws2)
    for idx in range(1, 7):
        eng2.upsert_node(
            ClaimNode(
                id=f"C-0{idx}",
                kind=ClaimKind.ANALYTIC,
                title=f"Scaling bound {idx} constrains mode gap",
                statement=f"Statement {idx}.",
                status=EpistemicStatus.ACCEPTED,
                priority=ClaimPriority.CORE if idx <= 2 else ClaimPriority.SUPPORTING,
                cluster="Framework" if idx <= 3 else "Results",
                artifacts=[ArtifactRef(file="notes.tex")],
            ),
            actor="agent",
        )
    audit3 = analyze_knowledge_graph(ws2, include_corpus_coverage=False)
    assert audit3.figure_source_without_image_ids == []
    assert audit3.unillustrated_workspace_figures is True
    assert any("renderable figures" in w for w in compact_structure_warnings(audit3, max_warnings=12))

    # 5. Theory-only workspace with zero figures on disk -> zero false positive
    ws3 = tmp_path / "ws_theory_only"
    ws3.mkdir()
    (ws3 / "notes.tex").write_text("Pure theory note.\n", encoding="utf-8")
    eng3 = KnowledgeGraphEngine(ws3)
    for idx in range(1, 7):
        eng3.upsert_node(
            ClaimNode(
                id=f"T-0{idx}",
                kind=ClaimKind.ANALYTIC,
                title=f"Theorem {idx} constrains graph degree",
                statement=f"Statement {idx}.",
                status=EpistemicStatus.ACCEPTED,
                priority=ClaimPriority.CORE if idx <= 2 else ClaimPriority.SUPPORTING,
                cluster="Framework" if idx <= 3 else "Results",
                artifacts=[ArtifactRef(file="notes.tex")],
            ),
            actor="agent",
        )
    audit4 = analyze_knowledge_graph(ws3, include_corpus_coverage=False)
    assert audit4.unillustrated_workspace_figures is False


@pytest.mark.unit
def test_audit_flags_active_claims_with_uncaptioned_figures_and_clears_with_label_or_registry(
    tmp_path: Path,
) -> None:
    from lemmata_kg.organizer import compact_structure_warnings

    fig_a = tmp_path / "runs" / "fig_a.png"
    fig_b = tmp_path / "runs" / "fig_b.png"
    fig_c = tmp_path / "runs" / "fig_c.png"
    fig_a.parent.mkdir(parents=True, exist_ok=True)
    for fp in (fig_a, fig_b, fig_c):
        fp.write_bytes(b"\x89PNG\r\n\x1a\nfig")

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.NUMERIC,
            title="Active claim attaches figure without caption",
            statement="Takeaway sentence.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            cluster="Results",
            artifacts=[ArtifactRef(file="runs/fig_a.png", role="figure")],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-02",
            kind=ClaimKind.NUMERIC,
            title="Active claim echoes filename as figure label",
            statement="Takeaway sentence.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="Results",
            artifacts=[
                ArtifactRef(file="runs/fig_b.png", role="figure", label="fig_b.png")
            ],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-OLD",
            kind=ClaimKind.NUMERIC,
            title="Archived claim keeps legacy uncaptioned figure",
            statement="Archived takeaway.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            cluster="Archive",
            artifacts=[ArtifactRef(file="runs/fig_c.png", role="figure")],
        ),
        actor="agent",
    )

    audit1 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit1.uncaptioned_figure_claim_ids == ["C-01", "C-02"]
    warnings1 = compact_structure_warnings(audit1, max_warnings=12)
    assert any("uncaptioned" in w.lower() and "C-01" in w and "C-02" in w for w in warnings1)

    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.NUMERIC,
            title="Active claim attaches figure without caption",
            statement="Takeaway sentence.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            cluster="Results",
            artifacts=[
                ArtifactRef(
                    file="runs/fig_a.png",
                    role="figure",
                    label="X-axis: grid size L; Y-axis: runtime (ms) across 8 seeds.",
                )
            ],
        ),
        actor="agent",
    )
    fig_log = tmp_path / "lemmata" / "figures.jsonl"
    fig_log.parent.mkdir(parents=True, exist_ok=True)
    fig_log.write_text(
        json.dumps(
            {
                "fig_path": "runs/fig_b.png",
                "caption": "Survival share (% of 12 runs) across ablation controls on a 24x24 grid.",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    audit2 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit2.uncaptioned_figure_claim_ids == []
    assert not any("uncaptioned" in w.lower() for w in compact_structure_warnings(audit2, max_warnings=12))


@pytest.mark.unit
def test_audit_does_not_inherit_registry_caption_across_directories_with_same_filename(
    tmp_path: Path,
) -> None:
    fig_a = tmp_path / "runs" / "a" / "summary.png"
    fig_b = tmp_path / "runs" / "b" / "summary.png"
    for fp in (fig_a, fig_b):
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_bytes(b"\x89PNG\r\n\x1a\nfig")

    fig_log = tmp_path / "lemmata" / "figures.jsonl"
    fig_log.parent.mkdir(parents=True, exist_ok=True)
    fig_log.write_text(
        json.dumps(
            {
                "fig_path": "runs/a/summary.png",
                "caption": "Study A: survival share (% of 12 runs) on a 24x24 grid.",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-A",
            kind=ClaimKind.NUMERIC,
            title="Study A figure has a registry caption",
            statement="Study A takeaway.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            cluster="Results",
            artifacts=[ArtifactRef(file="runs/a/summary.png", role="figure")],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-B",
            kind=ClaimKind.NUMERIC,
            title="Study B figure shares only its filename",
            statement="Study B takeaway.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            cluster="Results",
            artifacts=[ArtifactRef(file="runs/b/summary.png", role="figure")],
        ),
        actor="agent",
    )

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.uncaptioned_figure_claim_ids == ["C-B"]


@pytest.mark.unit
def test_audit_iteration3_calibration_question_cycles_small_core_task_md_and_draft_wording(
    tmp_path: Path,
) -> None:
    (tmp_path / "task.md").write_text("# Problem statement\n", encoding="utf-8")
    (tmp_path / "instruction.md").write_text("# Instructions\n", encoding="utf-8")
    (tmp_path / "prompt.md").write_text("# Prompt\n", encoding="utf-8")
    note = tmp_path / "lemmata" / "notes" / "stage1.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("# Stage 1\n", encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    # 8 claims, 3 core (37.5%) -> must NOT trigger priority_inflation now (core_count <= 3)
    specs = [
        ("M-01", ClaimKind.ASSUMPTION, ClaimPriority.SUPPORTING, "Model", EpistemicStatus.DRAFT),
        ("C-01", ClaimKind.ANALYTIC, ClaimPriority.CORE, "Results", EpistemicStatus.DRAFT),
        ("C-02", ClaimKind.NUMERIC, ClaimPriority.CORE, "Results", EpistemicStatus.DRAFT),
        ("C-03", ClaimKind.NUMERIC, ClaimPriority.CORE, "Results", EpistemicStatus.DRAFT),
        ("L-01", ClaimKind.ANALYTIC, ClaimPriority.SUPPORTING, "Model", EpistemicStatus.DRAFT),
        ("L-02", ClaimKind.NUMERIC, ClaimPriority.SUPPORTING, "Model", EpistemicStatus.DRAFT),
        ("L-03", ClaimKind.NUMERIC, ClaimPriority.SUPPORTING, "Results", EpistemicStatus.DRAFT),
        ("Q-01", ClaimKind.QUESTION, ClaimPriority.SUPPORTING, "Model", EpistemicStatus.DRAFT),
    ]
    for cid, kind, prio, cluster, status in specs:
        eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=kind,
                title=f"Declarative result statement for {cid}",
                statement="Grounded draft finding.",
                status=status,
                priority=prio,
                cluster=cluster,
                artifacts=[ArtifactRef(file="lemmata/notes/stage1.md", role="lab_note")],
            ),
            actor="curator",
        )
    # L-01 (Model) --supports--> C-01 (Results), while Q-01 (Model) --depends_on--> C-01 (Results).
    # Excluding QUESTION from section-cycle analysis avoids a spurious Model <-> Results cycle.
    eng.add_edge(KnowledgeEdge(source="L-01", target="C-01", kind=EdgeKind.SUPPORTS))
    eng.add_edge(KnowledgeEdge(source="Q-01", target="C-01", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C-01", target="M-01", kind=EdgeKind.ASSUMES))
    eng.add_edge(KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C-03", target="C-02", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="L-02", target="M-01", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="L-03", target="C-02", kind=EdgeKind.DEPENDS_ON))

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    assert audit.priority_inflation is False
    assert audit.section_cycle_labels == []
    assert not any(f in audit.uncovered_families for f in ("task", "instruction", "prompt"))
    assert "C-01" in audit.epistemic_tension_ids
    assert any("Unverified draft claims in core support cone" in i for i in audit.issues)
    assert not any(i.startswith("Epistemic tension in core support cone") for i in audit.issues)

    # Boundary check: 4/8 core (50% with core_count > 3) DOES trigger priority_inflation,
    # and mixed severe + draft epistemic tension distinguishes severe vs draft IDs
    (tmp_path / "docs").mkdir(exist_ok=True)
    (tmp_path / "docs" / "task.md").write_text("# Subdir task notes\n", encoding="utf-8")
    l03 = eng.get_node("L-03")
    c02 = eng.get_node("C-02")
    assert l03 is not None and c02 is not None
    eng.upsert_node(l03.model_copy(update={"priority": ClaimPriority.CORE}), actor="user")
    eng.upsert_node(c02.model_copy(update={"status": EpistemicStatus.STALE}), actor="user")
    audit2 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    assert audit2.priority_inflation is True
    assert any("stale/refuted/quarantined=C-02" in i and "unverified draft=" in i for i in audit2.issues)
    assert any("docs/task" in f or f == "task" for f in audit2.uncovered_families)


@pytest.mark.unit
def test_corpus_family_coverage_does_not_leak_across_sibling_script_families(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "simulation_alpha.py").write_text("def sim(): return 1\n", encoding="utf-8")
    (scripts / "verify_gamma.py").write_text("assert True\n", encoding="utf-8")
    subpkg = scripts / "subpkg"
    subpkg.mkdir()
    (subpkg / "helper_sweep.py").write_text("def run(): return 2\n", encoding="utf-8")

    notebooks = tmp_path / "notebooks"
    notebooks.mkdir()
    (notebooks / "tiny.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (notebooks / "floquet_sweep_analysis.py").write_text("def floquet(): return 3\n", encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-SIM",
            kind=ClaimKind.NUMERIC,
            title="Alpha simulation baseline",
            statement="Verified simulation alpha.",
            priority=ClaimPriority.CORE,
            artifacts=[
                ArtifactRef(file="scripts/simulation_alpha.py"),
                ArtifactRef(file="scripts/subpkg"),
                ArtifactRef(file="notebooks/tiny.png"),
            ],
        ),
        actor="user",
    )
    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    # Covering one family inside scripts/, or citing scripts/subpkg dir, must NOT mark scripts/verification covered
    assert "scripts/simulation" in audit.covered_families
    assert "scripts/verification" in audit.uncovered_families
    # Citing an excluded figure_bundle sibling inside notebooks/ must NOT mark notebooks/simulation covered
    assert any(f.startswith("notebooks/") for f in audit.uncovered_families)

    # Citing a nested subdirectory belonging to a family (scanned subdir or data-only subdir) DOES cover it
    analysis = tmp_path / "analysis"
    (analysis / "nested").mkdir(parents=True)
    (analysis / "outputs").mkdir(parents=True)
    (analysis / "main.tex").write_text("\\section{Intro}\n", encoding="utf-8")
    (analysis / "nested" / "sub.md").write_text("# Sub\n", encoding="utf-8")
    (analysis / "outputs" / "res.npz").write_bytes(b"npz")
    eng.upsert_node(
        ClaimNode(
            id="C-ANA-SUB",
            kind=ClaimKind.ANALYTIC,
            title="Nested analysis note",
            statement="Summarizes nested analysis.",
            artifacts=[ArtifactRef(file="analysis/nested")],
        ),
        actor="user",
    )
    audit_nested = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    assert "analysis" in audit_nested.covered_families

    eng.upsert_node(
        ClaimNode(
            id="C-ANA-SUB",
            kind=ClaimKind.ANALYTIC,
            title="Analysis output data",
            statement="Summarizes outputs directory.",
            artifacts=[ArtifactRef(file="analysis/outputs")],
        ),
        actor="user",
    )
    audit_outputs = analyze_knowledge_graph(tmp_path, include_corpus_coverage=True)
    assert "analysis" in audit_outputs.covered_families


@pytest.mark.unit
def test_corpus_files_dir_tracks_by_default_and_honors_excluded_family_prefixes(tmp_path: Path) -> None:
    ws = tmp_path / "ws_files"
    (ws / "files" / "sub").mkdir(parents=True)
    (ws / "files" / "sub" / "known.txt").write_text("1 2 3\n", encoding="utf-8")
    (ws / "files" / "spec.pdf").write_bytes(b"%PDF-1.4\n")
    (ws / "scripts").mkdir()
    (ws / "scripts" / "solver.py").write_text("def run(): return 1\n", encoding="utf-8")
    KnowledgeGraphEngine(ws)

    audit_default = analyze_knowledge_graph(ws, include_corpus_coverage=True)
    assert "files" in audit_default.uncovered_families
    assert any(f.startswith("scripts/") for f in audit_default.uncovered_families)

    audit_excluded = analyze_knowledge_graph(
        ws, include_corpus_coverage=True, excluded_family_prefixes=("files/",)
    )
    assert "files" not in audit_excluded.uncovered_families
    assert any(f.startswith("scripts/") for f in audit_excluded.uncovered_families)


@pytest.mark.unit
def test_pr13_conservative_presentation_validators_number_soup_shorthand_and_dup_caption(
    tmp_path: Path,
) -> None:
    from lemmata_core import ConventionLock, save_conventions
    from lemmata_kg.organizer import compact_structure_warnings

    ws = tmp_path / "ws_pres"
    (ws / "scripts").mkdir(parents=True)
    (ws / "scripts" / "calc.py").write_text("x = 1\n", encoding="utf-8")
    (ws / "figs").mkdir(parents=True)
    (ws / "figs" / "plot.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    save_conventions(
        ConventionLock(labels={"ZXCV": "Project-defined control metric"}),
        ws / "lemmata" / "conventions.yaml",
    )

    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(
        ClaimNode(
            id="UP-01",
            kind=ClaimKind.ASSUMPTION,
            title="Quasi-weighted energy ratio sets baseline",
            summary="The quasi-weighted energy ratio (QWER) captures the core bound at 0.421500.",
            statement=(
                "We define the quasi-weighted energy ratio (QWER) and verify DMRG convergence "
                "using the project-defined ZXCV metric to 0.421501 versus 0.421502.\n\n"
                "| cutoff | value |\n|---|---|\n| 10 | 0.4310200100 |\n| 20 | 0.4241100200 |\n"
                "| 30 | 0.4220500300 |\n| 40 | 0.4216200400 |\n| 50 | 0.4215100500 |\n"
            ),
            priority=ClaimPriority.CORE,
            artifacts=[
                ArtifactRef(file="scripts/calc.py", role="script"),
                ArtifactRef(
                    file="figs/plot.png",
                    role="figure",
                    label="Spectral gap versus Hilbert-space cutoff for bare and dressed bases.",
                ),
            ],
        ),
        actor="user",
    )
    eng.upsert_node(
        ClaimNode(
            id="DOWN-OK",
            kind=ClaimKind.NUMERIC,
            title="Downstream sweep confirms QWER scaling",
            summary=r"24-run sweep maps $|\chi_{01}/2\pi|$ from $0.16$ to $7.36\,\text{MHz}$ across $\Delta_{qr} \in [0.9, 2.4]\,\text{GHz}$.",
            statement=(
                "Using QWER from the baseline model [@blais_2021] and \\cite{koch_charge_2007}, "
                "PSD and CPMG stay clean alongside `$HOME/calc` and `$x$` with `raw_ok_key` "
                "and arXiv:2401.12345."
            ),
            artifacts=[ArtifactRef(file="scripts/calc.py", role="script")],
        ),
        actor="user",
    )
    eng.add_edge(KnowledgeEdge(source="DOWN-OK", target="UP-01", kind=EdgeKind.DEPENDS_ON), actor="user")

    dup_summary = "Exact diagonalization converges monotonically across the truncation ladder."
    eng.upsert_node(
        ClaimNode(
            id="BAD-01",
            kind=ClaimKind.NUMERIC,
            title="Dense ladder claim with bad prose",
            summary=dup_summary,
            statement=(
                "### Results\n"
                "Iteration goes from 0.4310200100 through 0.4241100200, 0.4220500300, "
                "0.4216200400, 0.4215100500, and 0.4215010600 with raw_gap_val when PLMN isolated."
            ),
            artifacts=[
                ArtifactRef(file="scripts/calc.py", role="script"),
                ArtifactRef(file="figs/plot.png", role="figure", label=dup_summary),
            ],
        ),
        actor="user",
    )

    audit = analyze_knowledge_graph(ws, include_corpus_coverage=False)
    assert audit.dense_numeric_statement_ids == ["BAD-01"]
    assert audit.undefined_shorthand_claim_ids == ["BAD-01"]
    assert audit.duplicate_caption_claim_ids == ["BAD-01"]
    assert "UP-01" not in audit.dense_numeric_statement_ids
    assert "UP-01" not in audit.undefined_shorthand_claim_ids
    assert "DOWN-OK" not in audit.undefined_shorthand_claim_ids

    warns = compact_structure_warnings(audit, max_warnings=12)
    assert any("Dense inline numeric prose" in w for w in warns)
    assert any("Unexplained local shorthand" in w for w in warns)
    assert any("duplicates summary verbatim" in w for w in warns)


@pytest.mark.unit
def test_organizer_skips_third_party_python_venv_and_dist_info_dirs(tmp_path: Path) -> None:
    from lemmata_kg.organizer import _workspace_has_renderable_figures, scan_research_corpus

    only_venv = tmp_path / "only_venv"
    for bad in (
        only_venv / "scratch" / "venv" / "lib" / "site-packages" / "scipy" / "dots.png",
        only_venv / "scratch" / "pydeps" / "scipy" / "dots.png",
        only_venv / "scratch" / "dist-packages" / "pkg" / "icon.png",
        only_venv / "scratch" / "myvenv" / "share" / "icon.png",
    ):
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_bytes(b"png")
    (only_venv / "scratch" / "pydeps" / "scipy-1.14.0.dist-info").mkdir(parents=True)
    (only_venv / "scratch" / "myvenv" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")

    assert _workspace_has_renderable_figures(only_venv) is False

    (only_venv / "figs").mkdir()
    (only_venv / "figs" / "main.png").write_bytes(b"png")
    assert _workspace_has_renderable_figures(only_venv) is True

    survey = scan_research_corpus(only_venv)
    all_files = [
        f
        for fam in survey.families
        for f in (fam.canonical_files + fam.supporting_files + fam.superseded_files)
    ]
    assert "figs/main.png" in all_files
    assert all("dots.png" not in f and "icon.png" not in f for f in all_files)

