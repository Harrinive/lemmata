# Source-Code Audit: `PKU-DAIR/AutoSci`

- **URL:** https://github.com/PKU-DAIR/AutoSci
- **Audited Commit:** `3be3999` (`3be3999ad51a233446f262ba43dd6db22f8c5242`, 2026-12-14)
- **Verified License:** MIT (`LICENSE:1-21`, Copyright 2026 OmegaWiki Contributors); **Caveat:** `requirements.txt:1` depends on `PyMuPDF>=1.23.0` (AGPL-3.0 / commercial dual license), and the headline Web Platform advertised in `README.md:37` is closed-source hosted software. Frontend CDN deps (`cytoscape@3.28.1`, `marked@14.1.4`, `js-yaml@4.1.0`, `marked-katex-extension@5.1.4`, `katex@0.16.9`) are MIT.
- **Track:** Tier-1 — Track A: Dedicated Research Harnesses, `OpenResearch` Forks & Physics/Lean Workbenches
- **Primary Stack:** Python 3.9+ (stdlib HTTP/SSH/subprocess + PyYAML/PyMuPDF/httpx/optional Playwright), YAML schema-as-code, Markdown+JSONL wiki, Vanilla ES-Module SPA (Cytoscape + Marked + KaTeX via jsDelivr CDN), Claude Code slash-command skills (`.claude/skills/`), Stdio JSON-RPC MCP server
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `M` (to borrow and physics-adapt the schema-driven wiki engine, Hiera ledger/contract/remote-worker, and TikZ rasterizer; `XL` if attempting to fork `main` into a full physics workbench backbone)

---

## 1. Executive Verdict

Source inspection of `PKU-DAIR/AutoSci` (`main` @ `3be3999`) exposes a sharp **README-vs-code split**: the headline features flagged in Phase 1 — visual **Research Tree**, **Slurm cluster backend**, **Codex/Kimi/Antigravity adapters**, and **live LaTeX/PDF preview** — belong to the closed-source cloud **AutoSci Web Platform** (`autosci.pkudair.site`, `README.md:28-38`) and are **completely absent** from the audited open-source `main` branch (while unmerged dev branches `autosci-codex`, `autosci-opencode`, and `hiera-opencode-dev` exist on the remote). What `main` actually ships is **ΩmegaWiki**: a well-engineered, Git-diffable, YAML-schema-driven Markdown+JSONL research knowledge graph (`runtime/`, `tools/research_wiki.py`, `tools/lint.py`), 27+ bilingual **Claude Code-only** skills (`.claude/skills/`), a surprisingly rigorous sidecar **Hiera** experiment search engine (`tools/hiera/`) with an append-only event ledger and crash-safe SSH worker, a read/metadata Cytoscape+KaTeX SPA (`app/`, `tools/serve.py`), and a standalone TikZ/poster pipeline (`tools/rasterize_latex.py`, `tools/wiki2dag.py`). Hard walls against adopting `main` as our physics backbone include Claude-Code lock-in, zero chat tree / interactive agent workbench (the SPA only pops up copy-paste `/skill` modals), zero Slurm/HPC batch support (with two real bugs in `tools/remote.py`), single-scalar float scoring in Hiera, ML-only schemas/foundations, and upstream pivoting toward a closed web platform (`CHANGELOG.md:9-17` already lists v1.5.0 features like `verify-claims` and edge quarantine missing from `main`). **Takeaway:** Do **not** fork AutoSci as a backbone (`XL`); instead **borrow** its YAML-driven Markdown graph + `merge=union` worktree guard, Hiera's fail-closed contract/ledger/detached-worker patterns, `rasterize_latex.py`, and the zero-SDK cross-model review MCP server (`M`).

---

## 2. Verified Architecture & Code Map

Total audited source: ~24.4k LOC across Python (`tools/`, `runtime/`, `mcp-servers/`) and vanilla ES modules (`app/modules/`), with zero npm/bundler build step and no database server.

