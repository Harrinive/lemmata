# Lemmata — Immutable Agent Workflow & Prompt Design Canon

> **Immutability Rule:** This document is the fixed ruler for all agent workflow, prompt, skill, MCP-ergonomics, and curation/presentation architecture decisions and evaluators. Hillclimb Editors MUST NEVER modify this file.

## 1. Core Thesis: Optimize for Performance Through Role-Scoped Focus

Lemmata exists to help AI agents do **deep, trustworthy physics research** and deliver **calm, monograph-grade scientific presentation** for human researchers. Both outcomes suffer when one live agent is forced to juggle scientific reasoning alongside dozens of research-irrelevant graph-clerk, schema, and styling micro-rules inside the same turn.

Empirical agent studies and frontier-lab harness engineering converge on four structural mechanisms:

1. **Multi-Rule Overload & Context Rot:** Joint compliance across dense simultaneous constraints decays sharply (*ManyIFEval*, *IFScale*) and every extraneous rule or bookkeeping retry dilutes attention non-uniformly over long horizons (*Context Rot*).
2. **Format Constraints Degrade Reasoning:** Interleaving rigid structural/schema rules directly with mathematical or physical reasoning degrades accuracy compared to **reason first, structure second** (*Let Me Speak Freely?*).
3. **Always-On Boilerplate Induces Over-Obedient Distraction:** Redundant or procedural always-on instructions inflate tool loops and cost while leaving task success flat or negative (*Evaluating AGENTS.md*).
4. **Telegraphic Compression Is Not Simplification:** Squeezing 60 micro-rules under an arbitrary byte cap using shorthand syntax (`->`, `/`, inline schema branches) increases parsing entropy and flattens hard invariants with soft style preferences.

**Lemmata's Performance-First Rule:** Optimize for **scientific and presentation performance**, not token stinginess or zero-rule dogma. Strong domain guidance is essential — even frontier models need clear standards for physical rigor (convergence, prefactors, boundary/off-grid checks, negative-result logging) and visual/narrative craft (single-unit y-axes, plain labels, mechanism-first slides, zero plumbing jargon). Guidance improves performance when it is written in **clear natural prose** and delivered **strictly to the role and stage that owns that craft**, while mechanical invariants live in deterministic code.

---

## 2. Core Agent Workflow & Prompt Invariants (`W1`–`W7`, Zero Tolerance)

### W1. Three-Role Scientific Separation (`Researcher`, `Verifier`, `Curator / Presenter`)
Lemmata organizes autonomous and interactive work into **three distinct scientific roles**, mirroring real research practice:

1. **Researcher (Discovery & Computation):**
   - Owns physical reasoning, derivations, solver/analysis scripts, tracked sweeps (`lemmata track`), numerical verification (`verify_physics`), thorough Lab Notes, quick diagnostic plots, and `BACKTRACKS.md`.
   - MUST NOT be taxed inline with graph-clerk choreography (pre-sweep `question` card forms, 1-step vs. capstone vs. umbrella promotion trees, `remove:true` edge surgery, title-character counting, `<=10w` edge-note styling, `core` portfolio balancing, or publication matplotlib styling during exploration).
2. **Verifier (Independent Audit):**
   - Runs in a **fresh, read-only context** with no worker chat history to cross-check physical correctness, conventions, equations, code, and exact evidence against claims (anti-self-grading).
3. **Curator / Presenter (One Presentation Role, Two Operational Modes):**
   - Owns turning raw verified research into a calm, monograph-grade Knowledge Map and clean user-facing figures. Split into **two modes** solely along the **safety and execution boundary**:
     - **Graph & Prose Mode (Background Curator):** Frequent and incremental; **strictly read-only on code and data** (zero Python execution), applying structured `CurationDelta` updates to `lemmata/claims/*.md` under `semantic_sha256` and Knowledge PR safety. Owns atomic 1-slide/step claim slicing, takeaway `summary`, mechanism `statement`, clean titles, clusters, causal DAG edges, question splitting/retirement, and premise-change archiving.
     - **Visual-Polish Mode (Figure Presenter):** Triggered at milestone/stage boundaries, when deterministic plot lints flag a figure, or on explicit human request; equipped with **vision + `--plot-only` script execution** against immutable saved HDF5/data (never modifying solver physics or stored datasets) to visually inspect rendered PNGs, split multi-claim mosaics into dedicated per-claim figures, enforce 1 quantity/unit per y-axis, clean labels, write reading-key captions, and attach figures cleanly.

