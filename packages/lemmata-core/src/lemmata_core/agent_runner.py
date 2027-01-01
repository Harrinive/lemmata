"""Unified headless CLI agent runner (`claude`, `codex`, and `agy`) and stream-JSON parser."""

from __future__ import annotations

import json
import os
import selectors
import signal
import subprocess
import threading
import time
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Any, Literal, Protocol

AgentBackend = Literal["claude", "codex", "agy"]
_DEFAULT_CODEX_MODEL = os.environ.get("LEMMATA_CODEX_MODEL", "").strip()
_DEFAULT_AGY_MODEL = os.environ.get("LEMMATA_AGY_MODEL", "gemini-4-neon-high").strip()


@dataclass(frozen=True)
class AgentInvocationResult:
    """Captured stdout, stderr, exit status, and wall time of one headless CLI call."""

    exit_code: int
    stdout: str
    stderr: str
    wall_seconds: float
    stdout_truncated: bool = False
    stderr_truncated: bool = False


class AgentRunner(Protocol):
    def __call__(
        self,
        argv: list[str],
        cwd: Path,
        env: dict[str, str],
        timeout_s: float,
    ) -> AgentInvocationResult: ...


def _toml_inline_table(mapping: Mapping[str, str]) -> str:
    pairs = [f"{k}={json.dumps(v)}" for k, v in mapping.items()]
    return "{" + ", ".join(pairs) + "}"


def build_agent_command(
    backend: AgentBackend,
    prompt: str,
    *,
    workspace_root: Path,
    model: str,
    system_context: str = "",
    mcp_config_path: Path | None = None,
    mcp_server_spec: Mapping[str, Any] | None = None,
    with_mcp: bool = True,
    allowed_tools: str | None = None,
    disallowed_tools: Sequence[str] = (),
    reasoning_effort: str = "high",
    max_turns: int | None = None,
    sandbox: Literal["read-only", "workspace-write"] = "workspace-write",
    allow_unsafe_bypass: bool = False,
) -> list[str]:
    """Build headless CLI argv for `claude` or `codex` with uniform MCP and tool wiring."""
    root = workspace_root.expanduser().resolve()
    if backend == "claude":
        argv = [
            "claude",
            "-p",
            prompt,
            "--model",
            model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
        ]
        if max_turns is not None and max_turns > 0:
            argv.extend(["--max-turns", str(max_turns)])
        if allow_unsafe_bypass:
            argv.extend(["--permission-mode", "bypassPermissions"])
        else:
            allowed = allowed_tools or ("Read,Glob,Grep,mcp__lemmata__*" if with_mcp else "Read,Glob,Grep")
            argv.extend(["--allowedTools", allowed])
        if with_mcp and mcp_config_path is not None:
            argv.extend(["--mcp-config", str(mcp_config_path), "--strict-mcp-config"])
        if disallowed_tools:
            argv.extend(["--disallowedTools", ",".join(disallowed_tools)])
        if system_context:
            argv.extend(["--append-system-prompt", system_context])
        return argv

    if backend == "codex":
        effective_model = _DEFAULT_CODEX_MODEL if model in ("sonnet", "haiku", "opus", "") else model
        full_prompt = f"{system_context}\n\n---\n\n{prompt}" if system_context else prompt
        argv = ["codex", "exec"]
        if effective_model:
            argv.extend(["-m", effective_model])
        argv.extend(
            [
                "-c",
                'approval_policy="never"',
                "-c",
                f"model_reasoning_effort={json.dumps(reasoning_effort)}",
                "--skip-git-repo-check",
                "--json",
                "-C",
                str(root),
            ]
        )
        if allow_unsafe_bypass:
            argv.append("--dangerously-bypass-approvals-and-sandbox")
        else:
            argv.extend(["--sandbox", sandbox])
        if with_mcp and mcp_server_spec is not None:
            argv.extend(
                [
                    "-c",
                    f"mcp_servers.lemmata.command={json.dumps(mcp_server_spec['command'])}",
                    "-c",
                    f"mcp_servers.lemmata.args={json.dumps(mcp_server_spec['args'])}",
                    "-c",
                    f"mcp_servers.lemmata.env={_toml_inline_table(mcp_server_spec['env'])}",
                ]
            )
        argv.append(full_prompt)
        return argv

    if backend == "agy":
        effective_model = (
            _DEFAULT_AGY_MODEL if model in ("sonnet", "haiku", "opus", "") else model
        )
        full_prompt = f"{system_context}\n\n---\n\n{prompt}" if system_context else prompt
        argv = [
            "agy",
            "-p",
            full_prompt,
            "--model",
            effective_model,
            "--output-format",
            "stream-json",
            "--no-server",
        ]
        if allow_unsafe_bypass:
            argv.append("--dangerously-skip-permissions")
        elif sandbox == "read-only":
            argv.extend(["--mode", "plan"])
        else:
            argv.extend(["--mode", "auto"])
        if reasoning_effort and not effective_model.endswith(("-low", "-medium", "-high", "-xhigh")):
            argv.extend(["--effort", reasoning_effort])
        return argv

    raise ValueError(f"Unsupported backend: {backend!r}")


