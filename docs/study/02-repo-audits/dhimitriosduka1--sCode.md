# Repo Audit: `dhimitriosduka1/sCode`

- **URL:** https://github.com/dhimitriosduka1/sCode
- **Audited Commit:** `354750e` (`2026-12-07`, `v1.10.0`) · **Verified License:** `MIT` (`LICENSE:1-21`, `package.json:8`; **zero** runtime npm dependencies — `package.json` omits `dependencies` entirely and lists only 6 MIT/Apache-2.0 `devDependencies`, with zero commercial/watermark UI traps)
- **Track:** `Tier-1` — `Track C: VS Code Agent Harnesses, Branching Trees, Fleet & Scientific Extensions`
- **Primary Stack:** TypeScript 5.3 / CommonJS / Node.js ≥20 (`43` production `src/*.ts` files / `15,514` LOC + `35` `node:test` suites / `7,413` LOC, zero runtime dependencies) · VS Code Extension API (`^1.85.0`, 8 TreeViews, 42 commands, custom read-only `FileSystemProvider`, completion/hover/diagnostics) · System OpenSSH (`ControlMaster` / `ControlPersist`) + Slurm CLI (`squeue`, `sinfo`, `scontrol`, `sacct`, `sbatch`, `scancel`, `sshare`, `sprio`, `sacctmgr`)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S` *(1–3 days to lift its 27 pure zero-dependency TypeScript modules — 9,537 LOC covering OpenSSH `ControlMaster`, single-query Slurm RPCs, stepped-array CRT math, dependency DAG analysis, `#SBATCH` parsing, and tailing — into a standalone headless `@physics-harness/slurm-mcp` execution backend with non-shared-FS staging and selective artifact pull-back; human VS Code users can also install the Marketplace/Open VSX extension unmodified as a companion cluster sidebar)*

---

## 1. Executive Verdict

`dhimitriosduka1/sCode` (**SLURM Cluster Manager**, `v1.10.0`) is a single-purpose, zero-dependency, MIT-licensed VS Code extension that provides exceptionally thorough, production-hardened Slurm HPC operations — not an AI agent harness, experiment tracker, or multi-media workbench. Its engineering quality on real-world Slurm edge cases is **reference-grade**: it multiplexes all remote commands and live log tailing over a side-effect-free system OpenSSH `ControlMaster` (`sshConnection.ts:31-37,109-128`) with zero-credential-exposure terminal MFA/2FA sign-in (`clusterConnection.ts:405-462`), fetches all user job details in **one `squeue -O` call** to avoid controller `rl_enable` rate limits (`slurmService.ts:969-996`), solves overlapping-partition GPU accounting via `sinfo -N` + `scontrol show node` `AllocTRES` (`slurmService.ts:1604-1836`), handles NFS negative-dentry caching on fresh logs (`sshConnection.ts:280-294`), computes exact stepped-array overlap via BigInt extended GCD (`jobCount.ts:131-184`), and runs fixed-point DAG reachability & cycle-core peeling over Slurm `--dependency` chains before cancelling jobs (`jobDependencies.ts:300-490`).

Its hard walls for an autonomous physics research harness are structural: (1) it exports **zero programmatic API** (`activate()` returns `undefined` at `extension.ts:357-2179`), zero MCP server, zero CLI, and zero agent hooks; (2) it runs **no headless daemon** — polling pauses whenever VS Code blurs or closes (`autoRefreshScheduler.ts:6-12`); (3) when connected over SSH without a shared NFS mount, it **disables `sbatch` submission completely** (`extension.ts:1583-1593`) and provides **no selective artifact/checkpoint pull-back** (only read-only 10 MB text tails); (4) it has zero experiment/sweep metadata, metric/residual parsing, numerical health checks, or scientific plots; and (5) we verified concrete source flaws including 7 unquoted `scontrol`/`scancel` shell interpolations (`slurmService.ts:2208,2766,3242`), no `document.isDirty` save-guard before `submitCurrentFile` (`extension.ts:1764-1784`), `sacct -X` dropping `.batch`-step `MaxRSS` (`slurmService.ts:3001`), and a dead `submitDependencyBehavior` config (`package.json:749-757`). **Recommendation:** **`BORROW MODULE / PATTERN`** (`S` effort) — lift the **27 pure non-`vscode` modules (`9,537` LOC, 61.5% of `src/`)** directly into our headless Machine A → Machine B Slurm MCP server, while letting physicists optionally install the upstream extension unmodified in VS Code for interactive queue monitoring.

---

## 2. Verified Architecture & Code Map

