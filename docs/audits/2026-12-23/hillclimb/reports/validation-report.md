# Validation repair report

Goal: repair the known validation gaps and align maintained references with the implemented review, activation, and recovery contracts.

Status: PASS for this assigned slice. This is not certification of the integrated package. Root owns the complete integrated gate and fresh independent review.

Base: `e0127e6ec4814f6bb6f2b835d57cd16996a67362`.
Final: `44c58c9eb56c1b525255043fc2254d531108ff1d`.
Branch: `codex/hillclimb-validation`.
Worktree: `/private/tmp/lemmata-hillclimb.SWoOt5/validation`, clean.

## Accepted changes

1. `3a2fee9d1b5caed91697a20b8f8d9368f75e417b` imports browser fixtures from `tests/browser_data_helpers.py`. Both executable case scripts retain every original scientific assertion and case name. Helpers own temporary fixture population, server lifecycle, RPC, and actual module/bundle provenance assertions. Each response modifier captures its scenario through a factory. No dynamic `exec` or loop-variable closure remains.
2. `98a81825782e977f0f8807ce2f32904282c73ab4` intentionally changes the six generic PASS-run fixture from 100% coverage to 0%, with explicit zero-converged/six-unchecked assertions. A public `list_studies` control stores unchecked, partly covered, and completely covered runs through `LemmataRunStore`. It checks 1/3 converged (33.3%), then 3/3 (100%) after explicit complete `RegimeCoverage` records. Generic health stays identical throughout. Heatmap, grouping, and binary-guard assertions remain intact.
3. `e1813f110aeadcd143e0677af53edb6f3e3e0579` intentionally changes two old clean-install/absent-activation expectations from `ok` to `warn`, requiring both `Installed cleanly` and `activation absent` details. Six new controls cover absent, invalid JSON, unreadable, disabled, pending, and active activation. They install into a temporary home and check activation bytes remain unchanged. Existing pending, active, broken-installation, CLI output, and environment checks remain intact. No doctor runtime fix was needed.
4. `44c58c9eb56c1b525255043fc2254d531108ff1d` aligns plugin, MCP, curator, and synthesizer guidance with numerical claims remaining proposed after checks and retaining evidence until independent scoped review. Analytical and assumption grounding rules remain unchanged. References describe `recover_pending_batch` and the explicit `MCP_SERVER_SPECS` expected-name list. The local tool count is 14 plus optional `cluster_jobs`; no runtime registry was introduced. ROADMAP now maps maintained checks to their actual evidence boundaries instead of blanket live passes. COVERAGE labels old counts, removed modules, and legacy executables historical. CHANGELOG records maintenance behavior without new whole-suite counts.

Application-file changes are prose only. An AST comparison that removes string constants and docstrings found no executable-structure change in the five touched application files. Evidence is in `validation-final-consistency.txt`. No README, `docs/assets/`, immutable canon, contract, runtime architecture, user workspace, client settings, main checkout, remote job, or package-release operation was changed.

## Context and selected shape

Read worker protocol, final review queue, data follow-up, installation, trust follow-up, and execution reports. Inspected the browser suites and real server/bundle path, public study aggregation and `RegimeCoverage`, doctor and activation parser, affected fixtures and their existing controls, MCP registration/descriptions/schema, numerical agent instructions, accepted ADRs, verification/research-loop/install references, architecture, release checker, and CI commands. Performed repository-wide relevant terminology searches before and after edits.

The data owner remains the existing RunCard schema and public study service. A separate fake convergence flag was rejected. Doctor keeps its existing one-row status/detail contract rather than adding a second state model. Browser fixtures use an ordinary reusable helper module rather than importing an executable suite. These choices follow the read Laziness Protocol principle. The read Test Behavior, Not Implementation principle led to public study outcomes, actual browser observations, and diagnostic states with positive controls.

Frozen expectations were recorded in `validation-expectations.md` before edits. The initial coverage sketch used a six-run partial-control example. The actual positive control uses three explicit states, with 33.3% and 100% expectations fixed and observed passing before the legacy expectation changed. This is a smaller fixture, not relaxed convergence semantics. The existing six-run negative fixture remains six runs.

Per parent direction this worker performed its delegated implementation directly. The scoped no-comments pass removed one obsolete private gating docstring and the browser launch explanatory comment during extraction. No suppressions or workaround comments were added. Existing unrelated comments were not churned. Unslop and technical-writing passes covered the changed instructions, references, commit messages, and this report. Parent-assigned fresh independent review remains separate.

## Evidence

All evidence files are under `/tmp/lemmata-hillclimb.SWoOt5/`. Commands run from the validation worktree through its isolated `uv` environment.

