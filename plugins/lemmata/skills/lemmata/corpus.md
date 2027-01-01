# Corpus Curation & Knowledge Map Organization

Use this playbook when organizing a multi-file research corpus (`survey_research_corpus` → `record_claims`) or directly maintaining Knowledge Map topology.

## 1. Big-Picture Priority, Clusters & Readability
- Start with `survey_research_corpus` to inventory workstreams; preserve derivations, numerical audits, open questions, and retired/obsolete branches (zero institutional amnesia).
- Assign `priority` orthogonally to epistemic `status`:
  - `core`: 3–7 headline spine pillars (`<= 35%` of active claims, linked into a connected logical arc).
  - `supporting` (default): technical lemmas, derivations, numerical checks, open questions, and audits.
  - `archived`: dropped, obsolete, superseded, or refuted claims (never `stale`), with `archive_reason` and incoming `supersedes`/`refutes` lineage or a hard dependency on a superseded premise.
- Group active claims into 3–7 clean Title-Case clusters (`>= 2` clusters once `>= 6` claims; avoid singletons and kebab-case; order foundations first). Resolve `structural_warnings` before finishing.
- Write concise sentence-case `Subject + verb` titles (`<= 68` chars, cap `74`) stating the result or role directly — avoid imperative meta-verbs (`Prove/Show/Define`), Title-Case noun stacks, and `"and"` bundles. Keep claim IDs short (`<= 16` chars, e.g. `MODEL-01`).

## 2. Claim Kinds, Slide Prose & Question Lifecycle
- `kind`: `assumption | analytic | numeric | question`.
- `status`: `draft | accepted | stale | refuted | superseded | quarantined`. Automated writes always stay `draft` (the researcher accepts claims); independent fresh-context reviews record `crosscheck`.
- Keep claims atomic at **1 slide/step per claim** (multiple claims may share one `run_id`, `receipt_id`, or `lemmata/notes/*.md` Lab Note).
- Write `summary` as a 1–2 sentence physical takeaway (omit plot filenames and do not recite numbers already readable from plots). Write `statement` to explain the physical mechanism, scope, and counterintuitive trends; define domain jargon/shorthand on first use and keep raw code keys out of prose and regime tables.
- When resolving an open `question`: promote in place (`numeric`/`analytic`) for a 1-step finding; for a multi-step chain or parallel mechanisms, split into linked atomic claims and close the `question` either as a promoted capstone (`depends_on` them) or via `new --supersedes--> question`; keep unresolved umbrella questions open and linked.

## 3. Artifacts, Edges & Premise Revisions
- Ground every claim with real `ArtifactRef` pointers (`lemmata/notes/*.md` Lab Notes, scripts, HDF5 datasets, `run_id`, receipts, grounded citations, and figures). For publication figure standards (dedicated figure per claim, 1 quantity/unit per y-axis, plain axes, reading-key captions), follow `figure-polish.md`.
- Edge directions: `depends_on`, `assumes`, `derived_from`, and `valid_in` propagate staleness `target -> source`; `supports` flows `source -> target`; `new --supersedes--> old`; `--refutes--> target(refuted)`. Use `remove: true` to drop stale edges.
- On model, initial-condition, or premise changes: supersede the old `assumption` (`new --supersedes--> old`) rather than refuting true diagnostics of the old regime — tag their old `regime`, drop stale `--supports-->` or `--assumes-->` links (`remove: true`), or archive them under the superseded premise.
- Leave edge `note` blank when titles already make the connection clear; otherwise keep it `<= 10` plain words. Avoid antiparallel loops, `supports` cycles, non-question dependencies on `question`, and `question` `supports` edges. On protected claims, prefer `append_statement` / `add_artifacts` inside `propose_knowledge_refactor`.
