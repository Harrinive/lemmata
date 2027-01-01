# Lemmata Workbench — Immutable UI/UX Canon

> **Immutability Rule:** This document is the fixed ruler for all Frontend Blind Graders and deterministic Playwright + `axe-core` evaluators. Hillclimb Editors MUST NEVER modify this file.

## 1. Foundational Standards & Design Lineage

This canon synthesizes five proven web and scientific-tool design systems tailored specifically for theoretical and computational physicists:

1. **Vercel Web Interface Guidelines (`vercel-labs/agent-skills`)**: crisp typography hierarchy, tabular numerals (`font-variant-numeric: tabular-nums`), accessible focus rings, zero layout shift, clean truncation (`…` at word boundaries, never mid-word slice), exact singular/plural grammar (`1 run` vs `2 runs`), keyboard navigation, and zero redundant affordances.
2. **Paul Bakaus's `impeccable` (`pbakaus/impeccable`) & Anthropic `frontend-design`**: calm editorial restraint, intentional hierarchy over card-soup clutter, high-contrast legibility across both dark and light themes, authentic domain typography (mathematical notation rendered cleanly rather than monospace source leaks), and anti-slop discipline (no generic marketing gradients, neon borders, decorative badges, or redundant icons).
3. **Nielsen's 10 Usability Heuristics & Cognitive Walkthroughs**:
   - *Match between system and the real world*: display physical observables (`$f_{01}$ (GHz)`, `$|\langle 0|\hat{n}|1\rangle|$`, `$\Phi_{\text{ext}}$`) instead of raw Python variable identifiers (`abs_n_01_half`, `num.N_cut_ladder`, `E_C_GHz`).
   - *Visibility of system status*: active Quest jobs surface immediately (`Quest` with amber `waiting` or animated `working` ring), and disappear cleanly when idle so zero dead boxes clutter the workspace.
   - *Recognition rather than recall*: every visual element explains its scientific meaning on first glance; causal relationships illuminate on hover/select without forcing memory of IDs.
   - *Aesthetic and minimalist design*: every pixel earns its ink; zero plumbing jargon (no raw UUIDs, `/Users/...` host paths, internal enum strings, or raw shell/rsync commands).
4. **Tufte Data-Ink Ratio + Marimo / Observable / W&B / Linear Progressive Disclosure**:
   - Lead with plots, rendered math, and scientific regimes; tuck secondary metadata into quiet single-click drawers.
   - Show only changed parameters in comparison tables; keep constant parameters in a single compact header strip.
   - Never drop figures silently because of arbitrary byte caps.
5. **Strict 2-Window Division of Labor (Zero UI Duplication)**:
   - **Window 1 — Acpira Right Sidebar (`320 px` Research Manager):** progress, live pulse, and triage ONLY. Two slim tabs (`Compute`, `Knowledge`) plus 3 compact 1-click statusbar launchers (`VS Code`, `Knowledge Map`, `Compute & Data`). No Side-Chat plugin tab, no cramped `slot: "page"` modal, no manual `Capture Claim` button, no manual `Plan Selective Pull` button or rsync preview box.
   - **Window 2 — VS Code Full-Width Visual Workbench (`1440 px` Webview; `lemmata view` CLI fallback):** hosts ONLY the 2 cross-file visual surfaces VS Code lacks natively (**Knowledge Map** and **Compute & Data**). Never duplicate VS Code's native `.png`, `.md`, `.tex`, `.py`, or `.h5` (`vscode-h5web`) editors; double-clicking or clicking "Open file" jumps natively into an adjacent VS Code split pane via `vscode.open`.

### 1.1 Host-Native Visual System & Anti-Slop Constraints ([ADR 0007](../decisions/0007-native-vscode-editorial-monograph-and-acpira-sidebar-ui.md))

Each window strictly follows its own host aesthetic while enforcing explicit anti-slop rules so iterative UI edits never drift back into generic SaaS templates:

