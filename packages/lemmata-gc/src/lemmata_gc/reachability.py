"""Multi-root reference reachability collector for reference-aware safe cleanup."""

from __future__ import annotations

import json
import re
import sqlite3
import urllib.parse
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from lemmata_core.config import (
    CLAIMS_REL,
    LOCAL_STATE_DIR,
    RUNS_DB_REL,
    RUNS_JSONL_REL,
    TRASH_REL,
)
from lemmata_core.models import ProtectedReference, ProtectedRootKind

_SKIP_DIRS = frozenset({".git", ".venv", "node_modules", "__pycache__"})

_LATEX_REF_RE = re.compile(
    r"\\(includegraphics|input|include|ckfigure|cktable|bibliography|addbibresource)"
    r"(?:\s*\[[^\]]*\])*\s*\{([^}]+)\}"
)

_LATEX_EXT_CANDIDATES: dict[str, tuple[str, ...]] = {
    "includegraphics": (".pdf", ".png", ".svg", ".eps", ".jpg", ".jpeg"),
    "ckfigure": (".pdf", ".png", ".svg", ".eps", ".jpg", ".jpeg"),
    "cktable": (".tex", ".csv", ".json"),
    "input": (".tex",),
    "include": (".tex",),
    "bibliography": (".bib",),
    "addbibresource": (".bib",),
}

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
_INACTIVE_CLAIM_STATUSES = frozenset({"superseded", "quarantined"})
_INACTIVE_LEASE_STATES = frozenset({"completed", "failed", "cancelled", "expired", "released"})


def _strip_latex_comment(line: str) -> str:
    for i, ch in enumerate(line):
        if ch == "%" and (i == 0 or line[i - 1] != "\\"):
            return line[:i]
    return line


def _normalize_hdf5_file_ref(raw: str) -> str:
    """Strip dataset suffixes like `data/out.h5::/psi` or `data/out.h5#/psi`."""
    cleaned = raw.strip()
    for sep in ("::", "#"):
        if sep in cleaned:
            cleaned = cleaned.split(sep, 1)[0].strip()
    return cleaned


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def _is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


class ReachabilityIndex:
    """Indexed collection of all protected artifact paths and their referrers."""

    def __init__(self, workspace_root: Path, refs_by_path: dict[Path, list[ProtectedReference]]) -> None:
        self.workspace_root = workspace_root.resolve()
        self._refs_by_path: dict[Path, list[ProtectedReference]] = refs_by_path

    def all_references(self) -> list[ProtectedReference]:
        """Return every discovered `ProtectedReference` in deterministic order."""
        out: list[ProtectedReference] = []
        for path in sorted(self._refs_by_path):
            out.extend(self._refs_by_path[path])
        return out

    def protected_paths(self) -> set[Path]:
        """Return all exact protected absolute paths."""
        return set(self._refs_by_path.keys())

    def references_for(self, candidate: Path) -> list[ProtectedReference]:
        """Return all `ProtectedReference` entries protecting `candidate`.

        Matches:
        - Exact path match
        - Any protected path nested inside `candidate` (protects parent dirs)
        - Any protected directory that is an ancestor of `candidate` (protects files inside pinned dirs)
        """
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (self.workspace_root / candidate).resolve()
        )
        matched: list[ProtectedReference] = []
        seen: set[tuple[str, ProtectedRootKind, str]] = set()

        for prot_path, refs in self._refs_by_path.items():
            if (
                prot_path == resolved
                or _is_subpath(prot_path, resolved)
                or _is_subpath(resolved, prot_path)
            ):
                for ref in refs:
                    key = (ref.path, ref.root_kind, ref.referrer)
                    if key not in seen:
                        seen.add(key)
                        matched.append(ref)
        return matched

    def is_protected(self, candidate: Path) -> bool:
        """Return True if `candidate` is protected by any root."""
        return bool(self.references_for(candidate))


