# Source-Code Audit: `zangzelin/TR-Research`

- **URL:** https://github.com/zangzelin/TR-Research
- **Audited Commit:** `aa1f554` (`aa1f554303a218b1a6d6a9808b9a3a117ae696cb`, `2026-12-03`)
- **Verified License:** MIT (`LICENSE:1-21`, `Cargo.toml:7`; Copyright (c) 2026 alphaXiv retained; UI dependencies in `ui/package.json` are permissive MIT/Apache-2.0 — `@xyflow/react`, `@codemirror/*`, `@tanstack/*`, `@base-ui/react`, `katex`, `pdfjs-dist`, `@xterm/xterm` — with zero `tldraw`/watermark/AGPL traps)
- **Track:** Tier-1 — Track A: Dedicated Research Harnesses, `OpenResearch` Forks & Physics/Lean Workbenches
- **Primary Stack:** Rust (`axum` 0.8, `rusqlite` bundled SQLite, `agent-client-protocol` 2.2, `tao`/`wry` desktop webview, `rust-embed`, 4 workspace crates: `orx-host`, `orx-host-proto`, `orx-keep`, `orx-signals`) + React 19 / TypeScript / Vite / TanStack Router & Query / CodeMirror 6 / `@xyflow/react`
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S` (to extract and generalize TR-Research's ~600-LOC `batch_status` external-ledger pattern onto upstream `OpenResearch` or another backbone; `L` if surgically forking the entire underlying `orx` codebase for physics)

---

## 1. Executive Verdict

`zangzelin/TR-Research` is a tightly scoped, source-only RC1 downstream fork of `alphaXiv/OpenResearch` (pinned to upstream `e9b80a6`, `openresearch-cli` v0.2.30, `README.md:13,44`) whose sole functional addition is a read-only **Research → Batch status** view beside **Experiments** (`src/commands/up/batch_status.rs`, `ui/src/components/BatchStatusPanel.tsx`, `ui/src/batchStatus.ts`, `examples/public-batch/evaluate.py`). Underneath that ~600-LOC delta sits the full `OpenResearch` (`orx`) workbench: one of the strongest open-source local-first research harnesses available, featuring multi-harness & ACP agent orchestration, cross-model MCP delegation, a persistent remote host + auto-bootstrapped `orx-host` Slurm/SSH execution engine with MFA circuit-breaking, declarative multi-signal XML run views, deterministic zero-LLM stop rules, and local LaTeX/Overleaf editing.

For a physics auto-research harness, **TR-Research's own addition (`batch_status`) hits four immediate walls**: (1) it returns `403 FORBIDDEN` on every non-loopback or remote workspace (`src/commands/up.rs:1095-1097`, `src/commands/up/batch_status.rs:22-35`), breaking the Machine A → Laptop C daemon topology; (2) its ledger schema only accepts strictly consecutive rounds `1..N` with binary `"verified" | "invalid"` terminal outcomes and displays only `last`/`current`/`next` while ignoring `scores.json` (`src/commands/up/batch_status.rs:419-458`); (3) it relies on a local OS folder picker (`src/folder_picker.rs:11-13`) and orphans `batch-status-<id>.json` on project deletion; and (4) the inherited `orx` core still lacks a multi-parent claim/derivation DAG, HDF5/NPZ/Parquet/Lean viewers, remote `<media>` pull-back, prompt-cache-preserving side chats, and safe worktree deletion checks. **Takeaway:** Do **not** fork `zangzelin/TR-Research` over upstream `alphaXiv/OpenResearch`; instead, **borrow** TR-Research's defensive read-only ledger verification pattern (`O_NOFOLLOW` root walk, duplicate-key fail-closed parsing, triple-ID run-attempt matching) and apply it to upstream `OpenResearch` (if choosing `orx` as a surgical-fork backbone) or to a custom harness.

---

## 2. Verified Architecture & Code Map

```text
TR-Research/
├── Cargo.toml                         # Workspace root: `orx` bin + 4 core crates (MIT)
├── SYSTEM_PROMPT.md                   # Embedded agent playbook with `<file>` / `<run>` citation rules
├── agent-skills/                      # 15 bundled `orx-*` skills (compute, runs, tree, figures, paper, lit-review...)
├── examples/public-batch/evaluate.py  # [TR-Research] Synthetic 4-point MAE toy evaluator writing state.json + scores.json
├── crates/
│   ├── orx-host-proto/                # Frozen wire/disk RPC protocol v5 (FROZEN.md + append-only fixtures)
│   ├── orx-host/                      # Self-bootstrapped remote binary (`serve` stdio RPC + detached `wrap` per run)
│   ├── orx-keep/                      # Detached setsid/Job-Object process keeper surviving server restarts
│   └── orx-signals/                   # Bounded log-to-signal/table fold shared identically across host & laptop
├── src/
│   ├── commands/
│   │   ├── up.rs                      # 16.6k-LOC Axum HTTP/SSE/WS dashboard server (embeds ui/dist via rust-embed)
│   │   ├── up/batch_status.rs         # [TR-Research] Local-only read-only batch ledger API (462 LOC) + tests.rs
│   │   ├── up/agent_tools.rs          # Internal MCP tool handlers (delegate, wait, chats, send, request_env, cancel)
│   │   ├── up_remote.rs               # Laptop-side SSH tunnel gateway + protocol v8/v9 version negotiation
│   │   ├── remote_host.rs             # Persistent headless remote daemon (`ensure`/`attach`/`stop`, Unix socket)
│   │   ├── mcp.rs                     # `orx mcp` stdio JSON-RPC 2.0 bridge (approvals + orchestration tools)
│   │   ├── app.rs                     # Single-window native desktop shell (`tao` + `wry` WKWebView/WebView2/WebKitGTK)
│   │   ├── delete.rs                  # Human-only interactive DB/CLI deletion guard (blocks agent sessions)
│   │   └── serve.rs                   # Loopback run-store SSE daemon (`orx serve`)
│   ├── engine/
│   │   ├── view.rs                    # Declarative XML run-view compiler (`<signal>`, `<chart>`, `<stats>`, `<table>`, `<media>`)
│   │   ├── rules.rs                   # Deterministic zero-LLM stop/ask rules (`nonFinite`, `compare`, `worseThanParent`...)
│   │   ├── watch.rs                   # Cheap tool-free LLM run watcher on bounded log digests
│   │   ├── media.rs                   # Run `<media>` image gallery scanner (currently `local_job` only)
│   │   ├── adapters/{slurm,ssh,local,k8s,ray,modal,hf,openresearch,vercel}.rs
│   │   └── transport/{mod.rs,ssh.rs,askpass.rs}  # Multiplexed SSH ControlMaster, Keychain/Askpass relay, auth breaker
│   ├── local/
│   │   ├── harness/{mod.rs,claude.rs,codex.rs,opencode.rs,cursor.rs,antigravity.rs,acp.rs,managed.rs}
│   │   ├── acp.rs                     # ACP v1 client + 9 built-in presets + user custom ACP agents
│   │   ├── chat/{mod.rs,delegation.rs,handoff.rs,subagent.rs,adoption.rs,instructions.rs}
│   │   ├── experiments.rs             # Single-parent experiment tree coupled to `orx/<slug>` Git branches
│   │   ├── git.rs                     # Per-session worktrees, diffs, branch management
│   │   ├── files.rs                   # Durable per-project Artifacts folder (`<data_dir>/files/<slug>/`)
│   │   ├── latex.rs & overleaf*.rs    # Local TeX (`latexmk`/pdflatex/xelatex/lualatex/tectonic) + Overleaf live sync
│   │   ├── remote_cleanup.rs          # Queued remote run-dir GC (keeps 3 newest + tensorboard/)
│   │   └── user_skills.rs             # Uploaded + mirrored harness SKILL.md management
│   ├── folder_picker.rs               # Native OS folder dialogs (`osascript`/Win32 `rfd`/`zenity`/`kdialog`)
│   └── store.rs                       # 17.1k-LOC bundled SQLite (`orx.db`) schema & queries
└── ui/src/
    ├── App.tsx                        # 3-pane workbench shell + [TR-Research] `researchHome` view (lines 1776-1778, 1997)
    ├── batchStatus.ts                 # [TR-Research] Strict runtime response validator for `/batch-status`
    ├── components/BatchStatusPanel.tsx# [TR-Research] Collapsible batch ledger UI with triple-ID run matching
    ├── components/{TreeView,ExperimentLineage,ExperimentsTable}.tsx  # ReactFlow tree + Git-graph lineage rail
    ├── components/run/{RunPage,Watch,blocks/*}.tsx                   # Declarative XML view block renderers
    ├── components/{ChatPanel,FileViewer,CodeEditor,WorktreeTab,ArtifactsTab,MediaPreview,PdfPreview,CsvTable}.tsx
    └── {transcriptTree,panelLayout,composerStash,clipboard,fileSync,katexHealing}.ts
```

**Exact subsystem entry points:**
- **TR-Research fork delta:** `src/commands/up.rs:54,1095-1097`, `src/commands/up/batch_status.rs:1-462`, `src/folder_picker.rs:11-13`, `ui/src/batchStatus.ts:1-41`, `ui/src/components/BatchStatusPanel.tsx:1-99`, `ui/src/App.tsx:97,1776-1778,1997`, `ui/src/api.ts:2264,2543-2544,3626`, `ui/src/components/WorkspaceTools.tsx:70`, `examples/public-batch/evaluate.py:1-47`, `e2e/tests/public-research.spec.ts:1-74`.
- **Storage & DB:** `src/store.rs:55-72` (data dir resolution), `src/store.rs:1262-1752` (SQLite tables), `src/store.rs:273-280` (plain append-only `run-logs/<id>.log`).
- **Agent runtime & protocols:** `src/local/harness/mod.rs:1-32`, `src/local/acp.rs:9-169`, `src/commands/mcp.rs:83-220`, `src/commands/up/agent_tools.rs:76-219`, `crates/orx-keep/src/keeper.rs:58-124`.
- **UI/windowing:** `src/commands/app.rs:1216-1283`, `ui/src/panelLayout.ts:1-27`, `ui/src/workspaceTabs.ts:38-80,246-331`, `ui/src/components/FileViewer.tsx:142-250,504-508`.
- **Remote/HPC:** `src/commands/remote_host.rs:31-180`, `src/commands/up_remote.rs:41-220`, `src/engine/adapters/slurm.rs:57-217`, `src/engine/transport/ssh.rs:39-212`, `src/engine/transport/askpass.rs:17-180`, `crates/orx-host-proto/src/lib.rs:5-178`.
- **Extension hooks:** `src/local/user_skills.rs:1-68`, `src/local/acp.rs:69-218`, `src/engine/view.rs:8-30`, `src/engine/rules.rs:12-67`, `agent-skills/orx-customize/SKILL.md:1-66`.

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score | Code-Cited Justification |
| :--- | :---: | :--- |
| **#1 Model-Agnostic Runtime** | **5** | Native `Harness` trait for Claude Code, Codex, OpenCode v1/v2, Cursor, Antigravity (`src/local/harness/mod.rs:20-31`) + ACP v1 with 9 presets & arbitrary custom binaries (`src/local/acp.rs:96-169`) + custom OpenAI-compatible/local endpoints (`agent-skills/orx-customize/SKILL.md:58`) + mid-chat harness switching (`src/local/chat/mod.rs:2247-2351`). |
| **#2 Simulation / Experiment Tracker** | **4** | Multi-observable XML run views (`src/engine/view.rs:8-30`), bounded cross-host signal folding (`crates/orx-signals/src/lib.rs:160-213`), deterministic stop/ask rules (`src/engine/rules.rs:36-67`), Slurm/SSH/K8s/Ray/Modal backends, ReactFlow + rail lineage (`TreeView.tsx`, `ExperimentLineage.tsx`), plus TR-Research's read-only batch verification card (`batch_status.rs`). Held back from 5 by single-parent Git-branch tree coupling (`src/store.rs:1427`), local-only `<media>` galleries (`src/engine/media.rs:165-188`), and TR-Research's rigid local-only `verified\|invalid` ledger (`batch_status.rs:22-35,445-450`). |
| **#3 Subagents & Lifecycle** | **4** | Cross-model MCP delegation (`delegate`, `subscribe`, `wait` up to 1800s, `chats`, `send`, `answer`, cascading `cancel`, `src/commands/up/agent_tools.rs:76-219`), permission ceiling attenuation (`src/local/chat/delegation.rs:121-157`), restart-surviving process keepers with SIGSTOP-walk-SIGKILL tree teardown (`crates/orx-keep/src/unix.rs:274-326`), memory-aware idle reaper (`src/local/agent_lifecycle.rs:10-58`). Deducted for unlocked default `shared` worktrees (`agent_tools.rs:102`), unguarded force worktree removal (`src/local/git.rs:1494-1515`), and O(turn) 75ms streaming SQLite rewrites (`src/local/chat/mod.rs:44-55`). |
| **#4 Side Chat & Chat Tree** | **3** | Real message-level tree (`chat_messages.parent_id`, `ui/src/transcriptTree.ts:20-84`), sibling edit/retry forks (`src/local/chat/mod.rs:6907-7106`), native Claude `--resume` + `fork_at` (`src/local/chat/mod.rs:11011-11019`), split-pane side chats (`open_side_chat`, `mod.rs:8903-8945`), and Claude delegate cache TTL control (`delegation.rs:75-94`). Deducted because side chats drop native cache continuity (`native_session_id: None`, injecting a truncated text snapshot, `mod.rs:11088-11161`), `playbook_md` embeds mutable run/experiment counts into the system prompt (`src/local/opencode.rs:233-243,390`), UI lacks recursive side chats (`WorkspaceTools.tsx:87-170`), and there is no distill/merge-back action. |
| **#5 Explorer, Editing & Media** | **4** | Live worktree & branch browsers + unified diffs (`WorktreeTab.tsx`, `GitDiff.tsx`), durable Artifacts dir (`src/local/files.rs`), OS reveal/external-editor/copy-path (`FileTreeActions.tsx:18-28,163-168`, `FileViewer.tsx:504-508`), inline `<file>`/`<run>` chat anchors (`SYSTEM_PROMPT.md:66-72`), CodeMirror 6 editing with conflict checks (`fileSync.ts`), local LaTeX compilation (`src/local/latex.rs`) + Overleaf live sync (`overleaf_live.rs`), PDF.js, sortable CSV, HTML/image/audio/video. Deducted for lacking HDF5/NPZ/Parquet inspectors (`FileTypeIcon.tsx:62`), `.ipynb` rendering (`src/local/files.rs:300`), and Lean 4 infoview. |
| **#6 Knowledge Graph** | **1** | No claim/derivation/artifact DAG or typed logical edges; only a single-parent experiment tree (`local_experiments.parent_experiment_id`, `src/store.rs:1427`) in opaque SQLite (`orx.db`), inline `<file>`/`<run>` tags, and linear chat milestone summaries (`src/store.rs:1718-1741`). |
| **#7 Workspace Hygiene & GC** | **3** | Injects harness files via `.git/info/exclude` without dirtying `.gitignore` (`src/local/opencode.rs:329-364`), separates durable Artifacts from ephemeral worktrees (`SYSTEM_PROMPT.md:27-29`), queues background remote run GC keeping 3 newest dirs + `tensorboard/` (`src/local/remote_cleanup.rs:33-97`), and preserves tracked `.agents/hooks.json` (`src/local/harness/antigravity.rs:772-782`). Deducted for permanent file/artifact deletion without soft-trash or reference checks (`src/commands/up.rs:4959-4962`, `src/local/files.rs:520-525`), force worktree deletion (`src/local/git.rs:1503-1515`), and orphaned TR-Research `batch-status-<id>.json` bindings (`batch_status.rs:104`). |
| **#8 Physics-Specific Affordances** | **3** | Strong computational-physics primitives: multi-observable XML charts (`x-scale`/`y-scale`, custom `x`, `src/engine/view.rs:25-27`), deterministic `nonFinite` (NaN/Inf) and `compare` threshold rules (`src/engine/rules.rs:38-45`), full Slurm `#SBATCH`/`--sbatch-arg` + MFA-safe SSH (`src/engine/adapters/slurm.rs:88-119`), local LaTeX + Overleaf + KaTeX (`src/local/latex.rs`), and TR-Research's evaluator-verified batch concept. Lacks HDF5/NPZ/Parquet inspection, automated Slurm artifact pull-back, uncertainty/regime sweep matrices, and Lean/CAS integration. |
| **A1 Workbench UI/UX** | **4** | Polished React 19 + Base UI + TanStack workbench with preview/pinned tabs, keyboard shortcuts, URL-persisted pane state, per-chat composer stash & failed-send merge recovery (`composerStash.ts:95-110`), WebKit-safe PNG clipboard copy (`clipboard.ts:30-51`), and native cross-platform webview. Limited to a fixed 3-pane layout with one right drawer (`panelLayout.ts:1-27`) and a strictly single-window desktop shell (`NewWindowResponse::Deny`, `src/commands/app.rs:1279-1283`). |
| **A2 Remote Control & HPC** | **4** | Core `orx` remote/HPC stack is reference-grade: persistent headless Unix daemon on Machine A (`src/commands/remote_host.rs`), Laptop C SSH-tunnel gateway with version-skew tolerance (`src/commands/up_remote.rs:47-53`), and auto-bootstrapped `orx-host` + Slurm `squeue`/`sacct` + SSH ControlMaster + Askpass/Keychain + MFA auth breaker (`src/engine/transport/mod.rs`, `ssh.rs`, `askpass.rs`). Held to 4 because **TR-Research's own `batch-status` endpoint is hard-blocked (`403`) on remote workspaces** (`src/commands/up/batch_status.rs:22-35`, `ui/src/App.tsx:1776`), `<media>` galleries are local-only (`src/engine/media.rs:165`), and non-log artifact pull-back from Slurm nodes is manual. |
| **A3 Forkability & Modularity** | **3** | Clean Cargo workspace (`orx-host`, `orx-host-proto`, `orx-keep`, `orx-signals`) + `arc/*.md` invariants + frozen contract tests (`tests/contracts/`, `e2e/`). However, core files are huge monoliths (`src/local/chat/mod.rs` 19.3k LOC, `src/store.rs` 17.2k LOC, `src/commands/up.rs` 16.6k LOC, `ui/src/components/ChatPanel.tsx` ~8k LOC), giving deep forks high rebase risk (`L`). TR-Research itself is a frozen RC1 fork at `e9b80a6`, making upstream `OpenResearch` strictly preferable as a fork base. |
| **A4 Extension Surface** | **3** | Extensible on the agent/experiment axis via custom ACP agents (`src/local/acp.rs`), OpenAI-compatible endpoints, uploaded/mirrored `SKILL.md` skills (`src/local/user_skills.rs`), LaTeX templates, XML run views (`src/engine/view.rs`), regex signal patterns, and JSON stop rules. Zero UI plugin system or backend extension hook: adding a tab or scientific viewer requires editing `up.rs`, `App.tsx`, `api.ts`, and recompiling both Vite and Rust (`rust-embed`). |
| **A5 License & Packaging** | **4** | Clean MIT license (`LICENSE:1-21`, `Cargo.toml:7`), permissive frontend dependencies (`ui/package.json`), local-first single-binary deployment (`rust-embed` + bundled SQLite + pure-Rust `rustls`). Deducted because TR-Research RC1 ships source-only with no desktop installer (`README.md:13`) and retains upstream optional alphaXiv cloud/telemetry routes (`src/commands/up.rs:1287-1383`). |
| **A6 Safety Invariants** | **4** | Outstanding hardening: `O_NOFOLLOW` root-walk & hard-link rejection in `batch_status.rs:151-248`, triple-ID run matching (`BatchStatusPanel.tsx:59-62`), at-most-once `started` fences & verified kill-tree proofs (`crates/orx-host-proto/FROZEN.md:42-48`), SSH route pinning + MFA breaker, agent-blocking `orx delete` (`src/commands/delete.rs:12-27,75-87`), and symlink-guarded artifact cleanup (`src/local/files.rs:104-144`). Deducted for unguarded `remove_dir_all` + `git worktree remove --force` (`src/local/git.rs:1494-1515`), non-trash file deletion (`src/commands/up.rs:4959-4962`), and orphaned `batch-status-<id>.json`. |

---

## 4. Source-Code Probe Findings

### Probe A — TR-Research Delta: Local Evaluator-Verified `Research` View (`OpenResearch#1403` Mirror)
- **What it actually implements:** TR-Research adds a `Research` button beside `Experiments` in `ui/src/components/WorkspaceTools.tsx:70`, gated strictly to non-scratch, non-demo **local** projects (`runtime.kind === "local"`, `ui/src/App.tsx:1776-1778,1997`). Clicking it opens `BatchStatusPanel.tsx`, which queries `GET/POST /api/projects/{id}/batch-status` (`src/commands/up/batch_status.rs:22-87`).
- **Defensive filesystem & schema hardening (worth borrowing):**
  - Never accepts a path over HTTP (`req.uri().query().is_some()` and non-empty body return `400`, `batch_status.rs:48-56`); `POST` invokes the native OS folder dialog (`crate::folder_picker::pick_batch_folder`, `src/folder_picker.rs:11-13`) and persists `<data_dir>/batch-status-<project_id>.json` via `0o600` atomic write (`batch_status.rs:104-117`).
  - `open_regular()` walks from `/` component-by-component with `libc::openat(..., O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)` and rejects `meta.nlink() > 1` on Unix (`batch_status.rs:151-194`), and uses `FILE_FLAG_OPEN_REPARSE_POINT` with no-delete sharing on Windows (`lines 196-248`), blocking post-bind symlink/FIFO/hard-link swaps (`batch_status/tests.rs:152-182`).
  - Uses custom `unique_map` deserialization to fail closed on duplicate JSON keys (`batch_status.rs:275-300`), strips foreign project error text (`lines 342-349`), and enforces triple-ID matching (`projectId`, `experimentId`, AND `runId`) in `BatchStatusPanel.tsx:59-62` so retries never silently link the wrong attempt (`e2e/tests/public-research.spec.ts:47-74`).
- **Hard limitations & fork bugs:**
  - **Local-loopback only:** `local_dashboard` requires `remote_auth.is_none() && Reach::Loopback && remote_instance_id.is_none()` (`src/commands/up.rs:1095`), so both SSH remote hosts and `--host 0.0.0.0` receive `403 FORBIDDEN` (`batch_status.rs:22-35`).
  - **Rigid binary schema & dropped metrics:** Only `schemaVersion == 1`, strictly sequential round keys `1..=latest`, at most one unsettled `current` round, and terminal `evidenceStatus` in `{"verified", "invalid"}` are accepted (`batch_status.rs:350,419-456`). The UI renders only `last`, `current`, and `next` (`BatchStatusPanel.tsx:88-91`) — no full round history table, and `scores.json` written by `examples/public-batch/evaluate.py:41` is never read.
  - **Orphaned binding on project delete:** `delete_project_inner` (`src/commands/up.rs:3625-3725`) never removes `<data_dir>/batch-status-<id>.json`.

### Probe B — Data Model & Graph Schema (`#2`, `#6`)
- **Opaque SQLite + append-only logs:** All project, experiment, run, chat, subscription, watch, and Overleaf metadata lives in bundled SQLite (`orx.db`, `src/store.rs:3-6,1262-1752`). Only run logs (`run-logs/<id>.log`, `src/store.rs:273-280`), project files/artifacts, and TR-Research's external `state.json` are plain text.
- **Single-parent tree coupled to Git branches:** `local_experiments` has a single nullable `parent_experiment_id TEXT` (`src/store.rs:1424-1439`). Every `create_experiment` forks a dedicated `orx/<slug>` Git branch off its parent's branch or `baseline_branch` (`src/local/experiments.rs:362-366`). Re-parenting is supported with cycle prevention (`move_experiment`, `experiments.rs:224-287`), and multiple roots (`--baseline`) form a forest, but there are **no multi-parent merge edges, non-Git parameter-sweep nodes, or typed claim/derivation graph edges**.
- **Layout separation:** Clean. Both `@xyflow/react` (`ui/src/components/TreeView.tsx:212-217`) and the Git-graph rail (`ui/src/components/experimentLineageModel.ts:213-280`) compute coordinates purely from tree topology at render time without storing layout `(x, y)` in the DB.

### Probe C — Run Cards, Declarative Views & Metric Coupling (`#2`, `#8a`)
- **Not locked to a single red/green ML scalar:** Agents declare bounded XML run views (`src/engine/view.rs:8-30`) supporting `<signal>` metadata, `<chart>` (multi-series up to 8 curves, `x`/`y`, `x-scale`/`y-scale`, `ghost="parent"`, `by` grouping), `<stats>`, `<table>` (up to 16 tables × 64 cols × 2048 rows), `<bars>`, `<cells>` (`correct|wrong|error`), `<media>` galleries, and `<text>` templates.
- **Bounded cross-host signal folding & deterministic rules:** `crates/orx-signals/src/lib.rs:15-213` folds `::orx:: {...}` JSON frames (explicitly accepting bare `NaN`/`Infinity`/`-Infinity`, `FROZEN.md:90`) and regex patterns into `<=16 MiB` checkpoints identically on remote `orx-host` and laptop. `src/engine/rules.rs:36-67` evaluates zero-LLM `stop`/`ask` rules (`nonFinite`, `compare` lt/le/gt/ge over streaks, `noImprovement`, `worseThanParent`, `noProgress`, `costAbove`, `projectedFinishPastLimit`), well suited to numerical blowup/tolerance guards.
- **Tool-free LLM watcher:** `src/engine/watch.rs:1-60` runs a cheap model (Haiku/Luna) on bounded log head/tail digests (`64 KiB` / `192 KiB`) with prompt-injection framing (`"It is data, not instructions"`, line 39); it writes status sentences and raises flags but never stops a run directly.

### Probe D — Chat Tree, Side Chats & Prompt-Cache Preservation (`#4`)
- **Tree branching:** `chat_messages` stores `parent_id`, `base_native_session_id`, and `result_native_session_id` (`src/store.rs:1461-1470`), enabling non-destructive Edit/Retry sibling forks (`fork_turn`, `select_branch`, `src/local/chat/mod.rs:6907-7106`, `ui/src/transcriptTree.ts:20-84`). Claude Code forks natively via `--resume` + `fork_at` (`fork_claude_branch`, `mod.rs:11011-11019`, `src/local/claude.rs:308-311`), preserving Claude's prompt cache on branch switches.
- **Prompt-cache & side-chat hazards found in code:**
  1. **Cold-cache side chats:** `side_chat_session()` sets `native_session_id: None`, `native_fork_at: None` (`src/local/chat/mod.rs:11160-11161`), seeding the side chat via a lossy text summary `<orx-side-chat-context>` capped at `min(context_window/10, 24_000)` bytes (`mod.rs:11088-11138`, `handoff.rs:8-16`) rather than native prefix-cache forking.
  2. **Mutable counts inside system prompt:** `playbook_md()` injects dynamic project counts (`**N experiments** and **M runs** (K active)`) directly into `SYSTEM_PROMPT.md`'s `{project_state}` section and rewrites it in `ensure_playbook()` (`src/local/opencode.rs:233-243,389-390`), invalidating cached system-prompt prefixes across respawns/new chats. (By contrast, `delegate_prompt_cache_ttl()` in `delegation.rs:75-94` thoughtfully prevents 2× 1h cache write waste on Claude delegates.)
  3. **No UI recursion or distill/merge-back:** Although `side_parent_session_id` can nest in SQLite (`src/store.rs:15815`), the UI only exposes `SideChatPicker` for the primary left session (`WorkspaceTools.tsx:87-170`, `App.tsx:2488`), and there is no structured "distill & merge back to parent" workflow (only raw MCP `send`/`read`).

### Probe E — Agent Protocol, Subagents & Streaming Amplification (`#1`, `#3`)
- **Multi-harness & ACP:** `Harness` trait (`src/local/harness/mod.rs:1-32`) + `agent-client-protocol = "2.2"` (`src/local/acp.rs:9-169`) cleanly unifies Claude Code, Codex, OpenCode, Cursor, Antigravity, 9 ACP presets, custom ACP executables, and local model servers, with mid-chat switching (`switch_agent`, `mod.rs:2247-2351`).
- **MCP delegation & process containment:** `orx mcp` (`src/commands/mcp.rs:83-220`) relays `approve` (Claude permission gate) and 12 orchestration tools (`src/commands/up/agent_tools.rs:76-219`) with SHA-256 session-scoped tokens (`delegation.rs:42-48`), idempotent `clientRequestId` keys (`delegation.rs:161-178`), permission rank attenuation (`delegation.rs:121-157`), and detached `orx-keep` process keepers with SIGSTOP-walk-SIGKILL descendant teardown (`crates/orx-keep/src/unix.rs:274-326`) and memory-aware idle reaping (`src/local/agent_lifecycle.rs:10-58`).
- **Two concrete warts:**
  1. **Streaming storage amplification:** Explicitly documented at `src/local/chat/mod.rs:44-55` — *"Every flush re-broadcasts (and re-persists) the FULL assistant message, so uncapped tool outputs make each 75ms SSE frame O(total tool output) for the whole turn."* While `TOOL_TEXT_CAP = 16_000` bounds individual tool outputs, long multi-tool turns still rewrite the full `parts_json` row to SQLite up to ~13 Hz.
  2. **Shared-worktree edit collisions:** `delegate` defaults to `worktree: "shared"` (`agent_tools.rs:102`) and side chats share the parent worktree (`mod.rs:11094`) with no file-lock or collision visibility.

### Probe F — Workbench UI/UX, Editing & Scientific Media (`#5`, `A1`)
- **Strong research editing & tracing:** Full OS file tracing (Reveal in Finder/Explorer, Open in External Editor, Copy Path, `FileTreeActions.tsx:18-28,163-168`, `FileViewer.tsx:504-508`), inline clickable `<file path lines exp/>` and `<run id/>` anchors (`SYSTEM_PROMPT.md:66-72`), live CodeMirror 6 editing with conflict resolution (`fileSync.ts`), local `latexmk`/TeX/`tectonic` compilation with shell-escape disabled (`src/local/latex.rs:1-120`), Overleaf live Socket.IO sync (`src/local/overleaf_live.rs`), PDF.js preview, sortable CSV, HTML/image/video/audio previews, WebKit-safe pixel PNG copy (`clipboard.ts:30-51`), and failed-send draft recovery (`composerStash.ts:95-110`).
- **Windowing & scientific format gaps:** Fixed 3-pane layout with one right tabbed drawer (`panelLayout.ts:1-27`) and single-window `tao`/`wry` desktop shell (`NewWindowResponse::Deny`, `src/commands/app.rs:1279-1283`) — no split grids or pop-out windows. `.h5`/`.hdf5`/`.npz`/`.npy`/`.parquet` only receive icons (`FileTypeIcon.tsx:62`), `.ipynb` is served as raw JSON (`src/local/files.rs:300`), and there is no Lean 4 infoview.

### Probe G — Remote Control & HPC Execution (`#2`, `#8i`, `A2`)
- **Machine A / B / C architecture:** Persistent headless Unix daemon on Machine A (`orx remote-host`, `src/commands/remote_host.rs:31-180`) survives SSH disconnects; Laptop C attaches via SSH port forward (`src/commands/up_remote.rs:1-220`) while serving its own UI locally with backward-compatible protocol negotiation (`DASHBOARD_PROTOCOL` 8–9). Compute on Machine B uses auto-uploaded single-binary `orx-host` (`crates/orx-host/README.md`) over multiplexed SSH ControlMaster (`src/engine/transport/ssh.rs:182-212`) with `SSH_ASKPASS` + OS Keychain + an **auth circuit breaker** that halts retries after any auth/MFA failure (`src/engine/transport/mod.rs:84-180`, `askpass.rs:17-180`, `arc/remote.md:110-115`).
- **Slurm execution & artifact gap:** `src/engine/adapters/slurm.rs:88-217` generates validated `#SBATCH` scripts (`--no-requeue`, `--sbatch-arg`, batched `squeue`/`sacct`, shared-FS `exit.json` receipts, `orx-signals` folding on the cluster). **However:** live `<media>` galleries reject every backend except `local_job` (`src/engine/media.rs:165-188,204-206`), there is no automated selective artifact pull-back from Slurm/SSH compute directories (users/agents rely on `scp`/`rsync` piggybacking the shared ControlMaster, `agent-skills/orx-compute/references/ssh.md:19`), and TR-Research's `batch-status` endpoint is disabled on remote hosts.

### Probe H — Workspace Hygiene, Hooks & Safe Deletion (`#7`, `A6`)
- **Clean organization & remote GC:** Harness artifacts are excluded via `.git/info/exclude` (`src/local/opencode.rs:329-364`), durable Artifacts live outside worktrees (`src/local/files.rs:34-49`), `remote_cleanup.rs:33-97` sweeps old remote SSH/Slurm dirs while keeping the 3 newest + `tensorboard/` + active source-tar digests, `orx delete` refuses agent sessions and non-TTYs (`src/commands/delete.rs:12-27,75-87`), and `plan_project_artifact_cleanup` refuses symlinked or repo-containing artifact roots (`src/local/files.rs:104-144`).
- **Destructive deletion gaps:** `remove_session_worktree_at` runs `std::fs::remove_dir_all(dir)` + `git worktree remove --force` with **zero check for uncommitted changes, unmerged commits, or gitignored binaries** (`src/local/git.rs:1494-1515`). UI file/artifact deletion calls `std::fs::remove_file` / `remove_dir_all` directly with no soft-trash or reference check (`src/commands/up.rs:4959-4962`, `src/local/files.rs:504-526`).

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Do NOT Fork `zangzelin/TR-Research` Directly
Because `TR-Research` is a frozen RC1 fork of `OpenResearch` (`e9b80a6`) with only ~600 LOC of local-only batch-viewer code and no installers (`README.md:13,44`), forking `TR-Research` would incur double rebase debt against both `zangzelin/TR-Research` and upstream `alphaXiv/OpenResearch`.

### Option 1 — Borrow Modules & Patterns (`S` effort, Recommended for TR-Research Specifically)
Lift and generalize the following self-contained units from `TR-Research`:
1. **`src/commands/up/batch_status.rs` (`open_regular`, `unique_map`, `bounded`, `read_snapshot`) + `ui/src/batchStatus.ts` + `ui/src/components/BatchStatusPanel.tsx`:** Borrow the symlink/hard-link/FIFO-proof root-walk file reader, fail-closed duplicate-key JSON deserializer, and triple-ID `(projectId, experimentId, runId)` run-attempt verification pattern. To make it physics-ready on a remote harness: remove the `local_dashboard` 403 gate (`batch_status.rs:22-35`) via a project-configured relative ledger path, allow non-consecutive/branching parameter-sweep rounds, and extend `terminal` beyond binary `verified|invalid` to tolerance bands, regime tags, and `scores.json` tables.
2. **Core `orx` crates worth borrowing independently (MIT, clean Cargo boundaries):**
   - `crates/orx-signals/` — bounded log-to-signal/table fold with NaN/Inf preservation and checkpoint resumption.
   - `crates/orx-keep/` — restart-surviving detached process keeper with SIGSTOP-walk-SIGKILL descendant cleanup.
   - `crates/orx-host/` + `crates/orx-host-proto/` — zero-daemon single-binary SSH/Slurm wrapper with at-most-once fences and verified containment proofs.
   - `src/engine/view.rs` + `src/engine/rules.rs` — declarative XML run-view compiler and zero-LLM deterministic stop/ask rule engine.

### Option 2 — Extend Upstream `OpenResearch` Without Forking (`S`–`M` effort)
Without touching Rust/React source, you can already add physics capabilities via:
- **Custom skills (`orx skills add`):** Physics workflow skills (convergence checks, Slurm job templates, HDF5/NPZ inspection scripts, artifact hygiene) loaded via `src/local/user_skills.rs`.
- **Custom ACP agents & endpoints (`src/local/acp.rs`, `orx agents add-endpoint`):** Plug in Gemini CLI / custom physics/Lean ACP agents.
- **Declarative XML run views + JSON stop rules (`src/engine/view.rs`, `src/engine/rules.rs`):** Define multi-observable convergence plots, NaN/blowup stop rules, and tolerance tables per experiment.
- **LaTeX templates (`orx templates add`):** REVTeX/APS/JHEP manuscript templates compiled locally (`src/local/latex.rs`) and synced to Overleaf.

### Option 3 — Surgical Fork of Upstream `alphaXiv/OpenResearch` (`L` effort, High Rebase Risk)
If adopting `orx` as a full physics backbone, fork **upstream `alphaXiv/OpenResearch`** (not `TR-Research`) and target these exact seams:
- **Graph & sweep data model:** `src/store.rs` (`local_experiments` table + edge table for multi-parent DAG/claim links), `src/local/experiments.rs`, `ui/src/components/TreeView.tsx`. *(High rebase risk: `store.rs` is 17.2k LOC.)*
- **Prompt cache & side-chat fixes:** Move dynamic `{project_state}` counts out of `SYSTEM_PROMPT.md` (`src/local/opencode.rs:200-244`) into turn context; enable native Claude `fork_at` on `open_side_chat` (`src/local/chat/mod.rs:8903-8945,11140-11184`); add a distill/merge-back MCP tool in `src/commands/up/agent_tools.rs`. *(High rebase risk: `chat/mod.rs` is 19.3k LOC.)*
- **Remote media & selective artifact pull-back:** Extend `crates/orx-host-proto/src/lib.rs` and `src/engine/media.rs:165-206` to list/pull bounded plots and small arrays from Slurm/SSH runs.
- **Scientific viewers & safe worktree deletion:** Add HDF5/NPZ/Parquet/notebook renderers in `ui/src/components/FileViewer.tsx` + `src/commands/up.rs`; add dirty/unmerged/gitignored-binary guards to `src/local/git.rs:1494-1515` and soft-trash to `src/commands/up.rs:4959-4962` & `src/local/files.rs:504-526`.
