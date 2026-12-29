# Lemmata

- Follow MCP schemas. Never read `~/.acpira/plugins/`, `workspace_bin.json` or workbench source. With Turn-1 context, skip re-reads, README.md, pyproject.toml, startup query_knowledge (unless cone/hash/drift) and manuscript/writing-style skills. Pause on backtracks; log ruled-out models/regimes in lemmata/BACKTRACKS.md. Read cited files; skip `archive/`, `obsolete/`, speculative scans. Never edit lemmata/contracts/ or delete binaries; use safe_cleanup.

## Computation
- Time a pilot; reserve writing time. Run `lemmata track --study "<Title>" -- scripts/...` (title identical across retries, no `python -c`). Save float64 HDF5 with dimension scales or ordered axis_datasets.
- Print one `METRICS_JSON: {...}` line of float64 checks to stdout/JSON for log_study_run(run_id=..., verify={}). No inspect_studies polling. Reverify after helper edits.
- Check prefactors, cutoff, mesh convergence. Report extrema with model, interval, units, sample. Test endpoints/interiors; refine off-grid before uniform bounds.
- Plot 1 focused panel/claim (no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).

## Claims
- record_claims stage-by-stage; check evidence/related claims. Link new --supersedes--> old; recheck affected conclusions. Protected claims use propose_knowledge_refactor.
- Link headline/core claims. Sentence-case statements (Subject+verb, <= 74 chars, target <= 68) stating result or role — no "Prove/Show/Define..." verbs, Title-Case stacks, or "and" bundles. Edge notes: blank if obvious; else <= 10 plain words on what crosses the arrow, never summarizing an endpoint.
- Reuse ground_citation; never invent citations. Keep numeric proposed with run_id; never verify questions.
- Standard physics terms; define symbols. Summary states the takeaway. Omit plot filenames; don't recite plotted numbers. Explain mechanism in statement.
- Physics prose, equations, units, tolerances, figures only (no tools, .lemmata/, UUIDs, narration). Name model, explain switches, define diagnostics, justify cutoffs, cite highlights, label changes/schematics.
