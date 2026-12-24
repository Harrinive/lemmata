import zipfile

import numpy as np
import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import ParameterSplit, RegimeCoverage, RunCard
from lemmata_runs import compare_runcards_intersection, inspect_data_file, slice_data_file


def card(rid, cutoff=32, **kwargs):
    return RunCard(
        run_id=rid,
        name=rid,
        parameters=ParameterSplit(physical={"bias": 0, "cutoff": 7}, numerical={"cutoff": cutoff}),
        **kwargs,
    )


@pytest.mark.parametrize("health", ["unverified", "pass"])
def test_generic_health_does_not_establish_convergence(tmp_path, health):
    result = WorkbenchService(tmp_path)._build_study_record(
        "s", "S", [card("a", overall_health=health)], {}
    )
    assert result["converged_count"] == 0
    assert result["unchecked_count"] == 1


def test_explicit_coverage_control(tmp_path):
    result = WorkbenchService(tmp_path)._build_study_record(
        "s", "S", [card("a", coverage=RegimeCoverage(total_points=2, converged_points=2))], {}
    )
    assert result["converged_count"] == 1


@pytest.mark.parametrize("reverse", [False, True])
def test_duplicate_coordinates_account_for_every_run(reverse):
    a, b = [card("a1"), card("a2", 64)], [card("b1"), card("b2", 64)]
    if reverse:
        a.reverse()
        b.reverse()
    result = compare_runcards_intersection(a, b).model_dump()
    assert result["matched"] == []
    assert set(result["ambiguous"][0]["run_a_ids"]) == {"a1", "a2"}
    assert set(result["ambiguous"][0]["run_b_ids"]) == {"b1", "b2"}


def test_typed_numerical_coordinates():
    result = compare_runcards_intersection(
        [card("a1"), card("a2", 64)],
        [card("b1"), card("b2", 64)],
        match_keys=["bias", "cutoff", "num.cutoff"],
    )
    assert {(r.run_a_id, r.run_b_id) for r in result.matched} == {("a1", "b1"), ("a2", "b2")}
    assert result.matched[0].physical_point["cutoff"] == 7


def test_unknown_key_rejected():
    with pytest.raises(ValueError, match="match key"):
        compare_runcards_intersection([card("a")], [card("b")], match_keys=["missing"])


def test_unique_comparison_control():
    result = compare_runcards_intersection([card("a")], [card("b", 64)])
    assert result.matched[0].numerical_diff["cutoff"] == {"a": 32, "b": 64}


def test_numpy_metadata_does_not_read_payload(tmp_path, monkeypatch):
    path = tmp_path / "data.npz"
    np.savez_compressed(path, values=np.arange(262144, dtype=np.float64))
    count = 0
    original = zipfile.ZipExtFile.read

    def counted(self, *args, **kwargs):
        nonlocal count
        data = original(self, *args, **kwargs)
        count += len(data)
        return data

    monkeypatch.setattr(zipfile.ZipExtFile, "read", counted)
    assert inspect_data_file(path).entries[0].shape == [262144]
    assert count < 4096


def test_large_npz_refuses_before_materializing(tmp_path, monkeypatch):
    path = tmp_path / "large.npz"
    np.savez_compressed(path, values=np.zeros(2_000_000))
    delivered = 0
    original = zipfile.ZipExtFile.read

    def counted(self, *args, **kwargs):
        nonlocal delivered
        data = original(self, *args, **kwargs)
        delivered += len(data)
        return data

    monkeypatch.setattr(zipfile.ZipExtFile, "read", counted)
    with pytest.raises(ValueError, match="limit"):
        slice_data_file(path, "/values", selection="2:4")
    assert delivered < 4096


def test_npy_slice_uses_mapping(tmp_path, monkeypatch):
    path = tmp_path / "values.npy"
    np.save(path, np.arange(20))
    original = np.load
    modes = []

    def load(*args, **kwargs):
        modes.append(kwargs.get("mmap_mode"))
        return original(*args, **kwargs)

    monkeypatch.setattr(np, "load", load)
    assert slice_data_file(path, "/array", selection="2:4").values_1d == [2, 3]
    assert modes and all(m == "r" for m in modes)


@pytest.mark.parametrize("reverse", [False, True])
def test_incomplete_coordinates_remain_unmatched(reverse):
    a = [card("complete-a"), RunCard(run_id="incomplete-a", name="A")]
    b = [card("complete-b"), RunCard(run_id="incomplete-b", name="B")]
    if reverse:
        a.reverse()
        b.reverse()
    result = compare_runcards_intersection(a, b, match_keys=["bias", "num.cutoff"])
    assert [(r.run_a_id, r.run_b_id) for r in result.matched] == [("complete-a", "complete-b")]
    assert result.only_in_a == ["incomplete-a"]
    assert result.only_in_b == ["incomplete-b"]


def test_mixed_study_retains_process_and_assessment_counts(tmp_path):
    runs = [
        card("converged", coverage=RegimeCoverage(total_points=1, converged_points=1)),
        card("unchecked"),
        card("warning", overall_health="warn"),
        card("failed", status="failed"),
    ]
    result = WorkbenchService(tmp_path)._build_study_record("s", "S", runs, {})
    # Failed runs are counted in failed_count and not double-counted in unchecked_count.
    assert (
        result["converged_count"],
        result["unchecked_count"],
        result["warned_count"],
        result["failed_count"],
        result["successful_count"],
    ) == (1, 2, 1, 1, 3)


def test_npy_v3_metadata_control(tmp_path):
    path = tmp_path / "unicode.npy"
    array = np.zeros(2, dtype=[("α", "f8")])
    with path.open("wb") as stream:
        np.lib.format.write_array(stream, array, version=(3, 0))
    result = inspect_data_file(path)
    assert result.error is None
    assert result.entries[0].shape == [2]
