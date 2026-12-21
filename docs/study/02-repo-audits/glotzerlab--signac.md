# Repo Audit: `glotzerlab/signac`

- **URL:** https://github.com/glotzerlab/signac
- **Audited Commit:** `4642203` (`2026-12-17`) · **Version:** `2.4.2` (`SCHEMA_VERSION = 2`)
- **Verified License:** `BSD-3-Clause` (verified in `LICENSE.txt:1-29` and `pyproject.toml:16`; Copyright 2016–2026 The Regents of the University of Michigan; NumFOCUS Affiliated Project; vendored deps permissive: `configobj` `BSD-3-Clause` in `signac/_vendor/configobj/LICENSE:1-40`, `deprecation` `Apache-2.0` in `signac/_vendor/deprecation/LICENSE:1-201`; runtime deps in `pyproject.toml:32-44` & `uv.lock` all permissive: `filelock@4.3.3`, `packaging@26.3`, `synced_collections@1.0.1`, `tqdm@4.70.1`, optional `h5py@3.16.0` — zero commercial watermark or copyleft traps)
- **Track:** `Tier-1` — `Track F: Scientific Simulation Trackers, Provenance Stores & Multimodal Data Viewers`
- **Primary Stack:** Pure Python `>=3.12` (`pyproject.toml:15`, **10,475 LOC** across 21 core modules + 4,282 LOC vendored + 8,619 LOC pytest suite) backed by `synced_collections` JSON dicts (`BufferedJSONAttrDict`/`JSONAttrDict`), optional `h5py` (`H5Store`), optional `pandas` (`to_dataframe`, Jupyter HTML repr), and `argparse` CLI (`signac`)
- **Strategic Verdict:** `COMPOSE COMPONENT — USE DIRECTLY`
- **Customization Effort:** `S` (zero-fork direct Python/CLI adoption as our Layer-1 HPC-safe simulation workspace store via a ~250-LOC MCP/harness adapter that disables `$where`, canonicalizes float statepoints, wraps `remove()` with soft-trash/GC checks, and gates `update_cache()`; or `S` upstream PR / surgical patch of `< 30 LOC` for the three verified query/cache bugs)

---

## 1. Executive Verdict

`glotzerlab/signac` is a remarkably clean, **10,475-LOC** pure-Python data-space manager built by the University of Michigan Glotzer computational physics group to organize large, heterogeneous parameter sweeps directly on POSIX and HPC parallel filesystems with **zero running database daemon**. Every simulation point maps deterministically from a sorted JSON statepoint dictionary to an MD5-hashed workspace directory (`workspace/<32-hex-id>/signac_statepoint.json`), accompanied by a schema-free per-job JSON document (`signac_job_document.json`), an optional HDF5 dict wrapper (`H5Store`), schema-on-read parameter-space inference (`detect_schema()`), a MongoDB-like query engine with physics-aware `$near` (`math.isclose`) tolerance matching, **1D parameter-axis neighbor detection** (`get_neighbors()` with "shadow project" seed projection), human-readable symlink projections with dead-branch GC (`create_linked_view()`), and conflict-safe `rsync`-like project synchronization (`sync_projects()`). **However, deep source inspection reveals concrete HPC and agent-safety walls that require wrapping rather than blind adoption:** (1) `find_jobs()` discards its in-memory `_SearchIndexer` on every call and **never caches `signac_job_document.json`**, causing `N` synchronous single-threaded `open()` RPCs on Lustre whenever a query touches `doc.*`; (2) a verified silent wrong-result bug in `filterparse.py:219-230` (`_root_keys` omits `$not`) causes negated document queries like `{"$not": {"doc.converged": True}}` to skip loading documents and silently return every job; (3) `$where` executes bare `eval(argument)(value)` (`_search_indexer.py:163-166`), an RCE vector if exposed directly to LLM agents; (4) `update_cache()` (also called unconditionally by `get_neighbors()`) writes to a **hardcoded non-unique temp file** `.signac/statepoint_cache.json.gz~` (`project.py:1463`), racing under concurrent HPC workers; and (5) flat unsharded `workspace/<md5>/` directories, float-JSON hash fragility (`1` vs `1.0`, `0.1+0.2`), unlocked `project.doc`/`job.doc` last-writer-wins updates, and irreversible `shutil.rmtree` removal must be guarded by the harness. **Recommendation:** **Compose unmodified** as the Layer-1 filesystem-backed simulation workspace store (interoperating natively with `glotzerlab/signac-dashboard` and `glotzerlab/row`), wrapped behind a thin `S`-effort harness/MCP adapter (and an optional ephemeral DuckDB/SQLite read-through index on Machine A for `> 10^4`-job `doc.*` queries).

---

## 2. Verified Architecture & Code Map

