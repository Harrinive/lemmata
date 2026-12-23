"""Physics research repository scaffolding for `lemmata init`."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import yaml
from lemmata_core.config import DEFAULT_EVENTS_REL
from lemmata_core.conventions import superconducting_qubit_conventions
from pydantic import BaseModel, Field

from lemmata_cli.paths import find_lemmata_root

DEFAULT_GITIGNORE = """# Scientific binaries & checkpoints (protected by lemmata / lemmata-gc)
*.h5
*.hdf5
*.npz
*.zarr/
*.ckpt
*.jld2

# Local project virtual environment & disposable caches
.venv/
.research/
__pycache__/
*.pyc
.pytest_cache/
"""

FALLBACK_HOOKS_JSON = {
    "beforePrompt": {
        "run": "python3 hooks/preflight_backtracks.py",
        "timeout": 10,
    },
    "beforeEdit": {
        "run": "python3 hooks/run_before_edit.py",
        "timeout": 10,
    },
    "afterTurn": {
        "run": "python3 hooks/check_nan_and_conventions.py",
        "timeout": 20,
        "rounds": 2,
    },
}


class ScaffoldResult(BaseModel):
    """Summary of files created or skipped by `lemmata init` or `lemmata publish init`."""

    target_dir: str
    created: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    git_initialized: bool = False
    env_synced: bool = False
    sync_error: str | None = None


def slugify_project_name(name: str) -> str:
    """Convert an arbitrary project label into a PEP 508-valid distribution name."""
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip().lower()).strip("-._")
    return slug or "physics-project"


def render_project_pyproject(project_name: str, domain: str) -> str:
    """Render a clean single-environment `pyproject.toml` shared by scripts, Marimo, and VS Code."""
    slug = slugify_project_name(project_name)
    safe_domain = domain.replace('"', "'")
    return f"""[project]
name = "{slug}"
version = "0.1.0"
description = "Physics research project ({safe_domain})"
requires-python = ">=3.11"
dependencies = [
    "numpy>=2.0",
    "scipy>=1.14",
    "h5py>=3.12",
    "matplotlib>=3.9",
    "marimo>=0.10",
    "sillon>=2.3",
]

