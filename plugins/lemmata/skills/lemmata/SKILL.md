---
name: lemmata
description: Tracked sweeps, Knowledge Map, verification, citations, Slurm and cleanup.
---

# Lemmata

- `query_knowledge` for cones, frontier, context packets, refutation or include_conventions/check_files/proposed_params (drift/BACKTRACKS.md). Skip startup re-reads/manuscript skills with Turn-1 context. Log ruled-out models/regimes in knowledge/BACKTRACKS.md.

## Sweeps
1. Time a pilot to estimate sweep cost. Reserve writing time. Run `uv run python hooks/track_run.py --study "<Title <= 60 chars>" --claim C-01 -- scripts/stage.py` (title identical across retries). Print [i/N] and float64 metrics to stdout/JSON. Attach HDF5 dimension scales or ordered axis_datasets per axis. Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).
2. log_study_run(..., verify={...}) adopts run ID and HDF5. Avoid inspect_studies polling.
3. verify_physics to re-sign (receipt_drift_warning) or check_latex_dir. inspect_studies lists studies or slices HDF5/NPZ/CSV.

## Evidence
- Scripts print extrema, locations, units and scope. Test interiors. Distinguish samples from bounds. For a mean, check the tail above each cutoff. A static gap alone cannot predict transition probability. Recheck revised claims.
- record_claims stage-by-stage before the next sweep. Summary states the takeaway. Omit plot filenames. Don't recite plotted numbers. Give mechanism/scope in statement. Define symbols. Use standard physics terms, no code shorthand. Keep grids/tolerances in receipts. Connect core claims (titles <= 74 chars). Omit default supporting priority. Archive with archive_reason. Prefer anchor. Fix structural_warnings/stripped_artifacts_hint. Pass expected_event_seq/expected_semantic_sha256 on updates.
- propose_knowledge_refactor for protected claims (append_statement, add_artifacts) and merge/split/supersede/recluster.
- ground_citation (arxiv_id/zotero_key) once per paper on headline/core claims. safe_cleanup(action="plan"|"execute"|"restore"), cluster_jobs. See corpus.md.
