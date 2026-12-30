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
            status=EpistemicStatus.ACCEPTED,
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
            status=EpistemicStatus.ACCEPTED,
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
            status=EpistemicStatus.ACCEPTED,
            card_template=CardTemplate.REGIME_SUMMARY,
        )
    )
    assert changed.cluster == "Dispersive readout"
    assert changed.layout_x == 120.0
    assert changed.layout_y == 240.0
    assert changed.color == "#3b82f6"
    assert changed.pinned_layout is True
    assert changed.semantic_sha256() == baseline_sha
    c1 = eng.get_node("C01")
    assert c1 is not None and c1.status is EpistemicStatus.ACCEPTED

    vis_updated = eng.update_visual_layout("A01", card_template=CardTemplate.FIGURE_FOCUS)
    assert vis_updated.semantic_sha256() == baseline_sha
    c1_after_vis = eng.get_node("C01")
    assert c1_after_vis is not None and c1_after_vis.status is EpistemicStatus.ACCEPTED

    c1_before = eng.store.claim_path("C01").read_bytes()
    eng.upsert_node(
        vis_updated.model_copy(update={"statement": "Valid only for $g / \\Delta < 0.05$."})
    )
    c1_after = eng.get_node("C01")
    assert c1_after is not None and c1_after.status is EpistemicStatus.ACCEPTED
    assert eng.store.claim_path("C01").read_bytes() == c1_before
    c1_stale = eng.get_claim_staleness("C01")
    assert c1_stale.level == "direct"
    assert c1_stale.severity == "soft"


@pytest.mark.unit
def test_markdown_frontmatter_omits_card_template_on_write_and_preserves_legacy_reads() -> None:
    unset = ClaimNode(id="C-unset", title="Unset template", statement="Pure prose.")
    rendered_unset = render_claim_markdown(unset)
    assert "card_template:" not in rendered_unset
    parsed_unset, _ = parse_claim_markdown(rendered_unset)
    assert parsed_unset.card_template is None

    # New writes always omit retired `card_template:` frontmatter
    for tmpl in CardTemplate:
        node = ClaimNode(
            id=f"C-{tmpl.value}",
            title=f"Claim using {tmpl.value}",
            statement="Physics statement.",
            card_template=tmpl,
        )
        rendered = render_claim_markdown(node)
        assert "card_template:" not in rendered

        # Legacy files containing `card_template:` still parse cleanly and keep identical semantic_sha256
        legacy_md = rendered.replace("created_at:", f"card_template: {tmpl.value}\ncreated_at:")
        parsed, _ = parse_claim_markdown(legacy_md)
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
def test_sqlite_legacy_migration_reads_legacy_card_template(tmp_path: Path) -> None:
    claims_dir = tmp_path / "lemmata" / "claims"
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
    (claims_dir / "OLD2.md").write_text(
        "---\n"
        "id: OLD2\n"
        "kind: numeric\n"
        "title: Legacy templated claim\n"
        "status: proposed\n"
        "card_template: figure_wide\n"
        "created_at: '2026-01-01T00:00:00Z'\n"
        "updated_at: '2026-01-01T00:00:00Z'\n"
        "---\n\n"
        "Legacy body.\n",
        encoding="utf-8",
    )
    db_path = tmp_path / ".lemmata" / "kg.sqlite"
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

    legacy_templated = eng.get_node("OLD2")
    assert legacy_templated is not None
    assert legacy_templated.card_template is CardTemplate.FIGURE_WIDE


@pytest.mark.unit
def test_mcp_boundaries_omit_card_template_and_preserve_figure_dimensions(tmp_path: Path) -> None:
    png_path = tmp_path / "figs" / "sweep_wide.png"
    _write_minimal_png(png_path, 320, 120)
    svg_path = tmp_path / "figs" / "schematic.svg"
    svg_path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50"></svg>', encoding="utf-8")
    corrupt_png = tmp_path / "figs" / "corrupt.png"
    corrupt_png.write_bytes(b"not a valid png payload")

    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools: dict[str, Any] = mcp_srv._tool_manager._tools

    # Retired `card_template` is absent from MCP write tool schemas
    for tool_name in ("record_claims", "propose_knowledge_refactor"):
        schema_str = json.dumps(tools[tool_name].parameters)
        assert "card_template" not in schema_str

    batch_ok = tools["record_claims"].fn(
        claims=[
            {
                "id": "B-FIG",
                "title": "Panoramic figure claim",
                "statement": "Sweep across flux bias.",
                "artifacts": [
                    {"file": "figs/sweep_wide.png", "role": "figure"},
                    {"file": "figs/schematic.svg", "role": "figure"},
                    {"file": "figs/corrupt.png", "role": "figure"},
                ],
            },
            {
                "id": "B-UNSET",
                "title": "Text-only claim",
                "statement": "No figure attached.",
            },
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in batch_ok
    assert set(batch_ok["created"]) == {"B-FIG", "B-UNSET"}

    svc = WorkbenchService(tmp_path)
    graph = svc.get_knowledge_graph()
    nodes_by_id = {n["id"]: n for n in graph["nodes"]}
    assert "card_template" not in nodes_by_id["B-UNSET"]

    previews_by_name = {p["name"]: p for p in nodes_by_id["B-FIG"]["figure_previews"]}
    assert previews_by_name["sweep_wide.png"]["width"] == 320
    assert previews_by_name["sweep_wide.png"]["height"] == 120
    assert previews_by_name["schematic.svg"]["width"] is None
    assert previews_by_name["schematic.svg"]["height"] is None
    assert previews_by_name["corrupt.png"]["width"] is None
    assert previews_by_name["corrupt.png"]["height"] is None

    # Layout preservation on curator draft updates via record_claims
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
        )
    )
    node_upd = eng.get_node("RC-UPD")
    assert node_upd is not None
    save_curator_state(
        CuratorState(curator_last_semantic_sha256={"RC-UPD": node_upd.semantic_sha256()}),
        tmp_path / DEFAULT_STATE_REL,
    )
    upd = tools["record_claims"].fn(
        claims=[
            {
                "id": "RC-UPD",
                "title": "Curator draft refined",
                "statement": "Updated statement.",
            }
        ],
        workspace=str(tmp_path),
    )
    assert "error" not in upd
    assert upd["updated"] == ["RC-UPD"]
    node_upd2 = eng.get_node("RC-UPD")
    assert node_upd2 is not None
    assert node_upd2.cluster == "Dispersive readout"
    assert node_upd2.layout_x == 140.0
    assert node_upd2.layout_y == 280.0
    assert node_upd2.color == "#3b82f6"
    assert node_upd2.pinned_layout is True


@pytest.mark.unit
def test_agent_prompts_avoid_shorthand_and_css_styling_tokens() -> None:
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
    for text in (physics_ctx, skill_md, corpus_md, stage3, referee):
        assert not shorthand_re.search(text)

    assert "corpus.md" in skill_md
    # Retired card_template choices are no longer pushed onto agents in prompts
    for text in (physics_ctx, skill_md, corpus_md):
        assert "card_template" not in text
        for forbidden in FORBIDDEN_STYLING_TOKENS:
            assert not re.search(rf"\b{re.escape(forbidden)}\b", text.lower())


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
