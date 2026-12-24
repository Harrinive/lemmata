from __future__ import annotations

import io
import json
import re
import sqlite3
import struct
import threading
import urllib.parse
import urllib.request
import zlib
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.service_formatting import format_physics_key
from lemmata_cli.view_server import create_view_server
from lemmata_cli.workbench_mcp import (
    CardTemplateLiteral,
    RefactorOperationInput,
    UpdateNodeFieldsInput,
    build_workbench_mcp_server,
)
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    CARD_TEMPLATE_GUIDANCE,
    CardTemplate,
    ClaimKind,
    ClaimNode,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    format_card_template_guidance,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    parse_claim_markdown,
    render_claim_markdown,
)
from lemmata_kg.curator import DEFAULT_STATE_REL, CuratorState, save_curator_state
from lemmata_kg.organizer import CorpusInventory, GraphStructureAudit
from lemmata_kg.synthesizer import _build_cold_referee_prompt, _build_stage3_editor_prompt
from PIL import Image
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_TEMPLATES = (
    "statement_only",
    "regime_summary",
    "figure_split",
    "figure_wide",
    "figure_focus",
)
FORBIDDEN_STYLING_TOKENS = ("px", "rem", "css", "flex", "grid-template", "border-radius")


def _write_minimal_png(path: Path, width: int, height: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_scanlines = b"".join(b"\x00" + b"\x20\x60\xa0" * width for _ in range(height))
    idat = zlib.compress(raw_scanlines)
    path.write_bytes(sig + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b""))


def _card_template_descriptions(schema: Any) -> list[str]:
    descriptions: list[str] = []
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "card_template" and isinstance(value, dict):
                desc = value.get("description")
                if isinstance(desc, str):
                    descriptions.append(desc)
            else:
                descriptions.extend(_card_template_descriptions(value))
    elif isinstance(schema, list):
        for item in schema:
            descriptions.extend(_card_template_descriptions(item))
    return descriptions


@pytest.mark.unit
def test_card_template_closed_enum_and_guidance_contract() -> None:
    assert tuple(t.value for t in CardTemplate) == EXPECTED_TEMPLATES
    assert set(CARD_TEMPLATE_GUIDANCE.keys()) == set(CardTemplate)

    guidance_text = format_card_template_guidance()
    for tmpl in CardTemplate:
        assert tmpl.value in guidance_text
        assert CARD_TEMPLATE_GUIDANCE[tmpl] in guidance_text
        node = ClaimNode(id=f"C-{tmpl.value}", title="Valid claim", card_template=tmpl)
        assert node.card_template is tmpl
        parsed_from_str = ClaimNode.model_validate(
            {"id": f"C-str-{tmpl.value}", "title": "Valid str claim", "card_template": tmpl.value}
        )
        assert parsed_from_str.card_template is tmpl

    unset_node = ClaimNode(id="C-none", title="Default unset claim")
    assert unset_node.card_template is None

    lower_guidance = guidance_text.lower()
    for forbidden in FORBIDDEN_STYLING_TOKENS:
        assert forbidden not in lower_guidance

    for invalid in ("custom", "wide", "two_column", "", "figure"):
        with pytest.raises(ValidationError):
            ClaimNode.model_validate({"id": "C-bad", "title": "Bad template", "card_template": invalid})


