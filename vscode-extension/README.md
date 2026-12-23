# Lemmata Workbench (VS Code extension)

Visual Workbench companion to [Lemmata](../README.md), built to pair with [Acpira](https://github.com/hotic/acpira) or standalone `lemmata-mcp` workflows. Provides two interactive cross-file views inside VS Code with offline KaTeX math rendering.

- **Knowledge Map.** Deterministic `elkjs` layout inside collapsible sections, scroll-wheel and pinch zoom with drag panning, Macro, Meso, and Micro semantic zoom, calm epistemic status colors, focus-cone edge illumination, typed card templates, single-click Side Inspector with full-DPI plots, compact inline quotes, one-click `Changes` revert history, Knowledge PR triage, per-file `Reveal in Knowledge Map`, and double-click jumps into native VS Code splits (`vscode.open` and `vscode-h5web`).
- **Compute and Sweep Matrix.** Live Slurm cluster pulse (hidden when no cluster is configured or active), grouped simulation studies, WCAG AA 2D regime heatmaps, 1D parameter stepper, changed-only comparison tables, and deduplicated per-file `H5Web` buttons.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code in dark and light themes showing three topic sections, focus-cone edges, KaTeX math, and Side Inspector plot." src="../docs/assets/knowledge-map-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute and Sweep Matrix in VS Code showing a 24-run 2D heatmap with unconverged cell highlights." src="../docs/assets/compute-matrix-light.png">
</picture>

## Requirements

- VS Code `1.85.0` or later.
- Python 3.11+ with `lemmata` (or `lemmata-cli`) installed in the project `.venv`, on `PATH` (`lemmata`), or configured via `lemmata.pythonPath`.
- Node.js 18+ and `npm` to build from source.
- A **trusted VS Code workspace** (untrusted workspaces are blocked from spawning the local Python backend).

## Build and install from source

Run the following commands from `vscode-extension/` inside a Lemmata checkout:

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
