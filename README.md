# Lemmata

[![CI](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml/badge.svg)](https://github.com/Harrinive/lemmata/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Lemmata is a research workbench for computational and theoretical physics repositories. It works best as a two-window setup pairing [Acpira](https://github.com/hotic/acpira) with VS Code, and also runs standalone through `lemmata-mcp`, the CLI, and `lemmata view` in Claude Code, Codex, Cursor, or OpenCode.

[How it works](#how-a-research-session-works) · [Acpira vs standalone MCP](#acpira--vs-code-vs-standalone-mcp) · [Quick start](#quick-start) · [Visual Workbench](#visual-workbench) · [CLI reference](#cli-reference) · [Architecture](ARCHITECTURE.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/knowledge-map-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/knowledge-map-light.png">
  <img alt="Lemmata Knowledge Map in VS Code showing a 1D quartic anharmonic oscillator example with three topic sections, focus-cone causal edges, rendered KaTeX equations, and a Side Inspector plot." src="docs/assets/knowledge-map-light.png">
</picture>

*Knowledge Map for a simple 1D quartic anharmonic oscillator workspace (H = a†a + 1/2 + λx⁴). Selecting claim `C-04` illuminates its direct causal cone, renders KaTeX equations, and opens its spectrum plot in the Side Inspector.*

## How a research session works

Lemmata keeps units, signs, derivations, simulation runs, and ruled-out dead ends in plain text files inside your repository so you can talk physics while bookkeeping stays quiet under the hood.

1. **Work interactively in [Acpira](https://github.com/hotic/acpira) (or any MCP app).**
   Ask normal physics questions in chat. Your session agent (`claude`, `codex`, or `opencode`) checks `conventions.yaml` and `knowledge/BACKTRACKS.md`, runs scripts, verifies numerical convergence, and logs studies directly inside that session. When running inside [Acpira](https://github.com/hotic/acpira), safety hooks automatically guard gitignored `.h5` and `.npz` files before edits, a quiet background curator captures draft claims after each turn, and completed Slurm jobs pull plots and summaries automatically.
2. **See the whole project in VS Code (or a browser).**
   Open the **Knowledge Map** to trace how assumptions, derivations, simulations, and open questions connect across files. Click any card to inspect full KaTeX equations, source lines, and plots in the Side Inspector, quote a card straight back into chat, or switch to the **Compute and Sweep Matrix** to inspect 2D convergence heatmaps and open HDF5 datasets in `vscode-h5web`.
3. **Let an agent work through open items on its own.**
   Because every claim tracks its dependencies, outdated flags, and open questions, `lemmata frontier` lists what needs checking or testing next without calling a model. From a terminal or headless server, hand one item to `lemmata step` or run a limited unattended loop with `lemmata run --mode autonomous`. You choose one goal up front, either finish checking your main results (`--intent verify_lens`) or explore an open question (`--intent explore_question`), under strict limits on steps, wall-clock time, failures, and cluster jobs. Before any result is marked verified, a fresh read-only check inspects only the claim, your conventions, and the files on disk, never the first agent's chat.
4. **Keep Git clean and human notes safe.**
   Only readable physics files (`conventions.yaml`, `knowledge/claims/*.md`, `knowledge/BACKTRACKS.md`, solver scripts, and notebooks) stay tracked in Git. High-churn local logs (`.research/events.jsonl`, `.research/change_history.json`, `.research/trash/`) and large scientific binaries stay out of Git. Verified and hand-edited claims stay protected behind reviewable Knowledge PRs instead of being overwritten silently. For shared or Overleaf repositories, add `knowledge/` and `runs/*.jsonl` to `.git/info/exclude` to keep claims local.

`lemmata init` defaults to domain-neutral `general-physics` workspaces and supports opt-in subfield presets such as `--domain superconducting-qubits`.

## Acpira + VS Code vs standalone MCP

Lemmata is built first for [Acpira](https://github.com/hotic/acpira) paired with VS Code, where all automatic hooks and background jobs run out of the box. Every core tool and view also works in other MCP-capable apps with clear boundaries.

| Capability | [Acpira](https://github.com/hotic/acpira) + VS Code (recommended) | Standalone MCP (Claude Code, Codex, Cursor, OpenCode) |
|---|---|---|
| All 13+1 `lemmata-mcp` tools and full CLI (`init`, `view`, `frontier`, `step`, `run`, `gc`, `logs`) | Included | Included |
| Full Visual Workbench (VS Code extension or `lemmata view`) | Included | Included |
| Automatic safety hooks (`BACKTRACKS.md`, gitignored binary guard, `NaN` and convention checks) | Automatic via `.agents/hooks.json` | Requires manual hook wiring or voluntary MCP calls |
| Background Knowledge Curator and automatic Slurm plot pull-back | Automatic after turns and on a 2-minute poll | On demand via MCP tools or `lemmata step` / `lemmata run` |
| Knowledge Map Quote, Verify, and Focus actions | Live delivery into chat with silent claim context and session focus | Copies formatted quote or prompt to clipboard |
| Acpira plugin helpers (status launchers, `/verify-physics`, `/study-summary`, provenance action) | Included via `plugins/lemmata/` | Not loaded |

## Quick start

### Path A. Recommended setup with [Acpira](https://github.com/hotic/acpira) and VS Code

1. Install the `lemmata` CLI and MCP server (Python 3.11+, [`uv`](https://docs.astral.sh/uv/), and Git required):

```bash
uv tool install git+https://github.com/Harrinive/lemmata.git
```

2. Install [Acpira](https://github.com/hotic/acpira) (`v2.2.4`) and the Lemmata plugin.

On Apple Silicon macOS, clone this repository and run the installer script:

```bash
git clone https://github.com/Harrinive/lemmata.git
cd lemmata
bash scripts/install_mac.sh
```

On Intel macOS or Linux desktops, install Acpira `v2.2.4` from [hotic/acpira releases](https://github.com/hotic/acpira/releases), then install the plugin and verify your machine:

```bash
lemmata install-plugins
lemmata doctor
```

3. Build and install the VS Code extension (Node.js 18+ and VS Code 1.85+):

```bash
cd vscode-extension
npm ci
npm run build
npm run package
code --install-extension lemmata-0.4.0.vsix
```

4. Initialize a physics repository and open it in Acpira and VS Code (add `--domain superconducting-qubits` for the qubit preset or `--with-hpc` for a starter `srunx.toml`):

```bash
lemmata init ./my-physics-project
cd ./my-physics-project
uv sync
```

### Path B. Standalone CLI and MCP (Claude Code, Codex, Cursor, OpenCode)

1. Install `lemmata` with `uv` or `pip`:

```bash
uv tool install git+https://github.com/Harrinive/lemmata.git
# or: pip install git+https://github.com/Harrinive/lemmata.git
```

2. Initialize a project and launch the browser Visual Workbench (`127.0.0.1:8765` by default):

```bash
lemmata init ./my-physics-project
cd ./my-physics-project
uv sync
lemmata view .
```

3. Register `lemmata-mcp` with your coding agent.

For Claude Code (also link or reference `AGENTS.md` from `CLAUDE.md` so Claude Code loads the project instructions):

```bash
claude mcp add lemmata -e LEMMATA_PROJECT_ROOT="$PWD" -- lemmata-mcp
```

For Codex, Cursor, OpenCode, or another stdio MCP client:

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

### Run an unattended terminal loop

Interactive chat in [Acpira](https://github.com/hotic/acpira) runs work directly inside your session. When you want Claude Code or Codex to work through open items from a terminal or headless server, use the frontier commands:

```bash
# List outdated checks and open questions without calling a model
lemmata frontier -w .

# Preview the top item before starting an agent
lemmata step -w . --dry-run

# Verify core findings under step and time limits
lemmata run -w . --mode autonomous --intent verify_lens --max-cycles 5 --max-wall-seconds 1800

# Or explore one open question with a small probe budget
lemmata run -w . --mode autonomous --intent explore_question --target C-07 --max-probe-steps 3
```

### Add the manuscript layer when ready

Add opt-in Calkit and LaTeX paper files (`calkit.yaml`, `paper/main.tex`, `paper/figs/`) when you begin drafting:

```bash
lemmata publish init .
```

### What lives in Git

Each workspace keeps unit and sign locks in `conventions.yaml` alongside plain-text claim files under `knowledge/claims/`:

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

## Visual Workbench

The VS Code extension ([vscode-extension/README.md](vscode-extension/README.md)) and `lemmata view` share one compiled React and TypeScript interface with offline KaTeX math rendering and zero CDN calls.

- **Knowledge Map.** Deterministic `elkjs` layout inside collapsible sections, Macro, Meso, and Micro semantic zoom, calm epistemic status colors (`verified`, `stale`, `proposed`, `refuted`, `superseded`), focus-cone edge illumination, typed card templates, Side Inspector with full-DPI plots, per-file `Reveal in Knowledge Map`, compact inline quotes, one-click `Changes` undo history, and Knowledge PR triage.
- **Compute and Sweep Matrix.** Active Slurm cluster pulse when configured, grouped simulation studies, WCAG AA 2D regime heatmaps that highlight unconverged cells, a 1D parameter stepper, changed-only comparison tables, and deduplicated `H5Web` links.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/compute-matrix-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/compute-matrix-light.png">
  <img alt="Lemmata Compute and Sweep Matrix in VS Code showing a 24-run 2D heatmap of ground-state energy E0 across quartic coupling lambda and Fock cutoff N_cut with amber borders marking unconverged low-cutoff cells." src="docs/assets/compute-matrix-light.png">
</picture>

*Compute and Sweep Matrix for the 24-run anharmonic oscillator sweep (λ × N_cut). Amber borders flag the three unconverged N_cut = 10 points while fixed parameters (ħ = 1, ω = 1) stay pinned in the header strip.*

Regenerate all four documentation screenshots locally from the deterministic example workspace:

```bash
uv run --with matplotlib python scripts/capture_doc_screenshots.py
```

## Core capabilities

- **Living knowledge graph (`lemmata-kg`).** Git-diffable Markdown claims (`knowledge/claims/*.md`), local hash-chained event log (`.research/events.jsonl`), SQLite projection, staleness propagation, narrative priority tiers (`core`, `supporting`, `exploratory`, `archived`), corpus survey and 12 structural audits, automated draft ownership with batch undo (`.research/change_history.json`), reviewable Knowledge PRs, and optimistic concurrency guards.
- **Research frontier and bounded runner (`lemmata frontier`, `lemmata step`, `lemmata run`).** Ranks outdated claims and open questions from canonical claim files, runs one-step, supervised, or explicit-intent autonomous cycles against `claude` or `codex`, writes exploration briefs under `.research/briefs/`, and validates claims with a fresh read-only check of disk artifacts and receipts.
- **Verification and literature grounding (`lemmata-verify`).** Checks `ASSERT_CONVENTION(key == value)` locks, NaN/Inf, Hermiticity, unitarity, convergence ladders, LaTeX hardcoded-number audits, read-only local Zotero SQLite search (`~/Zotero/zotero.sqlite` or `LEMMATA_ZOTERO_DB`), and rate-limited arXiv and CrossRef lookups.
- **Simulation provenance and reversible cleanup (`lemmata-runs`, `lemmata-gc`, `hooks/`).** Logs Run Cards with AST logic hashes and `complex64`/`complex128` HDF5 slices, guards gitignored scientific binaries (`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`), and quarantines unreferenced files in 14-day soft trash under `.research/trash/`.
- **Optional Slurm SSH bridge (`lemmata-hpc`).** Submits `.sbatch` scripts in one SSH round-trip over stdin, lints `#SBATCH` headers, enforces a 15-minute SSH auth-failure circuit breaker, and pulls selected plots and summaries via `~/.ssh/config` aliases only.
- **Telemetry and Upstream Repo Radar (`lemmata logs`, `lemmata upstream`).** Records per-source JSONL traces (`runtime`, `mcp`, `guard`, `curator`) for local debugging and tracks health, license drift, and swap playbooks across upstream dependencies.

## How it fits together

```mermaid
flowchart LR
    AGENT["Acpira Chat (Recommended)\nor Standalone MCP Agent"]
    MCP["lemmata-mcp\n13 local tools + optional cluster_jobs"]
    LOOP["Terminal Runner (Optional)\nlemmata frontier · step · run"]
    REPO["Plain-Text Git Workspace\nconventions.yaml · knowledge/claims/*.md · runs/"]
    UI["Visual Workbench\nVS Code Extension or lemmata view"]
    HPC["Optional Slurm Cluster\n1-RTT SSH stdin + selective rsync"]

    AGENT <-->|"stdio MCP + hooks"| MCP
    MCP <--> REPO
    LOOP <-->|"scoped worker + read-only verifier"| REPO
    UI <-->|"JSON-RPC / loopback HTTP"| REPO
    MCP -.->|"~/.ssh/config alias"| HPC
```

<details>
<summary><strong>Local development and multi-machine setup</strong></summary>

Clone for local development:

```bash
git clone https://github.com/Harrinive/lemmata.git
cd lemmata
uv sync --group dev
uv run lemmata status
```

Declarative machine bootstrap driven by `stack.yaml`:

```bash
uv run lemmata setup --role laptop --dry-run
uv run lemmata setup --role laptop
```

Headless Linux server bootstrap over an alias defined in `~/.ssh/config`:

```bash
bash scripts/bootstrap_remote_server.sh <ssh-host-alias>
```

</details>

## CLI reference

| Command | Purpose |
|---|---|
| `lemmata init <dir>` | Create a physics project (`pyproject.toml`, `lemmata.yaml`, `conventions.yaml`, `AGENTS.md`, `knowledge/`, `hooks/`, `notebooks/`) |
| `lemmata publish init [dir]` | Add opt-in `calkit.yaml`, `paper/main.tex`, and `paper/figs/` |
| `lemmata doctor [--project dir]` | Inspect Python, tools, MCP executables, plugins, optional Zotero DB, `.research/events.jsonl` chain health, and project SSH aliases |
| `lemmata status` | Combine local health checks with cached Upstream Repo Radar alerts |
| `lemmata view [dir]` | Launch the loopback browser Visual Workbench (`--tab knowledge\|compute`, `--port 8765`) |
| `lemmata frontier [-w dir]` | List outdated checks and open questions from canonical knowledge files |
| `lemmata step [-w dir]` | Run one scoped research cycle from the frontier (`--intent`, `--lens`, `--target`, `--dry-run`) |
| `lemmata run [-w dir]` | Run bounded research cycles (`--mode step\|supervised\|autonomous`, `--intent`, `--max-cycles`, `--max-wall-seconds`) |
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
├── docs/assets/                # Dark and light VS Code Visual Workbench documentation screenshots
├── docs/decisions/             # Append-only Architecture Decision Records (ADRs)
├── docs/canons/                # Immutable UI/UX, backend workflow, and knowledge graph evaluation canons
├── docs/study/                 # Historical 117-repository architecture study archive
├── evals/                      # Offline and live UI and agent evaluation suite
└── tests/                      # Offline pytest unit and integration suite
```

## Documentation and policies

- [ARCHITECTURE.md](ARCHITECTURE.md). System design, layer boundaries, closed-loop verification, deployment topology, and security controls.
- [docs/decisions/README.md](docs/decisions/README.md). Append-only Architecture Decision Records (`0001` claim ontology, `0002` storage and claim ownership).
- [vscode-extension/README.md](vscode-extension/README.md). VS Code extension commands, shortcuts, settings, and build steps.
- [ROADMAP.md](ROADMAP.md). Four-gate maturity matrix and planned milestones.
- [CHANGELOG.md](CHANGELOG.md). Release history and unreleased changes on `main`.
- [CONTRIBUTING.md](CONTRIBUTING.md). Development setup, CI verification commands, and contribution guidelines.
- [evals/README.md](evals/README.md). Offline evaluations, Playwright accessibility checks, and live benchmark runners.
- [SECURITY.md](SECURITY.md). Supported versions, security boundaries, and private vulnerability reporting.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [LICENSE](LICENSE), and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). Community standards, MIT license, and third-party notices.
