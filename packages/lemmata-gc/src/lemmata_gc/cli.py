"""Typer CLI (`lemmata-gc`) for reference-aware reversible cleanup and worktree checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from lemmata_gc.git_guard import check_worktree_safety
from lemmata_gc.sweeper import ReferenceAwareSweeper

app = typer.Typer(
    name="lemmata-gc",
    help="Reference-aware reversible workspace cleanup and gitignored-binary guard.",
    no_args_is_help=True,
)
console = Console()


def _format_bytes(n: int) -> str:
    val = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if val < 1024.0 or unit == "TiB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{n} B"


@app.command("plan")
def cmd_plan(
    paths: Annotated[list[Path], typer.Argument(help="Candidate files or directories to evaluate.")],
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help="Project workspace root.")
    ] = Path("."),
    protect_binaries: Annotated[
        bool,
        typer.Option(
            "--protect-binaries",
            help="Also block unreferenced gitignored scientific binaries.",
        ),
    ] = False,
    json_out: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Plan cleanup, partitioning candidates into eligible vs blocked and printing a confirmation token."""
    sweeper = ReferenceAwareSweeper(workspace.resolve())
    plan = sweeper.plan_cleanup(paths, protect_gitignored_binaries=protect_binaries)
    if json_out:
        typer.echo(plan.model_dump_json(indent=2))
        return

    table = Table(title=f"Cleanup Plan ({sweeper.workspace_root})")
    table.add_column("Status", style="bold")
    table.add_column("Path")
    table.add_column("Size", justify="right")
    table.add_column("Gitignored Binary")
    table.add_column("Reason")

    for c in plan.eligible:
        table.add_row(
            "[green]ELIGIBLE[/green]",
            c.path,
            _format_bytes(c.size_bytes),
            "YES" if c.is_gitignored_binary else "no",
            c.reason,
        )
    for c in plan.blocked:
        table.add_row(
            "[red]BLOCKED[/red]",
            c.path,
            _format_bytes(c.size_bytes),
            "YES" if c.is_gitignored_binary else "no",
            c.reason,
        )

    console.print(table)
    console.print(f"Total reclaimable: [bold]{_format_bytes(plan.total_reclaim_bytes)}[/bold]")
    console.print(f"Confirmation token: [cyan]{plan.plan_token}[/cyan]")


@app.command("apply")
def cmd_apply(
    paths: Annotated[list[Path], typer.Argument(help="Candidate paths matching the planned cleanup.")],
    token: Annotated[
        str, typer.Option("--token", "-t", help="Exact SHA-256 plan_token from `lemmata-gc plan`.")
    ],
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help="Project workspace root.")
    ] = Path("."),
    protect_binaries: Annotated[
        bool,
        typer.Option(
            "--protect-binaries",
            help="Match the `--protect-binaries` setting used during planning.",
        ),
    ] = False,
    json_out: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Execute a planned cleanup by moving eligible items into 14-day `.research/trash/` quarantine."""
    sweeper = ReferenceAwareSweeper(workspace.resolve())
    plan = sweeper.plan_cleanup(paths, protect_gitignored_binaries=protect_binaries)
    try:
        records = sweeper.execute_cleanup(plan, confirm_token=token)
    except ValueError as exc:
        console.print(f"[red]Cleanup rejected:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    if json_out:
        typer.echo(json.dumps([r.model_dump(mode="json") for r in records], indent=2))
        return

    console.print(f"[green]Quarantined {len(records)} item(s) into {sweeper.trash_dir}:[/green]")
    for rec in records:
        console.print(f"  - {rec.trash_id}: {rec.original_path} (expires {rec.expires_at})")


@app.command("restore")
def cmd_restore(
    trash_id: Annotated[str, typer.Argument(help="Trash ID to restore.")],
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help="Project workspace root.")
    ] = Path("."),
    overwrite: Annotated[
        bool, typer.Option("--overwrite", help="Overwrite if a file already exists at original path.")
    ] = False,
) -> None:
    """Atomically restore a quarantined item from `.research/trash/` back to its original path."""
    sweeper = ReferenceAwareSweeper(workspace.resolve())
    try:
        restored = sweeper.restore_trash(trash_id, overwrite=overwrite)
    except (KeyError, FileNotFoundError, FileExistsError, ValueError) as exc:
        console.print(f"[red]Restore failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]Restored[/green] {trash_id} -> {restored}")


@app.command("list-trash")
def cmd_list_trash(
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help="Project workspace root.")
    ] = Path("."),
    json_out: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """List quarantined items currently held in `.research/trash/`."""
    sweeper = ReferenceAwareSweeper(workspace.resolve())
    records = sweeper.list_trash()
    if json_out:
        typer.echo(json.dumps([r.model_dump(mode="json") for r in records], indent=2))
        return

    if not records:
        console.print("Trash quarantine is empty.")
        return

    table = Table(title=f"Quarantined Trash ({sweeper.trash_dir})")
    table.add_column("Trash ID", style="cyan")
    table.add_column("Original Path")
    table.add_column("Size", justify="right")
    table.add_column("Deleted At")
    table.add_column("Expires At")
    for rec in records:
        table.add_row(
            rec.trash_id,
            rec.original_path,
            _format_bytes(rec.size_bytes),
            rec.deleted_at,
            rec.expires_at,
        )
    console.print(table)


@app.command("check-worktree")
def cmd_check_worktree(
    target_path: Annotated[
        Path, typer.Argument(help="Repository, worktree, or directory to check before removal.")
    ] = Path("."),
    base_ref: Annotated[
        str | None, typer.Option("--base-ref", help="Git ref to compare unmerged commits against.")
    ] = None,
    json_out: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Check a worktree or directory for gitignored scientific binaries and unmerged commits."""
    report = check_worktree_safety(target_path, base_ref=base_ref)
    if json_out:
        typer.echo(report.model_dump_json(indent=2))
    elif report.safe_to_delete:
        console.print(f"[green]SAFE:[/green] No protected binaries or unmerged commits in {report.target_path}")
    else:
        console.print(f"[red]BLOCKED:[/red] Unsafe to delete {report.target_path}:")
        for reason in report.reasons:
            console.print(f"  - {reason}")

    if not report.safe_to_delete:
        raise typer.Exit(code=2)


@app.command("purge-expired")
def cmd_purge_expired(
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help="Project workspace root.")
    ] = Path("."),
    json_out: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Permanently delete ONLY expired items past their 14-day retention window."""
    sweeper = ReferenceAwareSweeper(workspace.resolve())
    purged = sweeper.purge_expired()
    if json_out:
        typer.echo(json.dumps([r.model_dump(mode="json") for r in purged], indent=2))
        return
    console.print(f"Purged {len(purged)} expired trash item(s).")


if __name__ == "__main__":
    app()
