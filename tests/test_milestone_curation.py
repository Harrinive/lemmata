"""Phase 3 tests for cross-host milestone curation (`lemmata curate`) and live unlinked compute."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from lemmata_cli.main import app as cli_app
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    CuratorConfig,
    LemmataConfig,
    RunCard,
    RunStatus,
    save_lemmata_config,
)
from lemmata_kg import (
    BackgroundKnowledgeCurator,
    list_active_work,
    run_debounced_curation_worker,
    trigger_async_curation,
    write_lab_note,
)
from lemmata_runs import LemmataRunStore
from typer.testing import CliRunner


@pytest.mark.unit
def test_trigger_async_curation_debounces_and_respects_config_flags(tmp_path: Path) -> None:
    # Uninitialized workspace -> skipped
    spawned: list[list[str]] = []
    assert (
        trigger_async_curation(
            tmp_path,
            reason="test",
            allow_in_tests=True,
            spawner=lambda cmd, cwd: spawned.append(cmd),
        )
        is False
    )
    assert spawned == []

    # Initialize workspace with trigger_on_milestones=True
    save_lemmata_config(
        LemmataConfig(curator=CuratorConfig(backend="claude_cli", debounce_seconds=0.1)),
        tmp_path / "lemmata" / "config.yaml",
    )
    ok = trigger_async_curation(
        tmp_path,
        reason="track_run_complete",
        allow_in_tests=True,
        spawner=lambda cmd, cwd: spawned.append(cmd),
    )
    assert ok is True
    assert len(spawned) == 1
    assert "curate" in spawned[0]
    assert "--wait-debounce" in spawned[0]
    debounce_file = tmp_path / ".lemmata" / "curator_debounce.json"
    assert debounce_file.is_file()
    assert json.loads(debounce_file.read_text(encoding="utf-8"))["reason"] == "track_run_complete"

    # backend == off -> skipped
    save_lemmata_config(
        LemmataConfig(curator=CuratorConfig(backend="off")),
        tmp_path / "lemmata" / "config.yaml",
    )
    assert (
        trigger_async_curation(
            tmp_path,
            reason="test_off",
            allow_in_tests=True,
            spawner=lambda cmd, cwd: spawned.append(cmd),
        )
        is False
    )
    assert len(spawned) == 1


@pytest.mark.unit
def test_debounced_curation_worker_and_cli_curate_command(tmp_path: Path) -> None:
    save_lemmata_config(
        LemmataConfig(curator=CuratorConfig(backend="acpira", debounce_seconds=0.01)),
        tmp_path / "lemmata" / "config.yaml",
    )
    write_lab_note(
        tmp_path,
        slug="sweep-01",
        title="Cutoff Convergence Sweep",
        body="Observed frequency gap $f_{01} = 4.82\\,\\text{GHz}$ converged at $N=60$.",
    )

    def factory(root: Path) -> BackgroundKnowledgeCurator:
        return BackgroundKnowledgeCurator(
            root,
            config=CuratorConfig(backend="acpira"),
            acpira_generate=lambda _s, _u, _m: json.dumps(
                {
                    "new_claims": [
                        {
                            "id": "CONV-01",
                            "kind": "numeric",
                            "title": "Fundamental transition converges to 4.82 GHz",
                            "summary": "Cutoff 60 converges the fundamental transition at 4.82 GHz.",
                            "statement": "Increasing cutoff to 60 stabilizes the fundamental transition.",
                            "artifacts": [{"file": "lemmata/notes/sweep-01.md"}],
                        }
                    ],
                    "update_claims": [],
                    "new_edges": [],
                }
            ),
        )

    report = run_debounced_curation_worker(
        tmp_path,
        wait_debounce=False,
        curator_factory=factory,
    )
    assert report is not None
    assert report.skipped is False
    assert report.created_claims == ["CONV-01"]

    # CLI `lemmata curate --json --backend off` exits 0 cleanly
    runner = CliRunner()
    res = runner.invoke(
        cli_app,
        ["curate", "--workspace", str(tmp_path), "--backend", "off", "--json"],
    )
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["skipped"] is True


@pytest.mark.unit
def test_unlinked_running_compute_surfaces_in_active_work_without_question_card(
    tmp_path: Path,
) -> None:
    save_lemmata_config(LemmataConfig(), tmp_path / "lemmata" / "config.yaml")
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-unlinked-1",
            name="drive_sweep",
            study="Drive Sweep",
            scientific_intent="Scan drive amplitude across resonance.",
            status=RunStatus.RUNNING,
            claim_ids=[],
        )
    )

    # Default list_active_work preserves claim-linked contract; include_unlinked_compute surfaces live runs
    assert list_active_work(tmp_path) == []
    items = list_active_work(tmp_path, include_unlinked_compute=True)
    assert [a.id for a in items] == ["run:run-unlinked-1"]
    assert items[0].kind == "compute"
    assert items[0].claim_ids == []

    # Knowledge Map RPC exposes the unlinked compute pulse directly
    graph = WorkbenchService(tmp_path).get_knowledge_graph()
    assert any(w["id"] == "run:run-unlinked-1" for w in graph["active_work"])


@pytest.mark.unit
def test_runtime_milestone_watcher_schedules_curation_mid_turn(tmp_path: Path) -> None:
    plugin_dir = str(Path(__file__).resolve().parent.parent / "plugins" / "lemmata")
    if plugin_dir not in sys.path:
        sys.path.insert(0, plugin_dir)
    import runtime as rt  # type: ignore[import-not-found]

    save_lemmata_config(
        LemmataConfig(curator=CuratorConfig(backend="acpira", debounce_seconds=0.05)),
        tmp_path / "lemmata" / "config.yaml",
    )

    scheduled_calls: list[tuple[Path, str | None]] = []

    class _FakeScheduler:
        def schedule(self, ws: Path | str, *, session_id: str | None = None, debounce_seconds: float | None = None) -> None:
            scheduled_calls.append((Path(ws).resolve(), session_id))

    watcher = rt._MilestoneCuratorWatcher(poll_interval=10.0, scheduler=_FakeScheduler())
    # Baseline poll establishes initial fingerprint without scheduling
    assert watcher.poll_once([tmp_path]) == []
    assert scheduled_calls == []

    # Writing a new Lab Note mid-turn triggers milestone scheduling immediately on next poll
    write_lab_note(tmp_path, slug="mid-turn-note", title="Mid-Turn Finding", body="Found threshold at 1.4 GHz.")
    assert watcher.poll_once([tmp_path]) == [tmp_path]
    assert len(scheduled_calls) == 1
    assert scheduled_calls[0][0] == tmp_path.resolve()

    # Subsequent poll with no changes does not re-schedule
    assert watcher.poll_once([tmp_path]) == []
    assert len(scheduled_calls) == 1
