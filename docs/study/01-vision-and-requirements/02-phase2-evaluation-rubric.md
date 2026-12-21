# Phase 2 Source-Code Evaluation Rubric & Audit Protocol

> **Purpose:** Standardized, **outcome-based** scoring framework, mandatory source-code inspection checks, and report structure used by every Phase 2 source-code audit in [`02-repo-audits/`](../02-repo-audits/) (117 cloned repositories audited).  
> **Golden Rules:**
> 1. **Never grade from a README or landing page.** Every score and claim must cite exact file paths, symbols or schemas, and line ranges verified inside the cloned source repository.
> 2. **Grade on outcomes, not rigid schema conformity.** Never penalize a repository for using a different folder convention, state layout, or ontology than our reference sketches — reward any clean architecture that genuinely achieves the underlying research goal.

---

## 1. Unified 14-Criterion Scoring Rubric (0–5 Scale)

Every audited repository is scored across **8 Core Functional Capabilities** and **6 Usability, Remote-Control, Architecture & Safety Criteria**.

**Global Scale:**
- `0` — **Absent / Hostile:** Missing, or structurally fights the goal (for example, hard-wired machine-learning single-metric red/green grading).
- `1` — **Stub / Broken:** Toy implementation, prompt-only rule with no enforcement, or a severe data-loss / vendor-lock-in bug.
- `2` — **Basic / Brittle:** Works for simple demos or generic coding, but feels unfinished or breaks on real physics workflows.
- `3` — **Solid General Baseline:** Production-grade for general coding or machine learning, needing physics-specific extensions.
- `4` — **Strong Research-Ready:** Achieves the underlying goal cleanly via its own structure; only minor gaps or a clean extension point needed.
- `5` — **Reference-Grade Architecture:** Nails the goal cleanly and/or establishes a design pattern worth adopting directly.
- `N/A` — **Out of Scope for Specialized Component:** Used only for single-purpose module repositories (such as a Slurm MCP server or HDF5 viewer) so specialized tools are judged fairly on the capabilities they actually target plus applicable architecture criteria.

### Part I: Eight Core Functional Capabilities (Outcome-Based)

| Criterion | Weight (Full Harness) | Score 2 (Basic / Brittle) | Score 3 (Solid Baseline) | Score 5 (Outcome Achieved Cleanly) |
|---|---:|---|---|---|
| **Model-Agnostic Core** | **12%** | Wraps one CLI or raw LLM API keys only; state locked to vendor session format. | Supports 2+ agent CLIs or API providers plus basic MCP, with minor capability leaks. | Cleanly runs multiple agent platforms (ACP, CLI, API, MCP) over harness-owned open state with unified project instructions and per-role or per-branch backend binding. |
| **Physics Simulation Tracker** | **14%** | Flat logs or single-metric ML leaderboard graded red/green vs. Git parent. | Multi-metric table plus basic remote SSH/Slurm run logs or bulk folder download. | Tracks parameter sweeps, convergence checks, and cross-checks meaningfully (regime coverage, tolerance-based numerical health, observable plots, decoupled from Git ancestry) plus declarative remote artifact sync before pruning. |
| **Subagents & Swarm Tracker** | **10%** | Black-box background tasks or flat terminal tabs; orphaned sessions or processes left on delete. | Hierarchy tree plus per-agent Git worktrees, streaming logs, and pause/kill controls. | Clear multi-timescale visibility (including parked agents waiting on remote compute), file/worktree collision awareness, cost and compute guardrails, clean attention queue, lossless commit handoff, and orphan-free teardown. |
| **Side Chat & Recursive Tree** | **10%** | Linear chat only, or flat one-level temporary side chat with no return path. | Turn-level branching *or* one-level side chat with rename, promote, or send-to-main. | Arbitrary-depth recursive side chats anchored to turns or artifacts, prompt-cache-friendly context inheritance (curbing context bloat), explicit distill/merge-back, safe workspace isolation, and clear tree navigation. |
| **Explorer, Editing & Multi-Media** | **10%** | Bare text box or read-only preview; broken plot or PDF handling. | Monaco/CodeMirror editor plus Markdown/KaTeX and static PNG/PDF/CSV preview. | Strong code, LaTeX, and Lean authoring ergonomics (natively or via tight IDE companion) plus smooth plot comparison, scientific data previews (HDF5, Zarr, NPZ, Parquet, CSV), and direct artifact anchoring. |
| **Visual Logical Knowledge Graph** | **14%** | Git commit tree or untyped wiki-link hairball; manual or destructive AI edits. | Visual node canvas or Discourse/Blueprint graph, but static or disconnected from simulation runs. | Visual logical map decoupled from Git ancestry linking derivations, data/plots, physical pictures, and claims; readable at scale (anti-hairball); safely and continuously reorganizable by agents with human control; flags stale downstream conclusions. |
| **File Organization & Safe Cleanup** | **10%** | Agents scatter files arbitrarily; prompt-only cleanup or unsafe `rm` / worktree wipes. | Reasonable folder conventions plus basic trash or manual prune CLI; visible worktree sync. | Actively keeps code, derivations, plots, data, and manuscripts organized (via *any* clean structure and enforcement), safely deletes outdated files with active-reference and gitignored-binary protection, and supports reversible recovery. |
| **Physics-Specific Capabilities** | **10%** | No scientific verification, formal math, literature, or HPC awareness. | Covers 1–2 physics pillars (for example, Zotero/arXiv lookup, Slurm submission, or SymPy). | Strong support (or clean hooks) across isolated numerical verification, LaTeX/SymPy/Lean bridge, multi-observable regime views, Zotero/arXiv grounding, negative-result memory, notation consistency, and manuscript handoff. |