```text
dhimitriosduka1/sCode/ (v1.10.0, MIT, zero runtime deps, 43 src files / 15,514 LOC + 35 test files / 7,413 LOC)
├── LICENSE (21 L, MIT) · package.json (792 L: 8 views, 42 commands, 10 settings, 0 runtime deps)
├── tsconfig.json (22 L, ES2022, CommonJS, strict: true) · .github/workflows/ci.yml (Node 22 `npm test`)
├── src/
│   ├── PURE ZERO-DEPENDENCY CORE (27 files, 9,537 LOC — ZERO runtime `vscode` imports!)
│   │   ├── slurmService.ts (3,969 L)        # DI `SlurmCommandRunner` (60), single-RPC `SQUEUE_JOB_DETAILS_COMMAND` (996),
│   │   │                                    # `sinfo -N`+`scontrol` AllocTRES GPU/RAM accounting (1604-1836),
│   │   │                                    # `squeue -r` mixed-array splitting (2084-2134), `SLURM_BITSTR_LEN=0` (50),
│   │   │                                    # `%j/%x/%u/%N/%A/%a/%b` path expansion (654-725), `sacct -X` history (2988-3063),
│   │   │                                    # `sbatch` (2919-2982), bounded `scancel`/`scontrol` chunking (3804-3954),
│   │   │                                    # `sshare`/`sprio`/`sacctmgr` (2255-2353), `MAINT` reservations (1153-1177)
│   │   ├── jobDependencies.ts (720 L)       # Full Slurm `--dependency` parser & DAG engine: `QueueDependencies` (201),
│   │   │                                    # `strandedByCancel` (300-325), cycle-peeling `neverRunCancelPlan` (333-424),
│   │   │                                    # transitive reachability + cycle detection `findStranded` (433-490), `aftercorr`
│   │   ├── sshConnection.ts (633 L)         # System OpenSSH `ControlMaster` (`-M -N`, `ControlPersist=2h`), side-effect-free
│   │   │                                    # flags (31-37), `0700` non-symlink UID socket dir (145-163), 104B macOS cap (44),
│   │   │                                    # POSIX `sh -c` wrap (57-59), NFS negative-dentry `stat` retry (280-294), batched
│   │   │                                    # `statRemoteFiles` (351-369), `tail -c` seek (312-314), `checkSharedFolder` (380-423),
│   │   │                                    # detached PGID teardown `kill(-pid, SIGTERM)` (623-633); refuses `win32` (50-54)
│   │   ├── jobCount.ts (421 L)              # Non-expanding stepped-array range arithmetic + BigInt `extendedGcdBigInt` CRT
│   │   │                                    # overlap check (131-184), `rangesCoveredBy` (242), `validateArrayTaskInput` (289)
│   │   ├── slurmJobRow.ts (399 L)           # Status buckets (`running`/`pending`/`held`/`neverRuns`/`completing`/`other`),
│   │   │                                    # ending-soon pinning sort (181-210), category-scoped selection (231-261)
│   │   ├── sshConfigHosts.ts (311 L)        # Recursive `~/.ssh/config` + `Include` glob parser (`MAX_INCLUDE_DEPTH=16`),
│   │   │                                    # `%h` expansion (256), safe `0700`/`0600` starter config creation (65-109)
│   │   ├── slurmScriptOptions.ts (272 L)    # Tokenizer for `#SBATCH` directives & `srun`/`salloc`/`sbatch` CLI options
│   │   ├── partitionCompletion.ts (239 L)   # Partition load ranking, GPU/CPU merge, `SBATCH_PARTITION` env detection
│   │   ├── fairShareRanking.ts (235 L)      # Fair Tree association lookup, active-job/default account priority, `sprio` matching
│   │   ├── leaderboardRanking.ts (221 L)    # Cluster GPU leaderboard ranking & SVG badge helpers
│   │   ├── historyViewModel.ts (217 L)      # Date grouping, elapsed/timelimit formatting, history search matching
│   │   ├── gpuTypeCompletion.ts (207 L)     # `--gres=gpu:` / `--gpus` / `-G` / `--gpus-per-*` parser & per-partition idle counts
│   │   ├── slurmScriptAnalysis.ts (164 L)   # `#SBATCH` header scanner & GPU-type/partition mismatch checker (`findGpuTypeProblems`)
│   │   ├── clusterLogs.ts (124 L)           # `MAX_REMOTE_LOG_BYTES = 10 MB` (8), 5s/30s adaptive poll schedule, `RecentStatCache`
│   │   ├── autoRefreshScheduler.ts (108 L)  # Focus-gated periodic timer suspending on blur and waiting out remainder on refocus
│   │   ├── partitionDataStore.ts (102 L)    # Generation-fenced shared partition snapshot store with stale-on-error fallback
│   │   ├── partitionUsageRanking.ts (95 L)  # Usable-capacity GPU/CPU load ranking & memory breakdown formatting
│   │   ├── sshHostGroups.ts (91 L)          # Domain-based cluster login-node grouping (e.g., `mpcdf.mpg.de`)
│   │   ├── maintenanceWarning.ts (82 L)     # Upcoming/active `MAINT` reservation selector & relative countdown
│   │   ├── clusterOverviewRanking.ts (77 L) # Account-level GPU aggregation & share formatting
│   │   ├── refreshGate.ts (62 L)            # Single-flight + coalesce-one-trailing-reload view refresh gate
│   │   ├── leaderboardRefreshTime.ts (62 L) # View title refresh-time labels & data-age freshness lines
│   │   ├── deferredSave.ts (52 L)           # 2 s burst-coalesced async serializer preventing `globalState` write amplification
│   │   ├── tooltipMarkdown.ts (51 L)        # Structured VS Code Markdown tooltip builder
│   │   ├── userGpuUsage.ts (44 L)           # Running user GPU summary by type
│   │   ├── shellQuote.ts (9 L)              # POSIX single-quote shell escaper (`quoteForShell`)
│   │   └── mockData.ts (570 L)              # Realistic fixture outputs feeding live parsers in mock mode
│   │
│   ├── VS CODE ADAPTER & UI LAYER (16 files, 5,977 LOC — imports `vscode`)
│   │   ├── extension.ts (2,463 L)           # Entrypoint `activate` (357-2179, returns `void`!) & `deactivate` (2185-2192),
│   │   │                                    # all 42 commands, QuickPicks, modal cancel/dependency dialogs, status bar
│   │   ├── slurmJobProvider.ts (788 L)      # `My Jobs` TreeDataProvider (checkboxes, progress bars, fair share, logs/scripts)
│   │   ├── clusterConnection.ts (477 L)     # 3-stage SSH connect (reuse master -> BatchMode -> transient terminal MFA),
│   │   │                                    # 4 min keepalive, workspaceState remembered host, drop detection, shared-FS probe
│   │   ├── jobHistoryProvider.ts (450 L)    # `Job History` TreeDataProvider (pagination, lazy log-path resolution, date groups)
│   │   ├── clusterFileSystem.ts (280 L)     # Read-only `slurm-cluster://` `FileSystemProvider`, batched live log watcher
│   │   ├── submitScriptCache.ts (243 L)     # Local-only 30-day submit-script snapshot store in `globalStorageUri`
│   │   ├── slurmScriptCompletionProvider.ts (201 L) # `#SBATCH` partition & GPU type autocomplete with 150 ms async placeholder
│   │   ├── leaderboardProvider.ts (198 L)   # `Hall of Shame` TreeDataProvider
│   │   ├── partitionUsageProvider.ts (194 L)# `GPU Partition Usage` TreeDataProvider
│   │   ├── clusterOverviewProvider.ts (139 L)# `Cluster Overview` TreeDataProvider
│   │   ├── cpuPartitionUsageProvider.ts (136 L) # `CPU Partition Usage` TreeDataProvider
│   │   ├── jobPathCache.ts (134 L)          # 30-day `globalState` stdout/stderr path cache (cluster-namespaced by SlurmService)
│   │   ├── slurmScriptDiagnostics.ts (94 L) # Debounced (300 ms) warning squiggles for GPU-type/partition mismatches
│   │   ├── slurmHoverProvider.ts (78 L)     # Partition stats hover + dotted-underline text decoration
│   │   ├── sshHostsProvider.ts (60 L)       # Site-grouped SSH host picker TreeDataProvider
│   │   └── maintenanceWarningItem.ts (42 L) # Shared maintenance TreeItem builder
│   │
│   └── test/ (35 files, 7,413 LOC)          # Headless `node:test` suites (0 VS Code host needed, runs in CI on Node 22)
└── website/ (static marketing/demo site)
```

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **N/A** | Out of scope for a single-purpose Slurm VS Code extension (`package.json:4`); zero LLM clients, coding-agent adapters, prompts, or AI runtime anywhere in `src/`. |
| **#2 Physics Sim Tracker** | **2** | Strong Slurm execution/array/history substrate (`slurmService.ts:1978-2077,2988-3063`, `jobCount.ts:74-189`, `jobDependencies.ts:201-490`, `submitScriptCache.ts:104-148`, `jobPathCache.ts:80-101`), but zero scientific run-card schema, parameter-sweep grid, metric/residual parsing, regime coverage, numerical tolerance health checks, or persistent cross-run lineage beyond Slurm's transient queue `--dependency` strings. |
| **#3 Subagents Tracker** | **N/A** | Out of scope; zero agent/subagent spawning, worktrees, or agent orchestration in `src/`. |
| **#4 Side-Chat Tree** | **N/A** | Out of scope; zero chat transcripts, branching conversations, or prompt builders in `src/`. |
| **#5 Explorer & Multi-Media** | **2** | Provides a well-engineered read-only virtual `FileSystemProvider` (`slurm-cluster://`, `clusterFileSystem.ts:16-280`) for live-tailed remote text logs (10 MB `tail -c` cap, `clusterLogs.ts:8`) and submit scripts, plus side-by-side stdout/stderr split opening (`extension.ts:891-914`) and `#SBATCH` IntelliSense/diagnostics (`slurmScriptCompletionProvider.ts`, `slurmScriptDiagnostics.ts`). Deliberately blocks directory browsing (`readDirectory` throws `NoPermissions`, `clusterFileSystem.ts:141-143`) and handles zero plots, images, PDFs, Markdown, LaTeX, Lean, or HDF5/NPZ/Parquet files. |
| **#6 Logical Knowledge Graph** | **N/A** | Out of scope; only builds an ephemeral in-memory `QueueDependencies` DAG over active `squeue` dependency strings (`jobDependencies.ts:201-241`), with no persistent knowledge graph, notes, or claims store. |
| **#7 File Org & Safe GC** | **N/A** | Out of scope; performs no workspace file organization or user-file deletion (`clusterFileSystem.ts:153-155` refuses deletes), limiting GC to 30-day TTL expiry of its own `globalState`/`globalStorageUri` caches (`jobPathCache.ts:19,53-68`, `submitScriptCache.ts:22,72-96`). |
| **#8 Physics-Specific (#8a–#8i)** | **3** | Near-reference depth on `#8i` Slurm HPC operations: single-RPC `squeue` (`slurmService.ts:996`), `AllocTRES` overlapping-partition GPU/RAM accounting (`1604-1836`), `SLURM_BITSTR_LEN=0` (`50`), BigInt stepped-array math (`jobCount.ts:131-184`), Fair Tree `sshare`/`sprio` (`fairShareRanking.ts`), `MAINT` reservations (`maintenanceWarning.ts`), `#SBATCH` GPU mismatch diagnostics (`slurmScriptAnalysis.ts:106-140`), and dependency cycle-peeling (`jobDependencies.ts:333-424`). Docked to `3` overall because `#8a`–`#8h` are absent and even within `#8i` it lacks non-shared-FS staging, `sbatch` flag overrides, and selective artifact pull-back. |
| **A1 Frontend UI/UX & Workbench Polish** | **3** | Polished native VS Code sidebar ergonomics: 8 Activity Bar views (`package.json:51-111`), auto-reloading `~/.ssh/config` editor (`extension.ts:504-543`), site-grouped host picker (`sshHostGroups.ts`), dual-gated wall-clock warning pinning (`slurmService.ts:527-621`, `slurmJobRow.ts:181-210`), checkbox batch selection (`extension.ts:662-673`), split stdout/stderr button (`extension.ts:891-914`), `Copy Job ID` (`1818-1833`), and `#SBATCH` hover/completions. Docked from 4–5 because it is strictly TreeViews/QuickPicks (zero Webviews, charts, or visual dependency graphs), lacks Copy Path / Reveal in Explorer on log items, and still exposes dead setting `submitDependencyBehavior` (`package.json:749-757`, 0 refs in `src/`). |
| **A2 Remote Control (`C → A → B`)** | **3** | Reference-grade `A → B` OpenSSH `ControlMaster` multiplexing (`sshConnection.ts:31-37,109-128,531-621`), zero-credential-exposure terminal MFA/2FA sign-in (`clusterConnection.ts:405-462`), 2 h `ControlPersist` + 4 min keepalive (`sshConnection.ts:93-96`, `clusterConnection.ts:286`), NFS-aware live log tailing (`sshConnection.ts:280-294`, `clusterFileSystem.ts:221-259`), and dual Remote-SSH / local-SSH modes. Docked from 4–5 for zero persistent headless `C → A` daemon (stops on blur/close), disabling `sbatch` when `!sharedFileSystem` (`extension.ts:1583-1593`), zero selective artifact pull-back, and refusing `win32` (`sshConnection.ts:50-54`). |
| **A3 Forkability & Rebase Cost** | **4** | Exceptionally clean 43-file TypeScript codebase (`15,514` LOC) with **zero runtime npm dependencies**, strict TS (`tsconfig.json:10`), **27 pure non-`vscode` modules (`9,537` LOC, 61.5%)**, dependency-injected `SlurmCommandRunner` (`slurmService.ts:60,1927`) and `ExecFileRunner` (`sshConnection.ts:183-198`), and 35 headless `node:test` suites (`7,413` LOC) in CI. Docked from 5 only for two large files (`slurmService.ts` 3,969 L, `extension.ts` 2,463 L) and flat single-package layout (no separate `@scode/core` library). |
| **A4 Plugin / Extension Surface** | **1** | `activate()` (`extension.ts:357-2179`) returns `void` (`undefined`), exporting **zero** VS Code Extension API (`exports`), zero MCP server, zero CLI, zero `vscode.lm` tools, and zero IPC/HTTP endpoints. External callers can only read `slurm-cluster://` URIs via `vscode.workspace.fs` (`clusterFileSystem.ts:16-20`) or invoke a handful of non-modal commands among the 42 UI-prompt-driven commands. |
| **A5 License & Packaging** | **5** | Clean `MIT` license (`LICENSE:1-21`, `package.json:8`), **zero runtime dependencies** (zero watermark/commercial traps), published to both Visual Studio Marketplace and Open VSX (`README.md:12-13`), deterministic `npm ci && npm test` GitHub Actions CI on Node 22 (`.github/workflows/ci.yml`), and active releases (`v1.10.0`, `2026-12-07`). |
| **A6 Safety & Data-Loss Invariants** | **4** | Strong operational invariants: zero-credential terminal MFA + `ForwardAgent=no`/`ClearAllForwardings=yes`/`SSH_ASKPASS_REQUIRE=never` (`sshConnection.ts:31-47`), `0700` non-symlink UID socket dir (`145-163`), `E2BIG`-safe `scancel`/`scontrol` chunking (`slurmService.ts:3804-3954`), single-RPC `squeue` rate-limit protection (`969-996`), 10 MB `tail -c` cap (`clusterLogs.ts:8`), `DeferredSave` anti-write-amplification (`deferredSave.ts:4-8`), transitive `strandedByCancel` warnings + cycle-peeling `neverRunCancelPlan` (`jobDependencies.ts:300-424`), and PGID teardown `kill(-pid)` (`sshConnection.ts:623-633`). Docked from 5 for 7 unquoted `scontrol`/`scancel` interpolations (`slurmService.ts:2208,2766,3242`), missing `document.isDirty` check before `submitCurrentFile` (`extension.ts:1764-1784`), and lazy post-poll script snapshotting (`slurmService.ts:2063-2065`). |

