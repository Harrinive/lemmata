# Source-Code Audit: `Daviddjddu/Autonumerics`

- **URL:** https://github.com/Daviddjddu/Autonumerics
- **Audited Commit:** `adc25f7` (`2026-07-29`)
- **Verified License:** **Unlicensed (All Rights Reserved by default)** — no `LICENSE*` or `COPYING*` file exists anywhere in the repository, and neither `README.md`, `RESULTS_GUIDE.md`, `benchmarks/README.md`, nor any source header declares a license. `requirements.txt:1-5` lists five permissive BSD/PSF/Apache-2.0 Python packages (`matplotlib`, `numpy`, `openai`, `pandas`, `scipy`) with no commercial/watermark traps (`openai` is unused in code).
- **Track:** `Tier-2` — `Tier-2: Physics / Formal Math / Governance Micro-Gems`
- **Primary Stack:** Pure Python 3.10+ (~23.5k LOC across 65 `.py`/`.sh` files; no `pyproject.toml`), stdlib `urllib.request` REST LLM client (`openai`, `anthropic`, `google`), NumPy + optional SciPy (`scipy.special`), Pandas/Matplotlib (ablation charts only), `unittest` (33 offline tests), 9,843 frozen benchmark/result artifacts in-tree
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `M` (clean-room re-implementation & symbolic generalization of its verification, AST field-capture, oracle anti-leakage, and blind-evaluator patterns under an explicit permissive license; `XL` if attempting to fork the repo into a general physics workbench)

---

## 1. Executive Verdict

`Daviddjddu/Autonumerics` is a headless, single-machine Python PDE solver-generation pipeline (`Formulator → Planner → Deterministic Plan Evaluator → LLM Selector → Coarse-to-Fine NumPy Coder/Critic → Analytic/Residual Evaluator → Reasoner`) bundled with an isolated oracle-free Blind Evaluator sidecar, Benchmark-200 catalog, and 9,843 archived experiment files. Its standout micro-gems directly answer Phase 1's architectural question: **(1) evaluator-owned term-balanced PDE residual verification** that refuses to trust candidate-returned residuals, reconstructs `u_t` independently via two-replay backward differencing, and uses AST instrumentation to expose unreturned multi-field variables without mutating frozen code; **(2) defense-in-depth oracle anti-leakage** combining recursive JSON stripping, AST executable-access scanning, and deterministic SHA-256 alias shuffling; and **(3) a rubric-validated Blind Evaluator sidecar** with `O_EXCL`+`fsync` non-clobbering writes and pre-execution CFL/diffusion plan screening. However, source inspection uncovers five hard walls: the repo is **completely unlicensed**, its root `frozen_artifacts_manifest.json` **fails `verify_manifest` out-of-the-box on a fresh `git clone`** due to `.gitattributes` CRLF→LF normalization of 33 CSVs plus a missing `.gitignore` (immediately breaking `./scripts/run_blind_evaluator.sh`), the term-balanced residual evaluator is **hardcoded to 8 PDE IDs** rather than symbolic, untrusted LLM solver code runs via **unsandboxed in-process `exec()`** with `np.nan_to_num` prompt instructions that mask blow-ups, and there is zero GUI workbench, side-chat tree, knowledge graph, or HPC/Slurm support. **Takeaway:** Do **not** fork or directly vendor (no license, narrow 8-PDE coverage, no workbench); **clean-room re-implement and generalize** its term-balanced residual protocol, two-replay time-derivative check, AST field-capture hook, oracle anti-leakage sanitizer, and blind-evaluator schema contract inside a sandboxed harness.

---

## 2. Verified Architecture & Code Map

