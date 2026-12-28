from __future__ import annotations

import asyncio
import datetime as _dt
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli import app, install_acpira_plugins, run_doctor
from lemmata_cli.logs import (
    parse_since_duration,
    read_acpira_engine_log,
    read_acpira_plugin_status,
    read_acpira_session_transcript,
    read_acpira_sessions,
)
from lemmata_core import (
    create_mcp_server,
    emit_trace,
    read_traces,
    resolve_log_dir,
    sanitize_detail,
)
from typer.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_DIR = REPO_ROOT / "plugins" / "lemmata"
TELEMETRY_PATH = REPO_ROOT / "packages" / "lemmata-core" / "src" / "lemmata_core" / "telemetry.py"
RUNNER = CliRunner()


def _resolve_venv_executable(name: str) -> Path:
    """Resolve an executable inside the active venv without dereferencing `.venv/bin/python`."""
    direct = Path(os.path.abspath(sys.executable)).parent / name
    if direct.is_file():
        return direct
    repo_venv = REPO_ROOT / ".venv" / "bin" / name
    if repo_venv.is_file():
        return repo_venv
    found = shutil.which(name)
    if found is not None:
        return Path(found)
    pytest.fail(f"Executable {name!r} not found in venv or PATH")


def _clean_telemetry_env(**overrides: str) -> dict[str, str]:
    env = dict(os.environ)
    env.pop("LEMMATA_LOG_DIR", None)
    env.pop("ACPIRA_PLUGIN_DATA", None)
    env.update(overrides)
    return env


