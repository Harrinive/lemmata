"""Unit tests for Trial 6 -> Trial 7 backend, KG, dataset browser, and hook fixes."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import h5py
import numpy as np
import pytest
from lemmata_cli.view_server import dispatch_canvas_rpc
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ArtifactRef,
    BacktrackEntry,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    InvariantResult,
    KnowledgeEdge,
    ParameterSplit,
    RunCard,
    RunStatus,
    VerificationReceipt,
    append_backtrack,
    save_conventions,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    analyze_knowledge_graph,
    audit_graph_compact,
    compact_structure_warnings,
)
from lemmata_runs import LemmataRunStore, inspect_data_file, slice_data_file
from lemmata_runs import track_run as track_run_mod


def _write_receipt(ws: Path, receipt: VerificationReceipt) -> None:
    rcpt = receipt.model_copy(update={"receipt_sha256": receipt.compute_digest()})
    rcpt_dir = ws / ".lemmata" / "receipts"
    rcpt_dir.mkdir(parents=True, exist_ok=True)
    (rcpt_dir / f"{rcpt.receipt_id}.json").write_text(
        rcpt.model_dump_json(indent=2), encoding="utf-8"
    )


def _write_test_png(path: Path, width: int = 800, height: int = 500) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    arr = rng.integers(0, 255, size=(height, width, 3), dtype=np.uint8)
    Image.fromarray(arr, mode="RGB").save(path, format="PNG")


# ---------------------------------------------------------------------------
# 1. Study grouping across title retries, wrapper superseding, sort order, coverage_pct
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_study_grouping_collapses_title_retries_and_figure_wrapper_runs(tmp_path: Path) -> None:
    """Retries with changed --study titles and figure-only wrapper runs collapse into the verified study."""
    store = LemmataRunStore(tmp_path)
    # 2 failed retries under initial title
    store.log_run(
        RunCard(
            run_id="run-f1",
            name="make_plots",
            status=RunStatus.FAILED,
            overall_health=HealthStatus.FAIL,
            source_files=["scripts/make_plots.py"],
            figures=["figs/fig1.png"],
            tags=["study:Plot Generation Draft", "track_run_wrapper"],
            started_at="2026-12-25T01:00:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-f2",
            name="make_plots",
            status=RunStatus.FAILED,
            overall_health=HealthStatus.FAIL,
            source_files=["scripts/make_plots.py"],
            figures=["figs/fig1.png", "figs/fig2.png"],
            tags=["study:Plot Generation Draft", "track_run_wrapper"],
            started_at="2026-12-25T01:01:00+00:00",
        )
    )
    # Unverified wrapper run with auto-discovered figures under same draft title
    store.log_run(
        RunCard(
            run_id="run-w1",
            name="make_plots",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.UNVERIFIED,
            source_files=["scripts/make_plots.py"],
            figures=["figs/fig1.png", "figs/fig2.png"],
            data_files=["runs/cache.h5"],
            tags=["study:Plot Generation Draft", "track_run_wrapper"],
            started_at="2026-12-25T01:02:00+00:00",
        )
    )
    # Second unverified wrapper under a polished title
    store.log_run(
        RunCard(
            run_id="run-w2",
            name="make_plots",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.UNVERIFIED,
            source_files=["scripts/make_plots.py"],
            figures=["figs/fig1.png", "figs/fig2.png"],
            tags=["study:Plot Generation (Polished)", "track_run_wrapper"],
            started_at="2026-12-25T01:03:00+00:00",
        )
    )
    # Final verified passing run under final title (sanity receipt, zero convergence checks)
    store.log_run(
        RunCard(
            run_id="run-final",
            name="make_plots",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            source_files=["scripts/make_plots.py"],
            parameters=ParameterSplit(physical={"alpha": 1.25}),
            observables={"figures_generated": 2},
            figures=["figs/fig1.png", "figs/fig2.png"],
            tags=["study:Final Publication Plots", "track_run_wrapper"],
            started_at="2026-12-25T01:04:00+00:00",
        )
    )
    _write_receipt(
        tmp_path,
        VerificationReceipt(
            receipt_id="rcpt-plots",
            contract_id="default-sanity",
            contract_sha256="b" * 64,
            run_id="run-final",
            passed=True,
            created_at="2026-12-25T01:05:00+00:00",
            results=[
                InvariantResult(
                    name="sanity:no_nan_inf",
                    passed=True,
                    status=HealthStatus.PASS,
                    measured=0.0,
                    tolerance=0.0,
                    message="All arrays finite.",
                    observations=10,
                )
            ],
        ),
    )

    svc = WorkbenchService(tmp_path)
    listed = svc.list_studies(include_thumbnails=False)
    assert len(listed["studies"]) == 1
    st = listed["studies"][0]
    assert st["title"] == "Final Publication Plots"
    assert st["overall_health"] == "pass"
    assert st["run_count"] == 5
    assert st["superseded_failed_count"] == 2
    assert st["superseded_wrapper_count"] == 2
    assert st["unchecked_count"] == 0
    assert st["receipt_verified_count"] == 1
    assert st["passed_count"] == 1
    # Receipt-verified passing study without convergence:* checks uses None instead of 0.0
    assert st["coverage_pct"] is None


@pytest.mark.unit
def test_studies_list_sort_ranks_verified_studies_above_broken_wrappers(tmp_path: Path) -> None:
    """A broken multi-run wrapper study never sorts #1 ahead of verified passing physics studies."""
    store = LemmataRunStore(tmp_path)
    for i in range(4):
        store.log_run(
            RunCard(
                run_id=f"run-broken-{i}",
                name="broken_script",
                status=RunStatus.FAILED if i < 3 else RunStatus.SUCCESS,
                overall_health=HealthStatus.FAIL if i < 3 else HealthStatus.UNVERIFIED,
                source_files=["scripts/broken_script.py"],
                tags=["study:AAA Broken Retry Study", "track_run_wrapper"],
                started_at=f"2026-12-25T01:0{i}:00+00:00",
            )
        )
    store.log_run(
        RunCard(
            run_id="run-good-1",
            name="good_physics",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            source_files=["scripts/good_physics.py"],
            parameters=ParameterSplit(physical={"kappa": 0.5}),
            observables={"gap": 5.1},
            tags=["study:ZZZ Verified Physics"],
            started_at="2026-12-25T01:10:00+00:00",
        )
    )
    _write_receipt(
        tmp_path,
        VerificationReceipt(
            receipt_id="rcpt-good",
            contract_id="conv-check",
            contract_sha256="c" * 64,
            run_id="run-good-1",
            passed=True,
            created_at="2026-12-25T01:11:00+00:00",
            results=[
                InvariantResult(
                    name="convergence:cutoff",
                    passed=True,
                    status=HealthStatus.PASS,
                    measured=1e-7,
                    tolerance=1e-5,
                    message="Converged.",
                    observations=3,
                )
            ],
        ),
    )

    svc = WorkbenchService(tmp_path)
    studies = svc.list_studies(include_thumbnails=False)["studies"]
    assert [s["title"] for s in studies] == [
        "ZZZ Verified Physics",
        "AAA Broken Retry Study",
    ]
    assert studies[0]["coverage_pct"] == 100.0


