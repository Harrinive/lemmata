# Contributing to Lemmata

Thank you for contributing to Lemmata.

## Development setup

Install Python 3.11+, [`uv`](https://docs.astral.sh/uv/), Git, and Node.js 18+ (needed only for VS Code extension and frontend bundle changes).

```bash
git clone https://github.com/Harrinive/lemmata.git
cd lemmata
uv sync --group dev
```

## Verification before opening a pull request

Run the full local suite matching [.github/workflows/ci.yml](.github/workflows/ci.yml):

```bash
uv run ruff check .
uv run mypy packages
uv run pytest
uv run pytest evals/test_offline_harness.py
uv run python scripts/check_release_readiness.py --verify-wheels
```

If you modify `vscode-extension/` or `plugins/lemmata/ui/`, rebuild, typecheck, confirm tracked bundles are up to date, and run the browser regressions:

```bash
cd vscode-extension
npm ci
npm run typecheck
npm run build
cd ..
git diff --exit-code vscode-extension/media packages/lemmata-cli/src/lemmata_cli/assets
uv run python tests/browser_data_regressions.py
uv run python tests/browser_data_followup.py
uv run python -m evals.ui_hillclimb --fixture fluxonium
uv run python -m evals.ui_hillclimb --fixture transmon
```

If your UI changes affect the public documentation screenshots under `docs/assets/`, regenerate them with:

```bash
uv run --with matplotlib python scripts/capture_doc_screenshots.py
```

## Guidelines

- **Keep physics defaults domain-neutral.** Default behavior belongs in `general-physics`. Place subfield-specific conventions behind explicit `--domain` presets or project `lemmata/conventions.yaml` files.
- **Keep user-facing prose free of internal shorthand and consistent with product terms.** Use **Lemmata Workbench**, **Knowledge Map**, **Compute & Data**, and **Proposed Change** in user-facing docs, UI strings, and templates rather than internal shorthand or two-letter abbreviations (`scripts/check_release_readiness.py` enforces this rule in CI).
- **Never commit private infrastructure details.** Do not commit personal filesystem paths, private SSH host aliases, cluster allocation IDs, or credentials.
- **Cover behavior with tests.** Add unit or integration tests in `tests/` for bug fixes and new behavior.
- **Keep documentation in sync.** Update [README.md](README.md), [vscode-extension/README.md](vscode-extension/README.md), [ARCHITECTURE.md](ARCHITECTURE.md), and [CHANGELOG.md](CHANGELOG.md) when changing CLI commands, MCP tools, extension commands, or install behavior.

## Extending Lemmata for your subfield

- **Add a `--domain` preset.** Define the preset `ConventionLock` in `packages/lemmata-core/src/lemmata_core/conventions.py`, wire the preset name in `packages/lemmata-cli/src/lemmata_cli/scaffolder.py`, and add a unit test in `tests/test_external_release.py` confirming `general-physics` remains unaffected.
- **Add custom numerical or convention checks.** Implement checks in `packages/lemmata-verify/` and gate subfield-specific rules on `lemmata/conventions.yaml` keys so unrelated physics projects get zero false positives.
- **Add project-specific data views or custom inspectors.** Pin reusable `StudyViewSpec` views from the workbench UI into tracked `lemmata/views/` (or place view files under `lemmata/views/` or `studies/views/`). Per [ADR 0005](docs/decisions/0005-compute-matrix-unified-ui-and-acpira-launchers.md), agents do not author YAML view specs. For specialized diagnostics, place Python scripts defining `inspect(ctx)` or Marimo notebooks under `inspectors/`; discovery uses `ast.parse` with zero execution and scripts run only when you click **Run Script** under **Custom Inspectors**.
- **Swap a storage, HPC, or literature backend.** Implement the matching `Protocol` in `packages/lemmata-core/src/lemmata_core/protocols.py` and verify offline invariants with `uv run pytest evals/test_offline_harness.py`.

## Publishing releases (GitHub Releases, PyPI, and VS Code)

Pushing a version tag matching `pyproject.toml`, `stack.yaml`, `plugins/lemmata/plugin.json`, and `vscode-extension/package.json` triggers [.github/workflows/release.yml](.github/workflows/release.yml):

```bash
git tag v0.7.1
git push origin v0.7.1
```

The workflow builds and typechecks the frontend and checks tracked-bundle equality, then runs `scripts/check_release_readiness.py --verify-wheels`, packages the unified Python wheel/sdist and `lemmata-<version>.vsix` from those verified bundles, generates `SHA256SUMS`, and creates a GitHub Release with all assets attached.

- **Enable automated PyPI publishing (one-time).** Configure a PyPI Trusted Publisher for this repository (`release.yml`, environment `pypi`) and set the GitHub repository variable `ENABLE_PYPI_PUBLISH=true`.
- **Enable VS Code Marketplace / Open VSX publishing (one-time).** Create the `vscode-marketplace` GitHub environment, add `VSCE_PAT` and/or `OVSX_PAT` secrets, and set `ENABLE_VSCODE_PUBLISH=true`.
