# Repo Audit: `ResearAI/DeepScientist`

- **URL:** https://github.com/ResearAI/DeepScientist
- **Audited Commit:** `b366244` (`2026-06-28`) · **Verified License:** `Apache-2.0` (`LICENSE:1-186`; lightweight fork-permissive `TRADEMARK.md:1-109`; clean MIT/Apache-2.0 UI & skill deps)
- **Track:** `Tier-1` — `Track A: Dedicated Research Harnesses, OpenResearch Forks & Physics/Lean Workbenches`
- **Primary Stack:** Python 3.11+ (`ThreadingHTTPServer` + `websockets` + `mcp` + optional `acp`) · React 18 / TypeScript / Vite / `@xyflow/react` / Monaco / Tiptap / xterm.js / `pdfjs-dist` · Ink React TUI (`src/tui/`) · Git + plain-text JSON/JSONL/YAML/Markdown storage
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `M` *(to extract and adapt its strongest subsystems; `XL` if attempting to fork the full app into a physics harness)*

---

## 1. Executive Verdict

DeepScientist (`v1.6.0`) is a genuinely mature, Apache-2.0 autonomous research harness built around a **Quest-as-Repo** architecture (each quest is a plain-text Git repo with YAML/JSON/Markdown artifacts) and a persistent headless Python daemon serving a rich React workbench, an Ink TUI, and 8 chat-bot connectors. Its standout engineering achievements are its **4 isolated CLI runner adapters** (`Codex`, `Claude Code`, `Kimi`, `OpenCode`) unified over 3 built-in stdio MCP servers (`memory`, `artifact`, `bash_exec`), its **PTY `TerminalRuntime` + POSIX `PGID` process control**, its **3-layer context/log compaction pipeline** (`evidence_packets.py`, `runtime_storage.py`, head/tail log slimming), an **Overleaf-style embedded LaTeX + TinyTeX + PDF annotation workbench**, and a brand-new `artifact.science(...)` typed evidence schema (`computed`/`parsed`/`digitized`/`hypothesis`).

However, source inspection reveals hard walls for theoretical and computational physics: (1) core experiment evaluation is still hard-wired to single-scalar `>`/`<` vs. baseline on Git branches with no tolerance-based numerical checks or regime views; (2) the visual Research Canvas projects Git branches and linear chronological sequences — **ignoring `parent_node_ids`/`related_node_ids` logical edges** on `science.*` nodes with zero transitive staleness; (3) the runtime is strictly **single-agent per quest** (`SingleTeamService` is a 24-line stub) over a **single linear `.ds/conversations/main.jsonl`** chat with stateless one-shot CLI turns; (4) `plugins.yaml` and `mcp_servers.yaml` are **unwired dead config** (and `ClaudeRunner` actively blocks third-party MCP servers via `--allowedTools`); and (5) core logic lives inside 5k–16k-line monolith files (`artifact/service.py` is 16,105 lines). **Recommendation:** Do **not** adopt or fork as our backbone (`XL` rewrite and high rebase tax); instead **borrow** its multi-CLI runner isolation pattern, PTY/PGID runtime, log/evidence compaction pipeline, Quest-as-Repo layout + decoupled `.ds/lab_canvas_state.json`, `artifact.science` claim-provenance schema, and TinyTeX/PDF-annotation patterns (`M`).

---

## 2. Verified Architecture & Code Map

