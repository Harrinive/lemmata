# Source-Code Audit: `Paper-Proof/paperproof`

- **URL:** https://github.com/Paper-Proof/paperproof
- **Audited Commit:** `86dd2b8` (`2026-11-24`)
- **Verified License:** MIT (`LICENSE:1-21`; `app/package.json:12`, `embed/package.json:5`, `extension/package.json:118`, `paperproof.xyz/package.json:29`; zero proprietary/watermark UI deps — `tldraw` is completely absent, with only a stale comment at `app/src/index.css:166`)
- **Track:** `Tier-1` — `Track E: Visual Epistemic / Discourse / Formal Proof Knowledge Graphs`
- **Primary Stack:** Lean 4 (`v4.27.0` / `v4.25.0` metaprogramming & LSP RPC), TypeScript, React 18, Shadow DOM Web Components, KaTeX, `perfect-arrows`, Zod v4 (`zod/mini`), esbuild, VS Code Extension API, Express + Monaco (optional website)
- **Strategic Verdict:** `COMPOSE COMPONENT — USE DIRECTLY`
- **Customization Effort:** `S`

---

## 1. Executive Verdict

`Paper-Proof/paperproof` is a compact (~16k LOC total), MIT-licensed Gentzen natural-deduction proof-tree engine that has matured well beyond a Lean-only VS Code plugin. At commit `86dd2b8`, it combines: (1) a Lean 4 `Elab.InfoTree` extractor with semantic `fvarId` dependency tracking and zero-install VS Code shadow-document LSP injection (`lean/v4.27.0/Paperproof.lean`, `extension/src/services/noInstall/shadowDoc.ts`), (2) a Git-diffable, layout-free JSON proof notation (`NaturalProofTree`) supporting KaTeX LaTeX with a strict Zod + lexical-scope validator (`app/src/format/`), and (3) a Shadow DOM–isolated `<paperproof-proof>` Web Component, `paperproof/react` wrapper, headless CLI (`validate`/`render`/`schema`/`instructions`), and LLM `SKILL.md` (`embed/`).

For a physics auto-research harness, its core strengths are deterministic 2D Gentzen box/table layout with curved dependency arrows, bidirectional conversion between formal Lean 4 tactic histories and informal/LLM-authored LaTeX derivation trees, and clean Shadow DOM embedding. Its hard walls are equally clear: it models single-theorem deductive trees rather than a cross-document/multi-artifact research knowledge graph (no non-deductive edges, no embedded plots/numerical checks, no node-click callbacks on `<Paperproof/>`), its embeddable KaTeX loader reaches out to `cdn.jsdelivr.net` with a Shadow DOM `monospace !important` font override bug (`app/src/index.css:20-23`), and its optional `paperproof.xyz` backend contains unauthenticated OpenAI/DeepSeek proxies and a legacy stored-XSS path (`paperproof.xyz/server.js`). **Takeaway:** **Compose `embed/` (`paperproof/react` or `<paperproof-proof>`) + `paperproof` CLI/Skill + `lean/terminal.lean` directly** as the analytical/formal derivation viewer inside a larger workbench; apply an `S`-sized patch only for offline KaTeX bundling, fixing the Shadow DOM KaTeX font rule, dark-theme canvas styling, and step-click event callbacks, and **do not adopt** `paperproof.xyz/server.js` or the hardcoded `paperproof.xyz` proxy calls in `app/src/services/`.

---

## 2. Verified Architecture & Code Map

