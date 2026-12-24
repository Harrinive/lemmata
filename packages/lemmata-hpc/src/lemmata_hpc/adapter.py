"""Modular Slurm/SSH adapters (`SrunxHpcAdapter` and `SlurmMcpFallbackAdapter`).

Implements `lemmata_core.protocols.HpcRunnerAdapter` with:
- Host profiles loaded from project `lemmata.yaml` and `srunx.toml` (referencing `~/.ssh/config` aliases only).
- Injectable subprocess runner for 100% offline deterministic unit testing.
- `AuthCircuitBreaker` protection against SSH/MFA lockout storms (`OpenResearch#713`).
- `srunx` Bug 2 container validation/quoting & `sbatch` pre-flight linting before submission.
- UUID-bracketed `sbatch` framing separating confirmed rejection from indeterminate submission.
- `squeue`-first / `sacct`-fallback state queries aggregating `.batch` `MaxRSS`.
- Active lease tracking in `.research/cluster_leases.json` consumed by `lemmata-gc`.
"""

from __future__ import annotations

import contextlib
import inspect
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import tomllib
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from lemmata_core.config import HostProfile, load_lemmata_config
from lemmata_core.models import ClusterJobSpec, ClusterJobStatus, JobState
from lemmata_core.paths import file_lock
from lemmata_core.runs import ArtifactManifest
from pydantic import BaseModel

from lemmata_hpc.circuit_breaker import AuthCircuitBreaker, is_auth_or_mfa_error
from lemmata_hpc.manifest import (
    assert_safe_rsync_argv,
    ensure_outside_synced_mounts,
    record_pulled_checksums,
)
from lemmata_hpc.manifest import plan_selective_pull as build_pull_plan
from lemmata_hpc.safety import (
    format_remote_rsync_path,
    quote_remote_shell_path,
    validate_and_quote_container,
    validate_remote_path,
    validate_sbatch_script,
    validate_ssh_target,
)
from lemmata_hpc.submissions import TERMINAL, SubmissionStore

_JOB_ID_RE = re.compile(r"^[0-9]+(?:_[0-9\[\]\-,:%]+)?$")
_SUBMITTED_JOB_RE = re.compile(r"Submitted batch job\s+([0-9]+(?:_[0-9\[\]\-,:%]+)?)")
_PARSABLE_JOB_RE = re.compile(r"^([0-9]+(?:_[0-9\[\]\-,:%]+)?)(?:;[A-Za-z0-9_.-]+)?$")
_MEM_RSS_RE = re.compile(r"^(\d+(?:\.\d+)?)([KMGTP]?)$", re.IGNORECASE)

DEFAULT_HOST_PROFILES: dict[str, HostProfile] = {}


class ClusterAuthError(RuntimeError):
    """Raised when an SSH/MFA authentication failure trips the cluster circuit breaker."""


class SbatchRejectedError(RuntimeError):
    """Raised when Slurm definitively rejects an `sbatch` submission."""


class SbatchIndeterminateError(RuntimeError):
    """Raised when `sbatch` outcome is indeterminate (NEVER auto-retry to avoid duplicate jobs)."""


class CommandResult(BaseModel):
    """Subprocess execution outcome returned by an injectable `CommandRunner`."""

    returncode: int
    stdout: str = ""
    stderr: str = ""


class _StdinCommandRunner(Protocol):
    def __call__(
        self,
        argv: Sequence[str],
        timeout: int,
        *,
        stdin_text: str | None = None,
    ) -> CommandResult: ...


CommandRunner = Callable[[Sequence[str], int], CommandResult] | _StdinCommandRunner