class ReachabilityCollector:
    """Scans all scientific roots in a workspace to determine live artifact reachability."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        now: datetime | None = None,
    ) -> None:
        self.workspace_root = workspace_root.resolve()
        self.now = now or datetime.now(UTC)

    def _rel_display(self, resolved: Path) -> str:
        try:
            return resolved.relative_to(self.workspace_root).as_posix()
        except ValueError:
            return str(resolved)

    def _resolve_ref_path(
        self,
        raw_path: str,
        *,
        base_dir: Path | None = None,
        fallback_exts: tuple[str, ...] = (),
    ) -> Path | None:
        cleaned = raw_path.strip()
        if not cleaned or cleaned.startswith(("http://", "https://", "doi:")):
            return None

        p = Path(cleaned).expanduser()
        if p.is_absolute():
            return p.resolve()

        search_bases: list[Path] = []
        if base_dir is not None:
            search_bases.append(base_dir)
        if self.workspace_root not in search_bases:
            search_bases.append(self.workspace_root)

        # First prefer an existing exact or extension-completed path.
        for base in search_bases:
            cand = (base / p).resolve()
            if cand.exists():
                return cand
            if not p.suffix and fallback_exts:
                for ext in fallback_exts:
                    with_ext = (base / f"{cleaned}{ext}").resolve()
                    if with_ext.exists():
                        return with_ext

        # Fall back to workspace-relative (or base_dir-relative) path even if not yet generated.
        default_base = base_dir if base_dir is not None else self.workspace_root
        return (default_base / p).resolve()

    def _add_ref(
        self,
        store: dict[Path, list[ProtectedReference]],
        resolved: Path | None,
        root_kind: ProtectedRootKind,
        referrer: str,
    ) -> None:
        if resolved is None:
            return
        ref = ProtectedReference(
            path=self._rel_display(resolved),
            root_kind=root_kind,
            referrer=referrer,
        )
        bucket = store.setdefault(resolved, [])
        if ref not in bucket:
            bucket.append(ref)

    def collect(self) -> ReachabilityIndex:
        """Scan all five protected roots and return a `ReachabilityIndex`."""
        for marker in ("pending_revert.json", "pending_batch.json"):
            if (self.workspace_root / LOCAL_STATE_DIR / marker).exists():
                raise ValueError(
                    f"Cleanup refused: knowledge transaction pending ({marker}); recover it first."
                )
        refs: dict[Path, list[ProtectedReference]] = {}
        self._scan_latex_files(refs)
        self._scan_calkit_yaml(refs)
        self._scan_knowledge_claims(refs)
        self._scan_pinned_runs_jsonl(refs)
        self._scan_pinned_runs_sqlite(refs)
        self._scan_cluster_leases(refs)
        self._scan_user_pins(refs)
        return ReachabilityIndex(self.workspace_root, refs)

    def _iter_workspace_files(self, suffix: str) -> Iterable[Path]:
        trash_dir = (self.workspace_root / TRASH_REL).resolve()
        for path in self.workspace_root.rglob(f"*{suffix}"):
            if not path.is_file():
                continue
            if any(part in _SKIP_DIRS for part in path.parts):
                continue
            if _is_subpath(path.resolve(), trash_dir):
                continue
            yield path

    # --- Root 1: Manuscript (LaTeX + calkit.yaml) ---

    def _scan_latex_files(self, refs: dict[Path, list[ProtectedReference]]) -> None:
        for tex_path in self._iter_workspace_files(".tex"):
            try:
                text = tex_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel_tex = self._rel_display(tex_path.resolve())
            for lineno, raw_line in enumerate(text.splitlines(), start=1):
                line = _strip_latex_comment(raw_line)
                for match in _LATEX_REF_RE.finditer(line):
                    cmd = match.group(1)
                    raw_arg = match.group(2)
                    exts = _LATEX_EXT_CANDIDATES.get(cmd, ())
                    # `\bibliography{a,b}` can have comma-separated entries.
                    targets = raw_arg.split(",") if cmd == "bibliography" else [raw_arg]
                    for target in targets:
                        resolved = self._resolve_ref_path(
                            target,
                            base_dir=tex_path.parent,
                            fallback_exts=exts,
                        )
                        self._add_ref(
                            refs,
                            resolved,
                            ProtectedRootKind.MANUSCRIPT,
                            f"{rel_tex}:{lineno} (\\{cmd})",
                        )

    def _scan_calkit_yaml(self, refs: dict[Path, list[ProtectedReference]]) -> None:
        calkit_path = self.workspace_root / "calkit.yaml"
        if not calkit_path.is_file():
            return
        try:
            data = yaml.safe_load(calkit_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            return
        if not isinstance(data, dict):
            return

        def _extract_entries(obj: Any, label: str) -> None:
            if isinstance(obj, str):
                resolved = self._resolve_ref_path(obj)
                self._add_ref(refs, resolved, ProtectedRootKind.MANUSCRIPT, label)
            elif isinstance(obj, list):
                for item in obj:
                    _extract_entries(item, label)
            elif isinstance(obj, dict):
                for key in ("path", "file", "output", "source"):
                    val = obj.get(key)
                    if isinstance(val, str):
                        resolved = self._resolve_ref_path(val)
                        self._add_ref(refs, resolved, ProtectedRootKind.MANUSCRIPT, label)
                for key in ("outputs", "inputs", "files"):
                    if key in obj:
                        _extract_entries(obj[key], label)

        for section in ("figures", "publications", "datasets", "tables", "artifacts"):
            if section in data:
                _extract_entries(data[section], f"calkit.yaml:{section}")

        pipeline = data.get("pipeline")
        if isinstance(pipeline, dict):
            stages = pipeline.get("stages")
            if isinstance(stages, dict):
                for stage_name, stage_cfg in stages.items():
                    if isinstance(stage_cfg, dict):
                        for field in ("outputs", "inputs"):
                            if field in stage_cfg:
                                _extract_entries(
                                    stage_cfg[field],
                                    f"calkit.yaml:pipeline.stages.{stage_name}.{field}",
                                )

    # --- Root 2: Active Knowledge Graph claims ---

    def _scan_knowledge_claims(self, refs: dict[Path, list[ProtectedReference]]) -> None:
        claims_dir = self.workspace_root / CLAIMS_REL
        if not claims_dir.is_dir():
            return

        for md_path in sorted(claims_dir.glob("*.md")):
            try:
                text = md_path.read_text(encoding="utf-8")
            except OSError:
                continue
            fm_match = _FRONTMATTER_RE.match(text)
            if not fm_match:
                continue
            try:
                meta = yaml.safe_load(fm_match.group(1))
            except yaml.YAMLError:
                continue
            if not isinstance(meta, dict):
                continue

            status = str(meta.get("status", "proposed")).strip().lower()
            if status in _INACTIVE_CLAIM_STATUSES:
                continue

            claim_id = str(meta.get("id", md_path.stem))
            referrer = f"{CLAIMS_REL}/{md_path.name} ({claim_id})"
            artifacts = meta.get("artifacts") or []
            if not isinstance(artifacts, list):
                continue

            for art in artifacts:
                if isinstance(art, str):
                    resolved = self._resolve_ref_path(_normalize_hdf5_file_ref(art))
                    self._add_ref(refs, resolved, ProtectedRootKind.KNOWLEDGE_GRAPH, referrer)
                elif isinstance(art, dict):
                    for key in ("file", "hdf5_path", "path"):
                        val = art.get(key)
                        if isinstance(val, str) and val.strip():
                            cleaned = (
                                _normalize_hdf5_file_ref(val) if key == "hdf5_path" else val
                            )
                            resolved = self._resolve_ref_path(cleaned)
                            self._add_ref(
                                refs,
                                resolved,
                                ProtectedRootKind.KNOWLEDGE_GRAPH,
                                referrer,
                            )

    # --- Root 3: Pinned simulation runs ---

    def _register_pinned_run_record(
        self,
        refs: dict[Path, list[ProtectedReference]],
        record: dict[str, Any],
        source_label: str,
    ) -> None:
        if not bool(record.get("pinned")):
            return
        run_id = str(record.get("run_id") or record.get("id") or "unknown")
        referrer = f"{source_label} (pinned run {run_id})"

        for field in ("figures", "hdf5_datasets", "data_files", "artifacts", "files"):
            items = record.get(field)
            if isinstance(items, str):
                try:
                    items = json.loads(items)
                except ValueError:
                    items = [items]
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, str) and item.strip():
                        cleaned = (
                            _normalize_hdf5_file_ref(item)
                            if field == "hdf5_datasets"
                            else item.partition("#")[0].strip() if field == "data_files"
                            else item
                        )
                        resolved = self._resolve_ref_path(cleaned)
                        self._add_ref(refs, resolved, ProtectedRootKind.PINNED_RUN, referrer)
                    elif isinstance(item, dict):
                        for k in ("file", "path", "hdf5_path"):
                            v = item.get(k)
                            if isinstance(v, str) and v.strip():
                                resolved = self._resolve_ref_path(_normalize_hdf5_file_ref(v))
                                self._add_ref(
                                    refs, resolved, ProtectedRootKind.PINNED_RUN, referrer
                                )

        for single_field in ("run_dir", "output_dir", "artifact_path"):
            val = record.get(single_field)
            if isinstance(val, str) and val.strip():
                resolved = self._resolve_ref_path(val)
                self._add_ref(refs, resolved, ProtectedRootKind.PINNED_RUN, referrer)

        # Also protect `runs/<run_id>` directory if it exists on disk.
        run_folder = self.workspace_root / "runs" / run_id
        if run_folder.exists():
            self._add_ref(refs, run_folder.resolve(), ProtectedRootKind.PINNED_RUN, referrer)

    def _scan_pinned_runs_jsonl(self, refs: dict[Path, list[ProtectedReference]]) -> None:
        jsonl_path = self.workspace_root / RUNS_JSONL_REL
        if not jsonl_path.is_file():
            return
        try:
            lines = jsonl_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                self._register_pinned_run_record(refs, obj, RUNS_JSONL_REL)

    def _scan_pinned_runs_sqlite(self, refs: dict[Path, list[ProtectedReference]]) -> None:
        db_path = self.workspace_root / RUNS_DB_REL
        if not db_path.is_file():
            return
        quoted = urllib.parse.quote(db_path.resolve().as_posix(), safe="/:")
        uri = f"file:{quoted}?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True)
        except sqlite3.Error:
            return
        try:
            conn.row_factory = sqlite3.Row
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "runs" not in tables:
                return
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(runs)").fetchall()
            }
            if "pinned" in cols:
                rows = conn.execute("SELECT * FROM runs WHERE pinned = 1").fetchall()
            else:
                rows = conn.execute("SELECT * FROM runs").fetchall()

            for row in rows:
                row_dict = dict(row)
                # Support either normalized columns OR JSON payload column (`card_json` / `payload` / `data`).
                merged: dict[str, Any] = dict(row_dict)
                for json_col in ("card_json", "payload", "data", "json"):
                    raw_blob = row_dict.get(json_col)
                    if isinstance(raw_blob, str):
                        try:
                            parsed = json.loads(raw_blob)
                            if isinstance(parsed, dict):
                                merged.update(parsed)
                        except ValueError:
                            pass
                if "pinned" in row_dict and row_dict["pinned"] is not None:
                    merged["pinned"] = bool(row_dict["pinned"])
                self._register_pinned_run_record(refs, merged, RUNS_DB_REL)
        except sqlite3.Error:
            return
        finally:
            conn.close()

    # --- Root 4: Active cluster leases ---

    def _scan_cluster_leases(self, refs: dict[Path, list[ProtectedReference]]) -> None:
        leases_rel = f"{LOCAL_STATE_DIR}/cluster_leases.json"
        leases_path = self.workspace_root / leases_rel
        if not leases_path.is_file():
            return
        try:
            data = json.loads(leases_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        lease_items: list[tuple[str, dict[str, Any]]] = []
        if isinstance(data, list):
            for idx, item in enumerate(data):
                if isinstance(item, dict):
                    lid = str(item.get("job_id") or item.get("lease_id") or f"lease-{idx}")
                    lease_items.append((lid, item))
        elif isinstance(data, dict):
            if isinstance(data.get("leases"), list):
                for idx, item in enumerate(data["leases"]):
                    if isinstance(item, dict):
                        lid = str(item.get("job_id") or item.get("lease_id") or f"lease-{idx}")
                        lease_items.append((lid, item))
            else:
                for k, v in data.items():
                    if isinstance(v, dict):
                        lease_items.append((str(k), v))

        for lease_id, lease in lease_items:
            if lease.get("active") is False:
                continue
            state = str(lease.get("state", "running")).strip().lower()
            if state in _INACTIVE_LEASE_STATES:
                continue
            expires = _parse_iso_utc(lease.get("expires_at"))
            if expires is not None and expires <= self.now:
                continue

            referrer = f"{leases_rel} (job {lease_id})"
            for key in ("path", "work_dir", "script_path", "output_dir", "local_target_dir"):
                val = lease.get(key)
                if isinstance(val, str) and val.strip():
                    self._add_ref(
                        refs,
                        self._resolve_ref_path(val),
                        ProtectedRootKind.ACTIVE_CLUSTER_JOB,
                        referrer,
                    )
            for list_key in ("paths", "artifacts", "files"):
                vals = lease.get(list_key)
                if isinstance(vals, list):
                    for item in vals:
                        if isinstance(item, str) and item.strip():
                            self._add_ref(
                                refs,
                                self._resolve_ref_path(item),
                                ProtectedRootKind.ACTIVE_CLUSTER_JOB,
                                referrer,
                            )

    # --- Root 5: Explicit user pins ---

    def _scan_user_pins(self, refs: dict[Path, list[ProtectedReference]]) -> None:
        pins_rel = f"{LOCAL_STATE_DIR}/pins.json"
        pins_path = self.workspace_root / pins_rel
        if not pins_path.is_file():
            return
        try:
            data = json.loads(pins_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        entries: list[Any]
        if isinstance(data, list):
            entries = data
        elif isinstance(data, dict) and isinstance(data.get("pins"), list):
            entries = data["pins"]
        elif isinstance(data, dict):
            entries = [{"path": k, "reason": str(v)} for k, v in data.items()]
        else:
            return

        for item in entries:
            if isinstance(item, str) and item.strip():
                self._add_ref(
                    refs,
                    self._resolve_ref_path(item),
                    ProtectedRootKind.USER_PIN,
                    pins_rel,
                )
            elif isinstance(item, dict):
                raw_p = item.get("path") or item.get("file")
                if isinstance(raw_p, str) and raw_p.strip():
                    reason = item.get("reason")
                    referrer = (
                        f"{pins_rel} ({reason})" if reason else pins_rel
                    )
                    self._add_ref(
                        refs,
                        self._resolve_ref_path(raw_p),
                        ProtectedRootKind.USER_PIN,
                        referrer,
                    )


def collect_protected_references(
    workspace_root: Path,
    *,
    now: datetime | None = None,
) -> ReachabilityIndex:
    """Convenience function returning a `ReachabilityIndex` for `workspace_root`."""
    return ReachabilityCollector(workspace_root, now=now).collect()
