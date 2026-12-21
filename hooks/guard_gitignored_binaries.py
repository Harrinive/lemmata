#!/usr/bin/env python3
"""Universal Stage-0 safety hook: block destructive deletes over gitignored scientific binaries.

Compatible with:
- `hotic/acpira` `.agents/hooks.json` & Claude Code exit-code-2 JSON hook protocol
- Standard Git pre-commit / direct CLI invocation (`--command`, `--target`, `--cwd`)

Fail-closed guarantees:
- Exits 2 if the working directory does not exist (`codex#45293`).
- Exits 2 if a destructive command (`git worktree remove`, `rm -rf`, `shutil.rmtree`, `git clean -fx`)
  targets a path containing gitignored or untracked scientific binaries
  (`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`), or unmerged commits on worktree removal.
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import importlib.util
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any


def _load_core_write_guard() -> Any | None:
    """Load pure-stdlib `lemmata_core/write_guard.py` without executing `lemmata_core/__init__.py`."""
    candidates: list[Path] = [
        Path(__file__).resolve().parent.parent
        / "packages"
        / "lemmata-core"
        / "src"
        / "lemmata_core"
        / "write_guard.py",
    ]
    with contextlib.suppress(Exception):
        spec = importlib.util.find_spec("lemmata_core")
        if spec and spec.submodule_search_locations:
            for loc in spec.submodule_search_locations:
                candidates.append(Path(loc) / "write_guard.py")
    for cand in candidates:
        if cand.is_file():
            mod_spec = importlib.util.spec_from_file_location("_lemmata_write_guard", cand)
            if mod_spec and mod_spec.loader:
                mod = importlib.util.module_from_spec(mod_spec)
                sys.modules[mod_spec.name] = mod
                mod_spec.loader.exec_module(mod)
                return mod
    return None


_CORE_WRITE_GUARD = _load_core_write_guard()

BINARY_GLOBS: tuple[str, ...] = (
    "*.h5",
    "*.hdf5",
    "*.npz",
    "*.zarr",
    "*.ckpt",
    "*.jld2",
)

_SHELL_SPLIT_RE = re.compile(r"(?:&&|\|\||;|\||\n)")
_SHUTIL_RMTREE_RE = re.compile(
    r"shutil\.rmtree\s*\(\s*(?:[rfbuRFBU]*(['\"])([^'\"]+)\1|([^,)\n]+))"
)


def is_scientific_binary(path: Path | str) -> bool:
    """Return True if any path component matches a protected scientific binary glob."""
    p = Path(path)
    return any(fnmatch.fnmatch(part, pat) for part in p.parts for pat in BINARY_GLOBS)


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _canonical_binary_relpath(path: Path, base_dir: Path) -> str | None:
    resolved = path.resolve()
    base_resolved = base_dir.resolve()
    try:
        rel = resolved.relative_to(base_resolved)
    except ValueError:
        rel = resolved
    prefix: list[str] = []
    for part in rel.parts:
        prefix.append(part)
        if any(fnmatch.fnmatch(part, pat) for pat in BINARY_GLOBS):
            return Path(*prefix).as_posix()
    return None


def _collect_binaries_under(path: Path, base_dir: Path) -> list[str]:
    found: list[str] = []
    if not path.exists():
        return found

    direct = _canonical_binary_relpath(path, base_dir)
    if direct is not None:
        found.append(direct)
        return found

    if path.is_dir():
        seen: set[str] = set()
        for child in sorted(path.rglob("*")):
            if ".git" in child.parts:
                continue
            cand = _canonical_binary_relpath(child, base_dir)
            if cand is not None and cand not in seen:
                seen.add(cand)
                found.append(cand)
    return found


def _find_unmerged_commits(repo_dir: Path) -> list[str]:
    head_proc = _run_git(["rev-parse", "--verify", "HEAD"], cwd=repo_dir)
    if head_proc.returncode != 0:
        return []
    branch_proc = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_dir)
    current = branch_proc.stdout.strip() if branch_proc.returncode == 0 else "HEAD"
    refs: list[str] = []
    up = _run_git(
        ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"], cwd=repo_dir
    )
    if up.returncode == 0 and up.stdout.strip():
        refs.append(up.stdout.strip())
    for cand in ("main", "master"):
        if cand != current:
            v = _run_git(["rev-parse", "--verify", f"refs/heads/{cand}"], cwd=repo_dir)
            if v.returncode == 0:
                refs.append(cand)
                break
    for ref in refs:
        log = _run_git(["log", "--oneline", f"{ref}..HEAD"], cwd=repo_dir)
        if log.returncode == 0:
            return [ln.strip() for ln in log.stdout.splitlines() if ln.strip()]
    return []


def inspect_target_path(
    target: Path,
    *,
    check_unmerged: bool = False,
) -> tuple[list[str], list[str]]:
    """Inspect `target` for gitignored/untracked scientific binaries and optional unmerged commits."""
    if not target.exists():
        return [], []

    resolved = target.resolve()
    scan_dir = resolved if resolved.is_dir() else resolved.parent
    probe = _run_git(["rev-parse", "--is-inside-work-tree"], cwd=scan_dir)
    in_git = probe.returncode == 0 and probe.stdout.strip() == "true"

    binaries: set[str] = set()
    unmerged: list[str] = []

    if in_git:
        top = _run_git(["rev-parse", "--show-toplevel"], cwd=scan_dir)
        repo_root = (
            Path(top.stdout.strip()).resolve()
            if top.returncode == 0 and top.stdout.strip()
            else scan_dir
        )
        args = ["status", "--porcelain", "--ignored=matching", "--untracked-files=all"]
        if resolved != repo_root:
            with contextlib.suppress(ValueError):
                args.extend(["--", resolved.relative_to(repo_root).as_posix()])
        status = _run_git(args, cwd=repo_root)
        if status.returncode != 0:
            return [f"<git-status-error:{status.stderr.strip()}>"], []

        for line in status.stdout.splitlines():
            if len(line) < 4:
                continue
            code = line[:2]
            if code not in {"!!", "??"}:
                continue
            raw_rel = line[3:].strip().strip('"')
            if " -> " in raw_rel:
                raw_rel = raw_rel.split(" -> ", 1)[1].strip()
            full_entry = (repo_root / raw_rel).resolve()
            for b in _collect_binaries_under(full_entry, repo_root):
                binaries.add(b)

        # Fallback for target nested inside a gitignored parent directory.
        if resolved != repo_root and not binaries:
            try:
                rel_t = resolved.relative_to(repo_root).as_posix()
                chk = _run_git(["check-ignore", "--", rel_t], cwd=repo_root)
                if chk.returncode == 0:
                    for b in _collect_binaries_under(resolved, repo_root):
                        binaries.add(b)
            except ValueError:
                pass

        if check_unmerged:
            unmerged = _find_unmerged_commits(repo_root)
    else:
        for b in _collect_binaries_under(resolved, scan_dir):
            binaries.add(b)

    return sorted(binaries), unmerged


def extract_destructive_targets(command: str, cwd: Path) -> list[tuple[Path, str, bool]]:
    """Extract `(target_path, action_kind, check_unmerged)` tuples from a shell/Python command."""
    targets: list[tuple[Path, str, bool]] = []
    active_cwd = cwd

    # First detect any `shutil.rmtree(...)` invocation (shell `python -c` or code string).
    for match in _SHUTIL_RMTREE_RE.finditer(command):
        lit_path = match.group(2)
        if lit_path:
            p = Path(lit_path).expanduser()
            resolved = p if p.is_absolute() else (active_cwd / p)
            targets.append((resolved, "shutil.rmtree", False))
        else:
            # Dynamic expression: fail-closed by scanning active_cwd.
            targets.append((active_cwd, "shutil.rmtree(dynamic)", False))

    for segment in _SHELL_SPLIT_RE.split(command):
        seg = segment.strip()
        if not seg:
            continue
        try:
            tokens = shlex.split(seg)
        except ValueError:
            # Unparseable quoting around a destructive token -> scan active_cwd fail-closed.
            if any(kw in seg for kw in ("rm ", "worktree remove", "rmtree", "git clean")):
                targets.append((active_cwd, "unparseable-destructive-command", True))
            continue
        if not tokens:
            continue

        # Track `cd <dir>` across chained segments (`cd worktree && rm -rf runs`).
        if tokens[0] == "cd" and len(tokens) >= 2:
            dest = Path(tokens[1]).expanduser()
            active_cwd = dest if dest.is_absolute() else (active_cwd / dest)
            continue

        # Strip common command prefixes (`env`, `sudo`, `command`, `VAR=val`).
        idx = 0
        while idx < len(tokens) and (
            tokens[idx] in {"sudo", "command", "env"} or ("=" in tokens[idx] and not tokens[idx].startswith("-"))
        ):
            idx += 1
        cmd_tokens = tokens[idx:]
        if not cmd_tokens:
            continue

        head = Path(cmd_tokens[0]).name

        # 1. `git worktree remove [flags] <path>`
        if head == "git":
            git_args = cmd_tokens[1:]
            # Handle `git -C <dir> worktree remove ...`
            git_cwd = active_cwd
            j = 0
            while j < len(git_args):
                if git_args[j] == "-C" and j + 1 < len(git_args):
                    d = Path(git_args[j + 1]).expanduser()
                    git_cwd = d if d.is_absolute() else (git_cwd / d)
                    j += 2
                elif git_args[j].startswith("-"):
                    j += 1
                else:
                    break
            sub = git_args[j:]
            if len(sub) >= 2 and sub[0] == "worktree" and sub[1] == "remove":
                wt_paths = [tok for tok in sub[2:] if not tok.startswith("-")]
                for wt in wt_paths or ["."]:
                    p = Path(wt).expanduser()
                    targets.append((p if p.is_absolute() else (git_cwd / p), "git worktree remove", True))
            elif len(sub) >= 1 and sub[0] == "clean":
                flags = "".join(tok for tok in sub[1:] if tok.startswith("-"))
                if any(f in flags for f in ("x", "X", "d", "f")):
                    targets.append((git_cwd, "git clean", False))

        # 2. `rm -rf ...` / `rm -r ...` / `rm --recursive ...`
        elif head == "rm":
            rm_flags: list[str] = []
            rm_paths: list[str] = []
            end_of_opts = False
            for tok in cmd_tokens[1:]:
                if not end_of_opts and tok == "--":
                    end_of_opts = True
                    continue
                if not end_of_opts and tok.startswith("-"):
                    rm_flags.append(tok)
                else:
                    rm_paths.append(tok)
            is_recursive = any(
                f in {"--recursive"} or (f.startswith("-") and not f.startswith("--") and ("r" in f or "R" in f))
                for f in rm_flags
            )
            for raw_p in rm_paths:
                p = Path(raw_p).expanduser()
                resolved = p if p.is_absolute() else (active_cwd / p)
                if is_recursive or is_scientific_binary(resolved):
                    targets.append((resolved, "rm", False))

    return targets


def _read_stdin_payload() -> dict[str, Any] | None:
    if sys.stdin.isatty():
        return None
    raw = sys.stdin.read().strip()
    if not raw:
        return None
    parsed = json.loads(raw)
    return parsed if isinstance(parsed, dict) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Block destructive commands that would wipe gitignored scientific binaries."
    )
    parser.add_argument("--command", help="Command string to inspect.")
    parser.add_argument("--target", action="append", default=[], help="Explicit target path to inspect.")
    parser.add_argument("--cwd", help="Working directory (fail-closed if missing).")
    args = parser.parse_args(argv)

    payload: dict[str, Any] | None = None
    if args.command is None and not args.target:
        try:
            payload = _read_stdin_payload()
        except ValueError as exc:
            print(
                f"[lemmata-guard] BLOCKED (fail-closed): malformed JSON hook payload: {exc}",
                file=sys.stderr,
            )
            return 2

    cwd_raw = args.cwd or (payload.get("cwd") if isinstance(payload, dict) else None)
    cwd = Path(cwd_raw).expanduser() if cwd_raw else Path.cwd()
    if not cwd.exists():
        print(
            f"[lemmata-guard] BLOCKED (fail-closed): working directory does not exist: {cwd}",
            file=sys.stderr,
        )
        return 2

    if isinstance(payload, dict):
        if _CORE_WRITE_GUARD is not None:
            decision = _CORE_WRITE_GUARD.check_readonly_contracts(payload, workspace_root=cwd)
            if not decision.allowed:
                print(f"[lemmata-guard] {decision.reason}", file=sys.stderr)
                return 2
        else:
            tool_in = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
            raw_paths = [
                p
                for p in (
                    payload.get("file_path"),
                    payload.get("path"),
                    tool_in.get("file_path"),
                    tool_in.get("path"),
                )
                if isinstance(p, str) and p.strip()
            ]
            contracts_root = (cwd / "contracts").resolve()
            for raw_p in raw_paths:
                cand = Path(raw_p).expanduser()
                resolved = cand.resolve() if cand.is_absolute() else (cwd / cand).resolve()
                if resolved == contracts_root or resolved.is_relative_to(contracts_root):
                    print(
                        f"[lemmata-guard] Blocked write to read-only verification contract ({raw_p}).",
                        file=sys.stderr,
                    )
                    return 2

    commands_to_check: list[str] = []
    if args.command:
        commands_to_check.append(args.command)
    if isinstance(payload, dict):
        if isinstance(payload.get("command"), str):
            commands_to_check.append(payload["command"])
        tool_input = payload.get("tool_input")
        if isinstance(tool_input, dict):
            if isinstance(tool_input.get("command"), str):
                commands_to_check.append(tool_input["command"])
            for text_key in ("content", "new_string"):
                val = tool_input.get(text_key)
                if isinstance(val, str) and "shutil.rmtree" in val:
                    commands_to_check.append(val)

    targets: list[tuple[Path, str, bool]] = []
    for raw_t in args.target:
        p = Path(raw_t).expanduser()
        targets.append((p if p.is_absolute() else (cwd / p), "explicit-target", True))

    for cmd in commands_to_check:
        targets.extend(extract_destructive_targets(cmd, cwd))

    violations: list[str] = []
    for target_path, action, check_unmerged in targets:
        binaries, unmerged = inspect_target_path(target_path, check_unmerged=check_unmerged)
        if binaries:
            violations.append(
                f"Blocked `{action}` on `{target_path}`: contains gitignored/untracked "
                f"scientific binaries ({', '.join(binaries)}). "
                f"Use `lemmata-gc plan` / archive data first."
            )
        if unmerged:
            violations.append(
                f"Blocked `{action}` on `{target_path}`: worktree has {len(unmerged)} "
                f"unmerged commit(s) ({', '.join(unmerged[:3])}). Merge or branch-save first."
            )

    if violations:
        for v in violations:
            print(f"[lemmata-guard] {v}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
