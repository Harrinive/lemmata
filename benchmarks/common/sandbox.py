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
from lemmata_core import (
    CuratorConfig,
    load_lemmata_config,
    save_lemmata_config,
    workspace_config_path,
)

ArmName = Literal["baseline", "lemmata"]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BENCHMARKS_DIR = Path.home() / "Documents" / "Programs" / "lemmata-benchmarks"

_STRIPPED_ENV_KEYS = (
    "LEMMATA_ROOT",
    "LEMMATA_PROJECT_ROOT",
    "LEMMATA_BENCHMARKS_DIR",
    "HF_TOKEN",
    "HUGGING_FACE_HUB_TOKEN",
    "HUGGINGFACE_HUB_CACHE",
)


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
        ["git", "init", "-q"],
        cwd=workspace_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "symbolic-ref", "HEAD", "refs/heads/main"],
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

    sibling = Path(sys.executable).parent / "lemmata-mcp"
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
    mcp_env["LEMMATA_PROJECT_ROOT"] = str(workspace_dir)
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

    src_agy_hooks = repo_root / "plugins" / "lemmata" / "agy_hooks.py"
    if src_agy_hooks.is_file():
        shutil.copy2(src_agy_hooks, plugin_root / "agy_hooks.py")
        hooks_cfg = {
            "lemmata-lifecycle": {
                "PostToolUse": [
                    {
                        "matcher": "write_file|edit_file|multi_replace_file_content",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3 ./agy_hooks.py post-tool",
                                "timeout": 10,
                            }
                        ],
                    }
                ],
                "PreInvocation": [
                    {
                        "type": "command",
                        "command": "python3 ./agy_hooks.py pre-invocation",
                        "timeout": 10,
                    }
                ],
            }
        }
        (plugin_root / "hooks.json").write_text(
            json.dumps(hooks_cfg, indent=2) + "\n",
            encoding="utf-8",
        )

    return plugin_root


def prepare_sandbox(
    sandbox_dir: Path,
    arm: ArmName,
    *,
    input_files: dict[str, Path] | None = None,
    repo_root: Path = REPO_ROOT,
    domain: str = "general-physics",
    opb_python_bin: Path | None = None,
    curator_model: str = "gemini-4-neon-medium",
    cpu_threads: int = 8,
) -> SandboxLayout:
    """Create a fresh isolated sandbox for either `baseline` or `lemmata`."""
    workspace = sandbox_dir.expanduser().resolve()
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "submission").mkdir(parents=True, exist_ok=True)

    _git_init_clean(workspace)

    for rel_dest, src_path in (input_files or {}).items():
        dst = workspace / rel_dest
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src_path.is_dir():
            shutil.copytree(src_path, dst)
        else:
            shutil.copy2(src_path, dst)

    env = dict(os.environ)
    for key in _STRIPPED_ENV_KEYS:
        env.pop(key, None)

    thread_str = str(max(1, cpu_threads))
    env["OMP_NUM_THREADS"] = thread_str
    env["OPENBLAS_NUM_THREADS"] = thread_str
    env["MKL_NUM_THREADS"] = thread_str
    env["NUMBA_NUM_THREADS"] = thread_str
    env["VECLIB_MAXIMUM_THREADS"] = thread_str
    env["LANG"] = "C.UTF-8"
    env["LC_ALL"] = "C.UTF-8"

    path_prefixes: list[str] = []
    if opb_python_bin is not None:
        # Use abspath (not resolve) so venv symlinks keep pointing at the venv's bin/.
        opb_bin_dir = str(Path(os.path.abspath(str(opb_python_bin.expanduser()))).parent)
        path_prefixes.append(opb_bin_dir)

    plugin_dir: Path | None = None
    if arm == "lemmata":
        init_physics_project(workspace, domain=domain)
        cfg_path = workspace_config_path(workspace)
        cfg = load_lemmata_config(cfg_path)
        cfg = cfg.model_copy(
            update={
                "curator": CuratorConfig(
                    backend="agy_cli",
                    model=curator_model,
                    reasoning_effort="medium",
                    debounce_seconds=8.0,
                    trigger_on_milestones=True,
                    figure_polish_mode="on_lint",
                )
            }
        )
        save_lemmata_config(cfg, cfg_path)
        plugin_dir = _install_workspace_lemmata_plugin(workspace, repo_root)
        venv_bin = repo_root / ".venv" / "bin"
        sibling_bin = Path(sys.executable).parent
        if venv_bin.is_dir():
            path_prefixes.append(str(venv_bin))
        elif (sibling_bin / "lemmata").is_file():
            path_prefixes.append(str(sibling_bin))
        env["LEMMATA_ROOT"] = str(workspace)
        env["LEMMATA_PROJECT_ROOT"] = str(workspace)
        mpl_dir = workspace / ".lemmata" / "mplconfig"
        mpl_dir.mkdir(parents=True, exist_ok=True)
        env["MPLCONFIGDIR"] = str(mpl_dir)

    if path_prefixes:
        # Keep opb-venv FIRST so both arms run identical python3 scientific packages,
        # while Lemmata CLI binaries resolve right behind it in Arm B.
        env["PATH"] = os.pathsep.join([*path_prefixes, env.get("PATH", "")])

    return SandboxLayout(
        arm=arm,
        workspace_dir=workspace,
        env=env,
        plugin_dir=plugin_dir,
    )