```text
PKU-DAIR/AutoSci (3be3999)
├── runtime/                        # YAML schema-as-code SSOT & dynamic loader
│   ├── schema/{entities,edges,xref,conventions}.yaml
│   ├── policy/writers.yaml         # Declarative (non-enforced) field/edge write spec
│   ├── templates/*.md.tmpl         # 9 entity Markdown body templates
│   └── loader.py                   # Data-driven YAML -> Python schema/validators (237 LOC)
├── tools/
│   ├── research_wiki.py            # Core Markdown/JSONL graph CLI & context compiler (2,861 LOC)
│   ├── lint.py                     # 8-category structural wiki linter + --fix (1,170 LOC)
│   ├── serve.py                    # Stdlib ThreadingHTTPServer API + 1.5s SSE watcher (1,075 LOC)
│   ├── visualize.py                # Obsidian graph.json & force-layout .canvas generator (726 LOC)
│   ├── remote.py                   # SSH + rsync + GNU screen + nvidia-smi CLI (858 LOC)
│   ├── reset_wiki.py               # Scoped dry-run/destructive workspace resetter (179 LOC)
│   ├── rasterize_latex.py          # Standalone pdflatex+pdftoppm TikZ/pgfplots rasterizer (281 LOC)
│   ├── wiki2dag.py / poster.py     # LaTeX parser (booktabs/TikZ) -> DAG -> HTML/PNG poster
│   ├── fetch_{arxiv,s2,deepxiv,wikipedia}.py, discover.py, daily_arxiv.py, init_discovery.py
│   └── hiera/                      # Isolated sidecar experiment search engine (~3,600 LOC)
│       ├── contract.py             # SHA-256 frozen execution contract + argv validation (248 LOC)
│       ├── ledger.py               # Append-only locked event ledger + budget reservation (257 LOC)
│       ├── semantic_space.py       # Hypothesis dimensions + requires/activates/excludes (313 LOC)
│       ├── candidate_graph.py      # Deterministic fresh/improve/crossover proposer (46 LOC)
│       ├── acquisition.py / scheduler.py / tuner.py / experience.py
│       ├── evaluator.py            # Local immutable-snapshot shell=False runner (266 LOC)
│       ├── remote_adapter.py       # Crash-safe SSH RPC submit/poll/inspect/recover (629 LOC)
│       ├── remote_worker.py        # Zero-dep stdlib detached remote worker (1,020 LOC)
│       ├── adapter.py / common.py / cli.py
├── app/                            # Zero-build vanilla ES-module SPA (jsDelivr CDN deps)
│   ├── index.html, app.css
│   └── modules/{main,router,api,state,schema,reader,graph,dashboard,intent,wikilink,ui}.js
├── mcp-servers/llm-review/server.py # Zero-SDK stdio MCP server -> OpenAI-compatible API (384 LOC)
├── .claude/skills/*/SKILL.md       # 27+ Claude Code slash-command skills (synced from i18n/{en,zh})
├── config/                         # server.yaml.example, settings.local.json.example, visualize.json
├── .gitattributes                  # merge=union for parallel worktree fan-in
└── tests/test_hiera_local.py, .sleepcode/tests/test_discover_from_venue.py  # Only 2 test files
```