- **VS Code Workbench (Editorial Monograph + Native VS Code Chrome):**
  - Bind all workbench surfaces, borders, text, focus rings, and sashes to `--vscode-*` CSS tokens with Dark Modern (`#1f1f1f`/`#181818`/`#2b2b2b`) and Light Modern (`#ffffff`/`#f8f8f8`/`#e5e5e5`) fallbacks for standalone `lemmata view`; zero hardcoded cool blue-slate surfaces.
  - Enforce tight VS Code geometry (`2 px`/`4 px`/`6 px` max radii), flat surfaces with `1 px` hairlines, zero resting card drop shadows, zero `backdrop-filter` blur on topbars or docked panes, zero `translateY` card hover-lift bounce, and zero `99 px` pill soup on cards or headers (circular status dots only).
  - Use system editorial serifs (`"Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif` — zero external web fonts) for **Knowledge Map cards and section titles**, **Claim Inspector titles and Notes**, **Expanded Slide titles and notes**, and **Compute & Data study and run titles** so KaTeX serif math blends seamlessly into prose; keep all chrome, IDs, paths, and tabular telemetry in VS Code sans and monospace.
  - Consolidate top chrome into a **single unified `36 px` flat bar** with inline ghost filters and `2 px` underline sub-tabs (no stacked `.wb-topbar` + `.wb-subbar` double bars).
  - Dock `ClaimInspector`, `Studies`, `Datasets`, and `RunInspectorDrawer` as **default-closed, flush VS Code split panes** with draggable `var(--vscode-sash-hoverBorder)` sashes (`< 900 px` responsive overlay fallback), leaving `ExpandedSlideView` as the centered side-by-side reading modal.
  - Limit Sweep controls to at most **two rows** above the data with strictly **one** `⇄` Swap control; frame 2D heatmaps as flush `1 px`-grout (`0 px` radius) grids with subtle diagonal hatching + amber/crimson corner dog-ears for unconverged/failed cells (`>= 4.5:1` WCAG AA contrast) and `0 ms` pinned crosshair readouts; frame 1D curves with unboxed Tufte range-frame axes and a vertical crosshair.
- **Acpira `320 px` Sidebar (Pure Acpira Sans Native Style):**
  - Use Acpira's injected skin tokens exclusively (`--bg-0`, `--bg-1`, `--line`, `--brand`, `--hover`, `--r-sm`, `--r-md`, `--frame-lead`, `--frame-trail`) and **Pure Acpira Sans** (`var(--font, inherit)` — no serif in Acpira).
  - Collapse header counts and the `Knowledge Map ↗` / `Compute & Data ↗` launcher into one compact top line.
  - Render claims and studies as quiet grouped flat hairlined rows inside subtle `--bg-1` containers with `2 px` inset left brand bars on `Core` claims and actively `Running` studies (zero card-per-row shadows, hover lift, or duplicate dot + `99 px` status pills); reserve flat subtle-tinted attention cards strictly for active proposals, stale/refuted alerts, and live Slurm jobs.

---

## 2. "A Map, Never a Document Wall" — VS Code Knowledge Map Rules

The Knowledge Map MUST look and feel like a crisp, calm cartographic overview of a physics paper's logical skeleton — never a cluttered whiteboard or document wall:

1. **Deterministic Hierarchical Layout**: Nodes are laid out deterministically via `elkjs` inside soft, collapsible topic/section containers (never random force-directed spaghetti).
2. **Native Mac Trackpad Camera**:
   - Two-finger scroll pans smoothly in 2D (`panOnScroll`), never hijacking vertical page scroll.
   - Trackpad pinch (`wheel` with `ctrlKey`) zooms exponentially anchored at the cursor position.
   - Double-clicking a topic container fits/flies cleanly to that container; a collapsible minimap provides spatial orientation.
