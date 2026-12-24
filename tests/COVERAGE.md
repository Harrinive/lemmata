# lemmata test coverage

Keep this document updated after meaningful batches of tests or API changes.

Last updated: 2026-12-23

## Test patterns

Each symbol's **Pattern** column uses these shorthand codes:

| Code | Name | When to use |
|------|------|-------------|
| A | Round-trip | Mutual-inverse function pairs |
| B | Reference | Closed-form expected from constants (independent of code under test) |
| S | Snapshot | Output frozen from prior run; assumes old behavior was correct |
| C | Identity | Output relations without one golden number |
| D | Property | Bounds, shape, errors, types |
| E | Oracle | Inline or library reference reimplementation |
| F | Cross-backend | Two implementations must agree |
| G | Smoke | End-to-end invariant check |
| H | Fixture | Requires heavy fixture (document in Deferred) |
| M | Mock-boundary | External I/O mocked at import site |
| I | Integration | Slow/real deps; separate CI job |
| — | Skipped | Intentionally untested (state reason) |

Preferred order for pure helpers: **A > B > C > D > E**. Use **S** sparingly.

## Maintained development checks

This section maps current regression suites to observable behavior. It does not report a final integrated run or current line coverage. Record the tested revision, command, import origin, pass/fail/skip counts, and skipped reasons with each run.

| Behavior | Maintained tests | Scope |
|---|---|---|
| Claim ownership, reconciliation, and guarded mutations | `test_audit_ownership_regressions.py`, `test_claim_observations.py`, `test_mutation_boundaries.py`, `test_point_read_freshness.py` | Temporary local workspaces and cooperating writers |
| Proposal, undo, and interrupted batch recovery | `test_audit_recovery_regressions.py`, `test_recovery_continuation.py`, `test_batch_recovery.py`, `test_review_batch_lifecycle.py`, `test_proposal_raw_preview.py` | Deterministic interruptions, closing review ownership, retry effects, and conflicting edits |
| Numerical checks and scoped review | `test_audit_trust_regressions.py`, `test_trust_followup.py`, `test_verify.py`, `test_review_convention_prompt.py`, `test_retired_staleness.py` | Real receipts and controlled reviewer responses. Checks retain `proposed` status until independent scoped review; retired claims retain their status during automatic staleness propagation. |
| Coverage and array inspection | `test_audit_data_regressions.py`, `test_data_header_followup.py`, `test_dataset_browser.py`, `test_plugins.py`, `test_study_inspection.py` | Generic health does not imply convergence. Explicit complete point coverage supplies the positive control. |
| Scientific display | `browser_data_regressions.py`, `browser_data_followup.py` | Eight cases per script in Chrome or Playwright Chromium. Temporary studies, real backend and local bundle. Dense and legacy response variants are synthetic. |
| Installation, activation, and upstream status | `test_audit_installation_regressions.py`, `test_cli.py`, `test_telemetry.py`, `test_lifecycle.py`, `test_lifecycle_ownership.py`, `test_upstream.py` | Temporary homes, active install ownership, offline activation states, and injected endpoint responses |
| Local execution and context | `test_execution_limits.py`, `test_agent_process_limits.py`, `test_terminal_checks.py`, `test_selection_witnesses.py`, `test_context_limits.py` | Task-selected deadlines, local POSIX groups, retained failures, semantic witnesses, and transport bounds |
| Cleanup and cluster integration | `test_audit_infrastructure_regressions.py`, `test_gc.py`, `test_hpc.py`, `test_hpc_lifecycle_regressions.py`, `test_hpc_submission_regressions.py`, `test_hpc_publish_recovery.py`, `test_hpc_scope_handoff.py`, `test_hpc_operation_review.py` | Local admission, durable submission identity, manifest preflight/snapshots, reconciliation, and interrupted transfer publication with scheduler and transfer stand-ins. Live Slurm is unobserved. |
| MCP protocol | `test_mcp_wire.py` | Actual local subprocess stdio. `MCP_SERVER_SPECS` explicitly expects 14 local tools, including `recover_pending_batch`, plus optional `cluster_jobs`. |
| Packaging and frontend | `test_external_release.py`, `test_vscode_bridge.py`, `test_vscode_claim_index.py`, `test_vscode_launcher.py`, `scripts/check_release_readiness.py` | Exact locally built wheel origins, local bridge fixtures, and generated bundle equality |
| Offline agent evaluations | `evals/test_offline_harness.py` | Deterministic fixtures, not native host or live model observations |

Run the Python and offline suites with `uv run python -m pytest tests evals/test_offline_harness.py -ra`. Run each browser script with `uv run python tests/browser_data_regressions.py` and `uv run python tests/browser_data_followup.py`. Both assert that the server module and bundle resolve inside their worktree. They use temporary scientific fixtures and never require a real research workspace.

Build with `npm --prefix vscode-extension ci`, then `npm --prefix vscode-extension run typecheck` and `npm --prefix vscode-extension run build`. Compare tracked bundles with `git diff --exit-code -- vscode-extension/media packages/lemmata-cli/src/lemmata_cli/assets`. Run `uv run python scripts/check_release_readiness.py --verify-wheels` for local wheel installation checks.

