# Roadmap

`lemmata` tracks component maturity across four gates (`Unit`, `Live`, `UX`, `Dogfood`) and active release milestones.

## Four maturity gates

| Gate | Meaning |
|---|---|
| **Unit** | Backend contracts, parsers, security checks, and offline unit + MCP wire tests pass (`pytest`, `ruff`, `mypy`, `tsc`) |
| **Live** | Verified against real VS Code, standalone `lemmata view`, `h5grove`, optional Acpira (`v2.2.4`), Zotero, and Slurm SSH |
| **UX** | Inspected via automated Playwright + Chrome + offline `axe-core` checks across 320 px narrow panels and 1440 px Visual Workbench views in dark and light themes |
| **Dogfood** | Verified end-to-end in a fresh `lemmata init` physics project using natural prompts and isolated wheel installation |

## Component status matrix (`v0.4.0`)

| Area | Unit | Live | UX | Dogfood | Notes |
|---|:---:|:---:|:---:|:---:|---|
| Core contracts (`lemmata-core`) | Pass | Pass | N/A | Pass | Domain-neutral `general-physics` default, opt-in `superconducting-qubits` preset, `ClaimPriority`, `KnowledgeEdge.valence` bounds, curator metadata |
| Upstream Repo Radar (`lemmata-upstream`) | Pass | Pass | Pass | Pass | Bundled registry for wheel installs; integrated into `lemmata status` and `lemmata update` |
| Project init and packaging (`lemmata-cli`, root `lemmata`) | Pass | Pass | Pass | Pass | Installable root wheel and subpackage wheels with bundled templates, hooks, and plugins; opt-in `lemmata publish init` |
| Agent workflows (`AGENTS.md`, `plugins/lemmata`) | Pass | Pass | Pass | Pass | Domain-neutral physics guidance, black-box MCP organizer contract, silent binary guard |
| Unified Acpira plugin (`plugins/lemmata` `v0.4.0`) | Pass | Pass | Pass | Pass | Two 320 px tabs (`Compute`, `Knowledge`), offline KaTeX MathML, background curator scheduler |
| Side-chat plugin shims | Retired | Retired | Retired | Retired | Retired in `v0.3.0`; backend library remains in `packages/lemmata-sidechat` while tracking upstream `hotic/acpira#19` |
| Knowledge Map and organizer (`lemmata-kg`, `vscode-extension`) | Pass | Pass | Pass | Pass | Macro/Meso/Micro ELK semantic zoom, focus-cone dimming, Side Inspector, corpus survey, 12 structural audits, Stage-2 Cold Referee |
| Simulation runs and Compute Matrix (`lemmata-runs`, `workbench_service`) | Pass | Pass | Pass | Pass | Cached thumbnails, domain-safe label humanizer, WCAG AA 2D heatmaps, 1D parameter stepper, deduplicated `H5Web` links |
| Verification, literature, and cleanup (`lemmata-verify`, `lemmata-gc`) | Pass | Pass | Pass | Pass | Convergence checks, opt-in `scqubits` checks, read-only Zotero SQLite + rate-limited arXiv/CrossRef, two-phase reversible trash |
| Slurm SSH bridge (`lemmata-hpc`) | Pass | Pass | Pass | Pass | 1-RTT SSH stdin `.sbatch` submit, `#SBATCH` linter, SSH target validation, auth circuit breaker, selective pull-back |
| Visual Workbench extension (`vscode-extension/`) | Pass | Pass | Pass | Pass | Workspace trust gate, open-workspace URI confinement, realpath symlink confinement, `npm run package` `.vsix` build |
| Automated evals and release gate (`evals/`, `scripts/check_release_readiness.py`) | Pass | Pass | Pass | Pass | Offline harness evals, Playwright + `axe-core` checks, wheel install and release hygiene gate in CI |

## Completed milestones

- **v0.1.0.** Archived the 117-repository ecosystem study (`docs/study/`), built the nine workspace packages and MCP servers, and added Upstream Repo Radar.
- **v0.2.0.** Standardized on VS Code, refactored `lemmata init` around one `uv` environment with opt-in `lemmata publish init`, consolidated five plugins into `plugins/lemmata/`, and added `stack.yaml` lifecycle commands (`lemmata setup`, `lemmata status`, `lemmata update`).
- **v0.3.0.** Shipped the two-window split (320 px Acpira manager + wide VS Code Visual Workbench and `lemmata view` fallback), background Knowledge Curator, 1-RTT SSH stdin Slurm submission, selective pull-back, and Playwright + offline evaluation suites.
- **v0.4.0.** Added Macro/Meso/Micro semantic zoom, `ClaimPriority` narrative tiers, Living Knowledge Graph Organizer tools (`scan_research_corpus`, 12 deterministic audits, Cold Referee), unified installable wheel packaging with bundled assets, domain-neutral `general-physics` defaults, full security boundary hardening, MIT/third-party licensing, and GitHub Actions CI.

## Planned next milestones

- **v0.5.0. PyPI and VS Code Marketplace publishing.** Automate wheel publishing to PyPI and `.vsix` publishing to Open VSX and the VS Code Marketplace from Git tags.
- **v0.5.0. Additional domain presets.** Add opt-in `--domain` convention presets and non-qubit evaluation fixtures (condensed matter, high-energy theory, astrophysics, statistical mechanics).
- **v0.6.0. Pluggable runtime adapter factory.** Wire `lemmata.yaml` `adapters` selections to runtime factories for alternate simulation stores and cluster runners, and split `workbench_service.py` and `workbench_mcp.py` into smaller domain modules.
- **v0.6.0. Windows and Linux installer parity.** Add first-class PowerShell and Linux desktop setup helpers alongside `scripts/install_mac.sh` and `scripts/bootstrap_remote_server.sh`.