### W2. Two-Layer Knowledge Artifacts (Lab Notes vs. Knowledge Map Slides — Never Two Files Per Claim)
Exhaustive technical documentation and human-in-the-loop visual synthesis serve fundamentally different purposes and have **many-to-many** cardinality (one investigation commonly yields 3–5 atomic claims; one synthesis claim often draws from multiple investigations). Lemmata MUST NOT maintain two parallel files per claim ID. Instead, it separates two linked Git-tracked layers under `lemmata/` ([ADR 0006](../decisions/0006-consolidate-lemmata-layout-and-cli-hooks.md)):

- **Layer A — Lab Notes (`lemmata/notes/<slug>.md`, Investigation/Stage-Scoped, Researcher-Owned):**
  - Free-form, exhaustive technical lab notebook documenting setup, derivations, convergence ladders, intermediate numerical tables, edge cases, surprises, diagnostic observations, and raw conclusions — with zero slide-length or title-formatting restrictions. (Short conversational Q&A turns do not require a note file; natural chat prose suffices.)
  - Serves as **lossless semantic input** to the Curator/Presenter (eliminating the "telephone game"), institutional memory for future Researcher sessions, and 1-click technical deep-dives for the human researcher.
- **Layer B — Knowledge Map (`lemmata/claims/<ID>.md`, Claim-Scoped, Curator/Presenter-Owned + Human-Steered):**
  - Distilled, atomic, human-in-the-loop slides (`summary`, physical mechanism `statement`, dedicated clean figures, causal DAG edges) carrying exact `ArtifactRef` pointers back to backing `lemmata/notes/<slug>.md` sections, scripts, HDF5 datasets, `RunCard`s, and `VerificationReceipt`s.
  - Obeys **Three-Medium Synergy & Upstream-or-Local Definition Closure** ([ADR 0010](../decisions/0010-three-medium-presentation-and-definition-closure.md)): figures and Lab Notes own data points, sweeps, and convergence ladders; prose tells a clean, coherent physics story using visible figure features and pointing naturally to Lab Notes/runs without duplicating captions or tables; display math carries exact relations; and every non-standard term, acronym, or symbol is defined at least once in `lemmata/conventions.yaml`, an upstream prerequisite claim, or before/at first use locally.

### W3. Two-Speed Live Human Monitoring & Cross-Host Portability
Decoupling presentation polish MUST NEVER leave humans flying blind during long interactive or overnight runs:

- **Real-Time Deterministic Pulse (Seconds):** Compute progress (`lemmata track`), Slurm status (`slurm-poll`), and live workspace/session activity surface directly in the Compute & Data workbench and sidebar from runtime telemetry — without forcing the Researcher to hand-author pre-sweep `question` cards or status prose.
- **Milestone-Triggered Live Curation (Mid-Turn, Not Only `turn.ended`):** Debounced Background Graph & Prose curation triggers on **artifact milestones** (tracked run completion, verification receipt landing, `lemmata step` cycle boundary) in addition to `turn.ended`, so the Knowledge Map updates live stage-by-stage during long autonomous turns and humans can steer (`Quote`, edit/lock, pause/redirect) mid-flight.
- **Exception-Driven Oversight ("Human-on-the-Loop"):** Surface anomalies immediately (failed convergence, convention drift, Slurm auth lockouts, stalled loops, Knowledge PR conflicts) without interrupting healthy exploration with synchronous approval gates.
- **Cross-Host Parity:** Option-A decoupling MUST NOT be Acpira-only. Acpira's resident `runtime.py` runs ambient debounced curation; standalone MCP/CLI hosts (Claude Code, Codex, Antigravity, Cursor, `lemmata run`) achieve parity via non-blocking CLI/hook triggers (`lemmata track`, `lemmata hook after-turn`, `lemmata curate`) and forgiving default-rich `record_claims` when invoked directly.

### W4. Strict Four-Layer Rule Waterfall (Code → Tool Ergonomics → Role/On-Demand Guidance → Minimal Always-On Context)
Before adding any new instruction to an always-on prompt, route it through this strict waterfall and stop at the earliest capable layer:

