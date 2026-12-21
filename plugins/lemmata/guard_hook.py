"""Silent `beforeEdit` hook protecting gitignored scientific binaries (.h5/.hdf5/.npz/.zarr/.ckpt/.jld2).

Handles both Acpira's real `beforeEdit` payloads (`tool_name`: Delete|Move|Edit, `tool_input.file_path`,
`files[]`) and shell commands (`rm`, `rm -f`, `rm -rf`, `unlink`, `git worktree remove`, `git clean -fdx`).
Stays silent (exit 0) unless an operation would permanently erase protected scientific binaries.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

PROTECTED_SUFFIXES = (".h5", ".hdf5", ".npz", ".zarr", ".ckpt", ".jld2")

_RECURSIVE_DESTRUCTIVE_PATTERNS = (
    re.compile(r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup|xargs)\s+)*(?:\S*/)?rm\s+[^\n]*(?:-[^\s]*[rR]|--recursive)"),
    re.compile(r"\bgit\s+worktree\s+remove\b"),
    re.compile(r"\bgit\s+clean\s+[^\n]*-[^\s]*[fdxX]"),
    re.compile(r"\bfind\b[^\n]*\s-delete\b"),
    re.compile(r"\bshutil\.rmtree\b"),
)
_DIRECT_RM_RE = re.compile(
    r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup|xargs)\s+)*(?:\S*/)?(?:rm|unlink)\b"
)
_WRAPPER_CMDS = frozenset({"env", "command", "sudo", "nice", "nohup", "xargs"})


def is_protected_binary(path_str: str) -> bool:
    normalized = path_str.rstrip("/").lower()
    return any(normalized.endswith(ext) for ext in PROTECTED_SUFFIXES)


def find_protected_binaries(root: Path, *, max_results: int = 25) -> list[str]:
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
                if len(line) < 4:
                    continue
                status = line[:2]
                rel = line[3:].strip().strip('"')
                if status in {"!!", "??"} and is_protected_binary(rel):
                    found.append(rel)
                    if len(found) >= max_results:
                        return sorted(set(found))
    except (OSError, subprocess.SubprocessError):
        pass

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames if d not in {".git", ".venv", "node_modules", ".research"}
        ]
        for d in list(dirnames):
            if is_protected_binary(d):
                rel = os.path.relpath(os.path.join(dirpath, d), root)
                found.append(rel)
                dirnames.remove(d)
                if len(found) >= max_results:
                    return sorted(set(found))
        for fname in filenames:
            if is_protected_binary(fname):
                rel = os.path.relpath(os.path.join(dirpath, fname), root)
                found.append(rel)
                if len(found) >= max_results:
                    return sorted(set(found))

    return sorted(set(found))


def _extract_command_targets(command: str, cwd: Path) -> tuple[list[Path], bool]:
    """Return `(resolved_targets, has_explicit_targets)` across shell segments, tracking `cd`."""
    targets: list[Path] = []
    explicit_count = 0
    active_cwd = cwd
    segments = re.split(r"\s*(?:&&|\|\||[;|\n])\s*", command)
    for seg in segments:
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
            if Path(tokens[0]).name in _WRAPPER_CMDS:
                tokens = tokens[1:]
                while tokens and tokens[0].startswith("-"):
                    tokens = tokens[1:]
            else:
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
            if not cand.is_absolute():
                cand = active_cwd / cand
            targets.append(cand)
    return targets, explicit_count > 0


def evaluate_request(payload: dict[str, Any]) -> tuple[bool, str, list[str]]:
    cwd = Path(str(payload.get("cwd") or os.environ.get("ACPIRA_PROJECT_DIR") or os.getcwd()))
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    args_dict = payload.get("args") if isinstance(payload.get("args"), dict) else {}

    command = str(
        payload.get("command") or tool_input.get("command") or args_dict.get("command") or ""
    )
    action = str(
        payload.get("tool_name")
        or payload.get("action")
        or payload.get("op")
        or payload.get("tool")
        or ""
    ).lower()

    # Collect explicit file targets from Acpira's real `beforeEdit` fields (`file_path`, `path`, `files[]`)
    candidate_paths: list[str] = []
    for raw_p in (
        payload.get("path"),
        payload.get("file_path"),
        tool_input.get("file_path"),
        tool_input.get("path"),
    ):
        if isinstance(raw_p, str) and raw_p.strip():
            candidate_paths.append(raw_p.strip())
    raw_files = payload.get("files")
    if isinstance(raw_files, list):
        for item in raw_files:
            if isinstance(item, str) and item.strip():
                candidate_paths.append(item.strip())

    # 1. Block Delete / Move / Remove / Unlink tool actions targeting protected scientific binaries
    is_destructive_tool = any(
        k in action for k in ("delete", "remove", "unlink", "rm", "discard", "move")
    )
    if is_destructive_tool and candidate_paths:
        blocked = sorted({p for p in candidate_paths if is_protected_binary(p)})
        if blocked:
            preview = ", ".join(blocked[:5])
            return (
                False,
                f"Blocked destructive {action} on simulation data file(s) ({preview}). Move them to soft trash instead so they remain recoverable.",
                blocked,
            )

    # 2. Check shell commands (both recursive deletes and direct `rm`/`rm -f`/`unlink` on binaries)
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
                preview = ", ".join(protected[:5])
                return (
                    False,
                    f"Blocked destructive delete over gitignored simulation data ({preview}). Use reversible soft-trash cleanup instead.",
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

    allowed, reason, _ = evaluate_request(payload)
    if not allowed:
        sys.stderr.write(reason + "\n")
        sys.stderr.flush()
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
