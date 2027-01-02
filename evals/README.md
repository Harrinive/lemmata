# Lemmata evaluation suite (`evals/`)

Automated offline and live evaluation suite for [Lemmata](../README.md) (see [ARCHITECTURE.md](../ARCHITECTURE.md) for system boundaries). Four canons govern the suite:

- Frontend UI and UX canon: [docs/canons/UI_UX_CANON.md](../docs/canons/UI_UX_CANON.md)
- Backend agent-workflow canon: [docs/canons/HARNESS_CANON.md](../docs/canons/HARNESS_CANON.md)
- Agent workflow and prompt design canon: [docs/canons/AGENT_WORKFLOW_CANON.md](../docs/canons/AGENT_WORKFLOW_CANON.md)
- Knowledge graph organization canon: [docs/canons/KG_ORG_CANON.md](../docs/canons/KG_ORG_CANON.md)

For the transmon readout exercise, see the [demo guide](../demos/transmon-readout/README.md).

## Prerequisites

- **Tier-1 offline suite (`evals/test_offline_harness.py`).** Requires only `uv sync --group dev` with no network, browser, or LLM keys.
- **Frontend UI checks (`evals/ui_hillclimb.py`).** Requires Playwright (`playwright install chromium` or local Chrome or Chromium, overridable via `LEMMATA_CHROME_BIN`) and built bundles (`cd vscode-extension && npm run build`).
- **Live trajectory and knowledge graph benchmarks (`evals/run_live_evals.py`, `evals/kg_org_benchmark.py`).** Requires `claude` or `codex` on `PATH`, plus optional local benchmark corpora configured via `LEMMATA_BENCH_FLUXONIUM_DIR` and `LEMMATA_BENCH_ANCILLA_DIR`.

## Components

| File | Role |
|---|---|
| `evals/fixtures.py` | Generates deterministic synthetic superconducting-qubit fixtures (fluxonium and transmon) with high-DPI PNGs, LaTeX math, multi-run studies, `.h5` datasets, Knowledge Map claims, Proposed Changes, and active or idle Slurm cluster states. |
| `evals/test_offline_harness.py` | Fast (`<15 s`, offline) `@pytest.mark.eval_offline` pytest suite verifying Slurm submission and pull safety, thumbnail caching, label humanization, Knowledge Curator non-clobbering, and scheduler latency. |
| `evals/ui_hillclimb.py` | Playwright, Chrome, and offline `axe-core` runner checking UI and UX invariants across 320x820 Acpira panels (under iframe CSP) and 1440x900 Lemmata Workbench views in dark and light themes. |
| `evals/run_live_evals.py` | Live scenario runner (`S1` through `S6` plus ADR 0009 workflow scenarios `W1` through `W3`, `pass^k`) executing headless `claude` or `codex` runs in fresh `lemmata init` workspaces. |
| `evals/kg_org_benchmark.py` | Spoiler-free multi-folder corpus isolation, deterministic knowledge graph structural gates, and Dual-Lens benchmark runner. |
| `evals/vendor/axe.min.js` | Unmodified `axe-core` 4.14.1 (`MPL-2.0`, see `evals/vendor/AXE_LICENSE.txt`) for offline accessibility auditing. |

## Usage

### Run Tier-1 offline evaluations

```bash
uv run pytest evals/test_offline_harness.py -m eval_offline -v
```

### Build synthetic fixtures

```bash
uv run python -m evals.fixtures --fixture fluxonium --out /tmp/flux-fixture
uv run python -m evals.fixtures --fixture transmon --out /tmp/transmon-fixture
```

### Run frontend Playwright and `axe-core` checks

```bash
uv run python -m evals.ui_hillclimb --fixture fluxonium --out evals/runs/ui-check-fluxonium
uv run python -m evals.ui_hillclimb --fixture transmon --out evals/runs/ui-check-transmon
```

### Run a live trajectory dry-run

```bash
uv run python -m evals.run_live_evals --dry-run --out /tmp/live-dry-run
```

### Prepare a fresh transmon demo workspace

The following command prepares a clean working copy in `evals/transmon-readout-run/` on first use. Subsequent calls reset that copy and remove its generated results. Archive any work you want to keep first. The published demo remains intact.

```bash
uv run python scripts/reset_demo_seed.py --verify
```

Inspect runtime, MCP, guard, and curator traces emitted during live runs with `lemmata logs --since 1h`.
