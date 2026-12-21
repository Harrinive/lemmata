"""Living Logical Knowledge Graph engine (`lemmata-kg`).

Architecture:
- Canonical Git-tracked truth: `knowledge/claims/*.md` + hash-chained `knowledge/events.jsonl`.
- Disposable local cache: `.research/kg.sqlite` (SQLite WAL), strictly rebuilt from Markdown.
- Visual-edit isolation (`forest` pattern): layout/cluster/color/pin edits never alter
  `semantic_sha256()` and trigger zero staleness.
- Incremental staleness & refutation blast radius (`seshat` + `claimgraph` pattern):
  cycle-safe BFS over downstream dependency/support/visualization edges, surfacing
  affected manuscript files and bottleneck assumptions.
- Clutter slicing (`lean-atlas` pattern): `slice_cone()` extracts the minimal dependency
  cone for a single claim or paper figure without graph hairballs.
- Reviewable Knowledge PRs: `propose_refactor()` renders a unified diff previewing
  merge/split/supersede/recluster refactors without mutating canonical files until
  `apply_proposal()` is explicitly invoked.
"""

from __future__ import annotations

import copy
import difflib
import hashlib
import json
import os
import sqlite3
from collections import deque
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lemmata_core.models import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    KnowledgePRProposal,
    StalenessReport,
)
from pydantic import BaseModel, Field

from lemmata_kg.markdown_store import (
    ChainVerificationResult,
    MarkdownClaimStore,
    render_claim_markdown,
    validate_claim_id,
)

_UNSET: Any = object()

_MANUSCRIPT_SUFFIXES = frozenset({".tex", ".ltx", ".bib", ".sty", ".cls"})
_MANUSCRIPT_DIRS = ("paper/", "manuscript/", "manuscripts/", "figs/", "figures/")

# Edges where `source` relies on `target`, so staleness flows `target -> source`.
_REVERSE_PROPAGATION_EDGES = frozenset(
    {
        EdgeKind.DEPENDS_ON,
        EdgeKind.ASSUMES,
        EdgeKind.DERIVED_FROM,
        EdgeKind.VALID_IN,
    }
)


class BottleneckAssumption(BaseModel):
    """An assumption or foundational claim ranked by transitive downstream blast radius."""

    claim_id: str
    title: str
    kind: ClaimKind
    status: EpistemicStatus
    downstream_count: int
    downstream_ids: list[str] = Field(default_factory=list)


class RefutationReport(StalenessReport):
    """Blast-radius report extending `StalenessReport` with bottleneck assumption ranking."""

    refuted_id: str
    bottleneck_assumptions: list[BottleneckAssumption] = Field(default_factory=list)


class ConeSlice(BaseModel):
    """Minimal clutter-sliced dependency subgraph for a single target claim or figure."""

    target_id: str
    include_evidence: bool = True
    nodes: list[ClaimNode] = Field(default_factory=list)
    edges: list[KnowledgeEdge] = Field(default_factory=list)
    bottleneck_assumptions: list[BottleneckAssumption] = Field(default_factory=list)


def _coerce_artifact_ref(raw: Any) -> ArtifactRef:
    """Coerce an `ArtifactRef`, string path, or alias dict (`path` -> `file`) into `ArtifactRef`."""
    if isinstance(raw, ArtifactRef):
        return raw
    if isinstance(raw, str):
        return ArtifactRef(file=raw.strip())
    if isinstance(raw, Mapping):
        data = dict(raw)
        if "path" in data and "file" not in data:
            data["file"] = data.pop("path")
        if "dataset" in data and "hdf5_path" not in data:
            data["hdf5_path"] = data.pop("dataset")
        return ArtifactRef.model_validate(data)
    raise ValueError(
        f"Invalid artifact entry {raw!r}: expected dict with 'file'/'run_id' or path string."
    )


def _merge_artifact_refs(
    existing: list[ArtifactRef],
    incoming: list[ArtifactRef],
) -> list[ArtifactRef]:
    """Merge `ArtifactRef` lists without dropping existing refs or duplicating entries."""
    merged: list[ArtifactRef] = []
    seen: set[str] = set()
    for art in (*existing, *incoming):
        key = json.dumps(art.model_dump(mode="json", exclude_none=True), sort_keys=True)
        if key not in seen:
            seen.add(key)
            merged.append(art)
    return merged


_SUPPORTED_PR_OPS = (
    "update_node",
    "add_edge",
    "remove_edge",
    "merge",
    "split",
    "supersede",
    "recluster",
)

_UPDATE_NODE_FIELD_KEYS = (
    "title",
    "statement",
    "append_statement",
    "status",
    "priority",
    "priority_rationale",
    "spine_order",
    "kind",
    "regime",
    "add_regime",
    "merge_regime",
    "artifacts",
    "add_artifacts",
    "tags",
    "add_tags",
    "cluster",
    "color",
    "user_locked",
    "conventions_sha256",
)


def _content_sha256(node: ClaimNode) -> str:
    """Hash scientific content excluding visual layout, narrative priority, ownership, timestamps, and status."""
    data = node.model_dump(
        mode="json",
        exclude={
            "status",
            "priority",
            "priority_rationale",
            "spine_order",
            "curated_by",
            "user_locked",
            "layout_x",
            "layout_y",
            "cluster",
            "color",
            "pinned_layout",
            "created_at",
            "updated_at",
        },
    )
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_manuscript_path(path_str: str) -> bool:
    normalized = path_str.replace("\\", "/").lstrip("./")
    lower = normalized.lower()
    if any(lower.endswith(sfx) for sfx in _MANUSCRIPT_SUFFIXES):
        return True
    return any(lower.startswith(prefix) for prefix in _MANUSCRIPT_DIRS)


def _downstream_targets_for_edge(
    edge: KnowledgeEdge,
    nodes_by_id: dict[str, ClaimNode],
) -> tuple[str, str] | None:
    """Return `(upstream, downstream)` propagation pair for an edge, or None if non-propagating."""
    if edge.kind in _REVERSE_PROPAGATION_EDGES:
        # `source` depends_on/assumes/derived_from/valid_in `target` -> staleness flows target -> source
        return (edge.target, edge.source)
    if edge.kind == EdgeKind.SUPPORTS:
        # `source` (evidence/lemma) supports `target` (claim) -> staleness flows source -> target
        return (edge.source, edge.target)
    if edge.kind == EdgeKind.VISUALIZES:
        # Standard English: Figure `source` visualizes Claim `target` -> staleness flows target -> source.
        # If caller drew Claim -> Figure (target is FIGURE and source is not), handle gracefully too.
        src_node = nodes_by_id.get(edge.source)
        tgt_node = nodes_by_id.get(edge.target)
        if (
            tgt_node is not None
            and tgt_node.kind == ClaimKind.FIGURE
            and (src_node is None or src_node.kind != ClaimKind.FIGURE)
        ):
            return (edge.source, edge.target)
        return (edge.target, edge.source)
    return None


def is_claim_protected(
    existing: ClaimNode,
    curator_watermarks: Mapping[str, str] | None = None,
) -> tuple[bool, str]:
    """Return `(protected, reason)` enforcing the verified and human-edit trust boundary."""
    if existing.status == EpistemicStatus.VERIFIED:
        return True, "claim is verified"
    if existing.user_locked:
        return True, "claim is user_locked"
    if existing.curated_by != "curator":
        return True, f"claim is not curator-owned (curated_by={existing.curated_by!r})"
    recorded_sha = (curator_watermarks or {}).get(existing.id)
    if recorded_sha is None or existing.semantic_sha256() != recorded_sha:
        return True, "human edit detected (semantic_sha256 drifted from curator watermark)"
    return False, ""


