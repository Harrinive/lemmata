# Multi-File Corpus Organization and Knowledge Graph Reference

Load this reference when organizing a multi-file research corpus (`survey_research_corpus` -> `record_claims_batch` -> `audit_knowledge_structure`) or when you need detailed Knowledge Graph schema rules.

## Corpus Survey and Priority Tiers

1. Start with `survey_research_corpus` to inspect every workstream at equalized weight before reading canonical files deeply. Preserve all learned work (theorems, derivations, audits, exploratory branches, and dropped or superseded paths).
2. Assign narrative `priority` from the big picture, orthogonal to epistemic `status`:
   - `core`: 3-7 headline pillars with unique sequential `spine_order` (`1..K`, no duplicates), concise titles (`<= 68` chars), `core_share <= 0.35`, connected directly by core-to-core edges, and concrete `priority_rationale`.
   - `supporting`: lemmas, proofs, methods, numerical verifications, and audit/caveat studies backing `core` or `supporting` claims.
   - `exploratory`: open extensions, downstream applications, and tentative directions.
   - `archived`: dropped, superseded, or falsified work (`status="superseded"` or `"refuted"`, never `"stale"`), linked by an explicit incoming `newer --supersedes--> archived` or `counterexample --refutes--> archived` edge and concrete `priority_rationale`.
3. Group into 3-7 concise Title-Case clusters (and always `>= 2` thematic clusters when the graph has `>= 6` claims; never collapse into a single monolithic cluster, singleton, or raw kebab-case slug; place shared foundations in the earliest cluster). Fold tiny empty stubs or style files into parent claims.
4. Run `audit_knowledge_structure` after batch recording and resolve reported structural issues.

## Node Kinds and Epistemic Calibration

- **`kind` (4 orthogonal values):**
  - `assumption`: premises, definitions, conventions, operational scope, parameter regimes.
  - `analytic`: mathematical derivations, theorems, lemmas, closed-form identities, analytical obstructions.
  - `numeric`: simulations, parameter sweeps, numerical audits, empirical checks (fail-closed default).
  - `question`: open research questions (never `verified`).
- **`status`:** `proposed`, `verified`, `stale`, `refuted`, `superseded`, `quarantined`.
  - Automated writes of `numeric` claims always stay `proposed` with their passing verification receipt and convention pin attached; promotion to `verified` requires independent review of the exact statement, observable, regime, and current evidence.
  - `assumption` and `analytic` may be `verified` when grounded in existing workspace files; apply one consistent rubric across a derivation cone (do not mark constituent lemmas `verified` while leaving their theorem `proposed` for the same caveat).
  - Reserve `stale` strictly for active claims needing re-verification (never `archived`). Mark falsified targets `refuted` and retired paths `superseded`.

## Writing, Grounding, and Formatting

- **`summary`:** 1-2 short complete sentences (target `<= 180` chars) stating the actual claim or result verbatim for compact cards; never setup or motivation.
- **`statement`:** Front-load the physical takeaway, then structure quantitative details with concise bullets or a compact table (avoid long single-paragraph walls). State governing equations with inline symbol definitions, check dimensional homogeneity and asymptotic scaling exponents, reconcile cross-file convention conflicts, and use `$...$` LaTeX consistently across all tiers (no backtick-wrapped filenames in statements, no `snake_case` slugs or bare `{}` outside `$...$` in `regime`).
- **`ArtifactRef` keys:** `file`, exact current `line_start`/`line_end` (never lazy `line_start: 1` on long files; update ranges after script edits if `stripped_artifacts_hint` flags an out-of-bounds line range), `role` (`canonical`, `draft_history`, `audit_log`, `dropped_note`, `figure`, `script`, `data`), concise `label`, and drift-resistant `anchor` (`\label{...}`, section heading, or `def ...`), plus optional `hdf5_path`, `run_id`, `logic_hash`, `zotero_key`, `arxiv_id`, `sha256`. Attach real `.png`/`.svg` figures directly via `role="figure"` instead of empty diagram-inventory nodes, and attach grounded literature citations returned by `ground_citation` (`arxiv_id`/`zotero_key` with `label`, noting DOI) directly in `artifacts` rather than only in chat prose.

## Strict Edge Semantics

Allowed edge kinds: `supports`, `refutes`, `depends_on`, `assumes`, `derived_from`, `supersedes`, `valid_in`, `visualizes`, `cites`.

- `source --depends_on/assumes/derived_from/valid_in--> target`: staleness flows `target -> source`.
- `source --supports--> target`: staleness flows `source -> target`.
- `figure --visualizes--> claim`: staleness flows `claim -> figure`.
- `new_claim --supersedes--> old_claim`: never reverse or pair with reverse `cites`/`depends_on`.
- `counterexample --refutes--> target(status="refuted")`: use `refutes` (not `supports`) whenever results overturn an upstream premise or baseline model, and log ruled-out regimes in `knowledge/BACKTRACKS.md`.
- Forbid redundant antiparallel loops (`A --depends_on/derived_from/assumes--> B` paired with `B --supports--> A`) and any `supports` edge that closes a directed cycle back into upstream `depends_on`/`assumes`/`derived_from` ancestors.
- Never target a `question` node with `depends_on`, `derived_from`, or `assumes`, and never emit `supports` from a `question` node.
- Point `synthesis --assumes/depends_on--> evaluation_criteria`, name concepts in edge notes rather than mutable `"Core N"` indices, and prefer layered `assumption -> analytic -> numeric/core` chains over flat stars.

## Card Templates (`card_template`)

Pick strictly from the 5 closed semantic templates based on backing evidence:
- `statement_only`: text-led claim backed by prose, equations, proofs, definitions, assumptions, or qualitative obstructions with no central figure or parameter table.
- `regime_summary`: claim anchored by quantitative regime conditions, parameter bounds, convergence tolerances, or benchmark numbers alongside text, with no central figure.
- `figure_split`: balanced claim supported equally by text and a compact, square, or vertical figure read alongside the statement.
- `figure_wide`: claim backed by a wide or horizontal comparison figure paired with a concise takeaway.
- `figure_focus`: figure-driven claim where a single high-detail plot, phase diagram, or schematic carries the main evidence with only a short headline.

## Refactor Operations (`propose_knowledge_refactor`)

Supported `operations` entries (each requires `op`):
- `update_node`: `node_id` + `fields` (`title`, `summary`, `statement`, `append_statement`, `status`, `priority`, `priority_rationale`, `spine_order`, `kind`, `regime`, `add_regime`, `merge_regime`, `artifacts`, `add_artifacts`, `tags`, `add_tags`, `cluster`, `color`, `card_template`, `user_locked`, `conventions_sha256`). Prefer non-destructive `append_statement`, `add_artifacts`, `add_tags`, `add_regime`.
- `delete_node`: `node_id`.
- `add_edge` / `remove_edge`: `source`, `target`, `kind`, optional `valence`, `note`.
- `merge`: `source_ids`, `target_id`, optional metadata overrides.
- `split`: `source_id`, `new_nodes` (`[{"id": "...", "title": "...", ...}]`).
- `supersede`: `old_id`, `new_id`, optional `new_node`, `note`.
- `recluster`: `node_ids`, `cluster`, optional `color`.
