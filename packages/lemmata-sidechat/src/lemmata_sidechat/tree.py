"""Recursive artifact-anchored, prompt-cache-safe Side-Chat Tree engine (Stage 2.2).

Key invariants:
- Arbitrary-depth recursive branching anchored to chat turns (including mid-tool turns)
  or scientific artifacts (`theory.tex#L42`, `chi.h5#/spectrum`, `run:<id>`, `claim:<id>`).
- 3-mode prompt assembly (`PREFIX_FORK`, `ASYMMETRIC_SUMMARY`, `ANCHOR_ONLY`):
  `PREFIX_FORK` produces a byte-identical cached prefix (`cache_prefix_sha256`) matching
  the parent with zero changing session/branch IDs or access modes injected into the prefix.
- Context-edge toggling (`disconnect_ancestor` / `reconnect_ancestor`) + content-hashed
  upstream staleness detection (`check_branch_staleness`).
- Host-enforced read-only tool guard (`enforce_tool_access`) blocking mutating tools when
  `access_mode == READ_ONLY` without mutating the system prompt; explicit escalation to
  `SNAPSHOT_WRITE` requires recording a dirty-file snapshot hash (`escalate_to_write`).
- Draft-only merge-back (`distill_to_draft`) with XML-escaped safe quote block (never
  silently mutates parent turns) + Knowledge Graph promotion (`promote_to_claim`).
- Tree folding (`dot`/`capsule`/`expanded`), breadcrumbs, and bottom-up `cascade_delete`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from xml.sax.saxutils import escape as xml_escape

import yaml
from lemmata_core.models import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
)
from lemmata_core.sidechat import (
    ArtifactAnchor,
    ContextMode,
    DistillDraft,
    SideChatAccessMode,
    SideChatNode,
    SideChatTurn,
)
from lemmata_kg.engine import KnowledgeGraphEngine
from pydantic import BaseModel, Field

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_LINE_SPAN_RE = re.compile(r"^(?P<file>.+?)#L(?P<start>\d+)(?:-L?(?P<end>\d+))?$")


class SideChatTree(BaseModel):
    """Git-diffable serialized representation of one recursive side-chat tree."""

    schema_version: int = 1
    tree_id: str
    root_id: str
    nodes: dict[str, SideChatNode] = Field(default_factory=dict)
    write_snapshots: dict[str, str] = Field(default_factory=dict)
    updated_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


class ToolAccessDecision(BaseModel):
    """Host-side decision for whether a side-chat branch may invoke a tool."""

    allowed: bool
    branch_id: str
    tool_name: str
    is_mutating: bool
    access_mode: SideChatAccessMode
    snapshot_sha256: str | None = None
    reason: str = ""


class BranchStalenessStatus(BaseModel):
    """Upstream content-hash staleness check result for a side-chat branch."""

    branch_id: str
    parent_id: str | None
    stale: bool
    recorded_parent_sha256: str | None = None
    current_parent_sha256: str | None = None
    reason: str = ""


def validate_tree_id(identifier: str) -> str:
    if not identifier or ".." in identifier or not _SAFE_ID_RE.match(identifier):
        raise ValueError(
            f"Invalid side-chat identifier {identifier!r}: must match {_SAFE_ID_RE.pattern}"
        )
    return identifier


def parse_artifact_anchor(
    target: str,
    *,
    kind: Literal[
        "turn", "file_span", "equation", "hdf5_slice", "run_card", "claim", "plot"
    ]
    | None = None,
    excerpt: str = "",
    sha256: str | None = None,
) -> ArtifactAnchor:
    """Construct an `ArtifactAnchor`, inferring `kind` cleanly from target syntax when omitted."""
    inferred: Literal[
        "turn", "file_span", "equation", "hdf5_slice", "run_card", "claim", "plot"
    ]
    if kind is not None:
        inferred = kind
    else:
        lower = target.lower()
        if lower.startswith("claim:"):
            inferred = "claim"
        elif lower.startswith("run:"):
            inferred = "run_card"
        elif ".h5#" in lower or ".hdf5#" in lower or lower.endswith((".h5", ".hdf5")):
            inferred = "hdf5_slice"
        elif lower.endswith((".png", ".pdf", ".svg")):
            inferred = "plot"
        elif ".tex#" in lower or "\\begin{equation}" in excerpt:
            inferred = "equation"
        elif "#" in target:
            inferred = "file_span"
        else:
            inferred = "turn"
    return ArtifactAnchor(kind=inferred, target=target, excerpt=excerpt, sha256=sha256)


def _canonical_sha256(obj: Any) -> str:
    payload = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _format_anchor_message(anchor: ArtifactAnchor) -> dict[str, str]:
    header = f"[ANCHOR kind={anchor.kind} target={anchor.target}]"
    content = f"{header}\n{anchor.excerpt}" if anchor.excerpt else header
    return {"role": "user", "content": content}


def _compute_parent_slice_sha256(
    parent: SideChatNode, cutoff_turn_index: int | None
) -> str:
    if cutoff_turn_index is None:
        sliced_turns: list[SideChatTurn] = []
    else:
        sliced_turns = [t for t in parent.turns if t.turn_index <= cutoff_turn_index]
    payload = {
        "turns": [{"role": t.role, "content": t.content} for t in sliced_turns],
        "anchor": parent.anchor.model_dump(mode="json") if parent.anchor else None,
    }
    return _canonical_sha256(payload)


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _anchor_to_artifact_ref(anchor: ArtifactAnchor) -> ArtifactRef:
    if anchor.kind == "claim":
        return ArtifactRef(sha256=anchor.sha256)
    if anchor.kind == "run_card":
        run_id = anchor.target.split(":", 1)[1] if ":" in anchor.target else anchor.target
        return ArtifactRef(run_id=run_id, sha256=anchor.sha256)
    if anchor.kind == "hdf5_slice":
        if "#" in anchor.target:
            fpath, h5_path = anchor.target.split("#", 1)
            return ArtifactRef(file=fpath, hdf5_path=h5_path, sha256=anchor.sha256)
        return ArtifactRef(file=anchor.target, sha256=anchor.sha256)
    if anchor.kind in {"file_span", "equation", "plot"}:
        match = _LINE_SPAN_RE.match(anchor.target)
        if match:
            start = int(match.group("start"))
            end = int(match.group("end")) if match.group("end") else start
            return ArtifactRef(
                file=match.group("file"),
                line_start=start,
                line_end=end,
                sha256=anchor.sha256,
            )
        return ArtifactRef(file=anchor.target, sha256=anchor.sha256)
    return ArtifactRef(sha256=anchor.sha256)


class SideChatTreeStore:
    """Git-diffable recursive Side-Chat Tree store implementing `SideChatTreeAdapter`."""

    adapter_id: str = "lemmata-sidechat"

    def __init__(
        self,
        project_root: Path,
        *,
        sidechats_rel: str = ".research/sidechats",
    ) -> None:
        self.project_root = Path(project_root)
        self.sidechats_dir = self.project_root / sidechats_rel

    def tree_path(self, tree_id: str) -> Path:
        safe = validate_tree_id(tree_id)
        return self.sidechats_dir / f"{safe}.yaml"

    def _save_tree(self, tree: SideChatTree) -> Path:
        tree.updated_at = datetime.now(UTC).isoformat(timespec="seconds")
        path = self.tree_path(tree.tree_id)
        # Valid YAML 1.2 AND stdlib JSON: cleanly Git-diffable and readable by stdlib plugins.
        content = json.dumps(tree.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
        _atomic_write_text(path, content)
        return path

    def _load_tree_file(self, path: Path) -> SideChatTree:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return SideChatTree.model_validate(raw)

    def list_trees(self) -> list[SideChatTree]:
        if not self.sidechats_dir.exists():
            return []
        trees: list[SideChatTree] = []
        for path in sorted(self.sidechats_dir.glob("*.yaml")):
            trees.append(self._load_tree_file(path))
        return trees

    def get_tree(self, tree_or_branch_id: str) -> SideChatTree | None:
        """Load a tree by `tree_id` or by any `branch_id` contained within it."""
        direct = self.sidechats_dir / f"{tree_or_branch_id}.yaml"
        if _SAFE_ID_RE.match(tree_or_branch_id) and ".." not in tree_or_branch_id and direct.is_file():
            return self._load_tree_file(direct)
        for tree in self.list_trees():
            if tree.tree_id == tree_or_branch_id or tree_or_branch_id in tree.nodes:
                return tree
        return None

    def _require_tree_and_node(self, branch_id: str) -> tuple[SideChatTree, SideChatNode]:
        tree = self.get_tree(branch_id)
        if tree is None or branch_id not in tree.nodes:
            raise KeyError(f"Side-chat branch '{branch_id}' not found")
        return tree, tree.nodes[branch_id]

    def get_node(self, branch_id: str) -> SideChatNode | None:
        tree = self.get_tree(branch_id)
        if tree is None:
            return None
        return tree.nodes.get(branch_id)

    def create_root(
        self,
        title: str,
        *,
        initial_turns: list[SideChatTurn] | None = None,
        tree_id: str | None = None,
        node_id: str | None = None,
        anchor: ArtifactAnchor | None = None,
    ) -> SideChatNode:
        """Create a new side-chat tree with a Level-0 root conversation node."""
        tid = validate_tree_id(tree_id or f"tree-{uuid.uuid4().hex[:8]}")
        nid = validate_tree_id(node_id or f"{tid}-root")
        normalized_turns: list[SideChatTurn] = []
        for idx, turn in enumerate(initial_turns or []):
            normalized_turns.append(turn.model_copy(update={"turn_index": idx}))

        root = SideChatNode(
            id=nid,
            parent_id=None,
            parent_turn_index=None,
            depth=0,
            title=title,
            anchor=anchor,
            context_mode=ContextMode.PREFIX_FORK,
            access_mode=SideChatAccessMode.READ_ONLY,
            fold_state="expanded",
            turns=normalized_turns,
        )
        tree = SideChatTree(tree_id=tid, root_id=nid, nodes={nid: root})
        self._save_tree(tree)
        return root

    def spawn_branch(
        self,
        parent_id: str,
        title: str,
        *,
        parent_turn_index: int | None = None,
        anchor: ArtifactAnchor | None = None,
        context_mode: ContextMode = ContextMode.PREFIX_FORK,
        branch_id: str | None = None,
    ) -> SideChatNode:
        """Spawn a child side-chat branch at arbitrary depth from any turn or artifact anchor."""
        tree, parent = self._require_tree_and_node(parent_id)

        if parent_turn_index is None:
            cutoff = len(parent.turns) - 1 if parent.turns else None
        else:
            if parent.turns and not (0 <= parent_turn_index < len(parent.turns)):
                raise IndexError(
                    f"parent_turn_index {parent_turn_index} out of range for parent '{parent_id}' "
                    f"with {len(parent.turns)} turns"
                )
            cutoff = parent_turn_index

        bid = validate_tree_id(branch_id or f"sc-{uuid.uuid4().hex[:8]}")
        if bid in tree.nodes:
            raise ValueError(f"Branch id '{bid}' already exists in tree '{tree.tree_id}'")

        parent_hash = _compute_parent_slice_sha256(parent, cutoff)
        child = SideChatNode(
            id=bid,
            parent_id=parent.id,
            parent_turn_index=cutoff,
            depth=parent.depth + 1,
            title=title,
            anchor=anchor,
            context_mode=context_mode,
            access_mode=SideChatAccessMode.READ_ONLY,
            fold_state="expanded",
            parent_content_sha256=parent_hash,
            stale_against_parent=False,
        )
        tree.nodes[bid] = child
        self._save_tree(tree)
        return child

    def append_turn(
        self,
        branch_id: str,
        role: Literal["user", "assistant", "tool"],
        content: str,
    ) -> SideChatTurn:
        """Append a turn to a side-chat node."""
        tree, node = self._require_tree_and_node(branch_id)
        turn = SideChatTurn(
            turn_index=len(node.turns),
            role=role,
            content=content,
        )
        node.turns.append(turn)
        self._save_tree(tree)
        return turn

    def edit_turn(self, branch_id: str, turn_index: int, new_content: str) -> SideChatTurn:
        """Edit an existing turn's content (triggers upstream staleness on children branched after it)."""
        tree, node = self._require_tree_and_node(branch_id)
        if not (0 <= turn_index < len(node.turns)):
            raise IndexError(f"turn_index {turn_index} out of range for branch '{branch_id}'")
        updated = node.turns[turn_index].model_copy(update={"content": new_content})
        node.turns[turn_index] = updated
        self._save_tree(tree)
        return updated

    def _ancestor_chain(
        self, tree: SideChatTree, branch: SideChatNode
    ) -> list[tuple[SideChatNode, int | None]]:
        """Return ordered `(ancestor_node, cutoff_turn_index)` pairs from root down to `branch.parent`."""
        chain: list[tuple[SideChatNode, int | None]] = []
        curr = branch
        visited: set[str] = {branch.id}
        while curr.parent_id is not None:
            if curr.parent_id in visited:
                break
            parent = tree.nodes.get(curr.parent_id)
            if parent is None:
                break
            visited.add(parent.id)
            chain.append((parent, curr.parent_turn_index))
            curr = parent
        chain.reverse()
        return chain

    def _collect_active_ancestor_messages(
        self,
        tree: SideChatTree,
        branch: SideChatNode,
    ) -> list[dict[str, str]]:
        disconnected = set(branch.disconnected_ancestors)
        msgs: list[dict[str, str]] = []
        for anc, cutoff in self._ancestor_chain(tree, branch):
            if anc.id in disconnected:
                continue
            if anc.anchor is not None:
                msgs.append(_format_anchor_message(anc.anchor))
            if cutoff is not None:
                for turn in anc.turns:
                    if turn.turn_index <= cutoff:
                        msgs.append({"role": turn.role, "content": turn.content})
        return msgs

    def assemble_prompt_prefix(
        self,
        branch_id: str,
        *,
        static_system_prompt: str,
        recent_verbatim_turns: int = 2,
    ) -> dict[str, Any]:
        """Assemble prompt messages across the 3 context modes preserving KV-cache prefixes.

        CRITICAL INVARIANT (`claude-code#77306` fix):
        Under `PREFIX_FORK`, `prefix_messages` contains ONLY `static_system_prompt` and
        verbatim active ancestor messages — NEVER branch IDs, session IDs, timestamps, or
        `access_mode` flags — so `cache_prefix_sha256` is byte-identical to the parent's
        prefix!
        """
        tree, branch = self._require_tree_and_node(branch_id)
        staleness = self._compute_staleness(tree, branch)

        system_msg = {"role": "system", "content": static_system_prompt}
        own_tail: list[dict[str, str]] = []
        if branch.anchor is not None:
            own_tail.append(_format_anchor_message(branch.anchor))
        for turn in branch.turns:
            own_tail.append({"role": turn.role, "content": turn.content})

        if branch.context_mode == ContextMode.PREFIX_FORK:
            if branch.parent_id is None:
                # Level-0 root: its full turn stream IS the cached prefix children fork from.
                prefix_messages = [system_msg, *own_tail]
                tail_messages: list[dict[str, str]] = []
            else:
                anc_msgs = self._collect_active_ancestor_messages(tree, branch)
                prefix_messages = [system_msg, *anc_msgs]
                tail_messages = own_tail
        elif branch.context_mode == ContextMode.ASYMMETRIC_SUMMARY:
            prefix_messages = [system_msg]
            anc_msgs = self._collect_active_ancestor_messages(tree, branch)
            keep_recent = max(0, recent_verbatim_turns)
            if keep_recent == 0:
                older = anc_msgs
                recent: list[dict[str, str]] = []
            else:
                older = anc_msgs[:-keep_recent]
                recent = anc_msgs[-keep_recent:]
            tail_messages = []
            if older:
                condensed_lines = [
                    f"- ({m['role']}) {m['content'].splitlines()[0][:140]}"
                    for m in older
                ]
                tail_messages.append(
                    {
                        "role": "user",
                        "content": "[ANCESTOR SUMMARY]\n" + "\n".join(condensed_lines),
                    }
                )
            tail_messages.extend(recent)
            tail_messages.extend(own_tail)
        else:  # ContextMode.ANCHOR_ONLY
            prefix_messages = [system_msg]
            tail_messages = own_tail

        messages = [*prefix_messages, *tail_messages]
        prefix_bytes = json.dumps(
            prefix_messages, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")

        return {
            "branch_id": branch.id,
            "tree_id": tree.tree_id,
            "context_mode": branch.context_mode.value,
            "access_mode": branch.access_mode.value,
            "prefix_messages": prefix_messages,
            "tail_messages": tail_messages,
            "messages": messages,
            "cache_prefix_bytes_len": len(prefix_bytes),
            "cache_prefix_sha256": hashlib.sha256(prefix_bytes).hexdigest(),
            "full_messages_sha256": _canonical_sha256(messages),
            "disconnected_ancestors": list(branch.disconnected_ancestors),
            "stale_against_parent": staleness.stale,
        }

    def set_context_mode(self, branch_id: str, mode: ContextMode) -> SideChatNode:
        tree, branch = self._require_tree_and_node(branch_id)
        branch.context_mode = mode
        self._save_tree(tree)
        return branch

    def disconnect_ancestor(self, branch_id: str, ancestor_id: str) -> SideChatNode:
        """Toggle OFF context inheritance from a specific ancestor (`thoughtdag` edge toggle)."""
        tree, branch = self._require_tree_and_node(branch_id)
        if ancestor_id not in branch.disconnected_ancestors:
            branch.disconnected_ancestors = sorted(
                [*branch.disconnected_ancestors, ancestor_id]
            )
            self._save_tree(tree)
        return branch

    def reconnect_ancestor(self, branch_id: str, ancestor_id: str) -> SideChatNode:
        """Toggle ON context inheritance from a previously disconnected ancestor."""
        tree, branch = self._require_tree_and_node(branch_id)
        if ancestor_id in branch.disconnected_ancestors:
            branch.disconnected_ancestors = [
                a for a in branch.disconnected_ancestors if a != ancestor_id
            ]
            self._save_tree(tree)
        return branch

    def _compute_staleness(
        self, tree: SideChatTree, branch: SideChatNode
    ) -> BranchStalenessStatus:
        if branch.parent_id is None:
            return BranchStalenessStatus(
                branch_id=branch.id,
                parent_id=None,
                stale=False,
                reason="Root node has no upstream parent",
            )
        parent = tree.nodes.get(branch.parent_id)
        if parent is None:
            return BranchStalenessStatus(
                branch_id=branch.id,
                parent_id=branch.parent_id,
                stale=True,
                recorded_parent_sha256=branch.parent_content_sha256,
                current_parent_sha256=None,
                reason=f"Parent '{branch.parent_id}' no longer exists",
            )
        current_hash = _compute_parent_slice_sha256(parent, branch.parent_turn_index)
        stale = (
            branch.parent_content_sha256 is not None
            and current_hash != branch.parent_content_sha256
        )
        return BranchStalenessStatus(
            branch_id=branch.id,
            parent_id=parent.id,
            stale=stale,
            recorded_parent_sha256=branch.parent_content_sha256,
            current_parent_sha256=current_hash,
            reason=(
                "Upstream parent turns/anchor changed since branch fork"
                if stale
                else "Up to date with parent prefix"
            ),
        )

    def check_branch_staleness(self, branch_id: str) -> BranchStalenessStatus:
        """Detect whether upstream parent turns/anchor changed since this branch forked."""
        tree, branch = self._require_tree_and_node(branch_id)
        status = self._compute_staleness(tree, branch)
        if branch.stale_against_parent != status.stale:
            branch.stale_against_parent = status.stale
            self._save_tree(tree)
        return status

    def enforce_tool_access(
        self, branch_id: str, tool_name: str, is_mutating: bool
    ) -> ToolAccessDecision:
        """Host-enforced tool access guard blocking mutating tools in `READ_ONLY` branches."""
        tree, branch = self._require_tree_and_node(branch_id)
        if not is_mutating:
            return ToolAccessDecision(
                allowed=True,
                branch_id=branch.id,
                tool_name=tool_name,
                is_mutating=False,
                access_mode=branch.access_mode,
                snapshot_sha256=tree.write_snapshots.get(branch.id),
                reason="Read-only tool permitted",
            )
        if branch.access_mode == SideChatAccessMode.READ_ONLY:
            return ToolAccessDecision(
                allowed=False,
                branch_id=branch.id,
                tool_name=tool_name,
                is_mutating=True,
                access_mode=branch.access_mode,
                reason=(
                    f"Blocked mutating tool '{tool_name}' in READ_ONLY side-chat '{branch.id}'. "
                    "Escalate explicitly with escalate_to_write(branch_id, snapshot_sha256) first."
                ),
            )
        snap = tree.write_snapshots.get(branch.id)
        if not snap:
            return ToolAccessDecision(
                allowed=False,
                branch_id=branch.id,
                tool_name=tool_name,
                is_mutating=True,
                access_mode=branch.access_mode,
                reason=(
                    f"SNAPSHOT_WRITE branch '{branch.id}' is missing a recorded dirty-file snapshot_sha256"
                ),
            )
        return ToolAccessDecision(
            allowed=True,
            branch_id=branch.id,
            tool_name=tool_name,
            is_mutating=True,
            access_mode=branch.access_mode,
            snapshot_sha256=snap,
            reason=f"Mutating tool permitted under SNAPSHOT_WRITE (snapshot {snap[:12]})",
        )

    def escalate_to_write(self, branch_id: str, snapshot_sha256: str) -> SideChatNode:
        """Explicitly escalate a branch to `SNAPSHOT_WRITE` after recording a dirty-file snapshot hash."""
        cleaned = snapshot_sha256.strip()
        if not cleaned:
            raise ValueError("snapshot_sha256 must be non-empty before escalating to SNAPSHOT_WRITE")
        tree, branch = self._require_tree_and_node(branch_id)
        branch.access_mode = SideChatAccessMode.SNAPSHOT_WRITE
        tree.write_snapshots[branch.id] = cleaned
        self._save_tree(tree)
        return branch

    def distill_to_draft(
        self,
        branch_id: str,
        bullets: list[str],
        *,
        suggested_claim_title: str | None = None,
    ) -> DistillDraft:
        """Produce a draft-only XML-escaped quote block for parent composer (NEVER mutates parent)."""
        _, branch = self._require_tree_and_node(branch_id)
        safe_id = xml_escape(branch.id, {'"': "&quot;"})
        safe_title = xml_escape(branch.title, {'"': "&quot;"})
        anchor_attr = ""
        if branch.anchor is not None:
            safe_target = xml_escape(branch.anchor.target, {'"': "&quot;"})
            safe_kind = xml_escape(branch.anchor.kind, {'"': "&quot;"})
            anchor_attr = f' anchor_kind="{safe_kind}" anchor_target="{safe_target}"'

        lines = [
            f"> **Side-Chat Distill** (`{safe_id}`: {safe_title})",
            f'> <sidechat_distill branch="{safe_id}"{anchor_attr}>',
        ]
        for bullet in bullets:
            escaped_bullet = xml_escape(bullet.strip())
            lines.append(f"> - {escaped_bullet}")
        lines.append("> </sidechat_distill>")

        return DistillDraft(
            source_branch_id=branch.id,
            target_parent_id=branch.parent_id,
            bullets=list(bullets),
            quoted_markdown="\n".join(lines),
            draft_only=True,
            suggested_claim_title=suggested_claim_title or branch.title,
        )

    def promote_to_claim(
        self,
        branch_id: str,
        kg_engine: KnowledgeGraphEngine,
        title: str,
        bullets: list[str],
        *,
        claim_id: str | None = None,
        kind: ClaimKind = ClaimKind.CLAIM,
        actor: str = "sidechat",
    ) -> ClaimNode:
        """Promote a distilled side-chat takeaway into a grounded `ClaimNode` in `lemmata-kg`."""
        tree, branch = self._require_tree_and_node(branch_id)
        cid = claim_id or f"SC-{branch.id}"
        artifacts: list[ArtifactRef] = []
        linked_claim_id: str | None = None
        if branch.anchor is not None:
            if branch.anchor.kind == "claim":
                linked_claim_id = (
                    branch.anchor.target.split(":", 1)[1]
                    if ":" in branch.anchor.target
                    else branch.anchor.target
                )
            else:
                artifacts.append(_anchor_to_artifact_ref(branch.anchor))

        statement_lines = [f"- {b.strip()}" for b in bullets if b.strip()]
        statement = "\n".join(statement_lines) or branch.title

        claim = ClaimNode(
            id=cid,
            kind=kind,
            title=title,
            statement=statement,
            status=EpistemicStatus.PROPOSED,
            artifacts=artifacts,
            tags=["sidechat-promoted", f"tree:{tree.tree_id}"],
            cluster="sidechat",
        )
        saved = kg_engine.upsert_node(claim, actor=actor)
        if linked_claim_id and kg_engine.get_node(linked_claim_id) is not None:
            kg_engine.add_edge(
                KnowledgeEdge(
                    source=saved.id,
                    target=linked_claim_id,
                    kind=EdgeKind.DEPENDS_ON,
                    valence=1.0,
                    note=f"Promoted from side-chat {branch.id}",
                ),
                actor=actor,
            )

        branch.promoted_claim_id = saved.id
        self._save_tree(tree)
        return saved

    def set_fold_state(
        self, branch_id: str, fold_state: Literal["dot", "capsule", "expanded"]
    ) -> SideChatNode:
        """Set UI fold state (`dot`, `capsule`, or `expanded`) on a side-chat node."""
        tree, branch = self._require_tree_and_node(branch_id)
        branch.fold_state = fold_state
        self._save_tree(tree)
        return branch

    def breadcrumbs(self, branch_id: str) -> list[dict[str, Any]]:
        """Return ordered breadcrumb trail from Level-0 root down to `branch_id`."""
        tree, branch = self._require_tree_and_node(branch_id)
        chain = [anc for anc, _ in self._ancestor_chain(tree, branch)] + [branch]
        return [
            {
                "id": n.id,
                "title": n.title,
                "depth": n.depth,
                "fold_state": n.fold_state,
                "context_mode": n.context_mode.value,
                "access_mode": n.access_mode.value,
                "anchor_target": n.anchor.target if n.anchor else None,
            }
            for n in chain
        ]

    def cascade_delete(self, branch_id: str) -> list[str]:
        """Delete a branch and its entire subtree bottom-up (deepest descendants first)."""
        tree, _ = self._require_tree_and_node(branch_id)

        children_by_parent: dict[str, list[str]] = {}
        for nid, node in tree.nodes.items():
            if node.parent_id is not None:
                children_by_parent.setdefault(node.parent_id, []).append(nid)
        for ch_list in children_by_parent.values():
            ch_list.sort()

        # Collect full subtree via BFS, then order strictly by descending depth (deepest first).
        subtree_ids: list[str] = []
        queue = [branch_id]
        seen: set[str] = set()
        while queue:
            curr = queue.pop(0)
            if curr in seen:
                continue
            seen.add(curr)
            subtree_ids.append(curr)
            queue.extend(children_by_parent.get(curr, []))

        deletion_order = sorted(
            subtree_ids,
            key=lambda nid: (-tree.nodes[nid].depth, nid),
        )

        for nid in deletion_order:
            tree.nodes.pop(nid, None)
            tree.write_snapshots.pop(nid, None)

        if not tree.nodes or branch_id == tree.root_id:
            path = self.tree_path(tree.tree_id)
            if path.exists():
                path.unlink()
        else:
            self._save_tree(tree)

        return deletion_order
