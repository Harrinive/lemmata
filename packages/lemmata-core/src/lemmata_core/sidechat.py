"""Recursive artifact-anchored Side-Chat Tree contracts (Stage 2.2)."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class ContextMode(StrEnum):
    """Three-mode context inheritance preserving prompt-cache prefixes."""

    PREFIX_FORK = "prefix_fork"
    ASYMMETRIC_SUMMARY = "asymmetric_summary"
    ANCHOR_ONLY = "anchor_only"


class SideChatAccessMode(StrEnum):
    READ_ONLY = "read_only"
    SNAPSHOT_WRITE = "snapshot_write"


class ArtifactAnchor(BaseModel):
    """Exact anchor binding a side-chat branch to a chat turn or scientific artifact."""

    kind: Literal["turn", "file_span", "equation", "hdf5_slice", "run_card", "claim", "plot"]
    target: str  # e.g. "paper/theory.tex#L42-L50", "runs/chi.h5#/spectrum", "run:R01", "claim:C04"
    excerpt: str = ""
    sha256: str | None = None


class SideChatTurn(BaseModel):
    turn_index: int
    role: Literal["user", "assistant", "tool"]
    content: str
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


class SideChatNode(BaseModel):
    """One node in an arbitrary-depth recursive side-chat tree."""

    id: str
    parent_id: str | None = None
    parent_turn_index: int | None = None
    depth: int = 0
    title: str
    anchor: ArtifactAnchor | None = None
    context_mode: ContextMode = ContextMode.PREFIX_FORK
    access_mode: SideChatAccessMode = SideChatAccessMode.READ_ONLY
    fold_state: Literal["dot", "capsule", "expanded"] = "expanded"
    disconnected_ancestors: list[str] = Field(default_factory=list)
    turns: list[SideChatTurn] = Field(default_factory=list)
    parent_content_sha256: str | None = None
    stale_against_parent: bool = False
    promoted_claim_id: str | None = None
    closed: bool = False
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


class DistillDraft(BaseModel):
    """Draft-only takeaway merge-back (never silently overwrites parent thread)."""

    source_branch_id: str
    target_parent_id: str | None
    bullets: list[str] = Field(default_factory=list)
    quoted_markdown: str = ""
    draft_only: bool = True
    suggested_claim_title: str | None = None


@runtime_checkable
class SideChatTreeAdapter(Protocol):
    """Adapter boundary for recursive, prompt-cache-safe side-chat trees."""

    adapter_id: str

    def create_root(self, title: str, *, initial_turns: list[SideChatTurn] | None = None) -> SideChatNode: ...

    def spawn_branch(
        self,
        parent_id: str,
        title: str,
        *,
        parent_turn_index: int | None = None,
        anchor: ArtifactAnchor | None = None,
        context_mode: ContextMode = ContextMode.PREFIX_FORK,
    ) -> SideChatNode: ...

    def assemble_prompt_prefix(self, branch_id: str, *, static_system_prompt: str) -> dict[str, Any]: ...

    def distill_to_draft(self, branch_id: str, bullets: list[str]) -> DistillDraft: ...

    def cascade_delete(self, branch_id: str) -> list[str]: ...
