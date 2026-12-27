# Physics Research Workspace

Layout: `conventions.yaml`, `knowledge/`, `runs/`, `notebooks/`.

- **Start fast:** If Turn-1 supplies conventions, seed claims, `BACKTRACKS.md`, and layout, start physics directly; skip re-reads, `hooks/`, `README.md`, `pyproject.toml`, manuscript skills.
- **Conventions & backtracks:** Match `conventions.yaml` units/$\hbar$/signs (`# ASSERT_CONVENTION(key == value)`). Pause on `BACKTRACKS.md` hits; log ruled-out models/regimes in `knowledge/BACKTRACKS.md`.
- **Env & binaries:** `uv run python ...` (numpy/scipy/h5py/matplotlib preinstalled; avoid `uv add`). Soft-trash binaries (`*.h5`/`*.npz`/`*.zarr`/`*.ckpt`/`*.jld2`), never `rm -rf`.
- **Rigor & figures:** Save float64 HDF5 (`runs/*.h5`), print float64 verify metrics (stdout/JSON), plot 1 focused panel/claim (`dpi >= 150`; no mosaics/shared PNGs) in parent `--study` (`--plot-only` to polish; no `"Make Figures"` study). Check convergence, zoom windows, analytical factors; re-verify after helper edits; no `<stdin>`-only sweeps.
- **Claims & style:** Record stage-by-stage: `summary` (slide) = physical takeaway (omit plot filenames, don't recite plotted numbers); `statement` (notes) = mechanism/scope, 1 idea/sentence (grids/tolerances in receipts). Standard physics names only (no coined/code shorthand; define new symbols). Speak physics; omit tools, hooks, `.research/`, UUIDs, narration.
