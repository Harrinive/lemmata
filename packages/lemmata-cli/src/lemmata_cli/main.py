from __future__ import annotations

import contextlib
import importlib.util
import json
import math
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from lemmata_gc.cli import app as gc_app
from lemmata_upstream.cli import app as upstream_app
from rich.console import Console
from rich.markup import escape as rich_escape
from rich.table import Table
from typer.core import TyperCommand

from lemmata_cli.client_config import (
    ClientSelector,
    ConfigScope,
    parse_client_selector,
    parse_config_scope,
    register_mcp_clients,
)
from lemmata_cli.doctor import run_doctor
from lemmata_cli.lifecycle import (
    SetupProfile,
    build_status_report,
    install_lemmata_vscode_extension,
    resolve_machine_role,
    resolve_setup_profile,
    run_lifecycle,
)
from lemmata_cli.logs import build_logs_report
from lemmata_cli.paths import find_lemmata_root
from lemmata_cli.plugins_installer import install_acpira_plugins
from lemmata_cli.scaffolder import init_physics_project, init_publish_layer

app = typer.Typer(
    name="lemmata",
    help="Unified CLI for initializing, checking, and managing lemmata workspaces and Acpira plugins.",
    no_args_is_help=True,
)
publish_app = typer.Typer(
    name="publish",
    help="Opt-in publication & manuscript reproducibility layer (Calkit + LaTeX).",
    no_args_is_help=True,
)
app.add_typer(publish_app, name="publish")
kg_app = typer.Typer(
    name="kg",
    help="Knowledge Map maintenance and interrupted-batch recovery.",
    no_args_is_help=True,
)
app.add_typer(kg_app, name="kg")
hook_app = typer.Typer(
    name="hook",
    help="Stage-0 Lemmata safety hooks (before-prompt, before-edit, after-turn, guard-binaries, check-conventions).",
    no_args_is_help=True,
)
app.add_typer(hook_app, name="hook")
app.add_typer(
    upstream_app,
    name="upstream",
    help="Upstream Repo Radar: health checks, dashboard generation, and swap playbooks.",
)
app.add_typer(
    gc_app,
    name="gc",
    help="Reference-aware reversible workspace cleanup and gitignored-binary guard.",
)
console = Console()


def _resolve_cli_version() -> str:
    import importlib.metadata

    with contextlib.suppress(importlib.metadata.PackageNotFoundError):
        return importlib.metadata.version("lemmata-cli")
    with contextlib.suppress(Exception):
        from lemmata_cli.lifecycle import load_stack_manifest

        return load_stack_manifest(find_lemmata_root() / "stack.yaml").lemmata_version
    return "0.9.0"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"lemmata {_resolve_cli_version()}")
        raise typer.Exit(code=0)


@app.callback()
def _root_callback(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=_version_callback,
            is_eager=True,
            help="Show Lemmata CLI version and exit.",
        ),
    ] = False,
) -> None:
    """Top-level callback supporting `--version` / `-V`."""
    _ = version


_DOCTOR_ROLES: dict[str, Literal["auto", "laptop", "server"]] = {
    "auto": "auto",
    "laptop": "laptop",
    "server": "server",
}


def _parse_role_option(role: str) -> Literal["laptop", "server"]:
    try:
        return resolve_machine_role(role)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--role") from exc


def _parse_profile_option(profile: str) -> SetupProfile:
    try:
        return resolve_setup_profile(profile)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--profile") from exc


def _parse_client_option(client: str | None) -> ClientSelector | None:
    if client is None or not client.strip():
        return None
    try:
        return parse_client_selector(client)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--client") from exc


def _parse_scope_option(scope: str) -> ConfigScope:
    try:
        return parse_config_scope(scope)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--scope") from exc


def _parse_doctor_role_option(role: str) -> Literal["auto", "laptop", "server"]:
    resolved = _DOCTOR_ROLES.get(role.strip().lower())
    if resolved is not None:
        return resolved
    raise typer.BadParameter(
        f"Invalid role '{role}'. Expected 'auto', 'laptop', or 'server'.",
        param_hint="--role",
    )


def _is_headless_session() -> bool:
    if os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"):
        return True
    return platform.system().lower() == "linux" and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    )


@app.command("init")
def init_cmd(
    directory: Annotated[
        Path,
        typer.Argument(help="Target directory to scaffold a physics research repo"),
    ],
    name: Annotated[
        str | None,
        typer.Option("--name", help="Project name written into lemmata/config.yaml"),
    ] = None,
    domain: Annotated[
        str,
        typer.Option(
            "--domain",
            help="Physics research domain profile (e.g., general-physics, superconducting-qubits)",
        ),
    ] = "general-physics",
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite existing scaffold files"),
    ] = False,
    git: Annotated[
        bool,
        typer.Option("--git/--no-git", help="Initialize git repository if not already tracked"),
    ] = True,
    sync: Annotated[
        bool,
        typer.Option("--sync", help="Run `uv sync` immediately to create the single project .venv"),
    ] = False,
    with_hpc: Annotated[
        bool,
        typer.Option("--with-hpc", help="Also include starter srunx.toml cluster config in the project"),
    ] = False,
) -> None:
    """Scaffold a clean exploratory physics repository with one uv Python/Marimo environment."""
    res = init_physics_project(
        directory,
        name=name,
        domain=domain,
        force=force,
        init_git=git,
        sync_env=sync,
        with_hpc=with_hpc,
    )
    console.print(f"[bold green]Initialized physics project:[/bold green] {res.target_dir}")
    console.print(
        f"  Created: [cyan]{len(res.created)}[/cyan] files | "
        f"Skipped: [yellow]{len(res.skipped)}[/yellow] files | "
        f"Git init: [cyan]{res.git_initialized}[/cyan]"
        + (f" | uv sync: [cyan]{res.env_synced}[/cyan]" if sync else "")
    )
    for rel in res.created:
        console.print(f"    [green]+[/green] {rel}")
    for rel in res.skipped:
        console.print(f"    [dim]=[/dim] {rel} (kept existing)")
    if sync and not res.env_synced:
        console.print(
            f"[bold red]uv sync failed:[/bold red] {rich_escape(res.sync_error or 'unknown error')}"
        )
        raise typer.Exit(code=1)
    if not sync:
        console.print("  [dim]Tip: run `uv sync` inside the project to activate the shared Python + Marimo .venv.[/dim]")


@publish_app.command("init")
def publish_init_cmd(
    directory: Annotated[
        Path,
        typer.Argument(help="Existing physics project directory to add Calkit + LaTeX manuscript binding"),
    ] = Path("."),
    name: Annotated[
        str | None,
        typer.Option("--name", help="Override publication title / calkit project name"),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite existing calkit.yaml or paper/main.tex"),
    ] = False,
) -> None:
    """Opt-in publication setup: add calkit.yaml, paper/main.tex (SyncTeX + \\ckfigure/\\ckvalue), and paper/figs/."""
    res = init_publish_layer(directory, name=name, force=force)
    console.print(f"[bold green]Initialized publication layer:[/bold green] {res.target_dir}")
    for rel in res.created:
        console.print(f"    [green]+[/green] {rel}")
    for rel in res.skipped:
        console.print(f"    [dim]=[/dim] {rel} (kept existing)")


@kg_app.command("recover")
def kg_recover_cmd(
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Physics project directory"),
    ] = Path("."),
    inspect_only: Annotated[
        bool,
        typer.Option("--inspect", help="Inspect pending batch status and conflicts without modifying files"),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON"),
    ] = False,
) -> None:
    """Inspect or recover an interrupted Knowledge Map batch write (fail-closed on human conflicts)."""
    from lemmata_kg import KnowledgeGraphEngine

    resolved_ws = workspace.expanduser().resolve()
    eng = KnowledgeGraphEngine(resolved_ws)
    if inspect_only:
        st = eng.pending_batch_status()
        if json_out:
            typer.echo(json.dumps(st, indent=2, ensure_ascii=False))
            return
        if st.get("status") == "no_pending_batch":
            console.print("[green]No pending interrupted batch.[/green]")
            return
        conflicts = st.get("conflicts") or []
        console.print(
            f"[bold cyan]Pending batch:[/bold cyan] {rich_escape(str(st.get('operation_id') or ''))} · "
            f"completed={len(st.get('completed') or [])} · "
            f"remaining={len(st.get('remaining') or [])} · "
            f"conflicts={len(conflicts)}"
        )
        for c in conflicts:
            console.print(f"  [red]conflict[/red] {rich_escape(str(c.get('path') or c.get('kind')))}")
        return

    try:
        res = eng.recover_pending_batch()
    except ValueError as exc:
        st = eng.pending_batch_status()
        if json_out:
            typer.echo(json.dumps({"error": str(exc), "status": st}, indent=2, ensure_ascii=False))
        else:
            console.print(f"[bold red]Recovery blocked:[/bold red] {rich_escape(str(exc))}")
            for c in st.get("conflicts") or []:
                console.print(
                    f"  [red]conflict[/red] {rich_escape(str(c.get('path') or c.get('kind')))}"
                )
        raise typer.Exit(code=1) from exc

    if json_out:
        typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        return
    if res.get("status") == "no_pending_batch":
        console.print("[green]No pending interrupted batch.[/green]")
    else:
        console.print("[bold green]Recovered interrupted Knowledge Map batch cleanly.[/bold green]")


