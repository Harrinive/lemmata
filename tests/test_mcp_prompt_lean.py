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
    ctx_b = (REPO_ROOT / "plugins" / "lemmata" / "prompts" / "physics_context.md").stat().st_size
    skill_b = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "SKILL.md").stat().st_size
    corpus_path = REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "corpus.md"

    assert corpus_path.is_file()
    corpus_b = corpus_path.stat().st_size
    assert ctx_b <= 2_100
    assert skill_b <= 2_300
    assert (ctx_b + skill_b) <= 4_400
    assert (ctx_b + skill_b + corpus_b) <= 6_600

    srv_local = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools_local = asyncio.run(srv_local.list_tools())
    assert len(tools_local) == 9
    knowledge_tool_names = {
        "record_claims",
        "propose_knowledge_refactor",
        "query_knowledge",
        "survey_research_corpus",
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
    assert instr_bytes <= 400
    assert knowledge_bytes <= 10_000

    local_bytes = instr_bytes + sum(
        len(
            json.dumps(
                t.model_dump(mode="json", exclude_none=True), separators=(",", ":")
            ).encode("utf-8")
        )
        for t in tools_local
    )
    assert local_bytes <= 16_000

    record_claims_tool = next(t for t in tools_local if t.name == "record_claims")
    claim_id_schema = (
        record_claims_tool.input_schema["$defs"]["ClaimInput"]["properties"]["id"]
    )
    assert "<=16 chars" in claim_id_schema["description"]
    assert "omit" in claim_id_schema["description"].lower()

    # Invalid calls still return actionable boundary hints
    tools_map: dict[str, Any] = srv_local._tool_manager._tools
    bad_claim = tools_map["record_claims"].fn(
        claims=[{"title": "Bad kind", "statement": "Statement.", "kind": "not_a_kind"}],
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

    # Create two unprotected draft claims via record_claims
    c1 = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-01",
                "title": "Initial ionization threshold",
                "statement": "Initial threshold at 7.2 GHz.",
            }
        ],
        workspace=str(tmp_path),
    )
    c2 = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-02",
                "title": "Unrelated dispersive shift",
                "statement": "Low-power shift.",
            }
        ],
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

    # Direct single-claim mutation to C-01 via record_claims surfaces concise pending_proposal_warning
    upd_c1 = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-01",
                "title": "Initial ionization threshold",
                "statement": "Updated threshold directly while PR pending.",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in upd_c1
    assert "pending_proposal_warning" in upd_c1
    assert "C-01" in upd_c1["pending_proposal_warning"]
    assert proposal_id in upd_c1["pending_proposal_warning"]

    # Direct mutation to unrelated C-02 does NOT warn
    upd_c2 = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-02",
                "title": "Unrelated dispersive shift",
                "statement": "Refined low-power shift.",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "pending_proposal_warning" not in upd_c2

    # Direct multi-claim mutation to C-01 surfaces pending_proposal_warning; routing a protected
    # claim to a brand-new proposal does not self-warn on that new proposal.
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="A-LOCKED",
            kind=ClaimKind.ASSUMPTION,
            status=EpistemicStatus.ACCEPTED,
            title="Locked Hamiltonian",
            statement="Verified transmon Hamiltonian.",
            user_locked=True,
        ),
        actor="human",
    )
    batch_res = tools["record_claims"].fn(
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
    clean_batch = tools["record_claims"].fn(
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


@pytest.mark.unit
def test_record_claim_and_batch_emit_actionable_stripped_artifact_hints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lemmata_cli import mcp_schemas

    # Isolate from earlier tests in the same process that may have called `ground_citation`
    monkeypatch.setattr(mcp_schemas, "_CITATION_CACHE", {})

    script = tmp_path / "scripts" / "sweep.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("line1 = 1\nline2 = 2\nline3 = 3\n", encoding="utf-8")
    bin_file = tmp_path / "runs" / "out.h5"
    bin_file.parent.mkdir(parents=True, exist_ok=True)
    bin_file.write_bytes(b"\x89HDF\r\n\x1a\n\xff\xfe")

    mcp_srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools: dict[str, Any] = mcp_srv._tool_manager._tools

    # 1. Valid script line range + arXiv DataCite DOI normalize cleanly without hints
    ok = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-OK",
                "title": "Valid artifact claim",
                "statement": "Takeaway.\n\n- Metric converged.",
                "artifacts": [
                    {"file": "scripts/sweep.py", "line_start": 1, "line_end": 3, "role": "script"},
                    {"doi": "10.48550/arxiv.2402.06615", "label": "Dumas et al. (2024)"},
                ],
            }
        ],
        workspace=str(tmp_path),
    )
    assert ok["stripped_artifacts"] == []
    assert "stripped_artifact_details" not in ok
    assert "stripped_artifacts_hint" not in ok
    eng = KnowledgeGraphEngine(tmp_path)
    saved_ok = eng.get_node("C-OK")
    assert saved_ok is not None
    assert any(a.arxiv_id == "2402.06615" for a in saved_ok.artifacts)

    # 2. Stale line_end (exceeds file length), missing file, binary with line range, ungrounded label,
    #    while a Crossref DOI artifact is preserved as a grounded citation.
    bad = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-BAD",
                "title": "Stale script range claim",
                "statement": "Takeaway.",
                "artifacts": [
                    {"file": "scripts/sweep.py", "line_start": 1, "line_end": 12, "role": "script"},
                    {"file": "scripts/missing.py", "role": "script"},
                    {"file": "runs/out.h5", "line_start": 1, "line_end": 2, "role": "data"},
                    {"doi": "https://doi.org/10.1103/PhysRevA.76.042319", "label": "Koch et al. (2007)"},
                    {"label": "Orphan note"},
                ],
            }
        ],
        workspace=str(tmp_path),
    )
    assert set(bad["stripped_artifacts"]) == {
        "scripts/sweep.py",
        "scripts/missing.py",
        "runs/out.h5",
    }
    by_art = {d["artifact"]: d["reason"] for d in bad["stripped_artifact_details"]}
    assert "exceeds file length (3 lines)" in by_art["scripts/sweep.py"]
    assert "line_end <= 3" in by_art["scripts/sweep.py"]
    assert "does not exist" in by_art["scripts/missing.py"]
    assert "non-UTF-8" in by_art["runs/out.h5"]
    assert "missing grounding pointer" in by_art["Orphan note"]
    assert "3 lines" in bad["stripped_artifacts_hint"]
    saved_bad = eng.get_node("C-BAD")
    assert saved_bad is not None
    assert any(
        a.doi == "10.1103/PhysRevA.76.042319" and a.role == "citation"
        for a in saved_bad.artifacts
    )

    # 3. Multi-claim path also surfaces actionable warnings and stripped_artifacts_hint
    batch = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-BATCH",
                "title": "Batch stale line range",
                "statement": "Takeaway.",
                "artifacts": [
                    {"file": "scripts/sweep.py", "line_start": 2, "line_end": 9},
                    {"file": "../outside.py"},
                ],
            }
        ],
        workspace=str(tmp_path),
    )
    assert set(batch["stripped_artifacts"]) == {"scripts/sweep.py", "../outside.py"}
    assert any("exceeds file length (3 lines)" in w for w in batch["warnings"])
    assert any("path traversal" in w for w in batch["warnings"])
    assert "stripped_artifacts_hint" in batch
    assert "line_end <= 3" in batch["stripped_artifacts_hint"]


