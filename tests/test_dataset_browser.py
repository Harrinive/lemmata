"""Behavioral tests for Phase 1 physics data inspection contracts and unified dataset browser."""

from __future__ import annotations

import json
import math
from pathlib import Path

import h5py
import numpy as np
import pytest
from lemmata_core import (
    DataEntryInfo,
    DataFileInspection,
    DatasetSlicePayload,
    InlineSeriesSpec,
    InspectorCard,
    InspectorParamSpec,
    InspectorRunResult,
    ReferenceLineSpec,
    RunCard,
    StudyInspectorSpec,
    StudyViewSpec,
)
from lemmata_runs import inspect_data_file, slice_data_file
from pydantic import ValidationError


@pytest.mark.unit
def test_hdf5_1d_float_inspect_slice_and_downsample(tmp_path: Path) -> None:
    h5_path = tmp_path / "spectrum.h5"
    flux = np.linspace(0.0, 1.0, 1000, dtype=np.float64)
    with h5py.File(h5_path, "w") as fh:
        ds = fh.create_dataset("energies/f01", data=flux)
        ds.attrs["units"] = "GHz"

    inspection = inspect_data_file(h5_path, display_path="runs/spectrum.h5")
    assert inspection.file_path == "runs/spectrum.h5"
    assert inspection.name == "spectrum.h5"
    assert inspection.format == "hdf5"
    assert inspection.error is None
    assert len(inspection.entries) == 1
    entry = inspection.entries[0]
    assert entry.path == "/energies/f01"
    assert entry.shape == [1000]
    assert entry.dtype == "float64"
    assert entry.is_complex is False
    assert entry.ndim == 1
    assert entry.kind == "array"
    assert entry.attrs["units"] == "GHz"

    sliced = slice_data_file(h5_path, "/energies/f01", max_points_1d=200)
    assert sliced.view_kind == "1d"
    assert sliced.shape == [1000]
    assert sliced.sliced_shape == [1000]
    assert sliced.downsampled is True
    assert len(sliced.values_1d) == 200
    assert len(sliced.coords_1d) == 200
    assert sliced.coords_1d[:3] == [0.0, 5.0, 10.0]
    assert sliced.min_value == pytest.approx(0.0)
    assert sliced.max_value == pytest.approx(1.0)
    assert sliced.mean_value == pytest.approx(0.5)
    assert sliced.attrs["units"] == "GHz"


@pytest.mark.unit
def test_hdf5_2d_complex128_modes(tmp_path: Path) -> None:
    h5_path = tmp_path / "wavefunction.h5"
    grid = np.array(
        [
            [3.0 + 4.0j, 0.0 + 2.0j],
            [-1.0 + 0.0j, 1.0 - 1.0j],
        ],
        dtype=np.complex128,
    )
    with h5py.File(h5_path, "w") as fh:
        fh.create_dataset("psi", data=grid)

    inspection = inspect_data_file(h5_path)
    assert inspection.entries[0].is_complex is True
    assert inspection.entries[0].dtype == "complex128"

    mag = slice_data_file(h5_path, "/psi", complex_mode="magnitude")
    assert mag.view_kind == "2d"
    assert mag.is_complex is True
    assert mag.downsampled is False
    assert mag.grid_2d[0][0] == pytest.approx(5.0)
    assert mag.grid_2d[0][1] == pytest.approx(2.0)
    assert mag.grid_2d[1][0] == pytest.approx(1.0)
    assert mag.grid_2d[1][1] == pytest.approx(math.sqrt(2.0))
    assert mag.x_coords_2d == [0.0, 1.0]
    assert mag.y_coords_2d == [0.0, 1.0]

    phase = slice_data_file(h5_path, "/psi", complex_mode="phase")
    assert phase.grid_2d[0][1] == pytest.approx(math.pi / 2)
    assert phase.grid_2d[1][0] == pytest.approx(math.pi)
    assert phase.grid_2d[1][1] == pytest.approx(-math.pi / 4)

    real = slice_data_file(h5_path, "/psi", complex_mode="real")
    assert real.grid_2d == [[3.0, 0.0], [-1.0, 1.0]]

    imag = slice_data_file(h5_path, "/psi", complex_mode="imag")
    assert imag.grid_2d == [[4.0, 2.0], [0.0, -1.0]]

    both = slice_data_file(h5_path, "/psi", complex_mode="both")
    assert both.grid_2d == mag.grid_2d


