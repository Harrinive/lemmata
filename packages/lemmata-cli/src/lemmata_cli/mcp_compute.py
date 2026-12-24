"""Simulation study logging, inspection, and Slurm cluster MCP tools."""

from __future__ import annotations

import ast
import contextlib
import json
import os
import re
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from lemmata_core import (
    ArtifactManifest,
    ClusterJobSpec,
    Hdf5SliceRequest,
    HealthStatus,
    ParameterSplit,
    RunCard,
    RunProgress,
    RunStatus,
    normalize_prose_escapes,
)
from lemmata_hpc import (
    ClusterAuthError,
    SbatchIndeterminateError,
    SbatchRejectedError,
    SrunxHpcAdapter,
    validate_sbatch_script,
)
from lemmata_runs import LemmataRunStore, LocalHdf5Adapter, hash_python_files

from lemmata_cli.mcp_schemas import (
    _BOUNDARY_ERRORS,
    _FIGURE_SUFFIXES,
    _SAVEFIG_RE,
    _boundary_error,
    _rel_workspace_path,
    _resolve_workspace,
)
from lemmata_cli.workbench_service import (
    WorkbenchService,
    detect_configured_clusters,
    rank_observable_key,
)


def _resolve_primary_observable(
    primary_observable: str | None,
    observables: dict[str, Any],
) -> tuple[str | None, list[str]]:
    if not primary_observable or not primary_observable.strip():
        return None, []
    req = primary_observable.strip()
    if not observables:
        return None, [f"primary_observable {req!r} ignored because observables is empty."]
    if req in observables:
        return req, []

    ci_matches = [k for k in observables if k.lower() == req.lower()]
    if len(ci_matches) == 1:
        matched = ci_matches[0]
        return matched, [f"primary_observable {req!r} matched {matched!r} (case-insensitive)."]

    prefix_matches = [k for k in observables if k.lower().startswith(req.lower())]
    if len(prefix_matches) == 1:
        matched = prefix_matches[0]
        return matched, [f"primary_observable {req!r} matched unique prefix key {matched!r}."]

    fallback = min(observables.keys(), key=lambda k: rank_observable_key(k))
    return fallback, [
        f"primary_observable {req!r} not found in observables {sorted(observables.keys())}; "
        f"fell back to {fallback!r}."
    ]




def _is_numeric_key_str(key: Any) -> bool:
    if isinstance(key, bool):
        return False
    if isinstance(key, (int, float)):
        return True
    if isinstance(key, str):
        try:
            float(key.strip())
            return True
        except ValueError:
            return False
    return False


def _discover_run_figures(
    root: Path,
    source_files: list[str] | None,
    *,
    recent_window_seconds: float = 180.0,
) -> list[str]:
    discovered: list[str] = []
    seen: set[str] = set()
    root_resolved = root.resolve()

    def _add_if_exists(candidate: Path) -> None:
        try:
            resolved = candidate.resolve()
            if not resolved.is_file() or resolved.suffix.lower() not in _FIGURE_SUFFIXES:
                return
            if not resolved.is_relative_to(root_resolved):
                return
            rel = str(resolved.relative_to(root_resolved))
            if rel not in seen:
                seen.add(rel)
                discovered.append(rel)
        except OSError:
            return

    for src in source_files or []:
        src_path = Path(src)
        abs_src = src_path if src_path.is_absolute() else (root / src_path)
        if not abs_src.is_file():
            continue
        text = abs_src.read_text(encoding="utf-8", errors="ignore")
        for match in _SAVEFIG_RE.findall(text):
            _add_if_exists(root / match)
            _add_if_exists(abs_src.parent / match)
        try:
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    func_name = (
                        func.attr
                        if isinstance(func, ast.Attribute)
                        else (func.id if isinstance(func, ast.Name) else "")
                    )
                    if func_name == "savefig" and node.args:
                        first_arg = node.args[0]
                        if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                            _add_if_exists(root / first_arg.value)
                            _add_if_exists(abs_src.parent / first_arg.value)
        except SyntaxError:
            pass

    if not discovered:
        now = time.time()
        candidates: list[tuple[float, Path]] = []
        for subdir in ("runs", "figs", "paper/figs", "outputs"):
            base = root / subdir
            if not base.is_dir():
                continue
            for p in base.rglob("*"):
                if p.is_file() and p.suffix.lower() in _FIGURE_SUFFIXES:
                    try:
                        mtime = p.stat().st_mtime
                    except OSError:
                        continue
                    if (now - mtime) <= recent_window_seconds:
                        candidates.append((mtime, p))
        for _, p in sorted(candidates, key=lambda item: item[0], reverse=True)[:6]:
            _add_if_exists(p)

    return discovered




