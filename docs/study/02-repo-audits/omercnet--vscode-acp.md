# Repository Audit: `omercnet/vscode-acp`

- **URL:** https://github.com/omercnet/vscode-acp
- **Audited Commit:** `acca6d3` (`2026-12-04`)
- **Verified License:** MIT (`LICENSE:1-21`, Copyright 2025 Omer Cohen; `package.json:7`; all 5 runtime dependencies verified permissive in `package-lock.json`: `@agentclientprotocol/sdk@1.4.0` Apache-2.0, `dompurify@3.5.0` MPL-2.0 OR Apache-2.0, `jsonc-parser@3.3.1` MIT, `marked@17.0.6` MIT, `vscode-jsonrpc@8.2.1` MIT; zero commercial/watermark/copyleft traps)
- **Track:** Tier-1 — Track C: VS Code Agent Harnesses, Branching Trees, Fleet & Scientific Extensions
- **Primary Stack:** TypeScript 5 + VS Code Extension API (`^1.74.0`, Node 22) + `@agentclientprotocol/sdk` v1.4.0 (`ndJsonStream` stdio) + Vanilla DOM Webview (`marked` v17 + `dompurify` v3.5.0, zero React/framework) + `esbuild` dual bundle (`dist/extension.js` + `dist/webview.js`)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S` *(to extract its standalone MIT-licensed ACP security/containment modules; `XL` if attempting to fork the extension into a full physics harness)*

---

## 1. Executive Verdict

`omercnet/vscode-acp` (v1.6.0, 44★) is a compact, MIT-licensed, security-obsessed **VS Code ACP 1.4 sidebar client** (~15.5k LOC across 14 production TypeScript files backed by ~23.7k LOC of unit and Playwright E2E tests across macOS/Linux/Windows). Directly answering our Phase 1 question: it connects cleanly to 13 built-in ACP agents (`opencode`, `claude-code`, `codex`, `gemini`, `goose`, `amp`, `aider`, `augment`, `kimi`, `mistral-vibe`, `openhands`, `qwen-code`, `kiro`), dynamically negotiates ACP 1.4 capabilities (modes, `configOptions`, auth handoff, rich image/audio/embedded-text prompts, multi-tier `.vscode/mcp.json` injection), and provides an `Agent Sessions` sidebar tree that independently probes each agent's `session/list` with pagination and Load-vs-Resume selection.

Where this codebase genuinely shines is **host-side security and process-lifecycle engineering** — parts of `src/acp/` are reference-grade for any Node/TypeScript ACP host: race-free Linux `/proc/self/fd` `openat`-style file containment with runtime Electron arm64 `O_NOFOLLOW`/`O_DIRECTORY` probing, pinned `(dev, ino)` workspace trust anchors, dirty-editor inode conflict detection, fail-closed `PATH` & Windows `.cmd`/`.bat` shim resolution without `shell: true`, SHA-256 double-verified terminal permission grants with a 500 ms click-jack + scroll-to-bottom review lock, secret-redacting MCP/diagnostics layers, and orphan-free POSIX PGID (`-pid`) + Windows FILETIME-verified process-tree teardown.

**Hard walls for theoretical/computational physics:** It is strictly a **single-active-session, single-sidebar-webview, linear chat client**. There is zero concurrent multi-agent or subagent orchestration (switching sessions cancels/closes the active session, while expanding agents in the `Agent Sessions` tree holds extra idle probe subprocesses), zero chat branching (`session/fork` is unimplemented), zero persistent headless daemon (closing VS Code kills the agent PGID and all terminals) or Machine B HPC/Slurm support, zero simulation tracker or knowledge graph, zero KaTeX math or syntax highlighting (contradicting `README.md:18`), zero physics file MIME support (`.tex`, `.lean`, `.ipynb`, `.h5`, `.npz` are unrecognized), no exported VS Code extension API, and concrete UI bugs including an **unwired `ACPClient.cancel()` (no Stop button in chat)**, **HTML-escaped diff rendering truncated at 500 chars**, and **stubbed `[Terminal: id]` tool cards**.

**Takeaway:** **Do not adopt or fork as a harness backbone (`XL` rewrite); surgically borrow its MIT-licensed `src/acp/*` host-security and process-teardown modules (`S` effort)** into our own ACP runtime / VS Code Companion.

---

## 2. Verified Architecture & Code Map

```text
omercnet/vscode-acp/
├── package.json                  # Extension manifest, commands, 2 views, settings schema, 5 prod deps
├── esbuild.js                    # Dual bundle: src/extension.ts (node CJS) + src/views/webview/main.ts (browser IIFE)
├── media/
│   ├── main.css                  # Sidebar chat, plan, attachment chips, modals, ANSI colors, diff styles (1,306 LOC)
│   ├── reset.css & vscode.css    # Base VS Code theme resets
├── src/
│   ├── extension.ts              # Activation root: 1 singleton ACPClient, 1 ChatViewProvider, 1 AgentSessionTreeProvider (363 LOC)
│   ├── sessions.ts               # workspaceState Memento flat session history + bounded wire validation/reconciliation (388 LOC)
│   ├── attachments.ts            # Workspace-contained file/selection/inline attachment pipeline + replay decoding (1,149 LOC)
│   ├── shared/
│   │   └── attachments.ts        # Zero-vscode shared types, RFC 4648 base64, magic-byte MIME sniffers, ACP ContentBlock builder (719 LOC)
│   ├── acp/                      # Cleanly decoupled ACP 1.4 protocol + host-security layer
│   │   ├── client.ts             # ACPClient over ndJsonStream, config-order stream, PGID & Win32 FILETIME teardown (2,114 LOC)
│   │   ├── agents.ts             # Static 13-agent registry + PATH/override discovery (161 LOC)
│   │   ├── agentPaths.ts         # Workspace-Trust-gated agentPaths selector (38 LOC)
│   │   ├── agentCommand.ts       # Fail-closed PATH resolver, untrusted-dir scrubber, Windows npm shim decoder (581 LOC)
│   │   ├── workspace-files.ts    # /proc/self/fd descriptor traversal, arm64 flag probing, (dev,ino) root pinning (838 LOC)
│   │   ├── mcp.ts                # 4-tier MCP settings + .vscode/mcp.json JSONC loader + McpSecretRedactor (782 LOC)
│   │   └── diagnostics.ts        # Allowlisted, secret-safe ACP JSON-RPC traffic tracer (507 LOC)
│   ├── views/
│   │   ├── chat.ts               # WebviewViewProvider monolith: chat orchestration, FS/terminal handlers, permission grants (3,969 LOC)
│   │   ├── sessions.ts           # Multi-agent Agent Sessions TreeView with per-agent lazy SessionProbe subprocesses (834 LOC)
│   │   └── webview/main.ts       # Vanilla DOM WebviewController: marked+DOMPurify, ANSI, naive diffs, modals, drafts (3,016 LOC)
│   └── test/                     # Unit tests + mock ACP server (~19k LOC)
└── e2e/                          # 16 Playwright Electron specs (~4.5k LOC)
```

### Key Code Citations

| Subsystem | Verified Entrypoints & Files |
|---|---|
| **Extension Composition Root** | `src/extension.ts:64-168` (`activate` returns `Promise<void>`, instantiates 1 `ACPClient`, 1 `ChatViewProvider` with `retainContextWhenHidden: true`, 1 `AgentSessionTreeProvider`, moves chat to `workbench.panel.chat`); `src/extension.ts:186-210` (`addSelectionToChat`); `src/extension.ts:358-363` (`deactivate` teardown) |
| **Session Persistence & Validation** | `src/sessions.ts:4-18, 31-49` (`vscode-acp.sessionHistory` flat `StoredSession[]` in VS Code `workspaceState`, max 50 default / 200 cap); `src/sessions.ts:79-244` (`assertBoundedSessionPagePayload`, `normalizeAgentSessionPage`); `src/sessions.ts:280-329` (serialized `WeakMap` mutation queue); `src/sessions.ts:331-388` (`reconcileAgentSessions`) |
| **ACP Client & Process Lifecycle** | `src/acp/client.ts:86-187` (`parseSupportedConfigOptions`, skips `boolean`); `src/acp/client.ts:285-342` (`preserveConfigResponseOrder`); `src/acp/client.ts:366-459` (JSON-RPC error classification); `src/acp/client.ts:508-794` (POSIX `-pid` PGID + Win32 FILETIME P/Invoke descendant kill); `src/acp/client.ts:1025-1373` (`connect`, `ndJsonStream`, capability negotiation); `src/acp/client.ts:1445-1761` (`newSession`, `listSessions`, `loadSession`, `resumeSession`); `src/acp/client.ts:2011-2021` (unwired `cancel()`) |
| **Agent Discovery & Trust** | `src/acp/agents.ts:21-100` (static 13-agent `AGENTS` list); `src/acp/agentPaths.ts:14-38` (Workspace Trust scope filter); `src/acp/agentCommand.ts:409-581` (fail-closed `resolveWindowsCommandShim`, `resolveAgentCommand`, `createAgentEnvironment`) |
| **Filesystem Containment & Dirty Checks** | `src/acp/workspace-files.ts:80-252` (Linux arm64 `O_NOFOLLOW`/`O_DIRECTORY`/`O_PATH` probing); `src/acp/workspace-files.ts:116, 311-382` (`pinnedRootIdentities`); `src/acp/workspace-files.ts:346-367, 704` (`writeTextFile` Linux-only); `src/acp/workspace-files.ts:451-637` (`openViaDescriptors` vs. `openVerified`); `src/views/chat.ts:1594-1681` (`assertNoDirtyEditor` inode/path check) |
| **Terminal & Permission Security** | `src/views/chat.ts:249-337, 427-534` (env allowlist, SHA-256 `terminalPermissionKey`/`terminalLaunchKey`, `buildWindowsBatchCommandLine`); `src/views/chat.ts:1682-2222` (double-checked launch, 8-terminal cap, 1 MiB UTF-8-safe ring buffer, PGID/Win32 teardown); `src/views/chat.ts:2269-2450` (`handleRequestPermission`); `src/views/webview/main.ts:317-406, 2725-2865` (500 ms click guard + scroll-to-bottom unlock) |
| **MCP Injection & Diagnostics** | `src/acp/mcp.ts:94-245, 285-332` (4-tier precedence, JSONC duplicate-key rejection, 16-server cap); `src/acp/mcp.ts:391-430` (`McpSecretRedactor`); `src/acp/mcp.ts:586` (strict `https:` only); `src/acp/diagnostics.ts:28-89, 162-267, 292-366` (secret-safe stream wrapper) |
| **Multi-Agent Session Tree & UI** | `src/views/sessions.ts:155-834` (`AgentSessionTreeProvider`, lazy per-agent `SessionProbe`, pagination/cursor-loop guard, Load/Resume QuickPick); `src/views/webview/main.ts:16-34, 283-310, 434-768, 898-1166, 1484-1868` (Markdown/DOMPurify, ANSI, broken diff escaping, drafts, slash autocomplete, sticky plan) |
| **Attachments & Tool Links** | `src/shared/attachments.ts:17-62, 288-415, 623-719`; `src/attachments.ts:44-91, 142-826, 1049-1149`; `src/views/chat.ts:893-1018, 3346-3465` (selection chips, jump-to-line `handleOpenToolLocation`, audio byte-accounting omission in `pendingInlineBytes`) |

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score | Code-Cited Justification |
|---|---:|---|
| **#1 Model-Agnostic Core** | **4** | Official ACP 1.4 client (`@agentclientprotocol/sdk@1.4.0`, `src/acp/client.ts:4, 1167-1337`) supporting 13 built-in agents (`src/acp/agents.ts:21-100`), dynamic capability negotiation (modes, `configOptions`, auth handoff, rich prompts), and 4-tier MCP server injection (`src/acp/mcp.ts:94-332`). Deducted from 5 for hardcoded static agent registry (cannot register custom agent IDs/args, `agents.ts:104-114`), single active agent/session (`client.ts:809`), agent-owned opaque state, HTTPS-only remote MCP blocking `http://localhost` (`mcp.ts:586`), skipped `boolean` config options (`client.ts:114-119`), and `npx` false-positive availability (`agents.ts:31, 37`). |
| **#2 Physics Sim Tracker** | **0** | Absent. Zero experiment/run entity, parameter sweep table, metric parser, numerical health checks, observable plots, or remote compute job tracking. Only generic tool-call cards truncated at 500 chars (`src/views/webview/main.ts:699-715`) and VS Code Pseudoterminals (`src/views/chat.ts:1886-1965`). |
| **#3 Subagents Tracker** | **1** | No subagent hierarchy, no concurrent agent sessions (`ACPClient.currentSessionId` is singular; switching cancels/closes prior session, `src/acp/client.ts:809, 1474-1535`), no Git worktree isolation or collision visibility, no token/cost tracking (`usage_update` ignored at `src/views/chat.ts:2592-2696`). Credit given for multi-agent `Agent Sessions` browser (`src/views/sessions.ts:155-834`), sticky single-agent `Agent Plan` widget (`main.ts:1810-1868`), and orphan-free PGID/Win32 teardown across up to 8 terminals (`chat.ts:300, 2083-2193`). |
| **#4 Side-Chat Tree** | **1** | Strictly linear single-threaded chat (`src/views/webview/main.ts:1452-1516`). `StoredSession` (`src/sessions.ts:31-41`) has zero parent/branch/DAG metadata. ACP `session/fork` appears only in the diagnostics allowlist (`src/acp/diagnostics.ts:39`) and is unimplemented in `ACPClient` and UI; no side chats, no distill/merge-back, and no prompt-cache fork control. |
| **#5 Explorer & Multi-Media** | **2** | Inherits VS Code's surrounding Explorer/editor, adds `Add Selection to Chat` with line ranges & unsaved buffer capture (`src/extension.ts:186-210`, `src/attachments.ts:494-544, 766-773`), clipboard paste / drag-and-drop image & audio attachments with magic-byte checks (`src/shared/attachments.ts:318-415`), and tool-location jump-to-line (`src/views/chat.ts:3389-3448`). Deducted because the chat UI has zero KaTeX/LaTeX math, zero syntax highlighting (contradicting `README.md:18`), broken HTML-escaped diffs (`main.ts:294-300, 699-715`), no PDF/SVG/plot viewer, no HDF5/NPZ/Parquet support, and omits `.tex`/`.lean`/`.ipynb` from `MIME_TYPES_BY_EXTENSION` (`src/attachments.ts:44-91`). |
| **#6 Logical Knowledge Graph** | **0** | Absent. No graph, canvas, claim/derivation/artifact schema, or staleness propagation. The only tree UI is a 2-level `Agent → Session` VS Code TreeView (`src/views/sessions.ts:200-436`). |
| **#7 File Org & Safe GC** | **1** | Zero workspace organization conventions, zero file cleanup/GC, zero worktree management, zero soft-trash or gitignored-binary deletion checks, and zero `PreToolUse` hooks. Minimal credit for strict workspace-root containment (`src/acp/workspace-files.ts`) and dirty-editor write refusal (`src/views/chat.ts:1594-1659`) plus bounded `workspaceState` session eviction (`src/sessions.ts:386-387`). |
| **#8 Physics-Specific (#8a–#8i)** | **0** | Absent across all physics pillars: zero SymPy/Lean/TeX bridge (`.tex`/`.lean` aren't even mapped as text MIME types at `src/attachments.ts:44-91`), zero Zotero/arXiv integration, zero isolated numerical verification, zero notation consistency, zero Slurm/HPC integration. |
| **A1 Frontend UI/UX & Workbench Polish** | **3** | Clean, accessible VS Code Secondary Side Bar integration (`src/extension.ts:162-168`, `retainContextWhenHidden: true`), ARIA/focus-trapped modals, `vscode.setState` input draft persistence (`src/views/webview/main.ts:898-911`), slash autocomplete (`main.ts:1691-1808`), and jump-to-line tool links (`chat.ts:3389-3448`). Held back by single-webview lock-in (no split chat panels or multi-window pop-out), **no Stop/Cancel button** (`client.ts:2011` unwired), hijacked right-click `contextmenu` for message copy (`main.ts:1485-1489`), no Reveal-in-Explorer / Copy-Path actions, broken HTML-escaped diffs, 500-char tool output truncation, and 140 px `<select>` clipping (`media/main.css:64`). |
| **A2 Remote Control (`C → A → B`)** | **2** | Implicitly runs as a VS Code workspace extension on a Remote-SSH / Dev Container / WSL host (`package.json` omits `extensionKind`, `README.md:130, 165`), enabling a basic 2-machine `C → A` editor session. However, agent subprocesses and terminals are bound to the VS Code Extension Host lifetime and killed on window close (`src/extension.ts:358-363`), with no persistent headless daemon on Machine A surviving disconnects and zero Machine B (Slurm/SSH) compute dispatch, MFA-safe backoff, or selective artifact sync. |
| **A3 Forkability & Rebase Cost** | **4** | Compact 14-file TypeScript codebase (~15.5k prod LOC, ~23.7k test LOC), 5 runtime deps, 67-line `esbuild.js`, zero DB migrations, and 3-OS CI (`.github/workflows/ci.yml`). The `src/acp/*` and `src/shared/*` modules are cleanly decoupled (6 files have zero `vscode` imports). Held back from 5 by the two large view monoliths (`src/views/chat.ts` 3,969 LOC; `src/views/webview/main.ts` 3,016 LOC) tightly coupled to one singleton `ACPClient`. |
| **A4 Plugin / Extension Surface** | **3** | Strong external tool surface via ACP 1.4 + 4-tier MCP server injection (`.vscode/mcp.json` + settings, `src/acp/mcp.ts:247-332`). However, `activate()` returns `Promise<void>` (`src/extension.ts:64-66`) with zero exported VS Code extension API, no `vscode.lm` / `ChatParticipant` registration, hardcoded static agent list (`agents.ts:21-100`), closed vanilla-DOM UI/cards, no deterministic tool hooks, and `http://localhost` MCP rejected (`mcp.ts:586`). |
| **A5 License & Packaging** | **4** | Clean MIT license (`LICENSE:1-21`), 100% permissive runtime dependency tree (Apache-2.0 / MIT / MPL-or-Apache), active Dec 2026 commits (`acca6d3`, `2026-12-04`), Marketplace + Open VSX distribution, and 3-OS CI with coverage + Playwright E2E + VSIX packaging. Held back from 5 by solo-maintainer bus factor (`44★`, `preview: true` in `package.json:9`) and intentionally disabled `fs/write_text_file` on macOS/Windows (`src/acp/workspace-files.ts:365`). |
| **A6 Safety & Data-Loss Invariants** | **4** | Near-reference ACP host security: `/proc/self/fd` race-free traversal + arm64 `O_NOFOLLOW`/`O_DIRECTORY` runtime probing (`workspace-files.ts:80-252, 511-561`), pinned `(dev, ino)` workspace roots, dirty-editor inode conflict refusal (`chat.ts:1594-1659`), SHA-256 double-verified terminal grants with 500 ms + scroll-review modal (`chat.ts:427-510, 1794-1945`, `main.ts:2745-2865`), POSIX PGID + Win32 FILETIME teardown (`client.ts:508-794`), fail-closed `PATH`/shim resolution (`agentCommand.ts:409-581`), `McpSecretRedactor`, secret-safe `ACPDiagnostics`, strict CSP/DOMPurify, and wire/buffer bounds. Held back from 5 by missing prompt-cancel UI, zero token/cost guardrails, zero gitignored-binary deletion checks, and `pendingInlineBytes` omitting `audio` (`chat.ts:3455-3465`). |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model & Graph Schema (`#2, #6`)
- **Storage engine:** There is no SQLite/Postgres DB or Git-diffable file store. Session metadata lives exclusively as a flat JSON array in VS Code's opaque `workspaceState` (`Memento`) under key `vscode-acp.sessionHistory` (`src/sessions.ts:4, 246-274`), capped at `vscode-acp.sessions.maxHistory` (default `50`, max `200`, `package.json:500-506`, `src/sessions.ts:387`). Writes are serialized per `Memento` via a `WeakMap<Memento, Promise<unknown>>` queue (`src/sessions.ts:280-329`).
- **Schema:** `StoredSession` (`src/sessions.ts:31-41`) holds `{ sessionId, agentId, cwd, configurationResource?, additionalDirectories?, createdAt, lastUsedAt, preview, messageCount }`. Full conversation transcripts are **not** stored by the extension at all — they live strictly inside each ACP agent's own private storage and are rehydrated on demand via `session/load` (`src/views/chat.ts:1337, 2605-2632`).
- **Lineage & graph:** Zero `parent_id`, branch pointers, logical edges, or layout coordinates. Good defensive wire-validation bounds exist when ingesting `session/list` pages (`MAX_AGENT_SESSION_PAGE_ENTRIES = 200`, `MAX_AGENT_SESSION_TOTAL_ENTRIES = 1000`, `MAX_AGENT_SESSION_PAGE_WIRE_BYTES = 1 MiB`, `MAX_AGENT_SESSION_PAGE_JSON_NODES = 20_000`, depth ≤ 16, `src/sessions.ts:6-18, 79-244`).

### Probe 2 — Run Cards & Metric Coupling (`#2, #8a`)
- No run card, experiment summary, or metric parser exists anywhere in the repository.
- Agent actions render as collapsible `<details class="tool-item">` entries inside assistant chat bubbles (`src/views/webview/main.ts:643-768`), displaying status icons (`⋯`, `✓`, `✗`, `×`), emoji kind icons (`main.ts:417-428`), command/description preview, clickable workspace file locations, and output hard-truncated at 500 characters (`main.ts:700-703`).
- **Verified rendering bugs in tool cards:**
  1. **Broken HTML-escaped diffs:** `getToolOutput()` (`src/views/webview/main.ts:294-300`) sets `tool.output = renderDiff(...)` (which returns `<div class="diff-container">...`), and then `getToolsHtml()` (`main.ts:699-715`) slices `tool.output` at 500 characters and runs `escapeHtml(truncated)` over it — rendering literal escaped HTML tags (`&lt;div class=&quot;diff-container&quot;&gt;...`) instead of styled diffs! Furthermore, `computeLineDiff()` (`main.ts:561-593`) is not an LCS/Myers diff: it unconditionally emits every line of `oldText` as `-` followed by every line of `newText` as `+`.
  2. **Stubbed terminal embedding:** In `src/views/chat.ts:2645-2654`, when a `tool_call` or `tool_call_update` contains `{ type: "terminal", terminalId }`, `chat.ts` sets `terminalOutput = "[Terminal: ${terminalContent.terminalId}]"` without reading `this.terminals.get(terminalId)?.output`. ANSI rendering (`main.ts:434-550`) only fires when an agent copies terminal text directly into `content[0].content.text` or `rawOutput.output` (still capped at 500 chars).

### Probe 3 — Chat Tree & Prompt Builder (`#4`)
- **Zero tree/DAG branching:** Chat history is a flat DOM list (`#messages`, `src/views/webview/main.ts:1452-1516`). Although `session/fork` appears in `KNOWN_METHODS` (`src/acp/diagnostics.ts:39`), `ACPClient` implements only `session/new`, `session/list`, `session/load`, `session/resume`, and `session/close` (`src/acp/client.ts:1445-1761`). There is no side chat, no branch switcher, and no distill/merge-back workflow.
- **Prompt builder & cache behavior:** `buildPromptContent()` (`src/shared/attachments.ts:623-719`) builds one flat `ContentBlock[]` per turn: user text first (`lines 631-633`), followed by up to 10 validated attachments (`image`, `audio`, embedded `resource`, or `resource_link`, aggregate inline cap 10 MiB). System prompt assembly and KV-cache prefix management are completely delegated to the downstream ACP agent process; the client injects no volatile headers into prior turns, so linear turns preserve whatever KV caching the agent provides, while forking is absent.
- **Lossy replay:** On `session/load`, `handleSessionUpdate()` (`src/views/chat.ts:2605-2632`) buffers only `user_message_chunk` (text + attachments) and `agent_message_chunk` (text). Prior tool calls, diffs, agent thoughts, and plans are silently dropped during session restoration.

### Probe 4 — Agent Protocol & Subagent Lifecycle (`#1, #3`)
- **ACP 1.4 adaptation:** `ACPClient` (`src/acp/client.ts:1025-1373`) spawns one agent subprocess via `child_process.spawn` (`shell: false`, `detached: process.platform !== "win32"`, `client.ts:1081-1087`) over `acp.ndJsonStream` (`client.ts:1167-1170`), wrapped in `ACPDiagnostics` (`diagnostics.ts:292-366`) and `preserveConfigResponseOrder` (`client.ts:285-342` — solving async race ordering between `session/set_config_option` responses and concurrent `config_option_update` notifications).
- **Hardcoded agent catalog & false availability:** `AGENTS` (`src/acp/agents.ts:21-100`) statically lists 13 agents. `vscode-acp.agentPaths` overrides paths only for those 13 IDs (`agents.ts:104-114`); users cannot define custom ACP agents or arguments. Because `claude-code` (`agents.ts:31`) and `codex` (`agents.ts:37`) use `command: "npx"`, `getAgentsWithStatus()` reports them `available: true` whenever `npx` exists on `PATH` regardless of whether their ACP packages are installed.
- **Single active session vs. multi-agent probe overhead:** Only one chat `ACPClient` (`src/extension.ts:102`) and one `currentSessionId` (`client.ts:809`) exist; opening another session cancels the active prompt and calls `session/close` on the old session (`client.ts:1474-1535`). Separately, `AgentSessionTreeProvider` (`src/views/sessions.ts:173-183, 688-715`) spawns an independent, read-only `SessionProbe` (`ACPClient` with FS capabilities disabled) per expanded agent in the `Agent Sessions` view and keeps those subprocesses alive until manual refresh or extension disposal — meaning inspecting OpenCode's sessions while chatting with OpenCode runs **two concurrent OpenCode ACP processes**.
- **Orphan-free cascade teardown (standout strength):**
  - POSIX (`src/acp/client.ts:508-526, 762-784`; `src/views/chat.ts:2104-2168`): kills the entire process group `-processId` with `SIGTERM`, polls `process.kill(-pid, 0)` up to 1,000 ms, then escalates to `SIGKILL` on `-processId`. Next connection waits on `await this.processTermination` (`client.ts:1066`).
  - Windows (`src/acp/client.ts:620-750`; `src/views/chat.ts:2083-2102`): pins process creation timestamps (`WindowsProcessIdentity`) and executes a bounded PowerShell P/Invoke (`OpenProcess` + `GetProcessTimes` FILETIME check with `delta <= 10` + `TerminateProcess`) over up to 64 passes of `Win32_Process` descendants to eliminate PID-reuse race kills.
- **Missing lifecycle controls & unimplemented delete/usage:**
  - `ACPClient.cancel()` (`src/acp/client.ts:2011-2021`) has **zero callers** in `chat.ts` or `main.ts` — there is no Stop button or cancel command for an in-flight turn (`sendBtn` simply disables while `promptPending`, `main.ts:1610`).
  - `handleDeleteStoredSession()` (`src/views/chat.ts:1148-1169`) removes only the `workspaceState` cache record and never calls ACP `session/delete`; refreshing `Agent Sessions` restores the session via `reconcileAgentSessions`.
  - `usage_update` and `compaction_update` are ignored in `handleSessionUpdate()` (`chat.ts:2592-2696`), providing zero token/cost visibility.
  - Streaming memory is well-bounded: `ACPClient` persists zero streaming log to disk, terminal output uses a 1 MiB UTF-8-boundary-safe ring buffer (`chat.ts:280, 1995-2013`), and stderr buffers cap at 10 KB (`chat.ts:1564-1566`).

### Probe 5 — Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **Windowing & layout:** Contributes one singleton sidebar `WebviewView` (`vscode-acp.chatView`, auto-moved to Secondary Side Bar on first run, `src/extension.ts:137-168`) and one sidebar TreeView (`vscode-acp.sessionsView`). Never calls `vscode.window.createWebviewPanel` — no split multi-agent chat panes, no editor-tab pop-out, no multi-window chat support. `media/main.css:64` caps `.inline-select` at `max-width: 140px`, clipping long model identifiers.
- **File path tracing & editor integration:**
  - **Strong:** `ACP: Add Selection to Chat` (`Cmd+Shift+I`, `extension.ts:186-210`, `chat.ts:893-1018`) attaches `relativePath:Lx-Ly` including unsaved edits; clicking a tool-call location opens the canonical workspace file directly at the advertised line (`chat.ts:3389-3448`, `main.ts:955-971`).
  - **Missing:** No `Reveal in Explorer`, `Copy Path`, or `Open Externally` actions on tool locations, attachment chips (chips are non-clickable), or file paths mentioned in Markdown prose.
- **Clipboard & draft reliability:**
  - Composer draft text survives webview reload via `vscode.getState`/`setState` (`main.ts:898-911`), and failed prompts restore both text and pending attachments (`chat.ts:3085-3100`), though pending attachment chips are intentionally dropped on webview reload (`chat.ts:850-853`).
  - Clipboard image paste works (`main.ts:972-979`). However, message copying overrides the native `contextmenu` right-click event on user/assistant messages (`main.ts:1485-1489`, `chat.ts:815-820`), breaking standard right-click copy of highlighted text, and code blocks have no copy button.
- **Scientific media & formatting:**
  - Markdown uses `marked` v17 + `DOMPurify` v3.5.0 with strict CSP (`chat.ts:3898`, `main.ts:16-34`). **No KaTeX/MathJax math rendering**, **no code syntax highlighter** (contradicting `README.md:18`), **no Mermaid/SVG/PDF/plot rendering**, and **no HDF5/Zarr/NPZ/Parquet viewer**.
  - `MIME_TYPES_BY_EXTENSION` (`src/attachments.ts:44-91`) covers common web/coding extensions plus `.png/.jpg/.gif/.webp/.svg/.pdf/.csv/.mp3/.wav/.webm/.ogg`, but omits `.tex`, `.bib`, `.lean`, `.ipynb`, `.jl`, `.f90`, `.h5`, `.npz`, `.parquet` — meaning `.tex` and `.lean` files have `mimeType === undefined` and cannot be embedded as `resource` blocks even when the agent advertises `embeddedContext` (`attachments.ts:753-754`, `shared/attachments.ts:64-72`).
  - **Minor bug:** `pendingInlineBytes()` (`src/views/chat.ts:3455-3465`) sums `image` and `text` payload bytes but omits `audio` payloads during draft assembly (still caught later at send time by `buildPromptContent` in `src/shared/attachments.ts:660-680`).

### Probe 6 — Remote Control & HPC Sync (`#2, #8i, A2`)
- **2-machine VS Code Remote-SSH (`C → A`):** Because `package.json` omits `extensionKind`, VS Code runs `vscode-acp` on the **Remote Extension Host** in Remote-SSH / Dev Containers / WSL (`README.md:130, 165`), where `folder.uri.scheme === "file"` works natively on Machine A and `.vscode/mcp.json` is read through `vscode.workspace.fs` (`src/acp/mcp.ts:360`).
- **Hard failure for persistent `C → A → B` research workflows:**
  - Agent processes and managed terminals are child processes of the VS Code Extension Host window (`src/acp/client.ts:1081`, `src/views/chat.ts:1928`). Closing the VS Code window or dropping the remote host triggers `deactivate()` (`src/extension.ts:358-363`), forcefully killing the agent PGID and all running terminals. There is no persistent headless daemon on Machine A (`systemd`/socket/HTTP/WS server) that survives Laptop C sleep/disconnect.
  - Zero Machine B (HPC/Slurm/PBS/SSH) execution layer, zero MFA-safe SSH retry/ControlMaster handling, zero cached job polling, and zero selective artifact pull-back. (Even attaching a local SSH-tunneled HTTP MCP bridge is blocked by the strict `url.protocol !== "https:"` rule at `src/acp/mcp.ts:586`.)

### Probe 7 — File Hygiene, Hooks & Destructive Ops (`#7, A6`)
- **Workspace hygiene & GC:** Absent — no folder structure conventions, no worktree lifecycle, no outdated-file pruning, no soft-trash, and no gitignored scientific-binary check prior to deletion.
- **Host-side filesystem & execution safety (reference-grade patterns):**
  - **Race-free Linux containment + root pinning (`src/acp/workspace-files.ts`):** Pins each workspace folder's `(dev, ino)` at capability negotiation (`lines 116, 311-382`). On Linux, runtime-probes the true host `O_NOFOLLOW`, `O_DIRECTORY`, and `O_PATH` bitmasks against `/proc/self/{exe,fd,status}` to avoid Electron arm64 `fs.constants` bugs (`lines 80-252`), then walks `/proc/self/fd/<parent.fd>/<segment>` (`lines 511-561`) rejecting symlinks, dangling links, FIFOs (`O_NONBLOCK`), and multiply-linked files (`nlink !== 1` on write, `lines 428-435`). On macOS/Windows, uses ancestor `(dev, ino)` pinning (`openVerified`, `lines 569-637`) for reads and **fails closed by disabling `fs/write_text_file` (`writeTextFile: false`, `lines 360-366, 704`)**.
  - **Dirty-editor write conflict guard (`src/views/chat.ts:1594-1681`):** Refuses ACP writes whenever any dirty VS Code `TextDocument` matches the canonical target path OR `(dev, ino)`, re-checking both before open and before `truncate(0)`.
  - **Double-verified terminal permission grants (`src/views/chat.ts:427-510, 1682-1945, 2269-2450`, `main.ts:317-406, 2745-2865`):** Every `terminal/create` must match a SHA-256 `terminalPermissionKey` from an approved permission modal AND a second SHA-256 `descriptorKey` of the canonical executable, argv, realpath `cwd`, and allowlisted environment (`SAFE_INHERITED_ENVIRONMENT_NAMES`, `chat.ts:249-267`) re-verified immediately before `spawn(..., { shell: false })`. Permission modals enforce extension-owned labels (ignoring agent labels), redact sensitive keys, disable approval buttons for 500 ms (`PERMISSION_GUARD_MS`), and require scrolling overflowing payloads to the bottom before unlocking approval.
  - **Fail-closed executable resolution & secret redaction:** `src/acp/agentCommand.ts:409-581` eliminates `shell: true` and relative/untrusted `PATH` hijacking (including decoding Windows npm `.cmd`/`.bat` shims); `src/acp/mcp.ts:391-430` scrubs resolved `${env:...}` secrets from errors; `src/acp/diagnostics.ts:162-267` logs structural RPC metadata only.
  - **No deterministic `PreToolUse` hook engine:** Agents running native tools or an approved shell (`bash`/`python`) execute with the user's OS privileges outside the extension's ACP FS/terminal wrappers (`README.md:117`).

### Probe 8 — License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **License hygiene:** Clean MIT (`LICENSE:1-21`). Verified all 5 runtime deps in `package-lock.json` (`@agentclientprotocol/sdk` Apache-2.0, `dompurify` MPL-2.0/Apache-2.0, `jsonc-parser` MIT, `marked` MIT, `vscode-jsonrpc` MIT). Zero watermark/proprietary traps. (Dev-only tools include `@vscode/vsce-sign` and `ovsx` EPL-2.0, none shipped at runtime.)
- **Extension seam:** Only external seams are ACP 1.4 (limited to the 13 hardcoded agent IDs) and MCP servers via `vscode-acp.mcpServers` / `.vscode/mcp.json` (max 16 servers, HTTPS-only for remote URLs). `activate()` returns `Promise<void>` (`src/extension.ts:64-66`), so other VS Code extensions cannot plug in custom panels, tool cards, or hooks.
- **Concrete effort:** `S` (1–2 days) to lift the standalone `src/acp/*` & `src/shared/attachments.ts` modules into our harness; `XL` (multi-month rewrite) if attempting to fork this extension into a persistent multi-agent physics research workbench.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### If Forking (Not Recommended — Effort: `XL`, High Rebase Risk)
- **Exact files to touch:**
  - `src/extension.ts` (replace singleton `ACPClient`/`ChatViewProvider` with a persistent daemon client and multi-panel `createWebviewPanel` manager, export an extension API).
  - `src/acp/agents.ts` (replace hardcoded `AGENTS` array with configurable custom ACP agent definitions).
  - `src/acp/client.ts` (wire `cancel()`, add `session/fork`, `session/delete`, `usage_update`, and `boolean` config options; decouple from 1-session-per-client if multiplexing).
  - `src/acp/mcp.ts:586` (allow `http://127.0.0.1` / `http://localhost` loopback MCP endpoints).
  - `src/attachments.ts:44-91` (add `.tex`, `.bib`, `.lean`, `.ipynb`, `.jl`, `.f90` MIME mappings) and `src/views/chat.ts:3455-3465` (fix `pendingInlineBytes` audio omission).
  - `src/views/chat.ts` (3,969 LOC) & `src/views/webview/main.ts` (3,016 LOC) — must be decomposed and largely rewritten to add Stop/Cancel, fix HTML-escaped diffs + LCS diffing, wire live terminal output into tool cards, add KaTeX + syntax highlighting, branching chat trees, sim run cards, and subagent views.
- **Rebase risk:** High. Upstream actively lands dense security and ACP-spec PRs directly into `chat.ts` and `main.ts` (see v1.4 → v1.6 changelog).

### If Extending / Composing Without Forking (Limited Utility Today)
- **Available seams:** `.vscode/mcp.json` (`src/acp/mcp.ts:14`) lets you inject physics MCP servers (e.g., Zotero, arXiv, Slurm, SymPy) over `stdio` or HTTPS into any of the 13 built-in ACP agents with zero code changes, and `vscode-acp.agentPaths` (`src/acp/agentPaths.ts`) lets you point existing agent IDs at custom binaries.
- **Blocked without patching core:** Custom ACP agent IDs/args (e.g., pointing at our own physics daemon via ACP), `http://localhost` MCP servers, canceling in-flight prompts, viewing LaTeX math or working diffs in chat, concurrent multi-agent sessions, session forking, custom UI panels/cards, and persistent remote daemons surviving VS Code disconnects.

### Best Modules / Patterns to Borrow (Recommended — Effort: `S`)
All of the following MIT-licensed files/algorithms are extraordinarily well-engineered (with comprehensive unit test suites in `src/test/`) and can be lifted cleanly into our own TypeScript ACP host or VS Code Companion:
1. **`src/acp/workspace-files.ts`** *(only light `vscode.Uri`/`WorkspaceFolder` shim needed)* — Linux `/proc/self/fd` race-free descriptor traversal (`openViaDescriptors`), runtime Electron arm64 `O_NOFOLLOW`/`O_DIRECTORY` probing, `(dev, ino)` workspace root pinning, and `nlink !== 1` write rejection.
2. **`src/acp/client.ts:508-794` & `285-342`** *(zero `vscode` imports)* — POSIX `-pgid` `SIGTERM → SIGKILL` teardown, Windows FILETIME-verified P/Invoke descendant-tree termination (`buildWindowsOrphanTerminationScript`), and `preserveConfigResponseOrder` JSON-RPC stream transformer.
3. **`src/acp/agentCommand.ts`** *(zero `vscode` imports)* — Fail-closed executable lookup without `shell: true`, untrusted-workspace `PATH` scrubbing (`createAgentEnvironment`), and safe Windows npm `.cmd`/`.bat` shim decoding (`resolveWindowsCommandShim`).
4. **`src/acp/diagnostics.ts`** *(zero `vscode` imports)* — Allowlist-only, bounded, secret-safe ACP JSON-RPC stream observer (`ACPDiagnostics.wrap`).
5. **`src/acp/mcp.ts:126-245, 391-430`** — JSONC duplicate-property AST validation (`rejectDuplicateJsonProperties`) and `McpSecretRedactor` (scrubbing raw + JSON-escaped resolved env secrets from error stacks).
6. **`src/shared/attachments.ts`** *(zero `vscode` imports)* — Canonical RFC 4648 base64 validator, magic-byte image/audio MIME sniffers, and capability-negotiated ACP `ContentBlock` builder.
7. **Algorithms from `src/views/chat.ts` & `src/views/webview/main.ts`** — Dirty-editor `(dev, ino)` conflict guard (`chat.ts:1594-1659`), SHA-256 double-checked terminal permission grant (`chat.ts:427-510, 1794-1945`), and 500 ms click-jack + scroll-to-bottom permission review modal (`main.ts:2745-2865`).
