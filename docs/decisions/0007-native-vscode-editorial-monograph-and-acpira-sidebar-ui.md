# 0007: Host-Native UI Design System (VS Code Editorial Monograph & Pure Acpira Sans Sidebar)

- **Status:** Accepted (top-bar filter label canonicalized from `Working` to `Draft` in v0.6.0)
- **Date:** `2026-12-28`

## Context

Even after the structural workflows in [ADR 0004](0004-knowledge-map-slide-model-and-semantic-zoom.md) and [ADR 0005](0005-compute-matrix-unified-ui-and-acpira-launchers.md) stabilized, visual audits of Lemmata Workbench and the 320 px Acpira sidebar surfaced five recurring surface-level defects characteristic of generic SaaS / AI-generated dashboards:

1. **Hardcoded cool blue-slate workbench ignored VS Code themes.** `workbench.css` hardcoded `#141519` / `#1b1d23` / `#242833` and `#7ab0ff` with zero `--vscode-*` CSS tokens, making the workbench look like an embedded foreign webpage inside VS Code Dark Modern (`#1f1f1f` / `#181818`), Light Modern, Tokyo Night, or Catppuccin.
2. **Stacked frosted topbars and canvas-occluding floating panels.** Inside VS Code (which already renders an editor tab bar), stacking a `46 px` frosted `.wb-topbar` over a `40 px` frosted `.wb-subbar` consumed `86 px` of vertical chrome and repeated the active view name. Meanwhile, floating `14 px`-radius frosted-glass overlays (`ClaimInspector`, `Studies`, `Datasets`, `RunInspectorDrawer`) covered live graph nodes and plots, could not be resized, and forced fragile `--panel-right-reserve` layout offset hacks.
3. **Badge and pill soup plus consumer-SaaS motion.** Claim cards, inspector headers, Sweep toolbars (including duplicate `Swap` and `⇄ Swap X/Y` buttons), and 320 px Acpira sidebar rows repeated colored dots beside multiple `99 px` rounded capsules, wrapped every sidebar item in drop-shadowed cards, and bounced cards vertically (`translateY(-1.5px)`) on hover.
4. **Typography clash between UI sans and KaTeX math.** Bold sans-serif claim titles and inspector notes clashed subtly with serif Computer Modern equations rendered by KaTeX.
5. **Boxed dashboard framing on scientific data.** Wide pill-rounded heatmap cells with thick orange warning borders and heavily boxed 1D plots read as generic dashboard widgets instead of a scientific instrument.

## Decision

We lock a **host-native dual-surface visual system**: **VS Code views follow VS Code aesthetics** paired with **Editorial Monograph (Proposal B)** typography for scientific prose, while **Acpira sidebar panels follow Acpira aesthetics** in **Pure Acpira Sans**.

This record supersedes the visual chrome, frosted-glass overlay, floating-drawer, and `.wb-compute-subbar` clauses of [ADR 0004](0004-knowledge-map-slide-model-and-semantic-zoom.md) and [ADR 0005](0005-compute-matrix-unified-ui-and-acpira-launchers.md), while **preserving all functional decisions** in both records (the four-layout Micro slide model, auto-switching semantic zoom, forward causal section ordering, `Working` / `Accepted` labels and 1-click `Accept`, `ExpandedSlideView` centered reading modal, figure provenance cross-linking, programmatic `Data` ranking, zero agent-authored view specs, inline parameter and single-run popovers, and the three explicit Acpira statusbar launchers).

### 1. VS Code Workbench — Native `--vscode-*` Chrome & Tight IDE Geometry

- Bind all workbench surfaces, borders, text, focus rings, and resize sashes to VS Code's injected `--vscode-*` CSS custom properties (`--vscode-editor-background`, `--vscode-sideBar-background`, `--vscode-editorWidget-background`, `--vscode-panel-border`, `--vscode-widget-border`, `--vscode-focusBorder`, `--vscode-sash-hoverBorder`), with exact Dark Modern (`#1f1f1f` / `#181818` / `#2b2b2b`) and Light Modern (`#ffffff` / `#f8f8f8` / `#e5e5e5`) fallbacks for standalone `lemmata view`.
- Enforce VS Code geometry: `2 px` (kbd/tiny tags), `4 px` (buttons, inputs, claim cards, toolbar controls), and `6 px` max (popovers, modals, zoom dock). Ban `99 px` pill capsules on canvas cards, inspector headers, and sidebar rows (circular status dots only).
- Eliminate `backdrop-filter` blur on topbars and docked panes, resting card drop shadows, and vertical `translateY` hover-lift bounce on cards. Communicate hierarchy through flat tonal surfaces, `1 px` hairlines, flush `2.5 px` left epistemic bars, and smooth luminance + focus-cone dimming transitions.
- Render the Knowledge Map canvas on a subtle `28 px` architectural drafting hairline grid instead of default dot grids.

