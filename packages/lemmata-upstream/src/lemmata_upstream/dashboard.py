"""Markdown dashboard renderer for `upstream/UPSTREAM_DASHBOARD.md`."""

from __future__ import annotations

import os
from collections import defaultdict
from pathlib import Path

from lemmata_core import HealthLevel, RepoRole, UpstreamCheckResult, UpstreamEntry

from lemmata_upstream.checker import UpstreamStatusReport, summarize_results
from lemmata_upstream.registry import (
    DEFAULT_DASHBOARD_PATH,
    KNOWN_CAPABILITIES,
    UpstreamRegistry,
)

_HEALTH_BADGE: dict[HealthLevel, str] = {
    HealthLevel.HEALTHY: "✅ healthy",
    HealthLevel.UPDATE_AVAILABLE: "⬆️ update",
    HealthLevel.STALE: "⏳ stale",
    HealthLevel.ARCHIVED: "🗄️ archived",
    HealthLevel.LICENSE_CHANGED: "🚨 license_changed",
    HealthLevel.UNREACHABLE: "⚠️ unreachable",
}

_URGENT_LEVELS: frozenset[HealthLevel] = frozenset(
    {
        HealthLevel.ARCHIVED,
        HealthLevel.LICENSE_CHANGED,
        HealthLevel.UNREACHABLE,
        HealthLevel.STALE,
    }
)

_URGENCY_RANK: dict[HealthLevel, int] = {
    HealthLevel.ARCHIVED: 0,
    HealthLevel.LICENSE_CHANGED: 1,
    HealthLevel.UNREACHABLE: 2,
    HealthLevel.STALE: 3,
    HealthLevel.UPDATE_AVAILABLE: 4,
    HealthLevel.HEALTHY: 5,
}

_ROLE_RANK: dict[RepoRole, int] = {
    RepoRole.BACKBONE: 0,
    RepoRole.PRIMARY: 1,
    RepoRole.BORROWED: 2,
    RepoRole.FALLBACK: 3,
    RepoRole.WATCHLIST: 4,
}

_CAPABILITY_LABELS: dict[str, str] = {
    "shell": "Multi-CLI Shell & Plugin Backbone (`shell`)",
    "sim_store": "Simulation Provenance & Run Cards (`sim_store`)",
    "hpc_runner": "HPC / Slurm Remote Compute (`hpc_runner`)",
    "hdf5_viewer": "HDF5 & Scientific Binary Viewers (`hdf5_viewer`)",
    "notebooks": "Reactive Notebooks (`notebooks`)",
    "manuscript": "Manuscript Binding & Publication (`manuscript`)",
    "verification": "Physics Verification & Formal Math (`verification`)",
    "knowledge_graph": "Living Logical Knowledge Graph (`knowledge_graph`)",
    "side_chat": "Recursive Side-Chat Tree (`side_chat`)",
    "literature": "Literature & Zotero Grounding (`literature`)",
    "cleanup": "Workspace Hygiene & Safe Cleanup (`cleanup`)",
    "canvas": "Spatial Scientific Canvases (`canvas`)",
}


def _relative_link(target_rel_to_root: str, out_dir_rel_to_root: Path) -> str:
    """Compute a clean POSIX relative link from the dashboard directory to a repo-relative path."""
    rel = os.path.relpath(Path(target_rel_to_root), start=out_dir_rel_to_root)
    return Path(rel).as_posix()


def _gh_link(repo: str) -> str:
    return f"[`{repo}`](https://github.com/{repo})"


def _fmt_commit(res: UpstreamCheckResult, entry: UpstreamEntry | None) -> str:
    sha = res.latest_commit[:7] if res.latest_commit else "—"
    age = f"{res.days_since_commit}d" if res.days_since_commit is not None else "?"
    if entry and entry.audited_commit and res.latest_commit:
        aud = entry.audited_commit[:7].lower()
        if not res.latest_commit.lower().startswith(aud):
            return f"`{aud}` → `{sha}` ({age})"
    return f"`{sha}` ({age})" if sha != "—" else "—"


def _fmt_release(res: UpstreamCheckResult) -> str:
    if not res.latest_release:
        return "—"
    if res.latest_release_date:
        date_only = res.latest_release_date[:10]
        return f"`{res.latest_release}` ({date_only})"
    return f"`{res.latest_release}`"


