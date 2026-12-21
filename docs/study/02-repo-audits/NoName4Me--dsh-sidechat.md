# Repo Audit: `NoName4Me/dsh-sidechat`

- **URL:** https://github.com/NoName4Me/dsh-sidechat
- **Audited Commit:** `a2c20fd` (`2026-12-17`) · **Version:** `0.2.0` (npm `@jonge/dsh-sidechat`)
- **Verified License:** `MIT` (verified in `LICENSE:1-21`, Copyright 2026 SideNotes contributors, and `package.json:7`; zero bundled runtime `dependencies` — `peerDependencies` are strictly MIT `@deepseek-ai/cordis`, MIT `@deepseek-ai/dsh-*`, and MIT `react`/`react-dom`; `devDependencies` are MIT `tsdown`/`typescript`/`prettier`; `pnpm-lock.yaml` verified free of `tldraw`, GPL/AGPL, watermark, or proprietary traps)
- **Track:** `Tier-1` — `Track D: Recursive Side-Chat Trees & Spatial Canvas Chats`
- **Primary Stack:** TypeScript 5.8 strict (`Node >=24.9`, `pnpm 11.28.5`, `tsdown` dual build: Node ESM Host plugin `lib/index.mjs` + classic-script `window.__ModuleLoader__.load` CJS React 18 Client bundle `lib/client.js`) targeting DeepSeek Harness (`@deepseek-ai/cordis` + `@deepseek-ai/dsh-*` `>=0.2.1-rc.2 <0.3.1-0`)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S` *(lifting/adapting its MIT `src/domain/`, `src/host/`, and `src/client/` modules into a recursive, 3-policy, physics-ready DSH Side-Chat Tree plugin — fixing two promotion lifecycle bugs, lifting the 1-level depth cap, adding read-only inspection tools, push subscriptions, and i18n)*

---

## 1. Executive Verdict

`NoName4Me/dsh-sidechat` (`@jonge/dsh-sidechat`, **3,619 LOC across 31 source files**) is an exceptionally clean, security-disciplined **DeepSeek Harness (DSH) Host+Client plugin** that provides 1-level anchored side conversations inside DSH's native right Sidebar (`src/host/index.ts`, `src/client/index.ts`). Answering the Phase 1 architectural question directly from source: **yes, all three core invariants are genuinely implemented at the Host/UI boundary — with two subtle promotion bugs uncovered in code review.** First, its **zero-tool side-chat sandbox** is Host-enforced and fail-closed on both `create()` and `resume()` via `agentCtx.tools.guard(...)` scoped to the child session ID (`src/host/dsh-runtime-bridge.ts:28, 108-114, 151-157`), far stronger than DSH's own prompt-only experimental sidechat — *however*, `promote()` never detaches/disposes the live `SideAgentHandle`, leaving a promoted session blocked by `READ_ONLY_DENIAL` in-process until restart (and killed on plugin unload), while post-restart `ensure()` unconditionally re-archives promoted sessions (`src/host/dsh-session-adapter.ts:162-174, 241-265`). Second, **draft-only explicit merge-back** is ironclad: the Host exposes zero write path to `parentSessionId`, and the Client pairs one-click in-thread distillation (`SideChatOverlay.tsx:288-292`) with clipboard copy and DSH's native `conversation.input.insertQuote` (`src/client/bring-back.ts:10-36`), never auto-sending. Third, **zero-copy promotion** attaches the exact deterministic child session (`session-sidechat-<id>`) to the parent's resolved workspace (`direct -> traceSession -> cwd`) and unarchives it without copying history (`src/host/dsh-runtime-bridge.ts:169-206`). **Hard walls for physics auto-research:** explicitly non-recursive (1-level only, `docs/design.md:24`), all-or-nothing zero-tool policy (no read-only file/HDF5/SymPy verification tier), `forkBoundary` unconditionally rejecting even `light` side chats during unfinished parent turns (`dsh-session-adapter.ts:179`), text/reasoning-only history dropping images/plots and truncating at 50 messages with 1.25 s polling (`src/host/history.ts:34-51, 95`, `SideChatOverlay.tsx:201`), hardcoded Simplified Chinese runtime UI, and a single-process JSON metadata file (`src/domain/file-repository.ts:37-44`). **Takeaway:** **Borrow Module / Pattern (`S` effort)** — lift its MIT Ports & Adapters domain/coordinator/adapter architecture, deterministic crash-safe child binding, Host `tools.guard` pattern, draft-only `insertQuote`, and DOM Range source anchoring directly into our physics recursive Side-Chat Tree DSH plugin rather than deploying `@jonge/dsh-sidechat` unmodified.

---

## 2. Verified Architecture & Code Map

```text
dsh-sidechat/                        (3,619 LOC across 31 src files; 28/28 unit tests pass in 264ms on bare Node)
├── package.json                     # @jonge/dsh-sidechat@0.2.0, MIT, zero runtime deps, DSH peerDeps >=0.2.1-rc.2 <0.3.1-0
├── dsh.plugin.json                  # DSH plugin manifest (id: dsh-external/dsh-sidechat, tools:[], skills:[])
├── cordis.patch.yml                 # DSH bundle patch inserting '@jonge/dsh-sidechat' as Cordis id 'dsh-sidechat'
├── tsdown.config.ts                 # Dual build: lib/index.mjs (Node ESM) + lib/client.js (classic CJS loader factory)
├── scripts/
│   ├── check-build.mjs              # Runs lib/client.js in node:vm to verify window.__ModuleLoader__.load contract
│   └── check-manifest.mjs           # Validates package.json / dsh.plugin.json / cordis.patch.yml / locale / icon sync
├── src/
│   ├── shared/
│   │   └── channel.ts               # Logical RPC prefix '/sidechat' (2 LOC)
│   ├── domain/                      # 490 LOC — 100% dependency-free pure TS (tsconfig.domain.json)
│   │   ├── types.ts                 # ContextMode ('light'|'fork'), SideChatStatus, SideChatAnchor, SideChat, Repository
│   │   ├── errors.ts                # SideChatError ('INVALID_INPUT'|'NOT_FOUND'|'INVALID_STATE'|'CONFLICT')
│   │   ├── validation.ts            # Bounds (MAX_TITLE=120, MAX_QUOTE=8000, control-char guard, eventSeq check)
│   │   ├── service.ts               # SideChatService: idempotent create, parent-scoped get/list, 3-retry revision CAS
│   │   ├── file-repository.ts       # Single-process serialized JSON store (0o600, wx temp file + atomic rename)
│   │   └── memory-repository.ts     # In-memory test double
│   ├── host/                        # 1,170 LOC — Cordis plugin + authenticated RPC + DSH session lifecycle
│   │   ├── index.ts                 # Cordis Service 'sidechat'; mounts secured web route & dispose effect
│   │   ├── runtime.ts               # Wires FileSideChatRepository + SideChatService + SideChatCoordinator
│   │   ├── secured-route.ts         # POST /sidechat/{method}, auth:'required', 96 KB cap, connection.admit fallback
│   │   ├── rpc.ts                   # SideChatRpcRouter: owner-only check before parsing, 9 endpoints, error masking
│   │   ├── access.ts                # DshSideChatAccess: verifies parent & anchor against DSH sessionQuery log
│   │   ├── coordinator.ts           # Auth, idempotency content-match check, singleFlight, ensureBound, hydrate, promote
│   │   ├── dsh-session-adapter.ts   # Deterministic session-sidechat-<id>, Light/Fork boundary, ref-counted archive/unarchive
│   │   ├── dsh-runtime-bridge.ts    # Official DSH API bridge: buildForkSeed, tools.guard, 3-tier parentWorkspace promote
│   │   └── history.ts               # Projects child-only text (<=16k) & reasoning (<=8k), drops inherited prefix, cap 50
│   └── client/                      # 1,957 LOC — React 18 UI mounted into 4 official DSH UI seats
│       ├── index.ts                 # Registers sidebarRightTabs + assistant-actions + pane.tab + 2 shell.overlay slots
│       ├── api.ts                   # Thin wrapper over connection.rpc.call('/sidechat', op, payload)
│       ├── intent.ts                # Cross-slot SideChatIntentStore (open new / open existing)
│       ├── catalog.ts               # Session-scoped note list + preview/question cache (bursts up to 40 history calls)
│       ├── bring-back.ts            # Draft-only conversation.input.insertQuote (+ setDraft fallback)
│       ├── source-anchor.ts         # DOM lookup skipping turn-tail/reasoning + cross-node TreeWalker quote Range & flash
│       ├── title.ts                 # First-sentence title extraction via DSH extractMarkdownPlainText
│       ├── styles.ts                # 359 LOC of DSH --dsw-* theme-token CSS (container queries, reduced-motion)
│       ├── Icon.tsx                 # Reuses DSH primitive icons + custom dual-bubble SVG + DSH Tooltip wrapper
│       ├── SideChatAction.tsx       # Assistant message-tail button ('conversation.chat.assistant-actions')
│       ├── SideChatSelectionAction.tsx # pointerup/keyup React Portal into DSH's native Quote capsule
│       ├── SideChatMarkers.tsx      # Right-margin anchor badges + hover tooltips + 15s catalog refresh poll
│       ├── SideChatOverlay.tsx      # Right Sidebar UI (directory/create/thread, 1.25s poll, summarize, promote, bring-back)
│       ├── SideChatComposer.tsx     # ResizeObserver autosize textarea (max 180px), IME-safe Ctrl/Cmd+Enter, send/stop
│       └── SideChatTurnNavigator.tsx # Left-edge turn dots with hover/focus prompt+response preview & scroll tracking
├── tests/                           # 6 dependency-free node:test suites (28 tests, 0 external deps)
└── integration/
    └── official-bridge.test.ts      # Contract tests against real @deepseek-ai/dsh-session & @deepseek-ai/dsh-llm
