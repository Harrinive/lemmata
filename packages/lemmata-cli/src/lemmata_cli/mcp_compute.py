"""Simulation study logging, inspection, and Slurm cluster MCP tools."""

from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import re
import tempfile
import uuid
from collections.abc import Mapping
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
    ToleranceCheck,
    VerificationContract,
    VerificationReceipt,
    clean_figure_caption,
    load_workspace_receipts,
    normalize_prose_escapes,
    resolve_workspace_file,
)
from lemmata_hpc import (
    ClusterAuthError,
    SbatchIndeterminateError,
    SbatchRejectedError,
    SrunxHpcAdapter,
    validate_sbatch_script,
)
from lemmata_runs import LemmataRunStore, LocalHdf5Adapter, hash_python_files, inspect_data_file
from lemmata_verify import PhysicsVerificationGate, lint_workspace_figures
from pydantic import BaseModel, ConfigDict, Field

from lemmata_cli.evidence_context import add_evidence_context
from lemmata_cli.mcp_schemas import (
    _BOUNDARY_ERRORS,
    _FIGURE_SUFFIXES,
    _SAVEFIG_RE,
    _boundary_error,
    _rel_workspace_path,
    _resolve_workspace,
)
from lemmata_cli.service_studies import (
    _latest_linked_receipt,
    _parse_iso_utc,
    _read_run_progress,
    _receipt_sort_key,
    _resolve_run_progress,
    _tolerance_checks_from_receipt,
)
from lemmata_cli.workbench_service import (
    WorkbenchService,
    detect_configured_clusters,
)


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


def _extract_script_docstring(root: Path, source_files: list[str], *, max_chars: int = 240) -> str:
    """Extract the first paragraph of the first Python script's module docstring as fallback intent."""
    root_resolved = root.resolve()
    for src in source_files:
        if not src or not src.strip().endswith(".py"):
            continue
        p = Path(src)
        try:
            resolved = p.resolve() if p.is_absolute() else (root_resolved / p).resolve()
        except OSError:
            continue
        if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
            continue
        try:
            tree = ast.parse(resolved.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, SyntaxError):
            continue
        doc = ast.get_docstring(tree)
        if not doc:
            continue
        first_para = doc.strip().split("\n\n", 1)[0]
        cleaned = re.sub(r"\s+", " ", first_para).strip()
        if not cleaned:
            continue
        if len(cleaned) <= max_chars:
            return cleaned
        cut = cleaned[: max_chars - 1]
        last_space = cut.rfind(" ")
        if last_space >= max_chars // 2:
            cut = cut[:last_space]
        return cut.rstrip(" ,;:-") + "…"
    return ""


