# Lemmata Workbench (VS Code extension)

Visual Workbench companion to [Lemmata](../README.md). It adds an offline Knowledge Map and Compute and Data Workbench to your existing VS Code setup, working with [Acpira](https://github.com/hotic/acpira) or standalone `lemmata-mcp` workflows.

## Knowledge map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code in dark and light themes showing forward-ordered causal topic sections, Auto/Macro/Meso/Micro semantic zoom, inferred Micro slide cards, Working and Accepted badges, and the Notes Side Inspector with its plot." src="../docs/assets/knowledge-map-light.png">
</picture>

- **Inferred slide cards and expanded view.** Micro cards automatically infer one of four focused slide layouts (Figure, Equation, Metric/Contrast, or Statement/Question) with snug heights and zero mid-sentence truncation. Clicking a card figure opens a floating side-by-side `ExpandedSlideView` pairing the full figure with un-dimmed title, punchline, `Notes`, and actions.
- **Auto-switching semantic zoom and causal flow.** Smooth `Auto | Macro | Meso | Micro` zoom hysteresis shifts between section overviews and individual slides. Topic sections follow forward causal order, bundled edge tooltips group links by source claim, the minimap starts off behind a `?` legend popover, and `Show archived (N)` toggles archived claims.
- **`Notes` Side Inspector and sign-off.** Single-click inspection shows `Notes`, full-DPI plots, offline KaTeX math, soft references, `Working` (`proposed`) and `Accepted` (`verified`) labels with a 1-click `Accept` button, per-file `Reveal in Knowledge Map`, and double-click opens into native VS Code splits (`vscode.open`, `vscode-h5web`).
- **Safe collaboration.** Plain-physics inline quotes, one-click `Changes` undo history, elapsed-timestamp tracker heartbeats, and Knowledge PR triage.

## Compute and data workbench

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute and Data Workbench in VS Code showing a 24-run 2D heatmap inside the Sweep tab with cool converged cells, amber unconverged highlights, contextual tabs, and default-closed floating drawers." src="../docs/assets/compute-matrix-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-data-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-data-light.png">
  <img alt="Lemmata in-panel Data browser in VS Code slicing a complex128 wavefunction array from wavefunctions.npz alongside anharmonic_sweep.h5, with the floating Datasets drawer, Swap X/Y transpose, projection controls, and Open in H5Web." src="../docs/assets/compute-data-light.png">
</picture>

- **Contextual tabs and floating drawers.** Studies show 2 to 4 contextual tabs (`Overview`, `Data`, conditional `Runs` hidden on healthy single-run studies, and conditional `Sweep` with a `1D Curve` / `2D Heatmap` switcher for sweeps with three or more runs). `Studies`, `Datasets`, and the right-edge `Run Inspector` stay closed by default as floating flyout drawers so plots use the full window width without layout shift.
- **Provenance cross-linking and compact popovers.** Figures cross-link back to their parent `.h5` study in `Overview`, with floating side-by-side expanded figure viewing on click. Fixed-parameter chips (`+N more`, `+N numerical`) and the single-run `Passed` / `Converged` badge open compact inline popovers, and each study or figure includes a plain-physics `Quote` button.
- **In-panel scientific `Data` browser.** Slice `.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`, and `.json` files with automatic ranking of 2D and 3D physical observables, `Swap X/Y` transpose, and native `complex128` projections (`|z|`, `Phase`, `Re`, `Im`). An `Open in H5Web` action sits inside `Data` for `.h5` files.
- **UI-pinned views, explicit-run inspectors, and cluster pulse.** Pin reusable views from the workbench UI into `.lemmata/views/` (rendered in `Overview` alongside `studies/views/`). Copy Marimo launch commands or run AST-discovered `inspectors/*.py` scripts on demand in a bounded subprocess from `Overview`. Live Slurm status appears when configured and hides when idle.

## Requirements

- VS Code `1.85.0` or later.
- Python 3.11 or later with Lemmata installed once for your user account.
- Node.js 18+ and `npm` only if you build the extension from source.
- A **trusted VS Code workspace** (untrusted workspaces are blocked from spawning the local Python backend).

## Install

Install the shared per-user Python environment and the extension on the machine where VS Code runs extensions:

```bash
uv tool install lemmata
lemmata install-vscode-extension
```

The installer verifies bridge imports in isolated mode (`-I`) and writes the interpreter path atomically to `~/.local/share/lemmata/vscode-python`. Open any trusted Lemmata project containing `lemmata.yaml` and select **Knowledge Map** or **Compute Matrix** in the status bar. Viewing saved results requires no per-project `.venv`. Keep scientific dependencies in each project's own environment when running its research scripts.

If you already downloaded the extension, use the same installer with `--vsix` to register the shared Python interpreter:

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
| `lemmata.pythonPath` | `""` | Optional Python executable with `lemmata_cli`. The extension tries this path first, then `~/.local/share/lemmata/vscode-python` and the Lemmata `uv` tool (in isolated `-I` mode), the project `.venv`, Acpira and CLI installations, development checkout fallbacks, and finally system Python. |
| `lemmata.openInNewWindow` | `true` | Open Knowledge Map and Compute Matrix together in a shared standalone VS Code window by default. Set to `false` to keep both views docked in the main window. |

If the shared installation moves, rerun `lemmata install-vscode-extension` from the new installation and reload the window. Clear any old workspace override in `lemmata.pythonPath`.

## Security notes

- The extension refuses to launch Python in untrusted workspaces (`capabilities.untrustedWorkspaces.supported = false`).
- External `vscode://lemmata.lemmata/open` URIs are accepted only when the requested workspace lies inside a currently open trusted VS Code workspace folder.
- File and plot previews resolve real paths via `fs.realpathSync` so symlinks cannot escape the workspace root.