[tool.marimo.runtime]
auto_instantiate = true
"""


def _is_inside_git_repo(directory: Path) -> bool:
    if (directory / ".git").exists():
        return True
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=directory,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.returncode == 0 and proc.stdout.strip() == "true"
    except (OSError, subprocess.SubprocessError):
        return False


def _copy_if_allowed(
    src: Path, dest: Path, *, force: bool, rel_root: Path, result: ScaffoldResult
) -> None:
    rel = str(dest.relative_to(rel_root))
    if dest.exists() and not force:
        result.skipped.append(rel)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    result.created.append(rel)


def _write_if_allowed(
    content: str, dest: Path, *, force: bool, rel_root: Path, result: ScaffoldResult
) -> None:
    rel = str(dest.relative_to(rel_root))
    if dest.exists() and not force:
        result.skipped.append(rel)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")
    result.created.append(rel)


def init_physics_project(
    target_dir: Path,
    *,
    name: str | None = None,
    domain: str = "general-physics",
    force: bool = False,
    init_git: bool = True,
    sync_env: bool = False,
    with_hpc: bool = False,
    lemmata_root: Path | None = None,
) -> ScaffoldResult:
    """Scaffold a clean exploratory physics repository with one `uv` Python/Marimo environment.

    Publication/Overleaf files (`calkit.yaml`, `paper/main.tex`) are opt-in via
    `lemmata publish init` so exploratory workspaces stay clutter-free.
    """
    dest_root = target_dir.expanduser().resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    root = (lemmata_root or find_lemmata_root()).resolve()
    templates_dir = root / "templates"
    hooks_dir = root / "hooks"
    if not templates_dir.is_dir():
        raise FileNotFoundError(
            f"Templates directory not found at {templates_dir}. "
            "Set LEMMATA_ROOT or reinstall lemmata with bundled assets."
        )
    if not hooks_dir.is_dir():
        raise FileNotFoundError(
            f"Hooks directory not found at {hooks_dir}. "
            "Set LEMMATA_ROOT or reinstall lemmata with bundled assets."
        )

    project_name = name or dest_root.name
    result = ScaffoldResult(target_dir=str(dest_root))

    # Create standard exploratory directory layout
    for rel_dir in (
        "knowledge/claims",
        ".research/trash",
        "runs",
        "notebooks",
        "contracts",
        ".agents",
    ):
        (dest_root / rel_dir).mkdir(parents=True, exist_ok=True)

    # 1. Single `uv`-managed project environment (`pyproject.toml`)
    _write_if_allowed(
        render_project_pyproject(project_name, domain),
        dest_root / "pyproject.toml",
        force=force,
        rel_root=dest_root,
        result=result,
    )

    # 2. lemmata.yaml (customized with project_name and domain)
    harness_src = templates_dir / "lemmata.yaml"
    harness_dest = dest_root / "lemmata.yaml"
    if harness_src.is_file():
        if harness_dest.exists() and not force:
            result.skipped.append("lemmata.yaml")
        else:
            raw_cfg = yaml.safe_load(harness_src.read_text(encoding="utf-8")) or {}
            raw_cfg["project_name"] = project_name
            raw_cfg["domain"] = domain
            harness_dest.write_text(
                yaml.safe_dump(raw_cfg, sort_keys=False), encoding="utf-8"
            )
            result.created.append("lemmata.yaml")

    # 3. Exploratory starter templates (zero placeholder calkit.yaml clutter)
    is_sc_qubits = domain.strip().lower() in {
        "superconducting-qubits",
        "superconducting_qubits",
        "circuit-qed",
        "cqed",
    }
    if is_sc_qubits:
        q_yaml = (
            "# Superconducting-qubit convention lock (`conventions.yaml`).\n"
            + yaml.safe_dump(
                superconducting_qubit_conventions().model_dump(mode="json", exclude_none=True),
                sort_keys=False,
            )
        )
        _write_if_allowed(
            q_yaml,
            dest_root / "conventions.yaml",
            force=force,
            rel_root=dest_root,
            result=result,
        )

    template_map: list[tuple[str, str]] = [
        ("AGENTS.md", "AGENTS.md"),
        ("BACKTRACKS.md", "knowledge/BACKTRACKS.md"),
        ("notebook_starter.py", "notebooks/inspect_sweep.py"),
    ]
    if not is_sc_qubits:
        template_map.insert(1, ("conventions.yaml", "conventions.yaml"))
    if with_hpc:
        template_map.append(("srunx_cluster.toml", "srunx.toml"))
    for src_name, dest_rel in template_map:
        src_path = templates_dir / src_name
        if src_path.is_file():
            _copy_if_allowed(
                src_path,
                dest_root / dest_rel,
                force=force,
                rel_root=dest_root,
                result=result,
            )

    # 4. Install `.agents/hooks.json` and hook scripts from `hooks/`
    hooks_json_src = hooks_dir / "hooks.json"
    if hooks_json_src.is_file():
        _copy_if_allowed(
            hooks_json_src,
            dest_root / ".agents" / "hooks.json",
            force=force,
            rel_root=dest_root,
            result=result,
        )
    else:
        _write_if_allowed(
            json.dumps(FALLBACK_HOOKS_JSON, indent=2) + "\n",
            dest_root / ".agents" / "hooks.json",
            force=force,
            rel_root=dest_root,
            result=result,
        )

    if hooks_dir.is_dir():
        for script in sorted(hooks_dir.glob("*.py")):
            _copy_if_allowed(
                script,
                dest_root / "hooks" / script.name,
                force=force,
                rel_root=dest_root,
                result=result,
            )

    # 5. Initialize `.gitignore` and empty `.research/events.jsonl`
    _write_if_allowed(
        DEFAULT_GITIGNORE,
        dest_root / ".gitignore",
        force=force,
        rel_root=dest_root,
        result=result,
    )
    _write_if_allowed(
        "",
        dest_root / DEFAULT_EVENTS_REL,
        force=force,
        rel_root=dest_root,
        result=result,
    )

    # 6. Optional `git init` if not already inside a Git repository
    if init_git and not _is_inside_git_repo(dest_root):
        try:
            proc = subprocess.run(
                ["git", "init", "-b", "main"],
                cwd=dest_root,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode != 0:
                proc = subprocess.run(
                    ["git", "init"],
                    cwd=dest_root,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
            result.git_initialized = proc.returncode == 0
        except (OSError, subprocess.SubprocessError):
            result.git_initialized = False

    # 7. Optional `uv sync` to provision the unified project `.venv` immediately
    if sync_env:
        uv_bin = shutil.which("uv")
        if not uv_bin:
            result.env_synced = False
            result.sync_error = "uv not found on PATH"
        else:
            child_env = {
                k: v
                for k, v in os.environ.items()
                if k not in {"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"}
            }
            try:
                proc = subprocess.run(
                    [uv_bin, "sync"],
                    cwd=dest_root,
                    env=child_env,
                    capture_output=True,
                    text=True,
                    timeout=300,
                    check=False,
                )
                result.env_synced = proc.returncode == 0
                if not result.env_synced:
                    err_txt = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()
                    result.sync_error = err_txt[:400] or f"uv sync exited with code {proc.returncode}"
            except (OSError, subprocess.SubprocessError) as exc:
                result.env_synced = False
                result.sync_error = str(exc)

    return result


def init_publish_layer(
    target_dir: Path,
    *,
    name: str | None = None,
    force: bool = False,
    lemmata_root: Path | None = None,
) -> ScaffoldResult:
    """Scaffold opt-in Calkit + LaTeX (`\\ckfigure`/`\\ckvalue`) manuscript binding."""
    dest_root = target_dir.expanduser().resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    root = (lemmata_root or find_lemmata_root()).resolve()
    templates_dir = root / "templates"
    if not templates_dir.is_dir():
        raise FileNotFoundError(
            f"Templates directory not found at {templates_dir}. "
            "Set LEMMATA_ROOT or reinstall lemmata with bundled assets."
        )

    project_name = name
    if not project_name and (dest_root / "lemmata.yaml").is_file():
        raw_h = yaml.safe_load((dest_root / "lemmata.yaml").read_text(encoding="utf-8")) or {}
        if isinstance(raw_h, dict) and isinstance(raw_h.get("project_name"), str):
            project_name = raw_h["project_name"]
    project_name = project_name or dest_root.name

    result = ScaffoldResult(target_dir=str(dest_root))
    (dest_root / "paper" / "figs").mkdir(parents=True, exist_ok=True)

    calkit_src = templates_dir / "calkit.yaml"
    calkit_dest = dest_root / "calkit.yaml"
    if calkit_src.is_file():
        if calkit_dest.exists() and not force:
            result.skipped.append("calkit.yaml")
        else:
            raw_ck = yaml.safe_load(calkit_src.read_text(encoding="utf-8")) or {}
            if isinstance(raw_ck, dict):
                raw_ck["name"] = slugify_project_name(project_name)
                raw_ck["title"] = project_name
                calkit_dest.write_text(
                    yaml.safe_dump(raw_ck, sort_keys=False), encoding="utf-8"
                )
                result.created.append("calkit.yaml")

    paper_src = templates_dir / "paper_main.tex"
    if paper_src.is_file():
        _copy_if_allowed(
            paper_src,
            dest_root / "paper" / "main.tex",
            force=force,
            rel_root=dest_root,
            result=result,
        )

    return result
