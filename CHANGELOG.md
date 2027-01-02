# Changelog

All notable changes to Lemmata are documented here.
See [ROADMAP.md](ROADMAP.md) for validation scope, maturity gates, and planned milestones.

## [Unreleased]

### Added
- **Native Antigravity plugin, lifecycle hooks, and `agy_cli` curation backend (`lemmata-cli`, `lemmata-core`, `lemmata-kg`, `plugins/lemmata`).**
  - Added automatic Antigravity plugin installation via `lemmata mcp-install` (`install_antigravity_plugin`) bundling `lemmata-mcp`, `physics_context.md`, skills, and `plugins/lemmata/agy_hooks.py` (`PreToolUse` binary/contract guards, `PostToolUse` Lab-Note curation triggers, and `PreInvocation` cold-start briefings and milestone checkpoints), alongside native `agy_cli` backend support for `lemmata curate` and `lemmata polish-figures` (`#7`, `#8`, `#9`, `#10`).
- **Lab Note and backtrack CLI commands (`lemmata-cli`, `lemmata-core`).**
  - Added `lemmata note` and `lemmata backtrack` CLI commands for structured Lab Note creation under `lemmata/notes/` and negative-result logging in `lemmata/BACKTRACKS.md` with flexible `--regime` parsing and optional milestone curation (`#8`, `#12`).
- **Three-medium presentation craft, enriched Curator inputs, and conservative Layer-1 prose checks (`lemmata-kg`, `lemmata-core`, `lemmata-verify`, `docs`).**
  - Locked [ADR 0010](docs/decisions/0010-three-medium-presentation-and-definition-closure.md), added the canonical standalone presentation playbook (`packages/lemmata-kg/src/lemmata_kg/prompts/presentation_craft.md`), enriched Curator Stage-B context with existing claim edges, compact conventions, and structural warnings, and added conservative Layer-1 checks for inline number-walls, undefined non-standard acronyms, and verbatim caption duplication (`#13`).

### Changed
- **Documentation and visual asset refresh (`README.md`, `docs/`, `vscode-extension/README.md`, `scripts/capture_doc_screenshots.py`).**
  - Added the figure-led **How Lemmata works** section and dark/light diagrams (`docs/assets/how-lemmata-works-*.png`), refreshed Workbench screenshots and diagrams for `Draft` status, Lab Note inspector links, and Plots-first Compute & Data with claim deep links, and synchronized CLI (`24` commands), host-parity, ADR (`0001`–`0010`), and workflow documentation.
- **CI parallelization (`.github/workflows/ci.yml`).**
  - Parallelized pytest runs with `pytest-xdist`, cached Playwright browsers, and ran UI evaluation fixtures concurrently.

### Fixed
- **Curator, run tracker, figure polish, and verification hardening (`lemmata-kg`, `lemmata-runs`, `lemmata-verify`, `lemmata-core`, `lemmata-cli`).**
  - Hardened Curator schema resilience, watermarks, async worker logs, `supersedes` direction (`new -> old`), preserved `refuted` status, provenance backfilling, `lemmata track` process-group teardown and signal forwarding, `plot_lint` gating, LaTeX normalization, and literature grounding (`#8`, `#9`, `#10`, `#11`, `#12`, `#13`).

## [0.9.0] - 2026-12-31

### Added
- **Two-layer tracked Lab Notes (`lemmata/notes/`) and ADR 0009 three-role workflow (`lemmata-core`, `lemmata-kg`, `lemmata-cli`, `vscode-extension`).**
  - Added Git-tracked free-form Lab Notes under `lemmata/notes/` (`lemmata_kg.notes`) with SHA-256 change tracking, automatic `role="lab_note"` artifact inference, and first-priority **Lab note** links in the Knowledge Map inspector.
  - Upgraded the non-blocking **Background Knowledge Curator** (Graph & Prose Mode) to run on capable models (`sonnet` + `reasoning_effort="medium"` / inherited Acpira active model / Codex CLI with OpenAI strict JSON Schema support), ingest `lemmata/notes/*.md` alongside runs, receipts, and figures, support `EdgeProposalDelta(remove=True)` and automatic retirement of unprotected `supersedes` targets, enforce orphan-free question linking, connected core spines, and acyclic cluster dependencies, and preserve human edits via Knowledge PRs.
- **Two-speed live monitoring and cross-host milestone curation (`lemmata-kg`, `lemmata-cli`, `lemmata-runs`, `plugins/lemmata`, `vscode-extension`).**
  - Added single-flight debounced milestone curation (`lemmata curate [--async] [--wait-debounce]`, `lemmata track` run-exit hook with `--no-curate` opt-out, Acpira milestone watcher / Slurm poll completion, and bounded frontier cycle curation).
  - Added top-bar live compute pulse indicator in the Knowledge Map for unlinked active sweeps so human researchers monitor progress in real time without pre-creating claims.
