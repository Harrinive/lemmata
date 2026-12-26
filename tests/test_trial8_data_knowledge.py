"""Regression coverage for claim scope and regime formatting in the Knowledge Map."""

from pathlib import Path

import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import ArtifactRef, ClaimNode, ParameterSplit, RunCard
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore

pytestmark = pytest.mark.unit


def test_shared_run_does_not_define_claim_regime_even_in_focused_graph(tmp_path: Path) -> None:
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-shared",
            name="bare and coupled simulations",
            parameters=ParameterSplit(
                physical={"offset_range": [0, 0.5], "coupling_ghz": 0.1, "drive_ghz": 4.0}
            ),
        )
    )
    eng = KnowledgeGraphEngine(tmp_path)
    for claim_id, title, regime in (
        ("C-BARE", "Bare spectrum", {"offset_charge": 0.0}),
        ("C-DRIVEN", "Driven spectrum", {"drive_ghz": 7.0}),
    ):
        eng.upsert_node(
            ClaimNode(
                id=claim_id,
                title=title,
                regime=regime,
                artifacts=[ArtifactRef(run_id="run-shared")],
            ),
            actor="agent",
        )

    service = WorkbenchService(tmp_path)
    full_graph = {node["id"]: node for node in service.get_knowledge_graph()["nodes"]}
    assert full_graph["C-BARE"]["regime"] == {"offset_charge": 0.0}
    assert full_graph["C-DRIVEN"]["regime"] == {"drive_ghz": 7.0}
    focused = service.get_knowledge_graph(focus_id="C-BARE", depth=0)
    assert focused["nodes"][0]["regime"] == {"offset_charge": 0.0}


def test_linked_runs_must_agree_on_inherited_constants(tmp_path: Path) -> None:
    store = LemmataRunStore(tmp_path)
    for run_id, parameters in (
        ("run-first", {"temperature_k": 0.1, "drive_ghz": 4.0}),
        ("run-second", {"temperature_k": 0.1}),
    ):
        store.log_run(
            RunCard(run_id=run_id, name=run_id, parameters=ParameterSplit(physical=parameters))
        )
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-EXCLUSIVE",
            title="One claim from two runs",
            artifacts=[ArtifactRef(run_id=rid) for rid in ("run-first", "run-second")],
        ),
        actor="agent",
    )

    nodes = WorkbenchService(tmp_path).get_knowledge_graph()["nodes"]
    assert nodes[0]["regime"] == {"temperature_k": 0.1}


def test_regime_chips_keep_disjoint_bands_separate(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="Q-BANDS",
            title="Dynamics in disjoint bands",
            regime={"bands_ghz": [[3.1, 3.2], [5.6, 5.8]], "time_ns": [10, 20]},
        ),
        actor="agent",
    )
    node = WorkbenchService(tmp_path).get_knowledge_graph()["nodes"][0]
    assert node["regime"]["bands_ghz"] == [[3.1, 3.2], [5.6, 5.8]]
    assert any("3.1–3.2 ∪ 5.6–5.8" in chip for chip in node["regime_chips"])
    assert any(chip.endswith("10–20") for chip in node["regime_chips"])