def collect_lemmata_telemetry(workspace_dir: Path, *, include_audit: bool = False) -> dict[str, Any]:
    """Summarize Lemmata workspace artifacts emitted during a run."""
    lemmata_dir = workspace_dir / "lemmata"
    if not lemmata_dir.is_dir():
        return {"lemmata_initialized": False}

    claims_dir = lemmata_dir / "claims"
    notes_dir = lemmata_dir / "notes"
    receipts_dir = lemmata_dir / "receipts"
    claims = sorted(p.stem for p in claims_dir.glob("*.md")) if claims_dir.is_dir() else []
    notes = sorted(p.name for p in notes_dir.glob("*.md")) if notes_dir.is_dir() else []
    receipts = sorted(p.name for p in receipts_dir.glob("*.json")) if receipts_dir.is_dir() else []
    runs_jsonl = lemmata_dir / "runs.jsonl"
    run_lines = [ln for ln in runs_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()] if runs_jsonl.is_file() else []
    figs_jsonl = lemmata_dir / "figures.jsonl"
    fig_lines = [ln for ln in figs_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()] if figs_jsonl.is_file() else []
    bt_path = lemmata_dir / "BACKTRACKS.md"
    bt_bytes = bt_path.stat().st_size if bt_path.is_file() else 0

    figures_on_disk: list[str] = []
    for ext in ("*.png", "*.svg"):
        for fp in workspace_dir.rglob(ext):
            if ".lemmata" in fp.parts or ".git" in fp.parts or ".agents" in fp.parts:
                continue
            figures_on_disk.append(fp.relative_to(workspace_dir).as_posix())
    figures_on_disk.sort()

    local_receipts_dir = workspace_dir / ".lemmata" / "receipts"
    local_receipts = sorted(p.name for p in local_receipts_dir.glob("*.json")) if local_receipts_dir.is_dir() else []

    out: dict[str, Any] = {
        "lemmata_initialized": True,
        "claim_count": len(claims),
        "claim_ids": claims,
        "lab_note_count": len(notes),
        "lab_notes": notes,
        "receipt_count": len(receipts),
        "local_receipt_count": len(local_receipts),
        "run_card_count": len(run_lines),
        "figure_registry_count": len(fig_lines),
        "figures_on_disk": figures_on_disk,
        "backtracks_bytes": bt_bytes,
    }

    if include_audit:
        try:
            from lemmata_kg import analyze_knowledge_graph

            audit = analyze_knowledge_graph(workspace_dir)
            out["kg_audit"] = {
                "issue_count": len(audit.issues),
                "issues": [
                    i.model_dump(mode="json") if hasattr(i, "model_dump") else i
                    for i in audit.issues[:30]
                ],
                "summary": audit.summary.model_dump(mode="json") if hasattr(audit, "summary") and hasattr(audit.summary, "model_dump") else (getattr(audit, "summary", None)),
            }
        except Exception as exc:
            out["kg_audit"] = {"error": str(exc)}
        try:
            from lemmata_verify.plot_lint import lint_workspace_figures

            plot_scripts = [
                p.relative_to(workspace_dir).as_posix()
                for p in sorted(workspace_dir.rglob("*.py"))
                if ".lemmata" not in p.parts and ".git" not in p.parts and ".agents" not in p.parts
            ][:40]
            lints = lint_workspace_figures(
                workspace_dir,
                source_files=plot_scripts,
                uncaptioned_figures=figures_on_disk if not fig_lines else (),
            )
            out["plot_lint"] = {
                "finding_count": len(lints),
                "findings": [f.model_dump(mode="json") for f in lints[:25]],
            }
        except Exception as exc:
            out["plot_lint"] = {"error": str(exc)}

    return out