The frontend CI job installs the Python dev environment and Playwright Chromium with system dependencies, then runs both data browser scripts after the frontend build and tracked-bundle comparison. It also runs `evals.ui_hillclimb` on the fixed fluxonium and transmon fixtures in both themes and retains its reports and screenshots as CI artifacts. These evaluations use the real loopback browser service and a simulated Acpira host bridge; they do not launch native VS Code or Acpira or call live models. Assertion failures and missing browser dependencies fail the job. The release workflow builds and compares tracked frontend bundles before isolated wheel checks, then packages the Python wheel/sdist and VSIX from those outputs without rebuilding the frontend between packages.

Native VS Code and Acpira activation, real agent hooks and sandbox behavior, live remote jobs, and external literature services need separate evidence. Optional absent corpus fixtures remain skipped. The cluster tests establish managed local admission and recovery behavior; they do not establish the deployed scheduler's behavior.

## Historical coverage inventory

The remaining inventory and line-coverage tables record earlier phases. Their counts, percentages, removed modules, and old MCP executable names are historical, not claims about the current checkout. The historical commands are retained for provenance and can reference packages that no longer exist. Use the maintained commands above for development checks.

### Historical summary

| Scope | Files | Status |
|-------|-------|--------|
| `packages/lemmata-core/` (Phase 1) | 8 tested / 8 total | 98% line coverage; all Pydantic schemas, conventions, backtracks, and protocols verified (`test_contracts.py`, 6 tests) |
| `packages/lemmata-upstream/` (Phase 1–2) | 5 tested / 5 total | 89% line coverage; registry, health evaluation, dashboard, swap planner, and CLI verified (`test_upstream.py`, 20 tests) |
| `packages/lemmata-runs/` (Phase 2) | 6 tested / 6 total | AST code hashing, 6 `sillon` guards, WAL RunCard store, shared `compare_runcards_intersection`, `complex128` HDF5, and multi-format `dataset_browser.py` (`test_runs.py`, `test_dataset_browser.py`, E2E) |
| `packages/lemmata-verify/` (Phase 2) | 4 tested / 4 total | 82% line coverage; quantum matrix/convergence/branch invariants, anti-tamper gate, `BACKTRACKS.md`, read-only Zotero/arXiv/CrossRef (`test_verify.py`, 13 tests + E2E + wire) |
| `packages/lemmata-gc/` (Phase 2) | 5 tested / 5 total | 77% line coverage; 5-root reachability, gitignored-binary guard, 2-phase trash/restore, `-pgid` reaper, CLI & MCP (`test_gc.py`, 5 tests + E2E + wire) |
| `packages/lemmata-hpc/` (Phase 2, M6.3) | 5 tested / 5 total | 89% line coverage; 1-RTT SSH stdin submit, `#SBATCH` preservation, safe `$HOME`/`$SCRATCH` expansion, `execute_selective_pull()`, auth circuit breaker, container quoting, `sbatch` linter (`test_hpc.py`, 16 tests + offline evals + E2E + wire) |
| `packages/lemmata-kg/` (Phase 2, M6.4, M9) | 6 tested / 6 total | 86% aggregate (`organizer.py` 88% across 1,311 stmts, `curator.py` 84% across 1,026 stmts, `synthesizer.py` 82% across 682 stmts, `engine.py` 87%, `markdown_store.py` 86%); corpus cartography, 12 deterministic KG audits, lenses, Stage-2 Cold Referee, background curator, Markdown/SQLite store (`test_kg.py`, `test_curator.py`, `test_organizer.py`, `test_kg_org_benchmark.py`) |
| `packages/lemmata-sidechat/` (Phase 2) | 2 tested / 2 total | 86% line coverage; arbitrary-depth tree, 3-mode KV-cache prefix assembly, read-only tool guard, draft-only distill, KG promotion, cascade delete & MCP (`test_sidechat.py`, 7 tests + E2E + wire) |
| `packages/lemmata-cli/` (Phase 2–9) | 25 modules (`lemmata_cli/*.py`) | Modular `service_*` (including `service_studies.py` and `service_inspectors.py`) and `mcp_*` modules, `view_server.py`, `doctor.py`, `lifecycle.py`, `scaffolder.py`, `plugins_installer.py`; tested via `test_cli.py`, `test_study_inspection.py`, `test_lifecycle.py`, `test_plugins.py`, `test_mcp_wire.py`, `test_organizer.py`, `test_e2e_physics_workflow.py`, and `evals/test_offline_harness.py` |
| `hooks/`, `plugins/` & `vscode-extension/` (Phase 2–9) | 4 hooks + `lemmata` v0.4.0 + VS Code Webview | Fail-closed Stage-0 hooks (`test_hooks.py`), Acpira v2.2.4 schema-1 zero-symlink `lemmata` v0.4.0 runtime (`test_plugins.py`), VS Code `.vsix` v0.4.0 (`test_vscode_bridge.py`) + `esbuild`/`tsc` 0 errors, Playwright+Chrome+`axe-core` (`132/132` on `fluxonium` & held-out `transmon`, UI Blind Grader `93/94 PASS`) |
| Automated Evals (`evals/`, M7–M9) | 6 modules + 3 immutable canons | `evals/test_offline_harness.py` (`@pytest.mark.eval_offline`), `evals/ui_hillclimb.py` (I1-I7 + Micro/Priority), `evals/kg_org_benchmark.py` (spoiler-free corpus isolation + hard gates), `evals/run_live_evals.py` (S1-S6) |
| End-to-End & MCP Wire (Phase 3–5) | 2 integration suites | Full fluxonium qubit workflow with opt-in `lemmata publish init` (`test_e2e_physics_workflow.py`, 2 tests) + live stdio JSON-RPC 2.0 handshake across all 7 MCP servers including `lemmata-mcp` (`test_mcp_wire.py`, 14 tests) |
| **Deferred** | see below | Live SSH/Slurm cluster job execution, live arXiv/CrossRef HTTP, optional `h5grove[fastapi]` extra in base `.venv`, live `sillonlab` wheel |

