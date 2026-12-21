# Audit Report: `chenxiachan/thoughtdag`

- **URL:** https://github.com/chenxiachan/thoughtdag
- **Audited Commit:** `a3e1801` (`2026-12-08`)
- **Verified License:** `MIT` (`LICENSE`, `cli/LICENSE`, `dsh/LICENSE`, `package.json:119`; key UI/core dependencies verified permissive — `@xyflow/react` MIT, `katex` MIT, `pdfjs-dist` Apache-2.0, `mermaid` MIT, `mammoth` BSD-2-Clause, `ai`/`@ai-sdk/*` Apache-2.0, `electron` MIT; no `tldraw` or commercial watermark traps)
- **Track:** `Tier-1` — `Track D: Recursive Side-Chat Trees & Spatial Canvas Chats`
- **Primary Stack:** TypeScript / React 19 / Vite 7 / `@xyflow/react` 12 / Zustand 5 + `idb-keyval` (IndexedDB) / Express 5 (`server.mjs`) / Vercel AI SDK 7 + `@ai-sdk/mcp` / Electron 43 (`desktop/`) / Node ESM CLI & MCP server (`cli/`) / Cordis plugin (`dsh/`) / Cloudflare Worker (`worker.js`)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `M` (to lift core DAG context engine, bundle compiler, diagnostics, and agent runners into a physics harness; `S` to compose `thoughtdag mcp` directly; `XL` if attempting to fork into a headless remote physics backbone)

---

## 1. Executive Verdict

ThoughtDAG is far more than a spatial canvas wrapper: its codebase implements a reference-grade **editable context-DAG engine** with deterministic 3-layer prompt compilation (`materials → references → mainline`), edge disconnection without node deletion, cycle-guarded solid↔dashed reference toggling, content-hashed staleness detection, copy-tree distillation, KaTeX math + anchored PDF/`.ipynb` reading, bidirectional local agent runners (`claude-code`, `codex`, `pi`, plus DeepSeek Harness), and a cross-session file-provenance "why layer" CLI/MCP server. Its primary architectural strengths for physics research are explicit context surgery, prompt-cache-conscious message placement, anti-hallucination framing of agent tool logs and Jupyter outputs, and clean MIT-licensed pure-TypeScript/Node modules. However, it hits three hard walls as a physics auto-research backbone: (1) canonical graph state lives exclusively in browser **IndexedDB** (`src/lib/persistence.ts`) with client-driven SSE orchestration and no server-side DB, auth, or disconnect replay; (2) there is no structured simulation/parameter-sweep run tracker, regime/numerical-health dashboard, workspace file/code/HDF5 explorer, or Git worktree isolation; and (3) there is zero HPC/SSH/Slurm execution support (local agent runners even kill silent jobs after 10 minutes via `TD_AGENT_IDLE_MS`). **Takeaway:** Do **not** fork ThoughtDAG as the full harness backbone (`XL` rewrite of persistence, remote sync, and HPC execution). Instead, **borrow its pure-TS DAG/context/condense/diagnostics/notebook modules and framework-free `runtime/agents/*.cjs` wrappers** (`M`), and optionally **compose `thoughtdag mcp` directly** (`S`) for cross-agent file provenance.

---

## 2. Verified Architecture & Code Map