@app.command("doctor")
def doctor_cmd(
    project: Annotated[
        Path | None,
        typer.Option("--project", help="Optional physics project directory to inspect"),
    ] = None,
    role: Annotated[
        str,
        typer.Option("--role", help="Machine role: auto, laptop, or server"),
    ] = "auto",
    acpira_home: Annotated[
        Path | None,
        typer.Option("--acpira-home", help="Acpira home directory (default: ~/.acpira)"),
    ] = None,
    ssh_config: Annotated[
        Path | None,
        typer.Option("--ssh-config", help="SSH config path (default: ~/.ssh/config)"),
    ] = None,
    zotero_db: Annotated[
        Path | None,
        typer.Option("--zotero-db", help="Zotero SQLite DB path (default: ~/Zotero/zotero.sqlite)"),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit diagnostic checks as JSON"),
    ] = False,
) -> None:
    """Inspect local environment, CLIs, scientific tools, Zotero DB, Acpira plugins, and SSH aliases."""
    resolved_role = _parse_doctor_role_option(role)
    checks = run_doctor(
        project_dir=project,
        role=resolved_role,
        acpira_home=acpira_home,
        ssh_config_path=ssh_config,
        zotero_db_path=zotero_db,
    )
    if json_output:
        typer.echo(json.dumps([c.model_dump(mode="json") for c in checks], indent=2))
        return

    table = Table(title="lemmata Doctor")
    table.add_column("Category", style="cyan", no_wrap=True)
    table.add_column("Check", style="bold")
    table.add_column("Status", no_wrap=True)
    table.add_column("Detail")

    style_map = {
        "ok": "[bold green]OK[/bold green]",
        "warn": "[bold yellow]WARN[/bold yellow]",
        "missing": "[bold red]MISSING[/bold red]",
    }
    for chk in checks:
        table.add_row(
            rich_escape(chk.category),
            rich_escape(chk.name),
            style_map[chk.status],
            rich_escape(chk.detail),
        )

    console.print(table)


def _parse_log_sources(raw_sources: list[str] | None) -> set[str] | None:
    if not raw_sources:
        return None
    from lemmata_core.telemetry import VALID_SOURCES

    parsed: set[str] = set()
    for entry in raw_sources:
        for tok in entry.split(","):
            cleaned = tok.strip().lower()
            if not cleaned:
                continue
            if cleaned not in VALID_SOURCES:
                allowed = ", ".join(sorted(VALID_SOURCES))
                raise typer.BadParameter(
                    f"Unknown log source {cleaned!r}. Expected one of: {allowed}.",
                    param_hint="--source",
                )
            parsed.add(cleaned)
    return parsed or None


def _format_trace_detail(detail: object) -> str:
    if not isinstance(detail, dict) or not detail:
        return ""
    parts: list[str] = []
    for key, val in detail.items():
        if val in (None, "", [], {}):
            continue
        if isinstance(val, (dict, list)):
            rendered = json.dumps(val, separators=(",", ":"), ensure_ascii=False)
        else:
            rendered = str(val)
        if len(rendered) > 80:
            rendered = rendered[:77] + "..."
        parts.append(f"{key}={rendered}")
    joined = " ".join(parts)
    return joined[:160] + ("..." if len(joined) > 160 else "")


