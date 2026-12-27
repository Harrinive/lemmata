"""Pre-deletion gitignored-binary and unmerged-commit guard (`nikhils4/forkspace` pattern).

Prevents the `claude-code#117682` / `OpenResearch#1060` failure modes where `git worktree remove`
or recursive directory deletion silently wipes multi-hour gitignored scientific binaries
(`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`) or unmerged commits.
"""

from __future__ import annotations

import fnmatch
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, Field

DEFAULT_SCIENTIFIC_BINARY_GLOBS: tuple[str, ...] = (
    "*.h5",
    "*.hdf5",
    "*.npz",
    "*.zarr",
    "*.ckpt",
    "*.jld2",
)


class WorktreeGuardReport(BaseModel):
    """Pre-deletion safety report for a Git repository, worktree, or directory."""

    target_path: str
    is_git_repo: bool
    safe_to_delete: bool
    gitignored_binaries: list[str] = Field(default_factory=list)
    untracked_binaries: list[str] = Field(default_factory=list)
    dirty_tracked_files: list[str] = Field(default_factory=list)
    unmerged_commits: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


def is_scientific_binary(
    path: Path | str,
    globs: Sequence[str] = DEFAULT_SCIENTIFIC_BINARY_GLOBS,
) -> bool:
    """Return True if `path` (or any parent component, e.g. `sim.zarr/`) matches a binary glob."""
    p = Path(path)
    for part in p.parts:
        for pat in globs:
            if fnmatch.fnmatch(part, pat):
                return True
    return False


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def require_untracked(path: Path) -> None:
    """Refuse an indexed file or a directory with any indexed descendants."""
    if not any((parent / ".git").exists() for parent in path.parents):
        return
    result = _run_git(["ls-files", "--cached", "-z", "--", f":(literal,icase){path.name}"], path.parent)
    if result.returncode:
        raise ValueError(f"Cannot verify Git tracking for {path}: {result.stderr.strip()}")
    for tracked in result.stdout.split("\0"):
        if not tracked:
            continue
        name = tracked.partition("/")[0]
        if name != path.name:
            try:
                indexed = path.with_name(name).lstat()
            except FileNotFoundError:
                continue
            if not os.path.samestat(indexed, path.lstat()):
                continue
        raise ValueError("Path is tracked by Git or contains tracked files.")


def _unquote_git_path(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1]
    return s


def _canonical_binary_relpath(
    path: Path,
    base_dir: Path,
    globs: Sequence[str],
) -> str | None:
    """Return the shortest matching binary path relative to `base_dir` (e.g. `runs/a.zarr`)."""
    resolved = path.resolve()
    base_resolved = base_dir.resolve()
    try:
        rel = resolved.relative_to(base_resolved)
    except ValueError:
        rel = resolved

    prefix: list[str] = []
    for part in rel.parts:
        prefix.append(part)
        if any(fnmatch.fnmatch(part, pat) for pat in globs):
            return Path(*prefix).as_posix()
    return None


def _collect_binaries_under(
    path: Path,
    base_dir: Path,
    globs: Sequence[str],
) -> list[str]:
    """Find scientific binaries at or nested inside `path` (handles `.zarr` dirs and ignored dirs)."""
    found: list[str] = []
    if not path.exists():
        return found

    direct = _canonical_binary_relpath(path, base_dir, globs)
    if direct is not None:
        found.append(direct)
        return found

    if path.is_dir():
        seen: set[str] = set()
        for child in sorted(path.rglob("*")):
            if ".git" in child.parts:
                continue
            cand = _canonical_binary_relpath(child, base_dir, globs)
            if cand is not None and cand not in seen:
                seen.add(cand)
                found.append(cand)
    return found


def _find_unmerged_commits(repo_dir: Path, base_ref: str | None = None) -> list[str]:
    """Detect commits at HEAD that are not merged into `base_ref`, upstream, or main/master."""
    head_proc = _run_git(["rev-parse", "--verify", "HEAD"], cwd=repo_dir)
    if head_proc.returncode != 0:
        return []

    branch_proc = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_dir)
    current_branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else "HEAD"

    refs_to_try: list[str] = []
    if base_ref:
        refs_to_try.append(base_ref)
    else:
        upstream = _run_git(
            ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
            cwd=repo_dir,
        )
        if upstream.returncode == 0 and upstream.stdout.strip():
            refs_to_try.append(upstream.stdout.strip())
        for candidate in ("main", "master"):
            if candidate != current_branch:
                verify = _run_git(["rev-parse", "--verify", f"refs/heads/{candidate}"], cwd=repo_dir)
                if verify.returncode == 0:
                    refs_to_try.append(candidate)
                    break

    for ref in refs_to_try:
        log_proc = _run_git(["log", "--oneline", f"{ref}..HEAD"], cwd=repo_dir)
        if log_proc.returncode == 0:
            lines = [ln.strip() for ln in log_proc.stdout.splitlines() if ln.strip()]
            return lines
    return []