```text
chenxiachan/thoughtdag/
├── src/
│   ├── types.ts                         # Node/edge/attachment/approval/recall/ladder/event schemas (L1-486)
│   ├── App.tsx                          # React Flow canvas, keybindings, modals, 2,228-line UI shell
│   ├── store/
│   │   ├── index.ts                     # Zustand store + IndexedDB persist + 400ms debounced staleness watcher
│   │   ├── context-builder.ts           # Single-source prompt compiler, staleness fingerprints, tool-record framing
│   │   ├── streaming.ts                 # Generation pipeline, memory/recall insertion, paradigm/autoRerun cascades
│   │   └── slices/{nodes,llm,history,attachments,highlights,roles,evaluator,events}.ts
│   ├── lib/
│   │   ├── graph.ts                     # walkUpAncestors, partitionContext, selectionSinks, arrow DAG nav
│   │   ├── context-bundle.ts            # Deterministic Context Bundle v0 compiler + SHA-256 semantic snapshot
│   │   ├── condense.ts                  # Non-destructive copy-tree distillation preserving landmarks & highlights
│   │   ├── diagnostics.ts               # Tier-1 fixable & Tier-2 advisory DAG topology linter
│   │   ├── experiment-loop.ts           # Outbound clipboard context bundle + [ThoughtDAG anchor] round-trip
│   │   ├── notebook.ts                  # nbformat 4 parser + anti-hallucination saved-output framing
│   │   ├── persistence.ts               # Debounced IndexedDB object storage (1s debounce, pagehide flush)
│   │   ├── attachment-vault.ts          # Offloads bulky PDFs/.ipynb to separate IDB keys + boot GC
│   │   ├── local-backup.ts              # Chromium File System Access API or host-written <name>.thoughtdag.json
│   │   ├── agents/{agent-runtime,http-bridge,waiting}.ts  # Frontend routing (continue/fork/fresh) & HTTP/SSE shim
│   │   ├── atlas/{discover,canonical,live-mirror,subagents,dsh-bridge}.ts  # Live session mirror + subagent adoption
│   │   └── adapters/{claude-code-session,codex-session,dsh-session,pi-session,shared}.ts
│   └── components/
│       ├── Markdown.tsx                 # react-markdown + remark-math + rehype-sanitize + rehype-katex + mermaid
│       ├── ThoughtEdgeView.tsx          # Collision-avoiding arc, merge-order badges, solid↔dashed & X delete chips
│       ├── MaterialReader.tsx           # Left-dockable PDF/HTML/image/notebook reader with page-rect anchors
│       ├── NotebookView.tsx             # Safe non-executing Jupyter renderer
│       ├── CanvasChat.tsx               # Graph-aware overlay chat citing [[nodes]] + drop-to-canvas
│       └── focus-panel/{index,FollowUpInput,ContextChainSection,ContextOrderSection,HeaderActions,AgentSessionLine}.tsx
├── server.mjs                           # 1,469-line Express 5 proxy: Vercel AI SDK, MCP client, search, PDF, SSRF guard
├── runtime/                             # Pure Node (.cjs) shared by Electron, server.mjs, and DSH plugin
│   ├── agents/{claude,codex,pi,http,ops,fs-diff,where}.cjs & pi-guard.mjs
│   ├── backup-write.cjs                 # Path-traversal-safe host backup writer
│   ├── sessions-fs.cjs                  # Read-only whitelisted session file server (/api/roots/*)
│   └── zstd-frames.cjs                  # Multi-frame zstd decoder for DeepSeek Harness logs
├── desktop/{main,preload}.js            # Single-window Electron 43 shell, IPC bridges, terminal launcher, auto-updater
├── cli/src/{main,lib}.ts                # `thoughtdag` CLI + 4-tool read-only stdio MCP server (`why_check`/`why_file`/`find`/`recall_turn`)
├── dsh/lib/index.js                     # Cordis plugin embedding ThoughtDAG SPA + session fork/inject/followup inside DSH
├── protocol/context-bundle/v0/          # JSON Schema + golden determinism fixtures + Claude Code/Codex slash skills
└── worker.js & functions/api/[[path]].js # Stateless Cloudflare Worker deployment (no local agent spawning)
```

