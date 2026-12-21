# Repo Audit: `ju-pixel/clusterpilot`

- **URL:** https://github.com/ju-pixel/clusterpilot
- **Audited Commit:** `e987518` (2026-09-08, `v0.7.6`)
- **Verified License:** MIT License (`LICENSE:1-21`, `pyproject.toml:10`, `recipe/meta.yaml:44`) — zero copyleft or commercial-watermark dependencies
- **Track:** `Tier-1` — `Track G: Hardened HPC / Slurm / SSH Runners & Physics Safety Runtimes`
- **Primary Stack:** Python 3.9+ (`textual`, `aiosqlite`, `httpx`, `anthropic`, `openai`, system `ssh`/`rsync`) + optional hosted stack (FastAPI + SQLAlchemy/PostgreSQL + React 19/Vite/Clerk)
- **Strategic Verdict:** **BORROW MODULE / PATTERN**
- **Customization Effort:** **S** (1–2 days to lift/wrap core zero-TUI HPC modules into a headless CLI/MCP runner and patch 5 surgical bugs)

---

## 1. Executive Verdict

ClusterPilot is a battle-tested, MIT-licensed HPC/SLURM job manager built by a computational physics PhD student (Julia Frank) for real Julia/Python runs on Alliance Canada (DRAC, Trillium), Grex, and generic SLURM clusters. Its lower layers—SSH ControlMaster multiplexing with fail-fast `BatchMode=yes`, allowlist/blocklist `rsync`, versioned `sinfo`/`module avail`/`sacctmgr` probing, login-node depot pre-warming for air-gapped compute nodes, CSV/TSV parameter tables, a 14-check deterministic SLURM validator, and an async `PollDaemon` that measures live TRES billing-hours even when `slurmdbd`/`sacct` is down—are remarkably clean, offline-tested (1,052 unit tests), and completely free of Textual UI imports.

Hard walls prevent using ClusterPilot directly as an autonomous physics harness backbone or black-box agent tool: it is strictly a human-driven TUI + single-shot script generator with no coding-agent integration (no MCP/ACP, no headless `clusterpilot submit` CLI, no chat/conversation tree, no knowledge graph, and no scientific plot/HDF5/observable verification). Crucially, the end-to-end submission pipeline (`sanitise → mkdir → rsync → preflight → sbatch → DB insert`) is trapped inside the Textual widget `SubmitView._do_submit` (`clusterpilot/tui/submit.py:1465-1722`), and the hosted web dashboard is read-only. **Takeaway:** Do not fork ClusterPilot as an agent workbench; **borrow its zero-TUI HPC runtime modules** (`ssh/`, `cluster/`, `jobs/validate.py`, `jobs/params_table.py`, `jobs/preflight.py`, `jobs/env_detect.py`, `jobs/daemon.py`, `db.py`) as the core of a Track G SLURM runner/MCP server, patching the concrete bugs cataloged in Section 4.

---

## 2. Verified Architecture & Code Map

```text
ju-pixel/clusterpilot/
├── clusterpilot/                  # Installable PyPI package (~11.8k LOC; sdist-whitelisted)
│   ├── __main__.py                # CLI: init | daemon run|install | backfill | default TUI (lines 20-81)
│   ├── config.py                  # TOML loader, cluster_type inference, upload/download excludes
│   ├── paths.py                   # CLUSTERPILOT_HOME profile relocation (config, DB, cache, systemd)
│   ├── db.py                      # aiosqlite schema (jobs + generations), migrations, accounting
│   ├── ssh/
│   │   ├── connection.py          # ControlMaster check/open/close, async BatchMode run_remote, rm -rf
│   │   └── rsync.py               # Async rsync upload/download, allowlist/blocklist filters, ignore file
│   ├── cluster/
│   │   ├── probe.py               # Concurrent sinfo/module/sacctmgr/$SCRATCH probe + v2 24h JSON cache
│   │   └── slurm.py               # sbatch, squeue/sacct array aggregator, seff, TRES accounting/alloc
│   ├── jobs/
│   │   ├── ai_gen.py              # Single-shot LLM script streaming (Anthropic, NDJSON proxy, OpenAI/Ollama)
│   │   ├── validate.py            # 14 deterministic pre-submit checks + bash -n (1,510 LOC, pure)
│   │   ├── params_table.py        # CSV/TSV sweep parser + deterministic awk/cut bash reader
│   │   ├── env_detect.py          # Static Julia (using/import/include) & Python import analyzer
│   │   ├── preflight.py           # Login-node Julia/Python depot pre-warming + CUDA LocalPreferences.toml
│   │   ├── daemon.py              # PollDaemon (async loop, download retry, ntfy, hosted sync, systemd)
│   │   ├── backfill.py            # One-shot batched sacct accounting recovery
│   │   ├── fieldnotes.py          # Opt-in subprocess bridge to local `fieldnotes log --manifest`
│   │   └── sync.py                # Best-effort httpx sync to hosted FastAPI backend
│   ├── notify/ntfy.py             # Async HTTP POST notifications (ntfy.sh or custom webhook)
│   └── tui/                       # Textual UI (only layer importing `textual`)
│       ├── app.py                 # ClusterPilotApp (F1/F2/F3/F9), embedded PollDaemon, suspend() SSH auth
│       ├── jobs.py                # F1 JobsView (queue, live 5s tail, smart array task cycling, OSC 52 copy)
│       ├── submit.py              # F2 SubmitView (form, generation, $EDITOR re-validation, _do_submit)
│       ├── config_view.py         # F9 ConfigView + $EDITOR reload + cloud allowance/topic display
│       └── widgets/               # ConfirmScreen modal (Cancel default) & FileExplorer DirectoryTree
├── api/                           # Hosted FastAPI + async SQLAlchemy/PostgreSQL + Alembic + Stripe/Clerk
├── dashboard/                     # Read-only React 19 + Vite + Clerk SPA (Jobs, JobDetail, Notifications, Account)
├── proxy/                         # Legacy standalone beta Anthropic proxy (env-var token list)
├── frontend/                      # Marketing/docs/blog site (React 18 + Vite SSR)
└── tests/                         # 1,052 offline pytest unit tests (+ 70 in api/tests/)
```

