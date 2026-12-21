# Deduplicated Master Repository Catalog & Phase 2 Deep-Clone Shortlist

> **Verification Date:** `2026-12-19` (all repository existence, star counts, licenses, and activity were verified live via the GitHub API before Phase 2 cloning began).  
> **Execution Status:** Phase 2 completed the **Ultra-Comprehensive Option 2 sweep** (plus 1 companion repo), producing **117 source-code audits** in [`02-repo-audits/`](../02-repo-audits/) and the synthesis reports in [`03-comparison-and-architecture/`](../03-comparison-and-architecture/).  
> **Source Catalogs:** [Workstream 04 — Research Harnesses](workstreams/04-scout-research-harnesses.md) (163) · [Workstream 05 — Agent Workspaces](workstreams/05-scout-agent-workspaces.md) (123) · [Workstream 06 — VS Code Extensions](workstreams/06-scout-vscode-extensions.md) (69) · [Workstream 07 — Chat Trees & Canvases](workstreams/07-scout-chat-trees-and-canvases.md) (149) · [Workstream 08 — Simulation Trackers & HPC](workstreams/08-scout-sim-trackers-and-hpc.md) (147)

---

## 1. Phase 1 Discovery Funnel Summary

| Metric | Count | Notes |
|---|---:|---|
| **Total Unique Verified GitHub Repositories** | **634** | Deduplicated from 651 catalog rows across 16 cross-scout overlaps (plus ~188 `OpenResearch` forks and ~100 `autoresearch` forks inspected via GitHub Compare API) |
| **Tier 1 — Priority Deep-Clone Targets** | **83** | Comprehensive coverage across all 7 tracks (including `LumaryLabsLLC/muxin` and `EvanZhang008/open-walnut` promoted for three-machine remote-control auditing); includes **49 repos under 500 stars** and **31 micro-gems under 50 stars** |
| **Tier 2 — High-Value Subsystem & Fork Targets** | **145** | 33 highest-leverage small and forked repositories highlighted in Section 3 below (all included in the completed 117-repo Phase 2 audit) |
| **Reference-Only** | **321** | Documented in Workstream catalogs 04–08 without needing a full clone |
| **Skipped / Archived / License-Trapped** | **85** | Explicitly listed in Section 4 so Phase 2 avoided dead ends and license traps |

---

## 2. Tier 1: All 83 Priority Audit Repositories (Grouped into 7 Tracks)

In Phase 2, each repository was shallow-cloned (`git clone --depth 1`) and audited by one dedicated subagent against the [Phase 2 Evaluation Rubric](02-phase2-evaluation-rubric.md), outputting `02-repo-audits/<repo-slug>.md`.

### Track A: Dedicated Research Harnesses, `OpenResearch` Forks & Physics/Lean Workbenches (16 Repos)

