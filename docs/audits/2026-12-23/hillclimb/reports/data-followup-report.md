# PASS — data review follow-up

Worktree `/tmp/lemmata-hillclimb.SWoOt5/data-followup`, branch `codex/hillclimb-data-followup`; clean. Exact base `21fa13f11d1f20998fa48a848a4fd09dc4b106cc`. Final `7da37ef83260381faed9a5b5d0f0f45d121bbee4`. No integration or push.

## Changes and ownership

Kept the existing dataset inspector's per-file/per-NPZ-member error boundary and its 10,000-byte header bound. Considered broadly catching parser exceptions in every caller versus validating and normalizing once in `_npy_metadata`; chose the latter. NPY v3 now validates length, UTF-8/literal parsing, exact required fields, nonnegative integer tuple shape, boolean order and dtype. Corrupt headers return ValueError to existing inspection boundaries; one corrupt NPZ member leaves safe members visible. Object/pickle rejection and bounded metadata remain intact.

Kept existing heatmap overlap membership and worst health, adding a separate finite contributor ID array to the shared cell summary instead of changing overlap semantics. Built-in and saved views transport that array to the shared renderer. Dense and sparse labels distinguish `2 overlapping runs: s1, s2` from `Value from 1 finite contributor: s1`; multiple contributors are explicitly means. Aggregate cells retain no single-run click target. Stepper returns only the observations computed from selected rows; existing no-run-row legacy fallback remains. Comparator public contracts now describe physical bare keys and numerical `num.` keys.

Read worker protocol and reports, reviewer minimal probes, dataset parser and inspection callers, comparator contracts, selected-step aggregation and pin behavior, shared heatmap summary/render paths and both callers, existing regression fixture/server and array tests. Prior whole-project dependency inventory is in data-report.md and review inventory in data-review.md; this bounded repair reused that map and personally inspected changed sources. No schema, contracts, canons, README, marketing assets, user data, global configuration or native client state changes. Only required tracked frontend JavaScript bundles regenerated.

## Commits

- `556683f0f81acb6d7a098d23c8572315c6adc43e`: malformed v3 normalization and 23 frozen Python cases.
- `c857ac4a1a0a463823fbf4e19843c71151a86997`: comparator API docstring consistency.
- `801a0ff50197048b50485c051b00a27a7e141e40`: selected-observation provenance across stepper/heatmap display, 8 browser cases, rebuilt bundles.

- `7da37ef83260381faed9a5b5d0f0f45d121bbee4`: comparison loading text says shared parameter coordinates; regenerated bundles. Parent requested final visible-label consistency check; remaining physical references are actual physical diff columns or compatibility API fields. Build/typecheck and existing 8-case browser reran successfully after this wording change.

## Verification

All evidence filenames below are under `/tmp/lemmata-hillclimb.SWoOt5/`.

- New Python regression `uv run python -m pytest tests/test_data_header_followup.py -q`: **20 failed / 23 total before**, frozen at exact base before implementation. Cases include reviewer short-length, invalid literal and missing-fields NPY/NPZ variants plus malformed shape/order/dtype/top-level/UTF-8/truncated-body variants and valid Unicode v3 control. The unchanged contract already handled invalid UTF-8 (two cases) and valid control. Evidence `data-followup-headers-before.txt`.
- Targeted array gate `uv run python -m pytest tests/test_data_header_followup.py tests/test_dataset_browser.py tests/test_audit_data_regressions.py -q`: **0 failed / 47 total**, `data-followup-headers-after.txt`. Existing tests measure actual ZIP stream byte bounds, oversized-member rejection, read-only NPY slice mapping, valid numeric arrays, complex projections and Unicode metadata.
- Final Python gate `uv run python -m pytest tests/test_data_header_followup.py tests/test_audit_data_regressions.py tests/test_dataset_browser.py tests/test_runs.py tests/test_study_inspection.py -q`: **0 failed / 62 total**, `data-followup-gate.txt`.
- New actual browser `uv run python tests/browser_data_followup.py`: **5 failed / 8 total before**, **0 failed / 8 total after**. Frozen baseline rerun uses exact-base review-data checkout and explicit package paths through `run-followup-baseline.py`; output `data-followup-browser-frozen-before.txt`. Final `data-followup-browser-after.txt` checks 25×25 dense finite contributor wording, aggregate click retention, saved view contributor wording/non-clickability, stored s4=null selected stepper, missing/non-numeric selected observations, and legacy heatmap/stepper fallback. Baseline script's `Runs: s4` assertion was whitespace-normalized to accept actual newline layout, then the identical final script reran against exact base; scientific expectations never changed. Non-numeric case uses transported string `NaN`, not a JavaScript IEEE NaN injection.
- Existing actual browser `uv run python tests/browser_data_regressions.py`: **0 failed / 8 total**, `data-followup-browser-existing.txt`. Empty selections, finite pins, duplicate means/IDs, unchecked convergence and ambiguity controls remain valid. Chrome **159.0.8154.113**. Browser script asserts module and bundle resolve under its current worktree; rebuilt checked-in assets served by actual backend.
- Reviewer minimal header probe `uv run python /tmp/lemmata-hillclimb.SWoOt5/review_data_headers.py`: **6/6 calls return expected readable errors**; all three NPZ cases retain `/safe`. `data-followup-review-headers.txt`.
- `npm --prefix vscode-extension run build` and `npm --prefix vscode-extension run typecheck` pass; `data-followup-build.txt`, `data-followup-typecheck.txt`. Worktree-owned `npm ci --ignore-scripts`, no symlink.
- `uv run mypy packages/lemmata-runs/src/lemmata_runs/dataset_browser.py packages/lemmata-runs/src/lemmata_runs/store.py` passes; `data-followup-mypy.txt`. Changed Python source/new Python test Ruff passes. Source-only whitespace diff check passes.
- Isolated `uv sync --all-packages`; module-path assertions recorded in `data-followup-imports.txt` resolve under `/private/tmp/lemmata-hillclimb.SWoOt5/data-followup/packages/`. Project source consistency search recorded in `data-followup-consistency.txt`.

## Remaining issues and limits

No proven remaining failure among the three requested review findings. No native VS Code/Acpira, remote array, peak-memory or throughput measurement. Full application suite was not run. Large NPZ slice requests retain the intentional existing preview budget/rejection policy. Legacy response and dense-size variants are synthetic RPC responses around the actual server/frontend; the null pinned-stepper rows are actually stored through LemmataRunStore. Root independently repeats reviewer probes before acceptance.
