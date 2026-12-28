"""Fast pure-stdlib Acpira plugin hook dispatcher (`before-edit`, `after-turn`, etc.).

Resolves `lemmata_core/hooks/<module>.py` directly via `spec_from_file_location`
without importing heavy `lemmata_core/__init__.py` (mirroring `workspace_bin.json`
resolution in `run_mcp.py` and `guard_hook.py`).
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

HOOK_MODULES: dict[str, str] = {
    "before-edit": "before_edit.py",
    "after-turn": "check_conventions.py",
    "before-prompt": "preflight_backtracks.py",
    "guard-binaries": "guard_binaries.py",
    "check-conventions": "check_conventions.py",
}

GUARD_HOOKS: frozenset[str] = frozenset(
    {"before-edit", "after-turn", "guard-binaries", "check-conventions"}
)


def _candidate_hook_paths(plugin_dir: Path, filename: str) -> list[Path]:
    candidates: list[Path] = [
        plugin_dir.parent.parent
        / "packages"
        / "lemmata-core"
        / "src"
        / "lemmata_core"
        / "hooks"
        / filename,
    ]

    venv_roots: list[Path] = []
    cfg_path = plugin_dir / "workspace_bin.json"
    if cfg_path.is_file():
        with contextlib.suppress(Exception):
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                for raw_p in cfg.get("pythonpath") or []:
                    if isinstance(raw_p, str) and raw_p:
                        candidates.append(Path(raw_p) / "lemmata_core" / "hooks" / filename)
                venv_bin = cfg.get("venv_bin")
                if isinstance(venv_bin, str) and venv_bin.strip():
                    venv_roots.append(Path(os.path.abspath(venv_bin.strip())).parent)
                venv_py = cfg.get("venv_python")
                if isinstance(venv_py, str) and venv_py.strip():
                    venv_roots.append(Path(os.path.abspath(venv_py.strip())).parent.parent)

    env_venv_bin = os.environ.get("LEMMATA_VENV_BIN", "").strip()
    if env_venv_bin:
        venv_roots.append(Path(os.path.abspath(env_venv_bin)).parent)

    for vroot in venv_roots:
        lib_dir = vroot / "lib"
        if lib_dir.is_dir():
            for sp in sorted(lib_dir.glob("python*/site-packages")):
                candidates.append(sp / "lemmata_core" / "hooks" / filename)
        win_sp = vroot / "Lib" / "site-packages"
        if win_sp.is_dir():
            candidates.append(win_sp / "lemmata_core" / "hooks" / filename)

    with contextlib.suppress(Exception):
        spec = importlib.util.find_spec("lemmata_core")
        if spec and spec.submodule_search_locations:
            for loc in spec.submodule_search_locations:
                candidates.append(Path(loc) / "hooks" / filename)

    seen: set[Path] = set()
    unique: list[Path] = []
    for cand in candidates:
        resolved = cand.resolve() if cand.exists() else cand
        if resolved not in seen:
            seen.add(resolved)
            unique.append(cand)
    return unique


def _load_module_from_file(path: Path, mod_name: str) -> Any:
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to construct module spec for {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    except Exception:
        sys.modules.pop(mod_name, None)
        raise
    return mod


def _load_core_hook(plugin_dir: Path, hook_name: str, filename: str) -> tuple[Any | None, str | None]:
    mod_name = f"_lemmata_plugin_hook_{hook_name.replace('-', '_')}"
    last_error: str | None = None
    for cand in _candidate_hook_paths(plugin_dir, filename):
        if not cand.is_file():
            continue
        try:
            return _load_module_from_file(cand, mod_name), None
        except Exception as exc:
            last_error = f"{cand}: {exc}"
    return None, last_error


def _run_guard_fallback(plugin_dir: Path, *, stdin_text: str | None = None) -> int:
    fallback_path = plugin_dir / "guard_hook.py"
    if not fallback_path.is_file():
        sys.stderr.write(
            "[lemmata-hook] BLOCKED (fail-closed): unable to locate lemmata_core/hooks/before_edit.py "
            f"or fallback {fallback_path}.\n"
        )
        sys.stderr.flush()
        return 2
    try:
        guard_mod = _load_module_from_file(fallback_path, "_lemmata_plugin_guard_fallback")
        if stdin_text is not None:
            import io

            orig_stdin = sys.stdin
            sys.stdin = io.StringIO(stdin_text)
            try:
                return int(guard_mod.main())
            finally:
                sys.stdin = orig_stdin
        return int(guard_mod.main())
    except Exception as exc:
        sys.stderr.write(
            f"[lemmata-hook] BLOCKED (fail-closed): fallback guard_hook.py failed: {exc}\n"
        )
        sys.stderr.flush()
        return 2


def main(argv: list[str] | None = None, *, stdin_text: str | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        valid = "|".join(HOOK_MODULES)
        sys.stderr.write(f"Usage: run_hook.py <{valid}> [args...]\n")
        sys.stderr.flush()
        return 2

    hook_name = args[0]
    forwarded_args = args[1:]
    filename = HOOK_MODULES.get(hook_name)
    if filename is None:
        valid = ", ".join(HOOK_MODULES)
        sys.stderr.write(
            f"[lemmata-hook] BLOCKED (fail-closed): unknown hook '{hook_name}'. "
            f"Expected one of: {valid}.\n"
        )
        sys.stderr.flush()
        return 2

    plugin_dir = Path(__file__).resolve().parent
    mod, load_err = _load_core_hook(plugin_dir, hook_name, filename)
    if mod is None:
        if hook_name == "before-edit":
            return _run_guard_fallback(plugin_dir, stdin_text=stdin_text)
        if hook_name in GUARD_HOOKS:
            detail = f" ({load_err})" if load_err else ""
            sys.stderr.write(
                f"[lemmata-hook] BLOCKED (fail-closed): could not load lemmata_core/hooks/{filename}"
                f" for '{hook_name}'{detail}. Run `lemmata install-plugins` to refresh workspace_bin.json.\n"
            )
            sys.stderr.flush()
            return 2
        return 0

    if stdin_text is not None:
        return int(mod.main(forwarded_args, stdin_text=stdin_text))
    return int(mod.main(forwarded_args))


if __name__ == "__main__":
    raise SystemExit(main())
