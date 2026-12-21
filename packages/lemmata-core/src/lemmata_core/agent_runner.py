"""Unified headless CLI agent runner (`claude` and `codex`) and stream-JSON parser."""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

AgentBackend = Literal["claude", "codex"]
_DEFAULT_CODEX_MODEL = os.environ.get("LEMMATA_CODEX_MODEL", "").strip()


@dataclass(frozen=True)
class AgentInvocationResult:
    """Captured stdout, stderr, exit status, and wall time of one headless CLI call."""

    exit_code: int
    stdout: str
    stderr: str
    wall_seconds: float


class AgentRunner(Protocol):
    def __call__(
        self,
        argv: list[str],
        cwd: Path,
        env: dict[str, str],
        timeout_s: int,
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
                f"model_reasoning_effort={json.dumps(reasoning_effort)}",
                "--skip-git-repo-check",
                "--json",
                "-C",
                str(root),
            ]
        )
        if allow_unsafe_bypass:
            argv.extend(
                ["-c", 'approval_policy="never"', "--dangerously-bypass-approvals-and-sandbox"]
            )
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

    raise ValueError(f"Unsupported backend: {backend!r}")


def build_structured_json_command(
    backend: AgentBackend,
    *,
    schema_json: str | None = None,
    schema_path: Path | None = None,
    model: str | None = None,
    effort: str = "low",
) -> list[str]:
    """Build a tool-disabled structured JSON extraction CLI invocation."""
    if backend == "claude":
        if schema_json is None:
            raise ValueError("claude structured JSON command requires schema_json")
        return [
            "claude",
            "-p",
            "--model",
            model or "haiku",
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
        ]
        if model:
            argv.extend(["-m", model])
        argv.append("-")
        return argv
    raise ValueError(f"Unsupported backend: {backend!r}")


def run_agent_subprocess(
    argv: Sequence[str],
    cwd: Path,
    env: Mapping[str, str] | None = None,
    timeout_s: int = 300,
    *,
    input_text: str | None = None,
) -> AgentInvocationResult:
    """Invoke a headless CLI agent in `cwd` and capture stdout, stderr, and wall time."""
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            list(argv),
            input=input_text,
            cwd=cwd,
            env=dict(env) if env is not None else None,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        return AgentInvocationResult(
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            wall_seconds=time.perf_counter() - t0,
        )
    except subprocess.TimeoutExpired as exc:
        raw_out = (
            exc.stdout.decode("utf-8", errors="ignore")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        )
        return AgentInvocationResult(
            exit_code=124,
            stdout=raw_out,
            stderr=f"Timeout after {timeout_s}s",
            wall_seconds=time.perf_counter() - t0,
        )
    except FileNotFoundError as exc:
        return AgentInvocationResult(
            exit_code=127,
            stdout="",
            stderr=f"CLI binary not found: {exc}",
            wall_seconds=time.perf_counter() - t0,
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
