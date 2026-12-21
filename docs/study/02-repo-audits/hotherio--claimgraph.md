# Repo Audit: `hotherio/claimgraph`

- **URL:** https://github.com/hotherio/claimgraph
- **Audited Commit:** `f344616` (`2026-11-24`) · **Stars / Forks:** `1★` (Phase 1 baseline) · **Verified License (in `LICENSE`):** `MIT` (`Copyright (c) 2026 Alexandre Quemy / Hother`; vendored `cytoscape.min.js` is also `MIT`)
- **Track / Archetype:** `Tier-1` — `Track E: Visual Epistemic / Discourse / Formal Proof Knowledge Graphs`
- **Primary Stack:** Python `>=3.13` (`typer`, stdlib `tomllib`, external `ckc-lint` parser), Lean 4 metaprogramming (`lake env lean`), vanilla JS + vendored Cytoscape.js / inline SVG
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S`

---

## 1. Executive Verdict

`hotherio/claimgraph` is a crisp, read-only Python CLI/library (~2,835 LOC Python, ~548 LOC JS/CSS, 13 offline test suites) and static HTML/SVG viewer that reconstructs a typed epistemic claim dependency graph from Conventional Knowledge Commits (CKC) Git trailers, `claims.toml` registries, LaTeX Lean Blueprints, and live Lean 4 compiler probes. It genuinely nails **epistemic staleness and blast-radius math**: transitive `effective_status` + `weakest_dep` + `in_question` propagation (`graph.py`), exact reverse-dependency `affected` sets, `O(V+E)` bitset-DP `unlock_power` and bottom-up `reproof_order` curriculum scheduling (`curriculum.py`), 3-way Union-Find reconciliation across LaTeX `\label` × Lean FQN × registry slug (`reconcile.py`), orthogonal validity vs. blueprint-coverage vs. statement-fidelity gates, and a module-system-safe Lean 4 dependency extractor (`leandeps.py`).

For a full theoretical/computational physics auto-research harness, it hits clear walls: it is strictly a read-only post-hoc analyzer coupled to linearized single-branch `git log` history and an unpinned external `ckc-tools` vocabulary (`math.*`/`sci.*`), with zero agent/simulation/chat/HPC runtime, no empirical grounding beyond formal Lean proofs, a bare non-scalable Cytoscape viewer (raw `innerHTML` injection bug, no LaTeX math rendering, no search/clustering), and several concrete soundness/safety bugs (e.g., missing `GIT_*` env scrubbing in `leandeps.py`, `Closes:`+`Depends-On:` transitive leak, and `sci.*`-blind `svg_timeline.py`). **Recommendation:** Do **not** fork or adopt as a harness backbone; **borrow its MIT-licensed pure Python algorithms and JSON schema patterns** (`graph.py`, `reconcile.py`, `curriculum.py`, `leandeps.py`, `timeline.py`, `claimgraph.schema.json`) directly into our harness's knowledge-graph engine (effort `S`), while optionally composing its CLI (`audit`, `depcheck`) unmodified in Lean formalization CI.

---

## 2. Verified Architecture & Code Map

### Directory Layout
```text
hotherio/claimgraph/
├── LICENSE                          # MIT License (Copyright 2026 Alexandre Quemy / Hother)
├── pyproject.toml                   # Python >=3.13, typer>=0.12, unpinned git+ ckc-lint
├── schema/
│   └── claimgraph.schema.json       # Draft 2020-12 JSON Schema (layout-free, nodes/edges/timeline)
├── src/claimgraph/
│   ├── __init__.py                  # Public Python API (build_view, compute, affected, curriculum.*)
│   ├── model.py                     # Node, Edge, ClaimGraph, relation sets, vocab-driven status ladder
│   ├── build.py                     # Git log / fixture / claims.toml ingestion + per-commit reducer
│   ├── graph.py                     # Effective status, weakest_dep, in_question, coverage, blast radius
│   ├── blueprint.py                 # LaTeX content.tex & LeanArchitect JSON parser + axiom-report bridge
│   ├── reconcile.py                 # 3-way Union-Find (label/FQN/slug), 8-way discrepancy classifier, audit
│   ├── leandeps.py                  # Lean 4 env.header.moduleData extractor, helper collapse, drift check
│   ├── leangraph.py                 # Blueprint-less Lean declaration graph (SorryDB-style contamination)
│   ├── curriculum.py                # Kahn topo_order, detect_cycles, levels, bitset unlock_power, schedule
│   ├── timeline.py                  # Per-commit non-monotone replay frame generator
│   ├── emit.py                      # Lossless claimgraph.json serialization & from_dict()/load() round-trip
│   ├── export_html.py               # Self-contained offline Cytoscape HTML exporter (page/fragment/branded)
│   ├── svg_timeline.py              # Zero-dependency compact animated SVG timeline figure exporter
│   ├── cli.py                       # 11-command Typer CLI
│   └── viewer/                      # Synced copies of docs/assets/ (claimgraph.js/css, cytoscape.min.js)
├── docs/                            # Static GitHub Pages site + canonical viewer assets + example JSONs
├── examples/                        # 8 worked fixtures (four-color, fermat, kepler, weak-pfr, paper-igl, ...)
├── scripts/                         # sync-viewer.sh, gen_og.py, render-pipeline.sh
└── tests/                           # 13 offline pytest suites (~1,419 LOC, schema + asset-drift checks)
```

### Subsystem Citations
- **Core Data Model & Vocabulary:** `src/claimgraph/model.py:13-121` (derives `LADDER_RANK` from `ckc_lint.data.vocab()` at `model.py:33-43`; defines `Node`, `Edge`, `ClaimGraph` at `model.py:65-121`).
- **Storage / Ingestion (No DB; Plain-Text Git + TOML + JSON):** `src/claimgraph/build.py:270-320` (`read_git` via `git -C repo log --reverse --format=%B%x1e`, `read_git_dated`, `read_fixture`, `load_registry` via stdlib `tomllib`); serialized via `src/claimgraph/emit.py:15-112` against `schema/claimgraph.schema.json:1-173`.
- **Epistemic Staleness, Coverage & Blast-Radius Engine:** `src/claimgraph/graph.py:47-127` (`compute(graph, only=...)`, `compute_coverage()`, `affected()`, `status_report()`).
- **Curriculum & Impact-Scoped Re-Proof Scheduler:** `src/claimgraph/curriculum.py:22-203` (`_dag`, `detect_cycles`, `topo_order`, `levels`, bitset-DP `unlock_power`, `ready_frontier`, `schedule`, `reproof_set`, `reproof_order`, `induced_subgraph`).
- **TeX Blueprint & Lean 4 Kernel/Dependency Grounding:** `src/claimgraph/blueprint.py:25-227` (LaTeX/LeanArchitect JSON parsing + `axiom-report` subprocess); `src/claimgraph/leandeps.py:34-225` (Lean 4 metaprogram via `lake env lean`, `collapse_to_nodes`, `compare_edges`); `src/claimgraph/leangraph.py:22-68`; `src/claimgraph/reconcile.py:15-197`.
- **CLI Entrypoint:** `src/claimgraph/cli.py:18-469` (11 commands: `build`, `lean-graph`, `export`, `svg-timeline`, `status`, `affected`, `effective`, `blueprint`, `reconcile`, `audit`, `depcheck`).
- **UI / Visualization Stack:** `src/claimgraph/viewer/claimgraph.js:1-384` + `src/claimgraph/viewer/claimgraph.css:1-164` + vendored MIT `src/claimgraph/viewer/cytoscape.min.js` (365 KB); standalone bundlers in `src/claimgraph/export_html.py:16-119` and `src/claimgraph/svg_timeline.py:174-318`.
- **Agent Runtime / Remote Compute / Plugin Kernel:** None present (pure read-only local CLI/library).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | `N/A` | Single-purpose epistemic graph CLI/library; runs zero LLMs or agent runtimes. Any agent or human can author CKC trailers in Git commits (`src/claimgraph/build.py:277-309`). |
| **#2 Physics Sim Tracker** | `N/A` | Out of scope: no simulation execution, sweeps, tolerances, or observable plots. Tracks `sci.*` empirical claim statuses (`src/claimgraph/model.py:16`, `src/claimgraph/build.py:80-115`) as epistemic nodes only. |
| **#3 Subagents Tracker** | `N/A` | Out of scope: single-process stateless CLI with no subagent spawning, worktrees, or streaming logs. (`src/claimgraph/curriculum.py:123-191` offers pure DAG scheduling primitives usable by an external orchestrator.) |
| **#4 Side-Chat Tree** | `N/A` | Out of scope: no chat sessions, message storage, or LLM prompt builder. |
| **#5 Explorer & Multi-Media** | `N/A` | Out of scope: not a file explorer, code/LaTeX editor, or scientific data viewer (no HDF5/NPZ/plot/PDF viewers; even blueprint LaTeX math in `claimgraph.js:79` renders as raw plain text). |
| **#6 Logical Knowledge Graph** | `4` | Reference-grade decoupled logical DAG (`model.py:16-30`, `schema/claimgraph.schema.json:153-167`), transitive `effective_status`/`weakest_dep`/`in_question` + incremental `compute(only=...)` (`graph.py:47-82`), exact blast radius `affected()` (`graph.py:108-116`), 3-way Union-Find reconciliation & orthogonal validity/coverage/fidelity (`reconcile.py:38-197`), `O(V+E)` unlock-power/reproof curriculum (`curriculum.py:100-191`), layout-free plain-text truth, and non-monotone replay (`timeline.py:25-78`). Held back from `5` by read-only single-branch Git-log authoring (`build.py:279-301`), flat non-clustered Cytoscape `cose` layout (`claimgraph.js:253-255`), and concrete semantic/viewer bugs (`build.py:112-113,174,187-192`, `svg_timeline.py:99-115`). |
| **#7 File Org & Safe GC** | `N/A` | Out of scope: does not organize workspace trees, manage worktrees, or prune user files/artifacts (only writes explicit `-o` outputs and unlinks its own temp `.lean` probe in `leandeps.py:143`). |
| **#8 Physics-Specific (#8a–#8i)** | `3` | Strong coverage of 2 key pillars: (1) **TeX↔Lean formal bridge** — LaTeX/LeanArchitect blueprint parsing (`blueprint.py:75-119`), module-system-safe Lean 4 dependency extraction & drift detection (`leandeps.py:34-73,152-207`, `cli.py:390-465`), `#print axioms` kernel grounding (`blueprint.py:131-192`, `leangraph.py:22-68`), and statement-fidelity review gates (`reconcile.py:31-35,160-161`); (2) **Negative-result/refutation memory** via breaking relations + non-monotone replay (`timeline.py:25-78`). Zero support for numerical verification, SymPy/CAS, multi-observable regimes, Zotero/arXiv APIs, or HPC. |
| **A1 Frontend UI/UX & Workbench Polish** | `2` | Clean zero-dependency offline Cytoscape viewer (`export_html.py:80-119`) and compact SVG timeline (`svg_timeline.py:174-318`) with click-to-fade closures and replay transport (`claimgraph.js:267-343`). However, single static pane only: zero split-screen/docking, zero multi-window, zero file/line/commit path tracing, no search/filter/KaTeX rendering, unescaped `innerHTML` XSS bug (`claimgraph.js:76-99,141-146`), missing `axiom-without-fidelity`/fidelity UI (`claimgraph.js:34-42,73-89`), resize-listener leak (`claimgraph.js:261`), and unused `--title` in `svg_timeline.py:312`. |
| **A2 Remote Control (`C → A → B`)** | `0` | Absent: no persistent daemon, no remote UI server/WebSocket protocol, and no SSH/Slurm compute dispatch. (Stateless headless CLI + self-contained offline HTML export compose trivially inside an external remote harness.) |
| **A3 Forkability & Rebase Cost** | `4` | Very clean 13-module Python package (~2,835 LOC) cleanly isolating pure graph algorithms (`model.py`, `graph.py`, `reconcile.py`, `curriculum.py`, `timeline.py`) from CLI/Lean I/O, backed by 13 fast offline test files (`tests/`). Minor friction from unpinned Git dep `ckc-lint` (`pyproject.toml:21`), Python `>=3.13` floor (`pyproject.toml:10`), external `axiom-report` binary (`blueprint.py:143`), and duplicated `docs/assets` vs `src/claimgraph/viewer` assets (`scripts/sync-viewer.sh`). |
| **A4 Plugin / Extension Surface** | `3` | Clean importable Python API (`src/claimgraph/__init__.py:19-57`), lossless JSON round-trip (`emit.py:38-112`), extensible JSON Schema (`additionalProperties: true` on `meta`/`node`/`frame`/`fidelity` in `schema/claimgraph.schema.json:21,110,136`), offline report file hooks (`--from-fixture`, `--axioms`, `--lean-deps`), env-var binary overrides (`$CKC_AXIOM_REPORT`, `$CKC_LAKE`), and `<iframe srcdoc>` embed (`export_html.py:111-118`) + `window.cy` (`claimgraph.js:345`). No MCP server, no plugin registry, closed edge enum (`schema/claimgraph.schema.json:155-170`), and hard-coded `ckc-lint` vocab / viewer maps. |
| **A5 License & Packaging** | `4` | Clean permissive **MIT** license for both repo (`LICENSE:1-21`, `pyproject.toml:11`) and vendored `cytoscape.min.js` (zero watermark/commercial traps), active late-2026 commits (`f344616`, PR #41). Kept from `5` by solo-author bus factor, unpinned Git URL dependency (`pyproject.toml:21`, not on PyPI), unnecessary `>=3.13` Python requirement (`pyproject.toml:10`), and out-of-repo `axiom-report` binary. |
| **A6 Safety & Data-Loss Invariants** | `3` | Read-only on Git/user files; unlinks temp probe in `finally` (`leandeps.py:142-143`); explicitly scrubs `GIT_*` env vars in `blueprint.py:151-158` to prevent worktree hooks wiping `.lake/packages`; fail-closed Lean error detection (`leandeps.py:144-148`) and strict CI honesty/fidelity gates (`cli.py:331-382,464-465`); iterative Kahn layout avoids recursion overflow (`svg_timeline.py:58-70`). Penalized for concrete verified gaps: missing `GIT_*` scrub in `leandeps.py:133-139`, raw `innerHTML` XSS in `claimgraph.js:76-99,141-146`, `Closes:`+`Depends-On:` soundness leak (`build.py:187-192`), silent `Retracts:` non-breakage (`build.py:112-113`), unpinned `ckc-lint` Git dep (`pyproject.toml:21`), and no `subprocess.run(..., timeout=...)` bounds. |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model & Graph Schema (`#2, #6`)
- **Decoupled Logical DAG over Plain Text:** Despite ingesting Git commit trailers (`build.py:277-309`), the graph model (`model.py:65-121`) is completely decoupled from Git commit parent-child pointers. Nodes are arbitrary claims (`theorem`, `lemma`, `definition`, `conjecture`, `finding`, `declaration`, etc.) connected by 10 typed relations (`Depends-On`, `Assumes`, `Uses`, `Proves`, `Closes`, `Refutes`, `Disproves`, `Supersedes`, `Retracts`, `Invalidates` in `schema/claimgraph.schema.json:155-166`).
- **Layout Completely Separated from Semantic Truth:** Neither `claims.toml`, Git trailers, nor `claimgraph.json` (`emit.py:15-63`) stores `(x, y)` coordinates. Nodes are emitted sorted by `id` (`emit.py:53`) for clean Git diffs; layout is purely render-time (`cose` in `claimgraph.js:253-255` or iterative Kahn grid in `svg_timeline.py:42-96`).
- **Exact Transitive Staleness & Blast-Radius Mechanics:**
  - `graph.py:47-82`: `compute(graph, only=None)` computes each node's `effective_status` as the minimum `status_key` (`model.py:46-56`) over `{self} ∪ closure(Depends-On | Assumes)`, recording `weakest_dep`. Crucially, broken dependencies (`math.disproved`, `sci.not-replicated`, `sci.falsified` in `model.py:16`) are skipped in the ladder minimum (`graph.py:70-71`) and instead set `in_question = True` on non-broken dependents (`graph.py:78-81`), cleanly distinguishing *"rests on an assumption/conjecture"* from *"upstream claim was refuted."* The `only: set[str] | None` parameter supports impact-scoped incremental recomputation (`graph.py:50-59`).
  - `graph.py:108-116`: `affected(graph, target)` reverses `DEPENDENCY_RELATIONS` and runs iterative DFS `_closure` to return the exact sorted refutation blast radius.
  - `graph.py:85-105`: `compute_coverage()` evaluates `\uses` (`COVERAGE_RELATIONS = {"Uses"}`) orthogonally to validity so citing an unformalized prose definition sets `blueprint_complete = False` + `uses_gap` without falsely demoting a kernel-checked theorem.
- **Concrete Schema / Semantic Bugs Found in Source:**
  1. **`Closes:` + `Depends-On:` soundness leak (`build.py:187-192`, confirmed in `tests/test_markers_and_kernel.py:74-84`):** When a commit has `Status: math.machine-checked`, it strips earlier `Depends-On`/`Assumes` edges from `subjects | promote_targets` (`build.py:188-192`) and attaches new `Depends-On` edges only to `subjects[0]` (`build.py:174, 195-198`). Because `Closes` is not in `DEPENDENCY_RELATIONS`, a target closed by a Lean declaration that itself `Depends-On` an informal lemma ends up with `effective_status == "math.machine-checked"` even while its closing Lean proof is demoted to `math.proved-informal`!
  2. **Multi-subject edge drop (`build.py:174`):** Commits listing multiple subjects (`Lean: a, b`, as in `examples/igl/igl.commits:16`) attach all relation edges solely to `subjects[0]`; `subjects[1:]` receive no outgoing edges.
  3. **`Retracts:` does not trigger `in_question` (`build.py:112-113`):** `_broken_status()` returns `None` for `Retracts` when no broken `Status:` footer is given, leaving the retracted claim's status intact so dependents are never marked `in_question=True` (contradicting `model.py:29` and the UI banner at `claimgraph.js:98`).
  4. **Cross-namespace rank comparison (`model.py:33-57`):** `_ladder_ranks()` assigns `0..N` per namespace independently; if a `math.*` claim depends on a `sci.*` claim (or vice versa), `status_key()` compares raw array indices across unrelated vocabularies.
  5. **Dead commit back-links (`model.py:81, 107`, `build.py:132-212`):** `Node.commits` and `Edge.commit` are defined and copied in `reconcile.py:110`, but `_apply_commit()` never appends commit SHAs to them (only `timeline.py:67` records `hash`).
  6. **Single-branch linearization (`build.py:279-301`):** `read_git()` / `read_git_dated()` run `git log --reverse` on `HEAD` only; multi-branch hypotheses cannot be compared simultaneously.

### Probe 2 — Run Cards & Metric Coupling (`#2, #8a`)
- Not a simulation runner/tracker (`#2 = N/A`). Empirical claims enter only via `sci.*` status commits (`build.py:80-97`, `examples/igl/igl.commits:43-62`, `tests/test_breakage.py:31-80`), which notably allow an empirical experiment (`Status: sci.measured`) to `Refutes:` a mathematical conjecture and flip it to `math.disproved` without overwriting it with `sci.measured` (`build.py:100-115`).
- However, `svg_timeline.py:21-27, 99-115` hard-codes `_style_of()` exclusively to `math.*` strings (`_BROKEN = "math.disproved"`, `sound = {_MC, _AX, _PROVED}`), causing `sci.falsified`, `sci.not-replicated`, `sci.replicated`, and `sci.supported` to misrender as `"open"` and never trigger `"ref"` or `"blast"`.

### Probe 3 — Chat Tree & Prompt Builder (`#4`)
- Out of scope (`#4 = N/A`): zero conversational/session storage or LLM prompt construction.

### Probe 4 — Agent Protocol & Subagent Lifecycle (`#1, #3`)
- Out of scope (`#1, #3 = N/A`): zero agent wrappers, MCP/ACP servers, subagent lifecycle management, or worktree orchestration.
- **Borrowable scheduling kernel for Track C/E swarms (`curriculum.py:22-203`):** `topo_order()`, `detect_cycles()`, `levels()`, exact bitset-DP `unlock_power()` (`curriculum.py:100-120`, `O(V+E)` big-int ops verified equal to `len(affected(g, nid))`), `ready_frontier(graph, done)`, `schedule(graph, done_seed, tiebreak="unlock")`, and bottom-up `reproof_order(graph, changed)` (`curriculum.py:186-190`) are immediately usable as a pure Python task-dependency scheduler for parallel proof/verification agents.

### Probe 5 — Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **Two self-contained static HTML viewers:**
  1. **Interactive Cytoscape.js viewer (`src/claimgraph/viewer/claimgraph.js:1-384`, `export_html.py:16-119`):** Bundles CSS/JS + MIT `cytoscape.min.js` + inline `<script type="application/json" id="cg-data">` island into offline `page`, `<iframe srcdoc>` `fragment`, or `branded` HTML. Click a node to fade non-neighbors (`.faded { opacity: 0.12 }`, `claimgraph.js:243, 274-275`) and highlight its upstream dependency closure (`.hl`) and broken blast radius (`.blast`, `claimgraph.js:284-290`). Includes timeline playback (`Play`/`Prev`/`Next`/slider, `claimgraph.js:149-185, 307-343`) that recolors/hides nodes in place on a pre-computed full-graph layout so the viewport never jumps.
  2. **Compact SVG timeline (`src/claimgraph/svg_timeline.py:1-318`):** Zero-JS-dependency HTML figure with iterative Kahn topological grid layout (`_layered_layout`, lines 42-96), hero sink highlighting, frame downsampling (`max_steps=60`, lines 142-150), and clickable commit log.
- **Workbench & Correctness Gaps:**
  - Single-pane read-only viewer (canvas + 320px sidebar in `claimgraph.css:43`); no split panes, no multi-window, no file/Lean/LaTeX/commit path tracing, no search/filter, no KaTeX math rendering (`claimgraph.js:79` dumps raw `$...$` LaTeX), and flat `cose` force layout degrades into hairballs at scale.
  - **Missing fidelity UI (`claimgraph.js:34-42, 73-89, 203-205`):** `"axiom-without-fidelity"` is absent from `AGREEMENT`, and `node.fidelity` (`reviewed`/`paper`/`evidence`) is neither stored on Cytoscape nodes nor displayed in `renderDetail()`.
  - **Raw `innerHTML` XSS / HTML mangling (`claimgraph.js:76-99, 141-146`):** Directly interpolates `d.id`, `d.statement`, `d.kind`, `d.weakest_dep`, `d.uses_gap`, `f.subject`, and `f.focus` into `el.innerHTML` with zero escaping (unlike `svg_timeline.py:242, 265`, which safely uses `.textContent` and is explicitly tested in `tests/test_svg_timeline.py:110-113`). Even harmless math (`K>1`, `$x < y$`) or crafted commit text injects HTML.
  - **Window `resize` listener leak (`claimgraph.js:261`):** Every `load()` call registers a new `window.addEventListener("resize", refit)` closure referencing the old (subsequently `cy.destroy()`'d) Cytoscape instance.
  - **Unused `--title` in `svg_timeline.py:312`:** Replaces `"{TITLE}"`, which never appears anywhere in `_TEMPLATE` (`svg_timeline.py:174-291`).

### Probe 6 — Remote Control & HPC Execution (`#2, #8i, A2`)
- No daemon, RPC/WebSocket server, or Slurm/SSH compute bridge (`A2 = 0`).
- Runs cleanly headless in CLI/CI and exports zero-network single-file HTML/SVG artifacts (`export_html.py`, `svg_timeline.py`) that can be opened offline on any client machine (`file://` or embedded `iframe`). Note that `pyproject.toml:10` demands Python `>=3.13` and `pyproject.toml:21` pulls `ckc-lint` over live HTTPS Git, creating friction on air-gapped or older-Python HPC login nodes even though the code itself only uses Python 3.11+ stdlib (`tomllib`, `int.bit_count()`, `from __future__ import annotations`).

### Probe 7 — Workspace Hygiene, Hooks & Safe Deletion (`#7, A6`)
- **Non-destructive by design:** Strictly read-only on the target repository; writes only to user-specified `-o` paths and cleans up its temporary `.lean` probe file inside `finally: os.unlink(probe_path)` (`leandeps.py:129-143`).
- **Worktree Hook Safety Asymmetry (`blueprint.py:151-158` vs. `leandeps.py:133-139`):**
  - `blueprint.py:151-158` explicitly solves a real Git-worktree hook hazard by scrubbing `GIT_*` from `env` before running `axiom-report`, preventing `lake` from resolving the wrong repo and wiping `.lake/packages` (guarded by `tests/test_blueprint.py:54-75`).
  - **Verified bug:** `leandeps.py:133-139` runs `[lake, "env", "lean", probe_path]` **without** scrubbing `GIT_*` from `env`! Invoking `claimgraph depcheck` or `claimgraph lean-graph` from a Git hook in a worktree re-triggers the exact `.lake/packages` corruption bug.
- **Deterministic CI Gates & Subprocess Bounds:**
  - `cli.py:331-382` (`audit`, `--strict`, `--require-fidelity`) and `cli.py:464-465` (`depcheck --strict`) provide deterministic exit-code `1` gates; `leandeps.py:144-148` fails closed on Lean build/name errors.
  - None of the `subprocess.run()` calls (`build.py:279,296`, `blueprint.py:153`, `leandeps.py:133`) specify a `timeout`, so a wedged `lake env lean` elaboration hangs indefinitely.

### Probe 8 — License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **Licenses Verified:** Repo `LICENSE:1-21` is clean **MIT**; `pyproject.toml:11` declares MIT; vendored `src/claimgraph/viewer/cytoscape.min.js` header confirms **MIT** (`Copyright (c) 2016-2024, The Cytoscape Consortium`). No watermarks or copyleft/commercial dependencies.
- **External Coupling:** Hard runtime import of `ckc_lint` (`model.py:13`, `build.py:15-16`, `emit.py:6`) from unpinned `git+https://github.com/hotherio/ckc-tools.git` (`pyproject.toml:21`), plus optional external `axiom-report` CLI (`blueprint.py:143`). Removing `ckc_lint` when borrowing the graph engine requires replacing only ~30 lines (`vocab()["status"]` ladder definition and footer parser).
- **Effort Estimate:** **`S`** (2–4 days to extract, decouple from `ckc-lint`, patch the 4 verified bugs, and wire into our physics harness's claim/simulation/Lean store).

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### If Forking
- **Exact files to touch:**
  - `src/claimgraph/model.py` + `schema/claimgraph.schema.json`: decouple from `ckc_lint.data.vocab()`, generalize status lattices beyond `^(math|sci)\.` (e.g., `phys.converged`, `phys.cross-checked`, `phys.regime-bounded`, `phys.falsified`), add explicit cross-domain lattice rules, and widen `edge.relation` beyond the closed enum.
  - `src/claimgraph/build.py`: fix `Closes:`+`Depends-On:` transitive propagation (`build.py:187-192`), multi-subject edge attachment (`build.py:174`), `Retracts:` breakage (`build.py:112-113`), populate `Node.commits`/`Edge.commit`, and add non-Git-log ingestion (mutable YAML/JSON claim files + simulation run records).
  - `src/claimgraph/leandeps.py`: scrub `GIT_*` env vars and add subprocess timeouts (`leandeps.py:133-139`).
  - `src/claimgraph/viewer/claimgraph.js` + `src/claimgraph/svg_timeline.py`: escape HTML in `renderDetail`/`renderFrameDetail`, add `axiom-without-fidelity` + `fidelity` + KaTeX rendering, fix `resize` listener leak, support `sci.*`/physics statuses in `svg_timeline.py`, and render `{TITLE}`.
- **Rebase risk & effort:** Low-to-moderate rebase risk on pure graph modules (`graph.py`, `curriculum.py`, `reconcile.py`), **high divergence** once replacing Git-trailer ingestion and the static Cytoscape UI. Total effort `M` to fork as a standalone tool, vs. `S` to borrow modules—making borrowing clearly superior.

### If Extending / Composing Directly
- **Available seams today (zero fork):**
  - Import the Python library directly (`claimgraph.build_view`, `compute`, `affected`, `reconcile`, `curriculum.*`, `emit.load`) or wrap CLI commands as an MCP tool server (~50–100 LOC).
  - Run `claimgraph audit --strict --require-fidelity` and `claimgraph depcheck --strict` directly in Lean 4 formalization CI pipelines (providing offline `--axioms` / `--lean-deps` files or live `--project`).
  - Attach custom physics metadata (run IDs, regime ranges, artifact paths) onto `claimgraph.json` nodes via `additionalProperties: true` (`schema/claimgraph.schema.json:110`) and embed graphs into any web workbench via `claimgraph export --shape fragment` (`<iframe srcdoc>`).
- **Blocked without modifying core:** Custom physics status ladders/relations, interactive graph editing or agent-driven reorganization without Git commits, empirical/numerical grounding engines, and rich scientific UI panels (plots/LaTeX/file tracing).

### Best Modules / Patterns to Steal (Verdict: `BORROW MODULE / PATTERN`)
1. **`src/claimgraph/graph.py:47-116` (`compute`, `compute_coverage`, `affected`):** Drop-in 127-LOC engine for transitive `effective_status`, `weakest_dep`, orthogonal `in_question` staleness on broken dependencies, impact-scoped recompute (`only=...`), and exact refutation blast radius.
2. **`src/claimgraph/reconcile.py:15-197` (`_union_find`, `reconcile`, `classify`, `audit`):** 3-way Union-Find identity unification across heterogeneous IDs (LaTeX `\label` × Lean FQN × registry slug) plus the crisp 3-way separation of **Validity** (`kernel-refutes-claim`), **Statement Fidelity** (`axiom-without-fidelity`), and **Coverage** (`blueprint-incomplete`).
3. **`src/claimgraph/curriculum.py:50-191` (`detect_cycles`, `topo_order`, `levels`, `unlock_power`, `ready_frontier`, `schedule`, `reproof_order`):** Pure `O(V+E)` bitset-DP unlocking-power prioritization and bottom-up regression re-verification ordering for research/proof agent swarms.
4. **`src/claimgraph/leandeps.py:34-73, 152-207` (`_LEAN_TEMPLATE`, `collapse_to_nodes`, `compare_edges`):** Lean 4 module-system-safe (`env.header.moduleData`) metaprogram that extracts true elaborated proof dependencies, collapses intermediate helper lemmas onto high-level claim nodes, and flags `confirmed` / `missing` / `spurious` claim edges (just add `GIT_*` env scrubbing from `blueprint.py:158`!).
5. **`src/claimgraph/timeline.py:25-78` & `schema/claimgraph.schema.json:112-146`:** Non-monotone historical replay snapshots (`meta.timeline`) that preserve refutations, failed replications, and silent proof-rot regressions rather than letting a final green state erase negative research history.
