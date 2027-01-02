# 0010: Three-Medium Presentation Synergy, Upstream-or-Local Definition Closure & Standalone Presentation Playbook

- **Status:** Accepted
- **Date:** `2027-01-01`

## Context

[ADR 0004](0004-knowledge-map-slide-model-and-semantic-zoom.md) established the Knowledge Map Slide + Speaker Notes model so claims would not read like 20-number execution logs, and [ADR 0009](0009-agent-workflow-role-separation-and-prompt-design.md) separated Researcher discovery (`lemmata/notes/` Lab Notes) from standalone Background Curator and Visual-Polish Figure Presenter roles (`lemmata/claims/`).

Live multi-stage physics evaluations after ADR 0009 surfaced three gaps in how presentation roles write Knowledge Map claims and captions:

1. **Number-soup claim bodies:** When slide prose guidance moved from `physics_context.md` to the standalone Curator, the explicit Speaker Notes restraint eroded, while a broad *"preserve every key observable in the claim"* instruction pushed the Curator to flatten Lab Note bullet ladders and multi-instance sweeps into dense paragraphs of 6- to 10-digit numbers that no human reads or remembers.
2. **Missing medium synergy & repetitive roles:** Claim prose, figure captions, display math, and linked Lab Notes or tracked runs often ignored or duplicated one another (prose reciting plotted data points or back-translating formulas word-for-word, or captions repeating the claim `summary` verbatim instead of complementing it).
3. **Undefined terms and missing upstream context:** Claim cards occasionally used local acronyms, coined shorthand, or symbols without defining them locally or in an upstream prerequisite claim — compounded by the Curator's Stage-B input omitting `edges` on existing claims and omitting project-defined `lemmata/conventions.yaml` labels.

## Decision

Lock four presentation principles across [AGENT_WORKFLOW_CANON.md](../canons/AGENT_WORKFLOW_CANON.md), [KG_ORG_CANON.md](../canons/KG_ORG_CANON.md), and Lemmata's standalone presentation roles (`Curator`, `Figure Presenter`, and `Synthesizer`):

1. **Three-Medium Synergy (Images/Data, Story, and Math Working Together Without Overlap):**
   - **Figures, datasets, and Lab Notes own data points and full precision:** Convergence ladders, multi-instance sweeps, parameter grids, and full-precision tables live in plots, tracked runs, and backing `lemmata/notes/*.md` Lab Notes rather than being transcribed into claim paragraphs.
   - **Prose (`summary` and `statement`) tells a clean, coherent physics story:** Write like a physicist presenting a slide (`summary`) and speaking beside it (`statement`) — leading with the physical mechanism, scope, takeaway, and surprises so a colleague remembers the insight after one reading. Keep only the headline numbers needed to anchor the claim or an exact tight bound; avoid rigid mechanical quotas that strip genuine results or force vague prose.
   - **Display math (`$$...$$`) owns exact mathematical relations:** Put nontrivial equations, symmetries, and bounds in clean mathematical notation instead of narrating algebra or multi-term intervals in English prose, and explain their physical role rather than back-translating syntax word-for-word.
   - **Active synergy, zero toe-stepping:** Claim text should reference visible features of attached figures (crossovers, thresholds, valleys, separations) using the figure's physical names, and point naturally to linked Lab Notes or tracked runs when full ladders or tables support the point. Figure captions state what is plotted, explain non-obvious printed symbols, key unlegended marks, and provide a short complementary takeaway — never copying the claim `summary` verbatim.

2. **Upstream-or-Local Definition Closure & Forward Understanding:**
   - Every non-standard term, acronym, shorthand, or symbol used in a claim must be defined at least once: in `lemmata/conventions.yaml`, in an upstream prerequisite claim (`depends_on`, `assumes`, or `derived_from`), or before/at first use in the claim itself.
   - Introduce what an object or regime means before its formula, narrate multi-stage mechanisms cause-to-effect, avoid unearned one-off coined labels or convention-merge detours, and give a concise reminder when referencing results across a section/cluster boundary without re-stating definitions just established locally.
   - Supply the Curator's Stage-B input with existing claim `edges`, compact `lemmata/conventions.yaml` definitions/labels, and active structural warnings so the Curator has the context required to enforce upstream closure and self-heal presentation issues.

3. **Single Canonical Standalone Presentation Playbook (Zero Researcher Distraction):**
   - Because `Curator`, `Figure Presenter`, and `Synthesizer` run strictly outside the Researcher's live turn, keep `plugins/lemmata/prompts/physics_context.md` untouched and house the full, uncramped Physics Presentation & Language Craft rubric in one canonical module (`packages/lemmata-kg/src/lemmata_kg/prompts/presentation_craft.md`) loaded directly by `curator.py` and `synthesizer.py`, with aligned playbooks in `plugins/lemmata/skills/lemmata/corpus.md` and `figure-polish.md`.

4. **Conservative, Non-Blocking Layer-1 Presentation Checks:**
   - Add soft, conservative structural warnings in `organizer.py` only for unmistakable mechanical smells — extreme inline number-walls in non-table claim prose, unexplained non-standard acronyms or raw code tokens absent from local/upstream definitions and `conventions.yaml`, and figure captions that duplicate a claim's `summary` verbatim — without imposing brittle style rules on normal scientific prose.

## Consequences

### Benefits
- Knowledge Map cards read as a coherent, figure- and math-synergized physics narrative where humans grasp the mechanism in seconds and click through to Lab Notes or runs for exact tables.
- Standalone presentation roles receive rich, readable craft guidance and complete upstream/convention context without adding a single byte to the Researcher's always-on prompt.
- Conservative deterministic warnings catch regressions (number-soup, undefined shorthand, verbatim caption duplication) automatically while keeping judgment-heavy storytelling flexible.

### Accepted trade-offs
- Adding `edges`, compact `conventions`, and a dedicated presentation playbook modestly increases standalone Curator prompt tokens (well within the 96 KB budget) in exchange for substantially clearer human-facing claims.
- Automated undefined-shorthand checks remain intentionally conservative (soft warnings on clear non-standard acronyms and raw code tokens) so valid domain notation is not noisy-flagged; subtle semantic definition gaps remain guided by the presentation playbook and human/auditor review.

## Revisit when

Supersede or amend this record if:
1. Empirical multi-trajectory evaluations show that single-pass standalone curation still drops presentation quality under complex graph updates, warranting a dedicated Stage-B2 prose/definition polish pass on `title`/`summary`/`statement`/`caption`.
2. Automated cross-claim terminology registries become a first-class workspace file warranting stricter symbol verification.

### Guardrails if revisited
- Never move slide-prose or caption-craft checklists back into the Researcher's always-on `physics_context.md`.
- Never replace coherent scientific storytelling with rigid mechanical number quotas that strip critical bounds or make claims uncheckable.
