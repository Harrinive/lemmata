# Final Artifact, Browser, and Full-Gate Verification Report

**Verdict:** PASS

## 1. Revision, Workspace, and Provenance

- **HEAD SHA:** `657e8de65363653179dce9930468a69a70b48141`
- **Branch:** `codex/package-audit-hillclimb`
- **Share workspace:** `/Users/harry/.acpira/accounts/antigravity/f1fa6b6f-9687-4db7-ba0c-912d490c362b/.gemini/antigravity-cli/worktrees/341d1e9c-5dd9-457a-95f9-6ed1ec38ead0/swarm-artifact-verifier-e7d60588`
- **Artifacts directory:** `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts`
- **Tracked working tree status (start and end):**
  - `git status --short -uno`: empty (0 modified/staged/deleted tracked files)
  - `git diff --stat`: empty
  - `git status --short`: `?? docs/audits/` (preexisting untracked audit directory inherited from the parent checkout; left untouched; zero new untracked files or `.vsix` / `dist-python` outputs written to the workspace)
- **Imported module provenance** (all resolved strictly under the share workspace; recorded in [module-provenance.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/module-provenance.log)):
  - `lemmata_core`: `.../packages/lemmata-core/src/lemmata_core/__init__.py`
  - `lemmata_kg`: `.../packages/lemmata-kg/src/lemmata_kg/__init__.py`
  - `lemmata_cli`: `.../packages/lemmata-cli/src/lemmata_cli/__init__.py`
  - `lemmata_hpc`: `.../packages/lemmata-hpc/src/lemmata_hpc/__init__.py`
  - `lemmata_runs`: `.../packages/lemmata-runs/src/lemmata_runs/__init__.py`
  - `lemmata_gc`: `.../packages/lemmata-gc/src/lemmata_gc/__init__.py`
  - `lemmata_upstream`: `.../packages/lemmata-upstream/src/lemmata_upstream/__init__.py`
  - `lemmata_verify`: `.../packages/lemmata-verify/src/lemmata_verify/__init__.py`
  - `evals.ui_hillclimb`: `.../evals/ui_hillclimb.py`
  - Both standalone browser regression suites also emitted provenance JSON confirming `view_server.py` and `packages/lemmata-cli/src/lemmata_cli/assets/research_canvas.js` loaded from this exact share workspace.

## 2. Gate-by-Gate Summary

| Gate | Command | Result | Counts / Details | Evidence |
|---|---|---|---|---|
| Python dev sync | `uv sync --group dev` | PASS | Isolated share-workspace `.venv` (CPython 3.12.2) | [uv-sync.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/uv-sync.log) |
| Frontend install | `npm --prefix vscode-extension ci` | PASS | 38 packages installed; 1 preexisting low-severity audit advisory unchanged | [npm-ci.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/npm-ci.log) |
| Frontend typecheck | `npm --prefix vscode-extension run typecheck` | PASS | Both `tsconfig.json` and `tsconfig.webview.json` exited 0 | [frontend-typecheck.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/frontend-typecheck.log) |
| Frontend build | `npm --prefix vscode-extension run build` | PASS | Built `dist/extension.js` (171.8 KB), `media/workbench.*` + 20 fonts, and CLI `research_canvas.*` + 20 fonts | [frontend-build.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/frontend-build.log) |
| Tracked bundle equality | `git diff --exit-code -- vscode-extension/media packages/lemmata-cli/src/lemmata_cli/assets` | PASS | Exit code 0; zero drift between rebuilt and tracked bundles | Verified directly |
| Release readiness (`--verify-wheels`) | `uv run python scripts/check_release_readiness.py --verify-wheels` | PASS | Static checks + modular/unified wheel provenance & isolated install checks passed | [release-readiness.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/release-readiness.log) |
| Unified Python wheel & sdist build | `uv build --out-dir /tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/dist-python` | PASS | Built `lemmata-0.4.0-py3-none-any.whl` and `lemmata-0.4.0.tar.gz` | [uv-build.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/uv-build.log) |
| VSIX build | `npm --prefix vscode-extension run package -- --out /tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/lemmata-vscode.vsix` | PASS | Packaged 30 files (1.11 MB) directly outside the workspace | [vsix-build.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/vsix-build.log) |
| Exact asset byte comparison | `uv run python /tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/verify_packaged_assets.py` | PASS | 23/23 CLI wheel assets, 23/23 CLI sdist assets, 23/23 VSIX media assets, 2/2 VSIX dist files matched byte-for-byte | [packaged-assets-verification.json](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/packaged-assets-verification.json) |
| Browser data regressions | `uv run python tests/browser_data_regressions.py` | PASS | 8 passed, 0 failed (Chrome `159.0.8154.113`) | [browser-data-regressions.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser-data-regressions.log) |
| Browser data follow-up | `uv run python tests/browser_data_followup.py` | PASS | 8 passed, 0 failed (Chrome `159.0.8154.113`) | [browser-data-followup.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser-data-followup.log) |
| Stale proposal browser closure check | `uv run python /tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser_approval_closure_check.py` | PASS | Conflict label `Modified since draft` count = 1; approval rejected (`Proposal is stale: graph changed since preview. Generate a new proposal for review.`); `2 MHz` correction preserved; 0 page errors; zero behavioral assertion changes | [browser-approval-closure.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser-approval-closure.log), [browser-approval.json](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser-approval-closure/browser-approval.json), [browser-approval-script.diff](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser-approval-script.diff) |
| Synthetic UI eval (`fluxonium`) | `uv run python -m evals.ui_hillclimb --fixture fluxonium --out /tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/ui-fluxonium` | PASS | 137 passed, 0 failed across invariants I1–I7, 10 surfaces (dark & light themes), 17 screenshots | [ui-fluxonium.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/ui-fluxonium.log), [ui_report.json](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/ui-fluxonium/ui_report.json) |
| Synthetic UI eval (`transmon`) | `uv run python -m evals.ui_hillclimb --fixture transmon --out /tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/ui-transmon` | PASS | 137 passed, 0 failed across invariants I1–I7, 10 surfaces (dark & light themes), 17 screenshots | [ui-transmon.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/ui-transmon.log), [ui_report.json](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/ui-transmon/ui_report.json) |
| Full pytest + offline eval | `uv run --offline python -m pytest tests evals/test_offline_harness.py -q -ra -o addopts='--strict-markers'` | PASS | 750 passed, 2 skipped (only the 2 expected optional external-corpus skips in `tests/test_kg_org_benchmark.py:131` and `:184`), 0 failed | [pytest-full.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/pytest-full.log) |
| Tracked Python Ruff | `git ls-files -z '*.py' \| xargs -0 uv run ruff check` | PASS | All checks passed (0 warnings/errors) | [ruff.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/ruff.log) |
| Mypy across all packages | `uv run mypy packages` | PASS | Success: no issues found in 80 source files | [mypy.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/mypy.log) |
| Workflow YAML & shell check | PyYAML parse of `.github/workflows/*.yml` + `bash -n` on every `run:` block | PASS | 2 workflows (`ci.yml`: 2 jobs / 16 run blocks; `release.yml`: 4 jobs / 10 run blocks); all 26 run blocks valid | [workflow-check.log](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/workflow-check.log) |

