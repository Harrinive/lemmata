# 0005: Compute Matrix Studies, Zero-Distraction Programmatic Data, Unified Compact UI & Acpira Launchers

- **Status:** Accepted (floating flyout drawer, subbar chrome, and `Compute Matrix` naming superseded by [0007](0007-native-vscode-editorial-monograph-and-acpira-sidebar-ui.md); figure-polish workflow ownership superseded by [0009](0009-agent-workflow-role-separation-and-prompt-design.md))
- **Date:** 2026-12-25

## Context

Live inspection of the Compute Matrix and Acpira launcher bar on multi-stage physics runs exposed five structural UX mismatches:

1. **Disconnected plotting studies:** Agents often created a standalone `"Stage 5: Make Figures"` study that held all plots separately from the simulations that produced the underlying `.h5` data, forcing researchers to jump between studies to connect figures with runs.
2. **Visual drift, dead whitespace, and crushed plots:** Compute Matrix cards diverged visually from Knowledge Map, leaving large blank voids under truncated filenames and clunky `Split · New window` text links. Two permanently docked sidebars (`Studies` + `Datasets`, ~600 px combined) crushed plots on half-screen windows.
3. **Confusing single-run & fixed-parameter drawers:** Clicking `+N more` or `+N numerical` in the fixed-parameter bar hijacked the right-hand Run Inspector drawer, and healthy single-run studies displayed an unnecessary `Runs (1)` tab for a single script/file pair.
4. **Noisy raw dataset landing & programmer internals:** Dumping raw HDF5 datasets alphabetically landed on small 3-point `/convergence/*` arrays instead of headline 2D/3D physical observables, while researchers want to steer new plots in plain physics via `Quote` on a **Study** or **Figure**—never by quoting raw internal HDF5 variable names or asking the agent to author YAML view specs.
5. **Broken Acpira statusbar launchers:** Collapsing the three Acpira statusbar buttons into a single `Workbench` button in `8bb4d11` hid direct access to **VS Code** and **Compute Matrix**, while workspace fallback could target the wrong open project and VS Code often opened as a plain editor window because `vscode://` URIs were constructed without being dispatched and `.research/.pending_vscode_view.json` could miss activation or gitignored file watchers.

## Decision

Lock the following permanent Compute Matrix and Acpira launcher rulings (extending ADR `0003` with zero-agent-distraction defaults):

1. **No Standalone Plotting-Only Studies + Provenance Cross-Linking:**
   - Instruct agents to generate and polish figures inside each parent simulation's `--study` (re-running with `--plot-only` when refining plots) rather than creating a separate `"Make Figures"` study.
   - In the backend (`service_studies.py`), cross-link figures via HDF5/run provenance back to their source `.h5` study's `Overview` tab so plots always appear alongside the simulation data that generated them.

2. **Unified Compact Visual Language & Floating Elevated Side-by-Side Expanded Figure Panel:**
   - Share design tokens, motion curves, card borders, radii, padding, single-row `.wb-compute-subbar`, pills, buttons, and typography identically between Knowledge Map and Compute Matrix (eliminating stacked horizontal chrome bands and box-in-box gallery frames).
   - Render snug, content-fitted figure cards with zero dead vertical voids, clean physics figure titles, subtle compact single-row actions, and the **same floating elevated side-by-side Expanded Figure panel** (centered rounded elevated panel over a softly blurred translucent scrim with smooth enter/exit transitions; large figure on the left, caption and study takeaway on the right) on click.

3. **Floating Flyout Drawers (Default-Closed Full-Width Stage, Zero Layout Shift):**
   - Replace layout-shifting docked sidebars with **floating elevated rounded flyout drawers** (`Studies`, `Datasets`, and right-edge `RunInspectorDrawer`) that default to closed so figures and interactive data plots always breathe at full width on every window size.
   - Open `Studies` (from the unified subbar pill, alongside prev/next study steppers) and `Datasets` (from the Data bar pill, alongside the active dataset indicator) smoothly over a soft translucent scrim with zero layout shift on the underlying stage; selecting an item, pressing `Escape`, or clicking the scrim dismisses smoothly.

4. **Inline Parameter Popovers & Clean Single-Run Provenance:**
   - Wire `+N more` and `+N numerical` chips in the fixed-parameter bar to a compact floating popover anchored directly under the chip—never hijacking the Run Inspector drawer.
   - Hide the `Runs (1)` tab on healthy single-run studies (`run_count <= 1` with no warnings/failures); tuck that run's provenance, script hash, and numerical tolerance checks into a compact floating popover on the `Passed · 1 run` (or `Converged · 1 run`) header badge.
   - Display the `Runs (N)` tab only for multi-run studies (`run_count > 1`, e.g., Slurm arrays, sweeps, re-runs) or when any check warns/fails, and float the Run Inspector drawer over the right edge (matching Knowledge Map's Side Panel) only when explicitly opened.

5. **Plain-Physics `Quote` for Studies & Figures (Never Raw Code Variable Names):**
   - Provide a compact `Quote` action on each **Study** and **Figure** using the same Acpira bridge + offline clipboard fallback as Knowledge Map so researchers can steer follow-up plots and zooms in plain physics.
   - Never push raw internal HDF5 dataset-path quoting onto researchers.

6. **100% Programmatic Interactive `Data` Tab (Zero Agent Work):**
   - Default to `Overview` (Figures) whenever a study has figures (including cross-linked figures); default to `Data` only for data-only studies with zero figures and zero custom views.
   - Rank physical 2D/3D observable arrays automatically ahead of `/convergence/*` diagnostics, 1D coordinate vectors, and auxiliary arrays (`dataset_browser.py` + `DatasetBrowserPane.tsx`), clean axis/dataset labels programmatically, and provide a **Swap X/Y (Transpose)** button directly on the heatmap toolbar alongside slice sliders, `Linear/Log`, and complex projections.

7. **Three Explicit Acpira Statusbar Launchers & Reliable Workspace-Exact VS Code Activation:**
   - Restore all three explicit Acpira statusbar buttons: **`VS Code`**, **`Knowledge Map`**, and **`Compute Matrix`**.
   - Resolve workspace strictly from the active Acpira session's exact project folder (passing both session ID and explicit workspace path when available, and never silently falling back to another unrelated project's cached `cwd` when a session ID is supplied).
   - Ensure clicking **`Knowledge Map`** or **`Compute Matrix`** reliably focuses/opens the exact workspace window and activates the requested view by combining `.research/.pending_vscode_view.json` with `vscode://lemmata.lemmata/open?...&token=...` URI dispatch and token-based deduplication in the VS Code extension.

## Consequences

### Benefits
- Both workbench windows feel like one cohesive scientific instrument with zero wasted whitespace and zero raw programmer internals exposed to the physicist.
- Researchers regain instant 1-click access to VS Code, Knowledge Map, and Compute Matrix for the exact active project.
- Agents write zero YAML view specs and zero separate plotting-only studies, staying focused on physics.

### Accepted limitations
- Existing standalone figure-only studies from older runs remain accessible if they contain unlinked figures, while provenance-matched figures surface directly inside their parent simulation study's `Overview` tab.
- Programmatic dataset ranking uses structural heuristics (dimensionality, group path, coordinate vs. observable naming); researchers can still select any dataset manually from the `Datasets` sidebar.

## Revisit when

Supersede or extend this record if Acpira introduces a native multi-button statusbar group API or if researchers request saved interactive slice presets directly from the `Data` tab UI (user-initiated, never agent-authored). Guardrail to keep: never re-collapse the three Acpira statusbar launchers or require agents to author view YAML specs.
