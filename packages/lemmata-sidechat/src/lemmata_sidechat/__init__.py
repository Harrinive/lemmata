"""Recursive artifact-anchored, prompt-cache-safe Side-Chat Tree (`lemmata-sidechat`)."""

from lemmata_sidechat.mcp_server import build_mcp_server
from lemmata_sidechat.tree import (
    BranchStalenessStatus,
    SideChatTree,
    SideChatTreeStore,
    ToolAccessDecision,
    parse_artifact_anchor,
    validate_tree_id,
)

__all__ = [
    "BranchStalenessStatus",
    "SideChatTree",
    "SideChatTreeStore",
    "ToolAccessDecision",
    "build_mcp_server",
    "parse_artifact_anchor",
    "validate_tree_id",
]
