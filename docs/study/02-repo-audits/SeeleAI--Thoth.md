# Audit Report: `SeeleAI/Thoth`

- **URL:** https://github.com/SeeleAI/Thoth
- **Audited Commit:** `e74c6e0` (2026-06-15, tag: `thoth-plugin-final-archive`, v0.4.3)
- **Verified License:** MIT (`LICENSE:1-21`; all 157 frontend lockfile deps and all Python deps verified permissive — zero commercial/watermark traps)
- **Track:** Tier-2 — Physics / Formal Math / Governance Micro-Gems
- **Primary Stack:** Python 3.9+ (`thoth/`: FastAPI, Uvicorn, Textual/Rich, DuckDB, SQLite, PyYAML, jsonschema, psutil, nvidia-ml-py) + Vue 3 / TypeScript (`templates/dashboard/frontend/`: Vite, Pinia, TanStack Query/Table/Virtual, Vue Flow, Dagre, uPlot, CodeMirror 6, Reka UI)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `M` (to extract and decouple borrowable governance/argue/metrics modules; `XL` if attempting a full fork into a physics workbench)

---

## 1. Executive Verdict

`SeeleAI/Thoth` is a ~40k LOC (28.4k Python + 10.9k Vue/FastAPI + 11.5k tests) dual-host (`Claude Code` `/thoth:*` + `Codex` `$thoth`) project-governance runtime, sequential phase orchestrator, and local Dashboard/TUI workbench. Its strongest engineering lies in its plain-text Git-diffable canonical object graph (`.thoth/objects/<kind>/<id>.json` with strict portable-vs-local `.gitignore` boundaries), its two-stage independent **Attacker → Adjudicator** `argue` verdict engine with confirmation-gated patch previews, and its incremental spike-preserving JSONL metrics engine. For a physics auto-research harness, however, Thoth hits multiple hard walls as a backbone: it is hard-coded exclusively to `claude`/`codex` CLI subprocesses with a single repo-wide lease (zero Git worktrees or parallel agents), lacks any SSH/Slurm/HPC remote execution or safe remote auth (`GET /api/action-token` exposes the local write token unauthenticated), couples `work_item` acceptance to a single scalar metric threshold while trusting self-reported LLM validation receipts without re-running validators, and ships a rigid non-dockable web UI whose artifact previewer is a path-only stub and whose `MetricCompare` view has a live data-shape bug. **Takeaway:** Do not fork or extend Thoth as a backbone (upstream is also tagged `thoth-plugin-final-archive`); instead **borrow** `thoth/run/argue.py`, `thoth/objects.py` + `thoth/state_layout.py`, `thoth/tui/metrics.py`, `thoth/run/guidance.py`, and `thoth/observe/invalidation.py` as clean MIT reference modules/patterns.

---

## 2. Verified Architecture & Code Map

