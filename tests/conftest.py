"""Shared pytest fixtures for the lemmata test suite."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _disable_default_telemetry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEMMATA_LOG_DIR", "off")


@pytest.fixture
def tmp_git_repo(tmp_path: Path) -> Path:
    """Create an isolated temporary git repository with standard physics .gitignore."""
    repo = tmp_path / "physics_repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "config", "user.name", "Test Researcher"], cwd=repo, check=True, capture_output=True
    )
    (repo / ".gitignore").write_text("*.h5\n*.hdf5\n*.npz\n*.ckpt\n.lemmata/\n", encoding="utf-8")
    (repo / "README.md").write_text("# Test Physics Project\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    return repo


@pytest.fixture
def five_study_demo(tmp_path: Path) -> Path:
    """Reproduce the five-study regression case independently of the active demo trial."""
    import h5py
    import numpy as np
    from lemmata_core import (
        ClaimKind,
        ClaimNode,
        HealthStatus,
        ParameterSplit,
        RunCard,
        RunStatus,
        ToleranceCheck,
    )
    from lemmata_kg import KnowledgeGraphEngine
    from lemmata_runs import LemmataRunStore
    from PIL import Image

    # Exercise the original Trial 7 snapshot when the operator has restored it.
    demo = Path(__file__).resolve().parents[1] / "demos-and-benchmarks/transmon-readout/demo"
    if (demo / "runs/stage3b_window_certification.h5").is_file():
        return demo

    graph = KnowledgeGraphEngine(tmp_path)
    store = LemmataRunStore(tmp_path)
    (tmp_path / "figs").mkdir()
    (tmp_path / "runs").mkdir(exist_ok=True)
    for i, name in enumerate(
        ("spectrum", "driven", "global", "dense", "quantized_ed_validation"), 1
    ):
        figure = f"figs/fig{i}_{name}.png"
        Image.new("RGB", (180, 120)).save(tmp_path / figure)
        data = f"runs/{name}.h5"
        with h5py.File(tmp_path / data, "w") as h5:
            h5["frequency_grid"] = np.linspace(4, 8, 11)
            h5["power_grid"] = np.arange(7)
            h5["response"] = np.outer(h5["frequency_grid"], h5["power_grid"])
            h5["edge_prob"] = np.zeros((11, 7))
        tags = [f"study:{name}"]
        if i == 5:
            store.log_run(
                RunCard(
                    run_id="run-interrupted",
                    name=name,
                    status=RunStatus.FAILED,
                    tags=[*tags, "track_run_wrapper"],
                    figures=["figs/fig1_spectrum.png"],
                    started_at=f"2026-12-25T0{i}:00:00+00:00",
                )
            )
        store.log_run(
            RunCard(
                run_id=f"run-{i}",
                name=name,
                tags=tags,
                status=RunStatus.SUCCESS,
                started_at=f"2026-12-25T0{i}:01:00+00:00",
                parameters=ParameterSplit(physical={"coupling": 0.1}),
                observables={"response": 0.5},
                figures=[figure],
                data_files=[data],
                overall_health=HealthStatus.PASS,
                health_checks=[
                    ToleranceCheck(
                        name="convergence:grid",
                        value=1e-7,
                        tolerance=1e-5,
                        status=HealthStatus.PASS,
                    )
                ],
            )
        )
    for i in range(12):
        graph.upsert_node(
            ClaimNode(
                id=f"C-{i:02}",
                title=f"Observation {i}",
                statement=f"Observation {i} resolves the response at the stated resolution.",
                kind=ClaimKind.NUMERIC if i < 10 else ClaimKind.QUESTION,
                cluster="Spectrum" if i < 4 else "Driving",
            ),
            actor="agent",
        )
    backtracks = tmp_path / "lemmata/BACKTRACKS.md"
    backtracks.parent.mkdir(parents=True, exist_ok=True)
    backtracks.write_text("# Negative results\n")
    return tmp_path
