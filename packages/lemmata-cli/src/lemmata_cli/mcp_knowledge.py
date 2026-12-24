"""Knowledge graph MCP helpers and tool registrations."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any

from lemmata_core import (
    ANALYTICAL_GROUNDED_VERIFIED_KINDS,
    ArtifactRef,
    CardTemplate,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    format_card_template_guidance,
    parse_card_template,
    resolve_workspace_file,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    analyze_knowledge_graph,
    build_context_packet,
    compute_research_frontier,
    is_claim_protected,
    scan_research_corpus,
    update_curator_watermarks,
    validate_claim_id,
)
from lemmata_kg.curator import DEFAULT_STATE_REL, CuratorState, load_curator_state
from lemmata_kg.engine import ClaimWriteConflict
from lemmata_kg.organizer import check_edge_semantics, find_antiparallel_edge_pairs
from pydantic import BaseModel, Field

from lemmata_cli.mcp_schemas import (
    _BOUNDARY_ERRORS,
    _PROPOSE_REFACTOR_HINT,
    ArtifactInput,
    BatchClaimInput,
    BatchEdgeInput,
    CardTemplateLiteral,
    ClaimKindLiteral,
    ClaimPriorityLiteral,
    EpistemicStatusLiteral,
    InlineEdgeInput,
    RefactorOperationInput,
    _boundary_error,
    _resolve_workspace,
)
from lemmata_cli.workbench_service import WorkbenchService


def _validate_claim_artifacts(
    root: Path,
    artifacts: list[ArtifactInput | dict[str, Any] | str] | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate claim artifacts against workspace disk, stripping non-existent or traversal files."""
    validated: list[dict[str, Any]] = []
    stripped: list[str] = []
    seen_keys: set[str] = set()

    for raw in artifacts or []:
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

        art = ArtifactRef.model_validate(raw_dict)
        new_file = art.file
        new_line_start = art.line_start
        new_line_end = art.line_end
        new_hdf5_path = art.hdf5_path
        new_anchor = art.anchor

        if new_file is not None:
            checked = resolve_workspace_file(root, new_file, line_start=art.line_start, line_end=art.line_end)
            if checked is None:
                stripped.append(new_file)
                new_file = None
                new_line_start = None
                new_line_end = None
                new_hdf5_path = None
                new_anchor = None
            else:
                new_file = checked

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
            for fld in ("file", "run_id", "zotero_key", "arxiv_id", "sha256")
        )
        if has_grounding:
            dumped = cleaned.model_dump(mode="json", exclude_none=True)
            key = json.dumps(dumped, sort_keys=True, separators=(",", ":"))
            if key not in seen_keys:
                seen_keys.add(key)
                validated.append(dumped)

    return validated, stripped


def _check_verified_claim_gate(
    root: Path,
    *,
    claim_kind: ClaimKind = ClaimKind.NUMERIC,
    receipt_id: str | None,
    run_id: str | None,
    validated_artifacts: list[dict[str, Any]],
) -> tuple[bool, str | None]:
    """Gate `status='verified'` strictly by kind: never for `question`, grounded artifact for `assumption`/`analytic`, passing receipt for `numeric`."""
    if claim_kind == ClaimKind.QUESTION:
        return (
            False,
            "Open questions (kind='question') cannot be marked verified; record the answer as a linked analytic or numeric claim.",
        )

    from lemmata_core.models import select_claim_receipt
    if claim_kind in ANALYTICAL_GROUNDED_VERIFIED_KINDS:
        if any(a.get("file") for a in validated_artifacts):
            return True, None
        return False, "Analytical claims require a grounded artifact."
    runs = {str(a["run_id"]) for a in validated_artifacts if a.get("run_id")}
    if run_id:
        runs.add(run_id)
    selection_artifacts = [ArtifactRef.model_validate(a) for a in validated_artifacts]
    selection_artifacts.extend(ArtifactRef(run_id=run) for run in runs)
    receipt = select_claim_receipt(root, selection_artifacts, receipt_id=receipt_id)
    if receipt:
        return True, None
    return False, "Numerical claims require explicitly associated, current non-vacuous evidence without unresolved failed checks."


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
    try:
        parsed_status = EpistemicStatus(str(status).strip().lower())
    except ValueError as exc:
        valid = ", ".join(s.value for s in EpistemicStatus)
        raise ValueError(f"Invalid claim status {status!r}; expected one of: {valid}") from exc
    try:
        parsed_priority = ClaimPriority(str(priority).strip().lower())
    except ValueError as exc:
        valid = ", ".join(p.value for p in ClaimPriority)
        raise ValueError(
            f"Invalid claim priority {priority!r}; expected one of: {valid}"
        ) from exc
    return parsed_kind, parsed_status, parsed_priority


