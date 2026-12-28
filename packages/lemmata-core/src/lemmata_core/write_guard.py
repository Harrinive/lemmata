"""Pure-stdlib fail-closed write guard protecting scientific binaries and read-only contracts."""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROTECTED_BINARY_SUFFIXES: tuple[str, ...] = (
    ".h5",
    ".hdf5",
    ".npz",
    ".zarr",
    ".ckpt",
    ".jld2",
)
PROTECTED_BINARY_GLOBS: tuple[str, ...] = tuple(f"*{s}" for s in PROTECTED_BINARY_SUFFIXES)
DEFAULT_READONLY_DIRS: tuple[str, ...] = ("lemmata/contracts",)

_SHELL_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||[;|\n])\s*")
_WRAPPER_CMDS = frozenset({"env", "command", "sudo", "nice", "nohup", "xargs"})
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
_SHELL_WRITE_REDIR_RE = re.compile(r"(?:>>?|\btee\s+(?:-a\s+)?)\s*['\"]?([^\s'\"|;&]+)")
_SHELL_MUTATE_CMD_RE = re.compile(
    r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup)\s+)*(?:\S*/)?(mv|cp|rm|unlink|truncate|touch|sed|perl|chmod)\b"
)
_MUTATING_TOOL_TOKENS = (
    "edit",
    "write",
    "create",
    "delete",
    "remove",
    "unlink",
    "rm",
    "discard",
    "move",
    "rename",
    "patch",
    "replace",
    "save",
)
_DESTRUCTIVE_TOOL_TOKENS = ("delete", "remove", "unlink", "rm", "discard", "move")


@dataclass(frozen=True)
class WriteGuardDecision:
    allowed: bool
    reason: str = ""
    blocked_paths: list[str] = field(default_factory=list)


def is_scientific_binary(path: Path | str) -> bool:
    p = Path(str(path).rstrip("/"))
    return any(fnmatch.fnmatch(part.lower(), pat) for part in p.parts for pat in PROTECTED_BINARY_GLOBS)


def is_readonly_contract_path(
    path: Path | str,
    workspace_root: Path,
    readonly_dirs: Sequence[str] = DEFAULT_READONLY_DIRS,
) -> bool:
    raw = str(path).strip()
    if not raw:
        return False
    root_resolved = workspace_root.resolve()
    cand = Path(raw).expanduser()
    resolved = cand.resolve() if cand.is_absolute() else (root_resolved / cand).resolve()
    try:
        rel = resolved.relative_to(root_resolved)
    except ValueError:
        return False
    if not rel.parts:
        return False
    rel_parts = tuple(p.lower() for p in rel.parts)
    for raw_dir in readonly_dirs:
        prefix = tuple(
            part.lower()
            for part in Path(raw_dir.strip("/")).parts
            if part and part != "."
        )
        if prefix and len(rel_parts) >= len(prefix) and rel_parts[: len(prefix)] == prefix:
            return True
    return False


def find_protected_binaries(root: Path, *, max_results: int = 25) -> list[str]:
    if not root.exists():
        return []
    if root.is_file():
        return [str(root)] if is_scientific_binary(root.name) else []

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
                if status in {"!!", "??"} and is_scientific_binary(rel):
                    found.append(rel)
                    if len(found) >= max_results:
                        return sorted(set(found))
    except (OSError, subprocess.SubprocessError):
        pass

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames if d not in {".git", ".venv", "node_modules", ".lemmata"}
        ]
        for d in list(dirnames):
            if is_scientific_binary(d):
                found.append(os.path.relpath(os.path.join(dirpath, d), root))
                dirnames.remove(d)
                if len(found) >= max_results:
                    return sorted(set(found))
        for fname in filenames:
            if is_scientific_binary(fname):
                found.append(os.path.relpath(os.path.join(dirpath, fname), root))
                if len(found) >= max_results:
                    return sorted(set(found))
    return sorted(set(found))


