# Lemmata Workbench (VS Code Extension)

Visual Workbench companion to `lemmata`, providing two interactive cross-file views inside VS Code:

- **Knowledge Map.** Deterministic `elkjs` layout inside collapsible topic clusters, scroll-wheel and pinch zoom with drag panning, Macro/Meso/Micro semantic zoom, calm epistemic status colors, focus-cone edge illumination, single-click Side Inspector with full-DPI plots and offline KaTeX math, Knowledge PR triage, and double-click file or HDF5 jumps (`vscode.open` and `vscode-h5web`).
- **Compute and Sweep Matrix.** Live Slurm cluster pulse (hidden when no cluster is configured or active), grouped simulation studies, WCAG AA 2D regime heatmaps, 1D parameter stepper, changed-only comparison tables, and deduplicated per-file `H5Web` buttons.

## Requirements

- VS Code `1.85.0` or later.
- Python 3.11+ with `lemmata` (or `lemmata-cli`) installed in the project `.venv`, on `PATH` (`lemmata`), or configured via `lemmata.pythonPath`.
- Node.js 18+ and `npm` to build from source.
- A **trusted VS Code workspace** (untrusted workspaces are blocked from spawning the local Python backend).

## Build and install from source

From the `vscode-extension/` directory inside a `lemmata` checkout:

```bash
npm install
npm run typecheck
npm run build
npm run package
code --install-extension lemmata-0.4.0.vsix
```

Running `npm run build` compiles `dist/extension.js`, `media/workbench.js`, `media/workbench.css`, `media/workbench.js.LEGAL.txt`, and offline KaTeX fonts into `media/fonts/`.

## Commands

Open the Command Palette (`Ctrl+Shift+P` / `Cmd+Shift+P`) inside a trusted physics project workspace:

- **Lemmata: Open Knowledge Map** (`lemmata.openKnowledgeMap`)
- **Lemmata: Open Compute & Sweep Matrix** (`lemmata.openComputeMatrix`)

## Configuration

| Setting | Default | Description |
|---|---|---|
| `lemmata.pythonPath` | `""` | Optional explicit path to a Python executable that has `lemmata_cli` installed. When empty, the extension checks `${workspaceRoot}/.venv`, Acpira's `workspace_bin.json`, `lemmata` on `PATH`, and system Python. |
| `lemmata.openInNewWindow` | `true` | Open Knowledge Map and Compute Matrix together in a shared standalone VS Code window by default. Set to `false` to keep both views docked in the main window. |

## Security notes

- The extension refuses to launch Python in untrusted workspaces (`capabilities.untrustedWorkspaces.supported = false`).
- External `vscode://lemmata.lemmata/open` URIs are accepted only when the requested workspace lies inside a currently open trusted VS Code workspace folder.
- File and plot previews resolve real paths via `fs.realpathSync` so symlinks cannot escape the workspace root.
