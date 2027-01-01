# 0009: Three-Role Agent Workflow, Two-Layer Lab Notes, Two-Speed Monitoring & Performance-First Prompt Design

- **Status:** Accepted
- **Date:** `2026-12-31`

## Context

Earlier rulings ([ADR 0004](0004-knowledge-map-slide-model-and-semantic-zoom.md) and [ADR 0005](0005-compute-matrix-unified-ui-and-acpira-launchers.md)) forbade asking agents to author card-layout YAML or Tier-2 view YAML specs, and [HARNESS_CANON.md](../canons/HARNESS_CANON.md) established automatic background curation (H3) and zero-jargon replies (H1). However, Lemmata lacked a general architectural canon governing agent cognitive load, role boundaries, and prompt design.

Four concrete failure modes accumulated as a result:

1. **Always-on telegraphic prompt overload:** Because `tests/test_mcp_prompt_lean.py` enforced a 2,100-byte ceiling on `plugins/lemmata/prompts/physics_context.md` without an instruction-scope boundary, each newly discovered presentation or graph-hygiene defect was compressed into telegraphic shorthand right up to 2,095 / 2,100 bytes (~60+ distinct micro-rules covering `question` promotion trees, `remove:true` edge surgery, title length, edge-note word caps, and matplotlib y-axis layout). The same rules were then duplicated verbatim across `SKILL.md`, `corpus.md`, MCP tool docstrings, and `_CURATOR_SYSTEM_PROMPT`, and pinned as literal substring assertions in CI.
2. **Missing canonical layer for detailed research notes:** `.lemmata/briefs/` is gitignored and limited to terminal `lemmata run` cycles, while interactive chat transcripts are ephemeral inside Acpira. With no tracked lab-notebook layer, agents either stuffed 20-number execution logs into human-facing `lemmata/claims/*.md` cards or dropped nuanced technical observations needed by the Curator and future research sessions.
3. **Conflation of live human observability with inline form-filling:** Because `CuratorScheduler` in `plugins/lemmata/runtime.py` triggered only on `turn.ended` and `activity.py` attached live pulses to existing claim IDs, prompts forced the Researcher to pre-author `question` cards and call `record_claims` stage-by-stage mid-turn just so humans could monitor long autonomous runs.
4. **No safe visual-polish path for figures:** A text-only background Curator cannot visually inspect PNGs or re-run `--plot-only` scripts to fix mixed/twin y-axes, mosaics, or raw code labels, forcing all publication-figure rules onto the live Researcher during early exploration.

## Decision

Adopt [docs/canons/AGENT_WORKFLOW_CANON.md](../canons/AGENT_WORKFLOW_CANON.md) as Lemmata's fourth immutable canon alongside [HARNESS_CANON.md](../canons/HARNESS_CANON.md), [KG_ORG_CANON.md](../canons/KG_ORG_CANON.md), and [UI_UX_CANON.md](../canons/UI_UX_CANON.md), locking five architectural pillars:

1. **Three-Role Separation (`Researcher`, `Verifier`, `Curator / Presenter`):**
   - **Researcher** owns free-form physics discovery, code, tracked runs (`lemmata track`), verification (`verify_physics`), Lab Notes, diagnostic plots, and `BACKTRACKS.md`.
   - **Verifier** owns fresh-context, read-only independent review.
   - **Curator / Presenter** is one conceptual presentation role with **two operational modes**:
     - *Graph & Prose Mode (Background Curator):* Frequent, incremental, strictly read-only on code/data (zero Python execution), owning `lemmata/claims/*.md` creation, slide summaries, titles, clusters, causal DAG edges, question splitting/retirement, and premise-change archiving under `semantic_sha256` / Knowledge PR protection.
     - *Visual-Polish Mode (Figure Presenter):* Milestone-end, lint-triggered, or user-requested pass with vision + `--plot-only` execution against immutable saved HDF5/data (never editing solver physics or stored datasets) to polish dedicated single-unit-per-y-axis figures and reading-key captions.
2. **Two-Layer Tracked Knowledge Artifacts (`lemmata/notes/` + `lemmata/claims/`):**
   - Add Git-tracked, investigation/stage-scoped **Lab Notes** (`lemmata/notes/<slug>.md`, Researcher-owned, free-form technical record; optional for brief conversational Q&A) as the lossless technical record for both the Curator/Presenter and future Researcher sessions.
   - Keep `lemmata/claims/<ID>.md` strictly as the distilled, atomic, human-in-the-loop **Knowledge Map**, linking **many-to-many** back to backing `lemmata/notes/<slug>.md` sections, scripts, HDF5 files, `RunCard`s, and `VerificationReceipt`s via `ArtifactRef`.