### Subsystem Entry Points
- **Backend / API Server:** `tools/serve.py:283-1075` (`WikiHandler`, stdlib `ThreadingHTTPServer`, binds `127.0.0.1:8765`, shells out to `research_wiki.py`/`lint.py`/`visualize.py` via `subprocess.run` at `tools/serve.py:135-189`, SSE watcher at `tools/serve.py:203-280,737-766`).
- **Storage / Schema / Graph:** `runtime/schema/entities.yaml:1-183`, `runtime/schema/edges.yaml:1-157`, `runtime/schema/xref.yaml:1-78`, `runtime/loader.py:37-237`, `tools/research_wiki.py:275-785,1244-1418,1593-1705`, `tools/hiera/ledger.py:22-257`.
- **Agent Runtime & Skills:** Claude Code CLI (`setup.sh:93-108`), `.claude/skills/research/SKILL.md:1-552`, `.claude/skills/init/references/parallel-ingest.md:1-71`, `.claude/skills/hiera-experiment/SKILL.md:1-344`, `.mcp.json:1-9`, `mcp-servers/llm-review/server.py:1-384`.
- **UI / Windowing:** `app/index.html:1-34`, `app/modules/router.js:1-86`, `app/modules/reader.js:1-868`, `app/modules/graph.js:1-1034`, `app/modules/dashboard.js:1-786`, `app/modules/intent.js:1-267`.
- **Remote / HPC Execution:** `tools/remote.py:250-783` (SSH + `rsync` + `screen`), `tools/hiera/remote_adapter.py:42-629`, `tools/hiera/remote_worker.py:46-1020`, `config/server.yaml.example:1-72`.
- **Plugin / Extension Hooks:** YAML schemas (`runtime/schema/*.yaml`), `.mcp.json:1-9`, Claude Code skills (`.claude/skills/`), Hiera contract argv templates (`tools/hiera/contract.py:14-21,55-65`).

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5) | Code-Cited Justification |
|---|---:|---|
| **#1 Model-Agnostic / Adapters** | **2** | `main` is hard-coupled to Claude Code (`setup.sh:98`, `.claude/skills/research/SKILL.md:13,547-552` uses `Skill`/`Agent`/`AskUserQuestion`/`CronCreate`). Zero Codex/Kimi/Antigravity/ACP adapters exist on `main` despite `README.md:29`. Cross-model review is model-agnostic via `mcp-servers/llm-review/server.py:96-148`, and `tools/` CLIs are agent-neutral. |
| **#2 Sim / Experiment Tracker** | **3** | Strong dual layer: flexible many-to-many plain-text `wiki/experiments/*.md` (`runtime/schema/entities.yaml:122-160`, enforced transitions `tools/research_wiki.py:1607-1704`) + Hiera's locked append-only event ledger, multi-parent DAG, and immutable SHA-256 snapshots (`tools/hiera/ledger.py:22-257`, `cli.py:246-277`). Held back by single-scalar float coupling (`tools/hiera/contract.py:61-65,160-165`) and bare 5-column HTML experiment table with zero Hiera UI (`app/modules/dashboard.js:304-331`). |
| **#3 Subagents & Worktrees** | **2** | Clever `/init` parallel git worktree fan-out (`parallel-ingest.md:11-69`), `.gitattributes:25-28` `merge=union`, deterministic linked-worktree guard (`tools/research_wiki.py:791-824`), and remote PGID kill in `tools/hiera/remote_worker.py:809-838`. However: no subagent hierarchy/tracker UI, prompt-only worktree lifecycle, local POSIX PGID leak (`tools/hiera/evaluator.py:53-76`), stale lock deadlock (`tools/hiera/common.py:163-184`), and `.gitignore:45-93` clashes with `parallel-ingest.md:14`. |
| **#4 Chat Tree & Prompt Cache** | **0** | Completely absent on `main`. No chat UI, conversation tree/DAG, side-chat branching, distill/merge-back path, or prompt-cache prefix management. `tools/serve.py:42-51` delegates all agent interaction to copy-pasted Claude Code CLI commands; `mcp-servers/llm-review/server.py:55,246-277` holds only linear in-memory threads lost on exit. |
| **#5 Explorer & Scientific Media** | **2** | SPA Reader renders GFM Markdown + KaTeX math + `[[wikilink]]` + backlinks (`app/modules/reader.js:4-15,186-276`), Cytoscape graph (`app/modules/graph.js`), Obsidian `.canvas` export (`tools/visualize.py`), and TikZ/pgfplots rasterization (`tools/rasterize_latex.py`). No general file explorer, code/PDF/LaTeX live preview, plot gallery, or HDF5/NPZ/Parquet viewer; `marked.parse()` injected via unsanitized `innerHTML` (`app/modules/reader.js:210,267`). |
| **#6 Knowledge Graph & Memory** | **4** | Standout subsystem. Data-driven YAML ontology (`runtime/schema/{entities,edges,xref,conventions}.yaml`, `runtime/loader.py:37-237`), Git-diffable Markdown + JSONL edges, dynamic frontmatter edge projection (`tools/research_wiki.py:586-678`), layout cleanly decoupled from content (`app/modules/graph.js:242-300`, `tools/visualize.py:232-300`), purpose-budgeted context packing with failed-idea anti-repetition memory (`tools/research_wiki.py:1244-1417`), and 8-check xref auto-fixer (`tools/lint.py:173-850`). Minor deductions: ML-centric schema, non-enforced `writers.yaml`, and v1.5.0 claim-verification/quarantine missing on `main`. |
| **#7 Workspace Hygiene & GC** | **3** | Clear ownership boundaries (`runtime/schema/conventions.yaml:20-25`, `docs/runtime-directory-structure.en.md`), deterministic linter (`tools/lint.py`), dry-run-by-default reset plans (`tools/reset_wiki.py:52-84,170-172`), and isolated `runs/hiera/` sidecar. Lacks soft-trash/reference-aware GC (`tools/reset_wiki.py:118-125` hard-deletes untracked `raw/`), misses root `.checkpoints/` in reset (`tools/reset_wiki.py:138` vs `tools/serve.py:96`), and has no stale artifact pruning. |
| **#8 Physics-Specific Capability** | **1** | KaTeX math (`app/modules/reader.js:15`), `TEXINPUTS`-aware TikZ/pgfplots rasterization (`tools/rasterize_latex.py:120-129`), `latexmk` checks (`/paper-compile`), and NaN/Inf log scanning (`tools/hiera/remote_worker.py:54-59`) are helpful. Everything else is ML-locked: `entities.yaml:133-140` (`model/dataset/hardware/framework`), ML-only `foundations-catalog.yaml:1-74`, `train.py` + CIFAR/ImageNet/7B assumptions (`exp-run/SKILL.md:95-161`), ML-only `--venue` flags (`research/SKILL.md:3`), single-scalar Hiera scoring, zero Slurm/HDF5/NPZ/convergence-tolerance primitives. |
| **A1 Workbench UI/UX** | **2** | Clean, zero-build SPA with SSE live-reload (`tools/serve.py:737-766`, `app/modules/main.js:97-137`), top-nav slug jump, fixed 3-pane Reader, Cytoscape graph, and inline lint/checkpoint cards (`app/modules/dashboard.js:494-520`). No split/dockable panes, no pop-out windows, no file-path reveal/copy/open-externally, no Research Tree UI, CDN-only assets (`app/index.html:7`, `app/modules/graph.js:11`), and clunky copy-paste intent modals (`app/modules/intent.js:49-98`). |
| **A2 Remote Control & HPC** | **2** | No persistent headless agent daemon or authenticated remote UI (`tools/serve.py:1046` binds unauthenticated HTTP `127.0.0.1:8765`). Zero Slurm/PBS/LSF support on `main`. `tools/remote.py` has real launch and file-pull bugs (`613`, `752`), hardcodes `BatchMode=yes` (`264`), and runs `screen` on login hosts. Conversely, `tools/hiera/remote_adapter.py` + `remote_worker.py` implement solid crash-recoverable detached SSH execution (though polling opens a fresh SSH + 35KB base64 pipe every 5s and pulls only logs + 1 JSON ≤16MB). |
| **A3 Forkability & Modularity** | **4** | Exceptionally readable, flat Python+YAML+vanilla-JS modules with zero build toolchain or DB migrations; `runtime/` and `tools/hiera/` are cleanly decoupled and liftable. Deductions for paste-synced schema maps in `app/modules/{schema,graph,reader}.js`, triplicated bilingual skills (`i18n/{en,zh}` + `.claude/`), and upstream shift toward closed-source cloud platform. |
| **A4 Extension Surface** | **3** | YAML schema edits in `runtime/schema/*.yaml` propagate automatically via `runtime/loader.py:20-21`; modular `.claude/skills/`, standard `.mcp.json`, and Hiera argv contracts offer clean declarative seams. Missing: pluggable UI view/renderer registry, pluggable compute backend interface (`tools/hiera/contract.py:173` hardcodes `local|remote`), and ACP/multi-agent adapters. |
| **A5 License & Packaging** | **3** | Clean MIT `LICENSE:1-21` and MIT frontend JS deps (no tldraw/watermark traps). Docked for **AGPL-3.0 `PyMuPDF`** in `requirements.txt:1`, missing `pyproject.toml`, `setup.sh:134` failing to install `mcp-servers/llm-review/requirements.txt` (`httpx`) while `.mcp.json:4` invokes system `python3` instead of `.venv/bin/python`, jsDelivr CDN dependency, and closed-source cloud split. |
| **A6 Safety Invariants** | **3** | `tools/hiera/` is notably strong: SHA-256 frozen contracts (`contract.py:225-248`), immutable snapshot digests (`evaluator.py:119-135`), `shell=False`, symlink-chain rejection (`remote_worker.py:142-208`), `O_EXCL` writes (`489-497`), human approval gate, and budget reservation (`ledger.py:103-130`). Offset by blanket `"Bash(*)"` defaults (`config/settings.local.json.example:4`), non-enforced `writers.yaml:3-14`, `rsync --delete` (`tools/remote.py:469`), unsanitized `innerHTML` (`app/modules/reader.js:210,267`), and unauthenticated `POST`/`PATCH` without Origin checks (`tools/serve.py:318-365`). |