```text
Paper-Proof/paperproof/
├── lean/
│   ├── lakefile.lean                 # Selects v4.25.0 (< 4.27) vs v4.27.0 (:8)
│   ├── v4.27.0/Paperproof.lean       # InfoTree parser, fvar deps, split-tree recovery, LSP RPC methods
│   ├── v4.25.0/Paperproof.lean       # Back-compat Lean 4.25/4.26 parser
│   ├── terminal.lean                 # Headless static CLI extractor (`lake exe terminal`) -> JSON
│   └── Tests.lean                    # Lean-side parser test suite
├── extension/
│   ├── src/extension.ts              # Activation, 300ms edit debounce, shadow cleanup (:8-69)
│   ├── src/actions/                  # toggleWebviewPanel, sendPosition, sendFullProofTree
│   └── src/services/
│       ├── getLeanClient.ts          # Hooks `leanprover.lean4` clientProvider (:5-56)
│       ├── vscodeRequest.ts          # `$/lean/rpc/connect` + `$/lean/rpc/call` wrapper (:5-17)
│       └── noInstall/                # injection.ts (classic & `module`), shadowDoc.ts, parserVersions.ts
├── app/
│   ├── types/                        # LeanProofTree, ConvertedProofTree, NaturalProofTree, Snapshot (v2)
│   └── src/
│       ├── format/                   # schema.ts (Zod/JSON Schema), validate.ts (scope linter), llmInstructions.js
│       ├── services/                 # converter.ts, naturalToConverted.ts, copyAsNaturalProofTree.ts,
│       │                             # hypsToTables.ts, addParents.ts, createArrow.ts, convertToLatex.ts, createSnapshot.ts
│       ├── components/               # ProofTree/BoxEl, Hypotheses/Table, TacticNode, PerfectArrow, Theorem, JumpToCurrent
│       ├── indexBrowser.tsx          # VS Code webview entrypoint
│       └── index.css                 # Core proof-tree layout, KaTeX & VS Code theme styles
├── embed/                            # Published npm package `paperproof@0.3.0`
│   ├── build.mjs                     # Bundles embed IIFE, React ESM, CLI CJS, schema.json, llms.txt, SKILL.md
│   ├── src/embed.tsx                 # `<paperproof-proof>` Custom Element + `window.Paperproof`
│   ├── src/react.tsx                 # `<Paperproof/>` React wrapper (`embed/react.d.ts`)
│   ├── src/ShadowTree.tsx            # Shadow DOM + Constructable CSS + `@container` zoom fit
│   ├── src/components/               # PaperproofView, ProofTreeView, ThemeMenu, parseProof.ts, katex.ts
│   ├── src/cli.ts                    # `paperproof validate | render | schema | instructions`
│   └── skill/paperproof-notation/    # Generated agent SKILL.md
├── paperproof.xyz/                   # Standalone playground & snapshot server (optional)
│   ├── server.js                     # Express snapshots + unauthenticated OpenAI/DeepSeek SSE proxies
│   └── src/                          # standaloneRenderer.tsx (playground), JsonEditor.tsx (Monaco)
└── tests/                            # run.mjs (builds, tsc, schema validation, headless Chrome pixel-diff)
```