def build_structured_json_command(
    backend: AgentBackend,
    *,
    prompt: str | None = None,
    schema_json: str | None = None,
    schema_path: Path | None = None,
    model: str | None = None,
    effort: str = "medium",
    timeout_s: float | None = None,
) -> list[str]:
    """Build a tool-disabled structured JSON extraction CLI invocation."""
    if backend == "claude":
        if schema_json is None:
            raise ValueError("claude structured JSON command requires schema_json")
        return [
            "claude",
            "-p",
            "--model",
            model or "sonnet",
            "--effort",
            effort,
            "--tools",
            "",
            "--bare",
            "--no-session-persistence",
            "--output-format",
            "json",
            "--json-schema",
            schema_json,
        ]
    if backend == "codex":
        if schema_path is None:
            raise ValueError("codex structured JSON command requires schema_path")
        argv = [
            "codex",
            "exec",
            "--ephemeral",
            "-s",
            "read-only",
            "--output-schema",
            str(schema_path),
            "--json",
            "-c",
            'approval_policy="never"',
        ]
        if effort:
            argv.extend(["-c", f"model_reasoning_effort={json.dumps(effort)}"])
        if model:
            argv.extend(["-m", model])
        argv.append("-")
        return argv
    if backend == "agy":
        effective_model = model or _DEFAULT_AGY_MODEL
        if effort in ("low", "medium") and effective_model == "gemini-4-neon-high":
            effective_model = f"gemini-4-neon-{effort}"
        argv = [
            "agy",
            "-p",
            prompt or "",
            "--model",
            effective_model,
            "--output-format",
            "json",
            "--json-schema",
            str(schema_path),
            "--disable-slash-commands",
            "--dangerously-skip-permissions",
            "--no-server",
        ]
        if effort and not effective_model.endswith(("-low", "-medium", "-high", "-xhigh")):
            argv.extend(["--effort", effort])
        if timeout_s is not None and timeout_s > 0:
            argv.extend(["--print-timeout", f"{max(10, int(timeout_s))}s"])
        return argv
    raise ValueError(f"Unsupported backend: {backend!r}")


_CAPTURE_BYTES = 256 * 1024
_CLEANUP_SECONDS = 1.0