---

## 4. Source-Code Probe Findings

### 1. Data Model & Graph Schema (`#2`, `#6`)
- **Pure Git-diffable plain text with schema-as-code:** All 9 entity types (`papers`, `concepts`, `topics`, `people`, `ideas`, `methods`, `experiments`, `Summary`, `foundations`) are stored as Markdown with YAML frontmatter (`runtime/schema/entities.yaml:17-183`), while semantic edges (`wiki/graph/edges.jsonl`) and citations (`wiki/graph/citations.jsonl`) are append-only JSONL (`runtime/schema/conventions.yaml:27-30`). `runtime/loader.py:62-198` derives all required fields, valid enums/ranges, edge specs, and lifecycle state machines directly from YAML.
- **Flexible graph edges + dynamic frontmatter projection:** Experiment lineage is **not** locked to a single `parent_id` or Git branch: `experiments` link to `ideas` (`linked_idea`) and `methods` (`evaluates_methods`), emit typed `tested_by`/`supports`/`invalidates` edges (`runtime/schema/edges.yaml:98-145`), and Hiera candidates carry multi-parent `parents: list[str]` (`tools/hiera/cli.py:246-268`). `tools/research_wiki.py:586-678` dynamically projects frontmatter link fields into `fm_<kind>_<field>` edges without duplicating them on disk.
- **Layout cleanly separated from content:** Force-directed coordinates live exclusively in runtime Cytoscape memory (`app/modules/graph.js:242-300`) or derived `.canvas` exports (`tools/visualize.py:232-300`), never inside entity Markdown or JSONL files.
- **Doc-vs-code drift on `main`:** `CHANGELOG.md:9-17` lists v1.5.0 features (`verify-claims` CLI, edge trust gate / quarantine, SciEvolve scheduled workflows) and `CHANGELOG.md:96` cites "2125 tests", yet `main` (`3be3999`) contains zero occurrences of `verify-claims`/quarantine/SciEvolve in source code and only 2 test files (`tests/test_hiera_local.py`, `.sleepcode/tests/test_discover_from_venue.py`).