```text
ResearAI/DeepScientist/
├── LICENSE / TRADEMARK.md          # Apache-2.0 + fork-friendly trademark rules
├── pyproject.toml / package.json   # Python >=3.11 package `deepscientist` + npm CLI wrapper `ds`
├── src/deepscientist/              # Python backend & persistent daemon (zero external DB)
│   ├── cli.py                      # `ds` CLI (`daemon --host --port --auth`, `new`, `memory`, `latex`, ...)
│   ├── daemon/
│   │   ├── app.py (8,890 L)        # ThreadingHTTPServer + websockets PTY + SSE streams + auth + delete_quest
│   │   ├── sessions.py (49 L)      # Linear QuestSession <-> multi-channel source bindings
│   │   └── api/{router,handlers}.py
│   ├── quest/
│   │   ├── layout.py (147 L)       # Quest-as-Repo directory contract, quest.yaml, .gitignore
│   │   ├── service.py (8,327 L)    # State projections, .ds/lab_canvas_state.json, main.jsonl, file ops
│   │   └── node_traces.py (586 L)  # Event/artifact trace materializer
│   ├── artifact/
│   │   ├── schemas.py (188 L)      # Core artifacts + 6 SCIENCE_NODE_TYPES + SCIENCE_CLAIM_TYPES
│   │   ├── metrics.py (1,443 L)    # Metric contracts, compare_with_baseline, compute_progress_eval
│   │   ├── charts.py (567 L)       # Pillow PNG scalar-vs-run-index timeline renderer
│   │   └── service.py (16,105 L)   # Research canvas, branch/worktree ops, experiments, science(), paper pipeline
│   ├── memory/
│   │   ├── service.py (459 L)      # 6-kind YAML-frontmatter Markdown cards + quest/global/shared visibility
│   │   └── frontmatter.py
│   ├── gitops/
│   │   ├── service.py (130 L)      # init_repo, create_worktree, checkpoint_repo
│   │   ├── diff.py (965 L)         # list_branch_canvas (Git-ref tree), list_commit_canvas, diffs
│   │   └── graph.py (72 L)         # Static git-log JSON/SVG/PNG exporter
│   ├── runners/
│   │   ├── base.py (126 L)         # RunRequest/RunResult + DEFAULT_BUILTIN_MCP_SERVER_NAMES
│   │   ├── registry.py (35 L)      # Pluggable runner factory registry
│   │   ├── simple_cli.py (538 L)   # Shared stateless subprocess loop, E2BIG fallback, interrupt killpg
│   │   ├── codex.py (1,659 L)      # Codex CLI exec + TOML MCP inject + chat-wire guard + telemetry
│   │   ├── claude.py (391 L)       # Claude CLI -p --no-session-persistence + isolated CLAUDE_CONFIG_DIR
│   │   ├── kimi.py (334 L)         # Kimi CLI --print --yolo + isolated HOME + config.toml timeout
│   │   └── opencode.py (414 L)     # OpenCode CLI run --pure + isolated XDG_CONFIG_HOME
│   ├── mcp/server.py (2,916 L)     # 3 stdio MCP namespaces: `memory`, `artifact`, `bash_exec`
│   ├── acp/{bridge,envelope}.py    # Optional `agent-client-protocol` notification translator
│   ├── prompts/builder.py (2,285 L)# Monolithic per-turn prompt assembler + STAGE_MEMORY_PLAN
│   ├── bash_exec/
│   │   ├── runtime.py (704 L)      # PTY/pipe TerminalRuntime, 1.5MB replay buffer, PGID stop
│   │   └── service.py (1,659 L)    # Detached/await/read/kill shell sessions + 1MB log compaction
│   ├── team/service.py (24 L)      # `SingleTeamService` stub (lists `.ds/worktrees/` dirs only)
│   ├── process_control.py (168 L)  # POSIX start_new_session + os.killpg + /proc zombie check
│   ├── evidence_packets.py (590 L) # Tool-result sidecar compaction (>8KB -> `.ds/evidence_packets/`)
│   ├── runtime_storage.py (303 L)  # `slim_quest_jsonl()` atomic compaction -> gzipped `.ds/slim_backups/`
│   ├── latex_runtime.py (585 L)    # Local pdflatex/xelatex/lualatex + TinyTeX + log issue parser
│   ├── arxiv_library.py (275 L)    # Per-quest arXiv PDF/BibTeX index under `literature/arxiv/`
│   ├── annotations.py (343 L)      # Persistent PDF highlight/note/question/task annotations
│   ├── channels/*                  # 8 remote chat connectors (Telegram/Slack/Discord/WeChat/Feishu/QQ/WA/Lingzhu)
│   └── config/{models,service}.py  # YAML configs (`config`, `runners`, `connectors`, unwired `plugins`/`mcp_servers`)
├── src/skills/                     # Stage & companion SKILL.md bundles (incl. `science/` w/ 169 package cards)
├── src/tui/                        # React/Ink terminal UI client
└── src/ui/                         # React 18 + Vite web workbench
    ├── src/components/workspace/   # WorkspaceLayout.tsx (157KB), QuestWorkspaceSurface.tsx (195KB), file-link reveal
    ├── src/lib/plugin/             # Compile-time PluginRegistry + BuiltinPluginLoader
    ├── src/lib/plugins/            # Monaco, LatexPlugin (2,673 L), PdfViewer, Novel/Tiptap, xterm, GitDiff, Lab
    ├── src/lib/plugins/lab/        # LabQuestGraphCanvas.tsx (6,610 L, ReactFlow + Dagre)
    └── src/lib/api/lab.ts (5,385 L)# Local quest graph projection (ignores science logical edges)
```

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **4** | Pluggable `register_runner` (`runners/registry.py:21-35`) with 4 CLI adapters (`codex.py`, `claude.py`, `kimi.py`, `opencode.py`) over harness-owned Git/JSONL state, isolated per-workspace homes, unified 3-namespace MCP injection (`runners/base.py:12`), and optional ACP bridge (`acp/bridge.py:120-172`). Docked from 5: `claude`/`kimi`/`opencode` are `supported_experimental` (`config/models.py:159,176,193`), telemetry/compaction skews to Codex (`codex.py:143-174,1145-1155`), single runner per quest, and `mcp_servers.yaml` is unwired. |
| **#2 Physics Sim Tracker** | **3** | Strong baseline metric contracts with mandatory descriptions/derivations (`artifact/metrics.py:236-321`), multi-slice analysis campaigns (`artifact/service.py:12204`), Pillow timeline PNGs (`artifact/charts.py:28-259`), and typed `science.computational_run`/`science.parameter_sweep` schemas (`artifact/schemas.py:18-46`). However, main-experiment verdicts remain strictly scalar `>`/`<` vs. baseline (`metrics.py:1159-1259`) tied to Git branches (`artifact/service.py:11665`), with zero tolerance health checks, regime coverage views, or native remote HPC artifact sync (`src/skills/science/references/hpc-via-bash-exec.md:3-4`). |
| **#3 Subagents Tracker** | **2** | Strictly single-agent per quest: `team/service.py:8-24` is a 24-line `SingleTeamService` stub, every runner hardcodes `DS_TEAM_MODE="single"` (`simple_cli.py:99`, `claude.py:148`, `kimi.py:151`, `opencode.py:107`), Claude's native `Task` tool is banned (`claude.py:15`), `max_concurrent_quests: 1` (`config/models.py:37`), and canvas agent overlay is disabled (`LabQuestGraphCanvas.tsx:4321`). Detached `bash_exec` background jobs + PGID kill + per-branch worktrees keep it above 1, but no subagent hierarchy, worktree collision detection, or worktree GC exists. |
| **#4 Side-Chat Tree** | **2** | Strictly linear chat stored in `.ds/conversations/main.jsonl` (`quest/service.py:3235,4008,4556`) with queued-message mailbox and multi-channel binding (`daemon/sessions.py:8-49`), but zero turn branching, zero side chats, and zero distill/merge-back. Stateless per-turn CLI invocations (`claude.py:195,203`, `opencode.py:155,158`) rebuild a full prompt each turn (`prompts/builder.py:117-354`), placing static system text first (`builder.py:173-178`) but preventing KV-cache continuation across branched turns. |
| **#5 Explorer & Multi-Media** | **3** | Strong authoring suite via built-in UI plugins (`builtin-loader.tsx:52-163`): Monaco editor, 2,673-line Overleaf-style `LatexPlugin.tsx` with local TinyTeX (`latex_runtime.py:142-250`), annotated `pdfjs-dist` viewer (`annotations.py:22-197`), KaTeX Markdown, Novel/Tiptap notebook, static image viewer, and Git diff viewer. Completely lacks scientific binary/array viewers (`0` hits for HDF5/NPZ/Zarr/Parquet across `src/ui/src/`), Lean 4 support, and multi-plot overlay comparison. |
| **#6 Logical Knowledge Graph** | **3** | Interactive ReactFlow+Dagre canvas (`LabQuestGraphCanvas.tsx`) backed by plain-text Git-diffable artifacts with cleanly separated layout coordinates in `.ds/lab_canvas_state.json` (`quest/service.py:539-540,619-650`), plus typed `science.*` nodes (`artifact/schemas.py:18-46`). However, `branch` view is a 1-to-1 Git branch tree (`gitops/diff.py:12-113`), `buildTraceEdges()` (`src/ui/src/lib/api/lab.ts:2745-2777`) **ignores `parent_node_ids`/`related_node_ids`** (drawing only chronological edges), Findings Memory (`memory/service.py:317-341`) has no graph edges or semantic search, and transitive staleness is absent. |
| **#7 File Org & Safe GC** | **3** | Quest-as-Repo layout (`quest/layout.py:17-52`), auto-checkpointing (`gitops/service.py:95-113`), and reversible log/event compaction (`runtime_storage.py:140-303`, `bash_exec/service.py:211-250`, `evidence_packets.py:236-338`) keep workspaces tidy. Docked by destructive raw `shutil.rmtree`/`unlink` in `delete_workspace_entries` (`quest/service.py:5848-5852`) and `delete_quest` (`daemon/app.py:5432`) with zero soft-trash, zero reference checks, zero gitignored-binary checks, and no worktree pruning or deterministic `PreToolUse` hooks. |
| **#8 Physics-Specific (#8a–#8i)** | **3** | Real arXiv PDF/BibTeX library (`arxiv_library.py:12-275`), PDF annotations (`annotations.py`), LaTeX/TinyTeX manuscript compilation (`latex_runtime.py`), episode/decision memory (`memory/service.py:12`), and `src/skills/science/SKILL.md` (169 FermiLink-derived package routing cards + `computed`/`parsed`/`digitized`/`hypothesis` claim validation in `artifact/schemas.py:121-138`). Missing isolated physics verifiers, SymPy/Lean 4 bridge, Zotero, REVTeX templates (only CS/ML venues in `src/skills/write/templates/`), notation registry, and native Slurm/HPC orchestration. |
| **A1 Frontend UI/UX & Workbench Polish** | **3** | Polished 3-column workbench + Ink TUI + mobile shell, strong in-app file reveal/highlight/open (`open-workspace-file-reference.ts:73-120`), Copy Path (`FileTreeContextMenu.tsx:317-329`, `TabContextMenu.tsx:191-198`), HTTP-safe Radix-aware clipboard (`lib/clipboard.ts:6-39`), and file draft persistence (`stores/file-content.ts:292`). Missing split editor panes (single flat tab bar in `stores/tabs.ts:23-151`), multi-window/pop-out support (`WorkspaceLayout.tsx:721` only opens GitHub), and external IDE/Finder launch. |
| **A2 Remote Control (`C → A → B`)** | **3** | Strong `C → A` split: headless persistent `ThreadingHTTPServer` + `websockets` daemon (`daemon/app.py:303,1520`) with `--host/--port/--auth` (`cli.py:128-132`), token/cookie browser auth (`daemon/app.py:323-498`), SSE streams, 1.5 MB WebSocket PTY replay (`bash_exec/runtime.py:34,290`), restart recovery, and 8 mobile/chat connectors (`channels/*`). Missing `A → B`: zero native SSH/Slurm scheduler integration, MFA-safe backoff, or selective remote artifact pull-back (`hpc-via-bash-exec.md:3-4`). |
| **A3 Forkability & Rebase Cost** | **2** | Clean zero-DB plain-text storage, reproducible `uv.lock`/`package-lock.json`, and 60+ test files, but crippled by massive God files across core backend and UI (`artifact/service.py` 16,105 L, `daemon/app.py` 8,890 L, `quest/service.py` 8,327 L, `LabQuestGraphCanvas.tsx` 6,610 L, `api/lab.ts` 5,385 L, `QuestWorkspaceSurface.tsx` 195 KB, `WorkspaceLayout.tsx` 157 KB), making upstream rebases after domain forks very costly. |
| **A4 Plugin / Extension Surface** | **2** | Internal runner registry (`runners/registry.py`), HTTP/SSE daemon IPC, and compile-time UI `PluginRegistry` (`lib/plugin/registry.ts`) exist, but external extensibility is closed or stubbed: `plugins.yaml` and `mcp_servers.yaml` are validated in `config/service.py:371-376,3100-3130` yet **never loaded at runtime**; `ClaudeRunner` blocks non-builtin MCP tools (`claude.py:208-209`); UI `BuiltinPluginLoader` only loads hardcoded `BUILTIN_PLUGIN_IMPORTS` (`builtin-loader.tsx:52-163`); and no `PreToolUse` hook API exists. |
| **A5 License & Packaging** | **5** | Clean `Apache-2.0` (`LICENSE:1-186`), explicit fork-friendly `TRADEMARK.md:54-65`, clean MIT/Apache-2.0 UI and skill dependencies (no `tldraw` or commercial watermarks; `vendor/novel-headless/package.json:5` is Apache-2.0; `nature-*/UPSTREAM_LICENSE.txt` and `write/templates/UPSTREAM_LICENSE.txt` are MIT), zero cloud lock-in (`config/models.py:106`), active 2026 commits (`v1.6.0`), and clean local/headless Python+npm packaging. |
| **A6 Safety & Data-Loss Invariants** | **3** | Solves streaming/log bloat (`evidence_packets.py:236-350`, `runtime_storage.py:140-303`, `bash_exec/service.py:211-250`) and POSIX PGID termination (`process_control.py:61-168`) cleanly. Offset by risky defaults (`ui.host: "0.0.0.0"` with `auth_enabled: False` in `config/models.py:41-43` exposing shell execution; `danger-full-access`/`bypassPermissions`/`yolo` runner defaults in `config/models.py:135-183`), unguarded `shutil.rmtree` deletes (`quest/service.py:5850`, `daemon/app.py:5432`), silent same-title memory overwrites (`memory/service.py:258-260`), and non-PGID fallback kill in `simple_cli.py:333-341`. |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model, Quest-as-Repo, Findings Memory & Graph Schema (`#2, #6`)
- **Quest-as-Repo (Strength):** Every quest initializes a standalone Git repository (`gitops/service.py:8-10`) at `<home>/quests/<quest_id>/` containing human-readable Markdown/YAML root docs (`quest.yaml`, `BRIEF.md`, `PLAN.md`, `STATUS.md`, `SUMMARY.md`) and structured directories (`artifacts/*`, `baselines/{imported,local}`, `experiments/{main,analysis}`, `literature`, `memory/{decisions,episodes,ideas,knowledge,papers}`, `paper`, `tmp`, `.ds/*`; `quest/layout.py:17-147`). Zero opaque SQLite/Postgres database — all semantic truth is plain-text JSON/JSONL/YAML/Markdown and Git-diffable.
- **Decoupled Spatial Layout (Strength):** Canvas coordinates are persisted separately in `.ds/lab_canvas_state.json` keyed by `branch`/`event`/`stage` views (`quest/service.py:539-540, 571-581, 619-650`; `handlers.py:1490-1506`), completely decoupled from semantic artifact files and Git commits.
- **Findings Memory Audit (Phase 1 Question):** `MemoryService` (`memory/service.py:12-459`) manages 6 YAML-frontmatter Markdown card types (`papers`, `ideas`, `decisions`, `episodes`, `knowledge`, `templates`) at quest scope (`<quest>/memory/`) and global scope (`<home>/memory/`), with `promote_to_global()` (`413-433`), optional cross-quest read visibility (`shared_across_quests`, `94-100, 343-411`), and stage-specific prompt injection (`STAGE_MEMORY_PLAN` in `prompts/builder.py:26-63`). **Weaknesses verified in code:** (a) `search()` (`memory/service.py:317-341, 376-411`) is a brute-force case-insensitive substring scan (`query_lower in content`) reading up to 500 Markdown files off disk — no BM25, no vector search, no structured query; (b) `write_card()` (`258-261`) names files `f"{slugify(title, kind)}.md"`, so two cards sharing a title silently overwrite the file while appending duplicate entries to `_index.jsonl`; (c) zero typed edges between memory cards and experiment runs/claims.
- **Git-Coupled Graph & Unwired Science Edges (Gap):** The primary canvas (`list_branch_canvas`, `gitops/diff.py:12-113`) hard-codes lineage to Git branches (`parent_ref`, `relation: "branch"`). While `artifact.science(...)` (`artifact/schemas.py:18-46, 96-144`; `artifact/service.py:9341-9542`) defines an append-only schema (`record_node`/`update_node`/`link_nodes`) with `parent_node_ids`, `related_node_ids`, `claim_type`, and `status="superseded"`, **`buildTraceEdges()` in `src/ui/src/lib/api/lab.ts:2745-2777` never inspects `parent_node_ids` or `related_node_ids`** — it draws only sequential timestamp/stage edges within a Git branch, rendering related IDs solely as flat strings in `ScienceNodeDetailPanel.tsx:58`. No transitive staleness engine exists.

