# Repo Audit: `timwuhaotian/the-pair`

- **URL:** https://github.com/timwuhaotian/the-pair
- **Audited Commit:** `904b8cf` (`2026-11-26`, tag `v3.0.6`) · **Stars (Phase 1):** `379★`
- **Verified License:** `Apache-2.0` (`LICENSE:1-73`, `package.json:5`, `src-tauri/Cargo.toml:6`; all 21 runtime npm deps verified MIT / Apache-2.0 / ISC in `package-lock.json`; no commercial/watermark traps)
- **Track:** `Tier-2: ACP, Zotero-Math & Persistent Daemon Gems` (Phase 1 architectural question: *read-only Mentor vs. Executor*)
- **Primary Stack:** Tauri v2 (Rust 2021, ~54.3k LOC) + React 19 + TypeScript (~22.6k LOC) + Tailwind CSS v4 + Zustand + `rusqlite` (bundled SQLite) + `reqwest` (rustls)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `M` (extract & adapt 4–5 standalone Rust modules with physics safety fixes; `XL` if forking the whole app as a backbone)

---

## 1. Executive Verdict

In `v3.0.6`, `timwuhaotian/the-pair` is **no longer an external agent-CLI wrapper** — it migrated completely to an in-process Rust agent harness (`src-tauri/src/harness/`, `src-tauri/src/llm/`, `src-tauri/src/tools/`) speaking four direct HTTP/SSE/NDJSON wire protocols to orchestrate a fixed two-agent coding loop: a **construction-time Read-Only Mentor** (`read`/`grep`/`glob`/`todo_write`) paired against a **Full-Tool Executor** (`+ write`/`edit`/`bash`). What it genuinely nails is systems-level execution safety and operational hygiene: construction-time read-only tool policy enforcement (`tools/mod.rs:21-48`), PGID process-group cleanup on timeout/pipe-hold/async-drop (`tools/bash.rs:177-273`), generation-fenced turn isolation (`harness/driver.rs:820-867`), lossless Git worktree commit/stash preservation (`worktree_manager.rs:464-535`), shared account-level 429 cooldown pacing (`llm/mod.rs:202-240`), and atomic `fsync`+rename snapshot persistence with corruption quarantine (`session_snapshot.rs:448-575`). For theoretical and computational physics, however, it hits hard walls across nearly every functional axis: zero MCP/ACP/CLI platform integration (`sources/gemini.rs:104`), zero plugin/UI extension surface, strictly local-only single-window Tauri architecture (no headless daemon or HPC/Slurm support), strictly linear per-role chat history (no side-chat branching), zero knowledge graph or scientific media/math rendering, hard-coded `git`/`npm` acceptance checks (`acceptance.rs:248-272`), and silent deletion of gitignored scientific binaries when removing worktrees (`worktree_manager.rs:446, 1024, 1148-1151`). **Do not fork or extend as a backbone** — instead, **borrow** its Apache-2.0 Rust modules (`tools/mod.rs`, `tools/bash.rs`, `tools/files.rs`, `worktree_manager.rs` + gitignored-binary guard, `quality_gate.rs`, and `llm/` retry/cooldown/history-repair primitives) directly into our own harness runtime.

---

## 2. Verified Architecture & Code Map