class KnowledgeGraphEngine:
    """Living Logical Knowledge Graph engine implementing `KnowledgeGraphAdapter`."""

    adapter_id: str = "lemmata-kg"

    def __init__(
        self,
        project_root: Path,
        *,
        claims_rel: str = "knowledge/claims",
        events_rel: str = "knowledge/events.jsonl",
        db_rel: str = ".research/kg.sqlite",
        proposals_rel: str = ".research/proposals",
    ) -> None:
        self.project_root = Path(project_root)
        self.store = MarkdownClaimStore(
            self.project_root, claims_rel=claims_rel, events_rel=events_rel
        )
        self.db_path = self.project_root / db_rel
        self.proposals_dir = self.project_root / proposals_rel
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS nodes (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    statement TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority TEXT NOT NULL DEFAULT 'supporting',
                    priority_rationale TEXT NOT NULL DEFAULT '',
                    spine_order INTEGER,
                    regime_json TEXT NOT NULL,
                    artifacts_json TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    conventions_sha256 TEXT,
                    curated_by TEXT,
                    user_locked INTEGER NOT NULL DEFAULT 0,
                    semantic_sha256 TEXT NOT NULL,
                    layout_x REAL,
                    layout_y REAL,
                    cluster TEXT,
                    color TEXT,
                    pinned_layout INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS edges (
                    source TEXT NOT NULL,
                    target TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    valence REAL NOT NULL DEFAULT 1.0,
                    note TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (source, target, kind)
                );
                CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target);
                CREATE INDEX IF NOT EXISTS idx_nodes_status ON nodes(status);
                CREATE INDEX IF NOT EXISTS idx_nodes_cluster ON nodes(cluster);
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            existing_cols = {
                str(row["name"])
                for row in conn.execute("PRAGMA table_info(nodes)").fetchall()
            }
            if "curated_by" not in existing_cols:
                conn.execute("ALTER TABLE nodes ADD COLUMN curated_by TEXT")
            if "user_locked" not in existing_cols:
                conn.execute(
                    "ALTER TABLE nodes ADD COLUMN user_locked INTEGER NOT NULL DEFAULT 0"
                )
            if "priority" not in existing_cols:
                conn.execute(
                    "ALTER TABLE nodes ADD COLUMN priority TEXT NOT NULL DEFAULT 'supporting'"
                )
            if "priority_rationale" not in existing_cols:
                conn.execute(
                    "ALTER TABLE nodes ADD COLUMN priority_rationale TEXT NOT NULL DEFAULT ''"
                )
            if "spine_order" not in existing_cols:
                conn.execute("ALTER TABLE nodes ADD COLUMN spine_order INTEGER")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_priority ON nodes(priority)")

    def _index_claim(
        self,
        conn: sqlite3.Connection,
        node: ClaimNode,
        edges: list[KnowledgeEdge],
    ) -> None:
        conn.execute(
            """
            INSERT INTO nodes (
                id, kind, title, statement, status, priority, priority_rationale, spine_order,
                regime_json, artifacts_json,
                tags_json, conventions_sha256, curated_by, user_locked,
                semantic_sha256, layout_x, layout_y,
                cluster, color, pinned_layout, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                kind=excluded.kind,
                title=excluded.title,
                statement=excluded.statement,
                status=excluded.status,
                priority=excluded.priority,
                priority_rationale=excluded.priority_rationale,
                spine_order=excluded.spine_order,
                regime_json=excluded.regime_json,
                artifacts_json=excluded.artifacts_json,
                tags_json=excluded.tags_json,
                conventions_sha256=excluded.conventions_sha256,
                curated_by=excluded.curated_by,
                user_locked=excluded.user_locked,
                semantic_sha256=excluded.semantic_sha256,
                layout_x=excluded.layout_x,
                layout_y=excluded.layout_y,
                cluster=excluded.cluster,
                color=excluded.color,
                pinned_layout=excluded.pinned_layout,
                created_at=excluded.created_at,
                updated_at=excluded.updated_at
            """,
            (
                node.id,
                node.kind.value,
                node.title,
                node.statement,
                node.status.value,
                node.priority.value,
                node.priority_rationale,
                node.spine_order,
                json.dumps(node.regime, sort_keys=True),
                json.dumps([a.model_dump(mode="json") for a in node.artifacts]),
                json.dumps(list(node.tags)),
                node.conventions_sha256,
                node.curated_by,
                int(node.user_locked),
                node.semantic_sha256(),
                node.layout_x,
                node.layout_y,
                node.cluster,
                node.color,
                int(node.pinned_layout),
                node.created_at,
                node.updated_at,
            ),
        )
        conn.execute("DELETE FROM edges WHERE source = ?", (node.id,))
        for edge in edges:
            if edge.source != node.id:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO edges (source, target, kind, valence, note)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    edge.source,
                    edge.target,
                    edge.kind.value,
                    float(edge.valence),
                    edge.note,
                ),
            )

    def _row_to_node(self, row: sqlite3.Row) -> ClaimNode:
        artifacts = [
            ArtifactRef.model_validate(a) for a in json.loads(row["artifacts_json"])
        ]
        return ClaimNode(
            id=row["id"],
            kind=ClaimKind(row["kind"]),
            title=row["title"],
            statement=row["statement"],
            status=EpistemicStatus(row["status"]),
            priority=ClaimPriority(str(row["priority"] or ClaimPriority.SUPPORTING.value)),
            priority_rationale=str(row["priority_rationale"] or ""),
            spine_order=row["spine_order"],
            regime=json.loads(row["regime_json"]),
            artifacts=artifacts,
            tags=json.loads(row["tags_json"]),
            conventions_sha256=row["conventions_sha256"],
            curated_by=row["curated_by"],
            user_locked=bool(row["user_locked"]),
            layout_x=row["layout_x"],
            layout_y=row["layout_y"],
            cluster=row["cluster"],
            color=row["color"],
            pinned_layout=bool(row["pinned_layout"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _claims_dir_fingerprint(self) -> str:
        """Compute a fast stat fingerprint of canonical `knowledge/claims/*.md` files."""
        claims_dir = self.store.claims_dir
        if not claims_dir.is_dir():
            return "0:0:0"
        count = 0
        max_mtime_ns = 0
        total_size = 0
        name_hasher = hashlib.blake2b(digest_size=8)
        entries: list[tuple[str, int, int]] = []
        with os.scandir(claims_dir) as it:
            for entry in it:
                if entry.name.endswith(".md") and entry.is_file():
                    st = entry.stat()
                    entries.append((entry.name, st.st_mtime_ns, st.st_size))
        entries.sort()
        for name, mtime_ns, size in entries:
            count += 1
            if mtime_ns > max_mtime_ns:
                max_mtime_ns = mtime_ns
            total_size += size
            name_hasher.update(f"{name}:{mtime_ns}:{size};".encode())
        return f"{count}:{max_mtime_ns}:{total_size}:{name_hasher.hexdigest()}"

    def rebuild_index(self) -> int:
        """Rebuild the disposable `.research/kg.sqlite` cache strictly from `knowledge/claims/*.md`."""
        self._ensure_schema()
        claims = self.store.list_claims()
        fingerprint = self._claims_dir_fingerprint()
        with self._connect() as conn:
            conn.execute("DELETE FROM edges")
            conn.execute("DELETE FROM nodes")
            for node, edges in claims:
                self._index_claim(conn, node, edges)
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('rebuilt_at', ?)",
                (datetime.now(UTC).isoformat(timespec="seconds"),),
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('claims_fingerprint', ?)",
                (fingerprint,),
            )
        return len(claims)

    def _load_graph_snapshot(
        self,
    ) -> tuple[dict[str, ClaimNode], dict[str, list[KnowledgeEdge]], list[KnowledgeEdge]]:
        """Load nodes and edges from SQLite, auto-rebuilding whenever Markdown claims changed on disk."""
        self._ensure_schema()
        current_fp = self._claims_dir_fingerprint()
        with self._connect() as conn:
            row_fp = conn.execute(
                "SELECT value FROM meta WHERE key = 'claims_fingerprint'"
            ).fetchone()
            cached_fp = str(row_fp["value"]) if row_fp is not None else None
            needs_rebuild = cached_fp != current_fp
            if not needs_rebuild:
                node_rows = conn.execute("SELECT * FROM nodes ORDER BY id").fetchall()
                edge_rows = conn.execute(
                    "SELECT source, target, kind, valence, note FROM edges ORDER BY source, target, kind"
                ).fetchall()
            else:
                node_rows = []
                edge_rows = []

        if needs_rebuild:
            self.rebuild_index()
            with self._connect() as conn:
                node_rows = conn.execute("SELECT * FROM nodes ORDER BY id").fetchall()
                edge_rows = conn.execute(
                    "SELECT source, target, kind, valence, note FROM edges ORDER BY source, target, kind"
                ).fetchall()

        nodes_by_id = {row["id"]: self._row_to_node(row) for row in node_rows}
        edges_by_source: dict[str, list[KnowledgeEdge]] = {
            cid: [] for cid in nodes_by_id
        }
        all_edges: list[KnowledgeEdge] = []
        for er in edge_rows:
            edge = KnowledgeEdge(
                source=er["source"],
                target=er["target"],
                kind=EdgeKind(er["kind"]),
                valence=float(er["valence"]),
                note=er["note"],
            )
            all_edges.append(edge)
            edges_by_source.setdefault(edge.source, []).append(edge)
        return nodes_by_id, edges_by_source, all_edges

    def get_node(self, claim_id: str) -> ClaimNode | None:
        """Fetch a single `ClaimNode` by ID."""
        validate_claim_id(claim_id)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM nodes WHERE id = ?", (claim_id,)
            ).fetchone()
        if row is not None:
            return self._row_to_node(row)
        stored = self.store.read_claim(claim_id)
        if stored is None:
            return None
        node, edges = stored
        with self._connect() as conn:
            self._index_claim(conn, node, edges)
        return node

    def get_claim(self, claim_id: str) -> tuple[ClaimNode, list[KnowledgeEdge]] | None:
        """Fetch a `ClaimNode` together with its outgoing edges."""
        node = self.get_node(claim_id)
        if node is None:
            return None
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source, target, kind, valence, note FROM edges WHERE source = ? ORDER BY target, kind",
                (claim_id,),
            ).fetchall()
        edges = [
            KnowledgeEdge(
                source=r["source"],
                target=r["target"],
                kind=EdgeKind(r["kind"]),
                valence=float(r["valence"]),
                note=r["note"],
            )
            for r in rows
        ]
        return node, edges

    def list_nodes(
        self,
        *,
        kind: ClaimKind | None = None,
        status: EpistemicStatus | None = None,
        cluster: str | None = None,
        tag: str | None = None,
    ) -> list[ClaimNode]:
        """List indexed claim nodes with optional filters."""
        nodes_by_id, _, _ = self._load_graph_snapshot()
        result: list[ClaimNode] = []
        for node in nodes_by_id.values():
            if kind is not None and node.kind != kind:
                continue
            if status is not None and node.status != status:
                continue
            if cluster is not None and node.cluster != cluster:
                continue
            if tag is not None and tag not in node.tags:
                continue
            result.append(node)
        return result

    def list_edges(self, *, node_id: str | None = None) -> list[KnowledgeEdge]:
        """List all graph edges, optionally filtered to edges incident to `node_id`."""
        _, _, all_edges = self._load_graph_snapshot()
        if node_id is None:
            return all_edges
        return [e for e in all_edges if e.source == node_id or e.target == node_id]

    def upsert_node(
        self,
        node: ClaimNode,
        *,
        actor: str = "agent",
        edges: list[KnowledgeEdge] | None = None,
        auto_propagate: bool = True,
        preserve_visual_layout: bool = True,
    ) -> ClaimNode:
        """Create or update a claim in Markdown + SQLite with visual-edit staleness isolation."""
        validate_claim_id(node.id)
        existing = self.store.read_claim(node.id)
        now = datetime.now(UTC).isoformat(timespec="seconds")

        if existing is not None:
            old_node, old_edges = existing
            final_edges = old_edges if edges is None else list(edges)
            updates: dict[str, Any] = {
                "created_at": old_node.created_at,
                "updated_at": now,
            }
            if preserve_visual_layout:
                if node.layout_x is None and old_node.layout_x is not None:
                    updates["layout_x"] = old_node.layout_x
                if node.layout_y is None and old_node.layout_y is not None:
                    updates["layout_y"] = old_node.layout_y
                if node.cluster is None and old_node.cluster is not None:
                    updates["cluster"] = old_node.cluster
                if node.color is None and old_node.color is not None:
                    updates["color"] = old_node.color
                if not node.pinned_layout and old_node.pinned_layout:
                    updates["pinned_layout"] = True
            saved_node = node.model_copy(update=updates)
            old_sem = old_node.semantic_sha256()
            new_sem = saved_node.semantic_sha256()
            visual_only = old_sem == new_sem

            self.store.write_claim(saved_node, final_edges)
            with self._connect() as conn:
                self._index_claim(conn, saved_node, final_edges)

            if visual_only:
                self.store.append_event(
                    action="update_visual_layout",
                    actor=actor,
                    payload={
                        "claim_id": saved_node.id,
                        "semantic_sha256": new_sem,
                        "layout_x": saved_node.layout_x,
                        "layout_y": saved_node.layout_y,
                        "cluster": saved_node.cluster,
                        "color": saved_node.color,
                        "pinned_layout": saved_node.pinned_layout,
                    },
                )
                return saved_node

            self.store.append_event(
                action="upsert_node",
                actor=actor,
                payload={
                    "claim_id": saved_node.id,
                    "created": False,
                    "prev_semantic_sha256": old_sem,
                    "semantic_sha256": new_sem,
                    "status": saved_node.status.value,
                },
            )

            content_changed = _content_sha256(old_node) != _content_sha256(saved_node)
            invalidating_status = saved_node.status in {
                EpistemicStatus.REFUTED,
                EpistemicStatus.STALE,
                EpistemicStatus.SUPERSEDED,
                EpistemicStatus.QUARANTINED,
            }
            if auto_propagate and (content_changed or invalidating_status):
                reason = (
                    f"semantic_change:{saved_node.id}"
                    if content_changed
                    else f"status_changed:{saved_node.status.value}"
                )
                self.propagate_staleness(saved_node.id, reason=reason, actor=actor)
            return saved_node

        final_edges = list(edges) if edges is not None else []
        saved_node = node.model_copy(update={"updated_at": now})
        self.store.write_claim(saved_node, final_edges)
        with self._connect() as conn:
            self._index_claim(conn, saved_node, final_edges)
        self.store.append_event(
            action="upsert_node",
            actor=actor,
            payload={
                "claim_id": saved_node.id,
                "created": True,
                "semantic_sha256": saved_node.semantic_sha256(),
                "status": saved_node.status.value,
            },
        )
        return saved_node

    def update_visual_layout(
        self,
        claim_id: str,
        *,
        layout_x: float | None = _UNSET,
        layout_y: float | None = _UNSET,
        cluster: str | None = _UNSET,
        color: str | None = _UNSET,
        pinned_layout: bool | None = _UNSET,
        actor: str = "ui",
    ) -> ClaimNode:
        """Modify ONLY visual fields (`forest` isolation): guarantees unchanged semantic hash & zero staleness."""
        existing = self.store.read_claim(claim_id)
        if existing is None:
            raise KeyError(f"Claim '{claim_id}' does not exist")
        node, _ = existing
        updates: dict[str, Any] = {}
        if layout_x is not _UNSET:
            updates["layout_x"] = layout_x
        if layout_y is not _UNSET:
            updates["layout_y"] = layout_y
        if cluster is not _UNSET:
            updates["cluster"] = cluster
        if color is not _UNSET:
            updates["color"] = color
        if pinned_layout is not _UNSET:
            updates["pinned_layout"] = bool(pinned_layout)
        updated = node.model_copy(update=updates)
        return self.upsert_node(
            updated,
            actor=actor,
            auto_propagate=True,
            preserve_visual_layout=False,
        )

    def add_edge(self, edge: KnowledgeEdge, *, actor: str = "agent") -> KnowledgeEdge:
        """Add or update a directed typed edge on `edge.source`'s canonical Markdown file."""
        validate_claim_id(edge.source)
        validate_claim_id(edge.target)
        existing = self.store.read_claim(edge.source)
        if existing is None:
            raise KeyError(f"Source claim '{edge.source}' does not exist")
        node, edges = existing
        filtered = [
            e
            for e in edges
            if not (
                e.source == edge.source
                and e.target == edge.target
                and e.kind == edge.kind
            )
        ]
        filtered.append(edge)
        self.store.write_claim(node, filtered)
        with self._connect() as conn:
            self._index_claim(conn, node, filtered)
        self.store.append_event(
            action="add_edge",
            actor=actor,
            payload=edge.model_dump(mode="json"),
        )
        return edge

    def _build_downstream_adjacency(
        self,
        nodes_by_id: dict[str, ClaimNode],
        all_edges: list[KnowledgeEdge],
    ) -> dict[str, set[str]]:
        adj: dict[str, set[str]] = {cid: set() for cid in nodes_by_id}
        for edge in all_edges:
            pair = _downstream_targets_for_edge(edge, nodes_by_id)
            if pair is None:
                continue
            upstream, downstream = pair
            if downstream in nodes_by_id:
                adj.setdefault(upstream, set()).add(downstream)
        return adj

    def _collect_downstream_bfs(
        self,
        trigger_id: str,
        adj: dict[str, set[str]],
    ) -> tuple[list[str], list[str]]:
        """Cycle-safe BFS returning `(directly_affected, transitively_affected)` sorted."""
        visited: set[str] = {trigger_id}
        direct: set[str] = set()
        all_affected: set[str] = set()
        queue: deque[tuple[str, int]] = deque([(trigger_id, 0)])

        while queue:
            curr, depth = queue.popleft()
            for nxt in sorted(adj.get(curr, ())):
                if nxt in visited:
                    continue
                visited.add(nxt)
                all_affected.add(nxt)
                if depth == 0:
                    direct.add(nxt)
                queue.append((nxt, depth + 1))

        return sorted(direct), sorted(all_affected)

    def propagate_staleness(
        self, trigger_id: str, reason: str, *, actor: str = "agent"
    ) -> StalenessReport:
        """Transitively mark downstream dependent nodes `STALE` (cycle-safe BFS).

        - `directly_affected`: immediate 1-hop downstream dependents.
        - `transitively_affected`: full transitive downstream closure (including 1-hop and deeper).
        - `affected_manuscript_files`: sorted LaTeX/figure artifact paths touched by the blast radius.
        """
        nodes_by_id, edges_by_source, all_edges = self._load_graph_snapshot()
        if trigger_id not in nodes_by_id:
            raise KeyError(f"Trigger claim '{trigger_id}' does not exist")

        adj = self._build_downstream_adjacency(nodes_by_id, all_edges)
        direct, transitive = self._collect_downstream_bfs(trigger_id, adj)

        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._connect() as conn:
            for cid in transitive:
                node = nodes_by_id[cid]
                if node.status not in {
                    EpistemicStatus.REFUTED,
                    EpistemicStatus.SUPERSEDED,
                    EpistemicStatus.STALE,
                }:
                    updated = node.model_copy(
                        update={"status": EpistemicStatus.STALE, "updated_at": now}
                    )
                    nodes_by_id[cid] = updated
                    edges = edges_by_source.get(cid, [])
                    self.store.write_claim(updated, edges)
                    self._index_claim(conn, updated, edges)

        manuscript_files: set[str] = set()
        for cid in [trigger_id, *transitive]:
            affected_node = nodes_by_id.get(cid)
            if affected_node is None:
                continue
            for art in affected_node.artifacts:
                if art.file and _is_manuscript_path(art.file):
                    manuscript_files.add(art.file)

        report = StalenessReport(
            trigger_id=trigger_id,
            reason=reason,
            directly_affected=direct,
            transitively_affected=transitive,
            affected_manuscript_files=sorted(manuscript_files),
        )
        self.store.append_event(
            action="propagate_staleness",
            actor=actor,
            payload=report.model_dump(mode="json"),
        )
        return report

    def bottleneck_assumptions(
        self, *, subset_ids: set[str] | None = None, top_k: int = 10
    ) -> list[BottleneckAssumption]:
        """Rank assumptions and foundational premises by transitive downstream blast radius."""
        nodes_by_id, _, all_edges = self._load_graph_snapshot()
        adj = self._build_downstream_adjacency(nodes_by_id, all_edges)

        assumption_targets = {
            e.target for e in all_edges if e.kind in {EdgeKind.ASSUMES, EdgeKind.DEPENDS_ON}
        }
        candidates = [
            node
            for cid, node in nodes_by_id.items()
            if node.kind == ClaimKind.ASSUMPTION or cid in assumption_targets
        ]

        ranked: list[BottleneckAssumption] = []
        for node in candidates:
            _, downstream = self._collect_downstream_bfs(node.id, adj)
            if subset_ids is not None:
                downstream = [d for d in downstream if d in subset_ids]
            if not downstream:
                continue
            ranked.append(
                BottleneckAssumption(
                    claim_id=node.id,
                    title=node.title,
                    kind=node.kind,
                    status=node.status,
                    downstream_count=len(downstream),
                    downstream_ids=downstream,
                )
            )
        ranked.sort(key=lambda b: (-b.downstream_count, b.claim_id))
        return ranked[:top_k]

    def refute_claim(
        self,
        claim_id: str,
        reason: str,
        *,
        evidence_id: str | None = None,
        actor: str = "agent",
    ) -> RefutationReport:
        """Mark a claim/assumption `REFUTED`, link optional refuting evidence, and compute blast radius."""
        existing = self.store.read_claim(claim_id)
        if existing is None:
            raise KeyError(f"Claim '{claim_id}' does not exist")
        node, edges = existing
        now = datetime.now(UTC).isoformat(timespec="seconds")
        refuted_node = node.model_copy(
            update={"status": EpistemicStatus.REFUTED, "updated_at": now}
        )
        self.store.write_claim(refuted_node, edges)
        with self._connect() as conn:
            self._index_claim(conn, refuted_node, edges)

        if evidence_id is not None and self.get_node(evidence_id) is not None:
            self.add_edge(
                KnowledgeEdge(
                    source=evidence_id,
                    target=claim_id,
                    kind=EdgeKind.REFUTES,
                    valence=-1.0,
                    note=reason,
                ),
                actor=actor,
            )

        staleness = self.propagate_staleness(
            claim_id, reason=f"refuted: {reason}", actor=actor
        )
        affected_scope = set(staleness.transitively_affected) | {claim_id}
        bottlenecks = self.bottleneck_assumptions(subset_ids=affected_scope)

        self.store.append_event(
            action="refute_claim",
            actor=actor,
            payload={
                "claim_id": claim_id,
                "reason": reason,
                "evidence_id": evidence_id,
                "transitively_affected": staleness.transitively_affected,
                "affected_manuscript_files": staleness.affected_manuscript_files,
            },
        )
        return RefutationReport(
            refuted_id=claim_id,
            trigger_id=staleness.trigger_id,
            reason=staleness.reason,
            directly_affected=staleness.directly_affected,
            transitively_affected=staleness.transitively_affected,
            affected_manuscript_files=staleness.affected_manuscript_files,
            bottleneck_assumptions=bottlenecks,
        )

    def flag_conventions_change(
        self, new_conventions_sha256: str, *, actor: str = "agent"
    ) -> list[StalenessReport]:
        """Flag all claims pinned to an outdated `conventions_sha256` and propagate staleness."""
        nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
        now = datetime.now(UTC).isoformat(timespec="seconds")
        triggers: list[str] = []
        with self._connect() as conn:
            for cid, node in nodes_by_id.items():
                if (
                    node.conventions_sha256
                    and node.conventions_sha256 != new_conventions_sha256
                    and node.status
                    not in {EpistemicStatus.REFUTED, EpistemicStatus.SUPERSEDED}
                ):
                    updated = node.model_copy(
                        update={"status": EpistemicStatus.STALE, "updated_at": now}
                    )
                    self.store.write_claim(updated, edges_by_source.get(cid, []))
                    self._index_claim(conn, updated, edges_by_source.get(cid, []))
                    triggers.append(cid)

        return [
            self.propagate_staleness(
                cid,
                reason=f"conventions_sha256_changed:{new_conventions_sha256[:12]}",
                actor=actor,
            )
            for cid in triggers
        ]

    def flag_logic_hash_change(
        self, old_logic_hash: str, new_logic_hash: str, *, actor: str = "agent"
    ) -> list[StalenessReport]:
        """Flag claims grounded in code whose AST `logic_hash` changed and propagate staleness."""
        nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
        now = datetime.now(UTC).isoformat(timespec="seconds")
        triggers: list[str] = []
        with self._connect() as conn:
            for cid, node in nodes_by_id.items():
                has_match = any(
                    art.logic_hash == old_logic_hash for art in node.artifacts
                )
                if has_match and node.status not in {
                    EpistemicStatus.REFUTED,
                    EpistemicStatus.SUPERSEDED,
                }:
                    updated = node.model_copy(
                        update={"status": EpistemicStatus.STALE, "updated_at": now}
                    )
                    self.store.write_claim(updated, edges_by_source.get(cid, []))
                    self._index_claim(conn, updated, edges_by_source.get(cid, []))
                    triggers.append(cid)

        return [
            self.propagate_staleness(
                cid,
                reason=f"logic_hash_changed:{old_logic_hash[:12]}->{new_logic_hash[:12]}",
                actor=actor,
            )
            for cid in triggers
        ]

    def slice_cone(
        self,
        target_claim_id: str,
        *,
        include_evidence: bool = True,
        max_depth: int | None = None,
        include_bottlenecks: bool = True,
        snapshot: tuple[dict[str, ClaimNode], dict[str, list[KnowledgeEdge]], list[KnowledgeEdge]]
        | None = None,
    ) -> ConeSlice:
        """Extract the minimal focused dependency subgraph for one claim or figure (`lean-atlas`)."""
        nodes_by_id, edges_by_source, all_edges = (
            snapshot if snapshot is not None else self._load_graph_snapshot()
        )
        if target_claim_id not in nodes_by_id:
            raise KeyError(f"Target claim '{target_claim_id}' does not exist")

        incoming_by_target: dict[str, list[KnowledgeEdge]] = {}
        for edge in all_edges:
            incoming_by_target.setdefault(edge.target, []).append(edge)

        cone_ids: set[str] = {target_claim_id}
        queue: deque[tuple[str, int]] = deque([(target_claim_id, 0)])

        upstream_outgoing_kinds = {
            EdgeKind.DEPENDS_ON,
            EdgeKind.ASSUMES,
            EdgeKind.DERIVED_FROM,
            EdgeKind.VALID_IN,
            EdgeKind.VISUALIZES,
        }
        if include_evidence:
            upstream_outgoing_kinds.add(EdgeKind.CITES)

        while queue:
            curr, depth = queue.popleft()
            if max_depth is not None and depth >= max_depth:
                continue

            next_ids: set[str] = set()
            for edge in edges_by_source.get(curr, []):
                if edge.kind in upstream_outgoing_kinds and edge.target in nodes_by_id:
                    next_ids.add(edge.target)

            if include_evidence:
                for edge in incoming_by_target.get(curr, []):
                    if (
                        edge.kind in {EdgeKind.SUPPORTS, EdgeKind.REFUTES}
                        and edge.source in nodes_by_id
                    ):
                        next_ids.add(edge.source)
            # Also handle inverted Claim --visualizes--> Figure if target is a Figure
            curr_node = nodes_by_id[curr]
            if curr_node.kind == ClaimKind.FIGURE:
                for edge in incoming_by_target.get(curr, []):
                    if (
                        edge.kind == EdgeKind.VISUALIZES
                        and edge.source in nodes_by_id
                    ):
                        next_ids.add(edge.source)

            for nxt in sorted(next_ids):
                if nxt not in cone_ids:
                    cone_ids.add(nxt)
                    queue.append((nxt, depth + 1))

        cone_nodes = [nodes_by_id[cid] for cid in sorted(cone_ids)]
        cone_edges = [
            e for e in all_edges if e.source in cone_ids and e.target in cone_ids
        ]
        bottlenecks = (
            self.bottleneck_assumptions(subset_ids=cone_ids) if include_bottlenecks else []
        )
        return ConeSlice(
            target_id=target_claim_id,
            include_evidence=include_evidence,
            nodes=cone_nodes,
            edges=cone_edges,
            bottleneck_assumptions=bottlenecks,
        )

    def _simulate_operations(
        self,
        nodes: dict[str, ClaimNode],
        edges_by_source: dict[str, list[KnowledgeEdge]],
        operations: list[dict[str, Any]],
    ) -> tuple[dict[str, ClaimNode], dict[str, list[KnowledgeEdge]], set[str], set[str]]:
        """Apply refactor operations to an in-memory copy of the graph without touching disk.

        Returns `(new_nodes, new_edges_by_source, touched_ids, deleted_ids)`.
        """
        sim_nodes = {cid: node.model_copy(deep=True) for cid, node in nodes.items()}
        sim_edges: dict[str, list[KnowledgeEdge]] = {
            cid: [e.model_copy(deep=True) for e in elist]
            for cid, elist in edges_by_source.items()
        }
        touched: set[str] = set()
        deleted: set[str] = set()

        def _add_sim_edge(edge: KnowledgeEdge) -> None:
            elist = sim_edges.setdefault(edge.source, [])
            elist[:] = [
                e
                for e in elist
                if not (
                    e.source == edge.source
                    and e.target == edge.target
                    and e.kind == edge.kind
                )
            ]
            elist.append(edge)
            touched.add(edge.source)

        for op_spec in operations:
            if not isinstance(op_spec, Mapping):
                raise ValueError(
                    f"Each Knowledge PR operation must be a dict with an 'op' key, got {type(op_spec).__name__}."
                )
            op = str(op_spec.get("op", "")).strip().lower()
            if op == "merge":
                if "source_ids" not in op_spec or "target_id" not in op_spec:
                    raise ValueError(
                        "merge operation requires 'source_ids' (list[str]) and 'target_id' (str)."
                    )
                source_ids = [str(s) for s in op_spec["source_ids"]]
                if not source_ids:
                    raise ValueError("merge operation requires a non-empty 'source_ids' list.")
                target_id = validate_claim_id(str(op_spec["target_id"]))
                missing = [s for s in source_ids if s not in sim_nodes]
                if missing:
                    raise KeyError(f"Cannot merge missing claims: {missing}")

                merged_artifacts: list[ArtifactRef] = []
                seen_art: set[str] = set()
                merged_tags: list[str] = []
                merged_regime: dict[str, Any] = {}
                statements: list[str] = []

                for sid in source_ids:
                    snode = sim_nodes[sid]
                    if snode.statement:
                        statements.append(snode.statement)
                    merged_regime.update(snode.regime)
                    for tag in snode.tags:
                        if tag not in merged_tags:
                            merged_tags.append(tag)
                    for art in snode.artifacts:
                        key = json.dumps(art.model_dump(mode="json"), sort_keys=True)
                        if key not in seen_art:
                            seen_art.add(key)
                            merged_artifacts.append(art)

                first = sim_nodes[source_ids[0]]
                target_node = ClaimNode(
                    id=target_id,
                    kind=ClaimKind(str(op_spec.get("kind", first.kind.value))),
                    title=str(op_spec.get("title", first.title)),
                    statement=str(
                        op_spec.get("statement", "\n\n".join(statements))
                    ),
                    status=EpistemicStatus(
                        str(op_spec.get("status", EpistemicStatus.PROPOSED.value))
                    ),
                    priority=ClaimPriority(
                        str(op_spec.get("priority", first.priority.value))
                    ),
                    priority_rationale=str(
                        op_spec.get("priority_rationale", first.priority_rationale)
                    ),
                    spine_order=op_spec.get("spine_order", first.spine_order),
                    regime=dict(op_spec.get("regime", merged_regime)),
                    artifacts=merged_artifacts,
                    tags=list(op_spec.get("tags", merged_tags)),
                    conventions_sha256=first.conventions_sha256,
                    cluster=op_spec.get("cluster", first.cluster),
                    color=op_spec.get("color", first.color),
                )
                sim_nodes[target_id] = target_node
                sim_edges.setdefault(target_id, [])
                touched.add(target_id)

                # Redirect outgoing edges of merged sources onto target_id & mark sources superseded
                for sid in source_ids:
                    for edge in list(sim_edges.get(sid, [])):
                        if edge.target not in source_ids and edge.target != target_id:
                            _add_sim_edge(
                                KnowledgeEdge(
                                    source=target_id,
                                    target=edge.target,
                                    kind=edge.kind,
                                    valence=edge.valence,
                                    note=edge.note,
                                )
                            )
                    _add_sim_edge(
                        KnowledgeEdge(
                            source=target_id,
                            target=sid,
                            kind=EdgeKind.SUPERSEDES,
                            valence=1.0,
                            note="merged",
                        )
                    )
                    # Redirect incoming edges from other nodes onto target_id
                    for other_id, other_edges in sim_edges.items():
                        if other_id == target_id or other_id in source_ids:
                            continue
                        changed_other = False
                        new_other: list[KnowledgeEdge] = []
                        for e in other_edges:
                            if e.target == sid:
                                new_other.append(
                                    e.model_copy(update={"target": target_id})
                                )
                                changed_other = True
                            else:
                                new_other.append(e)
                        if changed_other:
                            sim_edges[other_id] = new_other
                            touched.add(other_id)

                    if op_spec.get("delete_sources"):
                        sim_nodes.pop(sid, None)
                        sim_edges.pop(sid, None)
                        deleted.add(sid)
                        touched.add(sid)
                    else:
                        sim_nodes[sid] = sim_nodes[sid].model_copy(
                            update={"status": EpistemicStatus.SUPERSEDED}
                        )
                        touched.add(sid)

            elif op == "split":
                raw_source = op_spec.get("source_id") or op_spec.get("node_id")
                if not raw_source or "new_nodes" not in op_spec:
                    raise ValueError(
                        "split operation requires 'source_id' (str) and 'new_nodes' (list[dict])."
                    )
                source_id = str(raw_source)
                if source_id not in sim_nodes:
                    raise KeyError(f"Cannot split missing claim '{source_id}'")
                src_node = sim_nodes[source_id]
                new_specs = op_spec["new_nodes"]
                preserve_edges = bool(op_spec.get("preserve_edges", True))

                for spec in new_specs:
                    nid = validate_claim_id(str(spec["id"]))
                    raw_arts = spec.get(
                        "artifacts",
                        [a.model_dump(mode="json") for a in src_node.artifacts],
                    )
                    new_node = ClaimNode(
                        id=nid,
                        kind=ClaimKind(str(spec.get("kind", src_node.kind.value))),
                        title=str(spec.get("title", nid)),
                        statement=str(spec.get("statement", "")),
                        status=EpistemicStatus(
                            str(spec.get("status", EpistemicStatus.PROPOSED.value))
                        ),
                        priority=ClaimPriority(
                            str(spec.get("priority", src_node.priority.value))
                        ),
                        priority_rationale=str(
                            spec.get("priority_rationale", src_node.priority_rationale)
                        ),
                        spine_order=spec.get("spine_order", src_node.spine_order),
                        regime=dict(spec.get("regime", src_node.regime)),
                        artifacts=[_coerce_artifact_ref(a) for a in raw_arts],
                        tags=list(spec.get("tags", src_node.tags)),
                        conventions_sha256=src_node.conventions_sha256,
                        cluster=spec.get("cluster", src_node.cluster),
                        color=spec.get("color", src_node.color),
                    )
                    sim_nodes[nid] = new_node
                    sim_edges.setdefault(nid, [])
                    touched.add(nid)
                    _add_sim_edge(
                        KnowledgeEdge(
                            source=nid,
                            target=source_id,
                            kind=EdgeKind.SUPERSEDES,
                            valence=1.0,
                            note="split",
                        )
                    )
                    if preserve_edges:
                        for edge in sim_edges.get(source_id, []):
                            _add_sim_edge(
                                KnowledgeEdge(
                                    source=nid,
                                    target=edge.target,
                                    kind=edge.kind,
                                    valence=edge.valence,
                                    note=edge.note,
                                )
                            )

                sim_nodes[source_id] = src_node.model_copy(
                    update={"status": EpistemicStatus.SUPERSEDED}
                )
                touched.add(source_id)

            elif op == "supersede":
                if "old_id" not in op_spec or "new_id" not in op_spec:
                    raise ValueError(
                        "supersede operation requires 'old_id' (str) and 'new_id' (str)."
                    )
                old_id = str(op_spec["old_id"])
                new_id = validate_claim_id(str(op_spec["new_id"]))
                if old_id not in sim_nodes:
                    raise KeyError(f"Cannot supersede missing claim '{old_id}'")
                if new_id not in sim_nodes:
                    if "new_node" in op_spec and isinstance(op_spec["new_node"], dict):
                        payload = dict(op_spec["new_node"])
                        payload["id"] = new_id
                        if "artifacts" in payload and isinstance(payload["artifacts"], list):
                            payload["artifacts"] = [
                                _coerce_artifact_ref(a).model_dump(mode="python")
                                for a in payload["artifacts"]
                            ]
                        sim_nodes[new_id] = ClaimNode.model_validate(payload)
                        sim_edges.setdefault(new_id, [])
                        touched.add(new_id)
                    else:
                        raise KeyError(
                            f"Replacement claim '{new_id}' does not exist and 'new_node' was not provided"
                        )
                sim_nodes[old_id] = sim_nodes[old_id].model_copy(
                    update={"status": EpistemicStatus.SUPERSEDED}
                )
                touched.add(old_id)
                _add_sim_edge(
                    KnowledgeEdge(
                        source=new_id,
                        target=old_id,
                        kind=EdgeKind.SUPERSEDES,
                        valence=1.0,
                        note=str(op_spec.get("note", "")),
                    )
                )

            elif op == "recluster":
                raw_ids = op_spec.get("node_ids") or op_spec.get("claim_ids") or op_spec.get("ids")
                if not raw_ids:
                    raise ValueError(
                        "recluster operation requires 'node_ids' (list[str]) and 'cluster'."
                    )
                node_ids = [str(n) for n in raw_ids]
                cluster = op_spec.get("cluster")
                color = op_spec.get("color", _UNSET)
                for nid in node_ids:
                    if nid not in sim_nodes:
                        raise KeyError(f"Cannot recluster missing claim '{nid}'")
                    updates: dict[str, Any] = {"cluster": cluster}
                    if color is not _UNSET:
                        updates["color"] = color
                    sim_nodes[nid] = sim_nodes[nid].model_copy(update=updates)
                    touched.add(nid)

            elif op == "update_node":
                raw_nid = op_spec.get("node_id") or op_spec.get("claim_id") or op_spec.get("id")
                if not raw_nid:
                    raise ValueError(
                        "update_node requires 'node_id' (e.g. "
                        "{'op': 'update_node', 'node_id': 'C-01', 'fields': {'append_statement': '...'}})."
                    )
                nid = str(raw_nid)
                if nid not in sim_nodes:
                    raise KeyError(f"Cannot update missing claim '{nid}'")

                raw_fields: Any = None
                for alias in ("fields", "updates", "changes", "patch"):
                    if alias in op_spec and op_spec[alias] is not None:
                        raw_fields = op_spec[alias]
                        break
                if raw_fields is not None and not isinstance(raw_fields, Mapping):
                    raise ValueError(
                        f"update_node 'fields' must be a mapping, got {type(raw_fields).__name__}."
                    )
                fields: dict[str, Any] = dict(raw_fields) if isinstance(raw_fields, Mapping) else {}
                for top_k in _UPDATE_NODE_FIELD_KEYS:
                    if top_k in op_spec and top_k not in fields:
                        fields[top_k] = op_spec[top_k]

                curr_node = sim_nodes[nid]
                merged_payload = curr_node.model_dump(mode="python")

                # Non-destructive statement appending (preserves all existing human notes)
                append_stmt_raw = fields.pop("append_statement", None)
                if append_stmt_raw is not None:
                    addition = str(append_stmt_raw).strip()
                    base_stmt = str(fields.get("statement", curr_node.statement)).rstrip()
                    if addition:
                        if addition not in base_stmt:
                            fields["statement"] = (
                                f"{base_stmt}\n\n{addition}" if base_stmt else addition
                            )
                        else:
                            fields["statement"] = base_stmt

                # Artifact coercion (`path` -> `file`) and non-destructive `add_artifacts` merging
                if "artifacts" in fields and fields["artifacts"] is not None:
                    if not isinstance(fields["artifacts"], list):
                        raise ValueError("update_node 'artifacts' must be a list of artifact dicts.")
                    coerced_base = [_coerce_artifact_ref(a) for a in fields["artifacts"]]
                    fields["artifacts"] = coerced_base
                else:
                    coerced_base = list(curr_node.artifacts)

                add_arts_raw = fields.pop("add_artifacts", None)
                if add_arts_raw is not None:
                    if not isinstance(add_arts_raw, list):
                        raise ValueError(
                            "update_node 'add_artifacts' must be a list of artifact dicts."
                        )
                    incoming_arts = [_coerce_artifact_ref(a) for a in add_arts_raw]
                    fields["artifacts"] = _merge_artifact_refs(coerced_base, incoming_arts)

                # Non-destructive `add_tags` merging
                add_tags_raw = fields.pop("add_tags", None)
                if add_tags_raw is not None:
                    base_tags = list(fields.get("tags", curr_node.tags))
                    for t in add_tags_raw:
                        t_str = str(t)
                        if t_str not in base_tags:
                            base_tags.append(t_str)
                    fields["tags"] = base_tags

                # Non-destructive `add_regime` / `merge_regime` merging
                for rkey in ("add_regime", "merge_regime"):
                    extra_regime = fields.pop(rkey, None)
                    if isinstance(extra_regime, Mapping):
                        base_regime = dict(fields.get("regime", curr_node.regime))
                        base_regime.update(extra_regime)
                        fields["regime"] = base_regime

                merged_payload.update(fields)
                merged_payload["id"] = nid
                sim_nodes[nid] = ClaimNode.model_validate(merged_payload)
                touched.add(nid)

            elif op == "add_edge":
                raw_src = op_spec.get("source") or op_spec.get("from")
                raw_tgt = op_spec.get("target") or op_spec.get("to")
                raw_kind = op_spec.get("kind") or op_spec.get("edge_kind")
                if not raw_src or not raw_tgt or not raw_kind:
                    raise ValueError(
                        "add_edge requires 'source', 'target', and 'kind' "
                        "(e.g. {'op': 'add_edge', 'source': 'C-01', 'target': 'A-01', 'kind': 'depends_on'})."
                    )
                edge = KnowledgeEdge(
                    source=str(raw_src),
                    target=str(raw_tgt),
                    kind=EdgeKind(str(raw_kind)),
                    valence=float(op_spec.get("valence", 1.0)),
                    note=str(op_spec.get("note", "")),
                )
                if edge.source not in sim_nodes:
                    raise KeyError(f"Edge source '{edge.source}' does not exist")
                _add_sim_edge(edge)

            elif op == "remove_edge":
                raw_src = op_spec.get("source") or op_spec.get("from")
                raw_tgt = op_spec.get("target") or op_spec.get("to")
                raw_kind = op_spec.get("kind") or op_spec.get("edge_kind")
                if not raw_src or not raw_tgt or not raw_kind:
                    raise ValueError("remove_edge requires 'source', 'target', and 'kind'.")
                src = str(raw_src)
                tgt = str(raw_tgt)
                kind = EdgeKind(str(raw_kind))
                if src in sim_edges:
                    sim_edges[src] = [
                        e
                        for e in sim_edges[src]
                        if not (e.source == src and e.target == tgt and e.kind == kind)
                    ]
                    touched.add(src)
            else:
                supported = ", ".join(_SUPPORTED_PR_OPS)
                raise ValueError(
                    f"Unsupported Knowledge PR operation: {op!r}. Supported ops: {supported}."
                )

        return sim_nodes, sim_edges, touched, deleted

    def propose_refactor(
        self,
        title: str,
        rationale: str,
        operations: list[dict[str, Any]],
        *,
        concurrency_conflict: bool = False,
    ) -> KnowledgePRProposal:
        """Preview a graph refactor as a unified diff WITHOUT mutating canonical files."""
        # Always rebuild disposable SQLite index from canonical Markdown so direct VS Code edits are visible.
        self.rebuild_index()
        nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
        sim_nodes, sim_edges, touched, deleted = self._simulate_operations(
            nodes_by_id, edges_by_source, copy.deepcopy(operations)
        )

        diff_chunks: list[str] = []
        affected_nodes: list[str] = []
        for cid in sorted(touched):
            before_text = (
                render_claim_markdown(nodes_by_id[cid], edges_by_source.get(cid, []))
                if cid in nodes_by_id
                else ""
            )
            after_text = (
                ""
                if cid in deleted or cid not in sim_nodes
                else render_claim_markdown(sim_nodes[cid], sim_edges.get(cid, []))
            )
            if before_text == after_text:
                continue
            affected_nodes.append(cid)
            chunk = "".join(
                difflib.unified_diff(
                    before_text.splitlines(keepends=True),
                    after_text.splitlines(keepends=True),
                    fromfile=f"a/knowledge/claims/{cid}.md",
                    tofile=f"b/knowledge/claims/{cid}.md",
                )
            )
            if chunk:
                diff_chunks.append(chunk)

        unified_diff = "\n".join(diff_chunks)
        digest_src = json.dumps(
            {
                "title": title,
                "rationale": rationale,
                "operations": operations,
                "affected_nodes": affected_nodes,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        proposal_id = f"kpr-{hashlib.sha256(digest_src).hexdigest()[:12]}"

        proposal = KnowledgePRProposal(
            proposal_id=proposal_id,
            title=title,
            rationale=rationale,
            operations=operations,
            affected_nodes=affected_nodes,
            unified_diff=unified_diff,
            concurrency_conflict=concurrency_conflict,
        )
        # Cache proposal metadata in disposable `.research/proposals/` (never touches canonical `knowledge/`).
        self.proposals_dir.mkdir(parents=True, exist_ok=True)
        (self.proposals_dir / f"{proposal_id}.json").write_text(
            proposal.model_dump_json(indent=2), encoding="utf-8"
        )
        return proposal

    def load_proposal(self, proposal_id: str) -> KnowledgePRProposal | None:
        """Load a previously cached Knowledge PR proposal by ID."""
        validate_claim_id(proposal_id)
        path = self.proposals_dir / f"{proposal_id}.json"
        if not path.exists():
            return None
        return KnowledgePRProposal.model_validate_json(path.read_text(encoding="utf-8"))

    def apply_proposal(
        self,
        proposal: KnowledgePRProposal | str,
        *,
        actor: str = "human",
        propagate_staleness: bool = True,
    ) -> list[str]:
        """Explicitly apply a reviewed Knowledge PR proposal to canonical Markdown + SQLite."""
        if isinstance(proposal, str):
            loaded = self.load_proposal(proposal)
            if loaded is None:
                raise KeyError(f"Knowledge PR proposal '{proposal}' not found")
            proposal_obj = loaded
        else:
            proposal_obj = proposal

        # Always rebuild disposable SQLite index from canonical Markdown before applying PR.
        self.rebuild_index()
        nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
        sim_nodes, sim_edges, touched, deleted = self._simulate_operations(
            nodes_by_id, edges_by_source, copy.deepcopy(proposal_obj.operations)
        )

        now = datetime.now(UTC).isoformat(timespec="seconds")
        semantically_changed: list[str] = []
        applied: list[str] = []

        with self._connect() as conn:
            for cid in sorted(touched):
                if cid in deleted or cid not in sim_nodes:
                    self.store.delete_claim(cid)
                    conn.execute("DELETE FROM edges WHERE source = ?", (cid,))
                    conn.execute("DELETE FROM nodes WHERE id = ?", (cid,))
                    applied.append(cid)
                    continue

                old_node = nodes_by_id.get(cid)
                new_node = sim_nodes[cid].model_copy(update={"updated_at": now})
                new_edges = sim_edges.get(cid, [])
                self.store.write_claim(new_node, new_edges)
                self._index_claim(conn, new_node, new_edges)
                applied.append(cid)

                if old_node is not None:
                    content_changed = _content_sha256(old_node) != _content_sha256(new_node)
                    invalidating_status = (
                        new_node.status != old_node.status
                        and new_node.status
                        in {
                            EpistemicStatus.REFUTED,
                            EpistemicStatus.STALE,
                            EpistemicStatus.SUPERSEDED,
                            EpistemicStatus.QUARANTINED,
                        }
                    )
                    if content_changed or invalidating_status:
                        semantically_changed.append(cid)

        self.store.append_event(
            action="apply_knowledge_pr",
            actor=actor,
            payload={
                "proposal_id": proposal_obj.proposal_id,
                "title": proposal_obj.title,
                "applied_nodes": applied,
                "deleted_nodes": sorted(deleted),
            },
        )

        if propagate_staleness:
            for cid in semantically_changed:
                if cid not in deleted and cid in sim_nodes:
                    self.propagate_staleness(
                        cid,
                        reason=f"knowledge_pr:{proposal_obj.proposal_id}",
                        actor=actor,
                    )

        prop_file = self.proposals_dir / f"{proposal_obj.proposal_id}.json"
        if prop_file.is_file():
            prop_file.unlink()

        return applied

    def verify_event_log(self) -> ChainVerificationResult:
        """Verify the SHA-256 hash chain of `knowledge/events.jsonl`."""
        return self.store.verify_chain()

    def latest_event_seq(self) -> int:
        """Return the latest monotonic event sequence number from `knowledge/events.jsonl`."""
        return self.store.latest_event_seq()

    def check_claim_concurrency(
        self,
        claim_id: str,
        *,
        expected_event_seq: int | None = None,
        expected_semantic_sha256: str | None = None,
    ) -> tuple[bool, str]:
        """Return `(has_conflict, reason)` if `claim_id` changed after a caller's context snapshot."""
        existing_pair = self.store.read_claim(claim_id)
        if expected_semantic_sha256 and existing_pair is not None:
            actual_sha = existing_pair[0].semantic_sha256()
            if actual_sha != expected_semantic_sha256:
                return (
                    True,
                    f"Claim '{claim_id}' semantic hash changed since snapshot "
                    f"({expected_semantic_sha256[:12]} != {actual_sha[:12]}).",
                )
        if expected_event_seq is not None:
            latest_seq = self.latest_event_seq()
            if latest_seq > expected_event_seq:
                for ev in self.store.read_events():
                    if ev.seq <= expected_event_seq or ev.action == "update_visual_layout":
                        continue
                    payload = ev.payload or {}
                    touched_scalars = {
                        payload.get("claim_id"),
                        payload.get("node_id"),
                        payload.get("source"),
                        payload.get("target"),
                        payload.get("trigger_id"),
                        payload.get("root_claim_id"),
                    }
                    touched_lists = (
                        payload.get("applied_nodes"),
                        payload.get("directly_affected"),
                        payload.get("transitively_affected"),
                        payload.get("stale_ids"),
                        payload.get("affected_ids"),
                    )
                    in_list = any(
                        isinstance(seq_val, list) and claim_id in seq_val
                        for seq_val in touched_lists
                    )
                    if claim_id in touched_scalars or in_list:
                        return (
                            True,
                            f"Claim '{claim_id}' was modified in event #{ev.seq} ({ev.action}) "
                            f"after snapshot event_seq={expected_event_seq} (latest={latest_seq}).",
                        )
        return False, ""

    @staticmethod
    def is_claim_protected(
        existing: ClaimNode,
        curator_watermarks: Mapping[str, str] | None = None,
    ) -> tuple[bool, str]:
        """Return `(protected, reason)` for an existing claim node."""
        return is_claim_protected(existing, curator_watermarks)
