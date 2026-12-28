# Swap playbook: `sim_store` (`balerat/sillon` to `gradio-app/trackio`)

> **Capability:** `sim_store` · **Protocol:** `SimulationStoreAdapter` ([`protocols.py`](../../packages/lemmata-core/src/lemmata_core/protocols.py))  
> **Config Key:** `lemmata/config.yaml` (`adapters.sim_store: trackio`)  
> **Source Audits:** [`balerat/sillon`](../../docs/study/02-repo-audits/balerat--sillon.md) (`9c804b5`, Apache-2.0) to [`gradio-app/trackio`](../../docs/study/02-repo-audits/gradio-app--trackio.md) (`9dacc19`, MIT)

---

## 1. When to Trigger This Swap

Execute this swap if **any** of the following occurs:

- `balerat/sillon` (small bus factor, 2 developers) becomes `archived`, `license_changed`, or `stale` (> 180 days) in `upstream/UPSTREAM_DASHBOARD.md`.
- **Multi-node HPC parallel filesystem scaling:** Your sweeps run concurrently across Slurm compute nodes writing directly to shared Lustre/GPFS/NFS where `sillon`'s single-host Unix-socket daemon is unsafe, whereas `trackio` auto-detects parallel filesystems via `/proc/mounts` (`trackio/utils.py:303-404`) and switches to lock-free per-process JSONL fragments (`trackio/fragments.py`).
- You want direct agent read-only SQL querying (`sqlite3.set_authorizer` in `trackio query`), Parquet archival snapshots, or exact-rational Lean 4 manuscript table verification (`trackio/lean_export.py`).

---

## 2. Boundary & Blast Radius

All harness consumers talk strictly to `SimulationStoreAdapter` (`list_runs`, `get_run`, `log_run`, `diff_sweep`, `set_pinned`) and `RunCard`:

| Surface | Impact | Notes |
|---|---|---|
| `packages/lemmata-core` | **Zero change** | `SimulationStoreAdapter`, `RunCard`, `ParameterSplit`, `SweepAxisSummary`, and `Hdf5SliceAdapter` are unchanged. |
| `packages/lemmata-runs` | **Backend swap** | Replace/select `TrackioStoreAdapter` implementing `SimulationStoreAdapter` over `trackio`'s SQLite/JSONL/CAS APIs while keeping `lemmata-runs`'s AST logic hasher and `h5grove` complex128 slice adapter intact. |
| `packages/lemmata-verify`, `lemmata-gc`, `lemmata-hpc`, `lemmata-kg` | **Zero change** | Verification contracts, knowledge-graph `ArtifactRef(run_id=...)`, and GC pinned-run queries use `SimulationStoreAdapter` and RunCard IDs. |
| Raw HDF5 datasets (`runs/*.h5`, cluster scratch) | **Zero rewrite** | Keep multi-GB `complex64`/`complex128` HDF5 files outside `trackio`'s blob store via `trackio.references.ReferenceHandler` (`file://` URIs) and inspect via `h5grove`. |

---

## 3. Step-by-Step Migration Checklist

### Step 1. Install `trackio` (core MIT package, no Gradio)
```bash
uv pip install "trackio>=0.47.0"
# Verify Gradio-free Starlette + SQLite CLI works offline
trackio --help
```
Set `TRACKIO_DIR=<project>/.lemmata/trackio` so project telemetry stays inside gitignored `.lemmata/` and never pollutes global `$HOME`. For Slurm jobs, export `TRACKIO_HANDLE_SIGTERM=1` so preemption flushes buffered metrics cleanly.

### Step 2. Map `RunCard` fields to `trackio` without losing physics fidelity
Our source audits identified 3 physics features that `sillon` provides and stock `trackio` lacks. Preserve them inside `TrackioStoreAdapter`:

1. **3-tier AST `logic_hash`.** `trackio/provenance.py` computes exact SHA-256 over the entry script and local modules, but does *not* normalize numeric literals or comments. Keep `lemmata-runs`'s AST literal normalizer and persist `logic_hash`, `ast_hash`, `source_hash`, and `conventions_sha256` inside the run's structured `config` dict (`_phys.logic_hash`, `_phys.parameters.physical`, `_phys.parameters.numerical`).
2. **Tolerance-based numerical health checks and pinning.** Store `RunCard.health_checks`, `overall_health`, `claim_ids`, and `pinned` in `config._phys` (or a thin companion SQLite index table) so `set_pinned()` and `lemmata-gc` protected-root lookups stay O(1) and deterministic.
3. **Complex HDF5 arrays (`complex64` and `complex128`).** Stock `trackio` `Files.svelte` caps previews at 50 KB plain text and has no HDF5 viewer. Register a `file://` `ReferenceHandler` (`trackio/references.py:132-168`) linking each `RunCard.hdf5_datasets` entry to its on-disk HDF5 path and SHA-256 digest, and keep `Hdf5SliceAdapter` (`h5grove` or `h5py`) serving slices.

### Step 3. Export existing `sillon` runs and import into `trackio`
```bash
# 1. Dump existing RunCards through the protocol boundary (preserving run_id UUIDs)
#    (using lemmata-runs export / list_runs(limit=100000) -> runs_export.jsonl)
# 2. Replay each RunCard into TrackioStoreAdapter.log_run(card)
# 3. Verify run counts, sweep parameter diffs, and pinned flags match 1:1
```
Keep `.lemmata/sillon.db` read-only in `.lemmata/archive/` until verification completes.

### Step 4. Apply audited `trackio` safety guardrails
- **Never bind unauthenticated public reads.** Stock `trackio show --host 0.0.0.0` leaves read endpoints unauthenticated (`trackio/asgi_app.py`). Always bind `--host 127.0.0.1` and tunnel via SSH or Tailscale.
- **Block permanent hard-deletes.** Stock `trackio.delete_project()` permanently removes databases without soft-trash and `delete_run()` can leave orphan media (`sqlite_storage.py:3955-4019`). Route all deletions through `lemmata-gc` (14-day `.lemmata/trash/` quarantine).
- **Avoid `trackio logbook run` for multi-process solvers.** `logbook.py:2249-2274` spawns without `start_new_session=True` (no PGID kill). Keep solver launches inside `lemmata-hpc` or PGID-isolated runners.

### Step 5. Switch `lemmata/config.yaml`
```yaml
adapters:
  sim_store: trackio
```

---

## 4. Verification and rollback

**Verification checklist:**
- [ ] `list_runs()`, `get_run(run_id)`, `diff_sweep(run_ids)`, and `set_pinned(run_id, True)` pass the exact `SimulationStoreAdapter` contract test suite.
- [ ] `trackio query <project> "SELECT COUNT(*) FROM configs"` succeeds via the C-level read-only authorizer and matches exported `sillon` run count.
- [ ] Running `lemmata-gc` refuses to delete any HDF5 dataset referenced by a pinned `trackio` run.
- [ ] `Hdf5SliceAdapter` reads a `complex128` dataset slice referenced by a migrated `RunCard` with zero NaN or precision loss.

**Instant rollback:**
1. Restore `adapters.sim_store: sillon` in `lemmata/config.yaml`.
2. Re-point `.lemmata/sillon.db` from `.lemmata/archive/`.
3. Export any newly logged `trackio` runs back to `RunCard` JSONL and replay into `sillon`.
