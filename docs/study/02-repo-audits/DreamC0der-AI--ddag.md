# Repo Audit: `DreamC0der-AI/ddag`

- **URL:** https://github.com/DreamC0der-AI/ddag
- **Audited Commit:** `009038d` (`2026-10-08`) · **Stars (Phase 1 baseline):** `4★` · **Verified License (in `LICENSE` & `plugin/LICENSE`):** `MIT` (`Copyright (c) 2026 dream coder`; all bundled/runtime direct dependencies are MIT/ISC: `@modelcontextprotocol/sdk`, `@xyflow/react`, `3d-force-graph`, `three`, `react`, `react-dom`, `zod`, `d3-force`; `lightningcss` MPL-2.0 is Vite build-time only)
- **Track / Archetype:** `Tier-2` — `Tier-2: Side-Chat Tree & Epistemic Graph Modules`
- **Primary Stack:** TypeScript (`^7.0.2`, Node.js `>=22`, ESM, Vite 8 single-file bundles), `@modelcontextprotocol/sdk` (`^1.30.0`) + `zod` (`^4.6.2`) stdio MCP server, stdlib `node:http` read-only dashboard server, React 19 + `@xyflow/react` + `d3-force` (2D UI), vanilla JS + `three` + `3d-force-graph` (3D WebGL UI), Vitest + `fast-check` property tests
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S`

---

## 1. Executive Verdict

`DreamC0der-AI/ddag` ("Decompose DAG", v0.4.1, ~11,938 LOC production `src/` incl. CSS/JS + 36 Vitest test suites / 5,125 LOC) is a formally engineered, MIT-licensed **bottom-up claim-verification MCP server** (29 stdio tools) paired with a detached localhost live dashboard (2D React Flow + 3D Three.js). Its core strength is an unusually crisp, zero-dependency deterministic DAG state machine (`src/kernel/`) backed by `fast-check` property tests and a constructive reachability synthesizer (`src/theory/`), layered cleanly under an append-only event-sourced chain (`src/chain/`) with SHA-256 content-hash `Fingerprint` auto-`Restore` cascades, exact simulation-based `rankFrontier()` lookahead, version-rolled archive checkpoints, virtual-project multi-target cones, `PIN-2`/`PIN-3` leaf-vs-group artifact staleness auditing with git hunk function context, and explicit `round_record`/`carry` staleness amortization.

For a physics auto-research harness, however, `ddag` hits clear domain and engineering walls: its kernel admits only bare untyped `part-of` edges and ternary verdicts (`valid`/`invalid`/`pending` — no `Assumes`/`Refutes`/`Approximates` semantics, tolerances, regimes, or Lean/SymPy/LaTeX grounding); its provenance hasher reads entire files synchronously into RAM via `readFileSync` on every MCP mutation/standing check (`src/mcp/provenance.ts:21-23`, `src/mcp/store.ts:507-510,536`) and silently truncates directory hashes at 500 files, making it unsuitable for large HDF5/NPZ simulation artifacts; its dashboard is read-only, localhost-bound (`127.0.0.1`), lacks Markdown/LaTeX rendering or editor path links, and polls full JSON chains every 1.5 s; and source inspection caught concrete multi-session/segmentation bugs (`ev.round` dropped on fast-forward in `src/mcp/store.ts:310`, `eventsOf()` base-offset bug after version roll in `src/chain/reader.ts:303`, and cross-segment `issue-closed` drops in `src/chain/reader.ts:60-74`). **Recommendation:** Do **not** fork as a harness backbone; **borrow its MIT-licensed TypeScript kernel, event-sourced chain/checkpoint/target layers, hardened provenance/locking primitives, and zero-crossing radial layout** into our harness's epistemic graph module (effort `S`), while optionally composing the stock `@dreamc0der/ddag` MCP server as an immediate code-audit gate in existing MCP agents once the 2–3 one-line bugs are patched.

---

## 2. Verified Architecture & Code Map

### Directory Layout
```text
DreamC0der-AI/ddag/
├── LICENSE                          # MIT License (Copyright 2026 dream coder)
├── package.json                     # @dreamc0der/ddag v0.4.1, Node >=22, bins: ddag & ddag-dashboard
├── DESIGN.md / DOCTRINE.md / ALGORITHMS.md  # Formal kernel spec, operational doctrine, algorithm proofs
├── vite.config.ts / vite.mcp.config.ts / vite.dashboard.config.ts  # Bundles self-contained ESM bins + SPA
├── index.html / graph3d.html        # 2D React Flow app shell and standalone 3D Three.js page
├── plugin/                          # Claude Code plugin wrapper (.claude-plugin/plugin.json, .mcp.json)
├── bench/                           # Black-box stdio MCP mechanism benchmarks + Claude outcome harness
└── src/
    ├── kernel/                      # Pure zero-dep deterministic DAG state machine (~661 LOC + 9 tests)
    │   ├── types.ts                 # NodeId, Verdict, Fingerprint, DagNode, Op (6 atoms), Snapshot
    │   ├── graph.ts                 # Graph class: atomic apply(), canReach(), dropPass(), propagateSolid()
    │   ├── actions.ts               # frontier(), enabledActions() (duality-tested vs Graph.apply)
    │   ├── ordering.ts              # rankFrontier() exact clone-simulation yield lookahead
    │   ├── hash.ts                  # Pure-JS FIPS 180-4 SHA-256 (deterministic in Node & browser)
    │   └── serialize.ts             # JSON snapshot round-trip
    ├── chain/                       # Pure event-sourced journal & views (~1,750 LOC + 13 tests)
    │   ├── chain.ts                 # EventChain, ChainEvent, IssueOp/VersionOp/RoundOp/CarryOp/TagOp, replay()
    │   ├── epistemic.ts             # Composite ops: reverify, refute, restructure, revert, discard, substitute, merge
    │   ├── claim.ts                 # "claim\nVerify: criterion" parser/composer (fingerprinted together)
    │   ├── diff.ts                  # SnapshotDiff + computeSolid()
    │   ├── explain.ts               # Causal event narrator (T1/T2/T3, Restore, I3 drop, frontier delta)
    │   ├── issues.ts                # Issue lifecycle view + report formatter
    │   ├── versions.ts              # Version mark view (reads standing from chain at seq, never stored)
    │   ├── pins.ts                  # lastPin() / lastPinnedPaths() resolving verify + carry + checkpoint
    │   ├── tags.ts                  # Arc tags view (strong/weak + arbitrary labels; die on unlink/drop)
    │   ├── targets.ts               # Virtual _project root, coneOf(), homesOf(), migrateToProject()
    │   ├── segments.ts              # nodeMemos(), checkpointOf(), nextSegment() for version-rolled archives
    │   ├── reader.ts                # Per-claim causal projection nodeIndex(), renderNodeChain(), eventsOf()
    │   └── notation.ts              # Full & compact op notation
    ├── mcp/                         # Node fs/git/MCP stdio server shell (~2,578 LOC + 8 tests)
    │   ├── main.ts                  # CLI entrypoint
    │   ├── server.ts                # 29 Zod-typed MCP tools, INSTRUCTIONS doctrine, ensureDashboard() spawn
    │   ├── store.ts                 # McpStore: file-locked RMW, tail fast-forward, target scoping, audit/why/carry
    │   ├── provenance.ts            # SHA-256 file/dir hashing, gitState(), PIN-2/PIN-3, diffSincePin(), auditChain()
    │   ├── lock.ts                  # Cross-process O_EXCL lock file + stale-mtime reclaim + atomic temp-rename write
    │   ├── containment.ts           # Realpath symlink-safe workspace containment (SEC-CONT-3)
    │   ├── folder.ts                # .ddag/chain.json + archive/NNN-<ver>.json rolling & legacy ddag.json migration
    │   └── registry.ts              # ~/.ddag/projects.json locked registry (DDAG_HOME override)
    ├── dashboard/                   # Detached read-only localhost HTTP server (~285 LOC + 2 tests)
    │   ├── main.ts                  # Port env entrypoint (default 5199, staticDir dist/dashboard)
    │   └── server.ts                # /api/projects, /api/chain/:p, /api/audit/:p, /api/graph/:p, DELETE missing
    ├── playground/                  # 2D React 19 + React Flow dashboard + sandbox (~4,360 LOC + 1 test)
    │   ├── App.tsx                  # Home registry, Workbench (Issues, Graph, Detail/Timeline, Ops, ActionLog)
    │   ├── GraphCanvas.tsx          # React Flow controlled canvas, FloatingEdge, badges, ephemeral drag pins
    │   ├── layout.ts                # Depth-ring d3-force + arcRepel obstacle force + deterministic settle()
    │   └── store.ts                 # SimStore (useSyncExternalStore, 1.5s/5s polling, timelineOf, random stepper)
    ├── graph3d/                     # 3D WebGL viewer (~1,625 LOC)
    │   ├── flat.ts                  # Server-side FlatGraph projection (one target cone + arc tags)
    │   └── main.js                  # Three.js + 3d-force-graph + UnrealBloomPass + lineage flow + pick/lock UI
    └── theory/                      # Executable formal verification suite (~650 LOC + 4 tests)
        ├── checklist.ts             # Reachability invariants R1–R6 checker
        ├── explorer.ts              # Bounded exhaustive state-space BFS explorer
        └── synth.ts                 # Constructive history synthesizer (proves R1–R6 sufficiency)