```

**Component Layer Mapping:**
- **Host Plugin & Authenticated Edge:** `src/host/index.ts:38-78`, `src/host/secured-route.ts:63-115`, `src/host/rpc.ts:60-112`, `src/host/access.ts:18-40`.
- **Storage / Persistence:** Metadata only in `dshHomePath('state', 'sidechat.json')` (`src/host/index.ts:47`, `src/domain/file-repository.ts:41-180`); full transcript history stored solely in DSH's own Session Log under deterministic ID `session-sidechat-<noteId>` (`src/host/dsh-session-adapter.ts:71-75`).
- **Agent Runtime & Sandbox:** `src/host/coordinator.ts:35-170`, `src/host/dsh-session-adapter.ts:118-323`, `src/host/dsh-runtime-bridge.ts:73-212`, `src/host/history.ts:59-102`.
- **UI / Windowing / Anchoring:** Single-screen tab inside DSH's native right Sidebar (`src/client/index.ts:53-80`, `src/client/SideChatOverlay.tsx:135-481`), message-tail button (`SideChatAction.tsx:14-28`), selection capsule Portal (`SideChatSelectionAction.tsx:65-134`), right-margin anchor badges (`SideChatMarkers.tsx:19-129`), and DOM Range source jumper (`src/client/source-anchor.ts:17-143`).
- **Remote / HPC Layer:** Authenticated Host–Client HTTP POST RPC compatible with `dsh --profile web` (verified in `.github/workflows/dsh-web-smoke.yml:50-111`); zero SSH/Slurm/HPC execution layer (out of scope).
- **Plugin / Extension Hooks:** Leaf DSH plugin (`dsh.plugin.json:9-12`: `tools: []`, `skills: []`); registers `ctx.sidechat` Cordis service (`src/host/index.ts:27-31, 38-43`) with private fields and zero runtime extension hooks of its own.

---

## 3. Rubric Scorecard (Code-Cited)

*Note: `NoName4Me/dsh-sidechat` is a single-purpose DeepSeek Harness side-chat plugin. Genuinely out-of-scope functional axes (`#2`, `#3`, `#6`, `#7`, `#8`) are marked `N/A` (`-1` in JSON) per rubric rules; touched functional axes (`#1`, `#4`, `#5`) and all six Architecture/UX/Remote/Safety axes (`A1`–`A6`) are scored `0–5`.*

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| #1 Model-Agnostic Core | **2** | Clean internal runtime ports (`SideSessionPort` in `src/host/coordinator.ts:20-26`, `DshRuntimeBridge` in `src/host/dsh-session-adapter.ts:43-53`) and inherits DSH's multi-provider `{ provider, model, reasoningEffort }` on `fork` (`src/host/dsh-runtime-bridge.ts:36-57, 94-103`). Locked to a single host platform (`dsh >=0.2.1-rc.2 <0.3.1-0`, `package.json:14`, `dsh.plugin.json:7`), exposes no direct ACP/MCP/external-CLI adapter, and `light` mode skips parent-model lookup (`dsh-runtime-bridge.ts:95-98`), silently falling back to global default model. |
| #2 Physics Sim Tracker | **N/A** | Single-purpose side-chat plugin; out of scope (zero simulation run tracking, metrics, or HPC job orchestration). |
| #3 Subagents Tracker | **N/A** | Single-purpose side-chat plugin; out of scope for general multi-agent/swarm/worktree orchestration (manages only its own hidden `session-sidechat-*` child sessions, evaluated under `#4` and `A6`). |
| #4 Side-Chat Tree | **4** | Strong research-ready 1-level side-chat architecture: dual `light` (bounded ≤8,000-char quote curbing bloat) & `fork` (exact anchor `turn/end` cut via `buildForkSeed` with zero prefix mutation preserving KV cache) modes (`src/host/dsh-session-adapter.ts:77-104, 179-193`, `src/host/dsh-runtime-bridge.ts:104-140`); Host-enforced deny-all `tools.guard` on create+resume (`dsh-runtime-bridge.ts:108-114, 151-157`); one-click summary prompt + draft-only `insertQuote` explicit merge-back (`SideChatOverlay.tsx:288-292`, `src/client/bring-back.ts:10-36`); zero-copy workspace promotion (`dsh-runtime-bridge.ts:169-206`); selection/reply anchoring, DOM Range source jump, and turn navigator (`source-anchor.ts`, `SideChatTurnNavigator.tsx`). Short of `5` due to strictly 1-level non-recursive depth (`docs/design.md:24`), unconditional `turn/end` gate blocking `light` chats on active turns (`dsh-session-adapter.ts:179`), zero-tool-only rigidity (no read-only tool tier), 50-item truncation + 1.25 s polling (`history.ts:95`, `SideChatOverlay.tsx:201`), and two promotion lifecycle bugs (`dsh-session-adapter.ts:162-174, 241-265`). |
| #5 Explorer & Multi-Media | **2** | Reuses DSH's `MarkdownText` (KaTeX math + Shiki code highlighting with copy/wrap) and collapsible `DisclosureRow` reasoning blocks (`src/client/SideChatOverlay.tsx:52-91`), but `DshHistoryReader.extractBlocks()` (`src/host/history.ts:34-51`) strips all non-`text`/`reasoning` blocks (images, plots, files, tool outputs; `README.en.md:89`); file explorer and editors are delegated to DSH. |
| #6 Logical Knowledge Graph | **N/A** | Out of scope (explicitly a non-goal in `docs/design.md:24`; stores flat `parentSessionId -> SideChat` anchor records only in `src/domain/types.ts:10-23`). |
| #7 File Org & Safe GC | **N/A** | Out of scope for workspace file organization/worktree GC (plugin never edits workspace files and blocks all tools on side agents; metadata persistence lifecycle is scored under `A6`). |
| #8 Physics-Specific (`#8a–#8i`) | **N/A** | Out of scope for a generic DSH side-chat plugin (inherits KaTeX rendering incidentally via DSH `MarkdownText`; zero physics-specific capabilities or claims). |
| A1 Frontend UI/UX & Workbench Polish | **3** | Thoughtful native DSH integration (`src/client/index.ts:33-97`) using `--dsw-*` tokens, `prefers-reduced-motion`, container queries, IME-safe `Ctrl/Cmd+Enter` autosize composer (`SideChatComposer.tsx:8-64`), flicker-free `pointerup` Portal into DSH's Quote capsule (`SideChatSelectionAction.tsx:44-134`), cross-node DOM Range source jump (`source-anchor.ts:57-143`), margin badges (`SideChatMarkers.tsx`), and Turn Navigator (`SideChatTurnNavigator.tsx`). Docked to `3` for: single-screen sidebar only (no multi-sidechat split/pop-out), **hardcoded Simplified Chinese runtime UI** everywhere (`SideChatOverlay.tsx`, `bring-back.ts:19`, `validation.ts:63`) despite `locale/en.json`, fragile coupling to undocumented `[data-chat-*]`/`[data-text-interaction-*]` DOM attributes (first-match-only quote jump at `source-anchor.ts:83`), ephemeral React draft wiped on switches (`SideChatOverlay.tsx:145, 161, 247`), stale `SideChatIntent` replay bug (`SideChatOverlay.tsx:169-182`, `intent.ts:10-37`), and stuck `copied` icon state (`SideChatOverlay.tsx:309-310`). |
| A2 Remote Control (`C → A → B`) | **3** | Clean Host–Client separation over authenticated HTTP POST RPC (`/sidechat/*`, `src/host/secured-route.ts:63-115`, `src/client/api.ts:24-47`), CI-verified against headless `dsh --profile web` cookie auth (`.github/workflows/dsh-web-smoke.yml:50-111`). State survives Laptop C disconnects and Host restarts via `state/sidechat.json` + lazy `coordinator.hydrate()` (`src/host/coordinator.ts:147-155`). Workable `C ↔ A` (no Machine B/HPC orchestration; docked from `4` for remote polling chatter: 1.25 s `history` polling in `SideChatOverlay.tsx:201`, 15 s `list` polling in `SideChatMarkers.tsx:40`, and up to 40 parallel preview `history` calls on session open in `catalog.ts:60-62`). |
| A3 Forkability & Rebase Cost | **5** | Textbook modular 4-layer TS architecture (3,619 LOC across 31 files): 100% dependency-free `src/domain/` (490 LOC, own `tsconfig.domain.json`, 28/28 unit tests run in 264ms on bare Node with zero `node_modules`), clean Ports & Adapters isolating `@deepseek-ai/*` runtime calls to 3 host files (`index.ts`, `access.ts`, `dsh-runtime-bridge.ts`), strict TS (`exactOptionalPropertyTypes`, `noUncheckedIndexedAccess`), deterministic `tsdown` build + VM loader verification (`scripts/check-build.mjs`). Effortless to fork or cherry-pick modules. |
| A4 Plugin / Extension Surface | **2** | Crisp internal TypeScript ports (`SideChatRepository`, `SideSessionPort`, `DshRuntimeBridge`, `SideChatAccess`, `HistoryReader`) and clean `/sidechat/*` JSON-RPC protocol (`src/host/rpc.ts:76-103`) make source-level adaptation easy, and it models ideal DSH plugin packaging (`dsh.plugin.json`, `cordis.patch.yml`). At runtime, however, `ctx.sidechat` keeps `adapter`/`router` `private` (`src/host/index.ts:38-41`) and exposes zero public APIs, events, tool-policy hooks, MCP tools, or client UI slots (`dsh.plugin.json:9-12`: `tools: [], skills: []`). |
| A5 License & Packaging | **4** | Clean `MIT` license (`LICENSE:1-21`, `package.json:7`), zero runtime deps (only MIT `peerDependencies`), zero `tldraw`/GPL/AGPL/proprietary traps (`pnpm-lock.yaml` verified), public npm package `@jonge/dsh-sidechat@0.2.0` with manual OIDC Trusted Publishing (`.github/workflows/publish-npm.yml:71-88`), strict build/manifest/web-smoke CI, zero cloud lock-in. Deducts 1 for early solo-maintainer v0.2.0 maturity, narrow DSH pin (`>=0.2.1-rc.2 <0.3.1-0`, `package.json:14`, `dsh.plugin.json:7`), Node `>=24.9.0` floor, and Chinese-only runtime UI. |
| A6 Safety & Data-Loss Invariants | **4** | Reference-grade security & integrity engineering: `auth: 'required'` + `connection.admit` fallback + owner-only check before payload parsing (`secured-route.ts:71, 83-87`, `rpc.ts:70-72`), server-side parent/anchor verification (`access.ts:22-39`), Host-enforced deny-all `tools.guard` on create+resume (`dsh-runtime-bridge.ts:108-114, 151-157`), deterministic `session-sidechat-<id>` zero-orphan crash recovery (`dsh-session-adapter.ts:71-75, 148-174`), idempotency mismatch `CONFLICT` + 3-retry `revision` CAS + atomic `0o600` `wx`-rename writes (`coordinator.ts:56-66`, `service.ts:122-140`, `file-repository.ts:95-109`), KV-cache-preserving fork seed, draft-only merge-back, and error/PII masking (`rpc.ts:104-110`). Docked from `5` for two verified promotion lifecycle bugs (`dsh-session-adapter.ts:162-174, 241-265`, `coordinator.ts:101-107`), single-process-only JSON store with no `delete`/GC or file lock (`file-repository.ts:37-44, 58`), and fresh UUID per client retry (`SideChatOverlay.tsx:266`). |

