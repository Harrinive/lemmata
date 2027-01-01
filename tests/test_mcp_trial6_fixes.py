"""Unit tests for Trial 6 MCP fixes: batch no-op summary counts, zero-delta convergence warnings, and figure dataset scoping."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pytest
from lemmata_cli.mcp_compute import VerifyPhysicsInput
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import ConventionLock, save_conventions
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore

REPO_ROOT = Path(__file__).resolve().parent.parent


def _get_tools(root: Path) -> dict[str, Any]:
    srv = build_workbench_mcp_server(root, include_cluster_tool=False)
    return {name: tool.fn for name, tool in srv._tool_manager._tools.items()}


def _write_dummy_png(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + path.name.encode("utf-8") + b"\x00" * 32)
    return path


@pytest.mark.unit
def test_batch_record_excludes_noop_updates_from_updated_count_and_summary(
    tmp_path: Path,
) -> None:
    tools = _get_tools(tmp_path)
    eng = KnowledgeGraphEngine(tmp_path)

    initial = tools["record_claims"](
        claims=[
            {"id": f"C-0{i}", "title": f"Claim {i}", "statement": f"Initial body {i}."}
            for i in range(1, 5)
        ],
        workspace=str(tmp_path),
    )
    assert initial["created"] == ["C-01", "C-02", "C-03", "C-04"]

    # Re-submit all 4 claims, modifying only C-01..C-03 while leaving C-04 identical
    res = tools["record_claims"](
        claims=[
            {"id": "C-01", "title": "Claim 1", "statement": "Updated body 1."},
            {"id": "C-02", "title": "Claim 2", "statement": "Updated body 2."},
            {"id": "C-03", "title": "Claim 3", "statement": "Updated body 3."},
            {"id": "C-04", "title": "Claim 4", "statement": "Initial body 4."},
        ],
        workspace=str(tmp_path),
    )
    assert res["updated"] == ["C-01", "C-02", "C-03"]
    assert res["unchanged"] == ["C-04"]

    changes = eng.list_change_history()["changes"]
    assert changes, "Expected change-history entries after batch_record"
    latest = changes[0]
    assert latest["summary"] == "Batch record: updated 3"
    assert len(latest.get("affected_nodes", [])) == 3

    # Pure no-op resubmission does not count as updated or add a new change entry
    before_count = len(changes)
    noop = tools["record_claims"](
        claims=[{"id": "C-04", "title": "Claim 4", "statement": "Initial body 4."}],
        workspace=str(tmp_path),
    )
    assert noop["updated"] == []
    assert noop["unchanged"] == ["C-04"]
    assert len(eng.list_change_history()["changes"]) == before_count

    # Unchanged claim body with a brand-new inline edge still links the edge cleanly
    edge_only = tools["record_claims"](
        claims=[
            {
                "id": "C-04",
                "title": "Claim 4",
                "statement": "Initial body 4.",
                "edges": [{"target": "C-01", "kind": "depends_on"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert edge_only["updated"] == []
    assert edge_only["unchanged"] == ["C-04"]
    assert edge_only["edges_added"] == 1
    assert any(
        e.source == "C-04" and e.target == "C-01" for e in eng.list_edges(node_id="C-04")
    )
    assert eng.list_change_history()["changes"][0]["summary"] == "Batch record: linked 1 edge"


@pytest.mark.unit
def test_zero_delta_convergence_warning_in_verify_physics_and_inline_log_study_run(
    tmp_path: Path,
) -> None:
    save_conventions(ConventionLock(), tmp_path / "lemmata/conventions.yaml")
    tools = _get_tools(tmp_path)

    # 1. Multi-step (len(deltas) == 2) all-zero ladder emits non-fatal zero_delta_warning
    warn_res = tools["verify_physics"](
        workspace=str(tmp_path),
        contract_id="rounded-stdout-check",
        convergence_values=[25.8, 25.8, 25.8],
        convergence_cutoffs=[20, 30, 40],
        convergence_tol=1e-2,
    )
    assert warn_res["receipt"]["passed"] is True
    assert "zero_delta_warning" in warn_res
    assert "convergence" in warn_res["zero_delta_warning"]
    assert "float64" in warn_res["zero_delta_warning"]

    # 2. Single-step ladder (len(deltas) == 1) does NOT warn
    single_step = tools["verify_physics"](
        workspace=str(tmp_path),
        contract_id="single-step-check",
        convergence_values=[25.8, 25.8],
        convergence_cutoffs=[20, 30],
        convergence_tol=1e-2,
    )
    assert single_step["receipt"]["passed"] is True
    assert "zero_delta_warning" not in single_step

    # 3. Multi-step ladder with at least one non-zero delta does NOT warn
    real_conv = tools["verify_physics"](
        workspace=str(tmp_path),
        contract_id="real-conv-check",
        convergence_values=[25.81, 25.8, 25.8],
        convergence_cutoffs=[20, 30, 40],
        convergence_tol=1e-2,
    )
    assert real_conv["receipt"]["passed"] is True
    assert "zero_delta_warning" not in real_conv

    # 4. Multi-axis dict ladder flags only the all-zero axis
    multi_axis = tools["verify_physics"](
        workspace=str(tmp_path),
        contract_id="multi-axis-check",
        convergence_values={
            "real_axis": [1.01, 1.001, 1.0001],
            "rounded_axis": [4.2, 4.2, 4.2],
        },
        convergence_cutoffs=[10, 20, 30],
        convergence_tol=1e-2,
    )
    assert multi_axis["receipt"]["passed"] is True
    assert "zero_delta_warning" in multi_axis
    assert "convergence:rounded_axis" in multi_axis["zero_delta_warning"]
    assert "real_axis" not in multi_axis["zero_delta_warning"]

    # 5. Inline log_study_run(verify=...) surfaces non-fatal zero_delta_warning too
    run_res = tools["log_study_run"](
        name="stage4_check",
        study="Window Check",
        observables={"n_safe": 25.8},
        verify=VerifyPhysicsInput(
            contract_id="inline-rounded-check",
            metrics={"n_safe": 25.8},
            convergence_values=[25.8, 25.8, 25.8],
            convergence_cutoffs=[20, 30, 40],
            convergence_tol=1e-2,
        ),
        workspace=str(tmp_path),
    )
    assert run_res["overall_health"] == "pass"
    assert run_res["verified"] is True
    assert "zero_delta_warning" in run_res
    assert "zero_delta_warning" in run_res["verification"]


@pytest.mark.unit
def test_log_study_run_scopes_figure_used_datasets_cleanly(tmp_path: Path) -> None:
    # Create 3 HDF5 archives with 30 datasets each (90 total) and 5 figures
    h5_rels: list[str] = []
    for s_idx in range(1, 4):
        rel = f"runs/stage{s_idx}.h5"
        h5_rels.append(rel)
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with h5py.File(p, "w") as fh:
            for d_idx in range(30):
                fh.create_dataset(f"dset_{d_idx:02d}", data=np.linspace(0.0, 1.0, 8))

    fig_rels = [f"figs/fig{i}.png" for i in range(1, 6)]
    for rel in fig_rels:
        _write_dummy_png(tmp_path / rel)

    tools = _get_tools(tmp_path)
    multi = tools["log_study_run"](
        name="make_figures",
        study="Publication Figures",
        figures=fig_rels,
        data_files=h5_rels,
        workspace=str(tmp_path),
    )
    assert "error" not in multi
    store = LemmataRunStore(tmp_path)
    card = store.get_run(multi["run_id"])
    assert card is not None
    assert len(card.hdf5_datasets) == 90

    # figures.jsonl / figure provenance must store file-level refs (3 per figure), not 90 × 5 = 450
    figs_jsonl = store.figures_jsonl_path
    assert figs_jsonl.is_file()
    assert figs_jsonl.stat().st_size < 5_000
    records = [json.loads(line) for line in figs_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(records) == 5
    for rec in records:
        assert rec["used_datasets"] == h5_rels

    # Single-figure run with a large single HDF5 (> 20 datasets) also collapses to file-level ref
    big_fig = "figs/big_single.png"
    _write_dummy_png(tmp_path / big_fig)
    big_single = tools["log_study_run"](
        name="big_single_plot",
        study="Big Single Plot",
        figures=[big_fig],
        data_files=["runs/stage1.h5"],
        workspace=str(tmp_path),
    )
    assert "error" not in big_single
    all_after_big = [json.loads(line) for line in figs_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
    big_rec = next(r for r in all_after_big if r["fig_path"] == big_fig)
    assert big_rec["used_datasets"] == ["runs/stage1.h5"]

    # Small single-figure, single-HDF5 run (<= 20 datasets) still keeps explicit dataset paths
    small_h5 = tmp_path / "runs" / "small.h5"
    with h5py.File(small_h5, "w") as fh:
        for k in range(4):
            fh.create_dataset(f"arr_{k}", data=np.arange(4, dtype=float))
    small_fig = "figs/small.png"
    _write_dummy_png(tmp_path / small_fig)

    single = tools["log_study_run"](
        name="small_plot",
        study="Small Plot",
        figures=[small_fig],
        data_files=["runs/small.h5"],
        workspace=str(tmp_path),
    )
    assert "error" not in single
    all_lines = [json.loads(line) for line in figs_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
    small_rec = next(r for r in all_lines if r["fig_path"] == small_fig)
    assert len(small_rec["used_datasets"]) == 4
    assert all(d.startswith("runs/small.h5#/") for d in small_rec["used_datasets"])


@pytest.mark.unit
def test_prompts_remain_domain_general_and_follow_adr0009_role_scoping() -> None:
    ctx = (REPO_ROOT / "plugins" / "lemmata" / "prompts" / "physics_context.md").read_text(encoding="utf-8")
    skill = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "SKILL.md").read_text(encoding="utf-8")
    corpus = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "corpus.md").read_text(encoding="utf-8")
    figure = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "figure-polish.md").read_text(encoding="utf-8")
    combined = f"{ctx}\n{skill}\n{corpus}\n{figure}"

    # Role-scoped workflow pointers (ADR 0009)
    assert "lemmata/notes/" in ctx
    assert "lemmata track" in ctx
    assert "corpus.md" in skill and "figure-polish.md" in skill
    assert "consistent across retries" in skill

    # Strictly domain-general & zero hardcoded local paths
    forbidden_domain = ("transmon", "fluxonium", "qubit", "josephson", "floquet")
    lowered = combined.lower()
    for token in forbidden_domain:
        assert not re.search(rf"\b{token}\b", lowered), f"Domain-specific token {token!r} leaked into core prompt"
    for bad_path in ("/Users/", "/home/"):
        assert bad_path not in combined
