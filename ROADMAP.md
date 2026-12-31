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
| Knowledge Map and local state | Ownership, canonical `working`/`accepted` transitions, revision-pinned `ClaimCrosscheck`, derived 1-hop staleness (`waiting_on`, `editorial=True`), standalone `.tex`/`.pdf` rendering, multi-select batch and `LinkClaimsModal` flows, guarded proposals, reconciliation, batch recovery via `lemmata kg recover` and `recover_pending_batch`, and undo conflicts | Managed local writers cooperate. Arbitrary external editors are outside the transaction boundary. |
| Research frontier and loop | Selected witnesses, task-selected deadlines, failed attempts, context bounds, and local subprocess cleanup | Supervisor limits are distinct from independently submitted calculations. See [docs/research-loop.md](docs/research-loop.md). |
| Simulation runs and Compute & Data | Explicit point coverage, duplicate coordinates, finite contributors, empty selections, bounded array reads, and multi-select figure, run, dataset, and study comparisons | Real Chrome checks use synthetic temporary studies and the local built bundle. |
| Verification, literature, and cleanup | Numerical receipts, revision-bound review, local citation fixtures, and reversible cleanup | A passing check is not proposition support. Live citation services require separate observation. |
| Slurm SSH bridge | Managed admission, durable submission identity, injected scheduler responses, reconciliation, and interrupted transfer recovery | Local stand-ins and abrupt-process tests. Live Slurm and power-loss durability remain unobserved. |
| Release checks and evaluations | Offline evaluations, tracked-bundle equality, and exact local wheel installation | Deterministic checks do not establish live readiness. Missing external corpus fixtures are skips. |

The current test map and reproducible commands are in [tests/COVERAGE.md](tests/COVERAGE.md). The retired side-chat package and per-package MCP servers remain historical entries only.

## Completed milestones

