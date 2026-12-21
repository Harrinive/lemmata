# Repo Audit: `NyxFoundation/lean-atlas`

- **URL:** https://github.com/NyxFoundation/lean-atlas
- **Audited Commit:** `3a81e19` (`2026-05-04`) · **Version:** `0.1.2` (`lakefile.toml:2`, `web/package.json:3`)
- **Verified License:** `MIT` (verified in `LICENSE:1-21` and `package.json:17`; zero external Lean dependencies in `lake-manifest.json:3`; all frontend runtime deps verified in `web/package.json:17-25` and `web/pnpm-lock.yaml` — `@xyflow/react@12.10.0`, `dagre@0.8.5`, `next@16.1.6`, `react@19.2.3`, `shiki@3.22.0` — all MIT, zero commercial watermark or proprietary traps)
- **Track:** `Tier-1` — `Track E: Visual Epistemic / Discourse / Formal Proof Knowledge Graphs`
- **Primary Stack:** Lean 4 (`leanprover/lean4:v4.28.0`, 3,393 LOC across 25 files, zero external Lake deps) + TypeScript 5 / Next.js 16 / React 19 / Tailwind CSS 4 (`@xyflow/react@12.10.0`, `dagre@0.8.5`, `shiki@3.22.0`, 7,910 LOC in `web/`)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S` (extracting and generalizing the Lean Compass edge-filtered review-cone algorithm, 8-kind edge taxonomy, 3-axis epistemic metadata schema, transitive axiom partitioner, and pure TypeScript graph filter/layout helpers into our harness; `S` surgical patch if optionally composing `lake exe atlas graph-data` for Lean 4 sub-projects to fix the inductive-constructor dependency gap)

---

## 1. Executive Verdict

`NyxFoundation/lean-atlas` is a compact, MIT-licensed **Lean 4 formal-verification dependency graph analyzer, metadata attribute/linter library, and interactive Next.js/React Flow web viewer** (3,393 LOC Lean 4 + 7,910 LOC TS/React). Its standout contribution — and the exact answer to our Phase 1 architectural question — is **Lean Compass**: an 8-variant edge classifier (`{theorem, definition} × {type, value} × {definition, theorem}` in `LeanAtlas/Deps/Core.lean:107-135`, `LeanAtlas/GraphData/Core.lean:54-63,117-127`) paired with edge-filtered DFS review-cone slicing (`LeanAtlas/Compass/Main.lean:18-19`, `web/components/graph/GraphCanvas.tsx:212-257`) that prunes `theorem_value_*` proof edges while retaining statement-level edges (`theorem_type_*`), computational definition bodies (`definition_*`), and custom axioms. Combined with **3-axis orthogonal epistemic metadata** (`Confidence × ProofProgress × DefProgress` plus `paperRef`, `isMainTheorem`, compiler-enforced `sorry` checks, and non-standard axiom auditing), it cuts human review targets by 27–99.5% across formalization benchmarks (69.0% average on `PhysLib`, 93.8% on `IsBrownian_brownian`: 227 → 14 nodes).

**Hard walls for a full Physics Auto-Research Harness:** Lean Atlas is a single-purpose Lean 4 static-snapshot viewer — it has **zero** LLM/agent runtime, numerical simulation tracking, subagent orchestration, chat tree, HPC/Slurm layer, or scientific media support (no LaTeX/KaTeX/plots/HDF5). Deep source inspection also exposes concrete defects hidden by its docs: (1) `web/src/AtlasViewer.tsx:75-89` — advertised in `CLAUDE.md:80` as an embeddable npm API — is an **empty stub `<div>`** inside a `"private": true` package; (2) `Deps/Core.lean:78-84,119-135` omits `.ctorInfo` and never inspects inductive/structure constructor argument types, creating a **soundness gap** where definitions used only in structure fields or inductive constructors drop out of Lean Compass's review cone; (3) `POST /api/review` (`web/app/api/review/route.ts:103-124`) uses an unauthenticated `±15`-line regex search (`/confidence\s+high/`) that can mutate adjacent declarations without cache invalidation or rebuild; and (4) `GraphCanvas.tsx:597-604` and `useLayoutManager.ts:52` carry UI consistency/layout bugs. **Takeaway:** **Do not fork as a backbone** — **borrow** the Lean Compass edge-stratified review-cone pattern, 3-axis fail-closed epistemic metadata design, non-standard axiom audit, and layout-free JSON/filter architecture (and optionally invoke `lake exe atlas graph-data` via CLI for Lean 4 verification sub-projects after patching constructor-type traversal).

---

## 2. Verified Architecture & Code Map

```text
NyxFoundation/lean-atlas/                     (3,393 LOC Lean 4 + 7,910 LOC TS/TSX; zero DB, zero agent runtime)
├── lakefile.toml / lean-toolchain            # Lean 4 v4.28.0; lib `LeanAtlas`, exe `atlas` (LeanAtlas.CLI.Main)
├── lake-manifest.json                        # Zero external Lake packages (`"packages": []`, L3)
├── LeanAtlas.lean                            # Library barrel importing Metadata/* + Config/* (L8-17)
├── LeanAtlas/
│   ├── Metadata/
│   │   ├── Core.lean                         # 3 orthogonal enums: Confidence, ProofProgress, DefProgress; ConstantMeta; exprHasSorry (L23-200)
│   │   ├── Attribute/{Confidence,ProofProgress,DefProgress,Meta}.lean
│   │   │                                     # 4 SimplePersistentEnvExtension attributes stored in .olean; compile-time sorry rejection
│   │   │                                     # for `complete` (ProofProgress.lean:94-101, DefProgress.lean:91-98)
│   │   ├── Extensions.lean                   # Aggregated getConstantMeta / hasMetadata API (L19-40)
│   │   └── Linter.lean                       # 3 elaboration-time linters warning on missing attributes (L112-186)
│   ├── Config/
│   │   ├── Types.lean                        # ProjectConfig, ProjectScope, module-prefix scoping (L13-49)
│   │   ├── Parse.lean / Load.lean            # Hand-rolled 3-key TOML parser for lean-atlas.toml + fallback chain (Parse.lean:63-108)
│   │   ├── Lakefile.lean                     # Zero-config auto-inference from lakefile.toml / lakefile.lean (L67-253)
│   │   └── Discovery.lean                    # Root-module preference + `lake build <project>` runner (L51-104)
│   ├── Deps/
│   │   ├── Core.lean                         # Type-vs-value dep extraction (`DepKind.typeOnly | .valueOnly`, L107-135),
│   │   │                                     # constant classification & internal-name filtering (L48-104)
│   │   ├── Dot.lean / Main.lean              # Graphviz DOT export & source/sink endpoint CLI (`atlas deps`)
│   ├── GraphData/
│   │   ├── Core.lean                         # 8-variant EdgeKind (L54-63,117-127), collectAxiomsPartition (L145-170),
│   │   │                                     # auto-gen/structure-projection metadata inheritance (L212-313), line counting (L173-206)
│   │   ├── Json.lean / Main.lean             # Layout-free graph.json serializer + cached CLI (`atlas graph-data`)
│   ├── Compass/Main.lean                     # Lean Compass CLI reduction-rate analyzer (`isCompassEdge`, L18-19, 97-137)
│   ├── Cache.lean                            # Sidecar `.cache` freshness check (toolVersion + configHash + max .olean mtime, L49-118)
│   └── CLI/{Main,Serve,Banner}.lean          # `atlas serve|deps|graph-data|compass`; Serve.lean spawns graph-data + `pnpm dev` (L99-161)
└── web/                                      # Next.js 16 + React 19 + Tailwind CSS 4 (`private: true`)
    ├── app/
    │   ├── page.tsx / layout.tsx             # Single-page entry mounting <GraphCanvas />
    │   └── api/
    │       ├── source/route.ts               # GET /api/source: reads .lean line range w/ isPathInside guard (L15-65)
    │       └── review/route.ts               # POST /api/review: regex-rewrites `confidence high` -> `perfect` in .lean + graph.json (L31-166)
    ├── components/
    │   ├── graph/GraphCanvas.tsx             # Main React Flow canvas, sink-linked Compass target set (L212-257), RAF fitView (L366-398)
    │   ├── graph/CustomNode.tsx              # Degree-sized circular nodes; binary terracotta (target) vs teal coloring (L80-104)
    │   ├── graph/NodeDetail.tsx              # Sliding detail panel (w-80 -> w-[960px]), Shiki code view, vscode:// link, review approval, axioms
    │   ├── graph/GraphFilters.tsx            # Left filter panel + 6 modular filter sections in filters/sections/*
    │   ├── graph/StatisticsPanel.tsx         # Top-center main-theorem sink selector & progress/confidence rollup
    │   └── SettingsPanel.tsx                 # Theme, BT/TB layout direction, default sink, workspacePath, filePathPrefix, i18n
    ├── hooks/                                # useGraphData, useGraphFilters, useLayoutManager, useRelayout, useNodeHighlight,
    │                                         # useSourceCode, useReviewAction, useViewportNavigation, useSettings, useDarkMode
    ├── lib/                                  # Pure TS logic: types.ts, dependencies.ts, graphFilterPredicates.ts, graphBuilder.ts,
    │                                         # layout.ts (Dagre + FNV-1a jitter + AR scaling), lineSize.ts, sourceCode.ts, statistics.ts, i18n/*
    ├── lib/__tests__/layout.test.ts          # 481-LOC Vitest suite for layout.ts (only test file in repository)
    ├── src/{AtlasViewer.tsx,index.ts}        # Intended npm public API — AtlasViewer is an empty stub <div> (L75-89)
    └── demo/                                 # Demo Next.js wrapper importing workspace package
