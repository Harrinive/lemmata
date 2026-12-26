"""Regression coverage for coordinate resolution and ordering in the Data tab."""

from pathlib import Path

import h5py
import numpy as np
import pytest
from lemmata_runs.dataset_browser import inspect_data_file, slice_data_file

pytestmark = pytest.mark.unit


def test_multiple_dimension_scales_require_an_explicit_choice(tmp_path: Path) -> None:
    path = tmp_path / "dimension_scales.h5"
    with h5py.File(path, "w") as file:
        a = file.create_dataset("a", data=[2.5, 4.5, 9.0])
        b = file.create_dataset("b", data=[200.0, 180.0, 300.0])
        a.make_scale("a")
        b.make_scale("b")
        plain = file.create_dataset("plain", data=[1, 2, 3])
        for name in ("ambiguous", "explicit"):
            values = file.create_dataset(name, data=[4.0, 3.0, 4.5])
            values.dims[0].attach_scale(a)
            values.dims[0].attach_scale(b)
            if name == "explicit":
                values.attrs["axis_datasets"] = ["/b"]
        invalid = file.create_dataset("invalid", data=[4.0, 3.0, 4.5])
        bad_scale = file.create_dataset("missing", data=[40.0, np.nan, 60.0])
        bad_scale.make_scale("missing")
        invalid.dims[0].attach_scale(bad_scale)
        plain.dims[0].attach_scale(b)

    entries = {entry.path: entry for entry in inspect_data_file(path).entries}
    for name in ("ambiguous", "invalid"):
        sliced = slice_data_file(path, name)
        assert entries[f"/{name}"].axis_names == sliced.axis_names == [""]
        assert sliced.coords_1d == [0.0, 1.0, 2.0]
    for name in ("plain", "explicit"):
        sliced = slice_data_file(path, name, selection="1:3")
        assert entries[f"/{name}"].axis_names == sliced.axis_names == ["/b"]
        assert not sliced.coords_inferred
        assert sliced.coords_1d == [180.0, 300.0]


@pytest.mark.parametrize("key", ["n_charge_cutoffs", "hilbert_n_t", "basis_sizes"])
def test_convergence_ladder_values_are_used_as_coordinates(tmp_path: Path, key: str) -> None:
    path = tmp_path / "ladder.h5"
    with h5py.File(path, "w") as file:
        group = file.create_group("convergence")
        group.create_dataset(key, data=[12, 18, 30, 42])
        group.create_dataset("gap_mhz", data=[0.1, 0.12, 0.11, 0.11])

    entries = {entry.path: entry for entry in inspect_data_file(path).entries}
    coordinate_path = f"/convergence/{key}"
    assert entries[coordinate_path].is_coordinate
    assert entries["/convergence/gap_mhz"].axis_names == [coordinate_path]
    sliced = slice_data_file(path, "/convergence/gap_mhz", selection="1:3")
    assert sliced.coords_1d == [18.0, 30.0]
    assert sliced.coords_inferred


def test_square_axes_and_event_rows_are_not_assigned_by_length(tmp_path: Path) -> None:
    path = tmp_path / "ambiguous.h5"
    with h5py.File(path, "w") as file:
        file.create_dataset("time_grid", data=[10.0, 30.0, 70.0])
        grid = file.create_dataset("correlations", data=np.arange(9.0).reshape(3, 3))
        named = file.create_dataset("named", data=grid[()])
        named.dims[1].label = "time"
        events = file.create_group("crossings")
        events.create_dataset("ng_star", data=[0.1, 0.2, 0.6])
        events.create_dataset("gap_mhz", data=[1.0, 0.5, 0.8])
        tracked = events.create_dataset("tracked_gap_mhz", data=[4.0, 9.0, 2.0])
        tracked.attrs["axis_datasets"] = ["ng_star"]

    entries = {entry.path: entry for entry in inspect_data_file(path).entries}
    assert entries["/correlations"].axis_names == ["", ""]
    assert entries["/named"].axis_names == ["", "/time_grid"]
    assert not entries["/crossings/ng_star"].is_coordinate
    sliced = slice_data_file(path, "/crossings/gap_mhz")
    assert sliced.axis_names == [""]
    assert sliced.coords_1d == [0.0, 1.0, 2.0]
    declared = slice_data_file(path, "/crossings/tracked_gap_mhz")
    assert declared.axis_names == ["/crossings/ng_star"]
    assert declared.coords_1d == [0.1, 0.2, 0.6]


def test_ranking_prefers_primary_fields_over_diagnostics_and_event_tables(tmp_path: Path) -> None:
    path = tmp_path / "observables.h5"
    with h5py.File(path, "w") as file:
        file.create_dataset("primary/energy", data=np.ones((7, 4)))
        file.create_dataset("primary/edge_prob", data=np.ones((9, 6)))
        file.create_dataset("secondary/transmission", data=np.ones((12, 10)))
        file.create_dataset("secondary/x_grid", data=np.arange(12.0))
        file.create_dataset("secondary/y_grid", data=np.arange(10.0))

    assert inspect_data_file(path).entries[0].path == "/primary/energy"

    with h5py.File(path, "w") as file:
        file.create_dataset("sweep/frequency_grid", data=np.linspace(2, 4, 9))
        file.create_dataset("sweep/purity", data=np.ones(9))
        file.create_dataset("sweep/cause_of_limit", data=np.ones(9))
        file.create_dataset("sweep/events/gap", data=np.ones(100))

    assert inspect_data_file(path).entries[0].path == "/sweep/purity"