@app.command("logs")
def logs_cmd(
    tail: Annotated[
        int,
        typer.Option("--tail", "-n", min=1, help="Maximum number of trace events (and transcript entries) to show"),
    ] = 40,
    source: Annotated[
        list[str] | None,
        typer.Option(
            "--source",
            help="Filter by source (runtime, mcp, guard, curator); repeatable or comma-separated",
        ),
    ] = None,
    workspace: Annotated[
        str | None,
        typer.Option("--workspace", "-w", help="Filter by workspace path or substring"),
    ] = None,
    session: Annotated[
        str | None,
        typer.Option("--session", help="Filter traces by session ID prefix and inspect its Acpira transcript"),
    ] = None,
    since: Annotated[
        str | None,
        typer.Option("--since", help="Only include traces newer than this duration (e.g. 30m, 2h, 7d)"),
    ] = None,
    errors_only: Annotated[
        bool,
        typer.Option("--errors-only", help="Show only error and denied trace events"),
    ] = False,
    acpira: Annotated[
        bool,
        typer.Option("--acpira", help="Also include Acpira plugin state.json, engine.log tail, and recent sessions"),
    ] = False,
    acpira_home: Annotated[
        Path,
        typer.Option("--acpira-home", help="Acpira home directory (default: ~/.acpira)"),
    ] = Path("~/.acpira"),
    log_dir: Annotated[
        Path | None,
        typer.Option("--log-dir", help="Override Lemmata trace directory"),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit merged diagnostics as JSON"),
    ] = False,
) -> None:
    """Inspect Lemmata runtime, MCP, guard, and curator traces alongside Acpira diagnostics."""
    parsed_sources = _parse_log_sources(source)
    try:
        report = build_logs_report(
            log_dir=log_dir,
            acpira_home=acpira_home,
            sources=parsed_sources,
            workspace=workspace,
            session=session,
            errors_only=errors_only,
            since=since,
            tail=tail,
            include_acpira=acpira,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--since") from exc

    if json_output:
        typer.echo(json.dumps(report, indent=2, ensure_ascii=False))
        return

    log_dir_str = report.get("log_dir") or "(disabled)"
    traces = report.get("traces") or []
    console.print(
        f"[bold cyan]lemmata logs[/bold cyan] · dir=[dim]{rich_escape(str(log_dir_str))}[/dim] · "
        f"traces=[bold]{len(traces)}[/bold]"
    )

    if traces:
        outcome_style = {
            "ok": "[green]ok[/green]",
            "error": "[bold red]error[/bold red]",
            "denied": "[bold yellow]denied[/bold yellow]",
            "skipped": "[dim]skipped[/dim]",
        }
        tbl = Table(title="Lemmata Traces")
        tbl.add_column("Time (UTC)", style="dim", no_wrap=True)
        tbl.add_column("Source", style="cyan", no_wrap=True)
        tbl.add_column("Event", style="bold")
        tbl.add_column("Outcome", no_wrap=True)
        tbl.add_column("ms", justify="right", no_wrap=True)
        tbl.add_column("Detail")
        for rec in traces:
            ts_str = str(rec.get("ts") or "")
            short_ts = ts_str[11:23] if len(ts_str) >= 23 else ts_str
            out_raw = str(rec.get("outcome") or "")
            dur = rec.get("duration_ms")
            dur_str = f"{dur:.1f}" if isinstance(dur, (int, float)) else "-"
            tbl.add_row(
                rich_escape(short_ts),
                rich_escape(str(rec.get("source") or "")),
                rich_escape(str(rec.get("event") or "")),
                outcome_style.get(out_raw, rich_escape(out_raw)),
                dur_str,
                rich_escape(_format_trace_detail(rec.get("detail"))),
            )
        console.print(tbl)
    else:
        console.print("  [dim]No matching Lemmata trace events found.[/dim]")

    acpira_data = report.get("acpira")
    if isinstance(acpira_data, dict):
        pstatus = acpira_data.get("plugin_status")
        if isinstance(pstatus, dict):
            if not pstatus.get("state_present"):
                console.print(
                    f"\n[bold]Acpira Plugin State:[/bold] [dim]state.json not found in {rich_escape(str(acpira_data.get('home') or ''))}[/dim]"
                )
            else:
                enabled_badge = "[green]enabled[/green]" if pstatus.get("enabled") else "[yellow]not enabled[/yellow]"
                prop_badge = " · [yellow]proposal pending[/yellow]" if pstatus.get("proposed") else ""
                enabled_plugins = ", ".join(pstatus.get("enabled_plugins") or []) or "none"
                console.print(
                    f"\n[bold]Acpira Plugin State:[/bold] lemmata={enabled_badge}{prop_badge} "
                    f"(enabled: {rich_escape(enabled_plugins)})"
                )

        sessions = acpira_data.get("sessions")
        if isinstance(sessions, list) and sessions:
            stbl = Table(title="Recent Acpira Sessions")
            stbl.add_column("ID", style="cyan", no_wrap=True)
            stbl.add_column("Agent", no_wrap=True)
            stbl.add_column("Updated", style="dim", no_wrap=True)
            stbl.add_column("Items", justify="right", no_wrap=True)
            stbl.add_column("Title / Workspace")
            for sess_item in sessions:
                title = str(sess_item.get("title") or "").strip()
                cwd = str(sess_item.get("cwd") or "").strip()
                label = f"{title} ({cwd})" if title and cwd else (title or cwd or "-")
                stbl.add_row(
                    rich_escape(str(sess_item.get("id") or "")[:12]),
                    rich_escape(str(sess_item.get("agent") or "-")),
                    rich_escape(str(sess_item.get("updated_at") or "")[:19]),
                    str(sess_item.get("item_count", 0)),
                    rich_escape(label),
                )
            console.print(stbl)

        transcript = acpira_data.get("session_transcript")
        if isinstance(transcript, dict):
            smeta = transcript.get("session") or {}
            ttbl = Table(
                title=f"Session Transcript ({smeta.get('id', '')[:12]} · {smeta.get('title') or smeta.get('cwd') or ''})"
            )
            ttbl.add_column("T", justify="right", style="dim", no_wrap=True)
            ttbl.add_column("B", justify="right", style="dim", no_wrap=True)
            ttbl.add_column("Kind", style="cyan", no_wrap=True)
            ttbl.add_column("Summary")
            for entry in transcript.get("entries") or []:
                parts: list[str] = []
                if entry.get("verb"):
                    parts.append(str(entry["verb"]))
                if entry.get("target"):
                    parts.append(str(entry["target"]))
                if entry.get("text_preview"):
                    parts.append(str(entry["text_preview"]))
                if not parts and entry.get("usage"):
                    parts.append(f"usage={json.dumps(entry['usage'], separators=(',', ':'))}")
                ttbl.add_row(
                    str(entry.get("turn", "")),
                    str(entry.get("block", "")),
                    rich_escape(str(entry.get("kind") or "")),
                    rich_escape(" · ".join(parts) or "-"),
                )
            console.print(ttbl)

        engine_lines = acpira_data.get("engine_log")
        if isinstance(engine_lines, list) and engine_lines:
            console.print(f"\n[bold]Acpira engine.log (last {len(engine_lines)} lines):[/bold]")
            for line in engine_lines:
                console.print(f"  [dim]{rich_escape(str(line))}[/dim]")


@app.command("install-plugins")
def install_plugins_cmd(
    acpira_home: Annotated[
        Path,
        typer.Option("--acpira-home", help="Acpira home directory (default: ~/.acpira)"),
    ] = Path("~/.acpira"),
    plugins_dir: Annotated[
        Path | None,
        typer.Option("--plugins-dir", help="Override source plugins directory"),
    ] = None,
    venv_bin: Annotated[
        Path | None,
        typer.Option("--venv-bin", help="Override .venv/bin directory for resolving MCP executables"),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force/--no-force", help="Overwrite existing installed plugin copies"),
    ] = True,
    prune: Annotated[
        bool,
        typer.Option("--prune", help="Remove obsolete legacy v1 phys-* plugin folders from ~/.acpira/plugins"),
    ] = False,
) -> None:
    """Copy (never symlink) Acpira schema-1 plugins with resolved `.venv` paths."""
    records = install_acpira_plugins(
        acpira_home=acpira_home,
        plugins_dir=plugins_dir,
        venv_bin=venv_bin,
        force=force,
        prune=prune,
    )
    table = Table(title="Installed Acpira Plugins (Zero Symlinks)")
    table.add_column("Plugin ID", style="cyan")
    table.add_column("Version")
    table.add_column("Files", justify="right")
    table.add_column("Destination")
    table.add_column("Resolved MCP Servers")

    for rec in records:
        mcps = ", ".join(rec.resolved_mcp_commands.keys()) or "-"
        table.add_row(
            rec.plugin_id,
            rec.version,
            str(rec.files_copied),
            rec.dest_dir,
            mcps,
        )
    console.print(table)


def build_h5serve_command(
    root_dir: Path, *, host: str = "127.0.0.1", port: int = 8888
) -> list[str]:
    """Build the command line for launching `h5grove` safely bound to loopback by default."""
    script_path = find_lemmata_root() / "scripts" / "h5grove_server.py"
    if script_path.is_file():
        if all(
            importlib.util.find_spec(mod) is not None
            for mod in ("h5grove", "fastapi", "uvicorn")
        ):
            return [
                sys.executable,
                str(script_path),
                str(root_dir),
                "--host",
                host,
                "--port",
                str(port),
            ]
        uv_bin = shutil.which("uv")
        if uv_bin:
            return [
                uv_bin,
                "run",
                "--no-project",
                "--with",
                "h5grove[fastapi]",
                "--with",
                "uvicorn",
                "python",
                str(script_path),
                str(root_dir),
                "--host",
                host,
                "--port",
                str(port),
            ]

    cli = shutil.which("h5grove_server")
    if cli:
        return [
            cli,
            "--base-dir",
            str(root_dir),
            "--host",
            host,
            "--port",
            str(port),
        ]
    return [
        sys.executable,
        "-m",
        "h5grove",
        "--base-dir",
        str(root_dir),
        "--host",
        host,
        "--port",
        str(port),
    ]


@app.command("h5serve")
def h5serve_cmd(
    root_dir: Annotated[
        Path,
        typer.Argument(help="Root directory of HDF5 files to expose via h5grove slice server"),
    ],
    host: Annotated[
        str,
        typer.Option("--host", help="Bind address (defaults safely to 127.0.0.1 loopback)"),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option("--port", min=1, max=65535, help="HTTP port for h5grove"),
    ] = 8888,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Print the resolved h5grove command without launching"),
    ] = False,
) -> None:
    """Launch `h5grove` HTTP HDF5 slice server safely bound to loopback by default."""
    resolved_root = root_dir.expanduser().resolve()
    if not resolved_root.is_dir():
        console.print(f"[bold red]Root directory does not exist:[/bold red] {resolved_root}")
        raise typer.Exit(code=2)

    if host not in {"127.0.0.1", "localhost", "::1"}:
        console.print(
            f"[bold yellow]Warning:[/bold yellow] binding h5grove to non-loopback host '{host}'. "
            "Prefer 127.0.0.1 with SSH port forwarding."
        )

    cmd = build_h5serve_command(resolved_root, host=host, port=port)
    if dry_run:
        typer.echo(shlex.join(cmd))
        return

    script_ready = (find_lemmata_root() / "scripts" / "h5grove_server.py").is_file() and (
        bool(shutil.which("uv"))
        or all(
            importlib.util.find_spec(mod) is not None
            for mod in ("h5grove", "fastapi", "uvicorn")
        )
    )
    if (
        not script_ready
        and not shutil.which("h5grove_server")
        and importlib.util.find_spec("h5grove") is None
    ):
        console.print(
            "[bold red]h5grove is not installed.[/bold red] "
            'Install with `uv pip install "h5grove[fastapi]" uvicorn` (or ensure `uv` is installed) and retry.'
        )
        raise typer.Exit(code=1)

    console.print(
        f"[bold green]Launching h5grove:[/bold green] http://{host}:{port} serving {resolved_root}"
    )
    proc = subprocess.run(cmd, check=False)
    raise typer.Exit(code=proc.returncode)