---

## 4. Source-Code Probe Findings

### Phase 1 Focused Audit — Native Slurm HPC Job Submission, Queue Monitoring & Log Inspection Inside VS Code
1. **Job Submission (`slurmService.ts:2919-2982`, `extension.ts:1583-1815`):**
   - **Mechanics:** Detects `#SBATCH` within the first 50 lines of the active editor (`extension.ts:715-725`) to surface editor-title **▶** (`submitCurrentFile`) and **🔗** (`submitCurrentFileWithDependency`) buttons, or scans workspace `**/*.{sh,slurm,sbatch}` (first 2 KB) via QuickPick (`extension.ts:1608-1655`). Executes `sbatch [--dependency=<quoted>] <quotedScriptPath>` with `cwd = dirname(scriptPath)` (`slurmService.ts:2947-2951`), parses `Submitted batch job (\d+)` (`2953`), and fires async `preCacheJobPaths(jobId)` (`2958`).
   - **Pre-Submission Script Intelligence:** Shares a background `PartitionDataStore` snapshot (`partitionDataStore.ts:26-102`) across `#SBATCH` / `srun` / `salloc` / `sbatch` / `SBATCH_PARTITION` completions (`slurmScriptCompletionProvider.ts:42-153`, `partitionCompletion.ts:27-68`), GPU-type completions (`--gres=gpu:`, `--gpus`, `-G`, `--gpus-per-{node,task,socket}`, `gpuTypeCompletion.ts:17-80`), partition hover cards (`slurmHoverProvider.ts:12-42`), and debounced GPU-mismatch warning diagnostics (`slurmScriptDiagnostics.ts:16-84`, `slurmScriptAnalysis.ts:106-140`).
   - **Verified Gaps:** (a) **No `document.isDirty` save guard** — `submitCurrentFile` (`extension.ts:1764-1784`) runs `sbatch` against `fileUri.fsPath` on disk without checking unsaved editor buffers (0 occurrences of `isDirty` in `src/`), risking silent submission of stale parameters; (b) **Zero CLI flag overrides** — cannot pass `--partition`, `--time`, `--array`, `--gres`, or `--export` at submit time (only `--dependency`); (c) **Hard-disabled without shared NFS** — `ensureCanSubmitLocalScript()` (`extension.ts:1583-1593`) blocks submission over SSH whenever `checkSharedFolder()` fails; (d) **Lazy snapshot race** — `SubmitScriptCache.cacheScript` runs on first `getJobs()` poll (`slurmService.ts:2063-2065`) rather than atomically inside `submitJob()`, and only works on local/shared paths (`fs.copyFileSync`, `submitScriptCache.ts:117-130`).

