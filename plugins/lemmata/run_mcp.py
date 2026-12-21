"""Stdlib MCP launcher resolving workspace `.venv/bin` executables cleanly inside Acpira."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path


def _load_workspace_config(plugin_dir: Path) -> dict[str, object]:
    cfg_path = plugin_dir / "workspace_bin.json"
    if not cfg_path.is_file():
        return {}
    try:
        loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _resolve_executable(exe_name: str, plugin_dir: Path) -> tuple[str | None, list[str]]:
    cfg = _load_workspace_config(plugin_dir)
    extra_pythonpath: list[str] = []
    raw_pypath = cfg.get("pythonpath")
    if isinstance(raw_pypath, list):
        extra_pythonpath = [str(p) for p in raw_pypath if isinstance(p, str) and p]

    executables = cfg.get("executables")
    if isinstance(executables, dict):
        mapped = executables.get(exe_name)
        if isinstance(mapped, str) and Path(mapped).is_file():
            return mapped, extra_pythonpath

    venv_bin = cfg.get("venv_bin")
    if isinstance(venv_bin, str):
        candidate = Path(venv_bin) / exe_name
        if candidate.is_file():
            return str(candidate), extra_pythonpath

    env_venv_bin = os.environ.get("LEMMATA_VENV_BIN")
    if env_venv_bin:
        candidate = Path(env_venv_bin) / exe_name
        if candidate.is_file():
            return str(candidate), extra_pythonpath

    on_path = shutil.which(exe_name)
    if on_path:
        return on_path, extra_pythonpath

    for parent in plugin_dir.parents:
        candidate = parent / ".venv" / "bin" / exe_name
        if candidate.is_file():
            pkg_srcs = [
                str(p) for p in sorted((parent / "packages").glob("*/src")) if p.is_dir()
            ]
            return str(candidate), pkg_srcs

    return None, extra_pythonpath


def main() -> int:
    if len(sys.argv) < 2:
        sys.stderr.write("Usage: run_mcp.py <mcp-executable-name> [args...]\n")
        return 2

    exe_name = sys.argv[1]
    plugin_dir = Path(__file__).resolve().parent
    resolved, extra_pythonpath = _resolve_executable(exe_name, plugin_dir)
    if not resolved:
        sys.stderr.write(
            f"Could not locate MCP executable '{exe_name}'. "
            "Run `lemmata install-plugins` to refresh workspace_bin.json.\n"
        )
        return 127

    if extra_pythonpath:
        existing = os.environ.get("PYTHONPATH", "")
        parts = extra_pythonpath + ([existing] if existing else [])
        os.environ["PYTHONPATH"] = os.pathsep.join(parts)

    os.execv(resolved, [resolved, *sys.argv[2:]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