### Directory Layout
```text
the-pair/
├── docs/HARNESS_MIGRATION.md         # v3 migration log: deleted CLI spawners -> direct Rust harness
├── src-tauri/
│   ├── tauri.conf.json               # Single desktop window ("main", 1400x1000, min 1200x700), IPC-only CSP
│   ├── capabilities/default.json     # Tauri v2 permissions: dialog, fs:allow-write-text-file, opener, updater
│   └── src/
│       ├── lib.rs                    # Tauri app boot, login-shell env capture, 45 IPC commands (lines 225-318)
│       ├── types.rs                  # Core domain structs: Pair, PairState, AcceptanceVerdict, Message, AgentRole
│       ├── pair_manager.rs           # Pair CRUD, branch conflict guard, worktree rotation & teardown (3,825 LOC)
│       ├── message_broker.rs         # In-memory PairState map, 5s monitor, 120s/600s stall detector (2,278 LOC)
│       ├── harness/                  # Direct model-to-model turn loop (replaced process_spawner.rs)
│       │   ├── mod.rs                # ModelSelection (provider_id, account_id, model, effort, backup)
│       │   ├── driver.rs             # TurnDriver, TurnContext fencing, StatePace 1s throttle, system prompts
│       │   ├── turn.rs               # Tool loop (max 200 calls/turn), backup fallback, OAuth renewal
│       │   ├── history.rs            # Bounded OpenAI-chat replay (400 msgs / 400KB) + close_open_calls()
│       │   └── resolve.rs            # Maps model string -> registry (provider, account, model)
│       ├── llm/                      # 4 native wire protocols + shared 429 cooldown + SSE/NDJSON line buffer
│       │   ├── mod.rs                # Client::complete_with_cancel, account-shared 429 COOLDOWNS, Delta::Discard
│       │   ├── openai.rs             # OpenAI Chat Completions + prompt_cache_key + repair_call_arguments
│       │   ├── anthropic.rs          # Anthropic Messages + cache_control breakpoints + adaptive/budget thinking
│       │   ├── responses.rs          # OpenAI Responses (store: false) + prompt_cache_key
│       │   └── commandcode.rs        # Command Code NDJSON gateway
│       ├── tools/                    # Built-in 7-tool runtime with ToolPolicy::{ReadOnly, Full}
│       │   ├── mod.rs                # Policy whitelist & JSON schemas (lines 21-199)
│       │   ├── bash.rs               # sh -c / cmd /C, process_group(0), PGID kill on timeout/drop (lines 157-273)
│       │   ├── files.rs              # Workspace-jailed read/write, symlink canonicalization, atomic rename
│       │   ├── edit.rs, search.rs    # Exact-match edit; bounded regex grep & glob
│       │   └── todo.rs               # Process-global Mutex<Vec<Todo>> (concurrency bug across pairs)
│       ├── acceptance.rs             # Hard-coded git/npm check runner + verdict JSON parser + completion_block()
│       ├── quality_gate.rs           # Mentor FILES_REVIEWED/CHECKS/CODE parser + changed-file coverage gate
│       ├── context_bridge.rs         # Markdown checklist parser (- [ ] / - [x])
│       ├── smart_pause.rs            # Iteration budget exhaustion & plan_gate pause triggers
│       ├── worktree_manager.rs       # Named the-pair/* worktrees, auto-stash, rescue branches, GC (2,252 LOC)
│       ├── git_tracker.rs            # --no-optional-locks status/diff, REGENERABLE_DIRS exclusion
│       ├── session_snapshot.rs       # Per-pair atomic JSON snapshots (<app_data_dir>/pair-snapshots/*.json)
│       ├── intelligence_store.rs     # SQLite intelligence.db (runs + interventions) + combo recommender
│       ├── accounts/, sources/, login/ # 0600 credentials.json, 9 read-only CLI importers, 4 OAuth flows
│       ├── skill_discovery.rs        # SKILL.md scanner (.opencode/.claude/.agents/skills, 32KB cap)
│       └── file_cache.rs, report_generator.rs, recent_activity.rs
└── src/renderer/src/
    ├── App.tsx, AppShell.tsx, Dashboard.tsx # 4-section sidebar + fixed 2-col PairConsole / PairOperationsPanel
    ├── components/PairConsole.tsx    # Transcript, IME-safe search, composer with @file & /skill mentions
    ├── components/PairOperationsPanel.tsx # Controls, model pickers, token/cost usage, inline diffs, commit/push
    ├── components/MarkdownContent.tsx, inspector/InlineDiff.tsx, AcceptanceMessageBody.tsx, PlanReviewBar.tsx
    ├── components/ModelsView.tsx, InsightsPanel.tsx, CommandPalette.tsx
    └── store/usePairStore.ts         # 2,197-LOC Zustand store managing Tauri IPC & handoff prompts
```

