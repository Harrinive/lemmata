"""Unit & regression tests for Lemmata Trial 5 backend, KG audit, and hook fixes."""

from __future__ import annotations

import base64
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

import h5py
import numpy as np
import pytest
import yaml
from lemmata_cli import service_formatting
from lemmata_cli.view_server import dispatch_canvas_rpc
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    KnowledgeEdge,
    ParameterSplit,
    RegimeCoverage,
    RunCard,
    RunStatus,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_kg.organizer import analyze_knowledge_graph
from lemmata_runs import LemmataRunStore, inspect_data_file, slice_data_file
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = REPO_ROOT / "demos/transmon-readout/demo"


def _resolve_lemmata_cli() -> str:
    candidate = Path(sys.executable).resolve().parent / "lemmata"
    if candidate.is_file():
        return str(candidate)
    found = shutil.which("lemmata")
    assert found is not None, "lemmata CLI executable not found"
    return found


def _write_noisy_png(path: Path, width: int = 1600, height: int = 1000) -> int:
    rng = np.random.default_rng(42)
    pixels = rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels, mode="RGB").save(path, format="PNG")
    return path.stat().st_size


def _write_tiny_flat_png(path: Path, width: int = 32, height: int = 32) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width, height), (255, 255, 255)).save(path, format="PNG", optimize=True)
    return path.stat().st_size


def _decode_data_uri_bytes(uri: str) -> tuple[str, bytes]:
    header, b64 = uri.split(",", 1)
    mime = header.split(";", 1)[0].removeprefix("data:")
    return mime, base64.b64decode(b64)


# ---------------------------------------------------------------------------
# Fix 1: P0 — Backend 2D heatmap auto-transpose
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_hdf5_2d_heatmap_auto_transpose_and_direct_orientation(tmp_path: Path) -> None:
    h5_path = tmp_path / "maps.h5"
    x_vals = np.linspace(0.0, 0.5, 5, dtype=np.float64)
    y_vals = np.linspace(1.0, 8.0, 8, dtype=np.float64)
    # Stored as (len(x), len(y)) = (5, 8) -> needs transpose for x_dataset=x_vals, y_dataset=y_vals
    arr_xy = np.arange(5 * 8, dtype=np.float64).reshape((5, 8))
    # Stored as (len(y), len(x)) = (8, 5) -> direct orientation
    arr_yx = arr_xy.T.copy()
    # Square (6, 6) -> direct orientation must win (no transpose)
    sq_x = np.linspace(0.0, 5.0, 6, dtype=np.float64)
    sq_y = np.linspace(10.0, 15.0, 6, dtype=np.float64)
    arr_sq = np.arange(36, dtype=np.float64).reshape((6, 6))
    # 3D (2, 5, 8) sliced to 2D
    arr_3d = np.stack([arr_xy, arr_xy + 100.0], axis=0)

    with h5py.File(h5_path, "w") as fh:
        ds_x = fh.create_dataset("x_grid", data=x_vals)
        ds_x.attrs["label"] = "Axis X"
        ds_y = fh.create_dataset("y_grid", data=y_vals)
        ds_y.attrs["label"] = "Axis Y"
        fh.create_dataset("map_xy", data=arr_xy)
        fh.create_dataset("map_yx", data=arr_yx)
        fh.create_dataset("sq_x", data=sq_x)
        fh.create_dataset("sq_y", data=sq_y)
        fh.create_dataset("map_sq", data=arr_sq)
        fh.create_dataset("cube_xy", data=arr_3d)
        fh.create_dataset("bad_len", data=np.linspace(0.0, 1.0, 4, dtype=np.float64))

    # 1. Transposed case
    sl_t = slice_data_file(
        h5_path,
        dataset="/map_xy",
        x_dataset="/x_grid",
        y_dataset="/y_grid",
    )
    dumped_t = sl_t.model_dump(mode="json")
    assert dumped_t.get("transposed") is True
    assert sl_t.view_kind == "2d"
    assert sl_t.shape == [5, 8]
    assert sl_t.sliced_shape == [8, 5]
    assert sl_t.x_coords_2d == pytest.approx(x_vals.tolist())
    assert sl_t.y_coords_2d == pytest.approx(y_vals.tolist())
    assert sl_t.axis_labels == ["Axis Y", "Axis X"]
    assert sl_t.axis_names == ["/y_grid", "/x_grid"]
    assert sl_t.coords_inferred is False
    # Check element correspondence: grid_2d[yi][xi] == arr_xy[xi, yi]
    for xi in range(5):
        for yi in range(8):
            assert sl_t.grid_2d[yi][xi] == pytest.approx(float(arr_xy[xi, yi]))

    # 2. Direct orientation case (not transposed)
    sl_d = slice_data_file(
        h5_path,
        dataset="/map_yx",
        x_dataset="/x_grid",
        y_dataset="/y_grid",
    )
    assert not sl_d.model_dump(mode="json").get("transposed")
    assert sl_d.sliced_shape == [8, 5]
    assert sl_d.grid_2d == sl_t.grid_2d

    # 3. Square array stays direct (not transposed)
    sl_sq = slice_data_file(
        h5_path,
        dataset="/map_sq",
        x_dataset="/sq_x",
        y_dataset="/sq_y",
    )
    assert not sl_sq.model_dump(mode="json").get("transposed")
    assert sl_sq.grid_2d[0][1] == pytest.approx(float(arr_sq[0, 1]))

    # 4. 3D sliced down to 2D also auto-transposes
    sl_3d = slice_data_file(
        h5_path,
        dataset="/cube_xy",
        selection="1, :, :",
        x_dataset="/x_grid",
        y_dataset="/y_grid",
    )
    assert sl_3d.model_dump(mode="json").get("transposed") is True
    assert sl_3d.sliced_shape == [8, 5]
    assert sl_3d.grid_2d[3][2] == pytest.approx(float(arr_3d[1, 2, 3]))

    # 5. True mismatch still raises ValueError
    with pytest.raises(ValueError, match="does not match"):
        slice_data_file(
            h5_path,
            dataset="/map_xy",
            x_dataset="/bad_len",
            y_dataset="/y_grid",
        )


