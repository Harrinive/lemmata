"""Phase 2 tests for ADR 0009 Curator upgrades (Lab Notes, capable models, edge surgery, supersedes)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from lemmata_core import (
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    CuratorConfig,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
)
from lemmata_kg import (
    BackgroundKnowledgeCurator,
    ClaimProposalDelta,
    CurationDelta,
    EdgeProposalDelta,
    KnowledgeGraphEngine,
    write_lab_note,
)


@pytest.mark.unit
def test_curator_stage_a_fires_on_lab_notes_without_chat_turns(tmp_path: Path) -> None:
    write_lab_note(
        tmp_path,
        slug="dispersion-study",
        title="Dispersive Shift Study",
        body="## Results\n\nObserved $\\chi = -1.42$ MHz at $N_{\\mathrm{cut}} = 60$.",
    )

    seen_prompts: list[str] = []

    def fake_acpira(system_prompt: str, user_prompt: str, model: str | None) -> str:
        seen_prompts.append(user_prompt)
        return json.dumps(
            {
                "new_claims": [
                    {
                        "id": "DISP-01",
                        "kind": "numeric",
                        "title": "Dispersive shift converges to -1.42 MHz",
                        "summary": "The dispersive shift reaches -1.42 MHz at cutoff 60.",
                        "statement": "Using the dressed ladder at cutoff 60, the dispersive shift converges cleanly.",
                        "priority": "core",
                        "cluster": "Dispersive Readout",
                        "artifacts": [{"file": "lemmata/notes/dispersion-study.md", "anchor": "Results"}],
                    }
                ],
                "update_claims": [],
                "new_edges": [],
            }
        )

    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=fake_acpira,
    )
    report1 = curator.curate(session_turns=None)
    assert report1.skipped is False
    assert report1.created_claims == ["DISP-01"]
    assert len(seen_prompts) == 1
    assert "lemmata/notes/dispersion-study.md" in seen_prompts[0]

    eng = KnowledgeGraphEngine(tmp_path)
    node = eng.get_node("DISP-01")
    assert node is not None
    assert node.status == EpistemicStatus.DRAFT
    assert any(a.file == "lemmata/notes/dispersion-study.md" and a.role == "lab_note" for a in node.artifacts)

    # Re-running with unchanged Lab Note skips Stage B with 0 LLM calls
    report2 = curator.curate(session_turns=None)
    assert report2.skipped is True
    assert report2.skip_reason == "no_substantive_evidence"
    assert len(seen_prompts) == 1


@pytest.mark.unit
def test_curator_edge_removal_and_supersedes_auto_retirement_respect_protection(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    # Create curator-owned draft nodes plus one human-protected accepted node
    old_premise = eng.upsert_node(
        ClaimNode(
            id="A-OLD",
            kind=ClaimKind.ASSUMPTION,
            title="Bare frame approximation",
            statement="Assumes bare-frame rotating wave approximation.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.CORE,
            curated_by="curator",
        ),
        actor="curator",
    )
    diag = eng.upsert_node(
        ClaimNode(
            id="C-DIAG",
            kind=ClaimKind.NUMERIC,
            title="Bare-frame gap closes at 1.2 GHz",
            statement="Diagnostic valid under bare-frame setup.",
            status=EpistemicStatus.DRAFT,
            priority=ClaimPriority.SUPPORTING,
            curated_by="curator",
        ),
        actor="curator",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-HUMAN",
            kind=ClaimKind.ANALYTIC,
            title="Human-accepted lemma",
            statement="Accepted analytic bound.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            curated_by="human",
            user_locked=True,
        ),
        actor="human",
    )
    eng.add_edge(KnowledgeEdge(source="C-DIAG", target="A-OLD", kind=EdgeKind.ASSUMES), actor="curator")
    eng.add_edge(KnowledgeEdge(source="C-HUMAN", target="A-OLD", kind=EdgeKind.ASSUMES), actor="human")

    curator = BackgroundKnowledgeCurator(tmp_path, config=CuratorConfig(backend="acpira"))
    state = curator.load_state()
    state.curator_last_semantic_sha256[old_premise.id] = old_premise.semantic_sha256()
    state.curator_last_semantic_sha256[diag.id] = diag.semantic_sha256()
    curator.save_state(state)

    delta = CurationDelta(
        new_claims=[
            ClaimProposalDelta(
                id="A-NEW",
                kind=ClaimKind.ASSUMPTION,
                title="Dressed frame Hamiltonian includes counter-rotating terms",
                summary="Replaces the bare-frame RWA with the full dressed frame.",
                statement="Retains counter-rotating terms needed at strong drive.",
                priority=ClaimPriority.CORE,
                archive_reason="",
            )
        ],
        new_edges=[
            EdgeProposalDelta(source="A-NEW", target="A-OLD", kind=EdgeKind.SUPERSEDES),
            EdgeProposalDelta(source="C-DIAG", target="A-OLD", kind=EdgeKind.ASSUMES, remove=True),
            EdgeProposalDelta(source="C-HUMAN", target="A-OLD", kind=EdgeKind.ASSUMES, remove=True),
        ],
    )
    report = curator.apply_curation_delta(delta, backend_used="acpira")
    assert "A-NEW" in report.created_claims
    assert report.created_edges == 1
    assert report.removed_edges == 1
    assert len(report.proposals_created) == 1  # protected C-HUMAN edge removal routed to Knowledge PR

    # Unprotected A-OLD was auto-retired to superseded + archived
    retired = eng.get_node("A-OLD")
    assert retired is not None
    assert retired.status == EpistemicStatus.SUPERSEDED
    assert retired.priority == ClaimPriority.ARCHIVED

    # Draft edge C-DIAG -> A-OLD was removed; protected C-HUMAN -> A-OLD remains intact until human approves PR
    edges = {(e.source, e.target, e.kind) for e in eng.list_edges()}
    assert ("A-NEW", "A-OLD", EdgeKind.SUPERSEDES) in edges
    assert ("C-DIAG", "A-OLD", EdgeKind.ASSUMES) not in edges
    assert ("C-HUMAN", "A-OLD", EdgeKind.ASSUMES) in edges


@pytest.mark.unit
def test_curator_cli_uses_capable_model_and_effort_from_config(tmp_path: Path) -> None:
    captured: list[list[str]] = []

    def fake_runner(
        cmd: list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        timeout: float = 120.0,
    ) -> subprocess.CompletedProcess[str]:
        captured.append(list(cmd))
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=json.dumps({"structured_output": {"skip_reason": "noop"}}),
            stderr="",
        )

    write_lab_note(tmp_path, slug="check", title="Check", body="Observed $E_J/E_C = 50$.")
    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="codex_cli", reasoning_effort="high"),
        command_runner=fake_runner,
    )
    curator.curate()
    assert len(captured) == 1
    cmd = captured[0]
    assert cmd[:2] == ["codex", "exec"]
    assert any('model_reasoning_effort="high"' in arg for arg in cmd)


@pytest.mark.unit
def test_openai_strict_schema_and_curator_topology_guidance() -> None:
    from lemmata_kg.curator import _CURATOR_SYSTEM_PROMPT, _to_openai_strict_schema

    strict = _to_openai_strict_schema(CurationDelta.model_json_schema())

    def _assert_strict_objects(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                _assert_strict_objects(item)
            return
        if not isinstance(node, dict):
            return
        if "$ref" in node:
            assert set(node.keys()) == {"$ref"}
        if node.get("type") == "object":
            assert node.get("additionalProperties") is False
            props = node.get("properties")
            assert isinstance(props, dict) and props
            assert set(node.get("required") or []) == set(props.keys())
        for v in node.values():
            _assert_strict_objects(v)

    _assert_strict_objects(strict)

    # List-of-{key,value} pairs from strict OpenAI output decode back to dict
    claim = ClaimProposalDelta.model_validate(
        {
            "id": "SPEC-01",
            "title": "Higher transmon levels lose charge protection",
            "regime": [
                {"key": "EJ_EC", "value": "50"},
                {"key": "f_r", "value": "7.25 GHz"},
            ],
        }
    )
    assert claim.regime == {"EJ_EC": "50", "f_r": "7.25 GHz"}

    # Topology invariants from Run-1 empirical audit stay codified in the prompt
    assert "never left as orphans" in _CURATOR_SYSTEM_PROMPT
    assert "core-only subgraph forms a single connected spine" in _CURATOR_SYSTEM_PROMPT
    assert "cluster-to-cluster causal edges acyclic" in _CURATOR_SYSTEM_PROMPT


@pytest.mark.unit
def test_curator_agy_cli_backend_isolation_parsing_and_presenter(tmp_path: Path) -> None:
    from lemmata_cli.main import app as cli_app
    from lemmata_core import (
        AgentInvocationResult,
        ArtifactRef,
        ClaimKind,
        ClaimNode,
        LemmataConfig,
        save_lemmata_config,
    )
    from lemmata_core.agent_runner import build_agent_command, parse_agent_stream_json
    from lemmata_kg import KnowledgeGraphEngine
    from lemmata_kg.curator import EvidenceBundle, extract_curation_delta, parse_curation_delta
    from lemmata_kg.figure_presenter import run_figure_presenter
    from typer.testing import CliRunner

    captured: list[tuple[list[str], str | None, Path | None, bool]] = []

    def fake_runner(
        cmd: list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        timeout: float = 45.0,
    ) -> subprocess.CompletedProcess[str]:
        hooks_ok = False
        if cwd is not None and (cwd / ".agents" / "hooks.json").is_file():
            hooks_cfg = json.loads((cwd / ".agents" / "hooks.json").read_text(encoding="utf-8"))
            pre_rules = hooks_cfg.get("lemmata-curator-readonly", {}).get("PreToolUse", [])
            hooks_ok = bool(pre_rules) and (cwd / ".git").is_dir()
        captured.append((list(cmd), input, cwd, hooks_ok))
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=json.dumps(
                {
                    "conversation_id": "conv-1",
                    "status": "SUCCESS",
                    "response": json.dumps({"skip_reason": "agy_response_ok"}),
                    "structured_output": {"skip_reason": "agy_structured_ok"},
                }
            ),
            stderr="",
        )

    write_lab_note(tmp_path, slug="agy-check", title="Agy Check", body="Measured $\\omega = 5.1$ GHz.")
    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="agy_cli", model="gemini-4-neon-high"),
        command_runner=fake_runner,
        timeout_seconds=15.0,
    )
    report = curator.curate()
    assert report.backend_used == "agy_cli"
    assert report.skip_reason == "agy_structured_ok"
    assert len(captured) == 1
    cmd, stdin_payload, isolated_cwd, hooks_ok = captured[0]
    assert cmd[0] == "agy"
    assert cmd[1].startswith("-p=")
    assert stdin_payload is None
    assert isolated_cwd is not None and isolated_cwd != tmp_path
    assert hooks_ok is True
    assert not isolated_cwd.exists()
    assert cmd[cmd.index("--model") + 1] == "gemini-4-neon-high"
    assert "--sandbox" in cmd
    assert "--dangerously-skip-permissions" not in cmd
    assert "--json-schema" in cmd
    assert "--output-format" in cmd and "json" in cmd
    assert "--no-server" in cmd
    print_timeout_str = cmd[cmd.index("--print-timeout") + 1]
    assert print_timeout_str.endswith("s")
    assert 5 <= int(print_timeout_str[:-1]) < 15

    parsed = parse_curation_delta(
        json.dumps({"status": "SUCCESS", "response": '{"skip_reason": "from_response"}'})
    )
    assert parsed.skip_reason == "from_response"

    with pytest.raises(ValueError, match="error envelope"):
        parse_curation_delta(json.dumps({"status": "ERROR", "error": "quota exceeded", "response": ""}))

    delta, used, _ = extract_curation_delta(
        EvidenceBundle(lab_notes=[]),
        config=CuratorConfig(backend="auto"),
        command_runner=lambda c, **kw: subprocess.CompletedProcess(
            c,
            1 if c[0] in ("claude", "codex") else 0,
            stdout=json.dumps({"structured_output": {"skip_reason": "auto_agy"}})
            if c[0] == "agy"
            else "",
            stderr="missing",
        ),
    )
    assert used == "agy_cli"
    assert delta.skip_reason == "auto_agy"

    agy_argv = build_agent_command(
        "agy",
        "Polish figures",
        workspace_root=tmp_path,
        model="gemini-4-neon-high",
        allow_unsafe_bypass=False,
    )
    assert agy_argv[0] == "agy" and agy_argv[1].startswith("-p=")
    assert "--mode" in agy_argv and "auto" in agy_argv
    assert "--sandbox" in agy_argv
    assert "--dangerously-skip-permissions" not in agy_argv
    assert "--effort" not in agy_argv

    stream = "\n".join(
        [
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {"step_index": 1, "step_type": "planner_response", "state": "DONE"},
                }
            ),
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {"step_index": 2, "step_type": "system_message", "state": "DONE"},
                }
            ),
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {
                        "step_index": 3,
                        "step_type": "tool",
                        "tool_name": "run_command",
                        "state": "DONE",
                        "duration_seconds": 0.4,
                    },
                }
            ),
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {
                        "step_index": 3,
                        "step_type": "tool",
                        "tool_name": "run_command",
                        "state": "DONE",
                        "duration_seconds": 0.4,
                    },
                }
            ),
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {
                        "step_index": 4,
                        "step_type": "mcp_tool",
                        "server_name": "lemmata",
                        "mcp_tool_name": "query_knowledge",
                        "state": "DONE",
                    },
                }
            ),
            json.dumps(
                {
                    "event": "result",
                    "result": {"status": "SUCCESS", "response": "Polished 2 figures."},
                }
            ),
        ]
    )
    text, tcs = parse_agent_stream_json(stream)
    assert text == "Polished 2 figures."
    assert [t["name"] for t in tcs] == ["run_command", "lemmata:query_knowledge"]

    partial_stream = json.dumps(
        {
            "event": "step_update",
            "step_update": {"step_index": 1, "step_type": "agent_response", "text_delta": "Partial output."},
        }
    )
    partial_text, partial_tcs = parse_agent_stream_json(partial_stream)
    assert partial_text == "Partial output."
    assert partial_tcs == []

    save_lemmata_config(
        LemmataConfig(
            curator=CuratorConfig(
                backend="agy_cli",
                model="gemini-4-neon-medium",
                figure_polish_mode="always",
            )
        ),
        tmp_path / "lemmata" / "config.yaml",
    )
    fig = tmp_path / "figs" / "gap.png"
    fig.parent.mkdir(parents=True, exist_ok=True)
    fig.write_bytes(b"\x89PNG\r\n\x1a\n")
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-FIG",
            kind=ClaimKind.NUMERIC,
            title="Gap closes cleanly",
            statement="Verified gap behavior.",
            artifacts=[ArtifactRef(file="figs/gap.png", role="figure", label="Gap vs drive.")],
        ),
        actor="curator",
    )
    presenter_calls: list[tuple[list[str], dict[str, str]]] = []

    def fake_presenter_runner(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: float
    ) -> AgentInvocationResult:
        presenter_calls.append((list(argv), dict(env)))
        return AgentInvocationResult(0, stream, "", 0.2)

    agy_pres = run_figure_presenter(tmp_path, backend="agy", runner=fake_presenter_runner)
    assert agy_pres.ran is True
    assert agy_pres.summary == "Polished 2 figures."
    agy_pres_argv, agy_pres_env = presenter_calls[0]
    assert agy_pres_argv[agy_pres_argv.index("--model") + 1] == "gemini-4-neon-medium"
    assert "--dangerously-skip-permissions" not in agy_pres_argv
    assert "--sandbox" in agy_pres_argv
    assert agy_pres_env.get("LEMMATA_PRESENTER_ACTIVE") == "1"

    claude_pres = run_figure_presenter(tmp_path, backend="claude", runner=fake_presenter_runner)
    assert claude_pres.ran is True
    claude_pres_argv, _ = presenter_calls[1]
    assert claude_pres_argv[claude_pres_argv.index("--model") + 1] == "sonnet"

    cli_runner = CliRunner()
    bad_backend = cli_runner.invoke(cli_app, ["polish-figures", "-w", str(tmp_path), "--backend", "foo"])
    assert bad_backend.exit_code == 2
    bad_timeout = cli_runner.invoke(cli_app, ["curate", "-w", str(tmp_path), "--timeout", "0"])
    assert bad_timeout.exit_code == 2


@pytest.mark.unit
def test_curator_sole_lab_note_fallback_applies_only_when_artifacts_empty(tmp_path: Path) -> None:
    from lemmata_kg import KnowledgeGraphEngine

    script = tmp_path / "scripts" / "calc.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("x = 1\n", encoding="utf-8")
    write_lab_note(tmp_path, slug="sole-note", title="Sole Note", body="Derived $E_0 = 0.5$.")

    delta_payload = {
        "new_claims": [
            {
                "id": "C-EMPTY",
                "kind": "analytic",
                "title": "Claim omitting artifacts gets sole note",
                "summary": "Grounds to the single changed Lab Note.",
                "statement": "Derived $E_0 = 0.5$ analytically.",
                "artifacts": [],
            },
            {
                "id": "C-SCRIPT",
                "kind": "numeric",
                "title": "Claim citing script keeps only script",
                "summary": "Does not receive unrelated sole Lab Note.",
                "statement": "Computed x = 1 in scripts/calc.py.",
                "artifacts": [{"file": "scripts/calc.py", "role": "script"}],
            },
        ]
    }

    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="agy_cli"),
        command_runner=lambda cmd, **kw: subprocess.CompletedProcess(
            cmd,
            0,
            stdout=json.dumps({"status": "SUCCESS", "structured_output": delta_payload}),
            stderr="",
        ),
    )
    report = curator.curate()
    assert set(report.created_claims) == {"C-EMPTY", "C-SCRIPT"}

    eng = KnowledgeGraphEngine(tmp_path)
    empty_claim = eng.get_node("C-EMPTY")
    script_claim = eng.get_node("C-SCRIPT")
    assert empty_claim is not None and script_claim is not None
    assert [a.file for a in empty_claim.artifacts] == ["lemmata/notes/sole-note.md"]
    assert [a.file for a in script_claim.artifacts] == ["scripts/calc.py"]


@pytest.mark.unit
def test_iteration3_latex_sanitize_collision_guard_watermark_backtracks_and_split_brain(
    tmp_path: Path,
) -> None:
    from lemmata_core import (
        BacktrackEntry,
        RunCard,
        RunStatus,
        append_backtrack,
        normalize_double_escaped_latex,
    )
    from lemmata_runs import LemmataRunStore

    # 1. Double-escaped LaTeX normalization preserves odd backslashes, linebreaks, and code spans
    raw = (
        r"Compute $\\frac{1}{2} \\cos(\\theta)$ and $\\\\ge 0$, "
        r"keep \\\frac{a}{b} and $a \\ b$ and `\\frac{raw}{code}`."
    )
    fixed = normalize_double_escaped_latex(raw)
    assert r"$\frac{1}{2} \cos(\theta)$" in fixed
    assert r"$\ge 0$" in fixed
    assert r"\\\frac{a}{b}" in fixed
    assert r"$a \\ b$" in fixed
    assert r"`\\frac{raw}{code}`" in fixed

    # 2. In-flight RUNNING run is NOT watermarked into last_run_ids
    store = LemmataRunStore(tmp_path)
    store.log_run(RunCard(run_id="run-inflight", name="inflight", status=RunStatus.RUNNING))
    curator = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: json.dumps({"skip_reason": "noop"}),
    )
    r_skip = curator.curate()
    assert r_skip.skipped is True
    assert "run-inflight" not in curator.load_state().last_run_ids

    # Once it completes, Stage A detects it as new
    store.log_run(RunCard(run_id="run-inflight", name="inflight", status=RunStatus.SUCCESS))
    st_after = curator.run_stage_a()
    assert [r.run_id for r in st_after.evidence.new_runs] == ["run-inflight"]

    # 3. Same-pass colliding new_claims IDs with distinct findings are reassigned instead of overwriting
    write_lab_note(
        tmp_path,
        slug="stage1",
        title="Stage 1",
        body="Two distinct UNSAT proofs plus $\\\\frac{3}{4}$ bound.",
    )
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "stray.md").write_text("# Stray note\n", encoding="utf-8")

    delta = {
        "new_claims": [
            {
                "id": "NOGO-03",
                "kind": "numeric",
                "title": "Exhaustive search rules out Q=3 W=4 pairs",
                "summary": "All 6,918 index-2 pairs fail at $Q=3, W=4$.",
                "statement": "Exhaustive check finds zero valid encodings at $\\\\frac{3}{2}$ ratio.",
                "artifacts": [],
            },
            {
                "id": "NOGO-03",
                "kind": "numeric",
                "title": "BCC lattice eliminates five-qubit weight-three ansatz",
                "summary": "All 686 BCC candidates fail at $Q=5, W=3$.",
                "statement": "No valid stabilizer layout exists with weight three on BCC.",
                "artifacts": [],
            },
        ]
    }
    curator2 = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: json.dumps(delta),
    )
    rep = curator2.curate()
    assert rep.created_claims == ["NOGO-03", "NOGO-04"]
    assert any("Reassigned colliding in-pass claim ID 'NOGO-03' -> 'NOGO-04'" in w for w in rep.warnings)
    assert any("Detected root note/backtrack files outside lemmata/" in w for w in rep.warnings)

    eng = KnowledgeGraphEngine(tmp_path)
    n3 = eng.get_node("NOGO-03")
    n4 = eng.get_node("NOGO-04")
    assert n3 is not None and n4 is not None
    assert r"\frac{3}{2}" in n3.statement and r"\\frac" not in n3.statement

    # 4. Updating existing claim when a single new Lab Note changed attaches that new Lab Note
    write_lab_note(tmp_path, slug="stage2", title="Stage 2", body="Updated result with new evidence.")
    update_delta = {
        "update_claims": [
            {
                "id": "NOGO-03",
                "title": "Exhaustive search rules out Q=3 W=4 pairs",
                "statement": "Confirmed zero encodings with \\\\ge 1 check.",
                "artifacts": [],
            }
        ]
    }
    curator3 = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: json.dumps(update_delta),
    )
    rep_upd = curator3.curate()
    assert "NOGO-03" in rep_upd.updated_claims
    n3_upd = eng.get_node("NOGO-03")
    assert n3_upd is not None
    assert r"\ge 1" in n3_upd.statement and r"\\ge" not in n3_upd.statement
    assert "lemmata/notes/stage2.md" in {a.file for a in n3_upd.artifacts}

    # 5. Structured BACKTRACKS.md change triggers Stage A curation even without a new Lab Note
    append_backtrack(
        tmp_path / "lemmata" / "BACKTRACKS.md",
        BacktrackEntry(
            id="BT-001",
            title="Naive grid stalls at high density",
            regime={"density": 0.9},
            hypothesis="Uniform mesh resolves steep boundary layer",
            reason_ruled_out="Diverges numerically.",
            evidence_refs=["run-inflight"],
        ),
    )
    st_bt = curator3.run_stage_a()
    assert st_bt.should_run_stage_b is True
    assert len(st_bt.evidence.backtracks_digest) == 1
    assert st_bt.evidence.backtracks_digest[0]["evidence_refs"] == ["run-inflight"]
    assert st_bt.evidence.backtracks_digest[0]["source_file"] == "lemmata/BACKTRACKS.md"
    # Second curate pass after persisting watermark skips cleanly
    curator3_noop = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: json.dumps({"skip_reason": "noted"}),
    )
    assert curator3_noop.curate().skipped is True
    assert curator3_noop.curate().skipped is True


@pytest.mark.unit
def test_iteration3_review_hardening_regressions(tmp_path: Path) -> None:
    from lemmata_core import (
        ArtifactRef,
        RunCard,
        RunStatus,
        normalize_double_escaped_latex,
    )
    from lemmata_kg.curator import _next_sibling_claim_id
    from lemmata_kg.notes import detect_split_brain_notes
    from lemmata_runs import LemmataRunStore

    # 1. Subscripted macros, math braces/norms, tilde fences, and Windows paths
    raw_tex = (
        r"Flux $\\Phi_{\\mathrm{ext}} / \\Phi_0 = 0.5$, $\\omega_{01}$, $\\cos2\\theta$, "
        r"$\\{0, 1\\}$, $\\|\\psi\\|$, $f:\\mathbb{R}$, path C:\\Users\\alice\\notes.md, "
        "~~~latex\n\\\\frac{1}{2}\n~~~ and ``a ` \\\\frac{1}{2}``."
    )
    fixed_tex = normalize_double_escaped_latex(raw_tex)
    assert r"$\Phi_{\mathrm{ext}} / \Phi_0 = 0.5$" in fixed_tex
    assert r"$\omega_{01}$" in fixed_tex
    assert r"$\cos2\theta$" in fixed_tex
    assert r"$\{0, 1\}$" in fixed_tex
    assert r"$\|\psi\|$" in fixed_tex
    assert r"$f:\mathbb{R}$" in fixed_tex
    assert r"C:\\Users\\alice\\notes.md" in fixed_tex
    assert "~~~latex\n\\\\frac{1}{2}\n~~~" in fixed_tex
    assert "``a ` \\\\frac{1}{2}``" in fixed_tex

    # 2. Same-pass colliding IDs keep Claim 1's edges instead of hijacking them onto Claim 2
    write_lab_note(tmp_path, slug="s1", title="S1", body="Baseline note.")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "s1.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "figs").mkdir()
    (tmp_path / "figs" / "f1.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    delta_coll = {
        "new_claims": [
            {
                "id": "A-01",
                "kind": "assumption",
                "title": "Hamiltonian baseline assumption",
                "statement": "Baseline qubit model.",
                "artifacts": [
                    {"file": "figs/f1.png", "label": r"Gap $\\omega_0$ vs flux $\\Phi_0$"}
                ],
            },
            {
                "id": "NOGO-03",
                "kind": "numeric",
                "title": "Exhaustive search rules out Q=3 W=4 pairs",
                "statement": "All 6,918 index-2 pairs fail at Q=3 W=4.",
                "artifacts": [],
            },
            {
                "id": "NOGO-03",
                "kind": "numeric",
                "title": "BCC lattice eliminates five-qubit weight-three ansatz",
                "statement": "All 686 BCC candidates fail at Q=5 W=3.",
                "artifacts": [],
            },
        ],
        "new_edges": [
            {"source": "NOGO-03", "target": "A-01", "kind": "assumes", "note": r"Uses $\\omega_0$"}
        ],
    }
    cur = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: json.dumps(delta_coll),
    )
    rep = cur.curate()
    assert rep.created_claims == ["A-01", "NOGO-03", "NOGO-04"]
    eng = KnowledgeGraphEngine(tmp_path)
    edges = [(e.source, e.kind.value, e.target, e.note) for e in eng.list_edges()]
    assert ("NOGO-03", "assumes", "A-01", r"Uses $\omega_0$") in edges
    assert not any(e[0] == "NOGO-04" for e in edges)
    assert any("Ambiguous edge reference" in w for w in rep.warnings)
    a01 = eng.get_node("A-01")
    assert a01 is not None and a01.artifacts[0].label == r"Gap $\omega_0$ vs flux $\Phi_0$"

    # 3. _next_sibling_claim_id is case-insensitive, terminates on >=17-digit IDs, and never collides
    taken = {"nogo-04", "FOO", *(f"FOO{c}" for c in "bcdefghijklmnopqrstuvwxyz"), "FOO_2"}
    assert _next_sibling_claim_id("NOGO-03", taken) == "NOGO-05"
    sib = _next_sibling_claim_id("FOO", taken)
    assert sib.lower() not in {t.lower() for t in taken} and len(sib) <= 16
    long_num_id = "RUN_17123456789012345"
    sib_long = _next_sibling_claim_id(long_num_id, {long_num_id})
    assert sib_long.lower() != long_num_id.lower() and len(sib_long) <= 16

    # 4. update_claims sole-note fallback does NOT pollute explicit-artifact, archival, or untouched protected claims
    eng.upsert_node(
        ClaimNode(
            id="PROT-01",
            kind=ClaimKind.NUMERIC,
            title="Accepted protected claim",
            statement="Immutable accepted statement.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(file="lemmata/notes/s1.md", role="lab_note")],
        ),
        actor="user",
    )
    write_lab_note(tmp_path, slug="s2", title="S2", body="Stage 2 note.")
    delta_upd = {
        "update_claims": [
            {
                "id": "A-01",
                "title": "Hamiltonian baseline assumption",
                "statement": "Baseline qubit model updated with explicit script.",
                "artifacts": [{"file": "scripts/s1.py"}],
            },
            {
                "id": "NOGO-04",
                "priority": "archived",
                "status": "superseded",
                "statement": "Superseded by newer search.",
                "artifacts": [],
            },
            {
                "id": "PROT-01",
                "title": "Accepted protected claim",
                "statement": "Immutable accepted statement.",
                "artifacts": [],
            },
        ],
        "new_edges": [
            {"source": "PROT-01", "target": "A-01", "kind": "assumes", "note": r"Checks $\\chi_0$"}
        ],
    }
    cur2 = BackgroundKnowledgeCurator(
        tmp_path,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: json.dumps(delta_upd),
    )
    rep2 = cur2.curate()
    a01_after = eng.get_node("A-01")
    n4_after = eng.get_node("NOGO-04")
    assert a01_after is not None and "lemmata/notes/s2.md" not in {a.file for a in a01_after.artifacts}
    assert n4_after is not None and "lemmata/notes/s2.md" not in {a.file for a in n4_after.artifacts}
    # Only the protected edge PR should be created (NOT a spurious node-update PR for PROT-01)
    assert len(rep2.proposals_created) == 1
    pr = eng.load_proposal(rep2.proposals_created[0])
    assert pr is not None
    assert pr.operations == [
        {
            "op": "add_edge",
            "source": "PROT-01",
            "target": "A-01",
            "kind": "assumes",
            "valence": 1.0,
            "note": r"Checks $\chi_0$",
        }
    ]

    # 5. CANCELLED run does not fire Stage B and does not suppress a later retried SUCCESS
    store = LemmataRunStore(tmp_path)
    store.log_run(RunCard(run_id="run-retry", name="retry", status=RunStatus.CANCELLED))
    calls = 0

    def _count_gen(*_: object) -> str:
        nonlocal calls
        calls += 1
        return json.dumps({"skip_reason": "noop"})

    cur3 = BackgroundKnowledgeCurator(
        tmp_path, config=CuratorConfig(backend="acpira"), acpira_generate=_count_gen
    )
    assert cur3.curate().skipped is True
    assert calls == 0
    store.log_run(RunCard(run_id="run-retry", name="retry", status=RunStatus.SUCCESS))
    st_retry = cur3.run_stage_a()
    assert [r.run_id for r in st_retry.evidence.new_runs] == ["run-retry"]

    # 6. detect_split_brain_notes ignores symlinks into lemmata/notes/, hidden subdirs, and README.md
    (tmp_path / "notes" / ".obsidian").mkdir(parents=True)
    (tmp_path / "notes" / ".obsidian" / "workspace.md").write_text("# Hidden\n", encoding="utf-8")
    (tmp_path / "notes" / "README.md").write_text("# Readme\n", encoding="utf-8")
    (tmp_path / "notes" / "link.md").symlink_to(tmp_path / "lemmata" / "notes" / "s1.md")
    (tmp_path / "notes" / "real_stray.md").write_text("# Real stray\n", encoding="utf-8")
    assert detect_split_brain_notes(tmp_path) == ["notes/real_stray.md"]


@pytest.mark.unit
def test_iteration4_watermarks_worker_log_regime_merge_and_run_backfill(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lemmata_core import RunCard, RunStatus, VerificationContract
    from lemmata_kg import curate_trigger
    from lemmata_kg.curate_trigger import run_debounced_curation_worker
    from lemmata_kg.curator import (
        ClaimProposalDelta,
        CurationDelta,
        _merge_regime_canonical,
        apply_curation_delta,
        load_curator_state,
    )
    from lemmata_runs import LemmataRunStore
    from lemmata_verify import PhysicsVerificationGate

    # 1. Regime canonicalization reuses existing key spelling on case/separator match
    merged_reg = _merge_regime_canonical(
        {"Mode Count": 30, "domain_length": 2.0},
        {"mode_count": 32, "Domain Length": 2.5, "degree": 2},
    )
    assert merged_reg == {"Mode Count": 32, "domain_length": 2.5, "degree": 2}

    # 2. Updating a claim + adding edges keeps ALL watermarks synced & exposes regime in digest
    ws = tmp_path / "ws_wm"
    scripts = ws / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "bench.py").write_text("x = 1\n", encoding="utf-8")
    store = LemmataRunStore(ws)
    store.log_run(
        RunCard(
            run_id="run-bench1",
            name="bench1",
            status=RunStatus.SUCCESS,
            source_files=["scripts/bench.py"],
            observables={"alpha": 1.23},
        )
    )
    write_lab_note(ws, slug="n1", title="Setup", body="Initial benchmark α = 1.23.")
    delta_pass1 = {
        "new_claims": [
            {
                "id": "BASE-01",
                "kind": "numeric",
                "title": "Benchmark gives alpha 1.23",
                "summary": "Initial benchmark.",
                "statement": "Benchmark run yielded alpha = 1.23.",
                "regime": {"Mode Count": 30},
                "artifacts": [{"file": "scripts/bench.py"}],
            },
            {
                "id": "DEP-01",
                "kind": "numeric",
                "title": "Downstream estimate uses BASE-01",
                "summary": "Dependent run.",
                "statement": "Dependent result based on BASE-01.",
                "artifacts": [{"file": "lemmata/notes/n1.md"}],
            },
        ],
        "new_edges": [{"source": "DEP-01", "target": "BASE-01", "kind": "depends_on"}],
    }
    cur = BackgroundKnowledgeCurator(
        ws, config=CuratorConfig(backend="acpira"), acpira_generate=lambda *_: json.dumps(delta_pass1)
    )
    rep1 = cur.curate()
    assert set(rep1.created_claims) == {"BASE-01", "DEP-01"}
    # Deterministic run_id backfill on numeric claim matching source_files
    eng = KnowledgeGraphEngine(ws)
    base_node = eng.get_node("BASE-01")
    assert base_node is not None and any(a.run_id == "run-bench1" for a in base_node.artifacts)

    # Pass 2 updates BASE-01 AND creates NEW-01 + edges; Stage A digest includes regime keys
    write_lab_note(ws, slug="n2", title="Update", body="Updated benchmark α = 1.25 and new check.")
    cur2 = BackgroundKnowledgeCurator(
        ws, config=CuratorConfig(backend="acpira"), acpira_generate=lambda *_: json.dumps(delta_pass2)
    )
    st2 = cur2.run_stage_a()
    base_digest = next(d for d in st2.evidence.existing_claims_digest if d["id"] == "BASE-01")
    assert base_digest["regime"] == {"Mode Count": 30}

    delta_pass2 = {
        "new_claims": [
            {
                "id": "NEW-01",
                "kind": "analytic",
                "title": "Exact symmetry holds identically",
                "summary": "Parity conserved.",
                "statement": "Exact symmetry holds for all orders.",
                "artifacts": [{"file": "lemmata/notes/n2.md"}],
            }
        ],
        "update_claims": [
            {
                "id": "BASE-01",
                "kind": "numeric",
                "title": "Benchmark gives alpha 1.25",
                "summary": "Updated benchmark.",
                "statement": "Updated benchmark yielded alpha = 1.25.",
                "artifacts": [{"file": "lemmata/notes/n2.md"}],
            }
        ],
        "new_edges": [
            {"source": "DEP-01", "target": "NEW-01", "kind": "depends_on"},
            {"source": "NEW-01", "target": "BASE-01", "kind": "supports"},
        ],
    }
    rep2 = cur2.curate()
    assert rep2.created_claims == ["NEW-01"]
    assert "BASE-01" in rep2.updated_claims
    wm = cur2.load_state().curator_last_semantic_sha256
    for cid in ("BASE-01", "DEP-01", "NEW-01"):
        live = eng.get_node(cid)
        assert live is not None
        assert wm.get(cid) == live.semantic_sha256()

    # 3. Cancelled run WITH observables fires Stage B and does NOT suppress a later retried SUCCESS
    store.log_run(
        RunCard(
            run_id="run-partial-1",
            name="partial",
            status=RunStatus.CANCELLED,
            source_files=["scripts/bench.py"],
            observables={"partial_val": 7.5},
        )
    )
    st_cancel = cur2.run_stage_a()
    assert st_cancel.should_run_stage_b is True
    assert [r.run_id for r in st_cancel.evidence.new_runs] == ["run-partial-1"]
    cur_noop = BackgroundKnowledgeCurator(
        ws, config=CuratorConfig(backend="acpira"), acpira_generate=lambda *_: json.dumps({"skip_reason": "noted"})
    )
    cur_noop.curate()
    assert cur_noop.run_stage_a().should_run_stage_b is False
    # Retried SUCCESS with the same run_id still fires Stage B
    store.log_run(
        RunCard(
            run_id="run-partial-1",
            name="partial",
            status=RunStatus.SUCCESS,
            source_files=["scripts/bench.py"],
            observables={"final_val": 8.0},
        )
    )
    st_retried = cur_noop.run_stage_a()
    assert st_retried.should_run_stage_b is True
    assert [r.run_id for r in st_retried.evidence.new_runs] == ["run-partial-1"]
    cur_noop.curate()

    # 4. run_id backfill preserves explicit receipt_id and never binds FAILED or ambiguous multi-runs
    ws_bf = tmp_path / "ws_backfill"
    (ws_bf / "scripts").mkdir(parents=True)
    sweep_py = ws_bf / "scripts" / "sweep.py"
    sweep_py.write_text("val = 2.0\n", encoding="utf-8")
    store_bf = LemmataRunStore(ws_bf)
    store_bf.log_run(
        RunCard(run_id="run-fail", name="f", status=RunStatus.FAILED, source_files=["scripts/sweep.py"])
    )
    store_bf.log_run(
        RunCard(run_id="run-ok-1", name="ok1", status=RunStatus.SUCCESS, source_files=["scripts/sweep.py"])
    )
    store_bf.log_run(
        RunCard(run_id="run-ok-2", name="ok2", status=RunStatus.SUCCESS, source_files=["scripts/sweep.py"])
    )
    rcpt2 = PhysicsVerificationGate(ws_bf).verify_contract(
        VerificationContract(contract_id="c2", title="Check run 2"),
        metrics={"x": 2.0},
        run_id="run-ok-2",
        source_files=[sweep_py],
    )
    cur_bf = BackgroundKnowledgeCurator(
        ws_bf,
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: json.dumps(
            {
                "new_claims": [
                    {
                        "id": "RCPT-01",
                        "kind": "numeric",
                        "title": "Verified run 2 result",
                        "summary": "Verified.",
                        "statement": "Run 2 passed checks.",
                        "receipt_id": rcpt2.receipt_id,
                        "artifacts": [{"file": "scripts/sweep.py"}],
                    },
                    {
                        "id": "AMBIG-01",
                        "kind": "numeric",
                        "title": "Ambiguous multi-run summary",
                        "summary": "Two runs share script.",
                        "statement": "Multiple runs executed scripts/sweep.py.",
                        "artifacts": [{"file": "scripts/sweep.py"}],
                    },
                ]
            }
        ),
    )
    cur_bf.curate()
    eng_bf = KnowledgeGraphEngine(ws_bf)
    rcpt_node = eng_bf.get_node("RCPT-01")
    ambig_node = eng_bf.get_node("AMBIG-01")
    assert rcpt_node is not None and any(
        a.role == "verification_receipt" and a.run_id == "run-ok-2" for a in rcpt_node.artifacts
    )
    assert ambig_node is not None and not any(a.run_id for a in ambig_node.artifacts)

    # 5. Partial-pass exception preserves written watermarks without clobbering concurrent state
    ws_part = tmp_path / "ws_partial"
    eng_part = KnowledgeGraphEngine(ws_part)
    stale_caller_state, _ = load_curator_state(ws_part / ".lemmata" / "kg_curator_state.json")
    stale_caller_state.last_run_ids = []
    # Disk already recorded a concurrent pass's run_id
    disk_state = stale_caller_state.model_copy(update={"last_run_ids": ["run-concurrent-99"]})
    from lemmata_kg.curator import save_curator_state

    save_curator_state(disk_state, ws_part / ".lemmata" / "kg_curator_state.json")
    eng_part.upsert_node(ClaimNode(id="FAIL-TGT", title="T", statement="Orig", curated_by="curator"))
    from lemmata_kg.engine import update_curator_watermarks

    update_curator_watermarks(
        ws_part,
        updates={"FAIL-TGT": eng_part.get_node("FAIL-TGT").semantic_sha256()},
        create_if_missing=True,
    )
    orig_upsert = eng_part.upsert_node

    def _boom_on_second(node: ClaimNode, *args: Any, **kwargs: Any) -> ClaimNode:
        res = orig_upsert(node, *args, **kwargs)
        if node.id == "OK-FIRST":
            p = eng_part.store.claim_path("FAIL-TGT")
            p.write_text(p.read_text(encoding="utf-8").replace("Orig", "Human edit"), encoding="utf-8")
        return res

    monkeypatch.setattr(eng_part, "upsert_node", _boom_on_second)
    with pytest.raises(ValueError, match="changed|conflict"):
        apply_curation_delta(
            ws_part,
            CurationDelta(
                new_claims=[ClaimProposalDelta(id="OK-FIRST", title="Ok", statement="Created first.")],
                update_claims=[ClaimProposalDelta(id="FAIL-TGT", title="T", statement="Conflict")],
            ),
            engine=eng_part,
            state=stale_caller_state,
        )
    after_part, _ = load_curator_state(ws_part / ".lemmata" / "kg_curator_state.json")
    assert after_part.last_run_ids == ["run-concurrent-99"]
    assert after_part.curator_last_semantic_sha256.get("OK-FIRST") == eng_part.get_node("OK-FIRST").semantic_sha256()

    # 6. Debounced worker writes status fields, records error branch, and redirects worker log
    (ws / "lemmata" / "config.yaml").write_text(
        "curator:\n  backend: acpira\n  trigger_on_milestones: true\n", encoding="utf-8"
    )
    run_debounced_curation_worker(
        ws,
        force=False,
        curator_factory=lambda r: BackgroundKnowledgeCurator(
            r, config=CuratorConfig(backend="acpira"), acpira_generate=lambda *_: json.dumps({"skip_reason": "noop"})
        ),
    )
    deb = json.loads((ws / ".lemmata" / "curator_debounce.json").read_text(encoding="utf-8"))
    assert deb["last_worker_status"] == "skipped"
    assert deb["last_worker_skip_reason"] == "no_substantive_evidence"
    assert deb["last_worker_error"] == ""

    def _failing_factory(_r: Path) -> BackgroundKnowledgeCurator:
        raise RuntimeError("backend boom")

    with pytest.raises(RuntimeError, match="backend boom"):
        run_debounced_curation_worker(ws, force=False, curator_factory=_failing_factory)
    deb_err = json.loads((ws / ".lemmata" / "curator_debounce.json").read_text(encoding="utf-8"))
    assert deb_err["last_worker_status"] == "error"
    assert "backend boom" in deb_err["last_worker_error"]
    assert deb_err["last_worker_skip_reason"] == ""
    assert deb_err["last_worker_created_claims"] == 0

    # _default_spawn_detached directs stdout/stderr to .lemmata/curator_worker.log and doesn't double-spawn
    popen_calls = 0

    def _fail_popen(*args: Any, **kwargs: Any) -> Any:
        nonlocal popen_calls
        popen_calls += 1
        assert kwargs.get("stdout") is not None
        assert kwargs.get("stdout") is kwargs.get("stderr")
        raise OSError("missing exe")

    monkeypatch.setattr(curate_trigger.subprocess, "Popen", _fail_popen)
    with pytest.raises(OSError, match="missing exe"):
        curate_trigger._default_spawn_detached(["nonexistent"], ws)
    assert popen_calls == 1
    assert (ws / ".lemmata" / "curator_worker.log").is_file()


@pytest.mark.unit
def test_iteration5_curator_resilience_taxonomy_fallback_cycle_and_cli_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess
    import sys

    from lemmata_cli.scaffolder import init_physics_project
    from lemmata_core import CuratorConfig, EdgeKind
    from lemmata_kg import KnowledgeGraphEngine
    from lemmata_kg.curate_trigger import run_debounced_curation_worker
    from lemmata_kg.curator import (
        BackgroundKnowledgeCurator,
        CurationDelta,
        EvidenceBundle,
        apply_curation_delta,
        extract_curation_delta,
        parse_curation_delta_with_warnings,
    )
    from pydantic import ValidationError

    raw_delta = {
        "new_claims": [
            {"id": "A-01", "kind": "assumption", "title": "Model setup", "statement": "Base model."},
        ],
        "new_edges": [
            {"src": " A-01 ", "dst": " B-01 ", "kind": "contradicts", "note": "Rules out B"},
            {"source": "A-01", "target": "C-01", "kind": "totally_invalid_edge_kind"},
            {"from": "A-01", "to": "D-01", "kind": "backs"},
            {"from": "OLD-01", "to": "NEW-01", "kind": "refuted_by"},
            {"source": "OLD-02", "target": "NEW-02", "kind": "contradicted-by"},
            {"source": "A-01", "target": "B-01", "kind": "updates"},
            {"source": "   ", "target": "B-01", "kind": "supports"},
        ],
    }
    salvaged, salvage_warns = parse_curation_delta_with_warnings(raw_delta)
    assert len(salvaged.new_claims) == 1
    assert [(e.source, e.target, e.kind) for e in salvaged.new_edges] == [
        ("A-01", "B-01", EdgeKind.REFUTES),
        ("A-01", "D-01", EdgeKind.SUPPORTS),
        ("NEW-01", "OLD-01", EdgeKind.REFUTES),
        ("NEW-02", "OLD-02", EdgeKind.REFUTES),
    ]
    assert len(salvage_warns) == 3
    assert any("new_edges[1]" in w for w in salvage_warns)

    with pytest.raises(ValidationError):
        parse_curation_delta_with_warnings(
            {"new_edges": [{"source": "A", "target": "B", "kind": "nonsense"}]}
        )
    with pytest.raises(ValidationError):
        parse_curation_delta_with_warnings(
            {
                "new_edges": [{"source": "A", "target": "B", "kind": "nonsense"}],
                "skip_reason": "partial",
            }
        )
    with pytest.raises(ValidationError):
        parse_curation_delta_with_warnings({"new_edges": "not-a-list", "skip_reason": "partial"})

    _, b_missing, _ = extract_curation_delta(
        EvidenceBundle(),
        config=CuratorConfig(backend="acpira"),
        acpira_generate=None,
    )
    assert b_missing is None
    d_miss, _, _ = extract_curation_delta(
        EvidenceBundle(),
        config=CuratorConfig(backend="acpira"),
        acpira_generate=None,
    )
    assert d_miss.skip_reason == "no_available_backend"

    d_to, b_to, _ = extract_curation_delta(
        EvidenceBundle(),
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: (_ for _ in ()).throw(RuntimeError("DEADLINE_EXCEEDED after 3m")),
    )
    assert b_to is None and d_to.skip_reason == "backend_timeout"

    d_flag, b_flag, _ = extract_curation_delta(
        EvidenceBundle(),
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: (_ for _ in ()).throw(RuntimeError("unknown flag --print-timeout")),
    )
    assert b_flag is None and d_flag.skip_reason == "backend_error"

    d_fnf, b_fnf, _ = extract_curation_delta(
        EvidenceBundle(),
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: (_ for _ in ()).throw(FileNotFoundError("missing temp file")),
    )
    assert b_fnf is None and d_fnf.skip_reason == "backend_error"

    d_val, b_val, _ = extract_curation_delta(
        EvidenceBundle(),
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: "not json at all",
    )
    assert b_val is None and d_val.skip_reason == "backend_validation_error"

    d_err, b_err, _ = extract_curation_delta(
        EvidenceBundle(),
        config=CuratorConfig(backend="acpira"),
        acpira_generate=lambda *_: (_ for _ in ()).throw(RuntimeError("unexpected crash")),
    )
    assert b_err is None and d_err.skip_reason == "backend_error"

    ws = tmp_path / "ws_worker"
    init_physics_project(ws)
    (ws / "lemmata" / "config.yaml").write_text(
        "curator:\n  backend: acpira\n  trigger_on_milestones: true\n", encoding="utf-8"
    )
    write_lab_note(ws, slug="s1", title="S1", body="Measured omega_0 = 5.1 GHz.")
    run_debounced_curation_worker(
        ws,
        curator_factory=lambda r: BackgroundKnowledgeCurator(
            r,
            config=CuratorConfig(backend="acpira"),
            acpira_generate=lambda *_: json.dumps(
                {
                    "new_claims": [
                        {
                            "id": "M-01",
                            "kind": "numeric",
                            "title": "Frequency equals 5.1 GHz",
                            "statement": "Measured omega_0 = 5.1 GHz.",
                            "artifacts": [{"file": "lemmata/notes/s1.md", "role": "lab_note"}],
                        }
                    ]
                }
            ),
        ),
    )
    run_debounced_curation_worker(
        ws,
        curator_factory=lambda r: BackgroundKnowledgeCurator(
            r,
            config=CuratorConfig(backend="acpira"),
            acpira_generate=lambda *_: json.dumps({"skip_reason": "noop"}),
        ),
    )
    deb_after_skip = json.loads((ws / ".lemmata" / "curator_debounce.json").read_text(encoding="utf-8"))
    assert deb_after_skip["last_worker_status"] == "skipped"
    assert deb_after_skip["last_non_skipped_status"] == "ok"
    assert deb_after_skip["last_non_skipped_created_claims"] == 1
    assert len(deb_after_skip["worker_history"]) == 2
    assert [h["status"] for h in deb_after_skip["worker_history"]] == ["ok", "skipped"]

    write_lab_note(ws, slug="s2", title="S2", body="Second note omega_1 = 6.2 GHz.")
    run_debounced_curation_worker(
        ws,
        curator_factory=lambda r: BackgroundKnowledgeCurator(
            r,
            config=CuratorConfig(backend="acpira"),
            acpira_generate=lambda *_: "not valid json",
        ),
    )
    deb_val_err = json.loads((ws / ".lemmata" / "curator_debounce.json").read_text(encoding="utf-8"))
    assert deb_val_err["last_worker_status"] == "error"
    assert deb_val_err["last_worker_skip_reason"] == "backend_validation_error"
    assert deb_val_err["last_non_skipped_status"] == "error"
    assert deb_val_err["worker_history"][-1]["status"] == "error"

    ws_trail = tmp_path / "ws_trail"
    init_physics_project(ws_trail)
    (ws_trail / "lemmata" / "config.yaml").write_text(
        "curator:\n  backend: acpira\n  trigger_on_milestones: true\n", encoding="utf-8"
    )
    write_lab_note(ws_trail, slug="t1", title="T1", body="Trailing pass test delta = 1.0.")
    pass_count = 0

    def _trailing_gen(*_: Any) -> str:
        nonlocal pass_count
        pass_count += 1
        if pass_count == 1:
            from lemmata_kg.curate_trigger import _write_debounce_deadline

            _write_debounce_deadline(ws_trail, due_epoch=time.time() + 0.05, reason="mid_pass")
            return json.dumps(
                {
                    "new_claims": [
                        {
                            "id": "T-01",
                            "kind": "numeric",
                            "title": "Trailing pass claim",
                            "statement": "Delta = 1.0.",
                            "artifacts": [{"file": "lemmata/notes/t1.md", "role": "lab_note"}],
                        }
                    ]
                }
            )
        return json.dumps({"skip_reason": "noop"})

    import time

    run_debounced_curation_worker(
        ws_trail,
        wait_debounce=True,
        curator_factory=lambda r: BackgroundKnowledgeCurator(
            r, config=CuratorConfig(backend="acpira"), acpira_generate=_trailing_gen
        ),
    )
    deb_trail = json.loads((ws_trail / ".lemmata" / "curator_debounce.json").read_text(encoding="utf-8"))
    assert deb_trail["last_worker_status"] == "skipped"
    assert deb_trail["last_non_skipped_status"] == "ok"
    assert deb_trail["last_non_skipped_created_claims"] == 1
    assert [h["status"] for h in deb_trail["worker_history"]] == ["ok", "skipped"]

    ws_root = tmp_path / "ws_root_notes"
    init_physics_project(ws_root)
    (ws_root / "notes").mkdir()
    (ws_root / "notes" / "stage1.md").write_text("# Stage 1\n\nEnergy E0 = 1.25 eV.\n", encoding="utf-8")
    (ws_root / "progress.md").write_text("# Progress\n\nCompleted stage 1.\n", encoding="utf-8")
    st_root = BackgroundKnowledgeCurator(ws_root).run_stage_a()
    assert st_root.should_run_stage_b is True
    assert {n.path for n in st_root.evidence.lab_notes} == {"notes/stage1.md", "progress.md"}
    assert any("read-only fallback" in w for w in st_root.warnings)

    write_lab_note(ws_root, slug="tracked", title="Tracked", body="Tracked content.")
    st_tracked = BackgroundKnowledgeCurator(ws_root).run_stage_a()
    assert [n.path for n in st_tracked.evidence.lab_notes] == ["lemmata/notes/tracked.md"]

    ws_cyc = tmp_path / "ws_cycle"
    init_physics_project(ws_cyc)
    eng_cyc = KnowledgeGraphEngine(ws_cyc)
    rep_cyc = apply_curation_delta(
        ws_cyc,
        CurationDelta(
            new_claims=[
                {"id": "C-A", "kind": "assumption", "title": "A", "statement": "A", "cluster": "Theory"},
                {"id": "C-B", "kind": "numeric", "title": "B", "statement": "B", "cluster": "Numerics"},
                {"id": "C-B2", "kind": "numeric", "title": "B2", "statement": "B2", "cluster": "numerics"},
                {"id": "Q-1", "kind": "question", "title": "Open Q", "statement": "Q?", "cluster": "Numerics"},
            ],
            new_edges=[
                {"source": "C-A", "target": "C-B", "kind": "supports"},
                {"source": "C-B2", "target": "C-A", "kind": "supports"},
                {"source": "Q-1", "target": "C-A", "kind": "supports"},
            ],
        ),
        engine=eng_cyc,
    )
    assert rep_cyc.created_edges == 2
    assert any("inter-section cycle" in w for w in rep_cyc.warnings)

    rep_flip = apply_curation_delta(
        ws_cyc,
        CurationDelta(
            new_edges=[
                {"source": "C-B", "target": "C-A", "kind": "supports"},
                {"source": "C-A", "target": "C-B", "kind": "supports", "remove": True},
            ]
        ),
        engine=eng_cyc,
    )
    assert rep_flip.removed_edges == 1
    assert rep_flip.created_edges == 1

    proc = subprocess.run(
        [sys.executable, "-m", "lemmata_cli", "--help"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0
    assert "RuntimeWarning" not in proc.stderr


@pytest.mark.unit
def test_update_claims_preserves_refuted_status_when_omitted(tmp_path: Path) -> None:
    from lemmata_cli.scaffolder import init_physics_project
    from lemmata_kg import KnowledgeGraphEngine, apply_curation_delta

    init_physics_project(tmp_path)
    eng = KnowledgeGraphEngine(tmp_path)
    apply_curation_delta(
        tmp_path,
        CurationDelta(
            new_claims=[
                {
                    "id": "METHOD-01",
                    "kind": "analytic",
                    "title": "Explicit integrator diverges at coarse step",
                    "statement": "Explicit time stepping fails above the stability bound.",
                    "status": "refuted",
                }
            ]
        ),
        engine=eng,
    )
    m1_init = eng.get_node("METHOD-01")
    assert m1_init is not None
    assert m1_init.status == EpistemicStatus.REFUTED
    assert m1_init.kind == ClaimKind.ANALYTIC

    apply_curation_delta(
        tmp_path,
        CurationDelta(
            new_claims=[
                {
                    "id": "METHOD-02",
                    "kind": "numeric",
                    "title": "Implicit integrator remains stable at coarse step",
                    "statement": "Implicit time stepping removes the step-size instability.",
                }
            ],
            update_claims=[
                {
                    "id": "METHOD-01",
                    "priority": "archived",
                    "priority_rationale": "Superseded by implicit integrator.",
                    "append_statement": "Superseded by implicit integrator.",
                }
            ],
            new_edges=[
                {"source": "METHOD-02", "target": "METHOD-01", "kind": "supersedes"},
            ],
        ),
        engine=eng,
    )
    m1 = eng.get_node("METHOD-01")
    assert m1 is not None
    assert m1.status == EpistemicStatus.REFUTED
    assert m1.kind == ClaimKind.ANALYTIC
    assert m1.priority == ClaimPriority.ARCHIVED

    apply_curation_delta(
        tmp_path,
        CurationDelta.model_validate(
            {
                "update_claims": [
                    {
                        "id": "METHOD-01",
                        "kind": None,
                        "status": None,
                        "priority": "",
                        "append_statement": "Confirmed archived after follow-up check.",
                    }
                ]
            }
        ),
        engine=eng,
    )
    m1_after = eng.get_node("METHOD-01")
    assert m1_after is not None
    assert m1_after.status == EpistemicStatus.REFUTED
    assert m1_after.kind == ClaimKind.ANALYTIC
    assert m1_after.priority == ClaimPriority.ARCHIVED


@pytest.mark.unit
def test_curator_backfills_run_provenance_and_multi_note_mentions(tmp_path: Path) -> None:
    from lemmata_cli.scaffolder import init_physics_project
    from lemmata_core import RunCard, RunStatus
    from lemmata_kg import KnowledgeGraphEngine, analyze_knowledge_graph, apply_curation_delta
    from lemmata_kg.curator import EvidenceBundle
    from lemmata_kg.notes import discover_lab_notes

    ws_run = tmp_path / "ws_run"
    init_physics_project(ws_run)
    script = ws_run / "scripts" / "sweep.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("print('ok')\n", encoding="utf-8")
    run_card = RunCard(
        run_id="run-1234abcd",
        name="sweep",
        status=RunStatus.SUCCESS,
        source_files=["scripts/sweep.py"],
        observables={"gap": 1.25},
    )
    ev_run = EvidenceBundle(new_runs=[run_card], lab_notes=[])
    eng_run = KnowledgeGraphEngine(ws_run)
    apply_curation_delta(
        ws_run,
        CurationDelta(
            new_claims=[
                {
                    "id": "NUM-01",
                    "kind": "numeric",
                    "title": "Sweep yields finite spectral gap",
                    "statement": "Computed gap is 1.25.",
                    "artifacts": [],
                }
            ]
        ),
        engine=eng_run,
        evidence=ev_run,
    )
    num1 = eng_run.get_node("NUM-01")
    assert num1 is not None
    assert any(a.run_id == "run-1234abcd" for a in num1.artifacts)
    assert any(a.file == "scripts/sweep.py" for a in num1.artifacts)
    audit_run = analyze_knowledge_graph(ws_run, include_corpus_coverage=False)
    assert audit_run.ungrounded_claim_ids == []

    ws_failed = tmp_path / "ws_failed"
    init_physics_project(ws_failed)
    failed_script = ws_failed / "scripts" / "broken.py"
    failed_script.parent.mkdir(parents=True, exist_ok=True)
    failed_script.write_text("raise RuntimeError('boom')\n", encoding="utf-8")
    ev_failed = EvidenceBundle(
        new_runs=[
            RunCard(
                run_id="run-failed01",
                name="broken",
                status=RunStatus.FAILED,
                source_files=["scripts/broken.py"],
            )
        ],
        lab_notes=[],
    )
    eng_failed = KnowledgeGraphEngine(ws_failed)
    apply_curation_delta(
        ws_failed,
        CurationDelta(
            new_claims=[
                {
                    "id": "NUM-FAIL",
                    "kind": "numeric",
                    "title": "Unconfirmed draft estimate",
                    "statement": "Preliminary estimate is 0.42.",
                    "artifacts": [],
                }
            ]
        ),
        engine=eng_failed,
        evidence=ev_failed,
    )
    num_fail = eng_failed.get_node("NUM-FAIL")
    assert num_fail is not None
    assert num_fail.artifacts == []

    ws_notes = tmp_path / "ws_notes"
    init_physics_project(ws_notes)
    (ws_notes / "lemmata" / "notes" / "note.md").write_text(
        "# Note A\n\nPreliminary setup details.\n", encoding="utf-8"
    )
    (ws_notes / "lemmata" / "notes" / "summary_note.md").write_text(
        "# Note B\n\nMain convergence result.\n", encoding="utf-8"
    )
    notes = discover_lab_notes(ws_notes)
    assert len(notes) == 2
    ev_notes = EvidenceBundle(lab_notes=notes, new_runs=[])
    eng_notes = KnowledgeGraphEngine(ws_notes)
    apply_curation_delta(
        ws_notes,
        CurationDelta(
            new_claims=[
                {
                    "id": "CONV-01",
                    "kind": "numeric",
                    "title": "Convergence holds in summary note",
                    "statement": "See summary_note.md for the converged value.",
                    "artifacts": [],
                }
            ]
        ),
        engine=eng_notes,
        evidence=ev_notes,
    )
    conv1 = eng_notes.get_node("CONV-01")
    assert conv1 is not None
    attached_note_files = [a.file for a in conv1.artifacts if a.file]
    assert attached_note_files == ["lemmata/notes/summary_note.md"]
    audit_notes = analyze_knowledge_graph(ws_notes, include_corpus_coverage=False)
    assert audit_notes.ungrounded_claim_ids == []

    ws_mentions = tmp_path / "ws_mentions"
    init_physics_project(ws_mentions)
    for rel in ("scripts/old.py", "scripts/new.py"):
        p = ws_mentions / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("print('ok')\n", encoding="utf-8")
    runs_pair = [
        RunCard(
            run_id="run-1",
            name="old",
            status=RunStatus.SUCCESS,
            source_files=["scripts/old.py"],
        ),
        RunCard(
            run_id="run-10",
            name="new",
            status=RunStatus.SUCCESS,
            source_files=["scripts/new.py"],
        ),
    ]
    ev_mentions = EvidenceBundle(new_runs=runs_pair, lab_notes=[])
    eng_mentions = KnowledgeGraphEngine(ws_mentions)
    apply_curation_delta(
        ws_mentions,
        CurationDelta(
            new_claims=[
                {
                    "id": "MENT-01",
                    "kind": "numeric",
                    "title": "Converged value from run-10",
                    "statement": "Converged gap from run-10. Verified against baseline.",
                    "artifacts": [{"file": "scripts/new.py", "role": "script"}],
                }
            ]
        ),
        engine=eng_mentions,
        evidence=ev_mentions,
    )
    ment1 = eng_mentions.get_node("MENT-01")
    assert ment1 is not None
    assert {a.run_id for a in ment1.artifacts if a.run_id} == {"run-10"}
    assert [a.file for a in ment1.artifacts if a.file] == ["scripts/new.py"]


@pytest.mark.unit
def test_pr13_curator_stage_b_inputs_include_edges_conventions_warnings_and_presentation_craft(
    tmp_path: Path,
) -> None:
    from lemmata_cli.scaffolder import init_physics_project
    from lemmata_core import ArtifactRef, ConventionLock, KnowledgeEdge, save_conventions
    from lemmata_kg.curator import (
        _CURATOR_SYSTEM_PROMPT,
        load_presentation_craft,
        parse_curation_delta_with_warnings,
        run_stage_a,
    )
    from lemmata_kg.figure_presenter import _build_presenter_prompt
    from lemmata_kg.organizer import CorpusInventory
    from lemmata_kg.synthesizer import _build_stage3_editor_prompt

    ws = tmp_path / "ws_pr13"
    init_physics_project(ws)
    save_conventions(
        ConventionLock(
            energy_unit="GHz",
            labels={"gap_min": r"$\Delta_{\mathrm{min}}$ (GHz)"},
        ),
        ws / "lemmata" / "conventions.yaml",
    )
    (ws / "scripts").mkdir(parents=True, exist_ok=True)
    (ws / "scripts" / "model.py").write_text("x = 1\n", encoding="utf-8")
    fig_rel = "figs/valley.png"
    (ws / "figs").mkdir(parents=True, exist_ok=True)
    (ws / fig_rel).write_bytes(b"\x89PNG\r\n\x1a\n")

    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(
        ClaimNode(
            id="A-01",
            kind=ClaimKind.ASSUMPTION,
            title="Two-mode cavity Hamiltonian fixes symmetry sector",
            summary="Parity symmetry of the two-mode cavity decouples the Hilbert space.",
            statement="We define the two-mode cavity Hamiltonian $H_{\\mathrm{cav}}$.",
            artifacts=[ArtifactRef(file="scripts/model.py", role="script")],
        ),
        actor="curator",
    )
    eng.upsert_node(
        ClaimNode(
            id="B-01",
            kind=ClaimKind.NUMERIC,
            title="Cavity fixed point pins spectral gap to 0.4215 GHz",
            summary="The converged sweep pins the spectral gap to 0.4215 GHz.",
            statement="The converged sweep pins the gap to 0.4215 GHz.",
            artifacts=[
                ArtifactRef(file="scripts/model.py", role="script"),
                ArtifactRef(
                    file=fig_rel,
                    role="figure",
                    label="The converged sweep pins the spectral gap to 0.4215 GHz.",
                ),
            ],
        ),
        actor="curator",
    )
    eng.add_edge(
        KnowledgeEdge(source="B-01", target="A-01", kind=EdgeKind.DEPENDS_ON, note="Uses parity sector"),
        actor="curator",
    )

    write_lab_note(
        ws,
        slug="stage2",
        title="Stage 2 Verification",
        body="Exact diagonalization confirms convergence at cutoff N = 80 with gap 0.4215 GHz.",
    )
    stage_a = run_stage_a(ws, engine=eng)
    assert stage_a.should_run_stage_b is True

    by_id = {item["id"]: item for item in stage_a.evidence.existing_claims_digest}
    assert by_id["B-01"]["edges"] == [
        {"kind": "depends_on", "target": "A-01", "note": "Uses parity sector"}
    ]
    assert stage_a.evidence.conventions["conventions"]["energy_unit"] == "GHz"
    assert stage_a.evidence.conventions["labels"]["gap_min"] == r"$\Delta_{\mathrm{min}}$ (GHz)"
    assert any("duplicates summary" in w for w in stage_a.evidence.graph_warnings)

    craft = load_presentation_craft()
    assert "Three-Medium Synergy" in craft
    assert craft in _CURATOR_SYSTEM_PROMPT
    assert craft in _build_stage3_editor_prompt(CorpusInventory(workspace_root=str(ws), families=[]), [])

    presenter_prompt = _build_presenter_prompt(
        ws,
        figures=[fig_rel],
        scripts=[],
        findings=[],
        study_id=None,
        claim_id=None,
    )
    assert "attached_claims" in presenter_prompt
    assert "The converged sweep pins the spectral gap to 0.4215 GHz." in presenter_prompt

    hoisted_delta, _ = parse_curation_delta_with_warnings(
        {
            "new_claims": [
                {
                    "id": "C-HOIST",
                    "title": "Hoisted edge test",
                    "statement": "Verifies inline edge hoisting.",
                    "edges": [
                        {"target": "A-01", "kind": "depends_on", "note": "Uses base model"},
                        {"from": "OTHER-01", "to": "C-HOIST", "kind": "supports"},
                        {"from": "OLD-01", "to": "C-HOIST", "kind": "refuted_by"},
                        {"source": "", "target": "A-01", "kind": "assumes"},
                    ],
                }
            ],
            "update_claims": [
                {
                    "id": "B-01",
                    "edges": [{"target": "C-HOIST", "kind": "supersedes"}],
                }
            ],
            "new_edges": [],
        }
    )
    edge_triples = [(e.source, e.target, e.kind) for e in hoisted_delta.new_edges]
    assert edge_triples == [
        ("C-HOIST", "A-01", EdgeKind.DEPENDS_ON),
        ("OTHER-01", "C-HOIST", EdgeKind.SUPPORTS),
        ("C-HOIST", "OLD-01", EdgeKind.REFUTES),
        ("C-HOIST", "A-01", EdgeKind.ASSUMES),
        ("B-01", "C-HOIST", EdgeKind.SUPERSEDES),
    ]

    salvaged_delta, salvage_warns = parse_curation_delta_with_warnings(
        {
            "new_claims": [
                {
                    "id": "C-SALVAGE",
                    "title": "Salvage inline edge warning",
                    "statement": "Keeps valid claim while warning on string inline edge.",
                    "edges": ["depends_on -> A-01"],
                }
            ],
            "new_edges": [],
        }
    )
    assert len(salvaged_delta.new_claims) == 1
    assert any("new_edges[0]" in w for w in salvage_warns)

    eng.upsert_node(
        ClaimNode(
            id="RET-01",
            kind=ClaimKind.NUMERIC,
            title="Superseded obsolete claim",
            summary="Obsolete summary that should not leak into active presenter prompt.",
            statement="Obsolete.",
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            artifacts=[ArtifactRef(file=fig_rel, role="figure")],
        ),
        actor="curator",
    )
    presenter_prompt_after = _build_presenter_prompt(
        ws,
        figures=[fig_rel],
        scripts=[],
        findings=[],
        study_id=None,
        claim_id=None,
    )
    assert "Obsolete summary that should not leak" not in presenter_prompt_after

    import subprocess as _sp

    from lemmata_kg.curator import _AGY_READONLY_GUARD_SCRIPT, _build_agy_readonly_hooks_json

    guard_file = tmp_path / "dir with space" / "readonly_guard.py"
    guard_file.parent.mkdir(parents=True, exist_ok=True)
    guard_file.write_text(_AGY_READONLY_GUARD_SCRIPT, encoding="utf-8")
    hooks_cfg = json.loads(_build_agy_readonly_hooks_json(guard_file))
    hook_cmd = hooks_cfg["lemmata-curator-readonly"]["PreToolUse"][0]["hooks"][0]["command"]
    allow_res = _sp.run(
        hook_cmd,
        input=json.dumps({"toolCall": {"name": "finish", "args": {}}}),
        shell=True,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(allow_res.stdout)["decision"] == "allow"
    for bad_payload in (
        json.dumps({"toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf /"}}}),
        json.dumps({"toolCall": {"name": "Finish"}}),
        "not json",
        "",
        "[]",
    ):
        deny_res = _sp.run(
            hook_cmd,
            input=bad_payload,
            shell=True,
            capture_output=True,
            text=True,
            check=True,
        )
        assert json.loads(deny_res.stdout)["decision"] == "deny"


@pytest.mark.unit
def test_pr13_backtracks_recovers_entries_after_unclosed_html_comment_and_heals_append(
    tmp_path: Path,
) -> None:
    from lemmata_core.backtracks import BacktrackEntry, append_backtrack, load_backtracks

    bt_closed = tmp_path / "closed.md"
    bt_closed.write_text(
        "# Negative Results\n\n"
        "<!--\n## [BT-001] Under-Resolved Grid at Strong Coupling\n"
        "- **Ruled out:** Toy stub.\n-->\n",
        encoding="utf-8",
    )
    assert load_backtracks(bt_closed) == []

    bt_unclosed = tmp_path / "unclosed.md"
    bt_unclosed.write_text(
        "# Negative Results & Ruled-Out Regimes (`BACKTRACKS.md`)\n\n"
        "<!--\n"
        "Example entry structure:\n\n"
        "## [BT-001] Under-Resolved Grid at Strong Coupling\n\n"
        "- **Ruled out:** Discretization size `N_grid < 64`.\n\n"
        "## [BT-001] Unregularized Gradient Ascent at High Noise\n\n"
        "- **Ruled out:** Unregularized L-BFGS collapses to trivial local optima for noise >= 0.25.\n"
        "- **Reconsider when:** Using a normalized barrier objective.\n\n"
        "```yaml backtrack\n"
        "id: BT-001\n"
        "title: Unregularized Gradient Ascent at High Noise\n"
        "regime:\n"
        "  noise:\n"
        "    min: 0.25\n"
        "reason_ruled_out: Trivial boundary states act as absorbing traps.\n"
        "reconsider_when: Use normalized barrier objective.\n"
        "```\n",
        encoding="utf-8",
    )
    recovered = load_backtracks(bt_unclosed)
    assert len(recovered) == 1
    assert recovered[0].id == "BT-001"
    assert recovered[0].title == "Unregularized Gradient Ascent at High Noise"
    assert recovered[0].regime == {"noise": {"min": 0.25}}

    append_backtrack(
        bt_unclosed,
        BacktrackEntry(
            id="BT-002",
            title="Unpreconditioned Krylov solver stalls near criticality",
            reason_ruled_out="Condition number diverges without Jacobi preconditioning.",
            reconsider_when="With multigrid preconditioner.",
        ),
    )
    both = load_backtracks(bt_unclosed)
    assert [e.id for e in both] == ["BT-001", "BT-002"]

    bt_yaml_arrow = tmp_path / "yaml_arrow.md"
    bt_yaml_arrow.write_text(
        "# Negative Results\n\n"
        "<!--\n## [BT-001] Under-Resolved Grid at Strong Coupling\n\n"
        "## [BT-001] Strong-drive RWA breakdown\n\n"
        "```yaml backtrack\n"
        "id: BT-001\n"
        "title: Strong-drive RWA breakdown\n"
        'reason_ruled_out: "Drive A=1 --> A=5 breaks RWA."\n'
        "```\n",
        encoding="utf-8",
    )
    arrow_entries = load_backtracks(bt_yaml_arrow)
    assert [e.id for e in arrow_entries] == ["BT-001"]

    bt_inline = tmp_path / "inline.md"
    append_backtrack(
        bt_inline,
        BacktrackEntry(
            id="BT-001",
            title="Markdown lint check",
            regime={"coupling": 1.5},
            reason_ruled_out="An unclosed `<!--` hides scaffold stubs.",
        ),
    )
    append_backtrack(
        bt_inline,
        BacktrackEntry(
            id="BT-002",
            title="Follow-up check",
            regime={"coupling": 2.0},
            reason_ruled_out="Diverges above coupling 2.0.",
        ),
    )
    inline_entries = load_backtracks(bt_inline)
    assert [(e.id, e.regime) for e in inline_entries] == [
        ("BT-001", {"coupling": 1.5}),
        ("BT-002", {"coupling": 2.0}),
    ]

    bt_heal = tmp_path / "heal.md"
    bt_heal.write_text(
        "# Negative Results\n\n<!--\nExample stub without closing marker\n",
        encoding="utf-8",
    )
    append_backtrack(
        bt_heal,
        BacktrackEntry(
            id="BT-002",
            title="Coarse time-step integration diverges at strong drive",
            reason_ruled_out="Explicit RK4 loses unitarity above drive amplitude 2.0.",
            reconsider_when="Use adaptive implicit integrator.",
        ),
    )
    raw_healed = bt_heal.read_text(encoding="utf-8")
    assert "-->" in raw_healed
    loaded_healed = load_backtracks(bt_heal)
    assert [e.id for e in loaded_healed] == ["BT-002"]


@pytest.mark.unit
def test_curator_jaccard_dedup_vetoes_conflicting_canonical_regimes(tmp_path: Path) -> None:
    from lemmata_kg.curator import _regimes_conflict, apply_curation_delta

    shared_title = "Certified finite-N bound tightens substantially over the baseline"
    shared_stmt = "Certified finite-N bound tightens substantially over the baseline under symmetric coupling."

    def _seed_ws(label: str) -> tuple[Path, KnowledgeGraphEngine]:
        ws = tmp_path / f"ws_regime_dedup_{label}"
        eng = KnowledgeGraphEngine(ws)
        apply_curation_delta(
            ws,
            CurationDelta(
                new_claims=[
                    ClaimProposalDelta(
                        id="N3-CERT-01",
                        title=shared_title,
                        statement=shared_stmt,
                        status=EpistemicStatus.DRAFT,
                        regime={"N": 3, "B": 90, "b-field": 1},
                    )
                ]
            ),
            engine=eng,
        )
        return ws, eng

    for claim_id, regime in (
        ("N4-CERT-01", {"n": 4, "B": 90}),
        ("BF2-CERT-01", {"b_field": 2}),
        ("BIGINT-CERT-01", {"N": 10**18}),
        ("BOOL-CERT-01", {"b-field": True}),
    ):
        ws, eng = _seed_ws(claim_id.lower())
        apply_curation_delta(
            ws,
            CurationDelta(
                new_claims=[
                    ClaimProposalDelta(
                        id=claim_id,
                        title=shared_title,
                        statement=shared_stmt,
                        regime=regime,
                    )
                ]
            ),
            engine=eng,
        )
        assert {n.id for n in eng.list_nodes()} == {"N3-CERT-01", claim_id}

    ws_dup, eng_dup = _seed_ws("dup")
    apply_curation_delta(
        ws_dup,
        CurationDelta(
            new_claims=[
                ClaimProposalDelta(
                    id="N3-DUP-01",
                    title=shared_title,
                    statement=shared_stmt,
                    regime={"N": 3.0, "variant": "a"},
                )
            ]
        ),
        engine=eng_dup,
    )
    assert {n.id for n in eng_dup.list_nodes()} == {"N3-CERT-01"}
    n3 = eng_dup.get_node("N3-CERT-01")
    assert n3 is not None and n3.regime.get("N") == 3 and n3.regime.get("variant") == "a"

    assert _regimes_conflict({"N": 10**18}, {"N": 10**18 + 1}) is True
    assert _regimes_conflict({"x": float("nan")}, {"x": float("nan")}) is False
    assert _regimes_conflict({"tol": 1e-6}, {"tol": "1e-6"}) is False
    assert _regimes_conflict({"tol": 1e-4}, {"tol": "1e-4"}) is False
    assert _regimes_conflict({"N": 64.0}, {"N": "64"}) is False
    assert _regimes_conflict({"alpha": 0.5}, {"alpha": "0.50"}) is False
    assert _regimes_conflict({"N": 1000}, {"N": "1e3"}) is False
    assert _regimes_conflict({"N": "3"}, {"N": "3.0"}) is False
    assert _regimes_conflict({"flag": True}, {"flag": "true"}) is False
    assert _regimes_conflict({"flag": True}, {"flag": 1}) is True
    assert _regimes_conflict({"bounds": {"min": 0, "max": 1}}, {"bounds": {"max": 1.0, "min": "0"}}) is False
    assert _regimes_conflict({"bounds": {"min": 0, "max": 1}}, {"bounds": {"min": 0, "max": 2}}) is True
    assert _regimes_conflict({"grid": [1, 2]}, {"grid": [1.0, "2"]}) is False
    assert _regimes_conflict({"T": "300 K"}, {"T": "300  K"}) is False
    assert _regimes_conflict({"x": None}, {"x": "none"}) is True


@pytest.mark.unit
def test_curator_figure_scan_skips_third_party_python_and_unreadable_dirs(tmp_path: Path) -> None:
    from lemmata_kg.curator import _discover_workspace_figures

    ws = tmp_path / "ws_vendor_figs"
    (ws / "figs").mkdir(parents=True)
    (ws / "figs" / "real.png").write_bytes(b"png")
    (ws / "scratch" / "user_pkg").mkdir(parents=True)
    (ws / "scratch" / "user_pkg" / "pyproject.toml").write_text("[project]\nname='u'\n", encoding="utf-8")
    (ws / "scratch" / "user_pkg" / "u-0.1.dist-info").mkdir()
    (ws / "scratch" / "user_pkg" / "user_plot.png").write_bytes(b"png")
    for bad in (
        ws / "scratch" / "venv" / "lib" / "python3.12" / "site-packages" / "scipy" / "dots.png",
        ws / "scratch" / "pydeps" / "scipy" / "dots.png",
        ws / "scratch" / "vendor_bundle" / "numpy" / "icon.png",
        ws / "scratch" / "dist-packages" / "pkg" / "icon.png",
        ws / "scratch" / "myenv" / "lib" / "dots.png",
    ):
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_bytes(b"png")
    (ws / "scratch" / "pydeps" / "scipy-1.14.0.dist-info").mkdir(parents=True)
    (ws / "scratch" / "vendor_bundle" / "numpy-2.1.0.dist-info").mkdir(parents=True)
    (ws / "scratch" / "myenv" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    locked = ws / "scratch" / "locked_dir"
    locked.mkdir(parents=True)
    locked.chmod(0)
    try:
        discovered = _discover_workspace_figures(ws)
    finally:
        locked.chmod(0o755)
    assert sorted(discovered.keys()) == ["figs/real.png", "scratch/user_pkg/user_plot.png"]
