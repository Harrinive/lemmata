"""Study grouping, regime heatmaps, and parameter comparisons for `WorkbenchService`."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from lemmata_core import (
    HealthStatus,
    RunCard,
    RunStatus,
    StudyGroup,
    ToleranceCheck,
    VerificationReceipt,
    load_workspace_receipts,
)
from lemmata_kg import parse_claim_markdown
from lemmata_runs import compare_runcards_intersection

from lemmata_cli.service_base import _ServiceBase
from lemmata_cli.service_formatting import (
    _HEALTH_SEVERITY,
    _format_headline_range,
    _format_number,
    _is_numeric,
    _pluralize,
    _vscode_file_uri,
    format_physics_key,
    rank_observable_key,
    truncate_word_boundary,
)

_DATA_FORMAT_BY_SUFFIX: dict[str, str] = {
    ".h5": "hdf5",
    ".hdf5": "hdf5",
    ".npz": "npz",
    ".npy": "npy",
    ".csv": "csv",
    ".tsv": "csv",
    ".json": "json",
}


def _infer_data_file_format(path_str: str) -> str:
    suffix = Path(path_str).suffix.lower()
    return _DATA_FORMAT_BY_SUFFIX.get(suffix, suffix.lstrip(".") or "binary")


def _axis_value_matches(actual: Any, target: Any) -> bool:
    if isinstance(actual, bool) or isinstance(target, bool):
        return isinstance(actual, bool) and isinstance(target, bool) and actual == target
    if _is_numeric(actual):
        if _is_numeric(target):
            return float(actual) == float(target)
        if isinstance(target, str):
            try:
                return float(actual) == float(target.strip())
            except ValueError:
                return False
        return False
    return bool(actual == target)


_STUDY_TITLE_MAX_CHARS = 96

_GENERIC_RUN_NAME_RE = re.compile(
    r"^(?:run|sweep|pt|point|step|idx|trial|sample|sim|job|test)(?:[\s_-]+(?:#?\d+|[a-z]))*$",
    re.IGNORECASE,
)


def _is_descriptive_run_name(name: str) -> bool:
    cleaned = name.strip()
    if not cleaned or _GENERIC_RUN_NAME_RE.match(cleaned):
        return False
    return len(cleaned.split()) >= 2


def _receipt_sort_key(receipt: VerificationReceipt) -> tuple[datetime, str, str]:
    try:
        parsed = datetime.fromisoformat(receipt.created_at.replace("Z", "+00:00"))
        stamp = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    except ValueError:
        stamp = datetime.min.replace(tzinfo=UTC)
    return (stamp, receipt.created_at, receipt.receipt_id)


def _receipt_has_passing_convergence(receipt: VerificationReceipt | None) -> bool:
    if receipt is None or not receipt.passed:
        return False
    return any(
        inv.name.startswith("convergence")
        and inv.passed
        and inv.status == HealthStatus.PASS
        and inv.observations > 0
        for inv in receipt.results
    )


def _receipt_is_verified_check(receipt: VerificationReceipt | None) -> bool:
    if receipt is None or not receipt.passed:
        return False
    return receipt.has_non_vacuous_pass() or _receipt_has_passing_convergence(receipt)


def _receipt_health_checks(receipt: VerificationReceipt) -> list[dict[str, Any]]:
    return [
        ToleranceCheck(
            name=inv.name,
            value=inv.measured,
            tolerance=inv.tolerance,
            status=inv.status,
            detail=inv.message,
        ).model_dump(mode="json")
        for inv in receipt.results
    ]


def _extract_axis_value(run: RunCard, axis: str) -> Any:
    if axis.startswith("num."):
        return run.parameters.numerical.get(axis[4:])
    if axis in run.parameters.physical:
        return run.parameters.physical.get(axis)
    return run.parameters.numerical.get(axis)


class _StudiesMixin(_ServiceBase):
    if TYPE_CHECKING:
        def _discover_custom_views(
            self,
            study_id: str,
            study_title: str,
            study_tags: list[str],
            run_view_paths: list[str],
        ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]: ...

        def _discover_inspectors(
            self,
            study_id: str,
            study_title: str,
            study_tags: list[str],
            run_inspector_paths: list[str],
        ) -> list[dict[str, Any]]: ...

    @staticmethod
    def _study_key_for_run(run: RunCard) -> tuple[str, str]:
        for tag in run.tags:
            if tag.startswith("study:"):
                label = tag.split(":", 1)[1].strip()
                if label:
                    sid = f"study-{hashlib.sha256(label.encode()).hexdigest()[:10]}"
                    return sid, truncate_word_boundary(label, max_chars=_STUDY_TITLE_MAX_CHARS)
        if run.logic_hash:
            sid = f"study-{run.logic_hash[:10]}"
            if _is_descriptive_run_name(run.name):
                base_title = run.name.strip()
            else:
                base_title = run.scientific_intent.strip() or re.sub(
                    r"[_-]?(?:pt|point|run|step|idx|sweep)?[_-]?\d+$", "", run.name
                ).replace("_", " ").replace("-", " ").strip()
            return sid, truncate_word_boundary(
                base_title or run.name.replace("_", " "), max_chars=_STUDY_TITLE_MAX_CHARS
            )
        stem = re.sub(r"[_-]?(?:pt|point|run|step|idx|n)?[_-]?\d+$", "", run.name).strip("_- ")
        label = (stem or run.name).replace("_", " ")
        sid = f"study-{hashlib.sha256(label.lower().encode()).hexdigest()[:10]}"
        return sid, truncate_word_boundary(label, max_chars=_STUDY_TITLE_MAX_CHARS)

    def _group_runs_by_study(
        self, runs: list[RunCard]
    ) -> dict[str, tuple[str, list[RunCard]]]:
        grouped: dict[str, tuple[str, list[RunCard]]] = {}
        for r in sorted(runs, key=lambda run: (run.started_at or "", run.run_id)):
            sid, default_title = self._study_key_for_run(r)
            if sid not in grouped:
                grouped[sid] = (default_title, [])
            grouped[sid][1].append(r)
        return grouped

    def _load_latest_receipts_by_run(self) -> dict[str, VerificationReceipt]:
        latest: dict[str, tuple[tuple[datetime, str, str], VerificationReceipt]] = {}
        for receipt in load_workspace_receipts(self.workspace):
            if not receipt.run_id:
                continue
            key = _receipt_sort_key(receipt)
            prev = latest.get(receipt.run_id)
            if prev is None or key > prev[0]:
                latest[receipt.run_id] = (key, receipt)
        return {run_id: pair[1] for run_id, pair in latest.items()}

    def _load_claim_ids_by_run(self) -> dict[str, list[str]]:
        claims_dir = self.workspace / "knowledge" / "claims"
        if not claims_dir.is_dir():
            return {}
        mapping: dict[str, list[str]] = defaultdict(list)
        for path in sorted(claims_dir.glob("*.md")):
            if not path.is_file():
                continue
            try:
                node, _ = parse_claim_markdown(
                    path.read_text(encoding="utf-8"), default_id=path.stem
                )
            except Exception:
                continue
            for art in node.artifacts:
                if art.run_id and node.id not in mapping[art.run_id]:
                    mapping[art.run_id].append(node.id)
        return dict(mapping)

    def _build_study_record(
        self,
        study_id: str,
        default_title: str,
        runs: list[RunCard],
        state_entry: dict[str, Any],
        *,
        include_runs: bool = False,
        include_thumbnails: bool = True,
        receipts_by_run: dict[str, VerificationReceipt] | None = None,
        claim_ids_by_run: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        runs_sorted = sorted(runs, key=lambda r: (r.started_at or "", r.run_id))
        run_count = len(runs_sorted)
        receipts_map = (
            self._load_latest_receipts_by_run() if receipts_by_run is None else receipts_by_run
        )
        claims_map = (
            self._load_claim_ids_by_run() if claim_ids_by_run is None else claim_ids_by_run
        )

        converged = 0
        unchecked = 0
        for r in runs_sorted:
            if r.coverage is not None:
                if (
                    r.status == RunStatus.SUCCESS
                    and r.overall_health not in {HealthStatus.FAIL, HealthStatus.WARN}
                    and r.coverage.total_points > 0
                    and r.coverage.converged_points == r.coverage.total_points
                    and r.coverage.failed_points == 0
                    and r.coverage.oom_points == 0
                ):
                    converged += 1
            else:
                receipt = receipts_map.get(r.run_id)
                if not _receipt_is_verified_check(receipt):
                    unchecked += 1
                elif (
                    r.status == RunStatus.SUCCESS
                    and r.overall_health not in {HealthStatus.FAIL, HealthStatus.WARN}
                    and _receipt_has_passing_convergence(receipt)
                ):
                    converged += 1
        failed = sum(
            1
            for r in runs_sorted
            if r.status in {RunStatus.FAILED, RunStatus.CRASHED} or r.overall_health == HealthStatus.FAIL
        )
        warned = sum(1 for r in runs_sorted if r.overall_health == HealthStatus.WARN)

        if failed > 0:
            health = HealthStatus.FAIL if failed == run_count else HealthStatus.WARN
        elif warned > 0:
            health = HealthStatus.WARN
        elif any(r.overall_health == HealthStatus.PASS for r in runs_sorted):
            health = HealthStatus.PASS
        else:
            health = HealthStatus.UNVERIFIED

        all_phys: dict[str, list[Any]] = defaultdict(list)
        all_num: dict[str, list[Any]] = defaultdict(list)
        all_obs: dict[str, list[Any]] = defaultdict(list)
        explicit_obs_labels: dict[str, str] = {}
        explicit_param_labels: dict[str, str] = {}
        primary_obs: str | None = None
        source_files: list[str] = []

        for r in runs_sorted:
            for k, v in r.parameters.physical.items():
                all_phys[k].append(v)
            for k, v in r.parameters.numerical.items():
                all_num[k].append(v)
            for k, v in r.observables.items():
                all_obs[k].append(v)
            for k, lbl in r.observable_labels.items():
                if lbl and lbl.strip():
                    explicit_obs_labels[k] = lbl.strip()
            for k, lbl in r.parameter_labels.items():
                if lbl and lbl.strip():
                    explicit_param_labels[k] = lbl.strip()
            if r.primary_observable and r.primary_observable.strip():
                primary_obs = r.primary_observable.strip()
            for sf in r.source_files:
                norm_sf = self._normalize_rel_path(sf) or sf
                if norm_sf and norm_sf not in source_files:
                    source_files.append(norm_sf)

        conv_labels = self._load_convention_labels()

        constant_params: dict[str, Any] = {}
        varying_params: dict[str, list[Any]] = {}

        def _partition(bucket: dict[str, list[Any]], prefix: str = "") -> None:
            for key, vals in sorted(bucket.items()):
                uniq: list[Any] = []
                for v in vals:
                    if v not in uniq:
                        uniq.append(v)
                full_key = f"{prefix}{key}"
                if len(uniq) == 1 and len(vals) == run_count:
                    constant_params[full_key] = uniq[0]
                elif len(uniq) > 1:
                    if all(_is_numeric(x) for x in uniq):
                        uniq = sorted(uniq, key=lambda x: float(x))
                    varying_params[full_key] = uniq

        _partition(all_phys)
        _partition(all_num, prefix="num.")

        observable_labels: dict[str, str] = {
            k: format_physics_key(k, explicit_obs_labels, conv_labels)
            for k in sorted(all_obs)
        }
        parameter_labels: dict[str, str] = {}
        for full_k in sorted(set(constant_params) | set(varying_params)):
            lbl = format_physics_key(full_k, explicit_param_labels, conv_labels)
            parameter_labels[full_k] = lbl
            if full_k.startswith("num."):
                parameter_labels.setdefault(full_k[4:], lbl)

        headline_obs: str | None = None
        headline_obs_label: str | None = None
        headline_range: str | None = None
        ranked_obs = sorted(all_obs.items(), key=lambda kv: rank_observable_key(kv[0], primary_obs))
        for obs_key, vals in ranked_obs:
            nums = [float(v) for v in vals if _is_numeric(v)]
            if nums:
                headline_obs = obs_key
                headline_obs_label = observable_labels[obs_key]
                headline_range = _format_headline_range(headline_obs_label, nums)
                break

        figures: list[str] = []
        figure_run_counts: dict[str, int] = defaultdict(int)
        hdf5_datasets: list[str] = []
        claim_ids: list[str] = []
        merged_claim_ids_by_run: dict[str, list[str]] = {}
        for r in runs_sorted:
            for fig in r.figures:
                rel_fig = self._normalize_rel_path(fig) or fig
                figure_run_counts[rel_fig] += 1
                if rel_fig not in figures:
                    figures.append(rel_fig)
            for ds in r.hdf5_datasets:
                if ds not in hdf5_datasets:
                    hdf5_datasets.append(ds)
            run_cids = list(dict.fromkeys([*r.claim_ids, *claims_map.get(r.run_id, ())]))
            merged_claim_ids_by_run[r.run_id] = run_cids
            for cid in run_cids:
                if cid not in claim_ids:
                    claim_ids.append(cid)

        figure_items: list[dict[str, Any]] = []
        for idx, fig in enumerate(figures[:24]):
            rel_fig = self._normalize_rel_path(fig) or fig
            need_thumb = include_thumbnails and (include_runs or idx == 0)
            data_uri = self._cached_thumbnail_data_uri(fig) if need_thumb else None
            figure_items.append(
                {
                    "path": rel_fig,
                    "name": Path(rel_fig).name,
                    "run_count": figure_run_counts[fig],
                    "data_uri": data_uri,
                    "full_url": self._api_file_url(rel_fig),
                    "vscode_uri": _vscode_file_uri(self.workspace, rel_fig),
                }
            )

        rep_fig = figures[0] if figures else None
        thumb_uri = figure_items[0]["data_uri"] if figure_items else None

        h5_by_file: dict[str, list[str]] = {}
        for ds in hdf5_datasets:
            file_part, _, dset_part = ds.partition("#")
            file_part = file_part.strip()
            if not file_part:
                continue
            norm_file = self._normalize_rel_path(file_part) or file_part
            bucket = h5_by_file.setdefault(norm_file, [])
            dset_clean = dset_part.strip() or "/"
            if dset_clean not in bucket:
                bucket.append(dset_clean)

        hdf5_files: list[dict[str, Any]] = [
            {
                "path": fpath,
                "name": Path(fpath).name,
                "datasets": dsets,
                "vscode_uri": _vscode_file_uri(self.workspace, fpath),
            }
            for fpath, dsets in h5_by_file.items()
        ]

        data_by_file: dict[str, dict[str, Any]] = {}
        for h5_entry in hdf5_files:
            data_by_file[h5_entry["path"]] = {
                "path": h5_entry["path"],
                "name": h5_entry["name"],
                "format": "hdf5",
                "datasets": list(h5_entry["datasets"]),
                "vscode_uri": h5_entry["vscode_uri"],
            }
        for r in runs_sorted:
            for raw_df in r.data_files:
                file_part, _, dset_part = raw_df.partition("#")
                file_part = file_part.strip()
                if not file_part:
                    continue
                norm_df = self._normalize_rel_path(file_part) or file_part
                entry = data_by_file.get(norm_df)
                if entry is None:
                    entry = {
                        "path": norm_df,
                        "name": Path(norm_df).name,
                        "format": _infer_data_file_format(norm_df),
                        "datasets": [],
                        "vscode_uri": _vscode_file_uri(self.workspace, norm_df),
                    }
                    data_by_file[norm_df] = entry
                dset_clean = dset_part.strip()
                if dset_clean and dset_clean not in entry["datasets"]:
                    entry["datasets"].append(dset_clean)
        data_files: list[dict[str, Any]] = list(data_by_file.values())

        logic_hashes = sorted({r.logic_hash for r in runs_sorted if r.logic_hash})
        intents = [r.scientific_intent.strip() for r in runs_sorted if r.scientific_intent.strip()]
        intent = intents[0] if intents else ""
        updated_at = max((r.started_at or "" for r in runs_sorted), default="") or None

        pinned = bool(state_entry.get("pinned", any(r.pinned for r in runs_sorted)))
        archived = bool(state_entry.get("archived", False))
        title = truncate_word_boundary(
            str(state_entry.get("title") or default_title), max_chars=_STUDY_TITLE_MAX_CHARS
        )

        group = StudyGroup(
            study_id=study_id,
            title=title,
            logic_hash=logic_hashes[0] if logic_hashes else None,
            scientific_intent=intent,
            run_ids=[r.run_id for r in runs_sorted],
            run_count=run_count,
            converged_count=converged,
            failed_count=failed,
            overall_health=health,
            pinned=pinned,
            archived=archived,
            constant_params=constant_params,
            varying_params=varying_params,
            headline_observable=headline_obs,
            headline_observable_label=headline_obs_label,
            headline_range=headline_range,
            observable_labels=observable_labels,
            parameter_labels=parameter_labels,
            source_files=source_files,
            representative_figure=rep_fig,
            figures=figures,
            hdf5_datasets=hdf5_datasets,
            claim_ids=claim_ids,
            updated_at=updated_at,
        )

        record: dict[str, Any] = dict(group.model_dump(mode="json"))
        record["unchecked_count"] = unchecked
        record["warned_count"] = warned
        record["successful_count"] = sum(r.status == RunStatus.SUCCESS for r in runs_sorted)
        record["coverage_pct"] = round(100.0 * converged / run_count, 1) if run_count else 0.0
        record["thumbnail_data_uri"] = thumb_uri
        record["figure_items"] = figure_items
        record["hdf5_files"] = hdf5_files
        record["data_files"] = data_files
        record["varying_summary"] = [
            f"{parameter_labels.get(k, k)} ({len(vals)} pts: {_format_number(vals[0])}–{_format_number(vals[-1])})"
            if len(vals) > 1 and _is_numeric(vals[0]) and _is_numeric(vals[-1])
            else f"{parameter_labels.get(k, k)} ({_pluralize(len(vals), 'val')})"
            for k, vals in list(varying_params.items())[:3]
        ]

        if include_runs:
            varying_phys_keys = [k for k in varying_params if not k.startswith("num.")]
            varying_num_keys = [k[4:] for k in varying_params if k.startswith("num.")]
            varying_obs_keys = [
                k
                for k, vals in ranked_obs
                if len({str(v) for v in vals}) > 0
            ]

            table_rows: list[dict[str, Any]] = []
            for r in runs_sorted:
                receipt = receipts_map.get(r.run_id)
                row_health_checks = (
                    [hc.model_dump(mode="json") for hc in r.health_checks]
                    if r.health_checks
                    else (_receipt_health_checks(receipt) if receipt is not None else [])
                )
                row: dict[str, Any] = {
                    "run_id": r.run_id,
                    "name": r.name,
                    "status": r.status.value,
                    "health": r.overall_health.value,
                    "pinned": r.pinned,
                    "figures": r.figures,
                    "hdf5_datasets": r.hdf5_datasets,
                    "params": {k: r.parameters.physical.get(k) for k in varying_phys_keys},
                    "numerical": {k: r.parameters.numerical.get(k) for k in varying_num_keys},
                    "observables": {k: r.observables.get(k) for k in varying_obs_keys},
                    "all_params": dict(r.parameters.physical),
                    "all_numerical": dict(r.parameters.numerical),
                    "all_observables": dict(r.observables),
                    "health_checks": row_health_checks,
                    "coverage": r.coverage.model_dump(mode="json") if r.coverage is not None else None,
                    "claim_ids": list(merged_claim_ids_by_run.get(r.run_id, r.claim_ids)),
                    "source_files": [self._normalize_rel_path(sf) or sf for sf in r.source_files],
                    "data_files": [self._normalize_rel_path(df) or df for df in r.data_files],
                    "tags": list(r.tags),
                    "scientific_intent": r.scientific_intent,
                    "host": r.host,
                    "started_at": r.started_at,
                    "runtime_seconds": r.runtime_seconds,
                    "logic_hash": r.logic_hash,
                }
                table_rows.append(row)

            all_axes: list[dict[str, Any]] = []
            for full_k, vals in varying_params.items():
                is_num_source = full_k.startswith("num.")
                clean_k = full_k[4:] if is_num_source else full_k
                all_axes.append(
                    {
                        "key": full_k,
                        "clean_key": clean_k,
                        "source": "numerical" if is_num_source else "physical",
                        "label": parameter_labels.get(full_k, full_k),
                        "is_numeric": bool(vals) and all(_is_numeric(v) for v in vals),
                        "values": vals,
                    }
                )

            numeric_axes: list[tuple[str, str, str, list[float]]] = []
            for k, vals in varying_params.items():
                if len(vals) >= 2 and all(_is_numeric(v) for v in vals):
                    source = "numerical" if k.startswith("num.") else "params"
                    clean_k = k[4:] if k.startswith("num.") else k
                    axis_lbl = parameter_labels.get(k) or format_physics_key(k, explicit_param_labels, conv_labels)
                    numeric_axes.append((clean_k, source, axis_lbl, [float(v) for v in vals]))

            heatmaps: list[dict[str, Any]] = []
            if len(numeric_axes) >= 2:
                (x_name, x_src, x_disp, x_vals), (y_name, y_src, y_disp, y_vals) = (
                    numeric_axes[0],
                    numeric_axes[1],
                )
                for obs_key in varying_obs_keys:
                    grid: list[list[float | None]] = [
                        [None for _ in x_vals] for _ in y_vals
                    ]
                    health_grid: list[list[str | None]] = [
                        [None for _ in x_vals] for _ in y_vals
                    ]
                    valid_vals: list[float] = []
                    for r in runs_sorted:
                        xv = (r.parameters.numerical if x_src == "numerical" else r.parameters.physical).get(x_name)
                        yv = (r.parameters.numerical if y_src == "numerical" else r.parameters.physical).get(y_name)
                        zv = r.observables.get(obs_key)
                        if _is_numeric(xv) and _is_numeric(yv) and _is_numeric(zv):
                            assert xv is not None and yv is not None and zv is not None
                            xi = x_vals.index(float(xv))
                            yi = y_vals.index(float(yv))
                            z_float = float(zv)
                            grid[yi][xi] = z_float
                            r_health = r.overall_health.value
                            prev_h = health_grid[yi][xi]
                            if prev_h is None or _HEALTH_SEVERITY.get(r_health, 0) > _HEALTH_SEVERITY.get(prev_h, 0):
                                health_grid[yi][xi] = r_health
                            valid_vals.append(z_float)
                    if valid_vals:
                        heatmaps.append(
                            {
                                "metric": obs_key,
                                "metric_label": observable_labels.get(obs_key, obs_key),
                                "x_label": x_name,
                                "x_display_label": x_disp,
                                "y_label": y_name,
                                "y_display_label": y_disp,
                                "x_values": x_vals,
                                "y_values": y_vals,
                                "grid": grid,
                                "health_grid": health_grid,
                                "z_min": min(valid_vals),
                                "z_max": max(valid_vals),
                            }
                        )

            stepper_axes: list[dict[str, Any]] = []
            for axis_name, axis_src, axis_disp, axis_vals in numeric_axes:
                steps: list[dict[str, Any]] = []
                for v in axis_vals:
                    matching: list[RunCard] = []
                    for m in runs_sorted:
                        raw_v = (
                            m.parameters.numerical if axis_src == "numerical" else m.parameters.physical
                        ).get(axis_name)
                        if _is_numeric(raw_v) and raw_v is not None and float(raw_v) == v:
                            matching.append(m)
                    first_fig = next((f for m in matching for f in m.figures), None)
                    rel_first = self._normalize_rel_path(first_fig) if first_fig else None
                    fig_uri = (
                        self._cached_thumbnail_data_uri(first_fig)
                        if (include_thumbnails and first_fig)
                        else None
                    )
                    obs_summary = {}
                    for ok in varying_obs_keys[:4]:
                        nums = [float(m.observables[ok]) for m in matching if _is_numeric(m.observables.get(ok))]
                        if nums:
                            obs_summary[ok] = round(sum(nums) / len(nums), 6)
                    steps.append(
                        {
                            "value": v,
                            "label": _format_number(v),
                            "run_count": len(matching),
                            "run_ids": [m.run_id for m in matching],
                            "figure": rel_first or first_fig,
                            "figure_data_uri": fig_uri,
                            "figure_full_url": self._api_file_url(rel_first) if rel_first else None,
                            "observables": obs_summary,
                        }
                    )
                stepper_axes.append({"axis": axis_name, "axis_label": axis_disp, "steps": steps})

            h5_targets: list[dict[str, Any]] = [
                {
                    "spec": f"{entry['path']}#{entry['datasets'][0]}" if entry["datasets"] else entry["path"],
                    "file": entry["path"],
                    "path": entry["path"],
                    "dataset": entry["datasets"][0] if entry["datasets"] else "/",
                    "datasets": entry["datasets"],
                    "name": entry["name"],
                    "vscode_uri": entry["vscode_uri"],
                }
                for entry in hdf5_files
            ]

            study_tags: list[str] = list(
                dict.fromkeys(tag for r in runs_sorted for tag in r.tags)
            )
            run_view_paths: list[str] = list(
                dict.fromkeys(vp for r in runs_sorted for vp in r.custom_views)
            )
            run_inspector_paths: list[str] = list(
                dict.fromkeys(ip for r in runs_sorted for ip in r.inspectors)
            )

            custom_views, custom_view_warnings = self._discover_custom_views(
                study_id, title, study_tags, run_view_paths
            )
            inspectors = self._discover_inspectors(
                study_id, title, study_tags, run_inspector_paths
            )

            record["changed_columns"] = {
                "physical": varying_phys_keys,
                "numerical": varying_num_keys,
                "observables": varying_obs_keys,
            }
            record["all_axes"] = all_axes
            record["runs"] = table_rows
            record["heatmaps"] = heatmaps
            record["stepper_axes"] = stepper_axes
            record["gallery"] = figure_items
            record["h5web_targets"] = h5_targets
            record["custom_views"] = custom_views
            record["custom_view_warnings"] = custom_view_warnings
            record["inspectors"] = inspectors

        return record

    def list_studies(
        self,
        *,
        filter_mode: str = "active",
        include_thumbnails: bool = True,
    ) -> dict[str, Any]:
        """Group all runs into scalable Study cards filtered by `active | pinned | archived | all`."""
        runs = self._load_run_cards()
        study_state = self._load_study_state()
        receipts_by_run = self._load_latest_receipts_by_run()
        claim_ids_by_run = self._load_claim_ids_by_run()
        grouped = self._group_runs_by_study(runs)

        studies: list[dict[str, Any]] = []
        for sid, (title, group_runs) in grouped.items():
            rec = self._build_study_record(
                sid,
                title,
                group_runs,
                study_state.get(sid, {}),
                include_runs=False,
                include_thumbnails=include_thumbnails,
                receipts_by_run=receipts_by_run,
                claim_ids_by_run=claim_ids_by_run,
            )
            studies.append(rec)

        studies.sort(key=lambda s: (not s["pinned"], s["archived"], -(s["run_count"]), s["title"].lower()))

        counts = {
            "active": sum(1 for s in studies if not s["archived"]),
            "pinned": sum(1 for s in studies if s["pinned"] and not s["archived"]),
            "archived": sum(1 for s in studies if s["archived"]),
            "all": len(studies),
            "total_runs": len(runs),
        }

        mode = filter_mode.lower()
        if mode == "pinned":
            filtered = [s for s in studies if s["pinned"] and not s["archived"]]
        elif mode == "archived":
            filtered = [s for s in studies if s["archived"]]
        elif mode == "all":
            filtered = studies
        else:
            filtered = [s for s in studies if not s["archived"]]

        return {
            "studies": filtered,
            "counts": counts,
            "filter": mode,
        }

    def get_study_detail(
        self,
        study_id: str,
        *,
        include_thumbnails: bool = True,
    ) -> dict[str, Any] | None:
        """Return full Study detail (heatmaps, changed-only diff table, gallery, stepper, H5Web links)."""
        runs = self._load_run_cards()
        study_state = self._load_study_state()
        grouped = self._group_runs_by_study(runs)
        if study_id not in grouped:
            return None
        title, group_runs = grouped[study_id]
        return self._build_study_record(
            study_id,
            title,
            group_runs,
            study_state.get(study_id, {}),
            include_runs=True,
            include_thumbnails=include_thumbnails,
            receipts_by_run=self._load_latest_receipts_by_run(),
            claim_ids_by_run=self._load_claim_ids_by_run(),
        )

    def toggle_study_pin(self, study_id: str) -> dict[str, Any]:
        if not study_id or not study_id.strip():
            raise ValueError("Missing study_id")
        state = self._load_study_state()
        entry = dict(state.get(study_id, {}))
        if "pinned" in entry:
            current_pinned = bool(entry["pinned"])
        else:
            current_pinned = any(
                r.pinned
                for r in self._load_run_cards()
                if self._study_key_for_run(r)[0] == study_id
            )
        entry["pinned"] = not current_pinned
        state[study_id] = entry
        self._save_study_state(state)
        return {"study_id": study_id, "pinned": entry["pinned"]}

    def toggle_study_archive(self, study_id: str) -> dict[str, Any]:
        if not study_id or not study_id.strip():
            raise ValueError("Missing study_id")
        state = self._load_study_state()
        entry = dict(state.get(study_id, {}))
        entry["archived"] = not bool(entry.get("archived", False))
        state[study_id] = entry
        self._save_study_state(state)
        return {"study_id": study_id, "archived": entry["archived"]}

    def compare_studies_or_slices(
        self,
        *,
        mode: str = "slice",
        study_id: str | None = None,
        axis: str | None = None,
        value_a: Any = None,
        value_b: Any = None,
        study_a_id: str | None = None,
        study_b_id: str | None = None,
        match_keys: list[str] | None = None,
    ) -> dict[str, Any]:
        """Compare two slices within a study or two distinct studies on matched physical coordinates."""
        mode_clean = mode.strip().lower()
        if mode_clean not in {"slice", "studies"}:
            raise ValueError(f"Invalid comparison mode {mode!r}; expected 'slice' or 'studies'")

        runs = self._load_run_cards()
        study_state = self._load_study_state()
        grouped: dict[str, tuple[str, list[RunCard]]] = {
            sid: (
                truncate_word_boundary(
                    str(study_state.get(sid, {}).get("title") or default_title),
                    max_chars=_STUDY_TITLE_MAX_CHARS,
                ),
                group_runs,
            )
            for sid, (default_title, group_runs) in self._group_runs_by_study(runs).items()
        }

        meta: dict[str, Any] = {"mode": mode_clean}

        if mode_clean == "slice":
            if not study_id or not study_id.strip():
                raise ValueError("Missing study_id for slice comparison")
            if not axis or not axis.strip():
                raise ValueError("Missing axis for slice comparison")
            sid_clean = study_id.strip()
            axis_clean = axis.strip()
            if sid_clean not in grouped:
                raise KeyError(f"Study not found: {sid_clean}")

            study_title, group_runs = grouped[sid_clean]
            cards_a = [r for r in group_runs if _axis_value_matches(_extract_axis_value(r, axis_clean), value_a)]
            cards_b = [r for r in group_runs if _axis_value_matches(_extract_axis_value(r, axis_clean), value_b)]

            if match_keys is not None:
                resolved_keys = list(match_keys)
            else:
                phys_axis_to_exclude = None if axis_clean.startswith("num.") else axis_clean
                keys_a: set[str] = set()
                keys_b: set[str] = set()
                for c in cards_a:
                    keys_a.update(c.parameters.physical.keys())
                for c in cards_b:
                    keys_b.update(c.parameters.physical.keys())
                shared = keys_a & keys_b
                if phys_axis_to_exclude is not None:
                    shared.discard(phys_axis_to_exclude)
                resolved_keys = sorted(shared)

            meta.update(
                {
                    "study_id": sid_clean,
                    "study_title": study_title,
                    "axis": axis_clean,
                    "value_a": value_a,
                    "value_b": value_b,
                }
            )
        else:
            if not study_a_id or not study_a_id.strip() or not study_b_id or not study_b_id.strip():
                raise ValueError("Missing study_a_id or study_b_id for studies comparison")
            sa = study_a_id.strip()
            sb = study_b_id.strip()
            if sa not in grouped:
                raise KeyError(f"Study not found: {sa}")
            if sb not in grouped:
                raise KeyError(f"Study not found: {sb}")

            title_a, cards_a = grouped[sa]
            title_b, cards_b = grouped[sb]
            if match_keys is not None:
                resolved_keys = list(match_keys)
            else:
                keys_a = set()
                keys_b = set()
                for c in cards_a:
                    keys_a.update(c.parameters.physical.keys())
                for c in cards_b:
                    keys_b.update(c.parameters.physical.keys())
                resolved_keys = sorted(keys_a & keys_b)

            meta.update(
                {
                    "study_a_id": sa,
                    "study_b_id": sb,
                    "study_a_title": title_a,
                    "study_b_title": title_b,
                    "label_a": title_a,
                    "label_b": title_b,
                }
            )

        comp = compare_runcards_intersection(cards_a, cards_b, match_keys=resolved_keys)

        explicit_param_labels: dict[str, str] = {}
        explicit_obs_labels: dict[str, str] = {}
        for c in (*cards_a, *cards_b):
            for k, lbl in c.parameter_labels.items():
                if lbl and lbl.strip():
                    explicit_param_labels[k] = lbl.strip()
            for k, lbl in c.observable_labels.items():
                if lbl and lbl.strip():
                    explicit_obs_labels[k] = lbl.strip()
        conv_labels = self._load_convention_labels()

        if mode_clean == "slice" and axis:
            axis_label = format_physics_key(axis.strip(), explicit_param_labels, conv_labels)
            meta["axis_label"] = axis_label
            meta["label_a"] = f"{axis_label} = {_format_number(value_a)}"
            meta["label_b"] = f"{axis_label} = {_format_number(value_b)}"

        match_key_labels = {
            k: format_physics_key(k, explicit_param_labels, conv_labels)
            for k in comp.match_keys
        }
        all_obs_keys = sorted(
            {ok for pt in comp.matched for ok in pt.observable_deltas}
        )
        observable_labels = {
            ok: format_physics_key(ok, explicit_obs_labels, conv_labels)
            for ok in all_obs_keys
        }

        payload = dict(comp.model_dump(mode="json"))
        payload.update(meta)
        payload["match_key_labels"] = match_key_labels
        payload["observable_labels"] = observable_labels
        return payload

