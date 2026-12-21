# Repo Audit: `xieyulai/steer`

- **URL:** https://github.com/xieyulai/steer
- **Audited Commit:** `7047a73` (`2026-11-18`, release `4.2.0` per `VERSION:1`) · **Stars:** ~30★ (Phase 1 snapshot) · **Verified License:** `Apache-2.0` (`LICENSE:1-202`, `NOTICE:1-4`)
- **Track:** `Tier-2: Physics / Formal Math / Governance Micro-Gems`
- **Primary Stack:** Python 3.10–3.13 + PyTorch (`template/package/pyproject.toml:10-12`), Bash orchestration (`auto-nn-run.sh`, `nn-doctor.sh`), YAML/TSV/JSONL/Markdown state, Claude Code & Cursor CLI skills (407 `.py`, 57 `.sh`, 75 `.md`, 201 test files)
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `M` (for lifting & adapting the standalone governance/audit/literature bundle; `S` per individual `scripts/lib/` module; `L` to fork the full monolith)

---

## 1. Executive Verdict

`xieyulai/steer` (internally `auto-nn` v4.2.0) is a deeply engineered, **headless CLI + skill-driven experiment governance harness** that wraps new or existing Python/PyTorch repositories in a **frozen-exam boundary**: an immutable evaluation `contract/` + framework `experiment.py` separated from a mutable `workspace/` + `train.py` (`template/package/PROTOCOL.md:228-235`). Rather than being a GUI workbench, it is a production-hardened autonomous-iteration governor with 201 automated tests, an explicit `physical` (PINN/PDE, `rel_l2`, `Adam→LBFGS`) paradigm (`template/package/profiles.yaml:195-241`), static + runtime data-leakage barriers (`scripts/lib/info_perm.py`), off-ledger reproducibility/multi-seed/ablation audits (`scripts/nn_audit.py`), AST/diff-verified tier attestation (`scripts/lib/tier_attestation.py`), isolated Tier-E contract rehearsal (`scripts/rehearse_e.py`), and evidence-whitelisted arXiv/OpenAlex/PDF literature retrieval (`scripts/lib/external/validate_urls.py`).