---

## 4. Source-Code Probe Findings

### Probe 1: Data Model & Graph Schema (`#2, #6`)
- **Flat Versioned Metadata + Zero History Duplication (`src/domain/types.ts:1-39`, `src/domain/file-repository.ts:7-109`, `src/host/index.ts:47`):**
  - Persists only metadata (`StoredDocument { version: 1, notes: SideChat[] }`) in `dshHomePath('state', 'sidechat.json')` as 2-space-indented Git-diffable JSON written atomically via `writeFile(temp, ..., { mode: 0o600, flag: 'wx' })` + `rename(temp, this.path)` (`file-repository.ts:95-109`). Full messages live exclusively in DSH's Session Log under `session-sidechat-<note.id>`.
  - Layout coordinates are completely decoupled from domain records (`types.ts:10-23` stores only `{ messageId, eventSeq?, selectedText? }`; pixel positions are resolved live in `SideChatMarkers.tsx:52-74`).
  - Load-time validation rejects incompatible schema versions, malformed records, and duplicate `(parentSessionId, clientRequestId)` pairs loudly rather than silently discarding state (`file-repository.ts:69-90`).
- **Lineage & Storage Limits:**
  - Strictly 1-to-many `parentSessionId -> SideChat` records (no logical DAG edges, no `parentSideChatId`, no experiment/claim schema — explicitly a non-goal in `docs/design.md:24`).
  - **Single-process & unbounded-growth caveats (`file-repository.ts:37-58, 99-104`, `types.ts:33-39`):** `load()` reads disk only once (`if (this.loaded) return`, L58) with an in-process promise queue (`serial()`, L51-55) and no cross-process `flock`; `SideChatRepository` has no `delete` or compaction method, so `sidechat.json` grows monotonically and rewrites the entire JSON array on every status transition.