### Probe 2 — Run Cards & Metric Coupling (`#2, #8a`)
- `validate_baseline_metric_contract_submission()` (`artifact/metrics.py:236-321`) enforces rich metric documentation (`description`, `derivation`/`origin_path`, `source_ref`) and `validate_main_experiment_against_baseline_contract()` (`324-400`) validates required metric coverage and direction alignment.
- **Hard ML Scalar Wall:** `compare_with_baseline()` (`metrics.py:1123-1207`) evaluates every metric strictly via binary scalar comparison (`run_number > baseline_number` if `maximize` else `<`, lines `1164-1167`). `compute_progress_eval()` (`1210-1259`) selects a single `primary_metric_id` to compute `beats_baseline` and `breakthrough_level` (`major`/`minor`/`none`), which directly drives green/red node coloring (`GitResearchCanvas.tsx:80-88`, `LabQuestGraphCanvas.tsx:4126`) and Pillow scalar-vs-run-index timeline PNGs (`artifact/charts.py:28-259, 316-321`). No tolerance-band pass/fail (`|err| < tol`), no invariant checks, no regime coverage grids, and no multi-observable/spectrum plot cards.
- `ScienceNodeCard.tsx:18-82` displays one `keyResults[0]` value+unit and evidence tags (`input · log · output · validation`) without plot previews or tolerance bars.

