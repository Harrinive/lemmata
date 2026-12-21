# Source-Code Audit: `SUPERustam/OpenResearch` (CoHyp / `orx`)

- **URL:** https://github.com/SUPERustam/OpenResearch
- **Audited Commit:** `d53eb53` (`2026-09-27` — *"Add a hypothesis tree beside the experiment tree (#12)"*)
- **Verified License:** MIT (`LICENSE:1-25`, Copyright © 2026 alphaXiv; `Cargo.toml:81`). All frontend dependencies in `ui/package.json:175-200` (`@xyflow/react`, `@tanstack/*`, `@xterm/xterm`, `katex`, `react-diff-view`, `refractor`, `lucide-react`) are permissive MIT/ISC/BSD — zero watermark/commercial UI traps.
- **Track:** Tier-1 — Track A: Dedicated Research Harnesses, `OpenResearch` Forks & Physics/Lean Workbenches
- **Primary Stack:** Single-crate Rust binary (`orx` v0.2.8: `tokio`, `axum` 0.8, `rusqlite` bundled WAL, `rust-embed`, `portable-pty`, `rustls`, `tokio-tungstenite`) + embedded React 19 / TypeScript / Vite / Tailwind / `@xyflow/react` SPA (`ui/dist/` committed in repo) + macOS `.app` wrapper (`objc2`).
- **Strategic Verdict:** **CANDIDATE BACKBONE — SURGICAL FORK**
- **Customization Effort:** **L**

---

## 1. Executive Verdict

`SUPERustam/OpenResearch` (branded *CoHyp CLI / `orx`*) is an active drop-in fork of `alphaXiv/OpenResearch` that delivers the most complete self-hosted local-first research workbench in Track A: a single static Rust binary orchestrating 5 coding-agent CLIs (`claude`, `codex`, `opencode` V1/V2 + local models, `cursor`, `agy`), 9 compute backends (including native SSH and Slurm via login-node `sbatch`/`squeue`/`sacct`), a persistent remote-host daemon with SSH-tunneled web gateway (`orx up --remote`), inline LaTeX compilation plus real-time Overleaf OT sync, KaTeX Markdown/PDF/SVG rendering, and — in HEAD PR #12 — a decoupled **Hypothesis Tree** beside the Experiment Tree (`open`/`testing`/`supported`/`refuted`/`inconclusive`, no Git branch) alongside per-experiment artifact menus and a project chat-attachment browser.

For computational and theoretical physics, four hard walls block direct out-of-the-box adoption: (1) **destructive cleanup & missing data hygiene** (`git worktree remove --force` + `remove_dir_all` on session delete with zero unmerged-commit or gitignored-binary checks, and direct unlinking of artifacts with no soft-trash or link checks); (2) **broken chat-tree rewind & prompt-cache churn** (rewinding `native_session_id` on `fork_turn`/`select_branch` never kills or forks resident Claude/Codex/OpenCode workers, and mutable experiment/run counts are rewritten into the system prompt playbook); (3) **HPC & scientific-data gaps** (Slurm lacks `--cpus-per-task`/`--mem`/`--nodes`/`--ntasks`/`--array`, polls at a fixed 5s/2s rate with no artifact pull-back beyond stdout `log`, and the viewer cannot inspect `.h5`/`.npz`/`.parquet`/`.ipynb`/`.lean`); and (4) **high fork-maintenance friction** empirically proven by PR #12 itself (**39 files, +2,900 / -241 LOC** across 9k–10k-LOC god-files, 6 i18n catalogs, and committed `ui/dist` bundles). **Takeaway:** It cannot be extended via plugins for physics workflows (no UI/compute/hook plugin surface), so either take a **surgical fork** starting from this PR #12 baseline (effort **L**) or **borrow** its remote-host control channel, Slurm/SSH supervisor, LaTeX/Overleaf modules, and `plan_gate` shell allowlist.

---

## 2. Verified Architecture & Code Map

