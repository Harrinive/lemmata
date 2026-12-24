"""Knowledge graph MCP helpers and tool registrations."""

from __future__ import annotations

import contextlib
import json
import uuid
from collections.abc import Mapping, Sequence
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
    normalize_prose_escapes,
    normalize_regime_values,
    parse_card_template,
    resolve_workspace_file,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    analyze_knowledge_graph,
    attach_claims_to_active_session,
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


def _attach_active_session_claims(root: Path, claim_ids: Sequence[str]) -> None:
    """Best-effort live activity attachment for claims focused or edited during an active turn."""
    cleaned = [str(c).strip() for c in claim_ids if isinstance(c, str) and str(c).strip()]
    if not cleaned:
        return
    with contextlib.suppress(Exception):
        attach_claims_to_active_session(root, cleaned)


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
                note=normalize_prose_escapes(str(edge_map.get("note", "")), single_line=True),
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
    clean_title = normalize_prose_escapes(title, single_line=True)
    if not clean_title:
        raise ValueError("Claim title must be a non-empty string.")
    regime = normalize_regime_values(regime) if regime is not None else None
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

    clean_summary = normalize_prose_escapes(summary, single_line=True)
    clean_stmt = normalize_prose_escapes(statement)
    clean_rationale = normalize_prose_escapes(priority_rationale, single_line=True)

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
        curator_state.curator_last_semantic_sha256[cid] = saved_upd.semantic_sha256()
        created_edges_out: list[dict[str, Any]] = []
        if write_inline_edges:
            for edge in parsed_edges:
                eng.add_edge(edge, actor="lemmata")
                created_edges_out.append(edge.model_dump(mode="json"))
        res_upd: dict[str, Any] = {
            "action": "updated",
            "id": cid,
            "kind": updated_node.kind.value,
            "title": updated_node.title,
            "summary": updated_node.summary,
            "status": saved_upd.status.value,
            "priority": updated_node.priority.value,
            "spine_order": updated_node.spine_order,
            "card_template": (
                updated_node.card_template.value
                if updated_node.card_template is not None
                else None
            ),
            "file": f"knowledge/claims/{cid}.md",
            "edges": created_edges_out,
            "stripped_artifacts": stripped_artifacts,
        }
        if downgrade_reason:
            res_upd["status_downgraded"] = True
            res_upd["downgrade_reason"] = downgrade_reason
        return res_upd

    # Brand new claim
    art_objs = [ArtifactRef.model_validate(a) for a in validated_arts]
    node = ClaimNode(
        id=cid,
        kind=parsed_kind,
        title=clean_title,
        summary=clean_summary,
        statement=clean_stmt,
        status=effective_status,
        priority=parsed_priority,
        priority_rationale=clean_rationale,
        spine_order=spine_order,
        regime=dict(regime or {}),
        artifacts=art_objs,
        tags=list(tags or []),
        curated_by="agent",
        user_locked=False,
        cluster=cluster,
        card_template=parsed_card_template,
    )
    try:
        saved_new = eng.upsert_node(node, actor="lemmata", expected_markdown_sha256=expected_markdown)
    except ClaimWriteConflict as exc:
        return {"action": "conflict_deferred", "commit_action": "conflict_deferred",
                "concurrency_conflict": True, "claim_id": cid, "reason": str(exc)}
    node = saved_new
    if parsed_status == EpistemicStatus.VERIFIED and node.status != EpistemicStatus.VERIFIED and not downgrade_reason:
        downgrade_reason = "Evidence checks retained; independent statement and regime review is required."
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
        "summary": node.summary,
        "status": node.status.value,
        "priority": node.priority.value,
        "spine_order": node.spine_order,
        "card_template": node.card_template.value if node.card_template is not None else None,
        "file": f"knowledge/claims/{cid}.md",
        "edges": created_edges_new,
        "stripped_artifacts": stripped_artifacts,
    }
    if downgrade_reason:
        res_new["status_downgraded"] = True
        res_new["downgrade_reason"] = downgrade_reason
    return res_new