### Probe 2: Run Cards & Metric Coupling (`#2, #8a`)
- **Out of Scope (`N/A`):** Zero experiment-run schema, metric parser, or scalar leaderboard anywhere in `src/`. Completely non-hostile to physics run tracking.

### Probe 3: Chat Tree, Prompt Builder & Core Phase 1 Invariants (`#4`) — *Primary Audit Focus*
- **Invariant 1 — Host-Enforced Zero-Tool Side-Chat Sandbox (`src/host/dsh-runtime-bridge.ts:28, 108-114, 151-157`, `src/host/dsh-session-adapter.ts:133-134`):**
  - `SideSessionPort.ensure(note, { readOnly: true })` (`coordinator.ts:21`) asserts `policy.readOnly === true` at runtime (`dsh-session-adapter.ts:134`).
  - Both `OfficialDshRuntimeBridge.create()` (`L108-114`) and `resume()` (`L151-157`) install a scoped Cordis tool guard inside DSH's `setup(agentCtx)` hook:
    ```ts
    agentCtx.tools.guard(exec => String(exec.agent?.id ?? '') === options.sessionId
      ? READ_ONLY_DENIAL : undefined)
    ```
  - This enforces fail-closed execution denial at the Host tool pipeline (including read-only tools and indirect subcalls, `L27, 109-111`) without mutating parent agents, surviving Host restarts via `resume()`.
  - **Physics Gap:** All-or-nothing denial blocks even safe read-only physics inspection tools (`read_file`, grep, HDF5/plot metadata read, SymPy verification); the author explicitly notes at `L110-111` that read tools are withheld pending side-effect/nested-dispatch audit.
