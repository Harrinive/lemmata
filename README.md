# Lemmata

[![CI](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml/badge.svg)](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/lemmata.svg)](https://pypi.org/project/lemmata/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Workbench for autonomous research and human learning, with an interactive Knowledge Map, verification guardrails, and live compute monitoring.**

Coding agents can run parameter sweeps and draft derivations overnight, yet raw chat transcripts leave physicists with scattered plots, silent convention bugs, and no clear picture of what was established. Lemmata plugs into your existing VS Code workspace and coding agent over stdio MCP (Antigravity, Claude Code, Codex, Cursor, OpenCode, or [Acpira](https://github.com/hotic/acpira)) so autonomous execution and human understanding live in one place. Canonical project state stays as plain text in Git, while HDF5 and NPZ inspection, Slurm cluster monitoring, Zotero grounding, and LaTeX publishing remain opt-in.

[Why Lemmata](#why-lemmata) · [Knowledge Map](#knowledge-map) · [Compute & Data](#compute--data) · [Guardrails & loops](#guardrails-and-bounded-loops) · [Quick start](#quick-start) · [Reference](docs/reference.md) · [llms.txt](llms.txt)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-overview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-overview-light.png">
  <img alt="Overview of Lemmata in a 2x2 layout showing the Knowledge Map linking Assumed Claim A, Accepted Claim B, and Refuted Claim C, math and provenance pairing Hψ = E(λ)ψ with an exact-versus-approximation plot, solver.py lines 12 to 28, and spectrum.tex, Compute & Data monitoring local and Slurm sweeps with running, queued, and hatched amber-corner unconverged cells, and Human-in-the-Loop review with a Cross-checked badge and Approve or Dismiss controls." src="docs/assets/hero-overview-light.png">
</picture>

## Why Lemmata

Autonomous runs break silently when agents drift across unit conventions, revisit ruled-out regimes, or lose numerical provenance. Even when a calculation succeeds, long chat logs bury the physical argument so humans lose the thread. Lemmata anchors agent-assisted physics on four principles.

- **Human learning stays central.** Every claim, equation, figure, and assumption lives on an editorial Knowledge Map built for reading and sign-off rather than chat scrollback.
- **Agents draft, humans accept.** Coding agents open `question` cards for planned sweeps, author `draft` claims once measured, and run revision-pinned cross-checks, while `accepted` status requires explicit human approval or an isolated read-only verifier.
- **Plain text in Git, binaries shielded.** Tracked claims, conventions, run cards, and passing verification receipts live under `lemmata/`, while disposable caches stay in `.lemmata/` and `.h5` and `.npz` data remain guarded against accidental deletion.
- **Zero IDE lock-in.** Runs inside your existing VS Code workspace, any stdio MCP coding agent, or the browser viewer (`lemmata view`), with typed Python `Protocol` interfaces for subfield customization.

## Knowledge Map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/knowledge-map-tour-dark.gif">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/knowledge-map-tour-light.gif">
  <img alt="Seamless looping tour of the Lemmata Knowledge Map on a 1D quartic anharmonic oscillator moving across all three semantic zoom tiers (Macro sections, Meso claims, and Micro slides with inline plots and KaTeX equations), opening claim C-04 in the Claim Inspector, and launching a live cross-check in Acpira that shows the active Running state before returning cleanly to Macro." src="docs/assets/knowledge-map-tour-light.gif">
</picture>

*Knowledge Map for a 1D quartic anharmonic oscillator (H = a†a + 1/2 + λx⁴), moving across Macro, Meso, and Micro zoom, inspecting `C-04`, and launching a live cross-check in Acpira.*

- **Editorial reading and semantic zoom.** Move across `Auto`, `Macro`, `Meso`, and `Micro` zoom with offline KaTeX math, rendered standalone TikZ `.tex` and `.pdf` figures, focused slide layouts, and causal-cone illumination.
- **Unified status, cross-checks, and derived staleness.** Distinguish `Draft` (`draft`) claims and `Open` questions from `Accepted` (`accepted`) findings, trigger live agent cross-checks (`clean` or `discrepancy`) directly from any claim, and compute 1-hop `waiting on` staleness without rewriting untouched Markdown files.
- **Multi-select triage and safe edits.** Switch between Select (`V`) and Hand (`H` or `Space`) modes, marquee-select claims for batch accept, move, cross-check, or manual linking, inspect directional connections and provenance, and revert any batch with one-click undo.

## Compute & Data

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/compute-monitor-tour-dark.gif">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/compute-monitor-tour-light.gif">
  <img alt="Seamless looping two-step tour of Lemmata Compute & Data opening the Studies panel with a live running sweep progress bar alongside finished converged and partially converged studies, inspecting an unconverged 2D heatmap cell in Run Details, and slicing raw 3D eigenvalues in anharmonic_sweep.h5 inside the Data tab before returning cleanly to the heatmap." src="docs/assets/compute-monitor-tour-light.gif">
</picture>

*Compute & Data monitoring live running and finished studies in the `Studies` panel, inspecting unconverged sweep runs, and slicing raw HDF5 arrays in the `Data` tab.*

- **Live local and Slurm monitoring.** Track local scripts (`lemmata track`) and Slurm jobs with live progress, automatic convergence health across 1D curves and 2D heatmaps, diagonal hatching for unconverged cells, and crimson markers for failed runs.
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

Your agent installs `lemmata` and `lemmata-mcp`, wires MCP with `lemmata mcp-install --client auto`, installs the VS Code extension when VS Code is present, and verifies the setup with `lemmata doctor --json`.

### Install manually

```bash
uv tool install lemmata
lemmata mcp-install --client auto
lemmata install-vscode-extension
lemmata init ./my-physics-project && cd ./my-physics-project && uv sync
```

Launch the browser workbench anytime with `lemmata view .`, or see [docs/reference.md](docs/reference.md) for [Acpira](https://github.com/hotic/acpira) + VS Code full setup, manual stdio MCP JSON, and `--domain superconducting-qubits`.

### Explore the transmon readout demo

Inspect the bundled superconducting-transmon investigation (19 claims, 4 studies, and 7 figures starting from `Q-01`) in [demos-and-benchmarks/transmon-readout/](demos-and-benchmarks/transmon-readout/README.md).

```bash
uv run lemmata view demos-and-benchmarks/transmon-readout/demo
```

You can also open `demos-and-benchmarks/transmon-readout/demo` directly in VS Code with no per-project `.venv`.

## Documentation and reference

| Document | Covers |
|---|---|
| [docs/reference.md](docs/reference.md) | Full 19-command CLI table, 9+1 MCP tools, Acpira vs standalone parity, workspace layout, customization, and repo map |
| [llms.txt](llms.txt) | Compact machine-readable index for coding agents and AI search |
| [docs/install-agent.md](docs/install-agent.md) | Non-interactive installation runbook for coding agents |
| [vscode-extension/README.md](vscode-extension/README.md) | VS Code extension views, shortcuts, settings, shared Python setup, and build steps |
| [docs/verification-review.md](docs/verification-review.md) | Verification receipts, `ClaimCrosscheck`, derived 1-hop staleness, and claim review semantics |
| [docs/research-loop.md](docs/research-loop.md) | Bounded terminal loops, wall-clock and cycle budgets, and Slurm admission rules |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System layers, storage contracts, verification flow, security controls, and [ADRs](docs/decisions/README.md) |
| [ROADMAP.md](ROADMAP.md) & [CHANGELOG.md](CHANGELOG.md) | Maturity gates, completed releases, and planned milestones |
| [demos-and-benchmarks/transmon-readout/README.md](demos-and-benchmarks/transmon-readout/README.md) | Completed superconducting-transmon readout demo workspace and fresh-run guide |
| [CONTRIBUTING.md](CONTRIBUTING.md) & [SECURITY.md](SECURITY.md) | Offline tests, CI checks, security boundaries, and [MIT license](LICENSE) |