### Key Subsystems (`path:line`)
- **Backend Entrypoint & IPC:** `src-tauri/src/lib.rs:225-318` (45 Tauri commands; no HTTP/WS server).
- **Storage & DB:** SQLite `intelligence.db` (`src-tauri/src/intelligence_store.rs:102-132`); per-pair atomic JSON snapshots under `<app_data_dir>/pair-snapshots/<pair_id>.json` (`src-tauri/src/session_snapshot.rs:24-28, 143-186, 448-482`); `0600` credential store `<app_data_dir>/credentials.json` (`src-tauri/src/accounts/store.rs:16-28, 236-318`).
- **Agent Runtime & Role Isolation:** `TurnDriver` (`src-tauri/src/harness/driver.rs:54-60, 1442-1796, 2028-2106`), `run_turn` tool loop (`src-tauri/src/harness/turn.rs:177-546`), `ToolPolicy::ReadOnly` vs. `ToolPolicy::Full` (`src-tauri/src/tools/mod.rs:21-48, 171-199`, wired at `src-tauri/src/harness/driver.rs:1539-1543`).
- **UI & Layout:** Single-window fixed shell (`src-tauri/tauri.conf.json:13-29`), collapsible left rail (`src/renderer/src/components/AppShell.tsx:33-144`), fixed two-column pair view (`src/renderer/src/components/Dashboard.tsx:23-55`), GFM-only markdown (`src/renderer/src/components/MarkdownContent.tsx:128-136`), plain monospace diff viewer (`src/renderer/src/components/inspector/InlineDiff.tsx:26-54`).
- **Remote / HPC Layer:** None (zero SSH/Slurm/daemon code; confirmed across `src-tauri/Cargo.toml:39-57` and `src-tauri/src/lib.rs:242-317`).
- **Plugin / Extension Hooks:** Prompt-level `AGENTS.md` (16 KB cap, `src-tauri/src/harness/driver.rs:1955-1966`) and `SKILL.md` discovery (`src-tauri/src/skill_discovery.rs:110-145`); zero MCP/ACP/UI/tool hooks (`src-tauri/src/sources/gemini.rs:104`).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **3** | Clean in-process 4-protocol HTTP client (`llm/{openai,anthropic,responses,commandcode}.rs`), per-role `(provider, account, model, effort)` binding (`harness/mod.rs:34-44`), harness-owned open OpenAI-chat history (`harness/history.rs:1-15`), `AGENTS.md`/`SKILL.md` loading (`harness/driver.rs:1955-1966`, `skill_discovery.rs:125-141`), and 9 read-only config importers (`sources/mod.rs:43-100`). Penalized for deleting all external CLI orchestration (`docs/HARNESS_MIGRATION.md:19, 70-79`), skipping Claude/Gemini subscriptions (`sources/claude.rs:67-74`), and having zero MCP/ACP support (`sources/gemini.rs:104`). |
| **#2 Physics Sim Tracker** | **1** | Tracks only generic software runs in SQLite `runs` (`verdict` = `accept`/`reject`, `risk`, `iterations`, token totals, coding `task_tags` in `intelligence_store.rs:105-121, 406-460`) and hard-coded `git diff --check` / `npm run typecheck` / `npm run test` checks (`acceptance.rs:248-272`). Zero sweep/convergence tracking, tolerance health checks, observable plots, or remote artifact sync. |
| **#3 Subagents Tracker** | **2** | Fixed 2-role ping-pong (`AgentRole::{Mentor, Executor}`, `types.rs:242-245`; subagent/swarm is an explicit non-goal in `docs/HARNESS_MIGRATION.md:21`). Has strong concurrent-pair worktrees (`pair_manager.rs:120-180`), PGID kill (`tools/bash.rs:177-273`), 120s/600s stall detection (`message_broker.rs:95-156`), and attention queue (`ShellViews.tsx:19-63`), but lacks N-level hierarchy, hard-caps `bash` at 300s (`tools/bash.rs:27`, hostile to long remote waits), and has a process-global `todo` race across concurrent pairs (`tools/todo.rs:67-70`, `harness/turn.rs:409`). |
| **#4 Side-Chat Tree** | **1** | Strictly linear per-`(pair, role)` `Vec<Value>` conversation (`harness/driver.rs:212-215`) and flat `messages: Vec<Message>` (`types.rs:407`) + `run_history` (`session_snapshot.rs:174`). Zero branching, recursive side chats, or distill/merge-back; earns 1 over 0 for cache-friendly linear prompt replay (`llm/anthropic.rs:87, 279`, `llm/openai.rs:122`), archived-run inspection, and human plan-gate feedback (`PlanReviewBar.tsx:15-128`). |
| **#5 Explorer & Multi-Media** | **1** | Renders GFM Markdown without math (`MarkdownContent.tsx:1-137`, no KaTeX/MathJax), plain monospace diffs capped at 500 lines (`InlineDiff.tsx:26-54`, `git_tracker.rs:12`), and `@file` autocomplete (`FileMention.tsx`, `file_cache.rs:80-160`). Zero file explorer tree, zero code/LaTeX/Lean editor, zero PDF/plot-comparison/HDF5/NPZ/Parquet preview. |
| **#6 Logical Knowledge Graph** | **0** | Completely absent: no canvas, node/edge graph, claim-derivation-evidence model, or staleness propagation; only flat transcripts, regex markdown checklists (`context_bridge.rs:12-53`), and flat `runs` rows (`intelligence_store.rs:105-121`). |
| **#7 File Org & Safe GC** | **3** | Solid general Git-worktree hygiene: keeps app metadata in `<app_data_dir>` (`report_generator.rs:9-12`), hides `.worktrees/` via `.git/info/exclude` (`worktree_manager.rs:1376-1407`), skips `REGENERABLE_DIRS` (`git_tracker.rs:27-55`), rescues detached commits & unmerged `the-pair/*` branches, auto-stashes with 200MB/20k-file guard and rollback (`worktree_manager.rs:36-39, 464-535, 970-1278`), and exposes safe `gc_rescued_branches_command` (`worktree_manager.rs:1283-1311`). Falls short of 4–5 for physics because `delete_worktree` silently destroys gitignored binaries (`worktree_manager.rs:446, 1024, 1148-1151`), with no workspace artifact organization or soft-trash. |
| **#8 Physics-Specific (#8a–#8i)** | **1** | Strictly software-engineering oriented (`src-tauri`/`.rs` risk heuristic in `acceptance.rs:189`; `npm` checks in `acceptance.rs:258-272`). Only transferable concept is isolated read-only reviewer enforcement (`tools/mod.rs:21-48`) + changed-file evidence coverage (`quality_gate.rs:64-107`); zero symbolic/Lean/Zotero/arXiv/HPC/observable support. |
| **A1 Frontend UI/UX & Workbench Polish** | **3** | Polished terminal-inspired UI with 4-locale parity (`locales/*.json`), command palette (`CommandPalette.tsx`), global keyboard shortcuts (`hooks/useShortcuts.ts`), IME-aware deferred transcript search (`PairConsole.tsx:92-308`), and clean accessibility. Misses IDE-grade ergonomics: fixed non-resizable 2-pane layout (`Dashboard.tsx:31-53`), single window only (`tauri.conf.json:13-27`), zero file path tracing/reveal/open-in-IDE (`PairOperationsPanel.tsx:59-112`, `externalLinks.ts:4`), ephemeral composer drafts lost on pair switch (`PairConsole.tsx:80`, `Dashboard.tsx:34-36`), and copy-to-clipboard only on report export (`reportExport.ts:454`). |
| **A2 Remote Control (`C → A → B`)** | **1** | Strictly local single-machine Tauri desktop app (`lib.rs:242-317`, `tauri.conf.json:29` IPC-only CSP). No headless daemon, no remote thin client, no SSH/Slurm compute dispatch; closing the desktop app terminates in-flight Tokio turns (only local crash-resume snapshots exist via `session_snapshot.rs`). |
| **A3 Forkability & Rebase Cost** | **3** | Clean, well-documented, heavily tested Rust + TS codebase (`src-tauri/src/` cleanly factored by subsystem; 1,500+ JS/UI/Rust tests per `docs/HARNESS_MIGRATION.md:260`). Single-crate Tauri monolith tightly coupled to 2-role `PairState` and `AppHandle` (`driver.rs:822`, `usePairStore.ts` 2,197 LOC) makes whole-app forking expensive to rebase (`XL`), while individual Rust modules are cleanly separable. |
| **A4 Plugin / Extension Surface** | **1** | Closed runtime and UI: 7 tools hard-coded in `tools/mod.rs:30-43, 187-198`, acceptance checks hard-coded in `acceptance.rs:248-272`, zero MCP (`sources/gemini.rs:104`), zero ACP, zero PreToolUse hooks, zero UI panel/card registry, zero external HTTP/WS IPC. Only `AGENTS.md`, `SKILL.md`, and custom LLM endpoints are configurable. |
| **A5 License & Packaging** | **4** | Clean permissive `Apache-2.0` (`LICENSE:1-73`) with 100% permissive runtime dependencies (MIT/Apache-2.0/ISC), active recent commits (`2026-11-26`), signed cross-platform Tauri builds + minisign updater (`tauri.conf.json:33-38`), and zero cloud lock-in. Held back from 5 by solo-maintainer bus factor and desktop-only packaging (no headless server binary). |
| **A6 Safety & Data-Loss Invariants** | **4** | Solves many real 2026 harness bugs: construction-time read-only policy (`tools/mod.rs:21-48, 175-180`), symlink-checked workspace path jail + atomic file writes (`tools/files.rs:183-255`), PGID process-tree kill on timeout/pipe-hold/drop (`tools/bash.rs:177-273`, `acceptance.rs:296-344`), generation fencing (`harness/driver.rs:820-867`), shared 429 cooldown (`llm/mod.rs:202-240`), `fsync`+quarantine snapshots (`session_snapshot.rs:448-575`), and `0600` masked credentials (`accounts/store.rs:286-315`, `accounts/types.rs:95-189`). Deducted 1 point for: silent gitignored-binary deletion on worktree delete (`worktree_manager.rs:446, 1024, 1148-1151`), unsandboxed/unapproved `bash` (`tools/bash.rs:157-182`), bare-`TASK_COMPLETE` quality-gate bypass (`harness/driver.rs:654, 1290-1299`), unlimited default `max_iterations = 0` (`message_broker.rs:277`), and global `todo` race (`tools/todo.rs:67-70`). |

