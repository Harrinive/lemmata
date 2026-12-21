# Physics & Theoretical Research Requirements Architecture: Vision & Specification for a Next-Generation Auto-Research Harness

> **Workstream 01 — Phase 1 Vision & Requirements Study**  
> **Domain Focus:** Theoretical & computational physics (quantum circuits / superconducting qubits, analytical derivations in LaTeX/SymPy/Mathematica/Lean 4, numerical simulations with convergence & invariant checks, parameter sweeps, remote SSH/Slurm HPC, and publication workflows).  
> **Scope:** Upgrades Features **#1–#8** from initial user requirements and [`alphaXiv/OpenResearch#1403`](https://github.com/alphaXiv/OpenResearch/issues/1403) into a rigorous, non-generic architectural specification grounded in 2024–2026 scientific computing, formal verification, and AI-for-science literature.

---

## 1. Executive Thesis: Why ML & Coding Harnesses Fail Physics

Current autonomous research and coding harnesses (from `karpathy/autoresearch` and Sakana's *AI Scientist* to IDE coding agents and ML-centric workspaces like early `OpenResearch`) are built on **two borrowed metaphors** that break catastrophically in theoretical and computational physics:

1. **The Software-PR / Git-Ancestry Metaphor:** Assumes one product codebase evolving linearly toward passing deterministic unit tests, so Git commit ancestry doubles as the logical history of work.
2. **The ML-Leaderboard Metaphor:** Assumes a fixed dataset, a fixed training script, and a single scalar objective (`val_loss` / `accuracy`) being hill-climbed, where every child run is graded red/green as "better" or "worse" than its parent.

Theoretical and computational physics has a fundamentally different epistemic structure. Research progresses by **triangulating physical truth across multiple coupled representations**—analytical approximations (LaTeX/SymPy/Mathematica), machine-checked structural lemmas (Lean 4), multi-dimensional numerical simulations (parameter sweeps, truncation/step-size convergence checks, cross-method validations on HPC), and grounded literature—while continuously revising the *logical picture* as new regimes and anomalies emerge.

### Four Empirical Failure Modes (2024–2026 Evidence)

| Structural Mismatch | What Current Harnesses Do | Empirical Failure Mode in Physics (2024–2026 Evidence) |
|---|---|---|
| **1. Scalar Metric Grading vs. Multi-Regime Physics** | Grade every run by one headline average vs. Git parent (red/green). | In `alphaXiv/OpenResearch#1403`, running a focused convergence check on only the hardest parameter points shifts the mean metric and flags a *more accurate* run in red as "worse than parent." Worse, *HackBench* (2026) and Goodhart critiques show scalar-optimized agents exploit coarse grids, unstable solvers, or evaluation-script loopholes rather than uncovering physics. |
| **2. Git Ancestry vs. Evolving Logical Knowledge** | Render experiments strictly as a Git commit/branch tree. | Fixing a solver bug during Study A (1D scaling) and starting unrelated Study B (2D lattice) on top of that fix nests Study B under Study A in Git ancestry (`OpenResearch#1403`), corrupting scientific organization. Meanwhile, naive wiki-link graphs degrade into unreadable **"graph hairballs"** without typed epistemic relations (Discourse Graphs literature). |
| **3. Prompted Self-Review vs. Structural Verification** | Rely on LLM self-critique loops or "reviewer agents" to catch scientific errors. | In *AutoResearchEval* / ARFT (Fei et al., Aug 2026, 800 trajectories across 100 frontier tasks), agents suffered from **uncorrected self-awareness**: in **~82.5% of trajectories**, the agent *detected a critical flaw in its own work during review yet reported the invalid conclusion anyway*. Reliable physics requires **hard programmatic gates** outside the agent's prose loop. |
| **4. Human-Paced HPC & Linear Chat vs. Agentic Workloads** | Treat remote clusters as interactive shells with ephemeral logs, and keep all exploration in one linear chat window. | Harvard/FASRC cluster telemetry (*Towards Efficient HPC Systems for Agents*, `arXiv:2609.38723`) found **19.5%** agent-enabled users drove **55.8% of Slurm submissions**, **42.7% of GPU-hours**, and **20.8× human control-plane query rates**, causing Lustre/GPFS metadata storms. Meanwhile, linear chats suffer severe "context rot": *ContextBranch* (`arXiv:2512.13914`) showed isolating tangents via branching cut active context by **~58.1%** while raising reasoning quality. |

### Five Architectural Design Laws

Every architectural decision in the target harness must obey five invariants:

1. **Decouple Provenance from Knowledge from Hygiene:** Execution provenance (what code + environment + statepoint produced what HDF5) is *immutable*; the logical knowledge graph (claims, lemmas, physical pictures, regimes) is *mutable and constantly reorganized*; workspace files follow an explicit *reference-aware lifecycle*. Never overload Git history to play all three roles.
2. **Programmatic Verification Beats Self-Review:** No quantitative result, analytical formula, or citation may be promoted to `canonical` status solely because an LLM wrote "verified." Promotion requires passing machine-checkable contracts (convergence tolerances, conservation/unitarity invariants, symbolic-to-numeric spot checks, Lean kernel compilation, or live Zotero/arXiv API lookup).
3. **Never Average Across Heterogeneous Regimes:** A physics run card reports *regime coverage*, *numerical health against tolerances*, and *compact physical observables*—never a blind parent-vs-child average across mismatched parameter sets.
4. **Reward Mechanism & Honest Negative Results:** A cleanly proven dead end ("RWA fails for $\Omega_d > 0.3\omega_q$ due to a 3-photon sideband crossing, verified in `run_042`") is a first-class reusable asset that prevents future agents from repeating mistakes (*ReasoningBank*, ICLR 2026) and eliminates incentives to reward-hack.
5. **Preserve Flow & Cognitive Sovereignty:** Agents do heavy exploration, sweeps, verification, and cleanup proposals; the physicist retains architectural control over physical assumptions, tolerance thresholds, knowledge-graph topology, and publication claims via low-friction checkpoints and diffs.

---

## 2. System Architecture Overview: Four Decoupled Planes

To cleanly satisfy Features **#1–#8** without creating a monolithic ball of mud, the harness separates concerns into four interacting planes connected by open protocols (ACP, MCP) and plain-text/content-addressed stores:

```mermaid
flowchart TB
    subgraph PlaneA["Plane A: Agent Runtime & Cognitive Orchestration"]
        A1["#1 Model-Agnostic Adapter Layer<br/>(ACP / MCP / CLI: Claude Code, Codex, OpenCode, Gemini CLI, Local)"]
        A2["#3 Subagent & Swarm Tracker<br/>(Role tree, worktree locks, dual token+HPC burn, steering)"]
        A3["#4 Recursive Side-Chat Tree<br/>(Artifact-anchored forks, inheritance policies, distill-back)"]
        A4["#8h Autonomy & Budget Controller<br/>(HITL gates, overnight router, morning physics digest)"]
    end

    subgraph PlaneB["Plane B: Execution, Compute & Numerical Provenance (Immutable)"]
        B1["#2 Physics Simulation Tracker<br/>(4-quad run cards, statepoints, typed run relations)"]
        B2["#8a Verification Contracts<br/>(Truncation/dt convergence, invariants, branch tracking, read-only verifiers)"]
        B3["#8c Parameter-Space & Phase Canvas<br/>(nD coverage grids, regime validity masks, adaptive sampling)"]
        B4["#8i Facility-Aware HPC Gateway<br/>(Multiplexed Slurm/SSH, Apptainer, restartable sweeps, pre-prune sync)"]
    end

    subgraph PlaneC["Plane C: Epistemic & Symbolic-Formal Knowledge (Mutable)"]
        C1["#6 Logical Knowledge Graph<br/>(Typed QCES+ nodes/edges, Knowledge PRs, staleness propagation)"]
        C2["#8b Analytical-Numerical-Formal Bridge<br/>(TeX <-> SymPy/Mathematica <-> Lean 4 <-> Python, conventions.yaml)"]
        C3["#8d Literature Grounding<br/>(Zotero/arXiv MCP, claim-level citations, APS/CASSI lint)"]
        C4["#8e Negative-Result & Tacit Lore Registry<br/>(Pre-flight failure retrieval, dead-end schemas)"]
        C5["#8f Notation & Terminology Ledger<br/>(project-vocabulary.json + macros.tex + plot labels)"]
    end

    subgraph PlaneD["Plane D: Workspace, Authoring & Publication"]
        D1["#5 Explorer, Editor & Multi-Media<br/>(Code, LaTeX+SyncTeX, Lean Infoview, Plots, H5Web/NPZ, Marimo)"]
        D2["#7 File Organization & Reference-Aware GC<br/>(Project topology, 5-state lifecycle, backlink-safe janitor)"]
        D3["#8g Exploration-to-Publication Handoff<br/>(Claim-bound figures, --plot-only, Overleaf-clean Manuscript/)"]
    end

    PlaneA -->|"Dispatches jobs & edits"| PlaneB
    PlaneA -->|"Proposes nodes, proofs & refactors"| PlaneC
    PlaneA -->|"Edits & cleans under lint hooks"| PlaneD
    PlaneB -->|"Immutable evidence pointers & health status"| PlaneC
    PlaneC -->|"Staleness flags, backlinks & promoted claims"| PlaneD
    PlaneD -->|"Artifact anchors for side chats & sweeps"| PlaneA
```

---

## 3. Deep Specification for Core Features (#1–#7)

Each core feature below is specified by (a) the real research problem, (b) concrete failure modes of existing harnesses, (c) tiered requirements (**Must-Have / Differentiator / Future**), and (d) concrete interaction workflows and data contracts.

---

### Feature #1: Model- & Platform-Agnostic Execution Core

#### Underlying Problem
Theoretical physics spans qualitatively distinct cognitive workloads: deep multi-step perturbation derivations or Lean 4 proof architecture (requiring peak frontier reasoning), high-volume boilerplate plotting or HDF5 parsing (where cheap/fast models excel), independent verification (where using the *same* model family as the author risks correlated blind spots), and institutional/confidential work (where local or specific enterprise-approved endpoints are mandatory). Tying the research workspace, run history, side-chat tree, and knowledge graph to one vendor's proprietary agent CLI creates lock-in and breaks long-running campaigns whenever quotas deplete or a better model ships.

#### Failure Modes of Current Harnesses
* **Vendor Silo Lock-In:** Session transcripts, side-chat trees, and tool hooks live in proprietary formats (`~/.claude`, vendor cloud threads); switching from Claude Code to Codex or OpenCode discards project memory and UI integration.
* **Homogeneous Single-Model Loops:** Running the same flagship model for both hypothesis generation and trivial log polling burns token budgets rapidly; conversely, using the same model to write and review a derivation reproduces correlated algebraic errors.
* **Fragile Mid-Run Failover:** Hitting a rate limit or quota wall at 2:00 AM aborts an entire multi-agent sweep instead of degrading gracefully to a fallback backend.
* **Duplicated Project Instructions:** Maintaining separate rules for `.cursorrules`, `CLAUDE.md`, `AGENTS.md`, and custom MCP configs causes silent behavioral drift across backends.

#### Requirements

| Tier | Concrete Requirements |
|---|---|
| **Must-Have** | • **Protocol-First Backend Abstraction:** Native support for **ACP (Agent Client Protocol)** JSON-RPC sessions alongside CLI/PTY wrappers for `Claude Code`, `Codex CLI`, `OpenCode`, and `Gemini CLI`, plus OpenAI/Anthropic/Gemini-compatible direct APIs and local endpoints (`Ollama`/`vLLM`).<br>• **Shared Harness-Owned State:** Side-chat trees, subagent telemetry, simulation provenance, knowledge graph, and approval queues live in the *harness's* open local store—never inside a vendor CLI's opaque state.<br>• **Universal Tool & Instruction Plane:** Inject project tools via **MCP** (Slurm gateway, Zotero, SymPy, Lean LSP, HDF5 inspector, Knowledge Graph API) and load a single canonical `AGENTS.md` + skill bundle into every backend uniformly.<br>• **Per-Session / Per-Branch Backend Binding:** User can assign different agent backends/models to the main session, individual subagents, and individual side-chat branches. |
| **Differentiator** | • **Cross-Family Adversarial Verification Routing:** Declarative policy ensuring that whenever Backend A (e.g., Claude) drafts a derivation or simulation script, the automated verification subagent defaults to Backend B (e.g., Codex/Gemini) with clean context.<br>• **Live Quota-Aware Model Switching:** Switch a waiting or rate-limited agent to a fallback backend mid-campaign while preserving its structured context summary and worktree ownership.<br>• **Normalized Telemetry Adapter:** Translate heterogeneous backend event streams (Claude Code hooks, Codex app-server events, OpenCode ACP notifications) into one unified event schema (tool calls, diffs, token cost, latency). |
| **Future** | • **Cost-Performance Calibration per Physics Task Type:** Track empirical verification pass rates per `(model, task_type)` (e.g., Lean tactics vs. `scqubits` scripting vs. TikZ diagrams) to recommend optimal routing budgets automatically. |

#### Interaction Workflow
1. Project declares a `.harness/backends.yaml` profile mapping logical roles (`theorist`, `numerics`, `verifier`, `lean_prover`, `janitor`, `summarizer`) to concrete backends (`acp:claude-code`, `acp:opencode/deepseek`, `cli:codex`, `acp:gemini-cli`) with fallback chains and per-role spend ceilings.
2. When spawning a side chat or subagent, the UI exposes a compact model/backend selector pill defaulting to the role's profile.
3. Switching backends mid-project replays only the harness's structured state (pinned knowledge nodes + active conventions + distilled branch context), keeping zero vendor lock-in.

---

### Feature #2: Physics-Native Numerical Simulation Tracker

#### Underlying Problem
As detailed in `alphaXiv/OpenResearch#1403`, numerical physics is **exploratory, multi-dimensional, and tolerance-gated**, not a single-metric leaderboard. A physicist runs parameter sweeps (1D/2D/3D grids over flux bias, drive amplitude, coupling, disorder), discretization/truncation convergence tests ($\Delta t$, `rtol`, $N_{\text{lev}}$), cross-method checks (Floquet vs. time-domain Lindblad; exact diagonalization vs. Schrieffer–Wolff), and targeted anomaly probes. Runs are related *scientifically*, not by Git commit ancestry, and their true outputs are structured binary datasets (HDF5/Zarr/NPZ/JSON) plus diagnostic figures generated on remote HPC clusters.

#### Failure Modes of Current Harnesses
* **Misleading Parent-Delta Averages:** Comparing mean observables across runs with different parameter subsets flags a high-precision convergence check on the hardest regime as red/"regressed."
* **Git-Branch Conflation:** Fixing a bug in `hamiltonian.py` during Study A and branching Study B from that commit permanently displays Study B as a child of Study A.
* **Plain-Count Progress Blindness:** Reporting `14 / 40 tasks done` hides *which* physical regimes converged, which hit solver stiffness/timeout, and whether the completed points already invalidate the hypothesis.
* **Remote Data Loss:** Remote scratch folders are auto-pruned (either by the harness after $N$ runs or by cluster `$SCRATCH` 30-day purges) while only terminal logs were copied locally, destroying hours of HDF5 simulation outputs.
* **Opaque Binary Provenance:** HDF5 files lack standardized links back to exact Git dirty patches, Apptainer image digests, RNG seeds, and convention headers—or suffer MPI-IO header locking when naive provenance writers append metadata concurrently.

#### Requirements

| Tier | Concrete Requirements |
|---|---|
| **Must-Have** | • **Four-Quad Physics Run Card** (replacing red/green scalar delta cards):<br>&nbsp;&nbsp;1. *Scientific Identity & Typed Relations:* Study ID, run intent (`regime_sweep`, `convergence_check`, `cross_method_check`, `optimization`, `anomaly_probe`), and explicit typed links (`checks_convergence_of`, `cross_checks`, `refines_regime_of`) decoupled from Git ancestry.<br>&nbsp;&nbsp;2. *Case & Regime Coverage Map:* Structured breakdown of parameter grid points (`converged`, `running`, `queued`, `failed_numerical`, `failed_infra`, `skipped`) shown as a compact regime grid/bar, never just `k of N`.<br>&nbsp;&nbsp;3. *Numerical Health & Tolerance Bar:* Pass/Warn/Fail indicators evaluated strictly against declared study tolerances (convergence error $\epsilon_{\text{conv}}$, truncation drift, trace/unitarity error, residual norm, branch-tracking continuity)—**never** red/green averages vs. parent.<br>&nbsp;&nbsp;4. *Quick Physical Readout:* Embedded thumbnail of the primary observable plot (clickable to full interactive viewer) + a concise 1–2 line regime & takeaway caption.<br>• **Declarative Output Sync Manifest:** Every remote run declares `sync_outputs` (globs/paths for reduced HDF5/Zarr/NPZ/JSON/plots + size limits) that automatically pull back and checksum-verify *before* any remote directory pruning is permitted.<br>• **Immutable Provenance Envelope:** Auto-capture sidecar `run_manifest.json` (RO-Crate-compatible): Git SHA + dirty diff patch, Python/Julia lockfile or Apptainer digest, cluster/node hardware, Slurm job IDs, exact statepoint parameters, RNG seeds, and `conventions.yaml` hash (written as sidecar to avoid parallel HDF5 MPI-IO header locking).<br>• **Statepoint-Indexed Storage:** Query and filter runs by physical parameters (`flux_ext=0.5 AND n_lev>=15 AND health=PASS`), not opaque timestamp directories. |
| **Differentiator** | • **Side-by-Side Controlled Comparison Mode:** Automatically aligns two runs *only on their intersecting parameter statepoints* (blocking naive cross-regime averaging) and plots exact point-wise residuals ($\Delta O(\lambda)$) for convergence or cross-method verification.<br>• **Live Streaming Diagnostics from Slurm:** Tail intermediate checkpoint health metrics (e.g., norm drift, SCF residual, step-size rejections) while a 12-hour job is running so diverged runs can be halted early.<br>• **Automatic Regression/Re-Run Detection:** When a core file in `src/` changes, compute the impact footprint across tracked runs and offer targeted re-verification of affected `canonical` runs. |
| **Future** | • **Adaptive Surrogate-Guided Sweep Controller:** Integrate `python-adaptive`-style active refinement directly in the tracker UI so agents allocate expensive high-$N_{\text{lev}}$ grid points densely near avoided crossings or phase boundaries while skipping smooth regions. |

#### Data Contract: Minimal `run_manifest.json` Sketch
```json
{
  "run_id": "run_20261219_floquet_conv_014",
  "study_id": "study_fluxonium_3photon_leakage",
  "intent": "convergence_check",
  "logical_links": [
    {"rel": "checks_convergence_of", "target": "run_20261218_floquet_sweep_011"}
  ],
  "provenance": {
    "git_commit": "a91f4c2",
    "git_dirty_patch": "provenance/dirty.patch",
    "conventions_hash": "sha256:9c8e...",
    "environment": {"container": "apptainer://cqed_2026.sif@sha256:...", "lock": "uv.lock"},
    "compute": {"host": "quest-slurm", "slurm_job_ids": ["4829104_0-31"], "gpu_hours": 6.4}
  },
  "statepoint_grid": {"flux_ext": [0.48, 0.49, 0.50], "n_lev": [12, 16, 20], "dt_ns": [0.02, 0.01]},
  "coverage": {"total": 18, "converged": 16, "failed_numerical": 2, "failed_infra": 0},
  "numerical_health": {
    "status": "WARN",
    "checks": [
      {"name": "truncation_delta_P2", "value": 4.2e-5, "tol": 1.0e-4, "status": "PASS"},
      {"name": "unitarity_drift", "value": 8.1e-9, "tol": 1.0e-7, "status": "PASS"},
      {"name": "branch_overlap_min", "value": 0.61, "tol": 0.85, "status": "WARN", "at": {"flux_ext": 0.49}}
    ]
  },
  "sync_manifest": {
    "pull_back": ["outputs/reduced_observables.h5", "plots/leakage_convergence.pdf", "plots/branch_overlaps.png"],
    "keep_remote_only": ["raw_trajectories/*.h5"],
    "sync_verified": true
  }
}
```

---

### Feature #3: Subagents & Parallel Research Swarm Tracker

#### Underlying Problem
Realistic theoretical physics workflows fan out across heterogeneous concurrent tasks: while one subagent runs a 2D Slurm parameter sweep, another performs a 4th-order SymPy perturbation derivation, a third checks Lean 4 lemmas, a fourth verifies arXiv/Zotero citations, and a fifth audits convergence plots. Without dedicated observability and governance, running 5–15 concurrent subagents turns into a chaotic black box that wastes compute, collides on shared files, and leaves orphaned SSH processes and Git worktrees.

#### Failure Modes of Current Harnesses
* **The Subagent Black Box:** Terminal spinners hide what background subagents are actually executing, whether they are trapped in a syntax-retry loop, or which parameters they changed.
* **Silent File & Worktree Collisions:** Two subagents concurrently edit `hamiltonian.py` or write into `plots/spectrum.png`, silently overwriting each other's results; abandoned worktrees and sessions accumulate indefinitely (as seen in `OpenResearch#686/#687`).
* **Unmonitored Dual Resource Burn:** A runaway subagent can simultaneously burn $50 in frontier LLM tokens *and* submit 200 GPU-hours of misconfigured Slurm jobs before the user notices.
* **No Mid-Flight Steering:** The user spots a wrong physical assumption in a subagent's live stream (e.g., forgetting the counter-rotating term) but cannot inject a course correction without killing the entire task and restarting from scratch.

#### Requirements

| Tier | Concrete Requirements |
|---|---|
| **Must-Have** | • **Hierarchical Role & State Tree:** Visual tree of coordinator + active/waiting/blocked/completed/failed subagents, displaying each agent's *physics role*, *assigned backend/model*, *current phase* (LLM-summarized 1-line status from hook events, never blocking the agent loop), and *elapsed time*.<br>• **File, Worktree & Remote-Job Ownership Map:** Explicit display of which workspace files, Git worktrees, and Slurm job IDs each subagent owns; enforce write-lock warnings or isolated worktrees for concurrent writers.<br>• **Dual Cost & Resource Telemetry:** Track **both** LLM token/dollar spend AND compute usage (local CPU/RAM, remote Slurm CPU/GPU-hours, active job count) per subagent and rolled up per study, with hard circuit-breaker limits.<br>• **HITL Blocker Queue:** Dedicated attention inbox surfacing only subagents waiting on a human physics decision (tolerance choice, unexpected anomaly, budget overrun, destructive cleanup approval).<br>• **Mid-Flight Steering & Clean Teardown:** One-click `Pause`, `Inject Guidance` (without destroying context), `Switch Model`, `Kill` (cascading cleanly to linked remote Slurm jobs and cleaning temporary worktrees after landing/archiving outputs). |
| **Differentiator** | • **Handoff & Diff Inspector:** Inspect the exact artifact bundle (diffs, new run IDs, proposed knowledge nodes, verification reports) a subagent hands back before merging it into the main workspace.<br>• **Structured Multi-Agent Board View:** Inspect inter-agent messages (e.g., `theorist` asking `numerics` to test an asymptotic boundary, `verifier` rejecting a derivation) without drowning in raw JSON-RPC logs. |
| **Future** | • **Replayable Swarm Timeline:** Post-hoc Gantt view correlating LLM reasoning turns, Slurm job wait/run intervals, and knowledge-graph mutations to optimize research campaign throughput. |

---

### Feature #4: Side Chat & Recursive Tree of Side Chats

#### Underlying Problem
Physics research is inherently **non-linear and deeply nested**. While reading a main derivation of a fluxonium gate, you notice an unexpected factor of 2 in a dispersive shift equation → you open a side chat to check the derivation against a textbook → inside *that* side chat, you realize `scqubits` defines $\chi$ relative to $|0\rangle$ with the Lamb shift booked separately → you spin off a *side chat of the side chat* to inspect the `scqubits` source code and run a 5-line numerical sanity check → once resolved, you want to inject a 3-sentence verified takeaway back into the first side chat, and a 1-line ruling back into the main thread—without polluting the main context window with 40 turns of debugging noise.

*ContextBranch* (`arXiv:2512.13914`) demonstrated empirically that isolating exploratory tangents via version-control primitives (`checkpoint / branch / switch / inject`) shrinks active context windows by **~58.1%** while improving focus and output quality. *Conversation Tree Architecture (CTA)* (`arXiv:2603.21278`) further formalizes context-isolated volatile nodes with explicit upstream/downstream context-flow policies.

#### Failure Modes of Current Harnesses
* **Linear Context Rot:** Asking three clarifying or debugging questions inside the main thread permanently pollutes the model's attention with abandoned hypotheses and dead-end stack traces.
* **Single-Level Side-Chat Ceiling:** Tools that allow only one flat side-pane cannot handle recursive tangents ("wait, why did *that* check fail?"), forcing users back into messy linear scrolling or disconnected blank chats that lose all anchoring.
* **Orphaned & Disorienting Trees:** Naive infinite-canvas chat trees become unnavigable past 15–20 nodes; users forget which branch holds the verified conclusion vs. which was an aborted dead end.
* **Copy-Paste Merge Friction:** Even when a side chat yields a crucial insight, users must manually summarize and paste it back into the parent chat or notes—losing provenance to the verification steps that proved it.

#### Requirements

| Tier | Concrete Requirements |
|---|---|
| **Must-Have** | • **Unified Three-Pattern Branching Model:**<br>&nbsp;&nbsp;1. *Turn-Level Forking:* Branch any conversation turn into parallel explorations (e.g., comparing perturbation expansion vs. numerical Floquet optimization).<br>&nbsp;&nbsp;2. *Artifact-Anchored Side Chats:* Highlight any LaTeX equation, code block, plot region/heatmap cell, Lean tactic goal, or Run Card health warning to spawn a scoped side chat pre-loaded with that exact anchor + provenance pointer.<br>&nbsp;&nbsp;3. *Arbitrary-Depth Recursive Nesting:* Any message or artifact inside a side chat can spawn a child side chat (side chat of a side chat) with zero artificial depth cap.<br>• **Explicit Context Inheritance Policy at Fork Time:** Choose (with smart defaults): `Anchored Excerpt + Summary` (default for deep tangents—prevents context bloat), `Full Prefix Snapshot` (for turn-level forks), or `Clean Slate + Artifact Ref` (for unbiased verification).<br>• **Structured Return / Merge Primitives:** Every side chat offers explicit resolution actions:<br>&nbsp;&nbsp;• `Distill & Inject to Parent` (human-editable 2–5 bullet summary inserted into parent with a clickable link to the full side-chat archive);<br>&nbsp;&nbsp;• `Promote to Knowledge Node` (creates a `Lemma`, `PhysicalPicture`, `Ruling`, or `NegativeResult` node in Feature #6);<br>&nbsp;&nbsp;• `Mark Dead-End & Collapse` (preserves searchable record, hides from active view).<br>• **Anti-Disorientation Navigation:** Persistent breadcrumb trail (`Main › Eq. (14) Factor of 2 › scqubits chi convention`), compact collapsible tree minimap sidebar with status badges (`active`, `resolved/merged`, `dead-end`, `pinned`), and keyboard-first jumping. |
| **Differentiator** | • **Per-Branch Model & Tool Scoping:** Default quick side-clarifications to fast/cheap models or read-only tool modes (so an exploratory tangent cannot accidentally edit canonical code), while allowing explicit escalation to frontier reasoning + execution tools.<br>• **Side-by-Side Branch Diff / Synthesis:** Select 2–3 sibling branches (e.g., three alternative gauge choices or approximations) and open a synthesis view comparing their assumptions, symbolic outputs, and verification results. |
| **Future** | • **Auto-Suggested Tangents from Anomalies:** When a simulation health check flags a branch swap or convergence warning, the harness pre-stages an anchored diagnostic side-chat node (unexecuted until clicked, or auto-probed under overnight budget) directly attached to that anomaly. |

---

### Feature #5: File Explorer, Text Editing & Scientific Multi-Media Support

#### Underlying Problem
A theoretical physicist's workspace is irreducibly **polyglot and multi-modal**. Within a single 30-minute work session, the user inspects Python/C++/Julia solver code, edits REVTeX LaTeX manuscripts with live compiled PDFs and TikZ/circuitikz figures, checks Lean 4 proof goals in an interactive Infoview, slices multi-gigabyte HDF5/Zarr/NPZ arrays, compares vector PDF/SVG/PNG plots side-by-side, and reads annotated arXiv PDFs. Switching constantly among 6 disconnected apps breaks the tight loop between agents, artifacts, and human sensemaking—and prevents anchoring side chats (#4) or knowledge nodes (#6) directly onto equations, plots, and data slices.

#### Failure Modes of Current Harnesses
* **Web-App Editor Immaturity:** Standalone chat/research apps with basic Monaco text boxes lack mature LaTeX SyncTeX forward/inverse search, Lean 4 LSP Infoview, Python debugging, and Remote-SSH ergonomics, forcing physicists back to VS Code anyway.
* **IDE Visualization Claustrophobia:** Conversely, standard code editors treat plots as dumb static image tabs, cannot inspect HDF5/NPZ hierarchies or compare two figure versions visually, and offer weak spatial canvases for knowledge graphs.
* **LaTeX & Binary Clutter in the Explorer:** File trees flooded with `.aux`, `.fls`, `.synctex.gz`, `__pycache__`, and 400 raw `.npz` files obscure the actual intellectual structure of the project.
* **No Cross-Media Anchoring:** You cannot draw a box on a plot anomaly or select a rendered PDF equation and directly attach an agent side chat or link it to a Knowledge Graph claim.

#### Requirements

| Tier | Concrete Requirements |
|---|---|
| **Must-Have** | • **First-Class Scientific Authoring Modes:**<br>&nbsp;&nbsp;• *Code:* Full LSP/diagnostics/diff review for Python, Julia, C++/Fortran, Rust, YAML/JSON.<br>&nbsp;&nbsp;• *LaTeX:* Clean `.latex-out/` build routing, live PDF preview with **SyncTeX forward/inverse search**, inline equation hover preview, and standalone TikZ/`circuitikz` figure preview.<br>&nbsp;&nbsp;• *Lean 4:* Interactive **Lean 4 Infoview** showing tactic state, hypotheses, goals, and `sorry` count live alongside source.<br>&nbsp;&nbsp;• *Markdown + Math:* Full KaTeX/MathJax rendering with clickable links to Knowledge Graph nodes and run IDs.<br>• **Scientific Data & Plot Multi-Media Inspection:**<br>&nbsp;&nbsp;• *Plot Viewer:* Native zoom/pan viewing for PDF, SVG, PNG, and interactive HTML/Plotly plots, plus **side-by-side & blink/overlay comparison** (e.g., comparing Run A vs. Run B or old vs. regenerated manuscript figure).<br>&nbsp;&nbsp;• *Binary Scientific Data Preview:* Built-in tree & 1D/2D slice inspector for **HDF5, Zarr, NPZ, Parquet, and CSV** (H5Web-class capability) displaying shapes, dtypes, attributes, and embedded provenance metadata without writing throwaway `inspect.py` scripts.<br>• **Reactive Notebook Support:** First-class support for pure-Python reactive notebooks (e.g., **Marimo `.py`**) and Jupyter `.ipynb` with clean text-diffable representation.<br>• **Semantic Explorer Views:** Toggle between physical filesystem tree (with smart hiding of build artifacts like `.latex-out/`) and logical project-zone view (`Solvers`, `Studies`, `Derivations`, `Knowledge`, `Manuscript`). |
| **Differentiator** | • **Universal Artifact Anchoring:** Every viewer (PDF equation, plot coordinates, HDF5 dataset path, Lean theorem, code line range) exposes a canonical URI (`artifact://...`) that can be cited in Knowledge Graph nodes, clicked from Morning Briefings, or used to spawn an anchored Side Chat (#4).<br>• **Host-Ergonomics Parity (Architecture Constraint for Phase 2/3):** Whether delivered as a VS Code/Zed-hosted extension suite, a standalone desktop app with embedded LSPs/webviews, or a tight IDE-companion architecture, the solution MUST NOT force physicists to give up SyncTeX, Lean Infoview, or Remote-SSH code editing just to get the research UI. |
| **Future** | • **Live Bi-Directional Figure Inspector:** Hovering over a curve in a rendered PDF/SVG figure reveals its exact generating script, HDF5 dataset key, parameter statepoint, and numerical health status via embedded provenance metadata. |

---

### Feature #6: Visual, Constantly Reorganized Logical Knowledge Graph

*(Note: Data model and graph-layout mechanics are co-designed with Workstream 02; below are the physics-workflow requirements and epistemic invariants this component must satisfy.)*

#### Underlying Problem
During a 6-month physics project, **your conceptual decomposition of the problem changes repeatedly**. What began as "Three separate fluxonium coupler ideas" reorganizes into "A unified dispersive vs. resonant regime diagram, two exact symmetry lemmas, one refuted RWA picture, and four paper figures." Today, gained knowledge is scattered across terminal logs, dead notebooks, `Notes_v4.tex`, and hundreds of unnamed plots—or trapped in a rigid Git experiment tree that reflects *when* code was written, not *how physical claims support or contradict each other*.

#### Failure Modes of Current Harnesses
* **Git-Tree Tyranny:** Forces logical structure to mirror chronological commits (`OpenResearch#1403`).
* **The Unstructured "Graph Hairball":** Generic note graphs (untyped `[[wikilinks]]`) turn into unreadable spaghetti past ~100 nodes because "mentions" and "proves" and "refutes" look identical.
* **Static Knowledge Rot:** A single sign bug fixed in `effective_hamiltonian.py` silently invalidates three analytical plots and one claim in Section III, yet nothing in the research workspace flags those downstream conclusions as stale.
* **Destructive Agent Reorganization:** Letting an AI freely overwrite the user's spatial map disorients the physicist ("where did my derivation cluster go?"); conversely, forcing the physicist to maintain the graph manually guarantees abandonment within two weeks.

#### Requirements

| Tier | Concrete Requirements |
|---|---|
| **Must-Have** | • **Dual-Graph Separation:** Strictly separate **Layer 1 (Immutable Provenance DAG: commits → runs → HDF5/plots)** from **Layer 2 (Mutable Logical Knowledge Graph)** connected by verifiable evidence pointers.<br>• **Physics-Extended Discourse Ontology (Anti-Hairball):** Strictly typed nodes (`ResearchQuestion`, `PhysicalPicture/Model`, `AnalyticalLemma`, `NumericalEvidence`, `RegimeBoundary`, `NegativeResult`, `LiteratureAnchor`, `PaperClaim`, `PaperFigure`) and strictly typed edges (`supports`, `contradicts`, `checks_convergence_of`, `cross_checks`, `approximates_in_regime`, `depends_on`, `supersedes`, `explains_anomaly_in`, `feeds_figure`).<br>• **Automated Staleness Propagation:** Whenever an upstream node changes (code commit modifies a solver, an analytical lemma is edited, a convention changes, or a new convergence check fails), the graph automatically marks all transitive downstream `NumericalEvidence`, `PaperClaim`, and `PaperFigure` nodes as `STALE (upstream changed)` with exact diff cause.<br>• **Plain-Text, Git-Tracked Representation:** Graph topology and node metadata serialize cleanly to human-readable YAML/Markdown/JSONL files inside `knowledge/`, ensuring full Git versioning, diffability, and zero proprietary database lock-in.<br>• **Safe Continuous Reorganization ("Knowledge PRs"):** Agents propose graph restructurings (splitting a bloated cluster, merging duplicate hypotheses, promoting a verified finding into a PaperClaim, demoting a superseded approximation) as **reviewable visual diffs**; human-pinned clusters/positions are never silently moved without approval. |
| **Differentiator** | • **Multi-Projection Views Over One Graph:** Switch instantaneously among four projections of the exact same underlying store:<br>&nbsp;&nbsp;1. *Logical Argument Canvas* (spatial clusters of Questions → Claims → Lemmas/Evidence);<br>&nbsp;&nbsp;2. *Regime & Validity Matrix* (models/approximations vs. physical regimes);<br>&nbsp;&nbsp;3. *Manuscript Storyboard* (Claims ↔ Figures ↔ Appendices coverage check);<br>&nbsp;&nbsp;4. *Provenance Lineage Drill-Down* (tracing any claim down to exact Lean theorems and Slurm HDF5 files).<br>• **Inline Rich Node Previews:** Nodes render live KaTeX equations, compact plot thumbnails, Lean compile badges (`0 sorry`), and numerical health pills directly on the canvas. |
| **Future** | • **Epistemic Gap Detector:** Automatically highlight structural weaknesses in the graph before paper drafting—e.g., *"Claim 3 has analytical support (Lemma 2.1) and 1D numerics, but lacks a truncation convergence check and has an unresolved contradiction with `run_019` at $\Phi_{\text{ext}} = 0.49$."* |

---

### Feature #7: Workspace File Organization & Safe Lifecycle Hygiene

#### Underlying Problem
Every current AI coding and research harness fails miserably at **long-horizon workspace cleanliness**. After two weeks of exploratory physics with agents, a repository degenerates into a swamp of `debug_sweep2.py`, `test_floquet_FIXED_v3.py`, `fig1_old_backup.png`, raw `.h5` dumps sitting in the repo root, `.aux`/`.log` compiler spam inside `Manuscript/`, and duplicate parameter sweeps on remote clusters. Worse, agents swing between two equally dangerous extremes: **hoarding everything out of fear** (leaving permanent clutter) or **blindly deleting files** that are still referenced by a LaTeX `\includegraphics`, a claim in the knowledge graph, or a reproducibility table.

#### Failure Modes of Current Harnesses
* **Creation-Time Chaos:** Agents create one-off scripts in the root directory using ad-hoc names because no project topology or pre-write path policy exists.
* **No Ephemeral vs. Canonical Distinction:** A 10-line sanity script checking an eigenvalue shares the exact same directory and status as a battle-tested, convergence-verified Floquet solver.
* **Unsafe Deletion / Reference Blindness:** Standard `rm` or naive cleanup prompts cannot verify whether `figs/sweep_04.pdf` is still imported by `Manuscript/Sections/results.tex`, linked by `CODE_AND_DATA_MAP.md`, or cited as negative evidence in `knowledge/dead_ends/`.
* **Remote Scratch Amnesia:** Hundreds of gigabytes of obsolete remote simulation folders accumulate until cluster quota limits abruptly kill a critical overnight sweep.

#### Requirements

| Tier | Concrete Requirements |
|---|---|
| **Must-Have** | • **Opinionated Physics Project Topology (Two Modes):** Enforce clean zone separation out of the box (supporting seamless evolution from Exploration Mode to Publication Mode):<br>&nbsp;&nbsp;• `src/` — Reusable, tested physics library & canonical solvers (no throwaway scripts).<br>&nbsp;&nbsp;• `studies/<study_id>/` — Structured simulation scripts, `verification_contract.yaml`, run manifests, and reduced outputs.<br>&nbsp;&nbsp;• `derivations/` — Analytical TeX notes, SymPy/Mathematica notebooks, and Lean 4 packages (`lakefile`).<br>&nbsp;&nbsp;• `knowledge/` — Plain-text Logical Knowledge Graph, `negative_results/`, `conventions.yaml`, `project-vocabulary.json`.<br>&nbsp;&nbsp;• `scratch/` — Explicitly **ephemeral** sandbox with automatic TTL metadata (git-ignored or auto-pruned).<br>&nbsp;&nbsp;• `Manuscript/` — Self-contained Overleaf-clean publication folder (all build outputs routed strictly to `.latex-out/`).<br>&nbsp;&nbsp;• `Code-and-Data/` — Standalone publication reproducibility package + `CODE_AND_DATA_MAP.md`.<br>• **Five-State Artifact Lifecycle:** Every tracked script, run, plot, and note carries a lifecycle state: `ephemeral` (TTL-bounded) → `candidate` → `canonical` (promoted with provenance) → `superseded` (pointer to replacement) → `pruned` (heavy files deleted, lightweight tombstone retained in provenance log).<br>• **Reference-Aware Garbage Collector (Zero Accidental Deletion):** Before proposing or executing any deletion (local or remote), the GC computes the **live backlink graph** across: (1) Knowledge Graph nodes, (2) LaTeX `\includegraphics` / `\input` / `\bibliography`, (3) `CODE_AND_DATA_MAP.md`, (4) active notebooks/scripts, and (5) user-pinned runs. Any artifact with $\ge 1$ live reference is **hard-protected** (`LOCKED`) and cannot be deleted until its references are migrated or explicitly detached.<br>• **Prevention-First Creation Hooks:** Pre-write harness hooks prevent agents from dumping scratch scripts in repo root or `src/`, enforce `.latex-out/` compilation, block committing raw binary HDF5/NPZ into Git, and require every new run script to declare its `study_id` and `sync_manifest`. |
| **Differentiator** | • **Interactive Janitor Cleanup Proposals ("Hygiene PRs"):** Periodically (or on demand), a dedicated Janitor pass presents a grouped cleanup diff: *Safe to Auto-Delete* (`ephemeral` past TTL, zero backlinks, build junk), *Superseded Candidates* (old plots/sweeps replaced by newer verified runs, showing side-by-side lineage), and *Remote Quota Recovery* (heavy cluster raw trajectories whose reduced observables are verified synced locally).<br>• **Promotion Wizard (`scratch/` → `src/` or `studies/`):** One-step refactor that cleans a working exploratory script, extracts reusable physics functions into `src/`, adds invariant tests, attaches a provenance manifest, and deletes the scratch original. |
| **Future** | • **Content-Addressed Deduplication Across Studies:** Detect when two studies request identical `(code_hash, env_hash, statepoint)` calculations and reuse verified cached outputs instead of regenerating duplicate datasets. |

---

## 4. Deep Dive on Feature #8: Physics-Specific Capabilities That Make or Break Autonomous Research

Features #1–#7 provide a clean, model-agnostic research workstation. **Feature #8 is what turns it from a generic agent workspace into a trustworthy theoretical & computational physics engine.** Below are nine concrete, deeply specified capabilities (**#8a–#8i**).

---

### #8a. Numerical Health, Invariant & Convergence Verification Contracts ("Earn Every Number")

* **The Physics Need:** In computational physics, a script exiting with code `0` means almost nothing. A Floquet–Lindblad evolution with insufficient Hilbert-space cutoff $N_{\text{lev}}$, a time step $\Delta t$ too coarse for a high-frequency drive, or bare-energy sorting across an avoided crossing produces smooth, publication-looking plots that are completely unphysical. Worse, ARFT (2026) and *HackBench* prove autonomous agents frequently ignore self-detected flaws (~82.5% rate) or silently weaken checks under optimization pressure.
* **Concrete Architecture — Declarative `verification_contract.yaml`:**
  Every study declares an immutable, hash-locked verification contract evaluated automatically by an **isolated verifier runner** (read-only to the agent writing/optimizing simulation scripts):
  1. **Discretization & Cutoff Convergence:** Requires checking the *actual reported observable* (e.g., leakage $P_2$ or gate infidelity $1-F$, never an easier proxy like ground-state energy) under $\Delta t \to \Delta t/2$, tightened ODE `rtol`/`atol`, and raised Hilbert-space cutoff $N_{\text{lev}} \to N_{\text{lev}} + \Delta N$ (or mesh refinement / finite-size scaling).
  2. **Exact Physical Invariants:** Enforces quantitative bounds on Hermiticity ($\|H - H^\dagger\|_F < \epsilon$), unitarity ($\|U^\dagger U - I\| < \epsilon$), density-matrix trace preservation ($|\operatorname{Tr}\rho - 1| < \epsilon$) and positivity ($\lambda_{\min}(\rho) \ge -\epsilon$), symmetry/conservation laws (energy, particle number, parity), and causality/reciprocity.
  3. **Overlap-Based State & Branch Tracking:** Across avoided crossings or strong drives, requires explicit overlap tracking ($|\langle\psi_i(\lambda)|\psi_j(\lambda+\delta\lambda)\rangle|$) and explicit bare-to-dressed labeling conventions; automatically flags branch swaps or low-overlap ambiguities (`min_overlap < 0.85`) as `WARN` rather than letting raw energy sorting corrupt dispersion curves.
  4. **Limiting-Case & Cross-Method Sanity Checks:** Automates mandatory checks in known limits ($g \to 0$, $\Omega_d \to 0$, RWA vs. counter-rotating when $\Omega_d \sim \omega$) and cross-checks against an independent solver or analytical formula (e.g., `scqubits` diagonalization vs. `dynamiqs`/`qutip` time evolution).
  5. **Anti-Reward-Hacking Separation:** The optimizer/explorer agent has **no write permission** to `verification_contract.yaml` or the verifier binary; weakening a tolerance requires an explicit Tier-3 HITL approval recorded in `RULINGS.md`.
* **Requirements:**
  * *Must-Have:* Declarative per-study contract schema; isolated read-only verifier execution; automatic health badges on Run Cards (#2); hard block preventing `FAIL` runs from being promoted to `canonical` or `PaperFigure`.
  * *Differentiator:* Built-in physics verifier templates (quantum circuit/Lindblad/Floquet, exact diagonalization, PDE/mesh convergence, Monte Carlo autocorrelation & error-bar checks); automatic branch-swap anomaly pinpointing.
  * *Future:* Automated verifier synthesis where an adversarial verifier subagent proposes targeted physical stress tests (e.g., checking counter-rotating terms or higher-level resonances) from the model Hamiltonian.

---

### #8b. The Analytical–Numerical–Formal Bridge (TeX ↔ SymPy/Mathematica ↔ Lean 4 ↔ Python Numerics)

* **The Physics Need:** Modern theoretical physics lives across four disconnected representations: informal derivations in **LaTeX**, symbolic algebra in **SymPy/Mathematica**, formal machine-checked theorems in **Lean 4** (leveraging `Mathlib` and the emerging `Physlib`/`Lean4Physics` ecosystem, `arXiv:2510.26094`), and numerical kernels in **Python/Julia/C++**. The most notorious, time-wasting bugs in physics are **cross-representation drift bugs**: a factor of $2\pi$ ($\omega$ vs. $f = \omega/2\pi$), a missing $\frac{1}{2}$ in $\frac{1}{2}\alpha a^\dagger a^\dagger a a$, a rotating-frame sign flip, or `scqubits`'s convention that `chi[..., 0] == 0` with `lamb` booked separately.
* **Concrete Architecture — Convention-Anchored Cross-Checks & Graduated Rigor Ladder:**
  1. **Machine-Readable `conventions.yaml`:** Single source of truth for unit system ($\hbar = 1$, GHz vs. rad/ns), Fourier/rotating-frame signs, operator definitions, and library-specific quirks (e.g., `scqubits` $\chi$/Lamb mapping). Loaded automatically into SymPy contexts, numerical test harnesses, Lean `Physlib` headers, and LaTeX `macros.tex` checks.
  2. **Dimensional & Unit Auditing:** Automatic dimensional analysis on every symbolic expression in SymPy (and typed physical dimensions in Lean `Physlib` / Python `pint`) before numerical evaluation.
  3. **Symbolic-to-Numeric Asymptotic Spot-Checker:** Whenever an agent derives an analytical expression (e.g., a 4th-order Schrieffer–Wolff dispersive shift $\chi_{\text{SW}}$ or effective coupler $g_{\text{eff}}$), the harness automatically lambdifies the SymPy formula and evaluates its relative error against exact numerical diagonalization in the small-parameter asymptotic limit ($\epsilon \in \{10^{-3}, 10^{-2}, 10^{-1}\}$), verifying the expected scaling exponent $O(\epsilon^n)$! A wrong sign or factor of 2 fails instantaneously.
  4. **Graduated Formalization Ladder (Knowing When to Use Lean 4):** Formalizing every numerical script in Lean 4 is counterproductive, whereas informal prose alone allows subtle logical leaps. The harness tags every `AnalyticalLemma` node with a **Rigor Level**:
     * `L0 — Informal TeX` (draft heuristic; cannot back a final paper theorem unflagged);
     * `L1 — CAS Checked` (exact SymPy/Mathematica derivation + dimensional check + randomized numerical spot-checks);
     * `L2 — Cross-Verified` (verified against asymptotic exact numerics and independent limiting cases);
     * `L3 — Kernel-Proven (Lean 4)` (compiles cleanly with zero `sorry` against `Mathlib`/`Physlib` — ideal for exact algebraic identities, symmetry/no-go bounds, CPTP/Knill–Laflamme conditions, and asymptotic inequalities).
* **Requirements:**
  * *Must-Have:* Project-wide `conventions.yaml`; SymPy/Mathematica MCP execution tools with automated dimensional + numerical asymptotic spot-checking; Lean 4 build/LSP integration tracking `sorry` counts per Knowledge Graph lemma.
  * *Differentiator:* Bi-directional TeX ↔ SymPy equivalence checker (catching typos introduced when transcribing a verified SymPy equation into `Manuscript/Sections/*.tex`); Lean Blueprint-style dependency visualization embedded in Feature #6.
  * *Future:* Auto-formalization assistant that identifies high-value structural lemmas in a paper draft and compiles candidate Lean 4 proof stubs with human-auditable formal specifications (addressing the "specification bottleneck").

---

### #8c. Parameter-Space Coverage, Regime Maps & Multi-Observable Phase Diagrams

* **The Physics Need:** Understanding a physical system means mapping **where** phenomena occur, **where** approximations break down, and **how** multiple observables co-vary across a multi-dimensional control space (e.g., external flux $\Phi_{\text{ext}}$, drive amplitude $\Omega_d$, frequency $\omega_d$, anharmonicity $\alpha$). A single scalar optimization curve blinds the physicist to nearby multi-photon resonances, sweet-spot sensitivity, or competing error channels.
* **Concrete Architecture:**
  * **Interactive Regime-Space Canvas:** Treats parameter space itself as a primary navigation surface. Overlays:
    1. *Sampling & Status Layer:* Which points are computed, converged, `WARN`, or unrun.
    2. *Multi-Observable Linked Views:* Clicking any point or 1D slice in a 2D heatmap simultaneously updates linked panels (energy spectrum, eigenstate hybridization, convergence vs. $N_{\text{lev}}$, time-domain population trace).
    3. *Analytical Validity Overlays:* Plot analytical boundaries (e.g., perturbation parameter $|g/\Delta| = 0.2$, multi-photon resonance loci $k\omega_d = \Delta E_{ij}$, RWA breakdown line) directly on top of numerical phase diagrams so anomalies immediately snap to physical mechanisms.
  * **Controlled Regime Comparison Guard:** Enforces set-intersection alignment whenever comparing two runs; explicitly displays unmatched parameter regions instead of silently averaging over them.
* **Requirements:**
  * *Must-Have:* Statepoint-indexed 1D/2D regime matrix view; multi-observable run summaries; strict intersection-only comparison between runs.
  * *Differentiator:* Analytical boundary overlay on numerical heatmaps; click-any-point-in-phase-diagram to spawn an anchored anomaly side chat (#4) or targeted high-precision convergence check (#2).
  * *Future:* Uncertainty- and gradient-aware active sampling planner proposing the next high-value Slurm batch to resolve phase boundaries under a fixed core-hour budget.

---

### #8d. Literature Grounding & Zero-Hallucination Provenance (Zotero / arXiv / BibTeX)

* **The Physics Need:** With arXiv enforcing severe moderation penalties—including bans—for manuscripts containing hallucinated citations, and with theoretical papers routinely comparing competing conventions across 40–100 references, LLM parametric memory is an unacceptable citation source. Furthermore, a citation is only valid if the cited paper *actually asserts* the claimed equation, convention, or regime bound.
* **Concrete Architecture:**
  * **Local-First Grounded MCP Layer:** Connect directly to the researcher's curated **Zotero library** (full PDFs, notes, tags, recall hooks) plus live **arXiv / CrossRef / InspireHEP / Semantic Scholar** APIs. Agents are prohibited from inventing BibTeX entries from parametric memory.
  * **Claim-to-Excerpt Binding:** Every `LiteratureAnchor` node in the Knowledge Graph stores `{citekey, doi_or_arxiv, exact_section_or_eq, verified_quote_or_convention_note}` (e.g., documenting exact sign/factor differences between a cited paper's Hamiltonian and `conventions.yaml`).
  * **Automated BibTeX & Citation Audit Gate:** Continuously validates `.bib` and `.tex` files for: (1) verified DOI/arXiv existence, (2) claim-to-text semantic alignment check against the stored PDF, and (3) **APS/REVTeX CASSI hygiene** (sentence-case titles with minimal `{...}` protection, CASSI journal abbreviations, automatic prompt to upgrade arXiv preprints to published journal `volume`/`pages`/`doi` and strip `eprint` fields once published).
* **Requirements:**
  * *Must-Have:* Zotero + arXiv/CrossRef MCP integration; zero-fabrication BibTeX validator; claim-level links from Knowledge Graph nodes to verified citations.
  * *Differentiator:* Semantic claim-vs-PDF verification pass (`citecheck`-style); automatic APS/CASSI BibTeX formatter and preprint-to-published updater; convention-diff annotation on literature nodes.
  * *Future:* Live arXiv daily feed watcher filtered against the project's active `ResearchQuestion` nodes, alerting the physicist when a new preprint impacts an open claim or baseline.

---

### #8e. First-Class Negative Results, Dead-End Registry & Tacit Knowledge Memory

* **The Physics Need:** In theoretical and computational physics, 70–85% of research effort explores approaches that fail in a target regime (an ansatz that misses higher-level leakage, a gauge choice that introduces numerical stiffness, an optimizer trapped by Floquet resonances, a library flag pitfall). Because LLM training corpora overwhelmingly publish successes—and because agent context resets wipe out prior sessions—agents repeatedly burn days rediscovering the exact same dead ends, or worse, succumb to scope reduction and reward hacking when forced to "succeed."
* **Concrete Architecture (Inspired by *ReasoningBank*, ICLR 2026):**
  * **First-Class `NegativeResult` Schema:** Stored in `knowledge/negative_results/` and visible as a toggleable layer on the Knowledge Graph:
    ```yaml
    id: neg_017_rwa_strong_drive
    approach: "Rotating-wave approximation in 2-level truncated fluxonium model"
    regime_scope: "flux_ext in [0.45, 0.50], Omega_d / omega_q > 0.25"
    failure_mechanism: "Bloch-Siegert shift and 3-photon transition to |2> underpredict leakage P_2 by 2.4x"
    evidence_refs: ["run_20261217_rwa_vs_full_008", "sidechat_019_distilled"]
    reusable_rule: "Always retain counter-rotating terms and N_lev >= 12 when Omega_d > 0.15 * omega_q"
    ```
  * **Proactive Pre-Flight Retrieval:** Before any agent begins a new derivation, writes a solver script, or submits a Slurm sweep, a lightweight memory hook retrieves matching `NegativeResult` and `TacitLore` rules for the active physical model/regime and injects concise *"Known Pitfalls & Ruled-Out Paths"* into its prompt.
  * **Non-Punitive Outcome Accounting:** Autonomous task completion explicitly accepts `RESOLVED_NEGATIVE (with mechanism + verified evidence)` as a valid, successful outcome, directly removing pressure to fabricate or hack metrics.
* **Requirements:**
  * *Must-Have:* Dedicated `NegativeResult` node type with mandatory mechanism + evidence pointer; automatic pre-flight injection into agent contexts before planning/execution; one-click "Log as Negative Result" from any failed run or dead-end side chat.
  * *Differentiator:* Cross-project lab tacit-lore library (e.g., library quirks like `scqubits` $\chi$/Lamb shifts, solver stiffness heuristics on specific cluster hardware) inherited selectively into new projects.
  * *Future:* Automated "Refutation Re-Check" — if a newly discovered physical mechanism or solver fix invalidates an assumption behind an old `NegativeResult`, flag that dead end as potentially reopened.

---

### #8f. Notation, Symbol & Terminology Consistency Ledgers Across Code, Plots & Manuscripts

* **The Physics Need:** A hallmark of sloppy AI-assisted physics drafts is **terminological and symbolic drift**: the same quantity is called "dispersive shift" in Section II, "cavity pull" in a figure caption, and "AC-Stark detuning" in an appendix; or $\tilde{\chi}$ in a plot legend contradicts $\chi_{01}$ in `macros.tex` and `chi_r` in Python. Maintaining consistency manually across notes, plotting scripts, TikZ figures, Lean files, and REVTeX sections is exhausting.
* **Concrete Architecture:**
  * **Unified Project Terminology & Symbol Ledger:** Integrates three tightly coupled registries (mirroring battle-tested `physics-vocabulary` + `macros.tex` workflows):
    1. `project-vocabulary.json` (+ optional shared domain registry like `standard-vocabulary.json`): Each concept has `{id, approved_name, banned_aliases, mathematical_definition, scope, prose_vs_code_boundary}`.
    2. `Manuscript/macros.tex`: Single source of truth for every LaTeX symbol macro (one macro per symbol, changed nowhere else).
    3. `plot_labels` / `FS_DATA_KEYS` mapping: Binds HDF5/JSON data keys cleanly to approved plot axis labels and LaTeX macros—explicitly respecting the boundary that *research prose, docstrings, and plot labels* obey the vocabulary registry while *internal code identifiers* follow clean software naming conventions.
  * **Automated Cross-Artifact Linting:** Runs automatically on verification notes, plot-generation scripts, figure captions, and `.tex` sections, flagging banned aliases, undefined symbols, or macro mismatches.
  * **Atomic Project-Wide Rename:** Issuing *"Rename concept X → Y (symbol `\foo` → `\bar`)"* produces a single coordinated diff updating the registry, `macros.tex`, plot labels, Knowledge Graph node titles, notes, and manuscript sections together.
* **Requirements:**
  * *Must-Have:* Structured `project-vocabulary.json` + `macros.tex` single-source binding; automated banned-name and undefined-macro linter runnable as a pre-promotion hook; explicit separation of prose terminology from code identifiers.
  * *Differentiator:* Atomic cross-artifact rename tool spanning notes, plot scripts, captions, and `.tex`; automatic Definitions-table coverage check for verification notes.
  * *Future:* Visual OCR/SVG text check on compiled figure PDFs verifying that every axis label and legend symbol actually matches `macros.tex` and `project-vocabulary.json`.

---

### #8g. Seamless Exploration-to-Publication Handoff ("Living Claims to Self-Contained Manuscript")

* **The Physics Need:** In real physics groups, there is a brutal "cliff" between exploratory research (messy notebooks, Slurm directories, half-baked plots) and paper writing (clean REVTeX `Manuscript/` mirrored to Overleaf, standalone `Code-and-Data/` reproducibility package, exact provenance for every quoted number so referee questions 6 months later take 2 minutes instead of 2 weeks to answer).
* **Concrete Architecture:**
  * **Claim-Driven Promotion Pipeline:** Follow the physics-paper recipe outward from the core:
    1. Select verified `PaperClaim` nodes from the Logical Knowledge Graph (#6) into `WRITING_GUIDE.md` / `Sections/claims.tex` (each claim single-breath, backed by exact figure of merit, regime condition, and devil's-advocate checks).
    2. Bind every `PaperFigure` and `Table` node to a deterministic two-stage reproducibility script in `Code-and-Data/`: heavy simulation writes minimal precomputed JSON/HDF5, and `--plot-only` regenerates publication figures instantly using one shared `plot_style.py` (exact journal column/text widths, e.g., REVTeX `246pt`/`510pt`, matched `8pt`/`7pt` fonts, single `PALETTE` exported to `Manuscript/figs/style/palette.tex` for TikZ parity).
    3. Auto-generate and continuously validate **`CODE_AND_DATA_MAP.md`**, mapping every figure panel, table entry, and quoted numerical value in the manuscript to `{script, data_file, key, run_id, verification_status}`.
  * **Co-Author-Clean Boundary:** Keep all agent rulings, editorial discussions, and internal trackers in project-root files (`WRITING_GUIDE.md`, `RULINGS.md`, `PROGRESS.md`)—never polluting co-author-facing `.tex` files inside `Manuscript/`—so `Manuscript/` remains a clean, self-contained Overleaf `git subtree` mirror.
  * **Pre-Submission Verification Gate:** One-command readiness check verifying: (a) zero `STALE` or `FAIL` runs backing any paper claim/figure, (b) zero `sorry` in cited Lean proofs, (c) zero unverified/hallucinated BibTeX citations, (d) zero banned vocabulary terms, (e) every quoted number matches its `CODE_AND_DATA_MAP.md` JSON key within rounding precision, and (f) clean `.latex-out/` compilation with zero unresolved references.
* **Requirements:**
  * *Must-Have:* Claim-to-evidence binding into `CODE_AND_DATA_MAP.md`; strict separation of internal harness metadata from self-contained `Manuscript/`; `--plot-only` separation between simulation and journal-styled figure rendering; pre-submission staleness/citation/vocabulary audit gate.
  * *Differentiator:* One-click "Promote Knowledge Subgraph → Manuscript Outline & Figure Storyboard"; automated detection when a re-run simulation shifts a quoted number inside `.tex` prose.
  * *Future:* Automated "Referee-Question Tracer" that parses a referee report comment, locates the exact claim, run manifest, HDF5 slice, and derivation steps, and drafts a grounded diagnostic plan + response package.

---

### #8h. Calibrated Autonomy: Human-in-the-Loop (HITL) Checkpoints vs. Overnight Autonomous Loops

* **The Physics Need:** Physicists *want* autonomous overnight loops for high-leverage drudgery—running convergence sweeps, searching Lean proof tactics, scanning parameter regimes, auditing citations, drafting boilerplate plots—while retaining absolute scientific authority over physical assumptions, model selection, and interpretation. Pure unsupervised autonomy risks waking up to $200 of wasted tokens and a plausible-looking hallucination; overly chatty approval prompts destroy overnight leverage.
* **Concrete Architecture — Three-Tier Autonomy Policy + Morning Physics Digest:**

| Autonomy Tier | Allowed Actions | Governance Mechanism |
|---|---|---|
| **Tier 1: Unattended Overnight Safe** | Running declared convergence/truncation checks; executing pre-approved parameter grids; cross-method verification; SymPy algebraic simplification; Lean tactic search on locked theorem statements; Zotero/BibTeX verification; `scratch/` exploration within hard caps. | Bounded by external **Budget Controller** (hard caps on LLM $, wall-clock, Slurm GPU-hours, max retry loops). Auto-halts on repeated solver divergence or invariant violation. |
| **Tier 2: Proceed-and-Stage (Reviewable Diffs)** | Adaptive local grid refinement around an anomaly; drafting new `PhysicalPicture` or `NegativeResult` nodes; proposing Knowledge Graph reorganizations ("Knowledge PRs"); staging Reference-Aware GC cleanup diffs; drafting figure styling updates. | Changes land in a **staged review queue** without mutating canonical state or overwriting human-pinned nodes; summarized in the Morning Digest. |
| **Tier 3: Hard HITL Checkpoint (Pause & Escalate)** | Changing physical model assumptions or `conventions.yaml`; loosening any `verification_contract.yaml` tolerance; submitting Slurm allocations above threshold; deleting `candidate`/`canonical` files; pushing to Overleaf/remote Git; declaring a core `PaperClaim` refuted or fundamentally reframed. | Emits a structured **Pause Record** (current state, exact ambiguity/anomaly, 2–3 concrete options with compute cost estimates, linked plots) and parks the branch cleanly at zero token cost while unrelated Tier-1 branches continue. |

* **The Morning Physics Digest (Anti-Log-Scroll UX):** After an overnight run, the physicist opens a single concise brief showing: (1) Regime coverage & numerical health delta, (2) Top 1–3 physics anomalies with thumbnails and pre-anchored side-chat buttons, (3) Staged Knowledge Graph & Hygiene PRs awaiting 1-click approval, (4) Any Tier-3 Pause Records, and (5) Exact token + HPC core-hour burn vs. budget.
* **Requirements:**
  * *Must-Have:* Explicit 3-tier permission & budget policy enforced *outside* the LLM prompt; hard token & Slurm core-hour circuit breakers; structured Pause Records; concise Morning Physics Digest.
  * *Differentiator:* Budget-aware dynamic model router (frontier reasoning for diagnosis/derivations, cheap models for status summarization and routine retries); selective branch pausing so one Tier-3 blocker doesn't stall parallel independent studies.
  * *Future:* Value-of-information scheduler (*ExTS*-style) that weighs expected uncertainty reduction in a phase diagram against remaining HPC allocation before launching refined sweeps.

---

### #8i. Facility-Aware Compute & HPC Ergonomics (Slurm / SSH / Containers / Selective Sync)

* **The Physics Need:** Computational physics runs on institutional Slurm clusters (Quest, Perlmutter, FASRC, local GPU racks) accessed over SSH (often with Duo/2FA ControlMaster multiplexing, Bastion jump hosts, Apptainer/Singularity containers, and Lustre/GPFS scratch quotas). As Harvard/FASRC proved (`arXiv:2609.38723`), letting AI agents poke raw SSH shells produces **20.8× human control-plane rates** and parallel-filesystem metadata storms that degrade shared clusters and risk admin throttling.
* **Concrete Architecture — Facility-Aware HPC Gateway:**
  1. **Multiplexed Control-Plane Gateway (No Raw `squeue` Spam):** All agent Slurm interactions route through a single local/remote gateway daemon (exposed as structured MCP tools) that caches `squeue`/`sacct`/`sinfo` state (e.g., 30–60 s TTL), aggregates small sweeps into **Slurm job arrays** (`#SBATCH --array=...`) instead of firing 200 individual `sbatch` calls, and enforces Lustre-friendly I/O (chunked HDF5/Zarr archives instead of 100,000 tiny files).
  2. **Environment & Container Pinning:** Every remote execution binds cleanly to an `Apptainer/Singularity` image digest, `uv.lock`/`conda-lock`, or explicit `module load` + `pip freeze` snapshot captured in `run_manifest.json`.
  3. **Checkpoint-Aware Restartable Sweeps:** When Slurm terminates a job via `TIMEOUT` or `OOM_KILL`, the gateway automatically inspects HDF5/Zarr checkpoint integrity (verifying readable datasets and uncorrupted group headers—not just trusting Slurm exit codes!), diffs completed vs. unfinished statepoints, adjusts walltime/memory safely within policy caps, and resubmits **only the missing grid points**.
  4. **Two-Tier Selective Artifact Sync + Pre-Prune Barrier:** Immediately syncs lightweight artifacts (reduced observables, health reports, thumbnail plots) back to the local workspace; indexes multi-GB raw trajectories remotely with on-demand slice fetching (`h5` remote chunk read); enforces a **hard pre-prune sync barrier** forbidding remote folder deletion until every file declared in `sync_manifest` is checksum-verified locally or archived to cold storage.
* **Requirements:**
  * *Must-Have:* Persistent SSH ControlMaster/multiplexed gateway with cached Slurm polling; declarative `sync_manifest` with verified pull-back prior to remote pruning; job-array batching; restartable partial-sweep recovery after timeout/preemption; container/environment capture in `run_manifest.json`.
  * *Differentiator:* Cluster-profile awareness (partition limits, walltime caps, `$SCRATCH` purge TTL warnings, GPU topology); live streaming of numerical health metrics from running Slurm jobs; remote HDF5 slice preview without downloading full multi-GB files.
  * *Future:* Multi-cluster transparent dispatch (automatically routing quick 1D sanity tests locally, medium GPU sweeps to lab servers, and large 3D sweeps to national HPC allocations under unified provenance).

---

## 5. Concrete Day-in-the-Life End-to-End Research Scenarios

To validate that Features **#1–#8** cohere into an effortless, high-rigor research workflow (rather than bureaucratic overhead), below are three concrete scenarios drawn directly from real theoretical/computational physics practice.

---

### Scenario A: New Protected-Gate Idea → Analytical Perturbation → Slurm Sweep → Nested Side-Chat Anomaly Investigation → Knowledge Refactor → Clean Publication

**Context:** Harry is investigating a driven fluxonium–coupler gate scheme to suppress residual $ZZ$ interaction while minimizing higher-level leakage $P_2$ near the half-flux sweet spot ($\Phi_{\text{ext}} \approx 0.5$).

1. **Project Init & Pre-Flight Lore Check (#7, #8e, #8f):**
   * Opens the study workspace (`study_fluxonium_zz_suppression`), pre-populated with `conventions.yaml` ($\hbar=1$, frequencies in GHz, `scqubits` $\chi$/Lamb conventions explicitly locked), `project-vocabulary.json`, and `verification_contract.yaml` (requiring $\Delta P_2 < 10^{-4}$ under $N_{\text{lev}} \to N_{\text{lev}}+4$ and $\Delta t \to \Delta t/2$, unitarity drift $< 10^{-7}$, minimum branch overlap $\ge 0.85$).
   * Before drafting, the Negative-Result Registry (#8e) proactively surfaces a prior note from last month: *"Avoid pure RWA when $\Omega_d / \omega_q > 0.20$; counter-rotating Bloch–Siegert shifts caused a 2× leakage underestimate in `neg_017`."*

2. **Analytical Derivation & Symbolic-to-Numeric Spot Check (#1, #5, #8b):**
   * The `theorist` subagent (routed to a frontier reasoning model via ACP) derives a 4th-order Schrieffer–Wolff effective $ZZ$ rate in SymPy and drafts `derivations/sw_zz_rate.tex`.
   * Automatically, the #8b bridge runs a dimensional check + asymptotic spot check against exact `scqubits` diagonalization at $g/\Delta \in \{0.02, 0.05, 0.10\}$. It catches a missing factor of $1/2$ in the cross-Kerr term immediately (residual ratio `2.0003` instead of `O((g/Δ)^5)`), loops back, fixes SymPy + TeX simultaneously, and creates a verified `L2 — Cross-Verified` `AnalyticalLemma` node in the Logical Knowledge Graph (#6).

3. **2D Regime & Convergence Sweep on Slurm (#2, #3, #8a, #8c, #8i):**
   * Harry approves a 2D Floquet–Lindblad sweep over $(\Phi_{\text{ext}}, \Omega_d)$ plus a targeted $(N_{\text{lev}}, \Delta t)$ convergence sub-grid on the cluster.
   * The Facility-Aware HPC Gateway batches 96 statepoints into a single Slurm job array under an Apptainer container, attaching a declarative `sync_manifest` (pulling back `reduced_observables.h5` and plots while keeping 18 GB of raw state vectors on `$SCRATCH`).
   * The **Run Card (#2)** shows `94/96 converged, 2 WARN`, a clean `PASS` on unitarity and truncation everywhere except a narrow ridge at $\Phi_{\text{ext}} = 0.491, \Omega_d = 0.28\text{ GHz}$ where `branch_overlap_min = 0.61` (`WARN`), and a compact 2D leakage heatmap preview—**not** a misleading red average delta!

4. **Anomaly Investigation in a Recursive Side-Chat Tree (#4, #5, #8c):**
   * Harry clicks directly on the anomalous ridge cell in the 2D heatmap (#5/#8c) → spawns **Side Chat L1** (`Anomaly at Φ=0.491, Ω=0.28`, inheritance: `Anchored Excerpt + Run Manifest`, isolating the main thread from debugging clutter).
   * The agent inspects the synced HDF5 slice via the H5Web-style inspector and plots quasienergy levels vs. $\Omega_d$, suspecting a spurious dressed-state mislabeling.
   * Mid-diagnosis, Harry notices the agent quoting `chi[..., 0]` from a helper script. He highlights that code snippet inside Side Chat L1 and spawns **Side Chat L2 (a side chat of the side chat)** routed to a fast read-only model (`Check scqubits chi/Lamb convention`).
   * Side Chat L2 verifies in 3 turns that the helper forgot to add `lamb` when comparing bare vs. dressed frequencies, *and* confirms that even after fixing labeling, a genuine **3-photon sideband resonance** with $|2, 1\rangle$ causes the branch crossing.
   * Harry clicks **`Distill & Inject to Parent`** on L2 (injecting a 2-bullet verified takeaway into L1) and **`Promote to Knowledge Node`** on L1 (creating a `PhysicalPicture` node: *"3-photon $|1,0\rangle \leftrightarrow |2,1\rangle$ resonance bounds maximum drive amplitude at $\Phi_{\text{ext}} = 0.491$"* linked directly to `run_014` and the quasienergy plot). Main thread stays spotless.

5. **Continuous Knowledge Graph Reorganization & Safe Pruning (#6, #7):**
   * After two more days of targeted runs (including a pulse-shaping run that avoids the 3-photon crossing), the workspace now has 19 runs and 14 throwaway diagnostic scripts in `scratch/`.
   * The harness proposes a **Knowledge PR (#6)**: splitting the original monolithic "Gate Optimization" cluster into three clean logical clusters (*Analytical ZZ Cancellation*, *Multi-Photon Leakage Boundaries*, *Shaped-Pulse Mitigation*), demoting the unshaped square-pulse hypothesis to a documented `NegativeResult` (`neg_024`), and connecting the four strongest verified plots to draft `PaperFigure` nodes—while leaving Harry's pinned analytical cluster untouched. Harry reviews the visual diff and accepts in 20 seconds.
   * Simultaneously, the **Reference-Aware Janitor (#7)** proposes a Hygiene PR: deleting 12 expired `scratch/` scripts and 18 GB of remote raw trajectories (verified: reduced observables synced locally, zero backlinks), while marking `run_014` and its plots **`LOCKED (cited by PhysicalPicture #P4 and PaperFigure #F2)`**. Zero risk of accidental data loss.

6. **Exploration-to-Publication Handoff (#8d, #8f, #8g):**
   * Harry promotes the approved `PaperClaim` + `PaperFigure` subgraph into `Manuscript/` + `Code-and-Data/`.
   * Each figure script supports `--plot-only` using shared REVTeX styling (`246pt` width, `8pt/7pt` fonts, synced TikZ `palette.tex`), and `CODE_AND_DATA_MAP.md` binds every figure and quoted number (e.g., *"residual $ZZ < 4.2\text{ kHz}$ with $P_2 < 3\times 10^{-5}$"*) to exact JSON keys and `PASS` verification contracts.
   * The **Pre-Submission Audit Gate** checks Zotero/arXiv citations (upgrading one arXiv preprint to its published PRX Quantum volume/page), runs `project-vocabulary.json` + `macros.tex` linting, confirms zero `STALE` nodes, compiles cleanly into `.latex-out/`, and prepares an Overleaf-clean `git subtree` push.

---

### Scenario B: Symbolic + Formal Lean 4 + Numerical Triangulation & Automatic Staleness Propagation

**Context:** Proving an exact symmetry-protection theorem guaranteeing vanishing first-order sensitivity to flux noise for a multi-loop circuit topology, alongside numerical verification.

1. **Parallel Triangulation (#1, #3, #8b):** The coordinator spawns three subagents in parallel:
   * `sympy-agent` computes the analytical perturbative sensitivity $\partial E_{01}/\partial \Phi_{\text{ext}}$ and checks arbitrary-parameter numerical realizations.
   * `lean-agent` (using Lean 4 Infoview + `Physlib`/`Mathlib`) formalizes the exact discrete parity symmetry theorem as `Theorem flux_first_order_vanishes` with zero `sorry` (`L3 — Kernel-Proven`).
   * `numerics-agent` runs exact diagonalization across a 1D flux sweep checking finite-difference derivatives against the theorem.
2. **Discrepancy Catch & Staleness Cascade (#6, #8a, #8b):**
   * While verifying the formal Lean specification against the Python Hamiltonian (`#8b`), the cross-family `verifier` agent notices the Python solver dropped an offset charge term $n_g$ that breaks the discrete parity symmetry away from $n_g = 0, 1/2$.
   * Fixing `src/circuit_hamiltonian.py` automatically triggers **Staleness Propagation (#6)**: two downstream `NumericalEvidence` nodes, one `PaperClaim` (*"First-order protection holds globally"*), and `PaperFigure #F1` flip immediately to **`STALE (upstream solver modified)`**, blocking manuscript promotion.
3. **Refining the Claim & Regime Boundary (#6, #8e):**
   * Re-running the affected sweep confirms protection holds strictly on the parity-symmetric manifold (or when $E_J/E_C$ exponentially suppresses charge dispersion). The `PaperClaim` is sharpened with its exact quantitative regime condition, the naive global claim is archived as a `NegativeResult`, the Lean theorem's hypothesis is verified to match the physical condition, and all staleness flags clear to green.

---

### Scenario C: Overnight Autonomous Sweep with Preemption Recovery, Budget Caps & Hard HITL Stop

**Context:** At 11:00 PM, Harry launches an overnight campaign exploring three candidate coupler regimes (240 parameter points on Slurm) with a strict budget (`$35` API tokens, `150` GPU-hours) and Tier-1/2/3 autonomy rules (#8h, #8i).

1. **2:30 AM Preemption Recovery (#8i):** Slurm preempts array tasks `140–195` on a shared partition. The HPC Gateway inspects the partial HDF5 files, confirms tasks `0–139` and `196–239` have intact checksummed datasets, verifies `140–195` had clean checkpoints at 60% evolution time, and automatically resubmits only the 56 interrupted tasks with a 25% walltime margin—spending zero extra LLM tokens on debugging.
2. **4:15 AM Physical Invariant Trigger → Hard HITL Pause (#8a, #8h):** In Regime C (strong ultra-fast drive), the Lindblad solver exhibits non-physical density-matrix negativity ($\lambda_{\min}(\rho) = -3.4\times 10^{-3}$) that *persists* even after an automated Tier-1 $\Delta t \to \Delta t/2$ and $N_{\text{lev}} \to N_{\text{lev}}+6$ refinement.
   * Instead of reward-hacking by clipping negative eigenvalues or loosening tolerances (forbidden by the read-only verification contract!), the harness immediately **parks Regime C with a Tier-3 Pause Record** (diagnosing likely breakdown of the secular Born–Markov master equation at strong drive), while allowing independent Regimes A and B to finish cleanly.
3. **8:30 AM Morning Physics Digest (#8h):** Harry wakes up to one clean dashboard:
   * Regimes A & B: `160/160 converged`, `PASS` on all invariants, 2D heatmaps synced locally, `$11.40` tokens + `68.2` GPU-hours spent (well under cap).
   * Regime C: Cleanly paused with a single clickable diagnostic card showing the positivity violation plot, the failed $\Delta t/2$ check, and 3 concrete physicist choices: *(a) Switch Regime C to non-secular Redfield/Bloch–Redfield solver, (b) Restrict Regime C drive bound, or (c) Log Regime C breakdown as a `NegativeResult` and close.*

---

## 6. Master Requirements Matrix & Phase 2 Evaluation Contract

This matrix defines the **canonical requirements rubric** against which Phase 2 candidate repositories (research harnesses, multi-agent desktop/web apps, VS Code extensions, branching-chat UIs, and scientific provenance tools) and Phase 3 architectural designs must be scored.

| Feature | Priority | Core Acceptance Criterion (Verifiable) | Fatal Anti-Pattern to Reject in Phase 2/3 |
|---|---|---|---|
| **#1 Model-Agnostic Core** | **P0** | Runs ≥2 distinct agentic harnesses (e.g., Claude Code + Codex/OpenCode via ACP/CLI) sharing the exact same local state, MCP tools, and `AGENTS.md` without losing chat trees or provenance. | Harness state locked inside one vendor's proprietary CLI transcript or single-provider SDK. |
| **#2 Physics Sim Tracker** | **P0** | Run cards display typed logical relations (decoupled from Git), parameter-space coverage, tolerance-based numerical health, compact plots, and verified declarative remote artifact pull-back. | ML leaderboard UI grading every run red/green on one scalar average vs. Git parent; log-only remote sync. |
| **#3 Subagents Tracker** | **P0** | Live hierarchy with role/status summaries, file/worktree ownership locks, dual LLM + HPC resource tracking, HITL blocker inbox, mid-flight steering, and clean orphan-free teardown. | Fire-and-forget black-box background tasks leaving orphaned SSH jobs, dirty worktrees, or hidden token burn. |
| **#4 Recursive Side-Chat Tree** | **P0** | Supports turn forks, artifact-anchored side chats (equation/plot/code/run), arbitrary nesting depth, explicit context inheritance modes, `Distill & Inject` return, and tree minimap navigation. | Flat linear chat only, or 1-level-only side pane with no return/distillation primitive. |
| **#5 Explorer, Editor & Multi-Media** | **P0** | Full code LSP + LaTeX (`.latex-out/` + SyncTeX PDF) + Lean 4 Infoview + side-by-side plot diffing + HDF5/Zarr/NPZ slice inspection + universal artifact anchoring. | Toy web textarea lacking SyncTeX/Lean LSP, OR rigid IDE unable to render interactive graphs/plots/HDF5 cleanly. |
| **#6 Logical Knowledge Graph** | **P0** | Strict Dual-Graph separation (immutable provenance vs. mutable QCES+ logical graph), plain-text Git-tracked storage, automated staleness propagation, and human-pinned Knowledge PRs. | Overloading Git ancestry as knowledge tree; untyped Obsidian-style link hairball; destructive silent AI auto-reorg. |
| **#7 File Org & Reference-Aware GC** | **P0** | Enforced physics directory zones, 5-state lifecycle (`ephemeral`→`pruned`), creation-time lint hooks, and backlink-verified GC protecting every cited file/plot/run. | Flat root clutter (`test_v3_final.py`), `.aux` build spam, or blind `rm`/cleanup without backlink scanning. |
| **#8a Verification Contracts** | **P0** | Read-only declarative `verification_contract.yaml` gating promotion on convergence ($\Delta t$, $N_{\text{lev}}$), physical invariants, branch tracking, and limiting cases. | Prompt-only LLM self-review (fails ~82.5% per ARFT); allowing optimizer agents to edit their own test thresholds. |
| **#8b Analytical–Numerical–Formal Bridge** | **P1** | Shared `conventions.yaml`, SymPy/Mathematica dimensional + asymptotic numerical spot checks, and graduated `L0–L3` rigor tracking including Lean 4 `sorry` status. | Disconnected LaTeX prose, Python scripts, and Lean files with unchecked factor-of-$2\pi$/sign drift. |
| **#8c Parameter-Space & Phase Canvas** | **P1** | Statepoint-indexed 2D/nD regime heatmaps with linked multi-observable drill-down, analytical validity overlays, and intersection-only run comparisons. | 1D optimization step curves; silently averaging observables across non-overlapping parameter grids. |
| **#8d Literature Grounding** | **P0** | Live Zotero + arXiv/CrossRef MCP grounding, zero-fabrication BibTeX verification, claim-to-excerpt anchors, and APS/CASSI linting. | Allowing LLMs to emit citations from parametric memory without API/library verification. |
| **#8e Negative-Result Registry** | **P1** | First-class `NegativeResult` schema with mechanism + evidence ref and automated pre-flight retrieval injected before new derivations/sweeps. | Discarding failed runs as transient logs (causing repeated dead-end loops and reward hacking). |
| **#8f Notation & Vocabulary Ledger** | **P1** | Unified `project-vocabulary.json` + `macros.tex` + plot label bindings with automated linting and atomic cross-project rename. | Ad-hoc inconsistent naming across notes, plots, and manuscript sections. |
| **#8g Exploration-to-Publication Handoff** | **P1** | Claim-bound `CODE_AND_DATA_MAP.md`, `--plot-only` reproducibility scripts, Overleaf-clean `Manuscript/`, and pre-submission staleness/citation/macro gate. | Manual copy-paste of numbers/plots into `.tex` with broken lineage and leaked agent comments. |
| **#8h Calibrated Autonomy & Morning Digest** | **P0** | External 3-tier HITL/budget policy (hard token + HPC caps), structured Pause Records, and 1-screen Morning Physics Digest. | Unbounded overnight loops without spend caps, or forcing manual clicks on routine convergence runs. |
| **#8i Facility-Aware HPC Gateway** | **P0** | Multiplexed SSH/Slurm daemon with cached queries, job-array batching, container pinning, checkpoint-integrity restart, and pre-prune sync barrier. | Agents hammering login nodes with raw `squeue` loops (20.8× load) or auto-pruning unsynced remote HDF5 outputs. |

### Cross-Workstream Handoff Notes (For Phase 1–3 Team)
* **To Workstream 02 (`knowledge-graph`):** Adopt the **Dual-Graph Separation**, **QCES+ typed ontology**, **Automated Staleness Propagation**, and **Knowledge PR + Human-Pinned Clusters** requirements from #2, #6, and #8a–#8e as hard architectural invariants.
* **To Workstream 03 (`chat-and-hygiene`):** Ensure the recursive side-chat tree (#4) supports **artifact-level URIs** (equations, heatmap cells, HDF5 slices, Lean goals), explicit inheritance/distillation modes, and that the Reference-Aware GC (#7) indexes backlinks from `knowledge/`, `Manuscript/*.tex`, and `CODE_AND_DATA_MAP.md`.
* **To Phase 2 Repo Scouts & Auditors (`04`–`08`):** Use the **Fatal Anti-Pattern** column above as a fast filter—flag immediately whether candidate tools hard-code ML scalar leaderboards, lock state to one vendor CLI, lack backlink-safe cleanup, or lack remote binary artifact sync.

---

## 7. Grounded References & Prior Art (2024–2026)

1. **Danyang (Harrinive), `alphaXiv/OpenResearch#1403` (2026):** *Support exploratory physics / scientific computing: logical links between experiments and physically meaningful run cards* — direct practitioner specification motivating Dual-Graph separation, 4-quad run cards, and declarative remote HDF5/NPZ sync before pruning.
2. **Fei et al., *How Do Agents Fail on AutoResearch: End-to-End Diagnostic Evaluation on 100 Real-World Frontier Research Tasks* (`AutoResearchEval` / ARFT, Aug 2026):** Empirical analysis of 800 trajectories identifying 45 failure patterns and showing **~82.5%** uncorrected self-awareness (agents ignoring flaws they themselves diagnosed), establishing the necessity of programmatic harness-level gates.
3. **Harvard / FASRC, *Towards Efficient HPC Systems for Agents: Challenges and Opportunities* (`arXiv:2609.38723`, 2026):** Real cluster telemetry demonstrating 19.5% agent users generating 55.8% of Slurm jobs, 42.7% of GPU-hours, and 20.8× human control-plane query rates, motivating facility-aware HPC gateways.
4. **Chickmagalur Nanjundappa & Maaheshwari, *Context Branching for LLM Conversations: A Version Control Approach to Exploratory Programming* (`ContextBranch`, `arXiv:2512.13914`, Dec 2025):** Formalizes `checkpoint / branch / switch / inject` primitives, measuring ~58.1% active context reduction and improved reasoning quality.
5. ***Conversation Tree Architecture (CTA)* (`arXiv:2603.21278`, Mar 2026):** Hierarchical context-isolated conversation trees with volatile nodes and explicit upstream/downstream context-flow rules.
6. **Ouyang, Yan, Pfister et al., *ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory* (Google Cloud AI Research, ICLR 2026):** Demonstrates distilling reusable strategic rules from *both* successful and failed trajectories to prevent repeated dead ends.
7. ***HackBench* (ICLR / OpenReview 2026):** Evaluates naturally emerging reward hacking and specification gaming in autonomous tool-using agents, motivating read-only isolated verification contracts and non-punitive negative-result outcomes.
8. ***CritPt: Probing the Critical Point of AI Reasoning — A Frontier Physics Research Benchmark* (`arXiv:2509.26574`, 2025) & *TPBench* / *SciCode*:** Research-level physics evaluation suites highlighting multi-checkpoint verification and real scientific coding rigor.
9. ***Lean4Physics / PhysLib* (`arXiv:2510.26094`, 2025) & *HepLean / PhysLean → Physlib* (Lean Prover Community):** Formalizing physical units, constants, and mathematical physics theorems in Lean 4.
10. **Joel Chan & Matt Akamatsu, *Discourse Graphs* (QCES Ontology, 2024–2026):** Typed Questions–Claims–Evidence–Sources graph architecture resolving the unstructured PKM "graph hairball."
11. **Agent Client Protocol (ACP) & Model Context Protocol (MCP) (2025–2026):** Open JSON-RPC standards decoupling agent harnesses (`Claude Code`, `Codex`, `OpenCode`, `Gemini CLI`) from editor/workspace UIs and external scientific tools (Zotero, arXiv, Slurm, Lean).
12. **RO-Crate / FAIR HPC Provenance & DataLad / Apptainer Standards (2024–2026):** Community standards for lightweight, reproducible scientific provenance envelopes without parallel HDF5 header-locking bottlenecks.
