# Repo Audit: `rekursiv-ai/trackinizer`

- **URL:** https://github.com/rekursiv-ai/trackinizer
- **Audited Commit:** `34e8d16` (`2026-12-18`)
- **Verified License:** `Apache-2.0` (verified in `LICENSE:1-201` and `pyproject.toml:20`; all 11 direct and transitive frontend runtime dependencies in `trackinizer/web/package-lock.json` are `MIT` — zero proprietary/watermark traps)
- **Track:** `Tier-1` — `Track A: Dedicated Research Harnesses, OpenResearch Forks & Physics/Lean Workbenches`
- **Primary Stack:** Python 3.12+ (FastAPI, Starlette, asyncpg, `py-pglite` / PostgreSQL + `pgvector`, Pydantic v2, `configgle`, `lark`, `zstandard`) + React 19 / TypeScript / Vite (`force-graph`, `radix-ui`, `@tanstack/react-query`, `react-markdown`, `lowlight`)
- **Strategic Verdict:** `COMPOSE COMPONENT — USE DIRECTLY`
- **Customization Effort:** `M` (to compose unmodified via Python `Addon` + thin MCP wrapper over `Client` + HTML Artifacts; `XL` if attempting to fork `/trax/` into a full IDE physics workbench)

---

## 1. Executive Verdict

`rekursiv-ai/trackinizer` has evolved far beyond a minimalist 3-table PGlite prototype into a **1,424-file, production-hardened epistemological research database, multi-CLI session archive/relay, backend addon platform, and live React 19 web graph/console app (`/trax/`)**. Its epistemological graph (`inquiries`, `edges`, `change_log` + 17 supporting tables) is **reference-grade**: 10 typed Inquiry kinds (`Issue`, `Experiment`, `Belief`, `Paper`, `CodeChange`, `AgentSession`, etc.), 7 DB-checked directed edge kinds with signed `valence` in `[-1, 1]`, M:N `supersedes` knowledge surgery, bottom-up log-odds derived confidence, PageRank authority sweeps, spatial-grid anti-hairball force clustering (`clusterForce` scaling cleanly to 5,000+ nodes), and a zstd hot/cold session-body split that solves multi-GB PostgreSQL TOAST bloat. However, source inspection reveals an **important open-core boundary**: while DB tables and wire schemas exist for `science_chats` (turn-level chat forking), `visual_canvases` ("v2" multi-pane workbench), `gpu_jobs`/`host_jobs` (Slurm/GPU dispatch), and the remote host daemon, their server route handlers, host daemon binary, and v2 canvas UI live in rekursiv.ai's private monorepo (`server/private/*`) and are **not shipped** in this OSS repo. For theoretical/computational physics, `/trax/` also lacks code/LaTeX/Lean editors, KaTeX math rendering, scientific binary viewers (HDF5/NPZ/Parquet), cross-run observable/regime plots, and local workspace file/worktree hygiene. **Recommendation:** **Compose `trackinizer[server]` unmodified** as our epistemological graph, experiment/metric store, and cross-CLI session archive (extending via its clean `AddonManifest` plugin system and a thin MCP wrapper over `trackinizer.client.Client`), rather than forking `/trax/` into a full workbench — and borrow its standout edge-policy, confidence, zstd offload, and multi-CLI IR patterns if adopting a different core.

---

## 2. Verified Architecture & Code Map

