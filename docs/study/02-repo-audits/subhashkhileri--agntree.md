# Audit: `subhashkhileri/agntree`

- **URL:** https://github.com/subhashkhileri/agntree
- **Audited Commit:** `9ae20e7` (`2026-11-26`)
- **Verified License:** MIT (`LICENSE:1-21`, `package.json:11`; zero runtime dependencies)
- **Track:** `Tier-2: VS Code Micro-Gems`
- **Primary Stack:** TypeScript (VS Code Extension API `^1.93.0`, Node.js stdlib, `esbuild` single-file CJS bundle; zero runtime npm dependencies)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S` (to borrow pure harness/JSONL/process-tree/worktree modules into a custom harness; `XL` to fork into a full physics auto-research workbench)

---

## 1. Executive Verdict

`subhashkhileri/agntree` (v4.1.0, ~18.1k LOC TypeScript in `src/`) is an exceptionally clean, zero-dependency MIT-licensed VS Code sidebar extension that organizes **Claude Code, Codex, opencode, and Pi** sessions across repositories, plain folders, and Git worktrees. Rather than building its own LLM client or mirroring transcripts into a database, it wraps each agent's official CLI/API/JSONL surface behind a crisp `HarnessAdapter` boundary, runs sessions in VS Code editor terminals (or hands off to Claude Code / Codex VS Code panels with strict single-process guards), tracks live turn state and waiting prompts, forks sessions in-place or into new Git worktrees with uncommitted changes, and offers a read-only agentic `Find Session` transcript search.

**Hard walls for a Physics Auto-Research Harness:** Despite its name, `agntree` stores **flat** session rows under `Repository → Worktree → ChatSession` in opaque VS Code `globalState` (`forkedFromSessionId` is wiped to `null` once linked), intentionally hides all subagent sessions across every harness, exports **zero** VS Code extension API or MCP/ACP surface, has **no** headless remote daemon or Slurm/SSH compute dispatch, and has **no** experiment tracker, knowledge graph, or scientific media support. Its worktree deletion also permanently removes directories without checking gitignored binary outputs (`.h5`/`.npz`/checkpoints) and hardcodes `git branch -D` without checking unmerged commits.

**Takeaway (Borrow, don't fork as backbone):** Do not adopt `agntree` as a workbench backbone, though researchers using VS Code locally can optionally install it directly as a lightweight multi-worktree CLI launcher. Its highest strategic value is **lifting its zero-dependency MIT TypeScript modules and patterns**—especially its incremental `JsonlAppendReader` / `readJsonlTail` readers, `HarnessAdapter` implementations (`CodexAppServer`, `ClaudeTurnState`, `OpencodeSessionService`, `PiSessionService`), PGID-safe `stopProcessTree` runner, `WorktreeCatalog` ownership resolver, and read-only sandboxed transcript search.

---

## 2. Verified Architecture & Code Map

```text
subhashkhileri/agntree/
├── package.json                       # v4.1.0 manifest, 4 sidebar views, commands/menus, zero runtime deps
├── esbuild.js                         # Single-file CJS bundle -> out/extension.js (external: ['vscode'])
├── LICENSE                            # MIT License (Copyright 2025 Subhash Khileri)
├── adr/0001..0017-*.md                # 17 architecture decision records documenting invariants
├── src/
│   ├── extension.ts                   # Composition root; activates views/services; returns void (no API exports)
│   ├── types.ts                       # Repository, Worktree, HARNESS_IDS, flat ChatSession, STORAGE_KEYS
│   ├── harnesses/
│   │   ├── types.ts                   # HarnessAdapter, NativeUiCapability, SessionSearch{Source,Runner}
│   │   ├── HarnessRegistry.ts         # Adapter registry + single-flight isInstalled() cache
│   │   ├── {Claude,Codex,Opencode,Pi}Harness.ts  # 4 CLI/API/JSONL adapters
│   │   ├── {claude,codex}Ui.ts        # Native VS Code panel handoff + workspace-folder guards
│   │   ├── {claude,codex,opencode,pi}Search.ts   # Search sources + read-only CLI runners
│   │   ├── commandUtils.ts            # Shell quoting, runCliProcess, runJsonlCli, stopProcessTree (PGID)
│   │   └── sessionUtils.ts            # Claim heuristics, display naming, icon state selection
│   ├── services/
│   │   ├── StorageService.ts          # VS Code globalState CRUD, tombstones, terminal PIDs, search history
│   │   ├── GitService.ts              # Sync execFileSync('git') worktree/diff/copy/rebase ops
│   │   ├── WorktreeCatalog.ts         # 15s-cached deepestContainingRoot ownership across nested roots
│   │   ├── GitHubService.ts           # Async `gh` CLI wrapper for PR badges and PR checkout
│   │   ├── TerminalManager.ts         # Editor terminals, ADR-0009 PID adoption & revived-shell resume
│   │   ├── NativeUiTabSurfaceService.ts # Maps Claude webviews (label) & Codex editors (URI) to session IDs
│   │   ├── SessionAttentionService.ts # 4s turn-state / waiting-for poller & needsYouSince FIFO queue
│   │   ├── NotificationService.ts     # VS Code toasts + macOS-only osascript banners
│   │   ├── SessionImportService.ts    # Auto-import, UI-launch linking, retention aging, misplaced relocation
│   │   ├── ExactIdSessionWatcher.ts   # fs.watch + 5s poll for caller-chosen IDs (Claude, Pi)
│   │   ├── PendingSessionWatcher.ts   # Snapshot-and-claim 3s poller for harness-assigned IDs (Codex, opencode)
│   │   ├── SessionSearchService.ts    # Read-only headless agent search + schema repair + quote verify
│   │   ├── Claude{SessionService,TurnState,AgentsService}.ts
│   │   ├── Codex{AppServer,Rollout}.ts
│   │   ├── OpencodeSessionService.ts
│   │   └── PiSessionService.ts
│   ├── providers/
│   │   ├── WorkspacesTreeProvider.ts  # Repo -> Worktree -> ChatSession (+ Show more fold, PR & sync badges)
│   │   ├── ChangesTreeProvider.ts     # Active worktree staged/unstaged/rebase tree
│   │   ├── FilesTreeProvider.ts       # Active worktree file explorer
│   │   ├── SessionSearchTreeProvider.ts # Find Session history & verified match rows
│   │   └── StarredSessionDecorations.ts # FileDecorationProvider star badges
│   ├── commands/                      # Thin command wiring (chat, worktree, repository, files, changes, switcher, search, import)
│   └── utils/                         # Pure Node helpers: jsonlAppendReader, jsonlTail, recordCache, boundedCache, paths, jsonSchema, text
└── test/                              # 35+ dry tests (custom vscode-stub.js), VS Code integration & terminal-restore E2E
```

### Key Architectural Entry Points
- **Backend / Composition Root:** `src/extension.ts:45-506` wires all services, 4 TreeViews (`agntree.workspacesView`, `agntree.sessionSearchView`, `agntree.changesView`, `agntree.filesView` at `150-161`, `344-346`), focus tracking across terminals/tabs (`381-414`), and teardown (`485-497`).
- **Storage / Persistence:** `src/services/StorageService.ts:42-437` stores lightweight metadata JSON blobs in VS Code `globalState` under `STORAGE_KEYS` (`src/types.ts:104-128`). Zero SQLite or transcript duplication; native transcripts remain owned by each harness.
- **Agent Runtime:** `src/harnesses/HarnessRegistry.ts:7-89`, `src/harnesses/types.ts:294-367`, `src/services/TerminalManager.ts:59-903`, `src/services/CodexAppServer.ts:140-515`, `src/services/OpencodeSessionService.ts:87-198`, `src/services/ClaudeSessionService.ts:54-367`, `src/services/PiSessionService.ts:26-200`.
- **UI / Windowing:** Pure native VS Code TreeViews + QuickPick (`src/providers/WorkspacesTreeProvider.ts:72-617`, `src/commands/sessionSwitcher.ts:138-180`, locked `ViewColumn.Two` diff viewer at `src/commands/changes.ts:235-336`). No custom Webviews.
- **Remote / HPC:** Absent. No daemon, HTTP/WS server, SSH tunnel, or Slurm integration (`grep` across `src/` and `package.json` confirms zero remote/HPC code).
- **Plugin / Extension Hooks:** None. `activate()` (`src/extension.ts:45-502`) returns `void`; configuration is restricted to static VS Code settings (`package.json:706-939`).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5) | Code-Cited Justification |
| :--- | :---: | :--- |
| **#1 Model-Agnostic Agent Runtime** | **4** | Clean `HarnessAdapter` + `HarnessRegistry` (`src/harnesses/types.ts:294-367`, `HarnessRegistry.ts:7-89`) spanning Claude Code, Codex (`codex app-server` JSON-RPC), opencode (CLI/v2 API), and Pi (JSONL), with per-harness binary wrappers (`commandUtils.ts:15-21`). Closed compile-time union `HARNESS_IDS` (`src/types.ts:39`); no Gemini CLI, ACP, or MCP. |
| **#2 Simulation / Experiment Tracker** | **0** | Absent. Schema (`src/types.ts:4-81`) models only `Repository`, `Worktree`, and `ChatSession`. No run cards, metrics, convergence/tolerance checks, parameter sweeps, or HPC job tracking. |
| **#3 Subagents & Worktree Tracker** | **3** | Strong parallel top-level agent orchestration across worktrees (`WorktreeCatalog.ts:24-74`, `SessionAttentionService.ts:44-364`, single-process surface guards in `chat.ts:357-374`, `pendingBackgroundAgentCount` in `ClaudeTurnState.ts:48-89`), and PGID kill for search runners (`commandUtils.ts:302-320`). However, all subagents are explicitly filtered out (`ClaudeSessionService.ts:126,437`, `CodexAppServer.ts:524-526`, `OpencodeHarness.ts:80-82`), no worktree write-collision alerts, and interactive terminals lack PGID cleanup (`TerminalManager.ts:425-427`). |
| **#4 Side Chat / Chat Tree & Forking** | **2** | Native session forking in-place (`chat.ts:748-766`) and fork-with-uncommitted-changes into a new worktree (`chat.ts:770-849`, `GitService.ts:271-306`) across all 4 harnesses, delegating prompt-cache prefix fidelity to native CLIs/APIs. However, `forkedFromSessionId` is cleared to `null` upon linking (`ExactIdSessionWatcher.ts:244`)—zero persisted chat tree/DAG, no mid-turn branching, no side-chat distill/merge-back. |
| **#5 Explorer, Editor & Scientific Media** | **3** | Embeds in VS Code (inheriting full code/LaTeX/Lean/Markdown editor ecosystem) and adds worktree-scoped `All Files` (`FilesTreeProvider.ts:39-123`, `commands/files.ts:94-298`: open-to-side, reveal in OS, copy abs/rel path, scoped search) and `Changes` (`ChangesTreeProvider.ts:85-177`, locked `ViewColumn.Two` diff at `changes.ts:235-336`). Zero native plot/HDF5/NPZ/Parquet viewers or artifact-to-chat anchoring; hardcoded non-configurable `HIDDEN_NAMES` (`FilesTreeProvider.ts:5`). |
| **#6 Knowledge Graph & Memory** | **0** | Absent. No knowledge graph, persistent notes, citations, or Git-diffable structured store (`StorageService.ts:42-51` uses opaque VS Code `globalState`). `SessionSearchService.ts` provides ad-hoc read-only transcript grep (capped at 10 recent searches, `StorageService.ts:10`), not a persistent memory graph. |
| **#7 Workspace Hygiene, Hooks & GC** | **2** | Good session-list hygiene: 15-day retention aging (`SessionImportService.ts:772-809`), 3-day quiet folding (`WorkspacesTreeProvider.ts:432-496`), 90-day removal tombstones (`StorageService.ts:5-8,227-267`), trash-first file deletes (`files.ts:203`, `changes.ts:89`), and temp-dir cleanup (`SessionSearchService.ts:259-261`, `claudeSearch.ts:196-202`). No workspace organization hooks, no artifact GC, destructive `git clean -fd` on `discardAll` (`GitService.ts:484`), and unsafe worktree/branch deletion (`worktree.ts:183-235`). |
| **#8 Physics-Specific Capabilities** | **0** | Absent. Zero physics, numerical health, units, symbolic/LaTeX/Lean workflow, or HPC primitives. |
| **A1 Workbench UI/UX** | **4** | Polished native VS Code ergonomics: stable tree IDs preserving expansion (`WorkspacesTreeProvider.ts:63`, `FilesTreeProvider.ts:22`), lazy hover tooltips (`chatTooltip.ts:14-59`), multi-select bulk actions (`extension.ts:154`), frozen-order keyboard `SessionSwitcher` (`sessionSwitcher.ts:130-180`), `Ctrl+Cmd+N` jump-to-waiting-agent (`chat.ts:908-919`), and `Open in New Window` (`worktree.ts:135-142`). Constrained to VS Code's narrow sidebar tree; `autoSwitchWorkspaceFolder` triggers extension-host restart flicker (`package.json:897`). |
| **A2 Remote Control & HPC Execution** | **1** | No persistent headless daemon, no web UI server, no Slurm/SSH compute dispatch, and no selective artifact pull-back. Only incidentally hostable via VS Code Remote-SSH, where macOS-only `/usr/bin/osascript` banners (`NotificationService.ts:83-102`), `revealFileInOS` (`files.ts:125`), and `TerminalManager.dispose()` on teardown (`TerminalManager.ts:560-562`) break persistent disconnect/reattach workflows. |
| **A3 Forkability & Modularity** | **4** | Clean 18.1k-LOC TypeScript with zero runtime dependencies, sharp directory boundaries (`harnesses/`, `services/`, `providers/`, `commands/`, `utils/`), 17 ADRs, and a fast dry test suite using `test/dry/vscode-stub.js`. Mild coupling of several services to `vscode.workspace.getConfiguration` and `vscode.EventEmitter` prevents zero-edit standalone Node reuse. |
| **A4 Extension Surface** | **1** | `activate()` (`src/extension.ts:45-502`) exports no extension API; zero plugin loader, zero MCP/ACP endpoints, zero lifecycle hooks. External extensibility is limited to CLI wrapper paths (`package.json:912-937`) and VS Code commands. |
| **A5 License & Packaging Hygiene** | **5** | Pure MIT license (`LICENSE:1-21`, `package.json:11`), zero runtime dependencies (`package.json:1717-1724`), clean single-file `esbuild.js` bundle, zero watermarked or proprietary UI libraries. |
| **A6 Safety Invariants** | **3** | Strong argv-only `execFile`/`execFileSync` git execution (`GitService.ts:29-41`), path-traversal & root-delete guards (`GitService.ts:239-256`, `files.ts:31,147,188,244,264`), single-process session guards (`chat.ts:357-374`), and strict MCP-disabled search sandboxing (`claudeSearch.ts:94-106`, `codexSearch.ts:251-259`). Offset by three concrete hazards: worktree deletion ignores gitignored artifacts and hardcodes `git branch -D` (`worktree.ts:183-235`), `TerminalManager.dispose()` kills live terminals on extension-host teardown (`TerminalManager.ts:560-562`), and `GitHubService.fetchPRBranch` mutates the main worktree in-place (`GitHubService.ts:100-104`). |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model & Graph Schema (#2, #6)
- **Flat, opaque `globalState` store:** All persisted entities live in VS Code `globalState` (`src/services/StorageService.ts:45-51`, `STORAGE_KEYS` at `src/types.ts:104-128`): `repositories`, `chats`, `activeChat`, `prWorktrees`, `starredChats`, `removedSessions` (90-day TTL, max 500 at `StorageService.ts:5-8`), `terminalPids`, and `sessionSearches` (max 10 at `StorageService.ts:10`). There are no Git-diffable plain-text records, no graph edges, and no layout-coordinate store.
- **Deterministic worktree identity across `git init`:** `GitService.ts:107-124, 568-575` hashes `${repoId}:${canonicalPath(worktreePath)}` into `wt-<8hex>`, allowing plain folders to upgrade to Git repositories without orphaning stored chats.
- **No parent-child lineage:** `ChatSession` (`src/types.ts:43-81`) has only `worktreeId: string` and a transient `forkedFromSessionId?: string | null` (`59`). Once the forked terminal creates its native transcript, `ExactIdSessionWatcher.linkSession()` explicitly wipes `forkedFromSessionId: null` (`src/services/ExactIdSessionWatcher.ts:241-245`).

### Probe 2 — Run Cards & Metric Coupling (#2, #8a)
- **Not present:** Chat rows (`WorkspacesTreeProvider.ts:498-542`) display only `chat.name`, harness state icon (`working`/`done`/`closed`/`new`), relative activity timestamp, and star decoration. Hover tooltips (`src/providers/chatTooltip.ts:14-59`) show the last user prompt, last non-tool assistant reply (clamped to 220 chars), model/agent name, and message count—never scalar metrics, plots, or numerical health diagnostics. Claude sessions intentionally omit model/token/count metadata (`ClaudeSessionService.ts:22-25`, ADR 0007).

### Probe 3 — Chat Tree & Prompt Builder (#4)
- **Dual fork workflows (in-place + cross-worktree):**
  - `agntree.forkChat` (`src/commands/chat.ts:748-766`) delegates to `adapter.forkSession()`.
  - `agntree.forkChatWithChanges` (`src/commands/chat.ts:770-849`) creates a new worktree from current `HEAD`, applies tracked changes via `git diff HEAD --binary` + `git apply --3way -` (50 MB buffer) and copies untracked non-ignored files (`GitService.ts:271-313`), then invokes `adapter.prepareForkToNewWorktree()`.
- **Native fork mechanics & prompt-cache preservation:** Because `agntree` never synthesizes or mutates conversation prompts, cache-prefix preservation is delegated directly to each harness's native fork:
  - Claude Code: `claude --resume <src> --fork-session --session-id <new>` (`ClaudeHarness.ts:81-92`).
  - Codex: JSON-RPC `thread/fork` with destination `cwd`, immediately followed by `thread/unsubscribe` to drop the 30-minute writer lock (`CodexAppServer.ts:132-138, 206-236`, `CodexHarness.ts:212-230`).
  - opencode: API `forkSession` + `moveSession` with orphan `deleteSession` rollback on move failure (`OpencodeHarness.ts:156-175`).
  - Pi: `pi --fork <src> --session-id <new>` (`PiHarness.ts:73-80`).
- **Search prompt builder (prompt-cache friendly multi-turn repair):** In `SessionSearchService.ts:328-360` and `claudeSearch.ts:111-115, 133-160`, `ClaudeSearchRunner` keeps a single `claude --print --input-format stream-json --output-format stream-json` process open on stdin/stdout so up to 2 JSON-Schema correction follow-ups reuse the live conversation context instead of cold-restarting.
- **No recursive side chats or merge-back:** Forked sessions become flat siblings (`nextForkName`); there is no tree nesting, no mid-conversation fork point, and no distill/merge-back path.

### Probe 4 — Agent Protocol & Subagent Lifecycle (#1, #3)
- **Clean multi-harness adaptation (`src/harnesses/types.ts:294-367`):** Four harnesses behind one interface; zero direct reads of internal SQLite DBs (`OpencodeSessionService.ts:80-86` uses `opencode api`; `CodexAppServer.ts:140-515` runs a private stdio JSON-RPC `codex app-server` with 60s idle shutdown and `useStateDbOnly: true` at `CodexHarness.ts:275`; Claude and Pi read documented append-only JSONL transcripts).
- **Subagent filtering vs. background-agent turn gating:**
  - All subagents are hidden from discovery and search: Claude skips `agent-*.jsonl` and `isSidechain` (`ClaudeSessionService.ts:126, 437, 461, 520`), Codex filters `!thread.ephemeral && !thread.parentThreadId` (`CodexAppServer.ts:524-526`), and opencode filters `!session.parentID && !session.time?.archived` (`OpencodeHarness.ts:80-82`, `OpencodeSessionService.ts:145`).
  - One notable bright spot: `ClaudeTurnState.ts:48-89` reads `turn_duration.pendingBackgroundAgentCount`, keeping a Claude chat in `working` state until all background subagents complete!
- **Worktree ownership & collision visibility:** `WorktreeCatalog.ts:24-74` uses `deepestContainingRoot` (`paths.ts:50-61`) so nested repositories never steal sessions, and `SessionImportService.relocateMisplacedChats` (`SessionImportService.ts:817-843`) fixes misowned rows. However, multiple sessions inside the *same* worktree have zero file-lock or write-collision visibility.
- **Zero streaming storage amplification (with one sync read catch):**
  - `src/utils/jsonlTail.ts:83-125` (`readJsonlTail`, 16 KB window growing 4×) drives Claude and Pi 4-second live turn polling.
  - `src/utils/jsonlAppendReader.ts:55-229` (`JsonlAppendReader`) incrementally folds byte-offset deltas in 1 MB chunks with bounded LRU cache, `inFlight` dedup, 4 MB partial-line cap, and optional first-line rewrite verification (used by `CodexRollout.ts:47` and `PiSessionService.ts:13`).
  - **Catch:** `ClaudeSessionService.parseSessionFile()` (`src/services/ClaudeSessionService.ts:155-168`) still uses synchronous `fs.readFileSync(filePath, 'utf-8').split('\n')` on cache miss during discovery/metadata reads (acknowledged as future work in `ROADMAP.md:61-64`).
- **Process cleanup & real bug in `TerminalManager.dispose()`:**
  - Headless search runners in `src/harnesses/commandUtils.ts:123-219, 302-320` spawn in a detached POSIX process group (`detached: !cli.shell`) and perform full PGID cascade termination (`process.kill(-child.pid, 'SIGTERM')` → 5s grace → `SIGKILL`; Windows `taskkill /pid ... /T /F`) plus a 2s stdout/stderr drain guard against lingering grandchildren.
  - By contrast, interactive `TerminalManager.closeChat()` (`TerminalManager.ts:425-427`) only calls `terminal.dispose()`, and `CodexAppServer.stopChild()` (`CodexAppServer.ts:491`) only calls `child.kill()`.
  - **Real source-code contradiction/bug:** `StorageService.ts:372-377` and `adr/0009-restored-terminals-keep-their-chat.md:45-48` deliberately store `TERMINAL_PIDS` in `globalState` so live agent terminals survive extension-host restarts (such as `autoSwitchWorkspaceFolder` calling `vscode.workspace.updateWorkspaceFolders` at `extension.ts:226`). Yet `src/extension.ts:485-490` calls `terminalManager.dispose()` inside `context.subscriptions`, and `src/services/TerminalManager.ts:560-562` iterates `for (const terminal of this.terminals.values()) { terminal.dispose(); }`—actively killing every running agent terminal whenever VS Code cleanly disposes the extension host!

### Probe 5 — Workbench UI/UX, Editing & Scientific Media (#5, A1)
- **Windowing & layout:** Uses VS Code's native multi-group editor and multi-window model (`agntree.openInNewWindow` at `worktree.ts:135-142`, `agntree.files.openToSide` with `ViewColumn.Beside` at `files.ts:120-122`, and a dedicated single-slot locked diff viewer in `ViewColumn.Two` at `changes.ts:235-336`).
- **Path tracing & file ops:** `src/commands/files.ts:108-297` provides `findInFiles` scoped to the active worktree (`111`), `revealFileInOS` (`125`), `openInTerminal` (`128`), `copyPath` (`134`), `copyRelativePath` (`138`), and cut/copy/paste with self-subtree recursion guard (`264`). `agntree.copyWorktreePath` (`worktree.ts:144-150`) and `agntree.copyResumeCommand` (`chat.ts:892-903`) support reliable clipboard transfer.
- **Native UI surface coordination:** `NativeUiTabSurfaceService.ts:44-315` maps Codex custom-editor tabs deterministically via `openai-codex://route/local/<id>` (`codexUi.ts:17-41`) and Claude webview tabs via 30s pending label expectations (`claudeUi.ts:19-29`), refusing cross-worktree handoffs when VS Code's first workspace folder mismatches (`nativeUiWorkspace.ts:12-28`).
- **Scientific media gap:** Zero custom viewers for HDF5/NPZ/Parquet/plots; `FilesTreeProvider.ts:5` hardcodes `HIDDEN_NAMES = new Set(['.git', 'node_modules', '.DS_Store', '.next', 'dist', 'out', '.turbo'])` (not user-configurable—notably hiding `out/` even if a simulation writes results there).