@app.command("view")
def view_cmd(
    workspace: Annotated[
        Path,
        typer.Argument(help="Physics project directory to open in Lemmata Workbench"),
    ] = Path("."),
    host: Annotated[
        str,
        typer.Option("--host", help="Bind address (defaults safely to 127.0.0.1 loopback)"),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option("--port", min=1, max=65535, help="HTTP port for standalone Lemmata Workbench"),
    ] = 8765,
    tab: Annotated[
        str,
        typer.Option("--tab", help="Initial tab: knowledge or compute"),
    ] = "knowledge",
    open_browser: Annotated[
        bool,
        typer.Option("--open/--no-open", help="Open the Lemmata Workbench URL in your default browser"),
    ] = True,
    allow_remote: Annotated[
        bool,
        typer.Option(
            "--allow-remote",
            help="Explicitly allow binding to a non-loopback host (unsafe on untrusted networks)",
        ),
    ] = False,
) -> None:
    """Launch the standalone Lemmata Workbench (Knowledge Map + Compute & Data) in your browser."""
    import webbrowser

    from lemmata_cli.view_server import create_view_server

    resolved_ws = workspace.expanduser().resolve()
    if not resolved_ws.is_dir():
        console.print(f"[bold red]Workspace directory not found:[/bold red] {resolved_ws}")
        raise typer.Exit(code=2)

    try:
        server = create_view_server(resolved_ws, host=host, port=port, allow_remote=allow_remote)
    except ValueError as exc:
        console.print(f"[bold red]{exc}[/bold red]")
        raise typer.Exit(code=2) from exc
    url = f"http://{host}:{port}/?tab={tab}"
    console.print(f"[bold green]Lemmata Workbench running:[/bold green] {url}")
    console.print(f"  Workspace: [cyan]{resolved_ws}[/cyan]  (Ctrl+C to stop)")
    if open_browser:
        if _is_headless_session():
            console.print(
                f"  [dim]Headless/SSH session detected; open {url} locally or forward port {port} via `ssh -N -L {port}:127.0.0.1:{port} <host>`.[/dim]"
            )
        else:
            webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped Lemmata Workbench server.[/dim]")
    finally:
        server.server_close()


@app.command("status")
def status_cmd(
    project: Annotated[
        Path | None,
        typer.Option("--project", help="Optional physics project directory to include"),
    ] = None,
    role: Annotated[
        str,
        typer.Option("--role", help="Machine role: auto, laptop, or server"),
    ] = "auto",
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Show every OK diagnostic check in addition to alerts"),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit unified status as JSON"),
    ] = False,
) -> None:
    """Unified view combining local environment health, Upstream Repo Radar alerts, and tracked shims."""
    resolved_role = _parse_doctor_role_option(role)
    report = build_status_report(project_dir=project, role=resolved_role)
    if json_output:
        typer.echo(report.model_dump_json(indent=2))
        return

    console.print(
        f"[bold cyan]lemmata v{rich_escape(report.lemmata_version)}[/bold cyan] ({rich_escape(report.os_name)}) — "
        f"[green]{report.ok_count} OK[/green] · "
        f"[yellow]{report.warn_count} warn[/yellow] · "
        f"[red]{report.missing_count} missing[/red]"
    )

    shown_checks = report.checks if verbose else [c for c in report.checks if c.status != "ok"]
    if shown_checks:
        tbl = Table(title="Local Health" + (" (All Checks)" if verbose else " (Actionable Items)"))
        tbl.add_column("Category", style="cyan", no_wrap=True)
        tbl.add_column("Check", style="bold")
        tbl.add_column("Status", no_wrap=True)
        tbl.add_column("Detail")
        style_map = {
            "ok": "[bold green]OK[/bold green]",
            "warn": "[bold yellow]WARN[/bold yellow]",
            "missing": "[bold red]MISSING[/bold red]",
        }
        for chk in shown_checks:
            tbl.add_row(
                rich_escape(chk.category),
                rich_escape(chk.name),
                style_map[chk.status],
                rich_escape(chk.detail),
            )
        console.print(tbl)
    else:
        console.print("  [green]All local checks are healthy.[/green] (Use `--verbose` to list all rows.)")

    if report.upstream_alerts:
        up_tbl = Table(
            title=f"Upstream Repo Radar Alerts (scanned {report.upstream_generated_at or 'cached'})"
        )
        up_tbl.add_column("Repo", style="bold")
        up_tbl.add_column("Health", no_wrap=True)
        up_tbl.add_column("Detail")
        up_tbl.add_column("Swap Playbook")
        for alert in report.upstream_alerts:
            color = "red" if alert.health in {"archived", "license_changed"} else "yellow"
            up_tbl.add_row(
                rich_escape(alert.repo),
                f"[{color}]{rich_escape(alert.health)}[/{color}]",
                rich_escape(alert.detail),
                rich_escape(alert.swap_playbook or "-"),
            )
        console.print(up_tbl)
    elif report.upstream_generated_at:
        console.print(
            f"  [green]Upstream Radar clean[/green] (last scan: {report.upstream_generated_at})."
        )

    if report.tracked_issues:
        console.print("\n[bold]Tracked Upstream Issues (Retirable Shims):[/bold]")
        for issue in report.tracked_issues:
            flags = ", ".join(issue.shim_flags) if issue.shim_flags else "-"
            console.print(
                f"  • [cyan]{rich_escape(issue.repo)}#{issue.number}[/cyan] "
                f"({rich_escape(issue.status)}) — {rich_escape(issue.title)}\n"
                f"    Shims: [dim]{rich_escape(flags)}[/dim] · {rich_escape(issue.url)}"
            )


@app.command("install-vscode-extension")
def install_vscode_extension_cmd(
    version: Annotated[
        str | None,
        typer.Option("--version", help="Lemmata version to install (defaults to installed stack version)"),
    ] = None,
    vsix: Annotated[
        Path | None,
        typer.Option("--vsix", help="Explicit local path to a prebuilt lemmata-*.vsix package"),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", help="Reinstall even if the same version is already installed"),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON"),
    ] = False,
) -> None:
    """Install the Lemmata VS Code extension from a local .vsix, GitHub Release, or Marketplace."""
    res = install_lemmata_vscode_extension(version=version, vsix_path=vsix, force=force)
    if json_out:
        typer.echo(res.model_dump_json(indent=2))
        if not res.ok:
            raise typer.Exit(code=1)
        return
    if res.ok:
        console.print(
            f"[green]OK[/green] Installed Lemmata VS Code extension "
            f"(source={rich_escape(res.source)}): {rich_escape(res.detail)}"
        )
        return
    console.print(f"[red]FAILED[/red] ({rich_escape(res.source)}): {rich_escape(res.detail)}")
    raise typer.Exit(code=1)


@app.command("mcp-install")
def mcp_install_cmd(
    client: Annotated[
        str,
        typer.Option(
            "--client",
            help="Agent client to configure: auto, claude, cursor, antigravity, codex, opencode, or acpira",
        ),
    ] = "auto",
    scope: Annotated[
        str,
        typer.Option("--scope", help="Config scope where supported: user or project"),
    ] = "user",
    project: Annotated[
        Path | None,
        typer.Option("--project", "-p", help="Optional physics project root to bind via LEMMATA_PROJECT_ROOT"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Preview config changes without writing files"),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON"),
    ] = False,
) -> None:
    """Register `lemmata-mcp` automatically in installed agent clients."""
    resolved_client = _parse_client_option(client)
    assert resolved_client is not None
    resolved_scope = _parse_scope_option(scope)
    results = register_mcp_clients(
        resolved_client,
        scope=resolved_scope,
        project_dir=project,
        dry_run=dry_run,
    )
    if json_out:
        typer.echo(json.dumps([r.model_dump() for r in results], indent=2))
        if any(r.status == "error" for r in results):
            raise typer.Exit(code=1)
        return

    tbl = Table(title=f"lemmata mcp-install ({'DRY-RUN' if dry_run else 'APPLIED'} · scope={resolved_scope})")
    tbl.add_column("Client", style="bold")
    tbl.add_column("Status")
    tbl.add_column("Config", style="cyan")
    tbl.add_column("Detail")
    status_style = {
        "configured": "[green]OK[/green]",
        "planned": "[dim]planned[/dim]",
        "skipped": "[yellow]SKIP[/yellow]",
        "error": "[red]ERR[/red]",
    }
    next_steps: list[str] = []
    for rec in results:
        tbl.add_row(
            rich_escape(rec.client),
            status_style.get(rec.status, rich_escape(rec.status)),
            rich_escape(rec.config_path or "-"),
            rich_escape(rec.detail),
        )
        if rec.human_next_step and rec.human_next_step not in next_steps:
            next_steps.append(rec.human_next_step)
    console.print(tbl)
    if next_steps:
        console.print("\n[bold]Next steps (human action):[/bold]")
        for step in next_steps:
            console.print(f"  • {rich_escape(step)}")
    if any(r.status == "error" for r in results):
        raise typer.Exit(code=1)