@pytest.mark.unit
def test_card_template_is_visual_only_and_triggers_zero_staleness(tmp_path: Path) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    upstream = eng.upsert_node(
        ClaimNode(
            id="A01",
            kind=ClaimKind.ASSUMPTION,
            title="Dispersive regime bound",
            statement="Valid when $g / \\Delta \\ll 1$.",
            status=EpistemicStatus.VERIFIED,
            layout_x=120.0,
            layout_y=240.0,
            cluster="Dispersive readout",
            color="#3b82f6",
            pinned_layout=True,
            card_template=CardTemplate.STATEMENT_ONLY,
        )
    )
    eng.upsert_node(
        ClaimNode(
            id="C01",
            kind=ClaimKind.NUMERIC,
            title="Chi scaling",
            statement="Dispersive shift scales quadratically with $g$.",
            status=EpistemicStatus.VERIFIED,
        ), actor="human"
    )
    eng.add_edge(KnowledgeEdge(source="C01", target="A01", kind=EdgeKind.ASSUMES))

    baseline_sha = upstream.semantic_sha256()

    for tmpl in (*CardTemplate, None):
        variant = upstream.model_copy(update={"card_template": tmpl})
        assert variant.semantic_sha256() == baseline_sha

    changed = eng.upsert_node(
        ClaimNode(
            id="A01",
            kind=ClaimKind.ASSUMPTION,
            title="Dispersive regime bound",
            statement="Valid when $g / \\Delta \\ll 1$.",
            status=EpistemicStatus.VERIFIED,
            card_template=CardTemplate.REGIME_SUMMARY,
        )
    )
    assert changed.card_template is CardTemplate.REGIME_SUMMARY
    assert changed.cluster == "Dispersive readout"
    assert changed.layout_x == 120.0
    assert changed.layout_y == 240.0
    assert changed.color == "#3b82f6"
    assert changed.pinned_layout is True
    assert changed.semantic_sha256() == baseline_sha
    c1 = eng.get_node("C01")
    assert c1 is not None and c1.status is EpistemicStatus.VERIFIED

    cleared = eng.upsert_node(
        ClaimNode(
            id="A01",
            kind=ClaimKind.ASSUMPTION,
            title="Dispersive regime bound",
            statement="Valid when $g / \\Delta \\ll 1$.",
            status=EpistemicStatus.VERIFIED,
            card_template=None,
        ),
        preserve_visual_layout=True,
        clear_card_template=True,
    )
    assert cleared.card_template is None
    assert cleared.cluster == "Dispersive readout"
    assert cleared.layout_x == 120.0
    assert cleared.layout_y == 240.0
    assert cleared.color == "#3b82f6"
    assert cleared.pinned_layout is True

    vis_updated = eng.update_visual_layout("A01", card_template=CardTemplate.FIGURE_FOCUS)
    assert vis_updated.card_template is CardTemplate.FIGURE_FOCUS
    assert vis_updated.semantic_sha256() == baseline_sha
    c1_after_vis = eng.get_node("C01")
    assert c1_after_vis is not None and c1_after_vis.status is EpistemicStatus.VERIFIED

    pr = eng.propose_refactor(
        title="Switch A01 card template",
        rationale="Show parameter bounds alongside statement.",
        operations=[
            {"op": "update_node", "node_id": "A01", "fields": {"card_template": "figure_wide"}}
        ],
    )
    eng.apply_proposal(pr)
    a1_after_pr = eng.get_node("A01")
    assert a1_after_pr is not None and a1_after_pr.card_template is CardTemplate.FIGURE_WIDE
    c1_after_pr = eng.get_node("C01")
    assert c1_after_pr is not None and c1_after_pr.status is EpistemicStatus.VERIFIED

    eng.upsert_node(a1_after_pr.model_copy(update={"statement": "Valid only for $g / \\Delta < 0.05$."}))
    c1_stale = eng.get_node("C01")
    assert c1_stale is not None and c1_stale.status is EpistemicStatus.STALE