```text
SeeleAI/Thoth/
├── .claude-plugin/ (.json) & .codex-plugin/plugin.json   # Dual Claude Code & Codex plugin manifests
├── bin/thoth                                             # Auto-venv bootstrapping CLI wrapper (62 LOC)
├── commands/ & plugins/thoth/skills/thoth/               # Generated Claude/Codex command surfaces
├── thoth/                                                # Core Python package (106 files, 28,381 LOC)
│   ├── objects.py                                        # Canonical JSON object-graph Store & schema validators
│   ├── state_layout.py                                   # Portable authority vs. local runtime .gitignore allowlists
│   ├── prompt_specs.py & prompt_validators.py            # Phase/command prompt authority & JSON output contracts
│   ├── privacy.py                                        # Extension & release artifact privacy linter
│   ├── init/ (service.py, generators.py, migration.py)   # Audit-first init, rollback ledgers, dashboard template sync
│   ├── plan/ (discuss.py, compiler.py, doctor.py, ...)   # Discussion closure, work_graph DAG check, health doctor
│   ├── run/                                              # Execution runtime
│   │   ├── driver.py & driver_process.py                 # Mechanical plan→execute→validate→reflect controller loop
│   │   ├── phases.py                                     # Phase state machine & self-reported receipt validation (1,950 LOC)
│   │   ├── worker.py                                     # Claude/Codex subprocess spawner, guard-bin shims, PGID kill
│   │   ├── argue.py                                      # Two-stage Attacker/Adjudicator adversarial verdict engine
│   │   ├── auto.py & controllers.py                      # Sequential DAG-first auto queue controller
│   │   ├── lease.py, ledger.py, supervisor.py, service.py# Repo lease, JSONL run ledgers, /proc PID checks, attach/stop
│   │   ├── guidance.py & reconcile.py                    # Live guidance inbox w/ interrupt + historical receipt reconcile
│   ├── observe/                                          # Shared Dashboard + TUI read providers
│   │   ├── providers.py, read_model.py, read_model_index.py # Read snapshot, SQLite + optional DuckDB mirror
│   │   ├── experiments.py                                # 8-channel experiment registry (JSONL/CSV/TensorBoard)
│   │   ├── extensions.py, plugin_service.py              # Schema-v3 manifest & extension CRUD/validation
│   │   ├── dashboard.py, invalidation.py, actions.py     # Uvicorn manager, mtime-fingerprint SSE, action tokens/receipts
│   ├── surface/ (cli.py, hooks.py, bridges/claude.py)    # CLI parser, host session hooks, Claude preprocessing bridge
│   └── tui/ (app.py, metrics.py, gpu.py, plugin_api.py)  # 7-tab Textual TUI, JSONL tailer, NVML GPU, trusted Python plugins
└── templates/dashboard/                                  # Copied per-project into tools/dashboard/ on init/sync
    ├── backend/ (app.py, routes_*.py, trigger_runner.py) # FastAPI + SQLite todo/events + SSE invalidation
    └── frontend/src/                                     # Vue 3 + Vite SPA (WorkbenchView, Vue Flow, uPlot, CodeMirror 6)
```

