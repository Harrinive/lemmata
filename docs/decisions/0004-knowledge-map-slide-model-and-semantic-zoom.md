# 0004: Knowledge Map Slide Model, Semantic Zoom, Epistemic Labels, Causal Ordering & Filters

- **Status:** Accepted (frosted-glass floating inspector and overlay chrome superseded by [0007](0007-native-vscode-editorial-monograph-and-acpira-sidebar-ui.md); inline prompt/byte-cap clauses superseded by [0009](0009-agent-workflow-role-separation-and-prompt-design.md); display label canonicalized to `Draft`/`Accepted` & `Cross-check` in v0.6.0)
- **Date:** 2026-12-25

## Context

Live inspection of multi-stage physics exploration in the Knowledge Map surfaced five recurring UX and conceptual defects:

1. **Monotonous, clipped cards with dead whitespace:** Detailed cards rendered only two shapes (`text` and `text+figure`), truncated short summaries mid-sentence with `"..."` above large empty vertical voids, and compressed dense multi-panel figures into unreadable thumbnails. Meanwhile, the Side Panel (`STATEMENT`) read like a 20-number execution log full of one-off shorthand aliases instead of a clear physical explanation, and clicking a figure opened a dimmed modal lightbox that hid the claim text.
2. **Accidental removal of auto-switching semantic zoom:** Commit `62d405e` replaced auto-switching `Auto | Macro | Meso | Micro` zoom hysteresis with flat manual buttons, dropping a feature researchers rely on for zooming smoothly from section overview to individual slides.
3. **Backward section ordering:** Sorting sections strictly by core-claim order ignored inter-section causal edges, placing foundational root sections after dependent sections and creating backward `§3 → §2` arrows.
4. **Clipped edge pills and unreadable hover walls:** Inter-section edge pills were clipped by adjacent cards, and bundled edge hover popovers repeated multi-line claim titles in an ungrouped gray block.
5. **Misleading epistemic labels and unnecessary priority filters:** Displaying converged numeric findings as `Proposed` next to agent-authored `Verified` assumptions made completed numerical physics appear unfinished (since "verified" sounds like numerical checking rather than anti-self-grading review), with no direct way for the researcher to sign off on a claim in the Side Panel. Meanwhile, a `Core only` toolbar filter added noise when `Show archived (N)` already governed visibility cleanly.

## Decision

Lock the following permanent Knowledge Map design rules across backend, webview UI, Acpira panels, and agent prompts:

1. **Slide Model (`Micro Card = Slide, Side Panel = Speaker Notes`) with Zero Extra Agent Schema:**
   - Infer **four distinct Micro-card slide layouts** purely programmatically from existing claim content (never asking agents to author extra layout metadata):
     1. **Figure slide:** crisp, single-focus 1–2 panel visual + complete short punchline.
     2. **Equation slide:** highlighted key display equation (`$$...$$`) + complete short punchline.
     3. **Metric / Contrast slide:** compact key-number or baseline-vs-finding callout + complete short punchline.
     4. **Statement / Question slide:** crisp focal box for assumptions and open questions.
   - Render the complete short slide punchline with **zero mid-sentence `"..."` truncation** and **snug content-fitted card height** (no fixed dead blank space at the bottom of cards).
   - Structure the Side Panel as **Speaker Notes** (physical mechanism, story, scope) clearly separated from structured **Regime / Numerical Checks / Provenance** metadata below.
   - Replace the dimmed modal lightbox with a **floating elevated side-by-side Expanded Slide panel** (`16px` radius, elevated shadow, breathing viewport margins over a softly blurred translucent scrim with GPU-accelerated enter/exit transitions, shared identically with Compute Matrix): large crisp figure on the left beside the full un-dimmed title, slide punchline, speaker notes, and actions on the right.
   - Render all Knowledge Map overlays (`ClaimInspector`, `Changes`, `Search`, `ContextMenu`, `EdgeTooltip`, `Legend`, dialogs) with the unified frosted-glass floating panel aesthetic and smooth enter/exit transitions (`prefers-reduced-motion` respected).
   - Teach agents the Slide + Speaker Notes prose contract (`summary` = 1–2 plain story-first sentences with at most 1–2 headline numbers; `statement` = mechanism and scope without dumping convergence-ladder bookkeeping; standard physics terminology without one-off shorthand or code identifiers; clean 1–2 panel figures; stage-by-stage claim recording) strictly inside existing `tests/test_mcp_prompt_lean.py` byte caps.

2. **Auto-Switching Semantic Zoom (`Auto | Macro | Meso | Micro`):**
   - Restore and permanently retain `Auto | Macro | Meso | Micro` zoom-triggered semantic zoom hysteresis (`zoomModel.ts`).
   - Preserve decluttering wins alongside semantic zoom: no redundant outer container frame when only a single section is visible, minimap off by default, `?` legend popover, and live auto-fit when a seed graph expands into a multi-node map (unless the user has manually panned or zoomed).

3. **Forward Causal Section Ordering (`§1 → §2 → §3`):**
   - Order sections by **inter-section causal topological flow first** (root/foundational sections with zero incoming cross-section causal edges come first so inter-section arrows flow forward `§1 → §2 → §3`), using core spine order and section label strictly as tie-breakers within the same causal layer.

4. **Unclipped Edge Labels & Structured Hover Popovers:**
   - Keep inter-section edge pills compact and unclipped inside the inter-section gutter.
   - Render bundled edge hover popovers grouped by source claim with compact **ID badges** (`C-07 → C-04`), single-line titles, and color-coded relation pills (`assumed by`, `supports`, `refutes`).

5. **Epistemic Display Labels (`Working` / `Accepted`) & 1-Click `Accept`:**
   - Keep the canonical YAML enum (`proposed` / `verified` / `stale` / `refuted` / `superseded`) and anti-self-grading backend contract unchanged.
   - Display **`Working`** (for `proposed`) and **`Accepted`** (for `verified`) consistently across cards, the Side Panel, filters, legend, and Acpira panels.
   - Provide a **1-click `Accept` button** in the Side Panel (next to `Verify in Acpira`) backed by a researcher-actor `kg.accept_claim` RPC so the human researcher can explicitly accept a reviewed claim directly from the UI (never available for `question` claims).

6. **Toolbar Filters:**
   - Permanently omit `Core only` from the Knowledge Map toolbar.
   - Retain `Show archived (N)` (auto-hidden when `archived == 0`) alongside epistemic status filter pills.

## Consequences

### Benefits
- Physicists can scan a full multi-section map in seconds, read figures alongside speaker notes without dimmed overlays, follow natural left-to-right causal flow, and sign off on reviewed claims in one click.
- Agents stay focused on physics with zero extra card-layout YAML or schema overhead.
- Locking semantic zoom, causal section ordering, and toolbar scope in an ADR prevents silent regressions across future UI passes.

### Accepted limitations
- Auto-inferred slide layouts rely on existing claim structure (figures, display math, contrast numbers, or claim kind); claims lacking display math or figures intentionally use the clean Statement/Question slide rather than synthetic decorations.
- Displaying `Working` / `Accepted` differs lexically from the underlying YAML enum (`proposed` / `verified`); internal storage, CLI JSON, and MCP tool arguments keep the canonical enum for backward compatibility.

## Revisit when

Supersede this record only if researchers explicitly request user-editable custom card templates or a multi-tier peer-review workflow requiring distinct display states beyond `Working` and `Accepted`. Guardrail to keep: never reintroduce agent-authored card-layout metadata or remove `Auto` zoom hysteresis without explicit researcher sign-off.
