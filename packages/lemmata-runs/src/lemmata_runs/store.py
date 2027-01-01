"""Physics-native simulation provenance store (`LemmataRunStore`) implementing `SimulationStoreAdapter`.

Persists `RunCard`s in WAL-mode SQLite (`.lemmata/runs.sqlite`) with an atomic plain-text JSONL
mirror (`lemmata/runs.jsonl`), multi-run figure provenance sidecar (`register_figure` / `trace_figure`),
N-way sweep decomposition (`diff_sweep`), intersection-only sweep comparison, and an optional
guarded bridge to local `balerat/sillon` projects (`.sillon/`).
"""

from __future__ import annotations

import contextlib
import importlib
import json
import math
import os
import sqlite3
import tempfile
import threading
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lemmata_core.config import (
    FIGURES_JSONL_REL,
    LOCAL_STATE_DIR,
    RUNS_DB_REL,
    RUNS_JSONL_REL,
)
from lemmata_core.paths import file_lock
from lemmata_core.runs import (
    HealthStatus,
    ParameterSplit,
    RunCard,
    RunStatus,
    SweepAxisSummary,
)
from pydantic import BaseModel, Field

from lemmata_runs.sillon_guard import (
    connect_wal_sqlite,
    enforce_sqlite_wal,
    safe_excepthook_scope,
    safe_extract_bundle_zip,
    safe_json_extract_path,
    sha256_file,
    validate_filter_key,
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _flatten_nested(prefix: str, data: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in data.items():
        dotted = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(val, Mapping):
            out.update(_flatten_nested(dotted, val))
        else:
            out[dotted] = val
    return out


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


class FigureProvenance(BaseModel):
    """Multi-run figure provenance record linking a plot file SHA-256 to N contributing runs."""

    figure_id: str
    fig_path: str
    sha256: str
    run_ids: list[str] = Field(default_factory=list)
    used_datasets: list[str] = Field(default_factory=list)
    caption: str = ""
    created_at: str = Field(default_factory=_utc_now_iso)


class MatchedPointDiff(BaseModel):
    """Comparison of one matched physical/numerical coordinate across two sweeps."""

    physical_point: dict[str, Any]
    run_a_id: str
    run_b_id: str
    logic_hash_same: bool
    numerical_diff: dict[str, dict[str, Any]] = Field(default_factory=dict)
    observable_deltas: dict[str, dict[str, Any]] = Field(default_factory=dict)


class AmbiguousPoint(BaseModel):
    physical_point: dict[str, Any]
    run_a_ids: list[str]
    run_b_ids: list[str]


class SweepIntersectionComparison(BaseModel):
    """Intersection-only comparison between sweeps matched on physical/numerical coordinates."""

    sweep_a_ids: list[str] = Field(default_factory=list)
    sweep_b_ids: list[str] = Field(default_factory=list)
    match_keys: list[str] = Field(default_factory=list)
    matched: list[MatchedPointDiff] = Field(default_factory=list)
    ambiguous: list[AmbiguousPoint] = Field(default_factory=list)
    only_in_a: list[str] = Field(default_factory=list)
    only_in_b: list[str] = Field(default_factory=list)


def compare_runcards_intersection(
    cards_a: Sequence[RunCard],
    cards_b: Sequence[RunCard],
    *,
    match_keys: Sequence[str] | None = None,
    observable_keys: Sequence[str] | None = None,
) -> SweepIntersectionComparison:
    """Compare shared complete coordinates; bare match keys select physical parameters.

    Keys prefixed with ``num.`` select numerical parameters. With no explicit keys,
    use shared physical keys. Duplicate coordinates are reported as ambiguous."""
    if match_keys is not None:
        keys = list(match_keys)
    else:
        keys_a: set[str] = set()
        keys_b: set[str] = set()
        for c in cards_a:
            keys_a.update(c.parameters.physical.keys())
        for c in cards_b:
            keys_b.update(c.parameters.physical.keys())
        keys = sorted(keys_a & keys_b)

    def value(card: RunCard, key: str) -> Any:
        return (card.parameters.numerical.get(key[4:]) if key.startswith("num.")
                else card.parameters.physical.get(key))

    for key in keys:
        if not any((key[4:] in c.parameters.numerical if key.startswith("num.")
                    else key in c.parameters.physical) for c in [*cards_a, *cards_b]):
            raise ValueError(f"Unknown match key: {key}")

    def index(cards: Sequence[RunCard]) -> dict[str, list[RunCard]]:
        buckets: dict[str, list[RunCard]] = {}
        for card in cards:
            point = {k: value(card, k) for k in keys}
            buckets.setdefault(_canonical_json(point), []).append(card)
        return buckets

    incomplete_a = [c for c in cards_a if any(value(c, k) is None for k in keys)]
    incomplete_b = [c for c in cards_b if any(value(c, k) is None for k in keys)]
    index_a = index([c for c in cards_a if c not in incomplete_a])
    index_b = index([c for c in cards_b if c not in incomplete_b])
    shared_sigs = sorted(index_a.keys() & index_b.keys())
    only_in_a = [c.run_id for sig, rows in index_a.items() if sig not in index_b for c in rows]
    only_in_b = [c.run_id for sig, rows in index_b.items() if sig not in index_a for c in rows]
    only_in_a.extend(c.run_id for c in incomplete_a)
    only_in_b.extend(c.run_id for c in incomplete_b)
    ambiguous: list[AmbiguousPoint] = []
    matched: list[MatchedPointDiff] = []
    for sig in shared_sigs:
        rows_a, rows_b = index_a[sig], index_b[sig]
        point = {k: value(rows_a[0], k) for k in keys}
        if len(rows_a) != 1 or len(rows_b) != 1:
            ambiguous.append(AmbiguousPoint(physical_point=point,
                run_a_ids=sorted(c.run_id for c in rows_a),
                run_b_ids=sorted(c.run_id for c in rows_b)))
            continue
        card_a, card_b = rows_a[0], rows_b[0]

        num_keys = sorted(
            set(card_a.parameters.numerical.keys()) | set(card_b.parameters.numerical.keys())
        )
        numerical_diff: dict[str, dict[str, Any]] = {}
        for nk in num_keys:
            va = card_a.parameters.numerical.get(nk)
            vb = card_b.parameters.numerical.get(nk)
            if _canonical_json(va) != _canonical_json(vb):
                numerical_diff[nk] = {"a": va, "b": vb}

        shared_obs = sorted(
            set(card_a.observables.keys()) & set(card_b.observables.keys())
        )
        if observable_keys is not None:
            allowed = set(observable_keys)
            shared_obs = [k for k in shared_obs if k in allowed]

        observable_deltas: dict[str, dict[str, Any]] = {}
        for ok in shared_obs:
            va = card_a.observables[ok]
            vb = card_b.observables[ok]
            if (
                isinstance(va, int | float)
                and not isinstance(va, bool)
                and isinstance(vb, int | float)
                and not isinstance(vb, bool)
            ):
                diff_val = float(vb) - float(va)
                abs_diff = abs(diff_val)
                denom = abs(float(va))
                rel_diff = (abs_diff / denom) if denom > 0 and math.isfinite(abs_diff) else None
                observable_deltas[ok] = {
                    "a": float(va),
                    "b": float(vb),
                    "delta": diff_val,
                    "abs_diff": abs_diff,
                    "rel_diff": rel_diff,
                }
            else:
                observable_deltas[ok] = {
                    "a": va,
                    "b": vb,
                    "equal": _canonical_json(va) == _canonical_json(vb),
                }

        matched.append(
            MatchedPointDiff(
                physical_point=point,
                run_a_id=card_a.run_id,
                run_b_id=card_b.run_id,
                logic_hash_same=(card_a.logic_hash == card_b.logic_hash),
                numerical_diff=numerical_diff,
                observable_deltas=observable_deltas,
            )
        )

    return SweepIntersectionComparison(
        sweep_a_ids=[c.run_id for c in cards_a],
        sweep_b_ids=[c.run_id for c in cards_b],
        match_keys=keys,
        matched=matched,
        ambiguous=ambiguous,
        only_in_a=only_in_a,
        only_in_b=only_in_b,
    )


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    logic_hash TEXT,
    ast_hash TEXT,
    source_hash TEXT,
    conventions_sha256 TEXT,
    overall_health TEXT NOT NULL,
    pinned INTEGER NOT NULL DEFAULT 0,
    started_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    parameters_json TEXT NOT NULL,
    observables_json TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    figures_json TEXT NOT NULL,
    hdf5_datasets_json TEXT NOT NULL,
    card_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_runs_pinned ON runs(pinned);
CREATE INDEX IF NOT EXISTS ix_runs_logic_hash ON runs(logic_hash);
CREATE INDEX IF NOT EXISTS ix_runs_status ON runs(status);

CREATE TABLE IF NOT EXISTS figures (
    figure_id TEXT PRIMARY KEY,
    fig_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    run_ids_json TEXT NOT NULL,
    used_datasets_json TEXT NOT NULL,
    caption TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_figures_sha256 ON figures(sha256);
CREATE INDEX IF NOT EXISTS ix_figures_path ON figures(fig_path);
"""


_INITIALIZED_DB_LOCK = threading.Lock()
_INITIALIZED_DB_INODES: set[tuple[str, int]] = set()
_INITIALIZED_DB_INODES_MAX = 512


class LemmataRunStore:
    """Physics-native WAL SQLite + JSONL simulation provenance store.

    Implements `lemmata_core.protocols.SimulationStoreAdapter`.
    """

    adapter_id: str = "lemmata-runs"

    def __init__(
        self,
        project_root: Path | str,
        *,
        db_path: Path | str | None = None,
        jsonl_path: Path | str | None = None,
        figures_jsonl_path: Path | str | None = None,
    ) -> None:
        self.project_root = Path(project_root)
        self.db_path = Path(db_path) if db_path is not None else self.project_root / RUNS_DB_REL
        self.jsonl_path = Path(jsonl_path) if jsonl_path is not None else self.project_root / RUNS_JSONL_REL
        self.figures_jsonl_path = (
            Path(figures_jsonl_path)
            if figures_jsonl_path is not None
            else self.project_root / FIGURES_JSONL_REL
        )
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return connect_wal_sqlite(self.db_path)

    def _init_db(self) -> None:
        try:
            st = self.db_path.stat()
        except OSError:
            st = None
        if st is not None and st.st_size > 0:
            key = (str(self.db_path.resolve()), st.st_ino)
            with _INITIALIZED_DB_LOCK:
                if key in _INITIALIZED_DB_INODES:
                    return

        enforce_sqlite_wal(self.db_path)
        conn = self._connect()
        try:
            conn.executescript(_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

        try:
            st = self.db_path.stat()
            key = (str(self.db_path.resolve()), st.st_ino)
        except OSError:
            return
        with _INITIALIZED_DB_LOCK:
            if len(_INITIALIZED_DB_INODES) >= _INITIALIZED_DB_INODES_MAX:
                _INITIALIZED_DB_INODES.clear()
            _INITIALIZED_DB_INODES.add(key)

    def _sync_runs_jsonl(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute(
            "SELECT card_json FROM runs ORDER BY created_at ASC, run_id ASC"
        ).fetchall()
        lines = [str(row["card_json"]) for row in rows]
        content = ("\n".join(lines) + "\n") if lines else ""
        _atomic_write_text(self.jsonl_path, content)

    def _sync_figures_jsonl(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute(
            "SELECT figure_id, fig_path, sha256, run_ids_json, used_datasets_json, caption, created_at "
            "FROM figures ORDER BY created_at ASC, figure_id ASC"
        ).fetchall()
        lines = [
            FigureProvenance(
                figure_id=str(row["figure_id"]),
                fig_path=str(row["fig_path"]),
                sha256=str(row["sha256"]),
                run_ids=json.loads(str(row["run_ids_json"])),
                used_datasets=json.loads(str(row["used_datasets_json"])),
                caption=str(row["caption"]),
                created_at=str(row["created_at"]),
            ).model_dump_json()
            for row in rows
        ]
        content = ("\n".join(lines) + "\n") if lines else ""
        _atomic_write_text(self.figures_jsonl_path, content)

    def log_run(self, card: RunCard) -> RunCard:
        """Persist or update a `RunCard` in WAL SQLite and mirror to `lemmata/runs.jsonl`."""
        now = _utc_now_iso()
        stored_card = card.model_copy(update={"started_at": card.started_at or now})
        card_json = stored_card.model_dump_json()
        params_json = stored_card.parameters.model_dump_json()
        obs_json = json.dumps(stored_card.observables, sort_keys=True, default=str)
        tags_json = json.dumps(stored_card.tags)
        figs_json = json.dumps(stored_card.figures)
        h5_json = json.dumps(stored_card.hdf5_datasets)

        with file_lock(self.db_path.parent / "runs"):
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT created_at FROM runs WHERE run_id = ?", (stored_card.run_id,)
                ).fetchone()
                created_at = str(existing["created_at"]) if existing is not None else now

                conn.execute(
                    """
                    INSERT INTO runs (
                        run_id, name, status, logic_hash, ast_hash, source_hash,
                        conventions_sha256, overall_health, pinned, started_at,
                        created_at, updated_at, parameters_json, observables_json,
                        tags_json, figures_json, hdf5_datasets_json, card_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(run_id) DO UPDATE SET
                        name = excluded.name,
                        status = excluded.status,
                        logic_hash = excluded.logic_hash,
                        ast_hash = excluded.ast_hash,
                        source_hash = excluded.source_hash,
                        conventions_sha256 = excluded.conventions_sha256,
                        overall_health = excluded.overall_health,
                        pinned = excluded.pinned,
                        started_at = excluded.started_at,
                        updated_at = excluded.updated_at,
                        parameters_json = excluded.parameters_json,
                        observables_json = excluded.observables_json,
                        tags_json = excluded.tags_json,
                        figures_json = excluded.figures_json,
                        hdf5_datasets_json = excluded.hdf5_datasets_json,
                        card_json = excluded.card_json
                    """,
                    (
                        stored_card.run_id,
                        stored_card.name,
                        str(stored_card.status),
                        stored_card.logic_hash,
                        stored_card.ast_hash,
                        stored_card.source_hash,
                        stored_card.conventions_sha256,
                        str(stored_card.overall_health),
                        1 if stored_card.pinned else 0,
                        stored_card.started_at,
                        created_at,
                        now,
                        params_json,
                        obs_json,
                        tags_json,
                        figs_json,
                        h5_json,
                        card_json,
                    ),
                )
                conn.commit()
                self._sync_runs_jsonl(conn)
            finally:
                conn.close()

        return stored_card

    def get_run(self, run_id: str) -> RunCard | None:
        """Fetch one `RunCard` by `run_id`, or return `None` if absent."""
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT card_json FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return RunCard.model_validate_json(str(row["card_json"]))

    def list_runs(
        self,
        *,
        tag: str | None = None,
        limit: int = 50,
        status: RunStatus | None = None,
        pinned: bool | None = None,
        logic_hash: str | None = None,
        param_filters: Mapping[str, Any] | None = None,
    ) -> list[RunCard]:
        """Query runs with safe, strictly validated parameterized SQL filters."""
        clauses: list[str] = []
        params: list[Any] = []

        if status is not None:
            clauses.append("status = ?")
            params.append(str(status))

        if pinned is not None:
            clauses.append("pinned = ?")
            params.append(1 if pinned else 0)

        if logic_hash is not None:
            clauses.append("logic_hash = ?")
            params.append(logic_hash)

        if tag is not None:
            clauses.append(
                "EXISTS (SELECT 1 FROM json_each(runs.tags_json) WHERE json_each.value = ?)"
            )
            params.append(tag)

        if param_filters:
            for raw_key, expected in param_filters.items():
                key = validate_filter_key(raw_key)
                if key.startswith(("physical.", "numerical.")):
                    clauses.append("json_extract(parameters_json, ?) = ?")
                    params.extend([safe_json_extract_path(key), expected])
                else:
                    clauses.append(
                        "(json_extract(parameters_json, ?) = ? OR json_extract(parameters_json, ?) = ?)"
                    )
                    params.extend(
                        [
                            safe_json_extract_path(f"physical.{key}"),
                            expected,
                            safe_json_extract_path(f"numerical.{key}"),
                            expected,
                        ]
                    )

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT card_json FROM runs {where_sql} ORDER BY created_at DESC, run_id DESC LIMIT ?"
        params.append(max(1, int(limit)))

        conn = self._connect()
        try:
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()

        return [RunCard.model_validate_json(str(row["card_json"])) for row in rows]

    def set_pinned(self, run_id: str, pinned: bool) -> RunCard:
        """Toggle a run's `pinned` flag (consumed by `lemmata-gc` protected-root reachability)."""
        card = self.get_run(run_id)
        if card is None:
            raise KeyError(f"Run not found: {run_id!r}")
        updated = card.model_copy(update={"pinned": bool(pinned)})
        return self.log_run(updated)

    def register_figure(
        self,
        fig_path: Path | str,
        run_ids: Sequence[str],
        used_datasets: Sequence[str] | None = None,
        caption: str = "",
    ) -> FigureProvenance:
        """Register multi-run figure provenance indexed by file content SHA-256."""
        path_obj = Path(fig_path)
        if not path_obj.is_file():
            raise FileNotFoundError(f"Figure file does not exist: {path_obj}")

        digest = sha256_file(path_obj)
        resolved = path_obj.resolve()
        proj_resolved = self.project_root.resolve()
        stored_path = (
            resolved.relative_to(proj_resolved).as_posix()
            if resolved.is_relative_to(proj_resolved)
            else str(path_obj)
        )

        ordered_run_ids = list(dict.fromkeys(str(r) for r in run_ids))
        ordered_datasets = list(dict.fromkeys(str(d) for d in (used_datasets or ())))
        record = FigureProvenance(
            figure_id=f"fig-{uuid.uuid4().hex[:12]}",
            fig_path=stored_path,
            sha256=digest,
            run_ids=ordered_run_ids,
            used_datasets=ordered_datasets,
            caption=caption,
            created_at=_utc_now_iso(),
        )

        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO figures (
                    figure_id, fig_path, sha256, run_ids_json,
                    used_datasets_json, caption, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.figure_id,
                    record.fig_path,
                    record.sha256,
                    json.dumps(record.run_ids),
                    json.dumps(record.used_datasets),
                    record.caption,
                    record.created_at,
                ),
            )
            conn.commit()
            self._sync_figures_jsonl(conn)
        finally:
            conn.close()

        # Also bind the figure path onto any existing contributing RunCards so `lemmata-gc`
        # protects figures referenced by pinned runs automatically.
        for run_id in ordered_run_ids:
            card = self.get_run(run_id)
            if card is not None and stored_path not in card.figures:
                self.log_run(card.model_copy(update={"figures": [*card.figures, stored_path]}))

        return record

    def trace_figure_by_sha256(self, digest: str) -> list[FigureProvenance]:
        """Look up all provenance records matching a figure SHA-256 hex digest."""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT figure_id, fig_path, sha256, run_ids_json, used_datasets_json, caption, created_at "
                "FROM figures WHERE sha256 = ? ORDER BY created_at DESC",
                (digest,),
            ).fetchall()
        finally:
            conn.close()

        return [
            FigureProvenance(
                figure_id=str(row["figure_id"]),
                fig_path=str(row["fig_path"]),
                sha256=str(row["sha256"]),
                run_ids=json.loads(str(row["run_ids_json"])),
                used_datasets=json.loads(str(row["used_datasets_json"])),
                caption=str(row["caption"]),
                created_at=str(row["created_at"]),
            )
            for row in rows
        ]

    def trace_figure(self, fig_path: Path | str) -> list[FigureProvenance]:
        """Trace any figure file on disk back to its contributing `run_ids` via SHA-256."""
        path_obj = Path(fig_path)
        if not path_obj.is_file():
            raise FileNotFoundError(f"Figure file does not exist: {path_obj}")
        digest = sha256_file(path_obj)
        return self.trace_figure_by_sha256(digest)

    def _load_required_runs(self, run_ids: Sequence[str]) -> list[RunCard]:
        cards: list[RunCard] = []
        missing: list[str] = []
        for run_id in run_ids:
            card = self.get_run(run_id)
            if card is None:
                missing.append(run_id)
            else:
                cards.append(card)
        if missing:
            raise KeyError(f"Unknown run_id(s): {', '.join(missing)}")
        return cards

    def diff_sweep(self, run_ids: list[str]) -> SweepAxisSummary:
        """Partition parameters across N runs into constant vs varying axes and unique logic hashes."""
        if not run_ids:
            return SweepAxisSummary()

        cards = self._load_required_runs(run_ids)
        flat_per_run: list[dict[str, Any]] = []
        all_keys: set[str] = set()
        for card in cards:
            flat: dict[str, Any] = {}
            flat.update(_flatten_nested("physical", card.parameters.physical))
            flat.update(_flatten_nested("numerical", card.parameters.numerical))
            flat_per_run.append(flat)
            all_keys.update(flat.keys())

        constant_params: dict[str, Any] = {}
        varying_params: dict[str, list[Any]] = {}

        for key in sorted(all_keys):
            values = [run_params.get(key) for run_params in flat_per_run]
            present_all = all(key in run_params for run_params in flat_per_run)
            canonical_vals = {_canonical_json(v) for v in values}
            if present_all and len(canonical_vals) == 1:
                constant_params[key] = values[0]
            else:
                varying_params[key] = values

        unique_logic_hashes = list(
            dict.fromkeys(card.logic_hash for card in cards if card.logic_hash is not None)
        )

        return SweepAxisSummary(
            run_ids=[card.run_id for card in cards],
            constant_params=constant_params,
            varying_params=varying_params,
            unique_logic_hashes=unique_logic_hashes,
        )

    def compare_sweeps_intersection(
        self,
        sweep_a_ids: Sequence[str],
        sweep_b_ids: Sequence[str],
        *,
        match_keys: Sequence[str] | None = None,
        observable_keys: Sequence[str] | None = None,
    ) -> SweepIntersectionComparison:
        """Compare complete shared coordinates using physical or ``num.`` numerical keys."""
        cards_a = self._load_required_runs(sweep_a_ids)
        cards_b = self._load_required_runs(sweep_b_ids)
        return compare_runcards_intersection(
            cards_a,
            cards_b,
            match_keys=match_keys,
            observable_keys=observable_keys,
        )

    def detect_sillon_project(self) -> Path | None:
        """Return `.sillon` directory path if a local `balerat/sillon` project exists."""
        candidate = self.project_root / ".sillon"
        return candidate if candidate.is_dir() else None

    def import_from_sillon(
        self,
        sillon_root: Path | None = None,
        *,
        bundle_zip: Path | None = None,
        target_extract_root: Path | None = None,
    ) -> list[RunCard]:
        """Bridge runs from a local `balerat/sillon` project or validated `.sillon` ZIP bundle.

        - Validates `bundle_zip` via `safe_extract_bundle_zip` (Zip-slip rejection) before extraction.
        - Enforces WAL on any custom `storage_root` SQLite DB (`enforce_sqlite_wal`).
        - Wraps optional `sillonlab`/`silloncore` imports inside `safe_excepthook_scope()`.
        - Gracefully falls back to reading `.sillon/database.sql` directly if `sillonlab` is not installed.
        """
        if bundle_zip is not None:
            extract_dir = (
                Path(target_extract_root)
                if target_extract_root is not None
                else self.project_root / LOCAL_STATE_DIR / "sillon_imported"
            )
            safe_extract_bundle_zip(bundle_zip, extract_dir)
            if sillon_root is None:
                sillon_root = extract_dir

        base_dir = Path(sillon_root) if sillon_root is not None else self.detect_sillon_project()
        if base_dir is None or not base_dir.exists():
            return []

        imported: list[RunCard] = []

        # Attempt optional `sillonlab` bridge inside safe_excepthook_scope first.
        with safe_excepthook_scope():
            try:
                sillonlab = importlib.import_module("sillonlab")
                proj_cls = getattr(sillonlab, "Project", None)
                if proj_cls is not None:
                    proj = proj_cls(str(base_dir.parent if base_dir.name == ".sillon" else base_dir))
                    for srun in proj.query():
                        card = _sillon_obj_to_runcard(srun)
                        imported.append(self.log_run(card))
                    return imported
            except ImportError:
                pass
            except Exception:
                # Fall through to direct SQLite bridge if `.sillon/database.sql` is present.
                pass

        # Direct read-only SQLite bridge for `.sillon/database.sql` (zero hard dependency on sillon).
        db_candidates = [
            base_dir / "database.sql",
            base_dir / ".sillon" / "database.sql",
        ]
        sillon_db = next((p for p in db_candidates if p.is_file()), None)
        if sillon_db is None:
            return imported

        enforce_sqlite_wal(sillon_db)
        conn = connect_wal_sqlite(sillon_db, read_only=True)
        try:
            tables = {
                str(r[0]).lower()
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "simulationtable" not in tables:
                return imported
            rows = conn.execute("SELECT * FROM simulationtable").fetchall()
            for row in rows:
                row_dict = dict(row)
                card = _sillon_row_to_runcard(row_dict)
                imported.append(self.log_run(card))
        finally:
            conn.close()

        return imported


def _parse_json_field(raw: Any, default: Any) -> Any:
    if raw is None:
        return default
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return default
    return raw


def _map_sillon_status(raw_status: Any) -> RunStatus:
    text = str(raw_status or "success").strip().lower()
    mapping = {
        "running": RunStatus.RUNNING,
        "success": RunStatus.SUCCESS,
        "completed": RunStatus.SUCCESS,
        "failed": RunStatus.FAILED,
        "crashed": RunStatus.CRASHED,
        "cancelled": RunStatus.CANCELLED,
    }
    return mapping.get(text, RunStatus.SUCCESS)


def _sillon_row_to_runcard(row: Mapping[str, Any]) -> RunCard:
    params_raw = _parse_json_field(row.get("parameters"), {})
    results_raw = _parse_json_field(row.get("results"), {})
    tags_raw = _parse_json_field(row.get("tag"), [])
    if not isinstance(params_raw, dict):
        params_raw = {}
    if not isinstance(results_raw, dict):
        results_raw = {}
    tags = [str(t) for t in tags_raw] if isinstance(tags_raw, list) else []

    return RunCard(
        run_id=str(row.get("uuid") or row.get("id") or f"sillon-{uuid.uuid4().hex[:8]}"),
        name=str(row.get("name") or "sillon-run"),
        status=_map_sillon_status(row.get("status")),
        logic_hash=str(row["logic_version"]) if row.get("logic_version") else None,
        parameters=ParameterSplit(physical=params_raw, numerical={}),
        observables=results_raw,
        overall_health=HealthStatus.UNVERIFIED,
        tags=tags,
        host=str(row["hostname"]) if row.get("hostname") else None,
        started_at=str(row["started_at"]) if row.get("started_at") else None,
        runtime_seconds=float(row["runtime"]) if row.get("runtime") is not None else None,
    )


def _sillon_obj_to_runcard(srun: Any) -> RunCard:
    params = getattr(srun, "parameters", None) or {}
    results = getattr(srun, "results", None) or {}
    tags = list(getattr(srun, "tags", None) or [])
    return RunCard(
        run_id=str(getattr(srun, "uuid", None) or getattr(srun, "id", f"sillon-{uuid.uuid4().hex[:8]}")),
        name=str(getattr(srun, "name", "sillon-run")),
        status=_map_sillon_status(getattr(srun, "status", "success")),
        logic_hash=getattr(srun, "logic_version", None),
        parameters=ParameterSplit(physical=dict(params), numerical={}),
        observables=dict(results),
        overall_health=HealthStatus.UNVERIFIED,
        tags=[str(t) for t in tags],
        host=getattr(srun, "hostname", None),
        started_at=getattr(srun, "started_at", None),
        runtime_seconds=getattr(srun, "runtime", None),
    )