### Probe 3 — Chat Tree & Prompt Builder (`#4`)
- Chat history is strictly linear in `.ds/conversations/main.jsonl` (`quest/service.py:3235, 3678, 4008, 4556`). No message `parent_id`, no branch/fork API, no side chat, no distill/merge-back.
- `PromptBuilder.build()` (`prompts/builder.py:117-354`) builds one monolithic Markdown prompt per turn: static `system.md` + `shared_interaction.md` first (`173-178`), followed by mutable `## Runtime Context` (`quest_id`, `active_anchor`, `active_branch`, `active_idea_id`, `research_head_branch`, lines `225-245`), `## Turn Driver`, `## Recent Durable State`, `## Priority Memory`, `## Recent Conversation Window`, and `## Current User Message`. While placing static prompts before mutable state avoids gratuitous top-prefix busting, every runner spawns a fresh stateless CLI process (`--no-session-persistence` / `--pure` / `exec`) rather than maintaining a persistent/forkable multi-turn prefix tree.

### Probe 4 — Agent Protocol & Subagent Lifecycle (`#1, #3`)
- **Codex / Claude / Kimi / OpenCode Adapters (Phase 1 Question):**
  - All 4 adapters register via `runners/registry.py:21-35` and share `SimpleCliRunner` (`runners/simple_cli.py:20-538`, except `CodexRunner` which duplicates much of the loop with richer telemetry in `runners/codex.py:917-1659`).
  - Each adapter materializes an **isolated per-workspace/per-run config home** so host credentials are inherited safely while injecting DeepScientist's 3 stdio MCP servers (`memory`, `artifact`, `bash_exec`, `runners/base.py:12`) and quest-local skills:
    - **Codex** (`runners/codex.py:1415-1620`): `codex --search exec --json --cd <ws> --sandbox <mode> -`, writes `.ds/codex-home/config.toml` with `# BEGIN DEEPSCIENTIST BUILTINS` MCP blocks, adds chat-wire single-tool serialization guard (`1460-1498`), Windows GBK sanitization (`192-212`), token-usage parsing (`143-174`), and `compact_runner_tool_event` sidecar compaction (`1145-1155`).
    - **Claude Code** (`runners/claude.py:113-215`): `claude -p --input-format text --output-format stream-json --no-session-persistence --permission-mode bypassPermissions --mcp-config <ws>/.ds/claude-home/mcp.json --allowedTools mcp__memory,mcp__artifact,mcp__bash_exec --disallowedTools Bash,WebFetch,WebSearch,Task`. Copies `.credentials.json`/`settings.json` into isolated `CLAUDE_CONFIG_DIR`. **Side effect:** `--allowedTools` blocks all user-configured third-party MCP servers.
    - **Kimi** (`runners/kimi.py:119-209`): `kimi --print --input-format text --output-format stream-json --work-dir <ws> --mcp-config-file ... --yolo`, isolates `HOME`/`USERPROFILE` under `<home>/runtime/runners/kimi/<q>/<r>`, injects `[mcp.client] tool_call_timeout_ms` into `config.toml`.
    - **OpenCode** (`runners/opencode.py:72-206`): `opencode run --format json --pure --dir <ws> <prompt>`, isolates `HOME`/`XDG_CONFIG_HOME` in `.ds/opencode-home`, merges user `opencode.json` + local MCP blocks, and implements an `E2BIG` (`argument_list_too_long`) fallback prompt pointing to `.ds/runs/<run_id>/prompt.md` (`173-206`).
  - Optional ACP bridge (`acp/bridge.py:120-172`) converts internal events to `agent-client-protocol` `session_notification` payloads, though default transport is `rest-poll` (`config/models.py:115`).