# ---------------------------------------------------------------------------
# 2. Wire payload deduplication (kg.graph, kg.feed, studies.list, studies.detail)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_wire_payload_deduplication_and_takeaway_cap(tmp_path: Path) -> None:
    """kg.graph, kg.feed, studies.list, and studies.detail avoid duplicate base64, items, and dataset lists."""
    fig_path = tmp_path / "figs" / "result.png"
    _write_test_png(fig_path)
    h5_path = tmp_path / "runs" / "sweep.h5"
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_path, "w") as fh:
        fh.create_dataset("x_grid", data=np.linspace(0.0, 1.0, 20))
        for i in range(12):
            fh.create_dataset(f"obs_{i}", data=np.linspace(0.0, float(i + 1), 20))

    store = LemmataRunStore(tmp_path)
    dset_specs = [f"runs/sweep.h5#/obs_{i}" for i in range(12)]
    store.log_run(
        RunCard(
            run_id="run-wire-1",
            name="wire_sweep",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(physical={"g": 0.1}),
            observables={"peak": 3.2},
            figures=["figs/result.png"],
            data_files=["runs/sweep.h5"],
            hdf5_datasets=dset_specs,
            tags=["study:Wire Dedup"],
        )
    )

    long_paragraph = (
        "First sentence establishes the exact dispersive shift $\\chi_1 / 2\\pi = -2.89$ MHz across "
        "the primary operating window. Second sentence quantifies the multiphoton threshold "
        "$\\bar{n}_{\\mathrm{safe}} \\ge 16$ over all offset charges. "
        + ("Additional detailed derivation prose extending well past 500 characters. " * 10)
    )
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-WIRE",
            title="Wire dedup claim",
            statement=long_paragraph,
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Results",
            artifacts=[ArtifactRef(file="figs/result.png", role="figure")],
        ),
        actor="agent",
    )

    svc = WorkbenchService(tmp_path)

    # kg.graph: no duplicate plot_thumbnail when figure_previews is non-empty; takeaway capped <= 240 chars
    kg = svc.get_knowledge_graph()
    node = next(n for n in kg["nodes"] if n["id"] == "C-WIRE")
    assert len(node["figure_previews"]) == 1
    assert node["plot_thumbnail"] is None
    assert len(node["takeaway"]) <= 240
    assert node["takeaway"].count("$") % 2 == 0
    assert node["statement"].startswith("First sentence") and len(node["statement"]) > 500

    # kg.feed: slim rail items without base64/prose and without duplicated top-level items
    kf = svc.get_knowledge_feed()
    assert "items" not in kf
    assert len(kf["groups"]) == 1
    rail_item = kf["groups"][0]["items"][0]
    assert rail_item["id"] == "C-WIRE"
    assert "figure_previews" not in rail_item
    assert "plot_thumbnail" not in rail_item
    assert "statement" not in rail_item
    assert len(rail_item["takeaway"]) <= 240

    # studies.list: no per-dataset arrays on summary rows, only lightweight counts
    sl = svc.list_studies()
    st = sl["studies"][0]
    assert st["hdf5_datasets"] == []
    assert st["hdf5_files"] == []
    assert st["hdf5_dataset_count"] == 12
    assert len(st["data_files"]) == 1
    assert st["data_files"][0]["path"] == "runs/sweep.h5"
    assert st["data_files"][0]["format"] == "hdf5"
    assert st["data_files"][0]["dataset_count"] == 12
    assert "datasets" not in st["data_files"][0]

    # studies.detail: no duplicate gallery alias, deduplicated hdf5 arrays, preserves data_files for DatasetBrowserPane
    det = svc.get_study_detail(st["study_id"])
    assert det is not None
    assert "gallery" not in det
    assert len(det["figure_items"]) == 1
    assert isinstance(det["figure_items"][0]["data_uri"], str)
    assert det["hdf5_datasets"] == []
    assert "datasets" not in det["hdf5_files"][0]
    assert det["hdf5_files"][0]["dataset_count"] == 12
    assert "datasets" not in det["h5web_targets"][0]
    assert det["h5web_targets"][0]["dataset_count"] == 12
    assert len(det["data_files"][0]["datasets"]) == 12
    assert len(det["data_files"][0]["entries"]) == 13
    assert det["runs"][0]["hdf5_datasets"] == []
    assert det["runs"][0]["hdf5_dataset_count"] == 12