| Subsystem | Primary Entrypoints & Key Citations |
| :--- | :--- |
| **Lean 4 Backend & RPC** | `lean/v4.27.0/Paperproof.lean:266-275` (`findHypsUsedByTactic`), `:348-405` (`splitTreeEdges`/`goalEdges`), `:571-599` (`BetterParser_Tree`/`SingleTactic`), `:764-817` (`findTheoremsUsedInProof`), `:837-898` (`getProofAt`, `getTacticAt`); static CLI at `lean/terminal.lean:100-134` |
| **Storage / Data Model** | Stateless file/JSON model — `app/types/NaturalProofTree.ts:1-24`, `app/types/LeanProofTree.ts:36-61`, `app/types/ConvertedProofTree.ts:46-87`, `app/types/Snapshot.ts:12-22`; file-backed snapshots in `paperproof.xyz/server.js:44,138-165` |
| **VS Code Integration** | `extension/src/extension.ts:25-69`, `extension/src/actions/toggleWebviewPanel/index.ts:8-39`, `extension/src/services/noInstall/injection.ts:81-135`, `extension/src/services/noInstall/shadowDoc.ts:87-343` |
| **UI / Layout Engine** | `app/src/services/converter.ts:159-381`, `app/src/services/naturalToConverted.ts:4-114`, `app/src/services/hypsToTables.ts:79-144`, `app/src/components/ProofTree/components/BoxEl/index.tsx:57-144`, `app/src/components/PerfectArrow.tsx:10-48`, `embed/src/ShadowTree.tsx:38-108` |
| **Remote / Headless** | Headless Lean JSON via `lean/terminal.lean:100-134`; headless PNG via `embed/src/cli.ts:94-126`; Express snapshot/playground server at `paperproof.xyz/server.js:138-363` + `paperproof.xyz/deployment/nginx.conf:3-50` |
| **Extension / Agent Seams** | `embed/package.json:13-31`, `embed/src/embed.tsx:11-90`, `embed/src/react.tsx:5-14`, `embed/src/components/PaperproofView/services/parseProof.ts:73-82`, `embed/src/cli.ts:128-138`, `embed/skill/paperproof-notation/SKILL.md:1-72` |

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score | Code-Cited Justification |
| :--- | :---: | :--- |
| **#1 Model-Agnostic Harness** | **2** | Output/CLI/skill layer is agent-agnostic (`embed/src/cli.ts:10-21`, `embed/skill/paperproof-notation/SKILL.md`, `app/src/services/copyAsNaturalProofTree.ts:131-144`), but built-in LLM features hardcode OpenAI `gpt-4o` via `https://paperproof.xyz/api/latex` (`app/src/services/convertToLatex.ts:3,57`) and DeepSeek `deepseek-v4-flash` (`paperproof.xyz/server.js:232,284`) with no provider/endpoint config; MCP lives in an external repo (`ContextMenu.tsx:100`). |
| **#2 Sim / Experiment Lineage** | **N/A** | Single-purpose proof-tree component; numerical simulation runs, sweeps, and metric tracking are outside scope. |
| **#3 Subagent Lifecycle Tracker** | **N/A** | Does not spawn or manage coding/research subagents or git worktrees; outside scope. |
| **#4 Chat Tree / Side-Chats** | **N/A** | No interactive chat UI or conversation branching (`paperproof.xyz/server.js:253-267` is a fixed 3-retry single-shot converter); outside scope. |
| **#5 Explorer & Scientific Media** | **3** | Strong Lean 4 proof-history viewing with cursor sync, theorem signature popovers (`app/src/components/Theorem.tsx:28-50`), KaTeX LaTeX display/inline math (`GoalNode.tsx:18-19`, `TacticNode.tsx:80-85`), Monaco JSON Schema editor (`JsonEditor.tsx:36-41`), and PNG export (`embed/src/cli.ts:94-126`). Narrow to proofs (no file explorer, path tracing, Markdown/PDF/plots/HDF5) and marred by CDN-only KaTeX (`embed/src/components/PaperproofView/services/katex.ts:5`) and Shadow DOM font override (`app/src/index.css:20-23`). |
| **#6 Epistemic Knowledge Graph** | **4** | Reference-grade single-derivation graph model: pure layout-free, Git-diffable `NaturalProofTree` JSON (`app/types/NaturalProofTree.ts:1-24`), bidirectional Lean ↔ Natural conversion (`converter.ts`, `copyAsNaturalProofTree.ts`, `naturalToConverted.ts`), semantic `fvarId` dependency extraction + `split_ifs` tree recovery (`lean/v4.27.0/Paperproof.lean:266-275,348-405`), scope-aware semantic validation (`app/src/format/validate.ts:51-142`), and deterministic 2D layout (`hypsToTables.ts`). Stops at single-theorem deductive trees (no cross-document graph or non-deductive epistemic edges). |
| **#7 Workspace Hygiene & GC** | **N/A** | Not a research workspace organizer or artifact garbage collector; shadow-doc temp-file hygiene is evaluated under A6. |
| **#8 Physics-Specific Fit** | **3** | Directly serves theoretical/analytical physics derivations (both machine-checked Lean 4 proofs and informal KaTeX LaTeX derivations with assumption-to-step arrows, black-boxed `"Theorem:"` steps, and collapsible `haveBoxes` lemmas). Zero computational physics support (no SymPy/numerics, regimes, tolerances, plots, or Slurm/HPC compute). |
| **A1 Workbench UI/UX** | **3** | Clean Gentzen box ergonomics, collapsible subproofs, cursor auto-follow (`JumpToCurrent.tsx:32-118`), Shadow DOM CSS isolation + `@container` auto-scaling (`ShadowTree.tsx:51-107`), and `localStorage` draft persistence (`standaloneRenderer.tsx:95-115`). Held back by single-panel VS Code UI, no click-node-to-jump-to-Lean-source, `visibleTextEditors[0]` bug (`toggleWebviewPanel/index.ts:35`), white-only proof canvas in dark mode (`app/src/index.css:167-174`), and Shadow DOM KaTeX monospace override (`app/src/index.css:20-23`). |
| **A2 Remote Control & HPC** | **2** | Compatible with VS Code Remote-SSH via standard workspace/LSP APIs, provides headless static Lean JSON extraction (`lean/terminal.lean:100-134`) and headless PNG rendering (`embed/src/cli.ts:94-126`), plus a basic Express server (`paperproof.xyz/server.js`). Lacks a live remote Lean-to-web daemon, HPC/Slurm support, and offline operation (hardcodes `paperproof.xyz` and `cdn.jsdelivr.net`). |
| **A3 Forkability & Modularity** | **4** | Compact (~16k LOC), readable, well-scoped packages (`lean/`, `app/`, `embed/`, `extension/`, `paperproof.xyz/`) with clean separation between parsing, schema/validation, conversion, layout, and Shadow DOM delivery. Minor friction from ad-hoc `../app/node_modules` esbuild paths (`embed/build.mjs:10,37-38`) and `IS_VSCODE` compile-time branching (`BoxEl/index.tsx:95-97`). |
| **A4 Extension Surface** | **4** | Strong zero-fork composition surface: `<paperproof-proof>` Custom Element, `paperproof/react` component auto-detecting Lean/Natural/Snapshot inputs (`parseProof.ts:73-82`), `<link rel="paperproof">` Shadow CSS hook (`ShadowTree.tsx:22-34`), CLI (`validate`/`render`/`schema`/`instructions`), `SKILL.md`, and Lean RPC/CLI. Missing interactive callbacks (`onStepClick`/`onNodeSelect` absent in `embed/react.d.ts:12-22`), custom node slots, and offline KaTeX prop. |
| **A5 License & Packaging** | **4** | 100% MIT across root and all subpackages with clean permissive dependencies (React, MUI, KaTeX, Monaco, `perfect-arrows`, Zod); packaged as VSIX, npm (`paperproof@0.3.0`), Lake library, CLI, and Agent Skill. Minor blemishes: `extension/LICENSE.md:1` is a 1-line placeholder note, mixed Yarn v1 / npm lockfiles with cross-directory `node_modules` references, and CDN-fetched KaTeX in `embed/`. |
| **A6 Safety & Invariants** | **2** | Good local integrity (non-mutating `.lake/paperproof/` shadow docs, 45s RPC timeout in `shadowDoc.ts:42,69-76`, semantic scope validation, `GET /:id` regex path-traversal guard and `<` escaping in `server.js:102-104,341`). Dragged down by severe `paperproof.xyz/server.js` flaws (unauthenticated OpenAI/DeepSeek proxy with wildcard CORS `:25-39,206-332`; legacy stored XSS `:69-98,145-151`), silent external POSTs to `paperproof.xyz` (`convertToLatex.ts:3`, `createSnapshot.ts:3`), and minor temp-dir/RPC-session leaks. |

