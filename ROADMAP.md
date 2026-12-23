# Roadmap

Lemmata tracks component maturity across four gates (`Unit`, `Live`, `UX`, `Dogfood`) and active release milestones.

## Four maturity gates

| Gate | Meaning |
|---|---|
| **Unit** | Backend contracts, parsers, security checks, and offline unit and MCP wire tests pass (`pytest`, `ruff`, `mypy`, `tsc`) |
| **Live** | Verified against real VS Code, standalone `lemmata view`, `h5grove`, optional Acpira (`v2.2.4`), Zotero, and Slurm SSH |
| **UX** | Inspected via automated Playwright, Chrome, and offline `axe-core` checks across 320 px narrow panels and 1440 px Visual Workbench views in dark and light themes |
| **Dogfood** | Verified end-to-end in a fresh `lemmata init` physics project using natural prompts and isolated wheel installation |

## Component status matrix (`main`, post-`v0.4.0`)

| Area | Unit | Live | UX | Dogfood | Notes |
|---|:---:|:---:|:---:|:---:|---|
| Core contracts and shared utilities (`lemmata-core`) | Pass | Pass | N/A | Pass | Domain-neutral `general-physics` default, opt-in `superconducting-qubits` preset, `ClaimPriority`, `KnowledgeEdge.valence` bounds, consolidated `paths`, `codehash`, `write_guard`, `agent_runner`, and `telemetry` |
| Upstream Repo Radar (`lemmata-upstream`) | Pass | Pass | Pass | Pass | Bundled registry for wheel installs; integrated into `lemmata status` and `lemmata update` |
| Project init, CLI, and unified MCP (`lemmata-cli`, root `lemmata`) | Pass | Pass | Pass | Pass | Modular `service_*` and `mcp_*` packages, unified 13+1 tool `lemmata-mcp`, installable root and subpackage wheels with bundled assets, opt-in `lemmata publish init` |
| Telemetry and diagnostics (`lemmata-core`, `lemmata logs`) | Pass | Pass | N/A | Pass | Per-source JSONL tracing (`runtime`, `mcp`, `guard`, `curator`) and merged Acpira state and transcript inspection |
| Agent workflows (`AGENTS.md`, `plugins/lemmata`) | Pass | Pass | Pass | Pass | Domain-neutral physics guidance, black-box MCP organizer contract, silent binary guard, silent inline-quote prompt context |
| Unified Acpira plugin (`plugins/lemmata`) | Pass | Pass | Pass | Pass | Two 320 px tabs (`Compute`, `Knowledge`), statusbar launchers (`VS Code`, `Knowledge Map`, `Compute Matrix`), research frontier strip, archive reconciliation, offline KaTeX MathML |
| Side-chat package and legacy per-package MCP servers | Retired | Retired | Retired | Retired | Retired in `v0.3.0` and removed from the repository in favor of upstream `hotic/acpira#19` and unified `lemmata-mcp` |
| Knowledge Map and organizer (`lemmata-kg`, `vscode-extension`) | Pass | Pass | Pass | Pass | Macro, Meso, and Micro ELK semantic zoom, focus-cone dimming, card templates, Side Inspector, corpus survey, 12 structural audits, Stage-2 Cold Referee, compact inline quotes, `.research/events.jsonl` storage, `curated_by` ownership, and `change_batch` revert |
| Closed-loop research frontier and runner (`lemmata-kg`, `lemmata frontier`/`step`/`run`) | Pass | Pass | Pass | Pass | Deterministic verify and explore queues, context packets, bounded `step`/`supervised`/`autonomous` cycles, stripped-context independent verifier, optimistic concurrency guards |
| Simulation runs and Compute Matrix (`lemmata-runs`, `service_studies`, `service_inspectors`) | Pass | Pass | Pass | Pass | Three-tier data inspection: nD Explore curves, pinned 2D heatmaps and nD stepper, Run Inspector drawer, controlled intersection comparison, unified `.h5`/`.npz`/`.npy`/`.csv`/`.json` browser with `complex128` projections, `.lemmata/views/` declarative views, and AST-discovered on-demand Python and Marimo inspectors |
| Verification, literature, and cleanup (`lemmata-verify`, `lemmata-gc`) | Pass | Pass | Pass | Pass | Convergence checks, opt-in `scqubits` checks, read-only Zotero SQLite, rate-limited arXiv and CrossRef, two-phase reversible trash |
| Slurm SSH bridge (`lemmata-hpc`) | Pass | Pass | Pass | Pass | 1-RTT SSH stdin `.sbatch` submit, `#SBATCH` linter, SSH target validation, auth circuit breaker, selective pull-back |
| Visual Workbench extension (`vscode-extension/`) | Pass | Pass | Pass | Pass | Workspace trust gate, open-workspace URI confinement, realpath symlink confinement, per-file `Reveal in Knowledge Map`, multi-folder launchers, window placement controls, `.vsix` packaging |
| Automated evals and release gate (`evals/`, `scripts/check_release_readiness.py`) | Pass | Pass | Pass | Pass | Offline evaluation suite, Playwright and `axe-core` checks, user-facing terminology checks, wheel install and release hygiene gate in CI |

