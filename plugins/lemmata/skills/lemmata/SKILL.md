---
name: lemmata
description: Workflow cheatsheet for tracked sweeps, Knowledge Map updates, verification, citations, Slurm jobs, and safe cleanup.
---

# Lemmata Tool Workflow

## Query, Conventions & Backtracks
- `query_knowledge`: focus cones, frontier, context packets, refutation, or `include_conventions=True` / `check_files` / `proposed_params` for `ASSERT_CONVENTION` drift and `BACKTRACKS.md` checks (skip on Turn 1 when injected).

## Tracked Sweeps & Verification
1. Wrap sweeps: `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py`
   Print `[i/N] <stage>` in loops. On exit, auto-records new figures/data, runtime, script docstring, and exports `LEMMATA_TRACKED_RUN_ID`.
2. Verify/close: `log_study_run(..., verify={...})` — adopts tracked run ID, auto-discovers HDF5 datasets from `data_files`, and derives health strictly from `verify`/receipts.
3. Standalone `verify_physics` for post-hoc re-signing (`receipt_drift_warning`) or `check_latex_dir`; `inspect_studies` to list studies or slice HDF5/NPZ/CSV.

## Claims, Citations, Cleanup & HPC
- `record_claims`: 1 or N claims + edges. Paragraph 1 of `statement` is the card excerpt; omit default `priority="supporting"` (set `core` or `archived` + optional `archive_reason`); prefer `anchor` over line numbers (`role` and citation `label` auto-derive). Resolve inline `structural_warnings` and `stripped_artifacts_hint`; pass `expected_event_seq`/`expected_semantic_sha256` on updates.
- `propose_knowledge_refactor`: protected/human-edited claims (prefer `append_statement`, `add_artifacts`) and graph refactors (`merge`, `split`, `supersede`, `recluster`).
- `ground_citation` -> attach `arxiv_id`/`zotero_key` in `artifacts`; `safe_cleanup(action="plan"|"execute"|"restore")`; `cluster_jobs` (when configured).
- Multi-file corpus (`survey_research_corpus` -> `record_claims`): read `corpus.md`.
