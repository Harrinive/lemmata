"""Run with uv run python tests/browser_data_followup.py (Chrome or Playwright Chromium required)."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from browser_data_helpers import (
    CHROME,
    assert_worktree_source,
    emit,
    populate,
    rpc,
    select_study,
    serve,
)
from lemmata_runs import LemmataRunStore
from playwright.sync_api import sync_playwright


def modify_study_response(mode):
    def modify(route):
        response = route.fetch()
        body = response.json()
        d = body["result"]
        if mode == "empty_runs":
            d["runs"] = []
        if mode in ["missing", "nonfinite"]:
            for run in d["runs"]:
                if run["run_id"] == "s4":
                    for key in ["observables", "all_observables"]:
                        run[key].pop("signal", None)
                        if mode == "nonfinite":
                            run[key]["signal"] = "NaN"
        if mode == "dense":
            for ax in d["all_axes"]:
                if ax["key"] in ["bias", "gain"]:
                    ax["values"] = list(range(25))
        route.fulfill(response=response, json=body)

    return modify


checks = []


def check(name, condition, observed):
    checks.append(condition)
    emit(name, passed=condition, observed=observed)


assert_worktree_source()
with TemporaryDirectory(prefix="lemmata-followup-") as tmp:
    ws = Path(tmp)
    populate(ws)
    store = LemmataRunStore(ws)
    for card in store.list_runs():
        if card.run_id in ["s2", "s4"]:
            card.observables = {"signal": None}
            store.log_run(card)
    with serve(ws) as base:
        groups = {s["title"]: s for s in rpc(base, "studies.list")["studies"]}
        sid = groups["Sparse spectroscopy"]["study_id"]
        rpc(
            base,
            "studies.save_view",
            view={
                "id": "duplicates",
                "study_match": sid,
                "title": "Duplicates",
                "kind": "heatmap",
                "x": "bias",
                "y": ["gain"],
                "z": "signal",
                "slice_fixed": {"method": "diag", "num.cutoff": 32},
            },
        )
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME, headless=True)
            for mode in ["selected", "dense", "empty_runs", "missing", "nonfinite"]:
                page = browser.new_page(viewport={"width": 1500, "height": 1000})
                page.set_default_timeout(5000)

                page.route("**/api/rpc/studies.detail", modify_study_response(mode))
                page.goto(base, wait_until="domcontentloaded")
                page.get_by_role("tab", name="Compute & Data").click()
                select_study(page, sid)
                page.wait_for_selector(".wb-subtabs")

                if mode == "empty_runs":
                    check(
                        "empty runs hides Sweep tab gracefully",
                        page.get_by_role("tab", name="Sweep").count() == 0
                        and page.get_by_role("tab", name="Overview").is_visible()
                        and page.locator('[role="tab"][data-subview="data"]').is_visible(),
                        page.locator(".wb-subtabs [role='tab']").all_inner_texts(),
                    )
                    page.close()
                    continue

                page.get_by_role("tab", name="Sweep").click()
                page.get_by_role("button", name="2D Heatmap").click()
                page.get_by_label("Heatmap X axis").select_option("bias")
                page.get_by_label("Heatmap Y axis").select_option("gain")
                page.wait_for_timeout(100)
                if mode == "dense":
                    canvas = page.locator(".wb-heatmap-pane canvas")
                    box = canvas.bounding_box()
                    # Physics Y-up convention: gain=1 (yi=1 of 0..24) sits at visual row 23.
                    canvas.hover(position={"x": box["width"] / 50, "y": box["height"] * 23.5 / 25})
                    text = page.locator('[data-testid="sweep-live-readout"]').inner_text()
                    check(
                        "dense finite contributors",
                        "1 finite contributor: s1" in text
                        and "2 overlapping runs: s1, s2" in text
                        and "Mean of 2" not in text,
                        text,
                    )
                    canvas.click(position={"x": box["width"] / 50, "y": box["height"] * 23.5 / 25})
                    check(
                        "dense aggregate does not select a run",
                        page.locator(".wb-heatmap-pane").is_visible()
                        and page.locator(".wb-run-drawer").count() == 0,
                        {
                            "heatmap": page.locator(".wb-heatmap-pane").is_visible(),
                            "drawer": page.locator(".wb-run-drawer").count(),
                        },
                    )
                elif mode in ["selected", "missing", "nonfinite"]:
                    hm = page.locator(".wb-heatmap-pane")
                    hm_pins = hm.get_by_role("group", name="Pinned extra dimensions").locator(
                        "select"
                    )
                    hm_pins.nth(0).select_option("s:perturb")
                    hm_pins.nth(1).select_option("n:32")
                    page.wait_for_timeout(100)
                    check(
                        mode + " heatmap non-finite observation omitted",
                        hm.locator("[data-heatmap-cell]").count() == 0
                        and "No matching observations" in hm.inner_text(),
                        hm.inner_text(),
                    )

                # Switch to 1D Curve inside Sweep
                page.get_by_role("button", name="1D Curve").click()
                explore = page.locator(".wb-explore-pane")
                page.get_by_label("Sweep X axis").select_option("bias")
                page.get_by_label("Group series by axis").select_option("")
                if mode in ["selected", "missing", "nonfinite"]:
                    pins = explore.get_by_role("group", name="Pinned extra dimensions").locator(
                        "select"
                    )
                    for i, v in enumerate(["n:2", "s:perturb", "n:32"]):
                        pins.nth(i).select_option(v)
                    page.wait_for_timeout(100)
                    text = explore.inner_text()
                    check(
                        mode + " pinned 1d observation omits non-finite point",
                        explore.locator("svg.wb-chart-svg circle").count() == 0
                        and "No plottable points" in text,
                        text,
                    )
                if mode == "selected":
                    page.get_by_role("tab", name="Overview").click()
                    cell = page.locator(".wb-overview-views .wb-custom-views-list [data-heatmap-cell]").first
                    text = cell.get_attribute("title") or ""
                    check(
                        "saved finite contributors",
                        "1 finite contributor: s1" in text
                        and "2 overlapping runs: s1, s2" in text
                        and "clickable" not in (cell.get_attribute("class") or ""),
                        text,
                    )
                page.close()
            emit("browser", version=browser.version)
            browser.close()
emit("summary", failed=checks.count(False), total=len(checks))
sys.exit(0 if all(checks) else 1)