```text
glotzerlab/signac/                     (10,475 core LOC + 4,282 vendored LOC + 8,619 test LOC)
├── pyproject.toml                     # BSD-3-Clause, Python >=3.12, 4 runtime deps (filelock,
│                                      # packaging, synced_collections, tqdm), optional h5py, CLI entry (L8-56)
├── LICENSE.txt                        # BSD 3-Clause License, Regents of the University of Michigan (L1-29)
├── benchmarks/benchmarks.py           # airspeed-velocity (asv) benchmarks for len/iter/open/find (159 LOC)
├── signac/
│   ├── __init__.py                    # Public API + JSONDict/buffered aliases from synced_collections (45 LOC)
│   ├── version.py                     # __version__ = "2.4.2", SCHEMA_VERSION = 2 (15 LOC)
│   ├── project.py                     # Project (L136-1756), TemporaryProject (L1760), JobsCursor (L1810-2248):
│   │                                  # workspace/<id> discovery, _sp_cache + statepoint_cache.json.gz,
│   │                                  # find_jobs/groupby/to_dataframe, detect_schema, check/repair, get_neighbors (2,336 LOC)
│   ├── job.py                         # calc_id MD5 sorted-JSON hash (L34-54), _StatePointDict (L62-242),
│   │                                  # Job handle (L245-1091): sp/doc/data/stores, init/clear/remove/move/sync (1,091 LOC)
│   ├── _search_indexer.py             # Ephemeral in-memory Mongo-like query engine: _TypedSetDefaultDict
│   │                                  # + _float (L49-109), $near isclose (L168-189), $where eval (L163-166),
│   │                                  # dotted-key indexing & boolean $and/$or/$not reduction (495 LOC)
│   ├── filterparse.py                 # CLI/API query parser, _add_prefix (sp./doc., L196-216),
│   │                                  # _root_keys (L219-230 — omits $not!) (262 LOC)
│   ├── schema.py                      # Schema-on-read _build_job_statepoint_index (L30-70) & ProjectSchema
│   │                                  # formatting/diffing/_repr_html_ (L73-252) (252 LOC)
│   ├── _neighbor.py                   # Parameter-axis neighbor detection & prepare_shadow_project for
│   │                                  # ignored RNG seeds / coupled variables (L17-328) (328 LOC)
│   ├── diff.py                        # diff_jobs(): set-intersection statepoint diff across jobs (67 LOC)
│   ├── h5store.py                     # H5Group (L193-264), H5Store (L266-524, class RLock L315, pandas/PyTables
│   │                                  # close-reopen L117-122,138-151), H5StoreManager (L526-556) (556 LOC)
│   ├── _dict_manager.py               # Generic file-per-key mapping with UUID temp-file os.replace (139 LOC)
│   ├── sync.py                        # FileSync, DocSync (NO_SYNC/COPY/update/ByKey), _FileModifyProxy
│   │                                  # (dry_run + ~ rollback backups), sync_jobs & parallel sync_projects (871 LOC)
│   ├── linked_view.py                 # create_linked_view(): parameter-path symlinks + tree-colored
│   │                                  # incremental dead-branch GC (_analyze_view/_find_dead_branches) (341 LOC)
│   ├── import_export.py               # Dir/zip/tar(.gz/.bz2/.xz) import & export, schema regex parser,
│   │                                  # ZipSlip guard (L897-905) & Python 3.12 tar filter="data" (L1157-1160) (1,274 LOC)
│   ├── _config.py                     # .signac/config + ~/.signacrc ConfigObj loader & upward discovery (152 LOC)
│   ├── _utility.py                    # _mkdir_p, _dotted_dict_to_nested_dicts, _to_hashable, _nested_dicts_to_dotted_keys (178 LOC)
│   ├── errors.py                      # Typed SyncConflict / JobsCorruptedError / IncompatibleSchemaVersion hierarchy (141 LOC)
│   ├── __main__.py                    # Full argparse CLI (19 subcommands incl. find/schema/neighbors/sync/shell) (1,668 LOC)
│   ├── migration/                     # FileLock-guarded schema migrations (v0->v1->v2); ONLY filelock site (264 LOC)
│   └── _vendor/                       # Vendored configobj (BSD-3-Clause) & deprecation (Apache-2.0) (4,282 LOC)
└── tests/                             # 15 pytest modules covering jobs, queries, buffered mode, h5store, sync, neighbors (8,619 LOC)
```

**On-Disk Project Layout (Schema v2):**
```text
<project_root>/
├── .signac/
│   ├── config                         # ConfigObj INI (schema_version = 2) (_config.py:15)
│   ├── statepoint_cache.json.gz       # Optional gzipped {job_id: statepoint} cache (project.py:159)
│   └── shell_history                  # Readline history for `signac shell` (__main__.py:102)
├── signac_project_document.json       # Project-wide JSON dict (project.py:153, 374)
├── signac_data.h5                     # Project-wide default H5Store (project.py:156, 481)
└── workspace/                         # Hardcoded non-configurable directory in v2 (project.py:191, v1_to_v2.py:59)
    └── <32-char-md5-job-id>/
        ├── signac_statepoint.json     # Immutable-by-convention parameter dict (job.py:269)
        ├── signac_job_document.json   # Mutable JSON results/status dict (job.py:276)
        ├── signac_data.h5             # Per-job HDF5 array datastore (job.py:279, 670)
        └── <arbitrary simulation files / checkpoints / plots / HDF5s>
```

