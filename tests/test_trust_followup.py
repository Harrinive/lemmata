import json
import tempfile
from pathlib import Path

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    AgentInvocationResult,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ConventionLock,
    LoopConfig,
    VerificationContract,
    save_conventions,
)
from lemmata_core import EpistemicStatus as S
from lemmata_kg import KnowledgeGraphEngine, run_single_cycle
from lemmata_kg.curator import run_stage_a
from lemmata_verify import PhysicsVerificationGate


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setenv("LEMMATA_LOG_DIR", "off")
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz"),
        tmp_path / "lemmata" / "conventions.yaml",
    )
    (tmp_path / "proof.md").write_text("Local proof\n")
    return tmp_path


def record(ws, cid="N", **kw):
    return (
        build_workbench_mcp_server(ws)
        ._tool_manager._tools["record_claims"]
        .fn(
            claims=[
                {
                    "id": cid,
                    "title": cid,
                    "statement": "Observed numerical value",
                    "kind": "numeric",
                    "status": "verified",
                    **kw,
                }
            ],
            workspace=str(ws),
        )
    )


def receipt(ws, run="r", **kw):
    return PhysicsVerificationGate(ws).verify_contract(
        VerificationContract(contract_id="c", title="C"), run_id=run, **kw
    )


def answer(verdict="verified"):
    return AgentInvocationResult(
        0,
        json.dumps(dict(verdict=verdict, rationale="Inspected evidence", missing_checks=[])),
        "",
        0,
    )


def node(cid="A", status=S.PROPOSED):
    return ClaimNode(
        id=cid,
        title=cid,
        kind=ClaimKind.ANALYTIC,
        status=status,
        artifacts=[ArtifactRef(file="proof.md")],
    )


def test_custom_contract_conventions_survive_stage_a(ws):
    save_conventions(ConventionLock(hbar="1", frequency_unit="MHz"), ws / "custom.yaml")
    r = PhysicsVerificationGate(ws).verify_contract(
        VerificationContract(contract_id="c", title="C", conventions_file="custom.yaml"),
        metrics={"x": 0.5},
        run_id="r",
    )
    rec = record(ws, run_id="r", receipt_id=r.receipt_id)
    assert rec["created"] == ["N"]
    assert KnowledgeGraphEngine(ws).get_node("N").status == S.PROPOSED
    run_single_cycle(
        ws,
        LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="N"),
        runner=lambda *args: AgentInvocationResult(0, "No changes", "", 0),
        verifier_runner=lambda *args: answer(),
        system_context="",
    )
    run_stage_a(ws)
    assert KnowledgeGraphEngine(ws).get_node("N").status == S.VERIFIED


@pytest.mark.parametrize("verdict", ["refuted", "needs_revision"])
def test_existing_verified_target_rejected_without_worker_write(ws, verdict):
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(node(status=S.VERIFIED), actor="human")
    out = run_single_cycle(
        ws,
        LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="A"),
        runner=lambda *a: AgentInvocationResult(0, "No changes", "", 0),
        verifier_runner=lambda *a: answer(verdict),
        system_context="",
    )
    assert out.verifier_verdict == verdict
    assert eng.get_node("A").status != S.VERIFIED


def test_cycle_cleanup_after_worker_exception(ws):
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(node())

    def worker(*a):
        raise RuntimeError("runner error")

    with pytest.raises(RuntimeError, match="runner error"):
        run_single_cycle(ws, LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="A"), runner=worker, system_context="")
    cycle = eng.begin_review_cycle()
    eng.finish_review_cycle("wrong")
    assert eng.pending_review_claims(cycle) == {}
    eng.finish_review_cycle(cycle)
    assert not (ws / ".lemmata/review_cycle.json").exists()


def test_setup_failure_releases_review_owner(ws):
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(node())
    (ws / ".lemmata/activity.json").mkdir(parents=True)
    with pytest.raises(OSError):
        run_single_cycle(
            ws, LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="A"), runner=lambda *a: answer(), system_context=""
        )
    assert not (ws / ".lemmata/review_cycle.json").exists()


