---
name: lemmata
description: Tracked sweeps, Knowledge Map, verification, citations, Slurm and cleanup.
---

# Lemmata

Use query_knowledge for context packets, cones, refutations, drift or proposed_params. Skip startup re-reads with Turn-1 context. Log ruled-out models/regimes in lemmata/BACKTRACKS.md.

## Sweeps
- Draft working claims first; time a pilot, leave writing time. Run `lemmata track --study "<Title>" --claim <ID> -- scripts/stage.py` (identical across retries, print `[i/N] <stage>`).
- Attach HDF5 dimension scales/axis_datasets. Print 1 `METRICS_JSON: {...}` float64 line to stdout/JSON for log_study_run(run_id=..., verify={}); pass metrics for other formats; reverify edits with verify_physics.
- Use inspect_studies to slice data, avoid polling. Check extrema/limits per model and interval, endpoints/interiors, samples vs bounds, cutoff tails (static gaps alone miss transitions).
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).

## Claims
- record_claims stage-by-stage; check evidence, warnings, related claims. Put `edges=[{"kind":"supersedes","target":"OLD"}]` on corrections; recheck advice/figures. Use `editorial=True` for wording; protected claims use propose_knowledge_refactor.
- Sentence-case Subject+verb titles (<= 68 chars) stating result/role; no Prove/Show/Define, Title-Case stacks, or "and" bundles; proofs in statement. Edge notes: blank if obvious; else <= 10 words on what crosses the arrow.
- Standard physics terms; define symbols; summary states takeaway; explain mechanism in statement (grids/tolerances in receipts). Omit plot filenames; don't recite plotted numbers.
- Reuse ground_citation on headline/core claims. Claims stay working (human accepts); never self-crosscheck; in autonomous runs, spawn fresh subagents (IDs + evidence only) to cross-check foundations first. Attach .png/.svg/standalone TikZ .tex figures. See corpus.md for curation/structural_warnings; use expected_event_seq, safe_cleanup, cluster_jobs.
- Name model, switches, diagnostics, cutoffs, highlights, labeled schematics. Group by model; define shorthand; separate published criteria from proxies; ensure figures show mechanism.