# ---------------------------------------------------------------------------
# 3. Smart 3D/N-D default slicing & HDF5 coord inference
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_smart_3d_default_slicing_and_extended_coord_inference(tmp_path: Path) -> None:
    """3D default slicing pins small branch axes (<=4) and extended coord inference resolves cutoffs/ladders."""
    h5_path = tmp_path / "smart_coords.h5"
    with h5py.File(h5_path, "w") as fh:
        # 3D with trailing branch axis [83, 26, 2] -> should slice :, :, 0
        g_scan = fh.create_group("scan")
        g_scan.create_dataset("wr_grid_ghz", data=np.linspace(5.0, 8.0, 83))
        g_scan.create_dataset("ng_grid", data=np.linspace(0.0, 0.5, 26))
        g_scan.create_dataset("safe_map", data=np.zeros((83, 26, 2), dtype=np.float64))

        # 3D with middle branch axis [101, 2, 46] -> should slice :, 0, :
        g_ed = fh.create_group("ed")
        g_ed.create_dataset("ng_grid", data=np.linspace(0.0, 0.5, 101))
        g_ed.create_dataset("infid", data=np.zeros((101, 2, 46), dtype=np.float64))

        # *_cut, snap_*, *_ints coordinates
        g_cut = fh.create_group("basis_conv")
        g_cut.create_dataset("n_cut", data=np.array([20, 30, 45, 60], dtype=np.int64))
        g_cut.create_dataset("max_err", data=np.array([1e-3, 1e-6, 1e-9, 1e-12]))

        g_snap = fh.create_group("snapshots")
        g_snap.create_dataset("snap_nbars", data=np.array([5.0, 10.0, 15.0, 20.0, 25.0]))
        g_snap.create_dataset("pop_snap", data=np.zeros((5, 30), dtype=np.float64))

        fh.create_dataset("cmp_n_ints", data=np.arange(31, dtype=np.int64))
        fh.create_dataset("cmp_ed_inf1", data=np.linspace(0.0, 0.2, 31))

        # Coupled convergence ladders of identical length in convergence group -> composite label
        g_conv = fh.create_group("ed_convergence")
        g_conv.create_dataset("n_r_ladder", data=np.array([55, 70, 85, 100], dtype=np.int64))
        g_conv.create_dataset("n_t_ladder", data=np.array([14, 18, 22, 26], dtype=np.int64))
        g_conv.create_dataset("chi_ghz", data=np.array([-0.0023, -0.0023, -0.0023, -0.0023]))

        # Prefix affinity in verification group: conv_nt1_at_20 -> nt_ladder
        g_ver = fh.create_group("verification")
        g_ver.create_dataset("dn_ladder", data=np.array([0.5, 0.2, 0.1, 0.05]))
        g_ver.create_dataset("nt_ladder", data=np.array([14, 20, 26, 32], dtype=np.int64))
        g_ver.create_dataset("conv_nt1_at_20", data=np.array([1.02, 1.02, 1.02, 1.02]))

    insp = inspect_data_file(h5_path)
    by_path = {e.path: e for e in insp.entries}

    assert by_path["/basis_conv/n_cut"].is_coordinate is True
    assert by_path["/basis_conv/max_err"].axis_names == ["/basis_conv/n_cut"]
    assert by_path["/snapshots/snap_nbars"].is_coordinate is True
    assert by_path["/snapshots/pop_snap"].axis_names == ["/snapshots/snap_nbars", ""]
    assert by_path["/cmp_n_ints"].is_coordinate is True
    assert by_path["/cmp_ed_inf1"].axis_names == ["/cmp_n_ints"]
    assert by_path["/ed_convergence/chi_ghz"].axis_names == ["/ed_convergence/n_r_ladder"]
    assert by_path["/ed_convergence/chi_ghz"].axis_labels == ["n_r_ladder, n_t_ladder"]
    assert by_path["/verification/conv_nt1_at_20"].axis_names == ["/verification/nt_ladder"]

    sl_scan = slice_data_file(h5_path, "/scan/safe_map")
    assert sl_scan.selection == ":,:,0"
    assert sl_scan.sliced_shape == [83, 26]
    assert sl_scan.axis_names == ["/scan/wr_grid_ghz", "/scan/ng_grid"]

    sl_ed = slice_data_file(h5_path, "/ed/infid")
    assert sl_ed.selection == ":,0,:"
    assert sl_ed.sliced_shape == [101, 46]
    assert sl_ed.axis_names == ["/ed/ng_grid", ""]