@app.command("update")
def update_cmd(
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Execute the planned stack updates (default is dry-run preview)"),
    ] = False,
    role: Annotated[
        str,
        typer.Option("--role", help="Machine role: auto, laptop, or server"),
    ] = "auto",
    profile: Annotated[
        str,
        typer.Option("--profile", help="Component profile: core, vscode, acpira, or full"),
    ] = "full",
    client: Annotated[
        str | None,
        typer.Option("--client", help="Optional MCP client to wire: auto, claude, cursor, antigravity, codex, opencode, acpira"),
    ] = None,
    include_optional: Annotated[
        bool,
        typer.Option("--include-optional", help="Also install/upgrade optional tools such as calkit"),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON"),
    ] = False,
) -> None:
    """Preview (default) or apply (`--apply`) unified updates across workspace, uv tools, ACP adapters, and plugins."""
    resolved_role = _parse_role_option(role)
    resolved_profile = _parse_profile_option(profile)
    resolved_client = _parse_client_option(client)
    plan = run_lifecycle(
        mode="update",
        role=resolved_role,
        profile=resolved_profile,
        client=resolved_client,
        apply=apply,
        include_optional=include_optional,
    )
    if json_out:
        typer.echo(plan.model_dump_json(indent=2))
        if apply and any(not a.ok for a in plan.actions):
            raise typer.Exit(code=1)
        return

    title = (
        f"lemmata update ({'APPLIED' if apply else 'DRY-RUN PREVIEW'} · "
        f"role={plan.role} · profile={plan.profile})"
    )
    tbl = Table(title=title)
    tbl.add_column("Step", style="bold")
    tbl.add_column("Command", style="cyan")
    tbl.add_column("Result")
    for act in plan.actions:
        cmd_str = shlex.join(act.command)
        if not apply:
            res_str = "[dim]preview[/dim]"
        elif act.ok:
            res_str = "[green]OK[/green]"
        else:
            res_str = f"[red]FAILED[/red] {rich_escape(act.output[:80])}"
        tbl.add_row(rich_escape(act.step), rich_escape(cmd_str), res_str)
    console.print(tbl)

    if plan.upstream_alerts:
        console.print("\n[bold yellow]Upstream Repo Alerts & Swap Playbooks:[/bold yellow]")
        for alert in plan.upstream_alerts:
            pb = f" → playbook: {alert.swap_playbook}" if alert.swap_playbook else ""
            console.print(
                f"  • {rich_escape(alert.repo)} ({rich_escape(alert.health)}): "
                f"{rich_escape(alert.detail)}{rich_escape(pb)}"
            )

    if plan.human_next_steps and apply:
        console.print("\n[bold]Next steps (human action):[/bold]")
        for step in plan.human_next_steps:
            console.print(f"  • {rich_escape(step)}")

    if not apply:
        console.print("\n[dim]Re-run with `lemmata update --apply` to execute these steps.[/dim]")
    elif any(not a.ok for a in plan.actions):
        raise typer.Exit(code=1)


@app.command("setup")
def setup_cmd(
    role: Annotated[
        str,
        typer.Option("--role", help="Target machine role: auto, laptop (macOS + VS Code), or server (Ubuntu Linux headless)"),
    ] = "auto",
    profile: Annotated[
        str,
        typer.Option("--profile", help="Component profile: core, vscode, acpira, or full"),
    ] = "full",
    client: Annotated[
        str | None,
        typer.Option("--client", help="Optional MCP client to wire: auto, claude, cursor, antigravity, codex, opencode, acpira"),
    ] = None,
    client_scope: Annotated[
        str,
        typer.Option("--client-scope", help="MCP client config scope when --client is set: user or project"),
    ] = "user",
    project: Annotated[
        Path | None,
        typer.Option("--project", "-p", help="Optional physics project root to bind when registering --client"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Print the setup plan without modifying the machine"),
    ] = False,
    include_optional: Annotated[
        bool,
        typer.Option("--include-optional", help="Also install optional tools such as calkit"),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON"),
    ] = False,
) -> None:
    """Portable machine bootstrapper driven by `stack.yaml` for laptops and headless servers."""
    resolved_role = _parse_role_option(role)
    resolved_profile = _parse_profile_option(profile)
    resolved_client = _parse_client_option(client)
    resolved_scope = _parse_scope_option(client_scope)
    plan = run_lifecycle(
        mode="setup",
        role=resolved_role,
        profile=resolved_profile,
        client=resolved_client,
        client_scope=resolved_scope,
        project_dir=project,
        apply=not dry_run,
        include_optional=include_optional,
    )
    if json_out:
        typer.echo(plan.model_dump_json(indent=2))
        if not dry_run and any(not a.ok for a in plan.actions):
            raise typer.Exit(code=1)
        return

    tbl = Table(
        title=(
            f"lemmata setup ({'DRY-RUN' if dry_run else 'APPLIED'} · "
            f"role={plan.role} · profile={plan.profile} · os={plan.os_name} · source={plan.install_source})"
        )
    )
    tbl.add_column("Step", style="bold")
    tbl.add_column("Command", style="cyan")
    tbl.add_column("Status")
    for act in plan.actions:
        status_str = (
            "[dim]planned[/dim]"
            if dry_run
            else ("[green]OK[/green]" if act.ok else f"[red]ERR[/red] {rich_escape(act.output[:80])}")
        )
        tbl.add_row(rich_escape(act.step), rich_escape(shlex.join(act.command)), status_str)
    console.print(tbl)
    if plan.human_next_steps:
        console.print("\n[bold]Next steps (human action):[/bold]")
        for step in plan.human_next_steps:
            console.print(f"  • {rich_escape(step)}")
    if not dry_run and any(not a.ok for a in plan.actions):
        raise typer.Exit(code=1)


@app.command("frontier")
def frontier_cmd(
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Physics project directory"),
    ] = Path("."),
    lens: Annotated[
        str | None,
        typer.Option("--lens", help="Optional lens ID under lemmata/lenses/"),
    ] = None,
    max_explore: Annotated[
        int,
        typer.Option("--max-explore", help="Maximum exploratory signals to show"),
    ] = 5,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON"),
    ] = False,
) -> None:
    """Compute the deterministic verify and explore research frontier from canonical knowledge files."""
    from lemmata_kg import compute_research_frontier

    try:
        front = compute_research_frontier(
            workspace, lens_id=lens, max_explore=max_explore
        )
    except KeyError as exc:
        console.print(f"[red]{rich_escape(str(exc))}[/red]")
        raise typer.Exit(code=1) from exc

    if json_out:
        typer.echo(front.model_dump_json(indent=2))
        return

    status_badge = "[green]READY[/green]" if front.lens_ready else "[yellow]OPEN[/yellow]"
    console.print(
        f"Research frontier · lens={rich_escape(front.lens_id)} · "
        f"event_seq={front.event_seq} · status={status_badge}"
    )

    if front.verify_queue:
        vtbl = Table(title="Verify queue")
        vtbl.add_column("ID", style="bold")
        vtbl.add_column("Reason")
        vtbl.add_column("Blast", justify="right")
        vtbl.add_column("Title")
        for item in front.verify_queue:
            vtbl.add_row(
                rich_escape(item.claim_id),
                rich_escape(item.reason),
                str(item.blast_radius),
                rich_escape(item.title),
            )
        console.print(vtbl)

    if front.explore_queue:
        etbl = Table(title="Explore queue")
        etbl.add_column("ID", style="bold")
        etbl.add_column("Reason")
        etbl.add_column("Blast", justify="right")
        etbl.add_column("Title")
        for item in front.explore_queue:
            etbl.add_row(
                rich_escape(item.claim_id),
                rich_escape(item.reason),
                str(item.blast_radius),
                rich_escape(item.title),
            )
        console.print(etbl)

    if front.blocking_reasons:
        console.print("\n[bold yellow]Lens blockers:[/bold yellow]")
        for reason in front.blocking_reasons:
            console.print(f"  - {rich_escape(reason)}")


def _parse_loop_mode(raw: str) -> Literal["step", "supervised", "autonomous"]:
    if raw == "step":
        return "step"
    if raw == "supervised":
        return "supervised"
    if raw == "autonomous":
        return "autonomous"
    raise ValueError(f"Invalid mode {raw!r}; expected one of: step, supervised, autonomous")


def _parse_loop_intent(raw: str) -> Literal["auto", "verify_lens", "explore_question"]:
    if raw == "auto":
        return "auto"
    if raw == "verify_lens":
        return "verify_lens"
    if raw == "explore_question":
        return "explore_question"
    raise ValueError(f"Invalid intent {raw!r}; expected one of: auto, verify_lens, explore_question")


