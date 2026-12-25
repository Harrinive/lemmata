"""Slurm cluster polling, sidebar status rows, and VS Code launch helpers."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

import yaml
from lemmata_core import file_lock
from lemmata_hpc import (
    AuthCircuitBreaker,
    SrunxHpcAdapter,
    is_auth_or_mfa_error,
    validate_ssh_target,
)

from lemmata_cli.service_base import _ServiceBase
from lemmata_cli.service_formatting import (
    _JOB_ID_RE,
    _normalize_slurm_state,
    _read_json_safe,
    _slurm_to_ui_state,
    _utc_now,
    _vscode_file_uri,
    _write_json_safe,
    detect_configured_clusters,
)
from lemmata_cli.vscode_workspace import (
    find_vscode_cli,
    launch_vscode_target,
    launch_vscode_uri,
    normalize_vscode_view,
    normalize_window_placement,
    pending_vscode_view_path,
    resolve_vscode_workspace_target,
    write_pending_vscode_view,
)


class _ClusterMixin(_ServiceBase):
    def open_vscode(
        self,
        *,
        path: str | None = None,
        view: str = "knowledge",
        line: int | None = None,
        launch: bool = True,
        window: str | None = None,
    ) -> dict[str, Any]:
        """Launch VS Code on the matching multi-folder workspace (or confined file) cleanly."""
        view_norm = normalize_vscode_view(view)
        window_norm = normalize_window_placement(window)

        if path and str(path).strip():
            raw_path = str(path).strip()
            p = Path(raw_path)
            resolved = p.expanduser().resolve() if p.is_absolute() else (self.workspace / p).resolve()
            if not resolved.is_relative_to(self.workspace):
                raise ValueError(f"Refusing to open path outside workspace: {raw_path}")
            rel_path = resolved.relative_to(self.workspace).as_posix()
            uri = _vscode_file_uri(self.workspace, str(resolved), line=line)

            launched = False
            if launch and os.environ.get("LEMMATA_NO_LAUNCH_VSCODE") != "1":
                try:
                    code_cli = find_vscode_cli()
                    if sys.platform == "darwin" and shutil.which("open"):
                        subprocess.Popen(
                            ["open", uri],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        launched = True
                    elif code_cli:
                        subprocess.Popen(
                            [code_cli, "--open-url", uri],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        launched = True
                    elif sys.platform == "win32":
                        os.startfile(uri)
                        launched = True
                    elif shutil.which("xdg-open"):
                        subprocess.Popen(
                            ["xdg-open", uri],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        launched = True
                except OSError:
                    launched = False

            return {
                "ok": True,
                "uri": uri,
                "view": view_norm,
                "path": rel_path,
                "launched": launched,
            }

        target = resolve_vscode_workspace_target(self.workspace)
        pending_path: Path | None = None
        pending_token: str | None = None
        launched = False

        if view_norm == "workspace":
            uri = target.path.as_uri()
            if launch and os.environ.get("LEMMATA_NO_LAUNCH_VSCODE") != "1":
                launched = launch_vscode_target(target)
        else:
            qs_params: dict[str, str] = {
                "workspace": str(self.workspace),
                "view": view_norm,
                "window": window_norm,
            }
            if launch:
                pending = write_pending_vscode_view(
                    self.workspace, view_norm, window=window_norm
                )
                pending_path = pending_vscode_view_path(self.workspace)
                pending_token = pending.token
                qs_params["token"] = pending_token
            qs = urllib.parse.urlencode(qs_params)
            uri = f"vscode://lemmata.lemmata/open?{qs}"
            if launch and os.environ.get("LEMMATA_NO_LAUNCH_VSCODE") != "1":
                target_launched = launch_vscode_target(target)
                uri_launched = launch_vscode_uri(uri)
                launched = target_launched or uri_launched

        result: dict[str, Any] = {
            "ok": True,
            "uri": uri,
            "view": view_norm,
            "window": "main" if view_norm == "workspace" else window_norm,
            "path": None,
            "launched": launched,
            "target": str(target.path),
            "target_kind": target.kind,
            "target_source": target.source,
        }
        if pending_path is not None:
            result["pending_view_path"] = str(pending_path)
        if pending_token is not None:
            result["token"] = pending_token
        return result

    def _read_tracked_cluster_jobs(self) -> list[dict[str, Any]]:
        jobs_raw = _read_json_safe(self.workspace / ".research" / "cluster_jobs.json", [])
        raw_list: list[Any] = (
            jobs_raw
            if isinstance(jobs_raw, list)
            else (jobs_raw.get("jobs", []) if isinstance(jobs_raw, dict) else [])
        )
        out: list[dict[str, Any]] = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            state_norm = _normalize_slurm_state(str(item.get("state") or "pending"))
            enriched = dict(item)
            enriched["state"] = state_norm
            enriched["ui_state"] = _slurm_to_ui_state(state_norm)
            out.append(enriched)
        return out

    def get_cluster_status(self) -> dict[str, Any]:
        """Return clean Cluster status; auto-hides clutter when no cluster is configured or active."""
        configured = detect_configured_clusters(self.workspace)
        jobs = self._read_tracked_cluster_jobs()

        known_names = {str(c["name"]).lower() for c in configured}
        for j in jobs:
            jcluster = str(j.get("cluster") or "slurm").strip() or "slurm"
            if jcluster.lower() not in known_names:
                known_names.add(jcluster.lower())
                configured.append(
                    {
                        "name": jcluster,
                        "source": str(self.workspace / ".research" / "cluster_jobs.json"),
                        "hostname": jcluster,
                        "scheduler": "slurm",
                    }
                )

        if not configured:
            return {
                "configured": False,
                "clusters": [],
                "jobs": [],
                "active_jobs": [],
                "any_tripped": False,
                "manifest": None,
            }

        breaker = AuthCircuitBreaker(self.workspace)
        cluster_cards: list[dict[str, Any]] = []
        any_tripped = False
        for c in configured:
            cname = str(c["name"])
            chk = breaker.check(cname)
            if not chk.allowed:
                any_tripped = True
            cjobs = [j for j in jobs if str(j.get("cluster", cname)).lower() == cname.lower()]
            running = sum(1 for j in cjobs if str(j.get("state", "")).lower() in {"running", "completing"})
            pending = sum(1 for j in cjobs if str(j.get("state", "")).lower() in {"pending", "queued"})
            failed = sum(
                1 for j in cjobs if str(j.get("state", "")).lower() in {"failed", "timeout", "out_of_memory"}
            )
            cluster_cards.append(
                {
                    "name": cname,
                    "display_name": cname[:1].upper() + cname[1:] if cname else "Cluster",
                    "hostname": c.get("hostname", cname),
                    "running": running,
                    "pending": pending,
                    "failed": failed,
                    "total_jobs": len(cjobs),
                    "auth_tripped": not chk.allowed,
                    "cooldown_s": int(chk.remaining_seconds),
                    "last_error": chk.state.last_error if not chk.allowed else "",
                }
            )

        active_jobs = [
            j
            for j in jobs
            if str(j.get("state", "")).lower() not in {"completed", "cancelled"}
        ]

        manifest_path = self.workspace / "artifact_manifest.yaml"
        manifest: dict[str, Any] | None = None
        if manifest_path.is_file():
            try:
                raw_m = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
                if isinstance(raw_m, dict):
                    manifest = raw_m
            except Exception:
                manifest = None

        return {
            "configured": True,
            "clusters": cluster_cards,
            "jobs": jobs[:50],
            "active_jobs": active_jobs[:50],
            "any_tripped": any_tripped,
            "manifest": manifest,
        }

    def poll_cluster_live(self, *, cluster: str | None = None) -> dict[str, Any]:
        """Safely poll configured Slurm cluster via BatchMode SSH guarded by `AuthCircuitBreaker`."""
        status = self.get_cluster_status()
        if not status["configured"]:
            return status

        breaker = AuthCircuitBreaker(self.workspace)
        targets = [c for c in status["clusters"] if not cluster or c["name"] == cluster]
        jobs_path = self.workspace / ".research" / "cluster_jobs.json"

        pre_jobs = self._read_tracked_cluster_jobs()
        polled_by_cluster: dict[str, list[dict[str, Any]]] = {}
        for c in targets:
            cname = str(c["name"])
            raw_target = str(c.get("hostname") or cname)
            try:
                ssh_target = validate_ssh_target(raw_target)
            except ValueError:
                continue
            chk = breaker.check(cname)
            if not chk.allowed:
                continue
            try:
                proc = subprocess.run(
                    [
                        "ssh",
                        "-o",
                        "BatchMode=yes",
                        "-o",
                        "ConnectTimeout=6",
                        "--",
                        ssh_target,
                        "env -u SQUEUE_FORMAT -u SQUEUE_SORT squeue --noheader -u $USER -o '%i|%j|%T|%P|%M'",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=8,
                    check=False,
                )
                combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
                if proc.returncode != 0:
                    if is_auth_or_mfa_error(combined):
                        breaker.record_auth_failure(cname, combined.strip()[:200])
                    continue
                breaker.record_success(cname)
                cluster_rows: list[dict[str, Any]] = []
                for line in proc.stdout.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    parts = [p.strip() for p in line.split("|")]
                    if len(parts) >= 5 and _JOB_ID_RE.match(parts[0]):
                        norm_state = _normalize_slurm_state(parts[2])
                        cluster_rows.append(
                            {
                                "job_id": parts[0],
                                "cluster": cname,
                                "name": parts[1],
                                "state": norm_state,
                                "ui_state": _slurm_to_ui_state(norm_state),
                                "partition": parts[3],
                                "elapsed": parts[4],
                            }
                        )
                # Queue disappearance is not a terminal result: accounting may lag.
                live_ids = {row["job_id"] for row in cluster_rows}
                missing = [str(row["job_id"]) for row in pre_jobs
                           if str(row.get("cluster", "")).lower() == cname.lower()
                           and str(row["job_id"]) not in live_ids
                           and row.get("state") not in {"completed", "failed", "cancelled", "timeout", "out_of_memory"}]
                if missing:
                    for result in SrunxHpcAdapter(self.workspace).status(missing, cname):
                        cluster_rows.append(result.model_dump(mode="json"))
                polled_by_cluster[cname.lower()] = cluster_rows
            except (OSError, subprocess.SubprocessError) as exc:
                err_txt = str(exc)
                if is_auth_or_mfa_error(err_txt):
                    breaker.record_auth_failure(cname, err_txt[:200])

        with file_lock(jobs_path):
            fresh_jobs = self._read_tracked_cluster_jobs()
            fresh_by_key: dict[tuple[str, str], dict[str, Any]] = {
                (str(j.get("cluster", "")).strip().lower(), str(j.get("job_id", "")).strip()): j
                for j in fresh_jobs
                if j.get("job_id")
            }
            succeeded_clusters = set(polled_by_cluster)
            merged_jobs: list[dict[str, Any]] = [
                j
                for j in fresh_jobs
                if str(j.get("cluster", "")).strip().lower() not in succeeded_clusters
            ]
            polled_keys: set[tuple[str, str]] = set()
            for cname_key, rows in polled_by_cluster.items():
                for row in rows:
                    job_key = (cname_key, str(row["job_id"]).strip())
                    polled_keys.add(job_key)
                    prev = fresh_by_key.get(job_key)
                    if prev is not None:
                        row = {**prev, **{k: v for k, v in row.items()
                                        if k in {"job_id", "cluster", "name", "state", "partition", "elapsed", "ui_state"}}}
                    merged_jobs.append(row)
            for j in fresh_jobs:
                job_id = str(j.get("job_id", "")).strip()
                cname_key = str(j.get("cluster", "")).strip().lower()
                if (
                    cname_key in succeeded_clusters
                    and job_id
                    and (cname_key, job_id) not in polled_keys
                ):
                    merged_jobs.append(j)
            _write_json_safe(
                jobs_path,
                {"updated_at": _utc_now(), "jobs": merged_jobs},
            )
        return self.get_cluster_status()

    def pull_completed_cluster_jobs(self) -> dict[str, Any]:
        """Retry job-associated transfers until accepted, serialized across scheduler ticks."""
        from lemmata_core.runs import ArtifactManifest

        jobs_path = self.workspace / ".research" / "cluster_jobs.json"
        results = []
        with file_lock(self.workspace / ".research" / "cluster_pulls"):
            for row in self._read_tracked_cluster_jobs():
                if row.get("state") != "completed" or row.get("pull_state") == "completed":
                    continue
                data = row.get("artifact_manifest")
                if not isinstance(data, dict) or str(data.get("job_id")) != str(row["job_id"]):
                    continue
                cluster = str(row["cluster"])
                try:
                    manifest = ArtifactManifest.model_validate(data)
                    transfer_id = hashlib.sha256(json.dumps(
                        [cluster, row["job_id"], manifest.model_dump(mode="json")], sort_keys=True,
                    ).encode()).hexdigest()
                    result = SrunxHpcAdapter(self.workspace).execute_selective_pull(
                        manifest, cluster=cluster, transfer_id=transfer_id,
                    )
                except Exception as exc:
                    result = {"ok": False, "error": str(exc)}
                with file_lock(jobs_path):
                    jobs = self._read_tracked_cluster_jobs()
                    for current in jobs:
                        if (current.get("cluster"), current.get("job_id")) == (cluster, row["job_id"]):
                            current["pull_state"] = "completed" if result.get("ok") else "pending"
                            current["pull_result"] = result
                    _write_json_safe(jobs_path, {"jobs": jobs, "updated_at": _utc_now()})
                results.append({"cluster": cluster, "job_id": row["job_id"], **result})
        return {"results": results}

    def build_native_sidebar_groups(self) -> list[dict[str, Any]]:
        """Build Acpira `rows/set` payload (`groups`) showing only active/tripped cluster rows."""
        status = self.get_cluster_status()
        if not status["configured"]:
            return []
        rows: list[dict[str, Any]] = []
        for c in status["clusters"]:
            display_name = str(c.get("display_name") or c["name"])
            if c["auth_tripped"]:
                rows.append(
                    {
                        "id": f"cluster:{c['name']}",
                        "title": f"{display_name} — SSH auth paused",
                        "suffix": f"{c['cooldown_s']}s",
                        "suffixTone": "warn",
                        "state": "locked",
                    }
                )
            elif c["running"] > 0 or c["pending"] > 0 or c["failed"] > 0:
                state = "error" if c["failed"] else ("working" if c["running"] else "waiting")
                suffix_parts = []
                if c["running"]:
                    suffix_parts.append(f"{c['running']} working")
                if c["pending"]:
                    suffix_parts.append(f"{c['pending']} waiting")
                if c["failed"]:
                    suffix_parts.append(f"{c['failed']} failed")
                rows.append(
                    {
                        "id": f"cluster:{c['name']}",
                        "title": display_name,
                        "suffix": " · ".join(suffix_parts),
                        "suffixTone": "warn" if c["failed"] else "muted",
                        "state": state,
                    }
                )
        if not rows:
            return []
        return [{"folder": str(self.workspace), "rows": rows}]