### 2. Run Cards & Metric Coupling (`#2`, `#8a`)
- **Single-scalar hard-wiring in Hiera:** `tools/hiera/contract.py:61-65,160-165` mandates a single `score_path` + `direction in {"minimize", "maximize"}`; `tools/hiera/evaluator.py:227-241` and `tools/hiera/remote_adapter.py:570-585` reject any run whose `score_path` does not resolve to one finite float; `tools/hiera/ledger.py:247-257` and `tools/hiera/scheduler.py:24-31` rank solely by `best_score`. Multi-observable physics vectors, tolerance-based health checks (e.g., norm/energy conservation, basis-truncation convergence), and regime coverage plots are unsupported.
- **Sparse experiment UI:** `app/modules/dashboard.js:304-331` renders experiments only as a plain 5-column table (`Slug`, `Status`, `Linked idea`, `Started`, `Est.`) with no run cards, no metric deltas, no plots, and no visibility into `runs/hiera/`.
- **ML-centric experiment templates:** `runtime/schema/entities.yaml:133-140` hardcodes `setup.{model, dataset, hardware, framework}`; `.claude/skills/exp-run/SKILL.md:95-103,157-161` hardcodes `train.py`, multi-seed `seed_{N}.json` mean±std, and CIFAR/ImageNet/7B LLM runtime tables; `.claude/skills/prefill/foundations-catalog.yaml:1-74` contains exclusively ML/NLP/CV/RL entries.

### 3. Chat Tree & Prompt Builder (`#4`)
- **No chat tree or prompt builder:** `tools/serve.py:42-51,769-800` explicitly defines a "skill-intent boundary": the SPA holds no LLM session and only formats `/skill ...` strings into a copy-to-clipboard modal (`app/modules/intent.js:18-98`).
- **Linear, volatile review threads:** `mcp-servers/llm-review/server.py:55,246-277` stores multi-turn review conversations in an in-memory Python dict `_threads[thread_id]` (no persistence, no tree branching/forking, no distill/merge-back, no prompt-cache prefix control).
- **Context compilation (borrowable pattern):** While not a chat tree, `tools/research_wiki.py:1244-1417` (`compile_context --for ideation|experiment|writing|review|general`) deterministically builds a character-budgeted `context_brief.md` that foregrounds **failed ideas (`failure_reason`)**, open gaps, and highest-degree methods — an effective anti-repetition memory pattern.

### 4. Agent Protocol & Subagent Lifecycle (`#1`, `#3`)
- **Claude-Code lock-in on `main`:** Despite `README.md:29` advertising Claude Code, Codex, Kimi Code, and Antigravity, `main` ships **only** `.claude/skills/` + `CLAUDE.md` + `setup.sh:93-108` (`"Claude Code is required"`), invoking Claude-Code-native `Skill`, `Agent`, `AskUserQuestion`, and `CronCreate` (`.claude/skills/research/SKILL.md:13,76,150,547-552`). (Separate unmerged branches `autosci-codex`, `autosci-opencode`, `hiera-opencode-dev` exist on GitHub remote.)
- **Cross-model review MCP (`mcp-servers/llm-review/server.py`):** Clean 384-line zero-SDK stdio MCP server handling both `Content-Length` and NDJSON framing (`server.py:82-94,330-366`), retrying 429/504 with fallback model (`110-148`), and pairing with the blind-review prompt discipline in `.claude/skills/shared-references/cross-model-review.md` and `.claude/skills/exp-eval/SKILL.md:77-136`. Note bug/fragility: `server.py:303` sends a provider-specific `web_search` tool payload (`max_keyword`, `force_search`) that fails on standard OpenAI-compatible endpoints, and `setup.sh:134` never installs `mcp-servers/llm-review/requirements.txt` (`httpx`).
- **Worktree fan-out/fan-in + deterministic guard:** `.claude/skills/init/references/parallel-ingest.md:11-69` isolates parallel `/ingest` subagents in `../.worktrees/$WT_BRANCH` from a committed `BASE_COMMIT`, relies on `.gitattributes:25-28` (`merge=union` on `wiki/log.md`, `edges.jsonl`, `citations.jsonl`, `index.md`), and protects against merge collisions via `tools/research_wiki.py:791-824,839` (`_is_linked_worktree()` refuses derived graph rebuilds inside linked worktrees).
- **Bugs & gaps in lifecycle/cleanup:**
  - **`.gitignore` vs. worktree fan-out clash:** `.gitignore:45-93` ignores `wiki/*/*`, `raw/*/*`, and `.checkpoints/`, causing `git add wiki/ raw/papers/ ... .checkpoints/init-prepare.json` in `parallel-ingest.md:14` to fail unless `-f` is used or `.gitignore` is edited.
  - **Local PGID leak:** `tools/hiera/evaluator.py:50-76` sets `CREATE_NEW_PROCESS_GROUP` on Windows but does **not** pass `start_new_session=True` or use `os.killpg` on POSIX, so `process.terminate()`/`kill()` leaves child worker processes alive on timeout (contrast `tools/hiera/remote_worker.py:809-838,858`, which properly uses `start_new_session=True` + `os.killpg`).
  - **Stale lock deadlock:** `tools/hiera/common.py:163-184` `exclusive_lock` creates a sibling `.lock` file via `O_CREAT | O_EXCL` with no PID liveness check; a `SIGKILL`'d process permanently wedges the Hiera run.
  - **No subagent hierarchy UI or cascade cleanup:** No persistent registry of active subagents, worktrees, or remote PIDs.