@pytest.mark.unit
def test_hdf5_4d_auto_slice_and_2d_downsampling(tmp_path: Path) -> None:
    h5_path = tmp_path / "tensor4d.h5"
    arr = np.arange(2 * 3 * 128 * 96, dtype=np.float64).reshape((2, 3, 128, 96))
    with h5py.File(h5_path, "w") as fh:
        fh.create_dataset("rho", data=arr)

    sliced = slice_data_file(h5_path, "/rho", selection=":", max_grid_2d=64)
    assert sliced.selection == "0,0,:,:"
    assert sliced.shape == [2, 3, 128, 96]
    assert sliced.sliced_shape == [128, 96]
    assert sliced.view_kind == "2d"
    assert sliced.downsampled is True
    assert len(sliced.grid_2d) == 64
    assert len(sliced.grid_2d[0]) == 48
    assert sliced.y_coords_2d[:3] == [0.0, 2.0, 4.0]
    assert sliced.x_coords_2d[:3] == [0.0, 2.0, 4.0]
    assert sliced.grid_2d[1][1] == pytest.approx(float(arr[0, 0, 2, 2]))

    explicit = slice_data_file(h5_path, "/rho", selection="1,2,10:15,20:24", max_grid_2d=64)
    assert explicit.selection == "1,2,10:15,20:24"
    assert explicit.sliced_shape == [5, 4]
    assert explicit.downsampled is False
    assert explicit.y_coords_2d == [10.0, 11.0, 12.0, 13.0, 14.0]
    assert explicit.x_coords_2d == [20.0, 21.0, 22.0, 23.0]
    assert explicit.grid_2d[0][0] == pytest.approx(float(arr[1, 2, 10, 20]))


@pytest.mark.unit
def test_hdf5_nan_and_inf_are_rfc8259_json_safe(tmp_path: Path) -> None:
    h5_path = tmp_path / "nonfinite.h5"
    real_arr = np.array([1.0, np.nan, np.inf, -np.inf, 3.0], dtype=np.float64)
    complex_arr = np.array(
        [1.0 + 0.0j, complex(1.0, np.nan), complex(np.inf, 2.0), 3.0 + 4.0j],
        dtype=np.complex128,
    )
    with h5py.File(h5_path, "w") as fh:
        fh.create_dataset("real_vals", data=real_arr)
        fh.create_dataset("complex_vals", data=complex_arr)

    real_slice = slice_data_file(h5_path, "/real_vals")
    assert real_slice.has_nan is True
    assert real_slice.has_inf is True
    assert real_slice.values_1d == [1.0, None, None, None, 3.0]
    assert real_slice.min_value == pytest.approx(1.0)
    assert real_slice.max_value == pytest.approx(3.0)
    assert real_slice.mean_value == pytest.approx(2.0)
    json.dumps(real_slice.model_dump(), allow_nan=False)

    complex_slice = slice_data_file(h5_path, "/complex_vals", complex_mode="magnitude")
    assert complex_slice.has_nan is True
    assert complex_slice.has_inf is True
    assert complex_slice.values_1d[0] == pytest.approx(1.0)
    assert complex_slice.values_1d[1] is None
    assert complex_slice.values_1d[2] is None
    assert complex_slice.values_1d[3] == pytest.approx(5.0)
    json.dumps(complex_slice.model_dump(), allow_nan=False)


@pytest.mark.unit
def test_npz_multiple_arrays_complex64_and_explicit_selection(tmp_path: Path) -> None:
    npz_path = tmp_path / "floquet.npz"
    freqs = np.array([4.1, 4.2, 4.3, 4.4], dtype=np.float32)
    amplitudes = np.array(
        [[1.0 + 0.0j, 0.0 + 1.0j, -1.0 + 0.0j], [2.0 + 0.0j, 0.0 - 2.0j, 3.0 + 4.0j]],
        dtype=np.complex64,
    )
    np.savez(npz_path, freqs=freqs, amplitudes=amplitudes)

    inspection = inspect_data_file(npz_path)
    assert inspection.format == "npz"
    assert inspection.error is None
    assert [e.path for e in inspection.entries] == ["/amplitudes", "/freqs"]
    assert inspection.entries[0].is_complex is True
    assert inspection.entries[0].dtype == "complex64"
    assert inspection.entries[1].shape == [4]

    row_slice = slice_data_file(
        npz_path,
        "/amplitudes",
        selection="1,:",
        complex_mode="magnitude",
    )
    assert row_slice.format == "npz"
    assert row_slice.view_kind == "1d"
    assert row_slice.is_complex is True
    assert row_slice.values_1d == pytest.approx([2.0, 2.0, 5.0])
    assert row_slice.coords_1d == [0.0, 1.0, 2.0]

    imag_slice = slice_data_file(npz_path, "amplitudes", selection="1,1", complex_mode="imag")
    assert imag_slice.view_kind == "scalar"
    assert imag_slice.scalar_value == pytest.approx(-2.0)