- **Invariant 2 — Draft-Only Explicit Merge-Back (`src/client/bring-back.ts:10-36`, `src/client/SideChatOverlay.tsx:288-292, 308-317, 430-441`):**
  - The Host RPC router (`src/host/rpc.ts:76-103`) has **zero** endpoint capable of appending to or mutating `parentSessionId`.
  - Three explicit user-triggered return actions: (a) one-click `"生成侧聊摘要"` sending a concise summary prompt inside the side chat (`SideChatOverlay.tsx:288-292`), (b) clipboard copy (`L308-312`), and (c) `"引用到主对话草稿（不会自动发送）"` calling DSH's `conversation.input.for(binding.ctx).insertQuote(quote)` (`bring-back.ts:15-28`), preserving existing main-composer drafts and never sending.
  - **Minor Fallback Caveat (`bring-back.ts:29-33`):** If `insertQuote` is absent, fallback `target.setDraft(quoted)` overwrites rather than appends to the main draft.
- **Invariant 3 — Zero-Copy Promotion & Two Verified Lifecycle Bugs (`src/host/coordinator.ts:119-131`, `src/host/dsh-session-adapter.ts:162-174, 241-266`, `src/host/dsh-runtime-bridge.ts:169-206`):**
  - Promotion is coalesced via `singleFlight('promote:' + noteId)`, ensures binding/hydration, awaits `handle.whenIdle()` (`dsh-session-adapter.ts:246`), resolves the parent's workspace via a 3-tier fallback (`direct sessionIds -> sessionQuery.traceSession ancestors -> header.cwd`, `dsh-runtime-bridge.ts:181-206`), fails closed if no workspace exists (`L171-175`), and calls `workspace.attachSession(SessionId(sessionId))` + `workspaceRegistry.unarchiveSession(SessionId(sessionId))` (`L177-178`). Same `session-sidechat-<id>` identity, zero history copying.
  - **BUG #1 — Promoted Live Handle Retains Deny-All Tool Guard & Gets Killed on Plugin Dispose (`dsh-session-adapter.ts:241-265`, `dsh-runtime-bridge.ts:108-114, 153-156`):** `promote()` adds `sessionId` to `this.promoted` (`L250`) but **never detaches or disposes the live `SideAgentHandle` in `this.handles`**. Consequently, if the user clicks `"打开正式会话"` (`SideChatOverlay.tsx:236-244`) and continues working in the promoted session before a Host restart, that session's live Agent **still has `agentCtx.tools.guard` denying every tool**! Worse, on plugin unload/reload, `adapter.dispose()` (`dsh-session-adapter.ts:256-265`) cancels and disposes *every* handle in `this.handles`, killing the user's promoted native session!
  - **BUG #2 — Post-Restart `ensure()` Unconditionally Re-Archives Promoted Sessions (`dsh-session-adapter.ts:121, 162-174`, `coordinator.ts:101-107`):** `this.promoted` is an in-memory-only `Set`. After a Host restart, `DshSideSessionAdapter.ensure()` ignores `note.status === 'promoted'` and unconditionally runs `finally { await this.runtime.archive(sessionId) }` (`dsh-session-adapter.ts:171`). Because `coordinator.cancel()` (`coordinator.ts:101-107`) does not reject `status === 'promoted'` and calls `this.hydrate(note) -> ensure(note)`, a post-restart cancel (or failed promote retry) silently re-hides an already-promoted native session!
