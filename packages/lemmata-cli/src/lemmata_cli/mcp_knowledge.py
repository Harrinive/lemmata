"""Knowledge graph MCP helpers and tool registrations."""

from __future__ import annotations

import contextlib
import json
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any

from lemmata_core import (
    BACKTRACKS_REL,
    CLAIMS_REL,
    CONVENTIONS_REL,
    LOCAL_RECEIPTS_REL,
    LOCAL_STATE_DIR,
    NOTES_REL,
    TRACKED_RECEIPTS_REL,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClaimStaleness,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    RunStatus,
    check_convention_drift,
    is_receipt_artifact_path,
    load_backtracks,
    load_conventions,
    load_workspace_receipts,
    normalize_prose_escapes,
    normalize_regime_values,
    parse_claim_priority,
    parse_claim_status,
    parse_convention_assertions,
    resolve_workspace_file,
)
from lemmata_core.backtracks import find_matching_backtracks
from lemmata_core.models import select_claim_receipt, select_verification_receipt
from lemmata_kg import (
    KnowledgeGraphEngine,
    attach_claims_to_active_session,
    audit_graph_compact,
    build_context_packet,
    compute_research_frontier,
    effective_claim_status,
    is_claim_protected,
    match_relevant_claims,
    record_crosscheck,
    scan_research_corpus,
    update_curator_watermarks,
    validate_claim_id,
)
from lemmata_kg.curator import DEFAULT_STATE_REL, CuratorState, load_curator_state
from lemmata_kg.engine import ClaimWriteConflict
from lemmata_kg.organizer import (
    _is_retired_node,
    _tarjan_cycle_nodes,
    check_edge_semantics,
    find_antiparallel_edge_pairs,
)
from pydantic import BaseModel, Field

from lemmata_cli.evidence_context import add_evidence_context
from lemmata_cli.mcp_compute import _find_receipt_source_drift
from lemmata_cli.mcp_schemas import (
    _ARXIV_DATACITE_DOI_RE,
    _BOUNDARY_ERRORS,
    _DOI_PREFIX_RE,
    _PROPOSE_REFACTOR_HINT,
    ArtifactInput,
    ClaimInput,
    EdgeInput,
    InlineEdgeInput,
    RefactorOperationInput,
    _boundary_error,
    _normalize_arxiv_id,
    _normalize_doi,
    _rel_workspace_path,
    _resolve_workspace,
    lookup_cached_citation,
)
from lemmata_cli.workbench_service import WorkbenchService

_FIGURE_ROLE_EXTS = frozenset({".png", ".svg", ".pdf", ".jpg", ".jpeg", ".webp"})
_DATA_ROLE_EXTS = frozenset({".h5", ".hdf5", ".npz", ".npy", ".csv", ".tsv", ".json", ".zarr", ".parquet"})
_SCRIPT_ROLE_EXTS = frozenset({".py", ".jl", ".m", ".sh", ".sbatch", ".c", ".cpp", ".rs", ".ipynb"})
_DOC_ROLE_EXTS = frozenset({".tex", ".md", ".txt", ".rst", ".yaml", ".yml", ".toml", ".log"})
_DROPPED_DIR_NAMES = frozenset({"archive", "obsolete", "dropped", "deprecated"})


def _attach_active_session_claims(root: Path, claim_ids: Sequence[str]) -> None:
    """Best-effort live activity attachment for claims focused or edited during an active turn."""
    cleaned = [str(c).strip() for c in claim_ids if isinstance(c, str) and str(c).strip()]
    if not cleaned:
        return
    with contextlib.suppress(Exception):
        attach_claims_to_active_session(root, cleaned)


def _proposal_referenced_claim_ids(raw: Mapping[str, Any]) -> set[str]:
    """Extract claim IDs referenced by a pending proposal payload (affected_nodes + operation targets)."""
    refs: set[str] = set()
    affected = raw.get("affected_nodes")
    if isinstance(affected, list):
        for cid in affected:
            if isinstance(cid, str) and cid.strip():
                refs.add(cid.strip())
    ops = raw.get("operations")
    if isinstance(ops, list):
        for op in ops:
            if not isinstance(op, Mapping):
                continue
            for key in ("node_id", "claim_id", "id", "source", "target", "source_id", "target_id", "old_id", "new_id"):
                val = op.get(key)
                if isinstance(val, str) and val.strip():
                    refs.add(val.strip())
            for list_key in ("source_ids", "node_ids"):
                vals = op.get(list_key)
                if isinstance(vals, list):
                    for v in vals:
                        if isinstance(v, str) and v.strip():
                            refs.add(v.strip())
            new_nodes = op.get("new_nodes")
            if isinstance(new_nodes, list):
                for nn in new_nodes:
                    if isinstance(nn, Mapping):
                        nn_id = nn.get("id") or nn.get("claim_id")
                        if isinstance(nn_id, str) and nn_id.strip():
                            refs.add(nn_id.strip())
    return refs