def _progress_file_path(root: Path, run_id: str) -> Path:
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", run_id.strip()) or "run"
    return root / ".research" / "progress" / f"{safe_id}.json"


def _write_run_progress_file(root: Path, run_id: str, payload: dict[str, Any]) -> None:
    path = _progress_file_path(root, run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
            fh.flush()
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)


def _compute_elapsed_seconds(started_at: str | None) -> float | None:
    if not started_at:
        return None
    try:
        parsed = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        dt = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        return round(max(0.0, (datetime.now(UTC) - dt).total_seconds()), 2)
    except ValueError:
        return None


def register_compute_tools(mcp: Any, default_root: Path, *, cluster_configured: bool) -> None:
    """Register study logging, study inspection, and optional cluster_jobs tools."""
    @mcp.tool()
    def log_study_run(
        name: str,
        scientific_intent: str = "",
        study: str | None = None,
        physical_params: dict[str, Any] | None = None,
        numerical_params: dict[str, Any] | None = None,
        observables: dict[str, Any] | None = None,
        primary_observable: str | None = None,
        observable_labels: dict[str, str] | None = None,
        parameter_labels: dict[str, str] | None = None,
        figures: list[str] | None = None,
        hdf5_datasets: list[str] | None = None,
        data_files: list[str] | None = None,
        custom_views: list[str] | None = None,
        inspectors: list[str] | None = None,
        source_files: list[str] | None = None,
        claim_ids: list[str] | None = None,
        tags: list[str] | None = None,
        status: Literal["planned", "running", "success", "failed", "crashed", "cancelled"] = "success",
        health: Literal["pass", "warn", "fail", "unverified"] | None = None,
        progress_completed: int | None = None,
        progress_total: int | None = None,
        progress_stage: str | None = None,
        workspace: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Register a planned/running study or update a completed simulation run in place.

        Call with `status="planned"` or `status="running"` BEFORE executing a simulation
        script so the Compute Matrix shows the study live; then pass the returned `run_id`
        with `status="success"` (or `"failed"`) after completion to attach observables,
        figures, and datasets without creating duplicate cards. Pass a concise `study`
        title (<= 60 chars) to keep iterations grouped cleanly under one study card.
        """
        try:
            root = _resolve_workspace(workspace, default_root)
            store = LemmataRunStore(root)
            existing_card = store.get_run(run_id) if run_id else None

            resolved_source_files = (
                [
                    _rel_workspace_path(Path(p) if Path(p).is_absolute() else root / p, root)
                    for p in source_files
                ]
                if source_files is not None
                else (list(existing_card.source_files) if existing_card is not None else [])
            )

            logic_hash = existing_card.logic_hash if existing_card is not None else None
            ast_hash = existing_card.ast_hash if existing_card is not None else None
            source_hash = existing_card.source_hash if existing_card is not None else None
            if resolved_source_files:
                resolved_src = [
                    Path(p) if Path(p).is_absolute() else root / p for p in resolved_source_files
                ]
                existing_src = [p for p in resolved_src if p.is_file()]
                if existing_src:
                    cv = hash_python_files(existing_src)
                    logic_hash, ast_hash, source_hash = cv.logic_hash, cv.ast_hash, cv.source_hash

            if figures is not None:
                resolved_figures = list(figures)
            elif status in {"planned", "running"}:
                resolved_figures = list(existing_card.figures) if existing_card is not None else []
            else:
                resolved_figures = (
                    list(existing_card.figures) if existing_card is not None and existing_card.figures else []
                )
                if not resolved_figures:
                    resolved_figures = _discover_run_figures(root, resolved_source_files)

            obs_dict = (
                dict(observables)
                if observables is not None
                else (dict(existing_card.observables) if existing_card is not None else {})
            )
            eff_primary = (
                primary_observable
                if primary_observable is not None
                else (existing_card.primary_observable if existing_card is not None else None)
            )
            resolved_primary, warnings = _resolve_primary_observable(eff_primary, obs_dict)

            def _norm_ref(raw_ref: str) -> str:
                file_part, sep, frag = raw_ref.partition("#")
                rel = _rel_workspace_path(
                    Path(file_part) if Path(file_part).is_absolute() else root / file_part,
                    root,
                )
                return f"{rel}#{frag}" if sep else rel

            merged_tags = list(tags) if tags is not None else (list(existing_card.tags) if existing_card is not None else [])
            clean_study = normalize_prose_escapes(study, single_line=True) if study else ""
            if clean_study and not any(t.startswith("study:") for t in merged_tags):
                merged_tags.insert(0, f"study:{clean_study}")

            merged_claims = (
                list(dict.fromkeys([*(existing_card.claim_ids if existing_card is not None else []), *claim_ids]))
                if claim_ids is not None
                else (list(existing_card.claim_ids) if existing_card is not None else [])
            )
            merged_phys = (
                {**(existing_card.parameters.physical if existing_card is not None else {}), **physical_params}
                if physical_params is not None
                else (dict(existing_card.parameters.physical) if existing_card is not None else {})
            )
            merged_num = (
                {**(existing_card.parameters.numerical if existing_card is not None else {}), **numerical_params}
                if numerical_params is not None
                else (dict(existing_card.parameters.numerical) if existing_card is not None else {})
            )
            merged_obs_labels = (
                {**(existing_card.observable_labels if existing_card is not None else {}), **observable_labels}
                if observable_labels is not None
                else (dict(existing_card.observable_labels) if existing_card is not None else {})
            )
            merged_param_labels = (
                {**(existing_card.parameter_labels if existing_card is not None else {}), **parameter_labels}
                if parameter_labels is not None
                else (dict(existing_card.parameter_labels) if existing_card is not None else {})
            )

            if health is not None:
                eff_health = HealthStatus(health)
            elif status in {"planned", "running", "cancelled"}:
                eff_health = HealthStatus.UNVERIFIED
            elif status in {"failed", "crashed"}:
                eff_health = HealthStatus.FAIL
            else:
                eff_health = HealthStatus.PASS

            now_iso = datetime.now(UTC).isoformat(timespec="seconds")
            started_at = (
                existing_card.started_at
                if existing_card is not None and existing_card.started_at
                else now_iso
            )
            runtime_seconds = existing_card.runtime_seconds if existing_card is not None else None
            if (
                status in {"success", "failed", "crashed", "cancelled"}
                and runtime_seconds is None
                and existing_card is not None
                and existing_card.status == RunStatus.RUNNING
            ):
                runtime_seconds = _compute_elapsed_seconds(existing_card.started_at)

            pct_val: float | None = None
            if (
                progress_completed is not None
                and progress_total is not None
                and progress_total > 0
            ):
                pct_val = round(max(0.0, min(100.0, 100.0 * progress_completed / progress_total)), 1)
            elif status == "success":
                pct_val = 100.0

            progress_obj: RunProgress | None = None
            if status in {"planned", "running"} or any(
                x is not None for x in (progress_completed, progress_total, progress_stage)
            ):
                progress_obj = RunProgress(
                    state="completed" if status == "success" else status,
                    completed=progress_completed,
                    total=progress_total,
                    pct=pct_val,
                    stage=normalize_prose_escapes(progress_stage or "", single_line=True),
                    elapsed_seconds=runtime_seconds if runtime_seconds is not None else _compute_elapsed_seconds(started_at),
                    started_at=started_at,
                    updated_at=now_iso,
                )

            final_run_id = run_id or f"run-{uuid.uuid4().hex[:8]}"
            eff_intent = (
                normalize_prose_escapes(scientific_intent)
                if scientific_intent.strip()
                else (existing_card.scientific_intent if existing_card is not None else "")
            )
            eff_name = (
                normalize_prose_escapes(name, single_line=True)
                if name.strip()
                else (existing_card.name if existing_card is not None else final_run_id)
            )

            card = RunCard(
                run_id=final_run_id,
                name=eff_name,
                status=RunStatus(status),
                scientific_intent=eff_intent,
                claim_ids=merged_claims,
                logic_hash=logic_hash,
                ast_hash=ast_hash,
                source_hash=source_hash,
                parameters=ParameterSplit(
                    physical=merged_phys,
                    numerical=merged_num,
                ),
                observables=obs_dict,
                primary_observable=resolved_primary,
                observable_labels=merged_obs_labels,
                parameter_labels=merged_param_labels,
                source_files=resolved_source_files,
                overall_health=eff_health,
                progress=progress_obj,
                figures=resolved_figures,
                hdf5_datasets=(
                    list(hdf5_datasets)
                    if hdf5_datasets is not None
                    else (list(existing_card.hdf5_datasets) if existing_card is not None else [])
                ),
                data_files=(
                    [_norm_ref(df) for df in data_files if df and df.strip()]
                    if data_files is not None
                    else (list(existing_card.data_files) if existing_card is not None else [])
                ),
                custom_views=(
                    [_norm_ref(cv) for cv in custom_views if cv and cv.strip()]
                    if custom_views is not None
                    else (list(existing_card.custom_views) if existing_card is not None else [])
                ),
                inspectors=(
                    [_norm_ref(ins) for ins in inspectors if ins and ins.strip()]
                    if inspectors is not None
                    else (list(existing_card.inspectors) if existing_card is not None else [])
                ),
                pinned=existing_card.pinned if existing_card is not None else False,
                tags=merged_tags,
                started_at=started_at,
                runtime_seconds=runtime_seconds,
            )
            saved = store.log_run(card)

            if status == "running":
                _write_run_progress_file(
                    root,
                    saved.run_id,
                    {
                        "schema_version": 1,
                        "run_id": saved.run_id,
                        "state": "running",
                        "completed": progress_completed,
                        "total": progress_total,
                        "pct": pct_val,
                        "stage": normalize_prose_escapes(progress_stage or "", single_line=True),
                        "elapsed_seconds": 0.0,
                        "pid": None,
                        "exit_code": None,
                        "started_at": saved.started_at,
                        "updated_at": now_iso,
                    },
                )
            elif status in {"success", "failed", "crashed", "cancelled"}:
                pfile = _progress_file_path(root, saved.run_id)
                if pfile.is_file():
                    with contextlib.suppress(OSError):
                        pfile.unlink()

            for fig in resolved_figures:
                fpath = Path(fig)
                abs_fig = fpath if fpath.is_absolute() else root / fpath
                if abs_fig.is_file():
                    store.register_figure(abs_fig, [saved.run_id], used_datasets=saved.hdf5_datasets)
            out = dict(saved.model_dump(mode="json"))
            if warnings:
                out["warnings"] = warnings
            return out
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="log_study_run",
                hint=(
                    "Pass name (str), optional study (short title), scientific_intent (str), "
                    "physical_params/numerical_params/observables (dicts), primary_observable "
                    "matching a key in observables, status in "
                    "{'planned','running','success','failed','crashed','cancelled'}, and health in "
                    "{'pass','warn','fail','unverified'}."
                ),
            )

    @mcp.tool()
    def inspect_studies(
        workspace: str | None = None,
        study_id: str | None = None,
        filter_mode: Literal["active", "pinned", "archived", "all"] = "active",
        hdf5_path: str | None = None,
        data_path: str | None = None,
        dataset: str | None = None,
        selection: str = ":",
        complex_mode: Literal["magnitude", "phase", "real", "imag", "both"] = "magnitude",
        save_view: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """List grouped Studies, inspect one Study, save declarative views, or inspect/slice scientific data files."""
        try:
            root = _resolve_workspace(workspace, default_root)
            svc = WorkbenchService(root)

            if save_view is not None:
                return svc.save_custom_view(save_view)

            if data_path:
                if dataset is not None or selection != ":":
                    return svc.slice_workspace_data_file(
                        data_path,
                        dataset=dataset or "",
                        selection=selection,
                        complex_mode=complex_mode,
                    )
                return svc.inspect_workspace_data_file(data_path)

            if hdf5_path:
                adapter = LocalHdf5Adapter()
                h5_abs = Path(hdf5_path)
                h5_resolved = str(h5_abs if h5_abs.is_absolute() else (root / h5_abs))
                if dataset:
                    req = Hdf5SliceRequest(
                        file_path=h5_resolved,
                        dataset_path=dataset,
                        selection=selection,
                        complex_mode=complex_mode,
                    )
                    return dict(adapter.read_slice(req).model_dump(mode="json"))
                return {
                    "datasets": [
                        d.model_dump(mode="json") for d in adapter.list_datasets(h5_resolved)
                    ]
                }

            if study_id:
                detail = svc.get_study_detail(study_id, include_thumbnails=False)
                if detail is None:
                    return {
                        "error": f"Study '{study_id}' not found",
                        "hint": "Call inspect_studies(filter_mode='all') to list available study_ids.",
                    }
                return detail

            return svc.list_studies(filter_mode=filter_mode, include_thumbnails=False)
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="inspect_studies",
                hint=(
                    "Pass optional study_id, filter_mode in {'active','pinned','archived','all'}, "
                    "hdf5_path or data_path with optional dataset/selection, or save_view dict."
                ),
            )


    if cluster_configured:
        @mcp.tool()
        def cluster_jobs(
            action: Literal["status", "lint_sbatch", "submit", "reconcile", "plan_pull", "pull"],
            cluster: str = "",
            script_path: str | None = None,
            job_name: str = "lemmata-job",
            submission_id: str | None = None,
            artifact_manifest_path: str | None = None,
            remote_dir: str = "",
            remote_work_dir: str | None = None,
            local_target_dir: str = "runs/cluster_outputs",
            stage_files: list[str] | None = None,
            account: str | None = None,
            partition: str | None = None,
            nodes: int | None = None,
            cpus_per_task: int | None = None,
            mem: str | None = None,
            time_limit: str | None = None,
            gpus: str | None = None,
            claim_ids: list[str] | None = None,
            workspace: str | None = None,
        ) -> dict[str, Any]:
            """Inspect Slurm queue, lint sbatch scripts, fast-submit via SSH stdin, or selectively pull plots & summaries."""
            try:
                root = _resolve_workspace(workspace, default_root)
                svc = WorkbenchService(root)
                if action == "status":
                    result = svc.get_cluster_status()
                    from lemmata_hpc.submissions import SubmissionStore
                    result["submissions"] = SubmissionStore(root).load()["intents"]
                    return result
                if action == "lint_sbatch" and script_path:
                    fp = Path(script_path)
                    abs_fp = fp if fp.is_absolute() else root / fp
                    if not abs_fp.is_file():
                        return {
                            "error": f"Script file not found: {abs_fp}",
                            "hint": "Pass a valid workspace-relative path to an existing .sbatch script.",
                        }
                    text = abs_fp.read_text(encoding="utf-8")
                    return dict(validate_sbatch_script(text).model_dump(mode="json"))

                adapter = SrunxHpcAdapter(root)
                resolved_cluster = cluster.strip()
                if not resolved_cluster:
                    detected = detect_configured_clusters(root)
                    resolved_cluster = str(detected[0]["name"]) if detected else "slurm"
                profile = adapter.get_profile(resolved_cluster)

                if action == "reconcile" and submission_id:
                    status = adapter.reconcile_submission(submission_id)
                    return status.model_dump(mode="json") if status else {"submission_id": submission_id, "state": "unknown"}

                if action == "submit" and script_path:
                    fp = Path(script_path)
                    abs_fp = fp if fp.is_absolute() else root / fp
                    if not abs_fp.is_file():
                        return {
                            "error": f"Script file not found: {abs_fp}",
                            "hint": "Pass a valid workspace-relative path to an existing .sbatch script.",
                        }
                    work_dir = remote_work_dir or profile.work_root or "$HOME/projects"
                    spec_kwargs: dict[str, Any] = {
                        "submission_id": submission_id,
                        "artifact_manifest_path": artifact_manifest_path,
                        "cluster": resolved_cluster,
                        "name": job_name,
                        "script_path": str(abs_fp),
                        "work_dir": work_dir,
                    }
                    if stage_files:
                        spec_kwargs["stage_files"] = list(stage_files)
                    if account is not None:
                        spec_kwargs["account"] = account
                    if partition is not None:
                        spec_kwargs["partition"] = partition
                    if nodes is not None:
                        spec_kwargs["nodes"] = nodes
                    if cpus_per_task is not None:
                        spec_kwargs["cpus_per_task"] = cpus_per_task
                    if mem is not None:
                        spec_kwargs["mem"] = mem
                    if time_limit is not None:
                        spec_kwargs["time_limit"] = time_limit
                    if gpus is not None:
                        spec_kwargs["gpus"] = gpus
                    if claim_ids:
                        spec_kwargs["claim_ids"] = [
                            str(c).strip() for c in claim_ids if str(c).strip()
                        ]
                    spec = ClusterJobSpec(**spec_kwargs)
                    try:
                        return dict(adapter.submit(spec).model_dump(mode="json"))
                    except (
                        SbatchRejectedError,
                        SbatchIndeterminateError,
                        ClusterAuthError,
                        ValueError,
                    ) as exc:
                        return {
                            "error": str(exc),
                            "error_type": type(exc).__name__,
                            "hint": "Check #SBATCH directives, remote_work_dir allowlisted variables ($HOME/$USER/$SCRATCH), and SSH auth status.",
                        }

                if action in ("plan_pull", "pull"):
                    default_remote = (
                        f"{profile.scratch_root.rstrip('/')}/outputs"
                        if profile.scratch_root
                        else "$SCRATCH/outputs"
                    )
                    manifest_path = root / "artifact_manifest.yaml"
                    if manifest_path.is_file():
                        raw_m = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
                        if isinstance(raw_m, dict):
                            if remote_dir:
                                raw_m["remote_dir"] = remote_dir
                            manifest = ArtifactManifest.model_validate(raw_m)
                        else:
                            manifest = ArtifactManifest(
                                remote_dir=remote_dir or default_remote,
                                local_target_dir=local_target_dir,
                            )
                    else:
                        manifest = ArtifactManifest(
                            remote_dir=remote_dir or default_remote,
                            local_target_dir=local_target_dir,
                        )
                    if action == "pull":
                        try:
                            return dict(adapter.execute_selective_pull(manifest, cluster=cluster))
                        except Exception as exc:
                            return {
                                "ok": False,
                                "error": str(exc),
                                "error_type": type(exc).__name__,
                                "hint": "Ensure local_target_dir is outside synced mounts and SSH auth circuit breaker is not tripped.",
                            }
                    return dict(adapter.plan_selective_pull(manifest, cluster=cluster, dry_run=True))

                return {
                    "error": f"Missing required arguments for cluster_jobs action={action}",
                    "hint": "Pass script_path when action is 'lint_sbatch' or 'submit'.",
                }
            except _BOUNDARY_ERRORS as exc:
                return _boundary_error(
                    exc,
                    tool="cluster_jobs",
                    hint=(
                        "Pass action in {'status', 'lint_sbatch', 'submit', 'plan_pull', 'pull'}; "
                        "'lint_sbatch' and 'submit' require script_path pointing to an existing .sbatch file."
                    ),
                )