| Subsystem | Exact Code Entry Points |
|---|---|
| **Backend & LLM Proxy** | `server.mjs:50-226` (Vercel AI SDK registry + vision reroute), `server.mjs:466-507, 625-639` (MCP client), `server.mjs:511-623` (arXiv/Semantic Scholar/web search), `server.mjs:1175-1425` (SSE stream + 5-step tool cap + synthesis fallback) |
| **Storage & Persistence** | `src/lib/persistence.ts:18-82` (IndexedDB object store), `src/lib/attachment-vault.ts:19-90` (PDF/`.ipynb` vault + `gcVault`), `src/lib/local-backup.ts:63-121` (`.thoughtdag.json`), `desktop/main.js:500-523` (`~/.thoughtdag/canvases/`) |
| **DAG & Context Engine** | `src/lib/graph.ts:9-147` (`walkUpAncestors`, `partitionContext`, `selectionSinks`), `src/store/context-builder.ts:80-478` (`buildContext`, `upstreamFingerprint`, `upstreamParts`, `RECORD_HEADER`), `src/lib/context-bundle.ts:90-258` |
| **Agent Runtimes & Atlas** | `runtime/agents/claude.cjs:112-345`, `runtime/agents/codex.cjs:46-428`, `runtime/agents/pi.cjs:169-344`, `runtime/agents/fs-diff.cjs:13-41`, `src/lib/agents/agent-runtime.ts:178-651`, `src/lib/atlas/subagents.ts:30-64`, `src/lib/atlas/live-mirror.ts:43-200` |
| **UI & Windowing** | `src/App.tsx:104-213, 785-828`, `src/components/focus-panel/index.tsx:32-224`, `src/lib/reader-dock.ts:16-71`, `src/components/MaterialReader.tsx:82-300`, `desktop/main.js:141-187, 889-939` |
| **Remote / Edge Serving** | `server.mjs:653-694, 1450-1469` (loopback default, `HOST=0.0.0.0` opt-in, `SERVE_DIST`), `runtime/agents/http.cjs:18-93` (HTTP+SSE agent bridge), `worker.js:7-21` (Cloudflare Worker) |
| **Plugin / Protocol Hooks** | `cli/src/main.ts:42-153` & `cli/src/lib.ts:1527-1556` (MCP server + setup), `dsh/lib/index.js:78-160` (Cordis embedding), `protocol/context-bundle/v0/README.md`, `desktop/main.js:748-796` (Claude/Codex skill installer) |

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score | Code-Cited Justification |
|---|---|---|
| **#1 Multi-Model & Agent Agnostic** | **4** | Vercel AI SDK v7 supports OpenAI, Anthropic, Google, DeepSeek, Zhipu, Qwen, Moonshot, OpenRouter, Ollama + stateless runtime OpenAI-compat endpoints (`server.mjs:50-185, 1009-1046`); per-node pinned models inherit down branches (`src/store/slices/llm.ts:32`); native bidirectional runners for Claude Code, Codex, Pi (`runtime/agents/{claude,codex,pi}.cjs`) and DSH (`dsh/lib/index.js`), plus MCP client/server. Missing OpenCode/Gemini CLI/ACP adapters (`src/lib/agents/agent-runtime.ts:33`). |
| **#2 Experiment / Simulation Tracker** | **2** | Has CLI experiment-branch anchoring (`src/lib/experiment-loop.ts:21-96`), declarative `human`/`prompt`/`review` paradigm DAGs with fan-in gates (`src/lib/paradigm.ts:82-187`, `src/store/streaming.ts:632-658`), and per-turn `fs-diff.cjs` snapshots. However, zero simulation run cards, parameter-sweep tables, regime coverage, numerical convergence/health checks, or HPC job tracking. |
| **#3 Subagents & Hierarchy Tracker** | **3** | Adopts Claude Code `<session>/subagents/agent-*.jsonl`, Codex child rollouts (`parent_thread_id`), and Pi inline subagent results into canvas branch nodes (`src/lib/atlas/subagents.ts:30-64`, `src/lib/adapters/shared.ts:151-204`); live `agentTrace`, parallel `pendingApprovals` forms, and isolated fan-out pools (`src/store/streaming.ts:463-527`, `src/store/slices/llm.ts:184-285`). No live subagent spawning/steering, no Git worktree isolation/collision guards, and `proc.kill()` lacks PGID tree teardown (`runtime/agents/claude.cjs:185, 325`). |
| **#4 Recursive Side-Chat Tree & Context** | **5** | Reference-grade editable DAG: 3-layer `partitionContext` (`src/lib/graph.ts:80-124`), explicit merge order decoupled from coordinates (`ContextOrderSection.tsx:11-72`), disconnect-without-delete (`nodes.ts:57-65`, `ThoughtEdgeView.tsx:132-138`), solid↔dashed cycle-guarded toggling (`nodes.ts:296-338`), archive-in-place (`context-builder.ts:446-448`), selection branching, copy-tree distillation (`condense.ts:201-291`), staleness hashes (`context-builder.ts:176-225`), and cache-friendly late insertion of volatile memory/recall (`streaming.ts:279-314`). Minor gaps: 90-char truncated pre-send preview omitting staged inputs (`FollowUpInput.tsx:74-90`) and no Anthropic `cacheControl` headers. |
| **#5 Explorer & Scientific Media** | **3** | Strong KaTeX math (`Markdown.tsx:19-53`, `ThoughtNode.tsx:6`), strict Mermaid diagrams (`Markdown.tsx:101-158`), anchored PDF reader (`MaterialReader.tsx:237-300`), safe non-executing `.ipynb` viewer (`NotebookView.tsx:17-78`), local image/Finder path tracing (`desktop/main.js:469-498`). No workspace file-tree explorer, no code/LaTeX/Lean editor (`.tex`/`.lean` omitted from `TEXT_EXTENSIONS` at `src/lib/attachments.ts:23`), and no HDF5/NPZ/Parquet/interactive plot viewers. |
| **#6 Knowledge Graph & Provenance** | **4** | Typed DAG nodes/edges with content-vs-layout hash separation (`context-bundle.ts:117-154`), cross-agent "why layer" indexing files/URLs/arXiv IDs across Claude Code/Codex/Pi/DSH/canvases (`cli/src/lib.ts:1-45, 1527-1556`), topic dossiers (`MemoryPage.tsx`), and epistemic move tags (`insight`/`ruleout`/`decision`/`pivot`/`open`, `streaming.ts:59-89`). Held back from 5 by opaque IndexedDB primary store (`persistence.ts`) and minified single-line JSON backups with inlined base64 (`local-backup.ts:68-91`) that resist Git diffing. |
| **#7 Workspace Hygiene & Safe GC** | **3** | Per-canvas isolated workspaces (`runtime/agents/ops.cjs:13-22`), IndexedDB attachment vault with boot-time reference-aware GC preserving undo safety (`attachment-vault.ts:16-90`, `App.tsx:143-147`), topology hygiene linter (`diagnostics.ts:54-234`), `archived` soft-prune, and outbound secret scanner (`sensitive-scan.ts:13-68`). Lacks disk artifact GC/cleanup for agent-created files, gitignored-binary checks, and soft-trash for workspace directories. |
| **#8 Physics-Specific Capabilities** | **2** | Excellent KaTeX math (`Markdown.tsx:24-32`), built-in keyless arXiv + Semantic Scholar tools with inline `[n]` citations (`server.mjs:511-546, 597-623`), `arxiv:<id>` provenance lookup (`cli/src/lib.ts:1528`), anchored paper PDFs, and `.ipynb` output framing (`notebook.ts:6-10`). Zero numerical-physics verification (convergence/truncation/regime checks), CAS/SymPy/Lean, HDF5/NPZ inspection, or Slurm/HPC tooling. |
| **A1 Workbench UI/UX & Reliability** | **4** | Polished 3-zone docking (left `MaterialReader`, center React Flow canvas with semantic zoom ladders & arrow nav, right resizable `FocusPanel`; `reader-dock.ts:16-71`), persisted per-node drafts (`FollowUpInput.tsx:40-45`), IME-safe submit, scroll memory, 100ms stream throttling (`streaming.ts:359-389`), O(1) shallow 50-step Undo/Redo (`history.ts:9-259`), and Electron close-to-tray (`desktop/main.js:46-61`). Single-window only (`desktop/main.js:44, 889`); no multi-window pop-outs or arbitrary split IDE panes. |
| **A2 Remote Control & HPC Execution** | **1** | `server.mjs` supports `HOST=0.0.0.0` + `SERVE_DIST` + HTTP/SSE agent bridge (`runtime/agents/http.cjs`), and `worker.js` deploys stateless web mode. Fails Machine A→B→C headless operation: graph state sits in client browser IndexedDB (`persistence.ts`), SSE clients drop on disconnect with no event replay (`http.cjs:62`), zero auth protects `/api/agents/run` in LAN mode (`server.mjs:665-670`), and zero SSH/Slurm dispatch exists (10-min idle watchdog kills quiet runs in `claude.cjs:147, 182`). |
| **A3 Forkability & Modularity** | **4** | Pure-TS core libraries (`src/lib/{graph,context-bundle,condense,diagnostics,notebook}.ts`), Zustand slices (`src/store/slices/`), and framework-free `runtime/*.cjs` modules are cleanly decoupled and backed by `npm run test:all` (`package.json:12-42`). Rebase friction is high for full UI/server forks due to large monolithic files (`src/App.tsx` 2,228 LOC, `MaterialReader.tsx` 1,554 LOC, `server.mjs` 1,469 LOC, `dsh/lib/index.js` 1,775 LOC) and active upstream churn. |
| **A4 Extension Surface** | **4** | Dual MCP client (`server.mjs:466-507`) & MCP server (`cli/src/main.ts:42-75`), clean 8-event agent runtime contract (`runtime/agents/README.md`), deterministic Context Bundle v0 JSON Schema (`protocol/context-bundle/v0/schema.json`), `thoughtdag://` deep links, Cordis embedding blueprint (`dsh/lib/index.js`), and importable `.paradigm.json` DAGs. Missing a frontend UI/node-renderer plugin API (`App.tsx:104-110`) and an external graph-mutation REST/IPC API. |
| **A5 License & Packaging** | **5** | Clean MIT license across root, `cli/`, and `dsh/`; all core UI/SDK dependencies are permissive (zero commercial watermarks or AGPL/SSPL traps); ships 5 clean build targets (web SPA + Express, signed/notarized Electron macOS/Win/Linux builds, npm CLI+MCP package + Dockerfile, DSH plugin, Cloudflare Worker). |
| **A6 Safety & Invariants** | **4** | Strong defense-in-depth: loopback-only default + DNS-rebinding Host guard + SSRF IPv4/IPv6/redirect checking (`server.mjs:659-670, 832-874`), `execFileSync` no-shell PDF rendering (`server.mjs:741`), `rehype-sanitize` + strict Mermaid + non-executing notebooks (`Markdown.tsx:40-53, 114`), read-only traversal-fenced session roots (`desktop/main.js:215-221`), non-executing `local:open` Finder reveal (`desktop/main.js:475-487`), fail-closed agent approvals + Pi boundary guard (`pi-guard.mjs`), and export secret scanning (`sensitive-scan.ts`). Gaps: unconfirmed cascading `deleteNode`, no PGID child kill, unauthenticated LAN agent endpoint, unapproved MCP execution, and regex-based Pi bash path check. |