### Probe 6 — Remote Control & HPC Execution (#2, #8i, A2)
- **Local desktop architecture:** No persistent headless daemon, no remote HTTP/WS UI server, no SSH/Slurm job submission, no MFA handling, and no selective artifact pull-back.
- **Local-OS coupling:** `NotificationService.ts:83-102` shells out to `/usr/bin/osascript` (macOS only); `commandUtils.ts:31-36` uses POSIX-only single-quote shell quoting for terminal commands (`ROADMAP.md:38-42`); file/git calls assume direct local filesystem access (`fs.readFileSync`, `execFileSync('git')`, `vscode.Uri.file`).

### Probe 7 — Workspace Hygiene, Hooks & Safe Deletion (#7, A6)
- **Strong local file safety:** `src/commands/files.ts:185-210` and `src/commands/changes.ts:58-107` enforce `isStrictlyWithin(target, worktree.path)` before renaming/deleting/discarding, refuse silent overwrites (`files.ts:50-58, 174`), move deleted files/folders and discarded untracked files to OS Trash (`useTrash: true`), and log operations via `OperationLog.ts`.
- **Strong worktree-path guard, but dangerous branch/artifact deletion:**
  - `GitService.isSafeWorktreePath()` (`GitService.ts:239-256`) ensures its `fs.rmSync` fallback only deletes a git-registered worktree and never `/`, `$HOME`, or the main repo.
  - **Physics hazard #1 (gitignored binary loss):** `agntree.deleteWorktree` (`src/commands/worktree.ts:183-235`) only calls `gitService.hasUncommittedChanges()` (`git status --porcelain` at `GitService.ts:262-264`), which ignores gitignored files. A worktree containing 50 GB of gitignored `.h5`/`.npz` simulation checkpoints shows **no dirty warning** and is permanently deleted from disk (bypassing Trash, `worktree.ts:187`).
  - **Physics hazard #2 (unconditional `git branch -D`):** Choosing `"Delete Worktree & Branch"` unconditionally calls `gitService.deleteBranch(repo.rootPath, branch, true)` (`worktree.ts:227`), executing `git branch -D` with **zero check for unmerged or unpushed commits**, even on a clean worktree!
  - **Physics hazard #3 (main-worktree mutation during PR checkout):** `GitHubService.fetchPRBranch()` (`src/services/GitHubService.ts:100-104`) runs `gh pr checkout <N> --branch pr-<N>` followed by `git checkout -` inside `repoPath`, temporarily switching HEAD in the main worktree instead of fetching directly to a ref (`git fetch origin pull/<N>/head:pr-<N>`).
  - **Permanent `discardAll`:** `GitService.discardAll()` (`GitService.ts:481-486`) runs `git clean -fd` (permanently deleting non-ignored untracked files instead of trashing, though it properly displays exact counts first via `getDiscardSummary()` at `changes.ts:117-134`).
  - **Session hygiene:** `SessionImportService.ts:772-809` cleanly ages out quiet rows after `retentionDays` (default 15, keeping starred/open chats) without touching native transcripts, and `SessionSearchService.ts:259-261` + `claudeSearch.ts:120-124, 196-202` clean up temp search directories and Claude project leftovers in `finally`.