```text
SUPERustam/OpenResearch/
├── Cargo.toml                     # Single binary `orx` (v0.2.8), bundled SQLite, rustls, rust-embed
├── SYSTEM_PROMPT.md               # Session playbook template injected into every harness
├── SKILL.md & agent-skills/       # 13 embedded skill modules (incl. orx-hypothesis-tree, orx-figures, orx-lit-review)
├── src/
│   ├── main.rs                    # Clap CLI dispatch
│   ├── store.rs (5,387 LOC)       # SQLite WAL schema, migrations, runs/projects/experiments/hypotheses/chat/spawns
│   ├── commands/
│   │   ├── up.rs (9,016 LOC)      # Monolithic axum HTTP/SSE/WS dashboard server + all local API routes
│   │   ├── up_remote.rs (2,721)   # Laptop-side SSH tunnel + local gateway proxy (`orx up --remote`)
│   │   ├── remote_host.rs (1,068) # Persistent headless host daemon, 0600 Unix socket, SHA-256 RemoteAuth
│   │   ├── supervise.rs (1,400)   # Detached restart-idempotent run supervisor & log tailer (9 backends)
│   │   ├── hypothesis.rs (277)    # PR #12 CLI: `orx hypothesis create/list/status/desc/set/source/link/delete`
│   │   ├── agent.rs (238)         # `orx agent spawn` helper-agent delegation (depth 1, max 5 live)
│   │   ├── delete.rs (245)        # Human-only TTY + agent-env-guarded destructive CLI/DB removal
│   │   ├── mcp_gate.rs (292)      # Internal stdio MCP server bridging Claude permission prompts to `orx up`
│   │   └── app.rs                 # macOS `.app` NSApplication Dock wrapper
│   ├── jobs/                      # Execution backends: slurm.rs (603), ssh.rs (700), localbox.rs (499),
│   │                              # kubernetes.rs (1,007), modal.rs (703), hf.rs (507), ray.rs (431), tinker.rs, openresearch.rs
│   └── local/
│       ├── chat/mod.rs (10,402)   # Unified ChatHost, streaming flush, transcript tree, run wakeups, spawn watcher
│       ├── hypotheses.rs (525)    # PR #12 domain service (tree cycle check, sources, origin/test experiment links)
│       ├── experiments.rs (201)   # Git branch-per-experiment creation (`orx/<slug>`)
│       ├── git.rs (2,628)         # Worktrees, initial-snapshot 50MB/1GB exclusion, atomic writes
│       ├── files.rs (648)         # Contained `<data>/files/<slug>/` explorer, MIME presentation, direct delete
│       ├── claude.rs (1,539)      # Persistent `claude --input-format stream-json` host + PGID reaper
│       ├── codex.rs / opencode.rs # Persistent Codex app-server & OpenCode V1/V2 hosts + `playbook_md()`
│       ├── harness/               # `Harness` trait (`mod.rs:250-493`) + claude (3,324), codex (5,785),
│       │                          # opencode (2,545) + opencode_v2 (954), cursor (1,323), antigravity (1,216), plan_gate (716)
│       ├── latex.rs (1,096)       # Local `latexmk`/direct/`tectonic` compiler (`% !TeX program`, no shell-escape)
│       ├── overleaf_live.rs (2,780)# Bidirectional Overleaf socket.io 0.9 operational-transform sync
│       └── user_skills.rs (1,768) # User-uploaded (`SKILL.md`/`.zip`) & mirrored agent skills
├── ui/
│   ├── package.json               # React 19, Vite 6, Tailwind 4, @xyflow/react, @tanstack/*, katex, xterm
│   ├── messages/{ar,en,es,fa,hi,zh-CN}.json  # 6 enforced Paraglide i18n catalogs
│   ├── dist/                      # Committed production bundle embedded via `rust-embed`
│   └── src/
│       ├── App.tsx (2,207 LOC)    # Main 2-pane workbench shell + Experiments | Hypotheses toggle
│       ├── components/            # TreeView, HypothesisTree, HypothesisOverview, ExperimentOverview,
│       │                          # ExpHoverCard, ExperimentArtifactsMenu, ChatPanel, SubagentTab,
│       │                          # WorktreeTab, FileViewer, CodeEditor, MediaPreview, ArtifactsTab, ChatAttachmentsTab
│       └── experimentArtifacts.ts # Slug-prefix heuristic matching experiments to artifact subtrees
└── scripts/dev-slot.mjs           # Isolated worktree port/DB slots (`empty` / `copy` / `live`)
```

