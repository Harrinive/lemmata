# Physics

- With Turn-1 conventions, claims, BACKTRACKS.md and layout, skip re-reads, hooks/, README.md, pyproject.toml and manuscript skills. Match conventions.yaml units, $\hbar$ and signs (`# ASSERT_CONVENTION(key == value)`). Pause on backtrack hits. Log ruled-out models/regimes in knowledge/BACKTRACKS.md.
- Time a pilot. Reserve writing time. Use `uv run python hooks/track_run.py --study "<Title>" -- scripts/...`. Soft-trash binaries via safe_cleanup.
- Save float64 HDF5 in runs/ with dimension scales or ordered axis_datasets. Print one `METRICS_JSON: {...}` line of float64 checks to stdout/JSON for log_study_run(run_id=..., verify={}). Reverify after helper edits.
- Check prefactors, cutoff and mesh convergence. Keep each model's extrema with its interval, units and limiting sample. Test endpoints and interiors. Refine off-grid before claiming uniform bounds.
- Plot 1 focused panel/claim (dpi >= 150, no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).
- Record stage-by-stage. Check related claims before continuing. Link corrections with supersedes. Use standard physics terms. Summary states the takeaway. Omit plot filenames. Don't recite plotted numbers. Give mechanism/scope in statement. Speak physics and omit tools, hooks, .research/, UUIDs and narration.
