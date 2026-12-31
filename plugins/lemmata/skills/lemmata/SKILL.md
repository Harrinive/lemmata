---
name: lemmata
description: Tracked sweeps, Knowledge Map, verification, citations, Slurm and cleanup.
---

# Lemmata

Use query_knowledge for context packets, cones, refutations, drift or proposed_params. Skip startup re-reads with Turn-1 context. Log ruled-out models/regimes in lemmata/BACKTRACKS.md.

## Sweeps
- Open `question` cards for planned sweeps (no placeholder claims); time pilot, leave writing time. Run `lemmata track --study "<Title>" --claim <ID> -- scripts/stage.py` (identical across retries, print `[i/N] <stage>`).
- Save HDF5 axis_datasets. Print 1 `METRICS_JSON: {...}` float64 line (stdout/JSON) for log_study_run(run_id, verify={}); reverify edits with verify_physics.
- Use inspect_studies to slice data, no polling. Check extrema/limits per model/interval, endpoints/interiors, samples vs bounds, cutoff tails.
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).

## Claims
- record_claims stage-by-stage: promote 1-to-1 `question` in place (`numeric`/`analytic`) once measured, or link findings to umbrella questions. `edges=[{"kind":"supersedes","target":"OLD"}]` on corrections; `remove:true` drops edges; `editorial=True` for wording; protected: propose_knowledge_refactor.
- Model/IC/premise change: keep cited switch, log BACKTRACKS.md, supersede `assumption`, never refute true old-regime diagnostics (tag old `regime`, drop active `--supports-->` new assumption + `remove:true` stale `assumes`, or supersede), re-run/supersede/flag stale.
- Sentence-case Subject+verb titles (<=68) for result/role; no Prove/Show/Define, Title-Case stacks, "and" bundles; proofs in statement. Edge notes: blank or <=10 words.
- Standard physics terms/symbols; summary states takeaway; statement gives mechanism (grids/tolerances in receipts). Omit plot filenames; don't recite plotted numbers.
- Reuse ground_citation on core claims. Claims stay draft (human accepts); never self-crosscheck (autonomous: spawn fresh subagents, IDs+evidence, foundations first). Attach .png/.svg/TikZ .tex. See corpus.md for structural_warnings; use expected_event_seq, safe_cleanup, cluster_jobs.
- Name model, switches, diagnostics, cutoffs, highlights, schematics; group by model, separate published criteria from proxies.
