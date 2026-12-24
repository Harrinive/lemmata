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
    save_conventions(ConventionLock(hbar="1", frequency_unit="GHz"), tmp_path / "conventions.yaml")
    (tmp_path / "proof.md").write_text("Local proof\n")
    return tmp_path


def record(ws, cid="N", **kw):
    return (
        build_workbench_mcp_server(ws)
        ._tool_manager._tools["record_claim"]
        .fn(
            claim_id=cid,
            title=cid,
            statement="Observed numerical value",
            kind="numeric",
            status="verified",
            workspace=str(ws),
            **kw,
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


@pytest.mark.parametrize("configured", [False, True])
def test_custom_conventions_survive_stage_a(ws, configured):
    save_conventions(ConventionLock(hbar="1", frequency_unit="MHz"), ws / "custom.yaml")
    if configured:
        (ws / "lemmata.yaml").write_text("paths:\n  conventions_file: custom.yaml\n")
    r = PhysicsVerificationGate(ws).verify_contract(
        VerificationContract(contract_id="c", title="C", conventions_file="custom.yaml"),
        metrics={"x": 0.5},
        run_id="r",
    )
    assert record(ws, run_id="r", receipt_id=r.receipt_id)["status"] == "verified"
    run_stage_a(ws)
    assert KnowledgeGraphEngine(ws).get_node("N").status == S.VERIFIED


@pytest.mark.parametrize("verdict", ["refuted", "needs_revision"])
def test_existing_verified_target_rejected_without_worker_write(ws, verdict):
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(node(status=S.VERIFIED), actor="human")
    out = run_single_cycle(
        ws,
        LoopConfig(target_id="A"),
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
        run_single_cycle(ws, LoopConfig(target_id="A"), runner=worker, system_context="")
    cycle = eng.begin_review_cycle()
    eng.finish_review_cycle("wrong")
    assert eng.pending_review_claims(cycle) == {}
    eng.finish_review_cycle(cycle)
    assert not (ws / ".research/review_cycle.json").exists()


def test_setup_failure_releases_review_owner(ws):
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(node())
    (ws / ".research/activity.json").mkdir()
    with pytest.raises(OSError):
        run_single_cycle(
            ws, LoopConfig(target_id="A"), runner=lambda *a: answer(), system_context=""
        )
    assert not (ws / ".research/review_cycle.json").exists()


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
        ws, LoopConfig(target_id="A"), runner=worker, verifier_runner=reviewer, system_context=""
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
