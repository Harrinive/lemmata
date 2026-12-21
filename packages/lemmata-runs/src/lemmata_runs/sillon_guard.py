"""Runtime safety wrappers mitigating all 6 audited `balerat/sillon` bugs.

Audited issues mitigated (`docs/study/02-repo-audits/balerat--sillon.md`):
1. Zip-slip path traversal on `.sillon` bundle import (`validate_bundle_zip`, `safe_extract_bundle_zip`).
2. Unescaped SQL interpolation on filter keys (`validate_filter_key`, `safe_json_extract_path`).
3. SQLite WAL & `busy_timeout` bypass on custom `storage_root` (`enforce_sqlite_wal`, `connect_wal_sqlite`).
4. Unbounded `sys.excepthook` chain leak across long sweep loops (`safe_excepthook_scope`).
5. Destructive GC gaps — unguarded deletion of pinned runs or parents (`check_safe_prune_targets`).
6. Private NumPy 2.x `numpy._core` import & `pickle.dumps` array hashing (`canonical_array_sha256`,
   `sha256_file`).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import stat
import sys
import zipfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np

_FILTER_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_MAX_FILTER_KEY_LEN = 128


class ZipSlipError(ValueError):
    """Raised when a ZIP bundle member escapes or threatens `target_root`."""


class InvalidFilterKeyError(ValueError):
    """Raised when a parameter/metadata filter key fails strict allowlist validation."""


def _validate_zip_member_path(member_name: str, root_resolved: Path) -> Path:
    """Validate one ZIP member path and return its safe resolved destination inside `target_root`."""
    if not member_name or "\x00" in member_name:
        raise ZipSlipError(f"Unsafe empty or NUL-containing ZIP member: {member_name!r}")

    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or _WINDOWS_DRIVE_RE.match(normalized):
        raise ZipSlipError(f"Absolute or drive-prefixed ZIP member rejected: {member_name!r}")

    posix = PurePosixPath(normalized)
    if any(part == ".." for part in posix.parts):
        raise ZipSlipError(f"Parent directory traversal ('..') rejected in ZIP member: {member_name!r}")

    # Filter out redundant '.' segments cleanly.
    clean_parts = [part for part in posix.parts if part not in ("", ".")]
    if not clean_parts:
        raise ZipSlipError(f"Degenerate ZIP member path rejected: {member_name!r}")

    candidate = (root_resolved.joinpath(*clean_parts)).resolve()
    if not candidate.is_relative_to(root_resolved):
        raise ZipSlipError(
            f"ZIP member {member_name!r} resolves outside target_root ({root_resolved})"
        )
    if candidate == root_resolved:
        raise ZipSlipError(f"ZIP member {member_name!r} resolves to target_root itself")
    return candidate


def validate_bundle_zip(zip_path: Path | str, target_root: Path | str) -> list[str]:
    """Strictly validate every entry in a `.sillon` ZIP bundle before any extraction.

    Rejects:
    - absolute paths (`/etc/passwd`, `C:\\...`, UNC paths),
    - `..` traversal components (POSIX or Windows backslashes),
    - NUL bytes,
    - symlink archive entries (`S_IFLNK`),
    - any resolved destination escaping `target_root.resolve()`.

    Returns the list of validated relative member names.
    """
    archive_path = Path(zip_path)
    if not archive_path.is_file():
        raise FileNotFoundError(f"Bundle archive does not exist: {archive_path}")

    root_resolved = Path(target_root).resolve()
    validated: list[str] = []

    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in zf.infolist():
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ZipSlipError(f"Symlink entry rejected in ZIP bundle: {info.filename!r}")
            _validate_zip_member_path(info.filename, root_resolved)
            validated.append(info.filename)

    return validated


def safe_extract_bundle_zip(zip_path: Path | str, target_root: Path | str) -> list[Path]:
    """Validate ALL entries fail-closed first, then safely extract into `target_root`."""
    archive_path = Path(zip_path)
    root_resolved = Path(target_root).resolve()
    # Phase 1: full archive validation before creating or writing any file.
    validate_bundle_zip(archive_path, root_resolved)

    root_resolved.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in zf.infolist():
            dest = _validate_zip_member_path(info.filename, root_resolved)
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, dest.open("wb") as dst:
                while chunk := src.read(65536):
                    dst.write(chunk)
            extracted.append(dest)
    return extracted


def validate_filter_key(key: str) -> str:
    """Validate a parameter/result/metadata filter key against a strict dotted-identifier allowlist.

    Blocks SQL injection payloads containing quotes (`'`, `"`), semicolons (`;`), comments (`--`),
    whitespace, or arbitrary expressions.
    """
    if not isinstance(key, str) or not key:
        raise InvalidFilterKeyError("Filter key must be a non-empty string")
    if len(key) > _MAX_FILTER_KEY_LEN:
        raise InvalidFilterKeyError(
            f"Filter key exceeds maximum length ({_MAX_FILTER_KEY_LEN}): {key!r}"
        )
    if not _FILTER_KEY_RE.fullmatch(key):
        raise InvalidFilterKeyError(
            f"Unsafe filter key rejected (must match dotted identifiers): {key!r}"
        )
    return key


def safe_json_extract_path(key: str) -> str:
    """Return a validated SQLite JSON1 path (`$.a.b`) for use as a bound `?` parameter."""
    return f"$.{validate_filter_key(key)}"


def enforce_sqlite_wal(
    db_path: Path | str, *, busy_timeout_ms: int = 10000
) -> dict[str, Any]:
    """Enforce WAL mode, `busy_timeout=10000`, `synchronous=NORMAL`, and `foreign_keys=ON`.

    Mitigates `balerat/sillon` Bug 3 where custom `storage_root` paths bypassed `make_engine`.
    """
    target = Path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    timeout_val = max(1, int(busy_timeout_ms))

    conn = sqlite3.connect(str(target), timeout=timeout_val / 1000.0)
    try:
        journal_mode = str(conn.execute("PRAGMA journal_mode=WAL;").fetchone()[0]).lower()
        conn.execute(f"PRAGMA busy_timeout={timeout_val};")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        actual_timeout = int(conn.execute("PRAGMA busy_timeout;").fetchone()[0])
        actual_sync = int(conn.execute("PRAGMA synchronous;").fetchone()[0])
        actual_fk = int(conn.execute("PRAGMA foreign_keys;").fetchone()[0])
        conn.commit()
    finally:
        conn.close()

    return {
        "db_path": str(target),
        "journal_mode": journal_mode,
        "busy_timeout": actual_timeout,
        "synchronous": actual_sync,
        "foreign_keys": bool(actual_fk),
    }


def connect_wal_sqlite(
    db_path: Path | str,
    *,
    busy_timeout_ms: int = 10000,
    read_only: bool = False,
) -> sqlite3.Connection:
    """Open a SQLite connection with WAL pragmas enforced (or read-only URI mode)."""
    target = Path(db_path)
    timeout_val = max(1, int(busy_timeout_ms))

    if read_only:
        conn = sqlite3.connect(f"{target.resolve().as_uri()}?mode=ro", uri=True, timeout=timeout_val / 1000.0)
        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA busy_timeout={timeout_val};")
        return conn

    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=timeout_val / 1000.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(f"PRAGMA busy_timeout={timeout_val};")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def safe_excepthook_scope(
    on_exception: Callable[[type[BaseException], BaseException, Any], None] | None = None,
) -> Iterator[None]:
    """Restore `sys.excepthook` unconditionally on exit to prevent multi-run sweep leaks.

    Mitigates `balerat/sillon` Bug 4 where each `Tracker.__init__` permanently chained
    `sys.excepthook` without restoring it in `close()`.
    """
    previous_hook = sys.excepthook
    if on_exception is not None:

        def _guarded_hook(exc_type: type[BaseException], exc_value: BaseException, exc_tb: Any) -> None:
            try:
                on_exception(exc_type, exc_value, exc_tb)
            finally:
                previous_hook(exc_type, exc_value, exc_tb)

        sys.excepthook = _guarded_hook
    try:
        yield
    finally:
        sys.excepthook = previous_hook


def check_safe_prune_targets(
    target_run_ids: Sequence[str],
    *,
    pinned_run_ids: set[str] | frozenset[str],
    children_by_parent: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, list[str]]:
    """Classify candidate prune/delete targets into safe vs blocked (mitigating Bug 5).

    Blocks any run that is pinned or still referenced by downstream child runs.
    """
    children_map = children_by_parent or {}
    eligible: list[str] = []
    blocked_pinned: list[str] = []
    blocked_lineage: list[str] = []

    for run_id in target_run_ids:
        if run_id in pinned_run_ids:
            blocked_pinned.append(run_id)
            continue
        dependents = [c for c in children_map.get(run_id, ()) if c not in target_run_ids]
        if dependents:
            blocked_lineage.append(run_id)
            continue
        eligible.append(run_id)

    return {
        "eligible": eligible,
        "blocked_pinned": blocked_pinned,
        "blocked_lineage": blocked_lineage,
    }


def canonical_array_sha256(arr: Any, *, chunk_bytes: int = 4 * 1024 * 1024) -> str:
    """Compute a NumPy 1.x & 2.x safe, streaming canonical SHA-256 over `(dtype, shape, bytes)`.

    Mitigates `balerat/sillon` Bug 6:
    - Uses public `np.ndarray` / `np.asarray` (zero private `numpy._core` imports).
    - Zero `pickle.dumps` (cross-Python stable and avoids 2x RAM spike via chunked `memoryview`).
    - Normalizes numeric/complex endianness to canonical little-endian C-order bytes.
    """
    if chunk_bytes <= 0:
        raise ValueError("chunk_bytes must be positive")

    np_arr = arr if isinstance(arr, np.ndarray) else np.asarray(arr)
    if np_arr.dtype.kind == "O":
        raise TypeError("Object-dtype arrays cannot be hashed canonically without pickle")

    # Canonicalize byte order to little-endian for cross-architecture stability.
    target_dtype = np_arr.dtype
    if target_dtype.byteorder == ">":
        target_dtype = target_dtype.newbyteorder("<")
        np_arr = np_arr.astype(target_dtype, copy=False)
    elif target_dtype.byteorder == "=" and target_dtype.itemsize > 1:
        canonical_dt = target_dtype.newbyteorder("<")
        if canonical_dt != target_dtype:
            np_arr = np_arr.astype(canonical_dt, copy=False)
            target_dtype = canonical_dt

    contiguous = np.ascontiguousarray(np_arr)
    dtype_tag = target_dtype.newbyteorder("<").str if target_dtype.itemsize > 1 else target_dtype.str
    shape_tag = ",".join(str(dim) for dim in contiguous.shape)

    hasher = hashlib.sha256()
    hasher.update(b"lemmata_runs:ndarray:v1\0")
    hasher.update(dtype_tag.encode("ascii") + b"\0")
    hasher.update(shape_tag.encode("ascii") + b"\0")

    if contiguous.size == 0:
        return hasher.hexdigest()

    if contiguous.ndim == 0:
        hasher.update(contiguous.tobytes())
        return hasher.hexdigest()

    flat_view = memoryview(contiguous).cast("B")
    total_len = len(flat_view)
    for offset in range(0, total_len, chunk_bytes):
        hasher.update(flat_view[offset : offset + chunk_bytes])

    return hasher.hexdigest()


def sha256_file(path: Path | str, *, chunk_bytes: int = 1024 * 1024) -> str:
    """Stream SHA-256 of a file on disk (kept strictly separate from value hashing)."""
    file_path = Path(path)
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(chunk_bytes):
            hasher.update(chunk)
    return hasher.hexdigest()


def canonical_value_sha256(value: Any) -> str:
    """Hash a Python scalar/container or NumPy array deterministically without `pickle.dumps`."""
    if isinstance(value, np.ndarray):
        return canonical_array_sha256(value)
    if isinstance(value, np.generic):
        return canonical_array_sha256(np.asarray(value))
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(b"lemmata_runs:value:v1\0" + payload.encode("utf-8")).hexdigest()