- **Backend / API / SSE:** `src/commands/up.rs:466-486` (HTTP routes), `src/local/chat/mod.rs:7163-7213` (SSE `chat.message` emission), `src/local/files.rs:438-444` (2 Hz artifact tree fingerprint).
- **Storage / DB:** `src/store.rs:410-661` (SQLite WAL `orx.db`, schema tables + idempotent `ALTER TABLE` migrations + `user_version = 1` chat-tree backfill at lines `672-705`), `src/store.rs:189-196` (`run-logs/<runId>.log`).
- **Agent Runtime:** `src/local/harness/mod.rs:250-493` (`Harness` trait + 5-entry `registry()`), `src/local/claude.rs:458-609`, `src/local/opencode.rs:196-343`, `src/local/chat/mod.rs:7450-7880` (run wakeup & spawn watchers).
- **UI / Windowing:** `ui/src/App.tsx:231-237, 255-388`, `ui/src/panelLayout.ts:1-17`, `ui/src/components/FileViewer.tsx:125-833`, `ui/src/components/CodeEditor.tsx:19-140`.
- **Remote / HPC:** `src/commands/up_remote.rs:130-282`, `src/commands/remote_host.rs:107-320`, `src/remote.rs:1-228`, `src/jobs/slurm.rs:147-355`, `src/jobs/ssh.rs:171-534`, `src/commands/supervise.rs:640-710, 1045-1147`.
- **Plugin / Skill Hooks:** `src/local/user_skills.rs:1-62, 246-293` (skills only), `src/local/harness/plan_gate.rs:98-132` (Claude `PreToolUse` hook), `src/commands/mcp_gate.rs:55-159` (internal permission bridge only).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score | Code-Cited Justification |
| :--- | :---: | :--- |
| **#1 Model & Agent Agnostic** | **4** | Unified `Harness` trait (`src/local/harness/mod.rs:250-493`) drives Claude Code, Codex, OpenCode (V1+V2 + Ollama/LM Studio/oMLX via `src/local/local_models.rs`), Cursor, and Google Antigravity (`src/local/harness/antigravity.rs`). Deductions: no Gemini CLI or generic ACP adapter; heavy per-CLI glue (`codex.rs` 5.8k LOC, `claude.rs` 3.3k LOC). |
| **#2 Experiment / Sim Tracker** | **3** | Detached supervisor (`src/commands/supervise.rs`) across 9 backends; run cards avoid hard-wired ML scalar coupling by rendering Markdown `description`/`resultMarkdown`, run-status squares, and git diff stats (`ui/src/components/TreeView.tsx:271-395`, `ExpHoverCard.tsx:175-221`, `ExperimentOverview.tsx:152-198`). Deductions: single-parent Git-branch experiments (`src/local/experiments.rs:67-130`), no structured multi-observable/regime-coverage schema, brittle slug-prefix artifact heuristic (`ui/src/experimentArtifacts.ts:42-62`), and logs-only remote collection. |
| **#3 Subagents & Async Wait** | **3** | Durable SQLite `orx agent spawn` (`src/commands/agent.rs:73-179`), private per-session worktrees (`src/local/git.rs:1258-1330`), crash-recoverable claim-tokenized run & spawn wakeups (`src/local/chat/mod.rs:7470-7862`), `SubagentTab.tsx` live nested transcript. Deductions: hard depth-1 cap (`agent.rs:74-81`), no cascade cleanup of child sessions on parent delete (`chat/mod.rs:6057-6102, 7782`), no worktree-collision UI, 75ms full-JSON rewrite amplification (`chat/mod.rs:34, 7153-7213`), and unguarded force-delete of worktrees (`git.rs:1335-1350`). |
| **#4 Side Chat & Chat Tree** | **2** | Real `parent_id` / `active_leaf_id` message tree in SQLite and UI (`src/store.rs:510-519, 651`, `ui/src/transcriptTree.ts:20-84`, `src/local/chat/mod.rs:4488-4643`). Deductions: **native context rewind is broken on resident workers** (`ClaudeHost::acquire_turn` ignores rewound `spec.resume`, `src/local/claude.rs:126-135, 943-953`; no `--fork-session`; constant session IDs across turns); mutable `{project_state}` in system prompt busts prompt cache (`src/local/opencode.rs:160-258`); no recursive side-chat or explicit distill-back flow. |
| **#5 Explorer & Scientific Media** | **4** | Rich viewer (`ui/src/components/FileViewer.tsx`, `MediaPreview.tsx`, `HtmlPreview.tsx`, `ArtifactsTab.tsx`, `ChatAttachmentsTab.tsx`): KaTeX Markdown, SVG/PNG/PDF/audio/video/HTML, `react-diff-view`, conflict-checked `CodeEditor`, local LaTeX compilation (`src/local/latex.rs`), real-time Overleaf OT sync (`src/local/overleaf_live.rs`), `<file>`/`<run>` anchoring (`SYSTEM_PROMPT.md:78-109`), copy path, open in default OS app (`src/editors.rs`). Deductions: no HDF5/NPZ/Parquet/notebook/Lean4 inspectors (`src/local/files.rs:218-274`, `FileViewer.tsx:774-777`), no Reveal-in-Finder, textarea-overlay editor without LSP. |
| **#6 Knowledge Graph / Memory** | **3** | PR #12 (`d53eb53`) adds a first-class Git-branchless **Hypothesis Tree** (`local_hypotheses`, `hypothesis_sources`, `hypothesis_experiments` in `src/store.rs:458-488`, `src/local/hypotheses.rs`) linking claims (`open`/`testing`/`supported`/`refuted`/`inconclusive`) to arXiv/DOI/URL sources and many-to-many `origin`/`test` experiments, paired with `orx discover`/`orx paper` (`agent-skills/orx-lit-review/SKILL.md`). Deductions: strict single-parent tree (`assert_no_cycle`, `hypotheses.rs:275-294`) rather than DAG, opaque SQLite (not Git-diffable plain text), and reparenting is unwired in both CLI (`src/commands/hypothesis.rs:97`) and HTTP (`src/commands/up.rs:2012`). |
| **#7 Workspace Hygiene & GC** | **3** | Clean physical separation (`repos/`, `worktrees/<project>/<session>/`, `files/<slug>/`, `run-logs/`), shared `.git/info/exclude` (`src/local/opencode.rs:265-300`), automatic `>=50 MB` large-file `.gitignore` + `1 GB` import cap (`src/local/git.rs:17-22, 337-457`), atomic writes (`git.rs:477-517`), and disciplined artifact skills (`agent-skills/orx-reports/SKILL.md`). Deductions: no retention/GC for local `run-logs/`, `chat-attachments/`, or remote `~/.orx/runs/`; no reference-aware or soft-trash deletion (`src/local/files.rs:414-434`). |
| **#8 Physics Affordances** | **3** | KaTeX math, multi-engine LaTeX compiler (`latexmk`/`xelatex`/`lualatex`/`tectonic`, `src/local/latex.rs`), live Overleaf sync (`src/local/overleaf_live.rs`), bundled publication plotting/TikZ assets (`agent-skills/orx-figures/assets/orx_figstyle.py`, `orx-tikz-preamble.tex`), Slurm backend (`src/jobs/slurm.rs`), arXiv/OpenAlex literature tools, and PR #12's Hypothesis Tree. Deductions: no convergence/truncation/tolerance run checks, no Slurm MPI/CPU/memory/array directives, no HDF5/NPZ/Parquet/Lean4 viewing, and no remote binary/plot pull-back. |
| **A1 Workbench UI/UX** | **3** | Crisp React 19 SPA with resizable right pane + snap-to-fullscreen (`ui/src/panelLayout.ts`, `App.tsx:231-237`), preview/pinned tabs, integrated `xterm.js` terminal, 6-locale i18n with RTL support, and macOS `.app` bundle (`src/commands/app.rs`). Deductions: fixed 2-column layout (no split screens, dockable panes, or multi-window pop-outs), ephemeral composer `draft` (`useState("")`, `ui/src/components/ChatPanel.tsx:4253` lost on reload), non-draggable canvas nodes (`TreeView.tsx:604`, `HypothesisTree.tsx:369`). |
| **A2 Remote Control & HPC** | **4** | Reference-quality Machine A → Laptop C control plane: persistent headless host with `0600` same-UID Unix socket + SHA-256 `RemoteAuth` (`src/commands/remote_host.rs:107-320`), SSH `-L` local gateway surviving disconnects with `StopPreview` (`src/commands/up_remote.rs:130-282`), plus Machine A → Machine B Slurm/SSH submission with Unix `ControlMaster=auto` (`ControlPersist=600`), interactive MFA priming (`src/jobs/ssh.rs:171-232`), and 60s `GONE` NFS-lag debounce (`src/commands/supervise.rs:1074-1100`). Deductions: no selective artifact pull-back (logs only), aggressive fixed 5s/2s SSH polling, and minimal `sbatch` resource flags. |
| **A3 Forkability & Maintainability** | **2** | Empirically high fork cost: giant single-file monoliths (`chat/mod.rs` 10.4k LOC, `up.rs` 9.0k LOC, `codex.rs` 5.8k LOC, `store.rs` 5.4k LOC, `App.tsx` 2.2k LOC), 6 mandatory i18n catalogs (`ui/AGENTS.md:7-11`), and committed `ui/dist/` build artifacts causing constant rebase conflicts (evidenced by PR #12's 39-file / +2,900 LOC diff and the fork's own `sync-upstream-*` branches). |
| **A4 Extension Surface** | **2** | User skill uploads/mirroring (`src/local/user_skills.rs`) and LaTeX templates (`src/local/latex_templates.rs`) work cleanly without forking, and `Harness` is a clean internal trait (`src/local/harness/mod.rs`). However, there is **no UI plugin API**, **no external MCP server** (`src/commands/mcp_gate.rs` only exposes internal `approve`), **no user-defined deterministic hooks**, and **no pluggable compute-backend registry** (`src/commands/supervise.rs:79-99`). |
| **A5 License & Packaging** | **5** | Clean MIT license (`LICENSE:1-25`, `Cargo.toml:81`), 100% permissive UI deps (`ui/package.json:175-200`), zero-system-dep static binary (`rustls` + bundled SQLite + `rust-embed`), `cargo-dist` cross-platform releases (`dist-workspace.toml`), macOS `.app`/DMG scripts (`macos/`, `scripts/build-macos-app.sh`), and isolated worktree dev slots (`scripts/dev-slot.mjs`). |
| **A6 Safety Invariants** | **3** | Strong human-only `orx delete` TTY + 8-env-var agent guard (`src/commands/delete.rs:12-87`), allowlist-only Claude Plan-mode shell classifier + `ExitPlanMode` `ask` gate (`src/local/harness/plan_gate.rs:98-412`), symlink containment (`src/local/files.rs:71-128`), `0600` peer-cred remote socket (`remote_host.rs:287-318`), in-flight run check on project delete (`up.rs:1880-1890`), and file-edit optimistic locking (`FileViewer.tsx:306-329`). Deductions: unconditional `git worktree remove --force` + `remove_dir_all` (`src/local/git.rs:1332-1350`), direct artifact unlink without soft-trash/ref-check (`files.rs:414-434`), unauthenticated `127.0.0.1` local API (`src/remote.rs:4`), and Claude-only `plan_gate`. |

---

## 4. Source-Code Probe Findings

### 4.1 Data Model, Graph Schema & Empirical Proof of PR #12 (#2, #6)
- **PR #12 Decoupled Hypothesis Tree (`d53eb53`):** Adds three SQLite tables (`local_hypotheses`, `hypothesis_sources`, `hypothesis_experiments`) beside `local_experiments` (`src/store.rs:443-488`), with agent-set statuses `open`/`testing`/`supported`/`refuted`/`inconclusive` (`src/local/model.rs:116-117`), no Git branch, and no run command (`src/local/hypotheses.rs:1-4`). Many-to-many `hypothesis_experiments` supports typed `origin` (motivating experiment) and `test` (testing experiment) links (`src/local/hypotheses.rs:201-242, 323-331`), while `hypothesis_sources` attaches arXiv `paper_id`s or URLs (`hypotheses.rs:160-199`). The dashboard toggles `Experiments | Hypotheses` in the right pane (`ui/src/App.tsx:365`) and renders a React Flow tree (`ui/src/components/HypothesisTree.tsx:289-382`) with slide-over `HypothesisOverview.tsx` (`ui/src/components/HypothesisOverview.tsx:23-156`) and clickable jump links to experiments.
- **Empirical Fork Cost of PR #12:** Running `git show --stat d53eb53` shows **39 files changed, +2,900 / -241 lines** just to add one sibling claim tree: `src/store.rs` (+266), `src/local/hypotheses.rs` (+525), `src/local/model.rs` (+116), `src/commands/hypothesis.rs` (+277), `src/commands/up.rs` (+264), `src/main.rs` (+103), `src/local/harness/plan_gate.rs` (+13), `agent-skills/orx-hypothesis-tree/SKILL.md` (+94), `ui/src/App.tsx` (+69), `ui/src/components/Hypothesis{Tree,Overview,Table}.tsx` (+588), **all 6 locale files** (`ui/messages/{ar,en,es,fa,hi,zh-CN}.json`, +29 each), and regenerated `ui/dist/assets/*` (452-line hashed-bundle diff).
- **Schema & Usability Limitations Found in Code:**
  - Both trees enforce **strict single-parent trees** (`parent_experiment_id`, `parent_hypothesis_id` with cycle check in `src/local/hypotheses.rs:275-294`) rather than general DAGs (cannot express a synthesis hypothesis deriving from two parent claims).
  - **Dead reparenting code:** `hypotheses::delete` instructs *"Delete or reparent them first"* (`src/local/hypotheses.rs:248`) and `hypotheses::update` implements `HypothesisPatch.parent_id` (`hypotheses.rs:118-130`), yet both `orx hypothesis set` (`src/commands/hypothesis.rs:97`) and `PATCH /api/hypotheses/{id}` (`src/commands/up.rs:2012`) hardcode `parent_id: None`, making reparenting impossible via CLI or API.
  - **Layout vs. Content:** Cleanly separated — React Flow coordinates are computed purely dynamically via `useMemo` recursive `subtreeWidth`/`layout` with `nodesDraggable={false}` (`ui/src/components/TreeView.tsx:502-559, 604`; `HypothesisTree.tsx:311-350, 369`). However, all structured research state lives in opaque SQLite (`orx.db`), not Git-diffable plain text.

### 4.2 Run Cards & Metric Coupling (#2, #8a)
- **Not ML-scalar-coupled:** Unlike `autoresearch`-style harnesses hard-wired to a single green/red scalar vs. parent, `TreeView.tsx:271-395`, `ExpHoverCard.tsx:175-221`, and `ExperimentOverview.tsx:152-198` display run-outcome squares (`done`/`failed`/`running`), backend badge, commit SHA, duration, parent-branch diff stats (`parseDiff`), and free-form Markdown `description`/`resultMarkdown` (with KaTeX math).
- **Missing physics structure & brittle artifact heuristic:** There is no structured schema for multi-observable comparisons, regime coverage grids, tolerance/convergence checks, or compact inline plots on run cards. Per-experiment artifacts (`ExperimentArtifactsMenu.tsx:10-108`, a fork feature) rely on `matchExperimentArtifactRoot` (`ui/src/experimentArtifacts.ts:42-62`), which matches top-level filenames/folders in `<data>/files/<slug>/` by exact slug, unique `slug-*` suffix, or unique ≥2 shared hyphen tokens — explicitly returning empty (`No matching artifacts`) whenever two files/folders match (`experimentArtifacts.ts:55, 61`; confirmed by `AGENTS.md:43`).

### 4.3 Chat Tree & Prompt Builder (#4)
- **Severe Bug — Resident Worker Ignores Rewound `native_session_id` on Fork/Branch Switch:**
  - `ChatHost::fork_turn` (`src/local/chat/mod.rs:4562-4566`) and `select_branch` (`mod.rs:4629-4637`) rewrite `chat_sessions.native_session_id` in SQLite to `anchor.base_native_session_id` (or the selected tip's `result_native_session_id`) **without** calling `self.claude.kill_session` or `self.codex.kill_session`.
  - In `src/local/claude.rs:126-135, 626-644, 943-953`, `SpawnConfig` omits `spec.resume`, so `ClaudeHost::acquire_turn` returns `ChildAction::Reuse` and sends the forked prompt into the **same un-rewound resident `claude` process**.
  - Even after a respawn, `spawn_client` (`src/local/claude.rs:497-499`) invokes `--resume <native_id>` without `--fork-session`, and persistent `claude` (`src/local/claude.rs:3-4, 14`), `codex app-server`, and `opencode serve` keep a single constant native session ID across turns — invalidating `chat/mod.rs:6995`'s legacy assumption that CLIs rotate session IDs per turn. Consequently, Turn 2+ forks split only the SQLite UI tree while the underlying LLM retains the un-rewound linear transcript.
- **Prompt-Cache Churn:** `playbook_md()` (`src/local/opencode.rs:160-258`) injects live mutable `{project_state}` (`"This project currently has N experiments and M runs (K active)"`) into `.openresearch/agent/autoresearch-local.md` (`SYSTEM_PROMPT.md:35`), rewritten by `ensure_playbook()` every turn (`opencode.rs:314-343`). While `ORX_CHAT_SESSION_ID` stays cleanly in process env (`set_chat_session_env`), mutating counts inside the playbook invalidates prompt-cache prefixes on OpenCode every turn (`opencode.rs:34-35`) and on Claude/Codex whenever a worker respawns (idle 15m / stale 90m / mode change / interrupt, `src/local/claude.rs:58-60`).
- **No Recursive Side Chat or Distill Path:** `orx agent spawn` starts a blank-transcript top-level session (`src/commands/agent.rs:131-170`) rather than forking a cached prefix, cannot nest (`agent.rs:74-81`), and only returns a 4,000-character truncated closing reply via hidden wake-up (`src/local/chat/mod.rs:7545, 7652-7672`).

### 4.4 Agent Protocol & Subagent Lifecycle (#1, #3)
- **5-Harness Abstraction (`src/local/harness/mod.rs:250-493`):** Clean capability-based trait covering detection, streaming turn execution, live steering, one-shot titling, and worktree-local skill injection (`.claude/skills`, `.opencode/skills`, `.agents/skills`, `.cursor/skills`). Claude Code runs as a persistent `stream-json` child in its own process group (`cmd.process_group(0)` at `src/local/claude.rs:574`, reaped via `libc::kill(-pgid, SIGKILL)` at `claude.rs:417-422`); OpenCode maintains dual V1/V2 protocol & DB migration safeguards (`src/local/harness/AGENTS.md:5-19`, `opencode_v2.rs`).
- **Streaming Storage & Bandwidth Amplification:** `FLUSH_INTERVAL` is **75 ms** (`src/local/chat/mod.rs:34`). On every 75 ms tick or tool-state change, `TurnCtx::flush()` (`mod.rs:7153-7213`) re-opens SQLite, JSON-serializes the **entire** `assistant.parts` array, upserts `chat_messages`, and emits the full `WireMessage` over SSE. `cap_tool_text` (`TOOL_TEXT_CAP = 16_000`, `mod.rs:42`) bounds individual tool outputs, but multi-tool research turns still suffer $O(N^2)$ SQLite WAL write and SSE amplification.
- **Incomplete Cascade Cleanup & Worktree Visibility:** `ChatHost::delete_session` (`src/local/chat/mod.rs:6057-6102`) cleanly reaps `opencode`/`codex`/`claude` workers and DB rows, and `delete_local_project` (`src/commands/up.rs:1880-1915`) refuses deletion while runs are in flight. However, deleting a parent session leaves spawned child sessions running (`chat/mod.rs:7782-7794`), and there is no cross-session worktree-ownership/branch-lock view in the UI (only per-session `WorktreeTab.tsx`).

### 4.5 Workbench UI/UX, Editing & Scientific Media (#5, A1)
- **Strong Scientific Authoring:** `FileViewer.tsx:199-405` + `src/local/latex.rs:1-160` detect `% !TeX program`, compile `.tex` non-interactively (`latexmk` → direct engine → `tectonic`) with shell-escape disabled and 120s timeout, and display the compiled PDF inline. `src/local/overleaf_live.rs:1-160` adds live bidirectional Overleaf socket.io 0.9 OT sync. `ArtifactsTab.tsx:138-200` and `Md.tsx` render GFM + KaTeX math + clickable `<file path=... lines=...>` / `<run id=...>` evidence chips (`SYSTEM_PROMPT.md:78-109`). `ChatAttachmentsTab.tsx` (fork feature) provides a project-wide reusable attachment sidebar.
- **UI/UX & Format Gaps:**
  - Layout is fixed to rail + chat + a single resizable/fullscreenable right pane (`ui/src/panelLayout.ts:1-17`, `ui/src/App.tsx:231-237`); no arbitrary split-screen docking or pop-out windows.
  - Composer drafts live only in React `useState("")` (`ui/src/components/ChatPanel.tsx:4253`) — lost on reload.
  - File actions offer copy full path (`ui/src/components/FileTreeActions.tsx:14-24`) and open in OS default app (`src/editors.rs:12-38`), but no "Reveal in Finder/Explorer".
  - `CodeEditor.tsx:1-140` uses a transparent `<textarea>` over `refractor`-highlighted HTML with `expectedVersion` conflict detection (`FileViewer.tsx:306-329`), but has no LSP or Lean4 infoview.
  - Binary scientific formats (`.h5`, `.npz`, `.parquet`, `.fits`) hit `FilePresentation::Unknown` (`src/local/files.rs:238-275`) and render only a download link (`FileViewer.tsx:774-777`); `.ipynb` renders as raw JSON text (`files.rs:218`).

### 4.6 Remote Control & HPC Execution (#2, #8i, A2)
- **Machine A ↔ Laptop C Control Plane:** `orx up --remote <host>` (`src/commands/up_remote.rs:130-282`) connects over multiplexed SSH `-L` (`ServerAliveInterval=30`, `ExitOnForwardFailure=yes`, `src/jobs/ssh.rs:196-221`) to a persistent remote host (`src/commands/remote_host.rs:277-320`) guarded by a `0600` same-UID `peer_cred()` Unix socket, SHA-256 constant-time bearer tokens (`RemoteAuth`, `remote_host.rs:107-154`), and `StopPreview` active-work checks before shutdown (`remote_host.rs:51-66`). Survives laptop sleep/disconnect cleanly.
- **Machine A → Machine B (Slurm & SSH):**
  - `src/jobs/ssh.rs:171-232` enables Unix `ControlMaster=auto` (`ControlPersist=600`) and exposes an interactive Settings SSH terminal (`interactive_args` with `BatchMode=no`) so a single **MFA/2FA** login primes subsequent `BatchMode=yes` commands. Source code is staged via content-addressed `.orx/source/<digest>.tar` (`ssh.rs:364-396`), and jobs run detached via `setsid`/`nohup` (`ssh.rs:442-448`) with negative-PID PGID cancellation (`ssh.rs:527-534`).
  - `src/jobs/slurm.rs:147-355` stages on the login node (handling offline compute nodes), writes `077` `job.sbatch`, submits `sbatch --parsable`, checks `exit_code`-first → `squeue` → `sacct -nPX`, and debounces `GONE` for 60s against NFS lag / `slurmctld` restarts (`src/commands/supervise.rs:1074-1100`).
- **Three Concrete HPC Gaps:**
  1. **Logs-only pull-back:** `run_slurm` and `watch_ssh_job` (`src/commands/supervise.rs:665-702, 1045-1139`) only stream `<run_dir>/log` via `tail -n +N`; there is **zero** selective pull-back of remote plots, CSVs, checkpoints, or HDF5 outputs.
  2. **Fixed aggressive SSH polling:** `POLL_INTERVAL = 5s` (`supervise.rs:24`) and `tail_logs_ssh` polls every `2s` (`supervise.rs:700`) with no adaptive backoff — risky on rate-limited university HPC login nodes and silent failure if an MFA ControlMaster expires mid-run.
  3. **Minimal Slurm directives:** `render_sbatch` (`src/jobs/slurm.rs:147-182`) only emits `--job-name`, `--output`/`--error`, `--time`, `--partition`, `--account`, and `--gres` — missing `--cpus-per-task`, `--mem`, `--nodes`, `--ntasks`, `--qos`, `--array`, and custom `#SBATCH`/module prologues.

### 4.7 Workspace Hygiene, Hooks & Safe Deletion (#7, A6)
- **Critical Data-Loss Hazard — Unguarded Worktree Force-Delete:** `git::remove_session_worktree` (`src/local/git.rs:1332-1350`) runs `git worktree remove --force` and then unconditionally calls `std::fs::remove_dir_all(&dir)` inside a fire-and-forget `spawn_blocking` task (`src/local/chat/mod.rs:6107-6113`). It performs **zero checks** for uncommitted edits, unmerged commits on detached HEAD/branches, or gitignored simulation binaries (`.h5`/`.npz`/checkpoints) sitting in the worktree.
- **Unguarded Artifact Deletion:** `local::files::delete_entry` (`src/local/files.rs:414-434`, called by `DELETE /api/projects/{id}/artifacts` at `src/commands/up.rs:4247-4262`) and `manage_project_file` (`up.rs:3273-3293`) permanently unlink files/directories without soft-trash or checking whether reports, chat messages, or hypotheses link to them.
- **Strong Counterweights Worth Preserving:** `orx delete` enforces human-only TTY + 8 agent-env-var rejection + typed confirmation + `fd_lock` (`src/commands/delete.rs:12-87`); `plan_gate.rs:98-412` enforces strict allowlist-only read-only shell filtering in Claude Plan mode; initial project import auto-excludes `>=50 MB` files via managed `.gitignore` blocks and caps imports at `1 GB` (`src/local/git.rs:17-22, 337-457`).

### 4.8 Forkability, Extension Surface & Upstream Rebase Risk (A3, A4, A5)
- **High Rebase Friction:** `src/local/chat/mod.rs` (10,402 LOC), `src/commands/up.rs` (9,016 LOC), `src/store.rs` (5,387 LOC), `ui/src/App.tsx` (2,207 LOC), 6 mandatory i18n JSON files (`ui/AGENTS.md:7-11`), and committed minified `ui/dist/` bundles guarantee merge conflicts whenever syncing with `alphaXiv/OpenResearch` (confirmed by `SUPERustam`'s own `cursor/sync-upstream-*` branches and `src/updates.rs:36` self-update override).
- **Thin Non-Fork Extension Seam:** Without forking, users can only add `SKILL.md`/ZIP skills (`src/local/user_skills.rs`), custom LaTeX templates (`src/local/latex_templates.rs`), or drive `orx` via CLI/localhost HTTP. Adding custom physics viewers, DAG schemas, run-card widgets, Slurm flags, or pre-delete hooks requires editing Rust + React + 6 locales + rebuilding `ui/dist/`.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Option A: Extend Without Forking (Zero-Rebase Seam — Narrow)
- **What works today without touching source:**
  - Drop physics/numerics/verification skills into `<data dir>/user-skills/global/<name>/SKILL.md` (or upload via Customize tab, `src/local/user_skills.rs:58-68, 282-293`) — auto-injected into every harness worktree.
  - Drop journal templates (REVTeX/PRL/PRX) into `<data dir>/latex-templates/` (`src/local/latex_templates.rs`) for `orx-paper` + local `latexmk` compilation.
  - Wrap `orx` CLI / localhost HTTP API (`http://127.0.0.1:4791/api/*`) with external Python verification scripts or a sidecar MCP server.
- **Hard limit:** Cannot fix worktree deletion safety, Claude fork rewind, Slurm resource flags/artifact pull-back, HDF5/NPZ viewing, or multi-observable run cards.

### Option B: Surgical Fork (Recommended if Adopting as Primary Backbone — Effort: `L`)
Start from `SUPERustam/OpenResearch` (`d53eb53`, which already paid PR #12's 39-file Hypothesis Tree cost and includes `ExperimentArtifactsMenu` + `ChatAttachmentsTab`), and touch these exact seams:
1. **Safety & Hygiene Guards (`S`):**
   - `src/local/git.rs:1332-1350` (`remove_session_worktree`) & `src/local/chat/mod.rs:6057-6113` (`delete_session`): pre-check unmerged commits (`git status --porcelain`, `git rev-list --not --branches`), scan gitignored large binaries, require confirmation or move to `<data dir>/trash/` instead of `remove_dir_all`.
   - `src/local/files.rs:414-434`: move deleted artifacts to `.orx-trash/` with reference warnings.
2. **Chat-Tree Rewind & Prompt-Cache Fix (`M`):**
   - `src/local/claude.rs:126-135, 497-499, 626-644, 943-953` & `src/local/chat/mod.rs:4562-4643`: include target `resume` ID in `SpawnConfig`, pass `--fork-session` on `fork_turn`, and kill/respawn resident workers when `select_branch` switches tips.
   - `src/local/opencode.rs:160-258` & `SYSTEM_PROMPT.md:33-36`: move mutable `{project_state}` out of the static system prompt into a volatile user-turn prefix or on-demand CLI read so prompt caches stay warm.
   - `src/local/chat/mod.rs:34, 7153-7213`: raise `FLUSH_INTERVAL` or emit incremental part deltas to eliminate 75ms $O(N^2)$ SQLite rewrites.
3. **Physics HPC Upgrade (`M`):**
   - `src/jobs/slurm.rs:39-182` & `src/commands/supervise.rs:24, 665-702, 1045-1139`: add `--cpus-per-task`, `--mem`, `--nodes`, `--ntasks`, `--qos`, `--array`, and `sbatch` extra-args; add exponential-backoff polling for long runs; add a post-completion selective `rsync`/`tar` artifact pull-back phase into `<data dir>/files/<slug>/<exp-slug>/`.
4. **DAG Knowledge Graph & Physics Run Cards (`L`):**
   - `src/store.rs:458-488`, `src/local/hypotheses.rs`, `src/commands/hypothesis.rs:97`, `src/commands/up.rs:2012`: wire reparenting, generalize `parent_hypothesis_id` to a `hypothesis_edges` DAG table (`refines`/`contradicts`/`synthesizes`), add explicit `experiment_artifacts` manifest table (replacing the slug heuristic in `ui/src/experimentArtifacts.ts:42-62`), and add Git-diffable JSONL/Markdown export.
   - `ui/src/components/FileViewer.tsx`, `TreeView.tsx`, `ExperimentOverview.tsx`: add structured convergence/regime/tolerance badges and lightweight HDF5/NPZ/Parquet summary viewers (plus localStorage composer drafts in `ui/src/components/ChatPanel.tsx:4253`).
- **Rebase Risk:** **High** if trying to stay synced with upstream `alphaXiv/OpenResearch` (monolithic `up.rs`, `chat/mod.rs`, `store.rs`, 6 i18n catalogs, and committed `ui/dist` collide on almost every upstream PR). Treat as a **long-lived hard fork** and cherry-pick upstream harness fixes selectively.

### Option C: Borrow Modules / Patterns Directly (If Building Another Backbone)
The highest-value standalone Rust modules cleanly liftable under MIT:
1. **Persistent Remote-Host Daemon & Control Socket:** `src/commands/remote_host.rs` + `src/commands/up_remote.rs` + `src/remote.rs` (same-UID `0600` Unix socket, SHA-256 `RemoteAuth`, SSH `-L` gateway, `StopPreview` guard).
2. **Slurm & Multiplexed-SSH Job Engine + Supervisor:** `src/jobs/slurm.rs` + `src/jobs/ssh.rs` + `src/commands/supervise.rs` (content-addressed tar staging, `ControlMaster` + MFA interactive priming, `exit_code`-first/`squeue`/`sacct` state machine, 60s `GONE` NFS-lag debounce).
3. **Allowlist-Only Shell Safety Classifier & Human-Only Delete Guard:** `src/local/harness/plan_gate.rs` (716 LOC with exhaustive unit tests) + `src/commands/delete.rs` (agent-env + TTY guard).
4. **Local LaTeX Compiler & Live Overleaf Sync:** `src/local/latex.rs` (`% !TeX program`, `latexmk`/direct/`tectonic`, no shell-escape) + `src/local/overleaf_live.rs` (socket.io 0.9 OT sync) + `agent-skills/orx-figures/assets/{orx_figstyle.py,orx-tikz-preamble.tex}`.
5. **Decoupled Claim-vs-Run Relational Pattern:** `src/local/hypotheses.rs` + `src/store.rs:458-488` (`origin`/`test` experiment links decoupled from Git branches).
