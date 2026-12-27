"""Tracked attempts can run in a PID namespace distinct from the workbench."""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import RunCard, RunProgress, RunStatus
from lemmata_kg.activity import has_active_local_runs, list_active_work
from lemmata_runs import LemmataRunStore


@pytest.mark.unit
@pytest.mark.parametrize("sidecar", [True, False], ids=["sidecar", "embedded"])
@pytest.mark.parametrize(
    ("age_minutes", "pid", "host", "active"),
    [
        (31, 24, None, False),  # unrelated local process with the same PID
        (1, 25, None, True),  # sandbox PID absent on the host
        (1, 25, "cluster", True),
        (None, 25, "cluster", True),
        (None, 24, None, True),
        (None, 25, None, False),
        (31, None, None, True),  # manually logged run without a heartbeat
    ],
)
def test_study_and_map_agree_on_run_liveness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sidecar: bool,
    age_minutes: int | None,
    pid: int | None,
    host: str | None,
    active: bool,
) -> None:
    def probe(local_pid: int, signal: int) -> None:
        assert signal == 0
        if local_pid != 24:
            raise ProcessLookupError

    monkeypatch.setattr(os, "kill", probe)
    now = datetime.now(UTC)
    started = (now - timedelta(hours=4)).isoformat()
    progress = RunProgress(
        pid=pid,
        started_at=started,
        updated_at=(now - timedelta(minutes=age_minutes)).isoformat() if age_minutes else None,
        elapsed_seconds=12.5,
    )
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="attempt",
            name="sweep",
            status=RunStatus.RUNNING,
            claim_ids=["C-01"],
            tags=["track_run_wrapper"] if pid else [],
            host=host,
            started_at=started,
            progress=None if sidecar else progress,
        )
    )
    if sidecar:
        path = tmp_path / ".research" / "progress" / "attempt.json"
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps({"run_id": "attempt", **progress.model_dump()}), encoding="utf-8")

    service = WorkbenchService(tmp_path)
    poll = service.get_studies_progress()
    assert poll["has_active_runs"] is active
    assert has_active_local_runs(tmp_path) is active
    assert [item.id for item in list_active_work(tmp_path)] == (["run:attempt"] if active else [])
    if not active:
        detail = service.get_study_detail(next(iter(poll["studies"])), include_thumbnails=False)
        assert detail is not None
        run = detail["runs"][0]
        assert (run["status"], run["runtime_seconds"]) == ("crashed", 12.5)
        stored = store.get_run("attempt")
        assert stored is not None and stored.status == RunStatus.RUNNING
