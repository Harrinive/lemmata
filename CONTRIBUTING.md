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

If you modify `vscode-extension/` or `plugins/lemmata/ui/`, rebuild, typecheck, and confirm tracked bundles are up to date:

```bash
cd vscode-extension
npm ci
npm run typecheck
npm run build
cd ..
git diff --exit-code vscode-extension/media packages/lemmata-cli/src/lemmata_cli/assets
```

If your UI changes affect the public documentation screenshots under `docs/assets/`, regenerate them with:

```bash
uv run --with matplotlib python scripts/capture_doc_screenshots.py
```

## Guidelines

- **Keep physics defaults domain-neutral.** Default behavior belongs in `general-physics`. Place subfield-specific conventions behind explicit `--domain` presets or project `conventions.yaml` files.
- **Keep user-facing prose free of internal shorthand.** Always spell out "knowledge graph" in user-facing docs, UI strings, and templates rather than abbreviating it (`scripts/check_release_readiness.py` enforces this rule in CI).
- **Never commit private infrastructure details.** Do not commit personal filesystem paths, private SSH host aliases, cluster allocation IDs, or credentials.
- **Cover behavior with tests.** Add unit or integration tests in `tests/` for bug fixes and new behavior.
- **Keep documentation in sync.** Update [README.md](README.md), [vscode-extension/README.md](vscode-extension/README.md), [ARCHITECTURE.md](ARCHITECTURE.md), and [CHANGELOG.md](CHANGELOG.md) when changing CLI commands, MCP tools, extension commands, or install behavior.