---

## 4. Source-Code Probe Findings

1. **Data Model & Graph Schema (`#2, #6`):**
   - Persistence splits across (a) SQLite `<app_data_dir>/intelligence.db` with two flat tables — `runs(run_id, pair_id, finished_at, mentor_model, executor_model, provider_kind, verdict, risk, iterations, input_tokens, output_tokens, duration_ms, task_tags, skills, workspace_hash)` and `interventions(id, run_id, pair_id, ts, kind, outcome)` (`src-tauri/src/intelligence_store.rs:105-129`) — and (b) per-pair pretty-printed JSON snapshots `<app_data_dir>/pair-snapshots/<pair_id>.json` (`src-tauri/src/session_snapshot.rs:143-186`) holding `messages`, `run_history`, `acceptance_history`, and raw OpenAI-chat `mentor_history`/`executor_history`.
   - Zero lineage/graph schema: neither `parent_id` chains nor logical edges exist; runs are flat timestamped entries keyed by `pair_id` + `started_at` (`intelligence_store.rs:598`). Snapshots are plain-text JSON outside the user's Git repo (never Git-tracked with research code).

2. **Run Cards & Metric Coupling (`#2, #8a`):**
   - `AcceptanceVerdict` (`src-tauri/src/types.rs:64-73`) uses structured JSON (`verdict: pass|fail`, `risk: low|medium|high`, `confidence: f64`, `issues`, `evidence`, `reasoning`, `summary`, `nextStep: continue|finish`), rendered as badge chips + bulleted evidence in `AcceptanceMessageBody.tsx:53-173`, while `InsightsPanel.tsx:75-128` aggregates model-combo binary `successRate`, `avgIterations`, and `avgTokens`.
   - Automated verification (`src-tauri/src/acceptance.rs:173-276`) is hard-wired to software-repo heuristics: risk elevates on `src-tauri/`/`.rs` paths (`acceptance.rs:189`) or `migration`/`schema`, and checks run ONLY `git diff <base> --check --`, `npm run typecheck`, and `npm run test` (if `package.json` defines those scripts). On a Python/Julia/C++/LaTeX physics repo, only `git diff --check` runs.
   - **Notable verification gate & subtle bypass:** `quality_gate::validate_review_with_files` (`src-tauri/src/quality_gate.rs:64-107`) requires `FILES_REVIEWED:` to cover every file in `modified_files` plus non-empty `CHECKS:` and `CODE:` lines (and requires a sentinel `no-changes` check on empty diffs). However, in `harness/driver.rs:654, 1290-1299`, if the Mentor emits bare `TASK_COMPLETE` with **no `{...}` JSON braces**, `attempts_json_verdict()` returns `false`, `decide_turn_outcome()` treats `finish = true`, and `synthesize_finish_acceptance()` creates a synthetic `Pass` (`confidence: 1.0`, `evidence: []`), bypassing `quality_gate::validate_review_with_files` whenever `completion_block()` passes (which on a non-Node repo only checks `git diff --check`).