---

## 4. Source-Code Probe Findings

### Phase 1 Specific Architectural Questions (Direct Code Audit)
1. **DAG Context Traversal (`src/lib/graph.ts:9-124`, `src/store/context-builder.ts:276-478`):**
   - `walkUpAncestors` (`graph.ts:9-44`) performs a visited-guarded post-order DFS over incoming edges, sorting multi-parent merge inputs by explicit `edge.data.contextOrder` (falling back to creation order — explicitly decoupled from spatial drag positions so moving cards never alters prompts).
   - `partitionContext` (`graph.ts:80-124`) compiles a strict, order-independent 3-layer prompt: **L1a `materials`** (content nodes `note`/`file`/`link`), **L1b `references`** (dashed `isCrossLink` edges pointing to the node or any structural ancestor, deduped against mainline, supporting `'quote'` depth [source Q/A + 1-line upstream question trail] or `'full'` depth [whole structural chain behind source], capped at 1 level of indirection so references never transitively pull their own references), and **L2 `mainline`** (solid structural ancestors in topological order, node itself last).
   - Multi-select exploration applies transitive reduction via `selectionSinks` (`graph.ts:144-147`, `llm.ts:297-300`) so only maximal antichain sinks receive wires; `archived` nodes pass traversal through so ancestry survives while contributing zero tokens (`context-builder.ts:446-448`).
