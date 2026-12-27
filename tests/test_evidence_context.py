from pathlib import Path

import h5py
import numpy as np
import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import ClaimNode, EdgeKind, EpistemicStatus, KnowledgeEdge
from lemmata_kg import KnowledgeGraphEngine

pytestmark = pytest.mark.unit


def test_sampled_results_keep_run_model_and_limits_separate(tmp_path: Path) -> None:
    tools = build_workbench_mcp_server(tmp_path)._tool_manager._tools
    for model, values in [("Quantum", [4, 5, 5]), ("Driven", [5, 5, 5])]:
        with h5py.File(tmp_path / f"{model}.h5", "w") as file:
            file["result/limit"] = values
        saved = tools["log_study_run"].fn(
            study=model,
            name=model,
            run_id=model.lower(),
            data_files=[f"{model}.h5"],
            observables={"limit": {"min": 4, "max": 5}},
        )
        assert "error" not in saved
        if model == "Quantum":
            assert "range_warnings" not in saved
            tools["record_claims"].fn(
                claims=[
                    {
                        "id": "C-01",
                        "title": "Quantum limit",
                        "statement": "The sampled limits span 4 to 5.",
                        "artifacts": [
                            {
                                "file": "Quantum.h5",
                                "run_id": "quantum",
                                "hdf5_path": "/result/limit",
                            }
                        ],
                    }
                ]
            )
    assert saved["sampled_ranges"][0]["dataset"] == "Driven.h5#/result/limit"
    assert saved["sampled_ranges"][0]["min"] == saved["sampled_ranges"][0]["max"] == 5
    assert "limit" in saved["range_warnings"][0]
    assert saved["related_runs"][0]["run_id"] == "quantum"
    assert saved["related_runs"][0]["observables"]["limit"] == {"min": 4, "max": 5}
    assert saved["related_claims"][0]["id"] == "C-01"
    assert saved["related_claims"][0]["status"] == "proposed"


def test_interval_includes_endpoints_and_skips_incomplete_data(tmp_path: Path) -> None:
    with h5py.File(tmp_path / "limits.h5", "w") as f:
        f["frequency"] = [7.1, 7.2, 7.3, 7.4, 7.5]
        f["speed"] = [90, 17.732, 17.5, 12, 0]
        f["missing"] = [5, np.nan]
        f["large"] = np.zeros(200000)
    log = build_workbench_mcp_server(tmp_path)._tool_manager._tools["log_study_run"].fn
    saved = log(
        name="Readout",
        data_files=["limits.h5"],
        observables={
            "speed": {"axis": "/frequency", "interval": [7.2, 7.4], "max": 17.5},
        },
    )
    speed = next(r for r in saved["sampled_ranges"] if r["dataset"].endswith("/speed"))
    assert speed["max"] == 17.732 and speed["max_at"] == 7.2
    assert speed["min"] == 12 and speed["min_at"] == 7.4
    assert speed["samples"] == 3
    assert saved["range_warnings"]
    assert not any(r["dataset"].endswith(("/missing", "/large")) for r in saved["sampled_ranges"])


def test_malformed_or_ambiguous_coordinates_cannot_establish_a_range(tmp_path: Path) -> None:
    log = build_workbench_mcp_server(tmp_path)._tool_manager._tools["log_study_run"].fn
    with h5py.File(tmp_path / "ambiguous.h5", "w") as f:
        f["model1/population"] = [0, 1]
        f["model2/population"] = [4, 6]
        f["x"] = [5.1, 5.2]
        f["gap"] = [1, 2]
    saved = log(
        name="Bounds",
        data_files=["ambiguous.h5"],
        observables={
            "population": {"min": 0, "max": 1},
            "gap": {"axis": "/x", "interval": [5.3, 5.5], "max": 2},
        },
    )
    assert len(saved["range_warnings"]) == 2
    assert "error" not in saved


def test_correction_returns_direct_evidence_and_stale_dependents(tmp_path: Path) -> None:
    record = build_workbench_mcp_server(tmp_path)._tool_manager._tools["record_claims"].fn
    record(claims=[{"id": "C-01", "title": "Grid", "statement": "Sampled."}])
    KnowledgeGraphEngine(tmp_path).upsert_node(
        ClaimNode(id="C-02", title="Advice", status=EpistemicStatus.VERIFIED),
        actor="human",
        edges=[KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.DEPENDS_ON)],
    )
    changed = record(
        claims=[
            {
                "id": "C-03",
                "title": "Refined",
                "statement": "New bound.",
                "edges": [{"kind": "supersedes", "target": "C-01"}],
            }
        ]
    )
    assert changed["claim_effects"]["C-01"]["status"] == "superseded"
    linked = {row["id"]: row for row in changed["related_claims"]}
    assert linked["C-02"]["status"] == "stale"
    assert linked["C-02"]["title"] == "Advice"


def test_claim_reports_its_linked_run_and_uncertain_range(tmp_path: Path) -> None:
    tools = build_workbench_mcp_server(tmp_path)._tool_manager._tools
    with h5py.File(tmp_path / "points.h5", "w") as f:
        f["result"] = [2, 3]
    saved = tools["log_study_run"].fn(
        name="Driven model",
        run_id="driven",
        data_files=["points.h5"],
        observables={"result": {"min": 1}},
    )
    result = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-01",
                "title": "First limit",
                "statement": "A draft.",
                "run_id": "driven",
            }
        ]
    )
    (linked,) = result["linked_runs"]
    assert linked["run_id"] == "driven" and linked["claim_ids"] == ["C-01"]
    assert linked["range_warnings"] == saved["range_warnings"]
    assert result["claim_effects"]["C-01"]["status"] == "proposed"


def test_advisory_lookup_failure_does_not_undo_or_repeat_a_save(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lemmata_runs import LemmataRunStore

    def unreadable(*args, **kwargs):
        raise OSError("simulated indexing failure")

    with monkeypatch.context() as patch:
        patch.setattr("lemmata_cli.evidence_context._related_runs", unreadable)
        log = build_workbench_mcp_server(tmp_path)._tool_manager._tools["log_study_run"].fn
        saved = log(name="New", run_id="only")
    assert "context_warning" in saved and "error" not in saved
    assert [card.run_id for card in LemmataRunStore(tmp_path).list_runs()] == ["only"]
