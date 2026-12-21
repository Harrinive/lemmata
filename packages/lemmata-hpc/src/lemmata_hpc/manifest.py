"""Declarative `ArtifactManifest` selective pull-back planner and safe `rsync` command builder.

Mitigates `ksterx/srunx` Bug 1 (unsafe `rsync --delete`) and synced-mount manifest contamination:
- Pulls ONLY files matching `pull_globs` under `max_file_mb` while explicitly excluding
  `keep_remote_globs` (leaving multi-GB checkpoints on cluster scratch).
- Targets a dedicated output directory strictly OUTSIDE synced code mounts.
- NEVER emits `--delete`, `--delete-*`, or `--remove-source-files`.
- Records streaming SHA-256 checksums for every pulled artifact.
"""

from __future__ import annotations

import fnmatch
import hashlib
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from lemmata_core.runs import ArtifactManifest
from pydantic import BaseModel, Field

from lemmata_hpc.safety import format_remote_rsync_path

_FORBIDDEN_RSYNC_FLAGS: tuple[str, ...] = (
    "--del",
    "--delete",
    "--delete-before",
    "--delete-during",
    "--delete-delay",
    "--delete-after",
    "--delete-excluded",
    "--remove-source-files",
)


def assert_safe_rsync_argv(argv: Sequence[str]) -> None:
    """Reject any destructive deletion flag (`--delete*`, `--del`, `--remove-source-files`)."""
    for tok in argv:
        flag = tok.split("=", 1)[0]
        if (
            flag in _FORBIDDEN_RSYNC_FLAGS
            or flag.startswith("--delete")
            or flag == "--remove-source-files"
        ):
            raise ValueError(f"Forbidden destructive rsync flag detected: {tok!r}")


class UnsafePullTargetError(ValueError):
    """Raised when `local_target_dir` threatens a synced code mount or unsafe filesystem root."""


class PlannedArtifact(BaseModel):
    """One remote file selected for selective pull-back."""

    path: str
    size_bytes: int
    matched_glob: str


class SkippedArtifact(BaseModel):
    """One remote file intentionally left on cluster scratch with an explicit reason."""

    path: str
    size_bytes: int
    reason: str


class PullPlan(BaseModel):
    """Deterministic selective pull-back plan paired with a safe, non-destructive rsync command."""

    job_id: str | None = None
    run_id: str | None = None
    remote_dir: str
    local_target_dir: str
    max_file_mb: float
    included_files: list[PlannedArtifact] = Field(default_factory=list)
    skipped_files: list[SkippedArtifact] = Field(default_factory=list)
    rsync_command: list[str] = Field(default_factory=list)
    recorded_checksums: dict[str, str] = Field(default_factory=dict)


def _sha256_file(path: Path, *, chunk_bytes: int = 1024 * 1024) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_bytes):
            hasher.update(chunk)
    return hasher.hexdigest()


def ensure_outside_synced_mounts(
    local_target_dir: Path | str,
    synced_mounts: Sequence[Path | str] | None = None,
) -> Path:
    """Verify `local_target_dir` is a dedicated output folder outside all synced code mounts."""
    raw = str(local_target_dir).strip()
    if not raw or raw in ("~", "~/", "/"):
        raise UnsafePullTargetError(
            f"Refusing to pull artifacts into root or bare home directory: {local_target_dir!r}"
        )
    if "\x00" in raw or "\n" in raw or "\r" in raw:
        raise UnsafePullTargetError(f"Unsafe control character in local_target_dir: {local_target_dir!r}")

    target_resolved = Path(raw).expanduser().resolve()
    if target_resolved == Path("/"):
        raise UnsafePullTargetError("Refusing to pull artifacts into filesystem root '/'")

    # Refuse pulling directly into a directory managed by srunx code sync manifests.
    for marker in (".srunx-manifest.json", ".srunx-owner.json"):
        if (target_resolved / marker).exists():
            raise UnsafePullTargetError(
                f"Target directory {target_resolved} contains {marker} (synced code mount); "
                "use a dedicated output directory outside synced mounts to avoid manifest contamination."
            )

    for mount in synced_mounts or ():
        mount_resolved = Path(mount).expanduser().resolve()
        if target_resolved == mount_resolved or target_resolved.is_relative_to(mount_resolved):
            raise UnsafePullTargetError(
                f"Target directory {target_resolved} lies inside synced code mount {mount_resolved}; "
                "choose a dedicated output directory outside synced code mounts."
            )

    return target_resolved


def _matches_any_glob(rel_path: str, globs: Sequence[str]) -> str | None:
    """Match a relative POSIX path or its basename against glob patterns."""
    posix = PurePosixPath(rel_path.replace("\\", "/").lstrip("/"))
    basename = posix.name
    full_str = posix.as_posix()
    for pattern in globs:
        if fnmatch.fnmatch(basename, pattern) or fnmatch.fnmatch(full_str, pattern):
            return pattern
    return None