def _parse_agent_backend(raw: str) -> Literal["claude", "codex"]:
    if raw == "claude":
        return "claude"
    if raw == "codex":
        return "codex"
    raise ValueError(f"Invalid backend {raw!r}; expected one of: claude, codex")


def _parse_presenter_backend(raw: str) -> Literal["claude", "codex", "agy"]:
    cleaned = raw.strip().lower()
    if cleaned == "claude":
        return "claude"
    if cleaned == "codex":
        return "codex"
    if cleaned in {"agy", "antigravity"}:
        return "agy"
    raise ValueError(f"Invalid backend {raw!r}; expected one of: claude, codex, agy")


@app.command()
def step(
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Physics project directory"),
    ] = Path("."),
    intent: Annotated[
        str,
        typer.Option("--intent", help="Cycle intent: auto, verify_lens, or explore_question"),
    ] = "auto",
    lens: Annotated[
        str | None,
        typer.Option("--lens", help="Optional lens ID under lemmata/lenses/"),
    ] = None,
    target: Annotated[
        str | None,
        typer.Option("--target", help="Optional explicit claim or question ID"),
    ] = None,
    backend: Annotated[
        str,
        typer.Option("--backend", help="Agent CLI backend: claude or codex"),
    ] = "claude",
    model: Annotated[
        str,
        typer.Option("--model", help="Model name for the worker CLI"),
    ] = "sonnet",
    max_wall_seconds: Annotated[
        float | None, typer.Option("--max-wall-seconds", help="Task-selected local supervisor budget in seconds"),
    ] = None,
    max_cluster_jobs: Annotated[
        int | None, typer.Option("--max-cluster-jobs", help="Task-selected Lemmata-managed concurrent job budget"),
    ] = None,
    cycle_timeout_seconds: Annotated[
        float | None, typer.Option("--cycle-timeout-seconds", help="Task-selected local cycle budget in seconds"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show the selected frontier target without spawning an agent"),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON"),
    ] = False,
) -> None:
    """Run one scoped research cycle from canonical frontier state."""
    from lemmata_core import LoopConfig
    from lemmata_kg import run_single_cycle

    try:
        cfg = LoopConfig(
            mode="step",
            intent=_parse_loop_intent(intent),
            target_lens=lens,
            target_id=target,
            backend=_parse_agent_backend(backend),
            model=model,
            max_cycles=1,
            max_wall_seconds=max_wall_seconds,
            cycle_timeout_seconds=cycle_timeout_seconds,
            max_cluster_jobs=max_cluster_jobs,
            dry_run=dry_run,
        )
        outcome = run_single_cycle(workspace, cfg)
    except (KeyError, ValueError) as exc:
        console.print(f"[red]{rich_escape(str(exc))}[/red]")
        raise typer.Exit(code=1) from exc

    if json_out:
        typer.echo(outcome.model_dump_json(indent=2))
        raise typer.Exit(code=1 if outcome.failure_reason else 0)

    console.print(
        f"Cycle {outcome.cycle_index} · target={rich_escape(str(outcome.target_id))} · "
        f"queue={outcome.queue} · verdict={outcome.verifier_verdict} · commit={outcome.commit_action}"
    )
    if outcome.brief_path:
        console.print(f"Physics brief: {rich_escape(outcome.brief_path)}")
    if outcome.worker_summary:
        console.print(rich_escape(outcome.worker_summary))
    if outcome.failure_reason:
        raise typer.Exit(code=1)


@app.command()
def run(
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Physics project directory"),
    ] = Path("."),
    mode: Annotated[
        str,
        typer.Option("--mode", help="Execution mode: step, supervised, or autonomous"),
    ] = "supervised",
    intent: Annotated[
        str,
        typer.Option("--intent", help="Run intent: auto (step/supervised only), verify_lens, or explore_question"),
    ] = "auto",
    lens: Annotated[
        str | None,
        typer.Option("--lens", help="Optional lens ID under lemmata/lenses/"),
    ] = None,
    target: Annotated[
        str | None,
        typer.Option("--target", help="Optional explicit claim or question ID"),
    ] = None,
    backend: Annotated[
        str,
        typer.Option("--backend", help="Agent CLI backend: claude or codex"),
    ] = "claude",
    model: Annotated[
        str,
        typer.Option("--model", help="Model name for the worker CLI"),
    ] = "sonnet",
    max_cycles: Annotated[
        int,
        typer.Option("--max-cycles", help="Hard cap on cycles"),
    ] = 5,
    max_probe_steps: Annotated[
        int,
        typer.Option("--max-probe-steps", help="Hard cap on exploratory probe steps"),
    ] = 3,
    max_wall_seconds: Annotated[
        float | None,
        typer.Option("--max-wall-seconds", help="Task-selected local supervisor budget in seconds"),
    ] = None,
    max_consecutive_failures: Annotated[
        int,
        typer.Option("--max-consecutive-failures", help="Hard cap on consecutive failed cycles"),
    ] = 2,
    max_cluster_jobs: Annotated[
        int | None,
        typer.Option("--max-cluster-jobs", help="Task-selected Lemmata-managed concurrent job budget"),
    ] = None,
    cycle_timeout_seconds: Annotated[
        float | None, typer.Option("--cycle-timeout-seconds", help="Task-selected local cycle budget in seconds"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Plan the first cycle without spawning an agent"),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON"),
    ] = False,
) -> None:
    """Run bounded idempotent research cycles in supervised or autonomous mode."""
    from lemmata_core import LoopConfig
    from lemmata_kg import run_research_loop

    try:
        cfg = LoopConfig(
            mode=_parse_loop_mode(mode),
            intent=_parse_loop_intent(intent),
            target_lens=lens,
            target_id=target,
            backend=_parse_agent_backend(backend),
            model=model,
            max_cycles=max_cycles,
            max_probe_steps=max_probe_steps,
            max_wall_seconds=max_wall_seconds,
            cycle_timeout_seconds=cycle_timeout_seconds,
            max_consecutive_failures=max_consecutive_failures,
            max_cluster_jobs=max_cluster_jobs,
            dry_run=dry_run,
        )
        outcomes = run_research_loop(workspace, cfg)
    except (KeyError, ValueError) as exc:
        console.print(f"[red]{rich_escape(str(exc))}[/red]")
        raise typer.Exit(code=1) from exc

    if json_out:
        typer.echo(json.dumps([o.model_dump(mode="json") for o in outcomes], indent=2))
        raise typer.Exit(code=1 if any(o.failure_reason for o in outcomes) else 0)

    tbl = Table(title=f"Research loop ({mode} / {intent})")
    tbl.add_column("#", justify="right")
    tbl.add_column("Target")
    tbl.add_column("Queue")
    tbl.add_column("Verdict")
    tbl.add_column("Commit")
    tbl.add_column("Stop")
    for out in outcomes:
        tbl.add_row(
            str(out.cycle_index),
            rich_escape(str(out.target_id or "-")),
            out.queue,
            out.verifier_verdict,
            out.commit_action,
            rich_escape(str(out.stop_reason or "")),
        )
    console.print(tbl)
    if any(o.failure_reason for o in outcomes):
        raise typer.Exit(code=1)


class _RawArgsCommand(TyperCommand):
    """Forward raw CLI tokens verbatim (including `--` and `-h/--help`) to argparse backends."""

    def parse_args(self, ctx: Any, args: list[str]) -> list[str]:
        ctx.args = list(args)
        return []