| Check | Before | After | Evidence |
|---|---:|---:|---|
| Three unchanged reported pytest cases | 3 failed / 3 | 0 failed / 3, included in the 10-case exact set | `validation-known-before.txt`, `validation-exact-after.txt` |
| New explicit point-coverage control | 0 failed / 1 on unchanged runtime before expectation edit | 0 failed / 1 | `validation-coverage-control-before.txt`, `validation-exact-after.txt` |
| Six doctor activation controls | 0 failed / 6 on unchanged runtime before expectation edit | 0 failed / 6 | `validation-doctor-controls.txt`, `validation-exact-after.txt` |
| Original actual browser suite | 0 failed / 8 | 0 failed / 8 | `validation-browser-before.txt`, `validation-browser-built-after.txt` |
| Follow-up actual browser suite | 0 failed / 8 | 0 failed / 8 | `validation-browser-followup-before.txt`, `validation-browser-followup-built-after.txt` |
| Browser Ruff | 19 diagnostics | 0 diagnostics | `validation-browser-ruff-before.txt`, `validation-browser-ruff-after.txt` |

Exact fixture/control set command:

```sh
uv run python -m pytest tests/test_plugins.py::test_studies_grouping_2d_heatmap_and_silent_binary_guard tests/test_plugins.py::test_study_coverage_uses_explicit_point_assessments tests/test_cli.py::test_lemmata_doctor_offline_checks tests/test_telemetry.py::test_doctor_warns_when_lemmata_pending_in_acpira_state_json tests/test_telemetry.py::test_doctor_separates_installation_from_activation -o addopts='--strict-markers' -q
```

Result: 10 passed, no skips (`validation-exact-after.txt`). The original reproduction command selected only the three old test names.

Broader fixture gate:

```sh
uv run python -m pytest tests/test_plugins.py tests/test_cli.py tests/test_telemetry.py tests/test_audit_data_regressions.py tests/test_audit_installation_regressions.py -o addopts='--strict-markers' -q -rs
```

Result: 131 passed, no skips (`validation-fixtures-after.txt`). Worktree-local frontend dependencies were installed, so frontend checks did not skip.

Guidance and protocol gate:

```sh
uv run python -m pytest tests/test_mcp_wire.py tests/test_batch_recovery.py tests/test_trust_followup.py tests/test_audit_trust_regressions.py tests/test_curator.py tests/test_organizer.py tests/test_external_release.py -o addopts='--strict-markers' -q -rs
```

Result: 117 passed, no skips (`validation-guidance-after.txt`). Earlier narrower guidance/protocol gate passed 90 cases (`validation-policy-wire-after.txt`). The final prose edit qualifies automatic verification as numeric explicitly; no behavior changed after this gate.

Browser commands:

```sh
uv run python tests/browser_data_regressions.py
uv run python tests/browser_data_followup.py
```

Actual Chrome version: 159.0.8154.113. Both final scripts emit and assert source under `/private/tmp/lemmata-hillclimb.SWoOt5/validation/packages/lemmata-cli/src/lemmata_cli/view_server.py` and bundle under the same worktree's `assets/research_canvas.js`. Scientific fixtures use `TemporaryDirectory`, and shared population/server helpers assert the OS temporary boundary. `uv sync --all-packages` and imports of CLI/core/runs/knowledge packages are recorded in `validation-sync.txt` and `validation-imports.txt`. No root dependency fallback was necessary.

Worktree-owned `npm --prefix vscode-extension ci --ignore-scripts` and `npm --prefix vscode-extension run build` succeeded (`validation-npm.txt`, `validation-build.txt`). `git diff --exit-code -- packages/lemmata-cli/src/lemmata_cli/assets vscode-extension/media vscode-extension/dist` was empty (`validation-bundle-equality.txt`). Both final browser runs followed this build.

Changed Python paths pass Ruff (`validation-ruff-final.txt`). Canonical `uv run mypy packages` passes all 77 source files (`validation-mypy-packages.txt`). `git diff e0127e6 --check` passes. Consistency and scope checks are in `validation-final-consistency.txt`, `validation-doc-consistency-before.txt`, `validation-doc-consistency-after.txt`, and `validation-stale-guidance-search.txt`.

## Failed experiment and limits

The first browser extraction bound mode as an optional second positional callback argument. Playwright supplied a request in that position, so the dense scenario never applied and the follow-up suite timed out after two passing observations. The error is recorded in `validation-browser-followup-after.txt`. This experiment was not committed. The accepted factory creates a route callback with one argument and stable scenario ownership. The unchanged scientific assertions then passed all eight cases against the built worktree bundle.

A five-file targeted mypy invocation reported 25 dependency-alias diagnostics in curator/synthesizer (`validation-mypy-final.txt`). The canonical package-wide command resolves the module graph and passes. No type or executable code was modified to suppress those diagnostics.

No proven remaining defect in this assigned fixture/helper/guidance slice. These runs are correctness checks, not performance measurements. Browser scenarios use synthetic studies; dense/legacy/missing/nonfinite transport variants deliberately adapt RPC responses. No native VS Code/Acpira activation, live model, live SSH/Slurm, live upgrade, or external-corpus result is claimed. Full integrated suite counts, final HPC admission/recovery status, A4 provenance/reload residual, and fresh independent review are root-owned. Root should reconcile concurrent HPC documentation after integration. Historical reference evidence remains explicitly historical, and comprehensive README/promotional-image work remains deferred.
