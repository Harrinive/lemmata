# `lemmata`

`lemmata` is a modular research workbench and CLI for computational and theoretical physics repositories. It pairs plain-text, Git-tracked knowledge graphs, unit and sign convention locks, numerical verification checks, reversible cleanup over gitignored simulation data, and optional Slurm SSH integration with a Visual Workbench for VS Code and standalone browsers.

`lemmata` defaults to domain-neutral `general-physics` workspaces and supports opt-in subfield profiles such as `--domain superconducting-qubits`.

## What ships in `v0.4.0`

- **Unified CLI (`lemmata`) and MCP server (`lemmata-mcp`).** Project initialization (`lemmata init`), opt-in LaTeX and Calkit publication setup (`lemmata publish init`), local environment diagnostics (`lemmata doctor`, `lemmata status`), declarative stack setup (`lemmata setup`, `lemmata update`), standalone browser viewer (`lemmata view`), loopback HDF5 slice server (`lemmata h5serve`), Acpira plugin installer (`lemmata install-plugins`), and Upstream Repo Radar (`lemmata upstream`).
- **Living Logical Knowledge Graph (`lemmata-kg`).** Git-diffable Markdown claims (`knowledge/claims/*.md`), hash-chained audit log (`knowledge/events.jsonl`), SQLite projection, staleness tracking, narrative priority tiers (`core`, `supporting`, `exploratory`, `archived`), reviewable Knowledge PRs, and corpus organization tools.
- **Verification and literature grounding (`lemmata-verify`).** `ASSERT_CONVENTION(key == value)` drift checks, NaN/Inf, Hermiticity, unitarity, convergence ladder checks, LaTeX hardcoded-number audits, read-only local Zotero SQLite search, and rate-limited arXiv and CrossRef lookups.
- **Simulation provenance and safe cleanup (`lemmata-runs`, `lemmata-gc`, `hooks/`).** Run Cards, `complex64`/`complex128` HDF5 slice summaries, gitignored scientific binary guards (`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`), and two-phase reversible soft trash.
- **Optional Slurm SSH bridge (`lemmata-hpc`).** Fast 1-RTT SSH stdin `.sbatch` submission, pre-flight `#SBATCH` linting, SSH auth-failure circuit breaker, and manifest-driven selective artifact pull-back using `~/.ssh/config` aliases only.
- **Visual Workbench (`vscode-extension/` and `lemmata view`).** Interactive Knowledge Map (`@xyflow/react`, `elkjs`, offline KaTeX) and Compute/Sweep Matrix (2D heatmaps, 1D parameter stepper, changed-only comparison tables) running inside VS Code or a loopback browser tab.
- **Optional Acpira plugin (`plugins/lemmata/`).** Narrow 320 px `Compute` and `Knowledge` panels, silent binary guard, and one-click jump into VS Code.

## Prerequisites

