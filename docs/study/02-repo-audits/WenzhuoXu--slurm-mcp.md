# Repo Audit: `WenzhuoXu/slurm-mcp`

- **URL:** https://github.com/WenzhuoXu/slurm-mcp
- **Audited Commit:** `13270d0` (`2026-12-18`) · **Verified License:** `None (All Rights Reserved — no LICENSE file, no pyproject.toml license field, no SPDX headers)`
- **Track / Tier:** `Tier-1` — `Track G: Hardened HPC / Slurm / SSH Runners & Physics Safety Runtimes`
- **Primary Stack:** Python 3.11+, `mcp>=2.1,<3` (with 1.x `FastMCP` shim), `asyncssh>=2.24`, SQLite (WAL), `pydantic>=2.12`, `keyring>=25`, `psutil>=5.9`, POSIX Bash helpers
- **Strategic Verdict:** `COMPOSE COMPONENT — USE DIRECTLY` *(for local/personal MCP composition; **blocked for redistribution/vendoring until an OSI license is added upstream**, and requires `S`-effort patches for 5 localized wiring bugs)*
- **Customization Effort:** `S`

---

## 1. Executive Verdict

`WenzhuoXu/slurm-mcp` is an unusually well-engineered, **18,977-LOC** Python + POSIX-Bash MCP server exposing **20 structured stdio tools** that unify multi-cluster SLURM scheduling (`scheduler="slurm"`) and unscheduled bare-GPU SSH machines (`scheduler="none"`) behind one durable SQLite ledger, fenced background monitor, deliver-then-ack event log, and selective glob result collector. It genuinely nails hardened `A → B` HPC execution: single-exec partition/QOS/TRES/quota auto-discovery (including `du`-backed per-user home quotas and SLURM 22.05–26.05 quirks), custom `ProxyTunnel` stdout/stderr isolation for Google Cloud IAP / jump hosts, etiquette-based bare-GPU arbitration (`nvidia-smi` + `ps` + `CUDA_VISIBLE_DEVICES=""` for CPU jobs + wall-clock watchdog), disconnect-surviving file-queue interactive node allocations (`alloc-agent.sh`), and token-locked idempotent submission (`submit.sh`/`host-launch.sh`).

For a theoretical/computational physics harness, it hits two hard walls and five localized implementation gaps: (1) **legally unlicensed (`All Rights Reserved`)** — no `LICENSE` file or `pyproject.toml` license field exists, blocking vendoring/forking/redistribution until licensed; (2) **stdio-only MCP transport** with no HTTP/SSE daemon mode or interactive 2FA/ControlMaster support, and zero physics-level metric/convergence/regime semantics; and (3) five verified code-level bugs from an incomplete Phase 2→3 transition (`job.inputs` auto-staging unimplemented, `rebalance(dry_run=False)` moves unimplemented, duplicate `"transfers"` vs `"transfer"` component registration breaking transfer cancellation, UTF-8 text `cat` fallback corrupting binary files when SFTP is absent, and `by_partition`/`wait_history_all`/`target_stats` wiring mismatches in placement). **Takeaway:** Compose it directly as an external Track G MCP server for personal HPC runs (or request an MIT/Apache-2.0 license + apply the `S` patch set), and borrow its architectural patterns (`wrap.sh`/`alloc-agent.sh`, `ProxyTunnel`, bare-GPU arbitration, fenced SQLite ledger + deliver-then-ack `EventBus`) into our own permissive runtime if upstream stays unlicensed.

---

## 2. Verified Architecture & Code Map

