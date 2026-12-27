# Lemmata evaluation suite (`evals/`)

Automated offline and live evaluation suite for [Lemmata](../README.md) (see [ARCHITECTURE.md](../ARCHITECTURE.md) for system boundaries). Three canons govern the suite:

- Frontend UI and UX canon: [docs/canons/UI_UX_CANON.md](../docs/canons/UI_UX_CANON.md)
- Backend agent-workflow canon: [docs/canons/HARNESS_CANON.md](../docs/canons/HARNESS_CANON.md)
- Knowledge graph organization canon: [docs/canons/KG_ORG_CANON.md](../docs/canons/KG_ORG_CANON.md)

## Prerequisites

- **Tier-1 offline suite (`evals/test_offline_harness.py`).** Requires only `uv sync --group dev` with no network, browser, or LLM keys.
- **Frontend UI checks (`evals/ui_hillclimb.py`).** Requires Playwright (`playwright install chromium` or local Chrome or Chromium, overridable via `LEMMATA_CHROME_BIN`) and built bundles (`cd vscode-extension && npm run build`).
- **Live trajectory and knowledge graph benchmarks (`evals/run_live_evals.py`, `evals/kg_org_benchmark.py`).** Requires `claude` or `codex` on `PATH`, plus optional local benchmark corpora configured via `LEMMATA_BENCH_FLUXONIUM_DIR` and `LEMMATA_BENCH_ANCILLA_DIR`.

## Components

