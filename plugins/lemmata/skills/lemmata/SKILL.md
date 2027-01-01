---
name: lemmata
description: Tracked sweeps, Knowledge Map, verification, citations, Slurm, cleanup.
---

# Lemmata Operations

Load this skill when directly inspecting studies, querying or editing the Knowledge Map, polishing figures, submitting Slurm jobs, or cleaning up workspace artifacts.

## Specialized Playbooks
- **`corpus.md`** — Retrospective multi-file corpus curation, Knowledge Map topology, slide prose, question lifecycle, and premise-change graph hygiene.
- **`figure-polish.md`** — Visual-Polish Mode (`lemmata polish-figures` / `--plot-only` publication figures, single quantity per y-axis, plain physics labels, reading-key captions).

## Compute, Data & Slurm
- Wrap local scripts with `lemmata track --study "<Name>" -- scripts/stage.py` (keep the command consistent across retries and print standard progress lines such as `[i/N] <stage>` or `tqdm` when looping).
- For automated metric verification, print one `METRICS_JSON: {...}` line (full-precision floats) and pass `log_study_run(run_id=..., verify={})`, or re-verify edited scripts via `verify_physics`.
- Inspect runs and slice HDF5/NPZ/CSV datasets via `inspect_studies` (never poll `inspect_studies` in a loop).
- Use `cluster_jobs` to lint `.sbatch` scripts, submit via 1-RTT SSH stdin, check queue status, and selectively pull plots and summaries.

## Knowledge Map & Curation
- Use `query_knowledge` for context packets, causal cones, refutations, convention drift, and `BACKTRACKS.md` matching (`proposed_params`).
- Run `lemmata curate` (or rely on automatic milestone/turn-end curation) to distill `lemmata/notes/*.md` Lab Notes, runs, and receipts into `lemmata/claims/*.md`.
- When calling `record_claims` directly: claims remain `draft` (the researcher accepts them); pass `editorial=True` for wording-only refinements; route edits to protected or human-edited claims through `propose_knowledge_refactor` with `expected_event_seq`; resolve any returned `structural_warnings`.

## Safe Cleanup
- Use `safe_cleanup` (`plan` → `execute` with `plan_token`, or `restore`) instead of raw `rm` on workspace artifacts or scientific binaries.