For our physics auto-research workbench, it hits hard structural walls as a backbone: **zero GUI/workbench** (A1), **zero chat tree or side-chat memory** (#4), **zero visual knowledge graph** (#6), **zero 3-machine `C → A → B` remote/Slurm orchestration** (A2), tight coupling to Claude/Cursor CLIs + PyTorch, and monolithic core files (`experiment.py` 4,848 LOC, `reflect.py` 3,282 LOC, `nn-doctor.sh` 2,125 LOC, `auto-nn-run.sh` 1,920 LOC). **Recommendation:** Do **not** fork or adopt the full framework; **borrow its reference-grade governance, anti-cheat, off-ledger audit, and citation-verification modules** directly into our harness's verification and policy layer.

---

## 2. Verified Architecture & Code Map

```text
xieyulai/steer/ (maintainer repo, VERSION=4.2.0)
├── LICENSE, NOTICE                         # Apache-2.0 (LICENSE:1-202, NOTICE:1-4)
├── install.sh                              # Symlinks/copies skills to ~/.cursor/skills & ~/.claude/skills (install.sh:27-66)
├── skills/
│   ├── maintainer/auto-nn-init/            # 5-stage greenfield/migration onboarding + comparator/executor (SKILL.md:18-60)
│   └── post-migration/auto-nn-*/           # 17 daily skills (check, doctor, analyse, audit, clear, reflect, auto-run, ...)
├── template/
│   ├── maintainer/
│   │   ├── profiles/{supervised,rl,physical}/poetry.lock
│   │   └── skeletons/{supervised,rl,physical}/   # Physical PINN/PDE skeleton (rel_l2, Adam→LBFGS OPTIMIZER_SCHEME)
│   └── package/                            # Synced into target research repos via governance-sync.sh
│       ├── experiment.py                   # 4,848 LOC monolith: TimeGuard, 16 static guards, should_keep, finalize_run/round
│       ├── train.py                        # 531 LOC: pre-torch ~/.gpus guard, Config-Only CLI, dispatch_training/test_call
│       ├── auto-nn-run.sh                  # 1,920 LOC: foreground N-round Claude/Cursor CLI loop, prompt builder, auto-commit
│       ├── reflect.py                      # 3,282 LOC: multi-phase reflection, exhaustion check, external paper search
│       ├── nn-config.yaml / profiles.yaml  # Single-knob exploration_mode (6 presets) + supervised/rl/physical method matrix
│       ├── PROTOCOL.md / CLAUDE.md / EXPERIENCE.md / HUMAN_GUIDANCE.md
│       ├── contract/                       # Frozen exam facade (metrics.py, prepare_data.py, runtime.py, test.py, scaling_laws.py)
│       ├── workspace/                      # Mutable agent code + workspace/scripts/ for scratch scripts
│       └── scripts/
│           ├── nn-doctor.sh (2,125 LOC), verify_project_layout.py, governance-sync.sh, manual-run-scope-check.sh
│           ├── build-run-context.py (1,554 LOC), nn_audit.py (886 LOC), rehearse_e.py (715 LOC), view_runs.py (311 LOC)
│           ├── govern-runs.sh, clear-runs.sh, prune-runs.py, clear_factory.py, wait-train.sh, kill-guard.sh
│           ├── claude_stream_result_watchdog.py, claude_stream_summarize.py, nn_stream_watch/
│           ├── lib/                        # Modular pure-Python core (info_perm, audit_core, tier_attestation,
│           │   │                           #   innovation_fingerprint, explore_objective, experiment_journal,
│           │   │                           #   human_guidance_gate, home_gpus, presets, train_branch, framework_binding, ...)
│           │   └── external/               # arXiv, OpenAlex, Serper Scholar, PDF excerpt, GitHub impl, validate_urls.py
│           └── tests/                      # 170+ unit/integration tests (+ 31 in repo-root tests/)
└── docs/examples/adapter-mammoth/          # 5-capability framework_binding.yaml + third-party innovation catalog example
```

- **Core Runtime & Frozen Exam Engine:** `template/package/experiment.py:85-163` (`TimeGuard`, `TimeBudgetStop(BaseException)`, `guard_optimizer_steps`), `experiment.py:1738-2839` (16 static/runtime preflight guards), `experiment.py:3360-3612` (`should_keep`), `experiment.py:4292-4578` (`finalize_run`, `finalize_round`).
- **Storage & State (100% Plain Text / JSON, Zero DB):** `_runs/results.tsv` + `_runs/results.jsonl` (`experiment.py:4026-4110`), `_runs/round_decision.json` (`experiment.py:499-513`), `_runs/exp/<ts>_<pid>_s<slot>of<N>_<exp>/{config.json,results.json,keep_suggestion.json,env_snapshot.json,code_snapshot/,metrics_series.tsv,train_dynamics.json}` (`experiment.py:4201-4378`, `lib/train_dynamics.py:11-100`), `saved/keepers.json` (`experiment.py:567-687`), `saved/experiment_journal.json` (`lib/experiment_journal.py:54-108`), `saved/tier_attestation.json` (`lib/tier_attestation.py:34-42`), `saved/audit/index.json` (`lib/audit_core.py:311-379`), `EXPERIENCE.md`, `HUMAN_GUIDANCE.md`, `references/REFLECT_INDEX.md`.
- **Agent Protocol & Runtime:** `template/package/auto-nn-run.sh:743-786, 1046-1131, 1614-1659`, `template/package/reflect.py:678-745`, `template/package/scripts/lib/agent_cli.py:9-21`, `template/package/scripts/claude_stream_result_watchdog.py:1-121`.
- **UI / Viewer Layer:** Headless CLI only — ANSI logs (`auto-nn-run.sh:51-75`), `scripts/view_runs.py:1-120` (TSV/CSV/table filter), `scripts/claude_stream_summarize.py`. No web, desktop, canvas, or media viewer exists.
- **Remote / HPC Compute:** None. Local multi-GPU allocation via `scripts/lib/home_gpus.py:1-240` (`~/.gpus` allowlist enforced pre-`import torch` at `train.py:27-35`) and `scripts/lib/gpu_snapshot.py`.
- **Plugin / Adapter Seams:** Python class hooks (`ExperimentBase`, `@register_learner`/`@register_objective`/`@register_sampler`, `ws.post_train_hook` at `train.py:513`), `dispatch_training` (`NATIVE`/`IN_PROCESS`/`SUBPROCESS`, `scripts/lib/train_branch.py:203-250`), `dispatch_test_call` (`EVALUATE_LEARNER`/`EVALUATE_RUNNER`, `train_branch.py:25-73`), `contract/framework_binding.yaml` (`scripts/lib/framework_binding.py:12-200`), and `install.sh` skill distribution.

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **2** | Harness-owned plain-text/JSON state is vendor-neutral, but execution wraps only 2 CLIs — Claude Code (`auto-nn-run.sh:1046-1074`, `lib/agent_cli.py:9-21`) and Cursor `agent -p` (`auto-nn-run.sh:1619`, `reflect.py:723-727`) — with `--dangerously-skip-permissions`/`--yolo`. Zero Codex, Gemini CLI, OpenCode, ACP, or MCP support; `--claude ccmm` accepted in `auto-nn-run.sh:961` crashes in `reflect.py:685-689`. |
| **#2 Physics Sim Tracker** | **3** | Strong scenario-pooled ledger (`scenario_id` mandatory, `experiment.py:2789, 2804-2818`), multi-primary + `near_best_abs` tolerance + `aux_guards` veto (`experiment.py:1545-1589, 3360-3612`), `explore` coverage keep (`lib/explore_objective.py:384-409`), `metrics_series.tsv` + `train_dynamics.json` (`lib/train_dynamics.py:11-100`), off-ledger multi-seed/ablation audits (`nn_audit.py:43-65`, `lib/audit_core.py:36-88`), and `physical` profile (`profiles.yaml:195-241`). Missing observable plots, convergence/truncation cards, and remote HPC sync; multi-slot `pick_keeper_exp_dir` (`experiment.py:4381-4416`) reduces to one scalar; `wait-train.sh:108` hard-codes `top1_accuracy` regex. |
| **#3 Subagents Tracker** | **2** | Supports local multi-slot parallel `train.py` (`NN_SLOT`/`NN_PARALLEL_TOTAL`, `auto-nn-run.sh:1410`), `setsid` training decoupling (`auto-nn-run.sh:1409, 1572-1584`), `wait-train.sh` auto-finalize, and hung-CLI `claude_stream_result_watchdog.py:1-121`. However, orchestration is a single sequential loop (`auto-nn-run.sh:1271`) with no subagent hierarchy, no Git worktrees, no collision detection, no cost/token budgets, no PGID teardown (`auto-nn-run.sh:1563`), late-slot discovery bug (`wait-train.sh:152-178`), and 2× raw NDJSON log duplication (`auto-nn-run.sh:1638-1645`). |
| **#4 Side-Chat Tree** | **0** | Stateless one-shot CLI calls per round (`auto-nn-run.sh:762, 1619`, `reflect.py:732`). Zero chat session persistence, zero turn branching, zero recursive side chats, and zero distill/merge-back path. (Static prompt prefix precedes dynamic appends at `auto-nn-run.sh:1346-1525`, but without session reuse.) |
| **#5 Explorer & Multi-Media** | **0** | Pure headless CLI repo; delegates all file browsing and code editing to external IDEs. Only viewer is CLI TSV table script `scripts/view_runs.py:1-120`. Zero Markdown/LaTeX/Lean/PNG/PDF/HDF5/NPZ/Parquet viewers or artifact anchoring. |
| **#6 Logical Knowledge Graph** | **1** | No visual canvas, no typed claim/derivation DAG, and no transitive staleness engine. Provides flat Git-diffable narrative/JSON memory (`EXPERIENCE.md` + `lib/experience_compress.py:10-61`, `saved/experiment_journal.json` dual-cursor `lib/experiment_journal.py:54-73`, `references/REFLECT_INDEX.md`) plus single-hop `current`/`superseded` audit pointer tracking (`lib/audit_core.py:410`). |
| **#7 File Org & Safe GC** | **3** | Enforces clean layout via `verify_project_layout.py:65-180`, preflight `G-布局` (`workspace/scripts/` scratch quarantine, `experiment.py:2219-2240`), `G-封装`/`G-路径`, and `nn-doctor.sh` (2,125 LOC). Tiered `clear-runs.sh` (`inspect`..`factory`+`custom`) defaults to `--dry-run`, backs up TSV/JSONL `.bak`, and archives before wipe in `clear_factory.py:199-216`. Held back by a real reference bug (`prune-runs.py:103` & `clear-runs.sh:173` check only legacy `saved/keeper.json`, ignoring v4 `saved/keepers.json` and `saved/audit/index.json`) and permanent `rmtree`/`rm -rf` in `runs`/`custom` without soft-trash or gitignored-binary checks (`prune-runs.py:311`, `clear-runs.sh:243`). |
| **#8 Physics-Specific (#8a–#8i)** | **4** | Reference-grade isolated verification (`G-契约`, AST `check_test_authority` at `experiment.py:2564-2658`, static+runtime I/O barrier `lib/info_perm.py:96-698`, `rehearse_e.py:1-100`, `d2_data_split_gate.py:18-60`), off-ledger multi-seed + 2σ ablation audits (`nn_audit.py`, `lib/audit_core.py:61-88`), TAM + innovation-fingerprint anti-hallucination (`lib/tier_attestation.py`, `lib/innovation_fingerprint.py`), evidence-whitelisted arXiv/OpenAlex/PDF literature retrieval (`lib/external/validate_urls.py:71-84`), negative-result memory (`EXPERIENCE.md`), and a first-class `physical` PINN/PDE skeleton (`skeletons/physical/workspace/__init__.py:225-275`). Lacks SymPy/Lean symbolic bridges, Zotero, notation linting, and HPC/Slurm support. |
| **A1 Frontend UI/UX & Polish** | **0** | No frontend UI, no desktop/web workbench, no split/dockable panes, no multi-window, no file-path tracing UI. Pure terminal CLI + external IDE skills. |
| **A2 Remote Control (`C → A → B`)** | **1** | Single-machine foreground Bash loop (`auto-nn-run.sh`); zero persistent daemon/HTTP server on A, zero thin client on C, zero SSH/Slurm compute dispatch or selective artifact sync to B. Only minor multi-box aids: `setsid` keeps `train.py` alive across orchestrator interrupt (`auto-nn-run.sh:1409`) and `round_decision.json` stores repo-relative `exp_dir` paths (`experiment.py:4439`). |
| **A3 Forkability & Rebase Cost** | **3** | Strong 201-test suite (`tests/` + `template/package/scripts/tests/`), clean modular `scripts/lib/` packages, and built-in `governance-sync.sh` downstream upgrade path (`scripts/governance-sync.sh:1-120`). However, core files are large monoliths (`experiment.py` 4,848 LOC, `reflect.py` 3,282 LOC, `nn-doctor.sh` 2,125 LOC, `auto-nn-run.sh` 1,920 LOC) with PyTorch coupling, legacy RL `knn` leaks (`experiment.py:2619-2656`), and Chinese regex heuristics (`d2_data_split_gate.py:57-60`, `lib/explore_objective.py:17,342`), creating high rebase churn if forked whole. |
| **A4 Plugin / Extension Surface** | **2** | Good Python experiment-adapter seams (`ExperimentBase`, `@register_*`, `dispatch_training` `NATIVE|IN_PROCESS|SUBPROCESS`, `dispatch_test_call` `EVALUATE_LEARNER|EVALUATE_RUNNER`, `ws.post_train_hook`, `SCALING_LAW_OVERRIDE`, `contract/framework_binding.yaml` + custom `innovation` catalog tables, 18 slash skills). Zero MCP/ACP/HTTP/WS IPC, zero UI panel API, and hard-coded preflight guard chain (`experiment.py:2821-2839`). |
| **A5 License & Packaging** | **4** | Clean permissive `Apache-2.0` (`LICENSE:1-202`, `NOTICE:1-4`); zero watermark/commercial UI traps (`poetry.lock` deps are standard OSS: PyTorch, NumPy, SciPy, PyYAML, Ruff). Active recent maintenance (`v4.2.0`, `2026-11-18`, 201 tests). Minor deductions for solo bus factor, template-copy distribution (`package-mode = false`), pinned `torch = 2.5.1+cu124` CUDA wheel (`pyproject.toml:11-12`), and Chinese-primary CLI/messages. |
| **A6 Safety & Data-Loss Invariants** | **4** | Solves major autonomous-research failure modes: `INFO_PERM` runtime `open`/`np.load`/`loadmat`/`h5py.File` interception with zero env-var bypass (`lib/info_perm.py:470-698`), `guards_bypassed` forensic stamping vetoing KEEP/ledger (`experiment.py:4314-4325, 4669-4672`), `TimeBudgetStop(BaseException)` + frozen `time_budget` (`experiment.py:109-163, 291-351`), `HUMAN_GUIDANCE.md` SHA-256 lock + auto-revert (`lib/human_guidance_gate.py:113-180`), pre-torch `~/.gpus` allowlist (`lib/home_gpus.py:114-149`), and `rehearse_e.py` isolation. Deductions for `--dangerously-skip-permissions`/`--yolo` without OS sandbox or active `PreToolUse` hook (`install.sh:3`, fail-open `kill-guard.sh:47`), 2-commit `HEAD~1..HEAD` bypass window in `_git_changed_paths` (`experiment.py:1738-1746`), `keepers.json` blind spot in `prune-runs.py:103`, and 2× NDJSON log duplication. |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model & Graph Schema (`#2, #6`)
- **100% Git-diffable plain text / JSON, zero opaque DB:** All state lives in `_runs/results.tsv`, `_runs/results.jsonl` (`experiment.py:4026-4110`), `_runs/round_decision.json`, per-run `_runs/exp/<tag>/{config.json,results.json,env_snapshot.json,code_snapshot/,metrics_series.tsv,train_dynamics.json}`, `saved/keepers.json` (map keyed by `scenario_id`, `experiment.py:567-687`), `saved/experiment_journal.json` (dual cursor `facts`/`analyse` + capped FIFO entries, `lib/experiment_journal.py:54-73, 170-174`), `saved/tier_attestation.json`, `saved/audit/index.json`, and `EXPERIENCE.md`.
- **Lineage model:** Not locked to a single `parent_id` DB column — runs are grouped by `scenario_id` and tagged with `baseline_tag` (`plain` / `reference` / `none`) and `exploration_space` cell stamps (`experiment.py:4486-4516`), with Git commit SHA recorded per run (`snapshot_env`, `experiment.py:4256`) and full `code_snapshot/` copied for `train.py`, `workspace/`, and `contract/` (`experiment.py:4201-4229`). However, there is **no** logical derivation/claim graph and no spatial layout layer (no canvas).

### Probe 2 — Run Cards & Metric Coupling (`#2, #8a`)
- **Explicitly breaks free of single-scalar red/green ML leaderboards:** `ExperimentBase.should_keep` (`experiment.py:3469-3612`) pools history strictly within matching `scenario_id` (`_filter_history_for_keep`), supports `improve_mode` in `("primary", "any_primary", "all_primary", "any_metric")` (`_should_keep_multi_primary:3360-3437`), supports `near_best_abs` tolerance acceptance (`_metric_near_best:1545-1551`), enforces `aux_guards` regression vetoes (`_check_aux_guards:1554-1589`), and supports `exploration_mode: explore` keeping runs on `scenario_debut`, `first_in_cell`, or `attested_novel` falsification (`lib/explore_objective.py:384-409`).
- **Remaining scalar/ML coupling:** Multi-slot `pick_keeper_exp_dir` (`experiment.py:4381-4416`) still selects one scalar winner on `self.metric_key` unless overridden in `Contract`; `scripts/wait-train.sh:108` hard-codes `sed -n 's/.*top1_accuracy=\([0-9.]*\).*/\1/p'` for live status; no built-in observable plots or convergence-order cards (only epoch-level `metrics_series.tsv` and `train_dynamics.json` text summaries).
- **Strong off-ledger scientific audit:** `scripts/nn_audit.py:43-65, 244-260` + `scripts/lib/audit_core.py:36-88` re-runs targets with `--no-auto-finalize-round` and `NN_SKIP_WRITE_KEEPER=1` for reproducibility checks (`repro_tolerance`), multi-seed variance (`extra_seeds`), and ablation significance (`drop > 2.0 * pooled_std`), writing `saved/audit/<card>/card.{json,md}` and marking old audits `"superseded"` when the keeper advances (`audit_core.py:410`).

### Probe 3 — Chat Tree & Prompt Builder (`#4`)
- **No chat tree or side-chat architecture:** Every experiment round (`auto-nn-run.sh:762, 1619`) and reflection step (`reflect.py:710-745`) spawns a fresh stateless subprocess (`claude -p` or `agent -p`) fed via stdin `$PROMPT_FILE`.
- **Prompt ordering:** `auto-nn-run.sh:1346-1525` writes the ~105-line static `ExperimentBase` protocol heredoc first (substituting only batch-constant `<EXPLORATION>` and `<POLL_INTERVAL>` at `1454-1456`) and appends dynamic per-round blocks (`scenario_manifest`, `RUN CONTEXT`, `HUMAN_GUIDANCE`, `REFLECT PENDING`, `TAM`, `doctor_drift`, live GPU table) afterward (`auto-nn-run.sh:378-526, 1475-1525`). That avoids prefix cache-busting within a session if reused, though stateless per-round CLI spawns do not exploit multi-turn tree forks or distill/merge-back.

### Probe 4 — Agent Protocol & Subagent Lifecycle (`#1, #3`)
- **CLI adapters & cross-script bug:** `auto-nn-run.sh:1037-1131` supports `claude` (plus `cc-switch` proxies `ccg`/`ccm`/`ccx`/`ccmm`) and Cursor `agent -p --trust --yolo --approve-mcps` (`auto-nn-run.sh:1619`). **Verified bug:** `auto-nn-run.sh:961` accepts `--claude ccmm` (`minimaxM`), but `reflect.py:685-689` omits `"ccmm"` and raises `RuntimeError`.
- **Watchdog & training decoupling:** `scripts/claude_stream_result_watchdog.py:1-121` monitors `*_stream.jsonl` for `{"type": "result"}` and terminates hung Claude CLIs (`SIGTERM` → 5s → `SIGKILL`) after `--grace-sec` (default 60s). Step 4 instructs agents to launch `train.py` under `setsid` (`auto-nn-run.sh:1409-1413`) so `on_interrupt_stop_all` (`auto-nn-run.sh:1559-1584`) stops only the orchestrator/heartbeat/Claude PID without killing in-flight training.
- **Identified defects:**
  1. **2× streaming storage amplification (`auto-nn-run.sh:1629-1647`):** Raw Claude `--output-format stream-json --verbose` NDJSON is `tee`'d to BOTH `*_stream.jsonl` AND `$AGENT_ROUND_LOG` (on top of default `--debug-file` at `1591-1596`).
  2. **Multi-slot late-discovery race (`scripts/wait-train.sh:152-154, 175-178`):** `_find_parallel_exps` runs only once before the polling loop; if parallel slots create `_runs/exp/*` directories after `wait-train.sh` starts, `EXP_DIRS` is empty (falling back to single-slot `_latest_single_exp`) or partial (skipping auto-`finalize-round` at line `198`).
  3. **No worktrees or PGID cleanup:** All runs share one working tree; `cleanup_agent_job` (`auto-nn-run.sh:1563`) kills only single PID `$_nn_claude_pid`.

### Probe 5 — Workbench UI/UX & Media (`#5, A1`)
- Entirely headless CLI (`scripts/view_runs.py:1-120` is stdlib-only TSV/CSV table printing; `auto-nn-run.sh` prints ANSI progress + heartbeat). No web server, Electron/Tauri shell, split panes, multi-window, editor, or plot/HDF5/LaTeX/Lean previewer.

### Probe 6 — Remote Control & HPC Execution (`#2, #8i, A2`)
- Zero SSH/Slurm/daemon/remote-UI code anywhere in `template/package/` or `skills/`. Compute is strictly local single-host GPU allocation (`scripts/lib/home_gpus.py:114-149` intersects `~/.gpus` with `nvidia-smi` before `import torch`; `scripts/lib/gpu_snapshot.py` classifies `exclusive`/`shareable`/`busy` GPUs). Running remotely requires external `ssh` + `tmux`.

### Probe 7 — Workspace Hygiene, Hooks & Safe Deletion (`#7, A6`)
- **Frozen-exam & anti-cheat highlights (reference-grade):**
  - **16-guard preflight chain** (`_run_static_preflight_guards`, `experiment.py:2821-2839`): enforces `train.py` encapsulation (`G-封装`), `_runs/exp/` output isolation (`G-路径`), AST-verified `contract.test` authority (`G-评估`, `experiment.py:2564-2658`), `G-cfg-no-defaults`, `G-no-fallback`, `G-repro-env`, `G-布局`, `G-HUMAN`, and 3-source git diff locks on `contract/`, `experiment.py`, `CLAUDE.md`, `PROTOCOL.md`, `auto-nn-run.sh`.
  - **`INFO_PERM` runtime data-leakage barrier (`scripts/lib/info_perm.py:96-698`):** Parses `contract/runtime.py::INFO_PERM` strictly via `ast.literal_eval` (forbidding env vars/functions), checks `contract/test.py` AST (`IP4`/`IP5`), monkey-patches `builtins.open`, `Path.open`, `numpy.load/loadtxt/genfromtxt`, `scipy.io.loadmat`, `h5py.File`, and callable `contract.*` assets, walks `inspect.stack()` (`470-493`) to block `train.py`/`workspace/` from reading eval-only assets while allowing `contract/test.py`, validates first-batch keys (`701-714`), and has **no env-var kill switch**.
  - **Forensic bypass trail (`experiment.py:2732-2758, 4314-4325, 4669-4672`):** Any `NN_PREFLIGHT=0` or `NN_GUARD*=0` is logged into `config.json._repro.guards_bypassed`, vetoes `keep_suggestion`, and raises `RuntimeError` before ledger append when `INFO_PERM.enforce=True`.
  - **`HUMAN_GUIDANCE.md` SHA-256 lock + auto-revert (`lib/human_guidance_gate.py:113-180`, `auto-nn-run.sh:1708-1715`):** Locks human roadmap SHA-256 at batch start, refuses `refresh_baseline` while batch is active, and automatically `git checkout`s any agent tampering post-round.
  - **Isolated Tier-E rehearsal (`scripts/rehearse_e.py:1-100`):** Copies repo to `tempfile.mkdtemp(prefix="e_rehearse_")`, applies proposed contract patch there, trains, and writes a reviewable rehearsal record back to main repo without dirtying `contract/`.
  - **Verified literature URLs (`scripts/lib/external/validate_urls.py:71-84`):** Drops any LLM-suggested citation URL not present in the retrieved arXiv/OpenAlex/Scholar/GitHub/docs evidence bundle.
- **Concrete bugs & invariants gaps found in source:**
  1. **2-commit bypass window on immutable guards (`experiment.py:1738-1746`, `manual-run-scope-check.sh:38-44`):** Checks `working tree ∪ staged ∪ HEAD~1..HEAD`; modifying `contract/` in commit N-1 followed by a benign commit N before `train.py` evades `G-契约`/`G-框架`/`G-治理文档` (unlike `G-HUMAN`, which hashes against a batch-start baseline).
  2. **Legacy `keeper.json` blind spot in cleanup (`prune-runs.py:103`, `clear-runs.sh:173, 199`):** Both warn only on legacy `saved/keeper.json` and ignore v4 `saved/keepers.json` and `saved/audit/index.json`; `prune-runs.py:311` and `clear-runs.sh:243` permanently delete `_runs/exp/*` with no soft-trash and no gitignored-binary check (only `clear_factory.py:199-216` archives to `_runs_legacy/factory/`).
  3. **Removed / fail-open `PreToolUse` hook (`install.sh:3, 121`, `kill-guard.sh:47, 67-73`):** `install.sh` no longer registers `kill-guard.sh`; `kill-guard.sh` fails open when `saved/.train_pid` is missing, misparses `kill -s 9 PID`, and unconditionally blocks even owned PIDs (`exit 2` in both `if`/`else` branches).
  4. **Regex gap & fail-open in `_guard_repro_env` (`experiment.py:1902-1913`):** Only greps double-quoted `os.environ.get("NN_...")` / `os.getenv("NN_...")` (missing single quotes and `os.environ["NN_..."]`) and skips silently if `grep` is unavailable.

### Probe 8 — License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **License:** Clean `Apache-2.0` (`LICENSE:1-202`, `NOTICE:1-4`). Lockfiles (`template/package/pyproject.toml`, `template/maintainer/profiles/physical/poetry.lock`) contain standard OSS Python/scientific deps (PyTorch, NumPy, SciPy, SymPy, PyYAML, Ruff); zero commercial UI/watermark traps.
- **Domain leaks to watch:** `experiment.py:2619-2656` bakes an RL benchmark assumption (`mode="knn"` / `PERF_MODEL_MODE`) directly into `check_test_authority`; `template/package/pyproject.toml:11-12` pins `torch = "2.5.1+cu124"`; multiple parsers (`d2_data_split_gate.py:57-60`, `lib/explore_objective.py:17, 342`, `lib/experience_compress.py:24-40`) match Chinese markdown headings/keywords.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Forking (NOT Recommended — Effort `L`, High Rebase Risk):**
  - You would have to split/refactor `template/package/experiment.py` (4,848 LOC), `template/package/reflect.py` (3,282 LOC), `template/package/auto-nn-run.sh` (1,920 LOC), and `template/package/scripts/nn-doctor.sh` (2,125 LOC) to decouple PyTorch/cu124, remove hard-coded RL `knn` checks (`experiment.py:2619-2656`), replace Chinese markdown regexes, add Codex/Gemini/ACP/MCP backends, and bolt on an entire UI + daemon + Slurm layer. Because upstream iterates rapidly (`CHANGELOG.md` is 62 KB at v4.2.0) across monolithic scripts, maintaining a fork carries severe rebase tax.
- **If Extending / Composing Without Forking (Partial Seam — Effort `S` for PyTorch/PINN repos only):**
  - For an existing PyTorch/PINN repo, you can compose STEER directly via `contract/` + `workspace/` + `contract/framework_binding.yaml` (`train.mech: subprocess`, `eval.kind: api|artifact|stdout`) + `ws.post_train_hook` (for physics plotting) + `SCALING_LAW_OVERRIDE` and pull upstream governance updates via `scripts/governance-sync.sh`. However, you remain blocked on GUI/media viewing, chat branching, non-Claude/Cursor agents, MCP/ACP integration, and Slurm/HPC orchestration.
- **Best Modules & Patterns to Steal (Recommended Path — Effort `M` as a bundle, `S` per module):**
  1. **`template/package/scripts/lib/info_perm.py`** (766 LOC, stdlib-only, zero torch dep): Lift directly (translating messages) to enforce eval-only / reference-solution isolation for numerical physics verifiers (`open`, `np.load`, `scipy.io.loadmat`, `h5py.File` runtime stack-walk interception + AST literal contract + first-batch whitelist).
  2. **`template/package/scripts/lib/audit_core.py` + `scripts/nn_audit.py` + `scripts/lib/audit_attest.py`**: Borrow the off-ledger audit runner (`--no-auto-finalize-round`, multi-seed variance, `drop > 2.0 * pooled_std` ablation threshold, `saved/audit/index.json` `current`/`superseded` lifecycle).
  3. **`template/package/scripts/rehearse_e.py`**: Borrow the isolated temp-clone rehearsal pattern so agents can test proposed problem-definition/contract edits without ever mutating the live frozen exam.
  4. **`template/package/scripts/lib/human_guidance_gate.py`**: Borrow SHA-256 baseline locking + post-round `git checkout` auto-revert to protect human-authored physics directives and problem statements (and extend the same batch-start hash check to `contract/` to close STEER's own 2-commit `HEAD~1..HEAD` hole!).
  5. **`template/package/scripts/lib/tier_attestation.py` + `scripts/lib/innovation_fingerprint.py`**: Borrow deterministic `code_snapshot` + `config.json` diff attestation to detect agent `false_claim` / shallow tweaks vs substantive algorithmic or physical-model changes.
  6. **`template/package/scripts/lib/external/{validate_urls,arxiv,openalex,pdf}.py`**: Borrow stdlib-only literature retrieval + strict evidence-bundle URL whitelisting (`filter_references_to_add`) to eliminate hallucinated paper citations.
  7. **`template/package/scripts/lib/home_gpus.py` + `scripts/claude_stream_result_watchdog.py` + `scripts/lib/framework_binding.py` + `experiment.py` idioms**: Lift `~/.gpus` pre-torch enforcement, hung-CLI stream watchdog, 5-capability `framework_binding.yaml` discovery schema, `TimeBudgetStop(BaseException)`, `guards_bypassed` forensic stamping, and `scenario_id`-pooled multi-primary + `explore` coverage keep logic.