**Core Subsystem Entry Points (Exact Citations):**
- **Backend & Storage/DB:** Local SQLite (`~/.local/share/clusterpilot/jobs.db`) via `aiosqlite` in `clusterpilot/db.py:35-238` (`jobs` + `generations` tables, additive `ALTER TABLE` migrations). Hosted multi-machine mirror in `api/app/models.py:105-156` (PostgreSQL `jobs` upserted by `(user_id, slurm_job_id, cluster_name)` via `api/app/routes/jobs.py:57-86`).
- **Agent / LLM Runtime:** Single-shot streaming script generator in `clusterpilot/jobs/ai_gen.py:133-424` (Anthropic SDK, hosted NDJSON `/proxy/generate-stream` in `api/app/routes/proxy.py:279-402`, OpenAI/Ollama SDK). Zero multi-turn agent loop, tool calling, MCP, or ACP runtime.
- **UI / Windowing:** Keyboard-driven Textual TUI in `clusterpilot/tui/app.py:186-1058` (`F1` Jobs, `F2` Submit, `F3` `FileExplorer` sidebar, `F9` Config); read-only React SPA in `dashboard/src/App.jsx:20-287`, `dashboard/src/pages/JobsPage.jsx:64-226`, `dashboard/src/pages/JobDetailPage.jsx:69-185`.
- **Remote / HPC Control:** ControlMaster socket lifecycle in `clusterpilot/ssh/connection.py:24-147`, rsync transport in `clusterpilot/ssh/rsync.py:15-219`, cluster probe in `clusterpilot/cluster/probe.py:103-392`, SLURM state/accounting in `clusterpilot/cluster/slurm.py:64-989`, and background polling/systemd installer in `clusterpilot/jobs/daemon.py:90-982`.
- **Extension / Integration Seams:** Decoupled local CLI handoff to Fieldnotes (`clusterpilot/jobs/fieldnotes.py:41-122`), HTTP push sync (`clusterpilot/jobs/sync.py:175-265`), ntfy webhook (`clusterpilot/notify/ntfy.py:20-51`), and `CLUSTERPILOT_HOME` multi-profile isolation (`clusterpilot/paths.py:29-85`).

---

## 3. Rubric Scorecard (Code-Cited)

Scale: `0` Absent/Hostile · `1` Stub/Broken · `2` Basic/Brittle · `3` Solid General Baseline · `4` Strong Research-Ready · `5` Reference-Grade · `N/A` Out of scope for single-purpose HPC runner.

