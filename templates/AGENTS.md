# Physics

- With Turn-1 conventions, claims, BACKTRACKS.md and layout, skip re-reads, hooks/, README.md, pyproject.toml and manuscript skills.
- Match conventions.yaml units, $\hbar$ and signs (`# ASSERT_CONVENTION(key == value)`). Pause on backtrack hits. Log ruled-out models/regimes in knowledge/BACKTRACKS.md.
- Time a pilot to estimate sweep cost. Reserve time to interpret. Run `uv run python hooks/track_run.py --study "<Title>" -- scripts/...` (numpy/scipy/h5py/matplotlib). Soft-trash binaries via safe_cleanup.
- Save float64 HDF5 in runs/ with dimension scales or ordered axis_datasets per axis. Print float64 checks to stdout/JSON. Check prefactors, cutoff and mesh convergence. Reverify after helper edits.
- Scripts print computed extrema, locations, units and scope. For uniform bounds, test interiors and refine each observable off-grid even near weak crossings. Justify advice from observables. Recheck revised claims against arrays.
- Plot 1 focused panel/claim (dpi >= 150, no mosaics/shared PNGs) in parent --study (--plot-only, no "Make Figures" study).
- Record stage-by-stage before the next sweep. Define symbols. Use standard physics terms. Summary states the takeaway. Omit plot filenames. Don't recite plotted numbers. Give mechanism/scope in statement. Keep tolerances in receipts. Speak physics and omit tools, hooks, .research/, UUIDs and narration.
