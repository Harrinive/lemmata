"""Real headless-Chrome end-to-end verification for Knowledge Map and Compute & Data multi-select.

Run with: uv run python tests/browser_multiselect.py
"""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

import h5py
import numpy as np
from browser_data_helpers import CHROME, assert_worktree_source, emit, open_datasets_flyout, serve
from lemmata_core import (
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    KnowledgeEdge,
    ParameterSplit,
    RunCard,
    RunStatus,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore
from PIL import Image
from playwright.sync_api import Page, expect, sync_playwright


def make_workspace(ws: Path) -> None:
    eng = KnowledgeGraphEngine(ws)
    for cid, title, status, cluster, prio in (
        ("C-01", "Bare qubit frequency sets baseline", EpistemicStatus.WORKING, "Model", ClaimPriority.CORE),
        ("C-02", "Dispersive shift scales with detuning", EpistemicStatus.WORKING, "Model", ClaimPriority.SUPPORTING),
        ("C-03", "Readout SNR peaks near optimal drive", EpistemicStatus.ACCEPTED, "Readout", ClaimPriority.CORE),
        ("C-04", "Purcell decay bounds integration time", EpistemicStatus.WORKING, "Readout", ClaimPriority.SUPPORTING),
    ):
        eng.upsert_node(
            ClaimNode(
                id=cid,
                title=title,
                kind=ClaimKind.ANALYTIC,
                status=status,
                priority=prio,
                cluster=cluster,
                summary=f"Summary for {cid}.",
                statement=f"Statement for {cid}.",
            ),
            actor="human",
        )
    eng.add_edge(
        KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.DEPENDS_ON),
        actor="human",
    )
    eng.add_edge(
        KnowledgeEdge(source="C-04", target="C-02", kind=EdgeKind.DEPENDS_ON),
        actor="human",
    )

    figs = ws / "figs"
    figs.mkdir(parents=True, exist_ok=True)
    for name, color in (("fig_a.png", (30, 80, 140)), ("fig_b.png", (140, 60, 40)), ("fig_c.png", (40, 120, 80))):
        Image.new("RGB", (320, 200), color=color).save(figs / name)

    h5_path = ws / "data" / "sweep.h5"
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_path, "w") as hf:
        x = np.linspace(0.0, 1.0, 64)
        hf.create_dataset("flux", data=x)
        hf.create_dataset("chi_a", data=np.sin(2 * np.pi * x))
        hf.create_dataset("chi_b", data=np.cos(2 * np.pi * x))

    store = LemmataRunStore(ws)
    store.log_run(
        RunCard(
            run_id="r1",
            name="detuning_0.5",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            logic_hash="aaaa1111bbbb",
            parameters=ParameterSplit(physical={"omega_q": 5.0, "detuning": 0.5}, numerical={"ncut": 20}),
            observables={"chi_mhz": -1.2, "t1_us": 40.0},
            tags=["study:Dispersive Sweep"],
            figures=["figs/fig_a.png", "figs/fig_b.png", "figs/fig_c.png"],
            data_files=["data/sweep.h5"],
        )
    )
    store.log_run(
        RunCard(
            run_id="r2",
            name="detuning_1.0",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.WARN,
            logic_hash="cccc2222dddd",
            parameters=ParameterSplit(physical={"omega_q": 5.0, "detuning": 1.0}, numerical={"ncut": 40}),
            observables={"chi_mhz": -0.6, "t1_us": 55.0},
            tags=["study:Dispersive Sweep"],
            figures=["figs/fig_a.png", "figs/fig_b.png"],
            data_files=["data/sweep.h5"],
        )
    )
    store.log_run(
        RunCard(
            run_id="r3",
            name="baseline_pt",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(physical={"omega_q": 5.0, "detuning": 0.5}, numerical={"ncut": 20}),
            observables={"chi_mhz": -1.15, "t1_us": 42.0},
            tags=["study:Baseline Sweep"],
        )
    )


