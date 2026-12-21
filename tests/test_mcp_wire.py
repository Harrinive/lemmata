"""Real subprocess stdio JSON-RPC 2.0 wire tests for every lemmata MCP server.

Spawns each actual MCP server executable in an isolated `tmp_path` working directory,
exchanges real newline-delimited JSON-RPC 2.0 MCP handshake frames (`initialize`,
`notifications/initialized`, `tools/list`, and a read-only `tools/call`), and verifies
clean initialization within 10s, exact advertised tool names, and clean exit on stdin EOF.
"""

from __future__ import annotations

import importlib.util
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.integration

INIT_TIMEOUT_SECONDS = 10.0
EOF_TIMEOUT_SECONDS = 10.0
PROTOCOL_VERSION = "2024-11-05"


@dataclass(frozen=True)
class McpServerSpec:
    executable: str
    expected_tools: frozenset[str]
    smoke_tool: str
    smoke_args: dict[str, Any]
    module_probe: str
    optional_tools: frozenset[str] = frozenset()


MCP_SERVER_SPECS: list[McpServerSpec] = [
    McpServerSpec(
        executable="lemmata-runs-mcp",
        expected_tools=frozenset(
            {
                "list_runs",
                "get_run",
                "log_run",
                "diff_sweep",
                "pin_run",
                "register_figure",
                "trace_figure",
                "inspect_hdf5_datasets",
                "read_hdf5_slice",
                "validate_sillon_bundle",
            }
        ),
        smoke_tool="list_runs",
        smoke_args={},
        module_probe="lemmata_runs.mcp_server",
    ),
    McpServerSpec(
        executable="lemmata-verify-mcp",
        expected_tools=frozenset(
            {
                "verify_contract",
                "check_conventions",
                "check_matrix_invariants",
                "check_convergence",
                "check_backtracks",
                "lookup_arxiv",
                "lookup_doi",
                "search_zotero",
                "audit_latex_provenance",
            }
        ),
        smoke_tool="check_convergence",
        smoke_args={"values_by_param": {"15": 4.21, "30": 4.20001, "50": 4.200001}, "tol": 1e-4},
        module_probe="lemmata_verify.mcp_server",
    ),
    McpServerSpec(
        executable="lemmata-gc-mcp",
        expected_tools=frozenset(
            {
                "plan_cleanup",
                "execute_cleanup",
                "restore_trash",
                "list_trash",
                "purge_expired_trash",
                "check_worktree_safety",
                "collect_protected_references",
            }
        ),
        smoke_tool="list_trash",
        smoke_args={},
        module_probe="lemmata_gc.mcp_server",
    ),
    McpServerSpec(
        executable="lemmata-hpc-mcp",
        expected_tools=frozenset(
            {
                "validate_sbatch",
                "plan_selective_pull",
                "check_circuit_breaker",
                "reset_circuit_breaker",
                "submit_job",
                "job_status",
                "cancel_job",
                "list_cluster_profiles",
            }
        ),
        smoke_tool="list_cluster_profiles",
        smoke_args={},
        module_probe="lemmata_hpc.mcp_server",
    ),
    McpServerSpec(
        executable="lemmata-kg-mcp",
        expected_tools=frozenset(
            {
                "upsert_claim",
                "add_edge",
                "get_claim",
                "list_claims",
                "propagate_staleness",
                "refute_claim",
                "slice_cone",
                "propose_refactor",
                "apply_proposal",
                "verify_event_log",
                "rebuild_index",
            }
        ),
        smoke_tool="list_claims",
        smoke_args={},
        module_probe="lemmata_kg.mcp_server",
    ),
    McpServerSpec(
        executable="lemmata-sidechat-mcp",
        expected_tools=frozenset(
            {
                "create_tree",
                "spawn_sidechat",
                "append_turn",
                "assemble_prompt",
                "toggle_context_edge",
                "set_fold_state",
                "distill_draft",
                "promote_to_claim",
                "cascade_delete",
                "get_tree",
            }
        ),
        smoke_tool="get_tree",
        smoke_args={"tree_or_branch_id": "nonexistent-tree"},
        module_probe="lemmata_sidechat.mcp_server",
    ),
    McpServerSpec(
        executable="lemmata-mcp",
        expected_tools=frozenset(
            {
                "check_conventions_and_backtracks",
                "verify_physics",
                "log_study_run",
                "inspect_studies",
                "record_claim",
                "record_claims_batch",
                "survey_research_corpus",
                "audit_knowledge_structure",
                "query_knowledge",
                "propose_knowledge_refactor",
                "ground_citation",
                "plan_safe_cleanup",
                "execute_safe_cleanup",
            }
        ),
        smoke_tool="inspect_studies",
        smoke_args={},
        module_probe="lemmata_cli.workbench_mcp",
        optional_tools=frozenset({"cluster_jobs"}),
    ),
]