- **Deterministic plot linter and Visual-Polish Mode Figure Presenter (`lemmata-verify`, `lemmata-kg`, `lemmata-cli`, `plugins/lemmata`).**
  - Added AST/regex plot linting (`lemmata_verify.plot_lint`) checking mixed/twin y-axes, raw code identifiers (with zero LaTeX `$...$` false positives), shared multi-claim mosaics, and missing captions, wired into `log_study_run` and `GraphStructureAudit`.
  - Shipped Visual-Polish Mode (`lemmata polish-figures`, `plugins/lemmata/skills/lemmata/figure-polish.md`, `figure_polish_mode` supporting `off | on_lint | always` defaulting to `always` after transmon A/B evidence) guarded by SHA-256 data/contract/solver immutability verification so figures are regenerated strictly via `--plot-only`.
- **External benchmarks harness split (`benchmarks/`, `demos/`).**
  - Split the transmon walkthrough demo into `demos/transmon-readout/` and added the isolated external physics benchmark harness scaffold under `benchmarks/`.

### Changed
- **Role-scoped natural-prose prompts, skills, and canon reconciliation (`plugins/lemmata`, `lemmata-cli`, `docs`, `evals`).**
  - Rewrote `physics_context.md`, `SKILL.md`, and `corpus.md` into clean role-scoped natural prose (separating Researcher physics focus from delegated Curator/Presenter craft), slimmed MCP tool docstrings, and reconciled cross-canon/ADR alignment (`HARNESS_CANON`, `KG_ORG_CANON`, `UI_UX_CANON`, ADRs `0003`–`0007`).
  - Added Tier-2 ADR 0009 workflow scenarios (`W1`–`W3`) and refined zero-jargon checks in `evals/run_live_evals.py` to permit Markdown links to tracked `lemmata/` research artifacts while blocking hidden `.lemmata/` and harness-plumbing narration.

## [0.8.1] - 2026-12-31

### Added
- **Interactive 3D scatter views (`scatter3d`), Plots-first Compute & Data, and claim deep links (`vscode-extension`, `lemmata-cli`, `lemmata-core`).**
  - Added interactive 3D scatter views (`scatter3d`) with hardened wheel zoom, parsing, and projections in Compute & Data (`#4`).
  - Shipped Plots-first Compute & Data layout, claim deep links between Knowledge Map and Compute & Data, and concurrent HDF5 ownership tracking (`#5`).
- **Agent Workflow & Prompt Design Canon and ADR 0009 (`docs`).**
  - Added immutable [docs/canons/AGENT_WORKFLOW_CANON.md](docs/canons/AGENT_WORKFLOW_CANON.md) and [docs/decisions/0009-agent-workflow-role-separation-and-prompt-design.md](docs/decisions/0009-agent-workflow-role-separation-and-prompt-design.md) locking three-role scientific separation (`Researcher`, `Verifier`, two-mode `Curator / Presenter`), Git-tracked `lemmata/notes/` Lab Notes vs. `lemmata/claims/` slides, two-speed live human monitoring, and performance-first role-scoped prompt design.

### Fixed
- **Ambient convention-drift hooks on uninitialized workspaces (`lemmata-core`).**
  - Gated implicit `after-turn` and `before-edit` checks in `lemmata_core.hooks.check_conventions` on tracked `lemmata/` workspace markers (`is_lemmata_research_workspace`) so non-research repositories no longer emit false-positive convention drift warnings while preserving binary-deletion guards, fail-closed payload checks, and explicit CLI invocations.

## [0.8.0] - 2026-12-31

### Changed
- **Slide-per-step claim granularity, multi-claim question resolution, and single-quantity y-axis plotting (`plugins/lemmata`, `lemmata-cli`, `lemmata-kg`, `docs`).**
  - Replaced `1 focused panel/claim` across `physics_context.md`, `SKILL.md`, `corpus.md`, and `log_study_run` with dedicated figure(s) per claim enforcing one quantity and unit per y-axis (using stacked coupled subplots instead of mixed-unit or twin y-axes while preserving the ban on multi-claim mosaics and shared PNGs).
  - Updated `physics_context.md`, `SKILL.md`, `corpus.md`, `record_claims`, the background Knowledge Curator, and `docs/verification-review.md` to treat each claim as one atomic slide (sharing `run_id` and `receipt_id` when a sweep yields multiple steps) and define three `question` resolution modes: promote single-step findings in place, decompose multi-step or parallel answers into linked claims that close the `question` as a promoted capstone (`depends_on`) or via `supersedes`, and keep still-unresolved umbrella questions open and linked.
  - Added behavioral unit tests in `tests/test_mcp_prompt_lean.py` verifying multi-step capstone promotion, parallel `supersedes` retirement, and open umbrella preservation with shared receipts inside all prompt and MCP byte budgets.

## [0.7.1] - 2026-12-31

### Added
- **Canonical `draft` status, question-first sweeps, and Ghost Blueprint archived styling (`lemmata-kg`, `lemmata-cli`, `lemmata-runs`, `vscode-extension`, `plugins/lemmata`).**
  - Canonicalized `draft` claim status (preserving `working`/`proposed` compatibility aliases) and updated prompts, MCP schemas, and Knowledge Map / Acpira views to present `Draft` claims and `Open` questions cleanly while opening `question` cards before planned sweeps.
  - Styled archived claims in the Knowledge Map with Ghost Blueprint surfaces and dimmed incident archived edges.
