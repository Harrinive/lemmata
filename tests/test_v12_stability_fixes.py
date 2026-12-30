"""Regression tests for Trial 12 stability fixes: portable receipts, DOI citations, figure captions, and heartbeat TTL."""

from __future__ import annotations

import json
import shutil
import struct
import zlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.mcp_schemas import cache_citation_record
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    CitationRecord,
    VerificationContract,
    load_workspace_receipts,
)
from lemmata_kg import KnowledgeGraphEngine, audit_graph_compact
from lemmata_kg.activity import _DEFAULT_RUNNING_TTL_S, run_progress_timed_out
from lemmata_verify.gate import PhysicsVerificationGate, verify_receipt_integrity


def _write_conventions(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("schema_version: 1\nhbar: '1'\n", encoding="utf-8")


def _write_tiny_png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    def _chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    raw = b"\x00" + b"\xff\x00\x00" * 2 + b"\x00" + b"\x00\x00\xff" * 2
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")
    path.write_bytes(png)


@pytest.mark.unit
def test_receipt_conventions_file_is_relative_and_portable_across_copies(tmp_path: Path) -> None:
    orig = tmp_path / "host_a_workspace"
    orig.mkdir()
    _write_conventions(orig / "lemmata" / "conventions.yaml")
    script = orig / "scripts" / "check.py"
    script.parent.mkdir(parents=True)
    script.write_text("# ASSERT_CONVENTION(hbar='1')\nval = 1.0\n", encoding="utf-8")

    gate = PhysicsVerificationGate(orig)
    contract = VerificationContract(
        contract_id="portable-check",
        title="Portable check",
        conventions_file="lemmata/conventions.yaml",
    )
    receipt = gate.verify_contract(contract, metrics={"x": 1.0}, source_files=[script], run_id="run-01")
    assert receipt.conventions_file == "lemmata/conventions.yaml"
    assert not Path(receipt.conventions_file).is_absolute()
    assert receipt.is_current(orig)
    assert verify_receipt_integrity(receipt)

    # Copy workspace to a new path and verify freshness remains intact.
    copied = tmp_path / "host_b_workspace"
    shutil.copytree(orig, copied)
    shutil.rmtree(orig)

    loaded = load_workspace_receipts(copied)
    assert len(loaded) == 1
    assert loaded[0].is_current(copied)
    assert verify_receipt_integrity(loaded[0])

    # Legacy receipt containing a foreign absolute path to conventions.yaml still validates
    # against the local lemmata/conventions.yaml hash, and fails if it diverges.
    legacy = loaded[0].model_copy(update={"conventions_file": "/foreign/host/project/conventions.yaml"})
    assert legacy.conventions_are_current(copied)
    (copied / "lemmata" / "conventions.yaml").write_text("schema_version: 1\nhbar: '2'\n", encoding="utf-8")
    assert not loaded[0].conventions_are_current(copied)
    assert not legacy.conventions_are_current(copied)


@pytest.mark.unit
def test_doi_citations_round_trip_and_render_in_knowledge_graph(tmp_path: Path) -> None:
    _write_conventions(tmp_path / "lemmata" / "conventions.yaml")
    cache_citation_record(
        CitationRecord(
            key="Koch2007",
            title="Charge-insensitive qubit design derived from the Cooper pair box",
            authors=["Jens Koch", "Terri M. Yu", "Jay Gambetta"],
            year=2007,
            doi="10.1103/PhysRevA.76.042319",
            source="crossref",
        )
    )
    mcp = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools: dict[str, Any] = mcp._tool_manager._tools

    res = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-01",
                "kind": "analytic",
                "priority": "core",
                "title": "Transmon charge dispersion scales exponentially",
                "statement": "Charge dispersion drops exponentially with sqrt(8 E_J / E_C).",
                "artifacts": [{"doi": "https://doi.org/10.1103/PhysRevA.76.042319"}],
            }
        ],
        workspace=str(tmp_path),
    )
    assert res.get("stripped_artifacts") == []
    assert not any("stripped artifact" in w for w in res.get("warnings", []))

    eng = KnowledgeGraphEngine(tmp_path)
    node = eng.get_node("C-01")
    assert node is not None
    assert len(node.artifacts) == 1
    art = node.artifacts[0]
    assert art.doi == "10.1103/PhysRevA.76.042319"
    assert art.role == "citation"
    assert art.label == "Koch et al. (2007)"

    # Organizer recognizes DOI-only citation as grounded (no ungrounded warning).
    compact = audit_graph_compact(tmp_path)
    assert not any("Ungrounded claims" in w for w in compact["warnings"])

    # Knowledge Map renders DOI citation as a clickable paper artifact.
    graph = WorkbenchService(tmp_path).get_knowledge_graph()
    c01 = next(n for n in graph["nodes"] if n["id"] == "C-01")
    paper_arts = [a for a in c01["artifacts"] if a["kind"] == "paper"]
    assert len(paper_arts) == 1
    assert paper_arts[0]["target"] == "https://doi.org/10.1103/PhysRevA.76.042319"


