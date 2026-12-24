---
name: lemmata
description: Lean workflow cheatsheet for tracked sweeps, HDF5-backed views, Knowledge Map updates, online citations, Slurm jobs, and safe cleanup.
---

# Lemmata Workflow Cheatsheet

## 1. Context and Backtracks
- Reuse Turn-1 injected conventions, backtracks, and frontier; skip redundant startup calls unless needing a focus cone/hash/new topic (`query_knowledge(as_context_packet=True, include_frontier=True)`).
- Log ruled-out models, regimes, and dead ends in `knowledge/BACKTRACKS.md`. Use `refutes` (not `supports`) when results overturn a premise; avoid `supports` edges closing cycles into upstream dependencies.

## 2. Tracked Sweeps and Views
1. Track substantive sweeps (avoid long unwrapped `python -c` sweeps so live progress appears in Compute Matrix):
   `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py`
   Print `[i/N] <stage>` in loops; capture `LEMMATA_RUN_ID=<run_id>`. Write HDF5 first and plot separately/guarded so figure errors never lose sweep compute.
2. Close in one `log_study_run(run_id=..., status=..., observables=..., primary_observable=..., figures=[...], data_files=[...], verify={...}, views=[...])` call. Reuse `study` across runs; check convergence in both truncation cutoffs and continuous sweep/grid resolution.
3. Store coordinate grids and axis labels in `.h5` for interactive `views`; keep PNGs single-focus.

## 3. Claims and Concurrency
- `record_claim` / `record_claims_batch`: 1-2 sentence `summary` (`<= 180` chars), scannable `statement` (short takeaway + bullets/table, no dense paragraph walls), grounded `artifacts` (files with valid `line_start`/`line_end` + `ground_citation` `arxiv_id`/`zotero_key` pointers; fix on `stripped_artifacts_hint`), and `kind`. Pass `expected_event_seq`/`expected_semantic_sha256` on updates.
- `propose_knowledge_refactor`: protected claims (`append_statement`, `add_artifacts`) and refactors (`merge`, `split`, `supersede`, `recluster`). Heed `pending_proposal_warning`.

## 4. Literature, HPC, Cleanup, and Corpus
- `ground_citation(query=...)` (arXiv/CrossRef online without Zotero) -> attach `arxiv_id`/`zotero_key` (+ `label`/DOI) in claim `artifacts`; `plan_safe_cleanup` -> `execute_safe_cleanup`; `cluster_jobs(action="lint_sbatch"|"submit"|"status"|"pull")`.
- Multi-file corpus (`survey_research_corpus` -> batch synthesis -> `audit_knowledge_structure`): read `corpus.md` beside this file for priority tiers, edge semantics, grounding, and `card_template` rules.
