# 0003: Three-tier physics data inspection architecture

- **Status:** Accepted (Tier-2 agent-authored views & `.lemmata/views/` path superseded by [0005](0005-compute-matrix-unified-ui-and-acpira-launchers.md) & [0006](0006-consolidate-lemmata-layout-and-cli-hooks.md))
- **Date:** 2026-12-23

## Context

The original Compute and Sweep Matrix assumed every study was a low-dimensional numeric sweep: `service_studies.py` paired only `numeric_axes[0]` and `numeric_axes[1]` (silently overwriting cells when a third axis varied), `stepper_axes` averaged observables across other parameters, `ComputeMatrixView.tsx` lacked interactive 1D or scatter plotting and per-run inspection, and only HDF5 files had an external jump (`H5Web`) with no in-panel dataset browser for `.npz`, `.npy`, `.csv`, `.tsv`, or `.json` files.

Real physics workflows span single-point diagnostics, categorical solver comparisons, 3D or higher-dimensional parameter sweeps, complex-valued arrays (`complex128` wavefunctions and scattering parameters), and domain-specific visualizations such as Floquet branch tracking or quantum tomography that no fixed chart library can anticipate.

We evaluated three designs:

1. **Patch the fixed 1D and 2D sweep tabs only.** Leaves nD studies, non-HDF5 arrays, and custom domain views unsupported.
2. **Embed a live Python or Jupyter kernel inside the workbench.** Adds heavy runtime dependencies, state synchronization bugs, and automatic code execution risk on untrusted repositories.
3. **Three-tier progressive inspection.** General built-in nD inspection, declarative YAML and JSON view specs, and explicit on-demand Python or Marimo inspectors.

## Decision

Adopt the three-tier inspection architecture across `lemmata-core`, `lemmata-runs`, `lemmata-cli`, and `vscode-extension/`:

1. **Tier 1 (built-in nD inspection and unified dataset browser).**
   - Expose all varying physical, numerical, and categorical axes (`all_axes`), enriched per-run health checks and provenance, and unified `data_files` on study records.
   - Provide six modular offline views under `vscode-extension/webview/src/components/compute/`: interactive SVG **Explore** (1D, scatter, categorical, log scale), nD **2D Heatmap** (X and Y pickers, explicit extra-dimension pinning, WCAG AA cells up to 24 by 24, Canvas crosshair above 24 by 24), nD **Slicer / Stepper** (explicit slice pinning), clickable **Run Inspector** drawer (parameters, provenance, tolerance scorecards), **Compare & Diff** (changed-only table with real run names plus controlled intersection comparison via `compare_runcards_intersection`), and an in-panel **Data** browser backed by `dataset_browser.py` for `.h5`, `.hdf5`, `.npz`, `.npy` (`allow_pickle=False`), `.csv`, `.tsv`, and `.json` with `complex128` projections (`magnitude`, `phase`, `real`, `imag`).
2. **Tier 2 (declarative custom views).**
   - Define `StudyViewSpec` in `lemmata_core.runs` and discover YAML or JSON specs from `.lemmata/views/`, `studies/views/`, and `RunCard.custom_views`.
   - Render custom views live in the **Custom Views** tab, expose `studies.save_view` and `studies.delete_view` strictly inside `.lemmata/views/`, and allow agents to save reusable views via `inspect_studies(save_view=...)`.
3. **Tier 3 (AST-discovered Python and Marimo inspectors).**
   - Discover `inspectors/*.py` and `RunCard.inspectors` strictly via `ast.parse` with zero code execution during study load.
   - Show copyable `uv run marimo edit <path>` commands for Marimo notebooks.
   - Execute Python `inspect(ctx)` scripts only on explicit **Run Inspector** click via `studies.run_inspector` in a timeout-bounded, shell-free subprocess with a filtered environment and `MPLBACKEND=Agg`, returning validated `InspectorCard` items (`markdown`, `metrics`, `table`, `curve`, `heatmap`, `figure`) with workspace-confined figure paths.

## Consequences

### Benefits
- Covers 1D, 2D, nD, categorical, and multi-format array workflows out of the box with zero new npm dependencies and offline bundle parity between VS Code and `lemmata view`.
- Gives researchers and agents two clean extension paths: zero-code declarative specs in `.lemmata/views/` for recurring plots and full Python or Marimo scripts in `inspectors/` for specialized physics diagnostics.
- Preserves security boundaries: no pickle deserialization on `.npy` or `.npz`, no automatic execution when browsing studies, and workspace-confined paths for datasets, views, and inspector figures.

### Accepted limitations
- Tier 3 Python inspectors run one-shot per click rather than maintaining a stateful interactive kernel; live interactive sliders over large arrays belong in Marimo (`uv run marimo edit <path>`).
- Very large `.h5` files still delegate full hierarchical exploration to `vscode-h5web` or loopback `lemmata h5serve`.

## Revisit when

Supersede or extend this record if researchers routinely need live streaming plots inside the Compute panel during long local runs, or if remote Slurm datasets require direct `h5grove` proxy slicing inside the in-panel **Data** tab without first pulling files locally.