### Historical line coverage snapshot

Run: `uv run pytest tests/ evals/test_offline_harness.py -v --cov=lemmata_core --cov=lemmata_upstream --cov=lemmata_runs --cov=lemmata_verify --cov=lemmata_gc --cov=lemmata_hpc --cov=lemmata_kg --cov=lemmata_sidechat --cov=lemmata_cli --cov-report=term`

Total: **209 passed**, **14,310 statements**, **2,587 missed**, **82% overall coverage** (`ruff`: 0 issues, `mypy`: 0 issues across 64 source files).

| Module | Stmts | Coverage | Notes |
|--------|------:|---------:|-------|
| `lemmata_core/__init__.py` | 9 | 100% | Re-exports only |
| `lemmata_core/backtracks.py` | 60 | 90% | Untested defensive branches (lines 34, 70–71, 76, 78, 89) |
| `lemmata_core/config.py` | 58 | 98% | Missing-file default fallback (line 93) |
| `lemmata_core/conventions.py` | 74 | 97% | Quote-strip & missing-file fallback (lines 75, 133) |
| `lemmata_core/mcp_compat.py` | 9 | 67% | `mcp` 1.x `FastMCP` ImportError fallback (lines 14–17; env uses `mcp` 2.4.0) |
| `lemmata_core/models.py` | 252 | 100% | Full coverage |
| `lemmata_core/protocols.py` | 26 | 100% | Full coverage |
| `lemmata_core/runs.py` | 92 | 100% | Full coverage |
| `lemmata_core/sidechat.py` | 49 | 100% | Full coverage |
| `lemmata_upstream/__init__.py` | 7 | 100% | Re-exports only |
| `lemmata_upstream/checker.py` | 247 | 89% | Network/API error edge branches |
| `lemmata_upstream/cli.py` | 115 | 80% | `sync-audit` live CLI error & interactive branches |
| `lemmata_upstream/dashboard.py` | 129 | 95% | Empty-section formatting branches |
| `lemmata_upstream/registry.py` | 150 | 93% | Registry path-search edge branches |
| `lemmata_upstream/swap.py` | 64 | 94% | Fallback formatting branches |
| `lemmata_runs/__init__.py` | 7 | 100% | Re-exports only |
| `lemmata_runs/codehash.py` | 76 | 95% | Non-Python / missing-file edges |
| `lemmata_runs/hdf5.py` | 343 | 74% | Non-float/bool/bytes attrs, ellipsis slices, non-complex `h5grove` branches |
| `lemmata_runs/mcp_server.py` | 76 | 96% | `__main__` entrypoint covered via subprocess wire test (`test_mcp_wire.py`) |
| `lemmata_runs/sillon_guard.py` | 185 | 89% | Endianness swap & error branches |
| `lemmata_runs/store.py` | 348 | 87% | Optional live `sillonlab` wheel import branch (deferred) |
| `lemmata_verify/__init__.py` | 5 | 100% | Re-exports only |
| `lemmata_verify/gate.py` | 246 | 83% | Missing-matrix / optional scalar tolerance failure paths |
| `lemmata_verify/invariants.py` | 313 | 89% | Shape/dtype defensive rejection branches |
| `lemmata_verify/literature.py` | 284 | 89% | Live HTTP timeout/retry branches |
| `lemmata_verify/mcp_server.py` | 117 | 45% | Subprocess stdio calls run outside parent coverage; in-process tool wrapper tests focus on core tools |
| `lemmata_gc/__init__.py` | 5 | 100% | Re-exports only |
| `lemmata_gc/cli.py` | 103 | 52% | Rich table & error-exit CLI formatting branches |
| `lemmata_gc/git_guard.py` | 150 | 85% | Subprocess git failure / non-repo edge branches |
| `lemmata_gc/mcp_server.py` | 48 | 58% | Subprocess stdio calls verified in `test_mcp_wire.py` (separate process) |
| `lemmata_gc/reachability.py` | 374 | 80% | Malformed YAML/JSON/SQLite fallback paths |
| `lemmata_gc/sweeper.py` | 267 | 78% | Path-escape / symlink / overwrite guard branches |
| `lemmata_hpc/__init__.py` | 7 | 100% | Re-exports only |
| `lemmata_hpc/adapter.py` | 329 | 86% | Live `default_subprocess_runner` (deferred) & edge RSS units |
| `lemmata_hpc/circuit_breaker.py` | 120 | 92% | Explicit `state_path` & atomic-write failure cleanup |
| `lemmata_hpc/manifest.py` | 127 | 92% | Control-character & empty-path validation edges |
| `lemmata_hpc/mcp_server.py` | 57 | 89% | `__main__` verified via subprocess wire test |
| `lemmata_hpc/safety.py` | 292 | 84% | Escaped-quote / heredoc / edge `rm` flag permutations |
| `lemmata_kg/__init__.py` | 7 | 100% | Re-exports only |
| `lemmata_kg/curator.py` | 1026 | 84% | Stage-A/B/C background curator, `ClaimPriority` propagation, human-edit PR protection |
| `lemmata_kg/engine.py` | 695 | 87% | `ClaimPriority` SQLite index, `propagate_staleness` toggle on editorial PRs, `propose_refactor`/`apply_proposal` |
| `lemmata_kg/markdown_store.py` | 205 | 86% | Corrupt YAML frontmatter / chain-break edge cases |
| `lemmata_kg/mcp_server.py` | 85 | 65% | Subprocess stdio calls verified in `test_mcp_wire.py` |
| `lemmata_kg/organizer.py` | 1311 | 88% | Token-equalized `scan_research_corpus`, 12 deterministic KG audits (`analyze_knowledge_graph`), `LensSpec`/`project_lens` |
| `lemmata_kg/synthesizer.py` | 682 | 82% | Multi-stage synthesis & Stage-2 Cold Referee polish |
| `lemmata_sidechat/__init__.py` | 3 | 100% | Re-exports only |
| `lemmata_sidechat/mcp_server.py` | 90 | 62% | Subprocess stdio calls verified in `test_mcp_wire.py` |
| `lemmata_sidechat/tree.py` | 374 | 91% | Defensive validation / missing-parent / anchor-kind fallbacks |
| `lemmata_cli/__init__.py` | 5 | 100% | Re-exports only |
| `lemmata_cli/doctor.py` | 179 | 88% | Role-aware checks (`auto`/`laptop`/`server`) & `workspace_bin.json` validation |
| `lemmata_cli/lifecycle.py` | 278 | 88% | Declarative `stack.yaml` planner, `lemmata setup`/`status`/`update` |
| `lemmata_cli/main.py` | 231 | 67% | Live `h5serve`/`view` exec & missing `lemmata-upstream` fallback |
| `lemmata_cli/paths.py` | 21 | 76% | Environment-override root resolution edges |
| `lemmata_cli/plugins_installer.py` | 178 | 80% | Zero-symlink install, `--prune`, unresolved `.venv/bin/python` path |
| `lemmata_cli/scaffolder.py` | 139 | 88% | Exploratory `lemmata init --sync` + opt-in `lemmata publish init` |
| `lemmata_cli/view_server.py` | 237 | 71% | Standalone `lemmata view` HTTP canvas server, CSRF Origin/Content-Type, NaN sanitization |
| `lemmata_cli/workbench_mcp.py` | 1027 | 69% | Unified MCP server including typed KG organizer tools (`survey_research_corpus`, `record_claims_batch`, `audit_knowledge_structure`) |
| `lemmata_cli/workbench_service.py` | 1735 | 68% | Unified backend for KG Feed/DAG, priority metadata, Studies/Heatmaps, Cluster & Silent Guards |