@pytest.mark.parametrize("kind", ["analytic", "numeric"])
def test_source_edit_inside_reviewer_blocks_publication(ws, kind):
    eng = KnowledgeGraphEngine(ws)
    if kind == "numeric":
        receipt(ws, metrics={"x": 0.5}, source_files=[ws / "proof.md"])
        eng.upsert_node(
            ClaimNode(id="A", title="A", artifacts=[ArtifactRef(file="proof.md", run_id="r")])
        )
    else:
        eng.upsert_node(node())

    def worker(*args):
        eng.upsert_node(eng.get_node("A").model_copy(update={"status": S.VERIFIED}))
        return AgentInvocationResult(0, "Done", "", 0)

    def reviewer(*args):
        (ws / "proof.md").write_text("Corrected source contradicts old result\n")
        return answer()

    outcome = run_single_cycle(
        ws, LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="A"), runner=worker, verifier_runner=reviewer, system_context=""
    )
    assert eng.get_node("A").status != S.VERIFIED
    assert outcome.verifier_verdict == "needs_revision"


def test_receipt_hashes_bytes_actually_checked(ws, monkeypatch):
    import lemmata_verify.gate as gate

    original = gate.parse_balanced_convention_assertions
    before = (ws / "proof.md").read_bytes()

    def mutate(text, **kwargs):
        (ws / "proof.md").write_text("different source\n")
        return original(text, **kwargs)

    monkeypatch.setattr(gate, "parse_balanced_convention_assertions", mutate)
    result = receipt(ws, metrics={"x": 0.5}, source_files=[ws / "proof.md"])
    import hashlib

    assert result.source_sha256["proof.md"] == hashlib.sha256(before).hexdigest()
    assert not result.is_current(ws)


def test_checks_remain_proposed_until_attributable_review(ws):
    r = receipt(ws, metrics={"x": 0.5}, source_files=[ws / "proof.md"])
    result = record(ws, run_id="r", receipt_id=r.receipt_id)
    assert result["created"] == ["N"]
    eng = KnowledgeGraphEngine(ws)
    saved = eng.get_node("N")
    assert saved.status == S.PROPOSED
    assert any(a.role == "verification_receipt" for a in saved.artifacts)
    outcome = run_single_cycle(
        ws,
        LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="N"),
        runner=lambda *args: AgentInvocationResult(0, "No changes", "", 0),
        verifier_runner=lambda *args: answer(),
        system_context="",
    )
    assert outcome.verifier_verdict == "verified"
    assert eng.get_node("N").status == S.VERIFIED


def test_bare_citation_does_not_automatically_verify(ws):
    result = (
        build_workbench_mcp_server(ws)
        ._tool_manager._tools["record_claims"]
        .fn(
            claims=[
                {
                    "id": "C",
                    "title": "External claim",
                    "statement": "Unassessed proposition",
                    "kind": "analytic",
                    "status": "verified",
                    "artifacts": [{"arxiv_id": "1234.5678"}],
                }
            ],
            workspace=str(ws),
        )
    )
    assert result["created"] == ["C"]
    assert KnowledgeGraphEngine(ws).get_node("C").status == S.PROPOSED


@pytest.mark.parametrize("bounds", [(0, 1), (1, 90), (2, 1)])
def test_analytic_locator_bounds_reject(ws, bounds):
    result = (
        build_workbench_mcp_server(ws)
        ._tool_manager._tools["record_claims"]
        .fn(
            claims=[
                {
                    "id": "L",
                    "title": "Located claim",
                    "statement": "Claim at invalid lines",
                    "kind": "analytic",
                    "status": "verified",
                    "artifacts": [{"file": "proof.md", "line_start": bounds[0], "line_end": bounds[1]}],
                }
            ],
            workspace=str(ws),
        )
    )
    assert result["created"] == ["L"]
    assert KnowledgeGraphEngine(ws).get_node("L").status == S.PROPOSED


@pytest.mark.parametrize(
    "check_name", ["check_hermiticity", "check_unitarity", "check_density_matrix"]
)
def test_standalone_invariant_records_observations(check_name):
    import lemmata_verify

    matrix = [[1, 0], [0, 0]] if check_name == "check_density_matrix" else [[1, 0], [0, 1]]
    result = getattr(lemmata_verify, check_name)(matrix)
    assert result.passed
    assert result.observations == 4


