"""Behavioral tests for lean prompt/MCP budgets and pending-proposal mutation warnings."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import ClaimKind, ClaimNode, EpistemicStatus
from lemmata_kg import KnowledgeGraphEngine

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.unit
def test_prompts_and_mcp_schemas_stay_within_lean_byte_budgets(tmp_path: Path) -> None:
    agents_b = (REPO_ROOT / "templates" / "AGENTS.md").stat().st_size
    ctx_b = (REPO_ROOT / "plugins" / "lemmata" / "prompts" / "physics_context.md").stat().st_size
    skill_b = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "SKILL.md").stat().st_size
    corpus_path = REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "corpus.md"

    assert corpus_path.is_file()
    assert agents_b <= 1_600
    assert ctx_b <= 2_300
    assert skill_b <= 2_600
    assert (agents_b + ctx_b + skill_b) <= 6_500

    srv_local = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools_local = asyncio.run(srv_local.list_tools())
    knowledge_tool_names = {
        "record_claim",
        "record_claims_batch",
        "propose_knowledge_refactor",
        "query_knowledge",
        "recover_pending_batch",
        "survey_research_corpus",
        "audit_knowledge_structure",
    }
    instr_bytes = len((srv_local.instructions or "").encode("utf-8"))
    knowledge_bytes = instr_bytes + sum(
        len(
            json.dumps(
                t.model_dump(mode="json", exclude_none=True), separators=(",", ":")
            ).encode("utf-8")
        )
        for t in tools_local
        if t.name in knowledge_tool_names
    )
    assert instr_bytes <= 500
    assert knowledge_bytes <= 18_500

    local_bytes = instr_bytes + sum(
        len(
            json.dumps(
                t.model_dump(mode="json", exclude_none=True), separators=(",", ":")
            ).encode("utf-8")
        )
        for t in tools_local
    )
    assert local_bytes <= 30_000

    # Invalid calls still return actionable boundary hints
    tools_map: dict[str, Any] = srv_local._tool_manager._tools
    bad_claim = tools_map["record_claim"].fn(
        title="Bad kind",
        statement="Statement.",
        kind="not_a_kind",
        workspace=str(tmp_path),
    )
    assert "error" in bad_claim
    assert "assumption|analytic|numeric|question" in bad_claim["hint"]

    bad_pr = tools_map["propose_knowledge_refactor"].fn(
        title="Empty ops",
        rationale="Testing hint.",
        operations=[],
        workspace=str(tmp_path),
    )
    assert "error" in bad_pr
    assert "update_node" in bad_pr["hint"]
    assert "supersedes" in bad_pr["hint"]


@pytest.mark.unit
def test_record_claim_and_batch_warn_when_mutating_claim_with_pending_proposal(
    tmp_path: Path,
) -> None:
    mcp_srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools: dict[str, Any] = mcp_srv._tool_manager._tools

    # Create two unprotected draft claims via record_claim
    c1 = tools["record_claim"].fn(
        claim_id="C-01",
        title="Initial ionization threshold",
        statement="Initial threshold at 7.2 GHz.",
        workspace=str(tmp_path),
    )
    c2 = tools["record_claim"].fn(
        claim_id="C-02",
        title="Unrelated dispersive shift",
        statement="Low-power shift.",
        workspace=str(tmp_path),
    )
    assert "pending_proposal_warning" not in c1
    assert "pending_proposal_warning" not in c2

    # Queue a pending Knowledge PR referencing C-01
    pr = tools["propose_knowledge_refactor"].fn(
        title="Refine C-01 statement",
        rationale="Add dense n_g audit caveat.",
        operations=[
            {
                "op": "update_node",
                "node_id": "C-01",
                "fields": {"append_statement": "Dense 21-point check pending."},
            }
        ],
        workspace=str(tmp_path),
    )
    proposal_id = pr["proposal_id"]
    assert proposal_id

    # Direct mutation to C-01 via record_claim surfaces concise pending_proposal_warning
    upd_c1 = tools["record_claim"].fn(
        claim_id="C-01",
        title="Initial ionization threshold",
        statement="Updated threshold directly while PR pending.",
        workspace=str(tmp_path),
    )
    assert "error" not in upd_c1
    assert "pending_proposal_warning" in upd_c1
    assert "C-01" in upd_c1["pending_proposal_warning"]
    assert proposal_id in upd_c1["pending_proposal_warning"]

    # Direct mutation to unrelated C-02 does NOT warn
    upd_c2 = tools["record_claim"].fn(
        claim_id="C-02",
        title="Unrelated dispersive shift",
        statement="Refined low-power shift.",
        workspace=str(tmp_path),
    )
    assert "pending_proposal_warning" not in upd_c2

    # Direct batch mutation to C-01 surfaces pending_proposal_warning; routing a protected
    # claim to a brand-new proposal does not self-warn on that new proposal.
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="A-LOCKED",
            kind=ClaimKind.ASSUMPTION,
            status=EpistemicStatus.VERIFIED,
            title="Locked Hamiltonian",
            statement="Verified transmon Hamiltonian.",
            user_locked=True,
        ),
        actor="human",
    )
    batch_res = tools["record_claims_batch"].fn(
        claims=[
            {
                "id": "C-01",
                "title": "Initial ionization threshold",
                "statement": "Second direct edit in batch.",
            },
            {
                "id": "A-LOCKED",
                "title": "Locked Hamiltonian",
                "statement": "Attempt to extend locked assumption.",
            },
        ],
        workspace=str(tmp_path),
    )
    assert "C-01" in batch_res["updated"]
    assert len(batch_res["routed_to_proposals"]) == 1
    new_pr_id = batch_res["routed_to_proposals"][0]["proposal_id"]
    assert "pending_proposal_warning" in batch_res
    assert "C-01" in batch_res["pending_proposal_warning"]
    assert proposal_id in batch_res["pending_proposal_warning"]
    assert new_pr_id not in batch_res["pending_proposal_warning"]
    assert any(proposal_id in w for w in batch_res["warnings"])

    # Batch touching ONLY an unrelated claim emits no pending_proposal_warning
    clean_batch = tools["record_claims_batch"].fn(
        claims=[
            {
                "id": "C-02",
                "title": "Unrelated dispersive shift",
                "statement": "Clean batch update.",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "pending_proposal_warning" not in clean_batch
