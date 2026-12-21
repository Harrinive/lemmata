"""Offline unit tests for `lemmata_gc` (reachability, git guard, sweeper, CLI, MCP)."""

from __future__ import annotations

import asyncio
import json
import signal
import sqlite3
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from lemmata_core import CleanupOracleAdapter, ProtectedRootKind
from lemmata_gc import (
    ReferenceAwareSweeper,
    check_worktree_safety,
    collect_protected_references,
    kill_process_group,
    scan_gitignored_binaries,
)
from lemmata_gc import cli as gc_cli
from lemmata_gc import mcp_server as gc_mcp
from typer.testing import CliRunner

runner = CliRunner()


def _setup_multi_root_workspace(root: Path) -> dict[str, Path]:
    """Populate a workspace exercising all 5 protected reachability roots plus unreferenced files."""
    # Root 1: Manuscript (LaTeX + calkit.yaml)
    (root / "paper" / "figs").mkdir(parents=True)
    fig_pdf = root / "paper" / "figs" / "spectrum.pdf"
    fig_pdf.write_bytes(b"%PDF-1.4 spectrum")
    sec_tex = root / "paper" / "theory.tex"
    sec_tex.write_text("% section\n", encoding="utf-8")
    ck_fig = root / "figs" / "readout.png"
    ck_fig.parent.mkdir(parents=True)
    ck_fig.write_bytes(b"PNGDATA")
    (root / "paper" / "main.tex").write_text(
        r"""
\documentclass{article}
\begin{document}
\input{theory}
\includegraphics[width=0.8\linewidth]{figs/spectrum}
\ckfigure{figs/readout.png}
\end{document}
""",
        encoding="utf-8",
    )
    calkit_out = root / "outputs" / "summary.json"
    calkit_out.parent.mkdir(parents=True)
    calkit_out.write_text('{"chi": 1.2}\n', encoding="utf-8")
    (root / "calkit.yaml").write_text(
        "pipeline:\n"
        "  stages:\n"
        "    summarize:\n"
        "      outputs:\n"
        "        - outputs/summary.json\n",
        encoding="utf-8",
    )

    # Root 2: Active Knowledge Graph claims (active vs superseded)
    claims_dir = root / "knowledge" / "claims"
    claims_dir.mkdir(parents=True)
    kg_art = root / "data" / "verified_sweep.h5"
    kg_art.parent.mkdir(parents=True)
    kg_art.write_bytes(b"HDF5_VERIFIED")
    (claims_dir / "C-001.md").write_text(
        "---\n"
        "id: C-001\n"
        "status: verified\n"
        "artifacts:\n"
        "  - file: data/verified_sweep.h5\n"
        "---\n"
        "Verified dispersive shift.\n",
        encoding="utf-8",
    )
    superseded_art = root / "data" / "superseded_sweep.h5"
    superseded_art.write_bytes(b"HDF5_OLD")
    (claims_dir / "C-000.md").write_text(
        "---\n"
        "id: C-000\n"
        "status: superseded\n"
        "artifacts:\n"
        "  - file: data/superseded_sweep.h5\n"
        "---\n"
        "Old claim.\n",
        encoding="utf-8",
    )

    # Root 3: Pinned runs (both runs/runs.jsonl and .research/runs.sqlite)
    (root / "runs").mkdir(parents=True)
    (root / ".research").mkdir(parents=True)
    pinned_jsonl_h5 = root / "runs" / "pinned_jsonl.h5"
    pinned_jsonl_h5.write_bytes(b"HDF5_PIN_JSONL")
    unpinned_h5 = root / "runs" / "unpinned.h5"
    unpinned_h5.write_bytes(b"HDF5_UNPINNED")
    (root / "runs" / "runs.jsonl").write_text(
        json.dumps(
            {
                "run_id": "run-pin-1",
                "pinned": True,
                "hdf5_datasets": ["runs/pinned_jsonl.h5::/evals"],
            }
        )
        + "\n"
        + json.dumps(
            {
                "run_id": "run-free-2",
                "pinned": False,
                "hdf5_datasets": ["runs/unpinned.h5::/evals"],
            }
        )
        + "\n",
        encoding="utf-8",
    )

    pinned_sql_fig = root / "runs" / "pinned_sql.png"
    pinned_sql_fig.write_bytes(b"PNG_PIN_SQL")
    conn = sqlite3.connect(root / ".research" / "runs.sqlite")
    conn.execute("CREATE TABLE runs (run_id TEXT PRIMARY KEY, pinned INTEGER, card_json TEXT)")
    conn.execute(
        "INSERT INTO runs VALUES (?, ?, ?)",
        (
            "run-sql-1",
            1,
            json.dumps({"run_id": "run-sql-1", "pinned": True, "figures": ["runs/pinned_sql.png"]}),
        ),
    )
    conn.commit()
    conn.close()

    # Root 4: Active cluster lease (vs expired lease)
    lease_dir = root / "scratch" / "job_42"
    lease_dir.mkdir(parents=True)
    lease_file = lease_dir / "state.ckpt"
    lease_file.write_bytes(b"CKPT_ACTIVE")
    expired_file = root / "scratch" / "old_job.ckpt"
    expired_file.write_bytes(b"CKPT_EXPIRED")
    future_iso = (datetime.now(UTC) + timedelta(hours=6)).isoformat(timespec="seconds")
    past_iso = (datetime.now(UTC) - timedelta(hours=6)).isoformat(timespec="seconds")
    (root / ".research" / "cluster_leases.json").write_text(
        json.dumps(
            {
                "leases": [
                    {
                        "job_id": "slurm-42",
                        "state": "running",
                        "work_dir": "scratch/job_42",
                        "expires_at": future_iso,
                    },
                    {
                        "job_id": "slurm-01",
                        "state": "running",
                        "path": "scratch/old_job.ckpt",
                        "expires_at": past_iso,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    # Root 5: Explicit user pin
    user_pin = root / "data" / "golden_ref.npz"
    user_pin.write_bytes(b"NPZ_GOLDEN")
    (root / ".research" / "pins.json").write_text(
        json.dumps([{"path": "data/golden_ref.npz", "reason": "Benchmark reference"}]),
        encoding="utf-8",
    )

    # Unreferenced throwaway file
    orphan = root / "scratch" / "throwaway.tmp"
    orphan.write_text("temporary scratch data", encoding="utf-8")

    return {
        "fig_pdf": fig_pdf,
        "sec_tex": sec_tex,
        "ck_fig": ck_fig,
        "calkit_out": calkit_out,
        "kg_art": kg_art,
        "superseded_art": superseded_art,
        "pinned_jsonl_h5": pinned_jsonl_h5,
        "unpinned_h5": unpinned_h5,
        "pinned_sql_fig": pinned_sql_fig,
        "lease_file": lease_file,
        "expired_file": expired_file,
        "user_pin": user_pin,
        "orphan": orphan,
    }


@pytest.mark.unit
def test_reachability_all_five_roots(tmp_path: Path) -> None:
    files = _setup_multi_root_workspace(tmp_path)
    idx = collect_protected_references(tmp_path)

    # Root 1: Manuscript
    assert any(r.root_kind == ProtectedRootKind.MANUSCRIPT for r in idx.references_for(files["fig_pdf"]))
    assert any(r.root_kind == ProtectedRootKind.MANUSCRIPT for r in idx.references_for(files["sec_tex"]))
    assert any(r.root_kind == ProtectedRootKind.MANUSCRIPT for r in idx.references_for(files["ck_fig"]))
    assert any(r.root_kind == ProtectedRootKind.MANUSCRIPT for r in idx.references_for(files["calkit_out"]))
    # Parent directory containing a protected figure is ALSO protected
    assert idx.is_protected(tmp_path / "paper" / "figs") is True

    # Root 2: Knowledge Graph (active protected, superseded not protected)
    assert any(r.root_kind == ProtectedRootKind.KNOWLEDGE_GRAPH for r in idx.references_for(files["kg_art"]))
    assert idx.is_protected(files["superseded_art"]) is False

    # Root 3: Pinned Runs (both jsonl & sqlite protected, unpinned not protected)
    assert any(r.root_kind == ProtectedRootKind.PINNED_RUN for r in idx.references_for(files["pinned_jsonl_h5"]))
    assert any(r.root_kind == ProtectedRootKind.PINNED_RUN for r in idx.references_for(files["pinned_sql_fig"]))
    assert idx.is_protected(files["unpinned_h5"]) is False

    # Root 4: Active Cluster Lease (file inside leased dir protected; expired lease not protected)
    assert any(r.root_kind == ProtectedRootKind.ACTIVE_CLUSTER_JOB for r in idx.references_for(files["lease_file"]))
    assert idx.is_protected(files["expired_file"]) is False

    # Root 5: Explicit User Pin
    assert any(r.root_kind == ProtectedRootKind.USER_PIN for r in idx.references_for(files["user_pin"]))

    # Orphan is unprotected
    assert idx.is_protected(files["orphan"]) is False


@pytest.mark.unit
def test_git_guard_detects_gitignored_binaries_and_unmerged_commits(tmp_git_repo: Path) -> None:
    # Clean repo is safe
    clean_rep = check_worktree_safety(tmp_git_repo)
    assert clean_rep.is_git_repo is True
    assert clean_rep.safe_to_delete is True

    # Add gitignored binary (`*.h5` is in `.gitignore`) + ignored dir containing `.ckpt`
    (tmp_git_repo / "runs").mkdir()
    (tmp_git_repo / "runs" / "checkpoint.h5").write_bytes(b"H5_BIG")
    zarr_dir = tmp_git_repo / "runs" / "trajectories.zarr"
    zarr_dir.mkdir()
    (zarr_dir / ".zarray").write_text("{}", encoding="utf-8")

    rep_bins = check_worktree_safety(tmp_git_repo)
    assert rep_bins.safe_to_delete is False
    assert "runs/checkpoint.h5" in rep_bins.gitignored_binaries
    assert "runs/trajectories.zarr" in rep_bins.untracked_binaries
    assert "runs/checkpoint.h5" in scan_gitignored_binaries(tmp_git_repo)

    # Remove binaries and test linked git worktree with an unmerged commit
    (tmp_git_repo / "runs" / "checkpoint.h5").unlink()
    (zarr_dir / ".zarray").unlink()
    zarr_dir.rmdir()

    wt_path = tmp_git_repo.parent / "exp_worktree"
    subprocess.run(
        ["git", "worktree", "add", "-b", "exp/unmerged", str(wt_path)],
        cwd=tmp_git_repo,
        check=True,
        capture_output=True,
    )
    (wt_path / "note.txt").write_text("unmerged derivation\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.txt"], cwd=wt_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "exp commit"], cwd=wt_path, check=True, capture_output=True)

    rep_wt = check_worktree_safety(wt_path)
    assert rep_wt.safe_to_delete is False
    assert len(rep_wt.unmerged_commits) == 1
    assert "exp commit" in rep_wt.unmerged_commits[0]


@pytest.mark.unit
def test_sweeper_two_phase_trash_restore_and_purge(tmp_git_repo: Path) -> None:
    files = _setup_multi_root_workspace(tmp_git_repo)
    sweeper = ReferenceAwareSweeper(tmp_git_repo, retention_days=14)
    assert isinstance(sweeper, CleanupOracleAdapter)

    candidates = [
        files["fig_pdf"],        # blocked by MANUSCRIPT
        files["kg_art"],         # blocked by KNOWLEDGE_GRAPH
        files["pinned_jsonl_h5"],  # blocked by PINNED_RUN
        files["lease_file"],     # blocked by ACTIVE_CLUSTER_JOB
        files["user_pin"],       # blocked by USER_PIN
        files["orphan"],         # eligible
        files["unpinned_h5"],    # eligible (flagged as gitignored binary)
    ]

    plan1 = sweeper.plan_cleanup(candidates)
    plan2 = sweeper.plan_cleanup(candidates)
    assert plan1.plan_token == plan2.plan_token  # deterministic SHA-256

    blocked_paths = {c.path for c in plan1.blocked}
    eligible_paths = {c.path for c in plan1.eligible}
    assert "paper/figs/spectrum.pdf" in blocked_paths
    assert "data/verified_sweep.h5" in blocked_paths
    assert "runs/pinned_jsonl.h5" in blocked_paths
    assert "scratch/job_42/state.ckpt" in blocked_paths
    assert "data/golden_ref.npz" in blocked_paths
    assert eligible_paths == {"scratch/throwaway.tmp", "runs/unpinned.h5"}

    unpinned_cand = next(c for c in plan1.eligible if c.path == "runs/unpinned.h5")
    assert unpinned_cand.is_gitignored_binary is True

    # Wrong token fails closed without touching any file
    with pytest.raises(ValueError, match="mismatch"):
        sweeper.execute_cleanup(plan1, confirm_token="wrong-token")
    assert files["orphan"].exists()
    assert files["unpinned_h5"].exists()

    # Exact token quarantines eligible items into `.research/trash/`
    t0 = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    records = sweeper.execute_cleanup(plan1, confirm_token=plan1.plan_token, now=t0)
    assert len(records) == 2
    assert not files["orphan"].exists()
    assert not files["unpinned_h5"].exists()
    # Protected files remain untouched!
    assert files["fig_pdf"].exists()
    assert files["kg_art"].exists()
    assert files["user_pin"].exists()

    # Index persisted cleanly
    listed = sweeper.list_trash()
    assert len(listed) == 2

    # Atomic restore of orphan file
    orphan_rec = next(r for r in listed if r.original_path.endswith("throwaway.tmp"))
    restored_path = sweeper.restore_trash(orphan_rec.trash_id)
    assert restored_path == files["orphan"].resolve()
    assert files["orphan"].read_text(encoding="utf-8") == "temporary scratch data"
    assert len(sweeper.list_trash()) == 1

    # Purge BEFORE 14-day expiry leaves remaining trash untouched
    assert sweeper.purge_expired(now=t0 + timedelta(days=10)) == []
    assert len(sweeper.list_trash()) == 1

    # Purge AFTER 14-day expiry permanently removes ONLY expired item
    purged = sweeper.purge_expired(now=t0 + timedelta(days=15))
    assert len(purged) == 1
    assert not Path(purged[0].trash_path).exists()
    assert sweeper.list_trash() == []


@pytest.mark.unit
def test_kill_process_group_dry_run_graceful_and_escalation() -> None:
    # Invalid PIDs rejected
    with pytest.raises(ValueError):
        kill_process_group(0)
    with pytest.raises(ValueError):
        kill_process_group(1)

    # Dry run sends zero signals
    calls: list[tuple[int, int]] = []
    dry = kill_process_group(
        4242,
        dry_run=True,
        getpgid_fn=lambda pid: 4200,
        killpg_fn=lambda pgid, sig: calls.append((pgid, sig)),
    )
    assert dry["dry_run"] is True
    assert dry["pgid"] == 4200
    assert calls == []

    # Graceful exit after SIGTERM (probe signal 0 raises ProcessLookupError)
    grace_calls: list[tuple[int, int]] = []

    def graceful_killpg(pgid: int, sig: int) -> None:
        grace_calls.append((pgid, sig))
        if sig == 0:
            raise ProcessLookupError

    res_grace = kill_process_group(
        4242,
        grace_seconds=1.0,
        getpgid_fn=lambda pid: 4200,
        killpg_fn=graceful_killpg,
        sleep_fn=lambda _: None,
    )
    assert res_grace["signals_sent"] == ["SIGTERM"]
    assert res_grace["terminated"] is True

    # Stubborn process group escalates to SIGKILL after grace period
    stubborn_calls: list[tuple[int, int]] = []
    slept: list[float] = []
    res_kill = kill_process_group(
        4242,
        grace_seconds=0.5,
        poll_interval=0.25,
        getpgid_fn=lambda pid: 4200,
        killpg_fn=lambda pgid, sig: stubborn_calls.append((pgid, sig)),
        sleep_fn=lambda dt: slept.append(dt),
    )
    assert res_kill["signals_sent"] == ["SIGTERM", "SIGKILL"]
    assert any(sig == signal.SIGTERM for _, sig in stubborn_calls)
    assert any(sig == signal.SIGKILL for _, sig in stubborn_calls)
    assert sum(slept) == pytest.approx(0.5)


@pytest.mark.unit
def test_research_gc_cli_and_mcp(tmp_git_repo: Path) -> None:
    orphan = tmp_git_repo / "junk.tmp"
    orphan.write_text("bye", encoding="utf-8")

    # 1. CLI plan -> json
    res_plan = runner.invoke(
        gc_cli.app,
        ["plan", "junk.tmp", "--workspace", str(tmp_git_repo), "--json"],
    )
    assert res_plan.exit_code == 0
    plan_data = json.loads(res_plan.stdout)
    token = plan_data["plan_token"]

    # 2. CLI apply with bad token fails (exit 2)
    res_bad = runner.invoke(
        gc_cli.app,
        ["apply", "junk.tmp", "--token", "deadbeef", "--workspace", str(tmp_git_repo)],
    )
    assert res_bad.exit_code == 2
    assert orphan.exists()

    # 3. CLI apply with valid token succeeds
    res_apply = runner.invoke(
        gc_cli.app,
        ["apply", "junk.tmp", "--token", token, "--workspace", str(tmp_git_repo), "--json"],
    )
    assert res_apply.exit_code == 0
    trash_records = json.loads(res_apply.stdout)
    trash_id = trash_records[0]["trash_id"]
    assert not orphan.exists()

    # 4. CLI list-trash + restore
    res_list = runner.invoke(
        gc_cli.app,
        ["list-trash", "--workspace", str(tmp_git_repo), "--json"],
    )
    assert res_list.exit_code == 0
    assert len(json.loads(res_list.stdout)) == 1

    res_restore = runner.invoke(
        gc_cli.app,
        ["restore", trash_id, "--workspace", str(tmp_git_repo)],
    )
    assert res_restore.exit_code == 0
    assert orphan.read_text(encoding="utf-8") == "bye"

    # 5. CLI check-worktree exits 2 when gitignored binary exists
    (tmp_git_repo / "saved.h5").write_bytes(b"HDF5")
    res_wt = runner.invoke(gc_cli.app, ["check-worktree", str(tmp_git_repo), "--json"])
    assert res_wt.exit_code == 2
    assert json.loads(res_wt.stdout)["safe_to_delete"] is False

    # 6. MCP tool registration & call
    tools = asyncio.run(gc_mcp.mcp.list_tools())
    names = {t.name for t in tools}
    assert {
        "plan_cleanup",
        "execute_cleanup",
        "restore_trash",
        "list_trash",
        "purge_expired_trash",
        "check_worktree_safety",
        "collect_protected_references",
    }.issubset(names)

    wt_mcp = gc_mcp.check_worktree_safety(str(tmp_git_repo))
    assert wt_mcp["safe_to_delete"] is False