@pytest.mark.unit
@pytest.mark.skipif(
    not (DEMO_DIR / "runs" / "stage2b_offset_charge_sweep.h5").is_file()
    or not (DEMO_DIR / "runs" / "stage4b_window_certification.h5").is_file(),
    reason="Demo HDF5 binary files not present",
)
def test_demo_transposed_heatmap_views_resolve_readonly() -> None:
    svc = WorkbenchService(DEMO_DIR)
    for rel_view in (
        "lemmata/views/stage2b_pge3_1_map_wr7p0.yaml",
        "lemmata/views/stage4b_fine_window_map.yaml",
    ):
        view_spec = yaml.safe_load((DEMO_DIR / rel_view).read_text(encoding="utf-8"))
        src = view_spec["data_source"]
        sl = slice_data_file(
            DEMO_DIR / src["path"],
            dataset=src["dataset"],
            x_dataset=src["x_dataset"],
            y_dataset=src["y_dataset"],
        )
        assert sl.model_dump(mode="json").get("transposed") is True
        assert len(sl.grid_2d) == len(sl.y_coords_2d)
        assert len(sl.grid_2d[0]) == len(sl.x_coords_2d)

        resolved = svc.resolve_study_view(view_spec)
        assert resolved["view_kind"] == "2d"
        assert len(resolved["grid"]) == len(resolved["y_values"])
        assert len(resolved["grid"][0]) == len(resolved["x_values"])


