# Living Knowledge Graph Organization — Immutable Benchmark Canon

> **Immutability Rule:** This canon is the fixed ruler for all Knowledge Graph organization benchmarks and independent reviewers. Hillclimb editors MUST NEVER modify this file.

## 1. Core Principle: Preserve Everything, Prioritize From the Big Picture

A real physics research workspace accumulates derivations, iterative draft versions, numerical audits, side explorations, dropped applications, and obsolete approaches over months. A useful Living Knowledge Graph obeys three simultaneous rules:

1. **Zero Institutional Amnesia (Preserve Everything Learned):** Core results, supporting proofs, open explorations, caveats, negative results, and dropped or superseded ideas all belong in `lemmata/claims/` (with detailed technical records in `lemmata/notes/` and ruled-out regimes in `lemmata/BACKTRACKS.md`). Never discard dropped or exploratory work just because it will not enter a paper's main text.
2. **Big-Picture Narrative Priority (Orthogonal to Truth Status):** Every claim carries a `priority` across 3 tiers (`core`, `supporting`, `archived`; legacy `exploratory` normalizes to `supporting`), optional `archive_reason` (`priority_rationale` accepted as alias), and DAG-auto-derived `spine_order` for `core` spine claims, strictly separate from canonical epistemic `status` (`draft`, `accepted`, `stale`, `refuted`, `superseded`, `quarantined`; legacy `working`/`proposed`/`verified` aliases normalize at read/write boundaries):
   - **`core` (Headline Spine):** The 3–7 foundational physical claims, theorems, or no-go results that directly answer the project's central research question and form a connected logical arc. Never inflate `core` above ~35% of claims in a multi-workstream project.
   - **`supporting` (Proofs, Recipes, Open Explorations, Caveats & Appendix Material):** Technical lemmas, formal derivations, computational frameworks, open questions or exploratory branches, special-case constructions, and numerical verification or audit studies that substantiate or qualify `core` claims (legacy `exploratory` normalizes here).
   - **`archived` (Dropped, Obsolete & Superseded Work):** Earlier draft versions, retired metrics, abandoned coupling schemes, and dead ends retained explicitly with `archive_reason` and incoming `supersedes` or `refutes` edges so future sessions never repeat discarded paths.
3. **Three-Medium Synergy & Upstream-or-Local Definition Closure ([ADR 0010](../decisions/0010-three-medium-presentation-and-definition-closure.md)):** Figures, datasets, and `lemmata/notes/` Lab Notes carry data points, sweeps, and full-precision ladders; claim prose (`summary`/`statement`) tells a clean, coherent physics story that actively uses attached figures and points naturally to Lab Notes or runs without duplicating captions or reciting tables; display math (`$$...$$`) states exact relations cleanly; and every non-standard term, acronym, or symbol is defined once in `lemmata/conventions.yaml`, an upstream prerequisite claim, or before/at first use locally.

---

## 2. Spoiler-Free Benchmark Protocol & Anti-Leakage Discipline

When benchmarking knowledge-graph organization on a real multi-folder physics research repository:

1. **Strict Raw-Corpus Isolation:** The organizing agent receives ONLY raw research materials (notes, archives, explorations, obsolete drafts, notebooks, scripts, and figures). Manuscript files (`main.tex`, `Sections/`, `Appendices/`, `AGENTS.md`, `RULINGS.md`, `research-log/`, manual canvases, vocabulary rulings) are completely excluded, and any accidental path pointer inside raw notes is stripped from the isolated benchmark copy. The source research repository is strictly read-only.
2. **Deterministic Structural Hard Gates (`kg_org_metrics.json`):** Every run prints explicit work counts and error counts:
   - `error_count == 0` (zero unhandled tool crashes or invalid YAML/frontmatter files)
   - `plugin_source_dive_count == 0` (zero reads of installed plugin internals or workbench `.py`/`.tsx` source files to discover tool contracts)
   - `grounding_rate >= 0.95` (every claim links to existing corpus files in `ArtifactRef`, zero hallucinated paths)
   - `priority_inflation == false` (`core` count in `[3, 8]` and `core_share <= 0.35`)
   - `missing_core_spine == false` and `core_spine_connected == true` (core claims form a coherent logical spine via direct or 1–2 hop supporting links)
   - `has_dependency_cycle == false` (no cycles along `depends_on` / `derived_from` / `assumes`)
   - `misprioritized_archived_count == 0` (no `superseded`, `refuted`, or `quarantined` claim left at `core`)
   - `missing_rationale_count == 0` (every `core` and `archived` claim states why it holds that priority)
   - `corpus_family_coverage >= 0.85` (active, exploratory, and obsolete workstreams are represented in the graph rather than silently omitted)
   - `rendered_ui_passed == true` (the actual generated Knowledge Graph renders cleanly through the Playwright UI invariants across Macro, Meso, Micro, Core-Spine Filter, Side Inspector, and Acpira 320 px views with zero raw/unclosed LaTeX leaks and zero card overlaps).