def _seed_acpira_fixture(
    acpira_home: Path,
    *,
    lemmata_enabled: bool = False,
    lemmata_proposed: bool = True,
    workspace: Path,
) -> str:
    plugins_dir = acpira_home / "plugins"
    run_dir = acpira_home / "run"
    sessions_dir = acpira_home / "sessions"
    plugins_dir.mkdir(parents=True, exist_ok=True)
    run_dir.mkdir(parents=True, exist_ok=True)
    sessions_dir.mkdir(parents=True, exist_ok=True)

    plugins_map: dict[str, Any] = {
        "phys-workbench": {
            "enabled": True,
            "snapshot": "snap-legacy-1",
            "provenance": {"by": "user"},
        }
    }
    proposals_map: dict[str, Any] = {}
    if lemmata_enabled:
        plugins_map["lemmata"] = {
            "enabled": True,
            "snapshot": "snap-lemmata-live",
            "provenance": {"by": "user"},
        }
    if lemmata_proposed:
        proposals_map["lemmata"] = {
            "snapshot": "snap-lemmata-prop",
            "provenance": {"by": "cli"},
            "at": 1797875029491,
        }
    (plugins_dir / "state.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "generation": 12,
                "safeMode": False,
                "plugins": plugins_map,
                "proposals": proposals_map,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (run_dir / "engine.log").write_text(
        "\n".join(
            [
                "[acpira] boot ok",
                "[acpira] shared MCP: lemmata",
                "[acpira] [antigravity sess-abc1] prompt done: completed",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    session_id = "sess-abc12345-dead-beef"
    other_id = "sess-older999-0000-1111"
    db_path = sessions_dir / "sessions.db"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            CREATE TABLE session (
                id TEXT PRIMARY KEY NOT NULL,
                summary TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT 'db'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE item (
                session_id TEXT NOT NULL,
                subagent INTEGER NOT NULL,
                turn INTEGER NOT NULL,
                block INTEGER NOT NULL,
                codec INTEGER NOT NULL,
                hash BLOB NOT NULL,
                payload BLOB NOT NULL,
                PRIMARY KEY(session_id, subagent, turn, block)
            )
            """
        )
        conn.execute(
            "INSERT INTO session (id, summary, body) VALUES (?, ?, 'db')",
            (
                session_id,
                json.dumps(
                    {
                        "id": session_id,
                        "title": "Fluxonium Convergence Check",
                        "agent": "antigravity",
                        "cwd": str(workspace),
                        "updatedAt": "2026-12-21T20:30:00.000Z",
                    }
                ),
            ),
        )
        conn.execute(
            "INSERT INTO session (id, summary, body) VALUES (?, ?, 'db')",
            (
                other_id,
                json.dumps(
                    {
                        "id": other_id,
                        "title": "Unrelated Project",
                        "agent": "claude",
                        "cwd": "/tmp/other-workspace",
                        "updatedAt": "2026-12-20T10:00:00.000Z",
                    }
                ),
            ),
        )

        items: list[tuple[str, int, int, int, int, bytes, bytes]] = [
            (
                session_id,
                -1,
                -1,
                -1,
                0,
                b"h0",
                json.dumps({"id": session_id, "turns": []}).encode("utf-8"),
            ),
            (
                session_id,
                -1,
                0,
                -1,
                0,
                b"h1",
                json.dumps({"role": "user", "text": "Check fluxonium cutoff convergence"}).encode(
                    "utf-8"
                ),
            ),
            (
                session_id,
                -1,
                1,
                -1,
                0,
                b"h2",
                json.dumps(
                    {
                        "role": "agent",
                        "blocks": [],
                        "usage": {"input": 1200, "output": 300, "total": 1500},
                    }
                ).encode("utf-8"),
            ),
            (
                session_id,
                -1,
                1,
                0,
                0,
                b"h3",
                json.dumps(
                    {
                        "type": "tool_call",
                        "kind": "mcp",
                        "verb": "Call",
                        "target": "verify_physics",
                    }
                ).encode("utf-8"),
            ),
            (
                session_id,
                -1,
                1,
                1,
                0,
                b"h4",
                json.dumps(
                    {"type": "text", "markdown": "Convergence verified within 1e-4 GHz."}
                ).encode("utf-8"),
            ),
            (
                session_id,
                -1,
                1,
                2,
                1,
                b"h5",
                b"not-valid-zstd-bytes-for-fallback-check",
            ),
        ]
        conn.executemany(
            "INSERT INTO item (session_id, subagent, turn, block, codec, hash, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            items,
        )
        conn.commit()
    finally:
        conn.close()
    return session_id


@pytest.mark.unit
def test_telemetry_pure_stdlib_load_and_resolution_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe = (
        "import importlib.util, sys; "
        f"spec = importlib.util.spec_from_file_location('_t', {str(TELEMETRY_PATH)!r}); "
        "mod = importlib.util.module_from_spec(spec); "
        "sys.modules['_t'] = mod; spec.loader.exec_module(mod); "
        "heavy = [m for m in ('pydantic', 'yaml', 'mcp', 'rich') if m in sys.modules]; "
        "assert not heavy, heavy"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr

    for sentinel in ("off", "0", "false", "none", " OFF "):
        monkeypatch.setenv("LEMMATA_LOG_DIR", sentinel)
        monkeypatch.setenv("ACPIRA_PLUGIN_DATA", str(tmp_path / "env_data"))
        assert resolve_log_dir(data_dir=tmp_path / "explicit_data") is None

    explicit_log = tmp_path / "override_logs"
    monkeypatch.setenv("LEMMATA_LOG_DIR", str(explicit_log))
    assert resolve_log_dir(data_dir=tmp_path / "explicit_data") == explicit_log

    monkeypatch.delenv("LEMMATA_LOG_DIR", raising=False)
    monkeypatch.setenv("ACPIRA_PLUGIN_DATA", str(tmp_path / "env_data"))
    assert resolve_log_dir(data_dir=tmp_path / "explicit_data") == (
        tmp_path / "explicit_data" / "logs"
    )
    assert resolve_log_dir() == tmp_path / "env_data" / "logs"

    monkeypatch.delenv("ACPIRA_PLUGIN_DATA", raising=False)
    assert resolve_log_dir() == (
        Path.home() / ".acpira" / "plugins" / ".data" / "lemmata" / "logs"
    )


@pytest.mark.unit
def test_telemetry_redaction_isolation_retention_and_resilience(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_dir = tmp_path / "logs"
    monkeypatch.setenv("LEMMATA_LOG_DIR", str(log_dir))
    monkeypatch.setenv("LEMMATA_LOG_RETENTION_DAYS", "7")

    log_dir.mkdir(parents=True)
    expired = log_dir / "runtime-2020-01-01.jsonl"
    expired.write_text('{"ts":"2020-01-01T00:00:00.000Z","source":"runtime","event":"old","outcome":"ok"}\n', encoding="utf-8")
    unrelated = log_dir / "keep-me.txt"
    unrelated.write_text("unrelated", encoding="utf-8")

    now = _dt.datetime.now(_dt.UTC)
    ts_recent_1 = (now - _dt.timedelta(seconds=30)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    ts_recent_2 = (now - _dt.timedelta(seconds=10)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    ts_old = (now - _dt.timedelta(hours=3)).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    raw_detail: dict[str, Any] = {
        "api_key": "sk-live-secret",
        "access_token": "tok-123",
        "Authorization": "Bearer xyz",
        "private-key": "PEM-DATA",
        "password": "hunter2",
        "nan_val": float("nan"),
        "inf_val": float("inf"),
        "path_val": tmp_path / "sim.h5",
        "long_str": "x" * 500,
        "long_list": list(range(30)),
        "nested": {"a": {"b": {"c": {"d": {"e": "deep"}}}}},
        **{f"extra_{i}": i for i in range(25)},
    }
    p_rt = emit_trace(
        "runtime",
        "rpc.workbench.overview",
        "ok",
        duration_ms=12.3456,
        workspace=tmp_path / "proj_alpha",
        session="sess-1111-aaaa",
        detail=raw_detail,
        ts=ts_recent_1,
    )
    p_mcp = emit_trace(
        "mcp",
        "mcp.verify_physics",
        "error",
        duration_ms=float("nan"),
        workspace=tmp_path / "proj_beta",
        session="sess-2222-bbbb",
        detail={"error": "failed invariant"},
        ts=ts_recent_2,
    )
    emit_trace(
        "guard",
        "guard.before_edit",
        "denied",
        duration_ms=1.5,
        workspace=tmp_path / "proj_alpha",
        session="sess-1111-aaaa",
        detail={"reason": "blocked"},
        ts=ts_old,
    )

    assert p_rt is not None and p_rt.name.startswith("runtime-")
    assert p_mcp is not None and p_mcp.name.startswith("mcp-")
    assert p_rt != p_mcp
    assert not expired.exists()
    assert unrelated.exists()

    with p_rt.open("a", encoding="utf-8") as fh:
        fh.write("\n{not valid json\n\"just a string\"\n")

    all_events = read_traces(log_dir, limit=20)
    assert [e["event"] for e in all_events] == [
        "guard.before_edit",
        "rpc.workbench.overview",
        "mcp.verify_physics",
    ]

    rt_rec = all_events[1]
    assert rt_rec["pid"] == os.getpid()
    assert rt_rec["duration_ms"] == 12.346
    det = rt_rec["detail"]
    for secret_k in ("api_key", "access_token", "Authorization", "private-key", "password"):
        assert det[secret_k] == "[REDACTED]"
    assert det["nan_val"] is None
    assert det["inf_val"] is None
    assert len(det["long_str"]) <= 240
    assert len(det["long_list"]) == 12
    assert len(det) <= 20
    assert all_events[2]["duration_ms"] is None

    deep = sanitize_detail({"a": {"b": {"c": {"d": {"e": "leaf"}}}}}, max_depth=3)
    assert deep["a"]["b"]["c"] == "<truncated>"

    assert len(read_traces(log_dir, sources={"mcp"})) == 1
    assert len(read_traces(log_dir, workspace="proj_alpha")) == 2
    assert len(read_traces(log_dir, session="sess-1111")) == 2
    assert [e["outcome"] for e in read_traces(log_dir, outcomes={"error", "denied"})] == [
        "denied",
        "error",
    ]
    assert [e["event"] for e in read_traces(log_dir, since_seconds=3600)] == [
        "rpc.workbench.overview",
        "mcp.verify_physics",
    ]
    assert len(read_traces(log_dir, limit=1)) == 1

    not_a_dir = tmp_path / "blocker_file"
    not_a_dir.write_text("file", encoding="utf-8")
    monkeypatch.setenv("LEMMATA_LOG_DIR", str(not_a_dir))
    assert emit_trace("runtime", "rpc.fail_safe", "ok") is None


@pytest.mark.unit
def test_runtime_subprocess_emits_runtime_traces_to_plugin_data(tmp_git_repo: Path, tmp_path: Path) -> None:
    runs_dir = tmp_git_repo / "runs"
    runs_dir.mkdir()
    (runs_dir / "state.h5").write_bytes(b"HDF5")
    plugin_data = tmp_path / "plugin_data"

    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"plugin": {"id": "lemmata", "data": str(plugin_data)}},
        },
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "rpc/workbench.overview",
            "params": {"cwd": str(tmp_git_repo)},
        },
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "hook/permission",
            "params": {
                "cwd": str(tmp_git_repo),
                "session": "sess-rt-001",
                "toolCall": {
                    "kind": "execute",
                    "name": "Bash",
                    "rawInput": {"command": "rm -rf runs"},
                },
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "rpc/does.not.exist",
            "params": {"cwd": str(tmp_git_repo)},
        },
        {"jsonrpc": "2.0", "id": 5, "method": "shutdown", "params": {}},
    ]
    proc = subprocess.run(
        [sys.executable, "runtime.py"],
        cwd=PLUGIN_DIR,
        input="\n".join(json.dumps(r) for r in requests) + "\n",
        text=True,
        capture_output=True,
        timeout=15,
        env=_clean_telemetry_env(),
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    log_dir = plugin_data / "logs"
    files = list(log_dir.glob("runtime-*.jsonl"))
    assert len(files) == 1

    traces = read_traces(log_dir, limit=20)
    by_event = {t["event"]: t for t in traces}
    assert by_event["lifecycle.initialize"]["outcome"] == "ok"
    assert by_event["lifecycle.initialize"]["detail"]["has_data_dir"] is True
    assert by_event["rpc.workbench.overview"]["outcome"] == "ok"
    assert "keys" in by_event["rpc.workbench.overview"]["detail"]
    assert by_event["hook.permission"]["outcome"] == "denied"
    assert by_event["hook.permission"]["session"] == "sess-rt-001"
    assert by_event["hook.permission"]["detail"]["tool_name"] == "Bash"
    assert "reason" in by_event["hook.permission"]["detail"]
    assert by_event["rpc.does.not.exist"]["outcome"] == "error"
    assert by_event["rpc.does.not.exist"]["detail"]["error_type"] == "MethodNotFoundError"
    assert by_event["lifecycle.shutdown"]["outcome"] == "ok"


@pytest.mark.unit
def test_background_curator_emits_curator_traces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if str(PLUGIN_DIR) not in sys.path:
        sys.path.insert(0, str(PLUGIN_DIR))
    import runtime as plugin_runtime
    from lemmata_kg.curator import BackgroundKnowledgeCurator, CurationReport

    data_dir = tmp_path / "curator_data"
    monkeypatch.delenv("LEMMATA_LOG_DIR", raising=False)
    monkeypatch.setattr(plugin_runtime.plugin, "data_dir", data_dir)
    monkeypatch.setattr(plugin_runtime.plugin, "engine_connected", False)

    ws_empty = tmp_path / "ws_empty"
    ws_empty.mkdir()
    assert plugin_runtime._run_background_curation(ws_empty, "sess-cur-1") is None

    ws_off = tmp_path / "ws_off"
    (ws_off / "lemmata").mkdir(parents=True)
    (ws_off / "lemmata" / "config.yaml").write_text(
        'schema_version: 2\ncurator:\n  backend: "off"\n', encoding="utf-8"
    )
    assert plugin_runtime._run_background_curation(ws_off, "sess-cur-2") is None

    ws_ok = tmp_path / "ws_ok"
    (ws_ok / "lemmata").mkdir(parents=True)
    (ws_ok / "lemmata" / "config.yaml").write_text(
        "schema_version: 2\ncurator:\n  backend: acpira\n", encoding="utf-8"
    )
    fake_report = CurationReport(
        skipped=False,
        backend_used="acpira",
        created_claims=["c-1", "c-2"],
        updated_claims=["c-0"],
        proposals_created=["pr-1"],
        stale_flagged=[],
    )
    monkeypatch.setattr(
        BackgroundKnowledgeCurator,
        "curate",
        lambda self, **kwargs: fake_report,
    )
    res = plugin_runtime._run_background_curation(ws_ok, "sess-cur-3")
    assert res == fake_report

    def _boom(self: Any, **kwargs: Any) -> Any:
        raise RuntimeError("curator boom")

    monkeypatch.setattr(BackgroundKnowledgeCurator, "curate", _boom)
    with pytest.raises(RuntimeError, match="curator boom"):
        plugin_runtime._run_background_curation(ws_ok, "sess-cur-4")

    log_dir = data_dir / "logs"
    assert list(log_dir.glob("curator-*.jsonl"))
    traces = read_traces(log_dir, sources={"curator"}, limit=10)
    assert len(traces) == 4
    assert traces[0]["outcome"] == "skipped"
    assert traces[0]["detail"]["skip_reason"] == "no_workspace_config"
    assert traces[1]["outcome"] == "skipped"
    assert traces[1]["detail"]["skip_reason"] == "backend_off"
    assert traces[2]["outcome"] == "ok"
    assert traces[2]["detail"]["created_claims"] == 2
    assert traces[2]["detail"]["updated_claims"] == 1
    assert traces[2]["detail"]["proposals_created"] == 1
    assert traces[2]["detail"]["backend"] == "acpira"
    assert traces[3]["outcome"] == "error"
    assert traces[3]["detail"]["error_type"] == "RuntimeError"
    assert "curator boom" in traces[3]["detail"]["error"]


@pytest.mark.integration
def test_mcp_schema_parity_and_wire_traces(tmp_path: Path) -> None:
    from lemmata_cli.mcp_compute import register_compute_tools
    from lemmata_cli.mcp_knowledge import register_knowledge_tools
    from lemmata_cli.mcp_verify import register_verify_tools
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    wrapped_srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=True)
    raw_srv = create_mcp_server("lemmata")
    register_verify_tools(raw_srv, tmp_path)
    register_compute_tools(raw_srv, tmp_path, cluster_configured=True)
    register_knowledge_tools(raw_srv, tmp_path)

    def _tool_signature_map(srv: Any) -> dict[str, tuple[str | None, Any, Any]]:
        tools = asyncio.run(srv.list_tools())
        return {
            t.name: (
                t.description,
                getattr(t, "inputSchema", getattr(t, "input_schema", None)),
                getattr(t, "outputSchema", getattr(t, "output_schema", None)),
            )
            for t in tools
        }

    assert _tool_signature_map(wrapped_srv) == _tool_signature_map(raw_srv)

    plugin_data = tmp_path / "mcp_data"
    exe = _resolve_venv_executable("lemmata-mcp")
    frames = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "telemetry-test", "version": "0.1.0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "inspect_studies", "arguments": {"workspace": str(tmp_path)}},
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "safe_cleanup",
                "arguments": {"action": "execute", "plan_token": "../escape", "workspace": str(tmp_path)},
            },
        },
    ]
    proc = subprocess.run(
        [str(exe)],
        cwd=tmp_path,
        input="\n".join(json.dumps(f) for f in frames) + "\n",
        text=True,
        capture_output=True,
        timeout=20,
        env=_clean_telemetry_env(
            ACPIRA_PLUGIN_DATA=str(plugin_data),
            LEMMATA_PROJECT_ROOT=str(tmp_path),
            PYTHONUNBUFFERED="1",
        ),
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    log_dir = plugin_data / "logs"
    assert list(log_dir.glob("mcp-*.jsonl"))
    traces = read_traces(log_dir, sources={"mcp"}, limit=10)
    assert len(traces) == 2
    by_event = {t["event"]: t for t in traces}
    assert set(by_event) == {
        "mcp.inspect_studies",
        "mcp.safe_cleanup",
    }
    inspect_trace = by_event["mcp.inspect_studies"]
    assert inspect_trace["outcome"] == "ok"
    assert inspect_trace["duration_ms"] >= 0
    cleanup_trace = by_event["mcp.safe_cleanup"]
    assert cleanup_trace["outcome"] == "error"
    assert cleanup_trace["duration_ms"] >= 0
    assert cleanup_trace["detail"]["args"]["plan_token"] == "[REDACTED]"
    assert cleanup_trace["detail"]["result"]["error"]


@pytest.mark.unit
def test_guard_hook_subprocess_emits_guard_traces_and_preserves_silence(
    tmp_git_repo: Path, tmp_path: Path
) -> None:
    runs_dir = tmp_git_repo / "runs"
    runs_dir.mkdir()
    (runs_dir / "data.h5").write_bytes(b"HDF5")
    plugin_data = tmp_path / "guard_data"
    env = _clean_telemetry_env(ACPIRA_PLUGIN_DATA=str(plugin_data))

    allow_proc = subprocess.run(
        [sys.executable, str(PLUGIN_DIR / "guard_hook.py")],
        input=json.dumps(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "ls runs"},
                "cwd": str(tmp_git_repo),
                "session": "sess-guard-1",
            }
        ),
        text=True,
        capture_output=True,
        timeout=10,
        env=env,
        check=False,
    )
    assert allow_proc.returncode == 0
    assert allow_proc.stdout == ""
    assert allow_proc.stderr == ""

    deny_proc = subprocess.run(
        [sys.executable, str(PLUGIN_DIR / "guard_hook.py")],
        input=json.dumps(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "rm -rf runs"},
                "cwd": str(tmp_git_repo),
                "session": "sess-guard-1",
            }
        ),
        text=True,
        capture_output=True,
        timeout=10,
        env=env,
        check=False,
    )
    assert deny_proc.returncode == 2
    assert deny_proc.stdout == ""
    assert "data.h5" in deny_proc.stderr

    sys_python = Path("/usr/bin/python3")
    if sys_python.is_file():
        sys_proc = subprocess.run(
            [str(sys_python), str(PLUGIN_DIR / "guard_hook.py")],
            input=json.dumps(
                {
                    "tool_name": "Bash",
                    "tool_input": {"command": "pwd"},
                    "cwd": str(tmp_git_repo),
                    "session": "sess-guard-sys",
                }
            ),
            text=True,
            capture_output=True,
            timeout=10,
            env=env,
            check=False,
        )
        assert sys_proc.returncode == 0
        assert sys_proc.stdout == ""

    log_dir = plugin_data / "logs"
    assert list(log_dir.glob("guard-*.jsonl"))
    traces = read_traces(log_dir, sources={"guard"}, limit=10)
    expected_count = 3 if sys_python.is_file() else 2
    assert len(traces) == expected_count
    assert traces[0]["event"] == "guard.before_edit"
    assert traces[0]["outcome"] == "ok"
    assert traces[0]["detail"]["tool_name"] == "Bash"
    assert traces[1]["event"] == "guard.before_edit"
    assert traces[1]["outcome"] == "denied"
    assert any("data.h5" in p for p in traces[1]["detail"]["blocked_paths"])
    assert traces[1]["detail"]["reason"]
    if sys_python.is_file():
        assert traces[2]["session"] == "sess-guard-sys"
        assert traces[2]["outcome"] == "ok"


@pytest.mark.unit
def test_lemmata_logs_cli_merges_traces_and_acpira_diagnostics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert parse_since_duration("30s") == 30.0
    assert parse_since_duration("15m") == 900.0
    assert parse_since_duration("2h") == 7200.0
    assert parse_since_duration("1d") == 86400.0
    with pytest.raises(ValueError):
        parse_since_duration("bogus")

    workspace = tmp_path / "flux_project"
    workspace.mkdir()
    acpira_home = tmp_path / ".acpira"
    session_id = _seed_acpira_fixture(acpira_home, workspace=workspace)

    pstatus = read_acpira_plugin_status(acpira_home)
    assert pstatus["state_present"] is True
    assert pstatus["enabled"] is False
    assert pstatus["proposed"] is True
    assert pstatus["enabled_plugins"] == ["phys-workbench"]
    assert pstatus["proposed_plugins"] == ["lemmata"]
    assert pstatus["proposed_snapshot"] == "snap-lemmata-prop"

    elog = read_acpira_engine_log(acpira_home, limit=2)
    assert len(elog) == 2
    assert "prompt done: completed" in elog[-1]

    sessions_ws = read_acpira_sessions(acpira_home, workspace=str(workspace))
    assert len(sessions_ws) == 1
    assert sessions_ws[0]["id"] == session_id
    assert sessions_ws[0]["item_count"] == 6

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setitem(sys.modules, "zstandard", None)
    transcript = read_acpira_session_transcript(acpira_home, "sess-abc1")
    assert transcript is not None
    assert transcript["session"]["id"] == session_id
    kinds = [e["kind"] for e in transcript["entries"]]
    assert kinds == ["user", "agent", "tool_call", "text", "compressed"]
    assert transcript["entries"][1]["usage"]["total"] == 1500
    assert transcript["entries"][2]["verb"] == "Call"
    assert transcript["entries"][2]["target"] == "verify_physics"
    assert transcript["entries"][4]["compressed"] is True
    assert transcript["entries"][4]["bytes"] == len(b"not-valid-zstd-bytes-for-fallback-check")

    log_dir = tmp_path / "trace_logs"
    now = _dt.datetime.now(_dt.UTC)
    old_ts = (now - _dt.timedelta(hours=4)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    rec_ts_1 = (now - _dt.timedelta(minutes=5)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    rec_ts_2 = (now - _dt.timedelta(minutes=2)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    rec_ts_3 = (now - _dt.timedelta(minutes=1)).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    emit_trace("runtime", "rpc.workbench.overview", "ok", workspace=workspace, session=session_id, log_dir=log_dir, ts=old_ts)
    emit_trace("mcp", "mcp.verify_physics", "error", workspace=workspace, session=session_id, detail={"error": "NaN found"}, log_dir=log_dir, ts=rec_ts_1)
    emit_trace("guard", "guard.before_edit", "denied", workspace=workspace, session=session_id, detail={"reason": "protected"}, log_dir=log_dir, ts=rec_ts_2)
    emit_trace("curator", "curator.pass", "ok", workspace=workspace, session=session_id, detail={"created_claims": 1}, log_dir=log_dir, ts=rec_ts_3)

    res_err = RUNNER.invoke(
        app,
        ["logs", "--log-dir", str(log_dir), "--errors-only", "--json"],
    )
    assert res_err.exit_code == 0, res_err.output
    err_data = json.loads(res_err.output)
    assert [t["outcome"] for t in err_data["traces"]] == ["error", "denied"]

    res_filt = RUNNER.invoke(
        app,
        [
            "logs",
            "--log-dir",
            str(log_dir),
            "--source",
            "runtime,mcp",
            "--since",
            "1h",
            "--json",
        ],
    )
    assert res_filt.exit_code == 0, res_filt.output
    filt_data = json.loads(res_filt.output)
    assert [t["event"] for t in filt_data["traces"]] == ["mcp.verify_physics"]

    res_full = RUNNER.invoke(
        app,
        [
            "logs",
            "--log-dir",
            str(log_dir),
            "--acpira",
            "--acpira-home",
            str(acpira_home),
            "--session",
            "sess-abc1",
            "--json",
        ],
    )
    assert res_full.exit_code == 0, res_full.output
    full_data = json.loads(res_full.output)
    assert full_data["trace_count"] == 4
    assert full_data["acpira"]["plugin_status"]["proposed"] is True
    assert len(full_data["acpira"]["engine_log"]) == 3
    assert len(full_data["acpira"]["sessions"]) == 2
    assert full_data["acpira"]["session_transcript"]["session"]["id"] == session_id

    res_human = RUNNER.invoke(
        app,
        [
            "logs",
            "--log-dir",
            str(log_dir),
            "--acpira",
            "--acpira-home",
            str(acpira_home),
            "--session",
            "sess-abc1",
        ],
    )
    assert res_human.exit_code == 0, res_human.output
    assert "Lemmata Traces" in res_human.output
    assert "proposal pending" in res_human.output
    assert "Session Transcript" in res_human.output

    res_bad = RUNNER.invoke(app, ["logs", "--log-dir", str(log_dir), "--since", "nope"])
    assert res_bad.exit_code != 0


@pytest.mark.unit
def test_doctor_warns_when_lemmata_pending_in_acpira_state_json(tmp_path: Path) -> None:
    acpira_home = tmp_path / ".acpira"
    install_acpira_plugins(acpira_home)

    checks_no_state = {
        c.name: c for c in run_doctor(role="server", os_name="linux", acpira_home=acpira_home)
    }
    assert checks_no_state["lemmata"].status == "warn"
    assert "Installed cleanly" in checks_no_state["lemmata"].detail
    assert "activation absent" in checks_no_state["lemmata"].detail

    state_path = acpira_home / "plugins" / "state.json"
    state_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "plugins": {
                    "phys-workbench": {"enabled": True, "snapshot": "old-snap"},
                },
                "proposals": {
                    "lemmata": {"snapshot": "new-snap"},
                },
            }
        ),
        encoding="utf-8",
    )
    checks_pending = {
        c.name: c for c in run_doctor(role="server", os_name="linux", acpira_home=acpira_home)
    }
    assert checks_pending["lemmata"].status == "warn"
    assert "proposals" in checks_pending["lemmata"].detail
    assert "phys-workbench" in checks_pending["lemmata"].detail

    state_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "plugins": {
                    "lemmata": {"enabled": True, "snapshot": "new-snap"},
                },
                "proposals": {},
            }
        ),
        encoding="utf-8",
    )
    checks_enabled = {
        c.name: c for c in run_doctor(role="server", os_name="linux", acpira_home=acpira_home)
    }
    assert checks_enabled["lemmata"].status == "ok"


@pytest.mark.unit
def test_plugin_manifest_forwards_acpira_plugin_data_to_mcp() -> None:
    manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    mcp_env = manifest["contributes"]["mcp"]["lemmata"]["env"]
    assert mcp_env == {"ACPIRA_PLUGIN_DATA": "${ACPIRA_PLUGIN_DATA}"}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("activation", "contents", "expected_status", "expected_detail"),
    [
        ("absent", None, "warn", "activation absent"),
        ("invalid", "{", "warn", "activation invalid"),
        ("unreadable", "{}", "warn", "activation unreadable"),
        ("disabled", '{"plugins":{"lemmata":{"enabled":false}}}', "warn", "not enabled"),
        ("pending", '{"proposals":{"lemmata":{}}}', "warn", "pending approval"),
        ("active", '{"plugins":{"lemmata":{"enabled":true}}}', "ok", "Installed cleanly"),
    ],
)
def test_doctor_separates_installation_from_activation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, activation, contents, expected_status, expected_detail
) -> None:
    acpira_home = tmp_path / ".acpira"
    install_acpira_plugins(acpira_home)
    state_path = acpira_home / "plugins" / "state.json"
    if contents is not None:
        state_path.write_text(contents, encoding="utf-8")
    original_read = Path.read_text

    def read_text(path, *args, **kwargs):
        if path == state_path and activation == "unreadable":
            raise PermissionError("activation state is unreadable")
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    check = next(
        check
        for check in run_doctor(
            role="server", os_name="linux", acpira_home=acpira_home,
            ssh_config_path=tmp_path / "no-ssh", which_fn=lambda _: None,
        )
        if check.name == "lemmata"
    )
    assert check.status == expected_status
    assert expected_detail in check.detail
    if activation in {"absent", "invalid", "unreadable"}:
        assert "Installed cleanly" in check.detail
    if contents is None:
        assert not state_path.exists()
    else:
        assert original_read(state_path, encoding="utf-8") == contents
