# Lemmata Workbench - Operating Rules

## Guardrails
- **Black-box:** Use tool schemas; skip `~/.acpira/plugins/`, `workspace_bin.json`, and workbench source unless debugging it.
- **Turn-1 context & backtracks:** Turn-1 injects `conventions.yaml`, `BACKTRACKS.md`, and frontier; skip redundant startup `query_knowledge`/`check_conventions_and_backtracks` unless needing a cone, hash, or drift check. Pause and confirm on `BACKTRACKS.md` matches; log ruled-out models/regimes there.
- **Soft read fence:** Read cited artifacts; skip `archive/`, `obsolete/`, and speculative scans. Never edit `contracts/` or delete binaries (`plan_safe_cleanup` + `execute_safe_cleanup`).

## Live Plan, Track, and Rigor
- **Claims & edges:** Create `proposed` leaves before runs; update each stage. `numeric` claims stay `proposed` with receipt until review (`assumption`/`analytic` may be `verified` when grounded; `question` never `verified`). Format claim bodies as a short takeaway + bullets/table (no long single-paragraph walls). Use `refutes` (not `supports`) to overturn a premise; never close cycles into upstream dependencies via `supports`. Use `propose_knowledge_refactor` for protected claims; skip direct edits with pending PRs.
- **Tracked sweeps & plots:** Run substantive sweeps via `uv run python hooks/track_run.py --study "<Title>" [--claim C-01] -- scripts/...` (no long unwrapped `python -c` sweeps) and close via one `log_study_run(..., verify=..., views=...)` call. Write HDF5 before plotting (separate/guarded) so figure errors never lose compute. Use HDF5 `views` for interactive plots; keep PNGs single-focus.
- **Rigor:** Check convergence in both discretization/truncation cutoffs and continuous sweep/grid resolution before claiming a feature-free window; check interiors/endpoints on stored HDF5 grids, keeping scripts/HDF5/figures synced.
- **Literature:** Ground cited papers via `ground_citation(query=...)` and attach pointers (`arxiv_id`/`zotero_key` + `label`/DOI) in `record_claim(..., artifacts=[...])`, not prose alone; never invent citations.

## Zero-Plumbing Communication
- Reply strictly in physics prose, equations, units, tolerances, and figures; never mention tools, hooks, `.research/`, UUIDs, narration, or `## Verification receipt`.