**Component Layer Mapping:**
- **Backend / Storage / DB:** Zero database engine or daemon. Plain-text JSON files managed via `synced_collections.backends.collection_json` (`JSONAttrDict` for statepoints at `job.py:62`; `BufferedJSONAttrDict(..., write_concern=True)` for job/project documents at `job.py:567-569`, `project.py:374-376`), optional gzipped statepoint cache (`project.py:1440-1496`), and optional `h5py` HDF5 containers (`h5store.py:266-556`).
- **Query & Schema Engine:** Ephemeral schema-on-read in-memory indexer (`_search_indexer.py:221-495`, `schema.py:30-252`, `filterparse.py:12-262`) plus 1D parameter-axis neighbor graph (`_neighbor.py:17-328`).
- **Agent Runtime / Protocol:** None (single-purpose Python data-space library & CLI; zero LLM, MCP, ACP, or subagent runtime).
- **UI / Windowing:** None beyond CLI (`__main__.py:886-1665`), Python REPL (`signac shell`, `__main__.py:794-884`), filesystem symlink views (`linked_view.py:18-341`), and IPython/Jupyter `_repr_html_()` tables (`project.py:224-240, 2211-2248`, `schema.py:213-218`). Web UI is decoupled into `glotzerlab/signac-dashboard`.
- **Remote / HPC Layer:** Local/mounted POSIX & parallel-FS operations only (`sync.py:530-871`, `import_export.py:464-528`); zero SSH/Slurm/daemon code (workflow scheduling lives in `glotzerlab/row`, replacing archived `signac-flow`).
- **Plugin / Extension Hooks:** Pure-Python subclassing (`Project`/`Job` classmethods at `project.py:1532, 1569`), strategy callables (`FileSync`/`DocSync` at `sync.py:370-472`, `path`/`schema`/`copytree` at `project.py:952-1264`), and open JSON/HDF5 file conventions. Zero entry-point plugin registry, lifecycle hooks, or IPC API.

---

## 3. Rubric Scorecard (Code-Cited)

