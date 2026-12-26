# Physics Research Workspace

- If Turn-1 supplies conventions, claims, `BACKTRACKS.md` and layout, start physics. Skip re-reads, `hooks/`, `README.md`, `pyproject.toml` and manuscript skills.
- Match `conventions.yaml` units, $\hbar$ and signs (`# ASSERT_CONVENTION(key == value)`). Pause on backtrack hits. Log ruled-out models/regimes in `knowledge/BACKTRACKS.md`.
- Use `uv run python` with numpy/scipy/h5py/matplotlib. Soft-trash binaries via `safe_cleanup`. Pilot costly sweeps on a small slice first. Track scripts via `hooks/track_run.py --study "<Title>" -- scripts/...`.
- Save float64 HDF5 under `runs/`. Attach dimension scales or ordered `axis_datasets` paths to every array axis. Print float64 verify metrics to stdout/JSON. Check prefactors, cutoff and mesh convergence. For uniform bounds, refine each observable off-grid even near weak crossings. Check prose against arrays, including exceptions. Re-verify after helper edits.
- Plot 1 focused panel/claim (dpi >= 150, no mosaics/shared PNGs) in parent `--study` (`--plot-only` to polish, no "Make Figures" study).
- Record stage-by-stage before the next sweep. Use standard physics names and define symbols. In `summary`, point to plot/equation/physics (don't recite plotted numbers). Give mechanism and scope in `statement`. Keep tolerances in receipts. Speak physics and omit tools, hooks, `.research/`, UUIDs and narration.