3. **3-Tier Semantic Zoom (`Auto | Macro | Meso | Micro` with Hysteresis & Strict Information Budgets)**:
   - **Macro**: Topic containers + epistemic status count pills + high-level inter-section links only. Individual claim text is hidden.
   - **Meso (default landing zoom)**: Clean signpost cards showing ONLY: epistemic status dot, KaTeX-rendered title, and quiet attachment indicators (figure/HDF5/code). Zero paragraphs, zero inline editors, zero embedded full-size plots.
   - **Micro (ADR 0004 Slide Model)**: Snug, non-truncating slide cards in 4 programmatically inferred layouts (Figure, Equation, Metric/Contrast, Statement/Question), with full reading in a floating side-by-side `ExpandedSlideView` — NEVER inline Markdown/Monaco editors on the canvas.
4. **Calm Epistemic Color Semantics ONLY**:
   - Colors communicate scientific epistemic status exclusively: muted emerald (`Accepted` / `accepted`), warm amber (`stale`), restrained crimson (`refuted`), neutral slate (`Draft` / `draft`; legacy `working`/`proposed`/`verified` aliases normalize cleanly), dim muted gray (`superseded`/`quarantined`).
   - Never use decorative rainbow borders, glowing neon halos, or per-category bright color riots.
5. **Focus-Cone Quiet Edges & Uniform Macro Highlighting ([ADR 0008](../decisions/0008-compact-knowledge-map-legend-and-uniform-macro-edges.md))**:
   - Default view keeps edge labels hidden and edges subtle so structure reads cleanly at a glance.
   - Hovering or selecting any node dims unrelated nodes/edges to ~`0.25` opacity and illuminates the direct upstream/downstream causal cone plus edge kind labels (`supports`, `depends on`, `refutes`, etc.).
   - In Macro view, highlight all incident cross-section edges and connected neighbor section cards uniformly in brand accent color—never split outgoing vs. incoming Macro edges into separate hues (arrowheads already show direction).
6. **Compact Wrapping `?` Legend Popover ([ADR 0008](../decisions/0008-compact-knowledge-map-legend-and-uniform-macro-edges.md))**:
   - Keep the `?` legend closed by default and render it as a compact, wrapping category popover (`Card`, `Cross-check`, and `Edges` in Meso/Micro only) that fits narrow panes (`<= 360 px`) with zero horizontal overflow or clipping.
   - Never repeat top-bar `Status` filters, dock `Controls` hints, or Macro `Outgoing`/`Incoming` edge entries inside the legend.
7. **Single-Click Docked Split Inspector & Double-Click Native Split-Pane Jump**:
   - Single-clicking a node opens a flush right-hand docked VS Code split inspector (with draggable resize sash and zero canvas occlusion) showing full editorial-serif KaTeX `Notes`, full-DPI `webview.asWebviewUri` (or `/api/file`) figures, parameter regime table, 1-click `Accept` (`kg.accept_claim`) and `Cross-check` (`acpira.crosscheck`) actions, clickable `Connections` (`Feeds into` / `Follows from`), and Proposed Change diffs.
   - Double-clicking a node or clicking an attached artifact (including backing `lemmata/notes/` Lab Notes) opens the backing `.md`, `.tex`, `.py`, `.png`, or `.h5` file natively in an adjacent VS Code split pane (`vscode.open` / `vscode-h5web`).

---

## 3. Hard Automated Invariants (Layer 1 — Zero Tolerance)

Every build MUST satisfy all 7 deterministic Playwright + `axe-core` invariants across `{320×820 Acpira panels, 1440×900 VS Code Webview / lemmata view} × {dark, light}` themes on both the primary adversarial fluxonium fixture and the held-out transmon readout fixture:

