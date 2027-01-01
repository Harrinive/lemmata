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

## Mandatory license and anti-contamination obligations

Any local downloads under `$LEMMATA_BENCHMARKS_DIR/datasets/` are governed by their upstream terms:

- **OpenPhysics-Bench (`OpenPhysics-Bench/openphysics-bench`):**
  1. Do **not** use tasks, checkers, solutions, or trajectories for training AI models.
  2. Do **not** redistribute the dataset or any of its parts (keep strictly outside Git and public sharing).
  3. **Cite OpenPhysics-Bench** (`arXiv:2612.18501`) in any publication or public report that uses it.
  4. Retain upstream canary strings intact in local copies.
- **AI4Sci-Bench (`ScaleAI/AI4SCI-bench`):**
  1. Do **not** use these files for training and do **not** redistribute them (CC BY-NC-ND 4.0, non-commercial).
  2. Keep sealed verifiers and reference files completely unreachable from evaluated agent sandboxes.

## Target suites, publication status, and web/literature policy

| Suite | Access tier | Published vs. unpublished | Literature / web policy for realistic A/B |
|---|---|---|---|
| **OpenPhysics-Bench (41 open problems)** *(selected primary pilot)* | Auto-approved HF gate (`OpenPhysics-Bench/openphysics-bench`) | **Unpublished** (goal is beating best known literature bounds or proving new results) | **Literature/web allowed & realistic** (matching upstream harness), while blocking lookups of `openphysics-bench` / `arXiv:2612.18501` and **excluding** the 9 published reproduction tasks. |
| **AI4Sci-Bench** (physics slice) | Manual HF gate (`ScaleAI/AI4SCI-bench`, institutional email) | Newly constructed expert analysis tasks over raw data/simulators | Allowlisted package & literature hosts only (per Harbor spec); verifier runs offline. |
| **CritPt** | Public prompts + API grading server | **Unpublished** (authors' own unpublished work) | Code/symbolic execution focus; avoid benchmark-name lookups. |
| **SciCode** (physics subset) | Open (GitHub) | **Published** studies + public GitHub repo | **Closed-book / no web search** (only suitable for fast offline coding sanity checks). |
| **ReplicationBench** | Open (GitHub + HF, Docker/Inspect AI) | **Published** astrophysics papers (masked manuscripts) | **Closed-book / no web or Zotero lookups** (web search leaks the unmasked arXiv paper). |

## Smoke test (no external datasets required)

Verify that `agy` runs non-interactively on Gemini Neon High and that workspace-scoped `.agents/plugins/lemmata/` activates Lemmata **only** in Arm B:

```bash
uv run python -m benchmarks.common.runner --smoke-test
```

Override the external data root with `LEMMATA_BENCHMARKS_DIR=/path/to/dir` or `--benchmarks-dir`.
