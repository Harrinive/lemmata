# Lemmata Reference

Operational, CLI, MCP, workspace, and customization reference for Lemmata `0.9.0`. For the visual overview and quick start, see [README.md](../README.md).

[Host and plugin parity](#host-and-plugin-parity) · [Setup paths](#setup-paths-and-manual-mcp-configuration) · [Workspace layout](#workspace-layout-receipts-and-cross-checks) · [CLI reference](#cli-reference) · [MCP server tools](#mcp-server-tools) · [Customize and extend](#customize-and-extend) · [Local development](#local-development-and-figure-regeneration) · [Repository layout](#repository-layout)

## Host and plugin parity

| Capability | [Acpira](https://github.com/hotic/acpira) + VS Code | Antigravity + VS Code | Standalone MCP (Claude Code, Codex, Cursor, OpenCode) |
|---|---|---|---|
| 9+1 `lemmata-mcp` tools (9 local + conditional `cluster_jobs`) and full CLI | Included | Included | Included |
| Full Lemmata Workbench (VS Code extension or `lemmata view`) | Included | Included | Included |
| Physics rules, on-demand skills, and safety hooks (binary guard, contracts, conventions, cold-start memory) | Automatic via Acpira plugin (`lemmata mcp-install --client acpira` or `lemmata install-plugins`) | Automatic via Antigravity plugin (`lemmata mcp-install --client antigravity`) | Wire `lemmata hook` commands manually or invoke `lemmata-mcp` and CLI commands directly |
| Background Knowledge Curator (`lemmata curate`) and figure polish (`lemmata polish-figures`) | Automatic after turns, on run/receipt/Lab-Note milestones, and 2-minute Slurm poll | Automatic on Lab Notes, tracked runs, and session milestones (using Antigravity, Claude Code, or Codex CLI) | Automatic single-flight debounced curation on `lemmata track`, `lemmata note`, `lemmata backtrack`, `lemmata hook after-turn`, and `lemmata step`/`run`, or explicit `lemmata curate` / `lemmata polish-figures` |
| Structured `@` mentions (`claims`, `studies`, `figures`), active-session quotes, and cross-check triggers | Live `@` autocomplete, composer attachment routing, and `acpira.crosscheck` (`acpira.verify` alias) | Clipboard quote or prompt copy | Clipboard quote or prompt copy |
| Sidebar UI and slash commands | 3 adaptive statusbar launchers (`VS Code`, `Knowledge Map`, `Compute & Data`), 2 compact 320 px sidebar tabs (`Compute`, `Knowledge`) with `Draft` and `Accepted` filters, and 2 slash commands (`/verify-physics`, `/study-summary`) | Not loaded | Not loaded |

## Setup paths and manual MCP configuration

### View an existing project in VS Code

Install Lemmata once for your user account on the machine where VS Code runs the extension.

```sh
uv tool install lemmata
lemmata install-vscode-extension
```

The extension installer registers one shared per-user Python environment (`~/.local/share/lemmata/vscode-python`). Open any folder containing `lemmata/config.yaml` and select **Knowledge Map** or **Compute & Data** in the status bar. Viewing saved results requires no per-project `.venv` or `uv sync`. Use each project's own environment when running its research scripts.

If you set `lemmata.pythonPath`, VS Code tries that interpreter first. Clear the setting to return to the shared installation.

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

### Path B. Standalone coding agent and manual MCP JSON

```bash
uv tool install lemmata
lemmata mcp-install --client auto          # or --client claude|antigravity|cursor|codex|opencode
lemmata install-vscode-extension           # optional: installs the prebuilt VS Code extension
lemmata init ./my-physics-project && cd ./my-physics-project && uv sync
lemmata view .                             # browser Lemmata Workbench fallback (no VS Code required)
```

Or configure `lemmata-mcp` manually in any stdio MCP client.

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

## Workspace layout, receipts, and cross-checks

`lemmata init` separates Git-tracked project state from gitignored machine-local state across two top-level directories. It never creates or modifies user-owned `AGENTS.md`, `.agents/hooks.json`, or a vendored `hooks/` folder.

- **Tracked project state (`lemmata/`).** Stores `lemmata/config.yaml`, `lemmata/conventions.yaml`, `lemmata/BACKTRACKS.md`, `lemmata/runs.jsonl`, `lemmata/figures.jsonl`, `lemmata/claims/*.md`, `lemmata/notes/*.md` (Researcher Lab Notes per [ADR 0009](decisions/0009-agent-workflow-role-separation-and-prompt-design.md)), `lemmata/lenses/*.yaml`, `lemmata/receipts/*.json`, `lemmata/views/*.yaml`, and `lemmata/contracts/`.
- **Gitignored local state (`.lemmata/`).** Stores rebuildable databases and disposable runtime files, including `runs.sqlite`, `kg.sqlite`, `events.jsonl`, `crosschecks.json`, `change_history.json`, `kg_curator_state.json`, `proposals/`, `receipts/`, `rendered_figures/`, `progress/`, `run-metrics/`, `run-stdout/`, `thumbs/`, `trash/`, advisory locks, and activity or session files.
- **Researcher, Background Curator, and presentation craft.** Live agents stay focused on physics, tracked runs (`lemmata track`), verification (`verify_physics`), Lab Notes (`lemmata note` / `lemmata/notes/*.md`), and dead ends (`lemmata backtrack` / `lemmata/BACKTRACKS.md`). The non-blocking Background Curator (`lemmata curate`) runs read-only on code and data to distill atomic Knowledge Map slides (`lemmata/claims/*.md`) following three-medium presentation synergy and upstream-or-local definition closure ([ADR 0010](decisions/0010-three-medium-presentation-and-definition-closure.md)), while optional `--plot-only` figure polish (`lemmata polish-figures`) checks deterministic plot lints against immutable saved data.
- **Verification receipt lifecycle.** `verify_physics` writes every check attempt, passing or failing, to gitignored `.lemmata/receipts/`. Attaching a passing, tamper-valid receipt to a claim promotes a copy into tracked `lemmata/receipts/`. `load_workspace_receipts()` reads both directories so newer local failures still block older tracked passes while fresh Git clones retain claim verification evidence.
- **Canonical claim status, cross-checks, and derived staleness.** Claims use canonical `draft` (`Draft`) and `accepted` (`Accepted`) statuses, while legacy `working`, `proposed`, and `verified` YAML values remain accepted as boundary aliases. Open `question` cards hold planned or running sweeps before promotion to `numeric` or `analytic`. Revision-pinned `ClaimCrosscheck` records live in `.lemmata/crosschecks.json` with `clean` or `discrepancy` outcomes orthogonal to claim status, bound to claim and upstream context revision digests. Downstream staleness (`fresh`, `direct`, `indirect` with `waiting_on` and severity tiers) is computed dynamically at 1 hop without rewriting untouched claim Markdown files.
- **Packaged hooks and run tracking.** Safety hooks run from packaged `lemmata_core.hooks` modules via `lemmata hook`, via `plugins/lemmata/run_hook.py` in Acpira, or via `plugins/lemmata/agy_hooks.py` in Antigravity. Local simulation scripts stream live progress and capture artifacts through `lemmata track` (`lemmata_runs.track_run`).

## CLI reference

| Command | Purpose |
|---|---|
| `lemmata init <dir>` | Create a physics project (`pyproject.toml`, `.gitignore`, `lemmata/`, `.lemmata/`, `runs/`, `notebooks/`) without creating or modifying `AGENTS.md`, `.agents/hooks.json`, or `hooks/` |
| `lemmata track [--study name] [--claim ID] [--no-curate] -- <cmd>` | Wrap a local simulation script with live progress in `.lemmata/progress/`, artifact discovery, `METRICS_JSON:` capture, `RunCard` logging, and optional milestone curation |
| `lemmata note <slug> --title "..." (--body ... \| --body-file ...)` | Write a tracked Lab Note under `lemmata/notes/<slug>.md` and schedule background milestone curation (`--no-curate` to skip) |
| `lemmata backtrack --title "..." --reason "..." [--regime ...]` | Append a structured negative result entry to `lemmata/BACKTRACKS.md` and optionally schedule curation |
| `lemmata curate [--async] [--force] [--json]` | Run Graph & Prose Knowledge Curation from `lemmata/notes/`, runs, and receipts (with cross-process single-flight debounce when `--async`) |
| `lemmata polish-figures [--study S] [--claim C] [--mode off\|on_lint\|always]` | Run Visual-Polish Mode (`Figure Presenter`) strictly via `--plot-only` against immutable saved datasets, guarded by SHA-256 data-immutability verification |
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

Example bounded autonomous loop invocations (neither `--cycle-timeout-seconds` nor `--max-wall-seconds` has a universal default; see [research-loop.md](research-loop.md)).

```bash
lemmata frontier -w .
lemmata step -w . --dry-run
lemmata run -w . --mode autonomous --intent verify_lens --max-cycles 5 --cycle-timeout-seconds 300 --max-wall-seconds 1800
```

## MCP server tools

`lemmata-mcp` serves 9 local tools over stdio and conditionally registers `cluster_jobs` when a Slurm cluster is configured (9+1 total).

| Group | Tools |
|---|---|
| **Verification, citations, and cleanup** | `verify_physics`, `ground_citation`, `safe_cleanup` |
| **Studies and compute** | `log_study_run`, `inspect_studies`, `cluster_jobs` (auto-gated on cluster config) |
| **Knowledge Map** | `record_claims` (canonical `draft`/`accepted` statuses, legacy `working`/`proposed`/`verified` aliases, and `crosscheck` updates), `survey_research_corpus`, `query_knowledge`, `propose_knowledge_refactor` |

See [verification-review.md](verification-review.md) for linking a study to a claim, checking sampled ranges, recording cross-checks, recovering interrupted claim batches with `lemmata kg recover`, and replacing an earlier result.

## Customize and extend

Lemmata is built to be adapted to your subfield and research tooling without forking an IDE.

- **Per-project rules in plain text.** Edit `lemmata/conventions.yaml` (units, signs, and custom convention assertions), `lemmata/BACKTRACKS.md` (ruled-out regimes), and `lemmata/config.yaml` directly inside your physics repository. Your own `AGENTS.md` and `.agents/hooks.json` stay under your control.
- **Pinned views and custom inspectors.** Pin study-specific curves, heatmaps, reference lines, and tables from the workbench UI into tracked `lemmata/views/` (or place declarative view files in `lemmata/views/` or `studies/views/`). Agents do not author YAML view specs. For specialized diagnostics such as Floquet branch tracking or tomography, place Python scripts defining `inspect(ctx)` or Marimo notebooks under `inspectors/`; Lemmata discovers metadata via AST parsing and runs code only when you click **Run Script** under **Custom Inspectors**.
- **Subfield presets and custom verifiers.** `lemmata init` defaults to `general-physics` and ships `--domain superconducting-qubits` as a reference preset. Add new presets in `packages/lemmata-core/src/lemmata_core/conventions.py` and domain-specific checks in `packages/lemmata-verify/`.
- **Swappable backends.** Core boundaries (`KnowledgeGraphAdapter`, `SimulationStoreAdapter`, `HpcRunnerAdapter`, `VerificationGateAdapter`, `CleanupOracleAdapter`, `LiteratureAdapter`) are defined as typed Python `Protocol` classes in `packages/lemmata-core/src/lemmata_core/protocols.py`. See [ARCHITECTURE.md](../ARCHITECTURE.md) for how the eight workspace packages separate storage, verification, HPC, and UI layers.
- **Test your changes offline.** Run `uv run pytest` and `uv run pytest evals/test_offline_harness.py` with no API keys, network access, or cluster credentials to verify custom hooks, verifiers, and UI changes. See [CONTRIBUTING.md](../CONTRIBUTING.md) and [evals/README.md](../evals/README.md).

### Example plain-text files tracked in Git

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
id: SPEC-04
title: Spectrum bends sublinearly above $\lambda = 0.2$
kind: numeric
status: accepted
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

## Local development and figure regeneration

Clone for local development.

```bash
git clone https://github.com/Harrinive/lemmata.git
cd lemmata
uv sync --group dev
uv run lemmata status
```

Machine setup driven by `stack.yaml` or headless Linux server bootstrap via `~/.ssh/config`.

```bash
uv run lemmata setup --role laptop --dry-run
uv run lemmata setup --role laptop
bash scripts/bootstrap_remote_server.sh <ssh-host-alias>
```

Regenerate dark and light screenshots, diagrams, and animated GIF tours under `docs/assets/`.

```bash
uv run --with matplotlib python scripts/capture_doc_screenshots.py
```

## Repository layout

```text
├── pyproject.toml              # Unified `lemmata` distribution and uv workspace config
├── stack.yaml                  # Declarative machine setup manifest (`lemmata setup` / `lemmata status`)
├── llms.txt                    # Machine-readable agent documentation index
├── packages/
│   ├── lemmata-core/           # Shared Pydantic schemas, conventions lock, packaged hooks, write guards, and telemetry
│   ├── lemmata-kg/             # Knowledge Map engine, cross-checks, derived staleness, curator, organizer, frontier, and loop
│   ├── lemmata-runs/           # Run Cards store, live run tracker, code hashing, and complex128 HDF5, NPZ, NPY, CSV, and JSON slicer
│   ├── lemmata-verify/         # Verification gate, physics invariants, and Zotero/arXiv/CrossRef grounding
│   ├── lemmata-gc/             # Reference-aware cleanup, binary guard, and 14-day soft trash
│   ├── lemmata-hpc/            # Slurm/SSH bridge, sbatch linter, circuit breaker, and selective pull
│   ├── lemmata-upstream/       # Upstream Repo Radar CLI and swap planner
│   └── lemmata-cli/            # Unified `lemmata` CLI, `lemmata-mcp`, `WorkbenchService`, TeX figure rendering, and `lemmata view`
├── vscode-extension/           # VS Code Lemmata Workbench (`lemmata.lemmata`)
├── plugins/lemmata/            # Unified Acpira schema-1 plugin and `run_hook.py` hook dispatcher
├── templates/                  # Project starter templates (`config.yaml`, `conventions.yaml`, `BACKTRACKS.md`, LaTeX, Marimo)
├── scripts/                    # Installers, bundle builder, `h5grove`, doc screenshot generator, release gate
├── upstream/                   # Upstream Repo Radar registry, health dashboard, and swap playbooks
├── demos/                      # Completed superconducting-transmon demo workspace
├── benchmarks/                 # External physics benchmark A/B adapters, manifests, and sanitized scorecards
├── docs/assets/                # Dark and light VS Code screenshots, diagrams, and animated GIF tours
├── docs/decisions/             # Append-only Architecture Decision Records (ADRs 0001 through 0010)
├── docs/canons/                # Immutable UI/UX, backend harness, agent workflow, and Knowledge Map canons
├── docs/study/                 # Historical 117-repository architecture study archive
├── evals/                      # Offline and live UI and agent evaluation suite
└── tests/                      # Offline pytest unit and integration suite
```