## 3. Packaged Artifact Byte-for-Byte Verification

Verification script: [verify_packaged_assets.py](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/verify_packaged_assets.py)
Verification output: [packaged-assets-verification.json](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/packaged-assets-verification.json)

| Artifact | Path | Size (bytes) | SHA-256 | Byte Comparison |
|---|---|---:|---|---|
| Unified Python wheel | `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/dist-python/lemmata-0.4.0-py3-none-any.whl` | 1,743,889 | `35840b54f593f0fa244278afd8d351837f2f0c5412a4bee455ed57e1703b5e8d` | 23/23 `lemmata_cli/assets/*` files match `packages/lemmata-cli/src/lemmata_cli/assets` byte-for-byte |
| Unified Python sdist | `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/dist-python/lemmata-0.4.0.tar.gz` | 1,670,741 | `81462713597a58bb138fead8da97de7f5e9934f964fde121e55e6a758961a5c7` | 23/23 `packages/lemmata-cli/src/lemmata_cli/assets/*` files match disk byte-for-byte |
| VS Code VSIX | `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/lemmata-vscode.vsix` | 1,161,675 | `1bec10d4f1fef22e195f1bc836c23f7d21e83eeba9b29facfe58a64e6c0e5fd7` | 23/23 `extension/media/*` files match `vscode-extension/media` and 2/2 `extension/dist/*` (`extension.js`, `extension.js.map`) match `vscode-extension/dist` byte-for-byte (30 total VSIX entries) |

## 4. Stale Proposal Closure Check Details

Adapted script: [browser_approval_closure_check.py](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser_approval_closure_check.py)
Diff vs original `/tmp/lemmata-hillclimb.SWoOt5/browser_approval_final_check.py`: [browser-approval-script.diff](/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser-approval-script.diff) — modifies ONLY `EXPECTED_REPO_ROOT` provenance check and `output` directory; zero behavioral assertion changes.

Observed results:
- `before`: `"Human correction: the gap is 2 MHz."`
- `correction_in_diff`: `false` (stale diff showed original `2 GHz` text)
- `conflict_label_count`: `1` (`Modified since draft` rendered)
- `approval_response`: `{"error": "Proposal is stale: graph changed since preview. Generate a new proposal for review."}`
- `after`: `"Human correction: the gap is 2 MHz."` (exact preservation of human correction)
- `console_errors`: `[]`
- Screenshots saved at:
  - `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser-approval-closure/stale-approval-before.png`
  - `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts/browser-approval-closure/stale-approval-after.png`

## 5. Explicit Unobserved Limits

The following environments and operations were intentionally not executed in this local verification pass and remain unobserved:

1. **Hosted Linux CI (GitHub Actions):** Workflow files were parsed with PyYAML and all 26 `run:` blocks passed `bash -n`, but no remote GitHub Actions runner (Ubuntu/Playwright Chromium provisioning) was triggered.
2. **Native desktop/IDE clients:** Browser suites and synthetic UI evaluations ran headless against local Google Chrome (`159.0.8154.113`) with a loopback view server and simulated Acpira bridge; real VS Code Extension Host activation, native Acpira host integration, and cross-platform rendering remain unobserved.
3. **Live Slurm / remote HPC clusters:** All HPC/transfer tests used local stand-ins and offline fixtures; no external SSH or Slurm cluster jobs were submitted.
4. **Live upgrades, publishing, and distribution:** No PyPI upload, VS Code Marketplace release, `git push`, or live self-upgrade against external package indexes was executed.
5. **Optional external benchmark corpora:** The 2 optional external-corpus benchmark tests (`tests/test_kg_org_benchmark.py:131` and `:184`) were skipped because external corpora A and B are not configured in this environment.
