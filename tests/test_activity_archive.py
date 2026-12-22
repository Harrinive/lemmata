"""Behavioral tests for Acpira session archive/trash reconciliation on Knowledge Map claims."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import pytest
from lemmata_core import (
    ClaimKind,
    ClaimNode,
    RunCard,
    RunStatus,
    WorkActivity,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    list_active_work,
    lookup_acpira_session_statuses,
    reconcile_archived_acpira_activities,
    record_activity,
    unlink_activity_claim,
)
from lemmata_kg.activity import default_acpira_sessions_db_path
from lemmata_runs import LemmataRunStore

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = REPO_ROOT / "plugins" / "lemmata"


def _load_runtime_module() -> Any:
    mod_name = "_lemmata_runtime_archive_test"
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(mod_name, WORKBENCH_DIR / "runtime.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _init_sessions_db(db_path: Path, *, wal: bool = False) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as conn:
        if wal:
            conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS session (
                id TEXT PRIMARY KEY NOT NULL,
                summary TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT 'file',
                file_size INTEGER,
                file_modified_ns INTEGER,
                trashed_at INTEGER,
                revision INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


def _upsert_session_row(
    db_path: Path,
    session_id: str,
    *,
    archived: bool = False,
    trashed_at: int | None = None,
    cwd: str | None = None,
) -> None:
    summary: dict[str, Any] = {"id": session_id, "archived": archived}
    if cwd is not None:
        summary["cwd"] = cwd
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO session (id, summary, trashed_at)
            VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                summary = excluded.summary,
                trashed_at = excluded.trashed_at
            """,
            (session_id, json.dumps(summary), trashed_at),
        )
        conn.commit()


def _seed_claims(workspace: Path, *claim_ids: str) -> None:
    eng = KnowledgeGraphEngine(workspace)
    for cid in claim_ids:
        eng.upsert_node(
            ClaimNode(id=cid, kind=ClaimKind.ANALYTIC, title=f"Claim {cid}"),
            actor="agent",
        )


def _read_ledger_dict(workspace: Path) -> dict[str, dict[str, Any]]:
    raw = json.loads((workspace / ".research" / "activity.json").read_text(encoding="utf-8"))
    return {entry["id"]: entry for entry in raw.get("activities", [])}


def _configure_runtime(
    rt: Any,
    monkeypatch: pytest.MonkeyPatch,
    *,
    posted: list[dict[str, Any]] | None = None,
) -> None:
    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(rt.plugin, "ui_open", lambda sid: True)
    monkeypatch.setattr(rt.plugin, "ui_composer", lambda text, **kwargs: True)
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        rt.plugin,
        "ui_post",
        (lambda msg: posted.append(msg)) if posted is not None else (lambda msg: None),
    )
    monkeypatch.setattr(rt.curator_scheduler, "schedule", lambda *args, **kwargs: None)
    with rt._pending_quotes_lock:
        rt._pending_quoted_claims.clear()
    with rt._tracked_workspaces_lock:
        rt._tracked_activity_workspaces.clear()


