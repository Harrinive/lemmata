# PASS — scientific coordinates, convergence evidence, complete comparisons, bounded NumPy previews

Goal: preserve the scientist's selected coordinates and the meaning of evidence through study aggregation, comparison, visualization, and dataset inspection.

Worktree `/tmp/lemmata-hillclimb.SWoOt5/data`, branch `codex/hillclimb-data`. Exact base `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`. Final `21fa13f11d1f20998fa48a848a4fd09dc4b106cc`. Clean worktree. No push, native client settings, real scientific data, README, docs/assets, or runtime state in the main checkout changed.

## Accepted commits

1. `1abb0bc2a6539ec3514ce6fc6dbccc5cddafade8` requires explicit nonempty complete RegimeCoverage and successful execution without warning/failure for converged counts. Adds unchecked, warned, and successful counts. Generic PASS, generic tolerance checks, and unchecked success do not establish convergence.
2. `170ea2215e0ac49c3490fa7e2dafc12860095c31` groups comparison coordinates into lists. Shared duplicate coordinates produce explicit ambiguous buckets with all constituent IDs. Missing/null requested coordinates remain unmatched. Bare keys select physical parameters; `num.` keys select numerical parameters. Unsupported keys raise an informative error. RPC preserves numerical prefixes.
3. `8da0bc0578bb75102716cee2017ac70776fd1f64` reads NPY/NPZ headers for metadata, maps numeric NPY slices read-only, and rejects NPZ members exceeding the existing 8 MiB preview budget before payload materialization. Error recommends NPY/HDF5 for bounded slices. Pickle rejection remains. NPY versions 1, 2, and 3 metadata are supported, including Unicode structured field names.
4. `284be22cb6e60419c9433dd919a62231c83d7979` preserves empty heatmap/stepper selections, values/counts/figures use the selected rows, and legacy fallback applies only without run rows. Both heatmaps use the same cell summarizer and show duplicate means, worst health, overlap counts, and all constituent IDs. Aggregate cells cannot open one run as though it produced the mean. Comparison ambiguity is visibly listed. Both React hosts display unchecked counts. Rebuilt checked-in standalone and VS Code JS bundles.
5. `21fa13f11d1f20998fa48a848a4fd09dc4b106cc` strengthens oversized-NPZ regression with actual ZIP stream byte accounting before rejection.

## Data shape and source/consumer map

Considered a new convergence-assessment schema versus the existing explicit RegimeCoverage. Retained the latter; general ToleranceCheck names/statuses do not reliably assert convergence. Considered implicit Cartesian pairing of duplicate coordinates versus explicit ambiguity; chose ambiguity, preserving all rows without inventing scientific pairings. Heatmap cell summaries retain value, health, and constituent run IDs, rather than one overwritten run ID.

- `lemmata_core/runs.py`: RunCard, physical/numerical ParameterSplit, ToleranceCheck, RegimeCoverage, StudyGroup. Contracts were read but unchanged.
- `lemmata_runs/store.py`: exported comparator, LemmataRunStore comparison wrapper; reused by `service_studies.py` and existing run tests. JSONL/SQLite consumers exercised by existing study tests.
- `lemmata_cli/service_studies.py`: grouping/record builder, axis extraction, comparison RPC payload. Callers through `view_server.py`, WorkbenchService and MCP compute. `service_base` loading and existing test fixtures establish storage boundary.
- `ComputeMatrixView.tsx`, `HeatmapExplorer.tsx`, `CustomViewsPane.tsx`, `ComparisonPane.tsx`, and shared `types.ts`: selected rows and counts, figures, saved declarative views, built-in heatmaps, comparison display.
- `plugins/lemmata/ui/compute_panel.tsx`: same service convergence count and unchecked label.
- `dataset_browser.py`: shared inspect/slice routes for NumPy and HDF5; exercised by direct dataset tests and data RPC/MCP tests.
- Existing controls in `test_runs.py`, `test_dataset_browser.py`, and `test_study_inspection.py` cover unique comparisons, explicit coverage, complex projections, array coordinates, pickle rejection, HDF5 bounding, saved pins, RPC confinement, and inspector operations.
- Final project consistency search is recorded in `data-consistency.txt` alongside this report.

