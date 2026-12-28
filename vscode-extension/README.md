# Lemmata Workbench (VS Code extension)

VS Code companion to [Lemmata](../README.md). It adds an offline **Knowledge Map** and **Compute & Data** view to your existing VS Code setup, working with [Acpira](https://github.com/hotic/acpira) or standalone `lemmata-mcp` workflows.

## Knowledge Map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code in dark and light themes showing forward-ordered causal topic sections in Meso zoom, the Auto/Macro/Meso/Micro zoom dock, Working and Accepted badges, and the Claim Inspector with its Notes section and plot." src="../docs/assets/knowledge-map-light.png">
</picture>

- **Inferred slide cards and expanded view.** Micro cards automatically infer one of four focused slide layouts (Figure, Equation, Metric/Contrast, or Statement/Question) with snug heights and zero mid-sentence truncation. Clicking a card figure opens a floating side-by-side **Expanded Slide** pairing the full figure with un-dimmed title, punchline, `Notes`, and actions.
- **Auto-switching semantic zoom and causal flow.** Smooth `Auto | Macro | Meso | Micro` zoom hysteresis shifts between section overviews and individual slides. Topic sections follow forward causal order, bundled edge tooltips group links by source claim, the minimap starts off behind a `?` legend popover, and `Show archived (N)` toggles archived claims.
- **Claim Inspector and sign-off.** Single-click inspection shows `Notes`, full-DPI plots, offline KaTeX math, soft references, `Working` (YAML `proposed`) and `Accepted` (YAML `verified`) labels with a 1-click `Accept` button, per-file `Reveal in Knowledge Map`, and double-click opens into native VS Code splits (`vscode.open`, `vscode-h5web`).
- **Safe collaboration.** Plain-physics inline quotes, one-click `Changes` undo history, elapsed-timestamp tracker heartbeats, and `Needs review` triage for Proposed Changes.

## Compute & Data

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute & Data in VS Code showing a 24-run 2D heatmap inside the Sweep tab with cool converged cells, amber unconverged highlights, contextual tabs, and default-closed floating drawers." src="../docs/assets/compute-matrix-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-data-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-data-light.png">
  <img alt="Lemmata Data tab in VS Code slicing a 1D complex128 wavefunction array from wavefunctions.npz alongside anharmonic_sweep.h5, showing the Datasets drawer trigger, Open File action, and complex projection controls." src="../docs/assets/compute-data-light.png">
</picture>

- **Contextual tabs and floating drawers.** Studies show 2 to 4 contextual tabs (`Overview`, `Data`, conditional `Runs` hidden on healthy single-run studies, and conditional `Sweep` with a `1D Curve` / `2D Heatmap` switcher for sweeps with three or more runs). `Studies`, `Datasets`, and the right-edge `Run Details` drawer stay closed by default as floating flyout drawers so plots use the full window width without layout shift.
- **Provenance cross-linking and compact popovers.** Figures cross-link back to their parent `.h5` study in `Overview`, with floating side-by-side expanded figure viewing on click. Fixed-parameter chips (`+N more`, `+N numerical`) and the single-run `Passed` / `Converged` badge open compact inline popovers, and each study or figure includes a plain-physics `Quote` button.
- **Programmatic scientific `Data` tab.** Slice `.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`, and `.json` files with automatic ranking of 2D and 3D physical observables, `Swap X/Y` transpose, and native `complex128` projections (`|z|`, `Phase`, `Re`, `Im`). An `Open in H5Web` action sits inside `Data` for `.h5` files.
- **Pinned views, custom inspectors, and cluster status.** Pin reusable views from the workbench UI into `lemmata/views/` (rendered under `Pinned Views` in `Overview` alongside `studies/views/`). Copy Marimo launch commands or run AST-discovered `inspectors/*.py` scripts on demand via `Run Script` under `Custom Inspectors` in `Overview`. Live Slurm status appears when configured and hides when idle.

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

The installer verifies bridge imports in isolated mode (`-I`) and writes the interpreter path atomically to `~/.local/share/lemmata/vscode-python`. Open any trusted Lemmata project containing `lemmata/config.yaml` and select **Knowledge Map** or **Compute & Data** in the status bar. Viewing saved results requires no per-project `.venv`. Keep scientific dependencies in each project's own environment when running its research scripts.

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
| **Lemmata: Open Knowledge Map** | `lemmata.openKnowledgeMap` | `Ctrl+Alt+K` / `Cmd+Alt+K`, or right-click `lemmata/` in Explorer |
| **Lemmata: Open Knowledge Map in New Window** | `lemmata.openKnowledgeMapNewWindow` | Command Palette or status bar pop-out control |
| **Lemmata: Open Compute & Data** | `lemmata.openComputeMatrix` | Command Palette |
| **Lemmata: Open Compute & Data in New Window** | `lemmata.openComputeMatrixNewWindow` | Command Palette or status bar pop-out control |
| **Lemmata: Reveal in Knowledge Map** | `lemmata.revealFileInKnowledgeMap` | Editor title bar icon or Explorer context menu on mapped files |

## Configuration

| Setting | Default | Description |
|---|---|---|
| `lemmata.pythonPath` | `""` | Optional Python executable with `lemmata_cli`. The extension tries this path first, then `~/.local/share/lemmata/vscode-python` and the Lemmata `uv` tool (in isolated `-I` mode), the project `.venv`, Acpira and CLI installations, development checkout fallbacks, and finally system Python. |
| `lemmata.openInNewWindow` | `true` | Open Knowledge Map and Compute & Data together in a shared standalone VS Code window by default. Set to `false` to keep both views docked in the main window. |

If the shared installation moves, rerun `lemmata install-vscode-extension` from the new installation and reload the window. Clear any old workspace override in `lemmata.pythonPath`.

## Security notes

- The extension refuses to launch Python in untrusted workspaces (`capabilities.untrustedWorkspaces.supported = false`).
- External `vscode://lemmata.lemmata/open` URIs are accepted only when the requested workspace lies inside a currently open trusted VS Code workspace folder.
- File and plot previews resolve real paths via `fs.realpathSync` so symlinks cannot escape the workspace root.
