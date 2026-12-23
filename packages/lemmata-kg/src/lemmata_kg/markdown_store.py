"""Git-diffable canonical truth storage for the Living Logical Knowledge Graph (`lemmata-kg`).

Canonical files:
- `knowledge/claims/<id>.md`: YAML frontmatter (metadata, layout, outgoing edges) + Markdown body (`statement`).
- `.research/events.jsonl`: Local append-only SHA-256 hash-chained audit event log.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from lemmata_core.config import DEFAULT_EVENTS_REL, LEGACY_EVENTS_REL
from lemmata_core.models import (
    ArtifactRef,
    CardTemplate,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    KnowledgeEvent,
    parse_card_template,
)
from lemmata_core.paths import file_lock
from pydantic import BaseModel, Field

GENESIS_HASH = "0" * 64
_SAFE_CLAIM_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class ChainVerificationResult(BaseModel):
    """Result of verifying the SHA-256 hash chain in `.research/events.jsonl`."""

    valid: bool
    event_count: int
    head_hash: str = GENESIS_HASH
    errors: list[str] = Field(default_factory=list)


def validate_claim_id(claim_id: str) -> str:
    """Validate that a claim ID is safe as a plain filename (no traversal or separators)."""
    if not claim_id or ".." in claim_id or not _SAFE_CLAIM_ID_RE.match(claim_id):
        raise ValueError(
            f"Invalid claim id {claim_id!r}: must match {_SAFE_CLAIM_ID_RE.pattern} without '..'"
        )
    return claim_id


def compute_event_hash(event: KnowledgeEvent) -> str:
    """Compute canonical SHA-256 hash over an event's immutable fields and `prev_hash`."""
    canonical = {
        "seq": event.seq,
        "timestamp": event.timestamp,
        "action": event.action,
        "actor": event.actor,
        "payload": event.payload,
        "prev_hash": event.prev_hash,
    }
    encoded = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _serialize_edge(edge: KnowledgeEdge) -> dict[str, Any]:
    out: dict[str, Any] = {
        "target": edge.target,
        "kind": edge.kind.value if isinstance(edge.kind, EdgeKind) else str(edge.kind),
        "valence": float(edge.valence),
    }
    if edge.note:
        out["note"] = edge.note
    return out


def render_claim_markdown(
    node: ClaimNode, edges: list[KnowledgeEdge] | None = None
) -> str:
    """Render a `ClaimNode` and its outgoing `KnowledgeEdge`s to Git-diffable Markdown."""
    validate_claim_id(node.id)
    outgoing = sorted(
        [e for e in (edges or []) if e.source == node.id],
        key=lambda e: (e.target, str(e.kind), e.note),
    )

    frontmatter: dict[str, Any] = {
        "id": node.id,
        "kind": node.kind.value if isinstance(node.kind, ClaimKind) else str(node.kind),
        "title": node.title,
    }
    if node.summary:
        frontmatter["summary"] = node.summary
    frontmatter.update(
        {
            "status": (
                node.status.value
                if isinstance(node.status, EpistemicStatus)
                else str(node.status)
            ),
            "priority": (
                node.priority.value
                if isinstance(node.priority, ClaimPriority)
                else str(node.priority)
            ),
            "regime": node.regime,
            "artifacts": [
                art.model_dump(mode="json", exclude_none=True) for art in node.artifacts
            ],
            "tags": list(node.tags),
            "conventions_sha256": node.conventions_sha256,
        }
    )
    if node.priority_rationale:
        frontmatter["priority_rationale"] = node.priority_rationale
    if node.spine_order is not None:
        frontmatter["spine_order"] = int(node.spine_order)
    if node.curated_by is not None:
        frontmatter["curated_by"] = node.curated_by
    if node.user_locked:
        frontmatter["user_locked"] = True
    if node.layout_x is not None:
        frontmatter["layout_x"] = node.layout_x
    if node.layout_y is not None:
        frontmatter["layout_y"] = node.layout_y
    if node.cluster is not None:
        frontmatter["cluster"] = node.cluster
    if node.color is not None:
        frontmatter["color"] = node.color
    if node.pinned_layout:
        frontmatter["pinned_layout"] = True
    if node.card_template is not None:
        frontmatter["card_template"] = (
            node.card_template.value
            if isinstance(node.card_template, CardTemplate)
            else str(node.card_template)
        )
    frontmatter.update(
        {
            "created_at": node.created_at,
            "updated_at": node.updated_at,
            "edges": [_serialize_edge(e) for e in outgoing],
        }
    )

    yaml_text = yaml.safe_dump(
        frontmatter,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    ).rstrip("\n")
    body = node.statement or ""
    if body:
        return f"---\n{yaml_text}\n---\n\n{body.rstrip()}\n"
    return f"---\n{yaml_text}\n---\n"


