"""Unified live work activity ledger (`.lemmata/activity.json`) for `lemmata-kg`.

Tracks active agent chats, research loop cycles, Slurm cluster sweeps, and running
local `RunCard`s linked to claims on the Knowledge Map.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sqlite3
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from lemmata_core.config import CLAIMS_REL, LOCAL_STATE_DIR, RUNS_DB_REL, RUNS_JSONL_REL
from lemmata_core.models import WorkActivity
from lemmata_core.paths import file_lock
from lemmata_core.runs import RunCard, RunStatus

from lemmata_kg.markdown_store import _atomic_write_text, parse_claim_markdown

ActivityState = Literal["queued", "running", "waiting_input", "done", "failed"]
AcpiraSessionStatus = Literal["active", "archived", "trashed", "unknown"]
AcpiraSessionLookup = Callable[[set[str]], dict[str, AcpiraSessionStatus]]

ACTIVE_STATES: frozenset[str] = frozenset({"queued", "running", "waiting_input"})
_SQLITE_IN_CHUNK_SIZE = 500
_ACTIVE_SLURM_STATES: frozenset[str] = frozenset({"pending", "running", "completing", "queued"})
_STATE_SORT_RANK: dict[str, int] = {
    "running": 0,
    "waiting_input": 1,
    "queued": 2,
    "failed": 3,
    "done": 4,
}
_MAX_LEDGER_ENTRIES = 200
_DEFAULT_RUNNING_TTL_S = 1800.0
_DEFAULT_RUN_HEARTBEAT_TTL_S = 120.0
_DEFAULT_WAITING_TTL_S = 14400.0
_RUN_STEM_SUFFIX_RE = re.compile(r"[_-]?(?:pt|point|run|step|idx|n)?[_-]?\d+$")


def _normalize_utc(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    return now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _clean_claim_ids(claim_ids: list[str] | None) -> list[str]:
    if not claim_ids:
        return []
    return list(dict.fromkeys(str(c).strip() for c in claim_ids if str(c).strip()))


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def run_progress_timed_out(
    pid: int | None,
    updated_at: str | None,
    *,
    now: datetime,
    host: str | None = None,
    ttl_s: float = _DEFAULT_RUN_HEARTBEAT_TTL_S,
) -> bool:
    """Use elapsed heartbeat time when available and local PID checks only for legacy records."""
    if pid is None:
        return False
    heartbeat = _parse_iso_utc(updated_at)
    if heartbeat is not None:
        return (now - heartbeat).total_seconds() > ttl_s
    return not host and not _is_pid_alive(pid)


def _activity_path(workspace: Path | str) -> Path:
    return Path(workspace).expanduser().resolve() / LOCAL_STATE_DIR / "activity.json"


def _active_sessions_path(workspace: Path | str) -> Path:
    return Path(workspace).expanduser().resolve() / LOCAL_STATE_DIR / "active_sessions.json"


_ACTIVITY_ROLES: dict[str, Literal["verify", "explore", "discuss", "curate", "sweep"]] = {
    "verify": "verify",
    "explore": "explore",
    "discuss": "discuss",
    "curate": "curate",
    "sweep": "sweep",
}
_ACTIVITY_SOURCES: dict[str, Literal["acpira", "loop", "slurm", "local_run"]] = {
    "acpira": "acpira",
    "loop": "loop",
    "slurm": "slurm",
    "local_run": "local_run",
}


def _load_active_sessions_raw(workspace: Path | str) -> dict[str, dict[str, Any]]:
    path = _active_sessions_path(workspace)
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    sessions = raw.get("sessions") if isinstance(raw, dict) else None
    if not isinstance(sessions, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for sid, entry in sessions.items():
        if isinstance(sid, str) and sid.strip() and isinstance(entry, dict):
            out[sid.strip()] = dict(entry)
    return out


def _save_active_sessions_raw(
    workspace: Path | str, sessions: dict[str, dict[str, Any]]
) -> None:
    path = _active_sessions_path(workspace)
    payload = {
        "schema_version": 1,
        "updated_at": _utc_now_iso(),
        "sessions": sessions,
    }
    _atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def _prune_active_sessions(
    sessions: dict[str, dict[str, Any]],
    *,
    ttl_s: float = _DEFAULT_RUNNING_TTL_S,
    now_dt: datetime | None = None,
) -> tuple[dict[str, dict[str, Any]], bool]:
    ref_dt = _normalize_utc(now_dt)
    kept: dict[str, dict[str, Any]] = {}
    changed = False
    for sid, entry in sessions.items():
        ts_dt = _parse_iso_utc(entry.get("updated_at")) or _parse_iso_utc(entry.get("started_at"))
        if ts_dt is not None and (ref_dt - ts_dt).total_seconds() > ttl_s:
            changed = True
            continue
        kept[sid] = entry
    return kept, changed


def _claim_title_from_disk(root: Path, claim_id: str) -> str:
    claim_md = root / CLAIMS_REL / f"{claim_id}.md"
    if claim_md.is_file():
        with contextlib.suppress(Exception):
            node, _ = parse_claim_markdown(
                claim_md.read_text(encoding="utf-8"), default_id=claim_id
            )
            if node.title.strip():
                return node.title.strip()
    return claim_id


_SETTLED_CLAIM_STATUSES: frozenset[str] = frozenset({"accepted", "verified", "refuted", "superseded"})


def _claim_status_from_disk(root: Path, claim_id: str) -> str | None:
    claim_md = root / CLAIMS_REL / f"{claim_id}.md"
    if claim_md.is_file():
        with contextlib.suppress(Exception):
            node, _ = parse_claim_markdown(
                claim_md.read_text(encoding="utf-8"), default_id=claim_id
            )
            return str(node.status.value).strip().lower()
    return None


def mark_active_session(
    workspace: Path | str,
    session_id: str,
    *,
    role: Literal["verify", "explore", "discuss", "curate", "sweep"] = "discuss",
    title: str = "",
    source: str = "acpira",
    clear_unlinked: Iterable[str] | None = None,
    now: datetime | None = None,
) -> None:
    """Record an in-progress agent turn without polluting `.lemmata/activity.json` until claims attach."""
    sid = session_id.strip()
    if not sid:
        return
    ref_dt = _normalize_utc(now)
    ref_iso = ref_dt.isoformat(timespec="seconds")
    clear_set = {str(c).strip() for c in (clear_unlinked or ()) if str(c).strip()}
    with file_lock(_active_sessions_path(workspace)):
        sessions, _ = _prune_active_sessions(
            _load_active_sessions_raw(workspace), now_dt=ref_dt
        )
        prev = sessions.get(sid) or {}
        prev_unlinked = [
            str(c).strip()
            for c in prev.get("unlinked_claim_ids", [])
            if isinstance(c, str) and str(c).strip() and str(c).strip() not in clear_set
        ]
        eff_role = _ACTIVITY_ROLES.get(role, "discuss")
        eff_title = title.strip() or str(prev.get("title") or "").strip()
        sessions[sid] = {
            "session_id": sid,
            "role": eff_role,
            "title": eff_title,
            "source": _ACTIVITY_SOURCES.get(source.strip(), "acpira"),
            "started_at": str(prev.get("started_at") or ref_iso),
            "updated_at": ref_iso,
            "unlinked_claim_ids": list(dict.fromkeys(prev_unlinked)),
        }
        _save_active_sessions_raw(workspace, sessions)


def clear_active_session(workspace: Path | str, session_id: str) -> bool:
    """Remove an ended or deleted session from `.lemmata/active_sessions.json`."""
    sid = session_id.strip()
    if not sid:
        return False
    path = _active_sessions_path(workspace)
    if not path.is_file():
        return False
    with file_lock(path):
        sessions = _load_active_sessions_raw(workspace)
        removed = sessions.pop(sid, None) is not None
        kept, pruned_changed = _prune_active_sessions(sessions)
        if removed or pruned_changed:
            _save_active_sessions_raw(workspace, kept)
        return removed


def _record_active_session_unlink(workspace: Path | str, session_id: str, claim_id: str) -> None:
    sid = session_id.strip()
    cid = claim_id.strip()
    if not sid or not cid:
        return
    path = _active_sessions_path(workspace)
    if not path.is_file():
        return
    with file_lock(path):
        sessions = _load_active_sessions_raw(workspace)
        entry = sessions.get(sid)
        if entry is None:
            return
        unlinked = [
            str(c).strip()
            for c in entry.get("unlinked_claim_ids", [])
            if isinstance(c, str) and str(c).strip()
        ]
        if cid not in unlinked:
            unlinked.append(cid)
            entry["unlinked_claim_ids"] = unlinked
            _save_active_sessions_raw(workspace, sessions)


def attach_claims_to_active_session(
    workspace: Path | str,
    claim_ids: Iterable[str],
    *,
    session_id: str | None = None,
    summary: str | None = None,
    now: datetime | None = None,
    acpira_session_lookup: AcpiraSessionLookup | None = None,
) -> WorkActivity | None:
    """Attach focused or edited claim IDs to the currently active in-turn session."""
    root = Path(workspace).expanduser().resolve()
    cleaned = _clean_claim_ids([str(c) for c in claim_ids])
    if not cleaned:
        return None
    valid_claims = [
        cid for cid in cleaned if (root / CLAIMS_REL / f"{cid}.md").is_file()
    ]
    if not valid_claims:
        return None

    path = _active_sessions_path(root)
    if not path.is_file():
        return None

    ref_dt = _normalize_utc(now)
    with file_lock(path):
        sessions, pruned_changed = _prune_active_sessions(
            _load_active_sessions_raw(root), now_dt=ref_dt
        )
        if pruned_changed:
            _save_active_sessions_raw(root, sessions)

    if not sessions:
        return None

    statuses = (
        acpira_session_lookup(set(sessions))
        if acpira_session_lookup is not None
        else lookup_acpira_session_statuses(set(sessions))
    )
    live_sessions = {
        sid: entry
        for sid, entry in sessions.items()
        if statuses.get(sid, "unknown") not in {"archived", "trashed"}
    }
    if not live_sessions:
        return None

    explicit_sid = (
        (session_id or "").strip()
        or os.environ.get("ACPIRA_SESSION_ID", "").strip()
        or os.environ.get("ACPIRA_SESSION", "").strip()
    )
    target_sid: str | None = None
    if explicit_sid:
        if explicit_sid in live_sessions:
            target_sid = explicit_sid
    elif len(live_sessions) == 1:
        target_sid = next(iter(live_sessions))
    else:
        existing_items = _load_ledger_items(root)
        claim_set = set(valid_claims)
        matching_sids = [
            item.id
            for item in existing_items
            if item.id in live_sessions
            and item.state == "running"
            and bool(claim_set.intersection(item.claim_ids))
        ]
        if len(matching_sids) == 1:
            target_sid = matching_sids[0]

    if target_sid is None:
        return None

    entry = live_sessions[target_sid]
    unlinked = {
        str(c).strip()
        for c in entry.get("unlinked_claim_ids", [])
        if isinstance(c, str) and str(c).strip()
    }
    attachable = [cid for cid in valid_claims if cid not in unlinked]
    if not attachable:
        return None

    existing_entry = next(
        (item for item in _load_ledger_items(root) if item.id == target_sid), None
    )
    raw_role = str(
        existing_entry.role if existing_entry is not None else entry.get("role") or "discuss"
    )
    eff_role = _ACTIVITY_ROLES.get(raw_role, "discuss")

    settled_ids: list[str] = []
    live_attachable: list[str] = []
    for cid in attachable:
        st = _claim_status_from_disk(root, cid)
        if eff_role != "verify" and st in _SETTLED_CLAIM_STATUSES:
            settled_ids.append(cid)
        else:
            live_attachable.append(cid)

    if settled_ids and existing_entry is not None:
        settled_set = set(settled_ids)
        remaining_ids = [c for c in existing_entry.claim_ids if c not in settled_set]
        if len(remaining_ids) != len(existing_entry.claim_ids):
            with file_lock(_activity_path(root)):
                cur_items = _load_ledger_items(root)
                updated_items: list[WorkActivity] = []
                for it in cur_items:
                    if it.id == target_sid:
                        kept = [c for c in it.claim_ids if c not in settled_set]
                        if kept:
                            updated_items.append(
                                it.model_copy(update={"claim_ids": kept, "updated_at": _utc_now_iso()})
                            )
                    else:
                        updated_items.append(it)
                _save_ledger_items(root, updated_items)

    if not live_attachable:
        return None

    existing_title = (existing_entry.title if existing_entry is not None else "").strip()
    entry_title = str(entry.get("title") or "").strip()
    if existing_title:
        eff_title = existing_title
    elif entry_title:
        eff_title = entry_title
    else:
        first_title = _claim_title_from_disk(root, live_attachable[0])
        eff_title = f"Discuss: {first_title}"

    eff_source = _ACTIVITY_SOURCES.get(str(entry.get("source") or "acpira").strip(), "acpira")
    ref_iso = ref_dt.isoformat(timespec="seconds")
    return record_activity(
        root,
        WorkActivity(
            id=target_sid,
            kind="agent",
            role=eff_role,
            state="running",
            claim_ids=live_attachable,
            title=eff_title,
            summary=(summary or "").strip(),
            source=eff_source,
            session_id=target_sid,
            started_at=str(entry.get("started_at") or ref_iso),
            updated_at=ref_iso,
        ),
    )


def _load_ledger_items(workspace: Path | str) -> list[WorkActivity]:
    path = _activity_path(workspace)
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    entries = (
        raw
        if isinstance(raw, list)
        else (raw.get("activities", []) if isinstance(raw, dict) else [])
    )
    if not isinstance(entries, list):
        return []
    items: list[WorkActivity] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        try:
            items.append(WorkActivity.model_validate(entry))
        except Exception:
            continue
    return items


def _save_ledger_items(workspace: Path | str, items: list[WorkActivity]) -> None:
    path = _activity_path(workspace)
    trimmed = items[-_MAX_LEDGER_ENTRIES:]
    payload = {
        "schema_version": 1,
        "updated_at": _utc_now_iso(),
        "activities": [item.model_dump(mode="json") for item in trimmed],
    }
    _atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def _prune_ledger_items(
    items: list[WorkActivity],
    *,
    running_ttl_s: float = _DEFAULT_RUNNING_TTL_S,
    waiting_ttl_s: float = _DEFAULT_WAITING_TTL_S,
    now_dt: datetime | None = None,
    skip_id: str | None = None,
) -> tuple[list[WorkActivity], bool]:
    ref_dt = _normalize_utc(now_dt)
    ref_iso = ref_dt.isoformat(timespec="seconds")
    pruned: list[WorkActivity] = []
    changed = False
    for item in items:
        cur = item
        if cur.id != skip_id and cur.state in ACTIVE_STATES:
            if cur.pid is not None and not _is_pid_alive(cur.pid):
                next_state: ActivityState = "done" if cur.state == "waiting_input" else "failed"
                cur = cur.model_copy(update={"state": next_state, "updated_at": ref_iso})
                changed = True
            else:
                ts_dt = _parse_iso_utc(cur.updated_at) or _parse_iso_utc(cur.started_at)
                if ts_dt is not None:
                    age_s = (ref_dt - ts_dt).total_seconds()
                    ttl_s = running_ttl_s if cur.state == "running" else waiting_ttl_s
                    if age_s > ttl_s and cur.pid is None:
                        note = "Liveness unknown: activity observation expired."
                        if note not in cur.summary:
                            cur = cur.model_copy(update={"summary": f"{note} {cur.summary}".strip()})
                            changed = True
        pruned.append(cur)
    return pruned, changed


def record_activity(
    workspace: Path | str,
    item: WorkActivity,
    *,
    replace_claims: bool = False,
) -> WorkActivity:
    """Upsert a `WorkActivity` by `id`, preserving claim order and merging claims unless `replace_claims=True`."""
    incoming_claims = _clean_claim_ids(item.claim_ids)
    with file_lock(_activity_path(workspace)):
        raw_items = _load_ledger_items(workspace)
        items, _ = _prune_ledger_items(raw_items, skip_id=item.id)
        updated_items: list[WorkActivity] = []
        merged: WorkActivity | None = None

        for existing in items:
            if existing.id != item.id:
                updated_items.append(existing)
                continue
            final_claims = (
                incoming_claims
                if replace_claims
                else _clean_claim_ids([*existing.claim_ids, *incoming_claims])
            )
            merged = item.model_copy(
                update={
                    "claim_ids": final_claims,
                    "title": item.title if item.title else existing.title,
                    "summary": item.summary if item.summary else existing.summary,
                    "session_id": item.session_id if item.session_id is not None else existing.session_id,
                    "study_id": item.study_id if item.study_id is not None else existing.study_id,
                    "job_id": item.job_id if item.job_id is not None else existing.job_id,
                    "cluster": item.cluster if item.cluster is not None else existing.cluster,
                    "pid": item.pid if item.pid is not None else existing.pid,
                    "started_at": existing.started_at,
                    "updated_at": item.updated_at or _utc_now_iso(),
                }
            )

        if merged is None:
            now = _utc_now_iso()
            merged = item.model_copy(
                update={
                    "claim_ids": incoming_claims,
                    "started_at": item.started_at or now,
                    "updated_at": item.updated_at or now,
                }
            )

        updated_items.append(merged)
        _save_ledger_items(workspace, updated_items)
        return merged


def update_activity_state(
    workspace: Path | str,
    activity_id: str,
    state: ActivityState,
    *,
    summary: str | None = None,
    claim_ids: list[str] | None = None,
    replace_claims: bool = False,
) -> WorkActivity | None:
    """Update the state (and optional summary or claim links) of a tracked `WorkActivity`."""
    path = _activity_path(workspace)
    if not path.is_file():
        return None
    with file_lock(path):
        raw_items = _load_ledger_items(workspace)
        if not raw_items:
            return None
        items, pruned_changed = _prune_ledger_items(raw_items, skip_id=activity_id)

        updated: WorkActivity | None = None
        next_items: list[WorkActivity] = []
        for item in items:
            if item.id != activity_id:
                next_items.append(item)
                continue
            patch: dict[str, Any] = {
                "state": state,
                "updated_at": _utc_now_iso(),
            }
            if summary is not None:
                patch["summary"] = summary
            if claim_ids is not None:
                cleaned = _clean_claim_ids(claim_ids)
                patch["claim_ids"] = (
                    cleaned if replace_claims else _clean_claim_ids([*item.claim_ids, *cleaned])
                )
            updated = item.model_copy(update=patch)
            next_items.append(updated)

        if updated is not None or pruned_changed:
            _save_ledger_items(workspace, next_items)
        return updated


def remove_activity(workspace: Path | str, activity_id: str) -> bool:
    """Remove an activity entry by `id` from `.lemmata/activity.json`."""
    path = _activity_path(workspace)
    if not path.is_file():
        return False
    with file_lock(path):
        raw_items = _load_ledger_items(workspace)
        if not raw_items:
            return False
        removed = any(item.id == activity_id for item in raw_items)
        kept = [item for item in raw_items if item.id != activity_id]
        remaining, pruned_changed = _prune_ledger_items(kept)
        if removed or pruned_changed:
            _save_ledger_items(workspace, remaining)
        return removed


def _unlink_slurm_job_claim(workspace: Path | str, activity_id: str, claim_id: str) -> bool:
    if not activity_id.startswith("slurm:"):
        return False
    parts = activity_id.split(":", 2)
    if len(parts) != 3:
        return False
    cluster_key = parts[1].strip().lower()
    job_id = parts[2].strip()
    jobs_path = Path(workspace).expanduser().resolve() / LOCAL_STATE_DIR / "cluster_jobs.json"
    if not jobs_path.is_file():
        return False
    with file_lock(jobs_path):
        if not jobs_path.is_file():
            return False
        try:
            raw = json.loads(jobs_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False

        jobs = (
            raw
            if isinstance(raw, list)
            else (raw.get("jobs", []) if isinstance(raw, dict) else [])
        )
        if not isinstance(jobs, list):
            return False

        changed = False
        for entry in jobs:
            if not isinstance(entry, dict):
                continue
            if (
                str(entry.get("job_id") or "").strip() == job_id
                and str(entry.get("cluster") or "slurm").strip().lower() == cluster_key
            ):
                raw_claims = entry.get("claim_ids")
                if isinstance(raw_claims, list) and any(
                    str(c).strip() == claim_id for c in raw_claims
                ):
                    next_claims = [
                        str(c).strip()
                        for c in raw_claims
                        if str(c).strip() and str(c).strip() != claim_id
                    ]
                    if next_claims:
                        entry["claim_ids"] = next_claims
                    else:
                        entry.pop("claim_ids", None)
                    changed = True

        if not changed:
            return False

        payload: Any = (
            {**raw, "updated_at": _utc_now_iso(), "jobs": jobs}
            if isinstance(raw, dict)
            else {"schema_version": 1, "updated_at": _utc_now_iso(), "jobs": jobs}
        )
        _atomic_write_text(jobs_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        return True


def unlink_activity_claim(workspace: Path | str, activity_id: str, claim_id: str) -> bool:
    """Remove `claim_id` from an activity's `claim_ids`; drop the entry if no claims remain."""
    cid = claim_id.strip()
    if not cid:
        return False

    ledger_changed = False
    path = _activity_path(workspace)
    if path.is_file():
        with file_lock(path):
            raw_items = _load_ledger_items(workspace)
            items, pruned_changed = _prune_ledger_items(raw_items)
            next_items: list[WorkActivity] = []
            for item in items:
                if item.id != activity_id:
                    next_items.append(item)
                    continue
                if not any(c.strip() == cid for c in item.claim_ids):
                    next_items.append(item)
                    continue
                ledger_changed = True
                remaining_claims = [
                    c.strip() for c in item.claim_ids if c.strip() and c.strip() != cid
                ]
                if remaining_claims:
                    next_items.append(
                        item.model_copy(
                            update={"claim_ids": remaining_claims, "updated_at": _utc_now_iso()}
                        )
                    )

            if ledger_changed or pruned_changed:
                _save_ledger_items(workspace, next_items)

    if ledger_changed:
        _record_active_session_unlink(workspace, activity_id, cid)

    slurm_changed = _unlink_slurm_job_claim(workspace, activity_id, cid)
    return ledger_changed or slurm_changed


