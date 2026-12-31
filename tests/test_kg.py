"""Offline unit tests for Stage 2 Living Logical Knowledge Graph (`lemmata-kg`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    KnowledgeGraphAdapter,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    MarkdownClaimStore,
    parse_claim_markdown,
    render_claim_markdown,
)


@pytest.mark.unit
def test_markdown_round_trip_and_horizontal_rule_in_body() -> None:
    node = ClaimNode(
        id="C01",
        kind=ClaimKind.NUMERIC,
        title="Fluxonium sweet-spot dephasing",
        statement=(
            "At half-flux $\\Phi_{\\mathrm{ext}} = 0.5\\,\\Phi_0$, first-order flux noise vanishes.\n\n"
            "---\n\n"
            "Second-order curvature dominates $T_\\phi$."
        ),
        status=EpistemicStatus.ACCEPTED,
        regime={"E_J_GHz": 4.0, "E_C_GHz": 1.0, "E_L_GHz": 0.5},
        artifacts=[
            ArtifactRef(
                file="paper/main.tex",
                line_start=42,
                line_end=55,
                run_id="run-001",
                logic_hash="abc123def456",
            )
        ],
        tags=["fluxonium", "coherence"],
        conventions_sha256="conv-sha-1",
        layout_x=125.5,
        layout_y=-40.0,
        cluster="coherence",
        color="#3b82f6",
        pinned_layout=True,
    )
    edges = [
        KnowledgeEdge(
            source="C01",
            target="A01",
            kind=EdgeKind.ASSUMES,
            valence=1.0,
            note="Assumes 1/f flux noise spectrum",
        )
    ]

    rendered = render_claim_markdown(node, edges)
    parsed_node, parsed_edges = parse_claim_markdown(rendered)

    assert parsed_node.id == node.id
    assert parsed_node.kind == node.kind
    assert parsed_node.title == node.title
    assert parsed_node.statement == node.statement
    assert parsed_node.status == node.status
    assert parsed_node.regime == node.regime
    assert parsed_node.artifacts == node.artifacts
    # New writes omit retired `tags` metadata while legacy reads remain compatible
    assert parsed_node.tags == []
    assert "tags:" not in rendered
    assert parsed_node.conventions_sha256 == node.conventions_sha256
    assert parsed_node.layout_x == node.layout_x
    assert parsed_node.layout_y == node.layout_y
    assert parsed_node.cluster == node.cluster
    assert parsed_node.color == node.color
    assert parsed_node.pinned_layout is True
    assert parsed_node.semantic_sha256() == node.semantic_sha256()
    assert parsed_edges == edges

    # Legacy Markdown containing `tags:` and edge `valence:` still parses cleanly
    legacy_with_tags = rendered.replace(
        "edges:\n", "tags:\n- fluxonium\n- coherence\nedges:\n"
    ).replace(
        "  note: Assumes 1/f flux noise spectrum\n",
        "  valence: 0.75\n  note: Assumes 1/f flux noise spectrum\n",
    )
    leg_node, leg_edges = parse_claim_markdown(legacy_with_tags)
    assert leg_node.tags == ["fluxonium", "coherence"]
    assert leg_edges[0].valence == pytest.approx(0.75)


@pytest.mark.unit
def test_claim_id_rejects_path_traversal(tmp_path: Path) -> None:
    store = MarkdownClaimStore(tmp_path)
    with pytest.raises(ValueError):
        store.claim_path("../escape")
    with pytest.raises(ValueError):
        store.claim_path("dir/nested")


@pytest.mark.unit
def test_event_log_hash_chain_and_tamper_detection(tmp_path: Path) -> None:
    store = MarkdownClaimStore(tmp_path)
    assert store.verify_chain().valid is True

    store.append_event("upsert_node", "agent", {"claim_id": "A01"})
    store.append_event("add_edge", "agent", {"source": "C01", "target": "A01"})
    store.append_event("propagate_staleness", "agent", {"trigger_id": "A01"})

    ok = store.verify_chain()
    assert ok.valid is True
    assert ok.event_count == 3
    assert ok.errors == []

    # Tamper with event 2 payload without updating its hash -> MUST detect tamper!
    raw = store.events_path.read_text(encoding="utf-8")
    tampered = raw.replace('"target":"A01"', '"target":"A99"')
    store.events_path.write_text(tampered, encoding="utf-8")

    bad = store.verify_chain()
    assert bad.valid is False
    assert any("tamper" in err.lower() for err in bad.errors)

    # Also verify corrupted JSON detection
    store.events_path.write_text(raw + "{not valid json\n", encoding="utf-8")
    corrupt = store.verify_chain()
    assert corrupt.valid is False
    assert any("corrupted" in err.lower() for err in corrupt.errors)


@pytest.mark.unit
def test_sqlite_disposable_index_rebuilds_from_markdown(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    assert isinstance(engine, KnowledgeGraphAdapter)

    engine.upsert_node(
        ClaimNode(
            id="A01", kind=ClaimKind.ASSUMPTION, title="RWA", statement="Rotating-wave approx"
        )
    )
    engine.upsert_node(
        ClaimNode(
            id="C01", kind=ClaimKind.NUMERIC, title="Chi formula", statement="Dispersive shift"
        )
    )
    engine.add_edge(KnowledgeEdge(source="C01", target="A01", kind=EdgeKind.ASSUMES))

    # Wipe the disposable SQLite database completely (plus WAL sidecars)
    for db_file in engine.db_path.parent.glob("kg.sqlite*"):
        db_file.unlink()
    assert not engine.db_path.exists()

    rebuilt_count = engine.rebuild_index()
    assert rebuilt_count == 2
    claim_pair = engine.get_claim("C01")
    assert claim_pair is not None
    node, edges = claim_pair
    assert node.title == "Chi formula"
    assert len(edges) == 1
    assert edges[0].target == "A01"


@pytest.mark.unit
def test_visual_edit_isolation_triggers_zero_staleness(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    a1 = engine.upsert_node(
        ClaimNode(
            id="A01",
            kind=ClaimKind.ASSUMPTION,
            title="Low-flux limit",
            statement="Valid for phi_ext near 0.",
            status=EpistemicStatus.ACCEPTED,
            layout_x=0.0,
            layout_y=0.0,
            color="#64748b",
            cluster="assumptions",
        )
    )
    engine.upsert_node(
        ClaimNode(
            id="C01",
            kind=ClaimKind.NUMERIC,
            title="Transition frequency",
            statement="f_01 = 4.2 GHz.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.add_edge(KnowledgeEdge(source="C01", target="A01", kind=EdgeKind.ASSUMES))

    hash_before = a1.semantic_sha256()

    # Visual-only edit via dedicated helper
    moved = engine.update_visual_layout(
        "A01",
        layout_x=420.0,
        layout_y=310.0,
        cluster="moved-cluster",
        color="#ef4444",
        pinned_layout=True,
    )
    assert moved.semantic_sha256() == hash_before
    c1 = engine.get_node("C01")
    assert c1 is not None
    assert c1.status == EpistemicStatus.ACCEPTED

    # Visual-only edit via full upsert_node
    moved_again = moved.model_copy(update={"layout_x": 999.0, "color": "#22c55e"})
    saved_again = engine.upsert_node(moved_again)
    assert saved_again.semantic_sha256() == hash_before
    c1_after = engine.get_node("C01")
    assert c1_after is not None
    assert c1_after.status == EpistemicStatus.ACCEPTED

    # Semantic edit DOES change semantic_sha256 and derives direct staleness on C01 without rewriting C01.md
    c1_before = engine.store.claim_path("C01").read_bytes()
    semantic_edit = saved_again.model_copy(
        update={"statement": "Updated validity: phi_ext near 0.5."}
    )
    saved_semantic = engine.upsert_node(semantic_edit)
    assert saved_semantic.semantic_sha256() != hash_before
    c1_after = engine.get_node("C01")
    assert c1_after is not None
    assert c1_after.status == EpistemicStatus.ACCEPTED
    assert engine.store.claim_path("C01").read_bytes() == c1_before
    c1_stale = engine.get_claim_staleness("C01")
    assert c1_stale.level == "direct"
    assert c1_stale.severity == "soft"


@pytest.mark.unit
def test_cycle_safe_staleness_refutation_blast_radius_and_manuscript_files(
    tmp_path: Path,
) -> None:
    engine = KnowledgeGraphEngine(tmp_path)

    # Build a graph with all propagation edge kinds + a deliberate cycle (L1 <-> L2)
    engine.upsert_node(
        ClaimNode(
            id="A01",
            kind=ClaimKind.ASSUMPTION,
            title="Harmonic cutoff N=40",
            status=EpistemicStatus.ACCEPTED,
            conventions_sha256="conv-v1",
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="E01",
            kind=ClaimKind.NUMERIC,
            title="Sweep run 01",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(run_id="run-1", logic_hash="logic-v1")],
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="L01",
            kind=ClaimKind.ANALYTIC,
            title="Dressed spectrum lemma",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="L02",
            kind=ClaimKind.ANALYTIC,
            title="Mutual consistency lemma",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="C01",
            kind=ClaimKind.NUMERIC,
            title="Main chi shift claim",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="paper/main.tex", line_start=88)],
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="F01",
            kind=ClaimKind.NUMERIC,
            title="Figure 1 spectrum",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="paper/figs/spectrum.pdf")],
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="X01",
            kind=ClaimKind.NUMERIC,
            title="Unrelated readout claim",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="E_REF",
            kind=ClaimKind.NUMERIC,
            title="N=100 convergence test failed N=40",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )

    engine.add_edge(KnowledgeEdge(source="L01", target="A01", kind=EdgeKind.ASSUMES))
    engine.add_edge(KnowledgeEdge(source="E01", target="L01", kind=EdgeKind.SUPPORTS))
    # Deliberate cycle between L01 and L02
    engine.add_edge(KnowledgeEdge(source="L02", target="L01", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="L01", target="L02", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C01", target="L02", kind=EdgeKind.DERIVED_FROM))
    engine.add_edge(KnowledgeEdge(source="F01", target="C01", kind=EdgeKind.VISUALIZES))

    # Refute A01 -> cycle-safe BFS should reach L01 -> L02 -> C01 -> F01, leaving X01 fresh
    report = engine.refute_claim("A01", reason="Fails convergence at N=100", evidence_id="E_REF")
    assert report.refuted_id == "A01"
    assert report.severity == "hard"
    assert report.directly_affected == ["L01"]
    assert report.indirectly_affected == ["C01", "F01", "L02"]
    assert report.transitively_affected == ["C01", "F01", "L01", "L02"]
    assert report.affected_manuscript_files == ["paper/figs/spectrum.pdf", "paper/main.tex"]
    assert len(report.bottleneck_assumptions) >= 1
    assert report.bottleneck_assumptions[0].claim_id == "A01"
    assert report.bottleneck_assumptions[0].downstream_count == 4

    assert engine.get_node("A01").status == EpistemicStatus.REFUTED  # type: ignore[union-attr]
    smap = engine.get_staleness_map()
    assert smap["L01"].level == "direct"
    assert smap["L01"].severity == "hard"
    for cid in ("L02", "C01", "F01"):
        assert smap[cid].level == "indirect"
        assert smap[cid].severity == "hard"
        assert smap[cid].waiting_on == ["L01"]
    for cid in ("L01", "L02", "C01", "F01"):
        assert engine.get_node(cid).status == EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert smap["X01"].level == "fresh"

    # Confirming 1-hop checkpoint L01 clears L01 and its indirect descendants L02, C01, F01.
    accept_res = engine.accept_claim("L01", actor="researcher")
    assert accept_res["confirmed_staleness"] is True
    assert accept_res["cleared_indirect"] == ["C01", "F01", "L02"]

    # Soft `supports` edges must NOT propagate staleness (prevents corroboration ping-pong cycles).
    soft_logic_reports = engine.flag_logic_hash_change("logic-v1", "logic-v2")
    assert len(soft_logic_reports) == 1
    assert soft_logic_reports[0].trigger_id == "E01"
    assert soft_logic_reports[0].transitively_affected == []
    assert engine.get_claim_staleness("L01").level == "fresh"

    # Hard dependency edge (`L01 --derived_from--> E01`) DOES propagate logic_hash staleness.
    engine.accept_claim("E01", actor="researcher")
    engine.add_edge(KnowledgeEdge(source="L01", target="E01", kind=EdgeKind.DERIVED_FROM))
    logic_reports = engine.flag_logic_hash_change("logic-v1", "logic-v2")
    assert len(logic_reports) == 1
    assert logic_reports[0].trigger_id == "E01"
    assert logic_reports[0].directly_affected == ["L01"]
    assert set(logic_reports[0].transitively_affected) == {"L01", "L02", "C01", "F01"}
    assert engine.get_claim_staleness("L01").level == "direct"
    assert engine.get_claim_staleness("C01").level == "indirect"

    # Verify conventions_sha256 drift check
    engine.upsert_node(
        ClaimNode(
            id="C_CONV",
            kind=ClaimKind.NUMERIC,
            title="Conventions-pinned claim",
            status=EpistemicStatus.ACCEPTED,
            conventions_sha256="conv-old",
        ),
        actor="human",
    )
    conv_reports = engine.flag_conventions_change("conv-new")
    assert any(r.trigger_id == "C_CONV" for r in conv_reports)
    assert engine.get_node("C_CONV").status == EpistemicStatus.STALE  # type: ignore[union-attr]


@pytest.mark.unit
def test_slice_cone_excludes_clutter_and_respects_include_evidence(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    for cid, kind in (
        ("A01", ClaimKind.ASSUMPTION),
        ("L01", ClaimKind.ANALYTIC),
        ("E01", ClaimKind.NUMERIC),
        ("C01", ClaimKind.NUMERIC),
        ("F01", ClaimKind.NUMERIC),
        ("CLUTTER_1", ClaimKind.NUMERIC),
        ("CLUTTER_2", ClaimKind.ASSUMPTION),
    ):
        engine.upsert_node(ClaimNode(id=cid, kind=kind, title=cid))

    engine.add_edge(KnowledgeEdge(source="L01", target="A01", kind=EdgeKind.ASSUMES))
    engine.add_edge(KnowledgeEdge(source="E01", target="L01", kind=EdgeKind.SUPPORTS))
    engine.add_edge(KnowledgeEdge(source="C01", target="L01", kind=EdgeKind.DERIVED_FROM))
    engine.add_edge(KnowledgeEdge(source="F01", target="C01", kind=EdgeKind.VISUALIZES))
    engine.add_edge(KnowledgeEdge(source="CLUTTER_1", target="CLUTTER_2", kind=EdgeKind.DEPENDS_ON))

    cone_with_ev = engine.slice_cone("F01", include_evidence=True)
    assert {n.id for n in cone_with_ev.nodes} == {"A01", "L01", "E01", "C01", "F01"}
    assert "CLUTTER_1" not in {n.id for n in cone_with_ev.nodes}

    cone_no_ev = engine.slice_cone("F01", include_evidence=False)
    assert {n.id for n in cone_no_ev.nodes} == {"A01", "L01", "C01", "F01"}
    assert "E01" not in {n.id for n in cone_no_ev.nodes}


@pytest.mark.unit
def test_knowledge_pr_propose_diff_non_mutating_then_apply(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C01",
            kind=ClaimKind.NUMERIC,
            title="Duplicate claim A",
            statement="Statement A.",
            status=EpistemicStatus.ACCEPTED,
            cluster="old",
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="C02",
            kind=ClaimKind.NUMERIC,
            title="Duplicate claim B",
            statement="Statement B.",
            status=EpistemicStatus.ACCEPTED,
            cluster="old",
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="C03",
            kind=ClaimKind.NUMERIC,
            title="Downstream claim",
            statement="Uses C01.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.add_edge(KnowledgeEdge(source="C03", target="C01", kind=EdgeKind.DEPENDS_ON))

    c01_before = engine.store.read_raw_markdown("C01")
    c02_before = engine.store.read_raw_markdown("C02")

    proposal = engine.propose_refactor(
        title="Merge duplicate claims C01 and C02",
        rationale="Both measure the same fluxonium transition.",
        operations=[
            {
                "op": "merge",
                "source_ids": ["C01", "C02"],
                "target_id": "C_MERGED",
                "title": "Unified fluxonium transition",
                "statement": "Combined verified measurement.",
            },
            {
                "op": "recluster",
                "node_ids": ["C_MERGED", "C03"],
                "cluster": "spectrum",
                "color": "#10b981",
            },
        ],
    )

    assert proposal.proposal_id.startswith("kpr-")
    assert "C_MERGED" in proposal.affected_nodes
    assert "a/lemmata/claims/C01.md" in proposal.unified_diff
    assert "b/lemmata/claims/C_MERGED.md" in proposal.unified_diff
    assert "+status: superseded" in proposal.unified_diff

    # Canonical files MUST remain untouched before apply_proposal()!
    assert engine.get_node("C_MERGED") is None
    assert engine.store.read_raw_markdown("C01") == c01_before
    assert engine.store.read_raw_markdown("C02") == c02_before

    # Apply the proposal explicitly
    applied = engine.apply_proposal(proposal.proposal_id, actor="researcher")
    assert "C_MERGED" in applied
    merged = engine.get_node("C_MERGED")
    assert merged is not None
    assert merged.cluster == "spectrum"
    assert engine.get_node("C01").status == EpistemicStatus.SUPERSEDED  # type: ignore[union-attr]
    assert engine.get_node("C02").status == EpistemicStatus.SUPERSEDED  # type: ignore[union-attr]

    # Verify C03's edge was redirected to C_MERGED
    c03_pair = engine.get_claim("C03")
    assert c03_pair is not None
    assert any(e.target == "C_MERGED" for e in c03_pair[1])

    # Pure recluster PR triggers ZERO staleness on verified claims
    engine.upsert_node(
        merged.model_copy(update={"status": EpistemicStatus.ACCEPTED}),
        actor="human",
        auto_propagate=False,
    )
    recluster_pr = engine.propose_refactor(
        title="Recluster only",
        rationale="Visual tidy-up",
        operations=[{"op": "recluster", "node_ids": ["C_MERGED"], "cluster": "final"}],
    )
    engine.apply_proposal(recluster_pr)
    assert engine.get_node("C_MERGED").status == EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert engine.verify_event_log().valid is True


@pytest.mark.unit
def test_knowledge_pr_split_and_supersede(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="A01",
            kind=ClaimKind.ASSUMPTION,
            title="Base assumption",
            statement="Valid at T < 20 mK.",
            status=EpistemicStatus.ACCEPTED,
        )
    )
    engine.upsert_node(
        ClaimNode(
            id="C10",
            kind=ClaimKind.NUMERIC,
            title="Broad claim covering two regimes",
            statement="Applies to both low-flux and half-flux.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.add_edge(KnowledgeEdge(source="C10", target="A01", kind=EdgeKind.ASSUMES))

    split_pr = engine.propose_refactor(
        title="Split C10 into regime-specific claims",
        rationale="Half-flux needs distinct perturbation order.",
        operations=[
            {
                "op": "split",
                "source_id": "C10",
                "new_nodes": [
                    {
                        "id": "C10a",
                        "title": "Low-flux regime",
                        "statement": "Perturbative expansion near 0.",
                    },
                    {
                        "id": "C10b",
                        "title": "Half-flux regime",
                        "statement": "Exact diagonalization near 0.5.",
                    },
                ],
            }
        ],
    )
    assert "b/lemmata/claims/C10a.md" in split_pr.unified_diff
    assert "b/lemmata/claims/C10b.md" in split_pr.unified_diff
    assert engine.get_node("C10a") is None

    engine.apply_proposal(split_pr)
    assert engine.get_node("C10").status == EpistemicStatus.SUPERSEDED  # type: ignore[union-attr]
    c10a = engine.get_claim("C10a")
    assert c10a is not None
    assert any(e.target == "A01" and e.kind == EdgeKind.ASSUMES for e in c10a[1])
    assert any(e.target == "C10" and e.kind == EdgeKind.SUPERSEDES for e in c10a[1])

    sup_pr = engine.propose_refactor(
        title="Supersede C10b with C10b_v2",
        rationale="Refined cutoff N=120.",
        operations=[
            {
                "op": "supersede",
                "old_id": "C10b",
                "new_id": "C10b_v2",
                "new_node": {
                    "title": "Half-flux regime (N=120)",
                    "statement": "Converged to <0.1 MHz.",
                    "status": "verified",
                },
            }
        ],
    )
    engine.apply_proposal(sup_pr)
    assert engine.get_node("C10b").status == EpistemicStatus.SUPERSEDED  # type: ignore[union-attr]
    assert engine.get_node("C10b_v2").status == EpistemicStatus.ACCEPTED  # type: ignore[union-attr]


@pytest.mark.unit
def test_curated_by_and_user_locked_round_trip_and_backward_compat(tmp_path: Path) -> None:
    # 1. Default values (curated_by=None, user_locked=False) are omitted from YAML frontmatter
    plain = ClaimNode(
        id="C_PLAIN",
        title="Plain legacy claim",
        statement="Legacy body without curator keys.",
    )
    rendered_plain = render_claim_markdown(plain)
    assert "curated_by:" not in rendered_plain
    assert "user_locked:" not in rendered_plain
    parsed_plain, _ = parse_claim_markdown(rendered_plain)
    assert parsed_plain.curated_by is None
    assert parsed_plain.user_locked is False

    # 2. Explicit values round-trip cleanly through Markdown AND SQLite engine
    locked = ClaimNode(
        id="C_CURATED",
        title="Curator claim later locked by human",
        statement="Fluxonium $f_{01} = 0.42$ GHz at half-flux.",
        curated_by="curator",
        user_locked=True,
    )
    rendered_locked = render_claim_markdown(locked)
    assert "curated_by: curator" in rendered_locked
    assert "user_locked: true" in rendered_locked

    parsed_locked, _ = parse_claim_markdown(rendered_locked)
    assert parsed_locked.curated_by == "curator"
    assert parsed_locked.user_locked is True
    assert parsed_locked.semantic_sha256() == locked.semantic_sha256()

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(locked)
    fetched = engine.get_node("C_CURATED")
    assert fetched is not None
    assert fetched.curated_by == "curator"
    assert fetched.user_locked is True

    # Wiping SQLite and rebuilding from Markdown preserves both fields
    for db_file in engine.db_path.parent.glob("kg.sqlite*"):
        db_file.unlink()
    engine.rebuild_index()
    rebuilt = engine.get_node("C_CURATED")
    assert rebuilt is not None
    assert rebuilt.curated_by == "curator"
    assert rebuilt.user_locked is True

    # Changing curated_by / user_locked does NOT change semantic_sha256 or trigger staleness
    engine.upsert_node(
        ClaimNode(
            id="C_DOWN",
            title="Downstream claim",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.add_edge(KnowledgeEdge(source="C_DOWN", target="C_CURATED", kind=EdgeKind.DEPENDS_ON))
    toggled = rebuilt.model_copy(update={"user_locked": False, "curated_by": "human"})
    assert toggled.semantic_sha256() == rebuilt.semantic_sha256()
    engine.upsert_node(toggled)
    downstream = engine.get_node("C_DOWN")
    assert downstream is not None
    assert downstream.status == EpistemicStatus.ACCEPTED


@pytest.mark.unit
def test_upsert_node_preserves_visual_layout_on_default_incoming_values(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C_VIS",
            title="Initial claim",
            statement="Initial statement.",
            layout_x=315.25,
            layout_y=-142.5,
            cluster="spectrum",
            color="#3b82f6",
            pinned_layout=True,
        )
    )

    # Upserting with default/None visual fields MUST preserve existing layout
    saved = engine.upsert_node(
        ClaimNode(
            id="C_VIS",
            title="Refined claim",
            statement="Updated statement with new sweep.",
        )
    )
    assert saved.title == "Refined claim"
    assert saved.layout_x == 315.25
    assert saved.layout_y == -142.5
    assert saved.cluster == "spectrum"
    assert saved.color == "#3b82f6"
    assert saved.pinned_layout is True

    # Explicit update_visual_layout can still modify or clear layout fields
    cleared = engine.update_visual_layout("C_VIS", cluster=None, pinned_layout=False)
    assert cleared.cluster is None
    assert cleared.pinned_layout is False
    assert cleared.layout_x == 315.25
    assert cleared.layout_y == -142.5


@pytest.mark.unit
def test_knowledge_pr_update_node_coerces_json_artifacts_and_status(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C_PR",
            title="Original claim",
            statement="Initial statement.",
            status=EpistemicStatus.DRAFT,
            layout_x=100.0,
            layout_y=200.0,
            pinned_layout=True,
        )
    )
    proposal = engine.propose_refactor(
        title="Attach figure and update text",
        rationale="New verified plot",
        operations=[
            {
                "op": "update_node",
                "node_id": "C_PR",
                "fields": {
                    "statement": "Refined statement.",
                    "status": "verified",
                    "artifacts": [{"file": "figs/spectrum.png", "run_id": "run-1"}],
                },
            }
        ],
    )
    assert "figs/spectrum.png" in proposal.unified_diff
    applied = engine.apply_proposal(proposal.proposal_id, actor="human")
    assert applied == ["C_PR"]
    node = engine.get_node("C_PR")
    assert node is not None
    assert node.status == EpistemicStatus.ACCEPTED
    assert len(node.artifacts) == 1
    assert node.artifacts[0].file == "figs/spectrum.png"
    assert node.layout_x == 100.0
    assert node.layout_y == 200.0
    assert node.pinned_layout is True


@pytest.mark.unit
def test_sqlite_schema_migrates_legacy_db_missing_curator_columns(tmp_path: Path) -> None:
    import sqlite3

    db_path = tmp_path / ".lemmata" / "kg.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE nodes (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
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

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C_MIG",
            title="Migrated claim",
            curated_by="curator",
            user_locked=True,
        )
    )
    loaded = engine.get_node("C_MIG")
    assert loaded is not None
    assert loaded.curated_by == "curator"
    assert loaded.user_locked is True


@pytest.mark.unit
def test_propose_and_apply_rebuild_sqlite_index_and_support_non_destructive_aliases(
    tmp_path: Path,
) -> None:
    """Regression: propose_refactor & apply_proposal rebuild index from Markdown and support safe aliases."""
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C_VSC",
            title="Half-flux transition frequency",
            statement="Initial estimate: $f_{01} = 0.487$ GHz at $N_{\\mathrm{cut}} = 60$.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="runs/old.h5", run_id="run-0")],
            tags=["fluxonium"],
        ),
        actor="human",
    )

    # Simulate direct human edit in VS Code (without touching `.lemmata/kg.sqlite`!)
    md_path = engine.store.claim_path("C_VSC")
    human_note = "\n\nHuman researcher note: matches cooldown #4 spectroscopy within 2 MHz.\n"
    md_path.write_text(md_path.read_text(encoding="utf-8") + human_note, encoding="utf-8")

    # Propose update using intuitive alias keys (`id`, `updates`, `append_statement`, `add_artifacts` with `path`)
    proposal = engine.propose_refactor(
        title="Append N_cut=100 convergence evidence",
        rationale="Add higher-cutoff verification without clobbering researcher notes",
        operations=[
            {
                "op": "update_node",
                "id": "C_VSC",
                "updates": {
                    "append_statement": "Confirmed at $N_{\\mathrm{cut}} = 100$: $\\Delta f_{01} < 10^{-5}$ GHz.",
                    "add_artifacts": [{"path": "runs/conv.png", "run_id": "run-1"}],
                    "add_tags": ["convergence"],
                },
            }
        ],
    )

    assert "Human researcher note: matches cooldown #4 spectroscopy" in proposal.unified_diff
    assert "-Human researcher note" not in proposal.unified_diff
    assert "+Confirmed at $N_{\\mathrm{cut}} = 100$" in proposal.unified_diff
    assert "runs/conv.png" in proposal.unified_diff

    # Canonical file must remain untouched until apply_proposal
    assert "Confirmed at $N_{\\mathrm{cut}} = 100$" not in md_path.read_text(encoding="utf-8")

    second_note = "\nFollow-up human note: keep for Fig. 1b.\n"
    md_path.write_text(md_path.read_text(encoding="utf-8") + second_note, encoding="utf-8")

    with pytest.raises(ValueError, match="outdated"):
        engine.apply_proposal(proposal.proposal_id, actor="human")
    proposal = engine.propose_refactor(proposal.title, proposal.rationale, proposal.operations)
    applied = engine.apply_proposal(proposal.proposal_id, actor="human")
    assert applied == ["C_VSC"]
    updated = engine.get_node("C_VSC")
    assert updated is not None
    assert "Human researcher note: matches cooldown #4 spectroscopy" in updated.statement
    assert "Follow-up human note: keep for Fig. 1b." in updated.statement
    assert "Confirmed at $N_{\\mathrm{cut}} = 100$" in updated.statement
    assert {a.file for a in updated.artifacts} == {"runs/old.h5", "runs/conv.png"}


@pytest.mark.unit
def test_claim_priority_round_trip_sqlite_rebuild_and_pr_update(tmp_path: Path) -> None:
    from lemmata_core import ClaimPriority, FrontierItem
    from lemmata_kg.curator import ClaimProposalDelta

    assert tuple(p.value for p in ClaimPriority) == ("core", "supporting", "archived")

    legacy_md = (
        "---\nid: C_LEG\nkind: numeric\ntitle: Legacy claim\nstatus: verified\n---\n\nBody.\n"
    )
    parsed_leg, _ = parse_claim_markdown(legacy_md)
    assert parsed_leg.priority == ClaimPriority.SUPPORTING
    assert parsed_leg.priority_rationale == ""
    assert parsed_leg.spine_order is None

    # Regression: legacy `priority: exploratory` silently normalizes to `supporting` on read
    legacy_expl_md = (
        "---\nid: C_EXPL\nkind: question\ntitle: Legacy exploratory claim\n"
        "status: proposed\npriority: exploratory\nspine_order: 2\n---\n\nBody.\n"
    )
    parsed_expl, _ = parse_claim_markdown(legacy_expl_md)
    assert parsed_expl.priority == ClaimPriority.SUPPORTING
    assert parsed_expl.spine_order == 2
    assert ClaimNode.model_validate({"id": "C_M", "title": "M", "priority": "exploratory"}).priority == ClaimPriority.SUPPORTING
    assert FrontierItem.model_validate(
        {
            "claim_id": "C_M",
            "queue": "verify",
            "kind": "numeric",
            "title": "M",
            "status": "proposed",
            "priority": "exploratory",
            "reason": "ready_core_leaf",
        }
    ).priority == ClaimPriority.SUPPORTING
    assert ClaimProposalDelta.model_validate({"id": "C_M", "title": "M", "priority": "exploratory"}).priority == ClaimPriority.SUPPORTING

    core_node = ClaimNode(
        id="C_CORE",
        title="Topological 2D LIL-free bottleneck no-go",
        statement="A LIL-free 2D lattice forces a $\\sqrt{N}$ degree bottleneck.",
        status=EpistemicStatus.ACCEPTED,
        priority=ClaimPriority.CORE,
        priority_rationale="Main-text scaling obstruction.",
    )
    rendered = render_claim_markdown(core_node)
    assert "priority: core" in rendered
    assert "spine_order:" not in rendered
    reparsed, _ = parse_claim_markdown(rendered)
    assert reparsed.priority == ClaimPriority.CORE
    assert reparsed.priority_rationale == "Main-text scaling obstruction."
    assert reparsed.spine_order is None

    # Default priority (`supporting`) is omitted on new writes for compact frontmatter
    supp_md = render_claim_markdown(ClaimNode(id="C_SUPP", title="Supporting check", statement="Body."))
    assert "priority:" not in supp_md

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(core_node)
    for db_file in engine.db_path.parent.glob("kg.sqlite*"):
        db_file.unlink()
    engine.rebuild_index()
    loaded = engine.get_node("C_CORE")
    assert loaded is not None
    assert loaded.priority == ClaimPriority.CORE

    pr = engine.propose_refactor(
        title="Demote to archived",
        rationale="Superseded by stronger bound",
        operations=[
            {
                "op": "update_node",
                "node_id": "C_CORE",
                "fields": {
                    "priority": "archived",
                    "archive_reason": "Superseded by global separator theorem.",
                },
            }
        ],
    )
    engine.apply_proposal(pr.proposal_id, actor="human")
    after = engine.get_node("C_CORE")
    assert after is not None
    assert after.priority == ClaimPriority.ARCHIVED
    assert after.priority_rationale == "Superseded by global separator theorem."
    assert after.spine_order is None


@pytest.mark.unit
def test_dismiss_proposal_and_canvas_rpc_leave_claims_untouched(tmp_path: Path) -> None:
    from lemmata_cli.view_server import dispatch_canvas_rpc

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C-DISMISS",
            kind=ClaimKind.NUMERIC,
            title="Original verified claim",
            statement="Canonical claim text stays untouched on proposal dismissal.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    before_md = engine.store.read_raw_markdown("C-DISMISS")

    prop_direct = engine.propose_refactor(
        title="Direct dismissal proposal",
        rationale="Should be discarded without modifying canonical markdown",
        operations=[
            {
                "op": "update_node",
                "node_id": "C-DISMISS",
                "fields": {"statement": "Unwanted proposed edit."},
            }
        ],
    )
    prop_direct_file = engine.proposals_dir / f"{prop_direct.proposal_id}.json"
    assert prop_direct_file.is_file()

    assert engine.dismiss_proposal(prop_direct.proposal_id, actor="human") is True
    assert not prop_direct_file.exists()
    assert engine.load_proposal(prop_direct.proposal_id) is None
    assert engine.store.read_raw_markdown("C-DISMISS") == before_md

    with pytest.raises(KeyError):
        engine.dismiss_proposal(prop_direct.proposal_id, actor="human")
    with pytest.raises(ValueError):
        engine.dismiss_proposal("../escape", actor="human")

    prop_rpc = engine.propose_refactor(
        title="Canvas dismissal proposal",
        rationale="Dismissed through view server RPC",
        operations=[
            {
                "op": "update_node",
                "node_id": "C-DISMISS",
                "fields": {"title": "Unwanted renamed title"},
            }
        ],
    )
    prop_rpc_file = engine.proposals_dir / f"{prop_rpc.proposal_id}.json"
    assert prop_rpc_file.is_file()

    rpc_res = dispatch_canvas_rpc(
        tmp_path, "kg.dismiss_proposal", {"proposal_id": prop_rpc.proposal_id}
    )
    assert rpc_res["dismissed"] is True
    assert rpc_res["proposal_id"] == prop_rpc.proposal_id
    assert isinstance(rpc_res["change_id"], str) and rpc_res["change_id"].startswith("chg-")
    assert not prop_rpc_file.exists()
    assert engine.store.read_raw_markdown("C-DISMISS") == before_md

    with pytest.raises(KeyError):
        dispatch_canvas_rpc(tmp_path, "kg.dismiss_proposal", {"proposal_id": prop_rpc.proposal_id})
    with pytest.raises(ValueError):
        dispatch_canvas_rpc(tmp_path, "kg.dismiss_proposal", {})

    dismiss_events = [
        ev for ev in engine.store.read_events() if ev.action == "dismiss_knowledge_pr"
    ]
    assert len(dismiss_events) == 2
    assert dismiss_events[0].actor == "human"
    assert dismiss_events[0].payload == {
        "proposal_id": prop_direct.proposal_id,
        "title": "Direct dismissal proposal",
    }
    assert dismiss_events[1].actor == "researcher"
    assert dismiss_events[1].payload == {
        "proposal_id": prop_rpc.proposal_id,
        "title": "Canvas dismissal proposal",
    }
    assert engine.verify_event_log().valid is True


@pytest.mark.unit
def test_automated_staleness_preserves_curator_watermarks_without_unprotecting_human_edits(
    tmp_path: Path,
) -> None:
    """Automated staleness flips preserve agent watermarks while human edits stay protected."""
    from lemmata_kg.engine import is_claim_protected, update_curator_watermarks

    engine = KnowledgeGraphEngine(tmp_path)
    c_up = engine.upsert_node(
        ClaimNode(
            id="C-UP",
            kind=ClaimKind.NUMERIC,
            title="Upstream claim",
            statement="Initial upstream value.",
            status=EpistemicStatus.DRAFT,
            conventions_sha256="conv-v1",
            artifacts=[ArtifactRef(file="solver.py", logic_hash="logic-v1")],
            curated_by="agent",
        ),
        actor="agent",
    )
    c_agent = engine.upsert_node(
        ClaimNode(
            id="C-AGENT",
            kind=ClaimKind.NUMERIC,
            title="Agent downstream claim",
            statement="Depends on C-UP.",
            status=EpistemicStatus.ACCEPTED,
            conventions_sha256="conv-v1",
            artifacts=[ArtifactRef(file="solver.py", logic_hash="logic-v1")],
            curated_by="agent",
        ),
        actor="human",
    )
    c_human = engine.upsert_node(
        ClaimNode(
            id="C-HUMAN",
            kind=ClaimKind.NUMERIC,
            title="Human-edited downstream claim",
            statement="Initial draft.",
            status=EpistemicStatus.ACCEPTED,
            conventions_sha256="conv-v1",
            artifacts=[ArtifactRef(file="solver.py", logic_hash="logic-v1")],
            curated_by="agent",
        ),
        actor="human",
    )
    engine.add_edge(KnowledgeEdge(source="C-AGENT", target="C-UP", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C-HUMAN", target="C-UP", kind=EdgeKind.DEPENDS_ON))
    update_curator_watermarks(
        tmp_path,
        updates={
            "C-UP": c_up.semantic_sha256(),
            "C-AGENT": c_agent.semantic_sha256(),
            "C-HUMAN": c_human.semantic_sha256(),
        },
        create_if_missing=True,
    )
    # Simulate an out-of-band human edit on C-HUMAN only.
    human_path = engine.store.claim_path("C-HUMAN")
    human_path.write_text(
        human_path.read_text(encoding="utf-8").replace("Initial draft.", "Human refined note."),
        encoding="utf-8",
    )
    engine.rebuild_index()

    # 1. Upstream update derives direct staleness WITHOUT rewriting C-AGENT.md / C-HUMAN.md or drifting watermarks.
    agent_before = engine.store.claim_path("C-AGENT").read_bytes()
    human_before = engine.store.claim_path("C-HUMAN").read_bytes()
    engine.upsert_node(
        engine.get_node("C-UP").model_copy(update={"statement": "Updated upstream value."}),  # type: ignore[union-attr]
        actor="agent",
    )
    assert engine.store.claim_path("C-AGENT").read_bytes() == agent_before
    assert engine.store.claim_path("C-HUMAN").read_bytes() == human_before
    assert engine.get_claim_staleness("C-AGENT").level == "direct"
    assert engine.get_claim_staleness("C-HUMAN").level == "direct"

    # 2. Trigger-level status flips (conventions/logic) preserve C-AGENT watermark while keeping C-HUMAN protected,
    #    and external reconcile derives direct staleness without rewriting downstream files.
    for trigger_mode in ("conventions", "logic", "reconcile"):
        engine.accept_claim("C-AGENT", actor="researcher")
        engine.accept_claim("C-HUMAN", actor="researcher")
        re_agent = engine.get_node("C-AGENT")
        re_human = engine.get_node("C-HUMAN")
        assert re_agent is not None and re_human is not None
        update_curator_watermarks(
            tmp_path,
            updates={"C-AGENT": re_agent.semantic_sha256()},
            create_if_missing=False,
        )
        # Verified claims are protected until invalidated to stale.
        assert is_claim_protected(re_agent, engine._read_ownership_watermarks()) == (
            True,
            "claim is accepted",
        )
        assert is_claim_protected(re_human, engine._read_ownership_watermarks())[0] is True

        if trigger_mode == "conventions":
            engine.flag_conventions_change("conv-v2", actor="curator")
            marks_now = engine._read_ownership_watermarks()
            live_agent = engine.get_node("C-AGENT")
            live_human = engine.get_node("C-HUMAN")
            assert live_agent is not None and live_agent.status == EpistemicStatus.STALE
            assert live_human is not None and live_human.status == EpistemicStatus.STALE
            assert is_claim_protected(live_agent, marks_now) == (False, "")
            assert is_claim_protected(live_human, marks_now)[0] is True
        elif trigger_mode == "logic":
            engine.flag_logic_hash_change("logic-v1", "logic-v2", actor="curator")
            marks_now = engine._read_ownership_watermarks()
            live_agent = engine.get_node("C-AGENT")
            live_human = engine.get_node("C-HUMAN")
            assert live_agent is not None and live_agent.status == EpistemicStatus.STALE
            assert live_human is not None and live_human.status == EpistemicStatus.STALE
            assert is_claim_protected(live_agent, marks_now) == (False, "")
            assert is_claim_protected(live_human, marks_now)[0] is True
        else:
            engine.reconcile_claims()  # ensure baseline exists
            up_path = engine.store.claim_path("C-UP")
            up_path.write_text(
                up_path.read_text(encoding="utf-8").replace(
                    "Updated upstream value.", "External editor change."
                ),
                encoding="utf-8",
            )
            reconciled = engine.reconcile_claims()
            assert "C-AGENT" in reconciled["stale_claim_ids"]
            assert "C-HUMAN" in reconciled["stale_claim_ids"]
            assert engine.get_claim_staleness("C-AGENT").level == "direct"
            assert engine.get_claim_staleness("C-HUMAN").level == "direct"
            assert engine.get_node("C-AGENT").status == EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
            assert engine.get_node("C-HUMAN").status == EpistemicStatus.ACCEPTED  # type: ignore[union-attr]


@pytest.mark.unit
def test_proposal_dependency_scope_ignores_unrelated_claims_across_all_ops(
    tmp_path: Path,
) -> None:
    """Non-update ops stay fresh when unrelated claims change, while structural ops catch new incoming neighbors."""
    from lemmata_cli.workbench_service import WorkbenchService

    engine = KnowledgeGraphEngine(tmp_path)
    for cid in ("C-01", "C-02", "C-03", "C-04", "C-05", "C-06", "H-02"):
        engine.upsert_node(
            ClaimNode(id=cid, title=f"Claim {cid}", statement=f"Body of {cid}."),
            actor="agent",
        )
    engine.add_edge(KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.CITES))

    pr_add_edge = engine.propose_refactor(
        "Link C-03 -> H-02",
        "Connect refutation",
        [{"op": "add_edge", "source": "C-03", "target": "H-02", "kind": "refutes"}],
    )
    pr_remove_edge = engine.propose_refactor(
        "Remove C-02 -> C-01",
        "Drop obsolete link",
        [{"op": "remove_edge", "source": "C-02", "target": "C-01", "kind": "cites"}],
    )
    pr_recluster = engine.propose_refactor(
        "Recluster C-04",
        "Group claim",
        [{"op": "recluster", "node_ids": ["C-04"], "cluster": "Operating Window"}],
    )
    pr_split = engine.propose_refactor(
        "Split C-05",
        "Separate subclaims",
        [
            {
                "op": "split",
                "source_id": "C-05",
                "new_nodes": [{"id": "C-05A", "title": "Part A", "statement": "Part A."}],
            }
        ],
    )
    pr_supersede = engine.propose_refactor(
        "Supersede C-06",
        "Replace C-06",
        [
            {
                "op": "supersede",
                "old_id": "C-06",
                "new_id": "C-06B",
                "new_node": {"title": "Improved C-06", "statement": "Better result."},
            }
        ],
    )
    pr_mixed = engine.propose_refactor(
        "Mixed update and edge",
        "Refine C-01 and link to C-03",
        [
            {"op": "update_node", "node_id": "C-01", "fields": {"title": "Refined C-01"}},
            {"op": "add_edge", "source": "C-01", "target": "C-03", "kind": "cites"},
        ],
    )

    # Create and mutate unrelated claims — none of the 6 proposals should go stale.
    engine.upsert_node(
        ClaimNode(id="S-01", title="Unrelated new claim", statement="New study."),
        actor="agent",
    )
    engine.upsert_node(
        ClaimNode(id="S-01", title="Unrelated edited claim", statement="Edited study."),
        actor="agent",
    )

    for pr in (pr_add_edge, pr_remove_edge, pr_recluster, pr_split, pr_supersede, pr_mixed):
        loaded = engine.load_proposal(pr.proposal_id)
        assert loaded is not None
        is_stale, stale_claims, stale_reason = engine.inspect_proposal_staleness(loaded)
        assert (is_stale, stale_claims, stale_reason) == (False, [], "")
        assert loaded.concurrency_conflict is False

    # Applying each proposal succeeds cleanly.
    for pr in (pr_add_edge, pr_remove_edge, pr_recluster, pr_split, pr_supersede, pr_mixed):
        engine.apply_proposal(pr.proposal_id, actor="researcher")

    assert any(
        e.source == "C-03" and e.target == "H-02" and e.kind == EdgeKind.REFUTES
        for e in engine.list_edges(node_id="C-03")
    )
    assert engine.get_node("C-04").cluster == "Operating Window"  # type: ignore[union-attr]
    assert engine.get_node("C-05A") is not None
    assert engine.get_node("C-06B") is not None

    # delete_node and merge: ignore unrelated claims, catch new incoming neighbors, and handle
    # alphabetically earlier incoming neighbors cleanly during multi-file writes.
    engine.upsert_node(ClaimNode(id="A-IN", title="Earlier neighbor", statement="Uses Z-DEL."))
    engine.upsert_node(ClaimNode(id="Z-DEL", title="Delete target", statement="To remove."))
    engine.add_edge(KnowledgeEdge(source="A-IN", target="Z-DEL", kind=EdgeKind.DEPENDS_ON))

    pr_del = engine.propose_refactor(
        "Delete Z-DEL",
        "Remove obsolete node",
        [{"op": "delete_node", "node_id": "Z-DEL"}],
    )
    engine.upsert_node(ClaimNode(id="U-UNREL", title="Unrelated", statement="No edge to Z-DEL."))
    assert engine.proposal_is_outdated(pr_del) is False

    # Adding a new incoming neighbor trips staleness and names the neighbor.
    engine.upsert_node(ClaimNode(id="N-NEW", title="New incoming", statement="Points to Z-DEL."))
    engine.add_edge(KnowledgeEdge(source="N-NEW", target="Z-DEL", kind=EdgeKind.CITES))
    stale_flag, stale_ids, stale_msg = engine.inspect_proposal_staleness(pr_del)
    assert stale_flag is True
    assert stale_ids == ["N-NEW"]
    assert "N-NEW" in stale_msg

    listed = WorkbenchService(tmp_path).list_knowledge_proposals()
    del_item = next(p for p in listed if p["proposal_id"] == pr_del.proposal_id)
    assert del_item["concurrency_conflict"] is True
    assert del_item["stale_claims"] == ["N-NEW"]
    assert "N-NEW" in del_item["stale_reason"]

    # Refreshing preview includes N-NEW and applying deletes Z-DEL + strips edges on A-IN and N-NEW.
    refreshed = engine.refresh_proposal(pr_del.proposal_id)
    assert refreshed["status"] == "refreshed"
    engine.apply_proposal(pr_del.proposal_id, actor="researcher")
    assert engine.get_node("Z-DEL") is None
    assert engine.list_edges(node_id="A-IN") == []
    assert engine.list_edges(node_id="N-NEW") == []

    # Merge with alphabetically earlier incoming neighbor and unrelated new claim.
    engine.upsert_node(ClaimNode(id="A-MIN", title="Merge neighbor", statement="Uses M-1."))
    engine.upsert_node(ClaimNode(id="M-1", title="Merge src 1", statement="Part 1."))
    engine.upsert_node(ClaimNode(id="M-2", title="Merge src 2", statement="Part 2."))
    engine.add_edge(KnowledgeEdge(source="A-MIN", target="M-1", kind=EdgeKind.DEPENDS_ON))
    pr_merge = engine.propose_refactor(
        "Merge M-1 and M-2",
        "Consolidate claims",
        [{"op": "merge", "source_ids": ["M-1", "M-2"], "target_id": "M-MERGED", "delete_sources": True}],
    )
    engine.upsert_node(ClaimNode(id="U-UNREL2", title="Unrelated 2", statement="Independent."))
    assert engine.proposal_is_outdated(pr_merge) is False
    engine.apply_proposal(pr_merge.proposal_id, actor="researcher")
    assert engine.get_node("M-MERGED") is not None
    assert engine.get_node("M-1") is None
    assert any(
        e.source == "A-MIN" and e.target == "M-MERGED"
        for e in engine.list_edges(node_id="A-MIN")
    )


@pytest.mark.unit
def test_refresh_proposal_rebases_drifted_target_and_handles_already_applied_and_unapplicable(
    tmp_path: Path,
) -> None:
    """Reproduces the Trial 3 C-03 proposal sequence: refresh rebases cleanly, and detects already_applied / unapplicable."""
    from lemmata_cli.view_server import dispatch_canvas_rpc
    from lemmata_cli.workbench_service import WorkbenchService

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id="C-03", title="Charge Sensitivity", statement="Initial C-03."))
    engine.upsert_node(ClaimNode(id="H-02", title="Negligible n_g", statement="Refuted hypothesis."))

    pr_edge = engine.propose_refactor(
        "Link C-03 refutes H-02",
        "Wire refutation edge",
        [{"op": "add_edge", "source": "C-03", "target": "H-02", "kind": "refutes"}],
    )
    pr_update = engine.propose_refactor(
        "Update C-03 Stage 3 results",
        "Add Stage 3 results",
        [{"op": "update_node", "node_id": "C-03", "fields": {"statement": "Stage 3 complete."}}],
    )

    # Creating an unrelated claim S-01 leaves pr_edge fresh.
    engine.upsert_node(ClaimNode(id="S-01", title="Floquet validation", statement="Side claim."))
    assert engine.proposal_is_outdated(pr_edge) is False

    # Approving pr_update legitimately changes C-03.md, making pr_edge stale on C-03.
    apply_res = dispatch_canvas_rpc(
        tmp_path, "kg.apply_proposal", {"proposal_id": pr_update.proposal_id}
    )
    assert "C-03" in apply_res["applied_ids"]
    assert isinstance(apply_res["change_id"], str)

    listed = WorkbenchService(tmp_path).list_knowledge_proposals()
    edge_item = next(p for p in listed if p["proposal_id"] == pr_edge.proposal_id)
    assert edge_item["concurrency_conflict"] is True
    assert edge_item["stale_claims"] == ["C-03"]
    assert "C-03" in edge_item["stale_reason"]

    # Direct apply stays strictly bound to reviewed preview_hashes.
    with pytest.raises(ValueError, match="outdated"):
        engine.apply_proposal(pr_edge.proposal_id, actor="researcher")

    # Refresh rebases pr_edge in place onto the updated C-03 without changing proposal_id.
    refresh_res = dispatch_canvas_rpc(
        tmp_path, "kg.refresh_proposal", {"proposal_id": pr_edge.proposal_id}
    )
    assert refresh_res["status"] == "refreshed"
    assert refresh_res["proposal_id"] == pr_edge.proposal_id
    assert refresh_res["proposal"]["concurrency_conflict"] is False
    assert refresh_res["proposal"]["stale_claims"] == []
    assert "Stage 3 complete." in refresh_res["proposal"]["unified_diff"] or "refutes" in refresh_res["proposal"]["unified_diff"]

    # Approving the refreshed proposal now succeeds cleanly.
    edge_apply = dispatch_canvas_rpc(
        tmp_path, "kg.apply_proposal", {"proposal_id": pr_edge.proposal_id}
    )
    assert edge_apply["applied_ids"] == ["C-03"]
    assert any(
        e.source == "C-03" and e.target == "H-02" and e.kind == EdgeKind.REFUTES
        for e in engine.list_edges(node_id="C-03")
    )

    # already_applied case: proposal whose change was already performed manually.
    pr_noop = engine.propose_refactor(
        "Retitle C-03",
        "Polish title",
        [{"op": "update_node", "node_id": "C-03", "fields": {"title": "Charge Sensitivity v2"}}],
    )
    engine.upsert_node(
        engine.get_node("C-03").model_copy(update={"title": "Charge Sensitivity v2"}),  # type: ignore[union-attr]
        actor="human",
    )
    already_res = dispatch_canvas_rpc(
        tmp_path, "kg.refresh_proposal", {"proposal_id": pr_noop.proposal_id}
    )
    assert already_res["status"] == "already_applied"
    assert engine.load_proposal(pr_noop.proposal_id) is not None

    # unapplicable case: target claim deleted before refresh.
    pr_gone = engine.propose_refactor(
        "Update S-01",
        "Expand S-01",
        [{"op": "update_node", "node_id": "S-01", "fields": {"statement": "Expanded."}}],
    )
    engine.delete_claim("S-01", actor="researcher")
    unapp_res = dispatch_canvas_rpc(
        tmp_path, "kg.refresh_proposal", {"proposal_id": pr_gone.proposal_id}
    )
    assert unapp_res["status"] == "unapplicable"
    assert "S-01" in unapp_res["reason"]


@pytest.mark.unit
def test_dismiss_and_apply_proposal_are_fully_reversible_via_change_history(
    tmp_path: Path,
) -> None:
    """Dismissing or approving a proposal can be undone cleanly, restoring claims and pending proposal JSON."""
    from lemmata_cli.view_server import dispatch_canvas_rpc
    from lemmata_cli.workbench_service import WorkbenchService

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id="C-03", title="Stage 3", statement="Original C-03."))
    engine.upsert_node(
        ClaimNode(
            id="C-04",
            title="Stage 4",
            statement="Depends on C-03.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.add_edge(KnowledgeEdge(source="C-04", target="C-03", kind=EdgeKind.DEPENDS_ON))

    pr = engine.propose_refactor(
        "Update C-03",
        "Apply Stage 3 findings",
        [{"op": "update_node", "node_id": "C-03", "fields": {"statement": "Updated C-03."}}],
    )
    prop_file = engine.proposals_dir / f"{pr.proposal_id}.json"
    raw_before = prop_file.read_text(encoding="utf-8")

    # 1. Dismiss -> revert_change restores the exact proposal file verbatim.
    dismiss_res = dispatch_canvas_rpc(
        tmp_path, "kg.dismiss_proposal", {"proposal_id": pr.proposal_id}
    )
    dismiss_chg = dismiss_res["change_id"]
    assert isinstance(dismiss_chg, str) and dismiss_chg
    assert not prop_file.exists()
    assert WorkbenchService(tmp_path).list_knowledge_proposals() == []

    # dismiss_proposal is tracked in researcher delta without leaking raw batch_effects.
    res_deltas, _ = engine.list_researcher_changes_since(0)
    dismiss_delta = next(d for d in res_deltas if d["change_id"] == dismiss_chg)
    assert dismiss_delta["action"] == "dismiss_proposal"
    assert "batch_effects" not in dismiss_delta

    dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": dismiss_chg})
    assert prop_file.is_file()
    assert prop_file.read_text(encoding="utf-8") == raw_before
    restored_list = WorkbenchService(tmp_path).list_knowledge_proposals()
    assert len(restored_list) == 1
    assert restored_list[0]["proposal_id"] == pr.proposal_id
    assert restored_list[0]["concurrency_conflict"] is False

    # Re-dismiss and test reopen_proposal helper.
    engine.dismiss_proposal(pr.proposal_id, actor="researcher")
    assert not prop_file.exists()
    engine.reopen_proposal(pr.proposal_id, actor="researcher")
    assert prop_file.read_text(encoding="utf-8") == raw_before

    # 2. Apply -> derives staleness on C-04 without rewriting C-04.md; revert_change restores C-03, fresh C-04, and proposal.
    c3_before = engine.store.read_raw_markdown("C-03")
    c4_before = engine.store.read_raw_markdown("C-04")
    apply_res = dispatch_canvas_rpc(
        tmp_path, "kg.apply_proposal", {"proposal_id": pr.proposal_id}
    )
    apply_chg = apply_res["change_id"]
    assert isinstance(apply_chg, str) and apply_chg
    assert not prop_file.exists()
    assert engine.get_node("C-03").statement == "Updated C-03."  # type: ignore[union-attr]
    assert engine.store.read_raw_markdown("C-04") == c4_before
    assert engine.get_claim_staleness("C-04").level == "direct"

    dispatch_canvas_rpc(tmp_path, "kg.revert_change", {"change_id": apply_chg})
    assert engine.store.read_raw_markdown("C-03") == c3_before
    assert engine.store.read_raw_markdown("C-04") == c4_before
    assert engine.get_claim_staleness("C-04").level == "fresh"
    assert prop_file.is_file()
    assert prop_file.read_text(encoding="utf-8") == raw_before
    re_listed = WorkbenchService(tmp_path).list_knowledge_proposals()
    assert len(re_listed) == 1
    assert re_listed[0]["proposal_id"] == pr.proposal_id
    assert re_listed[0]["concurrency_conflict"] is False


@pytest.mark.unit
def test_proposed_drafts_and_question_nodes_exempt_from_staleness_propagation(
    tmp_path: Path,
) -> None:
    """PROPOSED drafts and QUESTION nodes are not flipped stale, while traversal still reaches VERIFIED children."""
    from lemmata_kg.engine import is_claim_staleness_eligible

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(id="C-01", kind=ClaimKind.ASSUMPTION, title="Base", statement="v1", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    c_draft = engine.upsert_node(
        ClaimNode(id="C-DRAFT", kind=ClaimKind.NUMERIC, title="Uncomputed draft", statement="Planned", status=EpistemicStatus.DRAFT),
        actor="agent",
    )
    q_open = engine.upsert_node(
        ClaimNode(id="Q-01", kind=ClaimKind.QUESTION, title="Open follow-up", statement="How does kappa act?", status=EpistemicStatus.DRAFT),
        actor="agent",
    )
    c_ver = engine.upsert_node(
        ClaimNode(id="C-VER", kind=ClaimKind.NUMERIC, title="Verified downstream", statement="Measured", status=EpistemicStatus.ACCEPTED),
        actor="human",
    )
    assert is_claim_staleness_eligible(c_draft) is False
    assert is_claim_staleness_eligible(q_open) is False
    assert is_claim_staleness_eligible(c_ver) is True

    engine.add_edge(KnowledgeEdge(source="C-DRAFT", target="C-01", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="Q-01", target="C-01", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C-VER", target="C-DRAFT", kind=EdgeKind.DEPENDS_ON))

    c_ver_before = engine.store.claim_path("C-VER").read_bytes()
    c01_node = engine.get_node("C-01")
    assert c01_node is not None
    engine.upsert_node(
        c01_node.model_copy(update={"statement": "v2"}),
        actor="human",
    )
    c_draft_after = engine.get_node("C-DRAFT")
    q01_after = engine.get_node("Q-01")
    assert c_draft_after is not None and c_draft_after.status == EpistemicStatus.DRAFT
    assert q01_after is not None and q01_after.status == EpistemicStatus.DRAFT
    assert engine.get_claim_staleness("C-DRAFT").level == "fresh"
    assert engine.get_claim_staleness("Q-01").level == "fresh"
    # Causal traversal passed through C-DRAFT to derive direct staleness on C-VER without rewriting C-VER.md.
    assert engine.store.claim_path("C-VER").read_bytes() == c_ver_before
    assert engine.get_node("C-VER").status == EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert engine.get_claim_staleness("C-VER").level == "direct"


@pytest.mark.unit
def test_supports_edge_does_not_create_staleness_ping_pong_cycle(tmp_path: Path) -> None:
    """Trial 4 regression: C-04 -> C-05 --supports--> C-03 -> C-04 must never ping-pong staleness."""
    engine = KnowledgeGraphEngine(tmp_path)
    for cid in ("C-02", "C-03", "C-04", "C-05"):
        engine.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.NUMERIC,
                title=f"Stage {cid}",
                statement=f"Initial {cid}.",
                status=EpistemicStatus.ACCEPTED,
            ),
            actor="human",
        )
    engine.add_edge(KnowledgeEdge(source="C-03", target="C-02", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C-04", target="C-03", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C-05", target="C-04", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C-05", target="C-03", kind=EdgeKind.SUPPORTS))

    # Updating C-04 derives direct staleness on C-05 (hard dependent) without walking C-05 --supports--> C-03!
    engine.upsert_node(
        engine.get_node("C-04").model_copy(update={"statement": "Updated C-04."}),  # type: ignore[union-attr]
        actor="human",
    )
    assert engine.get_claim_staleness("C-05").level == "direct"
    assert engine.get_claim_staleness("C-03").level == "fresh"

    # Updating C-05 back to verified must NOT walk C-05 --supports--> C-03 -> C-04!
    engine.upsert_node(
        engine.get_node("C-05").model_copy(
            update={"statement": "Updated C-05.", "status": EpistemicStatus.ACCEPTED}
        ),  # type: ignore[union-attr]
        actor="human",
    )
    assert engine.get_claim_staleness("C-03").level == "fresh"
    assert engine.get_claim_staleness("C-04").level == "fresh"
    assert engine.get_claim_staleness("C-05").level == "fresh"


@pytest.mark.unit
def test_change_batch_defers_staleness_excludes_peers_and_avoids_false_human_edit_pr(
    tmp_path: Path,
) -> None:
    """Batch updates defer staleness to batch end, spare batch peers, and never fabricate human-edit PRs."""
    from lemmata_kg.engine import is_claim_protected, update_curator_watermarks

    engine = KnowledgeGraphEngine(tmp_path)
    for cid, status, actor in (
        ("C-02", EpistemicStatus.ACCEPTED, "human"),
        ("C-03", EpistemicStatus.ACCEPTED, "human"),
        ("C-04", EpistemicStatus.ACCEPTED, "human"),
        ("C-OUTSIDE", EpistemicStatus.ACCEPTED, "human"),
        ("C-05", EpistemicStatus.DRAFT, "agent"),
    ):
        engine.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.NUMERIC,
                title=f"Claim {cid}",
                statement=f"v1 {cid}",
                status=status,
                curated_by="agent",
            ),
            actor=actor,
        )
    engine.add_edge(KnowledgeEdge(source="C-03", target="C-02", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C-04", target="C-03", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C-OUTSIDE", target="C-04", kind=EdgeKind.DEPENDS_ON))
    engine.add_edge(KnowledgeEdge(source="C-05", target="C-04", kind=EdgeKind.DEPENDS_ON))

    # 1. Batch-updating C-02 -> C-03 -> C-04 must NOT re-stale C-03 or C-04, while staling C-OUTSIDE.
    with engine.change_batch(actor="human", action="batch_record"):
        for cid in ("C-02", "C-03", "C-04"):
            node = engine.get_node(cid)
            assert node is not None
            engine.upsert_node(
                node.model_copy(update={"statement": f"v2 {cid}", "status": EpistemicStatus.ACCEPTED}),
                actor="human",
            )
    assert engine.get_claim_staleness("C-02").level == "fresh"
    assert engine.get_claim_staleness("C-03").level == "fresh"
    assert engine.get_claim_staleness("C-04").level == "fresh"
    c_outside = engine.get_node("C-OUTSIDE")
    assert c_outside is not None and c_outside.status == EpistemicStatus.ACCEPTED
    assert engine.get_claim_staleness("C-OUTSIDE").level == "direct"
    c5_after = engine.get_node("C-05")
    assert c5_after is not None and c5_after.status == EpistemicStatus.DRAFT
    assert engine.get_claim_staleness("C-05").level == "fresh"

    # 2. Stale in-memory watermark loaded before a status-only STALE flip must NOT trigger human-edit PR,
    # while an actual human content edit MUST remain protected.
    c5 = engine.get_node("C-05")
    assert c5 is not None
    pre_flip_marks = {"C-05": c5.semantic_sha256()}
    update_curator_watermarks(tmp_path, updates=pre_flip_marks, create_if_missing=True)
    engine.mark_claim_stale("C-05", reason="Re-check", actor="researcher")
    c5_stale = engine.get_node("C-05")
    assert c5_stale is not None and c5_stale.status == EpistemicStatus.STALE
    # Disk watermark advanced AND even stale in-memory pre_flip_marks recognizes status-only STALE flip.
    assert is_claim_protected(c5_stale, engine._read_ownership_watermarks()) == (False, "")
    assert is_claim_protected(c5_stale, pre_flip_marks) == (False, "")

    # Real human content edit on C-05 MUST still be protected!
    c5_human_edited = c5_stale.model_copy(update={"statement": "Human hand-edited note."})
    assert is_claim_protected(c5_human_edited, engine._read_ownership_watermarks())[0] is True
    assert is_claim_protected(c5_human_edited, pre_flip_marks)[0] is True
