"""Unified lean high-level intent MCP server (`lemmata-mcp`).

Assembles the 14 local physics workflow tools plus auto-gated `cluster_jobs` from
focused domain modules (`mcp_verify`, `mcp_compute`, `mcp_knowledge`).
"""

from __future__ import annotations

import functools
import inspect
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from lemmata_core import TraceOutcome, create_mcp_server, emit_trace, sanitize_detail

from lemmata_cli.mcp_compute import register_compute_tools
from lemmata_cli.mcp_knowledge import register_knowledge_tools
from lemmata_cli.mcp_schemas import (
    ArtifactInput,
    ArtifactRoleLiteral,
    BatchClaimInput,
    BatchEdgeInput,
    CardTemplateLiteral,
    ClaimKindLiteral,
    ClaimPriorityLiteral,
    EdgeKindLiteral,
    EpistemicStatusLiteral,
    InlineEdgeInput,
    RefactorOperationInput,
    UpdateNodeFieldsInput,
)
from lemmata_cli.mcp_verify import register_verify_tools
from lemmata_cli.workbench_service import detect_configured_clusters

_RESULT_SUMMARY_KEYS: tuple[str, ...] = (
    "error",
    "error_type",
    "status",
    "passed",
    "claim_id",
    "run_id",
    "proposal_id",
    "count",
    "total",
    "skipped",
)


def _bind_tool_arguments(
    sig: inspect.Signature, args: tuple[Any, ...], kwargs: dict[str, Any]
) -> dict[str, Any]:
    try:
        bound = sig.bind_partial(*args, **kwargs)
        return dict(bound.arguments)
    except TypeError:
        return dict(kwargs)


def _extract_tool_workspace(
    bound_args: dict[str, Any], default_root: Path
) -> str:
    ws = bound_args.get("workspace")
    if isinstance(ws, str) and ws.strip():
        return ws.strip()
    if isinstance(ws, Path):
        return str(ws)
    return str(default_root)


def _summarize_mcp_result(result: Any) -> tuple[TraceOutcome, dict[str, Any]]:
    if isinstance(result, dict):
        outcome: TraceOutcome = "error" if result.get("error") else "ok"
        summary: dict[str, Any] = {}
        for key in _RESULT_SUMMARY_KEYS:
            if key in result:
                summary[key] = sanitize_detail(result[key])
        if "passed" not in summary and isinstance(result.get("receipt"), dict):
            receipt_passed = result["receipt"].get("passed")
            if isinstance(receipt_passed, bool):
                summary["passed"] = receipt_passed
        return outcome, summary
    return "ok", {"result_type": type(result).__name__}


def _emit_mcp_outcome(
    *,
    event_name: str,
    started_at: float,
    workspace: str,
    args_summary: Any,
    result: Any = None,
    error: Exception | None = None,
) -> None:
    elapsed_ms = (time.perf_counter() - started_at) * 1000.0
    if error is not None:
        emit_trace(
            "mcp",
            event_name,
            "error",
            duration_ms=elapsed_ms,
            workspace=workspace,
            detail={
                "args": args_summary,
                "error_type": type(error).__name__,
                "error": str(error),
            },
        )
        return
    outcome, res_summary = _summarize_mcp_result(result)
    emit_trace(
        "mcp",
        event_name,
        outcome,
        duration_ms=elapsed_ms,
        workspace=workspace,
        detail={"args": args_summary, "result": res_summary},
    )


def _wrap_mcp_tool(
    fn: Callable[..., Any], *, tool_name: str, default_root: Path
) -> Callable[..., Any]:
    sig = inspect.signature(fn)
    event_name = f"mcp.{tool_name}"

    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def _async_wrapped(*args: Any, **kwargs: Any) -> Any:
            bound_args = _bind_tool_arguments(sig, args, kwargs)
            workspace = _extract_tool_workspace(bound_args, default_root)
            args_summary = sanitize_detail(bound_args)
            t0 = time.perf_counter()
            try:
                result = await fn(*args, **kwargs)
            except Exception as exc:
                _emit_mcp_outcome(
                    event_name=event_name,
                    started_at=t0,
                    workspace=workspace,
                    args_summary=args_summary,
                    error=exc,
                )
                raise
            _emit_mcp_outcome(
                event_name=event_name,
                started_at=t0,
                workspace=workspace,
                args_summary=args_summary,
                result=result,
            )
            return result

        return _async_wrapped

    @functools.wraps(fn)
    def _sync_wrapped(*args: Any, **kwargs: Any) -> Any:
        bound_args = _bind_tool_arguments(sig, args, kwargs)
        workspace = _extract_tool_workspace(bound_args, default_root)
        args_summary = sanitize_detail(bound_args)
        t0 = time.perf_counter()
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            _emit_mcp_outcome(
                event_name=event_name,
                started_at=t0,
                workspace=workspace,
                args_summary=args_summary,
                error=exc,
            )
            raise
        _emit_mcp_outcome(
            event_name=event_name,
            started_at=t0,
            workspace=workspace,
            args_summary=args_summary,
            result=result,
        )
        return result

    return _sync_wrapped