```text
src/slurm_mcp/                        (18,977 LOC total across 47 files)
├── _mcp.py                (60 LOC)   Single MCP SDK v2 (MCPServer) / v1 (FastMCP) compatibility shim
├── server.py             (198 LOC)   stdio MCP entrypoint, ServiceProxy, app_lifespan, component wiring
├── cli.py                (437 LOC)   CLI: cluster/host/auth/test/exec/monitor/serve (missing hostkeys/helpers)
├── config.py             (289 LOC)   ClusterProfile (~/.slurm-mcp/config.json), scheduler=slurm|none, proxy, quotas
├── credentials.py         (54 LOC)   OS keyring + headless SLURM_MCP_PASSWORD_<CLUSTER> env override
├── errors.py             (130 LOC)   41-code E_* catalogue -> ToolError ("E_CODE: msg — fix: ...")
├── clock.py              (174 LOC)   ClusterClock: remote epoch extrapolation via time.monotonic() + sleep jump detect
├── textio.py             (114 LOC)   Windows/POSIX normalization (BOM/CRLF/NUL refusal, NTFS-safe renames, \\?\ paths)
├── models.py             (908 LOC)   Strict Pydantic v2 inputs (extra="forbid") & Result envelopes (summary/unread/next)
├── store.py              (859 LOC)   SQLite WAL ledger (15 tables, jobs_current view, PRAGMA user_version, fenced lease)
├── events.py             (392 LOC)   Durable EventBus: deliver-then-ack cursors, long-poll asyncio.Condition
├── notify.py             (231 LOC)   Coalesced Windows toasts, JSON webhooks, SLURM --mail-type, quiet hours
├── transport.py          (878 LOC)   Multiplexed asyncssh, ProxyTunnel, per-pool HostKeyStore, auth_failed latch
├── service.py          (1,062 LOC)   ClusterRegistry (lazy SlurmClient/HostClient) + Service facade
├── render.py           (1,095 LOC)   #SBATCH directive parser/stripper + job.sbatch / run.sh / watchdog renderer
├── placer.py             (732 LOC)   Candidate enumeration, feasibility, self-preempt guard, SU cost, risk, ranking
├── submitter.py        (1,209 LOC)   Async SubmitTask pipeline (steps 1–8), dependency resolver, fallback attempts
├── monitor.py          (2,089 LOC)   Pure apply_observation/observe_host + supervised per-cluster tick loops
├── transfer.py           (713 LOC)   TransferManager: incremental tar/SFTP upload, download, collect_results
├── alloc.py              (258 LOC)   AllocManager: file-queue interactive node commands (aN.cM) + idle release
├── slurm/
│   ├── commands.py       (433 LOC)   Framed ::SECTION/::RC/::END shell builders (8 KB split, 100-id sacct chunks)
│   ├── parse.py        (1,590 LOC)   Pure parsers for SLURM 22.05–26.05, TRES/GRES, du quota_limits, sbatch errors
│   ├── states.py         (232 LOC)   JobState/AttemptState/TransferState/CmdState + legal transition matrix
│   ├── discovery.py      (361 LOC)   24 h caps cache, per-partition assoc_for, effective_limits, charge_for, DTN probe
│   └── client.py         (804 LOC)   SlurmClient: login/transfer SFTP-exec routing, atomic writes, tick/snapshot
├── host/
│   ├── gpus.py           (229 LOC)   Pure GPU occupancy, etiquette caps (gpus_exclude, max_gpus), claim ledger
│   ├── commands.py       (248 LOC)   No-scheduler probes (nvidia-smi under timeout 10, /proc, ps, kill -0, PGID kill)
│   ├── parse.py          (402 LOC)   Pure parsers for GPU/process CSV join, /proc/meminfo, host-launch output
│   ├── client.py         (240 LOC)   HostClient(SlurmClient): overrides scheduler ops, refuses queue ops w/ E_NO_SCHEDULER
│   └── runner.py         (393 LOC)   HostRunner: fresh 5 s GPU selection, CUDA_VISIBLE_DEVICES pinning, host-launch
├── helpers/
│   ├── __init__.py        (51 LOC)   Content-addressed SHA-256[:8] helper bundle loader
│   ├── wrap.sh            (83 LOC)   setsid PGID wrapper, heartbeat, USR1/TERM/cancel classification, auto-requeue
│   ├── submit.sh          (31 LOC)   mkdir-locked, token-verified idempotent sbatch wrapper
│   ├── host-launch.sh     (47 LOC)   mkdir-locked, token-verified detached setsid/nohup launcher
│   └── alloc-agent.sh     (54 LOC)   1 Hz file-queue compute-node runner (NNN.sh / NNN.bg.sh / .kill / release / idle)
└── tools/                (1,769 LOC) 20 MCP tools across 8 groups: clusters, files, config, jobs, events, transfers, placement, alloc
tests/                                37 pytest files + in-process fakeslurm (4,553 LOC) & fakehost SSH servers + real fixtures (TRACE, Bridges-2, Orchard, DRC)
```