2. **Queue Monitoring, Cluster Utilization & Job Control (`slurmService.ts`, `jobDependencies.ts`, `jobCount.ts`, `slurmJobProvider.ts`, `jobHistoryProvider.ts`):**
   - **Controller-Friendly RPC Design:** Sets `env SLURM_BITSTR_LEN=0` (`slurmService.ts:50`) so Slurm never truncates array masks. Fetches queue rows via one `squeue -u $USER --format="%i|%j|%t|%M|%P|%N|%l|%S|%r|%a"` (`1986`), then fetches all job details (`StdOut`, `StdErr`, `Command`, `WorkDir`, `NumNodes`, `tres-alloc`, `tres-per-node`, `Gres`, `Dependency`, timezone-free `PendingTime`) in **one single `squeue -O` call** (`SQUEUE_JOB_DETAILS_COMMAND`, `974-996`), falling back to per-job `scontrol show job` only on legacy Slurm (`2043`). Automatically detects mixed-category compressed array rows (e.g., `Priority,DependencyNeverSatisfied`) and splits only those base IDs via targeted `squeue -r --jobs=...` (`2084-2134`, `3697-3779`), and restores `%throttle` labels stripped by Slurm after partial task holds (`2143-2190`).
   - **Ground-Truth Partition & GPU Accounting:** `parsePartitionUsageOutput` (`slurmService.ts:1604-1836`) joins `sinfo -N --format="%N|%P|%T|%G"` with `scontrol show node` (`AllocTRES`, `RealMemory`, `AllocMem`) and `squeue` job counts — avoiding double-counting when `--gpus-per-node` and `--gres` both appear, attributing allocations across overlapping partitions sharing physical nodes, and computing load against **usable (non-down/draining) capacity**.
   - **Stepped-Array & Dependency DAG Rigor:** `jobCount.ts:131-184` uses BigInt extended GCD (Chinese Remainder Theorem) to test overlap/coverage of arbitrary stepped ranges (`0-100000:3` vs `2-100000:5`) without expanding huge arrays. `QueueDependencies` (`jobDependencies.ts:201-675`) parses `,` (AND) vs `?` (OR), `afterok`/`afternotok`/`afterany`/`after`/`aftercorr`/`afterburstbuffer`/`singleton`, identifies circular dependencies (`findStranded`, `468-489`), warns on transitively stranded downstream jobs before cancel (`strandedByCancel`, `300-325`; `confirmJobCancel`, `extension.ts:2202-2230`), and peels cycle cores in `neverRunCancelPlan` (`333-424`) so cancelling deadlocked jobs preserves unblocked downstream `afterany`/`afternotok` jobs.
   - **History `MaxRSS` Blind Spot:** `getJobHistory` (`slurmService.ts:2988-3063`) runs `sacct -X` (`3001`, allocations only) and skips `.batch`/`.0` step lines (`3018`). On standard Slurm configurations (`JobAcctGatherType=jobacct_gather/cgroup`), peak RSS (`MaxRSS`) is recorded on the `.batch` or `.0` step and left blank on the `-X` parent row — causing `Max Memory` to frequently disappear in Job History.