@pytest.mark.unit
def test_npy_and_pickle_rejection(tmp_path: Path) -> None:
    npy_path = tmp_path / "trace.npy"
    np.save(npy_path, np.array([10.0, 20.0, 30.0], dtype=np.float64))

    inspection = inspect_data_file(npy_path)
    assert inspection.format == "npy"
    assert inspection.error is None
    assert inspection.entries[0].path == "/array"
    assert inspection.entries[0].shape == [3]

    sliced = slice_data_file(npy_path)
    assert sliced.dataset_path == "/array"
    assert sliced.values_1d == [10.0, 20.0, 30.0]

    pickled_npy = tmp_path / "evil.npy"
    np.save(pickled_npy, np.array([{"payload": 1}], dtype=object), allow_pickle=True)
    pickled_inspect = inspect_data_file(pickled_npy)
    assert pickled_inspect.error is not None
    assert "pickle" in pickled_inspect.error.lower()
    assert pickled_inspect.entries == []
    with pytest.raises(ValueError, match="pickle"):
        slice_data_file(pickled_npy)

    pickled_npz = tmp_path / "evil.npz"
    np.savez(
        pickled_npz,
        safe=np.array([1.0, 2.0]),
        unsafe=np.array([{"payload": 1}], dtype=object),
    )
    npz_inspect = inspect_data_file(pickled_npz)
    assert npz_inspect.error is not None
    assert "pickle" in npz_inspect.error.lower()
    assert [e.path for e in npz_inspect.entries] == ["/safe"]
    with pytest.raises(ValueError, match="pickle"):
        slice_data_file(pickled_npz, "/unsafe")


@pytest.mark.unit
def test_csv_and_tsv_table_and_column_slice(tmp_path: Path) -> None:
    csv_path = tmp_path / "sweep.csv"
    lines = ["flux,chi_MHz,label"]
    for i in range(25):
        val = "nan" if i == 3 else f"{-0.5 - 0.1 * i:.2f}"
        lines.append(f"{i * 0.05:.2f},{val},pt_{i}")
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    inspection = inspect_data_file(csv_path)
    assert inspection.format == "csv"
    assert inspection.error is None
    assert len(inspection.entries) == 1
    assert inspection.entries[0].kind == "table"
    assert inspection.entries[0].columns == ["flux", "chi_MHz", "label"]
    assert inspection.entries[0].shape == [25, 3]

    table = slice_data_file(csv_path, max_table_rows=10)
    assert table.view_kind == "table"
    assert table.truncated is True
    assert table.shape == [25, 3]
    assert table.sliced_shape == [10, 3]
    assert table.table_columns == ["flux", "chi_MHz", "label"]
    assert table.table_rows[0]["flux"] == pytest.approx(0.0)
    assert table.table_rows[0]["chi_MHz"] == pytest.approx(-0.5)
    assert table.table_rows[0]["label"] == "pt_0"
    json.dumps(table.model_dump(), allow_nan=False)

    col_slice = slice_data_file(csv_path, "chi_MHz", selection="0:6")
    assert col_slice.view_kind == "1d"
    assert col_slice.dataset_path == "/chi_MHz"
    assert col_slice.has_nan is True
    assert col_slice.values_1d[3] is None
    assert col_slice.values_1d[0] == pytest.approx(-0.5)
    assert col_slice.coords_1d == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    json.dumps(col_slice.model_dump(), allow_nan=False)

    tsv_path = tmp_path / "metrics.tsv"
    tsv_path.write_text("step\tenergy\n0\t1.25\n1\t0.75\n", encoding="utf-8")
    tsv_slice = slice_data_file(tsv_path)
    assert tsv_slice.view_kind == "table"
    assert tsv_slice.table_columns == ["step", "energy"]
    assert tsv_slice.table_rows[1]["energy"] == pytest.approx(0.75)


@pytest.mark.unit
def test_json_table_1d_and_bounded_summary(tmp_path: Path) -> None:
    json_path = tmp_path / "results.json"
    payload = {
        "rows": [{"flux": 0.1 * i, "f01": 4.0 + 0.01 * i} for i in range(15)],
        "trace": [1.0, 2.0, 3.0, 4.0, 5.0],
        "meta": {"solver": "floquet", "items": list(range(30))},
    }
    json_path.write_text(json.dumps(payload), encoding="utf-8")

    inspection = inspect_data_file(json_path)
    assert inspection.format == "json"
    by_path = {entry.path: entry for entry in inspection.entries}
    assert by_path["/rows"].kind == "table"
    assert by_path["/rows"].columns == ["flux", "f01"]
    assert by_path["/trace"].kind == "array"
    assert by_path["/trace"].shape == [5]
    assert by_path["/meta"].kind == "json"

    table = slice_data_file(json_path, "/rows", max_table_rows=5)
    assert table.view_kind == "table"
    assert table.truncated is True
    assert len(table.table_rows) == 5
    assert table.table_rows[2]["flux"] == pytest.approx(0.2)

    trace = slice_data_file(json_path, "/trace", selection="1:4")
    assert trace.view_kind == "1d"
    assert trace.values_1d == [2.0, 3.0, 4.0]
    assert trace.coords_1d == [1.0, 2.0, 3.0]

    meta = slice_data_file(json_path, "/meta", max_table_rows=4)
    assert meta.view_kind == "json"
    assert meta.truncated is True
    assert len(meta.scalar_value["items"]) == 4