- **Figure captions and self-contained readability guidance (`vscode-extension`, `lemmata-kg`, `lemmata-cli`, `plugins/lemmata`).**
  - Surfaced figure captions across Knowledge Map views, tightened self-contained readability checks (`uncaptioned_figure_claim_ids`), and aligned prompts, curator, and synthesizer guidance on defining shorthand and avoiding raw code identifiers in prose.

### Changed
- **Claim ID examples (`lemmata-cli`, `lemmata-kg`, `lemmata-runs`, `plugins/lemmata`, `docs`).**
  - Standardized claim ID examples across MCP schemas, skill references, validation hints, and documentation to the topic-tag + number form (`MODEL-01`, `SPEC-02`, `CONV-01`).

### Fixed
- **Uninitialized workspace guard (`plugins/lemmata`, `lemmata-kg`, `lemmata-cli`).**
  - Prevented plugin activity tracking and CLI helpers from creating `.lemmata/` directories inside uninitialized workspaces.

## [0.7.0] - 2026-12-30

### Added
- **Model, initial-condition, and premise-revision handling (`lemmata-kg`, `lemmata-cli`, `plugins/lemmata`).**
  - Added baseline-tracked 1-hop `direct`/`hard` staleness visibility (`working_premise_baselines`) for active non-question `working` claims whose immediate hard dependency (`depends_on`, `assumes`, `derived_from`, `valid_in`, `visualizes`) transitions to a terminal invalidated status (`superseded`, `refuted`, `quarantined`), surfacing newly invalidated drafts in `record_claims` `claim_effects` while keeping soft upstream edits, `stale` flags, solver/conventions edits, and deeper `working` claims strictly cascade-free.
  - Extended `GraphStructureAudit` archive-lineage checks so archived claims tracing along hard prerequisites through retired nodes to a `supersedes`/`refutes`-lined root inherit valid archive lineage.
  - Added `remove: true` edge-removal support on `record_claims` edges (routing protected-claim removals safely to Knowledge PR proposals) and aligned agent prompts, skills, and background curator guidance for model/premise revisions.
- **Local UI VS Code Acpira Bridge companion & Remote-SSH relay (`vscode-extension`, `lemmata-cli`, `plugins/lemmata`).**
  - Added the `lemmata-bridge` UI-side companion extension, Remote-SSH Acpira quoting, cross-check, and focus relay with fallback toasts, and unified packaging/installer checks.
- **Live compute visibility on Knowledge Map claims and Markdown subheadings in claim Notes (`vscode-extension`, `lemmata-cli`, `lemmata-runs`, `plugins/lemmata`).**
  - Surfaced live local run progress on linked claims in the Knowledge Map, added settled-claim warnings on `lemmata track --claim`, and rendered Markdown subheadings cleanly inside claim Notes while skipping them in slide takeaways.

### Fixed
- **Knowledge Map keyboard selection & Compute Matrix Studies sidebar (`vscode-extension`, `lemmata-cli`).**
  - Prevented `Cmd/Ctrl+A` from selecting raw page text on the Knowledge Map canvas.
  - Kept the Compute & Data Studies sidebar pinned open across study selection and comparison actions so toggling the Studies rail controls its visibility explicitly.

## [0.6.1] - 2026-12-30

### Changed
- **Compact Knowledge Map legend and unified Macro edge highlighting (`vscode-extension`, `lemmata-cli`).**
  - Redesigned the Knowledge Map `?` legend into a compact, wrapping popover card that fits cleanly in narrow panes without horizontal clipping, removing the redundant `Controls` and `Status` sections (already shown in the dock tooltips and top status filter bar).
  - Removed the outgoing vs. incoming edge color split in Macro view so all incident cross-section edges and connected neighbor section cards highlight uniformly in brand accent color, and removed the `Outgoing`/`Incoming` entries from the Macro legend.

## [0.6.0] - 2026-12-29

### Added
- **Multi-select and batch operations across Knowledge Map and Compute & Data (`vscode-extension`, `lemmata-cli`, `lemmata-kg`, `plugins/lemmata`).**
  - Added Select (`V`) and Hand (`H` / `Space` pan) canvas drag modes, rubber-band marquee selection, a floating batch selection bar (`MapSelectionBar`), and a two-claim manual linking modal (`LinkClaimsModal`) supporting batch accept, stale marking, section moves, role updates, deletion, cross-checking, and Macro section merges.
  - Added multi-select workflows in Compute & Data for 3-up figure gallery comparisons, run diffs and batch pinning, multi-dataset 1D overlays, and study-vs-study comparisons with batch pin and archive actions.
- **Unified claim status, cross-check tracking, derived staleness, and standalone TeX figure rendering (`lemmata-kg`, `lemmata-cli`, `vscode-extension`, `plugins/lemmata`).**
  - Unified claim status and cross-check states, derived direct and indirect waiting-on staleness propagation, and added standalone TikZ `.tex` figure rendering.

### Fixed
- **Knowledge Map marquee drag smoothness and drag-start handling (`vscode-extension`, `lemmata-cli`).**
  - Decoupled live marquee preview from committed selection and stabilized React Flow node and edge references across selection changes so edges, section boxes, claim cards, and the Claim Inspector no longer flash or unmount mid-drag.
  - Enabled starting a marquee drag directly from any clickable canvas item (edges, edge labels, section headers and buttons, claim cards, micro figures, and macro cards) while suppressing post-drag clicks and native drag-starts and preserving normal short clicks.

