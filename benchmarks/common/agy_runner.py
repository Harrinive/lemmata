"""Headless Antigravity CLI (`agy`) runner and stream-JSON transcript parser."""

from __future__ import annotations

import json
import os
import selectors
import signal
import subprocess
import time
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_AGY_MODEL = "gemini-4-neon-high"


@dataclass(frozen=True)
class AgyRunResult:
    """Captured output and parsed metrics from one headless `agy -p` execution."""

    argv: list[str]
    exit_code: int
    wall_seconds: float
    stdout: str
    stderr: str
    assistant_text: str
    conversation_id: str | None = None
    reported_model: str | None = None
    status: str | None = None
    num_turns: int | None = None
    reported_duration_seconds: float | None = None
    usage: dict[str, int] = field(default_factory=dict)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    mcp_tools_used: list[str] = field(default_factory=list)
    raw_event_count: int = 0
    timed_out: bool = False


def build_agy_command(
    prompt: str,
    *,
    model: str = DEFAULT_AGY_MODEL,
    timeout_s: float = 300.0,
    no_server: bool = True,
    extra_args: Sequence[str] = (),
) -> list[str]:
    """Construct a reproducible non-interactive `agy -p` argv list."""
    argv = [
        "agy",
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "stream-json",
        "--dangerously-skip-permissions",
    ]
    if no_server:
        argv.append("--no-server")
    if timeout_s > 0:
        argv.extend(["--print-timeout", f"{max(1, int(timeout_s))}s"])
    argv.extend(extra_args)
    return argv


def _extract_step_tool_call(step_update: dict[str, Any]) -> dict[str, Any] | None:
    """Extract a normalized tool-call record from a completed `agy` `step_update` event."""
    step_type = str(step_update.get("step_type") or "")
    if step_type in ("", "user_input", "agent_response", "planner_response", "thinking", "system_message"):
        return None
    if step_update.get("state") not in ("DONE", "ERROR", "FAILED"):
        return None

    tool_name = str(
        step_update.get("tool_name")
        or step_update.get("mcp_tool_name")
        or step_update.get("name")
        or step_type
    )
    server_name = step_update.get("server_name") or step_update.get("mcp_server")
    if isinstance(server_name, str) and server_name and server_name not in tool_name:
        full_name = f"{server_name}:{tool_name}"
    else:
        full_name = tool_name

    return {
        "step_index": step_update.get("step_index"),
        "step_type": step_type,
        "name": full_name,
        "state": step_update.get("state"),
        "duration_seconds": step_update.get("duration_seconds"),
        "error": step_update.get("error"),
    }


def parse_agy_stream_json(raw_stdout: str) -> dict[str, Any]:
    """Parse `agy -p --output-format stream-json` NDJSON events."""
    text_deltas: list[str] = []
    final_response = ""
    tool_calls: list[dict[str, Any]] = []
    seen_step_indices: set[int] = set()
    event_count = 0
    conversation_id: str | None = None
    reported_model: str | None = None
    status: str | None = None
    num_turns: int | None = None
    reported_duration_s: float | None = None
    usage: dict[str, int] = {}
    fallback_lines: list[str] = []

    for line in raw_stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith("{"):
            fallback_lines.append(stripped)
            continue
        try:
            ev = json.loads(stripped)
        except json.JSONDecodeError:
            fallback_lines.append(stripped)
            continue
        if not isinstance(ev, dict):
            continue
        event_count += 1

        if isinstance(ev.get("conversation_id"), str) and not conversation_id:
            conversation_id = ev["conversation_id"]

        event_kind = str(ev.get("event") or ev.get("type") or "")

        if event_kind == "init":
            init_obj = ev.get("init")
            if isinstance(init_obj, dict) and isinstance(init_obj.get("model"), str):
                reported_model = init_obj["model"]
            continue

        if event_kind == "step_update":
            su = ev.get("step_update")
            if not isinstance(su, dict):
                continue
            if isinstance(su.get("conversation_id"), str) and not conversation_id:
                conversation_id = su["conversation_id"]
            delta = su.get("text_delta")
            if isinstance(delta, str) and delta:
                text_deltas.append(delta)
            tc = _extract_step_tool_call(su)
            if tc is not None:
                sidx = tc.get("step_index")
                if not isinstance(sidx, int) or sidx not in seen_step_indices:
                    if isinstance(sidx, int):
                        seen_step_indices.add(sidx)
                    tool_calls.append(tc)
            continue

        if event_kind == "result":
            res_obj = ev.get("result")
            if isinstance(res_obj, dict):
                if isinstance(res_obj.get("conversation_id"), str):
                    conversation_id = res_obj["conversation_id"]
                if isinstance(res_obj.get("status"), str):
                    status = res_obj["status"]
                if isinstance(res_obj.get("response"), str) and res_obj["response"].strip():
                    final_response = res_obj["response"]
                if isinstance(res_obj.get("num_turns"), int):
                    num_turns = res_obj["num_turns"]
                if isinstance(res_obj.get("duration_seconds"), (int, float)):
                    reported_duration_s = round(float(res_obj["duration_seconds"]), 3)
                raw_usage = res_obj.get("usage")
                if isinstance(raw_usage, dict):
                    usage = {
                        str(k): int(v)
                        for k, v in raw_usage.items()
                        if isinstance(v, (int, float))
                    }
            elif isinstance(res_obj, str) and res_obj.strip():
                final_response = res_obj

    assistant_text = final_response.strip() or "".join(text_deltas).strip()
    if not assistant_text and fallback_lines:
        assistant_text = "\n".join(fallback_lines)

    return {
        "assistant_text": assistant_text,
        "conversation_id": conversation_id,
        "reported_model": reported_model,
        "status": status,
        "num_turns": num_turns,
        "reported_duration_seconds": reported_duration_s,
        "usage": usage,
        "tool_calls": tool_calls,
        "raw_event_count": event_count,
    }