- **Core Runtime & Transport:** `src/slurm_mcp/server.py:115-191` (`app_lifespan`, `build_server`, stdio-only `run(transport="stdio")`), `src/slurm_mcp/service.py:66-131` (`ClusterRegistry`), `src/slurm_mcp/transport.py:326-445,532-865` (`ProxyTunnel`, `SSHTransport`).
- **Storage / DB Schema:** `src/slurm_mcp/store.py:38-115` (`SCHEMA_V1`, 15 tables + `jobs_current` view, `PRAGMA user_version` ladder), `src/slurm_mcp/store.py:226-276` (WAL + `PRAGMA quick_check` + corrupt-DB backup), `src/slurm_mcp/store.py:325-353` (fenced lease transactions).
- **Agent Protocol Adapter:** `src/slurm_mcp/_mcp.py:8-44` (MCP SDK 2.x/1.x shim + `ToolAnnotations`), `src/slurm_mcp/tools/__init__.py:22-59` (dynamic group registration, `anthropic/maxResultSizeChars`), `src/slurm_mcp/events.py:201-335` (deliver-then-ack long-poll).
- **UI / Windowing:** None (headless CLI + MCP stdio server; `docs/figures/*.py` generates static README SVGs only).
- **Remote / HPC Compute Layer:** `src/slurm_mcp/slurm/discovery.py:48-263` (partition/QOS/assoc/charge/DTN bootstrap), `src/slurm_mcp/host/gpus.py:70-150` & `src/slurm_mcp/host/runner.py:65-302` (bare-GPU arbitration & launch), `src/slurm_mcp/transfer.py:225-619` (upload/download/collect), `src/slurm_mcp/alloc.py:50-225` (reusable node allocations).
- **Extension / Notification Hooks:** `src/slurm_mcp/notify.py:79-185` (JSON webhooks + toasts + SLURM mail), `src/slurm_mcp/helpers/wrap.sh:14` (`$SLURM_MCP_PROGRESS` JSONL telemetry channel), `src/slurm_mcp/config.py:62-88` (`proxy_command`, `quota_limits`, `balance_command`/`balance_regex`, `target_overrides`, `extra["_unknown"]`).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **3** | Standard MCP stdio server usable from any MCP client plus CLI (`cli.py:337-426`); cleanly abstracts MCP SDK v2/v1 (`_mcp.py:8-20`), structured Pydantic envelopes (`models.py:341-346`), and harness-owned SQLite state (`store.py:38-111`). Capped at 3 by stdio-only transport (`server.py:190`) and Claude-Code-specific hints (`server.py:55`, `tools/__init__.py:24`). |
| **#2 Physics Sim Tracker** | **3** | Rich multi-attempt HPC job/array/dependency/allocation/transfer ledger (`store.py:38-111`, `submitter.py:355-412`), `progress.json` JSONL telemetry (`helpers/wrap.sh:14`), SU accounting (`placer.py:501-516`), and declarative glob pullback (`transfer.py:546-618`). Lacks physics observable/convergence/regime comparison cards, and has unimplemented `job.inputs` (`submitter.py:860-868`), unimplemented `rebalance` moves (`tools/placement.py:147`), and SFTP-less binary download bug (`transfer.py:515-516`). |
| **#3 Subagents Tracker** | **N/A** | Out of scope for a single-purpose HPC MCP server (manages remote compute jobs/allocations, not LLM subagent trees or Git worktrees; remote-wait & PGID invariants scored in `#2`, `A2`, `A6`). |
| **#4 Side-Chat Tree** | **N/A** | Out of scope (no chat session tree or LLM prompt builder). |
| **#5 Explorer & Multi-Media** | **N/A** | Out of scope (headless server; offers bounded remote text primitives `remote_ls`/`remote_read`/`remote_write` at `tools/files.py:39-56`, no editor or plot/HDF5 viewer). |
| **#6 Logical Knowledge Graph** | **N/A** | Out of scope (no epistemic/discourse knowledge graph; SQLite ledger tracks job/attempt/dependency execution state only). |
| **#7 File Org & Safe GC** | **N/A** | Out of scope as a workspace file organizer/GC (keeps its own remote control files tidy under `<control_root>/jobs/<handle>/a<n>` and `bin/<sha8>`, plus `.slurm-mcpignore` upload filtering and quota guards evaluated under `A6`). |
| **#8 Physics-Specific (#8a–#8i)** | **3** | Covers 1 of the 9 physics pillars (**#8i** Hardened HPC/Slurm/Bare-GPU compute) at near-reference depth: SLURM 22.05–26.05 auto-discovery (`slurm/discovery.py:48-263`), untyped/typed GRES, preemption/OOM/timeout classification (`monitor.py:200-302`), and shared lab GPU etiquette (`host/gpus.py:70-150`); zero coverage of `#8a–#8h` (verification, TeX/SymPy/Lean, literature, manuscript). |
| **A1 Frontend UI/UX & Workbench Polish** | **N/A** | Out of scope (headless CLI + MCP stdio server with zero UI). |
| **A2 Remote Control (`C → A → B`)** | **4** | Nails **`A → B`**: persistent multiplexed `asyncssh`, login/DTN split (`service.py:97-109`), `ProxyTunnel` for IAP/jump hosts (`transport.py:326-445`), unified Slurm + bare-GPU dispatch, file-queue `alloc-agent.sh` surviving laptop sleep (`helpers/alloc-agent.sh:35-54`), `ClusterClock` jump handling (`monitor.py:1188`), and `cursor.last_session` event replay (`events.py:169-170`). Held back from 5 by stdio-only `C → A` binding (`server.py:190`) and lack of interactive Duo/TOTP MFA or OpenSSH `ControlMaster` reuse (`transport.py:610,619-625`). |
| **A3 Forkability & Rebase Cost** | **4** | Crisp pure-functional core (`slurm/parse.py`, `slurm/commands.py`, `slurm/states.py`, `host/gpus.py`, `placer.py`, `monitor.py:apply_observation/observe_host`), single MCP shim (`_mcp.py`), clean `PRAGMA user_version` migrations (`store.py:114,278-292`), and 37 pytest suites with replayable `fakeslurm`/`fakehost` SSH servers. Minor friction from 1–2k LOC core files (`monitor.py`, `submitter.py`, `slurm/parse.py`). |
| **A4 Plugin / Extension Surface** | **3** | Clean 20-tool MCP contract with `ToolAnnotations`, reusable async Python service ops (`tools/*.py`), optional component attachment (`server.py:36-43,89-106`), JSON webhooks (`notify.py:79-85`), `$SLURM_MCP_PROGRESS` JSONL hook (`helpers/wrap.sh:14`), and flexible `ClusterProfile` JSON overrides (`config.py:62-88`). No dynamic plugin entry-points, tool-interception hooks, or HTTP/WS event stream. |
| **A5 License & Packaging** | **1** | **Hard blocker:** zero `LICENSE*` file, no `license` field in `pyproject.toml:1-33`, and no SPDX/copyright notices anywhere -> legally **All Rights Reserved**. Otherwise cleanly packaged (`hatchling`, Python `>=3.11`, permissive MIT/BSD/EPL/MPL deps, active commits on `2026-12-18`), though `pathspec` (`pyproject.toml:12`) is unused and `cli.py:337-426` omits `hostkeys forget` / `helpers deploy` promised by `errors.py:20,54`. |
| **A6 Safety & Data-Loss Invariants** | **4** | Explicitly solves most 2026 HPC failure modes: `auth_failed` + `ProxyTunnel.auth_problem()` latches stop auth/2FA storms (`transport.py:432-438,636-654,691-693`); token-locked idempotent `submit.sh`/`host-launch.sh`; `setsid` PGID kill + `CUDA_VISIBLE_DEVICES=""` CPU guard (`host/runner.py:38`); `su_reserve` + self-preempt guard (`placer.py:330-369,633-644`); `du`-backed upload quota guard (`slurm/parse.py:810-878`); `confirm=True` for `>10` cancels (`tools/jobs.py:697`); WAL `quick_check` + fenced lease (`store.py:243,349-353`). Held from 5 by binary-corrupting SFTP-less download (`transfer.py:515-516`), broken transfer cancellation (`server.py:40` vs `tools/transfers.py:50`), and `target_stats`/`by_partition` placement bugs. |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model & Graph Schema (`#2, #6`)
- **Opaque SQLite WAL Ledger (Not Git-Diffable, Appropriately Operational):** `src/slurm_mcp/store.py:38-115` defines 15 normalized tables (`jobs`, `attempts`, `lease`, `event_acks`, `deliveries`, `array_tasks`, `events`, `transfers`, `transfer_files`, `manifests`, `alloc_cmds`, `plans`, `wait_history`, `target_stats`, `kv`) plus a `jobs_current` view and `PRAGMA user_version` migration ladder (`store.py:278-292`). Corrupt DBs are auto-quarantined to `state.db.corrupt-<stamp>` after `PRAGMA quick_check` (`store.py:239-275`).
- **Flexible Attempt & Job-Dependency Model (No Git-Branch Coupling):** Job handles (`j<N>`, `a<N>`) stay stable across multi-attempt retries/fallbacks (`attempts` table keyed on `(handle, attempt_no)`, `store.py:54-67`), decoupled from Git branches or any single `parent_id`. `jobs.depends_on_json` models multi-parent SLURM DAG edges (`afterok`, `afternotok`, `afterany`, `after`, `aftercorr`, `singleton`, `models.py:23`, `submitter.py:355-412`) with semantic evaluation of already-terminal dependencies and automatic `scontrol update Dependency` repointing. No epistemic knowledge-graph layer exists (`#6` N/A).