| ID | Hard Invariant | Automated Check |
|---|---|---|
| **I1** | **Zero Raw LaTeX Leaks** | No visible DOM text node contains unrendered `$...$` or `$$...$$` math delimiters (`data-math-rendered="true"` / `.katex` / `<math>` present wherever LaTeX inputs exist). |
| **I2** | **Zero Dropped Plots** | Every study/claim with a real matplotlib PNG (including `>300 KiB` high-DPI files) renders an `<img>` with `complete === true && naturalWidth > 0`. |
| **I3** | **Zero Raw Physics Variable Keys & Zero Plumbing Jargon** | Visible text contains zero raw `snake_case` physics keys (`abs_n_01`, `f01_GHz`, `E_C_GHz`, `num.N_cut`), zero `1 runs` / `plot(s)` grammar errors, zero mid-word truncations without `…`, zero `/Users/...` host paths, zero raw UUIDs, and zero manual `Capture Claim` / `Plan Selective Pull` / `Side-Chat` / `Quest (quest)` chrome. |
| **I4** | **Zero Duplicate Action Affordances** | Each distinct HDF5 file exposes at most one `H5Web` open button per study (multiple datasets inside the same `.h5` file are aggregated cleanly). |
| **I5** | **Strict Contrast & Accessibility (`axe-core`)** | Zero `critical` or `serious` `axe-core` violations across dark and light themes; heatmap cell text contrast is strictly `>= 4.5:1` WCAG AA against its rendered cell background color. |
| **I6** | **Zero Horizontal Overflow, Clipping, or CSP Errors** | `scrollWidth <= clientWidth + 1` at `320 px` and `1440 px`, zero visible clipped buttons, zero console errors, zero uncaught page errors, and zero network/CSP violations under Acpira's exact iframe CSP (`default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:`). |
| **I7** | **Interactive Functional Completeness** | Cognitive Walkthrough clicks succeed: Compute/Knowledge switching, Study detail expansion, Knowledge Map Macro/Meso/Micro semantic zoom buckets, Focus-Cone node selection dimming unrelated nodes (`opacity <= 0.35`), Side Inspector opening with full-DPI figure & math, and Compute / Sweep Matrix contextual tab switching (`Overview` / `Data` / `Runs` / `Sweep`, including 2D heatmap, 1D curve, and run comparison). |

---

## 4. Blind Grader Rubric (Layer 3 — 100-Point Qualitative Scale)

When all 7 hard invariants pass, the Blind Grader evaluates shuffled `arm_a/` vs. `arm_b/` visual artifacts across five dimensions (20 points each, passing bar `>= 85/100` with zero blocking `FAILURES` and zero `REGRESSIONS`):

1. **Scientific Clarity & Math/Plot First (20 pts):** Does a physicist immediately read the physical story, key observables, units, and plots without decoding code identifiers?
2. **Cartographic Restraint & Spatial Rhythm (20 pts):** Is the Knowledge Map a calm, scannable map (clear hierarchy, generous whitespace, quiet edges, no document-wall clutter) and are 320 px Acpira panels airy and glanceable?
3. **Typography, Alignment & Dark/Light Polish (20 pts):** Crisp hierarchy, aligned tabular numbers, balanced padding, thoughtful light and dark palette harmony (not inverted muddy grays or harsh neon).
4. **Progressive Disclosure & Signal-to-Noise (20 pts):** Only attention-worthy states surface in the 320 px manager; deep exploration lives cleanly in the full-width workbench and Side Inspector; idle subsystems disappear.
5. **Interactive Affordance & Visual Consistency (20 pts):** Hover/selected/focus-cone states, status dots, tabs, heatmaps, and action buttons look cohesive, obvious, and native to Acpira and VS Code.

**Pass Criteria for Blind Grader:**
- Zero Layer-1 hard invariant failures.
- Qualitative score `>= 85/100`.
- Zero `REGRESSIONS` relative to the comparison arm.
- Candidate arm is **preferred** (or clearly tied at `>= 90/100`) over baseline/current-best across both dark and light themes and across both primary and held-out physics fixtures.
