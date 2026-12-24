"""Simulation study logging, inspection, and Slurm cluster MCP tools."""

from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import re
import tempfile
import time
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from lemmata_core import (
    ArtifactManifest,
    AxisScale,
    ClusterJobSpec,
    Hdf5SliceRequest,
    HealthStatus,
    ParameterSplit,
    ReferenceLineSpec,
    RunCard,
    RunProgress,
    RunStatus,
    ToleranceCheck,
    VerificationContract,
    VerificationReceipt,
    load_conventions,
    load_workspace_receipts,
    normalize_prose_escapes,
)
from lemmata_core.runs import Hdf5SeriesSource, StudyViewSpec
from lemmata_hpc import (
    ClusterAuthError,
    SbatchIndeterminateError,
    SbatchRejectedError,
    SrunxHpcAdapter,
    validate_sbatch_script,
)
from lemmata_runs import LemmataRunStore, LocalHdf5Adapter, hash_python_files, inspect_data_file
from lemmata_verify import PhysicsVerificationGate
from pydantic import BaseModel, ConfigDict, Field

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


class StudyViewInput(BaseModel):
    """Declarative study view (also accepts inline series/grid/columns)."""

    model_config = ConfigDict(extra="allow")

    id: str | None = None
    title: str = Field(min_length=1)
    description: str = ""
    study_match: str | None = None
    kind: Literal["curve", "scatter", "heatmap", "table", "comparison", "series_data"]
    data_source: Hdf5SeriesSource | None = None
    series_sources: list[Hdf5SeriesSource] = Field(default_factory=list)
    x: str | None = None
    y: list[str] = Field(default_factory=list)
    z: str | None = None
    color_by: str | None = None
    x_scale: AxisScale = "linear"
    y_scale: AxisScale = "linear"
    z_scale: AxisScale = "linear"
    reference_lines: list[ReferenceLineSpec] = Field(default_factory=list)
    x_label: str | None = None
    y_label: str | None = None
    z_label: str | None = None


class VerifyPhysicsInput(BaseModel):
    """Inline physics verification."""

    contract_id: str = "default-physics-check"
    metrics: dict[str, Any] = Field(default_factory=dict)
    convergence_values: list[Any] | dict[str, Any] | None = Field(
        default=None,
        description="Scalar/vector list or cutoff/axis mapping.",
    )
    convergence_cutoffs: list[int | float] | None = None
    convergence_tol: float = 1e-4
    source_files: list[str] | None = None