---

## `lemmata-core/`

### `lemmata_core/config.py` — [`test_contracts.py`](test_contracts.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `HostProfile`, `AdapterSelection`, `LayoutPaths`, `LemmataConfig` | tested | A, D |
| `load_lemmata_config`, `save_lemmata_config` | tested | A |

### `lemmata_core/conventions.py` — [`test_contracts.py`](test_contracts.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `ConventionLock.flat_map`, `ConventionLock.canonical_sha256` | tested | C, D |
| `parse_convention_assertions`, `check_convention_drift` | tested | B, D |
| `load_conventions`, `save_conventions` | tested | A |

### `lemmata_core/backtracks.py` — [`test_contracts.py`](test_contracts.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `BacktrackEntry`, `load_backtracks`, `append_backtrack` | tested | A |
| `find_matching_backtracks` | tested | B, D, I |

### `lemmata_core/models.py`, `runs.py`, `sidechat.py`, `protocols.py` — [`test_contracts.py`](test_contracts.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `VerificationContract.contract_sha256`, `VerificationReceipt.compute_digest` | tested | C, D |
| `ClaimNode.semantic_sha256` | tested | C, D (visual-edit isolation) |
| `RunCard`, `ParameterSplit`, `ArtifactManifest`, `Hdf5SliceRequest`, `Hdf5SliceResult` | tested | A, D |
| `SideChatNode`, `SideChatTurn`, `ArtifactAnchor`, `DistillDraft` | tested | A, D |
| Runtime-checkable `Adapter` protocols | tested | D (conformance across all adapter packages) |

### `lemmata_core/mcp_compat.py` — [`test_contracts.py`](test_contracts.py), [`test_mcp_wire.py`](test_mcp_wire.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `create_mcp_server` | partial | G, I — `mcp` 2.x `MCPServer` tested; 1.x `FastMCP` fallback deferred |

