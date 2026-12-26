---
name: lemmata
description: Workflow for tracked sweeps, Knowledge Map, verification, citations, Slurm, and cleanup.
---

# Lemmata Tool Workflow

## Query & Conventions
- `query_knowledge`: focus cones, frontier, context packets, refutation, or `include_conventions`/`check_files`/`proposed_params` (drift/`BACKTRACKS.md`). Skip startup re-reads/manuscript skills if Turn-1 injects context. Log ruled-out models/regimes in `knowledge/BACKTRACKS.md`.

## Tracked Sweeps, Figures & Verification
1. Pilot costly sweeps first. Wrap: `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py` (`--study` identical across retries; print `[i/N]` + float64 verify metrics to stdout/JSON). Attach HDF5 dimension scales or ordered `axis_datasets` paths per axis. Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent `--study` (`--plot-only` to polish; no `"Make Figures"` study).
2. Close: `log_study_run(..., verify={...})` adopts run ID + HDF5, uses stdout/JSON verify metrics (avoid `inspect_studies` polling).
3. `verify_physics` to re-sign (`receipt_drift_warning`) or `check_latex_dir`; `inspect_studies` to list studies or slice HDF5/NPZ/CSV.

## Claims and evidence
- `record_claims`: stage-by-stage before the next sweep. `summary` (slide): point to plot/equation/physics (don't recite plotted numbers); `statement` (notes): mechanism/scope, 1 idea/sentence (grids/tolerances in receipts; standard physics terms, no coined/code shorthand, define symbols). Omit `priority="supporting"` (`core` connected, `<= 74` chars; `archived` + `archive_reason`); prefer `anchor`; fix `structural_warnings`/`stripped_artifacts_hint`; pass `expected_event_seq`/`expected_semantic_sha256` on updates.
- `propose_knowledge_refactor`: protected claims (`append_statement`, `add_artifacts`) & refactors (`merge`, `split`, `supersede`, `recluster`).
- `ground_citation` (`arxiv_id`/`zotero_key`) once per paper on headline/core claims; `safe_cleanup(action="plan"|"execute"|"restore")`; `cluster_jobs`; corpus -> `corpus.md`.