| Axis | Score | Code-Cited Justification |
| :--- | :---: | :--- |
| **#1 Model / Agent Agnosticism** | **2** | Supports Anthropic, OpenAI, Ollama, and OpenAI-compatible `api_base_url` (`clusterpilot/jobs/ai_gen.py:209-226, 398-424`) for one-shot script generation, but adapts **zero** external agent platforms (no Claude Code/Codex/OpenCode/Gemini CLI/ACP/MCP), hardcodes `_OPUS_MODEL = "claude-opus-5"` on the `HARDER JOB` switch (`clusterpilot/tui/submit.py:155, 1206-1210`), restricts hosted proxy to Anthropic (`clusterpilot/config.py:272`), and omits `stop_reason` capture in `_stream_openai` (`clusterpilot/jobs/ai_gen.py:417-423`). |
| **#2 Simulation / Experiment Run Tracker** | **4** | Strong HPC job & array lifecycle tracker: `jobs` SQLite DB (`clusterpilot/db.py:35-85`), `squeue`→`sacct` array aggregation (`5R/27PD`, `clusterpilot/cluster/slurm.py:190-280`), `seff` efficiency (`slurm.py:576-620`), dual-provenance core/GPU/billing-hour tracking (`'sacct'` vs live-integrated `'measured'`, `db.py:389-440`, `daemon.py:512-579`), `backfill` (`jobs/backfill.py:51-164`), and `params.json` handoff to Fieldnotes (`jobs/fieldnotes.py:41-122`). Lacks scientific observable/metric comparison or convergence plots (delegated to Fieldnotes). |
| **#3 Subagents Tracker** | **N/A** | Out of scope: single-purpose SLURM workflow runner with no LLM subagent hierarchy or git worktree orchestration. (Parallel SLURM job-array tracking and non-blocking remote compute waits are credited under `#2`, `#8`, and `A2`.) |
| **#4 Side Chat / Tree** | **N/A** | Out of scope: stateless single-turn form-to-script generation (`clusterpilot/jobs/ai_gen.py:244, 410-413`) with no chat interface or conversation history. |
| **#5 File Explorer & Scientific Media** | **2** | Ships a toggleable `F3` local `FileExplorer` (`DirectoryTree` + recent paths + `PathSuggester`, `clusterpilot/tui/widgets/file_explorer.py:82-155`), syntax-colored SLURM script viewer (`tui/submit.py:380-403`), live `RichLog` output tail (`tui/jobs.py:485-520`), and `$EDITOR` external handoff (`tui/submit.py:1738-1765`). Zero scientific media/data viewers (no plots, HDF5/JLD2/NPZ/Parquet, LaTeX, or Markdown). |
| **#6 Knowledge Graph / Lineage** | **N/A** | Out of scope: flat per-job SQLite table with no experiment DAG, parent-child edges, or note graph; intentionally delegates scientific provenance to external `fieldnotes` CLI via `params.json` (`clusterpilot/jobs/fieldnotes.py:13-22`) and `fieldnotes_run_id` (`api/app/models.py:146`). |
| **#7 Workspace File Hygiene & GC** | **3** | Strong isolation and filtering: per-job remote dirs (`$SCRATCH/<job_name>`) and local staging (`<project>/clusterpilot_jobs/<job_name>`), timestamp deduplication (`tui/submit.py:1497-1506`), global `upload_excludes` (`.git/`, `.julia/`, `*.h5`, `*.jld2`, media) + `.clusterpilotignore` + Julia `Project.toml` allowlist (`--prune-empty-dirs`, `ssh/rsync.py:61-95`, `tui/submit.py:232-277`), `download_excludes` skipping source dirs (`config.py:193-204`), and `[C] CLEAN REMOTE` (`tui/jobs.py:764-803`). Docked because `remove_remote_dir`'s `"clusterpilot_jobs"` substring guard (`ssh/connection.py:158`) breaks cleanup on `/scratch/<user>/` paths and there is no local GC/soft-trash. |
| **#8 Physics-Specific Capabilities** | **4** | Purpose-built for computational physics HPC: live `sinfo`/`module avail julia|python`/`sacctmgr`/`$SCRATCH` probe with MIG slice discovery (`cluster/probe.py:140-252`), DRAC/Trillium/Grex quirks (`jobs/ai_gen.py:451-581`), login-node pre-warming + CUDA.jl `LocalPreferences.toml` (`jobs/preflight.py:94-241`), static Julia `include()`/`using` + GPU-library detection (`jobs/env_detect.py:105-185`, `ai_gen.py:1129-1142`), deterministic CSV/TSV parameter sweeps (`jobs/params_table.py:83-192`), 14 deterministic pre-submit checks (`jobs/validate.py:173-1510`), and per-task `nvidia-smi` sampling (`ai_gen.py:776-788`). Does not parse physics observables or numerical convergence criteria. |
| **A1 Workbench UI/UX** | **3** | Crisp keyboard-first Textual TUI with contextual `HintBar`, tab-aware `StatusBar`, OSC 52 SSH-safe log copy (`tui/jobs.py:523-548`), `ConfirmScreen` defaulting focus to Cancel (`tui/widgets/confirm.py:50-51`), post-`$EDITOR` form back-population & re-validation (`tui/submit.py:1346-1454`), and visibility-aware cursor-paged web dashboard (`dashboard/src/useJobs.js:47-90`). Docked for fixed 2-column layout (no split/dockable panes), unescaped Rich markup in `tui/jobs.py:519,700,758`, manual `RSYNC` not updating `synced` in DB (`tui/jobs.py:557-588`), and unsplit `$EDITOR` (`tui/submit.py:1751`). |
| **A2 Remote Control & HPC Execution** | **4** | Directly nails Machine A → B ControlMaster multiplexing (`ControlPersist=4h`, `ServerAliveInterval=60`, `BatchMode=yes`, `ssh/connection.py:62-147`), non-blocking `PollDaemon` (embedded / foreground / `systemd --user`, `jobs/daemon.py:90-156, 900-982`), selective `rsync` pull-back + partial-array recovery (`daemon.py:396-399, 472-489`), `ntfy.sh` push alerts, and multi-machine read-only cloud dashboard (`api/`, `dashboard/`). Docked for `poll_once()` early-return bug blocking retries (`daemon.py:138-155`), silent socket-expiry with no ntfy alert (`daemon.py:204-210`), read-only web UI (no remote submit/cancel from Laptop C), and Linux-only systemd installer. |
| **A3 Forkability & Modularity** | **4** | Clean ~11.8k LOC Python package with zero `textual` imports outside `clusterpilot/tui/` (verified across entire tree) and 1,052 offline unit tests (`tests/`). Well-factored dataclasses and pure parsers (`validate.py`, `params_table.py`, `env_detect.py`, `probe.py`, `slurm.py`). Main modularity seam to fix: submission orchestration (`_do_submit`, `_sanitise_script`, `_upload_includes`) lives inside `clusterpilot/tui/submit.py` instead of a headless `jobs/submit.py` module. |
| **A4 Extension Surface** | **2** | No MCP server, no ACP adapter, no plugin registry, and no headless CLI subcommands for `submit`/`status`/`cancel`/`sync` (`clusterpilot/__main__.py:32-80`). Redeemable via clean importable Python submodules, the `params.json` + CLI subprocess hook (`jobs/fieldnotes.py:41-122`), HTTP `POST /jobs` sync (`jobs/sync.py:175-265`), and custom `ntfy_server` webhooks. |
| **A5 License & Packaging** | **5** | Pure MIT License (`LICENSE:1-21`); clean permissive dependencies (`pyproject.toml:22-29`, `dashboard/package.json:12-18`, `api/requirements.txt:1-14`); strict `hatchling` sdist whitelist keeping SaaS code and secrets out of PyPI releases (`pyproject.toml:48-58`); PyPI + conda-forge (`recipe/meta.yaml`, though recipe lags at `0.1.3`); `CLUSTERPILOT_HOME` profile isolation (`paths.py:29-85`). |
| **A6 Safety Invariants** | **4** | Standout HPC guardrails: 14-check blocking pre-submit validator (`jobs/validate.py:173-1510`), `max_tokens` truncation refusal (`jobs/ai_gen.py:111-117`, `tui/submit.py:1322-1332`), fail-fast `BatchMode=yes` + timeout process reaping (`ssh/connection.py:124-136`), non-`--delete` rsync downloads (`ssh/rsync.py:133`), `ServiceExistsError` systemd hijack protection (`jobs/daemon.py:962-979`), and honest `NULL`-vs-`0` / `sacct`-vs-`measured` accounting (`db.py:62-78`). Docked for unquoted SSH path interpolation in `cluster/slurm.py`, broken `clusterpilot_jobs` guard on `/scratch/$USER/` (`ssh/connection.py:158`), `poll_once()` retry bug, and missing OpenAI `stop_reason` truncation check. |