@pytest.mark.unit
def test_prompts_and_mcp_enforce_slide_prose_canon_and_parent_study_plotting(
    tmp_path: Path,
) -> None:
    ctx = (REPO_ROOT / "plugins" / "lemmata" / "prompts" / "physics_context.md").read_text(
        encoding="utf-8"
    )
    skill = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "SKILL.md").read_text(
        encoding="utf-8"
    )

    for text in (ctx, skill):
        lowered = text.lower()
        assert "model" in lowered and "diagnostics" in lowered
        assert "schematics" in lowered and "highlights" in lowered
        assert "stage-by-stage" in lowered
        assert "summary" in lowered
        assert "statement" in lowered
        assert "standard physics" in lowered
        assert "1 focused panel/claim" in lowered
        assert "shared png" in lowered
        assert "--plot-only" in lowered
        assert "make figures" in lowered
        assert "ruled-out models/regimes" in lowered
        assert "stdout/json" in lowered
        assert "takeaway" in lowered
        assert "omit plot filenames" in lowered
        assert "don't recite plotted numbers" in lowered

    assert "inspect_studies" in ctx and "polling" in ctx
    assert "inspect_studies" in skill and "polling" in skill

    srv_local = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools_by_name = {t.name: t.description or "" for t in asyncio.run(srv_local.list_tools())}
    assert "stage-by-stage" in tools_by_name["record_claims"].lower()
    assert "slide summary" in tools_by_name["record_claims"].lower()
    assert "takeaway" in tools_by_name["record_claims"].lower()
    assert "omit plot filenames" in tools_by_name["record_claims"].lower()
    assert "don't recite plotted numbers" in tools_by_name["record_claims"].lower()
    assert "1 focused panel per claim" in tools_by_name["log_study_run"].lower()
    assert "--plot-only" in tools_by_name["log_study_run"].lower()

    all_surface = "\n".join([ctx, skill, *tools_by_name.values()])
    for bad_path in ("/Users/", "/home/"):
        assert bad_path not in all_surface


