"""Scientific data regressions from the December audit."""
import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import ParameterSplit, RegimeCoverage, RunCard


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