def _find_overlapping_pending_proposals(
    proposals_dir: Path,
    claim_ids: Sequence[str],
    *,
    exclude_proposal_ids: set[str] | None = None,
) -> dict[str, list[str]]:
    """Return `{claim_id: [proposal_id, ...]}` for directly mutated claims overlapping pending PRs."""
    targets = {str(c).strip() for c in claim_ids if isinstance(c, str) and str(c).strip()}
    if not targets or not proposals_dir.is_dir():
        return {}
    excluded = exclude_proposal_ids or set()
    overlaps: dict[str, list[str]] = {}
    for prop_path in sorted(proposals_dir.glob("*.json")):
        try:
            raw = json.loads(prop_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(raw, Mapping):
            continue
        pid = str(raw.get("proposal_id") or prop_path.stem).strip()
        if not pid or pid in excluded:
            continue
        matched = sorted(targets & _proposal_referenced_claim_ids(raw))
        for cid in matched:
            overlaps.setdefault(cid, []).append(pid)
    return overlaps


def _format_pending_proposal_warning(overlaps: Mapping[str, Sequence[str]]) -> str | None:
    """Format a concise warning when direct claim writes overlap existing pending proposals."""
    if not overlaps:
        return None
    parts = [f"{cid} ({', '.join(pids)})" for cid, pids in sorted(overlaps.items())]
    return (
        f"Direct mutation overlaps pending proposal(s): {'; '.join(parts)}. "
        "Avoid editing claims with queued PRs to prevent staling them."
    )


def _infer_artifact_role(data: Mapping[str, Any]) -> str | None:
    """Auto-derive artifact `role` from file path/extension or citation/HDF5 keys."""
    existing = data.get("role")
    if isinstance(existing, str) and existing.strip():
        return existing.strip()

    file_val = data.get("file")
    if isinstance(file_val, str) and file_val.strip():
        rel = file_val.strip().replace("\\", "/")
        if (
            rel.startswith(f"{TRACKED_RECEIPTS_REL}/")
            or f"/{TRACKED_RECEIPTS_REL}/" in rel
            or rel.startswith(f"{LOCAL_RECEIPTS_REL}/")
            or f"/{LOCAL_RECEIPTS_REL}/" in rel
        ):
            return "verification_receipt"
        p = Path(rel)
        suffix = p.suffix.lower()
        if (
            rel.startswith(f"{NOTES_REL}/")
            and suffix == ".md"
        ):
            return "lab_note"
        if suffix in _FIGURE_ROLE_EXTS:
            return "figure"
        if suffix in _DATA_ROLE_EXTS:
            return "data"
        if suffix in _SCRIPT_ROLE_EXTS:
            return "script"
        parent_parts = {part.lower() for part in p.parts[:-1]}
        if parent_parts & _DROPPED_DIR_NAMES:
            return "dropped_note"
        if suffix in _DOC_ROLE_EXTS:
            return "audit_log" if "audit" in p.stem.lower() else "canonical"
        return None

    if isinstance(data.get("hdf5_path"), str) and str(data["hdf5_path"]).strip():
        return "data"
    if any(
        isinstance(data.get(k), str) and str(data[k]).strip()
        for k in ("arxiv_id", "zotero_key", "doi")
    ):
        return "citation"
    return None


def _artifact_canonical_key(art: ArtifactRef | Mapping[str, Any]) -> tuple[Any, ...]:
    """Canonical identity key for artifact deduplication across version/label edits."""
    data = art.model_dump(mode="python", exclude_none=True) if isinstance(art, ArtifactRef) else dict(art)

    arxiv_val = data.get("arxiv_id")
    if isinstance(arxiv_val, str) and arxiv_val.strip():
        return ("arxiv", _normalize_arxiv_id(arxiv_val))

    doi_val = data.get("doi")
    if isinstance(doi_val, str) and doi_val.strip():
        return ("doi", _normalize_doi(doi_val))

    zotero_val = data.get("zotero_key")
    if isinstance(zotero_val, str) and zotero_val.strip():
        return ("zotero", zotero_val.strip().lower())

    file_val = data.get("file")
    if isinstance(file_val, str) and file_val.strip():
        return (
            "file",
            file_val.strip(),
            data.get("hdf5_path") or None,
            data.get("line_start"),
            _infer_artifact_role(data),
        )

    run_val = data.get("run_id")
    if isinstance(run_val, str) and run_val.strip():
        return ("run", run_val.strip())

    sha_val = data.get("sha256")
    if isinstance(sha_val, str) and sha_val.strip():
        return ("sha256", sha_val.strip().lower(), data.get("role") or None)

    return ("raw", json.dumps(data, sort_keys=True, separators=(",", ":")))


def _merge_artifact_ref(existing: ArtifactRef, incoming: ArtifactRef) -> ArtifactRef:
    """Merge non-None fields from `incoming` onto `existing` in place (updating `label`, etc.)."""
    if existing.run_id and incoming.run_id and existing.run_id != incoming.run_id:
        raise ValueError("Conflicting run_id values on the same artifact. Supply unambiguous evidence.")
    merged = existing.model_dump(mode="python", exclude_none=True)
    for k, v in incoming.model_dump(mode="python", exclude_none=True).items():
        if isinstance(v, str) and not v.strip():
            continue
        merged[k] = v
    return ArtifactRef.model_validate(merged)


def _diagnose_claim_receipt_drift(
    root: Path,
    *,
    receipt_id: str | None,
    run_id: str | None,
    artifacts: Sequence[ArtifactRef | Mapping[str, Any]],
    require_receipt: bool = False,
) -> str | None:
    """Explain when a numeric claim has no current receipt due to `source_sha256` drift or missing receipt."""
    art_refs = [
        a if isinstance(a, ArtifactRef) else ArtifactRef.model_validate(a)
        for a in artifacts
    ]
    run_ids = {a.run_id for a in art_refs if a.run_id}
    if run_id:
        run_ids.add(run_id)
    selection_arts = list(art_refs)
    for rid in run_ids:
        if not any(a.run_id == rid for a in selection_arts):
            selection_arts.append(ArtifactRef(run_id=rid))

    if select_claim_receipt(root, selection_arts, receipt_id=receipt_id) is not None:
        return None

    explicit_rcpt_ids = {
        Path(a.file).stem
        for a in art_refs
        if a.file
        and (a.role == "verification_receipt" or is_receipt_artifact_path(a.file))
    }
    if receipt_id:
        explicit_rcpt_ids.add(receipt_id)

    art_files = {
        _rel_workspace_path(Path(a.file) if Path(a.file).is_absolute() else root / a.file, root)
        for a in art_refs
        if a.file and a.role != "verification_receipt" and not is_receipt_artifact_path(a.file)
    }

    receipts = load_workspace_receipts(root)
    candidates = [
        r
        for r in receipts
        if (r.receipt_id in explicit_rcpt_ids)
        or (bool(run_ids) and r.run_id in run_ids)
        or (bool(art_files) and bool(art_files & set(r.source_sha256.keys())))
    ]

    drifted_files: list[str] = []
    drifted_ids: list[str] = []
    failed_ids: list[str] = []
    for rcpt in candidates:
        if rcpt.has_non_vacuous_pass():
            if not rcpt.is_current(root):
                files = _find_receipt_source_drift(root, rcpt)
                if files:
                    drifted_ids.append(rcpt.receipt_id)
                    for f in files:
                        if f not in drifted_files:
                            drifted_files.append(f)
        else:
            failed_ids.append(rcpt.receipt_id)

    if drifted_ids:
        shown = drifted_ids[:5]
        suffix = f" (+{len(drifted_ids) - 5} more)" if len(drifted_ids) > 5 else ""
        return (
            f"Receipt(s) {', '.join(shown)}{suffix} invalidated by source_sha256 drift in: "
            f"{', '.join(drifted_files)}. Avoid editing shared helpers post-receipt, or re-run "
            "verify_physics on affected scripts before finalizing this claim."
        )

    if require_receipt or explicit_rcpt_ids or run_ids:
        if failed_ids:
            shown_f = failed_ids[:5]
            return (
                f"Candidate receipt(s) {', '.join(shown_f)} did not pass non-vacuous checks; "
                "run verify_physics with metrics/convergence_values and matching run_id."
            )
        return (
            "No matching current verification receipt found for numeric claim; "
            "run verify_physics or log_study_run(verify=...) with matching run_id."
        )
    return None


def _normalize_raw_artifact_dict(
    raw: ArtifactInput | dict[str, Any] | str,
) -> tuple[dict[str, Any], str | None]:
    """Normalize an artifact input, auto-deriving `role` and cached citation `label`/IDs."""
    if isinstance(raw, BaseModel):
        raw_dict: dict[str, Any] = raw.model_dump(mode="python", exclude_none=True)
    elif isinstance(raw, str):
        raw_dict = {"file": raw}
    elif isinstance(raw, Mapping):
        raw_dict = dict(raw)
    else:
        raise ValueError(
            f"Invalid artifact entry {raw!r}: expected dict with 'file'/'run_id' or path string."
        )
    if "path" in raw_dict and "file" not in raw_dict:
        raw_dict["file"] = raw_dict.pop("path")
    if "dataset" in raw_dict and "hdf5_path" not in raw_dict:
        raw_dict["hdf5_path"] = raw_dict.pop("dataset")

    # Strip obsolete hash fields from agent inputs (backend owns receipt hashes).
    raw_dict.pop("sha256", None)
    raw_dict.pop("logic_hash", None)

    raw_doi_val = raw_dict.get("doi")
    raw_doi = (
        _DOI_PREFIX_RE.sub("", raw_doi_val.strip()).strip()
        if isinstance(raw_doi_val, str) and raw_doi_val.strip()
        else None
    )
    if raw_doi:
        raw_dict["doi"] = raw_doi
        if not raw_dict.get("arxiv_id"):
            arxiv_match = _ARXIV_DATACITE_DOI_RE.match(raw_doi)
            if arxiv_match:
                raw_dict["arxiv_id"] = arxiv_match.group(1).strip()
    elif "doi" in raw_dict:
        raw_dict.pop("doi", None)

    # Auto-fill citation label and missing canonical IDs from `ground_citation` cache.
    cached = lookup_cached_citation(
        arxiv_id=raw_dict.get("arxiv_id") if isinstance(raw_dict.get("arxiv_id"), str) else None,
        doi=raw_doi,
        zotero_key=raw_dict.get("zotero_key") if isinstance(raw_dict.get("zotero_key"), str) else None,
    )
    if cached is not None:
        if not raw_dict.get("arxiv_id") and cached.get("arxiv_id"):
            raw_dict["arxiv_id"] = cached["arxiv_id"]
        if not raw_dict.get("doi") and cached.get("doi"):
            raw_dict["doi"] = cached["doi"]
        if not raw_dict.get("zotero_key") and cached.get("zotero_key"):
            raw_dict["zotero_key"] = cached["zotero_key"]
        if not raw_dict.get("label") and cached.get("label"):
            raw_dict["label"] = cached["label"]

    inferred_role = _infer_artifact_role(raw_dict)
    if inferred_role and not raw_dict.get("role"):
        raw_dict["role"] = inferred_role

    return raw_dict, raw_doi


def _diagnose_stripped_file(
    root: Path,
    raw_path: str,
    *,
    line_start: int | None = None,
    line_end: int | None = None,
) -> str:
    """Return a concise actionable reason why `resolve_workspace_file` rejected `raw_path`."""
    cleaned = raw_path.strip()
    if not cleaned:
        return "empty file path"
    root_resolved = Path(root).resolve()
    candidate = Path(cleaned)
    if not candidate.is_absolute() and ".." in candidate.parts:
        return "path traversal ('..') outside workspace"
    try:
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (root_resolved / candidate).resolve()
        )
    except OSError:
        return "unresolvable file path"
    if not resolved.is_relative_to(root_resolved):
        return "path escapes workspace root"
    if not resolved.exists():
        return "file does not exist on disk"
    if line_start is not None or line_end is not None:
        if resolved.is_dir():
            return "path is a directory; pass a file path or omit line_start/line_end"
        try:
            count = len(resolved.read_text(encoding="utf-8").splitlines())
        except UnicodeError:
            return "binary or non-UTF-8 file; omit line_start/line_end"
        except OSError:
            return "file unreadable for line-range check"
        first = line_start if line_start is not None else 1
        last = line_end if line_end is not None else first
        if count == 0:
            return "file is empty (0 lines); omit line_start/line_end"
        if first < 1:
            return f"line_start={first} must be >= 1 (file has {count} lines)"
        if last < first:
            return f"line_end={last} < line_start={first} (file has {count} lines)"
        if last > count:
            return (
                f"line range {first}-{last} exceeds file length ({count} lines); "
                f"update line_end <= {count} or prefer anchor without line_start/line_end"
            )
    return "failed workspace file validation"


def _diagnose_stripped_artifacts(
    root: Path,
    artifacts: list[ArtifactInput | dict[str, Any] | str] | None,
    *,
    stripped_files: set[str],
) -> list[dict[str, str]]:
    """Build actionable `{artifact, reason}` diagnostics for stripped or ungrounded artifacts."""
    if not artifacts:
        return []
    details: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for raw in artifacts:
        raw_dict, raw_doi = _normalize_raw_artifact_dict(raw)
        art = ArtifactRef.model_validate(raw_dict)
        if art.file is not None:
            if art.file in stripped_files:
                reason = _diagnose_stripped_file(
                    root, art.file, line_start=art.line_start, line_end=art.line_end
                )
                key = (art.file, reason)
                if key not in seen:
                    seen.add(key)
                    details.append({"artifact": art.file, "reason": reason})
            continue
        has_grounding = any(
            getattr(art, fld) is not None
            for fld in ("run_id", "zotero_key", "arxiv_id", "doi", "hdf5_path")
        )
        if not has_grounding:
            label = str(raw_dict.get("label") or "<ungrounded>")
            reason = "missing grounding pointer (file, run_id, hdf5_path, arxiv_id, doi, or zotero_key)"
            key = (label, reason)
            if key not in seen:
                seen.add(key)
                details.append({"artifact": label, "reason": reason})
    return details


def _format_stripped_artifacts_hint(details: Sequence[Mapping[str, str]]) -> str | None:
    """Format a concise repair hint summarizing why artifacts were stripped."""
    if not details:
        return None
    parts = [f"{d['artifact']} ({d['reason']})" for d in details]
    return (
        f"Stripped artifact(s): {'; '.join(parts)}. "
        "Re-record with corrected pointers so provenance stays attached."
    )


