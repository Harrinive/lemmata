"""Live GitHub health scanner (`gh api`) with injectable fetcher for offline testing."""

from __future__ import annotations

import base64
import json
import re
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from lemmata_core import HealthLevel, UpstreamCheckResult, UpstreamEntry
from pydantic import BaseModel, Field

from lemmata_upstream.registry import UpstreamRegistry, load_audit_index

SubprocessRunner = Callable[[list[str], float], subprocess.CompletedProcess[str]]

_LICENSE_SPLIT_RE = re.compile(r"\s*(?:/|\bOR\b|,|\|)\s*", re.IGNORECASE)

_RESTRICTIVE_LICENSE_PATTERNS: tuple[str, ...] = (
    "GNU GENERAL PUBLIC LICENSE",
    "GNU AFFERO GENERAL PUBLIC LICENSE",
    "BUSINESS SOURCE LICENSE",
    "ELASTIC LICENSE",
    "SERVER SIDE PUBLIC LICENSE",
    "ALL RIGHTS RESERVED",
    "COMMERCIAL LICENSE",
)


class RepoSnapshot(BaseModel):
    """Raw GitHub health snapshot for one repository (produced by live `gh` or mock fetcher)."""

    repo: str
    archived: bool = False
    disabled: bool = False
    default_branch: str | None = None
    latest_commit: str | None = None
    latest_commit_date: str | None = None
    latest_release: str | None = None
    latest_release_date: str | None = None
    live_license: str | None = None
    stars: int | None = None
    open_issues: int | None = None
    error: str | None = None
    endpoint_errors: dict[str, str] = Field(default_factory=dict)


class UpstreamStatusReport(BaseModel):
    """Serializable full scan report saved to `upstream/status.json`."""

    schema_version: int = 1
    generated_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    registry_path: str = "upstream/registry.yaml"
    offline: bool = False
    summary: dict[str, int] = Field(default_factory=dict)
    results: list[UpstreamCheckResult] = Field(default_factory=list)


class GitHubFetcher(Protocol):
    """Injectable fetcher protocol so unit tests run 100% offline."""

    def fetch(self, repo: str) -> RepoSnapshot: ...