---

## `lemmata-upstream/`

### `lemmata_upstream/registry.py` — [`test_upstream.py`](test_upstream.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `UpstreamRegistry.by_repo`, `UpstreamRegistry.capabilities` | tested | D |
| `normalize_spdx_license`, `filter_entries` | tested | B, D |
| `load_registry`, `save_registry`, `load_audit_index`, `sync_from_audit_index` | tested | A, D |

### `lemmata_upstream/checker.py` — [`test_upstream.py`](test_upstream.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `infer_spdx_from_license_text`, `licenses_match`, `commits_match`, `parse_iso_datetime` | tested | B, D |
| `evaluate_entry`, `check_entry`, `check_all`, `summarize_results` | tested | B, D, M |
| `GhCliFetcher.fetch`, `OfflineFetcher.fetch` | tested | M |
| `build_status_report`, `save_status_report`, `load_status_report` | tested | A |

### `lemmata_upstream/dashboard.py`, `swap.py`, `cli.py` — [`test_upstream.py`](test_upstream.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `render_dashboard`, `write_dashboard` | tested | D, G |
| `build_swap_plan` | tested | B, D |
| `check_cmd`, `dashboard_cmd`, `swap_plan_cmd`, `list_cmd` | tested | G, M |
| `sync_audit_cmd` | partial | G — dry/error edge paths not exhaustively covered |

---

## `lemmata-runs/`

### `lemmata_runs/codehash.py` — [`test_runs.py`](test_runs.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `hash_python_source`, `hash_python_file`, `hash_python_files` | tested | C, D (comment/literal invariance) |
| `classify_code_change` | tested | B, D |

### `lemmata_runs/sillon_guard.py` — [`test_runs.py`](test_runs.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `validate_bundle_zip`, `safe_extract_bundle_zip` | tested | D (Zip-slip & symlink rejection) |
| `validate_filter_key`, `safe_json_extract_path` | tested | D (SQL injection rejection) |
| `enforce_sqlite_wal`, `connect_wal_sqlite`, `safe_excepthook_scope` | tested | C, D |
| `check_safe_prune_targets`, `canonical_array_sha256`, `sha256_file`, `canonical_value_sha256` | tested | C, D |

### `lemmata_runs/store.py` — [`test_runs.py`](test_runs.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `LemmataRunStore.log_run`, `get_run`, `list_runs`, `set_pinned` | tested | A, D, I |
| `LemmataRunStore.register_figure`, `trace_figure`, `trace_figure_by_sha256` | tested | A, C, I |
| `LemmataRunStore.diff_sweep`, `compare_sweeps_intersection` | tested | B, C, I |
| `LemmataRunStore.detect_sillon_project`, `import_from_sillon` | partial | M — SQLite bridge tested; live `sillonlab` wheel deferred |

### `lemmata_runs/hdf5.py` — [`test_runs.py`](test_runs.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `parse_hdf5_selection`, `format_hdf5_selection`, `summarize_array_slice` | tested | A, B, D |
| `LocalHdf5Adapter.list_datasets`, `LocalHdf5Adapter.read_slice` | tested | B, D, F, I (`complex128`, `max_bytes`, NaN/Inf) |
| `H5GroveClientAdapter.list_datasets`, `read_slice`, `get_metadata`, `get_attributes` | tested | F, M (cross-backend parity with `LocalHdf5Adapter`) |

### `lemmata_runs/mcp_server.py` — [`test_runs.py`](test_runs.py), [`test_mcp_wire.py`](test_mcp_wire.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `build_mcp_server` (all 10 tools) | tested | G, I (in-process + real stdio JSON-RPC 2.0 wire) |
| `main` | tested | I (`lemmata-runs-mcp` subprocess handshake + clean EOF) |

---

## `lemmata-verify/`

### `lemmata_verify/invariants.py` — [`test_verify.py`](test_verify.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `check_no_nan_inf`, `check_hermiticity`, `check_unitarity`, `check_density_matrix` | tested | B, C, D, I |
| `check_convergence_ladder` | tested | B, D, I (`N_cut` and `dt -> dt/2`) |
| `match_branches`, `check_branch_overlap` | tested | B, C, D (avoided-crossing swap detection) |
| `check_scqubits_chi_pitfalls`, `check_latex_hardcoded_numbers` | tested | B, D |

### `lemmata_verify/gate.py` — [`test_verify.py`](test_verify.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `PhysicsVerificationGate.verify_contract` | tested | C, D, I (anti-tamper SHA-256 + receipt signing) |
| `PhysicsVerificationGate.check_backtracks_preflight`, `check_backtracks_preflight`, `format_backtrack_warnings` | tested | B, D, I |
| `verify_receipt_integrity`, `load_receipt`, `parse_balanced_convention_assertions` | tested | A, C, D |

