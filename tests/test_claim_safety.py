import asyncio
from pathlib import Path

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    ClaimNode,
    ClaimPriority,
    ConventionLock,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    RunCard,
    VerificationContract,
    save_conventions,
)
from lemmata_kg import KnowledgeGraphEngine, batch_recovery
from lemmata_runs import LemmataRunStore
from lemmata_verify import PhysicsVerificationGate

try:
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:
    from mcp.server.fastmcp.exceptions import ToolError

pytestmark = pytest.mark.unit

OLD = {"id": "OLD", "title": "Original", "statement": "An initial estimate."}
NEW = {"id": "NEW", "title": "Correction", "statement": "A revised estimate."}
LINK = {"kind": "supersedes", "target": "OLD"}


@pytest.fixture
def server(tmp_path):
    return build_workbench_mcp_server(tmp_path, include_cluster_tool=False)


@pytest.fixture
def record(server):
    return server._tool_manager._tools["record_claims"].fn


@pytest.mark.parametrize(
    "bad, repair",
    [
        ({"supersedes": "OLD"}, "edges"),
        ({"receipt": "fake"}, "receipt_id"),
        ({"recepit_id": "fake"}, "recepit_id"),
        ({"edges": [{"target": "OLD", "type": "supersedes"}]}, "type"),
        ({"artifacts": [{"run": "job"}]}, "run"),
    ],
)
def test_malformed_claim_rejects_entire_call(tmp_path, server, record, bad, repair):
    request = {"claims": [OLD, dict(NEW, **bad)]}
    result = record(**request)
    assert "error" in result and repair in result["error"]
    with pytest.raises(ToolError, match=repair):
        asyncio.run(server.call_tool("record_claims", request))
    assert not list(tmp_path.glob("lemmata/claims/*.md"))
    assert not (tmp_path / ".lemmata/pending_batch.json").exists()


def test_bad_batch_edge_does_not_create_partial_claims(tmp_path, record):
    for edge in [
        {"source": "NEW", "target": "OLD", "typo": "supersedes"},
        {"source": "NEW", "target": "missing", "kind": "supersedes"},
        {"source": "NEW", "target": "NEW", "kind": "supersedes"},
    ]:
        assert "error" in record(claims=[OLD, NEW], edges=[edge])
        assert not list(tmp_path.glob("lemmata/claims/*.md"))


@pytest.mark.parametrize("inline", [True, False])
def test_correction_is_one_reversible_batch(tmp_path, record, inline):
    (tmp_path / "old.png").write_bytes(b"original")
    record(claims=[dict(OLD, priority="core", artifacts=[{"file": "old.png"}])])
    graph = KnowledgeGraphEngine(tmp_path)
    graph.upsert_node(
        ClaimNode(id="D", title="Dependent", status=EpistemicStatus.ACCEPTED),
        actor="human",
        edges=[KnowledgeEdge(source="D", target="OLD", kind=EdgeKind.DEPENDS_ON)],
    )
    d_before = graph.store.claim_path("D").read_bytes()
    request = (
        {"claims": [dict(NEW, edges=[LINK])]}
        if inline
        else {"claims": [NEW], "edges": [dict(LINK, source="NEW")]}
    )
    result = record(**request)
    assert result["edges_added"] == 1
    assert graph.get_node("OLD").status == EpistemicStatus.SUPERSEDED
    assert graph.get_node("OLD").priority == ClaimPriority.ARCHIVED
    assert "NEW" in graph.get_node("OLD").priority_rationale
    assert graph.get_node("OLD").statement == OLD["statement"]
    assert graph.get_node("OLD").artifacts[0].file == "old.png"
    assert graph.get_node("D").status == EpistemicStatus.ACCEPTED
    assert graph.store.claim_path("D").read_bytes() == d_before
    d_staleness = graph.get_claim_staleness("D")
    assert d_staleness.level == "direct"
    assert d_staleness.severity == "hard"
    assert [(e.kind.value, e.target) for e in graph.list_edges()] == [
        ("depends_on", "OLD"),
        ("supersedes", "OLD"),
    ]
    assert result["claim_effects"]["OLD"]["status"] == "superseded"
    assert result["claim_effects"]["NEW"]["supersedes"] == ["OLD"]
    assert result["claim_effects"]["D"]["status"] == "stale"
    assert result["claim_effects"]["D"]["stored_status"] == "accepted"
    assert result["claim_effects"]["D"]["staleness_level"] == "direct"
    assert result["claim_effects"]["D"]["staleness_severity"] == "hard"
    assert result["withdrawn_figures"] == ["old.png"]
    change = graph.list_change_history()["changes"][0]
    assert set(change["affected_nodes"]) == {"OLD", "NEW"}
    assert record(**request)["edges_added"] == 0
    graph.revert_change(change["change_id"])
    assert graph.get_node("NEW") is None
    assert graph.get_node("OLD").status == EpistemicStatus.WORKING
    assert graph.get_node("D").status == EpistemicStatus.ACCEPTED
    assert graph.get_claim_staleness("D").level == "fresh"
    assert graph.get_node("OLD").priority == ClaimPriority.CORE


