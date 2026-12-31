---
name: lemmata
description: Tracked sweeps, Knowledge Map, verification, citations, Slurm, cleanup.
---

# Lemmata

query_knowledge: context packets, cones, refutations, drift, proposed_params. Turn-1 context: skip re-reads. Log ruled-out models/regimes in BACKTRACKS.md.

## Sweeps
- Open `question` cards for planned sweeps; time pilot, leave write time. `lemmata track --study "<T>" --claim <ID> -- scripts/stage.py` (identical across retries, print `[i/N] <stage>`).
- HDF5 axis_datasets; 1 METRICS_JSON float64 line (stdout/JSON)->log_study_run(run_id, verify={}); reverify via verify_physics.
- Slice via inspect_studies (no polling). Check extrema/limits (model/interval), endpoints/interiors, bounds, cutoff tails.
- Dedicated figure(s)/claim in parent --study (--plot-only, no "Make Figures", no shared PNGs/mosaics): 1 quantity/unit per y-axis (stack coupled subplots; no mixed/twin axes); plain axes (denominators, controls, setup; no raw code keys) + `figure_captions`.

## Claims
- record_claims stage-by-stage (1 slide/step per claim; share run_id/receipt): 1-step `question`->promote in place (numeric/analytic); multi-step/parallel->split linked claims, promote capstone (depends_on) or --supersedes--> `question`; open umbrella->keep linked. `edges=[{"kind":"supersedes","target":"OLD"}]`; remove:true drops edges; editorial=True; protected: propose_knowledge_refactor.
- Model/IC/premise change: keep switch, BACKTRACKS.md, supersede assumption, don't refute true old-regime diagnostics (tag regime, drop --supports--> new+remove:true assumes, or supersede); flag stale.
- Sentence-case Subject+verb titles (<=68; no Prove/Show/Define, Title-Case/"and" bundles); proofs in statement; notes<=10w.
- Standard physics terms (define jargon/shorthand); summary=takeaway, statement=mechanism/surprises (grids/tols in receipts). Omit plot filenames; don't recite plotted numbers.
- ground_citation on core; claims stay draft (human accepts); no self-crosscheck (autonomous: spawn fresh subagents, IDs+evidence, foundations first); .png/.svg/TikZ + caption `label`. See corpus.md (structural_warnings); expected_event_seq, safe_cleanup, cluster_jobs.
- Name model, switches, diagnostics, cutoffs, highlights, schematics; group by model, separate criteria from proxies.