```

### Subsystem Citations
- **Core Graph Kernel:** `src/kernel/graph.ts:21-370` (6 atomic ops `opAdd`/`opLink`/`opUnlink`/`opMutate`/`opVerify`/`opDoubt` at `102-190`, DFS `canReach` at `208-223`, BFS `dropPass` at `226-251`, `fingerprintMatches` at `264-274`, eager `Restore` cascade in `propagateSolid` at `287-308`, topological `fromSnapshot` validation at `313-363`); `src/kernel/ordering.ts:44-71` (`rankFrontier`).
- **Storage, Event Chain & Segmentation:** `src/chain/chain.ts:16-451` (`ChainEvent`, `ChainOp`, `Checkpoint`, `EventChain.dispatch`/`replay`); `src/chain/segments.ts:24-88` (`nodeMemos`, `checkpointOf`, `nextSegment`); `src/mcp/folder.ts:14-120` (`.ddag/chain.json`, `.ddag/archive/NNN-<ver>.json`, `migrateToFolder`); `src/mcp/lock.ts:23-72` (`withFileLock`, `atomicWrite`); `src/mcp/registry.ts:29-104` (`~/.ddag/projects.json`).
- **Provenance & Code-Drift Auditing:** `src/mcp/provenance.ts:18-62` (`hashPath`, `SKIP_DIRS`, `MAX_DIR_FILES = 500`), `146-176` (`citedPaths`), `200-268` (`collectProvenance`, `PIN-2`/`PIN-3`), `388-448` (`diffSincePin` with custom `TS_XFUNCNAME`/`SWIFT_XFUNCNAME` git attributes), `454-523` (`auditChain`, `SHARED_PIN_MIN = 3`).
- **Agent Protocol (MCP Server):** `src/mcp/server.ts:24-59` (`INSTRUCTIONS`), `86-767` (`buildServer` registering 29 Zod-validated tools with MCP annotations), `769-815` (`StdioServerTransport` + detached `ensureDashboard()` auto-spawn); `src/mcp/store.ts:25-901` (`McpStore`).
- **Dashboard Server & Dual UI:** `src/dashboard/server.ts:53-59` (10 s TTL audit cache), `139-262` (`sameLoopbackOrigin`, read-only GET routes + missing-only `DELETE`, hardcoded `127.0.0.1` listen); `src/playground/layout.ts:106-325` (`arcRepel`, `settle`, `forceLayout`, `layoutDefects`); `src/playground/GraphCanvas.tsx:44-295`; `src/playground/App.tsx:10-1139`; `src/graph3d/flat.ts:26-49` & `src/graph3d/main.js:43-1262`.
- **Formal Theory & Benchmarks:** `src/theory/checklist.ts:1-45` (R1–R6), `src/theory/synth.ts:43-283` (constructive pass1/pass2 history builder); `bench/harness/outcome.mjs:1-60` (headless `claude -p` outcome runner, currently zero admitted cases per `bench/README.md:65`).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | `N/A` | Single-purpose MCP verification server (`src/mcp/server.ts:769-791`); runs zero LLMs or agent runtimes in `src/`. Speaks standard stdio MCP usable by any MCP client (`plugin/.mcp.json:1-11`); only the offline `bench/harness/outcome.mjs:1-50` benchmark invokes `claude -p`. |
| **#2 Physics Sim Tracker** | `N/A` | Out of scope: no simulation launcher, sweep manager, convergence/tolerance tracker, or observable plotting. Verdicts are strictly ternary (`valid`/`invalid`/`pending`, `src/kernel/types.ts:3`). |
| **#3 Subagents Tracker** | `N/A` | Out of scope: does not spawn, track, or reap subagents, git worktrees, or process groups. Notably supports multi-session concurrency via `O_EXCL` locks + tail replay (`src/mcp/lock.ts:23-65`, `src/mcp/store.ts:285-319`) and nudges against fixer self-verification (`selfFixNudge`, `src/mcp/store.ts:449-467`). |
| **#4 Side-Chat Tree** | `N/A` | Out of scope: no conversational UI, message tree/DAG, session forking, or LLM prompt-cache builder. |
| **#5 Explorer & Multi-Media** | `N/A` | Out of scope: no workspace file tree, code/LaTeX/Lean editor, or plot/PDF/HDF5/NPZ/Parquet viewer; artifacts appear only as path strings, SHA-256 hashes, and git line-count/hunk summaries (`src/mcp/provenance.ts:333-341`). |
| **#6 Logical Knowledge Graph** | `4` | Formally verified pure deterministic DAG kernel with bottom-up verification gates, SHA-256 content-hash `Fingerprint` auto-`Restore` cascade, exact simulation `rankFrontier()`, and R1–R6 constructive reachability proofs (`src/kernel/graph.ts:160-308`, `src/kernel/ordering.ts:44-71`, `src/theory/synth.ts:43-283`); layout-free replayable event chain with version-rolled checkpoints, virtual-project multi-target cones, leaf-vs-group artifact staleness auditing, `round_record`/`carry`, and causal `why` slicing (`src/chain/segments.ts:24-88`, `src/chain/targets.ts:16-109`, `src/mcp/provenance.ts:200-268`, `src/mcp/store.ts:653-775`). Held from `5` by untyped single-relation `part-of` kernel (`src/chain/tags.ts:7-8`), single-line minified `.ddag/chain.json` hostile to `git diff` (`src/mcp/store.ts:273`), sync full-file hashing (`src/mcp/provenance.ts:22`), and verified bugs in `eventsOf()` (`src/chain/reader.ts:303`), `refresh()` (`src/mcp/store.ts:310`), and `nodeIndex()` (`src/chain/reader.ts:60-74`). |
| **#7 File Org & Safe GC** | `N/A` | Out of scope: does not organize or prune user workspace trees, build directories, or worktrees; manages only its own `.ddag/` folder and `~/.ddag/projects.json` (`src/mcp/folder.ts:14-120`, `src/mcp/registry.ts:29-104`). |
| **#8 Physics-Specific (#8a–#8i)** | `2` | Delivers one strong scientific-method pillar: pre-registered falsifiable `Verify:` criteria fingerprinted with claims (`src/chain/claim.ts:1-31`), first-class negative results (`verify=invalid`, `refute`, `discard`, `issue_open`), and independent re-verifier protocol checks (`src/mcp/store.ts:449-467`). Zero physics-domain primitives: no numerical tolerance/convergence checks, no Lean/SymPy/CAS grounding, no LaTeX/KaTeX rendering, no `.tex`/`.lean`/`.jl`/`.f90` git diff drivers (`src/mcp/provenance.ts:397-402`), sync `readFileSync` OOMs on large HDF5/NPZ binaries (`src/mcp/provenance.ts:22`), and zero Zotero/arXiv or HPC/Slurm hooks. |
| **A1 Frontend UI/UX & Workbench Polish** | `3` | Strong dual visualization: 2D React Flow with zero-defect radial depth-ring `d3-force` + `arcRepel` + `settle()` layout (`src/playground/layout.ts:106-325`, verified by `layout.test.ts:36-39`), collapsible Issues pane, resizable sidebar (`localStorage`), clickable per-claim Timeline cross-linked to ActionLog flash (`src/playground/App.tsx:138-278,619-630,988-1011`), and rich 3D Three.js lineage/pick/lock explorer with screen-space label decluttering & GPU telemetry (`src/graph3d/main.js:1090-1158`). Held from `4` by read-only scope, no split/pop-out panes, unclickable artifact paths (no reveal/copy/open), raw `<pre>` text with zero Markdown/LaTeX rendering (`App.tsx:128,564`), 1.5 s full-chain HTTP polling (`src/playground/store.ts:641-656`), and 2D UI omitting `carried`/`tagged` timeline rows and arc weights (`src/playground/store.ts:422-465`, `GraphCanvas.tsx:229-239`). |
| **A2 Remote Control (`C → A → B`)** | `1` | Detached headless dashboard daemon (`ensureDashboard`, `src/mcp/server.ts:799-815`) persists across agent sessions, allowing read-only viewing via manual SSH port forwarding. However, `src/dashboard/main.ts:15` and `src/dashboard/server.ts:260` hard-code `127.0.0.1` with no `HOST` override, zero auth/TLS, zero WebSocket/SSE push, stdio-only MCP transport, and zero remote compute or Slurm/SSH dispatch. |
| **A3 Forkability & Rebase Cost** | `4` | Exemplary layered TypeScript architecture separating zero-dep pure `src/kernel/` (~661 LOC) and `src/chain/` (~1,750 LOC) from Node/MCP (`src/mcp/`) and UI (`src/playground/`, `src/graph3d/`), backed by 36 Vitest suites (~5,125 LOC) including `fast-check` property tests and security tests (`src/kernel/__tests__/invariants.prop.test.ts`, `src/mcp/__tests__/security.test.ts`). Minor friction from 1,262-LOC untyped vanilla JS `src/graph3d/main.js`, 1,139-LOC single-file `src/playground/App.tsx`, and `"typescript": "^7.0.2"` (`package.json:72`). |
| **A4 Plugin / Extension Surface** | `3` | Clean 29-tool Zod-typed stdio MCP surface with MCP tool annotations (`src/mcp/server.ts:111-764`), Claude Code plugin manifest (`plugin/.claude-plugin/plugin.json`), read-only JSON HTTP API (`/api/projects`, `/api/chain/:p`, `/api/audit/:p`, `/api/graph/:p` in `src/dashboard/server.ts:169-218`), `DDAG_HOME`/`DDAG_FILE`/`PORT`/`DDAG_NO_DASHBOARD` env hooks, and open arc tag strings (`src/chain/tags.ts:22`). Lacks npm library exports (`package.json:35-42` ships CLI bundles only), MCP Resources/Prompts/HTTP transport, and external verification/lifecycle plugin hooks. |
| **A5 License & Packaging** | `4` | Clean permissive **MIT** license (`LICENSE:1-21`, `plugin/LICENSE:1-21`, `package.json:17`) with 100% MIT/ISC bundled runtime deps (zero watermark/copyleft traps; React Flow default attribution badge only), zero-runtime-dep single-file ESM npm package (`@dreamc0der/ddag@0.4.1`) with CI trusted-publishing provenance, and auto-migrating storage. Held from `5` by solo-author / `4★` maturity bus factor, Node `>=22` floor, stale `0.1.0` MCP server version string (`src/mcp/server.ts:89`), and outdated `./ddag.json` note in `plugin/README.md:4`. |
| **A6 Safety & Data-Loss Invariants** | `4` | Strong security/safety engineering backed by dedicated security tests (`src/mcp/__tests__/security.test.ts:15-150`, `src/dashboard/__tests__/security.test.ts`): fail-closed corrupt-chain guard (`SEC-CHAIN-1`, `src/mcp/store.ts:238-260`), realpath symlink containment (`SEC-CONT-2/3`, `SEC-PIN-1`, `SEC-STATIC-1` in `containment.ts:13-35`, `provenance.ts:82-90,300-313`, `dashboard/server.ts:224-234`), git option-injection defenses (`SEC-GIT-1/2`, `provenance.ts:404-432`), atomic temp-rename writes + `O_EXCL` locks (`lock.ts:23-72`), non-destructive legacy migration (`folder.ts:61-90`), and loopback CSRF/DNS-rebinding check (`dashboard/server.ts:139-144`). Held from `5` by `refresh()` dropping `ev.round` (`store.ts:310`), `eventsOf()` post-roll crash (`reader.ts:303`), unbacked `graph_new` overwrite (`store.ts:342-350`), `roundRecord` TOCTOU (`store.ts:712-725`), 10 s mtime lock-reclaim without PID liveness check (`lock.ts:37-39`), and sync `readFileSync` / unbounded `execFileSync`. |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model & Graph Schema (`#2, #6`)
- **Pure Deterministic Bottom-Up DAG Kernel (`src/kernel/graph.ts:21-370`):**
  - Supports general multi-parent, multi-child DAGs via `add` and `link` (not tied to Git branches or a single `parent_id`), with iterative DFS cycle rejection (`canReach`, `graph.ts:208-223`) and a sole-sink root survival rule (`dropPass`, `graph.ts:226-251`: unlinking an arc automatically cascades removal of nodes that lose all paths to `root`, leaving shared survivors intact).
  - Bottom-up gate: `opVerify` (`graph.ts:160-177`) refuses any judgment unless every predecessor is `solid` (`verdict === 'valid' ∧ all preds solid`).
  - **Content-Hash `Fingerprint` & Eager `Restore` Cascade (`types.ts:6-9`, `graph.ts:169-173,264-308`):** A valid verification stores `{ ownHash: sha256(content), preds: { [p]: sha256(p.content) } }` using pure-JS SHA-256 (`src/kernel/hash.ts:21-87`). Structural edits (`add`/`link`/`unlink`) or an ancestor losing solidity reset `valid → pending` while *preserving* `fingerprint`; once predecessors turn solid again with matching content hashes, `propagateSolid()` automatically heals the node back to `valid` (`graph.ts:294-296`). By contrast, `doubt` explicitly erases `fingerprint = null` (`graph.ts:185`), forcing genuine re-examination.
  - **Formal Reachability Verification (`src/theory/`):** `checklist.ts:1-45` encodes six executable invariants (R1–R6, including R6 record-order acyclicity); `explorer.ts` exhaustively checks bounded state spaces; `synth.ts:43-283` constructively synthesizes a legal genesis-to-target op sequence for any witnessed R1–R6 snapshot.