### Performance
- **Knowledge Map responsiveness and fast claim acceptance (`lemmata-kg`, `lemmata-runs`, `lemmata-cli`, `vscode-extension`).**
  - Switched claim Markdown YAML parsing and dumping to `CSafeLoader` / `CSafeDumper` with stat-keyed `parse_claim_file` caching, kept `accept_claim` in-memory with synchronized SQLite fingerprints, cached initialized `LemmataRunStore` SQLite WAL inodes, and cached normalized artifact paths.
  - Skipped redundant `workbench.overview` fetches on Knowledge Map mutations, applied server-confirmed accept state and toast feedback immediately while syncing `kg.graph` in the background, skipped ELK.js re-layouts when layout geometry is unchanged, moved hover and focus state to selective `useSyncExternalStore` subscriptions (`FocusConeStore`), stabilized React Flow callbacks, and cached `MathText` parsing and KaTeX output.

## [0.5.3] - 2026-12-28

### Fixed
- **Knowledge Map `Auto` semantic zoom toggle (`vscode-extension`, `lemmata-cli`).**
  - Fixed the zoom dock `Auto` button so clicking it while active turns Auto off and pins the current zoom tier (`Macro`, `Meso`, or `Micro`) in place without moving the camera, while clicking it again re-enables automatic zoom transitions.
  - Preserved pinned mode when a single-section filter removes `Macro` (falling back to pinned `Meso` instead of silently re-enabling `Auto`).

### Changed
- **Knowledge Map Macro highlighting, edge tooltips, and docs (`vscode-extension`, `lemmata-cli`, `docs`).**
  - Added directional connected-section highlighting (`incoming`, `outgoing`, `both`) in Macro view and refined bundled and cross-section edge tooltips with section headings, relation tags, and clean `From` / `To` endpoint rows.
  - Updated `README.md`, `vscode-extension/README.md`, and hero overview diagrams to highlight live local and Slurm sweep monitoring.

## [0.5.2] - 2026-12-28

### Changed
- **Plain-language claim titles, concise arrow handoffs, and clearer Knowledge Map links (`plugins/lemmata`, `lemmata-cli`, `lemmata-kg`, `vscode-extension`).**
  - Updated live agent context (`physics_context.md`), skills (`SKILL.md`, `corpus.md`), MCP schemas (`record_claims`), background curator, and editorial synthesizer prompts to require plain sentence-case declarative titles (`Subject + verb`, `<= 68` chars) stating each claim's result or logical role — avoiding imperative meta-verbs (`Prove/Show/Define...`), Title-Case noun stacks, and `"method and result"` `"and"` bundles — while keeping arrow notes blank by default or `<= 10` plain words describing what passes across the link.
  - Extended `GraphStructureAudit` and inline `structural_warnings` in `lemmata-kg` with soft readability checks for long active supporting titles (`long_supporting_title_ids`), Title-Case `"and"` bundles (`compound_title_ids`), imperative meta-verb openings (`meta_verb_title_ids`), and verbose or multi-sentence edge notes (`verbose_edge_notes`).
  - Redesigned single-edge tooltips on the Knowledge Map to read as plain directional sentences (`L-02 yields L-03`, `L-01 is required by L-02`), collapsing to a compact single-line pill when unannotated, omitting redundant repeated full titles on adjacent intra-section arrows, and displaying compact two-row ID endpoints only on cross-section arrows.
  - Replaced the inspector's ambiguous Causal Neighborhood badges with a **Connections** section grouped into **Feeds into** and **Follows from**, showing explicit directional relations (`C-05 depends on C-01`, `L-06 yields C-05`) and optional short handoff notes on each neighbor row.

## [0.5.1] - 2026-12-28

### Fixed
- **Knowledge Map core claim prominence and badge alignment (`vscode-extension`, `lemmata-cli`).**
  - Decoupled core claim styling tokens (`--prio-core-accent`, `--prio-core-card-surface`, `--prio-core-border`, `--prio-core-bg`) from `--vscode-focusBorder` so core cards remain clearly highlighted in dark themes (such as One Dark) where `focusBorder` is muted slate grey.
  - Restored elevated core card contrast in both dark and light modes (subtle neutral surface lift, `1.5px` cobalt frame, `3.5px` left edge, drop shadow, and solid `◆ #N` pill) while preserving status colors on the left edge for Working (`proposed`, gray), Stale (amber), Refuted (red), and Superseded/Quarantined core claims.
  - Replaced the baseline-shifted Unicode `◆` character in core card and inspector badges with the vertically centered geometric `.wb-core-mark` diamond.

## [0.5.0] - 2026-12-28

### Workspace layout and CLI hooks (ADR `0006`)

