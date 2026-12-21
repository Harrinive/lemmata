# Workstream 08: Scientific Computing, Numerical Simulation Trackers & Remote HPC Tools — Phase 1 Discovery Catalog

**Date:** 2026-12-19  
**Scout:** `scout-sim-hpc`  
**Scope:** Comprehensive, live-verified discovery of open-source repositories across four domains addressing Features **#2 (Numerical Simulation Tracker)**, **#5 (Multimedia & Scientific Data Previews)**, **#6 (Logical Organization Beyond Git Ancestry)**, **#7 (Clean File Organization & Safe Outdated Artifact Pruning)**, and **#8 (Physics-Specific Research Infrastructure)**, grounded in [`alphaXiv/OpenResearch#1403`](https://github.com/alphaXiv/OpenResearch/issues/1403).  
**Verification Method:** Every single repository below (147 total) was verified live on 2026-12-19 via GitHub GraphQL/REST API (`stargazerCount`, `forkCount`, `pushedAt`, `licenseInfo`/LICENSE inspection, `primaryLanguage`, `isArchived`, `isFork`, and `README` inspection). Zero repos were cloned in Phase 1; zero stats were fabricated.

---

## 1. Executive Synthesis & Cross-Cutting Architectural Findings

In `alphaXiv/OpenResearch#1403`, three structural mismatches between ML experiment trackers and computational physics were diagnosed:
1. **Git ancestry ≠ scientific relationship:** Fixing a solver bug during Study A and launching unrelated Study B on top of that commit nests Study B under Study A in Git-branch experiment trees, obscuring logical relations (*convergence check of X*, *controlled comparison*, *new regime/geometry*, *cross-method check*).
2. **Scalar red/green grading vs. parent is actively misleading:** A targeted convergence check on only the stiffest/hardest parameter points shifts the mean error upward and flags a more accurate simulation in red. Physics run cards instead need **case/regime coverage**, **numerical health pass/warn gates** (truncation convergence, residuals, Hermiticity/unitarity/norm drift), and **compact physical readouts** (observable vs. control-parameter plots + regime summary).
3. **Remote SSH/Slurm artifacts vs. destructive pruning:** Long remote runs produce heavy numerical artifacts (HDF5/NPZ/Zarr/JSON, spectra, figures) that are destroyed if remote folders are pruned after $N$ runs without declarative selective sync-back and reference-aware retention.

Across **147 verified open-source repositories** (including **85+ low-star/niche/physics-group/2025–2026 repos** with `<100` stars and **5 notable forks**), **six concrete architectural patterns** emerge that no single tool combines yet—and that directly define the blueprint for our target physics research harness:

1. **Statepoint-Hashed Workspaces + Modular Non-Scalar Run Cards (`signac` + `signac-dashboard` + `row` + `bamboost` + `sillon` + `notata`):**  
   Physics-native trackers index runs by *physical parameter dictionaries* (statepoints / collections), never by Git branches or single scalar losses. Crucially, `glotzerlab/signac-flow` is now **archived** and officially superseded by **`glotzerlab/row`** (Rust, ★19), while two ultra-clean low-star 2026 Python gems—**`balerat/sillon`** (★1, *"Git for simulations"*) and **`smec-ethz/bamboost`** (★7, ETH Zürich)—converge on the exact storage architecture our harness needs: **SQLite for fast parameter/metadata/tag queries + automatic HDF5/Zarr offloading for heavy multi-dimensional arrays**, with figures and code snapshots bound to runs.
