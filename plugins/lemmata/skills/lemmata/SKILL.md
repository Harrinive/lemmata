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
   - **Technical dead ends vs physical surprises:** Log technical or numerical dead ends (bad ansatz, broken RWA window, unconverged solver) in `knowledge/BACKTRACKS.md`. Record unexpected physical obstructions or mechanism breakdowns as a `negative_result` claim linked to a sharp `question` node so the frontier tracks them.
   - **Hard write fence:** Never edit `contracts/`, never overwrite `verified`, `user_locked`, or human-edited claims directly, and never delete gitignored scientific binaries (`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`).
3. **During simulations:**
   - Run scripts with `uv run python ...` using preinstalled packages (`numpy`, `scipy`, `h5py`, `matplotlib`). Avoid slow `uv add ...` installs unless the researcher requests a third-party package.
   - Add one convention assertion per key matching `conventions.yaml` with exact syntax `# ASSERT_CONVENTION(key == value)` (e.g. `# ASSERT_CONVENTION(hbar == 1)`, `# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))`).
   - Save heavy arrays to `runs/*.h5` (or `outputs/*.h5`) and labeled high-DPI plots (`dpi >= 150`) to `runs/*.png` or `figs/*.png`.
4. **Before reporting verified numbers:**
   - Call `verify_physics` (passing `metrics` and/or `convergence_values` with `convergence_cutoffs` or a cutoff dict, plus `source_files` and `convergence_tol`) and `log_study_run` with separated `physical_params` and `numerical_params`, an exact `primary_observable` key in `observables`, LaTeX `observable_labels` and `parameter_labels`, and explicit `figures`, `hdf5_datasets`, and `source_files`.
5. **Recording conclusions and guarded updates:**
   - Call `record_claim` after substantive calculations, passing `expected_event_seq` and `expected_semantic_sha256` from your context packet when updating an existing claim so concurrent edits convert safely into Knowledge PRs instead of overwriting. Link the exact script, HDF5 dataset, figure, and `run_id`.
   - Calibrate `status` uniformly across each derivation cone: numerical `claim`/`evidence` nodes require a passing non-vacuous `verify_physics` receipt for `status="verified"`; formal definitions, closed-form analytical identities (`derivation`/`lemma`), and explicit counterexamples (`assumption`, `negative_result`, `regime`) may use `status="verified"` when grounded in existing workspace files. Never stamp constituent lemmas `verified` while marking the theorem built from them `proposed` for the same review caveat. Keep `proposed` for unverified, conditional, or single-cutoff claims; keep `stale` strictly for active claims needing re-verification (never `archived`); mark falsified targets `refuted` and retired items `superseded` or `refuted`.
   - Whenever refining or adding evidence to an existing or human-annotated claim, call `propose_knowledge_refactor` with `op: "update_node"` and non-destructive `fields: {"append_statement": "...", "add_artifacts": [...]}` instead of overwriting files or pasting manual diffs in chat.
6. **Organizing a multi-file research corpus:**
   - Start with `survey_research_corpus` to inspect every workstream at equalized token weight, and preserve all learned work (core, supporting, exploratory, and archived).
   - Assign `priority` from the big picture, orthogonal to `status`: `core` (3-7 headline pillars with sequential `spine_order`, titles `<= 68` chars, `core_share <= 0.35`, directly connected core-only subgraph), `supporting` (lemmas, proofs, methods, audits backing `core`/`supporting`), `exploratory` (open extensions and tentative directions), and `archived` (dropped/superseded/refuted paths with `status="superseded"` or `"refuted"`, never `"stale"`, linked by incoming `supersedes` or `refutes`).
   - Enforce strict edge semantics and rigor: `newer --supersedes--> older` (never reversed or paired with reverse `cites`/`depends_on`); forbid redundant antiparallel loops (`A --depends_on/derived_from/assumes--> B` with `B --supports--> A`); mark every `refutes` target `status="refuted"`; never target a `question` with `depends_on`/`derived_from`/`assumes`; never emit `supports` from `negative_result` or `question`; point `synthesis --assumes/depends_on--> evaluation_criteria`; name concepts in edge notes rather than mutable `"Core N"` indices; prefer layered `lemma -> derivation -> core` chains over flat stars.
   - Front-load every statement with a 1-2 sentence physical punchline, split long prose into short paragraphs, state governing equations with inline symbol definitions, verify dimensional homogeneity and asymptotic scaling exponents from first principles, reconcile cross-file convention conflicts, use `$...$` LaTeX consistently across all tiers (no backtick-wrapped filenames in statements, no `snake_case` slugs or bare `{}` in `regime`), group into 3-7 concise Title-Case clusters (no singletons), attach real `.png`/`.svg` figures via `ArtifactRef(file=..., role="figure")`, fold tiny stubs into parent claims, and commit incrementally via `record_claims_batch` followed by `audit_knowledge_structure`.
7. **Cluster sweeps, citations, and safe cleanup:**
   - Use `cluster_jobs(action="lint_sbatch")`, `cluster_jobs(action="submit")`, and `cluster_jobs(action="pull")` for configured Slurm clusters.
   - Always call `ground_citation` before citing literature.
   - Never run `rm -rf` over directories containing scientific binaries; use `plan_safe_cleanup` followed by `execute_safe_cleanup`.

## Knowledge Graph Contract Reference

- **Node `kind`:** `question`, `claim`, `lemma`, `derivation`, `evidence`, `assumption`, `regime`, `negative_result`, `source`, `figure`.
- **Epistemic `status`:** `proposed`, `verified`, `stale` (active claims only), `refuted`, `superseded`, `quarantined`.
- **Narrative `priority`:** `core`, `supporting`, `exploratory`, `archived`.
- **`ArtifactRef` keys:** `file`, `line_start`, `line_end`, `hdf5_path`, `run_id`, `logic_hash`, `zotero_key`, `arxiv_id`, `sha256`, `role` (`canonical|draft_history|audit_log|dropped_note|figure|script|data`).
- **`Edge` directionality (`supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites`):** `source --depends_on/assumes/derived_from/valid_in--> target` flows staleness `target -> source`; `source --supports--> target` flows `source -> target`; `figure --visualizes--> claim` flows `claim -> figure`; `new_claim --supersedes--> old_claim`; `negative_result/evidence --refutes--> claim(status="refuted")`.
- **`propose_knowledge_refactor` `update_node` allowed `fields`:** `title`, `statement`, `append_statement`, `status`, `priority`, `priority_rationale`, `spine_order`, `kind`, `regime`, `add_regime`, `merge_regime`, `artifacts`, `add_artifacts`, `tags`, `add_tags`, `cluster`, `color`, `user_locked`, `conventions_sha256`.

## Response Style (Zero Plumbing)

- Present physics clearly: parameter regimes, equations, units, uncertainties, convergence tolerances, and figure paths.
- Never mention internal tool/schema names, hook filenames (`hooks/*.py`), UUIDs, `.research/` internals, or emit intermediate workflow play-by-play between tool calls. Call tools silently and present only the final physics answer.
- Never append a `## Verification receipt` or bookkeeping section; state remaining verification limits strictly in physical terms (e.g., "checked at a single resolution $N = 64$; multi-resolution convergence still pending").