---

## 4. Source-Code Probe Findings

### Data Model & Graph Schema (#6)
- **Layout-free, Git-diffable JSON representation:** `NaturalProofTree` (`app/types/NaturalProofTree.ts:1-24`, `app/src/format/schema.ts:7-33`) stores purely logical content (`format: "unicode" | "latex"`, `goal`, `newHyps`, `tactics` with `dependsOn`, `newHyps`, `newGoal`, `newSubgoals`, `haveBoxes`, `closed`) and **zero** `(x, y)` coordinates or visual styling. All 2D placement is derived deterministically at render time via `hypsToTables.ts:79-144` (multi-row column-span tables) and DOM-measured `PerfectArrow` Bezier curves (`createArrow.ts:5-35`, `PerfectArrow.tsx:10-48`).
- **Semantic dependency graph vs. strict box tree:** In Lean 4, `findHypsUsedByTactic` (`lean/v4.27.0/Paperproof.lean:266-275`) inspects `mctxAfter.eAssignment` with `collectFVars` rather than scraping syntax, capturing real dependencies of automation tactics like `linarith`/`simp`. `splitTreeEdges` (`:348-405`) reconstructs intermediate metavariable trees for tactics like `split_ifs` so shared branch hypotheses aren't duplicated across $2^n$ leaves. Within `ConvertedProofTree` (`app/types/ConvertedProofTree.ts:46-87`), boxes form a scoped tree (`parentId: string | null | "haveBox" | "byBox"`) overlaid with arbitrary hypothesis DAG edges (`dependsOnIds`, `hypArrows`) and equivalence classes (`equivalentIds`).
- **Bidirectional Lean ↔ Natural bridge & semantic validation:** `copyAsNaturalProofTree.ts:131-144` serializes any Lean `ConvertedProofTree` into `NaturalProofTree` JSON, and `naturalToConverted.ts:4-114` compiles `NaturalProofTree` back into the exact same renderer. `app/src/format/validate.ts:51-142` runs both Zod parsing and lexical-scope linting (catching out-of-scope `dependsOn`, dead steps after closure, duplicate hypothesis names, conflicting goal effects, odd `$` delimiters in LaTeX tactics, and unclosed subgoals/haveBoxes).
- **Concrete bugs / limitations:**
  - `app/src/services/converter.ts:4-5,358-359` uses module-level mutable ID counters (`let boxId; let tacticId`) and mutates caller-supplied `leanProofTree` in-place (`:367`, `removeParticularHypsFromTactic`), whereas `naturalToConverted.ts:8-10` properly scopes counters locally.
  - `NaturalProofTree` resolves `dependsOn` strictly by hypothesis `name` (`naturalToConverted.ts:31-34,48`), so shadowing overwrites earlier bindings; single-root assumption `box.id === "1"` is hardcoded in `BoxEl/index.tsx:42,68` and `naturalToConverted.ts:8`.
  - No cross-proof/cross-file graph links, typed non-deductive edges (`refutes`, `approximates`, `numerically_checked_by`), or external artifact URIs.

