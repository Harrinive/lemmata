# 0008: Compact Wrapping Knowledge Map Legend & Uniform Macro Edge Highlighting

- **Status:** Accepted
- **Date:** `2026-12-30`

## Context

Live review of the Knowledge Map `?` legend popover and Macro view surfaced three recurring UX issues:

1. **Overlong single-line legend that failed on narrow panes:** The legend rendered as a wide `flex-wrap: nowrap` horizontal strip with hidden horizontal scrolling (`scrollbar-width: none`). Even on wide windows it spanned most of the canvas, and in narrow VS Code split panes it silently clipped items past the right edge.
2. **Redundant legend sections:** Including `Controls` (drag/pan/multi-select hints already exposed via dock button tooltips and shortcuts) and `Status` (already shown permanently in the top bar as interactive colored filter dots) bloated the legend without adding new information.
3. **Unnecessary outgoing vs. incoming color split in Macro view:** Coloring incident Macro bundle edges and neighbor section cards differently for outgoing (`--brand` blue) vs. incoming (`--edge-incoming` teal) added a second accent hue and two Macro-only legend items even though arrowheads already show edge direction.

## Decision

Lock the following permanent Knowledge Map legend and Macro highlighting rules:

1. **Compact Stacked Wrapping Legend Popover:**
   - Render the `?` legend as a compact vertical popover card anchored above the zoom dock (`Card`, `Cross-check`, and—in Meso/Micro only—`Edges`), with aligned monospace headings and wrapping item rows (`flex-wrap: wrap`) so every item remains visible without horizontal overflow or clipping down to narrow panes (`<= 360 px`).
   - Permanently **omit `Controls`** from the legend (keep drag/pan/shortcut hints in dock button tooltips and command labels).
   - Permanently **omit `Status`** from the legend (epistemic status dots already live permanently in the unified top bar as interactive filters).
   - Permanently **omit `Outgoing` / `Incoming` edge entries** in Macro mode; show the `Edges` row (`Dependency`, `Supports`, `Refutes`, `Supersedes`) only in Meso and Micro views where stroke style and color encode distinct semantic relation types.

2. **Uniform Macro Edge & Connected-Section Highlighting:**
   - Do not color-code outgoing vs. incoming edges separately in Macro view.
   - Highlight all incident Macro bundle edges (and their active edge pills) uniformly in `var(--brand)` with `url(#wb-arrow-brand)`, and highlight all connected neighbor section cards with a single uniform `data-overview-connected="true"` brand-tinted border (`computeConnectedClusterIds`). Rely on arrowheads and hover tooltips to communicate direction.

## Consequences

### Benefits

- The `?` legend stays compact (~410–450 px on desktop, wrapping cleanly on narrow panes with zero horizontal scroll or clipping) and matches the width of the zoom dock beneath it.
- Macro view uses a calmer single-accent highlight without introducing a separate teal edge color (`--edge-incoming`) or extra legend keys.
- Eliminates visual duplication with the top status filter bar and dock tooltips.

### Accepted trade-offs

- Researchers scanning a densely connected Macro section rely on arrowheads (and hover tooltips) rather than distinct edge hues to tell incoming from outgoing links.
- Status dot meanings are read from the top status bar rather than repeated inside the `?` popover.

## Revisit when

Supersede this record only if Macro view introduces multiple distinct inter-section relation classes that require separate visual encodings, or if top-bar status filters are ever hidden by default so status dot labels are no longer visible on screen.

### Guardrails if revisited

- Never revert `.wb-map-legend` to a `nowrap` silently clipped horizontal strip (`overflow-x: auto; scrollbar-width: none`).
- Never duplicate top-bar status filter labels or dock tooltip controls inside the `?` legend.
- Keep `scrollWidth <= clientWidth + 1` and zero clipped items across narrow (`360 px`–`520 px`) and wide (`1280 px`+) viewports.