### 2. Editorial Monograph Typography (Proposal B — System Editorial Serifs Only)

- Define `--font-serif: "Charter", "Iowan Old Style", "New York", "Palatino Linotype", Georgia, serif;` using zero external web fonts (0 KB bundle overhead, strict CSP compliance).
- Apply `--font-serif` to **Knowledge Map cards and section titles** (Macro/Meso/Micro titles and Micro prose), **Claim Inspector titles and Notes**, **Expanded Slide titles and notes**, and **Compute & Data study and run titles**, so serif KaTeX math merges naturally into the prose.
- Keep all IDE chrome, buttons, tabs, claim IDs, file paths, parameter tables, axis ticks, and numerical readouts in `--vscode-font-family` sans and `--vscode-editor-font-family` monospace with `font-variant-numeric: tabular-nums`.

### 3. Single Unified `36 px` Topbar

- Collapse the stacked `46 px` `.wb-topbar` + `40 px` `.wb-subbar` into **one flat `36 px` bar** (`App.tsx`) exposing `headerLeftSlot` and `headerActionSlot` portal slots consumed by both `KnowledgeMapView` and `ComputeMatrixView`.
- In VS Code mode (`standalone={false}`), omit the redundant active view title (VS Code's editor tab already names it) and show compact project breadcrumb + inline view controls (`Accepted` / `Stale` / `Working` / `Show archived (N)` ghost toggles and `Changes` / `Search ⌘K` on Knowledge Map; `Studies ▾` + stepper + `Overview | Data | Runs | Sweep` `2 px` underline sub-tabs and plain convergence readout on Compute & Data).
- In standalone mode (`lemmata view`), render inline `Knowledge Map` / `Compute & Data` underline tabs and a compact theme toggle inside the same single `36 px` bar.

### 4. Default-Closed Docked Resizable VS Code Split Panes

- Render `ClaimInspector` (Knowledge Map), `Studies`, `Datasets`, and `RunInspectorDrawer` (Compute & Data) as **default-closed, flush docked flex split panes** (`0 px` gap, `0 px` radius, `0 px` shadow, `0 px` blur, `background: var(--bg-1)`) separated from the main canvas/content by a `1 px` hairline and a draggable, keyboard-accessible VS Code resize sash (`var(--vscode-sash-hoverBorder)` on hover/drag, width persisted in `localStorage`).
- Main canvases and plots reflow natively beside open split panes with zero occlusion and zero `--panel-right-reserve` offset workarounds. Narrow viewports (`< 900 px`) retain a responsive overlay fallback to prevent horizontal overflow.
- Keep `ExpandedSlideView` as a centered side-by-side reading modal, and keep small anchored popovers (`+N more`, `+N numerical`, single-run provenance, `Changes`, `ContextMenu`) crisp with `1 px` borders and `6 px` max radius.

### 5. Scientific Data Framing in Compute & Data

- Consolidate Sweep controls into at most **two rows** above the data (study header + fixed parameters + pinned `0 ms` live crosshair readout; underline observable strip + inline mode/axis/scale controls) with strictly **one** `⇄` Swap button.
- Render 2D heatmaps as flush `1 px`-grout grids (`0 px` cell radius) using subtle diagonal hatching (`<= 0.14` alpha) plus crisp amber/crimson corner dog-ear triangles for unconverged or failed cells, preserving strict `>= 4.5:1` WCAG AA text contrast across dark and light themes.
- Render 1D curves in `InteractiveChart` with frameless Tufte range-frame axes, minimal horizontal hairlines (zero vertical gridlines), and a pointer-snapping vertical crosshair + pinned tabular readout.

### 6. Acpira `320 px` Sidebar — Pure Acpira Sans & Quiet Grouped Flat Lists

- Keep `plugins/lemmata/ui/knowledge_panel.tsx`, `compute_panel.tsx`, and `shared/panel_style.ts` **100% Acpira skin-native**: read only Acpira's injected skin variables (`--bg-0`, `--bg-1`, `--bg-2`, `--fg-*`, `--line`, `--brand`, `--ok`, `--warn`, `--danger`, `--hover`, `--r-sm`, `--r-md`, `--frame-lead`, `--frame-trail`) and render all titles and prose in **Pure Acpira Sans** (`var(--font, inherit)`, zero serif).
- Collapse the panel title and full-width launcher CTA into one compact top row (`N claims · M links` + quiet `24 px` `Knowledge Map ↗` / `Compute & Data ↗` button + refresh icon), since Acpira's own `panel.tab` header already names the tab.
- Replace shadowed card-per-row + hover-lift bounce with grouped flat hairlined rows inside quiet `--bg-1` containers (`1 px solid var(--line)`, `border-radius: var(--r-md)`), marking `Core` claims and actively `Running` studies with a `2 px` inset left brand bar.
- Remove double-encoded dot + `99 px` status pills on list rows in favor of colored dots + plain tonal status text; reserve flat subtle-tinted attention cards strictly for pending proposals, stale/refuted alerts, and active Slurm jobs (hidden when idle).

### Rejected alternatives

- **Force VS Code styling inside Acpira (or Acpira soft styling inside VS Code).** Makes one host feel visually foreign beside its native sibling tabs (`Files`/`Git` in Acpira; `.py`/`.tex` editors in VS Code).
- **Bundle external web serif fonts (e.g., Source Serif 4 / Newsreader `.woff2`).** Adds unnecessary bundle weight and font-loading complexity when macOS/Windows/Linux system editorial serifs (*Charter / Iowan Old Style / Georgia*) already harmonize cleanly with KaTeX under strict CSP.
- **Keep pure sans-serif for VS Code scientific prose (Direction A alone).** Clean, but misses the distinctive typographic bond between mathematical prose and KaTeX serif equations that sets Lemmata apart from generic developer dashboards.
- **Adopt `@vscode/webview-ui-toolkit`.** Deprecated and archived by Microsoft on January 1, 2025; direct `--vscode-*` CSS variable mapping is lighter, future-proof, and theme-complete.

## Consequences

### Benefits

- Lemmata Workbench automatically inherits every VS Code theme (*Dark Modern*, *Light Modern*, *Tokyo Night*, *Catppuccin*, High Contrast) while establishing a distinctive, publication-grade scientific monograph identity.
- Reclaims `~50 px` of vertical canvas height on every workbench view and eliminates canvas occlusion and layout-reserve hacks when inspecting claims, runs, studies, or HDF5 datasets.
- Acpira's `320 px` panels blend naturally alongside Acpira's built-in `Files` and `Git` tabs across all Acpira skins (dark, warm, light, veil/glass) without card-soup clutter.

### Accepted trade-offs

- Opening a docked split pane narrows the adjacent canvas/content column horizontally on wide screens (`>= 900 px`), mitigated by default-closed drawers, smooth user-resizable sashes, and automatic canvas centering.
- Relying on system editorial serifs produces slight glyph differences across operating systems (*Charter / Iowan Old Style* on macOS vs. *Georgia* on Linux/Windows), which is acceptable given zero bundle overhead and consistent serif harmony with KaTeX.

## Revisit when

Supersede this record only if VS Code introduces a breaking change to webview `--vscode-*` theme token injection, or if cross-platform typography audits show Linux fallback serifs require bundling a single compact Latin `.woff2` serif face.

### Guardrails if revisited

- Never hardcode fixed surface hex colors in the VS Code webview when a `--vscode-*` token exists (keep fallbacks strictly for standalone `lemmata view`).
- Never reintroduce stacked dual topbars (`> 40 px`), floating blurred inspector overlays on wide screens (`>= 900 px`), duplicate Swap controls, `99 px` pill soup on cards/sidebar rows, or vertical card hover-lift bounce.
- Preserve strict host separation: VS Code chrome in VS Code, Pure Acpira Sans and Acpira skin tokens in Acpira.