```text
trackinizer/                        (1,424 files total; 696 .py, 448 .ts/.tsx, 75 .sql)
├── types/                          # Closed-island domain contract (imports nothing internal)
│   ├── inquiries.py                # Inquiry hierarchy (10 kinds) + ColumnSpec metadata (L165-1150)
│   ├── edges.py                    # Edge dataclass, EDGE_POLICIES, provenance rules (L26-618)
│   ├── belief_confidence.py        # Derived log-odds logistic confidence fold (L1-57)
│   ├── authority.py                # PageRank graph scoring over citation/issue relations
│   ├── experiment_metrics.py       # ExperimentMetric (experiment_id, key, step, value) (L41-95)
│   ├── change_log.py               # Append-only audit Change + Snapshot contracts
│   └── session_records.py          # SessionRecordRow IR contract
├── wire/                           # Transport contract shared by server & standalone client
│   ├── routes.py, bodies.py        # Derived HTTP route table & Pydantic request/response models
│   ├── wire_metrics*.py            # Metric logging, masked query, cross-experiment rank contracts
│   ├── wire_science_chat.py        # Turn-level chat fork wire contract (handlers private) (L1-309)
│   ├── wire_job.py, wire_host_job.py # Direct GPU/Slurm & host-job wire contracts (handlers private)
│   └── wire_daemon.py, wire_hosts.py, wire_terminals.py, wire_tools.py, wire_session_relay.py
├── server/                         # FastAPI + Starlette + asyncpg / py-pglite backend
│   ├── assets/schema.sql           # Baseline schema (1,379 lines) + migrations schema.019..086.sql
│   ├── api/app.py                  # FastAPI lifespan, sweeps, middleware, addon mounting (L146-250)
│   ├── api/{submit,edit,edge,query,metrics_routes,code_routes,reports_routes,locks,export_routes}.py
│   ├── api/{sessions_routes,session_ir_routes,session_relay_routes,daemon_routes,hosts_routes,host_runs_routes,terminal_routes,tool_routes}.py
│   ├── store/core.py               # Composed Store mixins (submit/read/edit/edge/cascade/metrics/export/authority/session*)
│   ├── store/cascade.py            # emit_change, cost floor guard, BFS _cascade_dependency_changed, purge (L117-847)
│   ├── store/session_bodies.py     # Hot/cold zstd sidecar offload & byte-exact splice (L1-274)
│   ├── store/code_store.py         # Per-owner zstd content-addressed code snapshots & diffs (L1-200)
│   ├── session_relay.py, terminals.py, tool_relay.py, session_reaper.py
│   └── access_policy.py, agent_policy.py, visuals/catalog.py, visuals/reports.py
├── addons/                         # First-class configgle backend plugin framework
│   ├── addon.py, deployment.py     # AddonManifest (services, routers, migrations, policies) (L129-209)
│   └── embedding/addon.py          # Reference in-tree addon (local Qwen3-0.6B + pgvector sweep) (L36-167)
├── client/                         # Zero-server-dep httpx SDK + WebSocket tool/session bridges
│   ├── client.py, tool_bridge.py, session_socket.py, session_upload.py, artifacts/
├── trax/                           # Lark-grammar CLI + local Unix-socket warm CLI daemon (traxd)
│   ├── daemon/server.py            # Local socketserver caching Python imports (30-min idle exit) (L39-250)
│   └── doctor.py, install.py, docs/skills/trax/SKILL.md  # Skill installer (claude/codex/cursor)
├── sagent/                         # Multi-CLI lossless session IR & provider model tables
│   ├── scripts/convert_session/convert.py  # Byte-exact converter: claude/codex/gemini/sagent/json (L1-250)
│   └── providers/table.py          # YAML model capability/cost catalog (L1-90)
├── runs/                           # CLI session discovery adapters + secret redactor
│   ├── adapters/{claude,codex,gemini}.py   # File layout, resume, Claude nested subagents
│   └── redact.py                   # Multi-form/JSON/PEM/base64 secret redactor (L1-160)
├── lib/postgres/substrate.py       # DatabaseEngine protocol: PGliteEngine (WASM) vs PostgresEngine (L1-160)
└── web/src/                        # React 19 SPA shipped prebuilt at /trax/
    ├── app/Shell.tsx               # Hash-routed single-view shell + command palette + hotkeys (L40-191)
    ├── graph/{index.tsx,renderer.ts,clusters.ts,roots.ts,replay.ts}  # force-graph + root-island clustering
    ├── console/index.tsx           # Live multi-agent console feed, facets, @actor messaging (L72-250)
    ├── detail/{index.tsx,Artifact.tsx,metrics/index.tsx,transcript/SplitDiff.tsx}
    ├── markdown/{Markdown.tsx,remarkPaths.ts,remarkRefs.ts,JsonView.tsx}
    ├── editors/{TextEditor.tsx,drafts.ts}, ui/{Peek.tsx,toast.tsx}, bulk/Purge.tsx
```