- **Backend / API & Read Model:** `templates/dashboard/backend/app.py:33-77` (FastAPI + static Vue dist, `127.0.0.1:8501`), `routes_read.py:48-360` (DAG/work-items/runs/logs), `routes_observe.py:26-122` (token, observe snapshot, SSE `/api/invalidation/stream`), `routes_experiments.py:40-144`, `routes_actions.py:17-153`, `trigger_runner.py:16-119`. Shared read providers live in `thoth/observe/providers.py:268-307` and `thoth/observe/invalidation.py:12-123`.
- **Storage & Database:** Canonical authority in plain-text JSON files `.thoth/objects/<kind>/<id>.json` (`thoth/objects.py:19-30, 196-222`), runtime ledgers in `.thoth/runs/<run_id>/{run,state,result,artifacts,phase_state}.json` + `events.jsonl` (`thoth/run/ledger.py:79-103`), derived SQLite/DuckDB read-model index in `thoth/observe/read_model_index.py:15-175`, and local dashboard todo/research-events SQLite DB in `templates/dashboard/backend/database.py:15-70`.
- **Agent Runtime & Supervision:** `thoth/run/driver.py:115-222`, `thoth/run/driver_process.py:31-85`, `thoth/run/worker.py:47-140, 245-400, 452-569, 808-1032`, `thoth/run/phases.py:1114-1300`, `thoth/run/argue.py:271-354, 450-840`, `thoth/run/auto.py:470-635`, `thoth/run/lease.py:18-78`, `thoth/run/supervisor.py:16-145`, `thoth/run/service.py:18-128`.
- **UI / Windowing & TUI:** Fixed 3-column Vue workbench in `templates/dashboard/frontend/src/views/WorkbenchView.vue:107-149`, Dagre/Vue Flow DAG in `components/v2/AuthorityFlow.vue:9-76`, uPlot compare in `components/v2/MetricCompare.vue:15-90`, read-only CodeMirror+virtual log viewer in `components/v2/ProfessionalLogViewer.vue:54-111`, path-only `components/v2/ArtifactPreview.vue:1-26`, 7-tab Textual TUI in `thoth/tui/app.py:53-228`.
- **Remote / HPC Execution:** None. Dashboard binds `127.0.0.1` (`thoth/observe/dashboard.py:23, 118`), `trigger_runner.py` and `worker.py` execute strictly on local host, zero SSH/Slurm/cluster code exists across the repo.
- **Plugin & Hook Surfaces:** `.thoth/extensions/manifest.json` v3 (`thoth/observe/extensions.py:12-43, 209-344`), trusted Python TUI panel API (`thoth/tui/plugin_api.py:16-205`, `plugin_runtime.py:13-107`), host session hooks (`thoth/surface/hooks.py:54-188`), Claude skill preprocessing bridge (`thoth/surface/bridges/claude.py:234-296`), and generated pre-commit hooks (`thoth/init/generators.py:300-316`).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score | Code-Cited Justification |
| :--- | :---: | :--- |
| **#1 Model & Agent Agnosticism** | **2** | Supports Claude Code and Codex with cross-host `--executor claude\|codex` (`thoth/run/worker.py:356-400`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`), but `_normalize_worker_executor()` hard-codes only those two (`worker.py:245-247`), `codex_exec_model()` defaults to `gpt-5.4` (`worker.py:250-251`), and there is zero OpenCode, Gemini CLI, ACP, or MCP provider abstraction. |
| **#2 Simulation / Experiment Tracker** | **2** | Clean 8-channel experiment registry with JSONL/CSV/TensorBoard ingestion (`thoth/observe/experiments.py:30-32, 477-580`), spike-preserving downsampling (`thoth/tui/metrics.py:176-267`), and SQLite/DuckDB mirror (`read_model_index.py:54-160`). Undermined by single-scalar `acceptance_spec.metric` (`thoth/objects.py:331-343`), self-reported validation receipts (`phases.py:1114-1299`), and broken/shallow compare UI (`RunCompare.vue:10-39`, `MetricCompare.vue:15-55`, `ExperimentsPanel.vue:25-48`). |
| **#3 Subagents & Execution Supervision** | **2** | Durable file ledgers, detached drivers, `attach`/`watch`/`stop`, live guidance interrupts (`thoth/run/guidance.py:34-122`), PGID termination (`worker.py:452-472`), and `/proc` PID-reuse checks (`supervisor.py:16-145`). Strictly serialized via single repo-wide `lease.json` (`lease.py:48-69`) with zero Git worktrees, zero parallel subagents, unpersisted grandchild PGIDs (`worker.py:549, 1059-1070`), and O(N²) `events.jsonl` rereads (`ledger.py:179-185`). |
| **#4 Side Chats, Tree Branching & Cache** | **1** | Discussions are flat linear message lists (`thoth/plan/discuss.py:293-298`); every phase and `argue` role spawns a fresh stateless `claude -p`/`codex exec` with volatile `run_id`/timestamps in the prompt (`prompt_specs.py:511-559`, `worker.py:858-873`). Only `argue` provides a work-item-level critique→preview→merge pattern (`argue.py:534-562, 750-840`). |
| **#5 Explorer, Editing & Scientific Media** | **1** | No workspace file tree, no copy-path/reveal/open-externally actions, no editable code/LaTeX/Markdown/Lean panes (`ProfessionalLogViewer.vue:59` sets CodeMirror read-only and duplicates lines), and `ArtifactPreview.vue:1-26` only prints an extension badge + path string with zero image/plot/CSV/Parquet/HDF5/NPZ/PDF rendering. |
| **#6 Knowledge Graph & Provenance** | **4** | Strong plain-text Git-diffable JSON object store with 10 object kinds and 8 typed edge types (`thoth/objects.py:19-41`), atomic writes, optimistic revisions, referential link checks (`objects.py:423-432`), DAG cycle detection (`discuss.py:751-770`), portable-vs-local `.gitignore` split (`state_layout.py:7-57`), and pure on-the-fly Dagre layout separated from content (`AuthorityFlow.vue:9-56`). Capped at 4 by hard-only `work_graph` edges (`discuss.py:734-736`), 36-node UI cap (`AuthorityFlow.vue:15`), and lack of physics claim/equation semantics. |
| **#7 Workspace Hygiene & Safe Cleanup** | **3** | Solid 3-layer `.gitignore` isolation (`state_layout.py:7-129`), migration rollback bundles (`init/service.py:79-147`), dashboard sync backups (`init/generators.py:150`), privacy lint (`privacy.py:51-249`), `Store.tombstone()` soft deletion (`objects.py:605-631`), and `rm`/`git clean|reset` execute shims (`worker.py:285-327`). Held at 3 by zero GC/retention for `.thoth/runs/` and backups, plus `hooks.py:54-74, 146-156` polluting Git-tracked `.thoth/objects/discussion/` on every session hook. |
| **#8 Physics-Specific Suitability** | **1** | Heavily ML/LLM-training assumed: `"loss"` metric sorting (`tui/metrics.py:335`, `ExperimentsPanel.vue:36`), GPU-first ML prompt rules (`prompt_specs.py:531, 599`), NVML GPU polling (`tui/gpu.py`), TensorBoard/CSV step logs, and single-scalar thresholds. Zero physics regime coverage, convergence/conservation checks, HDF5/NPZ viewing, LaTeX/Lean tools, or HPC integration; only `argue`'s first-principles critique transfers cleanly. |
| **A1 Workbench UI/UX & TUI** | **2** | Cohesive Vue 3 SPA with `Cmd/Ctrl+K` palette and SSE invalidation (`WorkbenchView.vue:53-116`) plus well-crafted read-only Textual TUI with deterministic snapshot export (`thoth/tui/app.py:53-228`). Rigid 3-column layout with no dockable panes/splits/pop-outs, broken `MetricCompare.vue`, stub `ArtifactPreview.vue`, and duplicated log viewer. |
| **A2 Remote Control & HPC Execution** | **1** | Background detached workers exist locally (`worker.py:47-140`, `auto.py:171-201`), but dashboard defaults to `127.0.0.1` (`observe/dashboard.py:23`), unauthenticated `GET /api/action-token` (`routes_observe.py:26-34`) makes network exposure unsafe, and there is zero SSH/Slurm dispatch, MFA-safe polling, or selective remote artifact pull-back. |
| **A3 Forkability & Modularity** | **3** | Clean Python package boundaries (`thoth/{init,plan,run,observe,surface,tui}`), single canonical writer (`objects.py`), and 75 test files + atomic selftests. Offset by copy-pasted template dashboard (`init/generators.py:151`), 1,950-LOC `phases.py` monolith, hardcoded downstream regexes in `privacy.py:51-63`, and archived upstream (`thoth-plugin-final-archive`). |
| **A4 Extension Surface & Hooks** | **3** | Versioned v3 extension manifest (`observe/extensions.py:14-43`), capability declarations, privacy-checked `thoth extension` CLI (`plugin_service.py:57-154`), explicit `trusted: true` Python TUI panels (`tui/plugin_api.py:134-205`), host hooks, and pre-commit hooks. Lacks MCP/ACP interfaces, lacks any runtime web-dashboard plugin loader, and has a latent `AttributeError` in `tui/plugin_runtime.py:96`. |
| **A5 License Hygiene & Packaging** | **4** | Clean MIT (`LICENSE:1-21`), 100% permissive Python + 157 frontend lockfile deps (zero `tldraw`/watermark/proprietary traps), auto-bootstrapping venv wrapper `bin/thoth:30-60`, and dual Claude/Codex plugin manifests. Minor rough edges: `bin/thoth:24,27` omits `duckdb` while requiring `nvidia-ml-py` unconditionally, and per-repo frontend requires local `npm build`. |
| **A6 Safety Invariants & Guardrails** | **3** | Strong store-level invariants (`ActiveExecutionLock`, optimistic revisions, atomic writes, `tombstone()`, `objects.py:218-222, 581-631`), confirmation-gated `argue` patches (`argue.py:764-823`), `trusted: true` plugin gating, and `guard-bin/` shims. Severely undermined by trusting self-reported execute receipts (`phases.py:1114-1299`) under `--dangerously-skip-permissions` (`worker.py:377, 383`), unauthenticated `/api/action-token` (`routes_observe.py:26-34`), and stub `run_verify` (`trigger_runner.py:76-82`). |