- **Subagents & Lifecycle:** No subagent hierarchy (`team/service.py:8-24` is a 24-line stub; `DS_TEAM_MODE="single"` everywhere; `self._active_processes` holds 1 process per `quest_id` at `simple_cli.py:41,154`). Worktrees are created under `.ds/worktrees/` (`gitops/service.py:54-92`, `artifact/service.py:10261-10330`) with no worktree collision visibility, no unmerged-commit checks, and no `git worktree remove` cleanup.
- **Streaming Storage Efficiency (Strength):** Although runners initially write raw lines to both `stdout.jsonl` and `history/events.jsonl` plus translated events to `.ds/events.jsonl` (`simple_cli.py:183-230`, `codex.py:1033-1121`), DeepScientist actively prevents multi-GB bloat via `evidence_packets.py:236-350` (offloading >8 KB tool results to sidecar JSONs with SHA256 digest & read cache), `claude.py:78-94` / `codex.py:259-302` (2 MB event ceiling + leaf truncation), `bash_exec/service.py:211-250` (compacting >1 MB completed logs), and `runtime_storage.py:140-303` (`slim_quest_jsonl()` replacing oversized lines with placeholders backed by gzipped `.ds/slim_backups/`).

### Probe 5 — Workbench UI/UX & Media (`#5, A1`)
- **Windowing / Splits:** `WorkspaceLayout.tsx:3520, 4258-4281` provides a 3-column shell (resizable Explorer sidebar + single center tab bar via `stores/tabs.ts:23-151` + dockable left/right Copilot overlay). Despite `react-resizable-panels` in `src/ui/package.json:111` and an unused `stores/floating-panels.ts`, the main stage supports **neither split editor panes nor multi-window/pop-out tabs** (`window.open` at `WorkspaceLayout.tsx:721` only opens GitHub).
- **File Tracing & Clipboard:** Clicking studio/chat file links reveals, expands, selects, highlights, and opens the file (`open-workspace-file-reference.ts:24-121`); Explorer & Tab menus provide `Copy Path` (`FileTreeContextMenu.tsx:317-329`, `TabContextMenu.tsx:191-198`), backed by an HTTP-safe Radix-dialog-aware clipboard helper (`src/ui/src/lib/clipboard.ts:6-39`). No "Open in VS Code / Finder" OS bridge.
- **Scientific Media:** Strong Monaco code editor, full 2,673-line Overleaf-style `LatexPlugin.tsx` + TinyTeX (`latex_runtime.py`), annotated `pdfjs-dist` (`PdfViewerPlugin.tsx` + `annotations.py`), KaTeX Markdown, Novel/Tiptap notebook, and `react-diff-view`. **Zero** viewers for HDF5/NPZ/Zarr/Parquet/CSV scientific arrays or Lean 4 (`0` matches in `src/ui/src/`).