2. **Disconnecting Edges Without Deleting Nodes (`src/store/slices/nodes.ts:57-65, 296-338`, `src/components/ThoughtEdgeView.tsx:110-142`, `src/App.tsx:818-822`):**
   - Fully supported and undoable: `deleteEdges(edgeIds)` (`nodes.ts:57-65`) filters out only the specified edges (`state.edges.filter((e) => !remove.has(e.id))`), leaving both endpoint nodes intact and triggering the debounced staleness recalculation (`store/index.ts:89-94`). Users click any edge to reveal a midpoint `X` button (`ThoughtEdgeView.tsx:132-138`) or press `Delete`/`Backspace` (`App.tsx:818-822`).
   - Users can also convert solid↔dashed edges in one click via `setEdgeStructural(edgeId, boolean)` (`nodes.ts:296-338`), which blocks cycles before promoting dashed→solid (`nodes.ts:300-310`), and toggle dashed reference depth (`setCrossLinkDepth`, `nodes.ts:340-354`).
   - *Sharp edge found:* Unlike `batchDelete` (`nodes.ts:490-506`, which detaches selected nodes only and prompts a confirmation dialog in `App.tsx:809-816`), single-node `deleteNode` (`nodes.ts:39-55`) cascade-deletes all structural descendants (`getDescendantIds`) without confirmation (recoverable via in-session Undo).
