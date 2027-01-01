"""Benchmark adapter protocol for plugging external physics suites into the A/B harness."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class BenchmarkTask:
    """One external benchmark task prepared for A/B execution."""

    suite: str
    task_id: str
    prompt: str
    input_files: dict[str, Path] = field(default_factory=dict)
    timeout_s: float = 1800.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GradeResult:
    """Official verifier verdict produced outside the agent sandbox."""

    passed: bool
    score: float
    details: dict[str, Any] = field(default_factory=dict)


class BenchmarkAdapter(Protocol):
    """Contract implemented by each external suite adapter (SciCode, OpenPhysics, etc.)."""

    suite_name: str

    def load_tasks(self, dataset_dir: Path, task_ids: list[str] | None = None) -> list[BenchmarkTask]: ...

    def grade(self, task: BenchmarkTask, sandbox_dir: Path, dataset_dir: Path) -> GradeResult: ...