2. **Dual-Layer Provenance & Error-Recovery Envelopes (`aiida-core` + `aiida-workgraph` + `jobflow` + `custodian` + `calkit`):**  
   `AiiDA` and `aiida-workgraph` separate immutable execution provenance (calcjobs + data nodes + SSH/Slurm staging/retrieval) from higher-level grouping and visual inspection (`aiida-explorer`). `materialsproject/custodian` (★193) introduces JIT error-handlers that catch numerical convergence failures and auto-adjust solver tolerances/cutoffs. `calkit/calkit` (★62) closes the publication loop by tracking exact provenance from simulation scripts and DVC datasets into LaTeX/Overleaf/Quarto figures—enabling **reference-aware pruning** (#7) because you know which HDF5 runs actually feed a manuscript figure.
3. **Agent-Queryable Local Trackers & Embeddable Scientific Data Viewers (`trackio` + `h5web` + `rerun` + `marimo`):**  
   Standard ML trackers (`mlflow`, `clearml`, `aim`, `SwanLab`) still center on epoch-indexed scalar training curves, though **`gradio-app/trackio`** (★1,833, Hugging Face) introduces a crucial design shift: local-first **SQLite → Parquet** storage built specifically so **AI agents can query experiments via CLI/SQL** without a server. For Feature #5/#2 multimedia previews, **`silx-kit/h5web`** (★269, React + WebGL + `h5wasm` in-browser HDF5/NeXus/Zarr viewer) and **`rerun-io/rerun`** (★12,025, Rust multimodal/time-series/tensor viewer) eliminate the need to build array inspectors from scratch; **`marimo-team/marimo`** (★24,012) + **`marimo-team/marimo-pair`** (★442) turn reactive pure-`.py` notebooks into live human+agent co-analysis workspaces.
4. **Durable Execution Layers Separating Agent Reasoning from Slurm/SSH Lifecycles (`Awaitless` + `WenzhuoXu/slurm-mcp` + `Charlie-Z-work/slurm-mcp-server` + `srunx` + `clusterpilot`):**  
   A breakthrough 2026 pattern in Category 4 is decoupling the ephemeral coding-agent session from multi-hour/multi-day Slurm runs. **`xpluspro/Awaitless`** (★2) embodies this cleanly (*"Agents submit work. Awaitless owns execution"*—durable local/SSH/Slurm tasks with bounded logs and artifact recovery). **`Charlie-Z-work/slurm-mcp-server`** (★6) solves the gnarliest real-world HPC edge cases: MFA/fail2ban-safe SSH ControlMaster backoff, TTY-aware tracking, **orphan watch adoption across session restarts**, and SSH escape-trap command guards. **`WenzhuoXu/slurm-mcp`** (★5) auto-discovers partitions/QOS/quotas and unifies Slurm clusters + bare GPU boxes under one pull-back ledger. **`ju-pixel/clusterpilot`** (★4, built by a computational physics PhD student) and **`ultimatile/crewster`** (★2) nail the local-edit → `rsync` → `sbatch` → non-blocking poll → selective artifact pull-back inner loop.
5. **Agent-Native Verification Contracts & Hardened HPC Guardrails (`SimFlow` + `iowarp/clio-kit` + `CSCfi/slurm-mcp` + `aobench` + `novafabric`):**  
   The single biggest sleeper gem of this entire discovery pass is **`wengao65-svg/SimFlow`** (★3, MIT): a multi-harness layer (`.claude-plugin`, `.codex-plugin`, `.opencode`) specifically for computational physics/materials science with formal JSON schemas for `result_contract.schema.json`, `verification.json`, `hpc-job.schema.json`, `experiment_notebook.schema.json`, and safety gates! Meanwhile, **`iowarp/clio-kit`** (★35, NSF/Illinois Tech/HDF Group) ships **39 scientific MCP servers** including `hdf5`, `slurm`, `lmod`, `spack`, `darshan`, `paraview`, `plot`, and `arxiv`; **`CSCfi/slurm-mcp`** (★1, Go) demonstrates Unix-socket + TTL-cached Slurm proxying so runaway agents cannot DDoS login nodes; and **`MSKazemi/aobench`** (★10) + **`MSKazemi/novafabric`** (★10) introduce HPC policy-violation benchmarks and portable replayable Run Capsules.
6. **Superconducting-Qubit & Lab-Native Sweep Precedents (`scqubits` + `qfit` + `QCoDeS` + `plottr` + `labcore` + `lab-dragon`):**  
   In Harry's exact superconducting-circuit domain, `toolsforexperiments/labcore` (★5, Pfaff Lab) demonstrates algebraic sweep composition (`+` sequential, `*` zip, `@` nested) straight into structured `DDH5` HDF5 records paired with `plottr` (★56) live-slicing viewers and `lab-dragon` (★1, Flask+Next.js ELN wired to data). Note that `quantify-os/quantify-core` (★10) is officially **EOL/archived** on GitHub (merged into GitLab `quantify-os/quantify`), while `scqubits/scqubits` (★288) and `scqubits/qfit` (★34) remain the active simulation/fitting backbone.

---

### Standout Low-Star / Niche / Physics-Native Gems (`<50` Stars)

| Gem Repo | Stars | Why It Punch-Above-Its-Weight |
|---|---:|---|
| [`wengao65-svg/SimFlow`](https://github.com/wengao65-svg/SimFlow) | 3 | Multi-harness (Claude Code/Codex/OpenCode) scientific provenance + `result_contract` & `verification` JSON schemas + HPC safety gates |
| [`iowarp/clio-kit`](https://github.com/iowarp/clio-kit) | 35 | 39 scientific MCP servers (`hdf5`, `slurm`, `lmod`, `spack`, `darshan`, `paraview`, `plot`, `arxiv`) backed by NSF + HDF Group |
| [`balerat/sillon`](https://github.com/balerat/sillon) | 1 | *"Git for simulations"* explicitly rejecting ML training loops: SQLite metadata + automatic HDF5 array offloading + figure-to-run provenance |
| [`smec-ethz/bamboost`](https://github.com/smec-ethz/bamboost) | 7 | ETH Zürich HDF5 simulation database: Collections/Simulations (`data.h5` + SQLite index + Pandas API + TUI + HPC) |
| [`glotzerlab/row`](https://github.com/glotzerlab/row) | 19 | Official Rust successor to archived `signac-flow`; fast declarative HPC/Slurm action engine over statepoint workspaces |
| [`glotzerlab/signac-dashboard`](https://github.com/glotzerlab/signac-dashboard) | 16 | Modular web run-card UI for statepoint spaces: displays arbitrary plots, images, JSON, and custom physics health modules |
| [`xpluspro/Awaitless`](https://github.com/xpluspro/Awaitless) | 2 | Durable MCP execution layer across local, SSH, and Slurm surviving client disconnects with bounded logs & artifact recovery |
| [`WenzhuoXu/slurm-mcp`](https://github.com/WenzhuoXu/slurm-mcp) | 5 | Auto-discovers Slurm partitions/QOS/quotas over SSH, unifies bare GPU workstations, balances jobs, pulls results back |
| [`Charlie-Z-work/slurm-mcp-server`](https://github.com/Charlie-Z-work/slurm-mcp-server) | 6 | Zero-dependency single-file MCP with orphan watch adoption, TTY-aware tracking, MFA/fail2ban-safe SSH backoff & command guard |
| [`ksterx/srunx`](https://github.com/ksterx/srunx) | 23 | Unified local/SSH Slurm CLI + FastAPI/TS web dashboard + YAML DAGs + MCP server + Apptainer/Pyxis container support |
| [`ju-pixel/clusterpilot`](https://github.com/ju-pixel/clusterpilot) | 4 | Computational physics PhD tool: AI Slurm generation + SSH ControlMaster `rsync` + non-blocking poll daemon + result sync |
| [`alonfnt/notata`](https://github.com/alonfnt/notata) | 35 | Minimal, grep-friendly structured filesystem `Logbook` built explicitly against W&B/MLflow for numerical solvers & sweeps |
| [`Dafidofff/cluster-job-monitor`](https://github.com/Dafidofff/cluster-job-monitor) | 2 | Read-only multi-cluster Slurm TUI + agent-facing MCP capacity overview (free CPUs/GPUs, queue depth) |
| [`CSCfi/slurm-mcp`](https://github.com/CSCfi/slurm-mcp) | 1 | Go MCP bridging containerized agents to host Slurm over Unix domain socket with TTL caching to protect login nodes |
| [`Yuanpeng-Li/runfleet`](https://github.com/Yuanpeng-Li/runfleet) | 7 | Multi-cluster SSH TUI unifying Slurm queues, bare workstations, logs & failure causes with zero remote install |
| [`toolsforexperiments/labcore`](https://github.com/toolsforexperiments/labcore) | 5 | Pfaff Lab quantum-physics sweep algebra (`+`, `*`, `@`) writing structured `DDH5` HDF5 datasets |
| [`MSKazemi/novafabric`](https://github.com/MSKazemi/novafabric) | 10 | Portable secret-scanned Run Capsules for agent replay, diff, lineage, provenance, and in-toto audit |
| [`etienneschalk/scientific-data-viewer`](https://github.com/etienneschalk/scientific-data-viewer) | 27 | VS Code / OpenVSX `xarray`-backed viewer for HDF5, Zarr, NetCDF with 1-click faceted plotting |

---

### Phase 2 Deep-Clone Audit Shortlist (`Must` Tier — 19 Repositories)

*(Overall priority breakdown across all 147 verified repositories: **19 `Must`**, **47 `Strong`**, **63 `Reference-Only`**, **18 `Skip`**.)*

| Subsystem | `Must`-Audit Repositories | What Phase 2 Must Extract from Source Code |
|---|---|---|
| **Physics Statepoints, Cards & Local Sim Stores (#2, #7)** | `glotzerlab/signac`, `glotzerlab/signac-dashboard`, `glotzerlab/row`, `balerat/sillon`, `smec-ethz/bamboost`, `calkit/calkit` | Statepoint hashing & schema migration; modular card UI architecture (plots + health checks vs. scalar grading); SQLite+HDF5 hybrid store; paper-to-run reference graph for safe GC |
| **Scientific Provenance DAG (#2, #6, #8)** | `aiidateam/aiida-workgraph` | Python-function-to-provenance-node bridge, remote Slurm checkpointing, and interactive WorkGraph debugger (complemented by `Strong` audits of `aiida-core`, `jobflow-remote`, `custodian`) |
| **Agent-Friendly Tracker & Scientific Viewers (#2, #5)** | `gradio-app/trackio`, `silx-kit/h5web`, `rerun-io/rerun`, `marimo-team/marimo`, `marimo-team/marimo-pair` | SQLite→Parquet agent CLI/SQL query layer; embeddable React/WebGL `h5wasm`/`h5grove` components; multimodal/time-series RRD schema; reactive `.py` DAG & live agent-pair MCP protocol |
| **HPC Sync & Agent-HPC Bridges (#2, #7, #8)** | `wengao65-svg/SimFlow`, `iowarp/clio-kit`, `xpluspro/Awaitless`, `WenzhuoXu/slurm-mcp`, `Charlie-Z-work/slurm-mcp-server`, `ksterx/srunx`, `ju-pixel/clusterpilot` | Verification/result-contract JSON schemas; HDF5 & Slurm MCP tool definitions; durable async task state machine; ControlMaster/MFA/orphan-watch hardening; unified SSH/rsync/Slurm loop |

---

## 2. Master Summary Comparison Table (147 Verified Repositories)

> **Category Codes:** `SP` = Scientific Provenance · `SD` = Sweep Dashboard · `MV` = Multimodal/Data Viewer · `HU` = HPC/Slurm UI · `MB` = AI/MCP-HPC Bridge  
> **Priority Codes:** `Must` · `Strong` · `Reference-Only` · `Skip`

### Category 1: Scientific Workflow, Provenance & Parameter-Sweep Managers (52 Repos)

| # | Repo | Stars | Forks | Last Push | License | Cat | Tech Stack (Summary) | Features | Low-Star / Fork | Priority |
|---:|---|---:|---:|---|---|---|---|---|---|---|
| 1 | [`glotzerlab/signac`](https://github.com/glotzerlab/signac) | 148 | 38 | 2026-12-17 | BSD-3-Clause | SP | Python; JSON statepoint + FS/HDF5 | #2, #6, #7 | Physics-native | **Must** |
| 2 | [`glotzerlab/signac-dashboard`](https://github.com/glotzerlab/signac-dashboard) | 16 | 6 | 2026-12-06 | BSD-3-Clause | SD | Python/Flask/JS; modular job cards | #2, #5 | Low-star gem | **Must** |
| 3 | [`glotzerlab/row`](https://github.com/glotzerlab/row) | 19 | 1 | 2026-12-17 | BSD-3-Clause | SP | Rust/Python; TOML workflows + Slurm | #2, #7, #8 | Low-star gem (`signac-flow` successor) | **Must** |
| 4 | [`balerat/sillon`](https://github.com/balerat/sillon) | 1 | 0 | 2026-12-05 | Apache-2.0 | SP | Python; SQLite + auto HDF5 + CLI | #2, #6, #7 | Ultra-low-star physics gem | **Must** |
| 5 | [`smec-ethz/bamboost`](https://github.com/smec-ethz/bamboost) | 7 | 0 | 2026-07-28 | MIT | SP | Python; SQLite index + HDF5 + TUI | #2, #5, #7 | Low-star ETH physics gem | **Must** |
| 6 | [`calkit/calkit`](https://github.com/calkit/calkit) | 62 | 24 | 2026-12-19 | MIT | SP | Python/TS; Git+DVC+LaTeX/Quarto | #2, #6, #7, #8 | Low-star science gem | **Must** |
| 7 | [`aiidateam/aiida-workgraph`](https://github.com/aiidateam/aiida-workgraph) | 34 | 17 | 2026-08-28 | MIT | SP | Python; AiiDA DAG + Web GUI | #2, #6, #8 | Low-star physics gem | **Must** |
| 8 | [`aiidateam/aiida-core`](https://github.com/aiidateam/aiida-core) | 627 | 294 | 2026-12-17 | MIT | SP | Python; PostgreSQL/SQLite + SSH/Slurm | #2, #6, #7, #8 | Physics-native | **Strong** |
| 9 | [`aiidateam/aiida-explorer`](https://github.com/aiidateam/aiida-explorer) | 10 | 5 | 2026-10-07 | None listed | MV | JS/React; AiiDA REST provenance UI | #5, #6 | Low-star gem | **Strong** |
| 10 | [`aiidateam/aiida-agents`](https://github.com/aiidateam/aiida-agents) | 8 | 7 | 2026-08-21 | MIT | MB | Python; NL agents + MCP on AiiDA | #2, #6, #8 | Low-star gem (GSoC 2026) | **Strong** |
| 11 | [`aiidalab/aiidalab`](https://github.com/aiidalab/aiidalab) | 17 | 18 | 2026-12-04 | MIT | SD | Python/Jupyter/Voila app manager | #2, #5 | Low-star physics | Reference-Only |
| 12 | [`materialsproject/jobflow`](https://github.com/materialsproject/jobflow) | 131 | 41 | 2026-12-14 | BSD-3-Clause-LBNL | SP | Python; Maggma/Mongo/JSON dynamic DAG | #2, #6, #8 | Physics-native | **Strong** |
| 13 | [`Matgenix/jobflow-remote`](https://github.com/Matgenix/jobflow-remote) | 45 | 25 | 2026-12-17 | BSD-3-Clause | SP | Python; MongoDB + SSH/Slurm daemon | #2, #7, #8 | Low-star physics gem | **Strong** |
| 14 | [`materialsproject/custodian`](https://github.com/materialsproject/custodian) | 193 | 122 | 2026-12-08 | MIT | SP | Python; JIT error-recovery handlers | #2, #8 | Physics-native | **Strong** |
| 15 | [`materialsproject/fireworks`](https://github.com/materialsproject/fireworks) | 427 | 196 | 2026-08-28 | BSD-3-Clause-LBNL | SP | Python/JS; MongoDB + Flask web UI | #2, #8 | Physics-native | Reference-Only |
| 16 | [`open-research/sumatra`](https://github.com/open-research/sumatra) | 134 | 51 | 2025-08-01 | BSD-2-Clause* | SP | Python/Django; SQLite/PG + `smtweb` | #2, #6, #7 | Physics-native | **Strong** |
| 17 | [`apdavison/sumatra`](https://github.com/apdavison/sumatra) | 4 | 0 | 2026-10-22 | BSD-2-Clause* | SP | Python/Django (author active fork) | #2, #6 | Active fork (`open-research/sumatra`) | Reference-Only |
| 18 | [`alonfnt/notata`](https://github.com/alonfnt/notata) | 35 | 1 | 2026-08-26 | MIT | SP | Python; grep-friendly FS `Logbook` | #2, #7 | Low-star physics gem | **Strong** |
| 19 | [`elcorto/psweep`](https://github.com/elcorto/psweep) | 17 | 3 | 2026-08-31 | BSD-3-Clause | SP | Python; Pandas/SQLite + Dask/HPC | #2, #7 | Low-star physics gem | **Strong** |
| 20 | [`SmokinCaterpillar/pypet`](https://github.com/SmokinCaterpillar/pypet) | 91 | 22 | 2026-03-13 | BSD-3-Clause | SP | Python; PyTables/HDF5 trajectory tree | #2, #7 | Low-star physics | **Strong** |
| 21 | [`python-adaptive/adaptive`](https://github.com/python-adaptive/adaptive) | 1,232 | 68 | 2026-12-14 | BSD-3-Clause | SD | Python/HoloViews; adaptive sampling | #2, #8 | Physics-native (Delft) | **Strong** |
| 22 | [`pyiron/pyiron_workflow`](https://github.com/pyiron/pyiron_workflow) | 23 | 4 | 2026-12-14 | BSD-3-Clause | SP | Python; node-graph workflow engine | #2, #6, #8 | Low-star physics gem | **Strong** |
| 23 | [`pyiron/executorlib`](https://github.com/pyiron/executorlib) | 80 | 12 | 2026-12-15 | BSD-3-Clause | HU | Python; `concurrent.futures` + Slurm/Flux | #2, #8 | Low-star HPC gem | **Strong** |
| 24 | [`pyiron/semantikon`](https://github.com/pyiron/semantikon) | 13 | 0 | 2026-12-14 | BSD-3-Clause | SP | Python/CWL; semantic unit/physics typing | #6, #8 | Low-star gem | **Strong** |
| 25 | [`pyiron/pysqa`](https://github.com/pyiron/pysqa) | 36 | 10 | 2026-12-17 | BSD-3-Clause | HU | Python/Jinja; multi-scheduler adapter | #2, #8 | Low-star HPC gem | Reference-Only |
| 26 | [`pyiron/pyiron`](https://github.com/pyiron/pyiron) | 472 | 56 | 2025-10-13 | BSD-3-Clause | SP | Python/Jupyter; SQLite + HDF5 jobs | #2, #5, #7 | Physics-native | Reference-Only |
| 27 | [`datalad/datalad`](https://github.com/datalad/datalad) | 686 | 133 | 2026-12-12 | MIT | SP | Python; Git + `git-annex` + `datalad run` | #2, #6, #7 | Science-native | **Strong** |
| 28 | [`knuedd/datalad-slurm`](https://github.com/knuedd/datalad-slurm) | 2 | 3 | 2026-09-29 | MIT | SP | Python/Jinja; DataLad Slurm provenance | #2, #7, #8 | Ultra-low-star HPC gem | Reference-Only |
| 29 | [`treeverse/dvc`](https://github.com/treeverse/dvc) | 16,058 | 1,364 | 2026-12-18 | Apache-2.0 | SP | Python; Git + content-addressed cache | #2, #7 | Mainstream | **Strong** |
| 30 | [`SwissDataScienceCenter/renku`](https://github.com/SwissDataScienceCenter/renku) | 280 | 36 | 2026-12-18 | Apache-2.0 | SP | TS/Python/Rust; KG + cloud sessions | #5, #6, #7 | Science platform | Reference-Only |
| 31 | [`Parsl/parsl`](https://github.com/Parsl/parsl) | 629 | 215 | 2026-12-18 | Apache-2.0 | SP | Python; dataflow futures + Slurm/HPC | #2, #8 | HPC-native | Reference-Only |
| 32 | [`snakemake/snakemake`](https://github.com/snakemake/snakemake) | 2,919 | 691 | 2026-12-18 | MIT | SP | Python; rule-based file DAG + Slurm | #2, #7, #8 | Science-native | Reference-Only |
| 33 | [`nipype/pydra`](https://github.com/nipype/pydra) | 144 | 63 | 2026-12-16 | Apache-2.0 | SP | Python; typed map/join DAG + cache | #2, #7 | Science-native | Reference-Only |
| 34 | [`argonne-lcf/balsam`](https://github.com/argonne-lcf/balsam) | 87 | 23 | 2026-12-15 | None listed | SP | Python/Jinja; HPC pilot-job service | #2, #8 | National-lab HPC | Reference-Only |
| 35 | [`toolsforexperiments/plottr`](https://github.com/toolsforexperiments/plottr) | 56 | 63 | 2026-12-14 | MIT | SD | Python/Qt/pyqtgraph; live sweep flows | #2, #5 | Low-star quantum gem | **Strong** |
| 36 | [`toolsforexperiments/labcore`](https://github.com/toolsforexperiments/labcore) | 5 | 24 | 2026-12-16 | MIT | SP | Python; sweep algebra + `DDH5` HDF5 | #2, #7, #8 | Low-star quantum gem (Pfaff Lab) | **Strong** |
| 37 | [`toolsforexperiments/lab-dragon`](https://github.com/toolsforexperiments/lab-dragon) | 1 | 2 | 2025-05-12 | MIT | SD | Python/Flask + Next.js ELN + data | #2, #5, #6 | Ultra-low-star quantum gem | Reference-Only |
| 38 | [`microsoft/Qcodes`](https://github.com/microsoft/Qcodes) | 477 | 372 | 2026-12-18 | MIT | SP | Python; SQLite datasets + snapshots | #2, #8 | Quantum-native | Reference-Only |
| 39 | [`scqubits/scqubits`](https://github.com/scqubits/scqubits) | 288 | 115 | 2026-12-17 | BSD-3-Clause | SD | Python; `ParameterSweep` + HDF5 I/O | #2, #8 | Superconducting-qubit native | Reference-Only |
| 40 | [`scqubits/qfit`](https://github.com/scqubits/qfit) | 34 | 4 | 2026-08-23 | BSD-3-Clause | SD | Python/Qt; interactive spectrum fitting | #2, #5, #8 | Low-star quantum tool | Reference-Only |
| 41 | [`qkitgroup/qkit`](https://github.com/qkitgroup/qkit) | 62 | 52 | 2026-11-26 | GPL-2.0 | SD | Python/Qt/HDF5; 1D–3D sweep viewer | #2, #5 | Low-star quantum lab | Reference-Only |
| 42 | [`DiCarloLab-Delft/PycQED_py3`](https://github.com/DiCarloLab-Delft/PycQED_py3) | 76 | 46 | 2025-07-31 | MIT | SP | Python; QCoDeS cQED sweep/analysis | #2, #8 | Low-star quantum lab | Reference-Only |
| 43 | [`jic-dtool/dtool`](https://github.com/jic-dtool/dtool) | 16 | 1 | 2026-11-25 | MIT | SP | Python; immutable FAIR dataset bundles | #7 | Low-star science | Reference-Only |
| 44 | [`simvue-io/python-api`](https://github.com/simvue-io/python-api) | 4 | 1 | 2026-12-09 | Apache-2.0 | SD | Python client for Simvue sim alerts | #2, #8 | Low-star sim monitor (OSS client only) | Reference-Only |
| 45 | [`spencerkclark/xpartition`](https://github.com/spencerkclark/xpartition) | 31 | 3 | 2026-07-31 | MIT | SP | Python/xarray/Dask; Slurm Zarr writer | #2, #7 | Low-star HPC Zarr gem | Reference-Only |
| 46 | [`quadbio/slurm_sweep`](https://github.com/quadbio/slurm_sweep) | 6 | 2 | 2026-12-14 | MIT | SD | Python; W&B + Slurm array bridge | #2 | Low-star ML-on-Slurm | Skip |
| 47 | [`dcfidalgo/slurm_sweeps`](https://github.com/dcfidalgo/slurm_sweeps) | 3 | 1 | 2024-12-09 | MIT | SD | Python; ASHA HPO on Slurm | #2 | Low-star ML HPO | Skip |
| 48 | [`IDSIA/sacred`](https://github.com/IDSIA/sacred) | 4,383 | 396 | 2025-10-22 | MIT | SP | Python; MongoDB/FileStorage observers | #2 | Legacy ML/science | Skip |
| 49 | [`vivekratnavel/omniboard`](https://github.com/vivekratnavel/omniboard) | 550 | 42 | 2023-02-01 | MIT | SD | JS/React/Express; Sacred Mongo UI | #2 | Stale (2023) | Skip |
| 50 | [`guildai/guildai`](https://github.com/guildai/guildai) | 914 | 94 | 2025-04-29 | Apache-2.0 | SD | Python/Vue; script-wrapping ML tracker | #2, #7 | ML-oriented, slowing | Skip |
| 51 | [`glotzerlab/signac-flow`](https://github.com/glotzerlab/signac-flow) | 49 | 38 | 2026-07-09 | BSD-3-Clause | SP | Python/Jinja (ARCHIVED → use `row`) | #2, #8 | Archived | Skip |
| 52 | [`quantify-os/quantify-core`](https://github.com/quantify-os/quantify-core) | 10 | 5 | 2025-08-18 | BSD-3-Clause | SD | Python (EOL GitHub mirror → GitLab) | #2, #5 | EOL mirror | Skip |

### Category 2: Open-Source Experiment Tracking UIs & Multimodal / Scientific Data Viewers (20 Repos)

| # | Repo | Stars | Forks | Last Push | License | Cat | Tech Stack (Summary) | Features | Low-Star / Fork | Priority |
|---:|---|---:|---:|---|---|---|---|---|---|---|
| 53 | [`gradio-app/trackio`](https://github.com/gradio-app/trackio) | 1,833 | 177 | 2026-12-10 | MIT | SD | Python/Svelte; SQLite→Parquet + CLI | #2, #5, #8 | Agent-first HF tracker | **Must** |
| 54 | [`silx-kit/h5web`](https://github.com/silx-kit/h5web) | 269 | 35 | 2026-12-17 | MIT | MV | TS/React/WebGL (`react-three-fiber`) + `h5wasm` | #2, #5 | Physics-native (ESRF) | **Must** |
| 55 | [`marimo-team/marimo`](https://github.com/marimo-team/marimo) | 24,012 | 1,480 | 2026-12-18 | Apache-2.0 | MV | Python/TS; reactive pure-`.py` DAG + SQL | #2, #5, #6, #7 | Mainstream AI-native | **Must** |
| 56 | [`rerun-io/rerun`](https://github.com/rerun-io/rerun) | 12,025 | 946 | 2026-12-18 | Apache-2.0 | MV | Rust/Python/C++/TS; RRD DB + WebGL | #2, #5 | Mainstream multimodal | **Must** |
| 57 | [`etienneschalk/scientific-data-viewer`](https://github.com/etienneschalk/scientific-data-viewer) | 27 | 0 | 2026-12-18 | MIT | MV | Python (`xarray`)/TS; VS Code HDF5/Zarr | #2, #5 | Low-star VS Code gem | **Strong** |
| 58 | [`silx-kit/vscode-h5web`](https://github.com/silx-kit/vscode-h5web) | 54 | 7 | 2026-12-17 | MIT | MV | TS/WASM; VS Code custom HDF5 editor | #5 | Low-star physics ext | **Strong** |
| 59 | [`aimhubio/aim`](https://github.com/aimhubio/aim) | 6,308 | 417 | 2026-11-07 | Apache-2.0 | SD | Python/Cython/JS; RocksDB + AimQL | #2 | Mainstream ML | **Strong** |
| 60 | [`SwanHubX/SwanLab`](https://github.com/SwanHubX/SwanLab) | 4,469 | 243 | 2026-12-18 | Apache-2.0 | SD | Python/Go; self-hosted UI + ECharts | #2, #5 | Mainstream ML | **Strong** |
| 61 | [`silx-kit/myhdf5`](https://github.com/silx-kit/myhdf5) | 34 | 12 | 2026-12-17 | MIT | MV | TS/React/h5wasm; zero-install web HDF5 | #5 | Low-star physics app | Reference-Only |
| 62 | [`silx-kit/jupyterlab-h5web`](https://github.com/silx-kit/jupyterlab-h5web) | 91 | 11 | 2026-10-21 | MIT | MV | TS/Python; JupyterLab HDF5/NeXus ext | #5 | Low-star physics ext | Reference-Only |
| 63 | [`source-cooperative/zarr-viewer`](https://github.com/source-cooperative/zarr-viewer) | 23 | 4 | 2026-12-07 | Apache-2.0 | MV | TS/deck.gl/zarrita; profile-based Zarr | #5 | Low-star web viewer | Reference-Only |
| 64 | [`hms-dbmi/vizarr`](https://github.com/hms-dbmi/vizarr) | 201 | 45 | 2026-06-22 | MIT | MV | TS/Python/Viv; GPU multiscale Zarr | #5 | Science web viewer | Reference-Only |
| 65 | [`LiukDiihMieu/npyquick`](https://github.com/LiukDiihMieu/npyquick) | 3 | 0 | 2026-12-16 | GPL-3.0 | MV | Python/PySide6/Matplotlib; `.npy`/`.npz` | #5 | Ultra-low-star gem | Reference-Only |
| 66 | [`loenard97/hdf5-viewer`](https://github.com/loenard97/hdf5-viewer) | 74 | 11 | 2025-11-07 | GPL-3.0 | MV | Python/PyQt6; drag-drop HDF5 desktop | #5 | Low-star desktop app | Reference-Only |
| 67 | [`quarto-dev/quarto-cli`](https://github.com/quarto-dev/quarto-cli) | 6,284 | 502 | 2026-12-18 | MIT | MV | JS/TS/Lua/Pandoc; executable publishing | #5, #6, #8 | Mainstream publishing | Reference-Only |
| 68 | [`holoviz/panel`](https://github.com/holoviz/panel) | 5,847 | 701 | 2026-12-19 | BSD-3-Clause | MV | Python/TS/Bokeh; reactive sci data apps | #2, #5 | Mainstream sci-viz | Reference-Only |
| 69 | [`napari/napari`](https://github.com/napari/napari) | 2,835 | 592 | 2026-12-17 | BSD-3-Clause | MV | Python/Qt/VisPy; nD array/image viewer | #5 | Science nD viewer | Reference-Only |
| 70 | [`mlflow/mlflow`](https://github.com/mlflow/mlflow) | 29,296 | 6,759 | 2026-12-19 | Apache-2.0 | SD | Python/TS/Java; SQL + artifact store | #2 | Mainstream MLOps/LLMOps | Skip |
| 71 | [`clearml/clearml`](https://github.com/clearml/clearml) | 6,982 | 824 | 2026-12-15 | Apache-2.0 | SD | Python; Mongo/Elastic/Redis MLOps suite | #2, #7 | Heavy MLOps | Skip |
| 72 | [`lmco/aim`](https://github.com/lmco/aim) | 5 | 3 | 2024-12-13 | Apache-2.0 | SD | Python/JS (Lockheed fork of `aim`) | #2 | Fork (stale vs upstream) | Skip |

### Category 3: HPC / Slurm / SSH Job Trackers & Remote Artifact Sync Tools (33 Repos)

| # | Repo | Stars | Forks | Last Push | License | Cat | Tech Stack (Summary) | Features | Low-Star / Fork | Priority |
|---:|---|---:|---:|---|---|---|---|---|---|---|
| 73 | [`ksterx/srunx`](https://github.com/ksterx/srunx) | 23 | 4 | 2026-12-11 | Apache-2.0 | HU | Python/FastAPI/TS; CLI + Web + DAG + MCP | #2, #7, #8 | Low-star all-in-one gem | **Must** |
| 74 | [`ju-pixel/clusterpilot`](https://github.com/ju-pixel/clusterpilot) | 4 | 0 | 2026-09-08 | MIT | HU | Python/Textual/JS; ControlMaster `rsync`+Slurm | #2, #7, #8 | Low-star physics PhD gem | **Must** |
| 75 | [`rackslab/Slurm-web`](https://github.com/rackslab/Slurm-web) | 626 | 128 | 2026-12-17 | MIT | HU | Python + Vue/TS; gateway/agent + `slurmrestd` | #2, #8 | Production HPC web UI | **Strong** |
| 76 | [`Yuanpeng-Li/runfleet`](https://github.com/Yuanpeng-Li/runfleet) | 7 | 4 | 2026-12-14 | MIT | HU | Python/Textual; multi-cluster SSH+GPU TUI | #2, #8 | Low-star gem | **Strong** |
| 77 | [`ultimatile/crewster`](https://github.com/ultimatile/crewster) | 2 | 0 | 2026-12-05 | MIT | HU | Python; inner-loop `rsync`→Slurm→pull | #2, #7, #8 | Ultra-low-star sync gem | **Strong** |
| 78 | [`dirkpetersen/froster`](https://github.com/dirkpetersen/froster) | 27 | 2 | 2026-07-11 | Apache-2.0 | HU | Go/DuckDB/rclone; POSIX→S3/Glacier GC | #7 | Low-star HPC archiving gem | **Strong** |
| 79 | [`karimknaebel/turm`](https://github.com/karimknaebel/turm) | 522 | 38 | 2026-11-09 | MIT | HU | Rust/ratatui; `squeue`-compatible TUI | #2 | Popular Rust TUI | **Strong** |
| 80 | [`wjwei-handsome/Slurmer`](https://github.com/wjwei-handsome/Slurmer) | 110 | 13 | 2026-11-25 | MIT | HU | Rust/ratatui; regex filter + efficiency TUI | #2, #8 | Low-star Rust TUI | **Strong** |
| 81 | [`thediymaker/slurm-node-dashboard`](https://github.com/thediymaker/slurm-node-dashboard) | 85 | 17 | 2026-10-26 | GPL-3.0 | HU | TS/Next.js; `slurmrestd` + AI HPC assistant | #2, #8 | Low-star Next.js+AI UI | **Strong** |
| 82 | [`facebookincubator/submitit`](https://github.com/facebookincubator/submitit) | 1,650 | 163 | 2026-11-19 | MIT | HU | Python; cloudpickle Slurm futures | #2, #8 | Mainstream Python→Slurm | **Strong** |
| 83 | [`skypilot-org/skypilot`](https://github.com/skypilot-org/skypilot) | 10,987 | 1,419 | 2026-12-19 | Apache-2.0 | HU | Python/JS; YAML `workdir`/`file_mounts` + Slurm | #2, #7, #8 | Mainstream compute | **Strong** |
| 84 | [`dstackai/dstack`](https://github.com/dstackai/dstack) | 2,346 | 294 | 2026-12-18 | MPL-2.0 | HU | Python/TS/Go; heterogeneous SSH/cloud control | #2, #7, #8 | Modern compute plane | **Strong** |
| 85 | [`OSC/ondemand`](https://github.com/OSC/ondemand) | 551 | 212 | 2026-12-17 | MIT | HU | Ruby/JS; NSF web HPC portal & apps | #2, #5, #8 | Institutional standard | Reference-Only |
| 86 | [`Dando18/slurm-dashboard`](https://github.com/Dando18/slurm-dashboard) | 29 | 5 | 2026-07-20 | Apache-2.0 | HU | TS/Python; VS Code Slurm sidebar ext | #2, #5 | Low-star VS Code ext | Reference-Only |
| 87 | [`paulgavrikov/slurmmanager`](https://github.com/paulgavrikov/slurmmanager) | 14 | 0 | 2026-05-20 | MIT | HU | JS/Node; SSH web dashboard + submit UI | #2 | Low-star indie web UI | Reference-Only |
| 88 | [`Sean-Hawks/slurmtop`](https://github.com/Sean-Hawks/slurmtop) | 24 | 0 | 2026-09-26 | MIT | HU | Single-file Python stdlib; SSH TUI+Web | #2 | Low-star zero-dep gem | Reference-Only |
| 89 | [`zhangdoudou/slurmboard`](https://github.com/zhangdoudou/slurmboard) | 7 | 2 | 2026-11-14 | MIT | HU | Single-file Python stdlib; SSH-tunnel web | #2 | Ultra-low-star zero-dep | Reference-Only |
| 90 | [`YohannPerron/turmy`](https://github.com/YohannPerron/turmy) | 3 | 0 | 2026-11-26 | MIT | HU | Rust/Python (active extended fork of `turm`) | #2 | Active fork (`turm`) | Reference-Only |
| 91 | [`mil-ad/stui`](https://github.com/mil-ad/stui) | 104 | 13 | 2026-02-15 | MIT | HU | Python/urwid; local or `--ssh` Slurm TUI | #2 | Low-star TUI | Reference-Only |
| 92 | [`Antvirf/stui`](https://github.com/Antvirf/stui) | 24 | 0 | 2026-11-09 | GPL-3.0 | HU | Go/tview; k9s-style Slurm TUI | #2 | Low-star Go TUI | Reference-Only |
| 93 | [`WissamAntoun/SlurmTUI`](https://github.com/WissamAntoun/SlurmTUI) | 17 | 3 | 2026-11-29 | MIT | HU | Python/Textual; Slurm JSON + `sacct` TUI | #2 | Low-star Textual TUI | Reference-Only |
| 94 | [`RobinU434/LazySlurm`](https://github.com/RobinU434/LazySlurm) | 16 | 2 | 2026-08-30 | MIT | HU | Python/Textual; htop-style Slurm TUI | #2 | Low-star TUI | Reference-Only |
| 95 | [`22cav/slurm-term`](https://github.com/22cav/slurm-term) | 9 | 0 | 2026-09-26 | MIT | HU | Rust; TUI + interactive `sbatch` composer | #2 | Low-star Rust TUI | Reference-Only |
| 96 | [`EBI-Metagenomics/slurpy`](https://github.com/EBI-Metagenomics/slurpy) | 10 | 6 | 2025-09-01 | Apache-2.0 | HU | Python/Pydantic; `slurmrestd` client+TUI | #2 | Low-star REST client | Reference-Only |
| 97 | [`NordicHPC/jobgraph`](https://github.com/NordicHPC/jobgraph) | 7 | 2 | 2024-02-27 | EUPL-1.2 | HU | Rust; terminal CPU/mem time-series plot | #2, #8 | Low-star HPC telemetry | Reference-Only |
| 98 | [`cbmr-data/slurmboard`](https://github.com/cbmr-data/slurmboard) | 6 | 0 | 2026-07-20 | MIT | HU | Rust; `sinfo`/`squeue` utilization TUI | #2 | Low-star TUI | Reference-Only |
| 99 | [`MilkClouds/smon`](https://github.com/MilkClouds/smon) | 6 | 0 | 2026-10-14 | MIT | HU | Python/Textual; GPU/node drill-down TUI | #2 | Low-star TUI | Reference-Only |
| 100 | [`dask/dask-jobqueue`](https://github.com/dask/dask-jobqueue) | 256 | 150 | 2025-12-19 | BSD-3-Clause | HU | Python; Dask Distributed on Slurm/PBS | #2, #8 | HPC standard | Reference-Only |
| 101 | [`lithops-cloud/lithops`](https://github.com/lithops-cloud/lithops) | 372 | 120 | 2026-11-07 | Apache-2.0 | HU | Python; serverless `map`/`futures` + HPC | #2, #8 | Modal-OSS equivalent | Reference-Only |
| 102 | [`run-house/kubetorch`](https://github.com/run-house/kubetorch) | 1,230 | 61 | 2026-05-29 | Apache-2.0 | HU | Python; K8s remote dispatch (ex-Runhouse) | #2 | K8s-centric | Skip |
| 103 | [`jmillanacosta/seejobs`](https://github.com/jmillanacosta/seejobs) | 4 | 0 | 2026-09-21 | MIT | HU | Node/Python; unmaintained personal TUI | #2 | Author warns unmaintained | Skip |
| 104 | [`TengdaHan/slurm_web`](https://github.com/TengdaHan/slurm_web) | 39 | 10 | 2023-04-06 | MIT | HU | Python/HTML; static `sinfo` poller | #2 | Stale (2023) | Skip |
| 105 | [`blairjj/LSF-web`](https://github.com/blairjj/LSF-web) | 0 | 0 | 2026-11-27 | MIT | HU | Python/Vue (LSF port of `Slurm-web`) | #2 | Fork (LSF only) | Skip |

### Category 4: AI-Agent + HPC / Computational Science Bridges, 2024–2026 (42 Repos)

| # | Repo | Stars | Forks | Last Push | License | Cat | Tech Stack (Summary) | Features | Low-Star / Fork | Priority |
|---:|---|---:|---:|---|---|---|---|---|---|---|
| 106 | [`wengao65-svg/SimFlow`](https://github.com/wengao65-svg/SimFlow) | 3 | 0 | 2026-09-28 | MIT | MB | Python/JS; MCP + JSON verification schemas | #2, #6, #7, #8 | **#1 Low-Star Sleeper Gem** | **Must** |
| 107 | [`iowarp/clio-kit`](https://github.com/iowarp/clio-kit) | 35 | 25 | 2026-12-15 | BSD-3-Clause | MB | Python; 39 sci MCPs (`hdf5`,`slurm`,`lmod`…) | #2, #5, #7, #8 | Low-star NSF/HDF-Group gem | **Must** |
| 108 | [`xpluspro/Awaitless`](https://github.com/xpluspro/Awaitless) | 2 | 1 | 2026-08-20 | MIT | MB | Python; durable MCP tasks (local/SSH/Slurm) | #2, #7, #8 | Ultra-low-star architecture gem | **Must** |
| 109 | [`WenzhuoXu/slurm-mcp`](https://github.com/WenzhuoXu/slurm-mcp) | 5 | 0 | 2026-12-18 | None listed | MB | Python; SSH Slurm + bare GPU + result sync | #2, #7, #8 | Low-star Claude-Code gem | **Must** |
| 110 | [`Charlie-Z-work/slurm-mcp-server`](https://github.com/Charlie-Z-work/slurm-mcp-server) | 6 | 2 | 2026-10-17 | MIT | MB | JS/TS; zero-dep, orphan-adopt, MFA-safe MCP | #2, #8 | Low-star systems-hardening gem | **Must** |
| 111 | [`marimo-team/marimo-pair`](https://github.com/marimo-team/marimo-pair) | 442 | 37 | 2026-12-17 | Apache-2.0 | MB | Shell/Python; agent+human live Marimo MCP | #2, #5, #6 | Official Marimo bridge | **Must** |
| 112 | [`iowarp/clio-agent`](https://github.com/iowarp/clio-agent) | 13 | 6 | 2026-12-19 | BSD-3-Clause | MB | HTML/Python/JS; Desktop+Web sci AI workspace | #2, #5, #6, #8 | Low-star NSF workspace | **Strong** |
| 113 | [`CSCfi/slurm-mcp`](https://github.com/CSCfi/slurm-mcp) | 1 | 0 | 2026-12-10 | MIT | MB | Go; Unix-socket + TTL-cache container MCP | #2, #8 | Ultra-low-star HPC safety gem | **Strong** |
| 114 | [`Dafidofff/cluster-job-monitor`](https://github.com/Dafidofff/cluster-job-monitor) | 2 | 0 | 2026-12-03 | MIT | MB | Python; read-only multi-cluster TUI + MCP | #2, #8 | Ultra-low-star gem | **Strong** |
| 115 | [`zcl9602/lrworkspace`](https://github.com/zcl9602/lrworkspace) | 2 | 0 | 2026-10-25 | None listed | MB | Rust/Python; SSH file transfer + Slurm/PBS MCP | #2, #7, #8 | Ultra-low-star Rust gem | **Strong** |
| 116 | [`Sweet-and-Fizzy/ood-api`](https://github.com/Sweet-and-Fizzy/ood-api) | 2 | 0 | 2026-12-15 | MIT | MB | Ruby; per-user REST & MCP for Open OnDemand | #2, #5, #8 | Ultra-low-star OOD gem | **Strong** |
| 117 | [`PurdueRCAC/cluster-mcp`](https://github.com/PurdueRCAC/cluster-mcp) | 6 | 0 | 2026-11-26 | None listed | MB | Python; SSH shell/files/Slurm/quotas MCP | #2, #7, #8 | Low-star university HPC | **Strong** |
| 118 | [`playeriv65/hpc-agent-kit`](https://github.com/playeriv65/hpc-agent-kit) | 0 | 0 | 2026-12-01 | MIT | MB | Python/Shell; tmux + fast scratch + auto-backup | #2, #7, #8 | Zero-star persistence gem | **Strong** |
| 119 | [`MSKazemi/aobench`](https://github.com/MSKazemi/aobench) | 10 | 18 | 2026-11-19 | Apache-2.0 | MB | Python/Docker; RBAC/Slurm agent safety bench | #8 | Low-star HPC safety bench | **Strong** |
| 120 | [`MSKazemi/novafabric`](https://github.com/MSKazemi/novafabric) | 10 | 1 | 2026-12-19 | Apache-2.0 | MB | Python/TS/Go; portable replay Run Capsules | #2, #6, #7 | Low-star provenance gem | **Strong** |
| 121 | [`RIKEN-RCCS/HPC-Agentic-SDK`](https://github.com/RIKEN-RCCS/HPC-Agentic-SDK) | 9 | 2 | 2026-12-14 | None listed | MB | Python/C/JS; RIKEN HPC skills & MCP plugins | #8 | Low-star national-lab gem | **Strong** |
| 122 | [`silogen/hpc-assistant`](https://github.com/silogen/hpc-assistant) | 24 | 6 | 2026-12-09 | MIT | MB | Python/Shell/Lua; air-gapped HPC RAG+MCP | #8 | Low-star LUMI/HPC gem | **Strong** |
| 123 | [`synapticore-io/marimo-flow`](https://github.com/synapticore-io/marimo-flow) | 17 | 1 | 2026-12-07 | MIT | MB | Python; `pydantic-graph` + Marimo + MLflow | #2, #5, #6 | Low-star physics-ML gem | **Strong** |
| 124 | [`datalayer/jupyter-mcp-server`](https://github.com/datalayer/jupyter-mcp-server) | 1,349 | 220 | 2026-12-16 | BSD-3-Clause | MB | Python; real-time Jupyter + sandbox MCP | #2, #5 | Mainstream notebook MCP | **Strong** |
| 125 | [`Hello-QM/catgo-LRG`](https://github.com/Hello-QM/catgo-LRG) | 212 | 27 | 2026-11-29 | AGPL-3.0 (≤1.4) | MB | Tauri/SvelteKit/FastAPI; visual DAG + HPC | #2, #5, #6, #8 | OSS capped at 1.4.x! | **Strong** |
| 126 | [`The66user/dft-autopilot-mcp`](https://github.com/The66user/dft-autopilot-mcp) | 5 | 2 | 2026-06-29 | Apache-2.0 | MB | TS/Jinja; BYO-HPC Slurm DFT MCP + skill | #2, #8 | Low-star physics MCP | **Strong** |
| 127 | [`FemtoMind/jlab-lqcd-mcp-proxy`](https://github.com/FemtoMind/jlab-lqcd-mcp-proxy) | 3 | 0 | 2026-12-17 | MIT | MB | Python/FastMCP; launch MCPs as Slurm jobs | #2, #8 | Low-star JLab physics gem | Reference-Only |
| 128 | [`gbrlpzz/eth-euler-hpc-mcp`](https://github.com/gbrlpzz/eth-euler-hpc-mcp) | 3 | 0 | 2026-08-11 | MIT | MB | Python; quota-capped ETH Euler Slurm MCP | #2, #8 | Low-star ETH gem | Reference-Only |
| 129 | [`omariosc/aire-agent`](https://github.com/omariosc/aire-agent) | 3 | 1 | 2026-10-06 | MIT | MB | Shell/Python; Duo-SSH + multi-harness MCP | #2, #8 | Low-star Leeds HPC gem | Reference-Only |
| 130 | [`mila-iqia/slurm_mcp`](https://github.com/mila-iqia/slurm_mcp) | 4 | 0 | 2025-10-09 | MIT | MB | Python; read-only `squeue`/`sacct`+Prometheus | #2, #8 | Low-star Mila safety pattern | Reference-Only |
| 131 | [`yidong72/slurm_mcp`](https://github.com/yidong72/slurm_mcp) | 20 | 3 | 2026-01-20 | None listed | MB | Python; SSH Slurm + Pyxis/Enroot MCP | #2, #8 | Low-star Slurm MCP | Reference-Only |
| 132 | [`converged-computing/hpc-mcp`](https://github.com/converged-computing/hpc-mcp) | 8 | 1 | 2026-05-01 | MIT | MB | Python; Flux/HPC modular MCP library | #8 | Low-star LLNL ecosystem | Reference-Only |
| 133 | [`TomMelt/hpc-mcp`](https://github.com/TomMelt/hpc-mcp) | 3 | 0 | 2025-09-26 | MIT | MB | Python/`uv`; IDE-oriented HPC MCP | #2, #8 | Low-star HPC MCP | Reference-Only |
| 134 | [`globus-labs/science-mcps`](https://github.com/globus-labs/science-mcps) | 14 | 5 | 2025-09-08 | MIT | MB | Python; Globus Transfer/Compute + ALCF/NERSC | #2, #7, #8 | Low-star cyberinfra gem | Reference-Only |
| 135 | [`iowarp/clio-core`](https://github.com/iowarp/clio-core) | 22 | 18 | 2026-12-19 | BSD-3-Clause | MB | C++/Python; tiered HPC context storage | #7, #8 | Low-star NSF infra | Reference-Only |
| 136 | [`iowarp/wtf-ms`](https://github.com/iowarp/wtf-ms) | 1 | 2 | 2026-11-28 | MIT | MB | Python; Claude Code sci research planner | #6, #8 | Ultra-low-star plugin | Reference-Only |
| 137 | [`marimo-team/codemirror-mcp`](https://github.com/marimo-team/codemirror-mcp) | 79 | 3 | 2026-12-17 | Apache-2.0 | MB | TS; CodeMirror `@resource`/`/prompt` MCP | #5 | Low-star UI library | Reference-Only |
| 138 | [`block/mcp-jupyter`](https://github.com/block/mcp-jupyter) | 46 | 9 | 2026-12-17 | Apache-2.0 | MB | Python; persistent JupyterLab kernel MCP | #5 | Low-star Goose bridge | Reference-Only |
| 139 | [`fideus-labs/ngff-zarr`](https://github.com/fideus-labs/ngff-zarr) | 77 | 29 | 2026-12-18 | MIT | MB | Python/TS; OME-Zarr + `ngff-zarr-mcp` | #5, #7 | Low-star Zarr MCP | Reference-Only |
| 140 | [`khsrali/aiida-mcp`](https://github.com/khsrali/aiida-mcp) | 11 | 2 | 2025-09-09 | MIT | MB | Python; AiiDA phonon calculation MCP | #2, #8 | Low-star AiiDA MCP | Reference-Only |
| 141 | [`stfc/aiida-mcp`](https://github.com/stfc/aiida-mcp) | 1 | 0 | 2026-12-16 | BSD-3-Clause | MB | Python; STFC AiiDA DB + job submit MCP | #2, #8 | Low-star lab MCP | Reference-Only |
| 142 | [`BlinkZer0/Phys-MCP`](https://github.com/BlinkZer0/Phys-MCP) | 11 | 2 | 2025-09-28 | MIT | MB | Python/TS; SymPy CAS + Tensor + Quantum MCP | #8 | Low-star physics CAS | Reference-Only |
| 143 | [`manasp21/PsiAnimator-MCP`](https://github.com/manasp21/PsiAnimator-MCP) | 4 | 1 | 2025-10-27 | MIT | MB | Python; QuTiP + Manim quantum MCP | #5, #8 | Low-star quantum MCP | Reference-Only |
| 144 | [`ahtx/vectorfall`](https://github.com/ahtx/vectorfall) | 20 | 6 | 2026-11-25 | PolyForm-NC-1.0 | MB | Python/JS/CuPy; personal GPU lab + MCP | #2, #8 | Non-commercial license | Skip |
| 145 | [`IBM-Labs/chuk-mcp-physics`](https://github.com/IBM-Labs/chuk-mcp-physics) | 14 | 0 | 2026-09-25 | Apache-2.0 | MB | Python/Rust; rigid-body/fluid physics MCP | #8 | Archived | Skip |
| 146 | [`Chenghao-Wu/MCP_LAMMPS`](https://github.com/Chenghao-Wu/MCP_LAMMPS) | 13 | 8 | 2025-12-27 | Apache-2.0 | MB | Python; LAMMPS MD MCP server | #2, #8 | Archived | Skip |
| 147 | [`JianYang-Lab/SlurmSlim`](https://github.com/JianYang-Lab/SlurmSlim) | 3 | 0 | 2025-03-23 | None listed | MB | Python; MCP memory estimator for Slurm | #8 | Author-deprecated | Skip |

*\*Note on BSD-2-Clause license in `sumatra`: GitHub SPDX reports `NOASSERTION` due to custom author-list header; LICENSE file text is standard 2-clause BSD.*

---
## 3. Detailed Entries — Category 1: Scientific Workflow, Provenance & Parameter-Sweep Managers

### 3A. Statepoint Workspaces & Provenance Engines

#### 1. `glotzerlab/signac`
- **Repo:** `glotzerlab/signac` — https://github.com/glotzerlab/signac
- **Stars / Forks / Last Push / License:** 148 ★ / 38 forks / 2026-12-17 / BSD-3-Clause
- **Category:** Scientific Provenance
- **Tech Stack:** Python; filesystem-backed workspace with MD5-hashed statepoint directories (`signac_statepoint.json`), mutable `signac_job_document.json`, and native `H5Store` (`h5py`/`tables`) bindings.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Indexes every simulation run by its **physical parameter dictionary (statepoint)** rather than Git branch or loss score. Supports arbitrary heterogeneous schemas (e.g., adding a cutoff parameter `N_cut` only to a subset of convergence checks), querying/filtering across parameter regimes, storing heavy arrays in per-job HDF5 stores (`job.stores['data']`), and clean job removal (`job.remove()`) or schema migration (`project.update_statepoint`) without losing provenance.
- **Low-Star / Fork Signal:** NumFOCUS-affiliated physics-native staple (soft matter / molecular dynamics at UMich) that remains underappreciated outside computational physics.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Blueprint for statepoint-indexed run identity, heterogeneous regime schemas, and clean per-run HDF5 directory topology.

#### 2. `glotzerlab/signac-dashboard`
- **Repo:** `glotzerlab/signac-dashboard` — https://github.com/glotzerlab/signac-dashboard
- **Stars / Forks / Last Push / License:** 16 ★ / 6 forks / 2026-12-06 / BSD-3-Clause
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, Flask, Jinja2, JavaScript, SCSS; reads `signac` workspaces directly with zero external DB.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Directly solves OpenResearch#1403's run-card problem: instead of comparing one scalar against a parent run, each job/statepoint renders a composable **card** made of pluggable modules (`ImageViewer`, `VideoViewer`, `DocumentList`, `StatepointList`, `FileList`, `Notes`, `FlowStatus`, or custom Python modules emitting live plots/health badges). Search/filter operates directly on physical statepoint keys.
- **Low-Star / Fork Signal:** 16-star physics-native gem; still actively maintained (pushed Dec 2026) and arguably the closest existing open-source UI to physics run cards.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its modular card-plugin API (`Module` abstraction) as a direct design template for non-scalar physics run cards.

#### 3. `glotzerlab/row`
- **Repo:** `glotzerlab/row` — https://github.com/glotzerlab/row
- **Stars / Forks / Last Push / License:** 19 ★ / 1 fork / 2026-12-17 / BSD-3-Clause
- **Category:** Scientific Provenance
- **Tech Stack:** Rust CLI + Python integration; TOML workflow definitions (`workflow.toml`), JSON directory state, native Slurm cluster configs.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Official successor to archived `signac-flow`. Maps declarative **actions** over groups of statepoint/arbitrary directories, tracks which actions are eligible/submitted/completed per directory so duplicate Slurm jobs are never submitted, supports bundling many small parameter points into multi-task Slurm array/MPI jobs, and cleanly resumes multi-stage sweeps across cluster walltime limits.
- **Low-Star / Fork Signal:** 19-star Rust gem from Glotzer Lab; critical 2026 ecosystem update because `signac-flow` is now officially archived in favor of `row`.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Study its fast Rust directory-group state tracker and Slurm bundling model for restartable physics sweeps.

#### 4. `balerat/sillon`
- **Repo:** `balerat/sillon` — https://github.com/balerat/sillon
- **Stars / Forks / Last Push / License:** 1 ★ / 0 forks / 2026-12-05 / Apache-2.0
- **Category:** Scientific Provenance
- **Tech Stack:** Python; local-first `.sillon/` store combining SQLite (metadata/params/tags/source snapshots) + automatic HDF5 offloading for large arrays + CLI & Python query API.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Explicitly engineered *"for people who run parameter sweeps rather than training loops"* ("Git for simulations"). Captures parameters, numerical results, generated figures, tags, and script source in a single `with sp.track_run(...)` block; automatically routes large NumPy arrays to HDF5 while keeping fast queryable metadata in SQLite; runs are append-only (never overwritten) so a paper figure from months ago traces straight back to exact parameters and arrays.
- **Low-Star / Fork Signal:** Ultra-low-star (★1!) brand-new 2026 gem whose opening README question mirrors `#1403` almost verbatim.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Small, modern codebase implementing the exact SQLite-metadata + HDF5-array + figure-provenance dual store we want.

#### 5. `smec-ethz/bamboost`
- **Repo:** `smec-ethz/bamboost` — https://github.com/smec-ethz/bamboost
- **Stars / Forks / Last Push / License:** 7 ★ / 0 forks / 2026-07-28 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; HDF5 (`data.h5` per simulation) + SQLite catalog index + Pandas DataFrame query API + terminal UI + HPC job helpers.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Organizes computational mechanics/physics campaigns into **Collections** (logical studies, decoupled from Git!) containing self-contained **Simulation** folders each backed by a canonical `data.h5` (parameters as attributes, fields/time-series/meshes as datasets) plus a synchronized SQLite index so researchers can slice thousands of runs as a Pandas table without opening every HDF5 file.
- **Low-Star / Fork Signal:** 7-star ETH Zürich (`smec-ethz`) internal computational-physics tool open-sourced under MIT.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Inspect its SQLite-index-over-HDF5-collections architecture and how it keeps filesystem dirs and DB metadata synchronized across HPC.

#### 6. `calkit/calkit`
- **Repo:** `calkit/calkit` — https://github.com/calkit/calkit
- **Stars / Forks / Last Push / License:** 62 ★ / 24 forks / 2026-12-19 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python CLI + TypeScript/JS web tools; declarative `calkit.yaml` over Git, DVC, Docker/uv/Conda environments, LaTeX/Overleaf, Quarto, and MyST.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Treats an entire research project—code, parameter sweeps, datasets, figures, and manuscript `.tex`/Quarto files—as one verifiable lineage graph (`calkit.yaml`). Because every paper figure declares the exact pipeline stage and data artifacts that produced it, downstream staleness detection and **reference-aware pruning** of unreferenced exploratory files become mechanically solvable.
- **Low-Star / Fork Signal:** 62-star actively developed (pushed 2026-12-19) reproducible-science gem bridging computations straight to LaTeX/Overleaf.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit `calkit.yaml` schema and figure-to-artifact provenance bindings for Feature #7 safe GC and Feature #8 paper handoff.

#### 7. `aiidateam/aiida-workgraph`
- **Repo:** `aiidateam/aiida-workgraph` — https://github.com/aiidateam/aiida-workgraph
- **Stars / Forks / Last Push / License:** 34 ★ / 17 forks / 2026-08-28 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; builds on `aiida-core` provenance graph with Python decorators, checkpoints, and an interactive web GUI.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Lowers AiiDA's notorious boilerplate by wrapping standard Python simulation functions into dynamic node graphs with automatic input/output provenance, remote Slurm execution, pause/resume checkpoints, and a real-time web GUI showing live node states (ideal for multi-step convergence & cross-method verification chains).
- **Low-Star / Fork Signal:** 34-star official AiiDA next-gen workflow UI; much closer to rapid exploratory physics than legacy `WorkChain` classes.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Study its Python-function-to-provenance-node bridge and interactive web workflow debugger.

#### 8. `aiidateam/aiida-core`
- **Repo:** `aiidateam/aiida-core` — https://github.com/aiidateam/aiida-core
- **Stars / Forks / Last Push / License:** 627 ★ / 294 forks / 2026-12-17 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; PostgreSQL or SQLite + DiskObjectStore (content-addressed archive) + RabbitMQ/daemon + SSH/SFTP/Slurm/PBS transport plugins + REST API.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Gold standard for **immutable computational provenance** in physics/materials science: separates *calculation nodes* (executable + scheduler job) from *data nodes* (arrays, structures, parameters), enforces declarative `retrieve_list` / `retrieve_temporary_list` rules to selectively copy back needed outputs from Slurm scratch before remote cleanup, and tracks logical `Group` hierarchies decoupled from Git.
- **Low-Star / Fork Signal:** Established physics-native standard (EPFL/MARVEL), though heavyweight for a solo theorist to deploy raw.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Reference its `retrieve_list` remote-sync contract, `DiskObjectStore` deduplication, and provenance graph schema (too heavy to embed directly).

#### 9. `aiidateam/aiida-explorer`
- **Repo:** `aiidateam/aiida-explorer` — https://github.com/aiidateam/aiida-explorer
- **Stars / Forks / Last Push / License:** 10 ★ / 5 forks / 2026-10-07 / None listed
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** JavaScript, React (published as `npm` component), CSS; talks to AiiDA REST API (`verdi restapi`).
- **Features Touched (#2, #5, #6, #7, #8):** #5, #6
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Provides an embeddable React provenance-graph browser with interactive node-visit breadcrumbs and metadata inspection—solving graph-navigation disorientation without collapsing into a full-graph hairball.
- **Low-Star / Fork Signal:** 10-star official React component from AiiDA team; very few people know it exists.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its focused neighborhood + breadcrumb UI pattern for browsing large provenance DAGs cleanly.

#### 10. `aiidateam/aiida-agents`
- **Repo:** `aiidateam/aiida-agents` — https://github.com/aiidateam/aiida-agents
- **Stars / Forks / Last Push / License:** 8 ★ / 7 forks / 2026-08-21 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; typed tool-calling agents + MCP server layer over AiiDA profiles (GSoC 2026).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Demonstrates how an AI agent diagnoses a failed physics workflow by walking the provenance graph (`why did pk 334599 fail?` → traverses `WorkChain` → finds underlying `PwCalculation` exit code 501 + convergence failure message) instead of grepping raw Slurm logs blindly.
- **Low-Star / Fork Signal:** 8-star official GSoC 2026 alpha project from `aiidateam`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its typed provenance-traversal tools for automated numerical failure diagnosis.

#### 11. `aiidalab/aiidalab`
- **Repo:** `aiidalab/aiidalab` — https://github.com/aiidalab/aiidalab
- **Stars / Forks / Last Push / License:** 17 ★ / 18 forks / 2026-12-04 / MIT
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, Jupyter/Voila, Docker stack, HTML/CSS; app registry over AiiDA.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Wraps complex physics simulations (e.g., Quantum ESPRESSO band structures) into turnkey Jupyter-widget web apps backed by AiiDA provenance, hiding cluster scripts behind parameter forms and result tabs.
- **Low-Star / Fork Signal:** 17-star physics web-app ecosystem (Materials Cloud).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful UX reference for domain-specific simulation web apps, but tightly coupled to Docker/Jupyter/AiiDA stack.

---

### 3B. High-Throughput Physics/HPC Workflow Orchestrators & Error-Recovery Wrappers

#### 12. `materialsproject/jobflow`
- **Repo:** `materialsproject/jobflow` — https://github.com/materialsproject/jobflow
- **Stars / Forks / Last Push / License:** 131 ★ / 41 forks / 2026-12-14 / BSD-3-Clause-LBNL
- **Category:** Scientific Provenance
- **Tech Stack:** Python; Maggma (`JobStore` over MongoDB/JSON/Memory), Monty serialization, dynamic `Flow`/`Maker` objects.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Separates *workflow specification* from *execution engine* (local, FireWorks, `jobflow-remote`). Supports **dynamic runtime branching**—e.g., a convergence check job can inspect its own numerical residual and dynamically append refined grid/cutoff jobs into the `Flow` via `Response(replace=...)` or `Response(addition=...)`.
- **Low-Star / Fork Signal:** Materials Project's modern Pythonic replacement for FireWorks authoring.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study `Response` dynamic-workflow mutation and `JobStore` separation of lightweight docs vs. heavy binary stores.

#### 13. `Matgenix/jobflow-remote`
- **Repo:** `Matgenix/jobflow-remote` — https://github.com/Matgenix/jobflow-remote
- **Stars / Forks / Last Push / License:** 45 ★ / 25 forks / 2026-12-17 / BSD-3-Clause
- **Category:** Scientific Provenance
- **Tech Stack:** Python; MongoDB queue store, Paramiko/Fabric SSH, `qtoolkit` scheduler abstraction (Slurm/PBS/SGE), background runner daemon.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Manages the entire remote lifecycle for `jobflow` graphs without installing a database on the HPC cluster: local daemon stages inputs over SSH, submits to Slurm, polls status, downloads structured outputs back into the local `JobStore`, and tracks remote workdir paths cleanly.
- **Low-Star / Fork Signal:** 45-star actively maintained (pushed Dec 2026) physics-native remote daemon solving the exact laptop-to-Slurm pattern.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its SSH runner daemon state machine (upload → submit → check → download → prune) and `qtoolkit` integration.

#### 14. `materialsproject/custodian`
- **Repo:** `materialsproject/custodian` — https://github.com/materialsproject/custodian
- **Stars / Forks / Last Push / License:** 193 ★ / 122 forks / 2026-12-08 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; zero-DB wrapper around subprocesses with pluggable `ErrorHandler` and `Validator` classes.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Purpose-built **numerical health & JIT error-recovery layer** for computational physics: `Validator` objects inspect output files for physical/numerical sanity (convergence reached, norm/energy bounds, non-corrupted outputs), while `ErrorHandler` objects intercept solver instabilities and automatically retry with adjusted numerical settings (smaller `dt`, higher cutoff, fallback eigensolver) while logging every correction in `custodian.json`.
- **Low-Star / Fork Signal:** Physics-native Materials Project gem rarely seen in AI-agent harness discussions.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Direct design model for Feature #2/#8 numerical health validators and autonomous convergence-recovery hooks.

#### 15. `materialsproject/fireworks`
- **Repo:** `materialsproject/fireworks` — https://github.com/materialsproject/fireworks
- **Stars / Forks / Last Push / License:** 427 ★ / 196 forks / 2026-08-28 / BSD-3-Clause-LBNL
- **Category:** Scientific Provenance
- **Tech Stack:** Python, MongoDB (`LaunchPad`), Flask/JS web monitor (`lpad webgui`), YAML/JSON workflow specs.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** High-throughput HPC workflow queue with dynamic detours, failure-fizzled recovery, and a built-in web UI for monitoring thousands of Slurm-dispatched physics calculations. Requires a MongoDB server reachable from compute/login nodes (often awkward behind university HPC firewalls—which is why `jobflow-remote` emerged).
- **Low-Star / Fork Signal:** Battle-tested LBNL materials-physics workhorse.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Superseded for new projects by `jobflow` + `jobflow-remote` (which avoid cluster-side MongoDB connectivity).

#### 16. `open-research/sumatra`
- **Repo:** `open-research/sumatra` — https://github.com/open-research/sumatra
- **Stars / Forks / Last Push / License:** 134 ★ / 51 forks / 2025-08-01 / BSD-2-Clause (custom header)
- **Category:** Scientific Provenance
- **Tech Stack:** Python, Django (`smtweb`), SQLite/PostgreSQL/HTTP record stores, Git/Hg VCS hooks.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Pioneering automated electronic lab notebook explicitly built for numerical simulations (computational neuroscience/physics). Records three provenance tiers (*deployment* hardware/env, *definition* params/inputs, *execution* Git hash + output file digests/links) with a web browser (`smtweb`) supporting tags, human outcome notes, and data-file previews rather than ML loss plots.
- **Low-Star / Fork Signal:** Classic scientific-computing provenance reference; moved from `neuralensemble` to `open-research/sumatra`.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its 3-tier simulation record schema and `smtweb` outcome/tag annotation model.

#### 17. `apdavison/sumatra`
- **Repo:** `apdavison/sumatra` — https://github.com/apdavison/sumatra
- **Stars / Forks / Last Push / License:** 4 ★ / 0 forks / 2026-10-22 / BSD-2-Clause (custom header)
- **Category:** Scientific Provenance
- **Tech Stack:** Python, Django (lead author Andrew Davison's personal fork of `open-research/sumatra`).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Carries the most recent 2026 maintenance commits ahead of `open-research/sumatra` (last pushed 2026-10-22 vs. 2025-08-01 upstream).
- **Low-Star / Fork Signal:** Notable active author fork of `open-research/sumatra`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Check commit delta if auditing `open-research/sumatra`.

#### 18. `alonfnt/notata`
- **Repo:** `alonfnt/notata` — https://github.com/alonfnt/notata
- **Stars / Forks / Last Push / License:** 35 ★ / 1 fork / 2026-08-26 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; zero-server structured filesystem directories (`log_<run_id>/`) storing JSON/YAML params, NumPy arrays, plots, and timestamped logs.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Explicitly rejects ML dashboards (*"Unlike ML logging tools e.g. W&B, TensorBoard, MLflow, notata is built for scientific workflows such as simulations, solvers, and numerical experiments, where file-based logging matters"*). Enforces an explicit, grep-friendly, reproducible directory layout per run—making it effortless for both CLI tools and coding agents to inspect or prune.
- **Low-Star / Fork Signal:** 35-star 2026 scientific-computing gem with Zenodo DOI and clean minimalist API.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its minimal filesystem convention and context-manager API for low-friction agent instrumentation.

#### 19. `elcorto/psweep`
- **Repo:** `elcorto/psweep` — https://github.com/elcorto/psweep
- **Stars / Forks / Last Push / License:** 17 ★ / 3 forks / 2026-08-31 / BSD-3-Clause
- **Category:** Scientific Provenance
- **Tech Stack:** Python; Pandas DataFrame persisted to pickle/JSON/SQLite + filesystem `calc/` directories + optional Dask/cluster queue hooks.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Built by a computational physicist (`pwtools` author) to replace ad-hoc nested parameter-sweep `for`-loops. Separates parameter grid construction (`plist`, `pgrid`, `merge_dicts`) from execution and stores a clean tabular database of `pset_id`, `run_id`, parameters, and output paths—supporting incremental sweeps (adding finer grid points without re-running old ones) and clean housekeeping.
- **Low-Star / Fork Signal:** 17-star computational-physics gem tailored to incremental parameter scans.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its incremental sweep-append semantics (`pset_id` vs. `run_id`) and tabular database design.

#### 20. `SmokinCaterpillar/pypet`
- **Repo:** `SmokinCaterpillar/pypet` — https://github.com/SmokinCaterpillar/pypet
- **Stars / Forks / Last Push / License:** 91 ★ / 22 forks / 2026-03-13 / BSD-3-Clause
- **Category:** Scientific Provenance
- **Tech Stack:** Python 3.12+; PyTables/HDF5 single-container `Trajectory` tree + multiprocessing + GitPython/Sumatra hooks.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Packs an entire multi-dimensional parameter exploration (parameters, derived quantities, NumPy/SciPy/Pandas results, Git commit hash) into one hierarchical HDF5 `Trajectory` tree with built-in name-mangling and fast slicing across sweep dimensions. Revived in 2026 for Python 3.12+/HDF5 1.14+.
- **Low-Star / Fork Signal:** 91-star physics/neuroscience parameter-sweep classic recently modernized.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Useful reference for single-HDF5 hierarchical sweep schemas (and its trade-offs vs. per-run HDF5 + SQLite index like `bamboost`/`sillon`).

#### 21. `python-adaptive/adaptive`
- **Repo:** `python-adaptive/adaptive` — https://github.com/python-adaptive/adaptive
- **Stars / Forks / Last Push / License:** 1,232 ★ / 68 forks / 2026-12-14 / BSD-3-Clause
- **Category:** Sweep Dashboard
- **Tech Stack:** Python; HoloViews/Bokeh live plotting, `concurrent.futures`/`ipyparallel`/`dask`/`mpi4py` executors, `adaptive-scheduler` Slurm companion.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Originated in Delft condensed-matter / quantum-transport physics (Anton Akhmerov's group). Instead of wasting HPC hours on uniform dense grids, adaptively concentrates parameter points around sharp physical features (avoided crossings, phase boundaries, narrow resonances) with live 1D/2D visualization and checkpointable saving—directly addressing Feature #8 parameter-space coverage.
- **Low-Star / Fork Signal:** Physics-native gold standard for non-uniform phase-diagram sweeps.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its `Learner1D`/`Learner2D`/`BalancingLearner` loss-region coverage metrics as a first-class sweep primitive for our harness.

#### 22. `pyiron/pyiron_workflow`
- **Repo:** `pyiron/pyiron_workflow` — https://github.com/pyiron/pyiron_workflow
- **Stars / Forks / Last Push / License:** 23 ★ / 4 forks / 2026-12-14 / BSD-3-Clause
- **Category:** Scientific Provenance
- **Tech Stack:** Python; typed graph-and-node DAG engine integrating with `executorlib` (Slurm/Flux), `semantikon`, and HDF5/pickle serialization.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Next-generation modular rewrite of `pyiron` decoupling computation nodes from rigid job directories, enabling interactive notebook composition, typed physical channels, graph visualization, and clean scaling onto Slurm clusters.
- **Low-Star / Fork Signal:** 23-star actively maintained (Dec 2026) Max Planck Institute physics workflow core.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its typed node-graph + `executorlib` HPC dispatch separation.

#### 23. `pyiron/executorlib`
- **Repo:** `pyiron/executorlib` — https://github.com/pyiron/executorlib
- **Stars / Forks / Last Push / License:** 80 ★ / 12 forks / 2026-12-15 / BSD-3-Clause
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python; extends `concurrent.futures.Executor` over Slurm, Flux, MPI (`mpi4py`), and `pysqa` with optional HDF5/SQLite caching.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Lets ordinary Python simulation functions scale transparently from local threads to multi-node Slurm/MPI allocations via standard `Future` objects, with built-in result caching so re-running a sweep skips already-converged parameter points.
- **Low-Star / Fork Signal:** 80-star MPIE (Max Planck) HPC gem with clean Python stdlib ergonomics.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Compare directly with `submitit` and `Awaitless` for clean Python-to-Slurm execution + caching.

#### 24. `pyiron/semantikon`
- **Repo:** `pyiron/semantikon` — https://github.com/pyiron/semantikon
- **Stars / Forks / Last Push / License:** 13 ★ / 0 forks / 2026-12-14 / BSD-3-Clause
- **Category:** Scientific Provenance
- **Tech Stack:** Python, Common Workflow Language (CWL); `typing.Annotated` physics-unit & ontology metadata layer.
- **Features Touched (#2, #5, #6, #7, #8):** #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Annotates simulation function inputs/outputs with **physical units, ontological types, and semantic labels** directly in Python type hints—automatically checking unit/dimensional compatibility across workflow edges and generating machine-readable provenance ontologies (directly addressing Feature #8 unit/notation consistency!).
- **Low-Star / Fork Signal:** 13-star gem tackling semantic physical-unit provenance in workflows.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its `Annotated` unit/semantic contract mechanism for preventing unit mismatches across analytical/numerical nodes.

#### 25. `pyiron/pysqa`
- **Repo:** `pyiron/pysqa` — https://github.com/pyiron/pysqa
- **Stars / Forks / Last Push / License:** 36 ★ / 10 forks / 2026-12-17 / BSD-3-Clause
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, Jinja2 templates, Paramiko SSH; abstracts Slurm, Torque, Moab, SGE, LSF, Flux.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Encapsulates cluster-specific scheduler idiosyncrasies in reusable Jinja2 submission templates and exposes uniform `submit_job`, `get_queue_status`, and remote SSH file-transfer primitives.
- **Low-Star / Fork Signal:** 36-star HPC utility used across the `pyiron` stack.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Jinja-template scheduler abstraction if supporting PBS/LSF/SGE alongside Slurm.

#### 26. `pyiron/pyiron`
- **Repo:** `pyiron/pyiron` — https://github.com/pyiron/pyiron
- **Stars / Forks / Last Push / License:** 472 ★ / 56 forks / 2025-10-13 / BSD-3-Clause
- **Category:** Scientific Provenance
- **Tech Stack:** Python, Jupyter Notebook; SQLite/PostgreSQL job table + per-job HDF5 containers + `pysqa` HPC integration.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Full Jupyter-centric IDE for computational materials science: every `Project` organizes jobs hierarchically on disk with a queryable `job_table()`, HDF5 storage of inputs/outputs, and batch compression/cleanup utilities. Now being modularized into `pyiron_workflow` + `executorlib`.
- **Low-Star / Fork Signal:** Major computational materials-physics IDE (Max Planck Institute).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Audit its modern modular successors (`pyiron_workflow`, `executorlib`, `semantikon`) instead of the monolithic wrapper.

#### 27. `datalad/datalad`
- **Repo:** `datalad/datalad` — https://github.com/datalad/datalad
- **Stars / Forks / Last Push / License:** 686 ★ / 133 forks / 2026-12-12 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; built on Git + `git-annex`, supports nested subdatasets, Singularity containers, and `datalad run` / `datalad rerun`.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Solves heavy scientific artifact versioning and selective local sync: light Git symlinks live locally while multi-GB HDF5/Zarr outputs stay on remote HPC/object stores (`datalad get` fetches specific files on demand; **`datalad drop` safely deletes local copies only after verifying remote copies exist**—a killer primitive for Feature #7!). `datalad run` records machine-actionable command-to-output provenance in Git commit metadata.
- **Low-Star / Fork Signal:** Gold standard in reproducible neuroscience & FAIR HPC data management.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study `datalad get`/`drop` safety verification and `datalad run` provenance records for remote HDF5 lifecycle management.

#### 28. `knuedd/datalad-slurm`
- **Repo:** `knuedd/datalad-slurm` — https://github.com/knuedd/datalad-slurm
- **Stars / Forks / Last Push / License:** 2 ★ / 3 forks / 2026-09-29 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python, Shell, Jinja2; DataLad extension wrapping Slurm job scheduling.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Bridges `datalad run` provenance with asynchronous Slurm batch scheduling (`schedule` → Slurm execution → `finish` commits annexed outputs and execution metadata atomically without git-lock contention across parallel array jobs).
- **Low-Star / Fork Signal:** 2-star niche HPC DataLad extension solving the parallel-Slurm git-commit race condition.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clever `schedule`/`finish` split pattern if adopting Git/DataLad provenance on parallel Slurm jobs.

#### 29. `treeverse/dvc`
- **Repo:** `treeverse/dvc` — https://github.com/treeverse/dvc
- **Stars / Forks / Last Push / License:** 16,058 ★ / 1,364 forks / 2026-12-18 / Apache-2.0
- **Category:** Scientific Provenance
- **Tech Stack:** Python; Git-integrated content-addressed cache (`.dvc/cache`), declarative `dvc.yaml` DAG, S3/SSH/GCS remotes, `dvc gc` garbage collector, VS Code extension.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Strong for declarative multi-stage pipelines (`dvc.yaml`), selective remote pull/push over SSH/S3 (`dvc pull path/to/file.h5`), and reference-aware cache garbage collection (`dvc gc --workspace`). However, `dvc exp` (its experiment tracker) is still Git-ref/commit-anchored and scalar-metric-table oriented, reproducing the Git-ancestry trap from `#1403` unless paired with an external logical layer (like `calkit`).
- **Low-Star / Fork Signal:** Mainstream tool (org renamed from `iterative/dvc` to `treeverse/dvc`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its content-addressed remote cache + `dvc gc` reference-graph mechanics (not its Git-ref experiment UI).

#### 30. `SwissDataScienceCenter/renku`
- **Repo:** `SwissDataScienceCenter/renku` — https://github.com/SwissDataScienceCenter/renku
- **Stars / Forks / Last Push / License:** 280 ★ / 36 forks / 2026-12-18 / Apache-2.0
- **Category:** Scientific Provenance
- **Tech Stack:** TypeScript, Python, Rust; Kubernetes/Docker cloud sessions, Data Connectors (S3/WebDAV/Zenodo), Knowledge Graph backend.
- **Features Touched (#2, #5, #6, #7, #8):** #5, #6, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Connects code repositories, data connectors, and containerized sessions into collaborative research projects with an underlying provenance Knowledge Graph. Heavyweight multi-tenant K8s platform (`renku-python` CLI was largely paused in 2025 as Renku 2.0 pivoted to web/cloud orchestration).
- **Low-Star / Fork Signal:** EPFL/ETH Swiss Data Science Center platform.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Too heavy/K8s-bound for a local+Slurm physics harness, though its Knowledge Graph data model is a useful conceptual reference.

#### 31. `Parsl/parsl`
- **Repo:** `Parsl/parsl` — https://github.com/Parsl/parsl
- **Stars / Forks / Last Push / License:** 629 ★ / 215 forks / 2026-12-18 / Apache-2.0
- **Category:** Scientific Provenance
- **Tech Stack:** Python; `@python_app` / `@bash_app` dataflow futures, `SlurmProvider` / `HighThroughputExecutor`, SQLite monitoring DB + web dashboard.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Scales pure Python parameter sweeps across thousands of Slurm/HPC cores via implicit dataflow DAGs, automatic file staging, checkpointing/memoization, and a SQLite-backed task-monitoring UI. Lacks domain-level physical statepoint cards or logical knowledge grouping.
- **Low-Star / Fork Signal:** NSF/NumFOCUS HPC standard (UChicago/Globus ecosystem).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong execution backend option for massive sweeps, but not a simulation-tracker UX.

#### 32. `snakemake/snakemake`
- **Repo:** `snakemake/snakemake` — https://github.com/snakemake/snakemake
- **Stars / Forks / Last Push / License:** 2,919 ★ / 691 forks / 2026-12-18 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python DSL (`Snakefile`), plugin executors (`snakemake-executor-plugin-slurm`), HTML self-contained provenance reports.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** File-centric wildcard DAGs (`results/EJ_{ej}_EC_{ec}/spectrum.h5`) naturally encode parameter sweeps as filesystem paths, automatically detect stale downstream plots when solver code or parameters change, support `--cleanup-metadata` / `temp()` auto-deletion of intermediate scratch files (#7!), and compile self-contained HTML reports with embedded plots. Less ergonomic for ad-hoc exploratory physics where file schemas evolve rapidly.
- **Low-Star / Fork Signal:** Widely cited scientific workflow standard.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow its `temp()` / `protected()` artifact lifecycle annotations and staleness-propagation semantics.

#### 33. `nipype/pydra`
- **Repo:** `nipype/pydra` — https://github.com/nipype/pydra
- **Stars / Forks / Last Push / License:** 144 ★ / 63 forks / 2026-12-16 / Apache-2.0
- **Category:** Scientific Provenance
- **Tech Stack:** Python 3.11+ (`attrs`, type annotations); content-hashed task cache, first-class `.split()` / `.combine()` map-reduce semantics, Slurm/SGE/Dask workers.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Clean, lightweight dataflow engine with first-class parameter-grid splitting/combining (outer product vs. zip sweeps) and hash-based caching so re-evaluating partially modified sweeps never recomputes identical parameter points.
- **Low-Star / Fork Signal:** Modern typed dataflow engine (Nipype 2.0 core).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean reference for typed split/combine sweep semantics and input-hash caching.

#### 34. `argonne-lcf/balsam`
- **Repo:** `argonne-lcf/balsam` — https://github.com/argonne-lcf/balsam
- **Stars / Forks / Last Push / License:** 87 ★ / 23 forks / 2026-12-15 / None listed
- **Category:** Scientific Provenance
- **Tech Stack:** Python, Jinja2, Django/PostgreSQL central service + site pilot-job daemons; Globus transfer support.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Leadership-class HPC pilot-job orchestrator (Argonne ALCF) that packs thousands of short physics simulations into large multi-node Slurm/PBS allocations and automates Globus input/output staging.
- **Low-Star / Fork Signal:** National-lab supercomputing tool (note: no top-level LICENSE file detected via API).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Overkill for single-user SSH/Slurm research, useful architectural reference for pilot-job packing.

---

### 3C. Lightweight Physics Parameter-Sweep & Local Simulation Databases (Low-Star Gems)

#### 35. `jic-dtool/dtool`
- **Repo:** `jic-dtool/dtool` — https://github.com/jic-dtool/dtool
- **Stars / Forks / Last Push / License:** 16 ★ / 1 fork / 2026-11-25 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; self-contained immutable dataset bundles (POSIX, S3, Azure, iRODS) with JSON manifest, SHA checksums, and README metadata.
- **Features Touched (#2, #5, #6, #7, #8):** #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Enforces a strict lifecycle boundary (`ProtoDataset` mutable during simulation → `.freeze()` into immutable checksummed `Dataset` with metadata annotations), preventing accidental partial overwrites and simplifying remote archival.
- **Low-Star / Fork Signal:** 16-star John Innes Centre FAIR data management tool.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean `ProtoDataset` → frozen `Dataset` lifecycle abstraction for Feature #7.

#### 36. `simvue-io/python-api`
- **Repo:** `simvue-io/python-api` — https://github.com/simvue-io/python-api
- **Stars / Forks / Last Push / License:** 4 ★ / 1 fork / 2026-12-09 / Apache-2.0
- **Category:** Sweep Dashboard
- **Tech Stack:** Python client (`simvue.toml`) + connectors for MOOSE, OpenFOAM, ReMKiT-1D (plasma physics); connects to Simvue server (proprietary/hosted UI).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Explicitly designed for **physics/CFD/fusion simulations** rather than ML: streams solver residuals, attaches live threshold **alerts** (e.g., abort a diverging PDE/plasma run early if residual spikes or blows up!), and uploads input/output artifacts with tags. Crucially, only the Python client and solver connectors are Apache-2.0 open source—the server/UI is closed-source.
- **Low-Star / Fork Signal:** 4-star open client for a physics-native (UKAEA/fusion) simulation monitor; notable for real-time **numerical-divergence alerting & early-abort hooks**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Borrow its numerical-health alert/abort pattern (residuals & stability triggers); cannot fork the closed UI server.

#### 37. `spencerkclark/xpartition`
- **Repo:** `spencerkclark/xpartition` — https://github.com/spencerkclark/xpartition
- **Stars / Forks / Last Push / License:** 31 ★ / 3 forks / 2026-07-31 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python, `xarray`, Dask, Zarr; designed for concurrent Slurm array jobs (`--array=0-N`).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Solves a notorious HPC physics pain point: letting independent Slurm array tasks write disjoint parameter slices concurrently into one cohesive, lazily-inspectable **Zarr** hypercube without HDF5 parallel-write lock headaches or post-hoc stitching scripts.
- **Low-Star / Fork Signal:** 31-star atmospheric/computational-physics utility.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Ideal storage pattern for parallel Slurm parameter sweeps writing into a unified Zarr store.

#### 38. `quadbio/slurm_sweep`
- **Repo:** `quadbio/slurm_sweep` — https://github.com/quadbio/slurm_sweep
- **Stars / Forks / Last Push / License:** 6 ★ / 2 forks / 2026-12-14 / MIT
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, `simple_slurm`, Weights & Biases sweeps.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Minimal glue launching W&B hyperparameter agents as Slurm array jobs; assumes proprietary W&B cloud scalar optimization rather than local scientific artifacts.
- **Low-Star / Fork Signal:** 6-star niche ML-on-Slurm wrapper.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Tightly coupled to W&B scalar HPO; misses non-scalar physics artifacts and local provenance.

#### 39. `dcfidalgo/slurm_sweeps`
- **Repo:** `dcfidalgo/slurm_sweeps` — https://github.com/dcfidalgo/slurm_sweeps
- **Stars / Forks / Last Push / License:** 3 ★ / 1 fork / 2024-12-09 / MIT
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, Shell; lightweight ASHA implementation over Slurm + PyTorch Lightning DDP.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Built purely for ML early-stopping hyperparameter optimization (ASHA pruning on a single validation loss)—the exact ML assumption rejected in `#1403`.
- **Low-Star / Fork Signal:** 3-star niche ML HPO wrapper (unmaintained since Dec 2024).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Single-scalar ML HPO only.

---

### 3D. Quantum & Superconducting-Circuit Sweep / Lab Ecosystems

#### 40. `toolsforexperiments/plottr`
- **Repo:** `toolsforexperiments/plottr` — https://github.com/toolsforexperiments/plottr
- **Stars / Forks / Last Push / License:** 56 ★ / 63 forks / 2026-12-14 / MIT
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, `qtpy` (PyQt/PySide), `pyqtgraph` flowchart engine, `DDH5` HDF5 & QCoDeS SQLite readers.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Built by superconducting-qubit experimentalists (Pfaff / Yale / Delft lineage) for live inspection of multi-dimensional sweeps (1D spectra, 2D flux/frequency heatmaps, complex IQ traces). Includes `plottr-inspectr` to browse runs by timestamp/tags and interactively slice nD arrays through composable flowchart nodes (filtering, averaging, background subtraction, derivative) in real time.
- **Low-Star / Fork Signal:** 56-star (63 forks!) superconducting-qubit community workhorse actively maintained in Dec 2026.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study `plottr-inspectr` and its composable nD-sweep slicing/post-processing flowchart UX for physics run previews.

#### 41. `toolsforexperiments/labcore`
- **Repo:** `toolsforexperiments/labcore` — https://github.com/toolsforexperiments/labcore
- **Stars / Forks / Last Push / License:** 5 ★ / 24 forks / 2026-12-16 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; algebraic sweep DSL, `DataDict` + `DDH5Writer` structured HDF5 storage, QCoDeS companion.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Developed by Wolfgang Pfaff's superconducting-qubit lab (UIUC). Introduces an extraordinarily clean **sweep algebra** (`+` sequential, `*` zipped, `@` nested product) with `@recording` decorators that automatically stream structured multi-observable records into self-describing `DDH5` HDF5 files (carrying explicit independent vs. dependent axis metadata so viewers know *what to plot against what* automatically!).
- **Low-Star / Fork Signal:** 5-star (24 forks!) ultra-relevant physics-group gem actively pushed in Dec 2026.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit `DataDict`/`DDH5` self-describing axis schema (independent vs. dependent observables) so our harness can auto-render quick physical readouts (#2) without custom plotting boilerplate.

#### 42. `toolsforexperiments/lab-dragon`
- **Repo:** `toolsforexperiments/lab-dragon` — https://github.com/toolsforexperiments/lab-dragon
- **Stars / Forks / Last Push / License:** 1 ★ / 2 forks / 2025-05-12 / MIT
- **Category:** Sweep Dashboard
- **Tech Stack:** Python (Flask/Connexion REST backend), Next.js/JavaScript frontend, Jupyter integration.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #6
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Early-stage open-source Electronic Lab Notebook (ELN) from the same superconducting-qubit group (`toolsforexperiments`), linking narrative lab notes directly to structured experimental datasets and visualizations rather than static screenshots.
- **Low-Star / Fork Signal:** 1-star superconducting-qubit lab internal tool; great proof-of-concept for coupling data records to structured research notebooks.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Early-stage, but confirms the exact physics need to link narrative notes/claims directly to live HDF5 datasets.

#### 43. `microsoft/Qcodes`
- **Repo:** `microsoft/Qcodes` — https://github.com/microsoft/Qcodes
- **Stars / Forks / Last Push / License:** 477 ★ / 372 forks / 2026-12-18 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; SQLite (`DataSet`) + NetCDF/xarray export + full JSON instrument-tree `snapshot` provenance.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Standard quantum-device acquisition framework (Copenhagen/Delft/Sydney/Microsoft). Worth noting for its **immutable full-state `snapshot` dictionary** captured automatically at the start of every sweep and its `InterDependencies` graph declaring exact physical parameter→observable mappings inside each SQLite/xarray dataset.
- **Low-Star / Fork Signal:** Quantum-physics community standard.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Hardware-acquisition focused, but its `InterDependencies` + `snapshot` metadata model is worth borrowing for simulations.

#### 44. `scqubits/scqubits`
- **Repo:** `scqubits/scqubits` — https://github.com/scqubits/scqubits
- **Stars / Forks / Last Push / License:** 288 ★ / 115 forks / 2026-12-17 / BSD-3-Clause
- **Category:** Sweep Dashboard
- **Tech Stack:** Python (NumPy, SciPy, Matplotlib, `h5py`); `ParameterSweep` + `NamedSlotsNdarray` + `HilbertSpace` HDF5 serialization.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Domain-native superconducting-circuit simulator whose `ParameterSweep` class precomputes 1D/2D/nD eigenspectra, dressed-state lookups, dispersive shifts, and matrix elements into HDF5-serializable `NamedSlotsNdarray` objects with built-in spectrum/transition plotters. Shows exactly what real physics sweep outputs look like (multi-band spectra, branch tracking, truncation-cutoff checks—not scalar loss curves).
- **Low-Star / Fork Signal:** Core superconducting-qubit simulation standard (Koch Lab).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Domain library rather than harness, but serves as our concrete benchmark workload for validating Feature #2/#8 sweep tracking & HDF5 preview.

#### 45. `scqubits/qfit`
- **Repo:** `scqubits/qfit` — https://github.com/scqubits/qfit
- **Stars / Forks / Last Push / License:** 34 ★ / 4 forks / 2026-08-23 / BSD-3-Clause
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, PySide6/Qt, Matplotlib; interfaces directly with `scqubits.HilbertSpace` and HDF5/experimental spectroscopy data.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Interactive GUI for extracting superconducting-circuit Hamiltonian parameters by overlaying simulated transition spectra onto 2D spectroscopy heatmaps with live sliders and optimizer loops. Highlights the importance of interactive visual model-vs-data comparison in physics workflows.
- **Low-Star / Fork Signal:** 34-star domain-native interactive physics GUI (Core77 design award honoree).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Domain-specific fitting GUI; instructive UX benchmark for responsive interactive parameter exploration.

#### 46. `qkitgroup/qkit`
- **Repo:** `qkitgroup/qkit` — https://github.com/qkitgroup/qkit
- **Stars / Forks / Last Push / License:** 62 ★ / 52 forks / 2026-11-26 / GPL-2.0
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, `h5py`, PyQt/pyqtgraph (`qviewkit`), Jupyter notebooks.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Quantum measurement suite (KIT Karlsruhe) combining standardized 1D/2D/3D HDF5 dataset storage with a dedicated real-time HDF5 sweep viewer (`qviewkit`) and domain fitting routines (resonator circle fits).
- **Low-Star / Fork Signal:** 62-star physics-group internal open-source suite (GPL-2.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — GPL-2.0 & lab-hardware bound, though `qviewkit` shows concise 1D–3D physics HDF5 UX.

#### 47. `DiCarloLab-Delft/PycQED_py3`
- **Repo:** `DiCarloLab-Delft/PycQED_py3` — https://github.com/DiCarloLab-Delft/PycQED_py3
- **Stars / Forks / Last Push / License:** 76 ★ / 46 forks / 2025-07-31 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python, QCoDeS, OpenQASM, C++/C; timestamped measurement folders (`YYYYMMDD/HHMMSS_<label>/`) with HDF5 + auto-generated PNG/analysis summaries.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Classic cQED framework organizing every measurement/simulation into immutable timestamped folders pairing raw HDF5 data with analysis classes that write fitted observables, error bars, and quick-look PNG plots right alongside the raw file.
- **Low-Star / Fork Signal:** 76-star Delft quantum-lab framework (largely succeeded by `Quantify`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful historical precedent for co-locating raw HDF5 + derived analysis summary + quick-look plot per run.

#### 48. `quantify-os/quantify-core`
- **Repo:** `quantify-os/quantify-core` — https://github.com/quantify-os/quantify-core
- **Stars / Forks / Last Push / License:** 10 ★ / 5 forks / 2025-08-18 / BSD-3-Clause
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, QCoDeS, `xarray`/NetCDF4 (`TUID` timestamped run IDs), `PlotMonitor_pyqt` + `Analysis` classes.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Introduces clean `TUID` (`YYYYMMDD-HHMMSS-mmm-xxxxxx`) run IDs, `xarray` datasets with physical units/coordinates, and standardized `BaseAnalysis` pipelines that emit figures + JSON quantities of interest per run. **Important 2025–2026 status:** README explicitly marks `quantify-core` **EOL/archived**, merged into unified GitLab `gitlab.com/quantify-os/quantify`.
- **Low-Star / Fork Signal:** GitHub mirror is EOL (check GitLab `quantify-os/quantify` if needed).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — EOL repo; concepts (`TUID`, `xarray` coords + standardized `quantities_of_interest.json`) already captured.

---

### 3E. Legacy / General ML-Oriented Trackers Evaluated for Physics Fit

#### 49. `IDSIA/sacred`
- **Repo:** `IDSIA/sacred` — https://github.com/IDSIA/sacred
- **Stars / Forks / Last Push / License:** 4,383 ★ / 396 forks / 2025-10-22 / MIT
- **Category:** Scientific Provenance
- **Tech Stack:** Python; pluggable Observers (MongoDB, SQL, FileStorage, TinyDB), automatic seed/config/Git capture.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Clean `FileStorageObserver` and automatic config-ingredient injection, but no native HDF5/Zarr array handling, no Slurm/remote sync lifecycle, no multi-case coverage cards, and slow maintenance (last push Oct 2025).
- **Low-Star / Fork Signal:** Classic academic tracker.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Outdated compared to `sillon`, `bamboost`, `signac`, and `trackio`.

#### 50. `vivekratnavel/omniboard`
- **Repo:** `vivekratnavel/omniboard` — https://github.com/vivekratnavel/omniboard
- **Stars / Forks / Last Push / License:** 550 ★ / 42 forks / 2023-02-01 / MIT
- **Category:** Sweep Dashboard
- **Tech Stack:** JavaScript, React, Node.js/Express, Bootstrap, MongoDB.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Tabular Sacred/MongoDB run viewer with scalar metric plots and basic file downloads; requires MongoDB ≥4.0 and has been completely stagnant since Feb 2023.
- **Low-Star / Fork Signal:** Unmaintained companion UI.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Stale (2023) and MongoDB-bound.

#### 51. `guildai/guildai`
- **Repo:** `guildai/guildai` — https://github.com/guildai/guildai
- **Stars / Forks / Last Push / License:** 914 ★ / 94 forks / 2025-04-29 / Apache-2.0
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, Vue/JS UI, filesystem run directories with `guild.yml` operation specs.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Clever zero-code-modification script wrapping (captures CLI flags, stdout scalar regexes, and copies output files into isolated run directories with remote archive/delete support), but its UI and diffing remain centered on ML scalar comparison tables and activity slowed in early 2025.
- **Low-Star / Fork Signal:** Former popular local-first ML runner.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Slowing maintenance and ML-scalar table assumptions.

#### 52. `glotzerlab/signac-flow`
- **Repo:** `glotzerlab/signac-flow` — https://github.com/glotzerlab/signac-flow
- **Stars / Forks / Last Push / License:** 49 ★ / 38 forks / 2026-07-09 / BSD-3-Clause (**ARCHIVED**)
- **Category:** Scientific Provenance
- **Tech Stack:** Python, Jinja2, Shell; pre/post-condition operation graphs over `signac` workspaces.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Historically defined the gold-standard `@FlowProject.pre`/`@FlowProject.post` condition-driven HPC workflow model for physics statepoints, but is now **officially archived** with an explicit banner directing users to **`glotzerlab/row`**.
- **Low-Star / Fork Signal:** Officially archived in 2026 (notable fork `admdev8/signac-flow` ★2 is dormant since 2023).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Audit its official Rust successor `glotzerlab/row` instead.

---
## 4. Detailed Entries — Category 2: Open-Source Experiment Tracking UIs & Multimodal / Scientific Data Viewers

### 4A. Open-Source Experiment Trackers (Evaluated Against `OpenResearch#1403`)

#### 53. `gradio-app/trackio`
- **Repo:** `gradio-app/trackio` — https://github.com/gradio-app/trackio
- **Stars / Forks / Last Push / License:** 1,833 ★ / 177 forks / 2026-12-10 / MIT
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, Svelte/JS/CSS frontend, SQLite local store with Parquet freezing, CLI + optional Hugging Face Spaces sync.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Although API-compatible with `wandb` (`import trackio as wandb`) and initially aimed at ML metrics/media, **Trackio is built explicitly for both humans and AI agents**: zero-account local SQLite logging handles high-concurrency parallel sweeps, freezes cleanly to **Parquet** for archival, and exposes a clean **CLI/SQL query interface** so an AI research agent can inspect experiment tables and logs without scraping a web UI. Needs extension for multi-dimensional HDF5/Zarr artifacts and non-scalar physics health cards, making its storage/CLI design a top borrow target.
- **Low-Star / Fork Signal:** Rapidly rising 2025–2026 Hugging Face local-first tracker with clean Svelte UI.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its local SQLite→Parquet schema, Svelte dashboard, and agent-facing CLI/SQL query API.

#### 54. `aimhubio/aim`
- **Repo:** `aimhubio/aim` — https://github.com/aimhubio/aim
- **Stars / Forks / Last Push / License:** 6,308 ★ / 417 forks / 2026-11-07 / Apache-2.0
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, Cython, React/JS UI, embedded RocksDB high-throughput storage, custom Pythonic query language (`AimQL`).
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Strongest open-source UI for comparing **thousands of runs** via flexible Pythonic queries (`run.hparams.N_cut >= 80 and run.hparams.regime == "fluxonium"`), grouping/coloring by arbitrary parameter keys, and logging images/figures/distributions/audios alongside scalars—escaping Git-branch trees. However, it still lacks native HDF5/Zarr array inspection, remote Slurm artifact sync, or physical convergence pass/warn gates, and its UI is oriented around ML step-indexed line charts.
- **Low-Star / Fork Signal:** High-performance self-hosted TensorBoard replacement (notable corporate fork `lmco/aim` ★5 is stale since Dec 2024).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study `AimQL` grouping/filtering UX and RocksDB indexing for high-cardinality parameter sweeps.

#### 55. `SwanHubX/SwanLab`
- **Repo:** `SwanHubX/SwanLab` — https://github.com/SwanHubX/SwanLab
- **Stars / Forks / Last Push / License:** 4,469 ★ / 243 forks / 2026-12-18 / Apache-2.0
- **Category:** Sweep Dashboard
- **Tech Stack:** Python SDK + Go/Web self-hosted backend, modern W&B-like UI supporting ECharts custom plots, 3D point clouds, images, audio, and TensorBoard sync.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Cleaner modern UI than Aim/MLflow and supports **custom ECharts JSON plots** (which can render arbitrary physics 1D/2D observable curves, phase boundaries, or spectra rather than only `metric vs. step`), plus offline local logging with optional sync. Still lacks HDF5/NPZ binary data inspection, logical knowledge-graph links, and HPC/Slurm selective artifact sync.
- **Low-Star / Fork Signal:** Fast-growing open-source modern W&B alternative (actively pushed Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its custom ECharts chart-logging protocol and clean self-hosted run-card UX.

#### 56. `mlflow/mlflow`
- **Repo:** `mlflow/mlflow` — https://github.com/mlflow/mlflow
- **Stars / Forks / Last Push / License:** 29,296 ★ / 6,759 forks / 2026-12-19 / Apache-2.0
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, TypeScript/React UI, SQLite/PostgreSQL/MySQL backend + S3/filesystem artifact store.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Supports arbitrary file artifacts and parameter tables, and added strong LLM-agent tracing in 2025–2026. However, for exploratory physics it embodies the classic MLOps friction: heavy server/registry mental model, flat run tables with scalar-comparison bias, no native HDF5/NPZ/Zarr previewing, no convergence-contract UI, and no SSH/Slurm artifact pull-back.
- **Low-Star / Fork Signal:** Industry heavyweight.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Too heavy and MLOps/LLMOps-centric for computational physics sweeps; `trackio` + `sillon`/`bamboost` are far better fits.

#### 57. `clearml/clearml`
- **Repo:** `clearml/clearml` — https://github.com/clearml/clearml
- **Stars / Forks / Last Push / License:** 6,982 ★ / 824 forks / 2026-12-15 / Apache-2.0
- **Category:** Sweep Dashboard
- **Tech Stack:** Python SDK + `clearml-server` (MongoDB, Elasticsearch, Redis, Angular UI) + `clearml-agent` workers.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Captures Plotly interactive plots, Git diffs, environment packages, and versioned datasets automatically, and supports remote agent queues. However, self-hosting requires a multi-database enterprise stack (Mongo + Elastic + Redis) poorly suited to single-researcher local+Slurm physics workflows.
- **Low-Star / Fork Signal:** Full enterprise MLOps suite.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Disproportionate infrastructure footprint for a local-first + SSH/Slurm research harness.

#### 58. `lmco/aim`
- **Repo:** `lmco/aim` — https://github.com/lmco/aim
- **Stars / Forks / Last Push / License:** 5 ★ / 3 forks / 2024-12-13 / Apache-2.0 (**FORK** of `aimhubio/aim`)
- **Category:** Sweep Dashboard
- **Tech Stack:** Python, Cython, JavaScript (Lockheed Martin fork of Aim).
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Institutional fork of Aim with minor internal packaging tweaks, trailing upstream `aimhubio/aim` by nearly two years.
- **Low-Star / Fork Signal:** Audited fork of `aimhubio/aim` — confirmed no major physics-specific UI divergences.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Stale relative to upstream `aimhubio/aim`.

---

### 4B. Multimodal Time-Series, Reactive Notebook & Publishing Engines

#### 59. `marimo-team/marimo`
- **Repo:** `marimo-team/marimo` — https://github.com/marimo-team/marimo
- **Stars / Forks / Last Push / License:** 24,012 ★ / 1,480 forks / 2026-12-18 / Apache-2.0
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** Python backend + TypeScript/React frontend; pure-`.py` reactive DAG notebooks, embedded DuckDB SQL cells, interactive UI widgets, built-in MCP client/server support, WebAssembly export.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #6, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Game-changer for computational physics analysis and workspace hygiene (#7): unlike JSON `.ipynb` files with stale hidden execution state, Marimo notebooks are **pure Git-diffable Python files** that form a **reactive dependency DAG**—change a cutoff `N_cut`, slider, or HDF5 sweep path and every downstream observable plot, convergence residual table, and LaTeX readout updates deterministically. Runs identically as a CLI script on Slurm, an interactive notebook, or a read-only sweep dashboard app!
- **Low-Star / Fork Signal:** Dominant modern Python scientific notebook platform (2025–2026).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Study its reactive DAG runtime, pure-`.py` serialization, and AI/MCP integration for Feature #5 and interactive sweep exploration (#2).

#### 60. `rerun-io/rerun`
- **Repo:** `rerun-io/rerun` — https://github.com/rerun-io/rerun
- **Stars / Forks / Last Push / License:** 12,025 ★ / 946 forks / 2026-12-18 / Apache-2.0 (dual MIT/Apache-2.0)
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** Rust (`egui`/WebGPU viewer + Rerun DB + Arrow/RRD binary recordings), Python & C++ SDKs, embeddable WebAssembly/React viewer (`@rerun-io/web-viewer`).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Built for high-throughput **multimodal scientific & spatial time-series** (scalars, 2D/3D fields, tensors, trajectories, meshes, text logs, images) indexed along arbitrary *multiple timelines* (e.g., physical time `t`, flux `phi_ext`, truncation cutoff `N_cut`, solver iteration `iter` simultaneously!). Embeddable in web/Electron/VS Code webviews via WASM and queryable via Apache Arrow/DataFusion.
- **Low-Star / Fork Signal:** Mainstream Rust visualization powerhouse with huge untapped leverage for physics simulation readouts.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit `@rerun-io/web-viewer` embedding and multi-timeline tensor/scalar blueprint APIs for rich non-scalar run readouts (#2/#5).

#### 61. `quarto-dev/quarto-cli`
- **Repo:** `quarto-dev/quarto-cli` — https://github.com/quarto-dev/quarto-cli
- **Stars / Forks / Last Push / License:** 6,284 ★ / 502 forks / 2026-12-18 / MIT
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** TypeScript/Deno, Lua filters, Pandoc, LaTeX/Typst/HTML/RevealJS renderers, Jupyter/Knitr/Observable engines.
- **Features Touched (#2, #5, #6, #7, #8):** #5, #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Bridges exploratory notebooks/scripts to publication-grade LaTeX/PDF/HTML manuscripts with cross-referenced equations, citations (BibTeX/Zotero), and executable figure chunks—pairs directly with `calkit` for paper-to-simulation lineage.
- **Low-Star / Fork Signal:** Standard scientific technical publishing engine.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful export/publishing target for Feature #8, not a core runtime to fork.

#### 62. `holoviz/panel`
- **Repo:** `holoviz/panel` — https://github.com/holoviz/panel
- **Stars / Forks / Last Push / License:** 5,847 ★ / 701 forks / 2026-12-19 / BSD-3-Clause
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** Python, Bokeh, TypeScript/JS; interoperates with HoloViews, Datashader, Matplotlib, Plotly, PyVista, `xarray`.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Unlike Streamlit (which reruns the whole script on every click), Panel binds ordinary Python scientific objects (`xarray`, `adaptive` learners, heavy HDF5 slices via Datashader) directly to reactive widgets without re-loading multi-GB arrays.
- **Low-Star / Fork Signal:** Mature scientific-Python dashboard framework.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great fallback for custom Python-side sweep apps, though `marimo` + `h5web` cover most needs more cleanly.

#### 63. `napari/napari`
- **Repo:** `napari/napari` — https://github.com/napari/napari
- **Stars / Forks / Last Push / License:** 2,835 ★ / 592 forks / 2026-12-17 / BSD-3-Clause
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** Python, Qt, VisPy (OpenGL), NumPy/Dask/Zarr lazy slicing.
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Interactive GPU-accelerated multi-dimensional (nD) array/field/volume viewer supporting out-of-core Dask/Zarr slices with dimension sliders—handy for 3D/4D PDE fields or multi-parameter spectrogram cubes, though desktop-Qt bound (cannot embed in webviews).
- **Low-Star / Fork Signal:** Standard scientific nD image/array desktop viewer.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Desktop Qt only; prefer web-embeddable `h5web` / `rerun` / `vizarr` for harness UI integration.

---

### 4C. HDF5 / Zarr / NPZ / Scientific Array Viewers (Web, VS Code, Desktop)

#### 64. `silx-kit/h5web`
- **Repo:** `silx-kit/h5web` — https://github.com/silx-kit/h5web
- **Stars / Forks / Last Push / License:** 269 ★ / 35 forks / 2026-12-17 / MIT
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** TypeScript, React, `react-three-fiber` (WebGL), `@h5web/lib` + `@h5web/app` + `@h5web/h5wasm` (WebAssembly HDF5 reader) + `h5grove` Python server provider.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** **Best-in-class embeddable scientific array viewer on GitHub.** Developed at ESRF (European Synchrotron Radiation Facility), `@h5web/app` renders full hierarchical HDF5/NeXus/NetCDF/Zarr trees, metadata attributes, 1D line plots (with log scales, error bars, complex magnitude/phase!), 2D heatmaps (with colormaps, domain histograms, slice profiles), and nD hypercube slicing directly in React/WebGL—either **100% client-side via `h5wasm`** or streaming slices from a remote Python `h5grove` backend without downloading multi-GB files!
- **Low-Star / Fork Signal:** 269-star physics-facility gem (ESRF) under MIT; immediately embeddable in Electron, Tauri, Web, JupyterLab, or VS Code.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit `@h5web/app` + `h5grove` remote-slice provider for zero-download remote HDF5 inspection (#2/#5).

#### 65. `silx-kit/vscode-h5web`
- **Repo:** `silx-kit/vscode-h5web` — https://github.com/silx-kit/vscode-h5web
- **Stars / Forks / Last Push / License:** 54 ★ / 7 forks / 2026-12-17 / MIT
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** TypeScript, VS Code Custom Editor API, `@h5web/app` + `H5WasmProvider`.
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Opens `.h5`, `.hdf5`, `.nx`, `.nc` files directly inside VS Code/Cursor/VSCodium (including over Remote-SSH!) with full interactive tree, attributes, 1D/2D WebGL plots, and slicing.
- **Low-Star / Fork Signal:** 54-star official ESRF VS Code extension.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Reference implementation of embedding `h5web` inside a VS Code Custom Editor webview.

#### 66. `etienneschalk/scientific-data-viewer`
- **Repo:** `etienneschalk/scientific-data-viewer` — https://github.com/etienneschalk/scientific-data-viewer
- **Stars / Forks / Last Push / License:** 27 ★ / 0 forks / 2026-12-18 / MIT
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** Python (`xarray` backend), TypeScript/VS Code & OpenVSX extension.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Covers formats `vscode-h5web` misses—**Zarr, NetCDF, HDF5, GRIB, Kerchunk, GeoTIFF**—with `xarray`-aware coordinate/dimension inspection and **1-click faceted multi-parameter plotting** directly inside VS Code/Cursor/VSCodium.
- **Low-Star / Fork Signal:** 27-star actively shipped (v0.14.0 Dec 2026) OpenVSX scientific gem.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its Python-`xarray`-to-VS-Code-webview bridge for unified HDF5 + Zarr + coordinate-aware plotting.

#### 67. `silx-kit/myhdf5`
- **Repo:** `silx-kit/myhdf5` — https://github.com/silx-kit/myhdf5
- **Stars / Forks / Last Push / License:** 34 ★ / 12 forks / 2026-12-17 / MIT
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** TypeScript, React, `@h5web/app`, `h5wasm` (browser-only standalone web app).
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Minimal standalone web shell wrapping `h5web` + `h5wasm` to inspect local or URL-hosted HDF5 files straight in the browser with zero server.
- **Low-Star / Fork Signal:** 34-star clean boilerplate for standalone web/Tauri embedding of `h5web`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean reference wiring for `h5web` in a standalone app.

#### 68. `silx-kit/jupyterlab-h5web`
- **Repo:** `silx-kit/jupyterlab-h5web` — https://github.com/silx-kit/jupyterlab-h5web
- **Stars / Forks / Last Push / License:** 91 ★ / 11 forks / 2026-10-21 / MIT
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** TypeScript, Python (`h5grove`), JupyterLab 4 extension.
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Connects `@h5web/app` to a Python server-side `h5grove` backend so JupyterLab users on HPC login nodes can browse 50 GB HDF5 simulation outputs interactively without transferring the whole file to the browser.
- **Low-Star / Fork Signal:** 91-star ESRF extension demonstrating server-side `h5grove` slicing.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for the `h5grove` backend architecture.

#### 69. `source-cooperative/zarr-viewer`
- **Repo:** `source-cooperative/zarr-viewer` — https://github.com/source-cooperative/zarr-viewer
- **Stars / Forks / Last Push / License:** 23 ★ / 4 forks / 2026-12-07 / Apache-2.0
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** TypeScript, MapLibre, deck.gl, `zarrita`, Icechunk; browser-only Zarr v2/v3 viewer.
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Notable for its **capability-profile dispatch** architecture (automatically choosing scalar grid, composite, or pyramid render paths from Zarr metadata without per-dataset config) and support for `Icechunk` versioned tensor stores.
- **Low-Star / Fork Signal:** 23-star modern 2026 TypeScript Zarr v3 / Icechunk viewer.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Study its profile-based renderer dispatch if adopting Zarr/Icechunk for large sweeps.

#### 70. `hms-dbmi/vizarr`
- **Repo:** `hms-dbmi/vizarr` — https://github.com/hms-dbmi/vizarr
- **Stars / Forks / Last Push / License:** 201 ★ / 45 forks / 2026-06-22 / MIT
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** TypeScript, Viv/WebGL, Python notebook widget; client-side multiscale Zarr viewer.
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Minimal GPU-accelerated browser/notebook renderer for large chunked Zarr arrays without server-side rendering.
- **Low-Star / Fork Signal:** Clean Harvard Medical School scientific WebGL Zarr viewer.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Specialized for imaging/OME-Zarr; `h5web` + `scientific-data-viewer` cover general physics arrays better.

#### 71. `LiukDiihMieu/npyquick`
- **Repo:** `LiukDiihMieu/npyquick` — https://github.com/LiukDiihMieu/npyquick
- **Stars / Forks / Last Push / License:** 3 ★ / 0 forks / 2026-12-16 / GPL-3.0
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** Python, PySide6 (Qt), Matplotlib, NumPy; cross-platform desktop binary.
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Specifically fills the `.npy`/`.npz` preview gap (surprisingly few viewers handle NumPy archives cleanly!): provides instant key browser, 1D line plot, 2D heatmap, histogram, and numeric table views for `.npz` simulation dumps.
- **Low-Star / Fork Signal:** 3-star brand-new Dec 2026 indie desktop gem (note GPL-3.0 license).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — GPL-3.0 Qt app, but shows the exact compact multi-view spec (line/heatmap/hist/table) a harness's `.npz` previewer needs.

#### 72. `loenard97/hdf5-viewer`
- **Repo:** `loenard97/hdf5-viewer` — https://github.com/loenard97/hdf5-viewer
- **Stars / Forks / Last Push / License:** 74 ★ / 11 forks / 2025-11-07 / GPL-3.0
- **Category:** Multimodal/Data Viewer
- **Tech Stack:** Python, PyQt6, `h5py`; standalone desktop viewer supporting drag-and-drop and NAS paths.
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Simple local desktop alternative to Java HDFView for inspecting HDF5 groups, plots, and exporting CSVs.
- **Low-Star / Fork Signal:** 74-star indie desktop utility (GPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Inferior to embeddable MIT-licensed `silx-kit/h5web`.

---

## 5. Detailed Entries — Category 3: HPC / Slurm / SSH Job Trackers & Remote Artifact Sync Tools

### 5A. HPC Web Portals & Slurm Web Dashboards

#### 73. `ksterx/srunx`
- **Repo:** `ksterx/srunx` — https://github.com/ksterx/srunx
- **Stars / Forks / Last Push / License:** 23 ★ / 4 forks / 2026-12-11 / Apache-2.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python 3.12+ (FastAPI), TypeScript/CSS/HTML web dashboard, CLI, Python API, YAML workflow DAGs, **built-in MCP support**, Pyxis/Apptainer/Singularity container bindings.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Remarkable unified local-or-SSH Slurm control plane (`--cluster <name>` uses identical verbs locally and remotely over SSH—no manual shell-in!), combining auto-rsync of project code, multi-step YAML dependency graphs, artifact retrieval, Slack notifications, browser dashboard, and MCP tool exposure in one Apache-2.0 repo.
- **Low-Star / Fork Signal:** 23-star late-2026 all-in-one gem spanning Category 3 AND Category 4!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit how it unifies SSH remote execution, YAML sweep DAGs, web dashboard, artifact pullback, and MCP in one cohesive Python+TS codebase.

#### 74. `ju-pixel/clusterpilot`
- **Repo:** `ju-pixel/clusterpilot` — https://github.com/ju-pixel/clusterpilot
- **Stars / Forks / Last Push / License:** 4 ★ / 0 forks / 2026-09-08 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, Textual TUI, JS/HTML/CSS web view, `rsync` + SSH `ControlMaster` multiplexing, background polling daemon.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** **Built explicitly by a computational physics PhD student** for the exact local → cluster → local research loop: (1) AI generates cluster-aware `sbatch` scripts, (2) `rsync` uploads code/inputs over an existing SSH ControlMaster socket (MFA-friendly!), (3) a lightweight background daemon polls `squeue` every 5 minutes without holding persistent SSH sockets open, (4) push notifications fire on completion/failure, and outputs sync back locally.
- **Low-Star / Fork Signal:** 4-star computational-physics indie gem matching `#1403` section 3 almost 1-for-1.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its SSH ControlMaster + non-blocking poll daemon + `rsync` artifact-return architecture.

#### 75. `rackslab/Slurm-web`
- **Repo:** `rackslab/Slurm-web` — https://github.com/rackslab/Slurm-web
- **Stars / Forks / Last Push / License:** 626 ★ / 128 forks / 2026-12-17 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python (Flask/gateway + agent daemon), Vue 3 + TypeScript frontend, Redis caching layer, `slurmrestd` REST API, Prometheus/RacksDB integration.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Most mature open-source web interface for Slurm HPC/AI clusters: separates a multi-cluster **gateway** from per-cluster **agents** with Redis response caching (protecting `slurmctld`), renders real-time resource/queue/node/job views and `sdiag` scheduler telemetry. Admin-installed rather than zero-install SSH, so best studied for its gateway/caching/UI design.
- **Low-Star / Fork Signal:** Production-grade HPC web UI (actively pushed Dec 2026); forked to `blairjj/LSF-web` for IBM LSF.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its gateway/caching architecture and clean Vue/TS job-status & cluster-topology visualizations.

#### 76. `thediymaker/slurm-node-dashboard`
- **Repo:** `thediymaker/slurm-node-dashboard` — https://github.com/thediymaker/slurm-node-dashboard
- **Stars / Forks / Last Push / License:** 85 ★ / 17 forks / 2026-10-26 / GPL-3.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** TypeScript, Next.js, `slurmrestd`, optional Prometheus metrics, built-in configurable AI HPC assistant with cluster tool-calling.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Modern Next.js Slurm dashboard combining live rack/partition/node/job views, software-module listings, historical analytics, and an embedded **Slurm AI assistant** that calls cluster inspection tools from the UI.
- **Low-Star / Fork Signal:** 85-star modern Next.js + AI HPC dashboard (GPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its TypeScript/Next.js node-card UI and built-in cluster tool-calling assistant pattern (note GPL-3.0).

#### 77. `OSC/ondemand`
- **Repo:** `OSC/ondemand` — https://github.com/OSC/ondemand
- **Stars / Forks / Last Push / License:** 551 ★ / 212 forks / 2026-12-17 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Ruby on Rails, JavaScript/HTML/SCSS, NGINX per-user Pun (Per-User NGINX) architecture, Slurm/PBS/LSF adapters.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** NSF-funded institutional web portal deployed at hundreds of universities: provides browser file manager, interactive Jupyter/VS Code/ParaView compute-node sessions, job composer, and project views running strictly under the authenticated Unix user. Requires sysadmin deployment (see `Sweet-and-Fizzy/ood-api` in Cat 4 for bridging agents into existing campus OOD portals!).
- **Low-Star / Fork Signal:** Dominant university HPC portal standard.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Institutional server platform, not user-installable; study via `ood-api` for campus cluster integration.

#### 78. `Dando18/slurm-dashboard`
- **Repo:** `Dando18/slurm-dashboard` — https://github.com/Dando18/slurm-dashboard
- **Stars / Forks / Last Push / License:** 29 ★ / 5 forks / 2026-07-20 / Apache-2.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** TypeScript, Python helper scripts, VS Code TreeView API.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Native VS Code sidebar extension exposing **Job Queue** (inspect/cancel/resubmit) and **Job Scripts** (auto-detect `.sbatch`/`.sh` files and submit directly from Remote-SSH VS Code). Directly validates the "Compose on VS Code" HPC UX path.
- **Low-Star / Fork Signal:** 29-star VS Code Slurm extension (Apache-2.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Lightweight VS Code sidebar reference if we pursue a VS Code-based harness.

#### 79. `paulgavrikov/slurmmanager`
- **Repo:** `paulgavrikov/slurmmanager` — https://github.com/paulgavrikov/slurmmanager
- **Stars / Forks / Last Push / License:** 14 ★ / 0 forks / 2026-05-20 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** JavaScript/Node.js, HTML/CSS; direct SSH polling (`sinfo`/`squeue`/`sacct`/`sbatch`), built-in script editor & stdout/stderr log viewer.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Zero-cluster-install local web dashboard over SSH with submission templates (GPU/MPI/Array) and job log inspection. Author explicitly flags in README that it lacks caching and uses raw SSH polling (warning against heavy deployment).
- **Low-Star / Fork Signal:** 14-star indie zero-install SSH web UI.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Nice UX prototype for zero-install SSH web dashboards; heed its own caching warning.

#### 80. `zhangdoudou/slurmboard`
- **Repo:** `zhangdoudou/slurmboard` — https://github.com/zhangdoudou/slurmboard
- **Stars / Forks / Last Push / License:** 7 ★ / 2 forks / 2026-11-14 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Single-file Python 3 stdlib HTTP server + embedded HTML/JS, Shell/Swift macOS helper; runs over SSH tunnel.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Zero-dependency three-column web monitor (cluster summary, partition/GPU-type idle bars, personal job history) launchable in seconds on any locked-down login node where `pip` is unavailable.
- **Low-Star / Fork Signal:** 7-star zero-dependency login-node gem.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clever single-file stdlib deployment trick for air-gapped/restricted HPC login nodes.

#### 81. `TengdaHan/slurm_web`
- **Repo:** `TengdaHan/slurm_web` — https://github.com/TengdaHan/slurm_web
- **Stars / Forks / Last Push / License:** 39 ★ / 10 forks / 2023-04-06 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, static HTML; periodic `sinfo`/`squeue` parser (Oxford VGG internal monitor).
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Minimal group resource leaderboard page; unmaintained since April 2023.
- **Low-Star / Fork Signal:** Historical academic group script.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Stale (2023) and superseded by `Slurm-web`, `slurmtop`, and `zhangdoudou/slurmboard`.

#### 82. `blairjj/LSF-web`
- **Repo:** `blairjj/LSF-web` — https://github.com/blairjj/LSF-web
- **Stars / Forks / Last Push / License:** 0 ★ / 0 forks / 2026-11-27 / MIT (**FORK** of `rackslab/Slurm-web`)
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, Vue/TypeScript (port of `Slurm-web` to IBM Spectrum LSF).
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Demonstrates `Slurm-web`'s architecture can be adapted to non-Slurm schedulers (LSF), though nascent (★0).
- **Low-Star / Fork Signal:** Active Nov 2026 scheduler-port fork of `Slurm-web`.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — LSF-specific fork; audit upstream `rackslab/Slurm-web` instead.

---

### 5B. Modern Slurm TUIs & Multi-Cluster SSH Monitors

#### 83. `Yuanpeng-Li/runfleet`
- **Repo:** `Yuanpeng-Li/runfleet` — https://github.com/Yuanpeng-Li/runfleet
- **Stars / Forks / Last Push / License:** 7 ★ / 4 forks / 2026-12-14 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, Textual TUI (+ web/CSS assets); polls multiple Slurm clusters AND standalone SSH GPU workstations via user's existing `~/.ssh/config` with zero remote install.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Directly targets researchers juggling multiple university clusters + lab GPU servers: unifies `squeue`, `sacct`, `nvidia-smi`, live log tailing, and **automated failure-cause extraction** into one local keyboard-driven view with zero server-side deployment.
- **Low-Star / Fork Signal:** 7-star Dec 2026 multi-cluster SSH gem.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its zero-install multi-host SSH poller and automated Slurm failure-cause diagnostics.

#### 84. `karimknaebel/turm`
- **Repo:** `karimknaebel/turm` — https://github.com/karimknaebel/turm
- **Stars / Forks / Last Push / License:** 522 ★ / 38 forks / 2026-11-09 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Rust (`ratatui`/`tui-rs`), single binary (PyPI, crates.io, conda-forge); wraps native `squeue` flags.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** De-facto standard Rust Slurm TUI: drop-in `squeue` flag compatibility, split-pane stdout/stderr log preview, instant cancel/sort/filter, minimal scheduler load.
- **Low-Star / Fork Signal:** Most popular Slurm TUI (active extended fork `YohannPerron/turmy` ★3 adds extra branch features).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Clean Rust reference for low-overhead `squeue` polling & live split-pane Slurm log viewing.

#### 85. `YohannPerron/turmy`
- **Repo:** `YohannPerron/turmy` — https://github.com/YohannPerron/turmy
- **Stars / Forks / Last Push / License:** 3 ★ / 0 forks / 2026-11-26 / MIT (**FORK** of `karimknaebel/turm`)
- **Category:** HPC/Slurm UI
- **Tech Stack:** Rust, Shell, Python (actively maintained extension fork of `turm`).
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Extends `turm` with community enhancements not yet merged upstream (pushed Nov 2026).
- **Low-Star / Fork Signal:** Most active starred fork of `karimknaebel/turm`.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Check fork diff alongside `turm`.

#### 86. `wjwei-handsome/Slurmer`
- **Repo:** `wjwei-handsome/Slurmer` — https://github.com/wjwei-handsome/Slurmer
- **Stars / Forks / Last Push / License:** 110 ★ / 13 forks / 2026-11-25 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Rust (`ratatui`); regex filtering, customizable columns, CPU/memory/walltime efficiency metrics, log viewer.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Goes beyond basic `squeue` tables by surfacing **per-job CPU/memory/walltime efficiency** vs. allocation alongside regex filtering—critical for spotting stalled physics solvers or bloated memory requests in large parameter sweeps.
- **Low-Star / Fork Signal:** 110-star rapidly growing Rust TUI.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its efficiency-metric extraction from Slurm accounting (`seff`/`sacct`) for run-card health badges.

#### 87. `Sean-Hawks/slurmtop`
- **Repo:** `Sean-Hawks/slurmtop` — https://github.com/Sean-Hawks/slurmtop
- **Stars / Forks / Last Push / License:** 24 ★ / 0 forks / 2026-09-26 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Single-file Python 3.8+ stdlib only; renders both terminal UI AND browser view + reports over plain SSH (NVIDIA/AMD/Apple Silicon; Slurm optional).
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Zero-dependency lab-fleet monitor showing per-node CPU/RAM/disk/GPU utilization and Slurm queues across heterogeneous Linux/macOS machines over plain SSH—no remote daemon or DB.
- **Low-Star / Fork Signal:** 24-star ultra-clean zero-dep Python gem.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Neat stdlib-only SSH telemetry pattern.

#### 88. `mil-ad/stui`
- **Repo:** `mil-ad/stui` — https://github.com/mil-ad/stui
- **Stars / Forks / Last Push / License:** 104 ★ / 13 forks / 2026-02-15 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python (`urwid`); supports both local and `--ssh REMOTE_HOST` operation.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Classic terminal Slurm dashboard supporting remote `--ssh` attachment, filtering, cancel, and job modification.
- **Low-Star / Fork Signal:** 104-star Python TUI.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Older `urwid` stack; `runfleet`, `Slurmer`, and `SlurmTUI` are more modern.

#### 89. `Antvirf/stui`
- **Repo:** `Antvirf/stui` — https://github.com/Antvirf/stui
- **Stars / Forks / Last Push / License:** 24 ★ / 0 forks / 2026-11-09 / GPL-3.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** Go (`tview`); k9s-inspired keyboard-first Slurm TUI (`scontrol`/`scancel`/regex search/multi-select).
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Brings `k9s`-style rapid keyboard navigation and multi-select bulk actions to Slurm nodes and job queues.
- **Low-Star / Fork Signal:** 24-star Go TUI (GPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean k9s-style UX inspiration.

#### 90. `WissamAntoun/SlurmTUI`
- **Repo:** `WissamAntoun/SlurmTUI` — https://github.com/WissamAntoun/SlurmTUI
- **Stars / Forks / Last Push / License:** 17 ★ / 3 forks / 2026-11-29 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python (`Textual` + `Rich`); consumes Slurm ≥21.08 `--json` output and Slurm ≥24.05 `sacct` JSON history.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Uses native Slurm `--json` structured output (much less brittle than regex-parsing `squeue` columns!), with one-key shortcuts to tail stdout/stderr, SSH into compute nodes, and browse historical jobs.
- **Low-Star / Fork Signal:** 17-star modern Textual TUI leveraging Slurm JSON output.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean reference for parsing modern Slurm `--json` schemas reliably.

#### 91. `RobinU434/LazySlurm`
- **Repo:** `RobinU434/LazySlurm` — https://github.com/RobinU434/LazySlurm
- **Stars / Forks / Last Push / License:** 16 ★ / 2 forks / 2026-08-30 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python (`Textual`); `htop`/`lazygit`-inspired Slurm terminal monitor.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Clean live queue & resource monitor for terminal users; no artifact sync or parameter indexing.
- **Low-Star / Fork Signal:** 16-star indie TUI.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Terminal monitoring only.

#### 92. `22cav/slurm-term`
- **Repo:** `22cav/slurm-term` — https://github.com/22cav/slurm-term
- **Stars / Forks / Last Push / License:** 9 ★ / 0 forks / 2026-09-26 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Rust single static binary; live queue + **interactive `sbatch` composer** with form/preview + validation + job history.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Notable among TUIs for combining queue monitoring with an interactive form-validated batch-script composer and bulk hold/release/cancel controls.
- **Low-Star / Fork Signal:** 9-star Rust TUI gem.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Nice interactive Slurm parameter validation UX.

#### 93. `EBI-Metagenomics/slurpy`
- **Repo:** `EBI-Metagenomics/slurpy` — https://github.com/EBI-Metagenomics/slurpy
- **Stars / Forks / Last Push / License:** 10 ★ / 6 forks / 2025-09-01 / Apache-2.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, Pydantic models, async/sync HTTP client + TUI for `slurmrestd` (v0.0.40–v0.0.42) with JWT auth.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Typed Pydantic client for Slurm's official REST API—handy whenever a cluster exposes `slurmrestd` instead of SSH CLI scraping.
- **Low-Star / Fork Signal:** 10-star EMBL-EBI typed Slurm REST client.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful Pydantic `slurmrestd` schemas if targeting REST-enabled clusters.

#### 94. `NordicHPC/jobgraph`
- **Repo:** `NordicHPC/jobgraph` — https://github.com/NordicHPC/jobgraph
- **Stars / Forks / Last Push / License:** 7 ★ / 2 forks / 2024-02-27 / EUPL-1.2
- **Category:** HPC/Slurm UI
- **Tech Stack:** Rust (`tui-rs`); plots historical CPU & memory usage time-series per Slurm job ID from `NordicHPC/sonar` telemetry.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Visualizes memory/CPU time-series curves directly in terminal to diagnose memory spikes or underutilized cores in long physics runs (requires `sonar` daemon on cluster).
- **Low-Star / Fork Signal:** 7-star NordicHPC diagnostic tool.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great visual idea (per-job memory/CPU sparkline on run cards!), though requires cluster-side `sonar`.

#### 95. `cbmr-data/slurmboard`
- **Repo:** `cbmr-data/slurmboard` — https://github.com/cbmr-data/slurmboard
- **Stars / Forks / Last Push / License:** 6 ★ / 0 forks / 2026-07-20 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Rust; color-coded cluster CPU/mem/GPU utilization TUI over `sinfo`/`squeue`.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Lightweight read-only node/partition utilization glance with zero cluster setup.
- **Low-Star / Fork Signal:** 6-star Rust TUI.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Narrow cluster-utilization scope.

#### 96. `MilkClouds/smon`
- **Repo:** `MilkClouds/smon` — https://github.com/MilkClouds/smon
- **Stars / Forks / Last Push / License:** 6 ★ / 0 forks / 2026-10-14 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python (`Textual`), `gpustat-web` integration; tabbed TUI with syntax-highlighted script & stdout/stderr viewer.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Nice DGX/GPU cluster TUI pairing Slurm queue drill-down with syntax-highlighted job scripts and live `gpustat`.
- **Low-Star / Fork Signal:** 6-star indie Textual TUI.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — GPU-cluster monitoring only.

#### 97. `jmillanacosta/seejobs`
- **Repo:** `jmillanacosta/seejobs` — https://github.com/jmillanacosta/seejobs
- **Stars / Forks / Last Push / License:** 4 ★ / 0 forks / 2026-09-21 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Node.js 22 + Python 3 over SSH.
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Groups Slurm jobs by project and explains wait/failure reasons, but author explicitly warns in README: *"vibecoded for my own use, I don't have a plan to maintain it."*
- **Low-Star / Fork Signal:** Unmaintained personal vibe-coded TUI.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Explicitly unmaintained; `runfleet` and `srunx` cover this far better.

---

### 5C. Remote Python / Slurm Compute Runners & Cloud-HPC Bridges

#### 98. `facebookincubator/submitit`
- **Repo:** `facebookincubator/submitit` — https://github.com/facebookincubator/submitit
- **Stars / Forks / Last Push / License:** 1,650 ★ / 163 forks / 2026-11-19 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python 3.11+; `cloudpickle` function serialization, `AutoExecutor` (Slurm/Local/Debug), `sbatch` array submission, signal-based checkpoint preemption handling.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Simplest Pythonic way to dispatch parameter sweeps onto Slurm (`executor.map_array(run_sim, param_list)`), return typed Python/NumPy results, and handle **walltime preemption via `checkpoint()`** so long physics simulations automatically requeue cleanly. Assumes shared cluster filesystem (does not SSH-sync from a laptop on its own).
- **Low-Star / Fork Signal:** Meta FAIR HPC workhorse (notable forks `automl/submitit` ★5 and `ADA-research/submitit` ★1).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its `checkpoint()` preemption-requeue protocol and `map_array` batch-submission ergonomics.

#### 99. `skypilot-org/skypilot`
- **Repo:** `skypilot-org/skypilot` — https://github.com/skypilot-org/skypilot
- **Stars / Forks / Last Push / License:** 10,987 ★ / 1,419 forks / 2026-12-19 / Apache-2.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, JS/Web dashboard, YAML task specs (`workdir`, `file_mounts`, `storage`), supports multi-cloud, Kubernetes, SSH node pools, and Slurm.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Sets the UX gold standard for **declarative remote file syncing (`workdir` via `rsync` + `file_mounts` mounted/synced to object stores or local paths)** and managed auto-recovering jobs across heterogeneous compute. Heavy for pure university Slurm, but its declarative sync YAML contract directly solves `#1403` item #3.
- **Low-Star / Fork Signal:** Leading open-source compute orchestration platform.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its `workdir` + `file_mounts` declarative sync/persistence schema and managed-job recovery UX.

#### 100. `dstackai/dstack`
- **Repo:** `dstackai/dstack` — https://github.com/dstackai/dstack
- **Stars / Forks / Last Push / License:** 2,346 ★ / 294 forks / 2026-12-18 / MPL-2.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, TypeScript UI, Go runner; Git-aware `.dstack.yml` dev environments, tasks, fleets (SSH bare-metal, Kubernetes, GPU clouds).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Clean lightweight alternative to SkyPilot for unifying bare-metal SSH GPU fleets and cloud instances with Git-repo sync, persistent volumes, and a TypeScript web UI—useful if our harness targets SSH lab servers alongside Slurm.
- **Low-Star / Fork Signal:** Modern, well-engineered compute control plane.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its SSH-fleet runner and clean Git+artifact volume lifecycle.

#### 101. `dask/dask-jobqueue`
- **Repo:** `dask/dask-jobqueue` — https://github.com/dask/dask-jobqueue
- **Stars / Forks / Last Push / License:** 256 ★ / 150 forks / 2025-12-19 / BSD-3-Clause
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python; spins up adaptive `SLURMCluster` / `PBSCluster` / `SGECluster` Dask Distributed workers with Bokeh live task-stream dashboard.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Ideal for interactive parameter sweeps (`adaptive` + `xarray`/`scqubits`) that need dynamic scaling across Slurm nodes with live worker/memory profiling inside a notebook. Ephemeral by nature (does not persist provenance or sync files back automatically).
- **Low-Star / Fork Signal:** Standard scientific-Python HPC cluster bridge.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great execution backend for interactive sweeps; pair with a persistent provenance store.

#### 102. `lithops-cloud/lithops`
- **Repo:** `lithops-cloud/lithops` — https://github.com/lithops-cloud/lithops
- **Stars / Forks / Last Push / License:** 372 ★ / 120 forks / 2026-11-07 / Apache-2.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python; open-source Modal-like serverless `FunctionExecutor` (`map`/`map_reduce`) targeting AWS/GCP/K8s AND HPC Slurm/Singularity backends with object-store result staging.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Lets embarassingly parallel parameter sweeps run via one `fexec.map(sim_fn, param_grid)` API across cloud serverless or HPC Slurm/Singularity containers while auto-staging serialized inputs/outputs.
- **Low-Star / Fork Signal:** Best open-source Modal-equivalent that explicitly includes HPC/Slurm backends.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for universal serverless-to-HPC Python function dispatch.

#### 103. `run-house/kubetorch`
- **Repo:** `run-house/kubetorch` — https://github.com/run-house/kubetorch
- **Stars / Forks / Last Push / License:** 1,230 ★ / 61 forks / 2026-05-29 / Apache-2.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, Shell, Docker/Kubernetes (successor/redirect of `run-house/runhouse`).
- **Features Touched (#2, #5, #6, #7, #8):** #2
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Pivoted from general SSH/cluster Python dispatch (`runhouse`) into a Kubernetes-focused ML compute layer, making it much less relevant to traditional university Slurm/SSH physics clusters.
- **Low-Star / Fork Signal:** Rebranded/redirected from `runhouse` to K8s-centric `kubetorch`.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Kubernetes-only focus misses SSH/Slurm HPC workflows.

---

### 5D. SSH/Rsync Inner-Loop & Remote Artifact Archiving Tools

#### 104. `ultimatile/crewster`
- **Repo:** `ultimatile/crewster` — https://github.com/ultimatile/crewster
- **Stars / Forks / Last Push / License:** 2 ★ / 0 forks / 2026-12-05 / MIT
- **Category:** HPC/Slurm UI
- **Tech Stack:** Python, `rsync`, SSH, Slurm/PJM scheduler wrappers.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Crystallizes a vital distinction in its README (*"Why not Snakemake?"*): workflow engines assume committed pipelines, whereas computational physicists in the **inner exploratory loop** edit uncommitted code locally, push the dirty working tree to HPC via `rsync`, fire a quick Slurm test/convergence run, and pull declared output artifacts straight back—without polluting Git history with 50 debug commits!
- **Low-Star / Fork Signal:** 2-star Dec 2026 gem articulating the exact exploratory-HPC inner loop.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its declarative push-code / pull-results `rsync` filters and uncommitted-tree snapshot mechanics.

#### 105. `dirkpetersen/froster`
- **Repo:** `dirkpetersen/froster` — https://github.com/dirkpetersen/froster
- **Stars / Forks / Last Push / License:** 27 ★ / 2 forks / 2026-07-11 / Apache-2.0
- **Category:** HPC/Slurm UI
- **Tech Stack:** Go, DuckDB metadata index, `pwalk` fast filesystem crawler, `rclone`, S3/Glacier/Ceph/Minio.
- **Features Touched (#2, #5, #6, #7, #8):** #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Purpose-built **safe cold-archiving & disk-cleanup tool for HPC POSIX scratch/project filesystems** (Feature #7!): rapidly crawls petabyte-scale directories into DuckDB, recommends stale folders for archiving, verifies cryptographic checksums during upload to S3/Glacier/object storage, and prevents catastrophic accidental deletion of scientific data during pruning.
- **Low-Star / Fork Signal:** 27-star Go/DuckDB HPC data-hygiene gem.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its DuckDB filesystem-crawl + checksum-verified archive-before-prune safety pattern for Feature #7.

---
## 6. Detailed Entries — Category 4: AI-Agent + HPC / Computational Science Bridges (2024–2026)

### 6A. Agent-Native Scientific Provenance, Safety Gates & Multi-Server MCP Suites

#### 106. `wengao65-svg/SimFlow`
- **Repo:** `wengao65-svg/SimFlow` — https://github.com/wengao65-svg/SimFlow
- **Stars / Forks / Last Push / License:** 3 ★ / 0 forks / 2026-09-28 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, JavaScript, Shell; `.claude-plugin`, `.codex-plugin`, `.opencode` native multi-harness plugins + MCP servers (`mcp/servers`) + 13 formal skills + `.simflow/` local provenance runtime + 18 JSON schemas (`result_contract.schema.json`, `verification.json`, `hpc-job.schema.json`, `experiment_notebook.schema.json`, `checkpoint.json`, `artifact.json`, `workflow.schema.json`).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** **Arguably the #1 sleeper gem uncovered in all of Phase 1.** Explicitly designed as a model/harness-agnostic computational-physics guidance, provenance, recovery, and safety layer for Claude Code, Codex, and OpenCode. Rather than forcing a rigid workflow engine, it provides a thin runtime and strict JSON contracts recording actual simulation events, enforcing **numerical verification gates (`verification.json`, `result_contract.schema.json`)**, tracking HPC job lifecycles (`hpc-job.schema.json`), managing checkpoints/artifacts, and keeping scientific notebooks synchronized with execution truth.
- **Low-Star / Fork Signal:** Only **3 stars** (`★3`, MIT)—virtually undiscovered, yet structurally closest to a physics-native agentic verification & provenance runtime!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Deep-read EVERY JSON schema in `schemas/`, its `.simflow/` runtime, and its multi-harness plugin wiring (`.claude-plugin`/`.codex-plugin`/`.opencode`).

#### 107. `iowarp/clio-kit`
- **Repo:** `iowarp/clio-kit` — https://github.com/iowarp/clio-kit
- **Stars / Forks / Last Push / License:** 35 ★ / 25 forks / 2026-12-15 / BSD-3-Clause
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python (`uv`), JS/HTML; monorepo shipping **39 modular scientific MCP servers** (`hdf5`, `slurm`, `lmod`, `spack`, `darshan`, `node-hardware`, `paraview`, `plot`, `parquet`, `pandas`, `adios`, `compression`, `ase`, `arxiv`, `pdf`, `scientific-catalog`, etc.) + `.claude-plugin`, `skills/`, `evals/`, and `spack-repo`.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Backed by NSF / Gnosis Research Center (Illinois Tech) + The HDF Group. Its **`hdf5` MCP server** lets AI agents inspect hierarchical groups, attributes, dataset shapes/dtypes, and targeted numerical slices of multi-GB simulation files *without* writing throwaway inspection scripts or blowing up context windows. Paired directly with its **`slurm`**, **`lmod`**, **`spack`**, **`darshan`**, **`plot`**, **`paraview`**, and **`arxiv`** MCP servers under a permissive BSD-3-Clause license!
- **Low-Star / Fork Signal:** 35-star (25 forks!) NSF/HDF-Group flagship scientific MCP ecosystem—massive institutional engineering behind a low star count.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit `mcp-servers/hdf5`, `mcp-servers/slurm`, `mcp-servers/lmod`, `mcp-servers/plot`, and `evals/` for direct adoption or fork-integration.

#### 108. `iowarp/clio-agent`
- **Repo:** `iowarp/clio-agent` — https://github.com/iowarp/clio-agent
- **Stars / Forks / Last Push / License:** 13 ★ / 6 forks / 2026-12-19 / BSD-3-Clause
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** HTML/JS/Python/MDX; Desktop & Browser AI scientific data workspace, A2A + MCP protocols, DSPy, persistent ARC memory, plugin marketplace.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Companion desktop/web AI workspace built over `clio-kit` and `clio-core` for scientific file inspection, data management at scale, visualizations, documents, and persistent workspace memory across models (local, lab-hosted, or commercial API).
- **Low-Star / Fork Signal:** 13-star NSF scientific AI workspace pushed daily (2026-12-19).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit how its Desktop/Web workspace binds scientific MCP tools (`hdf5`/`slurm`) and persistent memory to UI panels.

#### 109. `iowarp/clio-core`
- **Repo:** `iowarp/clio-core` — https://github.com/iowarp/clio-core
- **Stars / Forks / Last Push / License:** 22 ★ / 18 forks / 2026-12-19 / BSD-3-Clause
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** C++, Python, CMake; distributed tiered HPC storage & context management engine.
- **Features Touched (#2, #5, #6, #7, #8):** #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Provides high-throughput tiered storage (NVMe/burst-buffer ↔ parallel FS ↔ object store) specifically for scientific AI agent context and heavy simulation artifacts at supercomputing scale.
- **Low-Star / Fork Signal:** 22-star C++ HPC systems core under IOWarp.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Leadership-scale C++ storage layer; study concepts only unless running on multi-node burst buffers.

#### 110. `iowarp/wtf-ms`
- **Repo:** `iowarp/wtf-ms` — https://github.com/iowarp/wtf-ms
- **Stars / Forks / Last Push / License:** 1 ★ / 2 forks / 2026-11-28 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; Claude Code plugin/command suite for structured scientific research planning & execution with advisory integrity guardrails.
- **Features Touched (#2, #5, #6, #7, #8):** #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Structures the end-to-end physics/materials lifecycle (framing → lit review → virtual lab resource mapping → simulation planning → execution → manuscript handoff) as composable Claude Code commands with integrity checks.
- **Low-Star / Fork Signal:** 1-star Claude Code scientific workflow plugin from the IOWarp team.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful prompt/skill-workflow reference alongside `SimFlow`.

---

### 6B. Slurm & SSH Durable-Execution MCP Servers & Proxies

#### 111. `xpluspro/Awaitless`
- **Repo:** `xpluspro/Awaitless` — https://github.com/xpluspro/Awaitless
- **Stars / Forks / Last Push / License:** 2 ★ / 1 fork / 2026-08-20 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python (`awaitless-runner`), Shell; MCP task server implementing one durable job lifecycle across Local, SSH, and Slurm with FIFO scarce-resource queues.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Embodies the cleanest systems boundary for long-running physics jobs: ***"Agents submit work. Awaitless owns execution."*** Fast commands return inline; slow or queued compute seamlessly promotes into a **durable job** with a stable ID, bounded log streaming, FIFO scarce-resource admission control (preventing agent subagent storms from flooding GPUs/cores), explicit Artifact manifests, and full survival across coding-agent disconnects/restarts.
- **Low-Star / Fork Signal:** Only **2 stars** (MIT)—one of the sharpest architectural patterns discovered in Phase 1.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Deep-audit its durable MCP task state machine, scarce-resource queue admission, bounded logs, and artifact recovery contract.

#### 112. `WenzhuoXu/slurm-mcp`
- **Repo:** `WenzhuoXu/slurm-mcp` — https://github.com/WenzhuoXu/slurm-mcp
- **Stars / Forks / Last Push / License:** 5 ★ / 0 forks / 2026-12-18 / None listed
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, Shell; SSH-backed MCP server tested end-to-end on CMU TRACE and PSC Bridges-2 (Slurm 22.05) AND bare Linux GPU boxes.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Goes far beyond naive `sbatch` wrappers: (1) auto-discovers cluster partitions, QOS, accounts, charging, quotas, and preemption policies over plain SSH; (2) balances jobs across multiple clusters/partitions by wait time and cost; (3) **unifies bare-metal workstations/lab GPU boxes (no scheduler) under the exact same MCP ledger & GPU-picking interface**; (4) handles the full `submit → monitor → logs → collect results` loop with completion/failure notifications and held allocations. *(Note: no LICENSE file currently listed — audit concepts, do not copy code verbatim without checking licensing.)*
- **Low-Star / Fork Signal:** 5-star brand-new Dec 2026 gem with real recorded cluster verification benchmarks!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Study its cluster auto-discovery schema, unified Slurm+bare-workstation ledger, and `collect` result-sync contract.

#### 113. `Charlie-Z-work/slurm-mcp-server`
- **Repo:** `Charlie-Z-work/slurm-mcp-server` — https://github.com/Charlie-Z-work/slurm-mcp-server
- **Stars / Forks / Last Push / License:** 6 ★ / 2 forks / 2026-10-17 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Zero-dependency single-file JavaScript/TypeScript (`npx`-ready), Shell; SSH `ControlMaster` + heartbeat state files + desktop notifications.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Solves the **brutal real-world failure modes** that break toy Slurm MCPs on university clusters: (1) **MFA/fail2ban-safe** (never attempts non-interactive re-auth that triggers campus account lockouts; dead SSH ControlMaster fails fast with clear user guidance + exponential polling backoff); (2) **TTY-aware job watching** (parallel agent terminals don't cross-talk); (3) **orphan watch adoption** (if a coding session dies mid-run, any live instance adopts the running Slurm job via heartbeat files so completion notifications survive restarts); (4) **Command Guard** blocking 8 classes of SSH escape traps!
- **Low-Star / Fork Signal:** 6-star MIT single-file systems-engineering gem.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its MFA/fail2ban guardrails, orphan-watch adoption protocol, and SSH Command Guard rules.

#### 114. `CSCfi/slurm-mcp`
- **Repo:** `CSCfi/slurm-mcp` — https://github.com/CSCfi/slurm-mcp
- **Stars / Forks / Last Push / License:** 1 ★ / 0 forks / 2026-12-10 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Go (`modelcontextprotocol/go-sdk`), Unix domain sockets (`/tmp/$USER/slurm-mcp.sock`), in-memory TTL response cache.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Built by CSC Finland (LUMI/Roihu national supercomputing center) for two crucial production HPC constraints: (1) safely bridging **sandboxed/containerized AI agents** to host-side Slurm binaries over a Unix domain socket without mounting cluster secrets/tools into the container; (2) **TTL-caching** Slurm queries (`squeue`/`sinfo`/`sacct`) so an impatient LLM loop cannot hammer `slurmctld` and get the researcher banned by HPC sysadmins.
- **Low-Star / Fork Signal:** 1-star national-HPC-center Go gem (MIT, Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Borrow its TTL cache (anti-DDoS for `slurmctld`) and container-boundary Unix-socket bridge pattern.

#### 115. `Dafidofff/cluster-job-monitor`
- **Repo:** `Dafidofff/cluster-job-monitor` — https://github.com/Dafidofff/cluster-job-monitor
- **Stars / Forks / Last Push / License:** 2 ★ / 0 forks / 2026-12-03 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; read-only SSH multi-cluster TUI + CLI `--overview` + MCP capacity tool.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Clean separation of **read-only multi-cluster visibility** for both human (live TUI across multiple Slurm clusters + desktop) and coding agent (one MCP call returns free CPUs/GPUs, GPU types, whole free nodes, and queue-time estimates per partition, sorted most-free-first so agents pick idle partitions intelligently).
- **Low-Star / Fork Signal:** 2-star Dec 2026 MIT gem combining human TUI + agent MCP capacity overview.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its compact agent-facing capacity-overview JSON schema (`--overview` / MCP).

#### 116. `zcl9602/lrworkspace`
- **Repo:** `zcl9602/lrworkspace` — https://github.com/zcl9602/lrworkspace
- **Stars / Forks / Last Push / License:** 2 ★ / 0 forks / 2026-10-25 / None listed
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Rust (`rw` / `lrworkspace-mcp`), Python/JS helpers; SSH file upload/read + Slurm/PBS execution + OS-native private login dialog.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Notable for two sharp ideas: (1) **zero mirror clutter**—keeps agent edits strictly in the local project and selectively uploads/fetches paths via `rw write --from` / MCP `local_path` with automatic temp-file cleanup and audit logs; (2) **out-of-band OS private-login window** so SSH passwords/MFA never enter LLM chat context, MCP arguments, or plaintext config files!
- **Low-Star / Fork Signal:** 2-star Rust remote-workspace MCP gem with strong credential-isolation UX.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its out-of-band credential-isolation login flow and clean selective transfer + audit model.

#### 117. `Sweet-and-Fizzy/ood-api`
- **Repo:** `Sweet-and-Fizzy/ood-api` — https://github.com/Sweet-and-Fizzy/ood-api
- **Stars / Forks / Last Push / License:** 2 ★ / 0 forks / 2026-12-15 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Ruby, HTML; Open OnDemand system app exposing per-user authenticated REST + MCP APIs (paired with `ood-agent`).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Exposes everything a campus Open OnDemand portal knows—jobs & failure causes, remote files, interactive sessions, software modules, storage quotas, allocation balances, and Project Manager projects—as authenticated MCP tools running strictly as the signed-in Unix user.
- **Low-Star / Fork Signal:** 2-star Dec 2026 MIT bridge into campus Open OnDemand portals.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Reference schema for comprehensive HPC user-portal MCP tools (quotas, allocations, modules, failure diagnostics).

#### 118. `PurdueRCAC/cluster-mcp`
- **Repo:** `PurdueRCAC/cluster-mcp` — https://github.com/PurdueRCAC/cluster-mcp
- **Stars / Forks / Last Push / License:** 6 ★ / 0 forks / 2026-11-26 / None listed
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python (`uvx`), SSH stdio transport, modular extras (`[slurm]`, `[rcac]`), Docker multi-user option.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Official university HPC center (Purdue RCAC) modular MCP server exposing core SSH shell/files/storage-quota tools plus pluggable scheduler (`[slurm]`) and site-specific (`[rcac]`) extensions over a user's existing SSH host alias.
- **Low-Star / Fork Signal:** 6-star institutional HPC-center reference MCP (Nov 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Clean modular core + scheduler-extra + site-extra plugin structure.

#### 119. `playeriv65/hpc-agent-kit`
- **Repo:** `playeriv65/hpc-agent-kit` — https://github.com/playeriv65/hpc-agent-kit
- **Stars / Forks / Last Push / License:** 0 ★ / 0 forks / 2026-12-01 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, Shell (`tmux`, SSH, Slurm); agent skill + `hpc` CLI managing persistent GPU/CPU allocations, fast node-local scratch, and verified backup/restore.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Tackles a huge practical HPC pain point for coding agents: (1) keeps interactive agent workspaces alive across laptop disconnects via `tmux`; (2) stages working data onto fast node-local NVMe scratch while automatically backing up verified outputs to persistent storage on allocation end/failure so batch jobs fail fast without burning idle GPU/CPU hours or losing scratch data!
- **Low-Star / Fork Signal:** Zero-star (★0!) Dec 2026 MIT gem with remarkably crisp operational design.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its fast-scratch ↔ persistent-storage backup/restore lifecycle and fail-fast batch job wrapper.

#### 120. `FemtoMind/jlab-lqcd-mcp-proxy`
- **Repo:** `FemtoMind/jlab-lqcd-mcp-proxy` — https://github.com/FemtoMind/jlab-lqcd-mcp-proxy
- **Stars / Forks / Last Push / License:** 3 ★ / 0 forks / 2026-12-17 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, FastMCP, FastAPI; HTTP proxy launching backend MCP servers *inside* Slurm compute jobs.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Built for **Lattice QCD physics at Jefferson Lab**: solves the *"never run heavy compute on login nodes"* rule by letting a lightweight FastAPI proxy launch heavy analysis/HDF5/solver MCP servers dynamically on Slurm **compute nodes** and route agent tool calls over HTTP!
- **Low-Star / Fork Signal:** 3-star nuclear/theoretical-physics national-lab gem (Dec 2026, MIT).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Brilliant compute-node-MCP-proxy architecture for heavy remote data/HDF5 analysis without touching login-node CPUs.

#### 121. `mila-iqia/slurm_mcp`
- **Repo:** `mila-iqia/slurm_mcp` — https://github.com/mila-iqia/slurm_mcp
- **Stars / Forks / Last Push / License:** 4 ★ / 0 forks / 2025-10-09 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python (`uvx`), `squeue`/`sacct` + Prometheus GPU compute-metrics integration.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Deliberately **read-only by design** (Mila explicitly notes in README: *"This can't be used to launch jobs. It is not a good idea to let an LLM submit compute jobs for you"*), illustrating the important safety-tier debate: our harness should support **Read-Only vs. Human-Approved Submit vs. Quota-Bounded Autonomous Submit** modes!
- **Low-Star / Fork Signal:** 4-star Mila institutional safety precedent.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Valuable Prometheus GPU-metric tool + read-only safety posture reference.

#### 122. `yidong72/slurm_mcp`
- **Repo:** `yidong72/slurm_mcp` — https://github.com/yidong72/slurm_mcp
- **Stars / Forks / Last Push / License:** 20 ★ / 3 forks / 2026-01-20 / None listed
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; SSH-based Slurm MCP supporting GPU queries, Pyxis/Enroot `.sqsh` containers, persistent interactive sessions, and file ops.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Early popular SSH Slurm MCP with Pyxis/Enroot container support and saved session profiles, though quieter since Jan 2026 and missing a LICENSE file.
- **Low-Star / Fork Signal:** 20-star early Slurm MCP reference.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Superseded by `WenzhuoXu/slurm-mcp`, `Charlie-Z-work/slurm-mcp-server`, and `Awaitless`.

#### 123. `gbrlpzz/eth-euler-hpc-mcp`
- **Repo:** `gbrlpzz/eth-euler-hpc-mcp` — https://github.com/gbrlpzz/eth-euler-hpc-mcp
- **Stars / Forks / Last Push / License:** 3 ★ / 0 forks / 2026-08-11 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, Shell; local stdio MCP server + CLI + agent skill with **hard-enforced resource caps** (48 cores / 128 GiB / no GPUs) for ETH Zürich Euler.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Demonstrates **server-side quota/resource-limit enforcement** so a hallucinating agent can never submit a 1,000-node job that burns an entire group's allocation.
- **Low-Star / Fork Signal:** 3-star ETH Zürich safety-bounded Slurm MCP.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good pattern for hard server-side resource guardrails (max cores/RAM/walltime/jobs).

#### 124. `omariosc/aire-agent`
- **Repo:** `omariosc/aire-agent` — https://github.com/omariosc/aire-agent
- **Stars / Forks / Last Push / License:** 3 ★ / 1 fork / 2026-10-06 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Shell, Python; Duo-push SSH login automation + MCP server + multi-harness configs for **Claude Code, Codex, and Gemini CLI** (University of Leeds AIRE).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Notably handles real campus **Duo 2FA SSH login** and ships unified HPC agent configs across Claude Code, Codex, and Gemini CLI (Feature #1 + #8!).
- **Low-Star / Fork Signal:** 3-star multi-harness university HPC toolkit.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for Duo-MFA SSH ergonomics and multi-CLI agent config packaging.

#### 125. `converged-computing/hpc-mcp`
- **Repo:** `converged-computing/hpc-mcp` — https://github.com/converged-computing/hpc-mcp
- **Stars / Forks / Last Push / License:** 8 ★ / 1 fork / 2026-05-01 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; modular importable MCP tool library (sibling to `flux-mcp` and `fractale` from LLNL's Converged Computing community).
- **Features Touched (#2, #5, #6, #7, #8):** #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Provides composable HPC MCP primitives intended to be imported a-la-carte into custom agentic orchestration layers (strong Flux Framework orientation).
- **Low-Star / Fork Signal:** 8-star national-lab (LLNL-affiliated) HPC MCP toolkit.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful if supporting Flux alongside Slurm.

#### 126. `TomMelt/hpc-mcp`
- **Repo:** `TomMelt/hpc-mcp` — https://github.com/TomMelt/hpc-mcp
- **Stars / Forks / Last Push / License:** 3 ★ / 0 forks / 2025-09-26 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python (`uv`); lightweight IDE-oriented (Cursor/VS Code) HPC MCP server.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Early prototype exposing basic HPC cluster utilities to Cursor/VS Code LLMs.
- **Low-Star / Fork Signal:** 3-star early 2025 prototype.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Superseded by richer late-2026 Slurm MCPs above.

---

### 6C. Institutional HPC Skill Toolkits, Safety Benchmarks & Replay Infrastructure

#### 127. `RIKEN-RCCS/HPC-Agentic-SDK`
- **Repo:** `RIKEN-RCCS/HPC-Agentic-SDK` — https://github.com/RIKEN-RCCS/HPC-Agentic-SDK
- **Stars / Forks / Last Push / License:** 9 ★ / 2 forks / 2026-12-14 / None listed
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, C, JavaScript, Shell; marketplace of skills & MCP servers targeting **Claude Code, Codex, OpenCode, and Pi** (e.g., `RAPTOR` floating-point precision profiler, `Tadashi` polyhedral mathematical loop-transformation safety checker, facility plugins).
- **Features Touched (#2, #5, #6, #7, #8):** #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Built by Japan's premier supercomputing center (RIKEN R-CCS / Fugaku) specifically for **numerical computing correctness & performance**: includes mathematically verified loop-optimization tools (`Tadashi`) and floating-point precision profiling (`RAPTOR`) packaged as model-agnostic skills/MCPs!
- **Low-Star / Fork Signal:** 9-star national supercomputing center official agentic SDK (Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its multi-harness plugin packaging (`Claude Code`/`Codex`/`OpenCode`) and numerical-precision/correctness MCP tools.

#### 128. `silogen/hpc-assistant`
- **Repo:** `silogen/hpc-assistant` — https://github.com/silogen/hpc-assistant
- **Stars / Forks / Last Push / License:** 24 ★ / 6 forks / 2026-12-09 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, Shell, Lua (Lmod), Docker; agent-agnostic Markdown skills (Slurm, quotas, GPU profiling, energy measurement) + MCP RAG knowledge base + Anthropic-to-OpenAI inference proxy for restricted login nodes (LUMI/Aitta).
- **Features Touched (#2, #5, #6, #7, #8):** #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Solves operating coding agents on **locked-down HPC login nodes** where direct external LLM APIs and `pip install` are blocked: pairs site-specific Markdown skills with a local MCP RAG doc server and protocol-translating inference proxy.
- **Low-Star / Fork Signal:** 24-star MIT HPC deployment toolkit (Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its site-RAG MCP + login-node proxy + plain-Markdown cross-harness skill format.

#### 129. `MSKazemi/aobench`
- **Repo:** `MSKazemi/aobench` — https://github.com/MSKazemi/aobench
- **Stars / Forks / Last Push / License:** 10 ★ / 18 forks / 2026-11-19 / Apache-2.0
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, Docker, Makefile; 88 reproducible HPC agent tasks (6 rebuilt from real Marconi100 ExaData) across Slurm, telemetry, RBAC, and facility docs with **hard-fail policy-violation scoring**.
- **Features Touched (#2, #5, #6, #7, #8):** #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Provides a rigorous taxonomy of **how LLM agents break HPC systems** (policy violations, RBAC breaches, unsafe deletion, compute on login nodes, misread Slurm telemetry) and reproducible test environments to evaluate any HPC MCP bridge before deploying it on a real cluster!
- **Low-Star / Fork Signal:** 10-star (18 forks!) Apache-2.0 HPC agent safety benchmark.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Extract its HPC policy-violation catalog into our harness's safety-gate checklist and Phase 2/3 eval harness.

#### 130. `MSKazemi/novafabric`
- **Repo:** `MSKazemi/novafabric` — https://github.com/MSKazemi/novafabric
- **Stars / Forks / Last Push / License:** 10 ★ / 1 fork / 2026-12-19 / Apache-2.0
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, TypeScript, Go; zero-code-change capture into portable, secret-scanned **Run Capsules** with replay, diff, lineage, provenance, and `in-toto` cryptographic audit (arXiv:2609.12582).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #6, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Bridges agent-execution provenance with scientific reproducibility: wraps every agentic research run into a portable, diffable, secret-scrubbed **Run Capsule** recording tool calls, artifacts, and lineage—useful for auditing *how* an autonomous agent arrived at a simulation conclusion and safely archiving/replaying runs.
- **Low-Star / Fork Signal:** 10-star paper-backed Dec 2026 Apache-2.0 gem.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its Run Capsule directory format and lineage/diff model for agent-executed physics runs.

#### 131. `globus-labs/science-mcps`
- **Repo:** `globus-labs/science-mcps` — https://github.com/globus-labs/science-mcps
- **Stars / Forks / Last Push / License:** 14 ★ / 5 forks / 2025-09-08 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, Docker; MCP servers for Globus Transfer, Globus Compute, ALCF & NERSC supercomputing facilities, and Diaspora streaming.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #7, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Demonstrates high-bandwidth **Globus Transfer MCP** (crucial when multi-hundred-GB HDF5/Zarr outputs outgrow plain `rsync` over SSH) and national-facility compute MCPs (Argonne ALCF, Berkeley NERSC).
- **Low-Star / Fork Signal:** 14-star UChicago/Argonne Globus Labs official MCP collection.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great reference for Globus Transfer integration when scaling beyond SSH/rsync.

---

### 6D. Interactive Notebook (Marimo/Jupyter) & Scientific Data Format MCP Bridges

#### 132. `marimo-team/marimo-pair`
- **Repo:** `marimo-team/marimo-pair` — https://github.com/marimo-team/marimo-pair
- **Stars / Forks / Last Push / License:** 442 ★ / 37 forks / 2026-12-17 / Apache-2.0
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Shell, Python; `marimo pair` CLI + MCP + agent skill (`SKILL.md`) joining live running `marimo` sessions (≥0.26).
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #6
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Enables **true co-piloted physics exploration**: human and coding agent share the exact same live reactive Marimo notebook—the agent inspects live HDF5/NumPy arrays in memory, edits cells to test convergence hypotheses or add observable plots, and the reactive DAG immediately updates all downstream figures visible to the human in real time!
- **Low-Star / Fork Signal:** Rapidly adopted official Marimo agent-pairing protocol (442 ★, Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Deep-audit its live-session MCP/CLI bridge as a core interactive analysis workflow for Features #2 and #5.

#### 133. `synapticore-io/marimo-flow`
- **Repo:** `synapticore-io/marimo-flow` — https://github.com/synapticore-io/marimo-flow
- **Stars / Forks / Last Push / License:** 17 ★ / 1 fork / 2026-12-07 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; `pydantic-graph` multi-agent orchestration + PINA (Physics-Informed Neural Networks) + MLflow provenance + Marimo reactive chat UI + A2A & AG-UI servers.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #6
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Concrete small-scale open-source proof-of-concept combining a **reactive Marimo UI + multi-agent `pydantic-graph` physics solver team + provenance tracing + A2A/AG-UI streaming** in one MIT Python repo.
- **Low-Star / Fork Signal:** 17-star Dec 2026 agentic scientific-computing platform gem.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect how it wires multi-agent orchestration (`pydantic-graph` + AG-UI/A2A) into a reactive Marimo scientific frontend.

#### 134. `datalayer/jupyter-mcp-server`
- **Repo:** `datalayer/jupyter-mcp-server` — https://github.com/datalayer/jupyter-mcp-server
- **Stars / Forks / Last Push / License:** 1,349 ★ / 220 forks / 2026-12-16 / BSD-3-Clause
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; real-time JupyterLab/Notebook MCP server supporting multi-notebook switching, multimodal output inspection (plots/images/text), and remote cloud/local kernel sandboxes.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Most mature Jupyter MCP bridge for agents that need persistent Python kernels to inspect `.h5`/`.npz` files, run `scqubits`/`SymPy` diagnostics, and view rendered plots visually inside the agent loop.
- **Low-Star / Fork Signal:** Leading open-source Jupyter MCP server (1.3k ★).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its multimodal plot-return and live kernel-state inspection patterns alongside `marimo-pair`.

#### 135. `marimo-team/codemirror-mcp`
- **Repo:** `marimo-team/codemirror-mcp` — https://github.com/marimo-team/codemirror-mcp
- **Stars / Forks / Last Push / License:** 79 ★ / 3 forks / 2026-12-17 / Apache-2.0
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** TypeScript; CodeMirror 6 extension integrating `@modelcontextprotocol/sdk` (`@resource` autocomplete/decorations & `/prompt` commands).
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Directly reusable editor component if our harness builds a custom web/Tauri editor—lets researchers `@`-mention live HDF5 datasets, Slurm runs, or verified lemmas right inside Markdown/TeX/code buffers via MCP resources.
- **Low-Star / Fork Signal:** 79-star official Marimo TypeScript UI library.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Drop-in component if choosing a CodeMirror-based standalone UI.

#### 136. `block/mcp-jupyter`
- **Repo:** `block/mcp-jupyter` — https://github.com/block/mcp-jupyter
- **Stars / Forks / Last Push / License:** 46 ★ / 9 forks / 2026-12-17 / Apache-2.0
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; Block/Goose MCP server pairing agents with live JupyterLab kernels preserving variable state.
- **Features Touched (#2, #5, #6, #7, #8):** #5
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Lightweight alternative to `datalayer/jupyter-mcp-server` focused on human-agent kernel handoff; README warns breaking API changes are ongoing.
- **Low-Star / Fork Signal:** 46-star Block (Goose) companion MCP.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — `marimo-pair` and `datalayer/jupyter-mcp-server` are more feature-complete.

#### 137. `fideus-labs/ngff-zarr`
- **Repo:** `fideus-labs/ngff-zarr` — https://github.com/fideus-labs/ngff-zarr
- **Stars / Forks / Last Push / License:** 77 ★ / 29 forks / 2026-12-18 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python + TypeScript (`@fideus-labs/ngff-zarr`) + `ngff-zarr-mcp` MCP server.
- **Features Touched (#2, #5, #6, #7, #8):** #5, #7
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Demonstrates an effective **scientific-array-format MCP** (`mcp/`): validates chunking/sharding/compression metadata and inspects multidimensional Zarr stores cleanly for coding agents (useful pattern alongside `clio-kit`'s HDF5 MCP).
- **Low-Star / Fork Signal:** 77-star cross-language Zarr + MCP implementation.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean reference for Zarr metadata/sharding inspection MCP tools.

---

### 6E. Domain Physics / Quantum / Materials Simulation MCPs & Workbenches

#### 138. `Hello-QM/catgo-LRG`
- **Repo:** `Hello-QM/catgo-LRG` — https://github.com/Hello-QM/catgo-LRG
- **Stars / Forks / Last Push / License:** 212 ★ / 27 forks / 2026-11-29 / AGPL-3.0 (**open-source stops at v1.4.x; v1.5+ closed**)
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** **Tauri (Rust)** desktop app, **SvelteKit/TypeScript** frontend, **FastAPI/Python** backend; interactive 3D structure viewer, natural-language assistant (`CatBot`), **visual DAG workflow engine**, and HPC job submission driving VASP/ORCA/CP2K/QE/LAMMPS.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #5, #6, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** One of the very few complete **desktop AI workbenches built specifically for computational physics/materials science**—combines a visual simulation DAG editor, interactive scientific viewer, chat assistant, and remote HPC job dispatch in a crisp Tauri+SvelteKit+FastAPI stack! **Crucial caveat verified from README:** open-source code stopped at v1.4.x (AGPL-3.0); v1.5+ is closed-source binary only.
- **Low-Star / Fork Signal:** 212-star computational-science Tauri workbench (study v1.4.x architecture, do NOT depend on upstream or violate AGPL).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit v1.4.x Tauri+SvelteKit+FastAPI architecture for how it integrates visual workflow DAGs, scientific viewers, chat, and HPC submission in one desktop shell.

#### 139. `The66user/dft-autopilot-mcp`
- **Repo:** `The66user/dft-autopilot-mcp` — https://github.com/The66user/dft-autopilot-mcp
- **Stars / Forks / Last Push / License:** 5 ★ / 2 forks / 2026-06-29 / Apache-2.0
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** TypeScript, Jinja2 templates; BYO-HPC MCP server + Claude plugin orchestrating Quantum ESPRESSO/VASP/Gaussian over Slurm/SCNet/local.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Illustrates the clean **BYO-HPC (`model → compute → analyze → report`)** MCP pattern: decouples domain input generation, Slurm submission, observable extraction (e.g., DOS/band plots), and report writing from whichever cluster backend the physicist brings.
- **Low-Star / Fork Signal:** 5-star Apache-2.0 TypeScript BYO-HPC physics MCP.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its TypeScript MCP + Claude-skill split for BYO-HPC simulation orchestration.

#### 140. `khsrali/aiida-mcp`
- **Repo:** `khsrali/aiida-mcp` — https://github.com/khsrali/aiida-mcp
- **Stars / Forks / Last Push / License:** 11 ★ / 2 forks / 2025-09-09 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; MCP server bridging LLMs to AiiDA + Quantum ESPRESSO/Phonopy workflows.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Shows conversational setup, submission, and monitoring of multi-stage physics calculations (phonon band structures) backed by AiiDA provenance.
- **Low-Star / Fork Signal:** 11-star domain physics MCP.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Domain-specific to phonons; `aiidateam/aiida-agents` is the official AiiDA direction.

#### 141. `stfc/aiida-mcp`
- **Repo:** `stfc/aiida-mcp` — https://github.com/stfc/aiida-mcp
- **Stars / Forks / Last Push / License:** 1 ★ / 0 forks / 2026-12-16 / BSD-3-Clause
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, Docker; UK STFC national-lab MCP server inspecting AiiDA DBs and submitting DL_POLY/ChemShell/MLIP calculations.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Notably documents explicit **write-tool safety warnings** (separating read-only DB inspection from daemon-mutating `submit_*_job` / `create_profile` tools) for lab AiiDA clusters.
- **Low-Star / Fork Signal:** 1-star UK national-lab (STFC) Dec 2026 MCP.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good national-lab reference for read/write MCP tool separation on provenance DBs.

#### 142. `BlinkZer0/Phys-MCP`
- **Repo:** `BlinkZer0/Phys-MCP` — https://github.com/BlinkZer0/Phys-MCP
- **Stars / Forks / Last Push / License:** 11 ★ / 2 forks / 2025-09-28 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python (SymPy CAS, tensor/quantum/statmech modules), JS/TS; MCP server with plotting & report tools.
- **Features Touched (#2, #5, #6, #7, #8):** #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Demonstrates exposing symbolic algebra (CAS), tensor calculus, quantum operators, and unit-checked physics calculations over MCP (Feature #8 analytical-numerical bridge!).
- **Low-Star / Fork Signal:** 11-star computational-physics CAS MCP.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Conceptually useful for Feature #8 symbolic-verification MCP tools; lightweight compared to a live Marimo/Python kernel.

#### 143. `manasp21/PsiAnimator-MCP`
- **Repo:** `manasp21/PsiAnimator-MCP` — https://github.com/manasp21/PsiAnimator-MCP
- **Stars / Forks / Last Push / License:** 4 ★ / 1 fork / 2025-10-27 / MIT
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python (`QuTiP` + `Manim` + NumPy/SciPy), Docker; quantum-physics simulation & animation MCP server.
- **Features Touched (#2, #5, #6, #7, #8):** #5, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Directly in the quantum-physics domain (QuTiP time evolution, Bloch spheres, state tomography + Manim visual explanations via MCP), though aimed at quick interactive quantum states rather than large HPC parameter sweeps.
- **Low-Star / Fork Signal:** 4-star quantum-physics MCP gem.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Nice domain precedent for QuTiP/quantum-visual MCP tools.

#### 144. `ahtx/vectorfall`
- **Repo:** `ahtx/vectorfall` — https://github.com/ahtx/vectorfall
- **Stars / Forks / Last Push / License:** 20 ★ / 6 forks / 2026-11-25 / PolyForm-Noncommercial-1.0.0
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, CuPy/CUDA, JS web UI, REST API + MCP; runs GPU algorithms even on legacy 1 GB NVIDIA cards, scoring outputs against chance/baselines.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Interesting baseline-comparison discipline ("scores each result against chance and simple baselines"), but source-available non-commercial license (`PolyForm-Noncommercial-1.0.0`) and general data-science focus limit direct reuse.
- **Low-Star / Fork Signal:** 20-star indie GPU lab (non-commercial license).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Non-commercial license and non-HPC focus.

#### 145. `IBM-Labs/chuk-mcp-physics`
- **Repo:** `IBM-Labs/chuk-mcp-physics` — https://github.com/IBM-Labs/chuk-mcp-physics
- **Stars / Forks / Last Push / License:** 14 ★ / 0 forks / 2026-09-25 / Apache-2.0 (**ARCHIVED**)
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, Rust (Rapier rigid-body engine); 55 classical/fluid/rigid-body physics MCP tools.
- **Features Touched (#2, #5, #6, #7, #8):** #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Classical textbook/rigid-body simulator MCP rather than research-grade numerical simulation tracking, and now archived.
- **Low-Star / Fork Signal:** Archived IBM Labs demo.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Archived and classical-mechanics toy scope.

#### 146. `Chenghao-Wu/MCP_LAMMPS`
- **Repo:** `Chenghao-Wu/MCP_LAMMPS` — https://github.com/Chenghao-Wu/MCP_LAMMPS
- **Stars / Forks / Last Push / License:** 13 ★ / 8 forks / 2025-12-27 / Apache-2.0 (**ARCHIVED**)
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python, RDKit/Packmol, LAMMPS; experimental MD MCP server.
- **Features Touched (#2, #5, #6, #7, #8):** #2, #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Early LAMMPS MD MCP prototype; officially archived.
- **Low-Star / Fork Signal:** Archived 2025 prototype.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Archived; `SimFlow` and `clio-kit` supersede it.

#### 147. `JianYang-Lab/SlurmSlim`
- **Repo:** `JianYang-Lab/SlurmSlim` — https://github.com/JianYang-Lab/SlurmSlim
- **Stars / Forks / Last Push / License:** 3 ★ / 0 forks / 2025-03-23 / None listed (**Author-deprecated**)
- **Category:** AI/MCP-HPC Bridge
- **Tech Stack:** Python; LLM/MCP Slurm memory-request estimator.
- **Features Touched (#2, #5, #6, #7, #8):** #8
- **How It Handles Non-Scalar Physics Runs & Artifacts:** Interesting narrow idea (predicting Slurm `--mem` from script + input sizes), but README displays an explicit *"WARNING: This project will no longer be updated"* banner and has no license.
- **Low-Star / Fork Signal:** Abandoned 2025 prototype.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Explicitly discontinued by author.

---

## 7. Architectural Takeaways & Recommended Borrow-List for Our Target Physics Harness

Synthesizing all **147 verified repositories** against `alphaXiv/OpenResearch#1403` and Features `#2, #5, #6, #7, #8`, **no single existing open-source tool solves the whole computational-physics research loop**—every major ecosystem excels at exactly one layer and leaves the rest untouched:

| Harness Requirement | Best Existing Prior Art to Borrow From (Phase 2 Deep Audit) | Concrete Pattern to Adopt |
|---|---|---|
| **Run Identity & Non-Git Logical Grouping (#2, #6)** | `glotzerlab/signac`, `smec-ethz/bamboost`, `balerat/sillon`, `aiidateam/aiida-workgraph` | Hash runs by **physical parameter statepoint** (not Git commit ancestry); group runs into mutable **Collections/Studies** linked by typed logical edges (`convergence_check_of`, `cross_method_check`, `regime_extension`). |
| **Hybrid Fast-Query + Heavy-Array Storage (#2, #5)** | `balerat/sillon`, `smec-ethz/bamboost`, `gradio-app/trackio`, `toolsforexperiments/labcore` | **SQLite (freezable to Parquet)** for instant human + AI-agent CLI/SQL queries over parameters, tags, and health statuses; **self-describing HDF5/Zarr (`DDH5`/`xarray` coords)** for heavy spectra/wavefunctions/fields so viewers auto-know independent vs. dependent axes. |
| **Non-Scalar Physics Run Cards (#2 — `#1403` #2)** | `glotzerlab/signac-dashboard`, `materialsproject/custodian`, `wengao65-svg/SimFlow`, `wjwei-handsome/Slurmer` | Composable run cards replacing scalar red/green parent deltas with: **(a) case/regime coverage grid**, **(b) declarative `result_contract` / `Validator` numerical health badges** (truncation convergence, residuals, unitarity/norm drift, Slurm memory/CPU efficiency), and **(c) compact auto-rendered observable plot + 1–2 line regime summary**. |
| **Interactive Data & Notebook Inspection (#5)** | `silx-kit/h5web` (+ `h5grove`), `rerun-io/rerun`, `marimo-team/marimo` + `marimo-pair`, `etienneschalk/scientific-data-viewer` | Embed **`@h5web/app`** (WebGL + `h5wasm` locally, `h5grove` slice-streaming over SSH so 50 GB HDF5 files never need full download); add lightweight `.npz` key/plot preview (`npyquick` spec); embed **`marimo` + `marimo-pair`** so human & agent co-debug pure-`.py` reactive analysis DAGs. |
| **Durable Remote SSH/Slurm Execution & Sync (#2, #8 — `#1403` #3)** | `xpluspro/Awaitless`, `WenzhuoXu/slurm-mcp`, `Charlie-Z-work/slurm-mcp-server`, `CSCfi/slurm-mcp`, `ksterx/srunx`, `ju-pixel/clusterpilot`, `ultimatile/crewster`, `glotzerlab/row` | Separate agent session from durable job lifecycle (`Awaitless`); enforce **MFA/fail2ban-safe ControlMaster + orphan watch adoption + Command Guard** (`Charlie-Z-work/slurm-mcp-server`), **TTL-cached `squeue`/`sacct`** (`CSCfi/slurm-mcp`), **hard core/RAM/job caps** (`eth-euler-hpc-mcp`), unified Slurm + bare GPU box ledger (`WenzhuoXu/slurm-mcp`), and **declarative `retrieve_list` / `rsync` artifact pull-back** (`aiida-core`, `skypilot`, `clusterpilot`, `crewster`) **before** any remote folder pruning! |
| **Agent Scientific Tooling & Safety Gates (#8)** | `iowarp/clio-kit`, `wengao65-svg/SimFlow`, `RIKEN-RCCS/HPC-Agentic-SDK`, `MSKazemi/aobench`, `MSKazemi/novafabric`, `pyiron/semantikon` | Ship built-in **`hdf5` + `slurm` + `lmod`** MCP tools (`clio-kit`) so agents inspect slices of remote HDF5 files without dump-scripts; enforce verification contracts (`SimFlow`), unit/dimension type checks (`semantikon`), RBAC/login-node guardrails (`aobench`), and replayable Run Capsules (`novafabric`). |
| **Reference-Aware Workspace Cleanup & Archiving (#7)** | `calkit/calkit`, `datalad/datalad`, `treeverse/dvc`, `dirkpetersen/froster`, `snakemake/snakemake` | Bind manuscript `.tex`/Quarto figures and logical knowledge-graph nodes explicitly to run IDs (`calkit`); classify outputs as `ephemeral`/`temp` vs. `canonical`/`protected` (`snakemake`/`dtool`); require checksummed cold-archive verification (`froster` / `datalad drop`) before deleting remote scratch or outdated local sweeps! |