### 5. Workbench UI/UX, Editing & Scientific Media (`#5`, `A1`)
- **SPA architecture:** Zero-build ES modules (`app/modules/*.js`) with hash routing (`#/reader`, `#/graph`, `#/dashboard`, `#/tag/:name` in `app/modules/router.js:23-72`), 1.5s mtime-polling SSE live-reload (`tools/serve.py:203-280,737-766`) with a 2.5s self-write suppression window (`app/modules/main.js:95,111`), and a fixed 3-pane Reader (`siblings | metadata+Markdown | outgoing+backlinks`, `app/modules/reader.js:259-276`) with inline frontmatter/edge/citation popovers.
- **No Research Tree UI on `main`:** `app/modules/graph.js:11,57-228` renders a generic Cytoscape force-directed knowledge graph (entity/edge filters, BFS highlight, shortest-path query), **not** the branching Research Tree pictured in `assets/research-tree.*.webp` (`README.md:14-15`).
- **Missing workbench primitives:** No split/dockable panes, no pop-out windows, no general file tree, no file-path tracing (copy path / reveal in explorer / open externally; Obsidian URIs were removed per `app/modules/graph.js:8`), no live PDF/LaTeX/code/Lean/plot/HDF5/NPZ/Parquet viewers, and CDN-coupled assets (`cdn.jsdelivr.net`, `app/index.html:7`, `app/modules/graph.js:11`, `app/modules/reader.js:4-6`) fail offline.
- **XSS risk in Reader:** `app/modules/reader.js:210,267` renders `resolveWikilinks(marked.parse(body || ""))` directly into `innerHTML` with no sanitizer (e.g., DOMPurify).
- **Strong offline LaTeX/TikZ tooling:** `tools/rasterize_latex.py:58-160` extracts `\usetikzlibrary`/`pgfplots` from `main.tex`, compiles standalone snippets with `TEXINPUTS` set to `paper_dir` (resolving `\input{}` and `.dat` files), and saves `_failed/<name>/` logs on failure.

### 6. Remote Control & HPC Execution (`#2`, `#8i`, `A2`)
- **Zero Slurm/PBS/LSF integration:** Grep across the entire repository confirms zero `sbatch`/`squeue`/`scancel`/Slurm code (despite `README.md:29`).
- **Verified bugs in `tools/remote.py`:**
  1. **Broken command quoting (`tools/remote.py:613`):** `inner_cmd += f" && {gpu_part}{shlex.quote(user_cmd)} 2>&1 | tee {q_log_file}"`. Passing `--cmd "bash experiments/code/{slug}/run.sh"` (as instructed by `.claude/skills/exp-run/SKILL.md:187-190`) quotes the whole string into `'bash experiments/code/.../run.sh'`, which `bash -c` attempts to execute as a single literal filename with spaces (`command not found`).
  2. **Broken single-file pull (`tools/remote.py:752`):** `src = f"{cfg['user']}@{cfg['host']}:{remote_path.rstrip('/')}/"` unconditionally appends `/`, breaking single-file pulls such as `--remote-path "logs/exp-{slug}.log"` documented in `.claude/skills/exp-run/SKILL.md:298-300`.
  3. **Substring session collision (`tools/remote.py:589,644`):** `session_name in (stdout or "")` against `screen -ls` falsely matches prefixes (`exp-1` matches `exp-10`).
  4. **HPC hostility:** Hardcodes `BatchMode=yes` (`tools/remote.py:264,283,542`, failing on MFA/Duo clusters without manual ControlMaster), runs `screen -dmS` directly on SSH hosts (prohibited on HPC login nodes), syncs with `rsync -avz --delete` (`469`), and `PULL_DEFAULT_EXCLUDE` (`54-56`) only excludes ML checkpoints (`.pt`/`.safetensors`/`.bin`), not large physics dumps (`.h5`/`.npz`/`.nc`/`.parquet`).