### Agent Protocol, Lean LSP Injection & LLM Integration (#1)
- **Zero-install Lean 4 LSP shadow-doc injection:** Rather than requiring `require Paperproof` in every user `lakefile.lean`, `extension/src/services/noInstall/injection.ts:81-112` injects the bundled `Paperproof.lean` source (bundled as raw text via `extension/esbuild.js:19`) immediately after the file's imports, renames `Paperproof` → `PaperproofExtension` (`:85`) to avoid symbol clashes, and handles Lean 4's `module` system by rewriting imports to `meta import` and marking declarations `meta` (`:19-58,88-99`). `shadowDoc.ts:236-258` cleverly uses core `Lean.Widget.getInteractiveGoals` as an elaboration barrier to avoid Lean runtime `Task.get called from a (sync := true) task` crashes, caches parsed trees by `(syncedVersion, goalIds)` (`:149-152`), and unmaps shifted tactic coordinates back to real file lines (`:52-64`).
- **Brittle coupling & leaks in extension LSP layer:**
  - `extension/src/services/getLeanClient.ts:13-34` relies on undocumented `leanprover.lean4` extension internals (`exports.clientProvider` / `exports.lean4EnabledFeatures`), explicitly instructing users to downgrade `lean4` on drift.
  - `extension/src/services/vscodeRequest.ts:4-17` opens a brand-new `$/lean/rpc/connect` session on every single RPC request without closing it.
  - `extension/src/services/noInstall/parserVersions.ts:6-25` requires an ancestor `lean-toolchain` (fails on standalone `.lean` files) and hard-branches `minor < 27`.