3. **Exact Pre-Send Prompt Preview (`src/components/focus-panel/FollowUpInput.tsx:74-90, 123-159`, `src/store/slices/llm.ts:129-175`, `src/store/streaming.ts:277-314`):**
   - **Code-verified gap (preview is *approximate*, not exact verbatim):** `FollowUpInput.tsx:75` invokes the same `buildContext(...)` function and displays layer token weights (`materials` / `references` / `chain`), an amber warning when background outweighs conversation, and a per-message list. **However:**
     1. Every message is truncated to 90 characters (`m.content.replace(/\s+/g, ' ').slice(0, 90) + '…'` at `FollowUpInput.tsx:78, 142`) with no full-text inspection toggle.
     2. `FollowUpInput.tsx:75` passes `branchContext = undefined` and `excludedAttachmentIds = undefined`, so the preview **omits** staged `branchContext`, unchecked `continueInheritAttachments`, `pendingAttachments`, `@mentions` (which wire dashed references on submit at `llm.ts:98-120`), `server.mjs:306-312` `baseDirective()`, ambient `memBlock` (`streaming.ts:278-289`), and `recallContextBlock` (`streaming.ts:296-314`).
   - True byte-exact serialization exists in `compileContextBundle` (`src/lib/context-bundle.ts:173-258`) and `renderHandoffMarkdown` (`src/lib/experiment-loop.ts:41-65`), plus a SHA-256 `commit` event logged at dispatch time (`streaming.ts:398-406`), but those are not wired into the interactive follow-up preview popover.
4. **KaTeX Rendering (`src/components/Markdown.tsx:4-53, 233-246`, `src/components/ThoughtNode.tsx:6`, `src/index.css:598`):**
   - Production-solid: uses `remark-math` + `rehype-katex` with `katex/dist/katex.min.css` imported globally (`ThoughtNode.tsx:6`).
   - `normalizeMath` (`Markdown.tsx:24-32`) splits on fenced/inline code blocks first, then converts LLM-emitted `\(...\)` and `\[...\]` into `$ ... $` and `$$ ... $$` outside code.
   - Sanitization order (`REHYPE_PLUGINS = [rehypeRaw, [rehypeSanitize, SANITIZE_SCHEMA], rehypeHighlight, rehypeKatex]`, `Markdown.tsx:53`) strips unsafe raw HTML (`script`/`iframe`/`style`) *before* KaTeX runs while whitelisting `math-inline`/`math-display` classes (`Markdown.tsx:48`), preventing both XSS and broken math DOM.
5. **MCP Integration (`server.mjs:466-507, 625-639, 919-926`, `src/lib/use-mcp.ts`, `cli/src/main.ts:42-75`, `cli/src/lib.ts:1527-1556`):**
   - **As MCP Client:** `server.mjs:475-500` reads Claude-Desktop-style `mcp.config.json` (both `stdio` via `Experimental_StdioMCPTransport` and remote `http`/`sse`), connects once at startup (10s timeout), prefixes tools `${server}_${tname}`, and injects them into Vercel AI SDK `streamText` (`server.mjs:625-639`). **Limitations found:** no hot-reload (requires server restart), single global `mcpEnabled` boolean (no per-server/per-tool picker), no human-in-the-loop approval for MCP calls, and `prepareStep` (`server.mjs:1255-1263`) disables *all* tools (including MCP) after 3 steps (`stepNumber >= 3`) to force synthesis.
   - **As MCP Server:** `thoughtdag mcp` (`cli/src/main.ts:42-75`, `cli/server.json`) serves a clean, zero-dependency JSON-RPC 2.0 stdio MCP server exposing 4 read-only provenance tools (`why_check`, `why_file`, `find`, `recall_turn`), with `thoughtdag setup mcp` auto-registering into `.mcp.json` (Claude Code) and `~/.codex/config.toml` (Codex) (`cli/src/main.ts:101-122`).

### Additional Source-Code Probes
- **Data Model, Staleness & Storage (`src/types.ts`, `src/lib/persistence.ts`, `src/lib/local-backup.ts`, `src/lib/attachment-vault.ts`):**
  - Graph data is flexible multi-parent DAG (`ThoughtNode[]` + `ThoughtEdge[]`), NOT locked to single `parent_id` or Git branches. `semanticSnapshot` (`context-bundle.ts:117-154`) and `upstreamFingerprint` (`context-builder.ts:176-198`) cleanly exclude layout coordinates and visual collapse state from hashes.
  - Primary storage is browser IndexedDB via object-reference debouncing (`persistence.ts:18-72`, 1s debounce, flushed on `pagehide`/`visibilitychange`), with bulky PDF/`.ipynb` payloads vaulted into separate `att-content:<id>` IDB keys (`attachment-vault.ts:19-34`) and swept at boot (`gcVault`, `App.tsx:143-147`). However, `.thoughtdag.json` backups are minified single-line JSON with re-inlined base64 payloads (`local-backup.ts:68-91`) — unsuitable for clean Git diffs.
