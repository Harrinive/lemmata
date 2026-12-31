# Corpus & Knowledge Map Reference

Use for multi-file curation (`survey_research_corpus` -> `record_claims`) or graph rules.

## Priority, Titles & Clusters
1. Run `survey_research_corpus` first; keep derivations, audits, questions, retired work.
2. Assign `priority` orthogonally to `status`:
   - `core`: 3–7 pillars (`<=35%`), linked core-to-core (auto-ordered).
   - `supporting` *(default)*: lemmas, definitions, checks, questions, audits.
   - `archived`: retired/falsified (`superseded`/`refuted`, not `stale`), optional `archive_reason`, incoming `supersedes`/`refutes` or hard edge to superseded/refuted premise.
3. Active titles (`<=68`, cap `74`): sentence-case `Subject+verb` for result/role (no `Prove/Show/Define`, Title-Case stacks, `"and"` bundles; proofs in `statement`). Short IDs (`C-01`, `L-01`, `D-01`).
4. 3–7 Title-Case `cluster`s (`>=2` at `>=6` claims; no singletons/kebab-case; foundations first). Fold stubs; fix `structural_warnings`.

## Kinds, Statements & Artifacts
- `kind`: `assumption`|`analytic`|`numeric`|`question`. `status`: `draft`|`accepted`|`stale`|`refuted`|`superseded`|`quarantined`. Claims stay `draft` (human accepts); fresh passes record `crosscheck`. `stale` active-only. Planned sweeps start as `question` (promote in place when measured, or link findings).
- `statement`: `summary`/para 1 takeaway; symbols/units; `$...$`/`$$...$$`; `regime`.
- `artifacts`: `file`, `anchor`, `run_id`, `hdf5_path`, `arxiv_id`, `doi`, `zotero_key`. Attach `.png`/`.svg`/`.jpg`/TikZ `.tex` directly (not captions/READMEs).

## Edges & Refactors
- Staleness: `depends_on`/`assumes`/`derived_from`/`valid_in` `target->source`; `supports` `source->target`; `visualizes` `claim->figure`. `new --supersedes--> old`; `--refutes--> target(refuted)`; `remove:true` drops edges.
- Model/IC/premise change: supersede old `assumption`; don't refute true old-regime diagnostics (tag old `regime`, drop `--supports-->` new assumption, or archive under superseded premise).
- Edge `note`: blank or `<=10` words. No antiparallel loops, `supports` cycles, non-question deps on `question`, or `question` `supports`. Prefer `append_statement`/`add_artifacts` in `propose_knowledge_refactor`.