def parse_claim_markdown(
    text: str, *, default_id: str | None = None
) -> tuple[ClaimNode, list[KnowledgeEdge]]:
    """Parse a Markdown claim file with YAML frontmatter back into `(ClaimNode, edges)`."""
    normalized = text.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        raise ValueError("Claim Markdown file must begin with YAML frontmatter '---'")

    # Locate the closing '---' delimiter on its own line without being fooled by body rules.
    end_idx = -1
    search_pos = 4
    while True:
        candidate = normalized.find("\n---", search_pos)
        if candidate == -1:
            break
        after = candidate + 4
        if after == len(normalized) or normalized[after] == "\n":
            end_idx = candidate
            break
        search_pos = after

    if end_idx == -1:
        raise ValueError("Unterminated YAML frontmatter in claim Markdown file")

    raw_yaml = normalized[4:end_idx]
    rest = normalized[end_idx + 4 :]
    if rest.startswith("\n"):
        rest = rest[1:]
    if rest.startswith("\n"):
        rest = rest[1:]
    statement = rest.rstrip("\n")

    meta = yaml.safe_load(raw_yaml)
    if not isinstance(meta, dict):
        raise ValueError("Claim YAML frontmatter must deserialize to a mapping")

    claim_id = str(meta.get("id") or default_id or "")
    validate_claim_id(claim_id)

    raw_edges = meta.get("edges") or []
    edges: list[KnowledgeEdge] = []
    if isinstance(raw_edges, list):
        for item in raw_edges:
            if not isinstance(item, dict):
                continue
            source = str(item.get("source") or claim_id)
            target = str(item["target"])
            kind = EdgeKind(str(item["kind"]))
            valence = float(item.get("valence", 1.0))
            note = str(item.get("note", ""))
            edges.append(
                KnowledgeEdge(
                    source=source,
                    target=target,
                    kind=kind,
                    valence=valence,
                    note=note,
                )
            )

    raw_artifacts = meta.get("artifacts") or []
    artifacts = [
        ArtifactRef.model_validate(a) for a in raw_artifacts if isinstance(a, dict)
    ]

    parsed_card_template = parse_card_template(meta.get("card_template"))

    node_kwargs: dict[str, Any] = {
        "id": claim_id,
        "kind": ClaimKind(str(meta.get("kind", ClaimKind.NUMERIC.value))),
        "title": str(meta.get("title", claim_id)),
        "summary": str(meta.get("summary") or "").strip(),
        "statement": statement,
        "status": EpistemicStatus(
            str(meta.get("status", EpistemicStatus.PROPOSED.value))
        ),
        "priority": ClaimPriority(
            str(meta.get("priority") or ClaimPriority.SUPPORTING.value)
        ),
        "priority_rationale": str(meta.get("priority_rationale") or ""),
        "spine_order": (
            int(meta["spine_order"])
            if meta.get("spine_order") is not None
            else None
        ),
        "regime": dict(meta.get("regime") or {}),
        "artifacts": artifacts,
        "tags": [str(t) for t in (meta.get("tags") or [])],
        "conventions_sha256": meta.get("conventions_sha256"),
        "curated_by": (
            str(meta["curated_by"])
            if meta.get("curated_by") is not None
            else None
        ),
        "user_locked": bool(meta.get("user_locked", False)),
        "layout_x": meta.get("layout_x"),
        "layout_y": meta.get("layout_y"),
        "cluster": meta.get("cluster"),
        "color": meta.get("color"),
        "pinned_layout": bool(meta.get("pinned_layout", False)),
        "card_template": parsed_card_template,
    }
    if meta.get("created_at") is not None:
        node_kwargs["created_at"] = str(meta["created_at"])
    if meta.get("updated_at") is not None:
        node_kwargs["updated_at"] = str(meta["updated_at"])

    node = ClaimNode.model_validate(node_kwargs)
    return node, edges


def _atomic_write_text(path: Path, content: str) -> None:
    """Write text atomically via a temporary file in the same directory."""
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