## Verification and exact counts

Isolated dependencies installed with `uv sync --all-packages` and `npm ci --ignore-scripts` in this worktree. No node_modules symlink. `data-imports.txt` verifies all three changed Python modules import from `/private/tmp/lemmata-hillclimb.SWoOt5/data/packages/...`.

- Final regression file `tests/test_audit_data_regressions.py`: baseline **12 failed / 15 total**, final **0 failed / 15 total**. Baseline executed against a detached exact-base worktree, using the same isolated environment and explicit baseline package paths. `run-data-baseline.py` records the method and module path. Evidence `data-final-baseline.txt`.
- Focused gate `uv run python -m pytest tests/test_audit_data_regressions.py tests/test_dataset_browser.py tests/test_runs.py tests/test_study_inspection.py`: **0 failed / 39 total**, `data-after.txt`.
- Initial frozen 11-case regression subset had **9 failed / 11 total**, `data-baseline.txt`; missing-coordinate controls then reproduced **2 failed / 2 total** before repair, `data-incomplete-before.txt`.
- Actual browser regression `uv run python tests/browser_data_regressions.py`: exact-base assets/backend **6 failed / 8 total**, rebuilt assets/backend **0 failed / 8 total**, Chrome `159.0.8154.113`. Evidence `data-browser-final-baseline.txt` and `data-browser-final.txt`. Portable discovery uses LEMMATA_CHROME_BIN, installed macOS Chrome, or Playwright Chromium. Missing browser fails normally, not a passing skip.
- Browser observations: before, empty heatmap showed 14/40/80 and empty stepper showed 34.67 and three runs; after, no populated cells, no observable value, zero runs. Before saved duplicate cell showed 14; after both heatmaps show 12 and ×2, with s1/s2 retained. Before unchecked study showed 100%; after 0%. Ambiguous a1/a2/b1/b2 now visible. Nonempty pinned 80 and built-in duplicate mean are passing controls.
- Resource assertions count bytes returned by the actual ZipExtFile stream. Metadata for a 2,097,152-byte payload and rejection of a 16,000,000-byte oversized payload each deliver fewer than 4096 bytes. NPY slice test verifies read-only mapping and exact [2, 3] values. These are correctness/resource-bound checks, not throughput or peak-memory measurements.
- `npm --prefix vscode-extension run build`, `npm --prefix vscode-extension run typecheck`, changed-file Ruff, and mypy for the three changed Python modules pass. Evidence `data-build.txt`, `data-typecheck.txt`, `data-mypy.txt`. Generated JS contains upstream bundled string whitespace also produced by the build; source-only diff whitespace check passes.

Intentional test changes: the old categorical comparison test expected three rows chosen by overwrite. It now asserts three ambiguous buckets containing all 12 rows, followed by six correctly paired rows when `num.N_cut` is supplied. The initial new oversized-array test used a payload error field; inspection of the public API confirmed slice failures raise ValueError, so the test was corrected to the existing exception contract before accepting the repair. Its scientific expectation did not change.

## Limits and next review targets

No known failing requested case at final head. Native VS Code/Acpira interaction, large dense canvas interaction, remote datasets, peak memory, and throughput were not measured. The real browser check covers standalone sparse tables. NPZ members above the preview budget intentionally fail even for a tiny selection; they require exporting to NPY/HDF5. CSV/JSON eager parsing is unchanged and outside DATA-5's NumPy repair. Generic tolerance-only historical records now remain unchecked for convergence unless they contain explicit coverage; they still retain their general health classification.

Review coordinate namespace/missing-key behavior, coverage eligibility, header parsing and pre-materialization cap, and sparse/dense constituent-ID presentation. Legacy heatmap/stepper records without run rows retain their fallback source. Independent review remains the lead's next step, not an additional implementation gate imposed here.

Test Behavior, Not Implementation shaped the assertions around returned coordinates, all row IDs, observed values, and actual browser states. Fix Root Causes moved the repair to the overwrite, fallback, convergence aggregation, and dataset read boundaries rather than hiding these outcomes in presentation.
