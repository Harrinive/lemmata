# Physics Research Workspace

Layout: `conventions.yaml`, `knowledge/`, `runs/`, `notebooks/`.

- **Conventions & backtracks:** Match `conventions.yaml` units, $\hbar$, and signs; add `# ASSERT_CONVENTION(key == value)` in scripts. Pause and confirm on `knowledge/BACKTRACKS.md` hits (state failure mode and reconsideration condition); log dead ends there.
- **Env:** Run with `uv run python ...` (`numpy`, `scipy`, `h5py`, `matplotlib` preinstalled); avoid `uv add` unless asked.
- **Rigor & artifacts:** Persist verified numbers and grids to `runs/*.h5` before plotting (`dpi >= 150`, single-focus) so figures and claims agree. Check truncation and grid convergence, densely zoom recommended windows, and verify analytical factors. Re-verify affected scripts after editing shared helpers; never leave final results only in `<stdin>`.
- **Binaries:** `*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2` are gitignored—never `rm -rf`; use reversible soft-trash.
- **Style:** Speak physics (regimes, equations, units, tolerances, figures); omit tools, hooks, `.research/`, UUIDs, and narration.