def run_agy(
    prompt: str,
    *,
    cwd: Path,
    env: Mapping[str, str] | None = None,
    model: str = DEFAULT_AGY_MODEL,
    timeout_s: float = 300.0,
    no_server: bool = True,
    extra_args: Sequence[str] = (),
    stdout_path: Path | None = None,
    stderr_path: Path | None = None,
) -> AgyRunResult:
    """Execute `agy -p` inside `cwd` with bounded process-group supervision."""
    argv = build_agy_command(
        prompt,
        model=model,
        timeout_s=timeout_s,
        no_server=no_server,
        extra_args=extra_args,
    )
    t0 = time.monotonic()
    outer_timeout = timeout_s + 20.0 if timeout_s > 0 else 600.0

    proc = subprocess.Popen(
        argv,
        cwd=cwd,
        env=dict(env) if env is not None else None,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    stdout_buf = bytearray()
    stderr_buf = bytearray()
    timed_out = False
    stdout_fh = stdout_path.open("wb") if stdout_path is not None else None
    stderr_fh = stderr_path.open("wb") if stderr_path is not None else None
    if stdout_path is not None:
        stdout_path.parent.mkdir(parents=True, exist_ok=True)
    if stderr_path is not None:
        stderr_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with selectors.DefaultSelector() as selector:
            assert proc.stdout is not None and proc.stderr is not None
            os.set_blocking(proc.stdout.fileno(), False)
            os.set_blocking(proc.stderr.fileno(), False)
            selector.register(proc.stdout, selectors.EVENT_READ, "stdout")
            selector.register(proc.stderr, selectors.EVENT_READ, "stderr")

            while selector.get_map() or proc.poll() is None:
                remaining = t0 + outer_timeout - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                for key, _ in selector.select(min(remaining, 0.1)):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    if key.data == "stdout":
                        stdout_buf.extend(chunk)
                        if stdout_fh is not None:
                            stdout_fh.write(chunk)
                            stdout_fh.flush()
                    else:
                        stderr_buf.extend(chunk)
                        if stderr_fh is not None:
                            stderr_fh.write(chunk)
                            stderr_fh.flush()
    finally:
        for fh in (stdout_fh, stderr_fh):
            if fh is not None:
                with suppress(OSError):
                    fh.close()
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        with suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=2.0)
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()

    wall_s = round(time.monotonic() - t0, 3)
    stdout_text = stdout_buf.decode("utf-8", errors="ignore")
    stderr_text = stderr_buf.decode("utf-8", errors="ignore")
    parsed = parse_agy_stream_json(stdout_text)
    tool_calls = parsed["tool_calls"]
    mcp_tools = sorted(
        {
            str(tc["name"])
            for tc in tool_calls
            if isinstance(tc.get("name"), str)
            and ("mcp" in tc["name"].lower() or "lemmata" in tc["name"].lower())
        }
    )
    if not timed_out and proc.returncode == 3 and "DEADLINE_EXCEEDED" in stderr_text:
        timed_out = True
    exit_code = 124 if (timed_out and proc.returncode != 3) else (proc.returncode if proc.returncode is not None else 1)
    return AgyRunResult(
        argv=argv,
        exit_code=exit_code,
        wall_seconds=wall_s,
        stdout=stdout_text,
        stderr=stderr_text,
        assistant_text=parsed["assistant_text"],
        conversation_id=parsed["conversation_id"],
        reported_model=parsed["reported_model"],
        status=parsed["status"],
        num_turns=parsed["num_turns"],
        reported_duration_seconds=parsed["reported_duration_seconds"],
        usage=parsed["usage"],
        tool_calls=tool_calls,
        mcp_tools_used=mcp_tools,
        raw_event_count=parsed["raw_event_count"],
        timed_out=timed_out,
    )
