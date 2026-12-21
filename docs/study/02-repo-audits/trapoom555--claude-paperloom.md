# Repo Audit: `trapoom555/claude-paperloom`

- **URL:** https://github.com/trapoom555/claude-paperloom
- **Audited Commit:** `b94a893` (`2026-04-28`, `Merge pull request #1 from trapoom555/feat/auto-init-venv`) · **Stars (Phase 1):** `95★`
- **Verified License:** `Apache-2.0` (`LICENSE.txt:2-3`, unfilled appendix copyright boilerplate at `LICENSE.txt:190`) **— WITH LICENSE CONTRADICTION & DEPENDENCY TRAPS:** `.claude-plugin/plugin.json:7` declares `"license": "MIT"` (contradicting `LICENSE.txt`), `requirements.txt:2` requires unpinned **`pymupdf` (MuPDF — AGPL-3.0-only / commercial Artifex license)**, `templates/dot-obsidian/plugins/dataview/` vendors Obsidian Dataview `v0.5.68` (`main.js`, 1.2 MB, upstream MIT) without a bundled license notice, and the visualization/query UI depends on proprietary closed-source **Obsidian**.
- **Track:** `Tier-2` — `Tier-2: Side-Chat Tree & Epistemic Graph Modules`
- **Primary Stack:** Claude Code plugin (`.claude-plugin/plugin.json`, 4 Markdown slash commands = 363 LOC, 4 Markdown subagent specs = 308 LOC) + Python 3.12+ CLI scripts (11 files = 2,212 LOC using `pyyaml`, `pymupdf`) + Obsidian Markdown/YAML templates (622 LOC) + vendored Obsidian Dataview `v0.5.68` (20,876 LOC `main.js`). Zero automated tests.
- **Strategic Verdict:** `BORROW MODULE / PATTERN`
- **Customization Effort:** `S` *(to clean-room port its best deterministic Python graph-maintenance patterns — candidate shortlist pre-filter, 4-tier bibliography citation matcher, cascaded PDF section slicer over a permissive PDF library, typed edge roll-up/mirroring, and incremental vault linter — into our harness; `XL` / architectural mismatch to fork into a full physics harness)*

---

## 1. Executive Verdict

`trapoom555/claude-paperloom` (`v0.1.0`) is a lightweight **Claude Code plugin + Python CLI toolkit** that implements a Karpathy-style LLM research wiki inside an **Obsidian** Markdown vault. Its best architectural idea is cleanly verified in source: **Python scripts are the sole deterministic writers to plain-text Markdown/YAML files** (`scripts/*.py`, 2,212 LOC), while four bounded LLM subagents (`lite-drafter`, `finding-extractor`, `metadata-extractor`, `finding-linker`) emit JSON only. It achieves **O(1)-LLM linking cost** regardless of vault growth by pre-filtering candidate findings deterministically (`field_overlap * 2 + author_overlap`, capped at 30 in `scripts/vault_scan.py:67-108`), replaces LLM citation linking with a 4-tier pure-Python bibliographic matcher (`scripts/citation_match.py`), trims PDF tokens via a 3-tier cascaded section slicer (`scripts/fetch_paper.py:157-319`), mirrors symmetric finding/paper edges (`scripts/apply_edges.py`), and validates graph hygiene with an incremental new-vs-all linter (`scripts/lint.py`).

However, deep code inspection exposes serious `v0.1.0` defects and hard walls for a theoretical/computational physics harness: (1) a **pipeline-crashing JSON schema mismatch** where `commands/ingest.md:178-184` specifies a flat `{from, to, type, rationale}` `linker_output` shape that immediately raises `KeyError: 'new_finding'` in `scripts/apply_edges.py:132` (while `apply_edges.py:141-148` silently discards every `"why"` edge rationale); (2) **broken bundled templates** from an incomplete `claims` → `findings` rename (`templates/author.md:23`, `templates/field.md:21-22`, `templates/index.md:27` query nonexistent `"claims"`, and `templates/index.md:20-21` links to nonexistent `views/paper-graph` and `views/graph-config`); (3) **physics-hostile literature processing** — `fetch_paper.py:148-154` truncates papers at `References` (dropping post-bibliography appendices/derivations), `fetch_paper.py:63-64` misses pre-2007 `hep-th`/`cond-mat`/`quant-ph` arXiv IDs, `finding-extractor.md:37-44` bans specific numerical values/regimes from claim statements, and figures/equations are intentionally omitted; (4) **zero transitive staleness propagation, untyped arrowless Obsidian hairball visualization (`graph.json:28`), Claude Code + hardcoded `haiku`/`sonnet` lock-in, and an AGPL-3.0 `pymupdf` dependency** alongside a `LICENSE.txt` (`Apache-2.0`) vs. `plugin.json` (`MIT`) mismatch. **Takeaway: `BORROW MODULE / PATTERN` (`S` effort)** — extract and harden its deterministic Python ingestion, citation-matching, candidate-shortlisting, edge-rollup, and linting patterns; do not adopt or fork the Claude Code / Obsidian plugin shell.