### Probe 6 — Remote Control & HPC Sync (`#2, #8i, A2`)
- **C → A Persistence (Strong):** `ds daemon --host --port --auth --auth-token` (`cli.py:128-132`) runs a headless `ThreadingHTTPServer` + `websockets` PTY server (`daemon/app.py:303, 1520`) with SSE streams (`7770-8423`), cookie/bearer token auth (`323-498`), session restore (`config/models.py:36`), 1.5 MB terminal replay across browser reconnects (`bash_exec/runtime.py:34,290`), and 8 remote chat-bot connectors (`channels/*`).
- **A → B HPC (Absent):** Zero native SSH/Slurm/PBS execution engine, MFA-safe backoff, cached `squeue` polling, or selective remote artifact pull-back. `src/skills/science/references/hpc-via-bash-exec.md:3-4` explicitly confirms HPC is manual shell commands inside `bash_exec`.

### Probe 7 — File Hygiene, Hooks & Destructive Ops (`#7, A6`)
- **Hygiene:** Quest-as-Repo directories (`quest/layout.py:17-52`), Git auto-checkpoints (`gitops/service.py:95-113`), `.gitignore` excluding `.ds/worktrees/` and `tmp/` (`quest/layout.py:135-147`), and log/JSONL compaction (`runtime_storage.py`, `bash_exec/service.py`).
- **Destructive-Op & Security Gaps:**
  - `delete_workspace_entries()` (`quest/service.py:5829-5858`) and `delete_quest()` (`daemon/app.py:5387-5459`) call raw `shutil.rmtree` / `unlink` with **no soft-trash**, **no reference-awareness**, and **no gitignored-binary checks** (though `delete_quest` cleanly stops active runners and `bash_exec` sessions first at `5396-5425`).
  - **Default exposure:** `config/models.py:40-43` defaults to `ui.host: "0.0.0.0"` with `ui.auth_enabled: False` while runners default to `danger-full-access` / `bypassPermissions` / `yolo: True` (`config/models.py:135-183`), and there are zero deterministic `PreToolUse` safety hooks.
  - **Process teardown caveat:** `process_control.py:61-168` and `SimpleCliRunner.interrupt()` (`simple_cli.py:364,386`) / `CodexRunner.interrupt()` (`codex.py:1340,1362`) properly use `os.killpg`, but `SimpleCliRunner.run()`'s `finally:` block (`simple_cli.py:333-341`) falls back to single-PID `process.terminate()/kill()`, risking orphan descendants on abnormal exceptions.