def test_rejected_review_preserves_raw_editor_change(ws):
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(node(status=S.VERIFIED), actor="human")
    claim = eng.store.claim_path("A")

    def reviewer(*args):
        claim.write_text(claim.read_text() + "\nHuman note outside parsed statement\n")
        return answer("needs_revision")

    out = run_single_cycle(
        ws,
        LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="A"),
        runner=lambda *args: AgentInvocationResult(0, "No changes", "", 0),
        verifier_runner=reviewer,
        system_context="",
    )
    assert "Human note outside parsed statement" in claim.read_text()
    assert out.verifier_verdict == "needs_revision"


def test_receipt_chronology_normalizes_offsets(ws, monkeypatch):
    from datetime import datetime

    import lemmata_core.models as models

    class Clock(datetime):
        stamp = "2026-01-01T12:00:00+02:00"

        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(cls.stamp)

    monkeypatch.setattr(models, "datetime", Clock)
    receipt(ws, metrics={"x": float("nan")})
    Clock.stamp = "2026-01-01T11:00:00+00:00"
    good = receipt(ws, metrics={"x": 0.5})
    assert models.select_verification_receipt(ws, receipt_id=good.receipt_id) is not None


def test_imported_verified_question_remains_open(ws):
    from lemmata_kg import compute_research_frontier

    eng = KnowledgeGraphEngine(ws)
    question = ClaimNode(id="Q", title="Open question", kind=ClaimKind.QUESTION, status=S.VERIFIED)
    eng.store.write_claim(question, [])
    frontier = compute_research_frontier(ws, engine=eng)
    assert any(item.claim_id == "Q" for item in frontier.explore_queue)
    assert eng.store.read_claim("Q")[0].status == S.VERIFIED


@pytest.mark.parametrize("route", ["mcp", "curator", "engine"])
def test_receipt_only_selection_reaches_review(ws, route):
    r = receipt(ws, run=None, metrics={"x": 0.5}, source_files=[ws / "proof.md"])
    eng = KnowledgeGraphEngine(ws)
    if route == "mcp":
        record(ws, receipt_id=r.receipt_id)
    elif route == "curator":
        from lemmata_kg.curator import ClaimProposalDelta, CurationDelta, apply_curation_delta

        apply_curation_delta(
            ws,
            CurationDelta(
                new_claims=[
                    ClaimProposalDelta(
                        id="N",
                        title="Scoped numeric result",
                        statement="Observed value",
                        kind=ClaimKind.NUMERIC,
                        status=S.VERIFIED,
                        receipt_id=r.receipt_id,
                    )
                ]
            ),
            engine=eng,
        )
    else:
        eng.upsert_node(
            ClaimNode(
                id="N",
                title="Numeric result",
                kind=ClaimKind.NUMERIC,
                status=S.VERIFIED,
                artifacts=[ArtifactRef(file=f".lemmata/receipts/{r.receipt_id}.json")],
            )
        )
    saved = eng.get_node("N")
    assert saved.status == S.PROPOSED
    assert any(a.role == "verification_receipt" and r.receipt_id in a.file for a in saved.artifacts)
    outcome = run_single_cycle(
        ws,
        LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="N"),
        runner=lambda *args: AgentInvocationResult(0, "No changes", "", 0),
        verifier_runner=lambda *args: answer(),
        system_context="",
    )
    assert outcome.verifier_verdict == "verified"
    assert eng.get_node("N").status == S.VERIFIED


def test_curator_bare_citation_stays_proposed(ws):
    from lemmata_kg.curator import ClaimProposalDelta, CurationDelta, apply_curation_delta

    eng = KnowledgeGraphEngine(ws)
    apply_curation_delta(
        ws,
        CurationDelta(
            new_claims=[
                ClaimProposalDelta(
                    id="C",
                    title="External claim",
                    statement="Unassessed proposition",
                    kind=ClaimKind.ANALYTIC,
                    status=S.VERIFIED,
                    artifacts=[ArtifactRef(arxiv_id="1234.5678")],
                )
            ]
        ),
        engine=eng,
    )
    assert eng.get_node("C").status == S.PROPOSED


def test_branch_overlap_records_observed_states():
    from lemmata_verify import check_branch_overlap
    result = check_branch_overlap([[1, 0], [0, 1]], [[1, 0], [0, 1]])
    assert result.passed
    assert result.observations == 2
