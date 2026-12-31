# Corpus & Knowledge Map Reference

For multi-file curation (`survey_research_corpus` -> `record_claims`) & graph rules.

## Priority, Titles & Clusters
1. Run `survey_research_corpus` first; keep derivations, audits, questions, retired.
2. `priority` (orthogonal to `status`):
   - `core`: 3–7 pillars (`<=35%`), linked core-to-core (auto-ordered).
   - `supporting` (default): lemmas, defs, checks, questions, audits.
   - `archived`: `superseded`/`refuted` (not `stale`), optional `archive_reason`, incoming `supersedes`/`refutes` or hard edge to superseded/refuted premise.
3. Titles (`<=68`, cap `74`): sentence-case `Subject+verb` (no `Prove/Show/Define`, Title-Case/`"and"` bundles; proofs in `statement`). Short IDs (`MODEL-01`, `SPEC-02`).
4. 3–7 Title-Case `cluster`s (`>=2` at `>=6` claims; no singletons/kebab-case; foundations first). Fold stubs; fix `structural_warnings`.

## Kinds, Statements & Artifacts
- `kind`: `assumption`|`analytic`|`numeric`|`question`. `status`: `draft`|`accepted`|`stale`|`refuted`|`superseded`|`quarantined`. Claims stay `draft` (human accepts); fresh passes record `crosscheck`. `stale` active-only. Planned sweeps start as `question` (promote/link).
- `statement`: `summary`/para 1 takeaway; define symbols/units/jargon/shorthand first; explain surprises; `$...$`/`$$...$$`; plain `regime`.
- `artifacts`: `file`, `anchor`, `run_id`, `hdf5_path`, `arxiv_id`, `doi`, `zotero_key`, `label`. Attach `.png`/`.svg`/`.jpg`/TikZ `.tex` (not `caption.tex`/READMEs) with caption `label` (axes, units/denominators, controls, setup).

## Edges & Refactors
- Staleness: `depends_on`/`assumes`/`derived_from`/`valid_in` `target->source`; `supports` `source->target`; `visualizes` `claim->figure`. `new --supersedes--> old`; `--refutes--> target(refuted)`; `remove:true` drops edges.
- Model/IC/premise change: supersede `assumption`; don't refute old-regime diagnostics (tag `regime`, drop `--supports-->` new, or archive under superseded premise).
- Edge `note`: blank/`<=10w`. No antiparallel loops, `supports` cycles, non-question deps on `question`, or `question` `supports`. Prefer `append_statement`/`add_artifacts` in `propose_knowledge_refactor`.
