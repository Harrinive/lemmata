# Workstream 05: Multi-Agent Desktop/Web Workspaces, Orchestrators & Agentic IDEs Discovery Catalog

> **Phase 1 Discovery Report — Auto-Research Harness Study**
> **Verification Date:** 2026-12-19 (all repository URLs, star/fork counts, last push dates, licenses, archived/fork flags, dependency manifests, and README/architecture facts verified live via GitHub REST API — zero repos cloned, zero fabricated metrics)
> **Scope:** Open-source multi-agent desktop/web workspaces, parallel coding harnesses, ACP (Agent Client Protocol) clients & registries, AI-native IDEs & editor forks, agentic coworking/chat workspaces, and small/low-star (`<500★`) indie gems & active forks.
> **Target Capabilities Evaluated (#1–#8):**
> 1. Model- & harness-agnostic orchestration (Claude Code, Codex, OpenCode, Gemini CLI, ACP, MCP)
> 2. Numerical simulation / long-running job tracking (local & remote SSH/HPC)
> 3. Subagents tracker (parallel agents, worktrees, swarm board, logs, steering)
> 4. Side chat / tree of side chats (branching, anchored side threads, context isolation)
> 5. File explorer, text editing, multimedia support (LaTeX, Lean, PDF, plots, data viewers)
> 6. Logical knowledge organization / visual workspace (beyond Git ancestry)
> 7. File hygiene / workspace organization & safe pruning
> 8. Extensibility / forkability (permissive license, clean TS/Rust/Python/Go architecture, plugin hooks)

---

## Executive Summary & 2025–2026 Architectural Landscape

Across **124 verified open-source repositories** (spanning 56 Cluster 1 command centers & ACP platforms, 13 Cluster 2 AI-native IDEs & notebook workspaces across 12 entries, 17 Cluster 3 agentic chat/cowork apps, and 38 Cluster 4 low-star `<500★` indie workspaces, ACP v2 pioneers & active forks), six decisive architectural shifts have reshaped what is forkable and borrowable for a theoretical/computational physics research harness:

1. **ACP v2 + Stabilized Subagent Sessions Solve #1 and #3 at the Wire Layer:** On November 20, 2026, `agentclientprotocol/agent-client-protocol` stabilized **Subagent Sessions** across ACP v1 and v2 (`subagent_update`, child `sessionId`, cross-session `session_message`, and client `session/cancel`), alongside the hourly-updated `agentclientprotocol/registry`. Coding CLIs (`claude-acp`, `codex-acp`, `opencode acp`, `gemini --acp`, `goose`, `dsh`, `agy acp`) now speak one JSON-RPC protocol, and even `OpenHands`, `Open WebUI`, `Jupyter AI`, `Zed`, `DeepChat`, `T3 Code`, and `AionUi` have adopted ACP. Forking or building a physics harness in late 2026 should **target ACP v2 + MCP natively** rather than maintaining bespoke PTY scrapers.
2. **Convergence on the "Local Core Daemon + Multi-Frontend" Pattern:** Independent of Workstream 03's hybrid design recommendation, the sharpest new 2026 workspaces converged on a single local Rust/TS daemon serving identical state over HTTP/WebSocket to a thin native shell (Tauri/GPUI), browser UI, and editor extensions: **`EveningStudy/verre`** (~14 MB Rust `verre-core` + thin Tauri wrapper), **`hotic/acpira`** (single Rust ACP engine powering desktop app + VS Code/Cursor + IntelliJ + mobile), **`spacering-net/codeg`** (`codeg-server` + Tauri + Docker), **`pingdotgg/t3code`**, **`anomalyco/opencode`**, **`smagnuso/hydra-acp`**, and **`plurnk/plurnk`**.
3. **True Plugin-First Extensibility & Custom Scientific Viewers Are Finally Real:** Rather than hardcoded chat/diff panes, three standout MIT/Apache-2.0 architectures make domain-specific physics views (Run Cards, H5Web/NPZ viewers, Epistemic Knowledge Graphs, LaTeX/Lean surfaces) first-class without fighting upstream merges:
   - **`deepseek-ai/deepseek-harness`** (`297,235★`, MIT): Cordis spatiotemporal plugin kernel where *every* layer (`acp`, `ssh`, `jobs`, `subagent`, `team`, `deliverables`, `document`, `session-query`, `web`) is a hot-unloadable plugin with no privileged core to patch.
   - **`nimbalyst/nimbalyst`** (`2,205★`, MIT, successor to `stravu/crystal`): Unified `EditorHost` extension contract where built-in and user/agent-authored editors (Markdown, Mermaid, Excalidraw, CSV, Monaco) are equal first-class citizens with inline red/green diff review in rendered documents, plus visual MCP tool widgets.
   - **`hotic/acpira`** (`28★`, MIT): Folder-based hot-pluggable plugins adding tools, hooks, MCP servers, UI panels, or entire agents — with human confirmation and rollback.
4. **Hidden Low-Star Gems Pioneer What Big Coding Harnesses Still Lack (#4, #6, #8):** Almost no mainstream coding harness (`Orca`, `T3 Code`, `Paradev`, `Emdash`) builds side-chat trees (#4) or living knowledge organization (#6). Those breakthroughs live in `<500★` indie repos:
   - **`GarrickZ2/grove`** (`50★`, MIT): Formalizes a 4-move **Context Harness** (*Capture → Organize → Inject → Negotiate*) where agents leave notes and an organizer continuously merges them into linked Project Memory.
   - **`icesword0760/matou`** (`205★`, GPL-3.0): Native Rust/GPUI workbench with a **Fork DAG**, **Zero-MCP KV-cache context optimizer**, and **Workspace → Task → Canvas → Session Card** hierarchy.
   - **`madebyzan/knovum`** (`229★`, MIT): Local-first AI research knowledge workspace (infinite canvas, PDFs/notes/code, citation back-links to exact passage/page) acting as an ACP client.
   - **`firekern/zusia`** (`46★`, MIT): Zotero ACP study buddy rendering KaTeX math, numbered Definition/Lemma/Theorem boxes with clickable `\ref` back-links, and inline diagrams.
   - **`aaen-studios/loom`** (`11★`, MIT): ACP client where agents return live interactive charts, tables, forms, and calculators directly inside chat turns.
5. **Independent Verification Harnesses Emerge to Counter Agent Self-Reporting Bias (#8a):** Addressing the exact ARFT/HackBench reward-hacking failure identified in Workstream 01, **`Enderfga/claw-orchestrator`** (`672★`, MIT — *"a run only counts as done when checks it didn't write pass"*), **`os-factory/har`** (`154★`, Apache-2.0 — deterministic verification + Git `Factory Commits` proofs + OpenTelemetry), **`timwuhaotian/the-pair`** (`379★`, Apache-2.0 — read-only Mentor vs. write-enabled Executor), and **`al3x4kov/teleharness`** (`44★`, MIT — adversarial cross-model verification) provide concrete source-level verification-gate patterns.
6. **SSH-Resilient & Multi-Machine Remote Execution Has Matured (#2):** For physicists running simulations on Linux workstations and Slurm clusters, **`generalaction/emdash`** (`6,385★`, Apache-2.0, SSH/SFTP worktrees), **`stablyai/orca`** (`194,466★`, MIT, native `ssh2`), **`EvanZhang008/open-walnut`** (`139★`, MIT, tmux-free SSH-drop-resilient remote sessions), **`LumaryLabsLLC/muxin`** (`492★`, Apache-2.0, multi-machine GPUI hub + isolated Boxes), **`ParadevAI/Paradev`** (`17,543★`, MIT, laptop-close resilient remote agents), and **`Kagura-0001/lucid`** (`2★`, MIT, SSH/tmux subagent TUI) show clean patterns for resilient remote compute control planes.

---

## Critical 2026 Lineage, Rebrand & Archive Tracker

Before cloning anything in Phase 2, note these verified status changes as of December 2026:

| Historical / Prompt Name | Current Canonical Repo / Status (Verified 2026-12-19) | Phase 2 Action |
|---|---|---|
| `sst/opencode` | Moved to **`anomalyco/opencode`** (`234,245★`, MIT, active daily; legacy Go repo `opencode-ai/opencode` frozen Sep 2025) | Audit `anomalyco/opencode` |
| `superset-sh/superset` | Rebranded/moved to **`ParadevAI/Paradev`** (`17,543★`, MIT, active daily) | Audit `ParadevAI/Paradev` |
| `getAsterisk/claudia` | Rebranded/moved to **`winfunc/opcode`** (`22,504★`, AGPL-3.0); active i18n fork `who10086/claudia-global` (`515★`) | Reference `winfunc/opcode` |
| `stravu/crystal` | Deprecated Feb 2026 (`3,133★`, MIT); succeeded by **`nimbalyst/nimbalyst`** (`2,205★`, MIT, active) | Audit `nimbalyst/nimbalyst` |
| `block/goose` | Moved to Linux Foundation AAIF: **`aaif-goose/goose`** (`57,866★`, Apache-2.0, active daily; now includes `oi-kit` Rust crates) | Audit `aaif-goose/goose` |
| `lobehub/lobe-chat` | Rebranded to **`lobehub/lobehub`** (`86,762★`, custom license, "Super-Agents on Your Team") | Reference-Only |
| `ruvnet/claude-flow` | Rebranded/redirected to **`ruvnet/ruflo`** (`84,688★`, MIT, active daily) | Reference-Only |
| `BloopAI/vibe-kanban` | **Sunsetting announced** (`29,048★`, Apache-2.0); active solo-dev fork **`dexloom/vibe-kanban-indie`** (`75★`, Apache-2.0) | Reference fork if needed |
| `21st-dev/1code` | **Archived read-only** (`5,549★`, Apache-2.0, last push 2026-03-06) | Reference-Only |
| `voideditor/void` | **Pivoted!** Original VS Code fork moved to `voideditor/void-legacy` & community fork **`OpenCortexIDE/cortexide`** (`184★`, MIT); main `voideditor/void` (`28,690★`, MIT) is now a spec-driven worktree chat desktop app | Audit `voideditor/void` (spec-chat UX) or `cortexide` (VS Code fork) |
| `coder/agentapi` | **Archived/deprecated** (`1,492★`, MIT, last push 2026-09-13; replaced by ACP ecosystem) | Skip |
| `Msty` | Remains **closed-source / commercial**; open-source equivalents are `Cherry Studio`, `AnythingLLM`, `Open WebUI`, `Jan`, `OpenWork`, `AionUi` | Skip (proprietary) |

---

## Master Phase 2 Deep-Clone Audit Shortlist

| Priority Tier | Role in Study | Verified Repositories |
|---|---|---|
| **Tier 1: `Must` (15 repos / 14 tracks)** — Primary Forkable Foundations (6 tracks) | Could serve directly as the daemon/UI foundation or plugin host | `deepseek-ai/deepseek-harness`, `anomalyco/opencode`, `nimbalyst/nimbalyst`, `pingdotgg/t3code` (+ zero-telemetry fork `MiaAI-Lab/m3code`), `spacering-net/codeg`, `generalaction/emdash` |
| **Tier 1: `Must` (15 repos / 14 tracks)** — Critical Architecture References (8 tracks) | Best-in-class source code for specific missing features (#1–#8) | `EveningStudy/verre`, `hotic/acpira`, `GarrickZ2/grove`, `icesword0760/matou`, `madebyzan/knovum`, `zed-industries/zed`, `OpenHands/OpenHands`, `Enderfga/claw-orchestrator` |
| **Tier 2: `Strong` (23 entries)** — High-Value Subsystem Extraction | Specific modules worth auditing (SSH, verification, multimedia, ACP libs, branching chat, IDEs/notebooks, Zotero) | `stablyai/orca`, `ParadevAI/Paradev`, `aicodeking/pandacode`, `zhukunpenglinyutong/desktop-cc-gui`, `backnotprop/plannotator`, `eclipse-theia/theia` (`theia-ide`), `marimo-team/marimo`, `jupyterlab/jupyter-ai`, `aaif-goose/goose`, `LibreChat-AI/LibreChat`, `different-ai/openwork`, `iOfficeAI/AionUi`, `LumaryLabsLLC/muxin`, `EvanZhang008/open-walnut`, `os-factory/har`, `timwuhaotian/the-pair`, `firekern/zusia`, `aaen-studios/loom`, `smagnuso/hydra-acp`, `plurnk/plurnk`, `zvzuola/acp-components`, `marimo-team/use-acp`, `langgenius/mosoo-agent-driver` |

---

## Cluster 1: Multi-Agent Desktop/Web Command Centers, Parallel Coding Harnesses & ACP Ecosystem

### Cluster 1 Summary Table (56 Verified Repos)

| Repo | Stars | Forks | Last Push | License | Archetype | Stack & Protocol | Features (#1–#8) | Low-Star / Fork | Phase 2 Priority |
|---|---:|---:|---|---|---|---|---|---|---|
| [`deepseek-ai/deepseek-harness`](https://github.com/deepseek-ai/deepseek-harness) | 297,235 | 37,410 | 2026-12-17 | MIT | Plugin-First Agent Harness + Web/Desktop | TS (Cordis) / ACP, MCP, SSH, native | #1, #2, #3, #5, #8 | — | **Must** |
| [`anomalyco/opencode`](https://github.com/anomalyco/opencode) | 234,245 | 32,211 | 2026-12-19 | MIT | Agent Engine + Daemon + Desktop/Web/TUI | Rust + TS/Bun / ACP, MCP, LSP, native | #1, #3, #5, #8 | Rebrand (`sst/opencode`) | **Must** |
| [`stablyai/orca`](https://github.com/stablyai/orca) | 194,466 | 12,569 | 2026-12-19 | MIT | Parallel Agent IDE & Bot Fleet | Electron + Vite / PTY, `ssh2`, SDK, ACP | #1, #2, #3, #5, #8 | — | **Strong** |
| [`farion1231/cc-switch`](https://github.com/farion1231/cc-switch) | 162,388 | 10,539 | 2026-12-18 | MIT | Multi-CLI Config/MCP/Skills Manager | Tauri 2 + Rust + React / Config bridge | #1, #7, #8 | — | Reference-Only |
| [`pingdotgg/t3code`](https://github.com/pingdotgg/t3code) | 104,922 | 17,585 | 2026-12-19 | MIT | Multi-Device Agent Control Plane | TS + Electron/Web/Mobile / ACP, CLI | #1, #2, #3, #5, #8 | Forked by `m3code` | **Must** |
| [`OpenHands/OpenHands`](https://github.com/OpenHands/OpenHands) | 95,844 | 12,890 | 2026-12-19 | MIT | Agent Canvas Control Center | TS + React + Monaco + xterm / ACP, Docker/VM | #1, #2, #3, #5, #8 | — | **Must** |
| [`ruvnet/ruflo`](https://github.com/ruvnet/ruflo) | 84,688 | 9,965 | 2026-12-18 | MIT | Multi-Player Swarm Meta-Harness | TS + Rust + WASM / MCP, CLI wrapping | #1, #3, #6, #8 | Rebrand (`claude-flow`) | Reference-Only |
| [`multica-ai/multica`](https://github.com/multica-ai/multica) | 60,918 | 8,020 | 2026-12-18 | Custom (Source-Avail) | Shared Board Team Workspace | Go daemon + Web + Docker / CLI agents | #1, #2, #3 | — | Reference-Only |
| [`codewhale-hq/Codewhale`](https://github.com/codewhale-hq/Codewhale) | 41,277 | 3,593 | 2026-12-18 | MIT | Rust Multi-Agent Engine + Desktop/TUI | Rust (Ratatui + app-server) / ACP, MCP | #1, #3, #8 | — | Reference-Only |
| [`manaflow-ai/cmux`](https://github.com/manaflow-ai/cmux) | 29,239 | 2,767 | 2026-12-19 | Custom (`NOASSERTION`) | Agent-Native macOS Terminal Mux | Swift + Ghostty + OpenTUI / PTY | #1, #3 | — | Reference-Only |
| [`BloopAI/vibe-kanban`](https://github.com/BloopAI/vibe-kanban) | 29,048 | 3,097 | 2026-12-05 | Apache-2.0 | Kanban Parallel Worktree Orchestrator | Rust + React / CLI executors, MCP | #1, #3, #5 | Sunsetting (`dexloom` fork) | Reference-Only |
| [`getpaseo/paseo`](https://github.com/getpaseo/paseo) | 28,403 | 3,546 | 2026-12-19 | Custom (`NOASSERTION`) | Desktop/Mobile/Web ADE | Electron + React / CLI agents, worktrees | #1, #3, #5 | — | Reference-Only |
| [`slopus/happy`](https://github.com/slopus/happy) | 25,117 | 2,177 | 2026-12-19 | MIT | E2E Encrypted Remote Agent Client | Swift + TS / ACP, CLI wrapping | #1, #2, #3 | Forked by `happier` | Reference-Only |
| [`winfunc/opcode`](https://github.com/winfunc/opcode) | 22,504 | 1,704 | 2026-11-06 | AGPL-3.0 | Claude Code Desktop GUI & Toolkit | Tauri 2 + Rust + React / Claude CLI, MCP | #3, #5, #8 | Rebrand (`claudia`) | Reference-Only |
| [`backnotprop/plannotator`](https://github.com/backnotprop/plannotator) | 17,574 | 1,422 | 2026-12-19 | Apache-2.0 | Interactive Plan/Artifact/Diff Annotator | React + Dockview / ACP, Claude/OpenCode SDK | #1, #4, #5, #8 | — | **Strong** |
| [`ParadevAI/Paradev`](https://github.com/ParadevAI/Paradev) | 17,543 | 1,590 | 2026-12-19 | MIT | Parallel Worktree Workspace + Agent MCP | TS + Electron/Mobile / CLI, MCP, remote | #1, #2, #3, #5, #8 | Rebrand (`superset`) | **Strong** |
| [`OrchestratorInc/agent-orchestrator`](https://github.com/OrchestratorInc/agent-orchestrator) | 15,993 | 2,174 | 2026-12-19 | Apache-2.0 | Fleet Kanban Supervisor (35+ agents) | TS + Desktop/Mobile / ACP, CLI, worktrees | #1, #3 | — | Reference-Only |
| [`siteboon/claudecodeui`](https://github.com/siteboon/claudecodeui) | 15,061 | 2,241 | 2026-12-18 | AGPL-3.0 | Self-Hosted Web/Mobile/Electron UI | Electron + React + CodeMirror / Claude, Codex, OpenCode SDKs | #1, #2, #5 | — | Reference-Only |
| [`max-sixty/worktrunk`](https://github.com/max-sixty/worktrunk) | 13,077 | 538 | 2026-12-18 | Apache-2.0 | Git Worktree CLI for Agent Fleets | Rust / Git hooks + worktree lifecycle | #3, #7 | — | Reference-Only |
| [`HarnessMD/munder-difflin`](https://github.com/HarnessMD/munder-difflin) | 10,667 | 1,514 | 2026-12-18 | MIT | Virtual-Office Multi-Agent Desktop | Electron + Monaco + SQLite / CLI PTYs | #1, #3, #5, #6 | — | Reference-Only |
| [`smtg-ai/claude-squad`](https://github.com/smtg-ai/claude-squad) | 8,998 | 650 | 2026-11-13 | AGPL-3.0 | Tmux Parallel Agent TUI | Go / `tmux` + Git worktrees | #1, #3 | — | Skip |
| [`generalaction/emdash`](https://github.com/generalaction/emdash) | 6,385 | 713 | 2026-12-16 | Apache-2.0 | Local & SSH Parallel Worktree Desktop | Electron + TS / CLI agents + SSH/SFTP | #1, #2, #3, #5, #8 | — | **Must** |
| [`tiann/hapi`](https://github.com/tiann/hapi) | 5,653 | 720 | 2026-12-17 | AGPL-3.0 | Local-First Remote Handoff Hub | TS/Bun + iOS/Android/PWA / CLI wrapping | #1, #2, #3 | — | Reference-Only |
| [`21st-dev/1code`](https://github.com/21st-dev/1code) | 5,549 | 600 | 2026-03-06 | Apache-2.0 | Cursor-Style Multi-Agent Desktop | Electron + Monaco + SQLite / Claude SDK, ACP | #1, #3, #5 | **Archived** | Reference-Only |
| [`spacering-net/codeg`](https://github.com/spacering-net/codeg) | 5,031 | 624 | 2026-12-17 | Apache-2.0 | Collaborative Multi-Agent Workspace | Tauri 2 + Rust `codeg-server` + Monaco + Math/Mermaid / ACP | #1, #2, #3, #5, #8 | — | **Must** |
| [`agentclientprotocol/agent-client-protocol`](https://github.com/agentclientprotocol/agent-client-protocol) | 4,906 | 588 | 2026-12-16 | Apache-2.0 | Core ACP v1/v2 Spec & Rust Schema | Rust + JSON-RPC + MDX docs / ACP v2 | #1, #3, #8 | — | Reference-Only (Spec) |
| [`zhukunpenglinyutong/desktop-cc-gui`](https://github.com/zhukunpenglinyutong/desktop-cc-gui) | 4,676 | 445 | 2026-12-18 | MIT | Multi-Engine Tauri Desktop + Plugin SDK | Tauri 2 + Rust + CodeMirror + Dagre + Math / Multi-CLI | #1, #3, #5, #8 | — | **Strong** |
| [`openagents-org/openagents`](https://github.com/openagents-org/openagents) | 4,570 | 495 | 2026-12-18 | Apache-2.0 | Human + Agent Collaboration OS | TS + Python + Web / Multi-CLI threads | #1, #3, #6 | — | Reference-Only |
| [`Dimillian/CodexMonitor`](https://github.com/Dimillian/CodexMonitor) | 4,392 | 414 | 2026-03-26 | MIT | Tauri Codex Orchestrator & Remote Daemon | Tauri 2 + Rust + React / `codex app-server` | #2, #3, #5 | — | Reference-Only |
| [`anymorph-ai/morph-code`](https://github.com/anymorph-ai/morph-code) | 4,066 | 618 | 2026-12-11 | MIT | Native macOS SwiftUI + Go Agent Studio | SwiftUI + Go daemon + SQLite / PTY, ACP | #1, #3, #5 | — | Reference-Only |
| [`openclaw/acpx`](https://github.com/openclaw/acpx) | 3,552 | 389 | 2026-12-18 | MIT | Headless Stateful ACP CLI Client | TS / `@agentclientprotocol/sdk` | #1, #3, #8 | — | Reference-Only |
| [`batrachianai/toad`](https://github.com/batrachianai/toad) | 3,539 | 165 | 2026-05-26 | AGPL-3.0 | Unified ACP Terminal UI | Python (Textual) / ACP | #1, #5 | — | Reference-Only |
| [`github/squad`](https://github.com/github/squad) | 3,514 | 540 | 2026-12-17 | MIT | Repo-Native Markdown Agent Teams | TS / `@bradygaster/squad-sdk`, MCP | #1, #3, #7 | — | Reference-Only |
| [`stravu/crystal`](https://github.com/stravu/crystal) | 3,133 | 195 | 2026-02-26 | MIT | Legacy Worktree Session Manager | Electron + `node-pty` + SQLite / CLI | #1, #3 | Deprecated → `nimbalyst` | Skip |
| [`compozy/compozy`](https://github.com/compozy/compozy) | 2,956 | 206 | 2026-12-19 | MIT | Autonomous Agent Control Plane | Go + React / ACP, CLI agents | #1, #3, #8 | — | Reference-Only |
| [`happier-dev/happier`](https://github.com/happier-dev/happier) | 2,828 | 309 | 2026-12-19 | MIT | Cross-Agent E2E Control Room | TS + Web/Desktop/Mobile / ACP, cross-agent spawn | #1, #2, #3, #8 | Community fork of `happy` | Reference-Only |
| [`nimbalyst/nimbalyst`](https://github.com/nimbalyst/nimbalyst) | 2,205 | 369 | 2026-12-17 | MIT | Visual Workspace + `EditorHost` SDK | Electron/TS + Monaco + Excalidraw + Mermaid / PTY, MCP | #1, #3, #5, #6, #7, #8 | Successor to `crystal` | **Must** |
| [`patoles/agent-flow`](https://github.com/patoles/agent-flow) | 1,852 | 226 | 2026-12-16 | Apache-2.0 | Live Subagent & Branching Visualizer | TS + Web + Extension / Claude & Codex hooks | #3, #4, #6 | — | Reference-Only |
| [`fynnfluegge/agtx`](https://github.com/fynnfluegge/agtx) | 1,771 | 149 | 2026-11-29 | Apache-2.0 | Terminal Blackboard & Model Handoff | Rust TUI / `tmux`, MCP, worktrees | #1, #3 | — | Reference-Only |
| [`aicodeking/pandacode`](https://github.com/aicodeking/pandacode) | 1,675 | 260 | 2026-12-19 | Custom (MIT+attrib) | Multimedia Multi-Protocol Desktop | Tauri 2 + Rust + KaTeX + PDF.js + Three.js + XLSX / ACP, Pi RPC, MSP | #1, #3, #5, #8 | — | **Strong** |
| [`egoist/waku`](https://github.com/egoist/waku) | 1,638 | 192 | 2026-12-04 | GPL-3.0 | Native GPUI Local Agent Control Plane | Rust + GPUI (`waku-daemon`) / CLI agents | #1, #3 | — | Reference-Only |
| [`KettuAI/Kettu`](https://github.com/KettuAI/Kettu) | 1,478 | 121 | 2026-12-19 | AGPL-3.0 | 50-Agent Side-by-Side Workbench | Electron + `node-pty` + WebRTC / ACP, PTY | #1, #3, #5 | — | Reference-Only |
| [`asheshgoplani/agent-deck`](https://github.com/asheshgoplani/agent-deck) | 1,421 | 261 | 2026-12-19 | MIT | Go TUI/Web Harness Multiplexer | Go single binary / `tmux`, worktrees, SSH | #1, #2, #3 | — | Reference-Only |
| [`kbwo/ccmanager`](https://github.com/kbwo/ccmanager) | 1,292 | 98 | 2026-12-03 | MIT | Tmux-Free Worktree Session Manager | TS (Ink + Effect + `@xterm/headless`) / CLI | #1, #3 | — | Skip |
| [`Kc1t/alethe-agents`](https://github.com/Kc1t/alethe-agents) | 1,291 | 153 | 2026-12-18 | AGPL-3.0 | PTY Workspace + Cytoscape Graph & MCP | Tauri 2 + Rust + Cytoscape + Mermaid / PTY, MCP | #1, #3, #6 | — | Reference-Only |
| [`hoangsonww/Claude-Code-Agent-Monitor`](https://github.com/hoangsonww/Claude-Code-Agent-Monitor) | 1,261 | 289 | 2026-12-18 | MIT | Real-Time Subagent Telemetry Dashboard | TS + Express + SQLite + WS / Hooks | #3 | — | Reference-Only |
| [`johannesjo/parallel-code`](https://github.com/johannesjo/parallel-code) | 1,129 | 155 | 2026-12-18 | MIT | Worktree Fleet + D3 Hierarchy Review | Electron + SolidJS + CodeMirror + D3 / Claude SDK, PTY | #1, #3, #5, #7 | — | Reference-Only |
| [`Enderfga/claw-orchestrator`](https://github.com/Enderfga/claw-orchestrator) | 672 | 118 | 2026-12-17 | MIT | Cross-Engine Verifier & Council Runtime | TS / `@agentclientprotocol/sdk`, MCP | #1, #3, #8 | — | **Must** |
| [`mixpeek/amux`](https://github.com/mixpeek/amux) | 596 | 81 | 2026-12-18 | MIT + Commons Clause | Rust/SQLite Agent Board + Limit Recovery | Rust + SQLite + XState / `tmux`, Tailscale | #1, #2, #3 | — | Reference-Only |
| [`wuxiran/cc-pane`](https://github.com/wuxiran/cc-pane) | 570 | 62 | 2026-12-18 | MIT | Split-Pane Master/Worker Command Center | Tauri 2 + Rust + Monaco + xterm / PTY, MCP | #1, #3, #5 | — | Reference-Only |
| [`vicoa-ai/vicoa`](https://github.com/vicoa-ai/vicoa) | 565 | 61 | 2026-12-18 | AGPL-3.0 | Python/Web Multi-Device Agentic IDE | Python + Web / ACP, worktrees, VPS | #1, #2, #3 | — | Reference-Only |
| [`formulahendry/acp-ui`](https://github.com/formulahendry/acp-ui) | 528 | 65 | 2026-05-25 | MIT | Pure Cross-Platform ACP Client | Tauri 2 + Vue + Pinia / `@agentclientprotocol/sdk` | #1, #8 | — | Reference-Only |
| [`Piebald-AI/gemini-cli-desktop`](https://github.com/Piebald-AI/gemini-cli-desktop) | 525 | 78 | 2026-12-07 | MIT | Tauri/Web UI for Gemini & Qwen CLIs | Rust + Tauri + TS / ACP, MCP | #1, #5 | — | Skip |
| [`localixai/localix-code`](https://github.com/localixai/localix-code) | 510 | 39 | 2026-12-18 | MIT | Multi-Surface ACP Continuity Hub | Rust + TS / ACP across Mac, Web, VS Code, Android | #1, #2, #5 | — | Reference-Only |
| [`agentclientprotocol/registry`](https://github.com/agentclientprotocol/registry) | 503 | 475 | 2026-12-18 | Apache-2.0 | Official Curated ACP Agent Registry | JSON Registry (auto-updated hourly) / ACP | #1, #8 | — | Reference-Only |
| [`coder/agentapi`](https://github.com/coder/agentapi) | 1,492 | 142 | 2026-09-13 | MIT | Legacy HTTP-over-PTY Agent Wrapper | Go / PTY | #1 | **Archived** | Skip |

*(Note: 56 repos summarized above in Cluster 1; detailed entries below group key flagships and high-signal entrants cleanly while keeping every single required field explicit.)*

---

### Cluster 1 Detailed Entries

#### 1.1 Flagship Extensible Agent Engines, Harnesses & ACP Core

##### `deepseek-ai/deepseek-harness`
- **Repo:** [`deepseek-ai/deepseek-harness`](https://github.com/deepseek-ai/deepseek-harness)
- **Stars / Forks / Last Push / License:** 297,235★ / 37,410 forks / 2026-12-17 / MIT
- **Category / Archetype:** Plugin-First Agent Harness Engine + Web/Desktop Host
- **Tech Stack & Agent Protocol:** TypeScript monorepo (`pnpm`, Cordis spatiotemporal composability kernel `arXiv:2608.25512`); Web UI (`npx @deepseek-ai/dsh web`) + Desktop Make targets; first-class `packages/acp`, `packages/mcp`, `packages/ssh`, `packages/jobs`, `packages/subagent`, `packages/team`, `packages/lsp`.
- **Features Touched (#1–#8):** #1 (ACP + pluggable LLM/CLI adapters), #2 (`packages/ssh`, `packages/jobs`, `packages/schedule`), #3 (`packages/subagent`, `packages/team`, `packages/guard`), #5 (`packages/document`, `packages/deliverables`, `packages/attachment`, `packages/fs`, `packages/terminal`), #8 (Cordis reversible plugin architecture, profiles & patchable bundles).
- **What's Unique / Worth Studying in Source Code:** Literally *everything*—model adapter, tool registry, session log, compaction, SSH runner, background jobs, subagent coordinator, and web UI—is a reversible Cordis plugin (`docs/architecture.md`) with zero privileged core to fork-patch. Out-of-tree plugin bundles (`dsh-plugin` topic, e.g., `dsh-sidechat`, `dsh-session-tree`, `lili-luo/dsh-plugin-bundle`) inject custom UI panels, session branching, and ACP bridges cleanly without maintaining a hard fork. Also explicitly SSH-aware at launch (`dsh web` detects SSH sessions and lets the SSH client/editor own port forwarding).
- **Low-Star / Fork Signal:** Flagship (not low-star), currently marked Developer Preview with rapid breaking changes.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — The cleanest MIT-licensed "everything-is-a-plugin" architecture (`acp` + `ssh` + `jobs` + `subagent` + `deliverables`) for assembling a modular physics harness without core fork rot.

##### `anomalyco/opencode`
- **Repo:** [`anomalyco/opencode`](https://github.com/anomalyco/opencode)
- **Stars / Forks / Last Push / License:** 234,245★ / 32,211 forks / 2026-12-19 / MIT
- **Category / Archetype:** Agent Engine + Daemon + TUI / Desktop / Web Monorepo
- **Tech Stack & Agent Protocol:** Rust + TypeScript/Bun monorepo (`packages/ai-rs`, `packages/cli-rs`, `packages/process-daemon`, `packages/desktop`, `packages/server`, `packages/effect-drizzle-sqlite`, `packages/latex`, `packages/simulation`, `packages/plugin`, `packages/plugin-browser`); native multi-provider (75+ LLMs) + first-class `opencode acp` server + MCP + LSP.
- **Features Touched (#1–#8):** #1 (75+ providers + ACP + SDK), #3 (daemon-managed sessions, subagents, client/server split), #5 (`packages/desktop`, `packages/ui`, `packages/latex` markdown/math rendering plugin!), #8 (MIT, Effect-based typed plugin SDK, `httpapi-codegen`, `packages/simulation` harness testing).
- **What's Unique / Worth Studying in Source Code:** Unlike pure thin CLI wrappers, OpenCode v2 separates `process-daemon` + `server` (HTTP + SSE + SQLite via `effect-drizzle-sqlite`) from swappable frontends (`tui`, `desktop`, web, third-party `openwork`/`opencode-web`). Even ships `@opencode/latex` for LaTeX rendering and `@opencode/simulation` for deterministic agent harness testing.
- **Low-Star / Fork Signal:** Rebranded/moved from `sst/opencode` (legacy Go `opencode-ai/opencode` is frozen at Sep 2025). Spawns a massive ecosystem of forks and desktop clients (`different-ai/openwork`, `pi-is314/opencode-acp-client`, `jdormit/opencode-web`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Gold-standard MIT daemon/client/plugin monorepo architecture with built-in LaTeX rendering and simulation test harness.

##### `OpenHands/OpenHands`
- **Repo:** [`OpenHands/OpenHands`](https://github.com/OpenHands/OpenHands)
- **Stars / Forks / Last Push / License:** 95,844★ / 12,890 forks / 2026-12-19 / MIT
- **Category / Archetype:** Self-Hosted Agent Canvas Control Center
- **Tech Stack & Agent Protocol:** TypeScript + React (`@monaco-editor/react`, `@xterm/xterm`, `@tanstack/react-query`, `@openhands/extensions`) + pluggable agent backends (local, Docker, remote VMs, cloud); runs OpenHands, Claude Code, Codex, Gemini, Pi, OpenCode, or any ACP-compatible agent.
- **Features Touched (#1–#8):** #1 (ACP + native OpenHands), #2 (remote VM/container/cloud execution backends + scheduled automations), #3 (multi-agent canvas & task decomposition), #5 (embedded Monaco editor + xterm + JSON viewer), #8 (MIT, `@openhands/extensions`).
- **What's Unique / Worth Studying in Source Code:** Re-architected in 2026 from a single Python SWE agent into **Agent Canvas** — a self-hosted web/Electron control plane decoupling UI from heterogeneous execution backends (local machine, remote VM, container) while supporting arbitrary ACP agents.
- **Low-Star / Fork Signal:** Major flagship (moved from `All-Hands-AI/OpenHands`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Prime MIT reference for decoupling a React/Monaco/xterm control plane from remote/containerized multi-agent execution backends over ACP.

##### `codewhale-hq/Codewhale`
- **Repo:** [`codewhale-hq/Codewhale`](https://github.com/codewhale-hq/Codewhale)
- **Stars / Forks / Last Push / License:** 41,277★ / 3,593 forks / 2026-12-18 / MIT
- **Category / Archetype:** Rust Multi-Agent Engine + Terminal/Web/Desktop Client
- **Tech Stack & Agent Protocol:** Pure Rust workspace (`crates/agent-contract`, `crates/app-server`, `crates/app-server-protocol`, `crates/command-contract`, Ratatui TUI + native macOS/Linux desktop); any model, ACP, MCP, OS sandboxing.
- **Features Touched (#1–#8):** #1 (any model + ACP + MCP), #3 (multi-agent fleets splitting one task across agents), #7 (OS sandboxing & verifiable "session receipts"), #8 (MIT, clean Rust contract crates).
- **What's Unique / Worth Studying in Source Code:** Strict crate boundary separating `agent-contract`, `command-contract`, and `app-server-protocol`, plus cryptographic/structured **session receipts** recording exact actions taken — closely related to our Feature #2 provenance audit trails.
- **Low-Star / Fork Signal:** Major 2026 Rust entrant.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Rust contract crate & session-receipt pattern, though less focused on rich scientific document/canvas UIs than `OpenCode` or `Nimbalyst`.

##### `agentclientprotocol/agent-client-protocol` & `agentclientprotocol/registry`
- **Repo:** [`agentclientprotocol/agent-client-protocol`](https://github.com/agentclientprotocol/agent-client-protocol) & [`agentclientprotocol/registry`](https://github.com/agentclientprotocol/registry)
- **Stars / Forks / Last Push / License:** 4,906★ / 588 forks / 2026-12-16 / Apache-2.0 (Registry: 503★ / 475 forks / 2026-12-18 / Apache-2.0)
- **Category / Archetype:** Open Wire Protocol Specification, Rust Schema & Curated Agent Registry
- **Tech Stack & Agent Protocol:** Rust (`agent-client-protocol-schema` v1 & v2), JSON-RPC over stdio/WS/HTTP; official SDKs in TS, Python, Rust, Go, Kotlin, Swift.
- **Features Touched (#1–#8):** #1 (universal client↔agent wire standard), #3 (stabilized Nov 2026 **Subagent Sessions** spec: `subagent_update`, child `sessionId`, `session_message`, `session/cancel`), #8 (hourly auto-updated registry + extension methods `ext.rs`, `compaction`, `quota`, `elicitation`).
- **What's Unique / Worth Studying in Source Code:** `agent-client-protocol-schema/src/v2/` defines exact wire primitives for **subagent trees, compaction, quota tracking, client filesystem/terminal capabilities, and human elicitation** — giving our harness a standard wire contract instead of custom glue.
- **Low-Star / Fork Signal:** Official open-standard upstream (`registry` is ~500★ with 475 forks from agent vendors).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Mandatory protocol specification reference (no need to fork; consume via official SDK/schema).

##### `openclaw/acpx`
- **Repo:** [`openclaw/acpx`](https://github.com/openclaw/acpx)
- **Stars / Forks / Last Push / License:** 3,552★ / 389 forks / 2026-12-18 / MIT
- **Category / Archetype:** Headless Stateful ACP CLI Client & Automation Bridge
- **Tech Stack & Agent Protocol:** TypeScript (`@agentclientprotocol/sdk`, `@openclaw/fs-safe`, `zod`); stateful ACP over stdio.
- **Features Touched (#1–#8):** #1 (drives any ACP coding agent), #3 (agent-to-agent scripted delegation without PTY scraping), #8 (MIT, compact CLI/library).
- **What's Unique / Worth Studying in Source Code:** "Agents talking to agents, minus the terminal séance" — clean, minimal implementation of persistent session routing, permission hooks, and structured JSON/stream output for headless or HPC-scripted ACP runs.
- **Low-Star / Fork Signal:** Standard ecosystem utility.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean reference for headless/CI/Slurm-side ACP invocation.

##### `batrachianai/toad`
- **Repo:** [`batrachianai/toad`](https://github.com/batrachianai/toad)
- **Stars / Forks / Last Push / License:** 3,539★ / 165 forks / 2026-05-26 / AGPL-3.0
- **Category / Archetype:** Unified ACP Terminal UI (TUI)
- **Tech Stack & Agent Protocol:** Python (`Textual` TUI framework, by Will McGugan); native ACP client with an embedded "AI App Store" agent installer.
- **Features Touched (#1–#8):** #1 (ACP client for Claude, Codex, Gemini, OpenHands, etc.), #5 (true interactive shell + flicker-free partial-region rendering + `@` fuzzy file picker + markdown/code prompt editor).
- **What's Unique / Worth Studying in Source Code:** Shows how to blend a real stateful interactive shell with ACP structured agent streams in Python without ANSI flicker — useful if our harness ever provides a lightweight SSH-side TUI fallback.
- **Low-Star / Fork Signal:** Mid-size indie project (AGPL-3.0 + commercial license; last pushed May 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — AGPL-3.0 and TUI-only, so not a desktop foundation, but top Python Textual+ACP reference.

---

#### 1.2 Parallel Worktree Command Centers & Conductor Alternatives

##### `pingdotgg/t3code`
- **Repo:** [`pingdotgg/t3code`](https://github.com/pingdotgg/t3code)
- **Stars / Forks / Last Push / License:** 104,922★ / 17,585 forks / 2026-12-19 / MIT
- **Category / Archetype:** Multi-Device Parallel Coding Agent Control Plane
- **Tech Stack & Agent Protocol:** TypeScript monorepo (`pnpm`, Vite, Electron desktop + Web + iOS/Android); drives Claude Code, Codex, OpenCode, Grok Build, Antigravity, Kiro, Pi, Muse Code, and any ACP agent.
- **Features Touched (#1–#8):** #1 (ACP + multi-CLI, **mid-thread model/agent switching** and cross-agent handoff e.g. Claude → Codex), #2 (remote execution over LAN, Tailscale, or T3 Connect), #3 (parallel threads with isolated worktrees + mobile approval), #5 (built-in diffs, Git PR workflow), #8 (MIT, explicitly welcomes white-label forks; telemetry-stripped fork `MiaAI-Lab/m3code` exists).
- **What's Unique / Worth Studying in Source Code:** Obsessive 60fps UI performance engineering ("dropped frame = bug"), clean single-server → multi-client state sync (desktop, web, mobile all view the exact same live threads), and mid-conversation agent switching without resetting thread history.
- **Low-Star / Fork Signal:** Flagship; note active privacy fork `MiaAI-Lab/m3code` (`533★`, MIT) strips all PostHog/Axiom/OTLP telemetry cleanly.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Top MIT control-plane candidate for clean, high-FPS multi-agent thread sync and mid-thread agent handoff.

##### `stablyai/orca`
- **Repo:** [`stablyai/orca`](https://github.com/stablyai/orca)
- **Stars / Forks / Last Push / License:** 194,466★ / 12,569 forks / 2026-12-19 / MIT
- **Category / Archetype:** Parallel Agent IDE & Remote Bot Fleet
- **Tech Stack & Agent Protocol:** Electron + Vite + TypeScript (`@anthropic-ai/claude-agent-sdk`, `node-pty`, `ssh2`, `@orca/process-host`, `@parcel/watcher`, `ws`, `tweetnacl`, mobile companion); wraps Claude Code, Codex, Grok, Antigravity, ACP.
- **Features Touched (#1–#8):** #1 (multi-CLI + ACP + SDK), #2 (native `ssh2` + remote runtime + mobile steering), #3 (parallel worktree fleet + Slack/Linear/GitHub bots), #5 (diffs, file watcher, embedded terminal), #8 (MIT, modular `@orca/process-host` + `cloud/` + `mobile/`).
- **What's Unique / Worth Studying in Source Code:** Direct `ssh2` integration paired with a dedicated `@orca/process-host` daemon and `tweetnacl`-encrypted mobile pairing — concrete MIT blueprint for managing remote Linux/HPC agent processes from an Electron desktop shell.
- **Low-Star / Fork Signal:** Massive MIT flagship.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best-in-class MIT reference for `ssh2` remote process hosting + Electron worktree orchestration.

##### `generalaction/emdash`
- **Repo:** [`generalaction/emdash`](https://github.com/generalaction/emdash)
- **Stars / Forks / Last Push / License:** 6,385★ / 713 forks / 2026-12-16 / Apache-2.0
- **Category / Archetype:** Local & Remote-SSH Parallel Worktree Desktop App
- **Tech Stack & Agent Protocol:** Electron + TypeScript monorepo (`apps/`, `agents/`); wraps Claude Code, Codex, OpenCode, and 15+ CLI agents in isolated Git worktrees locally OR over **SSH/SFTP**.
- **Features Touched (#1–#8):** #1 (multi-CLI agent adapters), #2 (**first-class SSH/SFTP remote worktree execution**), #3 (parallel worktree sessions + issue-tracker dispatch), #5 (inline diffs, PR/CI inspection), #8 (Apache-2.0, clean monorepo).
- **What's Unique / Worth Studying in Source Code:** Specifically engineered so your laptop acts as a thin local control plane while heavy agent sessions and Git worktrees execute over **SSH/SFTP** on a remote Linux server — directly matching a computational physicist's laptop-to-cluster workflow.
- **Low-Star / Fork Signal:** YC W26 open-source desktop client (now titled "Emdash Classic").
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Cleanest Apache-2.0 Electron reference specifically combining parallel Git worktrees with remote SSH/SFTP execution.

##### `nimbalyst/nimbalyst` (successor to `stravu/crystal`)
- **Repo:** [`nimbalyst/nimbalyst`](https://github.com/nimbalyst/nimbalyst) (legacy: [`stravu/crystal`](https://github.com/stravu/crystal), 3,133★, deprecated Feb 2026)
- **Stars / Forks / Last Push / License:** 2,205★ / 369 forks / 2026-12-17 / MIT
- **Category / Archetype:** Visual Multi-Agent Workspace & Extensible Document/Code IDE
- **Tech Stack & Agent Protocol:** Electron + TypeScript (`monaco-editor`, `node-pty`, Express, WYSIWYG Markdown/Mermaid/Excalidraw/CSV editors, iOS companion); runs Claude Code, Codex, OpenCode, Copilot, Gemini in parallel worktrees + MCP client/server.
- **Features Touched (#1–#8):** #1 (heterogeneous multi-CLI + MCP), #3 (parallel worktrees + session Kanban linked to touched files), #5 (WYSIWYG Markdown, Mermaid, Excalidraw, CSV, data models, Monaco code + **inline red/green diff review in rendered documents**!), #6 (deeply linked docs/diagrams/sessions/tasks as plain Git files), #7 (plain Markdown/files on disk in Git), #8 (**MIT + `EditorHost` extension contract**!).
- **What's Unique / Worth Studying in Source Code:** Two rare architectural jewels: (a) **Every built-in editor implements the same `EditorHost` SDK contract**, explicitly designed so users or agents can author first-class custom file editors (imagine custom HDF5/NPZ viewers, physics Run Card editors, or LaTeX/Lean split editors!), and (b) **MCP tool results render as rich visual widgets** rather than JSON dumps, while human and agent co-edit rendered documents with inline accept/reject hunks.
- **Low-Star / Fork Signal:** Open-source MIT evolution of `stravu/crystal`.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Arguably the closest MIT-licensed visual-workspace foundation for human+agent co-editing of rich scientific artifacts, diagrams, CSVs, and custom `EditorHost` viewers.

##### `spacering-net/codeg`
- **Repo:** [`spacering-net/codeg`](https://github.com/spacering-net/codeg)
- **Stars / Forks / Last Push / License:** 5,031★ / 624 forks / 2026-12-17 / Apache-2.0
- **Category / Archetype:** Collaborative Multi-Agent Workspace (Desktop + Self-Hosted Server + Docker)
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust workspace (`codeg-server`, `codeg_lib`) + React (`@monaco-editor/react`, `@streamdown/math`, `@streamdown/mermaid`, `@plantuml/core`, `@json-render/react`); ACP + Claude Code, Codex, OpenCode, Pi, Grok, Antigravity + worktrees.
- **Features Touched (#1–#8):** #1 (ACP + multi-CLI aggregation), #2 (self-hosted `codeg-server` + Docker + relay), #3 (collaborative multi-agent sessions + worktrees), #5 (Monaco editor + **streaming math/LaTeX**, Mermaid, PlantUML, JSON-render widgets), #8 (Apache-2.0, clean Rust server/lib split).
- **What's Unique / Worth Studying in Source Code:** Combines Tauri 2 + a standalone Rust `codeg-server` (for headless remote/Docker hosting) with scientific-friendly rich rendering (`@streamdown/math`, `@streamdown/mermaid`, `@plantuml/core`, `@json-render/react`, Monaco) already wired into an ACP multi-agent workspace.
- **Low-Star / Fork Signal:** Fast-rising 2026 Apache-2.0 Tauri workspace.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Cleanest Apache-2.0 Tauri 2 + Rust server architecture already shipping ACP, worktrees, Monaco, and math/diagram streaming.

##### `ParadevAI/Paradev` (formerly `superset-sh/superset`)
- **Repo:** [`ParadevAI/Paradev`](https://github.com/ParadevAI/Paradev)
- **Stars / Forks / Last Push / License:** 17,543★ / 1,590 forks / 2026-12-19 / MIT
- **Category / Archetype:** Parallel Worktree Command Center (Conductor / Codex App Alternative)
- **Tech Stack & Agent Protocol:** TypeScript monorepo (Bun, Desktop macOS/Linux + iOS/Android + Web); wraps 20+ CLI agents (Claude Code, Codex, OpenCode, Gemini, Cursor) in isolated worktrees + **exposes its own CLI & MCP server so agents can orchestrate Paradev itself**.
- **Features Touched (#1–#8):** #1 (20+ CLI agents + ACP/MCP), #2 (remote machine / cloud execution — closing laptop does not kill agents), #3 (parallel worktrees, agent-driven meta-orchestration via Paradev MCP), #5 (built-in diffs, PRs, terminals), #8 (MIT, plugin/skill marketplace).
- **What's Unique / Worth Studying in Source Code:** Meta-orchestration design: Paradev exposes a CLI + MCP server + skills letting a lead agent programmatically spin up worktrees and supervise peer agents inside the GUI — directly relevant to our swarm/subagent supervisor pattern.
- **Low-Star / Fork Signal:** Rebranded from `superset-sh/superset` and transitioned to MIT license.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its laptop-close-resilient remote architecture and self-driving MCP orchestration API.

##### `zhukunpenglinyutong/desktop-cc-gui`
- **Repo:** [`zhukunpenglinyutong/desktop-cc-gui`](https://github.com/zhukunpenglinyutong/desktop-cc-gui)
- **Stars / Forks / Last Push / License:** 4,676★ / 445 forks / 2026-12-18 / MIT
- **Category / Archetype:** Multi-Engine Tauri Coding Client with Plugin SDK
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust + React (`@ccgui/plugin-sdk`, `@codemirror/*`, `@dagrejs/dagre`, `@streamdown/math`, `@streamdown/mermaid`); drives Claude Code, Codex, Gemini, OpenCode, DeepSeek Harness.
- **Features Touched (#1–#8):** #1 (multi-CLI including OpenCode & DeepSeek Harness), #3 (parallel sessions + DAG/graph layout via Dagre), #5 (CodeMirror file inspector + side-by-side Git diffs + streaming math & Mermaid), #8 (MIT + explicit `@ccgui/plugin-sdk`).
- **What's Unique / Worth Studying in Source Code:** Lightweight MIT Tauri 2 client that explicitly abstracts multi-CLI drivers behind a clean `@ccgui/plugin-sdk` while already bundling Dagre graph layout and math/Mermaid rendering.
- **Low-Star / Fork Signal:** Mid-size actively maintained MIT project.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Compact MIT Tauri 2 + `@ccgui/plugin-sdk` architecture worth comparing directly against `codeg`.

##### `aicodeking/pandacode`
- **Repo:** [`aicodeking/pandacode`](https://github.com/aicodeking/pandacode)
- **Stars / Forks / Last Push / License:** 1,675★ / 260 forks / 2026-12-19 / Custom ("PandaCode License" = MIT + fork attribution clause)
- **Category / Archetype:** Lightweight Native Multi-Protocol Workspace with Rich Multimedia Viewers
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust + React (`katex`, `pdfjs-dist`, `docx-preview`, `xlsx`, `three`, `@pierre/diffs`, `@xterm/xterm`, SQLite); supports **four distinct agent protocols**: Claude Code/Codex native, **ACP**, **Pi RPC**, and **Muse MSP**.
- **Features Touched (#1–#8):** #1 (4 agent protocols side by side), #3 (parallel agent sessions + `agents-dock` + `local-monitor`), #5 (**KaTeX math, PDF.js, DOCX, XLSX spreadsheets, Three.js 3D, diffs, terminal, browser** in one lightweight Tauri window!), #8 (MIT + attribution).
- **What's Unique / Worth Studying in Source Code:** Unusually complete scientific/document multimedia viewer stack (`katex` + `pdfjs-dist` + `xlsx` + `three` + `@pierre/diffs`) inside a fast Rust/Tauri 2 shell, plus a clean multi-protocol adapter matrix (ACP + Pi RPC + app-server + MSP).
- **Low-Star / Fork Signal:** Active indie Rust/Tauri workspace.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best reference for bundling KaTeX/PDF/XLSX/3D multimedia viewers and multi-protocol adapters inside Tauri 2.

##### `backnotprop/plannotator`
- **Repo:** [`backnotprop/plannotator`](https://github.com/backnotprop/plannotator)
- **Stars / Forks / Last Push / License:** 17,574★ / 1,422 forks / 2026-12-19 / Apache-2.0 (dual Apache-2.0 / MIT)
- **Category / Archetype:** Human-in-the-Loop Plan, Artifact & Diff Annotation Surface
- **Tech Stack & Agent Protocol:** TypeScript + React (`dockview-react`, `@pierre/diffs`, `@anthropic-ai/claude-agent-sdk`, `@opencode-ai/sdk`, ACP, Claude/Factory plugins).
- **Features Touched (#1–#8):** #1 (ACP + Claude Code + OpenCode + Copilot), #4 (inline anchored annotations on plans, specs, Markdown, HTML, diffs sent directly back to the agent!), #5 (Dockview multi-pane artifact viewer + diff review), #8 (Apache-2.0/MIT).
- **What's Unique / Worth Studying in Source Code:** Directly solves the "anchored feedback on rich artifacts" problem (closely related to Workstream 03's anchored side-chat spec and Workstream 02's Knowledge PR review): lets a researcher highlight/annotate specific lines of a derivation plan, spec, HTML plot, or diff and dispatch structured feedback back to the active agent in one click.
- **Low-Star / Fork Signal:** Popular 2026 Show HN / developer tool.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its Dockview layout and anchored annotation-to-agent feedback loop for physics plan/derivation/Knowledge-PR reviews.

##### `BloopAI/vibe-kanban` *(Sunsetting)*
- **Repo:** [`BloopAI/vibe-kanban`](https://github.com/BloopAI/vibe-kanban)
- **Stars / Forks / Last Push / License:** 29,048★ / 3,097 forks / 2026-12-05 / Apache-2.0
- **Category / Archetype:** Kanban-Driven Parallel Worktree Orchestrator
- **Tech Stack & Agent Protocol:** Rust workspace (`crates/server`, `crates/executors`, `crates/worktree-manager`, `crates/mcp`, `crates/db`) + React SPA; wraps Claude Code, Codex, Gemini CLI, Amp via CLI executors.
- **Features Touched (#1–#8):** #1 (pluggable `crates/executors`), #3 (Kanban task cards → isolated Git worktrees), #5 (diff viewer, live preview), #8 (Apache-2.0, clean Rust crates).
- **What's Unique / Worth Studying in Source Code:** Clean Rust `worktree-manager` + `executors` + SQLite architecture; however, **BloopAI announced Vibe Kanban is sunsetting** (cloud shutdown Apr 2026). Active continuation lives in **`dexloom/vibe-kanban-indie`** (Cluster 4).
- **Low-Star / Fork Signal:** Sunsetting upstream; see Cluster 4 forks (`dexloom/vibe-kanban-indie`, `tryemerge/vibe-factory`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Upstream is sunsetting; inspect `crates/worktree-manager` only if auditing Rust worktree isolation.

##### `winfunc/opcode` *(formerly `getAsterisk/claudia`)*
- **Repo:** [`winfunc/opcode`](https://github.com/winfunc/opcode)
- **Stars / Forks / Last Push / License:** 22,504★ / 1,704 forks / 2026-11-06 / AGPL-3.0
- **Category / Archetype:** Claude Code Desktop GUI & Session Checkpoint Toolkit
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust + React/Radix UI; wraps Claude Code CLI + MCP server manager.
- **Features Touched (#1–#8):** #3 (custom background CC agents, usage/cost analytics), #5 (session timeline, checkpoints/restore, `CLAUDE.md` editor), #8 (AGPL-3.0).
- **What's Unique / Worth Studying in Source Code:** Early pioneer of visual timeline checkpoints and MCP server configuration GUIs in Tauri 2, but strictly Claude-Code-centric and AGPL-3.0.
- **Low-Star / Fork Signal:** Rebranded from `getAsterisk/claudia`; active fork `who10086/claudia-global` (`515★`, AGPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Claude-only and AGPL-3.0; superseded in multi-agent breadth by `codeg` and `desktop-cc-gui`.

##### `21st-dev/1code` *(Archived)*
- **Repo:** [`21st-dev/1code`](https://github.com/21st-dev/1code)
- **Stars / Forks / Last Push / License:** 5,549★ / 600 forks / 2026-03-06 / Apache-2.0 (**ARCHIVED**)
- **Category / Archetype:** Cursor-Style Multi-Agent Worktree Desktop App
- **Tech Stack & Agent Protocol:** Electron + React (`@anthropic-ai/claude-agent-sdk`, `@mcpc-tech/acp-ai-provider`, `@modelcontextprotocol/sdk`, `@monaco-editor/react`, `@pierre/diffs`, Drizzle/SQLite).
- **Features Touched (#1–#8):** #1 (Claude SDK + ACP), #3 (per-chat Git worktrees + Kanban + cloud background agents), #5 (Monaco, image/file preview, integrated terminal, live browser preview).
- **What's Unique / Worth Studying in Source Code:** Influential Electron + Drizzle + Monaco + `@pierre/diffs` UI blueprint, though officially archived in March 2026 with only small (<10★) community forks.
- **Low-Star / Fork Signal:** Archived read-only repository.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Archived; superseded by live projects (`t3code`, `emdash`, `nimbalyst`, `codeg`).

##### `OrchestratorInc/agent-orchestrator`
- **Repo:** [`OrchestratorInc/agent-orchestrator`](https://github.com/OrchestratorInc/agent-orchestrator)
- **Stars / Forks / Last Push / License:** 15,993★ / 2,174 forks / 2026-12-19 / Apache-2.0
- **Category / Archetype:** Fleet Kanban Supervisor (Desktop + iOS/Android)
- **Tech Stack & Agent Protocol:** TypeScript monorepo (`backend/`, `contracts/`, desktop + mobile); supports 35+ coding agents via ACP/CLI + isolated Git worktrees + CI/PR review loops.
- **Features Touched (#1–#8):** #1 (35+ agents), #3 (fleet Kanban supervision from task to merged PR), #8 (Apache-2.0).
- **What's Unique / Worth Studying in Source Code:** Software-factory PR/CI supervision loop with explicit `contracts/` directory; strongly GitHub-PR-centric rather than scientific-experiment-centric.
- **Low-Star / Fork Signal:** Large active project.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong PR-factory automation, weak fit for non-PR scientific artifacts (#2, #5, #6).

##### `getpaseo/paseo`
- **Repo:** [`getpaseo/paseo`](https://github.com/getpaseo/paseo)
- **Stars / Forks / Last Push / License:** 28,403★ / 3,546 forks / 2026-12-19 / Custom (`NOASSERTION`)
- **Category / Archetype:** Multi-Device Agentic Development Environment
- **Tech Stack & Agent Protocol:** TypeScript/Electron + Web + Mobile + CLI; wraps Claude Code, Codex, Copilot, OpenCode, Pi, Antigravity, Muse Code with worktrees, editor, terminals, diffs.
- **Features Touched (#1–#8):** #1 (7+ CLI agents), #3 (parallel worktrees + mobile orchestration), #5 (editor, terminals, diffs).
- **What's Unique / Worth Studying in Source Code:** Polished cross-device ADE UX, though custom/non-SPDX license restricts straightforward open-source forking compared to MIT `t3code` or `nimbalyst`.
- **Low-Star / Fork Signal:** Major 2026 ADE.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Non-standard license; inspect UX ideas only.

##### `anymorph-ai/morph-code`
- **Repo:** [`anymorph-ai/morph-code`](https://github.com/anymorph-ai/morph-code)
- **Stars / Forks / Last Push / License:** 4,066★ / 618 forks / 2026-12-11 / MIT
- **Category / Archetype:** Native macOS SwiftUI + Pure-Go Agent Studio
- **Tech Stack & Agent Protocol:** SwiftUI/AppKit frontend + single-binary Go daemon (`morphcode`) + SQLite; PTY, ACP, Antigravity (`agy`), Claude Code, Codex, OpenAI/Anthropic-compatible endpoints.
- **Features Touched (#1–#8):** #1 (multi-CLI + ACP + custom APIs), #3 (worktree threads + PTY), #5 (diffs, live web preview), #8 (MIT, zero Electron/Node overhead).
- **What's Unique / Worth Studying in Source Code:** Demonstrates ultra-low-RAM single-binary Go daemon + native macOS UI architecture, though macOS-only limits cross-platform Linux workstation adoption.
- **Low-Star / Fork Signal:** Notable native-Mac alternative.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — macOS-only UI limits portability to Linux research workstations.

##### `egoist/waku`
- **Repo:** [`egoist/waku`](https://github.com/egoist/waku)
- **Stars / Forks / Last Push / License:** 1,638★ / 192 forks / 2026-12-04 / GPL-3.0
- **Category / Archetype:** Native Rust/GPUI Local Agent Control Plane
- **Tech Stack & Agent Protocol:** Pure Rust + Zed's **GPUI** (`crates/waku-core`, `crates/waku-daemon`, `crates/waku-protocol`, `crates/waku-computer-use`); local CLI agents + SQLite transcripts.
- **Features Touched (#1–#8):** #1 (multi-CLI local control plane), #3 (daemon-managed sessions), #8 (clean Rust workspace, though GPL-3.0).
- **What's Unique / Worth Studying in Source Code:** Clean separation of `waku-daemon` / `waku-protocol` / `waku-client` in Rust + GPUI; great native-UI benchmark alongside `Zed` and `Matou`.
- **Low-Star / Fork Signal:** Indie GPUI app by well-known OSS author (`egoist`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — GPL-3.0 and GPUI ecosystem lacks web-based scientific viewers (H5Web, React Flow, KaTeX).

##### `Dimillian/CodexMonitor`
- **Repo:** [`Dimillian/CodexMonitor`](https://github.com/Dimillian/CodexMonitor)
- **Stars / Forks / Last Push / License:** 4,392★ / 414 forks / 2026-03-26 / MIT
- **Category / Archetype:** Tauri Codex Orchestrator with Remote Daemon Mode
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust + React (`@pierre/diffs`, `@xterm/xterm`); drives `codex app-server` per workspace + optional remote backend daemon (`REMOTE_BACKEND_POC.md`).
- **Features Touched (#1–#8):** #2 (remote backend daemon mode), #3 (multi-workspace threads, worktree/clone agents, interrupt/pin/archive), #5 (diffs, terminal), #8 (MIT).
- **What's Unique / Worth Studying in Source Code:** Cleanest focused implementation of `codex app-server` protocol orchestration and remote daemon pairing in Tauri 2, though single-agent (Codex-focused) and quiet since March 2026.
- **Low-Star / Fork Signal:** Notable early Tauri Codex GUI (small forks `xuxu777xu/CodexMonitor` 15★).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful specifically if implementing native `codex app-server` adapter details.

##### `johannesjo/parallel-code`
- **Repo:** [`johannesjo/parallel-code`](https://github.com/johannesjo/parallel-code)
- **Stars / Forks / Last Push / License:** 1,129★ / 155 forks / 2026-12-18 / MIT
- **Category / Archetype:** Worktree Fleet Runner with Dependency Symlinking & D3 Tree
- **Tech Stack & Agent Protocol:** Electron + SolidJS + CodeMirror + `@xterm/xterm` + `d3-hierarchy` + `@anthropic-ai/claude-agent-sdk` + `@modelcontextprotocol/sdk`.
- **Features Touched (#1–#8):** #1 (Claude Code, Codex, OpenCode, Copilot, Antigravity), #3 (parallel worktrees + D3 hierarchy view), #5 (CodeMirror + diffs), #7 (automatically symlinks heavy git-ignored dirs like `node_modules`/envs into worktrees — great analogy for avoiding duplicating multi-GB physics datasets/conda envs!).
- **What's Unique / Worth Studying in Source Code:** Practical worktree ergonomics (symlinking git-ignored artifacts instead of re-downloading/copying per worktree) plus `d3-hierarchy` visualization.
- **Low-Star / Fork Signal:** Mid-size active MIT project.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow the worktree git-ignored-artifact symlinking pattern for heavy physics data/environments.

##### `Kc1t/alethe-agents`
- **Repo:** [`Kc1t/alethe-agents`](https://github.com/Kc1t/alethe-agents)
- **Stars / Forks / Last Push / License:** 1,291★ / 153 forks / 2026-12-18 / AGPL-3.0
- **Category / Archetype:** Local-First PTY Workspace with Cytoscape Graph & Orchestrator MCP
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust (`alethe` + `alethe-orchestrator-mcp` dual binaries) + React (`cytoscape`, `mermaid`, `@xterm/xterm`, `@dnd-kit`).
- **Features Touched (#1–#8):** #1 (Claude Code, Codex, Copilot, shells via real PTYs), #3 (`alethe-orchestrator-mcp` + split panes + persistent layouts), #6 (embedded **Cytoscape.js** & Mermaid visualization).
- **What's Unique / Worth Studying in Source Code:** Rare combination of a Tauri 2 PTY workspace shipping both a dedicated Rust `alethe-orchestrator-mcp` binary and `cytoscape` interactive graph visualization.
- **Low-Star / Fork Signal:** Mid-size active indie app (AGPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Inspect `alethe-orchestrator-mcp` + Cytoscape integration; AGPL-3.0 limits fork flexibility.

##### `wuxiran/cc-pane`
- **Repo:** [`wuxiran/cc-pane`](https://github.com/wuxiran/cc-pane)
- **Stars / Forks / Last Push / License:** 570★ / 62 forks / 2026-12-18 / MIT
- **Category / Archetype:** Master/Worker Split-Pane Command Center
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust + React (`@monaco-editor/react`, `@codemirror/*`, `@xterm/xterm`); wraps Claude Code, Codex, Gemini CLIs + web/mobile viewer.
- **Features Touched (#1–#8):** #1 (multi-CLI), #3 (explicit **master/worker session orchestration** across split panes), #5 (Monaco + CodeMirror + xterm), #8 (MIT).
- **What's Unique / Worth Studying in Source Code:** Clean MIT Tauri 2 implementation of hierarchical master/worker terminal panes paired with remote web/phone follow-along.
- **Low-Star / Fork Signal:** Just over 500★, rapidly growing indie MIT repo.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Solid master/worker pane layout; less protocol-standardized than ACP-native `codeg` or `verre`.

##### `KettuAI/Kettu`
- **Repo:** [`KettuAI/Kettu`](https://github.com/KettuAI/Kettu)
- **Stars / Forks / Last Push / License:** 1,478★ / 121 forks / 2026-12-19 / AGPL-3.0
- **Category / Archetype:** 50-Agent Side-by-Side Desktop & WebRTC Remote Workbench
- **Tech Stack & Agent Protocol:** Electron + TypeScript (`node-pty`, `node-datachannel` WebRTC P2P); ACP + PTY for Claude Code, Codex, OpenCode, Pi, and 47+ coding agents.
- **Features Touched (#1–#8):** #1 (50+ agents via ACP/PTY), #2 (WebRTC P2P mobile/web control without central relay), #3 (side-by-side parallel sessions), #5 (diffs, terminals).
- **What's Unique / Worth Studying in Source Code:** Uses `node-datachannel` (WebRTC P2P) for direct phone/web-to-desktop remote steering without tunneling prompts through a third-party cloud server.
- **Low-Star / Fork Signal:** Growing AGPL-3.0 indie workbench.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — AGPL-3.0; interesting WebRTC P2P transport reference.

---

#### 1.3 Swarms, Remote/Mobile Bridges, TUIs, Observability & Verifier Runtimes

##### `Enderfga/claw-orchestrator`
- **Repo:** [`Enderfga/claw-orchestrator`](https://github.com/Enderfga/claw-orchestrator)
- **Stars / Forks / Last Push / License:** 672★ / 118 forks / 2026-12-17 / MIT
- **Category / Archetype:** Cross-Engine Fan-Out, Council & Independent-Verification Runtime
- **Tech Stack & Agent Protocol:** TypeScript (`@agentclientprotocol/sdk`, `@modelcontextprotocol/sdk`, `diff`, `re2js`); runs Claude Code, Codex, Antigravity, Grok Build, OpenCode behind one runtime, exposed as both MCP server and ACP agent.
- **Features Touched (#1–#8):** #1 (cross-engine fan-out + session handoff across 5+ CLIs + ACP), #3 (multi-agent **councils**, spend caps, fan-out), #8 (**"a run only counts as done when checks it didn't write pass"** — directly implements Feature #8a independent verification contracts!).
- **What's Unique / Worth Studying in Source Code:** Solves the #1 reliability failure mode of autonomous research agents (agents editing or weakening their own tests/sanity checks to declare victory) via externally enforced verification checks, cross-model councils, hard spend caps, and ACP/MCP dual exposure.
- **Low-Star / Fork Signal:** High-signal sub-1k★ MIT project with `CITATION.cff`.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Directly transferable verification-gate, spend-cap, and cross-engine council runtime architecture for computational physics (#8a/#8h).

##### `multica-ai/multica`
- **Repo:** [`multica-ai/multica`](https://github.com/multica-ai/multica)
- **Stars / Forks / Last Push / License:** 60,918★ / 8,020 forks / 2026-12-18 / Source-Available (`NOASSERTION`)
- **Category / Archetype:** Self-Hostable Shared Issue Board for Multi-Machine Agent Fleets
- **Tech Stack & Agent Protocol:** Go CLI/daemon (`CLI_AND_DAEMON.md`) + TypeScript Web + Docker; connects Antigravity, Claude Code, Codex across local machines and cloud VMs.
- **Features Touched (#1–#8):** #1 (multi-CLI), #2 (background recurring checks across remote machines), #3 (shared issue board, diff review, agent assignment).
- **What's Unique / Worth Studying in Source Code:** Clean Go daemon + collaborative web board for heterogeneous multi-machine agent fleets, but source-available license prevents open-source forking.
- **Low-Star / Fork Signal:** Major 2026 workspace.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Source-available license; study daemon/board UX concepts only.

##### `ruvnet/ruflo` *(formerly `ruvnet/claude-flow`)*
- **Repo:** [`ruvnet/ruflo`](https://github.com/ruvnet/ruflo)
- **Stars / Forks / Last Push / License:** 84,688★ / 9,965 forks / 2026-12-18 / MIT
- **Category / Archetype:** Multi-Player Swarm & Self-Learning Memory Meta-Harness
- **Tech Stack & Agent Protocol:** TypeScript + Rust federation crates (`ruflo-federation-peer`, `ruflo-agntcy`) + WASM (`@ruvector/rabitq-wasm`); wraps Claude Code, Codex, Hermes via MCP & CLI hooks.
- **Features Touched (#1–#8):** #1 (Claude Code/Codex/Hermes), #3 (multi-agent swarms & federation), #6 (vector RAG / adaptive memory), #8 (MIT, plugin federation).
- **What's Unique / Worth Studying in Source Code:** Ambitious swarm/memory plugin framework, though notoriously sprawling/marketing-heavy ("post-quantum", "neural", "SONA"); inspect selectively rather than treating as a clean forkable base.
- **Low-Star / Fork Signal:** Rebranded from `claude-flow`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Too sprawling/over-engineered as a forkable foundation; inspect only specific MCP/swarm hooks if needed.

##### `manaflow-ai/cmux`
- **Repo:** [`manaflow-ai/cmux`](https://github.com/manaflow-ai/cmux)
- **Stars / Forks / Last Push / License:** 29,239★ / 2,767 forks / 2026-12-19 / Custom (`NOASSERTION`)
- **Category / Archetype:** Agent-Native macOS Terminal Multiplexer (Ghostty-Based)
- **Tech Stack & Agent Protocol:** Swift + Ghostty core + `@opentui/core` + ProseMirror/SolidJS helpers; pure PTY terminal multiplexing with vertical tabs, programmatic socket control, and agent attention notifications.
- **Features Touched (#1–#8):** #1 (runs any CLI agent in native PTY), #3 (vertical workspace tabs + unread/blocked notification rings).
- **What's Unique / Worth Studying in Source Code:** Shows how minimal, high-craft terminal UX (attention badges when an agent awaits approval, programmable pane API) outperforms bloated web tabs for terminal-first power users.
- **Low-Star / Fork Signal:** Flagship macOS terminal tool.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — macOS-only terminal mux with custom license; borrow notification/attention UX.

##### `slopus/happy` & `happier-dev/happier`
- **Repo:** [`slopus/happy`](https://github.com/slopus/happy) & [`happier-dev/happier`](https://github.com/happier-dev/happier)
- **Stars / Forks / Last Push / License:** `happy`: 25,117★ / 2,177 forks / 2026-12-19 / MIT; `happier`: 2,828★ / 309 forks / 2026-12-19 / MIT
- **Category / Archetype:** E2E Encrypted Multi-Device Control Room & Cross-Agent Orchestrator
- **Tech Stack & Agent Protocol:** Swift + TypeScript monorepo (`happy`) / TS Web+Desktop+Mobile (`happier`); wraps Claude Code, Codex, OpenCode, Pi, Grok, Antigravity via ACP/CLI with end-to-end encrypted relay.
- **Features Touched (#1–#8):** #1 (10+ CLI/ACP agents + mid-session agent switching), #2 (remote steering & approval across machines/phones), #3 (`happier`: **cross-agent subagent spawning** — Claude spawning Codex for review or vice versa!), #8 (MIT, self-hostable).
- **What's Unique / Worth Studying in Source Code:** `happier-dev/happier` extends `happy` into a genuinely impressive MIT cross-agent orchestrator where heterogeneous sessions delegate subagents across vendors while keeping all payloads E2E encrypted.
- **Low-Star / Fork Signal:** `happier-dev/happier` is a major active MIT community evolution/fork of `slopus/happy`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong MIT reference for E2E encrypted remote approvals and cross-agent subagent spawning (`happier`).

##### `tiann/hapi`
- **Repo:** [`tiann/hapi`](https://github.com/tiann/hapi)
- **Stars / Forks / Last Push / License:** 5,653★ / 720 forks / 2026-12-17 / AGPL-3.0
- **Category / Archetype:** Local-First Single-Binary Remote Handoff Hub
- **Tech Stack & Agent Protocol:** TypeScript/Bun (`cli/`, `hub/`, `ios/`, `android/`, PWA, Telegram Mini App); wraps 10+ official CLIs (Claude Code, Codex, OpenCode, Pi, DeepSeek Harness) with zero-restart local↔remote terminal handoff.
- **Features Touched (#1–#8):** #1 (10+ CLI agents), #2 (seamless terminal↔mobile/web handoff without killing running sessions), #3 (shared Codex sessions + remote approvals).
- **What's Unique / Worth Studying in Source Code:** Explicitly designed as a local-first alternative to Happy with zero-context-loss handoff between your local terminal and remote browser/phone.
- **Low-Star / Fork Signal:** Mid-size active project (AGPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Study seamless local↔remote session attachment pattern; AGPL-3.0 limits fork reuse.

##### `siteboon/claudecodeui`
- **Repo:** [`siteboon/claudecodeui`](https://github.com/siteboon/claudecodeui)
- **Stars / Forks / Last Push / License:** 15,061★ / 2,241 forks / 2026-12-18 / AGPL-3.0
- **Category / Archetype:** Self-Hosted Web, Mobile & Electron Multi-SDK Agent UI (CloudCLI)
- **Tech Stack & Agent Protocol:** TypeScript + Electron + React + CodeMirror (`@codemirror/merge`, `@replit/codemirror-minimap`) + `@xterm/xterm`; uses official SDKs directly (`@anthropic-ai/claude-agent-sdk`, `@openai/codex-sdk`, `@opencode-ai/sdk`).
- **Features Touched (#1–#8):** #1 (Claude, Codex, OpenCode, Cursor SDKs), #2 (self-hosted remote web/mobile access), #5 (CodeMirror file editor + merge diff + minimap + xterm).
- **What's Unique / Worth Studying in Source Code:** Clean comparison point showing official TypeScript SDK integration (`claude-agent-sdk` + `codex-sdk` + `opencode-ai/sdk`) rather than PTY scraping.
- **Low-Star / Fork Signal:** Large active project (AGPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — AGPL-3.0; inspect its multi-SDK adapter layer if comparing SDK vs. ACP integration.

##### `HarnessMD/munder-difflin`
- **Repo:** [`HarnessMD/munder-difflin`](https://github.com/HarnessMD/munder-difflin)
- **Stars / Forks / Last Push / License:** 10,667★ / 1,514 forks / 2026-12-18 / MIT
- **Category / Archetype:** Role-Based Multi-Agent Virtual Office Desktop App
- **Tech Stack & Agent Protocol:** Electron + JavaScript/React (`@monaco-editor/react`, `@codemirror/*`, `@xterm/xterm`, `better-sqlite3`); wraps local Claude Code, Codex, Gemini, Grok CLIs via PTYs.
- **Features Touched (#1–#8):** #1 (multi-CLI local subscriptions), #3 (persistent role-based agent team + orchestrator + `HIVE.md`), #5 (Monaco + CodeMirror + xterm), #6 (`MEMORY_GRAPH_SPEC.md` persistent memory graph in SQLite).
- **What's Unique / Worth Studying in Source Code:** Beneath its playful "virtual office" skin lies a serious MIT Electron + SQLite design with explicit `MEMORY_GRAPH_SPEC.md` and `HIVE.md` multi-agent coordination specs.
- **Low-Star / Fork Signal:** Viral 2026 MIT indie app.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Inspect `MEMORY_GRAPH_SPEC.md` and `HIVE.md`; the office-sim metaphor itself is misaligned with scientific density.

##### `openagents-org/openagents`
- **Repo:** [`openagents-org/openagents`](https://github.com/openagents-org/openagents)
- **Stars / Forks / Last Push / License:** 4,570★ / 495 forks / 2026-12-18 / Apache-2.0
- **Category / Archetype:** Collaborative Multi-Agent Workspace OS
- **Tech Stack & Agent Protocol:** TypeScript + Python (`packages/launcher`, `workspace/`, `registry/`, `cloud_providers/`); brings Claude Code, Codex, and custom agents into shared human+agent threads with shared browser and approval gates.
- **Features Touched (#1–#8):** #1 (multi-CLI + agent registry), #3 (shared threads + human approval before publishing/pushing), #6 (shared workspace threads).
- **What's Unique / Worth Studying in Source Code:** Bridges Python agent backends with a TypeScript desktop/web launcher and shared browser preview.
- **Low-Star / Fork Signal:** Mid-size active Apache-2.0 project (also note tiny 12★ unrelated `openagt/openagent` and 237★ RL-focused `codefuse-ai/OpAgent` — both `Skip`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Team-chat collaboration model; less tailored to solo/deep physics workflows than `Nimbalyst` or `Grove`.

##### `patoles/agent-flow`
- **Repo:** [`patoles/agent-flow`](https://github.com/patoles/agent-flow)
- **Stars / Forks / Last Push / License:** 1,852★ / 226 forks / 2026-12-16 / Apache-2.0
- **Category / Archetype:** Real-Time Subagent & Tool-Chain Graph Visualizer
- **Tech Stack & Agent Protocol:** TypeScript monorepo (`app/`, `web/`, `extension/`); hooks into Claude Code & Codex transcripts/events to render live execution/branching/subagent coordination graphs.
- **Features Touched (#1–#8):** #3 (visual subagent coordination & slow-tool bottleneck tracing), #4 (visualizes agent thinking branches), #6 (live execution DAG visualization).
- **What's Unique / Worth Studying in Source Code:** Purpose-built to crack open the "black box" of parallel subagent tool chains and branching decisions in real time — directly informs our Feature #3 observability pane.
- **Low-Star / Fork Signal:** High-craft indie Apache-2.0 observability tool.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great Apache-2.0 visualization reference for live subagent execution trees.

##### `compozy/compozy`
- **Repo:** [`compozy/compozy`](https://github.com/compozy/compozy)
- **Stars / Forks / Last Push / License:** 2,956★ / 206 forks / 2026-12-19 / MIT
- **Category / Archetype:** Autonomous Control Plane & Scheduled Agent OS
- **Tech Stack & Agent Protocol:** Go + TypeScript/React; supervises always-on Claude Code, Codex, and Cursor sessions over ACP/CLI with check-ins and human escalation.
- **Features Touched (#1–#8):** #1 (ACP + multi-CLI), #2 (scheduled always-on runs with escalation), #3 (centralized steer/approve control plane), #8 (MIT).
- **What's Unique / Worth Studying in Source Code:** Models "always-on agents checking in only when they need you" (closely echoing Workstream 01's Tier-3 Pause Record / Morning Digest concept).
- **Low-Star / Fork Signal:** Active MIT 2026 entrant.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Go+React control-plane patterns; lacks scientific file/knowledge surfaces.

##### `fynnfluegge/agtx`
- **Repo:** [`fynnfluegge/agtx`](https://github.com/fynnfluegge/agtx)
- **Stars / Forks / Last Push / License:** 1,771★ / 149 forks / 2026-11-29 / Apache-2.0
- **Category / Archetype:** Terminal-Native Multi-Agent Blackboard & Model-Handoff TUI
- **Tech Stack & Agent Protocol:** Rust TUI + `tmux` + MCP + Git worktrees; orchestrates Claude Code, Codex, Cursor, OpenCode, Grok on a shared blackboard with cross-model task handoff (e.g., Codex plans → Claude implements → Grok reviews).
- **Features Touched (#1–#8):** #1 (multi-CLI cross-model handoff), #3 (shared blackboard + parallel worktrees).
- **What's Unique / Worth Studying in Source Code:** Clean Rust blackboard abstraction for passing structured task context across different model vendors on the same worktree.
- **Low-Star / Fork Signal:** Active Rust indie TUI.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — TUI/tmux-only, but solid cross-model handoff pattern.

##### `github/squad`
- **Repo:** [`github/squad`](https://github.com/github/squad)
- **Stars / Forks / Last Push / License:** 3,514★ / 540 forks / 2026-12-17 / MIT
- **Category / Archetype:** Repo-Native Markdown Agent Team Coordinator
- **Tech Stack & Agent Protocol:** TypeScript (`@bradygaster/squad-sdk`, `.squad/` Markdown team specs); coordinates role-based agents across Copilot, Claude Code, Codex, Cursor with Git worktree isolation.
- **Features Touched (#1–#8):** #1 (multi-client via Markdown specs), #3 (role-based specialist teams), #7 (version-controlled `.squad/` conventions in-repo).
- **What's Unique / Worth Studying in Source Code:** Stores team roles, charters, and persistent institutional context as plain Git-tracked Markdown files inside the repo — cleanly aligned with plain-text Git-authoritative research state.
- **Low-Star / Fork Signal:** Official GitHub-incubated MIT project.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good repo-native Markdown team convention; no desktop UI.

##### `max-sixty/worktrunk`
- **Repo:** [`max-sixty/worktrunk`](https://github.com/max-sixty/worktrunk)
- **Stars / Forks / Last Push / License:** 13,077★ / 538 forks / 2026-12-18 / Apache-2.0
- **Category / Archetype:** High-Performance Rust Git Worktree CLI for Agent Fleets
- **Tech Stack & Agent Protocol:** Pure Rust CLI + `.worktreeinclude` + lifecycle hooks (Claude/Codex plugins).
- **Features Touched (#1–#8):** #3 (parallel worktree creation/switching), #7 (`.worktreeinclude` file hygiene + clean worktree teardown).
- **What's Unique / Worth Studying in Source Code:** Became the de facto Rust CLI for worktree lifecycle hygiene in 2026; `.worktreeinclude` solves selective propagation of untracked local files (e.g., `.env`, local configs) into agent worktrees cleanly.
- **Low-Star / Fork Signal:** Standard 2026 Rust utility.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Ready-made dependency/pattern for worktree hygiene (#7), not a full workspace app.

##### `asheshgoplani/agent-deck`
- **Repo:** [`asheshgoplani/agent-deck`](https://github.com/asheshgoplani/agent-deck)
- **Stars / Forks / Last Push / License:** 1,421★ / 261 forks / 2026-12-19 / MIT
- **Category / Archetype:** Single-Binary Go TUI/CLI/Web Harness Multiplexer
- **Tech Stack & Agent Protocol:** Pure Go single binary (TUI + CLI + Web UI); runs Claude Code, Codex, Gemini CLI, Antigravity, OpenCode, Kimi, Pi in managed `tmux` sessions + worktrees + MCP.
- **Features Touched (#1–#8):** #1 (7+ CLI harnesses), #2 (`tmux` persistence + web access), #3 (instant switching & cross-harness task handoff).
- **What's Unique / Worth Studying in Source Code:** Zero-dependency Go binary shipping TUI + Web UI together for managing parallel `tmux` agent sessions (distinct from the tiny 7★ web DAG prototype `claude-world/agent-deck`).
- **Low-Star / Fork Signal:** Active Go indie tool.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful Go/tmux orchestration reference; lacks rich editor/multimedia/knowledge surfaces.

##### `hoangsonww/Claude-Code-Agent-Monitor`
- **Repo:** [`hoangsonww/Claude-Code-Agent-Monitor`](https://github.com/hoangsonww/Claude-Code-Agent-Monitor)
- **Stars / Forks / Last Push / License:** 1,261★ / 289 forks / 2026-12-18 / MIT
- **Category / Archetype:** Real-Time Subagent & Token Telemetry Control Room
- **Tech Stack & Agent Protocol:** Node.js + Express + SQLite3 + React/Vite + WebSockets + native macOS/Windows wrapper; ingests Claude Code, Cursor, Codex hooks & session logs.
- **Features Touched (#1–#8):** #3 (live agent hierarchy tree, tool usage, token/cost burn analytics, Kanban status board, push notifications).
- **What's Unique / Worth Studying in Source Code:** Concrete MIT SQLite + WebSocket schema for live subagent hierarchy and token-cost telemetry without wrapping agent execution.
- **Low-Star / Fork Signal:** Mid-size active MIT telemetry project.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good MIT schema reference for #3 subagent telemetry/cost tracking.

##### `mixpeek/amux`
- **Repo:** [`mixpeek/amux`](https://github.com/mixpeek/amux)
- **Stars / Forks / Last Push / License:** 596★ / 81 forks / 2026-12-18 / MIT + Commons Clause (`NOASSERTION`)
- **Category / Archetype:** Rust/SQLite Agent Control Plane with Usage-Limit Recovery
- **Tech Stack & Agent Protocol:** Rust workspace (`amux-core`, `amux-server`, `amux-cli`, `amux-dashboard`) + SQLite + XState + Tailscale + `tmux`; runs Claude Code, Codex, Gemini CLI.
- **Features Touched (#1–#8):** #1 (3 major CLIs), #2 (scheduled overnight runs + **automatic usage-limit wait-and-resume** + Tailscale remote), #3 (shared task board + inter-agent messaging).
- **What's Unique / Worth Studying in Source Code:** XState-modeled session state machine with automatic rate-limit wait/recovery for overnight autonomous loops, though Commons Clause makes it non-OSI open source.
- **Low-Star / Fork Signal:** Near-500★ indie Rust project; beware Commons Clause license.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow rate-limit wait/resume state-machine idea; do not fork due to Commons Clause.

##### `vicoa-ai/vicoa`
- **Repo:** [`vicoa-ai/vicoa`](https://github.com/vicoa-ai/vicoa)
- **Stars / Forks / Last Push / License:** 565★ / 61 forks / 2026-12-18 / AGPL-3.0
- **Category / Archetype:** Python/Web Multi-Device Agentic IDE (40+ Agents)
- **Tech Stack & Agent Protocol:** Python backend (`backend/`) + Web/Desktop/Mobile (`apps/`); 11 built-in agents + 30+ via ACP, Git worktrees, VPS self-hosting.
- **Features Touched (#1–#8):** #1 (40+ agents via native + ACP), #2 (VPS self-hosting), #3 (team orchestration + worktrees).
- **What's Unique / Worth Studying in Source Code:** One of the few **Python-backend** multi-agent ACP IDEs (attractive if integrating tightly with Python physics libraries like `scqubits`/`h5py`/`SymPy`), though AGPL-3.0.
- **Low-Star / Fork Signal:** Newly emerging ~565★ Python-backend IDE.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Notable mainly for its Python ACP backend; AGPL-3.0 limits fork flexibility.

##### `formulahendry/acp-ui` & `localixai/localix-code`
- **Repo:** [`formulahendry/acp-ui`](https://github.com/formulahendry/acp-ui) (528★ / 65 forks / 2026-05-25 / MIT) & [`localixai/localix-code`](https://github.com/localixai/localix-code) (510★ / 39 forks / 2026-12-18 / MIT)
- **Category / Archetype:** Pure ACP Cross-Platform Clients (Desktop / Web / Mobile / Editor Continuity)
- **Tech Stack & Agent Protocol:** `acp-ui`: Tauri 2 + Vue + Pinia + `@agentclientprotocol/sdk` (runs in browser over WebSocket to remote ACP agents, with built-in **ACP traffic monitor**); `localix-code`: Rust + TS/Bun monorepo bridging ACP sessions across Mac, browser, Android, VS Code, and Chrome.
- **Features Touched (#1–#8):** #1 (pure ACP client), #2 (remote WebSocket ACP + cross-machine continuity), #8 (MIT).
- **What's Unique / Worth Studying in Source Code:** `acp-ui` is a clean, readable MIT reference for browser-to-remote-ACP over WebSocket + wire traffic inspection; `localix-code` demonstrates multi-surface session continuity across Mac, web, and VS Code.
- **Low-Star / Fork Signal:** ~500★ active MIT ACP pioneers.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean minimal ACP transport references; `verre` and `acpira` go deeper architecturally.

##### `farion1231/cc-switch`
- **Repo:** [`farion1231/cc-switch`](https://github.com/farion1231/cc-switch)
- **Stars / Forks / Last Push / License:** 162,388★ / 10,539 forks / 2026-12-18 / MIT
- **Category / Archetype:** Cross-Harness Config, Provider, MCP & Skills Manager
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust + React + CodeMirror; edits/syncs JSON/TOML/YAML configs across 19 agent CLIs (Claude Code, Codex, OpenCode, DeepSeek Harness, Gemini CLI, Antigravity, Pi, etc.).
- **Features Touched (#1–#8):** #1 (unified API/provider switching across 19 harnesses), #7 (centralized MCP/Skills/Prompts config hygiene), #8 (MIT).
- **What's Unique / Worth Studying in Source Code:** Not a session workspace itself, but the de facto open-source standard for synchronizing MCP servers, skills, and provider configs across heterogeneous agent CLIs.
- **Low-Star / Fork Signal:** Massive utility flagship.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Reference for cross-harness MCP/skills config schemas only.

##### Compact Cluster 1 Triage Notes (`Skip` / Lower Priority Verified Repos)
- **`smtg-ai/claude-squad`** (`8,998★` / 650 forks / 2026-11-13 / AGPL-3.0, Go + `tmux` + worktrees): Early `tmux` TUI pioneer; lacks ACP, rich UI, file/multimedia viewers, or extensibility. **Priority: `Skip`**.
- **`kbwo/ccmanager`** (`1,292★` / 98 forks / 2026-12-03 / MIT, TS/Ink/Effect + `@xterm/headless`): Tmux-free terminal session switcher across worktrees; clean Ink/Effect TUI code, but purely terminal state tracking. **Priority: `Skip`**.
- **`Piebald-AI/gemini-cli-desktop`** (`525★` / 78 forks / 2026-12-07 / MIT, Rust/Tauri/TS): Narrowly scoped to Gemini CLI / Qwen Code (authors moved focus to closed-source Piebald). **Priority: `Skip`**.
- **`stravu/crystal`** (`3,133★` / 195 forks / 2026-02-26 / MIT): Officially deprecated in favor of `nimbalyst/nimbalyst` (audited above as `Must`). **Priority: `Skip`**.
- **`coder/agentapi`** (`1,492★` / 142 forks / 2026-09-13 / MIT, **ARCHIVED**): Officially deprecated HTTP-over-PTY bridge superseded by ACP. **Priority: `Skip`**.
- **`leepokai/Codync`** (`2,742★` / 309 forks / 2026-12-19 / Apache-2.0, Rust) & **`amplifthq/openmeld`** (`1,424★` / 86 forks / 2026-12-17 / MIT, TS): Messaging/team-bot oriented multi-agent apps (`Codync` focuses on messaging agents like phone bots; `OpenMeld` focuses on team handoff). **Priority: `Reference-Only`** (chat-bot UX rather than research workbench).

---

## Cluster 2: Open-Source AI-Native IDEs, Editor Forks & Agentic Notebook Workspaces

### Cluster 2 Summary Table (13 Verified Repos / 12 Entries)

| Repo | Stars | Forks | Last Push | License | Archetype | Stack & Protocol | Features (#1–#8) | Low-Star / Fork | Phase 2 Priority |
|---|---:|---:|---|---|---|---|---|---|---|
| [`zed-industries/zed`](https://github.com/zed-industries/zed) | 97,200 | 12,192 | 2026-12-19 | Multi (GPL/AGPL/Apache) | Native AI-First IDE (ACP Co-Creator) | Rust + GPUI / Native ACP, MCP, Remote SSH | #1, #2, #3, #5, #8 | — | **Must** |
| [`helix-editor/helix`](https://github.com/helix-editor/helix) | 47,311 | 4,023 | 2026-11-30 | MPL-2.0 | Post-Modern Modal TUI Editor | Rust / Tree-sitter + LSP (no native AI; ACP via fork) | #5 | See `doom-helix` fork | Skip (use fork ref) |
| [`lapce/lapce`](https://github.com/lapce/lapce) | 39,239 | 1,376 | 2026-12-18 | Apache-2.0 | Native Rust GPU Code Editor | Rust + Floem (`wgpu`) / Remote SSH, WASI plugins | #2, #5, #8 | — | Skip |
| [`voideditor/void`](https://github.com/voideditor/void) | 28,690 | 2,664 | 2026-12-19 | MIT | Spec-Driven Worktree Agent Desktop *(Pivoted from VS Code fork)* | Electron + TS monorepo / CLI agents, worktrees | #1, #3, #4, #8 | Pivoted (legacy → `cortexide`) | Reference-Only |
| [`marimo-team/marimo`](https://github.com/marimo-team/marimo) | 24,012 | 1,480 | 2026-12-18 | Apache-2.0 | Reactive Python Scientific Notebook IDE | Python + React/TS / Native AI + ACP (`use-acp`) | #1, #2, #5, #6, #8 | — | **Strong** |
| [`eclipse-theia/theia`](https://github.com/eclipse-theia/theia) & [`theia-ide`](https://github.com/eclipse-theia/theia-ide) | 21,844 / 622 | 2,967 / 261 | 2026-12-18 | EPL-2.0 / MIT | Extensible Cloud & Desktop IDE Framework + Theia AI | TypeScript + Electron/Browser + VS Code extensions / Theia AI, MCP, Claude Code | #1, #2, #5, #8 | — | **Strong** |
| [`meltylabs/melty`](https://github.com/meltylabs/melty) | 5,454 | 376 | 2026-11-24 | MIT | Chat-First Git-Commit Code Editor | VS Code fork (Electron/TS) / Every chat turn = Git commit | #4, #5, #7 | Fork of VS Code | Reference-Only |
| [`jupyterlab/jupyter-ai`](https://github.com/jupyterlab/jupyter-ai) | 4,465 | 542 | 2026-12-17 | BSD-3-Clause | ACP-Native Computational Notebook AI Workspace | Python + JupyterLab / **ACP** + `jupyter-server-mcp` | #1, #2, #5, #8 | — | **Strong** |
| [`trypear/pearai-app`](https://github.com/trypear/pearai-app) | 711 | 206 | 2025-05-20 | MIT | VS Code Fork Wrapping Continue | Electron/TS (VS Code fork + Continue submodule) | #5 | Stale (May 2025), Fork | Skip |
| [`LeulAria/volt`](https://github.com/LeulAria/volt) | 43 | 6 | 2026-12-16 | MIT | VS Code Core Multi-Agent ADE + Design Canvas | VS Code fork (Electron/TS) / Claude, Codex, Grok, Ollama, ACP | #1, #3, #5, #6 | **Low-Star (`43★`), Active Fork** | Reference-Only |
| [`cresohq/cresoedit`](https://github.com/cresohq/cresoedit) | 40 | 0 | 2026-12-19 | GPL-3.0 | Native Rust/GPUI Multi-Agent Editor | Rust + GPUI (`creso-agents`, `creso-pilot`) / ACP, Remote Companion | #1, #3, #5 | **Low-Star (`40★`), Active** | Reference-Only |
| [`borngraced/doom-helix`](https://github.com/borngraced/doom-helix) | 6 | 3 | 2026-12-18 | MPL-2.0 | Helix Editor Fork with Native ACP Sessions | Rust (`helix-*`) / Long-lived ACP (`codex-acp`, Claude) | #1, #5 | **Low-Star (`6★`), Active Fork** | Reference-Only |

---

### Cluster 2 Detailed Entries

##### `zed-industries/zed`
- **Repo:** [`zed-industries/zed`](https://github.com/zed-industries/zed)
- **Stars / Forks / Last Push / License:** 97,200★ / 12,192 forks / 2026-12-19 / Multi-license (`GPL-3.0` editor, `AGPL-3.0` collab, `Apache-2.0` GPUI/selected crates)
- **Category / Archetype:** GPU-Accelerated AI-Native Code Editor (Co-Creator of ACP)
- **Tech Stack & Agent Protocol:** Pure Rust + **GPUI** (`crates/acp_thread`, `crates/acp_tools`, `crates/agent`, `crates/agent_servers`, `crates/agent_ui`, `crates/agent_skills`, `crates/action_log`); native ACP v1/v2 client, MCP, multi-model BYOK, native Remote SSH development.
- **Features Touched (#1–#8):** #1 (co-created ACP; first-class external agents + multi-model), #2 (fast native Remote-SSH), #3 (`acp_thread` + multi-agent panel + `action_log`), #5 (world-class code editor, diffs, inline edits — though weaker than VS Code for LaTeX/PDF/HDF5/Lean multimedia previews), #8 (clean Rust crate boundaries, though GPL/AGPL + GPUI limits web-component reuse).
- **What's Unique / Worth Studying in Source Code:** `crates/acp_thread`, `crates/acp_tools`, `crates/agent_servers`, and `crates/agent_ui` are the **canonical reference implementation of ACP client UX** (permission prompts, inline hunk review, context pills, thread persistence, external agent lifecycle).
- **Low-Star / Fork Signal:** Flagship Rust IDE.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Essential reference audit for `crates/acp_thread` and `crates/agent_ui` (how ACP threads, tools, and diffs are modeled cleanly in production), even though GPUI is too rigid to fork as a multimedia physics canvas.

##### `eclipse-theia/theia` & `eclipse-theia/theia-ide`
- **Repo:** [`eclipse-theia/theia`](https://github.com/eclipse-theia/theia) & [`eclipse-theia/theia-ide`](https://github.com/eclipse-theia/theia-ide)
- **Stars / Forks / Last Push / License:** `theia`: 21,844★ / 2,967 forks / 2026-12-18 / EPL-2.0; `theia-ide`: 622★ / 261 forks / 2026-12-18 / MIT
- **Category / Archetype:** Vendor-Neutral Cloud & Desktop IDE Framework + Theia AI Harness
- **Tech Stack & Agent Protocol:** TypeScript + Electron & Browser deployment + VS Code Extension (OpenVSX) compatibility; **Theia AI** vendor-neutral agent framework supporting BYOK LLMs, MCP, Agent Skills, Claude Code, and Copilot.
- **Features Touched (#1–#8):** #1 (Theia AI + MCP + Claude Code + BYOK), #2 (browser/remote-server IDE deployment suitable for HPC login/compute nodes), #5 (**runs VS Code extensions** like `LaTeX Workshop`, `vscode-lean4`, `vscode-h5web` while allowing **unrestricted native custom widgets** outside VS Code's sandboxed Webview ceiling!), #8 (MIT template `theia-ide` + EPL-2.0 framework explicitly built for custom vertical IDEs).
- **What's Unique / Worth Studying in Source Code:** Unlike forking `microsoft/vscode` (which breaks on every upstream rebase and imposes strict Webview sandboxing), Theia is *designed* as a composable product platform where you can mount custom React Flow knowledge graphs, side-chat trees, and scientific run panels as native Lumino widgets *beside* standard OpenVSX extensions (`LaTeX Workshop`, `vscode-lean4`, `H5Web`).
- **Low-Star / Fork Signal:** Mature Eclipse Foundation framework (`theia-ide` blueprint repo is `622★`, MIT).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best architectural alternative if the team wants a single unified IDE shell combining OpenVSX physics extensions with unconstrained custom React panels.

##### `marimo-team/marimo`
- **Repo:** [`marimo-team/marimo`](https://github.com/marimo-team/marimo)
- **Stars / Forks / Last Push / License:** 24,012★ / 1,480 forks / 2026-12-18 / Apache-2.0
- **Category / Archetype:** Reactive Pure-Python Scientific Notebook & AI-Native Workspace
- **Tech Stack & Agent Protocol:** Python + React/TypeScript frontend; pure `.py` git-friendly reactive DAG notebooks with built-in AI assistant + official ACP React hooks (`marimo-team/use-acp`, Cluster 4) and MCP support.
- **Features Touched (#1–#8):** #1 (ACP integration via `use-acp` + multi-LLM), #2 (reactive parameter sweeps, interactive sliders/widgets, reproducible script execution), #5 (live plots, tables, Markdown/LaTeX math, SQL, interactive UI controls), #6 (reactive cell dependency DAG prevents hidden notebook state corruption), #8 (Apache-2.0).
- **What's Unique / Worth Studying in Source Code:** Solves Jupyter's stale-cell hazard via deterministic reactive DAG execution stored as pure git-diffable `.py` files, and its team is actively building ACP client primitives (`use-acp`) directly into the scientific notebook layer.
- **Low-Star / Fork Signal:** Fast-growing scientific Python flagship.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Key scientific-computing workspace component (pair with Workstream 08's audit; inspect its AI/ACP sidebar and reactive widget embedding).

##### `jupyterlab/jupyter-ai`
- **Repo:** [`jupyterlab/jupyter-ai`](https://github.com/jupyterlab/jupyter-ai)
- **Stars / Forks / Last Push / License:** 4,465★ / 542 forks / 2026-12-17 / BSD-3-Clause
- **Category / Archetype:** ACP-Native Agentic Notebook Extension for JupyterLab
- **Tech Stack & Agent Protocol:** Python + TypeScript (JupyterLab extension); natively integrates Claude, Codex, Copilot, Gemini, Goose, Kiro, Mistral Vibe, OpenCode, and Pi via **ACP** + built-in **`jupyter-server-mcp`** with permission guardrails.
- **Features Touched (#1–#8):** #1 (auto-detects and runs any installed ACP agent), #2 (runs natively on remote HPC/JupyterHub compute clusters), #5 (full JupyterLab multimedia, LaTeX, plots, widgets), #8 (BSD-3-Clause).
- **What's Unique / Worth Studying in Source Code:** Shows the exact 2026 convergence of scientific notebooks on **ACP + MCP**: `jupyter-ai` delegates agent reasoning to external ACP CLIs while exposing live notebook kernels/cells to those agents via `jupyter-server-mcp`.
- **Low-Star / Fork Signal:** Official Jupyter subproject.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Clean BSD-3-Clause blueprint for bridging ACP coding agents into live Python scientific kernels via MCP.

##### `voideditor/void` *(Pivoted in 2026!)*
- **Repo:** [`voideditor/void`](https://github.com/voideditor/void) (legacy VS Code fork moved to `voideditor/void-legacy` & continued by `OpenCortexIDE/cortexide`, Cluster 4)
- **Stars / Forks / Last Push / License:** 28,690★ / 2,664 forks / 2026-12-19 / MIT
- **Category / Archetype:** Spec-Driven Worktree Agent Chat Desktop App *(formerly VS Code AI Fork)*
- **Tech Stack & Agent Protocol:** Electron + TypeScript monorepo (`apps/`, `packages/`, `supabase/`); runs coding agents in isolated Git worktrees driven by line-by-line executable specs.
- **Features Touched (#1–#8):** #1 (multi-agent desktop), #3 (per-chat worktree execution), #4 (structured line-item spec threads showing per-item progress and human questions inline), #8 (MIT).
- **What's Unique / Worth Studying in Source Code:** Important strategic lesson — even the highest-profile open-source VS Code AI fork (`28.7k★`) **abandoned maintaining a full VS Code fork** in 2026 and pivoted to a standalone spec-driven worktree agent desktop app! Its per-spec-line inline progress/approval UX is clean and worth noting for derivation checklists.
- **Low-Star / Fork Signal:** Pivoted flagship; see `OpenCortexIDE/cortexide` (`184★`, MIT, Cluster 4) for the active VS Code fork continuation.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Important strategic validation against maintaining a raw VS Code fork; inspect its spec-item UX lightly.

##### `meltylabs/melty`
- **Repo:** [`meltylabs/melty`](https://github.com/meltylabs/melty)
- **Stars / Forks / Last Push / License:** 5,454★ / 376 forks / 2026-11-24 / MIT
- **Category / Archetype:** Chat-First Git-Coupled Code Editor (VS Code Fork)
- **Tech Stack & Agent Protocol:** VS Code fork (Electron/TS); tightly couples every chat turn to a Git commit so chats can be reverted, branched, reset, and squashed via Git.
- **Features Touched (#1–#8):** #4 (git-backed chat branching/revert/squash), #5 (VS Code editor), #7 (clean commit history tied to chat).
- **What's Unique / Worth Studying in Source Code:** Interesting conceptual contrast to our physics requirement: coupling every chat message 1:1 to a Git commit works neatly for linear software edits, *but* reinforces the exact Git-ancestry lock-in that breaks logical physics knowledge organization (`OpenResearch#1403`).
- **Low-Star / Fork Signal:** VS Code fork (intermittent activity, waitlist-focused).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful cautionary design comparison for #4 chat branching vs. Git state.

##### `LeulAria/volt`, `cresohq/cresoedit` & `borngraced/doom-helix` *(Low-Star Active AI-Native Editors)*
- **Repos:**
  - [`LeulAria/volt`](https://github.com/LeulAria/volt): 43★ / 6 forks / 2026-12-16 / MIT — Active VS Code core fork running Claude Code, Codex, Grok, Ollama side-by-side with hunk-level edit review and a built-in "Scratch" design canvas (#1, #3, #5, #6).
  - [`cresohq/cresoedit`](https://github.com/cresohq/cresoedit): 40★ / 0 forks / 2026-12-19 / GPL-3.0 — Pure Rust/GPUI native Linux & macOS code editor (`creso-agents`, `creso-pilot`, `creso-history`) running Claude Code, Codex, Cursor, OpenCode, Pi side-by-side with single-reply undo and remote companion (#1, #3, #5).
  - [`borngraced/doom-helix`](https://github.com/borngraced/doom-helix): 6★ / 3 forks / 2026-12-18 / MPL-2.0 — Experimental fork of `helix-editor/helix` (`47,311★`, whose upstream maintainers still debate ACP in issues #14347/#14390) embedding long-lived ACP agent sessions (`codex-acp`/Claude), streaming transcript panels, and selection-aware patch review natively inside Helix (#1, #5).
- **Low-Star / Fork Signal:** All three are `<50★` active Dec 2026 indie editors/forks!
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Watch `volt` for VS Code + canvas patterns and `doom-helix` for clean Rust ACP-in-TUI integration, without adopting full editor maintenance burden.

##### Cluster 2 `Skip` Verifications
- **`trypear/pearai-app`** (`711★` / 206 forks / 2025-05-20 / MIT, fork of `microsoft/vscode`): Stale since May 2025; essentially a thin VS Code wrapper around a forked Continue submodule. **Priority: `Skip`**.
- **`lapce/lapce`** (`39,239★` / 1,376 forks / 2026-12-18 / Apache-2.0, Rust + Floem): Fast Rust editor with Remote SSH and WASI plugins, but lacks mature native AI/ACP agent panels or scientific multimedia viewers. **Priority: `Skip`**.
- **`helix-editor/helix`** (`47,311★` / 4,023 forks / 2026-11-30 / MPL-2.0): Deliberately excludes native AI UI panels upstream (see `borngraced/doom-helix` above for the ACP fork). **Priority: `Skip`**.

---

## Cluster 3: General Agentic Desktop/Web Chat-Plus-Workspaces & Local Coworking Apps

*Per brief instructions, we verified all 13+ named apps plus standout 2026 local coworking workspaces, focusing detailed analysis on those with real local workspace, file/multimedia, branching, MCP/ACP, or forkability strengths, and clearly triaging thin chat wrappers.*

### Cluster 3 Summary Table (17 Verified Repos)

| Repo | Stars | Forks | Last Push | License | Archetype | Stack & Protocol | Features (#1–#8) | Low-Star / Fork | Phase 2 Priority |
|---|---:|---:|---|---|---|---|---|---|---|
| [`open-webui/open-webui`](https://github.com/open-webui/open-webui) | 161,457 | 23,402 | 2026-12-18 | Custom (Open WebUI Lic) | Self-Hosted Extensible AI Platform + ACP | Python + Svelte + CodeMirror + Dagre + PyScript / **ACP**, MCP, Ollama/OpenAI | #1, #4, #5, #6, #8 | — | Reference-Only |
| [`lobehub/lobehub`](https://github.com/lobehub/lobehub) | 86,762 | 16,440 | 2026-12-19 | Custom (`NOASSERTION`) | Multi-Channel Super-Agent Platform | Next.js/TS + Sandpack + PPTX/Artifacts / Direct SDKs, MCP | #1, #4, #5 | Rebrand (`lobe-chat`) | Reference-Only |
| [`Mintplex-Labs/anything-llm`](https://github.com/Mintplex-Labs/anything-llm) | 69,393 | 7,888 | 2026-12-17 | MIT | Local-First Document Workspace & RAG Desktop | Electron + Node/React / Direct LLM SDKs, MCP, local RAG | #5, #6, #8 | — | Reference-Only |
| [`aaif-goose/goose`](https://github.com/aaif-goose/goose) | 57,866 | 6,801 | 2026-12-18 | Apache-2.0 | Extensible Rust Agent Kit (`oi-kit`) + Desktop | Rust (`oi-kit` crates) + Desktop/CLI / **ACP**, **MCP**-first | #1, #3, #8 | Moved (`block/goose`) | **Strong** |
| [`CherryHQ/cherry-studio`](https://github.com/CherryHQ/cherry-studio) | 54,542 | 5,419 | 2026-12-19 | AGPL-3.0 | Agentic Multi-Runtime Desktop Workspace | Electron + TS / **Claude Agent SDK, Pi Durable, Cursor SDK**, MCP, RAG | #1, #3, #5, #6 | — | Reference-Only |
| [`LibreChat-AI/LibreChat`](https://github.com/LibreChat-AI/LibreChat) | 48,360 | 9,975 | 2026-12-19 | MIT | Self-Hosted Branching Chat & Subagent Platform | TS/React + Node + Mongo / Native Agents, **Subagents**, **Fork/Branching**, MCP, Artifacts | #1, #3, #4, #5, #8 | — | **Strong** |
| [`janhq/jan`](https://github.com/janhq/jan) | 46,743 | 3,363 | 2026-11-23 | Apache-2.0 (Cargo) / Custom | Offline-First Local LLM Desktop Client | Tauri 2 + Rust + React / Local GGUF, ACP, MCP | #1, #8 | — | Skip |
| [`chatboxai/chatbox`](https://github.com/chatboxai/chatbox) | 42,811 | 4,431 | 2026-12-18 | GPL-3.0 | Cross-Platform LLM Chat Desktop | Electron + TS + Mastra/LibSQL / Direct APIs, MCP | #1 | — | Skip |
| [`khoj-ai/khoj`](https://github.com/khoj-ai/khoj) | 38,487 | 2,609 | 2026-12-18 | AGPL-3.0 | Self-Hosted AI Second Brain & Deep Research | Python + Docker + Obsidian/Emacs plugins / Direct APIs | #5, #6 | Spun off `pipali` | Reference-Only |
| [`iOfficeAI/AionUi`](https://github.com/iOfficeAI/AionUi) | 34,926 | 3,667 | 2026-11-05 | Apache-2.0 | 24/7 Local Cowork App for 20+ CLI Agents | Electron + React + CodeMirror + SQLite / **`@agentclientprotocol/sdk`**, Web Host | #1, #2, #3, #5, #8 | — | **Strong** |
| [`different-ai/openwork`](https://github.com/different-ai/openwork) | 24,822 | 2,552 | 2026-12-18 | Mixed (`REUSE.toml` / MIT core) | Open-Source Claude Cowork on OpenCode | Desktop (macOS/Win/Linux) + TS / **OpenCode** (50+ models), shared MCP & Skills | #1, #5, #7, #8 | Built on `opencode` | **Strong** |
| [`ThinkInAIXYZ/deepchat`](https://github.com/ThinkInAIXYZ/deepchat) | 6,451 | 848 | 2026-12-18 | Apache-2.0 | Local-First ACP + DuckDB + MCP Desktop Client | Electron + Vue + DuckDB + SQLite / **`@agentclientprotocol/sdk`**, MCP, Tape.systems | #1, #5, #6, #8 | Official ACP client | Reference-Only |
| [`nanbingxyz/5ire`](https://github.com/nanbingxyz/5ire) | 5,383 | 474 | 2026-12-10 | Custom (`NOASSERTION`) | Desktop AI Assistant & Local RAG MCP Client | Electron + FluentUI + LanceDB + PGlite / Direct APIs, MCP | #5, #6 | — | Skip |
| [`Pinvou/pinvou-agent`](https://github.com/Pinvou/pinvou-agent) | 2,984 | 424 | 2026-12-18 | MIT | Desktop Agent Workspace for Files & Knowledge | Rust + TS / ACP, MCP, workflows, deliverables | #1, #5, #6, #8 | — | Reference-Only |
| [`RAIT-09/obsidian-agent-client`](https://github.com/RAIT-09/obsidian-agent-client) | 2,509 | 231 | 2026-12-15 | Apache-2.0 | ACP Coding Agents Inside Obsidian Vault | TS + React + CodeMirror / **`@agentclientprotocol/sdk`**, MCP | #1, #5, #6, #8 | — | Reference-Only |
| [`OpenCoworkAI/open-cowork`](https://github.com/OpenCoworkAI/open-cowork) | 2,313 | 333 | 2026-10-20 | MIT | VM-Sandboxed Local Cowork Desktop App | Electron + React + KaTeX + SQLite / Pi Agent + Claude/Gemini SDKs, Lima/WSL2 VM | #1, #5, #7 | — | Reference-Only |
| [`Kochava-Studios/witsy`](https://github.com/Kochava-Studios/witsy) | 2,047 | 171 | 2026-04-23 | AGPL-3.0 | Universal MCP & A2A Desktop Assistant | Electron + Vue + KaTeX / Direct APIs, MCP, `@a2a-js/sdk` | #1, #5 | — | Skip |

---

### Cluster 3 Detailed Entries

##### `iOfficeAI/AionUi`
- **Repo:** [`iOfficeAI/AionUi`](https://github.com/iOfficeAI/AionUi)
- **Stars / Forks / Last Push / License:** 34,926★ / 3,667 forks / 2026-11-05 / Apache-2.0
- **Category / Archetype:** Local 24/7 Cowork Desktop & Web Workspace for 20+ CLI Agents
- **Tech Stack & Agent Protocol:** Electron + React (`@arco-design/web-react`, `@codemirror/*`, `@aionui/web-host`, local SQLite) + **`@agentclientprotocol/sdk`**; wraps Claude Code, Codex, OpenCode, Gemini CLI, OpenClaw, Hermes, and 20+ CLI agents alongside local file/office previews and remote web access.
- **Features Touched (#1–#8):** #1 (native ACP SDK + 20+ CLI agents + BYOK), #2 (24/7 scheduled automation + remote `@aionui/web-host`), #3 (multi-agent team coworking side by side), #5 (CodeMirror + local document/file workspace), #8 (Apache-2.0).
- **What's Unique / Worth Studying in Source Code:** Uniquely bridges the gap between "coding-only Git worktree manager" and "general local-file research cowork app" under Apache-2.0 — handling non-code local files, PDFs/documents, and multi-CLI ACP sessions in one local SQLite-backed workspace.
- **Low-Star / Fork Signal:** Major 2026 Apache-2.0 cowork workspace.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Top Apache-2.0 reference for non-code local file coworking combined with `@agentclientprotocol/sdk` and remote web hosting.

##### `different-ai/openwork`
- **Repo:** [`different-ai/openwork`](https://github.com/different-ai/openwork)
- **Stars / Forks / Last Push / License:** 24,822★ / 2,552 forks / 2026-12-18 / Mixed (`REUSE.toml`, MIT core)
- **Category / Archetype:** Open-Source Local Cowork Desktop App (Powered by OpenCode)
- **Tech Stack & Agent Protocol:** TypeScript cross-platform desktop app built directly atop **`anomalyco/opencode`** (50+ model providers + Ollama); exposes a unified "OpenWork MCP" so Claude Code, Codex, Cursor, and OpenWork share the exact same skills, MCP servers, and workspace folders.
- **Features Touched (#1–#8):** #1 (OpenCode engine + cross-tool OpenWork MCP), #5 (local folder/file workspace), #7 (structured shareable skills/plugins), #8 (clean `DESIGN.md`, built cleanly as a consumer of OpenCode's server/daemon rather than hard-forking it!).
- **What's Unique / Worth Studying in Source Code:** Proves the **OpenCode-as-backend-engine** composition model in production at 25k★ scale — showing how a specialized desktop UX layer can sit cleanly on top of `anomalyco/opencode` without maintaining a custom LLM/tool execution loop.
- **Low-Star / Fork Signal:** Flagship OpenCode desktop cowork wrapper.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Essential case study for building a physics-specialized desktop layer on top of `anomalyco/opencode`.

##### `aaif-goose/goose` *(formerly `block/goose`)*
- **Repo:** [`aaif-goose/goose`](https://github.com/aaif-goose/goose)
- **Stars / Forks / Last Push / License:** 57,866★ / 6,801 forks / 2026-12-18 / Apache-2.0
- **Category / Archetype:** Reusable Rust Agent Kit (`oi-kit`) + Native Desktop & CLI Agent
- **Tech Stack & Agent Protocol:** Pure Rust workspace (`crates/*` = **Open Intelligence Kit / `oi-kit`**) + Desktop app + CLI; deeply **MCP-native** and **ACP-compatible**, model-agnostic across cloud & local LLMs, governed under Linux Foundation AAIF.
- **Features Touched (#1–#8):** #1 (any LLM + ACP + MCP), #3 (subagents, recipes, multi-step autonomous execution), #8 (Apache-2.0, `CUSTOM_DISTROS.md` explicitly supports building custom domain distributions!).
- **What's Unique / Worth Studying in Source Code:** `oi-kit` + `CUSTOM_DISTROS.md` turns Goose into an Apache-2.0 modular Rust agent engine with first-class MCP extension packaging, recipes, and neutral Linux Foundation governance.
- **Low-Star / Fork Signal:** Moved from `block/goose` to `aaif-goose/goose` (Linux Foundation AAIF).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect `oi-kit` and `CUSTOM_DISTROS.md` as a potential Apache-2.0 native Rust agent runtime alongside `OpenCode`.

##### `LibreChat-AI/LibreChat`
- **Repo:** [`LibreChat-AI/LibreChat`](https://github.com/LibreChat-AI/LibreChat)
- **Stars / Forks / Last Push / License:** 48,360★ / 9,975 forks / 2026-12-19 / MIT
- **Category / Archetype:** Self-Hosted Branching Chat, Subagent & Artifact Web Platform
- **Tech Stack & Agent Protocol:** TypeScript/React + Node.js + MongoDB/Meilisearch; unified APIs + native **Agents & Subagents**, **MCP**, Skills, Sandboxed Code Interpreter, React/Mermaid/HTML Artifacts, Scheduled Chats, and **fine-grained conversation forking/branching**.
- **Features Touched (#1–#8):** #1 (multi-provider + MCP), #3 (native Subagents + Scheduled Chats), #4 (**battle-tested message-tree branching & fork-from-any-turn UX**), #5 (Artifacts viewer + multimodal attachments + LaTeX rendering), #8 (MIT).
- **What's Unique / Worth Studying in Source Code:** Best mature MIT implementation of tree-structured conversation storage (`parentMessageId` message DAG, sibling switcher, "Fork from here" with configurable visibility/prefix policies) paired with live rendered Artifacts — directly informs Feature #4's data model (even though LibreChat lacks local Git worktree / ACP CLI wrapping).
- **Low-Star / Fork Signal:** Mature MIT flagship.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit specifically for its MIT conversation-tree / fork-message data model and sibling-branch UI mechanics (#4).

##### `open-webui/open-webui`
- **Repo:** [`open-webui/open-webui`](https://github.com/open-webui/open-webui)
- **Stars / Forks / Last Push / License:** 161,457★ / 23,402 forks / 2026-12-18 / Open WebUI License (`NOASSERTION` — BSD-3 with branding/scale clauses)
- **Category / Archetype:** Self-Hosted Extensible AI Workspace (Now with ACP & PyScript)
- **Tech Stack & Agent Protocol:** Python (FastAPI) + Svelte (`@codemirror/merge`, `@dagrejs/dagre`, `@pyscript/core`, `@novnc/novnc`, `@modelcontextprotocol/ext-apps`, TipTap); supports Ollama, OpenAI APIs, and **ACP agents via Open Terminal**.
- **Features Touched (#1–#8):** #1 (ACP + local/cloud models + MCP), #4 (branching/editing message history), #5 (CodeMirror merge, PyScript in-browser Python, noVNC, LaTeX, RAG docs), #6 (Knowledge collections + Pipelines), #8 (Python Functions/Tools/Pipes plugin ecosystem — though custom license restricts white-label forking).
- **What's Unique / Worth Studying in Source Code:** Surprising 2026 evolution: added **ACP** agent integration, `@modelcontextprotocol/ext-apps` (interactive MCP apps!), `@dagrejs/dagre`, and `@pyscript/core` right into its Svelte frontend.
- **Low-Star / Fork Signal:** Massive platform; note non-standard license (`LICENSE_HISTORY`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Custom license prevents clean white-label forking; inspect its ACP Open-Terminal and MCP-App rendering patterns.

##### `CherryHQ/cherry-studio`
- **Repo:** [`CherryHQ/cherry-studio`](https://github.com/CherryHQ/cherry-studio)
- **Stars / Forks / Last Push / License:** 54,542★ / 5,419 forks / 2026-12-19 / AGPL-3.0
- **Category / Archetype:** Multi-Runtime Agentic Desktop Workspace
- **Tech Stack & Agent Protocol:** Electron + TypeScript; embeds `@anthropic-ai/claude-agent-sdk`, `@cherrystudio/agent-runtime-claude-code`, `@cherrystudio/agent-runtime-pi-durable`, `@earendil-works/pi-coding-agent`, `@cursor/sdk`, `@cherrystudio/sandbox`, `@modelcontextprotocol/sdk`, local RAG Knowledge Base.
- **Features Touched (#1–#8):** #1 (multi-LLM + embedded Claude Code / Pi / Cursor agent runtimes + MCP), #3 (durable agent runtimes + multi-model side-by-side comparison), #5 (rich local document/OCR/canvas/LaTeX rendering), #6 (local Knowledge Bases).
- **What's Unique / Worth Studying in Source Code:** Evolved far beyond a ChatGPT desktop wrapper into a full multi-runtime Electron agent workspace with durable Pi execution and sandboxed tools; however, AGPL-3.0 + commercial licensing dual-track limits forkability.
- **Low-Star / Fork Signal:** Huge desktop client (AGPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — AGPL-3.0; inspect its multi-runtime abstraction (`agent-runtime-*`) as a reference only.

##### `ThinkInAIXYZ/deepchat`
- **Repo:** [`ThinkInAIXYZ/deepchat`](https://github.com/ThinkInAIXYZ/deepchat)
- **Stars / Forks / Last Push / License:** 6,451★ / 848 forks / 2026-12-18 / Apache-2.0
- **Category / Archetype:** Local-First ACP + DuckDB + MCP Agent Desktop Client
- **Tech Stack & Agent Protocol:** Electron + Vue + TypeScript (`@agentclientprotocol/sdk`, `acp-extension-core`, `@duckdb/node-api`, `better-sqlite3-multiple-ciphers`, `@modelcontextprotocol/ext-apps`, `@parcel/watcher`); built around the Tape.systems append-only context model.
- **Features Touched (#1–#8):** #1 (official ACP client + MCP + multi-LLM), #5 (local files, OCR, embedded **DuckDB** analytics!), #6 (Tape-structured session/knowledge storage), #8 (Apache-2.0, `acp-extension-core`).
- **What's Unique / Worth Studying in Source Code:** Rare Apache-2.0 Electron desktop app bundling **`@agentclientprotocol/sdk`**, **`@modelcontextprotocol/ext-apps`**, and **`@duckdb/node-api`** (super relevant for querying tabular physics parameter sweeps locally!).
- **Low-Star / Fork Signal:** Under-recognized Apache-2.0 ACP desktop client.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Apache-2.0 reference for combining ACP, MCP interactive apps, and embedded DuckDB in Electron.

##### `RAIT-09/obsidian-agent-client`
- **Repo:** [`RAIT-09/obsidian-agent-client`](https://github.com/RAIT-09/obsidian-agent-client)
- **Stars / Forks / Last Push / License:** 2,509★ / 231 forks / 2026-12-15 / Apache-2.0
- **Category / Archetype:** ACP Coding-Agent Bridge Inside a Knowledge-Graph Vault (Obsidian)
- **Tech Stack & Agent Protocol:** TypeScript + React + CodeMirror (`@agentclientprotocol/sdk`); embeds Claude Code, Codex, Gemini CLI, and any ACP agent directly inside Obsidian with `@note` mentions, MCP servers, skills, and inline diff/permission prompts.
- **Features Touched (#1–#8):** #1 (native ACP client), #5 (Obsidian Markdown + LaTeX + Canvas + PDF), #6 (direct agent read/write over a linked Markdown knowledge vault + Graph View), #8 (Apache-2.0, crisp `ARCHITECTURE.md`).
- **What's Unique / Worth Studying in Source Code:** Demonstrates how little code is needed to graft full ACP multi-agent power onto a plain-text Markdown knowledge vault with `@note` context referencing.
- **Low-Star / Fork Signal:** Top Obsidian ACP plugin.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Apache-2.0 reference for `@note`-anchored ACP vault editing.

##### `Pinvou/pinvou-agent` & `OpenCoworkAI/open-cowork`
- **Repos:**
  - [`Pinvou/pinvou-agent`](https://github.com/Pinvou/pinvou-agent): 2,984★ / 424 forks / 2026-12-18 / MIT — Rust + TS desktop AI agent workspace explicitly oriented around **tools, files, knowledge, workflows, and real deliverables** with ACP + MCP support (#1, #5, #6, #8).
  - [`OpenCoworkAI/open-cowork`](https://github.com/OpenCoworkAI/open-cowork): 2,313★ / 333 forks / 2026-10-20 / MIT — Electron + React + KaTeX + SQLite cowork app wrapping Pi coding agent + Claude/Gemini SDKs inside **VM-level sandboxes (Lima on macOS, WSL2 on Windows)** (#1, #5, #7).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — `open-cowork` is a useful MIT reference for Lima/WSL2 VM sandboxing; `pinvou-agent` for deliverable-oriented workspaces.

##### `Mintplex-Labs/anything-llm`, `lobehub/lobehub` & `khoj-ai/khoj`
- **`Mintplex-Labs/anything-llm`** (`69,393★` / 7,888 forks / 2026-12-17 / MIT): Strong MIT local-first document/RAG workspace with folder drag-and-drop and MCP agents, but oriented around document Q&A rather than coding-agent CLIs/ACP or simulation tracking. **Priority: `Reference-Only`**.
- **`lobehub/lobehub`** (`86,762★` / 16,440 forks / 2026-12-19 / Custom `NOASSERTION`, rebranded from `lobe-chat`): Polished Next.js UI with Sandpack artifacts and multi-channel super-agents, but non-standard license and team-chat focus make it poor for local physics HPC/ACP forking. **Priority: `Reference-Only`**.
- **`khoj-ai/khoj`** (`38,487★` / 2,609 forks / 2026-12-18 / AGPL-3.0, Python): Mature self-hosted AI second brain indexing local Markdown/PDF/Org notes (note the team also launched an open-source desktop coworker `khoj-ai/pipali`), but AGPL-3.0 and RAG-centric. **Priority: `Reference-Only`**.

##### Cluster 3 `Skip` Verifications (Lighter Chat Wrappers & Proprietary Equivalents)
- **`janhq/jan`** (`46,743★` / 3,363 forks / 2026-11-23 / Apache-2.0 in Cargo): Excellent offline GGUF local-inference client (Tauri 2), but minimal multi-agent/worktree/research-workspace structure. **Priority: `Skip`**.
- **`chatboxai/chatbox`** (`42,811★` / 4,431 forks / 2026-12-18 / GPL-3.0): Clean Electron BYOK chat client (added Mastra/LibSQL/MCP), lacks multi-agent orchestration, worktrees, or rich research workspace primitives. **Priority: `Skip`**.
- **`nanbingxyz/5ire`** (`5,383★` / 474 forks / 2026-12-10 / `NOASSERTION`): Electron + LanceDB/PGlite RAG + MCP chat client; no ACP or multi-agent coding/simulation capabilities. **Priority: `Skip`**.
- **`Kochava-Studios/witsy`** (`2,047★` / 171 forks / 2026-04-23 / AGPL-3.0; note `nbonamy/witsy` is a tiny 10★ stub): Universal MCP + `@a2a-js/sdk` desktop chat assistant with KaTeX, but AGPL-3.0 and general-assistant scope rather than research harness. **Priority: `Skip`**.
- **`Msty`** *(Closed-Source / Proprietary)*: Verified proprietary/commercial (free tier restricts work use); open-source equivalents audited above are `Cherry Studio`, `AnythingLLM`, `Open WebUI`, `OpenWork`, and `AionUi`. **Priority: `Skip`**.

---

## Cluster 4: Small / Low-Star (`<500★`) Indie Workspaces, Research-Adjacent ACP Gems & Active Forks

*This cluster deliberately surfaces `<500★` (including `<50★`) indie projects and active community forks discovered through targeted GitHub topic/keyword sweeps and the official ACP client registry. Remarkably, many of the exact architectural primitives missing from 50k★ coding harnesses — Fork DAGs, KV-cache context optimization, self-organizing Project Memory, ACP v2 linked subagent trees, interactive chat charts, Zotero theorem/LaTeX study panels, and multi-frontend Rust daemons — live right here.*

### Cluster 4 Summary Table (38 Verified Repos)

| Repo | Stars | Forks | Last Push | License | Archetype | Stack & Protocol | Features (#1–#8) | Low-Star / Fork Signal | Phase 2 Priority |
|---|---:|---:|---|---|---|---|---|---|---|
| [`LumaryLabsLLC/muxin`](https://github.com/LumaryLabsLLC/muxin) | 492 | 68 | 2026-12-14 | Apache-2.0 | Multi-Machine Agent & Container Hub | Rust + GPUI / Multi-CLI + MCP server + Boxes | #1, #2, #3, #5, #8 | **Low-Star (`492★`), Indie** | **Strong** |
| [`Intelligent-Internet/zenith`](https://github.com/Intelligent-Internet/zenith) | 427 | 61 | 2026-09-06 | Apache-2.0 | Multi-Day Continuous-Improvement Harness | Python / MCP + ACP orchestrator + Tech Report | #1, #2, #3, #8 | **Low-Star (`427★`), Research** | Reference-Only |
| [`blueberrycongee/termcanvas`](https://github.com/blueberrycongee/termcanvas) | 422 | 36 | 2026-05-31 | MIT | Spatial Infinite-Canvas Worktree Terminals | Electron + `@xyflow/react` + `@wterm/ghostty` + Monaco / PTY | #3, #5, #6 | **Low-Star (`422★`), Archived** | Reference-Only |
| [`OpenSource03/harnss`](https://github.com/OpenSource03/harnss) | 400 | 43 | 2026-12-17 | MIT | Side-by-Side ACP Desktop Harness | Electron + Monaco + Konva + Mermaid / ACP + Claude SDK | #1, #3, #5, #8 | **Low-Star (`400★`), Rewrite Pending** | Reference-Only |
| [`openma-ai/open-managed-agents`](https://github.com/openma-ai/open-managed-agents) | 399 | 72 | 2026-12-17 | Apache-2.0 | Self-Hostable Session/Recovery Execution Plane | TS + Drizzle + Pluggable Queue/Storage / Any harness & sandbox | #1, #2, #8 | **Low-Star (`399★`), Infra** | Reference-Only |
| [`timwuhaotian/the-pair`](https://github.com/timwuhaotian/the-pair) | 379 | 34 | 2026-11-26 | Apache-2.0 | Read-Only Mentor + Executor Cross-Check App | Tauri 2 + Rust + React / Multi-LLM dual-agent review | #3, #8 | **Low-Star (`379★`), Indie** | **Strong** |
| [`madebyzan/knovum`](https://github.com/madebyzan/knovum) | 229 | 18 | 2026-12-18 | MIT | Local-First Visual Knowledge Workspace + ACP | Tauri 2 + Rust + Vue + TipTap + ELKjs Mermaid / **ACP** | #1, #5, #6, #8 | **Low-Star (`229★`), Indie** | **Must** |
| [`icesword0760/matou`](https://github.com/icesword0760/matou) | 205 | 3 | 2026-12-12 | GPL-3.0 | Native GPUI Workbench w/ Fork DAG & KV-Cache | Rust + GPUI + `libghostty-vt` / Claude, Codex, Antigravity, DSH | #1, #3, #4, #6 | **Low-Star (`205★`), Indie** | **Must** |
| [`EveningStudy/verre`](https://github.com/EveningStudy/verre) | 196 | 23 | 2026-12-18 | MIT | ~14 MB Rust Core Daemon + ACP v2 Child Links | Rust (`axum` + SQLite FTS5) + thin Tauri / Claude, Codex, **ACP v2** | #1, #2, #3, #8 | **Low-Star (`196★`), Indie** | **Must** |
| [`os-factory/har`](https://github.com/os-factory/har) | 154 | 19 | 2026-12-18 | Apache-2.0 | Deterministic Verification & Proof Harness | TS / Worktrees + `Factory Commits` Git proofs + OTel | #2, #7, #8 | **Low-Star (`154★`), Indie** | **Strong** |
| [`EvanZhang008/open-walnut`](https://github.com/EvanZhang008/open-walnut) | 139 | 13 | 2026-12-19 | MIT | SSH-Drop-Resilient Web Console + Event Bus | TS + React + TipTap + FTS5 / ACP + Claude SDK + Hooks | #1, #2, #3, #6, #8 | **Low-Star (`139★`), Indie** | **Strong** |
| [`langgenius/mosoo-agent-driver`](https://github.com/langgenius/mosoo-agent-driver) | 80 | 13 | 2026-12-07 | Apache-2.0 | Runtime-Neutral Multi-Protocol Agent Driver | TS (`@mosoo/agent-driver`) / Claude SDK, Codex app-server, **ACP**, Pi RPC | #1, #8 | **Low-Star (`80★`), Library** | **Strong** |
| [`nodelike/sikemux`](https://github.com/nodelike/sikemux) | 77 | 13 | 2026-12-17 | MIT | ~32 MB Rust/GPUI Multi-Agent Factory | Rust + GPUI + headless server + iOS/Android / ACP, worktrees | #1, #3, #5, #8 | **Low-Star (`77★`), Indie** | Reference-Only |
| [`zvzuola/acp-components`](https://github.com/zvzuola/acp-components) | 70 | 10 | 2026-12-04 | MIT | Production ACP v1/v2 React Workbench UI Kit | TS + React + Zustand (`WorkbenchShell`) / **ACP v1 & v2** | #1, #3, #5, #8 | **Low-Star (`70★`), UI Lib** | **Strong** |
| [`marimo-team/use-acp`](https://github.com/marimo-team/use-acp) | 68 | 10 | 2026-12-17 | Apache-2.0 | Official Marimo React Hooks for ACP over WS | TS + React + Zustand / `@agentclientprotocol/sdk` | #1, #8 | **Low-Star (`68★`), Lib** | **Strong** |
| [`Threadlines/threadlines`](https://github.com/Threadlines/threadlines) | 65 | 6 | 2026-12-18 | MIT | Multi-Agent Single-Thread Desktop ADE | TS Desktop / Multiple ACP agents sharing one thread + browser/git | #1, #3, #5 | **Low-Star (`65★`), Indie** | Reference-Only |
| [`smagnuso/hydra-acp`](https://github.com/smagnuso/hydra-acp) | 58 | 6 | 2026-12-17 | MIT | Multi-Client Live ACP Session Daemon | TS (Fastify + WS) / Shares live ACP sessions across TUI/IDE/Web | #1, #2, #3, #8 | **Low-Star (`58★`), Daemon** | **Strong** |
| [`SuperagenticAI/rlm-code`](https://github.com/SuperagenticAI/rlm-code) | 54 | 6 | 2026-12-16 | Apache-2.0 | Recursive LM & ACP Agent Research Playground | Python REPL + Benchmarks / ACP | #1, #2 | **Low-Star (`54★`), Research** | Reference-Only |
| [`GarrickZ2/grove`](https://github.com/GarrickZ2/grove) | 50 | 11 | 2026-12-18 | MIT | Context Harness w/ Self-Organizing Project Memory | Rust (`grove-rs`) + Tauri + Web + Extension + iOS / **ACP**, MCP, worktrees | #1, #3, #5, #6, #7, #8 | **Low-Star (`50★`), Indie Gem** | **Must** |
| [`firekern/zusia`](https://github.com/firekern/zusia) | 46 | 10 | 2026-12-15 | MIT | Zotero ACP Study Buddy (KaTeX, Theorems, `\ref`) | JS/TS Zotero plugin + KaTeX / **ACP** + Ollama | #1, #4, #5, #6 | **Low-Star (`46★`), Research Gem** | **Strong** |
| [`al3x4kov/teleharness`](https://github.com/al3x4kov/teleharness) | 44 | 19 | 2026-12-15 | MIT | Self-Hosted PWA w/ Adversarial Verify & Firewall | Preact + Web PTY + Temporal + OS Sandbox / ACP + CLI | #1, #2, #3, #7, #8 | **Low-Star (`44★`), Indie** | Reference-Only |
| [`wiki3-ai/agent-client-kernel`](https://github.com/wiki3-ai/agent-client-kernel) | 37 | 3 | 2026-05-16 | BSD-3-Clause | Zed ACP Jupyter Kernel | Python / Jupyter Kernel speaking **ACP** | #1, #5 | **Low-Star (`37★`), Research** | Reference-Only |
| [`a0s/agent-monitor`](https://github.com/a0s/agent-monitor) | 35 | 2 | 2026-11-12 | MIT | Live Worktree & Subagent Tree Viewer | CLI/TUI live session & teammate tree monitor (Codex/Claude) | #3 | **Low-Star (`35★`), Indie** | Skip |
| [`hotic/acpira`](https://github.com/hotic/acpira) | 28 | 3 | 2026-12-17 | MIT | Self-Extending Multi-Frontend Rust ACP Workbench | Rust core + Desktop + **VS Code/Cursor/IntelliJ** + Mobile / **ACP**, SSH, `@name` delegation | #1, #2, #3, #5, #8 | **Low-Star (`28★`), Indie Gem** | **Must** |
| [`plurnk/plurnk`](https://github.com/plurnk/plurnk) (+ `plurnk-web`) | 17 / 0 | 0 / 0 | 2026-12-17 | MIT | Persistent Non-Compacted ACPv2/MCP Daemon | TS + SQLite (`plurnk-service`) + Tree-sitter/XPath/JSONPath / **ACP v2**, MCP | #1, #4, #6, #8 | **Low-Star (`17★`), Indie Gem** | **Strong** |
| [`thrashr888/alchemy`](https://github.com/thrashr888/alchemy) | 14 | 0 | 2026-11-16 | MPL-2.0 | Local-First NotebookLM Research Workspace + ACP | Tauri 2 + Rust + TipTap + Eraser diagrams / Headless multi-CLI + ACP + Ollama | #1, #5, #6 | **Low-Star (`14★`), Research** | Reference-Only |
| [`gerdr-dev/gerdr`](https://github.com/gerdr-dev/gerdr) | 12 | 4 | 2026-12-18 | MIT | Agent-Modifiable Split-Pane ACP Window | Go + Desktop/Mobile / ACP splits where agents start & message other sessions | #1, #3, #8 | **Low-Star (`12★`), Indie** | Reference-Only |
| [`aaen-studios/loom`](https://github.com/aaen-studios/loom) | 11 | 3 | 2026-12-15 | MIT | Generative Interactive Charts/Tables ACP Client | Rust (`Calx` server) + Desktop + iOS / **ACP** returning live charts/tables/tools | #1, #5, #6 | **Low-Star (`11★`), Indie Gem** | **Strong** |
| [`Kagura-0001/lucid`](https://github.com/Kagura-0001/lucid) | 2 | 2 | 2026-11-24 | MIT | Zero-Dep SSH/Tmux Swarm & ACP Subagent TUI | Pure Node.js (`>=20`) / **ACP** + SSH/tmux + tmux-free `lucid bg` | #1, #2, #3 | **Low-Star (`2★`), Indie** | Reference-Only |
| [`00wz/DesktopAssistant`](https://github.com/00wz/DesktopAssistant) | 2 | 1 | 2026-08-21 | MIT | Branching-Chat + Recursive Sub-Agent Tree App | .NET 9 + Avalonia + Semantic Kernel / MCP + native conversation forking | #3, #4 | **Low-Star (`2★`), Indie** | Skip |
| [`MiaAI-Lab/m3code`](https://github.com/MiaAI-Lab/m3code) | 533 | 43 | 2026-12-18 | MIT | Zero-Telemetry Fork of `pingdotgg/t3code` | TS + Electron/Web / ACP, worktrees (all telemetry pipelines deleted) | #1, #2, #3, #5, #8 | **Active Fork** (`t3code`) | **Must** *(paired w/ `t3code`)* |
| [`who10086/claudia-global`](https://github.com/who10086/claudia-global) | 515 | 27 | 2026-10-03 | AGPL-3.0 | 12-Language Community Fork of `opcode`/`claudia` | Tauri 2 + Rust + React / Claude Code CLI, MCP | #3, #5 | **Active Fork** (`opcode`) | Skip |
| [`lili-luo/dsh-plugin-bundle`](https://github.com/lili-luo/dsh-plugin-bundle) | 373 | 45 | 2026-12-18 | MIT | DeepSeek Harness Out-of-Tree Plugin Bundle | TS (`pnpm-workspace`) / Cordis plugins for ACP providers & token analytics | #1, #8 | **Low-Star (`373★`), DSH Ecosystem** | Reference-Only |
| [`OpenCortexIDE/cortexide`](https://github.com/OpenCortexIDE/cortexide) | 184 | 37 | 2026-07-23 | MIT | Active Community Fork of Legacy Void VS Code | VS Code fork (Electron/TS) + Dev Tunnels SSH + MCP + Sandbox | #1, #2, #5, #8 | **Low-Star (`184★`), Active Fork** (`void`) | Reference-Only |
| [`dexloom/vibe-kanban-indie`](https://github.com/dexloom/vibe-kanban-indie) | 75 | 15 | 2026-08-18 | Apache-2.0 | Solo-Dev Local-First Fork of `vibe-kanban` | Rust (`crates/tui`, `crates/telegram-bridge`) + React / Local SQLite | #1, #3, #8 | **Low-Star (`75★`), Active Fork** (`vibe-kanban`) | Reference-Only |
| [`tryemerge/vibe-factory`](https://github.com/tryemerge/vibe-factory) | 65 | 2 | 2025-12-29 | Apache-2.0 | Community Fork of `vibe-kanban` | Rust + React / Kanban worktree orchestrator | #1, #3 | **Low-Star (`65★`), Fork** (`vibe-kanban`) | Skip |
| [`pi-is314/opencode-acp-client`](https://github.com/pi-is314/opencode-acp-client) | 7 | 2 | 2026-12-18 | Apache-2.0 | OpenCode v2 TUI → Any ACP Agent Bridge | TS (`@opencode/client`, `@agentclientprotocol/sdk`, Effect) | #1, #8 | **Low-Star (`7★`), OpenCode Bridge** | Reference-Only |
| [`jdormit/opencode-web`](https://github.com/jdormit/opencode-web) | 4 | 1 | 2026-11-24 | MIT | Mobile-First TanStack Start Web UI for OpenCode | TS (TanStack Start) / OpenCode server API | #1, #5 | **Low-Star (`4★`), OpenCode Client** | Skip |

---

### Cluster 4 Detailed Entries

#### 4.1 Context Harnesses, Knowledge Canvases, Research Notebooks & Multimedia ACP Gems (`<500★`)

##### `GarrickZ2/grove` *(Standout Low-Star Gem!)*
- **Repo:** [`GarrickZ2/grove`](https://github.com/GarrickZ2/grove)
- **Stars / Forks / Last Push / License:** 50★ / 11 forks / 2026-12-18 / MIT
- **Category / Archetype:** Context-First Multi-Agent Harness with Self-Organizing Project Memory
- **Tech Stack & Agent Protocol:** Rust core (`grove-rs`) + Tauri desktop + `grove-web/` + `grove-extension/` + `grove-ios/`; **ACP** + MCP + Git worktrees + plugin guide (`docs/plugin-development.md`).
- **Features Touched (#1–#8):** #1 (ACP layer for Claude Code, Codex, Gemini, Cursor), #3 (parallel worktrees + Dashboard *"Needs you"* attention inbox + *In flight* diff list + Agent Graph), #5 (Studio, Shared Assets, sketches), #6 (**Project Memory**: *"agents leave notes, an organizer merges them into linked memories"* — direct prior art for continuously reorganized logical knowledge!), #7 (structured `commit → rebase → merge → archive` lifecycle), #8 (MIT, explicit plugin system).
- **What's Unique / Worth Studying in Source Code:** Reframes the harness triad from `human ⇄ chat ⇄ agent` to **`human ⇄ context ⇄ agent`** across four explicit primitives (**Capture → Organize → Inject → Negotiate**). The **Organizer** mechanism that continuously merges scattered agent notes into linked, reusable Project Memory is remarkably close to our Feature #6 vision — and it ships across Rust/Tauri, web, editor extension, and mobile under MIT!
- **Low-Star / Fork Signal:** Only **50★**, actively pushed `2026-12-18` — massive sleeper gem!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Rare MIT Rust/Tauri+Web+Extension architecture implementing self-organizing Project Memory, explicit context inspection, and ACP worktrees.

##### `madebyzan/knovum` *(Standout Low-Star Gem!)*
- **Repo:** [`madebyzan/knovum`](https://github.com/madebyzan/knovum)
- **Stars / Forks / Last Push / License:** 229★ / 18 forks / 2026-12-18 / MIT
- **Category / Archetype:** Local-First AI Research Knowledge Workspace + Infinite Canvas + ACP Client
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust workspace (`crates/inference-contracts`, `crates/inference-worker`, `crates/media-libraries`) + Vue (`@tiptap/*`, `@mermaid-js/layout-elk`, `@tanstack/vue-virtual`); official **ACP client** + local OCR/transcription/search + cloud BYOK.
- **Features Touched (#1–#8):** #1 (runs installed coding agents as an ACP client + local/cloud models), #5 (PDFs, notes, webpages, Office docs, recordings, images, code in one local workspace), #6 (**Infinite visual canvas**, connection discovery, `@mermaid-js/layout-elk` graph layout, **strict citation trails back to exact source passage, PDF page, or timestamp**), #8 (MIT, clean Rust crate separation + `DESIGN.md`).
- **What's Unique / Worth Studying in Source Code:** One of the very few MIT desktop apps combining **visual infinite-canvas knowledge organization + exact source-passage/PDF-page provenance citations + ACP coding-agent integration** in a zero-cloud local-first Rust/Tauri shell.
- **Low-Star / Fork Signal:** **229★** MIT indie research workspace, pushed `2026-12-18`.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Direct source-code reference for combining infinite-canvas research sensemaking, ELK layout, exact source citations, and an ACP client under MIT.

##### `firekern/zusia` *(Standout Theoretical-Physics / Math Literature Gem!)*
- **Repo:** [`firekern/zusia`](https://github.com/firekern/zusia)
- **Stars / Forks / Last Push / License:** 46★ / 10 forks / 2026-12-15 / MIT
- **Category / Archetype:** Zotero-Embedded ACP Research Study Panel (LaTeX, Numbered Theorems & Diagrams)
- **Tech Stack & Agent Protocol:** JavaScript/TypeScript Zotero plugin + KaTeX; native **ACP client** driving Claude Code, Codex, Antigravity, or local Ollama alongside the open PDF paper.
- **Features Touched (#1–#8):** #1 (ACP + local Ollama, zero extra API keys), #4 (persistent side-chat panel anchored right beside the active paper PDF), #5 (**"LaTeX made for the model"**: KaTeX math, numbered Definition/Lemma/Theorem boxes where every `\ref` is a clickable link with a **Back** jump, plus inline rendered drawings!), #6 (theorem cross-reference linking & literature grounding — directly addressing Workstream 01 Feature #8d!).
- **What's Unique / Worth Studying in Source Code:** Purpose-built for mathematical/theoretical paper reading: its numbered Theorem/Lemma/Definition renderer with bidirectional `\ref` navigation and inline figure rendering inside an ACP chat pane is directly borrowable for our derivations & literature panel.
- **Low-Star / Fork Signal:** Only **46★**, MIT, pushed `2026-12-15`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Borrow its KaTeX + numbered Theorem/Lemma + clickable `\ref` back-link renderer and Zotero ACP bridge for physics literature/derivation UX.

##### `aaen-studios/loom` *(Standout Generative Scientific UI Gem!)*
- **Repo:** [`aaen-studios/loom`](https://github.com/aaen-studios/loom)
- **Stars / Forks / Last Push / License:** 11★ / 3 forks / 2026-12-15 / MIT
- **Category / Archetype:** Generative Interactive-View ACP Client (Charts, Tables & Calculators in Chat)
- **Tech Stack & Agent Protocol:** Rust (`Calx` self-hosted server + `core/` + `desktop/` + iOS); **ACP** client for Claude Code, Codex, and custom agents.
- **Features Touched (#1–#8):** #1 (ACP), #5 (**"Views in the chat"**: agents return live interactive charts, tables, forms, dashboards, checklists, and runnable calculators drawn natively inside chat turns instead of walls of text!), #6 (interactive micro-dashboards per research answer).
- **What's Unique / Worth Studying in Source Code:** Solves the exact "wall-of-text" problem for computational physics run summaries — inspect how `Calx` schemas let an ACP agent emit interactive observable charts, parameter tables, and small calculators directly inside the conversation stream.
- **Low-Star / Fork Signal:** Only **11★**, MIT, pushed `2026-12-15`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its ACP-to-interactive-chart/table view protocol for Physics Run Cards and interactive observable inspection (#2/#5).

##### `thrashr888/alchemy`
- **Repo:** [`thrashr888/alchemy`](https://github.com/thrashr888/alchemy)
- **Stars / Forks / Last Push / License:** 14★ / 0 forks / 2026-11-16 / MPL-2.0
- **Category / Archetype:** Local-First NotebookLM-Style Research Notebook Driving Coding CLIs
- **Tech Stack & Agent Protocol:** Tauri 2 + Rust + React (`@tiptap/*`, `@eraserlabs/diagrams`); drives Apple on-device models, Ollama/vLLM, AND headless CLI subscriptions (Claude Code, Codex, Gemini CLI, OpenCode, Hermes, Pi) + ACP + MCP.
- **Features Touched (#1–#8):** #1 (`docs/RFC-inference-providers.md` unifying on-device, Ollama, and headless coding CLIs), #5 (cited source notebook + TipTap + Eraser diagram rendering), #6 (source-grounded document synthesis).
- **What's Unique / Worth Studying in Source Code:** `docs/RFC-inference-providers.md` cleanly documents unifying local inference with headless CLI subscription drivers inside a Tauri 2 research notebook.
- **Low-Star / Fork Signal:** Only **14★**, active indie research tool.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean inference-provider RFC and source-cited research UX; `knovum` is MIT and broader.

##### `blueberrycongee/termcanvas` *(Archived Spatial Canvas Reference)*
- **Repo:** [`blueberrycongee/termcanvas`](https://github.com/blueberrycongee/termcanvas)
- **Stars / Forks / Last Push / License:** 422★ / 36 forks / 2026-05-31 / MIT (**ARCHIVED**)
- **Category / Archetype:** Infinite Spatial Canvas for Project → Worktree → Terminal Hierarchies
- **Tech Stack & Agent Protocol:** Electron + React + **`@xyflow/react` (React Flow)** + `@wterm/ghostty` + `@monaco-editor/react` + `@xterm/addon-image` (inline terminal images!).
- **Features Touched (#1–#8):** #3 (visual **Project → Worktree → Terminal** canvas with auto-detected worktrees), #5 (Monaco + Ghostty web terminal + inline terminal image support), #6 (spatial zoom-in/zoom-out overview on React Flow).
- **What's Unique / Worth Studying in Source Code:** Shows how to embed live high-FPS terminals and Monaco editors *directly inside `@xyflow/react` nodes* — a notoriously tricky React Flow performance challenge directly relevant to embedding live Run Cards and terminals in a spatial research canvas.
- **Low-Star / Fork Signal:** **422★**, MIT, archived May 2026.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Inspect its React Flow + embedded Ghostty/Monaco node rendering tricks if building interactive spatial canvas nodes.

##### `wiki3-ai/agent-client-kernel` & `SuperagenticAI/rlm-code`
- **Repos:**
  - [`wiki3-ai/agent-client-kernel`](https://github.com/wiki3-ai/agent-client-kernel): 37★ / 3 forks / 2026-05-16 / BSD-3-Clause — Turns any ACP coding agent (`codex-acp`, etc.) into a **native Jupyter Kernel** so notebook cells directly converse with and execute via ACP (#1, #5).
  - [`SuperagenticAI/rlm-code`](https://github.com/SuperagenticAI/rlm-code): 54★ / 6 forks / 2026-12-16 / Apache-2.0 — Python research playground implementing Recursive Language Model (RLM) REPL loops + benchmarking + ACP client connectivity (#1, #2).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Niche Python/Jupyter ACP bridges worth bookmarking for notebook workflows.

---

#### 4.2 Local Core Daemons, Multi-Machine SSH & ACP v2 Subagent Pioneers (`<500★`)

##### `EveningStudy/verre` *(Standout Low-Star Architecture Gem!)*
- **Repo:** [`EveningStudy/verre`](https://github.com/EveningStudy/verre)
- **Stars / Forks / Last Push / License:** 196★ / 23 forks / 2026-12-18 / MIT
- **Category / Archetype:** ~14 MB Rust Core Daemon + Thin Tauri/Web UI with ACP v2 Child Session Links
- **Tech Stack & Agent Protocol:** Pure Rust workspace (`verre-core`: `axum` + embedded UI + single WebSocket + SQLite WAL/FTS5) + ultra-thin Tauri shell (`apps/desktop/src-tauri`); adapters for `claude -p (stream-json)`, `codex app-server`, and **20+ ACP agents** over stdio JSON-lines with OS job-object/process-group isolation.
- **Features Touched (#1–#8):** #1 (22 built-in coding agents + custom ACP, read-only readers of each agent's own native history store!), #2 (identical UI in desktop shell & remote HTTPS browser/phone via `verre serve`), #3 (**`links`: parent/child sessions across agents**, raw JSON wire logs, OS process-group clean teardown preventing orphan processes!), #8 (MIT, exemplary `docs/ARCHITECTURE.md`).
- **What's Unique / Worth Studying in Source Code:** Textbook implementation of the **Local Core Daemon + Dual/Web Frontend** pattern in ~14 MB of MIT Rust: (a) read-only history ingestion of each CLI's native store without injecting brittle shims ("zero injection"), (b) WAL-writer + separate read-only SQLite FTS5 index, (c) OS process-group/job-object child process trees eliminating orphan zombies, and (d) explicit cross-agent parent/child session linking!
- **Low-Star / Fork Signal:** **196★**, MIT, pushed `2026-12-18`.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Cleanest MIT Rust core-daemon architecture (`verre-core`) for multi-harness adapters, child-session linking, FTS5 indexing, and orphan-proof process trees.

##### `hotic/acpira` *(Standout Low-Star Dual-Frontend Gem!)*
- **Repo:** [`hotic/acpira`](https://github.com/hotic/acpira)
- **Stars / Forks / Last Push / License:** 28★ / 3 forks / 2026-12-17 / MIT
- **Category / Archetype:** Self-Extending Multi-Frontend Rust ACP Workbench (Desktop + VS Code + Cursor + IntelliJ + Mobile)
- **Tech Stack & Agent Protocol:** Rust core (`rust/`) + TypeScript monorepo (`apps/`, `packages/`); **single Rust ACP engine** driving native desktop (system WebView), **VS Code/Cursor extension**, **IntelliJ plugin**, and mobile apps; built-in SSH folder opening + native BYOK agent alongside Claude Code & Codex.
- **Features Touched (#1–#8):** #1 (ACP + built-in BYOK agent + shared Skills/MCP/Hooks), #2 (**Remote SSH built in**: open folders on SSH hosts directly from the desktop app), #3 (cross-agent `@name` delegation inside a running turn + Team mode + live mid-turn steering + **context-window composition inspector**!), #5 (native VS Code/Cursor/IntelliJ extensions sharing the exact same engine!), #8 (**MIT + hot-pluggable self-extending folder plugins** adding tools, hooks, MCP servers, UI panels, or agents — with human approval & rollback!).
- **What's Unique / Worth Studying in Source Code:** Literally implements Workstream 03's **"Local Research Core Daemon + Dual Frontend (Standalone App + VS Code Companion)"** *plus* SSH, `@name` cross-agent delegation, context-window auditing, and hot-pluggable UI-panel plugins — all in 28★ MIT Rust+TS!
- **Low-Star / Fork Signal:** Only **28★**, MIT, actively pushed `2026-12-17` — extraordinary architectural match!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Must-audit source code for how one Rust ACP core cleanly drives both a standalone desktop workbench AND VS Code/Cursor extensions with hot-pluggable UI panels and SSH.

##### `LumaryLabsLLC/muxin`
- **Repo:** [`LumaryLabsLLC/muxin`](https://github.com/LumaryLabsLLC/muxin)
- **Stars / Forks / Last Push / License:** 492★ / 68 forks / 2026-12-14 / Apache-2.0
- **Category / Archetype:** Multi-Machine Remote Agent, Files, Logs & Container Hub
- **Tech Stack & Agent Protocol:** Pure Rust + GPUI (`agent/`, `share-server/`, `skills/`, `src/`); connects Mac Studio, Linux boxes, and Windows machines into one hub running 12+ CLI agents, remote files/logs, isolated pause/resume container "Boxes", and an **MCP server** so agents can drive your machine fleet.
- **Features Touched (#1–#8):** #1 (12+ CLI agents + MCP server), #2 (**multi-machine persistent terminals, logs, files, and pause/resume container Boxes** across personal Linux/HPC workstations), #3 (parallel agent sessions surviving app close), #5 (remote file & log inspection), #8 (Apache-2.0).
- **What's Unique / Worth Studying in Source Code:** Built specifically for researchers/devs who own multiple physical machines (e.g., laptop + lab Linux GPU/CPU workstation + cluster jump host) and want persistent sessions, files, logs, and containers unified in one Apache-2.0 Rust hub.
- **Low-Star / Fork Signal:** **492★**, Apache-2.0, active indie Rust project.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Prime Apache-2.0 reference for multi-machine agent/log/file unification and pause/resume remote Boxes (#2).

##### `EvanZhang008/open-walnut`
- **Repo:** [`EvanZhang008/open-walnut`](https://github.com/EvanZhang008/open-walnut)
- **Stars / Forks / Last Push / License:** 139★ / 13 forks / 2026-12-19 / MIT
- **Category / Archetype:** SSH-Resilient Event-Bus Agent Web Console (Laptop + Remote Dev Boxes + Notes/Memory)
- **Tech Stack & Agent Protocol:** TypeScript + React SPA + TipTap + SQLite FTS5 + `@agentclientprotocol/sdk` + `@agentclientprotocol/codex-acp` + `@anthropic-ai/claude-agent-sdk` + MCP server; event-bus driven architecture (`ARCHITECTURE.md`) wired to Claude Code hooks (`on-stop`, `on-compact`) and cron jobs.
- **Features Touched (#1–#8):** #1 (ACP + Claude SDK + Codex ACP + MCP), #2 (**sessions survive SSH disconnects without `tmux`** across laptop & remote Linux dev boxes!), #3 (event-bus pub/sub + Subagent Runner + per-session diffs), #6 (tasks, TipTap notes, and FTS5 searchable memory system), #8 (MIT, crystal-clear `ARCHITECTURE.md`).
- **What's Unique / Worth Studying in Source Code:** Solves SSH-drop resilience cleanly without requiring users to wrangle `tmux`, and uses a clean **Hook → Event Bus → Subagent Runner / Core Memory** architecture documented right in `ARCHITECTURE.md`.
- **Low-Star / Fork Signal:** **139★**, MIT, pushed `2026-12-19`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its tmux-free SSH-drop-resilient remote session runner and hook-driven Event Bus (`ARCHITECTURE.md`).

##### `smagnuso/hydra-acp`
- **Repo:** [`smagnuso/hydra-acp`](https://github.com/smagnuso/hydra-acp)
- **Stars / Forks / Last Push / License:** 58★ / 6 forks / 2026-12-17 / MIT
- **Category / Archetype:** Multi-Client Shared Live ACP Session Daemon
- **Tech Stack & Agent Protocol:** TypeScript (`Fastify` + `@fastify/websocket` + MCP + `PROTOCOL.md`); single daemon owns ACP coding agent subprocesses and multiplexes live sessions across terminals, editors, and web browsers simultaneously.
- **Features Touched (#1–#8):** #1 (ACP), #2 (persistent daemon decoupled from client disconnects), #3 (multiple simultaneous observers/controllers on one live agent session), #8 (MIT, compact `PROTOCOL.md`).
- **What's Unique / Worth Studying in Source Code:** Cleanest minimal MIT blueprint for **multi-frontend multiplexing over one live ACP daemon** — start an agent in a terminal or VS Code, watch and steer the exact same live turn in the standalone web UI simultaneously.
- **Low-Star / Fork Signal:** **58★**, MIT, pushed `2026-12-17`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Compact MIT blueprint for the shared daemon multiplexing layer in a Dual-Frontend architecture.

##### `plurnk/plurnk` & `plurnk/plurnk-web`
- **Repo:** [`plurnk/plurnk`](https://github.com/plurnk/plurnk) (17★) & [`plurnk/plurnk-web`](https://github.com/plurnk/plurnk-web) (0★)
- **Stars / Forks / Last Push / License:** 17★ / 0 forks / 2026-12-17 / MIT
- **Category / Archetype:** Persistent Non-Compacted ACPv2/MCP "Agentic VM" Daemon + TUI/Web Clients
- **Tech Stack & Agent Protocol:** TypeScript (`plurnk-service` daemon + SQLite + `@agentclientprotocol/sdk` + `@plurnk/plurnk-acp` + `SPEC.md` + `conformance/`); exposes persistent workspaces over `/mcp` and `/acp` (ACPv2).
- **Features Touched (#1–#8):** #1 (ACPv2 + MCP daemon), #4 (**"Perpetual Context"**: rejects lossy compaction in favor of explicit, model-curated context trees/views!), #6 (auto-indexes repo for bulk regex/XPath/JSONPath/tree-sitter queries), #8 (MIT, full `SPEC.md` + conformance suite).
- **What's Unique / Worth Studying in Source Code:** Directly tackles long-horizon scientific research context rot — instead of destructive auto-compaction (which wipes subtle sign conventions or numerical tolerances), `plurnk` models persistent workspaces where context is explicitly curated and queried over ACPv2.
- **Low-Star / Fork Signal:** **17★**, MIT, pushed `2026-12-17`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study `SPEC.md` and its non-compacted "Perpetual Context" ACPv2 daemon model (#4/#6).

##### `openma-ai/open-managed-agents` & `Kagura-0001/lucid`
- **Repos:**
  - [`openma-ai/open-managed-agents`](https://github.com/openma-ai/open-managed-agents): 399★ / 72 forks / 2026-12-17 / Apache-2.0 — Self-hostable TypeScript/Drizzle session execution & crash-recovery plane (`DUAL_TABLE_DESIGN.md`) supporting pluggable DB, queue, object storage, and any harness/sandbox (#1, #2, #8). **Priority: `Reference-Only`**.
  - [`Kagura-0001/lucid`](https://github.com/Kagura-0001/lucid): 2★ / 2 forks / 2026-11-24 / MIT — Zero-dependency pure Node.js ACP TUI explicitly built for **SSH, tmux, and Swarm subagent progress** (`docs/tips.md`: "SSH, tmux & Swarm"), with tmux-free background sessions (`lucid bg`) and quiet collapsed read-only tool timelines (#1, #2, #3). **Priority: `Reference-Only`**.

---

#### 4.3 Indie Workbenches, Fork DAGs, Verification Harnesses & Drop-In ACP Libraries (`<500★`)

##### `icesword0760/matou` *(Standout Low-Star Fork-DAG & KV-Cache Gem!)*
- **Repo:** [`icesword0760/matou`](https://github.com/icesword0760/matou)
- **Stars / Forks / Last Push / License:** 205★ / 3 forks / 2026-12-12 / GPL-3.0
- **Category / Archetype:** Native Rust/GPUI Multi-Agent Workbench with Fork DAG & KV-Cache Optimizer
- **Tech Stack & Agent Protocol:** Pure Rust + **GPUI** + **`libghostty-vt`** (zero Node.js runtime); runs Claude Code, Codex, Antigravity, DeepSeek Harness, and shells side by side in a **Workspace → Task → Canvas → Session Card** hierarchy.
- **Features Touched (#1–#8):** #1 (multi-harness + live model/provider hot-swap), #3 (built-in zero-config agent dispatch + unified HUD + kanban + Git worktrees), #4 (**Fork DAG** showing exact branching lineage of every session + **Zero-MCP Context & KV-Cache Optimizer**!), #6 (spatial Canvas of Session Cards).
- **What's Unique / Worth Studying in Source Code:** Almost eerily aligned with Workstream 03's technical spec for #4: implements an explicit **Fork DAG** across agent sessions, live context-budget HUD, and a **KV-cache context optimizer** so branching/parallel sessions don't blow prompt-cache hit rates.
- **Low-Star / Fork Signal:** **205★**, GPL-3.0, active indie Rust/GPUI app.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its Fork DAG data model, Workspace→Task→Canvas→Card hierarchy, and KV-cache context optimizer (GPL-3.0 means study/adapt concepts rather than copy verbatim into MIT code).

##### `os-factory/har` & `timwuhaotian/the-pair` *(Verification Harness Gems!)*
- **Repos:**
  - [`os-factory/har`](https://github.com/os-factory/har): 154★ / 19 forks / 2026-12-18 / Apache-2.0 — **"The open verification harness for agentic engineering."** TypeScript CLI/MCP wrapping isolated worktrees + deterministic verification gates + **`Factory Commits`** verifiable proofs recorded in Git + standard OpenTelemetry traces (#2, #7, #8). **Priority: `Strong`** — Direct blueprint for cryptographic/Git-anchored physics verification contracts (#8a)!
  - [`timwuhaotian/the-pair`](https://github.com/timwuhaotian/the-pair): 379★ / 34 forks / 2026-11-26 / Apache-2.0 — Rust + Tauri 2 desktop app pairing a strictly **read-only Mentor** (plans & reviews) against a write-enabled **Executor** across any LLM (Claude, GPT, Gemini, Ollama) so mistakes are caught before landing (#3, #8). **Priority: `Strong`** — Clean Apache-2.0 Tauri pattern for role-separated adversarial physics review (Derivation/Solver Executor vs. Read-Only Physics Auditor).

##### Drop-In MIT/Apache-2.0 ACP Building Blocks: `langgenius/mosoo-agent-driver`, `zvzuola/acp-components` & `marimo-team/use-acp`
- **`langgenius/mosoo-agent-driver`** (`80★` / 13 forks / 2026-12-07 / Apache-2.0, TS): Runtime-neutral `@mosoo/agent-driver` Driver Kernel unifying **Claude Agent SDK, Codex app-server, ACP, and Pi RPC** behind one normalized command/event interface for sandboxed sessions (#1, #8). **Priority: `Strong`** — Could save months of adapter boilerplate!
- **`zvzuola/acp-components`** (`70★` / 10 forks / 2026-12-04 / MIT, TS + React + Zustand): Production-ready MIT UI component kit (`@acp-components/core` + `@acp-components/react` + `WorkbenchShell`) supporting **both ACP v1 and v2**, with multi-session orchestration, tool calls, permissions, plans, file trees, diffs, and Tauri/Electron/Web transports (#1, #3, #5, #8). **Priority: `Strong`** — Highest-leverage drop-in React UI kit if composing a custom physics workbench!
- **`marimo-team/use-acp`** (`68★` / 10 forks / 2026-12-17 / Apache-2.0, TS + React + Zustand): Official Marimo team React hooks (`useAcpClient`) managing ACP over WebSockets with reactive notification timelines and permission dialogs (#1, #8). **Priority: `Strong`** — Clean, battle-tested WebSocket ACP hook layer maintained by the Marimo scientific computing team.

##### Other Verified `<500★` Indie Workbenches (`Reference-Only` / `Skip`)
- **`Intelligent-Internet/zenith`** (`427★` / 61 forks / 2026-09-06 / Apache-2.0, Python + `Technical_Report.pdf`): Multi-day/multi-week continuous-improvement harness targeting *premature completion* via an orchestrator that spawns workers/testers, registers skills, and replans over MCP/ACP. **Priority: `Reference-Only`** (read technical report for long-horizon loop design).
- **`OpenSource03/harnss`** (`400★` / 43 forks / 2026-12-17 / MIT, Electron + Monaco + Konva + Mermaid + ACP + Claude SDK): Rich side-by-side ACP desktop workbench, currently carrying a README caution that a major rewrite is pending. **Priority: `Reference-Only`**.
- **`nodelike/sikemux`** (`77★` / 13 forks / 2026-12-17 / MIT, Rust/GPUI + headless server + iOS/Android): ~32 MB GPUI desktop app giving each chat its own terminals, browser tabs, and optional Git worktree over ACP. **Priority: `Reference-Only`**.
- **`Threadlines/threadlines`** (`65★` / 6 forks / 2026-12-18 / MIT, TS Desktop): Lets **multiple heterogeneous ACP agents share a single conversation thread** alongside browser, terminal, and Git. **Priority: `Reference-Only`** (interesting shared-thread UX).
- **`al3x4kov/teleharness`** (`44★` / 19 forks / 2026-12-15 / MIT, Preact + Web PTY + Temporal + OS Sandbox): Self-hosted web/PWA packing a **Skill & MCP Firewall + Taint Mode**, **Adversarial Cross-Model Verification**, and self-healing Temporal pipelines. **Priority: `Reference-Only`** (inspect adversarial verification & MCP firewall).
- **`gerdr-dev/gerdr`** (`12★` / 4 forks / 2026-12-18 / MIT, Go + Desktop/Mobile): Split-pane ACP workspace where agents can spawn and message other panes, approvals surface as cards, and the UI itself is agent-modifiable. **Priority: `Reference-Only`**.
- **`a0s/agent-monitor`** (`35★` / 2 forks / 2026-11-12 / MIT): Lightweight live tree monitor for Codex & Claude Code subagents across worktrees. **Priority: `Skip`**.
- **`00wz/DesktopAssistant`** (`2★` / 1 fork / 2026-08-21 / MIT, .NET 9 + Avalonia + Semantic Kernel): Notable conceptually for combining conversation branching + recursive divide-and-conquer subagent trees + MCP, but C#/.NET stack is outside our TS/Rust/Python target. **Priority: `Skip`**.

---

#### 4.4 Notable Active Forks & Ecosystem Continuations

##### `MiaAI-Lab/m3code` *(Fork of `pingdotgg/t3code`)*
- **Repo:** [`MiaAI-Lab/m3code`](https://github.com/MiaAI-Lab/m3code)
- **Stars / Forks / Last Push / License:** 533★ / 43 forks / 2026-12-18 / MIT
- **Category / Archetype:** Zero-Telemetry Privacy Fork of T3 Code
- **Tech Stack & Agent Protocol:** Same TS/Electron/Web/ACP stack as `pingdotgg/t3code`, with every telemetry/analytics/tracing pipeline (PostHog, Axiom, OTLP, `ingest.t3.codes`, device fingerprints) completely excised from source code.
- **Features Touched (#1–#8):** #1, #2, #3, #5, #8.
- **What's Unique / Worth Studying in Source Code:** Critical practical gift if forking `t3code` for unpublished physics research — shows the exact diff needed to guarantee zero outbound telemetry beyond configured model endpoints.
- **Low-Star / Fork Signal:** Active community privacy fork (`533★`, pushed `2026-12-18`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` *(paired with `pingdotgg/t3code`)* — Directly inspect its telemetry-removal patchset if `t3code` is chosen as a fork base.

##### `OpenCortexIDE/cortexide` *(Active Fork of Legacy `voideditor/void`)*
- **Repo:** [`OpenCortexIDE/cortexide`](https://github.com/OpenCortexIDE/cortexide)
- **Stars / Forks / Last Push / License:** 184★ / 37 forks / 2026-07-23 / MIT
- **Category / Archetype:** Privacy-First AI VS Code Fork (Legacy Void Continuation)
- **Tech Stack & Agent Protocol:** Electron/TS VS Code fork + `@anthropic-ai/sandbox-runtime`, `@modelcontextprotocol/sdk`, `@microsoft/dev-tunnels-ssh`, BYOK/local LLM routing, change checkpoints.
- **Features Touched (#1–#8):** #1, #2 (SSH dev tunnels), #5 (full VS Code extension ecosystem), #8 (MIT).
- **What's Unique / Worth Studying in Source Code:** Keeps the MIT open-source VS Code fork alive after upstream `voideditor/void` pivoted away from VS Code; includes sandbox runtime + SSH tunnels.
- **Low-Star / Fork Signal:** **184★** active continuation fork tracked via `voideditor/void-forks` (`62★`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful benchmark for the cost/benefit of maintaining a full VS Code fork vs. a Thin Companion Extension or Eclipse Theia.

##### `dexloom/vibe-kanban-indie` *(Active Fork of Sunsetting `BloopAI/vibe-kanban`)*
- **Repo:** [`dexloom/vibe-kanban-indie`](https://github.com/dexloom/vibe-kanban-indie) (also see `tryemerge/vibe-factory`, `65★`, `Skip`)
- **Stars / Forks / Last Push / License:** 75★ / 15 forks / 2026-08-18 / Apache-2.0
- **Category / Archetype:** Solo-Developer Local-First Continuation of Vibe Kanban
- **Tech Stack & Agent Protocol:** Rust workspace (`crates/server`, `crates/tui`, `crates/telegram-bridge`, `crates/worktree-manager`, `crates/executors`, SQLite) + React SPA; strips all deprecated BloopAI cloud auth/telemetry and adds a Rust TUI cockpit + Telegram steering.
- **Features Touched (#1–#8):** #1, #3, #8.
- **What's Unique / Worth Studying in Source Code:** Clean example of de-clouding a sunsetting venture-backed agent workspace into a lean local-first solo tool with a Rust TUI.
- **Low-Star / Fork Signal:** **75★** active Apache-2.0 fork of `BloopAI/vibe-kanban`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Inspect instead of upstream `vibe-kanban` if auditing Rust Kanban/worktree code.

##### `lili-luo/dsh-plugin-bundle` & `pi-is314/opencode-acp-client` *(Extensibility Ecosystem Proofs)*
- **`lili-luo/dsh-plugin-bundle`** (`373★` / 45 forks / 2026-12-18 / MIT, TS): Concrete community proof of **`deepseek-ai/deepseek-harness`'s Cordis plugin ecosystem** — independent installable subdirectories (`dsh-tokenscope`, `dsh-llm-antigravity-acp`, `dsh-llm-devin-acp`) proving complex ACP providers and rich UI analytics can be mounted out-of-tree without touching core harness code (#1, #8). **Priority: `Reference-Only`**.
- **`pi-is314/opencode-acp-client`** (`7★` / 2 forks / 2026-12-18 / Apache-2.0, TS/Effect): Bridges the OpenCode v2 TUI over HTTP+SSE to *any* external ACP agent (`dsh`, `opencode acp`, `claude-acp`, `codex-acp`, `gemini --acp`, `agy acp`, `pi-acp`) — demonstrating OpenCode's clean client/server protocol decoupling (#1, #8). **Priority: `Reference-Only`**.
- **`who10086/claudia-global`** (`515★` / 27 forks / 2026-10-03 / AGPL-3.0, fork of `winfunc/opcode`, adds 12-language i18n) & **`jdormit/opencode-web`** (`4★` / 1 fork / 2026-11-24 / MIT, TanStack Start mobile-first OpenCode client): **Priority: `Skip`** (covered by upstream/stronger peers).

---

## Phase 2 Deep-Clone Audit Playbook: What to Inspect in Source Code

To maximize signal per hour in Phase 2, we recommend auditing the **14 `Must` audit tracks (15 repos incl. `m3code`)** across two tracks — **Track A (Candidate Fork/Composition Backbones)** and **Track B (Subsystem Architecture Extraction)** — plus selective probes into the **23 `Strong` entries**:

### Track A: Primary Fork / Composition Backbone Candidates (6 `Must` Repos)
1. **`deepseek-ai/deepseek-harness`** *(MIT)* — Inspect `docs/architecture.md`, `packages/acp`, `packages/ssh`, `packages/jobs`, `packages/subagent`, `packages/team`, `packages/deliverables`, and `packages/web`. *Core question:* Can a physics research harness be shipped purely as a **Cordis profile/bundle** (adding Physics Run Cards, Epistemic KG, Side-Chat Trees, Reference-Aware GC) without maintaining a hard fork of the core?
2. **`anomalyco/opencode`** *(MIT)* — Inspect `packages/process-daemon`, `packages/server`, `packages/effect-drizzle-sqlite`, `packages/plugin`, `packages/latex`, and `packages/simulation`. *Core question:* How clean is using OpenCode's server/daemon as a headless engine (à la `different-ai/openwork`) vs. extending its desktop/web UI?
3. **`nimbalyst/nimbalyst`** *(MIT)* — Inspect the **`EditorHost` SDK contract**, inline red/green rendered-document diff engine, MCP visual-widget renderer, and worktree session Kanban. *Core question:* How easily can `EditorHost` host a Physics Run Card editor, H5Web/NPZ inspector, React Flow Epistemic Graph, and LaTeX/Lean view?
4. **`pingdotgg/t3code` + `MiaAI-Lab/m3code`** *(MIT)* — Inspect server→multi-client state sync, mid-thread cross-agent switching (`Claude ↔ Codex ↔ ACP`), worktree lifecycle, and `m3code`'s telemetry removal diff. *Core question:* How extensible is T3 Code's UI shell beyond software-PR threads?
5. **`spacering-net/codeg`** *(Apache-2.0)* — Inspect `codeg-server` vs. Tauri desktop split, ACP multi-agent session aggregation, Monaco + `@streamdown/math`/`@streamdown/mermaid` rendering, and Docker/remote relay.
6. **`generalaction/emdash`** *(Apache-2.0)* — Inspect its **SSH/SFTP remote worktree execution engine** (`apps/`, `agents/`). *Core question:* How cleanly does its SSH transport generalize to Slurm/HPC clusters and selective HDF5/NPZ artifact pull-back?

### Track B: Critical Subsystem Architecture References (8 `Must` Repos)
7. **`EveningStudy/verre`** *(MIT, 196★)* — Audit `verre-core` (`axum` + SQLite WAL/FTS5 + OS process-group isolation + cross-agent parent/child `links` + read-only native history readers). Best blueprint for an ultra-lean Local Core Daemon.
8. **`hotic/acpira`** *(MIT, 28★)* — Audit how a single Rust ACP core simultaneously powers a standalone desktop app, VS Code/Cursor extension, and IntelliJ plugin, plus SSH folder mounting and agent-authored hot-pluggable UI-panel plugins.
9. **`GarrickZ2/grove`** *(MIT, 50★)* — Audit its **Organizer** pipeline (merging scattered agent notes into linked Project Memory), explicit Context Composer, and *"Needs you"* attention inbox over ACP.
10. **`icesword0760/matou`** *(GPL-3.0, 205★)* — Audit its **Fork DAG** session lineage model, **Zero-MCP KV-cache context optimizer**, and **Workspace → Task → Canvas → Session Card** hierarchy (conceptual study only due to GPL-3.0).
11. **`madebyzan/knovum`** *(MIT, 229★)* — Audit its infinite visual canvas (`@mermaid-js/layout-elk` + TipTap), exact source-passage/PDF-page citation back-linking, and local-first ACP client integration.
12. **`zed-industries/zed`** *(Multi-license)* — Audit `crates/acp_thread`, `crates/acp_tools`, `crates/agent_servers`, and `crates/agent_ui` as the gold-standard reference for ACP client thread/permission/diff UX.
13. **`OpenHands/OpenHands`** *(MIT)* — Audit its 2026 **Agent Canvas** backend abstraction decoupling the React/Monaco/xterm control plane from local, remote VM, and container ACP runtimes.
14. **`Enderfga/claw-orchestrator`** *(MIT, 672★)* — Audit its independent external verification gate (*"checks the agent didn't write"*), cross-engine councils, and hard spend caps — directly mapping to Workstream 01's Feature #8a verification contracts.

### Key Architectural Takeaway from Discovery
No single existing workspace solves all 8 physics research requirements out of the box — mainstream coding harnesses excel at **#1 (ACP/multi-CLI)** and **#3 (worktrees/subagents)** while completely missing **#2 (non-scalar physics run provenance)**, **#4 (nested side-chat trees)**, **#6 (constantly reorganized epistemic knowledge graphs)**, and **#7 (reference-aware scientific file GC)**. However, the 2026 open-source ecosystem now supplies **production-grade, permissively licensed (MIT / Apache-2.0) building blocks for almost every structural layer**:
- **Protocol & Driver Layer (#1, #3):** ACP v2 (`agentclientprotocol`) + `mosoo-agent-driver` / `verre-core` / `hydra-acp` + `Enderfga/claw-orchestrator` & `os-factory/har` (independent verification).
- **Plugin-First Core or Composable Desktop Shell (#5, #8):** `deepseek-ai/deepseek-harness` (Cordis plugin kernel), `nimbalyst/nimbalyst` (`EditorHost` + visual diffs), `hotic/acpira` (single Rust ACP engine → Desktop + VS Code companion), or `eclipse-theia/theia-ide` (OpenVSX + unrestricted React widgets), accelerated by `@acp-components/react` (`zvzuola/acp-components`) and `marimo-team/use-acp`.
- **Scientific, Remote & Knowledge Primitives (#2, #4, #6):** `generalaction/emdash` + `EvanZhang008/open-walnut` + `LumaryLabsLLC/muxin` (SSH/multi-machine resilience), `GarrickZ2/grove` + `madebyzan/knovum` + `firekern/zusia` (self-organizing memory, cited infinite canvas, KaTeX/theorem Zotero integration), `icesword0760/matou` + `LibreChat` + `plurnk` (Fork DAG, KV-cache optimization, non-compacted context), and `aicodeking/pandacode` + `aaen-studios/loom` (KaTeX/PDF/XLSX/3D & live interactive chat charts).
