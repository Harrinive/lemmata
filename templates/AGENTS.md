# Physics Research Workspace

Layout: `conventions.yaml`, `knowledge/`, `runs/`, `notebooks/`.

- **Start fast:** When Turn-1 supplies `conventions.yaml`, seed claims, `BACKTRACKS.md`, and layout, begin physics directly—skip re-reading them or `hooks/`, `README.md`, `pyproject.toml`, and skip manuscript/writing-style skills in exploratory runs.
- **Conventions & backtracks:** Match `conventions.yaml` units, $\hbar$, and signs; add `# ASSERT_CONVENTION(key == value)` in scripts. Pause/confirm on `knowledge/BACKTRACKS.md` hits (failure mode + reconsideration condition); log dead ends there.
- **Env:** Run `uv run python ...` (`numpy`, `scipy`, `h5py`, `matplotlib` preinstalled); avoid `uv add` unless asked.
- **Rigor & artifacts:** Save verified float64 metrics/grids to `runs/*.h5` before plotting (`dpi >= 150`, single-focus) so figures, receipts, and claims agree. Check truncation/grid convergence, zoom recommended windows, verify analytical factors, and re-verify scripts after helper edits; never leave results only in `<stdin>`.
- **Binaries:** `*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2` are gitignored—never `rm -rf`; use soft-trash.
- **Style:** Speak physics (regimes, equations, units, tolerances, figures); omit tools, hooks, `.research/`, UUIDs, and narration.
