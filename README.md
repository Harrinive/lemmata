# Lemmata

[![CI](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml/badge.svg)](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/lemmata.svg)](https://pypi.org/project/lemmata/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Lemmata is a workbench for computational and theoretical physicists working with coding agents. It plugs into your existing VS Code setup and coding agent (Antigravity, Claude Code, Codex, Cursor, OpenCode, or [Acpira](https://github.com/hotic/acpira)) with no new IDE to adopt. Canonical project state lives as plain text in Git, optional integrations (Acpira, VS Code, Slurm, Zotero, LaTeX) are opt-in, and typed Python interfaces let you customize conventions, verification checks, and research loops for your subfield.

[How it works](#how-a-research-session-works) · [Workbench](#lemmata-workbench) · [Unattended loops](#unattended-research-loops) · [Quick start](#quick-start) · [Customize and extend](#customize-and-extend) · [CLI & MCP](#cli-reference)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-overview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-overview-light.png">
  <img alt="Overview of Lemmata's four core capabilities, showing the Knowledge Map linking assumptions and findings, math plots and code provenance, Compute & Data monitoring live local and Slurm sweeps with running, queued, and unconverged cells flagged by diagonal hatching and amber corner markers, and human-in-the-loop approval for Proposed Changes with one-click undo." src="docs/assets/hero-overview-light.png">
</picture>

## How a research session works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/workflow-overview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/workflow-overview-light.png">
  <img alt="Three-stage diagram of a Lemmata research session separating user workflow from under-the-hood automation, covering agent interaction, automatic physics guardrails and provenance safety, and inspection in Lemmata Workbench with Proposed Change review." src="docs/assets/workflow-overview-light.png">
</picture>

**What you work with**

- **Talk physics in your agent.** Ask questions, run local or Slurm sweeps, mention `@` claims, studies, or figures in Acpira, and quote claims, studies, or plots back into Antigravity, Claude Code, Codex, Cursor, OpenCode, or [Acpira](https://github.com/hotic/acpira).
- **Inspect and monitor visually in VS Code or a browser.** Track live local and Slurm sweeps, convergence flags, causal claims, KaTeX equations, in-panel HDF5, NPZ, CSV, and JSON arrays, pinned views, and on-demand custom Python or Marimo inspectors in **Lemmata Workbench**.
- **Accept reviewed results.** Agents refine their own working drafts directly, while accepted claims and your notes stay behind interactive **Proposed Changes** with one-click undo in **Changes**.

**Handled under the hood**

- **Physics guardrails.** Enforces unit and sign locks, recalls ruled-out regimes before spending compute, checks NaN/Inf, Hermiticity, and cutoff convergence, and grounds citations against arXiv, CrossRef, and optional Zotero.
- **Provenance and data safety.** Links claims and cross-linked figures to exact script lines and sweep parameters, guards `.h5` and `.npz` binaries from accidental deletion, and keeps readable notes in Git while local logs, undo history, and large binaries stay gitignored automatically.

`lemmata init` defaults to domain-neutral `general-physics` and supports opt-in subfield presets such as `--domain superconducting-qubits`.

## Lemmata Workbench

The VS Code extension ([vscode-extension/README.md](vscode-extension/README.md)) and `lemmata view` share one offline React interface with local KaTeX math rendering and shared elapsed-timestamp tracker heartbeats.

### Knowledge Map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code showing a 1D quartic anharmonic oscillator example in Meso zoom with editorial monograph serif typography, centered core diamond badges, sentence-case claim titles, forward-ordered causal topic sections, the Auto/Macro/Meso/Micro zoom dock, Working and Accepted badges, and the Claim Inspector with its Notes, Figures, and Provenance sections." src="docs/assets/knowledge-map-light.png">
</picture>

*Knowledge Map for a 1D quartic anharmonic oscillator (H = a†a + 1/2 + λx⁴). Selecting `C-04` illuminates its causal cone, renders KaTeX equations, and opens its `Notes`, spectrum plot, provenance, and directional `Connections` in the Claim Inspector.*

- **Editorial monograph cards and expanded view.** Micro cards automatically infer one of four focused slide layouts (Figure, Equation, Metric/Contrast, or Statement/Question) with serif titles, elevated high-contrast core cards (`◆ #N` badges), sentence-case declarative titles, automatic rendering of bare physics math, and zero mid-sentence truncation. Clicking a slide figure opens a floating side-by-side **Expanded Slide** pairing the full figure with un-dimmed title, punchline, `Notes`, and actions.
- **Auto-switching semantic zoom and readable links.** Smooth `Auto | Macro | Meso | Micro` semantic zoom with hysteresis moves from section summaries to individual slides, highlighting incoming and outgoing connected sections in Macro view. Topic sections sort in forward causal order with hairpin-free cross-section routing, single-edge tooltips read as plain directional sentences (`C-03 supports C-04`), the minimap stays off by default behind a `?` legend popover, and `Show archived (N)` toggles archived visibility.
- **Claim Inspector, Connections, and safe editing.** The Claim Inspector pairs `Notes`, figures, and provenance with a **Connections** section grouped into **Feeds into** and **Follows from** showing explicit directional links and optional short handoff notes. Cards and filters display `Working` (YAML `proposed`) and `Accepted` (YAML `verified`) labels with a 1-click `Accept` button, per-file `Reveal in Knowledge Map`, one-click `Changes` undo, live tracker heartbeats, and `Needs review` triage for Proposed Changes.

### Compute & Data

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute & Data in VS Code showing a 24-run 2D heatmap of ground-state energy E0 across quartic coupling lambda and Fock cutoff N_cut inside the Sweep tab, with cool converged cells, diagonal hatching and amber corner markers flagging unconverged low-cutoff runs, native VS Code chrome, serif study titles, contextual tabs, and default-closed split panes." src="docs/assets/compute-matrix-light.png">
</picture>

*Compute & Data for the 24-run anharmonic oscillator sweep (λ × N_cut) inside the `Sweep` tab (`2D Heatmap` mode alongside `1D Curve`). Diagonal hatching and amber corner markers flag the three unconverged N_cut = 10 points against a cool converged scale (crimson corner markers flag failed runs), while `Studies` and `Run Details` stay in default-closed docked split panes.*

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/compute-data-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/compute-data-light.png">
  <img alt="Lemmata Data tab in VS Code slicing a 1D complex128 wavefunction array from wavefunctions.npz alongside anharmonic_sweep.h5, showing the Datasets drawer trigger, Open File action, 1D overlay selector, Linear Y and Log Y scale toggle, Pin to Overview, and magnitude, phase, real, and imaginary projection controls." src="docs/assets/compute-data-light.png">
</picture>

*`Data` tab inspecting a `complex128` wavefunction array in `wavefunctions.npz` next to `anharmonic_sweep.h5`. Switch between `|z|`, `Phase`, `Re`, and `Im` projections, compare curves with `+ OVERLAY`, toggle `Linear Y` or `Log Y`, pin views directly to `Overview`, transpose 2D arrays with `Swap X/Y`, or open `.h5` files in H5Web.*

- **Live sweep and cluster monitor.** Track local scripts (`lemmata track`) and Slurm jobs with live progress, run status, and automatic convergence health across parameter sweeps. Diagonal hatching with amber corner markers flags unconverged regimes and crimson corner markers flag failed runs inside `Sweep` (`1D Curve` / `2D Heatmap` with inline axis swap, linear/log scaling, and `Pin to Overview`), while `Studies`, `Datasets`, and `Run Details` stay in default-closed docked resizable split panes (with overlay fallback below 900 px). Live Slurm status appears when configured and hides when idle.
- **Contextual study tabs and provenance cross-linking.** Studies open in native VS Code chrome with serif titles onto 2 to 4 contextual tabs (`Overview`, `Data`, conditional `Runs` hidden on healthy single-run studies, and conditional `Sweep` for sweeps with three or more runs). Figures cross-link back to the parent `.h5` study that produced them so plots and numerical data stay together in `Overview`, fixed-parameter chips (`+N more`, `+N numerical`) and single-run health badges open compact inline popovers, and each study or figure provides a plain-physics `Quote` button.
- **Integrated array drill-down (`Data` tab).** Inspect the `.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`, and `.json` outputs attached to any run without switching tools, with automatic ranking of 2D and 3D physical observables ahead of convergence diagnostics, Tufte-style 1D charts (`+ OVERLAY`, `Linear Y` / `Log Y`), `Swap X/Y` transpose on 2D slices, native `complex128` projections (`|z|`, `Phase`, `Re`, `Im`), direct `Pin to Overview`, and `Open in H5Web` (plus loopback `lemmata h5serve` for large or remote HDF5 files).
- **Pinned views and custom inspectors.** Pin reusable curves, heatmaps, and tables from the workbench UI into `lemmata/views/` (rendered under `Pinned Views` in `Overview` alongside `studies/views/` without requiring agents to author YAML specs). AST-discovered `inspectors/*.py` scripts appear under `Custom Inspectors` and run in a bounded subprocess only on click (`Run Script`), alongside Marimo launch cards in `Overview`.

## Unattended research loops

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/frontier-loop-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/frontier-loop-light.png">
  <img alt="Four-stage diagram of Lemmata bounded unattended loops showing Knowledge Map statuses feeding zero-token lemmata frontier ranking, bounded lemmata step or run workers under explicit goals and caps, and a fresh read-only file check." src="docs/assets/frontier-loop-light.png">
</picture>

Interactive chat in [Acpira](https://github.com/hotic/acpira) runs work directly inside your session without spawning nested agents. When you want Claude Code or Codex to work through outdated checks or open questions from a terminal or server, use the bounded loop commands with task-selected `--max-wall-seconds` and `--cycle-timeout-seconds` budgets (neither duration has a universal default; see [docs/research-loop.md](docs/research-loop.md)):

```bash
lemmata frontier -w .
lemmata step -w . --dry-run
lemmata run -w . --mode autonomous --intent verify_lens --max-cycles 5 --cycle-timeout-seconds 300 --max-wall-seconds 1800
```

Before any numeric claim is marked Accepted (`status: verified`), a fresh read-only verifier inspects only the claim, conventions, and files on disk, never the worker's chat transcript.

## Acpira + VS Code vs standalone MCP

| Capability | [Acpira](https://github.com/hotic/acpira) + VS Code (recommended) | Standalone MCP (Antigravity, Claude Code, Codex, Cursor, OpenCode) |
|---|---|---|
| 9+1 `lemmata-mcp` tools (9 local + conditional `cluster_jobs`) and full CLI | Included | Included |
| Full Lemmata Workbench (VS Code extension or `lemmata view`) | Included | Included |
| Automatic hooks (`lemmata/BACKTRACKS.md`, binary guard, `NaN` and convention checks) | Automatic via `plugins/lemmata/run_hook.py` (`beforeEdit`, `afterTurn`) and plugin runtime | Wire `lemmata hook` commands manually or call `lemmata-mcp` tools |
| Background Knowledge Curator and automatic Slurm plot pull-back | Automatic after turns and 2-minute poll | On demand via MCP or `lemmata step` / `run` |
| Structured `@` mentions (`claims`, `studies`, `figures`) and active-session quote attachments | Live `@` autocomplete and composer attachment routing to active workspace sessions | Clipboard quote or prompt copy |
| Acpira plugin helpers | 3 adaptive statusbar launchers (`VS Code`, `Knowledge Map`, `Compute & Data`), 2 compact 320 px sidebar tabs (`Compute`, `Knowledge`) with grouped hairline lists and inline progress tracks, and 2 slash commands (`/verify-physics`, `/study-summary`) | Not loaded |

## Quick start

Requires **Python 3.11+**, [`uv`](https://docs.astral.sh/uv/) or `pip`, and **Git**.

### Ask your coding agent to install Lemmata

Paste this prompt into Antigravity, Claude Code, Cursor, Codex, or OpenCode:

> Read `https://raw.githubusercontent.com/Harrinive/lemmata/main/docs/install-agent.md` and install Lemmata for my machine and current agent app.

The agent installs `lemmata` and `lemmata-mcp` from PyPI, wires MCP into your app with `lemmata mcp-install --client auto`, installs the prebuilt VS Code extension when VS Code is present, verifies the setup with `lemmata doctor --json`, and lists the 1 to 2 remaining clicks (reloading your session and confirming any workspace trust or plugin prompt). See [docs/install-agent.md](docs/install-agent.md) for the full runbook.

### View an existing project in VS Code

Install Lemmata once for your user account on the machine where VS Code runs the extension:

```sh
uv tool install lemmata
lemmata install-vscode-extension
```

The extension installer registers one shared per-user Python environment (`~/.local/share/lemmata/vscode-python`). Open any folder containing `lemmata/config.yaml` and select **Knowledge Map** or **Compute & Data** in the status bar. Viewing saved results requires no per-project `.venv` or `uv sync`. Use each project's own environment when running its research scripts.

If you set `lemmata.pythonPath`, VS Code tries that interpreter first. Clear the setting to return to the shared installation.

### Explore a completed physics example

This repository ships a completed superconducting-transmon readout investigation and curated reference benchmark in [demos-and-benchmarks/transmon-readout/](demos-and-benchmarks/transmon-readout/README.md) (19 claims, 4 studies, and 7 figures starting from `Q-01`). Open `demos-and-benchmarks/transmon-readout/demo` directly in VS Code or launch it in your browser:

```bash
uv run lemmata view demos-and-benchmarks/transmon-readout/demo
```

### Path A. Full setup ([Acpira](https://github.com/hotic/acpira) + VS Code)

```bash
# 1. Install CLI and MCP server from PyPI
uv tool install lemmata

# 2. Install VS Code extension, companion extensions, tools, and Acpira plugin
lemmata setup --role laptop --profile full --client auto

# 3. Install Acpira Desktop v2.2.4 if not already installed:
#    Apple Silicon macOS: git clone https://github.com/Harrinive/lemmata.git && bash lemmata/scripts/install_mac.sh
#    Intel macOS / Linux: https://github.com/hotic/acpira/releases

# 4. Create a physics workspace (add `--domain superconducting-qubits` or `--with-hpc` if needed)
lemmata init ./my-physics-project && cd ./my-physics-project && uv sync
```

### Path B. Use with your existing coding agent (Antigravity, Claude Code, Codex, Cursor, OpenCode)

```bash
uv tool install lemmata
lemmata mcp-install --client auto          # or --client claude|antigravity|cursor|codex|opencode
lemmata install-vscode-extension           # optional: installs the prebuilt VS Code extension
lemmata init ./my-physics-project && cd ./my-physics-project && uv sync
lemmata view .                             # browser Lemmata Workbench fallback (no VS Code required)
```

Or configure `lemmata-mcp` manually in any stdio MCP client:

```json
{
  "mcpServers": {
    "lemmata": {
      "command": "lemmata-mcp",
      "env": {
        "LEMMATA_PROJECT_ROOT": "/path/to/my-physics-project"
      }
    }
  }
}
```

When ready to draft a paper, add opt-in Calkit and LaTeX files (`calkit.yaml`, `paper/main.tex`, `paper/figs/`) with `lemmata publish init .`.

## Workspace layout and verification receipts

`lemmata init` separates Git-tracked project state from gitignored machine-local state across two top-level directories. It never creates or modifies user-owned `AGENTS.md`, `.agents/hooks.json`, or a vendored `hooks/` folder.

- **Tracked project state (`lemmata/`).** Stores `lemmata/config.yaml`, `lemmata/conventions.yaml`, `lemmata/BACKTRACKS.md`, `lemmata/runs.jsonl`, `lemmata/figures.jsonl`, `lemmata/claims/*.md`, `lemmata/lenses/*.yaml`, `lemmata/receipts/*.json`, `lemmata/views/*.yaml`, and `lemmata/contracts/`.
- **Gitignored local state (`.lemmata/`).** Stores rebuildable databases and disposable runtime files, including `runs.sqlite`, `kg.sqlite`, `events.jsonl`, `change_history.json`, `kg_curator_state.json`, `proposals/`, `receipts/`, `progress/`, `run-metrics/`, `run-stdout/`, `thumbs/`, `trash/`, advisory locks, and activity or session files.
- **Verification receipt lifecycle.** `verify_physics` writes every check attempt, passing or failing, to gitignored `.lemmata/receipts/`. Attaching a passing, tamper-valid receipt to a claim promotes a copy into tracked `lemmata/receipts/`. `load_workspace_receipts()` reads both directories so newer local failures still block older tracked passes while fresh Git clones retain claim verification evidence.
- **Packaged hooks and run tracking.** Safety hooks run from packaged `lemmata_core.hooks` modules via `lemmata hook` or, in Acpira, via `plugins/lemmata/run_hook.py` (`beforeEdit` and `afterTurn`). Local simulation scripts stream live progress and capture artifacts through `lemmata track` (`lemmata_runs.track_run`).

## Customize and extend

Lemmata is built to be adapted to your subfield and research tooling without forking an IDE.

- **Per-project rules in plain text.** Edit `lemmata/conventions.yaml` (units, signs, and custom convention assertions), `lemmata/BACKTRACKS.md` (ruled-out regimes), and `lemmata/config.yaml` directly inside your physics repository. Your own `AGENTS.md` and `.agents/hooks.json` stay under your control.
- **Pinned views and custom inspectors.** Pin study-specific curves, heatmaps, reference lines, and tables from the workbench UI into tracked `lemmata/views/` (or place declarative view files in `lemmata/views/` or `studies/views/`). Agents do not author YAML view specs. For specialized diagnostics such as Floquet branch tracking or tomography, place Python scripts defining `inspect(ctx)` or Marimo notebooks under `inspectors/`; Lemmata discovers metadata via AST parsing and runs code only when you click **Run Script** under **Custom Inspectors**.
- **Subfield presets and custom verifiers.** `lemmata init` defaults to `general-physics` and ships `--domain superconducting-qubits` as a reference preset. Add new presets in `packages/lemmata-core/src/lemmata_core/conventions.py` and domain-specific checks in `packages/lemmata-verify/`.
- **Swappable backends.** Core boundaries (`KnowledgeGraphAdapter`, `SimulationStoreAdapter`, `HpcRunnerAdapter`, `VerificationGateAdapter`, `CleanupOracleAdapter`, `LiteratureAdapter`) are defined as typed Python `Protocol` classes in `packages/lemmata-core/src/lemmata_core/protocols.py`. See [ARCHITECTURE.md](ARCHITECTURE.md) for how the eight workspace packages separate storage, verification, HPC, and UI layers.
- **Test your changes offline.** Run `uv run pytest` and `uv run pytest evals/test_offline_harness.py` with no API keys, network access, or cluster credentials to verify custom hooks, verifiers, and UI changes. See [CONTRIBUTING.md](CONTRIBUTING.md) and [evals/README.md](evals/README.md).

<details>
<summary><strong>Example plain-text files tracked in Git</strong></summary>

```yaml
# lemmata/conventions.yaml
schema_version: 1
hbar: "1"
energy_unit: eV
time_unit: s
fourier_sign: "exp(-i*omega*t)"
```

```markdown
---
id: C-04
title: Spectrum bends sublinearly above $\lambda = 0.2$
kind: numeric
status: verified
priority: core
cluster: Spectrum & Convergence
artifacts:
  - file: scripts/solve_anharmonic.py
    line_start: 11
    line_end: 26
    role: script
  - file: runs/anharmonic_spectrum.png
    role: figure
---
Exact diagonalization ($N_{\mathrm{cut}} = 80$) gives $E_0(0.5) = 0.696176$ and
$\Delta E_{01}(0.5) = 1.628231$, diverging by $25.7\%$ from first-order perturbation theory.
```

</details>

<details>
<summary><strong>Local development, multi-machine setup, and regenerating figures</strong></summary>

Clone for local development:

```bash
git clone https://github.com/Harrinive/lemmata.git
cd lemmata
uv sync --group dev
uv run lemmata status
```

Machine setup driven by `stack.yaml` or headless Linux server bootstrap via `~/.ssh/config`:

```bash
uv run lemmata setup --role laptop --dry-run
uv run lemmata setup --role laptop
bash scripts/bootstrap_remote_server.sh <ssh-host-alias>
```

Regenerate all twelve dark and light screenshots and figures under `docs/assets/`:

```bash
uv run --with matplotlib python scripts/capture_doc_screenshots.py
```

</details>

## CLI reference

| Command | Purpose |
|---|---|
| `lemmata init <dir>` | Create a physics project (`pyproject.toml`, `.gitignore`, `lemmata/`, `.lemmata/`, `runs/`, `notebooks/`) without creating or modifying `AGENTS.md`, `.agents/hooks.json`, or `hooks/` |
| `lemmata track [--study name] [--claim ID] -- <cmd>` | Wrap a local simulation script with live progress in `.lemmata/progress/`, artifact discovery, `METRICS_JSON:` capture, and `RunCard` logging |
| `lemmata hook <subcmd>` | Run packaged stdlib safety hooks (`before-prompt`, `before-edit`, `after-turn`, `guard-binaries`, `check-conventions`) |
| `lemmata publish init [dir]` | Add opt-in `calkit.yaml`, `paper/main.tex`, and `paper/figs/` |
| `lemmata kg recover [--inspect]` | Inspect or resume an interrupted prepared claim batch in the workspace |
| `lemmata doctor [--project dir]` | Inspect Python, tools, MCP executables, plugins, optional Zotero DB (`LEMMATA_ZOTERO_DB`), local workspace state, and SSH aliases |
| `lemmata status` | Combine local health checks with cached Upstream Repo Radar alerts |
| `lemmata view [dir]` | Launch the loopback browser Lemmata Workbench (`--tab knowledge\|compute`, `--port 8765`) |
| `lemmata frontier [-w dir]` | List outdated checks and open questions from canonical knowledge files |
| `lemmata step [-w dir]` | Run one scoped research cycle from the frontier with task-selected `--cycle-timeout-seconds` and `--max-wall-seconds` (`--intent`, `--lens`, `--target`, `--dry-run`) |
| `lemmata run [-w dir]` | Run bounded research cycles with task-selected `--cycle-timeout-seconds` and `--max-wall-seconds` (`--mode step\|supervised\|autonomous`, `--intent`, `--max-cycles`) |
| `lemmata logs` | Inspect `runtime`, `mcp`, `guard`, and `curator` JSONL traces alongside optional Acpira diagnostics (`--acpira`, `--since`) |
| `lemmata gc <subcmd>` | Reference-aware cleanup (`plan`, `apply`, `restore`, `list-trash`, `check-worktree`, `purge-expired`) |
| `lemmata h5serve <dir>` | Launch the loopback `h5grove` HTTP slice server for large or remote HDF5 files |
| `lemmata install-plugins` | Copy (zero-symlink) `plugins/lemmata/` into `~/.acpira/plugins/` |
| `lemmata install-vscode-extension` | Install the VS Code extension and register the shared per-user Python environment for viewing projects |
| `lemmata mcp-install` | Auto-register `lemmata-mcp` in Antigravity, Claude Code, Cursor, Codex, OpenCode, or Acpira |
| `lemmata setup` / `lemmata update` | Declarative machine setup and update driven by `stack.yaml` (`--role auto\|laptop\|server`, `--profile core\|vscode\|acpira\|full`, `--client auto`, `--dry-run`, `--json`) |
| `lemmata upstream <subcmd>` | Inspect tracked upstream repositories (`list`, `check`, `dashboard`, `swap-plan`, `sync-audit`) |

## MCP server tools

`lemmata-mcp` serves 9 local tools over stdio and conditionally registers `cluster_jobs` when a Slurm cluster is configured (9+1 total).

| Group | Tools |
|---|---|
| **Verification, citations, and cleanup** | `verify_physics`, `ground_citation`, `safe_cleanup` |
| **Studies and compute** | `log_study_run`, `inspect_studies`, `cluster_jobs` (auto-gated on cluster config) |
| **Knowledge Map** | `record_claims`, `survey_research_corpus`, `query_knowledge`, `propose_knowledge_refactor` |

See [docs/verification-review.md](docs/verification-review.md) for linking a study to a claim, checking sampled ranges, recovering interrupted claim batches with `lemmata kg recover`, and replacing an earlier result.

<details>
<summary><strong>Repository layout (8 packages)</strong></summary>

```text
├── pyproject.toml              # Unified `lemmata` distribution and uv workspace config
├── stack.yaml                  # Declarative machine setup manifest (`lemmata setup` / `lemmata status`)
├── packages/
│   ├── lemmata-core/           # Shared Pydantic schemas, conventions lock, packaged hooks, write guards, and telemetry
│   ├── lemmata-kg/             # Knowledge Map engine, curator, organizer, frontier, and research loop
│   ├── lemmata-runs/           # Run Cards store, live run tracker, code hashing, and complex128 HDF5, NPZ, NPY, CSV, and JSON data slicer
│   ├── lemmata-verify/         # Verification gate, physics invariants, and Zotero/arXiv/CrossRef grounding
│   ├── lemmata-gc/             # Reference-aware cleanup, binary guard, and 14-day soft trash
│   ├── lemmata-hpc/            # Slurm/SSH bridge, sbatch linter, circuit breaker, and selective pull
│   ├── lemmata-upstream/       # Upstream Repo Radar CLI and swap planner
│   └── lemmata-cli/            # Unified `lemmata` CLI, `lemmata-mcp`, `WorkbenchService`, and `lemmata view`
├── vscode-extension/           # VS Code Lemmata Workbench (`lemmata.lemmata`)
├── plugins/lemmata/            # Unified Acpira schema-1 plugin and `run_hook.py` hook dispatcher
├── templates/                  # Project starter templates (`config.yaml`, `conventions.yaml`, `BACKTRACKS.md`, LaTeX, Marimo)
├── scripts/                    # Installers, bundle builder, `h5grove`, doc screenshot generator, release gate
├── upstream/                   # Upstream Repo Radar registry, health dashboard, and swap playbooks
├── demos-and-benchmarks/       # Completed research examples and their evaluation materials
├── docs/assets/                # Dark and light VS Code screenshots and demonstrative figures
├── docs/decisions/             # Append-only Architecture Decision Records (ADRs 0001 through 0007)
├── docs/canons/                # Immutable UI/UX, backend workflow, and Knowledge Map evaluation canons
├── docs/study/                 # Historical 117-repository architecture study archive
├── evals/                      # Offline and live UI and agent evaluation suite
└── tests/                      # Offline pytest unit and integration suite
```

</details>

## Documentation and policies

- [docs/install-agent.md](docs/install-agent.md). Non-interactive installation runbook for coding agents (Antigravity, Claude Code, Cursor, Codex, OpenCode).
- [ARCHITECTURE.md](ARCHITECTURE.md). System design, layer boundaries, closed-loop verification, deployment topology, and security controls.
- [docs/decisions/README.md](docs/decisions/README.md). Append-only Architecture Decision Records (`0001` claim ontology, `0002` storage and claim ownership, `0003` three-tier data inspection, `0004` Knowledge Map slide model and semantic zoom, `0005` Compute & Data unified UI and Acpira launchers, `0006` consolidated `lemmata/` layout, split receipts, and CLI hooks, `0007` host-native VS Code editorial monograph and Pure Acpira Sans sidebar UI).
- [docs/research-loop.md](docs/research-loop.md) and [docs/verification-review.md](docs/verification-review.md). Terminal loop duration budgets, cluster admission rules, numerical verification receipts, and claim review semantics.
- [vscode-extension/README.md](vscode-extension/README.md). VS Code extension commands, shortcuts, settings, shared Python setup, and build steps.
- [ROADMAP.md](ROADMAP.md). Four-gate maturity matrix, validation scope, and planned milestones.
- [CHANGELOG.md](CHANGELOG.md). Release history and unreleased changes on `main`.
- [CONTRIBUTING.md](CONTRIBUTING.md). Development setup, CI verification commands, and contribution guidelines.
- [Transmon readout demo and benchmark](demos-and-benchmarks/transmon-readout/README.md). Explore the completed Trial 8 workspace, compare it with the curated reference solution, or score a fresh run.
- [evals/README.md](evals/README.md). Offline evaluations, Playwright accessibility checks, and live benchmark runners.
- [SECURITY.md](SECURITY.md). Supported versions, security boundaries, and private vulnerability reporting.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [LICENSE](LICENSE), and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). Community standards, MIT license, and third-party notices.
