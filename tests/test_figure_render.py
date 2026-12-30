"""Unit tests for on-the-fly standalone TeX/TikZ figure detection, rendering, and caching."""

from __future__ import annotations

import os
import struct
import time
import zlib
from pathlib import Path

import pytest
from lemmata_cli import figure_render
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EpistemicStatus,
    is_standalone_tex_figure,
)
from lemmata_kg import KnowledgeGraphEngine


def _write_png(path: Path, width: int = 80, height: int = 50) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x40\x80\xc0" * width for _ in range(height))
    path.write_bytes(sig + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))


@pytest.mark.unit
def test_is_standalone_tex_figure_distinguishes_standalone_from_prose_and_style(
    tmp_path: Path,
) -> None:
    standalone = tmp_path / "fig1.tex"
    standalone.write_text(
        "% Standalone figure\n\\documentclass[border=2pt]{standalone}\n\\begin{document}\nA\n\\end{document}\n",
        encoding="utf-8",
    )
    assert is_standalone_tex_figure(standalone) is True

    # Style file mentioning standalone only in a comment must be rejected
    style_file = tmp_path / "figure-style.tex"
    style_file.write_text(
        "% Intended for \\documentclass{standalone}\n% \\begin{document}\n\\newcommand{\\foo}{bar}\n",
        encoding="utf-8",
    )
    assert is_standalone_tex_figure(style_file) is False

    # Caption fragment and manuscript section must be rejected
    caption = tmp_path / "caption.tex"
    caption.write_text("\\caption{Summary.}\n", encoding="utf-8")
    assert is_standalone_tex_figure(caption) is False

    section = tmp_path / "framework.tex"
    section.write_text(
        "\\documentclass{revtex4-2}\n\\begin{document}\n\\section{Model}\n\\end{document}\n",
        encoding="utf-8",
    )
    assert is_standalone_tex_figure(section) is False


@pytest.mark.unit
def test_resolve_rendered_figure_fast_sibling_cache_invalidation_and_graph_preview(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fig_dir = tmp_path / "Figures" / "fig1"
    fig_dir.mkdir(parents=True)
    style_dep = tmp_path / "Figures" / "style.tex"
    style_dep.write_text("\\newcommand{\\mycolor}{blue}\n", encoding="utf-8")
    tex_file = fig_dir / "fig1.tex"
    tex_file.write_text(
        "\\documentclass[border=2pt]{standalone}\n"
        "\\input{../style.tex}\n"
        "\\begin{document}\nDiagram\n\\end{document}\n",
        encoding="utf-8",
    )

    # 1. Fresh pre-compiled sibling PNG in .latex-out/ resolves directly without compiling
    sibling_png = fig_dir / ".latex-out" / "fig1.png"
    _write_png(sibling_png, 120, 60)
    future_ns = max(tex_file.stat().st_mtime_ns, style_dep.stat().st_mtime_ns) + 5_000_000_000
    os.utime(sibling_png, ns=(future_ns, future_ns))

    compile_calls: list[str] = []

    def _fake_compile(target: Path, out_png: Path) -> tuple[bool, str]:
        compile_calls.append(target.name)
        _write_png(out_png, 160, 90)
        return True, ""

    monkeypatch.setattr(figure_render, "_compile_standalone_tex_to_png", _fake_compile)
    monkeypatch.setattr(figure_render, "_find_tool", lambda name: f"/usr/bin/{name}")

    resolved_fast = figure_render.resolve_rendered_figure_path(tmp_path, "Figures/fig1/fig1.tex")
    assert resolved_fast == sibling_png.resolve()
    assert compile_calls == []

    # 2. Editing the included style dependency makes sibling stale -> compiles on the fly & caches
    newer_ns = future_ns + 5_000_000_000
    style_dep.write_text("\\newcommand{\\mycolor}{red}\n", encoding="utf-8")
    os.utime(style_dep, ns=(newer_ns, newer_ns))

    resolved_compiled = figure_render.resolve_rendered_figure_path(tmp_path, "Figures/fig1/fig1.tex")
    assert resolved_compiled is not None
    assert ".lemmata/rendered_figures/" in resolved_compiled.as_posix()
    assert resolved_compiled.is_file()
    assert compile_calls == ["fig1.tex"]

    # 3. Second call hits disk cache with zero recompile
    resolved_cached = figure_render.resolve_rendered_figure_path(tmp_path, "Figures/fig1/fig1.tex")
    assert resolved_cached == resolved_compiled
    assert compile_calls == ["fig1.tex"]

    # 4. Graph service populates `figure_previews` for a claim attaching ONLY `fig1.tex`
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            title="Circuit diagram illustrates port couplings",
            statement="Standalone TikZ figure previews directly on the map.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Framework",
            artifacts=[ArtifactRef(file="Figures/fig1/fig1.tex")],
        ),
        actor="agent",
    )
    svc = WorkbenchService(tmp_path)
    graph = svc.get_knowledge_graph()
    node = next(n for n in graph["nodes"] if n["id"] == "C-01")
    previews = node["figure_previews"]
    assert len(previews) == 1
    assert previews[0]["name"] == "fig1.tex"
    assert previews[0]["source_path"] == "Figures/fig1/fig1.tex"
    assert previews[0]["path"].startswith(".lemmata/rendered_figures/")
    assert previews[0]["width"] == 160
    assert previews[0]["height"] == 90
    assert previews[0]["data_uri"]

    # 5. Attaching BOTH fig1.tex and a stale sibling .latex-out/fig1.png deduplicates to 1 preview
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            title="Circuit diagram illustrates port couplings",
            statement="Standalone TikZ figure previews directly on the map.",
            status=EpistemicStatus.ACCEPTED,
            priority=ClaimPriority.CORE,
            cluster="Framework",
            artifacts=[
                ArtifactRef(file="Figures/fig1/.latex-out/fig1.png", role="figure"),
                ArtifactRef(file="Figures/fig1/fig1.tex"),
            ],
        ),
        actor="agent",
    )
    graph_dedup = svc.get_knowledge_graph()
    node_dedup = next(n for n in graph_dedup["nodes"] if n["id"] == "C-01")
    assert len(node_dedup["figure_previews"]) == 1
    assert node_dedup["figure_previews"][0]["path"].startswith(".lemmata/rendered_figures/")

    # 6. Editing tex_file again invalidates old cache and prunes stale cached file
    time.sleep(0.01)
    tex_file.write_text(
        "\\documentclass[border=2pt]{standalone}\n"
        "\\input{../style.tex}\n"
        "\\begin{document}\nDiagram v2\n\\end{document}\n",
        encoding="utf-8",
    )
    resolved_v2 = figure_render.resolve_rendered_figure_path(tmp_path, "Figures/fig1/fig1.tex")
    assert resolved_v2 is not None and resolved_v2 != resolved_compiled
    assert compile_calls == ["fig1.tex", "fig1.tex"]
    assert not resolved_compiled.exists()