```

**Component Layer Mapping:**
- **Backend / Extraction Engine:** Lean 4 executable `atlas` (`LeanAtlas/CLI/Main.lean:57-117`) loading compiled `.olean` environments via `Lean.importModules` (`GraphData/Main.lean:109`, `Compass/Main.lean:81`) + two Next.js Route Handlers (`web/app/api/source/route.ts`, `web/app/api/review/route.ts`).
- **Storage / Persistence:** Zero database. Authoritative metadata lives in Git-diffable `.lean` source attributes compiled into `.olean` `SimplePersistentEnvExtension` tables (`LeanAtlas/Metadata/Attribute/*.lean`); exported snapshots live in static `web/public/data/graph.json` + `.cache` sidecar (`LeanAtlas/Cache.lean:15-118`); UI preferences live in browser `localStorage` (`web/lib/storage.ts:4-65`).
- **Agent Runtime / Protocol:** None. Root `package.json:20` lists `"@openai/codex": "^0.101.0"` purely as a repo `devDependency`; zero runtime LLM, MCP, ACP, or agent code exists.
- **UI / Windowing / Canvas:** Single-viewport `@xyflow/react@12.10.0` canvas with client-side `dagre@0.8.5` layout (`web/lib/layout.ts:35-101`), `shiki@3.22.0` Lean 4 highlighting (`web/lib/sourceCode.ts:8-177`), and floating overlay panels (`GraphCanvas.tsx:514-628`).
- **Remote / HPC Layer:** Local-first `next dev` server (`LeanAtlas/CLI/Serve.lean:152-160`) with optional static export fallback (`web/package.json:12-13`, `web/lib/sourceCode.ts:150-159`, `web/vercel.json`); zero remote daemon protocol or Slurm/SSH compute dispatch.
- **Plugin / Extension Hooks:** CLI subcommands (`graph-data`, `deps`, `compass`), `lean-atlas.toml` 3-key config, and Lean `set_option` linter toggles (`LeanAtlas/Metadata/Linter.lean:30-39,134-165`). Zero runtime plugin/UI/MCP extension points.

---

## 3. Rubric Scorecard (Code-Cited)

*Note: `NyxFoundation/lean-atlas` is a specialized Lean 4 dependency-graph & formal-verification review toolkit. Out-of-scope agent/harness functional axes (`#1`, `#2`, `#3`, `#4`, `#7`) are marked `N/A` (`-1` in JSON) per rubric rules; all touched functional axes (`#5`, `#6`, `#8`) and all six Architecture/UX/Remote/Safety axes (`A1`–`A6`) are scored `0–5`.*

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| #1 Model-Agnostic Core | **N/A** | Specialized Lean 4 graph analyzer/viewer; zero LLM, agent CLI, MCP, or ACP runtime (`@openai/codex` in `package.json:20` is strictly a repo `devDependency`). |
| #2 Physics Sim Tracker | **N/A** | Out of scope; inspects static Lean 4 `.olean` environments (`LeanAtlas/GraphData/Main.lean:109`), with zero numerical run, sweep, or metric tracking. |
| #3 Subagents Tracker | **N/A** | Out of scope; zero agent/subagent spawning, worktree tracking, or process lifecycle supervision. |
| #4 Side-Chat Tree | **N/A** | Out of scope; zero conversational interface, prompt builder, or branching chat storage. |
| #5 Explorer & Multi-Media | **2** | Read-only inline Lean 4 source viewer with Shiki highlighting and nested-comment stripping (`web/lib/sourceCode.ts:28-177`), directory filter (`web/lib/filters.ts:4-14`), and `vscode://file/` jump-to-line links (`web/components/graph/NodeDetail.tsx:314-321`). Basic/brittle: no file-tree explorer, no editing, no LaTeX/KaTeX/Markdown/PDF/plot/HDF5 viewing, no clipboard copy, and redundant double-fetch on open (`web/hooks/useSourceCode.ts:77-81`). |
| #6 Logical Knowledge Graph | **4** | Strong formal-proof knowledge graph with two reference-grade anti-hairball/epistemic patterns: 8-kind type-vs-value edge taxonomy (`LeanAtlas/Deps/Core.lean:107-135`, `LeanAtlas/GraphData/Core.lean:54-63,117-127`), Lean Compass review-cone slicing (`LeanAtlas/Compass/Main.lean:18-19`, `web/components/graph/GraphCanvas.tsx:212-257`, `web/lib/dependencies.ts:68-100`), 3-axis orthogonal Git-diffable metadata (`LeanAtlas/Metadata/Core.lean:23-173`), layout-free `graph.json` (`LeanAtlas/GraphData/Json.lean:48-98`), and 12+ composable AND filters (`web/hooks/useGraphFilters.ts:94-383`). Short of `5` due to Lean-only scope (no numerical/plot/informal nodes), omitted inductive/structure constructor-argument edges (`Deps/Core.lean:78-84,119-135`), static manual-reload workflow, and missing layout when no `mainTheorem` exists (`web/hooks/useLayoutManager.ts:52`). |
| #7 File Org & Safe GC | **N/A** | Out of scope; does not organize research workspaces or delete files/worktrees (single-line `.lean` attribute mutation safety is scored under `A6`). |
| #8 Physics-Specific (`#8a–#8i`) | **3** | Covers 1 theoretical/mathematical-physics pillar solidly: Lean 4 formal-verification semantic auditing (`paperRef` theorem-to-paper anchoring at `LeanAtlas/Metadata/Attribute/Meta.lean:82-96`, compiler-enforced `sorry` progress checks at `ProofProgress.lean:94-101`, transitive non-standard axiom partitioning at `GraphData/Core.lean:136-170`, and Lean Compass validated on `PhysLib` at 69.0% avg reduction in `README.md:194`). Zero coverage of numerical verification, SymPy/TeX math, multi-observable regime views, literature retrieval, or HPC/Slurm. |
| A1 Frontend UI/UX & Workbench Polish | **2** | Clean light/dark React Flow canvas, smooth half-focus viewport panning (`web/hooks/useViewportNavigation.ts:21-39`), deterministic Dagre + viewport-AR layout (`web/lib/layout.ts:35-225`), and EN/JA i18n (`web/lib/i18n/*`). Unfinished as a workbench: no split panes, no multi-window/pop-out, no clipboard copy, only 1 keyboard shortcut (`f`/`F` at `GraphCanvas.tsx:108-128`), commented-out MiniMap (`GraphCanvas.tsx:540-544`), clipped fixed `w-[960px]` code drawer (`NodeDetail.tsx:175`), invisible confidence colors (`constants.ts:152-181`), mislabeled `isHumanReviewTarget` badge (`GraphCanvas.tsx:597-604`), and `(0,0)` node stacking when no `mainTheorem` is annotated (`useLayoutManager.ts:52`). |
| A2 Remote Control (`C → A → B`) | **2** | Browser-based Next.js viewer (`LeanAtlas/CLI/Serve.lean:152-160`) can serve over SSH tunnel/Tailscale from Machine A to Laptop C or deploy statically via `build:full` + `/lean-source/` fallback (`web/lib/sourceCode.ts:150-159`, `web/package.json:12-13`). Brittle remotely: `Serve.lean:154` launches `next dev` (not production server), `POST /api/review` lacks auth/CSRF protection if exposed on a network (`web/app/api/review/route.ts:31-166`), `vscode://file/` breaks across remote hosts (`NodeDetail.tsx:316`), and zero Machine B (HPC/Slurm) execution exists. |
| A3 Forkability & Rebase Cost | **4** | Crisp, compact, modular codebase (3,393 LOC Lean + 7,910 LOC TS/React) with zero external Lean deps (`lake-manifest.json:3`) and clean separation of pure extraction (`Deps/Core.lean`, `GraphData/Core.lean`) and pure TS graph/filter/layout utilities (`web/lib/*`). Short of `5` due to minimal tests (only `web/lib/__tests__/layout.test.ts`; zero Lean, filter, or API tests), stub `AtlasViewer.tsx`, and doc/code drift (`README.md:140-147`, `CLAUDE.md:111`). |
| A4 Plugin / Extension Surface | **2** | Clean headless CLI/JSON seam (`lake exe atlas graph-data`, `deps`, `compass`) and zero-config `lakefile` auto-detection (`LeanAtlas/Config/Lakefile.lean:67-253`). However, zero runtime plugin API, zero custom node/edge registry, zero MCP/ACP/LSP hooks, `web/src/AtlasViewer.tsx:75-89` is an empty stub `<div>`, `web/package.json:4` is `"private": true`, and `Config/Parse.lean:63-108` only parses 3 fixed TOML keys. |
| A5 License & Packaging | **4** | Clean `MIT` license (`LICENSE:1-21`, `package.json:17`), zero Lean package deps, all frontend rendering deps verified MIT (`@xyflow/react`, `dagre`, `next`, `react`, `shiki`) with zero watermark traps or cloud lock-in, recent 2026 commit (`3a81e19`, `2026-05-04`). Short of `5` because `web/` is `"private": true` with an unimplemented npm component stub (`web/src/AtlasViewer.tsx:75-89`), `README.md:214` labels it a research prototype not accepting external PRs, and `README.md:140-147` documents wrong attribute names (`@[proofProgress]` vs `@[proof_progress]`). |
| A6 Safety & Data-Loss Invariants | **3** | Strong fail-closed Lean compile-time checks rejecting `sorryAx` on `@[proof_progress complete]` / `@[def_progress complete]` (`ProofProgress.lean:94-101`, `DefProgress.lean:91-98`), elaboration linters (`Linter.lean:112-186`), non-standard axiom partitioning (`GraphData/Core.lean:136-170`), and `.lean` + `isPathInside` path-traversal guards (`api/source/route.ts:34-45`, `api/review/route.ts:61-82`). Docked to `3` for unanchored `±15`-line regex source rewriting in `POST /api/review` (risks mutating neighboring declarations; no auth/CSRF, no rebuild, no `.cache` invalidation — `api/review/route.ts:103-159`), missing `realpath` symlink guard, and inductive-constructor omission in `Deps/Core.lean:78-84,119-135`. |

---

## 4. Source-Code Probe Findings

### Probe 1: Data Model, Graph Schema & Lean Compass Deep-Dive (`#2, #6`) — *Phase 1 Architectural Question*
- **Type- vs. Value-Level Dependency Extraction (`LeanAtlas/Deps/Core.lean:107-135`):**
  - `getDirectDepsWithKind` separates constants referenced in a declaration's statement (`ci.type.getUsedConstantsAsSet` → `DepKind.typeOnly`, actually "appears in type, and possibly also in value") from constants used *exclusively* in its implementation/proof (`ci.value.getUsedConstantsAsSet \ typeConstants` → `DepKind.valueOnly`).
  - `LeanAtlas/GraphData/Core.lean:54-63,117-127` then computes an **8-variant `EdgeKind`** Cartesian product (`{theorem, definition} × {type, value} × {definition, theorem}`): `theorem_type_to_definition`, `theorem_type_to_theorem`, `theorem_value_to_definition`, `theorem_value_to_theorem`, `definition_type_to_definition`, `definition_type_to_theorem`, `definition_value_to_definition`, `definition_value_to_theorem`.
  - **Edge-classification subtlety:** `computeEdgeKind` (`GraphData/Core.lean:119-127`) tests `sourceKind == "theorem"` and `targetKind == "theorem"` as booleans, so `axiom` nodes collapse into the `definition` bucket on both ends (`theorem` proof using a custom `axiom` emits `theorem_value_to_definition`).
- **Lean Compass Review-Cone Slicing (`LeanAtlas/Compass/Main.lean:18-19,97-137`, `web/components/graph/GraphCanvas.tsx:212-257`, `web/lib/dependencies.ts:68-100`):**
  - Core rule: `isCompassEdge` (`Compass/Main.lean:18-19`) keeps **6 of 8 edge kinds**, dropping only `theorem_value_to_definition` and `theorem_value_to_theorem`.
  - **Why this works (93.8% clutter cut on `IsBrownian_brownian`, 69.0% avg on `PhysLib`):** Lean's kernel already certifies theorem proofs (`theorem.value`), so proof-only helper lemmas/definitions cannot invalidate the *meaning* of a main theorem (assuming no custom axioms/sorry). By contrast, definition bodies (`definition_value_*`) and proof terms embedded inside dependent definitions (`definition_value_to_theorem`) *do* affect statement semantics and are transitively traversed!
  - **Three concrete soundness/parity gaps verified in source:**
    1. **Inductive/structure constructor-argument blind spot (`LeanAtlas/Deps/Core.lean:78-84,119-135`):** `isDefinitionOrTheorem` excludes `.ctorInfo` (and `.opaqueInfo`), and `getDirectDepsWithKind` only reads `ci.type.getUsedConstantsAsSet` for `.inductInfo` (matching `_ => {}` for `valueConstants` at L126) without iterating `InductiveVal.ctors`. Because an inductive type's `ci.type` is merely its type former (e.g., `Type 0`), **definitions referenced only inside structure fields or inductive constructor arguments have zero outgoing edges from the inductive/structure node** unless explicitly projected by a theorem's statement — silently dropping them from the review cone!
    2. **CLI vs. Web axiom discrepancy:** In `Compass/Main.lean:18-19,111-114`, a custom `axiom` used only inside a theorem's proof travels over `theorem_value_to_definition` and is **pruned** from `compassReachable`. The web frontend explicitly rescues axioms (`GraphCanvas.tsx:253`, `graphBuilder.ts:51`: `n.kind === "axiom" || ...`), and `GraphData/Core.lean:145-170,315-317` separately runs full transitive `collectAxiomsPartition` (hiding `propext`, `Quot.sound`, `Classical.choice`) on `isMainTheorem` nodes (`NodeDetail.tsx:481-543`).
    3. **CLI vs. Web sink seed discrepancy:** `Compass/Main.lean:110-112` starts DFS solely from each `mt.id`, whereas `GraphCanvas.tsx:217-231` collects *all* `isMainTheorem` nodes reachable via unfiltered `getTransitiveDependencies` from the selected sink (including main theorems used only inside proofs) and unions their review cones.
- **Git-Diffable Epistemic Truth & Layout Decoupling:**
  - All metadata (`@[confidence]`, `@[proof_progress]`, `@[def_progress]`, `@[formalMeta]`) lives inline in Git-diffable `.lean` files and persists in `.olean` `SimplePersistentEnvExtension` hash sets (`LeanAtlas/Metadata/Attribute/*.lean`). Caveat: each `get*` lookup calls `.toArray.find?` (`Confidence.lean:53`, `ProofProgress.lean:61`, `DefProgress.lean:62`, `Meta.lean:69`), making `buildGraphData` $O(N^2)$ in annotated declaration count.
  - `graph.json` (`LeanAtlas/GraphData/Json.lean:28-99`) is **100% free of layout coordinates**; Dagre coordinates are computed ephemerally client-side (`web/lib/layout.ts:35-225`).
  - Minor metadata quirk: `LeanAtlas/GraphData/Main.lean:71-73` writes `IO.monoNanosNow / 1000000000` (monotonic boot seconds, not ISO-8601/Unix epoch) into `metadata.generatedAt`.
  - Auto-generated noise filtering (`Deps/Core.lean:91-100`, `GraphData/Core.lean:212-257,303-313`) strips internal compiler symbols (`_match_`, `_proof_`, `_simp_`, `_eq_`) and tags recursors/projections (`casesOn`, `noConfusion`, `sizeOf*`, structure field projections) as `isAutoGenerated = true` while inheriting parent metadata.

### Probe 2–4: Run Cards (`#2, #8a`), Chat Tree (`#4`), Agent Protocol & Subagents (`#1, #3`)
- **Out of Scope (`N/A`):** Verified across all Lean and TypeScript source files that `lean-atlas` contains zero experiment run cards, metric parsers, LLM prompt builders, chat trees, MCP/ACP servers, or subagent launchers. The sole mention of an agent tool is `"@openai/codex": "^0.101.0"` in root `package.json:20` (`devDependencies`).

### Probe 5: Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **Canvas, Layout & Filtering (`web/components/graph/*`, `web/lib/layout.ts`, `web/hooks/useGraphFilters.ts`):**
  - Composes 12+ independent AND filters (`typeReachableOnly`, `kinds`, `subKinds`, `confidence`, `proofProgress`, `defProgress`, `sorryFilter`, `lineSize` terciles, `edgeKinds`, `searchQuery`, `directories`, `dependencyFilter` upstream/downstream union, `mainTheoremSink`, plus `alwaysShowMainTheorems` bypass — `useGraphFilters.ts:94-383`).
  - Deterministic Dagre layout (`layout.ts:35-101`) with FNV-1a seeded `±30px` jitter (`layout.ts:15-33,81-85`), sink horizontal centering (`layout.ts:110-143`), viewport aspect-ratio stretching up to `3.0×` (`layout.ts:157-225`), manual `getNodesBounds` + `getViewportForBounds` RAF fitView avoiding React Flow unmeasured-node races (`GraphCanvas.tsx:366-398`), and smooth midpoint `halfFocusOnNode` panning (`useViewportNavigation.ts:21-39`).
- **Source Inspection & File Tracing (`web/components/graph/NodeDetail.tsx`, `web/lib/sourceCode.ts`):**
  - Displays `filePath` (with configurable prefix stripping) and `L{lineStart}-{lineEnd}`, expands inline Shiki-highlighted Lean 4 code with a solid nested-comment-aware `stripLeanComments` state machine (`sourceCode.ts:28-114`), and offers a `vscode://file/${workspacePath}/${node.filePath}:${node.lineStart}` link (`NodeDetail.tsx:314-321`).
- **Concrete UI/UX Defects Verified in Source:**
  1. **Zero-`mainTheorem` stacking bug (`web/hooks/useLayoutManager.ts:52`):** `if (!data || !mainTheoremSink) return;` skips initial layout entirely when a project has no `mainTheorem` attributes, stacking every node at `{ x: 0, y: 0 }` (`graphBuilder.ts:43`) until the user manually clicks "Re-layout".
  2. **Contradictory review-target badge (`web/components/graph/GraphCanvas.tsx:244-246,597-604`):** `NodeDetail` receives `isHumanReviewTarget` derived from `typeReachableNodeIds` (which is `null` whenever the filter checkbox is off), causing every node to display `"Target"` in `NodeDetail` even when rendered teal (non-target) on the canvas via `verificationTargetIds` (`graphBuilder.ts:48-51`).
  3. **Collapsed confidence color coding (`web/lib/constants.ts:152-181`, `CustomNode.tsx:81-104`):** `CONFIDENCE_NODE_COLORS` maps all 5 levels (`perfect`/`high`/`medium`/`low`/`none`) to identical `bg-teal-600`, while `CustomNode.tsx:97` overrides targets to `#b45a3c` terracotta; `MINIMAP_COLORS` (`constants.ts:391-399`) is also monochrome `#3c7876` (and `<MiniMap>` is commented out at `GraphCanvas.tsx:540-544`).
  4. **Double source fetch (`web/hooks/useSourceCode.ts:77-81`):** Including `sourceCode` in the dark-mode `useEffect` dependency array triggers a duplicate `/api/source` request whenever a snippet is expanded.
  5. **Performance & ergonomic gaps:** Every edge sets `animated: true` with `strokeWidth: 16/14` (`graphBuilder.ts:126`, `constants.ts:445,453`); zero split-screen/dockable panes, zero multi-window/pop-out, zero clipboard copy button, only `f`/`F` keyboard shortcut (`GraphCanvas.tsx:108-128`), and fixed `w-[960px]` code drawer clips on narrow viewports (`NodeDetail.tsx:175`).

### Probe 6: Remote Control & HPC Sync (`#2, #8i, A2`)
- **Local Dev Server + Static Mode Only:** `LeanAtlas/CLI/Serve.lean:99-161` shells out to `lake exe atlas graph-data`, runs `pnpm install` if `node_modules` is missing, and launches `env LEAN_PROJECT_ROOT=<cwd> pnpm dev --port 5326`. Static builds (`web/package.json:12-13` `copy-lean-source` + `build:full`) allow read-only remote hosting (falling back from `/api/source` to `/lean-source/` in `web/lib/sourceCode.ts:150-159`), and `Serve.lean` can be tunnelled over SSH/Tailscale.
- **Remote Gaps:** Runs `next dev` rather than a hardened production daemon; `POST /api/review` has zero auth/CSRF guard if reachable over a network; `vscode://file/${workspacePath}/...` (`NodeDetail.tsx:316`) cannot target Remote-SSH workspaces; and zero Slurm/SSH HPC execution or selective artifact sync exists.

### Probe 7: Workspace Hygiene, Hooks & Safe Operations (`#7, A6`)
- **Fail-Closed Verification Hooks (Strong Pattern):**
  - `LeanAtlas/Metadata/Attribute/ProofProgress.lean:94-101` and `DefProgress.lean:91-98` enforce at Lean elaboration time that marking a declaration `complete` while `constantHasSorry ci` is true throws a hard compile error (`throwError`).
  - `LeanAtlas/Metadata/Linter.lean:112-186` registers three opt-out linters (`confidenceCheckLinter`, `proofProgressCheckLinter`, `defProgressCheckLinter`) enforcing metadata hygiene on every project declaration.
- **File-Mutation & Cache Safety Issues:**
  - `web/app/api/review/route.ts:61,79-82` enforces `.lean` suffix and `isPathInside(ALLOWED_PREFIX, absolutePath)` (same in `api/source/route.ts:34-45`), but omits `fs.realpath` symlink canonicalization.
  - **Brittle in-place `.lean` edit (`web/app/api/review/route.ts:103-159`):** Searches `lineStart ± 15` lines with `/confidence\s+high/` and replaces the first match with `confidence perfect`. If the target declaration lacks `confidence high` (or has it >15 lines away) while an adjacent declaration or comment within `±15` lines contains `confidence high`, **the wrong declaration or comment is silently mutated**. Furthermore, it writes directly without Git status checks, backups, `lake build` re-elaboration, or `.cache` manifest invalidation (`LeanAtlas/Cache.lean:77-118` only checks if any existing `.olean` is newer than the cached max mtime, missing deleted `.olean` files too).
  - `NodeDetail.tsx:334` renders Shiki HTML via `dangerouslySetInnerHTML` (low risk since Shiki escapes source text, but worth keeping sanitized if extended).

### Probe 8: License, Extension Seam, Doc Drift & Customization Estimate (`A3, A4, A5`)
- **License Verification:** `LICENSE:1-21` is standard MIT (Copyright 2026 Nyx Foundation); `lake-manifest.json:3` has zero Lean deps; all `web/package.json:17-25` deps (`@xyflow/react@12.10.0`, `dagre@0.8.5`, `next@16.1.6`, `react@19.2.3`, `shiki@3.22.0`) are MIT with zero watermark traps.
- **Stubbed Public Package & Doc Drift:**
  - `web/src/AtlasViewer.tsx:75-89` returns an empty `<div data-lean-atlas-viewer ... />` despite `CLAUDE.md:80` claiming it exports the public npm viewer API; `web/package.json:4` is `"private": true` with no `main`/`exports`.
  - `README.md:140-147` instructs `@[proofProgress complete]` / `@[defProgress complete]` (camelCase), contradicting actual Lean syntax `@[proof_progress ...]` (`ProofProgress.lean:77`) and `@[def_progress ...]` (`DefProgress.lean:76`).
  - `LeanAtlas/Compass/Main.lean:105` tells users to set `main_theorem = true` in `lean-atlas.toml`, which `Config/Parse.lean:63-108` does not support (`isMainTheorem` comes strictly from `@[formalMeta ... mainTheorem]`).
  - `CLAUDE.md:111` cites `lean4:v4.24.0-rc1` while `lean-toolchain:1` pins `lean4:v4.28.0`.
- **Effort Estimate:** **`S`** to borrow and generalize Lean Compass + 8-kind edge slicing + 3-axis fail-closed epistemic metadata + layout/filter utilities into our harness (or `S` to patch constructor traversal and invoke `atlas graph-data` as an optional Lean 4 extractor).

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Forking (Not Recommended as Harness Backbone — `L` for full workbench, `S` for Lean-only extractor fork):**
  - *Exact files to touch for a hardened Lean 4 extractor fork (`S`, low rebase risk given research-prototype status in `README.md:214`):*
    - `LeanAtlas/Deps/Core.lean:119-135` — iterate `InductiveVal.ctors` (`env.find? ctor`) to capture constructor/structure-field type dependencies for `.inductInfo`, closing the review-cone soundness gap; also inspect `.opaqueInfo` if included.
    - `LeanAtlas/GraphData/Core.lean:54-63,117-127` & `LeanAtlas/Compass/Main.lean:18-19` — add distinct `*_to_axiom` edge kinds (or union `collectAxiomsPartition` into `Compass/Main.lean`) so proof-embedded custom axioms never disappear from CLI Compass counts; replace $O(N^2)$ `.toArray.find?` attribute lookups with `NameMap` indexing.
    - `web/components/graph/GraphCanvas.tsx:597-604`, `web/hooks/useLayoutManager.ts:52`, `web/hooks/useSourceCode.ts:77-81`, and `web/app/api/review/route.ts:103-159` — fix review-target badge, zero-sink initial layout, double-fetch, and replace `±15`-line regex editing with declaration-range AST/span-bounded editing.
    - `web/src/AtlasViewer.tsx:75-89` — wire actual `<GraphCanvas>` props if embedding as a React package.
  - *Why not fork as our harness backbone:* Zero agent/MCP/ACP runtime, zero simulation/HPC/chat infrastructure, and single-pane viewer UI would force an `L`/`XL` rewrite.

- **If Extending / Composing Today:**
  - **Available Seams:** Invoke `lake exe atlas graph-data --output <path> --pretty` (or `atlas compass` / `atlas deps`) from any Lean 4 verification sub-project using zero-config `lakefile` detection (`LeanAtlas/Config/Lakefile.lean`) and consume its clean, layout-free JSON DAG inside our harness's own knowledge-graph viewer or MCP tool.
  - **Blocked Without Forking:** Cannot embed `<AtlasViewer />` (`web/src/AtlasViewer.tsx:75-89` is an empty stub), cannot plug custom physics node/edge schemas (runs, plots, SymPy derivations) into the Next.js UI, and cannot trust CLI Compass review cones on structure/inductive-heavy formalizations until `Deps/Core.lean:119-135` traverses constructors.

- **Best Modules / Patterns to Steal (Primary Value — `BORROW MODULE / PATTERN`):**
  1. **Lean Compass Edge-Stratified Review-Cone Slicing (`LeanAtlas/Deps/Core.lean:107-135`, `LeanAtlas/GraphData/Core.lean:54-63,117-127`, `LeanAtlas/Compass/Main.lean:18-19`, `web/lib/dependencies.ts:68-100`):** Generalize the `{statement/spec, proof/impl}` edge asymmetry to physics research graphs — prune machine-verified derivation/numerical-implementation subgraphs while keeping physical assumptions, model definitions, observable definitions, approximations, and custom axioms in the human physicist's review cone.
  2. **3-Axis Orthogonal Epistemic Metadata + Fail-Closed Verification Gates (`LeanAtlas/Metadata/Core.lean:23-173`, `LeanAtlas/Metadata/Attribute/ProofProgress.lean:94-101`, `LeanAtlas/Metadata/Linter.lean:112-186`):** Separate *semantic confidence* (human/AI belief that a statement matches the intended physics) from *verification completeness* (proof/convergence status) and *definition readiness*, backed by deterministic fail-closed checks (rejecting `complete` when `sorry`/unconverged checks remain) instead of prose rules.
  3. **Transitive Non-Standard Axiom Partitioning (`LeanAtlas/GraphData/Core.lean:136-170`, `web/components/graph/NodeDetail.tsx:481-543`):** Automatically separate benign baseline assumptions (`propext`, `Quot.sound`, `Classical.choice`) from custom/project-specific assumptions — directly analogous to surfacing hidden physical approximations (e.g., RWA, Markovian, perturbative truncation) on every top-level claim card.
  4. **Layout-Free Semantic JSON + Pure TS Composable Filter & Viewport-Fit Pipeline (`LeanAtlas/GraphData/Json.lean:28-99`, `web/lib/graphFilterPredicates.ts:12-176`, `web/lib/layout.ts:35-225`, `web/hooks/useViewportNavigation.ts:21-39`):** Clean MIT-licensed reference implementation for deterministic Dagre layout with FNV-1a jitter, aspect-ratio viewport stretching, unmeasured-node-safe `getNodesBounds` fitView (`GraphCanvas.tsx:366-398`), and smooth midpoint half-focus navigation.
