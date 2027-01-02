# Architecture Decision Records

This directory records architectural, schema, and ontology decisions for Lemmata, especially choices that are expensive to reverse or likely to resurface in future discussions and agent sessions.

Decisions are **append-only**. Once accepted, a record is not rewritten to reflect a change of mind; instead, add a new numbered record and update the earlier record's `Status` to `Superseded by NNNN`.

## Index

| ID | Decision | Status | Date |
|---|---|---|---|
| [0001](0001-keep-four-claim-kinds-no-citation-node.md) | Keep four `ClaimKind` values and omit a dedicated citation or literature node kind | Accepted | 2026-12-23 |
| [0002](0002-keep-claims-in-git-move-events-to-research.md) | Keep per-claim Markdown in outer Git, move event log to `.research/events.jsonl`, and model automated claim ownership | Superseded by 0006 | 2026-12-23 |
| [0003](0003-three-tier-data-inspection.md) | Adopt a three-tier physics data inspection architecture (nD built-ins, declarative views, and explicit-run Python or Marimo inspectors) | Accepted (Tier-2 agent views & path superseded by 0005, 0006) | 2026-12-23 |
| [0004](0004-knowledge-map-slide-model-and-semantic-zoom.md) | Lock Knowledge Map slide model, auto-switching semantic zoom, causal section ordering, `Working`/`Accepted` labels + 1-click Accept, and toolbar filters | Accepted (chrome by 0007; prompt/byte-cap by 0009; `Draft`/`Cross-check` in v0.6.0) | 2026-12-25 |
| [0005](0005-compute-matrix-unified-ui-and-acpira-launchers.md) | Lock Compute Matrix figure provenance cross-linking, unified compact UI, collapsible sidebars, single-run popovers, programmatic data ranking, and three Acpira launchers | Accepted (chrome & naming by 0007; figure-polish workflow by 0009) | 2026-12-25 |
| [0006](0006-consolidate-lemmata-layout-and-cli-hooks.md) | Consolidate tracked state under `lemmata/`, move local state to `.lemmata/`, split verification receipts, replace vendored `hooks/` with CLI and plugin hooks, and stop editing user-owned agent files | Accepted (extended with `lemmata/notes/` by 0009) | 2026-12-28 |
| [0007](0007-native-vscode-editorial-monograph-and-acpira-sidebar-ui.md) | Lock host-native UI design system: native `--vscode-*` chrome + Editorial Monograph system serif, unified `36 px` topbar, docked resizable split panes, scientific data framing, and Pure Acpira Sans flat sidebar | Accepted (`Working` -> `Draft` in v0.6.0) | 2026-12-28 |
| [0008](0008-compact-knowledge-map-legend-and-uniform-macro-edges.md) | Lock compact wrapping Knowledge Map `?` legend (omitting `Controls`, `Status`, and Macro edge splits) and uniform brand highlighting for incident Macro edges and connected sections | Accepted | 2026-12-30 |
| [0009](0009-agent-workflow-role-separation-and-prompt-design.md) | Adopt `AGENT_WORKFLOW_CANON.md`: three-role separation (`Researcher`, `Verifier`, two-mode `Curator / Presenter`), Git-tracked `lemmata/notes/` Lab Notes vs. `lemmata/claims/` slides, two-speed live monitoring, and performance-first role-scoped prompt design | Accepted | 2026-12-31 |
| [0010](0010-three-medium-presentation-and-definition-closure.md) | Lock three-medium presentation synergy (images/Lab Notes for data, story for physics, math for math), upstream-or-local definition closure, standalone presentation playbook, and conservative Layer-1 prose checks | Accepted | 2027-01-01 |

## Lightweight template

Use a short, scannable structure for new records (`NNNN-short-kebab-title.md`):

- **Status:** Proposed | Accepted | Superseded by NNNN
- **Date:** `YYYY-MM-DD`
- **Context:** The concrete problem, constraint, or recurring question.
- **Decision:** What we chose to do (and what we explicitly chose *not* to do).
- **Consequences:** Accepted trade-offs, current workarounds, and known limitations.
- **Revisit when:** Concrete triggers that warrant superseding this decision, plus guardrails to keep if revisited.