@pytest.mark.unit
def test_phase1_pydantic_contracts_and_runcard_backward_compat() -> None:
    legacy_card = RunCard(run_id="r-001", name="legacy-run")
    assert legacy_card.data_files == []
    assert legacy_card.custom_views == []
    assert legacy_card.inspectors == []

    enriched = RunCard(
        run_id="r-002",
        name="enriched-run",
        data_files=["runs/spectrum.h5"],
        custom_views=["views/chi_vs_flux.yaml"],
        inspectors=["inspectors/floquet_branch.py"],
    )
    assert enriched.data_files == ["runs/spectrum.h5"]
    assert enriched.custom_views == ["views/chi_vs_flux.yaml"]
    assert enriched.inspectors == ["inspectors/floquet_branch.py"]

    view = StudyViewSpec(
        id="chi-sweep",
        title="Dispersive shift vs flux",
        kind="curve",
        x="flux",
        y=["chi_MHz"],
        reference_lines=[ReferenceLineSpec(axis="y", value=0.0, label="zero crossing")],
        series=[
            InlineSeriesSpec(
                label="N_cut=40",
                x=[0.0, 0.25, 0.5],
                y=[-1.2, None, 0.4],
                y_err=[0.05, None, 0.02],
            )
        ],
    )
    assert view.x_scale == "linear"
    assert view.reference_lines[0].style == "dashed"

    with pytest.raises(ValidationError):
        StudyViewSpec.model_validate({"id": "bad", "title": "Bad", "kind": "pie"})

    inspector = StudyInspectorSpec(
        id="floquet-inspector",
        name="Floquet Branch Inspector",
        path="inspectors/floquet.py",
        kind="marimo",
        params=[
            InspectorParamSpec(
                name="n_photons",
                label="Photon number",
                kind="slider",
                default=10,
                min=0,
                max=100,
                step=1,
            )
        ],
    )
    assert inspector.params[0].kind == "slider"

    card = InspectorCard(
        kind="metrics",
        title="Branch summary",
        metrics={"critical_n": 42, "converged": True},
    )
    result = InspectorRunResult(
        inspector_id=inspector.id,
        title=inspector.name,
        cards=[card],
        duration_ms=12.5,
    )
    assert result.ok is True
    assert result.cards[0].metrics["critical_n"] == 42

    with pytest.raises(ValidationError):
        InspectorCard.model_validate({"kind": "unsupported"})

    entry = DataEntryInfo(path="/a", shape=[2], dtype="float64", nbytes=16)
    insp = DataFileInspection(
        file_path="a.h5",
        name="a.h5",
        format="hdf5",
        size_bytes=1024,
        entries=[entry],
    )
    slice_payload = DatasetSlicePayload(
        file_path="a.h5",
        dataset_path="/a",
        format="hdf5",
        selection=":",
        shape=[2],
        sliced_shape=[2],
        dtype="float64",
    )
    assert insp.entries[0].path == "/a"
    assert slice_payload.complex_mode == "magnitude"


