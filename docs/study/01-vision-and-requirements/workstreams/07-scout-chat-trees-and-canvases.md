# Workstream 07 — Tree-of-Chats, Branching UI & Visual Knowledge Canvas Discovery Catalog

**Study:** Auto-Research Harness Study — Phase 1 Discovery  
**Scout:** `scout-chat-canvas`  
**Verification Date:** `2026-12-19` (all repository existence, star/fork counts, last push dates, licenses, commit counts, and manifests live-verified via GitHub GraphQL API; **zero repositories cloned in Phase 1**).  
**Primary Target Features:**
- **Feature #4:** Side chat and **tree of side chats** (side chat of a side chat — recursive/nested investigations, text-selection/artifact anchoring, visual DAG/tree navigation, context pruning & distillation back to parent).
- **Feature #6:** **Visual, logical organization of gained knowledge** (numerical plots/data, proven lemmas in TeX/Lean, physical pictures, and claims organized by logical relationships and continuously reorganized as understanding evolves — decoupled from Git ancestry).
- **Cross-Cutting Touchpoints:** Feature #1 (model-agnostic CLI/ACP/MCP), #2 (live numerical plots/notebooks on canvas), #3 (parallel agent canvases), #5 (KaTeX/LaTeX/PDF/Lean/Monaco multimedia previews), #7 (auto-tidying/hygiene), #8 (formal Lean/math verification & literature grounding).

---

## 1. Methodology & Discovery Funnel

1. **Wide-Net Discovery (GitHub + Web/HN/Reddit/arXiv):** Ran 50 targeted GitHub GraphQL searches (topic tags, recency filters `pushed:>2025-06-01`, niche Loom/side-chat/DAG/Discourse/Lean/GraphRAG queries) plus 18 web/HN ("Show HN")/Reddit/arXiv queries and GitHub fork inspections on key upstream repos (`socketteer/loom`, `ericmjl/canvas-chat`, `tldraw/branching-chat-template`, `PatrickMassot/leanblueprint`, `DiscourseGraphs/discourse-graph`, `MetaCorp/obsidian-augmented-canvas`, `Paper-Proof/paperproof`, `DrustZ/GitChat`).
2. **Deduplication & Triage:** Screened **808 unique verified GitHub repositories** down to **150 deeply inspected repositories**, fetching live `README.md`, `package.json` / `pyproject.toml` / `Cargo.toml`, top-level file trees, and default-branch commit counts via GitHub GraphQL. Dropped empty/stub repos (e.g., `secretLjp/dsh-weave`, 1 commit / empty tree).
3. **Final Verified Catalog:** **149 verified open-source repositories** across 5 required categories:
   - **Tree/Loom Chat:** 47 repos
   - **Spatial Canvas Chat:** 27 repos
   - **Discourse/Research Graph:** 29 repos
   - **Proof/Blueprint Visualizer:** 15 repos
   - **Local-First Canvas PKM:** 31 repos
   - **Small / Indie / Low-Star Signal:** **110 repos `<500★`** (74%), **74 repos `<50★`** (50%), **52 repos `<20★`** (35%), plus **3 direct GitHub forks** (`socketteer/loomsidian`, `reiniscirpons/rocqblueprint`, `tldraw/make-real`) and multiple active community continuations/forks (`Wondermonger-daydreaming/loom`, `Rice00/dsh-tree-view`, `testy-cool/obsidian-ai-canvas`, `bhc6/ChatTree`).

---

## 2. Executive Summary & Sharpest Landscape Findings

Five non-obvious breakthroughs emerged from auditing 2025–2026 indie repos alongside mainstream platforms:

1. **The Late-2026 `DeepSeek Harness` (`DSH`) Plugin Explosion Solved Recursive Side-Chat UX Before Mainstream Harnesses Did:**  
   Mainstream chat UIs (`LibreChat`, `LobeHub`, `Open WebUI`, `Cherry Studio`) still only offer flat turn-level forking (`< 2/3 >` switches or cloning a session). Meanwhile, small MIT plugins built on `deepseek-ai/deepseek-harness` (`297k★`) pioneered exact Feature #4 primitives:
   - **`ChenRuoT/dsh-sidebar-qa` (68★):** Highlight text → side panel Q&A with **3 switchable context strategies** (*Full Fork with KV-cache hit* vs. *fast-model smart summary* vs. *mechanical truncation*), **arbitrary recursive nesting (`side chat inside side chat`)**, and a collapsible per-root follow-up tree!
   - **`sluminositys/dsh-nested-followups` (54★):** Pure unbounded recursive side trails inheriting only ancestor paths while keeping the main task linear and untouched.
   - **`NoName4Me/dsh-sidechat` (2★):** Host-enforced **zero-tool sandbox** for side-chats by default, explicit **draft-only merge back** (never silently mutating parent history), and zero-copy session promotion.
   - **`Rice00/dsh-tree-view` (5★, 117 commits):** Eliminates sidebar bloat by mapping an entire branch family to a **single sidebar entry** (flipping archive flags on switch) with a zoom-invariant "You are here" indicator.
   - **`fredalxin/dsh-solo-thinking` (23★):** Dormant brainstorm branches that only spin up on first message and communicate back via **agent-authored Handoffs**.

2. **"Wires Are the Context" + CLI Agent Canvases Are Converging Into a New Category:**  
   A wave of 2026 spatial canvases stopped building toy GPT wrappers and began hosting **real coding agents (`Claude Code`, `Codex`, `OpenCode`), live terminals, Python/Jupyter execution, and Git worktree forks** directly on an infinite canvas:
   - **`DeadWaveWave/opencove` (1,683★, 985 commits, MIT):** `@xyflow/react` + WebGL `@xterm/xterm` + Monaco + SQLite hosting live Claude Code/Codex terminals and notes, **plus an `opencove` CLI so agents can read and arrange the canvas themselves**.
   - **`nikhils4/forkspace` (3★!! 681 commits, MIT):** Multi-agent Claude Code canvas where **branching any conversation step forks the underlying Git code worktree simultaneously**, paired with an adversarial verifier agent.
   - **`chenxiachan/thoughtdag` (854★, 885 commits, MIT):** Explicit context-graph paradigm (*"Wires are the context"*): disconnect a branch edge without deleting nodes, wire multiple branches into a synthesis node, and preview the exact token payload before sending.
   - **`dovvnloading/Graphlink` (38★!! 1,159 commits, MIT):** Branching canvas whose nodes execute Python, render interactive charts (`graphlink_chart_rendering.py`), search the web, and delegate to a budgeted, fully undoable agent.
   - **`ericmjl/canvas-chat` (111★, 921 commits):** Highlight-to-branch + Yjs CRDT graph (`crdt-graph.js`) + **in-browser Pyodide Python execution nodes** + pluggable node registry.
   - **`shlokkhemani/rabbithole` (338★, 320 commits, MIT):** Dual-host engine (Static Web App + **local Node MCP server** for Claude Code/Codex) sharing one canvas UI + `SPEC-AUTO-TIDY.md`.

3. **Hidden 9-Star Crown Jewel for Physics Research (`dmarienko/skena`, 1,242 commits, MIT):**  
   `skena` is a VS Code extension rendering **JSON Canvas (`.canvas`)** via `@xyflow/react` + Monaco/Vim + KaTeX where **Markdown notes sit directly beside live Jupyter code cells executing on real kernels with inline plots/charts, manipulated by a Claude Code canvas companion, working natively over Remote SSH**. It directly validates the Hybrid VS Code + JSON Canvas path for Features #2, #5, and #6.

