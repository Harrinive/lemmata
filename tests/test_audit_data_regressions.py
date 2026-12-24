"""Scientific data regressions from the December audit."""
import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import ParameterSplit, RegimeCoverage, RunCard
from lemmata_runs import compare_runcards_intersection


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
    assert (
        result["converged_count"],
        result["unchecked_count"],
        result["warned_count"],
        result["failed_count"],
        result["successful_count"],
    ) == (1, 3, 1, 1, 3)
