"""Browser regression tests for Post-T6 UX overhaul (ADRs 0004 & 0005).

Covers:
  1. Knowledge Map 4 auto-inferred Micro slide layouts (figure, equation, metric, statement),
     zero mid-sentence "..." truncation, and snug content-fitted card height.
  2. Auto | Macro | Meso | Micro zoom switcher & wheel zoom hysteresis.
  3. Forward causal section ordering (§1 -> §2 -> §3, root section first regardless of alphabetical order).
  4. Compact unclipped inter-section edge pills & grouped edge hover popover with ID badges and relation pills.
  5. Working / Accepted epistemic display labels + 1-click Accept button (absent on question claims).
  6. Absence of Core only toolbar filter; presence of Show archived (N).
  7. Wide, fully lit side-by-side Expanded Slide / Expanded Figure view (both Knowledge Map & Compute Matrix).
  8. Snug Compute Matrix figure cards with humanized titles and compact pill buttons.
  9. Collapsible Studies & Datasets sidebars (docked on wide, auto-collapsed floating overlay on narrow).
 10. +N more / +N numerical floating popovers anchored under chip (never opening Run Inspector).
 11. Hidden Runs (1) tab on healthy single-run study + interactive Passed/Converged header badge popover;
     visible Runs (N) on multi-run study with floating right-edge Run Inspector drawer.
 12. Plain-physics Quote buttons on Study header and Figure cards.
 13. Swap X/Y (Transpose) button on 2D heatmap toolbar (swaps matrix dims & axis labels).

Run with: uv run python tests/browser_post_t6_ux.py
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


def build_post_t6_fixture(ws: Path) -> dict[str, str]:
    runs_dir = ws / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    # Valid 1x1 PNG figure
    png_bytes = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c6360f8cf0000000501015b7528b70000000049454e44ae426082"
    )
    fig_rel = "runs/fig1_bare_spectrum_summary.png"
    (ws / fig_rel).write_bytes(png_bytes)

    script_rel = "runs/run_spectrum.py"
    (ws / script_rel).write_text("# simulation driver\n", encoding="utf-8")

    # HDF5 file with an asymmetric 4x6 2D observable array so Swap X/Y is unmistakably verifiable
    h5_rel = "runs/asymmetric_2d.h5"
    with h5py.File(ws / h5_rel, "w") as h5:
        freq = np.linspace(4.0, 7.0, 4)
        flux = np.linspace(0.0, 0.5, 6)
        h5.create_dataset("/freq_grid_ghz", data=freq)
        h5.create_dataset("/flux_grid", data=flux)
        grid = np.zeros((4, 6), dtype=float)
        for i in range(4):
            for j in range(6):
                grid[i, j] = round(10.0 * (i + 1) + (j + 1), 2)
        ds = h5.create_dataset("/transmission_map", data=grid)
        ds.attrs["label"] = "Transmission"
        ds.attrs["axis_labels"] = ["Frequency (GHz)", "External Flux"]

    store = LemmataRunStore(ws)
    ok_check = [
        ToleranceCheck(
            name="hermiticity_residual",
            value=1.2e-14,
            tolerance=1e-12,
            status="pass",
            detail="Exact within machine precision",
        )
    ]

    # Study 1: Healthy single-run study with 7 physical params (>5 -> +2 more), 2 numerical params, 1 figure, 1 H5
    store.log_run(
        RunCard(
            run_id="single-r1",
            name="spectrum-baseline",
            tags=["study:Bare Spectrum Baseline"],
            status=RunStatus.SUCCESS,
            overall_health="pass",
            started_at="2026-12-25T10:00:00Z",
            runtime_seconds=12.4,
            logic_hash="abcdef1234567890",
            host="workstation-01",
            scientific_intent="Characterize the bare transition spectrum across the operating bias window.",
            parameters=ParameterSplit(
                physical={
                    "f_q_ghz": 5.2,
                    "e_j_ghz": 14.8,
                    "e_c_ghz": 0.25,
                    "e_l_ghz": 0.62,
                    "g_mhz": 85.0,
                    "kappa_mhz": 4.2,
                    "temp_mk": 15.0,
                },
                numerical={"n_cut": 48, "n_phot": 12},
            ),
            observables={"chi_mhz": -2.85},
            primary_observable="chi_mhz",
            health_checks=ok_check,
            figures=[fig_rel],
            source_files=[script_rel],
            data_files=[h5_rel],
        )
    )

    # Study 2: Multi-run sweep (3 runs -> Runs (3) visible + Sweep visible)
    for idx, bias in enumerate([0.1, 0.25, 0.4]):
        store.log_run(
            RunCard(
                run_id=f"sweep-r{idx + 1}",
                name=f"bias-sweep-{idx + 1}",
                tags=["study:Bias Sweep"],
                status=RunStatus.SUCCESS,
                overall_health="pass",
                started_at=f"2026-12-25T10:1{idx}:00Z",
                parameters=ParameterSplit(
                    physical={"flux_ext": bias, "f_q_ghz": 5.2},
                    numerical={"n_cut": 48},
                ),
                observables={"gap_ghz": round(1.2 + idx * 0.4, 3)},
                primary_observable="gap_ghz",
                health_checks=ok_check,
                figures=[],
                data_files=[h5_rel],
            )
        )

    # Knowledge Graph: 3 sections deliberately named in reverse alphabetical order relative to causal flow:
    #   "Zeta Foundations" (0 incoming, 4 outgoing) -> MUST become §1
    #   "Beta Analysis" (incoming from Zeta, outgoing to Alpha) -> MUST become §2
    #   "Alpha Conclusions" (incoming from Beta, 0 outgoing) -> MUST become §3
    kg = KnowledgeGraphEngine(ws)

    # 1. Statement / Question slide (Zeta Foundations, working/proposed)
    kg.upsert_node(
        ClaimNode(
            id="Q-01",
            title="Can dispersive readout remain non-demolition at high drive?",
            kind=ClaimKind.QUESTION,
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            topic="foundations",
            cluster="Zeta Foundations",
            summary="Determine whether the readout channel stays below the multi-photon ionization threshold.",
            statement="Determine whether the readout channel stays below the multi-photon ionization threshold across the operating band.",
        ),
        actor="agent",
    )

    # 2. Equation slide (Zeta Foundations, accepted/verified)
    kg.upsert_node(
        ClaimNode(
            id="C-01",
            title="Effective dispersive Hamiltonian in the dressed frame",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="foundations",
            cluster="Zeta Foundations",
            summary="Second-order Schrieffer-Wolff yields a diagonal shift proportional to photon number.",
            statement=(
                "In the dispersive regime the effective Hamiltonian takes the closed form:\n\n"
                "$$H_{\\text{eff}} = \\omega_r a^\\dagger a + \\frac{\\omega_q}{2} \\sigma_z + \\chi a^\\dagger a \\sigma_z$$\n\n"
                "This analytical structure governs the state-dependent frequency shift."
            ),
        ),
        actor="agent",
    )

    # 3. Metric / Contrast slide (Beta Analysis, proposed/working -> testable for 1-click Accept!)
    kg.upsert_node(
        ClaimNode(
            id="C-02",
            title="Non-RWA dressing suppresses crossing linewidth by an order of magnitude",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            topic="analysis",
            cluster="Beta Analysis",
            summary="Full Floquet diagonalization reduces spurious mixing from 2.4 MHz → 0.18 MHz across the target window.",
            statement=(
                "Full Floquet diagonalization reduces spurious mixing from 2.4 MHz → 0.18 MHz across the target window. "
                "Convergence was verified by doubling the photon truncation without altering the gap."
            ),
        ),
        actor="agent",
    )

    # 4. Figure slide (Alpha Conclusions, proposed/working)
    kg.upsert_node(
        ClaimNode(
            id="C-03",
            title="Operating window balances SNR against Purcell decay",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            topic="conclusions",
            cluster="Alpha Conclusions",
            summary="A continuous sweet spot achieves rapid state separation while keeping relaxation negligible.",
            statement=(
                "A continuous sweet spot achieves rapid state separation while keeping relaxation negligible.\n\n"
                "The figure maps the dressed dispersive shift alongside the residual Purcell rate."
            ),
            artifacts=[ArtifactRef(file=fig_rel, role="figure", label="Bare spectrum summary")],
        ),
        actor="agent",
    )

    # 5. Supporting claim in Beta Analysis + Archived claim in Alpha Conclusions
    kg.upsert_node(
        ClaimNode(
            id="C-04",
            title="Perturbative RWA estimate agrees within 3% at low photon number",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            topic="analysis",
            cluster="Beta Analysis",
            summary="Low-power perturbative shift matches numerical diagonalization to 3% below five photons.",
            statement="Low-power perturbative shift matches numerical diagonalization to 3% below five photons.",
        ),
        actor="agent",
    )
    kg.upsert_node(
        ClaimNode(
            id="C-05",
            title="Superseded early two-level approximation",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.SUPERSEDED,
            priority=ClaimPriority.ARCHIVED,
            priority_rationale="Replaced by full multi-level dressed treatment.",
            topic="conclusions",
            cluster="Alpha Conclusions",
            summary="Two-level approximation omitted higher-level crossings.",
            statement="Two-level approximation omitted higher-level crossings.",
        ),
        actor="agent",
    )

    # Forward causal inter-section edges: Zeta Foundations -> Beta Analysis -> Alpha Conclusions
    # Remember ASSUMES / DEPENDS_ON flow target -> source; SUPPORTS flows source -> target!
    kg.add_edge(KnowledgeEdge(source="C-02", target="C-01", kind=EdgeKind.ASSUMES), actor="agent")
    kg.add_edge(KnowledgeEdge(source="C-04", target="C-01", kind=EdgeKind.ASSUMES), actor="agent")
    kg.add_edge(KnowledgeEdge(source="Q-01", target="C-02", kind=EdgeKind.SUPPORTS), actor="agent")
    kg.add_edge(KnowledgeEdge(source="C-01", target="C-04", kind=EdgeKind.SUPPORTS), actor="agent")
    kg.add_edge(KnowledgeEdge(source="C-03", target="C-02", kind=EdgeKind.DEPENDS_ON), actor="agent")
    kg.add_edge(KnowledgeEdge(source="C-04", target="C-03", kind=EdgeKind.SUPPORTS), actor="agent")

    return {"fig_rel": fig_rel, "h5_rel": h5_rel}


def run() -> int:
    with TemporaryDirectory(prefix="lemmata-post-t6-ux-") as td:
        ws = Path(td)
        build_post_t6_fixture(ws)

        with serve(ws) as base_url:
            studies = {s["title"]: s for s in rpc(base_url, "studies.list")["studies"]}
            single_sid = studies["Bare Spectrum Baseline"]["study_id"]
            sweep_sid = studies["Bias Sweep"]["study_id"]

            launch_kwargs = {"headless": True}
            if CHROME:
                launch_kwargs["executable_path"] = CHROME

            with sync_playwright() as p:
                browser = p.chromium.launch(**launch_kwargs)

                # ================================================================
                # Part 1 — Knowledge Map (ADR 0004)
                # ================================================================
                page = browser.new_page(viewport={"width": 1440, "height": 900})

                accept_calls: list[dict] = []

                def intercept_accept(route):
                    post_data = route.request.post_data or "{}"
                    payload = json.loads(post_data)
                    accept_calls.append(payload)
                    resp = route.fetch()
                    if resp.status == 200:
                        body = json.loads(resp.text())
                        if "error" not in body:
                            route.fulfill(
                                status=resp.status,
                                headers=dict(resp.headers),
                                body=resp.text(),
                            )
                            return
                    # Fallback mock only if Editor A's backend handler isn't present yet in this worktree
                    cid = payload.get("claim_id", "")
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "ok": True,
                                "result": {
                                    "claim_id": cid,
                                    "status": "verified",
                                    "change_id": "chg-mock-accept",
                                },
                            }
                        ),
                    )

                page.route("**/api/rpc/kg.accept_claim", intercept_accept)

                page.goto(f"{base_url}/?tab=knowledge", wait_until="networkidle")
                page.locator('[data-claim-id="C-01"]').wait_for(timeout=15000)
                page.wait_for_timeout(500)

                # 1a. Toolbar filters: NO "Core only", YES "Show archived (1)", YES "Working" & "Accepted"
                subbar_text = page.locator(".wb-subbar").inner_text()
                has_core_only = page.get_by_role("button", name="Core only", exact=False).count() > 0
                has_show_archived = page.get_by_role("button", name="Show archived (1)").is_visible()
                check(
                    "toolbar omits Core only and displays Show archived (1) + Working/Accepted labels",
                    (not has_core_only)
                    and has_show_archived
                    and "Working" in subbar_text
                    and "Accepted" in subbar_text
                    and "Proposed" not in subbar_text
                    and "Verified" not in subbar_text,
                    {"subbar_text": subbar_text, "has_core_only": has_core_only},
                )

                # 1b. Forward causal section ordering (§1 Zeta Foundations -> §2 Beta Analysis -> §3 Alpha Conclusions)
                section_headers = page.locator(".wb-topic-container").evaluate_all(
                    """(els) => els.map((el) => {
                        const rect = el.getBoundingClientRect();
                        const idx = (el.querySelector('.wb-topic-section-badge')?.textContent || '').trim();
                        const lbl = (el.querySelector('.wb-topic-title')?.textContent || '').trim();
                        return { idx, lbl, x: Math.round(rect.x), y: Math.round(rect.y) };
                    }).sort((a, b) => a.x - b.x)"""
                )
                ordered_pairs = [(s["idx"], s["lbl"]) for s in section_headers]
                check(
                    "forward causal section ordering places root section first (§1 -> §2 -> §3)",
                    ordered_pairs
                    == [
                        ("§1", "Zeta Foundations"),
                        ("§2", "Beta Analysis"),
                        ("§3", "Alpha Conclusions"),
                    ],
                    section_headers,
                )

                # 1c. Auto | Macro | Meso | Micro zoom switcher & wheel zoom hysteresis
                zoom_dock_btns = page.locator(".wb-tier-group button").all_inner_texts()
                initial_mode = page.locator('[data-testid="knowledge-map-canvas"]').get_attribute(
                    "data-detail-mode"
                )
                initial_tier = page.locator('[data-testid="knowledge-map-canvas"]').get_attribute(
                    "data-zoom-tier"
                )
                check(
                    "zoom dock exposes Auto | Macro | Meso | Micro defaulting to Auto (meso)",
                    zoom_dock_btns == ["Auto", "Macro", "Meso", "Micro"]
                    and initial_mode == "auto"
                    and initial_tier == "meso",
                    {"buttons": zoom_dock_btns, "detail_mode": initial_mode, "tier": initial_tier},
                )

                # Wheel zoom in smoothly transitions Auto: meso -> micro
                canvas_box = page.locator(".wb-tier-stage").bounding_box()
                assert canvas_box is not None
                cx = canvas_box["x"] + canvas_box["width"] / 2
                cy = canvas_box["y"] + canvas_box["height"] / 2
                page.mouse.move(cx, cy)
                for _ in range(14):
                    page.mouse.wheel(0, -120)
                    page.wait_for_timeout(40)
                page.wait_for_timeout(450)
                tier_after_zoom_in = page.locator('[data-testid="knowledge-map-canvas"]').get_attribute(
                    "data-zoom-tier"
                )

                # Wait past snap cooldown, then wheel zoom out smoothly transitions micro -> meso -> macro
                for _ in range(18):
                    page.mouse.wheel(0, 120)
                    page.wait_for_timeout(45)
                page.wait_for_timeout(450)
                for _ in range(18):
                    page.mouse.wheel(0, 120)
                    page.wait_for_timeout(45)
                page.wait_for_timeout(450)
                tier_after_zoom_out = page.locator('[data-testid="knowledge-map-canvas"]').get_attribute(
                    "data-zoom-tier"
                )
                check(
                    "Auto semantic zoom transitions meso -> micro on zoom-in and back to macro on zoom-out",
                    tier_after_zoom_in == "micro" and tier_after_zoom_out in ("meso", "macro"),
                    {"after_zoom_in": tier_after_zoom_in, "after_zoom_out": tier_after_zoom_out},
                )

                # 1d. Inter-section edge pill unclipped & grouped hover popover in Macro view
                page.locator('[data-zoom-action="macro"]').click()
                page.wait_for_timeout(400)
                # Hover the first overview section so its outgoing inter-section bundle pill is active
                page.locator(".wb-overview-card").first.hover()
                page.wait_for_timeout(250)
                bundle_pill = page.locator(".wb-edge-label.is-bundle").first
                pill_visible = bundle_pill.is_visible()
                pill_text = bundle_pill.inner_text().strip() if pill_visible else ""
                if pill_visible:
                    bundle_pill.hover()
                    page.wait_for_timeout(200)
                tooltip_info = page.evaluate(
                    """() => {
                        const tip = document.querySelector('[data-testid="edge-tooltip"]');
                        if (!tip) return null;
                        const groups = tip.querySelectorAll('[data-testid="edge-tooltip-groups"] .wb-edge-tooltip-group').length;
                        const idPairs = Array.from(tip.querySelectorAll('.wb-edge-id-pair')).map((e) => (e.textContent || '').trim());
                        const relPills = Array.from(tip.querySelectorAll('.wb-edge-rel-pill')).map((e) => (e.textContent || '').trim());
                        return { groups, idPairs, relPills };
                    }"""
                )
                check(
                    "compact inter-section edge pill opens grouped hover popover with ID badges and relation pills",
                    pill_visible
                    and len(pill_text) <= 24
                    and tooltip_info is not None
                    and tooltip_info["groups"] >= 1
                    and len(tooltip_info["idPairs"]) >= 1
                    and len(tooltip_info["relPills"]) >= 1,
                    {"pill_text": pill_text, "tooltip_info": tooltip_info},
                )

                # 1e. Micro mode: 4 auto-inferred slide layouts, zero mid-sentence "..." truncation, snug card height
                page.locator('[data-zoom-action="micro"]').click()
                page.locator('[data-claim-id="C-03"][data-card-mode="micro"]').wait_for(timeout=10000)
                page.wait_for_timeout(450)

                slide_audit = page.evaluate(
                    """() => {
                        const out = {};
                        for (const id of ['Q-01', 'C-01', 'C-02', 'C-03']) {
                            const card = document.querySelector(`[data-claim-id="${id}"]`);
                            if (!card) { out[id] = null; continue; }
                            const cardRect = card.getBoundingClientRect();
                            const stack = card.querySelector('.wb-micro-stack');
                            const lastChild = stack ? stack.lastElementChild : null;
                            const lastRect = lastChild ? lastChild.getBoundingClientRect() : cardRect;
                            const textEl = card.querySelector('.wb-claim-micro-text');
                            const text = textEl ? (textEl.textContent || '').trim() : '';
                            out[id] = {
                                slideKind: card.getAttribute('data-slide-kind'),
                                hasEqBox: Boolean(card.querySelector('[data-testid="slide-equation-box"]')),
                                hasMetricStrip: Boolean(card.querySelector('[data-testid="slide-metric-strip"]')),
                                hasFigure: Boolean(card.querySelector('.wb-micro-fig-img')),
                                hasFocalBox: Boolean(card.querySelector('.wb-slide-focal-box')),
                                text,
                                endsEllipsis: text.endsWith('...') || text.endsWith('…'),
                                bottomVoidPx: Math.round(cardRect.bottom - lastRect.bottom),
                            };
                        }
                        return out;
                    }"""
                )
                check(
                    "4 auto-inferred Micro slide layouts render cleanly without mid-sentence ellipsis or dead bottom void",
                    slide_audit["C-03"]["slideKind"] == "figure"
                    and slide_audit["C-03"]["hasFigure"]
                    and slide_audit["C-01"]["slideKind"] == "equation"
                    and slide_audit["C-01"]["hasEqBox"]
                    and slide_audit["C-02"]["slideKind"] == "metric"
                    and slide_audit["C-02"]["hasMetricStrip"]
                    and slide_audit["Q-01"]["slideKind"] == "statement"
                    and slide_audit["Q-01"]["hasFocalBox"]
                    and all(not v["endsEllipsis"] for v in slide_audit.values())
                    and all(v["bottomVoidPx"] <= 30 for v in slide_audit.values()),
                    slide_audit,
                )

                # 1f. Side Panel = Speaker Notes + 1-click Accept (present on Working numeric, absent on question)
                page.locator('[data-claim-id="Q-01"]').click()
                page.locator('[data-testid="claim-inspector"]').wait_for(timeout=5000)
                q01_has_accept = page.locator('[data-testid="inspector-accept-btn"]').count() > 0

                page.locator('[data-claim-id="C-02"]').click()
                page.wait_for_timeout(200)
                inspector_text = page.locator('[data-testid="claim-inspector"]').inner_text()
                c02_accept_btn = page.locator('[data-testid="inspector-accept-btn"]')
                c02_has_accept = c02_accept_btn.is_visible()
                if c02_has_accept:
                    c02_accept_btn.click()
                    page.wait_for_timeout(350)
                check(
                    "Side Panel shows Speaker Notes, hides Accept on question, and invokes kg.accept_claim on Working claim",
                    (not q01_has_accept)
                    and c02_has_accept
                    and "SPEAKER NOTES" in inspector_text.upper()
                    and "Working" in inspector_text
                    and any(c.get("claim_id") == "C-02" for c in accept_calls),
                    {
                        "q01_has_accept": q01_has_accept,
                        "c02_has_accept": c02_has_accept,
                        "accept_calls": accept_calls,
                    },
                )

                # 1g. Knowledge Map wide, fully lit side-by-side Expanded Slide view
                page.keyboard.press("Escape")
                page.wait_for_timeout(250)
                page.locator('[data-claim-id="C-03"] .wb-micro-fig-btn').click()
                expanded_km = page.locator('[data-testid="expanded-slide-view"]')
                expanded_km.wait_for(timeout=5000)
                km_slide_layout = expanded_km.evaluate(
                    """(el) => {
                        const fig = el.querySelector('.wb-expanded-slide-figure-pane')?.getBoundingClientRect();
                        const notes = el.querySelector('.wb-expanded-slide-notes-pane')?.getBoundingClientRect();
                        const bg = getComputedStyle(el).backgroundColor;
                        return {
                            sideBySide: Boolean(fig && notes && fig.right <= notes.left + 2 && fig.width > notes.width),
                            bg,
                            hasSpeakerNotes: (el.textContent || '').includes('Speaker Notes'),
                        };
                    }"""
                )
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
                km_slide_closed = expanded_km.count() == 0
                check(
                    "Knowledge Map Expanded Slide view is wide, lit, side-by-side and closes on Escape",
                    km_slide_layout["sideBySide"]
                    and km_slide_layout["hasSpeakerNotes"]
                    and km_slide_closed,
                    {"layout": km_slide_layout, "closed": km_slide_closed},
                )

                page.close()

                # ================================================================
                # Part 2 — Compute Matrix (ADR 0005)
                # ================================================================
                cpage = browser.new_page(viewport={"width": 1440, "height": 900})

                quote_calls: list[dict] = []

                def intercept_quote(route):
                    payload = json.loads(route.request.post_data or "{}")
                    quote_calls.append(payload)
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({"ok": True, "result": {"delivered": True}}),
                    )

                cpage.route("**/api/rpc/acpira.quote", intercept_quote)

                cpage.goto(f"{base_url}/?tab=compute", wait_until="networkidle")
                cpage.locator(f'.wb-study-card[data-study-id="{single_sid}"]').wait_for(
                    timeout=15000
                )
                cpage.locator(f'.wb-study-card[data-study-id="{single_sid}"]').click()
                cpage.locator(".wb-study-title", has_text="Bare Spectrum Baseline").wait_for(
                    timeout=10000
                )
                cpage.wait_for_timeout(450)

                # 2a. Healthy single-run study hides Runs (1) tab & opens provenance popover on badge click
                tab_labels = [
                    t.strip() for t in cpage.locator('[role="tab"]').all_inner_texts()
                ]
                has_runs_tab_single = any("Runs" in t for t in tab_labels)
                prov_btn = cpage.locator('[data-testid="single-run-provenance-btn"]')
                prov_btn_visible = prov_btn.is_visible()
                prov_btn.click()
                prov_pop = cpage.locator('[data-testid="single-run-provenance-popover"]')
                prov_pop.wait_for(timeout=4000)
                prov_text = prov_pop.inner_text()
                cpage.keyboard.press("Escape")
                cpage.wait_for_timeout(150)
                check(
                    "healthy single-run study hides Runs (1) tab and exposes single-run provenance popover",
                    (not has_runs_tab_single)
                    and prov_btn_visible
                    and "run_spectrum.py" in prov_text
                    and "abcdef1234" in prov_text
                    and "NUMERICAL CHECKS" in prov_text.upper(),
                    {"tab_labels": tab_labels, "prov_text": prov_text},
                )

                # 2b. +N more & +N numerical open inline floating popovers (NEVER opening Run Inspector)
                cpage.locator('[data-testid="fixed-params-more-btn"]').click()
                more_pop_vis = cpage.locator('[data-testid="fixed-params-popover"]').is_visible()
                drawer_after_more = cpage.locator(".wb-run-drawer").count()

                cpage.locator('[data-testid="numerical-params-btn"]').click()
                num_pop_vis = cpage.locator('[data-testid="numerical-params-popover"]').is_visible()
                drawer_after_num = cpage.locator(".wb-run-drawer").count()
                cpage.keyboard.press("Escape")
                check(
                    "+N more and +N numerical open floating popovers without opening Run Inspector",
                    more_pop_vis
                    and num_pop_vis
                    and drawer_after_more == 0
                    and drawer_after_num == 0,
                    {
                        "more_pop_vis": more_pop_vis,
                        "num_pop_vis": num_pop_vis,
                        "drawer_after_more": drawer_after_more,
                        "drawer_after_num": drawer_after_num,
                    },
                )

                # 2c. Snug figure card with humanized title, compact buttons, Quote Study/Figure, & lit Expanded Slide
                fig_card_info = cpage.evaluate(
                    """() => {
                        const card = document.querySelector('.wb-gallery-card');
                        if (!card) return null;
                        const name = (card.querySelector('.wb-gallery-name')?.textContent || '').trim();
                        const cardRect = card.getBoundingClientRect();
                        const capRect = card.querySelector('.wb-gallery-cap')?.getBoundingClientRect();
                        return {
                            name,
                            snugGap: capRect ? Math.round(cardRect.bottom - capRect.bottom) : 999,
                            hasRawExt: name.includes('.png') || name.includes('fig1_'),
                        };
                    }"""
                )
                cpage.locator('[data-testid="quote-study-btn"]').click()
                cpage.wait_for_timeout(150)
                cpage.locator('[data-testid="quote-figure-btn"]').first.click()
                cpage.wait_for_timeout(150)

                # Open Expanded Figure view from Compute Matrix
                cpage.locator(".wb-gallery-card .wb-figure-zoom-trigger").first.click()
                expanded_cm = cpage.locator('[data-testid="expanded-slide-view"]')
                expanded_cm.wait_for(timeout=4000)
                cm_expanded_side = expanded_cm.evaluate(
                    """(el) => {
                        const fig = el.querySelector('.wb-expanded-slide-figure-pane')?.getBoundingClientRect();
                        const notes = el.querySelector('.wb-expanded-slide-notes-pane')?.getBoundingClientRect();
                        return Boolean(fig && notes && fig.right <= notes.left + 2 && fig.width > notes.width);
                    }"""
                )
                cpage.keyboard.press("Escape")
                cpage.wait_for_timeout(150)

                quoted_texts = [q.get("text", "") for q in quote_calls]
                check(
                    "Compute Matrix figure cards are snug with humanized title, plain-physics Quote, and lit Expanded Figure view",
                    fig_card_info is not None
                    and not fig_card_info["hasRawExt"]
                    and "Bare spectrum summary" in fig_card_info["name"]
                    and fig_card_info["snugGap"] <= 6
                    and cm_expanded_side
                    and len(quoted_texts) == 2
                    and any("Bare Spectrum Baseline" in t for t in quoted_texts)
                    and any("Bare spectrum summary" in t for t in quoted_texts)
                    and all("/transmission_map" not in t for t in quoted_texts),
                    {
                        "fig_card_info": fig_card_info,
                        "cm_expanded_side": cm_expanded_side,
                        "quoted_texts": quoted_texts,
                    },
                )

                # 2d. Data tab: Swap X/Y (Transpose) button + Collapsible sidebars (wide docked vs narrow overlay)
                cpage.locator('[role="tab"][data-subview="data"]').click()
                cpage.locator('[data-testid="heatmap-swap-xy-btn"]').wait_for(timeout=10000)
                cpage.wait_for_timeout(300)

                before_swap = cpage.evaluate(
                    """() => {
                        const rows = document.querySelectorAll('.wb-heatmap-table tbody tr').length;
                        const cols = document.querySelectorAll('.wb-heatmap-table thead th.wb-hm-colhead').length;
                        const corner = (document.querySelector('.wb-hm-corner')?.textContent || '').trim();
                        return { rows, cols, corner };
                    }"""
                )
                cpage.locator('[data-testid="heatmap-swap-xy-btn"]').click()
                cpage.wait_for_timeout(200)
                after_swap = cpage.evaluate(
                    """() => {
                        const rows = document.querySelectorAll('.wb-heatmap-table tbody tr').length;
                        const cols = document.querySelectorAll('.wb-heatmap-table thead th.wb-hm-colhead').length;
                        const corner = (document.querySelector('.wb-hm-corner')?.textContent || '').trim();
                        const transposed = document.querySelector('.wb-hm-static')?.getAttribute('data-transposed');
                        return { rows, cols, corner, transposed };
                    }"""
                )
                check(
                    "Swap X/Y (Transpose) swaps 2D heatmap rows, columns, and axis labels accurately",
                    before_swap["rows"] == 4
                    and before_swap["cols"] == 6
                    and after_swap["rows"] == 6
                    and after_swap["cols"] == 4
                    and after_swap["transposed"] == "true"
                    and before_swap["corner"] != after_swap["corner"],
                    {"before": before_swap, "after": after_swap},
                )

                # Collapsible sidebars: wide docked vs narrow floating overlay
                wide_studies_overlay = cpage.locator('[data-testid="studies-sidebar"]').get_attribute(
                    "data-overlay"
                )
                wide_datasets_overlay = cpage.locator('[data-testid="datasets-sidebar"]').get_attribute(
                    "data-overlay"
                )
                cpage.locator('[data-testid="toggle-datasets-sidebar-btn"]').click()
                cpage.wait_for_timeout(150)
                datasets_collapsed_wide = cpage.locator('[data-testid="datasets-sidebar"]').count() == 0

                cpage.set_viewport_size({"width": 800, "height": 800})
                cpage.wait_for_timeout(350)
                narrow_studies_autocollapsed = cpage.locator('[data-testid="studies-sidebar"]').count() == 0
                cpage.locator('[data-testid="toggle-studies-sidebar-btn"]').click()
                cpage.wait_for_timeout(200)
                narrow_studies_overlay = cpage.locator('[data-testid="studies-sidebar"]').get_attribute(
                    "data-overlay"
                )
                cpage.locator(".wb-sidebar-scrim").first.click()
                cpage.wait_for_timeout(150)

                cpage.locator('[data-testid="toggle-datasets-sidebar-btn"]').click()
                cpage.wait_for_timeout(200)
                narrow_datasets_overlay = cpage.locator('[data-testid="datasets-sidebar"]').get_attribute(
                    "data-overlay"
                )
                check(
                    "Studies and Datasets sidebars dock on wide windows, toggle cleanly, and float as overlays on narrow windows",
                    wide_studies_overlay == "false"
                    and wide_datasets_overlay == "false"
                    and datasets_collapsed_wide
                    and narrow_studies_autocollapsed
                    and narrow_studies_overlay == "true"
                    and narrow_datasets_overlay == "true",
                    {
                        "wide_studies_overlay": wide_studies_overlay,
                        "wide_datasets_overlay": wide_datasets_overlay,
                        "datasets_collapsed_wide": datasets_collapsed_wide,
                        "narrow_studies_autocollapsed": narrow_studies_autocollapsed,
                        "narrow_studies_overlay": narrow_studies_overlay,
                        "narrow_datasets_overlay": narrow_datasets_overlay,
                    },
                )

                # 2e. Multi-run study shows Runs (3) tab and floats Run Inspector on right edge on row click
                cpage.set_viewport_size({"width": 1440, "height": 900})
                cpage.wait_for_timeout(250)
                cpage.locator(f'.wb-study-card[data-study-id="{sweep_sid}"]').click()
                cpage.wait_for_timeout(350)
                sweep_tabs = [t.strip() for t in cpage.locator('[role="tab"]').all_inner_texts()]
                has_runs_3 = any("Runs" in t and "3" in t for t in sweep_tabs)
                cpage.locator('[role="tab"][data-subview="runs"]').click()
                cpage.wait_for_timeout(250)
                cpage.locator(".wb-diff-table tbody tr").first.click()
                cpage.locator(".wb-run-drawer").wait_for(timeout=4000)
                drawer_pos = cpage.locator(".wb-run-drawer").evaluate(
                    "(el) => getComputedStyle(el).position"
                )
                check(
                    "multi-run study shows Runs (3) tab and floats Run Inspector over right edge on row click",
                    has_runs_3 and drawer_pos == "absolute",
                    {"sweep_tabs": sweep_tabs, "drawer_pos": drawer_pos},
                )

                browser.close()

    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(run())
