# 0001: Keep four `ClaimKind` values and omit a dedicated citation or literature node kind

- **Status:** Accepted
- **Date:** 2026-12-23

## Context

Lemmata's knowledge graph currently defines four orthogonal `ClaimKind` values (`assumption`, `analytic`, `numeric`, `question`) in `packages/lemmata-core/src/lemmata_core/models.py` and five evidence-shape `CardTemplate` layouts (`statement_only`, `regime_summary`, `figure_split`, `figure_wide`, `figure_focus`). Early design notes (`docs/study/01-vision-and-requirements/workstreams/02-knowledge-graph-and-sim-tracking.md`) sketched a `LiteratureAnchor` (`lit_`) node type, and partial citation hooks already exist across the codebase:

- `ArtifactRef` supports `arxiv_id` and `zotero_key` pointers (`packages/lemmata-core/src/lemmata_core/models.py`), rendered as `Paper` chips in `packages/lemmata-cli/src/lemmata_cli/service_knowledge.py` and `vscode-extension/webview/src/components/ClaimInspector.tsx`.
- `EdgeKind.CITES` is supported in DAG layout (`service_knowledge.py`, `elkLayout.ts`) and evidence-cone retrieval (`packages/lemmata-kg/src/lemmata_kg/engine.py`) while remaining non-propagating for staleness.
- `ground_citation` (`packages/lemmata-verify/src/lemmata_verify/literature.py`) verifies citations against local read-only Zotero SQLite, arXiv, and CrossRef into `CitationRecord`.

We evaluated whether Lemmata needs a dedicated `"literature"`, `"reference"`, or `"cited result"` card kind in the knowledge graph.

Two distinct concepts must be separated:

1. **Paper-as-a-node ("Bibliography Card"):** One card per published paper (like Zotero entries or Obsidian literature notes).
2. **Cited external result card:** One card per atomic, regime-bounded proposition imported from external literature (e.g., an external no-go theorem, an experimentally measured parameter, or a prior claim being benchmarked or refuted).

## Decision

1. **Reject paper-as-a-node cards permanently.** Bibliographic records belong in Zotero, `.bib` files, and `ground_citation`, not duplicated as container nodes in `knowledge/claims/*.md`. One paper typically supplies multiple unrelated formulas, conventions, and numbers; making the paper itself a node traps facts inside a container, creates star-hub hairballs, and encourages agents to fill the canvas with background reading notes in violation of `docs/canons/UI_UX_CANON.md` (*"A Map, Never a Document Wall"*).
2. **Defer adding a dedicated cited-result node kind (`ClaimKind.REFERENCE` / `LITERATURE`) or an orthogonal `origin` axis for now.** Keep the closed four-kind ontology (`assumption`, `analytic`, `numeric`, `question`) unchanged.
3. **Current pattern for external literature:**
   - Attach contextual or background references as `ArtifactRef(arxiv_id=..., zotero_key=..., label=...)` chips on existing claims after grounding them with `ground_citation`.
   - When an external theorem or assumption is genuinely load-bearing and must be referenced by multiple claims or targeted by edges (`depends_on`, `assumes`, `cites`, `refutes`), represent it as an `assumption` or `analytic` claim (typically at `priority: supporting`, tagged `literature`, never `core`) with explicit `arxiv_id` / `zotero_key` artifacts and convention-translation notes in its statement.

## Consequences

### Benefits
- Keeps the knowledge graph schema, MCP tool contracts, UI templates, and agent prompts small and high-reliability (`pass^k`).
- Prevents LLM agents from turning project maps into bibliography graveyards filled with passing related-work citations.
- Keeps the Knowledge Map focused on the project's own causal spine and internal proof/simulation obligations.

### Accepted limitations and known sharp edges
- **External numerical/experimental benchmarks cannot pass the `numeric` verification gate:** `numeric` claims require a local passing `VerificationReceipt` (`packages/lemmata-cli/src/lemmata_cli/mcp_knowledge.py`, `packages/lemmata-kg/src/lemmata_kg/loop.py`). Recording an external measurement as `numeric` leaves it stuck at `proposed`, which blocks `lens_ready` and causes `frontier.py` to schedule it in `verify_queue` as a local verification obligation. Workaround: record imported experimental parameters as `assumption` rather than `numeric`, and record any local reproduction attempt as a separate internal `numeric` claim.
- **Stripped-context verifier cannot independently inspect external papers:** `run_independent_verifier` (`packages/lemmata-kg/src/lemmata_kg/loop.py`) runs read-only against local workspace files without MCP/Zotero/arXiv access, so `analytic`/`assumption` claims grounded only by `arxiv_id`/`zotero_key` rely on the worker's `ground_citation` check and human review rather than independent paper re-verification.
- **No automatic visual separation between internal and imported verified claims:** A verified `analytic` claim imported from literature shares the same visual styling as a theorem proved locally unless distinguished by title, cluster, or tags.
- **Sparse citation metadata on `ArtifactRef`:** Richer fields (`doi`, `citekey`, equation/table location, verbatim excerpt, convention-translation note) live on `CitationRecord` or prose rather than structured `ArtifactRef` fields.

## Revisit when

Supersede this record and introduce first-class cited-result support if one or more of the following become recurring friction in real projects:

1. Autonomous multi-cycle loops (`lemmata run` / `lemmata step`) repeatedly stall on `lens_ready` or waste verification cycles on external experimental benchmarks or imported theorems.
2. Multi-month projects routinely need graph-level refutation (`our_claim --refutes--> prior_work_claim`), quantitative benchmark comparison across multiple external papers, or shared blast-radius tracking over imported lemmas.
3. Cold-reader audits or human users frequently confuse locally proved/computed results with borrowed literature claims on the Knowledge Map.

### Guardrails if revisited

If a cited-result representation is added later (either as a 5th `ClaimKind` for maximum LLM `pass^k` reliability or as an orthogonal `origin: internal | literature` field preserving `analytic`/`numeric`/`assumption` distinctions), enforce four constraints:

1. **Load-bearing admission only:** Only create a node when an internal claim logically depends on, benchmarks against, replicates, or refutes that specific result; passing citations stay as `ArtifactRef` chips.
2. **Granular grounding:** Require a verified `arxiv_id`/`doi`/`zotero_key` plus exact location (`Eq.`, `Thm.`, `Table`), short verbatim excerpt, and optional translation note against `conventions.yaml`.
3. **Distinct harness mechanics:** Bar external results from `priority: core`, route verification through citation grounding rather than local numerical `VerificationReceipt` checks, and keep `depends_on`/`assumes` staleness-propagating while `cites` remains non-propagating.
4. **Restrained UI treatment:** Follow `docs/canons/UI_UX_CANON.md` — keep color reserved strictly for epistemic status and differentiate external anchors only with a quiet structural cue (e.g., dashed border, subtle `Cited` metadata chip, and map filter toggle).