@pytest.mark.unit
def test_prompts_require_question_first_sweeps_and_progress_lines() -> None:
    ctx = (REPO_ROOT / "plugins" / "lemmata" / "prompts" / "physics_context.md").read_text(
        encoding="utf-8"
    )
    skill = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    corpus = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "corpus.md").read_text(
        encoding="utf-8"
    )
    for text in (ctx, skill):
        lowered = text.lower()
        assert "draft working claims" not in lowered
        assert "open `question` cards for planned sweeps" in lowered
        assert "promote 1-to-1 `question` in place" in lowered
        assert "umbrella questions" in lowered
        assert "claims stay draft" in lowered
        assert "--claim" in text
        assert "print `[i/N] <stage>`" in text
        assert "spawn fresh subagents" in lowered
    corpus_lower = corpus.lower()
    assert "claims stay `draft`" in corpus_lower
    assert "planned sweeps start as `question`" in corpus_lower


@pytest.mark.unit
def test_prompts_cover_model_ic_premise_revision_and_edge_removal() -> None:
    ctx = (REPO_ROOT / "plugins" / "lemmata" / "prompts" / "physics_context.md").read_text(
        encoding="utf-8"
    )
    skill = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    corpus = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "corpus.md").read_text(
        encoding="utf-8"
    )
    for text in (ctx, skill):
        lowered = text.lower()
        assert "model/ic/premise change" in lowered
        assert "true old-regime diagnostics" in lowered
        assert "remove:true" in lowered
        assert "backtracks.md" in lowered
    assert "superseded/refuted premise" in corpus.lower()
    assert "remove:true" in corpus.lower()


@pytest.mark.unit
def test_prompts_and_mcp_enforce_self_contained_figures_captions_and_plain_definitions(
    tmp_path: Path,
) -> None:
    from lemmata_kg.curator import _CURATOR_SYSTEM_PROMPT
    from lemmata_kg.organizer import CorpusInventory, GraphStructureAudit
    from lemmata_kg.synthesizer import (
        _build_cold_referee_prompt,
        _build_stage3_editor_prompt,
        _build_stage4_pruner_prompt,
    )

    ctx = (REPO_ROOT / "plugins" / "lemmata" / "prompts" / "physics_context.md").read_text(
        encoding="utf-8"
    )
    skill = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    corpus = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "corpus.md").read_text(
        encoding="utf-8"
    )

    for text in (ctx, skill):
        lowered = text.lower()
        assert "figure_captions" in lowered
        assert "axes" in lowered
        assert "controls" in lowered or "denominators" in lowered
        assert "jargon" in lowered or "shorthand" in lowered
        assert "raw code" in lowered or "code keys" in lowered or "code ids" in lowered

    corpus_lower = corpus.lower()
    assert "label" in corpus_lower and "axes" in corpus_lower
    assert "jargon" in corpus_lower or "shorthand" in corpus_lower

    srv_local = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools_by_name = {t.name: t.description or "" for t in asyncio.run(srv_local.list_tools())}
    assert "figure_captions" in tools_by_name["log_study_run"].lower()
    assert "caption" in tools_by_name["record_claims"].lower() or "label" in tools_by_name["record_claims"].lower()

    curator_lower = _CURATOR_SYSTEM_PROMPT.lower()
    assert "axes" in curator_lower and "caption" in curator_lower

    stage3 = _build_stage3_editor_prompt(CorpusInventory(workspace_root="/tmp", families=[]), []).lower()
    referee = _build_cold_referee_prompt([], GraphStructureAudit(workspace_root="/tmp"), [], []).lower()
    pruner = _build_stage4_pruner_prompt([], GraphStructureAudit(workspace_root="/tmp"), []).lower()
    assert "axes" in stage3 and "jargon" in stage3
    assert "uncaptioned_figure_claim_ids" in referee
    assert "uncaptioned_figure_claim_ids" in pruner


