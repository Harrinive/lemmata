"""Behavior tests for the unified idempotent research loop (`lemmata_kg.loop` and CLI)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.main import app
from lemmata_core import (
    AgentInvocationResult,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    InvariantResult,
    KnowledgeEdge,
    LoopConfig,
    VerificationReceipt,
    save_conventions,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    isolated_worktree,
    run_research_loop,
    run_single_cycle,
)
from typer.testing import CliRunner

RUNNER = CliRunner()


def _seed_loop_workspace(root: Path) -> KnowledgeGraphEngine:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz", fourier_sign="exp(-i*omega*t)"),
        root / "conventions.yaml",
    )
    (root / "solver.py").write_text("# ASSERT_CONVENTION(hbar == 1)\ndef gap():\n    return 0.487\n", encoding="utf-8")
    eng = KnowledgeGraphEngine(root)
    eng.upsert_node(
        ClaimNode(
            id="A-01",
            kind=ClaimKind.ASSUMPTION,
            title="Harmonic cutoff regime",
            statement="Valid for $N_{\\text{cut}} \\ge 60$.",
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="L-01",
            kind=ClaimKind.LEMMA,
            title="Stale perturbative shift",
            statement="Shift scales as $g^2 / \\Delta$.",
            status=EpistemicStatus.STALE,
            priority=ClaimPriority.SUPPORTING,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        edges=[KnowledgeEdge(source="L-01", target="A-01", kind=EdgeKind.ASSUMES)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.CLAIM,
            title="Core sweet-spot frequency",
            statement="Numerical gap $f_{01} = 0.487$ GHz.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            priority_rationale="Headline result.",
            spine_order=1,
            artifacts=[ArtifactRef(file="solver.py")],
        ),
        edges=[KnowledgeEdge(source="C-01", target="L-01", kind=EdgeKind.DEPENDS_ON)],
        auto_propagate=False,
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            title="Source of strong-drive shift",
            statement="Bloch-Siegert vs array mode hybridization?",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.EXPLORATORY,
        ),
        auto_propagate=False,
    )
    return eng


def _write_passing_receipt(root: Path, run_id: str = "run-01") -> VerificationReceipt:
    rcpt = VerificationReceipt(
        receipt_id=f"rcpt-{run_id}",
        contract_id="default",
        contract_sha256="deadbeef",
        run_id=run_id,
        passed=True,
        results=[
            InvariantResult(
                name="convergence_ladder",
                passed=True,
                status=HealthStatus.PASS,
                message="Converged within 1e-4",
            ),
        ],
    )
    rcpt = rcpt.model_copy(update={"receipt_sha256": rcpt.compute_digest()})
    rdir = root / ".research" / "receipts"
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / f"{rcpt.receipt_id}.json").write_text(rcpt.model_dump_json(indent=2), encoding="utf-8")
    return rcpt


@pytest.mark.unit
def test_autonomous_mode_requires_explicit_intent(tmp_path: Path) -> None:
    _seed_loop_workspace(tmp_path)
    cfg = LoopConfig(mode="autonomous", intent="auto", max_cycles=2)
    with pytest.raises(ValueError, match="explicit intent"):
        run_single_cycle(tmp_path, cfg)
    with pytest.raises(ValueError, match="explicit intent"):
        run_research_loop(tmp_path, cfg)

    cli_res = RUNNER.invoke(
        app,
        ["run", "--workspace", str(tmp_path), "--mode", "autonomous", "--intent", "auto"],
    )
    assert cli_res.exit_code != 0
    assert "explicit intent" in cli_res.output


@pytest.mark.unit
def test_supervised_checkpoint_pauses_on_core_or_locked_claims(tmp_path: Path) -> None:
    _seed_loop_workspace(tmp_path)
    cfg = LoopConfig(mode="supervised", intent="verify_lens", target_id="C-01", max_cycles=1)

    # Without approval callback, supervised mode pauses cleanly on core target
    paused = run_single_cycle(tmp_path, cfg)
    assert paused.stop_reason == "checkpoint_required"
    assert paused.commit_action == "no_op"

    # Declined callback also stops cleanly without spawning a worker
    worker_calls: list[list[str]] = []

    def fake_worker(argv: list[str], cwd: Path, env: dict[str, str], timeout_s: int) -> AgentInvocationResult:
        worker_calls.append(argv)
        return AgentInvocationResult(exit_code=0, stdout="Done", stderr="", wall_seconds=0.01)

    declined = run_single_cycle(
        tmp_path,
        cfg,
        runner=fake_worker,
        approval_callback=lambda cid, reason, pkt: False,
    )
    assert declined.stop_reason == "checkpoint_declined"
    assert worker_calls == []


@pytest.mark.unit
def test_stripped_context_verifier_blocks_unauthorized_verified_promotion(tmp_path: Path) -> None:
    eng = _seed_loop_workspace(tmp_path)
    _write_passing_receipt(tmp_path, run_id="run-01")
    verifier_argvs: list[list[str]] = []

    def worker_marks_verified(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: int
    ) -> AgentInvocationResult:
        node = eng.get_node("C-01")
        assert node is not None
        eng.upsert_node(node.model_copy(update={"status": EpistemicStatus.VERIFIED}), actor="worker")
        return AgentInvocationResult(
            exit_code=0,
            stdout="SECRET_WORKER_HISTORY: stamped verified prematurely.",
            stderr="",
            wall_seconds=0.02,
        )

    def rejecting_verifier(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: int
    ) -> AgentInvocationResult:
        verifier_argvs.append(argv)
        joined = " ".join(argv)
        # Stripped-context guarantee: verifier must NOT see worker conversation text and must be read-only
        assert "SECRET_WORKER_HISTORY" not in joined
        assert "--mcp-config" not in argv
        assert "Read,Glob,Grep" in joined
        return AgentInvocationResult(
            exit_code=0,
            stdout=json.dumps(
                {
                    "verdict": "needs_revision",
                    "rationale": "Missing second cutoff convergence check at N_cut=100.",
                    "missing_checks": ["Run N_cut=100 cutoff check"],
                }
            ),
            stderr="",
            wall_seconds=0.01,
        )

    cfg = LoopConfig(mode="autonomous", intent="verify_lens", target_id="C-01", max_cycles=1)
    outcome = run_single_cycle(
        tmp_path,
        cfg,
        runner=worker_marks_verified,
        verifier_runner=rejecting_verifier,
    )
    assert len(verifier_argvs) == 1
    assert outcome.verifier_verdict == "needs_revision"
    # Autonomous verified promotion MUST be reverted back to proposed
    reloaded = eng.get_node("C-01")
    assert reloaded is not None
    assert reloaded.status == EpistemicStatus.PROPOSED
    assert "Independent verification pending" in reloaded.statement


@pytest.mark.unit
def test_crash_restart_idempotency_and_hard_caps(tmp_path: Path) -> None:
    eng = _seed_loop_workspace(tmp_path)
    _write_passing_receipt(tmp_path, run_id="run-02")

    def verify_worker(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: int
    ) -> AgentInvocationResult:
        joined = " ".join(argv)
        for cid in ("L-01", "C-01"):
            if f"targeting `{cid}`" in joined:
                node = eng.get_node(cid)
                assert node is not None
                eng.upsert_node(
                    node.model_copy(update={"status": EpistemicStatus.VERIFIED}),
                    actor="worker",
                    auto_propagate=False,
                )
        return AgentInvocationResult(exit_code=0, stdout="Verified target.", stderr="", wall_seconds=0.01)

    def approving_verifier(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: int
    ) -> AgentInvocationResult:
        return AgentInvocationResult(
            exit_code=0,
            stdout=json.dumps({"verdict": "verified", "rationale": "Checks pass.", "missing_checks": []}),
            stderr="",
            wall_seconds=0.01,
        )

    # First run capped at max_cycles=1 (simulates interrupted run after cycle 1)
    run1 = run_research_loop(
        tmp_path,
        LoopConfig(mode="autonomous", intent="verify_lens", max_cycles=1),
        runner=verify_worker,
        verifier_runner=approving_verifier,
    )
    assert len(run1) == 1
    assert run1[0].target_id == "L-01"
    assert run1[0].verifier_verdict == "verified"

    # Restarting from disk resumes cleanly on C-01 and stops once lens_ready=True
    run2 = run_research_loop(
        tmp_path,
        LoopConfig(mode="autonomous", intent="verify_lens", max_cycles=5),
        runner=verify_worker,
        verifier_runner=approving_verifier,
    )
    assert run2[0].target_id == "C-01"
    assert run2[0].verifier_verdict == "verified"
    assert run2[-1].stop_reason == "lens_ready"

    # Verify hash-chained event log stayed valid across crash-restart
    chain = eng.verify_event_log()
    assert chain.valid is True

    # Hard cap: max_wall_seconds stops immediately when clock advances past budget
    ticks = iter([0.0, 2000.0])
    wall_out = run_research_loop(
        tmp_path,
        LoopConfig(mode="autonomous", intent="explore_question", max_cycles=5, max_wall_seconds=60),
        runner=verify_worker,
        clock=lambda: next(ticks),
    )
    assert wall_out[0].stop_reason == "max_wall_seconds"

    # Hard cap: max_consecutive_failures trips cleanly
    def failing_worker(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: int
    ) -> AgentInvocationResult:
        return AgentInvocationResult(exit_code=1, stdout="", stderr="boom", wall_seconds=0.01)

    fail_out = run_research_loop(
        tmp_path,
        LoopConfig(
            mode="autonomous",
            intent="explore_question",
            target_id="Q-01",
            max_cycles=5,
            max_consecutive_failures=2,
        ),
        runner=failing_worker,
    )
    assert len(fail_out) == 2
    assert fail_out[-1].stop_reason == "max_consecutive_failures"


@pytest.mark.unit
def test_explore_question_writes_physics_brief_and_respects_max_probe_steps(tmp_path: Path) -> None:
    _seed_loop_workspace(tmp_path)

    def probe_worker(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: int
    ) -> AgentInvocationResult:
        return AgentInvocationResult(
            exit_code=0,
            stdout="Toy two-level limiting check shows Bloch-Siegert shift scales quadratically with drive.",
            stderr="",
            wall_seconds=0.01,
        )

    outcomes = run_research_loop(
        tmp_path,
        LoopConfig(
            mode="autonomous",
            intent="explore_question",
            target_id="Q-01",
            max_cycles=5,
            max_probe_steps=2,
        ),
        runner=probe_worker,
    )
    assert len(outcomes) == 3  # 2 probes + stop sentinel
    assert outcomes[-1].stop_reason == "max_probe_steps"
    brief_rel = outcomes[0].brief_path
    assert brief_rel is not None and brief_rel.startswith(".research/briefs/")
    brief_text = (tmp_path / brief_rel).read_text(encoding="utf-8")
    assert "Bloch-Siegert shift scales quadratically" in brief_text


@pytest.mark.unit
def test_isolated_worktree_and_cli_step_run_dry_run(tmp_git_repo: Path) -> None:
    _seed_loop_workspace(tmp_git_repo)
    subprocess.run(["git", "add", "."], cwd=tmp_git_repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "seed workspace"],
        cwd=tmp_git_repo,
        check=True,
        capture_output=True,
    )

    with isolated_worktree(tmp_git_repo) as wt:
        assert wt.is_dir()
        assert (wt / "solver.py").is_file()
    assert not wt.exists()

    step_res = RUNNER.invoke(
        app,
        ["step", "--workspace", str(tmp_git_repo), "--dry-run", "--json"],
    )
    assert step_res.exit_code == 0, step_res.output
    step_data: dict[str, Any] = json.loads(step_res.stdout)
    assert step_data["target_id"] == "L-01"
    assert step_data["stop_reason"] == "dry_run"

    run_res = RUNNER.invoke(
        app,
        [
            "run",
            "--workspace",
            str(tmp_git_repo),
            "--mode",
            "autonomous",
            "--intent",
            "verify_lens",
            "--dry-run",
            "--json",
        ],
    )
    assert run_res.exit_code == 0, run_res.output
    run_data = json.loads(run_res.stdout)
    assert run_data[0]["target_id"] == "L-01"
    assert run_data[0]["stop_reason"] == "dry_run"
