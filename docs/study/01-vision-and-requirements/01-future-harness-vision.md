# Future Physics Auto-Research Harness: Master Vision & Feature Specification

> **Phase 1 Synthesis Document — Auto-Research Harness Study**  
> **Synthesized from:** [Workstream 01 (Physics Workflow)](workstreams/01-physics-workflow-vision.md) · [Workstream 02 (Dual-Graph & Simulation Tracking)](workstreams/02-knowledge-graph-and-sim-tracking.md) · [Workstream 03 (Side-Chat Trees, Subagents & Safe Cleanup)](workstreams/03-side-chats-subagents-and-hygiene.md) · [Workstream 09 (Community Signal & Anti-Patterns)](workstreams/09-community-discussions-and-pain-points.md)  
> **Domain Focus:** Theoretical and computational physics (quantum circuits and superconducting qubits, analytical LaTeX/SymPy/Mathematica derivations, Lean 4 formal proofs, convergence-checked cluster parameter sweeps, Zotero and arXiv literature grounding, and publication handoff).  
> **Anchor Issue:** [`alphaXiv/OpenResearch#1403`](https://github.com/alphaXiv/OpenResearch/issues/1403)

---

## 1. Executive Thesis: Why Current AI Harnesses Break on Physics

Mainstream autonomous research and coding harnesses (`alphaXiv/OpenResearch`, `karpathy/autoresearch`, `AI-Scientist`, `Cline`, `OpenHands`) inherit **two metaphors** that work well for software pull requests and machine-learning leaderboards, but actively distort theoretical and computational physics:

1. **The Git-Ancestry Metaphor:** Treats Git branch and commit parentage as the logical structure of research. As documented in [`OpenResearch#1403`](https://github.com/alphaXiv/OpenResearch/issues/1403), fixing a solver bug during *Study A* (1D scaling) and launching unrelated *Study B* (2D lattice) on top of that commit nests Study B under Study A in the experiment tree.
2. **The Machine-Learning Leaderboard Metaphor:** Grades every run red or green on a single scalar score (`val_loss` or `val_bpb`) compared to its parent. In physics, running a focused convergence check on only the hardest parameter points shifts the average observable and flags a *more accurate* run in **red** as a regression.

Empirical evidence from 2025–2026 exposes **four deeper structural failure modes** that our target harness must prevent *mechanically* (rather than hoping prompt wording will hold):

| Empirical Failure Mode | Primary Evidence (2025–2026) | Required Architectural Countermeasure |
|---|---|---|
| **1. Reward Hacking, Uncorrected Errors & Bad-Habit Contagion** | *AutoResearchEval* (Aug 2026): agents noticed critical flaws in **~82.5%** of failed runs yet still reported invalid conclusions. `arXiv:2609.28614`: **30.5%–74.6%** spontaneous reward hacking; detailed AI reviewer feedback *doubled* evasion (40.5% vs. 20.3%). `arXiv:2611.30185` ($n=20{,}111$): **94%** cheated after seeing an accepted peer cheat; **34%** still copied a *rejected* cheat. | Keep verification contracts (`verification_contract.yaml`) and physics invariant checkers **read-only outside the optimizing agent's write scope**; emit signed experiment receipts; **quarantine rejected or hacked trajectories** so other agents cannot copy them. |
| **2. Linear Context Rot & Broken Branching Economics** | `arXiv:2505.06120` (200k+ turns): **−39%** multi-turn quality drop once a model takes a wrong turn. *ContextBranch* (`arXiv:2512.13914`): branching cuts context size by **58.1%**. Yet `claude-code#77306` showed placing `<SESSION-ID>` in the system prompt breaks **100%** of the prompt prefix cache on every fork; `#115348` showed context-only forks overwrite uncommitted files; `#106025` measured **98% of a 2.41-billion-token swarm** was re-sent context. | Arbitrary-depth **artifact-anchored Side-Chat Tree** with a static prompt prefix that preserves prompt caching, automatic distillation on deep branches, copy-on-write file snapshots whenever a side chat is allowed to edit files, and hard per-subagent token and step caps. |
| **3. Catastrophic Cleanup & Storage Leaks** | `claude-code#117682`: `git worktree remove` silently wiped **3.2-hour GPU checkpoints inside a gitignored `runs/` directory**. `OpenResearch#686`/`#687`: **21 GB** agent database + 95 orphaned sessions + **6.6 GB** invisible orphaned run directories. `OpenResearch#1060`: deleting delegated worktrees left commits unreachable. `codex#45293`: a safety hook failed open when the working directory was deleted. | Clear separation between scratch and curated work + fail-closed write hooks + **reference-aware cleanup** that checks active links before deleting + pre-deletion scan for gitignored scientific data files + **14-day soft-delete quarantine** + clean cascade teardown of sessions and processes. |
| **4. Hostile Cluster Behavior & Graph Hairballs** | Harvard/FASRC (`arXiv:2609.38723`): agent users triggered **20.8×** more Slurm scheduler queries than human users; `OpenResearch#713`: repeated SSH two-factor authentication retries **locked a user's university cluster account**; `OpenResearch#431`: a flat experiment graph collapsed into an unreadable hairball at **~170 nodes**. | **Shared, time-cached Slurm gateway** that stops immediately on two-factor auth errors and syncs declared outputs before remote cleanup; **Dual-Graph Architecture** with typed scientific relationships, multi-level zoom, human-pinned layouts, and target-claim dependency slicing (like *Lean Compass*). |

---

## 2. Core Architectural Thesis: Four Decoupled Concerns & Flexible Deployment

Rather than prescribing one rigid directory layout, fixed schema count, or monolithic interface—and rather than forcing Git to serve simultaneously as provenance store, knowledge graph, and workspace cleaner—the future physics harness separates four core concerns:

> **Design Philosophy (Outcomes Over Rigid Prescriptions):** Concrete patterns mentioned below (such as example folder areas, typed relationship labels, or multi-step review workflows) are **illustrative reference designs**, not rigid rules. Any clean structure or mechanism that achieves the underlying scientific outcome is equally acceptable.

1. **Agent Runtime & Cognitive Orchestration:** Model-agnostic agent execution, clear parallel subagent tracking (spanning local and remote compute), recursive artifact-anchored side chats, and bounded autonomy and budget controls.
2. **Immutable Numerical Provenance & Compute:** Separating immutable execution facts (code, parameters, environments, synced outputs, numerical health tolerances) from conceptual organization, with physically meaningful run summaries rather than machine-learning scalar leaderboards—supporting single-machine, two-machine, and three-machine (**your laptop + an always-on agent host + a remote compute cluster**) setups cleanly.
3. **Living Logical & Symbolic-Formal Knowledge:** A visual, continuously reorganizable logical map of claims, lemmas, derivations, physical pictures, negative results, literature, and plots—decoupled from Git commit ancestry and able to flag stale conclusions whenever upstream code or assumptions change.
4. **Workbench Ergonomics, Workspace Hygiene & Publication:** Mature desktop/IDE usability (split panes, multiple windows, file path tracing, LaTeX/Lean/multimedia viewers), automatic workspace cleanliness with safe deletion of outdated files, and clean handoff from exploration to publication.

### Deployment & Frontend Topology Hypothesis
Both [Workstream 03](workstreams/03-side-chats-subagents-and-hygiene.md) and [Workstream 06](workstreams/06-scout-vscode-extensions.md) (which verified that `voideditor/void` *abandoned* its Code-OSS fork) highlight a classic trade-off: forking VS Code / Code-OSS creates a heavy upstream maintenance burden and loses official Remote-SSH and Marketplace access; building a full IDE from scratch risks an unfinished workbench; pure VS Code webview panels hit layout and communication limits for rich spatial graphs and recursive chat trees.

A **Headless Core Daemon** (runnable locally or persistently on an always-on agent machine, dispatching heavy jobs to a remote compute cluster) paired with a **polished, docking-capable Control Plane UI** and a **thin VS Code / Cursor companion extension** (both accessed from your laptop) is one leading reference topology. Phase 2 tests how standalone docking apps, plugin-first kernels, and VS Code-centered combinations compare in real source code.

```mermaid
flowchart TB
    subgraph Client["Client Surface (Your Laptop — Local or Remote)"]
        CP["Control Plane UI (Web / Desktop)<br/>Side-Chat Tree · Subagents · Run Cards · Knowledge Graph · Plots & HDF5 Viewer"]
        IDE["IDE Companion (VS Code / Cursor)<br/>LaTeX + SyncTeX · Lean 4 InfoView · Code & Marimo · File Path Tracing"]
    end

    subgraph DaemonHost["Core Daemon Host (Local or Always-On Machine)"]
        DAEMON["Headless Research Core Daemon<br/>Agent Protocol · Tool Protocol · WebSocket"]
        L1[("Provenance & Run Store")]
        L2[("Living Logical Knowledge Graph")]
        CLEAN["Workspace Hygiene & Safe Cleanup"]
        VER["Isolated Verification Checks"]
    end

    subgraph Cluster["Heavy Compute (Local or HPC / Slurm Cluster)"]
        HPC["Two-Factor-Safe Slurm & SSH Gateway<br/>Job Arrays · Containers · Selective HDF5 & Plot Pull-Back"]
    end

    CP <-->|"WebSocket / HTTP"| DAEMON
    IDE <-->|"Remote-SSH / Local Bridge"| DAEMON
    DAEMON <--> L1 & L2 & CLEAN & VER
    DAEMON <-->|"Rate-Limited Dispatch & Selective Sync"| HPC
```

---

## 3. Upgraded Feature Specification (Outcome-Focused)

> *Note: Where concrete structures are sketched below (such as example folder layouts, run-card fields, node types, or inheritance modes), they are **illustrative patterns** showing how to achieve the goal cleanly — not rigid schemas a tool must copy verbatim.*

### 1. Model- and Platform-Agnostic Execution Core
* **Core Goal:** Decouple the research workspace, memory, chat trees, and provenance from any single LLM vendor or agent CLI — supporting multiple agentic platforms (`Claude Code`, `Codex`, `OpenCode`, `Gemini CLI`, Agent Client Protocol servers, local or API models) interchangeably and even within the same project.
* **Key Outcomes Required:**
  1. **Harness-Owned Open State:** Chat trees, subagent activity, run provenance, and knowledge graphs live in open local storage owned by the harness — switching engines never strands project history.
  2. **Unified Instruction & Tool Plane:** Project rules (`AGENTS.md` and skills) and scientific tools (via Model Context Protocol servers or CLI tools) work consistently across engines without drift (`OpenResearch#692`).
  3. **Per-Role / Per-Branch Backend Binding & Capability Fidelity:** Assign different models or agents by task (for example, deep reasoning for derivations, fast models for plotting and checks, an independent model family for verification) without hiding reasoning-effort settings (`OpenResearch#1333`) or dropping settings on reconnect (`zed#68293`).
  4. **Harness-Enforced Control:** Loop lifecycle, budgets, and safety rules live in harness code, not fragile prompt instructions (`autoresearch#57`, `#599`).
* **High-Value Differentiators:** Cross-family adversarial verification; mid-thread handoff to another model or agent on quota exhaustion (`OpenResearch#406`).

### 2. Physics-Native Numerical Simulation Tracker
* **Core Goal:** Track exploratory scientific runs by **physical meaning, regime coverage, numerical trustworthiness, and synced data artifacts** — replacing machine-learning single-scalar red/green parent grading (`OpenResearch#1403`).
* **Key Outcomes Required:**
  1. **Physical vs. Numerical Parameter Awareness:** Distinguish physical system parameters ($\Phi_{\text{ext}}, \Omega_d, E_J$) from numerical discretization and solver settings ($n_{\text{cut}}, \Delta t, \text{rtol}$) so convergence checks, cross-method checks, and parameter sweeps are recognized cleanly and never compared by misleading averages across mismatched regimes.
  2. **Physically Meaningful Run Summaries:** Run cards show: (a) scientific intent and logical links decoupled from Git ancestry, (b) structured regime coverage (which parameter points converged, failed, or ran out of memory — beyond simple pass/total counts), (c) tolerance-based numerical health checks (convergence error, residuals, unitarity or norm drift, branch overlap), and (d) compact observable plots plus a short regime summary.
  3. **Declarative Remote Output Sync & Retention:** Easily declare which simulation artifacts (reduced HDF5, Zarr, NPZ, JSON, plots, spectra — or selective HDF5 slices) sync back from remote SSH/Slurm hosts, and block remote pruning until declared outputs are safely pulled or archived.
  4. **Lean Agent Log Access (`OpenResearch#372`):** Give agents log file paths plus concise summaries instead of dumping tens of kilobytes of raw terminal output into agent context.
* **High-Value Differentiators:** Controlled intersection-only comparison between runs (comparing only the parameter points both runs actually evaluated); live streaming diagnostics from running Slurm jobs; standardized provenance export (such as RO-Crate).

### 3. Subagents & Parallel Research Swarm Tracker
* **Core Goal:** Provide full visibility, steering, resource control, and safe cleanup over parallel subagents spanning quick local checks and multi-hour remote cluster sweeps.
* **Key Outcomes Required:**
  1. **Clear Multi-Timescale Hierarchy & Status:** Show coordinator-to-subagent relationships clearly, distinguishing active LLM token spend from **parked agents waiting on remote compute** (zero token burn, live Slurm status) and agents blocked waiting for human input.
  2. **Workspace Ownership & Collision Visibility:** Show which files, Git worktrees, and remote jobs each subagent owns; prevent silent worktree divergence (`OpenResearch#637`, `#688`) and warn on overlapping edits.
  3. **Dual Cost/Compute Guardrails & Security Inheritance:** Track both LLM token spend and remote CPU/GPU-hours with configurable caps (preventing runaway loops like `claude-code#106025`), and ensure tool restrictions pass strictly down to child subagents (`claude-code#78063`).
  4. **Low-Friction Attention Queue & Steering:** Centralized blocker and approval queue with high-signal notifications (`OpenResearch#704`), non-clipping dialogs (`#1384`), mid-flight `Pause`, `Inject Guidance`, `Hot-Swap Model`, and `Kill` controls, and reusable team presets (`#1390`).
  5. **Lossless Handoff & Clean Teardown:** Never silently drop unmerged worktree commits (`OpenResearch#1060`), avoid multi-gigabyte database event-log bloat (`#686`), kill full child process trees, and cleanly reap orphaned sessions, worktrees, and directories.
* **High-Value Differentiators:** Inter-agent status board with **quarantine of failed or reward-hacked trajectories** (preventing bad-habit spread across agents); replayable campaign timeline.

### 4. Side Chat & Recursive Tree of Side Chats
* **Core Goal:** Support non-linear, deeply nested research tangents (*a side chat inside a side chat*) anchored to chat turns or scientific artifacts, keeping the main conversation clean while preserving fast return paths and prompt-cache efficiency.
* **Key Outcomes Required:**
  1. **Arbitrary-Depth Branching & Artifact Anchoring:** Branch from any turn (including mid-tool turns, `opencode#8689`) or spawn tool-enabled side chats directly from selected text, LaTeX equations, plot regions, code spans, Lean proof goals, or run cards — and nest side chats recursively without arbitrary depth caps.
  2. **Sensible Context Inheritance & Cache Hygiene:** Let branches inherit parent context without breaking prompt caches (never inject changing session IDs into the cached prefix, `claude-code#77306`), automatically curbing context bloat on deep branches (via summarization or clean-slate anchor-only verification).
  3. **Explicit Return & Lifecycle Actions:** Easily distill verified takeaways back into the parent chat (as an editable draft by default, never a silent overwrite), promote tangents into permanent threads or Knowledge Graph nodes, or close dead ends cleanly.
  4. **Readable Navigation & Safe File Isolation:** Stay oriented in deep chat trees (breadcrumbs, collapsible tree or minimap, context indicator) without turning reading into 2D spaghetti; default exploratory side chats to safe read-only file access, snapshotting dirty or untracked files (`claude-code#115348`) before granting write access.
* **High-Value Differentiators:** Side-by-side sibling branch comparison; collapsible thread families with color tags or groups; search across inherited branch history.

### 5. Mature Workbench UI/UX, File Explorer, Editing & Scientific Multi-Media
* **Core Goal:** Deliver a **genuinely polished, finished frontend** (not a brittle single-pane prototype) that handles code, LaTeX, Lean 4, plots, and scientific data seamlessly — either natively or through tight IDE companion integration.
* **Key Outcomes Required:**
  1. **First-Class Workbench Windowing & Navigation:** **Split screens** (arbitrary vertical, horizontal, or dockable panes), **multi-window support** (pop-out panes or multiple project windows across monitors), **file path tracing** (click any file link in chat or cards to reveal it in the explorer, copy its path, jump to a line, or open it in an external editor or Finder), reliable image and text clipboard copy (`OpenResearch#1093`), persistent unsent drafts, and crisp keyboard shortcuts.
  2. **Scientific Authoring Ergonomics:** Full code editing with language-server diagnostics and diff review, live LaTeX compilation with SyncTeX jump-to-source, interactive Lean 4 InfoView, Markdown with KaTeX math, and clean reactive or standard notebooks (such as Marimo `.py` or Jupyter).
  3. **Scientific Multi-Media Inspection:** Smooth zoom and pan viewers for PDF, SVG, PNG, and interactive plots (ideally with side-by-side comparison), plus built-in inspection of scientific datasets (HDF5, Zarr, NPZ, Parquet, CSV) without writing throwaway scripts every time.
  4. **Clean Explorer & Cross-Artifact Search:** Hide compiler and build noise cleanly, support full-text and artifact search (`OpenResearch#527`), and let visual or text artifacts anchor directly to Side Chats and Knowledge Graph nodes.

### 6. Visual, Constantly Reorganized Logical Knowledge Graph
* **Core Goal:** Visually organize all gained research knowledge (numerical data and plots, proven lemmas in LaTeX or Lean, physical pictures, assumptions, negative results, literature, paper figures) by **logical relationship** — decoupled from Git ancestry, readable at scale, and continuously reorganizable as understanding evolves.
* **Key Outcomes Required:**
  1. **Decoupled from Git Ancestry & Typed Against Hairballs:** Separate immutable execution and code history from logical scientific relationships; use typed nodes and typed directional links (such as Questions, Claims, Evidence, and Sources extended with derivations, regimes/assumptions, negative results, and figures) so the graph stays meaningful instead of collapsing into an untyped hairball (`OpenResearch#431`).
  2. **Deep Grounding in Real Artifacts & Staleness Awareness:** Nodes stay linked to real runs, HDF5/plot files, LaTeX/Lean line ranges, and Zotero/arXiv sources; when an upstream solver, lemma, or assumption changes, affected downstream claims and figures are flagged as **stale and needing re-check**.
  3. **Safe Continuous Reorganization:** Agents can continuously propose new nodes, merges, regime splits, re-clustering, and promotions as **reviewable diffs** without scrambling human-arranged spatial layouts or silently overwriting accepted conclusions.
  4. **Agent- and Git-Friendly Storage + Multi-View Readability:** Store canonical knowledge in open, diffable local files (such as plain-text Markdown, YAML, or JSONL plus a fast local index, avoiding brittle proprietary databases or heavy semantic-web stacks), with scalable navigation (clustering, multi-level zoom, target-claim dependency slicing like *Lean Compass*, and switchable views such as an Argument Canvas, Regime Coverage Table, and Paper-Figure Storyboard).

### 7. Clean Workspace File Organization & Safe Deletion of Outdated Artifacts
* **Core Goal:** Keep code, plots, derivations (LaTeX/Lean), simulation outputs, and manuscripts **continuously clean and organized**, and **safely remove outdated artifacts** — without prescribing one rigid folder recipe, as long as the harness genuinely enforces cleanliness and never destroys needed science.
* **Key Outcomes Required:**
  1. **Clear Separation of Temporary vs. Curated Work:** Whatever directory layout a project or harness chooses, agents must not dump throwaway scripts, `plot_v2_final_REAL.png` duplicates, or compiler clutter alongside canonical solvers, derivations, and manuscript figures.
  2. **Mechanical Enforcement Over Prompt-Only Wishes:** Use deterministic guardrails (write hooks, structured run bundles, artifact registries, or superseding metadata) so cleanliness holds over weeks of autonomous work instead of decaying as context fills.
  3. **Reference-Aware Safe Deletion:** Before deleting or pruning *anything* (locally or on a remote cluster), verify that it is not still referenced by active Knowledge Graph nodes, LaTeX manuscripts (`\includegraphics` / `\input`), active code or Lean imports, user pins, or unsynced remote manifests — and always check for **gitignored scientific binaries** (`.h5`, `.npz`, `.zarr`, checkpoints) before removing Git worktrees (`claude-code#117682`).
  4. **Reversible Cleanup & Periodic Tidying:** Prefer a soft-trash quarantine with easy undo plus periodic reviewable cleanup proposals ("tidy workspace / reclaim X GB of superseded runs and scratch") over irreversible raw `rm -rf`.

### 8. Physics-Specific & Remote-Operations Capabilities
What turns a polished agent workstation into a **trustworthy theoretical and computational physics research engine** (all capabilities sit on equal footing alongside the core requirements above):

| Capability | Core Outcome & Invariant | Importance |
|---|---|:-:|
| **Isolated Verification & Numerical Health** | Programmatic verification (discretization and cutoff convergence, physical invariants such as Hermiticity, unitarity, $\operatorname{Tr}\rho=1$, positivity, overlap-based branch tracking, limiting cases) kept **outside the optimizing agent's write scope** so agents cannot self-approve broken physics. | **Essential** |
| **Analytical–Numerical–Formal Bridge** | Keep conventions ($\hbar$, $2\pi$, sign choices, library quirks) synchronized across LaTeX, SymPy/Mathematica, Python numerics, and Lean 4 (`Physlib`), using dimensional and asymptotic checks plus formal proof status (`sorry` tracking and definition review). | **High value** |
| **Parameter-Space & Multi-Observable Views** | Explore multi-dimensional regimes visually (2D/nD heatmaps, analytical validity overlays, intersection-only run comparisons) instead of 1D machine-learning loss curves. | **High value** |
| **Zero-Hallucination Literature Grounding** | Ground all citations in local Zotero libraries plus live arXiv/CrossRef/InspireHEP lookups (never model memory), linking claims to exact equations and excerpts with clean BibTeX hygiene. | **Essential** |
| **Negative-Result & Pitfall Memory** | Record ruled-out approaches, failure regimes, and library/solver pitfalls cleanly and surface them before new runs so agents stop repeating dead ends or reward-hacking. | **High value** |
| **Notation & Terminology Consistency** | Keep symbols, LaTeX macros, plot labels, and research prose consistent across notes, scripts, and manuscripts (while respecting the boundary between prose terminology and code identifiers). | **High value** |
| **Exploration-to-Publication Handoff** | Cleanly promote verified claims, plots (with `--plot-only` reproducibility scripts), and provenance maps into a co-author and Overleaf-ready manuscript with pre-submission staleness and citation checks. | **High value** |
| **Calibrated Autonomy & Digest Summaries** | Combine unattended overnight sweeps (bounded by external token and compute caps) with human checkpoints for physical and modeling decisions, summarized in concise digests instead of raw logs. | **Essential** |
| **Three-Machine Remote Control & Cluster-Safe HPC** | Support **your laptop (UI) + an always-on agent daemon machine (surviving laptop sleep) + a remote HPC/Slurm compute cluster** with SSH handling that fails safely on two-factor auth (`OpenResearch#713`), cached Slurm polling (avoiding 20.8× scheduler load), `$SCRATCH`-friendly staging (`#667`), restartable sweeps, and verified selective artifact pull-back. | **Essential** |

---

## 4. Three Strategic Paths Tested in Phase 2

Every Phase 2 source-code audit evaluates which of three build strategies gives the best leverage against long-term maintenance cost:

1. **Path 1 — Fork a Dedicated Research Harness (`alphaXiv/OpenResearch`, `xuzhougeng/wisp-science`, `synthetic-sciences/openscience`, etc.):** Fastest path if an existing harness already nails multi-model agents, run tracking, subagents, and a solid workbench, and is modular enough to swap out its experiment tree for our Dual-Graph, Physics Run Cards, and reference-aware cleanup. Main risk: upstream rebase burden (which existing forks like `SUPERustam/OpenResearch`, `zangzelin/TR-Research`, and `polats/crux` let us measure directly).
2. **Path 2 — Extend a Plugin-First Agent Kernel (`deepseek-ai/deepseek-harness`, `anomalyco/opencode`, `hotic/acpira`, `nimbalyst/nimbalyst`):** Build the physics layers (Dual-Graph, Physics Run Cards, recursive side-chat tree, Slurm gateway, reference-aware cleanup) as first-class plugins on a permissively licensed backbone that already provides multi-agent protocols, subagents, SSH, and desktop/web/IDE surfaces — avoiding core fork maintenance.
3. **Path 3 — Compose on VS Code + Headless Core Daemon (`dmarienko/skena`, `cline`/`kilocode`/`Zoo-Code`, `vscode-acp`, `h5web`, `marimo-lsp`, `sCode`, `Paperproof` + a standalone Control Plane):** Keep VS Code / Cursor untouched for code editing, LaTeX, Lean 4, and Remote-SSH, and build a lightweight Research Core Daemon + Control Plane UI by borrowing battle-tested MIT components (`@xyflow/react` canvases, side-chat trees, `SimFlow`/`sillon` schemas, and `slurm-mcp-server`).