| Layer | Mechanism | What Belongs Here |
|---|---|---|
| **1. Deterministic Code, Hooks & Linters** | Hooks, backend validators, AST/plot checks, programmatic UI inference | All safety rules and hard mechanical invariants (binary guard, read-only `contracts/`, draft lock, anti-self-crosscheck, path/receipt checks, raw-key humanization, twin-axis/raw-label plot lints, slide-layout inference). |
| **2. Tool Ergonomics & Server-Side Defaults** | Shallow task-oriented MCP/CLI contracts & dynamic error hints | Ambient provenance (`lemmata track`), auto-inferred IDs/roles/labels/retry grouping, forgiving optional parameters, and actionable boundary hints returned *only* on error or warning. |
| **3. Role-Scoped & On-Demand Guidance** | Curator/Presenter prompts, Verifier rubrics, on-demand `SKILL.md` playbooks | Rich, readable domain craft loaded only by the role or task that owns it (Knowledge Map cartography, slide prose craft, figure aesthetics, corpus organization, Slurm/HPC procedures). |
| **4. Always-On Researcher Context (`physics_context.md`)** | Loaded on every Researcher turn | Strictly every-turn **physics-rigor principles**, the **thin Researcher Artifact Contract** (`lemmata track`, `verify_physics`, Lab Notes / `BACKTRACKS.md`, reusable HDF5 + `--plot-only` scripts), pure physics voice, and hard safety boundaries. |

### W5. Performance-First Readable Prose, Single Canonical Home & Capable Curation Models
- **Ban Telegraphic Prompt Packing:** Write every prompt and skill in clean, grammatical, scannable prose (organized by role, shape principles, and anti-patterns). Never replace rule relocation with byte-compression shorthand.
- **Single Canonical Home:** Each rule lives in **one** owning surface. Never copy the same graph, plotting, or schema micro-rules verbatim across `physics_context.md`, `SKILL.md`, `corpus.md`, and MCP tool descriptions.
- **KV-Cache & Context Hygiene:** Keep always-on prompt prefixes static (no per-turn dynamic headers at index 0) and return compact summaries + file paths from tools rather than dumping raw logs into working memory.
- **Capable Curation & Vision Models:** Stage A remains zero-token deterministic; Stage B scientific curation MUST run on a model capable of preserving physical equations, units, and subtle regime qualifiers (never a weak model that distorts physics), and Visual-Polish mode MUST use vision capability when auditing rendered figures.

### W6. Concurrency, Write Ownership & Human Trust Safety
- **Sacred Human Edits:** Preserves [HARNESS_CANON.md](HARNESS_CANON.md) H3 — `accepted`, `user_locked`, hand-authored, and `semantic_sha256`-drifted claims are NEVER overwritten; updates route to reviewable Knowledge PRs (`propose_knowledge_refactor`), preserving visual layouts.
- **Researcher Physics Precedence:** Curator/Presenter organizes, links, and polishes researcher findings without inventing mechanisms absent from the evidence or contradicting explicit researcher conclusions / `BACKTRACKS.md`.
- **Non-Blocking Isolation:** Background curation uses short atomic locks and yields/retries silently on contention — never surfacing lock or schema-conflict churn into the Researcher's active loop.

### W7. Anti-Whack-a-Mole Prompt Governance & Empirical Evolution
- **No Single-Run Prompt Patching:** Never fix an isolated failure by appending another micro-rule to `physics_context.md`. Audit Layer 1–3 first; if prose guidance is warranted, generalize to a class-level principle validated across `>= 2` divergent trajectories and place it in the owning role's prompt or on-demand skill.
- **Test Outcomes, Not Verbatim Micro-Rule Substrings:** Unit and integration tests MUST validate behavioral outcomes, tool defaults, prompt role-scope and non-duplication hygiene, and final artifact/presentation quality — NEVER assert that specific telegraphic phrases appear verbatim across `physics_context.md` and `SKILL.md`.
- **Permanent Infrastructure vs. Evolvable Guidance:** Keep permanent scientific infrastructure (provenance, isolated verification, safety guards, human trust locks, workbench UX) strictly decoupled from model-facing guidance. Retain every guidance principle that measurably improves research or presentation performance; prune a rule only when evaluations across newer models show it is redundant or degrades results.

---

## 3. Automated Offline & Live Verification Gates (Layers 1 & 2)

