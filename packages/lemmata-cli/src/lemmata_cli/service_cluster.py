"""Slurm cluster polling, sidebar status rows, and VS Code launch helpers."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

import yaml
from lemmata_hpc import AuthCircuitBreaker, is_auth_or_mfa_error, validate_ssh_target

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


class _ClusterMixin(_ServiceBase):
    # -----------------------------------------------------------------------
    # 3. VS Code Visual Workbench & Native File Launcher
    # -----------------------------------------------------------------------

    def open_vscode(
        self,
        *,
        path: str | None = None,
        view: str = "knowledge",
        line: int | None = None,
        launch: bool = True,
    ) -> dict[str, Any]:
        """Build a `vscode://lemmata.lemmata/open?...` (or file) URI and launch VS Code cleanly."""
        view_norm = "compute" if str(view).strip().lower() in {"compute", "studies", "matrix"} else "knowledge"
        rel_path: str | None = None
        if path and str(path).strip():
            raw_path = str(path).strip()
            p = Path(raw_path)
            resolved = p.expanduser().resolve() if p.is_absolute() else (self.workspace / p).resolve()
            if not resolved.is_relative_to(self.workspace):
                raise ValueError(f"Refusing to open path outside workspace: {raw_path}")
            rel_path = resolved.relative_to(self.workspace).as_posix()
            uri = _vscode_file_uri(self.workspace, str(resolved), line=line)
        else:
            qs = urllib.parse.urlencode({"workspace": str(self.workspace), "view": view_norm})
            uri = f"vscode://lemmata.lemmata/open?{qs}"

        launched = False
        if launch and os.environ.get("LEMMATA_NO_LAUNCH_VSCODE") != "1":
            try:
                if sys.platform == "darwin" and shutil.which("open"):
                    subprocess.Popen(
                        ["open", uri],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    launched = True
                elif shutil.which("code"):
                    subprocess.Popen(
                        ["code", "--open-url", uri],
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

    # -----------------------------------------------------------------------
    # 4. Cluster / Quest Status & Native Acpira `rows/set`
    # -----------------------------------------------------------------------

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

        # If tracked jobs exist in `.research/cluster_jobs.json`, surface their clusters cleanly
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
        target_names = {c["name"].lower() for c in targets}

        existing_jobs = self._read_tracked_cluster_jobs()
        merged_jobs: list[dict[str, Any]] = [
            j for j in existing_jobs if str(j.get("cluster", "")).lower() not in target_names
        ]

        for c in targets:
            cname = str(c["name"])
            raw_target = str(c.get("hostname") or cname)
            try:
                ssh_target = validate_ssh_target(raw_target)
            except ValueError:
                continue
            chk = breaker.check(cname)
            if not chk.allowed:
                merged_jobs.extend(
                    j for j in existing_jobs if str(j.get("cluster", "")).lower() == cname.lower()
                )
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
                    merged_jobs.extend(
                        j for j in existing_jobs if str(j.get("cluster", "")).lower() == cname.lower()
                    )
                    continue
                breaker.record_success(cname)
                for line in proc.stdout.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    parts = [p.strip() for p in line.split("|")]
                    if len(parts) >= 5 and _JOB_ID_RE.match(parts[0]):
                        norm_state = _normalize_slurm_state(parts[2])
                        merged_jobs.append(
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
            except (OSError, subprocess.SubprocessError) as exc:
                err_txt = str(exc)
                if is_auth_or_mfa_error(err_txt):
                    breaker.record_auth_failure(cname, err_txt[:200])
                merged_jobs.extend(
                    j for j in existing_jobs if str(j.get("cluster", "")).lower() == cname.lower()
                )

        _write_json_safe(
            self.workspace / ".research" / "cluster_jobs.json",
            {"updated_at": _utc_now(), "jobs": merged_jobs},
        )
        return self.get_cluster_status()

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