def _discover_run_figures(
    root: Path,
    source_files: list[str] | None,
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
        if not abs_src.is_file() or not abs_src.resolve().is_relative_to(root.resolve()):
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

    return discovered


def _progress_file_path(root: Path, run_id: str) -> Path:
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", run_id.strip()) or "run"
    return root / ".lemmata" / "progress" / f"{safe_id}.json"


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


class VerifyPhysicsInput(BaseModel):
    """Inline verification."""

    model_config = ConfigDict(extra="forbid")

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
    zero_delta_warn = _diagnose_zero_delta_convergence(receipt)
    if zero_delta_warn:
        out["zero_delta_warning"] = zero_delta_warn
    drift_warn = _diagnose_workspace_receipt_drift(
        root, exclude_receipt_id=receipt.receipt_id
    )
    if drift_warn:
        out["receipt_drift_warning"] = drift_warn
    return receipt, out


_MAX_RETURNED_HDF5_DATASETS = 15
_MAX_FIGURE_USED_DATASETS = 20
_STEP_DELTAS_RE = re.compile(r"step deltas=\[([^\]]+)\]")


def _diagnose_zero_delta_convergence(receipt: VerificationReceipt) -> str | None:
    """Warn when a multi-step convergence ladder has len(deltas) >= 2 and all exact 0.0 deltas."""
    flagged: list[str] = []
    for res in receipt.results:
        if not res.name.startswith("convergence"):
            continue
        match = _STEP_DELTAS_RE.search(res.message or "")
        if not match:
            continue
        raw_tokens = [tok.strip() for tok in match.group(1).split(",") if tok.strip()]
        if len(raw_tokens) < 2:
            continue
        try:
            deltas = [float(tok) for tok in raw_tokens]
        except ValueError:
            continue
        if all(d == 0.0 for d in deltas):
            flagged.append(res.name)
    if not flagged:
        return None
    ladders_label = ", ".join(flagged)
    return (
        f"All step deltas are exact 0.0 in multi-step convergence ladder(s): {ladders_label}. "
        "This often indicates rounded stdout floats were passed instead of full float64 HDF5 "
        "values (or identical inputs across resolutions); pass full-precision float64 arrays."
    )


def _scope_figure_used_datasets(
    figures: list[str],
    data_files: list[str],
    hdf5_datasets: list[str],
    *,
    max_datasets: int = _MAX_FIGURE_USED_DATASETS,
) -> list[str]:
    """Scope figure `used_datasets` to file-level refs when multi-file/multi-figure or large."""
    if not hdf5_datasets:
        return []
    file_refs: list[str] = []
    for ref in hdf5_datasets:
        file_part = ref.partition("#")[0].strip()
        if file_part and file_part not in file_refs:
            file_refs.append(file_part)
    for df in data_files:
        file_part = df.partition("#")[0].strip()
        if (
            file_part
            and Path(file_part).suffix.lower() in {".h5", ".hdf5"}
            and file_part not in file_refs
        ):
            file_refs.append(file_part)
    if len(hdf5_datasets) > max_datasets or (len(figures) > 1 and len(file_refs) > 1):
        return file_refs
    return list(hdf5_datasets)


def _find_receipt_source_drift(root: Path, receipt: VerificationReceipt) -> list[str]:
    """Return sorted workspace-relative paths that caused `receipt.is_current(root)` to fail."""
    drifted: list[str] = []
    if not receipt.conventions_are_current(root):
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
    latest: dict[tuple[str, str | frozenset[str]], VerificationReceipt] = {}
    for receipt in load_workspace_receipts(root):
        if not receipt.has_non_vacuous_pass():
            continue
        identity = receipt.run_id or frozenset(receipt.source_sha256) or receipt.receipt_id
        key = (receipt.contract_id, identity)
        previous = latest.get(key)
        if previous is None or _receipt_sort_key(receipt) > _receipt_sort_key(previous):
            latest[key] = receipt

    drifted_files: list[str] = []
    affected_ids: list[str] = []
    for rcpt in latest.values():
        if rcpt.receipt_id == exclude_receipt_id or rcpt.is_current(root):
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


def _find_recent_track_run_wrapper(
    store: LemmataRunStore,
    root: Path,
    source_files: list[str],
    *,
    study: str,
    max_age_seconds: float = 600.0,
) -> RunCard | None:
    if not source_files and not study:
        return None
    now = datetime.now(UTC)
    candidates: list[RunCard] = []
    for stored in store.list_runs(tag="track_run_wrapper", limit=100_000):
        if study and f"study:{study}" not in stored.tags:
            continue
        if source_files and (not stored.source_files or stored.source_files[0] not in source_files):
            continue
        card = _run_with_latest_progress(root, stored, now)
        finished = _parse_iso_utc(card.progress.updated_at if card.progress else None)
        timestamp = finished or _parse_iso_utc(card.started_at)
        if timestamp is not None and 0 <= (now - timestamp).total_seconds() <= max_age_seconds:
            candidates.append(card)
    if not any(card.status == RunStatus.SUCCESS for card in candidates):
        return None
    if len(candidates) != 1:
        ids = ", ".join(card.run_id for card in candidates[:5])
        raise ValueError(f"Multiple recent tracked attempts ({ids}). Specify run_id.")
    return candidates[0]


def _tracked_metrics(root: Path, card: RunCard, source_files: list[str]) -> dict[str, Any] | None:
    tags = [tag.removeprefix("run_metrics:") for tag in card.tags if tag.startswith("run_metrics:")]
    if not tags:
        return None
    if len(tags) != 1 or not re.fullmatch(r"[a-f0-9]{64}", tags[0]):
        raise ValueError("Invalid tracked metric reference.")
    root = root.resolve()
    path = root / ".lemmata" / "run-metrics" / f"{tags[0]}.json"
    try:
        if path.resolve() != path or not path.is_file():
            raise ValueError("Missing or unsafe tracked metric record.")
        with path.open("rb") as stream:
            raw = stream.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024 or hashlib.sha256(raw).hexdigest() != tags[0]:
            raise ValueError("Tracked metric record changed.")
        record = json.loads(raw)
        if (
            not isinstance(record, dict)
            or record.get("run_id") != card.run_id
            or not card.started_at
            or record.get("started_at") != card.started_at
            or not card.progress
            or card.progress.started_at != card.started_at
            or card.progress.state != "completed"
            or card.progress.exit_code != 0
            or not isinstance(record.get("metrics"), dict)
            or not record["metrics"]
        ):
            raise ValueError("Tracked metrics do not match a completed attempt.")
        hashes = record.get("input_sha256")
        if not isinstance(hashes, dict):
            raise ValueError("Missing tracked input hashes.")
        inputs = set(hashes) - {"lemmata/conventions.yaml"}
        if not inputs or not inputs.issubset(card.source_files) or inputs != set(source_files):
            raise ValueError("Automatic verification requires exactly the tracked scripts.")
        if ("lemmata/conventions.yaml" in hashes) != (root / "lemmata" / "conventions.yaml").exists():
            raise ValueError("Conventions changed since the tracked attempt.")
        for name, expected in hashes.items():
            source = root / name
            if not source.resolve().is_relative_to(root) or not source.is_file():
                raise ValueError(f"Missing or unsafe tracked input: {name}")
            with source.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"Tracked input changed since execution: {name}")
        return dict(record["metrics"])
    except (OSError, RuntimeError) as exc:
        raise ValueError("Cannot read the tracked metrics or inputs.") from exc