### Probe 2 — Run Cards, Metric Coupling & Telemetry (`#2, #8a`)
- **Zero Single-Scalar ML Lock-in:** `slurm-mcp` has no ML leaderboard or red/green scalar metric comparison. Instead, `helpers/wrap.sh:14` exports `SLURM_MCP_PROGRESS="$CTRL/progress$TASK.json"` so any physics code can append arbitrary structured JSON lines (convergence residuals, sweep coordinates, step counts), which `slurm/commands.py:220-221` tails (`tail -c 1024 | tail -n 1`) on every tick into `jobs.progress_json` (`tools/jobs.py:335-339`).
- **Actionable Failure Classification:** `monitor.py:200-302` distinguishes `COMPLETED`, `TIMEOUT` (reconciling `wrap.sh` `status.json.cause=="timeout"` against `sacct` `FAILED`/`CANCELLED` exit `128+sig` near walltime), `OOM` (`MaxRSS >= 0.95 * ReqMem` on `SIGKILL`/`137`, recommending `>= 1.3 * max_rss`), `PREEMPTED`, `NODE_FAIL` (recording `last_node_fail_node` for 2 h exclusion), `CANCELLED` (tagged `agent` vs `scheduler` vs `user/admin`), and `LOST`.

### Probe 3 — Chat Tree & Prompt Builder (`#4`)
- Out of scope (`#4` N/A). No LLM chat history or prompt assembly exists; `server.py:45-62` provides static MCP `INSTRUCTIONS` and every tool result uses a compact token-disciplined `Result(summary, unread_events, next)` envelope (`models.py:341-346`).