- **Context Modes, KV-Cache Preservation & Unfinished-Turn Lock (`src/host/dsh-session-adapter.ts:77-104, 179-193`, `src/host/dsh-runtime-bridge.ts:95-140`):**
  - **`fork` mode (KV-cache-friendly):** Locates the anchor message in the parent event log, scans to the first `turn/end` (`forkBoundary`, `dsh-session-adapter.ts:88-104`), cuts `parent.events.slice(0, boundary + 1)`, passes it to DSH's `buildForkSeed(events, SessionSeq(boundary))` (`dsh-runtime-bridge.ts:107`), inherits the parent agent's live `{ provider, model, reasoningEffort }` (`L36-57, 95-103`), and injects **zero** extra prefix/system messages (`tests/dsh-session-adapter.test.ts:82`) — preserving provider KV prompt caches cleanly!
  - **`light` mode (bloat-curbing):** Creates an independent unseeded child session (`seed: undefined`) and injects one `dsh-sidechat` notice containing the title + bounded selection (≤8,000 chars) (`dsh-session-adapter.ts:77-86`, `dsh-runtime-bridge.ts:133-140`).
  - **BUG #3 — Unfinished-Turn Lock Breaks `light` Mode During Active Runs (`dsh-session-adapter.ts:179`):** `ensure()` calls `const boundary = forkBoundary(parent.events, note)` **unconditionally for both `light` and `fork` modes** even though `light` mode discards `boundary`! In physics workflows where a main agent turn streams an intermediate analysis while waiting on a long simulation tool, users cannot open even a `light` side chat until `turn/end` fires (`INVALID_STATE: 'anchor turn has not completed'`).
  - **Depth & History Ceilings:** Strictly 1-level (no recursive side chat inside `SideChatOverlay.tsx`; `docs/design.md:24`). `DshHistoryReader.read()` (`src/host/history.ts:73-97`) cleanly hides inherited fork events (`seq < inheritedEventCount`) and injected notices, but silently drops non-`text`/`reasoning` blocks (`L42`), truncates to the last 50 messages with no pagination (`L95`), and updates via 1.25 s polling (`SideChatOverlay.tsx:201`).