def _resolve_mcp_executable(executable: str) -> Path:
    """Resolve an MCP server script inside the active Python environment or PATH."""
    candidate = Path(sys.executable).resolve().parent / executable
    if candidate.is_file():
        return candidate
    found = shutil.which(executable)
    if found is not None:
        return Path(found)
    pytest.fail(f"MCP executable {executable!r} not found in {candidate.parent} or PATH")


class _StdioJsonRpcClient:
    """Minimal newline-delimited JSON-RPC 2.0 client over real subprocess stdio pipes."""

    def __init__(self, executable: Path, cwd: Path, *, set_project_root: bool = True) -> None:
        env = dict(os.environ)
        if set_project_root:
            env["LEMMATA_PROJECT_ROOT"] = str(cwd)
        else:
            env.pop("LEMMATA_PROJECT_ROOT", None)
            env.pop("ACPIRA_WORKSPACE", None)
        env["PYTHONUNBUFFERED"] = "1"
        self.proc = subprocess.Popen(
            [str(executable)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            cwd=str(cwd),
            env=env,
        )
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._stderr_chunks: list[str] = []

        self._stdout_thread = threading.Thread(target=self._pump_stdout, daemon=True)
        self._stderr_thread = threading.Thread(target=self._pump_stderr, daemon=True)
        self._stdout_thread.start()
        self._stderr_thread.start()

    def _pump_stdout(self) -> None:
        assert self.proc.stdout is not None
        try:
            for line in self.proc.stdout:
                self._lines.put(line)
        finally:
            self._lines.put(None)

    def _pump_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            self._stderr_chunks.append(line)

    @property
    def stderr_text(self) -> str:
        return "".join(self._stderr_chunks)

    def send(self, payload: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()

    def request(
        self,
        req_id: int,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float = INIT_TIMEOUT_SECONDS,
    ) -> dict[str, Any]:
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)

        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"Timed out waiting for JSON-RPC response id={req_id} ({method}). "
                    f"stderr={self.stderr_text!r}"
                )
            try:
                raw = self._lines.get(timeout=remaining)
            except queue.Empty as exc:
                raise TimeoutError(
                    f"Timed out reading stdout for id={req_id} ({method}). "
                    f"stderr={self.stderr_text!r}"
                ) from exc

            if raw is None:
                raise EOFError(
                    f"MCP server closed stdout before replying to id={req_id} ({method}); "
                    f"returncode={self.proc.poll()}, stderr={self.stderr_text!r}"
                )
            stripped = raw.strip()
            if not stripped:
                continue
            msg = json.loads(stripped)
            if isinstance(msg, dict) and msg.get("id") == req_id:
                return msg

    def close_and_wait(self, timeout: float = EOF_TIMEOUT_SECONDS) -> int:
        if self.proc.stdin is not None and not self.proc.stdin.closed:
            self.proc.stdin.close()
        try:
            rc = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
            raise
        self._stdout_thread.join(timeout=2)
        self._stderr_thread.join(timeout=2)
        return rc

    def terminate_if_running(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=5)