@pytest.mark.unit
def test_markdown_frontmatter_round_trip_omission_and_strict_validation() -> None:
    unset = ClaimNode(id="C-unset", title="Unset template", statement="Pure prose.")
    rendered_unset = render_claim_markdown(unset)
    assert "card_template:" not in rendered_unset
    parsed_unset, _ = parse_claim_markdown(rendered_unset)
    assert parsed_unset.card_template is None

    for tmpl in CardTemplate:
        node = ClaimNode(
            id=f"C-{tmpl.value}",
            title=f"Claim using {tmpl.value}",
            statement="Physics statement.",
            card_template=tmpl,
        )
        rendered = render_claim_markdown(node)
        assert f"card_template: {tmpl.value}" in rendered
        parsed, _ = parse_claim_markdown(rendered)
        assert parsed.card_template is tmpl
        assert parsed.semantic_sha256() == node.semantic_sha256()

    upper_md = rendered_unset.replace("created_at:", "card_template: FIGURE_WIDE\ncreated_at:")
    parsed_upper, _ = parse_claim_markdown(upper_md)
    assert parsed_upper.card_template is CardTemplate.FIGURE_WIDE

    empty_md = rendered_unset.replace("created_at:", "card_template: ''\ncreated_at:")
    parsed_empty, _ = parse_claim_markdown(empty_md)
    assert parsed_empty.card_template is None

    bad_md = rendered_unset.replace("created_at:", "card_template: two_column\ncreated_at:")
    with pytest.raises(ValueError) as exc_info:
        parse_claim_markdown(bad_md)
    for allowed in EXPECTED_TEMPLATES:
        assert allowed in str(exc_info.value)


