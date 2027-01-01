# External Physics Benchmarks

Controlled A/B evaluation harness comparing **Arm A (`baseline`)** — Antigravity CLI (`agy`) on `gemini-4-neon-high` (Gemini Neon High) — against **Arm B (`lemmata`)** — the same `agy` + Gemini Neon High model inside a `lemmata init` workspace with a workspace-scoped Lemmata plugin (MCP tools, `physics_context.md` rule, and Lemmata skills).

For the standalone superconducting-transmon walkthrough demo, see [demos/transmon-readout/README.md](../demos/transmon-readout/README.md). For internal Lemmata offline/UI/trajectory regression suites, see [evals/README.md](../evals/README.md).

## Directory layout and data hygiene

This repository is public and MIT-licensed. External benchmark datasets, sealed verifiers, and raw agent sandboxes **never** belong in Git:

- **Tracked in this repository (`benchmarks/`):**
  - `benchmarks/common/` — `agy` runner, isolated sandbox builder, and A/B harness CLI.
  - `benchmarks/adapters/` — Thin adapter modules per external benchmark suite.
  - `benchmarks/manifests/` — Task ID lists and budget settings only (no problem text or answer keys).
  - `benchmarks/results/` — Sanitized aggregate scorecards and ablations.
- **Untracked outside this repository (`$LEMMATA_BENCHMARKS_DIR`, default `~/Documents/Programs/lemmata-benchmarks`):**
  - `datasets/` — Downloaded external suites and gated Hugging Face verifiers (never exposed to agent sandboxes).
  - `sandboxes/` — Ephemeral per-task working directories (`<run_id>/<task_id>/{baseline,lemmata}/`) with standalone `.git` roots so Antigravity customization discovery stays confined to the task folder.
  - `runs/` — Full raw transcripts (`stdout.jsonl`), stderr logs, and per-run summaries.

## Target suites and access tiers

| Suite | Access tier | Primary evaluation focus |
|---|---|---|
| **SciCode** (physics subset) | Open (GitHub) | Multi-step computational physics coding with local pytest verification |
| **ReplicationBench** | Open (GitHub + HF, Docker/Inspect AI) | End-to-end astrophysics paper replication and methodological faithfulness |
| **OpenPhysics-Bench** | Auto-approved HF gate (`OpenPhysics-Bench/openphysics-bench`) | Long-horizon open and reproduction physics tasks with programmatic checkers |
| **AI4Sci-Bench** (physics slice) | Manual HF gate (`ScaleAI/AI4SCI-bench`, institutional email) | Sandboxed data/simulation workflows with sealed local Harbor verifiers |
| **CritPt** | Public prompts + API grading server | Research-level modular physics checkpoints (comparable to `physics-intern`) |

## Smoke test (no external datasets required)

Verify that `agy` runs non-interactively on Gemini Neon High and that workspace-scoped `.agents/plugins/lemmata/` activates Lemmata **only** in Arm B:

```bash
uv run python -m benchmarks.common.runner --smoke-test
```

Override the external data root with `LEMMATA_BENCHMARKS_DIR=/path/to/dir` or `--benchmarks-dir`.