def _run_with_latest_progress(root: Path, card: RunCard, now: datetime) -> RunCard:
    record = _read_run_progress(_progress_file_path(root, card.run_id))
    progress = record[1] if record is not None and record[0] == card.run_id else None
    return _resolve_run_progress(card, progress, now)


def _find_matching_receipt(
    root: Path,
    *,
    run_id: str,
    source_files: list[str],
    started_at: str | None,
    tracked: RunCard | None = None,
) -> tuple[VerificationReceipt | None, list[ToleranceCheck]]:
    receipts = load_workspace_receipts(root)
    if not receipts:
        return None, []

    by_run = [r for r in receipts if r.run_id == run_id]
    if by_run or tracked is not None:
        latest = _latest_linked_receipt(root, by_run, tracked=tracked)
        if latest is None:
            return None, []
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
        key = _receipt_sort_key(rcpt)
        if run_ts is not None:
            delta = abs((key[0] - run_ts).total_seconds())
            if delta > 600.0:
                continue
        else:
            delta = 0.0
        candidates.append((delta, key, rcpt))

    if not candidates:
        return None, []
    matched = min(
        candidates,
        key=lambda item: (not item[2].is_current(root), item[0], -item[1][0].timestamp()),
    )[2]
    return matched, _tolerance_checks_from_receipt(matched)


def _health_from_checks(checks: list[ToleranceCheck]) -> HealthStatus:
    """Derive run health strictly from recorded verification/tolerance checks."""
    if not checks:
        return HealthStatus.UNVERIFIED
    statuses = {c.status for c in checks}
    if HealthStatus.FAIL in statuses:
        return HealthStatus.FAIL
    if HealthStatus.WARN in statuses:
        return HealthStatus.WARN
    if HealthStatus.PASS in statuses:
        return HealthStatus.PASS
    return HealthStatus.UNVERIFIED