| Requirement | Needed for | Notes |
|---|---|---|
| Python 3.11+ | Required | Core CLI, MCP servers, and verification tools |
| [`uv`](https://docs.astral.sh/uv/) or `pip` | Required | Package installation and project virtual environments |
| Git | Required | Project initialization and reference-aware cleanup |
| Node.js 18+ and `npm` | Optional | Building/packaging `vscode-extension/` and ACP adapters |
| VS Code 1.85+ | Optional | Running the Visual Workbench extension inside VS Code |
| `hotic/acpira` (`v2.2.4`) | Optional | Multi-CLI agent desktop app and `lemmata` plugin host |
| `claude`, `codex`, or `opencode` CLI | Optional | Interactive coding agents and automated knowledge graph synthesis |
| Zotero desktop (`~/Zotero/zotero.sqlite`) | Optional | Local read-only bibliography lookup (override via `LEMMATA_ZOTERO_DB`) |
| OpenSSH + Slurm cluster alias | Optional | Remote Slurm submission and selective pull-back |

## Installation

### Option 1. Install the CLI and MCP servers directly

Install from GitHub with `uv`:

```bash
uv tool install git+https://github.com/Harrinive/lemmata.git
```

Or install into an existing Python 3.11+ virtual environment with `pip`:

```bash
pip install git+https://github.com/Harrinive/lemmata.git
```

Verify the install from any directory:

```bash
lemmata --help
lemmata doctor
```

### Option 2. Clone for local development or full stack setup

```bash
git clone https://github.com/Harrinive/lemmata.git
cd lemmata
uv sync --group dev
uv run lemmata status
```

### Option 3. Build and install the VS Code Visual Workbench extension

```bash
cd vscode-extension
npm install
npm run build
npm run package
code --install-extension lemmata-0.4.0.vsix
```

See [vscode-extension/README.md](vscode-extension/README.md) for commands, settings, and workspace trust details.

### Option 4. Optional Acpira Desktop and multi-machine setup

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

## Five-minute quick start

1. Initialize a new physics project (domain-neutral by default; pass `--domain superconducting-qubits` for the qubit preset, and `--with-hpc` to add a starter `srunx.toml`):

```bash
lemmata init ./my-physics-project
cd ./my-physics-project
uv sync
```

2. Check your local environment and project files:

```bash
lemmata doctor --project .
```

3. Open the standalone Visual Workbench in your browser (bound to `127.0.0.1` by default):

```bash
lemmata view .
```

4. When you are ready to draft a paper, add the opt-in LaTeX and Calkit manuscript layer:

```bash
lemmata publish init .
```

5. Register `lemmata-mcp` with your MCP-compatible coding agent (or run `lemmata install-plugins` if using Acpira) with `LEMMATA_PROJECT_ROOT` set to your project directory.

## CLI reference

| Command | Purpose |
|---|---|
| `lemmata init <dir>` | Create a physics project (`pyproject.toml`, `lemmata.yaml`, `conventions.yaml`, `AGENTS.md`, `knowledge/`, `hooks/`, `notebooks/`) |
| `lemmata publish init [dir]` | Add opt-in `calkit.yaml`, `paper/main.tex`, and `paper/figs/` |
| `lemmata doctor [--project dir]` | Inspect local Python, tools, MCP executables, plugins, optional Zotero DB, and project SSH aliases |
| `lemmata status` | Show local health checks alongside cached Upstream Repo Radar alerts |
| `lemmata view [dir]` | Launch the loopback browser Visual Workbench (`--tab knowledge\|compute`, `--port 8765`) |
| `lemmata h5serve <dir>` | Launch the loopback `h5grove` HTTP slice server for remote or large HDF5 files |
| `lemmata install-plugins` | Copy (zero-symlink) `plugins/lemmata/` into `~/.acpira/plugins/` |
| `lemmata setup` | Declarative machine setup driven by `stack.yaml` (`--role auto\|laptop\|server`, `--dry-run`) |
| `lemmata update` | Preview or apply (`--apply`) stack updates |
| `lemmata upstream <subcmd>` | Inspect tracked upstream repositories (`list`, `check`, `swap`, `sync-audit`) |

## Repository layout

```text
├── pyproject.toml           # Unified `lemmata` distribution and uv workspace config
├── stack.yaml               # Declarative machine setup manifest (`lemmata setup` / `lemmata status`)
├── packages/
│   ├── lemmata-core/      # Shared Pydantic schemas, conventions lock, and Protocol interfaces
│   ├── lemmata-kg/             # Plain-text Living Knowledge Graph, curator, organizer, and synthesizer
│   ├── lemmata-runs/           # Run Cards store, code hashing, and complex128 HDF5 slice adapter
│   ├── lemmata-verify/         # Verification gate, physics invariants, and Zotero/arXiv/CrossRef grounding
│   ├── lemmata-gc/             # Reference-aware cleanup, binary guard, and 14-day soft trash
│   ├── lemmata-hpc/            # Slurm/SSH bridge, sbatch linter, circuit breaker, and selective pull
│   ├── lemmata-upstream/       # Upstream Repo Radar CLI and swap planner
│   ├── lemmata-sidechat/       # Side-Chat Tree engine (backend library and MCP server)
│   └── lemmata-cli/            # Unified `lemmata` CLI, `lemmata-mcp`, and `lemmata view` server
├── vscode-extension/        # VS Code Visual Workbench (`lemmata.lemmata`)
├── plugins/lemmata/  # Unified Acpira schema-1 plugin
├── hooks/                   # Project safety hooks (gitignored binaries, NaN/Inf, conventions, backtracks)
├── templates/               # Project starter templates (`lemmata.yaml`, `conventions.yaml`, `srunx_cluster.toml`, LaTeX, Marimo)
├── scripts/                 # macOS installer, Linux server helper, bundle builder, `h5grove`, release readiness check
├── upstream/                # Upstream Repo Radar registry, health dashboard, and swap playbooks
├── docs/canons/             # Immutable UI/UX, backend workflow, and knowledge graph evaluation canons
├── docs/study/              # Historical 117-repository architecture study archive
├── evals/                   # Offline and live UI/agent evaluation suite
└── tests/                   # Offline pytest unit and integration suite
```

## Documentation and policies

- [ARCHITECTURE.md](ARCHITECTURE.md): System design, boundaries, deployment topology, and security controls.
- [CHANGELOG.md](CHANGELOG.md): Release history.
- [ROADMAP.md](ROADMAP.md): Maturity matrix and planned work.
- [CONTRIBUTING.md](CONTRIBUTING.md): Development setup and PR checks.
- [SECURITY.md](SECURITY.md): Security boundaries and vulnerability reporting.
- [LICENSE](LICENSE) and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md): MIT license and third-party notices.
