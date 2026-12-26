"""Browser regression tests for Trial 7 -> Trial 8 Webview UI fixes (Knowledge Map & Compute Matrix).

Covers:
  1. Micro slide `metric` callouts:
     - `assumption` claims never receive a `metric` strip (always use ADR 0004 Statement focal box,
       even when mentioning an out-of-scope example like `n = 21`).
     - Complete `$...$` equations like `$g_{01}/2\\pi = 0.10\\text{ GHz}$` never scrape partial
       LaTeX macro tokens (`pi = 0.10`); the full physical equation renders cleanly.
     - Bare parameter/precondition equalities (`$n_g = 0$`, `$E_J/E_C = 50$`, `$N_{\\mathrm{cut}} = 80$`)
       never override genuine outcome contrasts (`15.2% → 25.0%`) or outcome bounds (`$n \\le 20$`),
       and claims with only bare preconditions fall back cleanly to `'statement'` slide layout.
  2. Zero mid-sentence `"..."` / `"…"` truncation on long LaTeX-heavy Micro slide punchlines
     (including recovery when a legacy backend sends a truncated summary while `statement` is full),
     with snug card sizing and zero card-to-card overlaps.
  3. Continuous live auto-fit on multi-stage Knowledge Map growth (`1 -> 3 -> 8` nodes across
     `1 -> 2 -> 3` sections): all sections stay automatically inside the visible viewport without
     clicking `Fit`, and auto-fit pauses cleanly once the user manually pans or zooms.
  4. `ExpandedSlideView` deduplicates Para 1 in `Speaker Notes`:
     - Multi-paragraph figure claim shows punchline once and renders only Para 2+ in Speaker Notes.
     - Single-paragraph figure claim identical to punchline shows punchline cleanly without
       repeating it verbatim in Speaker Notes.
  5. Healthy single-simulation study with 2 superseded `--plot-only` wrapper runs
     (`run_count=3, superseded_wrapper_count=2, effective_run_count=1`, tested both with explicit
     `effective_run_count` and with `effective_run_count` omitted for local fallback) hides the
     `Runs` tab and renders the interactive `Converged · 1 run` provenance popover pointing at the
     primary verified run (not an empty wrapper run).

Run with: uv run python tests/browser_trial7_regressions.py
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
    close_studies_flyout,
    emit,
    open_studies_flyout,
    rpc,
    serve,
)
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


PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360f8cf0000000501015b7528b70000000049454e44ae426082"
)


def build_slides_and_studies_fixture(ws: Path) -> dict[str, str]:
    runs_dir = ws / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    fig_multi = "runs/fig_multi_para.png"
    fig_single = "runs/fig_single_para.png"
    (ws / fig_multi).write_bytes(PNG_1X1)
    (ws / fig_single).write_bytes(PNG_1X1)

    sim_script = "runs/run_solver_stage.py"
    (ws / sim_script).write_text("# primary verified simulation script\n", encoding="utf-8")

    h5_rel = "runs/solver_stage_out.h5"
    with h5py.File(ws / h5_rel, "w") as h5:
        x = np.linspace(1.0, 5.0, 20)
        h5.create_dataset("/drive_grid", data=x)
        h5.create_dataset("/response_curve", data=np.exp(-0.3 * x))

    store = LemmataRunStore(ws)
    conv_checks = [
        ToleranceCheck(
            name="convergence_basis_truncation",
            value=4.1e-8,
            tolerance=1e-6,
            status="pass",
            detail="Converged across doubled Hilbert space cutoff",
        ),
        ToleranceCheck(
            name="hermiticity_residual",
            value=2.0e-15,
            tolerance=1e-12,
            status="pass",
            detail="Machine precision",
        ),
    ]

    # Study 1: Healthy single-simulation study + 2 empty --plot-only wrapper runs
    # (1 verified simulation run + 2 wrapper runs -> effective_run_count = 1).
    # Place an empty wrapper run FIRST chronologically to ensure the provenance popover
    # picks the primary verified simulation run (never runs[0] blindly!).
    store.log_run(
        RunCard(
            run_id="wrap-pre-01",
            name="plot-polish-pass-1",
            tags=["study:Wrapped Converged Study"],
            status=RunStatus.SUCCESS,
            overall_health="unverified",
            started_at="2026-12-25T09:58:00Z",
            runtime_seconds=0.8,
            parameters=ParameterSplit(physical={}, numerical={}),
            observables={},
            health_checks=[],
            figures=[fig_multi],
            source_files=[sim_script],
            data_files=[],
        )
    )
    store.log_run(
        RunCard(
            run_id="sim-verified-01",
            name="primary-converged-simulation",
            tags=["study:Wrapped Converged Study"],
            status=RunStatus.SUCCESS,
            overall_health="pass",
            started_at="2026-12-25T10:00:00Z",
            runtime_seconds=42.5,
            logic_hash="9f8e7d6c5b4a3210",
            host="compute-node-07",
            scientific_intent="Verify basis-converged response across the target drive band.",
            parameters=ParameterSplit(
                physical={"coupling_ghz": 0.12, "detuning_ghz": 1.65},
                numerical={"n_cut": 64, "n_phot": 32},
            ),
            observables={"peak_shift_mhz": -2.41},
            primary_observable="peak_shift_mhz",
            health_checks=conv_checks,
            figures=[fig_multi],
            source_files=[sim_script],
            data_files=[h5_rel],
        )
    )
    store.log_run(
        RunCard(
            run_id="wrap-post-02",
            name="plot-polish-pass-2",
            tags=["study:Wrapped Converged Study"],
            status=RunStatus.SUCCESS,
            overall_health="unverified",
            started_at="2026-12-25T10:03:00Z",
            runtime_seconds=0.9,
            parameters=ParameterSplit(physical={}, numerical={}),
            observables={},
            health_checks=[],
            figures=[fig_multi],
            source_files=[sim_script],
            data_files=[],
        )
    )

    # Knowledge Graph testing all Micro slide & ExpandedSlideView regressions
    kg = KnowledgeGraphEngine(ws)

    # 1. Assumption mentioning `n = 21` -> MUST be `statement` (never `metric`!)
    kg.upsert_node(
        ClaimNode(
            id="C-ASSUMP",
            title="Single-mode truncation excludes isolated high-order crossings",
            kind=ClaimKind.ASSUMPTION,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="model",
            cluster="Model Assumptions",
            summary=(
                "The reduced model holds below the multiphoton threshold; out-of-scope isolated "
                "needles such as n = 21 are excluded from the baseline assumption."
            ),
            statement=(
                "The reduced model holds below the multiphoton threshold; out-of-scope isolated "
                "needles such as n = 21 are excluded from the baseline assumption."
            ),
        ),
        actor="agent",
    )

    # 2. Math-span physical equation `$g_{01}/2\pi = 0.10\text{ GHz}$` -> NEVER `pi = 0.10`!
    kg.upsert_node(
        ClaimNode(
            id="C-MATH-EQ",
            title="Calibrated charge-coupling sets the baseline dispersive scale",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="model",
            cluster="Model Assumptions",
            summary=(
                "Matching the dressed matrix element fixes the coupling at "
                "$g_{01}/2\\pi = 0.10\\text{ GHz}$ across the operating window."
            ),
            statement=(
                "Matching the dressed matrix element fixes the coupling at "
                "$g_{01}/2\\pi = 0.10\\text{ GHz}$ across the operating window."
            ),
        ),
        actor="agent",
    )

    # 3. Precondition `$n_g = 0$` + `$E_J/E_C = 50$` WITH outcome contrast `15.2% → 25.0%`
    kg.upsert_node(
        ClaimNode(
            id="C-CONTRAST",
            title="Optimized pulse shaping widens usable contrast across the operating band",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="results",
            cluster="Primary Results",
            summary=(
                "Evaluated at $n_g = 0$ and $E_J/E_C = 50$ with $N_{\\mathrm{cut}} = 80$, "
                "usable separation rises from 15.2% → 25.0% without inducing leakage."
            ),
            statement=(
                "Evaluated at $n_g = 0$ and $E_J/E_C = 50$ with $N_{\\mathrm{cut}} = 80$, "
                "usable separation rises from 15.2% → 25.0% without inducing leakage."
            ),
            regime={"n_g": 0.0, "E_J_over_E_C": 50.0, "N_cut": 80},
        ),
        actor="agent",
    )

    # 4. ONLY bare preconditions (`$n_g = 0$`, `$E_J/E_C = 50$`, `$N_{\mathrm{cut}} = 80$`) -> MUST fall back to `statement`!
    kg.upsert_node(
        ClaimNode(
            id="C-PRECOND-ONLY",
            title="Baseline symmetry point removes leading odd-order dispersion",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            topic="results",
            cluster="Primary Results",
            summary=(
                "At $n_g = 0$, $E_J/E_C = 50$, and $N_{\\mathrm{cut}} = 80$, parity selection rules "
                "suppress all odd-order hybridization channels by construction."
            ),
            statement=(
                "At $n_g = 0$, $E_J/E_C = 50$, and $N_{\\mathrm{cut}} = 80$, parity selection rules "
                "suppress all odd-order hybridization channels by construction."
            ),
            regime={"n_g": 0.0, "E_J_over_E_C": 50.0},
        ),
        actor="agent",
    )

    # 5. Long LaTeX-heavy 1-sentence slide punchline (>280 raw LaTeX chars, ~180 visible chars)
    #    -> ZERO `"..."` / `"…"` truncation, full physical equation extracted (never `n_g = 0` or `N_cut = 80`)!
    long_latex_sentence = (
        "At $n_g = 0$ and $N_{\\mathrm{cut}} = 80$, non-RWA Floquet tracking across "
        "$\\omega_r/2\\pi \\in [7.20, 7.375]\\text{ GHz}$ confirms the dressed branch stays "
        "adiabatically isolated for $n \\le 20$ with dispersive shift "
        "$|\\chi_1|/2\\pi = 2.41\\text{ MHz}$ and Purcell lifetime $T_{1,P} = 37.7\\,\\mu\\text{s}$ "
        "throughout the certified operating window."
    )
    kg.upsert_node(
        ClaimNode(
            id="C-LONG-LATEX",
            title="Certified adiabatic operating ceiling under dense non-RWA Floquet tracking",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="results",
            cluster="Primary Results",
            summary=long_latex_sentence,
            statement=long_latex_sentence,
        ),
        actor="agent",
    )

    # 5b. Outcome bound (`$n \le 20$`) alongside bare precondition `$n_g = 0$` -> extracts bound `n <= 20`
    kg.upsert_node(
        ClaimNode(
            id="C-BOUND",
            title="Adiabatic branch remains crossing-free across the target photon range",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            topic="results",
            cluster="Primary Results",
            summary="Evaluated at $n_g = 0$ and $N_{\\mathrm{cut}} = 80$, branch tracking stays adiabatic for $n \\le 20$.",
            statement="Evaluated at $n_g = 0$ and $N_{\\mathrm{cut}} = 80$, branch tracking stays adiabatic for $n \\le 20$.",
        ),
        actor="agent",
    )

    # 6. Multi-paragraph figure claim -> ExpandedSlideView must NOT repeat Para 1 in Speaker Notes
    kg.upsert_node(
        ClaimNode(
            id="C-FIG-MULTI",
            title="Multi-paragraph figure claim deduplicates opening punchline",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.CORE,
            topic="conclusions",
            cluster="Synthesis",
            summary="Opening headline finding summarizing the primary figure behavior.",
            statement=(
                "Opening headline finding summarizing the primary figure behavior.\n\n"
                "Detailed speaker-note methodology explaining the residual budget and secondary sensitivity."
            ),
            artifacts=[ArtifactRef(file=fig_multi, role="figure", label="Multi-para figure")],
        ),
        actor="agent",
    )

    # 7. Single-paragraph figure claim identical to punchline -> ExpandedSlideView omits duplicate Speaker Notes
    kg.upsert_node(
        ClaimNode(
            id="C-FIG-SINGLE",
            title="Single-paragraph figure claim omits redundant Speaker Notes",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            topic="conclusions",
            cluster="Synthesis",
            summary="Single concise paragraph that serves as both punchline and full statement.",
            statement="Single concise paragraph that serves as both punchline and full statement.",
            artifacts=[ArtifactRef(file=fig_single, role="figure", label="Single-para figure")],
        ),
        actor="agent",
    )

    # 8. Secondary claim sharing `fig_multi` with core `C-FIG-MULTI` -> deduplicates inline thumbnail on canvas
    kg.upsert_node(
        ClaimNode(
            id="C-FIG-SHARED",
            title="Secondary claim reusing the primary figure avoids duplicate thumbnail",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            topic="conclusions",
            cluster="Synthesis",
            summary="Points to the secondary panel trend without repeating the same inline thumbnail.",
            statement="Points to the secondary panel trend without repeating the same inline thumbnail.",
            artifacts=[ArtifactRef(file=fig_multi, role="figure", label="Shared multi-para figure")],
        ),
        actor="agent",
    )

    # Connect clusters causally so layout stays crisp
    kg.add_edge(KnowledgeEdge(source="C-CONTRAST", target="C-ASSUMP", kind=EdgeKind.ASSUMES), actor="agent")
    kg.add_edge(KnowledgeEdge(source="C-LONG-LATEX", target="C-MATH-EQ", kind=EdgeKind.ASSUMES), actor="agent")
    kg.add_edge(KnowledgeEdge(source="C-FIG-MULTI", target="C-CONTRAST", kind=EdgeKind.DEPENDS_ON), actor="agent")
    kg.add_edge(KnowledgeEdge(source="C-FIG-SINGLE", target="C-LONG-LATEX", kind=EdgeKind.DEPENDS_ON), actor="agent")
    kg.add_edge(KnowledgeEdge(source="C-FIG-SHARED", target="C-FIG-MULTI", kind=EdgeKind.DEPENDS_ON), actor="agent")

    return {"fig_multi": fig_multi, "fig_single": fig_single}


def seed_stage_1_graph(ws: Path) -> None:
    kg = KnowledgeGraphEngine(ws)
    kg.upsert_node(
        ClaimNode(
            id="G-01",
            title="Root question framing the operating regime",
            kind=ClaimKind.QUESTION,
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            topic="stage1",
            cluster="Stage 1 Foundations",
            statement="Determine the safe operating window across the coupled parameter space.",
        ),
        actor="agent",
    )


def grow_to_stage_2_graph(ws: Path) -> None:
    kg = KnowledgeGraphEngine(ws)
    for cid, title, cluster in [
        ("G-02", "Bare eigensystem calibration confirms transition spacing", "Stage 1 Foundations"),
        ("G-03", "Perturbative dispersive shift matches coupled diagonalization", "Stage 2 Perturbative"),
    ]:
        kg.upsert_node(
            ClaimNode(
                id=cid,
                title=title,
                kind=ClaimKind.NUMERIC,
                status=EpistemicStatus.VERIFIED,
                priority=ClaimPriority.CORE,
                topic=cluster.lower().replace(" ", "_"),
                cluster=cluster,
                statement=f"{title}.",
            ),
            actor="agent",
        )
    kg.add_edge(KnowledgeEdge(source="G-02", target="G-01", kind=EdgeKind.SUPPORTS), actor="agent")
    kg.add_edge(KnowledgeEdge(source="G-03", target="G-02", kind=EdgeKind.DEPENDS_ON), actor="agent")


def grow_to_stage_3_graph(ws: Path) -> None:
    kg = KnowledgeGraphEngine(ws)
    additions = [
        ("G-04", "Non-RWA dressing narrows residual avoided-crossing gaps", "Stage 2 Perturbative"),
        ("G-05", "Continuous resonance-sheet tracking bounds multiphoton leakage", "Stage 3 Certification"),
        ("G-06", "Primary spectral window suppresses multi-MHz resonances", "Stage 3 Certification"),
        ("G-07", "Purcell decay budget preserves readout fidelity margin", "Stage 3 Certification"),
        ("G-08", "Secondary operating point remains bounded at modest drive", "Stage 3 Certification"),
    ]
    for cid, title, cluster in additions:
        kg.upsert_node(
            ClaimNode(
                id=cid,
                title=title,
                kind=ClaimKind.NUMERIC,
                status=EpistemicStatus.VERIFIED,
                priority=ClaimPriority.CORE,
                topic=cluster.lower().replace(" ", "_"),
                cluster=cluster,
                statement=f"{title}.",
            ),
            actor="agent",
        )
    for src, dst in [
        ("G-04", "G-03"),
        ("G-05", "G-04"),
        ("G-06", "G-05"),
        ("G-07", "G-05"),
        ("G-08", "G-04"),
    ]:
        kg.add_edge(KnowledgeEdge(source=src, target=dst, kind=EdgeKind.DEPENDS_ON), actor="agent")


def grow_one_extra_node(ws: Path) -> None:
    kg = KnowledgeGraphEngine(ws)
    kg.upsert_node(
        ClaimNode(
            id="G-09",
            title="Late synthesis claim added after manual user pan",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.VERIFIED,
            priority=ClaimPriority.SUPPORTING,
            topic="stage3",
            cluster="Stage 3 Certification",
            statement="Added after manual user zoom to confirm auto-fit stops.",
        ),
        actor="agent",
    )
    kg.add_edge(KnowledgeEdge(source="G-09", target="G-06", kind=EdgeKind.SUPPORTS), actor="agent")


def all_nodes_and_sections_visible(page, node_ids: list[str], expected_sections: int) -> tuple[bool, dict]:
    stage_box = page.locator(".react-flow").bounding_box()
    card_boxes = {
        cid: page.locator(f'[data-claim-id="{cid}"]').bounding_box()
        for cid in node_ids
    }
    section_boxes = page.locator(".wb-topic-container").evaluate_all(
        """(els) => els.map((el) => {
            const r = el.getBoundingClientRect();
            return {
                title: (el.querySelector('.wb-topic-title')?.textContent || '').trim(),
                x: r.x, y: r.y, width: r.width, height: r.height,
            };
        })"""
    )
    margin = 16
    nodes_ok = bool(stage_box) and all(
        b is not None
        and b["x"] >= stage_box["x"] - margin
        and b["y"] >= stage_box["y"] - margin
        and b["x"] + b["width"] <= stage_box["x"] + stage_box["width"] + margin
        and b["y"] + b["height"] <= stage_box["y"] + stage_box["height"] + margin
        for b in card_boxes.values()
    )
    sections_ok = (
        bool(stage_box)
        and len(section_boxes) == expected_sections
        and all(
            b["x"] >= stage_box["x"] - margin
            and b["y"] >= stage_box["y"] - margin
            and b["x"] + b["width"] <= stage_box["x"] + stage_box["width"] + margin
            and b["y"] + b["height"] <= stage_box["y"] + stage_box["height"] + margin
            for b in section_boxes
        )
    )
    return (nodes_ok and sections_ok), {
        "stage": stage_box,
        "section_count": len(section_boxes),
        "sections": section_boxes,
        "nodes_ok": nodes_ok,
        "sections_ok": sections_ok,
    }


def run() -> int:
    launch_kwargs = {"headless": True}
    if CHROME:
        launch_kwargs["executable_path"] = CHROME

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)

        # ====================================================================
        # Part 1 — Micro Slide Metric Callouts, Zero-Truncation Punchlines,
        #          ExpandedSlideView Para-1 Deduplication, & Wrapped Single-Run Study
        # ====================================================================
        with TemporaryDirectory(prefix="lemmata-trial7-slides-") as td:
            ws = Path(td)
            build_slides_and_studies_fixture(ws)

            with serve(ws) as base_url:
                studies = {s["title"]: s for s in rpc(base_url, "studies.list")["studies"]}
                wrapped_sid = studies["Wrapped Converged Study"]["study_id"]

                page = browser.new_page(viewport={"width": 1440, "height": 900})
                page.goto(f"{base_url}/?tab=knowledge", wait_until="networkidle")
                page.locator('[data-claim-id="C-ASSUMP"]').wait_for(timeout=15000)
                page.wait_for_timeout(450)

                # Switch to Micro mode so all slide templates & punchlines render
                page.locator('[data-zoom-action="micro"]').click()
                page.locator('[data-claim-id="C-LONG-LATEX"][data-card-mode="micro"]').wait_for(
                    timeout=10000
                )
                page.wait_for_timeout(550)

                # 1a. Audit all Micro slide classifications, metric strip text, truncation, and overlap
                micro_audit = page.evaluate(
                    """() => {
                        const ids = [
                            'C-ASSUMP', 'C-MATH-EQ', 'C-CONTRAST',
                            'C-PRECOND-ONLY', 'C-LONG-LATEX', 'C-BOUND',
                            'C-FIG-MULTI', 'C-FIG-SINGLE', 'C-FIG-SHARED'
                        ];
                        const cards = {};
                        const rects = [];
                        for (const id of ids) {
                            const el = document.querySelector(`[data-claim-id="${id}"]`);
                            if (!el) { cards[id] = null; continue; }
                            const rect = el.getBoundingClientRect();
                            rects.push({ id, rect });
                            const metricEl = el.querySelector('[data-testid="slide-metric-strip"]');
                            const textEl = el.querySelector('.wb-claim-micro-text');
                            const text = textEl ? (textEl.textContent || '').replace(/\\s+/g, ' ').trim() : '';
                            const textStyle = textEl ? getComputedStyle(textEl) : null;
                            const stack = el.querySelector('.wb-micro-stack');
                            const lastChild = stack ? stack.lastElementChild : null;
                            const lastRect = lastChild ? lastChild.getBoundingClientRect() : rect;
                            cards[id] = {
                                slideKind: el.getAttribute('data-slide-kind'),
                                hasFocalBox: Boolean(el.querySelector('.wb-slide-focal-box')),
                                metricText: metricEl ? (metricEl.textContent || '').replace(/\\s+/g, ' ').trim() : null,
                                metricHasKatex: Boolean(metricEl && metricEl.querySelector('.katex')),
                                punchlineText: text,
                                endsEllipsis: text.endsWith('...') || text.endsWith('…'),
                                containsEllipsis: text.includes('…') || text.includes('...'),
                                lineClamp: textStyle ? textStyle.webkitLineClamp : null,
                                overflow: textStyle ? textStyle.overflow : null,
                                bottomVoidPx: Math.round(rect.bottom - lastRect.bottom),
                            };
                        }
                        const overlaps = [];
                        for (let i = 0; i < rects.length; i++) {
                            for (let j = i + 1; j < rects.length; j++) {
                                const a = rects[i].rect;
                                const b = rects[j].rect;
                                const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left);
                                const oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
                                if (ox > 2 && oy > 2) {
                                    overlaps.push([rects[i].id, rects[j].id, Math.round(ox), Math.round(oy)]);
                                }
                            }
                        }
                        return { cards, overlaps };
                    }"""
                )

                cards = micro_audit["cards"]

                # Check 1: Assumption never gets a metric pill (`n = 21` bug fixed)
                check(
                    "assumption claim uses statement focal box and never extracts n = 21 metric pill",
                    cards["C-ASSUMP"]["slideKind"] == "statement"
                    and cards["C-ASSUMP"]["hasFocalBox"]
                    and cards["C-ASSUMP"]["metricText"] is None,
                    cards["C-ASSUMP"],
                )

                # Check 2: `$g_{01}/2\pi = 0.10\text{ GHz}$` never extracts `pi = 0.10`
                math_metric = cards["C-MATH-EQ"]["metricText"] or ""
                check(
                    "math-span equation preserves full LHS and never extracts partial 'pi = 0.10'",
                    cards["C-MATH-EQ"]["slideKind"] == "metric"
                    and cards["C-MATH-EQ"]["metricHasKatex"]
                    and "pi = 0.10" not in math_metric.lower()
                    and "0.10" in math_metric
                    and "GHz" in math_metric
                    and "g" in math_metric,
                    cards["C-MATH-EQ"],
                )

                # Check 3: Precondition `$n_g = 0$` never overrides outcome contrast `15.2% → 25.0%`
                contrast_metric = cards["C-CONTRAST"]["metricText"] or ""
                check(
                    "precondition n_g = 0 and E_J/E_C = 50 never override outcome contrast 15.2% -> 25.0%",
                    cards["C-CONTRAST"]["slideKind"] == "metric"
                    and "15.2%" in contrast_metric
                    and "25.0%" in contrast_metric
                    and "n_g" not in contrast_metric
                    and "50" not in contrast_metric,
                    cards["C-CONTRAST"],
                )

                # Check 4: Precondition-only claim falls back cleanly to `'statement'` slide layout
                check(
                    "claim with only bare parameter preconditions falls back cleanly to statement slide",
                    cards["C-PRECOND-ONLY"]["slideKind"] == "statement"
                    and cards["C-PRECOND-ONLY"]["hasFocalBox"]
                    and cards["C-PRECOND-ONLY"]["metricText"] is None,
                    cards["C-PRECOND-ONLY"],
                )

                # Check 5: Long LaTeX-heavy 1-sentence punchline renders completely with ZERO "..."/"…",
                # extracts full physical equation with units (never `n_g = 0` or `N_cut = 80`), and has zero card overlaps
                long_card = cards["C-LONG-LATEX"]
                long_metric = long_card["metricText"] or ""
                check(
                    "long LaTeX-heavy 1-sentence slide punchline renders completely without ellipsis or overlaps",
                    long_card["slideKind"] == "metric"
                    and "n_g" not in long_metric
                    and "80" not in long_metric
                    and "2.41" in long_metric
                    and "MHz" in long_metric
                    and not long_card["endsEllipsis"]
                    and not long_card["containsEllipsis"]
                    and "throughout the certified operating window." in long_card["punchlineText"]
                    and long_card["overflow"] == "visible"
                    and len(micro_audit["overlaps"]) == 0,
                    {"long_card": long_card, "overlaps": micro_audit["overlaps"]},
                )

                # Check 5b: Outcome bound (`n <= 20`) extracted cleanly over bare preconditions (`n_g = 0`, `N_cut = 80`)
                bound_card = cards["C-BOUND"]
                bound_metric = bound_card["metricText"] or ""
                check(
                    "outcome bound n <= 20 extracted cleanly over bare preconditions n_g = 0 and N_cut = 80",
                    bound_card["slideKind"] == "metric"
                    and "n_g" not in bound_metric
                    and "80" not in bound_metric
                    and "20" in bound_metric
                    and ("≤" in bound_metric or "<=" in bound_metric),
                    bound_card,
                )

                # Check 5c: Shared figure PNG is deduplicated on Micro canvas (core owner keeps Figure slide;
                # secondary claim falls back to non-figure slide without rendering a duplicate inline thumbnail)
                fig_owner = cards["C-FIG-MULTI"]
                fig_shared = cards["C-FIG-SHARED"]
                shared_has_fig_btn = (
                    page.locator('[data-claim-id="C-FIG-SHARED"] .wb-micro-fig-btn').count() > 0
                )
                check(
                    "shared figure PNG renders once on primary owner and falls back cleanly on secondary claim",
                    fig_owner["slideKind"] == "figure"
                    and fig_shared["slideKind"] != "figure"
                    and not shared_has_fig_btn,
                    {
                        "fig_owner": fig_owner,
                        "fig_shared": fig_shared,
                        "shared_has_fig_btn": shared_has_fig_btn,
                    },
                )

                # 1b. ExpandedSlideView Para-1 deduplication — multi-paragraph claim
                page.locator('[data-claim-id="C-FIG-MULTI"] .wb-micro-fig-btn').click()
                expanded = page.locator('[data-testid="expanded-slide-view"]')
                expanded.wait_for(timeout=5000)
                multi_dedupe = expanded.evaluate(
                    """(el) => {
                        const punch = (el.querySelector('.wb-expanded-slide-punchline')?.textContent || '').trim();
                        const notesSection = el.querySelector('.wb-expanded-slide-notes-section');
                        const notesText = (el.querySelector('.wb-expanded-slide-notes-content')?.textContent || '').trim();
                        return { punch, hasNotesSection: Boolean(notesSection), notesText };
                    }"""
                )
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
                check(
                    "ExpandedSlideView strips duplicated Para 1 from Speaker Notes while keeping Para 2",
                    "Opening headline finding" in multi_dedupe["punch"]
                    and multi_dedupe["hasNotesSection"]
                    and "Opening headline finding" not in multi_dedupe["notesText"]
                    and "Detailed speaker-note methodology" in multi_dedupe["notesText"],
                    multi_dedupe,
                )

                # 1c. ExpandedSlideView Para-1 deduplication — single-paragraph identical claim
                page.locator('[data-claim-id="C-FIG-SINGLE"] .wb-micro-fig-btn').click()
                expanded.wait_for(timeout=5000)
                single_dedupe = expanded.evaluate(
                    """(el) => {
                        const punch = (el.querySelector('.wb-expanded-slide-punchline')?.textContent || '').trim();
                        const notesSection = el.querySelector('.wb-expanded-slide-notes-section');
                        return { punch, hasNotesSection: Boolean(notesSection) };
                    }"""
                )
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
                check(
                    "ExpandedSlideView omits redundant Speaker Notes when statement has only 1 paragraph identical to punchline",
                    "Single concise paragraph" in single_dedupe["punch"]
                    and not single_dedupe["hasNotesSection"],
                    single_dedupe,
                )
                page.close()

                # ================================================================
                # Part 2 — Compute Matrix: Healthy Single-Run Study with 2 Superseded
                #          `--plot-only` Wrapper Runs (run_count=3, superseded_wrapper_count=2,
                #          effective_run_count=1)
                # ================================================================
                for mode_name, strip_effective_field in [
                    ("explicit effective_run_count=1", False),
                    ("local fallback when effective_run_count omitted", True),
                ]:
                    cpage = browser.new_page(viewport={"width": 1440, "height": 900})

                    def patch_study_payload(route, omit_eff=strip_effective_field):
                        resp = route.fetch()
                        body = json.loads(resp.text())
                        res = body.get("result")
                        if isinstance(res, dict):
                            targets = res.get("studies") if isinstance(res.get("studies"), list) else [res]
                            for st in targets:
                                if not isinstance(st, dict):
                                    continue
                                if st.get("study_id") != wrapped_sid:
                                    continue
                                st["run_count"] = 3
                                st["superseded_wrapper_count"] = 2
                                st["superseded_failed_count"] = 0
                                st["converged_count"] = 1
                                st["passed_count"] = 1
                                st["overall_health"] = "pass"
                                if omit_eff:
                                    st.pop("effective_run_count", None)
                                else:
                                    st["effective_run_count"] = 1
                        route.fulfill(
                            status=resp.status,
                            headers=dict(resp.headers),
                            body=json.dumps(body),
                        )

                    cpage.route("**/api/rpc/studies.list", patch_study_payload)
                    cpage.route("**/api/rpc/studies.detail", patch_study_payload)

                    cpage.goto(f"{base_url}/?tab=compute&study={wrapped_sid}", wait_until="networkidle")
                    cpage.locator('[data-testid="single-run-provenance-btn"]').wait_for(timeout=15000)
                    cpage.wait_for_timeout(350)

                    subtabs = cpage.locator(".wb-subtab").all_inner_texts()
                    has_runs_tab = any(t.strip().startswith("Runs") for t in subtabs)
                    has_sweep_tab = any(t.strip().startswith("Sweep") for t in subtabs)
                    open_studies_flyout(cpage)
                    sidebar_card_text = cpage.locator(f'[data-study-id="{wrapped_sid}"]').inner_text()
                    close_studies_flyout(cpage)
                    prov_btn = cpage.locator('[data-testid="single-run-provenance-btn"]')
                    prov_btn_text = prov_btn.inner_text().strip()
                    prov_btn.click()
                    popover = cpage.locator('[data-testid="single-run-provenance-popover"]')
                    popover.wait_for(timeout=5000)
                    popover_text = popover.inner_text()

                    check(
                        f"wrapped single-simulation study hides Runs tab and shows Converged · 1 run provenance ({mode_name})",
                        (not has_runs_tab)
                        and (not has_sweep_tab)
                        and ("1 run" in sidebar_card_text)
                        and ("Converged" in prov_btn_text or "Passed" in prov_btn_text)
                        and ("1 run" in prov_btn_text)
                        and ("9f8e7d6c5b" in popover_text)
                        and ("compute-node-07" in popover_text)
                        and ("42s" in popover_text or "43s" in popover_text)
                        and ("run_solver_stage.py" in popover_text),
                        {
                            "subtabs": subtabs,
                            "sidebar_card_text": sidebar_card_text,
                            "prov_btn_text": prov_btn_text,
                            "popover_text": popover_text,
                        },
                    )
                    cpage.close()

        # ====================================================================
        # Part 3 — Continuous Live Auto-Fit on Multi-Stage Growth
        #          (1 -> 3 -> 8 nodes across 1 -> 2 -> 3 clusters)
        # ====================================================================
        with TemporaryDirectory(prefix="lemmata-trial7-autofit-") as td_grow:
            ws_grow = Path(td_grow)
            seed_stage_1_graph(ws_grow)

            with serve(ws_grow) as grow_url:
                gpage = browser.new_page(viewport={"width": 1440, "height": 900})
                gpage.goto(f"{grow_url}/?tab=knowledge", wait_until="networkidle")
                gpage.locator('[data-claim-id="G-01"]').wait_for(timeout=15000)
                gpage.wait_for_timeout(450)
                vp_stage1 = gpage.locator(".react-flow__viewport").get_attribute("style") or ""

                # Stage 1 -> Stage 2 (1 -> 3 nodes across 2 clusters)
                grow_to_stage_2_graph(ws_grow)
                gpage.get_by_role("button", name="Refresh").click()
                gpage.locator('[data-claim-id="G-03"]').wait_for(timeout=15000)
                gpage.wait_for_timeout(650)
                vp_stage2 = gpage.locator(".react-flow__viewport").get_attribute("style") or ""
                ok_s2, info_s2 = all_nodes_and_sections_visible(
                    gpage, ["G-01", "G-02", "G-03"], expected_sections=2
                )
                check(
                    "multi-stage live growth 1 -> 3 nodes (2 clusters) auto-fits all sections into viewport",
                    vp_stage2 != vp_stage1 and ok_s2,
                    {"vp_stage1": vp_stage1, "vp_stage2": vp_stage2, "info": info_s2},
                )

                # Stage 2 -> Stage 3 (3 -> 8 nodes across 3 clusters) — previously clipped §3 off-screen!
                grow_to_stage_3_graph(ws_grow)
                gpage.get_by_role("button", name="Refresh").click()
                gpage.locator('[data-claim-id="G-08"]').wait_for(timeout=15000)
                gpage.wait_for_timeout(700)
                vp_stage3 = gpage.locator(".react-flow__viewport").get_attribute("style") or ""
                ok_s3, info_s3 = all_nodes_and_sections_visible(
                    gpage,
                    ["G-01", "G-02", "G-03", "G-04", "G-05", "G-06", "G-07", "G-08"],
                    expected_sections=3,
                )
                check(
                    "multi-stage live growth 3 -> 8 nodes (3 clusters) continues auto-fitting all sections without clicking Fit",
                    vp_stage3 != vp_stage2 and ok_s3,
                    {"vp_stage2": vp_stage2, "vp_stage3": vp_stage3, "info": info_s3},
                )

                # After user manually zooms in, further growth (8 -> 9 nodes) MUST respect manual camera
                gpage.get_by_role("button", name="Zoom in").click()
                gpage.wait_for_timeout(320)
                vp_manual = gpage.locator(".react-flow__viewport").get_attribute("style") or ""
                grow_one_extra_node(ws_grow)
                gpage.get_by_role("button", name="Refresh").click()
                gpage.locator('[data-claim-id="G-09"]').wait_for(timeout=15000)
                gpage.wait_for_timeout(600)
                vp_after_manual = gpage.locator(".react-flow__viewport").get_attribute("style") or ""
                check(
                    "auto-fit stops cleanly once user manually pans or zooms",
                    vp_after_manual == vp_manual,
                    {"vp_manual": vp_manual, "vp_after_manual": vp_after_manual},
                )
                gpage.close()

        browser.close()

    passed = sum(1 for c in checks if c)
    total = len(checks)
    print(f"\nSummary: {passed}/{total} checks passed.")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(run())
