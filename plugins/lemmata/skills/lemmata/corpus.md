# Corpus & Knowledge Map
Multi-file curation (survey_research_corpus->record_claims) & rules.

## Priority, Titles, Clusters
1. survey_research_corpus first; keep derivations/audits/questions/retired.
2. priority (orthogonal to status): `core` 3-7 pillars (<=35%, linked); `supporting` (default: lemmas/defs/checks/questions/audits); `archived` superseded/refuted (not stale, optional archive_reason, incoming supersedes/refutes or hard edge to superseded/refuted premise).
3. Titles (<=68, cap 74): sentence-case Subject+verb (no Prove/Show/Define, Title-Case/"and"; proofs in statement); short IDs (MODEL-01).
4. 3-7 Title-Case clusters (>=2 at >=6 claims; no singletons/kebab-case; foundations first); fold stubs; fix structural_warnings.

## Kinds, Statements & Artifacts
- kind: assumption|analytic|numeric|question. status: draft|accepted|stale|refuted|superseded|quarantined. Claims stay `draft` (human accepts); fresh passes record crosscheck; stale active-only. 1 slide/step per claim (share run_id/receipt); planned sweeps start as `question` (1-step->promote in place; multi-step/parallel->split linked claims + capstone depends_on or --supersedes--> question; open umbrella->keep open/linked).
- statement: summary/para 1 takeaway; define symbols/units/jargon/shorthand; explain surprises; $...$/$$...$$; plain regime.
- artifacts: file/anchor/run_id/hdf5_path/arxiv_id/doi/zotero_key/label. Dedicated fig(s)/claim (no shared PNGs/mosaics; 1 quantity/y-axis, stack coupled subplots, no mixed/twin axes): .png/.svg/.jpg/TikZ .tex (not caption.tex/READMEs)+caption label (axes/denominators/controls/setup).

## Edges & Refactors
- Staleness: depends_on/assumes/derived_from/valid_in target->source; supports source->target; visualizes claim->fig; new --supersedes--> old; --refutes--> target(refuted); remove:true drops edges.
- Model/IC/premise change: supersede assumption; don't refute old-regime diagnostics (tag regime, drop --supports--> new, or archive under superseded premise).
- Edge note: blank/<=10w. No antiparallel loops, supports cycles, non-question deps on question, or question supports; prefer append_statement/add_artifacts in propose_knowledge_refactor.
