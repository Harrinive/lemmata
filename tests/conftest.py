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
    (repo / ".gitignore").write_text("*.h5\n*.hdf5\n*.npz\n*.ckpt\n.research/\n", encoding="utf-8")
    (repo / "README.md").write_text("# Test Physics Project\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    return repo
