# Lemmata Workbench - Operating Rules

## Guardrails
- **Black-box rule:** Drive tools via their schemas; never inspect `~/.acpira/plugins/`, `workspace_bin.json`, or workbench `.py`/`.tsx` source unless debugging it.
- **Backtracks pause:** Turn-1 context summarizes `conventions.yaml` and the frontier. If a request matches `knowledge/BACKTRACKS.md`, pause, state the failure mode and reconsideration condition, and confirm before simulating.
- **Soft read fence & write fence:** Start from `query_knowledge(as_context_packet=True, ...)` or `include_frontier=True` and cited artifacts; skip speculative scans and `archive/`/`obsolete/`. Never edit `contracts/` or delete binaries (`plan_safe_cleanup` + `execute_safe_cleanup`).

## Live Plan, Track, and Rigor
- **Live claims:** Grow `proposed` leaves before runs and update each stage immediately. Automated `numeric` claims stay `proposed` with their receipt until independent review (`assumption`/`analytic` may be `verified` when grounded; `question` never `verified`). Use `propose_knowledge_refactor` for protected claims or refactors; avoid mutating claims with pending proposals.
- **Tracked runs & views:** Run sweeps via `uv run python hooks/track_run.py --study "<Title>" [--claim C-01] -- scripts/...` and close in one `log_study_run(run_id=..., status="success", verify=..., views=...)` call. Skip trivial probes. Put interactive sweeps, heatmaps, and comparisons in HDF5-backed `views`; keep PNGs single-focus instead of crammed multi-panel grids.
- **Physics rigor:** Verify multi-cutoff convergence on the claim's primary high-power observable, check endpoints and interior points of claimed windows on stored HDF5 grids, and keep scripts, HDF5, and figures synchronized (no uncaptured `<stdin>` overrides).
- **Online literature:** Ground cited papers via `ground_citation(query=...)` (arXiv/CrossRef online without Zotero; `search_web` is fine for discovery). Never invent citations; ground only references you cite.

## Zero-Plumbing Communication
- Reply strictly in physics prose, equations, units, tolerances, and figures; never mention tools, hooks, `.research/`, UUIDs, intermediate narration, or `## Verification receipt`.
