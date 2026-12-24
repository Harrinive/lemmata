"""Browser regression tests for Trial 5 workbench UI fixes.

Run with: uv run python tests/browser_trial5_regressions.py (Chrome or Playwright Chromium required).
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
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    ParameterSplit,
    RegimeCoverage,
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


def build_trial5_fixture(ws: Path) -> dict[str, str]:
    runs_dir = ws / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    png_bytes = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c6360f8cf0000000501015b7528b70000000049454e44ae426082"
    )
    long_fig_rel = (
        "runs/fig_very_long_superconducting_resonator_readout_operating_window_sweep_v2.png"
    )
    (ws / long_fig_rel).write_bytes(png_bytes)

    h5_rel = "runs/trial5_fixture.h5"
    with h5py.File(ws / h5_rel, "w") as h5:
        fr = np.linspace(5.8, 8.6, 57)
        nbar = np.arange(96, dtype=float)
        grid = np.zeros((57, 96), dtype=float)
        for i in range(57):
            grid[i, :] = -6.0 + 6.0 * (i / 56.0) * (nbar / 95.0)
        h5.create_dataset("/above_qubit/fr_GHz", data=fr)
        h5.create_dataset("/grids/nbar_pois", data=nbar)
        h5.create_dataset("/above_qubit/log10_p3_worst_2d", data=grid)

    store = LemmataRunStore(ws)
    ok_check = [ToleranceCheck(name="cutoff", value=1e-10, tolerance=1e-8, status="pass")]
    full_cov = RegimeCoverage(total_points=10, converged_points=10, failed_points=0, oom_points=0)

    # Study 1: Idle Degenerate 2x2 numerical-param study + rich HDF5 2D array + long figure name
    # Also carries lowercase SI unit observable keys (`disp_ek_mhz`, `f_q_ghz`)
    store.log_run(
        RunCard(
            run_id="deg-r1",
            name="deg-M64-N10",
            tags=["study:Degenerate Grid Study"],
            status=RunStatus.SUCCESS,
            overall_health="pass",
            started_at="2026-12-24T10:00:00Z",
            parameters=ParameterSplit(
                physical={"f_q_ghz": 5.3},
                numerical={"M_steps": 64, "N_cut": 10},
            ),
            observables={"disp_ek_mhz": -2.45},
            primary_observable="disp_ek_mhz",
            health_checks=ok_check,
            coverage=full_cov,
            figures=[long_fig_rel],
            data_files=[h5_rel],
        )
    )
    store.log_run(
        RunCard(
            run_id="deg-r2",
            name="deg-M80-N12",
            tags=["study:Degenerate Grid Study"],
            status=RunStatus.SUCCESS,
            overall_health="pass",
            started_at="2026-12-24T10:01:00Z",
            parameters=ParameterSplit(
                physical={"f_q_ghz": 5.3},
                numerical={"M_steps": 80, "N_cut": 12},
            ),
            observables={"disp_ek_mhz": -2.44},
            primary_observable="disp_ek_mhz",
            health_checks=ok_check,
            coverage=full_cov,
            data_files=[h5_rel],
        )
    )

    # Study 2: Superseded Failed Study (2 failed attempts superseded by 1 later converged run)
    store.log_run(
        RunCard(
            run_id="sup-fail-1",
            name="sup-fail-1",
            tags=["study:Superseded Converged"],
            status=RunStatus.FAILED,
            overall_health="fail",
            started_at="2026-12-24T09:00:00Z",
            parameters=ParameterSplit(physical={"f_d_ghz": 7.5}, numerical={"M_steps": 64}),
            observables={},
            health_checks=[],
        )
    )
    store.log_run(
        RunCard(
            run_id="sup-fail-2",
            name="sup-fail-2",
            tags=["study:Superseded Converged"],
            status=RunStatus.FAILED,
            overall_health="fail",
            started_at="2026-12-24T09:05:00Z",
            parameters=ParameterSplit(physical={"f_d_ghz": 7.5}, numerical={"M_steps": 64}),
            observables={},
            health_checks=[],
        )
    )
    store.log_run(
        RunCard(
            run_id="sup-pass-1",
            name="sup-pass-1",
            tags=["study:Superseded Converged"],
            status=RunStatus.SUCCESS,
            overall_health="pass",
            started_at="2026-12-24T09:10:00Z",
            parameters=ParameterSplit(physical={"f_d_ghz": 7.5}, numerical={"M_steps": 80}),
            observables={"disp_ek_mhz": -1.85},
            primary_observable="disp_ek_mhz",
            health_checks=ok_check,
            coverage=full_cov,
        )
    )

    # Study 3: Live Polling Study (1 running run)
    store.log_run(
        RunCard(
            run_id="live-r1",
            name="live-sweep-run",
            tags=["study:Live Sweep Study"],
            status=RunStatus.RUNNING,
            overall_health="unverified",
            started_at="2026-12-24T11:00:00Z",
            parameters=ParameterSplit(physical={"f_d_ghz": 7.2}, numerical={"M_steps": 96}),
            observables={},
            health_checks=[],
        )
    )
    prog_dir = ws / ".research" / "progress"
    prog_dir.mkdir(parents=True, exist_ok=True)
    (prog_dir / "live-r1.json").write_text(
        json.dumps(
            {
                "run_id": "live-r1",
                "state": "running",
                "completed": 15,
                "total": 50,
                "pct": 30.0,
                "stage": "Initial pass",
                "elapsed_seconds": 12.0,
            }
        ),
        encoding="utf-8",
    )

    # Knowledge Graph:
    # Q-01 <-depends_on- C-02 <-depends_on- C-05, PLUS backward cycle edge C-05 --supports--> Q-01.
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            spine_order=1,
            title="Primary research question on dispersive ceiling",
            topic="Core Chain",
            cluster="Core Chain",
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-02",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            spine_order=2,
            title="Intermediate analytic bound",
            topic="Core Chain",
            cluster="Core Chain",
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-05",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            spine_order=5,
            title="Numerical verification answering Q-01",
            statement=(
                "- **Low-lying parameters ($n_g=0$):** *dispersive* shift comparing "
                "E_k^Kerr and E_k^cos with <N_t> and chi/2pi\n"
                "  - Nested sub-bullet with $E_J/E_C = 50$\n"
                "  - Second sub-bullet with *italic ($f_r$)*"
            ),
            topic="Core Chain",
            cluster="Core Chain",
        ),
        actor="agent",
    )
    eng.add_edge(KnowledgeEdge(source="C-02", target="Q-01", kind=EdgeKind.DEPENDS_ON), actor="agent")
    eng.add_edge(KnowledgeEdge(source="C-05", target="C-02", kind=EdgeKind.DEPENDS_ON), actor="agent")
    eng.add_edge(KnowledgeEdge(source="C-05", target="Q-01", kind=EdgeKind.SUPPORTS), actor="agent")

    return {"h5_rel": h5_rel}


with TemporaryDirectory(prefix="lemmata-trial5-ui-") as tmp:
    ws = Path(tmp)
    meta = build_trial5_fixture(ws)
    h5_rel = meta["h5_rel"]

    with serve(ws) as base:
        studies = {s["title"]: s for s in rpc(base, "studies.list")["studies"]}
        deg_sid = studies["Degenerate Grid Study"]["study_id"]
        sup_sid = studies["Superseded Converged"]["study_id"]
        live_sid = studies["Live Sweep Study"]["study_id"]

        # Save a 2D HDF5 view to test backend `slice.transposed === true` compatibility
        rpc(
            base,
            "studies.save_view",
            view={
                "id": "backend-transposed-hm",
                "study_match": deg_sid,
                "title": "Backend Pre-Transposed Heatmap",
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
            },
        )

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME, headless=True)

            # ---- Part 1: Knowledge Map layout non-inversion, Changes button, MathText, ClaimInspector ----
            page = browser.new_page(viewport={"width": 1280, "height": 860})
            page.set_default_timeout(6000)
            page.goto(base, wait_until="domcontentloaded")
            page.wait_for_selector('[data-claim-id="Q-01"]')
            page.wait_for_selector('[data-claim-id="C-05"]')
            page.wait_for_timeout(400)

            q01_box = page.locator('[data-claim-id="Q-01"]').bounding_box()
            c02_box = page.locator('[data-claim-id="C-02"]').bounding_box()
            c05_box = page.locator('[data-claim-id="C-05"]').bounding_box()
            check(
                "knowledge map keeps Q-01 left of C-02 and C-05 despite C-05 --supports--> Q-01",
                q01_box is not None
                and c02_box is not None
                and c05_box is not None
                and q01_box["x"] < c02_box["x"] < c05_box["x"],
                {"q01": q01_box, "c02": c02_box, "c05": c05_box},
            )

            edge_count = page.locator(".react-flow__edge-path").count()
            check(
                "knowledge map still renders all 3 edges including backward supports edge",
                edge_count >= 3,
                edge_count,
            )

            changes_btn = page.locator('[data-testid="changes-menu-btn"]')
            if changes_btn.count() > 0:
                changes_text = changes_btn.inner_text()
                check(
                    "Changes header button has no stray middot",
                    "·" not in changes_text,
                    changes_text,
                )

            # Open ClaimInspector on C-05 to verify MathText bold+math, *italic*, bare-math, nested bullets
            page.locator('[data-claim-id="C-05"]').click()
            stmt = page.locator('[data-testid="claim-inspector"] .wb-statement')
            stmt.wait_for()
            stmt_text = stmt.inner_text()
            strong_katex = stmt.locator("strong .katex").count()
            strong_text = stmt.locator("strong").first.inner_text() if stmt.locator("strong").count() else ""
            em_count = stmt.locator("em").count()
            em_katex = stmt.locator("em .katex").count()
            sublist_items = stmt.locator("ul.wb-statement-list ul.wb-statement-sublist > li").count()
            total_katex = stmt.locator(".katex").count()

            check(
                "MathText renders bold+math and italic+math without leaking ** or *",
                strong_katex >= 1
                and "Low-lying parameters" in strong_text
                and em_count >= 2
                and em_katex >= 1
                and "**" not in stmt_text
                and "*dispersive*" not in stmt_text
                and "*italic" not in stmt_text,
                {
                    "strong_katex": strong_katex,
                    "strong_text": strong_text,
                    "em_count": em_count,
                    "em_katex": em_katex,
                    "stmt_text": stmt_text,
                },
            )
            check(
                "MathText promotes E_k^Kerr, E_k^cos, <N_t>, and chi/2pi",
                total_katex >= 7
                and "^Kerr" not in stmt_text
                and "^cos" not in stmt_text
                and "<N_t>" not in stmt_text
                and "/2pi" not in stmt_text,
                {"total_katex": total_katex, "stmt_text": stmt_text},
            )
            check(
                "ClaimInspector preserves nested indented sub-bullets",
                sublist_items == 2,
                sublist_items,
            )

            page.close()

            # ---- Part 2: Compute Matrix (studies.progress polling, badges, 2D Heatmap, SI units, filename nowrap, backend transpose) ----
            page = browser.new_page(viewport={"width": 1160, "height": 900})
            page.set_default_timeout(6000)

            rpc_counts = {"studies.list": 0, "studies.detail": 0, "studies.progress": 0}
            progress_step = {"n": 0}
            live_finished = {"done": False}

            def handle_studies_list(route):
                rpc_counts["studies.list"] += 1
                resp = route.fetch()
                body = resp.json()
                # Inject a synthetic sanity-passed study (1 converged + 1 sanity-passed, overall_health=pass, unchecked=0)
                # AND reflect live_finished state when live sweep completes
                if live_finished["done"]:
                    for st in body["result"]["studies"]:
                        if st["study_id"] == live_sid:
                            st["running_count"] = 0
                            st["converged_count"] = 1
                            st["coverage_pct"] = 100.0
                            st["overall_health"] = "pass"
                            st["unchecked_count"] = 0
                            st["live_progress"] = None
                body["result"]["studies"].append(
                    {
                        "study_id": "study-sanity-mix",
                        "title": "Sanity Passed Mix",
                        "scientific_intent": "Mix of converged and sanity-checked runs",
                        "run_count": 2,
                        "planned_count": 0,
                        "running_count": 0,
                        "converged_count": 1,
                        "passed_count": 2,
                        "unchecked_count": 0,
                        "warned_count": 0,
                        "successful_count": 2,
                        "failed_count": 0,
                        "superseded_failed_count": 0,
                        "coverage_pct": 50.0,
                        "overall_health": "pass",
                        "live_progress": None,
                        "pinned": False,
                        "archived": False,
                        "headline_range": None,
                        "thumbnail_data_uri": None,
                    }
                )
                if "counts" in body["result"]:
                    body["result"]["counts"]["active"] = body["result"]["counts"].get("active", 0) + 1
                    body["result"]["counts"]["all"] = body["result"]["counts"].get("all", 0) + 1
                route.fulfill(response=resp, json=body)

            def handle_studies_detail(route):
                rpc_counts["studies.detail"] += 1
                route.continue_()

            def handle_studies_progress(route):
                rpc_counts["studies.progress"] += 1
                progress_step["n"] += 1
                n = progress_step["n"]
                still_running = n < 3
                if not still_running:
                    live_finished["done"] = True
                payload = {
                    "result": {
                        "studies": {
                            deg_sid: {
                                "run_count": 2,
                                "planned_count": 0,
                                "running_count": 0,
                                "live_progress": None,
                            },
                            sup_sid: {
                                "run_count": 3,
                                "planned_count": 0,
                                "running_count": 0,
                                "live_progress": None,
                            },
                            "study-sanity-mix": {
                                "run_count": 2,
                                "planned_count": 0,
                                "running_count": 0,
                                "live_progress": None,
                            },
                            live_sid: {
                                "run_count": 1,
                                "planned_count": 0,
                                "running_count": 1 if still_running else 0,
                                "live_progress": (
                                    {
                                        "state": "running",
                                        "completed": 15 + n * 10,
                                        "total": 50,
                                        "pct": 30.0 + n * 20.0,
                                        "stage": f"Poll tick {n}",
                                        "elapsed_seconds": 12.0 + n * 1.5,
                                    }
                                    if still_running
                                    else None
                                ),
                            },
                        },
                        "has_active_runs": still_running,
                    }
                }
                route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))

            def handle_data_slice(route):
                post = route.request.post_data_json or {}
                params = post.get("params", post)
                if params.get("dataset") == "/above_qubit/log10_p3_worst_2d" and params.get("x_dataset"):
                    # Simulate Editor A's backend pre-transposing (57, 96) -> (96, 57) with `transposed: true`
                    fr = np.linspace(5.8, 8.6, 57).tolist()
                    nbar = np.arange(96, dtype=float).tolist()
                    grid_96x57 = [
                        [-6.0 + 6.0 * (c / 56.0) * (r / 95.0) for c in range(57)]
                        for r in range(96)
                    ]
                    payload = {
                        "result": {
                            "file_path": h5_rel,
                            "dataset_path": "/above_qubit/log10_p3_worst_2d",
                            "format": "hdf5",
                            "selection": ":",
                            "shape": [57, 96],
                            "sliced_shape": [96, 57],
                            "dtype": "float64",
                            "is_complex": False,
                            "complex_mode": "magnitude",
                            "has_nan": False,
                            "has_inf": False,
                            "min_value": -6.0,
                            "max_value": 0.0,
                            "mean_value": -3.0,
                            "truncated": False,
                            "downsampled": False,
                            "view_kind": "2d",
                            "values_1d": [],
                            "coords_1d": [],
                            "grid_2d": grid_96x57,
                            "x_coords_2d": fr,
                            "y_coords_2d": nbar,
                            "transposed": True,
                            "axis_labels": ["nbar_pois", "fr_GHz"],
                            "axis_names": ["/grids/nbar_pois", "/above_qubit/fr_GHz"],
                            "full_axis_labels": ["fr_GHz", "nbar_pois"],
                            "full_axis_names": ["/above_qubit/fr_GHz", "/grids/nbar_pois"],
                            "coords_inferred": True,
                            "table_columns": [],
                            "table_rows": [],
                            "attrs": {},
                        }
                    }
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))
                    return
                route.continue_()

            page.route("**/api/rpc/studies.list", handle_studies_list)
            page.route("**/api/rpc/studies.detail", handle_studies_detail)
            page.route("**/api/rpc/studies.progress", handle_studies_progress)
            page.route("**/api/rpc/data.slice", handle_data_slice)

            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("tab", name="Compute Matrix").click()
            page.wait_for_selector(f'[data-study-id="{deg_sid}"]')
            # Explicitly select the idle Degenerate Grid Study
            page.locator(f'[data-study-id="{deg_sid}"]').click()
            page.wait_for_selector(".wb-study-header")

            # Wait for 2 steady progress polls (~3.4s)
            baseline_list = rpc_counts["studies.list"]
            baseline_detail = rpc_counts["studies.detail"]
            page.wait_for_timeout(3400)

            mid_counts = dict(rpc_counts)
            live_card_mid = page.locator(f'[data-study-id="{live_sid}"]').inner_text()
            check(
                "studies.progress polls live progress in place without calling studies.list or studies.detail",
                mid_counts["studies.progress"] >= 2
                and mid_counts["studies.list"] == baseline_list
                and mid_counts["studies.detail"] == baseline_detail
                and ("50%" in live_card_mid or "70%" in live_card_mid),
                {"baseline": (baseline_list, baseline_detail), "mid": mid_counts, "live_card": live_card_mid},
            )

            # Wait for poll #3 where Live Sweep finishes (running_count: 1 -> 0)
            page.wait_for_timeout(2000)
            end_counts = dict(rpc_counts)
            check(
                "completion triggers studies.list refresh while idle selected study skips studies.detail",
                end_counts["studies.progress"] >= 3
                and end_counts["studies.list"] == baseline_list + 1
                and end_counts["studies.detail"] == baseline_detail,
                {"baseline": (baseline_list, baseline_detail), "end": end_counts},
            )

            # Fix 2a: Superseded failed runs -> green Converged badge, 1 run, 1/1 converged (no Warning)
            sup_card = page.locator(f'[data-study-id="{sup_sid}"]')
            sup_dot_pass = sup_card.locator(".wb-dot-health-pass").count()
            sup_card_text = sup_card.inner_text()
            sup_card.click()
            page.wait_for_selector(".wb-study-header-badges")
            sup_header_text = page.locator(".wb-study-header-badges").inner_text()
            sup_pill_pass = page.locator(".wb-study-header-badges .wb-health-pass").count()
            check(
                "superseded failed runs show green Converged badge and 1/1 converged counter",
                sup_dot_pass == 1
                and sup_pill_pass == 1
                and "Converged" in sup_header_text
                and "Warning" not in sup_header_text
                and "1/1 converged" in sup_header_text
                and "1 run" in sup_card_text,
                {"card": sup_card_text, "header": sup_header_text},
            )

            # Fix 2b: Sanity-passed mix study -> green Passed badge, NOT amber Partially converged
            mix_card = page.locator('[data-study-id="study-sanity-mix"]')
            mix_dot_pass = mix_card.locator(".wb-dot-health-pass").count()
            mix_card_text = mix_card.inner_text()
            check(
                "sanity-passed study shows green Passed badge instead of Partially converged",
                mix_dot_pass == 1
                and "Passed" in mix_card_text
                and "Partially converged" not in mix_card_text,
                {"dot_pass": mix_dot_pass, "text": mix_card_text},
            )

            # Switch back to Degenerate Grid Study
            page.locator(f'[data-study-id="{deg_sid}"]').click()
            page.wait_for_selector(".wb-gallery-grid")

            # Fix 6a: SI unit capitalization (`disp_ek_mhz` -> MHz, NOT MHZ; `f_q_ghz` -> GHz, NOT GHZ)
            const_text = page.locator(".wb-const-bar").inner_text()
            deg_card_text = page.locator(f'[data-study-id="{deg_sid}"]').inner_text()
            check(
                "physicsFormat formats disp_ek_mhz as MHz (not MHZ) and f_q_ghz as GHz",
                "MHz" in deg_card_text
                and "MHZ" not in deg_card_text
                and "GHz" in const_text
                and "GHZ" not in const_text,
                {"card": deg_card_text, "const": const_text},
            )

            # Fix 6b: Long figure filename `1 run` badge stays on a single line (nowrap)
            run_badge = page.locator(".wb-gallery-run-count").first
            rb_box = run_badge.bounding_box()
            rb_ws = run_badge.evaluate("el => getComputedStyle(el).whiteSpace")
            check(
                "long figure filename 1 run badge does not wrap onto 2 lines",
                rb_box is not None and rb_box["height"] <= 24 and rb_ws == "nowrap",
                {"box": rb_box, "whiteSpace": rb_ws, "text": run_badge.inner_text()},
            )

            # Fix 3: 2D Heatmap prefers HDF5 over degenerate 2x2 numerical-param run grid + toggle works
            page.get_by_role("tab", name="2D Heatmap").click()
            hm_src_group = page.get_by_role("group", name="Heatmap data source")
            hm_src_group.wait_for()
            h5_hm_btn = hm_src_group.get_by_role("button", name="HDF5 Arrays", exact=False)
            run_hm_btn = hm_src_group.get_by_role("button", name="Run Sweep", exact=False)
            h5_default_pressed = h5_hm_btn.get_attribute("aria-pressed")
            run_hm_btn.click()
            run_switched_pressed = run_hm_btn.get_attribute("aria-pressed")
            check(
                "2D Heatmap defaults to HDF5 Arrays over degenerate 2x2 run grid and toggle works",
                h5_default_pressed == "true" and run_switched_pressed == "true",
                {"h5_default": h5_default_pressed, "run_after_toggle": run_switched_pressed},
            )

            # Fix 7: CustomViewsPane checks `slice.transposed` and does NOT double-transpose
            page.get_by_role("tab", name="Custom Views").click()
            bt_card = page.locator('[data-view-id="backend-transposed-hm"]')
            bt_card.locator(".wb-hm-canvas").wait_for()
            bt_x = bt_card.locator(".wb-hm-canvas-ticks").inner_text()
            bt_y = bt_card.locator(".wb-hm-canvas-yticks").inner_text()
            bt_readout = bt_card.locator(".wb-hm-canvas-readout").inner_text()
            check(
                "CustomViewsPane respects backend slice.transposed=true without double-transposing",
                "5.80" in bt_x and "8.60" in bt_x and "95" in bt_y and "96 × 57" in bt_readout,
                {"x": bt_x, "y": bt_y, "readout": bt_readout},
            )

            emit("browser", version=browser.version)
            browser.close()

emit("summary", failed=checks.count(False), total=len(checks))
sys.exit(0 if all(checks) else 1)