def _run_inline_verification(
    root: Path,
    verify: VerifyPhysicsInput,
    *,
    default_source_files: list[str],
    run_id: str,
) -> tuple[VerificationReceipt, dict[str, Any]]:
    """Run `PhysicsVerificationGate` inline for `log_study_run(verify=...)`."""
    gate = PhysicsVerificationGate(root)
    req_invariants = ["no_nan_inf", "conventions_match"]
    tolerances: dict[str, float] = {}
    run_metrics: dict[str, Any] = dict(verify.metrics or {})

    if verify.convergence_values is not None:
        req_invariants.append("convergence")
        tolerances["convergence"] = float(verify.convergence_tol)
        cv = verify.convergence_values
        cutoffs = verify.convergence_cutoffs
        if isinstance(cv, Mapping):
            conv_map: dict[str, Any] = {}
            for k, v in cv.items():
                if (
                    cutoffs is not None
                    and not _is_numeric_key_str(k)
                    and isinstance(v, list)
                    and len(v) == len(cutoffs)
                ):
                    conv_map[str(k)] = [
                        (cutoff, val) for cutoff, val in zip(cutoffs, v, strict=True)
                    ]
                else:
                    conv_map[str(k)] = v
            run_metrics["convergence"] = conv_map
        elif isinstance(cv, list):
            if cutoffs is not None:
                if len(cutoffs) != len(cv):
                    raise ValueError(
                        f"convergence_cutoffs length ({len(cutoffs)}) must match "
                        f"convergence_values length ({len(cv)})."
                    )
                run_metrics["convergence"] = [
                    (cutoff, val) for cutoff, val in zip(cutoffs, cv, strict=True)
                ]
            else:
                run_metrics["convergence"] = [(idx, val) for idx, val in enumerate(cv)]
        else:
            raise TypeError(
                "convergence_values must be a list of numbers/vectors or a dict mapping cutoffs/axes to values."
            )

    src_list = verify.source_files if verify.source_files is not None else default_source_files
    src_paths = [Path(p) if Path(p).is_absolute() else (root / p) for p in src_list]
    contract = VerificationContract(
        contract_id=verify.contract_id,
        title=f"Verification: {verify.contract_id}",
        required_invariants=req_invariants,
        tolerances=tolerances,
    )
    receipt = gate.verify_contract(
        contract,
        metrics=run_metrics,
        source_files=src_paths or None,
        run_id=run_id,
    )
    out: dict[str, Any] = {"receipt": receipt.model_dump(mode="json")}
    conv_results = [r for r in receipt.results if r.name.startswith("convergence")]
    if len(conv_results) == 1:
        out["convergence"] = conv_results[0].model_dump(mode="json")
    elif len(conv_results) > 1:
        out["convergence"] = {
            "passed": all(r.passed for r in conv_results),
            "ladders": [r.model_dump(mode="json") for r in conv_results],
        }
    if receipt.passed and not receipt.has_non_vacuous_pass():
        out["warning"] = (
            "No numeric metrics, convergence ladder, or convention assertions were checked; "
            "this vacuous receipt will not satisfy verified claim gating."
        )
    drift_warn = _diagnose_workspace_receipt_drift(
        root, exclude_receipt_id=receipt.receipt_id
    )
    if drift_warn:
        out["receipt_drift_warning"] = drift_warn
    return receipt, out


_MAX_RETURNED_HDF5_DATASETS = 15


def _find_receipt_source_drift(root: Path, receipt: VerificationReceipt) -> list[str]:
    """Return sorted workspace-relative paths that caused `receipt.is_current(root)` to fail."""
    drifted: list[str] = []
    if receipt.conventions_sha256:
        conv_path = root / receipt.conventions_file
        try:
            if (
                not conv_path.is_file()
                or load_conventions(conv_path).canonical_sha256() != receipt.conventions_sha256
            ):
                drifted.append(receipt.conventions_file)
        except (OSError, ValueError, yaml.YAMLError):
            drifted.append(receipt.conventions_file)

    root_resolved = root.resolve()
    for filename, digest in receipt.source_sha256.items():
        try:
            path = (root_resolved / filename).resolve()
        except OSError:
            drifted.append(filename)
            continue
        if not path.is_relative_to(root_resolved) or not path.is_file():
            drifted.append(f"{filename} (missing)")
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            drifted.append(filename)

    return sorted(dict.fromkeys(drifted))


def _diagnose_workspace_receipt_drift(
    root: Path,
    *,
    exclude_receipt_id: str | None = None,
) -> str | None:
    """Detect prior passing receipts invalidated by `source_sha256`/convention drift."""
    receipts = load_workspace_receipts(root)
    if not receipts:
        return None
    passing = [r for r in receipts if r.has_non_vacuous_pass()]
    if not passing:
        return None

    refreshed_runs = {
        (r.run_id, r.contract_id)
        for r in passing
        if r.run_id and r.is_current(root)
    }
    refreshed_source_sets = {
        frozenset(r.source_sha256.keys())
        for r in passing
        if r.source_sha256 and r.is_current(root)
    }

    drifted_files: list[str] = []
    affected_ids: list[str] = []
    for rcpt in passing:
        if exclude_receipt_id and rcpt.receipt_id == exclude_receipt_id:
            continue
        if rcpt.is_current(root):
            continue
        if rcpt.run_id and (rcpt.run_id, rcpt.contract_id) in refreshed_runs:
            continue
        if rcpt.source_sha256 and frozenset(rcpt.source_sha256.keys()) in refreshed_source_sets:
            continue
        files = _find_receipt_source_drift(root, rcpt)
        if not files:
            continue
        affected_ids.append(rcpt.receipt_id)
        for f in files:
            if f not in drifted_files:
                drifted_files.append(f)

    if not affected_ids:
        return None
    shown_ids = affected_ids[:5]
    suffix = f" (+{len(affected_ids) - 5} more)" if len(affected_ids) > 5 else ""
    return (
        f"Prior receipt(s) invalidated by source_sha256 drift in: {', '.join(drifted_files)} "
        f"(affected receipts: {', '.join(shown_ids)}{suffix}). "
        "Editing shared helpers after verification invalidates earlier receipts; "
        "re-verify affected scripts before finalizing claims."
    )