### Part II: Six Usability, Remote-Control, Architecture & Safety Criteria

| Criterion | Weight (Full Harness) | What Source Code Must Prove | Score 1–2 (Poor / Unfinished) | Score 3 (Workable) | Score 5 (Production-Grade) |
|---|---:|---|---|---|---|
| **Frontend UI/UX & Workbench Polish** | **5%** | Real desktop/IDE ergonomics: **split screens / dockable panes**, **multi-window / pop-out support**, **file path tracing** (click a file to reveal in tree, copy path, jump to line, or open in IDE/Finder), reliable clipboard copy, draft persistence, keyboard navigation, and non-clipping dialogs. | Feels unfinished or single-pane: no split screen, no multi-window, broken or missing file path tracing or clipboard, clipped dialogs. | Clean layout with basic splits or file links, but missing multi-window, flexible docking, or smooth navigation. | Genuine IDE/workbench-grade usability: flexible split panes, true multi-window support, instant file/path tracing, reliable clipboard and drafts, and crisp keyboard workflow. |
| **Three-Machine Remote Control** | **5%** | Can the **agent daemon live persistently on an always-on host**, **dispatch heavy compute to a remote HPC/Slurm cluster**, and be **controlled smoothly from your laptop** (surviving laptop sleep/disconnect over Tailscale, SSH tunnel, web, or remote client, safely handling two-factor auth)? | Tightly coupled local-only desktop app; closing the laptop kills agents or breaks state; no client/server split. | Runs local agent plus SSH compute to a cluster (two-machine), OR runs a web server on an always-on host without remote cluster orchestration. | Clean client–daemon–compute separation: headless persistent server on the agent host, thin multi-device UI on your laptop surviving disconnects, and hardened Slurm/SSH compute plus selective sync on the cluster (collapsing cleanly to 1–2 machines when desired). |
| **Forkability & Upstream Rebase Cost** | Qualitative | Codebase modularity, package/crate boundaries, database migration cleanliness, build/test reproducibility, and merge-conflict risk if forked. | Tightly coupled monolith; hard-coded assumptions baked into database and UI; brittle build. | Clean TypeScript, Rust, or Python codebase with localized changes needed; moderate rebase effort. | Crisp modular packages or crates with clean domain separation; easy local build and low rebase burden. |
| **Plugin & Extension Surface** | Qualitative | Can we add missing physics layers **without forking the core**? Check plugin APIs, custom editors/panels, MCP/ACP hooks, tool-interception hooks, and local HTTP/WebSocket APIs. | Closed internal UI/runtime; adding a new panel, run card, or hook requires patching core files. | Exposes MCP tools or basic hooks, but UI panes and cards remain hard-coded. | First-class plugin kernel (`EditorHost`, hot-pluggable UI panels, custom node registries, tool hooks, daemon API, and IDE companion bridge). |
| **License, Maintenance & Packaging** | Qualitative | Direct inspection of the `LICENSE` file (watching for missing licenses, commercial watermarks, or AGPL/GPL vs. MIT/Apache/BSD), maintainer health, commit activity, and macOS/Linux/HPC packaging. | Proprietary / All Rights Reserved / commercial watermark trap / archived / broken dependencies. | Active AGPL/GPL or solo-developer repo with healthy commits, or minor packaging friction. | Clean **MIT / Apache-2.0 / BSD** permissive license, active recent commits, clean local or headless setup, zero cloud lock-in. |
| **Safety, Cost & Data-Loss Protections** | Qualitative | Direct audit of destructive operations, worktree removal, database event storage, prompt-cache handling, SSH retry backoff, and verification isolation. | Triggers severe anti-patterns (silent gitignored deletion, fail-open hooks, multi-GB database bloat, cache-busting forks, SSH two-factor retry storms). | Standard safety guards without catastrophic bugs, though missing physics-specific protections. | Explicitly prevents known 2026 failure modes (fail-closed hooks, gitignored artifact checks, full child process-tree cleanup, prompt-cache-friendly prefixes, two-factor-safe SSH, isolated verifiers). |