class MarkdownClaimStore:
    """Plain-text Git-diffable claim store (`knowledge/claims/*.md` + `.research/events.jsonl`)."""

    def __init__(
        self,
        project_root: Path,
        *,
        claims_rel: str = "knowledge/claims",
        events_rel: str = DEFAULT_EVENTS_REL,
    ) -> None:
        self.project_root = Path(project_root)
        self.claims_dir = self.project_root / claims_rel
        self.events_path = self.project_root / events_rel

    def _ensure_events_migrated_locked(self) -> None:
        if self.events_path != self.project_root / DEFAULT_EVENTS_REL or self.events_path.exists():
            return
        legacy = self.project_root / LEGACY_EVENTS_REL
        if not legacy.is_file():
            return
        content = legacy.read_text(encoding="utf-8")
        if content and not content.endswith("\n"):
            content += "\n"
        _atomic_write_text(self.events_path, content)

    def _ensure_events_migrated(self) -> None:
        if self.events_path != self.project_root / DEFAULT_EVENTS_REL or self.events_path.exists():
            return
        legacy = self.project_root / LEGACY_EVENTS_REL
        if not legacy.is_file():
            return
        with file_lock(self.events_path):
            self._ensure_events_migrated_locked()

    def claim_path(self, claim_id: str) -> Path:
        safe_id = validate_claim_id(claim_id)
        return self.claims_dir / f"{safe_id}.md"

    def read_claim(self, claim_id: str) -> tuple[ClaimNode, list[KnowledgeEdge]] | None:
        path = self.claim_path(claim_id)
        if not path.exists():
            return None
        return parse_claim_markdown(
            path.read_text(encoding="utf-8"), default_id=claim_id
        )

    def read_raw_markdown(self, claim_id: str) -> str:
        path = self.claim_path(claim_id)
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def write_claim(
        self, node: ClaimNode, edges: list[KnowledgeEdge] | None = None
    ) -> Path:
        path = self.claim_path(node.id)
        rendered = render_claim_markdown(node, edges)
        _atomic_write_text(path, rendered)
        return path

    def delete_claim(self, claim_id: str) -> bool:
        path = self.claim_path(claim_id)
        if path.exists():
            path.unlink()
            return True
        return False

    def list_claims(self) -> list[tuple[ClaimNode, list[KnowledgeEdge]]]:
        if not self.claims_dir.exists():
            return []
        results: list[tuple[ClaimNode, list[KnowledgeEdge]]] = []
        for md_path in sorted(self.claims_dir.glob("*.md")):
            node, edges = parse_claim_markdown(
                md_path.read_text(encoding="utf-8"), default_id=md_path.stem
            )
            results.append((node, edges))
        return results

    def latest_event_seq(self) -> int:
        """Return the highest event sequence number in `.research/events.jsonl`, or 0 if empty."""
        self._ensure_events_migrated()
        if not self.events_path.exists():
            return 0
        lines = [
            ln.strip()
            for ln in self.events_path.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        if not lines:
            return 0
        try:
            last = json.loads(lines[-1])
            return int(last.get("seq", 0)) if isinstance(last, dict) else 0
        except (ValueError, TypeError):
            return 0

    def read_events(self) -> list[KnowledgeEvent]:
        self._ensure_events_migrated()
        if not self.events_path.exists():
            return []
        events: list[KnowledgeEvent] = []
        for raw_line in self.events_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            events.append(KnowledgeEvent.model_validate_json(line))
        return events

    def append_event(
        self,
        action: str,
        actor: str,
        payload: dict[str, Any] | None = None,
    ) -> KnowledgeEvent:
        """Append a SHA-256 hash-chained event to `.research/events.jsonl`."""
        with file_lock(self.events_path):
            self._ensure_events_migrated_locked()
            self.events_path.parent.mkdir(parents=True, exist_ok=True)
            prev_hash = GENESIS_HASH
            next_seq = 1
            if self.events_path.exists():
                lines = [
                    ln.strip()
                    for ln in self.events_path.read_text(encoding="utf-8").splitlines()
                    if ln.strip()
                ]
                if lines:
                    last = KnowledgeEvent.model_validate_json(lines[-1])
                    prev_hash = last.event_hash
                    next_seq = last.seq + 1

            event = KnowledgeEvent(
                seq=next_seq,
                timestamp=datetime.now(UTC).isoformat(timespec="seconds"),
                action=action,
                actor=actor,
                payload=payload or {},
                prev_hash=prev_hash,
                event_hash="",
            )
            event.event_hash = compute_event_hash(event)

            line = json.dumps(
                event.model_dump(mode="json"),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
            with self.events_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            return event

    def verify_chain(self) -> ChainVerificationResult:
        """Verify integrity of every sequence number, `prev_hash`, and `event_hash`."""
        self._ensure_events_migrated()
        if not self.events_path.exists():
            return ChainVerificationResult(
                valid=True, event_count=0, head_hash=GENESIS_HASH, errors=[]
            )

        lines = self.events_path.read_text(encoding="utf-8").splitlines()
        errors: list[str] = []
        expected_seq = 1
        expected_prev = GENESIS_HASH
        count = 0

        for lineno, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            count += 1
            try:
                event = KnowledgeEvent.model_validate_json(stripped)
            except Exception as exc:
                errors.append(f"Line {lineno}: corrupted event JSON ({exc})")
                continue

            if event.seq != expected_seq:
                errors.append(
                    f"Line {lineno}: expected seq {expected_seq}, got {event.seq}"
                )
            if event.prev_hash != expected_prev:
                errors.append(
                    f"Line {lineno} (seq {event.seq}): prev_hash mismatch "
                    f"(expected {expected_prev[:12]}..., got {event.prev_hash[:12]}...)"
                )
            recomputed = compute_event_hash(event)
            if event.event_hash != recomputed:
                errors.append(
                    f"Line {lineno} (seq {event.seq}): event_hash tamper detected "
                    f"(expected {recomputed[:12]}..., stored {event.event_hash[:12]}...)"
                )
            expected_prev = event.event_hash
            expected_seq = event.seq + 1

        return ChainVerificationResult(
            valid=len(errors) == 0,
            event_count=count,
            head_hash=expected_prev,
            errors=errors,
        )