3. **Log Inspection & Live Remote Tailing (`clusterFileSystem.ts`, `clusterLogs.ts`, `sshConnection.ts`, `extension.ts:226-355,891-914`):**
   - **Path Resolution:** `expandPathPlaceholders` (`slurmService.ts:654-725`) expands `%%`, `%j`, `%J`, `%x`, `%u` (remote SSH user), `%N` (parsing Slurm hostlist ranges like `node[01-04]` -> `node01`), `%A`, `%a` (including `NO_VAL = 4294967294`), `%b`, `%n`, `%s`, `%t`, octal escapes, remote `~`, and relative paths against `WorkDir`.
   - **NFS Negative-Dentry Mitigation:** Both locally (`extension.ts:257-263`, `fs.readdirSync(dirname)` on miss) and over SSH (`sshConnection.ts:280-294`, `stat ... || { ls -a dirname; stat ... }`), it invalidates NFS negative dentry caches so logs just created on a compute node open immediately from a login node.
   - **Read-Only `slurm-cluster://` Provider:** `ClusterFileSystemProvider` (`clusterFileSystem.ts:33-280`) streams files read-only over the shared `ControlMaster` without copying to local disk, caps reads at the last `10 MB` via seeking `tail -c` (`clusterLogs.ts:8`, `sshConnection.ts:312-314`), prepends `[Showing the last 10 MB of this X log.]` (`clusterLogs.ts:22-31`), and batches `statRemoteFiles` for *all* open log tabs into **one SSH round trip** every `5 s` (backing off to `30 s` for logs > 10 MB, pausing when unfocused, stopping when no log tabs are open; `clusterFileSystem.ts:196-259`, `clusterLogs.ts:50-67`). `openLogsSideBySide` (`extension.ts:891-914`) opens stdout in `ViewColumn.Active` and stderr in `ViewColumn.Beside` (deduplicating merged logs).