def register_knowledge_tools(mcp: Any, default_root: Path) -> None:
    """Register knowledge graph recording, querying, auditing, and refactor tools."""
    @mcp.tool()
    def record_claim(
        title: Annotated[str, Field(min_length=1, description="Concise non-empty physics title for the claim.")],
        statement: Annotated[str, Field(description="Atomic physical statement using clean LaTeX ($...$).")],
        summary: Annotated[
            str,
            Field(
                description="1-2 short complete sentences stating the actual claim/result (target <= 180 chars), rendered verbatim in Micro view."
            ),
        ] = "",
        kind: Annotated[
            ClaimKindLiteral,
            Field(
                description="Node kind: assumption|analytic|numeric|question (default 'numeric')."
            ),
        ] = "numeric",
        status: Annotated[
            EpistemicStatusLiteral,
            Field(
                description=(
                    "Epistemic status: proposed|verified|stale|refuted|superseded|quarantined "
                    "(default 'proposed'; 'verified' requires a passing non-vacuous VerificationReceipt "
                    "for numeric, or at least one grounded artifact for assumption/analytic; question can never be verified)."
                )
            ),
        ] = "proposed",
        priority: Annotated[
            ClaimPriorityLiteral,
            Field(
                description="Big-picture narrative priority orthogonal to status: core (3-7 spine pillars), supporting (proofs/methods/audits), exploratory (open branches), archived (dropped/superseded)."
            ),
        ] = "supporting",
        priority_rationale: Annotated[
            str,
            Field(description="Concise justification for priority tier (required for 'core' and 'archived' claims)."),
        ] = "",
        spine_order: Annotated[
            int | None,
            Field(description="Optional 1..K narrative order along the core spine."),
        ] = None,
        regime: Annotated[
            dict[str, Any] | None,
            Field(description="Physical parameter regime dictionary."),
        ] = None,
        artifacts: Annotated[
            list[ArtifactInput] | None,
            Field(
                description="Grounding pointers (file, line_start, line_end, hdf5_path, run_id, logic_hash, zotero_key, arxiv_id, sha256, role, label, anchor)."
            ),
        ] = None,
        edges: Annotated[
            list[InlineEdgeInput] | None,
            Field(
                description=(
                    "Outgoing typed edges ({target, kind, valence, note}). Directionality: "
                    "source --depends_on/assumes/derived_from/valid_in--> target (staleness target->source); "
                    "source --supports--> target (staleness source->target); new_claim --supersedes--> old_claim."
                )
            ),
        ] = None,
        tags: Annotated[list[str] | None, Field(description="Topic/method tags.")] = None,
        cluster: Annotated[str | None, Field(description="Semantic topic cluster label.")] = None,
        card_template: Annotated[
            CardTemplateLiteral | None,
            Field(description=format_card_template_guidance()),
        ] = None,
        claim_id: Annotated[
            str | None,
            Field(description="Optional stable filename-safe claim ID ([A-Za-z0-9][A-Za-z0-9._-]*)."),
        ] = None,
        receipt_id: Annotated[
            str | None,
            Field(description="Passing VerificationReceipt ID unlocking status='verified'."),
        ] = None,
        run_id: Annotated[
            str | None,
            Field(description="Associated RunCard ID (linked as artifact and checked for receipt)."),
        ] = None,
        expected_event_seq: Annotated[
            int | None,
            Field(description="Optional context-packet event_seq for optimistic concurrency checks."),
        ] = None,
        expected_semantic_sha256: Annotated[
            str | None,
            Field(description="Optional context-packet semantic_sha256 for optimistic concurrency checks."),
        ] = None,
        workspace: Annotated[str | None, Field(description="Optional workspace root path.")] = None,
    ) -> dict[str, Any]:
        """Create a grounded claim under `knowledge/claims/` (default `numeric`, `proposed`, `supporting`).

        Numerical checks retain `proposed` status with the selected receipt and convention pin.
        Automatic numeric `verified` status requires independent review of the exact statement,
        observable, regime, and current evidence. `assumption` and `analytic` may be recorded
        as `verified` when grounded in at least one valid workspace artifact (keep `proposed` when
        a proof has open caveats or awaits human review); `question` can never be `verified`.

        Validates every artifact file against disk, downgrades unauthorized `status="verified"` to
        `status="proposed"`, records `summary`, `priority`/`priority_rationale`/`spine_order`, and
        optional closed-set `card_template`, and automatically routes updates to existing
        protected/human-edited claims through a reviewable Knowledge PR instead of overwriting.
        """
        try:
            root = _resolve_workspace(workspace, default_root)
            eng = KnowledgeGraphEngine(root)
            if claim_id:
                eng.rebuild_index()
            curator_state, _ = load_curator_state(root / DEFAULT_STATE_REL)
            explicit_priority = (
                priority != "supporting"
                or bool(priority_rationale.strip())
                or spine_order is not None
            )
            result = _record_or_propose_claim(
                root=root,
                eng=eng,
                curator_state=curator_state,
                title=title,
                summary=summary,
                statement=statement,
                kind=kind,
                status=status,
                priority=priority,
                priority_rationale=priority_rationale,
                spine_order=spine_order,
                explicit_priority=explicit_priority,
                explicit_spine_order=spine_order is not None,
                regime=regime,
                artifacts=list(artifacts) if artifacts is not None else None,
                edges=list(edges) if edges is not None else None,
                tags=tags,
                cluster=cluster,
                card_template=card_template,
                explicit_card_template=card_template is not None,
                claim_id=claim_id,
                receipt_id=receipt_id,
                run_id=run_id,
                expected_event_seq=expected_event_seq,
                expected_semantic_sha256=expected_semantic_sha256,
                write_inline_edges=True,
            )
            action = result.pop("action", None)
            eff_id = str(result.get("id") or result.get("claim_id") or "")
            if (
                action in {"created", "updated"}
                and eff_id in curator_state.curator_last_semantic_sha256
            ):
                update_curator_watermarks(
                    root,
                    updates={eff_id: curator_state.curator_last_semantic_sha256[eff_id]},
                    create_if_missing=True,
                )
            if eff_id and action in {"created", "updated", "routed_to_proposal"}:
                _attach_active_session_claims(root, [eff_id])
            return result
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="record_claim",
                hint=(
                    "Pass title, statement, optional summary (1-2 short complete sentences), "
                    "kind (assumption|analytic|numeric|question), status (proposed|verified|"
                    "stale|refuted|superseded|quarantined; numeric checks retain proposed status and evidence "
                    "until independent scoped review; verified requires a grounded artifact for assumption/analytic, never for question), "
                    "priority (core|supporting|exploratory|archived), priority_rationale, spine_order, "
                    "card_template (statement_only|regime_summary|figure_split|figure_wide|figure_focus), "
                    "artifacts ([{'file', 'line_start', 'line_end', 'hdf5_path', 'run_id', 'logic_hash', "
                    "'zotero_key', 'arxiv_id', 'sha256', 'role', 'label', 'anchor'}]), "
                    "edges ([{'target', 'kind', 'valence', 'note'}]), and optional claim_id/receipt_id/run_id."
                ),
            )

    @mcp.tool()
    def record_claims_batch(
        claims: Annotated[
            list[BatchClaimInput],
            Field(
                description=(
                    "List of prioritized claim entries (id, title, summary, statement, kind, status, priority, "
                    "priority_rationale, spine_order, regime, artifacts, edges, tags, cluster, "
                    "card_template, receipt_id, run_id)."
                )
            ),
        ],
        edges: Annotated[
            list[BatchEdgeInput] | None,
            Field(
                description=(
                    "Optional cross-claim directed edges ({source, target, kind, valence, note}). "
                    "Directionality: source --depends_on/assumes/derived_from/valid_in--> target "
                    "(staleness target->source); source --supports--> target (staleness source->target); "
                    "new_claim --supersedes--> old_claim."
                )
            ),
        ] = None,
        workspace: Annotated[str | None, Field(description="Optional workspace root path.")] = None,
    ) -> dict[str, Any]:
        """Batch-record prioritized grounded claims and typed edges while protecting existing/human-edited claims.

        Validates every artifact file against disk. Numeric checks retain `proposed` status
        and selected evidence until independent review of the exact statement, observable,
        regime, and current evidence. Grounded workspace artifacts allow `verified` for
        `assumption`/`analytic`, never for `question`. Routes updates to protected
        claims (`verified`, `user_locked`, or human-edited) through reviewable Knowledge PRs
        instead of overwriting, upserts new/unprotected claims with `summary`/`priority`/
        `priority_rationale`/`spine_order`, wires validated edges across the batch, and reports
        immediate edge-semantics warnings (`reversed_supersedes`, `question_as_prerequisite`,
        `caveat_as_supports`, `antiparallel_edge_pair`).
        """
        try:
            if not isinstance(claims, list):
                raise TypeError("claims must be a list of claim dicts.")
            root = _resolve_workspace(workspace, default_root)
            eng = KnowledgeGraphEngine(root)
            with eng.mutation_lock(), eng.prepare_batch() as prepared:
                eng = prepared.engine
                eng.rebuild_index()
                curator_state, _ = load_curator_state(eng.project_root / DEFAULT_STATE_REL)

                created: list[str] = []
                updated: list[str] = []
                routed_to_proposals: list[dict[str, Any]] = []
                stripped_artifacts: list[str] = []
                warnings: list[str] = []
                pending_edges: list[KnowledgeEdge] = []

                normalized_claims: list[dict[str, Any]] = []
                for idx, item in enumerate(claims):
                    if isinstance(item, BaseModel):
                        raw_item = item.model_dump(mode="python", exclude_unset=True)
                    elif isinstance(item, Mapping):
                        raw_item = dict(item)
                    else:
                        raise ValueError(
                            f"claims[{idx}] must be a dict with 'title' and 'statement', got {type(item).__name__}."
                        )
                    raw_title = raw_item.get("title")
                    if not isinstance(raw_title, str) or not raw_title.strip():
                        raise ValueError(f"claims[{idx}] requires a non-empty string 'title'.")
                    if "card_template" in raw_item:
                        parse_card_template(raw_item["card_template"])
                    validated = BatchClaimInput.model_validate(raw_item)
                    raw_item = validated.model_dump(mode="python", exclude_unset=True)
                    raw_id = raw_item.get("claim_id") or raw_item.get("id")
                    if raw_id:
                        validate_claim_id(str(raw_id).strip())
                    normalized_claims.append(raw_item)

                normalized_top_edges: list[dict[str, Any]] = []
                for raw_e in edges or []:
                    if isinstance(raw_e, BaseModel):
                        normalized_top_edges.append(raw_e.model_dump(mode="python", exclude_none=True))
                    elif isinstance(raw_e, Mapping):
                        normalized_top_edges.append(dict(raw_e))
                    else:
                        warnings.append(f"Skipped invalid edge entry {raw_e!r}: expected dict.")

                for raw_claim in normalized_claims:
                    source = str(raw_claim.get("claim_id") or raw_claim.get("id") or "C-pending")
                    for edge in _parse_edge_specs(source, raw_claim.get("edges")):
                        validate_claim_id(edge.source)
                        validate_claim_id(edge.target)
                for raw_edge in normalized_top_edges:
                    for edge in _parse_edge_specs("", [raw_edge]):
                        validate_claim_id(edge.source)
                        validate_claim_id(edge.target)

                # Attach top-level edges whose source is an existing protected claim inside this batch
                # so each protected claim emits a single consolidated Knowledge PR.
                batch_claim_ids: set[str] = set()
                for raw in normalized_claims:
                    raw_cid = str(raw.get("claim_id") or raw.get("id") or "").strip()
                    if raw_cid:
                        batch_claim_ids.add(raw_cid)

                top_edges_by_protected_source: dict[str, list[dict[str, Any]]] = {}
                remaining_top_edges: list[dict[str, Any]] = []
                for edge_dict in normalized_top_edges:
                    src = str(edge_dict.get("source") or edge_dict.get("from") or "").strip()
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
                added_edges: list[KnowledgeEdge] = []
                protected_edge_ops: dict[str, list[dict[str, Any]]] = {}
                nodes_by_id: dict[str, ClaimNode] = {}

                with eng.change_batch(actor="lemmata", action="batch_record") as batch:
                    for raw_claim in normalized_claims:
                        claim_id_val = raw_claim.get("claim_id") or raw_claim.get("id")
                        cid_str = str(claim_id_val).strip() if claim_id_val is not None else None
                        inline_raw_edges = list(raw_claim.get("edges") or [])
                        if cid_str and cid_str in top_edges_by_protected_source:
                            inline_raw_edges.extend(top_edges_by_protected_source[cid_str])

                        res = _record_or_propose_claim(
                            root=root,
                            eng=eng,
                            curator_state=curator_state,
                            title=str(raw_claim.get("title") or ""),
                            summary=str(raw_claim.get("summary") or ""),
                            statement=str(raw_claim.get("statement") or ""),
                            kind=str(raw_claim.get("kind") or "numeric"),
                            status=str(raw_claim.get("status") or "proposed"),
                            priority=str(raw_claim.get("priority") or "supporting"),
                            priority_rationale=str(raw_claim.get("priority_rationale") or ""),
                            spine_order=(
                                int(raw_claim["spine_order"])
                                if raw_claim.get("spine_order") is not None
                                else None
                            ),
                            explicit_priority="priority" in raw_claim,
                            explicit_spine_order="spine_order" in raw_claim,
                            regime=raw_claim.get("regime"),
                            artifacts=raw_claim.get("artifacts"),
                            edges=inline_raw_edges,
                            tags=raw_claim.get("tags"),
                            cluster=raw_claim.get("cluster"),
                            card_template=raw_claim.get("card_template"),
                            explicit_card_template="card_template" in raw_claim,
                            claim_id=cid_str,
                            receipt_id=raw_claim.get("receipt_id"),
                            run_id=raw_claim.get("run_id"),
                            expected_event_seq=raw_claim.get("expected_event_seq"),
                            expected_semantic_sha256=raw_claim.get("expected_semantic_sha256"),
                            write_inline_edges=False,
                        )

                        eff_id = str(res.get("id") or res.get("claim_id") or "")
                        for stripped_path in res.get("stripped_artifacts", []):
                            if stripped_path not in stripped_artifacts:
                                stripped_artifacts.append(stripped_path)
                            warnings.append(
                                f"Claim '{eff_id}': stripped ungrounded artifact '{stripped_path}'."
                            )
                        if res.get("status_downgraded"):
                            warnings.append(
                                f"Claim '{eff_id}': downgraded verified -> proposed ({res.get('downgrade_reason', '')})."
                            )

                        action = res.get("action")
                        if action == "created":
                            created.append(eff_id)
                            pending_edges.extend(_parse_edge_specs(eff_id, inline_raw_edges))
                        elif action == "updated":
                            updated.append(eff_id)
                            pending_edges.extend(_parse_edge_specs(eff_id, inline_raw_edges))
                        elif action in {"routed_to_proposal", "conflict_deferred"}:
                            prop = res.get("proposal")
                            routed_to_proposals.append(
                                {
                                    "claim_id": eff_id,
                                    "proposal_id": prop["proposal_id"] if isinstance(prop, dict) else None,
                                    "reason": res.get("reason", ""),
                                }
                            )

                    for edge_dict in remaining_top_edges:
                        src = str(edge_dict.get("source") or edge_dict.get("from") or "").strip()
                        tgt = str(edge_dict.get("target") or edge_dict.get("to") or "").strip()
                        if not src or not tgt:
                            warnings.append(f"Skipped edge missing source/target: {edge_dict!r}")
                            continue
                        pending_edges.extend(_parse_edge_specs(src, [edge_dict]))

                    nodes_by_id = {n.id: n for n in eng.list_nodes()}
                    existing_edge_keys = {(e.source, e.target, e.kind.value) for e in eng.list_edges()}
                    created_set = set(created)
                    updated_set = set(updated)

                    for edge in pending_edges:
                        if edge.source == edge.target:
                            warnings.append(f"Skipped self-loop edge on claim '{edge.source}'.")
                            continue
                        if edge.source not in nodes_by_id or edge.target not in nodes_by_id:
                            warnings.append(
                                f"Skipped edge {edge.source} -[{edge.kind.value}]-> {edge.target}: missing endpoint."
                            )
                            continue
                        ekey = (edge.source, edge.target, edge.kind.value)
                        if ekey in existing_edge_keys:
                            continue

                        if edge.source not in created_set and edge.source not in updated_set:
                            src_node = nodes_by_id[edge.source]
                            is_prot, _ = is_claim_protected(
                                src_node, curator_state.curator_last_semantic_sha256
                            )
                            if is_prot:
                                protected_edge_ops.setdefault(edge.source, []).append(
                                    {
                                        "op": "add_edge",
                                        "source": edge.source,
                                        "target": edge.target,
                                        "kind": edge.kind.value,
                                        "valence": edge.valence,
                                        "note": edge.note,
                                    }
                                )
                                existing_edge_keys.add(ekey)
                                continue

                        eng.add_edge(edge, actor="lemmata")
                        existing_edge_keys.add(ekey)
                        added_edges.append(edge)
                        edges_added += 1

                    summary_parts: list[str] = []
                    if created:
                        summary_parts.append(f"created {len(created)}")
                    if updated:
                        summary_parts.append(f"updated {len(updated)}")
                    if edges_added:
                        summary_parts.append(
                            f"linked {edges_added} edge{'s' if edges_added != 1 else ''}"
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
                            f"question_as_prerequisite ({diag}): depends_on/derived_from/assumes targets "
                            "must not be question nodes."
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

                committed = prepared.commit({
                    "created": created,
                    "updated": updated,
                    "routed_to_proposals": routed_to_proposals,
                    "edges_added": edges_added,
                    "stripped_artifacts": stripped_artifacts,
                    "warnings": warnings,
                })
                batch_touched = [
                    *created,
                    *updated,
                    *[
                        str(p["claim_id"])
                        for p in routed_to_proposals
                        if isinstance(p, dict) and p.get("claim_id")
                    ],
                ]
                _attach_active_session_claims(root, batch_touched)
                return committed
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="record_claims_batch",
                hint=(
                    "Pass claims (list of dicts with title, statement, optional summary, id/claim_id, kind, "
                    "status, priority, priority_rationale, spine_order, card_template, artifacts, "
                    "tags, cluster, edges) and optional top-level edges "
                    "([{'source': 'C1', 'target': 'C2', 'kind': 'depends_on'}])."
                ),
            )

    @mcp.tool()
    def recover_pending_batch(
        workspace: str | None = None,
        inspect_only: bool = False,
    ) -> dict[str, Any]:
        """Resume an interrupted prepared claim batch, or inspect its exact remaining effects.

        Preserves later human edits by refusing conflicting postimages. Recovery
        retries use the same planned claims, proposals, events and undo entry.
        """
        try:
            eng = KnowledgeGraphEngine(_resolve_workspace(workspace, default_root))
            return eng.pending_batch_status() if inspect_only else eng.recover_pending_batch()
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc, tool="recover_pending_batch",
                hint="Inspect with inspect_only=True; resolve reported conflicting edits before retrying.",
            )

    @mcp.tool()
    def survey_research_corpus(
        workspace: str | None = None,
        max_families: int = 40,
    ) -> dict[str, Any]:
        """Survey a multi-file physics research repo into compact token-equalized workstream families with structural centrality."""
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
                entry["supporting_file_count"] = len(supp)
                entry["supporting_files"] = supp_sorted[:8]
                entry["superseded_file_count"] = len(sup_old)
                entry["superseded_files"] = sup_old[:4]
                compact_families.append(entry)
            raw["families"] = compact_families
            return raw
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="survey_research_corpus",
                hint="Pass optional workspace (path) and max_families (positive int, default 40).",
            )

    @mcp.tool()
    def audit_knowledge_structure(
        workspace: str | None = None,
        include_corpus_coverage: bool = True,
    ) -> dict[str, Any]:
        """Audit Knowledge Graph big-picture priority balance, core spine connectivity, epistemic tension, grounding, and coverage."""
        try:
            root = _resolve_workspace(workspace, default_root)
            audit = analyze_knowledge_graph(
                root, include_corpus_coverage=include_corpus_coverage
            )
            return dict(audit.model_dump(mode="json"))
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="audit_knowledge_structure",
                hint="Pass optional workspace (path) and include_corpus_coverage (bool, default True).",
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
        lens_id: str | None = None,
    ) -> dict[str, Any]:
        """Search claims, inspect a focus cone or context packet, read the research frontier, or refute a claim."""
        try:
            root = _resolve_workspace(workspace, default_root)
            if refute_claim_id:
                eng = KnowledgeGraphEngine(root)
                eng.rebuild_index()
                rep = eng.refute_claim(
                    refute_claim_id,
                    refute_reason or "Refuted by new verification evidence",
                    actor="agent",
                )
                _attach_active_session_claims(root, [refute_claim_id])
                return dict(rep.model_dump(mode="json"))
            if as_context_packet:
                pkt = build_context_packet(
                    root,
                    target_id=focus_claim_id,
                    query=query,
                    lens_id=lens_id,
                    max_depth=depth if focus_claim_id else None,
                )
                if focus_claim_id:
                    _attach_active_session_claims(root, [focus_claim_id])
                out = dict(pkt.model_dump(mode="json"))
                if include_frontier:
                    out["frontier"] = compute_research_frontier(root, lens_id=lens_id).model_dump(
                        mode="json"
                    )
                return out
            if include_frontier and not query and not focus_claim_id:
                return dict(
                    compute_research_frontier(root, lens_id=lens_id).model_dump(mode="json")
                )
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
                    graph["frontier"] = compute_research_frontier(
                        root, lens_id=lens_id
                    ).model_dump(mode="json")
                return graph
            feed = svc.get_knowledge_feed(query=query)
            for item in feed["items"]:
                item.pop("plot_thumbnail", None)
                for fp in item.get("figure_previews", []):
                    fp.pop("data_uri", None)
                for a in item.get("artifacts", []):
                    a.pop("thumbnail_data_uri", None)
            resp: dict[str, Any] = {"counts": feed["counts"], "items": feed["items"]}
            if include_frontier:
                resp["frontier"] = compute_research_frontier(root, lens_id=lens_id).model_dump(
                    mode="json"
                )
            return resp
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="query_knowledge",
                hint=(
                    "Pass query (str) to search, focus_claim_id (str) + depth (int) for dependency "
                    "cone, include_frontier=True for verify/explore queues, as_context_packet=True "
                    "for a bounded context packet, or refute_claim_id + refute_reason."
                ),
            )

    @mcp.tool()
    def propose_knowledge_refactor(
        title: Annotated[str, Field(min_length=1, description="Short non-empty PR title summarizing the graph refactor.")],
        rationale: Annotated[str, Field(description="Physics rationale explaining the refactor.")],
        operations: Annotated[
            list[RefactorOperationInput],
            Field(
                description=(
                    "List of graph refactor operations (each requires `op`). "
                    "`update_node`: {'op': 'update_node', 'node_id': 'C-01', 'fields': {...}} with allowed fields "
                    "[title, summary, statement, append_statement, status (proposed|verified|stale|refuted|superseded|quarantined), "
                    "priority (core|supporting|exploratory|archived), priority_rationale, spine_order, "
                    "kind (assumption|analytic|numeric|question), "
                    "regime, add_regime, merge_regime, artifacts, add_artifacts, tags, add_tags, cluster, color, "
                    "card_template (statement_only|regime_summary|figure_split|figure_wide|figure_focus), "
                    "user_locked, conventions_sha256]; "
                    "`delete_node`: {'op': 'delete_node', 'node_id': 'C-01'}; "
                    "`add_edge`/`remove_edge`: {'op': 'add_edge', 'source': 'C-01', 'target': 'A-01', 'kind': "
                    "supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites, "
                    "'valence': 1.0, 'note': '...'} (staleness flows target->source for depends_on/assumes/"
                    "derived_from/valid_in, source->target for supports; new_claim --supersedes--> old_claim); "
                    "`merge`: {'op': 'merge', 'source_ids': [...], 'target_id': '...'}; "
                    "`split`: {'op': 'split', 'source_id': '...', 'new_nodes': [{'id': '...', 'title': '...'}]}; "
                    "`supersede`: {'op': 'supersede', 'old_id': '...', 'new_id': '...', 'new_node': {...}}; "
                    "`recluster`: {'op': 'recluster', 'node_ids': [...], 'cluster': '...'}."
                )
            ),
        ],
        expected_event_seq: Annotated[
            int | None,
            Field(description="Optional context-packet event_seq to detect concurrent claim edits."),
        ] = None,
        expected_semantic_sha256: Annotated[
            dict[str, str] | None,
            Field(description="Optional map of claim_id -> expected semantic_sha256 from context packet."),
        ] = None,
        workspace: Annotated[str | None, Field(description="Optional workspace root path.")] = None,
    ) -> dict[str, Any]:
        """Generate a reviewable Knowledge PR unified diff without mutating canonical claim files.

        Supported `operations` entries (each requires `"op"`):
        - `update_node`: `node_id` + `fields` from `{title, summary, statement, append_statement, status, priority, priority_rationale, spine_order, kind, regime, add_regime, merge_regime, artifacts, add_artifacts, tags, add_tags, cluster, color, card_template, user_locked, conventions_sha256}`. Prefer `append_statement`, `add_artifacts`, `add_tags`, and `add_regime` to preserve existing human notes.
          Valid kinds: `assumption`, `analytic`, `numeric`, `question`.
          Valid statuses: `proposed`, `verified`, `stale`, `refuted`, `superseded`, `quarantined`.
          Valid priorities: `core`, `supporting`, `exploratory`, `archived`.
        - `delete_node`: `node_id` (removes claim file and cleans up all incident edges).
        - `add_edge` / `remove_edge`: `source`, `target`, `kind` (`supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites`), optional `valence`, `note`.
          Edge staleness directionality: `source --depends_on/assumes/derived_from/valid_in--> target` propagates staleness `target -> source`; `source --supports--> target` propagates `source -> target`; `figure --visualizes--> claim` propagates `claim -> figure`; `new_claim --supersedes--> old_claim`.
        - `merge`: `source_ids`, `target_id`, optional `title`, `summary`, `statement`, `kind`, `priority`, `cluster`.
        - `split`: `source_id`, `new_nodes` (`[{"id": "...", "title": "...", "summary": "...", "statement": "..."}]`).
        - `supersede`: `old_id`, `new_id`, optional `new_node`, `note`.
        - `recluster`: `node_ids`, `cluster`, optional `color`.
        """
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
                if op_dict.get("op") == "update_node" and isinstance(op_dict.get("fields"), Mapping):
                    fields_map = op_dict["fields"]
                    if (
                        "title" in fields_map
                        and fields_map["title"] is not None
                        and (not isinstance(fields_map["title"], str) or not fields_map["title"].strip())
                    ):
                        raise ValueError(
                            f"operations[{idx}].fields.title must be a non-empty string."
                        )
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