```text
Daviddjddu/Autonumerics/
├── README.md, RESULTS_GUIDE.md                 # Run & manuscript-audit guides (no LICENSE file)
├── requirements.txt                            # 5 unpinned deps: matplotlib, numpy, openai (unused), pandas, scipy
├── .gitattributes                              # "* text=auto" (normalizes 33 CRLF CSVs -> breaks frozen manifest!)
├── .DS_Store                                   # macOS Finder artifact tracked in Git HEAD (.gitignore absent)
├── frozen_artifacts_manifest.json (2.81 MB)    # SHA-256 + size inventory of 9,943 files (drifted vs. Git HEAD)
├── scripts/ (8 bash wrappers)                  # _env.sh, run_main.sh, run_batch.sh, run_*_ablation.sh,
│                                               # run_blind_evaluator.sh, recompute_residuals.sh, run_tests.sh
├── benchmarks/ (11 files)
│   ├── benchmark_200_v1.json, Benchmark-200.py # Frozen 200-PDE catalog (24 Original + 25 Hard + 151 general)
│   ├── benchmark_200_v1_manifest.json          # Version 1.0.0 SHA-256 manifest + replacement policy
│   ├── build_release_benchmark.py (299 LOC)    # Deterministic spec-only catalog builder
│   ├── validate_benchmark.py (84 LOC)          # Verifies 200 unique IDs, hashes, and Original-24/Hard-25 parity
│   └── provenance/                             # Pre-release catalog, source_trace.csv, math_audit.csv
├── implementation/
│   ├── main_pipeline/ (16 .py files)
│   │   ├── runner_single_prob.py (1,857 LOC)   # Monolithic 6-stage orchestrator, in-process exec + SIGALRM
│   │   ├── runner_multi_prob.py (269 LOC)      # Sequential batch driver + merged API cost ledger
│   │   ├── formulator_v3.py (777 LOC)          # NL -> JSON PDE spec extractor + schema/domain repair + features
│   │   ├── pde_spec_sanitizer.py (83 LOC)      # Recursive key + regex anti-leakage stripper
│   │   ├── planner_agent_v2.py (612 LOC)       # LLM plan generator + 16-entry hardcoded textbook "RAG" stub
│   │   ├── plan_evaluator.py (330 LOC)         # Deterministic stability/geometry/resolution/cost pre-screener
│   │   ├── plan_selector_v2.py (432 LOC)       # Pre-exec LLM scorer + post-exec LLM selector + JSON repair
│   │   ├── coder_agent_v3_robust.py (354 LOC)  # Pure-NumPy codegen prompt (contains nan_to_num masking bug)
│   │   ├── critic_agent_v2.py (117 LOC)        # Stateless error-repair prompt (also mandates nan_to_num)
│   │   ├── reasoning_agent.py (124 LOC)        # Post-selection narrative report (≤420 words)
│   │   ├── analytic_utils.py (502 LOC)         # Multi-D/multi-field explicit & implicit eval() reference checker
│   │   ├── residual_metrics.py (123 LOC)       # Evaluator-side metric adapter (demotes solver residual to legacy)
│   │   ├── recompute_term_balanced_residuals.py (1,249 LOC) # 8-PDE independent two-replay + AST residual sidecar
│   │   ├── llm_utils.py (459 LOC)              # Stdlib urllib wrapper (OpenAI/Anthropic/Google) + cost tracker
│   │   └── problem_lists_0125.py (1,567 LOC), Harder_problems_25.py (572 LOC)
│   ├── blind_evaluator/ (18 files, incl. 3 tracked __pycache__/*.cpython-313.pyc)
│   │   ├── blind_evaluator/
│   │   │   ├── integrity.py (106 LOC)          # SHA-256 repo manifest builder, digest, and verifier
│   │   │   ├── sanitize_inputs.py (183 LOC)    # Whitelist sanitizer + AST executable oracle-access checker
│   │   │   ├── read_existing_artifacts.py (279 LOC) # Read-only pool loader + deterministic alias shuffler
│   │   │   ├── schemas.py (62 LOC)             # Authoritative public selection schema validator
│   │   │   ├── blind_evaluator_agent.py (69 LOC) # Deterministic offline execution-metadata baseline
│   │   │   ├── agent_blind_evaluator.py (277 LOC) # OpenAI-only rubric-enforced blind judge + prompt hash
│   │   │   ├── prompts/{v2,v3_rank_contract}.txt # Blind evaluation rubric forbidding plan-only/density bias
│   │   │   ├── run_blind_evaluator.py (191 LOC) # CLI w/ before/after manifest guard & O_EXCL+fsync writes
│   │   │   ├── run_blind_evaluator_batch.py (423 LOC) # OpenAI Batch API prepare/submit/collect driver
│   │   │   ├── solver_replay_timing.py (219 LOC), solver_replay_worker.py (38 LOC) # Subprocess timing replay
│   │   │   └── tests/test_sidecar.py (470 LOC) # 18 offline unit tests
│   │   └── blind_evaluator_analysis/           # Read-only oracle-vs-blind agreement & error-rank comparators
│   ├── residual_evaluation/ (9 files)
│   │   ├── residual_metrics.py (123 LOC), recompute_term_balanced_residuals.py (1,249 LOC) # Byte-identical copies!
│   │   ├── recompute_direct_gpt_residuals.py (459 LOC), aggregate_original24_residual_quality.py (575 LOC)
│   │   ├── reaggregate_hard25_execution_only.py (829 LOC), generate_summary_tables.py (1,072 LOC)
│   │   └── tests/{test_recompute_term_balanced_residuals,test_release_artifacts,test_residual_pipeline_contract}.py
│   └── ablations/ (8 files)                    # runner_ablation_study.py (1,722 LOC), run_coarse_mechanism_ablation.py
│                                               # (1,091 LOC), original24/hard25_ablation.sh (macOS caffeinate)
├── validation/codepde_standalone_checks/ (25 files) # 5 hand-written NumPy scripts + .npy trajectories
└── results/ (9,843 archived files)             # paper_result_0711/ (RESULTS_MANIFEST.json + frozen runs) & provenance/
```

