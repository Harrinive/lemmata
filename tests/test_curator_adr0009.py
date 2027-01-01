"""Phase 2 tests for ADR 0009 Curator upgrades (Lab Notes, capable models, edge surgery, supersedes)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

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
def test_curator_agy_cli_backend_and_stream_json_parsing(tmp_path: Path) -> None:
    from lemmata_core.agent_runner import build_agent_command, parse_agent_stream_json
    from lemmata_kg.curator import extract_curation_delta
    from lemmata_kg.figure_presenter import run_figure_presenter

    captured: list[tuple[list[str], str | None]] = []

    def fake_runner(
        cmd: list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        timeout: float = 45.0,
    ) -> subprocess.CompletedProcess[str]:
        captured.append((list(cmd), input))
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
    )
    report = curator.curate()
    assert report.backend_used == "agy_cli"
    assert report.skip_reason == "agy_structured_ok"
    assert len(captured) == 1
    cmd, stdin_payload = captured[0]
    assert cmd[:2] == ["agy", "-p"]
    assert stdin_payload is None
    assert "--json-schema" in cmd
    assert "--output-format" in cmd and "json" in cmd
    assert "--no-server" in cmd

    # Also verify `response` envelope unwraps when `structured_output` is absent.
    from lemmata_kg.curator import parse_curation_delta

    parsed = parse_curation_delta(
        json.dumps({"status": "SUCCESS", "response": '{"skip_reason": "from_response"}'})
    )
    assert parsed.skip_reason == "from_response"

    # Verify auto-fallback reaches agy_cli when acpira/claude/codex are unavailable.
    from lemmata_kg.curator import EvidenceBundle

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

    # Verify build_agent_command + parse_agent_stream_json for agy.
    agy_argv = build_agent_command(
        "agy",
        "Polish figures",
        workspace_root=tmp_path,
        model="gemini-4-neon-high",
        allow_unsafe_bypass=True,
    )
    assert agy_argv[:2] == ["agy", "-p"]
    assert "--dangerously-skip-permissions" in agy_argv
    assert "--effort" not in agy_argv

    stream = "\n".join(
        [
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {
                        "step_index": 2,
                        "step_type": "tool",
                        "tool_name": "run_command",
                        "state": "DONE",
                        "duration_seconds": 0.4,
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
    assert len(tcs) == 1 and tcs[0]["name"] == "run_command"

    # Verify figure_presenter accepts backend="agy" and defaults model to gemini-4-neon-high.
    res = run_figure_presenter(tmp_path, backend="agy", dry_run=True)
    assert res.ran is False
    assert res.skip_reason == "no_target_figures"