def extract_destructive_targets(command: str, cwd: Path) -> tuple[list[Path], bool]:
    targets: list[Path] = []
    explicit_count = 0
    active_cwd = cwd
    for seg in _SHELL_SPLIT_RE.split(command):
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
            targets.append(cand if cand.is_absolute() else (active_cwd / cand))
    return targets, explicit_count > 0


def extract_shell_mutating_paths(command: str, cwd: Path) -> list[Path]:
    paths: list[Path] = []
    active_cwd = cwd
    for seg in _SHELL_SPLIT_RE.split(command):
        seg = seg.strip()
        if not seg:
            continue
        for m in _SHELL_WRITE_REDIR_RE.finditer(seg):
            raw = m.group(1).strip()
            if raw:
                p = Path(raw).expanduser()
                paths.append(p if p.is_absolute() else (active_cwd / p))
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        if not tokens:
            continue
        if Path(tokens[0]).name == "cd" and len(tokens) >= 2:
            cand = Path(tokens[1]).expanduser()
            active_cwd = cand if cand.is_absolute() else (active_cwd / cand)
            continue
        if _SHELL_MUTATE_CMD_RE.search(seg):
            for tok in tokens[1:]:
                if tok.startswith("-") or tok in {">", ">>"}:
                    continue
                p = Path(tok).expanduser()
                paths.append(p if p.is_absolute() else (active_cwd / p))
    return paths


def collect_payload_paths(payload: dict[str, Any]) -> list[str]:
    raw_ti = payload.get("tool_input")
    tool_input: dict[str, Any] = raw_ti if isinstance(raw_ti, dict) else {}
    raw_args = payload.get("args")
    args_dict: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
    candidate_paths: list[str] = []
    for raw_p in (
        payload.get("path"),
        payload.get("file_path"),
        payload.get("target_path"),
        tool_input.get("file_path"),
        tool_input.get("path"),
        tool_input.get("target_path"),
        args_dict.get("file_path"),
        args_dict.get("path"),
    ):
        if isinstance(raw_p, str) and raw_p.strip():
            candidate_paths.append(raw_p.strip())
    for list_src in (payload.get("files"), tool_input.get("files")):
        if isinstance(list_src, list):
            for item in list_src:
                if isinstance(item, str) and item.strip():
                    candidate_paths.append(item.strip())
    return candidate_paths


def _extract_payload_context(
    payload: dict[str, Any],
    workspace_root: Path | None,
) -> tuple[Path, str, str, str, str, list[str]]:
    cwd = (
        workspace_root.resolve()
        if workspace_root is not None
        else Path(str(payload.get("cwd") or os.environ.get("ACPIRA_PROJECT_DIR") or os.getcwd()))
    )
    raw_ti = payload.get("tool_input")
    tool_input: dict[str, Any] = raw_ti if isinstance(raw_ti, dict) else {}
    raw_args = payload.get("args")
    args_dict: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}

    command = str(
        payload.get("command")
        or payload.get("cmd")
        or tool_input.get("command")
        or tool_input.get("cmd")
        or args_dict.get("command")
        or ""
    )
    action = str(
        payload.get("tool_name")
        or payload.get("action")
        or payload.get("op")
        or payload.get("tool")
        or ""
    ).lower()
    tool_kind = str(payload.get("tool_kind") or "").lower()
    action_combined = f"{tool_kind} {action}".strip()
    candidate_paths = collect_payload_paths(payload)
    return cwd, command, action, tool_kind, action_combined, candidate_paths