---

## 4. Source-Code Probe Findings

### 4.1 Remote Control, SSH ControlMaster, `rsync` & Non-Blocking Poll Daemon (Phase 1 Core Question — `#2`, `#8`, `A2`)
- **ControlMaster MFA-safe architecture (`clusterpilot/ssh/connection.py:24-147`):** Uses system `ssh` with `_CONTROL_PATH = ~/.ssh/cm_%h_%p_%r` without mutating `~/.ssh/config`. Initial auth runs interactively inside `ClusterPilotApp.ensure_connected()` via `with self.suspend(): open_connection(...)` (`clusterpilot/tui/app.py:916-944`), passing `ControlMaster=auto`, `ControlPersist=4h`, `ServerAliveInterval=60`, `-N` (`connection.py:72-83`). Every background command (`run_remote`, `rsync`) strictly passes `-o ControlMaster=no -o BatchMode=yes` (`connection.py:124-125`, `rsync.py:18`) and enforces `asyncio.wait_for` with `proc.kill()` + reap (`connection.py:132-136`, `rsync.py:208-212`). Result: sub-second multiplexed RPCs that **never hang** on expired MFA/password prompts.
- **Selective `rsync` transport (`clusterpilot/ssh/rsync.py:61-219`, `clusterpilot/tui/submit.py:232-318`):**
  - *Upload:* Merges global `upload_excludes` (skipping `.git/`, `.julia/`, `*.h5`, `*.jld2`, plots/media — `config.py:165-189`) with per-project `.clusterpilotignore` (and legacy `.clusterpilot_ignore`, `rsync.py:28-58`). For Julia projects (`Project.toml` present), switches to **allowlist mode** (`Project.toml`, `Manifest.toml`, `src/***`, driver script, plus statically detected `include()` files from `env_detect.py:135-168`) using `--exclude ... --include '*/' --include ... --exclude '*' --prune-empty-dirs` (`rsync.py:148-166`). Extra files and parameter tables are uploaded separately via `upload_file`, bypassing ignore rules after one batched `mkdir -p` (`tui/submit.py:220-229, 1574-1616`).
  - *Download:* Pulls remote working dir to `local_dir/results/` with `download_excludes` skipping uploaded source trees (`src/`, `scripts/`, `*.toml`, `*.sh` — `config.py:193-204`) and **never passes `--delete`** (`rsync.py:133`).