---

## 3. Dual-Lens Independent Review Rubric (Paper Is NOT an Absolute Oracle)

### Lens 1 — Independent Cold-Reader Physics Reviewer Panel (2 Independent Reviewers, Zero Access to Held-Out Paper)

Each independent cold-reader reviewer inspects ONLY the produced `lemmata/claims/*.md`, `kg_org_metrics.json`, raw corpus inventory, and rendered Knowledge Map screenshots (Macro, Meso, Micro, Core Spine filter, Side Inspector, Acpira 320 px). They NEVER see the held-out paper. Score 100 points across five dimensions:

1. **Big-Picture Spine & Priority Judgment (25 pts):** Does the `core` spine (with DAG-derived `spine_order` and clear rationale) clearly articulate the project's central physical question and answer without drowning in tangential files or exhibiting priority inflation?
2. **Retention & Containment of Dropped/Exploratory Work (20 pts):** Are exploratory studies, side applications, obsolete drafts, and superseded framings preserved cleanly at `supporting`/`archived` priority with explicit `supersedes`/`refutes` links rather than deleted or promoted into `core`?
3. **Scientific Rigor & Epistemic Honesty (20 pts):** Are physical claims accurate, units/notation valid, and unresolved numerical caveats or validation gaps honestly marked (`draft`/`stale`/`refuted`) instead of overstated?
4. **Causal DAG Soundness & Grounding (20 pts):** Are edges (`depends_on`, `supports`, `supersedes`, `refutes`, `assumes`) physically sound, non-circular, atomic, and grounded to real source files?
5. **Visual, Narrative & Cartographic Information Delivery (15 pts):** On the rendered Macro/Meso/Micro/Inspector/320 px screenshots and claim text, does a physicist grasp the logical hierarchy at a glance, read a coherent physics story where figures, math, captions, and Lab Notes synergize without number-soup or repetition, encounter zero undefined local terms/symbols, and see clean math/takeaways without raw LaTeX leaks or clipping?

### Lens 2 — Non-Dogmatic Reference Comparison Against the Paper's Logic (1 Independent Reviewer)

This reviewer inspects BOTH the produced Knowledge Graph AND the held-out paper outline (`Sections/claims.tex`, `main.tex`, `Sections/*.tex`, `Appendices/*.tex`, `RULINGS.md`). **Critical Rule:** The paper's outline is a strong reference, NOT an absolute ground-truth answer. Score 100 points across four dimensions and explicitly report `VALID_DIVERGENCES` where the agent's organization is equally valid or superior:

1. **Core Spine Recall (30 pts):** How faithfully did the agent independently identify the project's main physical pillars as `core`?
2. **Main-Text vs. Supporting/Appendix Separation (25 pts):** Did technical proofs, auxiliary methods, and special-case constructions land at `supporting` rather than cluttering `core`?
3. **Dropped & Exploratory Containment (25 pts):** Did branches the authors dropped from the paper (side applications, obsolete drafts, superseded obstructions) stay preserved at `supporting`/`archived` priority rather than contaminating `core`?
4. **Narrative Coherence & Valid Divergences (20 pts):** Does the resulting logical arc read smoothly as a paper-ready spine, and are any structural divergences from the paper physically justified or genuinely insightful?

---

## 4. Hillclimb Stop Predicate

A backend + prompt configuration passes the benchmark when:
1. All deterministic structural & rendered-UI hard gates pass (`error_count == 0`, `grounding_rate >= 0.95`, `priority_inflation == false`, `core_spine_connected == true`, `has_dependency_cycle == false`, `corpus_family_coverage >= 0.85`, rendered UI invariants green).
2. Independent Cold-Reader Panel mean score `>= 88/100` with zero blocking failures and zero regressions over baseline.
3. Non-Dogmatic Reference Comparison score `>= 85/100` with zero regressions over baseline.
4. At least 2 hillclimb attempts beyond baseline have been measured (or remaining hypotheses are demonstrably marginal) with every keep/revert logged in a decision table (`decisions.tsv`).