### Probe 4 — Agent Protocol & Compute Lifecycle (`#1, #3`)
- **MCP Adapter & Protocol Hygiene:** `_mcp.py:8-44` isolates MCP SDK v2 (`MCPServer`) vs v1 (`FastMCP`) in 60 lines and attaches `read_only()` / `mutating()` / `destructive()` `ToolAnnotations` to all 20 tools. `events.py:201-335` implements **deliver-then-ack cursors** (`kv.cursor.<client_id>`, `event_acks`, `deliveries`) with long-polling (`wait_for_events`, capped at 600 s with 30 s `ctx.report_progress` heartbeats at `tools/events.py:26,133-144`) so events dropped during context compaction or laptop sleep are cleanly replayed until acknowledged via `ack_seq`.
- **Anti-Split-Brain Lease & Supervised Monitor:** `store.py:349-353,648-651` + `service.py:197-276` + `monitor.py:1126-1197` enforce a single active Monitor across concurrent agent sessions via a monotonically fenced `lease` token (checked inside `BEGIN IMMEDIATE` via `write_fenced`), with a 15 s supervisor task (`SUPERVISE_S = 15.0`) that revives dead per-cluster loops and emits `needs_attention{why:"monitor_stalled"}`.
- **Storage Growth Note:** `events` rows are never pruned (`grep DELETE FROM events` returns 0 hits; only `event_acks` below the contiguous floor are pruned at `events.py:196` and `plans` has `purge_expired_plans` at `store.py:768`, which is not scheduled automatically). Because events are state transitions (not streaming stdout tokens), growth is modest, not multi-GB amplification.

### Probe 5 — Workbench UI/UX & Remote File Primitives (`#5, A1`)
- Out of scope for workbench UI (`#5`, `A1` N/A). For remote cluster inspection, `tools/files.py:39-56` exposes `remote_ls` (SFTP or `find -maxdepth 1 -printf` fallback in `slurm/client.py:220-260`), `remote_read` (bounded `tail`/`head`/`grep -n -E`/byte `offset` paging up to `max_chars=12000`), and `remote_write` (atomic temp+rename overwrite, 1 MB cap, BOM/CRLF→LF normalization, NUL-byte binary refusal at `textio.py:23-39`).

### Probe 6 — Remote Control, Auto-Discovery, Unified Bare-GPU/Slurm & Result Pullback (`#2, #8i, A2`)
*(Directly addressing the Phase 1 architectural question)*

1. **Partition / QOS / Quota Auto-Discovery — Strong, Field-Hardened:**
   - **Single-Exec Framed Discovery:** `slurm/commands.py:134-181` probes `::ENV` (including `id -Gn` supplementary groups for `AllowGroups`), `::VERSION`, `::CONFIG` (`MessageTimeout`, `MinJobAge`, `PreemptMode`, `JobRequeue`, `bf_max_job_user`, etc.), `::PARTITIONS`, `::SINFO`, `::USER`, `::ASSOC`, `::QOS`, `::SSHARE`, `::RESV`, `::TOOLS`, `::CAP_O` (`squeue -O` support), `::DF`, optional `::DU`, optional `::BALANCE`, and `::HELPER` in one login-shell exec, cached 24 h (`slurm/discovery.py:26,204-224`).
   - **Real-Cluster Edge Cases Solved:** Per-partition associations (`assoc_for` at `slurm/discovery.py:48-68`, fixed from CMU Orchard), merging `scontrol` TRES with `sinfo` GRES for both typed (`v100-32`, `h100-80`, `a40`) and untyped (`gpu:8`) GPU partitions (`slurm/parse.py:536-570`, `placer.py:166-176,279-297`), effective limits intersecting partition `MaxTime`, partition QOS, job QOS, and assoc limits (`slurm/discovery.py:93-122`), `TRESBillingWeights` / `profile.su_rates` pricing (`slurm/discovery.py:146-177`), SLURM 26.05 `--test-only` stray-token regex tolerance (`slurm/parse.py:1367`, `docs/clusters.md:244-246`), login-node SFTP probing + DTN port 22/2222 HPN banner probing (`slurm/discovery.py:227-307`), and `profile.quota_limits` (`du -skx` under `timeout 60`) overriding volume-wide `df` for 25 GB per-user NFS home quotas (`slurm/commands.py:189-197`, `slurm/parse.py:810-878`).
   - **Verified Placement Bugs Found:**
     - `placer.py:544-545`: `preempt_risk()` reads `snapshot.get("by_partition")` instead of `snapshot.get("partitions")` (`slurm/client.py:407`), so higher-tier pending demand is always `0` and risk stays pinned at `RISK_BASE_PCT = 10.0%`.
     - `tools/placement.py:191-193`: `plan_job` and `rebalance` call `store.wait_history_all(...)` (which does **not** exist in `store.py` — only per-target `store.wait_history` exists at `store.py:780`) and hardcode `stats[name] = {}` — silently bypassing both 30-day wait history (and `backfill_wait_history` at `slurm/discovery.py:320` is never called anywhere!) and `target_stats` circuit breakers/infeasible windows (unlike `submitter.py:909`, which loads `_target_stats`).
     - `tools/placement.py:147-149`: `rebalance(dry_run=False)` checks `hasattr(mover, "move")`, which does **not** exist on `Submitter`, so every proposed move is skipped with `"moves are not available in this build"`.

