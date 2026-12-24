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
from browser_data_helpers import CHROME, assert_worktree_source, emit, rpc, serve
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

            # Fix #5b: Narrow viewport Legend single-row & clear of MiniMap
            legend = page.locator('[data-testid="map-legend"]')
            if legend.count() == 0:
                legend_btn = page.get_by_role("button", name="Legend", exact=True)
                if legend_btn.count() > 0:
                    legend_btn.click()
                    page.wait_for_timeout(200)
            minimap = page.locator(".wb-minimap")
            if legend.count() > 0 and minimap.count() > 0:
                lbox = legend.bounding_box()
                mbox = minimap.bounding_box()
                check(
                    "narrow legend compact single-row clear of minimap",
                    lbox is not None
                    and mbox is not None
                    and lbox["height"] <= 42
                    and (lbox["x"] + lbox["width"]) <= mbox["x"] - 4,
                    {"legend": lbox, "minimap": mbox},
                )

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

            # ---- Test 2: Compute Matrix (HDF5 restore, transpose fix, NaN splitting, ref-line, failed collapse, running badge) ----
            page = browser.new_page(viewport={"width": 1100, "height": 900})
            page.set_default_timeout(5000)
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("tab", name="Compute Matrix").click()
            page.wait_for_selector(f'[data-study-id="{win_sid}"]')

            # Fix #3b: Left study card shows explicit "Running" badge even when pct=42
            fl_card = page.locator(f'[data-study-id="{fl_sid}"]')
            fl_card_text = fl_card.inner_text()
            check(
                "running study card shows explicit Running pill alongside pct",
                "Running" in fl_card_text and "42%" in fl_card_text,
                fl_card_text,
            )

            # Click 2D Operating Window study
            page.locator(f'[data-study-id="{win_sid}"]').click()
            page.wait_for_selector(".wb-subtabs")

            # Fix #5c: .wb-subtabs stays on a single row
            subtabs_box = page.locator(".wb-subtabs").bounding_box()
            check(
                "compute subtabs single row",
                subtabs_box is not None and subtabs_box["height"] <= 42,
                subtabs_box,
            )

            # Fix #3d: Overview defaults to Figures with Figures | Interactive Views toggle
            overview_switcher = page.get_by_role("group", name="Overview display")
            check(
                "overview defaults to curated Figures before Interactive Views",
                overview_switcher.is_visible()
                and page.locator(".wb-gallery-grid").is_visible()
                and page.locator(".wb-overview-views").count() == 0,
                {
                    "switcher": overview_switcher.is_visible(),
                    "gallery": page.locator(".wb-gallery-grid").is_visible(),
                    "views_count": page.locator(".wb-overview-views").count(),
                },
            )

            # Fix #3a: 2D Heatmap tab IS visible despite varying numerical parameter M_steps in {64, 80}
            hm_tab = page.get_by_role("tab", name="2D Heatmap")
            check("2D Heatmap tab visible on numerical-varying HDF5 study", hm_tab.is_visible(), hm_tab.inner_text() if hm_tab.count() else None)

            # Fix #3a: Explore tab offers HDF5 Arrays | Run Sweep toggle and defaults to HDF5 Arrays
            page.get_by_role("tab", name="Explore").click()
            src_group = page.get_by_role("group", name="Explore data source")
            h5_btn = src_group.get_by_role("button", name="HDF5 Arrays", exact=False)
            check(
                "Explore defaults to HDF5 Arrays with Run Sweep toggle",
                src_group.is_visible() and h5_btn.get_attribute("aria-pressed") == "true",
                src_group.inner_text() if src_group.count() else None,
            )

            # Fix #2a: Transposed HDF5 heatmap (57x96 -> 96x57) aligns X=[5.8..8.6] & Y=[0..95] + mismatch warns
            page.get_by_role("tab", name="Custom Views").click()
            trans_card = page.locator('[data-view-id="transposed-heatmap"]')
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

            mismatch_card = page.locator('[data-view-id="mismatched-heatmap"]')
            mismatch_alert = mismatch_card.locator('[role="alert"]').inner_text()
            check(
                "mismatched heatmap surfaces explicit axis warning",
                "Axis coordinate mismatch" in mismatch_alert and "wrong_len" in mismatch_alert,
                mismatch_alert,
            )

            # Switch to Floquet Benchmark study
            page.locator(f'[data-study-id="{fl_sid}"]').click()
            page.get_by_role("tab", name="Compare & Diff").click()
            page.wait_for_selector(".wb-diff-table")

            # Fix #3c: Running run renders "Running" (NOT "Unverified") & failed attempts collapsed behind toggle
            table_text = page.locator(".wb-diff-table").inner_text()
            toggle_btn = page.get_by_role("button", name="Show 2 failed attempts")
            check(
                "run table renders Running & collapses 2 failed attempts",
                "Running" in table_text
                and "Unverified" not in table_text
                and "fl-fail-1" not in table_text
                and toggle_btn.is_visible(),
                {"table": table_text, "toggle": toggle_btn.is_visible()},
            )
            toggle_btn.click()
            expanded_text = page.locator(".wb-diff-table").inner_text()
            check(
                "expanding failed attempts reveals crashed runs",
                "fl-fail-1" in expanded_text and "fl-fail-2" in expanded_text,
                expanded_text,
            )

            # Fix #2b: NaN-gapped 1D curve splits SVG path into 2 disconnected M segments + isolated dot
            page.get_by_role("tab", name="Custom Views").click()
            nan_card = page.locator('[data-view-id="nan-gapped-curve"]')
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
            ref_card = page.locator('[data-view-id="right-edge-refline"]')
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
