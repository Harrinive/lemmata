---
name: lemmata
description: Tracked sweeps, Knowledge Map, verification, citations, Slurm and cleanup.
---

# Lemmata

Use query_knowledge for context packets, dependency cones, refutations, drift or proposed_params. Skip startup re-reads with Turn-1 context. Log ruled-out models/regimes in knowledge/BACKTRACKS.md.

## Sweeps
- Time a pilot. Reserve writing time. Run `uv run python hooks/track_run.py --study "<Title>" -- scripts/stage.py` (title identical across retries).
- Attach HDF5 dimension scales or ordered axis_datasets. Print one `METRICS_JSON: {...}` line of float64 checks to stdout/JSON. log_study_run(run_id=..., verify={}) uses that attempt. Pass metrics explicitly for other formats. Reverify after edits with verify_physics.
- Use inspect_studies to slice data, avoid polling. Check extrema and limiting samples for each model and interval. Test endpoints and interiors. Distinguish samples from bounds. Check the tail above each cutoff. A static gap alone cannot predict transition probability.
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).

## Claims
- record_claims stage-by-stage. Check returned evidence, warnings and related claims. For corrections put `edges=[{"kind":"supersedes","target":"OLD"}]` on the new claim. Recheck affected advice and figures. Use propose_knowledge_refactor for protected claims.
- Use standard physics terms. Define symbols. Summary states the takeaway. Omit plot filenames. Don't recite plotted numbers. Explain the mechanism in the statement. Keep grids/tolerances in receipts.
- Reuse ground_citation on headline/core claims. For curation (core | supporting | archived) and structural_warnings see corpus.md. On concurrent edits use expected_event_seq. Use safe_cleanup for binaries and cluster_jobs for Slurm.
- Name the model and explain switches. Motivate and define diagnostics mathematically. Justify cutoffs. Refer to highlights. Show changes with labels or schematics.
- Group by model when useful. Define shorthand. Distinguish published criteria from chosen proxies. Check that figures show the mechanism.