### Probe 8 — Forkability, Extension Surface & Customization Seam (A3, A4, A5)
- **Packaging & licensing:** Pure MIT (`LICENSE:1-21`), zero runtime npm dependencies (`package.json:1717-1724`), 32-line `esbuild.js`, comprehensive unit/integration/E2E tests (`test/dry/run.js`, `test/dry/vscode-stub.js`).
- **Extension surface:** Effectively none (`src/extension.ts:45-502` returns `void`; no MCP/ACP/plugin hooks).
- **Coupling seam:** Core utilities (`src/utils/*`, `src/services/GitService.ts`, `src/services/CodexAppServer.ts`, `src/services/CodexRollout.ts`, `src/services/ClaudeTurnState.ts`, `src/services/ClaudeSessionService.ts`, `src/services/PiSessionService.ts`) have **zero `vscode` imports** and can be lifted verbatim. Harness adapters and `commandUtils.ts`/`ClaudeAgentsService.ts` have only thin `vscode.workspace.getConfiguration('agntree')` reads that are trivial (`S` effort) to replace with injected config callbacks.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Recommended Path: **Borrow Modules & Patterns (`S` effort)**
Lift these zero-dependency MIT TypeScript modules directly into a custom Physics Auto-Research Harness (daemon or Electron/web/VS Code workbench):
1. **Incremental / Tail JSONL Readers (zero storage amplification):**
   - `src/utils/jsonlAppendReader.ts` (`JsonlAppendReader<S, T>`)
   - `src/utils/jsonlTail.ts` (`readJsonlTail`, `scanJsonlLines`)
   - `src/utils/recordCache.ts` (`StatCache`, `RecordPathCatalog`) + `src/utils/boundedCache.ts`