**Core Boundary Citations:**
- **Database Substrate:** `trackinizer/lib/postgres/substrate.py:1-160` (`DatabaseEngine` protocol switching cleanly between embedded `PGliteEngine` via `py-pglite` and pooled `PostgresEngine` via `asyncpg` + `LISTEN/NOTIFY`).
- **Schema & Migrations:** `trackinizer/server/assets/schema.sql:34-1379` (baseline generated with `ColumnSpec` placeholders via `server/schema_gen.py`, plus `schema.019.sql`–`schema.086.sql`).
- **Agent Protocol & Relay:** `trackinizer/sagent/scripts/convert_session/convert.py:121-250`, `trackinizer/runs/adapters/claude.py:51-247`, `trackinizer/server/session_relay.py:1-250`, `trackinizer/server/tool_relay.py:1-250`.
- **UI & Windowing:** `trackinizer/web/src/app/Shell.tsx:40-191`, `trackinizer/web/src/ui/Peek.tsx:10-86`, `trackinizer/web/src/graph/index.tsx:68-250`.
- **Remote Host / Terminal Layer:** `trackinizer/server/api/daemon_routes.py`, `trackinizer/server/api/hosts_routes.py`, `trackinizer/server/api/host_runs_routes.py:66-140`, `trackinizer/server/terminals.py:1-250`, `trackinizer/wire/wire_job.py:79-149`, `trackinizer/wire/wire_host_job.py:92-160`.
- **Plugin / Addon Hooks:** `trackinizer/addons/addon.py:68-291`, `trackinizer/addons/deployment.py:47-186`, `trackinizer/server/api/addons_routes.py:20-66`, `trackinizer/server/agent_policy.py:44-141`.

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **4** | Open Postgres/PGlite state; byte-exact bidirectional session IR across `claude`, `codex`, `gemini`, `sagent` (`sagent/scripts/convert_session/convert.py:124`, `runs/adapters/{claude,codex,gemini}.py`); unified `trax doctor --fix --target claude\|codex\|cursor` skill installer (`trax/install.py:96-115`). Lacks built-in MCP/ACP server and OSS agent-runner binary (host daemon is external/private). |
| **#2 Physics Sim Tracker** | **3** | `Experiment` decouples runs from Git branches via `codechanges: tuple[UUID, ...]`, arbitrary JSONB `config`, content-addressed `code_snapshots`, and idempotent step-series `experiment_metrics` (`types/inquiries.py:775-834`, `types/experiment_metrics.py:41-95`, `server/store/code_store.py:1-200`, `server/store/metrics.py:73-160`). Never hard-wires single-scalar ML win/loss grading. Limited by `'scalar'`-only metric CHECK (`schema.sql:785`), single-run SVG sparklines (`web/src/detail/metrics/index.tsx:87-127`), and private-only GPU/Slurm broker routes. |
| **#3 Subagents Tracker** | **3** | Live multi-agent Console with saved views, facet filtering, minimap, and `@actor`/`@*` messaging (`web/src/console/index.tsx:72-250`); Claude nested subagent parser (`runs/adapters/claude.py:124-174`); recursive spawn CTE `spawned_below` separating spawns from chat forks (`server/store/session.py:118-161`); DB-backed 15-min reaper + auto-revive (`server/session_reaper.py:60-109`); atomic `claim_next_issue` (`server/store/edit.py:458-520`). No local Git worktree collision detection, unmerged-commit checks, or OS PGID teardown in OSS. |
| **#4 Side-Chat Tree** | **2** | Wire contract (`wire/wire_science_chat.py:13-25,185-215`) and store helper `copy_session_parts` (`server/store/session_ir.py:906-990`) model cache-preserving turn-level forks (`chat-fork` + `fork-at:<part>:<idx>`). However, `/api/chats` routes live in private `server/private/science_chats.py` (omitted from `server/api/`), `/trax/` draws no chat (`web/src/api/chats.ts:1-2`), and no prompt builder or distill/merge-back exists in OSS. |
| **#5 Explorer & Multi-Media** | **2** | Clean Markdown/GFM + JSON tree + `lowlight` syntax highlighting (`web/src/markdown/Markdown.tsx:40-160`), split diff viewer (`web/src/detail/transcript/SplitDiff.tsx:18-160`), and CSP-sandboxed HTML/structured Artifact viewer (`web/src/detail/Artifact.tsx:43-200`, `server/api/reports_routes.py:111-160`). Missing workspace file explorer, Monaco/CodeMirror editor, KaTeX/MathJax LaTeX rendering, Lean/PDF views, and HDF5/Zarr/NPZ/Parquet previews. |
| **#6 Logical Knowledge Graph** | **5** | Reference-grade epistemological DAG: 10 typed Inquiry kinds + 7 DB-checked directed edges (`narrows`, `requires`, `produced_by`, `proves`, `favors`, `supersedes`, `cites_paper`) with signed `valence` (`types/edges.py:384-480`, `schema.sql:258-304`); M:N supersession; bottom-up log-odds derived confidence (`server/store/read.py:592-712`, `types/belief_confidence.py:46-57`); PageRank authority sweeps (`server/store/authority.py:53-160`); BFS `dependency_changed` cascade (`server/store/cascade.py:511-560`); and spatial-grid `clusterForce` root-island anti-hairball renderer scaling to 5,000+ nodes (`web/src/graph/clusters.ts:10-158`). |
| **#7 File Org & Safe GC** | **2** | Strong DB-row hygiene: `invalid`/`abandoned` + `supersedes` preferred over delete, `purge` refuses owned/locked/AccessGroup rows and retains FK-free `purged` audit tombstones (`server/store/cascade.py:657-784`, `server/api/locks.py:54-113`), plus receipt-verified skill installer (`trax/install.py:1-140`). Zero local workspace file organization, gitignored-binary checks, filesystem trash, or `PreToolUse` cleanup hooks (`trax/docs/skills/trax/SKILL.md:28`). |
| **#8 Physics-Specific (#8a–#8i)** | **2** | First-class bibliographic `Paper` (`arXiv:`/`doi:` scheme validation, BibTeX types, Scholar IDs, cycle-tolerant `cites_paper`, `types/inquiries.py:861-1008`, `types/edges.py:463-478`), strong negative-result memory (`Belief.judgement="disproven"\|"undecidable"`, negative `valence`, `status="invalid"`), and structured `ArtifactOutcome` with `denominator`/`split`/`uncertainty` (`web/src/detail/Artifact.tsx:23-40`). Lacks isolated numerical verification, TeX/SymPy/Lean bridges, notation registry, Zotero sync, and OSS Slurm execution. |
| **A1 Frontend UI/UX & Workbench Polish** | **3** | Crisp React 19 + Radix SPA with command palette (`$mod+k`), full keyboard nav (`g g`, `g c`, `[`, `]`, `j`/`k`, `Shell.tsx:58-113`, `outline/index.tsx:63-93`), hidden-mounted collapsible `Peek` (`ui/Peek.tsx:10-86`), server+localStorage draft persistence (`editors/drafts.ts:22-82`), explicit clipboard error toasts (`ui/toast.tsx:97-112`), and click-to-copy path chips (`markdown/remarkPaths.ts:15-39`). Single-route browser layout: no dockable split panes (private `v2`), no multi-window pop-out, no IDE reveal-in-tree/jump-to-line. |
| **A2 Remote Control (`C → A → B`)** | **3** | Persistent headless server on A (`server/config.py`, `PGliteEngine`/`PostgresEngine`) serving thin `/trax/` SPA + lightweight `trax` CLI on C across disconnects, plus complete server-side reverse-WS host relay for B (`daemon_routes.py`, `terminal_routes.py`, `tool_routes.py`, `session_relay_routes.py`, ring-buffered terminal reconnect in `server/terminals.py:10-21,156`). Drops from 5 because the host daemon binary, GPU/Slurm job routes (`wire_job.py`), and browser OAuth sign-in (`README.md:50-51`) are private-only; relays are in-memory across server restarts. |
| **A3 Forkability & Rebase Cost** | **4** | Strict acyclic 4-layer architecture (`types` → `wire` → `client`\|`server/api` → `trax`\|`server`) enforced by `import_purity_test` & `light_install_test` (`pyproject.toml:171-173`); `ColumnSpec` codegen + drift tests (`routes_drift_test.py`); clean `Store` mixins (`server/store/*.py`). Moderate rebase risk from high-velocity monorepo exports (86 migrations; `pyproject.toml:1` `# NEVER EDIT THIS FILE!`). |
| **A4 Plugin / Extension Surface** | **4** | First-class backend `AddonManifest` (`addons/addon.py:129-209`, `addons/deployment.py:47-186`): server/standalone supervised services, `/api/addons/<name>` HTTP routers, addon SQL migrations, pluggable `access_policy`, `agent_policy`, and `vector_search` (proven by `addons/embedding/addon.py:36-167`), plus 64 KiB CAS `Inquiry.app` JSONB bag (`types/inquiries.py:305-322`) and `--app-dir` hot-swappable frontend (`README.md:53-57`). Addon routers forbid WebSockets (`addon.py:281-284`) and `/trax/` has no runtime UI panel plugin API. |
| **A5 License & Packaging** | **5** | Clean `Apache-2.0` (`LICENSE:1-201`), 100% `MIT` runtime JS deps (`web/package-lock.json`), active commits (`2026-12-18`), crisp `trackinizer` / `[server]` / `[embedding]` wheel extras (`pyproject.toml:35-217`), single-command `uvx 'trackinizer[server]@latest'` local start, zero cloud lock-in (note: rebuilding `web/` requires Node >=24, `web/package.json:7`, and private monorepo addons are omitted). |
| **A6 Safety & Data-Loss Invariants** | **4** | Explicitly solves multi-GB session DB bloat via zstd hot/cold offload (`server/store/session_bodies.py:1-69`) and `STORAGE EXTERNAL` ciphertext (`schema.sql:982-999`), byte-exact `JSON` preservation (`schema.sql:827-835`), multi-form secret redaction (`runs/redact.py:1-160`), atomic non-negative cost floors (`server/store/cascade.py:163-208`), `Idempotency-Key` savepoints (`cascade.py:398-468`), fail-closed per-owner `code_store.py:4-16`, CSP-sandboxed HTML Artifacts (`reports_routes.py:152-160`), bounded relay memory (`session_relay.py:235-243`), and `AgentPolicy.stored` mid-run halt (`agent_policy.py:116-141`). Does not govern local worktree/gitignored-binary deletion or SSH MFA backoff. |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model & Graph Schema (`#2, #6`)
- **3 Core Tables + 17 Support Tables:** `inquiries`, `edges`, and `change_log` carry the entire epistemological core (`server/assets/schema.sql:34-500`), supplemented by normalized side tables (`experiment_metrics`, `session_records`, `session_manifests`, `session_bodies`, `session_ciphertext`, `session_slash_commands`, `session_liveness`, `code_blobs`, `code_snapshots`, `visual_canvases`, `visual_reports`, `visual_report_revisions`, `hosts`, `host_enrollments`, `host_credentials`, `host_jobs`, `gpu_*`, `variables`, `users`, `api_keys`, `allowlist`, `science_chat_*`).
- **Decoupled from Git Ancestry with Strong Epistemic Invariants:** All 7 edge kinds (`narrows`, `requires`, `produced_by`, `proves`, `favors`, `supersedes`, `cites_paper`) are stored uniformly child → parent (`from_id` younger/dependent, `to_id` older/parent) in `edges`, validated by denormalized `(edge_kind, from_kind, to_kind)` CHECK constraints (`schema.sql:258-304`) and per-kind DAG acyclicity checks (`types/edges.py:370-381`, deliberately exempting `cites_paper` for mutual bibliographic citations). First structural edge between two vertices auto-infers `produced_by` (`server/store/edge.py:187-221`), while citation edges (`proves`, `favors`, `cites_paper`) are explicitly provenance-neutral (`types/edges.py:544-546`).
- **Transitive Staleness, Derived Confidence & Subtle Subscription Caveat:** `Store._cascade_dependency_changed` (`server/store/cascade.py:511-560`) walks `EDGE_POLICIES[kind].cascade_dependent` (`to` for `narrows`/`proves`/`favors`; `from` for `requires`/`produced_by`/`supersedes`) via iterative BFS, emitting `dependency_changed` rows chained via `caused_by`. **Subtle gap:** alerts are emitted **only when `peer_subscribed` is true** (`cascade.py:541-555`); unsubscribed Beliefs do not receive a persistent stale flag. However, `Store.derived_confidence` (`server/store/read.py:592-712`) dynamically recomputes bottom-up log-odds confidence `sigmoid(sum(citation_confidence * valence))` (`types/belief_confidence.py:46-57`) over non-superseded active `proves` edges, so retracted/superseded evidence immediately shifts derived confidence on read without overwriting human `judgement`.
- **Layout Separation & Export:** Spatial layout is completely separated from content (`force-graph` dynamic layout + separate `visual_canvases` table at `schema.sql:1108-1122`). Runtime storage is PostgreSQL / WASM PGlite (not Git-native Markdown), but `Store.export_graph` (`server/store/export.py:86-250`) provides `REPEATABLE READ` deterministic primary-key-ordered JSONL exports (`trax export`) supporting subgraph filter slices.