### `lemmata_verify/literature.py` — [`test_verify.py`](test_verify.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `normalize_arxiv_id`, `normalize_doi`, `audit_citations_in_text` | tested | B, D (modern & pre-2007 arXiv IDs) |
| `ZoteroArxivAdapter.search_zotero` | tested | D, I (read-only SQLite URI `mode=ro&immutable=1`) |
| `ZoteroArxivAdapter.lookup_arxiv`, `lookup_doi` | tested | M (mocked httpx transport + 3s rate-limit check) |

### `lemmata_verify/mcp_server.py` — [`test_verify.py`](test_verify.py), [`test_mcp_wire.py`](test_mcp_wire.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `verify_contract`, `check_conventions`, `check_matrix_invariants`, `check_convergence`, `check_backtracks`, `lookup_arxiv`, `lookup_doi`, `search_zotero`, `audit_latex_provenance` | partial | G, I — all 9 advertised & smoke-called over stdio wire (`test_mcp_wire.py`); in-process tests cover core invariant tools |
| `main` | tested | I (`lemmata-verify-mcp` subprocess handshake + clean EOF) |

---

## `lemmata-gc/`

### `lemmata_gc/reachability.py` — [`test_gc.py`](test_gc.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `ReachabilityCollector.collect`, `collect_protected_references` | tested | B, D, I (all 5 roots: LaTeX/`calkit.yaml`, KG claims, pinned runs, cluster leases, user pins) |
| `ReachabilityIndex.references_for`, `is_protected`, `all_references`, `protected_paths` | tested | D, I |

### `lemmata_gc/git_guard.py` — [`test_gc.py`](test_gc.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `is_scientific_binary`, `check_worktree_safety`, `scan_gitignored_binaries` | tested | D, I (real git repos with gitignored `.h5`/`.zarr` & unmerged commits) |

### `lemmata_gc/sweeper.py` — [`test_gc.py`](test_gc.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `ReferenceAwareSweeper.plan_cleanup`, `execute_cleanup`, `restore_trash`, `list_trash`, `purge_expired` | tested | A, D, I (two-phase SHA-256 token + 14-day `.research/trash/` quarantine + restore) |
| `kill_process_group` | tested | M (dry-run, graceful SIGTERM, SIGKILL escalation via injected hooks) |

### `lemmata_gc/cli.py`, `mcp_server.py` — [`test_gc.py`](test_gc.py), [`test_mcp_wire.py`](test_mcp_wire.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `cmd_plan`, `cmd_apply`, `cmd_restore`, `cmd_list_trash`, `cmd_check_worktree`, `cmd_purge_expired` | partial | G — core `plan`/`check-worktree`/`list-trash` flows tested via `CliRunner` |
| `plan_cleanup`, `execute_cleanup`, `restore_trash`, `list_trash`, `purge_expired_trash`, `check_worktree_safety`, `collect_protected_references`, `main` | tested | G, I (`lemmata-gc-mcp` subprocess handshake + live `list_trash` wire call + clean EOF) |

---

## `lemmata-hpc/`

### `lemmata_hpc/circuit_breaker.py` — [`test_hpc.py`](test_hpc.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `is_auth_or_mfa_error` | tested | B, D |
| `AuthCircuitBreaker.check`, `assert_allowed`, `record_auth_failure`, `record_success`, `reset`, `status_all` | tested | C, D, I (deterministic 15-min cooldown via `now_fn`) |

### `lemmata_hpc/safety.py` — [`test_hpc.py`](test_hpc.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `validate_and_quote_container` | tested | D, I (shell injection rejection + `shlex.quote` Apptainer/Pyxis quoting) |
| `validate_sbatch_script` | tested | B, D (shebang, late `#SBATCH`, `rm -rf`, unquoted vars, `$HOME` cache redirect) |

### `lemmata_hpc/manifest.py` — [`test_hpc.py`](test_hpc.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `ensure_outside_synced_mounts`, `build_rsync_pull_command`, `plan_selective_pull` | tested | D, I (forbids `--delete`, blocks synced code mounts, leaves multi-GB checkpoints on scratch) |
| `record_pulled_checksums`, `load_artifact_manifest`, `save_artifact_manifest` | tested | A, C |

### `lemmata_hpc/adapter.py`, `mcp_server.py` — [`test_hpc.py`](test_hpc.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py), [`test_mcp_wire.py`](test_mcp_wire.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `get_host_profile`, `validate_job_id` | tested | B, D |
| `SrunxHpcAdapter.list_profiles`, `get_profile`, `submit`, `status`, `cancel`, `plan_selective_pull` | tested | M, I (UUID-bracketed `sbatch`, `squeue`-first/`sacct` `.batch` MaxRSS, auth trip) |
| `SlurmMcpFallbackAdapter.check_control_master`, `submit`, `status`, `cancel`, `plan_selective_pull` | tested | M (fail-local `ControlMaster` check + MCP delegation) |
| `default_subprocess_runner` | deferred | I — live SSH/Slurm cluster invocation (see Deferred) |
| `build_mcp_server` (all 8 tools), `main` | tested | G, I (`lemmata-hpc-mcp` subprocess handshake + live `list_cluster_profiles` wire call + clean EOF) |

---

## `lemmata-kg/`

