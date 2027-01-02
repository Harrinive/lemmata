# Lemmata

[![CI](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml/badge.svg)](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/lemmata.svg)](https://pypi.org/project/lemmata/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Workbench for autonomous research and human learning, with an interactive Knowledge Map, verification guardrails, and live compute monitoring.**

Coding agents can run parameter sweeps and draft derivations overnight, yet raw chat transcripts leave physicists with scattered plots, silent convention bugs, and no clear picture of what was established. Lemmata plugs into your existing VS Code workspace and coding agent—with native **Acpira** and **Antigravity** plugins for automatic guardrails, Lab-Note memory, and background Knowledge Map updates, plus standalone stdio MCP support for Claude Code, Codex, Cursor, and OpenCode. Canonical project state stays as plain text in Git, while HDF5 and NPZ inspection, Slurm cluster monitoring, Zotero grounding, and LaTeX publishing remain opt-in.

[Why Lemmata](#why-lemmata) · [How it works](#how-lemmata-works) · [Knowledge Map](#knowledge-map) · [Compute & Data](#compute--data) · [Guardrails & loops](#guardrails-and-bounded-loops) · [Quick start](#quick-start) · [Reference](docs/reference.md) · [llms.txt](llms.txt)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-overview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-overview-light.png">
  <img alt="Overview of Lemmata in a 2x2 layout showing the Knowledge Map linking Assumed Claim A, Accepted Claim B, and Refuted Claim C, math, plots, and Lab Notes pairing Hψ = E(λ)ψ with an exact-versus-approximation plot, notes.md, and solver.py lines 12 to 28, Compute & Data monitoring local and Slurm sweeps with running, queued, and hatched amber-corner unconverged cells, and Human-in-the-Loop review with a Cross-checked badge and Approve or Dismiss controls." src="docs/assets/hero-overview-light.png">
</picture>

## Why Lemmata

Autonomous runs break silently when agents drift across unit conventions, revisit ruled-out regimes, or lose numerical provenance. Even when a calculation succeeds, long chat logs bury the physical argument so humans lose the thread. Lemmata anchors agent-assisted physics on four principles.

- **Human learning stays central.** Every claim, equation, figure, and assumption lives on an editorial Knowledge Map built for reading and sign-off rather than chat scrollback, linked directly to full technical Lab Notes.
- **Agents research, humans accept.** Coding agents focus on physics, tracked sweeps, and free-form Lab Notes while background curation distills `draft` slides and revision-pinned cross-checks; `accepted` status requires explicit human approval or an isolated read-only check.
- **Plain text in Git, binaries shielded.** Tracked Lab Notes, claims, conventions, run cards, and passing verification receipts live under `lemmata/`, while disposable caches stay in `.lemmata/` and `.h5` and `.npz` data remain guarded against accidental deletion.
- **Zero IDE lock-in.** Runs inside your existing VS Code workspace or the browser viewer (`lemmata view`), with native plugins for **Acpira** and **Antigravity** and standalone MCP support for Claude Code, Codex, Cursor, and OpenCode.

## How Lemmata works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/how-lemmata-works-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/how-lemmata-works-light.png">
  <img alt="Three-stage diagram of how Lemmata works: Stage 1 Researcher focuses on physics with tracked runs (lemmata track), free-form Lab Notes (lemmata/notes/), and ruled-out regimes (BACKTRACKS.md); Stage 2 Background Curator runs non-blocking and read-only on code and data to distill notes, runs, and receipts into atomic Knowledge Map slides (lemmata/claims/) while protecting accepted claims via Proposed Changes; Stage 3 Human Review inspects slides and Lab Notes in VS Code or browser, triggers fresh read-only checks, and approves or reverts updates with one-click undo; bottom bar notes native Acpira and Antigravity plugins alongside standalone MCP clients." src="docs/assets/how-lemmata-works-light.png">
</picture>

*Lemmata separates live physics discovery from Knowledge Map curation so coding agents focus on calculations and reasoning while humans always have an up-to-date, reviewable map of what was established.*

- **Researcher stays in physics.** Your coding agent writes solver code, runs tracked sweeps (`lemmata track`), checks numerical invariants (`verify_physics`), logs dead ends (`lemmata/BACKTRACKS.md`), and captures full derivations and tables in free-form Lab Notes (`lemmata/notes/`).
- **Background Curator builds the Knowledge Map.** Automatically at milestones and turn end—and strictly read-only on your code and data—the Curator distills Lab Notes, runs, and receipts into concise slides with causal links and clean equations, routing any update to human-owned claims into reviewable Proposed Changes.
- **Native plugins for Acpira and Antigravity.** Both plugins bring automatic safety guardrails, Lab-Note memory, and background Knowledge Map curation straight into your sessions, while any other MCP coding agent (Claude Code, Codex, Cursor, OpenCode) works standalone through `lemmata-mcp` and the CLI.

## Knowledge Map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/knowledge-map-tour-dark.gif">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/knowledge-map-tour-light.gif">
  <img alt="Seamless looping tour of the Lemmata Knowledge Map on a 1D quartic anharmonic oscillator moving across all three semantic zoom tiers (Macro sections, Meso claims, and Micro slides with inline plots and KaTeX equations), opening claim C-04 in the Claim Inspector, and launching a live cross-check in Acpira that shows the active Running state before returning cleanly to Macro." src="docs/assets/knowledge-map-tour-light.gif">
</picture>

*Knowledge Map for a 1D quartic anharmonic oscillator (H = a†a + 1/2 + λx⁴), moving across Macro, Meso, and Micro zoom, inspecting `C-04`, and launching a live cross-check in Acpira.*

- **Editorial reading, Lab Notes, and semantic zoom.** Move across `Auto`, `Macro`, `Meso`, and `Micro` zoom with offline KaTeX math, rendered standalone TikZ `.tex` and `.pdf` figures, focused slide layouts, causal-cone illumination, and one-click links to backing Lab Notes and linked Compute & Data studies.
- **Unified status, cross-checks, and derived staleness.** Distinguish `Draft` (`draft`) claims and `Open` questions from `Accepted` (`accepted`) findings, watch live compute pulses in the top bar for active sweeps, trigger live agent cross-checks (`clean` or `discrepancy`) directly from any claim, and compute 1-hop `waiting on` staleness without rewriting untouched Markdown files.
- **Multi-select triage and safe edits.** Switch between Select (`V`) and Hand (`H` or `Space`) modes, marquee-select claims for batch accept, move, cross-check, or manual linking, inspect directional connections and provenance, and revert any batch with one-click undo.

## Compute & Data

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/compute-monitor-tour-dark.gif">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/compute-monitor-tour-light.gif">
  <img alt="Seamless looping two-step tour of Lemmata Compute & Data opening the Studies panel with a live running sweep progress bar alongside finished converged and partially converged studies, inspecting an unconverged 2D heatmap cell in Run Details, and slicing raw 3D eigenvalues in anharmonic_sweep.h5 inside the Data tab before returning cleanly to the heatmap." src="docs/assets/compute-monitor-tour-light.gif">
</picture>

*Compute & Data monitoring live running and finished studies in the `Studies` panel, inspecting unconverged sweep runs, and slicing raw HDF5 arrays in the `Data` tab.*

- **Plots-first live local and Slurm monitoring.** Track local scripts (`lemmata track`) and Slurm jobs with live progress, automatic convergence health across 1D curves, 2D heatmaps, and interactive 3D scatter views (`scatter3d`), diagonal hatching for unconverged cells, crimson markers for failed runs, and direct claim deep links back to the Knowledge Map.
- **In-place array slicing and comparisons.** Inspect `.h5`, `.npz`, `.npy`, `.csv`, and `.json` outputs with native `complex128` projections (`|z|`, `Phase`, `Re`, `Im`), overlay multi-dataset 1D curves, diff runs or studies side by side, and review 3-up figure galleries inside VS Code.
- **Pinned views and custom inspectors.** Pin reusable plots into tracked `lemmata/views/`, launch Marimo notebooks, run AST-discovered Python scripts in `inspectors/` on click, and quote any study or figure straight back into your agent.

## Guardrails and bounded loops

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/guardrails-loop-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/guardrails-loop-light.png">
  <img alt="Two-band diagram of Lemmata guardrails and bounded research loops showing a four-stage loop from Knowledge Map statuses to zero-token lemmata frontier ranking, capped lemmata step or run workers, and a fresh read-only check that reads workspace files only, paired with an always-on bottom rail covering units and dead ends, numerical checks, contract and data locks, and human ownership." src="docs/assets/guardrails-loop-light.png">
</picture>

*Bounded research loop (Knowledge Map, zero-token frontier ranking, capped `step` or `run` worker, and fresh read-only check) paired with always-on session guardrails.*

- **Always-on physics and data guardrails.** Enforce unit and sign locks in `lemmata/conventions.yaml`, recall ruled-out regimes from `lemmata/BACKTRACKS.md`, check `NaN`/`Inf`, Hermiticity, and cutoff convergence, protect `.h5` and `.npz` binaries, and ground citations against Zotero, arXiv, and CrossRef.
- **Tamper-evident receipts and fresh review.** `verify_physics` binds consumed source hashes and metric checks into verifiable receipts promoted to `lemmata/receipts/` on attachment, and autonomous numeric acceptance runs through a fresh read-only verifier with no worker chat history.
- **Bounded autonomous cycles.** Rank stale checks and open questions deterministically via `lemmata frontier`, then run scoped `lemmata step` or `lemmata run` cycles against Claude Code or Codex under explicit wall-clock, cycle, and cluster-job budgets.

## Quick start

Requires **Python 3.11+**, [`uv`](https://docs.astral.sh/uv/) or `pip`, and **Git**.

### Install with your coding agent

Paste this prompt into Antigravity, Claude Code, Codex, Cursor, or OpenCode.

> Read `https://raw.githubusercontent.com/Harrinive/lemmata/main/docs/install-agent.md` and install Lemmata for my machine and current agent app.

Your agent installs `lemmata` and `lemmata-mcp`, wires MCP and the Acpira or Antigravity plugin with `lemmata mcp-install --client auto`, installs the VS Code extension when VS Code is present, and verifies the setup with `lemmata doctor --json`.

### Install manually

```bash
uv tool install lemmata
lemmata mcp-install --client auto
lemmata install-vscode-extension
lemmata init ./my-physics-project && cd ./my-physics-project && uv sync
```

Launch the browser workbench anytime with `lemmata view .`, or see [docs/reference.md](docs/reference.md) for [Acpira](https://github.com/hotic/acpira) + VS Code full setup, manual stdio MCP JSON, and `--domain superconducting-qubits`.

### Explore the transmon readout demo

Inspect the bundled superconducting-transmon investigation (19 claims, 4 studies, and 7 figures starting from `Q-01`) in [demos/transmon-readout/](demos/transmon-readout/README.md).

```bash
uv run lemmata view demos/transmon-readout/demo
```

You can also open `demos/transmon-readout/demo` directly in VS Code with no per-project `.venv`.

## Documentation and reference

| Document | Covers |
|---|---|
| [docs/reference.md](docs/reference.md) | Full 24-command CLI table, 9+1 MCP tools, Acpira, Antigravity, and standalone parity, workspace layout, customization, and repo map |
| [llms.txt](llms.txt) | Compact machine-readable index for coding agents and AI search |
| [docs/install-agent.md](docs/install-agent.md) | Non-interactive installation runbook for coding agents |
| [vscode-extension/README.md](vscode-extension/README.md) | VS Code extension views, shortcuts, settings, shared Python setup, and build steps |
| [docs/verification-review.md](docs/verification-review.md) | Verification receipts, `ClaimCrosscheck`, derived 1-hop staleness, and claim review semantics |
| [docs/research-loop.md](docs/research-loop.md) | Bounded terminal loops, wall-clock and cycle budgets, and Slurm admission rules |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System layers, storage contracts, verification flow, security controls, and [ADRs](docs/decisions/README.md) |
| [ROADMAP.md](ROADMAP.md) & [CHANGELOG.md](CHANGELOG.md) | Maturity gates, completed releases, and planned milestones |
| [demos/transmon-readout/README.md](demos/transmon-readout/README.md) | Completed superconducting-transmon readout demo workspace and fresh-run guide |
| [CONTRIBUTING.md](CONTRIBUTING.md) & [SECURITY.md](SECURITY.md) | Offline tests, CI checks, security boundaries, and [MIT license](LICENSE) |