### Probe 1 — Data Model, Storage & Queue Lineage (`#2, #6`)
- **Storage Topology:** Zero SQLite/Postgres/graph DB. Persistent state is limited to two VS Code `globalState` key-value maps (`slurmJobPathCache` in `jobPathCache.ts:18`, `slurmSubmitScriptCache` in `submitScriptCache.ts:20`), copied script files under `globalStorageUri/submit-scripts/` (`submitScriptCache.ts:21,31`), and one `workspaceState` string (`slurmClusterManager.connectedHost`, `clusterConnection.ts:39`). Both caches use `DeferredSave` (2 s coalescing, `deferredSave.ts:9-52`) to prevent `globalState` write amplification (`1.5 GB / 6 s` burst fixed per comment at `deferredSave.ts:6-8`) and auto-prune entries older than 30 days (`jobPathCache.ts:19`, `submitScriptCache.ts:22`). Cluster namespacing (`${cluster}:${jobId}`) isolates job IDs across clusters (`slurmService.ts:1949-1952`, `submitScriptCache.ts:156-159`).
- **Lineage Limitations:** `QueueDependencies` (`jobDependencies.ts`) models multi-parent DAGs (`afterok:100:101`, `,` vs `?`) accurately in memory, but only over currently queued `squeue` jobs; once jobs complete into `sacct`, dependency edges vanish. Not Git-diffable experiment state.

### Probe 2 — Run Cards & Metric Coupling (`#2, #8a`)
- Strictly infrastructure-level Slurm metadata (`SlurmJob` at `slurmService.ts:94-126`, `HistoryJob` at `3532-3548`): state, elapsed/timelimit progress bar (`>=90%` and `<=2h` dual warning gate at `527-621`), exit code, partition, nodes, CPUs, GPUs, memory, Fair Tree priority breakdown (`sprio`/`sshare`), and log paths. Zero ML scalar trap, but equally zero physics run-card fields (no sweep parameters, convergence tolerances, residual checks, or inline plots).

### Probe 3 — Chat Tree & Agent/Subagent Lifecycle (`#1, #3, #4`)
- Verified `0` matches for LLM providers, chat sessions, MCP, ACP, subagents, or worktrees across `src/`. `sCode` is purely a human-operated VS Code Slurm extension.

