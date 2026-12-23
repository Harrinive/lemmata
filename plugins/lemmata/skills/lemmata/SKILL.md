---
name: lemmata
description: Silent physics research workflow for computational and theoretical physics repos (conventions, context packets, research frontier, convergence checks, study logging, grounded knowledge claims and PRs, Slurm submission, citations, and binary-safe cleanup).
---

# Lemmata Workbench Workflow

Use the workbench tools directly and silently so the researcher receives pure physics prose, equations, and figures in one clean pass.

**Black-box rule:** Rely on the tool schemas and the contract below. Never inspect `~/.acpira/plugins/`, `workspace_bin.json`, or workbench package `.py`/`.tsx` source files unless the researcher explicitly asks to debug or modify the workbench itself.

## Workflow Steps

1. **Before coding or deriving (read before work):**
   - Call `check_conventions_and_backtracks` first to load units, signs ($\hbar$, frequency/energy units, Fourier sign), ruled-out regimes in `knowledge/BACKTRACKS.md`, and matching `verified`, `stale`, or `refuted` claims. If the requested method or regime matches a ruled-out entry in `knowledge/BACKTRACKS.md`, stop before running any simulation: explain the physical failure mode, state the reconsideration condition or valid alternative, and ask the researcher whether to pivot.
   - Call `query_knowledge(as_context_packet=True, focus_claim_id=...)` (or `query_knowledge(include_frontier=True)` to see the `verify_queue` and `explore_queue`) before modifying code or proposing claims.
   - **Soft read fence and causal-only self-healing:** Start from the context packet's `core_spine`, target dependency cone, and listed artifacts. Skip speculative repo-wide scans and avoid `archive/` or `obsolete/` unless investigating history. If a needed definition, parameter, or contradiction is missing from the cone, do a targeted read of that file; add a dependency edge back to the knowledge graph only when the file supplies a real mathematical or physical prerequisite (never for utility scripts, plotting helpers, or style files).
2. **Exploring vs verifying:**
   - **Exploration (`proposed`, zero friction):** When investigating an open `question` or settling competing `proposed` physical pictures under one `question`, design the cheapest discriminating toy model or extreme-limit check first. Record speculative ideas and quick probes freely as `status="proposed"` without heavy verification contracts.
   - **Technical dead ends vs physical surprises:** Log technical or numerical dead ends (bad ansatz, broken RWA window, unconverged solver) in `knowledge/BACKTRACKS.md`. Record unexpected physical obstructions or mechanism breakdowns as an `analytic` or `numeric` claim with `refutes` or linked to a sharp `question` node so the frontier tracks them.
   - **Hard write fence:** Never edit `contracts/`, never overwrite `verified`, `user_locked`, or human-edited claims directly, and never delete gitignored scientific binaries (`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`).
3. **During simulations:**
   - Run scripts with `uv run python ...` using preinstalled packages (`numpy`, `scipy`, `h5py`, `matplotlib`). Avoid slow `uv add ...` installs unless the researcher requests a third-party package.
   - Add one convention assertion per key matching `conventions.yaml` with exact syntax `# ASSERT_CONVENTION(key == value)` (e.g. `# ASSERT_CONVENTION(hbar == 1)`, `# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))`).
   - Save heavy arrays to `runs/*.h5` (or `outputs/*.h5`) and labeled high-DPI plots (`dpi >= 150`) to `runs/*.png` or `figs/*.png`.
4. **Before reporting verified numbers:**
   - Call `verify_physics` (passing `metrics` and/or `convergence_values` with `convergence_cutoffs` or a cutoff dict, plus `source_files` and `convergence_tol`) and `log_study_run` with separated `physical_params` and `numerical_params`, an exact `primary_observable` key in `observables`, LaTeX `observable_labels` and `parameter_labels`, and explicit `figures`, `hdf5_datasets`, and `source_files`.