- **Much stronger Hiera remote worker (`tools/hiera/remote_adapter.py` + `remote_worker.py`):** Zero-dependency stdlib worker with symlink-chain rejection (`remote_worker.py:142-208`), SHA-256 token-bound idempotent `deploy`/`check`/`collect` (`398-409,664-730`), pre-SSH crash-safe handle persistence (`remote_adapter.py:289-312`), detached `start_new_session=True` execution with `os.killpg` timeout cleanup (`remote_worker.py:649-650,809-838`), and disconnect-safe non-blocking `inspect`/`recover` (`remote_adapter.py:422-502`). **Limits for HPC:** still direct SSH (no Slurm), opens a new SSH connection piping ~35KB base64 `remote_worker.py` every `remote_poll_seconds=5` (`remote_adapter.py:130-159,408-420`), and collects only 4 logs (≤1MB tail) + 1 JSON file (≤16MB, `remote_worker.py:47-48,760-792`).
- **No persistent Machine A ↔ Laptop C control plane:** `tools/serve.py:1046` serves unauthenticated loopback HTTP for wiki inspection/metadata PATCH only; `/research` Stage 3b (`research/SKILL.md:269-305`) writes `wiki/outputs/pipeline-progress.md` for manual terminal resumption later.

### 7. Workspace Hygiene, Hooks & Safe Deletion (`#7`, `A6`)
- **Clear ownership & deterministic linting:** `runtime/schema/conventions.yaml:20-25` separates read-only user inputs (`raw/{papers,notes,web}`), skill staging (`raw/{discovered,tmp}`), derived graph (`wiki/graph/`), and append-only `wiki/log.md`. `tools/lint.py:173-850` enforces 8 structural invariants with structured auto-fix (`--fix --dry-run`) and is wired directly into the web dashboard (`/api/lint`, `/api/lint/fix`, `tools/serve.py:910-925`).
- **Non-enforced policy & destructive reset gaps:** `runtime/policy/writers.yaml:3-14` explicitly states `"STATUS: SPEC, NOT A RUNTIME GATE"`. `tools/reset_wiki.py:118-125` hard-deletes untracked files under `raw/` via `shutil.rmtree`/`unlink` (guarded only by `--yes` and prompt instructions, with no soft-trash or reference check), and `tools/reset_wiki.py:138` only clears `wiki/.checkpoints/*.json`, missing root `.checkpoints/` used by `tools/serve.py:96` and `/init` (`parallel-ingest.md:8`).
- **Over-broad default permissions:** `config/settings.local.json.example:3-10` recommends `"Bash(*)"`, `"Edit(*)"`, `"MCP(*)"` for Claude Code; `tools/serve.py:318-365` has no Origin/Host/CSRF checks on mutating `POST`/`PATCH` routes.

### 8. Forkability, Extension Surface & Customization Seam (`A3`, `A4`, `A5`)
- **High module clarity:** `runtime/` + `tools/research_wiki.py` + `tools/lint.py` and `tools/hiera/` are cleanly self-contained with minimal external dependencies (`PyYAML` for `runtime/`; stdlib-only for `tools/hiera/`!).
- **Packaging & license traps:** `PyMuPDF>=1.23.0` (`requirements.txt:1`) is AGPL-3.0 (used for PDF extraction in `tools/prepare_paper_source.py` / ingest; easily avoided if not borrowing PDF parsing). `app/modules/{schema,graph,reader}.js` duplicate schema constants with explicit "paste-sync" comments (`app/modules/graph.js:20-23`). Upstream `README.md:33-38` signals active feature velocity has moved to the closed-source Web Platform, making long-term fork rebasing low-value and fragile.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### Recommended Strategy: **`BORROW MODULE / PATTERN`** (Effort: **`M`**)

Do **not** fork `PKU-DAIR/AutoSci` as our harness backbone (`XL` effort: you would still have to build the multi-agent/ACP runtime, chat tree, interactive split-pane workbench, Slurm scheduler, and scientific media viewers from scratch, while fighting ML assumptions baked across 27 bilingual skills and an upstream diverging toward a closed SaaS platform). Instead, lift four self-contained MIT modules/patterns directly into our harness:

