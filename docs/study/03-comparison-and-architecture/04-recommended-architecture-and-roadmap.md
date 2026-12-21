# Recommended Architecture & Implementation Roadmap: Physics Auto-Research Harness

> **Evidence Base:** Synthesized from source-code audits of all **117 cloned repositories** in [`02-repo-audits/`](../02-repo-audits/), cross-referenced with [`01-future-harness-vision.md`](../01-vision-and-requirements/01-future-harness-vision.md) and [`01-master-comparison-matrix.md`](./01-master-comparison-matrix.md). Every cited file path, license check, bug, and effort estimate comes directly from inspected source code.

---

## Executive Summary (The 60-Second Answer)

**Should we extend an existing app, fork one, compose several tools, or build from scratch?**

**Do not build from scratch, and avoid deeply forking a large, fast-moving workbench.** Across all 117 repositories we cloned and read, **not a single codebase** solves theoretical and computational physics research, polished multi-window editing, and three-machine remote control (laptop UI, always-on agent host, and compute cluster) out of the box. At the same time, real downstream forks we inspected — including `AI-Hydro` (on `cline`), `Kilo-Org/kilocode` (on `opencode`), and 6 forks of `alphaXiv/OpenResearch` — show that **deeply forking a 300k–2M line workbench creates crushing merge-conflict debt**.

The highest-leverage, lowest-regret strategy is to **extend a zero-fork plugin backbone, compose best-in-class scientific and cluster tools around it, and borrow verified permissively licensed domain modules** — keeping our **Physics Core** (Git-tracked plain-text notes/knowledge graph, standard Model Context Protocol servers, and rebuildable local SQLite indexes) independent of whichever UI shell sits on top:

1. **Primary Recommendation — Zero-Fork Plugin Backbone (`hotic/acpira`, MIT) + VS Code Companion + Composable Physics Core** *(medium effort, ~8–10 weeks for full v1; ~70% usable in Week 1)*:
   Run one persistent Rust daemon (`acpira serve --service --gateway`) on your always-on host machine. It drives **11+ official coding-agent CLIs** (`claude`, `codex`, `opencode`, `dsh`, `gemini`, and custom Agent Client Protocol agents), connects to remote compute clusters over SSH, enforces universal pre-tool safety hooks across every CLI, and natively powers **VS Code/Cursor, a multi-window Tauri desktop app, IntelliJ, and mobile peer-to-peer clients** from the same backend. Extend it without forking via Python and React plugins, while plugging in `Charlie-Z-work/slurm-mcp-server` (or `ksterx/srunx`) for Slurm, `iowarp/clio-kit` for scientific utilities, `balerat/sillon` for simulation tracking, `silx-kit/h5web` + `h5grove` for large HDF5 files, `marimo-team/marimo-lsp` for reactive notebooks, `calkit/calkit` for manuscript binding, `psi-oss/get-physics-done` for physics checks, and `Paper-Proof/paperproof` + `hanwenzhu/LeanArchitect` for Lean 4. *(Because our physics logic lives in plain files and standard MCP servers, the outer shell can later be swapped to `deepseek-ai/deepseek-harness` + `omdsh-dev/DSH-better-sidebar` or `spacering-net/codeg` without rewriting physics code.)*