## Completed milestones

- **v0.1.0.** Archived the 117-repository ecosystem study (`docs/study/`), built the initial workspace packages and MCP servers, and added Upstream Repo Radar.
- **v0.2.0.** Standardized on VS Code, refactored `lemmata init` around one `uv` environment with opt-in `lemmata publish init`, consolidated five plugins into `plugins/lemmata/`, and added `stack.yaml` lifecycle commands (`lemmata setup`, `lemmata status`, `lemmata update`).
- **v0.3.0.** Shipped the two-window split (320 px Acpira manager and wide VS Code Visual Workbench with `lemmata view` fallback), background Knowledge Curator, 1-RTT SSH stdin Slurm submission, selective pull-back, and Playwright and offline evaluation suites.
- **v0.4.0.** Added Macro, Meso, and Micro semantic zoom, `ClaimPriority` narrative tiers, Living Knowledge Graph Organizer tools (`scan_research_corpus`, 12 deterministic audits, Cold Referee), unified installable wheel packaging with bundled assets, domain-neutral `general-physics` defaults, security boundary hardening, MIT and third-party licensing, and GitHub Actions CI.
- **Since v0.4.0 (on `main`).** Removed legacy per-package MCP servers and `lemmata-sidechat` (reducing the workspace to eight packages), split `workbench_service.py` and `workbench_mcp.py` into focused domain modules, shipped the deterministic research frontier and bounded `lemmata step`/`run` loop with fresh read-only verification, shipped three-tier physics data inspection (`dataset_browser.py`, `service_inspectors.py`, modular `compute/` views, `.lemmata/views/` declarative views, and AST-discovered on-demand Python and Marimo inspectors), added `lemmata logs` telemetry, added VS Code `Reveal in Knowledge Map` and multi-folder window placement controls, added compact inline Knowledge Map quotes with silent prompt context, moved the hash-chained event log to gitignored `.research/events.jsonl` with automated claim ownership and batch undo, and added Architecture Decision Records `0001`, `0002`, and `0003` under `docs/decisions/`.

## Planned next milestones

- **v0.5.0. PyPI and VS Code Marketplace publishing.** Automate wheel publishing to PyPI and `.vsix` publishing to Open VSX and the VS Code Marketplace from Git tags.
- **v0.5.0. Additional domain presets.** Add opt-in `--domain` convention presets and non-qubit evaluation fixtures (condensed matter, high-energy theory, astrophysics, statistical mechanics).
- **v0.6.0. Pluggable runtime adapter factory.** Wire `lemmata.yaml` `adapters` selections to runtime factories for alternate simulation stores and cluster runners.
- **v0.6.0. Windows and Linux installer parity.** Add first-class PowerShell and Linux desktop setup helpers alongside `scripts/install_mac.sh` and `scripts/bootstrap_remote_server.sh`.