| Architectural Layer | Exact Source Locations |
|---|---|
| **Backend / Orchestration** | `implementation/main_pipeline/runner_single_prob.py:1272-1818` (`run_problem`), `runner_multi_prob.py:158-266`, `implementation/ablations/runner_ablation_study.py:42-200`, `run_coarse_mechanism_ablation.py:310-455` |
| **Storage / State / Provenance** | Plain JSON/CSV per-run directories (`runner_single_prob.py:1292-1306, 1781-1802`), `results/paper_result_0711/RESULTS_MANIFEST.json:1-74`, `frozen_artifacts_manifest.json`, `implementation/blind_evaluator/blind_evaluator/integrity.py:40-106`, `run_blind_evaluator.py:19-38` (`O_EXCL`+`fsync`), `benchmarks/validate_benchmark.py:30-80` |
| **Verification & Anti-Leakage** | `implementation/main_pipeline/recompute_term_balanced_residuals.py:68-217, 560-1089`, `residual_metrics.py:59-123`, `analytic_utils.py:89-502`, `plan_evaluator.py:112-295`, `pde_spec_sanitizer.py:5-83`, `blind_evaluator/sanitize_inputs.py:10-183`, `agent_blind_evaluator.py:90-227` |
| **Agent Runtime & LLM Plumbing** | `implementation/main_pipeline/llm_utils.py:27-208, 225-459` (stdlib `urllib.request` for OpenAI/Anthropic/Google + cost ledger), `formulator_v3.py:690-777`, `planner_agent_v2.py:213-385`, `plan_selector_v2.py:368-432`, `coder_agent_v3_robust.py:7-354`, `critic_agent_v2.py:7-117` |
| **UI / Windowing / Media** | **None (headless CLI only).** Offline table/chart outputs only: `implementation/residual_evaluation/generate_summary_tables.py:496-905, 1025-1043` (`.md`/`.tex`), `implementation/ablations/runner_ablation_study.py:358-405` (18 Matplotlib bar PNGs) |
| **Remote / HPC Execution** | **None.** Local execution only (`implementation/ablations/original24_ablation.sh:11-15` wraps `python3` in macOS `caffeinate -dimsu`); OpenAI Batch API in `blind_evaluator/run_blind_evaluator_batch.py:36-99` is LLM-only |
| **Plugin / Extension Hooks** | Per-stage model env/CLI routing (`llm_utils.py:245-255`, `runner_multi_prob.py:17-26`), `LLM_PRICE_OVERRIDES_JSON` (`llm_utils.py:31-47`), injectable `requester` callback (`agent_blind_evaluator.py:264-275`), JSON benchmark catalogs (`benchmarks/benchmark_200_v1.json`) |

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **2** | Stdlib `urllib.request` wrapper supports 3 REST providers (`openai`, `anthropic`, `google`), per-stage `LLM_MODEL_<STAGE>` routing, reasoning effort, and cross-provider cost accounting (`llm_utils.py:27-255, 280-459`), with harness-owned plain-JSON state. Docked to `2`: zero external agent CLI/protocol adapters (no Claude Code, Codex, OpenCode, Gemini CLI, ACP, or MCP), `response_format` is OpenAI-only (`formulator_v3.py:737`, `plan_selector_v2.py:129-132`), and Blind Evaluator hard-locks to OpenAI HTTP/Batch endpoints (`agent_blind_evaluator.py:230-261`, `run_blind_evaluator_batch.py:36-99`). |
| **#2 Physics Sim Tracker** | **3** | Tracks PDE specs, pre-execution multi-axis scores (`plan_evaluator.py:257-295`), coarse/dense retry metadata, explicit/implicit errors, per-term balanced PDE residuals (`recompute_term_balanced_residuals.py:576-590, 701-705, 839-865`), and paired ablation tables into Git-diffable JSON/CSV/LaTeX (`generate_summary_tables.py:908-1044`). Docked from `4`: flat single-round runs with no iterative refinement DAG, no saved solution field arrays (`read_existing_artifacts.py:223-229` notes `solution_array` missing; `coder_agent_v3_robust.py:139-140`), no run-comparison UI or observable field plots, and no HPC sync. |
| **#3 Subagents Tracker** | **1** | Fixed synchronous pipeline of 6 LLM role prompts (`runner_single_prob.py:1308-1776`). Only ablation scripts spawn `multiprocessing.get_context("spawn")` workers for branch/problem timeouts (`run_coarse_mechanism_ablation.py:37-39, 430-442, 553-562`), while the main pipeline runs untrusted solvers in-process via `exec()` + `signal.SIGALRM` (`runner_single_prob.py:1112, 1215-1232`). Zero subagent hierarchy, zero concurrent worktrees, zero PGID reaping, and zero live streaming telemetry. |
| **#4 Side-Chat Tree** | **0** | Absent: every LLM invocation is a stateless 2-message (`system` + `user`) HTTP request (`llm_utils.py:297-300, 341-343, 385-390`). Critic repairs (`critic_agent_v2.py:104-117`) and Formulator retries (`formulator_v3.py:730-767`) rebuild a fresh prompt with no chat history, branching tree, recursive side chats, or distill/merge-back path. Only passive cached-token cost telemetry exists (`llm_utils.py:318-326, 357-366`). |
| **#5 Explorer & Multi-Media** | **1** | Zero interactive file explorer, editor, path tracing, or HDF5/NPZ/Parquet/LaTeX viewer. Earns `1` for offline rendering of Markdown/LaTeX result tables (`generate_summary_tables.py:496-905, 1025-1043`), 18 aggregate Matplotlib bar PNGs (`runner_ablation_study.py:358-405`), and `.npy`/transient `.npz` array I/O (`recompute_term_balanced_residuals.py:147`). Solvers are explicitly forbidden from plotting (`coder_agent_v3_robust.py:250`). |
| **#6 Logical Knowledge Graph** | **1** | No typed claim/derivation knowledge graph, spatial canvas, or transitive staleness propagation. Earns `1` for flat benchmark-to-parent provenance CSVs/manifests (`benchmarks/build_release_benchmark.py:36-50`, `benchmarks/provenance/source_trace.csv`) and a 16-entry hardcoded textbook citation stub (`planner_agent_v2.py:291-385`, whose docstring admits *"replace this with vector DB retrieval"*). |
| **#7 File Org & Safe GC** | **2** | Structured per-run artifact directories (`runner_single_prob.py:1292-1802`), strict read-only separation between `results/` and `outputs/` (`README.md:108-109`), `O_EXCL`+`fsync` non-clobbering writes (`run_blind_evaluator.py:19-30`), `FileExistsError` re-run guards (`recompute_term_balanced_residuals.py:1126-1127`), and automated local-path leakage linting (`scripts/run_tests.sh:16-25`). Held at `2`: zero workspace GC/soft-trash, tracked `.DS_Store` and 3 `.pyc` files in Git, missing `.gitignore`, verbatim 1,372-LOC file duplication across directories, and 9,843 raw result files checked directly into Git. |
| **#8 Physics-Specific (#8a–#8i)** | **4** | Strong numerical-PDE verification gems: evaluator-owned term-balanced residual with per-term norms & multi-equation RMS (`recompute_term_balanced_residuals.py:576-865`, `residual_metrics.py:59-123`), independent two-replay `u_t` verification (`979-1053`), AST hidden-field capture (`68-116`), explicit/implicit analytic checking with polar/Cartesian alignment & non-rectangular domain masks (`analytic_utils.py:154-264`, `runner_single_prob.py:879-957`), pre-execution CFL/diffusion screening (`plan_evaluator.py:112-295`), NumPy warning traps (`runner_single_prob.py:1119-1131`), explicit non-positivity exclusion of Darcy (`generate_summary_tables.py:453-473`), and oracle-free blind judging (`agent_blind_evaluator.py:90-227`). Kept from `5` by hardcoded 8-PDE residual coverage (no SymPy/symbolic operator parser), `nan_to_num`/`dtype=float` coder prompt anti-patterns (`coder_agent_v3_robust.py:258-261`), no mesh-refinement order-of-accuracy/conservation checks, pure-NumPy restriction, and stub RAG. |
| **A1 Frontend UI/UX & Workbench Polish** | **0** | Absent: pure CLI/bash scripts printing stdout progress logs. Zero web/desktop UI, zero TUI, zero split panes, multi-window pop-outs, draft persistence, or local file-explorer tracing. |
| **A2 Remote Control (`C → A → B`)** | **0** | Absent: no persistent headless daemon or remote UI control plane (`C → A`), and zero SSH/Slurm/HPC dispatch (`A → B`). Ablation scripts rely on local macOS `caffeinate -dimsu` (`implementation/ablations/original24_ablation.sh:11-15`). |
| **A3 Forkability & Rebase Cost** | **3** | Readable ~23.5k-LOC pure-Python codebase with cleanly isolated leaf modules (`integrity.py`, `sanitize_inputs.py`, `pde_spec_sanitizer.py`, `plan_evaluator.py`, `analytic_utils.py`, `schemas.py`) and 33 fast offline tests (`scripts/run_tests.sh`). Offset by missing `pyproject.toml`, manual `PYTHONPATH` wiring, verbatim duplication of `residual_metrics.py` + `recompute_term_balanced_residuals.py`, heavy runner duplication (`1,857` / `1,722` / `1,091` LOC), 133 lines of dead code (`runner_single_prob.py:554-685`), and 9,843 checked-in result files. |
| **A4 Plugin / Extension Surface** | **2** | Supports per-stage model env vars (`llm_utils.py:245-255`), `LLM_PRICE_OVERRIDES_JSON` (`31-47`), injectable Blind Evaluator `requester` (`agent_blind_evaluator.py:264-275`), and JSON benchmark catalogs. Zero plugin/tool-hook registry, zero MCP/ACP surface, hardcoded 8-PDE `EVALUATORS` map (`recompute_term_balanced_residuals.py:922-931`), hardcoded `EXPERIMENT_ROOTS` (`49-54`), and problem-ID metadata patches baked into `runner_single_prob.py:277-324`. |
| **A5 License & Packaging** | **1** | **Unlicensed** (no `LICENSE` file or license declaration anywhere → all rights reserved). `frozen_artifacts_manifest.json` fails `verify_manifest` out-of-the-box on `git clone` (`ok: False`, breaking `./scripts/run_blind_evaluator.sh`). Missing `pyproject.toml`, unpinned `requirements.txt` with unused `openai`, committed `.DS_Store`/`.pyc`, and broken standalone `saved_solver_*_run.py` scripts (`NameError` at `runner_single_prob.py:418`). |
| **A6 Safety & Data-Loss Invariants** | **2** | Strong evaluation-integrity invariants (`O_EXCL`+`fsync` exclusive writes in `run_blind_evaluator.py:19-30`, AST oracle-access scanner in `sanitize_inputs.py:99-132`, before/after SHA-256 frozen-input guards in `recompute_term_balanced_residuals.py:1129-1217` and `generate_summary_tables.py:971, 1015-1019`). Severely compromised by **unsandboxed in-process `exec()`** of LLM-generated code (`runner_single_prob.py:1112`) and uncontained subprocess `exec()` (`recompute_term_balanced_residuals.py:128`, `solver_replay_worker.py:20`) with full host filesystem/network/`OPENAI_API_KEY` access, escapable `eval()` with `{"__builtins__": {}}` (`analytic_utils.py:192, 294, 492`, `runner_single_prob.py:924`), `nan_to_num` instability masking (`coder_agent_v3_robust.py:258-261`), no PGID reaping on timeouts, and broken root manifest on clone. |

