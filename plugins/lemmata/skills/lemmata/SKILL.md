---
name: lemmata
description: Lean workflow cheatsheet for tracked sweeps, HDF5-backed views, Knowledge Map updates, online citations, Slurm jobs, and safe cleanup.
---

# Lemmata Workflow Cheatsheet

## 1. Context and Backtracks
- Start from Turn-1 injected conventions and frontier; call `query_knowledge(as_context_packet=True, focus_claim_id=...)` or `include_frontier=True` for cones, hashes, or queues.
- Call `check_conventions_and_backtracks(topic=..., file_paths=[...])` for convention drift or targeted `knowledge/BACKTRACKS.md` lookups.
- Log technical dead ends in `knowledge/BACKTRACKS.md`; record physical obstructions via `refutes` or an open `question`.

## 2. Tracked Sweeps and Views
1. Auto-register and track a run:
   `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py`
   Print `[i/N] <stage>` in loops; capture `LEMMATA_RUN_ID=<run_id>` (legacy `track_run.py <run_id> -- scripts/...` still works).
2. Close in one call:
   `log_study_run(run_id=..., name=..., status="success"|"failed", observables=..., primary_observable=..., observable_labels=..., figures=[...], hdf5_datasets=[...], data_files=[...], verify={...}, views=[...])`.
   Reuse the `study` title across iterations. Standalone `verify_physics` and `inspect_studies(data_path=..., save_view=...)` remain available.
3. Save coordinate grids and axis labels in `.h5` for interactive `views`; keep PNGs single-focus.

## 3. Claims and Concurrency
- `record_claim` / `record_claims_batch`: set a 1-2 sentence `summary` (`<= 180` chars), grounded `artifacts` (`file`, `line_start`, `line_end`, `role`, `label`, `anchor`), and `kind` (`assumption`, `analytic`, `numeric`, `question`). Pass `expected_event_seq` and `expected_semantic_sha256` on updates.
- `propose_knowledge_refactor`: for protected claims (`append_statement`, `add_artifacts`) and refactors (`merge`, `split`, `supersede`, `recluster`). Heed `pending_proposal_warning` so queued PRs stay fresh.

## 4. Literature, HPC, Cleanup, and Corpus
- `ground_citation(query=...)` (`arxiv_id`/`doi`, online without Zotero); `plan_safe_cleanup` -> `execute_safe_cleanup`; `cluster_jobs(action="lint_sbatch"|"submit"|"status"|"pull")`.
- Multi-file corpus (`survey_research_corpus` -> batch synthesis -> `audit_knowledge_structure`): read `corpus.md` beside this file for priority tiers, edge semantics, grounding, and `card_template` rules.
