import tempfile
from pathlib import Path

import pytest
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
from lemmata_core.models import select_claim_receipt
from lemmata_kg.loop import run_independent_verifier
from lemmata_verify import PhysicsVerificationGate, check_convergence_ladder


@pytest.fixture
def workspace(tmp_path):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz"), tmp_path / "lemmata/conventions.yaml"
    )
    return tmp_path


@pytest.mark.parametrize("points", [[(40, 0.5), (40, 0.5)], [("40", 0.5), ("40.0", 0.5)]])
def test_duplicate_resolutions_fail(points):
    assert not check_convergence_ladder(points, tol=1e-3).passed


@pytest.mark.parametrize("points", [[(40, 0.5), (80, 0.5)], [(40, [0.5, 0.7]), (80, [0.5, 0.7])]])
def test_distinct_resolutions_pass(points):
    assert check_convergence_ladder(points, tol=1e-3).passed


@pytest.mark.parametrize(
    "invariants",
    [["no_nan_inf", "conventions_match"], ["latex_provenance"], ["scqubits_chi_pitfalls"]],
)
def test_empty_checks_do_not_qualify(workspace, invariants):
    receipt = PhysicsVerificationGate(workspace).verify_contract(
        VerificationContract(contract_id="empty", title="Empty", required_invariants=invariants)
    )
    assert not receipt.has_non_vacuous_pass()


@pytest.mark.parametrize("selection", ["unrelated", "absent", "matching", "conflicting"])
def test_receipt_selection_requires_matching_run(workspace, selection):
    gate = PhysicsVerificationGate(workspace)
    contract = VerificationContract(contract_id="osc", title="Oscillator")
    receipt = gate.verify_contract(contract, metrics={"gap": 0.5}, run_id="osc")
    if selection == "conflicting":
        gate.verify_contract(contract, metrics={"gap": float("nan")}, run_id="osc")
    run_id = (
        "box"
        if selection == "unrelated"
        else "osc"
        if selection in {"matching", "conflicting"}
        else None
    )
    selected = select_claim_receipt(
        workspace,
        [ArtifactRef(run_id=run_id)] if run_id else [],
        receipt_id=receipt.receipt_id if selection in {"unrelated", "matching"} else None,
    )
    assert (selected is not None) == (selection == "matching")


@pytest.mark.parametrize(
    "code,rationale,missing,expected",
    [
        (124, "Checked", [], "needs_revision"),
        (0, "", [], "needs_revision"),
        (0, "Checked", ["proof"], "needs_revision"),
        (0, "Checked", [], "verified"),
    ],
)
def test_review_requires_clean_complete_result(workspace, code, rationale, missing, expected):
    import json

    (workspace / "proof.md").write_text("A local proof.\n")
    node = ClaimNode(
        id="A", title="Proof", kind=ClaimKind.ANALYTIC, artifacts=[ArtifactRef(file="proof.md")]
    )

    def runner(*args):
        return AgentInvocationResult(
            exit_code=code,
            stdout=json.dumps(
                dict(verdict="verified", rationale=rationale, missing_checks=missing)
            ),
            stderr="",
            wall_seconds=0,
        )

    result = run_independent_verifier(workspace, node, config=LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, ), verifier_runner=runner)
    assert result.verdict == expected


@pytest.mark.parametrize("review_ok", [False, True])
def test_loop_reviews_pending_sibling_promotions(workspace, review_ok):
    import json
    import subprocess
    import sys

    from lemmata_core import EpistemicStatus
    from lemmata_kg import KnowledgeGraphEngine, run_single_cycle

    eng = KnowledgeGraphEngine(workspace)
    (workspace / "proof.md").write_text("Local proof\n")
    for cid in ("A", "B"):
        eng.upsert_node(
            ClaimNode(
                id=cid, title=cid, kind=ClaimKind.ANALYTIC, artifacts=[ArtifactRef(file="proof.md")]
            )
        )

    def worker(*args):
        code = """from lemmata_kg import KnowledgeGraphEngine
from lemmata_core import EpistemicStatus
import sys
eng=KnowledgeGraphEngine(sys.argv[1])
for cid in ('A','B'):
 n=eng.get_node(cid)
 eng.upsert_node(n.model_copy(update={'status':EpistemicStatus.ACCEPTED}),actor='worker')
"""
        subprocess.run([sys.executable, "-c", code, str(workspace)], check=True)
        return AgentInvocationResult(0, "Done", "", 0)

    seen = []

    def reviewer(*args):
        seen.append(True)
        assert all(eng.get_node(cid).status == EpistemicStatus.WORKING for cid in ("A", "B"))
        return AgentInvocationResult(
            0,
            json.dumps(
                dict(
                    verdict="verified" if review_ok else "needs_revision",
                    rationale="Inspected proof",
                    missing_checks=[],
                )
            ),
            "",
            0,
        )

    run_single_cycle(
        workspace,
        LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="A"),
        runner=worker,
        verifier_runner=reviewer,
        system_context="",
    )
    assert len(seen) == 2
    assert all(
        eng.get_node(cid).status
        == (EpistemicStatus.ACCEPTED if review_ok else EpistemicStatus.WORKING)
        for cid in ("A", "B")
    )