| # | Repo | Stars | License | Signal | Architectural Question Investigated in Phase 2 |
|---:|---|---:|---|---|---|
| 1 | [`alphaXiv/OpenResearch`](https://github.com/alphaXiv/OpenResearch) | 8,865 | MIT | **Baseline Anchor** | Audit all 26 Rust crates and React UI: how deeply are Git branch ancestry (`parentExperimentId`) and single-metric grading wired into SQLite and the UI, and how clean is its fork surface? |
| 2 | [`SUPERustam/OpenResearch`](https://github.com/SUPERustam/OpenResearch) | 4 | MIT | **OpenResearch Fork (29 commits ahead)** | Inspect PR #12's decoupled **Hypothesis Tree beside the Experiment Tree** (`open` / `testing` / `supported` / `refuted` / `inconclusive`, with no Git branch coupling) — empirical proof of OpenResearch fork effort. |
| 3 | [`zangzelin/TR-Research`](https://github.com/zangzelin/TR-Research) | 0 | MIT | **OpenResearch Fork (3 commits ahead)** | Inspect its local batch/evaluator-verified `Research` view beside `Experiments` — directly mirrors `OpenResearch#1403`. |
| 4 | [`xuzhougeng/wisp-science`](https://github.com/xuzhougeng/wisp-science) | 1,062 | AGPL-3.0 | Modular Rust/Tauri | Audit 19 Rust/Tauri crates + `wisp-acp` (Claude/Codex) + isolated per-chat persistent Python/R kernels + SSH/GPU execution. |
| 5 | [`synthetic-sciences/openscience`](https://github.com/synthetic-sciences/openscience) | 4,494 | Apache-2.0 | TypeScript/Bun Workbench | Audit desktop + web + CLI architecture and explicit file read/write permission grant enforcement. |
| 6 | [`aipoch/open-science`](https://github.com/aipoch/open-science) | 4,083 | Apache-2.0 | Electron Workbench | Audit portable `.science` Research Packages and Research Film replayable provenance model. |
| 7 | [`ResearAI/DeepScientist`](https://github.com/ResearAI/DeepScientist) | 3,447 | Apache-2.0 | Research Studio | Audit Findings Memory, "Quest-as-Repo" organization, and Codex/Claude/Kimi/OpenCode adapters. |
| 8 | [`PKU-DAIR/AutoSci`](https://github.com/PKU-DAIR/AutoSci) | 1,758 | MIT | Visual Tree + Slurm | Audit visual Research Tree, Slurm backend integration, and Claude/Codex/Antigravity adapters. |
| 9 | [`SakanaAI/AI-Scientist-v3`](https://github.com/SakanaAI/AI-Scientist-v3) | 890 | Apache-2.0 | Multi-Agent Orchestrator | Audit 6-agent headless orchestration loop and **sealed final evaluation** anti-reward-hacking mechanism. |
| 10 | [`ARA-Labs/Agent-Native-Research-Artifact`](https://github.com/ARA-Labs/Agent-Native-Research-Artifact) | 723 | MIT | File Hygiene | Audit 7-skill anti-clutter research artifact protocol and workspace lifecycle enforcement. |
| 11 | [`mikamikasuki/forest`](https://github.com/mikamikasuki/forest) | 340 | Apache-2.0 | Under 500★ Research Graph | Audit editable **Research Graph** replacing linear chat history + SymPy and PyBTeX integration. |
| 12 | [`rekursiv-ai/trackinizer`](https://github.com/rekursiv-ai/trackinizer) | 133 | Apache-2.0 | Under 500★ Epistemic Database | Audit minimalist 3-table PGlite knowledge database (`inquiries`, `edges`, `change_log`) + `/trax/` live web canvas. |
| 13 | [`psi-oss/get-physics-done`](https://github.com/psi-oss/get-physics-done) | 990 | Apache-2.0* | Physics Workflow | Audit 5-agent theoretical and computational physics workflow harness, conventions, and verification patterns. |
| 14 | [`huggingface/physics-intern`](https://github.com/huggingface/physics-intern) | 35 | None | Under 50★ Physics Harness | Audit 4-agent theoretical physics harness using fresh-context analytical, numerical, and adversarial verifier subagents. |
| 15 | [`csml-rpi/AI-CFD-Scientist`](https://github.com/csml-rpi/AI-CFD-Scientist) | 94 | None | Under 100★ Convergence | Audit explicit mesh-independence convergence contract (`mesh_independence_instructions.txt`), Slurm support, and dual LangGraph/skill runtime. |
| 16 | [`HuggingMath/theorem-os-harness`](https://github.com/HuggingMath/theorem-os-harness) | 7 | AGPL-3.0 | Under 10★ Lean 4 Harness | Audit WestlakeNLP human-in-the-loop Lean 4 workbench, Rust CLI, and zero-trust kernel verifier. |

### Track B: Multi-Agent Workspaces, Plugin Kernels, Remote-Control Daemons & AI IDEs (16 Repos)

| # | Repo | Stars | License | Signal | Architectural Question Investigated in Phase 2 |
|---:|---|---:|---|---|---|
| 17 | [`deepseek-ai/deepseek-harness`](https://github.com/deepseek-ai/deepseek-harness) | 297,235 | MIT | **Plugin-First Kernel** | Audit the Cordis "everything-is-a-plugin" kernel (`acp`, `ssh`, `jobs`, `subagent`, `team`, `deliverables`, `document`, `web`) — can we build our entire physics harness as plugins with zero core fork? |
| 18 | [`anomalyco/opencode`](https://github.com/anomalyco/opencode) | 234,245 | MIT | **Daemon + LaTeX/Sim** | Audit the Rust + TypeScript daemon/server/client monorepo, especially **`@opencode/latex`**, **`@opencode/simulation`**, `process-daemon`, and `opencode acp`. |
| 19 | [`pingdotgg/t3code`](https://github.com/pingdotgg/t3code) | 104,922 | MIT | Multi-Client Control | Audit high-framerate single-server multi-client ACP/CLI control plane, mid-thread cross-agent handoff (`Claude ↔ Codex`), and Tailscale remote UI. |
| 20 | [`MiaAI-Lab/m3code`](https://github.com/MiaAI-Lab/m3code) | 533 | MIT | **Active Fork (`t3code`)** | Audit the zero-telemetry privacy fork of `t3code` and measure real fork/rebase effort. |
| 21 | [`zed-industries/zed`](https://github.com/zed-industries/zed) | 97,200 | Multi | ACP Reference | Audit `crates/acp_thread` and `agent_ui` (canonical ACP v2 reference implementation and known reconnect/effort edge cases). |
| 22 | [`OpenHands/OpenHands`](https://github.com/OpenHands/OpenHands) | 95,844 | MIT | Agent Canvas | Audit the 2026 **Agent Canvas** ACP control plane, sandboxed runtime, and subagent/event-stream architecture. |
| 23 | [`generalaction/emdash`](https://github.com/generalaction/emdash) | 6,385 | Apache-2.0 | Worktree + SSH | Audit clean Electron parallel Git worktree orchestration and first-class remote SSH/SFTP execution. |
| 24 | [`spacering-net/codeg`](https://github.com/spacering-net/codeg) | 5,031 | Apache-2.0 | Tauri 2 + ACP + Math | Audit Tauri 2 + Rust `codeg-server`, Docker, ACP, worktrees, Monaco, and `@streamdown/math` / Mermaid rendering. |
| 25 | [`nimbalyst/nimbalyst`](https://github.com/nimbalyst/nimbalyst) | 2,205 | MIT | **`EditorHost` SDK** | Audit the unified `EditorHost` SDK (plugging in custom Physics Run Card, HDF5, or LaTeX editors), inline red/green diffs in rendered docs/diagrams, and MCP tool widgets. |
| 26 | [`Enderfga/claw-orchestrator`](https://github.com/Enderfga/claw-orchestrator) | 672 | MIT | Verification Gate | Audit independent *"checks it didn't write"* verification gate, multi-agent councils, and hard spend caps. |
| 27 | [`icesword0760/matou`](https://github.com/icesword0760/matou) | 205 | GPL-3.0 | Under 500★ Fork Graph | Audit Rust GPU-rendered **Fork Graph** across agent sessions, **prompt-cache context optimizer**, and Workspace → Task → Canvas → Session Card hierarchy. |
| 28 | [`EveningStudy/verre`](https://github.com/EveningStudy/verre) | 196 | MIT | Under 500★ Rust Core | Audit 14 MB Rust `verre-core` (`axum` + SQLite write-ahead logging/full-text search + full child process-tree cleanup + ACP v2 cross-agent parent/child `links`). |
| 29 | [`GarrickZ2/grove`](https://github.com/GarrickZ2/grove) | 50 | MIT | Under 50★ Organizer | Audit 4-step Context Harness (*Capture → Organize → Inject → Negotiate*) continuously merging scattered agent notes into linked Project Memory over ACP. |
| 30 | [`hotic/acpira`](https://github.com/hotic/acpira) | 28 | MIT | **Under 50★ Dual-Frontend** | Audit Rust ACP daemon powering Desktop + VS Code/Cursor + IntelliJ + Mobile, SSH folders, `@name` delegation, context inspector, and hot-pluggable UI panels — directly tests our hybrid remote topology. |
| 30b | [`LumaryLabsLLC/muxin`](https://github.com/LumaryLabsLLC/muxin) | 492 | Apache-2.0 | **Under 500★ Multi-Machine Hub** | *(Promoted for three-machine remote control)* Audit multi-machine agent orchestration hub, pause/resume Boxes, and remote client-to-host persistence across laptop disconnects. |
| 30c | [`EvanZhang008/open-walnut`](https://github.com/EvanZhang008/open-walnut) | 139 | MIT | **Under 500★ SSH-Drop Resilient** | *(Promoted for three-machine remote control)* Audit tmux-free persistent remote execution surviving SSH and laptop drops + internal Event Bus architecture. |

### Track C: VS Code Agent Harnesses, Branching Trees, Fleet & Scientific Extensions (14 Repos)

| # | Repo | Stars | License | Signal | Architectural Question Investigated in Phase 2 |
|---:|---|---:|---|---|---|
| 31 | [`cline/cline`](https://github.com/cline/cline) | 72,273 | Apache-2.0 | VS Code Leader | Audit checkpoint shadow-Git system, MCP hub, tool hooks, and VS Code webview communication limits. |
| 32 | [`Kilo-Org/kilocode`](https://github.com/Kilo-Org/kilocode) | 28,341 | MIT | `v2` OpenCode Core | Audit `v2` rewrite on `@opencode-ai/core` + SolidJS + parallel `subagent_delegation` inside VS Code. |
| 33 | [`Zoo-Code-Org/Zoo-Code`](https://github.com/Zoo-Code-Org/Zoo-Code) | 2,198 | Apache-2.0 | **Active Roo Fork** | Audit active successor to archived `Roo-Code`: Boomerang subagent orchestrator + Destructive Command Guard. |
| 34 | [`AI-Hydro/AI-Hydro`](https://github.com/AI-Hydro/AI-Hydro) | 10 | Apache-2.0 | **Under 10★ Science Fork** | Audit real-world computational-science fork of `cline/cline` + `aihydro-tools` Python bridge (empirical test of forking Cline for physics). |
| 35 | [`formulahendry/vscode-acp`](https://github.com/formulahendry/vscode-acp) | 423 | MIT | Under 500★ ACP Extension | Audit how ACP sessions wire into VS Code Webview and Language Model APIs. |
| 36 | [`omercnet/vscode-acp`](https://github.com/omercnet/vscode-acp) | 44 | MIT | Under 50★ Active ACP Extension | Audit actively maintained Dec 2026 VS Code ACP client and multi-agent session handling. |
| 37 | [`gnassro/phi`](https://github.com/gnassro/phi) | 19 | MIT | Under 50★ Chat Tree | Audit VS Code sidebar conversation tree with branch badges and context storage. |
| 38 | [`richardhyy/ice-vscode`](https://github.com/richardhyy/ice-vscode) | 8 | Apache-2.0 | **Under 10★ YAML Tree** | Audit forkable `.chat` YAML conversation trees implemented as a VS Code Custom Editor + MCP. |
| 39 | [`jakemismas/claude-code-nest`](https://github.com/jakemismas/claude-code-nest) | 40 | MIT | Under 50★ Agent Fleet | Audit VS Code subagent fleet dashboard, needs-input queue, and workspace organization. |
| 40 | [`dmarienko/skena`](https://github.com/dmarienko/skena) | 9 | MIT | **9★ Standout (1,242 commits)** | Audit VS Code JSON Canvas (`.canvas`) via `@xyflow/react` + Monaco/Vim + KaTeX + **live Jupyter kernels/plots + Claude Code companion + Remote-SSH**. |
| 41 | [`marimo-team/marimo-lsp`](https://github.com/marimo-team/marimo-lsp) | 140 | Apache-2.0 | Reactive `.py` + AI Tools | Audit VS Code `languageModelTools` + `chatSkills` adoption for reactive pure-Python scientific notebooks. |
| 42 | [`silx-kit/vscode-h5web`](https://github.com/silx-kit/vscode-h5web) | 54 | MIT | Under 100★ HDF5 Viewer | Audit Custom Editor WebAssembly HDF5/NeXus viewer in VS Code (and Remote-SSH binary streaming behavior). |
| 43 | [`treeverse/vscode-dvc`](https://github.com/treeverse/vscode-dvc) | 218 | Apache-2.0 | Under 500★ Experiment Table | Audit VS Code Webview implementation of multi-run experiment tables and interactive plot comparisons. |
| 44 | [`dhimitriosduka1/sCode`](https://github.com/dhimitriosduka1/sCode) | 37 | MIT | Under 50★ Slurm in VS Code | Audit native Slurm cluster job submission, queue monitoring, and log inspection inside VS Code. |

### Track D: Recursive Side-Chat Trees & Spatial Canvas Chats (10 Repos)

| # | Repo | Stars | License | Signal | Architectural Question Investigated in Phase 2 |
|---:|---|---:|---|---|---|
| 45 | [`DeadWaveWave/opencove`](https://github.com/DeadWaveWave/opencove) | 1,683 | MIT | Agent Canvas + CLI | Audit `@xyflow/react` + WebGL `xterm` + Monaco + SQLite hosting live Claude/Codex terminals + agent-callable `opencove` canvas layout CLI. |
| 46 | [`chenxiachan/thoughtdag`](https://github.com/chenxiachan/thoughtdag) | 854 | MIT | "Wires Are Context" | Audit graph context traversal, disconnecting edges without deleting nodes, exact pre-send prompt preview, KaTeX, and MCP. |
| 47 | [`shlokkhemani/rabbithole`](https://github.com/shlokkhemani/rabbithole) | 338 | MIT | Under 500★ Dual-Host MCP | Audit shared canvas engine powering both a static web app and a local Node MCP server for Claude Code/Codex + `SPEC-AUTO-TIDY.md`. |
| 48 | [`ericmjl/canvas-chat`](https://github.com/ericmjl/canvas-chat) | 111 | None | Under 500★ Scientist-Built | Audit collaborative Yjs graph (`crdt-graph.js`), highlight-to-branch (`highlight-utils.js`), in-browser Pyodide Python nodes, and pluggable node registry. |
| 49 | [`ChenRuoT/dsh-sidebar-qa`](https://github.com/ChenRuoT/dsh-sidebar-qa) | 68 | MIT | **Under 100★ Three-Policy Nested** | Audit selection-anchored arbitrary-depth side chats on `deepseek-harness` with **3 switchable context policies** (prompt-cache fork, fast-model summary, or truncation) + collapsible tree. |
| 50 | [`sluminositys/dsh-nested-followups`](https://github.com/sluminositys/dsh-nested-followups) | 54 | MIT | Under 100★ Recursive Trails | Audit unbounded recursive ancestor-isolated side-chat data model and UI on `deepseek-harness`. |
| 51 | [`dovvnloading/Graphlink`](https://github.com/dovvnloading/Graphlink) | 38 | MIT | Under 50★ (1,159 commits) Python + Charts | Audit branching canvas executing Python, rendering interactive charts (`graphlink_chart_rendering.py`), and running a budgeted undoable agent (`graphlink_execution_guard.py`). |
| 52 | [`nikhils4/forkspace`](https://github.com/nikhils4/forkspace) | 3 | MIT | **3★ (681 commits) Chat + Git Fork** | Audit synchronized **conversation-step + Git worktree co-branching** for parallel Claude Code agents + adversarial diff verifier. |
| 53 | [`NoName4Me/dsh-sidechat`](https://github.com/NoName4Me/dsh-sidechat) | 2 | MIT | **2★ Safe Sandbox** | Audit host-enforced read-only side-chat sandbox, draft-only explicit merge-back, and zero-copy promotion. |
| 54 | [`FrancescoFalcoo/GraftChat`](https://github.com/FrancescoFalcoo/GraftChat) | 2 | MIT | **2★ (89 commits) Distillation** | Audit clean standalone FastAPI + Web passage-anchored side-chat grafting and selective takeaway distillation into the parent thread. |

### Track E: Visual Epistemic, Discourse & Formal Proof Knowledge Graphs (8 Repos)

| # | Repo | Stars | License | Signal | Architectural Question Investigated in Phase 2 |
|---:|---|---:|---|---|---|
| 55 | [`ModernRelay/omnigraph`](https://github.com/ModernRelay/omnigraph) | 3,568 | MIT | Branchable Graph DB | Audit Rust Lance-backed graph database with **Git-style branching and merging**, typed ontology, and hybrid vector + keyword + graph search. |
| 56 | [`Paper-Proof/paperproof`](https://github.com/Paper-Proof/paperproof) | 565 | MIT | Lean Proof Tree | Audit VS Code and web-embeddable Gentzen natural-deduction proof tree rendering Lean 4 tactic histories. |
| 57 | [`madebyzan/knovum`](https://github.com/madebyzan/knovum) | 229 | MIT | **3-Scout Overlap** | Audit Tauri 2 + Vue 3 + 60fps Konva + KaTeX + LanceDB + `.canvas` + passage/page citations and **automatic citation staleness flagging** + ACP. |
| 58 | [`hanwenzhu/LeanArchitect`](https://github.com/hanwenzhu/LeanArchitect) | 99 | Apache-2.0 | Under 100★ Code-First Dependency Graph | Audit auto-extracting formal dependency graphs directly from Lean 4 `@[blueprint]` proof terms into LaTeX. |
| 59 | [`DiscourseGraphs/discourse-graph`](https://github.com/DiscourseGraphs/discourse-graph) | 54 | Apache-2.0 | Under 100★ (1,961 commits) Discourse Graph | Audit canonical Question / Claim / Evidence / Source typed scientific graph monorepo (`content-model`, `database`, `types`, `ui`). |
| 60 | [`DiscourseGraphs/discourse-graph-obsidian`](https://github.com/DiscourseGraphs/discourse-graph-obsidian) | 32 | Apache-2.0 | Under 50★ Local Markdown | Audit local-first Markdown + Datacore + canvas Discourse Graph persistence and query mechanics. |
| 61 | [`NyxFoundation/lean-atlas`](https://github.com/NyxFoundation/lean-atlas) | 28 | MIT | **Under 50★ Hairball Killer** | Audit **Lean Compass** review-cone dependency slicing (93.8% clutter cut) and type-level vs. value-level edge classification. |
| 62 | [`hotherio/claimgraph`](https://github.com/hotherio/claimgraph) | 1 | MIT | **1★ Staleness Engine** | Audit Git-trailer claim dependency graph computing transitive effective status and exact refutation blast radius (`affected claims`). |

### Track F: Scientific Simulation Trackers, Provenance Stores & Multimodal Data Viewers (12 Repos)

| # | Repo | Stars | License | Signal | Architectural Question Investigated in Phase 2 |
|---:|---|---:|---|---|---|
| 63 | [`marimo-team/marimo`](https://github.com/marimo-team/marimo) | 24,012 | Apache-2.0 | Reactive `.py` Notebook | Audit static/dynamic cell dependency engine for deterministic, Git-diffable figure and analysis scripts. |
| 64 | [`marimo-team/marimo-pair`](https://github.com/marimo-team/marimo-pair) | 442 | Apache-2.0 | Under 500★ Human + Agent | Audit live human + agent co-editing protocol over reactive `.py` notebooks. |
| 65 | [`rerun-io/rerun`](https://github.com/rerun-io/rerun) | 12,025 | Apache-2.0 | Multimodal Viewer | Audit Rust/WebGPU multi-timeline scientific tensor and time-series viewer and web embedding ergonomics. |
| 66 | [`gradio-app/trackio`](https://github.com/gradio-app/trackio) | 1,833 | MIT | Agent-Queryable | Audit Hugging Face local-first SQLite-to-Parquet tracker with direct agent CLI and SQL querying. |
| 67 | [`silx-kit/h5web`](https://github.com/silx-kit/h5web) | 269 | MIT | Under 500★ Remote HDF5 | Audit `@h5web/app` React/WebGL + `h5wasm`/`h5grove` **zero-download server-side HDF5 slicing**. |
| 68 | [`glotzerlab/signac`](https://github.com/glotzerlab/signac) | 148 | BSD-3-Clause | Under 500★ Lustre-Safe | Audit lock-free JSON statepoint workspace hashing and schema-on-read queries on HPC filesystems. |
| 69 | [`glotzerlab/signac-dashboard`](https://github.com/glotzerlab/signac-dashboard) | 16 | BSD-3-Clause | **Under 25★ Physics Cards** | Audit pluggable non-scalar job card modules (image, text, schema, custom physics readouts — directly answers `OpenResearch#1403`). |
| 70 | [`glotzerlab/row`](https://github.com/glotzerlab/row) | 19 | BSD-3-Clause | Under 25★ Rust Slurm | Audit Rust + TOML Slurm-native workflow successor to archived `signac-flow`. |
| 71 | [`calkit/calkit`](https://github.com/calkit/calkit) | 62 | MIT | Under 100★ Publication Tracking | Audit how `calkit` binds computations and DVC datasets directly to LaTeX/Overleaf/Quarto figures (direct reference for tracking files used by papers before cleanup and for publication handoff). |
| 72 | [`aiidateam/aiida-workgraph`](https://github.com/aiidateam/aiida-workgraph) | 34 | MIT | Under 50★ Provenance Graph | Audit visual workflow builder over AiiDA's strict immutable provenance graph. |
| 73 | [`smec-ethz/bamboost`](https://github.com/smec-ethz/bamboost) | 7 | MIT | **Under 10★ ETH Physics** | Audit ETH Zürich HDF5 simulation collection + SQLite index + terminal UI for computational physics sweeps. |
| 74 | [`balerat/sillon`](https://github.com/balerat/sillon) | 1 | Apache-2.0 | **1★ "Git for Sims"** | Audit SQLite metadata + automatic HDF5 array store + figure-to-run provenance engine. |

### Track G: Hardened HPC / Slurm / SSH Runners & Physics Safety Runtimes (7 Repos)

| # | Repo | Stars | License | Signal | Architectural Question Investigated in Phase 2 |
|---:|---|---:|---|---|---|
| 75 | [`iowarp/clio-kit`](https://github.com/iowarp/clio-kit) | 35 | BSD-3-Clause | **Under 50★ Scientific MCPs** | Audit 39 scientific MCP servers (`hdf5` hierarchical slice reads, `slurm`, `lmod`, `spack`, `darshan`, `paraview`, `plot`, `parquet`, `arxiv`). |
| 76 | [`ksterx/srunx`](https://github.com/ksterx/srunx) | 23 | Apache-2.0 | Under 25★ Slurm Runner | Audit durable remote Slurm job submission, state tracking, and artifact management. |
| 77 | [`Charlie-Z-work/slurm-mcp-server`](https://github.com/Charlie-Z-work/slurm-mcp-server) | 6 | MIT | **6★ Two-Factor-Safe Slurm** | Audit two-factor-safe shared SSH connections that fail fast instead of triggering lockouts + orphan-watch adoption across restarts + SSH Command Guard (fixes `OpenResearch#713`). |
| 78 | [`WenzhuoXu/slurm-mcp`](https://github.com/WenzhuoXu/slurm-mcp) | 5 | None | Under 10★ Cluster Discovery | Audit partition, quality-of-service, and quota auto-discovery + unified bare GPU/Slurm execution + result pullback. |
| 79 | [`ju-pixel/clusterpilot`](https://github.com/ju-pixel/clusterpilot) | 4 | MIT | **4★ Physics Sync** | Audit physics PhD shared-SSH `rsync` + non-blocking poll daemon for inner-loop cluster runs. |
| 80 | [`wengao65-svg/SimFlow`](https://github.com/wengao65-svg/SimFlow) | 3 | MIT | **3★ Sleeper Gem** | Audit multi-harness (`.claude` / `.codex` / `.opencode`) computational-physics provenance and safety runtime (`result_contract.schema.json`, `verification.json`, `hpc-job.schema.json`, `experiment_notebook.schema.json`). |
| 81 | [`xpluspro/Awaitless`](https://github.com/xpluspro/Awaitless) | 2 | MIT | **2★ Durable Async** | Audit durable local/SSH/Slurm async task scheduler with first-in, first-out admission control. |

---

## 3. Tier 2: High-Leverage Small & Forked Gems (33 Repos — Included in Phase 2)

These 33 verified small and forked repositories from Workstreams 04–08 had the highest signal-to-size ratio and were included in the completed 117-repository Phase 2 sweep:

| Cluster | High-Signal Tier-2 Repos (Verified Stars / License / Unique Mechanism) |
|---|---|
| **4 Extra Active `OpenResearch` Forks** | [`soul667/OpenResearch`](https://github.com/soul667/OpenResearch) (0★, MIT — plugin bundles + viewer sandbox + video) · [`krzkapera/OpenResearch`](https://github.com/krzkapera/OpenResearch) (0★, MIT, 33 commits ahead — configurable ACP, 20 helpers, Slurm `--cpus`/`--mem`) · [`polats/crux`](https://github.com/polats/crux) (1★, 123 commits ahead — clickable file-citation chips + documented upstream-merge playbook) · [`gardoslab/OpenResearch`](https://github.com/gardoslab/OpenResearch) (1★, MIT, 111 commits ahead — Boston University Grid Engine cluster support + `.pptx` preview) |
| **Physics, Formal Math & Governance Micro-Gems** | [`Kdevos12/seshat`](https://github.com/Kdevos12/seshat) (5★, Apache-2.0 — Lean 4 classical-first + human-signed formalization gate + hash-chained journal) · [`Sudo-RR/Physlib-knowledge-graph`](https://github.com/Sudo-RR/Physlib-knowledge-graph) (0★, Apache-2.0 — non-hairball spatial "city" map of Lean 4 `PhysLib`) · [`SeeleAI/Thoth`](https://github.com/SeeleAI/Thoth) (51★, MIT — dual Claude + Codex dashboard + `argue` verdicts) · [`kaust-ark/ARK`](https://github.com/kaust-ark/ARK) (38★, Apache-2.0 — Slurm + 6-agent dashboard) · [`xieyulai/steer`](https://github.com/xieyulai/steer) (30★, Apache-2.0 — frozen exam governance on existing repos) · [`Daviddjddu/Autonumerics`](https://github.com/Daviddjddu/Autonumerics) (5★ — PDE residual verification + frozen manifests) · [`karpathy/autoresearch`](https://github.com/karpathy/autoresearch) (102,565★ — canonical minimal baseline for contrast) |
| **ACP, Zotero-Math & Persistent Daemon Gems** | [`firekern/zusia`](https://github.com/firekern/zusia) (46★, MIT — **Zotero ACP panel rendering KaTeX + numbered Definition/Lemma/Theorem boxes with clickable `\ref` back-links**) · [`aaen-studios/loom`](https://github.com/aaen-studios/loom) (11★, MIT — ACP client rendering live interactive charts and calculators in chat) · [`os-factory/har`](https://github.com/os-factory/har) (154★, Apache-2.0 — Git `Factory Commits` verification proofs) · [`timwuhaotian/the-pair`](https://github.com/timwuhaotian/the-pair) (379★, Apache-2.0 — read-only Mentor vs. Executor) · [`smagnuso/hydra-acp`](https://github.com/smagnuso/hydra-acp) (58★, MIT — multi-client shared ACP daemon) · [`plurnk/plurnk`](https://github.com/plurnk/plurnk) (17★, MIT — non-compacted "Perpetual Context" ACP v2 daemon) |
| **VS Code Micro-Gems** | [`subhashkhileri/agntree`](https://github.com/subhashkhileri/agntree) (10★, MIT — multi-agent Git worktree tree) · [`a9a4k/vscode-deck`](https://github.com/a9a4k/vscode-deck) (14★, MIT — persistent tmux agent tabs) · [`etienneschalk/scientific-data-viewer`](https://github.com/etienneschalk/scientific-data-viewer) (27★, MIT — `uv` + `xarray` Zarr/NetCDF/HDF5 viewer) · [`yonge123/vscode-markdown-nodegraph`](https://github.com/yonge123/vscode-markdown-nodegraph) (0★, MIT — pinned graph coordinates) |
| **Side-Chat Tree & Epistemic Graph Modules** | [`omdsh-dev/DSH-better-sidebar`](https://github.com/omdsh-dev/DSH-better-sidebar) (5,525★, MIT — flagship DeepSeek Harness workbench and side-chat host) · [`Rice00/dsh-tree-view`](https://github.com/Rice00/dsh-tree-view) (5★, MIT, 117 commits — single-sidebar-entry archive-flip tree view) · [`robiteame/dsh-session-tree-extension`](https://github.com/robiteame/dsh-session-tree-extension) (12★, MIT — append-only JSONL `SessionTree`) · [`janaka4345/z-chat-ai`](https://github.com/janaka4345/z-chat-ai) (0★, 245 commits — PostgreSQL 18 hierarchical tree-path storage + stream locks) · [`DreamC0der-AI/ddag`](https://github.com/DreamC0der-AI/ddag) (4★, MIT — bottom-up evidence-gated claim verification MCP) · [`hishamk/spatialboard`](https://github.com/hishamk/spatialboard) (29★, MIT, 238 commits — MIT canvas SDK alternative to tldraw + compact LLM board format) · [`leanprover/verso-blueprint`](https://github.com/leanprover/verso-blueprint) (52★, 1,139 commits — official Lean-native next-generation blueprint) · [`trapoom555/claude-paperloom`](https://github.com/trapoom555/claude-paperloom) (95★, Apache-2.0 — self-maintaining paper claim graph) |
| **Physics Sweep, Safety & HPC Archiving** | [`CSCfi/slurm-mcp`](https://github.com/CSCfi/slurm-mcp) (1★ — Go Unix-socket + **short-lived cache** preventing Slurm login-node overload) · [`toolsforexperiments/labcore`](https://github.com/toolsforexperiments/labcore) (5★ — Pfaff Lab superconducting-qubit sweep algebra + self-describing `DDH5` HDF5 axes) · [`materialsproject/custodian`](https://github.com/materialsproject/custodian) (193★, MIT — numerical-health validators and on-the-fly convergence recovery) · [`dirkpetersen/froster`](https://github.com/dirkpetersen/froster) (27★, Apache-2.0 — Go/DuckDB checksummed cluster-disk to cloud/archive storage tool before pruning) · [`MSKazemi/novafabric`](https://github.com/MSKazemi/novafabric) (10★ — portable replayable Run Capsules) |

---

## 4. Verified Traps, Archived Repos & Exclusions

Phase 1 directly checked `LICENSE` files, archive flags, and redirects so Phase 2 skipped dead ends:

- **Proprietary / Commercial License Traps:** `andrepimenta/claude-code-chat` (All Rights Reserved), `yashagldit/Claude-Code-History-VSCode` (All Rights Reserved), `076923/python-image-preview` (All Rights Reserved), `infranodus/infranodus-vscode-extension` (All Rights Reserved), `tldraw` (commercial watermark license in production — prefer MIT `@xyflow/react` + `elkjs`, `Konva`, or `hishamk/spatialboard`), `posit-dev/positron` (Elastic-2.0), `Hello-QM/catgo-LRG` (open-source releases stop at v1.4.x; v1.5+ closed).
- **Archived, Superseded, or Pivoted Repos (Audited Active Successors Instead):**
  - `RooCodeInc/Roo-Code` (archived May 2026) → audited **`Zoo-Code-Org/Zoo-Code`** and **`Kilo-Org/kilocode`** (`v2`).
  - `continuedev/continue` (read-only after v2.0.0), `microsoft/vscode-copilot-chat` (merged into `microsoft/vscode`), `refact`, `tabby`, `21st-dev/1code`, `coder/agentapi` (archived).
  - `voideditor/void` (abandoned Code-OSS fork — empirical evidence against forking VS Code).
  - `stravu/crystal` → replaced by **`nimbalyst/nimbalyst`**; `BloopAI/vibe-kanban` (sunsetting) → `dexloom/vibe-kanban-indie`.
  - `glotzerlab/signac-flow` (archived) → audited **`glotzerlab/row`**; `quantify-os/quantify-core` (end of life → merged into GitLab `quantify-os/quantify`).
- **Verified HTTP 404s (Dropped):** `Leeroo-AI/kapso`, `AutoX-AI-Labs/AutoR`, `pzqpzq/Principia`, `xqh19970407/PhysAgent`.

---

## 5. Phase 2 Execution Summary

Phase 2 executed **Option 2 (Ultra-Comprehensive Tier 1 + Tier 2)** in parallel waves of dedicated per-repository subagents, shallow-cloning each repository and verifying every claim directly in source code. The completed results live in:
- [`02-repo-audits/`](../02-repo-audits/) — 117 individual code-cited audit reports
- [`03-comparison-and-architecture/01-master-comparison-matrix.md`](../03-comparison-and-architecture/01-master-comparison-matrix.md) — sortable master table of all 117 repositories
- [`03-comparison-and-architecture/02-backbone-deep-comparison.md`](../03-comparison-and-architecture/02-backbone-deep-comparison.md) — head-to-head comparison of the 32 full backbones
- [`03-comparison-and-architecture/03-borrowable-modules-and-patterns.md`](../03-comparison-and-architecture/03-borrowable-modules-and-patterns.md) — concrete modules, hidden gems, and bug fixes to borrow
- [`03-comparison-and-architecture/04-recommended-architecture-and-roadmap.md`](../03-comparison-and-architecture/04-recommended-architecture-and-roadmap.md) — final recommended architecture and phased build plan