### Probe 4: Agent Protocol & Subagent Lifecycle (`#1, #3`)
- **Host-Bound Runtime Bridge (`src/host/dsh-runtime-bridge.ts:73-159`):** Delegates all LLM execution, streaming, and session persistence to DSH's `ctx.agents`, `ctx.agentDefaultModel`, `ctx.sessionQuery`, and `ctx.workspaceRegistry`. Zero direct ACP, MCP, Claude Code, Codex, or Gemini CLI spawning (`dsh.plugin.json:9-12`).
- **Model-Selection Asymmetry (`dsh-runtime-bridge.ts:94-103`):** `sourceAgent` is looked up only when `options.fork` is truthy (`L95-97`), so `light` side chats ignore the parent conversation's chosen model/reasoning effort and use `ctx.agentDefaultModel.currentSelection()`.
- **Reference-Grade Deterministic Zero-Orphan Binding (`src/host/dsh-session-adapter.ts:71-75, 133-205`, `src/host/coordinator.ts:56-67, 133-144`):** Derives child IDs deterministically (`session-sidechat-${note.id}`) and creates metadata *before* binding (`childSessionId: null`), then checks `runtime.observe(sessionId)` before `runtime.create()`. If the Host crashes between `create()` and `bindSession()`, the next `ensure()` recovers the exact persisted child instead of leaking an orphan session (solving the orphan-session gap noted in DSH's own `commands.ts:321`).
- **Ref-Counted Visibility Settlement (`src/host/dsh-session-adapter.ts:207-233, 280-290`):** Uses per-session serialized queues (`serialize('admit:' + sid)`) and `pending` ref-counts to unarchive during active turns and re-archive only after `handle.whenIdle()` drains, plus clean shutdown cancellation/settlement in `dispose()` (`L256-266`).

### Probe 5: Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **Native Right-Sidebar & Quote-Capsule Integration (`src/client/index.ts:33-97`, `SideChatSelectionAction.tsx:44-134`):**
  - Avoids floating sidebar clutter by registering a single native DSH right-sidebar tab (`sidebarRightTabs.register` + `sidebar.right.pane.tab`).
  - `SideChatSelectionAction` deliberately avoids `selectionchange` (preventing drag flicker), triggers on `pointerup`/`keyup`, waits up to 5 animation frames for DSH's `[data-text-interaction-surface]` capsule, and uses React `createPortal` to attach a `"侧聊"` sibling button inside the native pill without replacing DSH's exclusive Quote seat.
- **Cross-Node Source Anchoring & Turn Navigator (`src/client/source-anchor.ts:17-143`, `SideChatMarkers.tsx:46-129`, `SideChatTurnNavigator.tsx:48-235`):**
  - Explicitly targets `assistant-step` reply rows (excluding `reasoning` groups and `turn-tail` toolbars, `source-anchor.ts:32-37`), matches quotes across inline Markdown spans via `TreeWalker` + whitespace folding (`L57-97`), flashes exact client-rect masks (`L121-133`), respects `prefers-reduced-motion` (`L106`, `styles.ts:353-358`), and renders a scroll-synced container-query Turn Navigator (`SideChatTurnNavigator.tsx:116-235`).
- **Verified UI/UX Weaknesses & Bugs:**
  1. **Zero runtime i18n:** Every button, tooltip, placeholder, status string, error, quote prefix (`'旁敲侧击 · '`, `bring-back.ts:19`), fallback title (`'侧聊'`, `validation.ts:63`, `title.ts:14`), and summary prompt (`SideChatOverlay.tsx:291`) is hardcoded Simplified Chinese; `locale/en.json` only covers plugin-manager metadata.
  2. **Fragile private DOM selectors & duplicate-text ambiguity:** Couples to DSH internal attributes `[data-chat-turn]`, `[data-chat-flow]`, `[data-chat-flow-kind="assistant-step"]`, `[data-text-interaction-source]`, `[data-text-interaction-surface]`, `[data-conversation-scroll]` (`source-anchor.ts:21-43, 110`, `SideChatSelectionAction.tsx:32-48`); `locateQuote()` (`source-anchor.ts:83`) uses `folded.indexOf(expected)` so repeated formulas/terms always jump to the first match; `SideChatMarkers.tsx:88` observes only the first `[data-chat-flow]` in `document`.
  3. **BUG #4 — Stale `SideChatIntent` Replay on Session Switch (`SideChatOverlay.tsx:169-182`, `src/client/intent.ts:10-37`):** `SideChatIntentStore` never clears `this.current`, so navigating from Session A -> Session B -> back to Session A re-fires the `[request, sessionId, catalog]` effect (`request.sessionId === sessionId`), unexpectedly hijacking the sidebar back to an old `create`/`thread` intent and wiping state.
  4. **Ephemeral drafts & stuck copy icon:** Composer `draft` is volatile React state cleared on session/note switch (`SideChatOverlay.tsx:145, 161, 247`); `copied` state (`L309-310`) has no timeout reset.
  5. **Text/Reasoning-Only Media (`src/host/history.ts:34-51`, `SideChatOverlay.tsx:52-114`):** Renders Markdown + KaTeX + Shiki code via DSH `MarkdownText` and strips `<signature>...</signature>` reasoning tags (`L61-65`), but silently drops images, plots, attachments, and tool messages.

### Probe 6: Remote Control & HPC Execution (`#2, #8i, A2`)
- **Headless Web `C ↔ A` Compatibility (`src/host/secured-route.ts:63-115`, `.github/workflows/dsh-web-smoke.yml:50-111`):**
  - Runs cleanly in `dsh --profile web` headless deployments: CI boots a real DSH Web server, performs the 303 browser-token cookie handshake, verifies unauthenticated `POST /sidechat/list` returns `401/403/405`, and verifies authenticated requests return wire-compatible `server-response` envelopes (`dsh-web-smoke.yml:79-110`).
  - Survives Laptop C disconnects and Host restarts cleanly via persisted `state/sidechat.json` + lazy `coordinator.hydrate()` (`coordinator.ts:147-155`).
  - **WAN/Remote Polling Tax:** Open threads poll `POST /sidechat/history` every 1,250 ms (`SideChatOverlay.tsx:201`), `SideChatMarkers.tsx:40` polls `list` every 15 s, and `SideChatCatalog.refresh()` (`catalog.ts:60-62`) fires up to 40 parallel `history` requests on first load per session to build previews.
  - **Machine B / HPC (`#8i`):** Out of scope (zero SSH/Slurm orchestration).

### Probe 7: Workspace Hygiene, Hooks & Safe Deletion (`#7, A6`)
- **Defense-in-Depth Auth & Sanitization (`src/host/secured-route.ts:5-115`, `src/host/rpc.ts:69-111`, `src/host/access.ts:18-40`):**
  - Registers `auth: 'required'` prefix route (`/sidechat`), re-admits via `scope.connection.admit({ headers: req.headers })` when DSH's web carrier omits `peer` (`index.ts:61-66`, `secured-route.ts:83-87`), enforces `peer.principal.kind === 'owner'` *before* parsing payload (`rpc.ts:70-72`), whitelists lowercase-hyphenated method names + envelope method equality (`secured-route.ts:76, 95`), enforces a 96 KB body limit (`L5, 32`) + `no-store`/`nosniff` headers (`L18-22`), validates parent/anchor existence directly against DSH's event log (`access.ts:22-39`), and sanitizes all unexpected exceptions behind `'SideChat Host operation failed'` (`rpc.ts:104-110`) with zero content/token logging.
  - Note: `envelope()` (`secured-route.ts:50`) checks `typeof record.payload === 'object'` which admits `null`, though `router.handle()` immediately rejects non-object/null payloads cleanly at `rpc.ts:35`.
- **Idempotency & Concurrency:**
  - Server enforces `(parentSessionId, clientRequestId)` deduplication and rejects key reuse with mismatched content (`CONFLICT`, `coordinator.ts:58-66`), plus 3-retry `revision` CAS (`service.ts:122-140`).
  - **Client Idempotency Gap (`SideChatOverlay.tsx:266`):** `create()` calls `crypto.randomUUID()` inline inside the click handler rather than persisting a per-draft `clientRequestId`, so retrying after a transient network timeout bypasses server-side idempotency and can create a duplicate side chat.
- **Safety Summary:** Zero workspace mutation risk (deny-all Host tool guard), zero parent-session mutation risk, zero orphan child sessions on crash — docked only for the two promotion lifecycle bugs (Probe 3), single-process-only JSON metadata store without compaction/delete, and client retry UUID regeneration.

### Probe 8: License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **License & Dependency Hygiene (`LICENSE:1-21`, `package.json:7, 63-116`, `pnpm-lock.yaml`):** 100% clean **MIT** with zero runtime dependencies and zero `tldraw`/GPL/AGPL/watermark traps. Manual OIDC Trusted Publishing workflow (`.github/workflows/publish-npm.yml`) + `check-manifest.mjs` + `check-build.mjs` VM verification.
- **Extension Seam:** Clean internal Ports & Adapters (`src/domain/`, `src/host/coordinator.ts`, `src/host/dsh-session-adapter.ts`) decoupled cleanly enough that **28/28 tests pass in 264ms on bare Node without `pnpm install`**, but `ctx.sidechat` exposes zero runtime plugin hooks (`src/host/index.ts:38-41`, `dsh.plugin.json:9-12`).
- **Effort Estimate:** **`S`** to lift and adapt its MIT patterns/modules into a physics-grade recursive Side-Chat Tree DSH plugin.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Extending Unmodified (`dsh plugin add @jonge/dsh-sidechat`) — Blocked for Full Physics Goals:**
  - Works out of the box on DSH `0.2.1-rc.2 .. 0.3.0-rc.3` (already needs engine-range bump for DSH `0.3.0-rc.4+`, `package.json:14`, `dsh.plugin.json:7`), and exposes **zero** runtime plugin hooks (`ctx.sidechat` has private `adapter`/`router`, `dsh.plugin.json:9-12` contributes no tools/skills).
  - Blocked without source edits: arbitrary-depth recursive side chats, read-only workspace/physics tool tier, fixing the two promoted-session bugs, unlocking `light` mode on in-progress turns, non-Chinese UI localization, rich plot/image history rendering, and push/SSE history updates.
- **If Forking (Viable & Low-Risk — Effort: `S`):**
  - Because `dsh-sidechat` is only 3,619 LOC with strict layer boundaries, a surgical fork (or clean-room DSH plugin derived from its MIT code) touches well-localized files:
    1. **Fix promoted-session bugs & unlock `light` mode on active turns:** `src/host/dsh-session-adapter.ts:162-179, 241-266` and `src/host/coordinator.ts:101-107` (check `note.status === 'promoted'` before archiving in `ensure()` and before cancelling in `cancel()`; dispose/release the read-only `SideAgentHandle` from `this.handles` during `promote()` so the promoted native session regains full tools and survives plugin unload; skip `forkBoundary` when `note.mode === 'light'`).
    2. **Add arbitrary-depth recursion & 3-policy tool tiers:** Extend `SideChat` in `src/domain/types.ts:10-23` with `parentSideChatId?: string`, `rootSessionId`, and `toolPolicy: 'none' | 'read-only' | 'worktree'`; replace hardcoded `READ_ONLY_DENIAL` in `src/host/dsh-runtime-bridge.ts:108-114, 153-156` with policy-driven allowlists/sandbox overrides; add child-tree navigation + message actions inside `src/client/SideChatOverlay.tsx:430-441`.
    3. **Replace polling & single-process JSON:** Swap `FileSideChatRepository` (`src/domain/file-repository.ts`) for DSH's `packages/storage/storage-json` or `storage-sqlite` (adding `delete`/GC), replace 1.25 s polling (`SideChatOverlay.tsx:201`) with DSH `sessionQuery` push subscriptions, pass through image/plot blocks in `src/host/history.ts:34-51`, persist per-draft `clientRequestId` (`SideChatOverlay.tsx:266`), clear consumed intents in `src/client/intent.ts`, and wire i18n across `src/client/*.tsx`.
  - **Upstream Rebase Risk:** Low — small single-maintainer v0.2.0 plugin; once adapted for our physics DSH profile, maintaining it as our own MIT DSH plugin avoids upstream churn altogether.
- **Best Modules / Patterns to Borrow (MIT — Recommended Path, Effort: `S`):**
  1. **Host-enforced fail-closed `tools.guard` on both `create()` & `resume()`** (`src/host/dsh-runtime-bridge.ts:108-114, 151-157`) — replace prompt-only side-chat isolation with real Host tool enforcement (extended to a 3-tier policy for physics).
  2. **Deterministic zero-orphan session binding + 2-phase CAS domain state machine** (`src/domain/service.ts:22-141`, `src/host/coordinator.ts:51-169`, `src/host/dsh-session-adapter.ts:71-75, 133-205`) — eliminates orphan child sessions on crash/retry.
  3. **KV-cache-preserving `forkBoundary` (`turn/end` cut + `buildForkSeed` with zero injected prefix)** (`src/host/dsh-session-adapter.ts:88-104, 183-192`, `src/host/dsh-runtime-bridge.ts:104-131`) — ideal blueprint for cache-friendly branching.
  4. **Zero-copy promotion with 3-tier parent-workspace lineage lookup** (`src/host/dsh-runtime-bridge.ts:169-206`, paired with detaching the read-only handle!).
  5. **Defense-in-depth authenticated DSH web RPC edge & server-side anchor verification** (`src/host/secured-route.ts:63-115`, `src/host/rpc.ts:69-111`, `src/host/access.ts:18-40`).
  6. **Draft-only `insertQuote` explicit merge-back & flicker-free Quote-capsule Portal + cross-node DOM Range source jump** (`src/client/bring-back.ts:10-36`, `src/client/SideChatSelectionAction.tsx:44-134`, `src/client/source-anchor.ts:57-143`, `src/client/SideChatTurnNavigator.tsx:48-235`).
  7. **DSH Host+Client packaging & VM build-verification harness** (`tsdown.config.ts`, `cordis.patch.yml`, `scripts/check-build.mjs`, `.github/workflows/dsh-web-smoke.yml`) — ready-made template for every physics DSH plugin we build!
