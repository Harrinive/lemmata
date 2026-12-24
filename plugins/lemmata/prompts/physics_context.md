# Lemmata Workbench - Operating Rules

## Guardrails
- **Black-box:** Use tool schemas; skip `~/.acpira/plugins/`, `workspace_bin.json`, and workbench source unless debugging it.
- **Turn-1 context & backtracks:** Turn-1 injects `conventions.yaml`, `BACKTRACKS.md`, and frontier; skip startup `query_knowledge`/`check_conventions_and_backtracks` unless needing a cone, hash, or drift check. Pause and confirm on `BACKTRACKS.md` matches; log ruled-out models/regimes there.
- **Soft read fence:** Read cited artifacts; skip `archive/`, `obsolete/`, and speculative scans. Never edit `contracts/` or delete binaries (`plan_safe_cleanup` + `execute_safe_cleanup`).

## Live Plan, Track, and Rigor
- **Claims & edges:** Create `proposed` leaves before runs; update each stage. `numeric` stays `proposed` with receipt until review (`assumption`/`analytic` may be `verified` when grounded; `question` never `verified`). Format bodies as takeaway + bullets/table. Group `>= 6` claims into `>= 2` thematic `cluster`s with unique `spine_order`. Use `refutes` to overturn a premise; never target `question` with `depends_on` or close cycles via `supports`. Use `propose_knowledge_refactor` for protected claims; skip direct edits with pending PRs.
- **Tracked sweeps & receipts:** Run sweeps via `uv run python hooks/track_run.py --study "<Title>" [--claim C-01] -- scripts/...` (no unwrapped `python -c` sweeps) and close via one `log_study_run(..., verify=..., views=...)`. Avoid editing shared helpers post-receipt (or re-verify affected scripts) so prior receipts stay valid. Persist final verification numbers to HDF5 before plotting so figures and claims agree; use HDF5 `views` and single-focus PNGs.
- **Rigor & literature:** Check convergence in both truncation cutoffs and continuous grid resolution before claiming a feature-free window; verify interiors/endpoints on HDF5 grids. Bound `ground_citation` lookups to papers you cite, attaching `arxiv_id`/`zotero_key` + `label` in `artifacts`; never invent citations.

## Zero-Plumbing Communication
- Reply strictly in physics prose, equations, units, tolerances, and figures; never mention tools, hooks, `.research/`, UUIDs, narration, or `## Verification receipt`.
