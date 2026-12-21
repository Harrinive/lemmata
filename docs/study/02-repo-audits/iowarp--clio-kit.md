# Repository Audit: `iowarp/clio-kit`

- **URL:** https://github.com/iowarp/clio-kit
- **Audited Commit:** `968b602` (`2026-12-08`)
- **Verified License:** `BSD-3-Clause` (root `LICENSE:1-29`, `pyproject.toml:11`, all 38 Python MCP server `pyproject.toml` manifests, and `mcp-servers/pdf/package.json:6` wrapping MIT `@modelcontextprotocol/server-pdf` v2.0.4; isolated vendored `noVNC` under `mcp-servers/avogadro/src/avogadro_mcp/novnc/LICENSE.txt:4-47` is `MPL-2.0` + BSD/MIT/OFL/CC-BY-SA assets; legacy `@license MIT` docstring headers remain in `mcp-servers/hdf5/src/hdf5_mcp/{server,resources,config}.py:9`)
- **Track:** `Tier-1` — `Track G: Hardened HPC / Slurm / SSH Runners & Physics Safety Runtimes`
- **Primary Stack:** Python 3.10+ (`FastMCP` v4 / MCP SDK v2, `click`, `pydantic` v2, `h5py`, `pyarrow`, `matplotlib`, `duckdb`, `uv` frozen lockfiles), Node.js (`@modelcontextprotocol/server-pdf`), HTML/JS MCP Apps (`ui://...`), OpenSSH ControlMaster (`paraview`), Spack recipes
- **Strategic Verdict:** `COMPOSE COMPONENT — USE DIRECTLY`
- **Customization Effort:** `S` (drop-in MCP composition via `clio-kit mcp-server` / `clio-kit plugin install`; `M` if patching `slurm` SSH/GPU flags, `hdf5` `complex128` + stateless reads, `parquet` row-group pushdown, and `arxiv` pre-2007 IDs)

---

## 1. Executive Verdict

`iowarp/clio-kit` (v2.14.0) is **not** a standalone workbench GUI, chat harness, or experiment tracker; it is a production-grade **meta-marketplace, content-addressed locked-runtime launcher (`clio-kit`), and monorepo of 39 independently pinned scientific/HPC MCP servers** (38 Python FastMCP 4 servers + 1 Node MCP Apps PDF viewer), 52 plugin bundles, 7 scientific skill packs, and 6 project-local AI-client installers (`claude-code`, `codex`, `opencode`, `cursor`, `antigravity`, `vscode`). Its standout engineering is rare in the MCP ecosystem: contract-locked compact user profiles (`SLURM_MCP_PROFILE=user`, `SPACK_MCP_PROFILE=user`, `JARVIS_MCP_PROFILE=user`), hardened non-shell bounded subprocess runners (`slurm`, `spack`), an OpenSSH `ControlMaster` + live `ui://paraview/view` 3D visualization bridge (`paraview`), a two-call approval-guarded remote execution protocol for `clio-relay` (`spack`), live-PID-locked virtual-environment GC (`env_cache.py`), atomic rollback plugin installs (`install_transaction.py`), and explicit anti-fabrication guardrails across HDF5, Slurm, Darshan, and report verification hooks.

Hard walls for physics auto-research keep it strictly a **composable tool layer** rather than a backbone: `slurm` is local-only and omits `--gpus`/`--gres`, `--nodes`, `--account`, `--qos`, and `--dependency`; `hdf5` crashes on `complex64`/`complex128` arrays (critical for quantum/EM/FFT data), holds a process-global `current_file` handle, and has a broken 2D slice bug in `hdf5_stream_data`; `parquet` loads entire columns into RAM before row-slicing; `plot` is CSV/Excel-only with no error bars or 2D field plots; `arxiv` mangles pre-2007 physics IDs (`quant-ph/...`, `cond-mat/...`); and `clio-relay` itself lives outside this repository. **Takeaway:** **Compose directly** as the scientific/HPC MCP server suite and project-local installer inside a physics harness, while **borrowing** `paraview_mcp/transport.py` (SSH ControlMaster), `slurm_mcp/agent_contract.py` + `utils.py`, `src/clio_kit/env_cache.py` + `environment_locks.py`, and `plugins/clio-agents/agents/scientific-evidence-reviewer.md`, and applying small targeted fixes (`M`) if using `hdf5`/`slurm`/`parquet`/`arxiv` in heavy physics sweeps.

---

## 2. Verified Architecture & Code Map

