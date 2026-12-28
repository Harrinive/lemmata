"""Typer CLI (`lemmata-upstream`) for Upstream Repo Radar & dead-repo swap planning."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from lemmata_core import HealthLevel, RepoRole
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from lemmata_upstream.checker import (
    GhCliFetcher,
    GitHubFetcher,
    OfflineFetcher,
    build_status_report,
    check_all,
    load_status_report,
    save_status_report,
)
from lemmata_upstream.dashboard import write_dashboard
from lemmata_upstream.registry import (
    DEFAULT_AUDIT_INDEX_PATH,
    DEFAULT_DASHBOARD_PATH,
    DEFAULT_REGISTRY_PATH,
    DEFAULT_STATUS_PATH,
    filter_entries,
    find_repo_root,
    load_registry,
    resolve_registry_path,
    resolve_status_path,
    save_registry,
    sync_from_audit_index,
)
from lemmata_upstream.swap import build_swap_plan

app = typer.Typer(
    name="lemmata-upstream",
    help="Upstream Repo Radar: health, release, staleness, license drift, and swap planning.",
    no_args_is_help=True,
)
console = Console()

_HEALTH_STYLE: dict[HealthLevel, str] = {
    HealthLevel.HEALTHY: "green",
    HealthLevel.UPDATE_AVAILABLE: "cyan",
    HealthLevel.STALE: "yellow",
    HealthLevel.ARCHIVED: "bold red",
    HealthLevel.LICENSE_CHANGED: "bold magenta",
    HealthLevel.UNREACHABLE: "red",
}

_URGENT_LEVELS = {
    HealthLevel.ARCHIVED,
    HealthLevel.LICENSE_CHANGED,
    HealthLevel.UNREACHABLE,
}


@app.command("check")
def check_cmd(
    registry_path: Annotated[
        Path,
        typer.Option("--registry", help="Path to upstream/registry.yaml"),
    ] = DEFAULT_REGISTRY_PATH,
    write_dashboard_flag: Annotated[
        bool,
        typer.Option(
            "--write-dashboard",
            help="Write/refresh UPSTREAM_DASHBOARD.md alongside the registry",
        ),
    ] = False,
    dashboard_out: Annotated[
        Path | None,
        typer.Option("--dashboard-out", help="Optional custom output path for dashboard Markdown"),
    ] = None,
    json_out: Annotated[
        Path | None,
        typer.Option("--json-out", help="Write structured UpstreamStatusReport JSON to PATH"),
    ] = None,
    offline: Annotated[
        bool,
        typer.Option("--offline", help="Run offline using audited registry metadata (no network)"),
    ] = False,
    max_workers: Annotated[
        int,
        typer.Option("--max-workers", min=1, max=16, help="Concurrent GitHub API workers"),
    ] = 6,
    fail_on_urgent: Annotated[
        bool,
        typer.Option(
            "--fail-on-urgent",
            help="Exit with code 2 if any repo is archived, license-changed, or unreachable",
        ),
    ] = False,
) -> None:
    """Scan all tracked upstream repos for commits, releases, staleness, archive, and license drift."""
    registry = load_registry(registry_path)
    repo_root = find_repo_root(registry_path.parent)

    fetcher: GitHubFetcher
    if offline:
        audit_index = repo_root / registry.audit_index
        fetcher = OfflineFetcher(registry, audit_index_path=audit_index)
        workers = 1
    else:
        fetcher = GhCliFetcher()
        workers = max_workers

    results = check_all(registry, fetcher=fetcher, max_workers=workers)
    report = build_status_report(results, registry_path=registry_path, offline=offline)

    if json_out is not None:
        save_status_report(report, json_out)
        console.print(f"[dim]Wrote status JSON:[/dim] {json_out}")

    if write_dashboard_flag or dashboard_out is not None:
        target_dash = dashboard_out or (registry_path.parent / DEFAULT_DASHBOARD_PATH.name)
        write_dashboard(report, out_path=target_dash, registry=registry, repo_root=repo_root)
        console.print(f"[dim]Wrote dashboard:[/dim] {target_dash}")

    table = Table(title=f"Upstream Repo Radar ({len(results)} repos)")
    table.add_column("Repo", style="bold")
    table.add_column("Capability")
    table.add_column("Role")
    table.add_column("Health")
    table.add_column("Commit / Age")
    table.add_column("Release")
    table.add_column("License")
    table.add_column("Swaps")

    for res in results:
        style = _HEALTH_STYLE[res.health]
        sha = res.latest_commit[:7] if res.latest_commit else "-"
        age = f"{res.days_since_commit}d" if res.days_since_commit is not None else "?"
        table.add_row(
            res.repo,
            res.capability,
            res.role.value,
            f"[{style}]{res.health.value}[/{style}]",
            f"{sha} ({age})",
            res.latest_release or "-",
            res.live_license or "NONE",
            ", ".join(res.suggested_swaps) if res.suggested_swaps else "-",
        )

    console.print(table)
    s = report.summary
    console.print(
        f"Summary: total={s.get('total', 0)} healthy={s.get('healthy', 0)} "
        f"update={s.get('update_available', 0)} stale={s.get('stale', 0)} "
        f"archived={s.get('archived', 0)} license_changed={s.get('license_changed', 0)} "
        f"unreachable={s.get('unreachable', 0)}"
    )

    urgent = [r for r in results if r.health in _URGENT_LEVELS]
    if urgent:
        alert_lines = [
            f"- {r.repo} [{r.health.value}]: {'; '.join(r.alerts)}" for r in urgent
        ]
        console.print(Panel("\n".join(alert_lines), title="Urgent Upstream Alerts", style="red"))
        if fail_on_urgent:
            raise typer.Exit(code=2)


@app.command("dashboard")
def dashboard_cmd(
    status_path: Annotated[
        Path,
        typer.Option("--status", help="Path to upstream status JSON produced by `check --json-out`"),
    ] = DEFAULT_STATUS_PATH,
    out_path: Annotated[
        Path,
        typer.Option("--out", help="Output Markdown dashboard path"),
    ] = DEFAULT_DASHBOARD_PATH,
    registry_path: Annotated[
        Path,
        typer.Option("--registry", help="Optional registry YAML for audit & playbook links"),
    ] = DEFAULT_REGISTRY_PATH,
) -> None:
    """Render `UPSTREAM_DASHBOARD.md` from an existing status JSON file."""
    report = load_status_report(resolve_status_path(status_path))
    resolved_registry = resolve_registry_path(registry_path)
    registry = load_registry(resolved_registry) if resolved_registry.exists() else None
    repo_root = find_repo_root(out_path.parent)
    written = write_dashboard(report, out_path=out_path, registry=registry, repo_root=repo_root)
    console.print(f"Rendered upstream dashboard -> {written}")


@app.command("swap-plan")
def swap_plan_cmd(
    capability: Annotated[str, typer.Argument(help="Capability to swap (e.g. shell, hpc_runner, sim_store, knowledge_graph)")],
    to: Annotated[
        str | None,
        typer.Option("--to", help="Target replacement repository (owner/name)"),
    ] = None,
    registry_path: Annotated[
        Path,
        typer.Option("--registry", help="Path to upstream/registry.yaml"),
    ] = DEFAULT_REGISTRY_PATH,
) -> None:
    """Print the adapter boundary, impacted packages, and swap playbook for a capability."""
    registry = load_registry(registry_path)
    repo_root = find_repo_root(registry_path.parent)
    try:
        plan = build_swap_plan(registry, capability, target_repo=to, repo_root=repo_root)
    except ValueError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    current_str = ", ".join(f"{e.repo} ({e.role.value})" for e in plan.current_entries) or "none"
    fallback_str = ", ".join(f"{e.repo} ({e.role.value})" for e in plan.fallback_entries) or "none"
    impacted = "\n".join(f"  - {p}" for p in plan.boundary.impacted_packages) or "  - (none)"
    unaffected = "\n".join(f"  - {u}" for u in plan.boundary.unaffected_state) or "  - (none)"

    header = (
        f"Capability:       {plan.capability}\n"
        f"Current:          {current_str}\n"
        f"Target Swap:      {plan.target_repo or 'unspecified'}\n"
        f"Fallbacks:        {fallback_str}\n"
        f"Adapter Boundary: {plan.boundary.protocol}\n"
        f"Contract File:    {plan.boundary.protocol_file}\n"
        f"Config Key:       {plan.boundary.config_key}\n"
        f"Playbook:         {plan.playbook_path or '(no dedicated playbook yet)'}\n\n"
        f"Impacted Packages / Surfaces:\n{impacted}\n\n"
        f"Unaffected Physics State:\n{unaffected}"
    )
    console.print(Panel(header, title=f"Swap Plan: {plan.capability}", border_style="cyan"))

    if plan.playbook_content:
        console.print(plan.playbook_content)
    else:
        console.print(
            "[yellow]No dedicated playbook Markdown file found for this target; "
            "implement the adapter protocol listed above and switch the config key in lemmata/config.yaml.[/yellow]"
        )


@app.command("list")
def list_cmd(
    role: Annotated[
        RepoRole | None,
        typer.Option("--role", help="Filter by role (backbone, primary, fallback, borrowed, watchlist)"),
    ] = None,
    capability: Annotated[
        str | None,
        typer.Option("--capability", help="Filter by capability"),
    ] = None,
    registry_path: Annotated[
        Path,
        typer.Option("--registry", help="Path to upstream/registry.yaml"),
    ] = DEFAULT_REGISTRY_PATH,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print entries as JSON"),
    ] = False,
) -> None:
    """List tracked upstream repositories filtered by role and/or capability."""
    registry = load_registry(registry_path)
    entries = filter_entries(registry, role=role, capability=capability)

    if json_output:
        typer.echo(json.dumps([e.model_dump(mode="json") for e in entries], indent=2))
        return

    table = Table(title=f"Tracked Upstream Repositories ({len(entries)})")
    table.add_column("Repo", style="bold")
    table.add_column("Capability")
    table.add_column("Role")
    table.add_column("Expected License")
    table.add_column("Audited Commit")
    table.add_column("Stale After")
    table.add_column("Replacements")

    for entry in entries:
        table.add_row(
            entry.repo,
            entry.capability,
            entry.role.value,
            entry.expected_license,
            entry.audited_commit or "-",
            f"{entry.stale_after_days}d",
            ", ".join(entry.replacement_candidates) or "-",
        )
    console.print(table)


@app.command("sync-audit")
def sync_audit_cmd(
    registry_path: Annotated[
        Path,
        typer.Option("--registry", help="Path to upstream/registry.yaml"),
    ] = DEFAULT_REGISTRY_PATH,
    index_path: Annotated[
        Path,
        typer.Option("--index", help="Path to docs/study/02-repo-audits/_scores_index.json"),
    ] = DEFAULT_AUDIT_INDEX_PATH,
    write: Annotated[
        bool,
        typer.Option("--write", help="Persist synced updates back to registry.yaml"),
    ] = False,
) -> None:
    """Sync audited commit SHAs and audit doc paths from `_scores_index.json`."""
    registry = load_registry(registry_path)
    updated, changes = sync_from_audit_index(registry, index_path=index_path)
    if not changes:
        console.print("[green]Registry is already in sync with the audit index.[/green]")
        return
    for line in changes:
        console.print(line)
    if write:
        save_registry(updated, registry_path)
        console.print(f"[green]Updated {registry_path}[/green]")
    else:
        console.print("[dim]Dry run — pass --write to save changes.[/dim]")
