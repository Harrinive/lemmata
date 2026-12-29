---
name: lemmata
description: Tracked sweeps, Knowledge Map, verification, citations, Slurm and cleanup.
---

# Lemmata

Use query_knowledge for context packets, cones, refutations, drift or proposed_params. Skip startup re-reads with Turn-1 context. Log ruled-out models/regimes in lemmata/BACKTRACKS.md.

## Sweeps
- Time a pilot; reserve writing time. Run `lemmata track --study "<Title>" -- scripts/stage.py` (title identical across retries).
- Attach HDF5 dimension scales or ordered axis_datasets. Print one `METRICS_JSON: {...}` line of float64 checks to stdout/JSON for log_study_run(run_id=..., verify={}). Pass metrics explicitly for other formats. Reverify after edits with verify_physics.
- Use inspect_studies to slice data, avoid polling. Check extrema/limiting samples per model and interval. Test endpoints/interiors; separate samples from bounds; check tails above cutoffs. Static gaps alone cannot predict transitions.
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).

## Claims
- record_claims stage-by-stage; check evidence, warnings, related claims. Put `edges=[{"kind":"supersedes","target":"OLD"}]` on new corrections; recheck advice/figures. Protected claims use propose_knowledge_refactor.
- Sentence-case statements (Subject+verb, <= 68 chars) stating result or logical role — no "Prove/Show/Define..." verbs, Title-Case noun stacks, or "and" bundles; proof details go in statement. Edge notes: blank if obvious; else <= 10 plain words on what crosses the arrow, never summarizing an endpoint.
- Standard physics terms; define symbols. Summary states the takeaway. Omit plot filenames; don't recite plotted numbers. Explain mechanism in statement; keep grids/tolerances in receipts.
- Reuse ground_citation on headline/core claims. See corpus.md for curation/structural_warnings. Use expected_event_seq on concurrent edits, safe_cleanup for binaries, cluster_jobs for Slurm.
- Name model, explain switches, define diagnostics, justify cutoffs, cite highlights, show changes via labels/schematics. Group by model; define shorthand; separate published criteria from proxies; ensure figures show mechanism.
