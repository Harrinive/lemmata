"""Run with uv run python tests/browser_trial8_presentation.py."""

from pathlib import Path
from tempfile import TemporaryDirectory

import h5py
from browser_data_helpers import CHROME, assert_worktree_source, emit, open_datasets_flyout, serve
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    RunCard,
)
from lemmata_kg import KnowledgeGraphEngine, record_crosscheck
from lemmata_kg.review_findings import save_review_findings
from lemmata_runs import LemmataRunStore
from PIL import Image
from playwright.sync_api import Locator, Page, expect, sync_playwright

DATASET_LEAF = "calibrated_response_width"
DATASET_PATH = (
    "/sweeps/overlap_checks/run_at_very_low_excitation/subband_near_resonance/" + DATASET_LEAF
)
FIGURE_NAME = (
    "fig_12_temperature_dependence_of_the_broadened_response_over_all_sampled_drive_strengths.png"
)


def make_workspace(workspace: Path) -> None:
    engine = KnowledgeGraphEngine(workspace)
    for claim_id, title, summary, details in (
        (
            "M-01",
            "Red-detuned readout power collapses",
            r"Below resonance the available drive power collapses.",
            r"At $f = 4.6\ \mathrm{GHz}$, emission is allowed. "
            r"The median ceiling ($\Delta < 1.0\ \mathrm{MHz}$) is only $2$ photons.",
        ),
        (
            "M-02",
            "Certified operating limits",
            r"Across the $7.95\text{--}8.30\ \mathrm{GHz}$ band, the solver certifies $n \le 14\text{--}15$.",
            r"At the highest point, the lifetime reaches $T \approx 95\text{--}148\ \mu\mathrm{s}$.",
        ),
        (
            "M-03",
            "Broadening shifts the threshold",
            r"The additional drive shifts the threshold by $(m-1)/2 \approx 1\text{--}2$ photons.",
            r"At $f = 8.30\ \mathrm{GHz}$, the reference slope follows from the linearized model.",
        ),
        (
            "M-04",
            "Resolved ceilings at three temperatures",
            r"The measured limits are $n_{\mathrm{safe}} = 12, 15, 21$ at the three temperatures.",
            "",
        ),
        (
            "M-05",
            "Setup frequency and solver tolerance",
            r"Measured at $f = 8.30\ \mathrm{GHz}$, the limiting model preserves symmetry.",
            r"The numerical tolerance is $\epsilon < 0.01\%$.",
        ),
        (
            "M-06",
            "Perturbative mixing ceiling",
            r"Intermediate-state dressing caps bare-state infidelity at $10\%$ near one-sixth of the critical drive.",
            r"At $f = 7.3\ \mathrm{GHz}$, the model gives a $10\%$ mixing ceiling near $n \approx 16$.",
        ),
        (
            "M-07",
            "Validated safe operating range",
            r"Across the $7.95\text{--}8.30\ \mathrm{GHz}$ band, the model certifies $n_{\mathrm{safe}} = 14\text{--}15$.",
            "",
        ),
    ):
        engine.upsert_node(
            ClaimNode(
                id=claim_id,
                kind=ClaimKind.ANALYTIC,
                title=title,
                summary=summary,
                statement=f"{summary}\n\n{details}".strip(),
                cluster="Performance",
                regime={"f_ghz": [[7.2, 7.375], {"min": 7.95, "max": 8.3}]}
                if claim_id == "M-02"
                else {},
            ),
            actor="human",
        )

    for claim_id, section, priority in (
        ("R-01", "Preparation", ClaimPriority.CORE),
        ("R-02", "Zeta foundation", ClaimPriority.CORE),
        ("R-03", "Alpha follow-up", ClaimPriority.CORE),
        ("R-04", "Zeta foundation", ClaimPriority.SUPPORTING),
        ("R-05", "Validation", ClaimPriority.SUPPORTING),
        ("R-06", "Boundary checks", ClaimPriority.SUPPORTING),
    ):
        engine.upsert_node(
            ClaimNode(
                id=claim_id,
                title=f"Calibration step {claim_id}",
                kind=ClaimKind.ANALYTIC,
                cluster=section,
                priority=priority,
            ),
            actor="human",
        )
    for dependent, prerequisite in ((2, 1), (3, 2), (4, 3), (5, 3), (6, 3)):
        engine.add_edge(
            KnowledgeEdge(
                source=f"R-{dependent:02}", target=f"R-{prerequisite:02}", kind=EdgeKind.DEPENDS_ON
            ),
            actor="human",
        )

    save_review_findings(
        workspace,
        {"M-02": (workspace / "lemmata/claims/M-02.md").read_text()},
        {"M-02": ("error", "Check the lower endpoint.")},
    )
    record_crosscheck(
        workspace,
        "M-01",
        outcome="clean",
        note="Verified red-detuned power collapse independently.",
    )
    record_crosscheck(
        workspace,
        "M-03",
        outcome="clean",
        note="Slope matches linearized derivation.",
    )
    runs = workspace / "runs"
    runs.mkdir()
    fig_path = f"runs/{FIGURE_NAME}"
    Image.new("RGB", (320, 200), color=(220, 235, 242)).save(workspace / fig_path)
    engine.upsert_node(
        ClaimNode(
            id="M-FIG",
            title="Measured response across the operating region",
            kind=ClaimKind.ANALYTIC,
            cluster="Performance",
            statement="The measurement resolves broadening across the full range.",
            artifacts=[ArtifactRef(file=fig_path, role="figure")],
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="nm-excited-state-reliability-with-very-long-slug",
            title="How trustworthy is DMRG for excited states in these chains?",
            kind=ClaimKind.QUESTION,
            cluster="Performance",
            statement="Open question with a long claim filename that must never push the Open badge outside the card.",
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="pc-grounded-gap-certificate-long-core-slug",
            title="A grounded chain preserves a spectral gap at every length",
            kind=ClaimKind.ANALYTIC,
            priority=ClaimPriority.CORE,
            cluster="Performance",
            statement="Core claim with a long claim filename that must keep its Core badge inside the card and inspector.",
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="fw-circuit-model",
            title="One connected inductive network defines the circuit model",
            kind=ClaimKind.ASSUMPTION,
            status=EpistemicStatus.ACCEPTED,
            cluster="Performance",
            summary="All linear inductors form one connected multi-port network with junctions across port nodes.",
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="M-REF",
            title="Refuted approximation at strong drive",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.REFUTED,
            cluster="Performance",
            statement="Ruled out by exact diagonalization.",
        ),
        actor="human",
    )
    engine.upsert_node(
        ClaimNode(
            id="M-STALE",
            title="Downstream claim depending on edited prerequisite",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.ACCEPTED,
            cluster="Performance",
            statement="Depends on the circuit model assumption.",
        ),
        actor="human",
    )
    engine.add_edge(
        KnowledgeEdge(source="M-STALE", target="fw-circuit-model", kind=EdgeKind.DEPENDS_ON),
        actor="human",
    )
    engine.mark_claim_stale("M-STALE", reason="Upstream edited", actor="human")
    data_path = "runs/sweep.h5"
    with h5py.File(workspace / data_path, "w") as store:
        store.create_dataset(DATASET_PATH, data=[[1.0, 2.0], [3.0, 4.0]])
    LemmataRunStore(workspace).log_run(
        RunCard(run_id="run-sweep", name="Sweep", tags=["study:Response"], data_files=[data_path]),
    )