# ---------------------------------------------------------------------------
# Fix 2: P2 — HDF5 coordinate inference
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_hdf5_explicit_coord_tokens_take_precedence_over_qualifiers(tmp_path: Path) -> None:
    h5_path = tmp_path / "coords.h5"
    with h5py.File(h5_path, "w") as fh:
        grp = fh.create_group("bench")
        grp.create_dataset("n_grid_chi", data=np.arange(12, dtype=np.float64))
        grp.create_dataset("chi_mhz", data=np.linspace(-2.0, -1.5, 12, dtype=np.float64))

        zgrp = fh.create_group("zoom")
        zgrp.create_dataset("n_zoom", data=np.linspace(10.0, 20.0, 15, dtype=np.float64))
        zgrp.create_dataset("quasi_ghz", data=np.zeros((15, 4), dtype=np.float64))

        # Strict non-coord containers/errors must NOT be misclassified as coordinates
        err_grp = fh.create_group("diag")
        err_grp.create_dataset("grid_error", data=np.linspace(1e-2, 1e-6, 9, dtype=np.float64))
        err_grp.create_dataset("sweep_loss", data=np.linspace(0.5, 0.1, 10, dtype=np.float64))
        err_grp.create_dataset("zoom_map", data=np.linspace(0.0, 1.0, 11, dtype=np.float64))

    insp = inspect_data_file(h5_path)
    by_path = {e.path: e for e in insp.entries}

    assert by_path["/bench/n_grid_chi"].is_coordinate is True
    assert by_path["/bench/chi_mhz"].is_coordinate is False
    assert by_path["/bench/chi_mhz"].axis_names == ["/bench/n_grid_chi"]
    assert by_path["/bench/chi_mhz"].coords_inferred is True

    assert by_path["/zoom/n_zoom"].is_coordinate is True
    assert by_path["/zoom/quasi_ghz"].axis_names == ["/zoom/n_zoom", ""]

    assert by_path["/diag/grid_error"].is_coordinate is False
    assert by_path["/diag/sweep_loss"].is_coordinate is False
    assert by_path["/diag/zoom_map"].is_coordinate is False


@pytest.mark.unit
@pytest.mark.skipif(
    not (DEMO_DIR / "runs" / "stage3_cqed_validation.h5").is_file()
    or not (DEMO_DIR / "runs" / "stage2a_floquet_models.h5").is_file(),
    reason="Demo HDF5 binary files not present",
)
def test_demo_hdf5_coord_inference_readonly() -> None:
    insp3 = inspect_data_file(DEMO_DIR / "runs" / "stage3_cqed_validation.h5")
    by_p3 = {e.path: e for e in insp3.entries}
    assert by_p3["/bench_7p00_ng0p00/n_grid_chi"].is_coordinate is True
    assert by_p3["/bench_7p00_ng0p00/chi1_mhz"].axis_names == ["/bench_7p00_ng0p00/n_grid_chi"]
    unresolved3 = [
        e.path for e in insp3.entries if not e.is_coordinate and any(a == "" for a in e.axis_names)
    ]
    assert unresolved3 == []

    insp2a = inspect_data_file(DEMO_DIR / "runs" / "stage2a_floquet_models.h5")
    by_p2a = {e.path: e for e in insp2a.entries}
    assert by_p2a["/zoom_wr7p00_ng0p25/n_zoom"].is_coordinate is True
    assert by_p2a["/zoom_wr7p00_ng0p25/quasi_ghz"].axis_names[0] == "/zoom_wr7p00_ng0p25/n_zoom"