### Probe 2 — Run Cards & Metric Coupling (`#2, #8a`)
- **No Single-Scalar ML Grading Trap:** `Experiment` (`types/inquiries.py:775-834`) intentionally omits any hardcoded win/loss or single-scalar comparison against a Git parent. It carries `codechanges: tuple[UUID, ...]` (supporting multi-commit comparisons), opaque JSONB `config`, free-text `outcome`, and citation edges (`proves`/`favors` with signed `valence`) to `Belief`s.
- **Metrics Engine vs. Physics Visualization Gap:** `experiment_metrics` (`schema.sql:752-789`, `server/store/metrics.py:73-160`) enforces finite IEEE floats (`value <> 'NaN'/'Infinity'`) and idempotent `(experiment_id, key, step)` dedup, and supports SQL masked queries & cross-experiment ranking (`server/api/metrics_routes.py:42-53`). However, `kind` is DB-CHECKed to `'scalar'` only (`schema.sql:785`), and the `/trax/` metrics UI (`web/src/detail/metrics/index.tsx:22-127`, `series.ts:55-84`) draws only single-experiment 220×44 SVG sparklines with manual refresh and a hard `METRICS_PAGE_LIMIT` truncation note — no cross-experiment overlays, convergence error bars, tolerance gates, or 2D phase-diagram plots unless published externally as custom HTML Artifacts (`web/src/detail/Artifact.tsx:43-56`).

