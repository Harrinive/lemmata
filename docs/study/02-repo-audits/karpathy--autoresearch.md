# Repo Audit: `karpathy/autoresearch`

- **URL:** https://github.com/karpathy/autoresearch
- **Audited Commit:** `228791f` (`2026-03-25`, PR #342)
- **Verified License:** `MIT (README-only; NO LICENSE file)` — **no `LICENSE` file exists anywhere in the repository** and `pyproject.toml:1-17` omits any `license` field (`NOASSERTION` risk for automated SPDX scanners); only `README.md:90-92` declares `## License` / `MIT`. Runtime dependencies in `pyproject.toml:19-27` and `uv.lock:1970-2019` hard-pin `torch==2.9.1+cu128` (15 proprietary `nvidia-*-cu12` Linux runtime wheels, zero macOS wheels), and `train.py:20-24` dynamically fetches FlashAttention-3 binary kernels from Hugging Face Hub at import time.
- **Track:** `Tier-2` — `Tier-2: Physics / Formal Math / Governance Micro-Gems` *(canonical minimal baseline for contrast, 102,565★)*
- **Primary Stack:** Python 3.10+ (`uv`, `torch==2.9.1+cu128`, `kernels`, `rustbpe`, `tiktoken`, `pyarrow`, `pandas`, `matplotlib`, `numpy`, `requests`) — **10 files total** (`1,523` LOC across 8 text files excluding `uv.lock` [2,097 LOC] and `progress.png`); zero harness daemon, zero CLI orchestrator, zero UI, zero tests.
- **Strategic Verdict:** `ANTI-PATTERN / DO NOT ADOPT`
- **Customization Effort:** `XL` *(to build a physics research harness from this baseline — zero harness runtime exists; `S` only to lift 3–4 tiny prompt/script idioms into a real harness)*

---

## 1. Executive Verdict

`karpathy/autoresearch` is **not an agentic research harness or swarm framework** despite `pyproject.toml:4` calling it an *"Autonomous pretraining research swarm"* and `.gitignore:11-17` retaining vestigial ignores for `worktrees/`, `results/`, `queue/`, `CLAUDE.md`, and `AGENTS.md`. At commit `228791f`, the entire repository consists of **three operational files plus a post-hoc plotting notebook**: a 114-line Markdown prompt skill (`program.md`), a fixed single-GPU LLM data/tokenizer/BPB-eval script (`prepare.py`, 389 LOC), a single-GPU CUDA-only GPT + `MuonAdamW` training script (`train.py`, 630 LOC), and an offline pandas/matplotlib notebook (`analysis.ipynb`, 247 LOC JSON). What it genuinely nails as a minimalist ML demo is **disciplined scope compression**: separating mutable model code (`train.py`) from a fixed vocab-independent metric (`evaluate_bpb` in `prepare.py:344-365`), enforcing an explicit **Simplicity Criterion** (`program.md:37`), redirecting noisy stdout to `run.log` to protect LLM context (`program.md:99-101`), and excluding compilation warmup while fast-failing on `NaN`/exploding loss (`train.py:570-579`).

For theoretical and computational physics, however, it is the **canonical textbook anti-pattern** embodying every structural wall our study warns against: (1) **Linear Git-Ancestry + destructive `git reset`** (`program.md:10, 92, 103-104`) paired with an untracked flat `results.tsv` (`program.md:66-88, 102`) that discards failed hypothesis code from branch history; (2) **Single-Scalar ML Leaderboard Gating** (`val_bpb` lower-is-better only, `program.md:33, 103-104`; `analysis.ipynb:87-144`); (3) **Prose-Only Governance with Disabled Permissions** (`README.md:44` explicitly advises disabling all agent permissions in an infinite `LOOP FOREVER` / `NEVER STOP` loop with zero sandbox, zero verifier isolation, zero budget cap, and zero PGID watchdog); and (4) **Zero Harness Infrastructure** — no agent adapter/MCP/ACP layer, no UI or remote `C → A → B` daemon/Slurm execution, no subagents or side-chat tree, no knowledge graph, no physics verification, no tests, no `LICENSE` file, and hard CUDA-12.8 lock-in (`uv.lock:1970-2019`). **Takeaway:** Do **not** fork, extend, or compose `karpathy/autoresearch`; treat it strictly as a contrast baseline and borrow at most 3–4 lightweight prompt/script idioms (Simplicity Criterion, log redirection, warmup-excluded timing + NaN fast-fail, and mechanically enforced solver/oracle separation).

---

## 2. Verified Architecture & Code Map

```text
karpathy/autoresearch/                      # 10 files total (1,523 LOC excl. uv.lock & progress.png)
├── program.md          (114 LOC)           # Pure-prose LLM "skill": setup, rules, TSV schema, LOOP FOREVER
├── prepare.py          (389 LOC)           # Fixed constants, HF parquet download, rustbpe tokenizer, CUDA dataloader, evaluate_bpb
├── train.py            (630 LOC)           # Mutable single-GPU GPT + FlashAttn-3 + fused MuonAdamW + 5-min loop
├── analysis.ipynb      (247 LOC JSON)      # Offline 6-cell pandas/matplotlib notebook -> progress.png
├── pyproject.toml       (27 LOC)           # uv project metadata; pins torch==2.9.1 to explicit pytorch-cu128 index
├── uv.lock           (2,097 LOC)           # Locked wheels (torch cu128 Linux/Win only; zero macOS wheels)
├── .gitignore           (23 LOC)           # Ignores results.tsv + unused worktrees/queue/results/CLAUDE.md; omits run.log!
├── .python-version       (1 LOC)           # 3.10
├── README.md            (92 LOC)           # Overview, manual CLI quickstart, platform forks, MIT text
└── progress.png        (253 KB)            # Static 2382x1180 sample output of analysis.ipynb
```

- **Core Runtime / Backend:** None — there is no orchestrator, daemon, server, or CLI wrapper. Execution is manually triggered by a human or external coding CLI running `uv run prepare.py` (`prepare.py:371-389`) and `uv run train.py > run.log 2>&1` (`program.md:99`, `train.py:457-630`).
- **Storage & Schema Layer:** No database, migrations, or structured run registry. State consists of:
  - A single linear Git branch `autoresearch/<tag>` (`program.md:9-10, 92`) mutated via `git commit` / `git reset` (`program.md:98, 103-104`).
  - An untracked, gitignored 5-column TSV file `results.tsv` (`commit`, `val_bpb`, `memory_gb`, `status`, `description`, `program.md:66-88, 102`; `.gitignore:23`) written manually by the agent.
  - External read-only data/tokenizer cache at `~/.cache/autoresearch/{data,tokenizer}` (`prepare.py:38-45, 143-196`).
- **Agent Protocol & Subagent Layer:** None in code. `README.md:44-50` instructs spinning up any external CLI agent ("Claude/Codex or whatever you want") with permissions disabled and pointing it at `program.md:1-114`. Unused `.gitignore:11-17` entries (`worktrees/`, `results/`, `queue/`, `CLAUDE.md`, `AGENTS.md`) have no corresponding implementation.
- **UI / Editor / Canvas Stack:** None — only an offline Jupyter notebook (`analysis.ipynb:1-247`) emitting a static `progress.png` (`analysis.ipynb:142`).
- **Remote / HPC Compute Layer:** None — hard-wired to a single local NVIDIA GPU (`train.py:21-24, 461-463`; `prepare.py:299, 352`; `README.md:23, 65`).
- **Plugin / Hook Surface:** None — zero MCP servers, zero ACP support, zero `PreToolUse`/`PostToolUse` hooks, zero IPC, and zero CLI flags on `train.py` (`train.py:429`: `# Hyperparameters (edit these directly, no CLI flags needed)`).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **1** | Pure-Markdown skill (`program.md:1-114`, `README.md:44-50`) avoids vendor SDK lock-in so any coding CLI can follow it, and `.gitignore:15-17` anticipates `CLAUDE.md`/`AGENTS.md`. Strictly `1` (prose-only stub): zero agent adapters, zero MCP/ACP, zero harness-owned chat/session state, zero per-role model binding, and zero programmatic loop/budget control (`program.md:94-112`). |
| **#2 Physics Sim Tracker** | **1** | Canonical single-scalar ML leaderboard anti-pattern: `program.md:33, 100-104` gates every run binary `keep`/`git reset` solely on lower `val_bpb` against linear Git HEAD, logging into an untracked 5-column `results.tsv` (`program.md:66-88, 102`) plotted in `analysis.ipynb:87-144`. Above `0` only for fixed 9-field stdout telemetry (`train.py:621-630`), NaN/divergence fast-fail (`train.py:570-572`), and vocab-independent `evaluate_bpb` (`prepare.py:344-365`); zero regime coverage, tolerance health checks, multi-observable plots, or HPC artifact sync. |
| **#3 Subagents Tracker** | **0** | Completely absent despite `pyproject.toml:4` (*"Autonomous pretraining research swarm"*) and unused `.gitignore:11-13` (`worktrees/`, `results/`, `queue/`). `program.md:23, 92-112` enforces a single agent on one GPU on one Git branch with zero subagent hierarchy, zero worktree isolation, zero cost guardrail, and zero PGID/timeout watchdog (`program.md:108` is prose-only). |
| **#4 Side-Chat Tree** | **0** | Completely absent: no LLM client, no conversation store, no turn branching or recursive side chats, no KV-cache prefix builder, and no distill/merge-back path. `program.md:94, 112` prescribes one monolithic unbounded `LOOP FOREVER` / `NEVER STOP` context window inside the user's external CLI. |
| **#5 Explorer & Multi-Media** | **1** | No file explorer, no code/LaTeX/Lean editor, no interactive scientific data viewer (Parquet in `prepare.py:130, 267` is internal LLM corpus loading only), and no multi-plot comparison or artifact anchoring. Earns `1` solely for offline `analysis.ipynb:1-247` rendering a static single-metric `progress.png` (`analysis.ipynb:142`). |
| **#6 Logical Knowledge Graph** | **0** | Canonical **Git-Ancestry Metaphor** anti-pattern: linear Git branch (`program.md:10, 92, 103-104`) + flat untracked `results.tsv` (`program.md:66-88`) where discarded runs are `git reset` out of branch ancestry (`program.md:104`) and `analysis.ipynb:197-205` assumes cumulative sequential deltas. Zero typed claim/derivation/evidence edges, zero staleness tracking, and zero visual canvas. |
| **#7 File Org & Safe GC** | **1** | Clean conceptual separation of one editable file (`train.py`), one read-only harness (`prepare.py`), and external cache `~/.cache/autoresearch/` (`prepare.py:38-40`, `README.md:63`). Fails mechanically: rules are prose-only (`program.md:25-31`) under disabled permissions (`README.md:44`), `.gitignore:1-23` omits `run.log` (`program.md:99`), `program.md:104` instructs destructive `git reset`, and there is zero soft-trash, gitignored-binary check, or multi-artifact taxonomy. |
| **#8 Physics-Specific (#8a–#8i)** | **0** | Pure LLM pretraining benchmark (`GPT` + `MuonAdamW` + `climbmix-400b-shuffle` + `val_bpb`, `prepare.py:30-52`, `train.py:32-427`). Zero symbolic/CAS checks (`sympy` in `uv.lock:1996` is an unused transitive dependency of `torch`), zero Lean 4, zero units/convention checks, zero multi-observable sweeps, zero Zotero/arXiv integration, zero structured negative-result memory, zero Slurm/HPC, and zero manuscript handoff. |
| **A1 Frontend UI/UX & Workbench Polish** | **0** | Completely absent: no desktop or web workbench, no TUI, no split panes or multi-window pop-outs, no file-path tracing, and no clipboard/draft layer (`README.md:31-38`). |
| **A2 Remote Control (`C → A → B`)** | **0** | Completely absent: no headless persistent daemon (Machine A), no remote thin client/web UI (Laptop C), and no SSH/Slurm compute dispatch or artifact sync (Machine B). Hard-locked to one local NVIDIA GPU (`README.md:23, 65`, `train.py:21-24, 461`, `prepare.py:299, 352`); remote use relies purely on manual SSH + `tmux`. |
| **A3 Forkability & Rebase Cost** | **3** | Ultra-compact, readable Python/Markdown codebase (`1,523` LOC across 8 text files, zero DB migrations, proven community platform forks in `README.md:83-88`). Deducts 2 for zero test suite/CI, zero modular harness/package boundary, and hard import-time CUDA-12.8 + FA3 + H100 coupling (`pyproject.toml:19-27`, `train.py:20-24, 461-463`). |
| **A4 Plugin / Extension Surface** | **0** | Zero programmatic extension surface: no plugin API, no MCP, no ACP, no tool hooks, no HTTP/WS IPC, and not even CLI flags on `train.py` (`train.py:429`). Customization consists solely of editing Markdown prose (`program.md`) or patching `prepare.py`/`train.py` directly. |
| **A5 License & Packaging** | **2** | `README.md:90-92` declares `MIT` (permissive intent, zero commercial watermarks or cloud lock-in) and commits are active (`2026-03-25`), **but** no `LICENSE` file exists in the repo and `pyproject.toml:1-17` omits `license` (`NOASSERTION` defect). Furthermore, `pyproject.toml:19-27` + `uv.lock:1970-2019` hard-pin `torch==2.9.1+cu128` (`explicit = true`) with **zero macOS wheels**, breaking `uv sync` outright on macOS/CPU/non-cu128 HPC nodes, alongside runtime HF Hub kernel downloads (`train.py:20-24`), solo bus factor, and zero tests. |
| **A6 Safety & Data-Loss Invariants** | **1** | Triggers major 2026 failure modes: explicitly instructs disabling all permissions (`README.md:44`) inside an uncapped `LOOP FOREVER` / `NEVER STOP` loop (`program.md:94, 112`); zero mechanical verifier isolation (`prepare.py` is writable by the agent); destructive `git reset` (`program.md:104, 108`) with untracked `results.tsv` (`program.md:102`, `.gitignore:23`) and un-ignored `run.log` (`program.md:99`); zero PGID/timeout watchdog; and unchecked `pickle.load`/`torch.load` (`prepare.py:219, 251`). Above `0` for atomic `.tmp`+`os.rename` downloads with retry (`prepare.py:66-87`), NaN/`>100` fast-fail (`train.py:570-572`), and `run.log` context hygiene (`program.md:99-101`). |

---

## 4. Source-Code Probe Findings

1. **Data Model & Graph Schema (`#2, #6`):**
   - **Hard-wired linear Git branch + untracked TSV (zero graph/DAG):** Every experiment commits directly to one branch `autoresearch/<tag>` (`program.md:9-10, 92, 98`) and either advances HEAD (`program.md:103`) or executes `git reset` (`program.md:104`), erasing rejected experiments from branch history (retaining only ephemeral reflog entries and a single description string).
   - **Unversioned experiment ledger:** `results.tsv` is strictly 5 tab-separated columns (`commit`, `val_bpb`, `memory_gb`, `status`, `description`, `program.md:66-88`) and is explicitly kept untracked (`.gitignore:23`, `program.md:102`), meaning experiment metadata is never versioned alongside code and is immediately vulnerable to `git clean`.
   - **Linear-delta assumption baked into analysis:** `analysis.ipynb:197-205` computes improvement deltas via `kept["val_bpb"].shift(1)` under the explicit comment `# (since experiments are cumulative -- each one builds on the last kept state)` — structurally incompatible with parallel parameter sweeps, branching studies, or cross-method comparisons.

2. **Run Cards & Metric Coupling (`#2, #8a`):**
   - **Hard-wired single-scalar red/green gating:** `program.md:33` states *"The goal is simple: get the lowest val_bpb"*, `program.md:100` greps only `^val_bpb:\|^peak_vram_mb:`, and `program.md:103-104` accepts or reverts purely on scalar `val_bpb` decrease.
   - **Hardware-coupled nondeterminism despite fixed seeds:** Although `train.py:458-459` fixes `torch.manual_seed(42)` and `torch.cuda.manual_seed(42)`, stopping strictly by wall-clock `total_training_time >= TIME_BUDGET` (`prepare.py:31`, `train.py:578-604`) ties step count and final `val_bpb` to GPU speed, thermal throttling, and background load (`README.md:64` explicitly acknowledges results are non-comparable across hardware platforms).
   - **Concrete bugs in `analysis.ipynb`:**
     - `analysis.ipynb:93` reads `valid.loc[0, "val_bpb"]` (crashes with `KeyError` if all rows crashed or TSV is empty), whereas `analysis.ipynb:164` reads `df.iloc[0]["val_bpb"]` from *unfiltered* `df` (silently setting `baseline_bpb = 0.0` and causing division-by-zero at `170` if run 0 crashed).
     - `analysis.ipynb:137-139` computes `margin = (baseline_bpb - best_bpb) * 0.15` and calls `ax.set_ylim(best_bpb - margin, baseline_bpb + margin)` — producing degenerate limits when `baseline_bpb == best_bpb` and raising `ValueError` when no `KEEP` row exists (`best_bpb` is `NaN`).
   - **Positive micro-patterns verified in code:** `prepare.py:344-365` computes vocab-size-independent `evaluate_bpb` (nats summed only over tokens with `token_bytes > 0`); `train.py:570-572` aborts fast on `math.isnan(train_loss_f) or train_loss_f > 100` (note: misses `-inf` and calls built-in `exit(1)` rather than `sys.exit(1)`); `train.py:578-579, 593-598` excludes 10 warmup steps from timing and freezes Python GC to eliminate ~500ms stalls; `program.md:37` states a clear **Simplicity Criterion**.

3. **Chat Tree & Prompt Builder (`#4`):**
   - No conversation store, message schema, prompt compiler, KV-cache prefix manager, or branching/side-chat mechanism exists in the repo.
   - `program.md:94, 112-114` prescribes a single unbounded `LOOP FOREVER` / `NEVER STOP` conversation (~100 experiments overnight) in an external CLI, guaranteeing progressive context bloat or blind host-CLI compaction without structured distillation or branch merge-back.

4. **Agent Protocol & Subagent Lifecycle (`#1, #3`):**
   - **Zero agent protocol code:** `README.md:44-50` delegates 100% of tool execution, model selection, and loop continuation to whatever external CLI the user launches manually.
   - **Ghost swarm references:** `pyproject.toml:4` describes `"Autonomous pretraining research swarm"` and `.gitignore:11-17` ignores `worktrees/`, `results/`, `queue/`, `CLAUDE.md`, `AGENTS.md`, but zero multi-agent, worktree, or queue code exists anywhere in the repo.
   - **No process supervision or cleanup:** The 10-minute run timeout (`program.md:108`) is pure prose; there is no subprocess wrapper, no PGID teardown for hung CUDA/Triton compilations, no unmerged-commit protection, and no token/dollar budget ceiling.

5. **Workbench UI/UX, Editing & Scientific Media (`#5, A1`):**
   - Zero GUI, web server, TUI, split panes, multi-window support, file-path tracing, or draft/clipboard UI.
   - Media handling is limited to the static offline notebook `analysis.ipynb:87-144` writing `progress.png` (2382×1180 RGBA). `pyarrow.parquet` (`prepare.py:21, 130, 267`) is used exclusively to stream training text shards, not as a scientific data viewer.

6. **Remote Control & HPC Execution (`#2, #8i, A2`):**
   - Zero daemon/server (`Machine A`), zero remote UI (`Laptop C`), and zero SSH/Slurm dispatch or artifact sync (`Machine B`).
   - Hard import-time NVIDIA CUDA requirements (`train.py:21-24`: `torch.cuda.get_device_capability()` + HF Hub `kernels.get_kernel` FlashAttention-3 download; `train.py:461-463`: `device = torch.device("cuda")`, `H100_BF16_PEAK_FLOPS = 989.5e12`; `prepare.py:299, 352`: `device="cuda"`) prevent headless execution on CPU login nodes or air-gapped HPC clusters without internet access to Hugging Face Hub.

7. **Workspace Hygiene, Hooks & Safe Deletion (`#7, A6`):**
   - **Prose-only write boundaries under disabled permissions:** `README.md:44` advises disabling all permissions while `program.md:28-31` merely asks the LLM not to edit `prepare.py`, add packages, or tamper with `evaluate_bpb` — leaving the evaluation oracle completely unprotected against reward hacking or accidental edits.
   - **Git hygiene & data-loss traps:**
     - `program.md:99` redirects every run to `run.log` in the repo root, yet `.gitignore:1-23` omits `run.log` (and `*.log`), risking accidental commits of multi-MB logs or dirty worktrees before `git reset`.
     - `program.md:104, 108` instructs `git reset` to revert non-improving or timed-out runs without checking for uncommitted user work, unmerged branches, or gitignored binaries, and without any soft-trash or reference check.
     - `prepare.py:218-219` uses `pickle.load` and `prepare.py:251` uses `torch.load(f, map_location=device)` without `weights_only=True` on `~/.cache/autoresearch/tokenizer/*`.
   - **Verified clean defensive details:** `prepare.py:70-87` writes downloaded shards to `.tmp` and atomically commits via `os.rename`, removing partial files on failure with exponential backoff; `program.md:99-101` enforces redirecting training output to `run.log` and grepping/tailing only summary metrics or last 50 stack-trace lines.

8. **License, Extension Seam & Customization Estimate (`A3, A4, A5`):**
   - **License defect:** No `LICENSE` file exists in commit `228791f` and `pyproject.toml:1-17` lacks a `license` field; only `README.md:90-92` states `MIT`.
   - **Packaging lock-in:** `pyproject.toml:19-27` and `uv.lock:1970-2019` lock `torch==2.9.1+cu128` exclusively to Linux (`manylinux_2_28_{x86_64,aarch64}`) and Windows (`win_amd64`) CUDA 12.8 wheels — zero macOS wheels exist, causing `uv sync` to fail out-of-the-box on macOS/Apple Silicon or CPU-only machines.
   - **Zero extension seam (`A4=0`) & Effort (`XL` as backbone / `S` for idioms):** There is no plugin/MCP/ACP/IPC/CLI-flag seam (`train.py:429`). Turning this repo into a physics research harness means building the entire harness from scratch (`XL`).

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Forking (Do NOT Fork as Backbone — Effort: `XL`, Low Rebase Value):**
  - Forking `karpathy/autoresearch` does **not** give you a research harness; it gives you a single-GPU nano-GPT training script (`train.py`) and a 114-line Markdown prompt (`program.md`). To reach a physics workbench you would have to delete or replace `prepare.py` and `train.py` entirely, replace `program.md` and `analysis.ipynb`, fix `pyproject.toml:19-27` / `uv.lock` for cross-platform installs, add a `LICENSE` file, and build every harness layer (agent runtime, multi-observable run tracker, subagent worktree supervisor, chat tree, GUI/media viewer, knowledge graph, remote `C → A → B` daemon/Slurm runner, and sandboxed hooks) from scratch. Upstream rebase value is effectively zero.
- **If Extending / Composing Without Forking (Effort: `N/A` — No Composable Seams):**
  - The repo exposes **zero** MCP servers, ACP adapters, daemon APIs, Python library entrypoints, or CLI hooks (`train.py:429` even omits CLI flags). It cannot be composed into a larger harness without rewriting it.
- **Best Modules / Patterns to Steal (Effort: `S` — Concept/Idiom Lift Only, Clean-Room):**
  1. **`program.md:37` (Simplicity Criterion):** Bake an explicit complexity-vs-gain criterion into physics/solver agent prompts so deleting hacky code for equal numerical accuracy is actively rewarded rather than discarded.
  2. **`program.md:99-101` (Log-Redirection Context Hygiene):** Enforce redirecting verbose solver/simulation stdout to a gitignored log file (`> run.log 2>&1`) and surfacing only structured summary blocks or `tail -n 50` on crashes so long runs never blow up LLM context windows.
  3. **`program.md:25-31` + `prepare.py:344-365` (Mutable Solver vs. Fixed Oracle Separation — *Upgraded to Mechanical Enforcement*):** Keep Karpathy's crisp architectural split between editable experiment code and fixed benchmark/verification code, but **never rely on prose** — enforce immutability mechanically via read-only mounts, isolated verifier worktrees, or `PreToolUse` / pre-commit gates.
  4. **`train.py:570-579, 593-598, 621-630` (Warmup-Excluded Budget + NaN Fast-Fail + Fixed Key-Value Summary):** Clean Python execution idioms for numerical scripts: exclude JIT/compilation warmup steps from compute-budget timing, abort immediately on `NaN`/`Inf` blowup (extending `train.py:570` to `not math.isfinite(x)`), and print a grep-friendly fixed summary footer.
