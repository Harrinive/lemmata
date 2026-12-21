---
name: lemmata
description: Silent physics research workflow for computational and theoretical physics repos (conventions, convergence checks, study logging with physics labels and figures, grounded knowledge claims and PRs, fast Slurm submission, Zotero/arXiv citations, and binary-safe cleanup).
---

# Lemmata Workbench Workflow

Use the high-level workbench tools directly and silently under the hood so the researcher receives pure physics prose, equations, and figures in a single clean pass.

**Black-box rule:** Rely on the tool schemas and the contract reference below. Never inspect `~/.acpira/plugins/`, `workspace_bin.json`, or workbench package `.py`/`.tsx` source code unless the researcher explicitly asks to debug or modify the workbench itself.

## Workflow Steps

1. **Before coding or deriving:** Call `check_conventions_and_backtracks` directly to load units/signs ($\hbar$, energy/time units, Fourier sign, and any domain-specific conventions) and surface ruled-out regimes without redundant shell greps. If the requested method or parameter regime matches a ruled-out entry in `knowledge/BACKTRACKS.md`, **stop before running any simulation**: explain the physical reason it was ruled out, note the valid alternative/reconsideration condition, and ask the researcher whether they want to pivot before burning compute or inventing unstated parameters.
2. **During simulations:**
   - Run scripts with `uv run python ...` using the project's preinstalled packages (`numpy`, `scipy`, `h5py`, `matplotlib`). Do **not** run slow `uv add ...` package installs during routine calculations unless the researcher specifically requests a third-party package.
   - Add convention assertions to solver/analysis scripts using one comment line per key matching `conventions.yaml` with exact syntax `# ASSERT_CONVENTION(key == value)`, e.g.:
     - `# ASSERT_CONVENTION(hbar == 1)`
     - `# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))`
     (Do not inspect internal hook scripts to guess assertion syntax.)
   - Save heavy arrays to `runs/*.h5` (or `outputs/*.h5`) and crisp labeled plots (`dpi >= 150`) to `runs/*.png` or `figs/*.png`.
3. **Before reporting numbers:** Call `verify_physics` (passing `metrics` and/or `convergence_values` as a list with optional `convergence_cutoffs`, or a cutoff/axis dict, plus `source_files` and `convergence_tol`) and `log_study_run` with:
   - separated `physical_params` and `numerical_params`,
   - `primary_observable` set to an exact key present in `observables` representing the primary physical quantity (e.g., `energy_gap_eV`, `transition_freq_GHz`),
   - human-readable LaTeX `observable_labels` and `parameter_labels` (e.g., `{"energy_gap_eV": "$\\Delta E$ (eV)", "coupling": "$g$"}`),
   - explicit `figures`, `hdf5_datasets`, and `source_files` paths.