- **LLM/Agent seams:** `embed/src/cli.ts` (`validate`, `render`, `schema`, `instructions`) and `embed/skill/paperproof-notation/SKILL.md` cleanly support any external agent (Claude Code, Codex, OpenCode, Gemini CLI). By contrast, built-in LLM conversion is hard-wired to OpenAI `gpt-4o` (`app/src/services/convertToLatex.ts:3,57`, `paperproof.xyz/server.js:232,314`) and DeepSeek `deepseek-v4-flash` (`paperproof.xyz/server.js:284`). Additionally, the playground retry loop (`paperproof.xyz/src/standaloneRenderer.tsx:57-66,261`) checks only `NaturalProofTreeSchema.safeParse` instead of full semantic `validate()`, letting out-of-scope `dependsOn` bugs slip past automatic repair.

### Workbench UI/UX, Embeddability & Scientific Media (#5, A1)
- **Shadow DOM embedding & responsive scaling (`embed/`):** `embed/src/ShadowTree.tsx:51-57` mounts inside an open Shadow Root with `adoptedStyleSheets` (preventing CSS leaks either way), supports host-provided stylesheets via `<link rel="paperproof" href="...">` (`:22-34`), and generates stepped CSS `@container (max-width: ...px) { .proof-tree { zoom: ... } }` rules (`:101-106`) so wide trees fit narrow workbench columns cleanly. `ProofTreeView.tsx:48-64` observes both `ResizeObserver` and `document.fonts.ready` to recompute SVG arrows after webfont reflow.
- **Concrete UI/UX bugs & gaps found:**
  - **Shadow DOM KaTeX font override bug (`app/src/index.css:20-23`):** `:host .proof-tree { *{ font-family: monospace !important; } }` forces `monospace !important` onto every descendant inside the Shadow DOM (and non-VS Code pages), overriding KaTeX's `KaTeX_Main`/`KaTeX_Math` math font faces!
  - **Online CDN dependency for KaTeX (`embed/src/components/PaperproofView/services/katex.ts:5-18`, `PaperproofView/index.tsx:69`):** Even if a host preloads `window.katex` locally, `PaperproofView/index.tsx:69` unconditionally injects `<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@.../dist/katex.min.css"/>` inside the Shadow Root.
  - **Wrong-editor bug in VS Code (`extension/src/actions/toggleWebviewPanel/index.ts:35`, `sendFullProofTree/index.ts:8`):** Uses `vscode.window.visibleTextEditors[0]` instead of tracking the active Lean editor.
  - **Missing reverse navigation & dark canvas:** Every Lean `Tactic` carries `position: { start, stop }`, yet clicking a tactic/goal node in the webview does not jump the editor cursor back to that line. In VS Code dark themes, `.proof-tree` stays hardcoded `background: white` (`app/src/index.css:167-174`).
  - **Uncancelled edit debounce (`paperproof.xyz/src/standaloneRenderer.tsx:139-143`):** `setTimeout(() => validateAndCompile(newValue), 300)` never clears prior timers, allowing out-of-order state overwrites during fast edits.