### Probe 4 — Workbench UI/UX, `#SBATCH` Authoring & Scientific Media (`#5, A1`)
- **UI Architecture:** Exclusively native VS Code primitives — 8 TreeViews (`package.json:51-111`), 2 status-bar items (connected host + auto-refresh toggle, `extension.ts:579,651`), QuickPicks, InputBoxes, and Markdown hover/tooltips (`tooltipMarkdown.ts`). Zero custom Webviews.
- **Ergonomics & Rough Edges:** Strong focus-aware polling (`AutoRefreshScheduler`), single-flight refresh button disablement (`RefreshGate`), and live `~/.ssh/config` auto-reload on save (`extension.ts:534-543`). However: (a) log items (`OutputFileItem`, `HistoryFileItem`) offer click-to-open only — no `Copy Path`, `Reveal in Explorer`, or `Open Externally` context actions (only `Copy Job ID` on job rows, `extension.ts:1818-1833`); (b) `slurmClusterManager.submitDependencyBehavior` (`package.json:749-757`) is dead configuration with zero references in `src/` (confirmed in `README.md:171`); (c) `activate()` shows an unconditional toast (`extension.ts:2178`) on every VS Code startup (`activationEvents: ["onStartupFinished"]`, `package.json:38-40`).

### Probe 5 — Remote Control & HPC Execution (`#2, #8i, A2`)
- **Reference-Grade `A → B` OpenSSH Transport (`sshConnection.ts`, `clusterConnection.ts`):**
  - Uses system OpenSSH directly via `execFile`/`spawn` (never through a local shell, `--` option terminator before host alias, `sshConnection.ts:73-85,208-213`), wrapping remote commands in `sh -c <quoted>` (`57-59`) for non-POSIX login shells (`csh`/`tcsh`/`fish`).
  - Strips dangerous interactive config side effects via `SIDE_EFFECT_FREE_OPTIONS` (`ClearAllForwardings=yes`, `RemoteCommand=none`, `PermitLocalCommand=no`, `ForwardAgent=no`, `ForwardX11=no`, `31-37`) and blocks GUI askpass (`SSH_ASKPASS_REQUIRE=never`, `47`).
  - 3-stage connection flow (`clusterConnection.ts:164-296`): (1) reuse live `ControlMaster` across reloads/windows; (2) silent `BatchMode=yes` background start (`startMasterInBackground`, handling cross-window `already exists, disabling multiplexing` races and ProxyJump stderr drains, `sshConnection.ts:531-621`); (3) interactive transient VS Code terminal (`signInInTerminal`, `clusterConnection.ts:405-462`) so Duo/2FA/passwords/host-key prompts stay inside OpenSSH without credentials ever touching extension code.
  - Persists masters for `ControlPersist=2h` (`sshConnection.ts:93`), sends `true` keepalives every `4 min` (`96`, `clusterConnection.ts:286`), cleans stale `ECONNREFUSED` sockets safely (`sshConnection.ts:480-507`), and empirically probes shared mounts via an ephemeral `.scode-shared-check-<hex>` file (`380-423`).
- **Gaps for `C → A → B`:** No persistent headless daemon on Machine A (`C → A`), no non-shared-FS script staging or selective result pull-back (`A → B`), and explicit `win32` refusal (`assertSshControlMasterSupported`, `sshConnection.ts:50-54`).

### Probe 6 — Workspace Hygiene, Safety Invariants & Verified Bugs/Gaps (`#7, A6`)
- **Verified Safety Wins:** Private `0700` non-symlink UID-checked socket directory (`sshConnection.ts:145-163`), macOS 104-byte Unix socket length guard (`44,176`), broken-symlink check before creating `~/.ssh/config` (`sshConfigHosts.ts:82-92`), detached process-group kill `process.kill(-child.pid, 'SIGTERM')` (`sshConnection.ts:623-633`), `E2BIG`-safe `scancel`/`scontrol` chunking (`slurmService.ts:3804-3954`), `>100` task bulk confirmation (`extension.ts:2260-2274`), and `confirmJobCancel` dependent-stranding prompts even when `confirmCancelJob=false` (`extension.ts:2197-2230`).
- **Verified Bugs & Invariants to Harden Before Borrowing:**
  1. **Unquoted shell interpolations in `slurmService.ts`:** Unlike `submitJob` (`2951`), `buildScancelCommands` (`3895`), and `updateJobDependency` (`3512`), 7 call sites skip `quoteForShell`: `cancelJobByState` (`slurmService.ts:2766`: `` `scancel --state=${state} '${jobId}'` ``), `getJobDetails` (`2208,2214`), `getJobArrayInfo` (`2884`), `preCacheJobPaths` (`3098`), `getHistoryJobPaths` (`3144`), `getArrayThrottle` (`3187`), and `updateArrayThrottle` (`3242`). Local mode runs via `child_process.exec` (`83-84`).
  2. **Silent stale-file submission (`extension.ts:1764-1814`):** Missing `document.isDirty` check/prompt before `sbatch`.
  3. **Race in `SubmitScriptCache` (`slurmService.ts:2063-2065`):** Copies script during subsequent `getJobs()` poll instead of atomically before `sbatch` in `submitJob()`.
  4. **Orphan probe file risk on hard crash (`sshConnection.ts:402-422`):** `.scode-shared-check-<hex>` is unlinked in `finally`, which a `SIGKILL` could bypass.
  5. **`sacct -X` drops step-level `MaxRSS` (`slurmService.ts:3001,3018`):** Should query without `-X` and roll up `.batch`/`.0` `MaxRSS` onto the parent allocation row when auditing memory limits on physics runs.