@pytest.mark.unit
def test_archive_running_and_waiting_sessions_marks_done_and_clears_active_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "acpira" / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()

    _upsert_session_row(db_path, "sess-run", archived=False, cwd=str(ws))
    _upsert_session_row(db_path, "sess-wait", archived=False, cwd=str(ws))
    _upsert_session_row(db_path, "sess-live", archived=False, cwd=str(ws))

    seed_items: tuple[tuple[str, Literal["running", "waiting_input"], str], ...] = (
        ("sess-run", "running", "C-01"),
        ("sess-wait", "waiting_input", "C-02"),
        ("sess-live", "running", "C-03"),
    )
    for sid, state, claim in seed_items:
        record_activity(
            ws,
            WorkActivity(
                id=sid,
                kind="agent",
                role="verify",
                state=state,
                claim_ids=[claim],
                title=f"Verify {claim}",
                source="acpira",
                session_id=sid,
            ),
        )

    assert {a.id for a in list_active_work(ws)} == {"sess-run", "sess-wait", "sess-live"}

    # Archive both running and waiting_input sessions in sessions.db
    _upsert_session_row(db_path, "sess-run", archived=True, cwd=str(ws))
    _upsert_session_row(db_path, "sess-wait", archived=True, cwd=str(ws))

    statuses = lookup_acpira_session_statuses({"sess-run", "sess-wait", "sess-live", "sess-missing"})
    assert statuses == {"sess-run": "archived", "sess-wait": "archived", "sess-live": "active"}

    # With reconcile_acpira=False, active list is untouched and disk is untouched
    unreconciled = list_active_work(ws, reconcile_acpira=False)
    assert {a.id for a in unreconciled} == {"sess-run", "sess-wait", "sess-live"}

    # Default list_active_work reconciles archived sessions to done and persists to disk
    active_after = list_active_work(ws)
    assert [a.id for a in active_after] == ["sess-live"]

    all_after = {a.id: a for a in list_active_work(ws, include_inactive=True)}
    assert all_after["sess-run"].state == "done"
    assert all_after["sess-run"].claim_ids == ["C-01"]
    assert all_after["sess-wait"].state == "done"
    assert all_after["sess-wait"].claim_ids == ["C-02"]
    assert all_after["sess-live"].state == "running"

    persisted = _read_ledger_dict(ws)
    assert persisted["sess-run"]["state"] == "done"
    assert persisted["sess-wait"]["state"] == "done"

    # Reconciling again is idempotent (no further changes)
    assert reconcile_archived_acpira_activities(ws) == []

    # Env var disabling DB returns None
    for off_val in ("", "none", "OFF"):
        monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", off_val)
        assert default_acpira_sessions_db_path() is None


@pytest.mark.unit
def test_multi_claim_session_archive_clears_all_linked_claims_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()
    _upsert_session_row(db_path, "sess-multi", archived=False, cwd=str(ws))
    record_activity(
        ws,
        WorkActivity(
            id="sess-multi",
            kind="agent",
            role="discuss",
            state="waiting_input",
            claim_ids=["C-01", "C-02", "C-03"],
            title="Discuss multiple claims",
            source="acpira",
            session_id="sess-multi",
        ),
    )

    assert list_active_work(ws)[0].claim_ids == ["C-01", "C-02", "C-03"]

    _upsert_session_row(db_path, "sess-multi", archived=True, cwd=str(ws))
    affected = reconcile_archived_acpira_activities(ws)
    assert affected == ["sess-multi"]
    assert list_active_work(ws) == []

    inactive = list_active_work(ws, include_inactive=True)
    assert len(inactive) == 1
    assert inactive[0].state == "done"
    assert inactive[0].claim_ids == ["C-01", "C-02", "C-03"]


@pytest.mark.unit
def test_reverify_after_archive_starts_and_links_new_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()
    _seed_claims(ws, "C-01")

    rt = _load_runtime_module()
    _configure_runtime(rt, monkeypatch)

    session_seq = iter(["sess-v1", "sess-v2"])
    monkeypatch.setattr(rt.plugin, "session_start", lambda **kwargs: next(session_seq))

    _upsert_session_row(db_path, "sess-v1", archived=False, cwd=str(ws))
    res1 = rt._handle_bridge_verify("Verify C-01", str(ws), "C-01")
    assert res1["session"] == "sess-v1"
    assert [a.id for a in list_active_work(ws)] == ["sess-v1"]

    # Archive sess-v1 -> card returns to normal
    _upsert_session_row(db_path, "sess-v1", archived=True, cwd=str(ws))
    assert list_active_work(ws) == []

    # Clicking Verify again starts and links sess-v2 while sess-v1 remains done
    _upsert_session_row(db_path, "sess-v2", archived=False, cwd=str(ws))
    res2 = rt._handle_bridge_verify("Verify C-01 again", str(ws), "C-01")
    assert res2["session"] == "sess-v2"

    active = list_active_work(ws)
    assert [a.id for a in active] == ["sess-v2"]
    assert active[0].state == "running"
    assert active[0].claim_ids == ["C-01"]

    all_items = {a.id: a for a in list_active_work(ws, include_inactive=True)}
    assert all_items["sess-v1"].state == "done"
    assert all_items["sess-v2"].state == "running"


