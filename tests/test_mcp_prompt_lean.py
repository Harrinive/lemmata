"""Behavioral tests for lean prompt/MCP budgets and pending-proposal mutation warnings."""

from __future__ import annotations

import asyncio
import json
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import ClaimKind, ClaimNode, ConventionLock, EpistemicStatus, save_conventions
from lemmata_kg import (
    KnowledgeGraphEngine,
    analyze_knowledge_graph,
    compute_research_frontier,
)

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
        assert "1 focused panel" not in lowered
        assert "dedicated figure(s)/claim" in lowered
        assert "1 quantity/unit per y-axis" in lowered
        assert "stack coupled subplots" in lowered
        assert "no mixed/twin axes" in lowered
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
    assert "1 slide/claim" in tools_by_name["record_claims"].lower()
    assert "run_id/receipt" in tools_by_name["record_claims"].lower()
    assert "capstone" in tools_by_name["record_claims"].lower()
    assert "slide summary" in tools_by_name["record_claims"].lower()
    assert "takeaway" in tools_by_name["record_claims"].lower()
    assert "omit plot filenames" in tools_by_name["record_claims"].lower()
    assert "don't recite plotted numbers" in tools_by_name["record_claims"].lower()
    assert "1 focused panel" not in tools_by_name["log_study_run"].lower()
    assert "dedicated figure(s)/claim" in tools_by_name["log_study_run"].lower()
    assert "1 quantity/y-axis" in tools_by_name["log_study_run"].lower()
    assert "no mixed/twin axes" in tools_by_name["log_study_run"].lower()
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
        assert "1 slide/step" in lowered
        assert "run_id/receipt" in lowered
        assert "promote in place" in lowered
        assert "split linked claims" in lowered
        assert "capstone" in lowered
        assert "umbrella" in lowered
        assert "claims stay draft" in lowered
        assert "--claim" in text
        assert "print `[i/N] <stage>`" in text
        assert "spawn fresh subagents" in lowered
    corpus_lower = corpus.lower()
    assert "claims stay `draft`" in corpus_lower
    assert "planned sweeps start as `question`" in corpus_lower
    assert "1 slide/step per claim" in corpus_lower
    assert "1 quantity/y-axis" in corpus_lower
    assert "no mixed/twin axes" in corpus_lower
    assert "capstone" in corpus_lower
    assert "umbrella" in corpus_lower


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
    assert "1 slide/step per claim" in curator_lower
    assert "capstone" in curator_lower and "umbrella" in curator_lower

    stage3 = _build_stage3_editor_prompt(CorpusInventory(workspace_root="/tmp", families=[]), []).lower()
    referee = _build_cold_referee_prompt([], GraphStructureAudit(workspace_root="/tmp"), [], []).lower()
    pruner = _build_stage4_pruner_prompt([], GraphStructureAudit(workspace_root="/tmp"), []).lower()
    assert "axes" in stage3 and "jargon" in stage3
    assert "uncaptioned_figure_claim_ids" in referee
    assert "uncaptioned_figure_claim_ids" in pruner


def _write_minimal_png(path: Path, width: int = 16, height: int = 12) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_scanlines = b"".join(b"\x00" + b"\x18\x48\x88" * width for _ in range(height))
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_scanlines))
        + _chunk(b"IEND", b"")
    )
    return path