def default_subprocess_runner(
    argv: Sequence[str],
    timeout: int = 30,
    *,
    stdin_text: str | None = None,
) -> CommandResult:
    """Execute a local/SSH command safely without invoking a shell (`shell=False`)."""
    proc = subprocess.run(
        list(argv),
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    return CommandResult(returncode=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)


def _call_runner(
    runner: CommandRunner,
    argv: Sequence[str],
    timeout: int,
    *,
    stdin_text: str | None = None,
) -> CommandResult:
    """Invoke `runner`, passing `stdin_text` only when provided and supported by `runner`."""
    if stdin_text is None:
        return runner(argv, timeout)
    raw_runner: Any = runner
    try:
        params = inspect.signature(raw_runner).parameters
        accepts_stdin = (
            "stdin_text" in params
            or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        )
    except (TypeError, ValueError):
        accepts_stdin = True
    if accepts_stdin:
        return cast(CommandResult, raw_runner(argv, timeout, stdin_text=stdin_text))
    return cast(CommandResult, raw_runner(argv, timeout))


def _is_placeholder(val: str | None) -> bool:
    return not val or "${" in val


def _prefer_concrete(existing: str | None, candidate: str | None) -> str | None:
    if candidate and not _is_placeholder(candidate):
        return candidate
    if existing:
        return existing
    return candidate or None


def _load_project_profiles(project_root: Path) -> dict[str, HostProfile]:
    """Load optional host profiles from project `lemmata.yaml` and `srunx.toml`."""
    loaded: dict[str, HostProfile] = {}

    harness_path = project_root / "lemmata.yaml"
    if harness_path.is_file():
        try:
            cfg = load_lemmata_config(harness_path)
            for key, prof in cfg.hosts.items():
                loaded[key.strip().lower()] = prof
        except Exception:
            pass

    srunx_path = project_root / "srunx.toml"
    if srunx_path.is_file():
        try:
            data = tomllib.loads(srunx_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        if isinstance(data, dict):
            paths_sec = data.get("paths")
            psec: dict[str, Any] = paths_sec if isinstance(paths_sec, dict) else {}
            remote_work = str(psec.get("remote_work_dir") or "").strip() or None
            remote_scratch = str(psec.get("remote_scratch_dir") or "").strip() or None

            cluster_entries: list[tuple[str, dict[str, Any]]] = []
            raw_single = data.get("cluster")
            if isinstance(raw_single, dict):
                cname = str(raw_single.get("name") or raw_single.get("ssh_alias") or "slurm").strip()
                if cname:
                    cluster_entries.append((cname, raw_single))
            raw_multi = data.get("clusters")
            if isinstance(raw_multi, dict):
                for cname, cfg_item in raw_multi.items():
                    if isinstance(cfg_item, dict):
                        cluster_entries.append((str(cname).strip(), cfg_item))

            for cname, csec in cluster_entries:
                key = cname.lower()
                existing = loaded.get(key) or DEFAULT_HOST_PROFILES.get(key)
                alias_raw = str(csec.get("ssh_alias") or csec.get("hostname") or "").strip() or None
                sched_raw = str(csec.get("scheduler") or "").strip().lower()
                scheduler: Literal["none", "slurm"] = (
                    "none"
                    if sched_raw == "none"
                    else (existing.scheduler if (existing and not sched_raw) else "slurm")
                )
                acct_raw = str(csec.get("account") or "").strip() or None
                part_raw = str(csec.get("partition") or "").strip() or None
                work_raw = str(csec.get("work_root") or remote_work or "").strip() or None
                scratch_raw = str(csec.get("scratch_root") or remote_scratch or "").strip() or None

                loaded[key] = HostProfile(
                    name=existing.name if existing else cname,
                    ssh_alias=_prefer_concrete(existing.ssh_alias if existing else None, alias_raw) or cname,
                    role=existing.role if existing else "compute_cluster",
                    scheduler=scheduler,
                    work_root=_prefer_concrete(existing.work_root if existing else None, work_raw),
                    scratch_root=_prefer_concrete(existing.scratch_root if existing else None, scratch_raw),
                    default_account=_prefer_concrete(
                        existing.default_account if existing else None, acct_raw
                    ),
                    default_partition=_prefer_concrete(
                        existing.default_partition if existing else None, part_raw
                    ),
                    notes=existing.notes if existing else f"Loaded from {srunx_path.name}",
                )

    return loaded


def _parse_submitted_job_id(output: str) -> str | None:
    """Parse Slurm job ID from either standard `Submitted batch job <id>` or `--parsable` output."""
    match = _SUBMITTED_JOB_RE.search(output)
    if match:
        return validate_job_id(match.group(1))
    non_empty = [line.strip() for line in output.splitlines() if line.strip()]
    if len(non_empty) == 1:
        pmatch = _PARSABLE_JOB_RE.fullmatch(non_empty[0])
        if pmatch:
            return validate_job_id(pmatch.group(1))
    return None


def get_host_profile(
    cluster: str,
    custom_profiles: Mapping[str, HostProfile] | None = None,
) -> HostProfile:
    """Resolve a cluster/host profile by case-insensitive name using `~/.ssh/config` aliases only."""
    key = cluster.strip().lower()
    if custom_profiles:
        for k, prof in custom_profiles.items():
            if k.strip().lower() == key or prof.name.strip().lower() == key:
                return prof
    if key in DEFAULT_HOST_PROFILES:
        return DEFAULT_HOST_PROFILES[key]
    return HostProfile(
        name=cluster,
        ssh_alias=cluster,
        role="compute_cluster",
        scheduler="slurm",
    )


def validate_job_id(job_id: str) -> str:
    """Validate Slurm job IDs (including array IDs like `12345_0`) to block command injection."""
    clean = str(job_id).strip()
    if not clean or not _JOB_ID_RE.fullmatch(clean):
        raise ValueError(f"Invalid Slurm job_id: {job_id!r}")
    return clean


def _parse_slurm_state(raw: str) -> JobState:
    head = raw.strip().upper().split()[0] if raw.strip() else ""
    head = head.rstrip("+")
    mapping: dict[str, JobState] = {
        "PD": JobState.PENDING,
        "PENDING": JobState.PENDING,
        "CF": JobState.PENDING,
        "CONFIGURING": JobState.PENDING,
        "R": JobState.RUNNING,
        "RUNNING": JobState.RUNNING,
        "CG": JobState.COMPLETING,
        "COMPLETING": JobState.COMPLETING,
        "CD": JobState.COMPLETED,
        "COMPLETED": JobState.COMPLETED,
        "F": JobState.FAILED,
        "FAILED": JobState.FAILED,
        "NF": JobState.FAILED,
        "NODE_FAIL": JobState.FAILED,
        "CA": JobState.CANCELLED,
        "CANCELLED": JobState.CANCELLED,
        "TO": JobState.TIMEOUT,
        "TIMEOUT": JobState.TIMEOUT,
        "OOM": JobState.OUT_OF_MEMORY,
        "OUT_OF_MEMORY": JobState.OUT_OF_MEMORY,
    }
    return mapping.get(head, JobState.UNKNOWN)


def _parse_rss_mb(raw: str) -> float | None:
    text = raw.strip()
    if not text:
        return None
    m = _MEM_RSS_RE.fullmatch(text)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).upper()
    if unit == "K":
        return val / 1024.0
    if unit == "M":
        return val
    if unit == "G":
        return val * 1024.0
    if unit == "T":
        return val * 1024.0 * 1024.0
    return val / (1024.0 * 1024.0)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class _ClusterLeaseStore:
    """Persist active cluster job leases in `.research/cluster_leases.json` for `lemmata-gc`."""

    def __init__(self, leases_path: Path) -> None:
        self.path = leases_path

    def _load(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and isinstance(data.get("leases"), list):
                return list(data["leases"])
        except (OSError, ValueError):
            pass
        return []

    def _save(self, leases: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"schema_version": 1, "leases": leases}, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            prefix=".cluster_leases.", suffix=".tmp", dir=str(self.path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise

    def record_lease(self, job_id: str, cluster: str, work_dir: str, script_path: str) -> None:
        with file_lock(self.path):
            leases = [
                entry
                for entry in self._load()
                if not (entry.get("job_id") == job_id and entry.get("cluster") == cluster)
            ]
            leases.append(
                {
                    "job_id": job_id,
                    "cluster": cluster,
                    "work_dir": work_dir,
                    "script_path": script_path,
                    "paths": [work_dir, script_path],
                    "active": True,
                    "created_at": _utc_now_iso(),
                }
            )
            self._save(leases)

    def mark_inactive(self, job_id: str, cluster: str) -> None:
        with file_lock(self.path):
            leases = self._load()
            changed = False
            for entry in leases:
                if entry.get("job_id") == job_id and entry.get("cluster") == cluster and entry.get("active", True):
                    entry["active"] = False
                    entry["updated_at"] = _utc_now_iso()
                    changed = True
            if changed:
                self._save(leases)


class _ClusterJobsStore:
    """Persist tracked cluster jobs atomically in `.research/cluster_jobs.json`."""

    def __init__(self, jobs_path: Path) -> None:
        self.path = jobs_path

    def _load(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [dict(item) for item in data if isinstance(item, dict)]
            if isinstance(data, dict) and isinstance(data.get("jobs"), list):
                return [dict(item) for item in data["jobs"] if isinstance(item, dict)]
        except (OSError, ValueError):
            pass
        return []

    def _save(self, jobs: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = (
            json.dumps(
                {"schema_version": 1, "updated_at": _utc_now_iso(), "jobs": jobs},
                indent=2,
            )
            + "\n"
        )
        fd, tmp_name = tempfile.mkstemp(
            prefix=".cluster_jobs.", suffix=".tmp", dir=str(self.path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise

    def upsert_job(
        self,
        status: ClusterJobStatus,
        *,
        work_dir: str | None = None,
        script_path: str | None = None,
        remote_output_dir: str | None = None,
        claim_ids: list[str] | None = None,
    ) -> None:
        cluster_key = status.cluster.strip().lower()
        with file_lock(self.path):
            jobs = [
                entry
                for entry in self._load()
                if not (
                    str(entry.get("job_id", "")) == status.job_id
                    and str(entry.get("cluster", "")).strip().lower() == cluster_key
                )
            ]
            previous = next((row for row in self._load() if str(row.get("job_id")) == status.job_id and str(row.get("cluster", "")).lower() == cluster_key), {})
            record: dict[str, Any] = {
                **previous,
                "job_id": status.job_id,
                "cluster": status.cluster,
                "name": status.name,
                "state": status.state.value,
                "partition": status.partition,
                "elapsed": status.elapsed or "0:00",
                "submitted_at": _utc_now_iso(),
            }
            if work_dir:
                record["work_dir"] = work_dir
            if script_path:
                record["script_path"] = script_path
            if remote_output_dir:
                record["remote_output_dir"] = remote_output_dir
            raw_claims = claim_ids if claim_ids is not None else status.claim_ids
            cleaned_claims = list(
                dict.fromkeys(str(c).strip() for c in (raw_claims or []) if str(c).strip())
            )
            if cleaned_claims:
                record["claim_ids"] = cleaned_claims
            jobs.append(record)
            self._save(jobs)

    def update_state(self, job_id: str, cluster: str, state: JobState) -> None:
        cluster_key = cluster.strip().lower()
        with file_lock(self.path):
            jobs = self._load()
            changed = False
            for entry in jobs:
                if (
                    str(entry.get("job_id", "")) == job_id
                    and str(entry.get("cluster", "")).strip().lower() == cluster_key
                ):
                    entry["state"] = state.value
                    entry["updated_at"] = _utc_now_iso()
                    changed = True
            if changed:
                self._save(jobs)


def _reject_ctrl_chars(value: str, field_name: str) -> str:
    if "\x00" in value or "\n" in value or "\r" in value:
        raise ValueError(f"Control characters not permitted in {field_name}: {value!r}")
    return value


class SrunxHpcAdapter:
    """Modular Slurm/SSH runner implementing `HpcRunnerAdapter` over direct SSH stdin or `srunx` CLI."""

    adapter_id: str = "srunx"

    def __init__(
        self,
        project_root: Path | str = ".",
        *,
        circuit_breaker: AuthCircuitBreaker | None = None,
        runner: CommandRunner | None = None,
        profiles: Mapping[str, HostProfile] | None = None,
        prefer_srunx_cli: bool = False,
        synced_mounts: Sequence[Path | str] | None = None,
        enforce_sbatch_lint: bool = True,
        ssh_timeout: int = 30,
        managed_scope: str | None = None,
    ) -> None:
        self.project_root = Path(project_root)
        self.managed_scope = managed_scope or os.environ.get("LEMMATA_MANAGED_ADMISSION_SCOPE")
        self._submissions = SubmissionStore(self.project_root)
        self.circuit_breaker = circuit_breaker or AuthCircuitBreaker(self.project_root)
        self._runner: CommandRunner = runner or default_subprocess_runner
        if profiles is not None:
            self._custom_profiles: dict[str, HostProfile] = dict(profiles)
        else:
            self._custom_profiles = _load_project_profiles(self.project_root)
        self.prefer_srunx_cli = prefer_srunx_cli
        self.synced_mounts: list[Path] = [Path(p) for p in (synced_mounts or ())]
        self.enforce_sbatch_lint = enforce_sbatch_lint
        self.ssh_timeout = max(5, int(ssh_timeout))
        self._leases = _ClusterLeaseStore(self.project_root / ".research" / "cluster_leases.json")
        self._jobs = _ClusterJobsStore(self.project_root / ".research" / "cluster_jobs.json")

    @property
    def workspace_root(self) -> Path:
        return self.project_root

    @property
    def runner(self) -> CommandRunner:
        return self._runner

    @runner.setter
    def runner(self, value: CommandRunner) -> None:
        self._runner = value

    def list_profiles(self) -> list[HostProfile]:
        """List all configured host profiles (built-in presets merged with project overrides)."""
        merged: dict[str, HostProfile] = dict(DEFAULT_HOST_PROFILES)
        for k, prof in self._custom_profiles.items():
            merged[k.strip().lower()] = prof
        return list(merged.values())

    def get_profile(self, cluster: str) -> HostProfile:
        return get_host_profile(cluster, self._custom_profiles)

    def _use_srunx(self) -> bool:
        return self.prefer_srunx_cli and (
            self._runner is not default_subprocess_runner or shutil.which("srunx") is not None
        )

    def _run_remote(
        self,
        cluster: str,
        remote_cmd: str,
        *,
        stdin_text: str | None = None,
    ) -> CommandResult:
        """Execute a remote command via SSH alias guarded by `AuthCircuitBreaker`."""
        self.circuit_breaker.assert_allowed(cluster)
        profile = self.get_profile(cluster)
        alias = validate_ssh_target(profile.ssh_alias or profile.name)
        argv = [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            f"ConnectTimeout={min(15, self.ssh_timeout)}",
            "--",
            alias,
            remote_cmd,
        ]
        result = _call_runner(self._runner, argv, self.ssh_timeout, stdin_text=stdin_text)
        combined = f"{result.stderr}\n{result.stdout}"
        if result.returncode != 0 and is_auth_or_mfa_error(combined):
            self.circuit_breaker.record_auth_failure(cluster, result.stderr or result.stdout)
            raise ClusterAuthError(
                f"SSH/MFA authentication failed on '{cluster}'; circuit breaker tripped for 15 min: "
                f"{(result.stderr or result.stdout).strip()}"
            )
        if result.returncode == 0:
            self.circuit_breaker.record_success(cluster)
        return result

    def _run_local_transfer(
        self,
        cluster: str,
        argv: Sequence[str],
        *,
        timeout: int | None = None,
    ) -> CommandResult:
        """Execute a guarded local transfer command (e.g. `rsync`) protected by `AuthCircuitBreaker`."""
        assert_safe_rsync_argv(argv)
        self.circuit_breaker.assert_allowed(cluster)
        result = _call_runner(self._runner, list(argv), timeout or self.ssh_timeout)
        combined = f"{result.stderr}\n{result.stdout}"
        if result.returncode != 0 and is_auth_or_mfa_error(combined):
            self.circuit_breaker.record_auth_failure(cluster, result.stderr or result.stdout)
            raise ClusterAuthError(
                f"SSH/MFA authentication failed during transfer on '{cluster}'; "
                f"circuit breaker tripped for 15 min: {(result.stderr or result.stdout).strip()}"
            )
        if result.returncode == 0:
            self.circuit_breaker.record_success(cluster)
        return result

    def _run_srunx_cli(self, cluster: str, args: list[str]) -> CommandResult:
        """Execute an `srunx` CLI subcommand guarded by `AuthCircuitBreaker`."""
        self.circuit_breaker.assert_allowed(cluster)
        argv = ["srunx", *args]
        result = _call_runner(self._runner, argv, self.ssh_timeout)
        combined = f"{result.stderr}\n{result.stdout}"
        if result.returncode != 0 and is_auth_or_mfa_error(combined):
            self.circuit_breaker.record_auth_failure(cluster, result.stderr or result.stdout)
            raise ClusterAuthError(
                f"Authentication failed via srunx on '{cluster}'; circuit breaker tripped: "
                f"{(result.stderr or result.stdout).strip()}"
            )
        if result.returncode == 0:
            self.circuit_breaker.record_success(cluster)
        return result

    def _resolve_local_script(self, script_path: str) -> Path | None:
        raw = Path(script_path).expanduser()
        if raw.is_absolute():
            return raw if raw.is_file() else None
        candidate = self.workspace_root / raw
        if candidate.is_file():
            return candidate
        if raw.is_file():
            return raw
        return None

    def _validate_stage_files(self, stage_files: Sequence[str]) -> list[Path]:
        resolved_files: list[Path] = []
        for raw_entry in stage_files:
            if not isinstance(raw_entry, str) or not raw_entry.strip():
                raise ValueError(f"Invalid empty stage_file path: {raw_entry!r}")
            _reject_ctrl_chars(raw_entry, "stage_files")
            clean = raw_entry.strip()
            if clean.startswith("-"):
                raise ValueError(
                    f"Stage file path must not start with '-' (option injection): {raw_entry!r}"
                )
            p = Path(clean).expanduser()
            if not p.is_absolute():
                if ".." in p.parts:
                    raise ValueError(
                        f"Parent traversal '..' not allowed in relative stage_file: {raw_entry!r}"
                    )
                resolved = (self.workspace_root / p).resolve()
            else:
                resolved = p.resolve()
            if not resolved.is_file():
                raise FileNotFoundError(f"Stage file not found: {resolved}")
            resolved_files.append(resolved)
        return resolved_files

    def _build_sbatch_args(
        self,
        spec: ClusterJobSpec,
        *,
        parsed_directives: Mapping[str, str] | None = None,
        profile: HostProfile | None = None,
        include_script_path: bool = False,
        include_chdir: bool = False,
    ) -> tuple[list[str], str, str]:
        parsed = dict(parsed_directives or {})
        fields_set = set(spec.model_fields_set)

        def _has_directive(*keys: str) -> bool:
            return any(k in parsed for k in keys)

        args: list[str] = ["sbatch"]

        parsed_name = parsed.get("--job-name") or parsed.get("-J")
        spec_name = _reject_ctrl_chars(spec.name, "name").strip()
        if parsed_name:
            if spec_name and spec_name not in (parsed_name, "lemmata-job"):
                args.append(f"--job-name={spec_name}")
                effective_name = spec_name
            else:
                effective_name = parsed_name
        else:
            if spec_name:
                args.append(f"--job-name={spec_name}")
            effective_name = spec_name

        if include_chdir:
            args.append(f"--chdir={spec.work_dir}")

        if "account" in fields_set and spec.account:
            args.append(f"--account={_reject_ctrl_chars(spec.account, 'account')}")
        elif (
            not _has_directive("--account", "-A")
            and profile
            and profile.default_account
            and not _is_placeholder(profile.default_account)
        ):
            args.append(f"--account={_reject_ctrl_chars(profile.default_account, 'account')}")

        parsed_partition = parsed.get("--partition") or parsed.get("-p")
        effective_partition = ""
        if "partition" in fields_set and spec.partition:
            clean_part = _reject_ctrl_chars(spec.partition, "partition")
            args.append(f"--partition={clean_part}")
            effective_partition = clean_part
        elif parsed_partition:
            effective_partition = parsed_partition
        elif profile and profile.default_partition and not _is_placeholder(profile.default_partition):
            clean_part = _reject_ctrl_chars(profile.default_partition, "partition")
            args.append(f"--partition={clean_part}")
            effective_partition = clean_part

        if "nodes" in fields_set:
            args.append(f"--nodes={spec.nodes}")
        if "ntasks" in fields_set:
            args.append(f"--ntasks={spec.ntasks}")
        if "cpus_per_task" in fields_set:
            args.append(f"--cpus-per-task={spec.cpus_per_task}")

        if "mem" in fields_set or (
            parsed_directives is not None
            and not _has_directive("--mem", "--mem-per-cpu", "--mem-per-gpu")
        ):
            args.append(f"--mem={_reject_ctrl_chars(spec.mem, 'mem')}")

        if "time_limit" in fields_set or (
            parsed_directives is not None and not _has_directive("--time", "-t")
        ):
            args.append(f"--time={_reject_ctrl_chars(spec.time_limit, 'time_limit')}")

        if "gpus" in fields_set and spec.gpus:
            gpu_spec = _reject_ctrl_chars(spec.gpus, "gpus").strip()
            args.append(
                f"--gres={gpu_spec}" if gpu_spec.startswith("gpu:") else f"--gres=gpu:{gpu_spec}"
            )

        if spec.container_image:
            quoted_container = validate_and_quote_container(
                spec.container_image,
                mounts=spec.container_mounts,
                env=spec.env,
                runtime="pyxis",
            )
            args.extend(quoted_container.argv)
        elif spec.env:
            # Validate env keys even without container execution.
            validate_and_quote_container("noop.sif", env=spec.env, runtime="apptainer")
            export_pairs = ",".join(f"{k}={v}" for k, v in spec.env.items())
            args.append(f"--export=ALL,{export_pairs}")

        if spec.submission_id:
            args.append(f"--comment=lemmata:{spec.submission_id}")
        if include_script_path:
            args.append(spec.script_path)
        return args, effective_name, effective_partition

    def submit(self, spec: ClusterJobSpec) -> ClusterJobStatus:
        """Persist identity and reservation before any external request; never replay uncertainty."""
        self.circuit_breaker.assert_allowed(spec.cluster)
        identity, record, fresh = self._submissions.reserve(spec, self.managed_scope)
        if not fresh:
            if record.get("status"):
                status = ClusterJobStatus.model_validate(record["status"]).model_copy(update={"state": JobState(record["state"])})
                self._record_submission(status, spec)
                return status.model_copy(update={"state": JobState(record["state"])})
            if record["state"] == "rejected":
                raise SbatchRejectedError(f"Submission {identity} was rejected; use a new identity for a new attempt")
            raise SbatchIndeterminateError(f"Submission {identity} is unresolved; reconcile_submission before any new attempt")
        bound = spec.model_copy(update={"submission_id": identity})
        self._submission_dispatched = False
        try:
            result = self._submit_once(bound).model_copy(update={"submission_id": identity})
        except SbatchRejectedError as exc:
            self._submissions.update(identity, state="rejected", error=str(exc))
            raise SbatchRejectedError(f"Submission {identity}: {exc}") from exc
        except (ValueError, FileNotFoundError) as exc:
            if self._submission_dispatched:
                self._submissions.update(identity, state="unknown", error=str(exc))
                raise SbatchIndeterminateError(f"Submission {identity} outcome unknown: {exc}") from exc
            self._submissions.update(identity, state="rejected", error=str(exc))
            raise
        except ClusterAuthError as exc:
            self._submissions.update(identity, state="unknown", error=str(exc))
            raise
        except Exception as exc:
            self._submissions.update(identity, state="unknown", error=str(exc))
            raise SbatchIndeterminateError(f"Submission {identity} outcome unknown; reconcile_submission: {exc}") from exc
        self._submissions.update(identity, state=result.state.value, job_id=result.job_id, status=result.model_dump(mode="json"))
        self._record_submission(result, spec)
        return result

    def _record_submission(self, status: ClusterJobStatus, spec: ClusterJobSpec) -> None:
        self._leases.record_lease(status.job_id, status.cluster, spec.work_dir, spec.script_path)
        if status.state.value in TERMINAL:
            self._leases.mark_inactive(status.job_id, status.cluster)
        self._jobs.upsert_job(status, work_dir=spec.work_dir, script_path=spec.script_path,
                              remote_output_dir=spec.remote_output_dir, claim_ids=spec.claim_ids)
        if spec.artifact_manifest_path:
            import yaml
            path = Path(spec.artifact_manifest_path)
            path = path if path.is_absolute() else self.workspace_root / path
            manifest = ArtifactManifest.model_validate(yaml.safe_load(path.read_text()))
            manifest = manifest.model_copy(update={"job_id": status.job_id})
            with file_lock(self._jobs.path):
                jobs = self._jobs._load()
                for row in jobs:
                    if (row["cluster"], row["job_id"]) == (status.cluster, status.job_id):
                        row["artifact_manifest"] = manifest.model_dump(mode="json")
                self._jobs._save(jobs)

    def reconcile_submission(self, submission_id: str) -> ClusterJobStatus | None:
        """Resolve identity using exact Slurm Comment metadata in queue and accounting."""
        record = self._submissions.load()['intents'][submission_id]
        spec = ClusterJobSpec.model_validate(record['spec'])
        if record.get('job_id'):
            statuses = self.status([record['job_id']], spec.cluster)
            return statuses[0] if statuses else None
        comment = 'lemmata:' + submission_id
        commands = ["squeue --noheader -u $USER -o '%100i|%T|%200k'",
                    "sacct -n -P -u $USER -S " + shlex.quote(record['created_at'][:10]) + " -o JobIDRaw,State,Comment"]
        matches = {}
        for command in commands:
            response = self._run_remote(spec.cluster, command)
            if response.returncode:
                continue
            for line in response.stdout.splitlines():
                fields = [field.strip() for field in line.strip().split('|')]
                if len(fields) >= 3 and fields[2] == comment and _JOB_ID_RE.fullmatch(fields[0]):
                    matches[fields[0]] = _parse_slurm_state(fields[1])
        if len(matches) != 1:
            if matches:
                raise SbatchIndeterminateError(f'Submission {submission_id} matches multiple scheduler jobs')
            return None  # Missing metadata is uncertainty, never permission to resubmit.
        job_id, state = next(iter(matches.items()))
        status = ClusterJobStatus(job_id=job_id, cluster=spec.cluster, state=state,
                                  submission_id=submission_id, name=spec.name, claim_ids=spec.claim_ids)
        self._submissions.update(submission_id, job_id=job_id, state=state.value, status=status.model_dump(mode='json'))
        self._record_submission(status, spec)
        if state.value in TERMINAL:
            self._leases.mark_inactive(job_id, spec.cluster)
        return status

    def _submit_once(self, spec: ClusterJobSpec) -> ClusterJobStatus:
        """Validate script/paths/container, pipe local script via 1-RTT SSH stdin, and record job+lease."""
        self.circuit_breaker.assert_allowed(spec.cluster)

        safe_work_dir = quote_remote_shell_path(spec.work_dir, field_name="work_dir")
        safe_remote_output_dir = (
            quote_remote_shell_path(spec.remote_output_dir, field_name="remote_output_dir")
            if spec.remote_output_dir
            else None
        )

        local_script = self._resolve_local_script(spec.script_path)
        script_text: str | None = None
        parsed_directives: dict[str, str] | None = None
        if local_script is not None:
            script_text = local_script.read_text(encoding="utf-8")
            lint = validate_sbatch_script(script_text)
            parsed_directives = dict(lint.parsed_directives)
            if self.enforce_sbatch_lint and not lint.passed:
                msgs = "; ".join(f"{e.rule}: {e.message}" for e in lint.errors)
                raise SbatchRejectedError(f"Pre-flight sbatch lint failed: {msgs}")
        else:
            validate_remote_path(spec.script_path, field_name="script_path")

        profile = self.get_profile(spec.cluster)
        use_srunx = self._use_srunx()
        sbatch_args, effective_name, effective_partition = self._build_sbatch_args(
            spec,
            parsed_directives=parsed_directives,
            profile=profile,
            include_script_path=use_srunx,
            include_chdir=use_srunx,
        )

        staged_paths = self._validate_stage_files(spec.stage_files) if spec.stage_files else []
        if staged_paths:
            alias = validate_ssh_target(profile.ssh_alias or profile.name)
            remote_work_rsync = format_remote_rsync_path(spec.work_dir, field_name="work_dir")
            remote_dest = f"{alias}:{remote_work_rsync.rstrip('/')}/"
            stage_argv = [
                "rsync",
                "-az",
                "--timeout=30",
                "-e",
                f"ssh -o BatchMode=yes -o ConnectTimeout={min(15, self.ssh_timeout)}",
                "--",
                *[str(p) for p in staged_paths],
                remote_dest,
            ]
            stage_res = self._run_local_transfer(spec.cluster, stage_argv)
            if stage_res.returncode != 0:
                raise SbatchRejectedError(
                    f"Failed to stage files to '{spec.cluster}' (rc={stage_res.returncode}): "
                    f"{(stage_res.stderr or stage_res.stdout).strip()}"
                )

        if use_srunx:
            self._submission_dispatched = True
            res = self._run_srunx_cli(
                spec.cluster,
                ["sbatch", "--cluster", profile.ssh_alias or spec.cluster, *sbatch_args[1:]],
            )
            if res.returncode != 0:
                if "sbatch: error:" in res.stderr.lower():
                    raise SbatchRejectedError(f"srunx sbatch rejected: {res.stderr.strip()}")
                raise SbatchIndeterminateError(f"srunx transport failed: {res.stderr.strip()}")
            parsed_id = _parse_submitted_job_id(res.stdout)
            if not parsed_id:
                raise SbatchIndeterminateError(
                    f"srunx sbatch returned exit 0 without parseable job ID: {res.stdout!r}"
                )
            job_id = parsed_id
        else:
            token = uuid.uuid4().hex[:12]
            begin_marker = f"__LEMMATA_SBATCH_BEGIN_{token}__"
            end_marker = f"__LEMMATA_SBATCH_END_{token}__"
            quoted_cmd = " ".join(shlex.quote(tok) for tok in sbatch_args)
            if script_text is None:
                safe_remote_script = quote_remote_shell_path(
                    spec.script_path, field_name="script_path"
                )
                quoted_cmd = f"{quoted_cmd} {safe_remote_script}"
            mkdir_targets = [safe_work_dir]
            if safe_remote_output_dir and safe_remote_output_dir != safe_work_dir:
                mkdir_targets.append(safe_remote_output_dir)
            mkdir_expr = " ".join(mkdir_targets)
            bracketed = (
                f"printf '{begin_marker}\\n'; "
                f"mkdir -p {mkdir_expr} && cd {safe_work_dir} && {quoted_cmd}; rc=$?; "
                f"printf '\\n{end_marker}:%d\\n' \"$rc\"; exit \"$rc\""
            )
            self._submission_dispatched = True
            res = self._run_remote(spec.cluster, bracketed, stdin_text=script_text)
            stdout = res.stdout

            if begin_marker not in stdout or f"{end_marker}:" not in stdout:
                # If we got a clear Slurm error before reply truncation, classify cleanly;
                # otherwise refuse auto-retry because sbatch may have succeeded on slurmctld!
                if res.returncode != 0 and "sbatch: error:" in res.stderr.lower():
                    raise SbatchRejectedError(f"Slurm rejected submission: {res.stderr.strip()}")
                raise SbatchIndeterminateError(
                    "Lost or unbracketed sbatch reply; outcome indeterminate — "
                    "check squeue before resubmitting to avoid duplicate cluster runs."
                )

            inner = stdout.split(begin_marker, 1)[1].split(f"{end_marker}:", 1)[0]
            rc_match = re.match(r"([0-9]+)", stdout.split(f"{end_marker}:", 1)[1])
            if not rc_match:
                raise SbatchIndeterminateError("Truncated sbatch terminal status")
            remote_rc = int(rc_match.group(1))
            if remote_rc != 0:
                raise SbatchRejectedError(f"Slurm rejected submission (rc={remote_rc}): {(res.stderr or inner).strip()}")
            parsed_id = _parse_submitted_job_id(inner)
            if not parsed_id:
                raise SbatchIndeterminateError(
                    f"Bracketed sbatch exited 0 without job ID in output: {inner!r}"
                )
            job_id = parsed_id

        cleaned_claims = list(
            dict.fromkeys(str(c).strip() for c in spec.claim_ids if str(c).strip())
        )
        status = ClusterJobStatus(
            job_id=job_id,
            cluster=spec.cluster,
            name=effective_name,
            state=JobState.PENDING,
            partition=effective_partition,
            claim_ids=cleaned_claims,
        )

        return status

    def status(self, job_ids: list[str], cluster: str) -> list[ClusterJobStatus]:
        """Query `squeue` first (authoritative for live jobs), falling back to `sacct` for finished jobs."""
        if not job_ids:
            return []
        validated_ids = [validate_job_id(jid) for jid in job_ids]
        csv_ids = ",".join(validated_ids)

        found: dict[str, ClusterJobStatus] = {}

        # Step 1: `squeue` first, unsetting user formatting env vars (`srunx` pattern).
        squeue_cmd = (
            "env -u SQUEUE_FORMAT -u SQUEUE_SORT "
            f"squeue --noheader -j {shlex.quote(csv_ids)} -o '%i|%j|%T|%P|%M'"
        )
        sq_res = self._run_remote(cluster, squeue_cmd)
        if sq_res.returncode == 0:
            for line in sq_res.stdout.splitlines():
                stripped = line.strip()
                if not stripped or "|" not in stripped:
                    continue
                parts = stripped.split("|")
                if len(parts) < 5:
                    continue
                jid, name, state_raw, partition, elapsed = [p.strip() for p in parts[:5]]
                found[jid] = ClusterJobStatus(
                    job_id=jid,
                    cluster=cluster,
                    name=name,
                    state=_parse_slurm_state(state_raw),
                    partition=partition,
                    elapsed=elapsed,
                )

        # Step 2: Query `sacct` only for job IDs absent from `squeue`, aggregating `.batch` MaxRSS.
        missing_ids = [jid for jid in validated_ids if jid not in found]
        if missing_ids:
            missing_csv = ",".join(missing_ids)
            sacct_cmd = (
                "env -u SACCT_FORMAT "
                f"sacct -n -P --parsable2 -j {shlex.quote(missing_csv)} "
                "-o JobID,JobName,State,Partition,Elapsed,MaxRSS,ExitCode"
            )
            sa_res = self._run_remote(cluster, sacct_cmd)
            if sa_res.returncode == 0:
                rss_by_base: dict[str, float] = {}
                for line in sa_res.stdout.splitlines():
                    stripped = line.strip()
                    if not stripped or "|" not in stripped:
                        continue
                    parts = stripped.split("|")
                    if len(parts) < 7:
                        continue
                    raw_id, name, state_raw, partition, elapsed, rss_raw, exit_code = [
                        p.strip() for p in parts[:7]
                    ]
                    base_id = raw_id.split(".", 1)[0]
                    rss_mb = _parse_rss_mb(rss_raw)
                    if rss_mb is not None:
                        rss_by_base[base_id] = max(rss_by_base.get(base_id, 0.0), rss_mb)

                    if "." not in raw_id:
                        state_enum = _parse_slurm_state(state_raw)
                        found[base_id] = ClusterJobStatus(
                            job_id=base_id,
                            cluster=cluster,
                            name=name,
                            state=state_enum,
                            partition=partition,
                            elapsed=elapsed,
                            max_rss_mb=rss_by_base.get(base_id),
                            exit_code=exit_code or None,
                        )
                        if state_enum in (
                            JobState.COMPLETED,
                            JobState.FAILED,
                            JobState.CANCELLED,
                            JobState.TIMEOUT,
                            JobState.OUT_OF_MEMORY,
                        ):
                            self._leases.mark_inactive(base_id, cluster)

                for base_id, max_rss in rss_by_base.items():
                    if base_id in found:
                        found[base_id] = found[base_id].model_copy(update={"max_rss_mb": max_rss})

        ordered: list[ClusterJobStatus] = []
        for jid in validated_ids:
            ordered.append(
                found.get(jid)
                or ClusterJobStatus(job_id=jid, cluster=cluster, state=JobState.UNKNOWN)
            )
        for result in ordered:
            self._submissions.update_job(cluster, result.job_id, result.state.value)
            self._jobs.update_state(result.job_id, cluster, result.state)
        return ordered

    def cancel(self, job_id: str, cluster: str) -> bool:
        """Cancel a Slurm job safely with validated `job_id` and circuit-breaker guard."""
        clean_id = validate_job_id(job_id)
        if self._use_srunx():
            profile = self.get_profile(cluster)
            res = self._run_srunx_cli(
                cluster, ["scancel", "--cluster", profile.ssh_alias or cluster, clean_id]
            )
        else:
            res = self._run_remote(cluster, f"scancel {shlex.quote(clean_id)}")
        if res.returncode == 0:
            self._leases.mark_inactive(clean_id, cluster)
            self._jobs.update_state(clean_id, cluster, JobState.CANCELLED)
            self._submissions.update_job(cluster, clean_id, "cancelled")
            return True
        return False

    def plan_selective_pull(
        self,
        manifest: ArtifactManifest,
        *,
        cluster: str | None = None,
        remote_files: Sequence[Mapping[str, Any]] | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Build a declarative, non-destructive selective pull plan outside synced code mounts."""
        ssh_alias: str | None = None
        if cluster:
            prof = self.get_profile(cluster)
            ssh_alias = prof.ssh_alias or prof.name
        plan = build_pull_plan(
            manifest,
            remote_files=remote_files,
            ssh_alias=ssh_alias,
            synced_mounts=self.synced_mounts,
            dry_run=dry_run,
        )
        return plan.model_dump(mode="json")

    def _resolve_pull_target(self, local_target_dir: str) -> Path:
        raw = str(local_target_dir).strip()
        if not raw or raw in ("~", "~/", "/") or "\x00" in raw or "\n" in raw or "\r" in raw:
            return ensure_outside_synced_mounts(local_target_dir, synced_mounts=self.synced_mounts)
        p = Path(raw).expanduser()
        candidate = p if p.is_absolute() else (self.workspace_root / p)
        return ensure_outside_synced_mounts(candidate, synced_mounts=self.synced_mounts)

    def execute_selective_pull(
        self,
        manifest: ArtifactManifest,
        *,
        cluster: str = "quest",
    ) -> dict[str, Any]:
        """Stage a selective pull; publish only after a successful receiver exit.

        Receipt files, byte counts and checksums describe this transfer's staged
        files, including any re-received unchanged bytes, never resident files.
        Publication exceptions roll back replaced files. Abrupt process death
        during multi-file publication is not yet a crash-atomic transaction.
        """
        self.circuit_breaker.assert_allowed(cluster)

        target_resolved = self._resolve_pull_target(manifest.local_target_dir)
        effective_manifest = manifest.model_copy(update={"local_target_dir": str(target_resolved)})

        profile = self.get_profile(cluster)
        ssh_alias = profile.ssh_alias or profile.name
        plan = build_pull_plan(
            effective_manifest,
            ssh_alias=ssh_alias,
            synced_mounts=self.synced_mounts,
            dry_run=False,
        )

        rsync_cmd = list(plan.rsync_command)
        if "-e" not in rsync_cmd and "--prune-empty-dirs" in rsync_cmd:
            insert_at = rsync_cmd.index("--prune-empty-dirs") + 1
            rsync_cmd[insert_at:insert_at] = [
                "--timeout=30",
                "-e",
                f"ssh -o BatchMode=yes -o ConnectTimeout={min(15, self.ssh_timeout)}",
            ]
        assert_safe_rsync_argv(rsync_cmd)

        # A failed receiver must never replace published scientific evidence.
        target_resolved.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=".lemmata-pull-", dir=target_resolved.parent,
        ) as stage_name:
            stage = Path(stage_name)
            rsync_cmd[-1] = str(stage) + "/"
            res = self._run_local_transfer(cluster, rsync_cmd)
            if res.returncode != 0:
                reason = (res.stderr or res.stdout or f"rsync exited with code {res.returncode}").strip()
                return {
                    "ok": False,
                    "pulled_files": [],
                    "bytes_pulled": 0,
                    "checksums": {},
                    "local_target_dir": str(target_resolved),
                    "skipped_reason": reason,
                }

            disk_files = sorted(p for p in stage.rglob("*") if p.is_file())
            # Reject links and destination escapes before publishing any file.
            for path in stage.rglob("*"):
                if path.is_symlink():
                    raise ValueError(f"Pull contains unsupported symlink: {path.relative_to(stage)}")
            for path in disk_files:
                destination = target_resolved / path.relative_to(stage)
                if not destination.resolve().is_relative_to(target_resolved):
                    raise ValueError(f"Pull destination escapes target: {destination}")
            updated = record_pulled_checksums(
                effective_manifest.model_copy(update={"recorded_checksums": {}}), stage,
            )
            pulled_files = [p.relative_to(stage).as_posix() for p in disk_files]
            bytes_pulled = sum(p.stat().st_size for p in disk_files)
            target_resolved.mkdir(parents=True, exist_ok=True)
            published: list[tuple[Path, Path | None]] = []
            with tempfile.TemporaryDirectory(prefix=".lemmata-backup-", dir=stage.parent) as backup_name:
                backup = Path(backup_name)
                try:
                    for path in disk_files:
                        rel = path.relative_to(stage)
                        destination = target_resolved / rel
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        previous = None
                        if destination.exists():
                            previous = backup / rel
                            previous.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(destination, previous)
                        os.replace(path, destination)
                        published.append((destination, previous))
                except BaseException:
                    for destination, previous in reversed(published):
                        if previous is None:
                            destination.unlink()
                        else:
                            os.replace(previous, destination)
                    raise

        return {
            "ok": True,
            "job_id": manifest.job_id,
            "cluster": cluster,
            "pulled_files": pulled_files,
            "bytes_pulled": bytes_pulled,
            "checksums": dict(updated.recorded_checksums),
            "local_target_dir": str(target_resolved),
            "skipped_reason": None,
        }


class SlurmMcpFallbackAdapter(SrunxHpcAdapter):
    """Drop-in fallback `HpcRunnerAdapter` skeleton for `Charlie-Z-work/slurm-mcp-server` (MIT).

    The wired invoker must persist the supplied comment in Slurm Comment metadata.
    Reconciliation uses SSH queue/accounting queries; if metadata is unavailable,
    uncertainty remains reserved. Only name/script/work_dir/mem/time are supported
    by this skeleton; other requested resource/staging options fail explicitly.

    Demonstrates the swappable adapter seam: if `ksterx/srunx` ever needs replacement (e.g. on a
    strict Duo/MFA university cluster), swap `lemmata.yaml` `adapters.hpc_runner: slurm-mcp-server`.
    Checks OpenSSH `ControlMaster` locally (`ssh -O check -o ProxyCommand=false -o BatchMode=yes`)
    before any remote MCP call so MFA prompts or lockouts never occur (`OpenResearch#713`).
    """

    adapter_id: str = "slurm-mcp-server"

    def __init__(
        self,
        project_root: Path | str = ".",
        *,
        circuit_breaker: AuthCircuitBreaker | None = None,
        runner: CommandRunner | None = None,
        mcp_invoker: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
        profiles: Mapping[str, HostProfile] | None = None,
        synced_mounts: Sequence[Path | str] | None = None,
    ) -> None:
        super().__init__(project_root, circuit_breaker=circuit_breaker, runner=runner,
                         profiles=profiles, synced_mounts=synced_mounts)
        self._mcp_invoker = mcp_invoker

    @property
    def workspace_root(self) -> Path:
        return self.project_root

    @property
    def runner(self) -> CommandRunner:
        return self._runner

    @runner.setter
    def runner(self, value: CommandRunner) -> None:
        self._runner = value

    def check_control_master(self, cluster: str) -> bool:
        """Verify an active OpenSSH `ControlMaster` socket locally without triggering MFA."""
        profile = get_host_profile(cluster, self._custom_profiles)
        alias = validate_ssh_target(profile.ssh_alias or profile.name)
        argv = [
            "ssh",
            "-O",
            "check",
            "-o",
            "ProxyCommand=false",
            "-o",
            "BatchMode=yes",
            "--",
            alias,
        ]
        res = self._runner(argv, 10)
        return res.returncode == 0

    def _invoke_mcp(self, cluster: str, tool_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.circuit_breaker.assert_allowed(cluster)
        if not self.check_control_master(cluster):
            err = f"No live OpenSSH ControlMaster socket for '{cluster}'; authenticate interactively first."
            self.circuit_breaker.record_auth_failure(cluster, err)
            raise ClusterAuthError(err)
        if self._mcp_invoker is None:
            raise NotImplementedError(
                "SlurmMcpFallbackAdapter requires a wired `slurm-mcp-server` MCP invoker "
                "(see upstream/swap-playbooks/hpc-srunx-to-slurm-mcp-server.md)."
            )
        return self._mcp_invoker(tool_name, payload)

    def _submit_once(self, spec: ClusterJobSpec) -> ClusterJobStatus:
        unsupported = (spec.stage_files or spec.container_image or spec.env or spec.gpus
                       or spec.nodes != 1 or spec.ntasks != 1 or spec.cpus_per_task != 1
                       or spec.account or spec.partition or spec.remote_output_dir)
        if unsupported:
            raise ValueError("MCP fallback supports name/script/work_dir/mem/time_limit only; use Srunx for other resource or staging options")
        if spec.container_image:
            validate_and_quote_container(
                spec.container_image, mounts=spec.container_mounts, env=spec.env, runtime="pyxis"
            )
        self._submission_dispatched = True
        resp = self._invoke_mcp(
            spec.cluster,
            "submit_job",
            {
                "comment": f"lemmata:{spec.submission_id}",
                "cluster": spec.cluster,
                "name": spec.name,
                "script_path": spec.script_path,
                "work_dir": spec.work_dir,
                "mem": spec.mem,
                "time_limit": spec.time_limit,
            },
        )
        if resp.get("rejected") is True:
            raise SbatchRejectedError(str(resp.get("error", "MCP scheduler rejected submission")))
        job_id = validate_job_id(str(resp["job_id"]))
        return ClusterJobStatus(
            job_id=job_id,
            cluster=spec.cluster,
            name=spec.name,
            state=JobState.PENDING,
            partition=spec.partition or "",
            claim_ids=list(dict.fromkeys(str(c).strip() for c in spec.claim_ids if str(c).strip())),
        )

    def status(self, job_ids: list[str], cluster: str) -> list[ClusterJobStatus]:
        validated = [validate_job_id(jid) for jid in job_ids]
        if not validated:
            return []
        resp = self._invoke_mcp(cluster, "get_job_status", {"job_ids": validated})
        rows = resp.get("jobs", [])
        statuses = [
            ClusterJobStatus(
                job_id=str(item["job_id"]),
                cluster=cluster,
                name=str(item.get("name", "")),
                state=_parse_slurm_state(str(item.get("state", "UNKNOWN"))),
                partition=str(item.get("partition", "")),
                elapsed=str(item.get("elapsed", "")),
            )
            for item in rows
        ]

        for status in statuses:
            self._submissions.update_job(cluster, status.job_id, status.state.value)
            self._jobs.update_state(status.job_id, cluster, status.state)
            if status.state.value in TERMINAL:
                self._leases.mark_inactive(status.job_id, cluster)
        return statuses

    def cancel(self, job_id: str, cluster: str) -> bool:
        clean_id = validate_job_id(job_id)
        resp = self._invoke_mcp(cluster, "cancel_job", {"job_id": clean_id})
        cancelled = bool(resp.get("cancelled", False))
        if cancelled:
            self._submissions.update_job(cluster, clean_id, "cancelled")
            self._jobs.update_state(clean_id, cluster, JobState.CANCELLED)
            self._leases.mark_inactive(clean_id, cluster)
        return cancelled

    def plan_selective_pull(self, manifest: ArtifactManifest) -> dict[str, Any]:
        plan = build_pull_plan(manifest, synced_mounts=self.synced_mounts)
        return plan.model_dump(mode="json")

    def execute_selective_pull(
        self,
        manifest: ArtifactManifest,
        *,
        cluster: str = "quest",
    ) -> dict[str, Any]:
        """Forward selective pull execution to the guarded `SrunxHpcAdapter` rsync pipeline."""
        delegate = SrunxHpcAdapter(
            self.project_root,
            circuit_breaker=self.circuit_breaker,
            runner=self._runner,
            profiles=self._custom_profiles if self._custom_profiles else None,
            synced_mounts=self.synced_mounts,
        )
        return delegate.execute_selective_pull(manifest, cluster=cluster)