- Consolidated all Git-tracked Lemmata workspace files under `lemmata/` (`config.yaml` schema v2, `conventions.yaml`, `BACKTRACKS.md`, `runs.jsonl`, `figures.jsonl`, `claims/`, `lenses/`, `receipts/`, `views/`, `contracts/`) and all gitignored disposable caches under `.lemmata/`.
- Split verification receipts across local `.lemmata/receipts/` (raw and failed attempts) and tracked `lemmata/receipts/` (passing receipts promoted with `0644` permissions on claim commit or proposal apply). `load_workspace_receipts()` reads both directories so fresh clones preserve claim verification while newer local failures still override older tracked passes.
- Replaced vendored per-repo `hooks/` scripts with packaged `lemmata_core.hooks` and `lemmata_runs.track_run`, exposed via `lemmata track` (resolving workspace `.venv` Python automatically) and `lemmata hook <before-prompt|before-edit|after-turn|guard-binaries|check-conventions>`.
- Stopped `lemmata init` from creating or modifying user-owned `AGENTS.md`, `.agents/hooks.json`, or `hooks/`. Acpira enforces `beforeEdit` and `afterTurn` (`rounds: 2`) directly through `plugins/lemmata/run_hook.py` and runs numeric range backtrack matching in `service_hooks.py`.
- Upgraded read-only contract protection in `write_guard.py` and `plugins/lemmata/guard_hook.py` to multi-segment prefix matching for `lemmata/contracts/`, moved pinned Study Views from `.lemmata/views/` into tracked `lemmata/views/`, and migrated `demos-and-benchmarks/transmon-readout/demo/` to the consolidated layout.

### VS Code

- The extension installer sets up one shared per-user Python environment (`~/.local/share/lemmata/vscode-python`, launched in isolated `-I` mode). Open saved Knowledge Maps and Compute Matrices without installing Lemmata in each project. An explicit `lemmata.pythonPath` still takes priority.

### Maintenance validation

- Automated numeric writes retain `proposed` status (displayed as `Working`) and selected evidence after checks. Independent review assesses the exact statement, observable, regime, and current evidence before publication. Local analytical and assumption grounding rules remain unchanged.
- Managed graph writes compare current claim revisions. Interrupted prepared claim batches expose `lemmata kg recover [--inspect]` and the `KnowledgeGraphEngine.recover_pending_batch` API for inspection and conflict-aware resumption of saved effects.
- Compute Matrix coverage requires explicit complete point assessments. Empty selections stay empty, duplicate coordinates remain visible, and heatmap means identify finite contributors. Malformed array headers return bounded inspection errors.
- Plugin diagnostics separate clean installation from absent, invalid, unreadable, disabled, pending, and active states. Upstream endpoint failures remain visible. Local wheel checks verify exact built artifacts and bundled resources.
- Terminal research loops use task-selected budgets (`--cycle-timeout-seconds` and `--max-wall-seconds`), shared worker/reviewer deadlines, explicit failed-attempt outcomes, and bounded output. Local POSIX supervision does not own independently submitted remote jobs.
- Managed cluster submissions persist intent and selected admission policy before dispatch. Uncertain submissions retain their capacity reservation; per-job completion and transfer state preserve cluster identity. Staged transfer publication supports explicit conflict-aware recovery.
- Reference validation descriptions distinguish deterministic fixtures and browser evidence from unobserved native clients, live models, and remote services. Final integrated counts belong to the validation report. CI runs both data browser suites and the two synthetic UI fixtures; release packaging follows frontend build and bundle comparison.

### Added
- **Knowledge Map slide model, semantic zoom, and epistemic sign-off (ADR `0004`, `vscode-extension`, `lemmata-cli`, `plugins/lemmata`).**
  - Inferred four Micro slide layouts (Figure, Equation, Metric/Contrast, Statement/Question) programmatically with snug card heights, zero mid-sentence truncation, a floating side-by-side `ExpandedSlideView`, and the `Notes` heading across both `ClaimInspector` and `ExpandedSlideView`.
  - Restored and tuned `Auto | Macro | Meso | Micro` semantic zoom with hysteresis, added forward causal section ordering, default-off minimap with `?` legend popover, `Working` (`proposed`) and `Accepted` (`verified`) display labels with 1-click `Accept` (`kg.accept_claim`), and an archived `ZoomTransitionTuner` dev overlay hidden by default (`Alt+Shift+Z`).
- **Unified Compute and Data Workbench UI and three-tier inspection (ADRs `0003` and `0005`, `lemmata-core`, `lemmata-runs`, `lemmata-cli`, `vscode-extension`).**
  - **Contextual UI and floating drawers.** Consolidated the Compute Matrix into 2 to 4 contextual tabs (`Overview`, `Data`, conditional `Runs` hidden on healthy single-run studies, and conditional `Sweep` with `1D Curve` and `2D Heatmap` switcher), default-closed floating flyout drawers (`Studies`, `Datasets`, right-edge `RunInspectorDrawer`), inline parameter popovers (`+N more`, `+N numerical`), a single-run provenance popover on the `Passed` / `Converged` badge, provenance cross-linking of figures back to parent `.h5` studies, and plain-physics `Quote` on studies and figures.
  - **Tier 1 programmatic `Data` browser.** Added `dataset_browser.py` for `.h5`, `.hdf5`, `.npz`, `.npy` (`allow_pickle=False`), `.csv`, `.tsv`, and `.json` with programmatic 2D/3D observable ranking, `Swap X/Y` transpose, native `complex128` projections, shared `compare_runcards_intersection` in `lemmata_runs.store`, and `Open in H5Web` inside `Data`.
  - **Tier 2 UI-pinned views.** Added `StudyViewSpec` discovery from `.lemmata/views/`, `studies/views/`, and `RunCard.custom_views`, rendered under `Pinned Views` in `Overview`, with `studies.save_view` and `studies.delete_view` RPCs for user-initiated UI pinning (no agent-authored YAML view specs).
  - **Tier 3 custom Python and Marimo inspectors.** Added zero-execution `ast.parse` discovery of `inspectors/*.py` and `RunCard.inspectors`, Marimo launch cards in `Overview`, and explicit on-demand bounded subprocess execution via `studies.run_inspector` returning typed `InspectorCard` items (`markdown`, `metrics`, `table`, `curve`, `heatmap`, `figure`) with workspace-confined figure URI rewriting.