def _validate_claim_artifacts(
    root: Path,
    artifacts: list[ArtifactInput | dict[str, Any] | str] | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate claim artifacts against workspace disk, stripping non-existent or traversal files."""
    validated: list[dict[str, Any]] = []
    stripped: list[str] = []
    idx_by_key: dict[tuple[Any, ...], int] = {}

    for raw in artifacts or []:
        raw_dict, _ = _normalize_raw_artifact_dict(raw)
        art = ArtifactRef.model_validate(raw_dict)
        new_file = art.file
        new_line_start = art.line_start
        new_line_end = art.line_end
        new_hdf5_path = art.hdf5_path
        new_anchor = art.anchor

        if new_file is not None:
            checked = resolve_workspace_file(
                root, new_file, line_start=art.line_start, line_end=art.line_end
            )
            if checked is None:
                stripped.append(new_file)
                new_file = None
                new_line_start = None
                new_line_end = None
                new_hdf5_path = None
                new_anchor = None
            else:
                new_file = checked

        if art.role == "verification_receipt" or (
            art.file and is_receipt_artifact_path(art.file)
        ) or (new_file and is_receipt_artifact_path(new_file)):
            if not new_file or not is_receipt_artifact_path(new_file) or not new_file.endswith(".json"):
                raise ValueError(
                    f"A verification_receipt needs a {TRACKED_RECEIPTS_REL}/ or {LOCAL_RECEIPTS_REL}/ file. Supply receipt_id."
                )
            art = art.model_copy(update={"role": "verification_receipt"})

        cleaned = art.model_copy(
            update={
                "file": new_file,
                "line_start": new_line_start,
                "line_end": new_line_end,
                "hdf5_path": new_hdf5_path,
                "anchor": new_anchor,
            }
        )
        has_grounding = any(
            getattr(cleaned, fld) is not None
            for fld in ("file", "run_id", "hdf5_path", "zotero_key", "arxiv_id", "doi")
        )
        if has_grounding:
            key = _artifact_canonical_key(cleaned)
            if key in idx_by_key:
                prev = ArtifactRef.model_validate(validated[idx_by_key[key]])
                merged = _merge_artifact_ref(prev, cleaned)
                validated[idx_by_key[key]] = merged.model_dump(mode="json", exclude_none=True)
            else:
                idx_by_key[key] = len(validated)
                validated.append(cleaned.model_dump(mode="json", exclude_none=True))

    return validated, stripped


def _artifact_owners(root: Path, artifacts: list[dict[str, Any]]) -> dict[str, dict[str, RunStatus]]:
    paths = {a["file"] for a in artifacts if a.get("file") and a.get("role") in {"data", "figure"}}
    if not paths:
        return {}
    service = WorkbenchService(root)
    cards = service._load_run_cards()
    if len(cards) >= 2500:
        return {}
    owners: dict[str, dict[str, RunStatus]] = {}
    for card in cards:
        for path in (*card.figures, *card.data_files):
            normalized = service._normalize_rel_path(path.partition("#")[0])
            if normalized and normalized in paths:
                owners.setdefault(normalized, {})[card.run_id] = card.status
    return owners


def _parse_claim_enums(
    kind: str,
    status: str,
    priority: str,
) -> tuple[ClaimKind, EpistemicStatus, ClaimPriority]:
    """Validate claim enum strings at the MCP tool boundary."""
    try:
        parsed_kind = ClaimKind(str(kind).strip())
    except ValueError as exc:
        valid = ", ".join(k.value for k in ClaimKind)
        raise ValueError(f"Invalid claim kind {kind!r}; expected one of: {valid}") from exc
    parsed_status = parse_claim_status(status)
    parsed_priority = parse_claim_priority(priority)
    return parsed_kind, parsed_status, parsed_priority


def _parse_edge_directives(
    source_id: str,
    raw_edges: Sequence[InlineEdgeInput | EdgeInput | dict[str, Any]] | None,
) -> tuple[list[KnowledgeEdge], list[KnowledgeEdge]]:
    """Split validated edge directives into `(edges_to_add, edges_to_remove)`."""
    to_add: list[KnowledgeEdge] = []
    to_remove: list[KnowledgeEdge] = []
    for raw_edge in raw_edges or []:
        if isinstance(raw_edge, BaseModel):
            edge_map: Mapping[str, Any] = raw_edge.model_dump(mode="python", exclude_none=True)
        elif isinstance(raw_edge, Mapping):
            edge_map = raw_edge
        else:
            raise ValueError(
                f"Each edge must be a dict with 'target' and 'kind', got {type(raw_edge).__name__}."
            )
        src = str(edge_map.get("source") or edge_map.get("from") or source_id).strip()
        tgt = str(edge_map.get("target") or edge_map.get("to") or "").strip()
        ekind_str = str(edge_map.get("kind") or edge_map.get("edge_kind") or "depends_on").strip()
        if not src or not tgt:
            raise ValueError("Each edge needs non-empty source and target claim IDs.")
        try:
            ekind = EdgeKind(ekind_str)
        except ValueError as exc:
            valid = ", ".join(e.value for e in EdgeKind)
            raise ValueError(f"Invalid edge kind {ekind_str!r}; expected one of: {valid}") from exc
        edge = KnowledgeEdge(
            source=src,
            target=tgt,
            kind=ekind,
            note=normalize_prose_escapes(str(edge_map.get("note", "")), single_line=True),
        )
        if bool(edge_map.get("remove", False)):
            to_remove.append(edge)
        else:
            to_add.append(edge)
    return to_add, to_remove


def _parse_edge_specs(
    source_id: str,
    raw_edges: Sequence[InlineEdgeInput | EdgeInput | dict[str, Any]] | None,
) -> list[KnowledgeEdge]:
    """Validate edge dicts or typed edge models into `KnowledgeEdge` instances (without `valence`)."""
    to_add, to_remove = _parse_edge_directives(source_id, raw_edges)
    return [*to_add, *to_remove]


def _archive_fields(edge: KnowledgeEdge) -> dict[str, str]:
    return {"priority": ClaimPriority.ARCHIVED, "priority_rationale": f"Superseded by {edge.source}."}


def _edge_operations(edge: KnowledgeEdge) -> list[dict[str, Any]]:
    if edge.kind == EdgeKind.SUPERSEDES:
        return [
            {"op": "supersede", "old_id": edge.target, "new_id": edge.source, "note": edge.note},
            {"op": "update_node", "node_id": edge.target, "fields": _archive_fields(edge)},
        ]
    return [{"op": "add_edge", **edge.model_dump(mode="json", exclude={"valence"})}]


def _retire_replaced_claims(
    eng: KnowledgeGraphEngine,
    replacements: list[KnowledgeEdge],
    nodes: dict[str, ClaimNode],
    state: CuratorState,
) -> list[str]:
    outgoing: dict[str, list[str]] = {}
    for edge in eng.list_edges():
        if edge.kind == EdgeKind.SUPERSEDES:
            outgoing.setdefault(edge.source, []).append(edge.target)
    cyclic = set(_tarjan_cycle_nodes(set(outgoing), outgoing, set()))
    retired: list[str] = []
    for edge in replacements:
        old = nodes[edge.target]
        if edge.source in cyclic:
            raise ValueError(f"Claim '{edge.source}' has a supersedes cycle. Link new to old only.")
        if old.id in retired or (
            old.status == EpistemicStatus.SUPERSEDED and old.priority == ClaimPriority.ARCHIVED
        ):
            continue
        protected, reason = is_claim_protected(old, state.curator_last_semantic_sha256)
        if protected:
            raise ValueError(
                f"Cannot supersede '{old.id}' directly ({reason}). Use propose_knowledge_refactor "
                f"with op='supersede', old_id='{old.id}', new_id='{edge.source}' and new_node "
                "if the replacement is new."
            )
        saved = eng.upsert_node(
            old.model_copy(update={"status": EpistemicStatus.SUPERSEDED, **_archive_fields(edge)}),
            actor="lemmata",
        )
        state.curator_last_semantic_sha256[old.id] = saved.semantic_sha256()
        retired.append(old.id)
    return retired


def _claim_effects(
    eng: KnowledgeGraphEngine,
    claim_ids: set[str],
    replacements: list[KnowledgeEdge],
    warnings: list[str],
    *,
    staleness_map: Mapping[str, ClaimStaleness] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    smap = staleness_map if staleness_map is not None else eng.get_staleness_map()
    effects: dict[str, dict[str, Any]] = {}
    withdrawn: set[str] = set()
    for cid in sorted(claim_ids):
        pair = eng.store.read_claim(cid)
        if pair is None:
            raise ValueError(f"Missing claim '{cid}' after recording.")
        node, edges = pair
        st = smap.get(cid, ClaimStaleness(claim_id=cid))
        eff_status = effective_claim_status(node, st)
        effect: dict[str, Any] = {
            "status": eff_status.value,
            "stored_status": node.status.value,
            "priority": node.priority.value,
            "staleness_level": st.level,
            "staleness_severity": st.severity,
        }
        if st.level != "fresh":
            effect["drift_causes"] = [c.model_dump(mode="json") for c in st.causes]
        if st.waiting_on:
            effect["waiting_on"] = list(st.waiting_on)
        if node.kind == ClaimKind.NUMERIC:
            receipt = select_claim_receipt(eng.evidence_root, node.artifacts)
            if receipt and not any(
                a.file == f"{TRACKED_RECEIPTS_REL}/{receipt.receipt_id}.json"
                and a.role == "verification_receipt" for a in node.artifacts
            ):
                raise ValueError(f"Claim '{cid}' did not retain receipt_id '{receipt.receipt_id}'.")
            effect["receipt_id"] = receipt.receipt_id if receipt else None
            if not receipt and node.status == EpistemicStatus.DRAFT:
                warnings.append(
                    f"Claim '{cid}' has no current receipt. Supply receipt_id or a single run_id."
                )
        targets = [edge.target for edge in edges if edge.kind == EdgeKind.SUPERSEDES]
        if targets:
            effect["supersedes"] = targets
        if node.status in {EpistemicStatus.SUPERSEDED, EpistemicStatus.REFUTED}:
            withdrawn.update(a.file for a in node.artifacts if a.file and a.role == "figure")
        effects[cid] = effect
    for edge in replacements:
        if (
            effects[edge.target]["status"] != "superseded"
            or effects[edge.target]["priority"] != "archived"
            or edge.target not in effects[edge.source].get("supersedes", [])
        ):
            raise ValueError(f"Failed to confirm replacement of '{edge.target}' by '{edge.source}'.")
    return effects, sorted(withdrawn)


def _record_or_propose_claim(
    *,
    root: Path,
    eng: KnowledgeGraphEngine,
    curator_state: CuratorState,
    title: str,
    statement: str,
    kind: str | None = None,
    summary: str | None = None,
    status: str | None = None,
    priority: str = "supporting",
    archive_reason: str = "",
    priority_rationale: str = "",
    explicit_priority: bool = True,
    regime: dict[str, Any] | None = None,
    artifacts: list[ArtifactInput | dict[str, Any] | str] | None = None,
    edges: list[InlineEdgeInput | EdgeInput | dict[str, Any]] | None = None,
    cluster: str | None = None,
    claim_id: str | None = None,
    receipt_id: str | None = None,
    run_id: str | None = None,
    editorial: bool = False,
    expected_event_seq: int | None = None,
    expected_semantic_sha256: str | None = None,
    write_inline_edges: bool = True,
) -> dict[str, Any]:
    """Single validated write path backing `record_claims`."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Claim title must be a non-empty string.")
    clean_title = normalize_prose_escapes(title, single_line=True)
    if not clean_title:
        raise ValueError("Claim title must be a non-empty string.")
    regime = normalize_regime_values(regime) if regime is not None else None
    cid = (
        validate_claim_id(claim_id.strip())
        if claim_id and claim_id.strip()
        else f"C-{uuid.uuid4().hex[:8].upper()}"
    )
    expected_markdown = eng._current_disk_hashes([cid])[cid] or "absent"
    existing_pair = eng.store.read_claim(cid)
    if kind is None:
        kind = existing_pair[0].kind.value if existing_pair else ClaimKind.NUMERIC.value
    if status is None:
        status = (
            existing_pair[0].status.value
            if existing_pair and _is_retired_node(existing_pair[0])
            else EpistemicStatus.DRAFT.value
        )
    parsed_kind, parsed_status, parsed_priority = _parse_claim_enums(kind, status, priority)
    if summary is not None:
        summary = normalize_prose_escapes(summary, single_line=True)
    parsed_edges, parsed_remove_edges = _parse_edge_directives(cid, edges)

    validated_arts, stripped_artifacts = _validate_claim_artifacts(root, artifacts)
    stripped_details = _diagnose_stripped_artifacts(
        root, artifacts, stripped_files=set(stripped_artifacts)
    )
    stripped_hint = _format_stripped_artifacts_hint(stripped_details)

    def _attach_stripped_diagnostics(payload: dict[str, Any]) -> dict[str, Any]:
        if stripped_details:
            payload["stripped_artifact_details"] = stripped_details
            if stripped_hint:
                payload["stripped_artifacts_hint"] = stripped_hint
        return payload

    receipt_id = receipt_id or next(
        (Path(a["file"]).stem for a in validated_arts if a.get("role") == "verification_receipt"),
        None,
    )
    existing_arts = existing_pair[0].artifacts if existing_pair else []
    existing_runs = {a.run_id for a in existing_arts if a.run_id}
    owners = {}
    if parsed_kind == ClaimKind.NUMERIC and (receipt_id or run_id or validated_arts):
        owners = _artifact_owners(root, [*validated_arts, *(a.model_dump() for a in existing_arts)])
    if parsed_kind == ClaimKind.NUMERIC and not receipt_id and not run_id and owners:
        linked = existing_runs or any(a.role == "verification_receipt" for a in existing_arts)
        if not linked and not any(a.get("run_id") for a in validated_arts):
            candidates = {rid: status for group in owners.values() for rid, status in group.items()}
            if len(candidates) == 1 and RunStatus.SUCCESS in candidates.values() and (
                select_verification_receipt(root, run_ids=set(candidates))
            ):
                run_id = next(iter(candidates))
    if run_id and not any(a.get("run_id") == run_id for a in validated_arts):
        validated_arts.append({"run_id": run_id})

    selected = None
    if receipt_id:
        refs = [ArtifactRef.model_validate(a) for a in validated_arts]
        selected = select_claim_receipt(root, refs, receipt_id=receipt_id)
        if selected is None:
            already_pinned = existing_pair and any(
                a.file == f"{TRACKED_RECEIPTS_REL}/{receipt_id}.json" for a in existing_pair[0].artifacts
            )
            if not already_pinned or select_claim_receipt(root, refs):
                raise ValueError(
                    f"Claim '{cid}': receipt_id '{receipt_id}' is missing, stale, failed, "
                    "or conflicts with the supplied run_id or receipt artifact. "
                    "Use a current receipt_id for the same run."
                )
        else:
            tracked_rel = f"{TRACKED_RECEIPTS_REL}/{selected.receipt_id}.json"
            validated_arts = [
                a for a in validated_arts
                if a.get("role") != "verification_receipt"
                and not (a.get("file") and is_receipt_artifact_path(str(a["file"])))
            ]
            validated_arts.append(
                {
                    "file": tracked_rel,
                    "run_id": selected.run_id,
                    "role": "verification_receipt",
                }
            )

    if parsed_kind == ClaimKind.NUMERIC:
        linked_runs = {a["run_id"] for a in validated_arts if a.get("run_id")}
        if selected and selected.run_id:
            linked_runs.add(selected.run_id)
        if existing_runs and linked_runs and existing_runs.isdisjoint(linked_runs):
            raise ValueError(
                f"Claim '{cid}' already cites another run. Record a separate claim with a supersedes edge."
            )
        for path, run_ids in owners.items():
            if (linked_runs or existing_runs) and run_ids.keys().isdisjoint(linked_runs or existing_runs):
                raise ValueError(f"Claim '{cid}': {path} belongs to a different run.")

    effective_status = parsed_status
    downgrade_reason: str | None = None
    if effective_status == EpistemicStatus.ACCEPTED and parsed_kind == ClaimKind.QUESTION:
        effective_status = EpistemicStatus.DRAFT
        downgrade_reason = (
            "Open questions (kind='question') cannot be accepted; "
            "promote the question in place or record the answer as a linked analytic or numeric claim."
        )

    clean_stmt = normalize_prose_escapes(statement)
    raw_reason = archive_reason.strip() or priority_rationale.strip()
    clean_rationale = normalize_prose_escapes(raw_reason, single_line=True) if raw_reason else ""

    if existing_pair is None and (
        expected_event_seq is not None or expected_semantic_sha256 is not None
    ):
        return _attach_stripped_diagnostics(
            {
                "action": "conflict_deferred",
                "commit_action": "conflict_deferred",
                "concurrency_conflict": True,
                "claim_id": cid,
                "reason": "Claim is missing; the expected revision cannot be updated. Read current state before creating a new claim.",
                "stripped_artifacts": stripped_artifacts,
            }
        )

    if existing_pair is not None:
        existing_node, existing_edges = existing_pair
        protected, protect_reason = is_claim_protected(
            existing_node, curator_state.curator_last_semantic_sha256
        )
        has_conflict, conflict_reason = eng.check_claim_concurrency(
            cid,
            expected_event_seq=expected_event_seq,
            expected_semantic_sha256=expected_semantic_sha256,
        )

        target_status = effective_status
        target_priority = parsed_priority if explicit_priority else existing_node.priority
        target_rationale = clean_rationale if clean_rationale else existing_node.priority_rationale

        if protected or has_conflict:
            route_reason = conflict_reason if has_conflict else protect_reason
            if existing_node.status == EpistemicStatus.ACCEPTED and target_status in {
                EpistemicStatus.ACCEPTED,
                EpistemicStatus.DRAFT,
            }:
                target_status = EpistemicStatus.ACCEPTED
            elif existing_node.status != EpistemicStatus.ACCEPTED and target_status == EpistemicStatus.ACCEPTED:
                target_status = EpistemicStatus.DRAFT
                if not downgrade_reason:
                    downgrade_reason = (
                        "Agents record cross-checks (crosscheck={outcome, note}) while the researcher "
                        "accepts claims; saved as 'draft'."
                    )
            fields: dict[str, Any] = {}
            if clean_title and clean_title != existing_node.title:
                fields["title"] = clean_title
            if clean_stmt and clean_stmt != existing_node.statement.strip():
                if existing_node.statement.strip() and existing_node.statement.strip() in clean_stmt:
                    fields["statement"] = clean_stmt
                else:
                    fields["append_statement"] = clean_stmt
            if summary is not None and summary != existing_node.summary:
                fields["summary"] = summary
            if parsed_kind != existing_node.kind:
                fields["kind"] = parsed_kind.value
            if target_status != existing_node.status:
                fields["status"] = target_status.value
            if target_priority != existing_node.priority:
                fields["priority"] = target_priority.value
            if target_rationale != existing_node.priority_rationale:
                fields["priority_rationale"] = target_rationale
            if regime:
                merged_regime = {**existing_node.regime, **regime}
                if merged_regime != existing_node.regime:
                    fields["regime"] = merged_regime
            if validated_arts:
                existing_art_keys = {_artifact_canonical_key(a) for a in existing_node.artifacts}
                new_arts = [
                    a
                    for a in validated_arts
                    if _artifact_canonical_key(a) not in existing_art_keys
                ]
                if new_arts:
                    fields["add_artifacts"] = new_arts
            if cluster is not None and existing_node.cluster is None:
                fields["cluster"] = cluster

            ops: list[dict[str, Any]] = []
            if fields:
                upd_op: dict[str, Any] = {"op": "update_node", "node_id": cid, "fields": fields}
                if editorial:
                    upd_op["editorial"] = True
                ops.append(upd_op)
            existing_edge_keys = {(e.source, e.target, e.kind.value) for e in existing_edges}
            for edge in parsed_remove_edges:
                ekey = (cid, edge.target, edge.kind.value)
                if edge.target and ekey in existing_edge_keys:
                    ops.append(
                        {
                            "op": "remove_edge",
                            "source": cid,
                            "target": edge.target,
                            "kind": edge.kind.value,
                        }
                    )
                    existing_edge_keys.discard(ekey)
            for edge in parsed_edges:
                if edge.target and (cid, edge.target, edge.kind.value) not in existing_edge_keys:
                    ops.extend(_edge_operations(edge))

            out_pr: dict[str, Any] = {
                "action": "conflict_deferred" if has_conflict else "routed_to_proposal",
                "commit_action": "conflict_deferred" if has_conflict else "knowledge_pr",
                "routed_to_proposal": True,
                "concurrency_conflict": has_conflict,
                "claim_id": cid,
                "reason": route_reason,
                "stripped_artifacts": stripped_artifacts,
            }
            if ops:
                proposal = eng.propose_refactor(
                    title=f"Proposed update to {cid}: {(clean_title or existing_node.title)[:64]}",
                    rationale=(
                        f"Existing claim '{cid}' {'changed since snapshot' if has_conflict else 'is protected'} "
                        f"({route_reason}); routed update to a reviewable Knowledge PR without overwriting."
                    ),
                    operations=ops,
                    concurrency_conflict=has_conflict,
                )
                out_pr["proposal"] = proposal.model_dump(mode="json")
            else:
                out_pr["proposal"] = None
                out_pr["no_changes"] = True
            if downgrade_reason:
                out_pr["status_downgraded"] = True
                out_pr["downgrade_reason"] = downgrade_reason
            if parsed_kind == ClaimKind.NUMERIC:
                drift_warn = _diagnose_claim_receipt_drift(
                    root,
                    receipt_id=receipt_id,
                    run_id=run_id,
                    artifacts=[*existing_node.artifacts, *validated_arts],
                    require_receipt=bool(downgrade_reason),
                )
                if drift_warn:
                    out_pr["receipt_drift_warning"] = drift_warn
            return _attach_stripped_diagnostics(out_pr)

        # Unprotected existing claim: update in-place while preserving visual layout
        merged_arts = list(existing_node.artifacts)
        if receipt_id and selected is not None:
            merged_arts = [
                a for a in merged_arts
                if a.role != "verification_receipt"
                and not (a.file and is_receipt_artifact_path(a.file))
            ]
        idx_by_art_key: dict[tuple[Any, ...], int] = {
            _artifact_canonical_key(a): idx for idx, a in enumerate(merged_arts)
        }
        for raw_a in validated_arts:
            inc_ref = ArtifactRef.model_validate(raw_a)
            key = _artifact_canonical_key(inc_ref)
            if key in idx_by_art_key:
                pos = idx_by_art_key[key]
                merged_arts[pos] = _merge_artifact_ref(merged_arts[pos], inc_ref)
            else:
                idx_by_art_key[key] = len(merged_arts)
                merged_arts.append(inc_ref)

        if receipt_id and selected is not None and not select_claim_receipt(root, merged_arts):
            raise ValueError(
                f"Claim '{cid}': receipt_id '{receipt_id}' conflicts with an existing run. "
                "Record a separate claim with a supersedes edge for a new run."
            )

        updated_node = existing_node.model_copy(
            update={
                "kind": parsed_kind,
                "title": clean_title or existing_node.title,
                "statement": clean_stmt or existing_node.statement,
                "summary": existing_node.summary if summary is None else summary,
                "status": target_status,
                "priority": target_priority,
                "priority_rationale": target_rationale,
                "regime": {**existing_node.regime, **(regime or {})},
                "artifacts": merged_arts,
                "cluster": cluster if cluster is not None else existing_node.cluster,
            }
        )
        try:
            saved_upd = eng.upsert_node(
                updated_node,
                actor="lemmata",
                preserve_visual_layout=True,
                expected_markdown_sha256=expected_markdown,
                editorial=editorial,
            )
        except ClaimWriteConflict as exc:
            return {
                "action": "conflict_deferred",
                "commit_action": "conflict_deferred",
                "concurrency_conflict": True,
                "claim_id": cid,
                "reason": str(exc),
            }
        after_markdown = eng._current_disk_hashes([cid])[cid] or "absent"
        did_change = after_markdown != expected_markdown
        if (
            parsed_status == EpistemicStatus.ACCEPTED
            and saved_upd.status != EpistemicStatus.ACCEPTED
            and not downgrade_reason
        ):
            downgrade_reason = (
                "Agents record cross-checks (crosscheck={outcome, note}) while the researcher "
                "accepts claims; saved as 'draft'."
            )
        curator_state.curator_last_semantic_sha256[cid] = saved_upd.semantic_sha256()
        created_edges_out: list[dict[str, Any]] = []
        if write_inline_edges:
            existing_edge_keys = {(e.source, e.target, e.kind.value) for e in existing_edges}
            for edge in parsed_remove_edges:
                ekey = (cid, edge.target, edge.kind.value)
                if ekey in existing_edge_keys:
                    eng.remove_edge(cid, edge.target, edge.kind, actor="lemmata")
                    existing_edge_keys.discard(ekey)
            for edge in parsed_edges:
                eng.add_edge(edge, actor="lemmata")
                created_edges_out.append(edge.model_dump(mode="json"))
        res_upd: dict[str, Any] = {
            "action": "updated" if did_change else "unchanged",
            "id": cid,
            "kind": updated_node.kind.value,
            "title": updated_node.title,
            "status": saved_upd.status.value,
            "priority": updated_node.priority.value,
            "file": f"{CLAIMS_REL}/{cid}.md",
            "edges": created_edges_out,
            "stripped_artifacts": stripped_artifacts,
        }
        if downgrade_reason:
            res_upd["status_downgraded"] = True
            res_upd["downgrade_reason"] = downgrade_reason
        if parsed_kind == ClaimKind.NUMERIC:
            drift_warn = _diagnose_claim_receipt_drift(
                root,
                receipt_id=receipt_id,
                run_id=run_id,
                artifacts=merged_arts,
                require_receipt=bool(downgrade_reason),
            )
            if drift_warn:
                res_upd["receipt_drift_warning"] = drift_warn
        return _attach_stripped_diagnostics(res_upd)

    # Brand new claim
    art_objs = [ArtifactRef.model_validate(a) for a in validated_arts]
    node = ClaimNode(
        id=cid,
        kind=parsed_kind,
        title=clean_title,
        statement=clean_stmt,
        summary=summary or "",
        status=effective_status,
        priority=parsed_priority,
        priority_rationale=clean_rationale,
        regime=dict(regime or {}),
        artifacts=art_objs,
        curated_by="agent",
        user_locked=False,
        cluster=cluster,
    )
    try:
        saved_new = eng.upsert_node(
            node, actor="lemmata", expected_markdown_sha256=expected_markdown
        )
    except ClaimWriteConflict as exc:
        return {
            "action": "conflict_deferred",
            "commit_action": "conflict_deferred",
            "concurrency_conflict": True,
            "claim_id": cid,
            "reason": str(exc),
        }
    node = saved_new
    if (
        parsed_status == EpistemicStatus.ACCEPTED
        and node.status != EpistemicStatus.ACCEPTED
        and not downgrade_reason
    ):
        downgrade_reason = (
            "Agents record cross-checks (crosscheck={outcome, note}) while the researcher "
            "accepts claims; saved as 'draft'."
        )
    curator_state.curator_last_semantic_sha256[cid] = saved_new.semantic_sha256()
    created_edges_new: list[dict[str, Any]] = []
    if write_inline_edges:
        for edge in parsed_edges:
            eng.add_edge(edge, actor="lemmata")
            created_edges_new.append(edge.model_dump(mode="json"))

    res_new: dict[str, Any] = {
        "action": "created",
        "id": cid,
        "kind": node.kind.value,
        "title": node.title,
        "status": node.status.value,
        "priority": node.priority.value,
        "file": f"{CLAIMS_REL}/{cid}.md",
        "edges": created_edges_new,
        "stripped_artifacts": stripped_artifacts,
    }
    if downgrade_reason:
        res_new["status_downgraded"] = True
        res_new["downgrade_reason"] = downgrade_reason
    if parsed_kind == ClaimKind.NUMERIC:
        drift_warn = _diagnose_claim_receipt_drift(
            root,
            receipt_id=receipt_id,
            run_id=run_id,
            artifacts=art_objs,
            require_receipt=bool(downgrade_reason),
        )
        if drift_warn:
            res_new["receipt_drift_warning"] = drift_warn
    return _attach_stripped_diagnostics(res_new)


