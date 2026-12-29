# Multi-File Corpus & Knowledge Map Reference

Load for multi-file curation (`survey_research_corpus` -> `record_claims`) or graph rules.

## Priority, Titles & Clusters
1. Run `survey_research_corpus` first; keep derivations, audits, questions, retired work.
2. Assign `priority` orthogonally to `status`:
   - `core`: 3–7 pillars (`<= 35%`), linked core-to-core (order auto-derived).
   - `supporting` *(default — omit)*: discoveries, lemmas, definitions, checks, questions, audits.
   - `archived`: retired/falsified (`superseded`/`refuted`, not `stale`), optional `archive_reason`, incoming `supersedes`/`refutes`.
3. Active titles (`<= 68` chars, cap `74`): sentence-case statements (`Subject+verb`, stating result or logical role — no `Prove/Show/Define` verbs, Title-Case stacks, or `"and"` bundles). Put proof details in `statement`; split only if later claims cite both. Short IDs (`C-01`, `L-01`, `D-01`, `E-01`, `H-01`).
4. 3–7 Title-Case `cluster`s (Title Case for headers only; `>= 2` at `>= 6` claims; no singletons/kebab-case; foundations first). Fold stubs into parents; fix `structural_warnings`.

## Kinds, Statements & Artifacts
- `kind`: `assumption` | `analytic` | `numeric` | `question`. `status`: `proposed` | `verified` | `stale` | `refuted` | `superseded` | `quarantined`. Numeric stays `proposed` with `run_id`; grounded `assumption`/`analytic` may be `verified` per cone; `stale` for active only.
- `statement`: `summary`/para 1 states takeaway; define symbols/units; `$...$` inline, `$$...$$` display; structured `regime`.
- `artifacts`: `file`, `anchor` (over lines), `run_id`, `hdf5_path`, `arxiv_id`, `doi`, `zotero_key` (`role`/citation `label` auto-derive). Attach figures directly.

## Edges & Refactors
- Staleness: `depends_on`/`assumes`/`derived_from`/`valid_in` `target -> source`; `supports` `source -> target`; `visualizes` `claim -> figure`. `new --supersedes--> old`; `counterexample --refutes--> target(refuted)`.
- Edge `note`: blank if obvious; else `<= 10` plain words on what crosses the arrow (or why it refutes/replaces), never summarizing an endpoint.
- No antiparallel loops, `supports`-closed cycles, `question` prerequisites, or `supports` from `question`. Prefer `append_statement`/`add_artifacts` in `propose_knowledge_refactor`.