def check_readonly_contracts(
    payload: dict[str, Any],
    *,
    workspace_root: Path | None = None,
    readonly_dirs: Sequence[str] = DEFAULT_READONLY_DIRS,
) -> WriteGuardDecision:
    """Block direct tool writes or shell mutations targeting caller-owned `contracts/`."""
    cwd, command, _, _, action_combined, candidate_paths = _extract_payload_context(
        payload, workspace_root
    )

    is_mutating_tool = (
        not action_combined
        or any(tok in action_combined for tok in _MUTATING_TOOL_TOKENS)
    )
    if is_mutating_tool and candidate_paths:
        contract_hits = sorted(
            {
                p
                for p in candidate_paths
                if is_readonly_contract_path(p, cwd, readonly_dirs=readonly_dirs)
            }
        )
        if contract_hits:
            preview = ", ".join(contract_hits[:5])
            return WriteGuardDecision(
                allowed=False,
                reason=(
                    f"Blocked write to read-only verification contract ({preview}). "
                    "Verification contracts under lemmata/contracts/ are caller-owned."
                ),
                blocked_paths=contract_hits,
            )

    if command:
        shell_contract_hits = sorted(
            {
                str(p)
                for p in extract_shell_mutating_paths(command, cwd)
                if is_readonly_contract_path(p, cwd, readonly_dirs=readonly_dirs)
            }
        )
        if shell_contract_hits:
            preview = ", ".join(shell_contract_hits[:5])
            return WriteGuardDecision(
                allowed=False,
                reason=(
                    f"Blocked shell mutation targeting read-only verification contract ({preview}). "
                    "Verification contracts under lemmata/contracts/ are caller-owned."
                ),
                blocked_paths=shell_contract_hits,
            )

    return WriteGuardDecision(allowed=True)


def evaluate_write_request(
    payload: dict[str, Any],
    *,
    workspace_root: Path | None = None,
    readonly_dirs: Sequence[str] = DEFAULT_READONLY_DIRS,
) -> WriteGuardDecision:
    """Evaluate a tool/hook payload against binary-deletion and read-only contract fences."""
    contract_decision = check_readonly_contracts(
        payload, workspace_root=workspace_root, readonly_dirs=readonly_dirs
    )
    if not contract_decision.allowed:
        return contract_decision

    cwd, command, action, tool_kind, action_combined, candidate_paths = _extract_payload_context(
        payload, workspace_root
    )

    is_destructive_tool = any(tok in action_combined for tok in _DESTRUCTIVE_TOOL_TOKENS)
    if is_destructive_tool and candidate_paths:
        blocked = sorted({p for p in candidate_paths if is_scientific_binary(p)})
        if blocked:
            preview = ", ".join(blocked[:5])
            return WriteGuardDecision(
                allowed=False,
                reason=(
                    f"Blocked destructive {action or tool_kind} on simulation data file(s) ({preview}). "
                    "Move them to soft trash instead so they remain recoverable."
                ),
                blocked_paths=blocked,
            )

    raw_ti = payload.get("tool_input")
    tool_input: dict[str, Any] = raw_ti if isinstance(raw_ti, dict) else {}
    commands_to_check: list[str] = [command] if command else []
    for text_key in ("content", "new_string"):
        val = tool_input.get(text_key)
        if isinstance(val, str) and "shutil.rmtree" in val:
            commands_to_check.append(val)

    for cmd_str in commands_to_check:
        is_recursive = any(pat.search(cmd_str) for pat in _RECURSIVE_DESTRUCTIVE_PATTERNS)
        is_direct_rm = bool(_DIRECT_RM_RE.search(cmd_str))
        if is_recursive or is_direct_rm:
            targets, has_explicit = extract_destructive_targets(cmd_str, cwd)
            scan_targets = targets if has_explicit else ([cwd] if is_recursive else [])
            protected: list[str] = []
            for target in scan_targets:
                if is_scientific_binary(target):
                    protected.append(str(target))
                elif is_recursive and target.exists():
                    protected.extend(find_protected_binaries(target))
            protected = sorted(set(protected))
            if protected:
                preview = ", ".join(protected[:5])
                return WriteGuardDecision(
                    allowed=False,
                    reason=(
                        f"Blocked destructive delete over gitignored simulation data ({preview}). "
                        "Use reversible soft-trash cleanup instead."
                    ),
                    blocked_paths=protected,
                )

    return WriteGuardDecision(allowed=True)