2. **Unified Bare-GPU (`scheduler="none"`) & SLURM Execution — Standout Design:**
   - **Narrow Inheritance Seam:** `service.py:111-123` instantiates `HostClient(SlurmClient)` for `scheduler="none"`, inheriting all SSH/SFTP/file/helper mechanics while overriding `discover`/`tick`/`snapshot`/`cancel` and refusing queue-only calls (`submit`, `test_only`, `hold`, `release`, `requeue`, `update_dependency`) with explicit `E_NO_SCHEDULER` errors (`host/client.py:204-235`).
   - **Shared-Box GPU Arbitration:** `host/commands.py:57-65` probes `nvidia-smi` (under `timeout 10` so a wedged driver never stalls a tick) joined with `ps -eo`. `host/gpus.py:70-150` marks a GPU busy if: (a) any non-ours PID is on it (naming `<user>'s <cmd> (pid, GB)`), (b) VRAM > 512 MiB or util > 15% (invisible/container workloads), (c) `compute_mode == Prohibited`, (d) in `gpus_exclude` (e.g. display GPU), or (e) held in `kv.host_devices.<cluster>`, subject to `max_gpus` etiquette cap.
   - **Identical Lifecycle Semantics:** `host/runner.py:36-38,136-186` pins `CUDA_VISIBLE_DEVICES` (setting `""` for CPU-only jobs so they cannot grab idle GPUs!), queues jobs locally as `QUEUED` when GPUs are temporarily busy and fails fast with `E_NO_GPU_FREE` if `want > selectable`. `render.py:641-711` wraps payloads in the exact same `wrap.sh` / `alloc-agent.sh`, adding a bash wall-clock watchdog that sends `USR1` at `limit - grace` and `TERM` at `limit` so bare-machine timeouts classify as `TIMEOUT`, and `monitor.py:1299-1359,1529-1568` resumes queued host jobs serially once devices free.
   - **Reusable Compute Allocations:** `alloc.py:50-225` + `helpers/alloc-agent.sh:1-54` park a 1 Hz file-queue runner on an allocated SLURM node or bare GPU, executing `cmds/NNN.sh` (serial) and `cmds/NNN.bg.sh` (parallel) with per-command `.pid`/`.out`/`.rc`/`.kill` files and `idle_release_min` self-termination — surviving SSH drops, laptop sleep, and server restarts.