def run_agent_subprocess(
    argv: Sequence[str],
    cwd: Path,
    env: Mapping[str, str] | None = None,
    timeout_s: float | None = None,
    *,
    input_text: str | None = None,
) -> AgentInvocationResult:
    """Run a POSIX-owned process group with bounded stream tails and cancellation.

    Descendants that deliberately create a new session and independently submitted
    scheduler jobs are outside this local process-group lifetime. Cleanup allows
    up to one additional second after the selected subprocess deadline. Main-thread
    supervisors forward SIGTERM after stopping their owned group; thread callers
    retain timeout/exception cleanup but cannot own process signal handlers.
    """
    t0 = time.monotonic()
    if timeout_s is None:
        raise ValueError("Choose an explicit timeout_s from the task estimate.")
    if timeout_s <= 0:
        return AgentInvocationResult(124, "", "No subprocess budget remaining", 0)
    if os.name != "posix":
        raise RuntimeError("Local agent process-group supervision requires a POSIX host.")
    try:
        proc = subprocess.Popen(
            list(argv), cwd=cwd, env=dict(env) if env is not None else None,
            stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
        )
    except FileNotFoundError as exc:
        return AgentInvocationResult(127, "", f"CLI binary not found: {exc}", time.monotonic() - t0)

    previous_sigterm = signal.getsignal(signal.SIGTERM)
    owns_sigterm = threading.current_thread() is threading.main_thread()

    def terminate(signum: int, frame: FrameType | None) -> None:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        if callable(previous_sigterm):
            previous_sigterm(signum, frame)
        elif previous_sigterm == signal.SIG_DFL:
            signal.signal(signal.SIGTERM, previous_sigterm)
            os.kill(os.getpid(), signum)

    tails = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = {"stdout": False, "stderr": False}
    timed_out = False
    pending_input = memoryview(input_text.encode() if input_text is not None else b"")
    try:
        if owns_sigterm and previous_sigterm != signal.SIG_IGN:
            signal.signal(signal.SIGTERM, terminate)
        with selectors.DefaultSelector() as selector:
            for stream, name in ((proc.stdout, "stdout"), (proc.stderr, "stderr")):
                assert stream is not None
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, name)
            if proc.stdin is not None:
                os.set_blocking(proc.stdin.fileno(), False)
                if pending_input:
                    selector.register(proc.stdin, selectors.EVENT_WRITE, "stdin")
                else:
                    proc.stdin.close()
            while selector.get_map() or proc.poll() is None:
                remaining = t0 + timeout_s - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                for key, _ in selector.select(min(remaining, .05)):
                    if key.data == "stdin":
                        try:
                            sent = os.write(key.fd, pending_input[:65536])
                            pending_input = pending_input[sent:]
                        except BrokenPipeError:
                            pending_input = memoryview(b"")
                        if not pending_input:
                            selector.unregister(key.fileobj)
                            assert proc.stdin is not None
                            proc.stdin.close()
                        continue
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    tail = tails[key.data]
                    tail.extend(chunk)
                    if len(tail) > _CAPTURE_BYTES:
                        truncated[key.data] = True
                        del tail[:-_CAPTURE_BYTES]
    finally:
        if owns_sigterm:
            signal.signal(signal.SIGTERM, previous_sigterm)
        # Own the whole ordinary descendant group, including children surviving a
        # successful direct parent's exit. Never signal the supervisor's group.
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        try:
            proc.wait(timeout=_CLEANUP_SECONDS)
        finally:
            for stream in (proc.stdout, proc.stderr, proc.stdin):
                if stream is not None:
                    stream.close()
    stdout = tails["stdout"].decode("utf-8", errors="ignore")
    stderr = tails["stderr"].decode("utf-8", errors="ignore")
    if timed_out:
        stderr = (f"Timeout after {timeout_s:g}s\n" + stderr)[-_CAPTURE_BYTES:]
    return AgentInvocationResult(
        124 if timed_out else proc.returncode, stdout, stderr, time.monotonic() - t0,
        stdout_truncated=truncated["stdout"], stderr_truncated=truncated["stderr"],
    )


def _extract_tool_result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    return ""


def _looks_like_mcp_error_payload(tool_name: str, result_text: str) -> bool:
    if not tool_name.startswith("mcp__"):
        return False
    stripped = result_text.strip()
    if not stripped.startswith("{"):
        return False
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return False
    return isinstance(parsed, dict) and bool(parsed.get("error"))


