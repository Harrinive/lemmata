"""Browser regression tests for Trial 6 -> Trial 7 workbench UI fixes.

Covers:
  1. Data-only study (0 figures, 0 pinned views, >=1 data files) defaults to Data tab
     and honors explicit click on Overview; figure-bearing study defaults to Overview.
  2. Smart 3D default slicing (`83 x 26 x 2` opens on `83 x 26` with `:, :, 0`) and
     physical coordinate value readout next to pinned slider index (`3.50 (0 / 82)`).
  3. Disjoint `1D`, `2D` (`ndim === 2`), and `3D+` (`ndim >= 3`) dataset filter counts
     with empty filter pills hidden cleanly.
  4. `formatHdf5AxisLabel` strips `_grid`/`_sweep`/`_ladder`/`_axis` before unit suffixes
     (`wr_grid_ghz` -> omega_r (GHz), `nbar_grid` -> n-bar).
  5. Near-constant 1D y-axis ticks (`[3.39500, 3.39508]`) widen precision automatically
     so ticks are never duplicated.
  6. Knowledge Map auto-fit on live expansion from seed (<= 2 nodes) to multi-node (>= 3)
     when user has not manually panned/zoomed, and preserves manual pan/zoom when user has.
  7. Deduplicated `figure_previews` (without `plot_thumbnail`), `figure_items` (without
     `gallery`), and `coverage_pct: null` on sanity-passed studies.
  8. Hyphenated bare Greek tokens (`Large-chi`, `zero-phi`) render KaTeX without corrupting
     normal English words (`machine`, `architecture`, `non-chiral`).

Run with: uv run python tests/browser_trial6_regressions.py (Chrome or Playwright Chromium required).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import h5py
import numpy as np
from browser_data_helpers import (
    CHROME,
    assert_worktree_source,
    close_studies_flyout,
    emit,
    open_datasets_flyout,
    open_studies_flyout,
    rpc,
    select_study,
    serve,
)
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    ParameterSplit,
    RunCard,
    RunStatus,
    ToleranceCheck,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore
from playwright.sync_api import sync_playwright

assert_worktree_source()

checks: list[bool] = []


def check(name: str, condition: bool, observed: object) -> None:
    checks.append(bool(condition))
    emit(name, passed=bool(condition), observed=observed)


def build_trial6_fixture(ws: Path) -> dict[str, str]:
    runs_dir = ws / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    # Minimal valid 1x1 PNG figure
    png_bytes = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c6360f8cf0000000501015b7528b70000000049454e44ae426082"
    )
    fig_rel = "runs/fig_window_overview.png"
    (ws / fig_rel).write_bytes(png_bytes)

    # HDF5 file 1: Data-only study with 0 2D arrays, 2 3D arrays, 1 near-constant 1D array
    h5_data_only = "runs/data_only_3d.h5"
    with h5py.File(ws / h5_data_only, "w") as h5:
        wr = np.linspace(3.5, 8.6, 83)
        ng = np.linspace(0.0, 0.5, 26)
        nbar = np.linspace(0.0, 40.0, 41)
        h5.create_dataset("/wr_grid_ghz", data=wr)
        h5.create_dataset("/ng_grid", data=ng)
        h5.create_dataset("/nbar_grid", data=nbar)

        # (83, 26, 2): smart 3D default slicing must pick (83 x 26) with `:, :, 0`
        branch_3d = np.zeros((83, 26, 2), dtype=float)
        for i in range(83):
            for j in range(26):
                branch_3d[i, j, 0] = 0.01 * i + 0.05 * j
                branch_3d[i, j, 1] = 1.0 + 0.01 * i - 0.02 * j
        h5.create_dataset("/branch_map_3d", data=branch_3d)

        # (83, 41, 26): all 3 axes resolved; smart 3D picks (83 x 41), pins axis 2 (`ng_grid`)
        cube_3d = np.zeros((83, 41, 26), dtype=float)
        for k in range(26):
            cube_3d[:, :, k] = k * 0.1 + np.outer(wr / 10.0, nbar / 40.0)
        h5.create_dataset("/nbar_cube_3d", data=cube_3d)

        # Near-constant 1D curve [3.39500, 3.39508] vs nbar_grid
        near_const = np.linspace(3.39500, 3.39508, 41)
        h5.create_dataset("/near_const_1d", data=near_const)

    # HDF5 file 2: Mixed 1D, 2D, and 3D arrays (disjoint counts: 1D=1, 2D=1, 3D+=1)
    h5_mixed = "runs/mixed_dims.h5"
    with h5py.File(ws / h5_mixed, "w") as h5:
        wr2 = np.linspace(5.0, 7.0, 20)
        nbar2 = np.linspace(0.0, 28.0, 15)
        h5.create_dataset("/wr_grid_ghz", data=wr2)
        h5.create_dataset("/nbar_grid", data=nbar2)
        h5.create_dataset("/curve_1d", data=np.sin(wr2))
        h5.create_dataset("/surface_2d", data=np.outer(wr2, nbar2))
        h5.create_dataset("/volume_3d", data=np.ones((20, 15, 2), dtype=float))

    store = LemmataRunStore(ws)
    sanity_check = [ToleranceCheck(name="sanity_finite", value=0.0, tolerance=1.0, status="pass")]

    # Study 1: Data-only study (0 figures, 0 pinned views, 1 HDF5 file)
    store.log_run(
        RunCard(
            run_id="do-r1",
            name="data-only-run",
            tags=["study:Data Only 3D Sweep"],
            status=RunStatus.SUCCESS,
            overall_health="pass",
            started_at="2026-12-25T10:00:00Z",
            parameters=ParameterSplit(physical={"f_q_ghz": 5.3}, numerical={"n_cut": 40}),
            observables={"peak_gap_mhz": 3.395},
            primary_observable="peak_gap_mhz",
            health_checks=sanity_check,
            figures=[],
            data_files=[h5_data_only],
        )
    )

    # Study 2: Figure-bearing study with mixed-dim HDF5 (defaults to Overview)
    store.log_run(
        RunCard(
            run_id="fig-r1",
            name="figure-study-run",
            tags=["study:Figure Overview Study"],
            status=RunStatus.SUCCESS,
            overall_health="pass",
            started_at="2026-12-25T10:05:00Z",
            parameters=ParameterSplit(physical={"f_q_ghz": 5.3}, numerical={"n_cut": 40}),
            observables={"chi_mhz": -2.89},
            primary_observable="chi_mhz",
            health_checks=sanity_check,
            figures=[fig_rel],
            data_files=[h5_mixed],
        )
    )

    # Seed Knowledge Graph: 1 node (Q-01) with hyphenated Greek & English false-positive words
    kg = KnowledgeGraphEngine(ws)
    kg.upsert_node(
        ClaimNode(
            id="Q-01",
            title="Large-chi window and zero-phi stability in non-chiral machine architecture",
            kind=ClaimKind.QUESTION,
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            topic="dispersive",
            cluster="Dispersive",
            statement=(
                "Evaluate Large-chi readout speed and zero-phi resilience across non-chiral "
                "machine architecture variants."
            ),
        ),
        actor="agent",
    )

    return {"fig_rel": fig_rel}


def expand_knowledge_graph(ws: Path, fig_rel: str) -> None:
    kg = KnowledgeGraphEngine(ws)
    new_claims = [
        ClaimNode(
            id="C-01",
            title="Large-chi dispersive shift matches full non-RWA Floquet",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="dispersive",
            cluster="Dispersive",
            statement="Non-RWA Floquet confirms $|\\chi_1|/2\\pi$ in the Large-chi regime.",
            artifacts=[ArtifactRef(file=fig_rel, role="figure", label="Window overview")],
        ),
        ClaimNode(
            id="C-02",
            title="Zero-phi charge-insensitive branch separation",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="dispersive",
            cluster="Dispersive",
            statement="Bandgap remains open at zero-phi across the sweep.",
        ),
        ClaimNode(
            id="C-03",
            title="Multi-photon crossing floor across primary band",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="certification",
            cluster="Certification",
            statement="Dense continuous-mesh bisection certifies the crossing floor.",
        ),
        ClaimNode(
            id="C-04",
            title="Purcell decay budget stays below readout rate",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            topic="certification",
            cluster="Certification",
            statement="Dressed Purcell factor stays bounded throughout the operating window.",
        ),
    ]
    for node in new_claims:
        kg.upsert_node(node, actor="agent")

    for src, dst in [("Q-01", "C-01"), ("Q-01", "C-02"), ("C-01", "C-03"), ("C-02", "C-04")]:
        kg.add_edge(KnowledgeEdge(source=src, target=dst, kind=EdgeKind.SUPPORTS), actor="agent")


def run() -> int:
    with TemporaryDirectory(prefix="lemmata-trial6-reg-") as td:
        ws = Path(td)
        fixture = build_trial6_fixture(ws)

        with serve(ws) as base_url:
            studies = {s["title"]: s for s in rpc(base_url, "studies.list")["studies"]}
            data_only_sid = studies["Data Only 3D Sweep"]["study_id"]
            fig_sid = studies["Figure Overview Study"]["study_id"]

            launch_kwargs = {"headless": True}
            if CHROME:
                launch_kwargs["executable_path"] = CHROME

            with sync_playwright() as p:
                browser = p.chromium.launch(**launch_kwargs)

                # ================================================================
                # Part 1: Knowledge Map — hyphenated Greek, auto-fit on live growth,
                #         and deduplicated `figure_previews` without `plot_thumbnail`
                # ================================================================
                page = browser.new_page(viewport={"width": 1440, "height": 900})

                # Strip `plot_thumbnail` from every node in `kg.graph` to verify deduplicated contract
                def strip_plot_thumbnail(route):
                    resp = route.fetch()
                    body = json.loads(resp.text())
                    result = body.get("result")
                    if isinstance(result, dict):
                        for node in result.get("nodes", []):
                            if isinstance(node, dict) and node.get("figure_previews"):
                                node.pop("plot_thumbnail", None)
                    route.fulfill(
                        status=resp.status,
                        headers=dict(resp.headers),
                        body=json.dumps(body),
                    )

                page.route("**/api/rpc/kg.graph", strip_plot_thumbnail)

                page.goto(f"{base_url}/?tab=knowledge", wait_until="networkidle")
                page.locator('[data-claim-id="Q-01"]').wait_for(timeout=15000)
                page.wait_for_timeout(400)

                # 1a. Hyphenated Greek (`Large-chi`, `zero-phi`) renders KaTeX without corrupting English words
                q01_card = page.locator('[data-claim-id="Q-01"]')
                q01_math_info = q01_card.evaluate(
                    """(el) => {
                        const titleEl = el.querySelector('.wb-claim-title') || el;
                        const katexTexts = Array.from(titleEl.querySelectorAll('.katex'))
                            .map((k) => (k.textContent || '').trim());
                        const plainText = (titleEl.textContent || '').replace(/\\s+/g, ' ').trim();
                        return { katexCount: katexTexts.length, katexTexts, plainText };
                    }"""
                )
                check(
                    "hyphenated Greek (Large-chi, zero-phi) renders KaTeX without corrupting English words",
                    q01_math_info["katexCount"] == 2
                    and q01_math_info["katexTexts"] == ["\u03c7", "\u03d5"]
                    and "Large-\u03c7" in q01_math_info["plainText"]
                    and "zero-\u03d5" in q01_math_info["plainText"]
                    and "non-chiral" in q01_math_info["plainText"]
                    and "machine" in q01_math_info["plainText"]
                    and "architecture" in q01_math_info["plainText"],
                    q01_math_info,
                )

                # 1b. Live expansion from seed (1 node) -> 5 nodes across 2 sections auto-fits viewport
                vp_before = page.locator(".react-flow__viewport").get_attribute("style") or ""
                expand_knowledge_graph(ws, fixture["fig_rel"])
                page.get_by_role("button", name="Refresh").click()
                page.locator('[data-claim-id="C-04"]').wait_for(timeout=15000)
                page.wait_for_timeout(650)

                vp_after = page.locator(".react-flow__viewport").get_attribute("style") or ""
                stage_box = page.locator(".react-flow").bounding_box()
                all_ids = ["Q-01", "C-01", "C-02", "C-03", "C-04"]
                card_boxes = {
                    cid: page.locator(f'[data-claim-id="{cid}"]').bounding_box()
                    for cid in all_ids
                }
                all_visible_in_stage = bool(stage_box) and all(
                    box is not None
                    and box["x"] >= stage_box["x"] - 12
                    and box["y"] >= stage_box["y"] - 12
                    and box["x"] + box["width"] <= stage_box["x"] + stage_box["width"] + 12
                    and box["y"] + box["height"] <= stage_box["y"] + stage_box["height"] + 12
                    for box in card_boxes.values()
                )
                check(
                    "Knowledge Map auto-fits viewport on seed (1 node) -> multi-node (5 nodes) live expansion",
                    vp_after != vp_before and all_visible_in_stage,
                    {
                        "vp_before": vp_before,
                        "vp_after": vp_after,
                        "stage": stage_box,
                        "cards": card_boxes,
                    },
                )

                # 1c. Deduplicated `figure_previews` (without `plot_thumbnail`) renders on Micro card & Inspector
                page.locator('[data-zoom-action="micro"]').click()
                page.wait_for_timeout(500)
                c01_thumb = page.locator('[data-claim-id="C-01"] img')
                c01_thumb.wait_for(timeout=10000)
                c01_thumb_loaded = c01_thumb.evaluate(
                    "(img) => img.complete && img.naturalWidth > 0"
                )
                page.locator('[data-claim-id="C-01"] .wb-micro-title').click()
                inspector_img = page.locator('[data-testid="claim-inspector"] .wb-figure-img')
                inspector_img.wait_for(timeout=10000)
                inspector_loaded = inspector_img.evaluate(
                    "(img) => img.complete && img.naturalWidth > 0"
                )
                check(
                    "deduplicated figure_previews (no plot_thumbnail) renders on Detailed card and Claim Inspector",
                    bool(c01_thumb_loaded) and bool(inspector_loaded),
                    {"card_loaded": c01_thumb_loaded, "inspector_loaded": inspector_loaded},
                )
                page.close()

                # 1d. Manual pan/zoom prevents auto-fit hijack on live seed -> multi-node expansion
                # Use a fresh temp workspace starting at 1 node, zoom manually, then expand to 5 nodes.
                with TemporaryDirectory(prefix="lemmata-trial6-manual-") as td2:
                    ws2 = Path(td2)
                    fix2 = build_trial6_fixture(ws2)
                    with serve(ws2) as base_url2:
                        p2 = browser.new_page(viewport={"width": 1440, "height": 900})
                        p2.goto(f"{base_url2}/?tab=knowledge", wait_until="networkidle")
                        p2.locator('[data-claim-id="Q-01"]').wait_for(timeout=15000)
                        p2.wait_for_timeout(350)
                        # User manually zooms in twice
                        p2.get_by_role("button", name="Zoom in").click()
                        p2.wait_for_timeout(260)
                        p2.get_by_role("button", name="Zoom in").click()
                        p2.wait_for_timeout(300)
                        vp_manual = p2.locator(".react-flow__viewport").get_attribute("style") or ""
                        expand_knowledge_graph(ws2, fix2["fig_rel"])
                        p2.get_by_role("button", name="Refresh").click()
                        p2.locator('[data-claim-id="C-04"]').wait_for(timeout=15000)
                        p2.wait_for_timeout(600)
                        vp_post_manual = (
                            p2.locator(".react-flow__viewport").get_attribute("style") or ""
                        )
                        check(
                            "Knowledge Map respects manual user zoom and does not auto-fit over it",
                            vp_post_manual == vp_manual,
                            {"vp_manual": vp_manual, "vp_post_manual": vp_post_manual},
                        )
                        p2.close()

                # ================================================================
                # Part 2: Compute Matrix — data-only default tab, smart 3D slicing,
                #         physical slider readout, disjoint 2D/3D+ filters,
                #         wr_grid_ghz/nbar_grid labels, near-constant 1D y-ticks,
                #         and deduplicated `figure_items` + `coverage_pct: null`
                # ================================================================
                cpage = browser.new_page(viewport={"width": 1440, "height": 900})

                # Intercept `studies.list` & `studies.detail` to simulate deduplicated backend payloads
                def dedupe_studies_list(route):
                    resp = route.fetch()
                    body = json.loads(resp.text())
                    result = body.get("result")
                    if isinstance(result, dict):
                        for st in result.get("studies", []):
                            if isinstance(st, dict):
                                st["coverage_pct"] = None
                                st.pop("hdf5_datasets", None)
                                for df in st.get("data_files", []) or []:
                                    if isinstance(df, dict):
                                        df["dataset_count"] = len(df.get("datasets", []))
                                        df.pop("datasets", None)
                    route.fulfill(
                        status=resp.status,
                        headers=dict(resp.headers),
                        body=json.dumps(body),
                    )

                def dedupe_studies_detail(route):
                    resp = route.fetch()
                    body = json.loads(resp.text())
                    result = body.get("result")
                    if isinstance(result, dict):
                        result["coverage_pct"] = None
                        if result.get("gallery") and not result.get("figure_items"):
                            result["figure_items"] = result["gallery"]
                        result.pop("gallery", None)
                    route.fulfill(
                        status=resp.status,
                        headers=dict(resp.headers),
                        body=json.dumps(body),
                    )

                cpage.route("**/api/rpc/studies.list", dedupe_studies_list)
                cpage.route("**/api/rpc/studies.detail", dedupe_studies_detail)

                # 2a. Open directly on the data-only study -> defaults to Data tab
                cpage.goto(f"{base_url}/?tab=compute&study={data_only_sid}", wait_until="networkidle")
                cpage.locator(".wb-data-pane").wait_for(timeout=15000)
                data_tab_selected = (
                    cpage.locator('[role="tab"][data-subview="data"]').get_attribute("aria-selected") == "true"
                )
                open_studies_flyout(cpage)
                rail_text = cpage.locator(".wb-study-rail").inner_text()
                close_studies_flyout(cpage)
                check(
                    "data-only study defaults to Data tab and handles coverage_pct=null cleanly",
                    data_tab_selected and "0% converged" not in rail_text and "NaN" not in rail_text,
                    {"data_tab_selected": data_tab_selected, "rail_text": rail_text},
                )

                # Explicit click on Overview is honored
                cpage.get_by_role("tab", name="Overview").click()
                cpage.locator(".wb-overview-pane").wait_for(timeout=5000)
                overview_selected = (
                    cpage.get_by_role("tab", name="Overview").get_attribute("aria-selected")
                    == "true"
                )
                check(
                    "explicit click on Overview tab is honored on data-only study",
                    overview_selected,
                    {"overview_selected": overview_selected},
                )

                # Return to Data tab to inspect HDF5 datasets via floating Datasets flyout
                cpage.locator('[role="tab"][data-subview="data"]').click()
                open_datasets_flyout(cpage)
                cpage.locator(".wb-data-entry-btn").first.wait_for(timeout=10000)

                # 2b. Disjoint filter pills: file has 1 non-coord 1D, 0 2D, 2 3D arrays -> `2D` hidden!
                dim_group = cpage.get_by_role("group", name="Filter datasets by dimensionality")
                dim_texts = [t.replace("\n", " ").strip() for t in dim_group.locator("button").all_inner_texts()]
                has_2d_pill = dim_group.get_by_role("button", name="2D", exact=False).count() > 0
                has_3d_pill = dim_group.get_by_role("button", name="3D+", exact=False).count() > 0
                check(
                    "Data-only file with 0 2D arrays hides 2D pill and shows disjoint 1D/3D+ counts",
                    (not has_2d_pill)
                    and has_3d_pill
                    and any("1D" in t and "1" in t for t in dim_texts)
                    and any("3D+" in t and "2" in t for t in dim_texts),
                    {"dim_texts": dim_texts, "has_2d_pill": has_2d_pill},
                )

                # 2c. Smart 3D default slicing on `/branch_map_3d` (83 x 26 x 2) -> opens on 83 x 26 (`:, :, 0`)
                #     with formatted axis labels `ω_r (GHz)` (from `wr_grid_ghz`) and `n_g` (from `ng_grid`)
                cpage.locator(".wb-data-entry-btn", has_text="/branch_map_3d").click()
                cpage.locator('[data-testid="datasets-sidebar"]').wait_for(state="detached", timeout=4000)
                cpage.locator(".wb-data-stage .wb-hm-canvas").wait_for(timeout=10000)
                cpage.wait_for_timeout(250)
                slice_val = cpage.get_by_label("Array slice expression").input_value()
                health_text = cpage.locator(".wb-data-health-strip").inner_text()
                hm_stage_text = cpage.locator(".wb-hm-canvas-stage").inner_text()
                check(
                    "3D (83 x 26 x 2) defaults to 83 x 26 slice `:, :, 0` with formatted wr_grid_ghz axis",
                    slice_val == ":, :, 0"
                    and "83 × 26" in health_text
                    and "GHz" in hm_stage_text
                    and "Wr grid" not in hm_stage_text
                    and "wr_grid" not in hm_stage_text.lower(),
                    {
                        "slice": slice_val,
                        "health": health_text,
                        "hm_stage_text": hm_stage_text,
                    },
                )

                # 2d. Submitting `0, :, :` on `/branch_map_3d` pins axis 0 (`wr_grid_ghz`) and shows physical
                #     coordinate value next to slider index (`3.50 (0 / 82)`)
                slice_input = cpage.get_by_label("Array slice expression")
                slice_input.fill("0, :, :")
                cpage.get_by_role("button", name="Apply").click()
                cpage.locator(".wb-data-nd-slider").wait_for(timeout=10000)
                cpage.wait_for_timeout(350)
                slider_text_0 = cpage.locator(".wb-data-nd-slider").inner_text()
                check(
                    "pinned slider displays physical coordinate value next to index (3.50 (0 / 82))",
                    "3.50" in slider_text_0
                    and "(0 / 82)" in slider_text_0
                    and "GHz" in slider_text_0
                    and "Wr grid" not in slider_text_0,
                    {"slider_text": slider_text_0},
                )

                # Also check `/nbar_cube_3d` (83 x 41 x 26) default slider immediately shows physical ng value
                open_datasets_flyout(cpage)
                cpage.locator(".wb-data-entry-btn", has_text="/nbar_cube_3d").click()
                cpage.locator('[data-testid="datasets-sidebar"]').wait_for(state="detached", timeout=4000)
                cpage.locator(".wb-data-nd-slider").wait_for(timeout=10000)
                cpage.wait_for_timeout(350)
                cube_slice = cpage.get_by_label("Array slice expression").input_value()
                cube_slider = cpage.locator(".wb-data-nd-slider").inner_text()
                check(
                    "3D (83 x 41 x 26) defaults to `:, :, 0` with physical ng coordinate on slider",
                    cube_slice == ":, :, 0"
                    and "0.00" in cube_slider
                    and "(0 / 25)" in cube_slider,
                    {"cube_slice": cube_slice, "cube_slider": cube_slider},
                )

                # 2e. Near-constant 1D curve `/near_const_1d` ([3.39500, 3.39508] vs `nbar_grid`):
                #     - y-axis ticks widen precision so ticks are NEVER duplicated `3.395`
                #     - x-axis label formats `nbar_grid` cleanly (no raw `Nbar grid` / `nbar_grid`)
                open_datasets_flyout(cpage)
                cpage.locator(".wb-data-entry-btn", has_text="/near_const_1d").click()
                cpage.locator('[data-testid="datasets-sidebar"]').wait_for(state="detached", timeout=4000)
                cpage.locator(".wb-data-stage svg.wb-chart-svg").wait_for(timeout=10000)
                cpage.wait_for_timeout(250)
                y_ticks = [
                    t.strip()
                    for t in cpage.locator(
                        '.wb-data-stage svg.wb-chart-svg text.wb-chart-tick[text-anchor="end"]'
                    ).all_text_contents()
                ]
                x_label_text = cpage.locator(".wb-data-stage .wb-chart-xlabel").inner_text()
                x_label_katex = cpage.locator(".wb-data-stage .wb-chart-xlabel .katex").count()
                check(
                    "near-constant 1D y-ticks widen precision (all distinct, >=5 decimals) and nbar_grid formats cleanly",
                    len(y_ticks) >= 3
                    and len(set(y_ticks)) == len(y_ticks)
                    and any("3.3950" in t for t in y_ticks)
                    and x_label_katex >= 1
                    and "Nbar" not in x_label_text
                    and "grid" not in x_label_text.lower(),
                    {
                        "y_ticks": y_ticks,
                        "x_label_text": x_label_text,
                        "x_label_katex": x_label_katex,
                    },
                )

                # 2f. Switch to Figure Study -> defaults to Overview, renders deduplicated `figure_items`
                #     (without `gallery`), and Data tab shows exact disjoint `1D 1 | 2D 1 | 3D+ 1`
                select_study(cpage, fig_sid)
                cpage.locator(".wb-gallery-grid img").wait_for(timeout=10000)
                fig_overview_selected = (
                    cpage.get_by_role("tab", name="Overview").get_attribute("aria-selected")
                    == "true"
                )
                fig_img_loaded = cpage.locator(".wb-gallery-grid img").first.evaluate(
                    "(img) => img.complete && img.naturalWidth > 0"
                )
                check(
                    "figure-bearing study defaults to Overview and renders deduplicated figure_items without gallery",
                    fig_overview_selected and bool(fig_img_loaded),
                    {
                        "fig_overview_selected": fig_overview_selected,
                        "fig_img_loaded": fig_img_loaded,
                    },
                )

                cpage.locator('[role="tab"][data-subview="data"]').click()
                open_datasets_flyout(cpage)
                mixed_dim_group = cpage.get_by_role("group", name="Filter datasets by dimensionality")
                mixed_dim_group.wait_for(timeout=10000)
                mixed_dims = [
                    t.replace("\n", " ").strip()
                    for t in mixed_dim_group.locator("button").all_inner_texts()
                ]
                check(
                    "mixed-dim HDF5 file shows exact disjoint 1D=1, 2D=1, 3D+=1 filter pills",
                    any("1D" in t and "1" in t for t in mixed_dims)
                    and any("2D" in t and "1" in t for t in mixed_dims)
                    and any("3D+" in t and "1" in t for t in mixed_dims),
                    {"mixed_dims": mixed_dims},
                )

                cpage.close()
                emit("browser", version=browser.version)
                browser.close()

    passed = sum(1 for c in checks if c)
    emit("summary", passed=passed, total=len(checks))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(run())