*Note: `glotzerlab/signac` is a single-purpose computational-science workspace and statepoint-indexing library (Track F). Genuinely out-of-scope agent/harness functional axes (`#1`, `#3`, `#4`, `#6`) are marked `N/A` (`-1` in JSON) per rubric rules; all touched functional axes (`#2`, `#5`, `#7`, `#8`) and all six Architecture/UX/Remote/Safety axes (`A1`–`A6`) are scored `0–5`.*

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| #1 Model-Agnostic Core | **N/A** | Single-purpose Python data-space library & CLI (`pyproject.toml:8-56`); makes no claim to host LLMs, agent CLIs, or MCP/ACP runtimes. |
| #2 Physics Sim Tracker | **4** | Strong research-ready parameter-sweep tracker completely decoupled from Git ancestry: deterministic MD5 statepoint dirs (`job.py:34-54, 366`), schema-on-read heterogeneous coverage (`detect_schema()`, `schema.py:30-252`), Mongo-style queries with `$near` float tolerance (`_search_indexer.py:168-189`), 1D axis neighbor discovery with shadow seed projection (`_neighbor.py:17-328`, `project.py:1691-1756`), `diff_jobs` (`diff.py:9-67`), `to_dataframe()` (`project.py:2124-2202`), per-job JSON docs + `H5Store` arrays (`h5store.py:266-556`), and conflict-safe `sync_projects` (`sync.py:669-871`). Short of `5` due to no execution/provenance DAG or observable plots, no remote SSH/Slurm transport, uncached serial `doc.*` queries (`project.py:1384-1395`), the `$not` doc-query bug (`filterparse.py:219-230`), and float-JSON hash sensitivity. |
| #3 Subagents Tracker | **N/A** | Out of scope; zero agent/subagent spawning, Git worktree management, or background process orchestration. |
| #4 Side-Chat Tree | **N/A** | Out of scope; zero conversational UI, prompt builder, or branching chat state. |
| #5 Explorer & Multi-Media | **2** | Provides programmatic HDF5/NumPy/Pandas array I/O (`H5Store`, `h5store.py:266-556`), human-readable symlink directory trees for OS file explorers (`create_linked_view()`, `linked_view.py:18-341`), and Jupyter `_repr_html_()` pandas tables capped at `<= 100` jobs (`project.py:224-240, 2211-2237`, `schema.py:213-218`). Zero code/LaTeX/Lean editor, plot/PDF viewer, or interactive HDF5 visualizer (delegated to `signac-dashboard` / `h5web`). |
| #6 Logical Knowledge Graph | **N/A** | Out of scope; models flat parameter-indexed job sets plus 1D parameter-axis neighbor adjacency (`_neighbor.py:203-328`), not a claim/derivation epistemic knowledge graph. |
| #7 File Org & Safe GC | **3** | Enforces crisp, collision-free simulation workspace layout (`workspace/<md5>/`, `.signac/`, standardized `signac_*.json`/`signac_data.h5` names; `project.py:153-191`, `job.py:269-280`), dead-branch symlink GC (`_find_dead_branches`, `linked_view.py:315-341`), archive import/export with path-traversal guards (`import_export.py:897-905, 1157-1160`), and `check()`/`repair()` corruption recovery (`project.py:1266-1363`). Docked from `4–5` because `job.remove()` and `job.clear()` execute irreversible `shutil.rmtree` / `os.remove` (`job.py:782-816`) with zero soft-trash, reference checks, or gitignored-binary guards (`signac rm` only prompts if `-i` is passed, `__main__.py:226`). |
| #8 Physics-Specific (`#8a–#8i`) | **3** | Covers computational-physics sweep infrastructure deeply: `$near` relative/absolute float-tolerance queries (`_search_indexer.py:168-189`), `int`/`float` query unification vs. schema type separation (`_search_indexer.py:49-109, 371-374`), multi-dimensional sweep neighbor lists with shadow seed projection (`_neighbor.py:17-328`), native HDF5/NumPy/Pandas integration (`h5store.py:67-172`, `tests/test_numpy_integration.py`), and daemonless HPC-oriented storage. Out of scope for symbolic math, Lean 4, Zotero/arXiv, numerical verifiers, or manuscript handoff. |
| A1 Frontend UI/UX & Workbench Polish | **1** | Headless Python library + `argparse` CLI (`__main__.py:886-1665`) + readline Python REPL (`signac shell`, `__main__.py:794-884`) + minimal Jupyter HTML repr (`project.py:2211-2248`). Good CLI touches (`difflib` job-ID suggestions at `__main__.py:124-131`, `tqdm` progress bars), minor CLI string bugs (`__main__.py:235, 238, 311, 661`), and zero desktop/web workbench UI, split panes, or multi-window support. |
| A2 Remote Control (`C → A → B`) | **2** | Daemonless design sits naturally on shared HPC filesystems (Lustre/GPFS) and survives disconnects without a DB server, and `sync_projects()` offers `selection` + `exclude` regexes + `DocSync.ByKey` + `dry_run` (`sync.py:669-871`). However, it has zero SSH/Slurm transport, zero persistent remote server/client split (`sync` requires both projects mounted locally, `sync.py:765-850`), and real parallel-FS scaling/concurrency hazards (flat `workspace/`, uncached serial `doc.*` scans, fixed `statepoint_cache.json.gz~` race at `project.py:1463`). |
| A3 Forkability & Rebase Cost | **5** | Exceptionally clean, modular 10,475-LOC pure-Python codebase with 4 lightweight runtime dependencies (`pyproject.toml:32-41`), 8,619 LOC of pytest tests, `asv` benchmarks, strict `mypy`/`black`/`isort` tooling (`pyproject.toml:72-125`), and Linux/macOS/Windows CI on Python 3.12–3.14 (`.github/workflows/run-pytest.yml:29-38`). Localized modules make surgical patching trivial and composition requires zero fork. |
| A4 Plugin / Extension Surface | **3** | Clean Python composition & strategy seams: `cls`-aware `Project` subclassing (`project.py:1532, 1569`), pluggable `FileSync`/`DocSync` conflict resolvers (`sync.py:370-472`), custom `path`/`schema`/`copytree`/`groupby` callables (`project.py:952-1264, 1935`), and an open plain-text JSON + HDF5 disk contract consumed by `signac-dashboard` and `row`. Lacks entry-point plugins, lifecycle hooks (`on_init`/`on_remove`), MCP/ACP server, or HTTP/WS IPC. |
| A5 License & Packaging | **5** | Clean `BSD-3-Clause` (`LICENSE.txt:1-29`, `pyproject.toml:16`), NumFOCUS affiliated (`README.md:3`), all vendored and runtime deps permissively licensed (`configobj` BSD-3-Clause, `deprecation` Apache-2.0, `synced_collections` BSD-3-Clause, `filelock`/`packaging`/`tqdm`/`h5py`), active maintenance (`4642203`, `2026-12-17`, v2.4.2), pure-Python PyPI + conda-forge packaging, zero cloud lock-in. |
| A6 Safety & Data-Loss Invariants | **3** | Strong data-integrity baselines: atomic JSON writes (`write_concern=True` on `job.doc`/`project.doc`, `job.py:568`, `project.py:375`), `BufferedError` stale-flush guard (`tests/test_buffered_mode.py:164-172`), conflict-raising sync with `~` rollback backups + `dry_run` (`sync.py:328-365, 499-500, 781-788`), ZipSlip & `tarfile(filter="data")` hardening (`import_export.py:897-905, 1157-1160`), and `check()`/`repair()` hash validation (`project.py:1266-1363`). Held to `3` by five verified hazards: unsanitized `eval()` in `$where` (`_search_indexer.py:166`), silent wrong results on `$not` `doc.*` queries (`filterparse.py:219-230`), fixed-path `statepoint_cache.json.gz~` concurrent race (`project.py:1463`), unlocked `project.doc`/`job.doc` lost updates & crash-vulnerable `_StatePointDict._save()` (`job.py:124-173`), and irreversible `shutil.rmtree` (`job.py:816`). |

---

## 4. Source-Code Probe Findings

### Probe 1: Data Model, Zero-DB-Lock Statepoint Hashing & Schema-on-Read Queries on HPC Filesystems (`#2, #6`) — *Core Phase 1 Architectural Question*