@pytest.mark.unit
def test_figure_captions_persist_via_log_study_run_and_fall_back_to_claim_labels(
    tmp_path: Path,
) -> None:
    _write_conventions(tmp_path / "lemmata" / "conventions.yaml")
    fig1 = tmp_path / "runs" / "fig1_dispersion.png"
    fig2 = tmp_path / "runs" / "fig2_spectrum.png"
    _write_tiny_png(fig1)
    _write_tiny_png(fig2)

    mcp = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    tools: dict[str, Any] = mcp._tool_manager._tools

    logged = tools["log_study_run"].fn(
        name="bare_spectrum",
        study="Bare Transmon Spectrum",
        figures=["runs/fig1_dispersion.png", "runs/fig2_spectrum.png"],
        figure_captions={
            "runs/fig1_dispersion.png": "Charge dispersion across levels k=0..10 at E_J/E_C=50."
        },
        workspace=str(tmp_path),
    )
    assert "error" not in logged

    # Attach a descriptive claim artifact label for fig2 (which had no explicit figure_captions entry).
    rec = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-01",
                "kind": "analytic",
                "title": "Cosine vs Duffing bare levels",
                "statement": "Finite cosine barrier bends levels above k=5.",
                "artifacts": [
                    {
                        "file": "runs/fig2_spectrum.png",
                        "role": "figure",
                        "label": "Cosine vs Duffing energy levels across offset charge n_g.",
                    }
                ],
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in rec

    # Check figures.jsonl persisted fig1's caption.
    fig_rows = [
        json.loads(line)
        for line in (tmp_path / "lemmata" / "figures.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_path = {row["fig_path"]: row["caption"] for row in fig_rows}
    assert by_path["runs/fig1_dispersion.png"] == "Charge dispersion across levels k=0..10 at E_J/E_C=50."

    # Check both list_studies and get_study_detail surface explicit caption AND claim-label fallback.
    svc = WorkbenchService(tmp_path)
    studies = svc.list_studies(include_thumbnails=False)["studies"]
    assert len(studies) == 1
    caps_list = {f["path"]: f["caption"] for f in studies[0]["figure_items"]}
    assert caps_list["runs/fig1_dispersion.png"] == "Charge dispersion across levels k=0..10 at E_J/E_C=50."
    assert caps_list["runs/fig2_spectrum.png"] == "Cosine vs Duffing energy levels across offset charge n_g."

    detail = svc.get_study_detail(studies[0]["study_id"], include_thumbnails=False)
    assert detail is not None
    caps_detail = {f["path"]: f["caption"] for f in detail["figure_items"]}
    assert caps_detail == caps_list


@pytest.mark.unit
def test_run_heartbeat_ttl_reconciles_quickly_without_shrinking_session_ttl() -> None:
    now = datetime.now(UTC)
    assert _DEFAULT_RUNNING_TTL_S == 1800.0
    assert run_progress_timed_out(26, (now - timedelta(seconds=60)).isoformat(), now=now) is False
    assert run_progress_timed_out(26, (now - timedelta(seconds=150)).isoformat(), now=now) is True