---

## 4. Source-Code Probe Findings

### Data Model & Graph Schema (#2, #6)
- **Canonical plain-text object graph:** `thoth/objects.py:19-41, 196-222` stores 10 object kinds as individual JSON files under `.thoth/objects/<kind>/<id>.json` with atomic `.tmp` rename, optimistic `expected_revision` concurrency (`objects.py:581-582`), `ActiveExecutionLock` blocking edits while runs/controllers are active (`objects.py:272-283, 583-584`), and 8 typed links (`primary_parent`, `depends_on`, `blocks`, `decided_by`, `spawned_by`, `produced_by`, `evidence_for`, `supersedes`) checked for self-links and dangling targets (`objects.py:423-432`).
- **Portable vs. local state split:** `thoth/state_layout.py:7-57` cleanly partitions Git-tracked authority (`project`, `work_item`, `discussion`, `decision`, `extensions`) from ignored machine-local runtime state (`runs/`, `derived/`, `local/`, `objects/{run,artifact,controller,phase_result}/`).
- **Layout cleanly separated from content:** `AuthorityFlow.vue:9-56` computes Dagre node coordinates purely at render time; zero UI coordinates are persisted into `.thoth/objects/`.
- **Graph constraints:** `work_graph` closure only allows `hard` `depends_on` edges (`thoth/plan/discuss.py:734-736`), enforces DFS cycle detection (`discuss.py:751-770`), and `AuthorityFlow.vue:15, 45` silently truncates views at 36 nodes and 64 edges.
- **Derived read indexes:** `thoth/observe/read_model_index.py:54-160` rebuilds a SQLite WAL index and optionally mirrors it into DuckDB via `sqlite_scan`, keeping analytical queries out of the canonical store.