def _setup_verified_sweep_workspace(
    tmp_path: Path,
    *,
    run_id: str,
    figure_captions: dict[str, str],
) -> tuple[dict[str, Any], str]:
    save_conventions(ConventionLock(), tmp_path / "lemmata" / "conventions.yaml")
    script = tmp_path / "scripts" / "sweep.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(
        '"""Drive sweep driver measuring spectral gap onset and scaling exponents."""\n\n'
        "def compute_observables(drive: float, cutoff: int) -> dict[str, float]:\n"
        "    gap = max(0.0, 1.0 - 0.88 * drive) + 1.0 / (cutoff * cutoff)\n"
        "    slope = -0.5 + 0.05 / cutoff\n"
        "    return {'gap_min': gap, 'slope': slope, 'drive_crit': 1.0 / 0.88}\n",
        encoding="utf-8",
    )
    assert script.stat().st_size >= 200
    for rel in figure_captions:
        _write_minimal_png(tmp_path / rel)

    mcp_srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools: dict[str, Any] = {name: t.fn for name, t in mcp_srv._tool_manager._tools.items()}

    run_res = tools["log_study_run"](
        run_id=run_id,
        name="drive_sweep",
        study="Drive Sweep",
        scientific_intent="Measure spectral gap closing and scaling across drive amplitude.",
        physical_params={"drive_max": 1.5},
        numerical_params={"cutoff": 60},
        observables={"gap_min": 0.12, "slope": -0.499},
        figures=list(figure_captions.keys()),
        figure_captions=figure_captions,
        source_files=["scripts/sweep.py"],
        workspace=str(tmp_path),
    )
    assert "error" not in run_res

    verify_res = tools["verify_physics"](
        workspace=str(tmp_path),
        contract_id=f"verify-{run_id}",
        metrics={"gap_min": 0.12, "slope": -0.499},
        convergence_values=[0.1225, 0.1206, 0.1202],
        convergence_cutoffs=[20, 40, 60],
        convergence_tol=1e-2,
        source_files=["scripts/sweep.py"],
        run_id=run_id,
    )
    assert verify_res["receipt"]["passed"] is True
    return tools, str(verify_res["receipt"]["receipt_id"])