def test_correction_does_not_overwrite_human_edit(tmp_path, record):
    record(claims=[OLD])
    path = tmp_path / "lemmata/claims/OLD.md"
    path.write_text(path.read_text() + "\nHuman caveat.\n")
    before = path.read_bytes()
    result = record(claims=[dict(NEW, edges=[LINK])])
    assert "supersede" in result["error"] and "propose_knowledge_refactor" in result["error"]
    assert path.read_bytes() == before
    assert not (tmp_path / "lemmata/claims/NEW.md").exists()


def test_correction_recovery_restores_both_ends(tmp_path, record, monkeypatch):
    record(claims=[OLD])
    apply = batch_recovery.apply

    def interrupt(engine, effect, **kwargs):
        apply(engine, effect, **kwargs)
        if effect["kind"] == "claim":
            raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(batch_recovery, "apply", interrupt)
        with pytest.raises(OSError, match="interrupted"):
            record(claims=[dict(NEW, edges=[LINK])])
    fresh = KnowledgeGraphEngine(tmp_path)
    result = fresh.recover_pending_batch()
    assert result["claim_effects"]["OLD"]["status"] == "superseded"
    assert fresh.get_node("OLD").status == EpistemicStatus.SUPERSEDED
    assert fresh.get_claim("NEW")[1][0].target == "OLD"


@pytest.fixture
def receipt(tmp_path: Path):
    save_conventions(ConventionLock(), tmp_path / "lemmata/conventions.yaml")
    return PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id="dummy", title="Finite"),
        metrics={"value": 1.0},
        run_id="one",
    )


@pytest.mark.parametrize("link", ["receipt", "run", "file"])
def test_draft_binds_current_evidence(tmp_path, record, receipt, link):
    (tmp_path / "result.csv").write_text("value\n1\n")
    LemmataRunStore(tmp_path).log_run(RunCard(run_id="one", name="One", data_files=["result.csv"]))
    evidence = {
        "receipt": {"receipt_id": receipt.receipt_id},
        "run": {"artifacts": [{"run_id": "one"}]},
        "file": {"artifacts": [{"file": "result.csv"}]},
    }
    result = record(claims=[dict(NEW, **evidence[link])])
    saved = KnowledgeGraphEngine(tmp_path).get_node("NEW")
    assert saved.status == EpistemicStatus.WORKING
    assert [a.file for a in saved.artifacts if a.role == "verification_receipt"] == [
        f"lemmata/receipts/{receipt.receipt_id}.json"
    ]
    assert (tmp_path / f"lemmata/receipts/{receipt.receipt_id}.json").is_file()
    assert result["claim_effects"]["NEW"]["receipt_id"] == receipt.receipt_id


def test_ambiguous_file_does_not_guess(tmp_path, record, receipt):
    (tmp_path / "result.csv").write_text("value\n1\n")
    store = LemmataRunStore(tmp_path)
    for run in ("one", "two"):
        store.log_run(RunCard(run_id=run, name=run, data_files=["result.csv"]))
    result = record(claims=[dict(NEW, artifacts=[{"file": "result.csv"}])])
    assert result["claim_effects"]["NEW"]["receipt_id"] is None
    assert any("NEW" in w and "receipt_id" in w for w in result["warnings"])


def test_explicit_bad_receipt_cannot_fall_back_to_run(tmp_path, record, receipt):
    result = record(claims=[OLD, dict(NEW, run_id="one", receipt_id="wrong")])
    assert "error" in result and "receipt_id" in result["error"]
    assert not list(tmp_path.glob("lemmata/claims/*.md"))


def test_correction_cannot_reactivate_by_omission_or_form_a_cycle(tmp_path, record):
    record(claims=[OLD, dict(NEW, edges=[LINK])])
    result = record(claims=[dict(OLD, summary="Earlier draft.")])
    assert result["claim_effects"]["OLD"]["status"] == "superseded"
    cycle = record(claims=[dict(OLD, status="proposed", edges=[dict(LINK, target="NEW")])])
    assert "cycle" in cycle["error"]
    graph = KnowledgeGraphEngine(tmp_path)
    assert graph.get_node("NEW").status == EpistemicStatus.WORKING
    assert graph.get_node("OLD").status == EpistemicStatus.SUPERSEDED


