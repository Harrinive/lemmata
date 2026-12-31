# Lemmata

- Follow MCP schemas; skip ~/.acpira/plugins/, workspace_bin.json, workbench source, archive/, obsolete/, speculative scans. With Turn-1 context, skip re-reads, README, pyproject.toml, startup query_knowledge (unless cone/hash/drift), manuscript/writing-style skills. Pause on backtracks; log ruled-out models/regimes in BACKTRACKS.md. Never edit lemmata/contracts/ or delete binaries (safe_cleanup).

## Computation
- Draft working claims first; time pilot, leave writing time. Run `lemmata track --study "<Title>" --claim <ID> -- scripts/...` (identical across retries, print `[i/N] <stage>`, no `python -c`). Save float64 HDF5 (`axis_datasets`).
- Print 1 `METRICS_JSON: {...}` float64 line (stdout/JSON) for log_study_run(run_id, verify={}); no inspect_studies polling; reverify edits.
- Check prefactors/cutoff/mesh; report extrema (model, interval, units); test endpoints/interiors, refine off-grid.
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).

## Claims
- record_claims stage-by-stage; new --supersedes--> old; protected: propose_knowledge_refactor.
- Model/IC/premise change: keep prior switch if cited, log BACKTRACKS.md, record/supersede `assumption`, don't refute true old-regime diagnostics (tag old `regime`, move out of active sections `--supports-->` new assumption + `remove:true` stale `assumes`, or supersede), recheck/supersede or flag stale affected.
- Link headline/core claims; sentence-case Subject+verb titles (<= 74, target <=68; no Prove/Show/Define, Title-Case stacks, "and" bundles); edge notes <=10 words.
- Reuse ground_citation; claims stay working (human accepts); never self-crosscheck (autonomous: spawn fresh subagents with IDs+evidence on foundations first). Attach .png/.svg/TikZ .tex.
- Standard physics terms/symbols; summary states takeaway, statement explains mechanism; omit plot filenames, don't recite plotted numbers.
- Physics prose, equations, units, tolerances, figures only (no tool/.lemmata/UUIDs). Name model, switches, diagnostics, cutoffs, highlights, schematics.