### Run Cards, Validation Receipts & Metric Coupling (#2, #8a)
- **Single-scalar acceptance lock-in:** `acceptance_spec_errors()` (`thoth/objects.py:318-343`) mandates a single `metric: {name, direction ∈ {gte,lte,gt,lt,eq}, threshold}` on every `ready`/`active` `work_item` regardless of `acceptance_spec.kind` (`mixed|script|prose|io|metric`). Multi-observable regime tables or tolerance envelopes cannot be expressed natively.
- **Critical verification integrity gap:** Despite README claims of "mechanical yes/no acceptance", `mechanical_validate_phase_output()` (`thoth/run/phases.py:1114-1299`) **never executes the validator subprocess**. It parses the `official_validation_receipt` JSON self-reported by the `execute` LLM worker (`phases.py:1106-1121`), materializes inline `stdout_log` strings to disk if no path was provided (`phases.py:1034-1043`), and synthesizes an empty `stderr` file if `observed_success` is true (`phases.py:1069-1079`). A hallucinating execute worker running under `--dangerously-skip-permissions` can self-certify completion.
- **Concrete frontend data-shape bug:** `summarize_metrics()` (`thoth/tui/metrics.py:303-334`) returns `metrics: [...]` where each item is a per-metric summary object `{name, current, ema_current, mean_50, ..., history: {steps, raw, ema}}`. While `LossCurvePanel.vue:13-16` reads `row.history.raw`, both `MetricCompare.vue:15-55` and `MetricsPanel.vue:17-32` iterate `metrics.metrics` as if it were a time-series array of step records, plotting summary statistics (`current`, `mean_50`, `points`) against metric-row index `1..M`.
- **Dead NaN alert & mislabeled stdev:** `parse_metric_line()` (`thoth/tui/metrics.py:81-82`) and `_read_csv_metrics()` (`thoth/observe/experiments.py:502`) drop non-finite floats via `math.isfinite()` before creating `MetricRecord`s, making the `nan-{metric}` critical alert in `_core_alerts()` (`experiments.py:710-711`) unreachable for JSONL/CSV streams. Meanwhile `thoth/tui/metrics.py:321` labels mean absolute first-difference (`fmean(diffs[-50:])`) as `"stdev"`.
- **Thin run/experiment compare UI:** `RunCompare.vue:10-39` hard-slices the first 3 runs and displays only status/phase/progress/heartbeat; `ExperimentsPanel.vue:25-48, 164-186` renders a 1-metric table biased to `"loss"` with no curve overlay despite copy claiming "step-aligned metric compare".