@pytest.mark.parametrize("spec", MCP_SERVER_SPECS, ids=[s.executable for s in MCP_SERVER_SPECS])
def test_mcp_server_stdio_handshake_tools_and_clean_eof(
    spec: McpServerSpec, tmp_path: Path
) -> None:
    """Spawn each MCP server over real stdio, run MCP handshake + tools/list, and verify clean EOF exit."""
    if importlib.util.find_spec(spec.module_probe) is None:
        pytest.skip(f"{spec.module_probe} is not installed/implemented yet")

    exe = _resolve_mcp_executable(spec.executable)
    client = _StdioJsonRpcClient(exe, cwd=tmp_path)
    try:
        # 1. MCP initialize handshake within 10s
        t0 = time.monotonic()
        init_resp = client.request(
            1,
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "lemmata-qa-verifier", "version": "0.1.0"},
            },
            timeout=INIT_TIMEOUT_SECONDS,
        )
        elapsed = time.monotonic() - t0
        assert elapsed < INIT_TIMEOUT_SECONDS, (
            f"{spec.executable} took {elapsed:.2f}s to initialize (limit {INIT_TIMEOUT_SECONDS}s)"
        )
        assert init_resp.get("jsonrpc") == "2.0"
        assert "error" not in init_resp, f"Initialize error from {spec.executable}: {init_resp}"
        init_result = init_resp["result"]
        assert "protocolVersion" in init_result
        assert "serverInfo" in init_result
        assert "tools" in init_result.get("capabilities", {})

        # 2. Client initialized notification
        client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

        # 3. tools/list discovery
        list_resp = client.request(2, "tools/list", {}, timeout=INIT_TIMEOUT_SECONDS)
        assert "error" not in list_resp, f"tools/list error from {spec.executable}: {list_resp}"
        tools = list_resp["result"]["tools"]
        advertised = {tool["name"] for tool in tools}
        missing = spec.expected_tools - advertised
        unexpected = advertised - (spec.expected_tools | spec.optional_tools)
        assert not missing and not unexpected, (
            f"{spec.executable} tool mismatch.\n"
            f"  missing:    {sorted(missing)}\n"
            f"  unexpected: {sorted(unexpected)}"
        )
        for tool in tools:
            assert isinstance(tool.get("description"), str) and tool["description"].strip()
            assert isinstance(tool.get("inputSchema"), dict)

        # 4. Live read-only tools/call over JSON-RPC wire
        args = dict(spec.smoke_args)
        if spec.executable == "lemmata-gc-mcp":
            args["workspace_root"] = str(tmp_path)
        elif spec.executable in {"lemmata-kg-mcp", "lemmata-sidechat-mcp"}:
            args["project_root"] = str(tmp_path)

        call_resp = client.request(
            3,
            "tools/call",
            {"name": spec.smoke_tool, "arguments": args},
            timeout=INIT_TIMEOUT_SECONDS,
        )
        assert "error" not in call_resp, f"tools/call error from {spec.executable}: {call_resp}"
        call_result = call_resp["result"]
        assert call_result.get("isError") is not True, (
            f"Smoke tool {spec.smoke_tool} returned isError=True on {spec.executable}: {call_result}"
        )

        # 5. Clean exit on stdin EOF
        exit_code = client.close_and_wait(timeout=EOF_TIMEOUT_SECONDS)
        assert exit_code == 0, (
            f"{spec.executable} exited with non-zero code {exit_code} on stdin EOF; "
            f"stderr={client.stderr_text!r}"
        )
    finally:
        client.terminate_if_running()


@pytest.mark.parametrize("spec", MCP_SERVER_SPECS, ids=[s.executable for s in MCP_SERVER_SPECS])
def test_mcp_server_initializes_from_readonly_cwd(
    spec: McpServerSpec, tmp_path: Path
) -> None:
    """Verify every MCP server passes initialize + tools/list from a read-only frozen plugin dir."""
    if importlib.util.find_spec(spec.module_probe) is None:
        pytest.skip(f"{spec.module_probe} is not installed/implemented yet")

    ro_dir = tmp_path / "frozen_plugin_dir"
    ro_dir.mkdir()
    ro_dir.chmod(0o555)
    exe = _resolve_mcp_executable(spec.executable)
    client = _StdioJsonRpcClient(exe, cwd=ro_dir, set_project_root=False)
    try:
        init_resp = client.request(
            1,
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "acpira-plugin-check", "version": "2.2.2"},
            },
            timeout=INIT_TIMEOUT_SECONDS,
        )
        assert "error" not in init_resp, f"Initialize error from {spec.executable}: {init_resp}"
        client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        list_resp = client.request(2, "tools/list", {}, timeout=INIT_TIMEOUT_SECONDS)
        assert "error" not in list_resp, f"tools/list error from {spec.executable}: {list_resp}"
        advertised = {tool["name"] for tool in list_resp["result"]["tools"]}
        assert spec.expected_tools.issubset(advertised)
        assert advertised.issubset(spec.expected_tools | spec.optional_tools)
        assert client.close_and_wait(timeout=EOF_TIMEOUT_SECONDS) == 0
    finally:
        client.terminate_if_running()
        ro_dir.chmod(0o755)
