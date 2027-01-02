from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from lemmata_cli.client_config import register_mcp_client
from lemmata_cli.plugins_installer import install_antigravity_plugin
from lemmata_cli.scaffolder import init_physics_project

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_SCRIPT = REPO_ROOT / "plugins" / "lemmata" / "agy_hooks.py"


def _load_agy_hooks() -> ModuleType:
    spec = importlib.util.spec_from_file_location("lemmata_agy_hooks", HOOK_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_hook_cli(
    mode: str,
    payload: str | dict[str, object],
    *,
    env: dict[str, str],
) -> tuple[int, dict[str, object]]:
    stdin_text = payload if isinstance(payload, str) else json.dumps(payload)
    proc = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT), mode],
        input=stdin_text,
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout)


def _wait_for_lines(marker: Path, expected: int, timeout_s: float = 5.0) -> list[dict[str, object]]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if marker.is_file():
            lines = [ln for ln in marker.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if len(lines) >= expected:
                return [json.loads(ln) for ln in lines]
        time.sleep(0.05)
    if not marker.is_file():
        return []
    return [json.loads(ln) for ln in marker.read_text(encoding="utf-8").splitlines() if ln.strip()]


@pytest.mark.unit
def test_init_physics_project_creates_notes_dir(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    init_physics_project(proj)
    assert (proj / "lemmata" / "notes").is_dir()


@pytest.mark.unit
def test_agy_hooks_post_tool_cli_filters_triggers_errors_and_env_precedence(
    tmp_path: Path,
) -> None:
    proj = tmp_path / "ws_active"
    other = tmp_path / "ws_foreign"
    init_physics_project(proj)
    init_physics_project(other)

    marker = tmp_path / "invocations.jsonl"
    bin_dir = tmp_path / "fake_bin"
    bin_dir.mkdir()
    fake_cli = bin_dir / "lemmata"
    fake_cli.write_text(
        "#!/bin/sh\n"
        f'exec "{sys.executable}" -c '
        '"import json, os, sys; '
        f"open({str(marker)!r}, 'a', encoding='utf-8').write("
        "json.dumps({'argv': sys.argv[1:], 'LEMMATA_ROOT': os.environ.get('LEMMATA_ROOT'), "
        "'LEMMATA_PROJECT_ROOT': os.environ.get('LEMMATA_PROJECT_ROOT')}) + '\\n')\" \"$@\"\n",
        encoding="utf-8",
    )
    fake_cli.chmod(fake_cli.stat().st_mode | stat.S_IXUSR)

    env = dict(os.environ)
    env["LEMMATA_VENV_BIN"] = str(bin_dir)
    env["LEMMATA_ROOT"] = str(other)
    env.pop("LEMMATA_CURATOR_ACTIVE", None)
    env.pop("LEMMATA_PRESENTER_ACTIVE", None)

    rc, out = _run_hook_cli(
        "post-tool",
        {
            "cwd": str(proj),
            "toolCall": {"name": "write_file", "args": {"Path": str(proj / "scratch/run.py")}},
        },
        env=env,
    )
    assert rc == 0 and out == {}

    rc, out = _run_hook_cli(
        "post-tool",
        {
            "cwd": str(proj),
            "error": "permission denied",
            "toolCall": {"name": "write_file", "args": {"Path": str(proj / "lemmata/notes/fail.md")}},
        },
        env=env,
    )
    assert rc == 0 and out == {}

    nested_env = dict(env, LEMMATA_CURATOR_ACTIVE="1")
    rc, out = _run_hook_cli(
        "post-tool",
        {
            "cwd": str(proj),
            "toolCall": {"name": "write_file", "args": {"Path": str(proj / "lemmata/notes/nested.md")}},
        },
        env=nested_env,
    )
    assert rc == 0 and out == {}

    rc, out = _run_hook_cli("post-tool", "{invalid json", env=env)
    assert rc == 0 and out == {}

    rc, out = _run_hook_cli(
        "post-tool",
        {
            "cwd": str(proj),
            "toolCall": {
                "name": "write_to_file",
                "args": {"TargetFile": str(proj / "lemmata/notes/stage1.md")},
            },
        },
        env=env,
    )
    assert rc == 0 and out == {}

    rc, out = _run_hook_cli(
        "post-tool",
        {
            "cwd": str(proj),
            "toolCall": {
                "name": "replace_file_content",
                "args": {"TargetFile": str(proj / "lemmata/BACKTRACKS.md")},
            },
        },
        env=env,
    )
    assert rc == 0 and out == {}

    records = _wait_for_lines(marker, expected=2)
    assert len(records) == 2
    for rec in records:
        assert rec["argv"] == ["curate", "--async", "-w", str(proj.resolve())]
        assert rec["LEMMATA_PROJECT_ROOT"] == str(proj.resolve())
        assert rec["LEMMATA_ROOT"] == str(other)


@pytest.mark.unit
def test_agy_hooks_pre_invocation_milestone_nudges_and_isolation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LEMMATA_CURATOR_ACTIVE", raising=False)
    monkeypatch.delenv("LEMMATA_PRESENTER_ACTIVE", raising=False)
    mod = _load_agy_hooks()
    proj = tmp_path / "ws"
    init_physics_project(proj)
    art_dir = tmp_path / "artifacts_c1"

    assert mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c1", "invocationNum": 5}) == {}

    bare = tmp_path / "bare"
    bare.mkdir()
    assert mod.handle_pre_invocation({"cwd": str(bare), "conversationId": "c1", "invocationNum": 30}) == {}

    r1 = mod.handle_pre_invocation(
        {
            "cwd": str(proj),
            "conversationId": "c1",
            "artifactDirectoryPath": str(art_dir),
            "invocationNum": 18,
        }
    )
    assert "injectSteps" in r1
    msg1 = r1["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "lemmata/notes/" in msg1
    assert "call_mcp_tool" not in msg1
    assert (art_dir / "scratch" / "lemmata_hook_state.json").is_file()

    assert (
        mod.handle_pre_invocation(
            {
                "cwd": str(proj),
                "conversationId": "c1",
                "artifactDirectoryPath": str(art_dir),
                "invocationNum": 25,
            }
        )
        == {}
    )

    (proj / "progress.md").write_text("# ad-hoc\n", encoding="utf-8")
    r2 = mod.handle_pre_invocation(
        {
            "cwd": str(proj),
            "conversationId": "c1",
            "artifactDirectoryPath": str(art_dir),
            "invocationNum": 48,
        }
    )
    assert "Detected root `progress.md`" in r2["injectSteps"][0]["systemMessage"]["systemMessage"]

    r_jump = mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c_jump", "invocationNum": 48})
    assert "injectSteps" in r_jump
    assert mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c_jump", "invocationNum": 49}) == {}

    monkeypatch.setenv("LEMMATA_PRESENTER_ACTIVE", "1")
    assert mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c_pres", "invocationNum": 48}) == {}
    monkeypatch.delenv("LEMMATA_PRESENTER_ACTIVE")

    nested_note = proj / "lemmata" / "notes" / "phase1" / "s1.md"
    nested_note.parent.mkdir(parents=True, exist_ok=True)
    nested_note.write_text("# Nested note\n", encoding="utf-8")
    assert mod.handle_pre_invocation({"cwd": str(proj), "conversationId": "c2", "invocationNum": 50}) == {}


@pytest.mark.unit
def test_install_antigravity_plugin_and_client_registration(tmp_path: Path) -> None:
    plugin_root = install_antigravity_plugin(
        tmp_path / "plugins",
        plugins_dir=REPO_ROOT / "plugins",
        venv_bin=tmp_path / "venv" / "bin",
        mcp_command="/usr/local/bin/lemmata-mcp",
        include_mcp_config=True,
    )
    assert (plugin_root / "plugin.json").is_file()
    manifest = json.loads((plugin_root / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "lemmata"
    assert isinstance(manifest.get("version"), str) and manifest["version"]
    assert (plugin_root / "hooks.json").is_file()
    assert (plugin_root / "agy_hooks.py").is_file()
    assert (plugin_root / "rules" / "AGENTS.md").is_file()
    assert (plugin_root / "skills" / "lemmata" / "SKILL.md").is_file()
    assert (plugin_root / "mcp_config.json").is_file()
    assert (plugin_root / "workspace_bin.json").is_file()

    home = tmp_path / "home"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    (fake_bin / "lemmata-mcp").write_text("#!/bin/sh\n", encoding="utf-8")
    res = register_mcp_client(
        "antigravity",
        scope="user",
        home_dir=home,
        lemmata_root=REPO_ROOT,
        venv_bin=fake_bin,
        which_fn=lambda _n: None,
        antigravity_config_env="",
    )
    assert res.status == "configured"
    installed_plugin = home / ".gemini" / "config" / "plugins" / "lemmata"
    assert (installed_plugin / "hooks.json").is_file()
    assert (installed_plugin / "agy_hooks.py").is_file()
    assert not (installed_plugin / "mcp_config.json").exists()


@pytest.mark.unit
def test_agy_structured_json_command_contracts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lemmata_core.agent_runner import build_structured_json_command

    monkeypatch.delenv("LEMMATA_AGY_MODEL", raising=False)
    schema_path = tmp_path / "schema.json"
    schema_path.write_text("{}", encoding="utf-8")

    default_cmd = build_structured_json_command(
        "agy",
        prompt="hello",
        schema_path=schema_path,
        model=None,
        effort="medium",
        timeout_s=235.0,
    )
    assert default_cmd[0] == "agy"
    assert default_cmd[1] == "-p=hello"
    assert default_cmd[default_cmd.index("--model") + 1] == "gemini-4-neon-medium"
    assert "--disable-slash-commands" in default_cmd
    assert "--sandbox" in default_cmd
    assert "--dangerously-skip-permissions" not in default_cmd
    assert "235s" in default_cmd

    explicit_cmd = build_structured_json_command(
        "agy",
        prompt="--model collision check",
        schema_path=schema_path,
        model="gemini-4-neon-high",
        effort="medium",
    )
    assert explicit_cmd[1] == "-p=--model collision check"
    assert explicit_cmd[explicit_cmd.index("--model") + 1] == "gemini-4-neon-high"
    assert "--effort" not in explicit_cmd

    orch_cmd = build_structured_json_command(
        "agy",
        prompt="hello",
        schema_path=schema_path,
        model="gemini-pro-orchestrator",
        effort="medium",
    )
    assert "--effort" not in orch_cmd

    monkeypatch.setenv("LEMMATA_AGY_MODEL", "gemini-4-carbon-high")
    env_cmd = build_structured_json_command(
        "agy",
        prompt="hello",
        schema_path=schema_path,
        model=None,
        effort="medium",
    )
    assert env_cmd[env_cmd.index("--model") + 1] == "gemini-4-carbon-high"

    with pytest.raises(ValueError, match="schema_path"):
        build_structured_json_command("agy", prompt="hello")

    with pytest.raises(ValueError, match="prompt"):
        build_structured_json_command("agy", prompt="", schema_path=schema_path)


@pytest.mark.unit
def test_agy_hooks_segment_reset_wall_clock_has_runs_and_split_brain(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LEMMATA_CURATOR_ACTIVE", raising=False)
    monkeypatch.delenv("LEMMATA_PRESENTER_ACTIVE", raising=False)
    mod = _load_agy_hooks()

    proj = tmp_path / "ws_seg"
    init_physics_project(proj)
    art_dir = tmp_path / "art_seg"
    (proj / "lemmata" / "runs.jsonl").write_text('{"run_id":"r1"}\n', encoding="utf-8")

    # Simulate segment resets after system_message wakeups: 1..9, 1..6, 1..3 => total 18
    fired_msg = ""
    for seg in (range(1, 10), range(1, 7), range(1, 4)):
        for inv in seg:
            res = mod.handle_pre_invocation(
                {
                    "cwd": str(proj),
                    "conversationId": "c_seg",
                    "artifactDirectoryPath": str(art_dir),
                    "invocationNum": inv,
                }
            )
            if res:
                fired_msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
    # has_runs=True must NOT suppress bucket 18 Lab Note nudging
    assert "lemmata/notes/" in fired_msg

    # Split-brain root notes/ and BACKTRACKS.md are surfaced in the milestone nudge
    proj2 = tmp_path / "ws_split"
    init_physics_project(proj2)
    (proj2 / "notes").mkdir()
    (proj2 / "notes" / "stage2.md").write_text("# Stage 2\n", encoding="utf-8")
    (proj2 / "BACKTRACKS.md").write_text("# Root backtracks\n", encoding="utf-8")
    res_split = mod.handle_pre_invocation(
        {
            "cwd": str(proj2),
            "conversationId": "c_split",
            "invocationNum": 18,
        }
    )
    msg_split = res_split["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "root notes outside `lemmata/notes/`" in msg_split
    assert "root `BACKTRACKS.md`" in msg_split

    # Wall-clock fallback triggers bucket 18 at >= 900s and bucket 48 at >= 1800s
    proj3 = tmp_path / "ws_clock"
    init_physics_project(proj3)
    art3 = tmp_path / "art_clock"
    monkeypatch.setattr(mod.time, "time", lambda: 1000.0)
    assert (
        mod.handle_pre_invocation(
            {
                "cwd": str(proj3),
                "conversationId": "c_clk",
                "artifactDirectoryPath": str(art3),
                "invocationNum": 1,
            }
        )
        == {}
    )
    monkeypatch.setattr(mod.time, "time", lambda: 1905.0)
    clk18 = mod.handle_pre_invocation(
        {
            "cwd": str(proj3),
            "conversationId": "c_clk",
            "artifactDirectoryPath": str(art3),
            "invocationNum": 1,
        }
    )
    assert "injectSteps" in clk18
    monkeypatch.setattr(mod.time, "time", lambda: 2805.0)
    clk48 = mod.handle_pre_invocation(
        {
            "cwd": str(proj3),
            "conversationId": "c_clk",
            "artifactDirectoryPath": str(art3),
            "invocationNum": 1,
        }
    )
    assert "injectSteps" in clk48


@pytest.mark.unit
def test_agy_hooks_idle_pause_legacy_state_and_stream_json_dedup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lemmata_core import parse_agent_stream_json

    monkeypatch.delenv("LEMMATA_CURATOR_ACTIVE", raising=False)
    monkeypatch.delenv("LEMMATA_PRESENTER_ACTIVE", raising=False)
    mod = _load_agy_hooks()

    # 1. Idle pause > 1800s between turn 1 and turn 2 fires bucket 18 first (does not burn 48 too)
    proj = tmp_path / "ws_idle"
    init_physics_project(proj)
    # 0-byte or hidden files in lemmata/notes/ must NOT suppress milestone nudges
    (proj / "lemmata" / "notes" / "empty.md").write_text("", encoding="utf-8")
    (proj / "lemmata" / "notes" / ".hidden.md").write_text("# Hidden\n", encoding="utf-8")
    art = tmp_path / "art_idle"
    monkeypatch.setattr(mod.time, "time", lambda: 1000.0)
    assert mod.handle_pre_invocation(
        {"cwd": str(proj), "conversationId": "c_idle", "artifactDirectoryPath": str(art), "invocationNum": 1}
    ) == {}
    monkeypatch.setattr(mod.time, "time", lambda: 4000.0)
    first_nudge = mod.handle_pre_invocation(
        {"cwd": str(proj), "conversationId": "c_idle", "artifactDirectoryPath": str(art), "invocationNum": 2}
    )
    assert "injectSteps" in first_nudge
    # Next turn can still fire bucket 48 instead of having both buckets burned simultaneously
    second_nudge = mod.handle_pre_invocation(
        {"cwd": str(proj), "conversationId": "c_idle", "artifactDirectoryPath": str(art), "invocationNum": 3}
    )
    assert "injectSteps" in second_nudge

    # 2. Legacy list[int] state file migrates cleanly without losing fired buckets
    state_file = art / "scratch" / "lemmata_hook_state.json"
    state_file.write_text(json.dumps({"c_legacy": [18]}), encoding="utf-8")
    monkeypatch.setattr(mod.time, "time", lambda: 5000.0)
    assert mod.handle_pre_invocation(
        {"cwd": str(proj), "conversationId": "c_legacy", "artifactDirectoryPath": str(art), "invocationNum": 18}
    ) == {}

    # 3. parse_agent_stream_json prefers authoritative event=result and dedups step_update by step_index
    stream = "\n".join(
        [
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {
                        "step_index": 1,
                        "step_type": "planner_response",
                        "state": "RUNNING",
                        "text": "Inspecting plot...",
                    },
                }
            ),
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {
                        "step_index": 1,
                        "step_type": "planner_response",
                        "state": "DONE",
                        "text": "Inspecting plot...",
                    },
                }
            ),
            json.dumps(
                {
                    "event": "result",
                    "result": {"status": "SUCCESS", "response": "Polished 2 figures cleanly."},
                }
            ),
        ]
    )
    text, _ = parse_agent_stream_json(stream)
    assert text == "Polished 2 figures cleanly."

    # Without event=result, step_update snapshots deduplicate in-place by step_index
    step_only = "\n".join(stream.splitlines()[:2])
    text_step_only, _ = parse_agent_stream_json(step_only)
    assert text_step_only == "Inspecting plot..."

    # Top-level response fallback when result dict omits response
    top_resp = json.dumps({"event": "result", "result": {"status": "SUCCESS"}, "response": "Top-level."})
    assert parse_agent_stream_json(top_resp)[0] == "Top-level."


@pytest.mark.unit
def test_agy_hooks_late_checkpoint_nonblocking_lock_and_worker_log(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import fcntl

    monkeypatch.delenv("LEMMATA_CURATOR_ACTIVE", raising=False)
    monkeypatch.delenv("LEMMATA_PRESENTER_ACTIVE", raising=False)
    mod = _load_agy_hooks()

    # 1. Late checkpoint fires once at elapsed >= 1800s when has_notes=True and includes split-brain extras
    proj = tmp_path / "ws_late"
    init_physics_project(proj)
    (proj / "lemmata" / "notes" / "stage1.md").write_text("# Stage 1\n", encoding="utf-8")
    (proj / "progress.md").write_text("# root stray\n", encoding="utf-8")
    art = tmp_path / "art_late"
    monkeypatch.setattr(mod.time, "time", lambda: 1000.0)
    assert mod.handle_pre_invocation(
        {"cwd": str(proj), "conversationId": "c_late", "artifactDirectoryPath": str(art), "invocationNum": 1}
    ) == {}
    monkeypatch.setattr(mod.time, "time", lambda: 2805.0)
    nudge = mod.handle_pre_invocation(
        {"cwd": str(proj), "conversationId": "c_late", "artifactDirectoryPath": str(art), "invocationNum": 2}
    )
    assert "injectSteps" in nudge
    late_text = nudge["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "Checkpoint reminder:" in late_text
    assert "Detected root `progress.md`" in late_text
    # Second call does not re-fire
    assert mod.handle_pre_invocation(
        {"cwd": str(proj), "conversationId": "c_late", "artifactDirectoryPath": str(art), "invocationNum": 3}
    ) == {}

    # 1b. Firing bucket 48 at elapsed >= 1800s does NOT trigger an immediate back-to-back late checkpoint
    proj_b48 = tmp_path / "ws_b48"
    init_physics_project(proj_b48)
    art_b48 = tmp_path / "art_b48"
    monkeypatch.setattr(mod.time, "time", lambda: 1000.0)
    assert mod.handle_pre_invocation(
        {"cwd": str(proj_b48), "conversationId": "c_b48", "artifactDirectoryPath": str(art_b48), "invocationNum": 1}
    ) == {}
    monkeypatch.setattr(mod.time, "time", lambda: 1950.0)
    r_b18 = mod.handle_pre_invocation(
        {"cwd": str(proj_b48), "conversationId": "c_b48", "artifactDirectoryPath": str(art_b48), "invocationNum": 2}
    )
    assert "Milestone checkpoint:" in r_b18["injectSteps"][0]["systemMessage"]["systemMessage"]
    monkeypatch.setattr(mod.time, "time", lambda: 2900.0)
    r_b48 = mod.handle_pre_invocation(
        {"cwd": str(proj_b48), "conversationId": "c_b48", "artifactDirectoryPath": str(art_b48), "invocationNum": 3}
    )
    assert "Milestone checkpoint:" in r_b48["injectSteps"][0]["systemMessage"]["systemMessage"]
    (proj_b48 / "lemmata" / "notes" / "s1.md").write_text("# Note\n", encoding="utf-8")
    assert mod.handle_pre_invocation(
        {"cwd": str(proj_b48), "conversationId": "c_b48", "artifactDirectoryPath": str(art_b48), "invocationNum": 4}
    ) == {}

    # 1c. Firing bucket 18 at elapsed >= 1800s also suppresses an immediate back-to-back late checkpoint
    proj_b18 = tmp_path / "ws_b18"
    init_physics_project(proj_b18)
    art_b18 = tmp_path / "art_b18"
    monkeypatch.setattr(mod.time, "time", lambda: 1000.0)
    assert mod.handle_pre_invocation(
        {"cwd": str(proj_b18), "conversationId": "c_b18", "artifactDirectoryPath": str(art_b18), "invocationNum": 1}
    ) == {}
    monkeypatch.setattr(mod.time, "time", lambda: 2900.0)
    r_late18 = mod.handle_pre_invocation(
        {"cwd": str(proj_b18), "conversationId": "c_b18", "artifactDirectoryPath": str(art_b18), "invocationNum": 2}
    )
    assert "Milestone checkpoint:" in r_late18["injectSteps"][0]["systemMessage"]["systemMessage"]
    (proj_b18 / "lemmata" / "notes" / "s1.md").write_text("# Note\n", encoding="utf-8")
    monkeypatch.setattr(mod.time, "time", lambda: 2905.0)
    assert mod.handle_pre_invocation(
        {"cwd": str(proj_b18), "conversationId": "c_b18", "artifactDirectoryPath": str(art_b18), "invocationNum": 3}
    ) == {}

    # 2. Non-blocking _state_lock yields False on contention timeout so hook fails open safely
    state_path = tmp_path / "lock_dir" / "state.json"
    state_path.parent.mkdir(parents=True)
    lock_file = state_path.parent / f".{state_path.name}.lock"
    with lock_file.open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            t0 = mod.time.monotonic()
            with mod._state_lock(state_path, max_wait_s=0.08) as acquired:
                elapsed = mod.time.monotonic() - t0
                assert acquired is False
            assert elapsed < 0.5
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    # 3. _spawn_async_curate directs output to .lemmata/curator_worker.log (not DEVNULL)
    seen_streams: dict[str, Any] = {}

    def fake_popen(cmd: list[str], **kwargs: Any) -> Any:
        seen_streams["stdout"] = kwargs.get("stdout")
        seen_streams["stderr"] = kwargs.get("stderr")
        return None

    monkeypatch.setattr(mod, "_resolve_lemmata_cli", lambda: "/fake/lemmata")
    monkeypatch.setattr(mod.subprocess, "Popen", fake_popen)
    assert mod._spawn_async_curate(proj) is True
    assert (proj / ".lemmata" / "curator_worker.log").exists()
    assert seen_streams["stdout"] is not mod.subprocess.DEVNULL
    assert seen_streams["stderr"] is seen_streams["stdout"]


@pytest.mark.unit
def test_agy_hooks_cold_start_briefing_once_only_when_state_exists(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LEMMATA_CURATOR_ACTIVE", raising=False)
    monkeypatch.delenv("LEMMATA_PRESENTER_ACTIVE", raising=False)
    mod = _load_agy_hooks()

    empty_ws = tmp_path / "empty_ws"
    init_physics_project(empty_ws)
    (empty_ws / "lemmata" / "claims" / ".draft.md").write_text("---\nid: .draft\ntitle: Hidden\n---\n", encoding="utf-8")
    (empty_ws / "lemmata" / "claims" / "EMPTY.md").write_text("", encoding="utf-8")
    art_empty = tmp_path / "art_empty"
    assert (
        mod.handle_pre_invocation(
            {"cwd": str(empty_ws), "conversationId": "c1", "artifactDirectoryPath": str(art_empty), "invocationNum": 1}
        )
        == {}
    )

    warm_ws = tmp_path / "warm_ws"
    init_physics_project(warm_ws)
    (warm_ws / "lemmata" / "claims" / "MODEL-01.md").write_text(
        "---\n"
        "id: MODEL-01\n"
        "title: >-\n"
        "  Exact symmetry reduction\n"
        "priority: core\n"
        "status: stale\n"
        "regime:\n"
        "  status: converged\n"
        "  priority: low\n"
        "---\nBody.\n",
        encoding="utf-8",
    )
    (warm_ws / "lemmata" / "claims" / "OLD-01.md").write_text(
        "---\nid: OLD-01\ntitle: Retired ansatz\npriority: core\nstatus: superseded\n---\nBody.\n",
        encoding="utf-8",
    )
    nested_note = warm_ws / "lemmata" / "notes" / "phase1" / "01_setup.md"
    nested_note.parent.mkdir(parents=True, exist_ok=True)
    nested_note.write_text("# Setup\n\nChecked.\n", encoding="utf-8")
    (warm_ws / "lemmata" / "BACKTRACKS.md").write_text(
        "# Backtracks\n\n"
        "## [BT-001] Bad ansatz\n\n"
        "- **Ruled out:** Fails normalization.\n\n"
        "```yaml\n"
        "id: not-a-backtrack\n"
        "```\n",
        encoding="utf-8",
    )
    art_warm = tmp_path / "art_warm"
    out1 = mod.handle_pre_invocation(
        {"cwd": str(warm_ws), "conversationId": "c2", "artifactDirectoryPath": str(art_warm), "invocationNum": 1}
    )
    msg1 = out1["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "MODEL-01: Exact symmetry reduction" in msg1
    assert "(stale: MODEL-01)" in msg1
    assert "OLD-01" not in msg1
    assert "phase1/01_setup.md" in msg1
    assert "Backtracks (1)" in msg1
    assert (
        mod.handle_pre_invocation(
            {"cwd": str(warm_ws), "conversationId": "c2", "artifactDirectoryPath": str(art_warm), "invocationNum": 2}
        )
        == {}
    )
    assert (
        mod.handle_pre_invocation(
            {"cwd": str(warm_ws), "conversationId": "c2", "artifactDirectoryPath": str(art_warm), "invocationNum": 1}
        )
        == {}
    )
    monkeypatch.setenv("LEMMATA_CURATOR_ACTIVE", "1")
    assert (
        mod.handle_pre_invocation(
            {"cwd": str(warm_ws), "conversationId": "c3", "artifactDirectoryPath": str(art_warm), "invocationNum": 1}
        )
        == {}
    )


@pytest.mark.unit
def test_agy_hooks_pre_tool_guards_contracts_and_scientific_binaries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LEMMATA_CURATOR_ACTIVE", raising=False)
    monkeypatch.delenv("LEMMATA_PRESENTER_ACTIVE", raising=False)
    mod = _load_agy_hooks()

    ws = tmp_path / "ws_guard"
    init_physics_project(ws)
    (ws / "lemmata" / "contracts").mkdir(parents=True, exist_ok=True)
    (ws / "sweep.h5").write_bytes(b"HDF5")

    deny_contract = mod.handle_pre_tool(
        {
            "cwd": str(ws),
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(ws / "lemmata" / "contracts" / "spec.yaml")},
            },
        }
    )
    assert deny_contract.get("decision") == "deny"
    assert "contracts/" in deny_contract.get("reason", "")

    deny_rm = mod.handle_pre_tool(
        {
            "cwd": str(ws),
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "rm -f sweep.h5"},
            },
        }
    )
    assert deny_rm.get("decision") == "deny"
    assert "safe_cleanup" in deny_rm.get("reason", "")

    assert (
        mod.handle_pre_tool(
            {
                "cwd": str(ws),
                "toolCall": {"name": "write_file", "args": {"Path": str(ws / "solver.py")}},
            }
        )
        == {}
    )
    assert (
        mod.handle_pre_tool(
            {
                "cwd": str(ws),
                "toolCall": {"name": "run_command", "args": {"CommandLine": "python3 solver.py"}},
            }
        )
        == {}
    )

    plugin_root = install_antigravity_plugin(
        tmp_path / "plugins_guard",
        plugins_dir=REPO_ROOT / "plugins",
        venv_bin=tmp_path / "venv" / "bin",
        include_mcp_config=False,
    )
    hooks_cfg = json.loads((plugin_root / "hooks.json").read_text(encoding="utf-8"))
    lifecycle = hooks_cfg["lemmata-lifecycle"]
    assert "PreToolUse" in lifecycle
    assert "matcher" in lifecycle["PreToolUse"][0] and "hooks" in lifecycle["PreToolUse"][0]
    assert "pre-tool" in lifecycle["PreToolUse"][0]["hooks"][0]["command"]
    assert "PostToolUse" in lifecycle
    assert "matcher" in lifecycle["PostToolUse"][0] and "hooks" in lifecycle["PostToolUse"][0]
    # PreInvocation is flat per Antigravity hooks.json schema (no `hooks` wrapper).
    assert "PreInvocation" in lifecycle
    assert len(lifecycle["PreInvocation"]) == 1
    assert "command" in lifecycle["PreInvocation"][0]
    assert "hooks" not in lifecycle["PreInvocation"][0]
    assert "pre-invocation" in lifecycle["PreInvocation"][0]["command"]
    # Keep agy_hooks.py compatible with Ubuntu 20.04 system python3 (3.8).
    import ast

    hooks_src = (REPO_ROOT / "plugins" / "lemmata" / "agy_hooks.py").read_text(encoding="utf-8")
    tree = ast.parse(hooks_src, feature_version=(3, 8))
    forbidden_py39_attrs = {"is_relative_to", "removeprefix", "removesuffix"}
    bad_attrs = [
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr in forbidden_py39_attrs
    ]
    assert bad_attrs == []
