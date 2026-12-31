# Lemmata

- Follow MCP schemas; skip ~/.acpira/plugins/, workspace_bin.json, workbench source, archive/, obsolete/, speculative scans. With Turn-1 context, skip re-reads, README.md, pyproject.toml, startup query_knowledge (unless cone/hash/drift), manuscript/writing-style skills. Pause on backtracks; log ruled-out models/regimes in lemmata/BACKTRACKS.md. Read cited files; never edit lemmata/contracts/ or delete binaries (safe_cleanup).

## Computation
- Draft working claims first; time a pilot, leave writing time. Run `lemmata track --study "<Title>" --claim <ID> -- scripts/...` (identical across retries, print `[i/N] <stage>`, no `python -c`). Save float64 HDF5 with dimension scales/axis_datasets.
- Print 1 `METRICS_JSON: {...}` float64 line to stdout/JSON for log_study_run(run_id=..., verify={}); avoid inspect_studies polling; reverify after helper edits.
- Check prefactors, cutoff, mesh convergence; report extrema (model, interval, units, sample); test endpoints/interiors, refine off-grid before uniform bounds.
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).

## Claims
- record_claims stage-by-stage; check evidence/related claims; new --supersedes--> old, recheck conclusions. Protected: propose_knowledge_refactor.
- Link headline/core claims. Sentence-case Subject+verb titles (<= 74, target <= 68) stating result/role; no Prove/Show/Define, Title-Case stacks, "and" bundles. Edge notes: blank if obvious, else <= 10 words on handoff.
- Reuse ground_citation; never invent citations. Claims stay working (human accepts); never self-crosscheck; in autonomous runs, spawn fresh subagents (IDs + evidence only) to cross-check foundations first. Attach .png/.svg/standalone TikZ .tex figures.
- Standard physics terms; define symbols. Summary states takeaway; statement explains mechanism. Omit plot filenames; don't recite plotted numbers.
- Physics prose, equations, units, tolerances, figures only (no tools, .lemmata/, UUIDs, narration). Name model, switches, diagnostics, cutoffs, highlights, schematics.