### Remote Control, Headless Extraction & HPC Execution (A2)
- **Headless static extraction works cleanly:** `lean/terminal.lean:100-134` elaborates a `.lean` file headlessly via `lake exe terminal FILE_PATH CONST_NAME OUTPUT_PATH` and dumps `steps` + `allGoals` JSON (directly consumable by `<Paperproof proof={...}/>` via `parseProof.ts:34-48`). `embed/src/cli.ts:94-126` renders `.json`/`.html`/`.md` proofs to PNG via headless Chrome (`CHROME_PATH`).
- **No remote Lean-to-web daemon or air-gap readiness:** `paperproof.xyz/server.js` only serves static snapshots and LLM proxies; it has no Lean LSP backend to serve live proofs from Machine A to Laptop C. VS Code Remote-SSH works for Lean editing, but "LaTeX mode" (`convertToLatex.ts:3`) and "Create snapshot" (`createSnapshot.ts:3`) fail in offline/air-gapped or restricted Codespaces environments (`ContextMenu.tsx:63`).

### Safety, Security & Resource Hygiene (A6)
- **Good local workspace hygiene:** Shadow files live strictly in gitignored `.lake/paperproof/<base>-<tag>.lean` (`shadowDoc.ts:106-111`), never editing user `.lean` buffers on disk, and are unlinked on `onDidCloseTextDocument` and `deactivate()` (`extension.ts:55-57,67-69`). Note: no startup sweep cleans orphaned `.lake/paperproof/*.lean` files left after an ungraceful VS Code crash, and `embed/src/cli.ts:106,120,123` leaks `/tmp/paperproof-*` directories if headless Chrome exits without producing `data-height` (no `try/finally`).
- **Critical security flaws in `paperproof.xyz/server.js` (DO NOT DEPLOY AS-IS):**
  1. **Unauthenticated OpenAI & DeepSeek proxy (`paperproof.xyz/server.js:25-39,206-332`):** `POST /api/latex` forwards raw `req.body` straight to `https://api.openai.com/v1/chat/completions` with the server's `OPENAI_API_KEY`, paired with `cors({ origin: true, credentials: true })`, zero authentication, and zero rate limiting.
  2. **Stored XSS in legacy snapshot handler (`paperproof.xyz/server.js:69-98,145-151,350-353`):** `POST /api/snapshot` with `proofTreeHTML` writes unsanitized HTML to `./snapshots/${id}.html` and serves it verbatim at `GET /:id`. (By contrast, the v2 JSON snapshot path properly escapes `<` as `\u003c` at `:102-104` and validates `id` against `/^[0-9a-f]{16}$/` at `:341`.)
  3. **Hardcoded external data exfiltration & HTML injection in VS Code webview:** `convertToLatex.ts:3,51` and `createSnapshot.ts:3,8` POST proof content directly to `https://paperproof.xyz` without configurable host or confirmation; `app/src/indexBrowser.tsx:222` renders string snackbars with `dangerouslySetInnerHTML`.

### Forkability, Build Boundaries & Test Harness (A3, A4, A5)
- **Clean visual regression suite (`tests/run.mjs:1-185`):** Builds all 3 frontends, checks that generated `embed/skill` matches git, runs `tsc --noEmit` on `app/` and `embed/`, validates all JSON fixtures in `tests/proofs/`, and supports headless Chrome + ImageMagick `compare -metric AE` pixel-diffing across 6 render targets (`snapshot`, `snapshot-wider`, `vscode`, `playground`, `embed`, `react`).
- **Build & packaging quirks:** `embed/build.mjs:10,37-38` and `paperproof.xyz/esbuild.js:13,21-28` resolve React/KaTeX from `../app/node_modules` via custom esbuild plugins instead of an npm/pnpm workspace; `extension/LICENSE.md:1` contains a 1-line placeholder comment instead of the MIT text.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Recommended Strategy: Compose Directly (Zero Fork for MVP; `S` Patch for Deep Workbench Integration)