### Probe 7 — Forkability, Extension Surface & Packaging (`A3, A4, A5`)
- **Clean Pure/UI Split:** Exactly `27` of `43` files (`9,537` of `15,514` LOC) have zero runtime `vscode` dependency. The only coupling in `slurmService.ts` is two compile-time-erased type annotations (`import { JobPathCache } from './jobPathCache'` and `SubmitScriptCache` at `slurmService.ts:5-6`), easily replaced with `import type` or minimal cache interfaces (`2` lines).
- **Zero Extension API:** `activate()` (`extension.ts:357-2179`) returns nothing (`undefined`), exposing no programmatic surface for other extensions or AI agents.
- **Testability:** `35` `node:test` suites (`7,413` LOC) run cleanly on stock Node 22 via `npm test` without launching VS Code; `slurmServiceRunner.test.ts` even enforces the invariant that every `SlurmService` method routes exclusively through the injected `SlurmCommandRunner`.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Recommended Strategy: **Borrow Pure Core (`S` Effort) + Optional Unmodified Companion Install**
Do **not** fork `sCode` into a multi-agent workbench — it is a single-purpose VS Code sidebar with zero agent/chat/media/graph infrastructure and no exported extension API. Instead:

1. **Borrow & Lift the Pure Zero-Dependency Core into `@physics-harness/slurm-mcp` (`S`, 1–3 days):**
   Lift these exact MIT files verbatim (zero runtime npm deps, zero `vscode` runtime imports):
   - **SSH Transport & Config:** `src/sshConnection.ts` (633 L), `src/sshConfigHosts.ts` (311 L), `src/shellQuote.ts` (9 L), `src/clusterLogs.ts` (124 L)
   - **Slurm CLI Engine & Parsers:** `src/slurmService.ts` (3,969 L — replace lines 5–6 with lightweight `JobPathCacheLike`/`SubmitScriptCacheLike` interfaces so `tsc` needs no `@types/vscode`), `src/jobDependencies.ts` (720 L), `src/jobCount.ts` (421 L), `src/fairShareRanking.ts` (235 L), `src/maintenanceWarning.ts` (82 L), `src/partitionDataStore.ts` (102 L), `src/partitionUsageRanking.ts` (95 L)
   - **Pre-Flight `#SBATCH` Static Analysis:** `src/slurmScriptOptions.ts` (272 L), `src/slurmScriptAnalysis.ts` (164 L), `src/partitionCompletion.ts` (239 L), `src/gpuTypeCompletion.ts` (207 L)
   - **Polling & Storage Primitives:** `src/deferredSave.ts` (52 L), `src/refreshGate.ts` (62 L)

2. **Surgical Additions Needed in Our Lifted Headless Slurm MCP / Daemon Adapter:**
   - **Hardening (1–2 hours):** Apply `quoteForShell` to the 7 unquoted `scontrol`/`scancel` calls (`slurmService.ts:2208,2214,2766,2884,3098,3144,3187,3242`); aggregate `.batch`/`.0` step `MaxRSS` in `getJobHistory` (`3001-3048`); snapshot submit scripts atomically *before* `sbatch` inside `submitJob()`.
   - **Physics `A → B` Capabilities (1–2 days):** Extend `submitJob` with `--export`/partition/time/GPU/array CLI overrides and stdin/remote-staged submission (`ssh ... "cat > ... && sbatch ..."`) when `!sharedFileSystem`; add `rsync`/`tar` selective artifact pull-back (fetching summary JSON/NPZ/plots while leaving TB-scale wavefunctions/checkpoints on cluster scratch); wrap `SlurmService` + `QueueDependencies` + `findGpuTypeProblems` + `readRemoteFileTail` as MCP tools (`slurm_submit`, `slurm_status`, `slurm_tail_log`, `slurm_partition_check`, `slurm_cancel_plan`, `slurm_fetch_artifacts`) consumable by Nimbalyst, Grove, Open-Walnut, or VS Code agents.
   - **Headless MFA Handling:** Replace `clusterConnection.ts`'s VS Code `createTerminal` MFA flow (`405-462`) with an interactive PTY/control-socket sign-in prompt surfaced by Machine A's daemon to Laptop C (preserving `sCode`'s zero-credential-exposure OpenSSH `ControlMaster` pattern).

3. **Zero-Fork Companion Usage / Upstream Seams:**
   - Human researchers using VS Code or Remote-SSH can install `DhimitriosDuka.slurm-cluster-manager` directly from Marketplace / Open VSX alongside an AI harness for live sidebar queue monitoring and `#SBATCH` IntelliSense with zero maintenance cost.
   - **Rebase Risk if Forking the Extension:** Low-to-moderate (`S`–`M`) if only exposing an `activate()` API return object in `src/extension.ts:2178` (clean 20-line seam returning `{ slurmService, clusterConnection, partitionDataStore, clusterFileSystem }`), higher if modifying the monolithic `src/extension.ts` (2,463 L) or `src/slurmService.ts` (3,969 L) heavily. Upstream PRs adding an `activate()` API export, `document.isDirty` pre-submit save prompt, and the 7 `quoteForShell` fixes would benefit the whole ecosystem.