---

## 2. Verified Architecture & Code Map

### Directory Layout
```text
trapoom555/claude-paperloom/
├── .claude-plugin/
│   └── plugin.json                        # Claude Code manifest ("license": "MIT" vs LICENSE.txt Apache-2.0)
├── LICENSE.txt                            # Apache License 2.0 (unfilled appendix copyright line)
├── requirements.txt                       # Unpinned: pyyaml (MIT), pymupdf (AGPL-3.0 / commercial)
├── .gitignore                             # Lists __pycache__/ & *.pyc, yet 11 .pyc files remain tracked
├── commands/                              # 4 Claude Code slash-command orchestrators (363 LOC)
│   ├── init.md                            # Bootstraps .venv inside plugin root + calls init_vault.py
│   ├── ingest.md                          # 10-step ingest orchestration (broken Step 7 edges schema!)
│   ├── query.md                           # Grep + read vault Q&A with wikilink citations + log.py
│   └── lint.md                            # Wraps lint.py (claims "read-only" despite default auto-link)
├── agents/                                # 4 Claude Code subagent prompts (308 LOC)
│   ├── lite-drafter.md                    # model: sonnet — 4-section triage JSON from .brief.txt
│   ├── finding-extractor.md               # model: haiku — atomic findings JSON from .findings.txt
│   ├── metadata-extractor.md              # model: haiku — metadata + quality rubric from .meta.txt
│   └── finding-linker.md                  # model: haiku — typed edges JSON against <=30 candidates
├── scripts/                               # 11 standalone Python CLIs (2,212 LOC) + 11 committed .pyc files
│   ├── _lib.py                            # YAML frontmatter R/W, _WikilinkStr quoter, wikilink/kebab helpers
│   ├── init_vault.py                      # Idempotent vault scaffolder + .obsidian/ Dataview seeder
│   ├── fetch_paper.py                     # Classify/download/cache PDF/HTML + 3-tier slicer + compact()
│   ├── vault_scan.py                      # Read-only JSON scans + O(1)-LLM <=30 findings candidate shortlist
│   ├── assemble_paper.py                  # Computes slug & quality.overall; writes papers/<slug>.md
│   ├── assemble_finding.py                # Slug collision handling; writes findings/finding-*.md
│   ├── citation_match.py                  # 4-tier deterministic bibliography citation matcher
│   ├── apply_edges.py                     # Finding edges, bidirectional mirroring, finding->paper roll-up
│   ├── create_stubs.py                    # Materializes authors/*.md and fields/*.md from templates
│   ├── lint.py                            # 6-check incremental vault linter + default similar-to auto-linker
│   ├── log.py                             # Append-only vault log writer (log.md)
│   └── __pycache__/*.cpython-312.pyc      # 11 committed Python 3.12 bytecode binaries
├── templates/                             # Vault seed templates (622 LOC) + vendored Dataview (1.2 MB)
│   ├── CLAUDE.md                          # Vault schema doc (drifted from scripts: /paperloom:filter, etc.)
│   ├── index.md, log.md                   # Catalog (broken "claims" query & dead views) + append-only log
│   ├── paper.md, paper-lite.md, finding.md # Unused by assemble_*.py (paper.md still uses legacy `claims:`)
│   ├── author.md, field.md                # Read by create_stubs.py (broken FROM "claims" Dataview queries)
│   ├── views/                             # 5 working Dataview pages (by-author/field, contradictions, etc.)
│   └── dot-obsidian/                      # Obsidian config + vendored dataview v0.5.68 (main.js 20,876 LOC)
└── docs/                                  # architecture.md, pipeline.md, linking.md, demo GIFs/logos
```