@pytest.mark.unit
def test_hdf5_dimension_scales_and_explicit_attrs_priority(tmp_path: Path) -> None:
    h5_path = tmp_path / "scales_and_attrs.h5"
    flux_vals = np.linspace(0.0, 0.5, 11, dtype=np.float64)
    freq_vals = np.linspace(4.0, 8.0, 21, dtype=np.float64)
    grid = np.outer(flux_vals, freq_vals)

    with h5py.File(h5_path, "w") as fh:
        fh.attrs["E_J_GHz"] = 14.0
        fh.attrs["n_crit"] = 89.9

        ds_flux = fh.create_dataset("flux_scale", data=flux_vals)
        ds_flux.attrs["units"] = "Phi_0"
        ds_flux.make_scale("flux_scale")

        ds_freq = fh.create_dataset("freq_scale", data=freq_vals)
        ds_freq.attrs["label"] = "Readout frequency"
        ds_freq.attrs["units"] = "GHz"
        ds_freq.make_scale("freq_scale")

        ds_dim = fh.create_dataset("transmission", data=grid)
        ds_dim.dims[0].label = "External flux"
        ds_dim.dims[0].attach_scale(ds_flux)
        ds_dim.dims[1].attach_scale(ds_freq)

        ds_attr = fh.create_dataset("attr_map", data=grid)
        ds_attr.attrs["axis_datasets"] = ["/flux_scale", "/freq_scale"]
        ds_attr.attrs["axis_labels"] = ["Flux ($\\Phi_{\\text{ext}}$)", "Drive (GHz)"]
        ds_attr.attrs["units"] = "MHz"
        ds_attr.attrs["label"] = "Dispersive shift"

    insp = inspect_data_file(h5_path)
    assert insp.root_attrs["E_J_GHz"] == pytest.approx(14.0)
    assert insp.root_attrs["n_crit"] == pytest.approx(89.9)
    by_path = {e.path: e for e in insp.entries}

    assert by_path["/flux_scale"].is_coordinate is True
    assert by_path["/transmission"].coords_inferred is False
    assert by_path["/transmission"].axis_names == ["/flux_scale", "/freq_scale"]
    assert by_path["/transmission"].axis_labels == [
        "External flux (Phi_0)",
        "Readout frequency (GHz)",
    ]

    assert by_path["/attr_map"].coords_inferred is False
    assert by_path["/attr_map"].axis_names == ["/flux_scale", "/freq_scale"]
    assert by_path["/attr_map"].axis_labels == ["Flux ($\\Phi_{\\text{ext}}$)", "Drive (GHz)"]

    sl_dim = slice_data_file(h5_path, "/transmission", selection="2:6, 5:10")
    assert sl_dim.coords_inferred is False
    assert sl_dim.axis_labels == ["External flux (Phi_0)", "Readout frequency (GHz)"]
    assert sl_dim.y_coords_2d == pytest.approx(flux_vals[2:6].tolist())
    assert sl_dim.x_coords_2d == pytest.approx(freq_vals[5:10].tolist())
    assert sl_dim.root_attrs["E_J_GHz"] == pytest.approx(14.0)

    sl_attr = slice_data_file(h5_path, "/attr_map")
    assert sl_attr.coords_inferred is False
    assert sl_attr.axis_labels == ["Flux ($\\Phi_{\\text{ext}}$)", "Drive (GHz)"]
    assert sl_attr.y_coords_2d[0] == pytest.approx(0.0)
    assert sl_attr.y_coords_2d[-1] == pytest.approx(0.5)
    assert sl_attr.x_coords_2d[0] == pytest.approx(4.0)
    assert sl_attr.x_coords_2d[-1] == pytest.approx(8.0)


