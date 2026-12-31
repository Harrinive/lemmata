"""Run with uv run python tests/browser_data_regressions.py (Chrome or Playwright Chromium required)."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from browser_data_helpers import (
    CHROME,
    assert_worktree_source,
    emit,
    open_studies_flyout,
    populate,
    rpc,
    select_study,
    serve,
)
from playwright.sync_api import sync_playwright

assert_worktree_source()

checks = []


def check(name, condition, observed):
    checks.append(condition)
    emit(name, passed=condition, observed=observed)


with TemporaryDirectory(prefix="lemmata-data-ui-") as tmp:
    ws = Path(tmp)
    assert ws.name.startswith("lemmata-data-ui-")
    populate(ws)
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
            page = browser.new_page(viewport={"width": 1500, "height": 1000})
            page.set_default_timeout(5000)
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("tab", name="Compute & Data").click()
            open_studies_flyout(page)

            # Simplified Compute Matrix rail & subtab contracts
            check(
                "rail filters hidden when pinned=0 and archived=0",
                page.locator(".wb-rail-filters").count() == 0,
                page.locator(".wb-rail-filters").count(),
            )
            page.locator(f'[data-study-id="{sid}"]').click()
            page.locator(f'[data-study-id="{sid}"][aria-pressed="true"]').wait_for(timeout=4000)
            page.wait_for_timeout(180)
            check(
                "studies panel stays open after selecting a study",
                page.locator('[data-testid="studies-sidebar"]').is_visible()
                and page.locator('[data-testid="studies-sidebar"] .wb-sidebar-close-btn').count() == 0,
                page.locator('[data-testid="studies-sidebar"]').count(),
            )
            page.keyboard.press("Escape")
            page.wait_for_timeout(180)
            check(
                "Escape does not close studies panel",
                page.locator('[data-testid="studies-sidebar"]').is_visible(),
                page.locator('[data-testid="studies-sidebar"]').count(),
            )
            page.locator('[data-testid="toggle-studies-sidebar-btn"]').click()
            page.locator('[data-testid="studies-sidebar"]').wait_for(state="detached", timeout=4000)
            check(
                "clicking Studies button closes studies panel",
                page.locator('[data-testid="studies-sidebar"]').count() == 0,
                page.locator('[data-testid="studies-sidebar"]').count(),
            )
            page.wait_for_selector(".wb-subtabs")
            subtab_labels = [
                " ".join(t.split()).split()[0]
                for t in page.locator(".wb-subtabs [role='tab']").all_inner_texts()
            ]
            check(
                "multi-run sweep study shows Overview, Data, Runs, Sweep only",
                subtab_labels == ["Overview", "Data", "Runs", "Sweep"]
                and page.get_by_role("tab", name="Custom Views").count() == 0,
                subtab_labels,
            )

            # Sweep -> 2D Heatmap mode
            page.get_by_role("tab", name="Sweep").click()
            page.get_by_role("button", name="2D Heatmap").click()
            hm = page.locator(".wb-heatmap-pane")
            page.get_by_label("Heatmap X axis").select_option("bias")
            page.get_by_label("Heatmap Y axis").select_option("gain")
            pins = hm.get_by_role("group", name="Pinned extra dimensions").locator("select")
            method, cutoff = pins.nth(0), pins.nth(1)
            method.select_option("s:diag")
            cutoff.select_option("n:32")
            cells = hm.locator("[data-heatmap-cell]")
            page.wait_for_timeout(100)
            check(
                "duplicate built-in mean", "12" in cells.first.inner_text(), cells.all_inner_texts()
            )
            method.select_option("s:perturb")
            page.wait_for_timeout(100)
            check(
                "nonempty pinned control",
                cells.count() == 1 and "80" in cells.first.inner_text(),
                cells.all_inner_texts(),
            )
            cutoff.select_option("n:64")
            page.wait_for_timeout(100)
            check("empty heatmap", cells.count() == 0, cells.all_inner_texts())

            # Sweep -> 1D Curve mode (replaces retired Slicer / Stepper tab)
            page.get_by_role("button", name="1D Curve").click()
            explore = page.locator(".wb-explore-pane")
            page.get_by_label("Sweep X axis").select_option("bias")
            page.get_by_label("Group series by axis").select_option("")
            pins = explore.get_by_role("group", name="Pinned extra dimensions").locator("select")
            for i, val in enumerate(["n:1", "s:perturb", "n:64"]):
                pins.nth(i).select_option(val)
            page.wait_for_timeout(100)
            check(
                "empty 1d sweep curve",
                explore.locator("svg.wb-chart-svg circle").count() == 0
                and "No plottable points" in explore.inner_text(),
                explore.inner_text(),
            )

            # Pinned lemmata/views/*.yaml renders in Overview (with Unpin, no Custom Views tab)
            page.get_by_role("tab", name="Overview").click()
            saved = page.locator(".wb-overview-views .wb-custom-views-list [data-heatmap-cell]")
            page.wait_for_timeout(100)
            check(
                "saved mean and overlap",
                saved.count() == 1
                and "12" in saved.first.inner_text()
                and "2 overlapping" in (saved.first.get_attribute("title") or ""),
                saved.all_inner_texts(),
            )

            title = saved.first.get_attribute("title") or ""
            check(
                "aggregate retains IDs",
                "s1" in title
                and "s2" in title
                and "clickable" not in (saved.first.get_attribute("class") or ""),
                title,
            )
            unpin_btn = page.locator(".wb-overview-views").get_by_role(
                "button", name="Unpin", exact=False
            )
            check("pinned view exposes Unpin button", unpin_btn.is_visible(), unpin_btn.count())

            unchecked_id = groups["Unchecked"]["study_id"]
            open_studies_flyout(page)
            unchecked_card_text = page.locator(f'[data-study-id="{unchecked_id}"]').inner_text()
            page.locator(f'[data-study-id="{unchecked_id}"]').click()
            page.locator(f'[data-study-id="{unchecked_id}"][aria-pressed="true"]').wait_for(
                timeout=4000
            )
            page.wait_for_timeout(120)
            check(
                "studies panel stays open when switching to another study",
                page.locator('[data-testid="studies-sidebar"]').is_visible(),
                page.locator('[data-testid="studies-sidebar"]').count(),
            )
            unchecked_status = page.locator(
                '.wb-cm-topbar-actions [data-testid="single-run-provenance-btn"]'
            )
            unchecked_header_text = unchecked_status.inner_text()
            check(
                "unchecked is not converged",
                unchecked_status.locator(".wb-dot-health-unverified").count() == 1
                and unchecked_status.locator(".wb-cm-status-text.is-unverified").count() == 1
                and "Unchecked" in unchecked_header_text
                and "Converged" not in unchecked_header_text
                and "Passed" not in unchecked_header_text
                and "Unchecked" in unchecked_card_text,
                {"card": unchecked_card_text, "header": unchecked_header_text},
            )
            check(
                "healthy 1-run study hides Runs tab and Sweep tab and exposes single-run provenance popover",
                page.get_by_role("tab", name="Runs").count() == 0
                and page.get_by_role("tab", name="Sweep").count() == 0
                and page.locator('[data-testid="single-run-provenance-btn"]').is_visible(),
                page.locator(".wb-subtabs [role='tab']").all_inner_texts(),
            )
            page.locator('[data-testid="single-run-provenance-btn"]').click()
            page.locator('[data-testid="single-run-provenance-popover"]').wait_for()
            check(
                "single-run provenance popover opens cleanly without Run Inspector drawer",
                page.locator('[data-testid="single-run-provenance-popover"]').is_visible()
                and page.locator(".wb-run-drawer").count() == 0,
                page.locator('[data-testid="single-run-provenance-popover"]').inner_text(),
            )
            page.keyboard.press("Escape")

            aid = groups["Solver A"]["study_id"]
            select_study(page, aid)
            page.get_by_role("tab", name="Runs").click()
            page.get_by_role("button", name="Compare", exact=True).click()
            page.get_by_role("button", name="Study vs. Study").click()
            page.get_by_label("Study to compare against").select_option(label="Solver B")
            ambiguous = page.get_by_role("status").filter(has_text="Ambiguous coordinate")
            ambiguous.first.wait_for(timeout=5000)
            text = ambiguous.all_inner_texts()
            check(
                "ambiguous comparison visible",
                bool(text) and all(rid in text[0] for rid in ["a1", "a2", "b1", "b2"]),
                text,
            )
            emit("browser", version=browser.version)
            browser.close()
emit("summary", failed=checks.count(False), total=len(checks))
sys.exit(0 if all(checks) else 1)