- **Content-Addressed MD5 Statepoint Workspace Hashing (`signac/job.py:34-54, 291-294, 366`):**
  - `calc_id(statepoint)` serializes the parameter dict with `json.dumps(statepoint, cls=SyncedCollectionJSONEncoder, sort_keys=True)` and takes the 32-character hex MD5 digest (`hashlib.md5(blob.encode()).hexdigest()`), mapping the job directly to `workspace/<id>/` (`project.py:191`, `job.py:366`). `os.sep.join(...)` is deliberately used instead of `os.path.join`/`pathlib.Path` on hot paths for performance (`project.py:189, 619, 882`, `job.py:355, 366`).
  - **Decoupled from Git Ancestry & Schema-Free:** Every job directory is self-describing plain text (`signac_statepoint.json`, `signac_job_document.json`) plus arbitrary binaries and optional `signac_data.h5`. Adding new physics parameters mid-campaign requires zero DB migrations; `detect_schema(exclude_const=True)` (`project.py:638-677`, `schema.py:30-252`) discovers full regime coverage and mixed types on read.
  - **Float-Hash Fragility Trap (`job.py:51-54` vs. `_search_indexer.py:371-374`):** Because `calc_id` hashes raw JSON text, `{"T": 1}` (`"1"`) and `{"T": 1.0}` (`"1.0"`), or `{"dt": 0.3}` and `{"dt": 0.1 + 0.2}` (`"0.30000000000000004"`), hash to **different job directories** (silently duplicating physics simulations), even though `_SearchIndexer` deliberately unifies `1` and `1.0` during equality queries (`_search_indexer.py:371-374`) and keeps them distinct in `_TypedSetDefaultDict` via a `_float` hash offset (`_search_indexer.py:49-109`) so `detect_schema()` surfaces type drift.
- **Locking & Concurrency Audit on Lustre / GPFS / NFS:**
  - **Confirmed Zero DB Lock in Normal Operation:** `filelock.FileLock` is imported and invoked in **exactly one place** across the entire codebase: one-off schema migrations (`signac/migration/__init__.py:8, 15, 109`). Normal `Project`/`Job` reads and writes acquire only in-process `threading.RLock()` instances (`project.py:177`, `job.py:284`, `h5store.py:315`).
  - **Atomic Replace ≠ Multi-Writer Concurrency Control (`job.py:567-569`, `project.py:374-376`):** `job.doc` and `project.doc` use `BufferedJSONAttrDict(..., write_concern=True)` from `synced_collections`, which prevents torn/truncated JSON files via temp-file + `os.replace`, **not** cross-process read-modify-write locking. Independent Slurm workers writing to their own `workspace/<id>/signac_job_document.json` are lock-free and Lustre-safe; **however**, concurrent HPC tasks writing different keys to the *same* `job.doc` or to the shared `signac_project_document.json` suffer silent last-writer-wins lost updates. Inside `with signac.buffered():`, external file modification is detected at flush time via `BufferedError` (`tests/test_buffered_mode.py:164-172`).
  - **Statepoint Mutation Crash Window (`job.py:81, 112-175`):** `_StatePointDict` sets `write_concern=False` (`job.py:81`) and migrates a mutated statepoint via a 4-step unlocked sequence: `os.replace(sp, sp~)` (L128) → `os.replace(old_dir, new_dir)` (L131) → `os.remove(new_dir/sp~)` (L156) → `job.init()` (L172). While `os.replace` safely raises `DestinationExistsError` and rolls back on directory collision (`L132-135`), a `SIGKILL`/Slurm walltime kill between L131 and L172 leaves `<new_id>` without a valid `signac_statepoint.json` (`JobsCorruptedError`).
  - **CONCURRENCY BUG #1 — Hardcoded Non-Unique Cache Temp File (`project.py:1461-1474, 1754`):** `Project.update_cache()` writes `.signac/statepoint_cache.json.gz` via the **fixed path** `fn_cache_tmp = fn_cache + "~"` (L1463) instead of a PID/UUID temp file, then calls `os.replace(fn_cache_tmp, fn_cache)` (L1474). Because `Project.get_neighbors()` unconditionally calls `self.update_cache()` (`project.py:1754`), two concurrent HPC tasks running either method on a shared filesystem race on the exact same `~` file, corrupting the gzip payload or raising `ENOENT`.