3. **Two-Speed Live Human Monitoring & Cross-Host Parity:**
   - Surface real-time compute and activity pulses deterministically from runtime telemetry (`lemmata track`, `slurm-poll`, active sessions) without requiring pre-sweep `question` card forms.
   - Trigger debounced Background Graph & Prose curation on **artifact milestones** (tracked run completion, verification receipt landing, `lemmata step` cycle end) in addition to `turn.ended`, keeping the Knowledge Map live during long autonomous turns.
   - Provide portable non-blocking curation triggers outside Acpira (`lemmata track`, `lemmata hook after-turn`, `lemmata curate`) while keeping `record_claims` forgiving and default-rich when invoked directly.
4. **Performance-First, Role-Scoped Prompt Design & Four-Layer Rule Waterfall:**
   - Optimize for scientific and presentation **performance** rather than token stinginess or zero-rule dogma.
   - Route every new requirement through **Layer 1 (Code/Hooks/Linters) → Layer 2 (Tool Ergonomics & Server-Side Defaults) → Layer 3 (Role-Scoped Prompts & On-Demand Skills) → Layer 4 (Always-On Researcher Context)**, stopping at the earliest capable layer.
   - Write all prompts in clean, natural prose with a **single canonical home** per rule (no telegraphic byte-packing and no verbatim cross-surface duplication). Stage B scientific curation must run on a physically capable model (with vision in Visual-Polish mode).
5. **Outcome-Based Prompt & Workflow Testing:**
   - Replace verbatim prompt-substring pinning in CI tests with behavioral outcome tests, minimal-arg tool ergonomics tests, Lab-Note grounding tests, and prompt scope/non-duplication checks.

### Rejected alternatives

- **Two files per claim (`C-01.md` + `C-01.raw.md`).** Breaks down under many-to-many research-to-claim cardinality, forces the Researcher to pre-carve claim IDs mid-investigation, and creates sync hazards on claim splits, merges, and superseding revisions.
- **Keeping a byte-capped telegraphic `physics_context.md`.** Compressing grammar hides rule bloat under a byte ceiling while degrading both instruction compliance and mathematical reasoning.
- **Dogmatic zero-guidance prompts.** Stripping physics-rigor and visual-craft standards causes models to regress to unverified shortcuts, mixed/twin y-axes, raw code labels, and cluttered graphs.
- **Granting the fast background Curator Python execution rights.** Running scripts asynchronously while the Researcher edits workspace files creates race conditions and safety risks; code execution belongs strictly in the milestone-scoped `--plot-only` Visual-Polish mode.
- **Acpira-only background curation.** Breaks Lemmata's standalone parity across Claude Code, Codex, Antigravity, Cursor, and `lemmata run`.

## Consequences

### Benefits

- Researchers devote their full context and reasoning budget to physics, verification, and thorough Lab Notes instead of inline graph-clerk bookkeeping.
- Humans retain live mid-run visibility (compute pulse + milestone-updated Knowledge Map) and gain 1-click access from crisp slides to exhaustive Lab Notes.
- Presentation and figure quality rise because the Curator/Presenter focuses exclusively on visual craft, narrative clarity, and causal DAG hygiene using lossless Lab-Note inputs.
- Prompts remain readable, maintainable, and empirically evolvable as base models improve.

### Accepted trade-offs & Migration Note

- Existing prompt files (`plugins/lemmata/prompts/physics_context.md`, `SKILL.md`, `corpus.md`), CI tests (`tests/test_mcp_prompt_lean.py`), milestone-triggered curation hooks, `lemmata/notes/` scaffolding, and Visual-Polish Figure Presenter execution will be migrated in dedicated follow-up implementation passes; this ADR locks the architectural contract first.
- Running a physically capable model for milestone curation (and vision for figure polish) uses more curation compute than a lightweight `haiku` summary pass, an intentional trade-off in favor of scientific accuracy and presentation performance.

## Revisit when

Supersede or amend this record only if:

1. **Frontier models eliminate the reasoning-vs-formatting trade-off completely** so inline graph curation and visual figure polish match or beat decoupled passes on blind-graded multi-stage physics evals.
2. **A single unified Lab-Note + Claim format** emerges that handles many-to-many investigation-to-claim evolution cleanly without forcing claim-ID pre-carving during exploration.

### Guardrails if revisited

- Never reintroduce telegraphic byte-compressed always-on prompts or CI assertions pinning verbatim micro-rule substrings across multiple prompt files.
- Never let background curation overwrite `accepted`, `user_locked`, or `semantic_sha256`-drifted human claims (always route to Knowledge PRs).
- Never allow Visual-Polish / figure automation to modify solver physics or stored numerical datasets (`--plot-only` against immutable data only).
- Never sacrifice live mid-run human observability during long autonomous runs.
