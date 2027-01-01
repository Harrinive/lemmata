"""Isolated A/B sandbox provisioning for Antigravity (`agy`) baseline vs. Lemmata runs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from lemmata_cli.scaffolder import init_physics_project

ArmName = Literal["baseline", "lemmata"]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BENCHMARKS_DIR = Path.home() / "Documents" / "Programs" / "lemmata-benchmarks"


@dataclass(frozen=True)
class SandboxLayout:
    """Resolved paths for one isolated A/B trial workspace."""

    arm: ArmName
    workspace_dir: Path
    env: dict[str, str]
    plugin_dir: Path | None = None


def resolve_benchmarks_root(override: Path | None = None) -> Path:
    """Return the untracked external root holding datasets, sandboxes, and raw runs."""
    if override is not None:
        return override.expanduser().resolve()
    env_dir = os.environ.get("LEMMATA_BENCHMARKS_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return DEFAULT_BENCHMARKS_DIR


def ensure_external_dirs(root: Path) -> dict[str, Path]:
    """Create the untracked external folder hierarchy (`datasets/`, `sandboxes/`, `runs/`)."""
    dirs = {
        "root": root,
        "datasets": root / "datasets",
        "sandboxes": root / "sandboxes",
        "runs": root / "runs",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def _git_init_clean(workspace_dir: Path) -> None:
    """Initialize a standalone git repo so Antigravity stops upward discovery here."""
    subprocess.run(
        ["git", "init", "-q", "-b", "main"],
        cwd=workspace_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "benchmark@lemmata.local"],
        cwd=workspace_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Lemmata Benchmark"],
        cwd=workspace_dir,
        check=True,
        capture_output=True,
    )


def _resolve_lemmata_mcp_command(repo_root: Path) -> tuple[str, list[str], dict[str, str]]:
    """Locate `lemmata-mcp` from the current repo venv (or PATH) plus source PYTHONPATH."""
    venv_bin = repo_root / ".venv" / "bin"
    candidate = venv_bin / "lemmata-mcp"
    pkg_srcs = [str(p) for p in sorted((repo_root / "packages").glob("*/src")) if p.is_dir()]
    extra_env: dict[str, str] = {}
    if pkg_srcs:
        extra_env["PYTHONPATH"] = os.pathsep.join(pkg_srcs)

    if candidate.is_file():
        return str(candidate), [], extra_env

    sibling = Path(sys.executable).resolve().parent / "lemmata-mcp"
    if sibling.is_file():
        return str(sibling), [], extra_env

    found = shutil.which("lemmata-mcp")
    if found:
        return found, [], extra_env

    return sys.executable, ["-m", "lemmata_cli.mcp_server"], extra_env


def _install_workspace_lemmata_plugin(workspace_dir: Path, repo_root: Path) -> Path:
    """Stage a workspace-scoped Antigravity plugin at `.agents/plugins/lemmata/`."""
    plugin_root = workspace_dir / ".agents" / "plugins" / "lemmata"
    rules_dir = plugin_root / "rules"
    skills_dst = plugin_root / "skills" / "lemmata"
    rules_dir.mkdir(parents=True, exist_ok=True)

    (plugin_root / "plugin.json").write_text(
        json.dumps({"name": "lemmata"}, indent=2) + "\n",
        encoding="utf-8",
    )

    mcp_cmd, mcp_args, mcp_env = _resolve_lemmata_mcp_command(repo_root)
    mcp_env["LEMMATA_ROOT"] = str(workspace_dir)
    mcp_config = {
        "mcpServers": {
            "lemmata": {
                "command": mcp_cmd,
                "args": mcp_args,
                "env": mcp_env,
            }
        }
    }
    (plugin_root / "mcp_config.json").write_text(
        json.dumps(mcp_config, indent=2) + "\n",
        encoding="utf-8",
    )

    src_context = repo_root / "plugins" / "lemmata" / "prompts" / "physics_context.md"
    if src_context.is_file():
        shutil.copy2(src_context, rules_dir / "AGENTS.md")

    src_skills = repo_root / "plugins" / "lemmata" / "skills" / "lemmata"
    if src_skills.is_dir():
        if skills_dst.exists():
            shutil.rmtree(skills_dst)
        shutil.copytree(src_skills, skills_dst)

    return plugin_root


def prepare_sandbox(
    sandbox_dir: Path,
    arm: ArmName,
    *,
    input_files: dict[str, Path] | None = None,
    repo_root: Path = REPO_ROOT,
    domain: str = "general-physics",
) -> SandboxLayout:
    """Create a fresh isolated sandbox for either `baseline` or `lemmata`."""
    workspace = sandbox_dir.expanduser().resolve()
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True, exist_ok=True)

    _git_init_clean(workspace)

    for rel_dest, src_path in (input_files or {}).items():
        dst = workspace / rel_dest
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src_path.is_dir():
            shutil.copytree(src_path, dst)
        else:
            shutil.copy2(src_path, dst)

    env = dict(os.environ)
    env.pop("LEMMATA_ROOT", None)
    plugin_dir: Path | None = None

    if arm == "lemmata":
        init_physics_project(workspace, domain=domain)
        plugin_dir = _install_workspace_lemmata_plugin(workspace, repo_root)
        venv_bin = repo_root / ".venv" / "bin"
        if venv_bin.is_dir():
            env["PATH"] = f"{venv_bin}{os.pathsep}{env.get('PATH', '')}"
        env["LEMMATA_ROOT"] = str(workspace)

    return SandboxLayout(
        arm=arm,
        workspace_dir=workspace,
        env=env,
        plugin_dir=plugin_dir,
    )


def collect_lemmata_telemetry(workspace_dir: Path) -> dict[str, Any]:
    """Summarize Lemmata workspace artifacts emitted during a run (no external grading)."""
    lemmata_dir = workspace_dir / "lemmata"
    if not lemmata_dir.is_dir():
        return {"lemmata_initialized": False}

    claims = sorted(p.stem for p in (lemmata_dir / "claims").glob("*.md")) if (lemmata_dir / "claims").is_dir() else []
    receipts = sorted(p.name for p in (lemmata_dir / "receipts").glob("*.json")) if (lemmata_dir / "receipts").is_dir() else []
    runs_jsonl = lemmata_dir / "runs.jsonl"
    run_lines = [ln for ln in runs_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()] if runs_jsonl.is_file() else []
    figs_jsonl = lemmata_dir / "figures.jsonl"
    fig_lines = [ln for ln in figs_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()] if figs_jsonl.is_file() else []
    return {
        "lemmata_initialized": True,
        "claim_count": len(claims),
        "claim_ids": claims,
        "receipt_count": len(receipts),
        "run_card_count": len(run_lines),
        "figure_count": len(fig_lines),
    }
