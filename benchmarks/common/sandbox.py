"""Isolated A/B sandbox provisioning for Antigravity (`agy`) baseline vs. Lemmata runs."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from lemmata_cli.plugins_installer import install_antigravity_plugin
from lemmata_cli.scaffolder import init_physics_project
from lemmata_core import (
    CuratorConfig,
    EpistemicStatus,
    HostProfile,
    load_backtracks,
    load_lemmata_config,
    save_lemmata_config,
    workspace_config_path,
)
from lemmata_core.paths import PYTHON_ENV_DIR_NAMES, is_third_party_python_dir

ArmName = Literal["baseline", "lemmata"]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BENCHMARKS_DIR = Path.home() / "Documents" / "Programs" / "lemmata-benchmarks"
FIGURE_SUFFIXES = frozenset({".png", ".svg", ".jpg", ".jpeg", ".webp", ".pdf"})
_IGNORED_WALK_PARTS = frozenset(
    {
        ".lemmata",
        ".git",
        ".agents",
        "node_modules",
        "pydeps",
        *PYTHON_ENV_DIR_NAMES,
    }
)

_STRIPPED_ENV_KEYS = (
    "LEMMATA_ROOT",
    "LEMMATA_PROJECT_ROOT",
    "LEMMATA_BENCHMARKS_DIR",
    "VIRTUAL_ENV",
    "PYTHONPATH",
    "RSI_ANSWER_KEY",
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
    agy_bin: str = "agy"


def resolve_agy_bin(env: Mapping[str, str] | None = None) -> str:
    """Resolve the `agy` binary before stripping Lemmata entries from baseline PATH."""
    src_env = os.environ if env is None else env
    override = str(src_env.get("AGY_BIN") or "").strip()
    if override:
        expanded = os.path.expanduser(override)
        if os.sep in expanded or (os.altsep and os.altsep in expanded):
            return os.path.abspath(expanded)
        found_override = shutil.which(expanded, path=src_env.get("PATH"))
        return os.path.abspath(found_override) if found_override else expanded
    found = shutil.which("agy", path=src_env.get("PATH"))
    return os.path.abspath(found) if found else "agy"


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


def resolve_lemmata_cli_bin(repo_root: Path = REPO_ROOT) -> str:
    """Locate the `lemmata` CLI executable from the repo venv, active Python, or PATH."""
    lemmata_bin = repo_root / ".venv" / "bin" / "lemmata"
    if lemmata_bin.is_file():
        return str(lemmata_bin)
    sibling_bin = Path(sys.executable).parent / "lemmata"
    if sibling_bin.is_file():
        return str(sibling_bin)
    return shutil.which("lemmata") or "lemmata"


def discover_workspace_figures(workspace_dir: Path) -> list[str]:
    """Return sorted relative POSIX paths for figure files inside `workspace_dir`."""
    found: list[str] = []
    root = workspace_dir.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in _IGNORED_WALK_PARTS and not is_third_party_python_dir(base / d)
        )
        for fname in sorted(filenames):
            fp = base / fname
            if fp.suffix.lower() not in FIGURE_SUFFIXES:
                continue
            try:
                if not fp.is_file():
                    continue
            except OSError:
                continue
            found.append(fp.relative_to(root).as_posix())
    found.sort()
    return found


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

    return sys.executable, ["-m", "lemmata_cli.workbench_mcp"], extra_env


def _install_workspace_lemmata_plugin(workspace_dir: Path, repo_root: Path) -> Path:
    """Stage a workspace-scoped Antigravity plugin at `.agents/plugins/lemmata/`."""
    mcp_cmd, mcp_args, mcp_env = _resolve_lemmata_mcp_command(repo_root)
    mcp_env["LEMMATA_PROJECT_ROOT"] = str(workspace_dir)
    venv_bin = repo_root / ".venv" / "bin"
    resolved_venv_bin = venv_bin if venv_bin.is_dir() else Path(sys.executable).parent
    return Path(
        install_antigravity_plugin(
            workspace_dir / ".agents" / "plugins",
            plugins_dir=repo_root / "plugins",
            venv_bin=resolved_venv_bin,
            mcp_command=mcp_cmd,
            mcp_args=mcp_args,
            mcp_env=mcp_env,
            include_mcp_config=True,
        )
    )


def _strip_lemmata_path_entries(raw_path: str, repo_root: Path) -> str:
    blocked: set[str] = set()
    for cand in (repo_root / ".venv" / "bin", Path(sys.executable).parent):
        blocked.add(os.path.normpath(str(cand)))
        with contextlib.suppress(OSError):
            blocked.add(os.path.normpath(str(cand.resolve())))
    kept: list[str] = []
    for entry in raw_path.split(os.pathsep):
        if not entry:
            continue
        norm = os.path.normpath(entry)
        try:
            resolved = os.path.normpath(str(Path(entry).resolve()))
        except OSError:
            resolved = norm
        if norm in blocked or resolved in blocked:
            continue
        entry_dir = Path(entry)
        if (entry_dir / "lemmata").is_file() or (entry_dir / "lemmata-mcp").is_file():
            continue
        kept.append(entry)
    return os.pathsep.join(kept)


def prepare_sandbox(
    sandbox_dir: Path,
    arm: ArmName,
    *,
    input_files: dict[str, Path] | None = None,
    repo_root: Path = REPO_ROOT,
    domain: str = "general-physics",
    opb_python_bin: Path | None = None,
    curator_model: str = "gemini-4-neon-medium",
    figure_polish_mode: Literal["off", "on_lint", "always"] = "always",
    cpu_threads: int = 8,
    slurm_host_profile: HostProfile | None = None,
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
            shutil.copytree(src_path, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src_path, dst)

    env = dict(os.environ)
    resolved_agy_bin = resolve_agy_bin(env)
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

    mpl_dir = workspace.parent / f".mplconfig-{workspace.name}"
    mpl_dir.mkdir(parents=True, exist_ok=True)
    env["MPLCONFIGDIR"] = str(mpl_dir)

    base_path = (
        _strip_lemmata_path_entries(env.get("PATH", ""), repo_root)
        if arm == "baseline"
        else env.get("PATH", "")
    )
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
        updates: dict[str, Any] = {
            "curator": CuratorConfig(
                backend="agy_cli",
                model=curator_model,
                reasoning_effort="medium",
                debounce_seconds=8.0,
                trigger_on_milestones=True,
                figure_polish_mode=figure_polish_mode,
            )
        }
        if slurm_host_profile is not None:
            merged_hosts = dict(cfg.hosts)
            merged_hosts[slurm_host_profile.name] = slurm_host_profile
            updates["hosts"] = merged_hosts
        cfg = cfg.model_copy(update=updates)
        save_lemmata_config(cfg, cfg_path)
        plugin_dir = _install_workspace_lemmata_plugin(workspace, repo_root)
        venv_bin = repo_root / ".venv" / "bin"
        sibling_bin = Path(sys.executable).parent
        if venv_bin.is_dir():
            path_prefixes.append(str(venv_bin))
        elif (sibling_bin / "lemmata").is_file():
            path_prefixes.append(str(sibling_bin))
        env["LEMMATA_PROJECT_ROOT"] = str(workspace)

    if path_prefixes:
        env["PATH"] = os.pathsep.join([*path_prefixes, base_path])
    else:
        env["PATH"] = base_path

    return SandboxLayout(
        arm=arm,
        workspace_dir=workspace,
        env=env,
        plugin_dir=plugin_dir,
        agy_bin=resolved_agy_bin,
    )


def _captioned_figures_from_registry(figs_jsonl: Path) -> set[str]:
    captioned: set[str] = set()
    if not figs_jsonl.is_file():
        return captioned
    for line in figs_jsonl.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            row = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        path_raw = row.get("path") or row.get("file") or row.get("figure")
        caption_raw = row.get("caption") or row.get("label")
        if isinstance(path_raw, str) and path_raw.strip() and isinstance(caption_raw, str) and caption_raw.strip():
            captioned.add(path_raw.strip().replace("\\", "/").lstrip("./"))
    return captioned


def collect_lemmata_telemetry(workspace_dir: Path, *, include_audit: bool = False) -> dict[str, Any]:
    """Summarize Lemmata workspace artifacts emitted during a run."""
    lemmata_dir = workspace_dir / "lemmata"
    if not lemmata_dir.is_dir():
        return {"lemmata_initialized": False}

    claims_dir = lemmata_dir / "claims"
    notes_dir = lemmata_dir / "notes"
    receipts_dir = lemmata_dir / "receipts"
    claims = sorted(p.stem for p in claims_dir.glob("*.md")) if claims_dir.is_dir() else []
    notes = sorted(p.relative_to(notes_dir).as_posix() for p in notes_dir.rglob("*.md")) if notes_dir.is_dir() else []
    receipts = sorted(p.name for p in receipts_dir.glob("*.json")) if receipts_dir.is_dir() else []
    runs_jsonl = lemmata_dir / "runs.jsonl"
    run_lines = [ln for ln in runs_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()] if runs_jsonl.is_file() else []
    figs_jsonl = lemmata_dir / "figures.jsonl"
    fig_lines = [ln for ln in figs_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()] if figs_jsonl.is_file() else []
    bt_path = lemmata_dir / "BACKTRACKS.md"
    bt_bytes = bt_path.stat().st_size if bt_path.is_file() else 0
    bt_entries = 0
    if bt_path.is_file():
        with contextlib.suppress(Exception):
            bt_entries = len(load_backtracks(bt_path))

    figures_on_disk = discover_workspace_figures(workspace_dir)

    local_receipts_dir = workspace_dir / ".lemmata" / "receipts"
    local_receipts = sorted(p.name for p in local_receipts_dir.glob("*.json")) if local_receipts_dir.is_dir() else []

    watermark_sync_ok = True
    if claims:
        try:
            from lemmata_kg import KnowledgeGraphEngine
            from lemmata_kg.engine import AUTOMATED_CURATORS, is_claim_protected

            eng_wm = KnowledgeGraphEngine(workspace_dir)
            auto_mutable_nodes = [
                n
                for n in eng_wm.list_nodes()
                if n.curated_by in AUTOMATED_CURATORS
                and not n.user_locked
                and n.status != EpistemicStatus.ACCEPTED
            ]
        except Exception:
            auto_mutable_nodes = None

        if auto_mutable_nodes is None:
            watermark_sync_ok = False
        elif auto_mutable_nodes:
            curator_state_path = workspace_dir / ".lemmata" / "kg_curator_state.json"
            if not curator_state_path.is_file():
                watermark_sync_ok = False
            else:
                try:
                    st_raw = json.loads(curator_state_path.read_text(encoding="utf-8"))
                    wm_map = st_raw.get("curator_last_semantic_sha256") if isinstance(st_raw, dict) else None
                    watermark_sync_ok = isinstance(wm_map, dict) and all(
                        not is_claim_protected(node, wm_map)[0]
                        for node in auto_mutable_nodes
                    )
                except (OSError, json.JSONDecodeError, TypeError):
                    watermark_sync_ok = False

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
        "backtrack_entry_count": bt_entries,
        "watermark_sync_ok": watermark_sync_ok,
    }

    if include_audit:
        claim_figure_map: dict[str, list[str]] = {}
        claim_captioned: set[str] = set()
        try:
            from lemmata_core.text_sanitize import clean_figure_caption
            from lemmata_kg import KnowledgeGraphEngine, analyze_knowledge_graph

            eng = KnowledgeGraphEngine(workspace_dir)
            for node in eng.list_nodes():
                figs = []
                for a in node.artifacts:
                    if a.file and Path(a.file).suffix.lower() in FIGURE_SUFFIXES:
                        rel_f = a.file.replace("\\", "/").lstrip("./")
                        figs.append(rel_f)
                        if clean_figure_caption(a.label, rel_f):
                            claim_captioned.add(rel_f)
                if figs:
                    claim_figure_map[node.id] = figs

            audit = analyze_knowledge_graph(
                workspace_dir,
                excluded_family_prefixes=("files/",),
            )
            dumped = audit.model_dump(mode="json")
            issues = dumped.pop("issues", [])
            out["kg_audit"] = {
                "issue_count": len(issues),
                "issues": issues[:30],
                "summary": dumped,
            }
        except Exception as exc:
            out["kg_audit"] = {"error": str(exc)}
        try:
            from lemmata_verify.plot_lint import lint_workspace_figures

            plot_scripts: list[str] = []
            ws_resolved = workspace_dir.resolve()
            for dirpath, dirnames, filenames in os.walk(ws_resolved):
                base = Path(dirpath)
                dirnames[:] = sorted(
                    d
                    for d in dirnames
                    if d not in _IGNORED_WALK_PARTS
                    and not d.startswith(".")
                    and not is_third_party_python_dir(base / d)
                )
                for fname in sorted(filenames):
                    if not fname.endswith(".py"):
                        continue
                    fp = base / fname
                    try:
                        if fp.is_symlink() or not fp.is_file():
                            continue
                    except OSError:
                        continue
                    plot_scripts.append(fp.relative_to(ws_resolved).as_posix())
                    if len(plot_scripts) >= 40:
                        break
                if len(plot_scripts) >= 40:
                    break
            captioned = _captioned_figures_from_registry(figs_jsonl) | claim_captioned
            uncaptioned = [f for f in figures_on_disk if f not in captioned]
            lints = lint_workspace_figures(
                workspace_dir,
                source_files=plot_scripts,
                claim_figure_map=claim_figure_map,
                uncaptioned_figures=uncaptioned,
            )
            out["plot_lint"] = {
                "finding_count": len(lints),
                "findings": [f.model_dump(mode="json") for f in lints[:25]],
            }
        except Exception as exc:
            out["plot_lint"] = {"error": str(exc)}

    return out