### Subsystem Citations
- **Core Runtime / Backend:** Zero daemon, HTTP server, or installable Python package. Orchestration lives in Claude Code Markdown slash commands (`commands/ingest.md:1-240`, `commands/init.md:1-41`, `commands/query.md:1-31`, `commands/lint.md:1-51`) invoking 11 standalone Python CLI scripts (`scripts/*.py`) via `${CLAUDE_PLUGIN_ROOT}/.venv/bin/python3`.
- **Storage / Persistence Layer:** Plain UTF-8 Markdown files with YAML frontmatter in `<vault>/{papers,findings,authors,fields}/`, append-only `<vault>/log.md`, Dataview query pages in `<vault>/views/`, and raw PDF/HTML + extracted text slices in `<vault>/.sources/<sha256>.*` (`scripts/init_vault.py:27-35`, `scripts/fetch_paper.py:379-384`). Frontmatter read/write + double-quoted `[[wikilink]]` serialization in `scripts/_lib.py:47-95`.
- **Agent Protocol & Subagents:** Claude Code native plugin format (`.claude-plugin/plugin.json:1-23`) spawning 4 Claude subagents (`agents/lite-drafter.md:1-94`, `agents/finding-extractor.md:1-62`, `agents/metadata-extractor.md:1-80`, `agents/finding-linker.md:1-72`) with hardcoded Anthropic models (`model: sonnet` / `model: haiku`). Zero ACP, MCP, Codex, OpenCode, or Gemini CLI integration.
- **UI, Windowing & Graph Visualization:** Zero custom frontend code. Delegates entirely to external **Obsidian** desktop app via seeded `.obsidian/graph.json` (`templates/dot-obsidian/graph.json:1-39`), vendored **Dataview `v0.5.68`** (`templates/dot-obsidian/plugins/dataview/manifest.json:1-11`, `main.js:1-20876`), inline Dataview expressions in `scripts/assemble_paper.py:160-173` and `scripts/assemble_finding.py:125-159`, and printed `obsidian://open?...` URIs (`scripts/init_vault.py:119`, `commands/ingest.md:222`).
- **Remote / HPC Layer:** None. Local filesystem vault (`~/PaperLoom` default, `scripts/_lib.py:32-35`) and direct `urllib.request` downloads (`scripts/fetch_paper.py:113-119`).
- **Plugin / Extension Hooks:** `.claude-plugin/plugin.json:8-22` exposes only two `userConfig` keys (`vault_path`, `open_in_obsidian`). Zero Claude Code lifecycle hooks (`docs/architecture.md:78`), zero MCP server, zero programmatic Python/JS API.

---

## 3. Rubric Scorecard (Code-Cited)