def _study_id_for_run(run: RunCard) -> str:
    """Compute the same deterministic `study_id` used by `WorkbenchService`."""
    for tag in run.tags:
        if tag.startswith("study:"):
            label = tag.split(":", 1)[1].strip()
            if label:
                return f"study-{hashlib.sha256(label.encode()).hexdigest()[:10]}"
    if run.logic_hash:
        return f"study-{run.logic_hash[:10]}"
    stem = _RUN_STEM_SUFFIX_RE.sub("", run.name).strip("_- ")
    label = (stem or run.name).replace("_", " ")
    return f"study-{hashlib.sha256(label.lower().encode()).hexdigest()[:10]}"


def _load_active_slurm_activities(root: Path, now_iso: str) -> list[WorkActivity]:
    jobs_path = root / LOCAL_STATE_DIR / "cluster_jobs.json"
    if not jobs_path.is_file():
        return []
    try:
        raw = json.loads(jobs_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    entries = (
        raw
        if isinstance(raw, list)
        else (raw.get("jobs", []) if isinstance(raw, dict) else [])
    )
    if not isinstance(entries, list):
        return []

    activities: list[WorkActivity] = []
    for job in entries:
        if not isinstance(job, dict):
            continue
        state_low = str(job.get("state") or "").strip().lower()
        if state_low not in _ACTIVE_SLURM_STATES:
            continue
        raw_claims = job.get("claim_ids")
        claim_ids = (
            _clean_claim_ids([str(c) for c in raw_claims])
            if isinstance(raw_claims, list)
            else []
        )
        job_id = str(job.get("job_id") or "").strip()
        if not job_id:
            continue
        cluster = str(job.get("cluster") or "slurm").strip() or "slurm"
        mapped_state: Literal["running", "queued"] = (
            "running" if state_low in {"running", "completing"} else "queued"
        )
        name = str(job.get("name") or f"Job {job_id}").strip()
        partition = str(job.get("partition") or "").strip()
        elapsed = str(job.get("elapsed") or "").strip()
        summary = " · ".join(part for part in (cluster, partition, elapsed) if part)
        started_at = str(job.get("submitted_at") or job.get("updated_at") or now_iso)
        updated_at = str(job.get("updated_at") or job.get("submitted_at") or now_iso)
        activities.append(
            WorkActivity(
                id=f"slurm:{cluster.lower()}:{job_id}",
                kind="compute",
                role="sweep",
                state=mapped_state,
                claim_ids=claim_ids,
                title=name,
                summary=summary,
                source="slurm",
                job_id=job_id,
                cluster=cluster,
                started_at=started_at,
                updated_at=updated_at,
            )
        )
    return activities


def _load_running_local_runs(root: Path) -> list[RunCard]:
    by_id: dict[str, RunCard] = {}

    sqlite_path = root / RUNS_DB_REL
    jsonl_path = root / RUNS_JSONL_REL
    if sqlite_path.is_file():
        conn: sqlite3.Connection | None = None
        try:
            uri = f"{sqlite_path.resolve().as_uri()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=2.0)
            has_rows = conn.execute("SELECT 1 FROM runs LIMIT 1").fetchone() is not None
            if has_rows or not jsonl_path.is_file():
                rows = conn.execute(
                    "SELECT card_json FROM runs WHERE status = ?", (RunStatus.RUNNING.value,)
                ).fetchall()
                for (card_json,) in rows:
                    try:
                        card = RunCard.model_validate_json(str(card_json))
                        if card.status == RunStatus.RUNNING:
                            by_id[card.run_id] = card
                    except Exception:
                        continue
                return list(by_id.values())
        except sqlite3.Error:
            pass
        finally:
            if conn is not None:
                with contextlib.suppress(Exception):
                    conn.close()

    if jsonl_path.is_file():
        latest_by_id: dict[str, RunCard] = {}
        for raw_line in jsonl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                card = RunCard.model_validate_json(line)
                latest_by_id[card.run_id] = card
            except Exception:
                continue
        for rid, card in latest_by_id.items():
            if card.status == RunStatus.RUNNING:
                by_id[rid] = card

    return list(by_id.values())


def _read_run_progress_raw(root: Path, run_id: str) -> dict[str, Any] | None:
    """Read `.lemmata/progress/<run_id>.json` if present and valid."""
    cleaned = run_id.strip()
    if not cleaned:
        return None
    prog_dir = root / LOCAL_STATE_DIR / "progress"
    if not prog_dir.is_dir():
        return None
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", cleaned)
    candidates = [prog_dir / f"{safe_id}.json"]
    if safe_id != cleaned:
        candidates.append(prog_dir / f"{cleaned}.json")
    for path in candidates:
        if not path.is_file():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(raw, dict):
            return raw
    return None


def _extract_activity_progress(
    raw: dict[str, Any],
    *,
    now_dt: datetime,
    host: str | None = None,
) -> tuple[dict[str, Any], str, int | None, str | None]:
    """Normalize a progress JSON payload into `(progress_dict, state, pid, updated_at)`."""
    state = str(raw.get("state") or "running").strip().lower()
    pid_raw = raw.get("pid")
    pid = int(pid_raw) if isinstance(pid_raw, int) and not isinstance(pid_raw, bool) else None
    updated_raw = raw.get("updated_at")
    updated_at = str(updated_raw).strip() if isinstance(updated_raw, str) and updated_raw.strip() else None
    if state == "running" and run_progress_timed_out(pid, updated_at, now=now_dt, host=host):
        state = "stale"

    pct_raw = raw.get("pct")
    pct_val = (
        round(float(pct_raw), 1)
        if isinstance(pct_raw, (int, float)) and not isinstance(pct_raw, bool)
        else None
    )
    completed_raw = raw.get("completed")
    current_val = (
        int(completed_raw)
        if isinstance(completed_raw, int) and not isinstance(completed_raw, bool)
        else None
    )
    total_raw = raw.get("total")
    total_val = (
        int(total_raw)
        if isinstance(total_raw, int) and not isinstance(total_raw, bool)
        else None
    )
    stage_str = str(raw.get("stage") or "").strip()

    elapsed_raw = raw.get("elapsed_seconds")
    elapsed_val = (
        round(float(elapsed_raw), 1)
        if isinstance(elapsed_raw, (int, float)) and not isinstance(elapsed_raw, bool)
        else None
    )
    if state == "running":
        started_dt = _parse_iso_utc(raw.get("started_at"))
        if started_dt is not None:
            elapsed_val = round(max(0.0, (now_dt - started_dt).total_seconds()), 1)

    progress_dict: dict[str, Any] = {
        "pct": pct_val,
        "current": current_val,
        "total": total_val,
        "stage": stage_str,
        "elapsed_s": elapsed_val,
    }
    return progress_dict, state, pid, updated_at


def load_run_progress_for_activity(
    workspace: Path | str,
    run_id: str,
    *,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Return normalized live progress dict for a running `run_id`, or None if absent/inactive."""
    root = Path(workspace).expanduser().resolve()
    raw = _read_run_progress_raw(root, run_id)
    if raw is None:
        return None
    progress_dict, state, _, _ = _extract_activity_progress(raw, now_dt=_normalize_utc(now))
    if state in {"completed", "failed", "stale"}:
        return None
    return progress_dict


def serialize_activity_with_progress(
    workspace: Path | str,
    item: WorkActivity,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Serialize `WorkActivity` and attach optional live `progress` for running local runs."""
    payload = dict(item.model_dump(mode="json"))
    if item.state == "running" and item.id.startswith("run:"):
        run_id = item.id[len("run:") :].strip()
        progress = load_run_progress_for_activity(workspace, run_id, now=now)
        if progress is not None:
            payload["progress"] = progress
            if not str(payload.get("summary") or "").strip() and progress["stage"]:
                payload["summary"] = str(progress["stage"])[:140]
    return payload


def _card_progress(root: Path, card: RunCard) -> dict[str, Any] | None:
    raw = _read_run_progress_raw(root, card.run_id)
    if raw is None and card.progress is not None:
        return card.progress.model_dump()
    return raw


def has_active_local_runs(workspace: Path | str, *, now: datetime | None = None) -> bool:
    """Return True if the workspace has at least one live local run currently executing."""
    root = Path(workspace).expanduser().resolve()
    now_dt = _normalize_utc(now)
    for card in _load_running_local_runs(root):
        raw = _card_progress(root, card)
        if raw is None:
            return True
        _, state, _, _ = _extract_activity_progress(raw, now_dt=now_dt, host=card.host)
        if state == "running":
            return True
    return False


def _load_active_local_run_activities(
    root: Path, now_iso: str, *, now_dt: datetime | None = None
) -> list[WorkActivity]:
    ref_dt = _normalize_utc(now_dt)
    activities: list[WorkActivity] = []
    for card in _load_running_local_runs(root):
        claim_ids = _clean_claim_ids(card.claim_ids)
        summary = card.scientific_intent.strip()[:140]
        started_ts = card.started_at or now_iso
        updated_ts = started_ts
        live_pid: int | None = None
        raw_prog = _card_progress(root, card)
        if raw_prog is not None:
            prog_dict, prog_state, prog_pid, prog_updated = _extract_activity_progress(
                raw_prog, now_dt=ref_dt, host=card.host
            )
            if prog_state in {"completed", "failed", "stale"}:
                continue
            if not summary and prog_dict["stage"]:
                summary = str(prog_dict["stage"])[:140]
            if prog_updated:
                updated_ts = prog_updated
            live_pid = prog_pid
        activities.append(
            WorkActivity(
                id=f"run:{card.run_id}",
                kind="compute",
                role="sweep",
                state="running",
                claim_ids=claim_ids,
                title=card.name or card.run_id,
                summary=summary,
                source="local_run",
                study_id=_study_id_for_run(card),
                pid=live_pid,
                started_at=started_ts,
                updated_at=updated_ts,
            )
        )
    return activities


def default_acpira_sessions_db_path() -> Path | None:
    """Return the Acpira SQLite sessions DB path, or `None` when disabled via env var."""
    raw = os.environ.get("LEMMATA_ACPIRA_SESSIONS_DB")
    if raw is not None:
        cleaned = raw.strip()
        if not cleaned or cleaned.lower() in {"none", "off"}:
            return None
        return Path(cleaned).expanduser()
    raw_home = os.environ.get("ACPIRA_HOME", "").strip()
    if raw_home:
        return Path(raw_home).expanduser() / "sessions" / "sessions.db"
    return Path.home() / ".acpira" / "sessions" / "sessions.db"


def lookup_acpira_session_statuses(
    session_ids: Iterable[str],
    *,
    db_path: Path | None = None,
) -> dict[str, AcpiraSessionStatus]:
    """Query Acpira's SQLite session store read-only for the requested session IDs."""
    ids = sorted({sid.strip() for sid in session_ids if isinstance(sid, str) and sid.strip()})
    if not ids:
        return {}
    resolved = db_path.expanduser() if db_path is not None else default_acpira_sessions_db_path()
    if resolved is None or not resolved.is_file():
        return {}

    statuses: dict[str, AcpiraSessionStatus] = {}
    conn: sqlite3.Connection | None = None
    try:
        uri = f"{resolved.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=1.0)
        for start in range(0, len(ids), _SQLITE_IN_CHUNK_SIZE):
            chunk = ids[start : start + _SQLITE_IN_CHUNK_SIZE]
            placeholders = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"SELECT id, trashed_at, summary FROM session WHERE id IN ({placeholders})",
                chunk,
            ).fetchall()
            for row_id, trashed_at, summary_raw in rows:
                sid = str(row_id)
                if trashed_at is not None:
                    statuses[sid] = "trashed"
                    continue
                parsed: Any = None
                if isinstance(summary_raw, str):
                    with contextlib.suppress(json.JSONDecodeError):
                        parsed = json.loads(summary_raw)
                if isinstance(parsed, dict) and parsed.get("archived") is True:
                    statuses[sid] = "archived"
                else:
                    statuses[sid] = "active"
    except (sqlite3.Error, OSError):
        return statuses
    finally:
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.close()
    return statuses


def _acpira_agent_session_id(item: WorkActivity) -> str | None:
    if item.source != "acpira" or item.kind != "agent":
        return None
    sid = (item.session_id or item.id or "").strip()
    return sid or None


def reconcile_archived_acpira_activities(
    workspace: Path | str,
    *,
    session_lookup: AcpiraSessionLookup | None = None,
    db_path: Path | None = None,
    now: datetime | None = None,
) -> list[str]:
    """Reconcile active Acpira chat activities against archived/trashed session status."""
    path = _activity_path(workspace)
    if not path.is_file():
        return []
    with file_lock(path):
        items = _load_ledger_items(workspace)
        target_ids: set[str] = set()
        for item in items:
            if item.state in ACTIVE_STATES:
                sid = _acpira_agent_session_id(item)
                if sid:
                    target_ids.add(sid)
        if not target_ids:
            return []

        statuses = (
            session_lookup(set(target_ids))
            if session_lookup is not None
            else lookup_acpira_session_statuses(target_ids, db_path=db_path)
        )

        ref_iso = _normalize_utc(now).isoformat(timespec="seconds")
        next_items: list[WorkActivity] = []
        affected: list[str] = []
        changed = False

        for item in items:
            sid = _acpira_agent_session_id(item) if item.state in ACTIVE_STATES else None
            status: AcpiraSessionStatus = statuses.get(sid, "unknown") if sid else "unknown"
            if sid and status == "archived":
                next_items.append(
                    item.model_copy(update={"state": "done", "updated_at": ref_iso})
                )
                affected.append(sid)
                changed = True
            elif sid and status == "trashed":
                affected.append(sid)
                changed = True
            else:
                next_items.append(item)

        if changed:
            _save_ledger_items(workspace, next_items)
        return list(dict.fromkeys(affected))


def list_active_work(
    workspace: Path | str,
    *,
    include_inactive: bool = False,
    include_unlinked_compute: bool = False,
    running_ttl_s: float = _DEFAULT_RUNNING_TTL_S,
    waiting_ttl_s: float = _DEFAULT_WAITING_TTL_S,
    now: datetime | None = None,
    reconcile_acpira: bool = True,
    acpira_session_lookup: AcpiraSessionLookup | None = None,
) -> list[WorkActivity]:
    """Return merged live work activities across `.lemmata/activity.json`, Slurm jobs, and local runs."""
    root = Path(workspace).expanduser().resolve()
    now_dt = _normalize_utc(now)
    now_iso = now_dt.isoformat(timespec="seconds")

    stored = _load_ledger_items(root)
    pruned, _ = _prune_ledger_items(
        stored,
        running_ttl_s=running_ttl_s,
        waiting_ttl_s=waiting_ttl_s,
        now_dt=now_dt,
    )

    if reconcile_acpira:
        active_acpira_ids = {
            sid
            for item in pruned
            if item.state in ACTIVE_STATES
            and (sid := _acpira_agent_session_id(item)) is not None
        }
        if active_acpira_ids:
            statuses = (
                acpira_session_lookup(set(active_acpira_ids))
                if acpira_session_lookup is not None
                else lookup_acpira_session_statuses(active_acpira_ids)
            )
            if any(
                statuses.get(sid) in {"archived", "trashed"} for sid in active_acpira_ids
            ):
                reconcile_archived_acpira_activities(
                    root,
                    session_lookup=lambda _ids: statuses,
                    now=now_dt,
                )
                stored = _load_ledger_items(root)
                pruned, _ = _prune_ledger_items(
                    stored,
                    running_ttl_s=running_ttl_s,
                    waiting_ttl_s=waiting_ttl_s,
                    now_dt=now_dt,
                )

    merged_by_id: dict[str, WorkActivity] = {item.id: item for item in pruned}
    for slurm_item in _load_active_slurm_activities(root, now_iso):
        merged_by_id.setdefault(slurm_item.id, slurm_item)
    for run_item in _load_active_local_run_activities(root, now_iso, now_dt=now_dt):
        merged_by_id.setdefault(run_item.id, run_item)

    result = list(merged_by_id.values())
    if not include_inactive:
        result = [
            item
            for item in result
            if item.state in ACTIVE_STATES
            and (
                len(item.claim_ids) > 0
                or (include_unlinked_compute and item.kind == "compute")
            )
        ]

    def _sort_key(item: WorkActivity) -> tuple[int, float, str]:
        ts_dt = _parse_iso_utc(item.updated_at) or _parse_iso_utc(item.started_at)
        ts_val = ts_dt.timestamp() if ts_dt is not None else 0.0
        return (_STATE_SORT_RANK.get(item.state, 9), -ts_val, item.id)

    result.sort(key=_sort_key)
    return result


__all__ = [
    "ACTIVE_STATES",
    "AcpiraSessionLookup",
    "AcpiraSessionStatus",
    "attach_claims_to_active_session",
    "clear_active_session",
    "default_acpira_sessions_db_path",
    "has_active_local_runs",
    "list_active_work",
    "load_run_progress_for_activity",
    "lookup_acpira_session_statuses",
    "mark_active_session",
    "reconcile_archived_acpira_activities",
    "record_activity",
    "remove_activity",
    "run_progress_timed_out",
    "serialize_activity_with_progress",
    "unlink_activity_claim",
    "update_activity_state",
]