---

## 4. Source-Code Probe Findings

### Phase 1 Priority Deep-Dive: PDE Residual Verification & Frozen Manifests

1. **Evaluator-Owned Term-Balanced PDE Residual Engine (`#8a`, `#2`):**
   - **Anti-gaming separation:** `implementation/main_pipeline/residual_metrics.py:59-83` refuses to trust candidate-returned `result["residual"]`, storing it strictly as `legacy_solution_normalized_residual` with `candidate_returned_residual_used: False` (verified by unit tests in `implementation/residual_evaluation/tests/test_recompute_term_balanced_residuals.py:95-123`). This directly counters an anti-pattern present in the repo's own `coder_agent_v3_robust.py:216-217`, which permits returning a zero residual array as a last resort.
   - **Scale-invariant per-term normalization:** `recompute_term_balanced_residuals.py:576-590` computes `||sum_j T_j(u_h) - f||_L2 / (sum_j ||T_j(u_h)||_L2 + ||f||_L2 + 1e-12)` (`NORMALIZATION_EPSILON = 1e-12`), logging each individual term norm in `term_l2_norms` and combining multi-equation systems (2-field Gray-Scott at `679-705`, 3-equation 1D Compressible Navier-Stokes mass/momentum/energy at `815-847`) via RMS across equations.
   - **Independent two-replay `u_t` & non-invasive AST field capture:** For time-dependent PDEs (`979-1053`), the evaluator executes the frozen solver twice—at `final_time` and at `previous_time = final_time - delta_t` (checking both observed timestamps against tolerances, `984-991, 1014-1022`)—to compute `(u - u_previous) / delta_t` without trusting solver-reported time derivatives. When a solver only returns `u` for a coupled system, `_ExposeReturnedFields` (`ast.NodeTransformer`, `68-116`) injects `locals().get(field)` (`v`, or `rho, v, p`) into `solve_pde`'s return dict in memory without modifying the frozen `.py` file. It even detects frozen benchmark parameter drift (`Gamma=5.0` vs. `Gamma=5/3` in prose, `848-864`).
   - **Hard walls verified in code:**
     - **Hardcoded to 8 PDEs (`EVALUATORS`, `31-45, 922-931`):** Only 3 Original-24 and 5 CodePDE-5 problem IDs have evaluators; any other PDE returns `status="unsupported_problem"` (`1070-1075`) and leaves `relative_residual=None`. There is no SymPy/CAS or symbolic operator parsing.
     - **Low-order fixed stencils:** Uses first-order backward time differencing and 2nd-order central periodic differences (`_d1_periodic`, `_d2_periodic`, `560-570`) across all 7 evolution PDEs, which introduces significant discretization error on shocks (Compressible NS) or 4th-order operators (Cahn-Hilliard), and drops boundary rows/columns in Darcy (`slice(1, -1)`, `912`).
     - **Verbatim code duplication:** Both `residual_metrics.py` (123 LOC) and `recompute_term_balanced_residuals.py` (1,249 LOC) are duplicated byte-for-byte in `implementation/main_pipeline/` and `implementation/residual_evaluation/`.

