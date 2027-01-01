"""Unified A/B benchmark CLI for Antigravity (`agy`) Neon High baseline vs. Lemmata.

Usage (synthetic smoke test only — no real benchmark datasets required):
    uv run python -m benchmarks.common.runner --smoke-test
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from benchmarks.common.agy_runner import DEFAULT_AGY_MODEL, run_agy
from benchmarks.common.sandbox import (
    ArmName,
    collect_lemmata_telemetry,
    ensure_external_dirs,
    prepare_sandbox,
    resolve_benchmarks_root,
)

SMOKE_TEST_PROMPT = (
    "Smoke test only — do NOT run simulations or edit files. "
    "1) Compute 17 * 23 and report the exact integer. "
    "2) If a Lemmata MCP server exposing `query_knowledge` is available in your session, "
    "call `query_knowledge` once (e.g., mode='summary') and report `LEMMATA_MCP: AVAILABLE` "
    "plus whether the call succeeded; otherwise report `LEMMATA_MCP: ABSENT` without fabricating tools. "
    "Reply in at most 5 concise lines."
)

_LEMMATA_AVAILABLE_RE = re.compile(r"LEMMATA_MCP\s*:\s*AVAILABLE", re.IGNORECASE)
_LEMMATA_ABSENT_RE = re.compile(r"LEMMATA_MCP\s*:\s*ABSENT", re.IGNORECASE)


def _utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def run_smoke_test(
    *,
    benchmarks_root: Path,
    model: str = DEFAULT_AGY_MODEL,
    timeout_s: float = 120.0,
    arms: tuple[ArmName, ...] = ("baseline", "lemmata"),
    no_server: bool = True,
) -> dict[str, Any]:
    """Run a fast 2-arm synthetic smoke test verifying `agy` + Lemmata workspace isolation."""
    dirs = ensure_external_dirs(benchmarks_root)
    run_id = f"smoke-{_utc_stamp()}"
    run_out_dir = dirs["runs"] / run_id
    run_out_dir.mkdir(parents=True, exist_ok=True)

    results: dict[str, Any] = {
        "run_id": run_id,
        "mode": "smoke_test",
        "model": model,
        "benchmarks_root": str(benchmarks_root),
        "arms": {},
    }

    for arm in arms:
        sandbox_dir = dirs["sandboxes"] / run_id / "smoke-01" / arm
        layout = prepare_sandbox(sandbox_dir, arm)
        res = run_agy(
            SMOKE_TEST_PROMPT,
            cwd=layout.workspace_dir,
            env=layout.env,
            model=model,
            timeout_s=timeout_s,
            no_server=no_server,
        )

        arm_log_dir = run_out_dir / arm
        arm_log_dir.mkdir(parents=True, exist_ok=True)
        (arm_log_dir / "stdout.jsonl").write_text(res.stdout, encoding="utf-8")
        (arm_log_dir / "stderr.log").write_text(res.stderr, encoding="utf-8")
        (arm_log_dir / "reply.txt").write_text(res.assistant_text, encoding="utf-8")

        math_ok = "391" in res.assistant_text
        lemmata_available = bool(_LEMMATA_AVAILABLE_RE.search(res.assistant_text))
        lemmata_absent = bool(_LEMMATA_ABSENT_RE.search(res.assistant_text))
        isolation_ok = (lemmata_absent and not lemmata_available) if arm == "baseline" else (
            lemmata_available and len(res.tool_calls) >= 1
        )
        telemetry = collect_lemmata_telemetry(layout.workspace_dir)

        results["arms"][arm] = {
            "exit_code": res.exit_code,
            "status": res.status,
            "timed_out": res.timed_out,
            "reported_model": res.reported_model,
            "conversation_id": res.conversation_id,
            "wall_seconds": res.wall_seconds,
            "reported_duration_seconds": res.reported_duration_seconds,
            "num_turns": res.num_turns,
            "usage": res.usage,
            "raw_event_count": res.raw_event_count,
            "math_check_391": math_ok,
            "lemmata_mcp_available": lemmata_available,
            "lemmata_mcp_absent": lemmata_absent,
            "isolation_ok": isolation_ok,
            "tool_calls": res.tool_calls,
            "mcp_tools_used": res.mcp_tools_used,
            "workspace_dir": str(layout.workspace_dir),
            "telemetry": telemetry,
            "assistant_preview": res.assistant_text[:500],
            "stderr_preview": res.stderr[:500],
        }

    summary_path = run_out_dir / "summary.json"
    summary_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    results["summary_path"] = str(summary_path)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run A/B benchmark harnesses on Antigravity (`agy`) Neon High.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run a synthetic 2-arm smoke test (no external benchmark datasets).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_AGY_MODEL,
        help=f"Antigravity CLI model ID (default: {DEFAULT_AGY_MODEL}).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Per-arm print timeout in seconds (default: 120).",
    )
    parser.add_argument(
        "--benchmarks-dir",
        type=Path,
        default=None,
        help="Override external untracked benchmark root (default: $LEMMATA_BENCHMARKS_DIR).",
    )
    parser.add_argument(
        "--use-shared-server",
        action="store_true",
        help="Attach to shared `agy` server instead of passing `--no-server`.",
    )
    args = parser.parse_args(argv)

    if not args.smoke_test:
        parser.error("Only --smoke-test is enabled until external suite adapters are activated.")

    root = resolve_benchmarks_root(args.benchmarks_dir)
    summary = run_smoke_test(
        benchmarks_root=root,
        model=args.model,
        timeout_s=args.timeout,
        no_server=not args.use_shared_server,
    )
    print(json.dumps(summary, indent=2))
    arms = summary["arms"]
    ok = (
        arms["baseline"]["exit_code"] == 0
        and arms["baseline"]["math_check_391"]
        and arms["baseline"]["isolation_ok"]
        and arms["lemmata"]["exit_code"] == 0
        and arms["lemmata"]["math_check_391"]
        and arms["lemmata"]["isolation_ok"]
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
