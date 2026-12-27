from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_gc import ReferenceAwareSweeper
from lemmata_gc.cli import app
from typer.testing import CliRunner

pytestmark = pytest.mark.unit


def _track(path: Path) -> None:
    subprocess.run(["git", "add", "--", path.name], cwd=path.parent, check=True)
    subprocess.run(["git", "commit", "-qm", "save asset"], cwd=path.parent, check=True)


@pytest.mark.parametrize("subdir", [".", "workspace"])
def test_cli_cleanup_blocks_tracked_files_and_whole_directories(tmp_git_repo: Path, subdir: str):
    root = tmp_git_repo / subdir
    asset = root / "assets" / "fonts" / "example.txt"
    asset.parent.mkdir(parents=True)
    asset.write_text("original")
    _track(asset)
    (root / "alias").symlink_to(asset.parent)
    scratch = root / "scratch"
    scratch.mkdir()
    (scratch / "link").symlink_to(asset)
    (root / "other.txt").write_text("scratch")

    paths = [
        "assets",
        "assets/fonts/example.txt",
        "alias",
        "alias/example.txt",
        "scratch",
        "scratch/../assets",
        "other.txt",
    ]
    args = [*paths, "--workspace", str(root), "--json"]
    runner = CliRunner()
    result = runner.invoke(app, ["plan", *args])
    assert result.exit_code == 0, result.output
    plan = json.loads(result.stdout)
    assert [c["path"] for c in plan["eligible"]] == ["other.txt"]
    assert {c["path"] for c in plan["blocked"]} == set(paths[:-1])
    result = runner.invoke(app, ["apply", *args, "--token", plan["plan_token"]])
    assert result.exit_code == 0, result.output
    assert not (root / "other.txt").exists()
    assert (scratch / "link").is_symlink()
    assert asset.read_text() == "original"


def test_mcp_preserves_scratch_links_and_tracked_entries(tmp_git_repo: Path):
    root = tmp_git_repo / "workspace"
    folder = root / "assets" / "fonts"
    folder.mkdir(parents=True)
    (folder / "tracked.txt").write_text("font")
    _track(folder / "tracked.txt")
    (folder / "private.txt").write_text("outside")
    scratch = root / "scratch"
    nested = scratch / "nested"
    nested.mkdir(parents=True)
    (nested / "fonts").symlink_to(folder)
    (scratch / "direct").symlink_to(folder / "private.txt")
    (scratch / "dangling").symlink_to("missing")
    (scratch / "tracked.txt").write_text("keep")
    _track(scratch / "tracked.txt")
    (scratch / "junk.txt").write_text("junk")

    cleanup = build_workbench_mcp_server(root)._tool_manager._tools["safe_cleanup"].fn
    plan = cleanup(target_paths=["scratch", "scratch/nested/fonts/private.txt", "scratch/direct"])
    assert [c["path"] for c in plan["eligible"]] == ["scratch/junk.txt"]
    assert {c["path"] for c in plan["blocked"]} == {
        "scratch/dangling",
        "scratch/direct",
        "scratch/nested/fonts",
        "scratch/nested/fonts/private.txt",
        "scratch/tracked.txt",
    }
    (record,) = cleanup(action="execute", plan_token=plan["plan_token"])["trashed"]
    assert not (scratch / "junk.txt").exists()
    assert (scratch / "tracked.txt").read_text() == "keep"
    assert (folder / "private.txt").read_text() == "outside"
    assert (folder / "tracked.txt").read_text() == "font"
    assert (nested / "fonts").is_symlink()
    cleanup(action="restore", restore_trash_id=record["trash_id"])
    assert (scratch / "junk.txt").read_text() == "junk"


@pytest.mark.parametrize("change", ["ancestor", "leaf", "tracked"])
def test_mcp_refuses_stale_cleanup_before_any_move(tmp_git_repo: Path, change: str):
    root = tmp_git_repo
    (root / "first").write_text("first")
    folder = root / "scratch"
    folder.mkdir()
    target = folder / "second"
    target.write_text("second")
    cleanup = build_workbench_mcp_server(root)._tool_manager._tools["safe_cleanup"].fn
    plan = cleanup(target_paths=["first", "scratch"])
    if change == "tracked":
        _track(target)
    else:
        original = folder if change == "ancestor" else target
        original.rename(root / "saved")
        original.symlink_to(root / "saved")
    result = cleanup(action="execute", plan_token=plan["plan_token"])
    assert "error" in result
    assert (root / "first").read_text() == "first"
    assert target.read_text() == "second"
    assert cleanup(action="restore")["trash"] == []


@pytest.mark.parametrize("change", ["link", "tracked"])
def test_cleanup_rechecks_after_preflight(tmp_git_repo: Path, monkeypatch, change: str):
    root = tmp_git_repo
    scratch = root / "scratch"
    scratch.mkdir()
    target = scratch / "item"
    target.write_text("planned")
    saved = root / "saved"
    saved.mkdir()
    (saved / "item").write_text("outside")
    sweeper = ReferenceAwareSweeper(root)
    plan = sweeper.plan_cleanup([target])
    mkdir = Path.mkdir

    def prepare_slot(path, *args, **kwargs):
        mkdir(path, *args, **kwargs)
        if path.parent == sweeper.trash_dir:
            if change == "link":
                scratch.rename(root / "old")
                scratch.symlink_to(saved)
            else:
                _track(target)

    monkeypatch.setattr(Path, "mkdir", prepare_slot)
    with pytest.raises(ValueError):
        sweeper.execute_cleanup(plan, plan.plan_token)
    assert (saved / "item").read_text() == "outside"
    assert target.is_file()
    assert sweeper.list_trash() == []


def test_cleanup_treats_git_names_literally_and_protects_case_aliases(tmp_git_repo: Path):
    root = tmp_git_repo
    lower = root / "readme.md"
    if not lower.exists():
        lower.write_text("ordinary")
    (root / "R*.md").write_text("ordinary")
    plan = ReferenceAwareSweeper(root).plan_cleanup([lower, root / "R*.md"])
    expected = {"R*.md"}
    if not lower.samefile(root / "README.md"):
        expected.add("readme.md")
    assert {c.path for c in plan.eligible} == expected


def test_cleanup_restore_refuses_swapped_parent_and_keeps_record(tmp_path: Path):
    folder = tmp_path / "scratch"
    folder.mkdir()
    target = folder / "item"
    target.write_text("planned")
    sweeper = ReferenceAwareSweeper(tmp_path)
    plan = sweeper.plan_cleanup([target])
    (record,) = sweeper.execute_cleanup(plan, plan.plan_token)
    folder.rename(tmp_path / "original")
    folder.symlink_to(tmp_path / "original")
    with pytest.raises(ValueError):
        sweeper.restore_trash(record.trash_id, overwrite=True)
    assert not target.exists()
    assert Path(record.trash_path).read_text() == "planned"
    assert sweeper.list_trash() == [record]


def test_cleanup_moves_overlapping_directory_once_and_restores_it(tmp_path: Path):
    folder = tmp_path / "scratch"
    folder.mkdir()
    item = folder / "ordinary"
    item.write_text("scratch data")
    sweeper = ReferenceAwareSweeper(tmp_path)
    plan = sweeper.plan_cleanup([item, folder])
    assert plan.total_reclaim_bytes == len("scratch data")
    (record,) = sweeper.execute_cleanup(plan, plan.plan_token)
    assert not folder.exists()
    sweeper.restore_trash(record.trash_id)
    assert item.read_text() == "scratch data"
