"""Unit tests for scripts/reset_demo_seed.py."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_reset_module() -> ModuleType:
    script_path = REPO_ROOT / "scripts" / "reset_demo_seed.py"
    spec = importlib.util.spec_from_file_location("reset_demo_seed", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_fake_demo(tmp_path: Path) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    (repo / "templates").mkdir(parents=True)
    (repo / "hooks").mkdir(parents=True)
    (repo / "templates" / "AGENTS.md").write_text("# Fresh AGENTS\n", encoding="utf-8")
    (repo / "templates" / "BACKTRACKS.md").write_text("# Clean BACKTRACKS\n", encoding="utf-8")
    (repo / "hooks" / "track_run.py").write_text(
        "#!/usr/bin/env python3\nprint('ok')\n", encoding="utf-8"
    )

    demo = repo / "evals" / "sample-run"
    (demo / "knowledge" / "claims").mkdir(parents=True)
    (demo / "scripts").mkdir(parents=True)
    (demo / "runs").mkdir(parents=True)
    (demo / "figs").mkdir(parents=True)
    (demo / "figs" / "old.png").write_bytes(b"png")
    (demo / ".lemmata" / "views").mkdir(parents=True)
    (demo / ".research" / "progress").mkdir(parents=True)

    (demo / "knowledge" / "claims" / "Q-01.md").write_text(
        "---\nid: Q-01\nkind: question\ntitle: Seed\nstatus: proposed\nedges: []\n---\nSeed body.\n",
        encoding="utf-8",
    )
    (demo / "knowledge" / "claims" / "C-01.md").write_text("derived\n", encoding="utf-8")
    (demo / "knowledge" / "BACKTRACKS.md").write_text("dirty backtrack\n", encoding="utf-8")
    (demo / "scripts" / "stage1.py").write_text("x = 1\n", encoding="utf-8")
    (demo / "runs" / "fig1.png").write_bytes(b"png")
    (demo / ".lemmata" / "views" / "v1.yaml").write_text("kind: curve\n", encoding="utf-8")
    (demo / ".research" / "progress" / "run-1.json").write_text("{}\n", encoding="utf-8")
    genesis = json.dumps({"seq": 1, "action": "upsert_node", "payload": {"claim_id": "Q-01"}})
    second = json.dumps({"seq": 2, "action": "upsert_node", "payload": {"claim_id": "C-01"}})
    (demo / ".research" / "events.jsonl").write_text(f"{genesis}\n{second}\n", encoding="utf-8")
    return repo, demo


@pytest.mark.unit
def test_reset_demo_workspace_dry_run_and_apply(tmp_path: Path) -> None:
    mod = _load_reset_module()
    repo, demo = _make_fake_demo(tmp_path)

    dry = mod.reset_demo_workspace(demo, repo_root=repo, dry_run=True)
    assert dry["dry_run"] is True
    assert set(dry["removed_dirs"]) == {"scripts", "runs", "figs", ".lemmata", ".research"}
    assert dry["removed_claims"] == ["C-01.md"]
    assert (demo / "scripts" / "stage1.py").exists()
    assert (demo / "figs" / "old.png").is_file()

    applied = mod.reset_demo_workspace(demo, repo_root=repo, dry_run=False)
    assert applied["dry_run"] is False
    assert applied["preserved_genesis_event"] is True
    assert not (demo / "scripts").exists()
    assert not (demo / "runs").exists()
    assert not (demo / "figs").exists()
    assert not (demo / ".lemmata").exists()
    assert not (demo / "knowledge" / "claims" / "C-01.md").exists()
    assert (demo / "knowledge" / "claims" / "Q-01.md").is_file()
    assert (demo / "knowledge" / "BACKTRACKS.md").read_text(
        encoding="utf-8"
    ) == "# Clean BACKTRACKS\n"
    assert (demo / "AGENTS.md").read_text(encoding="utf-8") == "# Fresh AGENTS\n"
    assert (demo / "hooks" / "track_run.py").is_file()

    events = (demo / ".research" / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(events) == 1
    assert json.loads(events[0])["seq"] == 1
    assert list((demo / ".research").iterdir()) == [demo / ".research" / "events.jsonl"]


@pytest.mark.unit
def test_reset_demo_workspace_rebuilds_genesis_when_events_missing(tmp_path: Path) -> None:
    mod = _load_reset_module()
    repo, demo = _make_fake_demo(tmp_path)
    (demo / ".research" / "events.jsonl").unlink()

    applied = mod.reset_demo_workspace(demo, repo_root=repo, dry_run=False)
    assert applied["preserved_genesis_event"] is False
    events = (demo / ".research" / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(events) == 1
    assert json.loads(events[0])["seq"] == 1
    assert list((demo / ".research").iterdir()) == [demo / ".research" / "events.jsonl"]


@pytest.mark.unit
def test_default_run_starts_from_the_question_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_reset_module()
    run = tmp_path / "transmon-readout-run"
    monkeypatch.setattr(mod, "DEFAULT_RUN", run)
    assert mod.main(["--dry-run"]) == 0
    assert not run.exists()
    assert mod.main([]) == 0
    assert [p.name for p in (run / "knowledge/claims").iterdir()] == ["Q-01.md"]
    assert not (run / "runs").exists()
    assert not (run / "scripts").exists()
    assert (run / "conventions.yaml").read_bytes() == (
        mod.TRANSMON_DIR / "demo/conventions.yaml"
    ).read_bytes()


@pytest.mark.unit
@pytest.mark.parametrize("folder", ["demo", "benchmark/reference"])
def test_reset_preserves_completed_research(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str
) -> None:
    mod = _load_reset_module()
    repo, demo = _make_fake_demo(tmp_path)
    topic = repo / "demos-and-benchmarks/transmon-readout"
    monkeypatch.setattr(mod, "TRANSMON_DIR", topic)
    target = topic / folder
    target.parent.mkdir(parents=True)
    demo.rename(target)
    with pytest.raises(ValueError, match="working copy"):
        mod.reset_demo_workspace(target, repo_root=repo)
    assert (target / "scripts/stage1.py").exists()