### Probe 3 — Chat Tree & Prompt Builder (`#4`)
- **Turn-Level Fork Primitives Built, But Chat UI & Routes Are Private-Only:** `wire/wire_science_chat.py:13-25, 185-215` and `Store.copy_session_parts` (`server/store/session_ir.py:906-990`) implement an impressively clean fork model: forking at `(part, idx)` opens a new `AgentSession` linked via `produced_by` labeled `chat-fork` + `fork-at:<part>:<idx>`, copying prefix manifests, records, ciphertext, and zstd bodies verbatim (preserving exact `JSON` key order in `session_records.payload` and `session_manifests.metadata`, `schema.sql:827-835, 905-910`, which keeps provider transcript prefixes byte-exact and cache-friendly).
- **Missing in OSS:** Zero `/api/chats` endpoints exist in `trackinizer/server/api/` (comments at `server/api/session_access.py:24` and `schema.085.sql:4` confirm they reside in private `server/private/science_chats.py` and `chat_shares.py`); `web/src/api/chats.ts:1` explicitly notes `"this app draws no Chat"`; and there is no LLM prompt-assembly builder or explicit distill/merge-back operation.

### Probe 4 — Agent Protocol & Subagent Lifecycle (`#1, #3`)
- **Lossless Cross-CLI Session IR:** `sagent/scripts/convert_session/convert.py:121-250` normalizes and byte-exact round-trips `claude`, `codex`, `gemini`, and `sagent` transcripts (handling Claude compaction rewrites, Codex fork rollout chains, and Gemini whole-file JSON rewrites via `Tail(..., whole_file=True)` in `runs/adapters/gemini.py:118-130`). `runs/adapters/claude.py:124-174` parses nested Claude subagents (`<project>/<session>/subagents/agent-<id>.jsonl` + `.meta.json` `parentAgentId`), while `server/store/session.py:118-161` provides recursive `spawned_below` lineage queries cleanly distinct from chat forks.
- **Storage-Amplification Anti-Pattern Solved:** `server/store/session_bodies.py:1-69, 187-250` moves heavy tool outputs (`BashResult`, `ReadResult`, `WriteResult`, `EditResult`, `UncategorizedToolResult`) off `session_records` into zstd-compressed `session_bodies` (5–10× reduction vs. Postgres TOAST expansion), retaining a 2,000-char searchable head (`HEAD_TEXT_CHARS`) and fixed `{"$body":"offloaded"}` stub spliced back transparently on replay. Encrypted thinking blocks live in `session_ciphertext` with `STORAGE EXTERNAL` (`schema.sql:982-999`).
- **Lifecycle Gaps in OSS:** Server-side `session_reaper.py:60-109` closes silent sessions after 15 min (`STALE_AFTER`) and revives returning agents (`revive_if_reaped`), and `host_runs_routes.py:122-140` stops remote sessions by closing WebSockets and revoking process keys. However, Trackinizer OSS ships **no local agent spawner, no Git worktree lifecycle manager, no unmerged-commit protection, and no OS `PGID` process-group teardown** (it only displays uploaded `worktree-diff` parts in `web/src/detail/transcript/index.tsx:67-71, 151-154`).