3. **Chat Tree & Prompt Builder (`#4`):**
   - Strictly linear per-`(pair, role)` history (`ProcessContext::{mentor_history, executor_history}: Vec<Value>`, `harness/driver.rs:212-215`), with zero branching/forking/side-chat support. Mentor ↔ Executor context bridge passes only final text output (`src/renderer/src/lib/handoffPrompts.ts:23-47`), never tool traces.
   - **Prompt-cache hygiene (strong for linear replay):** OpenAI Chat and Responses pass stable `prompt_cache_key = "{pair_id}-{role}"` (`harness/driver.rs:1536`, `llm/openai.rs:122`, `llm/responses.rs:86` with `store: false`); Anthropic attaches `"cache_control": {"type": "ephemeral"}` to both the system prompt (`llm/anthropic.rs:87`) and the last converted message block (`llm/anthropic.rs:279`). `direct_system_prompt()` (`harness/driver.rs:1897-1966`) embeds OS, cwd, `YYYY-MM-DD` date (`today()`), and `AGENTS.md` (16 KB cap) — stable within a day (no per-turn timestamps or session IDs), though hitting the `400 msgs / 400 KB` sliding truncation cap (`harness/history.rs:21-25`) mutates the system prompt by appending a drop notice (`harness/turn.rs:352-357`).
   - **History integrity:** `close_open_calls()` (`harness/history.rs:90-119`) patches synthetic tool results for cancelled/interrupted tool calls, `bounded()` shifts truncation boundaries past `role == "tool"` so results are never orphaned (`harness/history.rs:175-177`), and `repair_call_arguments()` (`llm/mod.rs:189-195`, `llm/openai.rs:167-185`) replaces torn JSON arguments with `{}` before replay.