@pytest.mark.unit
def test_hdf5_trial3_sibling_inference_conservatism_and_256_default(tmp_path: Path) -> None:
    h5_path = tmp_path / "trial3_like.h5"
    wr = np.linspace(3.2, 8.4, 33, dtype=np.float64)
    ng_sweep = np.linspace(0.0, 0.5, 9, dtype=np.float64)
    ng_dense = np.linspace(0.0, 0.5, 21, dtype=np.float64)
    n_phot = np.linspace(0.0, 95.0, 96, dtype=np.float64)
    n_bar = np.linspace(0.0, 95.0, 191, dtype=np.float64)
    ng_fl = np.linspace(0.0, 0.5, 41, dtype=np.float64)

    with h5py.File(h5_path, "w") as fh:
        fh.attrs["omega_01_GHz"] = 5.304
        fh.create_dataset("wr_all_GHz", data=wr)
        fh.create_dataset("ng_sweep_grid", data=ng_sweep)
        fh.create_dataset("n_phot_grid", data=n_phot)
        fh.create_dataset("n_bar_grid", data=n_bar)
        fh.create_dataset("ng_fl_grid", data=ng_fl)
        fh.create_dataset("n_safe_mat", data=np.ones((33, 9), dtype=np.float64) * 30.0)
        fh.create_dataset("gamma_opt_safe_MHz", data=np.linspace(38.0, 20.0, 33))
        fh.create_dataset("n_track_cap", data=np.full((33,), 100, dtype=np.int64))
        fh.create_dataset("nt_fl_map", data=np.zeros((2, 41, 191), dtype=np.float64))

        grp = fh.create_group("opt_blue_dense")
        grp.create_dataset("ng_grid", data=ng_dense)
        grp.create_dataset("n_safe", data=np.full((21,), 35.0, dtype=np.float64))

        sub = fh.create_group("quantized")
        sub.create_dataset("nt_branch", data=np.zeros((4, 96), dtype=np.float64))

        # Ambiguous duplicate-length coordinate pair must NOT be guessed.
        amb = fh.create_group("ambiguous")
        amb.create_dataset("x_grid", data=np.linspace(0.0, 1.0, 7))
        amb.create_dataset("y_grid", data=np.linspace(10.0, 20.0, 7))
        amb.create_dataset("obs", data=np.arange(7, dtype=np.float64))

    insp = inspect_data_file(h5_path)
    by_path = {e.path: e for e in insp.entries}

    assert by_path["/wr_all_GHz"].is_coordinate is True
    assert by_path["/n_track_cap"].is_coordinate is False
    assert by_path["/n_safe_mat"].coords_inferred is True
    assert by_path["/n_safe_mat"].axis_labels == ["wr_all_GHz", "ng_sweep_grid"]
    assert by_path["/n_safe_mat"].axis_names == ["/wr_all_GHz", "/ng_sweep_grid"]
    assert by_path["/gamma_opt_safe_MHz"].axis_labels == ["wr_all_GHz"]
    assert by_path["/opt_blue_dense/n_safe"].axis_names == ["/opt_blue_dense/ng_grid"]
    assert by_path["/quantized/nt_branch"].axis_names == ["", "/n_phot_grid"]
    assert by_path["/ambiguous/obs"].axis_names == [""]
    assert by_path["/ambiguous/obs"].coords_inferred is False

    # Default max_grid_2d=256 renders 41 x 191 without downsampling and resolves both physical axes.
    sl_fl = slice_data_file(h5_path, "/nt_fl_map", selection="1, :, :")
    assert sl_fl.view_kind == "2d"
    assert sl_fl.downsampled is False
    assert sl_fl.sliced_shape == [41, 191]
    assert sl_fl.coords_inferred is True
    assert sl_fl.axis_labels == ["ng_fl_grid", "n_bar_grid"]
    assert sl_fl.full_axis_labels == ["", "ng_fl_grid", "n_bar_grid"]
    assert sl_fl.y_coords_2d[0] == pytest.approx(0.0)
    assert sl_fl.y_coords_2d[-1] == pytest.approx(0.5)
    assert sl_fl.x_coords_2d[0] == pytest.approx(0.0)
    assert sl_fl.x_coords_2d[-1] == pytest.approx(95.0)

    # Explicit x_dataset override clears coords_inferred and rejects mismatched lengths.
    sl_ov = slice_data_file(h5_path, "/ambiguous/obs", x_dataset="/ambiguous/y_grid")
    assert sl_ov.coords_inferred is False
    assert sl_ov.axis_labels == ["y_grid"]
    assert sl_ov.coords_1d[0] == pytest.approx(10.0)
    assert sl_ov.coords_1d[-1] == pytest.approx(20.0)

    with pytest.raises(ValueError, match="does not match"):
        slice_data_file(h5_path, "/ambiguous/obs", x_dataset="/wr_all_GHz")