- **Prompt Caching, Tool-Record Framing & Distillation (`src/store/streaming.ts`, `src/store/context-builder.ts`, `src/lib/condense.ts`):**
  - Volatile `memBlock` and `recallContextBlock` are explicitly inserted *after* the last assistant message (`streaming.ts:279-314`) to preserve byte-identical provider prompt-cache prefixes across turns/forks; `baseDirective()` (`server.mjs:306-312`) injects day-only `YYYY-MM-DD` (no per-request timestamp or session ID). Still, no explicit Anthropic `cache_control: ephemeral` markers exist anywhere in `server.mjs`.
  - Clever anti-hallucination framing: imported agent tool logs (`RECORD_HEADER` vs `AGENT_RECORD_HEADER` vs `TOOLS_RECORD_HEADER`, `context-builder.ts:112-129`) and saved Jupyter cell outputs (`notebook.ts:6-10, 126-137`) explicitly distinguish read-only historical records from live tool/kernel availability so plain API models don't hallucinate fake tool calls or re-executed numbers.
  - `condense.ts:60-291` implements non-destructive copy-tree distillation: finds ≥3-turn single-in/single-out runs excluding `decision`/`pivot` landmarks and 3-turn leaf frontiers, distills sequentially with a running brief, copies user `highlights` verbatim, and records `condensedFrom` node IDs.
- **Agent Protocols, Subagent Lifecycle & Process Safety (`runtime/agents/*.cjs`, `src/lib/agents/agent-runtime.ts`, `src/lib/atlas/subagents.ts`):**
  - Clean unified 8-event adapter architecture across `claude.cjs` (`claude -p` bidirectional stream-json, `--resume-session-at` + `--fork-session` for mid-tree branching!), `codex.cjs` (`codex app-server` JSON-RPC 2.0 `thread/start|resume|fork`, 10-min idle retirement), and `pi.cjs` (`pi --mode rpc` + `pi-guard.mjs` extension).
  - **Lifecycle gaps found:** (1) All runs on a canvas share one `cwd` (`resolveAgentCwd`, `agent-runtime.ts:102-130`) with no Git worktree isolation or unmerged-commit guard (`pi.cjs:141-145` serializes per `cwd`, while `claude.cjs` allows concurrent writes in the same `cwd`); (2) abort/shutdown calls `proc.kill()` (`claude.cjs:185, 325, 339`, `codex.cjs:97`, `pi.cjs:160`) without process-group (`PGID`) cleanup, risking orphaned grandchild shell processes; (3) `codex.cjs:401-408` `abort()` has a no-op loop over `serverAsks` instead of cleanly resolving/cleaning open requests; (4) `fs-diff.cjs:9-31` scans up to 20,000 files (`depth ≤ 12`) before and after every turn, which is fast on medium repos but can truncate on large data directories.
- **Streaming Storage Amplification & Undo Memory (`src/store/streaming.ts:359-389`, `src/store/slices/history.ts:9-28`, `src/lib/persistence.ts:8-18`):**
  - Well-mitigated: stream commits throttle to ~100ms (`streaming.ts:383`), IndexedDB writes debounce to 1,000ms using structured clone instead of `JSON.stringify` (`persistence.ts:18, 68-72`), and 50-step Undo uses O(1) shallow structural sharing (`history.ts:9-17`).
- **Workbench UI, Local Paths & Remote/HPC Limits (`src/App.tsx`, `src/lib/reader-dock.ts`, `desktop/main.js`, `server.mjs`):**
  - Thoughtful ergonomics: 3-zone docking (`reader-dock.ts`), per-node persisted drafts (`FollowUpInput.tsx:40-45`), scroll-offset memory (`useScrollMemory`), clipboard text-beats-Office-bitmap rule (`FollowUpInput.tsx:210-216`), and safe `local:open` revealing scripts in Finder rather than executing them (`desktop/main.js:475-487`).
  - Hard remote/HPC walls: single-window Electron (`desktop/main.js:44, 889`), client-browser IndexedDB state, unauthenticated `HOST=0.0.0.0` `/api/agents/run` (`server.mjs:661-690`), non-replaying SSE (`runtime/agents/http.cjs:58-64`), and no SSH/Slurm transport.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Recommended Strategy: **Borrow Core Modules (`M`) + Optionally Compose MCP Server (`S`)**