### Chat Tree, `argue` Verdicts & Prompt Builder (#4)
- **No chat tree or prompt-cache prefix sharing:** Discussions store flat append-only message lists (`thoth/plan/discuss.py:293-298`). Every runtime phase and `argue` role launches a fresh stateless CLI call (`thoth/run/worker.py:858-873`, `thoth/run/argue.py:482`) embedding a serialized JSON `phase_packet` with volatile `run_id`, `prepared_at`, and `output_path` (`thoth/prompt_specs.py:511-559`).
- **Standout micro-gem — `thoth/run/argue.py`:** Implements an independent two-session adversarial review pipeline: (1) an **Attacker** (`argue.py:271-306`) critiques the target `work_item`/`decision`/idea from first principles with structured `attack_points`, `evidence_refs`, `frontier_check`, and `severity`; (2) an independent **Adjudicator** (`argue.py:309-354`) issues per-point rulings (`stands|partially_stands|answered|unsupported`), one of four `decision_impact` verdicts (`keep_current_direction`, `revise_authority`, `needs_user_decision`, `reject_or_reframe_direction`), and a scoped `authority_patch` preview (`argue.py:528-562`); (3) authority is never mutated unless the user explicitly runs `thoth argue --apply-artifact <preview> --confirm-apply yes` (`argue.py:750-840`), with `decision` objects never overwritten in place (`argue.py:559, 778-786`).

### Agent Protocol & Subagent Lifecycle (#1, #3)
- **Dual-host parity, hard-coded executors:** `thoth/run/worker.py:245-248, 356-400` invokes `codex exec -m <model> --json --dangerously-bypass-approvals-and-sandbox` or `claude -p --dangerously-skip-permissions --output-format stream-json`. No other agent CLIs, MCP servers, or ACP adapters exist.
- **Single-lane repo lease (no worktrees):** `acquire_repo_lease()` (`thoth/run/lease.py:48-69`) enforces one active run per repo with stale-lease takeover (`THOTH_LEASE_STALE_SECONDS=120`). `execute_auto_controller()` (`thoth/run/auto.py:574-634`) dispatches DAG-actionable work items strictly sequentially (`actionable[0]`) — zero worktrees, zero parallel branches, zero unmerged-commit protection.
- **Process supervision & orphan edge cases:** `supervisor.py:16-40, 116-145` guards against PID reuse using Linux `/proc/<pid>/stat` start ticks and `/proc/<pid>/cmdline` SHA-256 hashes (degrading to plain PID existence on macOS where `/proc` is absent). Both `worker.py:452-472` and `service.py:18-47` terminate via `os.killpg(..., SIGTERM→SIGKILL)`, **but** each phase worker spawns `claude`/`codex` in its own session (`start_new_session=True`, `worker.py:549`) without persisting that grandchild PGID on disk — if `driver_process` is killed hard, the grandchild CLI can orphan. Additionally, `child_pid` in `worker_main()` (`worker.py:1059-1070`) is never assigned (dead code).
- **O(N²) event ledger amplification:** `_next_event_seq()` (`thoth/run/ledger.py:179-185`) rereads the entire `events.jsonl` file on every `_append_event()` call and rewrites `state.json`.
- **Live guidance inbox:** `thoth/run/guidance.py:34-122` + `worker.py:559-565, 914-927` cleanly supports injecting mid-run user guidance (`guidance.jsonl`), interrupting an active phase worker, archiving the interrupted prompt/logs, and restarting the phase with the guidance tail.

### Workbench UI/UX, Editing & Scientific Media (#5, A1)
- **Fixed SPA shell + solid TUI:** `WorkbenchView.vue:107-149` renders a fixed `Sidebar` + `MainPanel` + `EvidenceRail` layout with `Cmd/Ctrl+K` `CommandPalette.vue` and SSE invalidation with exponential backoff (`WorkbenchView.vue:40-76`). `thoth/tui/app.py:53-228` offers a responsive 7-tab read-only Textual UI with incremental metric tailing (`MetricFileState`, `tui/metrics.py:29-78`) and deterministic visual/JSON snapshot export (`tui/visual_snapshots.py`).
- **Missing workbench primitives:** No split/dockable/pop-out panes; zero file browser or path-tracing utilities; zero editable code/Markdown/LaTeX/Lean views; `ProfessionalLogViewer.vue:54-111` renders the same log text twice side-by-side (read-only CodeMirror 6 + `@tanstack/vue-virtual` list); `ArtifactPreview.vue:1-26` only prints filename/path and an extension badge (no image/PDF/CSV/Parquet/HDF5/NPZ viewing); `echarts`/`vue-echarts` in `package.json:18,23` are completely unused in `src/`.

