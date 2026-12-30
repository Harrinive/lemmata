"""Offline unit tests for the Automatic Background Knowledge Curator (`lemmata_kg.curator`)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from lemmata_core import (
    ArtifactRef,
    BacktrackEntry,
    ClaimNode,
    ConventionLock,
    CuratorConfig,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    RunCard,
    VerificationReceipt,
    append_backtrack,
    save_conventions,
)
from lemmata_kg import (
    BackgroundKnowledgeCurator,
    ClaimProposalDelta,
    CurationDelta,
    EdgeProposalDelta,
    KnowledgeGraphEngine,
    apply_curation_delta,
    extract_curation_delta,
    parse_curation_delta,
    run_stage_a,
)
from lemmata_kg.curator import compute_python_logic_hash


def _make_signed_receipt(
    root: Path,
    *,
    receipt_id: str = "rcpt-001",
    contract_id: str = "conv-check",
    run_id: str | None = "run-001",
    passed: bool = True,
) -> VerificationReceipt:
    import tempfile

    from lemmata_core import VerificationContract
    from lemmata_verify import PhysicsVerificationGate

    assert root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    if not (root / "lemmata/conventions.yaml").exists():
        save_conventions(ConventionLock(), root / "lemmata/conventions.yaml")
    return PhysicsVerificationGate(root).verify_contract(
        VerificationContract(contract_id=contract_id, title="Check"),
        metrics={"gap": 0.421 if passed else float("nan")},
        run_id=run_id,
    )


def _write_receipt(
    root: Path, rcpt: VerificationReceipt, *, subdir: str = ".lemmata/receipts"
) -> Path:
    target = root / subdir / f"{rcpt.receipt_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rcpt.model_dump_json(indent=2), encoding="utf-8")
    return target


def _write_run(root: Path, card: RunCard, *, subdir: str = ".lemmata/runs") -> Path:
    target = root / subdir / f"{card.run_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(card.model_dump_json(indent=2), encoding="utf-8")
    return target


# ---------------------------------------------------------------------------
# Stage A: Zero-Token Pre-Gate + Staleness Sweeps
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_stage_a_zero_token_chitchat_skip_and_watermark(tmp_path: Path) -> None:
    calls: list[tuple[str, str, str | None]] = []

    def fail_if_called(sys_p: str, usr_p: str, model: str | None) -> str:
        calls.append((sys_p, usr_p, model))
        raise AssertionError("Stage B backend must NOT be called on chitchat!")

    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=fail_if_called,
    )

    report = curator.curate(
        session_turns=["hi!", "Thanks, looks great.", "Ok, let's continue tomorrow."],
        session_id="sess-1",
    )
    assert report.skipped is True
    assert report.skip_reason == "no_substantive_evidence"
    assert report.backend_used is None
    assert calls == []
    assert (tmp_path / ".lemmata" / "kg_curator_state.json").is_file()

    # Now verify substantive turn triggers Stage B once, then unchanged session skips on repeat
    gen_calls = 0

    def ok_generate(sys_p: str, usr_p: str, model: str | None) -> str:
        nonlocal gen_calls
        gen_calls += 1
        return CurationDelta(
            new_claims=[
                ClaimProposalDelta(
                    id="C_FREQ",
                    title="Fluxonium half-flux transition frequency",
                    statement="At half-flux, $f_{01} = 0.42$ GHz.",
                    status=EpistemicStatus.WORKING,
                )
            ]
        ).model_dump_json()

    curator2 = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=ok_generate,
    )
    turns = [
        "hi!",
        "Thanks, looks great.",
        "Ok, let's continue tomorrow.",
        "Diagonalized fluxonium at half-flux: $f_{01} = 0.42$ GHz.",
    ]
    r2 = curator2.curate(session_turns=turns, session_id="sess-1")
    assert r2.skipped is False
    assert r2.backend_used == "acpira"
    assert r2.created_claims == ["C_FREQ"]
    assert gen_calls == 1

    # Re-calling with identical turn list -> watermark says 0 new turns -> ZERO Stage-B calls
    r3 = curator2.curate(session_turns=turns, session_id="sess-1")
    assert r3.skipped is True
    assert r3.backend_used is None
    assert gen_calls == 1


@pytest.mark.unit
def test_stage_a_conventions_and_logic_hash_staleness_sweeps_zero_tokens(tmp_path: Path) -> None:
    conv_path = tmp_path / "lemmata/conventions.yaml"
    lock_v1 = ConventionLock(fourier_sign="exp(-i*omega*t)")
    save_conventions(lock_v1, conv_path)
    sha_v1 = lock_v1.canonical_sha256()

    solver_path = tmp_path / "scripts" / "solver.py"
    solver_path.parent.mkdir(parents=True, exist_ok=True)
    solver_path.write_text(
        "def energy(e_j, e_c, phi):\n    return 4.0 * e_c - e_j * phi\n",
        encoding="utf-8",
    )
    lh_v1 = compute_python_logic_hash(solver_path)
    assert lh_v1 is not None

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C_CONV",
            title="Convention-bound spectrum claim",
            statement="Derived with exp(-i*omega*t).",
            status=EpistemicStatus.ACCEPTED,
            conventions_sha256=sha_v1,
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="C_DOWN_CONV",
            title="Downstream claim depending on C_CONV",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.add_edge(KnowledgeEdge(source="C_DOWN_CONV", target="C_CONV", kind=EdgeKind.DEPENDS_ON))

    engine.upsert_node(
        ClaimNode(
            id="C_LOGIC",
            title="Solver-backed numerical evidence",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="scripts/solver.py", logic_hash=lh_v1)],
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="C_DOWN_LOGIC",
            title="Claim derived from C_LOGIC",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="human",
    )
    engine.add_edge(KnowledgeEdge(source="C_DOWN_LOGIC", target="C_LOGIC", kind=EdgeKind.DERIVED_FROM))

    # Mutate both conventions.yaml AND solver equation (operator change -> AST logic_hash changes!)
    lock_v2 = ConventionLock(fourier_sign="exp(+i*omega*t)")
    save_conventions(lock_v2, conv_path)
    solver_path.write_text(
        "def energy(e_j, e_c, phi):\n    return 4.0 * e_c + e_j * phi\n",
        encoding="utf-8",
    )

    backend_called = False

    def spy_backend(s: str, u: str, m: str | None) -> str:
        nonlocal backend_called
        backend_called = True
        return "{}"

    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        engine=engine,
        acpira_generate=spy_backend,
    )
    report = curator.curate(session_turns=["ok thanks"])
    assert report.skipped is True
    assert backend_called is False
    assert set(report.stale_flagged) == {"C_CONV", "C_DOWN_CONV", "C_LOGIC", "C_DOWN_LOGIC"}

    for cid in ("C_CONV", "C_LOGIC"):
        node = engine.get_node(cid)
        assert node is not None
        assert node.status == EpistemicStatus.STALE
    smap = engine.get_staleness_map()
    for cid in ("C_CONV", "C_DOWN_CONV", "C_LOGIC", "C_DOWN_LOGIC"):
        assert smap[cid].level == "direct"
        assert smap[cid].severity == "hard"
    for cid in ("C_DOWN_CONV", "C_DOWN_LOGIC"):
        node = engine.get_node(cid)
        assert node is not None
        assert node.status == EpistemicStatus.ACCEPTED

    # Subsequent unchanged chitchat run does NOT redundantly re-flag already-stale claims
    report2 = curator.curate(session_turns=["sounds good"])
    assert report2.skipped is True
    assert report2.stale_flagged == []
    assert backend_called is False


# ---------------------------------------------------------------------------
# Stage B: Multi-Backend Structured Extraction (`acpira`, `claude_cli`, `codex_cli`, `auto`, `off`)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_stage_b_acpira_claude_codex_and_auto_fallback(tmp_path: Path) -> None:
    sample_delta_dict = {
        "new_claims": [
            {
                "id": "C_CONVERGENCE",
                "kind": "numeric",
                "title": "Harmonic cutoff converges at N_cut = 100",
                "statement": "Eigenvalues converge below 0.1 MHz for $N_{\\mathrm{cut}} \\ge 100$.",
                "status": "proposed",
                "tags": ["convergence"],
            }
        ],
        "update_claims": [],
        "new_edges": [],
        "staleness_notes": [],
        "skip_reason": "",
    }

    # 1. Acpira backend (markdown-fenced JSON response)
    acpira_curator = BackgroundKnowledgeCurator(
        tmp_path / "ws_acpira",
        config=CuratorConfig(backend="acpira", model="fast-model"),
        acpira_generate=lambda s, u, m: f"```json\n{json.dumps(sample_delta_dict)}\n```",
    )
    r_acpira = acpira_curator.curate(
        session_turns=["Converged at $N_{\\mathrm{cut}} = 100$ with error 0.05 MHz."]
    )
    assert r_acpira.skipped is False
    assert r_acpira.backend_used == "acpira"
    assert r_acpira.created_claims == ["C_CONVERGENCE"]

    # 2. Claude CLI backend (exact flags + `{structured_output}` envelope)
    captured_claude_cmd: list[str] = []

    def fake_claude_runner(
        cmd: list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        timeout: float = 45.0,
    ) -> subprocess.CompletedProcess[str]:
        captured_claude_cmd.extend(cmd)
        envelope = {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "structured_output": sample_delta_dict,
            "result": "",
        }
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(envelope), stderr="")

    claude_curator = BackgroundKnowledgeCurator(
        tmp_path / "ws_claude",
        config=CuratorConfig(backend="claude_cli"),
        command_runner=fake_claude_runner,
    )
    r_claude = claude_curator.curate(session_turns=["Converged at N_cut = 100 (<0.1 MHz)."])
    assert r_claude.skipped is False
    assert r_claude.backend_used == "claude_cli"
    assert r_claude.created_claims == ["C_CONVERGENCE"]
    assert captured_claude_cmd[:2] == ["claude", "-p"]
    assert "--model" in captured_claude_cmd
    assert captured_claude_cmd[captured_claude_cmd.index("--model") + 1] == "haiku"
    assert "--effort" in captured_claude_cmd
    assert captured_claude_cmd[captured_claude_cmd.index("--effort") + 1] == "low"
    assert "--tools" in captured_claude_cmd
    assert captured_claude_cmd[captured_claude_cmd.index("--tools") + 1] == ""
    assert "--bare" in captured_claude_cmd
    assert "--no-session-persistence" in captured_claude_cmd
    assert "--output-format" in captured_claude_cmd
    assert captured_claude_cmd[captured_claude_cmd.index("--output-format") + 1] == "json"
    schema_arg = captured_claude_cmd[captured_claude_cmd.index("--json-schema") + 1]
    parsed_schema = json.loads(schema_arg)
    assert "properties" in parsed_schema and "new_claims" in parsed_schema["properties"]

    # Also test Claude `{ "result": "<json>" }` envelope directly via parse_curation_delta
    parsed_from_result = parse_curation_delta(
        json.dumps({"type": "result", "result": json.dumps(sample_delta_dict)})
    )
    assert len(parsed_from_result.new_claims) == 1
    assert parsed_from_result.new_claims[0].id == "C_CONVERGENCE"

    # 3. Codex CLI backend (exact flags + temp schema file + JSONL stream)
    captured_codex_cmd: list[str] = []
    schema_path_seen: list[Path] = []
    schema_existed_during_call = False

    def fake_codex_runner(
        cmd: list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        timeout: float = 45.0,
    ) -> subprocess.CompletedProcess[str]:
        nonlocal schema_existed_during_call
        captured_codex_cmd.extend(cmd)
        spath = Path(cmd[cmd.index("--output-schema") + 1])
        schema_path_seen.append(spath)
        schema_existed_during_call = spath.is_file() and "new_claims" in spath.read_text(
            encoding="utf-8"
        )
        jsonl_out = "\n".join(
            [
                json.dumps({"type": "thread.started", "thread_id": "t-1"}),
                json.dumps(
                    {
                        "type": "item.completed",
                        "item": {
                            "type": "agent_message",
                            "text": json.dumps(sample_delta_dict),
                        },
                    }
                ),
                json.dumps({"type": "turn.completed"}),
            ]
        )
        return subprocess.CompletedProcess(cmd, 0, stdout=jsonl_out, stderr="")

    codex_curator = BackgroundKnowledgeCurator(
        tmp_path / "ws_codex",
        config=CuratorConfig(backend="codex_cli"),
        command_runner=fake_codex_runner,
    )
    r_codex = codex_curator.curate(session_turns=["Converged at N_cut = 100 (<0.1 MHz)."])
    assert r_codex.skipped is False
    assert r_codex.backend_used == "codex_cli"
    assert r_codex.created_claims == ["C_CONVERGENCE"]
    assert captured_codex_cmd[:4] == ["codex", "exec", "--ephemeral", "-s"]
    assert "read-only" in captured_codex_cmd
    assert "--json" in captured_codex_cmd
    assert captured_codex_cmd[-1] == "-"
    assert schema_existed_during_call is True
    assert not schema_path_seen[0].exists()  # temp schema cleaned up

    # 4. Auto fallback order: acpira fails -> claude_cli fails -> codex_cli succeeds!
    tried: list[str] = []

    def failing_acpira(s: str, u: str, m: str | None) -> str:
        tried.append("acpira")
        raise RuntimeError("acpira model/generate unavailable")

    def fallback_runner(
        cmd: list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        timeout: float = 45.0,
    ) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "claude":
            tried.append("claude_cli")
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="claude rate limited")
        tried.append("codex_cli")
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(sample_delta_dict), stderr="")

    auto_curator = BackgroundKnowledgeCurator(
        tmp_path / "ws_auto",
        config=CuratorConfig(backend="auto"),
        acpira_generate=failing_acpira,
        command_runner=fallback_runner,
    )
    r_auto = auto_curator.curate(session_turns=["Measured $f_{01} = 0.42$ GHz at half-flux."])
    assert tried == ["acpira", "claude_cli", "codex_cli"]
    assert r_auto.skipped is False
    assert r_auto.backend_used == "codex_cli"
    assert any("acpira backend failed" in w for w in r_auto.warnings)
    assert any("claude_cli backend failed" in w for w in r_auto.warnings)

    # 5. Off mode makes zero backend calls
    off_called = False

    def spy_off(s: str, u: str, m: str | None) -> str:
        nonlocal off_called
        off_called = True
        return "{}"

    off_curator = BackgroundKnowledgeCurator(
        tmp_path / "ws_off",
        config=CuratorConfig(backend="off"),
        acpira_generate=spy_off,
    )
    r_off = off_curator.curate(session_turns=["Measured $f_{01} = 0.42$ GHz at half-flux."])
    assert r_off.skipped is True
    assert r_off.skip_reason == "curator_backend_off"
    assert off_called is False


# ---------------------------------------------------------------------------
# Stage C: Grounding, Receipt-Gated Verified, Jaccard Dedup, Edges
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_stage_c_hallucinated_artifact_stripping_and_receipt_gated_verified(tmp_path: Path) -> None:
    # Real workspace artifacts: one figure, one run, one passing receipt, one failing receipt, one tampered receipt
    fig_path = tmp_path / "figs" / "spectrum.png"
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-png-bytes")

    _write_run(tmp_path, RunCard(run_id="run-good", name="good-sweep"))
    _write_run(tmp_path, RunCard(run_id="run-fail", name="failed-sweep"))
    _write_run(tmp_path, RunCard(run_id="run-tamper", name="tampered-sweep"))

    _write_receipt(
        tmp_path,
        _make_signed_receipt(tmp_path, receipt_id="rcpt-pass", run_id="run-good", passed=True),
    )
    _write_receipt(
        tmp_path,
        _make_signed_receipt(tmp_path, receipt_id="rcpt-fail", run_id="run-fail", passed=False),
    )
    tampered = _make_signed_receipt(
        tmp_path, receipt_id="rcpt-tamper", run_id="run-tamper", passed=True
    )
    tampered.receipt_sha256 = "0" * 64
    _write_receipt(tmp_path, tampered)

    delta = CurationDelta(
        new_claims=[
            # 1. Grounded passing receipt + mixed real and hallucinated/traversal artifacts
            ClaimProposalDelta(
                id="C_VERIFIED_OK",
                title="Fluxonium sweet-spot frequency verified by convergence receipt",
                statement="Converged to $f_{01} = 0.421$ GHz.",
                status=EpistemicStatus.ACCEPTED,
                artifacts=[
                    ArtifactRef(file="figs/spectrum.png", run_id="run-good"),
                    ArtifactRef(file="figs/does_not_exist.png"),
                    ArtifactRef(file="../../etc/passwd"),
                    ArtifactRef(run_id="run-hallucinated-999"),
                ],
            ),
            # 2. Unverified claim attempting status=VERIFIED with NO receipt -> downgraded to PROPOSED
            ClaimProposalDelta(
                id="C_UNVERIFIED_DOWNGRADE",
                title="Speculative dispersive shift estimate",
                statement="Estimated $\\chi_{01}/2\\pi \\approx -1.4$ MHz.",
                status=EpistemicStatus.ACCEPTED,
                artifacts=[ArtifactRef(file="figs/spectrum.png")],
            ),
            # 3. Claim referencing FAILED receipt -> downgraded to PROPOSED
            ClaimProposalDelta(
                id="C_FAILED_RECEIPT",
                title="Unconverged low-cutoff sweep",
                statement="Cutoff N=20 failed tolerance.",
                status=EpistemicStatus.ACCEPTED,
                artifacts=[ArtifactRef(run_id="run-fail")],
            ),
            # 4. Claim referencing TAMPERED receipt -> downgraded to PROPOSED
            ClaimProposalDelta(
                id="C_TAMPERED_RECEIPT",
                title="Tampered receipt claim",
                statement="Must not be trusted.",
                status=EpistemicStatus.ACCEPTED,
                artifacts=[ArtifactRef(run_id="run-tamper")],
            ),
        ],
        new_edges=[
            EdgeProposalDelta(
                source="C_UNVERIFIED_DOWNGRADE",
                target="C_VERIFIED_OK",
                kind=EdgeKind.DEPENDS_ON,
                note="Uses verified transition frequency",
            ),
            # Missing target -> must be skipped
            EdgeProposalDelta(
                source="C_VERIFIED_OK",
                target="C_NONEXISTENT",
                kind=EdgeKind.DEPENDS_ON,
            ),
            # Duplicate edge -> must only be created once
            EdgeProposalDelta(
                source="C_UNVERIFIED_DOWNGRADE",
                target="C_VERIFIED_OK",
                kind=EdgeKind.DEPENDS_ON,
            ),
        ],
    )

    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda s, u, m: delta.model_dump_json(),
    )
    report = curator.curate(
        session_turns=["Ran verification for run-good and generated figs/spectrum.png."]
    )

    assert report.skipped is False
    assert report.stripped_artifacts == 3
    assert report.created_edges == 1

    ok_node = curator.engine.get_node("C_VERIFIED_OK")
    assert ok_node is not None
    assert ok_node.status == EpistemicStatus.WORKING
    assert ok_node.curated_by == "curator"
    assert len(ok_node.artifacts) == 2
    assert ok_node.artifacts[1].role == "verification_receipt"
    assert ok_node.artifacts[0].file == "figs/spectrum.png"
    assert ok_node.artifacts[0].run_id == "run-good"

    for downgraded_id in ("C_UNVERIFIED_DOWNGRADE", "C_FAILED_RECEIPT", "C_TAMPERED_RECEIPT"):
        node = curator.engine.get_node(downgraded_id)
        assert node is not None
        assert node.status == EpistemicStatus.WORKING


@pytest.mark.unit
def test_stage_c_jaccard_dedup_prevents_duplicate_spam_and_remaps_edges(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C_EXISTING",
            title="Fluxonium sweet spot first order flux noise vanishes",
            statement="At half-flux $\\Phi_{\\mathrm{ext}} = 0.5 \\Phi_0$, first-order flux noise vanishes.",
            status=EpistemicStatus.WORKING,
            curated_by="curator",
        )
    )

    delta = CurationDelta(
        new_claims=[
            # Near-duplicate title/statement (>= 0.72 Jaccard) -> MUST be skipped
            ClaimProposalDelta(
                id="C_DUP_SPAM",
                title="Fluxonium sweet-spot first-order flux noise vanishes",
                statement="At half-flux $\\Phi_{\\mathrm{ext}} = 0.5 \\Phi_0$, first-order flux noise vanishes cleanly.",
            ),
            # Distinct new claim -> MUST be created
            ClaimProposalDelta(
                id="C_DISTINCT",
                title="Purcell decay rate scales inversely with detuning squared",
                statement="Readout resonator Purcell limit scales as $(g/\\Delta)^2 \\kappa$.",
            ),
        ],
        new_edges=[
            EdgeProposalDelta(
                source="C_DISTINCT",
                target="C_DUP_SPAM",
                kind=EdgeKind.DEPENDS_ON,
                note="Remapped to C_EXISTING",
            )
        ],
    )

    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        engine=engine,
        acpira_generate=lambda s, u, m: delta.model_dump_json(),
    )
    report = curator.curate(
        session_turns=["Checked Purcell decay $(g/\\Delta)^2 \\kappa$ and half-flux noise."]
    )

    assert report.created_claims == ["C_DISTINCT"]
    assert engine.get_node("C_DUP_SPAM") is None
    assert report.created_edges == 1
    pair = engine.get_claim("C_DISTINCT")
    assert pair is not None
    assert any(e.target == "C_EXISTING" for e in pair[1])


# ---------------------------------------------------------------------------
# Stage C: Visual Layout Preservation & Sacred Human-Edit Trust Boundary
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_curator_preserves_visual_layout_on_unmodified_curator_claim(tmp_path: Path) -> None:
    fig = tmp_path / "figs" / "conv.png"
    fig.parent.mkdir(parents=True, exist_ok=True)
    fig.write_bytes(b"png")

    delta_1 = CurationDelta(
        new_claims=[
            ClaimProposalDelta(
                id="C_AUTO",
                title="Fluxonium cutoff convergence",
                statement="Initial test at $N_{\\mathrm{cut}} = 60$.",
            )
        ]
    )
    delta_2 = CurationDelta(
        update_claims=[
            ClaimProposalDelta(
                id="C_AUTO",
                title="Fluxonium cutoff convergence",
                statement="Confirmed convergence at $N_{\\mathrm{cut}} = 100$ (<0.1 MHz).",
                artifacts=[ArtifactRef(file="figs/conv.png")],
                cluster="different-cluster-should-not-overwrite",
            )
        ]
    )

    responses = iter([delta_1.model_dump_json(), delta_2.model_dump_json()])
    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda s, u, m: next(responses),
    )

    r1 = curator.curate(session_turns=["Tested $N_{\\mathrm{cut}} = 60$."])
    assert r1.created_claims == ["C_AUTO"]

    # Human drags the node in VS Code Knowledge Map (visual-only edit -> semantic_sha256 unchanged!)
    moved = curator.engine.update_visual_layout(
        "C_AUTO",
        layout_x=480.0,
        layout_y=-210.5,
        cluster="convergence",
        color="#10b981",
        pinned_layout=True,
    )
    state_after_1 = curator.load_state()
    assert state_after_1.curator_last_semantic_sha256["C_AUTO"] == moved.semantic_sha256()

    # Second curation updates C_AUTO in-place while preserving ALL 5 visual layout fields!
    r2 = curator.curate(session_turns=["Confirmed $N_{\\mathrm{cut}} = 100$ in figs/conv.png."])
    assert r2.updated_claims == ["C_AUTO"]
    assert r2.proposals_created == []

    updated = curator.engine.get_node("C_AUTO")
    assert updated is not None
    assert "N_{\\mathrm{cut}} = 100" in updated.statement
    assert updated.curated_by == "curator"
    assert updated.layout_x == 480.0
    assert updated.layout_y == -210.5
    assert updated.cluster == "convergence"
    assert updated.color == "#10b981"
    assert updated.pinned_layout is True
    assert updated.artifacts and updated.artifacts[0].file == "figs/conv.png"

    state_after_2 = curator.load_state()
    assert state_after_2.curator_last_semantic_sha256["C_AUTO"] == updated.semantic_sha256()


@pytest.mark.unit
def test_human_edit_semantic_drift_and_protected_claims_emit_knowledge_pr(tmp_path: Path) -> None:
    engine = KnowledgeGraphEngine(tmp_path)

    # Create 3 directly protected claims upfront:
    # (a) VERIFIED claim
    engine.upsert_node(
        ClaimNode(
            id="C_VERIFIED",
            title="Verified sweet-spot frequency",
            statement="Verified $f_{01} = 0.420$ GHz.",
            status=EpistemicStatus.ACCEPTED,
            curated_by="curator",
        ),
        actor="human",
    )
    # (b) user_locked claim
    engine.upsert_node(
        ClaimNode(
            id="C_LOCKED",
            title="Locked theoretical assumption",
            statement="Assumes $T < 15$ mK.",
            status=EpistemicStatus.WORKING,
            curated_by="curator",
            user_locked=True,
        )
    )
    # (c) human-authored claim (curated_by != "curator")
    engine.upsert_node(
        ClaimNode(
            id="C_HUMAN",
            title="Researcher note on flux bias",
            statement="Hand-written physics note.",
            status=EpistemicStatus.WORKING,
            curated_by=None,
        )
    )

    # (d) Curator-created claim that a human subsequently edits directly in VS Code!
    delta_create = CurationDelta(
        new_claims=[
            ClaimProposalDelta(
                id="C_EDITED_IN_VSCODE",
                title="Dispersive shift at half-flux",
                statement="Initial curator text: $\\chi_{01}/2\\pi = -1.2$ MHz.",
            )
        ]
    )
    delta_mutate = CurationDelta(
        update_claims=[
            ClaimProposalDelta(
                id="C_EDITED_IN_VSCODE",
                title="Dispersive shift at half-flux",
                statement="Curator wants to overwrite with $\\chi_{01}/2\\pi = -1.5$ MHz.",
            ),
            ClaimProposalDelta(
                id="C_VERIFIED",
                title="Verified sweet-spot frequency",
                statement="Curator wants to change verified claim to 0.430 GHz.",
                status=EpistemicStatus.WORKING,
            ),
            ClaimProposalDelta(
                id="C_LOCKED",
                title="Locked theoretical assumption",
                statement="Curator wants to change locked claim to T < 30 mK.",
            ),
            ClaimProposalDelta(
                id="C_HUMAN",
                title="Researcher note on flux bias",
                statement="Curator wants to rewrite researcher note.",
            ),
        ]
    )

    responses = iter([delta_create.model_dump_json(), delta_mutate.model_dump_json()])
    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        engine=engine,
        acpira_generate=lambda s, u, m: next(responses),
    )

    r1 = curator.curate(session_turns=["Initial dispersive shift $\\chi_{01}/2\\pi = -1.2$ MHz."])
    assert r1.created_claims == ["C_EDITED_IN_VSCODE"]

    # Simulate a direct VS Code edit to `lemmata/claims/C_EDITED_IN_VSCODE.md` on disk
    # (WITHOUT touching `.lemmata/kg.sqlite` or `curated_by`!)
    md_path = engine.store.claim_path("C_EDITED_IN_VSCODE")
    raw_md = md_path.read_text(encoding="utf-8")
    human_edited_md = raw_md.replace(
        "Initial curator text: $\\chi_{01}/2\\pi = -1.2$ MHz.",
        "Human refined text in VS Code: $\\chi_{01}/2\\pi = -1.25$ MHz (exact diagonalization).",
    )
    md_path.write_text(human_edited_md, encoding="utf-8")

    before_snapshots = {
        cid: engine.store.read_raw_markdown(cid)
        for cid in ("C_EDITED_IN_VSCODE", "C_VERIFIED", "C_LOCKED", "C_HUMAN")
    }

    r2 = curator.curate(
        session_turns=["New run gave $\\chi_{01}/2\\pi = -1.5$ MHz and $f_{01} = 0.430$ GHz."]
    )

    # ZERO protected claims overwritten! All 4 emitted as reviewable Knowledge PRs!
    assert r2.updated_claims == []
    assert len(r2.proposals_created) == 4

    for cid, before_md in before_snapshots.items():
        assert engine.store.read_raw_markdown(cid) == before_md

    # Verify the Knowledge PR for C_EDITED_IN_VSCODE diffs against the human's VS Code edit
    proposals = [engine.load_proposal(pid) for pid in r2.proposals_created]
    assert all(p is not None for p in proposals)
    vscode_pr = next(
        p for p in proposals if p is not None and "C_EDITED_IN_VSCODE" in p.affected_nodes
    )
    assert "-Human refined text in VS Code" in vscode_pr.unified_diff
    assert "+Curator wants to overwrite" in vscode_pr.unified_diff

    # Verify the Knowledge PR for C_VERIFIED does NOT propose an accidental downgrade to PROPOSED
    verified_pr = next(p for p in proposals if p is not None and "C_VERIFIED" in p.affected_nodes)
    assert "+status: proposed" not in verified_pr.unified_diff

    # Explicitly applying the reviewed Knowledge PR works cleanly
    applied_ids = engine.apply_proposal(vscode_pr.proposal_id, actor="human")
    assert applied_ids == ["C_EDITED_IN_VSCODE"]
    after_apply = engine.get_node("C_EDITED_IN_VSCODE")
    assert after_apply is not None
    assert "-1.5" in after_apply.statement


@pytest.mark.unit
def test_corrupted_state_file_recovers_gracefully(tmp_path: Path) -> None:
    state_file = tmp_path / ".lemmata" / "kg_curator_state.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text("{corrupt json", encoding="utf-8")

    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda s, u, m: CurationDelta().model_dump_json(),
    )
    report = curator.curate(session_turns=["hi"])
    assert report.skipped is True
    assert any("corrupted" in w.lower() for w in report.warnings)
    # State file is cleanly rewritten
    reloaded = json.loads(state_file.read_text(encoding="utf-8"))
    assert isinstance(reloaded, dict)


@pytest.mark.unit
def test_stage_a_collects_runs_receipts_figures_backtracks_and_acpira_blocks(
    tmp_path: Path,
) -> None:
    # Write a RunCard in `lemmata/runs.jsonl`, a passing receipt in `lemmata/receipts/`,
    # a figure in `figs/sweep.png`, and a backtrack entry in `lemmata/BACKTRACKS.md`.
    runs_jsonl = tmp_path / "lemmata" / "runs.jsonl"
    runs_jsonl.parent.mkdir(parents=True, exist_ok=True)
    run_card = RunCard(
        run_id="run-jsonl-1",
        name="flux-sweep",
        logic_hash="logic-v2",
        source_files=["scripts/flux.py"],
    )
    runs_jsonl.write_text(run_card.model_dump_json() + "\n", encoding="utf-8")

    rcpt = _make_signed_receipt(
        tmp_path, receipt_id="rcpt-tracked-1", run_id="run-jsonl-1", passed=True
    )
    _write_receipt(tmp_path, rcpt, subdir="lemmata/receipts")

    fig = tmp_path / "figs" / "sweep.png"
    fig.parent.mkdir(parents=True, exist_ok=True)
    fig.write_bytes(b"\x89PNG\r\n\x1a\nplot")

    append_backtrack(
        tmp_path / "lemmata" / "BACKTRACKS.md",
        BacktrackEntry(
            id="BT-01",
            title="Too small cutoff N=20",
            regime={"N_cut": 20},
            reason_ruled_out="Eigenvalues drift by >50 MHz.",
        ),
    )

    # Also seed an existing claim with older `logic_hash="logic-v1"` on `scripts/flux.py`
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C_OLD_SOLVER",
            title="Old solver spectrum",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="scripts/flux.py", logic_hash="logic-v1")],
        ),
        actor="human",
    )

    acpira_turn = {
        "role": "agent",
        "blocks": [{"type": "text", "markdown": "Finished sweep with $f_{01} = 0.42$ GHz."}],
    }
    stage_a = run_stage_a(
        tmp_path, engine=engine, session_turns=[acpira_turn], session_id="s-acpira"
    )
    assert stage_a.should_run_stage_b is True
    assert [r.run_id for r in stage_a.evidence.new_runs] == ["run-jsonl-1"]
    assert [r.receipt_id for r in stage_a.evidence.new_receipts] == [rcpt.receipt_id]
    assert "figs/sweep.png" in stage_a.evidence.modified_figures
    assert len(stage_a.evidence.backtracks_digest) == 1
    assert stage_a.evidence.turn_excerpts == ["Finished sweep with $f_{01} = 0.42$ GHz."]
    assert "C_OLD_SOLVER" in stage_a.stale_flagged
    assert engine.get_node("C_OLD_SOLVER").status == EpistemicStatus.STALE  # type: ignore[union-attr]

    # Grounding via `receipt_id` directly allows `verified` status via standalone `apply_curation_delta`
    delta = CurationDelta(
        new_claims=[
            ClaimProposalDelta(
                id="C_VIA_RECEIPT_ID",
                title="Verified directly via receipt_id",
                statement="Passed convergence check.",
                status=EpistemicStatus.ACCEPTED,
                receipt_id=rcpt.receipt_id,
                artifacts=[ArtifactRef(file="figs/sweep.png")],
            )
        ]
    )
    rep = apply_curation_delta(
        tmp_path, delta, engine=engine, stage_a=stage_a, backend_used="acpira"
    )
    assert rep.created_claims == ["C_VIA_RECEIPT_ID"]
    created = engine.get_node("C_VIA_RECEIPT_ID")
    assert created is not None
    assert created.status == EpistemicStatus.WORKING
    assert any(a.role == "verification_receipt" for a in created.artifacts)

    # Second Stage A with no new changes skips; touching figure mtime triggers again
    stage_a2 = run_stage_a(
        tmp_path, engine=engine, session_turns=[acpira_turn], session_id="s-acpira"
    )
    assert stage_a2.should_run_stage_b is False

    stat = fig.stat()
    os.utime(fig, (stat.st_atime + 10, stat.st_mtime + 10))
    stage_a3 = run_stage_a(
        tmp_path, engine=engine, session_turns=[acpira_turn], session_id="s-acpira"
    )
    assert stage_a3.should_run_stage_b is True
    assert stage_a3.evidence.modified_figures == ["figs/sweep.png"]


@pytest.mark.unit
def test_stage_b_claude_error_envelope_triggers_codex_fallback_and_new_claim_id_collision_protected(
    tmp_path: Path,
) -> None:
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(
        ClaimNode(
            id="C_PROTECTED",
            title="Human protected claim",
            statement="Do not overwrite even if proposed in new_claims.",
            status=EpistemicStatus.WORKING,
            curated_by="human",
        )
    )
    before_md = engine.store.read_raw_markdown("C_PROTECTED")

    delta_payload = {
        "new_claims": [
            {
                "id": "C_PROTECTED",
                "title": "Human protected claim",
                "statement": "Attempted clobber via new_claims list!",
            }
        ],
        "update_claims": [],
        "new_edges": [],
        "staleness_notes": ["Check cutoff sensitivity"],
        "skip_reason": "",
    }

    def runner(
        cmd: list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        timeout: float = 45.0,
    ) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "claude":
            # Exit 0 but `is_error: true` envelope -> MUST fall back to codex_cli!
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({"type": "result", "is_error": True, "result": "overloaded"}),
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(delta_payload), stderr="")

    stage_a = run_stage_a(tmp_path, engine=engine, session_turns=["Computed $f_{01} = 0.41$ GHz."])
    delta, backend, warns = extract_curation_delta(
        stage_a.evidence,
        config=CuratorConfig(backend="auto"),
        project_root=tmp_path,
        command_runner=runner,
    )
    assert backend == "codex_cli"
    assert any("claude_cli backend failed" in w for w in warns)

    rep = apply_curation_delta(
        tmp_path,
        delta,
        engine=engine,
        stage_a=stage_a,
        backend_used=backend,
        warnings=warns,
    )
    assert rep.created_claims == []
    assert rep.updated_claims == []
    assert len(rep.proposals_created) == 1
    assert engine.store.read_raw_markdown("C_PROTECTED") == before_md
    assert any("Check cutoff sensitivity" in w for w in rep.warnings)


@pytest.mark.unit
def test_curator_digest_and_protected_pr_preserve_human_notes_beyond_240_chars(
    tmp_path: Path,
) -> None:
    """Regression: digest shows >240 chars and protected-claim PRs never drop trailing human notes."""
    engine = KnowledgeGraphEngine(tmp_path)
    long_base = (
        "At half-flux $\\Phi_{\\mathrm{ext}} = 0.5\\,\\Phi_0$ with $E_J = 4.0$ GHz, "
        "$E_C = 1.0$ GHz, and $E_L = 0.5$ GHz, exact diagonalization in the harmonic "
        "oscillator basis yields $f_{01} = 0.4873$ GHz and first-order flux noise vanishes "
        "symmetrically across the double-well potential."
    )
    assert len(long_base) > 240
    human_tail = "Human note past 240 chars: verified against cooldown #7 Ramsey trace."
    engine.upsert_node(
        ClaimNode(
            id="C_LONG_HUMAN",
            title="Long fluxonium sweet-spot claim",
            statement=f"{long_base}\n\n{human_tail}",
            status=EpistemicStatus.ACCEPTED,
            curated_by="human",
        ),
        actor="human",
    )

    stage_a = run_stage_a(
        tmp_path,
        engine=engine,
        session_turns=[
            "Confirmed convergence at $N_{\\mathrm{cut}} = 100$ giving $f_{01} = 0.48731$ GHz."
        ],
    )
    digest_entry = next(
        d for d in stage_a.evidence.existing_claims_digest if d["id"] == "C_LONG_HUMAN"
    )
    assert human_tail in digest_entry["statement_excerpt"]

    # Even if Stage-B emits a replacement statement omitting the human note, the PR preserves it!
    delta = CurationDelta(
        update_claims=[
            ClaimProposalDelta(
                id="C_LONG_HUMAN",
                title="Long fluxonium sweet-spot claim",
                statement="Refined at $N_{\\mathrm{cut}} = 100$: $f_{01} = 0.48731$ GHz.",
            )
        ]
    )
    rep = apply_curation_delta(
        tmp_path, delta, engine=engine, stage_a=stage_a, backend_used="acpira"
    )
    assert rep.updated_claims == []
    assert len(rep.proposals_created) == 1
    pr = engine.load_proposal(rep.proposals_created[0])
    assert pr is not None
    assert "-Human note past 240 chars" not in pr.unified_diff
    engine.apply_proposal(pr.proposal_id, actor="human")
    after = engine.get_node("C_LONG_HUMAN")
    assert after is not None
    assert human_tail in after.statement
    assert "0.48731" in after.statement


@pytest.mark.unit
def test_curator_jaccard_dedup_routes_new_evidence_to_existing_claim(tmp_path: Path) -> None:
    """Regression: Jaccard-deduplicated new_claim with new artifacts routes via update/PR path."""
    fig_new = tmp_path / "figs" / "conv_n100.png"
    fig_new.parent.mkdir(parents=True, exist_ok=True)
    fig_new.write_bytes(b"\x89PNG\r\n\x1a\nnew-plot")

    engine = KnowledgeGraphEngine(tmp_path)
    # 1. Protected human claim
    engine.upsert_node(
        ClaimNode(
            id="C_PROT_DUP",
            title="Fluxonium sweet spot transition frequency converges cleanly",
            statement="At half-flux $\\Phi_{\\mathrm{ext}} = 0.5\\,\\Phi_0$, $f_{01} = 0.487$ GHz.",
            status=EpistemicStatus.ACCEPTED,
            curated_by="human",
        ),
        actor="human",
    )
    before_prot = engine.store.read_raw_markdown("C_PROT_DUP")

    # 2. Unmodified curator-owned PROPOSED claim
    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        engine=engine,
        acpira_generate=lambda s, u, m: CurationDelta(
            new_claims=[
                ClaimProposalDelta(
                    id="C_CUR_DUP",
                    title="Purcell decay rate scales inversely with resonator detuning",
                    statement="Readout Purcell decay scales as $(g/\\Delta)^2 \\kappa$.",
                    status=EpistemicStatus.WORKING,
                )
            ]
        ).model_dump_json(),
    )
    r_seed = curator.curate(session_turns=["Checked Purcell decay $(g/\\Delta)^2 \\kappa$."])
    assert r_seed.created_claims == ["C_CUR_DUP"]

    # Now emit Jaccard-colliding new_claims that carry grounded new artifacts!
    delta = CurationDelta(
        new_claims=[
            ClaimProposalDelta(
                id="C_DUP_WITH_ART_1",
                title="Fluxonium sweet-spot transition frequency converges cleanly",
                statement="At half-flux $\\Phi_{\\mathrm{ext}} = 0.5\\,\\Phi_0$, $f_{01} = 0.487$ GHz.",
                artifacts=[ArtifactRef(file="figs/conv_n100.png")],
            ),
            ClaimProposalDelta(
                id="C_DUP_WITH_ART_2",
                title="Purcell decay rate scales inversely with resonator detuning",
                statement="Readout Purcell decay scales as $(g/\\Delta)^2 \\kappa$.",
                artifacts=[ArtifactRef(file="figs/conv_n100.png")],
            ),
        ]
    )
    rep = curator.apply_curation_delta(delta, backend_used="acpira")

    # Neither created a duplicate node
    assert engine.get_node("C_DUP_WITH_ART_1") is None
    assert engine.get_node("C_DUP_WITH_ART_2") is None

    # Protected claim was NOT overwritten and received a Knowledge PR carrying the new artifact
    assert engine.store.read_raw_markdown("C_PROT_DUP") == before_prot
    assert len(rep.proposals_created) == 1
    pr = engine.load_proposal(rep.proposals_created[0])
    assert pr is not None and "figs/conv_n100.png" in pr.unified_diff

    # Unmodified curator-owned claim was updated in-place with the new artifact
    assert "C_CUR_DUP" in rep.updated_claims
    cur_node = engine.get_node("C_CUR_DUP")
    assert cur_node is not None
    assert any(a.file == "figs/conv_n100.png" for a in cur_node.artifacts)