def verify_knowledge_map(page: Page, base: str, ws: Path) -> None:
    page.goto(f"{base}/?tab=knowledge&theme=dark", wait_until="networkidle")
    expect(page.locator("[data-claim-id='C-01']")).to_be_visible(timeout=15000)

    # Default drag mode should be 'select'
    stage = page.locator(".wb-tier-stage")
    expect(stage).to_have_attribute("data-drag-mode", "select")
    expect(page.locator("[data-drag-tool='select']")).to_have_attribute("aria-pressed", "true")

    page.keyboard.press("h")
    expect(stage).to_have_attribute("data-drag-mode", "pan")
    page.keyboard.press("v")
    expect(stage).to_have_attribute("data-drag-mode", "select")

    box1 = page.locator("[data-claim-id='C-01']").bounding_box()
    box2 = page.locator("[data-claim-id='C-02']").bounding_box()
    assert box1 and box2
    start_x = min(box1["x"], box2["x"]) - 18
    start_y = min(box1["y"], box2["y"]) - 14
    end_x = max(box1["x"] + box1["width"], box2["x"] + box2["width"]) + 12
    end_y = max(box1["y"] + box1["height"], box2["y"] + box2["height"]) + 12
    canvas_box = page.locator(".wb-map-canvas").bounding_box()
    assert canvas_box is not None
    init_canvas_w = round(canvas_box["width"])
    init_edge_count = page.locator(".wb-edge-path").count()
    assert init_edge_count >= 2

    page.mouse.move(start_x, start_y)
    page.mouse.down()
    drag_steps = 10
    for step in range(1, drag_steps + 1):
        nx = start_x + (end_x - start_x) * (step / drag_steps)
        ny = start_y + (end_y - start_y) * (step / drag_steps)
        page.mouse.move(nx, ny)
        page.wait_for_timeout(20)
        assert page.locator(".wb-edge-path").count() == init_edge_count, "Edges vanished mid-marquee"
        assert page.locator(".wb-inspector").count() == 0, "ClaimInspector mounted mid-marquee"
        assert page.locator(".wb-topic-container[data-focus-dimmed='true']").count() == 0, (
            "Section box dimmed mid-marquee"
        )
        assert page.locator(".wb-edge-label").count() == 0, "Bundle edge label flashed mid-marquee"
        cur_canvas_box = page.locator(".wb-map-canvas").bounding_box()
        assert cur_canvas_box is not None
        assert round(cur_canvas_box["width"]) == init_canvas_w
    expect(page.get_by_test_id("map-marquee-box")).to_be_visible()
    page.mouse.up()

    bar = page.get_by_test_id("map-selection-bar")
    expect(bar).to_be_visible()
    expect(bar).to_have_attribute("data-selection-kind", "claims")
    expect(page.get_by_test_id("selection-count")).to_contain_text("2 selected")

    page.keyboard.press("Escape")
    expect(bar).to_be_hidden()

    title_btn = page.locator("[data-cluster-id='cluster:model'] .wb-topic-title-btn").bounding_box()
    assert title_btn
    page.mouse.move(title_btn["x"] + 10, title_btn["y"] + title_btn["height"] / 2)
    page.mouse.down()
    page.mouse.move(box2["x"] + box2["width"] + 8, box2["y"] + box2["height"] + 8, steps=8)
    expect(page.get_by_test_id("map-marquee-box")).to_be_visible()
    page.mouse.up()
    expect(bar).to_be_visible()
    expect(page.get_by_test_id("selection-count")).to_contain_text("2 selected")
    page.keyboard.press("Escape")

    toggle_btn = page.locator("[data-cluster-id='cluster:model'] .wb-topic-toggle").bounding_box()
    assert toggle_btn
    page.mouse.move(toggle_btn["x"] + toggle_btn["width"] / 2, toggle_btn["y"] + toggle_btn["height"] / 2)
    page.mouse.down()
    page.mouse.move(box2["x"] + box2["width"] + 8, box2["y"] + box2["height"] + 8, steps=8)
    expect(page.get_by_test_id("map-marquee-box")).to_be_visible()
    page.mouse.up()
    assert page.locator("[data-cluster-id='cluster:model'][data-collapsed='true']").count() == 0
    page.keyboard.press("Escape")

    page.locator("[data-cluster-id='cluster:model'] .wb-topic-toggle").click()
    expect(page.locator("[data-cluster-id='cluster:model']")).to_have_attribute("data-collapsed", "true")
    page.locator("[data-cluster-id='cluster:model'] .wb-topic-toggle").click()
    expect(page.locator("[data-claim-id='C-01']")).to_be_visible()

    box1 = page.locator("[data-claim-id='C-01']").bounding_box()
    box2 = page.locator("[data-claim-id='C-02']").bounding_box()
    assert box1 and box2
    page.mouse.move(box1["x"] + 20, box1["y"] + 20)
    page.mouse.down()
    page.mouse.move(box2["x"] + box2["width"] - 10, box2["y"] + box2["height"] - 10, steps=8)
    expect(page.get_by_test_id("map-marquee-box")).to_be_visible()
    page.mouse.up()
    expect(bar).to_be_visible()
    expect(page.get_by_test_id("selection-count")).to_contain_text("2 selected")
    page.keyboard.press("Escape")

    edge_pt = page.evaluate(
        """() => {
          const p = document.querySelector('.wb-edge-intra-claim + .react-flow__edge-interaction');
          if (!p) return null;
          const pt = p.getPointAtLength(p.getTotalLength() * 0.5);
          const sp = p.ownerSVGElement.createSVGPoint();
          sp.x = pt.x;
          sp.y = pt.y;
          const out = sp.matrixTransform(p.getScreenCTM());
          return [out.x, out.y];
        }"""
    )
    assert edge_pt
    page.mouse.move(edge_pt[0], edge_pt[1])
    page.mouse.down()
    page.mouse.move(edge_pt[0] + 120, edge_pt[1] + 90, steps=8)
    expect(page.get_by_test_id("map-marquee-box")).to_be_visible()
    page.mouse.up()
    assert page.locator("[data-testid='edge-tooltip'][data-pinned='true']").count() == 0
    page.keyboard.press("Escape")

    page.keyboard.press("Escape")
    expect(bar).to_be_hidden()

    page.locator("[data-claim-id='C-01']").click()
    page.locator("[data-claim-id='C-03']").click(modifiers=["ControlOrMeta"])
    expect(bar).to_be_visible()
    expect(page.get_by_test_id("sel-link-btn")).to_be_visible()

    # Open Link modal, verify direction preview, swap, and submit
    page.get_by_test_id("sel-link-btn").click()
    link_modal = page.get_by_test_id("link-claims-modal")
    expect(link_modal).to_be_visible()
    expect(page.get_by_test_id("link-direction-preview")).to_contain_text("C-01")
    page.get_by_test_id("link-swap-btn").click()
    page.get_by_test_id("link-kind-select").select_option("supports")
    page.get_by_test_id("link-note-input").fill("Consistent with baseline")
    page.get_by_test_id("link-submit-btn").click()
    expect(link_modal).to_be_hidden(timeout=10000)

    eng = KnowledgeGraphEngine(ws)
    assert any(
        e.source == "C-03" and e.target == "C-01" and e.kind == EdgeKind.SUPPORTS
        for e in eng.list_edges()
    ), "Expected C-03 supports C-01 edge to be persisted"

    # Batch cross-check prompt should encourage (not force) subagents
    crosscheck_payloads: list[dict] = []

    def _intercept_crosscheck(route) -> None:
        body = route.request.post_data_json
        crosscheck_payloads.append(body)
        route.fulfill(
            status=200,
            content_type="application/json",
            body='{"result": {"delivered": true}}',
        )

    page.route("**/api/rpc/acpira.crosscheck", _intercept_crosscheck)
    page.get_by_test_id("sel-crosscheck-btn").click()
    expect(page.get_by_test_id("map-toast")).to_contain_text("2 claims", timeout=5000)
    assert len(crosscheck_payloads) == 1
    assert "subagent" in crosscheck_payloads[0]["prompt"].lower()
    assert sorted(crosscheck_payloads[0]["claim_ids"]) == ["C-01", "C-03"]
    page.unroute("**/api/rpc/acpira.crosscheck")

    # Right-click on selected claim opens batch context menu
    page.locator("[data-claim-id='C-01']").click(button="right")
    ctx_menu = page.get_by_test_id("map-context-menu")
    expect(ctx_menu).to_be_visible()
    expect(ctx_menu).to_contain_text("2 claims selected")
    expect(ctx_menu).to_contain_text("Link claims")
    page.keyboard.press("Escape")

    # Batch accept working claims via selection bar (C-01 and C-02)
    page.locator("[data-claim-id='C-01']").click()
    page.locator("[data-claim-id='C-02']").click(modifiers=["ControlOrMeta"])
    page.get_by_test_id("sel-accept-btn").click()
    expect(page.get_by_test_id("map-toast")).to_contain_text("Accepted 2 claims", timeout=8000)
    assert eng.get_node("C-01").status == EpistemicStatus.ACCEPTED  # type: ignore[union-attr]
    assert eng.get_node("C-02").status == EpistemicStatus.ACCEPTED  # type: ignore[union-attr]

    # Cmd/Ctrl+A selects all claims without selecting page text or leaking to window bubble listeners
    page.keyboard.press("Escape")
    expect(bar).to_be_hidden()
    page.evaluate(
        """() => {
          window.__leakedSelectAllKeydown = 0;
          window.__onBubbleKeydown = (e) => {
            if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'a') {
              window.__leakedSelectAllKeydown += 1;
            }
          };
          window.addEventListener('keydown', window.__onBubbleKeydown);
        }"""
    )
    page.keyboard.press("ControlOrMeta+a")
    expect(bar).to_be_visible()
    expect(bar).to_have_attribute("data-selection-kind", "claims")
    expect(page.get_by_test_id("selection-count")).to_contain_text("4 selected")
    select_all_state = page.evaluate(
        """() => new Promise((resolve) => {
          const initialText = window.getSelection()?.toString() ?? '';
          // Simulate a delayed Electron/macOS Edit -> Select All command firing right after Cmd+A.
          document.execCommand('selectAll');
          const afterExecText = window.getSelection()?.toString() ?? '';
          // Also simulate a host selectAll reaching a selectable banner/inspector text node.
          const probe = document.createElement('div');
          probe.textContent = 'Host selectAll probe';
          document.body.appendChild(probe);
          const range = document.createRange();
          range.selectNodeContents(probe);
          window.getSelection()?.addRange(range);
          requestAnimationFrame(() => {
            requestAnimationFrame(() => {
              const afterGuardText = window.getSelection()?.toString() ?? '';
              probe.remove();
              window.removeEventListener('keydown', window.__onBubbleKeydown);
              resolve({
                leaked: window.__leakedSelectAllKeydown,
                initialText,
                afterExecText,
                afterGuardText,
              });
            });
          });
        })"""
    )
    assert select_all_state["leaked"] == 0, f"Cmd/Ctrl+A leaked to window bubble: {select_all_state}"
    assert select_all_state["initialText"] == "", f"Unexpected text selection: {select_all_state}"
    assert select_all_state["afterExecText"] == "", f"Delayed execCommand selected text: {select_all_state}"
    assert select_all_state["afterGuardText"] == "", f"Selection guard failed to clear text: {select_all_state}"
    page.keyboard.press("Escape")
    expect(bar).to_be_hidden()

    # Cmd/Ctrl+A inside an input (search dialog) still selects input text normally
    page.keyboard.press("ControlOrMeta+k")
    search_input = page.locator(".wb-search-input")
    expect(search_input).to_be_visible()
    search_input.fill("Purcell")
    page.keyboard.press("ControlOrMeta+a")
    selected_in_input = page.evaluate(
        """() => {
          const el = document.querySelector('.wb-search-input');
          return el ? el.value.slice(el.selectionStart ?? 0, el.selectionEnd ?? 0) : '';
        }"""
    )
    assert selected_in_input == "Purcell", f"Expected input text selected, got {selected_in_input!r}"
    expect(bar).to_be_hidden()
    page.keyboard.press("Escape")
    expect(search_input).to_be_hidden()

    # Single-claim inspector prose remains selectable
    page.locator("[data-claim-id='C-01']").click()
    expect(page.locator(".wb-inspector")).to_be_visible()
    inspector_selectable = page.evaluate(
        """() => {
          const el = document.querySelector('.wb-inspector .wb-inspector-title');
          if (!el) return '';
          const range = document.createRange();
          range.selectNodeContents(el);
          const sel = window.getSelection();
          sel?.removeAllRanges();
          sel?.addRange(range);
          const txt = sel?.toString() ?? '';
          sel?.removeAllRanges();
          return txt.trim();
        }"""
    )
    assert "Bare qubit frequency" in inspector_selectable, (
        f"Expected inspector title to remain selectable, got {inspector_selectable!r}"
    )
    page.keyboard.press("Escape")

    # Macro section multi-select and merge (also verify marquee drag and Cmd/Ctrl+A)
    page.locator("[data-zoom-action='macro']").click()
    macro_cards = page.locator(".wb-overview-card")
    expect(macro_cards).to_have_count(2, timeout=10000)
    page.keyboard.press("ControlOrMeta+a")
    expect(page.get_by_test_id("map-selection-bar")).to_have_attribute("data-selection-kind", "sections")
    expect(page.get_by_test_id("selection-count")).to_contain_text("2 sections")
    assert (page.evaluate("() => window.getSelection()?.toString() ?? ''")) == ""
    page.keyboard.press("Escape")
    expect(bar).to_be_hidden()
    mc0 = macro_cards.nth(0).bounding_box()
    mc1 = macro_cards.nth(1).bounding_box()
    assert mc0 and mc1
    page.mouse.move(mc0["x"] + 20, mc0["y"] + 20)
    page.mouse.down()
    page.mouse.move(mc1["x"] + 40, mc1["y"] + 40, steps=8)
    expect(page.get_by_test_id("map-marquee-box")).to_be_visible()
    page.mouse.up()
    expect(macro_cards).to_have_count(2)
    expect(page.get_by_test_id("map-selection-bar")).to_have_attribute("data-selection-kind", "sections")
    expect(page.get_by_test_id("sel-merge-btn")).to_be_visible()
    emit("knowledge_map_multiselect", status="ok")