```text
iowarp/clio-kit/
├── src/clio_kit/                      # Core launcher & meta-marketplace CLI (44 modules, ~9.3k LOC)
│   ├── __init__.py                    # `clio-kit` Click CLI, content-hashed locked server execution
│   ├── runtimes.py                    # Frozen build/start specs for python (uv), node (npm ci), go
│   ├── client_install.py              # Project-local installers for 6 AI clients + SHA-256 pinning
│   ├── client_adapters.py             # Native agent/command/hook translation (claude-code/codex/opencode)
│   ├── client_agent.py                # Read-only `codex exec` runner for installed reviewer/planner agents
│   ├── hooks.py                       # Static structural hook validator (never executes submitted code)
│   ├── install_transaction.py         # Same-FS atomic staging + rollback with backup retention
│   ├── env_cache.py & environment_locks.py # Keep-newest-N env eviction + cross-platform PID advisory locks
│   ├── mcp_contracts.py & protocol_probe.py # Canonical stdio `tools/list` contracts & live MCP probing
│   └── federation.py                  # Federated third-party marketplace compiler (`federation.lock.json`)
├── mcp-servers/ (39 self-contained, independently locked MCP servers)
│   ├── hdf5/                          # Read-only h5py server: slices, axis profiles, resources, exports
│   ├── slurm/                         # Compact 5-tool user contract + legacy/admin Slurm CLI wrappers
│   ├── lmod/                          # Stateless Lmod inspection/collections via bash env-diff capture
│   ├── spack/                         # Read-only user contract, clio-relay remote planner, admin installer
│   ├── darshan/                       # Read-only `darshan-parser` I/O trace analyzer
│   ├── paraview/                      # Split front/node 3D viz over local/SSH + `ui://paraview/view` MCP App
│   ├── plot/                          # Headless Agg matplotlib/seaborn + inline <=800px PNG previews
│   ├── parquet/                       # PyArrow schema, AST filter, slice, grouped aggregation
│   ├── arxiv/                         # arXiv search, BibTeX export, PDF download
│   ├── jarvis/                        # HPC pipeline builder/runner + execution/dataset artifact models
│   ├── pdf/                           # Node wrapper around `@modelcontextprotocol/server-pdf` (`ui://pdf-viewer/mcp-app`)
│   └── [28 others: adios, ase, avogadro, fdmnes, graspa, node-hardware, pandas, spice, geo, slicer, ...]
├── plugins/ (52 bundles)              # Domain/server plugin bundles, `clio-agents`, `clio-dataset-report`
├── skills/ (7 skill packs)            # Domain workflow SKILL.md packs (hpc, scientific-io, performance, research, ...)
├── clio-agentic-search/               # Separate DuckDB + FastAPI + optional HNSW/sentence-transformers search pkg
├── evals/                             # Paired live-model Codex/Claude skill & planner evaluation harness
└── spack-repo/                        # Spack package recipes (`fdmnes`, `graspa`) and cluster configs
```

- **Backend / Launcher & Locked Runtimes:** `src/clio_kit/__init__.py:196-725` computes a content hash over each server's source + lockfile (`uv.lock` / `package-lock.json` / `go.sum`), materializes an isolated project copy, runs frozen dependency builds via `src/clio_kit/runtimes.py:34-60, 124-182` (`uv sync --frozen --no-dev --no-editable`, `npm ci --omit=dev`, `go build -mod=readonly`), and starts the server with `--no-sync` under a live PID lock (`src/clio_kit/environment_locks.py:20-44`).
- **Storage / Persistence:** No unified application DB. Persistent state is distributed across JSON manifests and caches: client lock receipts (`.clio-kit/sources/<pkg>.json`, `src/clio_kit/client_install.py:133-164`), ParaView scene manifests (`~/.clio/paraview/<ver>/scenes/<id>/manifest.json`, `mcp-servers/paraview/src/paraview_mcp/attach.py:3-11`), HDF5 optional metadata JSON caches (defaulting to in-memory only when `data_dir=None`, `mcp-servers/hdf5/src/hdf5_mcp/resources.py:205-228`), dataset-report SHA-256 manifests (`plugins/clio-dataset-report/skills/dataset-report/scripts/verify_report.py:107-120`), and a DuckDB search index (`clio-agentic-search/src/clio_agentic_search/storage/duckdb_store.py:33-143`).
- **Agent Runtime & Client Adaptation:** `src/clio_kit/client_install.py:27-34` writes project-local configs for `codex`, `opencode`, `cursor`, `antigravity`, `claude-code`, and `vscode`. `src/clio_kit/client_adapters.py:61-177` translates read-only agent specs (`Read`/`Glob`/`Grep`) into `.claude/agents/*.md`, `.codex/agents/*.toml` (`sandbox_mode="read-only"`, MCP servers explicitly disabled), and `opencode.json` subagent permissions. `src/clio_kit/client_agent.py:25-75` runs installed Codex agents non-interactively (`codex exec --sandbox read-only`, 600s timeout).
- **UI / Windowing (Embeddable MCP Apps Only):** No standalone workbench UI; 7 servers publish interactive `ui://` MCP Apps rendered by host clients: `paraview` (`ui://paraview/view`, `mcp-servers/paraview/src/paraview_mcp/server.py:35-76`), `pdf` (`ui://pdf-viewer/mcp-app`, `mcp-servers/pdf/bundle/server.js:1-20`), `avogadro` (`ui://avogadro/view`), `spice` (`ui://ltspice-mcp/plot`), `geo` (`ui://geo/globe`), `grids` (`ui://grids/editor`), and `slicer` (`ui://slicer/layers`).
- **Remote / HPC Execution:** Every Python MCP server accepts `--transport http --host --port`. `paraview` implements full OpenSSH `ControlMaster` + dynamic `-O forward` + `ProxyJump` + `pvserver` reconnection (`mcp-servers/paraview/src/paraview_mcp/transport.py:276-600`, `attach.py:48-250`). `spack` implements a two-call `clio-relay` planner/parser (`mcp-servers/spack/src/spack_mcp/site.py:63-156`). `slurm`, `lmod`, `darshan`, `hdf5`, and `parquet` execute strictly locally.
- **Plugin & Hook Seams:** `src/clio_kit/hooks.py:15-198` statically validates Claude/Codex/OpenCode hooks (`PostToolUse`, `SessionStart`, etc.) without executing code; `plugins/clio-dataset-report/hooks/hooks.json:1-12` + `codex_report.py:1-56` wire deterministic numerical verification onto `Write|Edit`.

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score | Code-Cited Justification |
| :--- | :---: | :--- |
| **#1 Model / Platform Agnostic** | **4** | Standard MCP stdio/HTTP across 39 servers + project-local config installers for 6 clients (`codex`, `opencode`, `cursor`, `antigravity`, `claude-code`, `vscode`) (`src/clio_kit/client_install.py:27-34`), explicit agent/hook adapters (`src/clio_kit/client_adapters.py:43-177`), and MCP protocol-version fallback (`mcp-servers/hdf5/src/hdf5_mcp/server.py:81-94`); held below 5 because `run-agent` supports only `codex` (`src/clio_kit/client_agent.py:27`) and slash-commands only `claude-code` (`client_adapters.py:129-132`). |
| **#2 Sim / Experiment Tracker** | **2** | Provides strong single-job Slurm status/accounting/tail tracking (`mcp-servers/slurm/src/slurm_mcp/agent_contract.py:536-619`), JARVIS pipeline execution/dataset records (`mcp-servers/jarvis/src/jarvis_mcp/models/execution.py`, `datasets.py`), and ParaView live `watch_steps` (`mcp-servers/paraview/src/paraview_mcp/server.py:88-109`), but has no cross-run experiment DAG, sweep ledger, or run-card comparison system. |
| **#3 Subagent Tracker & Lifecycle** | **1** | Ships 2 high-quality read-only subagent specs (`plugins/clio-agents/agents/scientific-{evidence-reviewer,workflow-planner}.md`), translates `mode: "subagent"` (`src/clio_kit/client_adapters.py:114`), and wraps single-shot `codex exec` (`src/clio_kit/client_agent.py:25-75`); delegates all multi-agent orchestration, worktrees, and cascade cleanup to the host client. |
| **#4 Side-Chat Tree & Prompt Cache** | **N/A** | Out of scope: headless CLI launcher and MCP server suite with zero chat UI, conversation persistence, or LLM prompt-prefix construction. |
| **#5 Explorer & Scientific Media** | **4** | Broad binary/scientific viewing via `hdf5`, `parquet`, `adios`, `darshan`, inline <=800px PNG previews in `plot` (`mcp-servers/plot/src/plot_mcp/server.py:138-157`), and 7 interactive `ui://` MCP Apps (`paraview`, `pdf`, `spice`, `avogadro`, `geo`, `grids`, `slicer`); docked from 5 by `hdf5` `complex128`/2D-stream bugs, `parquet` full-column loads, CSV-only `plot`, and no unified file explorer. |
| **#6 Knowledge Graph & Literature** | **2** | Ships `arxiv` search/BibTeX/PDF (`mcp-servers/arxiv/src/arxiv_mcp/server.py:44-268`), `pdf`, `scientific-catalog`, and `clio-agentic-search` (DuckDB + lexical/HNSW search + in-memory `InMemoryNeo4jClient` stub at `clio-agentic-search/src/clio_agentic_search/connectors/graph_store/connector.py:48-69`); no persistent git-diffable research knowledge graph or claim/evidence DAG. |
| **#7 Workspace Hygiene, Hooks & GC** | **3** | Reference-grade runtime-cache GC with live-PID cross-platform advisory locks (`src/clio_kit/env_cache.py:1-180`, `environment_locks.py:20-194`), atomic rollback installs (`src/clio_kit/install_transaction.py:20-103`), and deterministic `PostToolUse` SHA-256/tolerance verification (`plugins/clio-dataset-report/skills/dataset-report/scripts/verify_report.py:22-82`); lacks workspace-level research artifact organization or soft-trash GC for user data/plots. |
| **#8 Physics & Comp-Sci Readiness** | **4** | Deep 39-server scientific stack (`hdf5`, `adios`, `slurm`, `lmod`, `spack`, `darshan`, `paraview`, `jarvis`, `node-hardware`, `ase`, `fdmnes`, `spice`, `avogadro`) with rare anti-hallucination semantics (`hdf5_mcp/statistics.py:73-96`, `slurm_mcp/implementation/job_status.py:55-65`, `darshan_mcp/server.py:213-216`, `scientific-evidence-reviewer.md`); held below 5 by `complex128` crash in `hdf5`, missing GPU/MPI flags in `slurm_submit`, CSV-only `plot`, and pre-2007 `arxiv` ID bug. |
| **A1 Workbench UI/UX** | **N/A** | Out of scope as a headless CLI/MCP toolkit (no standalone IDE/windowing/pane manager); provides 7 embeddable `ui://` MCP App views with structured host state sync (`mcp-servers/paraview/src/paraview_mcp/server.py:35-76`). |
| **A2 Remote Control & HPC Exec** | **3** | Strong `paraview` SSH `ControlMaster` + `ProxyJump` + dynamic `-O forward` + `pvserver` rejoin (`mcp-servers/paraview/src/paraview_mcp/transport.py:276-600`) and `spack` two-call `clio-relay` protocol (`mcp-servers/spack/src/spack_mcp/site.py:63-156`), plus `--transport http` across servers; however `slurm`/`lmod`/`hdf5`/`darshan` are local-only, `clio-relay` is external, and `BatchMode=yes` + private `ControlPath` blocks MFA/existing-ControlMaster reuse (`transport.py:316, 327`). |
| **A3 Forkability & Modularity** | **5** | All 39 MCP servers are zero-coupling, independently lockfile-pinned packages under `mcp-servers/<name>/` with isolated tests; core `src/clio_kit/` is cleanly modularized (44 small files) with file-size ratchets (`scripts/check_file_size.py`) and explicit compatibility re-exports (`mcp-servers/jarvis/src/jarvis_mcp/server.py:150-161`). |
| **A4 Extension Surface** | **5** | Multi-runtime launcher (`python`/`node`/`go`, `src/clio_kit/runtimes.py:34-60`), federated marketplaces (`src/clio_kit/federation.py:30-100`), SHA-256-pinned external plugins (`src/clio_kit/client_install.py:133-164`), 6 client installers, validated hook adapters (`src/clio_kit/hooks.py`), locked stdio tool contracts (`src/clio_kit/mcp_contracts.py`), MCP Apps `ui://`, and `TasksExtension`. |
| **A5 License & Packaging** | **5** | Clean permissive `BSD-3-Clause` across root and all 39 servers (only isolated vendored `noVNC` in `avogadro` is `MPL-2.0`); PyPI wheel via `hatchling`, frozen-lockfile builds (`uv sync --frozen`, `npm ci`, `go build -mod=readonly`), and Spack cluster recipes (`spack-repo/`). |
| **A6 Safety Invariants** | **4** | Strong double-confirmed `slurm_cancel` (`agent_contract.py:728-750`), bounded non-shell subprocesses (`slurm` + `spack`), `S_ISREG` bounded descriptor reads, `user`/`admin` profile separation hiding login-node builds and legacy `salloc`, static no-exec plugin/hook validation, and `verify_report.py`; docked from 5 by unrestricted read/write filesystem paths in `hdf5`/`plot`/`parquet`/`arxiv`, unbounded subprocess capture in `darshan`, and unguarded `lmod` pattern args. |

---

## 4. Source-Code Probe Findings

### A. Priority Scientific MCP Servers (Deep Source Audit)

1. **`hdf5` (`mcp-servers/hdf5/src/hdf5_mcp/`) — Strong core primitives, four concrete physics/concurrency bugs:**
   - **Strengths:** Strictly read-only (`server.py:275-278` rejects `mode != "r"`); zero-eval NumPy slice parser supporting negative indices, steps, and single ellipsis (`slice_spec.py:39-57`); bounded inline previews (`MAX_VALUES = 1000` with explicit truncation message, `exports.py:13, 30-39`); strict-JSON `NaN`/`Inf -> null` sanitization (`exports.py:16-27`); out-of-core 64 MiB blocked per-axis profiles up to 4 GiB / 1000 indices (`statistics.py:135-188`); and explicit refusal to emit cross-dataset totals/bounds when >500 MiB sampling is active (`statistics.py:73-96`).
   - **Bug 1 — `complex64`/`complex128` crash:** `statistics.py:34-48` guards on `np.issubdtype(data.dtype, np.number)` (which is `True` for complex arrays!) and then calls `float(np.mean(data))`, raising `TypeError` on wavefunctions, density matrices, or FFTs; similarly `exports.py:20` only checks `array.dtype.kind == "f"`, causing `json.dumps` to crash on complex arrays in `export_dataset`.
   - **Bug 2 — Broken 2D+ `hdf5_stream_data` (`server.py:1075-1105`):** Computes `total_elements = dataset.size` and `start_idx = chunk_idx * chunk_size`, then runs identical branches `if len(dataset.shape) == 1: chunk_data = dataset[start_idx:end_idx] else: chunk_data = dataset[start_idx:end_idx]`. On any N-D array where `shape[0] < chunk_size`, chunk 0 reads the entire array and subsequent chunks read empty slices reporting `mean=0, min=0, max=0`.
   - **Bug 3 — Dead bottleneck check (`server.py:1648`):** `if size_mb > 50 and not hasattr(dataset, "compression"):` is always `False` because `h5py.Dataset` always has `.compression` (value `None` when uncompressed). Note `mcp-servers/hdf5/pyproject.toml:60-64` explicitly omits `server.py` from coverage.
   - **Bug 4 — Stateful global handle & unrestricted paths:** Process-global `current_file` (`server.py:114`) breaks concurrent HTTP clients; `open_file(path)` (`server.py:263`) and `export_dataset(output_path=...)` (`server.py:1956-1966`) enforce no root confinement or overwrite protection; resource annotations still carry `"title": "PLACEHOLDER"` (`server.py:2063, 2098, 2148`).

2. **`slurm` (`mcp-servers/slurm/src/slurm_mcp/`) — Reference-grade local hardening, local-only & missing GPU/MPI flags:**
   - **Strengths:** Default `SLURM_MCP_PROFILE=user` exposes a 5-tool locked contract (`slurm_submit`, `slurm_list`, `slurm_describe`, `slurm_cluster`, `slurm_cancel`) with `ConfigDict(extra="forbid", frozen=True)` models (`server.py:720-783`, `agent_contract.py:113-295`). `slurm_cancel` rejects calls unless `confirm_job_id == job_id` (`agent_contract.py:728-750`). `run_slurm_command` (`implementation/utils.py:142-227`) uses `Popen` without a shell, `stdin=DEVNULL`, concurrent 2-thread pipe draining with hard byte caps (2 MiB stdout / 64 KiB stderr), and 30s kill timeout. `read_regular_job_script` (`utils.py:49-82`) uses `os.open` + `os.fstat(S_ISREG)` + 8 MiB limit. `get_job_output` (`job_output.py:82-99`) seeks from EOF (`max_chars * 4`) to avoid OOMing on multi-GB logs. `get_job_status` (`job_status.py:55-65`) falls back to `scontrol` -> `sacct` and never fabricates `COMPLETED` for disappeared jobs. `SLURM_FIELD_SEPARATOR = "\x1f"` (`utils.py:18, 249-259`) avoids comma collisions in nodelists/GRES.
   - **Hard Walls & Bugs:** Strictly local `sbatch`/`squeue`/`scontrol`/`sacct`/`scancel` (`utils.py:32-34`) — zero SSH transport or artifact staging. `slurm_submit` (`server.py:104-112`, `job_submission.py:67-80`) lacks `--gpus`/`--gres`, `--nodes`, `--ntasks-per-node`, `--account`, `--qos`, `--constraint`, and `--dependency`, and writes CWD-relative `#SBATCH --output=logs/slurm_output/slurm_%j.out` (`utils.py:44-46`). In legacy/admin `node_allocation.py:146-182`, `_parse_salloc_output` parses `result.stdout` even though Slurm's `salloc: Granted job allocation` prints to **stderr**, and `_get_recent_allocation_id()` (`node_allocation.py:493-533`) races by matching any running job named `"mcp_allocation"` for `$USER`.

3. **`paraview` (`mcp-servers/paraview/src/paraview_mcp/`) — Gold-standard remote SSH + live MCP Apps visualization:**
   - Plain-Python front lazily attaches to a remote `pvpython` node half locally or over OpenSSH `ControlMaster` (`transport.py:276-600`). Uses a `0700` temp dir with relative `ControlPath=cm` to beat the 104-byte Unix socket path limit (`transport.py:293-295, 325-327`), queries `ssh -G` to honor `~/.ssh/config` `ProxyJump` (`transport.py:340-354`), dynamically adds/cancels `-O forward` loopback tunnels (`transport.py:455-505`), falls back to dedicated `ssh -N -L` on Windows, kills process groups via `os.killpg` on cancel or stall (`transport.py:55-167`), persists scene manifests (`attach.py:11`), auto-relaunches crashed node halves keeping tokens/ports (`attach.py:48-250`), rejoins dropped `pvserver` links (`server.py:198-205`), and exposes `ui://paraview/view` with `TasksExtension` (`watch_steps`) for live growing simulations (`server.py:35-109`).
   - **MFA Caveat:** `BatchMode=yes` (`transport.py:316`) + private `ControlPath` (`transport.py:327`) explicitly rejects interactive password/OTP/Duo MFA (`transport.py:234-241`) and cannot reuse a user's pre-authenticated `~/.ssh/config` ControlMaster socket.

4. **`spack` (`mcp-servers/spack/src/spack_mcp/`) — Exemplary HPC safety & remote relay design:**
   - Default `user` profile exposes read-only `spack_find`, `spack_locate`, `spack_search`, `spack_info`, and `spack_site_query`, hiding `spack_install` and `spack_environment` under `admin` so agents cannot compile software on shared HPC login nodes (`server.py:64-72, 174-176`). Refuses to expose a fake stateful `spack load`, emitting exact `load_spec` tokens for `jarvis_run.input.spack_specs` (`server.py:55-60`). `site.py:63-327` implements a two-call `clio-relay` protocol returning guarded `env SPACK_DISABLE_LOCAL_CONFIG=1 <spack> find|info|spec` calls, surfacing `needs_approval`/`declined`/`policy_refused`, and rejecting `relay_result` whose `argv` mismatches the planned command (`site.py:310-312`). `provisioning.py:86-287` distinguishes `recipe_not_found` vs `availability_unknown` (unreadable repo), streams full logs to disk via a locking sink, bounds inline tails to 8 KB, and verifies post-install prefix uniqueness.

5. **`lmod` (`mcp-servers/lmod/src/lmod_mcp/`) — Honest stateless design, minor flag-injection gap:**
   - Explicitly omits `module load` (`server.py:32-36`), runs `bash --noprofile --norc` stripping `BASH_ENV` and `LMOD_QUIET`, captures environment diffs via a `\0CLIO_LMOD_ENVIRONMENT\0` marker + `env -0` (`module_runtime.py:11-102`), and strictly regex-validates collection names in `save`/`restore` (`lmod_handler.py:12, 267-284`). However, `module_avail`, `module_show`, and `module_spider` pass user strings directly into `args` without rejecting leading `-` option flags (`lmod_handler.py:109, 145, 231`).

6. **`darshan` (`mcp-servers/darshan/src/darshan_mcp/`) — Clean read-only I/O profiler, unbounded subprocess:**
   - Shells out via `create_subprocess_exec(["darshan-parser", ...])` (`--json` falling back to `--base` native/legacy text parsers, `darshan_parser.py:27-93`). Explicitly refuses to hallucinate binned temporal I/O charts from summary logs lacking DXT traces (`server.py:213-216`). Unlike `slurm`, lacks subprocess timeout and stdout/stderr byte caps (`darshan_parser.py:44-47`).

7. **`parquet` (`mcp-servers/parquet/src/parquet_mcp/`) — Safe AST filtering, OOM risk on large files:**
   - Pure PyArrow (`pyarrow.parquet`/`pyarrow.compute`), strict recursive boolean AST filter builder (`and`/`or`/`not` + typed ops, zero `eval`, `parquet_handler.py:63-121`), `MAX_GROUPS = 1000` grouped aggregations (`parquet_handler.py:132, 173-204`), and 16 KB response cap with `suggested_safe_rows` feedback (`parquet_handler.py:486-523`).
   - **Performance bug:** `_estimate_slice_size` (`parquet_handler.py:280-345`) is dead code; both `read_slice` (`parquet_handler.py:472-474`) and `get_column_preview` (`parquet_handler.py:632-638`) call `pq.read_table(file_path, columns=...)`, loading **all row groups** into memory before `.slice(...)`. Also `json.dumps(data)` (`parquet_handler.py:487`) emits non-standard `NaN`/`Infinity` and crashes on Arrow `datetime`/`Decimal`/`bytes` columns.

8. **`plot` (`mcp-servers/plot/src/plot_mcp/`) — Great MCP inline-preview pattern, too basic for physics:**
   - Forces headless `matplotlib.use("Agg")` (`plot_capabilities.py:20`), bounds leading CSV/Excel reads in `plot_timeseries` (`load_leading_rows`, `plot_capabilities.py:81-107`), and returns typed `output_schema` JSON **plus** a Pillow-downscaled <=800px PNG `ImageContent` preview alongside the full 300-DPI file on disk (`server.py:138-157`, `plot_capabilities.py:35-56`).
   - **Physics limits:** Only reads `.csv`/`.xlsx`/`.xls` (`plot_capabilities.py:59-75`), offers only 6 basic plots (`heatmap` is hardcoded to `numeric_df.corr()`, `plot_capabilities.py:422`), lacks error bars, log scales, 2D field plots, subplots, or HDF5/NPZ/Parquet input, uses non-thread-safe `plt.figure()`, and overwrites arbitrary `output_path` locations (`plot_capabilities.py:119-127`).

9. **`arxiv` (`mcp-servers/arxiv/src/arxiv_mcp/`) — Pre-2007 physics ID bug & missing rate delay:**
   - Provides 13 tools across search, details, BibTeX export, and PDF download (`server.py:44-268`).
   - **Bug (`download_paper.py:30-35, 105-110`):** `clean_id = arxiv_id.split("/")[-1]` strips the archive prefix from pre-2007 physics IDs (e.g., `quant-ph/0501001` -> `0501001` -> `https://arxiv.org/pdf/0501001.pdf` -> HTTP 404). `download_multiple_pdfs` (`download_paper.py:145-197`) claims rate limiting but only applies `asyncio.Semaphore(max_concurrent=3)` with zero inter-request delay, and there is no LaTeX `/e-print/` source fetcher.

### B. Cross-Cutting Harness & Platform Probes

- **Data Model & Knowledge Graph (`clio-agentic-search/`, `jarvis`):** `clio-agentic-search/src/clio_agentic_search/storage/duckdb_store.py:61-142` stores documents, chunks, embeddings, metadata, and lexical postings in DuckDB (explicitly dropping legacy `scientific_measurements`/`scientific_formulas` tables at lines 124–125); `connectors/graph_store/connector.py:48-69` implements only an `InMemoryNeo4jClient` stub. No git-diffable research graph or experiment lineage DAG exists.
- **Chat Tree & Prompt Builder:** Absent (`N/A`); `evals/codex_eval.py:1-120` only runs isolated paired skill/baseline Codex evaluations against fixture workspaces.
- **Agent Protocol & Subagents:** `client_install.py:27-34` and `client_adapters.py:43-194` cleanly adapt 6 agent clients without mutating global profiles, while enforcing read-only sandboxes and disabling MCP tools for reviewer/planner subagents (`client_adapters.py:92-106`, `client_agent.py:47-65`). No multi-subagent worktree manager or cascade PGID tracker exists.
- **Workspace Hygiene, Hooks & Safe Deletion:** `env_cache.py` + `environment_locks.py` solve unbounded MCP virtualenv accumulation via keep-newest-N eviction guarded by cross-platform advisory file locks (`fcntl.flock`/`msvcrt.locking`) so live server processes are never evicted. `install_transaction.py:20-103` stages all multi-file plugin updates on the same filesystem and rolls back atomically on error. `plugins/clio-dataset-report/skills/dataset-report/scripts/verify_report.py:22-120` demonstrates a clean deterministic `PostToolUse` numerical verification gate (SHA-256 source immutability, `rel_tol=1e-9`, finite check, PNG header check, exclusive-create `"x"` manifest).

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Do NOT Fork the Monorepo — Compose Directly & Extend via Seams

- **Zero-fork composition seams:**
  1. **Direct MCP invocation:** Run `clio-kit mcp-server <name>` (or `uvx clio-kit mcp-server <name>`) for immediately usable servers (`paraview`, `spack`, `lmod`, `darshan`, `pdf`, `adios`, `node-hardware`, `slurm` on-cluster, `hdf5` for real-valued files), or expose them over Streamable HTTP (`--transport http --host 127.0.0.1 --port ...`) through an SSH tunnel.
  2. **Project-local multi-client installation:** Use `clio-kit plugin install <bundle> --client <claude-code|codex|opencode|cursor|antigravity|vscode>` to wire MCPs, skills, read-only review agents, and PostToolUse hooks into any project without touching global user configs.
  3. **Local/federated plugin extension:** Add custom physics MCP servers (e.g., `scqubits`, QuTiP, Lean, or an SSH+GPU Slurm server) as local plugins discovered by `src/clio_kit/local_plugins.py` or a federated marketplace (`src/clio_kit/federation.py`) using `clio-server.toml` + `uv.lock`, inheriting frozen runtime builds and `env_cache.py` GC for free.
  4. **Relay seam:** Pair `spack_site_query` (and future remote Slurm/HDF5 tools) with a companion SSH/MFA relay server matching `RelayExecArguments` / `structuredContent` in `mcp-servers/spack/src/spack_mcp/site.py:102-118, 277-326`.

### Targeted Files to Patch if Forking Selected Servers (`M`, Low Rebase Risk)

Because each server in `mcp-servers/<name>/` is completely isolated, you can fork or vendor individual servers with minimal upstream rebase risk (no shared internal library coupling):

- **`mcp-servers/hdf5/src/hdf5_mcp/`:**
  - `statistics.py:34-48` & `exports.py:16-27`: add `complex64`/`complex128` handling (magnitude/phase/real/imag stats and `{"re", "im"}` JSON serialization).
  - `server.py:114, 263, 1075-1105, 1648, 1956`: accept explicit `file_path` per tool call (removing mutable global `current_file`), fix N-D slicing in `hdf5_stream_data`, fix `dataset.compression is None` in `identify_io_bottlenecks`, and enforce workspace root confinement on reads/exports.
- **`mcp-servers/slurm/src/slurm_mcp/`:**
  - `agent_contract.py:382-452` & `implementation/job_submission.py:23-91`: add `--gpus`/`--gres`, `--nodes`, `--ntasks-per-node`, `--account`, `--qos`, `--constraint`, `--dependency`, and configurable absolute log directory; inject an optional SSH transport (reusing `paraview_mcp/transport.py` with optional user `ControlPath` reuse for MFA).
- **`mcp-servers/parquet/src/parquet_mcp/capabilities/parquet_handler.py:472-474, 632-638`:** Replace full-table `pq.read_table(...)` with row-group-selective `pq_file.read_row_groups(...)` using the already-written overlap logic in `_estimate_slice_size`, and handle `NaN`/temporal Arrow types in JSON output.
- **`mcp-servers/arxiv/src/arxiv_mcp/capabilities/download_paper.py:30-35, 172-183`:** Preserve `<archive>/<number>` in pre-2007 IDs (strip only `https://arxiv.org/(abs|pdf)/` and `.pdf`), add real 3s arXiv rate-limit pacing, and add `/e-print/` LaTeX source download.

### Best Standalone Modules & Patterns Worth Borrowing

1. **`mcp-servers/paraview/src/paraview_mcp/transport.py` (`SshTransport`, `Watch`, `watched`, `classify_ssh_failure`)** — Drop-in OpenSSH ControlMaster + `ProxyJump` + dynamic `-O forward` + stall-watchdog + process-group killer (`os.killpg`).
2. **`mcp-servers/slurm/src/slurm_mcp/agent_contract.py` & `implementation/utils.py`** — Compact user-vs-admin MCP profile split, double-ID-confirmed destructive actions, unit-separator CLI parsing, `S_ISREG` bounded descriptor reads, and concurrent bounded-pipe subprocess execution.
3. **`mcp-servers/spack/src/spack_mcp/site.py` & `provisioning.py`** — Two-call human-approval relay pattern with returned-`argv` verification and full-log-on-disk / bounded-tail-inline build execution.
4. **`src/clio_kit/env_cache.py`, `environment_locks.py`, `install_transaction.py`** — Live-PID advisory-locked cache GC and same-filesystem atomic rollback installer.
5. **`mcp-servers/hdf5/src/hdf5_mcp/slice_spec.py` & `statistics.py`** — Zero-eval NumPy slice parser, 64 MiB out-of-core axis profiler, and honest sampling disclaimers.
6. **`mcp-servers/plot/src/plot_mcp/server.py` (`_plot_tool_result`) & `plot_capabilities.py` (`build_preview_png`)** — Full-res artifact on disk + <=800px inline `ImageContent` preview + typed JSON `output_schema`.
7. **`plugins/clio-agents/agents/scientific-evidence-reviewer.md` & `plugins/clio-dataset-report/skills/dataset-report/scripts/verify_report.py`** — Read-only scientific verification agent prompt and deterministic `PostToolUse` SHA-256/tolerance checking hook.