- **Non-blocking `PollDaemon` & real-world HPC resilience (`clusterpilot/jobs/daemon.py:90-982`, `clusterpilot/cluster/slurm.py:190-989`):**
  - Runs in three modes: embedded TUI asyncio task (`tui/app.py:946-951`), foreground CLI (`clusterpilot daemon run`), or profile-isolated `systemd --user` service (`daemon.py:900-982`, no macOS `launchd` installer).
  - Handles multi-task SLURM job arrays rigorously: parses compressed `squeue`/`sacct` task specs (`123_[5-31,40%5]`, `slurm.py:356-449`), aggregates severity worst-first (`FAILED > OUT_OF_MEMORY > TIMEOUT > NODE_FAIL > CANCELLED`, `slurm.py:31-33, 190-212`), recovers partial results from mixed arrays (`daemon.py:396-399, 472-489`), and captures true routed partitions from `squeue` (`daemon.py:257-262`).
  - **Clever `slurmdbd`-outage fallback (`daemon.py:512-579`, `slurm.py:911-989`):** Because Alliance login nodes frequently lose `sacct`/`slurmdbd` connectivity, the daemon queries `squeue -O tres-alloc:200` (with explicit width-truncation rejection at `len(line) >= 200`, `slurm.py:947-955`) and integrates `running_tasks * elapsed` across poll cycles into `core_seconds`, `gpu_seconds`, and SLURM `billing_seconds` tagged `accounting_source = 'measured'`, later upgradeable to `'sacct'` via `clusterpilot backfill` (`jobs/backfill.py:51-164`).
- **Concrete bugs & hard limits discovered in the daemon/SSH layer:**
  1. **Download-retry dead-code bug (`clusterpilot/jobs/daemon.py:136-155`):** `poll_once()` executes `if not jobs: return` at lines 138–139 *before* reaching `await self._retry_downloads()` at line 155. Once the last active job transitions to `COMPLETED` and its initial rsync fails, `get_active_jobs()` returns `[]`, so `_retry_downloads()` **never executes** until another unrelated job is submitted! (Missed by `tests/test_download_retry.py:123`, which invokes `daemon._retry_downloads()` directly instead of `poll_once()`.)
  2. **Silent headless socket expiry (`clusterpilot/jobs/daemon.py:204-210`):** After `ControlPersist=4h` expires (or VPN/MFA drops), a headless `systemd` daemon logs a warning and skips polling indefinitely without sending an `ntfy` alert or attempting non-MFA key reconnect.
  3. **Synchronous `is_connected()` inside async loops (`clusterpilot/ssh/connection.py:48-59`, `daemon.py:174, 204`):** Calls blocking `subprocess.run(["ssh", "-O", "check", ...])` directly on the asyncio event loop.
  4. **Concurrent shared `aiosqlite.Connection` commits (`clusterpilot/jobs/daemon.py:212-215`):** `asyncio.gather(*[self._poll_job(db, profile, job) for job in jobs])` shares one `db` connection across coroutines performing multi-statement writes (`update_status`, `accumulate_reserved`, `update_accounting`), risking interleaved transaction commits.
  5. **Permanent `sacct` outage stall (`clusterpilot/cluster/slurm.py:227-253`, `daemon.py:235-237`):** On a cluster where `sacct` is permanently disabled, once a job leaves `squeue`, `query_status()` returns `None` forever (no `scontrol show job` or completion-sentinel fallback).
  6. **Read-only remote dashboard (`dashboard/src/pages/JobDetailPage.jsx:69-185`, `api/app/routes/jobs.py:15-86`):** Laptop C can view synced status, scripts, accounting, and 500-line/32KB clipped log tails (`daemon.py:843-878`) via `cp-` token sync, but cannot submit, cancel, rsync, or stream live interactive logs back to Machine A.