- **Schema-on-Read Query Performance & HPC Metadata Scaling (`project.py:191, 526-529, 571, 679-714, 1364-1429`):**
  - **Clever Content-Addressed Statepoint Cache:** Because `job_id = md5(statepoint)` is immutable for a given ID, `Project._sp_cache` loads `.signac/statepoint_cache.json.gz` lazily once (`project.py:526-529, 928-931`) as a monotonic superset that never needs invalidation (`project.py:204-210`). Once `update_cache()` has run, `sp.*` queries avoid `N` file opens (only `os.listdir(self.workspace)` at `project.py:571` + 1 gzip read). Updating the cache parallelizes cold reads across a `ThreadPool()` (`project.py:1421-1423`).
  - **CRITICAL HPC BOTTLENECK #1 — Uncached, Single-Threaded `doc.*` Scans (`project.py:709-713, 1382-1396`):** Every `project.find_jobs(filter)` call creates a fresh `_SearchIndexer` and discards it immediately after returning IDs (`project.py:710-713`). Whenever `include_job_document=True` (`"doc" in _root_keys(filter)`, L711), `_build_index()` synchronously opens and parses `workspace/<id>/signac_job_document.json` for **every job in the workspace** on a single thread (`project.py:1384-1395`) with zero disk or in-memory caching. On a 10,000-job Lustre workspace, filtering on `doc.converged` fires 10,000 serial Lustre MDS `open/read/close` RPCs per query.
  - **CRITICAL HPC BOTTLENECK #2 — Unsharded Flat `workspace/` Directory (`project.py:191`, `migration/v1_to_v2.py:12-13, 59-65`):** Schema v2 hardcodes a single flat `workspace/` directory containing all `<32-hex-id>` folders (no 2-char prefix sharding like `.git/objects/ab/cdef...`). At `10^4–10^6` jobs, `os.listdir(self.workspace)` (`project.py:571`) and parallel job creation contend heavily on one Lustre/GPFS directory inode.
  - **VERIFIED SILENT WRONG-RESULT BUG — `_root_keys()` Omits `"$not"` (`filterparse.py:207-208, 219-230` + `project.py:711`):**
    ```python
    # signac/filterparse.py:219-230
    def _root_keys(filter):
        for key, value in filter.items():
            if key in ("$and", "$or"):  # <-- BUG: "$not" missing (handled in _add_prefix at L207!)
                for item in value:
                    for key in _root_keys(item):
                        yield key
            elif "." in key:
                yield key.split(".", 1)[0]
            else:
                yield key
    ```
    Any query whose only `doc.*` reference sits inside `$not` — e.g. `project.find_jobs({"$not": {"doc.converged": True}})` or `{"$and": [{"sp.T": 1.0}, {"$not": {"doc.converged": True}}]}` — yields `"$not"` instead of `"doc"`, setting `include_job_document=False` (`project.py:711`). `_SearchIndexer._find_result` (`_search_indexer.py:432-434`) then finds `0` matches for `doc.converged` (never loaded!) and negates `set()` against `set(self)`, **silently returning every job in the sweep including already-converged ones**. (`tests/test_project.py:363-388` tests `$and`/`$or` mixed `doc` filters but never `$not` over `doc`.)
  - **Global Class-Level Lock & Pandas Reopen Dance in `H5Store` (`h5store.py:117-122, 138-151, 315, 363-403`):** `H5Store._thread_lock = RLock()` (`h5store.py:315`) is a *class* attribute shared across all `H5Store` objects in the process (serializing threads accessing distinct `.h5` files), offers no cross-process/Lustre HDF5 locking controls by default (though `**kwargs` pass to `h5py.File` at L365), and closes/reopens the file via `pandas.HDFStore` (PyTables) on every pandas read/write (`L118-122, 141-150`).

### Probe 2: Run Cards & Metric Coupling (`#2, #8a`)
- **Explicitly Non-Scalar & Multi-Observable:** `signac` never hard-wires a single scalar metric or red/green parent comparison. Each job stores arbitrary nested JSON parameters (`sp`), arbitrary multi-observable JSON metadata (`doc`), arbitrary binary files, and structured HDF5 arrays (`job.data` / `job.stores[*]`).
- **Physics Sweep Comparison Primitives:**
  - `project.detect_schema(exclude_const=True)` (`project.py:638-677`, `schema.py:88-203`) summarizes full parameter-regime coverage with value counts and types.
  - `signac.diff_jobs(*jobs)` (`diff.py:9-67`) strips common parameters via set intersection to show only differentiating control knobs (minor edge-case bug: empty nested dicts `{}` yielded at `_utility.py:174` are unhashable in `set(...)` at `diff.py:58`).
  - `project.get_neighbors(ignore=[...])` (`project.py:1691-1756`, `_neighbor.py:17-328`) computes adjacent points along every varying physical parameter axis and uses bijective "shadow projection" (`prepare_shadow_project`, `_neighbor.py:17-127`) to ignore RNG seeds or coupled variables — directly useful for finite-size scaling, convergence checks, and parameter continuation.
  - `project.find_jobs(...).to_dataframe(usecols=..., flatten=True)` (`project.py:2124-2202`) exports heterogeneous sweeps into pandas DataFrames.
- **No Built-In Verdicts or Visual Cards:** Tolerance-based numerical health checks, pass/fail badges, and compact observable plots are intentionally out of scope (handled by downstream `signac-dashboard` cards or harness verifiers).

### Probe 3–4: Chat Tree & Prompt Builder (`#4`) and Agent Protocol & Subagent Lifecycle (`#1, #3`)
- **Out of Scope (`N/A`):** Verified across all 21 source modules in `signac/` that there is zero LLM API client, prompt builder, chat/session store, MCP/ACP adapter, subagent spawner, Git worktree manager, or streaming event log.

### Probe 5: Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **Headless CLI + REPL + Symlink Views (`__main__.py:794-1665`, `linked_view.py:18-341`):** Ships 19 CLI subcommands (`init`, `job`, `statepoint`, `neighbors`, `diff`, `document`, `rm`, `move`, `clone`, `find`, `view`, `schema`, `shell`, `sync`, `import`, `export`, `update-cache`, `config`, `migrate`) plus an interactive Python REPL (`signac shell`) with readline tab-completion and project-local `.signac/shell_history` (`__main__.py:102, 848-874`). `create_linked_view()` constructs human-readable `view/param/val/job -> ../../workspace/<md5>` trees for browsing in Finder/VS Code/file managers (`linked_view.py:18-112`).
- **Jupyter HTML Representation (`project.py:224-240, 2211-2248`, `schema.py:213-218`):** Renders a pandas HTML table (`max_rows=20`) when `len(jobs) <= 100` and falls back to `"N job(s) found"` above 100 jobs (`project.py:2223`).
- **Verified Minor CLI Bugs:** `__main__.py:235, 238` log literal `"Cleared f{job_id}"` / `"Removing f{job_id}"` (missing `f`-string prefix); `__main__.py:311` calls `format_lines("sp ", job_id, doc)` mislabeling documents as `"sp "` under `signac find --doc --one-line`; `__main__.py:661` drops the `f` prefix before `{schema_version}` in `main_migrate`.
- **No Workbench UI:** Zero split-screen/dockable panes, multi-window support, LaTeX/Lean/code editing, plot rendering, or interactive HDF5 visualization.