2. **Runner-Up 1 — Pure VS Code / Cursor Stack (Zero Extra Desktop App)** *(small-to-medium effort, ~6–8 weeks)*:
   Make VS Code or Cursor over Remote-SSH your **only** desktop application. Pair it with headless **`Enderfga/claw-orchestrator`** (or `acpira`'s VS Code extension) on your always-on host, [`dmarienko/skena`](../02-repo-audits/dmarienko--skena.md) for spatial Jupyter/LaTeX canvases inside VS Code, and the same physics/Slurm MCP servers — running only the recursive side-chat tree and logical knowledge graph as a lightweight local web tab.

3. **Runner-Up 2 — Turnkey Science Workbench (`aipoch/open-science`, Apache-2.0)** *(large effort, ~12–16+ weeks if deeply forked; ~3 days to try unmodified with skills and MCP)*:
   Highest raw score in our entire 117-repo study (**4.0 / 5.0 average**). Out of the box it gives you 6 coding-agent runtimes, true three-machine remote control (headless daemon plus Slurm, SSH, Kubernetes, Ray, and Modal with selective result pull-back), artifact provenance, reproducible `.science` packages, an independent claim reviewer, and OS sandboxing. The catch: it is skewed toward bioinformatics, restricted to a single Electron window, makes `.tex` files read-only, lacks a plugin API for custom scientific viewers, and requires rebasing against nearly 13,000 rapidly changing files if you fork it.

---

## 1. Why "Build From Scratch" and "Deep Fork" Lose

| Strategy | What the 117 Code Audits Showed | Verdict |
|---|---|---|
| **Build Everything From Scratch** | Mature multi-window UI, driving 11+ CLIs over PTY/ACP with OAuth and streaming, OS sandboxing, WebGL HDF5 slicing, and crash-safe Slurm recovery represent well over 400,000 lines of subtle edge cases. | **Reject** — months of plumbing before doing real physics. |
| **Deeply Fork a Fast-Moving Monolith** | `Kilo-Org/kilocode` carries **4,842 fork-change markers** stuck mid-rewrite. `SUPERustam/OpenResearch` needed **39 files and ~2,900 lines** just to add a sibling Hypothesis Tree (and broke worker rewind). `polats/crux` hit **55 conflicted files and 217 conflict hunks** on one 50-commit upstream sync, and all 6 `OpenResearch` forks got stranded behind upstream's 27-crate refactor. `AI-Hydro` faced similar merge pain on `cline`. | **Avoid as primary** — only viable as Runner-Up 2 (`aipoch/open-science`) if you explicitly budget ongoing merge maintenance. |
| **Extend a Zero-Fork Plugin Backbone + Compose + Borrow** | 10 audited backbones support clean zero-fork plugins, 27 specialized tools work directly out of the box under permissive MIT/Apache/BSD licenses, and 72 repositories offer modular algorithms we can borrow cleanly. | **Primary Recommendation** — roughly 70% usable in Week 1, near-zero merge debt, and 100% portable research files. |

---

## 2. Primary Recommended Architecture: `hotic/acpira` + VS Code Companion + Composable Physics Core

### Why `hotic/acpira` Wins Over the Other 9 Plugin-First Backbones

`hotic/acpira` (28 stars, pure MIT license, **3.43 / 5.0** overall average and **#1 in architecture & extensibility**) solves the hardest architectural split cleanly:

1. **Combines a multi-window cockpit with full IDE authoring:** One headless Rust daemon (`acpira serve --service --gateway`) simultaneously drives a **VS Code / Cursor extension**, a **multi-window Tauri desktop app**, IntelliJ, and **iOS/Android clients over peer-to-peer `iroh` QUIC**. Using its VS Code/Cursor shell immediately sidesteps the desktop app's read-only 1 MB file viewer limit — giving you native split screens, multiple windows, `LaTeX Workshop` + SyncTeX, official `vscode-lean4`, `Paperproof`, `vscode-h5web`/`h5grove`, and `marimo-lsp` for free — while keeping a fast multi-window desktop and phone monitor connected to the same daemon.
2. **True interactive multi-CLI support:** Drives **11+ official coding-agent CLIs** (`claude`, `codex`, `opencode`, `dsh`, `gemini`, `kimi`, `pi`, and more) plus custom Agent Client Protocol agents and a built-in Rust agent. It automatically injects shared MCP servers into every CLI, supports `@name` cross-agent delegation, generates clean function-level Git handoff summaries (`handoff.rs`), and enforces universal `.agents/hooks.json` pre-tool hooks across every engine.
3. **Built-in three-machine remote control:** Connects your laptop or phone to your always-on host over peer-to-peer `iroh` QUIC (or Tailscale), and connects your always-on host to remote compute clusters in two modes: either pushing a self-contained binary over SSH stdin for air-gapped hosts, or running in **Local-Run Stand-in** mode (`local_run/mod.rs`) so API keys and agent reasoning stay on your always-on host while tools run on the cluster.
4. **Zero-fork Python and React plugin system:** Plugins run cleanly out of process in standard-library Python 3.8+ (`sdk.py`) or TypeScript/React (rendered inside sandboxed frames across 11 UI slots plus custom sidebar rows and virtual views), with 17 lifecycle hooks, scheduled tasks, and automatic rollback if a plugin fails.

**Known gaps in `hotic/acpira` and how we handle them:**
- *Read-only 1 MB desktop file viewer:* Do heavy editing in Acpira's VS Code/Cursor shell, and serve multi-GB HDF5 files through `h5grove`.
- *Built-in web server binds to localhost only:* Connect your laptop through the native Tauri desktop app, VS Code extension, mobile peer-to-peer client, or a Tailscale/SSH tunnel.
- *Native forks replay compacted JSON history (losing prompt-cache hits):* Our Stage 2 Side-Chat plugin uses a three-mode policy — reusing native prefix-preserving forks where the underlying CLI supports them, and falling back cleanly to a structured summary plus verbatim recent turns otherwise.
- *Unix kill targets only the direct process ID (not child process trees), remote SSH file delete skips trash, and no built-in per-subagent Git worktrees:* Covered in Stage 1 via our safety hook, process-tree cleanup borrowed from `claw-orchestrator`, and small upstream pull requests.

### Why the Other Strong Plugin Backbones Are Swappable Alternatives (Not Primary #1)

- **`deepseek-ai/deepseek-harness` + `omdsh-dev/DSH-better-sidebar` (MIT):** The purest full-stack TypeScript/React plugin kernel we audited (over 160 UI extension slots, magic-byte binary viewers for HDF5/Parquet, recursive drag-to-edge split panes, zero-copy SQLite tree storage for prompt-cache-safe forks, OS sandboxing, and 4 existing MIT recursive side-chat plugins). *Why runner-up instead of #1:* External CLIs like Claude Code and Codex run only as one-shot subagents rather than top-level interactive chats, and the Electron desktop app is limited to one window (multi-window requires browser tabs). **Great swap-in** if you prefer using direct API keys for your main chat instead of driving Claude Code/Codex interactively.
- **`spacering-net/codeg` (Apache-2.0):** Drives 20+ ACP agents, supports mid-history prompt-cache-safe forks, includes a self-hosted end-to-end encrypted relay and swipe image comparison, and has a 25-point extension API. *Held back by:* No SSH/Slurm cluster support, text-only file viewer plugins (blocking binary HDF5/NPZ), and a massive 2-million-line Rust codebase requiring 9–13 GB of RAM to compile.
- **`GarrickZ2/grove` (MIT):** Bundles 46 ACP agents, flexible drag-and-dock split layouts, a turnkey self-hosted multi-machine server, and a working auto-organizing Markdown + SQLite memory graph. *Held back by:* No SSH/Slurm cluster support, no multi-window pop-outs, flat forks, and 3 verified teardown/orphan bugs that need patching first.
- **`nimbalyst/nimbalyst` (MIT core):** Highest research-feature score among plugin kernels, with an outstanding custom-editor SDK (including HTTP byte-range streaming for multi-GB files), live-editor JSON Canvas, and inline semantic Markdown/table diffs. *Disqualified for self-hosted remote control:* Its remote daemon (`nimbalyst-node serve`) relays exclusively through a **closed-source Cloudflare Worker (`wss://sync.nimbalyst.com`)**, and it lacks split-screen editor groups.
- **`EvanZhang008/open-walnut` (MIT core):** Best-in-class multi-window pop-outs and tmux-free detached remote daemons with smart two-factor SSH reconnect backoff. *Held back by:* A 1.6-million-line solo-maintained codebase with 20,000-line files, strict Bun version lock-in, and Claude-only branching/side-threads.
- **`anomalyco/opencode` (MIT):** Gorgeous GPU-accelerated multi-window UI with tab tear-off and MCP Apps. *Held back by:* Acts as an ACP *server* rather than a client (cannot drive arbitrary external CLIs like Codex/Gemini), read-only code viewer, one-shot `/btw` side questions, and heavy ongoing rewrites. (Our code audit also debunked its misleading package names: `@opencode/latex` is a terminal Unicode math printer, and `@opencode/simulation` is a UI test harness.)

---

## 3. Runner-Up Alternatives (Honest Trade-Offs)

### Runner-Up 1: Pure VS Code / Cursor Composed Stack (Zero Custom Desktop App)

- **How it works:** VS Code or Cursor on your laptop over Remote-SSH to your always-on host is your **only** desktop window. It hosts code, LaTeX, Lean 4, Marimo notebooks (`marimo-lsp`), HDF5 (`vscode-h5web` patched for `h5grove`), NetCDF/Zarr (`scientific-data-viewer`), and spatial Jupyter/LaTeX canvases (`dmarienko/skena`). On your always-on host, headless **`Enderfga/claw-orchestrator`** (MIT: 11 engines, tamper-proof verification gate, live tree-wide spend caps) — or `acpira` used solely through its VS Code extension — orchestrates agents alongside the same physics and Slurm MCP servers. Only the recursive side-chat tree and logical knowledge graph open in a thin local web tab (or second monitor).
- **Pros:** Lowest build and maintenance effort (**~6–8 weeks**); unbeatable code, LaTeX, and Lean editing with zero extra desktop shell to maintain.
- **Cons:** Slightly looser visual glue between chat, simulation cards, and editors (VS Code webview boundaries make cross-panel dragging clunkier); no native phone/tablet peer-to-peer check-in; if using `claw-orchestrator` instead of `acpira`, you give up built-in SSH stand-in execution.

### Runner-Up 2: Turnkey Science Workbench (`aipoch/open-science`, Apache-2.0)

- **How it works:** Start unmodified with custom physics skills and MCP servers (~3 days), and only fork selectively if you need custom physics viewers and multi-window support. Out of the box it provides 6 coding-agent runtimes, a persistent headless server with remote pairing, native **Slurm, SSH, Kubernetes, Ray, and Modal** job execution with 15-second batched polling and selective output pull-back, artifact provenance DAGs, reproducible `.science` archives, an independent claim reviewer, and OS sandboxing.
- **Why it beats forking `alphaXiv/OpenResearch`:** Even after `OpenResearch`'s 27-crate refactor, `OpenResearch` still hard-wires experiments to single-parent Git branches, returns `unsupported` for remote media/artifact pull-back, wipes gitignored binaries on worktree delete, and has no UI or MCP plugin API. `aipoch/open-science` already solved multi-cluster harvest, provenance, and sandboxing cleanly in isolated `@aipoch/*` packages.
- **Pros:** Fastest path to one self-contained science desktop app with built-in cluster harvesting and sandboxing.
- **Cons:** Heavy ongoing rebase burden (**~12–16+ weeks** for a physics fork across ~13,000 daily-churning files); heavily skewed toward bioinformatics (48+ bio connectors); no third-party viewer plugin API; single Electron window; `.tex` files are read-only; no HDF5/NPZ/Lean 4 out of the box; side chats vanish on restart and cannot use tools.

### Side-by-Side Comparison of the Three Paths

| Dimension | **Primary: `hotic/acpira` + Composed Physics Core** | **Runner-Up 1: Pure VS Code / Cursor + Headless Daemon** | **Runner-Up 2: `aipoch/open-science` (Skills/MCP → Surgical Fork)** |
|---|---|---|---|
| **Core Approach** | Extend zero-fork multi-shell daemon + compose MCP tools + borrow domain engines | No extra desktop app; pure VS Code + headless orchestrator + thin web tab for graph/chat | Start with highest-scoring turnkey science app; adapt from bioinformatics to physics |
| **Upstream Merge Burden** | **Very low** (out-of-process plugins, MCP servers, and hooks) | **Near zero** (pure composition + tiny 3-file patch to `vscode-h5web`) | **High** (12,960 files, rapid PR churn, no viewer plugin API) |
| **Model & CLI Support** | **5 / 5** (11+ official CLIs + custom ACP + universal MCP/hooks) | **5 / 5** (11 engines via `claw-orchestrator` or `acpira` VS Code shell) | **5 / 5** (6 ACP frameworks + external MCP) |
| **Workbench Polish & Editing** | **5 / 5** (VS Code/Cursor shell + multi-window Tauri desktop + mobile) | **5 / 5** for editing, LaTeX, Lean, and HDF5; **3.5 / 5** for chat-to-graph glue | **3.5 / 5** (single Electron window; `.tex`/HDF5/Lean need core edits) |
| **Three-Machine Remote Control** | **5 / 5** (peer-to-peer `iroh` + dual-mode SSH + MFA-safe Slurm MCP) | **4 / 5** (VS Code Remote-SSH + Tailscale + Slurm MCP; no mobile client) | **5 / 5** built-in (headless server + Slurm, Kubernetes, Ray, and Modal + selective harvest) |
| **Estimated Effort (Solo / Small Team)** | **Week 1 usable (~70%)** · **Full v1: ~8–10 weeks** | **Days 3–5 usable** · **Full v1: ~6–8 weeks** | **Day 3 unmodified** · **Physics fork: ~12–16+ weeks** |
| **License Cleanliness** | **100% permissive** (MIT / Apache-2.0 / BSD-3-Clause) | **100% permissive** (MIT / Apache-2.0 / BSD-3-Clause) | **100% Apache-2.0** |

### License Boundaries Verified Across All 117 Audits

- **Safe to compose directly or lift code from (MIT / Apache-2.0 / BSD-3-Clause):** `hotic/acpira`, `deepseek-ai/deepseek-harness`, `omdsh-dev/DSH-better-sidebar`, `spacering-net/codeg`, `GarrickZ2/grove`, `aipoch/open-science`, `Enderfga/claw-orchestrator`, `Charlie-Z-work/slurm-mcp-server`, `ksterx/srunx`, `iowarp/clio-kit`, `balerat/sillon`, `glotzerlab/signac-dashboard`, `calkit/calkit` *(skip optional GPL `busytex.wasm`)*, `psi-oss/get-physics-done`, `wengao65-svg/SimFlow`, `silx-kit/h5web` & `vscode-h5web`, `etienneschalk/scientific-data-viewer`, `marimo-team/marimo-lsp`, `dmarienko/skena`, `Kdevos12/seshat`, `mikamikasuki/forest`, `rekursiv-ai/trackinizer`, `DreamC0der-AI/ddag`, `hotherio/claimgraph`, `NyxFoundation/lean-atlas`, `hanwenzhu/LeanArchitect`, `Paper-Proof/paperproof`, `sluminositys/dsh-nested-followups`, `ChenRuoT/dsh-sidebar-qa`, `NoName4Me/dsh-sidechat`, `chenxiachan/thoughtdag`, `firekern/zusia`, `MSKazemi/novafabric`, `omercnet/vscode-acp`, `Zoo-Code-Org/Zoo-Code`, and `CSCfi/slurm-mcp`.
- **Study design patterns ONLY (do not copy code verbatim):** `xuzhougeng/wisp-science` (AGPL-3.0-only), `HuggingMath/theorem-os-harness` (AGPL-3.0-only), `csml-rpi/AI-CFD-Scientist` (missing `LICENSE` file in repo), `leanprover/verso-blueprint` (missing root `LICENSE`), `WenzhuoXu/slurm-mcp` (unlicensed / All Rights Reserved).
- **Specific traps avoided:** `nimbalyst/nimbalyst`'s closed-source remote sync relay; 4 vendored "All Rights Reserved" skills inside `synthetic-sciences/openscience`; optional GPL `dtach` inside `open-walnut`; and `Paper-Proof/paperproof`'s insecure `paperproof.xyz/server.js`.

---

## 4. System Architecture & Dataflow

### 4.1 Flexible Deployment (1-Machine, 2-Machine, or 3-Machine Setup)

The exact same daemon, MCP servers, and Git-tracked project files run smoothly on **one machine** (everything local on a laptop/workstation), **two machines** (local laptop dispatching to an HPC cluster, or laptop controlling an always-on lab workstation), or the full **three-machine topology** (thin laptop UI ↔ always-on agent host ↔ HPC compute cluster) where closing your laptop lid never interrupts overnight sweeps or agent loops.

```mermaid
flowchart LR
    subgraph C["Laptop / Tablet (Thin UI — Safe to Sleep or Disconnect)"]
        IDE["VS Code / Cursor Companion\n(Splits, Multi-Window, LaTeX, Lean 4,\nMarimo, Skena, Patched H5Web)"]
        SHELL["Acpira Shell / Browser\n(Multi-Window Desktop or Mobile:\nRun Cards, Knowledge Graph, Side-Chat Tree)"]
        ZOT["Zotero + Zusia Plugin\n(Theorem & Reference Indexing)"]
    end

    subgraph A["Always-On Agent Host / Lab Server (Persistent Truth)"]
        DAEMON["Acpira Rust Daemon\n(11+ CLIs & ACP Agents +\nUniversal Pre-Tool Safety Hooks)"]
        PLUGINS["Zero-Fork Physics Plugins (Python / React)\n- Physics Run Cards & Sweep Gallery\n- Living Logical Knowledge Graph\n- Recursive Side-Chat Tree\n- Safe Cleanup Guard"]
        MCPS["Harness-Neutral MCP Tools\n- sillon-mcp (Simulation Provenance)\n- slurm-mcp-server / srunx (HPC Jobs)\n- verify-mcp (Independent Checks)\n- kg-mcp (Logical Graph & Staleness)\n- get-physics-done + clio-kit + calkit"]
        H5G["h5grove Slice Server\n(Streams Slices of Multi-GB HDF5\nWithout Full Downloads)"]
        STORE["Git-Tracked Project Truth + Rebuildable Caches\n- code/, paper/, conventions.yaml, calkit.yaml\n- knowledge/ (Markdown Claims + Hash-Chained Log)\n- .research/ (sillon.db, kg.sqlite, 14-day soft trash)"]
    end

    subgraph B["University / National HPC Cluster (Heavy Compute)"]
        SLURM["Slurm / PBS Queue & Compute Nodes\n(MPI/GPU Solvers, Containers,\nImmutable Code Snapshots)"]
        REM_H5["Large Remote HDF5 & Checkpoints\n(10–500 GB Stay on Scratch;\nManifest Pulls Only Summaries & Plots)"]
        TOOL_G["Optional Acpira Local-Run Stand-In\n(API Keys Stay on Host; Tools Run on Cluster)"]
    end

    IDE <-->|"VS Code Remote-SSH + h5grove HTTP"| A
    SHELL <-->|"Peer-to-Peer QUIC or Tailscale"| DAEMON
    ZOT -.->|"Verified Quotes & BibTeX"| STORE
    DAEMON <-->|"JSON-RPC Plugins & Hooks"| PLUGINS
    DAEMON <-->|"Shared MCP Tools"| MCPS
    PLUGINS <-->|"Read / Propose Diffs"| STORE
    MCPS <-->|"Atomic Writes"| STORE
    H5G -->|"Read-Only HDF5 Slices"| STORE
    MCPS <-->|"MFA-Safe Shared SSH +\nSelective Rsync Pull"| SLURM
    SLURM --> REM_H5
    REM_H5 -.->|"Pull Plots & Summaries (<20 MB)\nor On-Demand Slice Tunnel"| STORE
    DAEMON -.->|"Optional SSH Stand-In"| TOOL_G
```

### 4.2 Dual-Graph & Control-Plane Dataflow (Clean Defaults, Not Rigid Schemas)

A central lesson from `OpenResearch` (locked to Git branches) and `synthetic-sciences/openscience` (locked to single-number ML hill-climbing) is to **separate immutable execution history from the evolving logical knowledge graph**, while keeping folder structure flexible so existing physics repos can adopt it without rewriting everything.

```mermaid
flowchart TD
    subgraph L1["Execution & Simulation Provenance (Immutable Facts)"]
        SOLVER["Simulation / Solver Run\n(Local or Slurm Cluster)"]
        SILLON["sillon SQLite + HDF5 Store\n(Code Logic Hash, Complex Arrays,\nMulti-Observable Metrics, Sweep Axes)"]
        CARDS["Physics Run Cards UI\n(Gallery Collapse, 1-Parameter Stepper,\nHDF5 Slices, Swipe Image Diff)"]
    end

    subgraph VER["Independent Verification & Budget Watchdog"]
        CONTRACT["Caller-Owned Acceptance Contract\n(Hashed Tests, Anti-Tamper Check,\nConventions/NaN Gate, Convergence Check)"]
        BUDGET["Tree-Wide Spend Watchdog\n(15s Poll + Full Process-Tree Kill)"]
    end

    subgraph L2["Living Logical Knowledge Graph (Decoupled from Git Branches)"]
        TRUTH["Git-Tracked Plain-Text Truth\n(knowledge/claims/*.md + Hash-Chained Log\n+ conventions.yaml + BACKTRACKS.md)"]
        INDEX["Rebuildable Local SQLite Index\n- Incremental Assumption & Staleness Tracking\n- Refutation Blast Radius\n- Visual-Only Edit Isolation\n- Dependency Clutter Slicing"]
        KPR["Continuous Reorganizer\nProposes Git-Diffable Knowledge PRs\n(Merge / Split / Supersede / Re-Cluster)"]
    end

    subgraph CHAT["Recursive Artifact-Anchored Side-Chat Tree"]
        ANCHOR["Anchor on Message or Artifact\n(theory.tex#L42, chi.h5#/spec, claim:C14)"]
        FORK["3-Mode Context Fork\n(Prompt-Cache Fork -> Summary -> Trim)\n+ Host-Enforced Read-Only Guard"]
        DISTILL["Copy-Tree Distillation &\nDraft-Only Quote Merge-Back"]
    end

    subgraph PUB["Safe Cleanup & Manuscript Handoff"]
        CLEANUP["Reference-Aware Cleanup\nProtects: Manuscript Figures, Active Claims,\nPinned Runs, Active Cluster Jobs\n(14-Day Soft Trash + Gitignored-Data Guard)"]
        PAPER["LaTeX / Overleaf / Archival Export\n(calkit.sty + LeanArchitect + Paperproof +\nFAIR RO-Crate Archive)"]
    end

    SOLVER --> SILLON --> CARDS
    SILLON --> CONTRACT
    CONTRACT -->|"Verified or Refuted Evidence\n(Never Self-Assessed)"| TRUTH
    BUDGET -.->|"Enforces Caps Across All Agents"| SOLVER
    TRUTH <--> INDEX
    INDEX --> KPR
    KPR -->|"Human-Approved Refactor"| TRUTH
    CARDS -.->|"Artifact Link"| ANCHOR
    TRUTH -.->|"Claim Link"| ANCHOR
    ANCHOR --> FORK --> DISTILL
    DISTILL -->|"Distilled Insight or New Claim"| TRUTH
    TRUTH --> PAPER
    SILLON --> PAPER
    TRUTH --> CLEANUP
    PAPER --> CLEANUP
    SILLON --> CLEANUP
```

**Clean, non-dogmatic file defaults (configurable via `harness.yaml`):**
- Every project stays a plain Git repository — no locked proprietary vault.
- Recommended default pieces (all extensible with custom keys so existing physics repos adopt Stage 0 in 15 minutes):
  - `conventions.yaml` — units ($\hbar, c, k_B$), metric/Fourier $2\pi$ signs, and domain conventions.
  - `knowledge/claims/*.md` + `knowledge/events.jsonl` — human-readable Markdown/YAML notes and a hash-chained event log; SQLite (`kg.sqlite`) is strictly a disposable cache rebuilt from plain text.
  - `knowledge/BACKTRACKS.md` — structured negative results and ruled-out parameter regimes, automatically surfaced to agents before starting new sweeps.
  - `runs/` + `.research/sillon.db` — simulation metadata and HDF5 pointers (multi-GB files stay gitignored or on cluster scratch with checksummed manifests).
  - `.research/trash/` — 14-day reversible soft-trash before anything is permanently deleted.

### 4.3 Component Wiring Summary

| Capability | Primary Components (Composed or Borrowed) | License | Glue Needed |
|---|---|---|---|
| **Model-Agnostic Multi-CLI** | `hotic/acpira` (11+ CLIs + ACP + universal hooks); optional `Enderfga/claw-orchestrator` | MIT | Zero fork; configure CLI profiles |
| **Physics Simulation Tracker & Run Cards** | `balerat/sillon` (SQLite + zero-RAM HDF5 copy + code logic hash + sweep diff) + card/gallery patterns from `glotzerlab/signac-dashboard` & swipe plot diff from `spacering-net/codeg` | Apache-2.0 / BSD-3 | Small (~250-line MCP wrapper + fix 6 small audited `sillon` bugs) |
| **Subagents & Budget Control** | `hotic/acpira` (`@name` personas) + spend watchdog & workspace locking from `claw-orchestrator` | MIT | Small–Medium (add process-group kill & gitignored-binary preflight) |
| **Recursive Side-Chat Tree** | Unify 4 MIT modules: `dsh-nested-followups` (tree layout + cascade delete), `dsh-sidebar-qa` (3 context modes), `dsh-sidechat` (host read-only guard + draft-only merge-back), `thoughtdag` (context graph + distillation) | MIT | Medium (connect artifact anchors + host sidecar DB) |
| **Explorer, Editors & Scientific Media** | VS Code/Cursor Companion + `silx-kit/h5web` (`h5grove`) + `vscode-h5web` + `scientific-data-viewer` + `marimo-lsp` + `LaTeX Workshop` + `vscode-lean4` + optional `dmarienko/skena` + `firekern/zusia` | MIT / Apache-2.0 | Small (3-file `vscode-h5web` patch for remote `h5grove` slicing) |
| **Visual Logical Knowledge Graph** | Plain-text truth + `Kdevos12/seshat` (incremental staleness & assumption tracking), `hotherio/claimgraph` (blast radius), `mikamikasuki/forest` (visual-edit isolation), `DreamC0der-AI/ddag` (code staleness + radial layout), `GarrickZ2/grove` (auto-organizer → Knowledge PRs), `NyxFoundation/lean-atlas` (clutter slicing), `rekursiv-ai/trackinizer` (large-graph clustering) | MIT / Apache-2.0 | Medium–Large (wire engines + Knowledge PR diff UI) |
| **Workspace Hygiene & Safe Cleanup** | `calkit/calkit` (manuscript & claim reachability) + `ksterx/srunx` (two-phase confirmation-token cleanup) + `nikhils4/forkspace` (gitignored-binary guard) | MIT / Apache-2.0 | Medium (multi-root safe cleanup + 14-day soft trash) |
| **Independent Physics Verification** | `claw-orchestrator` tamper-proof verifier + `SimFlow` execution contracts + `get-physics-done` conventions/NaN checks + clean-room convergence-order checks (`AI-CFD-Scientist`) | MIT / Apache-2.0 | Small–Medium |
| **Formal Math, Literature & Publication** | `get-physics-done` (`conventions.yaml`, `BACKTRACKS.md`) + `Paperproof` + `LeanArchitect` + `firekern/zusia` (Zotero) + `calkit` (`\ckfigure`/`\ckvalue`, Overleaf sync) + `novafabric` (FAIR RO-Crate export) | MIT / Apache-2.0 | Small |
| **Three-Machine Remote & HPC / Slurm** | `hotic/acpira` (peer-to-peer + dual-mode SSH) + `Charlie-Z-work/slurm-mcp-server` (two-factor MFA clusters) or `ksterx/srunx` (SSH-key clusters) + `iowarp/clio-kit` (ParaView, Spack, Lmod, Darshan) | MIT / Apache-2.0 / BSD-3 | Small–Medium (harden sync & MFA cooldown) |
| **Workbench UX & Windowing** | VS Code/Cursor (via Acpira VS Code extension) + multi-window Tauri Acpira Desktop | MIT | Zero fork (small deep-link URI handler between panels) |

---

## 5. Seven Hardest Unsolved Engineering Challenges (Honest Gaps)

Even after combining the strongest pieces from all 117 audited repositories, **seven genuinely hard engineering problems** still require custom glue:

1. **Connecting non-scalar physics runs bidirectionally to a continuously reorganized logical knowledge graph:** `sillon` and `signac-dashboard` handle simulation runs well; `trackinizer`, `seshat`, `forest`, and `grove` handle pieces of knowledge graphs. **No audited tool** lets an autonomous organizer continuously propose structural graph reorganizations (merging duplicate hypotheses, splitting regimes, promoting lemmas) tied directly to HDF5/plot run artifacts as **reviewable Git-diffable Knowledge PRs**.
2. **Smart staleness propagation across code, symbolic math, LaTeX, and Lean without false alarms:** Changing a plot colormap or comment must *never* mark downstream claims stale, whereas flipping a Hamiltonian sign in `conventions.yaml` or failing a convergence check *must* flag every downstream derivation and figure with the exact impact radius. Combining `forest`'s visual-field isolation, `sillon`'s code-logic hashing, `seshat`'s incremental assumption tracking, and `calkit`'s numerical tolerance checks is custom integration work.
3. **Recursive, artifact-anchored, prompt-cache-safe side-chat trees across heterogeneous CLIs:** Generic Agent Client Protocol v1 does not guarantee byte-identical prompt-cache forks across every CLI. Our design solves this pragmatically with graceful 3-mode fallback: use native prefix-preserving forks where supported (DeepSeek Harness, Claude native, compatible ACP runtimes), and automatically fall back to a structured summary plus verbatim recent turns on other CLIs — while always enforcing host-side read-only guards and harness-owned tree storage.
4. **Universal protection of gitignored scientific binaries during cleanup and worktree removal:** Nearly every audited workbench silently wipes `.gitignore`d `.h5`, `.npz`, `.zarr`, and checkpoint files when cleaning up worktrees. Building a unified reference-aware sweeper across all four root sets (manuscript figures, active knowledge-graph claims, pinned simulation runs, and active cluster jobs) with a 14-day soft-trash quarantine and gitignored-file preflight check is essential custom safety work.
5. **Cross-representation physics consistency (`LaTeX ↔ SymPy ↔ solver code ↔ Lean 4`):** No tool automatically proves that the equation in `paper/theory.tex`, the SymPy script, the Python/Julia solver, and the Lean 4 theorem share the exact same signs, $2\pi$ factors, units, and boundary conditions. Bridging this incrementally requires combining `conventions.yaml` assertions, SymPy manufactured-solution convergence checks, and three-way reconciliation separating validity, statement fidelity, and coverage.
6. **Seamless viewing of multi-GB remote HDF5 files inside a multi-window loop:** Stock `vscode-h5web` pulls the entire file into laptop RAM over Remote-SSH and breaks completely at 2 GB or larger, while `clio-kit`'s HDF5 MCP server crashes on `complex128` arrays. Wiring a headless `h5grove` slice server on the always-on host into a small 3-file patch for `vscode-h5web` and our Run Cards closes this cleanly.
7. **Combining two-factor university HPC safety with immutable snapshot leases and selective artifact pull-back:** `Charlie-Z-work/slurm-mcp-server` nails Duo/TOTP two-factor SSH safety without locking accounts, while `ksterx/srunx` nails immutable code snapshots, 1,000-cell sweeps, and safe cleanup — but neither single tool currently has both.

---

## 6. Phased Build Roadmap (Realistic for a Solo Researcher or Small Team)

Every stage leaves you with a **working daily research environment** — no three-month wait before seeing value.

### Stage 0 (Day 1 – Week 1): Usable Immediately via Pure Composition (~65–70% Value)

**Goal:** Stand up a clean, multi-CLI, three-machine physics environment **this week** using unmodified MIT/Apache/BSD tools.

1. **Multi-CLI control plane:** Install `hotic/acpira` on your always-on host (`acpira serve --service --gateway`) and connect your existing CLIs (`claude`, `codex`, `opencode`, `gemini`, `dsh`). On your laptop, install Acpira's VS Code/Cursor extension (plus optional multi-window desktop/mobile clients over peer-to-peer `iroh`). *(For Runner-Up 1, connect VS Code Remote-SSH to your host and run `Enderfga/claw-orchestrator`.)*
2. **Scientific authoring and viewers in VS Code/Cursor:** Install `silx-kit/vscode-h5web` (local & <500 MB HDF5), `etienneschalk/scientific-data-viewer` (NetCDF/Zarr), `marimo-team/marimo-lsp` (reactive `.py` notebooks), `LaTeX Workshop`, `vscode-lean4`, `Paper-Proof/paperproof`, and optionally `dmarienko/skena` (spatial Jupyter/LaTeX canvas). Install `firekern/zusia` in Zotero.
3. **HPC and physics MCP tools (registered once in `acpira mcp` so every CLI gets them):**
   - **Slurm cluster:** `Charlie-Z-work/slurm-mcp-server` if your cluster requires Duo/TOTP two-factor auth (paired with one daily `ssh -MNf <cluster>` master connection), **or** `ksterx/srunx` if SSH keys are allowed.
   - **Scientific utilities:** Selective `iowarp/clio-kit` servers (`paraview`, `spack`, `lmod`, `darshan`, `pdf` — skip `hdf5` until `complex128` is patched) + `psi-oss/get-physics-done` stateless physics MCP servers.
4. **Simulation tracking and manuscript links:** `pip install sillon calkit-python` in your project environment; log runs with `sillon` and bind manuscript figures/values with `calkit.sty`.
5. **Day-1 safety hooks:** Add a ~40-line `.agents/hooks.json` pre-tool guard blocking destructive worktree/directory deletes whenever gitignored scientific binaries (`*.h5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`) are present, plus `conventions.yaml`, `knowledge/BACKTRACKS.md`, and a `NaN`/`Inf` pre-commit check.

*Exit check:* Close your laptop lid while Claude Code or Codex submits a Slurm job, logs results in `sillon`, lets you inspect HDF5 and Marimo side-by-side in VS Code, and blocks an accidental wipe of a gitignored `.h5` file.

---

### Stage 1 (Weeks 2–4): Core Physics Spine — Run Cards, Hardened Cluster Sync, Verification & Safe Cleanup

| Workstream | Concrete Deliverables | Effort | Done Looks Like |
|---|---|---|---|
| **1.1 Physics Run Cards & Multi-GB Remote HDF5** | Wrap `balerat/sillon` in a ~250-line MCP server (patching its 6 small audited bugs). Build an Acpira plugin panel with `signac-dashboard`'s gallery collapse, 1-parameter stepper, and `codeg`-style swipe image diff. Run `h5grove` on your host and apply a small 3-file patch to `vscode-h5web` for zero-download remote slicing and deep links. | ~1.5 weeks | Open a 10 GB remote `.h5` file in under 1 second downloading <5 MB; collapse a 50-run 2D sweep into one plot gallery and step across parameters with arrow keys. |
| **1.2 Hardened Cluster Sync & MFA Safety** | *For two-factor clusters:* Harden `Charlie-Z-work/slurm-mcp-server` (safe `sync_files` limits, MPI/checkpoint flags, multi-session isolation, 15-min MFA cooldown breaker, and declarative `artifact_manifest.yaml` selective pull-back). *For SSH-key clusters:* Add OpenSSH shared-connection support + MFA circuit breaker + small safety fixes to `ksterx/srunx`. | ~1 week | Expired Duo token triggers zero retry storms; pulls `<5 MB` summaries and plots while leaving a 20 GB checkpoint safely on cluster scratch with its checksum recorded in `sillon`. |
| **1.3 Tamper-Proof Verification & Spend Caps** | Port `claw-orchestrator`'s independent verification gate + 15-second live spend watchdog + workspace lock into `verify-mcp`. Add physics contracts (`get-physics-done` conventions/anti-proxy rules, `SimFlow` plan-hash checks, stripped-context verifier, and convergence/conservation checks). | ~1 week | An agent trying to weaken a test threshold is automatically rejected; a runaway subagent tree over budget has its entire process group stopped within 25 seconds. |
| **1.4 Reference-Aware Safe Cleanup** | Build `research-gc` combining `calkit` manuscript roots + pinned `sillon` runs + active cluster leases (with two-phase confirmation tokens from `srunx`) + 14-day `.research/trash/` quarantine + process-group kill patch for Acpira. | ~0.5 week | Refuses to delete any HDF5 file or figure still cited in LaTeX or pinned in `sillon`; dry-run outputs a confirmation token; deleted items remain restorable for 14 days. |

---

### Stage 2 (Weeks 5–8): Living Logical Knowledge Graph & Recursive Side-Chat Tree

| Workstream | Concrete Deliverables | Effort | Done Looks Like |
|---|---|---|---|
| **2.1 Living Logical Knowledge Graph & Knowledge PRs** | Plain-text `knowledge/claims/*.md` + hash-chained `events.jsonl` (`@seshat/core`) compiled into a rebuildable SQLite index. Combine `@seshat/graph` (incremental assumption & staleness tracking), `claimgraph` (refutation blast radius), `forest` (visual-edit isolation + 21 graph edit ops), and `ddag` (code staleness + zero-crossing radial layout). Add `trackinizer`-style clustering, `lean-atlas` clutter slicing, and a `grove`-style background organizer emitting **reviewable Knowledge PR diffs**. | ~2.5 weeks | Changing a plot colormap invalidates 0 claims; refuting an assumption flags every affected downstream analytical and manuscript claim; clicking any node jumps straight to the `.tex` line or HDF5 dataset; graph refactors arrive as reviewable diffs. |
| **2.2 Recursive Artifact-Anchored Side-Chat Tree** | Build a harness-owned Side-Chat Tree plugin combining `dsh-nested-followups` (tree layout, collapsible lanes, cascade delete), `dsh-sidebar-qa` (3 context modes: prompt-cache fork, structured summary, or trimmed tail), `dsh-sidechat` (host-enforced read-only tool guard + draft-only quote merge-back), and `thoughtdag` (context-edge toggling + copy-tree distillation). Anchor threads directly to equations, HDF5 slices, run cards, or graph claims. | ~1.5 weeks | Highlight an equation in `theory.tex` → open a Level-1 side chat → open a nested Level-2 SymPy check → confirm zero unintended writes → distill conclusions cleanly back to the main thread or propose a new knowledge-graph claim. |

---

### Stage 3 (Weeks 9+): Deep Physics Polish, Formal Bridge & Publication Pipeline

| Workstream | Concrete Deliverables | Effort | Done Looks Like |
|---|---|---|---|
| **3.1 LaTeX ↔ SymPy ↔ Lean 4 Bridge** | Add SymPy/Pint dimensional and sign checks to `conventions.yaml`. Wire `LeanArchitect` (`@[blueprint]` + a small ~60-line exporter for inferred edges) and `Paperproof` (with offline KaTeX and click-to-line navigation) into the knowledge graph. Add `claimgraph`'s three-way reconciliation across LaTeX labels, Lean names, and graph slugs, rejecting `sorry` from verified status. | ~2 weeks | Any Lean theorem containing `sorry` cannot be marked verified; clicking a proof step jumps to the `.lean` line; three-way checks flag LaTeX statements that drifted from Lean. |
| **3.2 Zotero Grounding & Negative-Result Memory** | Wire `firekern/zusia` + `calkit` citation/PDF quote verification + `@seshat/core` verbatim quote checks into the knowledge graph. Add a pre-flight hook checking `BACKTRACKS.md` and prior refutation edges before new sweeps run. | ~1 week | Launching a sweep in a previously refuted parameter regime automatically surfaces the earlier failure card before spending cluster hours. |
| **3.3 Claim-Bound Manuscript Export & Archival** | Bind `calkit` (`\ckfigure`, `\ckvalue`, Overleaf bundling, hardcoded-number detector) to `sillon` run hashes and knowledge-graph claims; borrow `novafabric`'s FAIR RO-Crate exporter for reproducible submission ZIPs. | ~1 week | Flags any hand-typed number in `paper/*.tex` lacking provenance; one command exports a deterministic archive with exact code hashes, conventions, graph slice, and verification receipts. |

---

## 7. Four Questions to Lock In Your Starting Path

1. **Daily Driver Shell:** Do you want both VS Code/Cursor authoring *and* a native multi-window desktop/mobile cockpit (**Primary: `hotic/acpira`**), or do you live 100% inside VS Code/Cursor and want zero extra desktop apps (**Runner-Up 1: Pure VS Code**)?
2. **How You Run AI Agents:** Do you want to drive official interactive CLIs like Claude Code, Codex, and Gemini directly using your existing subscriptions (**Primary: `acpira`** or **Runner-Up 1**), or would you happily use direct API keys for the main loop to get DeepSeek Harness's pure-TypeScript plugin and side-chat ecosystem (**swap outer shell to `deepseek-harness` + `DSH-better-sidebar`**)?
3. **Maintenance Philosophy:** Do you want a low-maintenance, zero-fork composable stack usable in Week 1 (**Primary** or **Runner-Up 1**), or do you have dedicated engineering time to maintain a surgical fork of one turnkey Electron science app (**Runner-Up 2: `aipoch/open-science`**)?
4. **Cluster Login Setup:** Does your HPC cluster enforce interactive Duo/TOTP two-factor login (**start with `Charlie-Z-work/slurm-mcp-server`**), or does it permit non-interactive SSH keys (**start with `ksterx/srunx`**)?