def _fmt_license(res: UpstreamCheckResult) -> str:
    live = res.live_license or "NONE"
    if res.health == HealthLevel.LICENSE_CHANGED:
        return f"🚨 `{live}` (exp `{res.expected_license}`)"
    if res.health == HealthLevel.UNREACHABLE:
        return f"`?` (exp `{res.expected_license}`)"
    return f"`{live}` ✅"


def _fmt_stars_issues(res: UpstreamCheckResult) -> str:
    stars = f"{res.stars:,}" if res.stars is not None else "—"
    issues = f"{res.open_issues:,}" if res.open_issues is not None else "—"
    return f"{stars}★ / {issues}"


def _fmt_audit(entry: UpstreamEntry | None, out_dir: Path) -> str:
    if entry is None or not entry.audit_doc:
        return "—"
    href = _relative_link(entry.audit_doc, out_dir)
    return f"[audit]({href})"


def _fmt_swap_cell(res: UpstreamCheckResult, entry: UpstreamEntry | None, out_dir: Path) -> str:
    parts: list[str] = []
    targets = res.suggested_swaps or (entry.replacement_candidates if entry else [])
    if targets:
        parts.append(", ".join(f"`{t}`" for t in targets[:2]))
    if entry and entry.swap_playbook:
        href = _relative_link(entry.swap_playbook, out_dir)
        parts.append(f"[playbook]({href})")
    return " · ".join(parts) if parts else "—"