@pytest.mark.unit
def test_multistep_question_decomposition_promotes_capstone_sharing_receipt(
    tmp_path: Path,
) -> None:
    run_id = "run-chain-01"
    captions = {
        "figs/threshold.png": "Spectral gap (dimensionless) vs drive amplitude showing critical onset; cutoff 60.",
        "figs/slope.png": "Log-log decay rate vs excess drive showing inverse square-root slope; cutoff 60.",
        "figs/capstone.png": "Combined phase boundary and scaling regime vs drive amplitude; cutoff 60.",
    }
    tools, receipt_id = _setup_verified_sweep_workspace(
        tmp_path, run_id=run_id, figure_captions=captions
    )

    open_q = tools["record_claims"](
        claims=[
            {
                "id": "Q-01",
                "kind": "question",
                "title": "Does the spectral gap close across the drive sweep?",
                "summary": "Open sweep testing threshold onset and post-threshold scaling.",
                "statement": "Planned sweep testing whether the spectral gap closes and how its post-threshold scaling behaves.",
                "priority": "supporting",
                "cluster": "Gap Scaling",
                "artifacts": [{"file": "scripts/sweep.py", "role": "script"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert open_q["warnings"] == []

    resolved = tools["record_claims"](
        claims=[
            {
                "id": "C-STEP1",
                "kind": "numeric",
                "title": "Spectral gap closes above critical drive",
                "summary": "The spectral gap vanishes at the critical drive amplitude.",
                "statement": "Across the converged sweep, the spectral gap decreases monotonically and vanishes at the critical drive threshold.",
                "priority": "supporting",
                "cluster": "Gap Scaling",
                "run_id": run_id,
                "receipt_id": receipt_id,
                "artifacts": [
                    {"file": "scripts/sweep.py", "role": "script"},
                    {"file": "figs/threshold.png", "label": captions["figs/threshold.png"]},
                ],
            },
            {
                "id": "C-STEP2",
                "kind": "numeric",
                "title": "Post-threshold decay follows square-root scaling",
                "summary": "Above threshold the gap closure obeys inverse square-root scaling.",
                "statement": "Beyond the onset threshold, the converged sweep matches an inverse square-root scaling exponent without drift across cutoffs.",
                "priority": "supporting",
                "cluster": "Gap Scaling",
                "run_id": run_id,
                "receipt_id": receipt_id,
                "artifacts": [
                    {"file": "scripts/sweep.py", "role": "script"},
                    {"file": "figs/slope.png", "label": captions["figs/slope.png"]},
                ],
                "edges": [{"target": "C-STEP1", "kind": "depends_on"}],
            },
            {
                "id": "Q-01",
                "kind": "numeric",
                "title": "Drive sweep closes the gap with square-root scaling",
                "summary": "The drive sweep closes the gap at threshold with square-root scaling.",
                "statement": "Combining the threshold onset and post-threshold exponent establishes continuous gap closure across the drive sweep.",
                "priority": "core",
                "cluster": "Gap Scaling",
                "run_id": run_id,
                "receipt_id": receipt_id,
                "artifacts": [
                    {"file": "scripts/sweep.py", "role": "script"},
                    {"file": "figs/capstone.png", "label": captions["figs/capstone.png"]},
                ],
                "edges": [
                    {"target": "C-STEP1", "kind": "depends_on"},
                    {"target": "C-STEP2", "kind": "depends_on"},
                ],
            },
        ],
        workspace=str(tmp_path),
    )

    assert resolved["warnings"] == []
    assert resolved["claim_effects"]["C-STEP1"]["receipt_id"] == receipt_id
    assert resolved["claim_effects"]["C-STEP2"]["receipt_id"] == receipt_id
    assert resolved["claim_effects"]["Q-01"]["receipt_id"] == receipt_id

    eng = KnowledgeGraphEngine(tmp_path)
    promoted = eng.get_node("Q-01")
    assert promoted is not None and promoted.kind == ClaimKind.NUMERIC
    for cid in ("C-STEP1", "C-STEP2", "Q-01"):
        node = eng.get_node(cid)
        assert node is not None
        assert any(
            a.role == "verification_receipt" and receipt_id in (a.file or "")
            for a in node.artifacts
        )

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.issues == []

    frontier = compute_research_frontier(tmp_path)
    assert "Q-01" not in {item.claim_id for item in frontier.explore_queue}


@pytest.mark.unit
def test_parallel_split_claims_supersede_question_and_share_receipt(
    tmp_path: Path,
) -> None:
    run_id = "run-par-01"
    captions = {
        "figs/thermal.png": "Thermal relaxation rate (Hz) vs temperature showing Bose activation; cutoff 60.",
        "figs/quasiparticle.png": "Tunneling loss rate (Hz) vs temperature showing low-T floor; cutoff 60.",
    }
    tools, receipt_id = _setup_verified_sweep_workspace(
        tmp_path, run_id=run_id, figure_captions=captions
    )

    open_q = tools["record_claims"](
        claims=[
            {
                "id": "Q-01",
                "kind": "question",
                "title": "Which mechanism limits relaxation across temperature?",
                "summary": "Open parallel audit of thermal and tunneling loss channels.",
                "statement": "Planned sweep comparing thermal activation against tunneling loss across the temperature range.",
                "priority": "supporting",
                "cluster": "Loss Channels",
                "artifacts": [{"file": "scripts/sweep.py", "role": "script"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert open_q["warnings"] == []

    resolved = tools["record_claims"](
        claims=[
            {
                "id": "C-MECH1",
                "kind": "numeric",
                "title": "Thermal activation limits high-temperature relaxation",
                "summary": "Thermal population dominates relaxation above the crossover temperature.",
                "statement": "At elevated temperature, the converged sweep tracks exponential thermal activation as the dominant loss channel.",
                "priority": "core",
                "cluster": "Loss Channels",
                "run_id": run_id,
                "receipt_id": receipt_id,
                "artifacts": [
                    {"file": "scripts/sweep.py", "role": "script"},
                    {"file": "figs/thermal.png", "label": captions["figs/thermal.png"]},
                ],
                "edges": [{"target": "Q-01", "kind": "supersedes"}],
            },
            {
                "id": "C-MECH2",
                "kind": "numeric",
                "title": "Tunneling floor limits low-temperature relaxation",
                "summary": "A temperature-independent tunneling floor sets low-temperature loss.",
                "statement": "Below the crossover temperature, relaxation saturates at a finite tunneling floor independent of thermal population.",
                "priority": "supporting",
                "cluster": "Loss Channels",
                "run_id": run_id,
                "receipt_id": receipt_id,
                "artifacts": [
                    {"file": "scripts/sweep.py", "role": "script"},
                    {"file": "figs/quasiparticle.png", "label": captions["figs/quasiparticle.png"]},
                ],
                "edges": [{"target": "Q-01", "kind": "supersedes"}],
            },
        ],
        workspace=str(tmp_path),
    )

    assert resolved["warnings"] == []
    assert resolved["claim_effects"]["C-MECH1"]["receipt_id"] == receipt_id
    assert resolved["claim_effects"]["C-MECH2"]["receipt_id"] == receipt_id
    assert resolved["claim_effects"]["Q-01"]["status"] == "superseded"
    assert resolved["claim_effects"]["Q-01"]["priority"] == "archived"

    eng = KnowledgeGraphEngine(tmp_path)
    retired_q = eng.get_node("Q-01")
    assert retired_q is not None
    assert retired_q.status == EpistemicStatus.SUPERSEDED
    assert retired_q.priority.value == "archived"

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.issues == []

    frontier = compute_research_frontier(tmp_path)
    assert "Q-01" not in {item.claim_id for item in frontier.explore_queue}


@pytest.mark.unit
def test_unresolved_umbrella_question_stays_open_in_explore_queue(
    tmp_path: Path,
) -> None:
    run_id = "run-umb-01"
    captions = {
        "figs/weak_drive.png": "Response amplitude (dimensionless) vs drive in the weak-drive regime; cutoff 60.",
    }
    tools, receipt_id = _setup_verified_sweep_workspace(
        tmp_path, run_id=run_id, figure_captions=captions
    )

    recorded = tools["record_claims"](
        claims=[
            {
                "id": "Q-UMB",
                "kind": "question",
                "title": "How does response scale across weak and strong drives?",
                "summary": "Umbrella question covering both weak-drive and strong-drive scaling.",
                "statement": "Open umbrella question spanning linear weak-drive response and nonlinear strong-drive breakdown.",
                "priority": "supporting",
                "cluster": "Drive Regimes",
                "artifacts": [{"file": "scripts/sweep.py", "role": "script"}],
            },
            {
                "id": "C-WEAK",
                "kind": "numeric",
                "title": "Weak-drive response remains linear below threshold",
                "summary": "In the weak-drive regime, response grows linearly with drive amplitude.",
                "statement": "The converged weak-drive sweep confirms linear scaling below threshold, addressing the weak-drive half of the umbrella question.",
                "priority": "core",
                "cluster": "Drive Regimes",
                "run_id": run_id,
                "receipt_id": receipt_id,
                "artifacts": [
                    {"file": "scripts/sweep.py", "role": "script"},
                    {"file": "figs/weak_drive.png", "label": captions["figs/weak_drive.png"]},
                ],
                "edges": [{"target": "Q-UMB", "kind": "supports"}],
            },
            {
                "id": "Q-STRONG",
                "kind": "question",
                "title": "Where does strong-drive nonlinear breakdown begin?",
                "summary": "Open sub-question targeting the unmeasured strong-drive regime.",
                "statement": "Follow-up sweep needed to locate the onset of strong-drive nonlinear breakdown.",
                "priority": "supporting",
                "cluster": "Drive Regimes",
                "artifacts": [{"file": "scripts/sweep.py", "role": "script"}],
                "edges": [{"target": "Q-UMB", "kind": "depends_on"}],
            },
        ],
        workspace=str(tmp_path),
    )

    assert recorded["warnings"] == []
    assert recorded["claim_effects"]["C-WEAK"]["receipt_id"] == receipt_id

    audit = analyze_knowledge_graph(tmp_path, include_corpus_coverage=False)
    assert audit.issues == []

    frontier = compute_research_frontier(tmp_path)
    explore_by_id = {item.claim_id: item for item in frontier.explore_queue}
    assert "Q-UMB" in explore_by_id
    assert explore_by_id["Q-UMB"].reason == "open_question"