1. **Direct Composition Without Forking (Immediate Value):**
   - **React / Web Workbench Pane:** `npm install paperproof` (`embed/package.json`) and mount `<Paperproof proof={data} theme="sand" fit="scale" />` (`paperproof/react`) or `<paperproof-proof>` (`dist/paperproof-embed.js`). Feed it **either** Lean 4 tactic JSON (from `lake exe terminal` or `Paperproof.getProofAt`) **or** agent-generated KaTeX `NaturalProofTree` JSON (`format: "latex"`).
   - **Agent Authoring & CI Validation Seam:** Install `embed/skill/paperproof-notation/SKILL.md` into your agent harness, run `npx paperproof validate derivations/*.json` as a deterministic post-edit hook, and call `npx paperproof render derivation.json --out fig.png` for paper/report figures.
   - **Theme Customization Without Forking:** Drop a `<link rel="paperproof" href="/paperproof-theme.css">` in the host page (`embed/src/ShadowTree.tsx:22-34`) to override Shadow DOM CSS rules (including fixing dark-mode surfaces and counteracting the `monospace !important` KaTeX rule on `.katex, .katex *`).
   - **Lean 4 Extraction Without Forking:** Use `lean/terminal.lean` for batch/HPC Lean 4 extraction or pair with the upstream `paperproof-mcp` / VS Code extension for live interactive Lean editing.

2. **Exact Files to Touch If Making a Light Fork (`S` Effort, ~100–200 LOC, Low Rebase Risk):**
   - `app/src/index.css:20-23,167-174` — Exclude `.katex, .katex *` from `font-family: monospace !important` and add CSS custom properties for dark-mode proof boxes.
   - `embed/src/components/PaperproofView/services/katex.ts:5-26`, `embed/src/components/PaperproofView/index.tsx:69`, `embed/build.mjs:25,66,75` — Allow bundling local KaTeX or passing a `katexCssUrl` prop for 100% offline/air-gapped HPC workbenches.
   - `embed/react.d.ts:12-22`, `embed/src/components/ProofTreeView.tsx:19-31`, `app/src/components/TacticNode.tsx:118-134`, `app/src/components/ProofTree/components/BoxEl/components/GoalNode.tsx:9-24` — Add `onTacticClick?: (tactic: Tactic) => void` / `onGoalClick?: (goal: GoalNode) => void` callbacks so clicking any derivation step anchors/jumps to a Lean line, SymPy notebook cell, or simulation run in the parent workbench.
   - `app/types/NaturalProofTree.ts:6-20`, `app/src/format/schema.ts:12-26` — Optionally add an optional `meta?: { artifactUri?: string; checkStatus?: string; citation?: string }` field on `NaturalStep` to link analytical steps to numerical verification runs without breaking upstream proof syntax.
   - **Rebase Risk:** **Low** for `embed/` + `app/src/format/` (small, stable TypeScript surface); **Medium** for `lean/v4.*.0/Paperproof.lean` (tracks Lean 4 metaprogramming API churn across releases).

3. **Best Standalone Modules / Patterns Worth Borrowing Directly:**
   - `app/src/format/schema.ts` + `app/src/format/validate.ts` (~189 LOC combined): Compact Zod + lexical-scope derivation validator (generalizes directly to physics derivation step-dependency graphs).
   - `app/src/services/hypsToTables.ts` + `app/src/components/PerfectArrow.tsx` + `app/src/services/createArrow.ts` (~233 LOC): Deterministic 2D assumption-table layout + zoom-aware curved SVG dependency arrows with zero stored layout coordinates.
   - `embed/src/ShadowTree.tsx` (~108 LOC): Clean Shadow DOM + Constructable `CSSStyleSheet` + `@container`-query responsive scaling pattern for embedding arbitrary diagrams safely into a workbench.
   - `extension/src/services/noInstall/injection.ts` + `shadowDoc.ts` (~478 LOC): Zero-install Lean 4 shadow-document LSP RPC injection pattern (handles both classic and Lean 4 `module` files without touching user source buffers or `lakefile.lean`).
   - `lean/v4.27.0/Paperproof.lean:266-275,348-405` + `lean/terminal.lean`: Semantic `fvarId` dependency extraction from `mctxAfter.eAssignment`, `splitTreeEdges` intermediate split recovery, and standalone headless Lean JSON extraction.
