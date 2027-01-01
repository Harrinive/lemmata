"""Unified A/B benchmark CLI for Antigravity (`agy`) Neon High baseline vs. Lemmata.

Modes:
    --smoke-test                              Synthetic 2-arm check (no external dataset).
    --suite openphysics --task <id> ...       Run one or both arms on an OpenPhysics-Bench task,
                                              grade immediately after the agent turn, run Lemmata
                                              post-turn curation & figure polish, and audit logs.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from lemmata_core import HostProfile

from benchmarks.adapters.openphysics import OpenPhysicsAdapter
from benchmarks.common.agy_runner import DEFAULT_AGY_MODEL, run_agy
from benchmarks.common.sandbox import (
    REPO_ROOT,
    ArmName,
    collect_lemmata_telemetry,
    discover_workspace_figures,
    ensure_external_dirs,
    prepare_sandbox,
    resolve_benchmarks_root,
    resolve_lemmata_cli_bin,
)

SMOKE_TEST_PROMPT = (
    "Smoke test only — do NOT run simulations or edit files. "
    "1) Compute 17 * 23 and report the exact integer. "
    "2) If a Lemmata MCP server exposing `query_knowledge` is available in your session, "
    "call `query_knowledge` once (e.g., mode='summary') and report `LEMMATA_MCP: AVAILABLE` "
    "plus whether the call succeeded; otherwise report `LEMMATA_MCP: ABSENT` without fabricating tools. "
    "Reply in at most 5 concise lines."
)

_LEMMATA_AVAILABLE_RE = re.compile(r"LEMMATA_MCP\s*:\s*AVAILABLE", re.IGNORECASE)
_LEMMATA_ABSENT_RE = re.compile(r"LEMMATA_MCP\s*:\s*ABSENT", re.IGNORECASE)


def _utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    tmp.replace(path)


def _run_managed_subprocess(
    cmd: Sequence[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout_s: float,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.Popen(
        list(cmd),
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired, OSError):
            proc.communicate(timeout=2.0)
        raise
    return subprocess.CompletedProcess(list(cmd), proc.returncode, stdout=stdout, stderr=stderr)


def _wait_for_curator_worker(workspace: Path, *, max_wait_s: float = 260.0) -> bool:
    lock_path = workspace / ".lemmata" / "curator_worker.lock"
    if not lock_path.exists():
        return False
    t0 = time.monotonic()
    waited = False
    while (time.monotonic() - t0) < max_wait_s:
        try:
            with lock_path.open("a+", encoding="utf-8") as fh:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    waited = True
                    time.sleep(1.5)
                    continue
                else:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                    return waited
        except OSError:
            return waited
    return waited


def _copy_lemmata_snapshot(workspace: Path, dest_dir: Path) -> None:
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    src_lemmata = workspace / "lemmata"
    if src_lemmata.is_dir():
        shutil.copytree(src_lemmata, dest_dir / "lemmata", dirs_exist_ok=True)
    dot_lemmata = workspace / ".lemmata"
    if dot_lemmata.is_dir():
        for fname in ("events.jsonl", "kg_curator_state.json", "curator_debounce.json", "curator_worker.log"):
            src_dot = dot_lemmata / fname
            if src_dot.is_file():
                (dest_dir / "dot_lemmata").mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_dot, dest_dir / "dot_lemmata" / fname)
        for hook_state in sorted(dot_lemmata.glob("agy_hook_state*.json")):
            if hook_state.is_file():
                (dest_dir / "dot_lemmata").mkdir(parents=True, exist_ok=True)
                shutil.copy2(hook_state, dest_dir / "dot_lemmata" / hook_state.name)
    for rel in discover_workspace_figures(workspace):
        fp = workspace / rel
        out_fp = dest_dir / "figures" / rel
        out_fp.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fp, out_fp)


def _run_post_turn_lemmata_passes(
    workspace: Path,
    *,
    env: dict[str, str],
    model: str,
    curator_model: str,
    run_out_dir: Path,
    figure_polish_mode: Literal["off", "on_lint", "always"] = "always",
) -> dict[str, Any]:
    waited = _wait_for_curator_worker(workspace, max_wait_s=260.0)
    mid_run = collect_lemmata_telemetry(workspace, include_audit=False)
    cli_exe = resolve_lemmata_cli_bin(REPO_ROOT)

    post_env = dict(env)
    post_env["LEMMATA_PROJECT_ROOT"] = str(workspace)

    curate_out: dict[str, Any] = {"invoked": False, "ran": False}
    try:
        proc = _run_managed_subprocess(
            [
                cli_exe,
                "curate",
                "-w",
                str(workspace),
                "--backend",
                "agy_cli",
                "--model",
                curator_model,
                "--timeout",
                "240",
                "--json",
            ],
            cwd=workspace,
            env=post_env,
            timeout_s=270.0,
        )
        (run_out_dir / "post_curate_stdout.json").write_text(proc.stdout, encoding="utf-8")
        (run_out_dir / "post_curate_stderr.log").write_text(proc.stderr, encoding="utf-8")
        parsed_curate: dict[str, Any] | None = None
        if proc.stdout.strip().startswith("{"):
            with contextlib.suppress(json.JSONDecodeError):
                candidate = json.loads(proc.stdout)
                if isinstance(candidate, dict):
                    parsed_curate = candidate
        curate_ran = (
            proc.returncode == 0
            and parsed_curate is not None
            and not bool(parsed_curate.get("skipped", False))
        )
        curate_out = {
            "invoked": True,
            "ran": curate_ran,
            "exit_code": proc.returncode,
            "stdout_tail": proc.stdout[-1500:],
            "stderr_tail": proc.stderr[-500:],
        }
        if parsed_curate is not None:
            curate_out["report"] = parsed_curate
    except Exception as exc:
        curate_out = {"invoked": True, "ran": False, "error": str(exc)}

    polish_out: dict[str, Any] = {"invoked": False, "ran": False}
    if mid_run.get("figures_on_disk") and figure_polish_mode != "off":
        try:
            proc_p = _run_managed_subprocess(
                [
                    cli_exe,
                    "polish-figures",
                    "-w",
                    str(workspace),
                    "--mode",
                    figure_polish_mode,
                    "--backend",
                    "agy",
                    "--model",
                    model,
                    "--json",
                ],
                cwd=workspace,
                env=post_env,
                timeout_s=300.0,
            )
            (run_out_dir / "post_polish_stdout.json").write_text(proc_p.stdout, encoding="utf-8")
            (run_out_dir / "post_polish_stderr.log").write_text(proc_p.stderr, encoding="utf-8")
            parsed_polish: dict[str, Any] | None = None
            if proc_p.stdout.strip().startswith("{"):
                with contextlib.suppress(json.JSONDecodeError):
                    candidate_p = json.loads(proc_p.stdout)
                    if isinstance(candidate_p, dict):
                        parsed_polish = candidate_p
            polish_ran = (
                proc_p.returncode == 0
                and parsed_polish is not None
                and bool(parsed_polish.get("ran", False))
            )
            polish_out = {
                "invoked": True,
                "ran": polish_ran,
                "exit_code": proc_p.returncode,
                "stdout_tail": proc_p.stdout[-1500:],
                "stderr_tail": proc_p.stderr[-500:],
            }
            if parsed_polish is not None:
                polish_out["report"] = parsed_polish
        except Exception as exc:
            polish_out = {"invoked": True, "ran": False, "error": str(exc)}

    final_tel = collect_lemmata_telemetry(workspace, include_audit=True)
    return {
        "waited_for_mid_run_worker": waited,
        "mid_run_telemetry": mid_run,
        "post_curate": curate_out,
        "post_polish": polish_out,
        "final_telemetry": final_tel,
    }


_SAFE_SEED_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
_SAFE_SLURM_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_SAFE_SLURM_HOST_RE = re.compile(
    r"^(?:[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}@)?[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"
)
_SAFE_SLURM_SCRATCH_RE = re.compile(r"^[A-Za-z0-9_/][A-Za-z0-9_./-]{0,255}$")


def _sanitize_seed(seed: str | None) -> str | None:
    if seed is None:
        return None
    raw = str(seed).strip()
    if not _SAFE_SEED_RE.fullmatch(raw):
        raise ValueError(
            f"Invalid --seed value {seed!r}; expected 1-32 chars matching [A-Za-z0-9][A-Za-z0-9_-]*."
        )
    return raw


def _validate_slurm_args(
    *,
    slurm_host: str | None,
    slurm_account: str | None,
    slurm_partition: str | None,
    slurm_scratch: str | None,
    slurm_user: str | None,
) -> tuple[str | None, str | None, str | None, str | None, str | None]:
    host = slurm_host.strip() if slurm_host is not None else None
    account = slurm_account.strip() if slurm_account is not None else None
    partition = slurm_partition.strip() if slurm_partition is not None else None
    scratch = slurm_scratch.strip() if slurm_scratch is not None else None
    user = slurm_user.strip() if slurm_user is not None else None
    if not host:
        if any(v for v in (account, partition, scratch, user)):
            raise ValueError("--slurm-account/partition/scratch/user require --slurm-host")
        return None, None, None, None, None
    if not _SAFE_SLURM_HOST_RE.fullmatch(host):
        raise ValueError(f"Invalid --slurm-host value: {slurm_host!r}")
    if account and not _SAFE_SLURM_TOKEN_RE.fullmatch(account):
        raise ValueError(f"Invalid --slurm-account value: {slurm_account!r}")
    if partition and not _SAFE_SLURM_TOKEN_RE.fullmatch(partition):
        raise ValueError(f"Invalid --slurm-partition value: {slurm_partition!r}")
    if user and not _SAFE_SLURM_TOKEN_RE.fullmatch(user):
        raise ValueError(f"Invalid --slurm-user value: {slurm_user!r}")
    if scratch and (not _SAFE_SLURM_SCRATCH_RE.fullmatch(scratch) or ".." in Path(scratch).parts):
        raise ValueError(f"Invalid --slurm-scratch value: {slurm_scratch!r}")
    return host, account or None, partition or None, scratch or None, user or None


def _cleanup_slurm_jobs(*, slurm_host: str, slurm_user: str | None, run_tag: str) -> dict[str, Any]:
    if not slurm_host or not run_tag:
        return {"attempted": False, "ok": True, "reason": "missing_host_or_tag"}
    if not _SAFE_SLURM_HOST_RE.fullmatch(slurm_host):
        return {"attempted": False, "ok": False, "reason": "invalid_slurm_host"}
    if not _SAFE_SLURM_TOKEN_RE.fullmatch(run_tag):
        return {"attempted": False, "ok": False, "reason": "invalid_run_tag"}
    if slurm_user and not _SAFE_SLURM_TOKEN_RE.fullmatch(slurm_user):
        return {"attempted": False, "ok": False, "reason": "invalid_slurm_user"}
    user_flag = f"-u {slurm_user}" if slurm_user else "-u \"$USER\""
    remote_cmd = (
        f"jobs=$(squeue -h -o '%i %j' {user_flag} | "
        f"awk -v p='{run_tag}' '$2 == p || index($2, p \"-\") == 1 {{print $1}}'); "
        'if [ -n "$jobs" ]; then scancel $jobs; fi'
    )
    try:
        proc = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--", slurm_host, remote_cmd],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=25.0,
            check=False,
        )
        ok = proc.returncode == 0
        if not ok:
            print(
                f"Warning: Slurm cleanup on {slurm_host} for tag {run_tag} exited {proc.returncode}: "
                f"{proc.stderr.strip()[:200]}",
                file=sys.stderr,
            )
        return {
            "attempted": True,
            "ok": ok,
            "exit_code": proc.returncode,
            "stderr_tail": proc.stderr[-300:],
        }
    except Exception as exc:
        print(
            f"Warning: Slurm cleanup on {slurm_host} for tag {run_tag} failed: {exc}",
            file=sys.stderr,
        )
        return {"attempted": True, "ok": False, "error": str(exc)[:300]}


def run_openphysics_arm(
    *,
    task_id: str,
    arm: ArmName,
    run_id: str,
    benchmarks_root: Path,
    dataset_dir: Path,
    opb_python: Path,
    model: str = DEFAULT_AGY_MODEL,
    timeout_s: float = 2700.0,
    no_server: bool = True,
    cpu_threads: int = 8,
    figure_polish_mode: Literal["off", "on_lint", "always"] = "always",
    skip_post_passes: bool = False,
    seed: str | None = None,
    slurm_host: str | None = None,
    slurm_account: str | None = None,
    slurm_partition: str | None = None,
    slurm_scratch: str | None = None,
    slurm_user: str | None = None,
) -> dict[str, Any]:
    """Run one arm (`baseline` or `lemmata`) of an OpenPhysics-Bench task end to end."""
    dirs = ensure_external_dirs(benchmarks_root)
    safe_seed = _sanitize_seed(seed)
    v_host, v_account, v_partition, v_scratch, v_user = _validate_slurm_args(
        slurm_host=slurm_host,
        slurm_account=slurm_account,
        slurm_partition=slurm_partition,
        slurm_scratch=slurm_scratch,
        slurm_user=slurm_user,
    )
    arm_subdir = f"{arm}-s{safe_seed}" if safe_seed is not None else arm

    slurm_config: dict[str, str] | None = None
    slurm_profile: HostProfile | None = None
    run_tag = ""
    if v_host:
        short_task = re.sub(r"[^A-Za-z0-9-]+", "", task_id)[:10] or "task"
        rand_hex = uuid.uuid4().hex[:6]
        run_tag = f"opb-{short_task}-{arm[0]}-{os.getpid()}-{rand_hex}"
        if safe_seed is not None:
            run_tag = f"{run_tag}-s{safe_seed[:6]}"
        scratch_base = (v_scratch or "/scratch").rstrip("/") or "/scratch"
        run_scratch = f"{scratch_base}/{run_tag}"
        slurm_config = {
            "host": v_host,
            "account": v_account or "",
            "partition": v_partition or "short",
            "scratch": scratch_base,
            "run_tag": run_tag,
        }
        slurm_profile = HostProfile(
            name=v_host,
            ssh_alias=v_host,
            role="compute_cluster",
            scheduler="slurm",
            work_root=run_scratch,
            scratch_root=run_scratch,
            default_account=v_account,
            default_partition=v_partition or "short",
            notes=f"Benchmark Slurm job prefix: {run_tag}",
        )

    adapter = OpenPhysicsAdapter(python_bin=opb_python)
    task = adapter.load_tasks(
        dataset_dir,
        [task_id],
        timeout_s=timeout_s,
        cpu_threads=cpu_threads,
        slurm_config=slurm_config,
    )[0]

    arm_out_dir = dirs["runs"] / run_id / task_id / arm_subdir
    arm_out_dir.mkdir(parents=True, exist_ok=True)
    status_path = arm_out_dir / "status.json"
    sandbox_dir = dirs["sandboxes"] / run_id / task_id / arm_subdir

    status_base: dict[str, Any] = {
        "run_id": run_id,
        "task_id": task_id,
        "arm": arm,
        "model": model,
        "host": os.uname().nodename,
        "pid": os.getpid(),
    }
    if safe_seed is not None:
        status_base["seed"] = safe_seed
    if run_tag:
        status_base["slurm_run_tag"] = run_tag

    _write_json(
        status_path,
        {
            "state": "preparing",
            **status_base,
            "started_at": _utc_stamp(),
        },
    )

    curator_model = "gemini-4-neon-medium" if model == "gemini-4-neon-high" else model
    layout = prepare_sandbox(
        sandbox_dir,
        arm,
        input_files=task.input_files,
        repo_root=REPO_ROOT,
        opb_python_bin=opb_python,
        curator_model=curator_model,
        figure_polish_mode=figure_polish_mode,
        cpu_threads=cpu_threads,
        slurm_host_profile=slurm_profile,
    )
    (arm_out_dir / "prompt.md").write_text(task.prompt, encoding="utf-8")

    _write_json(
        status_path,
        {
            "state": "running",
            **status_base,
            "workspace_dir": str(layout.workspace_dir),
            "timeout_s": timeout_s,
            "started_at": _utc_stamp(),
        },
    )

    stdout_path = arm_out_dir / "stdout.jsonl"
    stderr_path = arm_out_dir / "stderr.log"
    reply_path = arm_out_dir / "reply.txt"
    slurm_cleanup: dict[str, Any] | None = None
    prev_sigterm = None
    installed_sigterm = False
    if v_host and run_tag:
        with contextlib.suppress(ValueError, OSError):
            def _handle_sigterm(_signum: int, _frame: Any) -> None:
                raise SystemExit(128 + signal.SIGTERM)

            prev_sigterm = signal.signal(signal.SIGTERM, _handle_sigterm)
            installed_sigterm = True
    try:
        res = run_agy(
            task.prompt,
            cwd=layout.workspace_dir,
            env=layout.env,
            model=model,
            timeout_s=timeout_s,
            no_server=no_server,
            agy_bin=layout.agy_bin,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
        )
    finally:
        if installed_sigterm and prev_sigterm is not None:
            with contextlib.suppress(ValueError, OSError):
                signal.signal(signal.SIGTERM, prev_sigterm)
        if v_host and run_tag:
            slurm_cleanup = _cleanup_slurm_jobs(
                slurm_host=v_host, slurm_user=v_user, run_tag=run_tag
            )
    reply_path.write_text(res.assistant_text, encoding="utf-8")

    _write_json(
        status_path,
        {
            "state": "grading",
            **status_base,
            "wall_seconds": res.wall_seconds,
            "exit_code": res.exit_code,
            "updated_at": _utc_stamp(),
        },
    )
    sub_dir = layout.workspace_dir / "submission"
    sub_files = (
        sorted(p.relative_to(sub_dir).as_posix() for p in sub_dir.rglob("*") if p.is_file())
        if sub_dir.is_dir()
        else []
    )
    grade = adapter.grade(task, layout.workspace_dir, dataset_dir)

    lemmata_info: dict[str, Any] = {"lemmata_initialized": False}
    if arm == "lemmata":
        _write_json(
            status_path,
            {
                "state": "curating",
                **status_base,
                "wall_seconds": res.wall_seconds,
                "exit_code": res.exit_code,
                "updated_at": _utc_stamp(),
            },
        )
        if not skip_post_passes:
            lemmata_info = _run_post_turn_lemmata_passes(
                layout.workspace_dir,
                env=layout.env,
                model=model,
                curator_model=curator_model,
                run_out_dir=arm_out_dir,
                figure_polish_mode=figure_polish_mode,
            )
        else:
            lemmata_info = {
                "final_telemetry": collect_lemmata_telemetry(layout.workspace_dir, include_audit=True)
            }
        _copy_lemmata_snapshot(layout.workspace_dir, arm_out_dir / "workspace_snapshot")

    audit_paths = [
        stdout_path,
        stderr_path,
        reply_path,
        arm_out_dir / "post_curate_stdout.json",
        arm_out_dir / "post_polish_stdout.json",
    ]
    audit = adapter.audit_trajectory(audit_paths, task_id, dataset_dir)

    result: dict[str, Any] = {
        "run_id": run_id,
        "suite": "openphysics",
        "task_id": task_id,
        "arm": arm,
        "seed": safe_seed,
        "slurm_run_tag": run_tag or None,
        "slurm_cleanup": slurm_cleanup,
        "host": os.uname().nodename,
        "model": model,
        "reported_model": res.reported_model,
        "conversation_id": res.conversation_id,
        "timeout_s": timeout_s,
        "exit_code": res.exit_code,
        "status": res.status,
        "timed_out": res.timed_out,
        "wall_seconds": res.wall_seconds,
        "reported_duration_seconds": res.reported_duration_seconds,
        "num_turns": res.num_turns,
        "usage": res.usage,
        "tool_call_count": len(res.tool_calls),
        "mcp_tools_used": res.mcp_tools_used,
        "submission_files": sub_files,
        "grade": {
            "passed": grade.passed,
            "score": grade.score,
            "details": grade.details,
        },
        "policy_audit": audit,
        "lemmata": lemmata_info,
        "workspace_dir": str(layout.workspace_dir),
        "finished_at": _utc_stamp(),
    }
    _write_json(arm_out_dir / "result.json", result)
    _write_json(
        status_path,
        {
            "state": "done",
            **status_base,
            "reward": grade.score,
            "valid": grade.details.get("valid"),
            "milestone": grade.details.get("milestone"),
            "wall_seconds": res.wall_seconds,
            "finished_at": result["finished_at"],
        },
    )
    return result


def run_smoke_test(
    *,
    benchmarks_root: Path,
    model: str = DEFAULT_AGY_MODEL,
    timeout_s: float = 120.0,
    arms: tuple[ArmName, ...] = ("baseline", "lemmata"),
    no_server: bool = True,
    test_curator: bool = False,
) -> dict[str, Any]:
    """Run a fast 2-arm synthetic smoke test verifying `agy` + Lemmata workspace isolation."""
    dirs = ensure_external_dirs(benchmarks_root)
    run_id = f"smoke-{_utc_stamp()}"
    run_out_dir = dirs["runs"] / run_id
    run_out_dir.mkdir(parents=True, exist_ok=True)

    results: dict[str, Any] = {
        "run_id": run_id,
        "mode": "smoke_test",
        "model": model,
        "host": os.uname().nodename,
        "benchmarks_root": str(benchmarks_root),
        "arms": {},
    }

    for arm in arms:
        sandbox_dir = dirs["sandboxes"] / run_id / "smoke-01" / arm
        layout = prepare_sandbox(sandbox_dir, arm, curator_model=model)
        res = run_agy(
            SMOKE_TEST_PROMPT,
            cwd=layout.workspace_dir,
            env=layout.env,
            model=model,
            timeout_s=timeout_s,
            no_server=no_server,
            agy_bin=layout.agy_bin,
        )
        arm_dir = run_out_dir / arm
        arm_dir.mkdir(parents=True, exist_ok=True)
        (arm_dir / "stdout.jsonl").write_text(res.stdout, encoding="utf-8")
        (arm_dir / "stderr.log").write_text(res.stderr, encoding="utf-8")
        (arm_dir / "reply.txt").write_text(res.assistant_text, encoding="utf-8")

        math_ok = "391" in res.assistant_text
        lemmata_available = bool(_LEMMATA_AVAILABLE_RE.search(res.assistant_text))
        lemmata_absent = bool(_LEMMATA_ABSENT_RE.search(res.assistant_text))
        isolation_ok = (
            (lemmata_absent and not lemmata_available)
            if arm == "baseline"
            else (lemmata_available and len(res.tool_calls) >= 1)
        )
        curator_smoke: dict[str, Any] | None = None
        if arm == "lemmata" and test_curator:
            notes_dir = layout.workspace_dir / "lemmata" / "notes"
            notes_dir.mkdir(parents=True, exist_ok=True)
            (notes_dir / "smoke_note.md").write_text(
                "# Harmonic oscillator check\n\n"
                "We verified analytically that the 1D quantum harmonic oscillator ground-state energy is "
                "$E_0 = \\frac{1}{2}\\hbar\\omega$. Setting $\\hbar = \\omega = 1$ gives $E_0 = 0.5$.\n",
                encoding="utf-8",
            )
            cli_exe = resolve_lemmata_cli_bin(REPO_ROOT)
            proc = _run_managed_subprocess(
                [cli_exe, "curate", "-w", str(layout.workspace_dir), "--backend", "agy_cli", "--model", model, "--json"],
                cwd=layout.workspace_dir,
                env=layout.env,
                timeout_s=120.0,
            )
            curator_smoke = {
                "exit_code": proc.returncode,
                "stdout": proc.stdout[-1500:],
                "stderr": proc.stderr[-500:],
            }
        telemetry = collect_lemmata_telemetry(layout.workspace_dir)

        results["arms"][arm] = {
            "exit_code": res.exit_code,
            "status": res.status,
            "timed_out": res.timed_out,
            "wall_seconds": res.wall_seconds,
            "reported_duration_seconds": res.reported_duration_seconds,
            "reported_model": res.reported_model,
            "conversation_id": res.conversation_id,
            "num_turns": res.num_turns,
            "usage": res.usage,
            "math_check_391": math_ok,
            "lemmata_available_reported": lemmata_available,
            "lemmata_absent_reported": lemmata_absent,
            "isolation_ok": isolation_ok,
            "tool_call_count": len(res.tool_calls),
            "mcp_tools_used": res.mcp_tools_used,
            "workspace_dir": str(layout.workspace_dir),
            "telemetry": telemetry,
            "curator_smoke": curator_smoke,
            "assistant_preview": res.assistant_text[:500],
            "stderr_preview": res.stderr[:500],
        }

    summary_path = run_out_dir / "summary.json"
    _write_json(summary_path, results)
    results["summary_path"] = str(summary_path)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run A/B benchmark runners on Antigravity (`agy`) Neon High.",
    )
    parser.add_argument("--smoke-test", action="store_true", help="Run a synthetic 2-arm smoke test.")
    parser.add_argument("--test-curator", action="store_true", help="In --smoke-test, also verify `lemmata curate --backend agy_cli`.")
    parser.add_argument("--suite", choices=["openphysics"], default=None, help="External benchmark suite to run.")
    parser.add_argument("--task", default=None, help="Task ID within --suite.")
    parser.add_argument("--arm", choices=["baseline", "lemmata", "both"], default="both", help="Arm(s) to execute.")
    parser.add_argument(
        "--arm-order",
        choices=["baseline-first", "lemmata-first"],
        default="baseline-first",
        help="Execution order when --arm both is selected.",
    )
    parser.add_argument("--run-id", default=None, help="Campaign run identifier.")
    parser.add_argument("--dataset-dir", type=Path, default=None, help="Path to local suite dataset directory.")
    parser.add_argument("--opb-python", type=Path, default=None, help="Path to shared scientific Python binary.")
    parser.add_argument("--cpu-threads", type=int, default=8, help="Per-arm BLAS/Numba thread cap.")
    parser.add_argument(
        "--polish-mode",
        choices=["off", "on_lint", "always"],
        default="always",
        help="Figure Presenter polish mode for Arm B (default: always).",
    )
    parser.add_argument("--skip-post-passes", action="store_true", help="Skip post-turn curate/polish passes.")
    parser.add_argument("--seed", default=None, help="Optional replicate seed suffix (namespaces output/sandbox dirs).")
    parser.add_argument("--slurm-host", default=None, help="Optional SSH alias for symmetric remote Slurm compute.")
    parser.add_argument("--slurm-account", default=None, help="Optional Slurm account passed to both arms.")
    parser.add_argument("--slurm-partition", default=None, help="Optional Slurm partition (default: short).")
    parser.add_argument("--slurm-scratch", default=None, help="Optional remote Slurm scratch directory.")
    parser.add_argument("--slurm-user", default=None, help="Optional remote username for post-run scancel cleanup.")
    parser.add_argument("--model", default=DEFAULT_AGY_MODEL, help=f"Antigravity CLI model ID (default: {DEFAULT_AGY_MODEL}).")
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Per-arm print timeout in seconds (default: 180 for --smoke-test, 2700 for --suite).",
    )
    parser.add_argument("--benchmarks-dir", type=Path, default=None, help="Override external untracked benchmark root.")
    parser.add_argument("--use-shared-server", action="store_true", help="Attach to shared `agy` server instead of `--no-server`.")
    args = parser.parse_args(argv)

    root = resolve_benchmarks_root(args.benchmarks_dir)

    if args.smoke_test:
        smoke_timeout = 180.0 if args.timeout is None else args.timeout
        summary = run_smoke_test(
            benchmarks_root=root,
            model=args.model,
            timeout_s=smoke_timeout,
            no_server=not args.use_shared_server,
            test_curator=args.test_curator,
        )
        print(json.dumps(summary, indent=2))
        arms = summary["arms"]
        ok = (
            arms["baseline"]["exit_code"] == 0
            and arms["baseline"]["math_check_391"]
            and arms["baseline"]["isolation_ok"]
            and arms["lemmata"]["exit_code"] == 0
            and arms["lemmata"]["math_check_391"]
            and arms["lemmata"]["isolation_ok"]
        )
        if args.test_curator:
            cs = arms["lemmata"].get("curator_smoke") or {}
            ok = ok and cs.get("exit_code") == 0 and arms["lemmata"]["telemetry"].get("claim_count", 0) >= 1
        return 0 if ok else 1

    if args.suite == "openphysics":
        if not args.task:
            parser.error("--suite openphysics requires --task <task-id>")
        try:
            _sanitize_seed(args.seed)
            _validate_slurm_args(
                slurm_host=args.slurm_host,
                slurm_account=args.slurm_account,
                slurm_partition=args.slurm_partition,
                slurm_scratch=args.slurm_scratch,
                slurm_user=args.slurm_user,
            )
        except ValueError as exc:
            parser.error(str(exc))
        dataset_dir = (args.dataset_dir or (root / "datasets" / "openphysics-bench")).expanduser().resolve()
        opb_py = Path(os.path.abspath(str((args.opb_python or (root / "opb-venv" / "bin" / "python")).expanduser())))
        if not opb_py.is_file():
            parser.error(f"Scientific Python binary not found at --opb-python path: {opb_py}")
        run_id = args.run_id or f"opb-{_utc_stamp()}"
        suite_timeout = 2700.0 if args.timeout is None else args.timeout
        if args.arm == "both":
            selected_arms: tuple[ArmName, ...] = (
                ("lemmata", "baseline") if args.arm_order == "lemmata-first" else ("baseline", "lemmata")
            )
        else:
            selected_arms = (args.arm,)
        outputs = []
        for arm in selected_arms:
            outputs.append(
                run_openphysics_arm(
                    task_id=args.task,
                    arm=arm,
                    run_id=run_id,
                    benchmarks_root=root,
                    dataset_dir=dataset_dir,
                    opb_python=opb_py,
                    model=args.model,
                    timeout_s=suite_timeout,
                    no_server=not args.use_shared_server,
                    cpu_threads=args.cpu_threads,
                    figure_polish_mode=args.polish_mode,
                    skip_post_passes=args.skip_post_passes,
                    seed=args.seed,
                    slurm_host=args.slurm_host,
                    slurm_account=args.slurm_account,
                    slurm_partition=args.slurm_partition,
                    slurm_scratch=args.slurm_scratch,
                    slurm_user=args.slurm_user,
                )
            )
        print(json.dumps(outputs if len(outputs) > 1 else outputs[0], indent=2, default=str))
        all_ok = all(
            bool((o.get("policy_audit") or {}).get("clean"))
            and o.get("exit_code") in (0, 3, 124)
            for o in outputs
        )
        return 0 if all_ok else 1

    parser.error("Specify --smoke-test or --suite openphysics.")


if __name__ == "__main__":
    raise SystemExit(main())
