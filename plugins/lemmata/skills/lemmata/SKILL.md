---
name: lemmata
description: Tracked sweeps, Knowledge Map, verification, citations, Slurm and cleanup.
---

# Lemmata

Use query_knowledge for context packets, cones, refutations, drift or proposed_params. Skip startup re-reads with Turn-1 context. Log ruled-out models/regimes in BACKTRACKS.md.

## Sweeps
- Open `question` cards for planned sweeps; time pilot, leave writing time. Run `lemmata track --study "<T>" --claim <ID> -- scripts/stage.py` (identical across retries, print `[i/N] <stage>`).
- Save HDF5 axis_datasets; 1 `METRICS_JSON: {...}` float64 line (stdout/JSON) for log_study_run(run_id, verify={}); reverify via verify_physics.
- Slice data via inspect_studies (no polling). Check extrema/limits per model/interval, endpoints/interiors, bounds, cutoff tails.
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures"); plain axes (units/denominators), controls, setup (no raw code keys) + `figure_captions`.

## Claims
- record_claims stage-by-stage: promote 1-to-1 `question` in place (`numeric`/`analytic`) or link umbrella questions. `edges=[{"kind":"supersedes","target":"OLD"}]` on fixes; `remove:true` drops edges; `editorial=True` for wording; protected: propose_knowledge_refactor.
- Model/IC/premise change: keep switch, log BACKTRACKS.md, supersede `assumption`, keep true old-regime diagnostics unrefuted (tag old `regime`, drop `--supports-->` new + `remove:true` stale `assumes`, or supersede), re-run/flag stale.
- Sentence-case Subject+verb titles (<=68) for result/role; no Prove/Show/Define, Title-Case/"and" bundles; proofs in statement. Edge notes: blank or <=10w.
- Standard physics terms/symbols (define jargon/shorthand); summary: takeaway, statement: mechanism & surprises (grids/tolerances in receipts). Omit plot filenames; don't recite plotted numbers.
- ground_citation on core; claims stay draft (human accepts); never self-crosscheck (autonomous: spawn fresh subagents, IDs+evidence, foundations first). Attach .png/.svg/TikZ .tex + caption `label`. See corpus.md for structural_warnings; use expected_event_seq, safe_cleanup, cluster_jobs.
- Name model, switches, diagnostics, cutoffs, highlights, schematics; group by model, separate published criteria from proxies.
