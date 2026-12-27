#!/usr/bin/env python3
"""Deterministically reset a Lemmata demo workspace back to its clean seed state.

Removes generated scripts, runs, figures, saved views, non-seed claims, and runtime
`.research/` artifacts, restores seed claim(s) and clean `BACKTRACKS.md` from a
Git seed ref (or clean template), syncs `templates/AGENTS.md` and
`hooks/track_run.py`, writes a clean single-event `.research/events.jsonl`, and
optionally verifies `lemmata frontier`.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRANSMON_DIR = REPO_ROOT / "demos-and-benchmarks/transmon-readout"
DEFAULT_RUN = REPO_ROOT / "evals/transmon-readout-run"

# Copy only seed inputs. A demo left open for inspection may contain a completed trial.
TRANSMON_INPUTS = (
    ".agents/hooks.json",
    ".gitignore",
    "README.md",
    "conventions.yaml",
    "lemmata.yaml",
    "pyproject.toml",
    "uv.lock",
    "knowledge/claims/Q-01.md",
    "notebooks/inspect_sweep.py",
    "hooks/check_nan_and_conventions.py",
    "hooks/guard_gitignored_binaries.py",
    "hooks/preflight_backtracks.py",
    "hooks/run_before_edit.py",
)


def copy_transmon_seed(destination: Path) -> None:
    """Start a separate working copy from the completed demo's seed inputs."""
    destination.mkdir(parents=True, exist_ok=False)
    for name in TRANSMON_INPUTS:
        dest = destination / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(TRANSMON_DIR / "demo" / name, dest)


def _run_git(args: list[str], cwd: Path = REPO_ROOT) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout


def _extract_genesis_event(events_path: Path) -> str | None:
    if not events_path.is_file():
        return None
    for raw in events_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return None
        if isinstance(obj, dict) and obj.get("seq") == 1:
            return line
        return None
    return None


def _rebuild_genesis_events(demo_dir: Path, seed_claim_ids: list[str]) -> list[str]:
    """Create fresh SHA-256 hash-chained seed event(s) when events.jsonl was absent."""
    from lemmata_kg.markdown_store import MarkdownClaimStore

    store = MarkdownClaimStore(demo_dir)
    for seed_id in seed_claim_ids:
        loaded = store.read_claim(seed_id)
        if loaded is None:
            continue
        node, _ = loaded
        store.append_event(
            action="upsert_node",
            actor="lemmata",
            payload={
                "claim_id": node.id,
                "created": True,
                "semantic_sha256": node.semantic_sha256(),
                "status": node.status.value,
            },
        )
    events_path = demo_dir / ".research" / "events.jsonl"
    if not events_path.is_file():
        raise RuntimeError(f"Failed to generate genesis event in {events_path}")
    lines = [
        ln.strip() for ln in events_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ]
    if not lines:
        raise RuntimeError(f"Empty genesis event log in {events_path}")
    return lines