### `lemmata_kg/markdown_store.py` — [`test_kg.py`](test_kg.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `validate_claim_id`, `compute_event_hash` | tested | B, D (path-traversal rejection) |
| `render_claim_markdown`, `parse_claim_markdown` | tested | A (including `---` horizontal rules in body) |
| `MarkdownClaimStore.write_claim`, `read_claim`, `delete_claim`, `list_claims`, `append_event`, `read_events`, `verify_chain` | tested | A, C, D, I (hash-chain tamper detection) |

### `lemmata_kg/engine.py` — [`test_kg.py`](test_kg.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `KnowledgeGraphEngine.upsert_node`, `update_visual_layout`, `add_edge`, `get_node`, `get_claim`, `list_nodes`, `list_edges` | tested | A, C, D, I (visual-edit zero-staleness isolation) |
| `KnowledgeGraphEngine.propagate_staleness`, `refute_claim`, `bottleneck_assumptions`, `flag_conventions_change`, `flag_logic_hash_change` | tested | B, C, I (cycle-safe BFS + manuscript impact) |
| `KnowledgeGraphEngine.slice_cone`, `rebuild_index`, `verify_event_log` | tested | A, C, D, I |
| `KnowledgeGraphEngine.propose_refactor`, `load_proposal`, `apply_proposal` | tested | A, D, I (non-mutating unified diff preview + apply for merge/split/supersede/recluster) |

### `lemmata_kg/mcp_server.py` — [`test_kg.py`](test_kg.py), [`test_mcp_wire.py`](test_mcp_wire.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `build_mcp_server` (all 11 tools), `main` | tested | G, I (`lemmata-kg-mcp` subprocess handshake + live `list_claims` wire call + clean EOF) |

---

## `lemmata-sidechat/`

### `lemmata_sidechat/tree.py` — [`test_sidechat.py`](test_sidechat.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `validate_tree_id`, `parse_artifact_anchor` | tested | B, D |
| `SideChatTreeStore.create_root`, `spawn_branch`, `append_turn`, `edit_turn`, `get_tree`, `get_node`, `list_trees` | tested | A, D, I (arbitrary depth + mid-tool & artifact anchors) |
| `SideChatTreeStore.assemble_prompt_prefix`, `set_context_mode`, `disconnect_ancestor`, `reconnect_ancestor`, `check_branch_staleness` | tested | C, D, I (byte-identical `cache_prefix_sha256` on `PREFIX_FORK`) |
| `SideChatTreeStore.enforce_tool_access`, `escalate_to_write` | tested | D, I (host-enforced read-only guard without prompt mutation) |
| `SideChatTreeStore.distill_to_draft`, `promote_to_claim`, `set_fold_state`, `breadcrumbs`, `cascade_delete` | tested | A, C, D, I (XML-escaped draft-only quote + KG promotion + bottom-up deletion) |

### `lemmata_sidechat/mcp_server.py` — [`test_sidechat.py`](test_sidechat.py), [`test_mcp_wire.py`](test_mcp_wire.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `build_mcp_server` (all 10 tools), `main` | tested | G, I (`lemmata-sidechat-mcp` subprocess handshake + live `get_tree` wire call + clean EOF) |

---

## `lemmata-cli/`

### `lemmata_cli/scaffolder.py` — [`test_cli.py`](test_cli.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `init_physics_project`, `ScaffoldResult` | tested | D, G, I (idempotent no-overwrite + real `git init`) |

### `lemmata_cli/plugins_installer.py` — [`test_cli.py`](test_cli.py), [`test_plugins.py`](test_plugins.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `find_symlinks`, `validate_plugin_manifest`, `install_acpira_plugins` | tested | D, G (Acpira v2.2.4 schema-1 + zero-symlink copy + `workspace_bin.json`) |

### `lemmata_cli/doctor.py`, `main.py`, `paths.py` — [`test_cli.py`](test_cli.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `parse_ssh_config_aliases`, `check_zotero_db`, `run_doctor` | tested | B, D, M |
| `init_cmd`, `doctor_cmd`, `install_plugins_cmd`, `build_h5serve_command` | tested | G, I |
| `h5serve_cmd` | partial | G — `--dry-run` loopback default tested; live uvicorn launch deferred |
| `find_lemmata_root`, `find_venv_bin` | tested | G |

---

## `hooks/` & `plugins/`

### `hooks/*.py` & `hooks/hooks.json` — [`test_hooks.py`](test_hooks.py), [`test_e2e_physics_workflow.py`](test_e2e_physics_workflow.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `hooks/hooks.json` schema validation | tested | D |
| `hooks/run_before_edit.py` (sequential fail-closed dispatcher) | tested | D, I (exit code 2 on `git worktree remove` & `rm -rf` over `.h5`) |
| `hooks/guard_gitignored_binaries.py` | tested | D, I |
| `hooks/check_nan_and_conventions.py` | tested | B, D, I |
| `hooks/preflight_backtracks.py` | tested | B, D, I |

### `plugins/lemmata/` — [`test_plugins.py`](test_plugins.py)