# ---------------------------------------------------------------------------
# 4. Epistemic hygiene: citation staleness, scalar regime merge, compact warnings
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_citation_only_attachment_does_not_trigger_staleness(tmp_path: Path) -> None:
    """Attaching role='citation' artifacts to an unchanged claim emits zero staleness propagation."""
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-UP",
            title="Upstream physical result",
            statement="Verified bare spectrum.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="runs/stage1.h5", role="canonical")],
        ),
        actor="human",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-DOWN",
            title="Downstream dependent claim",
            statement="Uses upstream bare spectrum.",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    eng.add_edge(KnowledgeEdge(source="C-DOWN", target="C-UP", kind=EdgeKind.DEPENDS_ON))

    # Attach purely bibliographic citation artifact -> content hash unchanged -> C-DOWN stays verified!
    up = eng.get_node("C-UP")
    assert up is not None
    with_cite = up.model_copy(
        update={
            "artifacts": [
                *up.artifacts,
                ArtifactRef(arxiv_id="0703002", role="citation", label="Koch et al. 2007"),
            ]
        }
    )
    eng.upsert_node(with_cite, actor="human")

    down_after_cite = eng.get_node("C-DOWN")
    assert down_after_cite is not None
    assert down_after_cite.status == EpistemicStatus.ACCEPTED
    assert eng.get_claim_staleness("C-DOWN").level == "fresh"
    events_before = [
        json.loads(line)
        for line in (tmp_path / ".lemmata" / "events.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert not any(ev.get("action") == "propagate_staleness" for ev in events_before)

    # Changing a canonical artifact or statement STILL derives direct staleness without rewriting C-DOWN.md
    down_before_edit = eng.store.claim_path("C-DOWN").read_bytes()
    changed_stmt = with_cite.model_copy(update={"statement": "Revised bare spectrum."})
    eng.upsert_node(changed_stmt, actor="human")
    down_after_edit = eng.get_node("C-DOWN")
    assert down_after_edit is not None
    assert down_after_edit.status == EpistemicStatus.ACCEPTED
    assert eng.store.claim_path("C-DOWN").read_bytes() == down_before_edit
    st_down = eng.get_claim_staleness("C-DOWN")
    assert st_down.level == "direct"
    assert st_down.severity == "soft"


@pytest.mark.unit
def test_scalar_only_regime_inheritance_and_no_double_equals_chips(tmp_path: Path) -> None:
    """_merge_linked_run_regime skips list/sweep arrays and _format_regime_chips avoids redundant '='."""
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-sweep-1",
            name="multi_window",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(
                physical={
                    "E_J_GHz": 14.0,
                    "E_C_GHz": 0.28,
                    "wr_core_check_GHz": [6.0, 6.06, 7.24, 7.32],
                    "window_bounds": {"min": 6.0, "max": 7.32},
                }
            ),
            observables={"n_safe": 20.0},
        )
    )

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-WIN",
            title="Single window result",
            statement="Clean window at 7.24-7.30 GHz.",
            status=EpistemicStatus.ACCEPTED,
            regime={
                "Coupling": r"$g / 2\pi = 0.10\text{ GHz}$",
                "omega_r_GHz": [7.24, 7.30],
            },
            artifacts=[ArtifactRef(run_id="run-sweep-1")],
        ),
        actor="agent",
    )

    kg = WorkbenchService(tmp_path).get_knowledge_graph()
    node = next(n for n in kg["nodes"] if n["id"] == "C-WIN")
    assert node["regime"]["E_J_GHz"] == 14.0
    assert node["regime"]["E_C_GHz"] == 0.28
    assert "wr_core_check_GHz" not in node["regime"]
    assert "window_bounds" not in node["regime"]
    coupling_chip = next(c for c in node["regime_chips"] if "Coupling" in c)
    assert coupling_chip.startswith("Coupling: ")
    assert "= $g / 2\\pi =" not in coupling_chip