def _parse_edge_specs(
    source_id: str,
    raw_edges: list[InlineEdgeInput | BatchEdgeInput | dict[str, Any]] | None,
) -> list[KnowledgeEdge]:
    """Validate edge dicts or typed edge models into `KnowledgeEdge` instances."""
    parsed: list[KnowledgeEdge] = []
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
            continue
        try:
            ekind = EdgeKind(ekind_str)
        except ValueError as exc:
            valid = ", ".join(e.value for e in EdgeKind)
            raise ValueError(f"Invalid edge kind {ekind_str!r}; expected one of: {valid}") from exc
        parsed.append(
            KnowledgeEdge(
                source=src,
                target=tgt,
                kind=ekind,
                valence=float(edge_map.get("valence", 1.0)),
                note=str(edge_map.get("note", "")),
            )
        )
    return parsed


def _record_or_propose_claim(
    *,
    root: Path,
    eng: KnowledgeGraphEngine,
    curator_state: CuratorState,
    title: str,
    statement: str,
    summary: str = "",
    kind: str = "numeric",
    status: str = "proposed",
    priority: str = "supporting",
    priority_rationale: str = "",
    spine_order: int | None = None,
    explicit_priority: bool = True,
    explicit_spine_order: bool = False,
    regime: dict[str, Any] | None = None,
    artifacts: list[ArtifactInput | dict[str, Any] | str] | None = None,
    edges: list[InlineEdgeInput | BatchEdgeInput | dict[str, Any]] | None = None,
    tags: list[str] | None = None,
    cluster: str | None = None,
    card_template: str | CardTemplate | None = None,
    explicit_card_template: bool = False,
    claim_id: str | None = None,
    receipt_id: str | None = None,
    run_id: str | None = None,
    expected_event_seq: int | None = None,
    expected_semantic_sha256: str | None = None,
    write_inline_edges: bool = True,
) -> dict[str, Any]:
    """Single validated write path shared by `record_claim` and `record_claims_batch`."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Claim title must be a non-empty string.")
    clean_title = title.strip()
    parsed_kind, parsed_status, parsed_priority = _parse_claim_enums(kind, status, priority)
    parsed_card_template = parse_card_template(card_template)
    cid = validate_claim_id(claim_id.strip()) if claim_id and claim_id.strip() else f"C-{uuid.uuid4().hex[:8].upper()}"
    parsed_edges = _parse_edge_specs(cid, edges)

    validated_arts, stripped_artifacts = _validate_claim_artifacts(root, artifacts)
    if run_id and not any(a.get("run_id") == run_id for a in validated_arts):
        validated_arts.append({"run_id": run_id})

    effective_status = parsed_status
    downgrade_reason: str | None = None
    if effective_status == EpistemicStatus.VERIFIED:
        ok_verified, reason = _check_verified_claim_gate(
            root,
            claim_kind=parsed_kind,
            receipt_id=receipt_id,
            run_id=run_id,
            validated_artifacts=validated_arts,
        )
        if not ok_verified:
            effective_status = EpistemicStatus.PROPOSED
            downgrade_reason = reason

    if effective_status == EpistemicStatus.VERIFIED and parsed_kind == ClaimKind.NUMERIC:
        from lemmata_core.models import select_verification_receipt
        selected = select_verification_receipt(root, receipt_id=receipt_id,
            run_ids={a["run_id"] for a in validated_arts if a.get("run_id")})
        if selected is not None:
            validated_arts.append({"file": f".research/receipts/{selected.receipt_id}.json",
                                   "run_id": selected.run_id, "role": "verification_receipt"})

    clean_summary = summary.strip()
    clean_stmt = statement.strip()
    clean_rationale = priority_rationale.strip()

    expected_markdown = eng._current_disk_hashes([cid])[cid] or "absent"
    existing_pair = eng.store.read_claim(cid)
    if existing_pair is None and (
        expected_event_seq is not None or expected_semantic_sha256 is not None
    ):
        return {
            "action": "conflict_deferred",
            "commit_action": "conflict_deferred",
            "concurrency_conflict": True,
            "claim_id": cid,
            "reason": "Claim is missing; the expected revision cannot be updated. Read current state before creating a new claim.",
            "stripped_artifacts": stripped_artifacts,
        }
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
        target_spine = spine_order if explicit_spine_order else existing_node.spine_order
        target_card_template = (
            parsed_card_template if explicit_card_template else existing_node.card_template
        )

        if protected or has_conflict:
            route_reason = conflict_reason if has_conflict else protect_reason
            fields: dict[str, Any] = {}
            if clean_title and clean_title != existing_node.title:
                fields["title"] = clean_title
            if clean_summary and clean_summary != existing_node.summary.strip():
                fields["summary"] = clean_summary
            if clean_stmt and clean_stmt != existing_node.statement.strip():
                if existing_node.statement.strip() and existing_node.statement.strip() in clean_stmt:
                    fields["statement"] = clean_stmt
                else:
                    fields["append_statement"] = clean_stmt
            if parsed_kind != existing_node.kind:
                fields["kind"] = parsed_kind.value
            if target_status != existing_node.status:
                fields["status"] = target_status.value
            if target_priority != existing_node.priority:
                fields["priority"] = target_priority.value
            if target_rationale != existing_node.priority_rationale:
                fields["priority_rationale"] = target_rationale
            if target_spine != existing_node.spine_order:
                fields["spine_order"] = target_spine
            if regime:
                merged_regime = {**existing_node.regime, **regime}
                if merged_regime != existing_node.regime:
                    fields["regime"] = merged_regime
            if validated_arts:
                existing_art_keys = {
                    json.dumps(
                        a.model_dump(mode="json", exclude_none=True),
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    for a in existing_node.artifacts
                }
                new_arts = [
                    a
                    for a in validated_arts
                    if json.dumps(a, sort_keys=True, separators=(",", ":"))
                    not in existing_art_keys
                ]
                if new_arts:
                    fields["add_artifacts"] = new_arts
            if tags:
                new_tags = [t for t in tags if t not in existing_node.tags]
                if new_tags:
                    fields["add_tags"] = new_tags
            if cluster is not None and existing_node.cluster is None:
                fields["cluster"] = cluster
            if explicit_card_template and target_card_template != existing_node.card_template:
                fields["card_template"] = (
                    target_card_template.value if target_card_template is not None else None
                )

            ops: list[dict[str, Any]] = []
            if fields:
                ops.append({"op": "update_node", "node_id": cid, "fields": fields})
            existing_edge_keys = {(e.source, e.target, e.kind.value) for e in existing_edges}
            for edge in parsed_edges:
                if edge.target and (cid, edge.target, edge.kind.value) not in existing_edge_keys:
                    ops.append(
                        {
                            "op": "add_edge",
                            "source": cid,
                            "target": edge.target,
                            "kind": edge.kind.value,
                            "valence": edge.valence,
                            "note": edge.note,
                        }
                    )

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
            return out_pr

        # Unprotected existing claim: update in-place while preserving visual layout
        existing_art_keys = {
            json.dumps(
                a.model_dump(mode="json", exclude_none=True),
                sort_keys=True,
                separators=(",", ":"),
            )
            for a in existing_node.artifacts
        }
        merged_arts = list(existing_node.artifacts)
        for raw_a in validated_arts:
            key = json.dumps(raw_a, sort_keys=True, separators=(",", ":"))
            if key not in existing_art_keys:
                existing_art_keys.add(key)
                merged_arts.append(ArtifactRef.model_validate(raw_a))

        merged_tags = list(dict.fromkeys([*existing_node.tags, *(tags or [])]))
        updated_node = existing_node.model_copy(
            update={
                "kind": parsed_kind,
                "title": clean_title or existing_node.title,
                "summary": clean_summary or existing_node.summary,
                "statement": clean_stmt or existing_node.statement,
                "status": target_status,
                "priority": target_priority,
                "priority_rationale": target_rationale,
                "spine_order": target_spine,
                "regime": {**existing_node.regime, **(regime or {})},
                "artifacts": merged_arts,
                "tags": merged_tags,
                "cluster": cluster if cluster is not None else existing_node.cluster,
                "card_template": target_card_template,
            }
        )
        try:
            saved_upd = eng.upsert_node(
                updated_node,
                actor="lemmata",
                preserve_visual_layout=True,
                clear_card_template=explicit_card_template and target_card_template is None,
                expected_markdown_sha256=expected_markdown,
            )
        except ClaimWriteConflict as exc:
            return {"action": "conflict_deferred", "commit_action": "conflict_deferred",
                    "concurrency_conflict": True, "claim_id": cid, "reason": str(exc)}
        if parsed_status == EpistemicStatus.VERIFIED and saved_upd.status != EpistemicStatus.VERIFIED and not downgrade_reason:
            downgrade_reason = "Evidence checks retained; independent statement and regime review is required."
