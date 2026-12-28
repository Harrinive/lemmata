"""Silent `beforeEdit` hook protecting gitignored scientific binaries and read-only contracts.

Delegates to pure-stdlib `lemmata_core/write_guard.py` when available (without triggering
heavy Pydantic imports) and preserves a self-contained stdlib fallback for frozen Acpira plugins.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

PROTECTED_SUFFIXES = (".h5", ".hdf5", ".npz", ".zarr", ".ckpt", ".jld2")
READONLY_DIRS = ("lemmata/contracts",)

_RECURSIVE_DESTRUCTIVE_PATTERNS = (
    re.compile(
        r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup|xargs)\s+)*(?:\S*/)?rm\s+[^\n]*(?:-[^\s]*[rR]|--recursive)"
    ),
    re.compile(r"\bgit\s+worktree\s+remove\b"),
    re.compile(r"\bgit\s+clean\s+[^\n]*-[^\s]*[fdxX]"),
    re.compile(r"\bfind\b[^\n]*\s-delete\b"),
    re.compile(r"\bshutil\.rmtree\b"),
)
_DIRECT_RM_RE = re.compile(
    r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup|xargs)\s+)*(?:\S*/)?(?:rm|unlink)\b"
)
_WRAPPER_CMDS = frozenset({"env", "command", "sudo", "nice", "nohup", "xargs"})


def _load_core_module(filename: str, mod_name: str) -> Any | None:
    plugin_dir = Path(__file__).resolve().parent
    candidates: list[Path] = [
        plugin_dir.parent.parent / "packages" / "lemmata-core" / "src" / "lemmata_core" / filename,
    ]
    cfg_path = plugin_dir / "workspace_bin.json"
    if cfg_path.is_file():
        with contextlib.suppress(Exception):
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                for p in cfg.get("pythonpath") or []:
                    if isinstance(p, str) and p:
                        candidates.append(Path(p) / "lemmata_core" / filename)
    with contextlib.suppress(Exception):
        spec = importlib.util.find_spec("lemmata_core")
        if spec and spec.submodule_search_locations:
            for loc in spec.submodule_search_locations:
                candidates.append(Path(loc) / filename)
    for cand in candidates:
        if cand.is_file():
            with contextlib.suppress(Exception):
                mod_spec = importlib.util.spec_from_file_location(mod_name, cand)
                if mod_spec and mod_spec.loader:
                    mod = importlib.util.module_from_spec(mod_spec)
                    sys.modules[mod_spec.name] = mod
                    mod_spec.loader.exec_module(mod)
                    return mod
    return None


_CORE_WRITE_GUARD = _load_core_module("write_guard.py", "_lemmata_plugin_write_guard")
_CORE_TELEMETRY = _load_core_module("telemetry.py", "_lemmata_plugin_telemetry")


def is_protected_binary(path_str: str) -> bool:
    if _CORE_WRITE_GUARD is not None:
        return bool(_CORE_WRITE_GUARD.is_scientific_binary(path_str))
    normalized = path_str.rstrip("/").lower()
    return any(normalized.endswith(ext) for ext in PROTECTED_SUFFIXES)


def _is_readonly_contract(path_str: str, cwd: Path) -> bool:
    if _CORE_WRITE_GUARD is not None:
        return bool(_CORE_WRITE_GUARD.is_readonly_contract_path(path_str, cwd))
    raw = str(path_str).strip()
    if not raw:
        return False
    root_resolved = cwd.resolve()
    cand = Path(raw).expanduser()
    resolved = cand.resolve() if cand.is_absolute() else (root_resolved / cand).resolve()
    try:
        rel = resolved.relative_to(root_resolved)
    except ValueError:
        return False
    if not rel.parts:
        return False
    rel_parts = tuple(p.lower() for p in rel.parts)
    for raw_dir in READONLY_DIRS:
        prefix = tuple(
            part.lower()
            for part in Path(raw_dir.strip("/")).parts
            if part and part != "."
        )
        if prefix and len(rel_parts) >= len(prefix) and rel_parts[: len(prefix)] == prefix:
            return True
    return False


def find_protected_binaries(root: Path, *, max_results: int = 25) -> list[str]:
    if _CORE_WRITE_GUARD is not None:
        return list(_CORE_WRITE_GUARD.find_protected_binaries(root, max_results=max_results))
    if not root.exists():
        return []
    if root.is_file():
        return [str(root)] if is_protected_binary(root.name) else []
    found: list[str] = []
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain", "--ignored=matching"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if len(line) >= 4 and line[:2] in {"!!", "??"}:
                    rel = line[3:].strip().strip('"')
                    if is_protected_binary(rel):
                        found.append(rel)
                        if len(found) >= max_results:
                            return sorted(set(found))
    except (OSError, subprocess.SubprocessError):
        pass
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", ".venv", "node_modules", ".lemmata"}]
        for fname in filenames:
            if is_protected_binary(fname):
                found.append(os.path.relpath(os.path.join(dirpath, fname), root))
                if len(found) >= max_results:
                    return sorted(set(found))
    return sorted(set(found))


def _extract_command_targets(command: str, cwd: Path) -> tuple[list[Path], bool]:
    if _CORE_WRITE_GUARD is not None:
        return _CORE_WRITE_GUARD.extract_destructive_targets(command, cwd)
    targets: list[Path] = []
    explicit_count = 0
    active_cwd = cwd
    for seg in re.split(r"\s*(?:&&|\|\||[;|\n])\s*", command):
        seg = seg.strip()
        if not seg:
            continue
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        while tokens and (
            Path(tokens[0]).name in _WRAPPER_CMDS
            or ("=" in tokens[0] and not tokens[0].startswith("-"))
        ):
            tokens = tokens[1:]
        if not tokens:
            continue
        cmd_name = Path(tokens[0]).name
        if cmd_name == "cd" and len(tokens) >= 2:
            cand = Path(tokens[1])
            active_cwd = cand if cand.is_absolute() else (active_cwd / cand)
            continue
        if cmd_name not in {"rm", "unlink", "git", "find"}:
            continue
        for tok in tokens[1:]:
            if tok.startswith("-") or tok in {"worktree", "remove", "clean"}:
                continue
            explicit_count += 1
            cand = Path(tok)
            targets.append(cand if cand.is_absolute() else (active_cwd / cand))
    return targets, explicit_count > 0


def evaluate_request(payload: dict[str, Any]) -> tuple[bool, str, list[str]]:
    if _CORE_WRITE_GUARD is not None:
        decision = _CORE_WRITE_GUARD.evaluate_write_request(payload)
        return decision.allowed, decision.reason, decision.blocked_paths

    cwd = Path(str(payload.get("cwd") or os.environ.get("ACPIRA_PROJECT_DIR") or os.getcwd()))
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    args_dict = payload.get("args") if isinstance(payload.get("args"), dict) else {}
    command = str(payload.get("command") or tool_input.get("command") or args_dict.get("command") or "")
    action = str(
        payload.get("tool_name") or payload.get("action") or payload.get("op") or payload.get("tool") or ""
    ).lower()
    candidate_paths: list[str] = []
    for raw_p in (payload.get("path"), payload.get("file_path"), tool_input.get("file_path"), tool_input.get("path")):
        if isinstance(raw_p, str) and raw_p.strip():
            candidate_paths.append(raw_p.strip())
    raw_files = payload.get("files")
    if isinstance(raw_files, list):
        candidate_paths.extend(item.strip() for item in raw_files if isinstance(item, str) and item.strip())

    contract_hits = sorted({p for p in candidate_paths if _is_readonly_contract(p, cwd)})
    if contract_hits:
        return (
            False,
            f"Blocked write to read-only verification contract ({', '.join(contract_hits[:5])}). "
            "Verification contracts under lemmata/contracts/ are caller-owned.",
            contract_hits,
        )

    is_destructive_tool = any(k in action for k in ("delete", "remove", "unlink", "rm", "discard", "move"))
    if is_destructive_tool and candidate_paths:
        blocked = sorted({p for p in candidate_paths if is_protected_binary(p)})
        if blocked:
            return (
                False,
                f"Blocked destructive {action} on simulation data file(s) ({', '.join(blocked[:5])}). Move them to soft trash instead so they remain recoverable.",
                blocked,
            )

    if command:
        is_recursive = any(pat.search(command) for pat in _RECURSIVE_DESTRUCTIVE_PATTERNS)
        is_direct_rm = bool(_DIRECT_RM_RE.search(command))
        if is_recursive or is_direct_rm:
            targets, has_explicit = _extract_command_targets(command, cwd)
            scan_targets = targets if has_explicit else ([cwd] if is_recursive else [])
            protected: list[str] = []
            for target in scan_targets:
                if is_protected_binary(str(target)):
                    protected.append(str(target))
                elif is_recursive and target.exists():
                    protected.extend(find_protected_binaries(target))
            protected = sorted(set(protected))
            if protected:
                return (
                    False,
                    f"Blocked destructive delete over gitignored simulation data ({', '.join(protected[:5])}). Use reversible soft-trash cleanup instead.",
                    protected,
                )

    return True, "", []


def main() -> int:
    raw = ""
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
    payload: dict[str, Any] = {}
    if raw:
        try:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                payload = loaded
        except json.JSONDecodeError:
            payload = {"command": raw}

    t0 = time.perf_counter()
    allowed, reason, blocked_paths = evaluate_request(payload)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if _CORE_TELEMETRY is not None:
        workspace = str(payload.get("cwd") or os.environ.get("ACPIRA_PROJECT_DIR") or os.getcwd())
        tool_name = str(
            payload.get("tool_name")
            or payload.get("tool")
            or payload.get("action")
            or payload.get("op")
            or ""
        )
        phase = str(payload.get("phase") or payload.get("hook") or "beforeEdit")
        session = str(payload.get("session") or payload.get("sessionId") or "").strip() or None
        with contextlib.suppress(Exception):
            _CORE_TELEMETRY.emit_trace(
                "guard",
                "guard.before_edit",
                "ok" if allowed else "denied",
                duration_ms=elapsed_ms,
                workspace=workspace,
                session=session,
                detail={
                    "tool_name": tool_name,
                    "phase": phase,
                    "blocked_paths": blocked_paths,
                    "reason": reason,
                },
            )
    if not allowed:
        sys.stderr.write(reason + "\n")
        sys.stderr.flush()
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