1. **Exact Modules Worth Lifting Directly (MIT, Low Coupling, Effort `M`):**
   - **DAG Context Compiler & Surgery Core:** `src/lib/graph.ts` (`walkUpAncestors`, `partitionContext`, `selectionSinks`, `resolveDagArrowNav`), `src/store/context-builder.ts` (`buildContext`, `upstreamFingerprint`, `upstreamParts`, `RECORD_HEADER`), and `src/lib/context-bundle.ts` + `protocol/context-bundle/v0/schema.json`. Lift directly into a server-backed TypeScript harness and wire to Git-diffable YAML/JSONL or SQLite storage.
   - **Non-Destructive Distillation & Topology Linter:** `src/lib/condense.ts` (copy-tree distillation with landmark/frontier/highlight preservation) and `src/lib/diagnostics.ts` (residual edges, shadow refs, blind-pool breaches, load-bearing nodes).
   - **Scientific Media & Math Utilities:** `src/components/Markdown.tsx` (`normalizeMath` + sanitize-before-KaTeX pipeline), `src/lib/notebook.ts` + `src/components/NotebookView.tsx` (anti-hallucination `.ipynb` framing & safe viewer), and `src/lib/sensitive-scan.ts`.
   - **Framework-Free Local Agent Runtimes:** `runtime/agents/{claude,codex,pi,fs-diff,where}.cjs` + `src/lib/atlas/subagents.ts` + `src/lib/adapters/shared.ts` (unified 8-event CLI wrappers with Claude Code mid-tree `--resume-session-at --fork-session` and Codex `thread/fork`; harden with `detached: true` + `process.kill(-pid)` PGID teardown and worktree isolation before production use).
   - **React Flow UX Patterns:** `src/components/ThoughtEdgeView.tsx` (edge disconnect `X`, solid↔dashed toggle, merge-order badges), `src/components/focus-panel/ContextOrderSection.tsx`, and `src/lib/reader-dock.ts`.

2. **Zero-Fork Composition / Extension Seams (Effort `S`):**
   - **Compose `thoughtdag mcp` directly (`cli/`):** Run `npx thoughtdag mcp` (or `thoughtdag setup mcp`) to give any external harness or Claude Code / Codex agent instant cross-session file-and-arXiv provenance (`why_check`, `why_file`, `find`, `recall_turn`) with zero fork maintenance.
   - **Add Physics MCP Servers to `mcp.config.json` (`server.mjs:475-500`):** Attach Zotero, SymPy/CAS, or Slurm-query MCP servers without touching ThoughtDAG code (caveat: 3-step tool limit at `server.mjs:1255-1263` and no per-call approval gate).
   - **Add New Local Agent Runners (`runtime/agents/`):** Implement one `.cjs` file matching `runtime/agents/README.md` (e.g., `opencode.cjs` or `gemini.cjs`) and register it in `RUNTIME_FACTORIES` (`runtime/agents/http.cjs:12-16`, `desktop/main.js:807-811`) + `AGENT_RUNTIMES` (`src/lib/agents/agent-runtime.ts:27-33`).
   - **Embed as a Canvas View (`dsh/lib/index.js` pattern):** Mount the built SPA behind a host harness's HTTP/SSE endpoints (`src/lib/agents/http-bridge.ts`).

3. **If Forking ThoughtDAG Directly as a Backbone (Not Recommended — Effort `XL`, High Rebase Risk):**
   - Would require replacing `src/lib/persistence.ts` & `src/store/projects.ts` with a server-owned canonical DB + WebSocket sync; adding auth + SSE event-log replay to `server.mjs` and `runtime/agents/http.cjs`; refactoring `src/App.tsx` (2,228 LOC) and `MaterialReader.tsx` (1,554 LOC) to add a workspace file tree, code/LaTeX/HDF5/plot viewers, and simulation run cards; adding Git worktrees + PGID kills + Slurm/SSH execution in `runtime/agents/`; and fixing `FollowUpInput.tsx:74-90` for full verbatim pre-send prompt preview plus Anthropic `cache_control` breakpoints in `server.mjs:317-342`. Because `App.tsx`, `server.mjs`, `MaterialReader.tsx`, and `src/types.ts` evolve rapidly upstream, maintaining such a fork would incur severe ongoing rebase risk.