### Probe 5 — Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **High-Craft Graph & Console SPA:** `/trax/` (`web/src/app/Shell.tsx:40-191`) is exceptionally fast and cleanly engineered (no bloated frameworks, warm-up Markdown pipeline in `Markdown.tsx:86-135`, progressive chunked rendering, strict accessibility tests). Its force-graph (`web/src/graph/index.tsx`, `renderer.ts`, `clusters.ts:10-158`) solves hairballs via custom `clusterForce` root-island discs + spatial-grid neighbor pruning (97% cluster purity at ~0.1 ms/tick on 1,038 nodes; 9 ms at 5,000), 1/2/3-hop focus lenses, live SSE replay, and collision-free labels. `ui/Peek.tsx:10-86` keeps drafts mounted when collapsed; `editors/drafts.ts:22-82` persists drafts to server preferences with localStorage fallback on auth expiry; `ui/toast.tsx:97-112` handles clipboard refusals cleanly; `markdown/remarkPaths.ts:15-39` turns absolute paths into click-to-copy chips.
- **Workbench & Physics Media Gaps:** Single active route (`Shell.tsx:150-188`) + optional right `Peek` panel only — **no dockable split-screen panes, no multi-window pop-out, no file explorer/reveal-in-IDE, no code editor, zero KaTeX/MathJax math rendering, zero Lean/PDF/HDF5/NPZ/Parquet viewers**. Agents can work around missing plot viewers by publishing self-contained interactive HTML Artifacts rendered in a CSP-sandboxed iframe (`server/api/reports_routes.py:111-160`, `web/src/detail/Artifact.tsx:105-161`).

