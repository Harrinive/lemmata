"""Dual-major MCP server factory compatible with mcp 2.x (MCPServer) and 1.x (FastMCP)."""

from __future__ import annotations

from typing import Any


def create_mcp_server(name: str, *, instructions: str | None = None) -> Any:
    """Create an MCP server compatible with both `mcp` 2.x and 1.x."""
    try:
        from mcp.server import MCPServer

        return MCPServer(name=name, instructions=instructions)
    except ImportError:
        from mcp.server.fastmcp import FastMCP  # type: ignore[attr-defined]

        return FastMCP(name=name, instructions=instructions)