### 4.2 Deterministic Physics/HPC Safety Runtime (`#8`, `A6`)
- **14-check deterministic SLURM validator (`clusterpilot/jobs/validate.py:173-1510`):** Arguably the strongest borrowable artifact in the entire repo. Compares emitted script directives/body against `SubmitIntent` + live probe data with typed `Finding(check, severity, message, line)`:
  - Blocks: missing `shebang`, `bash -n` syntax failures (temp file cleaned in `finally`), miscased `#sbatch`, `array-missing`/`array-mismatch` vs `ARRAY` or parameter table row count, `gpu-size` MIG/card mismatch, `walltime-over-partition`, `account-walltime` (`sacctmgr` MaxWall), per-node `resources` (CPUs, `ntasks-per-node * cpus-per-task`, `--mem`, `--mem-per-cpu`), `trillium` site-policy violations (`--mem`, `--gres`, `--gpus`, `--partition`, `>24h`, non-`{1,4}` `--gpus-per-node`, writes outside `$SCRATCH`), `driver-not-uploaded`, `params-reader-missing`/`params-reader-competing`, and `stdbuf`/`LD_PRELOAD` (which breaks CUDA `ptxas` via `GLIBC_ABI_DT_RELR` on Alliance clusters).
  - Warns: `gpu-count` (single-task requesting whole-node GPU inventory), `params-column-shadowed`, unoffered GPU type, and `truncated` heuristic (`_has_unterminated_quote` + trailing operator + missing newline).
  - *Minor validator edge cases found:* `_check_resources` (`validate.py:990-996`) multiplies `--mem-per-cpu` only by `cpus_per_task`, ignoring `ntasks-per-node`; `_check_walltime`/`_check_resources` validate against `intent.partition_name` rather than checking if a hand-edited `--partition=` directive switched partitions.
- **Login-node depot pre-warming (`clusterpilot/jobs/preflight.py:49-278`):** Solves air-gapped HPC compute nodes cleanly—runs `Pkg.instantiate()` (writing `LocalPreferences.toml` with `local_toolkit = true` for `CUDA_Runtime_jll` without clobbering user files, lines `224-240`) or `pip install --user` onto NFS-shared `$HOME` before `sbatch`, with an 1800s cold-warm timeout and `preflight.log` persistence on failure (`tui/submit.py:1650-1661`).
- **Deterministic parameter tables (`clusterpilot/jobs/params_table.py:83-260`):** Validates CSV/TSV headers as safe shell identifiers excluding reserved vars (`PATH`, `LD_PRELOAD`, `SLURM_*`), refuses quoted cells that `cut` would misread, renders one exact `awk`/`cut` bash reader handling CRLF and interior blank lines, and `validate.py:1282-1367` verifies the rendered block survived LLM generation verbatim without competing `case`/array mappings.

### 4.3 Data Model, Run Cards & Metric Coupling (`#2`, `#6`, `#8a`)
- **Storage schema (`clusterpilot/db.py:35-168`):** Flat SQLite tables (`jobs`, `generations`) with no foreign keys, no `parent_id`, no experiment DAG, and no layout coordinates. Strictly an opaque SQLite operational store for SLURM jobs—not git-diffable plain text.
- **Run representation & metric coupling:** Run views (`tui/jobs.py:163-201`, `dashboard/src/pages/JobsPage.jsx:128-198`, `JobDetailPage.jsx:27-170`) display SLURM operational telemetry (status, array breakdown `5R/27PD`, exit-code diagnosis, `seff` CPU/mem efficiency, core/GPU/billing hours with `'sacct'`/`'measured'` provenance, script, and log tail). Zero ML scalar red/green lock-in, but also zero scientific observable plots, convergence/tolerance checks, or cross-run comparison tables. Scientific run metadata is explicitly delegated via `params.json` / `run.json` manifests to `fieldnotes` (`jobs/fieldnotes.py:13-22, 41-122`).