- **Event Sourcing, Multi-Target Cones & Segmentation (`src/chain/`):**
  - `EventChain` (`src/chain/chain.ts:223-451`) wraps `Graph` in an append-only event log (`seq`, `prev`, `op`, `via`, `evidence`, `provenance`, `round`) plus inert record ops (`issue`, `version`, `round`, `carry`, `tag`). `version_mark` on a `.ddag/` folder seals the current segment into `.ddag/archive/NNN-<ver>.json` and starts `.ddag/chain.json` from a `Checkpoint` carrying graph snapshot, `NodeMemo`s, issues, versions, rounds, node `homes`, and arc `tags` (`src/chain/segments.ts:24-88`, `src/mcp/folder.ts:44-52`).
  - **Multi-target trick (`src/chain/targets.ts:16-109`):** Inserts a hidden kernel root `_project` whose direct predecessors are independent targets (main build + sub-targets like `publish`), preserving the kernel's sole-sink invariant without kernel changes; each node has a derived `home` target where alone it can be judged (`McpStore.notHome`, `src/mcp/store.ts:136-144`).
  - **Layout 100% Decoupled from Content:** Zero `(x, y)` coordinates exist in `Snapshot` (`src/kernel/types.ts:35-39`) or `ChainDump` (`src/chain/chain.ts:210-215`). However, chain persistence writes **minified single-line JSON** (`JSON.stringify(...)` with no indentation in `src/mcp/store.ts:267,273` and `src/mcp/folder.ts:49,80,87`, unlike `src/mcp/registry.ts:102` which uses `JSON.stringify(..., null, 2)`), making `.ddag/chain.json` noisy in `git diff` and painful to merge manually despite README recommending committing it (`README.md:308-309`).
