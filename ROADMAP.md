# Roadmap

Lemmata tracks component maturity across four gates (`Unit`, `Live`, `UX`, `Dogfood`) and active release milestones.

## Four maturity gates

| Gate | Meaning |
|---|---|
| **Unit** | Backend contracts, parsers, security checks, and offline unit and MCP wire tests pass (`pytest`, `ruff`, `mypy`, `tsc`) |
| **Live** | Verified against real VS Code, standalone `lemmata view`, `h5grove`, optional Acpira (`v2.2.4`), Zotero, and Slurm SSH |
| **UX** | Inspected via automated Playwright, Chrome, and offline `axe-core` checks across 320 px narrow panels and 1440 px Lemmata Workbench views in dark and light themes |
| **Dogfood** | Verified end-to-end in a fresh `lemmata init` physics project using natural prompts and isolated wheel installation |

## Development validation scope

The table records maintained checks and their boundaries. It is not a pass report for the current commit. Full-suite results, skipped cases, and exact revision evidence belong to the final validation report. Historical milestones below do not establish current native-client or remote-service readiness.

| Area | Maintained checks | Evidence boundary |
|---|---|---|
| Core contracts and shared utilities | Schema, conventions, configuration, and local process tests | Local fixtures. Process-group supervision is POSIX-only. |
| Upstream and installation | Endpoint-error fixtures, config preservation, exact local wheel origins, and bundled assets | Native loading, live upgrades, and Marketplace installation require separate observation. |
| CLI and unified MCP | CLI outcomes and real local stdio handshake, exact advertised names, clean EOF | 9 local tools plus optional `cluster_jobs` advertised only when configured. |
| Telemetry and diagnostics | Installation integrity, explicit activation states, and activity observations | Missing activation and expired activity do not establish success or completion. |
| Agent workflows | Scoped numerical review, source/evidence drift, rejection, and terminal checks with stand-ins | Native callbacks, hook loading, model behavior, and filesystem isolation are unobserved here. |
| Acpira plugin and VS Code extension | Manifest, runtime protocol, bridge, build, and confinement fixtures | These checks do not establish native activation or end-to-end desktop behavior. |
| Knowledge Map and local state | Ownership, guarded proposals, reconciliation, batch recovery via `lemmata kg recover` and `recover_pending_batch`, and undo conflicts | Managed local writers cooperate. Arbitrary external editors are outside the transaction boundary. |
| Research frontier and loop | Selected witnesses, task-selected deadlines, failed attempts, context bounds, and local subprocess cleanup | Supervisor limits are distinct from independently submitted calculations. See [docs/research-loop.md](docs/research-loop.md). |
| Simulation runs and Compute & Data | Explicit point coverage, duplicate coordinates, finite contributors, empty selections, and bounded array reads | Real Chrome checks use synthetic temporary studies and the local built bundle. |
| Verification, literature, and cleanup | Numerical receipts, revision-bound review, local citation fixtures, and reversible cleanup | A passing check is not proposition support. Live citation services require separate observation. |
| Slurm SSH bridge | Managed admission, durable submission identity, injected scheduler responses, reconciliation, and interrupted transfer recovery | Local stand-ins and abrupt-process tests. Live Slurm and power-loss durability remain unobserved. |
| Release checks and evaluations | Offline evaluations, tracked-bundle equality, and exact local wheel installation | Deterministic checks do not establish live readiness. Missing external corpus fixtures are skips. |

The current test map and reproducible commands are in [tests/COVERAGE.md](tests/COVERAGE.md). The retired side-chat package and per-package MCP servers remain historical entries only.

## Completed milestones

- **v0.1.0.** Archived the 117-repository ecosystem study (`docs/study/`), built the initial workspace packages and MCP servers, and added Upstream Repo Radar.
- **v0.2.0.** Standardized on VS Code, refactored `lemmata init` around one `uv` environment with opt-in `lemmata publish init`, consolidated five plugins into `plugins/lemmata/`, and added `stack.yaml` lifecycle commands (`lemmata setup`, `lemmata status`, `lemmata update`).
- **v0.3.0.** Shipped the two-window split (320 px Acpira manager and wide VS Code Lemmata Workbench with `lemmata view` fallback), background Knowledge Curator, 1-RTT SSH stdin Slurm submission, selective pull-back, and Playwright and offline evaluation suites.
- **v0.4.0.** Added Macro, Meso, and Micro semantic zoom, `ClaimPriority` narrative tiers, Living Knowledge Graph Organizer tools (`scan_research_corpus`, 12 deterministic audits, Cold Referee), unified installable wheel packaging with bundled assets, domain-neutral `general-physics` defaults, security boundary hardening, MIT and third-party licensing, and GitHub Actions CI.
- **Since v0.4.0 (on `main`).** Removed legacy per-package MCP servers and `lemmata-sidechat` (reducing the workspace to eight packages), consolidated `lemmata-mcp` to 9 local tools plus conditional `cluster_jobs`, split `workbench_service.py` and `workbench_mcp.py` into focused domain modules (`service_mentions.py` included), shipped the deterministic research frontier and bounded `lemmata step`/`run` loop with fresh read-only verification and `lemmata kg recover`, shipped three-tier physics data inspection (`dataset_browser.py`, `service_inspectors.py`, UI-pinned `.lemmata/views/` views, and AST-discovered on-demand Python and Marimo custom inspectors), shipped Knowledge Map ADR `0004` (four inferred Micro slide layouts, `Notes` heading, `Working`/`Accepted` labels with 1-click `Accept`, floating Expanded Slide, `Auto | Macro | Meso | Micro` semantic zoom with hysteresis and tuned defaults, forward causal section ordering, and archived `ZoomTransitionTuner`), shipped Compute & Data ADR `0005` (2 to 4 contextual tabs, default-closed floating drawers, provenance cross-linking, inline parameter and single-run provenance popovers, programmatic 2D/3D observable ranking, and plain-physics Study/Figure `Quote`), standardized user-facing product terminology (`Lemmata Workbench`, `Knowledge Map`, `Compute & Data`, `Proposed Change`, `Run Details`, `Run Script`, `Running` job badges), added structured Acpira `@` mentions (`claims`, `studies`, `figures`), active-session composer attachment quote routing, three adaptive narrow-width statusbar launchers, elapsed-timestamp tracker heartbeats, shared per-user VS Code Python interpreter registration, `lemmata logs` telemetry, `Reveal in Knowledge Map`, gitignored `.research/events.jsonl` with automated claim ownership and batch undo, the completed transmon readout demo and reference benchmark (`demos-and-benchmarks/transmon-readout/`), and Architecture Decision Records `0001` through `0005` under `docs/decisions/`.

## Planned next milestones

- **v0.5.0. PyPI and VS Code Marketplace publishing.** Automate wheel publishing to PyPI and `.vsix` publishing to Open VSX and the VS Code Marketplace from Git tags.
- **v0.5.0. Additional domain presets.** Add opt-in `--domain` convention presets and non-qubit evaluation fixtures (condensed matter, high-energy theory, astrophysics, statistical mechanics).
- **v0.6.0. Pluggable runtime adapter factory.** Wire `lemmata.yaml` `adapters` selections to runtime factories for alternate simulation stores and cluster runners.
- **v0.6.0. Windows and Linux installer parity.** Add first-class PowerShell and Linux desktop setup helpers alongside `scripts/install_mac.sh` and `scripts/bootstrap_remote_server.sh`.
