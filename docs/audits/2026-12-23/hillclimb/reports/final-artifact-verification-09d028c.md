# Final Artifact & Gate Verification — `09d028c90c358dbec68cf41b49cdba9008516f96`

- **Verdict:** **PASS**
- **Exact HEAD:** `09d028c90c358dbec68cf41b49cdba9008516f96`
- **Verification Workspace:** `/Users/harry/.acpira/accounts/antigravity/f1fa6b6f-9687-4db7-ba0c-912d490c362b/.gemini/antigravity-cli/worktrees/341d1e9c-5dd9-457a-95f9-6ed1ec38ead0/swarm-final-verifier-8d30afae`
- **Artifacts & Logs Directory:** `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts-final/`

## 1. Revision & Provenance

- `git rev-parse HEAD`: `09d028c90c358dbec68cf41b49cdba9008516f96`
- `git status --short -uno` (start & end): empty (zero tracked modifications)
- `git diff --stat` (end): empty (`git status --short` shows only preexisting untracked `?? docs/audits/`)
- `git diff 657e8de..09d028c -- vscode-extension/ plugins/lemmata/ui/ packages/lemmata-cli/src/lemmata_cli/assets/ README.md docs/assets/ contracts/`: empty (0 lines changed)
- Imported Python package `__file__` provenance (`static-and-provenance.log`) — all 8 packages resolve inside the share workspace:
  - `lemmata_cli`: `.../swarm-final-verifier-8d30afae/packages/lemmata-cli/src/lemmata_cli/__init__.py`
  - `lemmata_core`: `.../swarm-final-verifier-8d30afae/packages/lemmata-core/src/lemmata_core/__init__.py`
  - `lemmata_gc`: `.../swarm-final-verifier-8d30afae/packages/lemmata-gc/src/lemmata_gc/__init__.py`
  - `lemmata_hpc`: `.../swarm-final-verifier-8d30afae/packages/lemmata-hpc/src/lemmata_hpc/__init__.py`
  - `lemmata_kg`: `.../swarm-final-verifier-8d30afae/packages/lemmata-kg/src/lemmata_kg/__init__.py`
  - `lemmata_runs`: `.../swarm-final-verifier-8d30afae/packages/lemmata-runs/src/lemmata_runs/__init__.py`
  - `lemmata_upstream`: `.../swarm-final-verifier-8d30afae/packages/lemmata-upstream/src/lemmata_upstream/__init__.py`
  - `lemmata_verify`: `.../swarm-final-verifier-8d30afae/packages/lemmata-verify/src/lemmata_verify/__init__.py`

## 2. Frontend & Exact Artifact Rebuilds

| Check | Result | Log |
| --- | --- | --- |
| `npm --prefix vscode-extension ci` | PASS (38 packages added) | `frontend-vsix.log` |
| `npm --prefix vscode-extension run typecheck` | PASS (`tsconfig.json` + `tsconfig.webview.json`) | `frontend-vsix.log` |
| `npm --prefix vscode-extension run build` | PASS (`dist/extension.js`, `media/`, `lemmata_cli/assets/`) | `frontend-vsix.log` |
| `git diff --exit-code -- vscode-extension/media packages/lemmata-cli/src/lemmata_cli/assets` | PASS (clean, exit 0) | `frontend-vsix.log` |
| `uv run python scripts/check_release_readiness.py --verify-wheels` | PASS (`static + wheel install`) | `release-and-packaging.log` |
| `uv build --out-dir .../artifacts-final/dist-python` | PASS (wheel + sdist built) | `release-and-packaging.log` |
| `npm --prefix vscode-extension run package -- --out .../artifacts-final/lemmata-vscode.vsix` | PASS (30 files) | `frontend-vsix.log` |
| `verify_packaged_assets.py` byte-for-byte parity | PASS (23/23 wheel, 23/23 sdist, 23/23 VSIX media, 2/2 VSIX dist) | `asset-verification-summary.json` |

### Built Artifacts (SHA-256 & Sizes)

| Artifact | Path | Size (bytes) | SHA-256 |
| --- | --- | ---: | --- |
| Python wheel | `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts-final/dist-python/lemmata-0.4.0-py3-none-any.whl` | 1,743,896 | `dde25733e4590fd346ead6197cf44ea92b166c076d9863554377f48772d84b45` |
| Python sdist | `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts-final/dist-python/lemmata-0.4.0.tar.gz` | 1,670,743 | `c3d1f2a1d0b3a914ed7cfb86c1853f4a2e0e600d3a645bfce6b45c9526fd8fcc` |
| VS Code VSIX | `/tmp/lemmata-hillclimb.SWoOt5/closure/artifacts-final/lemmata-vscode.vsix` | 1,161,675 | `a6f03a3b151a9fc5029b67221a20f51cc8ff60e3e649d8c213be624e58fd5a99` |

## 3. Full Python, Offline Eval, Static, and Browser Regression Checks

| Gate | Command | Result | Log |
| --- | --- | --- | --- |
| Full pytest + offline evals | `uv run --offline python -m pytest tests evals/test_offline_harness.py -q -ra -o addopts='--strict-markers'` | **752 passed, 2 skipped** (119.97s; only `test_kg_org_benchmark.py:131,184` optional external corpora A/B) | `pytest-and-evals.log` |
| Ruff lint | `git ls-files -z '*.py' \| xargs -0 uv run ruff check` | **All checks passed!** | `static-and-provenance.log` |
| Mypy static types | `uv run mypy packages` | **Success: no issues found in 80 source files** | `static-and-provenance.log` |
| Browser regressions | `uv run python tests/browser_data_regressions.py` | **8/8 passed** (0 failed; Chromium `159.0.8154.113`, workspace bundle verified) | `browser-regressions.log` |
| Browser follow-up | `uv run python tests/browser_data_followup.py` | **8/8 passed** (0 failed; Chromium `159.0.8154.113`, workspace bundle verified) | `browser-regressions.log` |