@pytest.mark.unit
def test_hdf5_cross_group_grids_inference_and_semantic_disambiguation(tmp_path: Path) -> None:
    """Datasets in sibling groups resolve coordinates from `/grids/` with safe semantic disambiguation."""
    h5_path = tmp_path / "cross_group_grids.h5"
    ng = np.linspace(0.0, 0.5, 51, dtype=np.float64)
    levels = np.arange(15, dtype=np.int64)
    transitions = np.arange(14, dtype=np.int64)
    nbar_pois = np.arange(96, dtype=np.float64)
    nbar_pois_eval = np.arange(111, dtype=np.float64)
    dn_ladder = np.array([1.0, 0.5, 0.25], dtype=np.float64)
    m_ladder = np.array([48, 80, 128], dtype=np.int64)
    n_mid = np.arange(90, dtype=np.int64)

    with h5py.File(h5_path, "w") as fh:
        grids = fh.create_group("grids")
        grids.create_dataset("ng_grid", data=ng)
        grids.create_dataset("level_index", data=levels)
        grids.create_dataset("transition_index", data=transitions)
        grids.create_dataset("nbar_pois", data=nbar_pois)
        grids.create_dataset("nbar_pois_eval", data=nbar_pois_eval)
        grids.create_dataset("dn_ladder", data=dn_ladder)
        grids.create_dataset("m_ladder", data=m_ladder)

        spec = fh.create_group("spectrum")
        spec.create_dataset("energies_rel_GHz", data=np.zeros((51, 15), dtype=np.float64))
        spec.create_dataset("cosine_spacing_GHz", data=np.linspace(5.3, 3.0, 14))
        spec.create_dataset("p3_pois_map", data=np.zeros((51, 111), dtype=np.float64))

        conv = fh.create_group("convergence")
        conv.create_dataset("n_ion_0_vs_dn", data=np.array([46.0, 46.0, 46.0]))
        conv.create_dataset("f01_n30_vs_m", data=np.array([5.30, 5.30, 5.30]))
        # Same length (3) with NO semantic hint -> MUST remain conservatively unresolved!
        conv.create_dataset("mystery_metric", data=np.array([1.0, 2.0, 3.0]))

        win = fh.create_group("window_mid")
        win.create_dataset("n_mid", data=n_mid)
        win.create_dataset("chi10_MHz", data=np.linspace(-2.05, -1.92, 90))

    insp = inspect_data_file(h5_path)
    by_path = {e.path: e for e in insp.entries}

    # All `/grids/*` and `n_mid` recognized as coordinates and NOT cross-assigned to each other.
    for coord_p in (
        "/grids/ng_grid",
        "/grids/level_index",
        "/grids/transition_index",
        "/grids/nbar_pois",
        "/grids/nbar_pois_eval",
        "/grids/dn_ladder",
        "/grids/m_ladder",
        "/window_mid/n_mid",
    ):
        assert by_path[coord_p].is_coordinate is True
        assert by_path[coord_p].axis_names == [""]

    assert by_path["/spectrum/energies_rel_GHz"].axis_names == ["/grids/ng_grid", "/grids/level_index"]
    assert by_path["/spectrum/cosine_spacing_GHz"].axis_names == ["/grids/transition_index"]
    assert by_path["/spectrum/p3_pois_map"].axis_names == ["/grids/ng_grid", "/grids/nbar_pois_eval"]
    assert by_path["/convergence/n_ion_0_vs_dn"].axis_names == ["/grids/dn_ladder"]
    assert by_path["/convergence/f01_n30_vs_m"].axis_names == ["/grids/m_ladder"]
    assert by_path["/convergence/mystery_metric"].axis_names == [""]
    assert by_path["/convergence/mystery_metric"].coords_inferred is False
    assert by_path["/window_mid/chi10_MHz"].axis_names == ["/window_mid/n_mid"]

    sl_2d = slice_data_file(h5_path, "/spectrum/energies_rel_GHz")
    assert sl_2d.coords_inferred is True
    assert sl_2d.y_coords_2d[0] == pytest.approx(0.0)
    assert sl_2d.y_coords_2d[-1] == pytest.approx(0.5)
    assert sl_2d.x_coords_2d[-1] == pytest.approx(14.0)

    sl_dn = slice_data_file(h5_path, "/convergence/n_ion_0_vs_dn")
    assert sl_dn.coords_1d == pytest.approx([1.0, 0.5, 0.25])
    assert sl_dn.axis_labels == ["dn_ladder"]


@pytest.mark.unit
def test_scatter3d_view_and_inspector_card_roundtrip(tmp_path: Path) -> None:
    from lemmata_cli.workbench_service import WorkbenchService

    view = StudyViewSpec(
        id="role-cube-3d",
        title="Behavior Profile 3D Cube",
        description="Interactive 3D scatter of behavioral role clusters",
        study_match="Q-03*",
        kind="scatter3d",
        x_label="Aggression",
        y_label="Generosity",
        z_label="Open Borders",
        series=[
            InlineSeriesSpec(
                label="Raider",
                x=[0.78, 0.85],
                y=[0.12, 0.20],
                z=[0.61, 0.55],
                sizes=[4.5, 5.2],
                labels=["#12", "#44"],
                color="#ef4444",
                mode="scatter",
            ),
            InlineSeriesSpec(
                label="Trader",
                x=[0.18, 0.22],
                y=[0.81, 0.76],
                z=[0.84, 0.90],
                color="#14b8a6",
                mode="scatter",
            ),
        ],
    )
    assert view.kind == "scatter3d"
    assert view.series[0].z == [0.61, 0.55]
    assert view.series[0].color == "#ef4444"
    assert view.series[0].labels == ["#12", "#44"]

    card = InspectorCard(
        kind="scatter3d",
        title="3D Gene PCA",
        x_label="PC1",
        y_label="PC2",
        z_label="PC3",
        series=view.series,
    )
    assert card.kind == "scatter3d"
    assert len(card.series) == 2

    svc = WorkbenchService(tmp_path)
    saved = svc.save_custom_view(view.model_dump(mode="json", exclude_none=True))
    assert saved["saved"] is True
    assert saved["path"] == "lemmata/views/role-cube-3d.yaml"

    loaded, warnings = svc._discover_custom_views(
        study_id="q-03-study",
        study_title="Q-03 Personality Branching",
        study_tags=[],
        run_view_paths=[],
    )
    assert warnings == []
    assert len(loaded) == 1
    assert loaded[0]["kind"] == "scatter3d"
    assert loaded[0]["series"][0]["z"] == [0.61, 0.55]
    assert loaded[0]["series"][0]["color"] == "#ef4444"