4. **Agent Protocol & Subagent Lifecycle (`#1, #3`):**
   - **Read-Only Mentor vs. Executor (Phase 1 question):** Enforced structurally at two layers in `src-tauri/src/tools/mod.rs:21-48, 171-180`: `ToolPolicy::ReadOnly` exposes only `["read", "grep", "glob", "todo_write"]` in `schemas(policy)` AND rejects disallowed tools in `tools::run()`. Wired by role at `harness/driver.rs:1539-1543`. Because Mentor has no shell, it **cannot run independent verification scripts** — it relies on file reads + the harness's `acceptance.rs` check output.
   - **Protocol adaptation:** External CLI spawning was deleted in v3 (`docs/HARNESS_MIGRATION.md:70-79`). Instead, `sources/` reads existing CLI configs (Kimi, pi, omp, opencode, Codex, Claude Code, Gemini CLI, killi, env; `sources/mod.rs:43-100`), deduplicates endpoints by `(protocol, normalized_base_url)` (`accounts/registry.rs:50-65`), and imports credentials into `<app_data_dir>/credentials.json` (`0600`), plus in-app OAuth for ChatGPT PKCE, CommandCode, opencode-go, and Muse Code (`login/`). Muse tool-name remapping (`bash` ↔ `run_command`) is handled cleanly at the wire layer (`llm/mod.rs:371-390`). Backup model fallback exists in `harness/turn.rs:205-245` (and safely refuses fallback once any tool has mutated the workspace, `turn.rs:205`), but `backup: None` is hard-coded everywhere (`harness/resolve.rs:326, 338, 571`, `pair_manager.rs:2933, 2944`) with no UI control.
   - **Lifecycle, cleanup & streaming:**
     - `tools/bash.rs:177-273` and `acceptance.rs:296-344` spawn Unix commands in `process_group(0)` and issue `kill -KILL -- -<pid>` on timeout (`MAX_TIMEOUT = 300s`), pipe-holding orphans (`DRAIN_GRACE = 500ms`), and async future `Drop` (on pause/kill/delete).
     - `pair_delete` (`pair_manager.rs:1311-1409`) bumps `run_generation`, cancels both roles, waits up to `TURN_STOP_TIMEOUT` for turns to unwind, preserves/deletes worktree (aborting pair deletion if preservation fails!), then removes `PairManager`, `MessageBroker` (including `monitor_tokens` & `cognitive_sequences`, `message_broker.rs:544-560`), `pair_contexts`, and snapshot file. (Minor leak: `TurnDriver.turn_cancels` entries are only cleared when turns finish, not on delete.)
     - **Streaming storage hygiene:** Token deltas emit ephemeral `pair:message` (`Progress`) events without appending to `state.messages` (`message_broker.rs:365-398`); `cognitive_events` are capped at 50 (`message_broker.rs:1062-1066`); full `pair:state` IPC updates are throttled to 1/s via `StatePace` (`harness/driver.rs:71-116`). Full JSON snapshots rewrite atomically on turn completion (50 MB read cap, `session_snapshot.rs:485`).
     - **Real concurrency bug found:** `tools/todo.rs:67-70` stores todos in a single process-global `static LIST: Mutex<Vec<Todo>>` cleared at `harness/turn.rs:409` — concurrent pairs overwrite and wipe each other's todo lists! Also, in-place pairs sharing a directory have no file-collision guard (only explicitly selected branches are conflict-checked at `pair_manager.rs:120-122`).

