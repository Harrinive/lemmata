# Distribution and validation evidence

Establish which checks pass at `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`, and whether the public installation path delivers the capabilities described in the checkout README. Implementation files remained unchanged.

## Baseline results

| Check | Observed result | Evidence |
|---|---|---|
| `uv run pytest -p no:cacheprovider` | 305 passed, 2 skipped | [Full log](../evidence/pytest.txt) |
| `uv run pytest -p no:cacheprovider evals/test_offline_harness.py` | 9 passed | [Log](../evidence/offline-evals.txt) |
| `uv run ruff check .` | Passed before audit probes were added | [Log](../evidence/ruff.txt) |
| `uv run mypy packages` | Passed, 73 source files | [Log](../evidence/mypy.txt) |
| `npm run typecheck` in `vscode-extension` | Both TypeScript configurations passed | [Log](../evidence/typescript.txt) |
| `uv run python scripts/check_release_readiness.py --verify-wheels` | Static release checks, package builds, and isolated installation checks passed | [Log](../evidence/release-readiness.txt) |
| `uv run python -m evals.ui_hillclimb --fixture fluxonium --out ...` | 137 of 137 checks passed, both themes | [Report](../evidence/ui-fluxonium/ui_report.json) |
| Equivalent transmon UI evaluation | 137 of 137 checks passed, both themes | [Report](../evidence/ui-transmon/ui_report.json) |

These results establish the existing checks' outcomes. The UI evaluation uses the real local browser service and compiled frontend. Its Acpira panels use a simulated host bridge. It does not launch native VS Code or native Acpira. The fixture sizes are 15 and 10 claims. This audit does not turn these observations into production-scale performance or real-model reliability claims.

The baseline CI runs Python tests, offline evaluations, release checks, TypeScript checks, and bundle consistency. It does not run `evals.ui_hillclimb` in either CI job. The UI canon says every build must satisfy those browser invariants. See `.github/workflows/ci.yml:25` and `docs/canons/UI_UX_CANON.md:55`. Add the existing browser evaluation to CI with its explicit host scope. It is already useful and passed in this audit.

## D1. README capabilities exceed the published default installation

**Demonstrated release-alignment problem.** Official PyPI metadata and GitHub releases both identify `0.4.0` as the current release at the observation time. The exact PyPI wheel was downloaded, installed in an isolated environment outside the repository, and successfully ran CLI help and general-physics initialization. It contains the browser frontend but does not contain `lemmata_runs/dataset_browser.py` or `lemmata_cli/service_inspectors.py`. Its registered inspection implementation lacks the current `data_path` and `save_view` arguments. See [metadata with observation time](../evidence/public-release.json), [installation and module evidence](../evidence/published-release-probe.json), and [rerunnable probe](../probes/published_release_probe.py).

The checkout README advertises the in-panel multi-format browser, declarative views, and on-demand inspectors, then directs newcomers to `uv tool install lemmata`. The changelog accurately identifies this work under Unreleased, and the roadmap says its matrix is post-0.4.0 on main. Those qualifications are not adjacent to the onboarding promises. A package that installs successfully therefore still cannot deliver the pictured workflow. Sources are `README.md:69`, `README.md:73`, `README.md:125`, `docs/install-agent.md:44`, `CHANGELOG.md:6`, and `ROADMAP.md:14`.

Version the README capability descriptions and image captions, or release matching tested artifacts. Provide a separate tested source-install path for unreleased capabilities. Test the documented journey against the exact release artifact, not only a locally built wheel. Keep source builds and published builds distinguishable in diagnostics even when development manifests retain the release version.

Primary public sources were [PyPI](https://pypi.org/project/lemmata/), [GitHub releases](https://github.com/Harrinive/lemmata/releases), and the [public installation runbook](https://raw.githubusercontent.com/Harrinive/lemmata/main/docs/install-agent.md). The audit's downloaded metadata preserves the exact wheel URL and publication times. Public availability can change after this observation.

## D2. The demo inspector reports a fixed pass independently of its inputs

**Demonstrated example defect, lower priority than production status and ownership failures.** The screenshot generator creates `inspectors/convergence_audit.py` with a tolerance parameter. The generated function returns the fixed maximum error `3.24e-9` and `PASS`; it reads only the number of runs. Both an empty run list and an erroneous run with tolerance `1e-30` produce `PASS`. Sources are `scripts/capture_doc_screenshots.py:938` through the generated function ending near line 966. See [input/output evidence](../evidence/demo-inspector.json) and [probe](../probes/demo_probe.py).

The fixed value does match recomputation of this generator's default 40-versus-80 ground-state comparison, approximately `3.24283e-9`. The default sweep is not fabricated. The defect is presenting an input-independent demonstration function as a reusable convergence audit. Compute the result from the supplied runs and tolerance or explicitly mark the inspector as an illustrative fixed-output example. A missing comparison should be unknown, not pass.

The same generator creates `wavefunctions.npz` from an analytic envelope and a prescribed phase at `scripts/capture_doc_screenshots.py:904`. It does not derive that array by evolving the diagonalized anharmonic system. Label it as a synthetic complex-array example. The Data caption demonstrates format inspection, so this is a provenance clarification rather than evidence that the spectrum calculation is wrong.

## Browser confirmation of the approval defect

The lead reviewer reproduced ownership finding O1 through Chrome using the real browser service and compiled interface. The canonical text changed from a gap of 2 GHz to a human correction of 2 MHz after the proposal was created. The dialog displayed the old GHz diff without a conflict label. Clicking the actual Approve button sent only the proposal ID and restored the obsolete GHz statement. No browser runtime errors occurred. This confirms the defect in a visible workflow beyond direct RPC calls.

See [browser input/output](../evidence/browser-approval.json), [review screenshot](../evidence/stale-approval-before.png), and [probe](../probes/browser_approval_probe.py). The workspace was disposable. The native VS Code and Acpira acceptance routes were traced in source by the ownership reviewer, but not clicked in those native applications.

## Independent reproduction and limitations

The lead independently reran the trust, ownership, agent, data, architecture, and infrastructure probes after reviewing their reports and relevant probe behavior. All six completed successfully, reproducing the baseline failures and passing controls. Results are [trust](../evidence/trust-independent.json), [ownership](../evidence/ownership-independent.jsonl), [agents](../evidence/agents-independent.json), [data](../evidence/data-independent.jsonl), [architecture](../evidence/architecture-independent.json), and [infrastructure](../evidence/infrastructure-independent.json). These scripts assert observed baseline behavior; they are diagnostic reproductions, not regression tests that declare the defective behavior desirable.

The first published-release probe attempted to import a tool closure as a module-level function. The first browser probe imported the non-installed `evals` namespace from a file outside the root import path. Both were probe errors, corrected before the successful runs. Neither is a product finding.

Live Slurm, real-model compliance, native host callbacks, power-loss durability, cross-platform cancellation, and production-scale performance remain unverified. Controlled fault injection and local process tests are identified as such in the specialist reports.