### Remote Control & HPC Execution (#2, #8i, A2)
- **Local-only runtime + unsafe token endpoint:** `thoth/observe/dashboard.py:23, 118` binds `127.0.0.1` by default, while `templates/dashboard/backend/app.py:75` allows `DASHBOARD_HOST=0.0.0.0`. However, `GET /api/action-token` (`templates/dashboard/backend/routes_observe.py:26-34`) returns the project's write token (`X-Thoth-Action-Token`) to **any unauthenticated HTTP caller**, meaning remote exposure immediately grants unauthenticated write/trigger access (`/api/trigger/*`, `/api/experiments/*`, `/api/todo/*`).
- **Stubbed trigger & zero HPC:** `run_verify(work_id)` (`templates/dashboard/backend/trigger_runner.py:76-82`) only runs `thoth status --json` and checks `work_id in result["stdout"]`. Zero SSH, Slurm, remote daemon auth, or selective artifact sync exists anywhere in the repo.

### Workspace Hygiene, Hooks & Safe Deletion (#7, A6)
- **Good hygiene bones:** Idempotent `.gitignore` rules across 5 locations (`state_layout.py:107-129`), audit-first `init` with rollback manifests (`.thoth/migrations/mig-*/rollback.json`, `init/service.py:79-147`), dashboard sync backups to ignored `.thoth/derived/dashboard-sync-backups/` (`init/generators.py:150`), pre-commit hooks (`init/generators.py:300-316`), and privacy lint (`privacy.py:51-249`, though lines 51-63 retain hardcoded regexes for a private `3dlmm` project).
- **Destructive guardrails & gaps:** Execute workers prepend a `guard-bin/` directory disabling `rm` and `git clean|reset` (`worker.py:285-307`) and check `git diff --name-status` for deleted tracked files (`worker.py:310-327, 930-934`). Note `guard-bin/git` hard-codes `PATH=/usr/bin:/bin` (`worker.py:301`, brittle on Homebrew/HPC module `git`), and PATH shims are trivially bypassed by `/bin/rm` or Python `os.unlink`.
- **Two concrete hygiene bugs:**
  1. `thoth/surface/hooks.py:54-74, 146-156` calls `_append_project_note()` on every Claude/Codex session start/stop, creating a brand-new `HOOK-<timestamp>-<event>.json` `discussion` object inside Git-tracked `.thoth/objects/discussion/`, polluting portable authority with ephemeral session telemetry.
  2. No retention or GC exists for `.thoth/runs/`, `worker-{invalid,archived,interrupted}/`, `.thoth/migrations/`, or dashboard sync backups.

### Extension Surface & Latent Bugs (A3, A4, A5)
- **Extension architecture:** `.thoth/extensions/manifest.json` (schema v3, `thoth/observe/extensions.py:14-43`) cleanly declares project-local read extensions and `trusted: true` Python TUI panels (`thoth/tui/plugin_api.py:134-205`) with strict path containment (`plugin_api.py:155-177`) and `--no-python-plugins` safe launch.
- **Latent TUI plugin bug:** `thoth/tui/plugin_runtime.py:96` accesses `panel.spec.degrade_on_budget_exceeded`, which does not exist on `TuiPanelSpec` (`thoth/tui/plugin_api.py:46-54`) — any plugin exceeding its 50ms render budget throws `AttributeError` into the error handler instead of degrading cleanly.
- **Web extension gap:** Custom extensions cannot register Vue UI panels or MCP tools; `PluginsPanel.vue` only renders manifest debug metadata and static builtin tools (`todo`, `thoth-triggers`).

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Recommended Path: **Borrow Selected MIT Modules (`Effort: M`)**
Because `SeeleAI/Thoth` is clean MIT, modularly factored under `thoth/`, and archived upstream (`thoth-plugin-final-archive`), lifting its strongest standalone modules into our own model-agnostic physics harness avoids inheriting its Claude/Codex lock-in, single-lease execution, and broken Vue panels.