- **Concrete Verified Bugs in Chain / Store Logic:**
  1. **Multi-session `ev.round` data loss (`src/mcp/store.ts:310`):** `refresh()` fast-forwards foreign events via `this.chain.dispatch(ev.op, ev.via, ev.evidence, ev.provenance)` — omitting the 5th argument `ev.round` (compare `EventChain.replay` at `src/chain/chain.ts:446`). When Session A catches up on Session B's round-citing `verify`/`reverify`/`refute` and then writes any new event, `this.save()` permanently strips `round` from Session B's event on disk (and breaks `prefixMatches` on Session B's next tick).
  2. **Post-segment-roll crash/corruption in `eventsOf()` (`src/chain/reader.ts:298-304`, called by `src/mcp/store.ts:641`):** `eventsOf` collects absolute `e.seq` values (`base + i + 1`) and maps them via `events[s - 1]!` instead of `chain.eventAt(s)!` (`src/chain/chain.ts:253-255`). After the first `version_mark` rolls the chain (`chain.base > 0`), `graph_history { cone: true }` returns `undefined` entries (crashing `e.seq` filtering/rendering) or completely wrong events.
  3. **Cross-segment `issue-closed` omission (`src/chain/reader.ts:60-74`):** `nodeIndex()` initializes an empty `issueNode = new Map<string, NodeId>()` without seeding from `chain.checkpoint?.issues`. Any issue opened before a version roll and closed after is silently dropped from its claim's `graph_history { node }` and dashboard timeline.
  4. **`roundRecord()` TOCTOU race (`src/mcp/store.ts:712-725`):** `planCarry()` hashes files and computes `CarryOp` *before* acquiring `withFileLock()` inside `this.perform()`. Concurrent modifications between lines 717 and 720 are missed by the carry plan (though `recordCarry` at `src/chain/chain.ts:336-349` still validates node existence/validity inside the lock).
  5. **Untyped edges & inert weights (`src/chain/tags.ts:7-11`):** Kernel arcs mean only `part-of`; `tag` (`strong`/`weak`/custom) is purely cosmetic to the kernel — a `weak` part still blocks `verify` and triggers full `valid → pending` invalidation identically to a `strong` part.

### Probe 2 — Run Cards & Metric Coupling (`#2, #8a`)
- Not a simulation runner (`#2 = N/A`). Claims carry free-text `claim` + `Verify: <criterion>` (`src/chain/claim.ts:12-31`), and judgments are binary (`valid` / `invalid`, `src/kernel/types.ts:24`) with unstructured text `evidence`.
- There are no structured parameter cards, tolerance bands, regime coverage tables, or observable plots.
- Notably, the separate `bench/` harness (`bench/README.md:1-103`, `bench/results/mechanism/0.4.1.json`) demonstrates disciplined regression engineering (scripted black-box stdio MCP mechanism benchmarks with a case-hash comparability guard and budget-capped outcome runner `bench/harness/outcome.mjs:31-36`, though no outcome cases are admitted yet).

### Probe 3 — Chat Tree & Prompt Builder (`#4`)
- Out of scope (`#4 = N/A`): zero conversational history, chat branching, or LLM prompt assembly.
- Context-budget discipline in MCP replies is nonetheless notable: `graph_state` defaults to one-line summaries with only frontier nodes expanded (`src/mcp/store.ts:550-619`), `perform()` stops quoting caller-supplied `verify` evidence back (`src/mcp/store.ts:401`), and `graph_history { node }` / `why` collapse repeated re-anchoring noise (`src/chain/reader.ts:157-273`), reducing scripted session reply volume from 40.3 KB (0.3.2) to 12.3 KB (0.4.1) (`README.md:54-60`).

### Probe 4 — Agent Protocol & Subagent Lifecycle (`#1, #3`)
- **MCP Integration (`src/mcp/server.ts:86-791`):** Exposes 29 Zod-schema tools over `StdioServerTransport` (`add`, `link`, `tag`, `unlink`, `mutate`, `verify`, `refute`, `restructure`, `reverify`, `doubt`, `revert`, `discard`, `substitute`, `merge`, `graph_state`, `graph_audit`, `issue_open`, `issue_close`, `issue_list`, `version_mark`, `version_list`, `graph_history`, `why`, `round_record`, `graph_open`, `target_new`, `target_switch`, `target_list`, `graph_new`), embedding the full verification doctrine in `McpServer` `instructions` (`server.ts:24-59`). Ships a Claude Code plugin manifest (`plugin/.claude-plugin/plugin.json`, `plugin/.mcp.json`), but `src/mcp/` itself has zero Claude-specific code and works with any stdio MCP client.
- **Multi-Session Coordination & Anti-Self-Verification:**
  - Concurrent agent sessions in one folder serialize read-modify-write via `withFileLock()` (`src/mcp/lock.ts:23-65`, `O_EXCL` `.chain.json.lock`, 25 ms `Atomics.wait` spin, 5 s timeout) and fast-forward via `refresh()` (`src/mcp/store.ts:285-319`, subject to the `ev.round` bug at line 310).
  - `selfFixNudge()` (`src/mcp/store.ts:449-467`) tracks issue keys closed by the current MCP process (`closedHere` map) and appends a protocol warning if the same process attempts to `verify`/`reverify` the corresponding claim — an elegant lightweight nudge toward independent subagent re-verification, though strictly in-memory per process (resets on reconnect, never hard-blocks).
- **No Subagent/Worktree Runtime:** Does not spawn subagents, manage git worktrees, track remote-compute waits, or reap process groups (`#1, #3 = N/A`). Note `ensureDashboard()` (`src/mcp/server.ts:799-815`) spawns a single detached `ddag-dashboard.mjs` via `child.unref()` (guarded by a TCP probe to `127.0.0.1:PORT`, opt-out via `DDAG_NO_DASHBOARD=1`).

### Probe 5 — Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **2D Dashboard (`src/playground/`):**
  - **Zero-Defect Radial Depth-Ring Layout (`src/playground/layout.ts:28-325`):** Places `root` at center, assigns `depth(n)` = longest path to root, seeds sectors proportionally by leaf count (`sectorAngles`, `65-94`), runs 300 ticks of `d3-force` (`forceRadial` + `forceLink` + `forceManyBody` + `forceCollide` + custom **`arcRepel` obstacle force** pushing nodes off foreign edges at `106-144`), followed by a deterministic 60-pass `settle()` post-pass (`151-207`). Verified by `layoutDefects()` (`294-325`) asserting zero arc-through-node crossings and zero node overlaps on a 58-claim real DAG (`src/playground/__tests__/layout.test.ts:36-39`). Dragging pins a node in-memory (`pinnedRef`); double-click releases it (`GraphCanvas.tsx:280-287`).
  - **Workbench Chrome (`src/playground/App.tsx:1033-1139`):** Fixed 3-pane layout — collapsible left `IssuePane` (`localStorage` persisted, all/open/closed filter, "ready to re-verify" badge), center `GraphCanvas` + bottom `DetailPanel` (`claim`, `verify by`, `because`, expandable `JudgedLine` + `round` box, collapsible per-claim `Timeline` whose `#seq` buttons scroll and flash the corresponding row in `ActionLog` at `App.tsx:619-630`), and pointer-resizable right sidebar (`SidebarResizer`, `App.tsx:988-1011`) with `OperationsPanel` + compact/verbose `ActionLog`.
- **3D WebGL Explorer (`src/graph3d/main.js:1-1262`, `graph3d.html:1-115`):**
  - Dedicated `/p/<name>/3d` route backed by server-side `flatGraph()` (`src/graph3d/flat.ts:26-49`) so `three.js` stays out of the 2D bundle (`vite.config.ts:7-8`).
  - Supports `shells`/`layers`/`free` 3D layouts, color by `branch`/`depth`/`verdict`, `strong`/`weak` link brightness + directional particles (`main.js:125,270-281`), screen-space priority label decluttering (`declutter()`, `1090-1103`), floating/dockable resizable `Lineage` SVG flow panel with `Pick set` & `Lock set`, keyboard search (`/`), quality presets (`standard`/`high`/`ultra` MSAA), and live GPU MB/FPS readout (`1134-1158`). All dynamic strings in `innerHTML` are escaped via `esc()` (`main.js:9`).
- **Concrete UI/UX Gaps & Drift Bugs:**
  - Strictly read-only; no split/dockable multi-pane workbench or pop-out windows; zero file-path tracing (artifact paths in `Audit` are plain text, no reveal/copy/open-externally); zero Markdown/LaTeX/KaTeX/code/plot/HDF5 rendering (`issue.detail` and `round.detail` render in raw `<pre>` blocks, `App.tsx:128,564`).
  - **2D UI drift from chain v0.4 features:** `SimStore.timelineOf()` (`src/playground/store.ts:422-465`) omits `case 'carried'` and `case 'tagged'` (silently dropping them from the claim timeline); `SimStore.nodeHistory()` (`store.ts:347-371`) omits `carried` pin labels; `explainEvent()` (`src/chain/explain.ts:52-188`) has no branches for `round`, `carry`, or `tag` (emitting blank explanations in verbose ActionLog); and 2D `GraphCanvas.tsx:229-239` never renders arc tags (`strong`/`weak`).
  - **Polling overhead:** Both 2D (`src/playground/store.ts:641-656`) and 3D (`src/graph3d/main.js:1261`) poll full JSON every 1.5 s (plus 5 s `/api/audit/:p` in 2D), replaying the entire chain client-side on every byte change.

### Probe 6 — Remote Control & HPC Execution (`#2, #8i, A2`)
- **Persistent Local Daemon Only:** `ddag-dashboard.mjs` runs detached (`src/mcp/server.ts:808-809`) and survives agent disconnects, exposing read-only REST routes over `~/.ddag/projects.json`.
- **Hard Remote Walls:** `startDashboard()` defaults `host` to `'127.0.0.1'` (`src/dashboard/server.ts:260`) and `src/dashboard/main.ts:15` never reads a `HOST` env var; `sameLoopbackOrigin()` (`src/dashboard/server.ts:139-144`) rejects non-loopback `Host`/`Origin` on `DELETE`; no authentication, TLS, WebSocket/SSE, or remote HTTP MCP transport; zero SSH/Slurm compute submission, polling, MFA handling, or selective artifact pull-back (`A2 = 1`).

### Probe 7 — Workspace Hygiene, Hooks & Safe Deletion (`#7, A6`)
- **Self-Contained `.ddag/` Hygiene:** Migrates legacy `ddag.json` into `.ddag/chain.json` + `.ddag/archive/NNN-<ver>.json` only after replaying the full legacy file, keeping the untouched original as `.ddag/migrated-ddag.json` (`src/mcp/folder.ts:61-90`). Does not touch user source/data/worktree directories (`#7 = N/A`).
- **Provenance Hashing & Fan-Out Protection (`src/mcp/provenance.ts`):**
  - `PIN-2`/`PIN-3` (`provenance.ts:200-268`): explicit `artifacts` form the exact pin set; claims with parts rest on their parts and **refuse** folder pins (preventing false cascade staleness); `auditChain()` flags files pinned by `>= 3` claims (`SHARED_PIN_MIN = 3`, `provenance.ts:365,503-506`).
  - **Physics Artifact Hazard:** `hashFile()` (`provenance.ts:21-23`) runs `createHash('sha256').update(readFileSync(abs))` synchronously on **every** `standing()` -> `recordNotes()` -> `staleCount()` -> `auditChain()` call (i.e. on *every* mutating MCP tool call at `src/mcp/store.ts:414,507-510,536`, and **twice** per `graph_state` call at `store.ts:562,617`!). Pinning multi-hundred-MB HDF5/NPZ simulation outputs would block the event loop or exceed V8's buffer limit. Meanwhile `MAX_DIR_FILES = 500` (`provenance.ts:19,48`) silently truncates directory hashing without warning.
- **Security & Data-Loss Invariants (`A6`):**
  - **Strong defenses:** fail-closed `broken` latch prevents corrupt chains from ever being overwritten (`SEC-CHAIN-1`, `src/mcp/store.ts:238-260,290-299`); realpath symlink containment in `containment.ts:13-35`, `provenance.ts:82-90,300-313`, and `dashboard/server.ts:224-234`; git option-injection validation (`COMMIT_HASH` regex, `!path.startsWith('-')`, `--end-of-options`, `--`, `mkdtempSync` + `wx` attributes file, `provenance.ts:404-432`); dashboard verifies chain replay before serving raw bytes (`dashboard/server.ts:194-200`) and refuses `DELETE` unless the chain file is already missing on disk (`registry.ts:89-99`).
  - **Remaining safety gaps:** (1) `graph_new` (`src/mcp/store.ts:342-350`) directly overwrites `.ddag/chain.json` without soft-trash/archive backup and leaves stale `.ddag/archive/*.json` behind; (2) `withFileLock()` (`src/mcp/lock.ts:37-39`) reclaims any lock older than 10 s solely by `mtimeMs` without checking PID liveness — a slow directory hash or git diff >10 s risks lock theft; (3) `execFileSync('git', ...)` (`provenance.ts:66,317,428`) has no `timeout` option; (4) `refresh()` strips `ev.round` (`store.ts:310`).

### Probe 8 — Forkability, Extension Surface & Customization Seam (`A3, A4, A5`)
- **Cleanest Seam Is Direct Module Borrowing (`Effort: S`):** `src/kernel/` (6 files, ~661 LOC) and `src/chain/` (13 files, ~1,750 LOC) have **zero external dependencies** and **zero Node `fs` imports** (even SHA-256 is pure JS in `src/kernel/hash.ts`), so they drop cleanly into any TypeScript/Electron/web/Node physics harness or translate straightforwardly to Python/Rust.
- **Extension Without Forking:** Any MCP-compatible agent can connect to `npx -y @dreamc0der/ddag` directly over stdio (`plugin/.mcp.json`), and external UIs can consume the dashboard's read-only JSON endpoints (`/api/projects`, `/api/chain/:p`, `/api/audit/:p`, `/api/graph/:p`). However, `package.json:35-42` publishes only bundled CLI scripts (`dist/ddag-mcp.mjs`, `dist/ddag-dashboard.mjs`), not importable ESM subpaths for `kernel`/`chain`.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Recommended Path: **Borrow Modules / Patterns (`Effort: S`)** (Optional Direct MCP Composition for Code-Only Audits)
Do **not** fork the entire dashboard/MCP app as a harness backbone; instead lift its MIT-licensed core modules into our physics harness's epistemic graph subsystem, and adapt them to typed scientific relations + streaming artifact digests:

1. **Exact Modules Worth Lifting Directly:**
   - **`src/kernel/{types.ts,graph.ts,hash.ts,actions.ts,ordering.ts}` (~650 LOC, zero deps):** Deterministic bottom-up DAG state machine, `Fingerprint` auto-`Restore` cascade, `frontier()`, and exact clone-simulation `rankFrontier()` lookahead. *(Extend `Arc` with typed relations such as `part-of`/`assumes`/`refutes`/`approximates` and extend `Verdict` or attach orthogonal regime/tolerance metadata without breaking kernel determinism.)*
   - **`src/chain/{chain.ts,epistemic.ts,claim.ts,segments.ts,targets.ts,reader.ts,pins.ts,issues.ts,versions.ts}` (~1,500 LOC, zero deps):** Replayable event-sourced journal, composite ops (`reverify`, `refute`, `revert`, `substitute`, `merge`, `restructure`), version-rolled checkpoint archiving, virtual `_project` multi-target cones, and collapsed per-claim causal timelines (`why` / `renderNodeChain`). *(Fix the two one-line bugs on import: use `chain.eventAt(s)!` in `src/chain/reader.ts:303` and seed `issueNode` from `chain.checkpoint?.issues` in `src/chain/reader.ts:60`.)*
   - **`src/mcp/{containment.ts,lock.ts,provenance.ts}` (~630 LOC):** Realpath symlink containment, `O_EXCL` lock + atomic temp-rename write, `PIN-2`/`PIN-3` group-vs-leaf staleness rules, shared-pin fan-out detection, `round_record`/`carry` amortization, and hardened `diffSincePin()`. *(Adapt before physics use: replace `readFileSync` in `provenance.ts:22` with streaming chunked SHA-256 or `(size, mtime, header-hash)` for large HDF5/NPZ/Parquet files, add `.tex`/`.lean`/`.jl`/`.f90` xfuncname rules, move `planCarry()` inside the file lock, add PID liveness + `timeout` on `git` calls, and pretty-print or JSONL-format chain logs for clean `git diff`.)*
   - **`src/playground/layout.ts` (~326 LOC, `d3-force` only):** Deterministic radial depth-ring layout with `arcRepel` obstacle force, `settle()` post-pass, and `layoutDefects()` test oracle — directly reusable in any React Flow / canvas epistemic graph pane.
   - **`src/theory/{checklist.ts,explorer.ts,synth.ts}` (~650 LOC):** Blueprint for formally verifying our own extended physics epistemic state machine (R1–R6 invariants + exhaustive small-scope model checking).

2. **If Using / Extending Stock `@dreamc0der/ddag` Without Forking:**
   - **MCP seam:** Mount `npx -y @dreamc0der/ddag` (with `DDAG_NO_DASHBOARD=1` on headless HPC hosts) in Claude Code / Codex / OpenCode / Gemini CLI to enforce bottom-up code-audit discipline today. Keep pinned `artifacts` strictly to small source/script/LaTeX text files (never multi-GB data binaries).
   - **HTTP read seam:** Query `GET /api/projects`, `/api/chain/:p`, `/api/audit/:p`, `/api/graph/:p` from a local workbench bridge (or over SSH tunnel `ssh -L 5199:127.0.0.1:5199`).

3. **If Applying a Minimal Surgical Fork (Only If Keeping Standalone MCP Server — Rebase Risk: Low):**
   - Fix `src/mcp/store.ts:310` (pass `ev.round` in `refresh()`), `src/chain/reader.ts:303` (`chain.eventAt(s)!`), `src/chain/reader.ts:60` (seed `issueNode` from checkpoint), `src/mcp/store.ts:712-725` (compute `planCarry` under lock), `src/mcp/provenance.ts:21-23` (streaming/size-guarded hashing + `.tex`/`.lean` diff drivers), `src/mcp/store.ts:273` (pretty-printed JSON or JSONL), `src/dashboard/main.ts:12-15` (optional `HOST` + bearer auth), and `src/playground/store.ts:422-465` + `src/chain/explain.ts:52-68` (render `carried`/`tagged`/`round` in 2D UI). Rebase risk is low because `kernel/`, `chain/`, `mcp/`, and `playground/` have minimal cross-coupling.
