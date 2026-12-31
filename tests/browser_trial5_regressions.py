"""Browser regression tests for Trial 5 workbench UI fixes.

Run with: uv run python tests/browser_trial5_regressions.py (Chrome or Playwright Chromium required).
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

import h5py
import numpy as np
from browser_data_helpers import (
    CHROME,
    assert_worktree_source,
    close_datasets_flyout,
    close_studies_flyout,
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
    prog_dir = ws / ".lemmata" / "progress"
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
            page.get_by_role("tab", name="Compute & Data").click()
            # Explicitly select the idle Degenerate Grid Study via floating Studies flyout
            select_study(page, deg_sid)
            page.wait_for_selector(".wb-study-header")

            # Wait for 2 steady progress polls (~3.4s)
            baseline_list = rpc_counts["studies.list"]
            baseline_detail = rpc_counts["studies.detail"]
            page.wait_for_timeout(3400)

            mid_counts = dict(rpc_counts)
            open_studies_flyout(page)
            live_card_mid = page.locator(f'[data-study-id="{live_sid}"]').inner_text()
            close_studies_flyout(page)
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

            # Fix 2a: Superseded failed runs -> green Converged badge + concise 1 run (no Warning, no 3x repetition)
            open_studies_flyout(page)
            sup_card = page.locator(f'[data-study-id="{sup_sid}"]')
            sup_dot_pass = sup_card.locator(".wb-dot-health-pass").count()
            sup_card_text = sup_card.inner_text()
            sup_card_pbar = sup_card.locator('[role="progressbar"]').count()
            sup_card.click()
            page.locator(f'[data-study-id="{sup_sid}"][aria-pressed="true"]').wait_for(timeout=4000)
            page.wait_for_selector(".wb-study-header-badges")
            sup_header_text = page.locator(".wb-study-header-badges").inner_text()
            sup_pill_pass = page.locator(".wb-study-header-badges .wb-health-pass").count()
            check(
                "superseded failed runs show green Converged badge and concise 1 run count",
                sup_dot_pass == 1
                and sup_pill_pass == 1
                and "Converged" in sup_header_text
                and "Warning" not in sup_header_text
                and "1 run" in sup_header_text
                and "1 run" in sup_card_text
                and sup_card_pbar == 0,
                {"card": sup_card_text, "header": sup_header_text},
            )

            # Fix 2b: Sanity-passed mix study -> green Passed dot on rail & Passed pill in header (NOT Partially converged)
            open_studies_flyout(page)
            mix_card = page.locator('[data-study-id="study-sanity-mix"]')
            mix_dot_pass = mix_card.locator(".wb-dot-health-pass").count()
            mix_card_text = mix_card.inner_text()
            check(
                "sanity-passed study shows green pass indicator instead of Partially converged",
                mix_dot_pass == 1
                and "2 runs" in mix_card_text
                and "Partially converged" not in mix_card_text,
                {"dot_pass": mix_dot_pass, "text": mix_card_text},
            )

            # Switch back to Degenerate Grid Study
            page.locator(f'[data-study-id="{deg_sid}"]').click()
            page.locator(f'[data-study-id="{deg_sid}"][aria-pressed="true"]').wait_for(timeout=4000)
            page.wait_for_selector(".wb-gallery-grid")

            # Fix 6a: SI unit capitalization (`f_q_ghz` -> GHz in FIXED bar, `disp_ek_mhz` -> MHz in Runs table)
            const_text = page.locator(".wb-const-bar").inner_text()
            page.get_by_role("tab", name="Runs").click()
            page.wait_for_selector(".wb-diff-table thead")
            runs_head_text = page.locator(".wb-diff-table thead").inner_text()
            check(
                "physicsFormat formats disp_ek_mhz as MHz (not MHZ) and f_q_ghz as GHz",
                "MHz" in runs_head_text
                and "MHZ" not in runs_head_text
                and "GHz" in const_text
                and "GHZ" not in const_text,
                {"runs_head": runs_head_text, "const": const_text},
            )

            # Item 2.2: Overview omits per-figure `1 run` badges & truncates long figure filename cleanly
            page.get_by_role("tab", name="Overview").click()
            page.wait_for_selector(".wb-gallery-grid")
            fig_name = page.locator(".wb-gallery-name").first
            fig_card = page.locator(".wb-gallery-card").first
            fn_box = fig_name.bounding_box()
            fc_box = fig_card.bounding_box()
            check(
                "long figure filename stays single-line without removed per-figure run-count badge",
                page.locator(".wb-gallery-run-count").count() == 0
                and fn_box is not None
                and fc_box is not None
                and fn_box["height"] <= 24
                and fn_box["x"] + fn_box["width"] <= fc_box["x"] + fc_box["width"] + 2,
                {"name_box": fn_box, "card_box": fc_box},
            )

            # Item 2.1: 2-run degenerate grid study hides Sweep tab and exposes HDF5 2D array in Data tab
            check(
                "2-run degenerate study hides Sweep tab and puts HDF5 2D explorer in Data tab",
                page.get_by_role("tab", name="Sweep").count() == 0
                and page.locator('[role="tab"][data-subview="data"]').is_visible(),
                page.locator(".wb-subtabs [role='tab']").all_inner_texts(),
            )
            page.locator('[role="tab"][data-subview="data"]').click()
            open_datasets_flyout(page)
            page.get_by_role("group", name="Filter datasets by dimensionality").get_by_role(
                "button", name="2D", exact=False
            ).click()
            close_datasets_flyout(page)
            page.locator(".wb-data-stage .wb-hm-canvas").wait_for()
            check(
                "Data tab 2D filter renders HDF5 canvas with Open in H5Web and Pin to Overview",
                page.locator(".wb-data-stage .wb-hm-canvas").is_visible()
                and page.get_by_role("button", name="Open in H5Web").is_visible()
                and page.get_by_role("button", name="Pin to Overview").is_visible(),
                {
                    "canvas": page.locator(".wb-data-stage .wb-hm-canvas").is_visible(),
                    "h5web": page.get_by_role("button", name="Open in H5Web").is_visible(),
                },
            )

            # Fix 7: Overview Pinned Views checks `slice.transposed` and does NOT double-transpose
            page.get_by_role("tab", name="Overview").click()
            bt_card = page.locator('.wb-overview-views [data-view-id="backend-transposed-hm"]')
            bt_card.locator(".wb-hm-canvas").wait_for()
            bt_x = bt_card.locator(".wb-hm-canvas-ticks").inner_text()
            bt_y = bt_card.locator(".wb-hm-canvas-yticks").inner_text()
            bt_readout = bt_card.locator(".wb-hm-canvas-readout").inner_text()
            check(
                "Overview pinned view respects backend slice.transposed=true without double-transposing",
                "5.80" in bt_x and "8.60" in bt_x and "95" in bt_y and "96 × 57" in bt_readout,
                {"x": bt_x, "y": bt_y, "readout": bt_readout},
            )

            page.close()
            emit("browser", version=browser.version)
            browser.close()

# ---- Part 3: End-to-End Simplified UI Verification on Pinned Trial 5 Snapshot (bf3c3f9) ----
REPO_ROOT = Path(__file__).resolve().parent.parent
TRIAL5_SHA = "bf3c3f9"


def _migrate_legacy_snapshot_copy(demo_ws: Path) -> None:
    """Adapt an extracted pre-0006 historical snapshot copy into the consolidated `lemmata/` layout."""
    lemmata_dir = demo_ws / "lemmata"
    lemmata_dir.mkdir(parents=True, exist_ok=True)
    for src_rel, dst_rel in (
        ("knowledge/claims", "lemmata/claims"),
        ("knowledge/BACKTRACKS.md", "lemmata/BACKTRACKS.md"),
        ("conventions.yaml", "lemmata/conventions.yaml"),
        ("runs/runs.jsonl", "lemmata/runs.jsonl"),
        ("runs/figures.jsonl", "lemmata/figures.jsonl"),
        (".lemmata/views", "lemmata/views"),
    ):
        src = demo_ws / src_rel
        dst = demo_ws / dst_rel
        if src.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
    for legacy_rel in ("lemmata.yaml", "knowledge", "hooks", ".agents", "AGENTS.md"):
        target = demo_ws / legacy_rel
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    (lemmata_dir / "config.yaml").write_text(
        "schema_version: 2\nproject_name: transmon-readout-demo\n",
        encoding="utf-8",
    )


_trial5_check = subprocess.run(
    ["git", "cat-file", "-e", f"{TRIAL5_SHA}:demos/transmon-readout-demo/lemmata.yaml"],
    cwd=REPO_ROOT,
    capture_output=True,
    check=False,
)
if _trial5_check.returncode == 0:
    with TemporaryDirectory(prefix="lemmata-trial5-demo-copy-") as demo_tmp:
        archive = subprocess.run(
            ["git", "archive", TRIAL5_SHA, "demos/transmon-readout-demo"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=True,
        )
        with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tf:
            tf.extractall(demo_tmp, filter="data")
        demo_ws = Path(demo_tmp) / "demos" / "transmon-readout-demo"
        _migrate_legacy_snapshot_copy(demo_ws)
        with serve(demo_ws) as demo_base, sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME, headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(6000)
            console_errs: list[str] = []
            page_errs: list[str] = []
            unexpected_http_errs: list[str] = []
            page.on(
                "console",
                lambda m: console_errs.append(m.text)
                if m.type == "error" and "404 (Not Found)" not in m.text
                else None,
            )
            page.on("pageerror", lambda e: page_errs.append(str(e)))
            page.on(
                "response",
                lambda r: unexpected_http_errs.append(f"{r.status} {r.url}")
                if r.status >= 400
                and not (r.status == 404 and "/api/rpc/data.slice" in r.url)
                and "/favicon.ico" not in r.url
                else None,
            )

            # 3a. Trial 5 single-cluster Knowledge Map
            page.goto(f"{demo_base}/?tab=knowledge", wait_until="networkidle")
            page.wait_for_selector(".wb-claim-card")
            page.wait_for_timeout(400)

            active_cards = page.locator(".wb-claim-card").count()
            check(
                "trial5 single-cluster KM hides TopicContainerNode, Macro mode, Minimap, and Legend by default",
                active_cards == 8
                and page.locator(".wb-topic-container").count() == 0
                and page.locator('[data-zoom-action="macro"]').count() == 0
                and page.locator('button[data-detail-mode="auto"]').is_visible()
                and page.locator('[data-zoom-action="meso"]').is_visible()
                and page.locator('[data-zoom-action="micro"]').is_visible()
                and page.locator(".wb-minimap").count() == 0
                and page.locator('[data-testid="map-legend"]').count() == 0
                and page.locator(".wb-regime-chip").count() == 0,
                {
                    "active_cards": active_cards,
                    "containers": page.locator(".wb-topic-container").count(),
                    "macro": page.locator('[data-zoom-action="macro"]').count(),
                },
            )

            # Core only omitted (ADR 0004); Show archived (1) toggles 8 -> 9 cards
            core_btn_count = page.get_by_role("button", name="Core only", exact=False).count()
            arch_btn = page.get_by_role("button", name="Show archived (1)", exact=True)
            arch_btn.click()
            page.wait_for_timeout(300)
            with_arch_cards = page.locator(".wb-claim-card").count()
            check(
                "trial5 KM omits Core only and Show archived (1 -> 9) toggle works",
                core_btn_count == 0 and with_arch_cards == 9,
                {"core_btn_count": core_btn_count, "with_arch_cards": with_arch_cards},
            )

            # Micro mode: slide cards with zero overlaps and zero regime chips on canvas
            page.locator('[data-zoom-action="micro"]').click()
            page.wait_for_timeout(450)
            detailed_overlap_count = page.evaluate(
                """() => {
                    const cards = Array.from(document.querySelectorAll('.wb-claim-card')).map(el => {
                        const r = el.getBoundingClientRect();
                        return { x1: r.left, y1: r.top, x2: r.right, y2: r.bottom };
                    });
                    let n = 0;
                    for (let i = 0; i < cards.length; i++) {
                        for (let j = i + 1; j < cards.length; j++) {
                            const ox = Math.min(cards[i].x2, cards[j].x2) - Math.max(cards[i].x1, cards[j].x1);
                            const oy = Math.min(cards[i].y2, cards[j].y2) - Math.max(cards[i].y1, cards[j].y1);
                            if (ox > 3 && oy > 3) n++;
                        }
                    }
                    return n;
                }"""
            )
            check(
                "trial5 KM Detailed mode renders 9 non-overlapping unified cards with no canvas regime chips",
                detailed_overlap_count == 0 and page.locator(".wb-regime-chip").count() == 0,
                {"overlaps": detailed_overlap_count},
            )

            # ClaimInspector keeps Parameter Regime <dl> and omits active priority_rationale callout
            page.locator('[data-claim-id="C-05"] .wb-micro-title').click()
            insp = page.locator('[data-testid="claim-inspector"]')
            insp.wait_for()
            check(
                "trial5 ClaimInspector shows Parameter Regime <dl> and omits active priority_rationale callout",
                insp.locator("dl.wb-regime-table").count() == 1
                and insp.locator(".wb-archive-note").count() == 0,
                {
                    "regime_dl": insp.locator("dl.wb-regime-table").count(),
                    "archive_note": insp.locator(".wb-archive-note").count(),
                },
            )

            # 3b. Trial 5 Compute Matrix (5 studies, all passing, 0 unchecked, max 5 FIXED + +N numerical)
            page.get_by_role("tab", name="Compute & Data").click()
            open_studies_flyout(page)
            page.wait_for_selector(".wb-study-card")
            page.wait_for_timeout(200)
            study_cards = page.locator(".wb-study-card")
            pass_dots = page.locator(".wb-study-card .wb-dot-health-pass").count()
            rail_text = page.locator(".wb-study-rail").inner_text()
            check(
                "trial5 Compute Matrix renders all 5 studies passing with 0 Unchecked, 0 headlines, 0 idle progress bars",
                study_cards.count() == 5
                and pass_dots == 5
                and "Unchecked" not in rail_text
                and page.locator(".wb-study-headline").count() == 0
                and page.locator('.wb-study-card [role="progressbar"]').count() == 0
                and page.locator(".wb-rail-filters").count() == 0,
                {"cards": study_cards.count(), "pass_dots": pass_dots},
            )

            # Select a 1-run study and verify FIXED bar (<=5 physical chips + +N numerical -> opens floating popover, NOT RunInspectorDrawer)
            bare_card = page.locator(".wb-study-card", has_text="Bare Spectrum")
            bare_card.click()
            page.locator('.wb-study-card[aria-pressed="true"]', has_text="Bare Spectrum").wait_for(
                timeout=4000
            )
            page.wait_for_selector(".wb-const-bar")
            phys_chips = page.locator(".wb-const-bar .wb-const-chip:not(.wb-const-more-btn)").count()
            num_btn = page.locator(".wb-const-bar button", has_text="numerical")
            num_btn_visible = num_btn.is_visible()
            if num_btn_visible:
                num_btn.click()
                page.wait_for_selector('[data-testid="numerical-params-popover"]')
            popover_visible = page.locator('[data-testid="numerical-params-popover"]').is_visible()
            drawer_count = page.locator(".wb-run-drawer").count()
            check(
                "trial5 FIXED bar caps physical chips <= 5 and +N numerical opens floating popover without RunInspectorDrawer",
                phys_chips <= 5 and num_btn_visible and popover_visible and drawer_count == 0,
                {
                    "phys_chips": phys_chips,
                    "num_btn_visible": num_btn_visible,
                    "popover_visible": popover_visible,
                    "drawer_count": drawer_count,
                },
            )

            check(
                "trial5 temp-copy walkthrough has zero page/console/unexpected HTTP errors",
                len(console_errs) == 0
                and len(page_errs) == 0
                and len(unexpected_http_errs) == 0,
                {
                    "console_errs": console_errs,
                    "page_errs": page_errs,
                    "unexpected_http_errs": unexpected_http_errs,
                },
            )
            page.close()
            browser.close()

emit("summary", failed=checks.count(False), total=len(checks))
sys.exit(0 if all(checks) else 1)