def _summarize_saved_view(raw_saved: Mapping[str, Any]) -> dict[str, Any]:
    """Return a compact view summary without echoing raw inline array/grid data."""
    raw_view = raw_saved.get("view")
    view: Mapping[str, Any] = raw_view if isinstance(raw_view, Mapping) else {}
    view_id = view.get("id")
    title = view.get("title")
    kind = view.get("kind")
    study_match = view.get("study_match")
    warning = raw_saved.get("warning") or view.get("warning")
    summary: dict[str, Any] = {
        "id": view_id,
        "title": title,
        "saved": bool(raw_saved.get("saved", True)),
        "path": raw_saved.get("path"),
        "view": {
            "id": view_id,
            "title": title,
            "kind": kind,
            "study_match": study_match,
        },
    }
    if warning:
        summary["warning"] = warning
    return summary


def _find_recent_track_run_wrapper(
    store: LemmataRunStore,
    root: Path,
    source_files: list[str],
    *,
    max_age_seconds: float = 600.0,
) -> RunCard | None:
    """Adopt a recent bare `track_run.py` wrapper RunCard for the same source script(s)."""
    if not source_files:
        return None
    norm_sources = {
        _rel_workspace_path(Path(sf) if Path(sf).is_absolute() else root / sf, root)
        for sf in source_files
        if sf and sf.strip()
    }
    if not norm_sources:
        return None

    now = datetime.now(UTC)
    candidates: list[tuple[datetime, RunCard]] = []
    for card in store.list_runs():
        is_wrapper_tag = "track_run_wrapper" in (card.tags or [])
        if card.status not in {RunStatus.RUNNING, RunStatus.SUCCESS}:
            continue
        if not is_wrapper_tag:
            if card.overall_health != HealthStatus.UNVERIFIED:
                continue
            if card.logic_hash is not None:
                continue
        if card.observables or card.health_checks or card.figures or card.data_files:
            continue
        card_sources = {
            _rel_workspace_path(Path(sf) if Path(sf).is_absolute() else root / sf, root)
            for sf in card.source_files
            if sf and sf.strip()
        }
        if not (norm_sources & card_sources):
            continue
        if not card.started_at:
            continue
        try:
            parsed = datetime.fromisoformat(card.started_at.replace("Z", "+00:00"))
            dt = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        except ValueError:
            continue
        if abs((now - dt).total_seconds()) <= max_age_seconds:
            candidates.append((dt, card))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _tolerance_checks_from_receipt(receipt: VerificationReceipt) -> list[ToleranceCheck]:
    return [
        ToleranceCheck(
            name=inv.name,
            value=inv.measured,
            tolerance=inv.tolerance,
            status=inv.status,
            detail=inv.message,
        )
        for inv in receipt.results
    ]