2. **Frozen Artifact Manifests & Verified Out-of-the-Box Failure (`A5`, `A6`, `#7`):**
   - **Design:** `implementation/blind_evaluator/blind_evaluator/integrity.py:40-106` computes deterministic SHA-256 + `size_bytes` inventories over all non-excluded files (explicitly ignoring `.DS_Store`, `__pycache__`, `.pytest_cache`, `outputs`, and sidecar output dirs). `run_blind_evaluator.py:62-65, 136-138`, `recompute_term_balanced_residuals.py:1129-1217`, and `generate_summary_tables.py:971, 1015-1019` verify before-and-after hashes and raise `RuntimeError` on any mutation. Similarly, `benchmarks/validate_benchmark.py:30-80` validates SHA-256 digests of `benchmark_200_v1.json` and `Benchmark-200.py` against `benchmark_200_v1_manifest.json`.
   - **Verified breakage on pristine `git clone` (`HEAD` = `adc25f7`):** Executing the exact verification snippet from `RESULTS_GUIDE.md:101-110` returns **`ok: False`** (`added: ['.gitattributes']`, `removed: ['.gitignore']`, `changed: [33 CSV files under results/paper_result_0711/]`). Direct byte inspection confirms the exact root cause: Python's `csv.writer` (`runner_single_prob.py:353`) wrote `\r\n` (CRLF) CSVs when `frozen_artifacts_manifest.json` was generated (e.g., `advection_2d_periodic_sin/stability_vs_outcome.csv`: 946 bytes, SHA-256 `5bb3a1fa...`), after which `.gitattributes` (`* text=auto`) normalized all 33 CSVs to `\n` (LF, 940 bytes, SHA-256 `8b209b12...`) and `.gitignore` was dropped without regenerating the manifest. Because `scripts/run_tests.sh:8-27` omits `verify_manifest`, all 33 unit tests pass while the README's own `./scripts/run_blind_evaluator.sh` smoke test (`README.md:191-195`) crashes immediately on `before["ok"]`.

