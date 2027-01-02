# Lemmata Workbench (VS Code extension)

VS Code companion to [Lemmata](../README.md). It adds an offline **Knowledge Map** and **Compute & Data** view to your existing VS Code setup, working with [Acpira](https://github.com/hotic/acpira) or standalone `lemmata-mcp` workflows.

## Knowledge Map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code in dark and light themes showing editorial monograph serif typography, centered core diamond badges, sentence-case claim titles, forward-ordered causal topic sections in Meso zoom, the Auto/Macro/Meso/Micro zoom dock, Draft and Accepted badges, and the Claim Inspector with its Notes, Open lab note and Interactive Plot links, Figures, and Provenance sections." src="../docs/assets/knowledge-map-light.png">
</picture>

- **Editorial cards, Lab Notes, standalone TeX previews, and expanded view.** Micro cards infer one of four focused layouts (Figure, Equation, Metric/Contrast, or Statement/Question) with serif titles, elevated core cards (`◆ #N`), offline KaTeX math, one-click **Open lab note** and **Interactive Plot** deep links in the Claim Inspector, and on-the-fly previews of standalone TikZ `.tex` and single-page `.pdf` figures. Clicking a figure opens a floating side-by-side **Expanded Slide** pairing full-DPI artwork with `Notes` and actions.
- **Semantic zoom, multi-select, and fast linking.** Smooth `Auto | Macro | Meso | Micro` zoom shifts between section overviews and individual slides, highlighting connected sections and incident edges uniformly in Macro view with plain directional tooltips (`CONV-01 supports SPEC-02`) and a compact wrapping `?` legend. Switch between Select (`V`) and Hand (`H` or `Space`) modes for rubber-band marquee multi-select, apply batch actions from `MapSelectionBar` (accept, mark stale, move section, update role, delete, cross-check, or Macro section merge), link two claims via `LinkClaimsModal`, or open the 3-group context menu.
- **Claim Inspector, live compute pulse, cross-checks, and derived staleness.** Single-click inspection shows `Notes`, backing Lab Notes (`lemmata/notes/`), full-DPI plots, provenance, and a **Connections** list grouped into **Feeds into** and **Follows from**. The top bar surfaces live compute pulses for active sweeps, while claims use canonical `draft` and `accepted` statuses (supporting legacy `working`, `proposed`, and `verified` YAML aliases), pair with revision-pinned `Cross-check` outcomes (`clean` or `discrepancy`) orthogonal to sign-off, and surface derived 1-hop `waiting on` staleness with severity tiers.
- **Safe collaboration.** One-click `Accept`, plain-physics `Quote`, `Changes` undo history, elapsed-timestamp tracker heartbeats, `Show archived (N)` filtering, per-file `Reveal in Knowledge Map`, double-click opens into native VS Code splits (`vscode.open`, `vscode-h5web`), and `Needs review` triage for Proposed Changes.

## Compute & Data

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute & Data in VS Code showing a 24-run 2D heatmap inside the Sweep tab with cool converged cells, diagonal hatching and amber corner markers flagging unconverged points, clickable claim deep links (C-03, C-04), native VS Code chrome, serif study titles, Plots-first contextual tabs, and default-closed docked split panes." src="../docs/assets/compute-matrix-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/compute-data-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="../docs/assets/compute-data-light.png">
  <img alt="Lemmata Raw Data tab in VS Code slicing a 1D complex128 wavefunction array from wavefunctions.npz alongside anharmonic_sweep.h5, showing the Datasets drawer trigger, Open File action, 1D overlay selector, Linear Y and Log Y scale toggle, Pin to Overview, and complex projection controls." src="../docs/assets/compute-data-light.png">
</picture>

- **Plots-first live sweep and cluster monitor.** Track local scripts (`lemmata track`) and Slurm jobs with live progress and automatic convergence health inside `Sweep` (`1D Curve`, `2D Heatmap`, and interactive `3D Scatter` (`scatter3d`), inline axis swap, linear/log scaling, and `Pin to Overview`). Diagonal hatching with amber corner markers flags unconverged points and crimson corner markers flag failed runs, clickable claim badges deep-link back to the Knowledge Map, and `Studies`, `Datasets`, and `Run Details` stay closed by default as docked resizable split panes (overlay fallback below 900 px).
- **Multi-select comparisons.** Compare up to 3 figures side by side in the gallery, inspect run diffs with batch pinning, overlay multiple datasets on 1D charts, and run study-vs-study comparisons with batch pin and archive actions.
- **Contextual study tabs and array drill-down (`Raw Data` tab).** Studies open across 2 to 4 Plots-first contextual tabs (`Plots`, conditional `Runs` hidden on healthy single-run studies, `Raw Data`, and conditional `Sweep` for sweeps with three or more runs) with concurrent HDF5 ownership tracking, figure cross-links back to parent `.h5` studies, and plain-physics `Quote`. Inspect `.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`, and `.json` outputs with automatic 2D/3D observable ranking, Tufte-style 1D charts (`+ OVERLAY`, `Linear Y` / `Log Y`), `Swap X/Y` transpose, `complex128` projections (`|z|`, `Phase`, `Re`, `Im`), `Pin to Overview`, and `Open in H5Web`.
- **Pinned views and custom inspectors.** Pin reusable views into `lemmata/views/` under `Pinned Views` (alongside `studies/views/`), copy Marimo launch commands, or run AST-discovered `inspectors/*.py` scripts on demand via `Run Script`.

## Requirements

- VS Code `1.85.0` or later.
- Python 3.11 or later with Lemmata installed once for your user account.
- Node.js 18+ and `npm` only if you build the extension from source.
- A **trusted VS Code workspace** (untrusted workspaces are blocked from spawning the local Python backend).

## Install

Install the shared per-user Python environment and the extension on the machine where VS Code runs extensions.

```bash
uv tool install lemmata
lemmata install-vscode-extension
```

The installer verifies bridge imports in isolated mode (`-I`) and writes the interpreter path atomically to `~/.local/share/lemmata/vscode-python`. Open any trusted Lemmata project containing `lemmata/config.yaml` and select **Knowledge Map** or **Compute & Data** in the status bar. Viewing saved results requires no per-project `.venv`. Keep scientific dependencies in each project's own environment when running its research scripts.

If you already downloaded the extension, use the same installer with `--vsix` to register the shared Python interpreter.

```bash
lemmata install-vscode-extension --vsix lemmata-0.9.0.vsix
```

## Build from source

Run these commands from `vscode-extension/` inside a Lemmata checkout to customize the webview or extension host.

```bash
npm ci
npm run typecheck
npm run build
npm run package
cd ..
uv run lemmata install-vscode-extension --vsix vscode-extension/lemmata-0.9.0.vsix --force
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