3. **Result Pullback & Transfers — Good Architecture, Critical Edge Bugs:**
   - **Strengths:** Manifest-based incremental `upload`/`download`/`collect_results` (`transfer.py:225-619`), automatic login/DTN routing (`tar` over exec stdin on login, SFTP-staged `.tar` + login extract when DTN refuses exec, or per-file SFTP with 64 MB `.part-<tid>` offset resume on upload, `transfer.py:316-395`), destination-path `1.2×` quota pre-flight (`transfer.py:165-181`), 2,000-file / 2 GB hard caps, Windows NTFS-safe filename sanitization (`textio.py:12-16`), and `collect_results` waiting once through the 15 s in-progress quiet window for newly-terminal jobs (`transfer.py:594-608`).
   - **Verified Bugs Found:**
     - **Binary corruption on SFTP-less download (`transfer.py:514-516`):** When neither login nor transfer host supports SFTP, `_run_download` executes `client.run(f"cat {shlex.quote(f['path'])}")` (UTF-8 decoded with `errors="replace"` in `transport.py:817`) and writes `res.stdout` via `Path.write_text(..., "utf-8")` — corrupting binary outputs (`.h5`, `.npz`, `.pt`, `.png`), even though `transport.py:835-846` already provides binary `run_to_file()`.
     - **Broken `**` recursive globs & space handling (`transfer.py:483-494`):** `_remote_list` runs `for p in {parts}; do for f in $p; ...` without `shopt -s globstar`, contradicting `DOWNLOAD_DESC` (`tools/transfers.py:31`, `"** allowed"`), and unquoted `$p` word-splits on spaces. Also downloads use plain `sftp.get` directly to final paths without `.part` staging or offset resume (`transfer.py:512-513`).
     - **Broken `job.inputs` staging (`submitter.py:860-868`):** `Submitter._stage_inputs` checks `getattr(transfers, "stage_inputs", None)`, which `TransferManager` never defines — submitting any `JobSpec` with `inputs=[...]` always fails with `E_UPLOAD`.
     - **Broken transfer cancellation (`server.py:40` vs `tools/transfers.py:50-52` vs `tools/jobs.py:774`):** `server.py:40` attaches `TransferManager` as `"transfers"` (plural), while `tools/transfers.py:50-52` looks up `"transfer"` (singular) and attaches a **second** instance where all active `tasks` live; `job_control(['tN'], 'cancel')` (`tools/jobs.py:774`) checks `"transfers"` first, hitting the empty instance and returning `accepted=False, outcome="not_running"`.

4. **3-Machine `C → A → B` & MFA/SSH Realities:**
   - `transport.py:326-445` (`ProxyTunnel`) fixes a real `asyncssh` bug where `proxy_command=` feeds child stderr into the SSH byte stream (breaking `gcloud` IAP tunnels), routing stderr to diagnostics and failing fast on credential expiry (`auth_problem()`).
   - `transport.py:610,619-625` sets `config=None` (no `~/.ssh/config` or OpenSSH `ControlMaster` socket reuse) and only supports password/key/agent (no interactive Duo/TOTP `kbdint` prompt). `server.py:190` is stdio-only; to use in a `C → A → B` topology, Machine A must host the agent + `slurm-mcp` over stdio while Laptop C connects to A's harness UI.

### Probe 7 — File Hygiene, Hooks & Destructive Ops (`#7, A6`)
- **Non-Destructive by Design:** Only two `rm -rf` calls exist in the entire codebase (`monitor.py:1520,1971`), and both strictly target stale `.launch.lock` / `.submit.lock` directories after a 15 min unconfirmed-attempt timeout (`monitor.py:1487,1788`). User workdirs and remote outputs are never deleted.
- **Upload Filtering & Hygiene:** `transfer.py:57-72` excludes `.git/`, `__pycache__/`, `*.pyc`, `.venv/`, `node_modules/`, `.slurm-mcp/`, `wandb/`, `*.ckpt` plus `.slurm-mcpignore` (using hand-rolled `fnmatch`; `pathspec>=0.12` in `pyproject.toml:12` is unused, and `.gitignore` is not read).
- **Guardrails:** `job_control` enforces `confirm=True` for `>10` job IDs (`tools/jobs.py:697-698`); `on_timeout="requeue"` is refused unless both `child_signal` and `checkpoint_interval_h` are set (`models.py:181-182`); `cli.py:218-220` refuses non-TTY password input so agents cannot pipe passwords; `cli.py:28-40` blocks Git Bash MSYS path mangling. Escape hatch `run_command` (`service.py:921-956`) forbids heredocs and `>4000` chars and is marked `destructive`, but executes arbitrary `bash -lc` commands on login nodes/shared boxes without a command sandbox.