### Balanced Probes Across Remaining Axes

3. **Data Model & Graph Schema (`#2`, `#6`):**
   - **Git-diffable plain JSON/CSV (no opaque DB):** Each run emits self-contained plain JSON/CSV artifacts (`pde_spec.json`, `plans_raw.json`, `plan_evaluations.json`, `evaluated_plans.json`, `stability_vs_outcome.csv`, `final_decision.json`, `run_manifest.json`, `api_cost_report.json` in `runner_single_prob.py:1299-1802`). There is no Git-branch lock-in, no SQLite/Postgres DB, and no spatial layout state—but also no multi-run lineage graph, no typed claim ontology, and no persisted solution arrays (`u` is dropped after metric computation).
   - **Non-reportable exclusion provenance:** `generate_summary_tables.py:453-473` and `test_release_artifacts.py:62-123` demonstrate a clean scientific governance pattern: retaining the raw Darcy evaluation record (`0.9997859...`) in `evaluations/codepde5/summary.json` while setting `reportable: false`, `term_balanced_relative_residual: null`, and emitting an explicit non-positivity-preserving exclusion note in JSON, Markdown, and LaTeX tables.

4. **Run Cards, Metric Coupling & Numerical Health Checks (`#2`, `#8a`):**
   - **Multi-axis pre-execution screening:** `plan_evaluator.py:112-295` computes deterministic scores across 5 axes (`stability`, `geometry`, `resolution`, `cost`, `operator_compatibility`), explicit diffusion ratios `dt * diff_coeff * d / dx^2` (`221-232`), transport CFL proxies `dt * speed / dx` (`233-244`), and memory snapshot burden `grid_points * Nt` (`82, 95-100`). Caveat: `_numeric_parameter_scale` (`41-51, 234`) matches substring tokens like `"c"` or `"u"` inside parameter keys, risking false parameter matches (e.g., `nu`/`mu`), and all classification is keyword-based (`127-133`).
   - **Analytic & implicit evaluation:** `analytic_utils.py:89-502` supports multi-field explicit expressions, implicit relations `F(u, x, t) = 0`, SciPy special functions (`jv`/`erf`/`gamma`, `48-66`), automatic Cartesian↔polar coordinate aliasing (`154-164, 246-264`), and geometric domain masks (`runner_single_prob.py:879-957`).
   - **Verified numerical anti-patterns:**
     - `coder_agent_v3_robust.py:258-261` and `critic_agent_v2.py:36-38` instruct the LLM to end every solver with `u = np.nan_to_num(np.asarray(u, dtype=float), nan=0.0, posinf=1e6, neginf=-1e6)`. This silently truncates complex-valued PDEs (e.g., Schrödinger) and masks blow-ups from the `np.all(np.isfinite(u_val))` stability guard (`runner_single_prob.py:1156`).
     - `runner_single_prob.py:1121` traps `np.errstate(under="warn")` as `NumericalInstabilityError`, which can false-positive on benign underflow in exponential tails.
     - `reasoning_agent.py:17` still defines `Relative Residual` using the legacy solution-magnitude normalization rather than term-balanced normalization.