5. **Workbench UI/UX, Editing & Scientific Media (`#5, A1`):**
   - Fixed single-window layout (`tauri.conf.json:13-27`, `Dashboard.tsx:23-55`): collapsible left icon rail (`AppShell.tsx:64-134`), center `PairConsole`, fixed-width right `PairOperationsPanel` (`280px` / `xl:320px`, hidden below `lg`). No resizable split handles, no dockable panes, no multi-window/pop-out support.
   - Strong console craft: IME-safe composition tracking (`useCompositionTracker.ts`, `PairConsole.tsx:582-594`), deferred transcript search with match-id anchoring (`PairConsole.tsx:99-280`), keyboard shortcuts + command palette (`CommandPalette.tsx`, `hooks/useShortcuts.ts`).
   - Weak workbench/media capabilities: `ModifiedFileRow` (`PairOperationsPanel.tsx:59-112`) only toggles inline diff — no reveal in Finder/Explorer, no copy path, no open in IDE (`externalLinks.ts:4` allows only `http:`/`https:`/`mailto:`); no code/LaTeX/Lean editor; no KaTeX math (`MarkdownContent.tsx:129-135`); no PDF/HDF5/NPZ/Parquet/CSV or plot comparison; unsent composer drafts live in component-local `useState` (`PairConsole.tsx:80`) inside `<PairConsole key={selectedPair.id} />` (`Dashboard.tsx:36`) and are lost whenever switching pairs; clipboard is wired only for Markdown report export (`reportExport.ts:454`).

6. **Remote Control & HPC Execution (`#2, #8i, A2`):**
   - Strictly local desktop app (`src-tauri/src/lib.rs:242-317`, `tauri.conf.json:29` CSP `connect-src 'self' ipc: http://ipc.localhost`). Zero HTTP/WebSocket daemon, zero headless mode, zero SSH/Slurm orchestration, zero remote artifact sync. Closing the app kills all active turns; recovery relies on local `pair-snapshots/*.json` upon reopening on the same machine.

7. **Workspace Hygiene, Hooks & Safe Deletion (`#7, A6`):**
   - **Strong Git worktree safety (`worktree_manager.rs:438-1311`):** Worktrees live in `.worktrees/pair-<uuid>` registered via `.git/info/exclude` (never touching tracked `.gitignore`), checked out on named `the-pair/<dir>` branches (`--no-track`). `delete_worktree()` rescues detached HEAD commits to `the-pair/rescued-<sha>`, refuses deletion if submodules are dirty (`--ignore-submodules=none`, `worktree_manager.rs:697-703`), nested git repos exist (`926-932`), or untracked files exceed `20,000` files / `200 MB` (`36-39, 916-923`), excludes `REGENERABLE_DIRS` (`git_tracker.rs:27-55`), auto-stashes tracked + untracked changes with fallback Git identity and pops the stash back if verification fails (`960-1049`), preserves `the-pair/*` branches with unique commits (`1249-1266`), and uses `--no-optional-locks` on read-only polls (`git_tracker.rs:133`, `worktree_manager.rs:129`).
   - **Critical physics anti-pattern (`worktree_manager.rs:446, 1023-1024, 1148-1151`):** `git stash push --include-untracked` explicitly omits gitignored files (`// ignored files are never preserved`), and `remove_linked_worktree()` runs `git worktree remove --force --force`, **silently wiping gitignored `.h5`, `.npz`, `.parquet`, checkpoints, and compiled outputs** inside the worktree!
   - **Hooks & tool sandboxing:** Zero `PreToolUse` hooks or soft-trash. `tools/files.rs:202-255` jails `read`/`write`/`edit` inside the workspace (blocking absolute paths, `..`, and symlink escapes) with atomic temp-file+rename (`183-196`), but `tools/bash.rs:157-182` executes arbitrary `sh -c` with **no approval gate and no filesystem/network sandbox** (`docs/HARNESS_MIGRATION.md:20, 365`).