def render_dashboard(
    report: UpstreamStatusReport,
    *,
    registry: UpstreamRegistry | None = None,
    out_dir_rel_to_root: Path = Path("upstream"),
) -> str:
    """Render `UpstreamStatusReport` as a scannable GitHub-Flavored Markdown dashboard."""
    entry_map: dict[str, UpstreamEntry] = registry.by_repo() if registry is not None else {}
    summary = report.summary or summarize_results(report.results)
    mode_label = "Offline (audit snapshot)" if report.offline else "Live GitHub API (`gh api`)"

    lines: list[str] = [
        "# Upstream Repo Radar Dashboard",
        "",
        f"> **Generated:** `{report.generated_at}` · **Mode:** {mode_label} · "
        f"**Registry:** [`registry.yaml`](registry.yaml) · "
        f"**Raw JSON:** [`status.json`](status.json)",
        "",
        "Run `uv run lemmata-upstream check --write-dashboard --json-out upstream/status.json` to refresh live GitHub health.",
        "",
        "## Summary",
        "",
        "| Total | ✅ Healthy | ⬆️ Update Available | ⏳ Stale | 🗄️ Archived | 🚨 License Changed | ⚠️ Unreachable |",
        "|---:|---:|---:|---:|---:|---:|---:|",
        f"| **{summary.get('total', len(report.results))}** "
        f"| {summary.get(HealthLevel.HEALTHY.value, 0)} "
        f"| {summary.get(HealthLevel.UPDATE_AVAILABLE.value, 0)} "
        f"| {summary.get(HealthLevel.STALE.value, 0)} "
        f"| {summary.get(HealthLevel.ARCHIVED.value, 0)} "
        f"| {summary.get(HealthLevel.LICENSE_CHANGED.value, 0)} "
        f"| {summary.get(HealthLevel.UNREACHABLE.value, 0)} |",
        "",
    ]

    # --- Urgent Alerts & Swap Recommendations ---
    urgent = [r for r in report.results if r.health in _URGENT_LEVELS]
    urgent.sort(key=lambda r: (_URGENCY_RANK[r.health], _ROLE_RANK[r.role], r.repo.lower()))

    lines.append("## Urgent Alerts & Swap Recommendations")
    lines.append("")
    if not urgent:
        lines.append(
            "✅ No archived, license-drifted, stale, or unreachable repositories detected."
        )
        lines.append("")
    else:
        lines.extend(
            [
                "| Repo | Capability | Role | Health | Alerts | Suggested Swaps & Playbook |",
                "|---|---|---|---|---|---|",
            ]
        )
        for res in urgent:
            entry = entry_map.get(res.repo.lower())
            cleaned_alerts = [a.rstrip(".") for a in res.alerts if a.strip()]
            alert_text = "; ".join(cleaned_alerts) if cleaned_alerts else "—"
            swap_text = _fmt_swap_cell(res, entry, out_dir_rel_to_root)
            lines.append(
                f"| {_gh_link(res.repo)} | `{res.capability}` | `{res.role.value}` "
                f"| {_HEALTH_BADGE[res.health]} | {alert_text} | {swap_text} |"
            )
        lines.append("")

    # --- Pending Upstream Updates ---
    updates = [r for r in report.results if r.health == HealthLevel.UPDATE_AVAILABLE]
    updates.sort(key=lambda r: (_ROLE_RANK[r.role], r.capability, r.repo.lower()))
    if updates:
        lines.extend(
            [
                "## Pending Upstream Updates",
                "",
                "| Repo | Capability | Role | Audited → Live Commit (Age) | Latest Release | Audit |",
                "|---|---|---|---|---|---|",
            ]
        )
        for res in updates:
            entry = entry_map.get(res.repo.lower())
            lines.append(
                f"| {_gh_link(res.repo)} | `{res.capability}` | `{res.role.value}` "
                f"| {_fmt_commit(res, entry)} | {_fmt_release(res)} "
                f"| {_fmt_audit(entry, out_dir_rel_to_root)} |"
            )
        lines.append("")

    # --- Tables Grouped by Capability ---
    grouped: dict[str, list[UpstreamCheckResult]] = defaultdict(list)
    for res in report.results:
        grouped[res.capability].append(res)

    present_caps = set(grouped.keys())
    ordered_caps = [c for c in KNOWN_CAPABILITIES if c in present_caps] + sorted(
        present_caps - set(KNOWN_CAPABILITIES)
    )

    lines.append("## Tracked Repositories by Capability")
    lines.append("")
    for cap in ordered_caps:
        cap_title = _CAPABILITY_LABELS.get(cap, f"`{cap}`")
        lines.append(f"### {cap_title}")
        lines.append("")
        lines.extend(
            [
                "| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |",
                "|---|---|---|---|---|---|---:|---|---|",
            ]
        )
        cap_rows = sorted(grouped[cap], key=lambda r: (_ROLE_RANK[r.role], r.repo.lower()))
        for res in cap_rows:
            entry = entry_map.get(res.repo.lower())
            lines.append(
                f"| {_gh_link(res.repo)} "
                f"| `{res.role.value}` "
                f"| {_HEALTH_BADGE[res.health]} "
                f"| {_fmt_commit(res, entry)} "
                f"| {_fmt_release(res)} "
                f"| {_fmt_license(res)} "
                f"| {_fmt_stars_issues(res)} "
                f"| {_fmt_audit(entry, out_dir_rel_to_root)} "
                f"| {_fmt_swap_cell(res, entry, out_dir_rel_to_root)} |"
            )
        lines.append("")

    # --- Swap Playbooks Index ---
    playbooks: dict[str, tuple[str, str]] = {}
    for entry in registry.entries if registry is not None else []:
        if entry.swap_playbook and entry.swap_playbook not in playbooks:
            playbooks[entry.swap_playbook] = (entry.capability, entry.repo)

    if playbooks:
        lines.extend(
            [
                "## Swap Playbooks",
                "",
                "| Capability | Playbook | Inspect Command |",
                "|---|---|---|",
            ]
        )
        for pb_path, (cap, _repo) in playbooks.items():
            href = _relative_link(pb_path, out_dir_rel_to_root)
            name = Path(pb_path).name
            lines.append(
                f"| `{cap}` | [{name}]({href}) | `uv run lemmata-upstream swap-plan {cap}` |"
            )
        lines.append("")

    return "\n".join(lines)


def write_dashboard(
    report: UpstreamStatusReport,
    out_path: Path = DEFAULT_DASHBOARD_PATH,
    *,
    registry: UpstreamRegistry | None = None,
    repo_root: Path | None = None,
) -> Path:
    """Render and atomically write `UPSTREAM_DASHBOARD.md`."""
    out_dir_rel = Path("upstream")
    if repo_root is not None:
        try:
            out_dir_rel = out_path.resolve().parent.relative_to(repo_root.resolve())
        except ValueError:
            out_dir_rel = Path("upstream")
    elif not out_path.is_absolute():
        out_dir_rel = out_path.parent

    content = render_dashboard(report, registry=registry, out_dir_rel_to_root=out_dir_rel)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(out_path)
    return out_path
