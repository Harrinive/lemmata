---
name: lemmata
description: Workflow for tracked sweeps, Knowledge Map, verification, citations, Slurm, and cleanup.
---

# Lemmata Tool Workflow

## Query & Conventions
- `query_knowledge`: focus cones, frontier, context packets, refutation, or `include_conventions`/`check_files`/`proposed_params` (drift/`BACKTRACKS.md`). Skip startup re-reads/manuscript skills if Turn-1 injects context. Log ruled-out models/regimes in `knowledge/BACKTRACKS.md`.

## Tracked Sweeps, Figures & Verification
1. Wrap: `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py` (`--study` identical across retries; print `[i/N] <stage>` and float64 verify metrics to stdout/JSON). Plot 1-2 panel figures in parent `--study` (`--plot-only` to polish; no `"Make Figures"` study).
2. Close: `log_study_run(..., verify={...})` adopts tracked run ID, discovers HDF5, derives health-pass float64 stdout/JSON metrics directly (avoid `inspect_studies` polling).
3. `verify_physics` to re-sign (`receipt_drift_warning`) or `check_latex_dir`; `inspect_studies` to list studies or slice HDF5/NPZ/CSV.

## Claims, Citations, Cleanup & HPC
- `record_claims`: stage-by-stage (1/N claims + edges). `summary` (slide): 1-2 short sentences, `<= 2` headline numbers; `statement` (notes): mechanism/scope, 1 idea/sentence (grids/tolerances in receipts; standard physics terms, no coined/code shorthand, define new symbols). Omit `priority="supporting"` (`core` connected, `<= 74` chars; `archived` + `archive_reason`); prefer `anchor`; fix `structural_warnings`/`stripped_artifacts_hint`; pass `expected_event_seq`/`expected_semantic_sha256` on updates.
- `propose_knowledge_refactor`: protected claims (`append_statement`, `add_artifacts`) & refactors (`merge`, `split`, `supersede`, `recluster`).
- `ground_citation` (`arxiv_id`/`zotero_key`) on headline/core claims; `safe_cleanup(action="plan"|"execute"|"restore")`; `cluster_jobs`; corpus -> `corpus.md`.