5. **Recording conclusions and guarded updates:**
   - Update unverified draft claims directly via `record_claim` or `record_claims_batch` after substantive calculations, passing `expected_event_seq` and `expected_semantic_sha256` from your context packet on updates so concurrent edits convert safely into Knowledge PRs instead of overwriting. Always supply a first-class `summary` (1-2 short complete sentences stating the actual claim or result, target `<= 180` characters, never setup or motivation) and ground-truth `ArtifactRef` pointers (`file`, exact `line_start` and `line_end`, `role`, plus concise `label` and drift-resistant `anchor` such as `\label{...}` or `def ...`; never use lazy `line_start: 1` on long `.tex` or `.py` files). Link the exact script, HDF5 dataset, figure, and `run_id`.
   - Calibrate `status` uniformly across each derivation cone using the 4 orthogonal `kind` values: `numeric` (default, fail-closed) strictly requires a passing non-vacuous `verify_physics` receipt for `status="verified"`; `assumption` and `analytic` may use `status="verified"` when grounded in existing workspace files; `question` can never be `verified`. Never stamp constituent `analytic` claims `verified` while marking the theorem built from them `proposed` for the same review caveat. Keep `proposed` for unverified, conditional, or single-cutoff claims; keep `stale` strictly for active claims needing re-verification (never `archived`); mark falsified targets `refuted` and retired items `superseded` or `refuted`.
   - For `verified`, `user_locked`, or human-edited claims, and for multi-node structural refactors (`merge`, `split`, `supersede`, `recluster`), call `propose_knowledge_refactor` with non-destructive `op: "update_node"` `fields: {"append_statement": "...", "add_artifacts": [...]}` (or `op: "delete_node"` when retiring an invalid node) instead of overwriting files or pasting manual diffs in chat.
6. **Organizing a multi-file research corpus:**
   - Start with `survey_research_corpus` to inspect every workstream at equalized token weight, and preserve all learned work (core, supporting, exploratory, and archived).
   - Assign `priority` from the big picture, orthogonal to `status`: `core` (3-7 headline pillars with sequential `spine_order`, titles `<= 68` chars, `core_share <= 0.35`, directly connected core-only subgraph), `supporting` (lemmas, proofs, methods, audits backing `core`/`supporting`), `exploratory` (open extensions and tentative directions), and `archived` (dropped/superseded/refuted paths with `status="superseded"` or `"refuted"`, never `"stale"`, linked by incoming `supersedes` or `refutes`).
   - Enforce strict edge semantics and rigor: `newer --supersedes--> older` (never reversed or paired with reverse `cites`/`depends_on`); forbid redundant antiparallel loops (`A --depends_on/derived_from/assumes--> B` with `B --supports--> A`); mark every `refutes` target `status="refuted"`; never target a `question` with `depends_on`/`derived_from`/`assumes`; never emit `supports` from a `question`; point `synthesis --assumes/depends_on--> evaluation_criteria`; name concepts in edge notes rather than mutable `"Core N"` indices; prefer layered `assumption -> analytic -> numeric/core` chains over flat stars.
   - Write a crisp `summary` (1-2 short complete sentences stating the actual result, target `<= 180` chars) on every claim, front-load every statement with the physical punchline, split long prose into short paragraphs, state governing equations with inline symbol definitions, verify dimensional homogeneity and asymptotic scaling exponents from first principles, reconcile cross-file convention conflicts, use `$...$` LaTeX consistently across all tiers (no backtick-wrapped filenames in statements, no `snake_case` slugs or bare `{}` in `regime`), group into 3-7 concise Title-Case clusters (no singletons), attach real `.png`/`.svg` figures via `ArtifactRef(file=..., role="figure")` and exact source ranges (`line_start`/`line_end`/`label`/`anchor`), fold tiny stubs into parent claims, and commit incrementally via `record_claims_batch` followed by `audit_knowledge_structure`.