@app.command("curate")
def curate_cmd(
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Workspace root directory."),
    ] = Path("."),
    detach: Annotated[
        bool,
        typer.Option(
            "--async",
            "--detach",
            help="Spawn a non-blocking single-flight debounced background curation worker and exit immediately.",
        ),
    ] = False,
    wait_debounce: Annotated[
        bool,
        typer.Option(
            "--wait-debounce",
            hidden=True,
            help="Wait for the cross-process debounce deadline before running curation.",
        ),
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Run Stage-B extraction even when Stage-A detects no newly changed evidence.",
        ),
    ] = False,
    backend: Annotated[
        str | None,
        typer.Option(
            "--backend",
            help="Override curator backend (auto|acpira|agy_cli|claude_cli|codex_cli|off).",
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", help="Override curator Stage-B model."),
    ] = None,
    timeout: Annotated[
        float | None,
        typer.Option("--timeout", help="Override curator Stage-B timeout in seconds."),
    ] = None,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON output."),
    ] = False,
) -> None:
    """Run incremental Background Knowledge Curation (Graph & Prose Mode) from Lab Notes, runs, and receipts."""
    from lemmata_kg import run_debounced_curation_worker, trigger_async_curation

    ws = workspace.expanduser().resolve()
    if timeout is not None and timeout <= 0:
        raise typer.BadParameter("Expected --timeout to be a positive number of seconds.")
    if backend is not None and backend not in {"auto", "acpira", "agy_cli", "claude_cli", "codex_cli", "off"}:
        raise typer.BadParameter(
            "Expected --backend in {auto, acpira, agy_cli, claude_cli, codex_cli, off}."
        )
    if detach:
        if any(opt is not None for opt in (backend, model, timeout)) or force:
            typer.echo(
                "Warning: --backend, --model, --timeout, and --force are ignored with --async/--detach.",
                err=True,
            )
        scheduled = trigger_async_curation(ws, reason="cli", allow_in_tests=True)
        payload = {"workspace": str(ws), "scheduled": scheduled}
        if json_out:
            typer.echo(json.dumps(payload, indent=2))
        else:
            typer.echo(
                f"Background curation scheduled for {ws}"
                if scheduled
                else f"Background curation skipped for {ws}"
            )
        raise typer.Exit(code=0)

    report = run_debounced_curation_worker(
        ws,
        force=force,
        wait_debounce=wait_debounce,
        backend=backend,
        model=model,
        timeout_seconds=timeout,
    )
    if report is None:
        payload = {"workspace": str(ws), "skipped": True, "skip_reason": "locked_or_uninitialized"}
        if json_out:
            typer.echo(json.dumps(payload, indent=2))
        else:
            typer.echo("Curation skipped (uninitialized workspace or another worker is active).")
        raise typer.Exit(code=0)

    if json_out:
        typer.echo(json.dumps(report.model_dump(mode="json"), indent=2))
    elif report.skipped:
        typer.echo(f"Curation skipped ({report.skip_reason or 'no_substantive_evidence'}).")
        for warn in report.warnings:
            typer.echo(f"Warning: {warn}", err=True)
    else:
        typer.echo(
            f"Curated ({report.backend_used}): "
            f"+{len(report.created_claims)} claims, "
            f"~{len(report.updated_claims)} updated, "
            f"+{report.created_edges}/-{report.removed_edges} edges, "
            f"{len(report.proposals_created)} proposals."
        )
        for warn in report.warnings:
            typer.echo(f"Warning: {warn}", err=True)


@app.command("polish-figures")
def polish_figures_cmd(
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Workspace root directory."),
    ] = Path("."),
    study: Annotated[
        str | None,
        typer.Option("--study", help="Optional study name or run_id to scope figure polishing."),
    ] = None,
    claim: Annotated[
        str | None,
        typer.Option("--claim", help="Optional claim ID to scope figure polishing."),
    ] = None,
    mode: Annotated[
        str | None,
        typer.Option(
            "--mode",
            help="Override figure_polish_mode (off|on_lint|always; defaults to config.yaml).",
        ),
    ] = None,
    backend: Annotated[
        str,
        typer.Option("--backend", help="Agent backend for Visual-Polish Mode (claude|codex|agy)."),
    ] = "claude",
    model: Annotated[
        str | None,
        typer.Option("--model", help="Optional model override for Visual-Polish Mode."),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Inspect plot lints and targets without running an agent."),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON output."),
    ] = False,
) -> None:
    """Run Visual-Polish Mode (`Figure Presenter`) strictly via `--plot-only` against immutable saved data."""
    from lemmata_kg import run_figure_presenter

    eff_mode = None
    if mode is not None:
        cleaned_mode = mode.strip().lower()
        if cleaned_mode not in {"off", "on_lint", "always"}:
            raise typer.BadParameter("Expected --mode in {off, on_lint, always}.")
        eff_mode = cleaned_mode
    try:
        eff_backend = _parse_presenter_backend(backend)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    ws = workspace.expanduser().resolve()
    result = run_figure_presenter(
        ws,
        mode=eff_mode,  # type: ignore[arg-type]
        study_id=study,
        claim_id=claim,
        backend=eff_backend,
        model=model,
        dry_run=dry_run,
    )
    if json_out:
        typer.echo(json.dumps(result.model_dump(mode="json"), indent=2))
        if not result.immutability_ok:
            raise typer.Exit(code=2)
        if result.skip_reason == "permission_denied":
            raise typer.Exit(code=result.exit_code or 1)
    elif not result.immutability_ok:
        typer.echo(f"Data-immutability violation: {'; '.join(result.violations)}", err=True)
        raise typer.Exit(code=2)
    elif result.skip_reason == "permission_denied":
        typer.echo(
            f"Figure polish blocked (permission_denied): {result.summary}",
            err=True,
        )
        raise typer.Exit(code=result.exit_code or 1)
    elif not result.ran:
        typer.echo(
            f"Figure polish skipped ({result.skip_reason}; mode={result.mode}, "
            f"findings={len(result.findings_before)})."
        )
    else:
        typer.echo(
            f"Polished {len(result.target_figures)} figure(s) "
            f"(lint findings: {len(result.findings_before)} -> {len(result.findings_after)})."
        )


