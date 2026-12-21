# `lemmata` Evaluation Suite (`evals/`)

Automated offline and live evaluation suite governed by three canons:

- Frontend UI/UX canon: [docs/canons/UI_UX_CANON.md](../docs/canons/UI_UX_CANON.md)
- Backend agent-workflow canon: [docs/canons/HARNESS_CANON.md](../docs/canons/HARNESS_CANON.md)
- Knowledge Graph organization canon: [docs/canons/KG_ORG_CANON.md](../docs/canons/KG_ORG_CANON.md)

## Prerequisites

- **Tier-1 offline suite (`evals/test_offline_harness.py`):** Only `uv sync --group dev` (no network, no browser, no LLM keys).
- **Frontend UI checks (`evals/ui_hillclimb.py`):** Playwright (`playwright install chromium` or local Chrome/Chromium; override path with `LEMMATA_CHROME_BIN`) and built bundles (`cd vscode-extension && npm run build`).
- **Live agent trajectory and knowledge graph organization benchmarks (`evals/run_live_evals.py`, `evals/kg_org_benchmark.py`):** `claude` or `codex` CLI on `PATH`, plus optional local benchmark corpora configured via `LEMMATA_BENCH_FLUXONIUM_DIR` and `LEMMATA_BENCH_ANCILLA_DIR`.

## Components

| File | Role |
|---|---|
| `evals/fixtures.py` | Generates deterministic synthetic superconducting-qubit fixtures (fluxonium and transmon) with high-DPI PNGs, LaTeX math, multi-run studies, `.h5` datasets, Knowledge Graph claims, Knowledge PRs, and active/idle Slurm cluster states. |
| `evals/test_offline_harness.py` | Fast (`<15 s`, offline) `@pytest.mark.eval_offline` pytest suite verifying Slurm submission/pull safety, thumbnail caching, label humanization, Knowledge Curator non-clobbering, and scheduler latency. |
| `evals/ui_hillclimb.py` | Playwright + Chrome + offline `axe-core` runner checking UI/UX invariants across 320x820 Acpira panels (under iframe CSP) and 1440x900 Visual Workbench views in dark and light themes. |
| `evals/run_live_evals.py` | Live scenario runner (`S1` through `S6`, `pass^k`) executing headless `claude` or `codex` runs in fresh `lemmata init` workspaces. |
| `evals/kg_org_benchmark.py` | Spoiler-free multi-folder corpus isolation, deterministic Knowledge Graph structural hard gates, and Dual-Lens benchmark harness. |
| `evals/vendor/axe.min.js` | Unmodified `axe-core` 4.14.1 (`MPL-2.0`, see `evals/vendor/AXE_LICENSE.txt`) for offline accessibility auditing. |

## Usage

### Run Tier-1 offline evals

```bash
uv run pytest evals/test_offline_harness.py -m eval_offline -v
```

### Build synthetic fixtures

```bash
uv run python -m evals.fixtures --fixture fluxonium --out /tmp/flux-fixture
uv run python -m evals.fixtures --fixture transmon --out /tmp/transmon-fixture
```

### Run frontend Playwright + `axe-core` checks

```bash
uv run python -m evals.ui_hillclimb --fixture fluxonium --out evals/runs/ui-check-fluxonium
uv run python -m evals.ui_hillclimb --fixture transmon --out evals/runs/ui-check-transmon
```

### Run live trajectory dry-run

```bash
uv run python -m evals.run_live_evals --dry-run --out /tmp/live-dry-run
```
