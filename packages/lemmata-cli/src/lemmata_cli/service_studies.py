"""Study grouping, regime heatmaps, and parameter comparisons for `WorkbenchService`."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from lemmata_core import (
    HealthStatus,
    RunCard,
    RunProgress,
    RunStatus,
    StudyGroup,
    StudyViewSpec,
    ToleranceCheck,
    VerificationReceipt,
    load_workspace_receipts,
)
from lemmata_kg import parse_claim_file
from lemmata_kg.activity import run_progress_timed_out
from lemmata_runs import (
    LemmataRunStore,
    compare_runcards_intersection,
    extract_hdf5_dataset_labels,
    extract_hdf5_dataset_units,
    inspect_data_file,
)

from lemmata_cli.service_base import _ServiceBase
from lemmata_cli.service_formatting import (
    CARD_PREVIEW_WIDTH,
    IMAGE_EXTENSIONS,
    RASTER_PREVIEW_EXTENSIONS,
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


_STUDY_TITLE_MAX_CHARS = 72

_GENERIC_RUN_NAME_RE = re.compile(
    r"^(?:run|sweep|pt|point|step|idx|trial|sample|sim|job|test)(?:[\s_-]+(?:#?\d+|[a-z]))*$",
    re.IGNORECASE,
)
_SLUG_STAGE_PREFIX_RE = re.compile(r"^stage[_\s-]*(\d+)[\s_-]+(.+)$", re.IGNORECASE)
_FIG_PREFIX_RE = re.compile(r"^fig(?:ure)?[_\s-]*(\d+[a-z]?)[_\s-]+(.+)$", re.IGNORECASE)
_SLUG_TOKEN_RE = re.compile(r"^[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)+$")


def _humanize_figure_title(path_str: str) -> str:
    stem = Path(path_str).stem.strip()
    if not stem:
        return Path(path_str).name
    prefix = ""
    rest = stem
    m_fig = _FIG_PREFIX_RE.match(stem)
    if m_fig:
        prefix = f"Fig. {m_fig.group(1)}: "
        rest = m_fig.group(2)
    words: list[str] = []
    minor_words = {"vs", "of", "and", "in", "for", "to", "by", "on", "at", "with", "from"}
    for idx, tok in enumerate(t for t in re.split(r"[_-]+", rest) if t):
        low = tok.lower()
        if tok.isupper() and 2 <= len(tok) <= 5:
            words.append(tok)
        elif low in {"ghz", "mhz", "khz", "hz", "cqed", "qed", "rwa", "mist", "zz", "ac", "dc", "ed"}:
            words.append(
                {"ghz": "GHz", "mhz": "MHz", "khz": "kHz", "hz": "Hz", "cqed": "cQED"}.get(
                    low, tok.upper()
                )
            )
        elif idx > 0 and low in minor_words:
            words.append(low)
        else:
            words.append(tok.capitalize())
    return f"{prefix}{' '.join(words)}".strip() or Path(path_str).name


def _read_image_dimensions(path: Path) -> tuple[int | None, int | None]:
    if not path.is_file() or path.suffix.lower() == ".svg":
        return None, None
    try:
        from PIL import Image

        with Image.open(path) as img:
            w, h = img.size
            return int(w), int(h)
    except Exception:
        return None, None


def _is_descriptive_run_name(name: str) -> bool:
    cleaned = name.strip()
    if not cleaned or _GENERIC_RUN_NAME_RE.match(cleaned):
        return False
    if len(cleaned.split()) >= 2:
        return True
    if _SLUG_TOKEN_RE.match(cleaned):
        alpha_tokens = [t for t in re.split(r"[_-]+", cleaned) if any(c.isalpha() for c in t)]
        return len(alpha_tokens) >= 2
    return False


def _humanize_study_slug(raw: str) -> str:
    cleaned = raw.strip()
    if not cleaned or " " in cleaned or "$" in cleaned:
        return cleaned
    if not _SLUG_TOKEN_RE.match(cleaned):
        return cleaned
    prefix = ""
    rest = cleaned
    m_stage = _SLUG_STAGE_PREFIX_RE.match(cleaned)
    if m_stage:
        prefix = f"Stage {m_stage.group(1)}: "
        rest = m_stage.group(2)
    words = []
    for tok in re.split(r"[_-]+", rest):
        if not tok:
            continue
        if tok.isupper() and 2 <= len(tok) <= 5:
            words.append(tok)
        elif tok.lower() in {"ghz", "mhz", "khz", "hz", "cqed", "qed", "rwa", "mist", "zz", "ac", "dc"}:
            words.append(
                {"ghz": "GHz", "mhz": "MHz", "khz": "kHz", "hz": "Hz", "cqed": "cQED"}.get(
                    tok.lower(), tok.upper()
                )
            )
        else:
            words.append(tok.capitalize())
    return f"{prefix}{' '.join(words)}".strip() or cleaned


def _normalized_run_identity(name: str) -> str:
    stem = re.sub(r"[_-]?(?:pt|point|run|step|idx|v|rev|iter)?[_-]?\d+$", "", name.strip(), flags=re.IGNORECASE)
    return re.sub(r"[\s_-]+", "-", (stem or name).strip().lower()).strip("-")


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    except ValueError:
        return None


def _receipt_sort_key(receipt: VerificationReceipt) -> tuple[datetime, str, str]:
    stamp = _parse_iso_utc(receipt.created_at) or datetime.min.replace(tzinfo=UTC)
    return (stamp, receipt.created_at, receipt.receipt_id)


def _latest_linked_receipt(
    workspace: Path, receipts: list[VerificationReceipt],
    *, tracked: RunCard | None = None,
) -> VerificationReceipt | None:
    if tracked is not None:
        receipts = [r for r in receipts if r.matches_attempt(tracked)]
    if not receipts:
        return None
    newest_first = sorted(receipts, key=_receipt_sort_key, reverse=True)
    for receipt in newest_first:
        if not receipt.passed or receipt.is_current(workspace):
            return receipt
    return newest_first[0]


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


def _resolve_run_verification(
    run: RunCard, receipt: VerificationReceipt | None, *, receipt_current: bool,
) -> RunCard:
    if run.status != RunStatus.SUCCESS or receipt is None:
        return run
    if not receipt_current:
        return run.model_copy(update={"overall_health": HealthStatus.UNVERIFIED})
    if not receipt.passed:
        health = HealthStatus.FAIL
    elif _receipt_is_verified_check(receipt) and run.overall_health != HealthStatus.WARN:
        health = HealthStatus.PASS
    else:
        health = run.overall_health
    return run.model_copy(update={"overall_health": health})


def _inline_health_checks_passing(run: RunCard) -> bool:
    """Return True iff the run carries inline health_checks that all passed."""
    if not run.health_checks:
        return False
    if run.overall_health in {HealthStatus.FAIL, HealthStatus.WARN}:
        return False
    return all(hc.status == HealthStatus.PASS for hc in run.health_checks)


def _inline_has_passing_convergence(run: RunCard) -> bool:
    """Return True iff inline passing health_checks include at least one convergence check."""
    if not _inline_health_checks_passing(run):
        return False
    return any(
        hc.name.startswith("convergence") and hc.status == HealthStatus.PASS
        for hc in run.health_checks
    )


def _extract_axis_value(run: RunCard, axis: str) -> Any:
    if axis.startswith("num."):
        return run.parameters.numerical.get(axis[4:])
    if axis in run.parameters.physical:
        return run.parameters.physical.get(axis)
    return run.parameters.numerical.get(axis)


def _is_empty_wrapper_run(run: RunCard) -> bool:
    """Return True if a completed run is an empty/unverified shell-wrapper stub (e.g. from track_run.py)."""
    if run.status != RunStatus.SUCCESS:
        return False
    if run.overall_health != HealthStatus.UNVERIFIED:
        return False
    if run.observables or run.health_checks:
        return False
    if "track_run_wrapper" in run.tags:
        return True
    return not run.figures and not run.parameters.physical and not run.parameters.numerical


def _is_verified_or_rich_run(run: RunCard) -> bool:
    """Return True if a run carries verified health or substantive physical parameters and observables."""
    if run.status != RunStatus.SUCCESS:
        return False
    if _is_empty_wrapper_run(run):
        return False
    return run.overall_health in {HealthStatus.PASS, HealthStatus.WARN} or (
        bool(run.parameters.physical) and bool(run.observables)
    )


def _is_collapsible_retry_run(run: RunCard) -> bool:
    """Return True if a run is an empty wrapper stub or an unverified failed retry with no results."""
    if run.status in {RunStatus.PLANNED, RunStatus.RUNNING}:
        return False
    if _is_empty_wrapper_run(run):
        return True
    if run.status in {RunStatus.FAILED, RunStatus.CRASHED} or run.overall_health == HealthStatus.FAIL:
        return not run.observables and not run.health_checks
    return False


def _study_health_rank(study: dict[str, Any]) -> int:
    """Rank studies so verified/passing physics studies outrank broken or unverified wrapper studies."""
    health = str(study.get("overall_health") or "unverified")
    is_verified = (
        health == HealthStatus.PASS.value
        or int(study.get("converged_count") or 0) > 0
        or int(study.get("receipt_verified_count") or 0) > 0
        or int(study.get("passed_count") or 0) > 0
    )
    if is_verified and health == HealthStatus.PASS.value:
        return 0
    if is_verified:
        return 1
    if health == HealthStatus.UNVERIFIED.value and int(study.get("successful_count") or 0) > 0:
        return 2
    if health == HealthStatus.WARN.value:
        return 3
    return 4


_PROGRESS_STATUS = {
    "running": RunStatus.RUNNING,
    "completed": RunStatus.SUCCESS,
    "failed": RunStatus.FAILED,
    "crashed": RunStatus.CRASHED,
    "cancelled": RunStatus.CANCELLED,
    "stale": RunStatus.CRASHED,
}


def _resolve_run_progress(
    run: RunCard, live_progress: RunProgress | None, now: datetime,
) -> RunCard:
    """Project sidecar state onto the card without changing stored run history."""
    status = run.status
    progress = live_progress or run.progress
    runtime = run.runtime_seconds
    if progress is not None and status in {RunStatus.PLANNED, RunStatus.RUNNING}:
        if progress.state == "running" and run_progress_timed_out(
            progress.pid, progress.updated_at, now=now, host=run.host
        ):
            progress = progress.model_copy(update={"state": "stale"})
        status = _PROGRESS_STATUS.get(progress.state, status)
    if status == RunStatus.RUNNING:
        progress = progress or RunProgress(state="running", started_at=run.started_at)
        started = _parse_iso_utc(progress.started_at or run.started_at)
        if started is not None:
            elapsed = round(max(0.0, (now - started).total_seconds()), 1)
            progress = progress.model_copy(update={"elapsed_seconds": elapsed})
    elif (
        runtime is None
        and progress is not None
        and progress.state in _PROGRESS_STATUS
        and progress.state != "running"
    ):
        runtime = progress.elapsed_seconds
    return run.model_copy(update={"status": status, "progress": progress, "runtime_seconds": runtime})


def _study_live_counts(runs: list[RunCard]) -> tuple[int, int, RunProgress | None]:
    running = [run for run in runs if run.status == RunStatus.RUNNING]
    return (
        sum(run.status == RunStatus.PLANNED for run in runs),
        len(running),
        running[-1].progress if running else None,
    )


def _read_run_progress(path: Path) -> tuple[str, RunProgress] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    run_id = str(raw.get("run_id") or path.stem).strip()
    if not run_id:
        return None

    def integer(value: Any) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    def number(value: Any) -> float | None:
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    return run_id, RunProgress(
        state=str(raw.get("state") or "running").strip().lower(),
        completed=integer(raw.get("completed")),
        total=integer(raw.get("total")),
        pct=number(raw.get("pct")),
        stage=str(raw.get("stage") or "").strip(),
        elapsed_seconds=number(raw.get("elapsed_seconds")),
        pid=integer(raw.get("pid")),
        exit_code=integer(raw.get("exit_code")),
        started_at=str(raw.get("started_at") or "") or None,
        updated_at=str(raw.get("updated_at") or "") or None,
    )


class _StudiesMixin(_ServiceBase):
    if TYPE_CHECKING:
        def _discover_custom_views(
            self,
            study_id: str,
            study_title: str,
            study_tags: list[str],
            run_view_paths: list[str],
            *,
            preloaded_workspace_views: tuple[
                list[tuple[Path, StudyViewSpec]], list[dict[str, str]]
            ]
            | None = None,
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
                base_title = _humanize_study_slug(run.name.strip())
            else:
                base_title = run.scientific_intent.strip() or _humanize_study_slug(
                    re.sub(r"[_-]?(?:pt|point|run|step|idx|sweep)?[_-]?\d+$", "", run.name).strip("_- ")
                )
            return sid, truncate_word_boundary(
                base_title or _humanize_study_slug(run.name), max_chars=_STUDY_TITLE_MAX_CHARS
            )
        if _is_descriptive_run_name(run.name):
            label = _humanize_study_slug(run.name.strip())
        else:
            stem = re.sub(r"[_-]?(?:pt|point|run|step|idx|n)?[_-]?\d+$", "", run.name).strip("_- ")
            label = _humanize_study_slug(stem or run.name)
        sid = f"study-{hashlib.sha256(label.lower().encode()).hexdigest()[:10]}"
        return sid, truncate_word_boundary(label, max_chars=_STUDY_TITLE_MAX_CHARS)

    def _primary_script_for_run(self, run: RunCard) -> str | None:
        norm_sources = [
            self._normalize_rel_path(sf) or sf.strip()
            for sf in run.source_files
            if sf and sf.strip()
        ]
        if not norm_sources:
            return None
        if len(norm_sources) == 1:
            return norm_sources[0]
        run_stem = run.name.strip().lower()
        if run_stem:
            for sf in norm_sources:
                if Path(sf).stem.lower() == run_stem:
                    return sf
        return norm_sources[-1]

    def _group_runs_by_study(
        self, runs: list[RunCard]
    ) -> dict[str, tuple[str, list[RunCard]]]:
        grouped: dict[str, tuple[str, list[RunCard]]] = {}
        by_name_and_source: dict[tuple[str, str], str] = {}
        for r in sorted(runs, key=lambda run: (run.started_at or "", run.run_id)):
            has_explicit_study_tag = any(
                t.startswith("study:") and t.split(":", 1)[1].strip() for t in r.tags
            )
            sid, default_title = self._study_key_for_run(r)
            norm_sources = [
                self._normalize_rel_path(sf) or sf.strip()
                for sf in r.source_files
                if sf and sf.strip()
            ]
            norm_name = _normalized_run_identity(r.name)
            if not has_explicit_study_tag and norm_name and norm_sources and sid not in grouped:
                matched_sid: str | None = None
                for sf in norm_sources:
                    existing_sid = by_name_and_source.get((norm_name, sf))
                    if existing_sid is not None and existing_sid in grouped:
                        matched_sid = existing_sid
                        break
                if matched_sid is not None:
                    sid = matched_sid
            if sid not in grouped:
                grouped[sid] = (default_title, [])
            grouped[sid][1].append(r)
            if not has_explicit_study_tag and norm_name and norm_sources:
                for sf in norm_sources:
                    by_name_and_source.setdefault((norm_name, sf), sid)

        # Collapse unverified wrapper / failed-only retry studies whose `--study` title changed
        # across retries into the verified study sharing the exact same primary script.
        target_by_primary: dict[str, list[tuple[str, str]]] = defaultdict(list)
        target_by_any_source: dict[str, list[tuple[str, str]]] = defaultdict(list)
        target_sids: set[str] = set()
        for sid, (_, grp_runs) in grouped.items():
            verified_runs = [r for r in grp_runs if _is_verified_or_rich_run(r)]
            if not verified_runs:
                continue
            target_sids.add(sid)
            latest_verified_ts = max((r.started_at or "" for r in verified_runs), default="")
            seen_primary: set[str] = set()
            seen_any: set[str] = set()
            for r in verified_runs:
                prim = self._primary_script_for_run(r)
                if prim and prim not in seen_primary:
                    seen_primary.add(prim)
                    target_by_primary[prim].append((sid, latest_verified_ts))
                for sf in r.source_files:
                    norm_sf = self._normalize_rel_path(sf) or sf.strip()
                    if norm_sf and norm_sf not in seen_any:
                        seen_any.add(norm_sf)
                        target_by_any_source[norm_sf].append((sid, latest_verified_ts))

        if target_sids:
            merges: list[tuple[str, str]] = []
            for sid, (_, grp_runs) in list(grouped.items()):
                if sid in target_sids or not grp_runs:
                    continue
                if not all(_is_collapsible_retry_run(r) for r in grp_runs):
                    continue
                prim_scripts = {
                    p for p in (self._primary_script_for_run(r) for r in grp_runs) if p
                }
                if len(prim_scripts) != 1:
                    continue
                src_script = next(iter(prim_scripts))
                candidates = list(target_by_primary.get(src_script, ()))
                if not candidates:
                    any_cands = target_by_any_source.get(src_script, ())
                    if len(any_cands) == 1:
                        candidates = list(any_cands)
                if not candidates:
                    continue

                failed_ts = [
                    r.started_at or ""
                    for r in grp_runs
                    if r.status in {RunStatus.FAILED, RunStatus.CRASHED}
                    or r.overall_health == HealthStatus.FAIL
                ]
                if failed_ts:
                    latest_fail_ts = max(failed_ts)
                    if latest_fail_ts:
                        candidates = [
                            (tsid, vts)
                            for tsid, vts in candidates
                            if not vts or vts >= latest_fail_ts
                        ]
                if not candidates:
                    continue
                candidates.sort(key=lambda pair: (pair[1], pair[0]))
                merges.append((sid, candidates[-1][0]))

            for src_sid, dst_sid in merges:
                if src_sid in grouped and dst_sid in grouped and src_sid != dst_sid:
                    grouped[dst_sid][1].extend(grouped[src_sid][1])
                    grouped[dst_sid][1].sort(key=lambda run: (run.started_at or "", run.run_id))
                    del grouped[src_sid]

        return grouped

    def _load_latest_receipts_by_run(
        self, runs: list[RunCard] | None = None
    ) -> dict[str, VerificationReceipt]:
        all_receipts = load_workspace_receipts(self.workspace)
        linked: dict[str, list[VerificationReceipt]] = defaultdict(list)
        unlinked_by_source: dict[str, list[tuple[tuple[datetime, str, str], VerificationReceipt]]] = defaultdict(list)

        for receipt in all_receipts:
            if receipt.run_id:
                linked[receipt.run_id].append(receipt)
            elif receipt.source_sha256:
                key = _receipt_sort_key(receipt)
                for src_rel in receipt.source_sha256:
                    norm_src = self._normalize_rel_path(src_rel) or src_rel.strip()
                    if norm_src:
                        unlinked_by_source[norm_src].append((key, receipt))

        tracked = {r.run_id: r for r in runs or [] if "track_run_wrapper" in r.tags}
        out: dict[str, VerificationReceipt] = {}
        for run_id, receipts in linked.items():
            latest = _latest_linked_receipt(self.workspace, receipts, tracked=tracked.get(run_id))
            if latest is not None:
                out[run_id] = latest

        # Fallback: when `verify_physics` was called just before `log_study_run` (so receipt.run_id
        # is None), match by exact source file path + closest timestamp within a tight window.
        if runs and unlinked_by_source:
            for r in runs:
                if r.run_id in tracked or r.run_id in out or not r.source_files:
                    continue
                run_ts = _parse_iso_utc(r.started_at)
                candidates: dict[str, tuple[float, tuple[datetime, str, str], VerificationReceipt]] = {}
                for sf in r.source_files:
                    norm_sf = self._normalize_rel_path(sf) or sf.strip()
                    for key, rcpt in unlinked_by_source.get(norm_sf, ()):
                        if run_ts is not None:
                            delta = abs((key[0] - run_ts).total_seconds())
                            if delta > 600.0:
                                continue
                        else:
                            delta = 0.0
                        candidates[rcpt.receipt_id] = (delta, key, rcpt)
                if candidates:
                    out[r.run_id] = min(
                        candidates.values(),
                        key=lambda item: (
                            not item[2].is_current(self.workspace), item[0], -item[1][0].timestamp(),
                        ),
                    )[2]
        return out

    def _load_study_runs(self) -> list[RunCard]:
        runs = self._load_run_cards()
        progress_map = dict(
            record
            for path in sorted((self.workspace / ".lemmata" / "progress").glob("*.json"))
            if (record := _read_run_progress(path)) is not None
        )
        now = datetime.now(UTC)
        return [_resolve_run_progress(run, progress_map.get(run.run_id), now) for run in runs]

    def _load_claim_ids_by_run(self) -> dict[str, list[str]]:
        claims_dir = self.workspace / "lemmata" / "claims"
        if not claims_dir.is_dir():
            return {}
        mapping: dict[str, list[str]] = defaultdict(list)
        for path in sorted(claims_dir.glob("*.md")):
            if not path.is_file():
                continue
            try:
                node, _ = parse_claim_file(path, default_id=path.stem)
            except Exception:
                continue
            for art in node.artifacts:
                if art.run_id and node.id not in mapping[art.run_id]:
                    mapping[art.run_id].append(node.id)
        return dict(mapping)

    def _load_figure_registry(self) -> dict[str, dict[str, Any]]:
        """Read `lemmata/figures.jsonl` into a normalized metadata & provenance map keyed by figure path."""
        fig_log = self.workspace / "lemmata" / "figures.jsonl"
        if not fig_log.is_file():
            return {}
        registry: dict[str, dict[str, Any]] = {}
        try:
            lines = fig_log.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return {}
        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict):
                continue
            raw_path = str(row.get("fig_path") or row.get("path") or "").strip()
            if not raw_path:
                continue
            rel_fig = self._normalize_rel_path(raw_path) or raw_path
            if not rel_fig:
                continue

            source_files: set[str] = set()
            for field_name in ("used_datasets", "source_h5", "data_files"):
                raw_val = row.get(field_name)
                refs: list[Any] = (
                    [raw_val]
                    if isinstance(raw_val, str)
                    else (list(raw_val) if isinstance(raw_val, list) else [])
                )
                for ref in refs:
                    if not isinstance(ref, str) or not ref.strip():
                        continue
                    file_part = ref.partition("#")[0].strip()
                    if not file_part:
                        continue
                    norm_df = self._normalize_rel_path(file_part) or file_part
                    if norm_df:
                        source_files.add(norm_df)

            run_ids: list[str] = []
            raw_rids = row.get("run_ids")
            if isinstance(raw_rids, list):
                for rid in raw_rids:
                    if isinstance(rid, str) and rid.strip():
                        run_ids.append(rid.strip())
            elif isinstance(row.get("run_id"), str) and str(row["run_id"]).strip():
                run_ids.append(str(row["run_id"]).strip())

            title = str(row.get("title") or "").strip()
            caption = str(row.get("caption") or "").strip()
            prev = registry.get(rel_fig)
            if prev is not None:
                title = title or str(prev.get("title") or "")
                caption = caption or str(prev.get("caption") or "")
                if not source_files:
                    source_files = set(prev.get("source_files") or ())
                if not run_ids:
                    run_ids = list(prev.get("run_ids") or ())
            registry[rel_fig] = {
                "path": rel_fig,
                "title": title,
                "caption": caption,
                "source_files": sorted(source_files),
                "run_ids": list(dict.fromkeys(run_ids)),
            }
        return registry

    def _load_claim_figure_provenance(
        self,
    ) -> tuple[dict[str, tuple[set[str], set[str], set[str]]], dict[str, str]]:
        """Extract figure -> (run_ids, data_files, script_files) and fallback captions from claims."""
        claims_dir = self.workspace / "lemmata" / "claims"
        if not claims_dir.is_dir():
            return {}, {}
        prov: dict[str, tuple[set[str], set[str], set[str]]] = {}
        captions: dict[str, str] = {}
        for path in sorted(claims_dir.glob("*.md")):
            if not path.is_file():
                continue
            try:
                node, _ = parse_claim_file(path, default_id=path.stem)
            except Exception:
                continue
            fig_paths: list[str] = []
            run_ids: set[str] = set()
            data_paths: set[str] = set()
            script_paths: set[str] = set()
            for art in node.artifacts:
                if art.run_id and art.run_id.strip():
                    run_ids.add(art.run_id.strip())
                if art.hdf5_path and "#" in art.hdf5_path:
                    fpart = art.hdf5_path.partition("#")[0].strip()
                    if fpart:
                        norm_dp = self._normalize_rel_path(fpart) or fpart
                        data_paths.add(norm_dp)
                if art.file and art.file.strip():
                    norm_f = self._normalize_rel_path(art.file.strip()) or art.file.strip()
                    suffix = Path(norm_f).suffix.lower()
                    if suffix in IMAGE_EXTENSIONS or art.role == "figure":
                        fig_paths.append(norm_f)
                        art_label = str(art.label or "").strip()
                        if art_label and norm_f not in captions:
                            captions[norm_f] = art_label
                    elif suffix in _DATA_FORMAT_BY_SUFFIX or art.role == "data":
                        data_paths.add(norm_f)
                    elif suffix in {".py", ".jl", ".m", ".cpp", ".rs"} or art.role == "script":
                        script_paths.add(norm_f)
            if not fig_paths:
                continue
            for fp in fig_paths:
                r_set, d_set, s_set = prov.setdefault(fp, (set(), set(), set()))
                r_set.update(run_ids)
                d_set.update(data_paths)
                s_set.update(script_paths)
        return prov, captions

    @staticmethod
    def _parse_run_interval(
        started_at: str | None, runtime_seconds: float | None
    ) -> tuple[float, float] | None:
        raw = (started_at or "").strip()
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        start_s = dt.timestamp()
        duration = (
            max(0.0, float(runtime_seconds))
            if isinstance(runtime_seconds, (int, float)) and math.isfinite(runtime_seconds)
            else 0.0
        )
        return start_s, start_s + duration

    @staticmethod
    def _partition_owned_data_files(
        owned_by_study: dict[str, set[str]], study_id: str
    ) -> tuple[set[str], set[str]]:
        own_dfs = owned_by_study.get(study_id, set())
        foreign_dfs: set[str] = set()
        for other_sid, other_dfs in owned_by_study.items():
            if other_sid != study_id:
                foreign_dfs.update(other_dfs)
        return own_dfs, foreign_dfs

    def _compute_study_figure_provenance(
        self,
        grouped: dict[str, tuple[str, list[RunCard]]],
    ) -> tuple[
        dict[str, dict[str, Any]],
        dict[str, list[dict[str, Any]]],
        dict[str, set[str]],
        dict[str, list[str]],
        set[str],
    ]:
        """Compute owned data files, provenance cross-linked figures per study, and linked figure paths."""
        run_to_study: dict[str, str] = {}
        study_data_files: dict[str, set[str]] = {}
        study_own_figures: dict[str, list[str]] = {}
        data_file_refs: dict[
            str, list[tuple[str, tuple[float, float] | None, int, str]]
        ] = defaultdict(list)
        primary_script_studies: dict[str, set[str]] = defaultdict(set)

        for sid, (_, grp_runs) in grouped.items():
            s_data: set[str] = set()
            s_figs: list[str] = []
            for r in sorted(grp_runs, key=lambda run: (run.started_at or "", run.run_id)):
                run_to_study[r.run_id] = sid
                prim = self._primary_script_for_run(r)
                if prim:
                    primary_script_studies[prim].add(sid)
                for fig in r.figures:
                    rel_fig = self._normalize_rel_path(fig) or fig
                    if rel_fig and rel_fig not in s_figs:
                        s_figs.append(rel_fig)
                ts = r.started_at or "9999"
                interval = self._parse_run_interval(r.started_at, r.runtime_seconds)
                run_file_set: set[str] = set()
                for raw_ref in (*r.data_files, *r.hdf5_datasets):
                    fpart = raw_ref.partition("#")[0].strip()
                    if not fpart:
                        continue
                    norm_df = self._normalize_rel_path(fpart) or fpart
                    if norm_df:
                        run_file_set.add(norm_df)
                run_file_cnt = max(1, len(run_file_set))
                for norm_df in run_file_set:
                    s_data.add(norm_df)
                    data_file_refs[norm_df].append((ts, interval, run_file_cnt, sid))
            study_data_files[sid] = s_data
            study_own_figures[sid] = s_figs

        data_file_owner: dict[str, str] = {}
        for dp, refs in data_file_refs.items():
            earliest_ref = min(refs, key=lambda item: (item[0], item[3]))
            earliest_ts, earliest_iv = earliest_ref[0], earliest_ref[1]
            concurrent_cluster = [
                item
                for item in refs
                if item[0] == earliest_ts
                or (
                    earliest_iv is not None
                    and item[1] is not None
                    and item[1][0] <= earliest_iv[1]
                )
            ]
            concurrent_cluster.sort(
                key=lambda item: (
                    item[2],
                    item[0],
                    len(study_data_files.get(item[3], ())),
                    item[3],
                )
            )
            data_file_owner[dp] = concurrent_cluster[0][3]

        owned_data_files_by_study: dict[str, set[str]] = {
            sid: {dp for dp in s_data if data_file_owner.get(dp) == sid}
            for sid, s_data in study_data_files.items()
        }
        sim_study_ids: set[str] = {
            sid for sid, owned in owned_data_files_by_study.items() if owned
        }
        # Any multi-point parameter sweep (multiple runs with distinct physical or numerical
        # parameters) is also a first-class simulation study, never a plotting-only wrapper.
        for sid, (_, grp_runs) in grouped.items():
            if sid in sim_study_ids:
                continue
            distinct_param_sets = {
                json.dumps(
                    {
                        "p": r.parameters.physical,
                        "n": r.parameters.numerical,
                    },
                    sort_keys=True,
                    default=str,
                )
                for r in grp_runs
                if r.parameters.physical or r.parameters.numerical
            }
            if len(distinct_param_sets) > 1:
                sim_study_ids.add(sid)
        script_owner: dict[str, str] = {}
        for sp, sids in primary_script_studies.items():
            sim_matches = sorted(s for s in sids if s in sim_study_ids)
            if len(sim_matches) == 1:
                script_owner[sp] = sim_matches[0]

        figure_registry = self._load_figure_registry()
        claim_prov, claim_captions = self._load_claim_figure_provenance()
        for fp, cap in claim_captions.items():
            entry = figure_registry.get(fp)
            if entry is None:
                figure_registry[fp] = {
                    "path": fp,
                    "title": "",
                    "caption": cap,
                    "source_files": [],
                    "run_ids": [],
                }
            elif not str(entry.get("caption") or "").strip():
                entry["caption"] = cap

        # Map each figure path to its originating study (preferring a plotting-only study when present).
        fig_source_study: dict[str, str | None] = {}
        for sid, own_figs in study_own_figures.items():
            is_plotter = sid not in sim_study_ids
            for fp in own_figs:
                if fp not in fig_source_study or is_plotter:
                    fig_source_study[fp] = sid

        candidate_figs: list[str] = list(
            dict.fromkeys(
                [
                    *figure_registry.keys(),
                    *(
                        fp
                        for sid, own_figs in study_own_figures.items()
                        if sid not in sim_study_ids
                        for fp in own_figs
                    ),
                ]
            )
        )

        cross_linked_by_study: dict[str, list[dict[str, Any]]] = defaultdict(list)
        seen_by_study: dict[str, set[str]] = defaultdict(set)
        cross_linked_fig_paths: set[str] = set()

        for fp in sorted(candidate_figs):
            reg = figure_registry.get(fp) or {}
            src_sid = fig_source_study.get(fp)
            if src_sid is None:
                for rid in reg.get("run_ids") or ():
                    cand_sid = run_to_study.get(rid)
                    if cand_sid is not None:
                        src_sid = cand_sid
                        break

            h5_sources: set[str] = set(reg.get("source_files") or ())
            if not h5_sources and src_sid is not None and src_sid not in sim_study_ids:
                h5_sources = set(study_data_files.get(src_sid, ()))

            h5_targets: set[str] = {
                owner
                for dp in h5_sources
                if (owner := data_file_owner.get(dp)) is not None
                and owner in sim_study_ids
                and owner != src_sid
            }
            run_targets: set[str] = {
                target_sid
                for rid in (reg.get("run_ids") or ())
                if (target_sid := run_to_study.get(rid)) is not None
                and target_sid in sim_study_ids
                and target_sid != src_sid
            }

            claim_targets: set[str] = set()
            c_runs, c_data, c_scripts = claim_prov.get(fp, (set(), set(), set()))
            for rid in c_runs:
                t = run_to_study.get(rid)
                if t is not None and t in sim_study_ids and t != src_sid:
                    claim_targets.add(t)
            for dp in c_data:
                t = data_file_owner.get(dp)
                if t is not None and t in sim_study_ids and t != src_sid:
                    claim_targets.add(t)
            for sp in c_scripts:
                t = script_owner.get(sp)
                if t is not None and t in sim_study_ids and t != src_sid:
                    claim_targets.add(t)

            if h5_targets:
                narrowed = h5_targets & claim_targets
                if len(h5_targets) > 1 and narrowed:
                    target_sids = narrowed
                else:
                    target_sids = h5_targets | run_targets
            else:
                target_sids = run_targets | claim_targets

            for target_sid in sorted(target_sids):
                if fp in seen_by_study[target_sid]:
                    continue
                seen_by_study[target_sid].add(fp)
                cross_linked_fig_paths.add(fp)
                cross_linked_by_study[target_sid].append(
                    {
                        "path": fp,
                        "title": str(reg.get("title") or "").strip(),
                        "caption": str(reg.get("caption") or "").strip(),
                        "source_study_id": src_sid,
                        "cross_linked": True,
                    }
                )

        return (
            figure_registry,
            dict(cross_linked_by_study),
            owned_data_files_by_study,
            study_own_figures,
            cross_linked_fig_paths,
        )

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
        cross_linked_figures: list[dict[str, Any]] | None = None,
        figure_registry: dict[str, dict[str, Any]] | None = None,
        owned_data_files: set[str] | None = None,
        foreign_owned_data_files: set[str] | None = None,
    ) -> dict[str, Any]:
        runs_sorted = sorted(runs, key=lambda r: (r.started_at or "", r.run_id))
        run_count = len(runs_sorted)
        receipts_map = (
            self._load_latest_receipts_by_run(runs_sorted)
            if receipts_by_run is None
            else receipts_by_run
        )
        current_receipt_run_ids = {
            run.run_id
            for run in runs_sorted
            if (receipt := receipts_map.get(run.run_id)) is not None and receipt.is_current(self.workspace)
        }
        runs_sorted = [
            _resolve_run_verification(
                run, receipts_map.get(run.run_id), receipt_current=run.run_id in current_receipt_run_ids,
            )
            for run in runs_sorted
        ]
        claims_map = (
            self._load_claim_ids_by_run() if claim_ids_by_run is None else claim_ids_by_run
        )
        planned_count, running_count, live_progress = _study_live_counts(runs_sorted)

        superseded_wrapper_ids = (
            {r.run_id for r in runs_sorted if _is_empty_wrapper_run(r)}
            if any(_is_verified_or_rich_run(r) for r in runs_sorted)
            else set()
        )

        converged = 0
        unchecked = 0
        receipt_verified = 0
        inline_checked = 0
        has_any_convergence_assessment = False
        converged_run_ids: set[str] = set()
        passing_run_ids: set[str] = set()
        verification_source_by_run: dict[str, str] = {}
        for r in runs_sorted:
            if r.run_id in superseded_wrapper_ids or r.status != RunStatus.SUCCESS:
                continue
            receipt = receipts_map.get(r.run_id)
            if (
                r.coverage is not None
                or (receipt is not None and any(inv.name.startswith("convergence") for inv in receipt.results))
                or any(hc.name.startswith("convergence") for hc in r.health_checks)
            ):
                has_any_convergence_assessment = True
            has_receipt_pass = r.run_id in current_receipt_run_ids and _receipt_is_verified_check(receipt)
            has_inline_pass = receipt is None and _inline_health_checks_passing(r)
            verification_source_by_run[r.run_id] = (
                "receipt" if has_receipt_pass else ("inline_checks" if has_inline_pass else "none")
            )
            if r.coverage is not None:
                if has_receipt_pass:
                    receipt_verified += 1
                elif has_inline_pass:
                    inline_checked += 1
                if (
                    r.overall_health not in {HealthStatus.FAIL, HealthStatus.WARN}
                    and r.coverage.total_points > 0
                    and r.coverage.converged_points == r.coverage.total_points
                    and r.coverage.failed_points == 0
                    and r.coverage.oom_points == 0
                ):
                    converged += 1
                    converged_run_ids.add(r.run_id)
                    passing_run_ids.add(r.run_id)
                elif r.overall_health == HealthStatus.PASS:
                    passing_run_ids.add(r.run_id)
            elif has_receipt_pass:
                receipt_verified += 1
                if (
                    r.overall_health not in {HealthStatus.FAIL, HealthStatus.WARN}
                    and _receipt_has_passing_convergence(receipt)
                ):
                    converged += 1
                    converged_run_ids.add(r.run_id)
                    passing_run_ids.add(r.run_id)
                elif r.overall_health == HealthStatus.PASS:
                    passing_run_ids.add(r.run_id)
            elif has_inline_pass:
                inline_checked += 1
                if _inline_has_passing_convergence(r):
                    converged += 1
                    converged_run_ids.add(r.run_id)
                passing_run_ids.add(r.run_id)
            elif r.health_checks and any(hc.status == HealthStatus.WARN for hc in r.health_checks):
                inline_checked += 1
            else:
                unchecked += 1

        failed_run_ids = {
            r.run_id
            for r in runs_sorted
            if r.status in {RunStatus.FAILED, RunStatus.CRASHED}
            or r.overall_health == HealthStatus.FAIL
        }
        failed = len(failed_run_ids)

        # A failed attempt is superseded when a later passing/converged run in the same
        # study succeeds at the same physical parameters (or when the failed run had no
        # recorded physical parameters, e.g. a crashed script rerun).
        superseded_failed_ids: set[str] = set()
        for idx, r in enumerate(runs_sorted):
            if r.run_id not in failed_run_ids:
                continue
            r_phys = r.parameters.physical
            for later in runs_sorted[idx + 1 :]:
                if later.run_id not in passing_run_ids and later.run_id not in converged_run_ids:
                    continue
                if not r_phys or all(
                    k in later.parameters.physical
                    and _axis_value_matches(later.parameters.physical[k], v)
                    for k, v in r_phys.items()
                ):
                    superseded_failed_ids.add(r.run_id)
                    break

        active_failed = failed - len(superseded_failed_ids)
        warned = sum(1 for r in runs_sorted if r.overall_health == HealthStatus.WARN)

        if active_failed > 0:
            health = HealthStatus.FAIL if failed == run_count else HealthStatus.WARN
        elif warned > 0:
            health = HealthStatus.WARN
        elif running_count > 0 or (planned_count == run_count and run_count > 0):
            health = HealthStatus.UNVERIFIED
        elif converged > 0 or (bool(passing_run_ids) and unchecked == 0):
            health = HealthStatus.PASS
        else:
            health = HealthStatus.UNVERIFIED

        all_phys: dict[str, list[Any]] = defaultdict(list)
        all_num: dict[str, list[Any]] = defaultdict(list)
        all_obs: dict[str, list[Any]] = defaultdict(list)
        explicit_obs_labels: dict[str, str] = {}
        explicit_param_labels: dict[str, str] = {}
        source_files: list[str] = []
        phys_param_run_count = 0
        num_param_run_count = 0

        for r in runs_sorted:
            is_failed_run = r.status in {
                RunStatus.FAILED,
                RunStatus.CRASHED,
            }
            is_superseded_wrapper = r.run_id in superseded_wrapper_ids
            if not is_superseded_wrapper and not (is_failed_run and not r.parameters.physical):
                phys_param_run_count += 1
                for k, v in r.parameters.physical.items():
                    all_phys[k].append(v)
            if not is_superseded_wrapper and not (is_failed_run and not r.parameters.numerical):
                num_param_run_count += 1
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
            for sf in r.source_files:
                norm_sf = self._normalize_rel_path(sf) or sf
                if norm_sf and norm_sf not in source_files:
                    source_files.append(norm_sf)

        conv_labels = self._load_convention_labels()
        hdf5_labels: dict[str, str] = {}
        hdf5_units: dict[str, str] = {}
        root_resolved = self.workspace.expanduser().resolve()
        seen_h5_paths: set[str] = set()
        for r in runs_sorted:
            for raw_ref in (*r.data_files, *r.hdf5_datasets):
                fpath = raw_ref.partition("#")[0].strip()
                if not fpath:
                    continue
                norm_p = self._normalize_rel_path(fpath) or fpath
                if norm_p in seen_h5_paths or Path(norm_p).suffix.lower() not in {".h5", ".hdf5"}:
                    continue
                seen_h5_paths.add(norm_p)
                try:
                    cand = (root_resolved / norm_p).resolve()
                except OSError:
                    continue
                if cand.is_relative_to(root_resolved) and cand.is_file():
                    for lk, lv in extract_hdf5_dataset_labels(cand).items():
                        hdf5_labels.setdefault(lk, lv)
                    for uk, uv in extract_hdf5_dataset_units(cand).items():
                        hdf5_units.setdefault(uk, uv)

        constant_params: dict[str, Any] = {}
        varying_params: dict[str, list[Any]] = {}

        def _partition(
            bucket: dict[str, list[Any]], expected_count: int, prefix: str = ""
        ) -> None:
            for key, vals in sorted(bucket.items()):
                uniq: list[Any] = []
                for v in vals:
                    if v not in uniq:
                        uniq.append(v)
                full_key = f"{prefix}{key}"
                if len(uniq) == 1 and expected_count > 0 and len(vals) == expected_count:
                    constant_params[full_key] = uniq[0]
                elif len(uniq) > 1:
                    if all(_is_numeric(x) for x in uniq):
                        uniq = sorted(uniq, key=lambda x: float(x))
                    varying_params[full_key] = uniq

        _partition(all_phys, phys_param_run_count)
        _partition(all_num, num_param_run_count, prefix="num.")

        observable_labels: dict[str, str] = {
            k: format_physics_key(k, explicit_obs_labels, conv_labels, hdf5_labels, hdf5_units)
            for k in sorted(all_obs)
        }
        parameter_labels: dict[str, str] = {}
        for full_k in sorted(set(constant_params) | set(varying_params)):
            lbl = format_physics_key(
                full_k, explicit_param_labels, conv_labels, hdf5_labels, hdf5_units
            )
            parameter_labels[full_k] = lbl
            if full_k.startswith("num."):
                parameter_labels.setdefault(full_k[4:], lbl)

        ranked_obs = sorted(all_obs.items(), key=lambda kv: rank_observable_key(kv[0]))

        has_healthy_non_wrapper = any(
            r.run_id not in superseded_wrapper_ids
            and r.run_id not in failed_run_ids
            and r.status == RunStatus.SUCCESS
            for r in runs_sorted
        )
        figures: list[str] = []
        figure_run_counts: dict[str, int] = defaultdict(int)
        cross_linked_meta: dict[str, dict[str, Any]] = {}
        hdf5_datasets: list[str] = []
        claim_ids: list[str] = []
        merged_claim_ids_by_run: dict[str, list[str]] = {}
        for r in runs_sorted:
            if not (has_healthy_non_wrapper and r.run_id in superseded_failed_ids):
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

        for cl in cross_linked_figures or ():
            rel_fig = self._normalize_rel_path(str(cl.get("path") or "")) or str(
                cl.get("path") or ""
            ).strip()
            if not rel_fig:
                continue
            if rel_fig not in figures:
                figures.append(rel_fig)
                cross_linked_meta[rel_fig] = cl

        rep_fig = figures[0] if figures else None
        thumb_uri = (
            self._cached_thumbnail_data_uri(
                rep_fig, max_width=420 if include_runs else 200
            )
            if (include_thumbnails and rep_fig)
            else None
        )

        fig_reg = figure_registry or {}
        figure_items: list[dict[str, Any]] = []
        for fig in figures[:24]:
            rel_fig = self._normalize_rel_path(fig) or fig
            reg_meta = fig_reg.get(rel_fig) or {}
            cl_info = cross_linked_meta.get(rel_fig)
            full_url = self._api_file_url(rel_fig)
            suffix = Path(rel_fig).suffix.lower()
            preview_url = (
                self._api_file_url(rel_fig, width=CARD_PREVIEW_WIDTH)
                if suffix in RASTER_PREVIEW_EXTENSIONS
                else full_url
            )
            width, height = _read_image_dimensions(self.workspace / rel_fig)
            fig_title = (
                str((cl_info or {}).get("title") or "").strip()
                or str(reg_meta.get("title") or "").strip()
                or _humanize_figure_title(rel_fig)
            )
            fig_caption = (
                str((cl_info or {}).get("caption") or "").strip()
                or str(reg_meta.get("caption") or "").strip()
            )
            item: dict[str, Any] = {
                "path": rel_fig,
                "name": Path(rel_fig).name,
                "title": fig_title,
                "caption": fig_caption,
                "run_count": figure_run_counts.get(rel_fig, 0),
                "preview_url": preview_url,
                "full_url": full_url,
                "width": width,
                "height": height,
                "vscode_uri": _vscode_file_uri(self.workspace, rel_fig),
            }
            if cl_info is not None:
                item["cross_linked"] = True
                if cl_info.get("source_study_id"):
                    item["source_study_id"] = str(cl_info["source_study_id"])
            if include_runs:
                item["data_uri"] = (
                    self._cached_thumbnail_data_uri(fig, max_width=640)
                    if include_thumbnails
                    else None
                )
            figure_items.append(item)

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
        if owned_data_files and foreign_owned_data_files:
            filtered_dfs = [
                df for df in data_files if df["path"] not in foreign_owned_data_files
            ]
            if filtered_dfs:
                data_files = filtered_dfs
                kept_paths = {df["path"] for df in data_files}
                hdf5_files = [h5 for h5 in hdf5_files if h5["path"] in kept_paths]
                h5_by_file = {k: v for k, v in h5_by_file.items() if k in kept_paths}
        for df_entry in data_files:
            if df_entry.get("format") == "hdf5" and df_entry["path"] not in h5_by_file:
                h5_by_file[df_entry["path"]] = list(df_entry["datasets"])
                hdf5_files.append(
                    {
                        "path": df_entry["path"],
                        "name": df_entry["name"],
                        "datasets": list(df_entry["datasets"]),
                        "vscode_uri": df_entry["vscode_uri"],
                    }
                )

        if include_runs:
            root_resolved = self.workspace.expanduser().resolve()
            for df_entry in data_files:
                if df_entry.get("format") not in {"hdf5", "npz"}:
                    continue
                rel_p = str(df_entry.get("path") or "").strip()
                if not rel_p:
                    continue
                try:
                    cand = (root_resolved / rel_p).resolve()
                except OSError:
                    continue
                if not cand.is_relative_to(root_resolved) or not cand.is_file():
                    continue
                try:
                    insp = inspect_data_file(cand, display_path=rel_p)
                except (OSError, ValueError, KeyError):
                    continue
                if insp.error:
                    continue
                df_entry["entries"] = [e.model_dump(mode="json") for e in insp.entries]
                if insp.root_attrs:
                    df_entry["root_attrs"] = dict(insp.root_attrs)
                existing_dsets = [
                    d for d in df_entry.get("datasets", []) if d and d != "/"
                ]
                if not existing_dsets and insp.entries:
                    discovered_paths = [e.path for e in insp.entries]
                    df_entry["datasets"] = discovered_paths
                    if df_entry.get("format") == "hdf5":
                        for h5_item in hdf5_files:
                            if h5_item["path"] == rel_p:
                                h5_item["datasets"] = list(discovered_paths)
                                break
                        else:
                            hdf5_files.append(
                                {
                                    "path": rel_p,
                                    "name": df_entry["name"],
                                    "datasets": list(discovered_paths),
                                    "vscode_uri": df_entry["vscode_uri"],
                                }
                            )

        logic_hashes = sorted({r.logic_hash for r in runs_sorted if r.logic_hash})
        non_failed_intents = [
            r.scientific_intent.strip()
            for r in runs_sorted
            if r.status not in {RunStatus.FAILED, RunStatus.CRASHED}
            and r.scientific_intent.strip()
        ]
        all_intents = [r.scientific_intent.strip() for r in runs_sorted if r.scientific_intent.strip()]
        intent = (
            non_failed_intents[-1]
            if non_failed_intents
            else (all_intents[-1] if all_intents else "")
        )
        started_timestamps = [r.started_at for r in runs_sorted if r.started_at]
        earliest_started_at = min(started_timestamps) if started_timestamps else None
        updated_at = max(started_timestamps, default="") or None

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
            planned_count=planned_count,
            running_count=running_count,
            converged_count=converged,
            failed_count=failed,
            overall_health=health,
            live_progress=live_progress,
            pinned=pinned,
            archived=archived,
            constant_params=constant_params,
            varying_params=varying_params,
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
        record["receipt_verified_count"] = receipt_verified
        record["inline_checked_count"] = inline_checked
        record["warned_count"] = warned
        record["superseded_failed_count"] = len(superseded_failed_ids)
        record["superseded_wrapper_count"] = len(superseded_wrapper_ids)
        record["effective_run_count"] = (
            max(1, run_count - len(superseded_wrapper_ids) - len(superseded_failed_ids))
            if run_count > 0
            else 0
        )
        record["earliest_started_at"] = earliest_started_at
        record["successful_count"] = sum(
            1
            for r in runs_sorted
            if r.run_id not in superseded_wrapper_ids
            and r.status == RunStatus.SUCCESS
        )
        record["passed_count"] = sum(
            1
            for r in runs_sorted
            if r.run_id not in superseded_failed_ids
            and r.run_id not in superseded_wrapper_ids
            and r.status == RunStatus.SUCCESS
            and r.overall_health == HealthStatus.PASS
        )
        completed_runs = max(
            0,
            run_count
            - planned_count
            - running_count
            - len(superseded_failed_ids)
            - len(superseded_wrapper_ids),
        )
        if (
            health == HealthStatus.PASS
            and receipt_verified > 0
            and converged == 0
            and not has_any_convergence_assessment
        ):
            record["coverage_pct"] = None
        else:
            record["coverage_pct"] = (
                min(100.0, round(100.0 * converged / completed_runs, 1)) if completed_runs else 0.0
            )
        record["thumbnail_data_uri"] = thumb_uri
        record["figure_count"] = len(figures)
        record["figure_items"] = figure_items
        record["hdf5_dataset_count"] = len(hdf5_datasets)
        if include_runs:
            record["hdf5_datasets"] = []
            record["hdf5_files"] = [
                {
                    "path": h5["path"],
                    "name": h5["name"],
                    "dataset_count": len(h5["datasets"]),
                    "vscode_uri": h5["vscode_uri"],
                }
                for h5 in hdf5_files
            ]
            for df_entry in data_files:
                df_entry["dataset_count"] = len(df_entry.get("datasets", []))
            record["data_files"] = data_files
        else:
            record["hdf5_datasets"] = []
            record["hdf5_files"] = []
            record["data_files"] = [
                {
                    "path": df_entry["path"],
                    "name": df_entry["name"],
                    "format": df_entry["format"],
                    "dataset_count": len(df_entry.get("datasets", [])),
                    "vscode_uri": df_entry["vscode_uri"],
                }
                for df_entry in data_files
            ]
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
                receipt_checks = _tolerance_checks_from_receipt(receipt) if receipt is not None else []
                checks_are_receipt_based = not r.health_checks or any(
                    check.name == saved.name for check in receipt_checks for saved in r.health_checks
                )
                row_checks = receipt_checks if checks_are_receipt_based else r.health_checks
                v_src = verification_source_by_run.get(r.run_id, "none")
                row: dict[str, Any] = {
                    "run_id": r.run_id,
                    "name": r.name,
                    "status": r.status.value,
                    "health": (
                        HealthStatus.FAIL.value
                        if r.status in {RunStatus.FAILED, RunStatus.CRASHED}
                        else r.overall_health.value
                    ),
                    "verification_source": v_src,
                    "receipt_verified": v_src == "receipt",
                    "inline_checks_passed": r.status == RunStatus.SUCCESS
                    and (receipt is None or v_src == "receipt")
                    and _inline_health_checks_passing(r),
                    "pinned": r.pinned,
                    "progress": r.progress.model_dump(mode="json") if r.progress is not None else None,
                    "figures": r.figures,
                    "hdf5_datasets": [] if data_files else list(r.hdf5_datasets),
                    "hdf5_dataset_count": len(r.hdf5_datasets),
                    "params": {k: r.parameters.physical.get(k) for k in varying_phys_keys},
                    "numerical": {k: r.parameters.numerical.get(k) for k in varying_num_keys},
                    "observables": {k: r.observables.get(k) for k in varying_obs_keys},
                    "all_params": dict(r.parameters.physical),
                    "all_numerical": dict(r.parameters.numerical),
                    "all_observables": dict(r.observables),
                    "health_checks": [check.model_dump(mode="json") for check in row_checks],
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

            h5_targets: list[dict[str, Any]] = [
                {
                    "spec": f"{entry['path']}#{entry['datasets'][0]}" if entry["datasets"] else entry["path"],
                    "file": entry["path"],
                    "path": entry["path"],
                    "dataset": entry["datasets"][0] if entry["datasets"] else "/",
                    "dataset_count": len(entry["datasets"]),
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
            if not figure_items:
                record["gallery"] = []
            record["h5web_targets"] = h5_targets
            record["custom_views"] = custom_views
            record["custom_view_warnings"] = custom_view_warnings
            record["inspectors"] = inspectors

        return record

    def get_studies_progress(self) -> dict[str, Any]:
        """Lightweight poll of active run counts and live progress (no thumbnails, HDF5, or galleries)."""
        runs = self._load_study_runs()
        study_state = self._load_study_state()
        grouped = self._group_runs_by_study(runs)
        (
            _,
            _,
            owned_data_files_by_study,
            study_own_figures,
            cross_linked_fig_paths,
        ) = self._compute_study_figure_provenance(grouped)

        studies_out: dict[str, dict[str, Any]] = {}
        has_active_runs = False
        for sid, (_, group_runs) in grouped.items():
            runs_sorted = sorted(group_runs, key=lambda r: (r.started_at or "", r.run_id))
            planned_count, running_count, live_progress = _study_live_counts(runs_sorted)
            st_entry = study_state.get(sid, {})
            pinned = bool(st_entry.get("pinned", any(r.pinned for r in runs_sorted)))
            own_figs = study_own_figures.get(sid, [])
            if (
                not owned_data_files_by_study.get(sid)
                and own_figs
                and all(fp in cross_linked_fig_paths for fp in own_figs)
                and not pinned
                and planned_count == 0
                and running_count == 0
                and any(
                    r.status == RunStatus.SUCCESS
                    and r.overall_health != HealthStatus.FAIL
                    for r in runs_sorted
                )
            ):
                continue
            if running_count > 0:
                has_active_runs = True
            studies_out[sid] = {
                "run_count": len(runs_sorted),
                "planned_count": planned_count,
                "running_count": running_count,
                "live_progress": (
                    live_progress.model_dump(mode="json") if live_progress is not None else None
                ),
            }

        return {
            "studies": studies_out,
            "has_active_runs": has_active_runs,
        }

    def get_studies_overview_counts(self) -> dict[str, int]:
        """Fast study & run counts for `workbench.overview` (zero thumbnails/receipts/HDF5)."""
        runs = self._load_study_runs()
        study_state = self._load_study_state()
        grouped = self._group_runs_by_study(runs)
        (
            _,
            _,
            owned_data_files_by_study,
            study_own_figures,
            cross_linked_fig_paths,
        ) = self._compute_study_figure_provenance(grouped)

        active = 0
        for sid, (_, grp_runs) in grouped.items():
            st_entry = study_state.get(sid, {})
            if bool(st_entry.get("archived", False)):
                continue
            pinned = bool(st_entry.get("pinned", any(r.pinned for r in grp_runs)))
            own_figs = study_own_figures.get(sid, [])
            if (
                not owned_data_files_by_study.get(sid)
                and own_figs
                and all(fp in cross_linked_fig_paths for fp in own_figs)
                and not pinned
            ):
                runs_sorted = sorted(grp_runs, key=lambda r: (r.started_at or "", r.run_id))
                planned_cnt, running_cnt, _ = _study_live_counts(runs_sorted)
                has_success = any(
                    r.status == RunStatus.SUCCESS
                    and r.overall_health != HealthStatus.FAIL
                    for r in runs_sorted
                )
                if planned_cnt == 0 and running_cnt == 0 and has_success:
                    continue
            active += 1
        return {
            "active": active,
            "total_runs": len(runs),
        }

    def list_studies(
        self,
        *,
        filter_mode: str = "active",
        include_thumbnails: bool = True,
    ) -> dict[str, Any]:
        """Group all runs into scalable Study cards filtered by `active | pinned | archived | all`."""
        runs = self._load_study_runs()
        study_state = self._load_study_state()
        receipts_by_run = self._load_latest_receipts_by_run(runs)
        claim_ids_by_run = self._load_claim_ids_by_run()
        grouped = self._group_runs_by_study(runs)
        (
            figure_registry,
            cross_linked_by_study,
            owned_data_files_by_study,
            study_own_figures,
            cross_linked_fig_paths,
        ) = self._compute_study_figure_provenance(grouped)

        studies: list[dict[str, Any]] = []
        suppressed_ids: set[str] = set()
        for sid, (title, group_runs) in grouped.items():
            own_dfs, foreign_dfs = self._partition_owned_data_files(
                owned_data_files_by_study, sid
            )
            rec = self._build_study_record(
                sid,
                title,
                group_runs,
                study_state.get(sid, {}),
                include_runs=False,
                include_thumbnails=include_thumbnails,
                receipts_by_run=receipts_by_run,
                claim_ids_by_run=claim_ids_by_run,
                cross_linked_figures=cross_linked_by_study.get(sid),
                figure_registry=figure_registry,
                owned_data_files=own_dfs,
                foreign_owned_data_files=foreign_dfs,
            )
            own_figs = study_own_figures.get(sid, [])
            is_suppressed_plotting = (
                not owned_data_files_by_study.get(sid)
                and bool(own_figs)
                and all(fp in cross_linked_fig_paths for fp in own_figs)
                and not rec["pinned"]
                and not rec["archived"]
                and rec["running_count"] == 0
                and rec["planned_count"] == 0
                and rec["overall_health"] != HealthStatus.FAIL.value
            )
            if is_suppressed_plotting:
                suppressed_ids.add(sid)
            studies.append(rec)

        studies.sort(
            key=lambda s: (
                not s["pinned"],
                s["archived"],
                s.get("running_count", 0) == 0,
                s.get("planned_count", 0) == 0,
                _study_health_rank(s),
                s.get("earliest_started_at") or "9999-99-99T99:99:99+00:00",
                s["title"].lower(),
            )
        )

        counts = {
            "active": sum(
                1 for s in studies if not s["archived"] and s["study_id"] not in suppressed_ids
            ),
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
            filtered = [
                s for s in studies if not s["archived"] and s["study_id"] not in suppressed_ids
            ]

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
        runs = self._load_study_runs()
        study_state = self._load_study_state()
        grouped = self._group_runs_by_study(runs)
        if study_id not in grouped:
            return None
        figure_registry, cross_linked_by_study, owned_data_files_by_study, _, _ = (
            self._compute_study_figure_provenance(grouped)
        )
        own_dfs, foreign_dfs = self._partition_owned_data_files(
            owned_data_files_by_study, study_id
        )
        title, group_runs = grouped[study_id]
        return self._build_study_record(
            study_id,
            title,
            group_runs,
            study_state.get(study_id, {}),
            include_runs=True,
            include_thumbnails=include_thumbnails,
            receipts_by_run=self._load_latest_receipts_by_run(group_runs),
            claim_ids_by_run=self._load_claim_ids_by_run(),
            cross_linked_figures=cross_linked_by_study.get(study_id),
            figure_registry=figure_registry,
            owned_data_files=own_dfs,
            foreign_owned_data_files=foreign_dfs,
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

    def set_studies_pinned(self, study_ids: Sequence[str], pinned: bool) -> dict[str, Any]:
        cleaned = list(dict.fromkeys(str(s).strip() for s in study_ids if isinstance(s, str) and str(s).strip()))
        if not cleaned:
            return {"study_ids": [], "pinned": bool(pinned), "previous": {}}
        state = self._load_study_state()
        previous: dict[str, bool] = {}
        run_cards = self._load_run_cards()
        for sid in cleaned:
            entry = dict(state.get(sid, {}))
            if "pinned" in entry:
                previous[sid] = bool(entry["pinned"])
            else:
                previous[sid] = any(r.pinned for r in run_cards if self._study_key_for_run(r)[0] == sid)
            entry["pinned"] = bool(pinned)
            state[sid] = entry
        self._save_study_state(state)
        return {"study_ids": cleaned, "pinned": bool(pinned), "previous": previous}

    def set_studies_archived(self, study_ids: Sequence[str], archived: bool) -> dict[str, Any]:
        cleaned = list(dict.fromkeys(str(s).strip() for s in study_ids if isinstance(s, str) and str(s).strip()))
        if not cleaned:
            return {"study_ids": [], "archived": bool(archived), "previous": {}}
        state = self._load_study_state()
        previous: dict[str, bool] = {}
        for sid in cleaned:
            entry = dict(state.get(sid, {}))
            previous[sid] = bool(entry.get("archived", False))
            entry["archived"] = bool(archived)
            state[sid] = entry
        self._save_study_state(state)
        return {"study_ids": cleaned, "archived": bool(archived), "previous": previous}

    def set_runs_pinned(self, run_ids: Sequence[str], pinned: bool) -> dict[str, Any]:
        cleaned = list(dict.fromkeys(str(r).strip() for r in run_ids if isinstance(r, str) and str(r).strip()))
        if not cleaned:
            return {"run_ids": [], "pinned": bool(pinned), "previous": {}}
        store = LemmataRunStore(self.workspace)
        fallback_by_id: dict[str, RunCard] | None = None
        updated_ids: list[str] = []
        previous: dict[str, bool] = {}
        for rid in cleaned:
            card = store.get_run(rid)
            if card is None:
                if fallback_by_id is None:
                    fallback_by_id = {c.run_id: c for c in self._load_run_cards()}
                fallback_card = fallback_by_id.get(rid)
                if fallback_card is None:
                    raise KeyError(f"Run not found: {rid!r}")
                store.log_run(fallback_card)
                card = fallback_card
            previous[rid] = bool(card.pinned)
            store.set_pinned(rid, bool(pinned))
            updated_ids.append(rid)
        return {"run_ids": updated_ids, "pinned": bool(pinned), "previous": previous}

    def diff_study_runs(self, study_id: str, run_ids: Sequence[str]) -> dict[str, Any]:
        """Compute a focused diff across selected runs in a study (varying vs constant params + observables)."""
        cleaned = list(dict.fromkeys(str(r).strip() for r in run_ids if isinstance(r, str) and str(r).strip()))
        if len(cleaned) < 2:
            raise ValueError("Select at least 2 runs to compare")
        detail = self.get_study_detail(study_id, include_thumbnails=False)
        if detail is None:
            raise KeyError(f"Study not found: {study_id}")
        rows_by_id = {str(r["run_id"]): r for r in (detail.get("runs") or [])}
        selected_rows: list[dict[str, Any]] = []
        missing: list[str] = []
        for rid in cleaned:
            row = rows_by_id.get(rid)
            if row is None:
                missing.append(rid)
            else:
                selected_rows.append(row)
        if missing:
            raise KeyError(f"Run(s) not found in study {study_id}: {', '.join(missing)}")

        def _canon(val: Any) -> str:
            return json.dumps(val, sort_keys=True, separators=(",", ":"), default=str)

        def _partition(dicts: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
            all_keys = sorted({k for d in dicts for k in d})
            const: dict[str, Any] = {}
            diff_keys: list[str] = []
            for k in all_keys:
                present_all = all(k in d for d in dicts)
                vals = [d.get(k) for d in dicts]
                if present_all and len({_canon(v) for v in vals}) == 1:
                    const[k] = vals[0]
                else:
                    diff_keys.append(k)
            return const, diff_keys

        phys_dicts = [dict(r.get("all_params") or r.get("params") or {}) for r in selected_rows]
        num_dicts = [dict(r.get("all_numerical") or r.get("numerical") or {}) for r in selected_rows]
        obs_dicts = [dict(r.get("all_observables") or r.get("observables") or {}) for r in selected_rows]

        const_phys, diff_phys = _partition(phys_dicts)
        const_num, diff_num = _partition(num_dicts)
        all_obs_keys = sorted(
            {k for d in obs_dicts for k in d},
            key=lambda k: (rank_observable_key(k), k.lower()),
        )

        observable_deltas: dict[str, dict[str, Any]] = {}
        if len(selected_rows) == 2:
            a_obs, b_obs = obs_dicts[0], obs_dicts[1]
            for ok in all_obs_keys:
                va = a_obs.get(ok)
                vb = b_obs.get(ok)
                delta = None
                rel_diff = None
                if isinstance(va, (int, float)) and not isinstance(va, bool) and isinstance(vb, (int, float)) and not isinstance(vb, bool):
                    fa, fb = float(va), float(vb)
                    delta = fb - fa
                    denom = max(abs(fa), abs(fb))
                    rel_diff = (delta / denom) if denom > 0 else (0.0 if delta == 0 else None)
                observable_deltas[ok] = {
                    "a": va,
                    "b": vb,
                    "delta": delta,
                    "rel_diff": rel_diff,
                }

        unique_hashes = list(
            dict.fromkeys(str(r.get("logic_hash")) for r in selected_rows if r.get("logic_hash"))
        )

        return {
            "study_id": study_id,
            "study_title": detail.get("title") or study_id,
            "runs": [
                {
                    "run_id": r["run_id"],
                    "name": r.get("name") or r["run_id"],
                    "status": r.get("status") or "success",
                    "health": r.get("health") or "unverified",
                    "pinned": bool(r.get("pinned", False)),
                    "logic_hash": r.get("logic_hash"),
                    "runtime_seconds": r.get("runtime_seconds"),
                    "host": r.get("host"),
                    "params": phys_dicts[idx],
                    "numerical": num_dicts[idx],
                    "observables": obs_dicts[idx],
                    "health_checks": r.get("health_checks") or [],
                }
                for idx, r in enumerate(selected_rows)
            ],
            "constant_physical": const_phys,
            "diff_physical_keys": diff_phys,
            "constant_numerical": const_num,
            "diff_numerical_keys": diff_num,
            "observable_keys": all_obs_keys,
            "observable_deltas": observable_deltas,
            "unique_logic_hashes": unique_hashes,
            "parameter_labels": detail.get("parameter_labels") or {},
            "observable_labels": detail.get("observable_labels") or {},
        }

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

        runs = self._load_study_runs()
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
        hdf5_labels: dict[str, str] = {}
        hdf5_units: dict[str, str] = {}
        root_resolved = self.workspace.expanduser().resolve()
        seen_h5: set[str] = set()
        for c in (*cards_a, *cards_b):
            for k, lbl in c.parameter_labels.items():
                if lbl and lbl.strip():
                    explicit_param_labels[k] = lbl.strip()
            for k, lbl in c.observable_labels.items():
                if lbl and lbl.strip():
                    explicit_obs_labels[k] = lbl.strip()
            for raw_ref in (*c.data_files, *c.hdf5_datasets):
                fpath = raw_ref.partition("#")[0].strip()
                if not fpath:
                    continue
                norm_p = self._normalize_rel_path(fpath) or fpath
                if norm_p in seen_h5 or Path(norm_p).suffix.lower() not in {".h5", ".hdf5"}:
                    continue
                seen_h5.add(norm_p)
                try:
                    cand = (root_resolved / norm_p).resolve()
                except OSError:
                    continue
                if cand.is_relative_to(root_resolved) and cand.is_file():
                    for lk, lv in extract_hdf5_dataset_labels(cand).items():
                        hdf5_labels.setdefault(lk, lv)
                    for uk, uv in extract_hdf5_dataset_units(cand).items():
                        hdf5_units.setdefault(uk, uv)
        conv_labels = self._load_convention_labels()

        if mode_clean == "slice" and axis:
            axis_label = format_physics_key(
                axis.strip(), explicit_param_labels, conv_labels, hdf5_labels, hdf5_units
            )
            meta["axis_label"] = axis_label
            meta["label_a"] = f"{axis_label} = {_format_number(value_a)}"
            meta["label_b"] = f"{axis_label} = {_format_number(value_b)}"

        match_key_labels = {
            k: format_physics_key(k, explicit_param_labels, conv_labels, hdf5_labels, hdf5_units)
            for k in comp.match_keys
        }
        all_obs_keys = sorted(
            {ok for pt in comp.matched for ok in pt.observable_deltas}
        )
        observable_labels = {
            ok: format_physics_key(ok, explicit_obs_labels, conv_labels, hdf5_labels, hdf5_units)
            for ok in all_obs_keys
        }

        payload = dict(comp.model_dump(mode="json"))
        payload.update(meta)
        payload["match_key_labels"] = match_key_labels
        payload["observable_labels"] = observable_labels
        return payload