def _discover_run_hdf5_datasets(
    root: Path,
    data_files: list[str],
    existing_datasets: list[str],
) -> tuple[list[str], list[str]]:
    """Auto-discover datasets from attached `.h5`/`.hdf5` files when not already recorded."""
    root_resolved = root.resolve()
    explicit_by_file: dict[str, list[str]] = {}
    bare_h5_files: list[str] = []
    out_data_files: list[str] = list(dict.fromkeys(data_files))

    for ref in existing_datasets:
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
        name: str = "",
        study: str | None = None,
        scientific_intent: str = "",
        physical_params: dict[str, Any] | None = None,
        numerical_params: dict[str, Any] | None = None,
        observables: dict[str, Any] | None = None,
        figures: list[str] | None = None,
        figure_captions: dict[str, str] | None = None,
        data_files: list[str] | None = None,
        source_files: list[str] | None = None,
        claim_ids: list[str] | None = None,
        status: Literal["planned", "running", "success", "failed", "crashed", "cancelled"] = "success",
        verify: VerifyPhysicsInput | None = None,
        run_id: str | None = None,
        workspace: str | None = None,
    ) -> dict[str, Any]:
        """Log or update a study run (`run_id` on retries; `verify={}` checks captured METRICS_JSON) with figures, captions, and data."""
        try:
            root = _resolve_workspace(workspace, default_root)
            store = LemmataRunStore(root)
            eff_run_id = (
                run_id.strip()
                if isinstance(run_id, str) and run_id.strip()
                else (
                    os.environ.get("LEMMATA_TRACKED_RUN_ID", "").strip()
                    or os.environ.get("LEMMATA_RUN_ID", "").strip()
                    or None
                )
            )
            existing_card = store.get_run(eff_run_id) if eff_run_id else None
            if existing_card is not None:
                existing_card = _run_with_latest_progress(root, existing_card, datetime.now(UTC))

            resolved_source_files = (
                [
                    _rel_workspace_path(Path(p) if Path(p).is_absolute() else root / p, root)
                    for p in source_files
                ]
                if source_files is not None
                else (list(existing_card.source_files) if existing_card is not None else [])
            )
            clean_study = normalize_prose_escapes(study, single_line=True) if study else ""
            if eff_run_id is None and status == "success" and (
                resolved_source_files or (clean_study and verify is not None)
            ):
                existing_card = _find_recent_track_run_wrapper(
                    store, root, resolved_source_files, study=clean_study
                )
                if existing_card is not None:
                    eff_run_id = existing_card.run_id

            tracked = existing_card is not None and "track_run_wrapper" in existing_card.tags
            imported = None
            if existing_card is not None and tracked:
                if status == "success" and existing_card.status != RunStatus.SUCCESS:
                    raise ValueError(f"Tracked attempt {existing_card.run_id} is {existing_card.status}.")
                if clean_study and any(
                    tag.startswith("study:") and tag != f"study:{clean_study}" for tag in existing_card.tags
                ):
                    raise ValueError(f"Study conflicts with tracked run_id {existing_card.run_id}.")
                for supplied, recorded in (
                    (physical_params, existing_card.parameters.physical),
                    (numerical_params, existing_card.parameters.numerical),
                ):
                    for key, value in (supplied or {}).items():
                        if key in recorded and recorded[key] != value:
                            raise ValueError(f"Parameter {key} conflicts with tracked run_id {existing_card.run_id}.")
                if source_files is not None and existing_card.source_files and (
                    existing_card.source_files[0] not in resolved_source_files
                ):
                    raise ValueError(f"Include the script for tracked run_id {existing_card.run_id}.")
                resolved_source_files = list(dict.fromkeys([*existing_card.source_files, *resolved_source_files]))
                if verify is not None and not verify.metrics and status == "success":
                    sources = verify.source_files if verify.source_files is not None else resolved_source_files
                    imported = _tracked_metrics(root, existing_card, sources)
                    if imported:
                        if set(resolved_source_files) != set(sources):
                            raise ValueError("Automatic checks require the same tracked sources.")
                        for requested, recorded_paths in (
                            (figures, existing_card.figures),
                            (data_files, existing_card.data_files),
                        ):
                            for ref in requested or []:
                                path = resolve_workspace_file(root, ref.partition("#")[0])
                                if not path or path not in recorded_paths:
                                    raise ValueError(
                                        f"{ref} was not captured for run_id {existing_card.run_id}. "
                                        "Use its own run or supply explicit checks."
                                    )
                        verify = verify.model_copy(update={"metrics": imported})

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

            resolved_figures = list(existing_card.figures) if existing_card is not None else []
            if figures is not None:
                resolved_figures = list(dict.fromkeys([*(resolved_figures if tracked else []), *figures]))
            elif not tracked and not resolved_figures and status == "success":
                resolved_figures = _discover_run_figures(root, resolved_source_files)

            obs_dict = dict(existing_card.observables) if existing_card is not None else {}
            if observables is not None:
                obs_dict = {**obs_dict, **observables} if tracked else dict(observables)

            def _norm_ref(raw_ref: str) -> str:
                file_part, sep, frag = raw_ref.partition("#")
                rel = _rel_workspace_path(
                    Path(file_part) if Path(file_part).is_absolute() else root / file_part,
                    root,
                )
                return f"{rel}#{frag}" if sep else rel

            merged_tags = list(existing_card.tags) if existing_card is not None else []
            if clean_study and not any(t.startswith("study:") for t in merged_tags):
                merged_tags.insert(0, f"study:{clean_study}")

            merged_claims = (
                list(
                    dict.fromkeys(
                        [*(existing_card.claim_ids if existing_card is not None else []), *claim_ids]
                    )
                )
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
            zero_delta_warning: str | None = None
            if verify is not None:
                receipt, verification_out = _run_inline_verification(
                    root,
                    verify,
                    default_source_files=resolved_source_files,
                    run_id=final_run_id,
                )
                if imported:
                    verification_out["metrics_source"] = "track_run"
                    verification_out["metric_count"] = len(imported)
                receipt_id = receipt.receipt_id
                verified = bool(receipt.has_non_vacuous_pass())
                receipt_drift_warning = (
                    str(verification_out["receipt_drift_warning"])
                    if verification_out.get("receipt_drift_warning")
                    else None
                )
                zero_delta_warning = (
                    str(verification_out["zero_delta_warning"])
                    if verification_out.get("zero_delta_warning")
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
            elif status == "success":
                matched_rcpt, receipt_checks = _find_matching_receipt(
                    root,
                    run_id=final_run_id,
                    source_files=resolved_source_files,
                    started_at=started_at,
                    tracked=existing_card if tracked else None,
                )
                if matched_rcpt is not None:
                    receipt_id = matched_rcpt.receipt_id
                    resolved_health_checks = receipt_checks
                    is_curr = matched_rcpt.is_current(root)
                    verified = bool(matched_rcpt.has_non_vacuous_pass() and is_curr)
                    if not matched_rcpt.passed:
                        verify_health = HealthStatus.FAIL
                    elif verified:
                        verify_health = HealthStatus.PASS
                    else:
                        verify_health = HealthStatus.UNVERIFIED
                    if not is_curr and matched_rcpt.has_non_vacuous_pass():
                        drifted = _find_receipt_source_drift(root, matched_rcpt)
                        if drifted:
                            receipt_drift_warning = (
                                f"Matched receipt {matched_rcpt.receipt_id} invalidated by "
                                f"source_sha256 drift in: {', '.join(drifted)}. "
                                "Re-verify affected scripts before finalizing claims."
                            )

            # Derive health strictly from status and verification checks/receipts (never self-certified).
            if status in {"failed", "crashed"}:
                eff_health = HealthStatus.FAIL
            elif status in {"planned", "running", "cancelled"}:
                eff_health = HealthStatus.UNVERIFIED
            elif verify_health is not None:
                eff_health = verify_health
            else:
                eff_health = _health_from_checks(resolved_health_checks)

            progress_obj: RunProgress | None = (
                existing_card.progress if existing_card is not None else None
            )
            if status in {"planned", "running"}:
                progress_obj = RunProgress(
                    state=status,
                    elapsed_seconds=_compute_elapsed_seconds(started_at),
                    started_at=started_at,
                    updated_at=now_iso,
                )
            elif progress_obj is not None and not (tracked and status == "success"):
                progress_obj = progress_obj.model_copy(
                    update={
                        "state": "completed" if status == "success" else status,
                        "pct": 100.0 if status == "success" else progress_obj.pct,
                        "elapsed_seconds": (
                            runtime_seconds
                            if runtime_seconds is not None
                            else progress_obj.elapsed_seconds
                        ),
                        "pid": None,
                        "updated_at": now_iso,
                    }
                )

            eff_intent = (
                normalize_prose_escapes(scientific_intent)
                if scientific_intent.strip()
                else (
                    existing_card.scientific_intent
                    if existing_card is not None and existing_card.scientific_intent.strip()
                    else _extract_script_docstring(root, resolved_source_files)
                )
            )
            if name.strip():
                eff_name = normalize_prose_escapes(name, single_line=True)
            elif existing_card is not None and existing_card.name.strip():
                eff_name = existing_card.name
            elif resolved_source_files:
                eff_name = Path(resolved_source_files[0]).stem or final_run_id
            elif clean_study:
                eff_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", clean_study.lower()).strip("-._")[:60] or final_run_id
            else:
                eff_name = final_run_id

            existing_h5 = list(existing_card.hdf5_datasets) if existing_card is not None else []
            raw_data_files = (
                [_norm_ref(df) for df in data_files if df and df.strip()]
                if data_files is not None
                else (list(existing_card.data_files) if existing_card is not None else [])
            )
            if tracked and existing_card is not None:
                raw_data_files = list(dict.fromkeys([*existing_card.data_files, *raw_data_files]))
            if status not in {"planned", "running"}:
                resolved_data_files, resolved_h5 = _discover_run_hdf5_datasets(
                    root, raw_data_files, existing_h5
                )
            else:
                resolved_data_files, resolved_h5 = raw_data_files, existing_h5

            card = RunCard(
                **(existing_card.model_dump(include={
                    "conventions_sha256", "primary_observable", "observable_labels",
                    "parameter_labels", "coverage", "custom_views", "inspectors", "host",
                }) if existing_card is not None else {}),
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
                source_files=resolved_source_files,
                health_checks=resolved_health_checks,
                overall_health=eff_health,
                progress=progress_obj,
                figures=resolved_figures,
                hdf5_datasets=resolved_h5,
                data_files=resolved_data_files,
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
                        "completed": None,
                        "total": None,
                        "pct": None,
                        "stage": "",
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

            scoped_fig_datasets = _scope_figure_used_datasets(
                resolved_figures,
                saved.data_files,
                saved.hdf5_datasets,
            )
            norm_captions: dict[str, str] = {}
            bare_captions: dict[str, str] = {}
            for raw_fig_key, raw_cap in (figure_captions or {}).items():
                if not isinstance(raw_fig_key, str) or not isinstance(raw_cap, str):
                    continue
                key_clean = raw_fig_key.strip()
                if not key_clean:
                    continue
                kp = Path(key_clean)
                rel_key = _rel_workspace_path(kp if kp.is_absolute() else root / kp, root)
                cap_clean = clean_figure_caption(raw_cap, rel_key, key_clean)
                if not cap_clean:
                    continue
                norm_captions[key_clean] = cap_clean
                norm_captions[rel_key] = cap_clean
                if "/" not in key_clean and "\\" not in key_clean:
                    bare_captions[kp.name] = cap_clean

            uncaptioned_figures: list[str] = []
            for fig in resolved_figures:
                fpath = Path(fig)
                abs_fig = fpath if fpath.is_absolute() else root / fpath
                if abs_fig.is_file() and abs_fig.resolve().is_relative_to(root.resolve()):
                    rel_fig = _rel_workspace_path(abs_fig, root)
                    cap = clean_figure_caption(
                        norm_captions.get(rel_fig)
                        or norm_captions.get(fig)
                        or bare_captions.get(abs_fig.name),
                        rel_fig,
                        fig,
                    )
                    existing_traces = store.trace_figure(abs_fig)
                    has_persisted_caption = any(
                        previous.fig_path == rel_fig
                        and bool(clean_figure_caption(previous.caption, rel_fig))
                        for previous in existing_traces
                    )
                    if not cap and not has_persisted_caption and rel_fig not in uncaptioned_figures:
                        uncaptioned_figures.append(rel_fig)
                    if not any(
                        previous.fig_path == rel_fig
                        and saved.run_id in previous.run_ids
                        and previous.used_datasets == scoped_fig_datasets
                        and (not cap or previous.caption == cap)
                        for previous in existing_traces
                    ):
                        store.register_figure(
                            abs_fig,
                            [saved.run_id],
                            used_datasets=scoped_fig_datasets,
                            caption=cap,
                        )

            figure_caption_warning: str | None = None
            if uncaptioned_figures:
                preview = ", ".join(uncaptioned_figures[:5])
                extra = (
                    f" (+{len(uncaptioned_figures) - 5} more)"
                    if len(uncaptioned_figures) > 5
                    else ""
                )
                figure_caption_warning = (
                    f"Figure(s) logged without captions: {preview}{extra}. "
                    "Pass figure_captions={path: '...'} explaining axes (units/scale/denominator), "
                    "plotted series/controls, and fixed setup."
                )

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
            if saved.parameters.physical or saved.parameters.numerical:
                out["parameters"] = saved.parameters.model_dump(mode="json")
            if saved.observables:
                out["observables"] = saved.observables
            if saved.claim_ids:
                out["claim_ids"] = saved.claim_ids
            if saved.figures:
                out["figures"] = saved.figures
            if saved.data_files:
                out["data_files"] = saved.data_files
            if saved.health_checks:
                out["health_checks"] = [hc.model_dump(mode="json") for hc in saved.health_checks]
            if verification_out is not None:
                out["verification"] = verification_out
            if zero_delta_warning:
                out["zero_delta_warning"] = zero_delta_warning
            if receipt_drift_warning:
                out["receipt_drift_warning"] = receipt_drift_warning
            plot_lint_warnings: list[dict[str, Any]] = []
            if saved.figures and saved.source_files:
                lint_hits = lint_workspace_figures(root, source_files=saved.source_files)
                plot_lint_warnings = [hit.model_dump(mode="json") for hit in lint_hits]

            if figure_caption_warning:
                out["figure_caption_warning"] = figure_caption_warning
            if plot_lint_warnings:
                out["plot_lint_warnings"] = plot_lint_warnings
            add_evidence_context(out, root, saved=saved, store=store)
            return out
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="log_study_run",
                hint=(
                    "Pass optional name/study/scientific_intent (defaults from tracked run or script docstring), "
                    "physical_params/numerical_params/observables (dicts), figures/data_files/source_files, "
                    "claim_ids, optional verify (VerifyPhysicsInput), and status in "
                    "{'planned','running','success','failed','crashed','cancelled'}."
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
    ) -> dict[str, Any]:
        """List studies, inspect runs/axes, or slice data files."""
        try:
            root = _resolve_workspace(workspace, default_root)
            svc = WorkbenchService(root)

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
                relative = resolve_workspace_file(root, hdf5_path)
                if not relative:
                    raise ValueError("Choose an existing HDF5 file inside the workspace.")
                h5_resolved = str(root / relative)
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
                    "or hdf5_path/data_path with optional dataset and selection."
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