@pytest.mark.unit
def test_compact_structure_warnings_surfaces_disconnected_core_subgraph_and_long_titles(
    tmp_path: Path,
) -> None:
    """compact_structure_warnings and audit_graph_compact surface core_subgraph_disconnected_ids & long_core_title_ids."""
    note = tmp_path / "note.md"
    note.write_text("# Physics note\n" + ("detailed derivation " * 30), encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-1",
            title="Short core claim one",
            statement="Foundational claim.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="note.md")],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-BRIDGE",
            title="Supporting bridge lemma",
            statement="Connects C-1 and C-2 indirectly.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Foundations",
            artifacts=[ArtifactRef(file="note.md")],
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-2",
            title=(
                "An excessively verbose core claim title that runs well beyond seventy-four "
                "plain-text characters and truncates on cards"
            ),
            statement="Second core claim.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Results",
            artifacts=[ArtifactRef(file="note.md")],
        ),
        actor="agent",
    )
    # C-1 <- C-BRIDGE <- C-2: 2-hop core_spine_connected is True, direct core_subgraph_connected is False!
    eng.add_edge(KnowledgeEdge(source="C-BRIDGE", target="C-1", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C-2", target="C-BRIDGE", kind=EdgeKind.DEPENDS_ON))

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.core_spine_connected is True
    assert audit.core_subgraph_connected is False
    assert audit.core_subgraph_disconnected_ids == ["C-2"]
    assert audit.long_core_title_ids == ["C-2"]

    warnings = compact_structure_warnings(audit)
    assert any("core-only subgraph" in w and "C-2" in w for w in warnings)
    assert any("titles exceeding" in w and "C-2" in w for w in warnings)

    compact = audit_graph_compact(tmp_path)
    assert compact["core_subgraph_connected"] is False
    assert compact["core_subgraph_disconnected_ids"] == ["C-2"]
    assert compact["long_core_title_ids"] == ["C-2"]
    assert any("core-only subgraph" in str(w) for w in compact["warnings"])  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# 5. Enriched Turn-1 hook context & `lemmata track` heartbeat + 99% cap
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_turn1_hook_injects_full_conventions_seed_question_backtracks_and_tracker_syntax(
    tmp_path: Path,
) -> None:
    """Turn-1 context includes verbatim conventions, full seed question body, backtracks, and lemmata track syntax."""
    save_conventions(
        ConventionLock(
            hbar="1",
            frequency_unit="GHz",
            energy_unit="GHz",
            time_unit="ns",
            fourier_sign="exp(-i*omega*t)",
            hamiltonian_factor="2*pi*f",
            chi_convention="scqubits_relative_to_ground_zero",
            lamb_booked_separately=True,
            bare_to_dressed_rule="max_overlap_branch_tracking",
            custom={
                "truncation_policy": "Check at least two Hilbert-space cutoff levels.",
            },
        ),
        tmp_path / "lemmata" / "conventions.yaml",
    )
    append_backtrack(
        tmp_path / "lemmata" / "BACKTRACKS.md",
        BacktrackEntry(
            id="BT-001",
            title="Coarse charge mesh failure",
            reason_ruled_out="Misses narrow multiphoton avoided crossings.",
        ),
    )
    eng = KnowledgeGraphEngine(tmp_path)
    seed_body = (
        "Consider a nonlinear oscillator with ratio R = 50 and coupling g / 2pi = 0.10 GHz.\n\n"
        "Where does high-power dispersive readout break down, and what sets the true operating window?"
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            status=EpistemicStatus.WORKING,
            title="High-Power Dispersive Limit",
            statement=seed_body,
            regime={"Coupling": "g/2pi = 0.10 GHz", "Ratio": "R = 50"},
        ),
        actor="agent",
    )

    svc = WorkbenchService(tmp_path)
    res = svc.check_prompt_hooks(
        prompt_text="Begin the study.",
        session_id="sess-t1-rich",
        is_first_turn=True,
    )
    assert res is not None
    ctx = res["context"]
    assert len(ctx) <= 3200
    assert "chi_convention=scqubits_relative_to_ground_zero" in ctx
    assert "truncation_policy=Check at least two Hilbert-space cutoff levels." in ctx
    assert "what sets the true operating window?" in ctx
    assert "BT-001" in ctx
    assert "lemmata track --study" in ctx


@pytest.mark.unit
def test_track_run_heartbeat_and_running_pct_cap(tmp_path: Path) -> None:
    """lemmata_runs.track_run updates elapsed_seconds via heartbeat during silent compute and caps running pct at 99%."""
    mod = track_run_mod

    script = tmp_path / "scripts" / "silent_step.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(
        "import time\n"
        "print('[2/2] Running final silent compute step', flush=True)\n"
        "time.sleep(0.55)\n",
        encoding="utf-8",
    )

    snapshots: list[dict[str, Any]] = []
    run_id = "run-hb-test"
    prog_file = tmp_path / ".lemmata" / "progress" / f"{run_id}.json"

    def _observer() -> None:
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if prog_file.is_file():
                try:
                    data = json.loads(prog_file.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    data = None
                if isinstance(data, dict):
                    snapshots.append(data)
                    if data.get("state") == "completed":
                        break
            time.sleep(0.05)

    obs_thread = threading.Thread(target=_observer, daemon=True)
    obs_thread.start()
    rc = mod.run_tracked(
        run_id,
        [sys.executable, str(script)],
        workspace=tmp_path,
        heartbeat_interval=0.1,
        auto_register=True,
        study="Heartbeat Test",
    )
    obs_thread.join(timeout=3.0)
    assert rc == 0

    running_snaps = [s for s in snapshots if s.get("state") == "running" and s.get("pct") is not None]
    assert len(running_snaps) >= 2
    # Running pct is capped at 99.0% even after `[2/2]` is printed at step start
    assert all(float(s["pct"]) <= 99.0 for s in running_snaps)
    # Heartbeat advanced elapsed_seconds during the silent sleep
    elapsed_vals = [float(s["elapsed_seconds"]) for s in running_snaps if s.get("elapsed_seconds") is not None]
    assert max(elapsed_vals) > min(elapsed_vals)

    # Final completed snapshot reaches 100.0%
    final = json.loads(prog_file.read_text(encoding="utf-8"))
    assert final["state"] == "completed"
    assert final["pct"] == 100.0


# ---------------------------------------------------------------------------
# 6. Read-only verification against demo workspace
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_demo_read_only_h5_coord_inference_and_study_consolidation(five_study_demo: Path) -> None:
    """Verify read-only demo metrics: >=90% HDF5 coord inference, 5 passing studies, deduplicated payloads."""
    tot = 0
    resolved = 0
    for h5 in sorted((five_study_demo / "runs").glob("*.h5")):
        insp = inspect_data_file(h5)
        for e in insp.entries:
            if e.ndim >= 1:
                tot += 1
                if e.is_coordinate or any(bool(a) for a in e.axis_names) or any(bool(a) for a in e.axis_labels):
                    resolved += 1
    assert tot > 0
    assert (100.0 * resolved / tot) >= 90.0

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_thumbs = Path(tmpdir)
        with patch.object(WorkbenchService, "_thumbs_dir", property(lambda self: tmp_thumbs)):
            sl = dispatch_canvas_rpc(five_study_demo, "studies.list", {})
            assert len(sl["studies"]) == 5
            assert all(s["overall_health"] == "pass" for s in sl["studies"])
            assert all(s["figure_count"] >= 1 for s in sl["studies"])

            sl_all = dispatch_canvas_rpc(five_study_demo, "studies.list", {"filter": "all"})
            assert len(sl_all["studies"]) >= 5
            stage5_matches = [s for s in sl_all["studies"] if "Stage 5" in s["title"]]
            if stage5_matches:
                stage5 = stage5_matches[0]
                assert stage5["superseded_failed_count"] == 2
                assert stage5["superseded_wrapper_count"] == 2
                assert stage5["coverage_pct"] is None
            else:
                assert len(sl_all["studies"]) == 5
                assert all(s["effective_run_count"] == 1 for s in sl_all["studies"])