### 4.4 Agent Protocol, LLM Prompting & Chat Tree (`#1`, `#3`, `#4`)
- **Single-shot stateless LLM wrapper (`clusterpilot/jobs/ai_gen.py:133-424`):** Builds a cluster-aware system prompt (`_build_system_prompt`, lines `428-977`) and sends a single `[user: description]` message. No chat history, no branching/forking, no Anthropic prompt-caching (`cache_control`), and no agent/tool loop.
- **Provider asymmetries found:**
  - `_stream_openai` (`ai_gen.py:417-424`) never reads `chunk.choices[0].finish_reason`, so `ApiUsage.truncated` (`ai_gen.py:111-117`) fails to block truncated scripts generated via OpenAI or Ollama.
  - `HARDER JOB` switch unconditionally overrides model to `_OPUS_MODEL = "claude-opus-5"` (`tui/submit.py:155, 1206-1210`), even if `provider` is `openai` or `ollama`.
  - Hosted proxy streaming (`api/app/routes/proxy.py:279-402`) uses `application/x-ndjson` with `X-Accel-Buffering: no` specifically to work around Fly.io buffering `text/event-stream` (`ai_gen.py:16-22, 296-395`)—a genuinely useful deployment pattern to note.

### 4.5 Workbench UI/UX, Editing & File Hygiene Bugs (`#5`, `#7`, `A1`, `A6`)
- **Thoughtful TUI details:** Contextual `HintBar` + `StatusBar` (`tui/app.py:73-184`), OSC 52 clipboard log copy that works over SSH (`tui/jobs.py:523-548`), `ConfirmScreen` with Cancel focused by default (`tui/widgets/confirm.py:50-51`), array-aware `TAIL` (running tasks) vs `LOG` (finished tasks) cycling with 30s TTL (`tui/jobs.py:394-454`), and `$EDITOR` script editing that back-populates `--array`/GPU size and re-runs `validate_script` (`tui/submit.py:1346-1454, 1738-1765`).
- **Concrete bugs found in TUI & Hygiene paths:**
  1. **Unescaped Rich markup in live logs (`clusterpilot/tui/jobs.py:229, 519, 700, 758`):** `RichLog(markup=True)` receives raw `f"[{color}]{line}[/]"` without `rich.markup.escape(line)` (unlike `tui/submit.py:390` which properly escapes scripts). Julia/Python tracebacks or array output containing `[1, 2]` or `[/]` will strip tokens or raise `MarkupError`.
  2. **Manual `RSYNC` fails to mark `synced=1` (`clusterpilot/tui/jobs.py:557-588`):** `_do_rsync` downloads files and logs to Fieldnotes, but never updates `jobs.synced` in SQLite—leaving the job showing `SYNCED no` and eligible for duplicate retry attempts.
  3. **Broken remote-cleanup safety guard on standard `/scratch/$USER/` paths (`clusterpilot/ssh/connection.py:158-163` vs `README.md:180`, `config.py:103-105`):** `remove_remote_dir` refuses any path lacking `"clusterpilot_jobs"`, which breaks `[C] CLEAN REMOTE` whenever `scratch = "/scratch/<user>"` (the exact Narval example in `README.md:180`). Conversely, `"clusterpilot_jobs" in path` neither blocks `..` traversal nor prevents deleting the parent `~/clusterpilot_jobs` directory itself.
  4. **Unquoted SSH command arguments (`clusterpilot/cluster/slurm.py:82-84, 474, 489, 520, 550`, `tui/submit.py:229, 1526`):** `cd {working_dir} && sbatch {remote_script_path}`, `mkdir -p {remote_dir}`, `tail -n {n_lines} {remote_log_path}`, and `ls -1 {pattern}` interpolate paths without `shlex.quote` (unlike `preflight.py` and `remove_remote_dir`), fragile to spaces or shell metacharacters.
  5. **Minor UX papercuts:** `$EDITOR` invoked as `[editor, path]` without `shlex.split` (`tui/submit.py:1751`, `tui/config_view.py:203`, breaking `EDITOR="code --wait"`); `recent_paths.json` hardcodes `Path.home()` bypassing `CLUSTERPILOT_HOME` (`tui/widgets/file_explorer.py:14`); repeat submissions within the same minute collide on `-%m%d-%H%M` (`tui/submit.py:1498-1500`); `_extract()` in `tui/submit.py:406-410` only checks `--directive=` substring instead of reusing `validate.py:_directive_value`.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Recommended Strategy: **BORROW MODULE / PATTERN** (Effort: **S**)

Do **not** fork the full ClusterPilot monorepo (`api/`, `dashboard/`, `frontend/`, `proxy/`, `tui/`) if building a physics auto-research harness. Instead, lift its pure, MIT-licensed, zero-TUI HPC runtime modules into a focused Track G SLURM runner / MCP server package (~5.7k LOC total), or vendor them cleanly alongside a small headless `submit_job()` orchestrator.