def _find_matching_receipt(
    root: Path,
    *,
    run_id: str,
    source_files: list[str],
    started_at: str | None,
) -> tuple[VerificationReceipt | None, list[ToleranceCheck]]:
    receipts = load_workspace_receipts(root)
    if not receipts:
        return None, []

    def _stamp(r: VerificationReceipt) -> tuple[datetime, str, str]:
        try:
            parsed = datetime.fromisoformat(r.created_at.replace("Z", "+00:00"))
            dt = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        except ValueError:
            dt = datetime.min.replace(tzinfo=UTC)
        return (dt, r.created_at, r.receipt_id)

    by_run = [r for r in receipts if r.run_id == run_id]
    if by_run:
        latest = max(by_run, key=_stamp)
        return latest, _tolerance_checks_from_receipt(latest)

    if not source_files:
        return None, []

    norm_sources = {
        _rel_workspace_path(Path(sf) if Path(sf).is_absolute() else root / sf, root)
        for sf in source_files
        if sf and sf.strip()
    }
    run_ts: datetime | None = None
    if started_at:
        try:
            p = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
            run_ts = p.replace(tzinfo=UTC) if p.tzinfo is None else p.astimezone(UTC)
        except ValueError:
            run_ts = None

    candidates: list[tuple[float, tuple[datetime, str, str], VerificationReceipt]] = []
    for rcpt in receipts:
        if rcpt.run_id or not rcpt.source_sha256:
            continue
        rcpt_sources = {
            _rel_workspace_path(Path(s) if Path(s).is_absolute() else root / s, root)
            for s in rcpt.source_sha256
        }
        if not (norm_sources & rcpt_sources):
            continue
        key = _stamp(rcpt)
        if run_ts is not None:
            delta = abs((key[0] - run_ts).total_seconds())
            if delta > 600.0:
                continue
        else:
            delta = 0.0
        candidates.append((delta, key, rcpt))

    if not candidates:
        return None, []
    candidates.sort(key=lambda item: (item[0], -item[1][0].timestamp()))
    matched = candidates[0][2]
    return matched, _tolerance_checks_from_receipt(matched)


def _find_matching_receipt_checks(
    root: Path,
    *,
    run_id: str,
    source_files: list[str],
    started_at: str | None,
) -> list[ToleranceCheck]:
    _, checks = _find_matching_receipt(
        root,
        run_id=run_id,
        source_files=source_files,
        started_at=started_at,
    )
    return checks