def test_review_rejects_intervening_edit_and_cycle_replacement(workspace):
    from lemmata_core import EpistemicStatus
    from lemmata_kg import KnowledgeGraphEngine

    eng = KnowledgeGraphEngine(workspace)
    cycle = eng.begin_review_cycle()
    with pytest.raises(RuntimeError):
        eng.begin_review_cycle()
    saved = eng.upsert_node(
        ClaimNode(id="A", title="A", kind=ClaimKind.ANALYTIC, status=EpistemicStatus.ACCEPTED)
    )
    eng.upsert_node(saved.model_copy(update={"statement": "Human correction"}), actor="human")
    assert not eng.publish_reviewed_claim("A", saved.semantic_sha256(), cycle)
    eng.finish_review_cycle("unrelated")
    assert "A" in eng.pending_review_claims(cycle)
    eng.finish_review_cycle(cycle)
    assert eng.get_node("A").status == EpistemicStatus.WORKING


def test_interrupted_cycle_recovers_without_old_verdict(workspace):
    import subprocess
    import sys

    from lemmata_kg import KnowledgeGraphEngine

    code = "from lemmata_kg import KnowledgeGraphEngine; import sys; print(KnowledgeGraphEngine(sys.argv[1]).begin_review_cycle())"
    previous = subprocess.check_output(
        [sys.executable, "-c", code, str(workspace)], text=True
    ).strip()
    eng = KnowledgeGraphEngine(workspace)
    current = eng.begin_review_cycle()
    assert current != previous
    assert not eng.publish_reviewed_claim("A", "old", previous)
    eng.finish_review_cycle(current)


@pytest.mark.parametrize("drift", ["source", "conventions", "failure"])
def test_persisted_numeric_evidence_becomes_stale(workspace, drift):
    from lemmata_core import EpistemicStatus
    from lemmata_kg import KnowledgeGraphEngine
    from lemmata_kg.curator import run_stage_a

    source = workspace / "solver.py"
    source.write_text("value = 0.5\n")
    gate = PhysicsVerificationGate(workspace)
    contract = VerificationContract(contract_id="gap", title="Gap")
    receipt = gate.verify_contract(
        contract, metrics={"gap": 0.5}, source_files=[source], run_id="osc"
    )
    eng = KnowledgeGraphEngine(workspace)
    saved = eng.upsert_node(
        ClaimNode(
            id="N",
            title="Gap",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(run_id="osc")],
        )
    )
    assert saved.status == EpistemicStatus.WORKING
    import json

    from lemmata_kg import run_single_cycle

    run_single_cycle(
        workspace,
        LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="N"),
        runner=lambda *args: AgentInvocationResult(0, "No changes", "", 0),
        verifier_runner=lambda *args: AgentInvocationResult(
            0,
            json.dumps(
                dict(
                    verdict="verified",
                    rationale="Reviewed scoped numerical evidence",
                    missing_checks=[],
                )
            ),
            "",
            0,
        ),
        system_context="",
    )
    assert eng.get_node("N").status == EpistemicStatus.ACCEPTED
    assert any(a.file and receipt.receipt_id in a.file for a in saved.artifacts)
    if drift == "source":
        source.write_text("value = 0.9\n")
    elif drift == "conventions":
        save_conventions(
            ConventionLock(hbar="1", frequency_unit="MHz"),
            workspace / "lemmata/conventions.yaml",
        )
    else:
        gate.verify_contract(
            contract, metrics={"gap": float("nan")}, source_files=[source], run_id="osc"
        )
    run_stage_a(workspace, engine=eng)
    assert eng.get_node("N").status == EpistemicStatus.STALE


def test_later_success_recovers_failed_run(workspace):
    gate = PhysicsVerificationGate(workspace)
    contract = VerificationContract(contract_id="gap", title="Gap")
    gate.verify_contract(contract, metrics={"gap": float("nan")}, run_id="osc")
    good = gate.verify_contract(contract, metrics={"gap": 0.5}, run_id="osc")
    selected = select_claim_receipt(
        workspace, [ArtifactRef(run_id="osc")], receipt_id=good.receipt_id
    )
    assert selected is not None


@pytest.mark.parametrize("contents", [None, "bad: [yaml"])
def test_invalid_conventions_invalidate_evidence(workspace, contents):
    receipt = PhysicsVerificationGate(workspace).verify_contract(
        VerificationContract(contract_id="gap", title="Gap"), metrics={"gap": 0.5}, run_id="osc"
    )
    if contents is None:
        (workspace / "lemmata/conventions.yaml").unlink()
    else:
        (workspace / "lemmata/conventions.yaml").write_text(contents)
    selected = select_claim_receipt(
        workspace, [ArtifactRef(run_id="osc")], receipt_id=receipt.receipt_id
    )
    assert selected is None