# ---------------------------------------------------------------------------
# Fix 3: P1 — Lightweight `studies.progress` RPC & fast `workbench.overview`
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_studies_progress_and_overview_rpcs_do_zero_thumbnail_or_hdf5_work(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fig_path = tmp_path / "figs" / "big.png"
    _write_noisy_png(fig_path, 800, 500)
    h5_path = tmp_path / "runs" / "sweep.h5"
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_path, "w") as fh:
        fh.create_dataset("vals", data=np.arange(10, dtype=np.float64))

    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-active-1",
            name="stage1-running",
            status=RunStatus.RUNNING,
            tags=["study:Active Sweep"],
            figures=["figs/big.png"],
            hdf5_datasets=["runs/sweep.h5#/vals"],
            started_at="2026-12-24T10:00:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-done-1",
            name="stage1-done",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            tags=["study:Active Sweep"],
            figures=["figs/big.png"],
            started_at="2026-12-24T09:50:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-planned-1",
            name="stage2-plan",
            status=RunStatus.PLANNED,
            tags=["study:Planned Sweep"],
            started_at="2026-12-24T09:55:00+00:00",
        )
    )

    prog_dir = tmp_path / ".lemmata" / "progress"
    prog_dir.mkdir(parents=True, exist_ok=True)
    (prog_dir / "run-active-1.json").write_text(
        json.dumps(
            {
                "run_id": "run-active-1",
                "state": "running",
                "completed": 7,
                "total": 20,
                "pct": 35.0,
                "stage": "Sweeping bias",
                "started_at": "2026-12-24T10:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            title="Test claim with plot",
            status=EpistemicStatus.STALE,
            artifacts=[ArtifactRef(file="figs/big.png", role="figure")],
        ),
        actor="agent",
    )

    def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Heavy thumbnail/HDF5 helper must NOT be called")

    monkeypatch.setattr(service_formatting, "encode_image_data_uri", _boom)
    monkeypatch.setattr("lemmata_cli.service_base.encode_image_data_uri", _boom)
    monkeypatch.setattr("lemmata_cli.service_studies.inspect_data_file", _boom)

    prog = dispatch_canvas_rpc(tmp_path, "studies.progress", {})
    assert prog["has_active_runs"] is True
    assert set(prog["studies"].keys()) == {
        WorkbenchService._study_key_for_run(RunCard(run_id="x", name="x", tags=["study:Active Sweep"]))[0],
        WorkbenchService._study_key_for_run(RunCard(run_id="y", name="y", tags=["study:Planned Sweep"]))[0],
    }
    active_sid = WorkbenchService._study_key_for_run(
        RunCard(run_id="x", name="x", tags=["study:Active Sweep"])
    )[0]
    planned_sid = WorkbenchService._study_key_for_run(
        RunCard(run_id="y", name="y", tags=["study:Planned Sweep"])
    )[0]
    assert prog["studies"][active_sid]["run_count"] == 2
    assert prog["studies"][active_sid]["planned_count"] == 0
    assert prog["studies"][active_sid]["running_count"] == 1
    assert prog["studies"][active_sid]["live_progress"]["completed"] == 7
    assert prog["studies"][active_sid]["live_progress"]["total"] == 20
    assert prog["studies"][active_sid]["live_progress"]["pct"] == 35.0
    assert prog["studies"][active_sid]["live_progress"]["stage"] == "Sweeping bias"

    assert prog["studies"][planned_sid]["run_count"] == 1
    assert prog["studies"][planned_sid]["planned_count"] == 1
    assert prog["studies"][planned_sid]["running_count"] == 0
    assert prog["studies"][planned_sid]["live_progress"] is None

    overview = dispatch_canvas_rpc(tmp_path, "workbench.overview", {})
    assert overview["studies_count"] == 2
    assert overview["runs_count"] == 3
    assert overview["claims_count"] == 1
    assert overview["stale_claims"] == 1
    assert overview["edges_count"] == 0

    # Mark active run complete -> has_active_runs becomes False
    store.log_run(
        RunCard(
            run_id="run-active-1",
            name="stage1-running",
            status=RunStatus.SUCCESS,
            tags=["study:Active Sweep"],
            started_at="2026-12-24T10:00:00+00:00",
        )
    )
    (prog_dir / "run-active-1.json").unlink()
    prog_idle = dispatch_canvas_rpc(tmp_path, "studies.progress", {})
    assert prog_idle["has_active_runs"] is False
    assert prog_idle["studies"][active_sid]["running_count"] == 0


# ---------------------------------------------------------------------------
# Fix 4: P1 — Base64 PNG payload bloat & duplicate elimination
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_thumbnail_compression_caps_size_and_never_exceeds_original(tmp_path: Path) -> None:
    big_png = tmp_path / "figs" / "dense_heatmap.png"
    big_orig_size = _write_noisy_png(big_png, 1600, 1000)

    uri_big = service_formatting.encode_image_data_uri(big_png, workspace=tmp_path)
    assert uri_big is not None
    mime_big, raw_big = _decode_data_uri_bytes(uri_big)
    assert mime_big in {"image/jpeg", "image/png"}
    assert len(raw_big) < big_orig_size * 0.25
    with Image.open(io.BytesIO(raw_big)) as thumb_img:
        assert thumb_img.width <= 480

    tiny_png = tmp_path / "figs" / "tiny_flat.png"
    tiny_orig_size = _write_tiny_flat_png(tiny_png, 32, 32)
    uri_tiny = service_formatting.encode_image_data_uri(tiny_png, workspace=tmp_path)
    assert uri_tiny is not None
    _, raw_tiny = _decode_data_uri_bytes(uri_tiny)
    assert len(raw_tiny) <= tiny_orig_size


@pytest.mark.unit
def test_studies_list_detail_and_kg_graph_eliminate_duplicate_base64(tmp_path: Path) -> None:
    fig1 = tmp_path / "figs" / "plot1.png"
    fig2 = tmp_path / "figs" / "plot2.png"
    _write_noisy_png(fig1, 1400, 900)
    _write_noisy_png(fig2, 1400, 900)

    store = LemmataRunStore(tmp_path)
    for idx, (val, fig_rel) in enumerate(((1.0, "figs/plot1.png"), (2.0, "figs/plot2.png"))):
        store.log_run(
            RunCard(
                run_id=f"run-fig-{idx}",
                name=f"pt-{idx}",
                status=RunStatus.SUCCESS,
                overall_health=HealthStatus.PASS,
                parameters=ParameterSplit(physical={"bias": val}),
                observables={"gap_GHz": 5.0 + val * 0.1},
                figures=[fig_rel],
                tags=["study:Payload Dedup Study"],
            )
        )

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-FIG",
            title="Claim with two figures",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[
                ArtifactRef(file="figs/plot1.png", role="figure"),
                ArtifactRef(file="figs/plot2.png", role="figure"),
            ],
        ),
        actor="agent",
    )

    svc = WorkbenchService(tmp_path)
    listed = svc.list_studies()
    study_card = listed["studies"][0]
    assert isinstance(study_card["thumbnail_data_uri"], str)
    assert study_card["thumbnail_data_uri"].startswith("data:image/")
    assert len(study_card["figure_items"]) == 2
    for item in study_card["figure_items"]:
        assert item.get("data_uri") is None
        assert item["path"].startswith("figs/")
        assert item["full_url"].startswith("/api/file?path=")

    detail = svc.get_study_detail(study_card["study_id"])
    assert detail is not None
    assert "gallery" not in detail
    assert len(detail["figure_items"]) == 2
    assert all(isinstance(g.get("data_uri"), str) for g in detail["figure_items"])
    # Dead backend `heatmaps` and `stepper_axes` precomputation was removed
    assert "stepper_axes" not in detail
    assert "heatmaps" not in detail

    kg = svc.get_knowledge_graph()
    node = next(n for n in kg["nodes"] if n["id"] == "C-FIG")
    assert node["plot_thumbnail"] is None
    assert len(node["figure_previews"]) == 2
    for fp in node["figure_previews"]:
        assert isinstance(fp["data_uri"], str) and fp["data_uri"].startswith("data:image/")
    # No duplicate base64 on artifacts[*].thumbnail_data_uri when already in figure_previews
    for art in node["artifacts"]:
        assert art["thumbnail_data_uri"] is None