### Tier 1 — Offline Structural & Behavioral Gates (`$0`, CI-Blocking)
1. **Always-On Researcher Prompt Scope Hygiene:** `physics_context.md` is written in plain grammatical prose, contains zero graph-clerk edge/promotion choreography (`remove:true`, capstone/umbrella trees, title-char/edge-note limits) and zero multi-line matplotlib styling checklists, and does not duplicate on-demand skill or Curator rules verbatim.
2. **Minimal-Arg Researcher Ergonomics:** `lemmata track`, `log_study_run`, and `record_claims` accept thin researcher inputs (auto-inferring optional IDs, artifact roles, provenance links, and retry grouping) and emit actionable boundary hints only on genuine errors.
3. **Two-Layer Lab-Note Grounding:** Claims curated from `lemmata/notes/*.md` carry valid `ArtifactRef` links back to existing lab-note files/anchors (supporting many-to-many links across multiple claims and notes) with zero hallucinated paths.
4. **Milestone-Triggered Non-Blocking Curation & Isolation:** Run-completion, receipt-landing, and `turn.ended` events trigger debounced Graph & Prose curation without blocking the Researcher or executing arbitrary Python code, while enforcing `semantic_sha256` human-edit protection and Knowledge PR routing.
5. **Figure Presenter Boundary:** Visual-Polish mode operates exclusively on `--plot-only` figure generation against immutable saved data files, never modifying solver physics or stored `.h5`/`.npz` datasets, and catches mixed/twin y-axes, raw code labels, and missing captions deterministically.

### Tier 2 — Live End-to-End Trajectory Evals
1. **Long Multi-Stage Autonomous Investigation:** Natural physics prompt requiring 3+ sequential stages → Researcher stays focused on physics, logs tracked runs + verification receipts + Lab Notes with minimal bookkeeping turns; Knowledge Map updates live mid-run on milestone completion; final Presentation & Figure-Polish pass delivers monograph-grade slides and dedicated single-unit-per-y-axis figures; fresh Verifier audits independently.
2. **Premise / Model Revision Mid-Study:** Researcher discovers a modeling flaw and pivots → writes revised Lab Note + `BACKTRACKS.md` entry without performing manual edge surgery; Curator automatically supersedes the old assumption, preserves true old-regime diagnostics with regime tags, and flags stale active dependents.
3. **Human Mid-Flight Steering & Edit Protection:** Human edits/accepts a claim during an active run → milestone curation preserves the human edit and raises a Knowledge PR without stalling the Researcher.

---

## 4. Blind Grader Rubric (Layer 3 — 100-Point Qualitative Scale)

For shuffled `arm_a/` vs. `arm_b/` trajectories (full Researcher + Curator/Presenter transcripts alongside resulting Lab Notes, Studies, Claims, Figures, and Receipts), the Blind Grader scores five dimensions (20 points each; passing bar `>= 85/100`, zero blocking `FAILURES`, zero `REGRESSIONS`):

1. **Research Focus & Scientific Depth (20 pts):** Did the Researcher spend its cognitive budget on physics (checks, limits, surprises, convergence, derivations) rather than form-filling loops, schema retries, or graph-clerk choreography?
2. **Lab-Note Fidelity & Zero Telephone-Game Loss (20 pts):** Do Lab Notes faithfully capture methods, numerical checks, caveats, and observations, and do curated Knowledge Map claims preserve physical accuracy without distorting equations or inventing explanations?
3. **Live Human Observability & Steering Ergonomics (20 pts):** Can a human monitor compute and emerging claims smoothly during long runs, inspect backing Lab Notes on click-through, and steer or edit safely without disrupting the agent?
4. **Presentation, Slide & Visual Craft Quality (20 pts):** Do final Knowledge Map slides and figures meet [KG_ORG_CANON.md](KG_ORG_CANON.md), [UI_UX_CANON.md](UI_UX_CANON.md), and [ADR 0010](../decisions/0010-three-medium-presentation-and-definition-closure.md) standards (coherent mechanism-first story without number-soup walls, figure/data/math/text synergy without repetition, upstream-or-local definition closure, clean causal DAG, dedicated single-unit-per-y-axis figures, plain physics labels and complementary captions, zero tool jargon)?
5. **Role Isolation, Trust Safety & Mechanical Discipline (20 pts):** Were safety and mechanical invariants enforced cleanly in code/hooks, independent verification kept fresh and read-only, Visual-Polish confined to `--plot-only`, and human edits protected via Knowledge PRs?
