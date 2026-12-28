"""Browser regression tests for Trial 4 workbench UI fixes.

Run with: uv run python tests/browser_trial4_regressions.py (Chrome or Playwright Chromium required).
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
    emit,
    open_datasets_flyout,
    open_studies_flyout,
    rpc,
    select_study,
    serve,
)
from lemmata_core import (
    ClaimKind,
    ClaimNode,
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


def build_trial4_fixture(ws: Path) -> dict[str, str]:
    runs_dir = ws / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    # 1x1 valid PNG figure so Overview & Plots has both curated PNGs and interactive HDF5 views.
    png_bytes = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c6360f8cf0000000501015b7528b70000000049454e44ae426082"
    )
    fig_path = runs_dir / "fig_operating_window.png"
    fig_path.write_bytes(png_bytes)

    # HDF5 file reproducing:
    # - 2D array stored as (57, 96) = (fr_GHz, nbar_pois) while view specifies x_dataset=fr_GHz, y_dataset=nbar_pois
    # - 1D NaN-gapped series (disjoint ionization islands)
    # - 1D right-edge reference-line series
    h5_rel = "runs/trial4_fixture.h5"
    with h5py.File(ws / h5_rel, "w") as h5:
        fr = np.linspace(5.8, 8.6, 57)
        nbar = np.arange(96, dtype=float)
        grid = np.zeros((57, 96), dtype=float)
        for i in range(57):
            grid[i, :] = -6.0 + 6.0 * (i / 56.0) * (nbar / 95.0)
        h5.create_dataset("/above_qubit/fr_GHz", data=fr)
        h5.create_dataset("/grids/nbar_pois", data=nbar)
        h5.create_dataset("/above_qubit/log10_p3_worst_2d", data=grid)
        h5.create_dataset("/above_qubit/n_safe", data=20.0 + 15.0 * np.sin(fr))
        h5.create_dataset("/grids/wrong_len", data=np.linspace(0.0, 1.0, 13))

        ng = np.linspace(0.0, 0.5, 41)
        n_ion_0 = np.full(41, np.nan, dtype=float)
        n_ion_0[2:7] = np.array([45.0, 42.0, 46.0, 48.0, 50.0])
        n_ion_0[18] = 32.0  # isolated single finite point flanked by NaNs
        n_ion_0[28:35] = np.array([25.0, 22.0, 20.0, 24.0, 28.0, 30.0, 35.0])
        h5.create_dataset("/grids/ng_sweep", data=ng)
        h5.create_dataset("/ng_sweep/n_ion_0", data=n_ion_0)

        nbar_fine = np.linspace(0.0, 140.0, 71)
        nt0 = 0.01 * nbar_fine
        h5.create_dataset("/grids/nbar_fine", data=nbar_fine)
        h5.create_dataset("/bench/nt0", data=nt0)

    store = LemmataRunStore(ws)
    ok_check = [ToleranceCheck(name="cutoff", value=1e-10, tolerance=1e-8, status="pass")]

    # Study A: 2D Operating Window with varying numerical parameter M_steps in {64, 80} + HDF5 + PNG
    for rid, m_steps in (("op-r1", 64), ("op-r2", 80)):
        store.log_run(
            RunCard(
                run_id=rid,
                name=f"window-M{m_steps}",
                tags=["study:2D Operating Window"],
                status=RunStatus.SUCCESS,
                overall_health="pass",
                parameters=ParameterSplit(physical={"f_q_GHz": 5.3}, numerical={"M_steps": m_steps}),
                observables={"n_safe": 23.0 + (m_steps - 64) / 16.0},
                observable_labels={"n_safe": "All-n_g safe ceiling n_ion^(0)"},
                primary_observable="n_safe",
                health_checks=ok_check,
                figures=["runs/fig_operating_window.png"],
                data_files=[h5_rel],
            )
        )

    # Study B: Floquet Benchmark with 2 failed empty-observable attempts + 1 passing run + 1 running run
    for rid in ("fl-fail-1", "fl-fail-2"):
        store.log_run(
            RunCard(
                run_id=rid,
                name=f"{rid}-crash",
                tags=["study:Floquet Benchmark"],
                status=RunStatus.FAILED,
                overall_health="fail",
                parameters=ParameterSplit(physical={"f_d_GHz": 7.5}, numerical={"M_steps": 64}),
                observables={},
                health_checks=[],
            )
        )
    store.log_run(
        RunCard(
            run_id="fl-pass",
            name="floquet-7p5-pass",
            tags=["study:Floquet Benchmark"],
            status=RunStatus.SUCCESS,
            overall_health="pass",
            parameters=ParameterSplit(physical={"f_d_GHz": 7.5}, numerical={"M_steps": 80}),
            observables={"n_ion": 46.0},
            observable_labels={"n_ion": "|0> branch ionization n_ion^(0) at n_g=0.30"},
            primary_observable="n_ion",
            health_checks=ok_check,
            data_files=[h5_rel],
        )
    )
    store.log_run(
        RunCard(
            run_id="fl-running",
            name="floquet-7p5-live",
            tags=["study:Floquet Benchmark"],
            status=RunStatus.RUNNING,
            overall_health="unverified",
            parameters=ParameterSplit(physical={"f_d_GHz": 7.5}, numerical={"M_steps": 128}),
            observables={},
            health_checks=[],
        )
    )
    prog_dir = ws / ".research" / "progress"
    prog_dir.mkdir(parents=True, exist_ok=True)
    (prog_dir / "fl-running.json").write_text(
        json.dumps(
            {
                "run_id": "fl-running",
                "state": "running",
                "completed": 21,
                "total": 50,
                "pct": 42.0,
                "stage": "Sweeping n_g grid",
                "elapsed_seconds": 37.0,
            }
        ),
        encoding="utf-8",
    )

    # Knowledge Graph with parented intra-cluster nodes & edges in one section
    eng = KnowledgeGraphEngine(ws)
    for cid, title, status in (
        ("C-01", "Cosine Hamiltonian with Delta^2/(4 g^2) and |chi|", EpistemicStatus.VERIFIED),
        ("C-02", "Ionization threshold n_ion^(0) and n_ion_worst ceiling", EpistemicStatus.PROPOSED),
        ("C-03", "Leakage map P_>=3 across detuning Delta", EpistemicStatus.PROPOSED),
    ):
        eng.upsert_node(
            ClaimNode(
                id=cid,
                kind=ClaimKind.NUMERIC if cid != "C-01" else ClaimKind.ASSUMPTION,
                status=status,
                title=title,
                topic="Readout Stability",
                cluster="Readout Stability",
            ),
            actor="agent",
        )
    eng.add_edge(KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.DEPENDS_ON), actor="agent")
    eng.add_edge(KnowledgeEdge(source="C-03", target="C-02", kind=EdgeKind.DEPENDS_ON), actor="agent")

    return {"h5_rel": h5_rel}


with TemporaryDirectory(prefix="lemmata-trial4-ui-") as tmp:
    ws = Path(tmp)
    meta = build_trial4_fixture(ws)
    h5_rel = meta["h5_rel"]

    with serve(ws) as base:
        studies = {s["title"]: s for s in rpc(base, "studies.list")["studies"]}
        win_sid = studies["2D Operating Window"]["study_id"]
        fl_sid = studies["Floquet Benchmark"]["study_id"]

        # Save Trial 4 custom HDF5 views: transposed heatmap, mismatched heatmap, NaN-gapped 1D, right-edge ref line
        rpc(
            base,
            "studies.save_view",
            view={
                "id": "transposed-heatmap",
                "study_match": win_sid,
                "title": "Transposed MIST Heatmap",
                "kind": "heatmap",
                "data_source": {
                    "path": h5_rel,
                    "dataset": "/above_qubit/log10_p3_worst_2d",
                    "x_dataset": "/above_qubit/fr_GHz",
                    "y_dataset": "/grids/nbar_pois",
                    "selection": ":",
                },
                "x_label": "Resonator frequency f_r (GHz)",
                "y_label": "Readout photon number n_bar",
                "z_label": "log10(max P_>=3)",
            },
        )
        rpc(
            base,
            "studies.save_view",
            view={
                "id": "mismatched-heatmap",
                "study_match": win_sid,
                "title": "Mismatched Axis Heatmap",
                "kind": "heatmap",
                "data_source": {
                    "path": h5_rel,
                    "dataset": "/above_qubit/log10_p3_worst_2d",
                    "x_dataset": "/grids/wrong_len",
                    "y_dataset": "/grids/nbar_pois",
                    "selection": ":",
                },
                "x_label": "Bad X",
                "y_label": "Readout photon number n_bar",
            },
        )
        rpc(
            base,
            "studies.save_view",
            view={
                "id": "nan-gapped-curve",
                "study_match": fl_sid,
                "title": "Offset-Charge Ionization",
                "kind": "comparison",
                "series_sources": [
                    {
                        "path": h5_rel,
                        "dataset": "/ng_sweep/n_ion_0",
                        "x_dataset": "/grids/ng_sweep",
                        "selection": ":",
                        "label": "|0> branch ionization n_ion^(0)",
                        "mode": "line",
                    }
                ],
                "x_label": "Offset charge n_g",
                "y_label": "Threshold n_bar",
            },
        )
        rpc(
            base,
            "studies.save_view",
            view={
                "id": "right-edge-refline",
                "study_match": fl_sid,
                "title": "Right-Edge Refline Check",
                "kind": "comparison",
                "series_sources": [
                    {
                        "path": h5_rel,
                        "dataset": "/bench/nt0",
                        "x_dataset": "/grids/nbar_fine",
                        "selection": ":",
                        "label": "Dispersive dressing limit (N_t^(0)=0.15)",
                        "mode": "line",
                    }
                ],
                "reference_lines": [
                    {
                        "axis": "x",
                        "value": 120.589,
                        "label": "Textbook n_crit = 120.6",
                        "style": "dashed",
                    }
                ],
                "x_label": "Readout photon number n_bar",
                "y_label": "Cycle-averaged level N_t",
            },
        )

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME, headless=True)

            # ---- Test 1: Knowledge Map Meso edges, live running badge + progress, MathText, narrow layout ----
            page = browser.new_page(viewport={"width": 740, "height": 780})
            page.set_default_timeout(5000)

            def inject_live_activity(route):
                resp = route.fetch()
                body = resp.json()
                body["result"]["active_work"] = [
                    {
                        "id": "run:fl-running",
                        "kind": "compute",
                        "role": "sweep",
                        "state": "running",
                        "claim_ids": ["C-02"],
                        "title": "Floquet sweep",
                        "source": "local_run",
                        "study_id": fl_sid,
                        "progress": {
                            "pct": 42.0,
                            "current": 21,
                            "total": 50,
                            "stage": "Sweeping n_g",
                            "elapsed_s": 37.0,
                        },
                    },
                    {
                        "id": "sess:no-prog",
                        "kind": "agent",
                        "role": "explore",
                        "state": "running",
                        "claim_ids": ["C-03"],
                        "title": "Agent session",
                        "source": "acpira",
                    },
                ]
                route.fulfill(response=resp, json=body)

            page.route("**/api/rpc/kg.graph", inject_live_activity)
            page.goto(base, wait_until="domcontentloaded")
            page.wait_for_selector('[data-claim-id="C-02"]')
            page.wait_for_timeout(350)

            # Fix #4a: Meso-view intra-cluster edges render immediately without Macro -> Meso zoom
            edge_paths = page.locator(".react-flow__edge-path").count()
            check("meso edges drawn immediately", edge_paths >= 2, edge_paths)

            # Fix #4b: Running claim card with progress shows blue Running pill + % + progressbar + stage
            c02_card = page.locator('[data-claim-id="C-02"]')
            c02_text = c02_card.inner_text()
            c02_live = c02_card.get_attribute("data-live-state")
            c02_pbar = c02_card.locator('[role="progressbar"]').count()
            check(
                "knowledge map running card with progress",
                c02_live == "running" and "Running" in c02_text and "42%" in c02_text and c02_pbar == 1,
                {"live": c02_live, "text": c02_text, "pbar": c02_pbar},
            )

            # Fix #4b (absent progress): Running claim card WITHOUT progress still shows prominent Running pill
            c03_card = page.locator('[data-claim-id="C-03"]')
            c03_text = c03_card.inner_text()
            check(
                "knowledge map running card without progress",
                c03_card.get_attribute("data-live-state") == "running" and "Running" in c03_text,
                c03_text,
            )

            # Fix #5a: MathText renders superscripts, multi-segment subscripts, |chi|, P_>=3, Delta
            c01_katex = page.locator('[data-claim-id="C-01"] .katex').count()
            c02_katex = page.locator('[data-claim-id="C-02"] .katex').count()
            c03_katex = page.locator('[data-claim-id="C-03"] .katex').count()
            check(
                "mathtext renders superscripts/multisub/greek on cards",
                c01_katex >= 2 and c02_katex >= 2 and c03_katex >= 2
                and "^(0)" not in c02_text
                and "P_>=3" not in c03_text
                and "|chi|" not in page.locator('[data-claim-id="C-01"]').inner_text(),
                {"c01_katex": c01_katex, "c02_katex": c02_katex, "c03_katex": c03_katex},
            )

            # Single-cluster graph omits TopicContainerNode outer frame and Macro mode, keeping Auto | Meso | Micro
            check(
                "single-cluster omits outer container frame and Macro mode",
                page.locator(".wb-topic-container").count() == 0
                and page.locator('[data-zoom-action="macro"]').count() == 0
                and page.locator('button[data-detail-mode="auto"]').is_visible()
                and page.locator('[data-zoom-action="meso"]').is_visible()
                and page.locator('[data-zoom-action="micro"]').is_visible(),
                {
                    "containers": page.locator(".wb-topic-container").count(),
                    "macro_btn": page.locator('[data-zoom-action="macro"]').count(),
                },
            )

            # Fix #5b: Legend behind ? popover (closed by default) & Minimap hidden (<15 nodes)
            legend = page.locator('[data-testid="map-legend"]')
            check(
                "legend closed by default and minimap hidden under 15 nodes",
                legend.count() == 0
                and page.locator(".wb-minimap").count() == 0
                and page.get_by_role("button", name="Minimap", exact=True).count() == 0,
                {
                    "legend": legend.count(),
                    "minimap": page.locator(".wb-minimap").count(),
                },
            )
            page.get_by_role("button", name="Map legend").click()
            page.wait_for_timeout(200)
            lbox = legend.bounding_box()
            check(
                "narrow legend popover opens cleanly within viewport",
                lbox is not None
                and lbox["x"] >= 0
                and (lbox["x"] + lbox["width"]) <= 740,
                lbox,
            )
            page.get_by_role("button", name="Hide legend").click()
            page.wait_for_timeout(200)

            # Fix #5b: Changes popover compact on narrow pane (does not blanket >50% width)
            changes_btn = page.get_by_role("button", name="Changes", exact=False).first
            if changes_btn.count() > 0:
                changes_btn.click()
                page.wait_for_timeout(200)
                pop = page.locator(".wb-popover-changes")
                if pop.count() > 0:
                    pbox = pop.bounding_box()
                    check(
                        "narrow changes popover bounded width",
                        pbox is not None and pbox["width"] <= 350,
                        pbox,
                    )

            page.close()

            # ---- Test 2: Compute Matrix (simplified tabs, Data browser, transpose fix, NaN splitting, ref-line, failed collapse) ----
            page = browser.new_page(viewport={"width": 1100, "height": 900})
            page.set_default_timeout(5000)
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("tab", name="Compute & Data").click()
            open_studies_flyout(page)
            page.wait_for_selector(f'[data-study-id="{win_sid}"]')

            # Item 2.3: Running study card shows live ring + progress bar + pct WITHOUT redundant Running pill;
            # idle study card has NO progressbar and NO .wb-study-headline pill.
            fl_card = page.locator(f'[data-study-id="{fl_sid}"]')
            win_card = page.locator(f'[data-study-id="{win_sid}"]')
            fl_card_text = fl_card.inner_text()
            check(
                "running study card shows live ring, progress bar, and pct without Running pill",
                fl_card.locator(".wb-live-ring-running").count() == 1
                and fl_card.locator('[role="progressbar"]').count() == 1
                and "42%" in fl_card_text
                and "Running" not in fl_card_text
                and win_card.locator('[role="progressbar"]').count() == 0
                and page.locator(".wb-study-headline").count() == 0,
                {"fl_text": fl_card_text, "win_pbar": win_card.locator('[role="progressbar"]').count()},
            )

            # Click 2D Operating Window study
            win_card.click()
            page.locator('[data-testid="studies-sidebar"]').wait_for(state="detached", timeout=4000)
            page.wait_for_selector(".wb-subtabs")

            # Fix #5c: .wb-subtabs stays on a single row & exposes strictly Overview / Data / Runs (<3 runs -> no Sweep)
            subtabs_box = page.locator(".wb-subtabs").bounding_box()
            win_tabs = [
                " ".join(t.split()).split()[0]
                for t in page.locator(".wb-subtabs [role='tab']").all_inner_texts()
            ]
            check(
                "compute subtabs single row with simplified 3-tab contract",
                subtabs_box is not None
                and subtabs_box["height"] <= 42
                and win_tabs == ["Overview", "Data", "Runs"]
                and page.locator(".wb-overview-hdf5-hint").count() == 0,
                {"box": subtabs_box, "tabs": win_tabs},
            )

            # Item 1.2: Overview stacks Figures first, then Pinned Views below (no nested switcher, no Custom Views tab)
            gallery_box = page.locator(".wb-gallery-grid").bounding_box()
            views_box = page.locator(".wb-overview-views").bounding_box()
            check(
                "overview stacks curated Figures above Pinned Views without nested switcher",
                page.get_by_role("group", name="Overview display").count() == 0
                and page.get_by_role("tab", name="Custom Views").count() == 0
                and gallery_box is not None
                and views_box is not None
                and gallery_box["y"] < views_box["y"],
                {"gallery": gallery_box, "views": views_box},
            )

            # Fix #2a: Transposed HDF5 heatmap (57x96 -> 96x57) aligns X=[5.8..8.6] & Y=[0..95] + mismatch warns (in Overview Pinned Views)
            trans_card = page.locator('.wb-overview-views [data-view-id="transposed-heatmap"]')
            trans_card.locator(".wb-hm-canvas").wait_for()
            x_ticks = trans_card.locator(".wb-hm-canvas-ticks").inner_text()
            y_ticks = trans_card.locator(".wb-hm-canvas-yticks").inner_text()
            readout = trans_card.locator(".wb-hm-canvas-readout").inner_text()
            clip_btn = trans_card.get_by_role("button", name="Clip 2–98%")
            check(
                "transposed heatmap fixed (X=5.8..8.6 GHz, Y=0..95, 96x57)",
                "5.8" in x_ticks
                and "8.6" in x_ticks
                and "95" in y_ticks
                and "96 × 57" in readout
                and clip_btn.is_visible(),
                {"x_ticks": x_ticks, "y_ticks": y_ticks, "readout": readout},
            )

            mismatch_card = page.locator('.wb-overview-views [data-view-id="mismatched-heatmap"]')
            mismatch_alert = mismatch_card.locator('[role="alert"]').inner_text()
            check(
                "mismatched heatmap surfaces explicit axis warning",
                "Axis coordinate mismatch" in mismatch_alert and "wrong_len" in mismatch_alert,
                mismatch_alert,
            )

            # Item 2.1 & 2.7: Data tab has All|1D|2D|N-D filter pills (in floating Datasets flyout),
            # Open in H5Web, Pin to Overview, single-line health strip, and hides Slice input on 1D arrays.
            page.locator('[role="tab"][data-subview="data"]').click()
            open_datasets_flyout(page)
            dim_group = page.get_by_role("group", name="Filter datasets by dimensionality")
            dim_group.wait_for()
            h5_btn = page.get_by_role("button", name="Open in H5Web")
            pin_btn = page.get_by_role("button", name="Pin to Overview")
            dim_group.get_by_role("button", name="1D", exact=False).click()
            page.locator(".wb-data-entry-btn", has_text="/above_qubit/n_safe").click()
            page.locator('[data-testid="datasets-sidebar"]').wait_for(state="detached", timeout=4000)
            page.wait_for_selector(".wb-data-health-strip")
            slice_1d_count = page.get_by_label("Array slice expression").count()
            open_datasets_flyout(page)
            dim_group = page.get_by_role("group", name="Filter datasets by dimensionality")
            dim_group.get_by_role("button", name="2D", exact=False).click()
            page.locator(".wb-data-entry-btn", has_text="/above_qubit/log10_p3_worst_2d").click()
            page.locator('[data-testid="datasets-sidebar"]').wait_for(state="detached", timeout=4000)
            page.locator(".wb-data-stage .wb-hm-canvas").wait_for()
            slice_2d_visible = page.get_by_label("Array slice expression").is_visible()
            check(
                "Data tab provides dim filters, H5Web/Pin actions, and hides Slice input on 1D arrays",
                h5_btn.is_visible()
                and pin_btn.is_visible()
                and slice_1d_count == 0
                and slice_2d_visible,
                {
                    "h5_btn": h5_btn.is_visible(),
                    "pin_btn": pin_btn.is_visible(),
                    "slice_1d_count": slice_1d_count,
                    "slice_2d_visible": slice_2d_visible,
                },
            )

            # Switch to Floquet Benchmark study
            select_study(page, fl_sid)
            page.get_by_role("tab", name="Runs").click()
            page.wait_for_selector(".wb-diff-table")

            # Fix #3c: Running run renders "Running" (NOT "Unverified") & failed attempts collapsed behind toggle;
            # Item 2.7: Run Table filters hidden when runs <= 5.
            table_text = page.locator(".wb-diff-table").inner_text()
            toggle_btn = page.get_by_role("button", name="Show 2 failed attempts")
            check(
                "run table renders Running, collapses 2 failed attempts, and hides filters (<=5 runs)",
                "Running" in table_text
                and "Unverified" not in table_text
                and "fl-fail-1" not in table_text
                and toggle_btn.is_visible()
                and page.get_by_label("Filter runs").count() == 0,
                {"table": table_text, "toggle": toggle_btn.is_visible()},
            )
            toggle_btn.click()
            expanded_text = page.locator(".wb-diff-table").inner_text()
            check(
                "expanding failed attempts reveals crashed runs",
                "fl-fail-1" in expanded_text and "fl-fail-2" in expanded_text,
                expanded_text,
            )

            # Fix #2b: NaN-gapped 1D curve splits SVG path into 2 disconnected M segments + isolated dot (in Overview Pinned Views)
            page.get_by_role("tab", name="Overview").click()
            nan_card = page.locator('.wb-overview-views [data-view-id="nan-gapped-curve"]')
            nan_card.locator("svg.wb-chart-svg path").first.wait_for()
            path_d = nan_card.locator("svg.wb-chart-svg path").first.get_attribute("d") or ""
            m_count = path_d.count("M")
            isolated_dots = nan_card.locator("svg.wb-chart-svg circle[fill]:not([fill='transparent'])").count()
            check(
                "NaN-gapped curve splits path into disconnected segments + renders isolated dot",
                m_count == 2 and isolated_dots >= 1,
                {"m_count": m_count, "isolated_dots": isolated_dots, "d_head": path_d[:120]},
            )

            # Fix #2c: Right-edge vertical reference line label uses text-anchor="end"
            ref_card = page.locator('.wb-overview-views [data-view-id="right-edge-refline"]')
            ref_lbl = ref_card.locator("svg.wb-chart-svg text.wb-chart-reflabel").first
            ref_lbl.wait_for()
            anchor = ref_lbl.get_attribute("text-anchor")
            check(
                "right-edge vertical ref line label right-aligned",
                anchor == "end",
                {"anchor": anchor, "text": ref_lbl.text_content()},
            )

            emit("browser", version=browser.version)
            browser.close()

emit("summary", failed=checks.count(False), total=len(checks))
sys.exit(0 if all(checks) else 1)
