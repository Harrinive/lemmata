# Physics Research Workspace Guide

Layout: `conventions.yaml`, `knowledge/`, `runs/`, `notebooks/`.

## Essentials

1. **Conventions & backtracks:** Follow `conventions.yaml` units, $\hbar$, and signs; add `# ASSERT_CONVENTION(key == value)` in solver/analysis scripts. Pause and confirm if a request matches `knowledge/BACKTRACKS.md` (stating failure mode and reconsideration condition); append ruled-out models/regimes there.
2. **Single `uv` env:** Run scripts, tests, and notebooks with `uv run python ...` (`numpy`, `scipy`, `h5py`, `matplotlib` preinstalled); avoid `uv add` unless requested.
3. **Decoupled, reproducible artifacts:** Persist final verification numbers and coordinate grids to `runs/*.h5` before plotting (separate/guarded) so figures and claims never disagree. Export plots (`dpi >= 150`) to `runs/` or `paper/figs/`. Avoid editing shared helper modules post-verification without re-verifying affected scripts; never leave final results only in `<stdin>` one-liners.
4. **Convergence rigor:** Verify convergence in *both* discretization/truncation cutoffs and continuous sweep/grid resolution before claiming a feature-free regime or window.
5. **Binary protection:** `*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2` are gitignored and irreplaceable. Never `rm -rf` output dirs; use reversible soft-trash cleanup.

## Communication

- **Speak physics, not plumbing.** Report regimes, equations, units, tolerances, uncertainties, and figures; omit internal tools, hooks, `.research/`, UUIDs, or workflow narration unless debugging.