def assert_visible_suffix(locator: Locator, suffix: str) -> None:
    expect(locator).to_be_visible()
    assert locator.evaluate(
        """(el, suffix) => {
            const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
            let text;
            while ((text = walker.nextNode())) {
                const index = text.data.lastIndexOf(suffix);
                if (index < 0) continue;
                const range = new Range();
                range.setStart(text, index);
                range.setEnd(text, index + suffix.length);
                const ink = range.getBoundingClientRect();
                const box = el.getBoundingClientRect();
                return ink.width > 0 && ink.left >= box.left - 1 && ink.right <= box.right + 1;
            }
            return false;
        }""",
        suffix,
    ), f"{suffix!r} is clipped in {locator.inner_text()!r}"


def check_map(page: Page, url: str) -> None:
    page.goto(f"{url}/?tab=knowledge", wait_until="networkidle")
    page.get_by_role("button", name="Macro", exact=True).click()
    names = ["Preparation", "Zeta foundation", "Alpha follow-up", "Boundary checks", "Validation"]
    ordered_sections = [
        page.get_by_role("button", name=name, exact=False).get_attribute("aria-label")
        for name in names
    ]
    section_indices = [int(label.split(":", 1)[0].rsplit(" ", 1)[-1]) for label in ordered_sections]
    assert section_indices == sorted(section_indices), (names, ordered_sections)
    emit(
        "real cross-section cycle uses core order while incoming/outgoing sections keep their order",
        passed=True,
    )

    page.get_by_role("button", name="Micro", exact=True).click()
    for cid, expected in (
        ("M-01", ("2 photons",)),
        ("M-02", ("14", "15", "≤")),
        ("M-03", ("1", "2", "photons")),
        ("M-04", ("12", "15", "21")),
        ("M-06", ("≈", "16")),
        ("M-07", ("14", "15", "=")),
    ):
        badge = page.locator(f'[data-claim-id="{cid}"] [data-testid="slide-metric-strip"]')
        expect(badge).to_be_visible()
        metric = badge.inner_text()
        assert all(fragment in metric for fragment in expected), (cid, metric)
    expect(page.locator('[data-claim-id="M-05"] [data-testid="slide-metric-strip"]')).to_have_count(
        0
    )

    page.locator('[data-claim-id="M-02"][data-card-mode="micro"]').click()
    crosscheck_box = page.locator('[data-testid="claim-inspector"]').get_by_label(
        "Cross-check", exact=True
    )
    expect(crosscheck_box).to_contain_text("discrepancy")
    expect(crosscheck_box).to_contain_text("Check the lower endpoint.")
    expect(crosscheck_box.get_by_role("button", name="Revise claim in Acpira")).to_be_visible()
    expect(page.get_by_label("Parameter regime")).to_contain_text("7.2–7.375 ∪ 7.95–8.3")
    page.keyboard.press("Escape")
    emit(
        "metric badges preserve results, ranges and lists, and inspector shows Cross-check discrepancy and disjoint bands",
        passed=True,
    )

    page.locator('[data-claim-id="M-FIG"] .wb-micro-fig-btn').click()
    filename = page.locator(".wb-expanded-slide-filename")
    expect(filename).to_have_attribute("title", f"runs/{FIGURE_NAME}")
    assert_visible_suffix(filename, ".png")
    slide_cc = page.locator('[data-testid="expanded-slide-crosscheck"]')
    expect(slide_cc).to_contain_text("not run")
    expect(slide_cc.get_by_role("button", name="Cross-check in Acpira")).to_be_visible()
    expect(page.locator('[data-testid="expanded-slide-accept-btn"]')).to_have_text("Accept")
    emit(
        "expanded slide shows the figure extension, hairline Cross-check strip, and single Accept button",
        passed=True,
    )
    page.keyboard.press("Escape")
    expect(page.locator('[data-testid="expanded-slide-view"]')).to_have_count(0)

    for mode, right_sel in (("meso", ".wb-claim-meta-right"), ("micro", ".wb-micro-status")):
        page.get_by_role("button", name=mode.capitalize(), exact=True).click()
        for cid in (
            "nm-excited-state-reliability-with-very-long-slug",
            "pc-grounded-gap-certificate-long-core-slug",
        ):
            card = page.locator(f'[data-claim-id="{cid}"][data-card-mode="{mode}"]')
            expect(card).to_have_count(1)
            ok, detail = card.evaluate(
                """(cardEl, { cid, rightSel }) => {
                    const cardRect = cardEl.getBoundingClientRect();
                    const idEl = cardEl.querySelector('.wb-claim-meta-id');
                    const kindEl = cardEl.querySelector('.wb-claim-meta-kind');
                    const rightEl = cardEl.querySelector(rightSel);
                    if (!idEl || !kindEl || !rightEl) return [false, 'missing meta elements'];
                    if (idEl.getAttribute('title') !== cid) return [false, 'missing id tooltip'];
                    if (idEl.scrollWidth <= idEl.clientWidth + 1) return [false, 'long id did not truncate'];
                    if (kindEl.scrollWidth > kindEl.clientWidth + 1) return [false, 'kind label truncated'];
                    const rr = rightEl.getBoundingClientRect();
                    if (rr.width <= 0 || rr.right > cardRect.right - 1) {
                        return [false, `right badge out of frame: ${rr.right} > ${cardRect.right}`];
                    }
                    if (rightEl.scrollWidth > rightEl.clientWidth + 1) return [false, 'right badge clipped'];
                    return [true, 'ok'];
                }""",
                {"cid": cid, "rightSel": right_sel},
            )
            assert ok, f"{mode} {cid}: {detail}"

    page.locator('[data-claim-id="pc-grounded-gap-certificate-long-core-slug"]').click()
    insp_line = page.locator('[data-testid="claim-inspector"] .wb-inspector-meta-line')
    expect(insp_line).to_be_visible()
    insp_ok, insp_detail = insp_line.evaluate(
        """(line) => {
            const lr = line.getBoundingClientRect();
            const idEl = line.querySelector('.wb-inspector-id');
            const stEl = line.querySelector('.wb-inspector-status');
            const kdEl = line.querySelector('.wb-inspector-kind');
            const prEl = line.querySelector('.wb-inspector-prio');
            if (!idEl || !stEl || !kdEl || !prEl) return [false, 'missing inspector header parts'];
            if (idEl.getAttribute('title') !== 'pc-grounded-gap-certificate-long-core-slug') {
                return [false, 'missing inspector id tooltip'];
            }
            if (idEl.scrollWidth <= idEl.clientWidth + 1) return [false, 'long inspector id did not truncate'];
            for (const el of [stEl, kdEl, prEl]) {
                const r = el.getBoundingClientRect();
                if (r.right > lr.right + 0.5 || el.scrollWidth > el.clientWidth + 1) {
                    return [false, `clipped ${el.className}`];
                }
            }
            return [true, 'ok'];
        }"""
    )
    assert insp_ok, f"inspector long id: {insp_detail}"
    page.keyboard.press("Escape")
    emit(
        "long claim IDs truncate cleanly while keeping kind, Open, and Core badges inside frame",
        passed=True,
    )

    assumption_card = page.locator('[data-claim-id="fw-circuit-model"][data-card-mode="micro"]')
    expect(assumption_card).to_have_count(1)
    focal_ok, focal_detail = assumption_card.evaluate(
        """(cardEl) => {
            const box = cardEl.querySelector('.wb-slide-focal-box');
            if (!box) return [false, 'missing focal box'];
            const probe = document.createElement('div');
            probe.style.color = 'var(--ep-stale)';
            probe.style.backgroundColor = 'var(--ep-verified)';
            cardEl.appendChild(probe);
            const probeStyle = getComputedStyle(probe);
            const staleColor = probeStyle.color;
            const verifiedColor = probeStyle.backgroundColor;
            probe.remove();

            const cardStyle = getComputedStyle(cardEl);
            const boxStyle = getComputedStyle(box);
            if (cardStyle.borderLeftColor !== verifiedColor) {
                return [false, `card left border ${cardStyle.borderLeftColor} !== ${verifiedColor}`];
            }
            if (boxStyle.borderLeftColor === staleColor) {
                return [false, `focal box uses stale color ${staleColor}`];
            }
            if (boxStyle.borderLeftColor !== boxStyle.borderTopColor) {
                return [false, `focal box has mismatched left border: ${boxStyle.borderLeftColor} vs ${boxStyle.borderTopColor}`];
            }
            if (parseFloat(boxStyle.borderLeftWidth) > 1.25) {
                return [false, `focal box left border too thick: ${boxStyle.borderLeftWidth}`];
            }
            return [true, 'ok'];
        }"""
    )
    assert focal_ok, f"assumption focal box: {focal_detail}"
    assumption_card.hover()
    hover_ok, hover_detail = assumption_card.evaluate(
        """(cardEl) => {
            const probe = document.createElement('div');
            probe.style.color = 'var(--ep-verified)';
            cardEl.appendChild(probe);
            const verifiedColor = getComputedStyle(probe).color;
            probe.remove();
            const left = getComputedStyle(cardEl).borderLeftColor;
            return left === verifiedColor
                ? [true, 'ok']
                : [false, `hover clobbered epistemic border: ${left} !== ${verifiedColor}`];
        }"""
    )
    assert hover_ok, f"assumption hover: {hover_detail}"
    emit(
        "assumption focal box stays neutral inside accepted cards and hover keeps epistemic left border",
        passed=True,
    )

    # Option 1 (status + Cross-check) checks: corner icons, monochrome ✓, Stale/Accept copy,
    # Refuted/Question omission, 3-group context menu, ? Legend, and Accept clean (N).
    clean_icon = page.locator('[data-claim-id="M-01"] [data-testid="card-crosscheck-icon"]')
    expect(clean_icon).to_have_attribute("data-crosscheck", "clean")
    expect(clean_icon).to_have_text("✓")
    is_monochrome = clean_icon.evaluate(
        """(el) => {
            const probe = document.createElement('span');
            probe.style.color = 'var(--ep-verified)';
            el.parentElement.appendChild(probe);
            const green = getComputedStyle(probe).color;
            probe.remove();
            return getComputedStyle(el).color !== green;
        }"""
    )
    assert is_monochrome, "clean cross-check ✓ icon must stay monochrome, never emerald green"
    disc_icon = page.locator('[data-claim-id="M-02"] [data-testid="card-crosscheck-icon"]')
    expect(disc_icon).to_have_attribute("data-crosscheck", "discrepancy")
    expect(disc_icon).to_have_text("△")

    # Stale claim: displays "Stale" (never "Needs check"), single "Accept" (never "Confirm valid"),
    # and a single unified stale card explaining why with "Cross-check again".
    page.locator('[data-claim-id="M-STALE"][data-card-mode="micro"]').click()
    insp = page.locator('[data-testid="claim-inspector"]')
    expect(insp.locator(".wb-inspector-status")).to_have_text("Stale")
    expect(insp.locator('[data-testid="inspector-accept-btn"]')).to_have_text("Accept")
    stale_card = insp.locator('[data-testid="inspector-crosscheck"]')
    expect(stale_card).to_have_attribute("data-crosscheck-state", "stale")
    expect(stale_card).to_contain_text("Stale")
    expect(stale_card).to_contain_text("Marked stale")
    expect(stale_card.get_by_role("button", name="Cross-check again")).to_be_visible()
    expect(insp.locator('[data-testid="inspector-drift-notice"]')).to_have_count(0)
    page.keyboard.press("Escape")

    # Refuted & Question claims hide Cross-check strip, hide Accept, and omit Group 1 in context menu.
    for retired_id in ("M-REF", "nm-excited-state-reliability-with-very-long-slug"):
        card = page.locator(f'[data-claim-id="{retired_id}"][data-card-mode="micro"]')
        card.click()
        expect(page.locator('[data-testid="inspector-crosscheck"]')).to_have_count(0)
        expect(page.locator('[data-testid="inspector-accept-btn"]')).to_have_count(0)
        page.keyboard.press("Escape")
        card.click(button="right")
        menu = page.locator('[data-testid="map-context-menu"]')
        expect(menu).to_be_visible()
        menu_items = [t.strip() for t in menu.locator('[role="menuitem"]').all_inner_texts()]
        assert "Accept" not in menu_items, (retired_id, menu_items)
        assert not any("Cross-check" in it for it in menu_items), (retired_id, menu_items)
        assert "Mark stale" not in menu_items, (retired_id, menu_items)
        page.keyboard.press("Escape")
        expect(menu).to_have_count(0)

    # Accepted claim context menu shows Mark stale + Cross-check in Acpira (no Accept, no upstream item on root).
    assumption_card.click(button="right")
    acc_menu = page.locator('[data-testid="map-context-menu"]')
    expect(acc_menu).to_be_visible()
    acc_items = [t.strip() for t in acc_menu.locator('[role="menuitem"]').all_inner_texts()]
    assert "Mark stale" in acc_items and "Cross-check in Acpira" in acc_items, acc_items
    assert "Accept" not in acc_items, acc_items
    assert not any("Cross-check upstream claims" in it for it in acc_items), acc_items
    page.keyboard.press("Escape")
    expect(acc_menu).to_have_count(0)

    # Downstream claim context menu offers "Cross-check upstream claims" (upstream + clicked, foundation-first)
    # Intercept /api/rpc/acpira.crosscheck so browser tests never hit a live local Acpira bridge.
    captured_crosschecks: list[dict] = []

    def _intercept_crosscheck(route) -> None:
        body = route.request.post_data_json
        if isinstance(body, dict):
            captured_crosschecks.append(body)
        route.fulfill(
            status=200,
            content_type="application/json",
            body='{"result":{"delivered":true,"via":"test-mock"}}',
        )

    page.route("**/api/rpc/acpira.crosscheck", _intercept_crosscheck)
    page.locator('[data-claim-id="M-STALE"][data-card-mode="micro"]').click(button="right")
    stale_menu = page.locator('[data-testid="map-context-menu"]')
    upstream_item = stale_menu.get_by_role("menuitem", name="Cross-check upstream claims")
    expect(upstream_item).to_be_visible()
    expect(upstream_item).to_contain_text("2")
    upstream_item.click()
    page.wait_for_timeout(150)
    assert captured_crosschecks, "clicking Cross-check upstream claims should send acpira.crosscheck"
    assert captured_crosschecks[-1].get("claim_ids") == ["fw-circuit-model", "M-STALE"], (
        captured_crosschecks[-1]
    )
    assert "foundation → downstream" in str(captured_crosschecks[-1].get("prompt") or "")

    # Section context menu (Macro view) offers "Cross-check unchecked claims" for a section.
    page.get_by_role("button", name="Macro", exact=True).click()
    zeta_btn = page.get_by_role("button", name="Zeta foundation", exact=False)
    expect(zeta_btn).to_be_visible()
    zeta_btn.click(button="right")
    sec_menu = page.locator('[data-testid="map-context-menu"]')
    sec_cc_item = sec_menu.get_by_role("menuitem", name="Cross-check unchecked claims")
    expect(sec_cc_item).to_be_visible()
    expect(sec_cc_item).to_contain_text("2")
    sec_cc_item.click()
    page.wait_for_timeout(150)
    assert captured_crosschecks[-1].get("claim_ids") == ["R-02", "R-04"], captured_crosschecks[-1]
    assert 'section "Zeta foundation"' in str(captured_crosschecks[-1].get("prompt") or "")
    page.unroute("**/api/rpc/acpira.crosscheck", _intercept_crosscheck)

    # Macro hover highlights all incident edges uniformly (no outgoing/incoming split)
    # and ? Legend stays compact without Status, Controls, or Outgoing/Incoming entries.
    page.mouse.move(10, 10)
    zeta_btn.hover()
    expect(
        page.locator(".wb-edge-path.wb-edge-meso-bundle.is-bundle-active").first
    ).to_be_visible()
    macro_edge_markers = page.evaluate(
        """() => Array.from(
            document.querySelectorAll('.wb-edge-path.wb-edge-meso-bundle.is-bundle-active')
        ).map((el) => el.getAttribute('marker-end'))"""
    )
    assert macro_edge_markers and set(macro_edge_markers) == {"url(#wb-arrow-brand)"}, (
        macro_edge_markers
    )
    assert page.locator(".wb-edge-label.is-incoming").count() == 0
    page.get_by_role("button", name="Map legend").click()
    legend = page.locator('[data-testid="map-legend"]')
    expect(legend).not_to_contain_text("Controls")
    expect(legend).not_to_contain_text("Outgoing")
    expect(legend).not_to_contain_text("Incoming")
    page.keyboard.press("Escape")

    page.get_by_role("button", name="Micro", exact=True).click()

    # ? Legend shows Card, Cross-check, and Edges (no Status or Controls).
    page.get_by_role("button", name="Map legend").click()
    expect(legend.get_by_label("Card")).to_contain_text("Core")
    expect(legend.get_by_label("Card")).to_contain_text("Supporting")
    expect(legend.get_by_label("Cross-check")).to_contain_text("Clean")
    expect(legend.get_by_label("Cross-check")).to_contain_text("Discrepancy")
    expect(legend.get_by_label("Edges")).to_contain_text("Dependency")
    expect(legend).not_to_contain_text("Status")
    expect(legend).not_to_contain_text("Controls")
    page.keyboard.press("Escape")

    # Quiet "Accept clean (2)" toolbar button batch-accepts M-01 and M-03 in one click.
    accept_clean_btn = page.locator('[data-testid="accept-clean-btn"]')
    expect(accept_clean_btn).to_have_text("Accept clean (2)")
    accept_clean_btn.click()
    expect(accept_clean_btn).to_have_count(0)
    expect(page.locator('[data-claim-id="M-01"][data-status="accepted"]')).to_have_count(1)
    expect(page.locator('[data-claim-id="M-03"][data-status="accepted"]')).to_have_count(1)
    emit(
        "Option 1 status + Cross-check UI (monochrome corner icons, hairline strip, context menus, legend, Accept clean) passes",
        passed=True,
    )


def check_data_drawer(page: Page, url: str) -> None:
    page.goto(f"{url}/?tab=compute", wait_until="networkidle")
    open_datasets_flyout(page)
    path = page.locator(".wb-data-entry-path").filter(has_text=DATASET_PATH)
    expect(path).to_have_attribute("title", DATASET_PATH)
    assert_visible_suffix(path, DATASET_LEAF)
    emit("dataset drawer keeps the selectable leaf visible under a long group path", passed=True)


def run() -> None:
    assert_worktree_source()
    with TemporaryDirectory(prefix="lemmata-trial8-presentation-") as td, sync_playwright() as p:
        workspace = Path(td)
        make_workspace(workspace)
        browser = p.chromium.launch(headless=True, executable_path=CHROME)
        with serve(workspace) as url:
            map_page = browser.new_page(viewport={"width": 1020, "height": 800})
            check_map(map_page, url)
            map_page.close()
            data_page = browser.new_page(viewport={"width": 500, "height": 700})
            check_data_drawer(data_page, url)
        browser.close()


if __name__ == "__main__":
    run()