### Probe 8 — License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **License Audit (CRITICAL):** No `LICENSE` / `COPYING` file exists in root (`ls -la` verified), `pyproject.toml:1-33` contains no `license` field, and `grep` across the entire repo confirms zero SPDX/copyright declarations -> **All Rights Reserved**. Runtime dependencies (`mcp`, `asyncssh`, `keyring`, `pydantic`, `psutil`, `pathspec`, `win11toast`) are all permissive/weak-copyleft (MIT/BSD/EPL-2.0/MPL-2.0) with no commercial UI watermarks.
- **CLI / Error-Catalogue Drift:** `errors.py:20,54` and `README.md:236` instruct users to run `slurm-mcp hostkeys forget <cluster>` and `slurm-mcp helpers deploy <cluster>`, neither of which is registered in `cli.py:337-426` (even though `transport.forget_host_keys` exists at `transport.py:273`).
- **Effort Estimate:** **`S`** (1–2 days) to patch all 5 verified bugs + wire `hostkeys`/`helpers` CLI commands + add Streamable HTTP transport if upstream adds an OSI license; **`M`** to cleanly re-implement its core patterns from scratch under MIT/Apache-2.0 if upstream remains unlicensed.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Composing Unmodified (Recommended for Personal/Local Use Today):**
  - Register `python -m slurm_mcp.server` as an MCP stdio server on Machine A (alongside Claude Code / OpenCode / our harness daemon) and store cluster credentials via `slurm-mcp auth set` or headless `SLURM_MCP_PASSWORD_<CLUSTER>`.
  - **Working Seams Today:** All 20 MCP tools (`clusters`, `cluster_status`, `plan_job`, `submit_job`, `list_jobs`, `job_status`, `job_logs`, `job_control`, `wait_for_events`, `allocate`, `alloc_run`, `upload`, `download`, `collect_results`, `remote_ls/read/write`, `run_command`, `configure`), webhook POSTs (`configure(notify={"webhook_url": ...})`), and structured physics progress updates via `$SLURM_MCP_PROGRESS`.
  - **Current Workarounds Required:** Call `upload(...)` explicitly instead of `JobSpec.inputs`; treat `rebalance` as `dry_run=True` advisory only; avoid `**` recursive globs in `download`/`collect_results`; ensure at least login or DTN supports SFTP before pulling binary physics outputs (`.h5`/`.npz`/`.pt`).
  - **Hard Blocker for Bundling:** Cannot vendor or redistribute in our open-source harness until the author adds an OSI license (`LICENSE` file).

- **If Patching / Surgical Forking (Only After Upstream Licensing — Effort: `S`, Low Rebase Risk):**
  - `src/slurm_mcp/tools/transfers.py:50` & `src/slurm_mcp/transfer.py`: unify component key to `"transfers"` (fixing `job_control` transfer cancel), add `stage_inputs(...)` on `TransferManager`, switch SFTP-less download fallback (`transfer.py:515-516`) to `client.login.run_to_file(...)` + add `.part` atomic download rename, and enable `shopt -s globstar nullglob` (or Python/find globbing) in `_remote_list` (`transfer.py:486`).
  - `src/slurm_mcp/placer.py:544` & `src/slurm_mcp/tools/placement.py:191-193`: fix `by_partition` → `partitions`, expose `wait_history_all` on `Store` + call `backfill_wait_history` on bootstrap, load `target_stats` in `_planning_context`, and add `Submitter.move()` for `rebalance(dry_run=False)`.
  - `src/slurm_mcp/server.py:190` & `src/slurm_mcp/cli.py:337-426`: add optional `--transport streamable-http` for `C → A` remote daemon use, wire `hostkeys forget` and `helpers deploy` subcommands, and optionally add OpenSSH `ControlMaster` / interactive Duo MFA support in `transport.py:599-629`.

- **Best Patterns / Modules to Adopt (Design-Pattern Extraction if Unlicensed; Direct Borrow if Licensed):**
  1. **Remote Helper Quartet (`src/slurm_mcp/helpers/{wrap.sh,submit.sh,host-launch.sh,alloc-agent.sh}`):** Content-addressed `bin/<sha8>/`, `mkdir`-locked token-idempotent launch, `setsid` PGID signal classification (`USR1`/`TERM`/`cancel.requested`), and 1 Hz file-queue interactive compute-node agent with `idle_release_s`.
  2. **Unified Slurm + Bare-GPU Execution (`src/slurm_mcp/host/{gpus.py,commands.py,runner.py}` + `src/slurm_mcp/render.py:598-712`):** `nvidia-smi` + `ps` + VRAM/util-threshold occupancy arbitration, `CUDA_VISIBLE_DEVICES=""` CPU-job isolation, and shell wall-clock watchdogs that emit identical `TIMEOUT` semantics on scheduler-less boxes.
  3. **Framed Single-Exec Auto-Discovery (`src/slurm_mcp/slurm/{commands.py,parse.py,discovery.py}`):** `::SECTION`/`::RC`/`::END` composite probing, `assoc_for` per-partition association matching, typed+untyped GRES merging, and `du`-backed `quota_limits` overriding volume-wide `df`.
  4. **Hardened SSH Transport (`src/slurm_mcp/transport.py:161-467,532-719`):** `ProxyTunnel` stdout/stderr isolation for IAP/jump proxies, per-pool `HostKeyStore`, and `auth_failed` / `auth_problem()` fail-fast latches.
  5. **Durable Fenced Ledger & Event Bus (`src/slurm_mcp/store.py:325-353`, `src/slurm_mcp/events.py:201-335`, `src/slurm_mcp/clock.py`):** SQLite WAL fenced monitor lease, deliver-then-ack cursors surviving compaction/sleep, and `ClusterClock` monotonic extrapolation.
