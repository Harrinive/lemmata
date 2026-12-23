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