@pytest.mark.unit
def test_claim_linked_views_and_foreign_data_file_filtering(tmp_path: Path) -> None:
    from lemmata_cli.workbench_service import WorkbenchService
    from lemmata_core import ArtifactRef, ClaimKind, ClaimNode, EpistemicStatus, RunCard, RunStatus
    from lemmata_kg.engine import KnowledgeGraphEngine
    from lemmata_runs.store import LemmataRunStore

    for fname, vals in (
        ("study_a.h5", [1.0, 2.0]),
        ("study_b.h5", [3.0, 4.0]),
        ("part1.h5", [5.0, 6.0]),
        ("part2.h5", [7.0, 8.0]),
    ):
        h5_path = tmp_path / "runs" / fname
        h5_path.parent.mkdir(parents=True, exist_ok=True)
        with h5py.File(h5_path, "w") as fh:
            fh.create_dataset("val", data=np.array(vals))

    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-b1",
            name="sweep_b",
            status=RunStatus.SUCCESS,
            started_at="2026-01-01T00:00:00Z",
            runtime_seconds=120.0,
            tags=["study:Study B"],
            claim_ids=["C-01"],
            data_files=["runs/study_a.h5", "runs/study_b.h5"],
            hdf5_datasets=["runs/study_a.h5#val", "runs/study_b.h5#val"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-a1",
            name="sweep_a",
            status=RunStatus.SUCCESS,
            started_at="2026-01-01T00:00:30Z",
            runtime_seconds=20.0,
            tags=["study:Study A"],
            claim_ids=["C-01"],
            data_files=["runs/study_a.h5"],
            hdf5_datasets=["runs/study_a.h5#val"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-prod",
            name="sweep_prod",
            status=RunStatus.SUCCESS,
            started_at="2026-01-02T00:00:00Z",
            runtime_seconds=60.0,
            tags=["study:Producer Multi"],
            data_files=["runs/part1.h5", "runs/part2.h5"],
            hdf5_datasets=["runs/part1.h5#val", "runs/part2.h5#val"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-cons",
            name="analyze_cons",
            status=RunStatus.SUCCESS,
            started_at="2026-01-02T01:00:00Z",
            runtime_seconds=10.0,
            tags=["study:Consumer Late"],
            data_files=["runs/part1.h5"],
            hdf5_datasets=["runs/part1.h5#val"],
        )
    )

    kg = KnowledgeGraphEngine(tmp_path)
    kg.upsert_node(
        ClaimNode(
            id="C-01",
            title="Study B claim",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.DRAFT,
            statement="Verified from Study B.",
            artifacts=[
                ArtifactRef(run_id="run-a1", role="run", label="Study A run"),
                ArtifactRef(run_id="run-b1", role="run", label="Study B run"),
            ],
        )
    )

    svc = WorkbenchService(tmp_path)
    svc.save_custom_view(
        {
            "id": "b-scatter-3d",
            "title": "Study B 3D View",
            "study_match": "Study B*",
            "kind": "scatter3d",
            "series": [{"label": "Cluster", "x": [0.1], "y": [0.2], "z": [0.3]}],
        }
    )

    graph = svc.get_knowledge_graph()
    c01 = next(n for n in graph["nodes"] if n["id"] == "C-01")
    assert c01["linked_study_id"] is not None
    assert c01["linked_study_title"] == "Study B"
    assert c01["linked_view_count"] == 1
    assert "linked_view_ids" not in c01

    studies_by_title = {
        s["title"]: s for s in svc.list_studies(filter_mode="all")["studies"]
    }
    study_b_list_paths = [df["path"] for df in studies_by_title["Study B"]["data_files"]]
    assert "runs/study_b.h5" in study_b_list_paths
    assert "runs/study_a.h5" not in study_b_list_paths

    detail_b = svc.get_study_detail(c01["linked_study_id"])
    assert detail_b is not None
    assert [df["path"] for df in detail_b["data_files"]] == ["runs/study_b.h5"]
    assert [h5["path"] for h5 in detail_b["hdf5_files"]] == ["runs/study_b.h5"]

    prod_id = studies_by_title["Producer Multi"]["study_id"]
    detail_prod = svc.get_study_detail(prod_id)
    assert detail_prod is not None
    assert sorted(df["path"] for df in detail_prod["data_files"]) == [
        "runs/part1.h5",
        "runs/part2.h5",
    ]
    assert sorted(h5["path"] for h5 in detail_prod["hdf5_files"]) == [
        "runs/part1.h5",
        "runs/part2.h5",
    ]

