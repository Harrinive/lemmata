# Changelog

All notable changes to Lemmata are documented here.
See [ROADMAP.md](ROADMAP.md) for validation scope, maturity gates, and planned milestones.

## [Unreleased]

### VS Code

- The extension installer sets up one shared Python environment per user. Open saved Knowledge Maps and Compute Matrices without installing Lemmata in each project. An explicit `lemmata.pythonPath` still takes priority.

### Maintenance validation

- Automated numeric writes retain `proposed` status and selected evidence after checks. Independent review assesses the exact statement, observable, regime, and current evidence before publication. Local analytical and assumption grounding rules remain unchanged.
- Managed graph writes compare current claim revisions. Interrupted prepared batches expose `recover_pending_batch` for inspection and conflict-aware resumption of the saved effects.
- Compute Matrix coverage requires explicit complete point assessments. Empty selections stay empty, duplicate coordinates remain visible, and heatmap means identify finite contributors. Malformed array headers return bounded inspection errors.
- Plugin diagnostics separate clean installation from absent, invalid, unreadable, disabled, pending, and active states. Upstream endpoint failures remain visible. Local wheel checks verify exact built artifacts and bundled resources.
- Terminal research loops use task-selected budgets, shared worker/reviewer deadlines, explicit failed-attempt outcomes, and bounded output. Local POSIX supervision does not own independently submitted remote jobs.
- Managed cluster submissions persist intent and selected admission policy before dispatch. Uncertain submissions retain their capacity reservation; per-job completion and transfer state preserve cluster identity. Staged transfer publication supports explicit conflict-aware recovery.
- Reference validation descriptions distinguish deterministic fixtures and browser evidence from unobserved native clients, live models, and remote services. Final integrated counts belong to the validation report. CI runs both data browser suites and the two synthetic UI fixtures; release packaging follows frontend build and bundle comparison.

### Added
- **Three-tier physics data inspection (`lemmata-core`, `lemmata-runs`, `lemmata-cli`, `vscode-extension`).**
  - **Tier 1 general nD inspection.** Added optional `data_files`, `custom_views`, and `inspectors` fields on `RunCard`, a pure multi-format `dataset_browser.py` for `.h5`, `.hdf5`, `.npz`, `.npy` (`allow_pickle=False`), `.csv`, `.tsv`, and `.json` with `complex128` projections, shared `compare_runcards_intersection` in `lemmata_runs.store`, and six modular React inspection panes under `vscode-extension/webview/src/components/compute/` (interactive SVG `Explore` curves, nD `2D Heatmap` with slice pinning and Canvas crosshair, nD `Slicer / Stepper`, clickable `RunInspectorDrawer` with tolerance scorecards, `Compare & Diff` with controlled intersection comparison, and in-panel `Data` browser).
  - **Tier 2 declarative custom views.** Added `StudyViewSpec` discovery from `.lemmata/views/`, `studies/views/`, and `RunCard.custom_views`, non-fatal malformed-file warnings, `studies.save_view` and `studies.delete_view` RPCs, UI view creation and deletion, and MCP `inspect_studies(save_view=..., data_path=...)` support.
  - **Tier 3 custom Python and Marimo inspectors.** Added zero-execution `ast.parse` discovery of `inspectors/*.py` and `RunCard.inspectors`, Marimo launch cards, and explicit on-demand bounded subprocess execution via `studies.run_inspector` returning typed `InspectorCard` items (`markdown`, `metrics`, `table`, `curve`, `heatmap`, `figure`) with workspace-confined figure URI rewriting.
- **Closed-loop research frontier and runner (`lemmata-kg`, `lemmata-cli`).** Added `compute_research_frontier`, `build_context_packet`, preflight claim recall, a bounded idempotent research loop (`loop.py`) with a stripped-context independent verifier, and the `lemmata frontier`, `lemmata step`, and `lemmata run` CLI commands.
- **Per-source telemetry and log inspection (`lemmata-core`, `lemmata-cli`).** Added structured JSONL tracing (`runtime`, `mcp`, `guard`, `curator`) and the `lemmata logs` command with optional Acpira plugin state, session transcript, and `engine.log` diagnostics.
- **Optimistic concurrency and research frontier UI (`lemmata-cli`, `plugins/lemmata`, `vscode-extension`).** Added `expected_event_seq` and `expected_semantic_sha256` write guards on knowledge updates and surfaced the research frontier strip across Acpira and VS Code knowledge panels.
- **VS Code navigation, multi-folder launchers, and inline quotes (`vscode-extension`, `plugins/lemmata`, `lemmata-cli`).** Added per-file `Reveal in Knowledge Map` (`ClaimFileIndex`), the `Ctrl+Alt+K` / `Cmd+Alt+K` shortcut, standalone-window commands (`lemmata.openKnowledgeMapNewWindow`, `lemmata.openComputeMatrixNewWindow`), Acpira statusbar launchers (`VS Code`, `Knowledge Map`, `Compute Matrix`), session archive reconciliation, typed Knowledge Map card templates, and compact single-line inline quotes with silent prompt-context injection.
- **Architecture Decision Records and storage workflow (`docs/decisions/`, `lemmata-kg`, `lemmata-cli`).** Added append-only ADRs `0001` (keeping the four-kind claim ontology), `0002` (moving the event log to gitignored `.research/events.jsonl` with `file_lock` and idempotent migration from `knowledge/events.jsonl`), and `0003` (three-tier physics data inspection architecture), explicit automated claim ownership (`curated_by in {"curator", "agent"}`), `change_batch` multi-claim undo with post-edit hash conflict checks in `revert_change()`, `lemmata doctor` legacy event-log diagnostics, and local `.git/info/exclude` workflow support for shared or Overleaf repositories.
- **Documentation and release hygiene checks (`scripts/`).** Added CI enforcement blocking uppercase two-letter shorthand for "knowledge graph" in user-facing UI, docs, and templates (`scripts/check_release_readiness.py`), plus deterministic VS Code-chrome screenshot generation (`scripts/capture_doc_screenshots.py`) and dark and light documentation screenshots under `docs/assets/`.

### Changed
- **Modularized CLI service and MCP architecture (`lemmata-cli`, `lemmata-core`).** Split `workbench_service.py` and `workbench_mcp.py` into focused domain modules (`service_base`, `service_studies`, `service_knowledge`, `service_cluster`, `service_hooks`, `service_formatting`, `mcp_verify`, `mcp_compute`, `mcp_knowledge`, `mcp_schemas`) and consolidated shared helpers (`paths`, `codehash`, `write_guard`, `agent_runner`) in `lemmata-core`.
- **Clean claim frontmatter (`lemmata-kg`).** Omitted unset or default canvas layout fields (`layout_x`, `layout_y`, `color`, `pinned_layout`, `cluster`) when writing `knowledge/claims/*.md` while continuing to parse them on read.
- **Stack manifest and documentation alignment (`stack.yaml`, public docs, swap playbooks).** Removed retired `lemmata-*-mcp` executables from `stack.yaml`, updated `README.md` around the [Acpira](https://github.com/hotic/acpira) + VS Code workflow and standalone MCP parity, replaced fragile raw TeX captions with Unicode math, and aligned `vscode-extension/README.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `CONTRIBUTING.md`, `SECURITY.md`, `evals/README.md`, and `upstream/swap-playbooks/` with `main`.

### Fixed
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
