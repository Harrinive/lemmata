"""Load, validate, save, and audit-sync `upstream/registry.yaml`."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml
from lemmata_core import RepoRole, UpstreamEntry
from pydantic import BaseModel, Field, model_validator

DEFAULT_REGISTRY_PATH = Path("upstream/registry.yaml")
DEFAULT_AUDIT_INDEX_PATH = Path("docs/study/02-repo-audits/_scores_index.json")
DEFAULT_STATUS_PATH = Path("upstream/status.json")
DEFAULT_DASHBOARD_PATH = Path("upstream/UPSTREAM_DASHBOARD.md")

KNOWN_CAPABILITIES: tuple[str, ...] = (
    "shell",
    "sim_store",
    "hpc_runner",
    "hdf5_viewer",
    "notebooks",
    "manuscript",
    "verification",
    "knowledge_graph",
    "side_chat",
    "literature",
    "cleanup",
    "canvas",
)

_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class UpstreamRegistry(BaseModel):
    """Validated top-level representation of `upstream/registry.yaml`."""

    schema_version: int = 1
    audit_index: str = str(DEFAULT_AUDIT_INDEX_PATH)
    entries: list[UpstreamEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_entries(self) -> UpstreamRegistry:
        seen: set[str] = set()
        for entry in self.entries:
            if not _REPO_SLUG_RE.match(entry.repo):
                raise ValueError(
                    f"Invalid repo slug '{entry.repo}': expected GitHub 'owner/name' format."
                )
            key = entry.repo.lower()
            if key in seen:
                raise ValueError(f"Duplicate repository entry in registry: '{entry.repo}'.")
            seen.add(key)
            if entry.stale_after_days <= 0:
                raise ValueError(
                    f"Entry '{entry.repo}' has invalid stale_after_days={entry.stale_after_days}; must be > 0."
                )
            if not entry.expected_license.strip():
                raise ValueError(f"Entry '{entry.repo}' must declare a non-empty expected_license.")
            if not entry.capability.strip():
                raise ValueError(f"Entry '{entry.repo}' must declare a non-empty capability.")
            if entry.swap_playbook_target and not _REPO_SLUG_RE.match(entry.swap_playbook_target):
                raise ValueError(f"Invalid swap_playbook_target: {entry.swap_playbook_target!r}")
            for candidate in entry.replacement_candidates:
                if not _REPO_SLUG_RE.match(candidate):
                    raise ValueError(
                        f"Entry '{entry.repo}' has invalid replacement candidate '{candidate}': "
                        "expected GitHub 'owner/name' format."
                    )
        return self

    def by_repo(self) -> dict[str, UpstreamEntry]:
        """Return case-insensitive mapping from `owner/name` to `UpstreamEntry`."""
        return {entry.repo.lower(): entry for entry in self.entries}

    def capabilities(self) -> list[str]:
        """Return unique capabilities ordered canonically (known first, then alphabetical)."""
        present = {entry.capability for entry in self.entries}
        ordered = [cap for cap in KNOWN_CAPABILITIES if cap in present]
        extras = sorted(present - set(KNOWN_CAPABILITIES))
        return ordered + extras


def normalize_spdx_license(raw: str | None) -> str:
    """Extract canonical SPDX token from audit index `verified_license` commentary."""
    if not raw:
        return "NOASSERTION"
    cleaned = raw.strip()
    # Strip parenthetical notes like "Apache-2.0 (root LICENSE & pyproject.toml; ...)"
    head = cleaned.split("(", 1)[0].strip()
    # Normalize common shorthand from human prose
    aliases = {
        "BSD-3": "BSD-3-Clause",
        "BSD-2": "BSD-2-Clause",
        "APACHE 2.0": "Apache-2.0",
        "APACHE-2": "Apache-2.0",
    }
    return aliases.get(head.upper(), head or "NOASSERTION")


def find_repo_root(start: Path | None = None) -> Path:
    """Locate the lemmata repository root walking upward from `start` or CWD."""
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "upstream" / "registry.yaml").exists() or (
            candidate / "pyproject.toml"
        ).exists():
            return candidate
    return current


def _coerce_entry_strings(raw: dict[str, Any]) -> dict[str, Any]:
    """Coerce YAML-parsed numeric commit SHAs / version tags back to strings."""
    entries = raw.get("entries")
    if not isinstance(entries, list):
        return raw
    fixed_entries: list[Any] = []
    for item in entries:
        if isinstance(item, dict):
            updated = dict(item)
            for field in ("audited_commit", "pinned_version"):
                val = updated.get(field)
                if isinstance(val, int) and not isinstance(val, bool):
                    updated[field] = str(val)
            fixed_entries.append(updated)
        else:
            fixed_entries.append(item)
    return {**raw, "entries": fixed_entries}


def resolve_registry_path(path: Path = DEFAULT_REGISTRY_PATH) -> Path:
    """Resolve `upstream/registry.yaml` across CWD, enclosing repo root, and bundled wheel data."""
    if path.exists():
        return path
    if path == DEFAULT_REGISTRY_PATH:
        repo_candidate = find_repo_root() / DEFAULT_REGISTRY_PATH
        if repo_candidate.is_file():
            return repo_candidate
        bundled = Path(__file__).resolve().parent / "_bundled" / "registry.yaml"
        if bundled.is_file():
            return bundled
    return path


def resolve_status_path(path: Path = DEFAULT_STATUS_PATH) -> Path:
    """Resolve `upstream/status.json` across CWD, enclosing repo root, and bundled wheel data."""
    if path.exists():
        return path
    if path == DEFAULT_STATUS_PATH:
        repo_candidate = find_repo_root() / DEFAULT_STATUS_PATH
        if repo_candidate.is_file():
            return repo_candidate
        bundled = Path(__file__).resolve().parent / "_bundled" / "status.json"
        if bundled.is_file():
            return bundled
    return path


def load_registry(path: Path = DEFAULT_REGISTRY_PATH) -> UpstreamRegistry:
    """Load and validate an upstream registry YAML file."""
    resolved = resolve_registry_path(path)
    if not resolved.exists():
        raise FileNotFoundError(f"Upstream registry not found: {resolved}")
    raw = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    if raw is None:
        return UpstreamRegistry()
    if isinstance(raw, list):
        return UpstreamRegistry.model_validate(_coerce_entry_strings({"entries": raw}))
    if not isinstance(raw, dict):
        raise ValueError(
            f"Expected mapping or entry list in {resolved}, got {type(raw).__name__}."
        )
    registry = UpstreamRegistry.model_validate(_coerce_entry_strings(raw))
    if resolved.parent.name == "_bundled":
        registry.audit_index = str(resolved.parent / registry.audit_index)
        for entry in registry.entries:
            if entry.swap_playbook:
                entry.swap_playbook = str(resolved.parent / entry.swap_playbook)
    return registry


def save_registry(registry: UpstreamRegistry, path: Path = DEFAULT_REGISTRY_PATH) -> Path:
    """Write an `UpstreamRegistry` deterministically to YAML."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = registry.model_dump(mode="json", exclude_none=True)
    text = yaml.safe_dump(payload, sort_keys=False, allow_unicode=True, width=100)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    tmp_path.replace(path)
    return path