---

## 2. Mandatory Source-Code Audit Probes

Every Phase 2 audit inspected actual source files and recorded concrete `file:line` evidence for every probe applicable to that repository:

1. **Data Model & Graph Schema:** Inspect database migrations, schemas, or file-store code. Is experiment lineage hard-coded to a single `parent_id` or `git_branch` column, or does it support flexible logical relationships? Are spatial layout coordinates stored separately from scientific meaning? Is canonical data Git-diffable plain text or an opaque database?
2. **Run Card & Metric Coupling:** Inspect the run-summary UI component and metric parser. Is red/green grading hard-wired to a single scalar metric, or can it display tolerance health checks, regime coverage, and plot previews?
3. **Chat Tree & Prompt Builder:** Inspect session/message storage and the LLM payload builder. Does it support tree or directed-graph branching and recursive side chats? Does forking preserve prompt-cache prefix ordering (avoiding mutable `<SESSION-ID>` prefixes), and is there a distill/merge-back path?
4. **Agent Protocol & Subagent Lifecycle:** Inspect how external agents (`Claude Code`, `Codex`, `OpenCode`, `Gemini CLI`, ACP servers) are launched and monitored. Check cascade deletion (database sessions, Git worktrees, full child process trees), unmerged-commit protection, and event-log storage efficiency.
5. **Workbench UI/UX & Multi-Media:** Inspect the layout/window manager, editors, scientific viewers, and file-link components. Check split screens or dockable panes, multi-window or pop-out support, file path tracing (reveal in explorer, copy path, open externally), clipboard reliability, and LaTeX, Lean, plot, and HDF5 viewing.
6. **Remote Control & Cluster Sync:** Inspect server/daemon persistence and SSH/Slurm execution. Can the agent daemon run headless on an always-on host, serve a remote UI on your laptop across disconnects, and dispatch compute plus selective artifact pull-back on a cluster with two-factor-safe backoff and cached polling?
7. **File Hygiene, Hooks & Destructive Operations:** Inspect how the tool organizes workspace files, enforces cleanliness, and handles cleanup or worktree removal. Does it check for **gitignored scientific binaries** and active references before deleting? Does it provide deterministic pre-tool hooks, sandboxing, or reversible trash?
8. **License, Extension Seam & Customization Estimate:** Check actual `LICENSE` files (both the repo and key UI dependencies such as `tldraw`, `xterm`, or `@xyflow/react`). Produce a concrete **Effort & Seam Assessment**: *if we adopt this repo as a backbone or borrow its best module, which exact directories/files must change, what breaks on upstream rebase, and roughly how big is the work (`Small`, `Medium`, `Large`, or `Very Large`)?*

---

## 3. Five-Way Strategic Role Classification

Every repository audit ends with one clear strategic recommendation:

- **Extend via plugins:** Permissive license plus a clean plugin or daemon architecture that lets us build our physics layers with zero or minimal core forking.
- **Surgical fork:** Strong baseline feature coverage where a bounded, maintainable fork is realistic (with exact fork surface and upstream rebase risk documented).
- **Use directly:** Best used unmodified alongside our harness (for example, via a VS Code companion extension, MCP server, or embedded viewer library such as `h5web`, `marimo`, `slurm-mcp-server`, or `Paperproof`).
- **Borrow modules or patterns:** Do not adopt or fork the whole app, but extract specific verified code, schemas, or algorithms (such as `claimgraph` transitive staleness, `Lean Compass` dependency slicing, `dsh-sidebar-qa` three-policy side chats, `SimFlow` JSON schemas, or `SUPERustam/OpenResearch`'s Hypothesis Tree).
- **Avoid:** Architectural dead end, license trap, severe maintenance or data-loss risk, or superseded by a stronger repository.

---

## 4. Standardized Audit Report Structure

Each of the 117 raw source-code audit reports in [`02-repo-audits/`](../02-repo-audits/) follows a consistent five-section structure so cross-repository comparison is directly grounded in code:

1. **Header & Metadata:** GitHub URL, audited commit hash and date, star/fork counts, verified `LICENSE` file text, track, primary stack, and strategic role.
2. **Executive Verdict:** What the codebase actually does (verified from source), what it genuinely nails, where it hits hard walls for physics, and the exact Fork vs. Extend vs. Compose vs. Borrow recommendation.
3. **Verified Architecture & Code Map:** Directory layout, core runtime/backend, storage/database schema (`path:line`), agent protocol adapter, UI/editor/canvas stack, and remote compute layer.
4. **Code-Cited 14-Criterion Scorecard & Probe Findings:** Scores (0–5 or N/A) backed by exact `file:line` references across all 14 criteria and all applicable source-code probes.
5. **Customization Path:** Exact files to touch if forking (with rebase risk and `Small`–`Very Large` effort estimate), plugin/API seams available without forking, and the best specific modules or patterns worth borrowing.