def build_rsync_pull_command(
    manifest: ArtifactManifest,
    *,
    ssh_alias: str | None = None,
    synced_mounts: Sequence[Path | str] | None = None,
    dry_run: bool = False,
) -> list[str]:
    """Construct a strict allowlist-only, non-destructive `rsync` pull command (NEVER `--delete`)."""
    remote_clean = format_remote_rsync_path(manifest.remote_dir, field_name="remote_dir")
    if manifest.max_file_mb <= 0:
        raise ValueError("manifest.max_file_mb must be positive")

    target_resolved = ensure_outside_synced_mounts(
        manifest.local_target_dir, synced_mounts=synced_mounts
    )

    if ssh_alias is not None:
        alias = ssh_alias.strip()
        if not alias or alias.startswith("-") or any(ch.isspace() for ch in alias):
            raise ValueError(f"Invalid ssh_alias for rsync: {ssh_alias!r}")
        source_spec = f"{alias}:{remote_clean.rstrip('/')}/"
    else:
        source_spec = f"{remote_clean.rstrip('/')}/"

    max_kb = max(1, round(manifest.max_file_mb * 1024))
    cmd: list[str] = ["rsync", "-avz", "--prune-empty-dirs"]
    if dry_run:
        cmd.append("--dry-run")
    cmd.append(f"--max-size={max_kb}K")

    # Exclude multi-GB checkpoints FIRST so they can never slip through a broad pull glob.
    for keep_pat in manifest.keep_remote_globs:
        if "\x00" in keep_pat or "\n" in keep_pat or "\r" in keep_pat:
            raise ValueError(f"Invalid keep_remote_glob pattern: {keep_pat!r}")
        cmd.append(f"--exclude={keep_pat}")

    # Allow directory traversal, then include ONLY declared pull_globs, then exclude everything else.
    cmd.append("--include=*/")
    for pull_pat in manifest.pull_globs:
        if "\x00" in pull_pat or "\n" in pull_pat or "\r" in pull_pat:
            raise ValueError(f"Invalid pull_glob pattern: {pull_pat!r}")
        cmd.append(f"--include={pull_pat}")
    cmd.append("--exclude=*")

    cmd.extend([source_spec, f"{target_resolved.as_posix().rstrip('/')}/"])

    # Defense-in-depth invariant check: NEVER emit destructive deletion flags.
    assert_safe_rsync_argv(cmd)

    return cmd


def plan_selective_pull(
    manifest: ArtifactManifest,
    *,
    remote_files: Sequence[Mapping[str, Any]] | None = None,
    ssh_alias: str | None = None,
    synced_mounts: Sequence[Path | str] | None = None,
    dry_run: bool = False,
) -> PullPlan:
    """Plan selective artifact pull-back against `manifest`, filtering globs and `max_file_mb`."""
    rsync_cmd = build_rsync_pull_command(
        manifest,
        ssh_alias=ssh_alias,
        synced_mounts=synced_mounts,
        dry_run=dry_run,
    )

    max_bytes = int(manifest.max_file_mb * 1024 * 1024)
    included: list[PlannedArtifact] = []
    skipped: list[SkippedArtifact] = []

    for item in remote_files or ():
        rel_path = str(item.get("path", "")).strip()
        size_bytes = int(item.get("size_bytes", 0))
        if not rel_path:
            continue

        keep_hit = _matches_any_glob(rel_path, manifest.keep_remote_globs)
        if keep_hit is not None:
            skipped.append(
                SkippedArtifact(
                    path=rel_path,
                    size_bytes=size_bytes,
                    reason=f"matches_keep_remote_glob:{keep_hit}",
                )
            )
            continue

        pull_hit = _matches_any_glob(rel_path, manifest.pull_globs)
        if pull_hit is None:
            skipped.append(
                SkippedArtifact(
                    path=rel_path,
                    size_bytes=size_bytes,
                    reason="no_matching_pull_glob",
                )
            )
            continue

        if size_bytes > max_bytes:
            skipped.append(
                SkippedArtifact(
                    path=rel_path,
                    size_bytes=size_bytes,
                    reason=f"exceeds_max_file_mb:{manifest.max_file_mb}",
                )
            )
            continue

        included.append(
            PlannedArtifact(path=rel_path, size_bytes=size_bytes, matched_glob=pull_hit)
        )

    return PullPlan(
        job_id=manifest.job_id,
        run_id=manifest.run_id,
        remote_dir=manifest.remote_dir,
        local_target_dir=manifest.local_target_dir,
        max_file_mb=manifest.max_file_mb,
        included_files=included,
        skipped_files=skipped,
        rsync_command=rsync_cmd,
        recorded_checksums=dict(manifest.recorded_checksums),
    )


def record_pulled_checksums(
    manifest: ArtifactManifest,
    local_dir: Path | str | None = None,
) -> ArtifactManifest:
    """Compute and record SHA-256 checksums for every file present in the pulled target directory."""
    root = Path(local_dir) if local_dir is not None else Path(manifest.local_target_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Pulled artifact directory does not exist: {root}")

    checksums = dict(manifest.recorded_checksums)
    for file_path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = file_path.relative_to(root).as_posix()
        checksums[rel] = _sha256_file(file_path)

    return manifest.model_copy(update={"recorded_checksums": checksums})


def load_artifact_manifest(path: Path | str) -> ArtifactManifest:
    """Load an `ArtifactManifest` from YAML."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return ArtifactManifest.model_validate(data)


def save_artifact_manifest(manifest: ArtifactManifest, path: Path | str) -> None:
    """Persist an `ArtifactManifest` deterministically as YAML."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        yaml.safe_dump(manifest.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