*Note: `trapoom555/claude-paperloom` is a specialized Tier-2 literature/paper epistemic-graph plugin for Claude Code + Obsidian. Truly out-of-scope functional axes (`#2` simulation tracker and `#4` side-chat tree) are marked `N/A` (`-1` in JSON); all axes touched by the codebase (`#1`, `#3`, `#5`, `#6`, `#7`, `#8`) and all six Architecture/UX/Remote/Safety axes (`A1`–`A6`) are scored `0–5`.*

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | `1` | Tightly coupled to Claude Code plugin runtime (`.claude-plugin/plugin.json:1-23`, `${CLAUDE_PLUGIN_ROOT}`/`${CLAUDE_PLUGIN_CONFIG:...}` in `commands/init.md:12,21-25`) and hardcoded Anthropic models (`model: sonnet` in `agents/lite-drafter.md:4`; `model: haiku` in `agents/{finding-extractor,metadata-extractor,finding-linker}.md:4`), contradicting unimplemented `model_reasoning`/`model_normal` placeholders (`commands/ingest.md:53-60,171`). Earns `1` (not `0`) because vault truth is open plain Markdown/YAML and `scripts/*.py` are standalone JSON CLIs runnable by any other agent harness. |
| **#2 Physics Sim Tracker** | `N/A` | Out of scope: single-purpose literature/paper claim-graph plugin with zero simulation execution, parameter sweeps, convergence diagnostics, or observable plotting. |
| **#3 Subagents Tracker** | `1` | Defines a 4-subagent workflow with 2-way parallel fan-out (`commands/ingest.md:47-66,169-174`, `agents/*.md`), but provides zero subagent visibility, hierarchy UI, worktree management, cost telemetry, or cancellation/teardown logic beyond Claude Code defaults — and actively breaks concurrent runs via shared global `/tmp/*.json` files (`commands/ingest.md:73,113,143,158,189`). |
| **#4 Side-Chat Tree** | `N/A` | Out of scope: zero chat interface, turn branching, recursive side chats, or LLM prompt-cache construction (`/paperloom:query` at `commands/query.md:1-31` is a stateless single-turn grep+read synthesis command). |
| **#5 Explorer & Multi-Media** | `1` | Ships no code/LaTeX/Lean editor or scientific data viewer (zero HDF5/Zarr/NPZ/Parquet/plot support). Relies solely on external Obsidian Markdown + vendored Dataview tables (several broken by `FROM "claims"` in `templates/{author,field,index}.md`), extracts plain PDF text only (`scripts/fetch_paper.py:122-128`), and explicitly omits figures and discourages equations (`agents/lite-drafter.md:86,92`, `docs/architecture.md:76`). |
| **#6 Logical Knowledge Graph** | `2` | Clean plain-text, layout-decoupled Markdown+YAML schema (`scripts/_lib.py:70-95`) with 5 typed finding edges (`supports`/`contradicts`/`extends`/`uses`/`similar-to`), paper-level roll-up + symmetric mirroring (`scripts/apply_edges.py:52-205`), O(1)-LLM ≤30 candidate pre-filtering (`scripts/vault_scan.py:67-108`), deterministic 4-tier citation matching (`scripts/citation_match.py:31-156`), and incremental linting (`scripts/lint.py:95-318`). Held to `2` (Basic/Brittle) by: `commands/ingest.md:178-184` crashing `apply_edges.py:132` (`KeyError: 'new_finding'`), discarded edge rationales (`apply_edges.py:141-148`), zero transitive staleness/blast-radius propagation, arrowless untyped Obsidian hairball view (`templates/dot-obsidian/graph.json:28`), broken `FROM "claims"` & nonexistent `views/paper-graph` templates (`templates/index.md:20-21,27`), rigid exact-overlap pre-filter missing cross-field links (`vault_scan.py:96-99`), and complete disconnection from simulations/derivations. |
| **#7 File Org & Safe GC** | `2` | Deterministic 6-folder vault layout (`scripts/init_vault.py:27-35`), non-clobbering defaults (`overwrite=False` in `assemble_paper.py:177`, `assemble_finding.py:164`, `init_vault.py:57,68`, `create_stubs.py:68,83`), slug collision disambiguation (`assemble_finding.py:79-86`), append-only `log.md`, and orphan/stale-link detection (`lint.py:140-160,280-296`). Brittle GC: zero cleanup/archival/soft-trash path (`.sources/` caches grow unboundedly), no Claude Code write-enforcement hooks (`docs/architecture.md:78`), prose-only guardrails relaxed at `commands/ingest.md:167`, global `/tmp/*.json` races, and 11 committed `.pyc` files in repo. |
| **#8 Physics-Specific (#8a–#8i)** | `2` | Covers one pillar partially: arXiv/DOI literature ingestion (`scripts/fetch_paper.py:63-111`), deterministic citation matching (`scripts/citation_match.py`), critical-thinking critique (`agents/lite-drafter.md:70-80`), and cross-paper contradiction views (`templates/views/contradictions.md`). Weak/hostile for real physics: cuts off post-reference appendices/derivations (`fetch_paper.py:148-154`), misses pre-2007 `hep-th`/`cond-mat`/`quant-ph` arXiv IDs (`fetch_paper.py:63-64`), strips quantitative regimes/numbers from claim statements (`agents/finding-extractor.md:37-44`), omits figures/equations, and has zero Zotero, CAS/SymPy/Lean, numerical verification, notation, or HPC support. |
| **A1 Frontend UI/UX & Workbench Polish** | `1` | Ships zero custom UI; outsources rendering entirely to external proprietary Obsidian + vendored Dataview `v0.5.68` (`templates/dot-obsidian/`). PaperLoom's own seeded UX has broken `FROM "claims"` tables (`templates/{author,field,index}.md`), two dead index links (`templates/index.md:20-21`), disabled graph arrows (`graph.json:28`), macOS-specific printed `open "obsidian://..."` (`commands/ingest.md:222`), and requires manual Restricted Mode opt-out (`init_vault.py:44-46,116`). |
| **A2 Remote Control (`C → A → B`)** | `0` | Absent: local-only Claude Code CLI plugin operating on local `~/PaperLoom` directory + local Obsidian URI. `docs/architecture.md:79` explicitly excludes multi-vault/Obsidian Sync/iCloud; zero headless daemon, remote UI, or SSH/Slurm compute dispatch. |
| **A3 Forkability & Rebase Cost** | `4` | Compact, cleanly factored Python CLI suite (11 files, 2,212 LOC, stdlib + `pyyaml` + `pymupdf`) with crisp script boundaries and tiny Markdown prompts (671 LOC). Kept from `5` by zero test suite, unused `templates/{paper,paper-lite,finding}.md` diverging from inline f-strings in `assemble_*.py`, unpinned `requirements.txt`, committed `.pyc` files, and 1.2 MB vendored `dataview/main.js`. |
| **A4 Plugin / Extension Surface** | `2` | Standalone stdin/stdout JSON CLIs (`scripts/*.py`) are trivially wrappable as MCP tools or subprocess helpers. However, exposes zero MCP/ACP server, zero Python package (`pyproject.toml`/`__init__.py`), zero lifecycle hooks, zero UI extension points, and hardcodes node/edge schemas in Python (`apply_edges.py:52-63`, `lint.py:57-80`) despite `templates/CLAUDE.md:3` claiming edits to `CLAUDE.md` propagate automatically. |
| **A5 License & Packaging** | `2` | Root `LICENSE.txt:2-3` is permissive `Apache-2.0`, but marred by: (1) `.claude-plugin/plugin.json:7` declaring `"license": "MIT"` (license conflict); (2) **`requirements.txt:2` requiring AGPL-3.0 `pymupdf`**; (3) vendored `dataview/main.js` without license file + proprietary Obsidian runtime; (4) solo-dev `v0.1.0` with zero tests, unpinned deps, 11 committed `.pyc` binaries, and `.venv` mutated inside `${CLAUDE_PLUGIN_ROOT}` (`commands/init.md:21-24`). |
| **A6 Safety & Data-Loss Invariants** | `2` | Good non-clobbering defaults (`overwrite=False`) and O(1)-LLM cost bounds (`cap=30` in `vault_scan.py:68`, text slicing in `fetch_paper.py:261-319`). Offset by verified bugs: `ingest.md ↔ apply_edges.py` schema crash (`KeyError: 'new_finding'`), non-atomic raw `write_text()` across multi-file edge mirroring (`apply_edges.py:157,169,183,203`), unvalidated target slugs written to frontmatter (`apply_edges.py:148`), path traversal & YAML injection in `create_stubs.py:66-91`, global `/tmp/*.json` races (`commands/ingest.md:73`), silent mutation in default `lint.py` (`--link-similar` on by default at `lint.py:335`), unbounded HTTP download (`fetch_paper.py:113-119`), and zero deterministic hooks. |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model & Graph Schema (`#2, #6`)
- **Plain-Text, Layout-Decoupled Semantic Truth:** All graph state lives in UTF-8 Markdown with YAML frontmatter under `<vault>/{papers,findings,authors,fields}/`, with zero spatial coordinates persisted in content files (`scripts/init_vault.py:27`, `scripts/_lib.py:47-95`). A clean custom PyYAML subclass `_WikilinkStr` (`scripts/_lib.py:70-89`) tags every `[[...]]` string for double-quoting on dump so PyYAML never parses `[[slug]]` as nested YAML sequences.
- **Typed Finding-to-Paper Ontology (`scripts/apply_edges.py:52-63`):** Five finding-level edge types (`supports`, `contradicts`, `extends`, `uses`, `similar-to`) roll up deterministically onto source papers (`uses` → `builds-on`; others preserve name; `cites` comes from `citation_match.py`), skipping same-paper self-loops (`apply_edges.py:145-146,162-163`) and mirroring `contradicts` + `similar-to` bidirectionally across both findings (`151-158`) and papers (`166-167,186-205`).
- **Constant-Cost Candidate Pre-Filtering (`scripts/vault_scan.py:67-108`):** `cmd_findings_candidates()` scores existing findings by `field_overlap * 2 + author_overlap`, drops `0`-overlap items (`98-99`), excludes the newly ingested paper (`92-93`), trims each item to `{slug, statement, fields}` (`101-105`), and slices `[:30]` (`108`). While this guarantees O(1) LLM prompt size at scale, the strict exact-overlap gate (`field_overlap == 0 and author_overlap == 0`) makes cross-disciplinary linking (e.g., connecting a statistical-mechanics technique to a quantum-circuit paper with distinct field tags) impossible without manual intervention.
- **Zero Epistemic Staleness Propagation:** Unlike `hotherio/claimgraph`, there is zero transitive traversal, `effective_status`, or downstream blast-radius computation. When finding B `contradicts` finding A, findings that `extend` or `use` A receive no stale/in-question marker.
- **Concrete Schema & Graph Bugs Verified in Source:**
  1. **Critical `ingest.md` ↔ `apply_edges.py` Contract Crash:** `agents/finding-linker.md:28-41` emits `[{"new_finding": "...", "edges": {"supports": [{"target": "...", "why": "..."}], ...}}]`, matching `scripts/apply_edges.py:20-28,131-141`. Yet `commands/ingest.md:175-184` instructs the orchestrator to write `/tmp/edges_payload.json` with flat records `{"from": "...", "to": "...", "type": "...", "rationale": "..."}` — crashing immediately with `KeyError: 'new_finding'` at `scripts/apply_edges.py:132`.
  2. **Silent Loss of Edge Justifications (`scripts/apply_edges.py:139-150`):** `finding-linker` generates `"why"` rationales for every edge (`agents/finding-linker.md:33,59`), but `apply_edges.py:141` reads only `edge.get("target")` and discards `"why"` completely — losing the semantic reason two findings support or contradict each other.
  3. **Unvalidated Target Slugs Persisted (`scripts/apply_edges.py:144-158`):** `add_to_list(nf_fm, ["relations", edge_type], tgt_slug)` runs at line `148` *before* checking `finding_path(vault, tgt_slug).exists()` (checked only in mirroring at line `154` and roll-up at line `161`), allowing hallucinated LLM slugs to corrupt frontmatter.
  4. **Incomplete `claims` → `findings` Rename & Dead Templates:** `templates/author.md:23-24`, `templates/field.md:21-22`, and `templates/index.md:27` query nonexistent `"claims"` (and `claim-type`, plus broken `file.inlinks` on authors since findings do not link to authors); `templates/index.md:20-21` links to nonexistent `views/paper-graph` and `views/graph-config` (masked by `lint.py:291` ignoring `views/*`); `templates/paper.md:19` is dead legacy code; and `scripts/assemble_paper.py:137-174` / `scripts/assemble_finding.py:111-160` ignore `templates/paper-lite.md` and `templates/finding.md` via hardcoded Python f-strings.
  5. **Citation-Matcher & Linter Edge-Case Bugs:**
     - `scripts/citation_match.py:86` indexes `arxiv-id` without stripping `v\d+` while `ARXIV_REF_RE` (`32`) strips `v\d+`, breaking versioned arXiv ID matches.
     - `scripts/citation_match.py:97` maps `(surname, year) -> slug` in a single-value dict, silently overwriting same-author/same-year papers.
     - `scripts/citation_match.py:145-148` searches `re.escape(surname)` with no word boundaries (`\b`) within an 80-char window of `year`, causing false-positive `cites` hits on short surnames (`Li`, `Ma`, `He`, `Wu`).
     - `scripts/lint.py:257-277` checks bidirectional symmetry only on `findings/`, never on `papers/`.
     - `scripts/lint.py:391` counts indented `    sources: ...` display lines in `total` (inflating log counts), and `scripts/lint.py:203-215` greedy single-linkage skips already-assigned findings.
     - `scripts/_lib.py:174-198` defines dead helpers `yaml_list` / `yaml_scalar` (never imported; `yaml_scalar` leaves PyYAML's `\n...` document end marker intact!).

### Probe 2 — Run Cards, Metric Coupling & Literature Extraction (`#2, #8a`)
- Not a numerical simulation runner (`#2 = N/A`). Quality grading is per-paper metadata only: `scripts/assemble_paper.py:64-71` computes `overall = round(0.5 * credibility + 0.3 * experimental_rigor + 0.2 * repro_score, 1)` from integer `1–5` LLM estimates + `code-released|partial|none`.
- **Physics Literature Extraction Weaknesses:**
  - **Appendix Truncation (`scripts/fetch_paper.py:148-154`):** `_find_ref_cutoff()` halts page extraction at the first `References`/`Bibliography` heading, discarding all post-bibliography Appendices and Supplemental Material where theoretical physics proofs, Hamiltonians, and numerical convergence tables commonly reside.
  - **Pre-2007 arXiv IDs Unrecognized (`scripts/fetch_paper.py:63-64`, `scripts/citation_match.py:31-34`):** Regexes match only post-2007 `\d{4}\.\d{4,5}` IDs, failing on classic physics archive IDs (`hep-th/9711200`, `cond-mat/0501234`, `quant-ph/0101012`).
  - **Anti-Quantitative Claim Rule (`agents/finding-extractor.md:37-44`):** Instructs the extractor to strip specific numerical values and setup conditions from `statement` (designed to prevent ML benchmark overfitting like "+0.9 BLEU on WMT14"), which strips regime boundaries, critical exponents, and quantitative tolerances central to physics claims.
  - **PDF Extraction Implementation Details (`scripts/fetch_paper.py:122-303`):** The 3-tier cascaded section slicer (PDF TOC `_toc_matches` ∪ weighted font-size heading detector `_font_matches` → `_page_header_matches` fallback, plus `compact()` numeric citation removal) is genuinely clever, though `fetch_paper.py` opens the same PDF 4 separate times without closing (`124,267,297`), returns `"page_count": 0` on cache hits (`399,439`), and keys `.sources/<sha>` by path/URL string rather than file content hash (`378-379`).

### Probe 3 — Chat Tree & Prompt Builder (`#4`)
- Out of scope (`#4 = N/A`). Zero conversation persistence, branching, or prompt-cache prefix engineering. `/paperloom:query` (`commands/query.md:1-31`) is a stateless single-turn grep+read prompt.

### Probe 4 — Agent Protocol & Subagent Lifecycle (`#1, #3`)
- **Single-Vendor Claude Code Orchestration:** Subagents are defined as Claude Code Markdown frontmatter specs (`agents/*.md`) invoked by natural-language orchestration instructions (`commands/ingest.md:47-66,169-174`). Model routing is hardcoded to Anthropic names (`model: sonnet`, `model: haiku`), while `commands/ingest.md:53,54,60,171` refers to nonexistent `model_reasoning`/`model_normal` abstractions and `agents/lite-drafter.md:72` / `agents/finding-extractor.md:54` reference an unbundled external `scientific-critical-thinking` skill.
- **Zero Lifecycle / Concurrency Control:** No subagent tracker, no Git worktree isolation, no PGID cleanup, and no streaming log store. Worse, `commands/ingest.md:70-76` relies on fixed global `/tmp/{paper,findings,stubs,edges}_payload.json` paths (explicitly running `rm -f` to work around Claude Code's `Write`-requires-`Read` guardrail), so running two ingests concurrently corrupts payloads across sessions.

### Probe 5 — Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- Zero custom workbench UI; delegates completely to proprietary **Obsidian** + vendored **Dataview `v0.5.68`** (`templates/dot-obsidian/plugins/dataview/`).
- `templates/dot-obsidian/graph.json:9-28` colors nodes by folder (`authors`, `papers`, `findings`, `fields`) but sets `"showArrow": false` (`28`) and cannot style edge types visually — producing an undirected, untyped link hairball in Obsidian's built-in Graph View.
- Five views under `templates/views/` (`by-author.md`, `by-field.md`, `contradictions.md`, `high-credibility.md`, `recent-papers.md`) are clean working Dataview queries (using `"papers"` and `"findings"`), while `templates/author.md:23`, `templates/field.md:21-22`, and `templates/index.md:20-21,27` ship broken queries/dead links.
- Strictly text-only: zero figure extraction, zero plot comparison, zero HDF5/Zarr/NPZ/Parquet preview, zero LaTeX/Lean authoring ergonomics (`docs/architecture.md:76`, `agents/lite-drafter.md:86,92`).

### Probe 6 — Remote Control & HPC Execution (`#2, #8i, A2`)
- Completely absent (`A2 = 0`). Local filesystem paths (`~/PaperLoom`), direct `urllib.request` fetches, and macOS-style `open "obsidian://..."` (`commands/ingest.md:222`). `docs/architecture.md:79` explicitly declares multi-vault, Obsidian Sync, and iCloud paths out of scope.

### Probe 7 — Workspace Hygiene, Hooks & Safe Deletion (`#7, A6`)
- **Clean Deterministic Organization:** Fixed 6-directory vault layout (`init_vault.py:27`), non-clobbering file writes (`overwrite=False` across `init_vault.py`, `assemble_paper.py`, `assemble_finding.py`, `create_stubs.py`), collision-safe finding slugs (`-2..-99` at `assemble_finding.py:79-86`), append-only audit log (`scripts/log.py`), and incremental health checks (`scripts/lint.py`).
- **Concrete Safety & Hygiene Gaps:**
  - **No atomic writes / no transactions:** `scripts/_lib.py:67`, `assemble_paper.py:181`, `assemble_finding.py:168`, and `apply_edges.py:157,169,183,203` call raw `Path.write_text()` with no temp-file + `os.replace()` and no rollback across multi-file mirroring.
  - **Path traversal & YAML injection (`scripts/create_stubs.py:66-91`):** Author filenames sanitize only `"/"` (allowing `".."`), field slugs are not sanitized at all (`fields_dir / f"{slug}.md"` at line `82`), and raw `str.replace("{{NAME}}", ...)` into YAML frontmatter (`templates/author.md:3`, `templates/field.md:3`) allows malformed YAML if names contain `"` or `:`.
  - **Unbounded HTTP downloads (`scripts/fetch_paper.py:113-119`):** `urllib.request.urlopen(req, timeout=60)` streams arbitrary `http://`/`https://` URLs straight to disk with zero size cap or redirect/SSRF guards.
  - **Default mutation in "read-only" lint:** `scripts/lint.py:335` sets `--link-similar` default `True`, mutating finding frontmatter despite `commands/lint.md:2,7` calling it a "Read-only health check ... without auto-fixing."
  - **Zero hooks & zero GC:** No `PreToolUse`/`PostToolUse` hooks (`docs/architecture.md:78`); no safe deletion/archival for papers or `.sources/` cache pruning; 11 `.pyc` files tracked in Git (`scripts/__pycache__/*.cpython-312.pyc`) despite `.gitignore:2-3`.

### Probe 8 — License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **License Audit:**
  - Repo `LICENSE.txt:2-3`: **Apache-2.0** (matching `README.md:10`), with unfilled boilerplate copyright (`LICENSE.txt:190`).
  - Conflict: `.claude-plugin/plugin.json:7` claims `"license": "MIT"`.
  - **AGPL-3.0 Trap:** `requirements.txt:2` pulls `pymupdf` (`import fitz` in `scripts/fetch_paper.py:123,266,296`), which is AGPL-3.0-only without a commercial Artifex license.
  - **Vendored & Host Dependencies:** `templates/dot-obsidian/plugins/dataview/main.js` (1.2 MB, `v0.5.68`, upstream MIT, no bundled license file) + proprietary Obsidian desktop app.
- **Customization Seam & Effort:** Small, clean 2.2k-LOC Python CLI suite with zero complex frameworks (`A3 = 4`), but zero MCP/ACP/package API (`A4 = 2`). Effort **`S`** to extract and clean-room harden the deterministic Python patterns (replacing `pymupdf` with permissive `pypdf`/`pdfplumber`); `XL` / nonsensical to fork as a harness backbone.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Forking (NOT Recommended for Backbone — `XL` as harness, `S` only as a standalone literature wiki):**
  - Would have to replace the entire Claude Code slash-command/subagent layer (`commands/*.md`, `agents/*.md`, `.claude-plugin/plugin.json`), replace proprietary Obsidian + vendored Dataview (`templates/dot-obsidian/`), swap AGPL-3.0 `pymupdf` in `scripts/fetch_paper.py:123,266,296`, fix the `commands/ingest.md:178-184` ↔ `scripts/apply_edges.py:132` schema crash, fix legacy `"claims"` queries in `templates/{author,field,index}.md`, add atomic writes/tests/transitive staleness, and still build 100% of the workbench UI, daemon, simulation tracker, side-chat tree, and HPC layer from scratch. Rebase risk is low only because the upstream repo is tiny (`v0.1.0`, PR #1), making clean-room borrowing strictly superior to forking.
- **If Extending / Composing (Limited Without Patching):**
  - The 11 scripts in `scripts/*.py` expose clean JSON-over-CLI stdin/stdout interfaces (`fetch_paper.py`, `vault_scan.py`, `citation_match.py`, `apply_edges.py`, `assemble_paper.py`, `assemble_finding.py`, `create_stubs.py`, `lint.py`, `log.py`) that could be wrapped behind an MCP server or called by any agent CLI.
  - **Blocked out-of-the-box** by: AGPL-3.0 `pymupdf`, the `commands/ingest.md:181` ↔ `apply_edges.py:132` contract crash, dropped edge `"why"` rationales, `create_stubs.py` unsanitized paths/YAML, broken `FROM "claims"` templates, and missing pre-2007 arXiv / appendix support.
- **Best Modules / Patterns to Steal (Recommended Path — `BORROW MODULE / PATTERN`, Effort `S`):**
  1. **Scripts-as-Sole-Writers / JSON-Only Semantic Agents Pattern (`docs/architecture.md:68`, `scripts/assemble_*.py`, `scripts/apply_edges.py`):** Strong architectural rule for our physics knowledge-graph agent — agents emit typed JSON proposals, while deterministic Python handles atomic persistence, mirroring, roll-up, and schema invariants.
  2. **O(1)-LLM Candidate Shortlisting (`scripts/vault_scan.py:67-108`):** Bounding linker context to `<=30` trimmed candidate summaries (`{slug, statement, fields}`) keeps linking cost graph-size-independent; extend with BM25/embedding hybrid retrieval + physics-concept tags so cross-field links aren't dropped by zero exact-tag overlap.
  3. **3-Tier Cascaded PDF Section Slicer + Citation Compaction (`scripts/fetch_paper.py:131-319`):** Re-implement the TOC-outline ∪ font-size-mode heading detection → header-regex fallback + `[1,2]` citation compaction over permissive `pypdf`/`pdfplumber` (eliminating AGPL-3.0 `pymupdf`), adding post-reference Appendix retention, pre-2007 physics arXiv ID support (`hep-th`/`cond-mat`/`quant-ph`), and content-hash caching.
  4. **4-Tier Deterministic Bibliography Citation Matcher (`scripts/citation_match.py:31-156`):** Zero-token arXiv → DOI → `quick_ratio`-gated sliding-window fuzzy title → author+year matcher; harden by stripping `v\d+` consistently, using `defaultdict(list)` for `(surname, year)`, and requiring `\b` word boundaries on surname regexes.
  5. **Typed Finding-to-Paper Edge Roll-Up & Symmetric Mirroring (`scripts/apply_edges.py:52-205`):** Clean mapping (`uses` → `builds-on`, bidirectional `contradicts`/`similar-to`); upgrade to preserve `"why"` edge rationales, validate target existence before writing, perform atomic `os.replace` writes, and layer `claimgraph`-style transitive staleness on top.
  6. **Incremental New-vs-All Graph Linter & Safe YAML Wikilink Quoting (`scripts/lint.py:170-318`, `scripts/_lib.py:70-95`):** New-vs-all duplicate detection (`--new-slugs` / `--since`), schema/enum/orphan/asymmetry/stale-link checks, and the `_WikilinkStr` PyYAML representer for clean Git-diffable frontmatter.