4. **Epistemic Graphs, Transitive Staleness & Hairball-Killing Algorithms Now Have Real Open-Source Implementations:**  
   Workstream 02 emphasized separating immutable execution provenance from a living, continuously reorganized epistemic graph with staleness propagation and hairball prevention. We found concrete, inspectable codebases solving each piece:
   - **`hotherio/claimgraph` (1★, 38 commits, MIT):** Conventional Knowledge Commits (CKC) from Git trailers computing **minimum transitive effective status** (proved/assumed/open, mirroring Lean's `#print axioms`) and exact blast-radius (`affected claims`) when a claim falls.
   - **`ModernRelay/omnigraph` (3,568★, 1,742 commits, MIT, Rust):** Object-storage native graph DB (Lance format) with **Git-style branching/merging + typed ontology** + unified vector/BM25/graph retrieval.
   - **`daniel-ospina/tortoise` (41★, 9,487 commits)** & **`aaronsb/knowledge-graph-system` (131★, 3,005 commits, Kappa Graph):** Weighted epistemic graphs computing belief/grounding scores from supporting vs. contradicting evidence while preserving disagreement.
   - **`DreamC0der-AI/ddag` (4★, MIT):** Bottom-up claim verification DAG + MCP server forcing agents to attach verifiable evidence to every claim and logging failed hypotheses.
   - **`NyxFoundation/lean-atlas` (28★, MIT):** **Lean Compass** slices "review cones" on Lean 4 dependency graphs (**93.8% node reduction**, 227 → 14 semantic verification targets), a directly transferable algorithm for killing knowledge-graph hairballs!
   - **`hanwenzhu/LeanArchitect` (99★, Apache-2.0)** & **`leanprover/verso-blueprint` (52★, 1,139 commits):** Auto-extract formal dependency DAGs directly from Lean 4 `@[blueprint]` declarations and attach TeX/Markdown/code exposition to formal nodes with live `sorry` tracking.

5. **Canvas Rendering & Licensing Reality Check:**  
   - **`@xyflow/react` (XYFlow, MIT)** dominates branching chat and structured node-graph UIs (`OpenCove`, `ThoughtDAG`, `Skena`, `ArgueMapper`, `Branch-Chat`, `z-chat-ai`, `BranchLens`) — best for rich HTML/React interactive cards (KaTeX, plots, code editors, terminals) paired with `elkjs`/`dagre` layout.
   - **`tldraw`** (`tldraw/branching-chat-template`, `tldraw/agent-template`, `OrionReed/tldraw-graph-layout` with WebCola) offers fluid freehand/spatial feel and strong agent-manipulation primitives, **but carries a commercial/watermark license for production use** (`NOASSERTION` / tldraw license); **`hishamk/spatialboard` (29★, 238 commits, MIT)** and **`Konva` (`madebyzan/knovum`, MIT)** or **`Sigma.js` (`HKUDS/LightRAG`, MIT)** provide cleanly MIT-licensed alternatives for 60fps/WebGL scale.

---

## 3. Phase 2 Deep-Clone Audit Shortlist (`19 Must` Across 18 Audit Units + Top `Strong` Picks)

| # | Repo | Stars / Commits | Category | Exact Architectural Question Answered for Phase 2 |
|---:|---|---:|---|---|
| 1 | `DeadWaveWave/opencove` | 1,683★ / 985c | Spatial Canvas Chat | Hosting live Claude Code/Codex WebGL terminals + Monaco + notes on `@xyflow/react` + SQLite + agent-callable `opencove` canvas CLI |
| 2 | `chenxiachan/thoughtdag` | 854★ / 885c | Spatial Canvas Chat | "Wires are context" DAG traversal, disconnecting edges without node loss, pre-send prompt preview, KaTeX + MCP integration |
| 3 | `ericmjl/canvas-chat` | 111★ / 921c | Spatial Canvas Chat | Yjs CRDT graph (`crdt-graph.js`), highlight-to-branch (`highlight-utils.js`), **in-browser Pyodide Python nodes**, pluggable node/feature registry |
| 4 | `shlokkhemani/rabbithole` | 338★ / 320c | Spatial Canvas Chat | Dual-host (local MCP server + static web UI) sharing one canvas engine, text-selection document branching, `SPEC-AUTO-TIDY.md` |
| 5 | `dovvnloading/Graphlink` | 38★ / 1,159c | Spatial Canvas Chat | Python execution + inline chart rendering nodes (`graphlink_chart_rendering.py`) + budgeted undoable workspace agent (`graphlink_execution_guard.py`) |
| 6 | `nikhils4/forkspace` | 3★ / 681c | Spatial Canvas Chat | Synchronized **conversation-step + Git code worktree branching** for parallel Claude Code agents + adversarial diff verifier |
| 7 | `ChenRuoT/dsh-sidebar-qa` | 68★ / 76c | Tree/Loom Chat | Selection-anchored **recursive side-chats** with 3 context policies (KV-cache fork / fast-model summary / truncation) + collapsible session tree |
| 8 | `sluminositys/dsh-nested-followups` | 54★ / 86c | Tree/Loom Chat | Unbounded recursive side-chat data model & UI (`side chat of a side chat`) isolating ancestor paths from main session |
| 9 | `NoName4Me/dsh-sidechat` | 2★ / 15c | Tree/Loom Chat | Host-enforced zero-tool isolation for side-chats, Light vs. Fork context modes, draft-only explicit merge back, zero-copy session promotion |
| 10 | `FrancescoFalcoo/GraftChat` | 2★ / 89c | Tree/Loom Chat | Clean standalone FastAPI + Web passage-anchored side-chat grafting & selective takeaway distillation into parent thread |
| 11 | `dmarienko/skena` | 9★ / 1,242c | Local-First Canvas PKM | **JSON Canvas (`.canvas`) in VS Code** via `@xyflow/react` + Monaco + KaTeX + **live Jupyter kernels/plots + Claude Code + Remote SSH** |
| 12 | `DiscourseGraphs/discourse-graph` (+ `discourse-graph-obsidian`) | 54★ / 1,961c | Discourse/Research Graph | Canonical Q/C/E/S node schema, reified typed relations (`supports`/`opposes`/`informs`), Tldraw + Datacore Markdown persistence |
| 13 | `hotherio/claimgraph` | 1★ / 38c | Discourse/Research Graph | Git-trailer claim dependency graph computing transitive effective status & exact blast-radius (`affected claims`) on refutation |
| 14 | `ModernRelay/omnigraph` | 3,568★ / 1,742c | Discourse/Research Graph | Rust Lance-backed graph DB with **Git-like branching/merging + typed ontology** + hybrid vector/BM25/graph search |
| 15 | `madebyzan/knovum` | 229★ / 769c | Local-First Canvas PKM | Tauri 2 + Vue 3 + 60fps Konva canvas + TipTap/KaTeX + LanceDB + `.canvas` interop + passage/page/timestamp source anchoring |
| 16 | `hanwenzhu/LeanArchitect` | 99★ / 113c | Proof/Blueprint Visualizer | Auto-extracting formal dependency DAGs from Lean 4 `@[blueprint]` proof terms into synchronized LaTeX blueprints |
| 17 | `NyxFoundation/lean-atlas` | 28★ / 4c | Proof/Blueprint Visualizer | **Lean Compass** review-cone slicing (93.8% node reduction) + type- vs. value-level dependency edge classification |
| 18 | `Paper-Proof/paperproof` | 565★ / 1,048c | Proof/Blueprint Visualizer | Interactive pen-and-paper branching proof tree UI for Lean 4 tactic state histories |

**High-Leverage `Strong` Picks to Pull Specific Modules From (No Full Audit Needed):**
- **Tree/Side-Chat Storage & Mechanics:** `janaka4345/z-chat-ai` (0★, 245c — Postgres 18 `LTREE` + stream locks + DLQ merge), `Rice00/dsh-tree-view` (5★, 117c — 1-sidebar-entry archive-flip), `robiteame/dsh-session-tree-extension` (12★ — Pi-style append-only JSONL `SessionTree`), `fredalxin/dsh-solo-thinking` (23★ — dormant branches + agent Handoffs), `nicobailon/pi-side-chat` (71★ — `fork-surgery.ts`), `akarshgopal/treechat` (0★, 124c — lane-beside-passage UI), `N8python/n8loom` (79★ — KV-cache prefix tree), `yxp934/Prompt-Tree` (92★ — visual Context Box), `yule1048596-art/Branch-Chat` (1★ — multi-parent topological sort), `KarimTalbi/Leinwand` (1★, 372c — dedicated `SummaryNode`), `mshuffett/reflow` (3★ — reactive notebook+canvas+MCP DAG), `sidorovrv/BranchBoard` (21★ — CLI `claude`/`codex`/`opencode` canvas).
- **Knowledge Graphs, Layout & Proof Viz:** `leanprover/verso-blueprint` (52★, 1,139c), `cameronfreer/LeanDepViz` (11★, 123c — multi-checker defense-in-depth), `daniel-ospina/tortoise` (41★, 9,487c — Evidence Propagation + T0–T4 source tiers), `aaronsb/knowledge-graph-system` (131★, 3,005c — weighted disagreement-preserving graph), `DreamC0der-AI/ddag` (4★ — bottom-up claim verification MCP), `recap-utr/arguemapper` (13★, 995c — embeddable `@xyflow/react` + `elkjs` argument graph), `OrionReed/tldraw-graph-layout` (170★ — WebCola constraint layout), `hishamk/spatialboard` (29★, 238c — MIT canvas SDK + LLM-readable SBD format), `michaelpporter/breadcrumbs` (864★, 2,400c — typed-link hierarchies), `HKUDS/LightRAG` (41,225★ — Sigma.js WebGL graph UI), `trapoom555/claude-paperloom` (95★ — Claude Code → Obsidian typed claim graph).

---

## 4. Cross-Cutting Architectural Pattern Matrix

| Design Challenge | Best Verified Open-Source Implementations | Key Reusable Mechanism |
|---|---|---|
| **Recursive Side-Chat Storage** | `robiteame/dsh-session-tree-extension`, `yxzwayne/treechat`, `janaka4345/z-chat-ai`, `ericmjl/canvas-chat`, `Rice00/dsh-tree-view` | Append-only JSONL with `parent_id` + non-destructive tombstones (`treechat`/`dsh-session-tree`); PostgreSQL `LTREE` materialized paths + row-level stream locks (`z-chat-ai`); Yjs CRDT graph (`canvas-chat`); archive-flipping sibling sessions so sidebar stays 1 entry (`dsh-tree-view`). |
| **Passage-Anchored Branching** | `ChenRuoT/dsh-sidebar-qa`, `FrancescoFalcoo/GraftChat`, `akarshgopal/treechat`, `ericmjl/canvas-chat`, `shlokkhemani/rabbithole`, `NoName4Me/dsh-sidechat` | Selection anchor stores `(message_id, char_range / quote_hash)` so clicking "Jump to source" highlights exact original passage; opens beside passage in lane or sidebar without scrolling main thread. |
| **Context Inheritance & Merging Back** | `ChenRuoT/dsh-sidebar-qa`, `NoName4Me/dsh-sidechat`, `chenxiachan/thoughtdag`, `yule1048596-art/Branch-Chat`, `KarimTalbi/Leinwand`, `fredalxin/dsh-solo-thinking` | 3-mode policy (Full KV-cache fork / Fast-model summary / Truncated quote); multi-parent DAG topological sort into standard `messages[]` (`Branch-Chat`/`ThoughtDAG`); explicit `SummaryNode` (`Leinwand`); **draft-only non-mutating return** (`dsh-sidechat`) or agent-authored Handoffs (`dsh-solo-thinking`). |
| **Code + Chat Co-Branching** | `nikhils4/forkspace`, `scasella/dsh-loom`, `DeadWaveWave/opencove` | Forking a chat node atomically branches a Git worktree so competing solver/code hypotheses don't collide on disk. |
| **Typed Epistemic Graphs & Staleness** | `DiscourseGraphs/discourse-graph`, `hotherio/claimgraph`, `daniel-ospina/tortoise`, `aaronsb/knowledge-graph-system`, `DreamC0der-AI/ddag`, `ModernRelay/omnigraph` | Strict Claim vs. Evidence vs. Source separation; transitive `Depends-On`/`Assumes` status propagation & blast-radius calculation (`claimgraph`); Evidence Propagation belief weights preserving contradictions (`tortoise`/`Kappa Graph`); Git-branchable typed graph DB (`omnigraph`). |
| **Hairball Prevention & Evolving Layout** | `NyxFoundation/lean-atlas`, `OrionReed/tldraw-graph-layout`, `recap-utr/arguemapper`, `shlokkhemani/rabbithole`, `HEmile/juggl`, `SkepticMystic/graph-analysis` | Target-scoped **review-cone slicing** (`Lean Compass`, 93.8% reduction); WebCola constraint-based layout preserving manual positions (`tldraw-graph-layout`); `elkjs` layered layout (`arguemapper`); incremental local-graph expansion (`juggl`); auto-tidy specs (`rabbithole`). |
| **Live Code / Plots / Math in Canvas Nodes** | `dmarienko/skena`, `ericmjl/canvas-chat`, `dovvnloading/Graphlink`, `mshuffett/reflow`, `madebyzan/knovum`, `chenxiachan/thoughtdag` | Real Jupyter kernels + charts inside JSON Canvas nodes (`skena`); Pyodide browser Python cells (`canvas-chat`); Python + interactive chart rendering nodes (`Graphlink`); O(affected subgraph) reactive DAG cells (`reflow`); KaTeX + Mermaid everywhere. |

---

## 5. Master Summary Table (All 149 Verified Repositories)

*Legend — Categories: **TLC** = Tree/Loom Chat · **SCC** = Spatial Canvas Chat · **DRG** = Discourse/Research Graph · **PBV** = Proof/Blueprint Visualizer · **LCP** = Local-First Canvas PKM. Priority: **Must** / **Strong** / **Ref** (Reference-Only) / **Skip**.*

### 5A. Tree/Loom Chat (47 Repos)

| Repo | Stars | Forks | Last Push | License | Tech Stack | Features | Low-Star / Fork Signal | Phase 2 |
|---|---:|---:|---|---|---|---|---|---|
| `socketteer/loom` | 1,395 | 92 | 2024-06-28 | None | Python, Tkinter, JSON trees | #4 | Seminal Loom ancestor | Ref |
| `cosmicoptima/loom` | 334 | 44 | 2025-03-20 | AGPL-3.0 | TypeScript, Obsidian, CodeMirror | #4, #5 | `<500★` canonical Obsidian Loom | Ref |
| `socketteer/loomsidian` | 46 | 4 | 2024-05-05 | AGPL-3.0 | TypeScript, Obsidian | #4 | `<50★` **Fork** of `cosmicoptima/loom` | Skip |
| `Wondermonger-daydreaming/loom` | 1 | 0 | 2026-09-15 | AGPL-3.0 | JS, Obsidian | #4 | **1★** active 2026 Loom continuation | Ref |
| `socketteer/gitloom` | 32 | 1 | 2025-01-03 | None | Python, Git CLI | #4 | `<50★` Git-backed CLI branching | Ref |
| `JD-P/miniloom` | 25 | 2 | 2025-12-18 | Apache-2.0 | JS, Electron | #4 | `<50★` immutable diff-tree desktop Loom | Ref |
| `transkatgirl/Tapestry-Loom` | 96 | 5 | 2026-12-18 | AGPL-3.0 | Rust, egui, `egui_tiles` | #4 | `<100★` **1,686-commit** Rust Loom | Strong |
| `vgel/logitloom` | 160 | 16 | 2025-05-29 | None | TS/JS, D3, Bun | #4 | `<500★` token-trajectory logprob tree | Ref |
| `N8python/n8loom` | 79 | 3 | 2025-02-11 | CC0-1.0 | Python, MLX/HF, FastAPI | #4 | `<100★` **KV-cache prefix tree** engine | Strong |
| `deepfates/inky` | 66 | 13 | 2026-12-14 | MIT | TS + Python, MLX | #4 | `<100★` 2026 Apple Silicon Loom writer | Ref |
| `Butanium/coloom` | 2 | 0 | 2026-06-11 | MIT | Python, FastAPI, Svelte, WS | #3, #4 | **2★** human+agent co-weaving Loom | Ref |
| `omdsh-dev/DSH-better-sidebar` | 5,525 | 573 | 2026-12-18 | MIT | TS, DSH Cordis plugin | #3, #4, #5 | Flagship DSH workbench & side-chat host | Strong |
| `ChenRuoT/dsh-sidebar-qa` | 68 | 9 | 2026-10-29 | MIT | TS, DSH plugin | #4 | `<100★` **3-policy nested side-chat gem** | **Must** |
| `sluminositys/dsh-nested-followups` | 54 | 3 | 2026-11-16 | MIT | TS, DSH plugin | #4 | `<100★` **arbitrary-depth recursive trails** | **Must** |
| `NoName4Me/dsh-sidechat` | 2 | 0 | 2026-12-17 | MIT | TS, DSH plugin | #4 | **2★ gem**: zero-tool sandbox + draft-only merge | **Must** |
| `AHGGG/dsh-side-chat` | 14 | 6 | 2026-11-26 | MIT | JS, DSH plugin | #4 | **14★** (106c) Codex-style selection side-chat | Ref |
| `Rice00/dsh-tree-view` | 5 | 4 | 2026-12-16 | MIT | JS, DSH plugin | #4 | **5★** (117c) **Fork** of `dsh-plugin-message-edit` | Strong |
| `robiteame/dsh-session-tree-extension` | 12 | 2 | 2026-11-11 | MIT | TS, Vite, DSH plugin | #4 | **12★** Pi-style immutable SessionTree | Strong |
| `fredalxin/dsh-solo-thinking` | 23 | 0 | 2026-08-21 | MIT | TS, DSH plugin | #3, #4 | **23★** dormant branches + agent Handoffs | Strong |
| `scasella/dsh-loom` | 0 | 0 | 2026-10-23 | MIT | JS, DSH plugin | #4, #7 | **0★** Loom + Git worktree branch diffing | Ref |
| `nicobailon/pi-side-chat` | 71 | 9 | 2026-12-03 | None | TS, Pi plugin | #3, #4 | `<100★` parallel side-chat while main runs | Strong |
| `Moyf/paseo-sidechat` | 7 | 9 | 2026-12-02 | None | TS, React, Paseo plugin | #3, #4 | **7★** `/btw`, `/side`, `/fork` command UX | Ref |
| `FrancescoFalcoo/GraftChat` | 2 | 0 | 2026-11-17 | MIT | Python, FastAPI + Web | #4 | **2★ gem** (89c): passage grafting + distillation | **Must** |
| `akarshgopal/treechat` | 0 | 0 | 2026-12-16 | MIT | TS, React, Vite, TanStack AI | #4 | **0★ gem** (124c): side-lane beside passage | Strong |
| `codejet9/branchmind` | 0 | 0 | 2026-09-16 | MIT | TS, Docker, SSE | #4 | **0★** recursive research tree + compaction | Ref |
| `DrustZ/GitChat` | 111 | 14 | 2026-08-28 | None | JS, React, Node | #4 | `<500★` early Git-style chat flowchart | Ref |
| `yxp934/Prompt-Tree` | 92 | 5 | 2026-08-17 | None | TS, local web/desktop | #4 | `<100★` (85c) DAG + visual **Context Box** | Strong |
| `ZM-BAD/DAG-chat` | 76 | 9 | 2026-11-02 | MIT | TS + Python FastAPI, SQLAlchemy | #4 | `<100★` (242c) full-stack DAG branching/merge | Strong |
| `Srakai/bushchat` | 3 | 2 | 2026-01-04 | MIT | JS, Next.js, React Flow | #4, #5 | **3★** (79c) cascade edit-propagation + artifacts | Ref |
| `bhc6/ChatTree` | 6 | 0 | 2026-08-13 | Apache-2.0 | JS, Next.js, React Flow | #4, #5 | **6★** bushchat lineage + raw/milestone/condensed merge | Strong |
| `janaka4345/z-chat-ai` | 0 | 0 | 2026-12-08 | None | JS, React 19, XYFlow, FastAPI, PG18 `LTREE` | #4 | **0★ gem** (245c): **Postgres `LTREE`** + stream locks | Strong |
| `ConfidentProgrammer/branching-llm-engine` | 0 | 0 | 2026-08-12 | None | Python FastAPI, `pgvector`, XYFlow | #4 | **0★** ancestry-filtered vector RAG for trees | Ref |
| `saibhaskerraju/branchy` | 0 | 0 | 2026-12-13 | Apache-2.0 | Python, LiteLLM, SQLite/PG | #4 | **0★** auto-routing conversation tree memory | Ref |
| `danielcorin/Delta` | 15 | 2 | 2026-11-13 | None | TS, Electron, `better-sqlite3`, Vite | #4 | **15★** (63c) polished macOS SQLite branching app | Ref |
| `yxzwayne/treechat` | 1 | 0 | 2026-12-07 | None | TS, Express, append-only JSONL | #4 | **1★** side-by-side sibling columns + JSONL tombstones | Strong |
| `vasu-devs/BranchGPT` | 1 | 1 | 2026-10-09 | None | TS, Next.js, Drizzle, KaTeX | #4 | **1★** (47c) DAG chat with smart merge + KaTeX | Ref |
| `jamesmoore24/treegpt` | 35 | 4 | 2026-03-09 | None | TS, Next.js, Radix | #4 | `<50★` (85c) clean tree chat prototype | Ref |
| `fuzetsu/llm-branch-chat` | 1 | 0 | 2026-02-19 | None | TS, SolidJS, Vite | #4 | **1★** (209c) SolidJS BYOK branching client | Ref |
| `malbiruk/frond` | 0 | 0 | 2025-08-13 | None | Rust TUI | #4 | **0★** Rust TUI with full context surgery | Skip |
| `StringKe/kxen` | 14 | 1 | 2026-12-01 | MIT | Rust, Tauri, SolidJS | #1, #3, #4 | **14★** (195c) local coding-agent bench + persistent branches | Strong |
| `RealPhonyx/Astral-Web-UI` | 4 | 0 | 2026-07-29 | MIT | TS, XYFlow, IndexedDB, Express | #4 | **4★** minimal local-first tabs + branch tree | Skip |
| `saicv8/openyoke` | 10 | 0 | 2026-12-17 | MIT | Rust, Tauri, Ollama | #4 | **10★** (34c) private local-first Tauri branch graph | Ref |
| `LibreChat-AI/LibreChat` | 48,360 | 9,975 | 2026-12-19 | MIT | TS, React, Node, MongoDB, MCP | #1, #3, #4 | Mainstream leader (granular fork menu) | Strong |
| `lobehub/lobehub` | 86,762 | 16,440 | 2026-12-19 | NOASSERTION | TS, Next.js, Postgres | #1, #3, #4 | Mainstream leader (continuation vs standalone branch) | Ref |
| `enricoros/big-AGI` | 7,184 | 1,613 | 2026-12-17 | MIT | TS, Next.js, CodeMirror | #1, #4 | Native DAG/tree store + Beam side-by-side synthesis | Strong |
| `CherryHQ/cherry-studio` | 54,542 | 5,419 | 2026-12-19 | AGPL-3.0 | TS, Electron, SQLite, Vite | #1, #4, #5 | Mainstream desktop (`forkedFromSessionId` lineage) | Ref |
| `open-webui/open-webui` | 161,457 | 23,402 | 2026-12-18 | NOASSERTION | Svelte, FastAPI, ACP | #1, #4 | Mainstream leader (edit history only; lacks visual tree) | Ref |

### 5B. Spatial Canvas Chat (27 Repos)

| Repo | Stars | Forks | Last Push | License | Tech Stack | Features | Low-Star / Fork Signal | Phase 2 |
|---|---:|---:|---|---|---|---|---|---|
| `DeadWaveWave/opencove` | 1,683 | 152 | 2026-12-18 | MIT | Electron, React, XYFlow, xterm WebGL, Monaco, SQLite | #1, #3, #4, #5, #6 | Flagship agentic canvas + `opencove` agent CLI | **Must** |
| `chenxiachan/thoughtdag` | 854 | 95 | 2026-12-08 | MIT | Electron, React, XYFlow, KaTeX, Mermaid, MCP, AI SDK | #1, #4, #6 | "Wires are context" gold-standard DAG canvas | **Must** |
| `ericmjl/canvas-chat` | 111 | 24 | 2026-12-18 | None | FastAPI, LiteLLM, Yjs CRDT, Pyodide, JS | #2, #4, #5, #6 | `<500★` (**921c**!) Yjs + Pyodide + plugins | **Must** |
| `shlokkhemani/rabbithole` | 338 | 48 | 2026-10-27 | MIT | JS, Node MCP Server, KaTeX, Mermaid | #1, #4, #6, #7 | `<500★` (320c) Dual-host MCP + auto-tidy spec | **Must** |
| `dovvnloading/Graphlink` | 38 | 4 | 2026-12-10 | MIT | Python, FastAPI, custom canvas, charts | #2, #3, #4, #6 | **38★ gem** (**1,159c**!) Python/chart nodes + undoable agent | **Must** |
| `nikhils4/forkspace` | 3 | 0 | 2026-12-18 | MIT | TS, React, Vite, Claude Code, Git worktrees | #1, #3, #4 | **3★ gem** (**681c**!) chat+code co-branching + adversary | **Must** |
| `interfacedreams/thinking-canvas` | 35 | 6 | 2026-07-29 | AGPL-3.0 | Electron, TS, TipTap, Claude Agent SDK, MCP | #1, #4, #5, #6 | **35★** (62c) filesystem-rooted Markdown + PDF + Claude SDK | Strong |
| `sidorovrv/BranchBoard` | 21 | 2 | 2026-10-28 | MIT | TS, Vite, `claude`/`codex`/`opencode` CLI | #1, #4 | **21★** wire-set context + native CLI coding agents | Strong |
| `LemonNekoGH/flow-chat` | 153 | 26 | 2026-12-10 | MIT | TS, Vue, Dagre, Drizzle, Vite (Archived) | #4 | `<500★` clean Vue+Dagre graph chat (archived) | Ref |
| `tldraw/branching-chat-template` | 17 | 4 | 2026-12-02 | MIT | TS, tldraw, Vite, Cloudflare Workers | #4 | **17★** official tldraw node-chat starter | Strong |
| `tldraw/agent-template` | 42 | 7 | 2026-12-02 | MIT | TS, tldraw, Vite, multi-provider AI | #3, #6 | **42★** official agent-manipulates-canvas kit | Strong |
| `tldraw/make-real` | 5,405 | 527 | 2026-02-18 | None | TS, Next.js, tldraw (Archived) | #5, #6 | **Fork** of `SawyerHood/draw-a-ui` (historical ref) | Ref |
| `LittleLittleCloud/llm-canvas` | 27 | 2 | 2025-08-31 | None | Python, FastAPI, Web UI | #3, #4 | **27★** programmatic Python "Git for convos" + tool viz | Ref |
| `0718lol/branchlens` | 0 | 0 | 2026-12-13 | MIT | TS, XYFlow, Zustand, Vite | #4, #6, #8 | **0★** multi-branch research canvas + verbatim arXiv citations | Ref |
| `Kaleab-Ayenew/chatvas` | 49 | 9 | 2026-04-22 | MIT | JS, Electron, XYFlow | #4 | **49★** auto-maps ChatGPT branches onto XYFlow | Ref |
| `TenCent46/hypratia` | 7 | 0 | 2026-05-15 | NOASSERTION | TS, Tauri 2, React Flow, CodeMirror | #4, #6 | **7★** (46c) spatial memory canvas saving to Obsidian MD | Ref |
| `yule1048596-art/Branch-Chat` | 1 | 0 | 2026-07-26 | MIT | TS, XYFlow, Dagre, IndexedDB, Zustand | #4 | **1★** multi-parent DAG topological-sort → `messages[]` | Strong |
| `KarimTalbi/Leinwand` | 1 | 0 | 2026-06-08 | None | TS, custom frontend + backend | #4, #6 | **1★ gem** (**372c**!) explicit `Chat`/`Note`/`Summary` nodes | Strong |
| `yibie/project-nodal` | 24 | 1 | 2026-01-27 | GPL-3.0 | JS, Dexie, Zustand, Vite | #4, #6 | **24★** spatial chat-to-knowledge-graph manifesto | Ref |
| `metaspartan/curiso` | 250 | 48 | 2025-01-30 | MIT | TS, Tauri, Radix, Vite | #1, #4 | `<500★` multi-provider Tauri infinite thought canvas | Ref |
| `vcmf/dim0` | 237 | 37 | 2026-11-18 | MIT | TS, real-time collab canvas + agent | #4, #6 | `<500★` (**606c**!) nested boards + board-aware agent | Strong |
| `mshuffett/reflow` | 3 | 0 | 2026-07-07 | None | TS, reactive DAG engine, MCP | #2, #4, #5, #6 | **3★ gem**: reactive notebook + canvas + MCP over 1 DAG | Strong |
| `acrognale/llmtree` | 23 | 2 | 2024-08-25 | Apache-2.0 | TS, Electron, LaTeX/MD | #4 | **23★** early Electron canvas chat with LaTeX | Skip |
| `SomSamantray/ai-canvas-branching` | 2 | 0 | 2025-10-26 | None | TS, Next.js, React Flow, Dagre/D3-force | #4 | **2★** text-selection branching + collision docs | Skip |
| `langchain-ai/open-canvas` | 5,473 | 878 | 2026-02-25 | MIT | TS, LangGraph, Hono, Yjs (Archived) | #4, #5 | Artifact co-editing + reflection memory (not spatial DAG) | Ref |
| `mikefey/graph-chat` | 0 | 0 | 2026-10-03 | None | TS, D3 force-graph, Express, Vite | #4 | **0★** force-directed message graph prototype | Skip |
| `Endboss-Entertainment/brain_chat` | 2 | 0 | 2026-04-24 | MIT | Rust, egui, Tokio | #4 | **2★** pure-Rust egui mindmap chat prototype | Skip |

### 5C. Discourse/Research Graph (29 Repos)

| Repo | Stars | Forks | Last Push | License | Tech Stack | Features | Low-Star / Fork Signal | Phase 2 |
|---|---:|---:|---|---|---|---|---|---|
| `DiscourseGraphs/discourse-graph` | 54 | 9 | 2026-12-18 | Apache-2.0 | TS, Turborepo, Roam/Obsidian/Supabase | #6, #8 | `<100★` (**1,961c**!) canonical Discourse Graph monorepo | **Must** |
| `DiscourseGraphs/discourse-graph-obsidian` | 32 | 3 | 2026-12-16 | Apache-2.0 | JS/TS, Obsidian, **tldraw**, CodeMirror, Datacore | #5, #6, #8 | **32★** local-first Obsidian + Tldraw discourse canvas | **Must** |
| `DiscourseGraphs/dgai` | 3 | 0 | 2025-04-25 | None | ClojureScript, Cytoscape, Roam | #4, #6 | **3★** (353c) lab-custom LLM chat over discourse nodes | Ref |
| `LuciusChen/discourse-graphs` | 22 | 2 | 2026-12-16 | GPL-3.0 | Emacs Lisp (`org-mode`) + web graph UI | #6, #8 | **22★** plain-text Org-mode Discourse Graphs + web viz | Ref |
| `sawhney17/logseq-discourse-graphs` | 14 | 1 | 2023-12-14 | MIT | TS, Logseq plugin | #6 | **14★** Discourse Context panel in Logseq | Skip |
| `hotherio/claimgraph` | 1 | 0 | 2026-11-24 | MIT | Python, Git trailers (CKC) | #6, #8 | **1★ gem** (38c): transitive status + refutation blast-radius | **Must** |
| `aaronsb/knowledge-graph-system` | 131 | 22 | 2026-10-02 | Apache-2.0 | Python, React/D3, MCP, FUSE | #6, #8 | `<500★` (**3,005c**!) Kappa Graph weighted disagreement KG | Strong |
| `ModernRelay/omnigraph` | 3,568 | 327 | 2026-12-18 | MIT | Rust, Lance format, CLI/Studio | #6, #7 | **Git-branchable typed-ontology graph DB** for agents | **Must** |
| `daniel-ospina/tortoise` | 41 | 10 | 2026-12-19 | NOASSERTION | Python, FastAPI, W3C SKOS, MCP | #6, #8 | **41★ gem** (**9,487c**!) Evidence Propagation + T0–T4 sources | Strong |
| `DreamC0der-AI/ddag` | 4 | 2 | 2026-10-08 | MIT | TS, Vite, MCP, 3D/live dashboard | #6, #8 | **4★ gem**: bottom-up claim-verification DAG + failed-branch log | Strong |
| `mskayyali/nodepad` | 1,079 | 164 | 2026-07-20 | MIT | TS, Next.js, D3, Radix | #6 | Background AI classifies claim/question/hypothesis spatially | Strong |
| `argdown/argdown` | 1,067 | 54 | 2026-12-16 | MIT | TS, Markdown-like DSL, DOT/SVG | #5, #6 | Plain-text argument DSL compiling live to visual maps | Strong |
| `arguman/arguman.org` | 1,420 | 148 | 2022-03-05 | NOASSERTION | Python/Django, JS | #6 | Classic collaborative contention/because/but argument trees | Ref |
| `recap-utr/arguemapper` | 13 | 4 | 2026-12-18 | MIT | TS, **XYFlow + ELKjs**, IndexedDB, Zustand | #6 | **13★ gem** (**995c**!) embeddable React argument graph UI | Strong |
| `namin/argir` | 7 | 0 | 2025-12-25 | None | Python, Clingo (ASP), E-prover (FOL) | #6, #8 | **7★** (160c) NL → argument graph → ASP/FOL contradiction repair | Strong |
| `microsoft/showwhy` | 221 | 28 | 2025-12-17 | MIT | TS, React, DoWhy (Archived) | #2, #6 | `<500★` (1,342c) no-code causal DAG workflow UI | Ref |
| `Jajaho/zotero-citation-graph` | 27 | 1 | 2026-11-27 | AGPL-3.0 | JS, Zotero addon, OpenAlex | #6, #8 | **27★** (251c) offline Connected Papers inside Zotero | Ref |
| `tmc/arxiv` | 4 | 3 | 2026-05-06 | MIT | Go, TeX parser, D3 web server | #5, #8 | **4★** local arXiv TeX/PDF cache + D3 citation graph | Ref |
| `HKUDS/LightRAG` | 41,225 | 5,927 | 2026-12-18 | MIT | Python + React, **Sigma.js**, Graphology, KaTeX | #6 | WebGL Sigma.js graph UI scaling to huge research KGs | Strong |
| `noworneverev/graphrag-visualizer` | 431 | 59 | 2026-02-25 | MIT | TS, React, `react-force-graph` | #6 | `<500★` client-side Parquet → 2D/3D GraphRAG explorer | Ref |
| `lyon-industries/graphrag-workbench` | 752 | 91 | 2026-07-18 | MIT | TS, Next.js, Three.js, GraphRAG 3.1 | #6 | Local 3D entity-evidence & community hierarchy workbench | Ref |
| `Brusdeylins/graphiti-ui` | 9 | 3 | 2026-10-24 | None | TS + FastAPI, FalkorDB, MCP | #6 | **9★** (112c) visual graph/Cypher admin UI for temporal Graphiti | Ref |
| `getzep/graphiti` | 33,668 | 3,490 | 2026-12-18 | Apache-2.0 | Python, Neo4j/FalkorDB | #6 | Bi-temporal edge invalidation pattern (backend only) | Ref |
| `topoteretes/cognee` | 34,075 | 3,626 | 2026-12-18 | Apache-2.0 | Python, MCP, vector+graph | #6 | Agent memory KG + Claude Code plugin | Ref |
| `neo4j-labs/llm-graph-builder` | 5,346 | 888 | 2026-12-10 | Apache-2.0 | Python, React, Neo4j | #6 | Schema-guided doc-to-KG builder + Bloom-style viz | Ref |
| `noduslabs/infranodus` | 49 | 16 | 2026-02-23 | NOASSERTION | JS, Node, Neo4j, Sigma.js, Graphology | #6 | **49★** (1,501c) structural-gap / blind-spot network detection | Ref |
| `dooa-ansari/GraphRag-Chats` | 3 | 0 | 2026-11-16 | MIT | TS, React Flow, Neo4j | #4, #6 | **3★** (41c) visual canvas KG builder + live traversal chat | Ref |
| `KKenny0/GraphRAGxplorer` | 2 | 1 | 2024-12-04 | MIT | Python, Streamlit | #6 | **2★** Streamlit PageRank/centrality GraphRAG explorer | Skip |
| `MODSetter/SurfSense` | 17,520 | 1,739 | 2026-12-19 | Apache-2.0 | Python, TS, Docling, local LLM | #5, #8 | Air-gapped NotebookLM clone with redlining/doc grounding | Ref |

### 5D. Proof/Blueprint Visualizer (15 Repos)

| Repo | Stars | Forks | Last Push | License | Tech Stack | Features | Low-Star / Fork Signal | Phase 2 |
|---|---:|---:|---|---|---|---|---|---|
| `PatrickMassot/leanblueprint` | 416 | 69 | 2025-12-23 | Apache-2.0 | Python, plasTeX, Graphviz | #5, #6, #8 | `<500★` battle-tested informal-TeX ↔ Lean dep-graph standard | Strong |
| `reiniscirpons/rocqblueprint` | 5 | 0 | 2025-12-05 | Apache-2.0 | Python, plasTeX | #6, #8 | **5★ Fork** of `leanblueprint` for Rocq/Coq | Ref |
| `leanprover/verso-blueprint` | 52 | 9 | 2026-12-18 | None | Lean 4, Verso, HTML/JS | #5, #6, #8 | `<100★` (**1,139c**!) official Lean-native next-gen blueprint | Strong |
| `hanwenzhu/LeanArchitect` | 99 | 12 | 2026-12-17 | Apache-2.0 | Lean 4 (`@[blueprint]` macro) | #6, #8 | `<100★` (113c) **code-first auto-extracted blueprint DAG** | **Must** |
| `NyxFoundation/lean-atlas` | 28 | 4 | 2026-05-03 | MIT | Lean 4 + TS web viewer | #6, #8 | **28★ gem**: **Lean Compass review-cone slicing** (93.8% cut) | **Must** |
| `Paper-Proof/paperproof` | 565 | 18 | 2026-11-24 | MIT | Lean 4 + TS, VS Code ext | #5, #6, #8 | Pen-and-paper branching proof tree UI | **Must** |
| `leanprover-community/ProofWidgets4` | 239 | 50 | 2026-12-18 | Apache-2.0 | Lean 4, React/JS UserWidgets | #5, #6, #8 | `<500★` (509c) official Lean 4 custom visualization widget SDK | Strong |
| `leanprover-community/lean4web` | 176 | 68 | 2026-12-06 | Apache-2.0 | TS, Monaco, Lean 4 server | #5, #8 | `<500★` (486c) browser-embedded Lean 4 + Infoview | Ref |
| `cameronfreer/LeanDepViz` | 11 | 1 | 2026-01-12 | MIT | Python + Lean 4, Web viewer | #6, #8 | **11★ gem** (123c): dep-graph + **multi-checker verification** | Strong |
| `patrik-cihal/lean-graph` | 57 | 6 | 2026-02-15 | None | Rust, egui, `petgraph`, WASM | #6, #8 | `<100★` (105c) Rust/WASM Lean 4 theorem graph viewer | Ref |
| `PierreSenellart/result-graph` | 5 | 0 | 2026-10-20 | Apache-2.0 | Lean 4, Graphviz | #6, #8 | **5★** declaration-sliced figures matching LaTeX `proofgraph` | Ref |
| `rocq-community/coq-dpdgraph` | 103 | 33 | 2026-10-27 | LGPL-2.1 | OCaml, Graphviz | #6, #8 | `<500★` (309c) canonical Coq/Rocq object dependency extractor | Ref |
| `cpitclaudel/alectryon` | 332 | 45 | 2026-06-02 | MIT | Python, HTML/JS | #5, #8 | `<500★` (1,470c) literate prose + interactive proof-state weaving | Ref |
| `expln/metamath-lamp` | 26 | 6 | 2026-11-29 | MIT | ReScript, React, MUI, **MCP bridge** | #5, #8 | **26★** (**2,069c**!) zero-install browser prover + MCP bridge | Ref |
| `proof-tree-builder/proof-tree-builder.github.io` | 41 | 3 | 2026-01-10 | MIT | JS, Fabric.js, `z3.wasm` | #6, #8 | **41★** browser LK/Hoare proof tree + WASM Z3 solver | Skip |

### 5E. Local-First Canvas PKM (31 Repos)

| Repo | Stars | Forks | Last Push | License | Tech Stack | Features | Low-Star / Fork Signal | Phase 2 |
|---|---:|---:|---|---|---|---|---|---|
| `dmarienko/skena` | 9 | 5 | 2026-12-09 | MIT | TS, VS Code, **XYFlow**, Monaco/Vim, KaTeX, **Jupyter** | #1, #2, #5, #6 | **9★ CROWN JEWEL** (**1,242c**!): JSON Canvas + Jupyter + Claude Code + SSH | **Must** |
| `madebyzan/knovum` | 229 | 18 | 2026-12-18 | MIT | Rust Tauri 2, Vue 3, **Konva**, TipTap/KaTeX, LanceDB, `.canvas` | #5, #6, #8 | `<500★` (769c) local-first Heptabase+NotebookLM + source links | **Must** |
| `toeverything/AFFiNE` | 83,079 | 6,125 | 2026-12-18 | NOASSERTION | TS, Rust, BlockSuite, CRDT | #5, #6 | Flagship dual-mode Doc ↔ Edgeless Whiteboard architecture | Strong |
| `logseq/logseq` | 45,940 | 2,915 | 2026-12-18 | AGPL-3.0 | ClojureScript, Electron, SQLite/MD, Whiteboards | #5, #6 | Outliner + PDF annotations + Whiteboards (Heptabase peer) | Ref |
| `anyproto/anytype-ts` | 9,220 | 615 | 2026-12-17 | NOASSERTION | TS, Electron, Go (`any-sync`), CRDT | #5, #6 | Typed object-ontology PKM + visual relation graph | Ref |
| `siyuan-note/siyuan` | 47,749 | 3,169 | 2026-12-18 | AGPL-3.0 | Go + TS, SQLite, block refs | #5, #6 | Block-level transclusion + AI-agent workspace | Ref |
| `AppFlowy-IO/AppFlowy` | 80,631 | 6,506 | 2026-12-11 | AGPL-3.0 | Dart/Flutter, Rust | #5 | Local-first Notion alt (weak spatial graph; Flutter stack) | Skip |
| `TriliumNext/Trilium` | 39,547 | 2,678 | 2026-12-19 | AGPL-3.0 | TS, Electron/Web, SQLite, Excalidraw | #5, #6 | Deep note cloning (multi-parent tree) + relation maps | Ref |
| `DeepNotesApp/DeepNotes` | 609 | 56 | 2026-12-13 | AGPL-3.0 | TS, Vue, Vite, E2EE | #6 | Recursive container-notes (infinite canvas nesting to any depth) | Ref |
| `graphif/project-graph` | 4,595 | 313 | 2026-12-18 | None | TS, Tauri, Canvas | #6 | High-velocity (4,457c) non-linear node-thought desktop canvas | Ref |
| `revezone/revezone` | 2,662 | 186 | 2026-11-15 | AGPL-3.0 | Electron, TS, Excalidraw + tldraw + Yjs | #5, #6 | Hybrid Excalidraw/tldraw whiteboard + block notes | Ref |
| `jeiel85/canvasleaf` | 2 | 0 | 2026-12-03 | MIT | TS, GPU 2D canvas, local MD | #6 | **2★** local Markdown files auto-wired via `[[WikiLinks]]` | Ref |
| `hemanth090/cairn` | 0 | 0 | 2026-12-04 | MIT | Rust, Rune UI, plain `.md` | #5, #6 | **0★** pure-Rust zero-network Markdown + 2D spatial canvas | Skip |
| `hishamk/spatialboard` | 29 | 3 | 2026-11-01 | MIT | TS, React, SBD spec | #6 | **29★ gem** (238c): MIT canvas SDK + data-flow ports + LLM SBD | Strong |
| `Raais/canvas` | 0 | 0 | 2026-12-02 | None | TS, XYFlow, D3, IndexedDB | #6 | **0★** (71c) Kinopio-like local browser spatial notebook | Skip |
| `obsidianmd/jsoncanvas` | 4,115 | 215 | 2026-12-08 | MIT | Open `.canvas` JSON spec | #6, #7 | Interoperable plain-text open standard for spatial graphs | Strong |
| `zsviczian/excalibrain` | 1,012 | 43 | 2026-12-06 | MIT | TS, Obsidian, Excalidraw | #6 | 5-role typed hierarchy (Parent/Child/Sibling/Friend/Lateral) | Ref |
| `HEmile/juggl` | 830 | 59 | 2025-02-27 | GPL-3.0 | TS, Svelte, Cytoscape.js | #6 | Expand-on-demand local Cytoscape workspace (anti-hairball) | Ref |
| `michaelpporter/breadcrumbs` | 864 | 73 | 2026-12-16 | MIT | TS, Svelte, Obsidian | #6 | **2,400c** typed directed-link ontology (`up`/`down`/`next`/custom) | Strong |
| `Developer-Mike/obsidian-advanced-canvas` | 1,616 | 101 | 2026-11-30 | GPL-3.0 | TS, Obsidian | #6 | Extended JSON Canvas + graph-view & frontmatter integration | Strong |
| `Quorafind/Obsidian-Canvas-MindMap` | 374 | 30 | 2024-09-04 | None | TS, Obsidian | #6 | `<500★` keyboard-driven (`Tab`/`Enter`) auto-layout canvas trees | Ref |
| `brianpetro/obsidian-smart-connections` | 5,614 | 351 | 2026-12-17 | NOASSERTION | JS, local embeddings | #6 | Zero-API local embedding link suggestions | Ref |
| `SkepticMystic/graph-analysis` | 535 | 35 | 2026-01-12 | GPL-3.0 | TS, Svelte, graph algorithms | #6 | Co-citations (2nd-order backlinks), Adamic-Adar, clustering | Ref |
| `OrionReed/tldraw-graph-layout` | 170 | 8 | 2024-04-15 | None | TS, tldraw, **WebCola**, Yjs | #6 | `<500★` **constraint-based continuous graph layout** on canvas | Strong |
| `MetaCorp/obsidian-augmented-canvas` | 124 | 14 | 2024-11-24 | MIT | TS, Obsidian | #4, #6 | `<500★` original Obsidian Canvas card-chat plugin | Ref |
| `testy-cool/obsidian-ai-canvas` | 3 | 0 | 2026-10-26 | NOASSERTION | JS, Obsidian, MCP tools | #4, #6 | **3★** (**279c**!) modern AI Canvas with MCP + 15+ providers | Ref |
| `rpggio/obsidian-chat-stream` | 146 | 32 | 2026-11-13 | MIT | TS, Obsidian | #4, #6 | `<500★` incoming-arrow context chains on Obsidian Canvas | Ref |
| `bayradion/rabbitmap` | 63 | 5 | 2026-02-04 | MIT | TS, Obsidian | #4, #6 | `<100★` drag-drop vault files onto parallel canvas chat nodes | Ref |
| `DeabLabs/cannoli` | 426 | 41 | 2025-11-13 | MIT | TS, Obsidian | #3, #6 | `<500★` (509c) executable DAG LLM scripts drawn on `.canvas` | Ref |
| `trapoom555/claude-paperloom` | 95 | 10 | 2026-04-28 | Apache-2.0 | JS, Claude Code plugin, Obsidian | #6, #8 | `<100★` **self-maintaining paper claim graph** (`supports`/`contradicts`) | Strong |
| `GD4AI/obsidian-llm-wiki` | 908 | 107 | 2026-12-17 | Apache-2.0 | TS, Vercel AI SDK v7, Obsidian | #6, #7 | **1,454c** Karpathy LLM Wiki continuous graph maintenance | Strong |

---

## Part I — Detailed Catalog: Tree/Loom Chat & Recursive Side-Chat Apps (47 Repos)

### I.A. Loom & Multiverse Tree Lineage (11 Repos)

#### 1. `socketteer/loom`
- **Repo:** `socketteer/loom` — https://github.com/socketteer/loom
- **Stars / Forks / Last Push / License:** 1,395★ / 92 forks / 2024-06-28 / None (267 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Python, Tkinter desktop GUI, JSON tree files, OpenAI/base-model completion backends.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** The seminal "multiversal tree writing interface" (`generative.ink`) that invented recursive tree navigation for LLMs: separates **Read Mode** (linear ancestor path) from **Tree View** (visual zoom/collapse/reparenting), supports per-node hidden memory, bookmarks/chapters, `'visited'` tracking, and "block multiverse" counterfactual overlays.
- **Low-Star / Fork Signal:** Canonical ancestor; spawned the entire Loom family (`cosmicoptima/loom`, `miniloom`, `Tapestry-Loom`, `inky`). Notable small forks include `tel-0s/loom` (3★) and `knc-neural-calculus/loom` (3★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Conceptually foundational for tree navigation UX, but outdated Tkinter/Python codebase superseded by modern TS/Rust successors.

#### 2. `cosmicoptima/loom`
- **Repo:** `cosmicoptima/loom` — https://github.com/cosmicoptima/loom
- **Stars / Forks / Last Push / License:** 334★ / 44 forks / 2025-03-20 / AGPL-3.0 (259 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Obsidian plugin API, CodeMirror, esbuild.
- **Features Touched:** #4, #5
- **What's Unique / Reusable Component or Pattern:** Modular reimplementation of `socketteer/loom` inside Obsidian: pressing `Ctrl+Space` at any cursor position generates *n* sibling completion child nodes displayed in a synchronized right-sidebar tree alongside the full linear ancestor document pane.
- **Low-Star / Fork Signal:** `<500★` primary upstream for Obsidian Loom (note: `socketteer/loomsidian` is actually a GitHub fork of this repo).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Obsidian sidebar-tree + linear-editor dual-pane pattern, though AGPL-3.0 and base-model centric.

#### 3. `socketteer/loomsidian`
- **Repo:** `socketteer/loomsidian` — https://github.com/socketteer/loomsidian
- **Stars / Forks / Last Push / License:** 46★ / 4 forks / 2024-05-05 / AGPL-3.0 (242 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Obsidian plugin, CodeMirror.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Early mirror/fork of `cosmicoptima/loom` preserving the cursor-anchored `n`-child branching workflow inside Obsidian Markdown notes.
- **Low-Star / Fork Signal:** `<50★` direct GitHub fork of `cosmicoptima/loom`, behind upstream by 17 commits.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Superseded by `cosmicoptima/loom` and `Wondermonger-daydreaming/loom`.

#### 4. `Wondermonger-daydreaming/loom`
- **Repo:** `Wondermonger-daydreaming/loom` — https://github.com/Wondermonger-daydreaming/loom
- **Stars / Forks / Last Push / License:** 1★ / 0 forks / 2026-09-15 / AGPL-3.0 (4 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** JavaScript, Obsidian desktop 1.13+, OpenRouter model browser.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Active 2026 community continuation ("Loom + Loom Companion") adding revision tools and a shared OpenRouter model browser on top of celeste's Loom tree interface.
- **Low-Star / Fork Signal:** **1★** active 2026 community continuation keeping Obsidian Loom alive on Obsidian 1.13+.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful only if auditing Obsidian Loom compatibility fixes; thin delta over `cosmicoptima/loom`.

#### 5. `socketteer/gitloom`
- **Repo:** `socketteer/gitloom` — https://github.com/socketteer/gitloom
- **Stars / Forks / Last Push / License:** 32★ / 1 fork / 2025-01-03 / None (6 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Python CLI, Git subprocess branching, Anthropic Claude API.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Maps every LLM continuation branch directly onto a real Git branch in a dedicated directory, supporting both completion and chat modes. Demonstrates both the elegance and the friction (must isolate into its own repo!) of using literal Git branches for dialogue trees.
- **Low-Star / Fork Signal:** `<50★` minimal experiment from the original Loom author.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great cautionary lesson on why chat trees should *not* directly hijack the user's code Git repo (unless using isolated worktrees like `forkspace`).

#### 6. `JD-P/miniloom`
- **Repo:** `JD-P/miniloom` — https://github.com/JD-P/miniloom
- **Stars / Forks / Last Push / License:** 25★ / 2 forks / 2025-12-18 / Apache-2.0 (139 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** JavaScript, Electron cross-platform desktop, OpenAI-compatible APIs (OpenRouter, vLLM, Anthropic).
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Stores the entire branching document as an **immutable tree of diffs**, enabling fast non-destructive editing anywhere in history without corrupting downstream nodes, plus multi-sample sibling generation for prompt debugging and prose writing.
- **Low-Star / Fork Signal:** `<50★` well-crafted 139-commit Apache-2.0 desktop app.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Immutable diff-tree data model is clean and permissively licensed, though chat-turn UX is minimal compared to newer DSH/canvas apps.

#### 7. `transkatgirl/Tapestry-Loom`
- **Repo:** `transkatgirl/Tapestry-Loom` — https://github.com/transkatgirl/Tapestry-Loom
- **Stars / Forks / Last Push / License:** 96★ / 5 forks / 2026-12-18 / AGPL-3.0 (1,686 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Rust, `egui` / `egui_tiles`, custom `tapestry-tokenize`, `tapestry-weave`, `universal-weave` crates, `llama-server`.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** The most heavily engineered (1,686 commits!) modern Rust Loom client, synthesizing ideas from `loom`, `loomsidian`, `logitloom`, `exoloom`, and `mikupad` into a dockable multi-pane `egui_tiles` workspace with exact token-boundary inspection and universal weave serialization (`universal-weave`).
- **Low-Star / Fork Signal:** `<100★` **1,686-commit** actively maintained Rust powerhouse (pushed Dec 18, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Worth inspecting `universal-weave` serialization format and high-density tree navigation ergonomics for power users.

#### 8. `vgel/logitloom`
- **Repo:** `vgel/logitloom` — https://github.com/vgel/logitloom
- **Stars / Forks / Last Push / License:** 160★ / 16 forks / 2025-05-29 / None (23 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript/JavaScript, D3.js, Bun, client-only browser app (`tree-store.ts`), OpenAI/DeepSeek prefill + logprobs APIs.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Explores token-level trajectory trees on *both* instruct and base models by exploiting assistant-prefill + logprobs, letting users click alternative high-probability tokens to expand counterfactual reasoning branches in a clean `tree-store.ts` + D3 visualizer.
- **Low-Star / Fork Signal:** `<500★` clever indie research tool by `vgel`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean `tree-store.ts` pattern; logprob token looming is niche relative to research-turn branching.

#### 9. `N8python/n8loom`
- **Repo:** `N8python/n8loom` — https://github.com/N8python/n8loom
- **Stars / Forks / Last Push / License:** 79★ / 3 forks / 2025-02-11 / CC0-1.0 (63 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Python, `mlx_lm`, HuggingFace `transformers`, FastAPI, Pydantic, Uvicorn.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** **Tree-structured KV-cache fragment engine**: stores incremental KV-cache fragments at every tree node and concatenates ancestor fragments on demand to run many parallel branches without duplicating full prefix caches—directly relevant to keeping deep side-chat trees fast/cheap on local/HPC inference!
- **Low-Star / Fork Signal:** `<100★` public-domain (`CC0-1.0`) systems gem.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Directly illuminates how to structure prefix-cache-friendly conversation trees (aligns with Workstream 03's KV-cache static-first prefix ordering).

#### 10. `deepfates/inky`
- **Repo:** `deepfates/inky` — https://github.com/deepfates/inky
- **Stars / Forks / Last Push / License:** 66★ / 13 forks / 2026-12-14 / MIT (25 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript frontend + Python MLX backend, standard `/v1/completions` (`llama-server`, `vLLM`, `SGLang`).
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Fast local-first 2026 branching writer for Apple Silicon where clicking *any word* explores counterfactual completions and lets you navigate the whole draft as a living tree with zero API keys.
- **Low-Star / Fork Signal:** `<100★` MIT-licensed, freshly active Dec 2026 indie Loom successor.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Polished word-level branching UX, though designed for base-model prose rather than tool-using research agents.

#### 11. `Butanium/coloom`
- **Repo:** `Butanium/coloom` — https://github.com/Butanium/coloom
- **Stars / Forks / Last Push / License:** 2★ / 0 forks / 2026-06-11 / MIT (24 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Python, FastAPI, Pydantic, Uvicorn, WebSockets, Svelte (`web/`), agent CLI.
- **Features Touched:** #3, #4
- **What's Unique / Reusable Component or Pattern:** *"A loom for two"* — designs a shared branching weave store where a human and an AI agent concurrently navigate, branch, and extend the same tree in real time via WebSocket events and an agent CLI.
- **Low-Star / Fork Signal:** **2★** early-stage gem exploring collaborative human+agent tree editing.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great conceptual blueprint for letting subagents append branches to the same tree the human is exploring, though Svelte UI is early.

---

### I.B. Recursive Side-Chats, Selection Anchoring & Agent Harness Plugins (14 Repos)

#### 12. `ChenRuoT/dsh-sidebar-qa`
- **Repo:** `ChenRuoT/dsh-sidebar-qa` — https://github.com/ChenRuoT/dsh-sidebar-qa
- **Stars / Forks / Last Push / License:** 68★ / 9 forks / 2026-10-29 / MIT (76 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, DeepSeek Harness (`DSH`) Web/Desktop plugin (`cordis`), `DSH-better-sidebar` tab integration.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** **Closest existing production implementation of Feature #4's complete UX:** (1) highlight any text → floating popover offers *Ask in Side Panel* vs. *Add Quote to Main Composer*; (2) **three explicit context inheritance policies** switchable per side-question: *Full Fork (preserving KV-cache hits)*, *Fast-model Smart Summary*, or *Mechanical Truncation*; (3) **arbitrary recursive nesting (`嵌套追问`)** — highlight inside a side-chat to spawn a child side-chat of a side-chat; (4) collapsible workspace-scoped follow-up tree (`追问记录`) rooted by main session!
- **Low-Star / Fork Signal:** `<100★` MIT-licensed jewel of the late-2026 DSH ecosystem.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Directly solves recursive selection-anchored side chats + 3-mode context policy + tree navigation; must study exact state schema and UI mechanics.

#### 13. `sluminositys/dsh-nested-followups`
- **Repo:** `sluminositys/dsh-nested-followups` — https://github.com/sluminositys/dsh-nested-followups
- **Stars / Forks / Last Push / License:** 54★ / 3 forks / 2026-11-16 / MIT (86 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, DeepSeek Harness (`DSH`) Cordis plugin, pnpm workspace, full test suite.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Purpose-built for **unbounded recursive side trails** (*"Branch from any answer. Keep branching at any depth"*): every nested follow-up level inherits *only* its ancestor path while keeping the main agent task strictly linear and untouched, with zero plugin-defined depth ceiling.
- **Low-Star / Fork Signal:** `<100★` focused 86-commit MIT repo with clean tests and compatibility docs.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Directly models arbitrary-depth "side chat of a side chat" ancestor-path reconstruction without main-thread pollution.

#### 14. `NoName4Me/dsh-sidechat`
- **Repo:** `NoName4Me/dsh-sidechat` — https://github.com/NoName4Me/dsh-sidechat
- **Stars / Forks / Last Push / License:** 2★ / 0 forks / 2026-12-17 / MIT (15 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, DeepSeek Harness (`DSH`) Cordis plugin (`dsh.plugin.json`).
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** **Gold-standard safety & isolation specification for side chats:** (1) dual context modes (*Light* quote-only vs. *Fork* up to the anchor's completed turn); (2) **host-enforced zero-tool isolation by default** (side-chat agent cannot mutate files or even invoke tools unless explicitly upgraded); (3) **draft-only explicit merge back** (side-chat can insert a quote into the main composer draft, *never* silently append to parent history); (4) **zero-copy promotion** of a side-chat session to a formal top-level session; (5) exact highlight-jump back to original passage anchor.
- **Low-Star / Fork Signal:** **2★** ultra-high-signal indie design gem (pushed Dec 17, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Its host-enforced tool boundary, draft-only merge contract, and zero-copy session promotion are directly adoptable for our harness.

#### 15. `FrancescoFalcoo/GraftChat`
- **Repo:** `FrancescoFalcoo/GraftChat` — https://github.com/FrancescoFalcoo/GraftChat
- **Stars / Forks / Last Push / License:** 2★ / 0 forks / 2026-11-17 / MIT (89 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Python, FastAPI, Uvicorn (`api/`, `core/`, `web/`), automated CI & test suite.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Clean standalone reference architecture for **passage-anchored side-chat grafting and takeaway distillation**: select any passage of an answer → opens an isolated side panel anchored to that span (aware of sibling takeaways without cross-branch noise) → selectively distill and graft *only what matters* back into the parent conversation.
- **Low-Star / Fork Signal:** **2★** heavily engineered (89 commits + CI + `experiments/` + `docs/`) standalone MIT repo.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Clean, framework-independent Python+Web reference for anchored grafting + distilled return (zero DSH coupling).

#### 16. `omdsh-dev/DSH-better-sidebar`
- **Repo:** `omdsh-dev/DSH-better-sidebar` — https://github.com/omdsh-dev/DSH-better-sidebar
- **Stars / Forks / Last Push / License:** 5,525★ / 573 forks / 2026-12-18 / MIT (1,901 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, DeepSeek Harness (`DSH`) Cordis plugin, CodeMirror, custom graph/timeline views.
- **Features Touched:** #3, #4, #5
- **What's Unique / Reusable Component or Pattern:** The flagship modular workbench sidebar for `deepseek-harness` unifying **multi-level subagent topology**, lazy file tree + editable previews, Git commit graph, enhanced Timeline, Clues hub, and native Side Chat tabs—all strictly isolated per session with pluggable right-sidebar + bottom-panel docking.
- **Low-Star / Fork Signal:** Ecosystem anchor (5.5k★) that hosts smaller plugins like `dsh-sidebar-qa` and `dsh-solo-thinking`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best-in-class integrated workbench layout combining subagent topology (#3), side chat (#4), and file/diff previews (#5).

#### 17. `Rice00/dsh-tree-view`
- **Repo:** `Rice00/dsh-tree-view` — https://github.com/Rice00/dsh-tree-view
- **Stars / Forks / Last Push / License:** 5★ / 4 forks / 2026-12-16 / MIT (117 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** JavaScript, DSH plugin, custom zoomable SVG/Canvas tree panel.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Solves the **sidebar explosion problem** in branching harnesses: every forked branch is a real session, yet the entire family occupies **only one sidebar entry** by flipping archive flags behind the scenes when you click a tree node (with right-click "expose to main list" for true parallel branches), plus a zoom-invariant "You are here" triangle marker and per-session persisted pan/zoom memory.
- **Low-Star / Fork Signal:** **5★** (117 commits!), MIT **fork/evolution** of `SpookySandwich/dsh-plugin-message-edit` (37★).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — The single-sidebar-entry archive-flip trick and zoom-invariant active-turn indicator solve classic chat-tree UX clutter.

#### 18. `robiteame/dsh-session-tree-extension`
- **Repo:** `robiteame/dsh-session-tree-extension` — https://github.com/robiteame/dsh-session-tree-extension
- **Stars / Forks / Last Push / License:** 12★ / 2 forks / 2026-11-11 / MIT (39 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Vite, pnpm monorepo, Pi-Agent-style `SessionTree`, versioned JSON snapshots.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Implements an **append-only immutable node tree (`SessionTree`)** inspired by Pi-Agent: old history is never edited or deleted; `/tree` opens a merged lineage graph across non-subagent sessions, `/fork` branches any historical turn, and standard LLM message reconstruction walks the active cursor path cleanly.
- **Low-Star / Fork Signal:** **12★** clean monorepo with GUI test screenshots and modular packages (`client-ui`, `pi-agent`, `tool`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Cleanest append-only `SessionTree` data-model reference for agentic harnesses.

#### 19. `fredalxin/dsh-solo-thinking`
- **Repo:** `fredalxin/dsh-solo-thinking` — https://github.com/fredalxin/dsh-solo-thinking
- **Stars / Forks / Last Push / License:** 23★ / 0 forks / 2026-08-21 / MIT (8 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, `tsdown`, Vitest, DSH plugin (extracted from `solo-agent/solo`, 598★ Go/MIT).
- **Features Touched:** #3, #4
- **What's Unique / Reusable Component or Pattern:** Models brainstorming as an actionable **thinking tree** with **dormant suggested branches** (2–4 orthogonal directions stay asleep with zero token cost until messaged) and **agent-authored structured Handoffs** (split inheritance, Current State, sibling awareness, and Return Summary) persisted in an append-only session log.
- **Low-Star / Fork Signal:** **23★** high-concept plugin with unusually disciplined branch lifecycle design.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Agent-authored Return Handoffs + dormant branch nodes are ideal for physics hypothesis exploration without token explosion.

#### 20. `AHGGG/dsh-side-chat`
- **Repo:** `AHGGG/dsh-side-chat` — https://github.com/AHGGG/dsh-side-chat
- **Stars / Forks / Last Push / License:** 14★ / 6 forks / 2026-11-26 / MIT (106 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** JavaScript, DSH Cordis plugin, pnpm workspace.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Codex-style selected-text follow-up panel for DSH Desktop/Web with clean release-engineering and version-compatibility targeting.
- **Low-Star / Fork Signal:** **14★** (106 commits, 6 forks) well-maintained community plugin.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Solid single-level selection side-chat, but `dsh-sidebar-qa`, `dsh-nested-followups`, and `dsh-sidechat` cover strictly richer recursive/safety mechanics.

#### 21. `scasella/dsh-loom`
- **Repo:** `scasella/dsh-loom` — https://github.com/scasella/dsh-loom
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-10-23 / MIT (10 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** JavaScript, DSH plugin bundle, Git worktrees.
- **Features Touched:** #4, #7
- **What's Unique / Reusable Component or Pattern:** Combines Loom-style multi-continuation conversation trees with **Git worktree code comparison**, autonomous branching, and a Weave prose editor inside DSH.
- **Low-Star / Fork Signal:** **0★** early alpha (`v0.1.0-alpha.5`), interesting bridge between Loom and Git worktrees.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — `nikhils4/forkspace` (681 commits) implements chat+worktree co-branching far more deeply.

#### 22. `nicobailon/pi-side-chat`
- **Repo:** `nicobailon/pi-side-chat` — https://github.com/nicobailon/pi-side-chat
- **Stars / Forks / Last Push / License:** 71★ / 9 forks / 2026-12-03 / None (23 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Pi coding-agent plugin (`fork-surgery.ts`, `file-activity-tracker.ts`, `side-chat-overlay.ts`, `tool-wrapper.ts`).
- **Features Touched:** #3, #4
- **What's Unique / Reusable Component or Pattern:** Lets you press `Alt+/` or `/side` to fork the active agent session into a live overlay **while the main coding agent keeps executing in the background**, using `file-activity-tracker.ts` so the side chat can peek at live file edits and `fork-surgery.ts` to cleanly splice session context without interrupting the running turn!
- **Low-Star / Fork Signal:** `<100★` compact, ultra-readable 10-file TypeScript codebase.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — `fork-surgery.ts` and `file-activity-tracker.ts` directly solve "ask a quick side question while a long physics agent run is executing."

#### 23. `Moyf/paseo-sidechat`
- **Repo:** `Moyf/paseo-sidechat` — https://github.com/Moyf/paseo-sidechat
- **Stars / Forks / Last Push / License:** 7★ / 9 forks / 2026-12-02 / None (35 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, React (`index.client.tsx`, `index.server.ts`), Paseo agent plugin.
- **Features Touched:** #3, #4
- **What's Unique / Reusable Component or Pattern:** Crisp 3-verb CLI/composer mental model for agent side chats: **`/btw`** (ephemeral quick question, never mutates main session), **`/side`** (persistent working side thread), **`/fork`** (full session clone), plus thread-locking on replies and cross-session jump-to-agent headers.
- **Low-Star / Fork Signal:** **7★** (9 forks!), very clear interaction taxonomy.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Adopt its `/btw` vs. `/side` vs. `/fork` command ergonomics directly in our UX spec.

#### 24. `akarshgopal/treechat`
- **Repo:** `akarshgopal/treechat` — https://github.com/akarshgopal/treechat
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-12-16 / MIT (124 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, React, Vite, Tailwind CSS, shadcn/ui (Radix), TanStack AI (`useChat`), Playwright tests, static client-only SPA.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** **Side-lane-beside-passage UI**: selecting any span opens a side branch in a parallel lane visually aligned beside the quoted passage, then offers a 1-click "bring takeaway back" action—zero server required, cleanly tested with Playwright across 124 commits.
- **Low-Star / Fork Signal:** **0★** hidden engineering gem (124 commits, Playwright E2E tests, pushed Dec 16, 2026!).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Exceptional frontend UX reference for non-canvas, linear-first side-lane branching (complements `GraftChat`).

#### 25. `codejet9/branchmind`
- **Repo:** `codejet9/branchmind` — https://github.com/codejet9/branchmind
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-09-16 / MIT (5 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript frontend + backend, Docker, multi-worker-safe SSE streaming, encrypted BYOK.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Combines recursive "Dive Deeper" highlight branching, breadcrumb + sidebar navigation, **durable context compaction**, non-destructive branch collapse, and safe branch deletion showing exact descendant counts before confirming.
- **Low-Star / Fork Signal:** **0★** small repo with explicit `DESIGN.md` and CI.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Only 5 commits, though descendant-count deletion guard and durable compaction notes in `DESIGN.md` are worth a quick skim.

---

### I.C. Git-for-Chats, Tree-DB & Standalone Branching Clients (17 Repos)

#### 26. `DrustZ/GitChat`
- **Repo:** `DrustZ/GitChat` — https://github.com/DrustZ/GitChat
- **Stars / Forks / Last Push / License:** 111★ / 14 forks / 2026-08-28 / None (17 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** JavaScript, React (`nodechat/`), Node.js (`server/`).
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Popularized the "Git for LLM chats" flowchart paradigm: branch, merge, rewire edges between arbitrary messages, edit history, and cascade-regenerate child nodes.
- **Low-Star / Fork Signal:** `<500★` well-known HN/GitHub reference implementation.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Only 17 commits and no license; conceptually superseded by `ThoughtDAG`, `Branch-Chat`, and `DAG-chat`.

#### 27. `yxp934/Prompt-Tree`
- **Repo:** `yxp934/Prompt-Tree` — https://github.com/yxp934/Prompt-Tree
- **Stars / Forks / Last Push / License:** 92★ / 5 forks / 2026-08-17 / None (85 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript (`ai-chat-client/`), local-first web/desktop client, hybrid canvas + linear thread view.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Introduces an explicit **Context Box** alongside the conversation DAG: users drag specific tree nodes into a curated per-request Context Box, compress long sub-threads, and visually audit *exactly* what enters the next prompt to eliminate "long-chat degradation."
- **Low-Star / Fork Signal:** `<100★` thoughtful 85-commit local-first client.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — The visual **Context Box** (drag-curated prompt assembly from arbitrary tree nodes) is a standout UX primitive for physics research.

#### 28. `ZM-BAD/DAG-chat`
- **Repo:** `ZM-BAD/DAG-chat` — https://github.com/ZM-BAD/DAG-chat
- **Stars / Forks / Last Push / License:** 76★ / 9 forks / 2026-11-02 / MIT (242 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript frontend + Python FastAPI, SQLAlchemy, Pydantic, Docker/Devcontainer.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Production-structured full-stack DAG chat (242 commits, full lint/test/CI) supporting branching from any response, merging multiple responses into a unified downstream context, and clean relational DAG persistence via SQLAlchemy.
- **Low-Star / Fork Signal:** `<100★` unusually thorough 242-commit MIT engineering effort.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Clean Python/SQLAlchemy DAG schema and merge API worth comparing against `z-chat-ai` and `GraftChat`.

#### 29. `Srakai/bushchat`
- **Repo:** `Srakai/bushchat` — https://github.com/Srakai/bushchat
- **Stars / Forks / Last Push / License:** 3★ / 2 forks / 2026-01-04 / MIT (79 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** JavaScript, Next.js, React Flow, browser localStorage, compressed shareable URLs, OpenRouter/Ollama.
- **Features Touched:** #4, #5
- **What's Unique / Reusable Component or Pattern:** Combines tree branching, configurable branch merging, **canvas artifact nodes** (inject text/images into merged prompts), multimodal vision auto-detection, and **automatic edit-propagation** (editing an ancestor cascades regeneration down descendants).
- **Low-Star / Fork Signal:** **3★** (79 commits) indie gem; directly inspired `bhc6/ChatTree`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good pattern for artifact injection and cascade edit-propagation; inspect `bhc6/ChatTree` for its upgraded merge strategies.

#### 30. `bhc6/ChatTree`
- **Repo:** `bhc6/ChatTree` — https://github.com/bhc6/ChatTree
- **Stars / Forks / Last Push / License:** 6★ / 0 forks / 2026-08-13 / Apache-2.0 (42 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** JavaScript, Next.js, React Flow, browser localStorage, OpenAI-compatible providers.
- **Features Touched:** #4, #5
- **What's Unique / Reusable Component or Pattern:** Extends the `bushchat` architecture with **per-branch merge context strategies (`raw` / `milestone` / `condensed`)** when merging 2+ branches in one click, plus text/image canvas artifact nodes injected into merged prompts.
- **Low-Star / Fork Signal:** **6★** Apache-2.0 evolution of `bushchat`'s tree-merge UX.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — The explicit `raw` / `milestone` / `condensed` per-branch merge selector is a clean, directly reusable distillation primitive.

#### 31. `janaka4345/z-chat-ai`
- **Repo:** `janaka4345/z-chat-ai` — https://github.com/janaka4345/z-chat-ai
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-12-08 / None (245 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** React 19, `@xyflow/react`, Dagre (virtualized tree UI), FastAPI, **PostgreSQL 18 `LTREE`**, Caddy.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** **Systems-engineering powerhouse hidden at 0 stars (245 commits!)**: uses PostgreSQL `LTREE` materialized paths for O(1) subtree/ancestor queries, **row-level stream locks** preventing race conditions when forking mid-stream, persisted canvas coordinates with depth-based collapse/minimap/breadcrumbs, adaptive context summarization, and a **DLQ-backed durable merge pipeline**!
- **Low-Star / Fork Signal:** **0★** shockingly mature 245-commit systems architecture (`DESIGN.md`, `ENG-REVIEW.md`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best backend data-model & concurrency reference (`LTREE` + stream locks + durable merge queue) discovered in the entire study.

#### 32. `ConfidentProgrammer/branching-llm-engine`
- **Repo:** `ConfidentProgrammer/branching-llm-engine` — https://github.com/ConfidentProgrammer/branching-llm-engine
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-08-12 / None (7 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** React, Vite, Tailwind, `@xyflow/react`, Python FastAPI, PostgreSQL + **`pgvector`**.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Solves a subtle RAG bug in branching chats via **ancestry-path metadata filtering on a single `pgvector` index**: semantic retrieval inside branch B never leaks embeddings from sibling branch A!
- **Low-Star / Fork Signal:** **0★** (7 commits) narrow prototype with one genuinely smart RAG trick.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow the ancestry-filtered vector-RAG query pattern without needing a deep clone.

#### 33. `saibhaskerraju/branchy`
- **Repo:** `saibhaskerraju/branchy` — https://github.com/saibhaskerraju/branchy
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-12-13 / Apache-2.0 (15 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Python async library (`branchy-chat` on PyPI), LiteLLM, SQLite / PostgreSQL, live HTML tree viewer.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** **Automatic branch routing (`route()` / `record()`)**: uses fast deterministic rules first (falling back to an LLM only when uncertain) to automatically route each incoming message to the active branch, an earlier answer, or a new topic branch—sending the model only that branch's history.
- **Low-Star / Fork Signal:** **0★** clean Apache-2.0 PyPI library with `REPORT.md` and `decisions/`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clever concept for implicit branching, though physics researchers usually want explicit user-controlled branching.

#### 34. `danielcorin/Delta`
- **Repo:** `danielcorin/Delta` — https://github.com/danielcorin/Delta
- **Stars / Forks / Last Push / License:** 15★ / 2 forks / 2026-11-13 / None (63 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Electron Forge, Vite, `better-sqlite3` + Knex migrations, Playwright tests, notarized macOS DMG.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Clean, production-packaged local-first macOS desktop app for rewinding conversations, swapping models mid-branch, and keeping full SQLite branch history via clean Knex schema migrations.
- **Low-Star / Fork Signal:** **15★** (63 commits) polished indie macOS app.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good SQLite/Electron Forge template, though lacks nested side-chats or spatial canvas.

#### 35. `yxzwayne/treechat`
- **Repo:** `yxzwayne/treechat` — https://github.com/yxzwayne/treechat
- **Stars / Forks / Last Push / License:** 1★ / 0 forks / 2026-12-07 / None (26 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript monorepo (`shared/`, `server/`, `client/`), Express, **Pi-style append-only JSONL session store** (`~/.treechat/data/sessions/*.jsonl`), SSE turn engine, OpenRouter.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Renders **all sibling branches side-by-side in parallel columns** (using a subtree column-span layout algorithm) rather than hiding siblings behind `< 2/3 >` arrows, backed by an ultra-clean **append-only JSONL store with non-destructive `delete` tombstones** and parallel multi-model turn dispatch!
- **Low-Star / Fork Signal:** **1★** super-clean architectural gem (pushed Dec 7, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Both the append-only JSONL tombstone format and subtree column-span side-by-side renderer are compact and directly reusable.

#### 36. `vasu-devs/BranchGPT`
- **Repo:** `vasu-devs/BranchGPT` — https://github.com/vasu-devs/BranchGPT
- **Stars / Forks / Last Push / License:** 1★ / 1 fork / 2026-10-09 / None (47 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Next.js, Drizzle ORM, Neon Postgres, KaTeX, Radix/shadcn, Tailwind.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Models chat as a DAG with sidebar visual tree navigation, fork-anywhere actions, smart branch merging, and native KaTeX math rendering.
- **Low-Star / Fork Signal:** **1★** (47 commits) clean Next.js/Drizzle implementation.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Solid full-stack reference, overshadowed by `z-chat-ai` and `DAG-chat`.

#### 37. `jamesmoore24/treegpt`
- **Repo:** `jamesmoore24/treegpt` — https://github.com/jamesmoore24/treegpt
- **Stars / Forks / Last Push / License:** 35★ / 4 forks / 2026-03-09 / None (85 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Next.js, Radix UI, custom model-router (`rlm.ts`).
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Early speed-focused tree/DAG chat UI (`treegpt.app`) experimenting with lightweight routing and fast keyboard traversal across branches.
- **Low-Star / Fork Signal:** `<50★` (85 commits) indie web app.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Basic tree visualization; no license specified.

#### 38. `fuzetsu/llm-branch-chat`
- **Repo:** `fuzetsu/llm-branch-chat` — https://github.com/fuzetsu/llm-branch-chat
- **Stars / Forks / Last Push / License:** 1★ / 0 forks / 2026-02-19 / None (209 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, **SolidJS**, Vite, Tailwind CSS, browser localStorage.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** High-craft (209 commits!) fine-grained reactive SolidJS BYOK client with full message branching, mid-chat model switching, and per-branch token/cost tracking.
- **Low-Star / Fork Signal:** **1★** (209 commits!) SolidJS showcase.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference only if considering SolidJS; otherwise standard linear-with-switches branching.

#### 39. `malbiruk/frond`
- **Repo:** `malbiruk/frond` — https://github.com/malbiruk/frond
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2025-08-13 / None (4 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Rust TUI.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Terminal-native branching LLM client emphasizing explicit context surgery (hide, reorder, swap roles, split/merge messages) over a strict `folders → dialogues → trees → branches → messages` hierarchy.
- **Low-Star / Fork Signal:** **0★** (4 commits) early prototype.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Too early (4 commits) and terminal-only, though its explicit hide/reorder/split context controls are great UX ideas.

#### 40. `StringKe/kxen`
- **Repo:** `StringKe/kxen` — https://github.com/StringKe/kxen
- **Stars / Forks / Last Push / License:** 14★ / 1 fork / 2026-12-01 / MIT (195 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Rust, Tauri 2, SolidJS, Tailwind, headless server + standalone `kxen-agent` CLI.
- **Features Touched:** #1, #3, #4
- **What's Unique / Reusable Component or Pattern:** Local-first cross-platform Coding Agent workbench combining **persistent conversation branches**, Workspace/Session isolation, goal-driven agent teams, bot-to-bot collaboration, long-term knowledge, and unified high-risk action approval gates.
- **Low-Star / Fork Signal:** **14★** (195 commits!) MIT-licensed Rust+Tauri agent workbench (pushed Dec 1, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Rare combination of Rust/Tauri local architecture + persistent conversation branching + multi-agent approval gates.

#### 41. `RealPhonyx/Astral-Web-UI`
- **Repo:** `RealPhonyx/Astral-Web-UI` — https://github.com/RealPhonyx/Astral-Web-UI
- **Stars / Forks / Last Push / License:** 4★ / 0 forks / 2026-07-29 / MIT (6 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, React, `@xyflow/react`, IndexedDB (`idb`), Zustand, Express, Vite.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Minimal zero-DB local-first web chat combining browser-style tabs with an `@xyflow/react` visual conversation branch tree.
- **Low-Star / Fork Signal:** **4★** (6 commits) minimalist indie prototype.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Only 6 commits (AI-studio-built prototype); `ThoughtDAG` and `Branch-Chat` are far stronger XYFlow references.

#### 42. `saicv8/openyoke`
- **Repo:** `saicv8/openyoke` — https://github.com/saicv8/openyoke
- **Stars / Forks / Last Push / License:** 10★ / 0 forks / 2026-12-17 / MIT (34 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Rust, Tauri (`src-tauri/`), Ollama + BYOK (Claude/GPT/Gemini).
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Local-first cross-platform Tauri desktop client turning Ollama/BYOK chats into a visual branching graph with zero cloud dependency and crisp `VISION.md` / `ROADMAP.md` docs.
- **Low-Star / Fork Signal:** **10★** (34 commits, MIT, pushed Dec 17, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Tauri branching starter, though early compared to `OpenCove` and `knovum`.

---

### I.D. Mainstream Open-Source Chat Platforms with Branching (5 Repos)

#### 43. `LibreChat-AI/LibreChat`
- **Repo:** `LibreChat-AI/LibreChat` — https://github.com/LibreChat-AI/LibreChat
- **Stars / Forks / Last Push / License:** 48,360★ / 9,975 forks / 2026-12-19 / MIT (8,277 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, React, Vite, Node.js, MongoDB, MCP Apps, SDK-backed local/remote Agents, Code Interpreter.
- **Features Touched:** #1, #3, #4
- **What's Unique / Reusable Component or Pattern:** Industry benchmark for **granular conversation forking**: hover any message to open a Fork Menu choosing *Visible messages only*, *Include related branches*, *Include all to/from here*, **"Start fork here"** (forward fork), and **Leave out files** (avoids duplicating heavy attachments down child branches). Internal message schema is tree-structured, though lacks a full visual tree minimap.
- **Low-Star / Fork Signal:** Flagship MIT mainstream platform (48k★).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its message-tree MongoDB schema and granular fork options ("leave out files", direction flip) as a battle-tested spec.

#### 44. `lobehub/lobehub` *(formerly `lobehub/lobe-chat`)*
- **Repo:** `lobehub/lobehub` — https://github.com/lobehub/lobehub
- **Stars / Forks / Last Push / License:** 86,762★ / 16,440 forks / 2026-12-19 / NOASSERTION (17,864 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Next.js, PostgreSQL, Electron desktop, super-agent runtime.
- **Features Touched:** #1, #3, #4
- **What's Unique / Reusable Component or Pattern:** Cleanly distinguishes two user-facing branching intents from any historical message: **Continuation Mode** (preserves full prior context down a new branch) vs. **Standalone Mode** (starts a clean-slate sub-topic seeded from a single message), navigable via the topic sidebar.
- **Low-Star / Fork Signal:** Flagship mainstream platform (86.7k★; note custom license / `NOASSERTION`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow the Continuation vs. Standalone branching UX distinction; codebase is too heavyweight and non-MIT to fork.

#### 45. `enricoros/big-AGI`
- **Repo:** `enricoros/big-AGI` — https://github.com/enricoros/big-AGI
- **Stars / Forks / Last Push / License:** 7,184★ / 1,613 forks / 2026-12-17 / MIT (9,677 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Next.js, CodeMirror, native multi-protocol LLM engine (800+ models).
- **Features Touched:** #1, #4
- **What's Unique / Reusable Component or Pattern:** Stores conversations inherently as a **DAG/tree structure** rather than a flat array, and pioneers **Beam** — fanning one prompt across *N* distinct models side-by-side and **fusing/merging** the best parts into a synthesized answer (highly relevant for cross-checking physics derivations across Claude/GPT/Gemini/DeepSeek!).
- **Low-Star / Fork Signal:** Mature MIT expert workspace (7.1k★, 9,677 commits).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Both its native tree-store and **Beam** side-by-side multi-model fusion UX are directly valuable for scientific verification.

#### 46. `CherryHQ/cherry-studio`
- **Repo:** `CherryHQ/cherry-studio` — https://github.com/CherryHQ/cherry-studio
- **Stars / Forks / Last Push / License:** 54,542★ / 5,419 forks / 2026-12-19 / AGPL-3.0 (12,183 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** TypeScript, Electron, Vite, SQLite, local knowledge bases, multi-agent workspace.
- **Features Touched:** #1, #4, #5
- **What's Unique / Reusable Component or Pattern:** Clean SQLite lineage metadata (`forkedFromSessionId`) and explicit visual origin markers (`ChatForkOriginDivider`) when branching a chat or coding-agent session into a new thread.
- **Low-Star / Fork Signal:** Major AGPL-3.0 desktop workstation (54.5k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful UI reference for fork-origin dividers inside linear streams; AGPL-3.0 and lacks deep nested visual tree views.

#### 47. `open-webui/open-webui`
- **Repo:** `open-webui/open-webui` — https://github.com/open-webui/open-webui
- **Stars / Forks / Last Push / License:** 161,457★ / 23,402 forks / 2026-12-18 / NOASSERTION (22,465 commits)
- **Category:** Tree/Loom Chat
- **Tech Stack:** Svelte, Python FastAPI, Pydantic, Ollama/OpenAI APIs, **Agent Client Protocol (ACP)**.
- **Features Touched:** #1, #4
- **What's Unique / Reusable Component or Pattern:** Supports basic inline edit/regeneration version history and recently added **ACP** agent integration, yet its GitHub discussions (#1643, #2396, #17086) remain flooded with unmet requests for visual Merkle-tree branching and click-to-branch sub-chats—illustrating the exact gap our harness targets.
- **Low-Star / Fork Signal:** Largest self-hosted chat platform (161k★; custom license).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Reference only for its ACP client integration; branching UI is strictly weaker than dedicated tree/canvas apps.

---

## Part II — Detailed Catalog: Spatial Canvas Chat & Multi-Agent Canvases (27 Repos)

#### 48. `DeadWaveWave/opencove`
- **Repo:** `DeadWaveWave/opencove` — https://github.com/DeadWaveWave/opencove
- **Stars / Forks / Last Push / License:** 1,683★ / 152 forks / 2026-12-18 / MIT (985 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Electron (`electron-vite`), React, **`@xyflow/react`**, **`@xterm/xterm`** (with WebGL, fit, ligatures, serialize addons), **`monaco-editor`**, **`better-sqlite3`**, Zustand, `react-markdown`.
- **Features Touched:** #1, #3, #4, #5, #6
- **What's Unique / Reusable Component or Pattern:** **Premier MIT-licensed agentic spatial canvas**: puts live **Claude Code, Codex, shell terminals, tasks, Monaco file editors, and Markdown notes** onto one persistent SQLite-backed infinite canvas organized into Spaces. Crucially, v0.6.0 ships an **`opencove` CLI** letting coding agents themselves read the entire canvas, arrange windows/Spaces, and execute commands—complete with a human-controlled Operator vs. Collaborator permission toggle!
- **Low-Star / Fork Signal:** Fast-rising 2026 MIT flagship (1.68k★, 985 commits, active daily).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Strongest existing forkable/reference architecture combining `@xyflow/react`, live CLI agent WebGL terminals, Monaco, SQLite, and agent-callable canvas manipulation.

#### 49. `chenxiachan/thoughtdag`
- **Repo:** `chenxiachan/thoughtdag` — https://github.com/chenxiachan/thoughtdag
- **Stars / Forks / Last Push / License:** 854★ / 95 forks / 2026-12-08 / MIT (885 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Electron + Vite + React, **`@xyflow/react`**, Vercel AI SDK (`@ai-sdk/anthropic`, `openai`, `google`, `deepseek`, **`@ai-sdk/mcp`**), **`katex` / `rehype-katex` / `remark-math`**, `mermaid`, `idb-keyval`, Zustand, plus `cli/` and `dsh/` integrations!
- **Features Touched:** #1, #4, #6
- **What's Unique / Reusable Component or Pattern:** Embodies the cleanest context-graph principle: **"Wires are the context."** Every exchange is a node on an editable thought DAG; disconnecting a wire removes a branch from downstream context *without* deleting the nodes from the canvas; users can wire multiple divergent branches into a synthesis node and **preview the exact assembled prompt payload before sending**, with full LaTeX/KaTeX math and Mermaid rendering plus a `benchmark/` suite and `CITATION.cff`!
- **Low-Star / Fork Signal:** Rapidly maturing 885-commit MIT project with research rigor (`benchmark/`, `CITATION.cff`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Gold-standard implementation of wire-defined DAG context assembly, non-destructive pruning, and pre-send prompt inspection.

#### 50. `ericmjl/canvas-chat`
- **Repo:** `ericmjl/canvas-chat` — https://github.com/ericmjl/canvas-chat
- **Stars / Forks / Last Push / License:** 111★ / 24 forks / 2026-12-18 / None (921 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** Python FastAPI, LiteLLM, `llamabot`, PyMuPDF, Exa, Modal + vanilla JS/TS frontend with **Yjs CRDT (`crdt-graph.js`)**, **Pyodide (`pyodide-runner.js`)**, IndexedDB, SVG/HTML canvas, zero heavy SPA framework (`uvx canvas-chat launch`).
- **Features Touched:** #2, #4, #5, #6
- **What's Unique / Reusable Component or Pattern:** Built by a computational scientist (Eric Ma), it is packed with research-native patterns: **highlight-to-branch excerpt cards** (`highlight-utils.js`), multi-select context merging, auto-layout (`layout.js`), **Yjs CRDT graph persistence (`crdt-graph.js`)**, **in-browser Python execution nodes via Pyodide (`pyodide-runner.js`)**, PDF/URL upload handlers, and a clean **`node-registry.js` + `feature-plugin.js`** architecture!
- **Low-Star / Fork Signal:** `<500★` (111★) **921-commit** scientist-authored masterpiece with 7 active late-2026 forks!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Must audit `crdt-graph.js`, `highlight-utils.js`, `pyodide-runner.js`, and the pluggable node/feature registry (note: check license status before copying code).

#### 51. `shlokkhemani/rabbithole`
- **Repo:** `shlokkhemani/rabbithole` — https://github.com/shlokkhemani/rabbithole
- **Stars / Forks / Last Push / License:** 338★ / 48 forks / 2026-10-27 / MIT (320 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** JavaScript, lightweight custom canvas (zero React Flow/Tldraw bloat), **local Node MCP server**, `katex`, `@mermaid-js/tiny`, local filesystem storage (`~/.rabbithole/`).
- **Features Touched:** #1, #4, #6, #7
- **What's Unique / Reusable Component or Pattern:** **Dual-host architecture over one shared canvas engine** (`ARCHITECTURE.md`): runs either as a static BYOK web app *or* as a **local MCP server driven by Claude Code, Codex, or any MCP agent** while a local browser tab renders branching document nodes! Selecting any text inside a document spawns a child document node, and **`SPEC-AUTO-TIDY.md`** codifies deterministic canvas auto-tidying without disturbing user mental maps!
- **Low-Star / Fork Signal:** `<500★` (338★, 320 commits) ultra-clean MIT project with rich written specs (`ARCHITECTURE.md`, `SPEC-AUTO-TIDY.md`, `SPEC-MCP-EFFICIENCY.md`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Its MCP-driven dual-host canvas protocol and `SPEC-AUTO-TIDY.md` directly serve Features #1, #4, #6, and #7.

#### 52. `dovvnloading/Graphlink`
- **Repo:** `dovvnloading/Graphlink` — https://github.com/dovvnloading/Graphlink
- **Stars / Forks / Last Push / License:** 38★ / 4 forks / 2026-12-10 / MIT (1,159 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** Python, FastAPI, Uvicorn, desktop shell (`graphlink_desktop.py`), modular subsystems (`graphlink_chart_data.py`, `graphlink_chart_rendering.py`, `graphlink_execution_guard.py`, `graphlink_memory.py`, `graphlink_artifact_agent.py`), Ollama/llama.cpp + cloud APIs + MCP.
- **Features Touched:** #2, #3, #4, #6
- **What's Unique / Reusable Component or Pattern:** **38-star, 1,159-commit research-workbench monster**: branches conversations spatially across a canvas where **first-class executable nodes run Python, render interactive data charts, and search the web** alongside notes and replies—and hands multi-step workflows to a **budgeted, fully undoable workspace agent** guarded by `graphlink_execution_guard.py`!
- **Low-Star / Fork Signal:** **38★ / 1,159 commits** — one of the highest engineering-depth-to-star ratios discovered in Phase 1 (MIT!).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Directly bridges branching spatial chat (#4), live Python/chart nodes (#2), and budgeted undoable agents (#3/#6).

#### 53. `nikhils4/forkspace`
- **Repo:** `nikhils4/forkspace` — https://github.com/nikhils4/forkspace
- **Stars / Forks / Last Push / License:** 3★ / 0 forks / 2026-12-18 / MIT (681 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, React, Vite (`client/`), native macOS/iOS/Android shells, relay server, Claude Code agent plugin (`agent-plugin/`), Git worktrees.
- **Features Touched:** #1, #3, #4
- **What's Unique / Reusable Component or Pattern:** **3-star, 681-commit hidden gem for agentic co-branching**: run many Claude Code agents on one canvas, see at a glance which agent needs human attention, **branch from ANY conversation step while simultaneously branching the underlying Git code worktree**, review live diffs, and invoke an **adversary agent to try to break each change before you merge it**!
- **Low-Star / Fork Signal:** **3★ / 681 commits** (MIT, pushed Dec 18, 2026!) — extraordinary low-star discovery.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Solves the hardest problem in research-agent branching: keeping code/solver state synchronized when forking a chat turn!

#### 54. `interfacedreams/thinking-canvas`
- **Repo:** `interfacedreams/thinking-canvas` — https://github.com/interfacedreams/thinking-canvas
- **Stars / Forks / Last Push / License:** 35★ / 6 forks / 2026-07-29 / AGPL-3.0 (62 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Electron (`electron-vite`), TipTap, **Claude Agent SDK**, MCP, local Markdown filesystem (Obsidian-compatible), PDF/webpage reader.
- **Features Touched:** #1, #4, #5, #6
- **What's Unique / Reusable Component or Pattern:** Filesystem-rooted spatial canvas specifically wrapping the **Claude Agent SDK**: drop local Markdown files, PDFs, and web pages onto the canvas, read PDFs in split view, wire any resource node directly into parallel/forked chat nodes as live context, and leverage a built-in index memory system.
- **Low-Star / Fork Signal:** **35★** (62 commits) thoughtful local-first research canvas.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Great reference for wiring filesystem Markdown + PDF readers + Claude Agent SDK + MCP onto one spatial board (AGPL-3.0).

#### 55. `sidorovrv/BranchBoard`
- **Repo:** `sidorovrv/BranchBoard` — https://github.com/sidorovrv/BranchBoard
- **Stars / Forks / Last Push / License:** 21★ / 2 forks / 2026-10-28 / MIT (15 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Vite, Playwright tests, wraps **`claude`, `codex`, and `opencode` CLI tools** + Anthropic/OpenAI APIs, local disk board storage.
- **Features Touched:** #1, #4
- **What's Unique / Reusable Component or Pattern:** Explicitly bridges **wire-defined canvas context** with **model-agnostic CLI coding agents (`claude`, `codex`, `opencode`)**: run parallel chats side-by-side on a board, branch any answer, combine multiple branches' answers into a downstream synthesis node, and embed live **Code nodes** to inspect diffs right on the canvas.
- **Low-Star / Fork Signal:** **21★** MIT local-first agent canvas (pushed Oct 28, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Compact MIT blueprint for driving `claude`/`codex`/`opencode` CLIs behind canvas chat nodes + Code diff nodes.

#### 56. `LemonNekoGH/flow-chat`
- **Repo:** `LemonNekoGH/flow-chat` — https://github.com/LemonNekoGH/flow-chat
- **Stars / Forks / Last Push / License:** 153★ / 26 forks / 2026-12-10 / MIT (95 commits, **Archived**)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Vue, Vite, Dagre auto-layout, Drizzle ORM, Docker.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Clean, approachable Vue + Dagre flowchart chat supporting per-branch model switching, non-destructive forking, and text + image generation nodes.
- **Low-Star / Fork Signal:** `<500★` (153★, MIT, recently archived Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Dagre layout integration, but archived and superseded by `ThoughtDAG` and `OpenCove`.

#### 57. `tldraw/branching-chat-template`
- **Repo:** `tldraw/branching-chat-template` — https://github.com/tldraw/branching-chat-template
- **Stars / Forks / Last Push / License:** 17★ / 4 forks / 2026-12-02 / MIT (52 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, React, **tldraw SDK**, Vite, Radix, Cloudflare Workers, Vercel AI SDK (Gemini/OpenRouter).
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Official tldraw reference implementation for custom **port-connected conversational node shapes** on an infinite canvas: demonstrates custom shape bindings, branch-path ancestor traversal over tldraw arrows, and real-time streaming inside canvas shapes.
- **Low-Star / Fork Signal:** **17★** official low-profile starter kit (pushed Dec 2, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Essential benchmark if comparing `tldraw` custom shapes vs. `@xyflow/react` for our canvas UI (note tldraw SDK production watermark/license terms!).

#### 58. `tldraw/agent-template`
- **Repo:** `tldraw/agent-template` — https://github.com/tldraw/agent-template
- **Stars / Forks / Last Push / License:** 42★ / 7 forks / 2026-12-02 / MIT (53 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, React, **tldraw SDK**, Vite, Cloudflare Workers, Anthropic/Google/OpenAI SDKs.
- **Features Touched:** #3, #6
- **What's Unique / Reusable Component or Pattern:** Official starter kit teaching an LLM agent to **perceive viewport geometry, read canvas elements, manage a structured todo list, and programmatically create/update/re-layout shapes** on an infinite canvas—the exact interaction loop needed for an AI continuously reorganizing a Feature #6 knowledge canvas!
- **Low-Star / Fork Signal:** **42★** official starter kit (pushed Dec 2, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best reference for serializing a visual canvas viewport to an LLM and applying structured agent layout mutations.

#### 59. `tldraw/make-real`
- **Repo:** `tldraw/make-real` — https://github.com/tldraw/make-real
- **Stars / Forks / Last Push / License:** 5,405★ / 527 forks / 2026-02-18 / None (298 commits, **Archived**, Fork of `SawyerHood/draw-a-ui`)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Next.js, tldraw, Tailwind, Radix.
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** Pioneered capturing a freehand canvas selection as an image and streaming live interactive HTML/React preview iframes directly back onto the canvas (companion MIT/AGPL starter: `tldraw/make-real-starter`, 1,535★). Relevant conceptually for sketching a physical circuit/diagram and generating interactive plots/TikZ.
- **Low-Star / Fork Signal:** Historic high-star **GitHub fork** of `SawyerHood/draw-a-ui`; now archived.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Superseded for agent-canvas manipulation by `tldraw/agent-template`.

#### 60. `LittleLittleCloud/llm-canvas`
- **Repo:** `LittleLittleCloud/llm-canvas` — https://github.com/LittleLittleCloud/llm-canvas
- **Stars / Forks / Last Push / License:** 27★ / 2 forks / 2025-08-31 / None (52 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** Python (`llm-canvas` library + FastAPI + Uvicorn + typed schemas) + local Web UI (`web_ui/`).
- **Features Touched:** #3, #4
- **What's Unique / Reusable Component or Pattern:** Programmatic **"Git for conversations" Python SDK + infinite-canvas visualizer**: instantiate a `Canvas`, checkout `Branch` threads, commit message/tool-call nodes from Python scripts, and inspect branching agent tool-call flows locally in the web UI.
- **Low-Star / Fork Signal:** **27★** Python-first programmatic SDK + visualizer.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Nice Python programmatic tree-logging API for visualizing multi-branch agent runs; no explicit license file.

#### 61. `0718lol/branchlens`
- **Repo:** `0718lol/branchlens` — https://github.com/0718lol/branchlens
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-12-13 / MIT (4 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, React, `@xyflow/react`, Zustand, Vite, Vitest, Tailwind, Ollama/BYOK.
- **Features Touched:** #4, #6, #8
- **What's Unique / Reusable Component or Pattern:** Combines a multi-branch research canvas with **deterministic verbatim citation provenance**, PDF/arXiv import, and an automated **Planner → 3 Parallel Workers** research DAG loop documented in `docs/RFC-001-architecture.md`.
- **Low-Star / Fork Signal:** **0★** brand-new (Dec 13, 2026) MIT deep-research canvas prototype.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Only 4 commits so far, but `RFC-001-architecture.md` and verbatim citation anchoring are directly relevant to physics literature grounding (#8d).

#### 62. `Kaleab-Ayenew/chatvas`
- **Repo:** `Kaleab-Ayenew/chatvas` — https://github.com/Kaleab-Ayenew/chatvas
- **Stars / Forks / Last Push / License:** 49★ / 9 forks / 2026-04-22 / MIT (14 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** JavaScript, Electron (`electron-vite`), React, `@xyflow/react`.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Embeds real web ChatGPT sessions inside `@xyflow/react` nodes and automatically spawns connected child nodes whenever ChatGPT's native "branch in new chat" triggers—showing how web-wrapper harnesses can auto-capture branches spatially.
- **Low-Star / Fork Signal:** **49★** clever Electron webview wrapper.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clever browser-webview hook, but tied to ChatGPT web UI rather than open agent protocols.

#### 63. `TenCent46/hypratia`
- **Repo:** `TenCent46/hypratia` — https://github.com/TenCent46/hypratia
- **Stars / Forks / Last Push / License:** 7★ / 0 forks / 2026-05-15 / NOASSERTION (46 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Tauri 2 (macOS desktop), React Flow, CodeMirror, Vite, Obsidian plugin companion (`obsidian-plugin/`).
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** **Dual-pane linear-chat + spatial-canvas bridge**: right pane is a familiar streaming chat; left pane is an infinite canvas where every message, quoted PDF passage, or daily note drops as a draggable plain-Markdown node saved straight into an Obsidian vault!
- **Low-Star / Fork Signal:** **7★** (46 commits) thoughtfully designed chat-to-Obsidian spatial memory app (note dual/commercial license).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong UX pattern (split streaming chat + live spatial distillation canvas saving as plain Markdown), though commercial license limits reuse.

#### 64. `yule1048596-art/Branch-Chat` *(also published as `yule1048596-art/nonlinear-chat`)*
- **Repo:** `yule1048596-art/Branch-Chat` — https://github.com/yule1048596-art/Branch-Chat
- **Stars / Forks / Last Push / License:** 1★ / 0 forks / 2026-07-26 / MIT (22 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, React, `@xyflow/react`, Dagre, IndexedDB (`idb`), Zustand, Vite (zero backend).
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Crystal-clear **multi-parent DAG serialization**: any node can have *multiple parents* (merging conclusions from Branch A + Branch B); on send, it collects all ancestors, **topologically sorts them into a standard OpenAI-compatible `messages[]` array**, and displays a live bottom-bar preview of exact message count + token estimate before firing!
- **Low-Star / Fork Signal:** **1★** ultra-crisp 22-commit MIT reference implementation.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Minimal, dependency-light reference for multi-parent DAG topological sort → `messages[]` + live token preview.

#### 65. `KarimTalbi/Leinwand`
- **Repo:** `KarimTalbi/Leinwand` — https://github.com/KarimTalbi/Leinwand
- **Stars / Forks / Last Push / License:** 1★ / 0 forks / 2026-06-08 / None (372 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript (`frontend/` + `backend/`).
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** Introduces **three clean semantic canvas node primitives** over an ancestor-scoped DAG: `ChatNode` (only sees wired ancestors), `NoteNode` (free-form reference/constraint material injected via wires), and **`SummaryNode`** (explicitly condenses incoming branch history into a compact checkpoint before feeding downstream nodes!).
- **Low-Star / Fork Signal:** **1★ / 372 commits!!** Deeply iterated solo engineering project hiding at 1 star.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — First-class `SummaryNode` + `NoteNode` + `ChatNode` algebra is an elegant visual compaction mechanism for long physics explorations.

#### 66. `yibie/project-nodal`
- **Repo:** `yibie/project-nodal` — https://github.com/yibie/project-nodal
- **Stars / Forks / Last Push / License:** 24★ / 1 fork / 2026-01-27 / GPL-3.0 (18 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** JavaScript, React, Vite, Dexie (IndexedDB), Zustand, Tailwind.
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** Local-first browser infinite canvas structured around *"Space > Time"* — turns linear chats into spatial knowledge-graph clusters stored locally in Dexie.
- **Low-Star / Fork Signal:** **24★** indie experiment (18 commits, GPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good UX manifesto; `ThoughtDAG` and `canvas-chat` are far more mature implementations.

#### 67. `metaspartan/curiso`
- **Repo:** `metaspartan/curiso` — https://github.com/metaspartan/curiso
- **Stars / Forks / Last Push / License:** 250★ / 48 forks / 2025-01-30 / MIT (51 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, **Tauri** (`src-tauri/`), React, Radix UI, Vite; supports Ollama, vLLM, LM Studio, Exo, OpenAI, Anthropic, DeepSeek, Groq, OpenRouter.
- **Features Touched:** #1, #4
- **What's Unique / Reusable Component or Pattern:** Cross-platform MIT Tauri desktop infinite canvas wiring conversation nodes across 15+ local and cloud LLM providers without repeating context.
- **Low-Star / Fork Signal:** `<500★` (250★, 48 forks) popular early-2025 RabbitHole-style open-source Tauri app (unmaintained since Jan 2025).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Tauri shell, but stagnant since Jan 2025 and surpassed by `OpenCove` and `ThoughtDAG`.

#### 68. `vcmf/dim0`
- **Repo:** `vcmf/dim0` — https://github.com/vcmf/dim0
- **Stars / Forks / Last Push / License:** 237★ / 37 forks / 2026-11-18 / MIT (606 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript full-stack (`backend/` + custom high-scale infinite canvas), real-time collaboration, Iconify, mini-app runtime.
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** High-scale (thousands of nodes + **nested sub-boards**) infinite whiteboard combining freehand/geometric drawing, documents, mind maps, interactive mini-apps, and a **board-aware AI agent** that reads selected canvas nodes and writes structured results back onto the board!
- **Low-Star / Fork Signal:** `<500★` (237★, **606 commits**, MIT) polished open-source "thinking canvas."
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Worth studying its nested-board hierarchy and board-aware agent read/write contract at scale.

#### 69. `mshuffett/reflow`
- **Repo:** `mshuffett/reflow` — https://github.com/mshuffett/reflow
- **Stars / Forks / Last Push / License:** 3★ / 0 forks / 2026-07-07 / None (8 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript pnpm monorepo (`@reflow/core`, `apps/`, `packages/`), reactive DAG scheduler, React inline UI renderer, **MCP channels**.
- **Features Touched:** #2, #4, #5, #6
- **What's Unique / Reusable Component or Pattern:** **One live reactive DAG, three synchronized views**: a **notebook** of expression cells, a **canvas** of wired nodes, and **MCP channels** so Claude Code reads, edits, and subscribes to the running graph! Its dirty-propagation scheduler recomputes in **`O(affected subgraph)`** with memoized equality-pruned change events (directly mirroring Marimo + Workstream 02's Salsa incremental staleness propagation!), and even the chat assistant is built inside reactive cells!
- **Low-Star / Fork Signal:** **3★** visionary architecture uniting notebook + spatial canvas + reactive DAG + Claude Code MCP.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — `@reflow/core`'s `O(affected subgraph)` equality-pruned dirty-propagation engine is directly relevant to both Feature #2 (reactive figures) and Feature #6 (staleness cascades).

#### 70. `acrognale/llmtree`
- **Repo:** `acrognale/llmtree` — https://github.com/acrognale/llmtree
- **Stars / Forks / Last Push / License:** 23★ / 2 forks / 2024-08-25 / Apache-2.0 (6 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Electron, pnpm monorepo, Markdown + LaTeX rendering.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Early multi-canvas Electron desktop client placing forkable Markdown+LaTeX chats on an infinite canvas across OpenAI, Anthropic, and Groq.
- **Low-Star / Fork Signal:** **23★** (6 commits, stagnant since Aug 2024).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Superseded by `ThoughtDAG`, `canvas-chat`, and `OpenCove`.

#### 71. `SomSamantray/ai-canvas-branching`
- **Repo:** `SomSamantray/ai-canvas-branching` — https://github.com/SomSamantray/ai-canvas-branching
- **Stars / Forks / Last Push / License:** 2★ / 0 forks / 2025-10-26 / None (4 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, Next.js, React Flow, Dagre + D3-force (`D3-FORCE-IMPLEMENTATION.md`), Zustand, Radix.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Text-selection child-node spawning on React Flow with explicit design write-ups on collision-avoidance positioning (`D3-FORCE-IMPLEMENTATION.md`, `VERTICAL-STACKING.md`, `CONTEXT-SYSTEM.md`).
- **Low-Star / Fork Signal:** **2★** (4 commits) weekend prototype.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Too thin (4 commits, no license); `canvas-chat` and `ThoughtDAG` cover the same ground far more solidly.

#### 72. `langchain-ai/open-canvas`
- **Repo:** `langchain-ai/open-canvas` — https://github.com/langchain-ai/open-canvas
- **Stars / Forks / Last Push / License:** 5,473★ / 878 forks / 2026-02-25 / MIT (694 commits, **Archived**)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, LangGraph, Hono, Yjs, Next.js/Turborepo.
- **Features Touched:** #4, #5
- **What's Unique / Reusable Component or Pattern:** Open-source clone of OpenAI's side-by-side document "Canvas" (not a 2D node graph): pairs chat + live code/Markdown artifact co-editing with a **background reflection agent** storing user style rules and insights in a shared memory store.
- **Low-Star / Fork Signal:** High-star archived LangChain reference (5.4k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for side-by-side artifact co-editing and reflection memory, but archived and not a branching/graph canvas.

#### 73. `mikefey/graph-chat`
- **Repo:** `mikefey/graph-chat` — https://github.com/mikefey/graph-chat
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-10-03 / None (5 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** TypeScript, D3 force-directed graph, Express, Vite.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Renders every message as a node in a live D3 force-directed graph where clicking any earlier node immediately branches a new thread from that point.
- **Low-Star / Fork Signal:** **0★** (5 commits) minimal experiment.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Force-directed layouts constantly drift and destroy spatial memory for readable text cards (an explicit anti-pattern vs. layered/pinned layouts).

#### 74. `Endboss-Entertainment/brain_chat`
- **Repo:** `Endboss-Entertainment/brain_chat` — https://github.com/Endboss-Entertainment/brain_chat
- **Stars / Forks / Last Push / License:** 2★ / 0 forks / 2026-04-24 / MIT (20 commits)
- **Category:** Spatial Canvas Chat
- **Tech Stack:** Rust, `egui`, Tokio, Ollama + Claude API.
- **Features Touched:** #4
- **What's Unique / Reusable Component or Pattern:** Pure-Rust `egui` mindmap-style branching canvas connecting local Ollama and Claude APIs simultaneously.
- **Low-Star / Fork Signal:** **2★** (20 commits); README explicitly warns it is a rough vibe-coded prototype.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Author disclaims architecture; `Tapestry-Loom` is a far better Rust/`egui` reference.

---

## Part III — Detailed Catalog: Discourse Graphs, Epistemic/Claim Graphs & GraphRAG Visualizers (29 Repos)

### III.A. Discourse Graphs Ecosystem (5 Repos)

#### 75. `DiscourseGraphs/discourse-graph`
- **Repo:** `DiscourseGraphs/discourse-graph` — https://github.com/DiscourseGraphs/discourse-graph
- **Stars / Forks / Last Push / License:** 54★ / 9 forks / 2026-12-18 / Apache-2.0 (1,961 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, Turborepo monorepo (`apps/obsidian`, `apps/roam`, shared packages), Tailwind, optional Supabase/PostgreSQL sync, Tldraw canvas integration.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **The canonical open-source implementation of Joel Chan's Discourse Graphs protocol** for scientific sensemaking (1,961 commits!): enforces strict ontological separation between atomic **Questions, Claims, Evidence, and Sources** linked by **reified typed epistemic relations** (`supports`, `opposes`, `informs`) across local Markdown/Roam vaults with optional lab-wide Postgres sync!
- **Low-Star / Fork Signal:** `<100★` (54★) yet **1,961 commits** and active research-lab adoption (pushed Dec 18, 2026); 6 active 2026 community forks!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Direct ontological foundation for Feature #6's Layer-2 Epistemic Graph (cross-aligned with Workstream 02).

#### 76. `DiscourseGraphs/discourse-graph-obsidian`
- **Repo:** `DiscourseGraphs/discourse-graph-obsidian` — https://github.com/DiscourseGraphs/discourse-graph-obsidian
- **Stars / Forks / Last Push / License:** 32★ / 3 forks / 2026-12-16 / Apache-2.0 (54 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** JavaScript/TypeScript, Obsidian plugin, **tldraw**, CodeMirror, Vite, Tailwind, Vitest, Datacore query engine.
- **Features Touched:** #5, #6, #8
- **What's Unique / Reusable Component or Pattern:** Dedicated local-first Obsidian Discourse Graph plugin pairing **plain Markdown YAML frontmatter** for atomic Q/C/E/H nodes with **embedded tldraw spatial canvases** and live **Datacore** structural queries over typed scientific arguments!
- **Low-Star / Fork Signal:** **32★** actively developed (pushed Dec 16, 2026) Apache-2.0 plugin.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Inspect how it binds plain-text Markdown frontmatter nodes and reified relations directly onto tldraw spatial canvases without duplicating truth.

#### 77. `DiscourseGraphs/dgai`
- **Repo:** `DiscourseGraphs/dgai` — https://github.com/DiscourseGraphs/dgai
- **Stars / Forks / Last Push / License:** 3★ / 0 forks / 2025-04-25 / None (353 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** ClojureScript (`shadow-cljs`), **Cytoscape.js**, Roam Research plugin.
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** Lab-customized LLM chat that pulls structured Discourse Graph blocks/subtrees into a dedicated Context pane, visualizes relations with Cytoscape, and proposes typed graph additions directly from chat turns.
- **Low-Star / Fork Signal:** **3★** (353 commits!) real scientific-lab internal open-source tool.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — ClojureScript/Roam stack limits code reuse, but its 3-pane Context/Chat/Graph extraction loop is worth noting.

#### 78. `LuciusChen/discourse-graphs`
- **Repo:** `LuciusChen/discourse-graphs` — https://github.com/LuciusChen/discourse-graphs
- **Stars / Forks / Last Push / License:** 22★ / 2 forks / 2026-12-16 / GPL-3.0 (49 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Emacs Lisp (`org-mode`) + interactive web graph visualizer (`discourse-graphs-ui/`).
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** Clean plain-text (`org-mode`) implementation of Questions/Claims/Evidence/Sources + `supports`/`opposes`/`informs` edges with a companion browser graph viewer—proving how cleanly Discourse Graphs map onto plain Git-tracked text files!
- **Low-Star / Fork Signal:** **22★** fresh Dec 2026 indie implementation.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Nice plain-text serialization & web viewer companion to `DiscourseGraphs/discourse-graph`.

#### 79. `sawhney17/logseq-discourse-graphs`
- **Repo:** `sawhney17/logseq-discourse-graphs` — https://github.com/sawhney17/logseq-discourse-graphs
- **Stars / Forks / Last Push / License:** 14★ / 1 fork / 2023-12-14 / MIT (50 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, Vite, Logseq plugin.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Auto-populates a **"Discourse Context"** panel at the bottom of every page based on `discourse-type` properties (`Evidence`, `Claim`, `Question`) and typed relations.
- **Low-Star / Fork Signal:** **14★** older 2023 Logseq port.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Unmaintained since 2023; superseded by `DiscourseGraphs/discourse-graph-obsidian`.

---

### III.B. Epistemic, Belief-Propagation, Claim & Argument Graphs (13 Repos)

#### 80. `hotherio/claimgraph`
- **Repo:** `hotherio/claimgraph` — https://github.com/hotherio/claimgraph
- **Stars / Forks / Last Push / License:** 1★ / 0 forks / 2026-11-24 / MIT (38 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python, JSON Schema (`schema/`), Git commit trailers (**Conventional Knowledge Commits — CKC**), graph visualizer.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **1-star conceptual jackpot for Feature #6 staleness propagation!** Encodes formal knowledge claims (theorems, lemmas, definitions, conjectures, empirical findings) and `Depends-On` / `Assumes` edges as Git trailers, then rebuilds the DAG to answer two exact physics questions: (1) **Effective status** = minimum over transitive dependency closure (just like Lean's `#print axioms`!), and (2) **Blast radius (`affected claims`)** = every downstream claim put *in question* if an assumption or lemma falls!
- **Low-Star / Fork Signal:** **1★** (38 commits, MIT, pushed Nov 24, 2026) — astonishingly aligned with theoretical physics verification!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Compact Python codebase + formal schema (`schema/`) directly answering transitive effective-status and refutation blast-radius propagation.

#### 81. `ModernRelay/omnigraph`
- **Repo:** `ModernRelay/omnigraph` — https://github.com/ModernRelay/omnigraph
- **Stars / Forks / Last Push / License:** 3,568★ / 327 forks / 2026-12-18 / MIT (1,742 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** **Rust**, **Lance** open columnar object-storage format, unified Vector + BM25 + Graph retrieval engine, CLI + Studio UI.
- **Features Touched:** #6, #7
- **What's Unique / Reusable Component or Pattern:** Purpose-built for **long-horizon multi-agent research**: an object-storage-native typed-ontology graph database with **first-class Git-style branching, diffing, and merging** over graph state! Agents can propose graph reorganizations on a branch, diff them visually, and merge them cleanly while sharing one durable typed world model.
- **Low-Star / Fork Signal:** High-momentum 2026 MIT Rust infrastructure (3.56k★, 1,742 commits, pushed Dec 18, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Directly addresses the hardest storage requirement of Feature #6 ("continuously reorganized knowledge graph with PR-like graph diffs & branches").

#### 82. `aaronsb/knowledge-graph-system` *(Kappa Graph — $\kappa(G)$)*
- **Repo:** `aaronsb/knowledge-graph-system` — https://github.com/aaronsb/knowledge-graph-system
- **Stars / Forks / Last Push / License:** 131★ / 22 forks / 2026-10-02 / Apache-2.0 (3,005 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python backend, React + D3 interactive canvas, `kg` CLI, **MCP server**, optional **FUSE filesystem**!
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **3,005-commit epistemic graph engine** where *"knowledge has weight"*: computes **grounding strength** from supporting vs. contradicting evidence, **explicitly preserves disagreement** (never silently overwriting contested claims), traces every concept back to source passages, and exposes the graph via MCP *and* a mountable FUSE filesystem!
- **Low-Star / Fork Signal:** `<500★` (131★) **3,005-commit** Apache-2.0 heavyweight!
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Exceptional reference for preserving conflicting physical interpretations/results alongside source grounding and MCP integration.

#### 83. `daniel-ospina/tortoise`
- **Repo:** `daniel-ospina/tortoise` — https://github.com/daniel-ospina/tortoise
- **Stars / Forks / Last Push / License:** 41★ / 10 forks / 2026-12-19 / NOASSERTION (9,487 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python, FastAPI, W3C SKOS taxonomies, `.claude-plugin`, `.mcp.json`.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **41-star, 9,487-commit (!)** Semantic + Epistemic + Episodic + Procedural Graph Engine: models 5 core entities (`Subject`, `Object`, `Point`, `Event`, `Source`) with **Evidence Propagation (EP)** computing queryable belief confidence across supporting/refuting claims anchored to **`T0`–`T4` source credibility tiers**!
- **Low-Star / Fork Signal:** **41★ / 9,487 commits** (pushed Dec 19, 2026!) — extraordinary industrial-scale epistemic engine (check custom license).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its Evidence Propagation (EP) algorithm and `T0`–`T4` provenance credibility hierarchy for grading analytical vs. numerical vs. formal Lean evidence.

#### 84. `DreamC0der-AI/ddag` *(Decompose DAG)*
- **Repo:** `DreamC0der-AI/ddag` — https://github.com/DreamC0der-AI/ddag
- **Stars / Forks / Last Push / License:** 4★ / 2 forks / 2026-10-08 / MIT (22 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, Vite, MCP server (`plugin/`), live web dashboard + 3D graph viewer (`graph3d.html`), `ALGORITHMS.md`, `DESIGN.md`, `DOCTRINE.md`.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **Anti-sloppy-agent epistemic scaffold**: decomposes any goal into a **DAG of verifiable claims**, forces agents (over MCP) to verify claims **bottom-up against concrete evidence** before marking parent claims complete, and preserves a replayable audit log **including hypotheses/decisions that turned out wrong** (directly solving Feature #8e negative-result capture and ARFT/HackBench reward hacking!).
- **Low-Star / Fork Signal:** **4★** MIT gem with crisp written doctrine (`ALGORITHMS.md`, `DESIGN.md`, `DOCTRINE.md`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Bottom-up evidence-gated claim verification over MCP is tailor-made for theoretical/computational physics verification contracts.

#### 85. `mskayyali/nodepad`
- **Repo:** `mskayyali/nodepad` — https://github.com/mskayyali/nodepad
- **Stars / Forks / Last Push / License:** 1,079★ / 164 forks / 2026-07-20 / MIT (91 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, Next.js, D3, Radix, Tailwind, Vercel AI SDK.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** **Ambient/quiet background AI sensemaking**: instead of a chat box demanding turns, you drop atomic notes onto a spatial canvas while a background AI silently classifies them (`claim`, `question`, `thesis`, `hypothesis`), proposes edges, surfaces unspoken gaps, and synthesizes emergent insights—while the human retains layout control.
- **Low-Star / Fork Signal:** Widely praised 1k★ MIT design experiment.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Crucial UX counterbalance to chat-centric canvases: shows how background AI can continuously organize Feature #6 without hijack/disorientation.

#### 86. `argdown/argdown`
- **Repo:** `argdown/argdown` — https://github.com/argdown/argdown
- **Stars / Forks / Last Push / License:** 1,067★ / 54 forks / 2026-12-16 / MIT (1,094 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, Markdown-compatible DSL parser, DOT/Viz.js/Dagre/SVG/PDF map compiler, VS Code extension.
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** Mature (1,094 commits) **plain-text Markdown-like DSL for complex premise-conclusion argumentation** that live-compiles into visual argument maps (support, attack, undercut, contradictory relations) and embeds seamlessly inside Markdown/Git repos!
- **Low-Star / Fork Signal:** Mature MIT standard (1k★, active Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Ideal reference for a human-and-LLM-editable plain-text logical argument syntax that stays diffable in Git and auto-renders to visual maps.

#### 87. `recap-utr/arguemapper`
- **Repo:** `recap-utr/arguemapper` — https://github.com/recap-utr/arguemapper
- **Stars / Forks / Last Push / License:** 13★ / 4 forks / 2026-12-18 / MIT (995 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, React, **`@xyflow/react`**, **`elkjs`**, IndexedDB (`idb`), Zustand, Vite, Nix flake, Protobuf (`arguebuf`).
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** **13-star, 995-commit academic gem (University of Trier)**: ships **three embeddable React components** built on `@xyflow/react` + **`elkjs`** auto-layout to interactively convert plain text (e.g., paper excerpts) into structured argument graphs with zero backend!
- **Low-Star / Fork Signal:** **13★ / 995 commits** (MIT, pushed Dec 18, 2026!) — production-hardened React Flow + ELKjs argument-graph UI hiding in plain sight.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Directly inspect its `@xyflow/react` + `elkjs` embeddable graph components and `arguebuf` schema (exact visual stack recommended by Workstream 02!).

#### 88. `namin/argir`
- **Repo:** `namin/argir` — https://github.com/namin/argir
- **Stars / Forks / Last Push / License:** 7★ / 0 forks / 2025-12-25 / None (160 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python (`server.py`, `frontend/`), **Clingo (Answer Set Programming)**, **E-prover (First-Order Logic / TPTP)**.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **Formal logic meets argument graphs**: compiles natural language → typed Argument IR → Dung Argumentation Framework semantics (Clingo ASP) → First-Order Logic (E-prover) to formally diagnose **unsupported inferences, circularity, and contradictions**, and even **abduce minimal missing premises** that make conclusions provable!
- **Low-Star / Fork Signal:** **7★** (160 commits) Harvard/academic research system (`namin`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Extraordinary blueprint for formally linting informal physics argument graphs for hidden assumptions and circularity before formalizing in Lean.

#### 89. `arguman/arguman.org`
- **Repo:** `arguman/arguman.org` — https://github.com/arguman/arguman.org
- **Stars / Forks / Last Push / License:** 1,420★ / 148 forks / 2022-03-05 / NOASSERTION (694 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python (Django), JavaScript, Docker.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Classic collaborative web platform organizing contentions as nested `because` / `but` / `however` premise trees with visual fallacy tagging.
- **Low-Star / Fork Signal:** Well-known older open platform (stagnant since 2022).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good UX taxonomy for contention trees, but aging Django stack.

#### 90. `microsoft/showwhy`
- **Repo:** `microsoft/showwhy` — https://github.com/microsoft/showwhy
- **Stars / Forks / Last Push / License:** 221★ / 28 forks / 2025-12-17 / MIT (1,342 commits, **Archived**)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, React, Microsoft Research DoWhy causal inference suite.
- **Features Touched:** #2, #6
- **What's Unique / Reusable Component or Pattern:** No-code multi-stage visual workbench guiding scientists through causal DAG specification, refutation tests, and sensitivity checks alongside data wrangling.
- **Low-Star / Fork Signal:** `<500★` (221★, 1,342 commits, archived Dec 2025).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for pairing explicit assumption DAGs with automated numerical refutation tests.

#### 91. `Jajaho/zotero-citation-graph`
- **Repo:** `Jajaho/zotero-citation-graph` — https://github.com/Jajaho/zotero-citation-graph
- **Stars / Forks / Last Push / License:** 27★ / 1 fork / 2026-11-27 / AGPL-3.0 (251 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** JavaScript, native Zotero 7/8 addon, OpenAlex local metadata enrichment, force-directed canvas.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** Offline-first, FOSS alternative to Connected Papers / ResearchRabbit running **directly inside the user's local Zotero library** (which Harry actively uses!) to visualize local paper clusters and missing foundational citations.
- **Low-Star / Fork Signal:** **27★** (251 commits, CI + smoke tests, pushed Nov 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — High practical synergy with Harry's Zotero workflow (#8d), though AGPL-3.0 and citation-only (not claim-level).

#### 92. `tmc/arxiv`
- **Repo:** `tmc/arxiv` — https://github.com/tmc/arxiv
- **Stars / Forks / Last Push / License:** 4★ / 3 forks / 2026-05-06 / MIT (15 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Go CLI + local web server, OAI-PMH sync, full-text search, TeX source + PDF cache, D3.js citation graph.
- **Features Touched:** #5, #8
- **What's Unique / Reusable Component or Pattern:** Lightweight offline arXiv cache fetching **raw LaTeX sources** alongside PDFs, extracting citation links locally (`citations.go`, `refs.go`), and serving a local D3 citation graph UI.
- **Low-Star / Fork Signal:** **4★** clean MIT Go utility.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Fetching raw arXiv TeX sources (instead of lossy PDF OCR) is a great detail to adopt for physics literature ingestion (#8d).

---

### III.C. GraphRAG & Agentic Research Knowledge Graph Visualizers (11 Repos)

#### 93. `HKUDS/LightRAG`
- **Repo:** `HKUDS/LightRAG` — https://github.com/HKUDS/LightRAG
- **Stars / Forks / Last Push / License:** 41,225★ / 5,927 forks / 2026-12-18 / MIT (14,468 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python backend + React WebUI (`lightrag_webui/`) powered by **Sigma.js (`@react-sigma/core`, `minimap`, `graph-search`, `layout-forceatlas2`, `layout-noverlap`)**, **Graphology**, Radix UI, **KaTeX**, Mermaid, Zustand.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Unlike pure-backend RAG repos, `lightrag_webui/` is a **battle-tested, MIT-licensed WebGL Sigma.js + Graphology knowledge-graph UI** with interactive node/edge editing, ForceAtlas2/Noverlap layouts, search, minimap, and KaTeX math—proven to stay smooth at thousands of entities where SVG/React Flow lags!
- **Low-Star / Fork Signal:** Major MIT GraphRAG leader (41k★).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit `lightrag_webui/` specifically as the high-scale WebGL/Sigma.js zoom-out macro-view companion to React Flow's rich detail cards.

#### 94. `lyon-industries/graphrag-workbench`
- **Repo:** `lyon-industries/graphrag-workbench` — https://github.com/lyon-industries/graphrag-workbench
- **Stars / Forks / Last Push / License:** 752★ / 91 forks / 2026-07-18 / MIT (14 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, Next.js, Three.js 3D graph, Radix, Microsoft GraphRAG 3.1 (`uv`), local Ollama + OpenAI presets.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Wraps Microsoft GraphRAG in a local workbench with live indexing terminal and Three.js graph explorer surfacing **entity evidence, Leiden community hierarchies, and strongest relationships** inline without leaving the graph.
- **Low-Star / Fork Signal:** Active 2026 MIT visualizer (752★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good community-hierarchy inspection panel; 3D force graphs generally underperform 2D structured layouts for scientific arguments.

#### 95. `noworneverev/graphrag-visualizer`
- **Repo:** `noworneverev/graphrag-visualizer` — https://github.com/noworneverev/graphrag-visualizer
- **Stars / Forks / Last Push / License:** 431★ / 59 forks / 2026-02-25 / MIT (51 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, React, `react-force-graph` (2D/3D), client-side Apache Parquet reader.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Zero-backend static web visualizer that reads GraphRAG `.parquet` artifacts directly in the browser to explore entities, text units, and communities.
- **Low-Star / Fork Signal:** `<500★` (431★) clean MIT client-side Parquet graph explorer.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for reading Parquet graph artifacts directly in browser without a graph DB server.

#### 96. `Brusdeylins/graphiti-ui`
- **Repo:** `Brusdeylins/graphiti-ui` — https://github.com/Brusdeylins/graphiti-ui
- **Stars / Forks / Last Push / License:** 9★ / 3 forks / 2026-10-24 / None (112 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript frontend + Python FastAPI/Pydantic backend, FalkorDB, MCP Server, Docker.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Dedicated visual admin UI for **Graphiti temporal knowledge graphs** (paired with the author's fork `Brusdeylins/graphiti` adding CRUD + multi-graph FalkorDB fixes): provides 2D/3D graph visualization with live node/edge CRUD, Cypher query editor, and ingestion episode timeline inspection.
- **Low-Star / Fork Signal:** **9★** (112 commits!) paired with an active upstream fork (`Brusdeylins/graphiti`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Shows the exact missing CRUD/UI surface required to make temporal KGs like Graphiti inspectable by humans.

#### 97. `getzep/graphiti`
- **Repo:** `getzep/graphiti` — https://github.com/getzep/graphiti
- **Stars / Forks / Last Push / License:** 33,668★ / 3,490 forks / 2026-12-18 / Apache-2.0 (1,146 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python, Pydantic, Neo4j / FalkorDB / Neptune, OpenTelemetry.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Gold-standard **bi-temporal knowledge graph schema**: every edge tracks `valid_at` and `invalid_at` timestamps so when new evidence supersedes an older claim, the old edge is **invalidated (superseded) rather than deleted**, preserving full historical epistemic evolution! (No native visual UI—requires `graphiti-ui` or Neo4j Browser.)
- **Low-Star / Fork Signal:** Major Apache-2.0 temporal KG engine (33.6k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Adopt its bi-temporal edge invalidation fields (`valid_from`, `superseded_at`, `superseded_by`) in our plain-text/SQLite graph schema without deploying Neo4j.

#### 98. `topoteretes/cognee`
- **Repo:** `topoteretes/cognee` — https://github.com/topoteretes/cognee
- **Stars / Forks / Last Push / License:** 34,075★ / 3,626 forks / 2026-12-18 / Apache-2.0 (13,833 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python, Pydantic, hybrid vector + graph stores, ontology grounding, Claude Code & MCP plugins.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Self-hosted long-term agent memory combining ontology-grounded KGs with small local CPU models and first-party Claude Code MCP hooks.
- **Low-Star / Fork Signal:** Major Apache-2.0 agent memory platform (34k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong ontology-grounding & Claude Code MCP ergonomics, but extraction-driven entity graphs still risk scientific hairballs without explicit Discourse/Claim schemas.

#### 99. `neo4j-labs/llm-graph-builder`
- **Repo:** `neo4j-labs/llm-graph-builder` — https://github.com/neo4j-labs/llm-graph-builder
- **Stars / Forks / Last Push / License:** 5,346★ / 888 forks / 2026-12-10 / Apache-2.0 (1,361 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python backend, React frontend, Neo4j 5.23+ (APOC), LangChain, Docker.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Polished schema-injected PDF/doc → Neo4j KG builder with interactive graph exploration and grounded Q&A.
- **Low-Star / Fork Signal:** Official Neo4j Labs reference (5.3k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Heavy Neo4j server dependency conflicts with our local-first Git-tracked physics repo architecture.

#### 100. `noduslabs/infranodus`
- **Repo:** `noduslabs/infranodus` — https://github.com/noduslabs/infranodus
- **Stars / Forks / Last Push / License:** 49★ / 16 forks / 2026-02-23 / NOASSERTION (1,501 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** JavaScript, Node.js, Express, Neo4j, **Sigma.js**, **Graphology**.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Applies network-science **betweenness centrality & modularity community detection** to surface **structural gaps ("blind spots")** between loosely connected topic clusters—a genuinely clever algorithmic trigger for suggesting research questions bridging two disconnected physical regimes!
- **Low-Star / Fork Signal:** **49★** (1,501 commits; note repo is the older open-source base of the commercial InfraNodus service).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow the Graphology structural-gap detection algorithm; codebase itself is dated.

#### 101. `dooa-ansari/GraphRag-Chats`
- **Repo:** `dooa-ansari/GraphRag-Chats` — https://github.com/dooa-ansari/GraphRag-Chats
- **Stars / Forks / Last Push / License:** 3★ / 0 forks / 2026-11-16 / MIT (41 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** TypeScript, React Flow (`frontend-chats/`), Neo4j, Docker Compose.
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** Lets the human **manually construct and edit a typed knowledge graph on a React Flow canvas** (name, type, properties, labeled edges), embeds nodes for semantic entry-point retrieval, and executes **live graph traversal at query time** (so edits to graph topology immediately change LLM answers without re-embedding!).
- **Low-Star / Fork Signal:** **3★** (41 commits, MIT, pushed Nov 16, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean separation between vector entry-point search and live-graph traversal after human edits.

#### 102. `KKenny0/GraphRAGxplorer`
- **Repo:** `KKenny0/GraphRAGxplorer` — https://github.com/KKenny0/GraphRAGxplorer
- **Stars / Forks / Last Push / License:** 2★ / 1 fork / 2024-12-04 / MIT (3 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python, Streamlit, Sentence Transformers / Ollama.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Simple Streamlit prototype computing PageRank, Betweenness centrality, and path extraction over small document KGs.
- **Low-Star / Fork Signal:** **2★** (3 commits, 2024).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Superseded by `LightRAG` WebUI and `graphrag-workbench`.

#### 103. `MODSetter/SurfSense`
- **Repo:** `MODSetter/SurfSense` — https://github.com/MODSetter/SurfSense
- **Stars / Forks / Last Push / License:** 17,520★ / 1,739 forks / 2026-12-19 / Apache-2.0 (12,378 commits)
- **Category:** Discourse/Research Graph
- **Tech Stack:** Python, TypeScript, Docling local PDF/document parser, local OCR/embeddings, Ollama/llama.cpp, Docker/Desktop.
- **Features Touched:** #5, #8
- **What's Unique / Reusable Component or Pattern:** Leading air-gapped open-source NotebookLM alternative with strong local Docling parsing, tracked-change document redlining/comments, and source-grounded citations—though linear/document-centric rather than spatial-graph-centric.
- **Low-Star / Fork Signal:** Major Apache-2.0 local research suite (17.5k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for local Docling PDF ingestion + tracked-comment redlining (#5/#8d), not for spatial knowledge graphs.

---

## Part IV — Detailed Catalog: Formal Math & Proof Dependency Visualizers (15 Repos)

#### 104. `PatrickMassot/leanblueprint`
- **Repo:** `PatrickMassot/leanblueprint` — https://github.com/PatrickMassot/leanblueprint
- **Stars / Forks / Last Push / License:** 416★ / 69 forks / 2025-12-23 / Apache-2.0 (157 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Python, `plasTeX`, Graphviz (`dep_graph_document.html`), Sass/HTML/JS, LaTeX macros (`\lean`, `\uses`, `\leanok`, `\proves`).
- **Features Touched:** #5, #6, #8
- **What's Unique / Reusable Component or Pattern:** The battle-tested gold standard powering Terence Tao's PFR formalization and Sphere Eversion: bridges **informal LaTeX mathematics** with **formal Lean 4 declarations** via lightweight LaTeX macros and renders a color-coded interactive dependency graph (white = unstated, blue border = ready to formalize, green fill = proved without `sorry`!). Directly models how theoretical physics papers can track status across informal TeX → CAS → numerical cross-check → Lean 4!
- **Low-Star / Fork Signal:** `<500★` (416★) massively influential math-community standard; spawned `rocqblueprint` fork and `LeanArchitect` / `verso-blueprint`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Essential reference for informal-LaTeX ↔ formal-proof status visual semantics (node color/border encoding ready-to-prove vs. verified).

#### 105. `reiniscirpons/rocqblueprint`
- **Repo:** `reiniscirpons/rocqblueprint` — https://github.com/reiniscirpons/rocqblueprint
- **Stars / Forks / Last Push / License:** 5★ / 0 forks / 2025-12-05 / Apache-2.0 (156 commits, **Fork** of `PatrickMassot/leanblueprint`)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Python, `plasTeX`, Rocq/Coq metadata integration.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** Demonstrates how cleanly the `leanblueprint` dependency-graph visualization paradigm generalizes beyond Lean 4 to another proof assistant (Rocq/Coq)—showing that the blueprint visual grammar is proof-backend agnostic!
- **Low-Star / Fork Signal:** **5★ direct GitHub fork** of `PatrickMassot/leanblueprint`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Confirms backend-agnostic blueprint extensibility; audit `leanblueprint` / `LeanArchitect` / `verso-blueprint` instead.

#### 106. `leanprover/verso-blueprint`
- **Repo:** `leanprover/verso-blueprint` — https://github.com/leanprover/verso-blueprint
- **Stars / Forks / Last Push / License:** 52★ / 9 forks / 2026-12-18 / None (1,139 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Lean 4, **Verso** document language, Node/HTML static web viewer (`static-web/`), built-in `skills/`.
- **Features Touched:** #5, #6, #8
- **What's Unique / Reusable Component or Pattern:** **Official Lean-native successor to plasTeX `leanblueprint` (1,139 commits!)**: eliminates brittle plasTeX setups by authoring blueprints directly in Verso, automatically tracking `sorry` states and declaration progress, rendering interactive dependency graphs & progress summaries, and even supporting **optional attached TeX, Markdown, or Rust code blocks on labeled nodes for mixed-language exposition**!
- **Low-Star / Fork Signal:** `<100★` (52★) **1,139-commit** official `leanprover` org flagship (pushed Dec 18, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Mixed-language attachments (Lean + TeX + Markdown + code on labeled dependency nodes) directly mirror our physics paper-to-formalization bridge!

#### 107. `hanwenzhu/LeanArchitect`
- **Repo:** `hanwenzhu/LeanArchitect` — https://github.com/hanwenzhu/LeanArchitect
- **Stars / Forks / Last Push / License:** 99★ / 12 forks / 2026-12-17 / Apache-2.0 (113 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Lean 4 metaprogramming (`@[blueprint]` attribute), `doc-gen4`-inspired extractor, synchronized LaTeX exporter.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **Inverts the manual LaTeX blueprint bottleneck**: instead of hand-maintaining `\uses{}` edges in TeX (which constantly drift out of sync with code), you annotate Lean declarations with `@[blueprint]` and `LeanArchitect` **automatically extracts exact machine-checked dependency edges from Lean proof terms** and exports synchronized LaTeX blueprint nodes!
- **Low-Star / Fork Signal:** `<100★` (99★, Apache-2.0, active Dec 17, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Exemplifies our core design principle from Workstream 02: auto-extract machine-verifiable dependencies from formal artifacts rather than trusting hand-maintained prose links.

#### 108. `NyxFoundation/lean-atlas`
- **Repo:** `NyxFoundation/lean-atlas` — https://github.com/NyxFoundation/lean-atlas
- **Stars / Forks / Last Push / License:** 28★ / 4 forks / 2026-05-03 / MIT (4 commits, paper `arXiv:2604.16347`)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Lean 4 extractor (`LeanAtlas/`) + TypeScript interactive web viewer (`web/`).
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **Built specifically for Human-AI collaborative formalization & hairball elimination!** Classifies edges into **type-level vs. value-level dependencies** and introduces **Lean Compass**, an algorithm that slices **semantic "review cones"** for any target theorem—achieving a **93.8% graph reduction** (e.g., 227 nodes → 14 critical semantic verification targets) so a human physicist/mathematician verifies *only* the statements/definitions that matter rather than drowning in AI-generated helper lemmas!
- **Low-Star / Fork Signal:** **28★** MIT research gem (`arXiv:2604.16347`) from Kyoto University / NyxFoundation.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — **Lean Compass review-cone slicing** is the single best concrete algorithm discovered for preventing knowledge-graph hairballs during AI-accelerated research!

#### 109. `Paper-Proof/paperproof`
- **Repo:** `Paper-Proof/paperproof` — https://github.com/Paper-Proof/paperproof
- **Stars / Forks / Last Push / License:** 565★ / 18 forks / 2026-11-24 / MIT (1,048 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Lean 4 server plugin (`lean/`) + TypeScript React UI (`app/`, `embed/`, `extension/` — VS Code extension + standalone embeddable web component!).
- **Features Touched:** #5, #6, #8
- **What's Unique / Reusable Component or Pattern:** Transforms cryptic linear Lean 4 tactic states into an **interactive pen-and-paper branching proof tree** tracking how hypotheses and goals evolve across `apply`, `have`, `intro`, `rw`, and `cases`—and ships an **`embed/` component** so micro-level proof trees can be embedded right inside external web canvases!
- **Low-Star / Fork Signal:** Mature MIT standard (565★, 1,048 commits).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit `embed/` and its tactic-tree diff layout as the micro-level proof viewer nested inside macro-level Feature #6 knowledge nodes.

#### 110. `leanprover-community/ProofWidgets4`
- **Repo:** `leanprover-community/ProofWidgets4` — https://github.com/leanprover-community/ProofWidgets4
- **Stars / Forks / Last Push / License:** 239★ / 50 forks / 2026-12-18 / Apache-2.0 (509 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Lean 4 UserWidgets API, React/TypeScript (`widget/`), Penrose diagram renderer, JSX-in-Lean.
- **Features Touched:** #5, #6, #8
- **What's Unique / Reusable Component or Pattern:** The foundational library enabling custom **symbolic mathematical visualizations, interactive plots, geometric diagrams (Penrose), and domain-specific goal displays** directly inside Lean 4's Infoview—crucial for rendering quantum circuits, Hilbert-space diagrams, or phase portraits beside Lean proofs.
- **Low-Star / Fork Signal:** `<500★` (239★, 509 commits) official community widget toolkit.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best mechanism for injecting rich physics/math visual widgets directly into Lean 4 verification views.

#### 111. `leanprover-community/lean4web`
- **Repo:** `leanprover-community/lean4web` — https://github.com/leanprover-community/lean4web
- **Stars / Forks / Last Push / License:** 176★ / 68 forks / 2026-12-06 / Apache-2.0 (486 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** TypeScript, React, Monaco Editor, WebSocket bridge to server-side Lean 4 + Mathlib (`live.lean-lang.org`).
- **Features Touched:** #5, #8
- **What's Unique / Reusable Component or Pattern:** Reference architecture for embedding a live **Lean 4 editor + interactive Infoview** inside a browser/Electron/Tauri web UI via WebSocket LSP when running outside VS Code.
- **Low-Star / Fork Signal:** `<500★` (176★, 486 commits) official web playground.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful fallback reference if embedding Lean Infoview inside a standalone web canvas (though Workstream 03's Hybrid VS Code Companion keeps native `vscode-lean4`).

#### 112. `cameronfreer/LeanDepViz`
- **Repo:** `cameronfreer/LeanDepViz` — https://github.com/cameronfreer/LeanDepViz
- **Stars / Forks / Last Push / License:** 11★ / 1 fork / 2026-01-12 / MIT (123 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Python (`serve.py`), Lean 4 extractor, interactive web viewer (`viewer/`), integrates `LeanParanoia`, `lean4checker`, `SafeVerify`.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** Combines a declaration dependency graph with **multi-checker defense-in-depth verification** (`MULTI_CHECKER.md`): runs independent checkers (`LeanParanoia`, `lean4checker`, `SafeVerify`) to detect policy violations, statement tampering, or axiom leaks, sorting failures to the top of an interactive table + embedded dependency graph!
- **Low-Star / Fork Signal:** **11★** (123 commits, MIT) super-practical AI-formalization safety gem (by MIT researcher Cameron Freer).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Multi-checker verification columns + failure-first sorting directly counter AI proof-hacking / specification gaming (#8a).

#### 113. `patrik-cihal/lean-graph`
- **Repo:** `patrik-cihal/lean-graph` — https://github.com/patrik-cihal/lean-graph
- **Stars / Forks / Last Push / License:** 57★ / 6 forks / 2026-02-15 / None (105 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Rust, `egui`, `petgraph`, Tokio, WebAssembly browser build + Lean `DependencyExtractor.lean`.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** Zero-annotation automatic extraction of Lean 4 theorem/definition relational graphs rendered fast in native Rust or browser WASM via `petgraph` + `egui`.
- **Low-Star / Fork Signal:** `<100★` (57★, 105 commits) fast Rust/WASM indie tool.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean `DependencyExtractor.lean`, but lacks `Lean Atlas`'s review-cone slicing or `LeanDepViz`'s multi-checker verification.

#### 114. `PierreSenellart/result-graph`
- **Repo:** `PierreSenellart/result-graph` — https://github.com/PierreSenellart/result-graph
- **Stars / Forks / Last Push / License:** 5★ / 0 forks / 2026-10-20 / Apache-2.0 (13 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Lean 4 (`ResultGraph/`), Graphviz output, matches CTAN LaTeX `proofgraph` visual grammar.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** Generates **clean, isolated per-declaration dependency subgraphs** directly from Lean 4 using the exact same visual vocabulary as the LaTeX `proofgraph` package—so formalization figures and paper figures share one unified visual language with zero manual annotations!
- **Low-Star / Fork Signal:** **5★** (Apache-2.0, pushed Oct 2026) elegant academic utility.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great inspiration for unified paper-figure ↔ formal-graph styling (#8g).

#### 115. `rocq-community/coq-dpdgraph`
- **Repo:** `rocq-community/coq-dpdgraph` — https://github.com/rocq-community/coq-dpdgraph
- **Stars / Forks / Last Push / License:** 103★ / 33 forks / 2026-10-27 / LGPL-2.1 (309 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** OCaml, Coq/Rocq plugin, DOT/Graphviz generator (`dpd2dot.ml`).
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** Classic dependency extractor distinguishing lemmas, definitions, axioms, and unused objects across Coq/Rocq developments.
- **Low-Star / Fork Signal:** `<500★` (103★) canonical Rocq community package.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Relevant only if adding Coq/Rocq support alongside Lean 4.

#### 116. `cpitclaudel/alectryon`
- **Repo:** `cpitclaudel/alectryon` — https://github.com/cpitclaudel/alectryon
- **Stars / Forks / Last Push / License:** 332★ / 45 forks / 2026-06-02 / MIT (1,470 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** Python, HTML/JS interactive widgets, reStructuredText/LaTeX/Markdown weaving for Rocq/Lean.
- **Features Touched:** #5, #8
- **What's Unique / Reusable Component or Pattern:** Gold standard for **literate formal-proof publishing**: weaves formal code, prose, and interactive clickable proof-state bubbles into static HTML/PDF documents so readers can step through derivations without running a prover.
- **Low-Star / Fork Signal:** `<500★` (332★, 1,470 commits, MIT).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong inspiration for interactive derivation/notebook export in Feature #5/#8g.

#### 117. `expln/metamath-lamp`
- **Repo:** `expln/metamath-lamp` — https://github.com/expln/metamath-lamp
- **Stars / Forks / Last Push / License:** 26★ / 6 forks / 2026-11-29 / MIT (2,069 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** **ReScript**, React, Material UI, WebWorkers, **`mcp-bridge/`** (MCP server for AI provers!).
- **Features Touched:** #5, #8
- **What's Unique / Reusable Component or Pattern:** **26-star, 2,069-commit browser-native formal proof assistant** that runs zero-install in WebWorkers with interactive step-by-step unification UI *and* recently added an **`mcp-bridge/`** so external coding agents can interact with the live GUI proof session!
- **Low-Star / Fork Signal:** **26★ / 2,069 commits** (MIT, pushed Nov 29, 2026!) — extraordinary niche craft.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Metamath-specific, though its `mcp-bridge/` architecture for driving a browser proof GUI from an LLM agent is a clever pattern.

#### 118. `proof-tree-builder/proof-tree-builder.github.io`
- **Repo:** `proof-tree-builder/proof-tree-builder.github.io` — https://github.com/proof-tree-builder/proof-tree-builder.github.io
- **Stars / Forks / Last Push / License:** 41★ / 3 forks / 2026-01-10 / MIT (152 commits)
- **Category:** Proof/Blueprint Visualizer
- **Tech Stack:** JavaScript, Fabric.js canvas, PEG.js parser, **`z3.wasm`** (in-browser Z3 SMT solver!).
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** Pedagogical browser canvas for interactively constructing Gentzen sequent-calculus (LK) and Hoare-logic proof trees with in-browser WebAssembly Z3 discharge.
- **Low-Star / Fork Signal:** **41★** MIT Princeton-originated teaching tool.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Pedagogical LK/Hoare scope; `Paper-Proof/paperproof` is far superior for research Lean 4 proofs.

---

## Part V — Detailed Catalog: Local-First Canvas PKM, Spatial SDKs & Obsidian Ecosystem (31 Repos)

### V.A. Spatial Research Canvases & Local-First PKM Suites (15 Repos)

#### 119. `dmarienko/skena`
- **Repo:** `dmarienko/skena` — https://github.com/dmarienko/skena
- **Stars / Forks / Last Push / License:** 9★ / 5 forks / 2026-12-09 / MIT (1,242 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, **VS Code extension**, **`@xyflow/react`**, **`@monaco-editor/react` + `monaco-vim`**, `react-markdown`, **`remark-math` / `rehype-katex`**, live **Jupyter kernel execution**, `@anthropic-ai/sdk` / Claude Code companion, **JSON Canvas (`.canvas`)** file format, **Remote SSH** compatible!
- **Features Touched:** #1, #2, #5, #6
- **What's Unique / Reusable Component or Pattern:** **THE SINGLE BIGGEST HIDDEN GEM OF THIS ENTIRE STUDY (9★ / 1,242 commits / MIT!)**: renders standard **JSON Canvas (`.canvas`)** files inside VS Code as an interactive `@xyflow/react` spatial research board where **Markdown notes, LaTeX math, live Jupyter code cells, and their rendered plots/charts sit side by side**, manipulated by an **AI companion (Claude Code, no API key required!)** that reads nodes, adds notes, and executes cells—**with Vim navigation and full VS Code Remote-SSH support!**
- **Low-Star / Fork Signal:** **9★ / 1,242 commits!!** Actively pushed Dec 9, 2026, MIT licensed!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Literally proves the exact **VS Code + JSON Canvas + Jupyter Plots + KaTeX + Claude Code + Remote SSH** architecture for a theoretical/computational physics harness!

#### 120. `madebyzan/knovum`
- **Repo:** `madebyzan/knovum` — https://github.com/madebyzan/knovum
- **Stars / Forks / Last Push / License:** 229★ / 18 forks / 2026-12-18 / MIT (769 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** **Rust (Tauri 2)** + **Vue 3**, **`konva` / `vue-konva`** (60fps HTML5 2D canvas), **TipTap (`@tiptap/extension-mathematics` + KaTeX)**, `@mermaid-js/layout-elk`, `@tanstack/vue-virtual`, **LanceDB** local vector search, open **`.canvas` JSON format**.
- **Features Touched:** #5, #6, #8
- **What's Unique / Reusable Component or Pattern:** **Best open-source Heptabase + NotebookLM fusion**: local-first MIT Tauri 2 desktop app putting notes, PDFs, webpages, code, and recordings onto a 60fps Konva infinite canvas with ELK layout, KaTeX math, `.canvas` interop, and **source-linked AI answers that jump directly to the exact passage, PDF page, or timestamp**!
- **Low-Star / Fork Signal:** `<500★` (229★, **769 commits**, MIT, pushed Dec 18, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Benchmark Tauri 2 + Konva 60fps spatial canvas + `.canvas` interop + passage/page citation provenance against React Flow (`OpenCove`/`Skena`).

#### 121. `toeverything/AFFiNE`
- **Repo:** `toeverything/AFFiNE` — https://github.com/toeverything/AFFiNE
- **Stars / Forks / Last Push / License:** 83,079★ / 6,125 forks / 2026-12-18 / NOASSERTION (11,684 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Rust, **BlockSuite** (modular CRDT document/edgeless editor framework), Yjs, Electron + Web + self-hostable Docker (Postgres/Redis).
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** Masterclass in **seamless dual-mode Document ↔ Edgeless Whiteboard projection** over one shared BlockSuite CRDT state: the exact same research blocks can be read linearly as a structured paper/doc or zoomed out as spatial frames/connectors on an infinite whiteboard without duplicating data!
- **Low-Star / Fork Signal:** Flagship local-first workspace (83k★; dual MIT/MPL-2.0/enterprise structure — verify BlockSuite license).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit BlockSuite's Page-Mode ↔ Edgeless-Mode shared state projection for switching between linear paper drafting and spatial knowledge organization.

#### 122. `logseq/logseq`
- **Repo:** `logseq/logseq` — https://github.com/logseq/logseq
- **Stars / Forks / Last Push / License:** 45,940★ / 2,915 forks / 2026-12-18 / AGPL-3.0 (26,233 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** ClojureScript, Electron, `better-sqlite3` (DB version) / local Markdown & Org-mode files, **Whiteboards** (tldraw-derived spatial canvas), native PDF highlighter/annotator.
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** Closest mature open-source peer to Heptabase via **Whiteboards** (drop block references, PDF region highlights, and pages onto spatial boards) + Datalog graph queries—while its controversial migration from plain-text Markdown to SQLite DB serves as an instructive architectural caution (per Workstream 02: keep Git-tracked plain text authoritative!).
- **Low-Star / Fork Signal:** Major AGPL-3.0 PKM platform (45.9k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — ClojureScript + AGPL-3.0 limits reuse; study its PDF region-highlight-to-whiteboard card UX and plain-text vs. DB trade-offs.

#### 123. `anyproto/anytype-ts`
- **Repo:** `anyproto/anytype-ts` — https://github.com/anyproto/anytype-ts
- **Stars / Forks / Last Push / License:** 9,220★ / 615 forks / 2026-12-17 / NOASSERTION (32,982 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Electron, Vite, Go core (`any-sync` P2P CRDT, zero-knowledge E2EE).
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** Strong **user-defined typed object ontology** (Types, Relations, Sets, Collections) plus interactive object-relation graph view—demonstrating how typed entities prevent flat-folder chaos.
- **Low-Star / Fork Signal:** Major local-first PKM (9.2k★; Any Source Available License).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Non-OSI source-available license and proprietary encrypted store (not Git-friendly plain text).

#### 124. `siyuan-note/siyuan`
- **Repo:** `siyuan-note/siyuan` — https://github.com/siyuan-note/siyuan
- **Stars / Forks / Last Push / License:** 47,749★ / 3,169 forks / 2026-12-18 / AGPL-3.0 (32,676 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** Go backend + TypeScript frontend, block-indexed JSON/SQLite, bidirectional block transclusion, self-hosted Docker + desktop.
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** Fine-grained **block-level transclusion and backlinks** paired with an emerging human+AI-agent collaborative workspace API.
- **Low-Star / Fork Signal:** Major AGPL-3.0 PKM (47.7k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong block-transclusion model, but weak spatial canvas compared to AFFiNE/Skena/Knovum.

#### 125. `AppFlowy-IO/AppFlowy`
- **Repo:** `AppFlowy-IO/AppFlowy` — https://github.com/AppFlowy-IO/AppFlowy
- **Stars / Forks / Last Push / License:** 80,631★ / 6,506 forks / 2026-12-11 / AGPL-3.0 (7,211 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** Dart/Flutter frontend, Rust core, self-hostable cloud.
- **Features Touched:** #5
- **What's Unique / Reusable Component or Pattern:** Polished open-source Notion replacement with databases/Kanban/wikis, but lacks an infinite logical knowledge graph or scientific canvas.
- **Low-Star / Fork Signal:** Major AGPL-3.0 Notion alt (80.6k★).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Flutter stack + document/database focus offers little leverage for Features #4 or #6.

#### 126. `TriliumNext/Trilium`
- **Repo:** `TriliumNext/Trilium` — https://github.com/TriliumNext/Trilium
- **Stars / Forks / Last Push / License:** 39,547★ / 2,678 forks / 2026-12-19 / AGPL-3.0 (46,340 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Node/Electron, SQLite, built-in **Relation Maps** (canvas) + Excalidraw + MCP support (`.mcp.json`).
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** **Note Cloning (true DAG multi-parent hierarchy)** — one single research lemma/plot note can simultaneously live inside multiple logical trees (e.g., *Study A*, *Paper Section 3*, and *Convergence Checks*) without duplicating data, plus visual Relation Maps and inheritable typed attributes!
- **Low-Star / Fork Signal:** Active community successor to `zadam/trilium` (39.5k★, 46k commits).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow its multi-parent "note cloning" DAG tree + inheritable attributes concept; monolithic SQLite store isn't Git-native.

#### 127. `DeepNotesApp/DeepNotes`
- **Repo:** `DeepNotesApp/DeepNotes` — https://github.com/DeepNotesApp/DeepNotes
- **Stars / Forks / Last Push / License:** 609★ / 56 forks / 2026-12-13 / AGPL-3.0 (1,849 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Vue, Vite, E2EE realtime collab, Docker.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** **Arbitrary-depth recursive spatial container-notes** (*"notes hold other notes to any depth, connected with arrows"*): solves visual scale on infinite canvases via zoomable fractal nesting rather than flat 500-node spreads!
- **Low-Star / Fork Signal:** 609★ (1,849 commits, AGPL-3.0) well-engineered fractal canvas app.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong inspiration for zoomable recursive container clusters (compound subflows in React Flow) to prevent Feature #6 hairballs.

#### 128. `graphif/project-graph`
- **Repo:** `graphif/project-graph` — https://github.com/graphif/project-graph
- **Stars / Forks / Last Push / License:** 4,595★ / 313 forks / 2026-12-18 / None (4,457 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Tauri, Vite, custom high-speed HTML5 2D Canvas renderer.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Ultra-fast keyboard-first non-linear graph/topology thinking tool (4,457 commits!) designed to rapidly draft, drag, connect, and restructure directed idea graphs with zero DOM overhead.
- **Low-Star / Fork Signal:** Fast-growing 4.6k★ desktop graph-thinking app (note missing explicit license metadata).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great keyboard ergonomics for rapid graph refactoring, though lacks live code/LaTeX/agent integration.

#### 129. `revezone/revezone`
- **Repo:** `revezone/revezone` — https://github.com/revezone/revezone
- **Stars / Forks / Last Push / License:** 2,662★ / 186 forks / 2026-11-15 / AGPL-3.0 (422 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Electron (`electron-vite`), **Excalidraw + tldraw**, Yjs, local disk storage.
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** Unifies *both* Excalidraw and tldraw whiteboards alongside Notion-like block documents in one lightweight local-first desktop app.
- **Low-Star / Fork Signal:** 2.6k★ graphic-centric PKM.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for embedding Excalidraw/tldraw cleanly in Electron-Vite; AGPL-3.0 and no AI/graph semantics.

#### 130. `jeiel85/canvasleaf`
- **Repo:** `jeiel85/canvasleaf` — https://github.com/jeiel85/canvasleaf
- **Stars / Forks / Last Push / License:** 2★ / 0 forks / 2026-12-03 / MIT (9 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript (`web/`, `android/`), GPU-accelerated 60fps 2D canvas, local folder Markdown files.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** **Auto-Wire `[[WikiLinks]]` on a local Markdown whiteboard**: open any local folder of `.md` files and it renders inline-editable cards on a 60fps infinite canvas while automatically wiring bi-directional edges whenever `[[links]]` appear in text!
- **Low-Star / Fork Signal:** **2★** fresh Dec 2026 MIT Heptabase/Obsidian hybrid.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clever Auto-Wire WikiLink-to-edge sync pattern; only 9 commits so far.

#### 131. `hemanth090/cairn`
- **Repo:** `hemanth090/cairn` — https://github.com/hemanth090/cairn
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-12-04 / MIT (3 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** Pure Rust on the Rune UI framework, plain `.md` files with `[[wikilinks]]`, zero network access.
- **Features Touched:** #5, #6
- **What's Unique / Reusable Component or Pattern:** Ultra-minimal, zero-telemetry native Rust Markdown + draggable 2D spatial canvas workspace.
- **Low-Star / Fork Signal:** **0★** (3 commits, Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Too nascent (3 commits) and exotic UI toolkit (Rune).

#### 132. `hishamk/spatialboard`
- **Repo:** `hishamk/spatialboard` — https://github.com/hishamk/spatialboard
- **Stars / Forks / Last Push / License:** 29★ / 3 forks / 2026-11-01 / MIT (238 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, React shell over framework-agnostic `SpatialEngine`, hand-drawn shapes, typed **data-flow I/O ports**, **`sbd-spec.md`** (LLM-readable board format!).
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** **Cleanly MIT-licensed alternative to tldraw SDK** (238 commits!) combining whiteboard primitives (frames, stickies, freehand ink, connectors), **typed node-graph data-flow ports**, slide-deck mode, and an explicit **LLM-readable `SBD` board serialization format** (`sbd-spec.md`) built so agents can read and edit boards cleanly!
- **Low-Star / Fork Signal:** **29★ / 238 commits** (MIT, pushed Nov 1, 2026) — huge strategic gem for avoiding tldraw's commercial license!
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit `SpatialEngine` and `sbd-spec.md` as a clean MIT whiteboard+node-graph SDK alongside `@xyflow/react`.

#### 133. `Raais/canvas`
- **Repo:** `Raais/canvas` — https://github.com/Raais/canvas
- **Stars / Forks / Last Push / License:** 0★ / 0 forks / 2026-12-02 / None (71 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, React, `@xyflow/react`, D3, IndexedDB (`idb`), Vite.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Kinopio-inspired zero-backend browser spatial notebook supporting Markdown, fenced code auto-detection, images, voice notes, drawings, and group frames.
- **Low-Star / Fork Signal:** **0★** (71 commits, no license).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Clean moodboard UX, but no license and lacks research/agent/math features.

---

### V.B. Open Canvas Standard, Constraint Layout & Obsidian Graph/Canvas Ecosystem (16 Repos)

#### 134. `obsidianmd/jsoncanvas`
- **Repo:** `obsidianmd/jsoncanvas` — https://github.com/obsidianmd/jsoncanvas
- **Stars / Forks / Last Push / License:** 4,115★ / 215 forks / 2026-12-08 / MIT (97 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** Open MIT `.canvas` JSON specification (`spec/`) — `nodes` (text, file, link, group), `edges` (from/to sides, arrows, labels, colors).
- **Features Touched:** #6, #7
- **What's Unique / Reusable Component or Pattern:** The de facto **"file over app"** plain-text open standard for spatial canvases—adopted natively by `dmarienko/skena`, `madebyzan/knovum`, Obsidian, Kinopio, and dozens of parsers, ensuring spatial views stay Git-diffable and never lock research data into a proprietary binary DB!
- **Low-Star / Fork Signal:** Canonical open standard (4.1k★, MIT).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Strongly consider storing Layer-2 visual layout projections as JSON Canvas (`.canvas`) or a clean superset (like `obsidian-advanced-canvas`).

#### 135. `OrionReed/tldraw-graph-layout`
- **Repo:** `OrionReed/tldraw-graph-layout` — https://github.com/OrionReed/tldraw-graph-layout
- **Stars / Forks / Last Push / License:** 170★ / 8 forks / 2024-04-15 / None (40 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, `tldraw`, **WebCola (`libcola`) constraint-based layout engine**, Yjs, Vite.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Solves a core spatial-canvas dilemma: pure force-directed graphs wreck spatial memory, while pure manual canvases require tedious hand-dragging. Uses **WebCola constraint-based layout** so users can toggle subsets of shapes into live constraint-solved clusters while keeping human-pinned nodes anchored!
- **Low-Star / Fork Signal:** `<500★` (170★) by spatial-canvas researcher Orion Reed.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best compact reference for selective constraint-based auto-layout (WebCola) that respects human spatial pins!

#### 136. `michaelpporter/breadcrumbs` *(formerly `SkepticMystic/breadcrumbs`)*
- **Repo:** `michaelpporter/breadcrumbs` — https://github.com/michaelpporter/breadcrumbs
- **Stars / Forks / Last Push / License:** 864★ / 73 forks / 2026-12-16 / MIT (2,400 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Svelte, Tailwind, Vite, Obsidian plugin (v4 rewrite).
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** **2,400-commit masterclass in typed-link graph ontologies over plain Markdown**: defines custom directed edge hierarchies (`up`/`down`, `next`/`prev`, `implies`, `supports`, etc.) with automatic inverse inference and renders synchronized **Breadcrumb trails, Tree views, and Matrix views** over the exact same underlying links!
- **Low-Star / Fork Signal:** Active MIT powerhouse (864★, 2,400 commits, pushed Dec 16, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Its typed-edge ontology + inverse-edge inference + multi-projection (Trail / Tree / Matrix) engine maps cleanly onto Feature #6.

#### 137. `Developer-Mike/obsidian-advanced-canvas`
- **Repo:** `Developer-Mike/obsidian-advanced-canvas` — https://github.com/Developer-Mike/obsidian-advanced-canvas
- **Stars / Forks / Last Push / License:** 1,616★ / 101 forks / 2026-11-30 / GPL-3.0 (956 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Obsidian plugin, **Advanced JSON Canvas format** (backward-compatible `.canvas` extension).
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Shows every missing primitive needed to turn minimal JSON Canvas into a serious technical diagram/knowledge canvas: **full metadata cache integration** (canvases show up in backlinks & global graph!), **frontmatter support**, flowchart shapes, styled semantic edges, collapsible groups, and presentation/storyboard mode (great for paper figure storyboards!).
- **Low-Star / Fork Signal:** Mature 956-commit ecosystem standard (1.6k★).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its backward-compatible **Advanced JSON Canvas schema extensions** if we base our Layer-2 views on `.canvas`.

#### 138. `zsviczian/excalibrain`
- **Repo:** `zsviczian/excalibrain` — https://github.com/zsviczian/excalibrain
- **Stars / Forks / Last Push / License:** 1,012★ / 43 forks / 2026-12-06 / MIT (159 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Obsidian + Excalidraw (`zsviczian/obsidian-excalidraw-plugin`, 7,986★), Dataview/YAML frontmatter.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** TheBrain-inspired **ego-centric 5-zone local focus graph** (Parents above, Children below, Siblings left, Friends/Lateral links right) derived automatically from YAML/Dataview typed fields—an effective anti-hairball focal navigation view!
- **Low-Star / Fork Signal:** Mature MIT plugin (1k★, `EXCALIBRAIN_DETAILED_SPECIFICATION.md`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow the 5-zone ego-centric focal layout as one projection view for navigating dense physics claim graphs.

#### 139. `HEmile/juggl`
- **Repo:** `HEmile/juggl` — https://github.com/HEmile/juggl
- **Stars / Forks / Last Push / License:** 830★ / 59 forks / 2025-02-27 / GPL-3.0 (399 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Svelte, **Cytoscape.js**, CSS-styleable graph stylesheets.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** **Expand-on-demand local graph workspace**: starts from 1–3 seed nodes and lets the researcher incrementally expand specific neighbor edges with full Cytoscape CSS styling (shapes/colors/icons encoding node type)—explicitly engineered to prevent global-graph hairballs!
- **Low-Star / Fork Signal:** Well-known Cytoscape graph plugin (830★, GPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Adopt its incremental expand-on-demand workspace UX; Svelte/Cytoscape Obsidian coupling limits direct code reuse.

#### 140. `Quorafind/Obsidian-Canvas-MindMap`
- **Repo:** `Quorafind/Obsidian-Canvas-MindMap` — https://github.com/Quorafind/Obsidian-Canvas-MindMap
- **Stars / Forks / Last Push / License:** 374★ / 30 forks / 2024-09-04 / None (74 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Obsidian Canvas API.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Ultra-ergonomic keyboard-driven tree authoring on an infinite canvas (`Tab` = child card, `Enter` = sibling card, `Alt+Arrows` = spatial traversal, directional auto-layout, subtree selection).
- **Low-Star / Fork Signal:** `<500★` (374★) UX standard for keyboard canvas speed.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Directly adopt its `Tab`/`Enter`/`Alt+Arrow` keyboard shortcuts in our spatial canvas UI.

#### 141. `brianpetro/obsidian-smart-connections`
- **Repo:** `brianpetro/obsidian-smart-connections` — https://github.com/brianpetro/obsidian-smart-connections
- **Stars / Forks / Last Push / License:** 5,614★ / 351 forks / 2026-12-17 / NOASSERTION (1,953 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** JavaScript, CodeMirror, local on-device embedding models (zero API key), Obsidian plugin.
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Surfaces semantically related notes and passage excerpts in real time while writing using zero-setup local embeddings, feeding link-building suggestions without cloud calls.
- **Low-Star / Fork Signal:** High-star Obsidian plugin (5.6k★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good pattern for background local semantic link suggestion while editing derivations/notes.

#### 142. `SkepticMystic/graph-analysis`
- **Repo:** `SkepticMystic/graph-analysis` — https://github.com/SkepticMystic/graph-analysis
- **Stars / Forks / Last Push / License:** 535★ / 35 forks / 2026-01-12 / GPL-3.0 (382 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Svelte, graph theory algorithms (Co-citations, Adamic-Adar, Common Neighbours, community detection).
- **Features Touched:** #6
- **What's Unique / Reusable Component or Pattern:** Computes **2nd-order Co-citations** ("note A is co-cited with note B 6 times"), **link prediction**, and **community detection** directly over a local vault graph—pure graph-theoretic link discovery requiring zero LLM tokens!
- **Low-Star / Fork Signal:** 535★ (382 commits, GPL-3.0) algorithmic graph gem.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great zero-LLM graph analytics (co-citations & community detection) for suggesting graph reorganizations in Feature #6.

#### 143. `MetaCorp/obsidian-augmented-canvas`
- **Repo:** `MetaCorp/obsidian-augmented-canvas` — https://github.com/MetaCorp/obsidian-augmented-canvas
- **Stars / Forks / Last Push / License:** 124★ / 14 forks / 2024-11-24 / MIT (132 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Obsidian Canvas API, OpenAI API.
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** Pioneered turning Obsidian `.canvas` cards into AI Q&A threads where **the user's follow-up question sits as the label on the connecting edge** between the source card (Markdown/PDF) and the newly spawned AI reply card! (Notable community fork: `mu-zi-lee/obsidian-augmented-canvas`, 9★.)
- **Low-Star / Fork Signal:** `<500★` (124★, MIT) original Obsidian Canvas AI plugin.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Labeling edges with the follow-up question is an unusually clean visual compression trick; superseded technically by `obsidian-ai-canvas` and `obsidian-chat-stream`.

#### 144. `testy-cool/obsidian-ai-canvas`
- **Repo:** `testy-cool/obsidian-ai-canvas` — https://github.com/testy-cool/obsidian-ai-canvas
- **Stars / Forks / Last Push / License:** 3★ / 0 forks / 2026-10-26 / NOASSERTION (279 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** JavaScript, Vite, esbuild, Obsidian Canvas, **MCP tools**, 15+ providers (Gemini, Claude, OpenAI, Ollama).
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** Heavily iterated (279 commits!) 2026 evolution of AI-on-Obsidian-Canvas where connected cards serve as branching chat history while ingesting images, URLs, YouTube, and **invoking MCP tools** directly from canvas threads!
- **Low-Star / Fork Signal:** **3★ / 279 commits** hidden 2026 powerhouse (check license).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong Obsidian-native AI canvas reference, though `dmarienko/skena` brings far stronger coding/Jupyter/SSH support in VS Code.

#### 145. `rpggio/obsidian-chat-stream`
- **Repo:** `rpggio/obsidian-chat-stream` — https://github.com/rpggio/obsidian-chat-stream
- **Stars / Forks / Last Push / License:** 146★ / 32 forks / 2026-11-13 / MIT (120 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Obsidian Canvas API, Jest tests.
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** Minimalist, rock-solid MIT implementation of *"incoming arrows determine conversation context"* directly on standard `.canvas` files via one hotkey (`Option+Shift+G`).
- **Low-Star / Fork Signal:** `<500★` (146★, 32 forks, active Nov 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Ultra-clean reference for resolving ancestor chains in `.canvas` JSON files.

#### 146. `bayradion/rabbitmap`
- **Repo:** `bayradion/rabbitmap` — https://github.com/bayradion/rabbitmap
- **Stars / Forks / Last Push / License:** 63★ / 5 forks / 2026-02-04 / MIT (9 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, Obsidian plugin, custom infinite canvas, OpenAI/OpenRouter.
- **Features Touched:** #4, #6
- **What's Unique / Reusable Component or Pattern:** Combines dedicated multi-turn **Chat Nodes** and plain **Card Nodes** on a single canvas with effortless **drag-and-drop of vault files/folders directly onto any chat node** to bind scoped context.
- **Low-Star / Fork Signal:** `<100★` (63★, MIT) clean RabbitHole-inspired Obsidian canvas.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Nice drag-and-drop folder-to-chat-node UX, thin implementation (9 commits).

#### 147. `DeabLabs/cannoli`
- **Repo:** `DeabLabs/cannoli` — https://github.com/DeabLabs/cannoli
- **Stars / Forks / Last Push / License:** 426★ / 41 forks / 2025-11-13 / MIT (509 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript monorepo, Obsidian Canvas editor as visual DAG compiler.
- **Features Touched:** #3, #6
- **What's Unique / Reusable Component or Pattern:** Turns standard **JSON Canvas (`.canvas`)** graphs directly into **executable multi-step LLM workflow DAGs** (variables, loops, branching choices, HTTP/vault read-write actions encoded by card colors and arrow labels)—showing how a knowledge canvas can double as a visual agent pipeline!
- **Low-Star / Fork Signal:** `<500★` (426★, 509 commits, MIT).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clever `.canvas`-as-DAG-runtime idea; overkill for interactive physics chat, relevant for repeatable literature/analysis pipelines.

#### 148. `trapoom555/claude-paperloom`
- **Repo:** `trapoom555/claude-paperloom` — https://github.com/trapoom555/claude-paperloom
- **Stars / Forks / Last Push / License:** 95★ / 10 forks / 2026-04-28 / Apache-2.0 (14 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** JavaScript/Python, **Claude Code plugin** (`.claude-plugin`, `agents/`, `commands/`, `templates/`), Obsidian vault.
- **Features Touched:** #6, #8
- **What's Unique / Reusable Component or Pattern:** **Self-maintaining research paper knowledge graph driven by Claude Code**: drop an arXiv ID, DOI, URL, or PDF → Claude files structured per-paper pages (4-section summary + critique + atomic findings + quality score) and **automatically wires them to existing vault claims using typed edges (`supports`, `contradicts`, `extends`, `uses`, `similar-to`)** color-coded across papers/findings/fields/authors!
- **Low-Star / Fork Signal:** `<100★` (95★, Apache-2.0) direct implementation of Karpathy's LLM Wiki pattern tailored for scientific papers!
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Ready-made Claude Code plugin pattern for continuously maintaining a typed scientific claim/literature graph in plain Markdown (#6 + #8d).

#### 149. `GD4AI/obsidian-llm-wiki`
- **Repo:** `GD4AI/obsidian-llm-wiki` — https://github.com/GD4AI/obsidian-llm-wiki
- **Stars / Forks / Last Push / License:** 908★ / 107 forks / 2026-12-17 / Apache-2.0 (1,454 commits)
- **Category:** Local-First Canvas PKM
- **Tech Stack:** TypeScript, zero-runtime-dep bundled Vercel AI SDK v7, Obsidian plugin (`karpathywiki`) + sister CLI (`obsidian-llm-wiki-cli`), MinerU PDF/image OCR recovery, Anthropic prompt-cache streaming.
- **Features Touched:** #6, #7
- **What's Unique / Reusable Component or Pattern:** **1,454-commit production realization of Karpathy's LLM Wiki pattern**: continuously compiles raw notes and PDFs (with MinerU equation/figure recovery!) into a **living, interlinked knowledge graph of entity pages and concept pages** with full-wiki rebuilds, task-scoped granularity, and graph-grounded Q&A—directly tackling the "continuously reorganized knowledge base" requirement of Feature #6!
- **Low-Star / Fork Signal:** Rapidly iterating Apache-2.0 powerhouse (908★, 1,454 commits, pushed Dec 17, 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its continuous incremental-vs.-full-rebuild wiki reorganization pipeline and MinerU figure/equation recovery for physics PDFs.

---

## Part VI — Actionable Component Reuse Map & Observed Anti-Patterns

### 1. "Steal This Pattern" Blueprint for Feature #4 (Side Chat & Tree of Side Chats)

| Sub-Capability | Best Repo(s) to Pull From in Phase 2 | Concrete Mechanism to Reuse |
|---|---|---|
| **Selection-Anchored Recursive Side Chats** | `ChenRuoT/dsh-sidebar-qa`, `sluminositys/dsh-nested-followups`, `FrancescoFalcoo/GraftChat`, `akarshgopal/treechat` | Anchor side chats to `(msg_id, char_span / artifact_anchor)` (extending to equations, plot bboxes, Lean goals); allow arbitrary-depth `side chat of a side chat` opening in a side lane/sidebar without scrolling main thread. |
| **3-Tier Context Policy & KV-Cache Preservation** | `ChenRuoT/dsh-sidebar-qa`, `N8python/n8loom`, `LibreChat-AI/LibreChat` | User-switchable per-fork context mode: **(1) Full Prefix Fork** (preserves KV cache), **(2) Fast-Model Distilled Summary**, **(3) Anchor-Only / Leave-Out-Files**. |
| **Safe Isolation & Explicit Merge Back** | `NoName4Me/dsh-sidechat`, `fredalxin/dsh-solo-thinking`, `bhc6/ChatTree`, `KarimTalbi/Leinwand` | Default read-only / zero-tool sandbox for side chats; explicit **draft-only merge back** or structured agent-authored **Return Handoff** (`raw`/`milestone`/`condensed`) so tangents never silently mutate main history; 1-click zero-copy promotion to formal session. |
| **Non-Cluttered Tree Navigation & Storage** | `Rice00/dsh-tree-view`, `robiteame/dsh-session-tree-extension`, `yxzwayne/treechat`, `janaka4345/z-chat-ai` | Append-only JSONL (`parent_id` + non-destructive tombstones) or SQLite/Postgres `LTREE` + stream locks; collapse entire branch family into **1 sidebar entry** with zoom-invariant "You are here" indicator and optional side-by-side column diff view. |
| **Wire-Defined Synthesis & Code Co-Branching** | `chenxiachan/thoughtdag`, `yule1048596-art/Branch-Chat`, `nikhils4/forkspace`, `DeadWaveWave/opencove`, `nicobailon/pi-side-chat` | Optional Spatial Graph view where **wires define merged multi-parent context** (topologically sorted into `messages[]` with live token preview), while heavy code/solver forks co-branch Git worktrees (`forkspace`) and quick questions run concurrently while main agent executes (`pi-side-chat`). |

### 2. "Steal This Pattern" Blueprint for Feature #6 (Visual Logical Knowledge Organization)

| Sub-Capability | Best Repo(s) to Pull From in Phase 2 | Concrete Mechanism to Reuse |
|---|---|---|
| **Typed Epistemic Ontology** | `DiscourseGraphs/discourse-graph`, `DiscourseGraphs/discourse-graph-obsidian`, `daniel-ospina/tortoise`, `aaronsb/knowledge-graph-system`, `trapoom555/claude-paperloom` | Enforce strict atomic node separation (`Question`, `Claim`, `Assumption/Regime`, `AnalyticalLemma`, `NumericalEvidence`, `NegativeResult`, `Source`) connected by typed relations (`supports`, `contradicts`, `converges`, `approximates_in_regime`, `supersedes`) with explicit disagreement preservation and `T0`–`T4` evidence tiers. |
| **Transitive Staleness & Blast-Radius Verification** | `hotherio/claimgraph`, `DreamC0der-AI/ddag`, `mshuffett/reflow`, `getzep/graphiti`, `namin/argir` | Compute **effective status** over transitive `Depends-On`/`Assumes` closures and exact **affected-claims blast radius** on change (`claimgraph`), bottom-up evidence-gated claim verification over MCP (`ddag`), `O(affected subgraph)` dirty propagation (`reflow`), and bi-temporal `superseded_at` edges (`graphiti`). |
| **Live Code / Plots / Math / Lean Embedded on Canvas** | `dmarienko/skena`, `madebyzan/knovum`, `ericmjl/canvas-chat`, `dovvnloading/Graphlink`, `Paper-Proof/paperproof` | Embed **live Jupyter cells + plots + KaTeX** inside **JSON Canvas (`.canvas`)** nodes in VS Code over Remote SSH (`skena`), backed by 60fps Konva/XYFlow rendering + passage-anchored PDF citations (`knovum`) + embeddable Lean 4 pen-and-paper proof trees (`paperproof/embed`). |
| **Continuous Reorganization Without Disorientation** | `ModernRelay/omnigraph`, `mskayyali/nodepad`, `tldraw/agent-template`, `DeadWaveWave/opencove`, `shlokkhemani/rabbithole`, `GD4AI/obsidian-llm-wiki` | Versioned graph branches/diffs (`omnigraph`), quiet background classification/re-clustering (`nodepad`), agent-callable canvas CLI/MCP with Operator vs. Collaborator permission gates (`opencove`/`rabbithole`), and deterministic `SPEC-AUTO-TIDY` + `WebCola` pin-respecting layout (`OrionReed/tldraw-graph-layout`). |
| **Formal Blueprint Auto-Extraction & Hairball Killing** | `hanwenzhu/LeanArchitect`, `NyxFoundation/lean-atlas`, `leanprover/verso-blueprint`, `cameronfreer/LeanDepViz`, `recap-utr/arguemapper`, `HKUDS/LightRAG` | Auto-extract formal deps via `@[blueprint]` (`LeanArchitect`), slice target-scoped **review cones** for 90%+ node reduction (`Lean Compass`), run multi-checker defense-in-depth (`LeanDepViz`), use `@xyflow/react` + `elkjs` (`arguemapper`) for local cards and **Sigma.js WebGL** (`LightRAG`) for macro overview! |

### 3. Five Observed Anti-Patterns to Avoid
1. **Unconstrained Force-Directed Layouts for Text/Research Cards** (`mikefey/graph-chat`, default Obsidian global graph): Nodes drift on every addition, destroying human spatial memory and collapsing into unreadable hairballs past ~100 nodes. Use layered `elkjs`/Dagre + persisted human pins + WebCola constraints + target-scoped review cones.
2. **Hijacking the User's Code Git Repo for Chat Branches** (`socketteer/gitloom`): Pollutes code commit history and breaks normal development. Keep chat trees in append-only JSONL/SQLite and only spin up isolated Git worktrees when explicitly co-branching solver code (`forkspace`).
3. **Silent Context Pollution or Unbounded Sidebar Bloat** (linear chat tools & naive "clone to new chat" buttons): Either tangents poison the main context window, or 20 side-chats clutter the session sidebar. Enforce zero-tool isolated side-chats + draft-only explicit return (`dsh-sidechat`) + single-sidebar-entry family trees (`dsh-tree-view`).
4. **Silent Overwriting of Contradictory Results** (naive GraphRAG/summary memory): Overwriting old findings erases why an approximation failed or where two solvers disagreed. Preserve bi-temporal supersession (`graphiti`) and explicit disagreement weights (`Kappa Graph`, `tortoise`, `ddag`).
5. **Licensing Traps on Spatial Canvas SDKs**: `tldraw` requires commercial licensing / watermarks in production, and several PKM suites (`Logseq`, `AFFiNE` enterprise, `Anytype`, `Cherry Studio`, `SiYuan`) use AGPL-3.0 or source-available licenses. Prefer cleanly MIT/Apache-2.0 foundations (`@xyflow/react`, `elkjs`, `Konva`, `Sigma.js`, `hishamk/spatialboard`, `obsidianmd/jsoncanvas`, `OpenCove`, `ThoughtDAG`, `Skena`, `Knovum`, `DiscourseGraphs`).
