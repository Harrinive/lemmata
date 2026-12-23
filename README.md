# Lemmata

[![CI](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml/badge.svg)](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Lemmata is a modular research workbench and CLI for computational and theoretical physics repositories. It pairs plain-text, Git-tracked knowledge graphs, unit and sign convention locks, numerical verification checks, reversible cleanup over gitignored simulation data, and optional Slurm SSH integration with a Visual Workbench for VS Code and standalone browsers.

[Quick start](#five-minute-quick-start) · [Why Lemmata](#why-lemmata) · [Visual Workbench](#visual-workbench) · [CLI reference](#cli-reference) · [MCP tools](#mcp-server-tools) · [Architecture](ARCHITECTURE.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map showing a 1D quartic anharmonic oscillator example with three topic clusters, focus-cone causal edges, rendered KaTeX equations, and a Side Inspector plot." src="docs/assets/knowledge-map-light.png">
</picture>

*Knowledge Map for a simple 1D quartic anharmonic oscillator workspace ($H = \hat{a}^\dagger \hat{a} + \tfrac{1}{2} + \lambda \hat{x}^4$). Selecting claim `C-04` illuminates its direct causal cone, renders KaTeX equations, and opens its spectrum plot in the Side Inspector.*

## Why Lemmata

Coding agents are effective at writing physics scripts, yet ad-hoc agent sessions fail in predictable ways during real research. Lemmata adds plain-text guardrails in Git so the researcher works in physics prose while bookkeeping stays quiet under the hood.

| Common failure mode | What Lemmata enforces |
|---|---|
| Sign and unit drift across scripts (`\hbar`, Fourier sign, energy units) | Locks `conventions.yaml`, checks `# ASSERT_CONVENTION(key == value)` lines in source files, and marks downstream claims `stale` when conventions change. |
| Unconverged numbers reported as verified, or repeated dead ends | Requires passing `VerificationReceipt` checks (NaN/Inf, Hermiticity, unitarity, cutoff convergence) before marking numerical claims `verified`, and recalls ruled-out approaches from `knowledge/BACKTRACKS.md`. |
| Lost derivations or clobbered notes across long projects | Stores atomic claims in Git-diffable `knowledge/claims/*.md` files with optimistic concurrency guards so agent updates become reviewable Knowledge PRs instead of overwriting human edits. |
| Accidental deletion of gitignored `.h5` or checkpoint outputs | Blocks destructive `rm`, `find -delete`, `git clean`, and `git worktree remove` commands when gitignored scientific binaries exist, and routes cleanup through two-phase reversible trash. |
| Plumbing noise in agent answers | Exposes a unified 13+1 tool `lemmata-mcp` server designed to run silently so agent replies report equations, parameter regimes, tolerances, and figures. |

`lemmata init` defaults to domain-neutral `general-physics` workspaces and supports opt-in subfield presets such as `--domain superconducting-qubits`.

## Five-minute quick start

### 1. Install the CLI and MCP server

Install from GitHub with [`uv`](https://docs.astral.sh/uv/):

```bash
uv tool install git+https://github.com/Harrinive/lemmata.git
```

Or install into an existing Python 3.11+ virtual environment with `pip`:

```bash
pip install git+https://github.com/Harrinive/lemmata.git
```

### 2. Initialize a physics repository

Pass `--domain superconducting-qubits` for the qubit convention preset, or `--with-hpc` to add a starter `srunx.toml` cluster config:

```bash
lemmata init ./my-physics-project
cd ./my-physics-project
uv sync
lemmata doctor --project .
```

### 3. Open the Visual Workbench

Launch the standalone browser viewer bound to `127.0.0.1` by default:

```bash
lemmata view .
```

### 4. Connect `lemmata-mcp` to your coding agent

For Claude Code:

```bash
claude mcp add lemmata -e LEMMATA_PROJECT_ROOT="$PWD" -- lemmata-mcp
```

For Codex, OpenCode, or another stdio MCP client, register `lemmata-mcp` in your MCP configuration:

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

If you use Acpira Desktop, run `lemmata install-plugins` to copy the unified `plugins/lemmata/` bundle into `~/.acpira/plugins/`.

### 5. Add the manuscript layer when ready

Add opt-in Calkit and LaTeX paper files (`calkit.yaml`, `paper/main.tex`, `paper/figs/`) only when you start drafting:

```bash
lemmata publish init .
```

### What lives in Git

Canonical state stays readable and diffable in plain text. Each workspace holds `conventions.yaml` for units and signs alongside atomic claim files under `knowledge/claims/`:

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

If you attach Lemmata to a shared collaborator or Overleaf repository and want to keep knowledge graph claims and run logs local, add `knowledge/` and `runs/*.jsonl` to `.git/info/exclude`.

## Visual Workbench

The VS Code extension ([vscode-extension/README.md](vscode-extension/README.md)) and `lemmata view` share one compiled React and TypeScript interface with offline KaTeX math rendering and zero CDN calls.

- **Knowledge Map.** Deterministic `elkjs` layout inside collapsible sections, Macro, Meso, and Micro semantic zoom, calm epistemic status colors (`verified`, `stale`, `proposed`, `refuted`, `superseded`), focus-cone edge illumination, typed card templates, a Side Inspector with full-DPI plots, a research frontier strip, per-file `Reveal in Knowledge Map`, compact inline quotes, and Knowledge PR triage.
- **Compute and Sweep Matrix.** Active Slurm cluster pulse when configured, grouped simulation studies, WCAG AA 2D regime heatmaps that highlight unconverged cells, a 1D parameter stepper, changed-only comparison tables, and deduplicated `H5Web` links.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute and Sweep Matrix showing a 24-run 2D heatmap of ground-state energy E0 across quartic coupling lambda and Fock cutoff N_cut with amber borders marking unconverged low-cutoff cells." src="docs/assets/compute-matrix-light.png">
</picture>

*Compute and Sweep Matrix for the 24-run anharmonic oscillator sweep ($\lambda \times N_{\mathrm{cut}}$). Amber borders flag the three unconverged $N_{\mathrm{cut}} = 10$ points while fixed parameters ($\hbar = 1$, $\omega = 1$) stay pinned in the header strip.*

Regenerate all four documentation screenshots locally from the deterministic example workspace:

```bash
uv run --with matplotlib python scripts/capture_doc_screenshots.py
```

## Core capabilities

- **Living knowledge graph (`lemmata-kg`).** Git-diffable Markdown claims (`knowledge/claims/*.md`), local hash-chained event log (`.research/events.jsonl`), SQLite projection, staleness propagation, narrative priority tiers (`core`, `supporting`, `exploratory`, `archived`), corpus survey and 12 structural audits, reviewable Knowledge PRs, and optimistic concurrency guards.
- **Closed-loop research frontier (`lemmata frontier`, `lemmata step`, `lemmata run`).** Computes deterministic `verify_queue` and `explore_queue` priorities from canonical claim files and optional lenses, executes bounded `step`, `supervised`, or `autonomous` cycles against `claude` or `codex`, and checks evidence with a stripped-context independent verifier.
- **Verification and literature grounding (`lemmata-verify`).** Checks `ASSERT_CONVENTION(key == value)` locks, NaN/Inf, Hermiticity, unitarity, convergence ladders, LaTeX hardcoded-number audits, read-only local Zotero SQLite search, and rate-limited arXiv and CrossRef lookups.
- **Simulation provenance and reversible cleanup (`lemmata-runs`, `lemmata-gc`, `hooks/`).** Logs Run Cards with AST logic hashes and `complex64`/`complex128` HDF5 slices, guards gitignored scientific binaries (`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`), and quarantines unreferenced files in 14-day soft trash under `.research/trash/`.
- **Optional Slurm SSH bridge (`lemmata-hpc`).** Submits `.sbatch` scripts in one SSH round-trip over stdin, lints `#SBATCH` headers, enforces a 15-minute SSH auth-failure circuit breaker, and pulls selected plots and summaries via `~/.ssh/config` aliases only.
- **Telemetry and Upstream Repo Radar (`lemmata logs`, `lemmata upstream`).** Records per-source JSONL traces (`runtime`, `mcp`, `guard`, `curator`) for local debugging and tracks health, license drift, and swap playbooks across upstream dependencies.
- **Optional Acpira Desktop plugin (`plugins/lemmata/`).** Adds 320 px `Compute` and `Knowledge` sidebar tabs, statusbar launchers (`VS Code`, `Knowledge Map`, `Compute Matrix`), silent binary guards, and silent prompt-context injection for inline Knowledge Map quotes.

## How it fits together

```mermaid
flowchart LR
    AGENT["Coding Agent\n(Claude Code, Codex, OpenCode, or Acpira)"]
    MCP["lemmata-mcp\n13 local tools + optional cluster_jobs"]
    REPO["Plain-Text Git Workspace\nconventions.yaml · knowledge/claims/*.md · runs/"]
    UI["Visual Workbench\nVS Code Extension or lemmata view"]
    HPC["Optional Slurm Cluster\n1-RTT SSH stdin + selective rsync"]

    AGENT <-->|"stdio MCP"| MCP
    MCP <--> REPO
    UI <-->|"JSON-RPC / loopback HTTP"| REPO
    MCP -.->|"~/.ssh/config alias"| HPC
```

## Installation options

Required on all machines: **Python 3.11+**, [`uv`](https://docs.astral.sh/uv/) or `pip`, and **Git**. Everything else (Node.js 18+, VS Code 1.85+, Acpira `v2.2.4`, coding-agent CLIs, Zotero desktop, OpenSSH and Slurm) is optional.

<details>
<summary><strong>Clone for local development</strong></summary>

```bash
git clone https://github.com/Harrinive/lemmata.git
cd lemmata
uv sync --group dev
uv run lemmata status
```

</details>

<details>
<summary><strong>Build and install the VS Code extension</strong></summary>

Requires Node.js 18+ and VS Code 1.85+.

```bash
cd vscode-extension
npm ci
npm run build
npm run package
code --install-extension lemmata-0.4.0.vsix
```

See [vscode-extension/README.md](vscode-extension/README.md) for commands, keyboard shortcuts, settings, and workspace trust rules.

</details>

<details>
<summary><strong>Optional Acpira Desktop, Zotero, and multi-machine setup</strong></summary>

On Apple Silicon macOS:

```bash
bash scripts/install_mac.sh
```

On Intel macOS or Linux desktops, install Acpira `v2.2.4` from [hotic/acpira releases](https://github.com/hotic/acpira/releases), then run:

```bash
uv run lemmata setup --role laptop --dry-run
uv run lemmata setup --role laptop
```

On a headless Linux server defined in `~/.ssh/config`:

```bash
bash scripts/bootstrap_remote_server.sh <ssh-host-alias>
```

For local read-only bibliography lookup, Lemmata checks `~/Zotero/zotero.sqlite` by default (override with `LEMMATA_ZOTERO_DB`).

</details>

## CLI reference

| Command | Purpose |
|---|---|
| `lemmata init <dir>` | Create a physics project (`pyproject.toml`, `lemmata.yaml`, `conventions.yaml`, `AGENTS.md`, `knowledge/`, `hooks/`, `notebooks/`) |
| `lemmata publish init [dir]` | Add opt-in `calkit.yaml`, `paper/main.tex`, and `paper/figs/` |
| `lemmata doctor [--project dir]` | Inspect Python, tools, MCP executables, plugins, optional Zotero DB, and project SSH aliases |
| `lemmata status` | Combine local health checks with cached Upstream Repo Radar alerts |
| `lemmata view [dir]` | Launch the loopback browser Visual Workbench (`--tab knowledge\|compute`, `--port 8765`) |
| `lemmata frontier [-w dir]` | Compute deterministic `verify_queue` and `explore_queue` lists from canonical knowledge files |
| `lemmata step [-w dir]` | Run one scoped research cycle from frontier state (`--intent`, `--lens`, `--target`, `--dry-run`) |
| `lemmata run [-w dir]` | Run bounded idempotent research cycles (`--mode step\|supervised\|autonomous`, `--max-cycles`, `--max-wall-seconds`) |
| `lemmata logs` | Inspect `runtime`, `mcp`, `guard`, and `curator` JSONL traces alongside optional Acpira diagnostics (`--acpira`, `--since`) |
| `lemmata gc <subcmd>` | Reference-aware cleanup (`plan`, `apply`, `restore`, `list-trash`, `check-worktree`, `purge-expired`) |
| `lemmata h5serve <dir>` | Launch the loopback `h5grove` HTTP slice server for large or remote HDF5 files |
| `lemmata install-plugins` | Copy (zero-symlink) `plugins/lemmata/` into `~/.acpira/plugins/` |
| `lemmata setup` | Declarative machine setup driven by `stack.yaml` (`--role auto\|laptop\|server`, `--dry-run`) |
| `lemmata update` | Preview or apply (`--apply`) stack updates |
| `lemmata upstream <subcmd>` | Inspect tracked upstream repositories (`list`, `check`, `dashboard`, `swap-plan`, `sync-audit`) |

## MCP server tools

`lemmata-mcp` serves 13 local tools over stdio and registers `cluster_jobs` automatically when a Slurm cluster is configured.

| Group | Tools |
|---|---|
| **Verification, citations, and cleanup** | `check_conventions_and_backtracks`, `verify_physics`, `ground_citation`, `plan_safe_cleanup`, `execute_safe_cleanup` |
| **Studies and compute** | `log_study_run`, `inspect_studies`, `cluster_jobs` (auto-gated on cluster configuration) |
| **Knowledge graph** | `record_claim`, `record_claims_batch`, `survey_research_corpus`, `audit_knowledge_structure`, `query_knowledge`, `propose_knowledge_refactor` |

## Repository layout

```text
├── pyproject.toml              # Unified `lemmata` distribution and uv workspace config
├── stack.yaml                  # Declarative machine setup manifest (`lemmata setup` / `lemmata status`)
├── packages/
│   ├── lemmata-core/           # Shared Pydantic schemas, conventions lock, write guards, and telemetry
│   ├── lemmata-kg/             # Living knowledge graph, curator, organizer, frontier, and research loop
│   ├── lemmata-runs/           # Run Cards store, code hashing, and complex128 HDF5 slice adapter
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
├── docs/assets/                # Dark and light Visual Workbench documentation screenshots
├── docs/canons/                # Immutable UI/UX, backend workflow, and knowledge graph evaluation canons
├── docs/study/                 # Historical 117-repository architecture study archive
├── evals/                      # Offline and live UI and agent evaluation suite
└── tests/                      # Offline pytest unit and integration suite
```

## Documentation and policies

- [ARCHITECTURE.md](ARCHITECTURE.md). System design, layer boundaries, closed-loop verification, deployment topology, and security controls.
- [vscode-extension/README.md](vscode-extension/README.md). VS Code extension commands, shortcuts, settings, and build steps.
- [ROADMAP.md](ROADMAP.md). Four-gate maturity matrix and planned milestones.
- [CHANGELOG.md](CHANGELOG.md). Release history and unreleased changes on `main`.
- [CONTRIBUTING.md](CONTRIBUTING.md). Development setup, CI verification commands, and contribution guidelines.
- [evals/README.md](evals/README.md). Offline evaluations, Playwright accessibility checks, and live benchmark runners.
- [SECURITY.md](SECURITY.md). Supported versions, security boundaries, and private vulnerability reporting.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [LICENSE](LICENSE), and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). Community standards, MIT license, and third-party notices.