### Probe 6 — Remote Control & HPC Execution (`#2, #8i, A2`)
- **Clean `C → A` Split + Server-Side Reverse-Relay Architecture for `B`:** Headless `trackinizer` server runs persistently on Machine A (either PGlite or real PostgreSQL, `lib/postgres/substrate.py:1-160`), serving `/trax/` and `trax` CLI on Laptop C across disconnects. For Machine B, OSS already implements the **server-side reverse-connection protocol**: host enrollment tokens (`server/api/daemon_routes.py`), long-polling work offers (`HOST_TERMINAL_WAIT_PATH`, `HOST_SESSIONS_WAIT_PATH`), outbound multiplexed tool WebSockets (`HOST_TOOLS_MUX_PATH`, `server/tool_relay.py:1-250`, `client/tool_bridge.py:79-189`), and ring-buffered PTY terminal relays with STUN direct-link support (`server/terminals.py:10-21, 156, 217-233`). Because hosts dial outbound to A, this design cleanly avoids inbound firewalls and repeated SSH MFA prompts.
- **Missing Pieces for End-to-End `C → A → B` HPC:** The **host daemon binary** itself and the **Slurm/GPU job broker** (`wire/wire_job.py:79-149` specifying SSH CA one-time certs + git bundle upload + `slurm_id` + selective manifest/download; `wire/wire_host_job.py:92-160`) are **NOT shipped in OSS** — only their DB tables (`schema.sql:1211-1379`) and wire contracts exist. Also, OSS ships no browser OAuth login (`README.md:50-51`), requiring SSH tunnel/Tailscale + `--no-auth` or a custom auth layer for remote browser use, and in-memory relays drop active terminals on server restart (`terminals.py:21`).

### Probe 7 — File Hygiene, Hooks & Safe Deletion (`#7, A6`)
- **Exemplary DB & Secret Safety:**
  - `runs/redact.py:68-160` (`Redactor`) scrubs raw, JSON-escaped, multiline, truncated-prefix, PEM, and `py/b64`-encoded secrets before transcripts leave a host.
  - `server/store/cascade.py:657-784` blocks purging owned rows (`owner IS NOT NULL`) or `AccessGroup` rows, audits every peer `edge_removed` + `purged` tombstone in `change_log`, and `server/api/locks.py:54-113` blocks editing/linking/purging locked rows or rows linked to locked rows.
  - Atomic cost floor guard (`cascade.py:163-208`) uses `FOR SHARE` + conditional `UPDATE` to prevent negative cost drift or purge/update races; `AgentPolicy.stored` (`server/agent_policy.py:116-141`) provides a deterministic post-batch hook that can halt runaway remote agents mid-session.
  - Documented minor edge-case bugs noted honestly in code: keyed retry of an already-landed `purge` returns 404 rather than replaying (`cascade.py:653-656`), and lock ordering between `access_policy.on_purge` and account/audience moves can deadlock (`cascade.py:721-723`).
- **Zero Filesystem Workspace Hygiene:** Trackinizer never inspects or cleans workspace directories, checks for gitignored scientific binaries (`.h5`/`.npz`/checkpoints) before deletion, or intercepts agent shell/file tool calls (`PreToolUse`).

### Probe 8 — License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **Licenses:** `LICENSE` is clean `Apache-2.0`; `trackinizer/web/package-lock.json` verified 100% `MIT` across all runtime dependencies (`react`, `radix-ui`, `force-graph`, `lowlight`, `react-markdown`, `remark-gfm`, `@tanstack/react-query`, `openapi-fetch`, `tinykeys`).
- **Extension Seams:** `AddonManifest` (`addons/addon.py:129-209`, `addons/deployment.py:47-186`) is a genuinely first-class backend plugin kernel (demonstrated end-to-end by `addons/embedding/addon.py:36-167`), complemented by `Inquiry.app` (64 KiB CAS JSONB per row, `types/inquiries.py:305-322`), `Experiment.config` (JSONB), `POST /api/artifacts/content` (sandboxed HTML/structured reports), and `--app-dir DIR` hot-swappable frontend serving (`README.md:53-57`).

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

### If Extending / Composing Without Forking Core (**Recommended Path — Effort: `M`**)
Run `trackinizer[server]` unmodified (PostgreSQL on Machine A, or PGlite locally) as our epistemological memory, metric archive, and session console, and extend exclusively through supported public seams:
1. **Physics Backend Addon (`trackinizer.addons.addon.Addon`):** Subclass `Deployment.Config` (`addons/deployment.py:55-58`) to mount:
   - Custom Postgres schema migrations (`AddonManifest.migrations`) for physics-specific tables (convergence checks, notation/convention registry, Slurm job handles, Zotero keys).
   - HTTP routers under `/api/addons/physics/*` (`AddonManifest.routers`) and supervised background `ServerService`s (e.g., Slurm status poller, stale-belief sweep flagging unsubscribed dependents, Zotero/arXiv metadata importer).
   - Custom `AgentPolicy` (`server/agent_policy.py:79-141`) to enforce spend/token guardrails and halt misbehaving agents on ingested records.
