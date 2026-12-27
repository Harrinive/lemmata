# Lemmata

[![CI](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml/badge.svg)](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/lemmata.svg)](https://pypi.org/project/lemmata/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Lemmata is a research workbench for computational and theoretical physicists working with coding agents. It plugs into your existing VS Code setup and coding agent (Antigravity, Claude Code, Codex, Cursor, OpenCode, or [Acpira](https://github.com/hotic/acpira)) with no new IDE to switch to. Every piece is plain text in Git, optional integrations (Acpira, VS Code, Slurm, Zotero, LaTeX) are opt-in, and clean Python interfaces let you customize conventions, verification checks, and research loops for your own subfield.

[How it works](#how-a-research-session-works) · [Visual workbench](#visual-workbench) · [Unattended loops](#unattended-research-loops) · [Quick start](#quick-start) · [Customize and extend](#customize-and-extend) · [CLI & MCP](#cli-reference)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-overview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-overview-light.png">
  <img alt="Overview of Lemmata's four core capabilities: Causal Claim Map linking assumptions and findings, Math Plots and Code provenance, nD Sweeps, Data and Views highlighting unconverged regimes in amber, and Human-in-the-Loop approval with one-click undo." src="docs/assets/hero-overview-light.png">
</picture>

## How a research session works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/workflow-overview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/workflow-overview-light.png">
  <img alt="Three-stage diagram of a Lemmata research session separating user workflow from under-the-hood automation: ask and steer in your coding agent, automatic physics guardrails and provenance safety under the hood, and visual inspection with Knowledge PR ownership." src="docs/assets/workflow-overview-light.png">
</picture>

**What you work with**

- **Talk physics in your agent.** Ask questions, run local or Slurm sweeps, and quote claims or plots back into Antigravity, Claude Code, Codex, Cursor, OpenCode, or [Acpira](https://github.com/hotic/acpira).
- **Inspect visually in VS Code or a browser.** Review causal claims, KaTeX equations, nD sweep curves and heatmaps, in-panel HDF5, NPZ, CSV, and JSON arrays, and custom Python or YAML views in the Visual Workbench.
- **Approve verified results.** Agents update their own drafts directly, while verified claims and your notes wait behind interactive Knowledge PRs with one-click undo.

**Handled under the hood**

- **Physics guardrails.** Enforces unit and sign locks, recalls ruled-out regimes before spending compute, checks NaN/Inf, Hermiticity, and cutoff convergence, and grounds citations against arXiv, CrossRef, and optional Zotero.
- **Provenance and data safety.** Links claims to exact script lines and sweep parameters, guards `.h5` and `.npz` binaries from accidental deletion, and keeps readable notes in Git while local logs, undo history, and large binaries stay gitignored automatically.

`lemmata init` defaults to domain-neutral `general-physics` and supports opt-in subfield presets such as `--domain superconducting-qubits`.

## Visual workbench

The VS Code extension ([vscode-extension/README.md](vscode-extension/README.md)) and `lemmata view` share one offline React interface with local KaTeX math rendering.

### Knowledge map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code showing a 1D quartic anharmonic oscillator example with two topic sections, focus-cone causal edges, rendered KaTeX equations, and a Side Inspector plot." src="docs/assets/knowledge-map-light.png">
</picture>

*Knowledge Map for a 1D quartic anharmonic oscillator (H = a†a + 1/2 + λx⁴). Selecting `C-04` illuminates its causal cone, renders KaTeX equations, and opens its spectrum plot in the Side Inspector.*

- **Zoomable causal map.** Collapsible topic sections with Macro, Meso, and Micro zoom, color-coded causal links (Dependency, Supports, Refutes, Supersedes) with hover/click cursor tooltips, and focus-cone highlighting.
- **Math and plot inspector.** Single-click Side Inspector with KaTeX equations, full-DPI figures, soft references, and source line links.
- **Safe editing.** Compact inline chat quotes, per-file `Reveal in Knowledge Map`, one-click `Changes` undo, and Knowledge PR review.

### Compute and data workbench

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute and Data Workbench in VS Code showing a 24-run 2D heatmap of ground-state energy E0 across quartic coupling lambda and Fock cutoff N_cut, with cool converged cells, amber borders marking unconverged low-cutoff runs, axis pickers, and seven inspection tabs." src="docs/assets/compute-matrix-light.png">
</picture>

*Compute and Data Workbench for the 24-run anharmonic oscillator sweep (λ × N_cut). Amber borders flag the three unconverged N_cut = 10 points against a cool converged scale, while fixed constants (ħ = 1, ω = 1) stay pinned above the seven inspection tabs.*

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/compute-data-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/compute-data-light.png">
  <img alt="Lemmata in-panel Data browser in VS Code slicing a complex128 wavefunction array from wavefunctions.npz alongside anharmonic_sweep.h5, with magnitude, phase, real, and imaginary projection controls." src="docs/assets/compute-data-light.png">
</picture>

*In-panel Data browser inspecting a `complex128` wavefunction array in `wavefunctions.npz` next to `anharmonic_sweep.h5`. Switch between `|z|`, `Phase`, `Re`, and `Im` projections or slice arrays directly without leaving the workbench.*

- **General nD sweeps and comparison.** Plot interactive 1D, scatter, categorical, and log-scale curves in **Explore**. Slice higher-dimensional sweeps with explicit axis pinning in **2D Heatmap** and **Slicer / Stepper**, click any point for its **Run Inspector** tolerance scorecard, and compare studies on matched coordinates in **Compare & Diff**.
- **In-panel scientific data browser.** Slice `.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`, and `.json` files in **Data** with native `complex128` projections (`|z|`, `Phase`, `Re`, `Im`). Deduplicated `H5Web` links and loopback `h5grove` remain one click away for large or remote HDF5 files.
- **Declarative views and on-demand inspectors.** Save reusable `.lemmata/views/*.yaml` view specs from **Explore** or MCP. Detect Marimo notebooks with local launch commands, and run AST-discovered `inspectors/*.py` scripts in a bounded subprocess only when you click **Run Inspector**.
- **Cluster pulse.** Live Slurm status appears when configured and hides when idle.

## Unattended research loops

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/frontier-loop-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/frontier-loop-light.png">
  <img alt="Four-stage diagram of Lemmata bounded unattended loops: Knowledge Map statuses feed zero-token lemmata frontier ranking, bounded lemmata step or run workers under explicit goals and caps, and a fresh read-only file check." src="docs/assets/frontier-loop-light.png">
</picture>

Interactive chat in [Acpira](https://github.com/hotic/acpira) runs work directly inside your session without spawning nested agents. When you want Claude Code or Codex to work through outdated checks or open questions from a terminal or server, use the bounded loop commands:

```bash
lemmata frontier -w .
lemmata step -w . --dry-run
lemmata run -w . --mode autonomous --intent verify_lens --max-cycles 5 --max-wall-seconds 1800
```

Before any result is marked verified, a fresh read-only check inspects only the claim, conventions, and files on disk, never the first agent's chat.

## Acpira + VS Code vs standalone MCP

| Capability | [Acpira](https://github.com/hotic/acpira) + VS Code (recommended) | Standalone MCP (Claude Code, Codex, Cursor, OpenCode) |
|---|---|---|
| 13+1 `lemmata-mcp` tools and full CLI (`init`, `view`, `frontier`, `step`, `run`, `gc`, `logs`) | Included | Included |
| Full Visual Workbench (VS Code extension or `lemmata view`) | Included | Included |
| Automatic hooks (`BACKTRACKS.md`, binary guard, `NaN` and convention checks) | Automatic via `.agents/hooks.json` | Manual hook wiring or voluntary MCP calls |
| Background Knowledge Curator and automatic Slurm plot pull-back | Automatic after turns and 2-minute poll | On demand via MCP or `lemmata step` / `run` |
| Knowledge Map Quote, Verify, and Focus actions | Live chat injection, silent context, session focus | Copies formatted quote or prompt to clipboard |
| Acpira plugin helpers (status launchers, `/verify-physics`, `/study-summary`) | Included via `plugins/lemmata/` | Not loaded |

## Quick start

Requires **Python 3.11+**, [`uv`](https://docs.astral.sh/uv/) or `pip`, and **Git**.

### Ask your coding agent to install Lemmata

Paste this prompt into Antigravity, Claude Code, Cursor, Codex, or OpenCode:

> Read `https://raw.githubusercontent.com/Harrinive/lemmata/main/docs/install-agent.md` and install Lemmata for my machine and current agent app.

The agent installs `lemmata` and `lemmata-mcp` from PyPI, wires MCP into your app with `lemmata mcp-install --client auto`, installs the prebuilt VS Code extension when VS Code is present, verifies the setup with `lemmata doctor --json`, and lists the 1 to 2 remaining clicks (reloading your session and confirming any workspace trust or plugin prompt). See [docs/install-agent.md](docs/install-agent.md) for the runbook.

### View an existing project in VS Code

Install Lemmata once for your user account on the machine where VS Code runs the extension.

```sh
uv tool install lemmata
lemmata install-vscode-extension
```

Open the folder containing `lemmata.yaml`. Select **Knowledge Map** or **Compute Matrix** in the status bar. Viewing saved results needs no project `.venv` or `uv sync`. Use the project's own environment when running its research scripts.

If you set `lemmata.pythonPath`, VS Code tries that interpreter first. Clear the setting to use the shared installation.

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
lemmata view .                             # browser Visual Workbench fallback (no VS Code required)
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

## Customize and extend

Lemmata is built to be adapted to your own subfield and research tooling without forking an IDE.

- **Per-project rules in plain text.** Edit `conventions.yaml` (units, signs, custom convention assertions), `knowledge/BACKTRACKS.md` (ruled-out regimes), `AGENTS.md` (agent instructions), and `hooks/` (pre-edit and post-run checks) directly inside your physics repository.
- **Custom data views and inspectors.** Add declarative YAML or JSON views under `.lemmata/views/` or `studies/views/` to define study-specific curves, heatmaps, reference lines, and tables. For specialized diagnostics such as Floquet branch tracking or tomography, place Python scripts defining `inspect(ctx)` or Marimo notebooks under `inspectors/`; Lemmata discovers metadata via AST parsing and runs code only when you click **Run Inspector**.
- **Subfield presets and custom verifiers.** `lemmata init` defaults to `general-physics` and ships `--domain superconducting-qubits` as a reference preset. Add new presets in `packages/lemmata-core/src/lemmata_core/conventions.py` and domain-specific checks in `packages/lemmata-verify/`.
- **Swappable backends.** Core boundaries (`KnowledgeGraphAdapter`, `SimulationStoreAdapter`, `HpcRunnerAdapter`, `VerificationGateAdapter`, `CleanupOracleAdapter`, `LiteratureAdapter`) are defined as typed Python `Protocol` classes in `packages/lemmata-core/src/lemmata_core/protocols.py`. See [ARCHITECTURE.md](ARCHITECTURE.md) for how the eight workspace packages separate storage, verification, HPC, and UI layers.
- **Test your changes offline.** Run `uv run pytest` and `uv run pytest evals/test_offline_harness.py` with no API keys, network access, or cluster credentials to verify custom hooks, verifiers, and UI changes. See [CONTRIBUTING.md](CONTRIBUTING.md) and [evals/README.md](evals/README.md).

<details>
<summary><strong>Example plain-text files tracked in Git</strong></summary>

```yaml
# conventions.yaml
schema_version: 1
hbar: "1"
energy_unit: eV
time_unit: s
fourier_sign: "exp(-i*omega*t)"
```

```markdown
---
id: C-04
title: Spectrum Bends Sublinearly Above $\lambda = 0.2$
kind: numeric
status: verified
priority: core
spine_order: 3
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
| `lemmata init <dir>` | Create a physics project (`pyproject.toml`, `lemmata.yaml`, `conventions.yaml`, `AGENTS.md`, `knowledge/`, `hooks/`, `notebooks/`) |
| `lemmata publish init [dir]` | Add opt-in `calkit.yaml`, `paper/main.tex`, and `paper/figs/` |
| `lemmata doctor [--project dir]` | Inspect Python, tools, MCP executables, plugins, optional Zotero DB (`LEMMATA_ZOTERO_DB`), local workspace state, and SSH aliases |
| `lemmata status` | Combine local health checks with cached Upstream Repo Radar alerts |
| `lemmata view [dir]` | Launch the loopback browser Visual Workbench (`--tab knowledge\|compute`, `--port 8765`) |
| `lemmata frontier [-w dir]` | List outdated checks and open questions from canonical knowledge files |
| `lemmata step [-w dir]` | Run one scoped research cycle from the frontier (`--intent`, `--lens`, `--target`, `--dry-run`) |
| `lemmata run [-w dir]` | Run bounded research cycles (`--mode step\|supervised\|autonomous`, `--intent`, `--max-cycles`, `--max-wall-seconds`) |
| `lemmata logs` | Inspect `runtime`, `mcp`, `guard`, and `curator` JSONL traces alongside optional Acpira diagnostics (`--acpira`, `--since`) |
| `lemmata gc <subcmd>` | Reference-aware cleanup (`plan`, `apply`, `restore`, `list-trash`, `check-worktree`, `purge-expired`) |
| `lemmata h5serve <dir>` | Launch the loopback `h5grove` HTTP slice server for large or remote HDF5 files |
| `lemmata install-plugins` | Copy (zero-symlink) `plugins/lemmata/` into `~/.acpira/plugins/` |
| `lemmata install-vscode-extension` | Install the VS Code extension and register the shared Python environment for viewing projects |
| `lemmata mcp-install` | Auto-register `lemmata-mcp` in Antigravity, Claude Code, Cursor, Codex, OpenCode, or Acpira |
| `lemmata setup` / `lemmata update` | Declarative machine setup and update driven by `stack.yaml` (`--role auto\|laptop\|server`, `--profile core\|vscode\|acpira\|full`, `--client auto`, `--dry-run`, `--json`) |
| `lemmata upstream <subcmd>` | Inspect tracked upstream repositories (`list`, `check`, `dashboard`, `swap-plan`, `sync-audit`) |

## MCP server tools

`lemmata-mcp` serves 9 local tools over stdio and registers `cluster_jobs` when a Slurm cluster is configured.

| Group | Tools |
|---|---|
| **Verification, citations, and cleanup** | `verify_physics`, `ground_citation`, `safe_cleanup` |
| **Studies and compute** | `log_study_run`, `inspect_studies`, `cluster_jobs` (auto-gated on cluster config) |
| **Knowledge graph** | `record_claims`, `survey_research_corpus`, `query_knowledge`, `propose_knowledge_refactor` |

See [numerical checks and claim review](docs/verification-review.md) for linking a study to a claim, checking sampled ranges and replacing an earlier result.

<details>
<summary><strong>Repository layout (8 packages)</strong></summary>

```text
├── pyproject.toml              # Unified `lemmata` distribution and uv workspace config
├── stack.yaml                  # Declarative machine setup manifest (`lemmata setup` / `lemmata status`)
├── packages/
│   ├── lemmata-core/           # Shared Pydantic schemas, conventions lock, write guards, and telemetry
│   ├── lemmata-kg/             # Living knowledge graph, curator, organizer, frontier, and research loop
│   ├── lemmata-runs/           # Run Cards store, code hashing, and complex128 HDF5, NPZ, NPY, CSV, and JSON browser
│   ├── lemmata-verify/         # Verification gate, physics invariants, and Zotero/arXiv/CrossRef grounding
│   ├── lemmata-gc/             # Reference-aware cleanup, binary guard, and 14-day soft trash
│   ├── lemmata-hpc/            # Slurm/SSH bridge, sbatch linter, circuit breaker, and selective pull
│   ├── lemmata-upstream/       # Upstream Repo Radar CLI and swap planner
│   └── lemmata-cli/            # Unified `lemmata` CLI, `lemmata-mcp`, `WorkbenchService`, and `lemmata view`
├── vscode-extension/           # VS Code Visual Workbench (`lemmata.lemmata`)
├── plugins/lemmata/            # Unified Acpira schema-1 plugin
├── hooks/                      # Project safety hooks (gitignored binaries, NaN/Inf, conventions, backtracks)
├── templates/                  # Project starter templates (`lemmata.yaml`, `conventions.yaml`, LaTeX, Marimo)
├── scripts/                    # Installers, bundle builder, `h5grove`, doc screenshot generator, release gate
├── upstream/                   # Upstream Repo Radar registry, health dashboard, and swap playbooks
├── demos-and-benchmarks/       # Completed research examples and their evaluation materials
├── docs/assets/                # Dark and light VS Code screenshots and demonstrative figures
├── docs/decisions/             # Append-only Architecture Decision Records (ADRs)
├── docs/canons/                # Immutable UI/UX, backend workflow, and knowledge graph evaluation canons
├── docs/study/                 # Historical 117-repository architecture study archive
├── evals/                      # Offline and live UI and agent evaluation suite
└── tests/                      # Offline pytest unit and integration suite
```

</details>

## Documentation and policies

- [docs/install-agent.md](docs/install-agent.md). Non-interactive installation runbook for coding agents (Antigravity, Claude Code, Cursor, Codex, OpenCode).
- [ARCHITECTURE.md](ARCHITECTURE.md). System design, layer boundaries, closed-loop verification, deployment topology, and security controls.
- [docs/decisions/README.md](docs/decisions/README.md). Append-only Architecture Decision Records (`0001` claim ontology, `0002` storage and claim ownership, `0003` three-tier data inspection).
- [vscode-extension/README.md](vscode-extension/README.md). VS Code extension commands, shortcuts, settings, and build steps.
- [ROADMAP.md](ROADMAP.md). Four-gate maturity matrix and planned milestones.
- [CHANGELOG.md](CHANGELOG.md). Release history and unreleased changes on `main`.
- [CONTRIBUTING.md](CONTRIBUTING.md). Development setup, CI verification commands, and contribution guidelines.
- [Transmon readout](demos-and-benchmarks/transmon-readout/README.md). Explore the completed demo, compare it with the reference workspace, or score a new submission.
- [evals/README.md](evals/README.md). Offline evaluations, Playwright accessibility checks, and live benchmark runners.
- [SECURITY.md](SECURITY.md). Supported versions, security boundaries, and private vulnerability reporting.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [LICENSE](LICENSE), and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). Community standards, MIT license, and third-party notices.