class _TelemetryMcpProxy:
    def __init__(self, mcp: Any, default_root: Path) -> None:
        self._mcp = mcp
        self._default_root = default_root

    def tool(self, *decorator_args: Any, **decorator_kwargs: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        inner_decorator = self._mcp.tool(*decorator_args, **decorator_kwargs)
        explicit_name = (
            decorator_kwargs.get("name")
            if isinstance(decorator_kwargs.get("name"), str)
            else (decorator_args[0] if decorator_args and isinstance(decorator_args[0], str) else None)
        )

        def _register(fn: Callable[..., Any]) -> Callable[..., Any]:
            tool_name = explicit_name or getattr(fn, "__name__", "unknown")
            wrapped = _wrap_mcp_tool(fn, tool_name=tool_name, default_root=self._default_root)
            inner_decorator(wrapped)
            return wrapped

        return _register

    def __getattr__(self, name: str) -> Any:
        return getattr(self._mcp, name)


def build_workbench_mcp_server(
    default_workspace: Path | None = None,
    *,
    include_cluster_tool: bool | None = None,
) -> Any:
    """Build the lean high-level intent MCP server (`lemmata-mcp`)."""
    default_root = (
        default_workspace.expanduser().resolve()
        if default_workspace is not None
        else Path(
            os.environ.get("LEMMATA_PROJECT_ROOT")
            or os.environ.get("ACPIRA_WORKSPACE")
            or Path.cwd()
        ).resolve()
    )
    cluster_configured = (
        include_cluster_tool
        if include_cluster_tool is not None
        else bool(detect_configured_clusters(default_root))
    )
    mcp = create_mcp_server(
        "lemmata",
        instructions=(
            "High-level computational and theoretical physics workbench. "
            "Use these tools silently under the hood and present pure physics prose, equations, and figures to the researcher. "
            "Knowledge Graph contract: node kinds are assumption|analytic|numeric|question (default numeric); "
            "each claim carries a 1-2 sentence summary rendered verbatim in Micro view and grounded ArtifactRef pointers "
            "(file, line_start, line_end, role, label, anchor); "
            "statuses are proposed|verified|stale|refuted|superseded|quarantined; "
            "numeric checks retain proposed status with the selected receipt and convention pin; "
            "automatic numeric verified status requires independent review of the exact statement, observable, regime, and current evidence; "
            "assumption/analytic may be verified with a grounded workspace artifact; question can never be verified; "
            "priorities are core|supporting|exploratory|archived (orthogonal to status); "
            "card templates (optional) are statement_only|regime_summary|figure_split|figure_wide|figure_focus; "
            "edge kinds are supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites; "
            "staleness flows target->source for depends_on/assumes/derived_from/valid_in, source->target for supports, "
            "figure --visualizes--> claim (staleness claim->figure); new_claim --supersedes--> old_claim."
        ),
    )

    instrumented = _TelemetryMcpProxy(mcp, default_root)
    register_verify_tools(instrumented, default_root)
    register_compute_tools(instrumented, default_root, cluster_configured=cluster_configured)
    register_knowledge_tools(instrumented, default_root)
    return mcp


def main() -> None:
    """Run the unified `lemmata-mcp` server over stdio."""
    server = build_workbench_mcp_server()
    server.run(transport="stdio")


__all__ = [
    "ArtifactInput",
    "ArtifactRoleLiteral",
    "BatchClaimInput",
    "BatchEdgeInput",
    "CardTemplateLiteral",
    "ClaimKindLiteral",
    "ClaimPriorityLiteral",
    "EdgeKindLiteral",
    "EpistemicStatusLiteral",
    "InlineEdgeInput",
    "RefactorOperationInput",
    "UpdateNodeFieldsInput",
    "build_workbench_mcp_server",
    "main",
]


if __name__ == "__main__":
    main()