| Symbol | Status | Pattern |
|--------|--------|---------|
| `plugins/lemmata` (`plugin.json`, `acpira_plugin.py`, `runtime.py`, `run_mcp.py`, `guard_hook.py`) | tested | D, G, I (Acpira v2.2.4 schema-1, real `/usr/bin/python3` re-exec boot, bidirectional JSON-RPC `session/get` + `ui/composer`, NaN wire safety) |
| `plugins/lemmata/ui/*.tsx` & `vscode-extension/webview/` | tested | G (esbuild standalone and VS Code bundles + Playwright Chrome checks) |

---

## Deferred

| Module / symbol | Reason | Planned pattern | Target phase |
|-----------------|--------|-----------------|--------------|
| `lemmata_hpc/adapter.py::default_subprocess_runner` | Requires live SSH access to a configured Slurm cluster | I | 4 (Cluster smoke) |
| `lemmata_verify/literature.py` live arXiv / CrossRef HTTP | Offline CI constraint; mocked via `httpx.MockTransport` | I | 4 (Nightly online job) |
| `scripts/h5grove_server.py::build_app` via FastAPI `TestClient` | Optional `h5grove[fastapi]` extra not installed in base `.venv`; tested conditionally when present, with h5py-backed `H5GroveClientAdapter` parity test always active | F, I | 4 (Optional-deps matrix) |
| `lemmata_runs/store.py::import_from_sillon` (`sillonlab` wheel branch) | `balerat/sillon` is installed externally as a `uv tool`; direct `.sillon/database.sql` SQLite bridge is tested | I | 4 (Tool-integration job) |
| `lemmata_core/mcp_compat.py` (`mcp` 1.x `FastMCP` fallback) | Workspace resolves `mcp==2.4.0` (`MCPServer`); fallback branch requires `mcp<2` env | G | 4 (Compat matrix) |
| `plugins/lemmata/ui/*.tsx` | React JSX pixel rendering verified via `evals/ui_hillclimb.py` | — | — |

---

## Out of scope

- `scripts/install_mac.sh`, `scripts/bootstrap_remote_server.sh` — host provisioning scripts (tier T4)
- `templates/*` — starter project files (validated indirectly for secret hygiene and scaffolding in `test_cli.py` and `test_e2e_physics_workflow.py`)
- `docs/study/` — archival 117-repository source-code study documentation

---

## Changelog

Newest first. One line per meaningful batch of work.

- 2026-12-23: Three-tier physics data inspection — Added `test_dataset_browser.py` (Tier 1 contracts and `.h5`/`.npz`/`.npy`/`.csv`/`.tsv`/`.json` `complex128` slicing) and `test_study_inspection.py` (nD `all_axes`, `studies.compare` SQLite/JSONL, `data.inspect_file`/`data.slice` confinement, Tier 2 `.lemmata/views/` discovery/save/delete, Tier 3 AST-only discovery + Marimo + bounded subprocess `studies.run_inspector`, and MCP `log_study_run`/`inspect_studies` extensions); full suite 305 passed, 2 skipped; `evals.ui_hillclimb` 137/137 on `fluxonium` and `transmon`.
- 2026-12-20: v0.4.0 Milestone 9 — Added `ClaimPriority` schema/UI tests, `test_organizer.py`, and `test_kg_org_benchmark.py` covering corpus cartography, 12 deterministic KG audits, lenses, compact MCP survey payloads, and spoiler-free isolation (209 passed, 82% coverage across 14,310 statements, 0 ruff/mypy/tsc issues; 132/132 Playwright UI checks on `fluxonium` and `transmon`).
- 2026-12-20: v0.3.0 Milestones 6–8 — Added `test_curator.py`, `test_vscode_bridge.py`, and `evals/test_offline_harness.py` (159 passed, 80% coverage across 11,582 statements, 0 ruff/mypy issues).

- 2026-12-19: v0.2.0 Milestones 1–5 & Pre-Test Audit — Added `test_lifecycle.py` (5 tests), unified `lemmata` behavioral/system-Python/CSRF/guard/distill/cleanup regression tests (`test_plugins.py`, `test_cli.py`, `test_contracts.py`, `test_mcp_wire.py`), and updated `test_e2e_physics_workflow.py` for opt-in `lemmata publish init` (120 passed, 80% coverage across 9,007 statements, 0 ruff/mypy issues).
- 2026-12-19: Phase 3 — Added real subprocess stdio JSON-RPC 2.0 MCP wire suite (`test_mcp_wire.py`, 6 servers), superconducting fluxonium end-to-end integration workflow (`test_e2e_physics_workflow.py`, 2 integration tests), license/security audit, and initial `tests/COVERAGE.md` (105 passed, 85% coverage across all 9 packages).
- 2026-12-19: Phase 2 — Added unit test suites for `lemmata-sidechat` (`test_sidechat.py`), `lemmata-kg` (`test_kg.py`), `lemmata-runs` (`test_runs.py`), `lemmata-verify` (`test_verify.py`), `lemmata-gc` (`test_gc.py`), `lemmata-hpc` (`test_hpc.py`), `lemmata-cli` (`test_cli.py`), `hooks/` (`test_hooks.py`), and all 5 Acpira plugins (`test_plugins.py`).
- 2026-12-19: Phase 1 — Added unit test suites for `lemmata-core` (`test_contracts.py`) and `lemmata-upstream` (`test_upstream.py`), plus shared `tests/conftest.py` git repo fixture.
