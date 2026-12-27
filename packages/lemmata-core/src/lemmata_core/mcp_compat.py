"""Dual-major MCP server factory compatible with mcp 2.x (MCPServer) and 1.x (FastMCP)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def create_mcp_server(name: str, *, instructions: str | None = None) -> Any:
    """Create an MCP server compatible with both `mcp` 2.x and 1.x."""
    try:
        from mcp.server import MCPServer

        server_type: Any = MCPServer
    except ImportError:
        from mcp.server.fastmcp import FastMCP  # type: ignore[attr-defined]

        server_type = FastMCP

    class StrictServer(server_type):
        def add_tool(
            self, fn: Callable[..., Any], name: str | None = None, *args: Any, **kwargs: Any
        ) -> None:
            super().add_tool(fn, name, *args, **kwargs)
            tool = self._tool_manager.get_tool(name or fn.__name__)
            if tool is None:
                raise RuntimeError(f"Failed to register {name or fn.__name__}")
            arguments = tool.fn_metadata.arg_model
            arguments.model_config["extra"] = "forbid"
            arguments.model_rebuild(force=True)
            tool.parameters["additionalProperties"] = False

    return StrictServer(name=name, instructions=instructions)
