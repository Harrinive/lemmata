"""Unit tests for pure-stdlib Antigravity lifecycle hooks (`plugins/lemmata/agy_hooks.py`)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest
from lemmata_cli.scaffolder import init_physics_project

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_agy_hooks() -> ModuleType:
    path = REPO_ROOT / "plugins" / "lemmata" / "agy_hooks.py"
    spec = importlib.util.spec_from_file_location("lemmata_agy_hooks", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.unit
def test_init_physics_project_creates_notes_dir(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    init_physics_project(proj)
    assert (proj / "lemmata" / "notes").is_dir()


@pytest.mark.unit
def test_agy_hooks_post_tool_triggers_async_curate_only_on_notes_and_backtracks(
    tmp_path: Path,
) -> None:
    mod = _load_agy_hooks()
    proj = tmp_path / "ws"
    init_physics_project(proj)

    with patch.object(mod, "_spawn_async_curate", return_value=True) as mock_spawn:
        # Unrelated script edit must NOT trigger curation.
        assert mod.handle_post_tool(
            {
                "cwd": str(proj),
                "toolCall": {"name": "write_file", "args": {"Path": str(proj / "scratch/run.py")}},
            }
        ) == {}
        mock_spawn.assert_not_called()

        # Lab Note write triggers detached async curation.
        assert mod.handle_post_tool(
            {
                "cwd": str(proj),
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": str(proj / "lemmata/notes/stage1.md")},
                },
            }
        ) == {}
        mock_spawn.assert_called_once_with(proj.resolve())

        # BACKTRACKS.md edit also triggers curation.
        assert mod.handle_post_tool(
            {
                "cwd": str(proj),
                "toolCall": {
                    "name": "edit_file",
                    "args": {"Path": str(proj / "lemmata/BACKTRACKS.md")},
                },
            }
        ) == {}
        assert mock_spawn.call_count == 2


@pytest.mark.unit
def test_agy_hooks_pre_invocation_milestone_nudges_and_debounce(tmp_path: Path) -> None:
    mod = _load_agy_hooks()
    proj = tmp_path / "ws"
    init_physics_project(proj)

    # Short turns stay silent.
    assert mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c1", "invocationNum": 5}) == {}

    # Uninitialized directories stay silent.
    bare = tmp_path / "bare"
    bare.mkdir()
    assert mod.handle_pre_invocation({"cwd": str(bare), "conversationId": "c1", "invocationNum": 30}) == {}

    # Bucket 18 fires once when notes & runs are empty.
    r1 = mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c1", "invocationNum": 18})
    assert "injectSteps" in r1
    assert "lemmata/notes/" in r1["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "call_mcp_tool" in r1["injectSteps"][0]["systemMessage"]["systemMessage"]

    # Same bucket does not fire again.
    assert mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c1", "invocationNum": 25}) == {}

    # Bucket 48 mentions detected root progress.md.
    (proj / "progress.md").write_text("# ad-hoc\n", encoding="utf-8")
    r2 = mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c1", "invocationNum": 48})
    assert "Detected root `progress.md`" in r2["injectSteps"][0]["systemMessage"]["systemMessage"]

    # Once a real Lab Note exists, bucket 48 stays silent for a fresh conversation.
    (proj / "lemmata" / "notes" / "s1.md").write_text("# Real note\n", encoding="utf-8")
    assert mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c2", "invocationNum": 50}) == {}


@pytest.mark.unit
def test_agy_structured_json_command_honors_medium_effort(tmp_path: Path) -> None:
    from lemmata_core.agent_runner import build_structured_json_command

    schema_path = tmp_path / "schema.json"
    schema_path.write_text("{}", encoding="utf-8")
    cmd = build_structured_json_command(
        "agy",
        prompt="hello",
        schema_path=schema_path,
        model="gemini-4-neon-high",
        effort="medium",
        timeout_s=235.0,
    )
    assert "gemini-4-neon-medium" in cmd
    assert "--disable-slash-commands" in cmd
    assert "235s" in cmd