| File | Role |
|---|---|
| `evals/fixtures.py` | Generates deterministic synthetic superconducting-qubit fixtures (fluxonium and transmon) with high-DPI PNGs, LaTeX math, multi-run studies, `.h5` datasets, knowledge graph claims, Knowledge PRs, and active or idle Slurm cluster states. |
| `evals/test_offline_harness.py` | Fast (`<15 s`, offline) `@pytest.mark.eval_offline` pytest suite verifying Slurm submission and pull safety, thumbnail caching, label humanization, Knowledge Curator non-clobbering, and scheduler latency. |
| `evals/ui_hillclimb.py` | Playwright, Chrome, and offline `axe-core` runner checking UI and UX invariants across 320x820 Acpira panels (under iframe CSP) and 1440x900 Visual Workbench views in dark and light themes. |
| `evals/run_live_evals.py` | Live scenario runner (`S1` through `S6`, `pass^k`) executing headless `claude` or `codex` runs in fresh `lemmata init` workspaces. |
| `evals/trial10.py` and `evals/trial10_run.py` | [Numerical review and revision](#numerical-review-and-revision) with offline preparation and preview by default. |
| `evals/kg_org_benchmark.py` | Spoiler-free multi-folder corpus isolation, deterministic knowledge graph structural gates, and Dual-Lens benchmark runner. |
| `evals/e2e_hillclimb.md` | Self-contained end-to-end interactive hill-climb playbook (monitor → independent multi-dimensional audit → parallel fixes → CI/install → reset) for single rounds or continuous semi-autonomous loops. |
| `evals/e2e_history.jsonl` | Append-only per-trial scorecard and telemetry ledger backing `evals/e2e_hillclimb.md` (detailed reports archived under `docs/audits/trials/`). |
| `evals/vendor/axe.min.js` | Unmodified `axe-core` 4.14.1 (`MPL-2.0`, see `evals/vendor/AXE_LICENSE.txt`) for offline accessibility auditing. |

## Usage

### Numerical review and revision

**Transmon benchmark operators** can open `.local/benchmarks/transmon-readout/index.html` or read `.local/benchmarks/transmon-readout/README.md` when the private benchmark package is installed. On a fresh machine, extract the operator bundle under `.local/benchmarks/`. Keep the package outside writer and feedback sessions. Use the [demo guide](../demos/TRANSMON_DEMO_GUIDE.md) for the clean seed and prompt. Only expose the scoring materials to final graders after freezing each submission.

The [original comparison](../docs/audits/trials/trial-10-plan.md) combined a critique with extra writing time. To isolate the effect of the critique, compare **C and D from the same draft**. Keep the question, writer, machine, CPU allocation, environment and revision allowance fixed. Score both answers independently, with the critique and verdicts withheld. Count omissions as well as new errors.

| Case | Writer gets | Independent checks |
|---|---|---|
| A | Current research instructions | None |
| B | A plus an explicit request for printed results | None |
| C | B's brief, then feedback only if a check finds an error or uncertainty | Draft review, then one recheck if revised |
| D | C's original draft and workspace, with the same revision allowance and no feedback | One recheck after rewriting |

Preparation uses current templates. Existing blocks keep their old prompts. Do not pool these results with historical Trial 10 scores. Both the protocol and the time available for drafting have changed.

**Offline preparation and preview** require a new block directory and the absolute path of the worker instructions on the target host. Optional `--numerics FILE` and `--request FILE` apply to the whole block.

```sh
.venv/bin/python -m evals.trial10 --out "$BLOCK" --worker "$WORKER"
.venv/bin/python evals/trial10_run.py "$BLOCK/C" --writer neon --save-control
```

Neither command starts research. Keep the runner, worker instructions, provider tools and runtime outside the block. Before an explicitly authorized execution, sync the selected case's own environment from its lockfile. Give each Neon writer an Antigravity server registered to that case's `workspace/` only. For Astra use the absolute path to the MCP executable. Check the registration again for D. Do not reuse a live registration pointing to C.

Execution requires `--execute`, `--server` and, for A through C, `--budget-seconds`. Both independent checks use Gemini 4 Neon XHigh, whichever writer was selected. Reviewed cases require Linux with working `bwrap` and `agy`. A startup probe checks the mounts before spending writer time. The review process sees the evidence and schema through read-only mounts, with the rest of the block masked. Provider authentication and network transport remain host responsibilities.

A and B get the full time for writing. C has cumulative deadlines of 60% for the draft, 75% for review, 90% for revision and 100% for the final check. Unused time carries forward. The writer gets guidance to time a pilot and reserve the last fifth of its phase for interpretation. The supervisor enforces the phase deadlines.

With `--save-control`, C prepares sibling D only if a revision is needed. It copies the draft workspace before sending feedback, excluding environments, local caches and Git metadata. D requires a separate explicit execution with the original writer. Omit `--budget-seconds` for D. It inherits C's remaining revision allowance and reserved final check time. D receives no initial review. Keep the draft hashes intact. Treat copied verification records that reference another workspace as historical and recheck locally before relying on them.

**Reading results.** Compare `draft-evidence/`, `revised-evidence/` and `answer.md` under the case's `results/`. A fresh reviewer checks changed numerical claims, including withdrawals, and their effects on the recommendations. It gets neither the transcript nor the previous verdict. The reviewer must give evidence for every requested target. A missing, invalid or timed-out review leaves the case incomplete and preserves available snapshots.

`status.json` reports `review` and `recheck` separately. A completed case can still have `objections` or `unresolved` findings. Read `reviewed-answer.md` for the answer alongside the final review findings. A supported answer can still contain an error attributed to a claim. Check `open_findings` across all targets. The final scientific message stays in `answer.md`. Neon returns it in a dedicated answer field. Codex supplies its final message file. Progress stays in the provider transcript, and missing final text leaves the case incomplete. Open the affected claim in the Knowledge Map for the reviewer's evidence on that revision. The complete checks are in `review.md` and `recheck.md`. No verdict promotes a claim or starts another revision. The [publication rules](../docs/verification-review.md) still apply.

Run `.venv/bin/python -m pytest tests/test_trial10.py` for offline checks with stand-in clients. These tests exercise the workflow. They cannot measure scientific accuracy or establish compatibility with a live provider.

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

### Run an interactive end-to-end hill-climb round

Point a coordinator agent at [evals/e2e_hillclimb.md](e2e_hillclimb.md) (tracks trial telemetry in [evals/e2e_history.jsonl](e2e_history.jsonl) and archives full reports under `docs/audits/trials/`). To reset a demo workspace cleanly between trials:

```bash
uv run python scripts/reset_demo_seed.py --demo demos/transmon-readout-demo --verify
```

Inspect runtime, MCP, guard, and curator traces emitted during live runs with `lemmata logs --since 1h`.
