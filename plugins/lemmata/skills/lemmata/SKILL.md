---
name: lemmata
description: Lean workflow cheatsheet for tracked sweeps, HDF5-backed views, Knowledge Map updates, online citations, Slurm jobs, and safe cleanup.
---

# Lemmata Workflow Cheatsheet

## 1. Context and Backtracks
- Reuse Turn-1 conventions, backtracks, and frontier; skip redundant startup calls unless needing a focus cone/hash/new topic (`query_knowledge(as_context_packet=True, include_frontier=True)`).
- Log ruled-out models, regimes, and dead ends in `knowledge/BACKTRACKS.md`. Use `refutes` (not `supports`) to overturn a premise; never target `question` with `depends_on` or close cycles via `supports`.

## 2. Tracked Sweeps, Receipts, and Views
1. Track sweeps (no unwrapped `python -c` sweeps):
   `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py`
   Print `[i/N] <stage>` in loops; capture `LEMMATA_RUN_ID=<run_id>`. Persist final verification numbers to HDF5 before plotting (separate/guarded) so figures and claims never disagree on boundaries.
2. Close in one `log_study_run(run_id=..., status=..., observables=..., primary_observable=..., figures=[...], data_files=[...], verify={...}, views=[...])`. Reuse `study`; verify truncation and grid convergence. Avoid editing shared helpers post-receipt (or re-verify affected scripts on `receipt_drift_warning`).
3. Store coordinate grids and axis labels in `.h5` for interactive `views`; keep PNGs single-focus.

## 3. Claims and Concurrency
- `record_claim` / `record_claims_batch`: 1-2 sentence `summary` (`<= 180` chars), scannable `statement` (takeaway + bullets/table), grounded `artifacts` (valid `line_start`/`line_end` + `ground_citation` pointers; fix on `stripped_artifacts_hint`), and `kind`. Group `>= 6` claims into `>= 2` thematic `cluster`s with unique `spine_order`. Pass `expected_event_seq`/`expected_semantic_sha256` on updates.
- `propose_knowledge_refactor`: protected claims (`append_statement`, `add_artifacts`) and refactors (`merge`, `split`, `supersede`, `recluster`). Heed `pending_proposal_warning`.

## 4. Literature, HPC, Cleanup, and Corpus
- Bound `ground_citation(query=...)` to papers you cite -> attach `arxiv_id`/`zotero_key` (+ `label`/DOI) in `artifacts`; `plan_safe_cleanup` -> `execute_safe_cleanup`; `cluster_jobs(action="lint_sbatch"|"submit"|"status"|"pull")`.
- Multi-file corpus (`survey_research_corpus` -> batch synthesis -> `audit_knowledge_structure`): read `corpus.md` beside this file for priority tiers, edges, grounding, and `card_template` rules.
