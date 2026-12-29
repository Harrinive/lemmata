"""Run with uv run python tests/browser_trial8_viewport.py."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory

from browser_data_helpers import CHROME, assert_worktree_source, emit, serve
from lemmata_core import ClaimKind, ClaimNode, ClaimPriority, EdgeKind, KnowledgeEdge
from lemmata_kg import KnowledgeGraphEngine
from playwright.sync_api import Page, expect, sync_playwright

CANVAS = '[data-testid="knowledge-map-canvas"]'
VIEWPORT = ".react-flow__viewport"


def add_claims(engine: KnowledgeGraphEngine, start: int, end: int) -> None:
    for i in range(start, end + 1):
        engine.upsert_node(
            ClaimNode(
                id=f"R-{i:02}",
                kind=ClaimKind.ANALYTIC,
                priority=ClaimPriority.CORE,
                title=f"Spectral response at operating point {i}",
                statement="This operating point resolves the broadened line without changing its asymptotic decay.",
                cluster=f"Sweep section {(i - 1) // 6 + 1}",
            ),
            actor="human",
        )
        if i > 1:
            engine.add_edge(
                KnowledgeEdge(source=f"R-{i:02}", target=f"R-{i - 1:02}", kind=EdgeKind.DEPENDS_ON),
                actor="human",
            )


def all_cards_in_view(page: Page, count: int) -> None:
    page.wait_for_function(
        """({ canvas, count }) => {
            const viewport = document.querySelector(canvas).getBoundingClientRect();
            const cards = [...document.querySelectorAll('[data-claim-id][data-card-mode]')];
            return cards.length === count && cards.every(card => {
                const rect = card.getBoundingClientRect();
                return rect.width > 0 && rect.left >= viewport.left - 4 &&
                    rect.top >= viewport.top - 4 && rect.right <= viewport.right + 4 &&
                    rect.bottom <= viewport.bottom + 4;
            });
        }""",
        arg={"canvas": CANVAS, "count": count},
        timeout=5000,
    )


def refresh(page: Page, count: int) -> None:
    page.get_by_role("button", name="Refresh", exact=True).click()
    expect(page.locator(f'[data-claim-id="R-{count:02}"][data-card-mode]')).to_have_count(1)


def test_hidden_mount(page: Page, base_url: str) -> None:
    page.add_init_script(
        """new MutationObserver((_, observer) => {
            if (!document.head) return;
            observer.disconnect();
            const style = document.createElement('style');
            style.id = 'hidden-workbench-test';
            style.textContent = '.wb-view-stage { display: none !important; }';
            document.head.appendChild(style);
        }).observe(document, { subtree: true, childList: true });"""
    )
    page.goto(f"{base_url}/?tab=knowledge", wait_until="networkidle")
    expect(page.locator('[data-claim-id="R-01"][data-card-mode]')).to_have_count(1)
    expect(page.locator(CANVAS)).to_be_hidden()
    page.evaluate("document.getElementById('hidden-workbench-test').remove()")
    all_cards_in_view(page, 1)


def test_live_fit_and_auto_tier(page: Page, base_url: str, engine: KnowledgeGraphEngine) -> None:
    page.goto(f"{base_url}/?tab=knowledge", wait_until="networkidle")
    fit = page.get_by_role("button", name="Fit", exact=True)
    page.get_by_role("button", name="Micro", exact=True).click()
    page.get_by_role("button", name="Auto", exact=True).click()
    expect(page.locator(CANVAS)).to_have_attribute("data-zoom-tier", "micro")
    fit.click()
    all_cards_in_view(page, 1)

    add_claims(engine, 2, 8)
    refresh(page, 8)
    all_cards_in_view(page, 8)

    stage = page.locator(CANVAS).bounding_box()
    assert stage
    fitted_camera = page.locator(VIEWPORT).get_attribute("style")
    x = stage["x"] + 12
    y = stage["y"] + 24
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 180, y + 90, steps=10)
    page.mouse.up()
    manual_camera = page.locator(VIEWPORT).get_attribute("style")
    assert manual_camera and manual_camera != fitted_camera

    add_claims(engine, 9, 12)
    refresh(page, 12)
    page.wait_for_timeout(320)
    expect(page.locator(VIEWPORT)).to_have_attribute("style", manual_camera)

    fit.click()
    all_cards_in_view(page, 12)
    add_claims(engine, 13, 19)
    refresh(page, 19)
    all_cards_in_view(page, 19)
    expect(page.locator(CANVAS)).to_have_attribute("data-zoom-tier", "meso")

    page.get_by_role("button", name="Micro", exact=True).click()
    fit.click()
    expect(page.locator(CANVAS)).to_have_attribute("data-detail-mode", "micro")
    page.get_by_role("button", name="Auto", exact=True).click()
    fit.click()
    expect(page.locator(CANVAS)).to_have_attribute("data-detail-mode", "auto")
    expect(page.locator(CANVAS)).not_to_have_attribute("data-zoom-tier", "micro")
    all_cards_in_view(page, 19)


def current_zoom(page: Page) -> float:
    return float(
        page.evaluate(
            """(sel) => {
                const style = document.querySelector(sel)?.getAttribute('style') || '';
                const m = style.match(/scale\\(([\\d.eE+-]+)\\)/);
                return m ? parseFloat(m[1]) : NaN;
            }""",
            VIEWPORT,
        )
    )


def test_auto_zoom_toggle(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/?tab=knowledge", wait_until="networkidle")
    canvas = page.locator(CANVAS)
    auto_btn = page.locator('button[data-detail-mode="auto"]')
    meso_btn = page.locator('button[data-zoom-action="meso"]')
    micro_btn = page.locator('button[data-zoom-action="micro"]')

    expect(canvas).to_have_attribute("data-detail-mode", "auto")
    expect(canvas).to_have_attribute("data-zoom-tier", "meso")
    expect(auto_btn).to_have_attribute("aria-pressed", "true")

    # Turning Auto off pins the current tier without moving the camera.
    before_camera = page.locator(VIEWPORT).get_attribute("style")
    auto_btn.click()
    expect(canvas).to_have_attribute("data-detail-mode", "meso")
    expect(canvas).to_have_attribute("data-zoom-tier", "meso")
    expect(auto_btn).to_have_attribute("aria-pressed", "false")
    expect(meso_btn).to_have_class(re.compile(r"\bis-pinned\b"))
    expect(page.locator(VIEWPORT)).to_have_attribute("style", before_camera or "")

    # While Auto is off, zooming past auto-switch thresholds stays pinned to Meso.
    stage_box = page.locator(".wb-tier-stage").bounding_box()
    assert stage_box is not None
    cx = stage_box["x"] + stage_box["width"] / 2
    cy = stage_box["y"] + stage_box["height"] / 2
    page.mouse.move(cx, cy)
    for _ in range(16):
        page.mouse.wheel(0, -120)
        page.wait_for_timeout(30)
    page.wait_for_timeout(250)
    assert current_zoom(page) > 1.5
    expect(canvas).to_have_attribute("data-detail-mode", "meso")
    expect(canvas).to_have_attribute("data-zoom-tier", "meso")

    for _ in range(28):
        page.mouse.wheel(0, 120)
        page.wait_for_timeout(25)
    page.wait_for_timeout(250)
    assert current_zoom(page) < 0.25
    expect(canvas).to_have_attribute("data-detail-mode", "meso")
    expect(canvas).to_have_attribute("data-zoom-tier", "meso")

    # Turning Auto back on resumes automatic semantic zoom transitions.
    auto_btn.click()
    expect(canvas).to_have_attribute("data-detail-mode", "auto")
    expect(auto_btn).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Fit", exact=True).click()
    page.wait_for_timeout(450)
    page.mouse.move(cx, cy)
    for _ in range(18):
        page.mouse.wheel(0, -120)
        page.wait_for_timeout(35)
    expect(canvas).to_have_attribute("data-zoom-tier", "micro")
    expect(canvas).to_have_attribute("data-detail-mode", "auto")

    # Turning Auto off while in Micro pins Micro in place and prevents zoom-out switching.
    micro_camera = page.locator(VIEWPORT).get_attribute("style")
    auto_btn.click()
    expect(canvas).to_have_attribute("data-detail-mode", "micro")
    expect(canvas).to_have_attribute("data-zoom-tier", "micro")
    expect(auto_btn).to_have_attribute("aria-pressed", "false")
    expect(micro_btn).to_have_class(re.compile(r"\bis-pinned\b"))
    expect(page.locator(VIEWPORT)).to_have_attribute("style", micro_camera or "")

    page.mouse.move(cx, cy)
    for _ in range(20):
        page.mouse.wheel(0, 120)
        page.wait_for_timeout(30)
    page.wait_for_timeout(250)
    assert current_zoom(page) < 0.4
    expect(canvas).to_have_attribute("data-detail-mode", "micro")
    expect(canvas).to_have_attribute("data-zoom-tier", "micro")

    # Clicking the already-pinned Micro button still returns to Auto.
    micro_btn.click()
    expect(canvas).to_have_attribute("data-detail-mode", "auto")
    expect(auto_btn).to_have_attribute("aria-pressed", "true")


def run() -> None:
    assert_worktree_source()
    with TemporaryDirectory(prefix="lemmata-trial8-viewport-") as td, sync_playwright() as p:
        workspace = Path(td)
        engine = KnowledgeGraphEngine(workspace)
        add_claims(engine, 1, 1)
        browser = p.chromium.launch(headless=True, executable_path=CHROME)
        with serve(workspace) as url:
            page = browser.new_page(viewport={"width": 660, "height": 640})
            test_hidden_mount(page, url)
            emit("hidden Knowledge Map fits on reveal", passed=True)
            page.close()

            page = browser.new_page(viewport={"width": 1440, "height": 900})
            test_live_fit_and_auto_tier(page, url, engine)
            emit("Fit follows growth, manual pan pauses it, and Auto exits tiny Micro", passed=True)
            test_auto_zoom_toggle(page, url)
            emit("Auto zoom button toggles off to pin current tier and toggles back on", passed=True)
        browser.close()


if __name__ == "__main__":
    run()