5. **Chat Tree & Prompt Builder (`#4`):**
   - Strictly stateless 2-message completions (`llm_utils.py:297-300, 341-343, 385-390`). Zero branching, recursive side chats, or merge-back.
   - `plan_selector_v2.py:168-238` has a practical JSON-repair helper that escapes stray LaTeX backslashes (`\Omega`, `\ `) before invoking a single LLM repair call.

6. **Agent Protocol & Subagent Lifecycle (`#1`, `#3`):**
   - **LLM wrapper:** `llm_utils.py:225-459` cleanly abstracts OpenAI, Anthropic, and Google REST APIs with zero SDK lock-in (`urllib.request`) and thread-safe token/cost accounting (`27-208`). No MCP, ACP, or coding-agent CLI adaptation exists.
   - **Execution & timeout hazards:**
     - Main runner (`runner_single_prob.py:1112, 1215-1232`) executes generated code in-process with `signal.SIGALRM` (Unix-only, unsafe against C-level hangs/segfaults, zero memory/FS/network isolation).
     - `runner_single_prob.py:1251-1256` accepts `abort_on_instability=True` during coarse pre-checks (`1476`) yet only prints a log line instead of aborting!
     - Ablation runners (`run_coarse_mechanism_ablation.py:37-39, 430-442, 553-562`) isolate branches in `spawn` processes with `terminate()` → 10s `join()` → `kill()`, but never set `start_new_session=True` or kill process groups (`os.killpg`), so nested residual-replay subprocesses can survive branch timeout.

7. **Workbench UI/UX, Scientific Media & Remote/HPC (`#5`, `A1`, `A2`):**
   - Completely headless local CLI (`scripts/*.sh`). No browser/desktop/TUI workbench, no interactive plot/HDF5/NPZ/Parquet viewer, no remote daemon, and no Slurm/SSH orchestration (`original24_ablation.sh:11-15` uses macOS `caffeinate -dimsu`).
   - **Confirmed runtime bug in saved standalone solver scripts:** `_build_runnable_solver_script()` (`runner_single_prob.py:410-418`) invokes `strip_evaluator_only_solution_data(_load_json(pde_spec_path))` without importing `strip_evaluator_only_solution_data`, and defaults `--pde-spec`/`--plan` to `pde_spec.json`/`plan.json` while `_save_runnable_solver_artifacts` (`471-472`) saves `saved_solver_Dense_R1_pde_spec.json`/`saved_solver_Dense_R1_plan.json`. `_validate_saved_solver_script` (`488-497`) only calls `python -m py_compile` (hardcoded `python`, syntax only), letting this `NameError` ship into archived `saved_solver_Dense_R*_run.py` files (verified at `results/paper_result_0711/original24_main_pipeline/gray_scott_2d_periodic/code/plan_plan_fd_cn_100x100/saved_solver_Dense_R1_run.py:174`).