- **Structured Acpira mentions, active-session quote routing, narrow launchers, and tracker heartbeats (`lemmata-cli`, `lemmata-kg`, `plugins/lemmata`).**
  - Added `service_mentions.py` (`mentions.search` and `mentions.resolve` RPCs) exposing live workspace `claims`, `studies`, and `figures` to Acpira `@` mentions.
  - Routed structured composer attachment quotes (`ui_composer`) to the active session matching the exact or nested workspace while skipping archived and trashed sessions.
  - Shipped three explicit Acpira statusbar launchers (`VS Code`, `Knowledge Map`, `Compute Matrix`) that adapt to narrow widths, plus elapsed-timestamp tracker heartbeats (`updated_at` in `lemmata_kg/activity.py`, `service_studies.py`, and 60-second active-tool refreshes in `runtime.py`).
- **Completed transmon readout demo and curated benchmark (`demos-and-benchmarks/transmon-readout/`).** Bundled the completed Trial 8 workspace (`demo/`), the curated reference solution combining Trials 9 and 11 (`benchmark/`), offline HTML readers, and the 100-point scoring rubric.
- **Closed-loop research frontier and runner (`lemmata-kg`, `lemmata-cli`).** Added `compute_research_frontier`, `build_context_packet`, preflight claim recall, a bounded idempotent research loop (`loop.py`) with a stripped-context independent verifier, and the `lemmata frontier`, `lemmata step`, and `lemmata run` CLI commands.
- **Per-source telemetry and log inspection (`lemmata-core`, `lemmata-cli`).** Added structured JSONL tracing (`runtime`, `mcp`, `guard`, `curator`) and the `lemmata logs` command with optional Acpira plugin state, session transcript, and `engine.log` diagnostics.
- **Optimistic concurrency and research frontier UI (`lemmata-cli`, `plugins/lemmata`, `vscode-extension`).** Added `expected_event_seq` and `expected_semantic_sha256` write guards on knowledge updates and surfaced the research frontier strip across Acpira and VS Code knowledge panels.
- **VS Code navigation and multi-folder launchers (`vscode-extension`, `lemmata-cli`).** Added per-file `Reveal in Knowledge Map` (`ClaimFileIndex`), the `Ctrl+Alt+K` / `Cmd+Alt+K` shortcut, standalone-window commands (`lemmata.openKnowledgeMapNewWindow`, `lemmata.openComputeMatrixNewWindow`), and session archive reconciliation.
- **Architecture Decision Records and storage workflow (`docs/decisions/`, `lemmata-kg`, `lemmata-cli`).** Added append-only ADRs `0001` (keeping the four-kind claim ontology), `0002` (moving the event log to gitignored `.research/events.jsonl` with `file_lock` and idempotent migration from `knowledge/events.jsonl`), `0003` (three-tier physics data inspection), `0004` (Knowledge Map slide model and semantic zoom), and `0005` (Compute Matrix unified UI and Acpira launchers), plus explicit automated claim ownership (`curated_by in {"curator", "agent"}`), `change_batch` multi-claim undo with post-edit hash conflict checks in `revert_change()`, `lemmata doctor` legacy event-log diagnostics, and local `.git/info/exclude` workflow support for shared or Overleaf repositories.
- **Documentation and release hygiene checks (`scripts/`).** Added CI enforcement blocking uppercase two-letter shorthand for "knowledge graph" in user-facing UI, docs, and templates (`scripts/check_release_readiness.py`), plus deterministic VS Code-chrome screenshot generation (`scripts/capture_doc_screenshots.py`) and dark and light documentation screenshots under `docs/assets/`.