2. **Thin MCP Server over `trackinizer.client.Client`:** Wrap `trackinizer/client/client.py` (~200–300 LoC) as a lightweight MCP server so Claude Code, Codex, Gemini CLI, OpenCode, and our workbench share one structured tool surface without shelling out to `trax` (and use `Inquiry.app["physics"]` with compare-and-set for domain metadata).
3. **Interactive Physics Plots via HTML Artifacts + Custom Frontend:** Publish convergence sweeps, 2D heatmaps, and regime tables as versioned HTML Artifacts via `POST /api/artifacts/content` (`server/api/reports_routes.py:33-77`) — rendered immediately inside `/trax/`'s CSP-sandboxed iframe — or embed `/trax/` graph views alongside our primary IDE/workbench pane (and optionally replace `/trax/` via `--app-dir`).
4. **What Remains Blocked Without Separate Components:** Full multi-pane IDE workbench UI, code/LaTeX/Lean authoring, KaTeX math in inquiry prose, HDF5/NPZ binary preview, recursive side-chat tree UI, local worktree/file GC, and the host/Slurm daemon binary must be provided by our workbench host + dedicated components (e.g., VS Code/IDE companion, Slurm MCP/daemon, `h5web`).

### If Forking Core (**Not Recommended for Full Workbench — Effort: `L` for schema/UI tweaks, `XL` for full IDE workbench**)
- **Exact files to touch for physics schema & `/trax/` UI extensions:**
  - Add physics node/edge kinds (e.g., `Derivation`, `SimulationSweep`, `refutes`/`depends_on_assumption`): `trackinizer/types/inquiries.py`, `trackinizer/types/edges.py`, `trackinizer/server/assets/schema.sql` + new `schema.087.sql`, `trackinizer/trax/docs/grammar.lark`.
  - Add KaTeX math rendering & cross-experiment plots to `/trax/`: `trackinizer/web/package.json` (`remark-math`, `rehype-katex`), `trackinizer/web/src/markdown/Markdown.tsx:149-159`, `trackinizer/web/src/detail/metrics/index.tsx`, and widen `experiment_metrics.kind` in `schema.sql:785` + `wire/wire_metrics.py`.
  - Implement public `/api/chats` & GPU/Slurm job endpoints: new routers in `trackinizer/server/api/` implementing `wire/wire_science_chat.py`, `wire/wire_job.py`, and `wire/wire_host_job.py`.
- **Hardest Coupling & Rebase Risk (`High`):** Upstream exports rapidly from a private monorepo (86 sequential SQL migrations, generated `pyproject.toml`, closed `Literal` unions checked by drift tests). Any custom migration numbering (`schema.087.sql`) or core `InquiryKind`/`Edge.Kind` edit will collide repeatedly on upstream pulls — making `AddonManifest` + `Inquiry.app` dramatically safer than a core fork.

### Best Modules & Patterns to Steal (If Not Composing the Whole Server)
1. **Declarative Epistemic Edge Policy & Log-Odds Confidence:** `trackinizer/types/edges.py:310-496` (`EDGE_POLICIES` unifying cascade direction, scheduler suppression, currency invalidation, acyclicity, and UI labels) + `trackinizer/types/belief_confidence.py:26-57` + `trackinizer/server/store/read.py:592-712` (bottom-up recursive log-odds fold) + `trackinizer/server/store/authority.py:53-160` (per-relation PageRank).
2. **Spatial-Grid Anti-Hairball Graph Clustering:** `trackinizer/web/src/graph/clusters.ts:30-158` (`clusterForce` + `eachNearPair` spatial hash grid — 158 lines of pure TypeScript giving 97% island locality at ~0.1 ms/tick).
3. **Zstd Hot/Cold Session-Body Split:** `trackinizer/server/store/session_bodies.py:51-250` + `schema.sql:213-238, 982-999` (offloading heavy tool outputs with 2,000-char searchable heads and byte-exact replay, plus `STORAGE EXTERNAL` ciphertext).
4. **Byte-Exact Multi-CLI Session IR & Subagent Discovery:** `trackinizer/sagent/scripts/convert_session/convert.py` + `trackinizer/runs/adapters/{claude,codex,gemini}.py` (lossless conversion across Claude Code, Codex, Gemini CLI, and nested Claude subagent lineage).
5. **Multi-Form Secret Redactor & Reverse-WS Relay Pattern:** `trackinizer/runs/redact.py:68-160` (raw/JSON/multiline/truncated/PEM/base64 scrubbing) and `trackinizer/server/terminals.py:1-250` (ring-buffered reconnectable reverse-WebSocket PTY relay).