def verify_compute_data(page: Page, base: str) -> None:
    page.goto(f"{base}/?tab=compute&theme=dark", wait_until="networkidle")
    expect(page.get_by_test_id("toggle-studies-sidebar-btn")).to_be_visible(timeout=15000)

    # Select "Dispersive Sweep" study explicitly (has 3 figures, 2 runs, and HDF5 data)
    page.get_by_test_id("toggle-studies-sidebar-btn").click()
    page.locator(".wb-study-card", has_text="Dispersive Sweep").click()
    expect(page.get_by_test_id("studies-sidebar")).to_be_visible()

    # 1. Overview gallery multi-select (select 3 figures, compare 3-up)
    fig_cards = page.locator(".wb-gallery-card")
    expect(fig_cards).to_have_count(3, timeout=10000)
    fig_cards.nth(0).locator("input[type='checkbox']").check(force=True)
    fig_cards.nth(1).locator("input[type='checkbox']").check(force=True)
    fig_cards.nth(2).locator("input[type='checkbox']").check(force=True)
    expect(page.get_by_test_id("gallery-selection-bar")).to_contain_text("3 figures selected")
    page.get_by_test_id("gallery-sel-compare-btn").click()
    expect(page.locator(".wb-gallery-compare-grid.is-three-up")).to_be_visible()

    # 2. Runs table multi-select -> Compare (Run Diff) & Pin
    page.locator("[data-subview='runs']").click()
    run_rows = page.locator("tr[data-run-id]")
    expect(run_rows).to_have_count(2, timeout=10000)
    run_rows.nth(0).locator("input[type='checkbox']").check()
    run_rows.nth(1).locator("input[type='checkbox']").check()
    expect(page.get_by_test_id("runs-selection-bar")).to_contain_text("2 runs selected")
    page.get_by_test_id("runs-sel-compare-btn").click()
    diff_panel = page.get_by_test_id("runs-diff-panel")
    expect(diff_panel).to_be_visible(timeout=8000)
    expect(diff_panel).to_contain_text("Solver hash")
    page.get_by_test_id("runs-sel-pin-btn").click()
    expect(page.get_by_test_id("compute-toast")).to_contain_text("Pinned 2 runs", timeout=8000)

    # 3. Data tab minimal multi-select: select 2 1D datasets -> Overlay
    page.locator("[data-subview='data']").click()
    open_datasets_flyout(page)
    ds_a = page.locator("[data-dataset-path='/chi_a']")
    ds_b = page.locator("[data-dataset-path='/chi_b']")
    expect(ds_a).to_be_visible(timeout=10000)
    ds_a.locator("input[type='checkbox']").check(force=True)
    ds_b.locator("input[type='checkbox']").check(force=True)
    expect(page.get_by_test_id("datasets-selection-bar")).to_contain_text("2 selected")
    page.get_by_test_id("datasets-sel-overlay-btn").click()
    expect(page.locator(".wb-data-overlay-chips")).to_contain_text("chi_b", timeout=10000)

    # 4. Studies sidebar multi-select -> Compare 2 studies jumps straight to Study vs. Study
    expect(page.get_by_test_id("studies-sidebar")).to_be_visible()
    study_cards = page.locator(".wb-study-card")
    expect(study_cards).to_have_count(2, timeout=10000)
    study_cards.nth(0).locator("input[type='checkbox']").check(force=True)
    study_cards.nth(1).locator("input[type='checkbox']").check(force=True)
    expect(page.get_by_test_id("studies-selection-bar")).to_contain_text("2 selected")
    expect(page.get_by_test_id("studies-sel-compare-btn")).to_be_visible()
    page.get_by_test_id("studies-sel-compare-btn").click()
    expect(page.locator(".wb-compare-table")).to_be_visible(timeout=10000)
    expect(page.get_by_test_id("studies-sidebar")).to_be_visible()
    page.get_by_test_id("toggle-studies-sidebar-btn").click()
    expect(page.get_by_test_id("studies-sidebar")).to_have_count(0)
    emit("compute_data_multiselect", status="ok")


def main() -> None:
    assert_worktree_source()
    with TemporaryDirectory(prefix="lemmata-multiselect-") as tmp:
        ws = Path(tmp)
        make_workspace(ws)
        with serve(ws) as base, sync_playwright() as p:
            browser = p.chromium.launch(executable_path=str(CHROME), headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page_errors: list[str] = []
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            try:
                verify_knowledge_map(page, base, ws)
                verify_compute_data(page, base)
                assert not page_errors, f"Uncaught page errors: {page_errors}"
            finally:
                browser.close()
    emit("all_multiselect_checks", status="passed")


if __name__ == "__main__":
    main()
