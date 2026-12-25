---
name: lemmata
description: Workflow cheatsheet for tracked sweeps, Knowledge Map updates, verification, citations, Slurm jobs, and safe cleanup.
---

# Lemmata Tool Workflow

## Query & Conventions
- `query_knowledge`: focus cones, frontier, context packets, refutation, or `include_conventions`/`check_files`/`proposed_params` for drift/`BACKTRACKS.md`. Skip startup re-reads and manuscript skills when Turn-1 injects context.

## Tracked Sweeps, Figures & Verification
1. Wrap sweeps: `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py`
   Keep `--study` identical across retries; print `[i/N] <stage>` in loops. Plot 1-2 panel figures in the parent `--study` (`--plot-only` to polish; no `"Make Figures"` study).
2. Close/verify: `log_study_run(..., verify={...})` adopts tracked run ID, discovers HDF5 datasets, derives health from `verify`/receipts (pass float64 HDF5 values, not rounded stdout).
3. `verify_physics` to re-sign (`receipt_drift_warning`) or `check_latex_dir`; `inspect_studies` to list studies or slice HDF5/NPZ/CSV.

## Claims, Citations, Cleanup & HPC
- `record_claims`: stage-by-stage (1 or N claims + edges). Para 1 (`summary`/slide): 1-2 story sentences, <= 2 numbers; rest (`statement`/notes): mechanism/scope, 1 idea/sentence (ladders/grids/tolerances in receipts; standard physics terms, no coined shorthand/code names, define new symbols). Omit default `priority="supporting"` (`core` connected, `<= 74` chars; `archived` + `archive_reason`); prefer `anchor` over lines; fix `structural_warnings`/`stripped_artifacts_hint`; pass `expected_event_seq`/`expected_semantic_sha256` on updates.
- `propose_knowledge_refactor`: protected claims (`append_statement`, `add_artifacts`) & refactors (`merge`, `split`, `supersede`, `recluster`).
- `ground_citation` (`arxiv_id`/`zotero_key`) on headline/core claims; `safe_cleanup(action="plan"|"execute"|"restore")`; `cluster_jobs`; corpus -> `corpus.md`.
