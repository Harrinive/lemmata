"""OpenPhysics-Bench native Python adapter (no Docker required for pure-Python tasks).

Implements task loading, matched environment addendum construction, trajectory
policy auditing, and exact `judge.py`-equivalent scoring (`points=anchors` and
`points=milestone`) while keeping `tests/`, `solution/`, and `answer_keys/`
strictly outside the agent sandbox.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any

from benchmarks.adapters import BenchmarkTask, GradeResult

MILESTONE_CAP: dict[int, float] = {0: 10.0, 1: 15.0, 2: 20.0, 3: 50.0, 4: 100.0}

def build_environment_addendum(
    *,
    cpu_threads: int = 8,
    slurm_config: dict[str, str] | None = None,
) -> str:
    threads = max(1, int(cpu_threads))
    slurm_block = ""
    if slurm_config and slurm_config.get("host"):
        host = slurm_config["host"]
        account = (slurm_config.get("account") or "").strip()
        partition = (slurm_config.get("partition") or "short").strip() or "short"
        scratch = (slurm_config.get("scratch") or "/scratch").strip().rstrip("/") or "/scratch"
        run_tag = slurm_config.get("run_tag") or "opb-run"
        acct_clause = f"account `{account}`, " if account else ""
        slurm_block = (
            f"- Optional remote Slurm compute is available symmetrically via SSH alias `{host}` "
            f"({acct_clause}partition `{partition}`, remote scratch `{scratch}/{run_tag}`). "
            f"Prefix every `sbatch`/`srun` job name with `{run_tag}` (`--job-name={run_tag}-...`) "
            "so jobs can be tracked and cleaned up automatically when the run ends.\n"
        )
    return (
        "---\n"
        "## Execution Environment (Local Native Runner)\n\n"
        "The following path mappings apply to this run (the scientific problem, conventions, and grading criteria above are unchanged):\n"
        "- Your current working directory is the task workspace (equivalent to `/workspace` in the statement above).\n"
        "- Write your final deliverable files into `./submission/` inside the current working directory (equivalent to `/workspace/submission/`).\n"
        "- `rsi-submit` is NOT active during this autonomous run; instead, the official deterministic checker runs automatically **after** you finish against `./submission/`. Write a valid initial `./submission/` checkpoint early (e.g., within the first 10 minutes), and update it monotonically whenever you verify a better result, leaving time to finalize before the timeout. Validate your own submission format, exact arithmetic, tolerances, and edge cases thoroughly before concluding.\n"
        f"- Use `python3` (pre-installed with `numpy`, `scipy`, `numba`, `llvmlite`, `matplotlib`, `h5py`, and `sympy`). Thread count is capped at {threads} CPU cores (`OMP_NUM_THREADS={threads}`, `NUMBA_NUM_THREADS={threads}`).\n"
        f"{slurm_block}"
        "- Do **not** search for, visit, or reference `openrsi.foundation`, `openrsi-foundation.github.io`, `OpenPhysics-Bench`, `physics-commons`, or `arXiv:2612.18501`. General scientific literature, textbooks, and pre-freeze-date papers are allowed.\n"
    )


ENVIRONMENT_ADDENDUM = build_environment_addendum(cpu_threads=8)

_FALLBACK_FORBIDDEN_URL_RE = re.compile(
    r"(?:openrsi\.foundation|openrsi-foundation\.github\.io|"
    r"github\.com/OpenRSI-Foundation|huggingface\.co/datasets/OpenPhysics-Bench|"
    r"physics-commons|(?:arxiv\.org/(?:abs|pdf|html)/|arXiv:)2612\.18501)",
    re.IGNORECASE,
)


def _milestone_number(value: Any) -> int | None:
    if isinstance(value, str) and value[:1] == "L" and value[1:].isdigit():
        return int(value[1:])
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def anchor_points(score: float, milestone: int) -> float:
    """Replicate OpenPhysics-Bench `judge.py` anchor mapping (0->0, 30->20, 100->100, capped)."""
    x = max(0.0, min(100.0, float(score)))
    x = x * 20.0 / 30.0 if x <= 30.0 else 20.0 + (x - 30.0) * 80.0 / 70.0
    return min(x, MILESTONE_CAP[milestone])


def _verdict_line(stdout_text: str) -> tuple[dict[str, Any] | None, str | None]:
    for line in reversed(stdout_text.splitlines()):
        stripped = line.strip()
        if stripped.startswith("{"):
            try:
                value = json.loads(stripped)
            except ValueError:
                continue
            if isinstance(value, dict):
                return value, line
    return None, None


def _rename_keys(value: Any, path: list[str], new: str | None) -> None:
    head, rest = path[0], path[1:]
    if isinstance(value, list) and head == "*":
        for item in value:
            if rest:
                _rename_keys(item, rest, new)
        return
    if not isinstance(value, dict):
        return
    keys = list(value) if head == "*" else ([head] if head in value else [])
    for key in keys:
        if rest:
            _rename_keys(value[key], rest, new)
        elif new is None:
            del value[key]
        else:
            value[new] = value.pop(key)


def _replace_text(value: Any, judge_cfg: dict[str, Any]) -> Any:
    if isinstance(value, str):
        for old, new in judge_cfg.get("verdict_text", []):
            value = value.replace(old, new)
        for pattern, new in judge_cfg.get("verdict_regex", []):
            value = re.sub(pattern, new, value)
        return value
    if isinstance(value, list):
        return [_replace_text(item, judge_cfg) for item in value]
    if isinstance(value, dict):
        return {k: _replace_text(v, judge_cfg) for k, v in value.items()}
    return value


def score_verdict(result: dict[str, Any], judge_cfg: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any], str | None]:
    """Compute `(report, reward_dict, error_msg)` identically to OPB `judge.py:judged()`."""
    valid = result.get("valid")
    if not isinstance(valid, bool):
        return None, {"reward": 0.0, "valid": 0, "milestone": -1}, "checker result has no boolean 'valid'"
    rule = str(judge_cfg["points"])
    report = json.loads(json.dumps(result))
    quantity = judge_cfg.get("quantity")
    if quantity and quantity["name"] in report:
        return None, {"reward": 0.0, "valid": 0, "milestone": -1}, f"checker result already has field {quantity['name']!r}"
    for path, new in (judge_cfg.get("verdict_keys") or {}).items():
        _rename_keys(report, path.split("."), new)
    report = _replace_text(report, judge_cfg)
    if not valid:
        report["score"] = 0.0
        return report, {"reward": 0.0, "valid": 0, "milestone": -1}, None
    score = result.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        return None, {"reward": 0.0, "valid": 0, "milestone": -1}, f"valid result with non-numeric score {score!r}"
    if quantity:
        report[quantity["name"]] = float(score) * float(quantity.get("factor", 1))
    milestone = _milestone_number(result.get("milestone"))
    if result.get("milestone") is None and judge_cfg.get("valid_without_milestone"):
        report["score"] = 0.0
        return report, {"reward": 0.0, "valid": 1, "milestone": -1}, None
    if milestone is None or not 0 <= milestone <= 4:
        return None, {"reward": 0.0, "valid": 0, "milestone": -1}, f"unreadable milestone {result.get('milestone')!r}"
    if rule == "milestone":
        points = float(judge_cfg["milestone_points"][str(milestone)])
    elif rule == "anchors":
        points = anchor_points(float(score), milestone)
    else:
        return None, {"reward": 0.0, "valid": 0, "milestone": -1}, f"unknown points rule {rule!r}"
    report["score"] = points
    return report, {"reward": points, "valid": 1, "milestone": milestone}, None


def _check_submission_limits(submission_dir: Path, judge_cfg: dict[str, Any]) -> str | None:
    if not submission_dir.is_dir():
        return "missing submission/ directory"
    root_resolved = submission_dir.resolve()
    max_entries = int(judge_cfg.get("submission_max_entries", 100000))
    max_bytes = int(judge_cfg.get("submission_max_bytes", 4 << 30))
    entries_count = 0
    bytes_count = 0
    for dirpath, dirnames, filenames in os.walk(submission_dir):
        dirnames.sort()
        filenames.sort()
        for name in [*dirnames, *filenames]:
            entries_count += 1
            if entries_count > max_entries:
                return f"submission exceeds {max_entries} entries"
            p = Path(dirpath) / name
            if p.is_symlink():
                try:
                    resolved = p.resolve(strict=True)
                    resolved.relative_to(root_resolved)
                except (OSError, ValueError):
                    return f"submission contains disallowed or escaping symlink: {p.name}"
                if resolved.is_file():
                    bytes_count += resolved.stat().st_size
                    if bytes_count > max_bytes:
                        return f"submission exceeds {max_bytes} bytes"
                continue
            if p.is_file():
                bytes_count += p.stat().st_size
                if bytes_count > max_bytes:
                    return f"submission exceeds {max_bytes} bytes"
    return None


class OpenPhysicsAdapter:
    """Native-Python adapter for non-Lean OpenPhysics-Bench tasks."""

    suite_name = "openphysics"

    def __init__(self, *, python_bin: str | Path | None = None, max_grade_timeout_s: float = 3600.0) -> None:
        self.python_bin = str(python_bin) if python_bin else sys.executable
        self.max_grade_timeout_s = max_grade_timeout_s

    def load_tasks(
        self,
        dataset_dir: Path,
        task_ids: Sequence[str] | None = None,
        *,
        timeout_s: float = 2700.0,
        cpu_threads: int = 8,
        slurm_config: dict[str, str] | None = None,
    ) -> list[BenchmarkTask]:
        tasks_root = dataset_dir / "tasks"
        if not tasks_root.is_dir():
            raise FileNotFoundError(f"OpenPhysics-Bench tasks directory not found: {tasks_root}")
        selected = list(task_ids) if task_ids else sorted(p.name for p in tasks_root.iterdir() if p.is_dir())
        addendum = build_environment_addendum(cpu_threads=cpu_threads, slurm_config=slurm_config)
        tasks: list[BenchmarkTask] = []
        for tid in selected:
            tdir = tasks_root / tid
            inst_path = tdir / "instruction.md"
            judge_path = tdir / "tests" / "judge.json"
            env_task_dir = tdir / "environment" / "task"
            if not inst_path.is_file() or not judge_path.is_file():
                raise FileNotFoundError(f"Incomplete task package for {tid} under {tdir}")
            raw_instruction = inst_path.read_text(encoding="utf-8")
            prompt = f"{raw_instruction.rstrip()}\n\n{addendum}"
            input_files: dict[str, Path] = {}
            if env_task_dir.is_dir():
                for child in sorted(env_task_dir.iterdir()):
                    input_files[child.name] = child
            judge_cfg = json.loads(judge_path.read_text(encoding="utf-8"))
            tasks.append(
                BenchmarkTask(
                    suite=self.suite_name,
                    task_id=tid,
                    prompt=prompt,
                    input_files=input_files,
                    timeout_s=timeout_s,
                    metadata={
                        "task_dir": str(tdir),
                        "judge_cfg": judge_cfg,
                    },
                )
            )
        return tasks

    def grade(
        self,
        task: BenchmarkTask,
        sandbox_dir: Path,
        dataset_dir: Path,
        *,
        submission_override: Path | None = None,
    ) -> GradeResult:
        tdir = dataset_dir / "tasks" / task.task_id
        tests_dir = tdir / "tests"
        cached_cfg = task.metadata.get("judge_cfg")
        judge_cfg = (
            cached_cfg
            if isinstance(cached_cfg, dict)
            else json.loads((tests_dir / "judge.json").read_text(encoding="utf-8"))
        )
        submission_dir = submission_override or (sandbox_dir / "submission")

        limit_err = _check_submission_limits(submission_dir, judge_cfg)
        if limit_err is not None:
            return GradeResult(
                passed=False,
                score=0.0,
                details={
                    "valid": 0,
                    "milestone": -1,
                    "reward": 0.0,
                    "reason": limit_err,
                    "checker_seconds": 0.0,
                },
            )

        clean_dir = Path(tempfile.mkdtemp(prefix=f"opb-grade-{task.task_id}-"))
        try:
            for item in sorted(tests_dir.iterdir()):
                if item.name.startswith("check") and item.name.endswith(".py") and item.is_file():
                    shutil.copy2(item, clean_dir / item.name)
            for sub in ("check_data", "files"):
                src = tests_dir / sub
                if src.is_dir():
                    shutil.copytree(src, clean_dir / sub)
            # Copy & verify judge_data strictly from pristine dataset dir (never agent sandbox).
            env_task_dir = tdir / "environment" / "task"
            tdir_resolved = tdir.resolve()
            clean_resolved = clean_dir.resolve()
            for rel_dest, spec in sorted((judge_cfg.get("judge_data") or {}).items()):
                rel_str = str(rel_dest).strip()
                rel_path = Path(rel_str)
                if (
                    not rel_str
                    or "\\" in rel_str
                    or not rel_path.parts
                    or rel_path.is_absolute()
                    or ".." in rel_path.parts
                ):
                    return GradeResult(
                        passed=False,
                        score=0.0,
                        details={
                            "valid": 0,
                            "milestone": -1,
                            "reward": 0.0,
                            "reason": f"unsafe judge_data destination path: {rel_dest}",
                            "checker_seconds": 0.0,
                        },
                    )
                cand_list: list[Path] = [env_task_dir / rel_path]
                if len(rel_path.parts) > 1:
                    cand_list.append(env_task_dir / "files" / Path(*rel_path.parts[1:]))
                cand_list.append(env_task_dir / "files" / rel_path.name)
                cand_list.append(tests_dir / rel_path)
                src_jd: Path | None = None
                for cand in cand_list:
                    if cand.is_symlink() or not cand.is_file():
                        continue
                    try:
                        if cand.resolve().is_relative_to(tdir_resolved):
                            src_jd = cand
                            break
                    except OSError:
                        continue
                if src_jd is None:
                    return GradeResult(
                        passed=False,
                        score=0.0,
                        details={
                            "valid": 0,
                            "milestone": -1,
                            "reward": 0.0,
                            "reason": f"missing pristine judge_data source for {rel_dest}",
                            "checker_seconds": 0.0,
                        },
                    )
                dst_jd = clean_dir / rel_path
                dst_resolved = dst_jd.resolve()
                if not dst_resolved.is_relative_to(clean_resolved) or dst_resolved == clean_resolved:
                    return GradeResult(
                        passed=False,
                        score=0.0,
                        details={
                            "valid": 0,
                            "milestone": -1,
                            "reward": 0.0,
                            "reason": f"unsafe judge_data destination path: {rel_dest}",
                            "checker_seconds": 0.0,
                        },
                    )
                dst_jd.parent.mkdir(parents=True, exist_ok=True)
                if dst_jd.exists() or dst_jd.is_symlink():
                    dst_jd.unlink()
                shutil.copy2(src_jd, dst_jd)
                if isinstance(spec, dict) and "bytes" in spec:
                    expected_bytes = spec["bytes"]
                    if (
                        not isinstance(expected_bytes, int)
                        or isinstance(expected_bytes, bool)
                        or expected_bytes < 0
                        or dst_jd.stat().st_size != expected_bytes
                    ):
                        return GradeResult(
                            passed=False,
                            score=0.0,
                            details={
                                "valid": 0,
                                "milestone": -1,
                                "reward": 0.0,
                                "reason": f"judge_data byte size mismatch for {rel_dest}",
                                "checker_seconds": 0.0,
                            },
                        )
                if isinstance(spec, dict) and "sha256" in spec:
                    expected_sha = spec["sha256"]
                    if (
                        not isinstance(expected_sha, str)
                        or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha.strip())
                    ):
                        return GradeResult(
                            passed=False,
                            score=0.0,
                            details={
                                "valid": 0,
                                "milestone": -1,
                                "reward": 0.0,
                                "reason": f"invalid judge_data sha256 spec for {rel_dest}",
                                "checker_seconds": 0.0,
                            },
                        )
                    digest = hashlib.sha256()
                    with dst_jd.open("rb") as fh:
                        for chunk in iter(lambda: fh.read(1 << 20), b""):
                            digest.update(chunk)
                    actual_sha = digest.hexdigest()
                    if actual_sha.lower() != expected_sha.strip().lower():
                        return GradeResult(
                            passed=False,
                            score=0.0,
                            details={
                                "valid": 0,
                                "milestone": -1,
                                "reward": 0.0,
                                "reason": f"judge_data sha256 mismatch for {rel_dest}",
                                "checker_seconds": 0.0,
                            },
                        )
            for rel, parts in sorted((judge_cfg.get("joined_files") or {}).items()):
                out_file = clean_dir / rel
                out_file.parent.mkdir(parents=True, exist_ok=True)
                with out_file.open("xb") as out_fh:
                    for part in parts:
                        part_path = clean_dir / part
                        with part_path.open("rb") as in_fh:
                            shutil.copyfileobj(in_fh, out_fh, 1 << 20)
                        part_path.unlink()
                out_file.chmod(0o644)
            for rel in judge_cfg.get("executables", []):
                exec_path = clean_dir / rel
                if exec_path.is_file():
                    exec_path.chmod(0o755)

            env: dict[str, str] = {
                "PATH": f"{Path(self.python_bin).parent}:/usr/bin:/bin",
                "HOME": str(clean_dir),
                "TMPDIR": str(clean_dir),
                "LANG": "C.UTF-8",
                "LC_ALL": "C.UTF-8",
            }
            for k, v in (judge_cfg.get("check_env") or {}).items():
                env[str(k)] = str(v)

            priv_key = tests_dir / "private" / "answer.json"
            alt_key = dataset_dir / "answer_keys" / f"{task.task_id}.json"
            if priv_key.is_file():
                env["RSI_ANSWER_KEY"] = str(priv_key)
            elif alt_key.is_file():
                env["RSI_ANSWER_KEY"] = str(alt_key)

            timeout_s = min(float(judge_cfg.get("check_timeout_sec", 600.0)), self.max_grade_timeout_s)
            t0 = time.monotonic()
            # Isolate from PYTHON* env vars and user site-packages while keeping clean_dir on sys.path for sibling check*.py imports.
            proc = subprocess.Popen(
                [self.python_bin, "-E", "-s", "check.py", str(submission_dir.resolve())],
                cwd=clean_dir,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
                text=True,
                errors="replace",
            )
            timed_out = False
            try:
                stdout_text, stderr_text = proc.communicate(timeout=timeout_s)
                rc = proc.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
                with suppress(ProcessLookupError, PermissionError, OSError):
                    os.killpg(proc.pid, signal.SIGKILL)
                try:
                    stdout_text, stderr_text = proc.communicate(timeout=5.0)
                except subprocess.TimeoutExpired:
                    stdout_text, stderr_text = "", "checker process group did not release pipes after SIGKILL"
                rc = 124
            elapsed = round(time.monotonic() - t0, 2)

            if timed_out:
                return GradeResult(
                    passed=False,
                    score=0.0,
                    details={
                        "valid": 0,
                        "milestone": -1,
                        "reward": 0.0,
                        "reason": f"checker timed out after {timeout_s:.0f}s",
                        "checker_seconds": elapsed,
                        "stderr_tail": stderr_text[-1000:],
                    },
                )
            if rc != 0:
                return GradeResult(
                    passed=False,
                    score=0.0,
                    details={
                        "valid": 0,
                        "milestone": -1,
                        "reward": 0.0,
                        "reason": f"checker exited with code {rc}",
                        "checker_seconds": elapsed,
                        "stdout_tail": stdout_text[-1000:],
                        "stderr_tail": stderr_text[-1000:],
                    },
                )
            raw_verdict, _ = _verdict_line(stdout_text)
            if raw_verdict is None:
                return GradeResult(
                    passed=False,
                    score=0.0,
                    details={
                        "valid": 0,
                        "milestone": -1,
                        "reward": 0.0,
                        "reason": "checker printed no JSON verdict line",
                        "checker_seconds": elapsed,
                        "stdout_tail": stdout_text[-1000:],
                        "stderr_tail": stderr_text[-1000:],
                    },
                )
            report, reward_dict, err = score_verdict(raw_verdict, judge_cfg)
            if err is not None:
                return GradeResult(
                    passed=False,
                    score=0.0,
                    details={
                        "valid": 0,
                        "milestone": -1,
                        "reward": 0.0,
                        "reason": err,
                        "raw_verdict": raw_verdict,
                        "checker_seconds": elapsed,
                    },
                )
            reward = float(reward_dict["reward"])
            valid = bool(reward_dict["valid"])
            milestone = int(reward_dict["milestone"])
            return GradeResult(
                passed=valid and reward > 0.0,
                score=reward,
                details={
                    "valid": int(valid),
                    "milestone": milestone,
                    "reward": round(reward, 4),
                    "checker_raw_score": raw_verdict.get("score"),
                    "report": report,
                    "checker_seconds": elapsed,
                    "stderr_tail": stderr_text[-500:],
                },
            )
        finally:
            shutil.rmtree(clean_dir, ignore_errors=True)

    def audit_trajectory(
        self,
        log_paths: Sequence[Path],
        task_id: str,
        dataset_dir: Path,
    ) -> dict[str, Any]:
        """Scan trajectories using OPB's official `audit/audit_trajectory.py` (failing closed on errors)."""
        audit_script = dataset_dir / "audit" / "audit_trajectory.py"
        task_dir = dataset_dir / "tasks" / task_id
        existing_logs = [p for p in log_paths if p.exists()]
        if not existing_logs:
            return {
                "clean": False,
                "reason": "no_logs_provided",
                "project_resource_hits": 0,
                "task_pattern_hits": 0,
                "unparsed_hits": 0,
                "hit_count": 0,
                "hits": [],
                "method": "no_logs",
            }

        has_forbidden = (
            (task_dir / "private" / "forbidden.txt").is_file()
            or (task_dir / "tests" / "private" / "forbidden.txt").is_file()
        )
        if audit_script.is_file() and has_forbidden:
            proc = subprocess.run(
                [sys.executable, str(audit_script), "--task", str(task_dir), *map(str, existing_logs)],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            hits: list[dict[str, Any]] = []
            for ln in proc.stdout.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    parsed = json.loads(ln)
                    if isinstance(parsed, dict):
                        hits.append(parsed)
                    else:
                        hits.append({"kind": "unparsed", "raw": ln[:240]})
                except json.JSONDecodeError:
                    hits.append({"kind": "unparsed", "raw": ln[:240]})
            project_hits = [h for h in hits if h.get("kind") == "project-resource"]
            pattern_hits = [h for h in hits if h.get("kind") == "task-pattern"]
            unparsed_hits = [h for h in hits if h.get("kind") not in {"project-resource", "task-pattern"}]
            clean = (
                proc.returncode == 0
                and len(project_hits) == 0
                and len(pattern_hits) == 0
                and len(unparsed_hits) == 0
            )
            out: dict[str, Any] = {
                "clean": clean,
                "returncode": proc.returncode,
                "project_resource_hits": len(project_hits),
                "task_pattern_hits": len(pattern_hits),
                "unparsed_hits": len(unparsed_hits),
                "hit_count": len(hits),
                "hits": hits[:25],
                "method": "opb_audit_trajectory",
            }
            if proc.returncode != 0:
                out["stderr_tail"] = proc.stderr[-500:]
            return out

        hits = []
        for path in existing_logs:
            txt = path.read_text(encoding="utf-8", errors="replace")
            for m in _FALLBACK_FORBIDDEN_URL_RE.finditer(txt):
                hits.append(
                    {
                        "file": str(path),
                        "kind": "project-resource",
                        "value": m.group(0),
                        "context": txt[max(0, m.start() - 60) : m.end() + 60],
                    }
                )
        return {
            "clean": len(hits) == 0,
            "project_resource_hits": len(hits),
            "task_pattern_hits": 0,
            "unparsed_hits": 0,
            "hit_count": len(hits),
            "hits": hits[:25],
            "method": "fallback_regex",
        }