@app.command("note")
def note_cmd(
    slug: Annotated[str, typer.Argument(help="Lab Note filename slug under lemmata/notes/<slug>.md.")],
    title: Annotated[str, typer.Option("--title", help="Lab Note title.")],
    body: Annotated[
        str | None,
        typer.Option("--body", help="Markdown body text (use '-' to read from stdin)."),
    ] = None,
    body_file: Annotated[
        Path | None,
        typer.Option("--body-file", help="Path to a Markdown file supplying the Lab Note body."),
    ] = None,
    overwrite: Annotated[
        bool,
        typer.Option("--overwrite", help="Overwrite an existing Lab Note with the same slug."),
    ] = False,
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Workspace root directory."),
    ] = Path("."),
    no_curate: Annotated[
        bool,
        typer.Option("--no-curate", help="Skip triggering background milestone curation."),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON output."),
    ] = False,
) -> None:
    """Write a tracked Lab Note under `lemmata/notes/<slug>.md` and trigger async curation."""
    from lemmata_kg import trigger_async_curation, write_lab_note

    if body is not None and body_file is not None:
        raise typer.BadParameter("Specify either --body or --body-file, not both.")
    if body_file is not None:
        resolved_body_file = body_file.expanduser()
        if not resolved_body_file.is_file():
            typer.echo(f"Error: --body-file does not exist or is not a file: {body_file}", err=True)
            raise typer.Exit(code=1)
        try:
            note_body = resolved_body_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            typer.echo(f"Error: failed to read --body-file {body_file}: {exc}", err=True)
            raise typer.Exit(code=1) from exc
    elif body == "-":
        note_body = sys.stdin.read()
    elif body is not None:
        note_body = body
    else:
        raise typer.BadParameter("Provide --body (use '-' for stdin) or --body-file.")

    ws = workspace.expanduser().resolve()
    if not ws.is_dir():
        typer.echo(f"Error: workspace directory does not exist: {ws}", err=True)
        raise typer.Exit(code=1)
    try:
        written = write_lab_note(ws, slug=slug, title=title, body=note_body, overwrite=overwrite)
    except (ValueError, FileExistsError, OSError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    scheduled = False if no_curate else trigger_async_curation(ws, reason="lab_note")
    rel = written.relative_to(ws).as_posix()
    if json_out:
        typer.echo(json.dumps({"path": rel, "scheduled_curation": scheduled}, indent=2))
    else:
        typer.echo(f"Wrote Lab Note: {rel}" + (" (curation scheduled)" if scheduled else ""))


_REGIME_KV_KEY_RE = re.compile(r"[^\W\d][\w./:-]*")
_REGIME_INT_RE = re.compile(r"[+-]?\d+")
_REGIME_FLOAT_RE = re.compile(
    r"[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|[+-]?\d+[eE][+-]?\d+"
)


def _parse_backtrack_regime(raw: str | None) -> dict[str, Any]:
    if raw is None or not raw.strip():
        return {}
    raw_text = raw.strip()
    try:
        parsed_json = json.loads(raw_text)
    except json.JSONDecodeError:
        pass
    else:
        if isinstance(parsed_json, dict):
            return parsed_json
        return {"description": raw_text}

    parts = [p.strip() for p in re.split(r"[,;]", raw_text) if p.strip()]
    if parts:
        parsed_kv: dict[str, Any] = {}
        kv_ok = True
        for part in parts:
            if "=" not in part:
                kv_ok = False
                break
            k_raw, v_raw = part.split("=", 1)
            k = k_raw.strip()
            v = v_raw.strip()
            if (
                not _REGIME_KV_KEY_RE.fullmatch(k)
                or not v
                or v_raw.startswith("=")
                or v.startswith("=")
            ):
                kv_ok = False
                break
            if len(v) >= 2 and v[0] == v[-1] and v[0] in {'"', "'"}:
                parsed_kv[k] = v[1:-1]
                continue
            v_lower = v.lower()
            if v_lower == "true":
                parsed_kv[k] = True
            elif v_lower == "false":
                parsed_kv[k] = False
            elif _REGIME_INT_RE.fullmatch(v):
                parsed_kv[k] = int(v)
            elif _REGIME_FLOAT_RE.fullmatch(v):
                fval = float(v)
                parsed_kv[k] = fval if math.isfinite(fval) else v
            else:
                parsed_kv[k] = v
        if kv_ok and parsed_kv:
            return parsed_kv

    return {"description": raw_text}


@app.command("backtrack")
def backtrack_cmd(
    title: Annotated[str, typer.Option("--title", help="Short summary of the ruled-out approach.")],
    reason: Annotated[
        str,
        typer.Option("--reason", help="Why this model, regime, or approximation was ruled out."),
    ],
    entry_id: Annotated[
        str | None,
        typer.Option("--id", help="Optional entry ID (auto-assigned BT-NNN if omitted)."),
    ] = None,
    regime: Annotated[
        str | None,
        typer.Option(
            "--regime",
            help="Optional parameter regime as JSON object, comma/semicolon-separated key=value pairs, or plain text.",
        ),
    ] = None,
    hypothesis: Annotated[
        str,
        typer.Option("--hypothesis", help="Optional original hypothesis tested."),
    ] = "",
    evidence: Annotated[
        list[str] | None,
        typer.Option("--evidence", help="Evidence reference(s) such as run IDs or file paths (repeatable)."),
    ] = None,
    reconsider: Annotated[
        str,
        typer.Option(
            "--reconsider",
            "--reconsider-when",
            help="Optional condition for reconsidering this approach.",
        ),
    ] = "",
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Workspace root directory."),
    ] = Path("."),
    no_curate: Annotated[
        bool,
        typer.Option("--no-curate", help="Skip triggering background milestone curation."),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON output."),
    ] = False,
) -> None:
    """Append a structured negative result entry to `lemmata/BACKTRACKS.md`."""
    from lemmata_core import (
        BACKTRACKS_REL,
        LOCAL_STATE_DIR,
        BacktrackEntry,
        append_backtrack,
        file_lock,
        load_backtracks,
    )
    from lemmata_kg import trigger_async_curation

    clean_title = re.sub(r"\s+", " ", title).strip()
    clean_reason = reason.strip()
    if not clean_title:
        raise typer.BadParameter("--title must not be empty.", param_hint="--title")
    if not clean_reason:
        raise typer.BadParameter("--reason must not be empty.", param_hint="--reason")

    parsed_regime = _parse_backtrack_regime(regime)

    ws = workspace.expanduser().resolve()
    if not ws.is_dir():
        typer.echo(f"Error: workspace directory does not exist: {ws}", err=True)
        raise typer.Exit(code=1)
    bt_path = ws / BACKTRACKS_REL

    with file_lock(ws / LOCAL_STATE_DIR / "backtracks"):
        existing_ids: set[str] = set()
        max_num = 0
        try:
            for existing in load_backtracks(bt_path):
                existing_ids.add(existing.id.strip().lower())
                m = re.match(r"^BT-(\d+)$", existing.id.strip(), re.IGNORECASE)
                if m:
                    max_num = max(max_num, int(m.group(1)))
        except Exception:
            if bt_path.is_file():
                raw_bt = bt_path.read_text(encoding="utf-8", errors="ignore")
                for m_head in re.finditer(r"^##\s+\[([^\]]+)\]", raw_bt, re.MULTILINE):
                    eid = m_head.group(1).strip()
                    existing_ids.add(eid.lower())
                    m_num = re.match(r"^BT-(\d+)$", eid, re.IGNORECASE)
                    if m_num:
                        max_num = max(max_num, int(m_num.group(1)))
                for m_id in re.finditer(r"^\s*id:\s*['\"]?([^'\"\r\n]+)['\"]?\s*$", raw_bt, re.MULTILINE):
                    eid = m_id.group(1).strip()
                    existing_ids.add(eid.lower())
                    m_num = re.match(r"^BT-(\d+)$", eid, re.IGNORECASE)
                    if m_num:
                        max_num = max(max_num, int(m_num.group(1)))

        if entry_id is not None and entry_id.strip():
            safe_entry_id = entry_id.strip()
            if any(ch in safe_entry_id for ch in ("\n", "\r", "[", "]")) or re.search(r"\s", safe_entry_id):
                raise typer.BadParameter(
                    "--id must not contain whitespace, newlines, or brackets.",
                    param_hint="--id",
                )
            if safe_entry_id.lower() in existing_ids:
                typer.echo(f"Error: backtrack entry '{safe_entry_id}' already exists.", err=True)
                raise typer.Exit(code=1)
        else:
            safe_entry_id = f"BT-{max_num + 1:03d}"

        entry = BacktrackEntry(
            id=safe_entry_id,
            title=clean_title,
            regime=parsed_regime,
            hypothesis=hypothesis.strip(),
            reason_ruled_out=clean_reason,
            evidence_refs=[e.strip() for e in (evidence or []) if e.strip()],
            reconsider_when=reconsider.strip(),
        )
        append_backtrack(bt_path, entry)
    scheduled = False if no_curate else trigger_async_curation(ws, reason="backtrack")
    if json_out:
        typer.echo(
            json.dumps(
                {
                    "id": entry.id,
                    "path": BACKTRACKS_REL,
                    "scheduled_curation": scheduled,
                },
                indent=2,
            )
        )
    else:
        typer.echo(
            f"Appended backtrack [{entry.id}] to {BACKTRACKS_REL}"
            + (" (curation scheduled)" if scheduled else "")
        )


@app.command(
    "track",
    cls=_RawArgsCommand,
    add_help_option=False,
)
def track_cmd(ctx: typer.Context) -> None:
    """Wrap a simulation script with live progress tracking, artifact discovery, and RunCard logging."""
    from lemmata_runs.track_run import main as track_main

    raise typer.Exit(code=int(track_main(list(ctx.args))))


@hook_app.command(
    "before-prompt",
    cls=_RawArgsCommand,
    add_help_option=False,
)
def hook_before_prompt_cmd(ctx: typer.Context) -> None:
    """Run the Stage-0 beforePrompt backtracks and stale-claim preflight hook."""
    from lemmata_core.hooks.preflight_backtracks import main as hook_main

    raise typer.Exit(code=int(hook_main(list(ctx.args))))


@hook_app.command(
    "before-edit",
    cls=_RawArgsCommand,
    add_help_option=False,
)
def hook_before_edit_cmd(ctx: typer.Context) -> None:
    """Run the Stage-0 beforeEdit guard (binary/contracts guard + convention/NaN checks)."""
    from lemmata_core.hooks.before_edit import main as hook_main

    raise typer.Exit(code=int(hook_main(list(ctx.args))))


@hook_app.command(
    "after-turn",
    cls=_RawArgsCommand,
    add_help_option=False,
)
def hook_after_turn_cmd(ctx: typer.Context) -> None:
    """Run the Stage-0 afterTurn convention-drift checker and trigger non-blocking milestone curation."""
    from lemmata_core.hooks.check_conventions import main as hook_main

    code = int(hook_main(list(ctx.args)))
    if code == 0:
        with contextlib.suppress(Exception):
            from lemmata_kg import trigger_async_curation

            trigger_async_curation(Path.cwd(), reason="after_turn")
    raise typer.Exit(code=code)


@hook_app.command(
    "guard-binaries",
    cls=_RawArgsCommand,
    add_help_option=False,
)
def hook_guard_binaries_cmd(ctx: typer.Context) -> None:
    """Run the Stage-0 binary-deletion and read-only contracts guard."""
    from lemmata_core.hooks.guard_binaries import main as hook_main

    raise typer.Exit(code=int(hook_main(list(ctx.args))))


@hook_app.command(
    "check-conventions",
    cls=_RawArgsCommand,
    add_help_option=False,
)
def hook_check_conventions_cmd(ctx: typer.Context) -> None:
    """Run ASSERT_CONVENTION drift and JSON/CSV NaN/Inf checks."""
    from lemmata_core.hooks.check_conventions import main as hook_main

    raise typer.Exit(code=int(hook_main(list(ctx.args))))


if __name__ == "__main__":
    app()