### Probe 8 — License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **License:** Clean `Apache-2.0` (`LICENSE:1-186`) + permissive MIT/Apache-2.0 dependencies (`src/ui/package.json`, `vendor/novel-headless/package.json:5`, `src/skills/*/UPSTREAM_LICENSE.txt`). Zero watermark traps.
- **Dead Config Trap:** `config/models.py:361-372` and `config/service.py:371-376, 577-605, 3100-3130` expose and validate `plugins.yaml` and `mcp_servers.yaml`, yet zero runtime code in `src/deepscientist/runners/` or `daemon/` loads either file.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Forking (`XL` — Not Recommended):** Turning DeepScientist into a physics auto-research harness would require deep invasive edits across its largest God files: `src/deepscientist/artifact/service.py` (16,105 L, replacing scalar-baseline coupling and adding staleness/verifiers), `src/deepscientist/artifact/metrics.py` (adding tolerance/regime checks), `src/deepscientist/quest/service.py` (8,327 L, adding tree chat + safe trash + subagent state), `src/deepscientist/daemon/app.py` (8,890 L, wiring `mcp_servers.yaml`, auth-by-default, multi-agent scheduling, HPC B backend), `src/deepscientist/runners/claude.py` (lifting `--allowedTools` MCP lockout), `src/ui/src/lib/api/lab.ts` (5,385 L, projecting `parent_node_ids`/`related_node_ids` edges), `src/ui/src/lib/plugins/lab/components/LabQuestGraphCanvas.tsx` (6,610 L), and `src/ui/src/components/workspace/WorkspaceLayout.tsx` (157 KB, adding split panes and pop-out windows). **Upstream rebase risk: Very High** — active development touches these exact monoliths continuously.
- **If Extending / Composing Without Forking:** Only two clean extension seams exist today: (1) adding domain `SKILL.md` bundles + quest-local skills (`.codex/skills`, `.opencode/skills`, `.kimi/skills`, `.claude/agents`) and driving `artifact.science(...)` + `bash_exec(...)`, and (2) talking to the headless daemon over its local HTTP/SSE API. Everything else — adding third-party MCP servers (blocked on Claude, unwired in `mcp_servers.yaml`), custom UI scientific viewers (HDF5/NPZ/Lean), logical graph edges, side-chat trees, subagent pools, or deterministic tool hooks — is **blocked without patching core**.
- **Best Modules / Patterns to Steal (`M` effort to extract — Recommended):**
  1. **Isolated Multi-CLI Runner Adapter Layer:** `src/deepscientist/runners/{registry.py,simple_cli.py,codex.py,claude.py,kimi.py,opencode.py}` — battle-tested per-workspace config-home isolation, unified stdio MCP injection, `E2BIG` argv fallback (`opencode.py:173-206`), chat-wire guard (`codex.py:1460-1498`), and normalized JSONL event translation (fixing Claude's `--allowedTools` and `simple_cli.py:333-341` PGID cleanup on lift).
  2. **PTY `TerminalRuntime` & POSIX PGID Control:** `src/deepscientist/bash_exec/runtime.py` + `src/deepscientist/process_control.py` — PTY/pipe abstraction with 1.5 MB WebSocket replay buffer, `__DS_PROGRESS__` markers, `/proc/<pid>/stat` zombie detection, and `os.killpg` teardown.
  3. **3-Tier Context & Streaming Log Compaction:** `src/deepscientist/evidence_packets.py` + `src/deepscientist/runtime_storage.py` + `src/deepscientist/bash_exec/service.py:211-250` — automatic SHA256 sidecars, atomic gzipped JSONL slimming, and head/tail log compaction.
  4. **Quest-as-Repo + Decoupled Canvas Layout Pattern:** `src/deepscientist/quest/layout.py` + `.ds/lab_canvas_state.json` (`quest/service.py:539-650`) — plain-text Git-diffable workspace separation with zero opaque DB and cleanly split spatial coordinates.
  5. **Typed Science Evidence & Claim-Provenance Schema:** `src/deepscientist/artifact/schemas.py:18-145` + `src/skills/science/SKILL.md` — `computed`/`parsed`/`digitized`/`hypothesis` claim validation requiring durable evidence paths or linked validation nodes (upgraded in our harness with true visual edges + transitive staleness).
  6. **Embedded LaTeX/TinyTeX, PDF Annotations & Safe Clipboard Utilities:** `src/deepscientist/latex_runtime.py`, `src/deepscientist/annotations.py`, `src/ui/src/lib/plugins/latex/LatexPlugin.tsx`, and `src/ui/src/lib/clipboard.ts`.
