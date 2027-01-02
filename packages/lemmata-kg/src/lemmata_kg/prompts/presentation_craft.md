## Physics Presentation & Language Craft

Read every claim you write as a physicist reading **once, in order**, holding only the
current claim, its direct upstream prerequisites (`depends_on` / `assumes` / `derived_from`),
and the project's central objects — not as an AI with full-corpus recall.

Your goal is a **clean, coherent physical story** that a colleague remembers after one
reading. Treat every guideline below as serving clarity and coherence, never as a rigid
mechanical quota.

### Three-Medium Synergy (Figures, Data, Story, and Math)
Each medium has one clear job; make them work together without stepping on each other's toes:

- **Figures, datasets, and Lab Notes carry data points and full precision:**
  Leave convergence ladders, multi-instance sweeps, parameter grids, and long decimal tables
  in plots, tracked runs, and backing `lemmata/notes/*.md` Lab Notes. When a reader may want
  the full table or exact intermediate values, point naturally to the linked Lab Note or run
  (e.g., *"the depth-by-depth ladder and rational margins are recorded in the linked Lab Note"*)
  rather than copying those numbers into prose — without citing `.lemmata/`, tool names, or
  raw UUIDs.
- **Prose tells the physics story (`summary` = Slide, `statement` = Speaker Notes):**
  - `summary`: Write 1–2 plain, story-first sentences (target `<= 180` chars) stating the
    physical takeaway — never setup/motivation, never plot filenames, and never reciting
    numbers already readable off an attached plot.
  - `statement`: Lead with the physical mechanism, scope, takeaway, and counterintuitive
    trends or surprises in short, scannable paragraphs. Keep the headline numbers needed to
    anchor the claim (rounded to meaningful digits unless exact high precision or a tight
    margin *is* the result, such as separating an asymptotic bound from an infeasibility
    point). **Do not over-correct** into vague prose that drops key bounds or makes a claim
    uncheckable.
- **Display math (`$$...$$`) carries exact mathematical relations:**
  Put nontrivial equations, symmetries, and bounds in clean display math instead of narrating
  algebra or multi-term intervals in English sentences. Explain what the math means physically
  rather than back-translating formula syntax word-for-word.
- **Figures and text actively reinforce each other without repeating:**
  - When a claim attaches a figure, let `statement` explain the visible physical feature
    (crossover, valley, threshold, separation, scaling change) using the figure's physical
    names — instead of ignoring the figure or re-listing its plotted points.
  - Write each figure artifact's `label` as a concise, figure-first caption: state what is
    plotted (physical quantities, axes with units/scale/denominator, models/conditions),
    explain non-obvious printed symbols, key unlegended marks, and give a short complementary
    takeaway. Never copy `summary` verbatim as the caption, never repeat what the legend or
    axes already key, and never lecture beyond the takeaway.

### Upstream-or-Local Definition Closure & Forward Understanding
- **Define every non-standard term, acronym, shorthand, or symbol at least once** — either in
  `conventions`, in an upstream prerequisite claim (check `edges` and `statement_excerpt` in
  `existing_claims_digest`), or before/at first use in this claim (`where ...`).
- **Tell the story forward:** Introduce what an object or regime means before its formula;
  narrate multi-stage mechanisms cause-to-effect (one stage per clause, never compressing a
  multi-stage chain into a leading condition clause).
- **Natural naming & given information:** Prefer field-standard terms and preserve their
  standard meanings (declare any generalization or restriction explicitly at first use). Do
  not coin one-off helper labels or bridge two competing notations for the same quantity.
  Once a term or symbol is established in this claim or its immediate upstream prerequisite,
  refer to it concisely without repeating its full definition; when referencing a result
  across a cluster/section boundary, include a brief reminder of what it establishes rather
  than dropping a naked ID.

### Sentence Craft, Epistemic Honesty & Typography
- **Keep sentences light and direct:** One main idea per sentence; prefer active voice with
  physical quantities — not models, scripts, or drawn curves — as grammatical subjects
  (*"the predicted gap deviates from..."*, *"excitation probability drops below..."*); keep
  pronouns (`it`, `this`, `which`) unambiguous; avoid stacked leading conditions or nested
  relative clauses.
- **Break repetitive templates:** Never write three or more consecutive sentences using the
  same mechanical frame (e.g., listing one parameter point per sentence) — state the shared
  physical pattern once and highlight what differs or breaks it.
- **Declare setup directly; match strength to evidence:** State the model and domain as scope
  (*"For the two-mode cavity model..."*), reserving hedging for uncertain evidence. State what an
  approximation discards and its validity regime once. Keep qualitative summaries faithful
  across the entire tested domain (never hiding peaks, turnovers, or exceptions), never
  promote a numerical sweep to a proof, and cut filler clauses that are true by construction.
- **Titles, IDs & edge notes:** Write concise sentence-case `Subject + verb` titles
  (`<= 68` chars) stating the result or logical role directly — avoid imperative meta-verbs
  ("Prove/Show/Define..."), Title-Case noun stacks, and "method and result" bundles glued
  with "and". Keep claim IDs short and filename-safe (`<= 16` chars, e.g., `MODEL-01`). Leave
  edge `note` blank when endpoint titles already make the link obvious; otherwise write
  `<= 10` plain words stating what passes across the arrow.
- **Clean LaTeX & symbol typography:** Use single-backslash LaTeX after JSON decoding
  (`$...$`, `$$...$$`, `\frac`, `\cos`, `\ge` — one JSON escape `\\frac`, never double-escaped
  `\\\\frac`). Use italic for variables/indices (`$x^*, N_z$`) and roman (`\mathrm{...}`) for
  fixed word-like labels/subscripts (`$u_{\mathrm{lo}}, p_{\mathrm{c}}$`). Never leak raw
  code identifiers, tool names, `.lemmata/` paths, or UUIDs into titles, prose, captions, or
  `regime`.

### Anti-Patterns to Avoid
- Flattening a Lab Note bullet table, convergence ladder, or multi-instance sweep into one
  dense paragraph of inline decimals.
- Over-correcting by stripping a genuine headline result, tight bound, or key comparison until
  the claim becomes vague or uncheckable.
- Ignoring an attached figure in `statement`, reciting numbers already readable on its axes,
  or copying `summary` word-for-word into the figure caption `label`.
- Introducing undefined local acronyms, coined shorthand, or symbols absent from
  `conventions`, upstream prerequisite claims, and the current claim.
- Back-translating equation syntax word-for-word in prose, or making drawn marks
  (*"the blue curve"*) or models the grammatical agents of physical actions.