2. **Multi-Harness Adapters & Turn-State Detectors:**
   - `src/harnesses/types.ts` (clean `HarnessAdapter` / `HarnessLiveState` / `ForkResult` contracts)
   - `src/services/ClaudeTurnState.ts` (`pendingBackgroundAgentCount`-aware turn detection) & `src/services/ClaudeAgentsService.ts` (`claude agents --json` waiting-prompt parser)
   - `src/services/CodexAppServer.ts` (stdio JSON-RPC client with `thread_unload_delay_secs=0` & `thread/unsubscribe` lock release) & `src/services/CodexRollout.ts`
   - `src/services/OpencodeSessionService.ts` (official-API-only `opencode` client) & `src/services/PiSessionService.ts`
3. **PGID-Safe Headless CLI Runner & Sandboxed Search Pattern:**
   - `src/harnesses/commandUtils.ts` (`runCliProcess`, `runJsonlCli`, `stopProcessTree` POSIX `-pid` / Windows `taskkill /T /F`)
   - `src/services/SessionSearchService.ts` + `src/utils/jsonSchema.ts` + `src/harnesses/claudeSearch.ts` (strict empty-MCP read-only sandboxing, multi-turn `stream-json` schema correction, and deterministic source verification)
4. **Symlink-Safe Worktree Ownership & Fork-with-Changes:**
   - `src/utils/paths.ts` (`canonicalPath`, `isWithin`, `isStrictlyWithin`, `deepestContainingRoot`)
   - `src/services/WorktreeCatalog.ts`
   - `src/services/GitService.ts` (`copyUncommittedChanges`, `isSafeWorktreePath`, `checkRebaseConflicts` via `git merge-tree --write-tree`) — **fixing** `deleteWorktree`/`deleteBranch` to add unmerged-commit + gitignored-artifact checks (`git status --ignored -s`) and switching `execFileSync` to async `execFile`.