def _discover_run_hdf5_datasets(
    root: Path,
    data_files: list[str],
    hdf5_datasets: list[str],
) -> tuple[list[str], list[str]]:
    """Auto-discover datasets from attached `.h5`/`.hdf5` files when not explicitly enumerated."""
    root_resolved = root.resolve()
    explicit_by_file: dict[str, list[str]] = {}
    bare_h5_files: list[str] = []
    out_data_files: list[str] = list(dict.fromkeys(data_files))

    for ref in hdf5_datasets:
        file_part, sep, frag = ref.partition("#")
        file_part = file_part.strip()
        if not file_part:
            continue
        rel_file = _rel_workspace_path(
            Path(file_part) if Path(file_part).is_absolute() else root / file_part,
            root,
        )
        if Path(rel_file).suffix.lower() in {".h5", ".hdf5"} and rel_file not in out_data_files:
            out_data_files.append(rel_file)
        dset = frag.strip()
        if sep and dset and dset != "/":
            explicit_by_file.setdefault(rel_file, [])
            norm_entry = f"{rel_file}#/{dset.lstrip('/')}"
            if norm_entry not in explicit_by_file[rel_file]:
                explicit_by_file[rel_file].append(norm_entry)
        else:
            if rel_file not in bare_h5_files:
                bare_h5_files.append(rel_file)

    for df in out_data_files:
        file_part, _, _ = df.partition("#")
        if (
            Path(file_part).suffix.lower() in {".h5", ".hdf5"}
            and file_part not in explicit_by_file
            and file_part not in bare_h5_files
        ):
            bare_h5_files.append(file_part)

    out_datasets: list[str] = []
    for entries in explicit_by_file.values():
        for e in entries:
            if e not in out_datasets:
                out_datasets.append(e)

    for rel_file in bare_h5_files:
        if rel_file in explicit_by_file:
            continue
        try:
            abs_p = (root_resolved / rel_file).resolve()
        except OSError:
            continue
        if not abs_p.is_relative_to(root_resolved) or not abs_p.is_file():
            continue
        try:
            insp = inspect_data_file(abs_p, display_path=rel_file)
        except (OSError, ValueError, KeyError):
            continue
        if insp.error:
            continue
        for entry in insp.entries:
            spec_str = f"{rel_file}#{entry.path}"
            if spec_str not in out_datasets:
                out_datasets.append(spec_str)

    return out_data_files, out_datasets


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
        verify: VerifyPhysicsInput | None = None,
        views: list[StudyViewInput] | None = None,
        workspace: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Register a planned/running study or atomically verify, complete, and save views for a run."""
        try:
            root = _resolve_workspace(workspace, default_root)
            svc = WorkbenchService(root)
            store = LemmataRunStore(root)
            eff_run_id = (
                run_id.strip()
                if isinstance(run_id, str) and run_id.strip()
                else (os.environ.get("LEMMATA_TRACKED_RUN_ID", "").strip() or None)
            )
            existing_card = store.get_run(eff_run_id) if eff_run_id else None

            # Validate any inline declarative views up front so invalid paths/specs fail atomically.
            validated_view_dicts: list[dict[str, Any]] = []
            if views:
                for v_in in views:
                    raw_v = v_in.model_dump(mode="json", exclude_none=True)
                    probe = dict(raw_v)
                    probe.setdefault("id", "probe-view")
                    svc._confine_view_sources(StudyViewSpec.model_validate(probe))
                    validated_view_dicts.append(raw_v)

            resolved_source_files = (
                [
                    _rel_workspace_path(Path(p) if Path(p).is_absolute() else root / p, root)
                    for p in source_files
                ]
                if source_files is not None
                else (list(existing_card.source_files) if existing_card is not None else [])
            )
            if (
                existing_card is None
                and eff_run_id is None
                and resolved_source_files
                and status == "success"
                and (observables is not None or verify is not None)
            ):
                wrapper_card = _find_recent_track_run_wrapper(store, root, resolved_source_files)
                if wrapper_card is not None:
                    existing_card = wrapper_card
                    eff_run_id = wrapper_card.run_id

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

            final_run_id = eff_run_id or f"run-{uuid.uuid4().hex[:8]}"

            verification_out: dict[str, Any] | None = None
            resolved_health_checks: list[ToleranceCheck] = (
                list(existing_card.health_checks) if existing_card is not None else []
            )
            verify_health: HealthStatus | None = None
            receipt_id: str | None = None
            verified = False
            receipt_drift_warning: str | None = None
            if verify is not None:
                receipt, verification_out = _run_inline_verification(
                    root,
                    verify,
                    default_source_files=resolved_source_files,
                    run_id=final_run_id,
                )
                receipt_id = receipt.receipt_id
                verified = bool(receipt.has_non_vacuous_pass())
                receipt_drift_warning = (
                    str(verification_out["receipt_drift_warning"])
                    if verification_out.get("receipt_drift_warning")
                    else None
                )
                resolved_health_checks = _tolerance_checks_from_receipt(receipt)
                if not receipt.passed:
                    verify_health = HealthStatus.FAIL
                elif receipt.has_non_vacuous_pass() or any(
                    r.name.startswith("convergence") and r.passed and r.observations > 0
                    for r in receipt.results
                ):
                    verify_health = HealthStatus.PASS
                else:
                    verify_health = HealthStatus.UNVERIFIED
            elif not resolved_health_checks and status == "success":
                matched_rcpt, resolved_health_checks = _find_matching_receipt(
                    root,
                    run_id=final_run_id,
                    source_files=resolved_source_files,
                    started_at=started_at,
                )
                if matched_rcpt is not None:
                    receipt_id = matched_rcpt.receipt_id
                    is_curr = matched_rcpt.is_current(root)
                    verified = bool(matched_rcpt.has_non_vacuous_pass() and is_curr)
                    if not is_curr and matched_rcpt.has_non_vacuous_pass():
                        drifted = _find_receipt_source_drift(root, matched_rcpt)
                        if drifted:
                            receipt_drift_warning = (
                                f"Matched receipt {matched_rcpt.receipt_id} invalidated by "
                                f"source_sha256 drift in: {', '.join(drifted)}. "
                                "Re-verify affected scripts before finalizing claims."
                            )

            if health is not None:
                eff_health = HealthStatus(health)
            elif verify_health is not None:
                eff_health = verify_health
            elif status in {"planned", "running", "cancelled"}:
                eff_health = HealthStatus.UNVERIFIED
            elif status in {"failed", "crashed"}:
                eff_health = HealthStatus.FAIL
            else:
                eff_health = HealthStatus.PASS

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

            raw_h5 = (
                list(hdf5_datasets)
                if hdf5_datasets is not None
                else (list(existing_card.hdf5_datasets) if existing_card is not None else [])
            )
            raw_data_files = (
                [_norm_ref(df) for df in data_files if df and df.strip()]
                if data_files is not None
                else (list(existing_card.data_files) if existing_card is not None else [])
            )
            if status not in {"planned", "running"}:
                resolved_data_files, resolved_h5 = _discover_run_hdf5_datasets(
                    root, raw_data_files, raw_h5
                )
            else:
                resolved_data_files, resolved_h5 = raw_data_files, raw_h5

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
                health_checks=resolved_health_checks,
                overall_health=eff_health,
                progress=progress_obj,
                figures=resolved_figures,
                hdf5_datasets=resolved_h5,
                data_files=resolved_data_files,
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
            study_id, _ = WorkbenchService._study_key_for_run(saved)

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

            saved_views: list[dict[str, Any]] = []
            for raw_v in validated_view_dicts:
                v_payload = dict(raw_v)
                if not v_payload.get("study_match"):
                    v_payload["study_match"] = study_id
                saved_views.append(svc.save_custom_view(v_payload))

            total_h5 = len(saved.hdf5_datasets)
            sample_h5 = saved.hdf5_datasets[:_MAX_RETURNED_HDF5_DATASETS]
            truncated_h5 = max(0, total_h5 - _MAX_RETURNED_HDF5_DATASETS)

            out: dict[str, Any] = {
                "run_id": saved.run_id,
                "study_id": study_id,
                "name": saved.name,
                "status": saved.status.value,
                "overall_health": saved.overall_health.value,
                "receipt_id": receipt_id,
                "verified": verified,
                "hdf5_dataset_count": total_h5,
                "hdf5_datasets": sample_h5,
                "truncated_datasets": truncated_h5,
            }
            if saved.primary_observable is not None:
                out["primary_observable"] = saved.primary_observable
            if saved.observable_labels:
                out["observable_labels"] = saved.observable_labels
            if saved.parameter_labels:
                out["parameter_labels"] = saved.parameter_labels
            if saved.parameters.physical or saved.parameters.numerical:
                out["parameters"] = saved.parameters.model_dump(mode="json")
            if saved.observables:
                out["observables"] = saved.observables
            if saved.claim_ids:
                out["claim_ids"] = saved.claim_ids
            if saved.tags:
                out["tags"] = saved.tags
            if saved.figures:
                out["figures"] = saved.figures
            if saved.data_files:
                out["data_files"] = saved.data_files
            if saved.custom_views:
                out["custom_views"] = saved.custom_views
            if saved.inspectors:
                out["inspectors"] = saved.inspectors
            if saved.health_checks:
                out["health_checks"] = [hc.model_dump(mode="json") for hc in saved.health_checks]
            if verification_out is not None:
                out["verification"] = verification_out
            if receipt_drift_warning:
                out["receipt_drift_warning"] = receipt_drift_warning
            if saved_views:
                out["saved_views"] = [_summarize_saved_view(v) for v in saved_views]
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
                    "matching a key in observables, optional verify (VerifyPhysicsInput), "
                    "optional views (list[StudyViewInput]), status in "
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
        save_view: StudyViewInput | None = None,
    ) -> dict[str, Any]:
        """List grouped Studies, inspect one Study, save declarative views, or inspect/slice scientific data files."""
        try:
            root = _resolve_workspace(workspace, default_root)
            svc = WorkbenchService(root)

            if save_view is not None:
                return svc.save_custom_view(save_view.model_dump(mode="json", exclude_none=True))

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