def _default_subprocess_runner(cmd: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def infer_spdx_from_license_text(text: str) -> str | None:
    """Conservatively identify standard permissive SPDX headers when GitHub returns NOASSERTION.

    Returns `None` if any restrictive/copyleft marker appears or if the text is ambiguous.
    """
    upper = text.upper()
    if any(marker in upper for marker in _RESTRICTIVE_LICENSE_PATTERNS):
        return None
    if (
        "APACHE LICENSE" in upper
        and "VERSION 2.0" in upper
        and "APACHE.ORG/LICENSES/LICENSE-2.0" in upper
    ):
        return "Apache-2.0"
    if (
        "MIT LICENSE" in upper
        and "PERMISSION IS HEREBY GRANTED, FREE OF CHARGE" in upper
        and "WITHOUT WARRANTY OF ANY KIND" in upper
    ):
        return "MIT"
    if (
        "REDISTRIBUTION AND USE IN SOURCE AND BINARY FORMS" in upper
        and "NEITHER THE NAME" in upper
        and "ENDORSE OR PROMOTE PRODUCTS" in upper
    ):
        return "BSD-3-Clause"
    return None


class GhCliFetcher:
    """Fetches live repository health via authenticated `gh api` CLI."""

    def __init__(
        self,
        *,
        gh_bin: str = "gh",
        timeout: float = 20.0,
        runner: SubprocessRunner | None = None,
    ) -> None:
        self.gh_bin = gh_bin
        self.timeout = timeout
        self._runner = runner or _default_subprocess_runner

    def _gh_json(self, endpoint: str) -> tuple[dict[str, Any] | None, str | None, int]:
        try:
            proc = self._runner([self.gh_bin, "api", endpoint], self.timeout)
        except FileNotFoundError:
            return None, f"GitHub CLI '{self.gh_bin}' not found in PATH", -1
        except subprocess.TimeoutExpired:
            return None, f"Timed out calling gh api {endpoint}", -1
        except OSError as exc:
            return None, str(exc), -1

        if proc.returncode != 0:
            err_line = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            first_line = err_line.splitlines()[0] if err_line else f"exit {proc.returncode}"
            return None, first_line, proc.returncode

        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            return None, f"Malformed JSON from gh api {endpoint}: {exc}", -1

        if not isinstance(data, dict):
            return None, f"Unexpected JSON type from gh api {endpoint}", -1
        return data, None, 0

    def fetch(self, repo: str) -> RepoSnapshot:
        meta, err, _ = self._gh_json(f"repos/{repo}")
        if err is not None or meta is None:
            return RepoSnapshot(repo=repo, error=err or "Failed to fetch repository metadata")

        endpoint_errors: dict[str, str] = {}
        default_branch = meta.get("default_branch") or "main"
        license_obj = meta.get("license")
        live_license: str | None = (
            license_obj.get("spdx_id") if isinstance(license_obj, dict) else None
        )

        # When GitHub's Licensee cannot match a slightly edited standard LICENSE file,
        # inspect the raw LICENSE text conservatively before flagging LICENSE_CHANGED.
        if live_license == "NOASSERTION":
            lic_payload, lic_err, _ = self._gh_json(f"repos/{repo}/license")
            if lic_err is not None:
                endpoint_errors["license"] = lic_err
            if lic_err is None and isinstance(lic_payload, dict):
                encoded = lic_payload.get("content")
                if isinstance(encoded, str) and encoded.strip():
                    try:
                        decoded = base64.b64decode(encoded).decode("utf-8", errors="replace")
                        inferred = infer_spdx_from_license_text(decoded)
                        if inferred:
                            live_license = inferred
                    except ValueError:
                        pass

        latest_commit: str | None = None
        latest_commit_date: str | None = meta.get("pushed_at")
        commit_data, commit_err, _ = self._gh_json(f"repos/{repo}/commits/{default_branch}")
        if commit_err is not None:
            endpoint_errors["commit"] = commit_err
        if commit_err is None and isinstance(commit_data, dict):
            sha = commit_data.get("sha")
            if isinstance(sha, str) and sha:
                latest_commit = sha
            commit_obj = commit_data.get("commit")
            if isinstance(commit_obj, dict):
                committer = commit_obj.get("committer") or {}
                author = commit_obj.get("author") or {}
                commit_dt = committer.get("date") or author.get("date")
                if isinstance(commit_dt, str) and commit_dt:
                    latest_commit_date = commit_dt

        latest_release: str | None = None
        latest_release_date: str | None = None
        rel_data, rel_err, _ = self._gh_json(f"repos/{repo}/releases/latest")
        if rel_err is not None and not re.search(r"\bHTTP 404\b", rel_err):
            endpoint_errors["release"] = rel_err
        if rel_err is None and isinstance(rel_data, dict):
            tag = rel_data.get("tag_name")
            if isinstance(tag, str) and tag:
                latest_release = tag
            rel_dt = rel_data.get("published_at") or rel_data.get("created_at")
            if isinstance(rel_dt, str) and rel_dt:
                latest_release_date = rel_dt

        return RepoSnapshot(
            repo=repo,
            endpoint_errors=endpoint_errors,
            archived=bool(meta.get("archived", False)),
            disabled=bool(meta.get("disabled", False)),
            default_branch=default_branch,
            latest_commit=latest_commit,
            latest_commit_date=latest_commit_date,
            latest_release=latest_release,
            latest_release_date=latest_release_date,
            live_license=live_license,
            stars=meta.get("stargazers_count"),
            open_issues=meta.get("open_issues_count"),
        )


class OfflineFetcher:
    """Offline fetcher synthesizing snapshots from registry entries and optional audit index."""

    def __init__(
        self,
        registry: UpstreamRegistry,
        *,
        audit_index_path: Path | None = None,
    ) -> None:
        self._entries = registry.by_repo()
        self._audit_map: dict[str, dict[str, Any]] = {}
        if audit_index_path is not None and audit_index_path.exists():
            try:
                self._audit_map = load_audit_index(audit_index_path)
            except (OSError, ValueError):
                self._audit_map = {}

    def fetch(self, repo: str) -> RepoSnapshot:
        entry = self._entries.get(repo.lower())
        if entry is None:
            return RepoSnapshot(repo=repo, error=f"Repository '{repo}' not found in registry")
        audit_rec = self._audit_map.get(repo.lower(), {})
        commit_date = audit_rec.get("commit_date")
        if isinstance(commit_date, str) and len(commit_date) == 10:
            commit_date = f"{commit_date}T00:00:00Z"
        return RepoSnapshot(
            repo=entry.repo,
            archived=False,
            disabled=False,
            default_branch="main",
            latest_commit=entry.audited_commit,
            latest_commit_date=commit_date if isinstance(commit_date, str) else None,
            latest_release=entry.pinned_version,
            latest_release_date=None,
            live_license=entry.expected_license,
            stars=None,
            open_issues=None,
        )


def parse_iso_datetime(value: str | None) -> datetime | None:
    """Parse an ISO-8601 date or timestamp into an aware UTC datetime."""
    if not value or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def licenses_match(expected_license: str, live_license: str | None) -> bool:
    """Check whether live SPDX license conforms to `expected_license` (supports dual licenses)."""
    expected_tokens = {
        tok.strip().upper()
        for tok in _LICENSE_SPLIT_RE.split(expected_license)
        if tok.strip()
    }
    if not live_license or not live_license.strip():
        return bool(expected_tokens & {"NONE", "UNLICENSED"})
    live_norm = live_license.strip().upper()
    if live_norm == "NOASSERTION":
        return "NOASSERTION" in expected_tokens
    return live_norm in expected_tokens


def commits_match(audited_commit: str | None, latest_commit: str | None) -> bool:
    """Return True if `latest_commit` matches `audited_commit` (supporting short SHA prefixes)."""
    if not audited_commit or not latest_commit:
        return True
    a = audited_commit.strip().lower()
    b = latest_commit.strip().lower()
    if a == b:
        return True
    if min(len(a), len(b)) >= 7:
        return a.startswith(b) or b.startswith(a)
    return False


def evaluate_entry(
    entry: UpstreamEntry,
    snapshot: RepoSnapshot,
    *,
    now: datetime | None = None,
) -> UpstreamCheckResult:
    """Classify health, compute staleness, detect license drift, and emit swap recommendations."""
    ref_now = (now or datetime.now(UTC)).astimezone(UTC)
    checked_at = ref_now.isoformat(timespec="seconds")

    if snapshot.error:
        error_alerts = [f"Unreachable via GitHub API: {snapshot.error}"]
        if entry.swap_playbook:
            error_alerts.append(f"Swap playbook available: {entry.swap_playbook}")
        return UpstreamCheckResult(
            repo=entry.repo,
            capability=entry.capability,
            role=entry.role,
            health=HealthLevel.UNREACHABLE,
            archived=False,
            expected_license=entry.expected_license,
            alerts=error_alerts,
            suggested_swaps=list(entry.replacement_candidates),
            checked_at=checked_at,
        )

    commit_dt = parse_iso_datetime(snapshot.latest_commit_date)
    days_since_commit: int | None = None
    if commit_dt is not None:
        days_since_commit = max(0, (ref_now - commit_dt).days)

    alerts: list[str] = [f"Incomplete upstream check ({endpoint}): {error}"
                         for endpoint, error in snapshot.endpoint_errors.items()]
    is_archived = bool(snapshot.archived or snapshot.disabled)
    if snapshot.archived:
        alerts.append("Repository is archived (read-only) on GitHub.")
    if snapshot.disabled:
        alerts.append("Repository is disabled on GitHub.")

    license_drifted = "license" not in snapshot.endpoint_errors and not licenses_match(entry.expected_license, snapshot.live_license)
    if license_drifted:
        alerts.append(
            f"License drift detected: expected '{entry.expected_license}', "
            f"live SPDX is '{snapshot.live_license or 'NONE'}'."
        )

    is_stale = days_since_commit is not None and days_since_commit > entry.stale_after_days
    if is_stale:
        alerts.append(
            f"Stale repository: last commit {days_since_commit}d ago "
            f"(threshold {entry.stale_after_days}d)."
        )

    has_commit_update = (
        entry.audited_commit is not None
        and snapshot.latest_commit is not None
        and not commits_match(entry.audited_commit, snapshot.latest_commit)
    )
    if has_commit_update and entry.audited_commit and snapshot.latest_commit:
        alerts.append(
            f"New upstream commits since audited {entry.audited_commit[:7]} "
            f"(live {snapshot.latest_commit[:7]})."
        )

    has_release_update = (
        entry.pinned_version is not None
        and snapshot.latest_release is not None
        and entry.pinned_version.strip() != snapshot.latest_release.strip()
    )
    if has_release_update:
        alerts.append(
            f"New release {snapshot.latest_release} available (pinned {entry.pinned_version})."
        )

    # Priority order: ARCHIVED > LICENSE_CHANGED > STALE > UPDATE_AVAILABLE > HEALTHY
    if is_archived:
        health = HealthLevel.ARCHIVED
    elif license_drifted:
        health = HealthLevel.LICENSE_CHANGED
    elif snapshot.endpoint_errors:
        health = HealthLevel.UNREACHABLE
    elif is_stale:
        health = HealthLevel.STALE
    elif has_commit_update or has_release_update:
        health = HealthLevel.UPDATE_AVAILABLE
    else:
        health = HealthLevel.HEALTHY

    needs_swap = health in {
        HealthLevel.ARCHIVED,
        HealthLevel.LICENSE_CHANGED,
        HealthLevel.STALE,
    }
    suggested_swaps = list(entry.replacement_candidates) if needs_swap else []
    if needs_swap and entry.swap_playbook:
        alerts.append(f"Swap playbook available: {entry.swap_playbook}")

    return UpstreamCheckResult(
        repo=entry.repo,
        capability=entry.capability,
        role=entry.role,
        health=health,
        archived=is_archived,
        default_branch=snapshot.default_branch,
        latest_commit=snapshot.latest_commit,
        latest_commit_date=snapshot.latest_commit_date,
        days_since_commit=days_since_commit,
        latest_release=snapshot.latest_release,
        latest_release_date=snapshot.latest_release_date,
        live_license=snapshot.live_license,
        expected_license=entry.expected_license,
        stars=snapshot.stars,
        open_issues=snapshot.open_issues,
        alerts=alerts,
        suggested_swaps=suggested_swaps,
        checked_at=checked_at,
    )


def check_entry(
    entry: UpstreamEntry,
    fetcher: GitHubFetcher,
    *,
    now: datetime | None = None,
) -> UpstreamCheckResult:
    """Fetch and evaluate one `UpstreamEntry`, turning unexpected fetch errors into UNREACHABLE."""
    try:
        snapshot = fetcher.fetch(entry.repo)
    except Exception as exc:  # noqa: BLE001
        snapshot = RepoSnapshot(repo=entry.repo, error=str(exc))
    return evaluate_entry(entry, snapshot, now=now)


def summarize_results(results: list[UpstreamCheckResult]) -> dict[str, int]:
    """Compute total and per-HealthLevel counts."""
    counts: dict[str, int] = {"total": len(results)}
    for level in HealthLevel:
        counts[level.value] = 0
    for item in results:
        counts[item.health.value] = counts.get(item.health.value, 0) + 1
    return counts


def check_all(
    registry: UpstreamRegistry,
    fetcher: GitHubFetcher | None = None,
    *,
    max_workers: int = 6,
    now: datetime | None = None,
) -> list[UpstreamCheckResult]:
    """Check all entries in `registry`, preserving entry ordering."""
    active_fetcher = fetcher or GhCliFetcher()
    ref_now = (now or datetime.now(UTC)).astimezone(UTC)

    if max_workers <= 1 or len(registry.entries) <= 1:
        return [check_entry(entry, active_fetcher, now=ref_now) for entry in registry.entries]

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [
            pool.submit(check_entry, entry, active_fetcher, now=ref_now)
            for entry in registry.entries
        ]
        return [fut.result() for fut in futures]


def build_status_report(
    results: list[UpstreamCheckResult],
    *,
    registry_path: Path | str = "upstream/registry.yaml",
    offline: bool = False,
    now: datetime | None = None,
) -> UpstreamStatusReport:
    """Wrap check results into a complete `UpstreamStatusReport`."""
    ref_now = (now or datetime.now(UTC)).astimezone(UTC)
    return UpstreamStatusReport(
        generated_at=ref_now.isoformat(timespec="seconds"),
        registry_path=str(registry_path),
        offline=offline,
        summary=summarize_results(results),
        results=results,
    )


def save_status_report(report: UpstreamStatusReport, path: Path) -> Path:
    """Save an `UpstreamStatusReport` atomically as formatted JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(report.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def load_status_report(path: Path) -> UpstreamStatusReport:
    """Load an `UpstreamStatusReport` from JSON."""
    if not path.exists():
        raise FileNotFoundError(f"Upstream status file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return UpstreamStatusReport.model_validate(data)
