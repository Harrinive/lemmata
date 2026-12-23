# Lemmata Workbench (VS Code extension)

Visual Workbench companion to [Lemmata](../README.md). It adds an offline Knowledge Map and Compute and Sweep Matrix to your existing VS Code setup, working with [Acpira](https://github.com/hotic/acpira) or standalone `lemmata-mcp` workflows.

## Knowledge map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code in dark and light themes showing three topic sections, focus-cone edges, KaTeX math, and Side Inspector plot." src="../docs/assets/knowledge-map-light.png">
</picture>

- **Zoomable causal map.** Collapsible topic sections, Macro, Meso, and Micro zoom, calm epistemic status colors, and focus-cone highlighting.
- **Side Inspector and jumps.** Full-DPI plots, offline KaTeX math, per-file `Reveal in Knowledge Map`, and double-click opens into native VS Code splits (`vscode.open`, `vscode-h5web`).
- **Safe collaboration.** Compact inline quotes, one-click `Changes` undo history, and Knowledge PR triage.

## Compute and sweep matrix

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute and Sweep Matrix in VS Code showing a 24-run 2D heatmap with unconverged cell highlights." src="../docs/assets/compute-matrix-light.png">
</picture>

- **General nD inspection views.** Browse grouped studies across **Overview & Plots** (with two-plot comparison and lightbox), **Explore** (interactive 1D, scatter, categorical, and log-scale SVG curves), **2D Heatmap** (X and Y axis pickers, explicit extra-dimension pinning, WCAG AA cells up to 24 by 24, and Canvas crosshair for denser grids), **Slicer / Stepper** (explicit slice pinning), and **Compare & Diff** (changed-only table plus controlled intersection comparison). Clicking any chart point, heatmap cell, or table row opens the **Run Inspector** drawer with full parameters, provenance, and tolerance scorecards.
- **In-panel scientific data browser and H5Web.** Inspect `.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`, and `.json` files inside the **Data** tab with `complex128` magnitude, phase, real, and imaginary projections, while keeping one deduplicated `H5Web` jump per `.h5` file.
- **Custom Views and explicit-run inspectors.** Render declarative YAML and JSON views from `.lemmata/views/` and `studies/views/`, create or delete views in place, view Marimo notebook launch commands, and run AST-discovered `inspectors/*.py` scripts on demand in a bounded subprocess.
- **Live cluster pulse.** Active Slurm job status when configured, hidden when idle.

## Requirements

- VS Code `1.85.0` or later.
- Python 3.11+ with `lemmata` installed via `uv tool install lemmata`, in the project `.venv`, or configured via `lemmata.pythonPath`.
- Node.js 18+ and `npm` only if you build the extension from source.
- A **trusted VS Code workspace** (untrusted workspaces are blocked from spawning the local Python backend).

## Install

Install the prebuilt `.vsix` from GitHub Releases without Node.js or a git clone:

```bash
lemmata install-vscode-extension
```

Or install a downloaded `.vsix` directly:

```bash
code --install-extension lemmata-0.4.0.vsix
```

## Build from source

Run these commands from `vscode-extension/` inside a Lemmata checkout to customize the webview or extension host:

```bash
npm ci
npm run typecheck
npm run build
npm run package
code --install-extension lemmata-0.4.0.vsix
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
| `lemmata.pythonPath` | `""` | Optional explicit path to a Python executable that has `lemmata_cli` installed. When empty, the extension checks `${workspaceRoot}/.venv`, Acpira's `workspace_bin.json`, `lemmata` on `PATH`, and system Python. |
| `lemmata.openInNewWindow` | `true` | Open Knowledge Map and Compute Matrix together in a shared standalone VS Code window by default. Set to `false` to keep both views docked in the main window. |

## Security notes

- The extension refuses to launch Python in untrusted workspaces (`capabilities.untrustedWorkspaces.supported = false`).
- External `vscode://lemmata.lemmata/open` URIs are accepted only when the requested workspace lies inside a currently open trusted VS Code workspace folder.
- File and plot previews resolve real paths via `fs.realpathSync` so symlinks cannot escape the workspace root.