7. **Cluster sweeps, citations, and safe cleanup:**
   - Use `cluster_jobs(action="lint_sbatch")`, `cluster_jobs(action="submit", claim_ids=[...])`, and `cluster_jobs(action="pull")` for configured Slurm clusters (pass optional `claim_ids` on submit so active sweeps attach to their target claims).
   - Always call `ground_citation` before citing literature.
   - Never run `rm -rf` over directories containing scientific binaries; use `plan_safe_cleanup` followed by `execute_safe_cleanup`.

## Knowledge Graph Contract Reference

- **Node `kind` (strictly 4 orthogonal values):** `assumption` (premises, definitions, operational scope, parameter regimes), `analytic` (mathematical derivations, theorems, lemmas, analytical obstructions), `numeric` (default, fail-closed; simulations, sweeps, numerical audits, empirical checks), `question` (open research questions, never `verified`).
- **Epistemic `status`:** `proposed`, `verified`, `stale` (active claims only), `refuted`, `superseded`, `quarantined`.
- **Narrative `priority`:** `core`, `supporting`, `exploratory`, `archived`.
- **Claim `summary`:** 1-2 short complete sentences (target `<= 180` chars) stating the actual claim or result verbatim for compact cards; never setup or motivation.
- **Card template (`card_template`, optional closed set chosen strictly by backing evidence):**
  - `statement_only`: Text-led claim backed by prose, equations, proofs, definitions, assumptions, or qualitative obstructions with no central figure or parameter table.
  - `regime_summary`: Claim anchored by quantitative regime conditions, parameter bounds, convergence tolerances, or benchmark numbers alongside text, with no central figure.
  - `figure_split`: Balanced claim supported equally by text and a compact, square, or vertical figure that should be read alongside the statement.
  - `figure_wide`: Claim backed by a wide, panoramic, or multi-panel horizontal figure (such as side-by-side subplots or sweep comparisons) paired with a concise takeaway.
  - `figure_focus`: Figure-driven claim where a dense plot, phase diagram, or schematic carries the main evidence and needs primary focus with only a short headline.
- **`ArtifactRef` keys:** `file`, `line_start`, `line_end`, `label` (concise human description), `anchor` (drift-resistant anchor like `\label{...}` or `def ...`), `hdf5_path`, `run_id`, `logic_hash`, `zotero_key`, `arxiv_id`, `sha256`, `role` (`canonical|draft_history|audit_log|dropped_note|figure|script|data`).
- **`Edge` directionality (`supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites`):** `source --depends_on/assumes/derived_from/valid_in--> target` flows staleness `target -> source`; `source --supports--> target` flows `source -> target`; `figure --visualizes--> claim` flows `claim -> figure`; `new_claim --supersedes--> old_claim`; `analytic/numeric --refutes--> claim(status="refuted")`.
- **`propose_knowledge_refactor` operations and `update_node` `fields`:** ops `update_node`, `add_edge`, `remove_edge`, `delete_node`, `merge`, `split`, `supersede`, `recluster`; `update_node` allowed `fields`: `title`, `summary`, `statement`, `append_statement`, `status`, `priority`, `priority_rationale`, `spine_order`, `kind`, `regime`, `add_regime`, `merge_regime`, `artifacts`, `add_artifacts`, `tags`, `add_tags`, `cluster`, `color`, `card_template`, `user_locked`, `conventions_sha256`.

## Response Style (Zero Plumbing)

- Present physics clearly: parameter regimes, equations, units, uncertainties, convergence tolerances, and figure paths.
- Never mention internal tool/schema names, hook filenames (`hooks/*.py`), UUIDs, `.research/` internals, or emit intermediate workflow play-by-play between tool calls. Call tools silently and present only the final physics answer.
- Never append a `## Verification receipt` or bookkeeping section; state remaining verification limits strictly in physical terms (e.g., "checked at a single resolution $N = 64$; multi-resolution convergence still pending").