@pytest.mark.unit
def test_quote_skips_archived_and_trashed_sessions_and_handles_all_archived(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()

    _upsert_session_row(db_path, "sess-arch-db", archived=True, cwd=str(ws))
    _upsert_session_row(db_path, "sess-live", archived=False, cwd=str(ws))

    rt = _load_runtime_module()
    _configure_runtime(rt, monkeypatch)

    composer_calls: list[dict[str, Any]] = []

    def _fake_ui_composer(text: str, session: str | None = None, replace: bool = False) -> bool:
        composer_calls.append({"text": text, "session": session, "replace": replace})
        return True

    monkeypatch.setattr(rt.plugin, "ui_composer", _fake_ui_composer)

    # First session is archived in DB, second has archived=True on object, third is trashed, fourth is live
    monkeypatch.setattr(
        rt.plugin,
        "session_list",
        lambda cwd=None: [
            {"id": "sess-arch-db", "cwd": str(ws)},
            {"id": "sess-arch-flag", "cwd": str(ws), "archived": True},
            {"id": "sess-trashed-flag", "cwd": str(ws), "trashedAt": 1700000000},
            {"id": "sess-live", "cwd": str(ws)},
        ],
    )
    assert rt._find_matching_session_id(str(ws)) == "sess-live"
    quote_res = rt._handle_bridge_quote("Check [C-01]", str(ws), claim_ids=["C-01"])
    assert quote_res == {"session": "sess-live"}
    assert composer_calls[-1]["session"] == "sess-live"
    with rt._pending_quotes_lock:
        assert "sess-live" in rt._pending_quoted_claims
        assert "sess-arch-db" not in rt._pending_quoted_claims

    # When every session is archived, matching returns None and no archived session gets pending quotes
    monkeypatch.setattr(
        rt.plugin,
        "session_list",
        lambda cwd=None: [
            {"id": "sess-arch-db", "cwd": str(ws)},
            {"id": "sess-arch-flag", "cwd": str(ws), "archived": True},
        ],
    )
    assert rt._find_matching_session_id(str(ws)) is None
    none_res = rt._handle_bridge_quote("Check [C-02]", str(ws), claim_ids=["C-02"])
    assert none_res == {"session": None}
    assert composer_calls[-1]["session"] is None


@pytest.mark.unit
def test_unarchive_quietly_keeps_card_normal_and_new_prompt_resumes_unless_unlinked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()
    _seed_claims(ws, "C-01", "C-02")

    rt = _load_runtime_module()
    _configure_runtime(rt, monkeypatch)

    # 1. Start session linked to C-01, archive it, then quietly unarchive it
    _upsert_session_row(db_path, "sess-resume", archived=False, cwd=str(ws))
    record_activity(
        ws,
        WorkActivity(
            id="sess-resume",
            kind="agent",
            role="verify",
            state="waiting_input",
            claim_ids=["C-01"],
            title="Verify C-01",
            source="acpira",
            session_id="sess-resume",
        ),
    )

    _upsert_session_row(db_path, "sess-resume", archived=True, cwd=str(ws))
    assert list_active_work(ws) == []

    # Quietly unarchive in SQLite -> card MUST stay normal (state remains done)
    _upsert_session_row(db_path, "sess-resume", archived=False, cwd=str(ws))
    assert list_active_work(ws) == []
    assert list_active_work(ws, include_inactive=True)[0].state == "done"

    # Sending a new prompt in the unarchived session resumes running on original C-01 link
    rt.on_prompt({"cwd": str(ws), "session": "sess-resume", "text": "Continue where we left off."})
    resumed = list_active_work(ws)
    assert len(resumed) == 1
    assert resumed[0].id == "sess-resume"
    assert resumed[0].state == "running"
    assert resumed[0].claim_ids == ["C-01"]

    # 2. Manually unlinking before archiving prevents reactivation on subsequent prompt
    _upsert_session_row(db_path, "sess-unlinked", archived=False, cwd=str(ws))
    record_activity(
        ws,
        WorkActivity(
            id="sess-unlinked",
            kind="agent",
            role="discuss",
            state="waiting_input",
            claim_ids=["C-02"],
            title="Discuss C-02",
            source="acpira",
            session_id="sess-unlinked",
        ),
    )
    assert unlink_activity_claim(ws, "sess-unlinked", "C-02") is True
    _upsert_session_row(db_path, "sess-unlinked", archived=True, cwd=str(ws))
    _upsert_session_row(db_path, "sess-unlinked", archived=False, cwd=str(ws))

    rt.on_prompt({"cwd": str(ws), "session": "sess-unlinked", "text": "Unrelated follow-up."})
    assert "sess-unlinked" not in {a.id for a in list_active_work(ws, include_inactive=True)}

    # Mentioning C-02 explicitly later DOES re-link
    rt.on_prompt({"cwd": str(ws), "session": "sess-unlinked", "text": "Let us revisit [C-02]."})
    relinked = {a.id: a for a in list_active_work(ws)}
    assert relinked["sess-unlinked"].claim_ids == ["C-02"]
    assert relinked["sess-unlinked"].state == "running"

    # 3. An existing entry with empty claim_ids must NOT be reactivated by on_prompt
    record_activity(
        ws,
        WorkActivity(
            id="sess-empty-claims",
            kind="agent",
            role="discuss",
            state="done",
            claim_ids=[],
            title="Empty claim link",
            source="acpira",
            session_id="sess-empty-claims",
        ),
    )
    rt.on_prompt({"cwd": str(ws), "session": "sess-empty-claims", "text": "Hello again."})
    assert _read_ledger_dict(ws)["sess-empty-claims"]["state"] == "done"


@pytest.mark.unit
def test_late_turn_ended_after_archive_does_not_resurrect_waiting_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()

    rt = _load_runtime_module()
    _configure_runtime(rt, monkeypatch)

    _upsert_session_row(db_path, "sess-late", archived=False, cwd=str(ws))
    record_activity(
        ws,
        WorkActivity(
            id="sess-late",
            kind="agent",
            role="verify",
            state="running",
            claim_ids=["C-01"],
            title="Verify C-01",
            source="acpira",
            session_id="sess-late",
        ),
    )
    with rt._pending_quotes_lock:
        rt._pending_quoted_claims["sess-late"] = (time.monotonic(), ["C-01"])

    # Archive while running, then late turn.ended arrives before any watcher/read ran
    _upsert_session_row(db_path, "sess-late", archived=True, cwd=str(ws))
    rt.on_turn_ended({"type": "turn.ended", "data": {"session": "sess-late", "cwd": str(ws)}})

    assert list_active_work(ws) == []
    persisted = _read_ledger_dict(ws)["sess-late"]
    assert persisted["state"] == "done"
    assert persisted["claim_ids"] == ["C-01"]
    with rt._pending_quotes_lock:
        assert "sess-late" not in rt._pending_quoted_claims

    # A second late turn.ended after already done still keeps state done
    rt.on_turn_ended({"type": "turn.ended", "data": {"session": "sess-late", "cwd": str(ws)}})
    assert _read_ledger_dict(ws)["sess-late"]["state"] == "done"


@pytest.mark.unit
def test_trashed_session_removes_activity_and_clears_pending_quotes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()

    rt = _load_runtime_module()
    posted: list[dict[str, Any]] = []
    _configure_runtime(rt, monkeypatch, posted=posted)

    _upsert_session_row(db_path, "sess-trash-1", archived=False, cwd=str(ws))
    _upsert_session_row(db_path, "sess-trash-2", archived=False, cwd=str(ws))
    for sid in ("sess-trash-1", "sess-trash-2"):
        record_activity(
            ws,
            WorkActivity(
                id=sid,
                kind="agent",
                role="discuss",
                state="running",
                claim_ids=["C-01"],
                title=f"Chat {sid}",
                source="acpira",
                session_id=sid,
            ),
        )
        with rt._pending_quotes_lock:
            rt._pending_quoted_claims[sid] = (time.monotonic(), ["C-01"])

    # Trash sess-trash-1 -> reconciled via runtime helper
    _upsert_session_row(db_path, "sess-trash-1", trashed_at=1735000000, cwd=str(ws))
    changed = rt._reconcile_workspace_activities(ws)
    assert changed == ["sess-trash-1"]
    assert "sess-trash-1" not in {a.id for a in list_active_work(ws, include_inactive=True)}
    with rt._pending_quotes_lock:
        assert "sess-trash-1" not in rt._pending_quoted_claims
    assert {"kind": "refresh", "source": "session.archived"} in posted

    # Trash sess-trash-2 -> late turn.ended removes activity and clears pending quotes
    _upsert_session_row(db_path, "sess-trash-2", trashed_at=1735000001, cwd=str(ws))
    rt.on_turn_ended({"type": "turn.ended", "data": {"session": "sess-trash-2", "cwd": str(ws)}})
    assert list_active_work(ws, include_inactive=True) == []
    with rt._pending_quotes_lock:
        assert "sess-trash-2" not in rt._pending_quoted_claims


@pytest.mark.unit
def test_non_acpira_and_unknown_sessions_are_never_touched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()

    # Unknown / synthetic Acpira ID (not in sessions.db)
    record_activity(
        ws,
        WorkActivity(
            id="sess-synthetic-unflushed",
            kind="agent",
            role="verify",
            state="running",
            claim_ids=["C-01"],
            title="Synthetic chat",
            source="acpira",
            session_id="sess-synthetic-unflushed",
        ),
    )
    # Loop worker activity
    record_activity(
        ws,
        WorkActivity(
            id="loop-worker-1",
            kind="agent",
            role="verify",
            state="running",
            claim_ids=["C-02"],
            title="Loop worker",
            source="loop",
        ),
    )
    # Slurm cluster job
    jobs_file = ws / ".research" / "cluster_jobs.json"
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "jobs": [
                    {
                        "job_id": "4242",
                        "cluster": "quest",
                        "name": "sweep",
                        "state": "running",
                        "claim_ids": ["C-03"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    # Local RunCard
    LemmataRunStore(ws).log_run(
        RunCard(
            run_id="run-local-1",
            name="local_run",
            status=RunStatus.RUNNING,
            claim_ids=["C-04"],
        )
    )

    assert reconcile_archived_acpira_activities(ws) == []
    active_ids = {a.id for a in list_active_work(ws)}
    assert active_ids == {
        "sess-synthetic-unflushed",
        "loop-worker-1",
        "slurm:quest:4242",
        "run:run-local-1",
    }

    # Even if sessions.db is missing or disabled, unknown Acpira items remain active
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(tmp_path / "does-not-exist.db"))
    assert reconcile_archived_acpira_activities(ws) == []
    assert "sess-synthetic-unflushed" in {a.id for a in list_active_work(ws)}


@pytest.mark.unit
def test_background_watcher_reconciles_sessions_db_updates_without_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path, wal=True)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws = tmp_path / "ws"
    ws.mkdir()

    rt = _load_runtime_module()
    posted: list[dict[str, Any]] = []
    _configure_runtime(rt, monkeypatch, posted=posted)

    _upsert_session_row(db_path, "sess-bg", archived=False, cwd=str(ws))
    record_activity(
        ws,
        WorkActivity(
            id="sess-bg",
            kind="agent",
            role="verify",
            state="waiting_input",
            claim_ids=["C-01"],
            title="Verify C-01",
            source="acpira",
            session_id="sess-bg",
            updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        ),
    )
    rt._remember_activity_workspace(ws)

    watcher = rt._SessionsDbArchiveWatcher(poll_interval=0.05)
    watcher.start()
    try:
        # Initial state remains active while unarchived
        time.sleep(0.12)
        assert _read_ledger_dict(ws)["sess-bg"]["state"] == "waiting_input"

        # Background sidebar archive updates sessions.db / -wal with NO Acpira event firing
        _upsert_session_row(db_path, "sess-bg", archived=True, cwd=str(ws))

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if _read_ledger_dict(ws)["sess-bg"]["state"] == "done":
                break
            time.sleep(0.03)

        assert _read_ledger_dict(ws)["sess-bg"]["state"] == "done"
        assert list_active_work(ws) == []
        assert {"kind": "refresh", "source": "session.archived"} in posted
    finally:
        watcher.stop(timeout=2.0)

    assert watcher._thread is None


@pytest.mark.unit
def test_session_events_rpcs_focus_and_engine_fallback_reconcile_archives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "sessions.db"
    _init_sessions_db(db_path)
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    ws_a = tmp_path / "ws_a"
    ws_b = tmp_path / "ws_b"
    ws_a.mkdir()
    ws_b.mkdir()

    rt = _load_runtime_module()
    _configure_runtime(rt, monkeypatch)

    # Track ws_a with an active session, then archive it and open a session in ws_b
    _upsert_session_row(db_path, "sess-a", archived=False, cwd=str(ws_a))
    record_activity(
        ws_a,
        WorkActivity(
            id="sess-a",
            kind="agent",
            role="verify",
            state="waiting_input",
            claim_ids=["C-A"],
            title="Verify C-A",
            source="acpira",
            session_id="sess-a",
        ),
    )
    rt._remember_activity_workspace(ws_a)

    _upsert_session_row(db_path, "sess-a", archived=True, cwd=str(ws_a))
    rt.on_session_event({"type": "session.opened", "data": {"session": "sess-b", "cwd": str(ws_b)}})
    assert _read_ledger_dict(ws_a)["sess-a"]["state"] == "done"

    # Engine session_get fallback reconciles an archived session not present in SQLite
    record_activity(
        ws_b,
        WorkActivity(
            id="sess-engine-only",
            kind="agent",
            role="discuss",
            state="running",
            claim_ids=["C-B"],
            title="Engine only chat",
            source="acpira",
            session_id="sess-engine-only",
        ),
    )
    monkeypatch.setattr(
        rt.plugin,
        "session_get",
        lambda sid, turns=0: {"id": sid, "archived": True} if sid == "sess-engine-only" else None,
    )
    act_resp = rt.rpc_activity_list({"cwd": str(ws_b)})
    assert act_resp["activities"] == []
    assert _read_ledger_dict(ws_b)["sess-engine-only"]["state"] == "done"

    # Focus and overview RPCs also reconcile cleanly
    _upsert_session_row(db_path, "sess-focus", archived=True, cwd=str(ws_b))
    record_activity(
        ws_b,
        WorkActivity(
            id="sess-focus",
            kind="agent",
            role="verify",
            state="waiting_input",
            claim_ids=["C-F"],
            title="Focus chat",
            source="acpira",
            session_id="sess-focus",
        ),
    )
    rt.plugin.set_cached_session_cwd("sess-focus", str(ws_b))
    rt._handle_bridge_focus("sess-focus")
    assert _read_ledger_dict(ws_b)["sess-focus"]["state"] == "done"

    _upsert_session_row(db_path, "sess-overview", archived=True, cwd=str(ws_b))
    record_activity(
        ws_b,
        WorkActivity(
            id="sess-overview",
            kind="agent",
            role="verify",
            state="waiting_input",
            claim_ids=["C-O"],
            title="Overview chat",
            source="acpira",
            session_id="sess-overview",
        ),
    )
    rt.rpc_overview({"cwd": str(ws_b)})
    assert _read_ledger_dict(ws_b)["sess-overview"]["state"] == "done"
