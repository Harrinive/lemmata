# Workstream 03: Side-Chat Trees, Subagent Observability, Workspace UX & Reference-Aware File Hygiene

**Scope:** Architectural specification and Phase 2 evaluation rubric for Features **#4** (Side Chats & Tree of Side Chats), **#3** (Subagents Tracker & Swarm Observability), **#5** (File Explorer, Editing & Multi-Media), and **#7** (Workspace Organization & Safe Reference-Aware Garbage Collection) in a future autonomous/co-piloted theoretical and computational physics research harness.

**Alignment:** Interfaces directly with **Workstream 01** (overall physics workflow & #8 additions) and **Workstream 02** (Dual-Graph Architecture: immutable Layer 1 Provenance DAG + mutable Layer 2 Epistemic Knowledge Graph).

---

## Executive Summary: One Coherent Hygiene Architecture

Features #4, #3, #5, and #7 look like four separate UI checklists in generic coding tools. In theoretical and computational physics, they are four faces of a single problem: **preventing cognitive, computational, and filesystem entropy during long-horizon non-linear research.**

1. **Context Hygiene (#4 — Recursive Side-Chat Trees):** Unifies *turn-level branching*, *artifact-anchored side chats* (equations, plot anomalies, run cards, Lean goals), and *arbitrary-depth side-chat trees* into one `ChatTreeNode` DAG with explicit context-inheritance policies (`full_prefix_snapshot` engineered for 50–90% LLM KV-prefix cache hits vs. `distilled_summary` vs. `anchor_only`) and structured **Distill & Merge Back** actions into parent threads or the Epistemic Knowledge Graph (#6).
2. **Execution Hygiene (#3 — Physics-Grade Subagents Tracker):** Solves operator overload across 5–20 parallel local + remote HPC/Slurm subagents with a normalized state machine (explicitly distinguishing `waiting_on_hpc` from `running` and `blocked_needs_human`), file/worktree ownership maps, cost + compute circuit breakers, a centralized Attention Inbox, transactional code/artifact handoffs (preventing lost detached worktree commits), and atomic cascade teardown (eliminating gigabyte orphan sessions and run dirs).
3. **Inspection & Authoring Ergonomics (#5 — Hybrid "Control Plane + IDE Plane"):** Rejects both the *"re-invent VS Code in Electron/Tauri"* trap (which breaks Lean 4 InfoView widgets and LaTeX+SyncTeX) and the *"pure VS Code extension"* ceiling (where Webview IPC and fixed layouts cripple spatial knowledge graphs and multi-session orchestration). Recommends a **Local Research Core Daemon** driving both a **Standalone Research Control Plane** (side-chat trees, swarm mission control, epistemic graph, `@h5web/app` / DuckDB-Wasm / plot comparator previews) and a **Thin VS Code / Positron / Cursor Companion Extension** (LaTeX Workshop, official `vscode-lean4` InfoView, Python/Marimo debugging, Remote-SSH, plus hotkey selection-to-side-chat IPC).
4. **Filesystem Hygiene (#7 — Zone Topology + Reference-Aware GC):** Replaces agent dumping grounds with a 7-zone physics project layout (`src/`, `derivations/`, `studies/`, `knowledge/`, `manuscript/`, `scratch/`, `.harness/`), an explicit artifact lifecycle (`ephemeral → candidate → canonical → superseded → quarantined → pruned`), creation-time harness hooks (`PreToolUse`/`PostToolUse` zone bouncers), and a **Mark-and-Sweep Reference-Aware Garbage Collector** modeled on Nix GC roots and `dvc gc`. Any artifact reachable from Knowledge Graph nodes, TeX `\includegraphics`/`\input`, code/Lean imports, human pins, active side chats, or unsynced remote manifests is **hard-protected** against deletion; everything else flows through reversible 14-day soft-delete quarantine and reviewable Janitor Agent cleanup plans.

```mermaid
flowchart LR
    subgraph ControlPlane["Research Control Plane (Web / Tauri)"]
        SCT["#4 Side-Chat Tree & Anchor Engine"]
        SUB["#3 Subagents Tracker & Attention Inbox"]
        PREV["#5 Rich Scientific Previews (H5Web / DuckDB / Plots)"]
        KG["#6 Epistemic Knowledge Graph"]
    end

    subgraph IDEPlane["IDE Authoring Plane (VS Code / Cursor Companion)"]
        TEX["LaTeX Workshop + SyncTeX"]
        LEAN["Official Lean 4 InfoView"]
        CODE["Python / Marimo / Remote-SSH"]
    end

    subgraph CoreDaemon["Local Research Core Daemon (ACP / MCP / Hooks)"]
        REG[("Workspace Registry SQLite")]
        HOOKS["#7 Pre/Post-Tool Hygiene Hooks"]
        GC["#7 Reference-Aware GC & Janitor Agent"]
        RUN["Local Worktrees + Remote Slurm/SSH"]
    end

    SCT <-->|"session/fork + distill"| REG
    SCT -->|"Promote Finding"| KG
    SUB <-->|"ACP / Hook Events"| RUN
    SUB -->|"Transactional Handoff"| HOOKS
    IDEPlane <-->|"Local WS/IPC + Selection Anchor"| CoreDaemon
    PREV -->|"Click-drag Plot Anchor"| SCT
    KG & TEX & CODE & RUN -->|"GC Roots (Reachability)"| GC
    HOOKS --> REG
    GC -->|"14-day Soft-Delete Quarantine"| REG
```

---

## 1. Side Chats & Tree of Side Chats (Feature #4)

### 1.1 Why Linear Chat Breaks Down in Physics Research

HCI literature on non-linear LLM interfaces—most notably **Sensecape** (Suh et al., ACM UIST '23) and **Graphologue** (Jiang et al., ACM UIST '23)—established that linear append-only transcripts conflate two incompatible cognitive phases: **foraging** (divergent tangents, sanity checks, alternative derivations) and **sensemaking** (converging on a coherent physical argument).

In computational and theoretical physics, linear chat causes acute **logical context poisoning ("context rot")**:
- Suppose a main thread is designing a fluxonium CZ gate. A plot shows an unexpected fidelity dip at $\Phi_{\text{ext}} = 0.48\,\Phi_0$. Investigating whether it is a Fock-space truncation artifact, a missing counter-rotating Bloch-Siegert term, or a bug in `qutip` solver tolerances takes 15 turns and 35k tokens of stack traces, SymPy dumps, and HDF5 slices.
- Running that tangent inside the main chat permanently bloats the parent context window, degrades subsequent reasoning quality, and forces the user to scroll past dead ends.
- Conversely, opening a disconnected new chat forces manual copy-pasting of equations, parameter sets, and file paths—and leaves behind a sidebar graveyard of `quick-check`, `test-2`, and `tmp` chats (documented directly in `alphaXiv/OpenResearch` issues `#424`, `#525`, `#867`, `#930`, `#1341`, `#1355`).

### 1.2 Unifying Three Distinct Patterns into One Data Model

Existing tools implement fragments of non-linear chat in incompatible ways:
- **Turn-level branching** (`socketteer/loom`, LibreChat forking with *Visible / Related / All* scopes, Open WebUI version arrows, ChatGPT/Claude message edits, `OpenResearch#1355`, ACP v2 `session/fork`) duplicates or splits from a past message turn.
- **Temporary side chats** (`OpenResearch#424`, Codex side-chat flow) snapshot the parent conversation at the current point so the user can ask quick questions without interrupting the running agent, later extended via Promote (`#525`), Send-to-Main (`#867`), and Rename/Delete (`#1341`).
- **Spatial canvas / recursive trees** (Sensecape, RabbitHole, Loom multiverse) allow arbitrary nesting, but frequently drown users in 2D graph sprawl.

Our harness **unifies all three patterns into a single `ChatTreeNode` DAG** (an $N$-ary tree of conversation threads augmented with typed *distill/merge* back-edges):

| Pattern | Trigger Mechanism | Anchor Object | Default Context Policy | Default Lifecycle |
| :--- | :--- | :--- | :--- | :--- |
| **(a) Turn-Level Branch** | "Fork from Turn $T_k$" or "Try with another model/harness" | `parent_turn_index = k` | `full_prefix_snapshot` (same model) or `distilled_summary` (cross-model) | `active` (persistent sibling branch) |
| **(b) Anchored Contextual Side Chat** | Highlight LaTeX eq, click-drag plot anomaly, select code/Lean goal, click Run Card (#2) or KG Node (#6) | Structured `AnchorRef` (URI + span/bbox + content hash) | `full_prefix_snapshot` (depth 1, parent < 40k tok) or `anchor_only` (fresh-eyes check) | `ephemeral` (auto-collapses on close unless promoted or distilled) |
| **(c) Recursive Side-Chat Tree** | Trigger (a) or (b) *inside any existing side chat* to arbitrary depth $d \ge 2$ | Parent `node_id` + `parent_turn_index` + optional `AnchorRef` | Auto-escalates to `distilled_summary` when inherited tokens > threshold | Inherits parent group; collapses cleanly into parent badge when resolved |

#### Concrete Physics Tree Example
```text
[Root] Fluxonium 2-Qubit CZ Gate Optimization (18 turns, Claude)
 ├── [Anchored: Plot fig_fid_scan.png bbox(0.46..0.50)] Side Chat 1: "Fidelity dip at Φ=0.48: artifact or real?"
 │    ├── [Anchored: Run #14 H5 spectrum] Side Chat 1.1: "Check n_cut=110 vs 150 convergence"
 │    │    └── ✓ Distilled → Side Chat 1 ("Converged to <1e-6; dip is physical avoided crossing")
 │    └── [Anchored: derivations/tex/eff_H.tex#L42-L58] Side Chat 1.2: "SymPy check of counter-rotating term"
 │         └── ✓ Distilled → Side Chat 1 & Promoted → KG Node [Lemma: Bloch-Siegert 14 MHz shift]
 │    └── ✓ Distilled → Root@T19 ("Dip is physical |02⟩-|11⟩ hybridization shifted 14 MHz by Bloch-Siegert")
 └── [Turn-Branch @ T12, Codex] Branch 2: "Alternative flat-top Gaussian vs. DRAG pulse envelope"
```

### 1.3 Core Schema & Context Inheritance Policies (KV Prefix Cache Engineering)

```typescript
interface ChatTreeNode {
  node_id: string;                      // UUIDv7 (time-sortable)
  root_id: string;                      // Top-level research thread
  parent_node_id: string | null;
  parent_turn_index: number | null;     // Immutable fork point in parent
  depth: number;                        // 0 = root, 1 = side chat, 2+ = nested
  kind: "root" | "turn_branch" | "anchored_side_chat" | "playground_scratch";
  title: string;                        // Editable anytime (fixes OpenResearch#1341)
  anchor?: {
    type: "text_span" | "latex_eq" | "plot_region" | "code_range"
        | "lean_goal" | "run_card" | "kg_node" | "pdf_excerpt";
    target_uri: string;                 // e.g. "studies/cz/runs/r14/plots/fid.png" or "chat://root#t14"
    selector: Record<string, unknown>;  // line range, LaTeX AST id, normalized bbox [x,y,w,h], Lean goal JSON
    content_hash: string;               // Detects if underlying file/plot changed later
    excerpt_preview: string;
  };
  inheritance: {
    policy: "full_prefix_snapshot" | "distilled_summary" | "anchor_only" | "selective_cherry_pick";
    snapshot_turn_count: number;
    inherited_tokens: number;
    cache_breakpoint_turn?: number;     // Exact turn where KV prefix cache marker sits
    parent_drift_turns: number;         // Live counter: parent turns added after fork
  };
  harness_binding: {
    provider: "claude_code" | "codex" | "opencode" | "gemini_cli" | "acp";
    model: string;
    native_session_id: string | null;   // Tracked for cascade deletion (OpenResearch#686)
    workspace_mode: "read_only" | "shared_dir" | "git_worktree";
  };
  lifecycle: "ephemeral" | "active" | "distilled_and_closed" | "promoted_to_root" | "archived";
  merge_records: Array<{
    target: "parent_chat" | "knowledge_graph" | "manuscript_note";
    target_id: string;
    distilled_summary: string;
    created_at: string;
  }>;
}
```

#### Context Inheritance Policies & Prompt-Cache Mechanics

A non-obvious systems insight from 2025–2026 LLM inference is that **branching cost is governed by KV / prompt prefix caching** (Anthropic explicit `cache_control: {type: "ephemeral"}` with 5m/1h TTL; OpenAI automatic prefix caching & `prompt_cache_key`):

1. **`full_prefix_snapshot` (Cache-Optimal Default for Depth 1, Same Model):**
   - Takes a point-in-time read-only snapshot of parent turns $[0 \dots k]$ (never silently mutating as parent continues, per `OpenResearch#424`).
   - **Critical ordering rule (Static-First Layout):** The harness MUST keep the exact parent system prompt, tool definitions, and turns $[0 \dots k]$ byte-identical at the start of the payload, placing the cache breakpoint at turn $k$, and appending the `<side-chat-anchor>` instruction block *strictly after* turn $k$. Injecting a dynamic timestamp or modifying the system prompt at index 0 invalidates the entire prefix cache and causes a $5\times$–$10\times$ cost spike!
   - When backend harnesses support **ACP v2 `session/fork`**, delegate fork creation natively so the agent preserves tool state; otherwise materialize the snapshot in the daemon.
2. **`distilled_summary` (Default for Depth $\ge 2$ or Parent $> 40\text{k}$ Tokens):**
   - A fast background pass compresses parent ancestry into a structured 600–1,200 token brief (`Research Goal`, `Established Equations/Facts`, `Active Constraints`, `Current Anomaly`) plus the verbatim `anchor` payload.
   - Breaks KV cache sharing intentionally when the parent is too long or noisy—preventing **context explosion** across recursive sub-branches and improving reasoning accuracy by stripping irrelevant dead ends.
3. **`anchor_only` / Clean Slate (Independent Verification Mode):**
   - Zero parent chat transcript; passes *only* the anchored equation, Lean goal, plot region, or run card plus read-only workspace access.
   - Crucial for physics: eliminates **confirmation bias** inherited from the parent thread ("fresh-eyes adversarial check" or cross-model review using a second model without re-encoding 80k parent tokens).
4. **`selective_cherry_pick`:**
   - User checks specific turns or artifact cards to carry over (LibreChat/Sensecape pattern) when combining findings from two distant turns.

### 1.4 Explicit "Distill & Merge Back" Actions (Solving Merge Hell)

Raw concatenation of a side chat back into a parent thread defeats the entire point of context isolation. Instead, every side chat exposes four structured exit actions:

1. **Distill & Merge to Parent (`Cmd+Shift+M`):**
   - Generates an editable **Distillation Card** (defaulting to structured fields: *Question Investigated*, *Conclusion*, *Verified Evidence Links* [`run_id`, `file#L10-L20`, `lean_thm`], *Caveats / Assumptions*, *Link to Full Side-Chat Transcript*).
   - User reviews/edits the 4–8 line card (3-second check) → injects as a single collapsible `<distilled-finding>` block into the parent thread (upgrading `OpenResearch#867`'s unstructured `send_to_main_chat`).
   - Marks the side chat `distilled_and_closed` and renders a green `✓ Distilled` chip on the original anchor in the parent chat.
2. **Promote to Epistemic Knowledge Graph (#6):**
   - One-click promotion directly from a side chat into Layer 2 of the Dual-Graph Architecture: selects node type (`Claim`, `AnalyticalLemma`, `NumericalEvidence`, `NegativeResult`, `RegimeBoundary`), links parent provenance (`derived_in: chat_node_id`), and attaches cited run/plot artifacts.
3. **Promote to Top-Level Research Thread (`OpenResearch#525`):**
   - Detaches a tangent that grew into a full study into a top-level root chat (optionally inside a colored Tab Group, `#1226`), preserving a weak `spawned_from` backlink without cluttering the parent tree.
4. **Close & Log Dead End (Negative-Result Capture):**
   - Dismisses an ephemeral side chat without polluting the parent, optionally writing a 2-line `NegativeResult` tombstone ("Tested RWA truncation at $N=80$: diverges above drive amplitude $\Omega/2\pi = 120\text{ MHz}$") so future subagents don't waste compute repeating it.

### 1.5 Mitigating the 5 Fatal UX Pitfalls of 20-Node Chat Trees

| UX Pitfall | Failure Mode in Existing Tools | Concrete Architectural Solution |
| :--- | :--- | :--- |
| **1. Spatial Disorientation ("Obsidian Graph Nightmare")** | Forcing a 2D infinite canvas for reading text-heavy chats makes users lose track of where they are in a 20-node tree. | **Linear-first reading + on-demand tree:** Primary view is a clean split-pane transcript with a persistent **Ancestry Breadcrumb Bar** (`Root > Fig3 Dip > Convergence Check`), inline **Anchor Chips** in parent text (`[2 side chats · 1 ✓]`), and a collapsible **Compact Tree Minimap** (`Cmd+Shift+T`) that auto-folds `distilled_and_closed` subtrees. |
| **2. Context Inheritance Ambiguity** | User cannot tell what the AI knows in a nested branch or whether later parent edits are visible. | Always-visible **Context Pill** at top of pane: `Inherited: Root@T14 (18.2k tok · 92% cached) + Eq. 14 · Parent +6 turns [Inspect / Re-sync]`. Clicking opens exact inherited prompt diff. |
| **3. Token & Cost Explosion** | Spawning 10 nested full-prefix side chats silently burns 1M+ input tokens. | Automatic policy escalation (`distilled_summary` at depth $\ge 2$ or $> 40\text{k}$ tok), KV-cache-preserving static prefix layout, live **Branch Token & Cache-Hit Badge**, and confirmation prompt before deep full-prefix forks. |
| **4. Orphan Threads & Lost State** | Ephemeral chats accumulate forever (`#1341`, `#930`), drafts disappear on tab switch (`#821`), deleted chats leak native sessions (`#686`). | Ephemeral side chats auto-collapse on close and expire via GC unless promoted/distilled; drafts persisted in IndexedDB/SQLite per `node_id` (immune to PDF preview switches); cascade delete removes native harness sessions atomically. |
| **5. Filesystem Race Conditions** | Two open side chats and the main thread edit `solver.py` simultaneously. | Anchored side chats default to **`read_only` workspace mode** (can inspect files, run read-only Python/SymPy diagnostics in `scratch/`). Mutating canonical files requires explicit 1-click escalation to an isolated `git_worktree` tracked by Feature #3! |

---

## 2. Subagents Tracker & Swarm Observability (Feature #3)

### 2.1 Why Physics Research Swarms Break Coding-Agent Dashboards

Multi-agent coding dashboards (Vibe Kanban, Claude Code `claude agents` Agent View, Roo Code Boomerang/Worktrees, Paradev/Superset) solve a real problem—replacing "12 terminal panes" with isolated git worktrees and status cards. However, running **5–20 parallel research subagents** in theoretical & computational physics exposes five gaps that coding dashboards fail to handle:

1. **Multi-Timescale Execution (Seconds to Days):** A SymPy algebraic check finishes in 15 seconds, a Lean 4 tactic search takes 5 minutes, a literature verification takes 2 minutes, and a remote Slurm parameter sweep runs for 8 hours. Standard trackers mark the Slurm-monitoring agent as `running` (or falsely `timed_out`), obscuring whether LLM tokens are actively burning or the agent is parked waiting on cluster compute.
2. **Cross-Harness Heterogeneity (`OpenResearch#608`):** A physicist frequently runs a single swarm mixing harnesses—e.g., Claude Code writing a Floquet solver, Codex debugging C++/Numba vectorization, Gemini/ACP auditing 12 PDF papers in long context, and a specialized Lean 4 prover loop.
3. **Silent Worktree Divergence (`OpenResearch#637`, `#688`, `#1060`):**
   - In `#637`, agents write code and papers inside hidden internal `orx/*` worktrees while the user's selected project folder remains untouched.
   - In `#688`, generated figures land inside worktree checkouts instead of the project artifacts view.
   - In `#1060`, deleting a delegate started with `worktree: "own"` removes the detached worktree and leaves its commits unreachable (`git fsck --unreachable`)—silently destroying finished work!
4. **Storage Amplification & Orphan Leaks (`OpenResearch#686`, `#687`):**
   - Real user profiling in `#686` found `agents/opencode/opencode.db` bloated to **21 GB**—with **19.75 GB** in raw `event` rows (`message.updated.1` full-payload rewrites) and 89/111 native sessions being subagent children that leaked on deletion.
   - In `#687`, deleted demo/experiment runs left **6.6 GB** of invisible orphan execution directories on disk with no DB rows.
5. **Operator Attention Bottlenecks (`OpenResearch#704`, `#1382`, `#1384`, `#1390`):** Agents stall silently for hours on a permission prompt with no cross-tab notification (`#704`), question docks clip multi-option questions (`#1384`), answered questions stay clickable (`#1382`), and users must rebuild recurring research swarm rosters from scratch every run (`#1390`).

### 2.2 Architecture of a Physics-Grade Subagents Tracker

The tracker runs as a **Mission Control Plane** over a normalized event bus (ingesting **ACP v2 native child sessions + `session/update`**, Claude Code propagated hooks with `agent_id`/`agent_type`, OpenCode/Codex PTY/JSON streams, and Slurm/SSH job pollers).

#### 1. Normalized 9-State Lifecycle & Hierarchy Tree
Render subagents as an expandable parent-child tree (Coordinator → Workers → Nested Verifiers) with strict, non-ambiguous state badges:

```text
queued ─► spawning ─► running (LLM active)
                         │   ▲
                         ▼   │ (job callback / artifact sync)
                    waiting_on_hpc  (LLM parked, 0 token burn; shows Slurm PD/R/CG + ETA)
                         │
          ┌──────────────┼──────────────┐
          ▼              ▼              ▼
 blocked_needs_human  verifying   circuit_broken (budget/loop cap hit)
                         │
                         ▼
                 ready_for_handoff (commits/artifacts staged; CANNOT delete silently)
                         │
                         ▼
             merged_archived  |  discarded_archived  |  failed
```

#### 2. Live Structured Tool-Call, Plan & Log Stream (Zero Event-Log Bloat)
- **Structured Timeline View:** Collapsible steps showing: active plan checklist, tool calls (normalized into `Read`, `Edit`, `Shell`, `SlurmSubmit`, `LeanCheck`, `Web/Zotero`), inline diffs, and live-tailed stdout for local/remote scripts.
- **Anti-Amplification Storage Rule (Fixes `#686`):** Streaming token deltas (`message.part.updated`) MUST stay in an in-memory ring buffer or ephemeral WAL—NEVER persisted as full cumulative row copies in SQLite! Persist only finalized turn records + structured tool summaries, and compress archived subagent transcripts to `.jsonl.zst` (yielding $8\times$–$20\times$ disk savings per `#686` measurements).

#### 3. File, Worktree & Remote-Node Ownership Map
A dedicated **"Ownership & Collisions"** tab displays a live matrix of all active subagents:

| Subagent | Harness / Model | Isolation Mode | Owned Path Globs | Git Branch / Dirty | Remote Node / Job | Collision Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `floquet-solver` | Claude Code (Opus) | `git_worktree` | `src/floquet/**` | `wt/floquet (+3/-0, 2 commits)` | local | Clean |
| `sweep-runner` | Codex | `remote_ssh` | `studies/cz-sweep/**` | `wt/cz-sweep (clean)` | `cluster-gpu: slurm#48192 [R 18/24]` | Clean |
| `lean-prover` | Claude Code | `git_worktree` | `derivations/lean/RWA.lean` | `wt/lean-rwa (1 uncommitted)` | local | Clean |
| `lit-verifier` | Gemini CLI (ACP) | `read_only` | `knowledge/sources/**` | none | local | Read-Only |

- **Collision Detector:** Automatically raises a yellow/red warning banner if two `git_worktree` or `shared_dir` agents modify overlapping files before merge, offering one-click diff preview.
- **Zero Hidden Work (`#637`):** Clicking any worktree row opens its diff against `main`, reveals the physical directory, or triggers landing directly into the user's visible project checkout.

#### 4. Resource, Token, Cost & HPC Compute Ledger + Circuit Breakers
- **Recursive Roll-Up:** Parent tasks show both *self* and *subtree* consumption: Input Tokens (with KV cache-hit %), Output Tokens, Est. Cost ($), Wall Time, and **HPC Compute Burn** (CPU-core-hrs / GPU-hrs fetched from `sacct`/`squeue`).
- **Automated Circuit Breakers** (configurable per role/preset):
  - Max token/USD ceiling (e.g., pause subagent at `$5.00` instead of letting an overnight loop burn `$150`).
  - Max consecutive error / oscillation detector (e.g., 5 failed `lake build` or `pytest` attempts with identical error signature → auto-transition to `circuit_broken` and enqueue in Attention Inbox).
  - Hard provider/model lock (prevents silent fallback to expensive default models, fixing `OpenResearch#647`).

#### 5. Centralized Blocker & Human-Input Queue ("Attention Inbox")
Instead of hunting through 15 subagent tabs to see who is stuck:
- **Single Prioritized Queue** pinned in the global header badge (`[3 Blocked]`), sorted by urgency: (1) Scientific modeling decisions (*"RWA breaks down at $g/\omega > 0.1$; keep full Rabi?"*), (2) Circuit-breaker escalations, (3) Permission prompts (*"Approve Slurm submission: 16 GPUs × 2h?"*).
- **UX invariants** learned directly from OpenResearch failures:
  - Cross-tab, deduplicated OS/browser notifications for `blocked_needs_human`, `circuit_broken`, and `ready_for_handoff` (`#704`).
  - Fixed-proportion scrollable panel (max 55% pane height, minimum 3 readable lines of question text — preventing `#1384` clipping).
  - Idempotent server-acknowledged resolution immediately removes resolved items across all open windows (`#1382`).
  - **Scientific Decision Capture:** Answering a scientific blocker offers a 1-click checkbox *"Record decision in `knowledge/decisions.md`"* so the rationale is never buried in a subagent chat log.

#### 6. Live Steering Controls & Reusable Physics Swarm Presets
- **Per-agent controls:** `Pause` (graceful stop at next tool boundary), `Inject Steering Message` (redirect mid-run without losing context), `Hot-Swap Model/Harness` (`#406`, e.g., escalate stuck derivation from fast model to deep reasoning model), `Attach Interactive Terminal`, and `Kill`.
- **Saved Swarm Presets (`#1390`):** Editable YAML/JSON templates under `.harness/swarms/` preserving roles, allowed path globs, read-only vs. worktree permissions, tool allowlists (e.g., read-only Validator agents stripped of `Write`/`Edit` tools, matching Claude Code Agent Teams best practice), and model slots—flagging unavailable models explicitly rather than silently substituting.

#### 7. Transactional Handoff Gate (Fixes `#1060` & `#688`)
Killing or completing a subagent MUST pass through an explicit **Handoff Gate**:
1. **Unmerged Commit Protection:** If a `git_worktree` subagent has commits ahead of base (or uncommitted changes), the `Archive / Kill` action displays the exact diff summary (`2 commits, 4 files`) and requires choosing: **`Cherry-pick / Squash-merge to main`**, **`Push to branch`**, or **`Explicitly Discard (confirm)`**. Detached worktree commits can never silently vanish into `git fsck --unreachable` (`#1060`).
2. **Artifact Zone Landing:** Generated plots, `.h5`/`.npz` data, and `.tex` drafts created inside a subagent worktree are validated against Feature #7 zone rules and moved/registered into `studies/<study>/runs/<id>/` or `scratch/` *before* worktree removal (`#688`).
3. **Remote Sync Verification:** If the subagent launched remote SSH/Slurm jobs, handoff verifies that all `study.yaml` declared output files have been synced locally with checksum verification (`#1403`).

#### 8. Atomic Post-Run Archival & Orphan Doctor (Fixes `#686` & `#687`)
Every subagent, side chat, and simulation run is registered in a single transactional table (`WorkspaceRegistry`) with foreign keys binding:
`subagent_id ↔ native_harness_session_id ↔ git_worktree_path ↔ remote_job_dir ↔ artifact_ids`.
- **Cascade Teardown:** Archiving or deleting a subagent atomically: (1) exports compressed transcript `.jsonl.zst`, (2) deletes the native session inside Claude/Codex/OpenCode's DB, (3) removes the git worktree AND prunes empty parent directories, (4) cleans local temp execution dirs, and (5) schedules idle `SQLite VACUUM` when reclaimable freelist > 20%.
- **`harness doctor --orphans`:** Startup/periodic integrity scanner comparing filesystem worktrees, run dirs, remote scratch dirs, and native harness DBs against `WorkspaceRegistry`, presenting a 1-click "Reclaim X.X GB of Orphans" UI panel.

---

## 3. File Explorer, Text Editing & Multi-Media Support (Feature #5)

### 3.1 The Physics Media Matrix (Why Generic Code Viewers Fail)

A theoretical and computational physics harness must handle **seven distinct artifact classes**, each with non-negotiable domain ergonomics:

| Artifact Class | Formats | Non-Negotiable Physics Requirements |
| :--- | :--- | :--- |
| **Scientific Code** | `.py`, `.jl`, `.cpp`, `.rs`, `.sh`, `.sbatch` | Real LSP (Pyright/`basedpyright`, Ruff, clangd), Git hunk diff, breakpoint debugging, Remote-SSH editing. |
| **LaTeX Manuscripts & Derivations** | `.tex`, `.bib`, `.sty` | Incremental `latexmk`/`tectonic` build, **bidirectional SyncTeX** (click PDF equation ↔ `.tex` line), macro-aware math hover preview (`macros.tex`), BibTeX/Zotero citation lookup, error diagnostics. |
| **Formal Proofs (Lean 4)** | `.lean`, `lakefile.toml` | Full **`@leanprover/infoview`** (live tactic state at cursor, hypothesis diffs, clickable subexpressions, custom JS/React widgets, Lake/Elan toolchain orchestration). |
| **Research Notes & KG Nodes** | `.md` (+ YAML frontmatter) | Live KaTeX/MathJax math rendering, WikiLinks / backlinks to Knowledge Graph nodes & run IDs, embedded live plots/tables. |
| **Plots & Visualizations** | `.png`, `.svg`, `.pdf`, `.html` (Plotly/Bokeh), `.mp4`/`.gif` | High-DPI zoom/pan, **side-by-side & overlay comparator** (comparing convergence curves across runs), **working OS clipboard image copy** (`OpenResearch#1093`, `#1173`), and **click-drag region anchoring** straight into a Side Chat (#4)! |
| **Scientific Data Files** | `.h5`/`.hdf5`/`.nxs`, `.zarr`, `.npz`/`.npy`, `.parquet`, `.csv`, `.json` | Instant inspection *without writing throwaway Python scripts*: group/dataset tree, shape/dtype/min/max/NaN-Inf health scan, 1D linecut & 2D heatmap slices (`@h5web/app`), SQL/column filter (`DuckDB-Wasm` / Perspective) for Parquet/CSV, lightweight metadata+array slice inspector for `.npz`. |
| **Reactive / Exploratory Notebooks** | Marimo `.py`, Jupyter `.ipynb` | Reactive dependency execution (prefer **Marimo** `.py` for clean git diffs and reproducible DAGs), inline plot outputs, cell-to-side-chat anchoring. |

### 3.2 The Brutal Architectural Trade-off: Four Options Compared

The hardest strategic decision for Feature #5 is **where the user actually edits files and inspects multimedia**:

#### Option A: Pure VS Code Extension Suite (Inside Vanilla VS Code / Cursor / VSCodium)
- **What you get for free:** World-class `LaTeX Workshop` (10+ years of build recipes & SyncTeX), official `vscode-lean4` InfoView (guaranteed compatibility with every Mathlib/Lean update), `silx-kit/vscode-h5web` (HDF5 viewer), Marimo & Jupyter extensions, official `Remote-SSH`, Pylance/basedpyright, Git staging/merge, zero editor maintenance.
- **Where it hits a wall (the "Positron Lesson"):**
  - **Webview IPC & Layout Ceiling:** VS Code extensions render custom UI inside sandboxed iframe Webviews bridged over serialized JSON IPC. As Posit demonstrated when choosing to build **Positron** as a Code-OSS fork rather than an extension, extensions cannot reshape core workbench geometry, cannot run high-frame-rate multi-pane dashboards smoothly alongside editors, and suffer cramped real estate when juggling a 20-node Side-Chat Tree + 12-agent Swarm Tracker + interactive Epistemic Knowledge Graph inside a single sidebar or buried editor tab.
  - **Cross-Webview Isolation Breaks Anchoring:** An extension cannot inject a floating *"Branch Side Chat from this Plot Region / PDF Equation"* overlay onto third-party Webviews like `LaTeX Workshop`'s PDF tab or `vscode-lean4`'s InfoView.
  - **Single-Workspace Window Model:** VS Code binds one window to one folder; monitoring parallel studies across local + multiple remote HPC hosts feels unnatural.

#### Option B: Full Code-OSS Fork (Positron / Cursor / Void Model)
- **What you get:** Everything in Option A *plus* total control over native workbench layouts, custom panels, and deep editor hooks.
- **Where it hits a wall:**
  - **Severe Upstream Maintenance Tax:** Rebasing a `Code-OSS` fork against monthly VS Code releases requires dedicated full-time IDE infrastructure engineers.
  - **Proprietary Marketplace Lockout:** Microsoft's ToS prohibits non-official forks from using the official VS Code Marketplace—blocking official `ms-vscode-remote.remote-ssh`, Pylance, and Copilot, forcing reliance on Open VSX and community substitutes (`open-remote-ssh`, `basedpyright`). Fatal overhead for an indie/academic/small-team research harness.

#### Option C: Pure Standalone Desktop/Web App (Tauri / Electron + Monaco/CodeMirror, e.g., OpenResearch Model)
- **What you get:** Unconstrained UI/UX for Side-Chat Trees (#4), Subagent Mission Control (#3), Epistemic Knowledge Graph (#6), Run Cards (#2), unified plot-region anchoring, multi-project views, and lightweight footprint (especially Tauri at ~25 MB vs. Electron's 150 MB+ Chromium overhead).
- **Where it hits a wall (The "70% IDE Trap"):**
  - **`OpenResearch#1035` already exhibits this exact pain:** users can preview a compiled PDF, but cannot author LaTeX with SyncTeX, autocomplete, and citation tooling.
  - **Lean 4 InfoView Is a Massive Porting Liability:** `@leanprover/infoview` is a live React app executing arbitrary user-defined Lean widgets over VS Code Webview RPC. Emulating VS Code's webview host inside Tauri (where macOS WebKit and Windows WebView2 also have subtle CORS/import-map quirks) or Electron—like `lean4web` does for single-file Monaco—is brittle for multi-file Mathlib/Lake workspaces and lags behind Lean updates.
  - **Unwinnable Feature Parity Race:** Rebuilding Python debugging, Vim/Emacs keymaps, Git interactive staging, SyncTeX, and Remote-SSH file editing inside Monaco/CodeMirror guarantees that physicists constantly alt-tab back to VS Code anyway—splitting their workflow without any bridge between the two apps!

#### Option D (RECOMMENDED): Hybrid "Local Research Core Daemon + Dual Frontend"

Instead of fighting VS Code *or* cramming everything into VS Code, split cleanly by cognitive mode along a **shared local daemon + protocol boundary**:

1. **Headless Research Core Daemon (Single Source of Truth):**
   - Owns all state and orchestration: Subagents & Swarm Engine (ACP / CLI / Slurm), Side-Chat Tree DB, Dual-Graph Store (Provenance + Epistemic KG), Artifact Registry & Reference-Aware GC, and File Watcher. Exposes local **HTTP/WebSocket + MCP** endpoints.
2. **Frontend 1 — Standalone Research Control Plane (Web / Tauri Shell):**
   - Optimized for **orchestration, visual sensemaking, and scientific inspection**:
     - #4 Recursive Side-Chat Tree + Anchor Engine
     - #3 Subagents Mission Control & Attention Inbox
     - #2 Simulation Sweep Matrix & Run Cards + #6 Interactive Epistemic Knowledge Graph (React Flow / Cytoscape / Tldraw without VS Code Webview handcuffs)
     - **Rich Read-First + Quick-Edit Scientific Viewer**: embeds `@h5web/app` (HDF5/Zarr), `DuckDB-Wasm` (Parquet/CSV), `.npz` array slice viewer, `PDF.js` + KaTeX, multi-run **Plot Comparator** (with click-drag region anchoring into Side Chats + working OS clipboard copy), and lightweight CodeMirror/Monaco for quick config/script tweaks.
3. **Frontend 2 — Thin VS Code / Cursor / Positron Companion Extension (Zero IDE Re-invention):**
   - Connects over local WebSocket/IPC to the exact same Core Daemon, giving physicists native `LaTeX Workshop` (+ SyncTeX), official `vscode-lean4` InfoView, `Marimo`/Python debugging, and `Remote-SSH` **for free**, upgraded with four surgical research hooks:
     - **One-Click Deep-Link Handoff:** Clicking "Edit in IDE" on any `.tex`, `.lean`, `.py`, or worktree file in the Control Plane opens the exact file, line, and worktree in VS Code (`vscode://research-harness/open?...`).
     - **In-IDE Selection-to-Side-Chat Anchoring (`Cmd+Shift+S`):** Highlight a LaTeX derivation, Python function, or Lean tactic block inside VS Code → hotkey grabs file URI, line range, git SHA, *and* current Lean goal state (via Lean extension API) → opens an anchored Side Chat directly in the Control Plane (or VS Code secondary panel)!
     - **In-IDE Provenance & Hygiene Lens (CodeLens / Gutter Decorations):** Displays inline badges in `.tex` (`\includegraphics{fig3.pdf}` → `✓ Run #42 · Converged · 2026-12-18` or `⚠ Stale: solver updated`) and `.lean` (`Linked to KG Claim #7`), plus live Feature #7 zone warnings.
     - **Embedded Option for Small-Screen / Laptop Users (Pragmatic MVP Path D2):** Because Frontend 1 is standard React/Vite served by the Core Daemon, a solo builder can ship **Phase 1 MVP** as the VS Code Companion Extension + Browser Tab (`localhost:<port>`), then wrap the exact same web frontend in Tauri later with zero throwaway code!

#### Architecture Decision Matrix

| Evaluation Criterion | A. Pure VS Code Ext | B. Code-OSS Fork | C. Standalone App | **D. Hybrid (Core Daemon + Control Plane + Thin IDE Ext)** |
| :--- | :---: | :---: | :---: | :---: |
| **Lean 4 InfoView & Widgets** | Native (5/5) | Native (5/5) | Brittle port (2/5) | **Native via IDE Ext (5/5)** |
| **LaTeX Workshop + SyncTeX** | Native (5/5) | Native (5/5) | Partial rebuild (2/5) | **Native via IDE Ext (5/5)** |
| **HDF5 / NPZ / Parquet / Plot Compare** | Good (`vscode-h5web`) (4/5) | Great (5/5) | Great (`@h5web/app`, DuckDB-Wasm) (5/5) | **Great in Control Plane + IDE (5/5)** |
| **Plot/PDF Region → Side-Chat Anchor** | Blocked by Webview isolation (1/5) | Full (5/5) | Full (5/5) | **Full in Control Plane + Text/Lean in IDE (5/5)** |
| **20-Node Chat Tree + Epistemic KG UX** | Cramped Webview/IPC (2/5) | Full (5/5) | Unconstrained (5/5) | **Unconstrained in Control Plane (5/5)** |
| **Multi-Project / 15-Agent Swarm View** | Poor (1 window/folder) (2/5) | Moderate (3/5) | Native (5/5) | **Native in Control Plane (5/5)** |
| **Official Remote-SSH & Marketplace** | Full (5/5) | Blocked (Open VSX only) (2/5) | Custom SSH only (3/5) | **Full in IDE + Slurm/SSH in Daemon (5/5)** |
| **Engineering & Maintenance Cost** | Low (5/5) | Extreme (1/5) | High (IDE parity trap) (2/5) | **Low-Moderate (4/5)** |

---

## 4. Workspace Organization & Reference-Aware Garbage Collection (Feature #7)

### 4.1 Root-Cause Diagnosis: Why Every AI Harness Creates Research Landfills

Empirical studies of AI-authored repositories (2025–2026) and OpenAI's 2026 *Harness Engineering* field reports converge on one conclusion: **autonomy without deterministic hygiene compounds entropy exponentially.** Six mechanisms specifically break physics workspaces:

1. **Pattern-Imitation Entropy Amplification:** As OpenAI's Codex team documented on 1M+ LOC agent-built codebases, agents replicate whatever structure already exists in the repo. The first time an agent drops `test_sweep_v2.py` and `plot_fixed_REAL.png` into the repo root, subsequent sessions copy that anti-pattern, yielding ~1.87× higher helper/script duplication than human commits.
2. **Conflation of 4 Incompatible Artifact Lifecycles:** Reusable solver code (`src/`), throwaway debug scripts (`scratch/`), heavy provenance-bound numerical runs (`studies/`), and publication figures (`manuscript/`) are dumped into flat directories with no distinction between ephemeral guesses and verified science.
3. **Lack of Statepoint / Provenance Indexing:** Without structured run bundles (Signac-style parameter statepoints + git SHA), agents cannot tell whether `spectrum_048.npz` matches the current solver, so they silently re-run duplicate sweeps under new filenames.
4. **Worktree & Remote Split-Brain (`OpenResearch#637`, `#687`, `#688`, `#1403`):** Outputs stay stranded inside hidden internal worktrees or get pruned on remote HPC clusters before data files are copied back, while deleted projects leak gigabytes of unindexed execution folders.
5. **The Deletion Asymmetry Trap:** Without a machine-readable reference graph, agents either **never delete anything** (creating a 200-file swamp of outdated plots and dead TeX drafts) OR **delete live dependencies** (breaking a manuscript `\includegraphics`, a Lean import, or a Knowledge Graph claim).
6. **Prose Instructions Fail Under Context Load:** Telling an agent *"keep files neat"* in `AGENTS.md` / `CLAUDE.md` is a soft suggestion that degrades over long horizons; hygiene must be enforced **mechanically** by harness hooks and reference graphs.

### 4.2 Opinionated Physics Project Topology (7 Explicit Zones)

Every project initialized or adopted by the harness conforms to a declarative `harness.yaml` defining **7 zones** with strict mutability, Git, TTL, and write-permission rules:

```text
<project-root>/
├── harness.yaml                    # Zone layout, GC policy, remote sync manifests, default tolerances
├── src/                            # ZONE 1 — Canonical Physics Library (Hamiltonians, solvers, observables)
│   └── <pkg>/                      #   Git: tracked | Tests required | NO raw data, plots, or throwaway scripts
├── derivations/                    # ZONE 2 — Analytical & Formal Math
│   ├── tex/                        #   Modular derivation notes (linked from KG nodes)
│   ├── sympy/                      #   Executable symbolic verification scripts (pytest-runnable)
│   └── lean/                       #   Lean 4 Lake project (formal lemmas referenced by KG nodes)
├── studies/                        # ZONE 3 — Provenance-Indexed Computational Studies (Layer 1)
│   └── <study-slug>/               #   Grouped logically by physics question (e.g. cz-avoided-crossing/)
│       ├── study.yaml              #   Physics question, statepoint schema, remote sync_outputs globs
│       ├── scripts/                #   Sweep drivers, analysis, & plotting scripts scoped to this study
│       └── runs/                   #   Immutable per-run bundles: <run-id>/
│           └── <run-id>/           #     {meta.yaml, health.json, statepoint.json, data/*.h5, plots/*.pdf}
├── knowledge/                      # ZONE 4 — Epistemic Knowledge Graph (Layer 2, Git-tracked plain text!)
│   ├── graph.yaml                  #   Typed logical edges (supports, converges, supersedes, feeds_figure)
│   └── nodes/*.md                  #   Markdown + YAML frontmatter (Claims, Lemmas, Regimes, NegativeResults)
├── manuscript/                     # ZONE 5 — Publication-Ready Assets (Paper / Thesis / Slides)
│   ├── main.tex, sections/         #   \includegraphics ONLY resolves to manuscript/figs/
│   └── figs/                       #   Frozen figures + mandatory <fig>.provenance.json sidecars
├── scratch/                        # ZONE 6 — TTL-Bounded Ephemeral Sandbox (Default TTL: 14 days)
│   └── <YYYY-MM-DD>-<slug>/        #   Ad-hoc checks, debugging plots, prototypes | .gitignored | Auto-GC eligible
└── .harness/                       # ZONE 7 — Harness State, Quarantine & Cold Archive (.gitignored)
    ├── registry.sqlite             #   Unified index: runs, artifacts, subagents, chats, backlinks
    ├── trash/<gc-batch-id>/        #   14-day reversible soft-delete quarantine + restore manifest
    └── archive/<study>.tar.zst     #   Compressed cold storage for historical/superseded studies
```

| Zone | Git Policy | Default Lifecycle | Agent Direct Write? | Agent Direct Delete? |
| :--- | :--- | :--- | :--- | :--- |
| `src/` | Tracked | `candidate` → `canonical` | Via worktree / review | Blocked without zero-ref check |
| `derivations/` | Tracked | `candidate` → `canonical` | Allowed (tracked) | Blocked if cited in KG/manuscript |
| `studies/*/runs/` | `meta.yaml` tracked; heavy `.h5`/`.npz` in local/remote store | `candidate` (immutable once finished!) | Append-only per new `run_id` | **Never direct `rm`** — only via GC |
| `knowledge/` | Tracked | `candidate` / `canonical` | Proposed graph-diff PR (Workstream 02) | Archive/supersede only |
| `manuscript/` | Tracked | `canonical` (protected) | Restricted / human-approved | **Hard-blocked** |
| `scratch/` | Ignored | `ephemeral` (TTL 14d) | Free (under dated subfolder) | Auto-GC after TTL if 0 refs |
| `.harness/` | Ignored | System-managed | Daemon only | GC / Idle maintenance only |

### 4.3 Artifact Lifecycle State Machine

Every tracked artifact (script, plot, HDF5/NPZ dataset, TeX derivation, Lean module, run bundle) carries an explicit lifecycle state in `.harness/registry.sqlite`:

```text
  [ephemeral] ──(Promote)──► [candidate] ──(Verify + Approve)──► [canonical]
       │                          │                                   │
   (TTL / 0 refs)          (Replaced by fix)                  (Replaced by v2)
       │                          ▼                                   ▼
       └──────────────────► [superseded] ◄────────────────────────────┘
                                  │  (0 active refs after backlink sweep)
                                  ▼
                         [quarantined (.harness/trash, 14d reversible)]
                                  │
                     ┌────────────┴────────────┐
                     ▼                         ▼
             [archived (.tar.zst)]         [pruned (freed)]
```

**Three Critical Lifecycle Rules:**
1. **Superseding Replaces Filename Versioning:** When an agent regenerates `fig_convergence.pdf` after fixing a bug, the harness MUST NOT create `fig_convergence_v2_final_REAL.pdf`. Instead, it registers the new artifact `art_091`, marks the previous artifact `art_074` as `superseded_by: art_091`, **propagates a `stale` warning** to any Knowledge Graph node or `.tex` file still referencing `art_074`, and schedules `art_074` for quarantine once all citations update!
2. **Asymmetric Authority:** Agents may freely create `ephemeral` artifacts in `scratch/`, register `candidate` runs in `studies/`, and propose `superseded → quarantined` batches. **Only explicit human approval** (or a passing deterministic verification contract + human sign-off) promotes `candidate → canonical`, and **only zero-reference GC** may permanently purge `quarantined → pruned`.
3. **Manuscript Provenance Binding:** Promoting a plot into `manuscript/figs/fig3_avoided_crossing.pdf` automatically writes `fig3_avoided_crossing.pdf.provenance.json` containing `{run_id, git_commit, script_path, data_sha256, health_status: "pass"}`—establishing an unbreakable GC root back to the raw simulation data!

### 4.4 Reference-Aware Garbage Collector & Janitor Agent

Modeled directly on **Nix GC Roots** (`nix-collect-garbage`) and **`dvc gc`** reachability—adapted to scientific research assets—our Garbage Collector guarantees **zero accidental deletion of cited, pinned, or verified outputs.**

#### The 5 Explicit GC Root Sets (Mark Phase)
An artifact, run directory, or script is marked **LIVE (Protected)** if it is transitively reachable from **any** of the following five roots:

1. **Epistemic Knowledge Graph Roots (`knowledge/`):** All `run_id`, `artifact_id`, `.tex` derivation paths, `.lean` module/theorem symbols, and plot URIs referenced in any active (non-archived) Knowledge Graph node or edge.
2. **Manuscript Roots (`manuscript/`):** Static TeX parser scanning `\includegraphics`, `\input`, `\include`, `\bibliography`, `\addbibresource` across all manuscript `.tex` files, *plus* transitive closure through `manuscript/figs/*.provenance.json` back to the generating `scripts/` and `studies/*/runs/<id>/data/*` files!
3. **Code, Formal Proof & Notebook Roots:** Static dependency closure from `src/` (Python AST imports), `derivations/lean/` (Lean `import` DAG), `derivations/sympy/`, and active Marimo/Jupyter notebooks.
4. **Human Pins & Live Session Roots:** Anything tagged `pinned: true` by the physicist, anchored by an active/unarchived Side Chat (#4), or currently owned by an active Subagent (#3).
5. **Remote Output Sync Guard Root (`OpenResearch#1403`):** Any remote HPC/SSH run directory whose `study.yaml` declares `sync_outputs` globs (e.g., `*.h5`, `*.npz`, `plots/*.pdf`) remains **PROTECTED** on the remote host until every matching file is copied locally and SHA256-verified!

#### Two-Tier Sweep + Reversible Soft-Delete Quarantine
- **Tier 1 — Safe Automatic Cleanup (Zero Human Friction):**
  - Expired `scratch/` folders older than TTL (e.g., 14 days) with **0 GC roots**.
  - Empty worktree parent directories (`OpenResearch#686`) and completed remote scratch dirs whose declared outputs are already checksum-verified locally.
  - Ephemeral build/cache junk (`.aux`, `.fls`, `.fdb_latexmk`, `.synctex.gz` of deleted builds, `__pycache__`).
  - Orphaned native harness sessions after chat archival (`#686`).
- **Tier 2 — Reviewable Janitor Agent Hygiene Plan (1-Minute Approval):**
  - Triggered on study milestone, disk threshold, or manual *"Tidy Workspace"* click (inspired by OpenAI's 2026 *Harness Engineering* background garbage-collection agents).
  - Scans and groups actionable hygiene diffs with exact reclaimable size and backlink proof:
    - *Superseded plots & runs* (`0 active refs; superseded by run_048; reclaim 1.8 GB`).
    - *Exact duplicate parameter sweeps* (identical code SHA + identical `statepoint.json` hash → keep latest healthy run, quarantine older duplicates).
    - *Unreferenced heavy checkpoints* (`.h5`/`.npz` $> 100\text{ MB}$ with `0 refs` across KG/manuscript/pins → offer `Archive to .tar.zst` vs. `Quarantine`).
    - *Code-duplication refactoring proposals* (e.g., 3 studies copied `build_fluxonium_H()` → open small PR consolidating into `src/hamiltonians/fluxonium.py`).
- **Two-Phase Soft-Delete Guarantee:** Neither Tier 1 nor Tier 2 ever executes raw `rm -rf` on user/scientific files. Deleted items move into `.harness/trash/<batch-id>/` alongside a JSON restore manifest (`original_path`, `sha256`, `reason`, `zero_ref_proof_timestamp`) and remain **1-click restorable for 14 days** before hard unlink frees disk blocks.

### 4.5 Creation-Time Prevention: Manifest & Deterministic Harness Hooks

Cleanup after the fact is necessary but insufficient; **clutter must be blocked at write time** via deterministic harness hooks (mirroring Claude Code's `PreToolUse`/`PostToolUse`/`SubagentStop` hooks and ACP client-side filesystem gating):

1. **`PreToolUse(Write | Edit)` — Zone & Naming Bouncer:**
   - Rejects (exit code 2 / structured denial fed directly back into the agent loop) any write dropping scripts, plots, or data into the project root (only whitelisted top-level files like `README.md`, `pyproject.toml`, `harness.yaml` allowed). Returns corrective instruction: *"Place exploratory scripts under `scratch/2026-12-19-<topic>/` or register a study under `studies/<slug>/scripts/`."*
   - Rejects forbidden anti-pattern filenames (`*_final*`, `*_REAL*`, `*_v[0-9]+_fixed*`, `tmp*` outside `scratch/`).
   - **Hard-blocks overwrites or `rm` commands** (via Bash/Shell parser too!) targeting any `canonical` or GC-root-protected path—forcing explicit `harness artifact supersede` or human override.
2. **`PostToolUse(Write | Run)` — Automatic Registry & Sidecar Indexing:**
   - Registers newly created plots and datasets into `.harness/registry.sqlite` with `{creator_agent_id, chat_node_id, git_sha, zone, default_lifecycle}` automatically—zero reliance on the agent remembering to update a catalog!
   - Validates that completed remote/local simulation runs emit `meta.yaml` + `health.json` (connecting directly to Feature #2).
3. **`SubagentStop` — Workspace Hygiene Gate:**
   - Before any subagent finishes, deterministically verifies: (a) zero untracked clutter outside its assigned zone or `scratch/`, (b) no raw data left inside ephemeral worktrees (`#688`), and (c) all remote `sync_outputs` pulled back (`#1403`). If violated, returns a concise error forcing the subagent to tidy before handoff!

---

## 5. Concrete Evaluation Criteria for Phase 2 Repo Audits (#3, #4, #5, #7)

Phase 2 deep-clone audits should score every candidate repo on a **0–5 behavioral rubric** across the four workstream domains, supplemented by mandatory source-code inspection probes.

### 5.1 Priority Tiering (Must-Have vs. Differentiator vs. Future)

| Feature | **Must-Have (Core Harness Baseline)** | **Differentiator (Physics-Grade Leap)** | **Future / Frontier** |
| :--- | :--- | :--- | :--- |
| **#4 Side-Chat Trees** | Turn-level branching + temporary side chats + rename/delete + send summary to parent + persistent drafts | **Recursive depth $\ge 2$ trees**, artifact/plot-region/Lean-goal anchoring, **KV-prefix-cache-aware** inheritance policies, structured Distill → Parent & KG | Multi-branch semantic diffing; automated branch-merge conflict detection across hypotheses |
| **#3 Subagents Tracker** | Live status tree, git worktree isolation, streaming tool logs, centralized blocker/input queue, safe kill/handoff | **Cross-harness swarms**, distinct `waiting_on_hpc` state with Slurm telemetry, file-collision map, cost/loop circuit breakers, **zero-orphan cascade teardown** | Autonomous dynamic swarm scaling conditioned on HPC queue wait times & convergence uncertainty |
| **#5 Explorer & Multi-Media** | Clean workspace file tree, code diff viewer, Markdown+LaTeX math, PNG/SVG/PDF preview + clipboard copy | **Hybrid Core Daemon + Thin VS Code Companion** (native LaTeX+SyncTeX & Lean 4 InfoView) + Control Plane `@h5web/app`/DuckDB-Wasm/plot comparator + selection-to-side-chat IPC | Live bidirectional equation-to-code-to-plot interactive notebooks embedded in KG nodes |
| **#7 File Hygiene & GC** | Clear project folder conventions, non-hidden worktree sync, soft-delete trash, basic orphan cleanup | **7-zone `harness.yaml` + `PreToolUse` creation-time hooks**, artifact lifecycle (`supersede`), **5-root Reference-Aware GC** (KG/TeX/code/pins/remote-sync) + Janitor Agent PRs | Content-addressed global scientific artifact cache across projects (Nix/DVC-style deduplication) |

### 5.2 Phase 2 Scoring Rubric (0–5 Anchored Definitions)

Score each sub-criterion **0–5** (`0 = Absent`, `1 = Broken/Stub`, `2 = Basic/Brittle`, `3 = Solid Coding Default`, `4 = Strong Research-Ready`, `5 = Reference-Grade Architecture`).

#### Domain A: Side Chats & Side-Chat Trees (#4)
| ID | Criterion | Score 1–2 (Weak) | Score 3 (Solid Baseline) | Score 5 (Reference-Grade) |
| :--- | :--- | :--- | :--- | :--- |
| **4.1** | **Tree Topology & Recursive Depth** | Linear chat only, or 1-level temporary side chat with no nesting | Turn-level branching *or* 1-level side chats with rename/delete/promote | Unified `ChatTreeNode` supporting turn branches + arbitrary-depth ($d \ge 2$) side-chat trees |
| **4.2** | **Artifact & Span Anchoring** | Can only fork from whole chat turns | Can highlight chat text to start a side chat | Anchors to LaTeX equations, plot bounding boxes, code ranges, Lean goals, Run Cards, and KG nodes with hash tracking |
| **4.3** | **Context Inheritance & Prefix Cache Hygiene** | Always copies full history blindly or starts completely empty | Point-in-time snapshot without silent mutation; basic truncation | Explicit policies (`full_prefix_snapshot`, `distilled_summary`, `anchor_only`, cherry-pick) + static-first layout preserving KV prefix cache + visible Context Pill & drift indicator |
| **4.4** | **Distill & Merge Back** | Manual copy-paste only | Raw message forwarding to parent (`send_to_main_chat`) | Editable structured Distillation Card back to parent + 1-click promotion to Epistemic KG or Negative Result + anchor badge update |
| **4.5** | **Navigation & Isolation UX** | Unreadable 2D hairball or flat sidebar graveyard; lost drafts | Collapsible sidebar list + tab groups + persistent drafts | Linear-first pane + Breadcrumb bar + on-demand collapsible Tree Minimap + read-only default filesystem isolation |

#### Domain B: Subagents Tracker & Swarm Observability (#3)
| ID | Criterion | Score 1–2 (Weak) | Score 3 (Solid Baseline) | Score 5 (Reference-Grade) |
| :--- | :--- | :--- | :--- | :--- |
| **3.1** | **Status Hierarchy & Remote HPC Awareness** | Flat terminal list; no subagent parent-child visibility | Live hierarchy tree (`running/idle/done/error`) for local agents | Cross-harness normalized hierarchy with distinct `waiting_on_hpc` state (Slurm/SSH job telemetry + 0-token park) |
| **3.2** | **Structured Observability & Storage Efficiency** | Raw PTY dump or DB event amplification (>1 GB logs) | Structured tool-call timeline and plan progress | ACP/hook-normalized structured stream + in-memory delta buffering + compressed archival (`.jsonl.zst`) |
| **3.3** | **Worktree Ownership & Collision Visibility** | Shared directory clobbering or hidden internal worktrees | Automated per-agent git worktrees | Live path/worktree ownership matrix, overlap collision warnings, visible project sync (no `#637` divergence) |
| **3.4** | **Attention Inbox, Steering & Budget Guardrails** | Buried prompts, no notifications, no pause/budget caps | Notifications + pause/kill + basic token display | Centralized prioritized Attention Inbox (non-clipping, idempotent), mid-flight redirect/model-swap, saved swarm presets, cost/HPC/loop circuit breakers |
| **3.5** | **Transactional Handoff & Zero-Orphan Teardown** | Deleting delegate drops commits or leaks DB/dirs (`#686`/`#1060`) | Manual merge instructions + partial cleanup | Commit-checked Handoff Gate, zone artifact landing, atomic cascade delete across DB/worktrees/native sessions + `orphan doctor` |

#### Domain C: File Explorer, Editing & Multi-Media (#5)
| ID | Criterion | Score 1–2 (Weak) | Score 3 (Solid Baseline) | Score 5 (Reference-Grade) |
| :--- | :--- | :--- | :--- | :--- |
| **5.1** | **Code, Diff & Remote Editing Ergonomics** | Read-only viewer or bare textarea | Embedded Monaco/CodeMirror with basic syntax/diff | Full LSP, Git hunk staging, debugger, and seamless Remote-SSH (natively or via tightly coupled VS Code Companion) |
| **5.2** | **LaTeX & Formal Math (Lean 4) Viability** | Plain text only; PDF preview without editing (`#1035`) | Basic Markdown+KaTeX + static PDF preview | Live LaTeX build + bidirectional SyncTeX + full `@leanprover/infoview` widget support (via IDE Companion or native host) |
| **5.3** | **Scientific Data & Plot Inspection** | Opens only PNG/text; broken image copy-paste | Image/PDF/CSV preview + working clipboard copy | Native HDF5/Zarr (`@h5web/app`), Parquet/CSV (`DuckDB-Wasm`), NPZ slice viewer, and side-by-side multi-run Plot Comparator |
| **5.4** | **Extensibility & Cross-Surface Anchoring** | Monolithic closed UI; no IPC or plugin hooks | Extension API or MCP server | Clean headless Core Daemon + bidirectional IPC/deep-links allowing in-editor selections and plot regions to spawn Side Chats / KG links |

#### Domain D: Workspace Organization & Reference-Aware GC (#7)
| ID | Criterion | Score 1–2 (Weak) | Score 3 (Solid Baseline) | Score 5 (Reference-Grade) |
| :--- | :--- | :--- | :--- | :--- |
| **7.1** | **Creation-Time Topology Enforcement** | Agents dump arbitrary files in repo root; prompt-only rules | Documented folder template / convention | Declarative zone manifest (`harness.yaml`) + deterministic `PreToolUse`/`PostToolUse` hooks blocking root clutter and bad naming |
| **7.2** | **Artifact Lifecycle & Superseding** | No lifecycle states; `plot_v2_final.png` proliferation | Manual tagging / archive folder | Full state machine (`ephemeral → candidate → canonical → superseded → quarantined`) with automatic `superseded_by` lineage & staleness propagation |
| **7.3** | **Reference-Aware GC Roots & Safety** | No GC, or unsafe `rm`/age-only pruning that can break papers | Manual cleanup CLI or basic Git/DVC cache prune | Multi-root reachability sweep (KG + TeX `\includegraphics`/`\input` + code/Lean imports + pins + remote sync guard) with hard write/delete protection |
| **7.4** | **Reversible Quarantine & Janitor Automation** | Irreversible `rm -rf` or zero cleanup tooling | Basic trash folder without backlink proofs | 14-day soft-delete quarantine with restore manifests + automated Janitor Agent proposing 1-minute reviewable tidy/refactor diffs with GB reclaim & 0-ref proofs |

### 5.3 Mandatory Phase 2 Source-Code Audit Probes

When cloning and auditing candidate repositories in Phase 2, auditors should run these exact code-level verification checks (never rely on README marketing claims!):

1. **Message & Session Schema Probe (#4):** Inspect the SQLite/JSON/Postgres schema for chats. Does `messages` have `parent_message_id` (tree) or only sequential `order`? Does `sessions` have `parent_session_id` + `anchor_json`? Inspect the prompt-builder function: does a forked side chat preserve byte-identical prefix ordering up to the fork turn (KV cache friendly), or does it rebuild/mutate the system prompt?
2. **Cascade-Delete & Storage Amplification Probe (#3 & #7):** Trace the exact code path for `deleteChat` / `deleteSubagent` / `deleteProject`. Does it delete: (a) native harness session rows, (b) git worktree AND empty parent folders, (c) local execution/run dirs, and (d) remote temp dirs? Inspect how streaming events are stored—do updates append full cumulative message copies (the `#686` 20 GB bug)?
3. **Worktree Handoff Probe (#3 & #7):** Trace `worktree` creation and teardown. Can a subagent be deleted while it has unmerged commits? Where do agent-written plots/files physically land relative to the user's visible project directory (checking for `#637`/`#688` split-brain)?
4. **Hook & Gating Surface Probe (#7):** Check whether the harness exposes deterministic tool-interception hooks (`PreToolUse`, `PostToolUse`, `SubagentStop`, or ACP client filesystem gates) that can enforce zone placement and block deletion of referenced files independently of LLM prompt compliance.
5. **Viewer & IDE Bridge Probe (#5):** Check how the app renders PDFs, plots, notebooks, and code. Can it host arbitrary React components (`@h5web/app`)? Can clipboard image copy work cleanly across OSes? Does it expose a local IPC/WebSocket/URI scheme (`vscode://`) or VS Code extension point to bridge heavy LaTeX/Lean authoring without re-implementing an IDE?