def test_protected_source_proposal_retires_target_only_after_approval(tmp_path, record):
    record(claims=[OLD])
    graph = KnowledgeGraphEngine(tmp_path)
    graph.upsert_node(ClaimNode(**NEW), actor="human")
    result = record(claims=[dict(NEW, edges=[LINK])])
    assert result["edges_added"] == 0
    assert graph.get_node("OLD").status == EpistemicStatus.WORKING
    graph.apply_proposal(result["routed_to_proposals"][0]["proposal_id"])
    assert graph.get_node("OLD").status == EpistemicStatus.SUPERSEDED
    assert graph.get_claim("NEW")[1][0].target == "OLD"
    assert graph.get_node("OLD").priority == ClaimPriority.ARCHIVED


@pytest.mark.parametrize(
    "bad",
    [
        {"receipt_id": ""},
        {"run_id": "  "},
        {"artifacts": [{"file": "bad", "role": "verification_receipt"}]},
        {"artifacts": [{"file": ".lemmata/receipts/unknown.json"}]},
        {"artifacts": [{"file": "lemmata/receipts/unknown.json"}]},
    ],
)
def test_bad_evidence_pointer_is_not_an_optional_file(tmp_path, record, bad):
    result = record(claims=[OLD, dict(NEW, **bad)])
    assert "error" in result
    assert not list(tmp_path.glob("lemmata/claims/*.md"))


def test_failed_live_readback_keeps_journal_for_recovery(tmp_path, record, monkeypatch):
    record(claims=[OLD])
    apply = batch_recovery.apply

    def miss_write(engine, effect, **kwargs):
        if effect.get("path") != "lemmata/claims/OLD.md":
            apply(engine, effect, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(batch_recovery, "apply", miss_write)
        result = record(claims=[dict(NEW, edges=[LINK])])
        assert "error" in result and "OLD" in result["error"]
    graph = KnowledgeGraphEngine(tmp_path)
    graph.recover_pending_batch()
    assert graph.get_node("OLD").status == EpistemicStatus.SUPERSEDED


def test_recovery_does_not_report_lapsed_evidence_as_current(
    tmp_path, record, receipt, monkeypatch
):
    apply = batch_recovery.apply

    def interrupt(engine, effect, **kwargs):
        apply(engine, effect, **kwargs)
        if effect["kind"] == "claim":
            raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(batch_recovery, "apply", interrupt)
        with pytest.raises(OSError, match="interrupted"):
            record(claims=[dict(NEW, receipt_id=receipt.receipt_id)])
    save_conventions(ConventionLock(frequency_unit="MHz"), tmp_path / "lemmata/conventions.yaml")
    result = KnowledgeGraphEngine(tmp_path).recover_pending_batch()
    assert result["claim_effects"]["NEW"]["receipt_id"] is None
    assert any(receipt.receipt_id in warning for warning in result["warnings"])


def test_conflicting_artifact_receipts_are_rejected(tmp_path, record, receipt):
    second = PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id="other", title="Other"),
        metrics={"value": 1.0},
        run_id="two",
    )
    result = record(
        claims=[
            dict(
                NEW,
                artifacts=[
                    {"file": f".lemmata/receipts/{r.receipt_id}.json"} for r in (receipt, second)
                ],
            )
        ]
    )
    assert "error" in result and "receipt_id" in result["error"]
    assert not list(tmp_path.glob("lemmata/claims/*.md"))


def test_new_receipt_cannot_replace_a_different_runs_evidence(tmp_path, record, receipt):
    other = PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id="dummy", title="Finite"),
        metrics={"value": 2.0},
        run_id="two",
    )
    draft = dict(NEW, receipt_id=receipt.receipt_id)
    assert "error" not in record(claims=[draft])
    before = (tmp_path / "lemmata/claims/NEW.md").read_bytes()
    result = record(claims=[dict(NEW, receipt_id=other.receipt_id)])
    assert "error" in result
    assert (tmp_path / "lemmata/claims/NEW.md").read_bytes() == before


def test_known_output_cannot_be_attached_to_a_different_run(tmp_path, record, receipt):
    (tmp_path / "result.csv").write_text("value\n2\n")
    LemmataRunStore(tmp_path).log_run(RunCard(run_id="two", name="Two", data_files=["result.csv"]))
    result = record(
        claims=[dict(NEW, receipt_id=receipt.receipt_id, artifacts=[{"file": "result.csv"}])]
    )
    assert "error" in result
    assert not (tmp_path / "lemmata/claims/NEW.md").exists()