- **v0.1.0.** Archived the 117-repository ecosystem study (`docs/study/`), built the initial workspace packages and MCP servers, and added Upstream Repo Radar.
- **v0.2.0.** Standardized on VS Code, refactored `lemmata init` around one `uv` environment with opt-in `lemmata publish init`, consolidated five plugins into `plugins/lemmata/`, and added `stack.yaml` lifecycle commands (`lemmata setup`, `lemmata status`, `lemmata update`).
- **v0.3.0.** Shipped the two-window split (320 px Acpira manager and wide VS Code Lemmata Workbench with `lemmata view` fallback), background Knowledge Curator, 1-RTT SSH stdin Slurm submission, selective pull-back, and Playwright and offline evaluation suites.
- **v0.4.0.** Added Macro, Meso, and Micro semantic zoom, `ClaimPriority` narrative tiers, Living Knowledge Graph Organizer tools (`scan_research_corpus`, 12 deterministic audits, Cold Referee), unified installable wheel packaging with bundled assets, domain-neutral `general-physics` defaults, security boundary hardening, MIT and third-party licensing, and GitHub Actions CI.
- **v0.5.0.** Consolidated Git-tracked project state under `lemmata/` (`config.yaml` v2, `conventions.yaml`, `BACKTRACKS.md`, `runs.jsonl`, `figures.jsonl`, `claims/`, `lenses/`, `receipts/`, `views/`, `contracts/`) and disposable local state under `.lemmata/` (ADR `0006`), split local vs tracked verification receipts, replaced vendored `hooks/` with packaged `lemmata hook` / `lemmata track` CLIs and `plugins/lemmata/run_hook.py`, stopped editing user-owned `AGENTS.md` and `.agents/hooks.json`, consolidated `lemmata-mcp` to 9+1 tools and modular `service_*`/`mcp_*` packages (retiring `lemmata-sidechat` and per-package MCP servers), shipped deterministic research frontier and bounded `lemmata step`/`run` loops with fresh read-only verification and `lemmata kg recover`, shipped Knowledge Map ADR `0004` and Compute & Data ADRs `0003`/`0005` with the editorial monograph and native VS Code chrome UI redesign, refined 320 px Acpira panels in Pure Acpira Sans, standardized user-facing product terminology, added structured Acpira `@` mentions, shared per-user VS Code Python registration, automated PyPI wheel publishing, the transmon readout demo and benchmark (`demos-and-benchmarks/transmon-readout/`), and ADRs `0001` through `0006`.
- **v0.5.1.** Improved Knowledge Map core claim contrast in dark and light themes by decoupling core styling tokens from `--vscode-focusBorder` and replacing baseline-shifted Unicode diamonds with vertically centered geometric `.wb-core-mark` badges.
- **v0.5.2.** Enforced plain sentence-case declarative claim titles and concise arrow handoff notes across prompts, schemas, curator, synthesizer, and `GraphStructureAudit` readability warnings, redesigned single-edge tooltips as plain directional sentences, replaced Causal Neighborhood badges in the Claim Inspector with a grouped **Connections** section (**Feeds into** / **Follows from**), and locked the host-native VS Code Editorial Monograph and Pure Acpira Sans sidebar design system in ADR `0007`.
- **v0.5.3.** Fixed the Knowledge Map `Auto` semantic zoom toggle so turning Auto off pins the current tier in place without moving the camera (falling back to pinned `Meso` on single-section filters), added directional connected-section highlighting (`incoming`, `outgoing`, `both`) in Macro view, and refined bundled and cross-section edge tooltips.
- **v0.6.0.** Unified canonical `working` and `accepted` claim statuses (with legacy `proposed`/`verified` boundary aliases) and blocked interactive agent auto-acceptance across all claim kinds, added revision-pinned `ClaimCrosscheck` tracking (`.lemmata/crosschecks.json`), derived 1-hop early-cutoff staleness (`waiting_on`, severity tiers, `editorial=True`), and standalone TikZ `.tex`/`.pdf` figure rendering, shipped Knowledge Map Select (`V`) / Hand (`H`/`Space`) marquee multi-select with `MapSelectionBar`, `LinkClaimsModal`, and 3-group context menu, added Compute & Data multi-select comparisons (3-up figures, run diffs and batch pinning, multi-dataset 1D overlays, study-vs-study comparisons), and accelerated backend and canvas responsiveness (`CSafeLoader`/`CSafeDumper` stat-keyed parsing cache, in-memory `accept_claim` with SQLite fingerprint sync, `FocusConeStore`, and ELK.js layout skip).
- **v0.6.1.** Redesigned the Knowledge Map `?` legend into a compact wrapping popover card (removing `Controls`, top-bar-redundant `Status`, and Macro edge splits), unified Macro incident edge and connected-section highlighting under a single brand accent color, and locked both rules in ADR `0008`.
- **v0.7.0.** Added the `lemmata-bridge` VS Code Remote-SSH Acpira relay companion, surfaced live compute progress on Knowledge Map claims with settled-claim `lemmata track --claim` warnings, rendered Markdown subheadings in claim Notes, kept the Compute & Data Studies sidebar explicitly toggled, added non-cascading 1-hop dead-premise staleness visibility for `working` claims (`working_premise_baselines`), inherited archive lineage under superseded/refuted premises, `remove: true` edge removal in `record_claims`, and aligned model/premise-revision prompt and curator guidance.
- **v0.7.1.** Canonicalized `draft` status and question-first sweeps across graph storage, MCP schemas, prompts, and Knowledge Map UI (`Draft` / `Open` badges), styled archived claims as Ghost Blueprint with dimmed archived edges, surfaced figure captions and self-contained readability checks, avoided creating `.lemmata/` in uninitialized workspaces, and standardized claim ID examples to `TOPIC-NN` (`MODEL-01`, `SPEC-02`).

## Planned next milestones

- **v0.8.0. VS Code Marketplace and Open VSX publishing.** Automate `.vsix` publishing to Open VSX and the VS Code Marketplace from Git tags alongside existing PyPI wheel publishing.
- **v0.8.0. Additional domain presets.** Add opt-in `--domain` convention presets and non-qubit evaluation fixtures (condensed matter, high-energy theory, astrophysics, statistical mechanics).
- **v0.8.0. Pluggable runtime adapter factory.** Wire `lemmata/config.yaml` `adapters` selections to runtime factories for alternate simulation stores and cluster runners.
- **v0.8.0. Windows and Linux installer parity.** Add first-class PowerShell and Linux desktop setup helpers alongside `scripts/install_mac.sh` and `scripts/bootstrap_remote_server.sh`.
