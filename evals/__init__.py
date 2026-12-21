"""Automated UI/UX & Backend Harness Evaluation Suite for `lemmata` (Milestones 7–8).

Modules:
- `evals.fixtures`: Adversarial Fluxonium & held-out Transmon physics workspace generators.
- `evals.ui_hillclimb`: Playwright + local Chrome + offline `axe-core` Layer-1/2 evaluator (I1–I7).
- `evals.test_offline_harness`: Fast `$0` CI-blocking backend invariants (H1–H4).
- `evals.run_live_evals`: Headless Claude/Codex natural-prompt trajectory runner (S1–S6, `pass^k`).
"""

from __future__ import annotations

from evals.fixtures import (
    build_fluxonium_adversarial_fixture,
    build_transmon_heldout_fixture,
)

__all__ = [
    "build_fluxonium_adversarial_fixture",
    "build_transmon_heldout_fixture",
]
