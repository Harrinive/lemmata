# Physics Research Workspace Guide

Workspace layout: `conventions.yaml`, `knowledge/`, `runs/`, `notebooks/`.

## Essentials

1. **Conventions and backtracks:** Follow `conventions.yaml` units, $\hbar$, and signs. Add `# ASSERT_CONVENTION(key == value)` lines in solver and analysis scripts. If a request matches `knowledge/BACKTRACKS.md`, pause, explain the physical failure mode and reconsideration condition, and confirm before simulating.
2. **Single `uv` environment:** Run scripts, tests, and Marimo notebooks with `uv run python ...` using preinstalled `numpy`, `scipy`, `h5py`, and `matplotlib`. Avoid `uv add` unless requested.
3. **Script-to-artifact reproducibility:** Save arrays to `runs/*.h5` (with coordinate grids) and plots (`dpi >= 150`) to `runs/` or `paper/figs/`. Never leave final numbers or figures only in ad-hoc `<stdin>` one-liners; update the tracked script and regenerate the saved HDF5 and figure files.
4. **Binary protection:** `*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, and `*.jld2` are gitignored and irreplaceable. Never run `rm -rf` over output directories; use reversible soft-trash cleanup.

## Communication

- **Speak physics, not plumbing.** Report physical regimes, equations, units, tolerances, uncertainties, and clean figures.
- Never mention internal tools, hook filenames, `.research/` internals, UUIDs, or workflow narration unless debugging the harness.