# ---------------------------------------------------------------------------
# Fix 5: P1 — Empty `lemmata track` wrapper run superseding & study health
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_track_run_exports_tracked_run_id_env_and_wrapper_tag(tmp_path: Path) -> None:
    script = tmp_path / "scripts" / "check_env.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    out_file = tmp_path / "env_dump.json"
    script.write_text(
        "import json, os\n"
        "from pathlib import Path\n"
        "Path('env_dump.json').write_text(json.dumps({\n"
        "    'LEMMATA_RUN_ID': os.environ.get('LEMMATA_RUN_ID'),\n"
        "    'LEMMATA_TRACKED_RUN_ID': os.environ.get('LEMMATA_TRACKED_RUN_ID'),\n"
        "}))\n",
        encoding="utf-8",
    )

    proc = subprocess.run(
        [_resolve_lemmata_cli(), "track", "--study", "Env Wrapper Study", "--", "scripts/check_env.py"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    m = re.search(r"^LEMMATA_RUN_ID=(run-[0-9a-f]+)$", proc.stdout, re.MULTILINE)
    assert m is not None
    run_id = m.group(1)

    dumped = json.loads(out_file.read_text(encoding="utf-8"))
    assert dumped["LEMMATA_RUN_ID"] == run_id
    assert dumped["LEMMATA_TRACKED_RUN_ID"] == run_id

    card = LemmataRunStore(tmp_path).get_run(run_id)
    assert card is not None
    assert "track_run_wrapper" in card.tags
    assert "study:Env Wrapper Study" in card.tags


@pytest.mark.unit
def test_empty_wrapper_run_superseded_preserves_constant_params_coverage_and_passed_count(
    tmp_path: Path,
) -> None:
    store = LemmataRunStore(tmp_path)
    # Study A: 1 failed crash + 1 legacy untagged empty wrapper + 1 tagged wrapper + 1 verified pass run
    store.log_run(
        RunCard(
            run_id="run-fail-0",
            name="stage2_sim",
            status=RunStatus.FAILED,
            overall_health=HealthStatus.FAIL,
            tags=["study:Floquet Sweep"],
            started_at="2026-12-24T10:00:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-wrap-legacy",
            name="stage2_sim",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.UNVERIFIED,
            tags=["study:Floquet Sweep"],
            started_at="2026-12-24T10:01:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-wrap-tagged",
            name="stage2_sim",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.UNVERIFIED,
            parameters=ParameterSplit(physical={"E_J": 14.0}),
            tags=["study:Floquet Sweep", "track_run_wrapper"],
            started_at="2026-12-24T10:02:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-real-pass",
            name="stage2_sim",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(
                physical={"E_J": 14.0, "E_C": 0.28},
                numerical={"n_cut": 50},
            ),
            observables={"n_crit": 42.5},
            coverage=RegimeCoverage(total_points=20, converged_points=20),
            figures=["figs/sweep.png"],
            tags=["study:Floquet Sweep"],
            started_at="2026-12-24T10:03:00+00:00",
        )
    )

    # Study B: lone empty wrapper (not superseded!)
    store.log_run(
        RunCard(
            run_id="run-lone-wrap",
            name="orphan_script",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.UNVERIFIED,
            tags=["study:Lone Wrapper", "track_run_wrapper"],
            started_at="2026-12-24T10:04:00+00:00",
        )
    )

    # Study C: 2 passing runs, 1 converged + 1 pass without full convergence coverage -> passed_count=2
    store.log_run(
        RunCard(
            run_id="run-c-1",
            name="coarse",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(physical={"E_J": 14.0, "stage": "coarse"}),
            observables={"window_MHz": 100.0},
            coverage=RegimeCoverage(total_points=10, converged_points=10),
            tags=["study:Window Cert"],
            started_at="2026-12-24T10:05:00+00:00",
        )
    )
    store.log_run(
        RunCard(
            run_id="run-c-2",
            name="fine",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(physical={"E_J": 14.0, "stage": "fine"}),
            observables={"window_MHz": 95.0},
            tags=["study:Window Cert"],
            started_at="2026-12-24T10:06:00+00:00",
        )
    )

    svc = WorkbenchService(tmp_path)
    by_title = {s["title"]: s for s in svc.list_studies(include_thumbnails=False)["studies"]}

    floq = by_title["Floquet Sweep"]
    assert floq["overall_health"] == "pass"
    assert floq["coverage_pct"] == 100.0
    assert floq["unchecked_count"] == 0
    assert floq["converged_count"] == 1
    assert floq["passed_count"] == 1
    assert floq["superseded_failed_count"] == 1
    assert floq["superseded_wrapper_count"] == 2
    assert floq["constant_params"] == {"E_C": 0.28, "E_J": 14.0, "num.n_cut": 50}

    lone = by_title["Lone Wrapper"]
    assert lone["overall_health"] == "unverified"
    assert lone["unchecked_count"] == 1
    assert lone["passed_count"] == 0
    assert lone["superseded_wrapper_count"] == 0

    cert = by_title["Window Cert"]
    assert cert["passed_count"] == 2
    assert cert["converged_count"] == 1


# ---------------------------------------------------------------------------
# Fix 6: P1 — KG structural audit blind spots
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_kg_audit_detects_mixed_causal_cycles_and_allows_aligned_antiparallel(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("# Detailed physics note\n" + ("content " * 40), encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    for cid, kind in (("Q1", ClaimKind.QUESTION), ("A1", ClaimKind.ASSUMPTION), ("C1", ClaimKind.NUMERIC)):
        eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=kind,
                title=f"Node {cid}",
                status=EpistemicStatus.ACCEPTED,
                priority=ClaimPriority.CORE if cid != "Q1" else ClaimPriority.SUPPORTING,
                priority_rationale="Core test node" if cid != "Q1" else "",
                cluster="Cluster A" if cid != "C1" else "Cluster B",
                artifacts=[ArtifactRef(file="note.md")],
            ),
            actor="agent",
        )
    # Mixed causal cycle: Q1 -> A1 (via A1 depends_on Q1) -> C1 (via C1 depends_on A1) -> Q1 (via C1 supports Q1)
    eng.add_edge(KnowledgeEdge(source="A1", target="Q1", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C1", target="A1", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C1", target="Q1", kind=EdgeKind.SUPPORTS))

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.cycle_nodes == []
    assert audit.causal_cycle_ids == ["A1", "C1", "Q1"]
    assert audit.has_dependency_cycle is True
    assert any("Mixed causal cycle" in msg for msg in audit.issues)

    # Removing C1 --supports--> Q1 and adding aligned antiparallel (A1 supports C1, C1 depends_on A1) is NOT a cycle
    eng.remove_edge("C1", "Q1", EdgeKind.SUPPORTS)
    eng.add_edge(KnowledgeEdge(source="A1", target="C1", kind=EdgeKind.SUPPORTS))
    audit_clean = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit_clean.causal_cycle_ids == []
    assert audit_clean.has_dependency_cycle is False


@pytest.mark.unit
def test_kg_audit_auto_derives_topological_core_order(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("# Detailed physics note\n" + ("content " * 40), encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    for cid, cluster in (
        ("C1", "Foundations"),
        ("C2", "Foundations"),
        ("C3", "Results"),
        ("C4", "Results"),
    ):
        eng.upsert_node(
            ClaimNode(
                id=cid,
                title=f"Core {cid}",
                status=EpistemicStatus.ACCEPTED,
                priority=ClaimPriority.CORE,
                cluster=cluster,
                artifacts=[ArtifactRef(file="note.md")],
            ),
            actor="agent",
        )
    eng.add_edge(KnowledgeEdge(source="C2", target="C1", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C3", target="C2", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="C4", target="C3", kind=EdgeKind.DEPENDS_ON))

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.core_spine_ids == ["C1", "C2", "C3", "C4"]
    assert audit.spine_order_issues == []

    # Service payload exposes auto-derived 1-indexed `core_order`
    kg = WorkbenchService(tmp_path).get_knowledge_graph()
    by_id = {n["id"]: n for n in kg["nodes"]}
    assert [by_id[cid]["core_order"] for cid in ("C1", "C2", "C3", "C4")] == [1, 2, 3, 4]


@pytest.mark.unit
def test_kg_audit_detects_monolithic_single_cluster_collapse(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("# Detailed physics note\n" + ("content " * 40), encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    for i in range(1, 6):
        eng.upsert_node(
            ClaimNode(
                id=f"N-{i}",
                title=f"Claim {i}",
                status=EpistemicStatus.ACCEPTED,
                priority=ClaimPriority.CORE if i == 1 else ClaimPriority.SUPPORTING,
                priority_rationale="Root" if i == 1 else "",
                cluster="Monolith",
                artifacts=[ArtifactRef(file="note.md")],
            ),
            actor="agent",
        )
    # 5 claims in 1 cluster -> below threshold of 6
    audit5 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert not any("Monolithic single-cluster" in msg for msg in audit5.cluster_hygiene_issues)

    # 6th claim in same cluster -> triggers monolithic single-cluster collapse!
    eng.upsert_node(
        ClaimNode(
            id="N-6",
            title="Claim 6",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.SUPPORTING,
            cluster="Monolith",
            artifacts=[ArtifactRef(file="note.md")],
        ),
        actor="agent",
    )
    audit6 = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert any("Monolithic single-cluster" in msg and "Monolith" in msg for msg in audit6.cluster_hygiene_issues)
    assert any("Cluster hygiene issues" in msg for msg in audit6.issues)

    # Split into 2 clusters -> resolves monolithic collapse
    n6 = eng.get_node("N-6")
    assert n6 is not None
    eng.upsert_node(n6.model_copy(update={"cluster": "Validation"}), actor="agent")
    audit_split = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert not any("Monolithic single-cluster" in msg for msg in audit_split.cluster_hygiene_issues)


@pytest.mark.unit
def test_demo_read_only_payload_and_audit_sanity(five_study_demo: Path) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_thumbs = Path(tmpdir)
        with patch.object(WorkbenchService, "_thumbs_dir", property(lambda self: tmp_thumbs)):
            sl = dispatch_canvas_rpc(five_study_demo, "studies.list", {})
            kg = dispatch_canvas_rpc(five_study_demo, "kg.graph", {})
            kf = dispatch_canvas_rpc(five_study_demo, "kg.feed", {})
            prog = dispatch_canvas_rpc(five_study_demo, "studies.progress", {})

            assert len(json.dumps(sl).encode("utf-8")) < 120 * 1024
            assert len(json.dumps(kg).encode("utf-8")) < 350 * 1024
            assert len(json.dumps(kf).encode("utf-8")) < 30 * 1024
            assert "items" not in kf
            assert prog["has_active_runs"] is False
            assert len(prog["studies"]) == len(sl["studies"]) >= 5

            # All active studies in the demo have resolved verification status and populated constants
            for s in sl["studies"]:
                assert s["unchecked_count"] == 0
                assert s["overall_health"] == "pass"
                assert s["hdf5_datasets"] == []
                assert s["hdf5_files"] == []

    audit = analyze_knowledge_graph(five_study_demo, include_corpus_coverage=False)
    assert audit.total_claims >= 5
    assert audit.has_dependency_cycle is False
    assert len(audit.cluster_counts) >= 2


@pytest.mark.unit
def test_kg_audit_supersedes_aligned_with_dependency_chain_is_acyclic(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("# Detailed physics note\n" + ("content " * 40), encoding="utf-8")

    eng = KnowledgeGraphEngine(tmp_path)
    specs = (
        ("BASE-01", ClaimKind.NUMERIC, EpistemicStatus.SUPERSEDED, ClaimPriority.ARCHIVED, "Baseline"),
        ("GEOM-02", ClaimKind.NUMERIC, EpistemicStatus.ACCEPTED, ClaimPriority.SUPPORTING, "Diagnostics"),
        ("OBST-02", ClaimKind.ANALYTIC, EpistemicStatus.ACCEPTED, ClaimPriority.SUPPORTING, "Bounds"),
        ("CERT-02", ClaimKind.NUMERIC, EpistemicStatus.ACCEPTED, ClaimPriority.CORE, "Bounds"),
    )
    for cid, kind, status, priority, cluster in specs:
        eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=kind,
                title=f"Node {cid}",
                status=status,
                priority=priority,
                priority_rationale="Test rationale" if priority != ClaimPriority.SUPPORTING else "",
                cluster=cluster,
                artifacts=[ArtifactRef(file="note.md")],
            ),
            actor="agent",
        )
    eng.add_edge(KnowledgeEdge(source="GEOM-02", target="BASE-01", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="GEOM-02", target="OBST-02", kind=EdgeKind.SUPPORTS))
    eng.add_edge(KnowledgeEdge(source="CERT-02", target="OBST-02", kind=EdgeKind.DEPENDS_ON))
    eng.add_edge(KnowledgeEdge(source="CERT-02", target="BASE-01", kind=EdgeKind.SUPERSEDES))

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.causal_cycle_ids == []
    assert audit.has_dependency_cycle is False

    from lemmata_kg.organizer import derive_core_order

    core_nodes = [
        ClaimNode(
            id="OLD-CORE",
            kind=ClaimKind.NUMERIC,
            title="Initial core bound",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="Baseline core result",
            artifacts=[ArtifactRef(file="note.md")],
        ),
        ClaimNode(
            id="NEW-CORE",
            kind=ClaimKind.NUMERIC,
            title="Refined core bound",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            priority_rationale="Superseding core result",
            artifacts=[ArtifactRef(file="note.md")],
        ),
    ]
    core_edges = [KnowledgeEdge(source="NEW-CORE", target="OLD-CORE", kind=EdgeKind.SUPERSEDES)]
    assert derive_core_order(core_nodes, core_edges) == ["OLD-CORE", "NEW-CORE"]

    eng.remove_edge("CERT-02", "BASE-01", EdgeKind.SUPERSEDES)
    eng.add_edge(KnowledgeEdge(source="BASE-01", target="CERT-02", kind=EdgeKind.SUPERSEDES))
    audit_rev = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert "BASE-01" in audit_rev.causal_cycle_ids
    assert "CERT-02" in audit_rev.causal_cycle_ids
    assert audit_rev.has_dependency_cycle is True
