# Physics

- With Turn-1 context, skip re-reads, hooks/, README.md, pyproject.toml and manuscript skills. Match conventions.yaml (`# ASSERT_CONVENTION(key == value)`). Pause on backtrack hits. Log ruled-out models/regimes in knowledge/BACKTRACKS.md.
- Time a pilot. Allow writing time. Use `uv run python hooks/track_run.py --study "<Title>" -- scripts/...`. Soft-trash binaries via safe_cleanup.
- Save float64 HDF5 with dimension scales or ordered axis_datasets. Print one `METRICS_JSON: {...}` line of float64 checks to stdout/JSON for log_study_run(run_id=..., verify={}). Reverify after helper edits.
- Check prefactors, cutoff and mesh convergence. Report extrema with model, interval, units and sample. Test endpoints and interiors. Refine off-grid before claiming uniform bounds.
- Plot 1 focused panel/claim (dpi >= 150, no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).
- Record stage-by-stage. Check related claims. Link corrections with supersedes. Use standard physics terms. Summary states the takeaway. Omit plot filenames. Don't recite plotted numbers. Explain the mechanism in the statement. Omit tools, hooks, .research/, UUIDs and narration.
- Name the model and explain switches. Motivate and define diagnostics mathematically. Justify cutoffs. Refer to highlights. Show changes with labels or schematics.
