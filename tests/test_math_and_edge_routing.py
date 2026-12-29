"""Regression tests for bare physics math rendering and cross-cluster edge routing."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from lemmata_cli.service_formatting import format_physics_key, format_regime_value

REPO_ROOT = Path(__file__).resolve().parent.parent
WEBVIEW_DIR = REPO_ROOT / "vscode-extension" / "webview" / "src"


def _run_ts_harness(tmp_path: Path, name: str, source: str) -> dict:
    esbuild_bin = REPO_ROOT / "vscode-extension" / "node_modules" / ".bin" / "esbuild"
    node_bin = shutil.which("node")
    if not esbuild_bin.exists() or not node_bin:
        pytest.skip("node/esbuild not available for webview unit harness")

    entry = tmp_path / f"{name}.tsx"
    entry.write_text(source, encoding="utf-8")
    out_cjs = tmp_path / f"{name}.cjs"
    node_env = {**os.environ, "NODE_PATH": str(REPO_ROOT / "vscode-extension" / "node_modules")}

    build = subprocess.run(
        [
            str(esbuild_bin),
            str(entry),
            "--bundle",
            "--platform=node",
            "--format=cjs",
            "--jsx=automatic",
            "--target=node18",
            f"--outfile={out_cjs}",
        ],
        cwd=REPO_ROOT / "vscode-extension",
        env=node_env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert build.returncode == 0, f"esbuild failed:\n{build.stderr}"

    run = subprocess.run(
        [node_bin, str(out_cjs)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert run.returncode == 0, f"node harness failed:\n{run.stderr}"
    return json.loads(run.stdout.strip())


@pytest.mark.unit
def test_python_regime_formatting_preserves_physics_subscripts_and_abs_bars() -> None:
    assert format_regime_value("alpha_bot = L_a^bot / L_a = 1 - alpha_top") == (
        "alpha_bot = L_a^bot / L_a = 1 - alpha_top"
    )
    assert format_regime_value("L_a,n^-1 + E_J,n / phi_0^2 <= W_*") == (
        "L_a,n^-1 + E_J,n / phi_0^2 <= W_*"
    )
    assert format_regime_value("C_gt,j, C_gb,j >= c_min > 0") == (
        "C_gt,j, C_gb,j >= c_min > 0"
    )
    assert format_physics_key('"Pairwise coupling |g_jk| / h"') == (
        "Pairwise coupling $|g_{jk}|$ / h"
    )
    assert format_physics_key('"Sharing ratio |L_jk| / L_jj"') == (
        "Sharing ratio $|L_{jk}|$ / $L_{jj}$"
    )
    # Must not partially slice comma-indexed or superscripted symbols in prose keys
    assert format_physics_key('"Curvature L_a,n^-1"') == "Curvature L_a,n^-1"
    # Existing prose-key behavior stays intact
    assert format_regime_value("incoherent_2pi_jumps") == "incoherent 2π jumps"
    assert format_physics_key("psi_parameter") == "Psi parameter"


@pytest.mark.unit
def test_webview_bare_physics_math_comma_subscripts_star_and_operators(tmp_path: Path) -> None:
    math_path = json.dumps(str(WEBVIEW_DIR / "components" / "MathText.tsx"))
    fmt_path = json.dumps(str(WEBVIEW_DIR / "physicsFormat.ts"))
    source = "\n".join(
        [
            "import React from 'react';",
            "import { renderToStaticMarkup } from 'react-dom/server';",
            f"import {{ MathText, promoteBarePhysicsMath }} from {math_path};",
            f"import {{ humanizePhysicsKey, humanizeRegimeValue }} from {fmt_path};",
            "const cases = {",
            "  curvature: 'L_a,n^-1 + E_J,n / phi_0^2 <= W_*',",
            "  capFloor: 'C_gt,j, C_gb,j >= c_min > 0',",
            "  charge: 'Q_tot = 0',",
            "  compensated: 'Half flux (pi), compensated E_C,nn^ad',",
            "  railSplit: humanizeRegimeValue('alpha_bot = L_a^bot / L_a = 1 - alpha_top'),",
            "  scalingLimit: 'C_par -> eta C_par (eta -> 0+)',",
            "  asymptotic: 'L_gnd << L_arm',",
            "  groundMesh: 'L_gp << L_s (realistic) vs L_gp >> L_s (failure)',",
            "  bounds: 'j <= 0.063, b <= 0.025, a <= 0.005',",
            "  absRatio: humanizePhysicsKey('\"Sharing ratio |L_jk| / L_jj\"'),",
            "  noStealNextSub: 'E_J,E_C',",
            "  noEatItalic: 'a_*italic* and *emph* with W_* and E_1-E_2 vs E_1 - E_2',",
            "};",
            "const promoted = Object.fromEntries(Object.entries(cases).map(([k, v]) => [k, promoteBarePhysicsMath(v)]));",
            "const html = Object.fromEntries(Object.entries(cases).map(([k, v]) => [k, renderToStaticMarkup(React.createElement(MathText, { text: v, inlineOnly: true }))]));",
            "console.log(JSON.stringify({ promoted, html }));",
        ]
    )
    data = _run_ts_harness(tmp_path, "math_regression", source)
    promoted = data["promoted"]
    html = data["html"]

    assert promoted["curvature"] == r"$L_{a,n}^{-1} + E_{J,n}/\phi_0^2 \leq W_{*}$"
    assert promoted["capFloor"] == r"$C_{gt,j},\; C_{gb,j} \geq c_{\text{min}} > 0$"
    assert promoted["charge"] == r"$Q_{\text{tot}} = 0$"
    assert promoted["compensated"] == r"Half flux (pi), compensated $E_{C,nn}^{\text{ad}}$"
    assert promoted["railSplit"] == r"$\alpha_{\text{bot}} = L_a^{\text{bot}}/L_a = 1 - \alpha_{\text{top}}$"
    assert promoted["scalingLimit"] == r"$C_{\text{par}} \to \eta C_{\text{par}}$ ($\eta \to 0^{+}$)"
    assert promoted["asymptotic"] == r"$L_{\text{gnd}} \ll L_{\text{arm}}$"
    assert promoted["groundMesh"] == r"$L_{gp} \ll L_s$ (realistic) vs $L_{gp} \gg L_s$ (failure)"
    assert promoted["bounds"] == r"$j \leq 0.063$, $b \leq 0.025$, $a \leq 0.005$"
    assert promoted["absRatio"] == r"Sharing ratio $|L_{jk}|/L_{jj}$"

    # Guard against regressions: no stealing across `,E_C`, no eating `*italic*`, unspaced `-` stays outside math
    assert promoted["noStealNextSub"] == "$E_J$,$E_C$"
    assert "a_*italic*" in promoted["noEatItalic"]
    assert "$W_{*}$" in promoted["noEatItalic"]
    assert "<em><span>emph</span></em>" in html["noEatItalic"]
    assert "$E_1$-$E_2$" in promoted["noEatItalic"]
    assert "$E_1 - E_2$" in promoted["noEatItalic"]

    # Rendered HTML for the Image-1 equations must contain zero KaTeX error spans and zero raw ASCII operators
    for key in ("curvature", "capFloor", "charge", "railSplit"):
        rendered = html[key]
        assert 'class="katex-error"' not in rendered
        assert 'data-math-rendered="true"' in rendered
        visible = re.sub(r"<annotation[^>]*>.*?</annotation>", "", rendered)
        assert "W_*" not in visible
        assert "&lt;=" not in visible
        assert "&gt;=" not in visible


@pytest.mark.unit
def test_cross_cluster_edge_routing_has_no_hairpins_or_detached_tails(tmp_path: Path) -> None:
    elk_path = json.dumps(str(WEBVIEW_DIR / "components" / "elkLayout.ts"))
    source = "\n".join(
        [
            f"import {{ computeAllModeLayouts }} from {elk_path};",
            "function makeNode(id: string, cluster: string, title = id) {",
            "  return { id, kind: 'numeric', title, status: 'proposed', priority: 'supporting', cluster, summary: title, statement: title, regime: {}, artifacts: [] };",
            "}",
            "function findHairpins(points: Array<{x: number; y: number}>) {",
            "  const bad: Array<{index: number; jog: number}> = [];",
            "  for (let i = 0; i + 3 < points.length; i++) {",
            "    const [a, b, c, d] = [points[i], points[i+1], points[i+2], points[i+3]];",
            "    const dx1 = b.x - a.x, dy1 = b.y - a.y;",
            "    const dx2 = c.x - b.x, dy2 = c.y - b.y;",
            "    const dx3 = d.x - c.x, dy3 = d.y - c.y;",
            "    const len2 = Math.hypot(dx2, dy2);",
            "    if (len2 < 12 && (dx1 * dx3 + dy1 * dy3) < -100) {",
            "      bad.push({ index: i, jog: len2 });",
            "    }",
            "  }",
            "  return bad;",
            "}",
            "async function main() {",
            "  // 6 clusters (2x3 grid): row 0 = C1, C2, C3; row 1 = C4 (multi-column tall), C5 (tall middle), C6 (short right)",
            "  const nodes = [",
            "    makeNode('A1', 'Sec 1'), makeNode('A2', 'Sec 1'),",
            "    makeNode('B1', 'Sec 2'), makeNode('B2', 'Sec 2'),",
            "    makeNode('C1', 'Sec 3'),",
            "    // Sec 4 has 2 columns so D2 sits in column 2 with D1 directly to its left",
            "    makeNode('D1', 'Sec 4'), makeNode('D2', 'Sec 4'), makeNode('D3', 'Sec 4'), makeNode('D4', 'Sec 4'),",
            "    makeNode('E1', 'Sec 5'),",
            "    makeNode('F1', 'Sec 6'),",
            "  ];",
            "  const edges = [",
            "    // Section causal spine Sec 1 -> Sec 2 -> Sec 3 and Sec 4, Sec 5, Sec 6",
            "    { id: 'e-a1-a2', source: 'A2', target: 'A1', kind: 'depends_on' },",
            "    { id: 'e-a2-b1', source: 'B1', target: 'A2', kind: 'depends_on' },",
            "    { id: 'e-b1-b2', source: 'B2', target: 'B1', kind: 'depends_on' },",
            "    { id: 'e-b2-c1', source: 'C1', target: 'B2', kind: 'depends_on' },",
            "    { id: 'e-d1-d2', source: 'D2', target: 'D1', kind: 'depends_on' },",
            "    { id: 'e-d1-d3', source: 'D3', target: 'D1', kind: 'depends_on' },",
            "    { id: 'e-d3-d4', source: 'D4', target: 'D3', kind: 'depends_on' },",
            "    // Put Sec 4, Sec 5, Sec 6 downstream of Sec 3 in the same causal layer (Row 1: cols 0, 1, 2)",
            "    { id: 'e-c1-d1', source: 'D1', target: 'C1', kind: 'depends_on' },",
            "    { id: 'e-d1-e1', source: 'E1', target: 'D1', kind: 'depends_on' },",
            "    { id: 'e-d1-f1', source: 'F1', target: 'D1', kind: 'depends_on' },",
            "    // Same-row backward cross-cluster edges into interior column D2 (exact Image-2 geometry!)",
            "    { id: 'e-back-adj', source: 'D2', target: 'E1', kind: 'depends_on' },",
            "    { id: 'e-back-skip', source: 'D2', target: 'F1', kind: 'depends_on' },",
            "    // Upper-row to lower-row interior column D2",
            "    { id: 'e-down-interior', source: 'D2', target: 'B1', kind: 'depends_on' },",
            "    // Lower-row to upper-row interior column B2",
            "    { id: 'e-up-interior', source: 'B2', target: 'D1', kind: 'depends_on' },",
            "  ];",
            "  const layouts = await computeAllModeLayouts(nodes as any, edges as any, { collapsedClusters: new Set() });",
            "  const meso = layouts.meso;",
            "  const containerById = new Map(meso.containers.map((c) => [c.id, c]));",
            "  const absClaim = new Map<string, {x: number; y: number; width: number; height: number}>();",
            "  for (const cl of meso.claims) {",
            "    const p = cl.parentId ? containerById.get(cl.parentId) : null;",
            "    absClaim.set(cl.id, { x: (p?.x ?? 0) + cl.x, y: (p?.y ?? 0) + cl.y, width: cl.width, height: cl.height });",
            "  }",
            "  const hairpins: Record<string, unknown> = {};",
            "  const endpointGaps: Record<string, {startDx: number; startDy: number; endDx: number; endDy: number; cross: boolean}> = {};",
            "  for (const e of edges) {",
            "    const route = meso.edgeRoutes.get(e.id);",
            "    if (!route) throw new Error('Missing route for ' + e.id);",
            "    const hp = findHairpins(route.points);",
            "    if (hp.length > 0) hairpins[e.id] = { hp, points: route.points };",
            "    // depends_on flows target -> source",
            "    const src = absClaim.get(e.target)!;",
            "    const tgt = absClaim.get(e.source)!;",
            "    const cross = meso.nodeToCluster.get(e.target) !== meso.nodeToCluster.get(e.source);",
            "    const first = route.points[0];",
            "    const last = route.points[route.points.length - 1];",
            "    endpointGaps[e.id] = {",
            "      startDx: Math.abs(first.x - (src.x + src.width)),",
            "      startDy: Math.abs(first.y - (src.y + src.height / 2)),",
            "      endDx: Math.abs(last.x - tgt.x),",
            "      endDy: Math.abs(last.y - (tgt.y + tgt.height / 2)),",
            "      cross,",
            "    };",
            "  }",
            "  const sec4 = meso.containers.find((c) => c.label === 'Sec 4')!;",
            "  const sec5 = meso.containers.find((c) => c.label === 'Sec 5')!;",
            "  const backAdjPts = meso.edgeRoutes.get('e-back-adj')!.points;",
            "  const minBackAdjX = Math.min(...backAdjPts.map((p) => p.x));",
            "  console.log(JSON.stringify({",
            "    hairpins,",
            "    endpointGaps,",
            "    sec4Row: sec4.gridRow,",
            "    sec4Col: sec4.gridCol,",
            "    sec5Row: sec5.gridRow,",
            "    sec5Col: sec5.gridCol,",
            "    sec4Left: sec4.x,",
            "    minBackAdjX,",
            "    backAdjPts,",
            "  }));",
            "}",
            "main();",
        ]
    )
    data = _run_ts_harness(tmp_path, "edge_routing_regression", source)
    assert data["hairpins"] == {}, f"Unexpected hairpin edges: {data['hairpins']}"
    for eid, gaps in data["endpointGaps"].items():
        assert gaps["startDx"] <= 1.0, f"Detached start X on {eid}: {gaps}"
        assert gaps["endDx"] <= 1.0, f"Detached end X on {eid}: {gaps}"
        if gaps["cross"]:
            assert gaps["startDy"] <= 1.0, f"Detached start Y on {eid}: {gaps}"
            assert gaps["endDy"] <= 1.0, f"Detached end Y on {eid}: {gaps}"
    # Verify Sec 4 and Sec 5 actually sat on the same row with Sec 5 right of Sec 4
    assert data["sec4Row"] == data["sec5Row"] and data["sec5Col"] > data["sec4Col"], data
    # The backward same-row edge into Sec 4 col 2 must NOT overshoot past Sec 4's left border
    assert data["minBackAdjX"] > data["sec4Left"], (
        f"Same-row backward edge overshot left of target container: "
        f"minX={data['minBackAdjX']} <= sec4Left={data['sec4Left']}, pts={data['backAdjPts']}"
    )


@pytest.mark.unit
def test_macro_connected_cluster_directions(tmp_path: Path) -> None:
    elk_path = json.dumps(str(WEBVIEW_DIR / "components" / "elkLayout.ts"))
    source = "\n".join(
        [
            f"import {{ computeConnectedClusterDirections }} from {elk_path};",
            "const clusterEdges = [",
            "  { sourceClusterId: 'c1', targetClusterId: 'c3' },",
            "  { sourceClusterId: 'c4', targetClusterId: 'c3' },",
            "  { sourceClusterId: 'c3', targetClusterId: 'c4' },",
            "  { sourceClusterId: 'c3', targetClusterId: 'c5' },",
            "  { sourceClusterId: 'c1', targetClusterId: 'c2' },",
            "  { sourceClusterId: 'c3', targetClusterId: 'c3' },",
            "];",
            "const fromC3 = Object.fromEntries(computeConnectedClusterDirections('c3', clusterEdges));",
            "const fromC2 = Object.fromEntries(computeConnectedClusterDirections('c2', clusterEdges));",
            "const fromNone = Object.fromEntries(computeConnectedClusterDirections(null, clusterEdges));",
            "console.log(JSON.stringify({ fromC3, fromC2, fromNone }));",
        ]
    )
    data = _run_ts_harness(tmp_path, "macro_connected_clusters", source)
    assert data["fromC3"] == {
        "c1": "incoming",
        "c4": "both",
        "c5": "outgoing",
    }
    assert data["fromC2"] == {"c1": "incoming"}
    assert data["fromNone"] == {}