4. **Recording new conclusions (required after substantive calculations):**
   - Always call `record_claim` to capture the key physical takeaway(s) (or append ruled-out approaches to `knowledge/BACKTRACKS.md`) — do not wait passively for a background daemon to create core findings.
   - Link the exact solver script, HDF5 dataset, high-DPI figure, and `run_id`.
   - Calibrate `status` honestly and uniformly across derivation cones: numerical `claim`/`evidence` nodes require a passing quantitative `verify_physics` receipt for `status="verified"`; genuinely verified formal definitions, conventions, closed-form analytical identities (`kind="derivation"` or `"lemma"`), and explicit counterexamples (`assumption`, `lemma`, `derivation`, `negative_result`, `regime`) may use `status="verified"` when grounded in existing workspace files. Apply ONE verification rubric across theorems, lemmas, and audits (never stamp constituent lemmas `verified` while marking the theorem built from them `proposed` for the same file's pending-review caveat, nor an exploratory ansatz `verified` while its parent numerical study is `proposed`). Reserve `proposed` for genuinely unverified, conditional, or single-cutoff claims, reserve `stale` strictly for *active* claims needing re-verification (never `archived` claims), mark falsified targets `refuted`, and mark retired/remediated archived items `superseded` or `refuted`.
5. **Updating existing or human-annotated claims (Knowledge PRs):**
   - Whenever refining, extending, or adding new evidence to an existing or human-annotated claim, **always** call `propose_knowledge_refactor` with `op: "update_node"` and non-destructive `fields: {"append_statement": "...", "add_artifacts": [{"file": "...", "run_id": "..."}]}` so a reviewable Knowledge PR is created while preserving every existing human note verbatim.
   - Never directly overwrite existing claim files and never hand-write raw diff blocks in chat as a substitute for creating a Knowledge PR.
6. **Organizing a multi-file research corpus (Big-Picture Priority):**
   - Start with `survey_research_corpus` to map all active, exploratory, script, archive, and obsolete workstreams at equalized token weight before reading canonical files deeply.
   - Preserve everything learned across the workspace (core theorems, supporting derivations and audits, exploratory extensions, and dropped/obsolete/superseded approaches) — never discard dropped work.
   - Assign `priority` from the big picture rather than file byte volume, strictly orthogonal to epistemic `status`:
     - `core`: 3–7 headline claims with sequential `spine_order` answering the central physics question (`core_share <= 0.35`), linked directly by core-to-core edges so the `core`-only subgraph is connected. Keep each `core` title concise (`<= 68` chars, ~6–10 words so cards never truncate) and focused on primary thesis results without over-bundling auxiliary or ruled-out appendix constructions.
     - `supporting`: lemmas, proofs, methods, audits, and appendix material backing `core` or `supporting` claims (keep helpers for exploratory branches at `exploratory`).
     - `exploratory`: open extensions, downstream applications, and tentative directions.
     - `archived`: dropped, superseded, or falsified paths (`status="superseded"` or `"refuted"`, never `"stale"`) with an explicit incoming `newer --supersedes--> older` or `negative_result/evidence --refutes--> archived(status="refuted")` edge (never merely `cites`).
   - Enforce strict edge semantics, self-contained rigor, and cartographic hygiene:
     - Never reverse `supersedes` (archived -> active) or pair `supersedes` with reverse `cites`/`depends_on`; forbid redundant antiparallel loops (`A --depends_on/derived_from/assumes--> B` together with `B --supports--> A`); mark every `refutes` target `status="refuted"`; never target a `question` with `depends_on`/`derived_from`/`assumes`; never emit `supports` from `negative_result` or `question` nodes (use `refutes`, `assumes`, or `cites`); point `synthesis --assumes/depends_on--> evaluation_criteria` (not criteria citing synthesis); never hardcode mutable `"Core N"` indices in edge notes (name concepts or claim titles instead); prefer layered `lemma -> derivation -> core` proof chains over flat stars.
     - Front-load every statement with a crisp 1–2 sentence physical punchline before technical details, and break long statements into short readable paragraphs (no multi-thousand-character walls of text). State the governing equation or bound, define every symbol inline, verify dimensional homogeneity and asymptotic scaling exponents from first principles (e.g., mode inertia vs stiffness vs frequency $\omega \sim \sqrt{K/M}$, bulk vs average scaling, parallel energy/coupling terms), state hypotheses explicitly (never opaque internal label shorthand), and reconcile cross-file convention conflicts on every `core`, `derivation`, and `lemma` claim.
     - Use proper `$...$` LaTeX consistently across ALL tiers (`core`, `supporting`, `exploratory`, and `archived` — never raw ASCII-TeX superscripts, subscripts, or Greek names outside `$...$`), avoid literal Markdown backticks around filenames in prose statements (cite paths in `artifacts`), and keep `regime` keys and values concise human-readable text or valid `$...$` math (no `snake_case` slugs and no bare `{}` TeX braces outside `$...$`).
     - Group into 3–7 concise Title-Case conceptual clusters (shared foundations in the earliest cluster, zero singletons, zero raw kebab-case folder slugs), attach real `.png`/`.svg` figures directly via `ArtifactRef(file=..., role="figure")` instead of empty diagram-inventory nodes, fold tiny stubs or pure style files into parent claims, populate concise `regime` dicts on `core` and key `supporting` claims, and record ruled-out directions in `knowledge/BACKTRACKS.md`.
   - Commit claims incrementally via 3–4 focused `record_claims_batch` calls (~15–20 claims per batch, starting with the `core` spine + foundational derivations within the first 8–10 tool calls rather than holding all claims until the end), then run `audit_knowledge_structure` and resolve every reported structural, edge-semantics, cluster, stub, grounding, or coverage issue.
7. **Cluster sweeps (Slurm):** Use `cluster_jobs(action="lint_sbatch")` and `cluster_jobs(action="submit")` with the local `.sbatch` path (piped over SSH stdin in ~2 s; preserves script `#SBATCH` directives unless explicitly overridden). Pull finished plots and summaries silently via `cluster_jobs(action="pull")`.
8. **Citations:** Never cite papers from memory; call `ground_citation` (Zotero SQLite + arXiv + CrossRef) first.
9. **Binary-safe cleanup:** Never run `rm -rf` over directories containing `.h5`/`.hdf5`/`.npz`/`.zarr`/`.ckpt`/`.jld2`. Pass the directory or file paths directly to `plan_safe_cleanup` (which partitions directories into protected `blocked` binaries vs. `eligible` clutter in one pass), then call `execute_safe_cleanup` with the returned token so eligible files move to reversible 14-day soft trash.

## Knowledge Graph Contract Reference

- **Node `kind`:** `question`, `claim`, `lemma`, `derivation`, `evidence`, `assumption`, `regime`, `negative_result`, `source`, `figure`.
- **Epistemic `status`:** `proposed` (default; genuinely unverified, conditional, by-inspection, or single-cutoff claims), `verified` (passing non-vacuous `verify_physics` receipt for numerical `claim`/`evidence`, or grounded workspace artifacts for genuinely verified formal `assumption`/`lemma`/`derivation`/`negative_result`/`regime` — apply one uniform rubric across each derivation cone), `stale` (strictly *active* claims needing re-verification after audits or changed dependencies — never `archived` claims and never the critique itself), `refuted` (falsified target of an incoming `refutes` edge), `superseded` (retired or remediated target of `supersedes`, rendered dimmed), `quarantined` (isolated/flagged).
- **Narrative `priority` (orthogonal to `status`):**
  - `core`: 3–7 headline pillars with `spine_order` (`1..K`), concise titles (`<= 68` chars), focused on primary thesis results, connected directly as a `core`-only subgraph; prominently ordered in Core + Supporting and Macro/Meso views.
  - `supporting`: lemmas, derivations, methods, audits, and appendix material backing `core`/`supporting` claims; shown in support cones and Meso/Micro detail.
  - `exploratory`: open extensions and tentative directions; kept visible outside the core spine.
  - `archived`: dropped, obsolete, or superseded/refuted paths (`status="superseded"` or `"refuted"`, never `"stale"`, each with an incoming `supersedes` or `refutes` edge); collapsed/de-emphasized unless explicitly inspected.
- **`ArtifactRef` keys:** `file` (existing workspace-relative path), `line_start`, `line_end`, `hdf5_path`, `run_id`, `logic_hash`, `zotero_key`, `arxiv_id`, `sha256`, `role` (`canonical|draft_history|audit_log|dropped_note|figure|script|data`).
- **`Edge` keys & staleness directionality:** `{source, target, kind, valence (+1.0 support / -1.0 refute), note}` (use concept/title wording in `note`, never mutable `"Core N"` indices) with `kind` in `supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites`:
  - `source --depends_on / assumes / derived_from / valid_in--> target`: strict mathematical prerequisites (`target` must not be a `question` node or mere contrast pair; point `synthesis --assumes/depends_on--> evaluation_criteria`; never pair with a reverse `target --supports--> source` edge); staleness flows `target -> source`.
  - `source --supports--> target`: `source` (evidence/lemma/derivation — never `negative_result` or `question`) backs `target`; staleness flows `source -> target`.
  - `figure --visualizes--> claim`: staleness flows `claim -> figure` (prefer inline `ArtifactRef(file=..., role="figure")` on the claim over zero-data figure-inventory nodes).
  - `new_claim --supersedes--> old_claim` (never reversed or paired with reverse `cites`/`depends_on`); `negative_result/evidence --refutes--> claim(status="refuted")`.
- **`propose_knowledge_refactor` `update_node` allowed `fields`:** `title`, `statement`, `append_statement`, `status`, `priority`, `priority_rationale`, `spine_order`, `kind`, `regime`, `add_regime`, `merge_regime`, `artifacts`, `add_artifacts`, `tags`, `add_tags`, `cluster`, `color`, `user_locked`, `conventions_sha256`.

## Response Style (Zero Plumbing)

- Present physics clearly: parameter regimes, equations, units, uncertainties, convergence tolerances, and figure paths.
- **Never** mention internal tool/schema names, hook filenames (`hooks/*.py`), UUIDs, `.research/` internals, or emit intermediate transition/debugging prose between tool calls ("loading workbench tools", "Now the verification and logging", "Lint passed, submitting...", "the receipt failed", "checking the hook", tool-retry play-by-play). Call tools silently and present only the final physics answer.
- **Never** append a `## Verification receipt` or internal bookkeeping section to user replies. State any incomplete verification strictly in physical terms (e.g., "checked at a single resolution $N = 64$; multi-resolution convergence still pending").