1. **Schema-as-Code Plain-Text Knowledge Graph (`runtime/` + `tools/research_wiki.py` + `tools/lint.py` + `.gitattributes`) — Effort `S–M`:**
   - **Files to lift:** `runtime/loader.py`, `runtime/schema/{entities,edges,xref,conventions}.yaml`, `tools/research_wiki.py` (`project_frontmatter_edges`, `compile_context`, `transition`, `add_edge`, `dedup_edges`, `_is_linked_worktree`), `tools/lint.py`, `.gitattributes`.
   - **Physics adaptation:** Replace ML-only entities/fields in `runtime/schema/entities.yaml` with physics-native schemas (e.g., `derivations`, `models`/`hamiltonians`, `simulations`, `observables`, `regimes`, `claims`, `papers`) and add physics edges (`converges_with`, `limits_to`, `validates_numerically`, `discrepancy_with`). Because `runtime/loader.py` is fully YAML-driven, CLI + linter + xref-fixer adapt automatically.
   - **Drop `PyMuPDF` (AGPL-3.0):** Do not lift `tools/prepare_paper_source.py` or `requirements.txt:1`; keep the borrowed core pure MIT + PyYAML.

2. **Fail-Closed Experiment Contract, Event Ledger & Remote Worker (`tools/hiera/`) — Effort `M`:**
   - **Files to lift:** `tools/hiera/{common,contract,ledger,semantic_space,remote_worker,remote_adapter}.py` (zero external pip dependencies!).
   - **Physics adaptation:**
     - Generalize `contract.py:61-65` and `evaluator.py:224-242` from a single `score_path` float to a structured **multi-observable + numerical-health contract** (e.g., convergence tolerances, conservation-law checks, regime metadata, and artifact manifest pointers).
     - Fix the 3 audit issues during extraction: add POSIX `start_new_session=True` + `os.killpg` in `evaluator.py:53-76`, add PID-validated stale-lock recovery in `common.py:163-184`, and replace per-poll fresh SSH invocations in `remote_adapter.py:130-159` with SSH `ControlMaster` multiplexing + a **Slurm backend adapter** (`sbatch`/`squeue`/`sacct` + selective rsync pull-back excluding/filtering large `.h5`/`.npz` binaries).

3. **Standalone LaTeX/TikZ/pgfplots Rasterizer (`tools/rasterize_latex.py`) — Effort `S`:**
   - Drop-in MIT utility (`281 LOC`, stdlib + optional Pillow) for compiling TikZ/pgfplots/circuit diagrams to cropped PNGs with `TEXINPUTS` forwarding and `_failed/` debug artifacts.

4. **Zero-SDK Cross-Model Scientific Review MCP (`mcp-servers/llm-review/server.py` + `.claude/skills/shared-references/cross-model-review.md`) — Effort `S`:**
   - Clean 384-line MCP server + blind-review protocol (fix the `.venv` Python path in `.mcp.json`, drop the non-standard `web_search` tool at `server.py:279-321`, and optionally persist threads to disk).

### Extension Seams Without Forking (If Composing Directly)
- **Schema extension:** Edit `runtime/schema/{entities,edges,xref}.yaml` + `runtime/templates/*.md.tmpl`; `runtime/loader.py`, `tools/research_wiki.py`, and `tools/lint.py` pick up changes without code edits.
- **MCP / CLI integration:** Invoke `tools/research_wiki.py`, `tools/lint.py`, and `python -m tools.hiera.cli` directly from any external agent (Codex, OpenCode, Antigravity, Gemini CLI) via shell/MCP wrapper; consume `tools/serve.py`'s `/api/graph`, `/api/entities`, and `/api/events` SSE feed from a richer workbench UI.

### If Someone Still Chose to Fork (Not Recommended — Effort `XL`, High Rebase Risk)
- **Directories requiring major overhaul:** `app/` + `tools/serve.py` (replace copy-paste intent SPA with live agent workbench + Research Tree + HDF5/PDF/plot viewers), `tools/remote.py` (fix bugs at lines `613`/`752` and add Slurm/MFA), `tools/hiera/{contract,evaluator,ledger,scheduler,remote_adapter}.py` (multi-observable physics metrics + Slurm), `.claude/skills/` + `i18n/{en,zh}/` (decouple from Claude Code into ACP/multi-agent adapters and remove ML assumptions).
- **Upstream rebase risk:** **High** — active development is concentrated in the closed-source Web Platform (`README.md:33-38`), while `main` has doc/changelog drift and unmerged agent-port branches (`autosci-codex`, `autosci-opencode`).
