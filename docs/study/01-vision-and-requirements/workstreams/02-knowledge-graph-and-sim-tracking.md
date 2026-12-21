# Workstream 02: Logical Knowledge Organization & Scientific Provenance Architecture (Features #2 & #6)

**Role:** Logical Knowledge Organization & Scientific Provenance Architect  
**Scope:** Feature #2 (Numerical Simulation Tracker & Provenance) and Feature #6 (Visual, Continuously Re-Organized Logical Knowledge Graph)  
**Target Domain:** Autonomous & Co-Piloted Theoretical / Computational Physics Research Harness  
**Primary Grounding:** [`alphaXiv/OpenResearch#1403`](https://github.com/alphaXiv/OpenResearch/issues/1403), `#431`, `#615`; verified open-source prior art across formal verification, discourse graphs, scientific provenance engines, and web graph rendering stacks.

---

## Executive Summary & Core Architectural Thesis

Current AI coding and research harnesses fail computational and theoretical physics on two deeply intertwined axes documented in [`alphaXiv/OpenResearch#1403`](https://github.com/alphaXiv/OpenResearch/issues/1403):

1. **The Execution-vs.-Logic Conflation:** Harnesses represent research history as a **Git commit ancestry tree** (e.g., a single `parentExperimentId` pointer per run, as seen in OpenResearch `#615`). In physics, fixing a solver bug during *Study A* and starting an unrelated *Study B* on top of that improved codebase forces *Study B* to appear as a child of *Study A*. Scientific logic is a **many-to-many epistemic graph**, not a Git parent-child tree.
2. **The ML-Hill-Climbing Fallacy:** Experiment trackers assume every run competes to maximize/minimize one scalar benchmark (`val_loss`, `accuracy`) graded red/green against its parent run. In computational physics, a focused convergence check on the hardest parameter points shifts the mean metric and gets flagged **red ("worse than parent")** even when it is strictly more accurate. Physics requires **regime coverage matrices**, **tolerance-based numerical health checks**, **compact observable plots**, and **declarative remote HDF5/NPZ/JSON artifact sync** before cluster scratch directories are pruned.
3. **The "Living Knowledge" Reorganization Paradox:** Unlike static literature vaults or immutable ML logs, active physics research continuously reshapes its conceptual structure—claims split by regime, approximations break down, lemmas get formalized in Lean or superseded in TeX, and dead ends turn into crucial negative results. If a human must reorganize the graph manually, maintenance collapses under friction ("knowledge drift"). If an AI agent reorganizes the graph freely, it destroys the researcher's spatial **mental map** and risks silently corrupting scientific truth.

### Core Architectural Thesis: The Dual-Graph Architecture

To solve Features #2 and #6 cleanly without collapsing into either an ML leaderboard or an unreadable "graph hairball" (as reported at ~170 nodes in [`OpenResearch#431`](https://github.com/alphaXiv/OpenResearch/issues/431)), the harness MUST separate two fundamentally different graphs connected by a typed, version-pinned, staleness-propagating bridge:

- **Layer 1 — Immutable Provenance & Execution DAG (Feature #2):** Records *what actually happened* in code, environments, parameter statepoints, Slurm/SSH jobs, synced HDF5/NPZ/JSON artifacts, and numerical health verifications. Append-only, content-addressed, and strictly faithful to computational reality (borrowing AiiDA's strict provenance invariants + Signac's filesystem-native statepoints + DVC's binary pointers).
- **Layer 2 — Mutable, Continuously Refactored Epistemic & Logical Knowledge Graph (Feature #6):** Records *what we currently believe, ask, proved, falsified, and plan to publish*—connecting Research Questions, Physical Pictures, Assumptions/Regimes, Analytical/Lean Derivations, Numerical Evidence bundles, Cross-Checks, Negative Results, Literature Anchors, and Paper Figures via typed logical edges (borrowing Joel Chan's Discourse Graphs + `LeanArchitect`'s auto-extracted dependencies + ATMS staleness propagation).
- **Bridge + Living Governance Layer:** Links Layer 2 `NumericalEvidence` and `AnalyticalDerivation` nodes to exact Layer 1 artifacts and Git/TeX/Lean spans; propagates **automated staleness** downstream whenever an upstream solver, assumption, or lemma changes; and lets AI agents continuously reorganize Layer 2 through **proposed `GraphPatch` diffs**, **human pin locks**, **mental-map-preserving incremental layout**, and **multi-view projections** over a single Git-tracked plain-text source of truth backed by a disposable SQLite query index.

---

## 1. Grounded Survey of Prior Art (Schemas, Strengths & Real Limitations)

Every repository, star count, and architectural claim below was verified against live GitHub metadata and documentation (Dec 2026) without cloning repositories.

### 1.1 Formal Proof Dependency Graphs

| System / Repo | Verified Scale | Core Schema & Mechanism | Key Lesson to Adopt | Real Limitation to Avoid |
| :--- | :--- | :--- | :--- | :--- |
| **`PatrickMassot/leanblueprint`** | 416★ (active Dec 2025) | LaTeX macros (`\lean{decl}`, `\uses{lbl1,lbl2}`, `\leanok`, `\notready`) inside theorem environments; parsed by `plasTeX` + `plastexdepgraph` into a color-coded Graphviz DAG (boxes = definitions, ellipses = theorems; orange = not ready, blue = ready to formalize, green = formalized, dark green = in Mathlib). | **Readiness-state visual semantics:** Instantly tells both human and agent which frontier lemmas have all prerequisites satisfied and are ready to work on next. | **Manual sync drift & static rendering:** Authors must hand-maintain `\uses{...}` in LaTeX; Graphviz SVG output is non-editable and cannot be reorganized interactively. |
| **`hanwenzhu/LeanArchitect`** | 99★ (active Dec 2026) | Inverts `leanblueprint`: developers annotate Lean 4 code with `@[blueprint "thm:id" (statement := /-- ... -/)]`; Lean's elaborator extracts the true dependency graph directly from checked proof terms and exports `\inputleannode{...}` to LaTeX. | **Compiler/machine extraction over manual edges:** Whenever an artifact is machine-checkable (Lean proof terms, Marimo cell graphs, DVC/Layer 1 execution DAGs), *auto-extract* dependency edges rather than trusting manual labels. | Scoped strictly to Lean 4 formalizations; cannot express informal physical approximations, numerical convergence, or negative results. |
| **`Paper-Proof/paperproof`** | 565★ (active Nov 2026) | Intercepts Lean 4 tactic state transitions to render a micro-level Gentzen natural deduction tree with scoped hypothesis shading and goal branching inside VS Code / webviews. | **Macro-vs.-Micro zoom boundary:** Separate high-level inter-claim graphs from micro-level proof-step inspection; open micro views on demand. | **Scale wall & tactic opacity:** Large Mathlib proofs explode horizontally; black-box tactics (`simp`, `omega`, `ring`) collapse complex reasoning into opaque single steps. |
| **Metamath / ProofWiki / Mathlib Graphs** | Ecosystem standards | Exact assertion-to-axiom DAGs (Metamath); semantic wiki links (ProofWiki); Mathlib's 100k+ declaration dependency graph exhibits a "tree-of-cliques" topology. | **Aggressive abstraction / clustering:** Raw dependency graphs include thousands of low-level typeclass/helper edges. Human-facing graphs require curated epistemic summarization layers. | **Definition dependency bloat & granularity mismatch:** Showing *that* A depends on B hides *why* or under *which approximation*; raw graphs become saturated hairballs. |

### 1.2 Epistemic & Discourse Graphs and Spatial PKM Tools

| System / Repo | Verified Scale | Core Schema & Storage Model | Key Lesson to Adopt | Real Limitation to Avoid |
| :--- | :--- | :--- | :--- | :--- |
| **Joel Chan's Discourse Graphs** (`DiscourseGraphs/discourse-graph` & `discourse-graph-obsidian`, Roam ext.) | 54★ / 32★ (active Dec 2026; monorepo with `content-model`, `database`, `types`, `ui`) | **Q-C-E-S grammar:** Atomic *Questions (Q)*, generalized *Claims (C)*, context-bound empirical *Evidence (E)*, bibliographic *Sources (S)*, plus *Caveats*. Typed edges: `informs/addresses`, `supports`, `opposes`, `derived_from`. Obsidian port uses Markdown + YAML frontmatter + `relations.json` + Datacore query engine. | **Strict Claim vs. Evidence separation:** Never conflate raw study observations (past tense, parameter-bound) with generalized physical claims. Prevents premature generalization and allows old evidence to be re-synthesized under new hypotheses. | **Filename coupling & missing executability:** File-based naming breaks on claim rewording/renames; lacks native N-ary regime qualifiers on edges; has no automated staleness propagation from underlying code/data; desktop-bound Datacore dependency. |
| **Obsidian Canvas / JSON Canvas 1.0** | Open spec (`.canvas`) | Lightweight JSON (`nodes`: text/file/link/group with `x,y,width,height`; `edges`: `fromNode`, `toNode`, `label`). | **Open, Git-diffable plain-text view spec** for spatial coordinates and grouping, cleanly separable from note body content. | **Fused layout + semantics & spaghetti edges:** No smart orthogonal routing past ~50 nodes; dragging nodes dirties the same file as semantic edits; zero typed epistemic validation or staleness. |
| **ExcaliBrain** (Obsidian plugin) | Community OSS | Auto-generates a hierarchical/relational visual map (parent/child/friend/jump) from vault YAML frontmatter and links on an Excalidraw canvas. | **Automatic structural projection from metadata** eliminates manual box-dragging for hierarchical views. | Too rigid for freeform research synthesis; no diff-review workflow for structural reorganizations. |
| **Heptabase** | Commercial reference | Atomic cards reusable across **multiple** infinite whiteboards, paired with native PDF highlight-to-card linking and tag databases. | **Multi-board node projection:** One canonical Claim/Evidence node MUST appear simultaneously in a *Research Question map*, a *Regime comparison*, and a *Paper Figure storyboard* without duplicating data. | Closed proprietary database; purely manual spatial maintenance; zero code/simulation provenance integration. |
| **Kinopio & AFFiNE** (`toeverything/AFFiNE`) | 83,079★ (AFFiNE, active Dec 2026) | Kinopio: low-friction multiplayer spatial cards. AFFiNE: block-based "edgeless" dual mode switching seamlessly between linear Document view and Infinite Whiteboard view. | **Linear-to-Spatial duality:** Researchers think spatially when exploring and linearly when writing papers; seamless projection between canvas cards and linear manuscript outlines is critical. | Heavy UI surface and canvas performance overhead at scale; generic note blocks lack scientific provenance, tolerances, or formal verification hooks. |
| **Roam / Logseq (`logseq/logseq`) / Tana / Notion** | 45,940★ (Logseq, active Dec 2026) | **Roam:** Block UIDs + Datalog queries. **Logseq:** Split into OG (flat `.md` files) vs. DB (local SQLite `db.sqlite` with typed properties + read-only *Markdown Mirror*). **Tana:** Outliner + bottom-up **Supertags** that inject typed fields on demand. **Notion:** Top-down relational databases. | **Tana's schema-on-promotion** (capture messy thoughts freely, apply a `#Claim` or `#NumericalEvidence` supertag when ready) + **hybrid text/SQLite architecture** (except we invert Logseq DB: **Git plain text is authoritative, SQLite is a fast disposable derived index** so coding agents and Git PRs work natively). | Notion's top-down schema friction kills exploratory flow; Logseq OG slows on large graphs and breaks refs on external renames; pure cloud DBs (Tana/Notion) create vendor lock-in and cannot run on air-gapped HPC workflows. |
| **Bi-Temporal Agent KGs** (e.g., `getzep/graphiti`) | 33,668★ (active Dec 2026) | Temporally-aware knowledge graphs tracking *event/valid time* (when a fact held) separately from *ingestion/transaction time* (when the agent learned/invalidated it). | **Bi-temporal epistemic history:** Allows rewinding *how the researcher's physical picture evolved* across weeks without losing superseded hypotheses or conflating bug-era evidence with current truth. | Generic conversational entity-triple extraction loses quantitative physics context (N-ary regime predicates, numerical tolerances, error bars). |

### 1.3 Scientific Provenance & Numerical Simulation Trackers

| System / Repo | Verified Scale | Provenance & Storage Model | Key Lesson to Adopt | Real Limitation to Avoid |
| :--- | :--- | :--- | :--- | :--- |
| **AiiDA** (`aiidateam/aiida-core`) | 627★ (active Dec 2026) | Strict directed provenance graph separating `DataNode` (immutable data) and `ProcessNode` (`CalcJob`/`CalcFunction` vs. `WorkChain`). Typed links: `input_calc`, `create` ($\le 1$ creator per `DataNode`), `return`, `call`. Explicitly splits **Data Provenance Plane** (strict DAG) from **Logical/Workflow Call Plane**. | **Immutable Data Provenance invariants:** Every generated artifact has at most one creating process; separate data lineage from orchestration call trees; automatic capture of remote HPC `CalcJob` inputs/outputs. | **Heavy infrastructure & no epistemic layer:** Requires PostgreSQL + RabbitMQ at scale (SQLite/presto profile helps locally but high-throughput sweeps hit DB write contention); tracks raw *executions*, not human *claims, physical pictures, or paper arguments*. |
| **Signac & Signac-Flow** (`glotzerlab/signac`, `signac-flow`) | 148★ / 49★ (active Dec 2026) | Content-hashed job directories keyed by a **statepoint** dictionary (`signac_statepoint.json`) + mutable metadata (`signac_job_document.json`) + schema-on-read queries + Slurm/PBS template submission via `@FlowProject.operation` pre/post conditions. | **Zero-DB-lock filesystem workspaces:** Perfect for Slurm arrays on Lustre/NFS (no SQLite lock storms!); eliminates brittle folder-naming hell (`T300_N50_v2_final/`); flexible schema-on-read as new simulation parameters appear. | **No native cross-job lineage DAG:** Treats jobs as isolated points in parameter space; hard to track multi-stage derived analysis pipelines (`Sweep A -> Postprocess B -> Fit C`) or cross-method comparisons without custom glue. |
| **DVC + DVCLive** (`treeverse/dvc`) | 16,058★ (active Dec 2026) | Git-tracked lightweight `.dvc` content-hash pointers for multi-GB HDF5/NPZ files stored on SSH/S3/HPC remotes + declarative `dvc.yaml` execution DAGs + server-less JSON/YAML metric logging. | **Pointer-based binary artifact versioning & deduplication:** Never commit multi-GB HDF5 files to Git, yet keep exact SHA-256 content hashes in Git so every Layer 2 node can reference immutable data blobs safely across remote storage tiers. | Not a live interactive sweep dashboard; flat `params.yaml` struggles with nested multidimensional physics grids and selective HDF5 internal slicing. |
| **MLflow / Aim / ClearML / W&B** | 29.3k★ / 6.3k★ / 7.0k★ | Run-centric metric/hyperparameter tables + artifact blob stores. Aim uses a fast local columnar `.aim` repo; ClearML auto-wraps scripts & pipelines; MLflow uses SQL backend + artifact URI. | **Aim's server-less local columnar storage** (safe on compute nodes without central DB lock contention) and **ClearML's low-friction auto-capture** of Git diff + env + stdout. | **Fundamentally ML-shaped:** MLflow SQLite corrupts on shared Lustre/NFS under Slurm arrays; W&B hits HPC egress firewalls; all treat HDF5 as opaque blobs; UIs optimize for 1D epoch loss curves and single-scalar leaderboards—causing the exact failure mode in `OpenResearch#1403`. |
| **Renku** (`SwissDataScienceCenter/renku-python`) | 37★ (v1 CLI archived/shifted to Renku 2.0) | Renku 1.0 tightly coupled projects to single Git repos and parsed Git commits into a centralized RDF/SPARQL W3C PROV Knowledge Graph. | **Cautionary anti-pattern:** Renku 2.0 **deprecated/overhauled** the heavy monolithic RDF/SPARQL global KG and decoupled projects from single Git repos due to sync lag, operational fragility, and query complexity. Keep the knowledge graph **local-first, lightweight, and repo-native**! | Over-engineered semantic web (RDF/SPARQL) stacks fail in fast-moving exploratory research. |
| **Sumatra & Sacred** (`open-research/sumatra`, `IDSIA/sacred`) | 134★ / 4,383★ | Lightweight Python electronic lab notebooks capturing Git commit, CLI/config dict (`@ex.capture`), platform, and input/output file records. | Low ceremony for script-based physics runs; automatic dirty-working-tree warnings. | Weak multidimensional sweep views, no Slurm array/remote selective sync, no logical knowledge layer. |
| **Marimo** (`marimo-team/marimo`) | 24,012★ (active Dec 2026) | Reactive Python notebooks stored as pure `.py` files with a static/dynamic cell-variable dependency DAG that automatically re-executes downstream cells on change. | **Reactive analysis & plotting DAGs:** Ideal execution engine for the analysis/plotting bridge between HDF5 outputs and Paper Figures—eliminates Jupyter hidden-state bugs and guarantees Git-diffable figure scripts. | Scoped to Python notebook execution; does not manage multi-node HPC Slurm sweeps or epistemic claim graphs. |
| **W3C PROV-O & Workflow Run RO-Crate (WRROC)** | Community Standards | JSON-LD (`ro-crate-metadata.json`) mapping files, scripts, HDF5 binaries, and prospective/retrospective execution steps onto Schema.org + W3C PROV (`Entity`, `Activity`, `Agent`). | **Export & Publication Standard:** Don't force researchers to author JSON-LD by hand, but make Layer 1 + PaperFigure subgraphs cleanly **exportable as a Workflow Run RO-Crate** for journal reproducibility packages! | Too verbose as a daily authoring format. |

### 1.4 Graph Layout & Visual Rendering Stacks (Web / Electron / VS Code Webview)

| Stack | Verified Scale | Rendering Model | Compound / Nested Groups | Interactive Rich Nodes (KaTeX, Plots, Health Badges) | Scale Ceiling in Webview | Best Role in Harness |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **React Flow / XYFlow** (`xyflow/xyflow`) | 39,437★ | DOM/HTML nodes + SVG edges (optional canvas helpers) | Good (`parentId` + `extent: 'parent'` subflows) | **Best-in-class:** Nodes are native React components (inline SVG sparklines, KaTeX math, Lean badges, interactive buttons, diff accept/reject controls). | Smooth to ~300–500 rich nodes (1,000+ with `React.memo`, viewport culling, semantic LOD). | **Primary renderer for Layer 2 Epistemic Knowledge Graph** & Run-Group views. |
| **ELKjs** (`kieler/elkjs`) | 2,958★ | Layout engine (run in Web Worker) | **Gold standard:** Native recursive `children` layout, port constraints, orthogonal edge routing, `considerModelOrder`. | N/A (layout engine paired with React Flow / Cytoscape) | Handles 500–2,000 compound nodes asynchronously in Worker without blocking UI. | **Primary layout engine** for compound logical clusters + mental-map preservation. |
| **Dagre** (`dagrejs/dagre`) | 5,890★ | Layout engine | Weak on deep compound hierarchies / ports; slower maintenance. | N/A | Fast for simple flat DAGs (<500 nodes). | Lightweight fallback for flat linear provenance subgraphs only. |
| **Cytoscape.js** (`cytoscape/cytoscape.js`) | 11,336★ | HTML5 2D Canvas (+ WebGL ext) | **Native & robust** compound parent nodes + graph-theory algorithms (BFS/shortest path/centrality). | Weak: Styling is CSS-like canvas properties; embedding interactive React widgets/KaTeX/plots inside nodes requires brittle HTML overlay plugins. | Smooth to 5,000–10,000 elements. | **Optional fallback renderer** for massive raw Layer 1 provenance DAGs (>1,000 fine-grained tasks) or global impact-radius topology inspection. |
| **Tldraw** (`tldraw/tldraw`) | 51,895★ | Hybrid Canvas/DOM spatial whiteboard | Manual grouping only; no automatic DAG/layered routing. | Good custom shapes, but lacks native port-aware edge routing and graph algorithms. | Smooth for thousands of freeform shapes. | Scratchpad/freehand physics sketching mode (orthogonal to structured logical DAGs). |
| **Sigma.js + Graphology** (`jacomyal/sigma.js`) | 12,289★ | WebGL | Limited compound grouping. | Poor for rich interactive card UIs. | 10,000–100,000+ nodes. | Only relevant for giant literature citation networks (10k+ arXiv papers), not active project graphs. |
| **Graphviz / D3** | Legacy / Viz | Static SVG (Graphviz WASM) or imperative SVG/Canvas (D3) | Graphviz clusters are static; D3 force-directed causes severe layout jitter. | Poor React ergonomics for stateful cards without heavy custom scaffolding. | Moderate (SVG DOM wall >1,000 nodes). | Export-only static SVG/PDF figures (e.g., `leanblueprint`-style appendix diagrams). |

**Recommended Rendering Architecture:** **React Flow (`@xyflow/react`) + ELKjs (Web Worker)** for all interactive Layer 2 and aggregated Layer 1 views, using **3-tier Semantic Zoom (LOD)** and **Compound Subflows** so the active DOM never renders more than ~150 fully hydrated cards simultaneously even when a research project spans 1,000+ runs and 400+ epistemic nodes.

---

## 2. The Dual-Graph Architecture (Unifying Features #2 and #6)

### 2.1 High-Level System Architecture

```mermaid
flowchart TB
    subgraph L1["LAYER 1: Immutable Provenance & Execution DAG (Feature #2)"]
        direction LR
        CS["CodeSnapshot\n(git commit + patch hash\n+ env lock)"]
        SP["Statepoint\n(physical_params +\nnumerical_params)"]
        RUN["ExecutionRun / SweepGroup\n(Slurm/SSH job, coverage matrix)"]
        ART["ArtifactBlob\n(SHA-256 pointer: HDF5/NPZ/JSON\n+ remote sync policy)"]
        HLTH["NumericalHealthReport\n(tolerance checks: conv, norm, residual)"]
        DIG["ObservableDigest\n(compact plot JSON + SVG thumb)"]
        CS -->|uses_code| RUN
        SP -->|uses_statepoint| RUN
        RUN -->|produces| ART
        RUN -->|evaluated_by| HLTH
        ART -->|summarized_as| DIG
    end

    subgraph BRIDGE["BRIDGE LAYER: Bindings, Staleness & Governance"]
        direction LR
        BIND["Typed Evidence Bindings\n(pinned artifact SHA + code/TeX/Lean span)"]
        ATMS["ATMS / Salsa Staleness Engine\n(incremental hash & assumption propagation)"]
        PATCH["Agent GraphPatch Staging\n(proposed diffs + human pin guard)"]
    end

    subgraph L2["LAYER 2: Mutable, Living Epistemic Knowledge Graph (Feature #6)"]
        direction LR
        Q["Question"]
        PP["PhysicalPicture"]
        ASM["Assumption / Regime\n(First-Class ATMS Node)"]
        CLM["Claim"]
        DER["Analytical / Lean\nDerivation"]
        EV["NumericalEvidence"]
        XC["CrossCheck"]
        NEG["NegativeResult /\nCounterexample"]
        LIT["LiteratureAnchor\n(Zotero / arXiv)"]
        FIG["PaperArtifact\n(Figure / Table / Sec)"]

        CLM -->|addresses| Q
        EV -->|supports / contradicts| CLM
        DER -->|supports| CLM
        CLM -->|assumes| ASM
        DER -->|approximates_in_regime| PP
        XC -->|cross_checks| DER
        XC -->|cross_checks| EV
        NEG -->|contradicts| CLM
        LIT -->|informs / opposes| CLM
        EV -->|feeds_figure| FIG
        DER -->|feeds_figure| FIG
    end

    subgraph VIEWS["MULTI-VIEW PROJECTIONS (Single Source of Truth)"]
        direction LR
        V1["1. Logical Argument Map\n(React Flow + ELKjs)"]
        V2["2. Parameter-Regime Matrix\n(Coverage x Method Grid)"]
        V3["3. Paper-Figure Storyboard\n(Manuscript Readiness Tree)"]
        V4["4. Formal Blueprint DAG\n(Lean / TeX Dependencies)"]
        V5["5. Provenance Lineage\n(Layer 1 Execution Explorer)"]
    end

    L1 --> BIND
    BIND --> L2
    L1 -.->|code/data change| ATMS
    L2 <--> ATMS
    PATCH -->|reviewed diff| L2
    L2 --> VIEWS
    L1 --> V5
```

### 2.2 Layer 1: Immutable Provenance & Execution DAG (Feature #2)

Layer 1 obeys AiiDA's golden rule: **provenance records are immutable facts about what ran**. A user or agent never edits a completed run's inputs or outputs in place; re-running with a fixed solver creates a *new* `ExecutionRun` node linked to the new `CodeSnapshot`.

#### A. Critical Physics Innovation: Separating Physical vs. Numerical Parameters

Every ML tracker dumps all configs into one flat `hyperparameters` dict. In computational physics, conflating physical system parameters with discretization/solver tolerances destroys automated reasoning. Layer 1 enforces a **split Statepoint schema**:

```yaml
# runs/run_01J9X8A2/meta.json (conceptually shown in YAML for readability)
run_id: "run_01J9X8A2"
run_kind: "convergence_check"   # enum: sweep | convergence_check | cross_method | optimization | diagnostic | single_point
parent_sweep_id: null           # optional grouping into a Slurm array / multi-point SweepGroup
code_snapshot:
  git_commit: "8f3a19c2"
  dirty_patch_sha256: null      # non-null if uncommitted edits existed; stored in .research/patches/
  env_lock_sha256: "sha256:e4c9..." # uv.lock / conda env / container digest
  entrypoint: "src/solvers/floquet_branch.py"
  solver_id: "floquet_ed_v2"
  solver_method: "exact_diagonalization_floquet"
compute:
  backend: "slurm_ssh"
  host: "quest-hpc"
  slurm_job_id: "4829104"
  array_spec: "0-23"
  walltime_sec: 1842
  started_at: "2026-12-18T14:02:11Z"
  finished_at: "2026-12-18T14:32:53Z"
statepoint_space:
  physical_params:              # What physical system / regime is being studied
    model: "fluxonium_driven"
    E_J_GHz: 4.0
    E_C_GHz: 1.0
    E_L_GHz: 0.5
    phi_ext: [0.48, 0.50]       # hard high-hybridization points only!
    drive_amp_GHz: [0.05, 0.10, 0.20]
  numerical_params:             # Discretization & solver knobs (convergence axes!)
    n_cut: [30, 50, 70, 90]
    n_harmonics: [8, 12]
    integrator: "zvode"
    atol: 1.0e-11
  regime_tags: ["sweet_spot_vicinity", "strong_drive"]
```

**Why this separation is transformative:**
- Two runs with identical `physical_params` and varying `numerical_params` are **automatically recognized as a Convergence Check** (`converges_check_of`).
- Two runs with identical `physical_params` and different `solver_method` (e.g., `floquet_ed` vs. `time_evolution_qutip`) are **automatically recognized as a Cross-Method Check** (`cross_checks`).
- A run whose `physical_params` is a *strict subset* of an earlier sweep (Harry's exact `OpenResearch#1403` example!) is **never** naively average-compared against the broader sweep.

#### B. Numerical Health Contract Schema (Replacing ML Red/Green Parent Grading)

Instead of a single scalar score vs. parent, every run emits a declarative **`health.json`** checked against explicit physics tolerances:

```yaml
# runs/run_01J9X8A2/health.json
overall_health: "pass_with_warnings"   # enum: pass | pass_with_warnings | fail | incomplete
checks:
  - name: "truncation_convergence_E01"
    category: "convergence"
    metric: "max_abs_diff(n_cut=70 -> 90)"
    value: 3.2e-7
    unit: "GHz"
    threshold: "< 1.0e-6"
    status: "pass"
    scope: "all 6 physical points"
  - name: "floquet_unitarity_drift"
    category: "conservation_invariant"
    metric: "max ||U^dag U - I||_2"
    value: 4.1e-11
    threshold: "< 1.0e-9"
    status: "pass"
  - name: "branch_tracking_overlap"
    category: "state_tracking"
    metric: "min_adiabatic_overlap"
    value: 0.74
    threshold: ">= 0.85"
    status: "warning"
    failing_points: [{phi_ext: 0.50, drive_amp_GHz: 0.20}]
    diagnostic_hint: "Avoided crossing near drive_amp=0.20 GHz; inspect quasi-energy spectrum."
coverage:
  total_points: 24
  completed: 22
  failed: 1
  diverged: 1
  running: 0
  failed_coords: [{phi_ext: 0.50, drive_amp_GHz: 0.20, n_cut: 90, reason: "OOM_killed"}]
```

#### C. Physically Meaningful Run Card UX (Solving `OpenResearch#1403` #2)

A simulation run card in the tracker displays **four high-signal zones**—and explicitly **forbids** uncalibrated average-delta green/red arrows against Git parents:

```text
+------------------------------------------------------------------------------+
| [CONVERGENCE] run_01J9X8A2 · Fluxonium Strong-Drive Cutoff Check   [Synced]  |
| Code: 8f3a19c (floquet_ed_v2) · Host: quest-hpc (Slurm #4829104) · 30m 42s   |
| Linked Study: Q2 (Drive-Induced Ionization) · Regime: sweet_spot, strong     |
+------------------------------------+-----------------------------------------+
| 1. CASE / REGIME COVERAGE (22/24)  | 3. COMPACT PHYSICAL READOUT             |
|   phi_ext \ amp | 0.05  0.10  0.20 |   log10 |ΔE_01| vs n_cut                |
|   0.48          |  [4]   [4]   [4] |   -3 | *                                |
|   0.50          |  [4]   [4]  [2!x]|   -5 |   *   *                          |
|   Legend: [n]=ok  !=warn  x=OOM    |   -7 |         *   *  --- tol (1e-6)    |
+------------------------------------+        30   50   70   90  (n_cut)       |
| 2. NUMERICAL HEALTH TOLERANCES     |   Summary: Converged to <3.2e-7 GHz at  |
|   [PASS] Truncation ΔE: 3.2e-7 GHz |   n_cut=70 for amp<=0.10; avoided       |
|   [PASS] Unitarity ||U†U-I||: 4e-11|   crossing at (0.50, 0.20) needs finer  |
|   [WARN] Branch overlap: 0.74<0.85 |   drive step; n_cut=90 hit OOM (64GB).  |
+------------------------------------+-----------------------------------------+
| 4. SYNCED ARTIFACTS: [digest.json 18KB] [conv_curve.svg] [spectra.h5 1.4GB*] |
| Actions: [Inspect HDF5] [Open Side Chat] [Promote to Layer-2 Evidence]       |
+------------------------------------------------------------------------------+
  * remote-pinned on quest:/scratch/researcher/runs/run_01J9X8A2 (lazy slice fetch)
```

#### D. Declarative Remote SSH/Slurm Artifact Sync Manifest (Solving `OpenResearch#1403` #3)

To prevent HPC scratch auto-pruning from destroying numerical outputs while avoiding pulling 50 GB wavefunctions blindly over SSH, every run inherits or declares a **`sync_policy.yaml`**:

```yaml
# Declarative Remote Artifact Sync & Retention Contract
sync_policy:
  always_sync_back:              # Pulled immediately on job completion (or periodically during sweep)
    - "health.json"
    - "digest.json"              # Downsampled observables + coverage matrix (<1 MB)
    - "plots/*.{svg,png,pdf}"
    - "summary/*.{json,npz}"
    max_file_size_mb: 50
  selective_hdf5_pull:           # Server-side Python slice extractor runs on login/compute node before transfer!
    - source: "outputs/full_sweep.h5"
      extract_datasets: ["/eigenvalues", "/overlaps", "/metadata"]
      exclude_datasets: ["/full_eigenstates_complex128"]  # stays on HPC!
      local_target: "artifacts/spectra_slim.h5"
  remote_retention:
    default_ttl_days: 14
    pin_if_referenced_by_layer2: true   # Auto-protects remote dir from harness pruner if linked to any Claim/Figure!
    pin_manifest_path: ".research/remote_pins.json"
```

**Pre-Prune Safety Invariant:** Before the harness (or a cleanup agent) deletes any remote run directory on SSH/Slurm, it queries `.research/index.sqlite` for incoming `evidenced_by` edges from Layer 2. If any non-retired `NumericalEvidence` or `PaperArtifact` references that `run_id`, pruning is **hard-blocked** (or automatically promotes the raw HDF5 to cold archive storage first).

#### E. How Dual-Graph Completely Eliminates the Git-Ancestry Bug

Revisit Danyang's exact scenario from [`OpenResearch#1403`](https://github.com/alphaXiv/OpenResearch/issues/1403):

```text
GIT HISTORY (Code Timeline — Layer 1 CodeSnapshots):
  c1 (solver v1, has sign bug) ──▶ c2 (fixes phase sign bug during Study A) ──▶ c3 (adds 2D lattice model)

LAYER 1 (Execution Provenance DAG):
  c1 ──uses_code──▶ run_A1 (1D scaling, buggy)
  c2 ──uses_code──▶ run_A2 (1D scaling, bugfixed rerun)
  c2 ──uses_code──▶ run_B1 (2D lattice pilot — shares code c2, ZERO link to run_A1/A2!)
  c3 ──uses_code──▶ run_B2 (2D lattice sweep)

LAYER 2 (Epistemic / Logical Knowledge Graph):
  ┌─ Cluster: Study A (Q1: 1D Fluxonium Scaling) ──────────────────────────────┐
  │  ev_A1 [evidenced_by: run_A1] ◀──supersedes (reason: solver_bugfix c2)── ev_A2 [evidenced_by: run_A2]
  │  ev_A2 ──supports──▶ claim_A1 ──addresses──▶ Q1                           │
  └────────────────────────────────────────────────────────────────────────────┘

  ┌─ Cluster: Study B (Q2: 2D Coupler Lattice Hybridization) ──────────────────┐
  │  ev_B1 [evidenced_by: run_B1] ──converges_check_of──▶ ev_B2 [run_B2]       │
  │  ev_B2 ──supports──▶ claim_B1 ──addresses──▶ Q2                           │
  └────────────────────────────────────────────────────────────────────────────┘
```

**Result:** Study B *never* appears under Study A in the logical graph. Yet if a future bug is discovered in commit `c2`, querying Layer 1 (`WHERE code_snapshot.git_commit IN descendants(c2)`) instantaneously identifies **both** `run_A2` and `run_B1` and propagates staleness badges to both `ev_A2` and `ev_B1` in Layer 2! You get 100% of Git's causal traceability with **0% of Git ancestry's conceptual distortion**.

---

### 2.3 Layer 2: Mutable Epistemic & Logical Knowledge Graph (Feature #6)

#### A. Node Ontology (10 First-Class Physics-Native Types)

| Node Type | Prefix | Purpose & Epistemic Role | Key Schema Fields (YAML Frontmatter) |
| :--- | :--- | :--- | :--- |
| **`Question`** | `q_` | Open scientific inquiry organizing a line of research. | `status` (`open\|partial\|resolved\|shelved`), `priority`, `parent_question` (optional), `target_paper_section` |
| **`PhysicalPicture`** | `pic_` | Qualitative mechanism, intuitive physical narrative, or effective toy model explaining *why* a phenomenon occurs. | `mechanism_summary`, `key_scales` (e.g., $\Delta \gg g$), `diagram_asset` (SVG/TikZ), `valid_regimes` |
| **`Claim`** | `clm_` | Atomic, falsifiable scientific assertion proposing an answer to a `Question`. Strictly separated from raw evidence. | `statement` (1–2 crisp sentences + LaTeX), `verification_state`, `confidence` (`speculative\|working\|verified\|refuted`), `regime_scope` (IDs of `AssumptionOrRegime` nodes) |
| **`AssumptionOrRegime`** | `asm_` | **First-class ATMS assumption & validity-domain node** (e.g., "RWA holds", "$|\Delta|/g > 10$", "$T = 0$"). Solves N-ary qualifier loss! | `predicate` (symbolic/structured condition), `status` (`active\|questioned\|violated`), `parameter_bounds` |
| **`AnalyticalDerivation`** | `der_` | Exact or perturbative derivation, lemma, theorem, or symbolic calculation. | `tex_anchor` (`file.tex#label`), `sympy_script`, `lean_decl` (`MyProj.thm_name`, auto-synced via `LeanArchitect`), `formal_status` (`informal\|sympy_checked\|lean_stated\|lean_proved`) |
| **`NumericalEvidence`** | `ev_` | Curated empirical observation extracted from 1+ Layer 1 runs (past-tense, parameter-bound). The primary bridge from Layer 1 to Layer 2. | `run_ids` (`[run_...]`), `artifact_refs` (SHA-256 + HDF5 dataset slice), `health_rollup`, `observable_summary`, `plot_asset` |
| **`CrossCheck`** | `chk_` | Quantitative verification comparing two independent methods (e.g., Floquet ED vs. Time-Evolution, or Perturbation Theory vs. Numerics). | `target_a`, `target_b`, `discrepancy_metric`, `tolerance`, `agreement_status` (`agreed\|discrepancy_found\|stale`) |
| **`NegativeResult`** | `neg_` | First-class capture of dead ends, counterexamples, broken approximations, or failed ansatzes ("Why Approach X fails in Regime Y"). | `failed_approach`, `failure_mode` (`physical_breakdown\|numerical_instability\|scaling_wall`), `counterexample_run_id`, `lesson_for_agents` (injected into agent prompts to stop repeat mistakes!) |
| **`LiteratureAnchor`** | `lit_` | External grounding from Zotero / arXiv / BibTeX. | `citekey`, `zotero_key`, `arxiv_id`, `doi`, `extracted_eq_or_claim`, `relation_to_our_work` |
| **`PaperArtifact`** | `fig_` / `tab_` / `sec_` | Publication-binding node anchoring a manuscript figure, table, or claim directly to verified upstream derivations and numerical runs. | `manuscript_path`, `latex_label`, `plot_script` (e.g., Marimo `.py`), `freeze_state` (`draft\|camera_ready\|locked`), `readiness_score` |

#### B. Typed Edge Ontology (12 Semantic Relations + Propagation Semantics)

Every edge is a first-class reified record supporting **qualifiers** (solving the N-ary scientific relation problem) and explicit **staleness propagation rules**:

| Edge Type | Direction (`source -> target`) | Polarity / Semantics | Staleness Propagation Rule |
| :--- | :--- | :--- | :--- |
| **`addresses`** | `Claim \| PhysicalPicture \| NegativeResult -> Question` | Attempts to answer or bound the inquiry | Status rollup only (updates Question readiness) |
| **`supports`** | `NumericalEvidence \| AnalyticalDerivation \| CrossCheck \| LiteratureAnchor -> Claim` | Provides positive epistemic warrant | **Soft/Weighted:** Stale source marks Claim `partially_stale (k/n fresh)` |
| **`contradicts`** | `NumericalEvidence \| NegativeResult \| CrossCheck \| LiteratureAnchor -> Claim` | Falsifies or creates tension with a Claim | **Alert:** Automatically flags Claim `contested` until resolved via `supersedes` or regime split |
| **`depends_on`** | `Derivation \| Claim \| CrossCheck -> Derivation \| Claim` | Logical/mathematical prerequisite (auto-extracted from Lean/TeX `\uses` when available) | **Hard:** Upstream hash/status change marks downstream `stale_derivation_changed` |
| **`assumes`** | `Claim \| Derivation \| PhysicalPicture -> AssumptionOrRegime` | Declares validity regime / approximation premise (ATMS justification) | **Hard (ATMS):** If Assumption flips to `violated` or bounds shrink, all transitive dependents flip to `stale_assumption_changed` |
| **`approximates_in_regime`** | `Derivation \| PhysicalPicture -> PhysicalPicture \| NumericalEvidence` | Effective model approximates full model within qualified regime | **Hard on regime change;** requires `regime_id` qualifier |
| **`converges_check_of`** | `NumericalEvidence -> NumericalEvidence` | Higher-resolution/cutoff run verifying numerical convergence of base sweep | **Health Rollup:** Failure or staleness degrades base Evidence's numerical trust badge |
| **`cross_checks`** | `Node <-> Node` (via `CrossCheck` or direct) | Independent method verification with quantitative residual bound | **Symmetric Alert:** Change on either side triggers `recheck_discrepancy` |
| **`supersedes`** | `NewNode -> OldNode` | Replaces outdated/buggy/coarser result with explicit `reason` (`bugfix\|higher_precision\|conceptual_shift`) | **Dampener / Resolution:** Clears staleness on downstream consumers once they re-bind to `NewNode` |
| **`refines`** | `Claim \| Question -> Claim \| Question` | Narrows, quantifies, or splits a broader claim/question | Structural lineage (no hard invalidation) |
| **`evidenced_by`** | `Layer 2 NumericalEvidence -> Layer 1 ExecutionRun \| ArtifactBlob` | Cryptographic/ID bridge pinning epistemic evidence to immutable provenance | **Hard:** Code fix/retraction on Layer 1 run flags Evidence `stale_code_changed` |
| **`feeds_figure`** | `NumericalEvidence \| Derivation \| Claim -> PaperArtifact` | Declares exact provenance of a publication figure, table, or theorem | **Hard (Publication Gate):** Any upstream staleness or health failure blocks `camera_ready` status! |

#### C. Canonical Plain-Text Storage + Disposable SQLite Index

Learning from **Logseq OG vs. DB**, **Obsidian Discourse Graph**, and **Renku 1.0's RDF failure**, the storage architecture follows one strict rule: **Git-tracked plain text is the canonical source of truth; SQLite is a fast, disposable, millisecond-rebuilt derived index.**

```text
project-root/
├── knowledge/                       # LAYER 2 — Git-tracked, human & agent readable
│   ├── schema.yaml                  # Project-specific custom tags, tolerances, regime predicates
│   ├── nodes/
│   │   ├── q_01J9W1-drive-ionization.md
│   │   ├── clm_01J9W9-rwa-breaks-above-0p15.md
│   │   ├── asm_01J9W2-dispersive-rwa.md
│   │   ├── ev_01J9X9-floquet-conv-sweetspot.md
│   │   └── neg_01J9Y3-perturbation-diverges-crossing.md
│   ├── edges.jsonl                  # Sorted canonical edge list (1 JSON obj/line -> clean Git diffs!)
│   ├── proposals/                   # Pending Agent GraphPatches awaiting human review
│   │   └── patch_01J9Z4-split-strong-drive.json
│   └── views/                       # Declarative visual layout & projection specs (decoupled from truth!)
│       ├── main-argument-map.view.yaml   # Human-pinned (x,y), collapsed clusters, zoom state
│       └── paper-fig2-storyboard.view.yaml
├── runs/                            # LAYER 1 — Provenance manifests (Git-tracked metadata; heavy blobs pointer-only)
│   ├── manifest.jsonl               # Append-only run index
│   └── run_01J9X8A2/
│       ├── meta.json                # CodeSnapshot + split Statepoint + Slurm info
│       ├── health.json              # Tolerance checks + coverage matrix
│       ├── digest.json              # Compact downsampled observables for instant card plotting
│       ├── sync_policy.yaml         # Remote retention & selective HDF5 pull rules
│       └── artifacts.dvc.json       # SHA-256 pointers to local slim files + remote HPC paths
└── .research/                       # GITIGNORED local engine cache
    ├── index.sqlite                 # Rebuilt in <100ms via filesystem watcher; powers SQL/FTS/ATMS queries
    └── layout_cache.json            # Ephemeral ELKjs computed coordinates for unpinned nodes
```

**Why every detail here solves a known failure mode:**
- **Immutable ULID Node IDs (`clm_01J9W9`) inside YAML frontmatter:** Renaming a Markdown filename or editing a Claim's wording *never* breaks an edge in `edges.jsonl` (fixing Obsidian Discourse Graph's rename fragility!).
- **`edges.jsonl` (sorted by `(edge_id)`):** Adding/editing an edge is a single-line Git diff—avoiding massive JSON merge conflicts when parallel subagents or human + agent edit the graph concurrently.
- **Separated `views/*.view.yaml`:** Dragging boxes on a canvas modifies `views/*.view.yaml`, *never* polluting `nodes/*.md` or `edges.jsonl` with coordinate noise.
- **Disposable `.research/index.sqlite`:** Gives sub-millisecond recursive CTE traversals (staleness propagation, regime coverage tables, full-text search) and exposes clean MCP tools (`kg_query`, `kg_staleness_trace`, `kg_propose_patch`) to any agent (Claude Code, Codex, OpenCode, Gemini CLI) without Postgres/RabbitMQ operational burden!

Example canonical node file (`knowledge/nodes/ev_01J9X9-floquet-conv-sweetspot.md`):

```markdown
---
id: ev_01J9X9
type: NumericalEvidence
title: "Floquet quasi-energy converges to <3.2e-7 GHz by n_cut=70 for drive_amp <= 0.10 GHz"
status: verified
verification_state: fresh_verified
pin_level: cluster_pinned
clusters: ["q_01J9W1", "fig_2_ionization"]
layer1_bindings:
  - run_id: run_01J9X8A2
    artifact_sha256: "sha256:9b12f0..."
    hdf5_slice: "spectra_slim.h5:/eigenvalues"
    health_status: pass_with_warnings
provenance_hash: "blake3:4a9c..."
created_by: "agent:sim-verifier"
reviewed_by: "human:researcher"
updated_at: "2026-12-18T15:10:00Z"
---

At $\phi_{\text{ext}} \in \{0.48, 0.50\}$ and drive amplitudes $A_d \le 0.10\text{ GHz}$, increasing
charge cutoff $n_{\text{cut}}$ from $70 \to 90$ shifts the $0\text{--}1$ transition by at most
$3.2 \times 10^{-7}\text{ GHz}$ (unitarity drift $4.1 \times 10^{-11}$).

At $(0.50, 0.20\text{ GHz})$, adiabatic branch overlap drops to $0.74$ across a multi-photon avoided
crossing; convergence there remains **unconfirmed** due to OOM at $n_{\text{cut}}=90$.
```

Example edge lines in `knowledge/edges.jsonl`:

```json
{"id":"ed_01J9XA","type":"evidenced_by","source":"ev_01J9X9","target":"run_01J9X8A2","qualifiers":{"slice":"/eigenvalues"},"created_by":"agent:sim-verifier","state":"accepted"}
{"id":"ed_01J9XB","type":"supports","source":"ev_01J9X9","target":"clm_01J9W9","qualifiers":{"regime_id":"asm_01J9W2","quant_margin":"3.2e-7 GHz"},"created_by":"agent:synthesis","state":"proposed"}
```

---

## 3. Solving the "Constantly Re-Organized" Problem

The defining challenge of Feature #6 is **continuous conceptual refactoring without cognitive whiplash or silent epistemic corruption**. Below are the six concrete mechanisms that solve it together.

### 3.1 Three-Tier Governance & Proposed Graph-Diff Reviews ("PRs for Knowledge Structure")

AI agents MUST be empowered to continuously synthesize and restructure knowledge—without silently rewriting the researcher's beliefs or teleporting cards across the screen. We enforce **Three Autonomy Tiers**:

| Governance Tier | Allowed Mutations | UX Behavior | Why |
| :--- | :--- | :--- | :--- |
| **Tier A: Auto-Apply (Non-Disruptive)** | Ingesting Layer 1 `ExecutionRun` / `HealthReport` records; auto-extracting compiler-verified edges (`LeanArchitect`, TeX `\uses`, Marimo cell deps); computing downstream `stale_*` badges; placing new draft `NumericalEvidence` / `LiteratureAnchor` cards in the **Staging Inbox**. | Zero movement of existing canvas nodes; status pills/badges update live; Inbox counter increments (`+3 new findings`). | Ground-truth facts and mechanical staleness must never lag behind reality, yet must never jostle the user's spatial layout. |
| **Tier B: Proposed `GraphPatch` (Visual Diff Review)** | Structural & epistemic reorganization: creating/editing `Claim` or `PhysicalPicture` nodes; **merging** redundant nodes; **splitting** an overloaded Claim by regime; **re-clustering** nodes under a new `Question`; adding `supports`/`contradicts`/`supersedes` edges; demoting dead ends to `NegativeResult`. | Agent writes a typed `GraphPatch` to `knowledge/proposals/`. Clicking **"Review Refactor (5 ops)"** renders a **Visual Graph Diff Overlay** directly on the canvas (see below) with per-operation **Accept / Edit / Reject** checkboxes. | Mirrors Git PR review for conceptual structure: the agent does 95% of the cognitive synthesis and reorganization work; the physicist retains 100% epistemic authority in 15 seconds. |
| **Tier C: Human-Locked / Protected** | Modifying `lock: canonical` claims; altering frozen `PaperArtifact` (`camera_ready`) bindings; permanently deleting Layer 1 data referenced by any active or archived Layer 2 node. | Hard-blocked by harness validator; agent can only attach an advisory `contradicts` or `needs_review` alert flag. | Prevents silent corruption of verified theorems, manuscript figures, or expensive HPC runs. |

#### Typed `GraphPatch` Operation Grammar
Every agent reorganization is expressed as an atomic, reversible list of typed graph refactoring operations (never raw file overwrites):
- `CreateNode(node_spec)` / `UpdateNodeBody(id, diff)`
- `MergeNodes(source_ids[], target_spec, redirect_edges: true)` — preserves old IDs as tombstones/aliases so citations never break!
- `SplitNode(source_id, new_nodes[], edge_remapping)` — e.g., splitting a broad Claim into `weak_drive` and `strong_drive` regime claims.
- `PromoteToClaim(evidence_ids[], claim_spec)` / `DemoteToNegativeResult(node_id, failure_mode, lesson)`
- `SupersedeNode(old_id, new_id, reason)` — automatically re-wires active `feeds_figure` / `supports` edges on approval while keeping `old_id` dimmed in provenance history.
- `RegroupCluster(node_ids[], target_cluster_id, rationale)` — moves nodes across conceptual clusters.

#### Visual Graph Diff Overlay UX
When reviewing a `GraphPatch`, the canvas enters **Diff Mode** (inspired by code diffs + dynamic graph small-multiples):
- **Green solid border + `+` badge:** Proposed new nodes/edges.
- **Amber border + curved dashed ghost arrow from previous position:** Moved/regrouped nodes (showing *where* they came from!).
- **Blue split/merge halo:** Two cards visually bracketed into a merged card, or one card fanning into two regime-split cards.
- **Red strikethrough / dimmed:** Nodes/edges proposed for `supersedes` or retirement.
- **Rationale sidebar:** Lists each logical operation with its 1-line physics justification and checkboxes (`[x] Accept`, `[ ] Reject`). Applying creates a clean Git commit on `knowledge/`, enabling instant one-click **Undo Refactor**.

### 3.2 Spatial Stability & Mental-Map Preservation

Drawing directly on Misue et al.'s (1995) mental-map preservation models (orthogonal ordering + proximity preservation) and ELKjs layout mechanics, we prevent spatial disorientation through four rules:

1. **Three-Level Human Pin Hierarchy** (stored in `views/*.view.yaml`):
   - `pin_level: none` — ELKjs auto-layouts freely within its assigned cluster.
   - `pin_level: cluster_pinned` — The human locked the *Cluster/Question box's* spatial quadrant (e.g., Study A is always top-left, Study B is always top-right); ELKjs freely lays out children *inside* that box without moving the neighborhood.
   - `pin_level: hard_pinned` — The human explicitly dragged/locked a specific card at `(x, y)`. ELKjs excludes hard-pinned nodes from coordinate overwriting and routes edges around them.
2. **Incremental Layout with `considerModelOrder`:** Configure ELKjs layered layout with:
   - `elk.considerModelOrder = true`
   - `elk.layered.considerModelOrder.strategy = NODES_AND_EDGES`
   - `elk.layered.crossingMinimization.forceNodeModelOrder = true`
   So inserting 2 new Evidence nodes into Study A *never* flips Study A from left to right or reshuffles unrelated branches.
3. **Animated Transitions + Ghost Trails:** Accepting a `GraphPatch` interpolates moved nodes smoothly over ~350 ms with a 2-second fading dashed trajectory line from each card's old position to its new position, letting the human eye track structural reorganization effortlessly.
4. **3-Tier Semantic Zoom (Eliminating the 170-Node Hairball from `OpenResearch#431`):**
   - **Macro Zoom (`< 40%`):** Only Compound Clusters (`Question`, `PaperFigure`, `Study`) render as clean summary tiles showing counts (`4 verified / 1 stale / 1 contested`), aggregate health ring, and inter-cluster dependencies. Zero micro-edge spaghetti!
   - **Meso Zoom (`40% – 85%`):** Epistemic cards show title, type icon, verification pill, regime chip, and compact SVG thumbnail plot.
   - **Micro Zoom (`> 85%`):** Full rendered KaTeX equations, Lean proof badge, mini parameter-coverage grid, and inline click-to-open side chat / HDF5 inspector.
   - Plus first-class **Fit-to-View**, **Focus Neighborhood (1–2 hop spotlight)**, **Keyboard Pan/Hop**, and **Filter by Status (`show only stale / contested / Fig 2 lineage`)**.

### 3.3 Semantic Auto-Clustering Without Corrupting Ground Truth

A fatal flaw of file-tree or single-parent experiment organizers is forcing a node to live in *one* place. In our model:
- **Membership is multi-label and non-destructive:** Clusters are declarative queries or `clusters: [...]` tags on nodes. A single `NumericalEvidence` node can appear in **Cluster Q1 (Ionization Mechanism)**, **Regime R2 (Strong Drive)**, and **Paper Figure 2** simultaneously—implemented as lightweight visual projections of the same ULID node (Heptabase's strongest insight).
- **Agent "Synthesis Pass" Triggers:** A dedicated lightweight **Knowledge Organizer Agent** can run either on-demand ("Reorganize Study A") or automatically after milestones (e.g., when a Slurm sweep completes, when ≥5 unclustered draft nodes accumulate in the Staging Inbox, or before drafting a paper section). It uses typed edges + regime predicates + Layer 1 parameter overlap + semantic similarity to propose a clean `GraphPatch`—e.g., detecting that 6 scattered runs actually form a 2D convergence study and bundling them into one structured `NumericalEvidence` + `CrossCheck` cluster.

### 3.4 Automated Staleness Propagation Engine (ATMS + Salsa Incremental Model)

When Lemma A gets a sign correction, Assumption RWA is violated, or Solver B fixes a bug, how does the researcher instantly know which downstream Claims, Cross-Checks, and Paper Figures can no longer be trusted?

We combine **Johan de Kleer's Assumption-Based Truth Maintenance System (ATMS)** with **Salsa-style incremental hash verification**:

#### Algorithm: Incremental Dependency & Staleness Propagation
Each node $v$ stores:
- `self_hash(v)`: cryptographic hash of $v$'s own statement / TeX span / Lean decl / Layer 1 `run_id` + `artifact_sha256` / Assumption status.
- `verified_against: Map<parent_id, parent_effective_hash>`: snapshot of the exact upstream hashes when $v$ was last verified.
- `staleness_reasons: List<{root_cause_id, path[], cause_kind, detected_at}>`.

Whenever an event occurs (a Git commit touches a solver file linked to a `CodeSnapshot`, a Lean theorem breaks or changes signature, a LaTeX `\label` equation changes, an `AssumptionOrRegime` flips to `violated`, or a `NumericalEvidence` is superseded by a bugfix):

```python
# Pseudocode executed deterministically inside the local SQLite engine (<10 ms)
def propagate_staleness(changed_root_ids: list[str], cause_kind: str):
    queue = deque((rid, [rid]) for rid in changed_root_ids)
    visited = set()

    while queue:
        curr_id, path = queue.popleft()
        for edge in db.outgoing_propagating_edges(curr_id):
            target = db.get_node(edge.target)
            if edge.type in ("depends_on", "assumes", "evidenced_by", "feeds_figure", "approximates_in_regime"):
                # Hard invalidation: target's verified_against hash no longer matches curr's effective_hash
                if target.verified_against.get(curr_id) != db.effective_hash(curr_id):
                    mark_stale(target, state=f"stale_{cause_kind}", root=path[0], trace=path + [target.id])
                    if target.id not in visited:
                        visited.add(target.id)
                        queue.append((target.id, path + [target.id]))

            elif edge.type == "supports":
                # Soft/weighted rollup: count fresh vs stale supporting evidences
                fresh, total = db.count_fresh_supporters(target.id)
                if fresh == 0:
                    mark_stale(target, state="stale_unsupported", root=path[0], trace=path + [target.id])
                else:
                    mark_stale(target, state="partially_stale", note=f"{fresh}/{total} supports fresh",
                               root=path[0], trace=path + [target.id])

            elif edge.type == "cross_checks":
                mark_stale(target, state="recheck_required", root=path[0], trace=path + [target.id])
```

**Clearing Staleness (Early Cutoff, Salsa-Style):**
If a solver bugfix produces a new run `run_A2` whose extracted observable agrees with `run_A1` within the tolerance declared on `ev_A1 -> clm_A1`, the verifier agent can perform an **early-cutoff re-verification**: `ev_A2` supersedes `ev_A1`, `clm_A1` re-hashes against `ev_A2` without needing to rewrite downstream text, and `fig_2` automatically flips back to green once its Marimo plot script re-runs and passes checks!

**Bi-Temporal Timeline Scrubbing:**
Because every `knowledge/` state is Git-committed and every `supersedes` edge carries `(valid_regime, superseded_at, reason)`, the UI can offer a **Time-Travel Slider** showing the exact epistemic graph at any past milestone (e.g., *"Before we dropped RWA on Dec 10"*), ensuring abandoned physical pictures remain inspectable rather than erased.

### 3.5 Five Synchronized Multi-View Projections

One canonical Dual-Graph database powers **five specialized views** (selecting a node in any view highlights it across the others):

1. **Logical Argument Map (Default Visual Canvas — React Flow + ELKjs):** Compound clusters grouped by `Question` or `PhysicalPicture`, showing typed epistemic edges, staleness halos, and inline plot/equation cards.
2. **Parameter-Regime Coverage Matrix (Physics Verification Table):** Automatically pivots `AssumptionOrRegime` / physical parameter bins (rows) against verification methods (`Analytical`, `Exact Diag`, `Floquet`, `Time-Evolution`, `Convergence Check`, `Lean Formalization` — columns). Every cell shows `[PASS]`, `[WARN]`, `[STALE]`, `[FAIL]`, or **`[GAP]`**, making missing convergence checks or uncovered regimes glaringly obvious!
3. **Paper-Figure Storyboard (Publication Readiness View):** Inverted dependency tree rooted at `Fig 1`, `Fig 2`, `Table 1`, `Eq. (12)`. Displays a **Publication Readiness Checklist** per figure: *Are all upstream numerical runs converged? Any stale assumptions? Are raw HDF5s remote-pinned? Is the Marimo plotting script clean?* Also exports a **Workflow Run RO-Crate** on submission.
4. **Formal Blueprint DAG (`LeanBlueprint` / `LeanArchitect` Projection):** Filters to `AnalyticalDerivation` + `AssumptionOrRegime` + `Claim` nodes, applying `leanblueprint` color semantics (not ready / ready to formalize / Lean-stated / Lean-proved) directly synced with Lean 4 `@[blueprint]` exports and LaTeX `\label`s.
5. **Provenance & Execution Lineage View (Layer 1 Explorer):** Dedicated run table + AiiDA/Signac-style execution DAG (`CodeSnapshot -> Statepoint -> Slurm Sweep -> Synced Artifacts`) for debugging numerical runs, inspecting Slurm coverage heatmaps, and triggering remote selective syncs—kept completely out of Layer 2 unless the researcher clicks *"Inspect Layer 1 Provenance"* on an Evidence card.

### 3.6 Concrete End-to-End Walkthrough (Superconducting Qubit Physics Scenario)

1. **Day 1 — Study A Begins:** Researcher creates `q_01` (*"What sets the drive-induced ionization threshold in driven fluxonium?"*) and `asm_01` (*"RWA + dispersive limit"*). Agent runs initial sweep `run_01` on Slurm (commit `c1`), syncs `digest.json` + `health.json` + plots automatically (leaving 12 GB eigenstates pinned on HPC), and places draft `ev_01` into the Staging Inbox. Researcher approves `ev_01 --supports--> clm_01` (`fig_1` linked).
2. **Day 3 — Bugfix on `c2`, Unrelated Study B Branches:** While debugging an anomaly in Study A, researcher fixes a matrix-element phase sign bug in `src/solvers/fluxonium.py` (commit `c2`) and immediately starts *Study B* (`q_02`: *"2D coupler lattice hybridization"*) on commit `c2` (`run_B1`).
   - **Layer 1** faithfully records `run_B1 --uses_code--> c2`.
   - **Layer 2** places `q_02` in its own clean cluster—**zero false parent-child coupling to Study A**.
   - **Staleness Engine** detects that `c2` modified `src/solvers/fluxonium.py` (used by `run_01`) and immediately flags `ev_01`, `clm_01`, and `fig_1` as **`stale_code_changed`** with causal trace `c2 -> run_01 -> ev_01 -> fig_1`. Study B remains green.
3. **Day 4 — Focused Convergence Check (Fixing `OpenResearch#1403` #2):** Agent launches `run_02` on `c2` covering *only* the hardest strong-drive parameter points ($\phi_{\text{ext}} \in \{0.48, 0.50\}$, $n_{\text{cut}} \in [30, 50, 70, 90]$).
   - Run card displays `[CONVERGENCE]`, a 2D coverage grid (`22/24`, flagging OOM at $n_{\text{cut}}=90$), green tolerance checks (`ΔE = 3.2e-7 < 1e-6 GHz`, unitarity `4.1e-11`), warning on branch overlap (`0.74 < 0.85`), and compact convergence curve SVG—**no misleading red "worse average than parent" badge**.
4. **Day 5 — Continuous Reorganization via `GraphPatch`:** The focused convergence run reveals that RWA breaks down above $A_d = 0.15\text{ GHz}$. The Synthesis Agent submits `patch_01`:
   - `SplitNode(clm_01 -> [clm_01a (weak drive, RWA valid), clm_01b (strong drive, multi-photon crossing)])`
   - `CreateNode(neg_01: "RWA perturbation diverges at avoided crossing (phi=0.50, A_d=0.20)")` with `lesson_for_agents`
   - `SupersedeNode(ev_01 -> ev_02, reason="bugfix_c2_and_converged")`
   - `UpdateEdge(ev_02 -> fig_1)`
   Researcher opens the **Visual Diff Overlay** (Study A's cluster stays anchored at top-left via `cluster_pinned`), sees the split + ghost arrows, checks all 4 ops, clicks **Approve**. `fig_1` re-runs its Marimo plot script against `ev_02` and flips green!

---

## 4. Concrete Phase 2 Evaluation Criteria & Scoring Rubric (Features #2 & #6)

Phase 2 deep-clone repo auditors MUST score every candidate harness, extension, or scientific tool against these **12 anchored criteria** (0–5 scale each) plus the **Source-Code Inspection Checklist**.

### 4.1 Rubric A — Feature #2: Numerical Simulation Tracker & Scientific Provenance

| Criterion | 0 (Absent / Hostile) | 2 (Basic / ML-Bound) | 4 (Strong / Extensible) | 5 (Physics-Native Ideal) |
| :--- | :--- | :--- | :--- | :--- |
| **2.1 Non-Scalar Run Cards & Numerical Health Contracts** | Single scalar score graded red/green vs. parent, or raw logs only. | Tracks multiple scalar metrics in a table, but no pass/warn tolerance predicates. | Supports custom JSON metrics & status badges; can disable misleading parent-average grading. | First-class tolerance contracts (convergence error, residual, norm/unitarity drift), explicit run types (`sweep`, `convergence`, `cross_check`), zero naive average-vs-parent grading. |
| **2.2 Parameter-Space & Regime Coverage** | Flat list of runs or `1 of 3` progress counter only. | Tabular hyperparameter filtering across flat key-value pairs. | Groups sweep sub-runs and shows completed/failed parameter coordinates. | Separates `physical_params` vs. `numerical_params`; renders 1D/2D regime coverage heatmaps (done/running/warn/failed/OOM) and auto-detects convergence vs. cross-method checks. |
| **2.3 Decoupling Execution from Git Ancestry** | Strictly single `parentExperimentId` / Git branch tree. | Tags/folders exist as minor UI filters over a hard-coded Git tree. | Supports multi-tag or study grouping independent of Git branches, though provenance links are weak. | Full Dual-Graph separation: immutable Layer 1 tracks exact `git_commit` + dirty patch, while logical studies/comparisons are completely decoupled from Git parent-child ancestry. |
| **2.4 Remote HPC / Slurm / SSH Execution & Declarative Artifact Sync** | Local only, or SSH terminal logs only (remote data lost on prune). | Runs SSH/Slurm jobs and downloads whole folders blindly. | Configurable post-run file glob sync over SSH/S3; basic remote job status. | Resilient Slurm/SSH array tracking + declarative `sync_policy` (auto-sync digests/plots, server-side selective HDF5 slicing, remote pin protection against cluster scratch pruning). |
| **2.5 Reproducibility & Provenance Completeness** | Manual notes; missing code commit or environment capture. | Captures Git SHA and CLI args (Sumatra/Sacred level). | Captures commit + dirty diff + env + input/output file hashes (DVC/AiiDA level). | Full immutable provenance DAG (`CodeSnapshot` + env digest + split Statepoint + content-hashed artifacts + parent workflow/sub-jobs), exportable to Workflow Run RO-Crate. |
| **2.6 Scientific Media & Compact Observable Previews** | Text logs only; must open external tools for plots/arrays. | Links to static PNG files in a separate artifacts tab. | Inline plot thumbnails on run cards; basic CSV/JSON preview. | Compact observable plots + 1–2 line physical regime summary directly on run cards, plus one-click HDF5/NPZ slice viewer (e.g., H5Web) and side-by-side curve overlay across runs. |

### 4.2 Rubric B — Feature #6: Visual, Continuously Re-Organized Logical Knowledge Graph

| Criterion | 0 (Absent) | 2 (Basic Static Notes / Hairball) | 4 (Strong Visual Graph) | 5 (Living Epistemic Physics Graph) |
| :--- | :--- | :--- | :--- | :--- |
| **6.1 Epistemic Schema Richness & Typed Edges** | Untyped wiki links, chat history, or flat folders only. | Generic nodes + free-text edge labels (e.g., plain canvas/mindmap). | Typed Q-C-E-S or custom node schemas (Discourse Graphs / Tana) with typed directional edges. | Physics-complete ontology (Questions, PhysicalPictures, Claims, first-class Assumptions/Regimes, TeX/Lean Derivations, NumericalEvidence, CrossChecks, NegativeResults, Literature, PaperFigures) + reified N-ary edge qualifiers. |
| **6.2 Deep Bidirectional Linking to Code, TeX, Lean & Data** | Graph is purely disconnected text notes. | Manual file-path hyperlinks that rot on rename/refactor. | Links to files/PDFs or Lean declarations (`leanblueprint`), partially synced. | Immutable ULID + content-hash bindings into Layer 1 runs/HDF5 slices, TeX `\label` spans, Lean 4 `@[blueprint]` declarations (`LeanArchitect`), Zotero keys, and Marimo figure scripts. |
| **6.3 Continuous Agent Reorganization & Mental-Map Safety** | Purely manual editing OR agent overwrites files/graph blindly. | Agent can append notes/cards, but cannot refactor structure safely. | Supports auto-layout + manual pinning, OR text PR diffs without visual graph diffing. | Three-tier autonomy (`Auto-Apply` Staging Inbox vs. `GraphPatch` visual diff overlays with accept/reject vs. `Human-Locked` canonical nodes) + pin hierarchy (`none`/`cluster`/`hard`) + ELK `considerModelOrder` + animated morphing & Git undo. |
| **6.4 Automated Staleness Propagation & Contradiction / Dead-End Capture** | Zero change propagation; outdated claims silently look valid. | Manual "needs review" tags; linear log of failed runs. | File/pipeline staleness (DVC/Marimo) OR formal proof status (`leanblueprint`), but not bridged to epistemic claims. | End-to-end ATMS + Salsa incremental staleness propagation across code -> Layer 1 runs -> Evidence -> Assumptions -> Claims -> Paper Figures, with causal traces, early-cutoff re-verification, and first-class `NegativeResult` capture fed back to agents. |
| **6.5 Multi-View Projections & Scale Ergonomics (100–500+ Nodes)** | Single unclustered force-directed hairball; breaks past ~50 nodes. | Basic zoom/pan + search over one flat canvas view. | Compound clustering + filter/search + fit-to-view; supports 2 views (e.g., canvas + table). | Five synchronized projections over one truth (Argument Map, Parameter-Regime Matrix, Paper-Figure Storyboard, Formal Blueprint DAG, Layer 1 Provenance) + 3-tier Semantic Zoom LOD + multi-board node reuse without duplication. |
| **6.6 Plain-Text / Git Interoperability & Agent-Native API** | Closed proprietary cloud DB; agents cannot inspect or mutate cleanly. | Export-only Markdown or brittle JSON blobs that cause Git merge conflicts. | Local-first Markdown + YAML frontmatter (Obsidian/Foam) readable by agents, but slow/fragile graph queries. | Git-tracked plain-text truth (ULID Markdown + sorted `edges.jsonl` + decoupled `views/*.view.yaml`) compiled to a disposable SQLite index exposing typed MCP/CLI graph query & `GraphPatch` tools to any coding agent. |

### 4.3 Phase 2 Deep-Clone Source-Code Audit Checklist

When auditing any candidate repository in Phase 2, inspect the actual codebase to verify these **8 concrete architectural facts** (never trust README marketing):

1. **Experiment Linking Model:** Inspect the DB/file schema—is lineage hard-coded to a single `parent_id` / `git_branch` column, or does it support a many-to-many typed edge table (`edges(source_id, target_id, relation_type, qualifiers_json)`)?
2. **Metric & Run-Card Coupling:** Inspect the run-summary component—is the red/green delta badge hard-wired to a single `primary_metric` scalar, or can a run card render arbitrary structured health checks, multi-point coverage matrices, and SVG/image digests?
3. **Remote Execution & Artifact Sync Hook:** Inspect the SSH/Slurm runner—does it expose a declarative post-run pull manifest (globs, size limits, selective sync) AND a remote-prune guard before deleting old job folders?
4. **Graph Rendering Engine & Layout Determinism:** Identify the exact frontend library (`@xyflow/react`, `cytoscape`, `tldraw`, `d3-force`, `graphviz`, custom SVG) and check whether layout supports compound nested containers, pinned coordinates, and deterministic incremental updates (not random force-directed re-scrambling!).
5. **Storage Separation (Truth vs. View vs. Index):** Check whether node coordinates (`x, y`) are mixed into semantic node files (bad for Git diffs) and whether the canonical store is Git-diffable plain text vs. an opaque SQLite/Postgres/IndexedDB blob.
6. **Agent Write Interface:** Check how an LLM agent reads/writes experiments or knowledge nodes—does it have structured typed tools (MCP/JSON-RPC/CLI) with validation and diff-proposal staging, or does it just shell out / overwrite Markdown blindly?
7. **Formal / Scientific Bridge Hooks:** Check for existing parsers or extension points for LaTeX (`\label`, `\includegraphics`), Lean 4 (LSP / `LeanArchitect`), HDF5/NPZ (e.g., `h5web`), Marimo/Jupyter, or Zotero/BibTeX.
8. **Forkability / Modularity Verdict for #2 & #6:** Classify whether the repo's #2/#6 subsystem is **(a) Fork-Ready Core**, **(b) Borrowable Component / Pattern** (e.g., adopt `DiscourseGraphs` content-model or `Signac` statepoint hashing or `React Flow + ELKjs` canvas shell), or **(c) Anti-Pattern Warning** (e.g., single-scalar ML tree or monolithic RDF KG).
