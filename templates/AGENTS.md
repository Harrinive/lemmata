# Physics Research Workspace

Layout: `conventions.yaml`, `knowledge/`, `runs/`, `notebooks/`.

- **Start fast:** When Turn-1 supplies `conventions.yaml`, seed claims, `BACKTRACKS.md`, and layout, start physics directly; skip re-reading them, `hooks/`, `README.md`, `pyproject.toml`, and manuscript skills.
- **Conventions & backtracks:** Match `conventions.yaml` units, $\hbar$, signs; add `# ASSERT_CONVENTION(key == value)`. Pause on `BACKTRACKS.md` hits; log dead ends there.
- **Env & binaries:** `uv run python ...` (numpy/scipy/h5py/matplotlib preinstalled; avoid `uv add`). Never `rm -rf` binaries (`*.h5`/`*.npz`/`*.zarr`/`*.ckpt`/`*.jld2`); soft-trash.
- **Rigor & figures:** Save float64 HDF5 (`runs/*.h5`) before plotting (`dpi >= 150`, 1-2 panel slide-readable figures; no 4-panel mosaics) in the parent `--study` (`--plot-only` to polish; no `"Make Figures"` study). Check convergence, zoom windows, analytical factors; re-verify after helper edits; no `<stdin>`-only results.
- **Claims & style:** Record stage-by-stage: `summary` (slide) = 1-2 story-first sentences (<= 2 numbers); `statement` (notes) = mechanism/scope, 1 idea/sentence (ladders/grids/tolerances in receipts). Standard physics names only (no coined shorthand/code names; define new symbols). Speak physics; omit tools, hooks, `.research/`, UUIDs, narration.
