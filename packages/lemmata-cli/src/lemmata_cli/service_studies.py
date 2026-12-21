"""Study grouping, regime heatmaps, and parameter comparisons for `WorkbenchService`."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from lemmata_core import HealthStatus, RunCard, RunStatus, StudyGroup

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


class _StudiesMixin(_ServiceBase):
    # -----------------------------------------------------------------------
    # 1. Studies & Sweep Explorer (3-zoom aggregation scaling to 200-2000 runs)
    # -----------------------------------------------------------------------

    @staticmethod
    def _study_key_for_run(run: RunCard) -> tuple[str, str]:
        """Determine stable `(study_id, default_title)` grouping related sweep runs."""
        for tag in run.tags:
            if tag.startswith("study:"):
                label = tag.split(":", 1)[1].strip()
                if label:
                    sid = f"study-{hashlib.sha256(label.encode()).hexdigest()[:10]}"
                    return sid, truncate_word_boundary(label, max_chars=72)
        if run.logic_hash:
            sid = f"study-{run.logic_hash[:10]}"
            base_title = run.scientific_intent.strip() or re.sub(
                r"[_-]?(?:pt|point|run|step|idx|sweep)?[_-]?\d+$", "", run.name
            ).replace("_", " ").replace("-", " ").strip()
            return sid, truncate_word_boundary(base_title or run.name.replace("_", " "), max_chars=72)
        # Fallback: strip trailing point/index suffix
        stem = re.sub(r"[_-]?(?:pt|point|run|step|idx|n)?[_-]?\d+$", "", run.name).strip("_- ")
        label = (stem or run.name).replace("_", " ")
        sid = f"study-{hashlib.sha256(label.lower().encode()).hexdigest()[:10]}"
        return sid, truncate_word_boundary(label, max_chars=72)

    def _build_study_record(
        self,
        study_id: str,
        default_title: str,
        runs: list[RunCard],
        state_entry: dict[str, Any],
        *,
        include_runs: bool = False,
        include_thumbnails: bool = True,
    ) -> dict[str, Any]:
        runs_sorted = sorted(runs, key=lambda r: (r.started_at or "", r.run_id))
        run_count = len(runs_sorted)
        converged = sum(
            1
            for r in runs_sorted
            if r.status == RunStatus.SUCCESS and r.overall_health in {HealthStatus.PASS, HealthStatus.UNVERIFIED}
        )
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

        # Partition physical + numerical params into constant vs varying & merge explicit display metadata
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

        # Humanized labels for every observable & parameter (never expose raw snake_case!)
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

        # Headline observable selected by physics priority (primary_observable > f01/gap > chi > T1 > ... > abs_n)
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

        # Collect figures, datasets, claim links
        figures: list[str] = []
        figure_run_counts: dict[str, int] = defaultdict(int)
        hdf5_datasets: list[str] = []
        claim_ids: list[str] = []
        for r in runs_sorted:
            for fig in r.figures:
                rel_fig = self._normalize_rel_path(fig) or fig
                figure_run_counts[rel_fig] += 1
                if rel_fig not in figures:
                    figures.append(rel_fig)
            for ds in r.hdf5_datasets:
                if ds not in hdf5_datasets:
                    hdf5_datasets.append(ds)
            for cid in r.claim_ids:
                if cid not in claim_ids:
                    claim_ids.append(cid)

        # Cached downscaled thumbnails + full-DPI `/api/file` URLs (never drop >180 KiB PNGs!)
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

        # Deduplicated per-file HDF5 entries (strictly 1 H5Web entry per unique `.h5` file)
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

        logic_hashes = sorted({r.logic_hash for r in runs_sorted if r.logic_hash})
        intents = [r.scientific_intent.strip() for r in runs_sorted if r.scientific_intent.strip()]
        intent = intents[0] if intents else ""
        updated_at = max((r.started_at or "" for r in runs_sorted), default="") or None

        pinned = bool(state_entry.get("pinned", any(r.pinned for r in runs_sorted)))
        archived = bool(state_entry.get("archived", False))
        title = truncate_word_boundary(str(state_entry.get("title") or default_title), max_chars=72)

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
        record["coverage_pct"] = round(100.0 * converged / run_count, 1) if run_count else 0.0
        record["thumbnail_data_uri"] = thumb_uri
        record["figure_items"] = figure_items
        record["hdf5_files"] = hdf5_files
        record["varying_summary"] = [
            f"{parameter_labels.get(k, k)} ({len(vals)} pts: {_format_number(vals[0])}–{_format_number(vals[-1])})"
            if len(vals) > 1 and _is_numeric(vals[0]) and _is_numeric(vals[-1])
            else f"{parameter_labels.get(k, k)} ({_pluralize(len(vals), 'val')})"
            for k, vals in list(varying_params.items())[:3]
        ]

        if include_runs:
            # Changed-only columns
            varying_phys_keys = [k for k in varying_params if not k.startswith("num.")]
            varying_num_keys = [k[4:] for k in varying_params if k.startswith("num.")]
            varying_obs_keys = [
                k
                for k, vals in ranked_obs
                if len({str(v) for v in vals}) > 0
            ]

            table_rows: list[dict[str, Any]] = []
            for r in runs_sorted:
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
                }
                table_rows.append(row)

            # 2D regime heatmaps (pair top 2 numeric varying physical params, or 1 phys + 1 num)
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

            # 1D stepper axes (for parameter stepping)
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
                    fig_uri = self._cached_thumbnail_data_uri(first_fig) if first_fig else None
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

            # Deduplicated HDF5 targets for 1-click VS Code `vscode-h5web` jump (1 per unique `.h5` file)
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

            record["changed_columns"] = {
                "physical": varying_phys_keys,
                "numerical": varying_num_keys,
                "observables": varying_obs_keys,
            }
            record["runs"] = table_rows
            record["heatmaps"] = heatmaps
            record["stepper_axes"] = stepper_axes
            record["gallery"] = figure_items
            record["h5web_targets"] = h5_targets

        return record

    def list_studies(self, *, filter_mode: str = "active") -> dict[str, Any]:
        """Group all runs into scalable Study cards filtered by `active | pinned | archived | all`."""
        runs = self._load_run_cards()
        study_state = self._load_study_state()

        grouped: dict[str, tuple[str, list[RunCard]]] = {}
        for r in runs:
            sid, default_title = self._study_key_for_run(r)
            if sid not in grouped:
                grouped[sid] = (default_title, [])
            grouped[sid][1].append(r)

        studies: list[dict[str, Any]] = []
        for sid, (title, group_runs) in grouped.items():
            rec = self._build_study_record(
                sid, title, group_runs, study_state.get(sid, {}), include_runs=False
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

    def get_study_detail(self, study_id: str) -> dict[str, Any] | None:
        """Return full Study detail (heatmaps, changed-only diff table, gallery, stepper, H5Web links)."""
        runs = self._load_run_cards()
        study_state = self._load_study_state()
        grouped: dict[str, tuple[str, list[RunCard]]] = {}
        for r in runs:
            sid, default_title = self._study_key_for_run(r)
            if sid not in grouped:
                grouped[sid] = (default_title, [])
            grouped[sid][1].append(r)
        if study_id not in grouped:
            return None
        title, group_runs = grouped[study_id]
        return self._build_study_record(
            study_id, title, group_runs, study_state.get(study_id, {}), include_runs=True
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

