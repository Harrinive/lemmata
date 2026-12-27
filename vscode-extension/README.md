# Lemmata Workbench (VS Code extension)

Visual Workbench companion to [Lemmata](../README.md). It adds an offline Knowledge Map and Compute and Sweep Matrix to your existing VS Code setup, working with [Acpira](https://github.com/hotic/acpira) or standalone `lemmata-mcp` workflows.

## Knowledge map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code in dark and light themes showing two topic sections, focus-cone edges, KaTeX math, and Side Inspector plot." src="../docs/assets/knowledge-map-light.png">
</picture>

- **Zoomable causal map.** Collapsible topic sections, Macro, Meso, and Micro zoom, calm epistemic status colors, color-coded causal links (Dependency, Supports, Refutes, Supersedes) with hover/click cursor tooltips, and focus-cone highlighting.
- **Side Inspector and jumps.** Full-DPI plots, offline KaTeX math, soft references, per-file `Reveal in Knowledge Map`, and double-click opens into native VS Code splits (`vscode.open`, `vscode-h5web`).
- **Safe collaboration.** Compact inline quotes, one-click `Changes` undo history, and Knowledge PR triage.

## Compute and data workbench

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute and Data Workbench in VS Code showing a 24-run 2D heatmap with cool converged cells, amber unconverged highlights, axis pickers, and seven inspection tabs." src="../docs/assets/compute-matrix-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-data-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-data-light.png">
  <img alt="Lemmata in-panel Data browser in VS Code slicing a complex128 wavefunction array from wavefunctions.npz alongside anharmonic_sweep.h5." src="../docs/assets/compute-data-light.png">
</picture>

- **General nD sweep views.** Inspect grouped studies across **Overview & Plots**, interactive SVG **Explore** curves, nD **2D Heatmap** (with X and Y pickers, extra-axis pinning, WCAG AA cells up to 24 by 24, and Canvas crosshair above that), **Slicer / Stepper**, and **Compare & Diff**. Click any chart point, heatmap cell, or table row to open the **Run Inspector** drawer with parameters, provenance, and tolerance scorecards.
- **In-panel scientific data browser and H5Web.** Slice `.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`, and `.json` files inside **Data** with native `complex128` projections (`|z|`, `Phase`, `Re`, `Im`), while keeping one deduplicated `H5Web` button per `.h5` file.
- **Custom Views and explicit-run inspectors.** Render declarative YAML and JSON views from `.lemmata/views/` and `studies/views/`, create or delete views in place, copy Marimo launch commands, and run AST-discovered `inspectors/*.py` scripts on demand in a bounded subprocess.
- **Live cluster pulse.** Active Slurm status appears when configured and hides when idle.

## Requirements

- VS Code `1.85.0` or later.
- Python 3.11 or later with Lemmata installed once for your user account.
- Node.js 18+ and `npm` only if you build the extension from source.
- A **trusted VS Code workspace** (untrusted workspaces are blocked from spawning the local Python backend).

## Install

Install the shared Python environment and the extension on the machine where VS Code runs extensions.

```bash
uv tool install lemmata
lemmata install-vscode-extension
```

Open an existing trusted Lemmata project and select **Knowledge Map** or **Compute Matrix**. Viewing saved results requires no project `.venv`. Keep scientific dependencies in each project's own environment.

If you already downloaded the extension, use the same installer with `--vsix` to register Python.

```bash
lemmata install-vscode-extension --vsix lemmata-0.4.0.vsix
```

## Build from source

Run these commands from `vscode-extension/` inside a Lemmata checkout to customize the webview or extension host:

```bash
npm ci
npm run typecheck
npm run build
npm run package
cd ..
uv run lemmata install-vscode-extension --vsix vscode-extension/lemmata-0.4.0.vsix --force
```

Running `npm run build` compiles `dist/extension.js`, `media/workbench.js`, `media/workbench.css`, `media/workbench.js.LEGAL.txt`, and offline KaTeX fonts into `media/fonts/`.

## Commands and shortcuts

Open the Command Palette (`Ctrl+Shift+P` or `Cmd+Shift+P`) inside a trusted physics project workspace.

| Command | ID | Shortcut or menu |
|---|---|---|
| **Lemmata: Open Knowledge Map** | `lemmata.openKnowledgeMap` | `Ctrl+Alt+K` / `Cmd+Alt+K`, or right-click `knowledge/` in Explorer |
| **Lemmata: Open Knowledge Map in New Window** | `lemmata.openKnowledgeMapNewWindow` | Command Palette or status bar pop-out control |
| **Lemmata: Open Compute & Sweep Matrix** | `lemmata.openComputeMatrix` | Command Palette |
| **Lemmata: Open Compute & Sweep Matrix in New Window** | `lemmata.openComputeMatrixNewWindow` | Command Palette or status bar pop-out control |
| **Lemmata: Reveal in Knowledge Map** | `lemmata.revealFileInKnowledgeMap` | Editor title bar icon or Explorer context menu on mapped files |

## Configuration

| Setting | Default | Description |
|---|---|---|
| `lemmata.pythonPath` | `""` | Optional Python executable with `lemmata_cli`. The extension tries this path first, then the shared installation, the project `.venv`, existing Acpira and CLI installations, development checkout fallbacks, and finally system Python. |
| `lemmata.openInNewWindow` | `true` | Open Knowledge Map and Compute Matrix together in a shared standalone VS Code window by default. Set to `false` to keep both views docked in the main window. |

If the shared installation moves, rerun `lemmata install-vscode-extension` from the new installation and reload the window. Clear any old workspace override in `lemmata.pythonPath`.

## Security notes

- The extension refuses to launch Python in untrusted workspaces (`capabilities.untrustedWorkspaces.supported = false`).
- External `vscode://lemmata.lemmata/open` URIs are accepted only when the requested workspace lies inside a currently open trusted VS Code workspace folder.
- File and plot previews resolve real paths via `fs.realpathSync` so symlinks cannot escape the workspace root.