#### Exact Modules Worth Lifting Directly
1. `clusterpilot/jobs/validate.py` (1,510 LOC) — Drop-in 14-check deterministic SLURM pre-submit validator (`validate_script`, `SubmitIntent`, `Finding`, `read_script_requests`). Fix `--mem-per-cpu * ntasks-per-node` at `validate.py:990-996`.
2. `clusterpilot/cluster/slurm.py` (989 LOC) — Battle-tested `sbatch` error extraction, `squeue`/`sacct` array task aggregation (`_task_indices`, `aggregate`, `format_summary`), `seff` parsing, `sacct` TRES parsing (`_tres_gpus`), and live `squeue` `tres-alloc:200` allocation lookup. Add `shlex.quote` (handling `~/` expansion safely) on remote paths.
3. `clusterpilot/cluster/probe.py` (428 LOC) — Concurrent cluster discovery (`sinfo`, `module avail`, `sacctmgr`, `$SCRATCH`) with versioned 24h JSON cache and multi-MIG GRES parsing (`_parse_gres`), plus live `fetch_availability`.
4. `clusterpilot/ssh/connection.py` (163 LOC) & `clusterpilot/ssh/rsync.py` (219 LOC) — ControlMaster (`BatchMode=yes`, `ControlMaster=no`) async subprocess wrappers + allowlist/blocklist `--prune-empty-dirs` rsync + `.clusterpilotignore` loader. Make `is_connected` async (`create_subprocess_exec`), quote `_CONTROL_PATH` in `_SSH_TRANSPORT`, and replace the `"clusterpilot_jobs"` substring guard in `remove_remote_dir` with canonical prefix-under-configured-`scratch` validation + `..` rejection.
5. `clusterpilot/jobs/params_table.py` (260 LOC) — Structured CSV/TSV sweep loader + verbatim bash reader generator paired with `validate.py`'s verbatim verification check.
6. `clusterpilot/jobs/preflight.py` (278 LOC) & `clusterpilot/jobs/env_detect.py` (237 LOC) — Static Julia `include()`/import & Python import analyzer + login-node offline depot warming (`LocalPreferences.toml` CUDA.jl fix + `pip install --user`).
7. `clusterpilot/jobs/daemon.py` (982 LOC) & `clusterpilot/db.py` (704 LOC) — Non-blocking poll loop with `sacct`-vs-`measured` TRES accounting, partial-array sync, bounded download retries, and profile-isolated `systemd --user` installer. **Must-fix patches on adoption:** move `await self._retry_downloads()` before the `if not jobs: return` early exit (`daemon.py:138-155`), add an alert hook when `is_connected()` fails (`daemon.py:204-210`), and avoid sharing one `aiosqlite.Connection` across concurrent `asyncio.gather` commits (`daemon.py:212-215`).

#### If Extending Without Forking (Plugin / Wrapper Seams)
- **As a Python library:** `pip install clusterpilot` exposes all non-TUI modules cleanly (zero `textual` imports when importing `clusterpilot.ssh`, `clusterpilot.cluster`, `clusterpilot.jobs.*`, `clusterpilot.db`), though it pulls `textual`/`anthropic`/`openai` into your virtualenv and still requires writing a ~120-line headless `submit_job()` wrapper (since `SubmitView._do_submit` is coupled to Textual inputs in `clusterpilot/tui/submit.py:1465-1722`).
- **Via the Fieldnotes manifest bridge (`clusterpilot/jobs/fieldnotes.py:41-122`):** Any external experiment tracker or knowledge graph can drop a compatible `fieldnotes` shim on `PATH` (or adopt the exact `params.json` + `.fieldnotes-logged` sentinel pattern) to ingest completed HPC runs automatically after rsync completes.

#### If Performing a Surgical Fork (Effort: **S–M**, Low Rebase Risk)
- **Files to touch:** Extract pure upload/sanitise/submit orchestration from `clusterpilot/tui/submit.py:220-343, 413-462, 1465-1722` into `clusterpilot/jobs/submit.py`; add headless CLI subcommands (`submit`, `status`, `cancel`, `sync`, `probe`, `validate`) and an MCP server module (`clusterpilot/mcp_server.py`) in `clusterpilot/__main__.py`; fix the 5 bugs in `daemon.py:138`, `connection.py:158`, `slurm.py` quoting, `tui/jobs.py:519,557`, and `ai_gen.py:417`.
- **Rebase risk:** Low-to-moderate—active single-maintainer repo (frequent bug-batch releases like `v0.7.5` → `v0.7.6` in a week), so keeping new headless/MCP entry points in additive modules (`jobs/submit.py`, `mcp_server.py`) minimizes upstream merge conflicts.
