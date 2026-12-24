# PASS — CI browser gates and release bundle order

- Base: `3534b442636fcad26bc03978c3a9862a80ab46b1`.
- Offline fixture commit: `8449902edfaefea1cb1407952bad6e1a14ab8a3a`.
- Workflow/final commit: `b008a9025c2b6f48deb4ca79613da30f3144692b`.
- Worktree: `/tmp/lemmata-hillclimb.SWoOt5/ci-coverage` (resolves under `/private/tmp`). Tracked working tree is clean.
- No main-checkout changes, original audit edits, action version upgrades, publishing, external messaging, or remote workflow execution.

## Changes

The existing frontend CI job owns the shared frontend build. It now installs Python 3.12 with the existing setup-uv action version, syncs the dev group, installs Playwright Chromium and Linux system dependencies, builds/typechecks and compares tracked bundles, and runs both unchanged standalone data browser regression programs. A failed assertion, browser launch failure, or dependency failure exits the job unsuccessfully. No skip or failure-to-success conversion was added.

Both existing synthetic UI evaluation fixtures also run in their default dark/light themes. These are fixed local browser evaluations with a real loopback service, generated scientific fixtures and simulated Acpira bridge; they do not run native hosts, external models or remote Slurm. Their reports/screenshots are uploaded even on failure; an absent report only affects the diagnostic upload, never the failed test result. Scope is documented in `tests/COVERAGE.md`.

Release now orders frontend install/typecheck/build and tracked-bundle equality ahead of release readiness, isolated wheel checks, unified wheel/sdist creation and VSIX packaging. The package step does not rebuild the frontend. Both artifact families consume the verified outputs of the same build; their CLI and VS Code entry bundles remain intentionally different entry points. Existing publication jobs are untouched.

The independently requested offline fixture correction emulates rsync writing to its actual `argv[-1]` receiver directory. It asserts the temporary-workspace boundary, separation from the final destination, delayed publication, exact received checksum/byte count/content, exclusion and preservation of an existing unrelated JSON result, receiver cleanup, and no runner call after the auth breaker trips. Runtime behavior is unchanged. The newly introduced explanatory comment was removed at the lead's request in the second commit; preexisting unrelated comments remain.

## Evidence and commands

Logs are siblings of this report, prefixed `ci-coverage-`.

| Check | Command / observation | Result | Evidence |
|---|---|---|---|
| Original offline fixture | Lead's `uv run pytest evals/test_offline_harness.py -ra` at base | 8 passed, 1 failed: mock wrote to published target; accurate receipt therefore had no received summary | `integration-offline-second.txt` |
| Corrected offline suite | `uv run pytest evals/test_offline_harness.py -ra` | 9 passed, 0 failed, 0 skipped | `ci-coverage-offline.txt` |
| Fixture lint | `uv run ruff check evals/test_offline_harness.py` | Passed after correcting import order | `ci-coverage-offline-lint.txt` |
| Python dev dependencies | `uv sync --group dev` | Passed, isolated worktree `.venv` | `ci-coverage-sync.txt` |
| Frontend install | `npm --prefix vscode-extension ci` | Passed | `ci-coverage-npm-ci.txt` |
| Frontend typecheck | `npm --prefix vscode-extension run typecheck` | Both TypeScript configurations passed | `ci-coverage-typescript.txt` |
| Frontend build | `npm --prefix vscode-extension run build` | Passed, both frontend variants plus extension host | `ci-coverage-build.txt` |
| Tracked bundle equality | `git diff --exit-code -- vscode-extension/media packages/lemmata-cli/src/lemmata_cli/assets` | Exit 0; no generated assets committed | Direct execution and clean status |
| Data browser regressions | `uv run python tests/browser_data_regressions.py` | 8 passed, 0 failed | `ci-coverage-browser-data.txt` |
| Data browser follow-up | `uv run python tests/browser_data_followup.py` | 8 passed, 0 failed | `ci-coverage-browser-followup.txt` |
| Full UI fluxonium | `uv run python -m evals.ui_hillclimb --fixture fluxonium --out /tmp/lemmata-hillclimb.SWoOt5/ci-coverage-ui-fluxonium` | 137 passed, 0 failed, both themes | `ci-coverage-ui-fluxonium.txt`, `ci-coverage-ui-fluxonium/ui_report.json` |
| Full UI transmon | Equivalent command with `--fixture transmon` and transmon output directory | 137 passed, 0 failed, both themes | `ci-coverage-ui-transmon.txt`, `ci-coverage-ui-transmon/ui_report.json` |
| Release readiness | `uv run python scripts/check_release_readiness.py --verify-wheels` | Static checks plus exact modular/unified wheel provenance and isolated install checks passed | `ci-coverage-release-readiness.txt` |
| Unified Python release artifacts | `uv build --out-dir dist/python` | Wheel and sdist built successfully | `ci-coverage-python-dist.txt` |
| VSIX artifact | `npm run package` in `vscode-extension` | VSIX built successfully | `ci-coverage-vsix.txt` |
| Artifact bundle identity | Read wheel/VSIX with `zipfile`, sdist with `tarfile`; compare every CLI asset to the built CLI tree, every VSIX media asset and extension host bundle to the built extension tree | All byte comparisons passed; wheel contains all 23 CLI asset files | `ci-coverage-package-assets.txt` |
| Workflow readiness | PyYAML parse of both workflows, `bash -n` of every run body; manually inspect ordered steps | 2 CI jobs and 4 release jobs parse; all shell bodies pass syntax check | `ci-coverage-workflow-parse.txt` |
| Playwright setup command | `uv run playwright install --help` | Installed CLI supports `--with-deps chromium` | `ci-coverage-playwright-install-help.txt` |
| Source provenance | Import view server, HPC adapter and UI evaluator, assert resolved paths under worktree | All paths confined to assigned worktree | `ci-coverage-source-origins.txt` |

Browser runs used local Chrome `159.0.8154.113` via the existing helpers; hosted Linux CI will provision Playwright Chromium. The data scripts emitted their own view-server and bundle provenance assertions. The relevant paths were:

```text
/private/tmp/lemmata-hillclimb.SWoOt5/ci-coverage/packages/lemmata-cli/src/lemmata_cli/view_server.py
/private/tmp/lemmata-hillclimb.SWoOt5/ci-coverage/packages/lemmata-cli/src/lemmata_cli/assets/research_canvas.js
/private/tmp/lemmata-hillclimb.SWoOt5/ci-coverage/packages/lemmata-hpc/src/lemmata_hpc/adapter.py
/private/tmp/lemmata-hillclimb.SWoOt5/ci-coverage/evals/ui_hillclimb.py
```

The data/GUI programs and runtime sources were unchanged from the base throughout these local checks. The final changes after successful checks were workflow/reference-document edits and removal of one test comment. No CI-shape-only tests were added. Project-wide search confirmed the workflow command names agree with current helpers, evaluation usage and maintained coverage guidance.

## Limits and next review targets

No hosted Ubuntu/GitHub Actions run was launched. Local browser checks establish behavior on this Mac/Chrome environment, not native VS Code/Acpira activation or cross-platform rendering. The new synthetic UI gates add two fixed local fixtures; no performance benchmark or new universal runtime limit is claimed. `npm ci` reported the existing dependency tree's one low-severity advisory; dependencies and lockfile were not changed.

Lead review targets: final CI command exit propagation and setup; final release order; independent browser and exact packaged-artifact checks after integration. The original checksum assertion was preserved and strengthened, not weakened to accommodate the accurate receipt. The intentional fixture expectation change is only that a successful mock transfer writes into the receiver requested by the adapter, leaving publication to runtime code.