**Exact modules/patterns worth lifting:**
1. **`thoth/run/argue.py` (848 LOC)** — Lift the Attacker → Adjudicator prompt structure, `DECISION_IMPACTS` four-way verdict taxonomy, `point_rulings` schema, and confirmation-gated patch-preview protocol (`_attack_prompt`, `_adjudication_prompt`, `_patch_preview`, `apply_argue_patch`). Replace `_run_worker()` (`argue.py:450-520`) with our own model-agnostic agent runner (allowing e.g. cross-model attacker vs. adjudicator!).
2. **`thoth/objects.py` (1,021 LOC) + `thoth/state_layout.py` (129 LOC)** — Borrow the plain-text atomic JSON `Store` pattern (`_write_json_atomic`, `expected_revision`, `ActiveExecutionLock`, `tombstone()`, typed link validation) and the portable-authority vs. local-runtime `.gitignore` split. Replace single-scalar `acceptance_spec.metric` (`objects.py:318-343`) with multi-observable physics verification contracts.
3. **`thoth/tui/metrics.py` (359 LOC)** — Drop-in MIT module for inode/offset incremental JSONL tailing (`MetricFileState`), spike-preserving `downsample_minmax()`, rolling local windows, and terminal sparklines (fix `stdev` label at line 321 and preserve NaN/Inf flags for numerical blow-up alerts).
4. **`thoth/run/guidance.py` (122 LOC) + `thoth/observe/invalidation.py` (123 LOC)** — Lightweight, zero-dependency patterns for mid-run user guidance injection (`guidance.jsonl` + interrupt marker) and mtime/size-fingerprint SSE cache invalidation.
5. **`thoth/run/supervisor.py` (146 LOC)** — PID-reuse-safe `supervisor.json` identity pattern (`process_start_ticks` + `command_hash`), swapping `/proc` reads for `psutil.Process.create_time()` + `cmdline()` so it works identically on macOS and Linux.

### Extension Seams Without Forking (If Used As-Is)
- `.thoth/extensions/manifest.json` + `.thoth/extensions/plugins/<id>/` (`thoth/observe/extensions.py`, `thoth/tui/plugin_api.py`): can add custom JSONL/CSV/TensorBoard experiment metrics, system/GPU JSON providers, and `trusted: true` Python TUI panels (subject to fixing `TuiPanelSpec.degrade_on_budget_exceeded`).
- **Hard ceiling without forking:** Cannot add new agent backends (OpenCode/Gemini/ACP), MCP servers, Git worktrees, HPC/Slurm runners, custom Vue dashboard panes, or multi-observable physics acceptance gates via extensions alone.

### If Forking the Full Harness (`Effort: XL`, Not Recommended)
- **Directories/files requiring heavy surgery:** `thoth/run/worker.py` + `thoth/run/lease.py` + `thoth/run/auto.py` (replace Claude/Codex hard-coding and single repo lease with provider abstraction + Git worktrees + Slurm/SSH backend), `thoth/objects.py:318-343` + `thoth/run/phases.py:1114-1300` (replace single-scalar metric and self-reported validation receipts with independent validator execution and physics tolerance suites), `templates/dashboard/backend/routes_observe.py:26-34` + `trigger_runner.py:76-82` (remove unauthenticated token leak, add real auth & verification), `templates/dashboard/frontend/src/` (replace fixed layout, `MetricCompare.vue`, `RunCompare.vue`, and stub `ArtifactPreview.vue`), and `thoth/surface/hooks.py:54-74` (stop writing hook logs to Git-tracked `.thoth/objects/discussion/`).
- **Upstream rebase risk:** Low (repo HEAD is tagged `thoth-plugin-final-archive`), which means zero merge-conflict churn but also zero ongoing upstream fixes or maintenance.