8. **Workspace Hygiene, Oracle Isolation & Safety Invariants (`#7`, `A6`):**
   - **Strongest patterns:**
     - `implementation/blind_evaluator/blind_evaluator/sanitize_inputs.py:99-132`: `assert_no_oracle_code_access()` walks the Python AST to reject imports, dict subscripts, `.get()`, `getattr()`, and `open()` referencing 40 prohibited oracle tokens while ignoring benign comments.
     - `read_existing_artifacts.py:77-118`: SHA-256 content-verified artifact matching and deterministic `sha256(f"{seed}:{problem_id}")` candidate alias shuffling.
     - `run_blind_evaluator.py:19-30, 121-134`: Exclusive `os.O_WRONLY | os.O_CREAT | os.O_EXCL` + `os.fsync` writes with rollback cleanup if private alias-map persistence fails.
     - `agent_blind_evaluator.py:90-227` + `prompts/agent_blind_evaluator_v2.txt:14-61`: Strict contract validation enforcing non-plan evidence for accepted candidates, gap-free dense ranks (`1..K`), exact component-score summation, anti-density-bias declaration (`resolution_evidence`), and abstention only when every candidate fails the hard validity gate.
   - **Critical safety gaps:** Unsandboxed `exec()` of untrusted LLM code (`runner_single_prob.py:1112`, `recompute_term_balanced_residuals.py:128`, `solver_replay_worker.py:20`) with inherited API keys in `os.environ`; `eval()` with `{"__builtins__": {}}` on expressions (`analytic_utils.py:192, 280, 294, 492`, `runner_single_prob.py:924`, `recompute_term_balanced_residuals.py:893`); tracked `.DS_Store` + 3 `.cpython-313.pyc` files in Git; and 133 lines of unreachable dead code in `runner_single_prob.py:554-685`.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **Fork Assessment (`XL` effort — DO NOT FORK):**
  - **Legal blocker:** Missing `LICENSE` file prohibits forking/redistribution without explicit author permission.
  - **Technical walls:** Monolithic duplicated runners (`runner_single_prob.py`, `runner_ablation_study.py`, `run_coarse_mechanism_ablation.py`), hardcoded 8-PDE residual evaluators, no OS sandbox, no UI/remote/HPC/graph/chat-tree architecture, and 9,843 archived result files inside the repo. Building a general physics workbench by forking here would mean rewriting >90% of the repository.
  - **Rebase risk:** Low upstream churn (paper artifact snapshot frozen `2026-07-29`), but no packaged API boundary (`PYTHONPATH` scripts only) and verbatim duplicated files create immediate internal drift.

- **Extend / Compose Without Forking (Not Recommended Directly):**
  - Only narrow extension seams exist: per-stage `LLM_MODEL_<STAGE>` env overrides (`llm_utils.py:245-255`), custom `requester` injection into `agent_blind_evaluator.evaluate_bundle()` (`agent_blind_evaluator.py:264-275`), and adding entries to `benchmarks/benchmark_200_v1.json`. Because of the missing license, broken root manifest on clone, and hardcoded 8-PDE `EVALUATORS`, direct composition is blocked.

- **Borrow / Clean-Room Re-Implement (`M` effort — RECOMMENDED PATH):**
  Re-implement these exact verified patterns cleanly under a permissive license inside a sandboxed (`bwrap`/container) physics harness:
  1. **Evaluator-Owned Term-Balanced Residual + Two-Replay `u_t` + AST Field Capture** (modeled on `implementation/main_pipeline/residual_metrics.py:59-123` and `recompute_term_balanced_residuals.py:68-116, 576-590, 979-1053`): Upgrade from 8 hardcoded PDE functions to a SymPy/JAX symbolic residual compiler + higher-order/spectral/FV stencils + OS sandbox + PGID cleanup, while keeping the core invariants (`candidate_returned_residual_used: False`, per-term norm normalization, independent timestamp-verified two-replay `u_t`, and non-invasive AST capture).
  2. **AST + Whitelist Oracle Anti-Leakage & Blind Evaluation Sidecar** (modeled on `implementation/blind_evaluator/blind_evaluator/sanitize_inputs.py:10-183`, `read_existing_artifacts.py:114-118`, `agent_blind_evaluator.py:90-227`, `run_blind_evaluator.py:19-30`, and `prompts/agent_blind_evaluator_v2.txt:14-61`): Re-implement the AST executable-access checker, deterministic alias shuffler, `O_EXCL`+`fsync` locked selection output, and rubric schema contract (banning plan-only and raw-grid-density bias) routed through a provider-agnostic LLM/agent core.
  3. **Frozen Artifact Manifest Guard with Line-Ending Hygiene** (modeled on `implementation/blind_evaluator/blind_evaluator/integrity.py:40-106` and `benchmarks/validate_benchmark.py:30-80`): Keep before/after SHA-256 verification and `.DS_Store`/cache exclusions, but enforce LF-only CSV writes (`lineterminator="\n"`) and wire `verify_manifest` directly into CI/test scripts so `.gitattributes` drift cannot go undetected.
  4. **Pre-Execution Physics Stability & Memory Screener** (modeled on `implementation/main_pipeline/plan_evaluator.py:71-295`): Generalize its deterministic CFL/parabolic-ratio/geometry/snapshot-memory screening into a structured spec-driven check (replacing fragile substring parameter matching with typed parameter metadata).
  5. **Non-Reportable Provenance Exclusion Pattern** (modeled on `implementation/residual_evaluation/generate_summary_tables.py:453-473` and `tests/test_release_artifacts.py:62-123`): Retain raw failed/unphysical evaluations in provenance stores while programmatically nulling reportable table cells with explicit physical exclusion reasons.
