"""Unit tests for Trial 7 -> Trial 8 backend, KG, dataset browser, study, verify, and hook fixes."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import h5py
import numpy as np
import pytest
from lemmata_cli.service_knowledge import (
    _cap_takeaway_latex_safe,
    _derive_takeaway,
    _visible_text_len,
)
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ArtifactRef,
    BacktrackEntry,
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    KnowledgeEdge,
    ParameterSplit,
    RunCard,
    RunStatus,
    ToleranceCheck,
    VerificationContract,
    append_backtrack,
    save_conventions,
)
from lemmata_kg import KnowledgeGraphEngine, audit_graph_compact
from lemmata_runs import LemmataRunStore, inspect_data_file
from lemmata_verify.gate import PhysicsVerificationGate
from lemmata_verify.invariants import check_convergence_ladder

REPO_ROOT = Path(__file__).resolve().parents[1]
TRACK_RUN_SCRIPT = REPO_ROOT / "hooks" / "track_run.py"
DEMO_DIR = REPO_ROOT / "demos" / "transmon-readout-demo"


# ---------------------------------------------------------------------------
# 1. Visible-Length Takeaways & Regime Key Deduplication (service_knowledge.py)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_visible_text_len_and_zero_mid_sentence_truncation() -> None:
    # Heavy LaTeX sentence (> 240 raw chars, <= 360 visible chars) must NOT be truncated
    latex_sentence = (
        r"Although $n_g$ shifts $\omega_{01}$ by only $11.1\text{ kHz}$ at $E_J/E_C = 50$, "
        r"it sweeps the MHz-gap 3-photon $|1\rangle\leftrightarrow|6\rangle$ ionization threshold "
        r"at $7.0\text{ GHz}$ from above $\bar{n} = 80$ at $n_g = 0$ down to $\bar{n} = 3.75$ "
        r"near $n_g = 0.40$ ($5.2\%$ of $n_{\mathrm{crit}}$)."
    )
    assert len(latex_sentence) > 280
    assert _visible_text_len(latex_sentence) < 240
    got = _derive_takeaway(latex_sentence + "\n\nSecond paragraph with technical details.")
    assert got == latex_sentence
    assert not got.endswith("…")

    # Single dense thesis sentence (between 360 and 480 visible chars) is preserved intact
    dense_one_sentence = (
        "Full coupled exact diagonalization across offset charge certifies a primary operating "
        "band across the upper window (tested at the interior point with low dressing up to "
        "twenty-seven photons and sustained breakdown delayed past forty photons) alongside a "
        "filtered secondary band at lower detuning (tested at the secondary interior point with "
        "low dressing up to five photons and strict onset above sixteen photons)."
    )
    assert 360 < _visible_text_len(dense_one_sentence) <= 480
    got_dense = _derive_takeaway(dense_one_sentence)
    assert got_dense == dense_one_sentence
    assert not got_dense.endswith("…")

    # Multi-sentence paragraph exceeding 360 visible chars truncates at a clean sentence boundary
    multi = (
        "First concise result establishes the exact scaling law across the primary window. "
        "Second sentence confirms agreement with independent exact diagonalization to four digits. "
        + ("Extra follow-up elaboration sentence covering secondary parameter regimes. " * 6)
    )
    got_multi = _derive_takeaway(multi)
    assert got_multi.endswith("four digits.")
    assert not got_multi.endswith("…")

    # Run-on sentence exceeding 480 visible chars falls back cleanly with balanced LaTeX
    run_on = (
        "Long run-on technical clause "
        + ("with $E_{\\mathrm{eff}} = 1.23\\text{ GHz}$ and continuous wording " * 12)
    )
    got_run_on = _cap_takeaway_latex_safe(run_on)
    assert got_run_on.endswith("…")
    assert got_run_on.count("$") % 2 == 0
    assert _visible_text_len(got_run_on) <= 360


@pytest.mark.unit
def test_merge_linked_run_regime_deduplicates_case_unit_and_base_aliases(tmp_path: Path) -> None:
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-regime-1",
            name="coupled_scan",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(
                physical={
                    "ec_ghz": 0.28,
                    "ej_ghz": 14.0,
                    "ej_over_ec": 50,
                    "g_ghz": 0.1,
                    "g_ch_ghz": 0.091929,
                    "g_2": 0.1,
                }
            ),
            observables={"peak": 1.0},
        )
    )

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-REG",
            title="Regime dedup claim",
            statement="Verified parameter regime.",
            status=EpistemicStatus.VERIFIED,
            regime={
                "E_C_GHz": 0.28,
                "E_J_GHz": 14,
                "E_J_over_E_C": 50,
                "g_01_GHz": 0.1,
                "g_1": 0.1,
            },
            artifacts=[ArtifactRef(run_id="run-regime-1")],
        ),
        actor="agent",
    )

    kg = WorkbenchService(tmp_path).get_knowledge_graph()
    node = next(n for n in kg["nodes"] if n["id"] == "C-REG")
    regime = node["regime"]
    # Case/separator/unit duplicates and base-vs-indexed alias (`g_ghz` vs `g_01_GHz`) are skipped
    assert "ec_ghz" not in regime
    assert "ej_ghz" not in regime
    assert "ej_over_ec" not in regime
    assert "g_ghz" not in regime
    # Distinct physical parameters (`g_ch_ghz`, and distinct indexed `g_2` vs `g_1`) are kept!
    assert regime["g_ch_ghz"] == pytest.approx(0.091929)
    assert regime["g_2"] == pytest.approx(0.1)


# ---------------------------------------------------------------------------
# 2. HDF5 Coordinate Disambiguation, Sibling Transfer & Ranking (dataset_browser.py)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_hdf5_primary_vs_derived_tiebreaker_and_sibling_group_transfer(tmp_path: Path) -> None:
    h5_path = tmp_path / "tiebreak_and_sibling.h5"
    with h5py.File(h5_path, "w") as fh:
        # Group /primary: fr_ghz & delta_ghz tie (len 57), ng_grid (101) != nbar_grid (91)
        g_prim = fh.create_group("primary")
        g_prim.create_dataset("fr_ghz", data=np.linspace(7.0, 7.5, 57))
        g_prim.create_dataset("delta_ghz", data=np.linspace(1.7, 2.2, 57))
        g_prim.create_dataset("ng_grid", data=np.linspace(0.0, 0.5, 101))
        g_prim.create_dataset("nbar_grid", data=np.linspace(0.0, 45.0, 91))
        g_prim.create_dataset("chi1_ghz", data=np.linspace(-0.003, -0.001, 57))
        g_prim.create_dataset("d10_2d", data=np.zeros((57, 101), dtype=np.float64))

        # Group /secondary: fr_ghz & delta_ghz tie (len 77) AND ng_grid & nbar_grid tie (len 101)!
        g_sec = fh.create_group("secondary")
        g_sec.create_dataset("fr_ghz", data=np.linspace(6.0, 6.4, 77))
        g_sec.create_dataset("delta_ghz", data=np.linspace(0.7, 1.1, 77))
        g_sec.create_dataset("ng_grid", data=np.linspace(0.0, 0.5, 101))
        g_sec.create_dataset("nbar_grid", data=np.linspace(0.0, 50.0, 101))
        g_sec.create_dataset("chi1_ghz", data=np.linspace(-0.008, -0.004, 77))
        g_sec.create_dataset("d10_2d", data=np.zeros((77, 101), dtype=np.float64))

        # Diagnostic arrays in /primary should be demoted below primary physical observables
        g_prim.create_dataset("a_edge_prob", data=np.zeros((57, 101), dtype=np.float64))
        g_prim.create_dataset("a_step_ov", data=np.ones((57, 101), dtype=np.float64))
        g_prim.create_dataset("a_residual", data=np.zeros((57, 101), dtype=np.float64))

        # Ambiguous primary-vs-primary pair with NO sibling group stays conservatively unresolved
        g_amb = fh.create_group("isolated_ambig")
        g_amb.create_dataset("x_grid", data=np.linspace(0.0, 1.0, 19))
        g_amb.create_dataset("y_grid", data=np.linspace(2.0, 3.0, 19))
        g_amb.create_dataset("signal", data=np.zeros(19, dtype=np.float64))

    insp = inspect_data_file(h5_path)
    by_path = {e.path: e for e in insp.entries}

    # Derived-vs-primary tie-breaker resolves fr_ghz over delta_ghz
    assert by_path["/primary/chi1_ghz"].axis_names == ["/primary/fr_ghz"]
    assert by_path["/primary/d10_2d"].axis_names == ["/primary/fr_ghz", "/primary/ng_grid"]
    assert by_path["/secondary/chi1_ghz"].axis_names == ["/secondary/fr_ghz"]

    # Sibling-group structure transfer resolves /secondary/d10_2d axis 1 -> /secondary/ng_grid!
    assert by_path["/secondary/d10_2d"].axis_names == ["/secondary/fr_ghz", "/secondary/ng_grid"]
    assert by_path["/secondary/d10_2d"].coords_inferred is True

    # Isolated ambiguous primary-vs-primary stays unresolved
    assert by_path["/isolated_ambig/signal"].axis_names == [""]
    assert by_path["/isolated_ambig/signal"].coords_inferred is False

    # Programmatic ranking: Entry #0 is /primary/d10_2d (primary group ahead of larger /secondary/d10_2d,
    # and ahead of diagnostic a_edge_prob / a_step_ov / a_residual!)
    paths = [e.path for e in insp.entries]
    assert paths[0] == "/primary/d10_2d"
    assert paths.index("/primary/d10_2d") < paths.index("/secondary/d10_2d")
    assert paths.index("/secondary/d10_2d") < paths.index("/primary/a_edge_prob")
    assert paths.index("/secondary/d10_2d") < paths.index("/primary/a_step_ov")
    assert paths.index("/secondary/d10_2d") < paths.index("/primary/a_residual")


# ---------------------------------------------------------------------------
# 3. Failed-Run Figure Isolation, Effective Run Count & Chronological Study Order
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_track_run_skips_figure_sweep_on_nonzero_exit(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("_test_track_run_fail_figs", TRACK_RUN_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    script = tmp_path / "scripts" / "crash_with_sibling_fig.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    # Simulate a concurrent plot script writing figs/sibling.png while this script crashes
    script.write_text(
        "from pathlib import Path\n"
        "Path('figs').mkdir(exist_ok=True)\n"
        "Path('figs/sibling.png').write_bytes(b'PNG')\n"
        "Path('runs').mkdir(exist_ok=True)\n"
        "Path('runs/partial.h5').write_bytes(b'H5')\n"
        "raise SystemExit(1)\n",
        encoding="utf-8",
    )

    rc = mod.run_tracked(
        "run-fail-concurrent",
        [sys.executable, str(script)],
        workspace=tmp_path,
        auto_register=True,
        study="Concurrent Fail Test",
    )
    assert rc == 1
    card = mod._read_existing_runcard(tmp_path, "run-fail-concurrent")
    assert card is not None
    assert card["status"] == "failed"
    assert card["figures"] == []
    assert "runs/partial.h5" in card["data_files"]


@pytest.mark.unit
def test_study_excludes_superseded_failed_figures_effective_run_count_and_chronological_sort(
    tmp_path: Path,
) -> None:
    store = LemmataRunStore(tmp_path)

    # Study A: started earlier ("Zeta Early Stage")
    store.log_run(
        RunCard(
            run_id="run-early-ok",
            name="early_stage",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            health_checks=[
                ToleranceCheck(name="convergence:cutoff", value=1e-7, tolerance=1e-5, status=HealthStatus.PASS)
            ],
            parameters=ParameterSplit(physical={"alpha": 1.0}),
            observables={"val": 2.0},
            figures=["figs/fig1_early.png"],
            data_files=["runs/early.h5"],
            tags=["study:Zeta Early Stage"],
            started_at="2026-12-25T09:00:00+00:00",
        )
    )

    # Study B: started later ("Alpha Late Stage"), has superseded failed run with leaked fig1,
    # 2 superseded wrappers, and 1 healthy passing run with fig2
    store.log_run(
        RunCard(
            run_id="run-late-fail",
            name="late_stage",
            status=RunStatus.FAILED,
            overall_health=HealthStatus.FAIL,
            figures=["figs/fig1_early.png"],
            tags=["study:Alpha Late Stage", "track_run_wrapper"],
            started_at="2026-12-25T10:00:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-late-w1",
            name="late_stage",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.UNVERIFIED,
            figures=["figs/fig2_late.png"],
            tags=["study:Alpha Late Stage", "track_run_wrapper"],
            started_at="2026-12-25T10:01:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-late-pass",
            name="late_stage",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            health_checks=[
                ToleranceCheck(name="convergence:cutoff", value=1e-7, tolerance=1e-5, status=HealthStatus.PASS)
            ],
            parameters=ParameterSplit(physical={"beta": 2.0}),
            observables={"val": 3.0},
            figures=["figs/fig2_late.png"],
            data_files=["runs/late.h5"],
            tags=["study:Alpha Late Stage", "track_run_wrapper"],
            started_at="2026-12-25T10:02:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-late-w2",
            name="late_stage",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.UNVERIFIED,
            figures=["figs/fig2_late.png"],
            tags=["study:Alpha Late Stage", "track_run_wrapper"],
            started_at="2026-12-25T10:03:00+00:00",
        )
    )

    svc = WorkbenchService(tmp_path)
    listed = svc.list_studies(include_thumbnails=False)
    studies = listed["studies"]

    # Chronological order: "Zeta Early Stage" (09:00) precedes "Alpha Late Stage" (10:00)
    assert [s["title"] for s in studies] == ["Zeta Early Stage", "Alpha Late Stage"]

    early, late = studies
    assert early["effective_run_count"] == 1
    assert late["run_count"] == 4
    assert late["superseded_failed_count"] == 1
    assert late["superseded_wrapper_count"] == 2
    assert late["effective_run_count"] == 1

    # Superseded failed run's leaked fig1_early.png is excluded from late study's figures & thumbnail
    assert late["figures"] == ["figs/fig2_late.png"]
    assert [f["path"] for f in late["figure_items"]] == ["figs/fig2_late.png"]
    assert late["representative_figure"] == "figs/fig2_late.png"

    late_det = svc.get_study_detail(late["study_id"], include_thumbnails=False)
    assert late_det is not None
    assert late_det["effective_run_count"] == 1
    assert [f["path"] for f in late_det["figure_items"]] == ["figs/fig2_late.png"]


# ---------------------------------------------------------------------------
# 4. Backtrack Hygiene Reminder & Convergence-Dict Guard (organizer.py, lemmata_verify)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_audit_graph_compact_backtrack_hygiene_reminder(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("# Derivation\n" + ("verified physics text " * 25), encoding="utf-8")
    eng = KnowledgeGraphEngine(tmp_path)
    for i in range(1, 6):
        eng.upsert_node(
            ClaimNode(
                id=f"C-0{i}",
                title=f"Verified claim {i}",
                statement=f"Result {i} holds cleanly.",
                status=EpistemicStatus.VERIFIED,
                priority=ClaimPriority.CORE if i == 1 else ClaimPriority.SUPPORTING,
                cluster="Results" if i <= 3 else "Methods",
                artifacts=[ArtifactRef(file="note.md")],
            ),
            actor="agent",
        )
        if i > 1:
            eng.add_edge(
                KnowledgeEdge(source=f"C-0{i}", target="C-01", kind=EdgeKind.DEPENDS_ON)
            )

    # Without knowledge/BACKTRACKS.md file -> no spurious warning on synthetic graphs
    compact_no_file = audit_graph_compact(tmp_path)
    assert not any("BACKTRACKS.md" in str(w) for w in compact_no_file["warnings"])  # type: ignore[union-attr]

    # With scaffolded comment-only knowledge/BACKTRACKS.md and >= 5 claims -> reminder appears
    bt_path = tmp_path / "knowledge" / "BACKTRACKS.md"
    bt_path.parent.mkdir(parents=True, exist_ok=True)
    bt_path.write_text(
        "# Negative Results\n\n<!--\n## [BT-001] Template Example\n-->\n",
        encoding="utf-8",
    )
    compact_empty = audit_graph_compact(tmp_path)
    assert any("BACKTRACKS.md has 0 entries" in str(w) for w in compact_empty["warnings"])  # type: ignore[union-attr]

    # After logging a real backtrack entry -> reminder clears
    append_backtrack(
        bt_path,
        BacktrackEntry(
            id="BT-001",
            title="Coarse grid missed resonance",
            reason_ruled_out="Uniform step exceeded avoided-crossing width.",
        ),
    )
    compact_logged = audit_graph_compact(tmp_path)
    assert not any("BACKTRACKS.md" in str(w) for w in compact_logged["warnings"])  # type: ignore[union-attr]


@pytest.mark.unit
def test_convergence_ladder_normalizes_paired_cutoffs_values_dict(tmp_path: Path) -> None:
    # Direct check_convergence_ladder with {"cutoffs": [...], "values": [...]}
    res_pass = check_convergence_ladder(
        {"cutoffs": [40, 60, 80], "values": [5.30370, 5.30373729, 5.30373730]},
        tol=1e-6,
    )
    assert res_pass.passed is True
    assert res_pass.measured is not None and res_pass.measured <= 1e-6
    assert "60 -> 80" in res_pass.message

    # Unconverged paired dict fails with true numerical delta (not spurious cutoffs -> values!)
    res_fail = check_convergence_ladder(
        {"cutoffs": [40, 60, 80], "values": [5.0, 5.2, 5.3]},
        tol=1e-3,
    )
    assert res_fail.passed is False
    assert res_fail.measured == pytest.approx(0.1)
    assert "60 -> 80" in res_fail.message

    # Mismatched lengths produce a clear schema failure
    res_bad = check_convergence_ladder(
        {"cutoffs": [40, 60, 80], "values": [5.0, 5.1]},
        tol=1e-3,
    )
    assert res_bad.passed is False
    assert "equal-length sequences" in res_bad.message

    # Works seamlessly through PhysicsVerificationGate (both direct and nested per-axis)
    save_conventions(ConventionLock(), tmp_path / "conventions.yaml")
    gate = PhysicsVerificationGate(tmp_path)
    contract = VerificationContract(
        contract_id="paired-conv-test",
        title="Paired Convergence Test",
        conventions_file="conventions.yaml",
        tolerances={"convergence": 1e-5},
    )
    rcpt_direct = gate.verify_contract(
        contract,
        metrics={"convergence": {"cutoffs": [40, 60, 80], "values": [1.01, 1.00001, 1.000009]}},
    )
    assert rcpt_direct.passed is True
    assert any(r.name == "convergence_ladder" and r.passed for r in rcpt_direct.results)

    rcpt_nested = gate.verify_contract(
        contract,
        metrics={
            "convergence": {
                "n_cut": {"cutoffs": [40, 60, 80], "values": [1.01, 1.00001, 1.000009]}
            }
        },
    )
    assert rcpt_nested.passed is True
    assert any(r.name == "convergence:n_cut" and r.passed for r in rcpt_nested.results)


# ---------------------------------------------------------------------------
# 5. Read-Only Demo Verification (demos/transmon-readout-demo)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.skipif(not DEMO_DIR.is_dir(), reason="Demo workspace not present")
def test_demo_read_only_trial7_backend_metrics() -> None:
    tot_ndim1 = 0
    res_ndim1 = 0
    for h5 in sorted((DEMO_DIR / "runs").glob("*.h5")):
        insp = inspect_data_file(h5, display_path=f"runs/{h5.name}")
        assert insp.entries
        e0 = insp.entries[0]
        assert e0.ndim >= 2
        assert e0.coords_inferred is True
        assert "edge_prob" not in e0.path.lower()
        assert not e0.path.startswith("/secondary/")
        for e in insp.entries:
            if e.ndim >= 1:
                tot_ndim1 += 1
                if e.is_coordinate or any(bool(a) for a in e.axis_names) or any(bool(a) for a in e.axis_labels):
                    res_ndim1 += 1
    assert (100.0 * res_ndim1 / tot_ndim1) >= 90.0

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_thumbs = Path(tmpdir)
        with patch.object(WorkbenchService, "_thumbs_dir", property(lambda self: tmp_thumbs)):
            svc = WorkbenchService(DEMO_DIR)

            # 0/10 numeric claims truncated mid-sentence with "…"
            kg = svc.get_knowledge_graph()
            numeric_nodes = [n for n in kg["nodes"] if n["kind"] == "numeric"]
            assert len(numeric_nodes) == 10
            assert all(not n["takeaway"].endswith("…") for n in numeric_nodes)

            # Chronological study ordering, effective_run_count == 1, Stage 4 has only fig5
            sl = svc.list_studies(include_thumbnails=False)
            studies = sl["studies"]
            assert len(studies) == 5
            earliest_times = [s["earliest_started_at"] for s in studies]
            assert earliest_times == sorted(earliest_times)
            assert all(s["effective_run_count"] == 1 for s in studies)
            stage4 = studies[-1]
            assert [f["path"] for f in stage4["figure_items"]] == [
                "figs/fig5_quantized_ed_validation.png"
            ]

            # Backtrack hygiene warning triggers on 12-claim workspace with 0 backtracks
            aud = audit_graph_compact(DEMO_DIR)
            assert any("BACKTRACKS.md has 0 entries" in str(w) for w in aud["warnings"])  # type: ignore[union-attr]
