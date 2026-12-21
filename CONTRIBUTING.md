# Contributing to `lemmata`

Thank you for contributing to `lemmata`.

## Development Setup

Requirements: Python 3.11+, [`uv`](https://docs.astral.sh/uv/), Git, and Node.js 18+ (for VS Code extension and frontend bundle changes).

```bash
git clone https://github.com/Harrinive/lemmata.git
cd lemmata
uv sync --group dev
```

## Verification Before Opening a Pull Request

Run the full local suite before submitting changes:

```bash
uv run ruff check .
uv run mypy packages
uv run pytest
uv run pytest evals/test_offline_harness.py
uv run python scripts/check_release_readiness.py
```

If you modify `vscode-extension/` or `plugins/lemmata/ui/`, rebuild and typecheck the TypeScript bundles:

```bash
cd vscode-extension
npm install
npm run typecheck
npm run build
```

## Guidelines

- Keep physics defaults domain-neutral (`general-physics`). Subfield-specific conventions (such as superconducting qubits) belong behind explicit `--domain` presets or project `conventions.yaml` files.
- Never commit personal paths, private SSH host aliases, cluster allocation IDs, or credentials.
- Add unit or integration tests in `tests/` for bug fixes and new behavior.
- Update documentation (`README.md`, `ARCHITECTURE.md`, `CHANGELOG.md`) when changing CLI flags, MCP tools, or install behavior.
