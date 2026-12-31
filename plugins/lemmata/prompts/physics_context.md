# Lemmata

- Use MCP schemas; skip ~/.acpira/plugins/, workspace_bin.json, workbench source, archive/, obsolete/, speculative scans. With Turn-1 context, skip re-reads, README, pyproject.toml, startup query_knowledge (unless cone/hash/drift), manuscript/writing-style skills. Pause on backtracks; log ruled-out models/regimes in BACKTRACKS.md. Never edit lemmata/contracts/ or rm binaries (safe_cleanup).

## Computation
- Open `question` cards for planned sweeps (no placeholders); time pilot, leave writing time. Run `lemmata track --study "<T>" --claim <ID> -- scripts/...` (identical across retries, print `[i/N] <stage>`, no `python -c`). Save float64 HDF5 (axis_datasets).
- Print 1 METRICS_JSON: {...} float64 line (stdout/JSON) for log_study_run(run_id, verify={}); no inspect_studies polling; reverify edits.
- Check prefactors/cutoff/mesh; extrema (model, interval, units); endpoints/interiors, refine off-grid.
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures").

## Claims
- record_claims stage-by-stage: promote 1-to-1 `question` in place (`numeric`/`analytic`) or link findings to umbrella questions; new --supersedes--> old; protected: propose_knowledge_refactor.
- Model/IC/premise change: keep cited switch, log BACKTRACKS.md, supersede assumption, don't refute true old-regime diagnostics (tag old regime, drop --supports--> new assumption + remove:true stale assumes, or supersede), recheck/supersede/flag stale.
- Link headline/core claims; sentence-case Subject+verb titles (<= 74; no Prove/Show/Define, Title-Case stacks, "and" bundles); edge notes <=10w.
- Reuse ground_citation; claims stay draft (human accepts); never self-crosscheck (autonomous: spawn fresh subagents, IDs+evidence, foundations first); attach .png/.svg/TikZ .tex.
- Standard physics terms/symbols; summary: takeaway, statement: mechanism; omit plot filenames, don't recite plotted numbers.
- Physics prose, equations, units, tolerances, figures only (no tool/.lemmata/UUIDs). Name model, switches, diagnostics, cutoffs, highlights, schematics.