def _collect_conventions_and_backtracks(
    root: Path,
    *,
    topic: str = "",
    check_files: list[str] | None = None,
    proposed_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Load `lemmata/conventions.yaml`, check `ASSERT_CONVENTION` drift, and surface matching `lemmata/BACKTRACKS.md`."""
    conv_path = root / CONVENTIONS_REL
    conv = load_conventions(conv_path) if conv_path.is_file() else None

    drifts: list[dict[str, Any]] = []
    if conv is not None and check_files:
        for rel in check_files:
            fp = Path(rel)
            abs_fp = fp if fp.is_absolute() else root / fp
            if abs_fp.is_file():
                text = abs_fp.read_text(encoding="utf-8", errors="ignore")
                assertions = parse_convention_assertions(text, file=str(rel))
                for d in check_convention_drift(conv, assertions):
                    drifts.append(d.model_dump(mode="json"))

    backtracks: list[dict[str, Any]] = []
    bt_path = root / BACKTRACKS_REL
    if bt_path.is_file():
        all_entries = load_backtracks(bt_path)
        selected: list[Any] = []
        seen_ids: set[str] = set()
        if proposed_params:
            for entry in find_matching_backtracks(all_entries, proposed_params):
                if entry.id not in seen_ids:
                    seen_ids.add(entry.id)
                    selected.append(entry)
        if topic.strip():
            t_low = topic.lower()
            for entry in all_entries:
                if entry.id in seen_ids:
                    continue
                hay = f"{entry.title} {entry.hypothesis} {entry.reason_ruled_out} {entry.reconsider_when} {entry.regime}".lower()
                if t_low in hay:
                    seen_ids.add(entry.id)
                    selected.append(entry)
        if not proposed_params and not topic.strip():
            selected = all_entries[:10]
        backtracks = [e.model_dump(mode="json") for e in selected[:10]]

    return {
        "conventions": conv.model_dump(mode="json") if conv else None,
        "convention_drifts": drifts,
        "backtracks": backtracks,
    }


def _normalize_update_node_fields(
    root: Path,
    fields_map: Mapping[str, Any],
    *,
    op_idx: int,
) -> dict[str, Any]:
    """Normalize slim `update_node` fields (translate `archive_reason`, attach `receipt_id`, enrich artifacts)."""
    out = dict(fields_map)
    if (
        "title" in out
        and out["title"] is not None
        and (not isinstance(out["title"], str) or not out["title"].strip())
    ):
        raise ValueError(f"operations[{op_idx}].fields.title must be a non-empty string.")

    # Translate `archive_reason` -> `priority_rationale` on ClaimNode.
    if "archive_reason" in out:
        archive_val = out.pop("archive_reason")
        if archive_val is not None and "priority_rationale" not in out:
            out["priority_rationale"] = archive_val

    # Normalize slim artifacts in `artifacts` and `add_artifacts`.
    for art_key in ("artifacts", "add_artifacts"):
        raw_list = out.get(art_key)
        if isinstance(raw_list, list):
            normalized_list: list[dict[str, Any]] = []
            for item in raw_list:
                validated_item = (
                    ArtifactInput.model_validate(item)
                    if isinstance(item, Mapping)
                    else item
                )
                norm_dict, _ = _normalize_raw_artifact_dict(validated_item)
                normalized_list.append(norm_dict)
            out[art_key] = normalized_list

    # Attach optional `receipt_id` as a verification_receipt artifact via `add_artifacts`.
    rcpt_id_raw = out.pop("receipt_id", None)
    if isinstance(rcpt_id_raw, str) and rcpt_id_raw.strip():
        rcpt_id = rcpt_id_raw.strip()
        selected = select_verification_receipt(root, receipt_id=rcpt_id)
        rcpt_rel = f"{TRACKED_RECEIPTS_REL}/{selected.receipt_id if selected else rcpt_id}.json"
        rcpt_art: dict[str, Any] = {
            "file": rcpt_rel,
            "role": "verification_receipt",
        }
        if selected is not None and selected.run_id:
            rcpt_art["run_id"] = selected.run_id
        existing_add = list(out.get("add_artifacts") or [])
        existing_add.append(rcpt_art)
        out["add_artifacts"] = existing_add

    return out


def register_knowledge_tools(mcp: Any, default_root: Path) -> None:
    """Register unified knowledge graph recording, querying, corpus survey, and refactor tools."""

    @mcp.tool()
    def record_claims(
        claims: list[ClaimInput],
        edges: list[EdgeInput] | None = None,
        workspace: str | None = None,
    ) -> dict[str, Any]:
        """Record or update draft claims, edges (`new --supersedes--> old`, `remove=True`), Lab Note/artifact links, or crosschecks."""
        try:
            if not isinstance(claims, list) or not claims:
                raise ValueError("claims must be a non-empty list of claim dicts.")
            normalized_claims = []
            for idx, item in enumerate(claims):
                if isinstance(item, Mapping):
                    has_cc_on_id = (
                        item.get("crosscheck") is not None
                        and bool(str(item.get("id") or item.get("claim_id") or "").strip())
                    )
                    if not has_cc_on_id and not str(item.get("title") or "").strip():
                        raise ValueError(f"claims[{idx}] requires a non-empty string 'title'.")
                raw = ClaimInput.model_validate(item).model_dump(mode="python", exclude_unset=True)
                source = validate_claim_id(raw["id"].strip()) if raw.get("id") else "C-pending"
                for edge in _parse_edge_specs(source, raw.get("edges")):
                    validate_claim_id(edge.target)
                normalized_claims.append(raw)
            normalized_top_edges = [
                EdgeInput.model_validate(edge_input).model_dump(mode="python")
                for edge_input in edges or []
            ]
            for edge in _parse_edge_specs("", normalized_top_edges):
                validate_claim_id(edge.source)
                validate_claim_id(edge.target)

            root = _resolve_workspace(workspace, default_root)
            eng = KnowledgeGraphEngine(root)
            auto_recovered = False
            with eng.mutation_lock():
                rec_info = eng.auto_recover_pending_batch()
                auto_recovered = bool(rec_info.get("recovered"))
                with eng.prepare_batch() as prepared:
                    eng = prepared.engine
                    eng.rebuild_index()
                    pre_staleness = eng.get_staleness_map()
                    curator_state, _ = load_curator_state(eng.project_root / DEFAULT_STATE_REL)

                    created: list[str] = []
                    updated: list[str] = []
                    unchanged: list[str] = []
                    crosschecked: list[str] = []
                    crosscheck_results: dict[str, dict[str, Any]] = {}
                    pending_crosschecks: list[tuple[str, Mapping[str, Any]]] = []
                    routed_to_proposals: list[dict[str, Any]] = []
                    stripped_artifacts: list[str] = []
                    stripped_artifact_details: list[dict[str, str]] = []
                    seen_stripped_detail_keys: set[tuple[str, str]] = set()
                    receipt_drift_warnings: list[str] = []
                    warnings: list[str] = []
                    pending_edges: list[KnowledgeEdge] = []
                    pending_remove_edges: list[KnowledgeEdge] = []

                    # Attach top-level edges whose source is an existing protected claim inside this batch
                    # so each protected claim emits a single consolidated Knowledge PR.
                    batch_claim_ids: set[str] = set()
                    for raw in normalized_claims:
                        raw_cid = str(raw.get("id") or "").strip()
                        if raw_cid:
                            batch_claim_ids.add(raw_cid)

                    top_edges_by_protected_source: dict[str, list[dict[str, Any]]] = {}
                    remaining_top_edges: list[dict[str, Any]] = []
                    for edge_dict in normalized_top_edges:
                        src = edge_dict["source"].strip()
                        if src and src in batch_claim_ids:
                            existing_src = eng.store.read_claim(src)
                            if (
                                existing_src is not None
                                and is_claim_protected(
                                    existing_src[0], curator_state.curator_last_semantic_sha256
                                )[0]
                            ):
                                top_edges_by_protected_source.setdefault(src, []).append(edge_dict)
                                continue
                        remaining_top_edges.append(edge_dict)

                    edges_added = 0
                    edges_removed = 0
                    added_edges: list[KnowledgeEdge] = []
                    removed_edges: list[KnowledgeEdge] = []
                    replacements: list[KnowledgeEdge] = []
                    protected_edge_ops: dict[str, list[dict[str, Any]]] = {}
                    nodes_by_id: dict[str, ClaimNode] = {}

                    with eng.change_batch(actor="lemmata", action="batch_record") as batch:
                        for raw_claim in normalized_claims:
                            claim_id_val = raw_claim.get("id")
                            cid_str = str(claim_id_val).strip() if claim_id_val is not None else None
                            raw_cc = raw_claim.get("crosscheck")
                            has_crosscheck = isinstance(raw_cc, Mapping)
                            inline_raw_edges = list(raw_claim.get("edges") or [])
                            if cid_str and cid_str in top_edges_by_protected_source:
                                inline_raw_edges.extend(top_edges_by_protected_source[cid_str])

                            edit_keys = set(raw_claim.keys()) - {
                                "id",
                                "crosscheck",
                                "expected_event_seq",
                                "expected_semantic_sha256",
                            }
                            if (
                                isinstance(raw_cc, Mapping)
                                and cid_str
                                and not edit_keys
                                and not inline_raw_edges
                            ):
                                if cid_str in created:
                                    warnings.append(
                                        f"Claim '{cid_str}': skipped crosscheck on newly created claim "
                                        "(run an independent cross-check in a fresh subagent or separate session)."
                                    )
                                    continue
                                existing_cc_pair = eng.store.read_claim(cid_str)
                                if existing_cc_pair is None:
                                    raise ValueError(
                                        f"Cannot record crosscheck: claim '{cid_str}' does not exist."
                                    )
                                pending_crosschecks.append((cid_str, raw_cc))
                                continue

                            existing_pair_pre = (
                                eng.store.read_claim(cid_str) if cid_str else None
                            )
                            title_arg = raw_claim.get("title")
                            stmt_arg = raw_claim.get("statement")
                            if existing_pair_pre is not None and has_crosscheck:
                                if title_arg is None:
                                    title_arg = existing_pair_pre[0].title
                                if stmt_arg is None:
                                    stmt_arg = existing_pair_pre[0].statement
                            elif title_arg is None or stmt_arg is None:
                                raise ValueError(
                                    "Creating a new claim requires both non-empty 'title' and 'statement'."
                                )

                            res = _record_or_propose_claim(
                                root=root,
                                eng=eng,
                                curator_state=curator_state,
                                title=str(title_arg or ""),
                                statement=str(stmt_arg or ""),
                                kind=raw_claim.get("kind"),
                                summary=raw_claim.get("summary"),
                                status=raw_claim.get("status"),
                                priority=str(raw_claim.get("priority") or "supporting"),
                                archive_reason=str(raw_claim.get("archive_reason") or ""),
                                explicit_priority="priority" in raw_claim,
                                regime=raw_claim.get("regime"),
                                artifacts=raw_claim.get("artifacts"),
                                edges=inline_raw_edges,
                                cluster=raw_claim.get("cluster"),
                                claim_id=cid_str,
                                receipt_id=raw_claim.get("receipt_id"),
                                run_id=raw_claim.get("run_id"),
                                editorial=bool(raw_claim.get("editorial", False)),
                                expected_event_seq=raw_claim.get("expected_event_seq"),
                                expected_semantic_sha256=raw_claim.get("expected_semantic_sha256"),
                                write_inline_edges=False,
                            )

                            eff_id = str(res.get("id") or res.get("claim_id") or "")
                            action = res.get("action")
                            if isinstance(raw_cc, Mapping) and eff_id:
                                if action == "created" or eff_id in created or existing_pair_pre is None:
                                    warnings.append(
                                        f"Claim '{eff_id}': skipped crosscheck on newly created claim "
                                        "(run an independent cross-check in a fresh subagent or separate session)."
                                    )
                                else:
                                    pending_crosschecks.append((eff_id, raw_cc))
                            claim_details = res.get("stripped_artifact_details", [])
                            reason_by_art = {
                                str(d["artifact"]): str(d["reason"])
                                for d in claim_details
                                if isinstance(d, Mapping) and "artifact" in d and "reason" in d
                            }
                            claim_stripped_files = set(res.get("stripped_artifacts", []))
                            for stripped_path in res.get("stripped_artifacts", []):
                                if stripped_path not in stripped_artifacts:
                                    stripped_artifacts.append(stripped_path)
                                reason = reason_by_art.get(stripped_path)
                                warnings.append(
                                    f"Claim '{eff_id}': stripped artifact '{stripped_path}' ({reason})."
                                    if reason
                                    else f"Claim '{eff_id}': stripped ungrounded artifact '{stripped_path}'."
                                )
                            for detail in claim_details:
                                if not isinstance(detail, Mapping):
                                    continue
                                art_label = str(detail.get("artifact") or "")
                                art_reason = str(detail.get("reason") or "")
                                if not art_label or not art_reason:
                                    continue
                                dkey = (art_label, art_reason)
                                if dkey not in seen_stripped_detail_keys:
                                    seen_stripped_detail_keys.add(dkey)
                                    stripped_artifact_details.append(
                                        {"artifact": art_label, "reason": art_reason}
                                    )
                                if art_label not in claim_stripped_files:
                                    warnings.append(
                                        f"Claim '{eff_id}': stripped artifact '{art_label}' ({art_reason})."
                                    )
                            if res.get("status_downgraded"):
                                warnings.append(
                                    f"Claim '{eff_id}': downgraded accepted -> draft ({res.get('downgrade_reason', '')})."
                                )
                            if res.get("receipt_drift_warning"):
                                dw = f"Claim '{eff_id}': {res['receipt_drift_warning']}"
                                warnings.append(dw)
                                receipt_drift_warnings.append(dw)

                            if action == "created":
                                created.append(eff_id)
                                add_e, rem_e = _parse_edge_directives(eff_id, inline_raw_edges)
                                pending_edges.extend(add_e)
                                pending_remove_edges.extend(rem_e)
                            elif action == "updated":
                                updated.append(eff_id)
                                add_e, rem_e = _parse_edge_directives(eff_id, inline_raw_edges)
                                pending_edges.extend(add_e)
                                pending_remove_edges.extend(rem_e)
                            elif action == "unchanged":
                                unchanged.append(eff_id)
                                add_e, rem_e = _parse_edge_directives(eff_id, inline_raw_edges)
                                pending_edges.extend(add_e)
                                pending_remove_edges.extend(rem_e)
                            elif action in {"routed_to_proposal", "conflict_deferred"}:
                                prop = res.get("proposal")
                                routed_to_proposals.append(
                                    {
                                        "claim_id": eff_id,
                                        "proposal_id": prop["proposal_id"] if isinstance(prop, dict) else None,
                                        "reason": res.get("reason", ""),
                                    }
                                )

                        add_top, rem_top = _parse_edge_directives("", remaining_top_edges)
                        pending_edges.extend(add_top)
                        pending_remove_edges.extend(rem_top)

                        nodes_by_id = {n.id: n for n in eng.list_nodes()}
                        existing_edge_keys = {(e.source, e.target, e.kind.value) for e in eng.list_edges()}
                        created_set = set(created)
                        updated_set = set(updated)

                        for edge in pending_remove_edges:
                            if edge.source not in nodes_by_id:
                                warnings.append(
                                    f"Skipped edge removal {edge.source} -[{edge.kind.value}]-> {edge.target}: missing source."
                                )
                                continue
                            ekey = (edge.source, edge.target, edge.kind.value)
                            if ekey not in existing_edge_keys:
                                continue
                            src_node = nodes_by_id[edge.source]
                            if edge.source not in created_set and edge.source not in updated_set:
                                is_prot, _ = is_claim_protected(
                                    src_node, curator_state.curator_last_semantic_sha256
                                )
                                if is_prot:
                                    protected_edge_ops.setdefault(edge.source, []).append(
                                        {
                                            "op": "remove_edge",
                                            "source": edge.source,
                                            "target": edge.target,
                                            "kind": edge.kind.value,
                                        }
                                    )
                                    existing_edge_keys.discard(ekey)
                                    continue
                            eng.remove_edge(edge.source, edge.target, edge.kind, actor="lemmata")
                            existing_edge_keys.discard(ekey)
                            removed_edges.append(edge)
                            edges_removed += 1

                        deferred = {p["claim_id"] for p in routed_to_proposals}
                        for edge in pending_edges:
                            correction = edge.kind == EdgeKind.SUPERSEDES
                            if edge.source == edge.target:
                                if correction:
                                    raise ValueError(f"Claim '{edge.source}' cannot supersede itself.")
                                warnings.append(f"Skipped self-loop edge on claim '{edge.source}'.")
                                continue
                            if edge.source not in nodes_by_id or edge.target not in nodes_by_id:
                                if correction:
                                    raise ValueError(
                                        f"Missing supersedes endpoint: {edge.source} -> {edge.target}."
                                    )
                                warnings.append(
                                    f"Skipped edge {edge.source} -[{edge.kind.value}]-> {edge.target}: missing endpoint."
                                )
                                continue
                            if correction and deferred.intersection({edge.source, edge.target}):
                                raise ValueError("Cannot supersede a deferred claim. Resolve its conflict first.")
                            ekey = (edge.source, edge.target, edge.kind.value)
                            src_node = nodes_by_id[edge.source]
                            if edge.source not in created_set and edge.source not in updated_set:
                                is_prot, _ = is_claim_protected(
                                    src_node, curator_state.curator_last_semantic_sha256
                                )
                                if is_prot:
                                    if ekey not in existing_edge_keys:
                                        protected_edge_ops.setdefault(edge.source, []).extend(
                                            _edge_operations(edge)
                                        )
                                        existing_edge_keys.add(ekey)
                                    continue
                            if correction and (edge.target, edge.source, edge.kind.value) in existing_edge_keys:
                                raise ValueError(f"Claim '{edge.source}' would form a supersedes cycle.")
                            if correction and not _is_retired_node(src_node):
                                replacements.append(edge)
                            if ekey in existing_edge_keys:
                                continue

                            eng.add_edge(edge, actor="lemmata")
                            existing_edge_keys.add(ekey)
                            added_edges.append(edge)
                            edges_added += 1

                        if replacements:
                            retired = _retire_replaced_claims(
                                eng, replacements, nodes_by_id, curator_state
                            )
                            updated.extend(cid for cid in retired if cid not in created_set | updated_set)
                            unchanged = [cid for cid in unchanged if cid not in retired]

                        summary_parts: list[str] = []
                        if created:
                            summary_parts.append(f"created {len(created)}")
                        if updated:
                            summary_parts.append(f"updated {len(updated)}")
                        if edges_added:
                            summary_parts.append(
                                f"linked {edges_added} edge{'s' if edges_added != 1 else ''}"
                            )
                        if edges_removed:
                            summary_parts.append(
                                f"removed {edges_removed} edge{'s' if edges_removed != 1 else ''}"
                            )
                        batch["summary"] = (
                            f"Batch record: {', '.join(summary_parts)}"
                            if summary_parts
                            else "Batch record"
                        )

                    if created or updated:
                        touched_watermarks = {
                            cid: curator_state.curator_last_semantic_sha256[cid]
                            for cid in (*created, *updated)
                            if cid in curator_state.curator_last_semantic_sha256
                        }
                        update_curator_watermarks(
                            eng.project_root,
                            updates=touched_watermarks,
                            create_if_missing=True,
                        )

                    if added_edges:
                        all_edges_now = eng.list_edges()
                        rev_sup, q_prereq, cav_supp = check_edge_semantics(
                            added_edges,
                            nodes_by_id,
                            all_edges=all_edges_now,
                        )
                        antiparallel_pairs = find_antiparallel_edge_pairs(
                            added_edges,
                            nodes_by_id,
                            all_edges=all_edges_now,
                        )
                        for diag in rev_sup:
                            warnings.append(
                                f"reversed_supersedes ({diag}): supersedes must point new_claim -> old_claim "
                                "(never archived -> active or paired with reverse cites/depends_on)."
                            )
                        for diag in q_prereq:
                            warnings.append(
                                f"question_as_prerequisite ({diag}): non-question claims must not "
                                "target question nodes with depends_on/derived_from/assumes."
                            )
                        for diag in cav_supp:
                            warnings.append(
                                f"caveat_as_supports ({diag}): question nodes should use "
                                "refutes, assumes, or cites instead of supports."
                            )
                        for diag in antiparallel_pairs:
                            warnings.append(
                                f"antiparallel_edge_pair ({diag}): keep one direction "
                                "(depends_on/derived_from/assumes or supports) instead of a redundant bidirectional loop."
                            )

                    for prot_src, ops in protected_edge_ops.items():
                        pr = eng.propose_refactor(
                            title=f"Proposed edges from protected claim {prot_src}",
                            rationale=(
                                f"Existing claim '{prot_src}' is protected; routed new edges to a reviewable Knowledge PR."
                            ),
                            operations=ops,
                        )
                        routed_to_proposals.append(
                            {
                                "claim_id": prot_src,
                                "proposal_id": pr.proposal_id,
                                "reason": "edge source claim is protected",
                            }
                        )

                    new_proposal_ids = {
                        str(p["proposal_id"])
                        for p in routed_to_proposals
                        if isinstance(p, dict) and p.get("proposal_id")
                    }
                    pending_overlaps = _find_overlapping_pending_proposals(
                        root / LOCAL_STATE_DIR / "proposals",
                        [*created, *updated],
                        exclude_proposal_ids=new_proposal_ids,
                    )
                    pending_warning = _format_pending_proposal_warning(pending_overlaps)
                    if pending_warning:
                        warnings.append(pending_warning)

                    for cc_cid, cc_data in pending_crosschecks:
                        cc_saved = record_crosscheck(
                            eng.project_root,
                            cc_cid,
                            outcome=cc_data["outcome"],
                            note=str(cc_data.get("note") or ""),
                            actor="acpira",
                            engine=eng,
                        )
                        if cc_cid not in crosschecked:
                            crosschecked.append(cc_cid)
                        crosscheck_results[cc_cid] = cc_saved.model_dump(mode="json")

                    post_staleness = eng.get_staleness_map()
                    newly_stale = {
                        cid
                        for cid, st in post_staleness.items()
                        if st.level == "direct"
                        and pre_staleness.get(cid, ClaimStaleness(claim_id=cid)).level != "direct"
                    }
                    affected = set(created + updated + unchanged + crosschecked)
                    affected.update(e.source for e in added_edges)
                    affected.update(e.source for e in removed_edges)
                    for edge in replacements:
                        affected.update((edge.source, edge.target))
                    affected.update(newly_stale)
                    effects, withdrawn = _claim_effects(
                        eng, affected, replacements, warnings, staleness_map=post_staleness
                    )
                    for cc_cid, cc_dump in crosscheck_results.items():
                        if cc_cid in effects:
                            effects[cc_cid]["crosscheck"] = cc_dump
                    batch_payload: dict[str, Any] = {
                        "created": created,
                        "updated": updated,
                        "routed_to_proposals": routed_to_proposals,
                        "edges_added": edges_added,
                        "claim_effects": effects,
                        "stripped_artifacts": stripped_artifacts,
                        "warnings": warnings,
                    }
                    if edges_removed:
                        batch_payload["edges_removed"] = edges_removed
                    if crosschecked:
                        batch_payload["crosschecked"] = crosschecked
                    if withdrawn:
                        batch_payload["withdrawn_figures"] = withdrawn
                    if unchanged:
                        batch_payload["unchanged"] = unchanged
                    if stripped_artifact_details:
                        batch_payload["stripped_artifact_details"] = stripped_artifact_details
                        batch_hint = _format_stripped_artifacts_hint(stripped_artifact_details)
                        if batch_hint:
                            batch_payload["stripped_artifacts_hint"] = batch_hint
                    if pending_warning:
                        batch_payload["pending_proposal_warning"] = pending_warning
                    if receipt_drift_warnings:
                        batch_payload["receipt_drift_warning"] = " | ".join(receipt_drift_warnings)
                    if auto_recovered:
                        batch_payload["auto_recovered_batch"] = True
                    committed = prepared.commit(batch_payload)

            out = dict(committed)
            compact_audit = audit_graph_compact(root, max_warnings=8, include_corpus_coverage=False)
            struct_warnings = compact_audit.get("warnings")
            if isinstance(struct_warnings, list) and struct_warnings:
                out["structural_warnings"] = list(struct_warnings)
            batch_touched = [
                *out.get("created", []),
                *out.get("updated", []),
                *out.get("crosschecked", []),
                *[
                    str(p["claim_id"])
                    for p in out.get("routed_to_proposals", [])
                    if isinstance(p, dict) and p.get("claim_id")
                ],
            ]
            _attach_active_session_claims(root, batch_touched)
            add_evidence_context(out, root)
            return out
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="record_claims",
                hint=(
                    "Pass claims (non-empty list of dicts with title, statement, optional id, "
                    "kind in {assumption|analytic|numeric|question}, status in "
                    "{draft|accepted|stale|refuted|superseded|quarantined}, priority in "
                    "{core|supporting|archived}, archive_reason, cluster, regime, artifacts, edges, "
                    "receipt_id, run_id, crosscheck={outcome: clean|discrepancy, note?}) and optional "
                    "top-level edges ([{'source': 'C1', 'target': 'C2', 'kind': 'depends_on'}])."
                ),
            )

    @mcp.tool()
    def survey_research_corpus(
        workspace: str | None = None,
        max_families: int = 40,
    ) -> dict[str, Any]:
        """Survey repo into workstream families & centrality."""
        try:
            root = _resolve_workspace(workspace, default_root)
            inventory = scan_research_corpus(root, max_families=max_families)
            raw = dict(inventory.model_dump(mode="json"))
            compact_families: list[dict[str, Any]] = []
            for fam in raw.get("families") or []:
                if not isinstance(fam, dict):
                    continue
                supp = list(fam.get("supporting_files") or [])
                sup_old = list(fam.get("superseded_files") or [])
                supp_sorted = sorted(
                    supp,
                    key=lambda p: (
                        0
                        if any(
                            tok in p.lower()
                            for tok in ("audit", "valid", "readme", "summary", "overall", "check")
                        )
                        else 1,
                        p.count("/"),
                        p,
                    ),
                )
                entry = dict(fam)
                fig_files = list(fam.get("figure_files") or [])
                entry["figure_files"] = fig_files[:8]
                entry["supporting_file_count"] = len(supp)
                entry["supporting_files"] = supp_sorted[:8]
                entry["superseded_file_count"] = len(sup_old)
                entry["superseded_files"] = sup_old[:4]
                compact_families.append(entry)
            raw["families"] = compact_families
            if not raw.get("truncated_figure_files"):
                raw.pop("truncated_figure_files", None)
            return raw
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="survey_research_corpus",
                hint="Pass optional workspace (path) and max_families (positive int, default 40).",
            )

    @mcp.tool()
    def query_knowledge(
        workspace: str | None = None,
        query: str | None = None,
        focus_claim_id: str | None = None,
        depth: int = 2,
        refute_claim_id: str | None = None,
        refute_reason: str = "",
        include_frontier: bool = False,
        as_context_packet: bool = False,
        include_conventions: bool = False,
        check_files: list[str] | None = None,
        proposed_params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Search claims, cone/context packet, frontier, refute, or conventions/drift/BACKTRACKS."""
        try:
            root = _resolve_workspace(workspace, default_root)
            want_conv = bool(include_conventions or check_files or proposed_params)
            conv_payload: dict[str, Any] | None = (
                _collect_conventions_and_backtracks(
                    root,
                    topic=query or "",
                    check_files=check_files,
                    proposed_params=proposed_params,
                )
                if want_conv
                else None
            )

            if refute_claim_id:
                eng = KnowledgeGraphEngine(root)
                eng.rebuild_index()
                rep = eng.refute_claim(
                    refute_claim_id,
                    refute_reason or "Refuted by new verification evidence",
                    actor="agent",
                )
                _attach_active_session_claims(root, [refute_claim_id])
                out_ref = dict(rep.model_dump(mode="json"))
                if conv_payload is not None:
                    out_ref.update(conv_payload)
                return out_ref

            if as_context_packet:
                pkt = build_context_packet(
                    root,
                    target_id=focus_claim_id,
                    query=query,
                    max_depth=depth if focus_claim_id else None,
                )
                if focus_claim_id:
                    _attach_active_session_claims(root, [focus_claim_id])
                out = dict(pkt.model_dump(mode="json"))
                if include_frontier:
                    out["frontier"] = compute_research_frontier(root).model_dump(mode="json")
                if conv_payload is not None:
                    out.update(conv_payload)
                return out

            if include_frontier and not query and not focus_claim_id:
                out_f = dict(compute_research_frontier(root).model_dump(mode="json"))
                if conv_payload is not None:
                    out_f.update(conv_payload)
                return out_f

            # Standalone conventions/backtracks/drift query (full parity with check_conventions_and_backtracks)
            if conv_payload is not None and not focus_claim_id:
                matching_claims: list[dict[str, Any]] = []
                event_seq = 0
                stale_count = 0
                if (root / CLAIMS_REL).is_dir():
                    eng = KnowledgeGraphEngine(root)
                    eng.rebuild_index()
                    event_seq = eng.latest_event_seq()
                    staleness_map = eng.get_staleness_map()
                    stale_count = sum(
                        1 for st in staleness_map.values() if st.level == "direct"
                    )
                    matching_claims = match_relevant_claims(
                        root, query or "", limit=5, engine=eng, staleness_map=staleness_map
                    )
                return {
                    **conv_payload,
                    "matching_claims": matching_claims,
                    "stale_count": stale_count,
                    "event_seq": event_seq,
                }

            svc = WorkbenchService(root)
            if focus_claim_id:
                graph = svc.get_knowledge_graph(focus_id=focus_claim_id, depth=depth)
                _attach_active_session_claims(root, [focus_claim_id])
                for n in graph["nodes"]:
                    n.pop("plot_thumbnail", None)
                    for fp in n.get("figure_previews", []):
                        fp.pop("data_uri", None)
                    for a in n.get("artifacts", []):
                        a.pop("thumbnail_data_uri", None)
                if include_frontier:
                    graph["frontier"] = compute_research_frontier(root).model_dump(mode="json")
                if conv_payload is not None:
                    graph.update(conv_payload)
                return graph

            feed = svc.get_knowledge_feed(query=query)
            items = [item for group in feed["groups"] for item in group["items"]]
            resp: dict[str, Any] = {"counts": feed["counts"], "items": items}
            if include_frontier:
                resp["frontier"] = compute_research_frontier(root).model_dump(mode="json")
            return resp
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="query_knowledge",
                hint=(
                    "Pass query (str) to search, focus_claim_id + depth for a dependency cone, "
                    "include_frontier=True for verify/explore queues, as_context_packet=True for a "
                    "bounded context packet, include_conventions/check_files/proposed_params for "
                    "conventions, ASSERT_CONVENTION drift, and BACKTRACKS.md checks, or "
                    "refute_claim_id + refute_reason."
                ),
            )

    @mcp.tool()
    def propose_knowledge_refactor(
        title: Annotated[str, Field(min_length=1)],
        rationale: str,
        operations: list[RefactorOperationInput],
        editorial: bool = False,
        expected_event_seq: int | None = None,
        expected_semantic_sha256: dict[str, str] | None = None,
        workspace: str | None = None,
    ) -> dict[str, Any]:
        """Propose Knowledge PR diff (no canonical writes; editorial skips staleness)."""
        try:
            root = _resolve_workspace(workspace, default_root)
            if not isinstance(title, str) or not title.strip():
                raise ValueError("Proposal title must be a non-empty string.")
            if not operations:
                raise ValueError("operations must be a non-empty list of operation dicts.")
            normalized_ops: list[dict[str, Any]] = []
            for idx, item in enumerate(operations):
                if isinstance(item, BaseModel):
                    op_dict = item.model_dump(mode="python", exclude_unset=True)
                elif isinstance(item, Mapping):
                    op_dict = dict(item)
                else:
                    raise ValueError(
                        f"Each Knowledge PR operation must be a dict with an 'op' key, got {type(item).__name__}."
                    )
                op_dict.pop("valence", None)
                op_dict.pop("color", None)
                if op_dict.get("op") == "update_node":
                    if isinstance(op_dict.get("fields"), Mapping):
                        op_dict["fields"] = _normalize_update_node_fields(
                            root, op_dict["fields"], op_idx=idx
                        )
                    if editorial and "editorial" not in op_dict and not (
                        isinstance(op_dict.get("fields"), Mapping)
                        and "editorial" in op_dict["fields"]
                    ):
                        op_dict["editorial"] = True
                normalized_ops.append(op_dict)
            eng = KnowledgeGraphEngine(root)
            touched_ids: list[str] = []
            for op in normalized_ops:
                for key in ("node_id", "source", "target", "source_id", "target_id", "old_id"):
                    val = op.get(key)
                    if isinstance(val, str) and val and val not in touched_ids:
                        touched_ids.append(val)
                for key in ("source_ids", "node_ids"):
                    vals = op.get(key)
                    if isinstance(vals, list):
                        for v in vals:
                            if isinstance(v, str) and v and v not in touched_ids:
                                touched_ids.append(v)

            conflict_reasons: list[str] = []
            if expected_event_seq is not None or expected_semantic_sha256:
                for cid in touched_ids:
                    exp_sha = (expected_semantic_sha256 or {}).get(cid)
                    has_conflict, reason = eng.check_claim_concurrency(
                        cid,
                        expected_event_seq=expected_event_seq,
                        expected_semantic_sha256=exp_sha,
                    )
                    if has_conflict:
                        conflict_reasons.append(reason)

            full_rationale = rationale
            if conflict_reasons:
                full_rationale = (
                    f"[Concurrency notice: {'; '.join(conflict_reasons)}] {rationale}"
                )
            proposal = eng.propose_refactor(
                title=title.strip(),
                rationale=full_rationale,
                operations=normalized_ops,
                concurrency_conflict=bool(conflict_reasons),
            )
            _attach_active_session_claims(root, touched_ids)
            out = dict(proposal.model_dump(mode="json"))
            if conflict_reasons:
                out["concurrency_conflict"] = True
                out["conflict_reasons"] = conflict_reasons
                out["commit_action"] = "conflict_deferred"
                out["current_event_seq"] = eng.latest_event_seq()
            return out
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="propose_knowledge_refactor",
                hint=_PROPOSE_REFACTOR_HINT,
            )