### Changed
- **Consolidated `lemmata-mcp` to 9+1 tools and modularized CLI services (`lemmata-cli`, `lemmata-core`).** Consolidated `lemmata-mcp` to 9 local tools (`verify_physics`, `ground_citation`, `safe_cleanup`, `log_study_run`, `inspect_studies`, `record_claims`, `survey_research_corpus`, `query_knowledge`, `propose_knowledge_refactor`) plus conditional `cluster_jobs`, removed `save_view` from `inspect_studies`, split `workbench_service.py` and `workbench_mcp.py` into focused domain modules (`service_base`, `service_studies`, `service_inspectors`, `service_knowledge`, `service_mentions`, `service_cluster`, `service_hooks`, `service_formatting`, `mcp_verify`, `mcp_compute`, `mcp_knowledge`, `mcp_schemas`), and consolidated shared helpers (`paths`, `codehash`, `write_guard`, `agent_runner`) in `lemmata-core`.
- **Clean claim frontmatter (`lemmata-kg`).** Omitted unset or default canvas layout fields (`layout_x`, `layout_y`, `color`, `pinned_layout`, `cluster`) when writing `knowledge/claims/*.md` while continuing to parse them on read.
- **Stack manifest and documentation alignment (`stack.yaml`, public docs, swap playbooks).** Removed retired `lemmata-*-mcp` executables from `stack.yaml`, updated `README.md` around the [Acpira](https://github.com/hotic/acpira) + VS Code workflow and standalone MCP parity, replaced fragile raw TeX captions with Unicode math, and aligned `vscode-extension/README.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/install-agent.md`, `evals/README.md`, and `upstream/swap-playbooks/` with `main`.

### Fixed
- **Receipt portability, DOI citation grounding, figure captions, and run heartbeat TTL (`lemmata-core`, `lemmata-verify`, `lemmata-kg`, `lemmata-cli`).** Stored workspace-relative convention paths on new verification receipts with portable fallback validation for legacy absolute paths, preserved Crossref DOIs on claim artifacts as grounded citations, propagated figure captions through `log_study_run` and study payloads, and aligned run progress staleness with a 120-second heartbeat TTL.
- **Acpira Compute panel reference error (`plugins/lemmata/ui/compute_panel.tsx`).** Replaced the undefined `clusterStatus` reference with `clusterData` in the cluster status header.
- **Compute Matrix diff table names and Data Browser switching (`vscode-extension/webview/`).** Restored real run names in the changed-only diff table and prevented stale dataset slice requests when switching between files in the Data Browser.

### Removed
- **Retired legacy MCP servers and side-chat package.** Removed `packages/lemmata-sidechat/` and per-package MCP server entrypoints in favor of the unified `lemmata-mcp` server and upstream Acpira side-chat support.

## [0.4.0] - 2026-12-20

### External release readiness, generalization, and security hardening
- **Unified packaging and bundled wheel assets (`pyproject.toml`, `hatch_build.py`, `lemmata-cli`, `lemmata-upstream`).**
  - Made root `pyproject.toml` a self-contained Hatchling-built `lemmata` distribution (`0.4.0`, PEP 639 `license = "MIT"`) installable via `uv tool install`, `pip install`, or `uv sync`, and synchronized workspace packages and extension manifests to `0.4.0`.
  - Bundled `templates/`, `hooks/`, `plugins/lemmata/`, `stack.yaml`, `scripts/h5grove_server.py`, and `upstream/registry.yaml` into wheels so `lemmata init`, `lemmata publish init`, `lemmata install-plugins`, `lemmata upstream`, `lemmata status`, and `lemmata h5serve` work outside a git checkout.
  - Added root `LICENSE`, `THIRD_PARTY_LICENSES.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `.github/workflows/ci.yml`, `scripts/check_release_readiness.py`, and `esbuild --legal-comments=linked` license preservation on built JS bundles.
- **Domain and infrastructure generalization.**
  - Removed personal lab hostnames, institutional cluster names, local filesystem paths, and non-public model defaults across CLI diagnostics, templates, HPC presets, UI headers, and benchmarks.
  - Switched `lemmata init`, `LemmataConfig`, `ConventionLock`, `templates/conventions.yaml`, `templates/paper_main.tex`, `templates/BACKTRACKS.md`, and `templates/srunx_cluster.toml` to domain-neutral `general-physics` defaults while keeping `--domain superconducting-qubits` as an opt-in preset.
  - Scoped `scqubits` dispersive-shift pitfall checks in `lemmata-verify` to superconducting-qubit conventions, stopped bare `_half` and `_zero` suffixes from rewriting general physics variables as magnetic flux, expanded general physics unit recognition, and enabled cross-platform scroll-wheel zoom in Knowledge Map.
- **Security boundary hardening.**
  - Added strict SSH target validation (`validate_ssh_target`) and `--` separators across `lemmata-hpc`, `WorkbenchService`, and `scripts/bootstrap_remote_server.sh`.
  - Enforced `vscode.workspace.isTrusted`, open-workspace URI confinement, and `fs.realpathSync` symlink confinement in `vscode-extension/`, and added `npm run package` (`.vsix`) support.
  - Hardened `lemmata view` with CSP sandboxing on workspace `.html`, `.xml`, and `.svg` files, `.env`, `.git`, and key blocking on `/api/file`, loopback `Host` header DNS-rebinding protection, and explicit `--allow-remote` gating for non-loopback binds.
  - Confined `lemmata-gc` `restore_trash` paths inside the workspace root, hardened shell binary guards against newline, pipe, wrapper, and `find -delete` bypasses, removed unsafe default permission and sandbox bypass flags in `lemmata-kg/synthesizer.py`, and shared arXiv rate-limiting across `ZoteroArxivAdapter` instances.

### Micro-view 3-tier zoom, claim priority, and living knowledge graph organizer
- **Claim priority and lens contracts (`lemmata-core`, `lemmata-kg`).**
  - Added `ClaimPriority` (`core`, `supporting`, `exploratory`, `archived`), `priority_rationale`, and `spine_order` on `ClaimNode` across Markdown frontmatter, SQLite index, and background curator, separating narrative importance from epistemic truth status.
  - Added `KnowledgeEdge.valence` bounds (`[-1.0, 1.0]`) and `propagate_staleness: bool = True` on `KnowledgeGraphEngine.apply_proposal`.
- **Micro-view 3-tier semantic zoom and priority UI (`vscode-extension/`, `plugins/lemmata/`).**
  - Built Macro, Meso, and Micro ELK layouts (`elkLayout.ts`) with shared `orientEdgeForFlow`, wrapped regime-chip height estimation, linear camera framing, automatic Macro-to-Meso expansion for filtered Core Spine views, `Superseded` status filters, and priority filter pills.
  - Added delimiter-aware balanced math truncation (`MathText.tsx`, `math_text.tsx`), `<MathText>` regime value rendering in `ClaimInspector.tsx`, all-caps acronym guards, and inline backtick code rendering.
- **Living Knowledge Graph Organizer (`lemmata_kg/organizer.py`, `synthesizer.py`, `workbench_mcp.py`).**
  - Added `scan_research_corpus`, `LensSpec`, `project_lens`, `save_lens` (Python API), and `analyze_knowledge_graph` with 12 structural and epistemic audits.
  - Exposed typed MCP organizer tools (`survey_research_corpus`, `record_claims_batch`, `audit_knowledge_structure`) with empty-title rejection at the MCP boundary and Stage-2 Cold Referee polish.
  - Validated spoiler-free corpus organization on primary and held-out multi-workstream physics corpora (`100%` file grounding, zero UI leaks or card overlaps).

## [0.3.0] - 2026-12-20

- **Shared contracts (`lemmata-core`).** Added optional `primary_observable`, `observable_labels`, `parameter_labels`, and `source_files` on `RunCard` and `StudyGroup`, cosmetic `labels:` on `ConventionLock`, `curated_by` and `user_locked` on `ClaimNode`, `CuratorConfig` on `LemmataConfig`, and `stage_files` and `remote_output_dir` on `ClusterJobSpec`.
- **Slim 320 px Acpira Research Manager (`plugins/lemmata`).** Retired Side-Chat plugin UI and shims, shipped two 320 px tabs (`Compute` and `Knowledge`) with one-click `"Open in VS Code"` jump, offline CSP-safe KaTeX MathML, Knowledge PR triage banners, cached Pillow thumbnail downscaling, and deduplicated per-file `H5Web` links.
- **VS Code Visual Workbench extension (`vscode-extension/` and `lemmata view`).** Built `lemmata.lemmata` with offline KaTeX fonts, cross-workspace Python bridge discovery, Knowledge Map (`@xyflow/react` and `elkjs`), and Compute and Sweep Matrix (2D heatmaps, 1D stepper, changed-only comparison tables).
- **Fast SSH stdin Slurm submit and selective pull (`lemmata-hpc`).** Added 1-RTT SSH stdin `.sbatch` submission, targeted `stage_files` without `--delete`, safe `$HOME`, `$USER`, and `$SCRATCH` expansion, and `execute_selective_pull()`.
- **Background Knowledge Curator (`lemmata-kg/curator.py` and `runtime.py`).** Added debounced non-blocking `CuratorScheduler`, Stage-A zero-token pre-gate and staleness sweeps, receipt-gated `verified` status, and `semantic_sha256` human-edit Knowledge PR protection.
- **Automated evaluation suite (`evals/`).** Added `UI_UX_CANON.md`, `HARNESS_CANON.md`, Playwright, Chrome, and offline `axe-core` checks (`evals/ui_hillclimb.py`), CI-blocking offline evals (`evals/test_offline_harness.py`), and live trajectory evals (`evals/run_live_evals.py`).

## [0.2.0] - 2026-12-19

- Switched IDE focus to VS Code (`hotic.acpira`, `h5web.vscode-h5web`, `marimo-team.vscode-marimo`, `james-yu.latex-workshop`, `mblode.zotero`).
- Refactored `lemmata init` into a single-`uv`-environment exploratory project initializer and moved LaTeX and Calkit publication setup to opt-in `lemmata publish init`.
- Consolidated five `v1` plugins into unified `plugins/lemmata/`, added `lemmata-mcp` and `lemmata view`, and introduced declarative `stack.yaml` lifecycle management (`lemmata setup`, `lemmata status`, `lemmata update`).

## [0.1.0] - 2026-12-19

- Archived the 117-repository ecosystem study under `docs/study/`.
- Built nine initial MIT-licensed `uv` workspace packages (`lemmata-core`, `lemmata-upstream`, `lemmata-runs`, `lemmata-hpc`, `lemmata-verify`, `lemmata-gc`, `lemmata-kg`, `lemmata-sidechat`, `lemmata-cli`), Upstream Repo Radar, and the initial offline test suite.
