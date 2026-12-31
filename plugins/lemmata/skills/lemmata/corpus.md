# Multi-File Corpus & Knowledge Map Reference

Load for multi-file curation (`survey_research_corpus` -> `record_claims`) or graph rules.

## Priority, Titles & Clusters
1. Run `survey_research_corpus` first; keep derivations, audits, questions, retired work.
2. Assign `priority` orthogonally to `status`:
   - `core`: 3–7 pillars (`<=35%`), linked core-to-core (auto-ordered).
   - `supporting` *(default)*: lemmas, definitions, checks, questions, audits.
   - `archived`: retired/falsified (`superseded`/`refuted`, not `stale`), optional `archive_reason`, incoming `supersedes`/`refutes` or hard edge to a superseded/refuted premise.
3. Active titles (`<=68`, cap `74`): sentence-case `Subject+verb` stating result/role (no `Prove/Show/Define`, Title-Case stacks, `"and"` bundles; proofs in `statement`). Short IDs (`C-01`, `L-01`, `D-01`).
4. 3–7 Title-Case `cluster`s (`>=2` at `>=6` claims; no singletons/kebab-case; foundations first). Fold stubs; fix `structural_warnings`.

## Kinds, Statements & Artifacts
- `kind`: `assumption`|`analytic`|`numeric`|`question`. `status`: `working`|`accepted`|`stale`|`refuted`|`superseded`|`quarantined`. Claims stay `working` (human accepts); independent passes (separate chat/fresh subagent, IDs+evidence) record `crosscheck`. `stale` active-only.
- `statement`: `summary`/para 1 takeaway; define symbols/units; `$...$`/`$$...$$`; structured `regime`.
- `artifacts`: `file`, `anchor`, `run_id`, `hdf5_path`, `arxiv_id`, `doi`, `zotero_key`. Attach `.png`/`.svg`/`.jpg` or TikZ `.tex` directly (not captions/READMEs).

## Edges & Refactors
- Staleness: `depends_on`/`assumes`/`derived_from`/`valid_in` `target->source`; `supports` `source->target`; `visualizes` `claim->figure`. `new --supersedes--> old`; `--refutes--> target(refuted)`; `remove:true` drops edges.
- Model/IC/premise change: supersede old `assumption`; don't refute true old-regime diagnostics (tag old `regime`, move out of active sections `--supports-->` new assumption, or archive under superseded premise).
- Edge `note`: blank or `<=10` words. No antiparallel loops, `supports` cycles, or `question` prereqs/`supports`. Prefer `append_statement`/`add_artifacts` in `propose_knowledge_refactor`.