def check_worktree_safety(
    target_path: Path,
    *,
    binary_globs: Sequence[str] = DEFAULT_SCIENTIFIC_BINARY_GLOBS,
    base_ref: str | None = None,
) -> WorktreeGuardReport:
    """Inspect a worktree/repo/directory for gitignored binaries, dirty state, and unmerged commits."""
    target = target_path.expanduser().resolve()
    if not target.exists():
        return WorktreeGuardReport(
            target_path=str(target),
            is_git_repo=False,
            safe_to_delete=False,
            reasons=[f"Target path does not exist: {target}"],
        )

    scan_dir = target if target.is_dir() else target.parent
    probe = _run_git(["rev-parse", "--is-inside-work-tree"], cwd=scan_dir)
    is_git_repo = probe.returncode == 0 and probe.stdout.strip() == "true"

    gitignored_bins: set[str] = set()
    untracked_bins: set[str] = set()
    dirty_tracked: set[str] = set()
    unmerged: list[str] = []

    if is_git_repo:
        top_proc = _run_git(["rev-parse", "--show-toplevel"], cwd=scan_dir)
        repo_root = (
            Path(top_proc.stdout.strip()).resolve()
            if top_proc.returncode == 0 and top_proc.stdout.strip()
            else scan_dir
        )

        # Scope status query to `target` when `target` is inside `repo_root`.
        status_args = ["--literal-pathspecs", "status", "--porcelain", "--ignored=matching", "--untracked-files=all"]
        if target != repo_root:
            try:
                rel_target = target.relative_to(repo_root).as_posix()
                status_args.extend(["--", rel_target])
            except ValueError:
                pass

        status_proc = _run_git(status_args, cwd=repo_root)
        if status_proc.returncode != 0:
            return WorktreeGuardReport(
                target_path=str(target),
                is_git_repo=True,
                safe_to_delete=False,
                reasons=[f"git status failed (fail-closed): {status_proc.stderr.strip()}"],
            )

        for line in status_proc.stdout.splitlines():
            if len(line) < 4:
                continue
            code = line[:2]
            raw_rel = _unquote_git_path(line[3:])
            if " -> " in raw_rel:
                raw_rel = raw_rel.split(" -> ", 1)[1].strip()
            full_entry = (repo_root / raw_rel).resolve()

            if code == "!!":
                for b in _collect_binaries_under(full_entry, repo_root, binary_globs):
                    gitignored_bins.add(b)
            elif code == "??":
                for b in _collect_binaries_under(full_entry, repo_root, binary_globs):
                    untracked_bins.add(b)
            else:
                dirty_tracked.add(raw_rel)

        # Fallback: when `target` is nested inside an ignored parent directory,
        # `git status -- <subpath>` can omit the parent `!!` entry; verify via `check-ignore`.
        if target != repo_root and not gitignored_bins:
            try:
                rel_t = target.relative_to(repo_root).as_posix()
                chk = _run_git(["check-ignore", "--", rel_t], cwd=repo_root)
                if chk.returncode == 0:
                    for b in _collect_binaries_under(target, repo_root, binary_globs):
                        gitignored_bins.add(b)
            except ValueError:
                pass

        # Only check unmerged commits when evaluating a repo/worktree root itself.
        if target == repo_root:
            unmerged = _find_unmerged_commits(repo_root, base_ref=base_ref)
    else:
        # Plain directory outside Git: still scan for scientific binaries (fail-closed).
        for b in _collect_binaries_under(target, scan_dir, binary_globs):
            untracked_bins.add(b)

    reasons: list[str] = []
    if gitignored_bins:
        reasons.append(
            f"Found {len(gitignored_bins)} gitignored scientific binary artifact(s): "
            f"{', '.join(sorted(gitignored_bins))}"
        )
    if untracked_bins:
        reasons.append(
            f"Found {len(untracked_bins)} untracked scientific binary artifact(s): "
            f"{', '.join(sorted(untracked_bins))}"
        )
    if dirty_tracked:
        reasons.append(
            f"Found {len(dirty_tracked)} modified tracked file(s): "
            f"{', '.join(sorted(dirty_tracked))}"
        )
    if unmerged:
        reasons.append(
            f"Found {len(unmerged)} unmerged commit(s): {', '.join(unmerged[:5])}"
        )

    return WorktreeGuardReport(
        target_path=str(target),
        is_git_repo=is_git_repo,
        safe_to_delete=len(reasons) == 0,
        gitignored_binaries=sorted(gitignored_bins),
        untracked_binaries=sorted(untracked_bins),
        dirty_tracked_files=sorted(dirty_tracked),
        unmerged_commits=unmerged,
        reasons=reasons,
    )


def scan_gitignored_binaries(
    target_path: Path,
    *,
    binary_globs: Sequence[str] = DEFAULT_SCIENTIFIC_BINARY_GLOBS,
) -> list[str]:
    """Return sorted list of gitignored/untracked scientific binaries under `target_path`."""
    report = check_worktree_safety(target_path, binary_globs=binary_globs)
    return sorted(set(report.gitignored_binaries) | set(report.untracked_binaries))