@pytest.mark.unit
def test_sqlite_legacy_migration_and_refactor_operations(tmp_path: Path) -> None:
    claims_dir = tmp_path / "knowledge" / "claims"
    claims_dir.mkdir(parents=True, exist_ok=True)
    (claims_dir / "OLD1.md").write_text(
        "---\n"
        "id: OLD1\n"
        "kind: numeric\n"
        "title: Legacy claim\n"
        "status: proposed\n"
        "created_at: '2026-01-01T00:00:00Z'\n"
        "updated_at: '2026-01-01T00:00:00Z'\n"
        "---\n\n"
        "Before migration.\n",
        encoding="utf-8",
    )
    db_path = tmp_path / ".research" / "kg.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE nodes (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                statement TEXT NOT NULL,
                status TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'supporting',
                priority_rationale TEXT NOT NULL DEFAULT '',
                spine_order INTEGER,
                regime_json TEXT NOT NULL,
                artifacts_json TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                conventions_sha256 TEXT,
                curated_by TEXT,
                user_locked INTEGER NOT NULL DEFAULT 0,
                semantic_sha256 TEXT NOT NULL,
                layout_x REAL,
                layout_y REAL,
                cluster TEXT,
                color TEXT,
                pinned_layout INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            INSERT INTO nodes (
                id, kind, title, statement, status, regime_json, artifacts_json,
                tags_json, semantic_sha256, created_at, updated_at
            ) VALUES ('OLD1', 'numeric', 'Legacy claim', 'Before migration.', 'proposed', '{}', '[]', '[]', 'abc', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """
        )

    eng = KnowledgeGraphEngine(tmp_path)
    with sqlite3.connect(str(db_path)) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(nodes)").fetchall()}
    assert "card_template" in cols
    assert "summary" in cols

    legacy_loaded = eng.get_node("OLD1")
    assert legacy_loaded is not None
    assert legacy_loaded.card_template is None

    eng.upsert_node(
        ClaimNode(
            id="C1",
            title="Wide sweep result",
            statement="Two-panel sweep comparison.",
            card_template=CardTemplate.FIGURE_WIDE,
        )
    )
    eng.upsert_node(
        ClaimNode(
            id="C2",
            title="Complementary claim",
            statement="Additional check.",
            card_template=CardTemplate.REGIME_SUMMARY,
        )
    )
    eng.rebuild_index()
    c1 = eng.get_node("C1")
    assert c1 is not None and c1.card_template is CardTemplate.FIGURE_WIDE

    pr_clear = eng.propose_refactor(
        title="Clear card template on C1",
        rationale="Return to automatic layout.",
        operations=[{"op": "update_node", "node_id": "C1", "fields": {"card_template": None}}],
    )
    assert "-card_template: figure_wide" in pr_clear.unified_diff
    svc = WorkbenchService(tmp_path)
    proposals = svc.list_knowledge_proposals()
    assert any(
        row["field"] == "Card template"
        for prop in proposals
        for row in prop.get("change_summaries", [])
    )
    eng.apply_proposal(pr_clear)
    c1_cleared = eng.get_node("C1")
    assert c1_cleared is not None and c1_cleared.card_template is None

    with pytest.raises(ValueError):
        eng.propose_refactor(
            title="Bad template",
            rationale="Should fail.",
            operations=[{"op": "update_node", "node_id": "C1", "fields": {"card_template": "custom"}}],
        )

    pr_merge = eng.propose_refactor(
        title="Merge C2 into C3",
        rationale="Combine claims with explicit template.",
        operations=[
            {
                "op": "merge",
                "source_ids": ["C2"],
                "target_id": "C3",
                "title": "Merged regime claim",
                "card_template": "figure_split",
            }
        ],
    )
    eng.apply_proposal(pr_merge)
    c3 = eng.get_node("C3")
    assert c3 is not None and c3.card_template is CardTemplate.FIGURE_SPLIT

    pr_split = eng.propose_refactor(
        title="Split C3",
        rationale="Split into focus and statement cards.",
        operations=[
            {
                "op": "split",
                "source_id": "C3",
                "new_nodes": [
                    {"id": "C3a", "title": "Dense phase plot", "card_template": "figure_focus"},
                    {"id": "C3b", "title": "Inherited split card"},
                ],
            }
        ],
    )
    eng.apply_proposal(pr_split)
    c3a = eng.get_node("C3a")
    c3b = eng.get_node("C3b")
    assert c3a is not None and c3a.card_template is CardTemplate.FIGURE_FOCUS
    assert c3b is not None and c3b.card_template is CardTemplate.FIGURE_SPLIT

    pr_sup = eng.propose_refactor(
        title="Supersede C3b",
        rationale="Replace with statement-only proof.",
        operations=[
            {
                "op": "supersede",
                "old_id": "C3b",
                "new_id": "C4",
                "new_node": {
                    "title": "Analytical proof",
                    "statement": "Closed-form derivation.",
                    "card_template": "statement_only",
                },
            }
        ],
    )
    eng.apply_proposal(pr_sup)
    c4 = eng.get_node("C4")
    assert c4 is not None and c4.card_template is CardTemplate.STATEMENT_ONLY


@pytest.mark.unit
def test_mcp_boundaries_service_payload_and_figure_dimensions(tmp_path: Path) -> None:
    png_path = tmp_path / "figs" / "sweep_wide.png"
    _write_minimal_png(png_path, 320, 120)
    svg_path = tmp_path / "figs" / "schematic.svg"
    svg_path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50"></svg>', encoding="utf-8")
    corrupt_png = tmp_path / "figs" / "corrupt.png"
    corrupt_png.write_bytes(b"not a valid png payload")

    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools: dict[str, Any] = mcp_srv._tool_manager._tools

    for tool_name in ("record_claim", "record_claims_batch", "propose_knowledge_refactor"):
        params = tools[tool_name].parameters
        schema_str = json.dumps(params)
        assert "card_template" in schema_str
        for tmpl in EXPECTED_TEMPLATES:
            assert tmpl in schema_str
        descriptions = _card_template_descriptions(params)
        assert descriptions
        for desc in descriptions:
            lower_desc = desc.lower()
            for forbidden in FORBIDDEN_STYLING_TOKENS:
                assert forbidden not in lower_desc
    from typing import get_args

    assert set(get_args(CardTemplateLiteral)) == set(EXPECTED_TEMPLATES)

    for idx, tmpl in enumerate(EXPECTED_TEMPLATES):
        cid = f"RC-{idx}"
        res = tools["record_claim"].fn(
            claim_id=cid,
            title=f"Claim {idx}",
            statement=f"Statement {idx}.",
            card_template=tmpl,
            artifacts=[{"file": "figs/sweep_wide.png", "role": "figure"}] if idx == 3 else None,
            workspace=str(tmp_path),
        )
        assert "error" not in res
        assert res["card_template"] == tmpl

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="RC-UPD",
            title="Curator draft",
            statement="Initial statement.",
            curated_by="curator",
            cluster="Dispersive readout",
            layout_x=140.0,
            layout_y=280.0,
            color="#3b82f6",
            pinned_layout=True,
            card_template=CardTemplate.FIGURE_SPLIT,
        )
    )

    node_upd = eng.get_node("RC-UPD")
    assert node_upd is not None
    save_curator_state(
        CuratorState(curator_last_semantic_sha256={"RC-UPD": node_upd.semantic_sha256()}),
        tmp_path / DEFAULT_STATE_REL,
    )
    upd_keep = tools["record_claim"].fn(
        claim_id="RC-UPD",
        title="Curator draft refined",
        statement="Updated statement.",
        workspace=str(tmp_path),
    )
    assert "error" not in upd_keep
    assert upd_keep["card_template"] == "figure_split"

    node_upd2 = eng.get_node("RC-UPD")
    assert node_upd2 is not None
    assert node_upd2.cluster == "Dispersive readout"
    assert node_upd2.layout_x == 140.0
    assert node_upd2.layout_y == 280.0
    assert node_upd2.color == "#3b82f6"
    assert node_upd2.pinned_layout is True

    save_curator_state(
        CuratorState(curator_last_semantic_sha256={"RC-UPD": node_upd2.semantic_sha256()}),
        tmp_path / DEFAULT_STATE_REL,
    )
    upd_change = tools["record_claim"].fn(
        claim_id="RC-UPD",
        title="Curator draft refined",
        statement="Updated statement.",
        card_template="figure_focus",
        workspace=str(tmp_path),
    )
    assert "error" not in upd_change
    assert upd_change["card_template"] == "figure_focus"

    node_upd3 = eng.get_node("RC-UPD")
    assert node_upd3 is not None
    assert node_upd3.card_template is CardTemplate.FIGURE_FOCUS
    assert node_upd3.cluster == "Dispersive readout"
    assert node_upd3.layout_x == 140.0
    assert node_upd3.layout_y == 280.0
    assert node_upd3.color == "#3b82f6"
    assert node_upd3.pinned_layout is True

    save_curator_state(
        CuratorState(curator_last_semantic_sha256={"RC-UPD": node_upd3.semantic_sha256()}),
        tmp_path / DEFAULT_STATE_REL,
    )
    batch_clear = tools["record_claims_batch"].fn(
        claims=[
            {
                "id": "RC-UPD",
                "title": "Curator draft refined",
                "statement": "Updated statement.",
                "card_template": None,
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in batch_clear
    assert batch_clear["updated"] == ["RC-UPD"]
    node_upd4 = eng.get_node("RC-UPD")
    assert node_upd4 is not None
    assert node_upd4.card_template is None
    assert node_upd4.cluster == "Dispersive readout"
    assert node_upd4.layout_x == 140.0
    assert node_upd4.layout_y == 280.0
    assert node_upd4.color == "#3b82f6"
    assert node_upd4.pinned_layout is True

    for invalid in ("custom", "wide", "two_column"):
        bad_single = tools["record_claim"].fn(
            title="Invalid template claim",
            statement="Should be rejected.",
            card_template=invalid,
            workspace=str(tmp_path),
        )
        assert "error" in bad_single
        assert bad_single["error_type"] == "ValueError"
        assert "statement_only" in bad_single["error"]

    batch_ok = tools["record_claims_batch"].fn(
        claims=[
            {
                "id": "B-FIG",
                "title": "Panoramic figure claim",
                "statement": "Sweep across flux bias.",
                "card_template": "figure_wide",
                "artifacts": [
                    {"file": "figs/sweep_wide.png", "role": "figure"},
                    {"file": "figs/schematic.svg", "role": "figure"},
                    {"file": "figs/corrupt.png", "role": "figure"},
                ],
            },
            {
                "id": "B-UNSET",
                "title": "Legacy unset claim",
                "statement": "No template specified.",
            },
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in batch_ok
    assert set(batch_ok["created"]) == {"B-FIG", "B-UNSET"}

    batch_bad = tools["record_claims_batch"].fn(
        claims=[
            {
                "id": "B-BAD",
                "title": "Bad batch claim",
                "statement": "Invalid template.",
                "card_template": "wide",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" in batch_bad
    assert batch_bad["error_type"] == "ValueError"
    assert "figure_wide" in batch_bad["error"]

    pr_ok = tools["propose_knowledge_refactor"].fn(
        title="Clear B-FIG template",
        rationale="Test typed UpdateNodeFieldsInput clearing.",
        operations=[
            RefactorOperationInput(
                op="update_node",
                node_id="B-FIG",
                fields=UpdateNodeFieldsInput(card_template=None),
            )
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in pr_ok
    assert "-card_template: figure_wide" in pr_ok["unified_diff"]

    pr_bad = tools["propose_knowledge_refactor"].fn(
        title="Bad PR template",
        rationale="Should fail at boundary.",
        operations=[
            {
                "op": "update_node",
                "node_id": "B-FIG",
                "fields": {"card_template": "two_column"},
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" in pr_bad
    assert pr_bad["error_type"] == "ValueError"
    assert "figure_split" in pr_bad["error"]

    svc = WorkbenchService(tmp_path)
    graph = svc.get_knowledge_graph()
    nodes_by_id = {n["id"]: n for n in graph["nodes"]}
    assert nodes_by_id["B-FIG"]["card_template"] == "figure_wide"
    assert nodes_by_id["B-UNSET"]["card_template"] is None

    previews_by_name = {p["name"]: p for p in nodes_by_id["B-FIG"]["figure_previews"]}
    assert previews_by_name["sweep_wide.png"]["width"] == 320
    assert previews_by_name["sweep_wide.png"]["height"] == 120
    assert previews_by_name["schematic.svg"]["width"] is None
    assert previews_by_name["schematic.svg"]["height"] is None
    assert previews_by_name["corrupt.png"]["width"] is None
    assert previews_by_name["corrupt.png"]["height"] is None

    feed = svc.get_knowledge_feed()
    feed_by_id = {item["id"]: item for item in feed["items"]}
    assert feed_by_id["B-FIG"]["card_template"] == "figure_wide"
    assert feed_by_id["B-UNSET"]["card_template"] is None

    captured = svc.capture_claim(
        claim_id="CAP-1",
        title="Captured regime card",
        statement="Bounds checked.",
        card_template="regime_summary",
    )
    assert captured["card_template"] == "regime_summary"
    with pytest.raises(ValueError):
        svc.capture_claim(title="Bad", statement="Bad", card_template="custom")


@pytest.mark.unit
def test_agent_prompts_document_closed_templates_without_shorthand_or_css() -> None:
    agents_md = (REPO_ROOT / "templates/AGENTS.md").read_text(encoding="utf-8")
    physics_ctx = (REPO_ROOT / "plugins/lemmata/prompts/physics_context.md").read_text(encoding="utf-8")
    skill_md = (REPO_ROOT / "plugins/lemmata/skills/lemmata/SKILL.md").read_text(encoding="utf-8")
    corpus_md = (REPO_ROOT / "plugins/lemmata/skills/lemmata/corpus.md").read_text(encoding="utf-8")
    stage3 = _build_stage3_editor_prompt(CorpusInventory(workspace_root="/tmp", families=[]), [])
    referee = _build_cold_referee_prompt(
        [],
        GraphStructureAudit(workspace_root="/tmp"),
        [],
        [],
    )

    shorthand_re = re.compile(r"\b" + "K" + "G" + r"\b")
    for text in (agents_md, physics_ctx, skill_md, corpus_md, stage3, referee):
        assert not shorthand_re.search(text)

    # Full template catalog lives in lazy corpus reference + organizer prompts (and typed MCP schemas),
    # not duplicated across always-on prompts.
    for text in (corpus_md, stage3, referee):
        for tmpl in EXPECTED_TEMPLATES:
            assert tmpl in text
    assert "corpus.md" in skill_md
    template_section = corpus_md.split("## Card Templates", 1)[1].split("## ", 1)[0]
    for forbidden in FORBIDDEN_STYLING_TOKENS:
        assert not re.search(rf"\b{re.escape(forbidden)}\b", template_section.lower())


@pytest.mark.unit
def test_api_file_preview_downscaling_and_safe_fallbacks(tmp_path: Path) -> None:
    wide_png = tmp_path / "figs" / "wide_4k.png"
    _write_minimal_png(wide_png, 2000, 800)
    wide_orig_bytes = wide_png.read_bytes()

    small_png = tmp_path / "figs" / "small.png"
    _write_minimal_png(small_png, 320, 120)
    small_orig_bytes = small_png.read_bytes()

    svg_path = tmp_path / "figs" / "circuit.svg"
    svg_payload = '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="60"></svg>'
    svg_path.write_text(svg_payload, encoding="utf-8")

    corrupt_png = tmp_path / "figs" / "corrupt.png"
    corrupt_bytes = b"not a valid png payload"
    corrupt_png.write_bytes(corrupt_bytes)

    files_before = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())

    server = create_view_server(tmp_path, host="127.0.0.1", port=0)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}/api/file"

        with urllib.request.urlopen(f"{base}?path=figs/wide_4k.png&w=600", timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers.get("Content-Type") == "image/png"
            assert resp.headers.get("Cache-Control") == "private, max-age=60"
            scaled_body = resp.read()
        with Image.open(io.BytesIO(scaled_body)) as img:
            assert img.format == "PNG"
            assert img.size == (600, 240)

        with urllib.request.urlopen(f"{base}?path=figs/wide_4k.png&w=600", timeout=5) as resp_cached:
            assert resp_cached.status == 200
            assert resp_cached.read() == scaled_body

        with urllib.request.urlopen(f"{base}?path=figs/wide_4k.png&w=50", timeout=5) as resp_min:
            assert resp_min.status == 200
            with Image.open(io.BytesIO(resp_min.read())) as img_min:
                assert img_min.size == (128, 51)

        with urllib.request.urlopen(f"{base}?path=figs/wide_4k.png&w=5000", timeout=5) as resp_max:
            assert resp_max.status == 200
            with Image.open(io.BytesIO(resp_max.read())) as img_max:
                assert img_max.size == (1600, 640)

        with urllib.request.urlopen(f"{base}?path=figs/wide_4k.png", timeout=5) as resp_full:
            assert resp_full.status == 200
            full_body = resp_full.read()
            assert full_body == wide_orig_bytes
        with Image.open(io.BytesIO(full_body)) as img_full:
            assert img_full.size == (2000, 800)

        with urllib.request.urlopen(f"{base}?path=figs/wide_4k.png&w=bad", timeout=5) as resp_bad_w:
            assert resp_bad_w.status == 200
            assert resp_bad_w.read() == wide_orig_bytes

        with urllib.request.urlopen(f"{base}?path=figs/small.png&w=920", timeout=5) as resp_small:
            assert resp_small.status == 200
            assert resp_small.read() == small_orig_bytes

        with urllib.request.urlopen(f"{base}?path=figs/circuit.svg&w=600", timeout=5) as resp_svg:
            assert resp_svg.status == 200
            assert resp_svg.headers.get("Content-Type") == "image/svg+xml"
            assert "sandbox" in (resp_svg.headers.get("Content-Security-Policy") or "")
            assert resp_svg.read().decode("utf-8") == svg_payload

        with urllib.request.urlopen(f"{base}?path=figs/corrupt.png&w=600", timeout=5) as resp_corrupt:
            assert resp_corrupt.status == 200
            assert resp_corrupt.read() == corrupt_bytes
    finally:
        server.shutdown()
        server.server_close()

    files_after = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    assert files_after == files_before


@pytest.mark.unit
def test_format_physics_key_strips_literal_quotes_and_preserves_prose_subscripts() -> None:
    quoted_site = format_physics_key('"A-site (E_J, E_C, E_L) / h"')
    assert quoted_site == "A-site ($E_J$, $E_C$, $E_L$) / h"
    assert '"' not in quoted_site
    assert "e J" not in quoted_site
    assert quoted_site.count("$") % 2 == 0

    quoted_parasitic = format_physics_key('"Parasitic C_s (vertical only)"')
    assert quoted_parasitic == "Parasitic $C_s$ (vertical only)"
    assert '"' not in quoted_parasitic
    assert "c s" not in quoted_parasitic

    assert format_physics_key("A-site (E_J, E_C, E_L) / h") == "A-site ($E_J$, $E_C$, $E_L$) / h"
    assert format_physics_key("'Single-site C_a and g_jk / L_jj'") == "Single-site $C_a$ and $g_{jk}$ / $L_{jj}$"
    assert format_physics_key('"$E_J / h$"') == "$E_J / h$"
    assert format_physics_key("Parasitic $C_s$ (vertical only)") == "Parasitic $C_s$ (vertical only)"
    assert format_physics_key("E_J_GHz") == "$E_J$ (GHz)"
    assert format_physics_key("flux_offset") == "Flux offset"
    assert format_physics_key('"flux_offset"') == "Flux offset"
    assert format_physics_key("JosephsonRatio") == "Josephson ratio"
    assert format_physics_key("ACStarkShift") == "AC stark shift"
    assert format_physics_key("readoutSNR") == "Readout SNR"
    assert format_physics_key("QubitFreqGHz") == "Qubit freq GHz"


@pytest.mark.unit
def test_knowledge_graph_figure_previews_emit_preview_url_and_full_url(tmp_path: Path) -> None:
    _write_minimal_png(tmp_path / "figs" / "spectrum.png", 1800, 900)
    (tmp_path / "figs" / "diagram.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50"></svg>',
        encoding="utf-8",
    )

    svc = WorkbenchService(tmp_path)
    svc.capture_claim(
        claim_id="C-PREV-1",
        title="Fluxonium spectrum with quoted regime keys",
        statement="Verified transition spectrum across flux bias.",
        regime={
            '"A-site (E_J, E_C, E_L) / h"': "(4.0, 1.0, 0.5) GHz",
            '"Parasitic C_s (vertical only)"': "1.2 fF",
        },
        artifacts=[
            {"file": "figs/spectrum.png", "role": "figure"},
            {"file": "figs/diagram.svg", "role": "figure"},
        ],
    )

    graph = svc.get_knowledge_graph()
    node = next(n for n in graph["nodes"] if n["id"] == "C-PREV-1")
    previews_by_name = {p["name"]: p for p in node["figure_previews"]}

    raster = previews_by_name["spectrum.png"]
    assert raster["full_url"] == f"/api/file?path={urllib.parse.quote('figs/spectrum.png', safe='/')}"
    assert raster["preview_url"] == f"{raster['full_url']}&w=920"
    assert raster["width"] == 1800
    assert raster["height"] == 900
    assert isinstance(raster["data_uri"], str) and raster["data_uri"].startswith("data:image/")

    vector = previews_by_name["diagram.svg"]
    assert vector["full_url"] == f"/api/file?path={urllib.parse.quote('figs/diagram.svg', safe='/')}"
    assert vector["preview_url"] == vector["full_url"]

    assert node["regime_labels"]['"A-site (E_J, E_C, E_L) / h"'] == "A-site ($E_J$, $E_C$, $E_L$) / h"
    assert node["regime_labels"]['"Parasitic C_s (vertical only)"'] == "Parasitic $C_s$ (vertical only)"
    assert any(chip.startswith("A-site ($E_J$, $E_C$, $E_L$) / h =") for chip in node["regime_chips"])
    assert any(chip.startswith("Parasitic $C_s$ (vertical only) =") for chip in node["regime_chips"])