8. **License, Extension Seam & Customization Estimate (`A3, A4, A5`):**
   - Clean `Apache-2.0` (`LICENSE:1-73`); all 21 runtime npm packages verified MIT/Apache-2.0/ISC in `package-lock.json` (only dev-only `appium-mac2-driver` references LGPL `sharp-libvips`, not shipped). Rust dependencies in `src-tauri/Cargo.toml:39-57` are standard permissive crates.
   - Zero plugin seam (`A4 = 1`); extending without forking is blocked for tools, verifiers, UI panels, MCP/ACP, and headless daemonization.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Forking (Not Recommended — Effort: `XL`, High Rebase Risk):**
  - Would require decoupling the Rust backend from `tauri::AppHandle` (`src-tauri/src/lib.rs`, `harness/driver.rs:822`, `message_broker.rs:182`) into a headless daemon crate, replacing the hard-coded 2-role `PairState`/`AgentRole` model (`types.rs:242-480`, `pair_manager.rs`, `message_broker.rs`, `usePairStore.ts` 2,197 LOC) with an N-agent/branching-chat/knowledge-graph schema, adding MCP/ACP and pluggable verifiers (`tools/mod.rs`, `acceptance.rs`), and rewriting the fixed 2-pane UI (`Dashboard.tsx`, `PairConsole.tsx`, `PairOperationsPanel.tsx`) into a dockable multi-window scientific workbench. High rebase conflict risk given upstream's rapid single-maintainer architectural rewrites (e.g., v3 deleted ~19k LOC of CLI layers).

- **If Extending / Composing Without Forking (Blocked):**
  - Only `AGENTS.md`, `SKILL.md` (`skill_discovery.rs:125-141`), and custom OpenAI/Anthropic/Responses endpoints (`ModelsView.tsx`) are exposed. No MCP, ACP, tool registry, verifier hook, UI panel API, or local HTTP/WS IPC exists; it cannot compose as a headless component in a 3-machine `C → A → B` topology.

- **Best Modules & Patterns to Borrow (Recommended — Effort: `S`–`M`, Apache-2.0):**
  1. **Construction-time Read-Only Verifier Policy (`src-tauri/src/tools/mod.rs:21-48, 171-199`):** Dual enforcement (schema omission + runtime dispatch refusal) for read-only reviewers/verifiers — extend with a third `ReadOnlyPlusVerifier` policy for isolated numerical/SymPy/Lean checks.
  2. **PGID Process-Tree Runner with Async-Drop Kill (`src-tauri/src/tools/bash.rs:114-273`, `src-tauri/src/acceptance.rs:296-344`):** `process_group(0)` + `kill -KILL -- -<pid>` on timeout, pipe-holding orphan children (`DRAIN_GRACE`), AND `impl Drop for Running` when `tokio::select!` cancels the tool future, plus bounded 16 MB ring-buffer tail capture.
  3. **Lossless Git Worktree Manager (`src-tauri/src/worktree_manager.rs:368-1311` + `src-tauri/src/git_tracker.rs:27-98`):** Named worktree branches, `.git/info/exclude`, `--no-optional-locks`, submodule/nested-repo/size-cap refusals, stash-with-rollback, detached-HEAD rescue branches, and redundant-branch CAS deletion (`update-ref -d <ref> <head>`). **Must add one surgical physics guard before `remove_linked_worktree()`:** run `git status --ignored --porcelain -z` and refuse/archive non-regenerable gitignored scientific artifacts (`.h5`, `.npz`, `.parquet`, `.pdf`, checkpoints) before `--force --force` deletion.
  4. **Multi-Protocol LLM Resilience & History Repair (`src-tauri/src/llm/mod.rs:184-240, 443-531`, `src-tauri/src/harness/history.rs:90-178`):** Account-shared 429 cooldown map across concurrent agents, `Delta::Discard` + UI retraction on mid-stream retry, `close_open_calls()` orphan tool-call repair, `repair_call_arguments()`, and tool-boundary-safe sliding truncation.
  5. **Atomic Crash-Safe Persistence & Credential Isolation (`src-tauri/src/session_snapshot.rs:448-575`, `src-tauri/src/accounts/store.rs:64-149, 236-318`, `src-tauri/src/accounts/types.rs:95-189`):** `fsync` + parent-dir `fsync` + rename with quarantine backups for unreadable files, `0600` credential storage preserving unknown newer schemas, and IPC secret/header masking.
  6. **Changed-File Evidence Coverage Gate (`src-tauri/src/quality_gate.rs:64-143`, `src-tauri/src/harness/driver.rs:820-867`):** Checking that reviewer evidence explicitly covers every modified file (fixing the bare-`TASK_COMPLETE` bypass at `harness/driver.rs:654`) plus `run_generation` fencing so stale/cancelled turns can never mutate live state. *(Do NOT borrow `tools/todo.rs:67-70` as-is — scope todo state per turn/agent instead of a process-global static.)*