### Extending Without Forking (Very Limited)
- Without forking, `agntree` can only be installed as a local VS Code sidekick and configured via `agntree.harnessCommands.<harness>` (`package.json:912-937`) to invoke custom wrapper scripts (e.g., setting environment variables or logging wrappers around `claude`/`codex`/`opencode`/`pi`). Because `activate()` exports no API and provides no MCP/hook surface, it cannot be extended into a research harness via plugins.

### If Forking (Not Recommended for Full Harness — `XL`; `S` only for Safety-Hardening the VS Code Extension)
- **Minimal safety-hardening fork (if used locally as a VS Code sidekick, `S` effort):**
  - `src/commands/worktree.ts:183-235` + `src/services/GitService.ts:258-264`: check gitignored files (`git status --ignored --porcelain`) and unmerged commits (`git branch --merged` / `git cherry`) before deleting worktrees or passing `force = true` (`-D`).
  - `src/services/TerminalManager.ts:557-567`: stop calling `terminal.dispose()` during `dispose()` so terminals actually survive extension-host restarts as ADR 0009 intends.
  - `src/services/GitHubService.ts:100-104`: replace `gh pr checkout` + `git checkout -` with ref-only `git fetch` so the main worktree is never mutated.
  - `src/providers/FilesTreeProvider.ts:5`: make `HIDDEN_NAMES` configurable so `out/` isn't forcibly hidden.
- **Full physics-harness fork (`XL` effort, high upstream rebase risk):** Requires replacing `StorageService` (`globalState`) with a Git-diffable / daemon-backed store, adding a remote Machine-A daemon + web/remote client, removing the subagent filters across all 4 harness services, preserving `parentSessionId` DAG edges, and building experiment tracking, knowledge graph, and scientific media panes from scratch—at which point upstream rebases would conflict across nearly every file in `src/services/` and `src/providers/`.