def parse_agent_stream_json(raw_jsonl: str) -> tuple[str, list[dict[str, Any]]]:
    """Parse headless `claude -p --output-format stream-json` or `codex exec --json` JSONL output."""
    assistant_chunks: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    tool_by_id: dict[str, dict[str, Any]] = {}
    tool_starts: dict[str, float] = {}

    for idx, line in enumerate(raw_jsonl.splitlines()):
        stripped = line.strip()
        if not stripped or not stripped.startswith("{"):
            continue
        try:
            ev = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue

        ev_type = str(ev.get("type") or "")
        if ev_type == "assistant":
            raw_msg = ev.get("message")
            msg: dict[str, Any] = raw_msg if isinstance(raw_msg, dict) else {}
            for block in msg.get("content") or []:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text" and block.get("text"):
                    assistant_chunks.append(str(block["text"]))
                elif btype == "tool_use":
                    tid = str(block.get("id") or f"tc-{idx}")
                    name = str(block.get("name") or "")
                    tc: dict[str, Any] = {
                        "id": tid,
                        "name": name,
                        "input": block.get("input"),
                        "duration_s": None,
                        "is_error": False,
                    }
                    tool_starts[tid] = float(ev.get("timestamp_ms", 0) or 0) / 1000.0
                    tool_calls.append(tc)
                    tool_by_id[tid] = tc
        elif ev_type == "user":
            raw_msg = ev.get("message")
            msg = raw_msg if isinstance(raw_msg, dict) else {}
            for block in msg.get("content") or []:
                if not isinstance(block, dict) or block.get("type") != "tool_result":
                    continue
                tid = str(block.get("tool_use_id") or "")
                tc_ref = tool_by_id.get(tid)
                if tc_ref is None:
                    continue
                t_end = float(ev.get("timestamp_ms", 0) or 0) / 1000.0
                t_start = tool_starts.get(tid, 0.0)
                if t_end > t_start > 0:
                    tc_ref["duration_s"] = round(t_end - t_start, 3)
                is_err = bool(block.get("is_error"))
                result_text = _extract_tool_result_text(block.get("content"))
                if not is_err and _looks_like_mcp_error_payload(tc_ref["name"], result_text):
                    is_err = True
                tc_ref["is_error"] = is_err
        elif ev_type == "result" and ev.get("result") and not assistant_chunks:
            assistant_chunks.append(str(ev["result"]))
        elif str(ev.get("event") or "") == "result" and isinstance(ev.get("result"), dict):
            resp = ev["result"].get("response")
            if isinstance(resp, str) and resp.strip() and not assistant_chunks:
                assistant_chunks.append(resp)
        elif str(ev.get("event") or "") == "step_update" and isinstance(ev.get("step_update"), dict):
            su = ev["step_update"]
            if str(su.get("step_type") or "") == "agent_response" and su.get("text_delta"):
                pass  # Final complete text is emitted in the `result` event.
            elif (
                str(su.get("step_type") or "") not in ("", "user_input", "agent_response", "thinking")
                and su.get("state") in ("DONE", "ERROR", "FAILED")
            ):
                tool_calls.append(
                    {
                        "id": f"agy-step-{su.get('step_index', idx)}",
                        "name": str(su.get("tool_name") or su.get("name") or su.get("step_type") or "tool"),
                        "input": None,
                        "duration_s": su.get("duration_seconds"),
                        "is_error": su.get("state") in ("ERROR", "FAILED"),
                    }
                )
        elif ev_type == "item.completed":
            item = ev.get("item")
            if not isinstance(item, dict):
                continue
            itype = str(item.get("type") or "")
            if itype in ("agent_message", "assistant_message", "message") and item.get("text"):
                assistant_chunks.append(str(item["text"]))
            elif itype == "mcp_tool_call":
                server = str(item.get("server") or "mcp")
                tool = str(item.get("tool") or "")
                full_name = f"mcp__{server}__{tool}" if tool else server
                result_obj = item.get("result")
                result_text = (
                    _extract_tool_result_text(result_obj.get("content"))
                    if isinstance(result_obj, dict)
                    else _extract_tool_result_text(result_obj)
                )
                is_err = bool(item.get("error")) or str(item.get("status") or "") == "failed"
                if not is_err and _looks_like_mcp_error_payload(full_name, result_text):
                    is_err = True
                tool_calls.append(
                    {
                        "id": str(item.get("id") or f"cx-mcp-{idx}"),
                        "name": full_name,
                        "input": item.get("arguments"),
                        "duration_s": item.get("duration_s"),
                        "is_error": is_err,
                    }
                )
            elif itype in ("command_execution", "tool_call", "function_call"):
                tool_calls.append(
                    {
                        "id": str(item.get("id") or f"cx-tc-{idx}"),
                        "name": str(item.get("tool") or item.get("name") or itype),
                        "input": item.get("arguments") or item.get("command") or item.get("input"),
                        "duration_s": item.get("duration_s"),
                        "is_error": str(item.get("status") or "") == "failed",
                    }
                )

    return "\n\n".join(c.strip() for c in assistant_chunks if c.strip()), tool_calls