def load_audit_index(index_path: Path = DEFAULT_AUDIT_INDEX_PATH) -> dict[str, dict[str, Any]]:
    """Read `_scores_index.json` into a lowercase `owner/name` -> metadata dictionary."""
    if not index_path.exists():
        raise FileNotFoundError(f"Audit scores index not found: {index_path}")
    raw = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in {index_path}, got {type(raw).__name__}.")
    by_repo: dict[str, dict[str, Any]] = {}
    for slug, record in raw.items():
        if not isinstance(record, dict):
            continue
        repo_name = record.get("repo")
        if isinstance(repo_name, str) and repo_name.strip():
            enriched = dict(record)
            enriched.setdefault("file_slug", slug)
            by_repo[repo_name.strip().lower()] = enriched
    return by_repo


def sync_from_audit_index(
    registry: UpstreamRegistry,
    index_path: Path = DEFAULT_AUDIT_INDEX_PATH,
    *,
    overwrite_license: bool = False,
) -> tuple[UpstreamRegistry, list[str]]:
    """Sync audited commits, audit_doc paths, and SPDX licenses from `_scores_index.json`.

    Returns `(updated_registry, changelog)` without mutating the input registry in place.
    """
    audit_map = load_audit_index(index_path)
    updated_entries: list[UpstreamEntry] = []
    changes: list[str] = []

    for entry in registry.entries:
        record = audit_map.get(entry.repo.lower())
        if record is None:
            changes.append(f"MISS {entry.repo}: not present in {index_path}")
            updated_entries.append(entry.model_copy(deep=True))
            continue

        updates: dict[str, Any] = {}
        commit_sha = record.get("commit_sha")
        if isinstance(commit_sha, str) and commit_sha.strip() and entry.audited_commit != commit_sha:
            updates["audited_commit"] = commit_sha.strip()

        file_slug = record.get("file_slug")
        if isinstance(file_slug, str) and file_slug.strip():
            expected_doc = f"docs/study/02-repo-audits/{file_slug}.md"
            if entry.audit_doc != expected_doc:
                updates["audit_doc"] = expected_doc

        verified_lic = record.get("verified_license")
        if isinstance(verified_lic, str) and verified_lic.strip():
            normalized = normalize_spdx_license(verified_lic)
            if (
                overwrite_license or not entry.expected_license.strip()
            ) and entry.expected_license != normalized:
                updates["expected_license"] = normalized

        if updates:
            updated_entries.append(entry.model_copy(update=updates))
            detail = ", ".join(f"{k}={v}" for k, v in updates.items())
            changes.append(f"SYNC {entry.repo}: {detail}")
        else:
            updated_entries.append(entry.model_copy(deep=True))

    updated_registry = registry.model_copy(update={"entries": updated_entries})
    return updated_registry, changes


def filter_entries(
    registry: UpstreamRegistry,
    *,
    role: RepoRole | str | None = None,
    capability: str | None = None,
) -> list[UpstreamEntry]:
    """Filter registry entries by optional `role` and/or `capability`."""
    target_role = RepoRole(role) if isinstance(role, str) else role
    target_cap = capability.strip().lower() if capability else None

    result: list[UpstreamEntry] = []
    for entry in registry.entries:
        if target_role is not None and entry.role != target_role:
            continue
        if target_cap is not None and entry.capability.lower() != target_cap:
            continue
        result.append(entry)
    return result
