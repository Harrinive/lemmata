# Multi-File Corpus & Knowledge Graph Reference

Load for multi-file corpus curation (`survey_research_corpus` -> `record_claims`) or detailed graph rules.

## Survey, Priority & Clusters
1. Call `survey_research_corpus` before deep reads; preserve derivations, audits, open questions, and retired paths.
2. Assign `priority` orthogonally to `status` (3 tiers):
   - `core`: 3–7 pillars (`<= 35%` share, titles `<= 68` chars), linked by core-to-core edges (order auto-derived from DAG).
   - `supporting` *(default — omit)*: lemmas, methods, numerical checks, open questions, and audits.
   - `archived`: retired/falsified work (`status="superseded"` or `"refuted"`, never `"stale"`), optional `archive_reason`, incoming `supersedes`/`refutes`.
3. Use 3–7 Title-Case `cluster`s—always `>= 2` clusters at `>= 6` claims (never one monolithic cluster, singleton, or kebab-case slug; foundations first). Fold empty stubs into parent claims.
4. Resolve every item in `structural_warnings` returned inline by `record_claims`.

## Kinds & Epistemic Calibration
- `kind`: `assumption` | `analytic` | `numeric` | `question` (never `verified`).
- `status`: `proposed` | `verified` | `stale` | `refuted` | `superseded` | `quarantined`.
  Automated `numeric` writes stay `proposed` with receipt until review; grounded `assumption`/`analytic` may be `verified` under one consistent rubric per cone. Reserve `stale` for active claims only.

## Statements, Regimes & Artifacts
- `statement`: paragraph 1 is the card excerpt (1–2 sentence takeaway); follow with concise bullets/table, equations with symbol definitions, dimensions, and `$...$` LaTeX (no backticked filenames).
- `regime`: concise structured bounds only (no prose; linked runs auto-inherit physical params).
- `artifacts`: `file`, `anchor` (`\label{...}`, heading, `def ...`; preferred over `line_start`/`line_end`), `run_id`, `hdf5_path`, `arxiv_id`, `doi`, `zotero_key`. `role` and citation `label` auto-derive. Attach figures directly.

## Edge Semantics & Refactors
- Staleness: `depends_on`/`assumes`/`derived_from`/`valid_in` `target -> source`; `supports` `source -> target`; `visualizes` `claim -> figure`.
- Direction: `new --supersedes--> old`; `counterexample --refutes--> target(status="refuted")`.
- Forbid antiparallel loops (`depends_on` + reverse `supports`), `supports`-closed cycles, `depends_on`/`derived_from`/`assumes` targeting `question`, and `supports` from `question`.
- In `propose_knowledge_refactor`, prefer non-destructive `append_statement` and `add_artifacts` on protected claims.