### Probe 6: Remote Control & HPC Execution (`#2, #8i, A2`)
- **No Daemon, No SSH/Slurm Execution:** Verified zero `subprocess`, `ssh`, `slurm`, `http`, or `socket` transport code anywhere in `signac/`. Workflow submission is externalized (`glotzerlab/row`), and `signac` operates strictly on locally mounted filesystems.
- **Selective Local/Mounted Project Sync (`signac/sync.py:135-871`):** `sync_projects(source, destination, strategy=..., exclude=..., doc_sync=..., selection=..., check_schema=True, dry_run=..., parallel=..., collect_stats=...)` provides `rsync`-like one-way synchronization between two locally accessible `Project` trees with regex file exclusion (`sync.py:484, 496`), nested key-by-key JSON merging (`DocSync.ByKey`, `sync.py:431-472`), `FileTransferStats(num_files, volume)` (`sync.py:666`), and `ThreadPool` parallelism (`sync.py:852-863`). Notably, in `main_sync` (`__main__.py:387-402`), `--size-only` and `--round-times` monkey-patch stdlib `filecmp._sig` globally in-process to cope with heterogeneous filesystem timestamp resolution.
- **Implication for 3-Machine (`C → A → B`) Topology:** Works cleanly as the **on-disk state store on Machine B (HPC)** and mirrored subset store on **Machine A**, provided selective transfer across the SSH boundary is handled by our harness (`rsync`/SFTP + `signac sync` or `signac export -f <filter> subset.tar.gz`) rather than `signac` alone.

### Probe 7: Workspace Hygiene, Hooks & Safe Deletion (`#7, A6`)
- **Strong Positive Hygiene & Recovery Primitives:**
  - Deterministic content-addressed workspace layout eliminates ad-hoc folder naming (`workspace/<md5>/`, `.signac/`, `job.py:366`, `_config.py:15`).
  - `linked_view.py:156-341` builds a path tree of existing symlinks, colors live paths (`_color_path`), and removes only dead branches (`_find_dead_branches`, bottom-up `os.unlink`/`os.rmdir`) without touching job data.
  - `project.check()` & `project.repair()` (`project.py:1266-1363`) detect hash/content mismatches in `signac_statepoint.json` and repair from `.signac/statepoint_cache.json.gz` or relocate misnamed directories.
  - `import_export.py:897-905, 1157-1160` blocks ZipSlip path traversal (`os.pardir` escape check added in v2.4.2) and enforces `tarfile.extractall(path=tmpdir, filter="data")` on Python `>=3.12`.
  - `sync.py:328-365` creates `~` file/doc rollback backups on sync errors and defaults to raising `SchemaSyncConflict`/`FileSyncConflict`/`DocumentSyncConflict` instead of clobbering.
- **Concrete Safety & Anti-Pattern Findings:**
  1. **CRITICAL SECURITY HAZARD — Bare `eval()` in `$where` (`signac/_search_indexer.py:163-166`):**
     ```python
     elif op == "$where":
         def op(value, argument):
             return eval(argument)(value)
     ```
     Passing any dict containing `{"a": {"$where": "__import__('os').system(...)"}}` to `project.find_jobs()` executes arbitrary Python. Must be stripped/blocked before exposing `find_jobs()` to LLM agents or remote clients.
  2. **Irreversible Deletion Without Trash or Reference Checks (`job.py:772-830`, `__main__.py:221-239`):** `job.remove()` runs `shutil.rmtree(self.path)` (`job.py:816`) and `job.clear()` deletes all non-metadata files/directories (`job.py:782-790`) immediately — zero soft-trash, zero check for gitignored scientific binaries, zero check for active Slurm jobs or downstream paper/KG references (`signac rm` does not prompt unless `-i` is passed).
  3. **Temp-File Leak in `_DictManager.__setitem__` (`signac/_dict_manager.py:69-87`):** If `os.replace(self[tmp_key].filename, self[key].filename)` raises `OSError` (e.g., cross-device or permission error), the `except OSError` clause (L75-79) re-raises without hitting the `except Exception` temp-file deletion block (L80-85), leaving orphaned `<uuid>.h5` files in the job directory.
  4. **Zero Deterministic Tool Hooks:** No `PreRemove`/`PostWrite` callbacks or policy hooks.