def reset_demo_workspace(
    demo_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
    seed_claims: list[str] | None = None,
    seed_ref: str | None = None,
    sync_templates: bool = True,
    dry_run: bool = False,
) -> dict[str, object]:
    """Reset a demo directory back to its clean seed state."""
    demo_dir = demo_dir.resolve()
    repo_root = repo_root.resolve()
    if not dry_run and demo_dir.is_relative_to(TRANSMON_DIR.resolve()):
        raise ValueError("Reset a working copy outside the completed demo and benchmark.")
    keep_claims = seed_claims or ["Q-01"]
    keep_filenames = {f"{cid}.md" for cid in keep_claims}

    claims_dir = demo_dir / "knowledge" / "claims"
    if not claims_dir.is_dir():
        raise FileNotFoundError(f"Missing claims directory: {claims_dir}")

    events_path = demo_dir / ".research" / "events.jsonl"
    preserved_genesis = _extract_genesis_event(events_path)

    removed_dirs: list[str] = []
    removed_claims: list[str] = []

    for rel in ("scripts", "runs", "figs", ".lemmata", ".research"):
        target = demo_dir / rel
        if target.exists():
            removed_dirs.append(rel)
            if not dry_run:
                shutil.rmtree(target)

    for md_file in sorted(claims_dir.glob("*.md")):
        if md_file.name not in keep_filenames:
            removed_claims.append(md_file.name)
            if not dry_run:
                md_file.unlink()

    restored_from_ref: list[str] = []
    if seed_ref:
        rel_demo = demo_dir.relative_to(repo_root)
        restore_targets = [str(rel_demo / "knowledge" / "BACKTRACKS.md")] + [
            str(rel_demo / "knowledge" / "claims" / name) for name in sorted(keep_filenames)
        ]
        restored_from_ref = restore_targets
        if not dry_run:
            _run_git(["checkout", seed_ref, "--", *restore_targets], cwd=repo_root)
    else:
        # Reset BACKTRACKS.md from templates if available and not restoring via git ref.
        tpl_backtracks = repo_root / "templates" / "BACKTRACKS.md"
        if tpl_backtracks.is_file() and not dry_run:
            shutil.copy2(tpl_backtracks, demo_dir / "knowledge" / "BACKTRACKS.md")

    synced_files: list[str] = []
    if sync_templates:
        tpl_agents = repo_root / "templates" / "AGENTS.md"
        src_track = repo_root / "hooks" / "track_run.py"
        if tpl_agents.is_file():
            synced_files.append("AGENTS.md")
            if not dry_run:
                shutil.copy2(tpl_agents, demo_dir / "AGENTS.md")
        if src_track.is_file():
            synced_files.append("hooks/track_run.py")
            if not dry_run:
                dst_track = demo_dir / "hooks" / "track_run.py"
                dst_track.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_track, dst_track)
                mode = dst_track.stat().st_mode
                dst_track.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    if not dry_run:
        research_dir = demo_dir / ".research"
        research_dir.mkdir(parents=True, exist_ok=True)
        if preserved_genesis is not None:
            (research_dir / "events.jsonl").write_text(
                preserved_genesis + "\n",
                encoding="utf-8",
            )
        else:
            genesis_lines = _rebuild_genesis_events(demo_dir, keep_claims)
            # Strip any auxiliary lock/index files created during genesis rebuild.
            for child in list(research_dir.iterdir()):
                if child.name != "events.jsonl":
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
            (research_dir / "events.jsonl").write_text(
                "\n".join(genesis_lines) + "\n",
                encoding="utf-8",
            )

    return {
        "demo_dir": str(demo_dir),
        "dry_run": dry_run,
        "seed_claims": keep_claims,
        "seed_ref": seed_ref,
        "removed_dirs": removed_dirs,
        "removed_claims": removed_claims,
        "restored_from_ref": restored_from_ref,
        "synced_files": synced_files,
        "preserved_genesis_event": preserved_genesis is not None,
    }


def _verify_frontier(demo_dir: Path, expected_seed_claims: list[str]) -> str:
    env = dict(os.environ)
    proc = subprocess.run(
        ["uv", "run", "lemmata", "frontier", "-w", str(demo_dir)],
        cwd=REPO_ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    out = proc.stdout
    if "event_seq=1" not in out:
        raise RuntimeError(f"Expected event_seq=1 in frontier output, got:\n{out}")
    for cid in expected_seed_claims:
        if cid not in out:
            raise RuntimeError(f"Expected seed claim {cid} in frontier output, got:\n{out}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reset a Lemmata demo workspace cleanly back to its seed state.",
    )
    parser.add_argument(
        "--demo",
        type=Path,
        default=DEFAULT_RUN,
        help="Working copy to reset. The default evals/transmon-readout-run is created on first use.",
    )
    parser.add_argument(
        "--seed-claim",
        action="append",
        dest="seed_claims",
        help="Seed claim ID to keep (repeatable; default: Q-01).",
    )
    parser.add_argument(
        "--seed-ref",
        default=None,
        help="Optional Git ref to restore seed claim(s) and BACKTRACKS.md from (e.g. 66811f6).",
    )
    parser.add_argument(
        "--no-sync-templates",
        action="store_true",
        help="Skip syncing templates/AGENTS.md and hooks/track_run.py.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Run `uv run lemmata frontier` after reset and assert event_seq=1.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report planned actions without modifying any files.",
    )
    args = parser.parse_args(argv)

    demo_dir = args.demo if args.demo.is_absolute() else (REPO_ROOT / args.demo)
    if demo_dir == DEFAULT_RUN and not demo_dir.exists():
        if args.dry_run:
            print(json.dumps({"demo_dir": str(demo_dir), "dry_run": True, "create": True}))
            return 0
        copy_transmon_seed(demo_dir)
    summary = reset_demo_workspace(
        demo_dir,
        repo_root=REPO_ROOT,
        seed_claims=args.seed_claims or ["Q-01"],
        seed_ref=args.seed_ref,
        sync_templates=not args.no_sync_templates,
        dry_run=args.dry_run,
    )
    print(json.dumps(summary, indent=2))
    if args.verify and not args.dry_run:
        out = _verify_frontier(demo_dir, args.seed_claims or ["Q-01"])
        print(out.rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
