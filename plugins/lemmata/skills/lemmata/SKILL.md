---
name: lemmata
description: Workflow cheatsheet for tracked sweeps, Knowledge Map updates, verification, citations, Slurm jobs, and safe cleanup.
---

# Lemmata Tool Workflow

## Query, Conventions & Backtracks
- `query_knowledge`: focus cones, frontier, context packets, refutation, or `include_conventions`/`check_files`/`proposed_params` for drift and `BACKTRACKS.md`. Skip startup re-reads (`conventions.yaml`, `hooks/`, `README.md`, `pyproject.toml`) and manuscript skills when Turn-1 injects context.

## Tracked Sweeps & Verification
1. Wrap sweeps: `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py`
   Keep `--study` identical across retries; print `[i/N] <stage>` in loops (auto-records outputs and `LEMMATA_TRACKED_RUN_ID`).
2. Verify/close: `log_study_run(..., verify={...})` adopts tracked run ID, discovers HDF5 datasets, and derives health from `verify`/receipts (pass float64 HDF5 values, not rounded stdout).
3. Standalone `verify_physics` for re-signing (`receipt_drift_warning`) or `check_latex_dir`; `inspect_studies` to list studies or slice HDF5/NPZ/CSV.

## Claims, Citations, Cleanup & HPC
- `record_claims`: 1 or N claims + edges. Paragraph 1 of `statement` is the excerpt; omit default `priority="supporting"` (keep `core` connected, titles `<= 74` chars; `archived` + `archive_reason`); prefer `anchor` over lines (`role`/citation `label` auto-derive). Resolve `structural_warnings` and `stripped_artifacts_hint`; pass `expected_event_seq`/`expected_semantic_sha256` on updates.
- `propose_knowledge_refactor`: protected/human-edited claims (`append_statement`, `add_artifacts`) and refactors (`merge`, `split`, `supersede`, `recluster`).
- `ground_citation` -> attach `arxiv_id`/`zotero_key` to all headline/core claims; `safe_cleanup(action="plan"|"execute"|"restore")`; `cluster_jobs` (when configured).
- Multi-file corpus (`survey_research_corpus` -> `record_claims`): read `corpus.md`.