### Probe 8: License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **Verified Licenses:** Root `LICENSE.txt:1-29` and `pyproject.toml:16` confirm **`BSD-3-Clause`** (University of Michigan, 2016–2026). All vendored packages (`configobj` BSD-3-Clause, `deprecation` Apache-2.0) and all 4 runtime dependencies (`filelock`, `packaging`, `synced_collections`, `tqdm`) plus optional `h5py` are permissive, offline-installable, and cloud-free. Active commits (`4642203`, `2026-12-17`) and cross-platform CI (`ubuntu-26.04`, `macos-26`, `windows-2025`, Python 3.12–3.14).
- **Effort & Seam Assessment:** **`S` (Zero-Fork Composition Recommended).** `signac` is cleanest used unmodified as an installed Python package behind a thin harness/MCP adapter, requiring zero fork maintenance while preserving 100% on-disk compatibility with `glotzerlab/signac-dashboard` and `glotzerlab/row`.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Composing Directly (Recommended — Effort `S`, Zero Fork):**
  - Install `signac` + `h5py` unmodified and expose it to agents and Machine A/B tooling through a ~250-LOC **Signac Harness Adapter / MCP Server** enforcing six guardrails:
    1. **Query Sanitizer:** Recursively reject `"$where"` keys before calling `project.find_jobs()` (neutralizing `_search_indexer.py:166` `eval()`), and rewrite/guard `"$not"` over `doc.*` until upstream fixes `filterparse.py:219-230`.
    2. **Canonical Parameter Normalizer:** Canonicalize numeric types/precision (e.g., float rounding / consistent `float` vs `int` schema per control knob) before `project.open_job(sp)` so `{"T": 1}` and `{"T": 1.0}` never silently fork duplicate runs.
    3. **Safe Deletion Wrapper:** Never expose `job.remove()` / `job.clear()` / `signac rm` raw; route deletions through our harness's 5-root reference-aware GC + reversible soft-trash directory.
    4. **Single-Writer HPC Discipline:** Let Slurm array workers write only to their own `workspace/<id>/` (never `project.doc`, never `update_cache()`/`get_neighbors()` from parallel compute ranks); run `update_cache()` exclusively on Machine A (or behind a lock/unique-temp wrapper).
    5. **Optional Read-Through `doc.*` Cache on Machine A:** For sweeps exceeding `~2,000` jobs, build a disposable DuckDB/SQLite read-only index of `workspace/*/signac_{statepoint,job_document}.json` on Machine A so agent queries over `doc.*` observables stay sub-10ms while keeping `signac`'s plain-text JSON files as the single source of truth.
    6. **Companion Ecosystem Composition:** Pair directly with `glotzerlab/row` (Slurm submission over the same `workspace/`), `glotzerlab/signac-dashboard` (pluggable non-scalar physics run cards), and `silx-kit/h5web` (interactive viewing of `signac_data.h5`).

- **If Forking / Upstreaming Targeted Fixes (Effort `S`, Low Rebase Risk):**
  - Only **4 tiny files** need edits (`< 40 LOC` total; easy to submit as clean upstream PRs with near-zero rebase risk):
    1. `signac/filterparse.py:219-230` — add `elif key == "$not": yield from _root_keys(value)` inside `_root_keys()` to fix the silent wrong-result bug on negated `doc.*` queries.
    2. `signac/project.py:1463-1474` — replace fixed `fn_cache_tmp = fn_cache + "~"` with `tempfile.NamedTemporaryFile(dir=os.path.dirname(fn_cache), delete=False)` to eliminate the concurrent `update_cache()`/`get_neighbors()` HPC race.
    3. `signac/_search_indexer.py:163-166` — add an opt-out/default-safe flag disabling `$where` `eval()` for untrusted/agent queries.
    4. `signac/_dict_manager.py:75-85` — clean up `tmp_key` on `OSError` during `os.replace` so failed atomic swaps don't leak `<uuid>.h5` files (plus trivial f-string fixes at `signac/__main__.py:235, 238, 311, 661`).
  - *Do NOT fork `signac` to change `workspace/<md5>/` sharding or add an embedded SQLite DB:* doing so breaks on-disk compatibility with `signac-dashboard` and `row`, negating the main benefit of adopting `signac`.

- **Best Modules / Patterns to Steal (Even Without Adopting `signac` Whole):**
  1. **Content-Addressed Parameter Hashing (`signac/job.py:34-54`):** Sorted-JSON deterministic directory hashing (upgraded to SHA-256 + canonical float formatting + optional 2-char prefix sharding if we ever roll our own Lustre store).
  2. **Physics-Aware Schema-on-Read & `$near` Querying (`signac/schema.py:30-252`, `signac/_search_indexer.py:49-109, 168-189, 371-374`):** `_TypedSetDefaultDict` separating `int`/`float` during schema inference while unifying them on equality search, plus `$near` (`math.isclose`) tolerance matching.
  3. **Multi-Dimensional Parameter-Axis Neighbor Finder (`signac/_neighbor.py:17-328`):** `get_neighbor_list()` and `prepare_shadow_project()` for discovering 1D continuation/convergence neighbors across sweeps while projecting out RNG seeds or coupled parameters.
  4. **Tree-Colored Incremental Symlink Projection (`signac/linked_view.py:156-341`):** `_build_tree` / `_color_path` / `_find_dead_branches` for zero-copy human-browsable views with safe dead-link garbage collection.
  5. **Conflict-Safe Key-by-Key Document & Workspace Sync (`signac/sync.py:135-472, 669-871`):** `DocSync.ByKey`, `_FileModifyProxy` dry-run + `~` rollback backups, and schema-mismatch guards before merging remote run results.
