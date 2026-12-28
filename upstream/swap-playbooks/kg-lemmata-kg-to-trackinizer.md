# Swap playbook: `knowledge_graph` (`lemmata-kg` to `rekursiv-ai/trackinizer`)

> **Capability:** `knowledge_graph` · **Protocol:** `KnowledgeGraphAdapter` ([`protocols.py`](../../packages/lemmata-core/src/lemmata_core/protocols.py))  
> **Config Key:** `lemmata/config.yaml` (`adapters.knowledge_graph: trackinizer`)  
> **Source Audits:** Borrowed algorithms ([`seshat`](../../docs/study/02-repo-audits/Kdevos12--seshat.md), [`claimgraph`](../../docs/study/02-repo-audits/hotherio--claimgraph.md), [`forest`](../../docs/study/02-repo-audits/mikamikasuki--forest.md), [`lean-atlas`](../../docs/study/02-repo-audits/NyxFoundation--lean-atlas.md)) to [`rekursiv-ai/trackinizer`](../../docs/study/02-repo-audits/rekursiv-ai--trackinizer.md) (`34e8d16`, Apache-2.0)

---

## 1. When to Trigger This Swap

Execute this swap if **any** of the following occurs:

- **Scale & Multi-Agent Concurrency:** A research program grows beyond ~1,000–5,000 claims and multiple concurrent agents need PostgreSQL/`pgvector` transactional locking (`claim_next_issue`), hybrid semantic search, bottom-up log-odds derived confidence, PageRank authority scoring, and `force-graph` spatial-grid `clusterForce` anti-hairball visualization (`/trax/`).
- One or more borrowed algorithm references (`seshat`, `claimgraph`, `forest`, `lean-atlas`) stall and you prefer adopting a full production Apache-2.0 epistemological server rather than extending `lemmata-kg`'s local SQLite projection.

**Important Open-Core Boundary (Verified in Source Audit):**
OSS `rekursiv-ai/trackinizer` ships the complete epistemological DB (`inquiries`, `edges`, `change_log`), `PGliteEngine`/`PostgresEngine`, `AddonManifest` plugin framework, `trax` CLI, and `/trax/` React graph UI. However, its `science_chats`, `visual_canvases` v2, and `gpu_jobs` server handlers reside in rekursiv.ai's private monorepo and are **not** included — keep side-chat, HDF5/LaTeX editing, and Slurm dispatch in `lemmata`.

---

## 2. Boundary & Blast Radius

All harness consumers depend on `KnowledgeGraphAdapter` (`upsert_node`, `add_edge`, `propagate_staleness`, `propose_refactor`, `rebuild_index`):

| Surface | Impact | Notes |
|---|---|---|
| `packages/lemmata-core` | **Zero change** | `KnowledgeGraphAdapter`, `ClaimNode`, `KnowledgeEdge`, `StalenessReport`, `KnowledgePRProposal` stay identical. |
| `packages/lemmata-kg` | **Adapter swap** | Implement `TrackinizerGraphAdapter` wrapping `trackinizer.client.Client` while keeping deterministic export back to `lemmata/claims/*.md`. |
| `packages/lemmata-runs`, `lemmata-verify`, `lemmata-gc`, `lemmata-hpc` | **Zero change** | `lemmata-gc` continues reading active claim `ArtifactRef` entries via `KnowledgeGraphAdapter` and `lemmata/claims/*.md`. |
| `plugins/lemmata` | **Optional UI link** | Either keep `lemmata-mcp` powering the sidebar panel or embed/link `/trax/` for 5,000-node visual exploration. |

---

## 3. Exact Schema Mapping (`ClaimNode` / `KnowledgeEdge` ↔ `trackinizer`)

| `lemmata-core` Type | `trackinizer` Inquiry / Edge Mapping | Notes |
|---|---|---|
| `ClaimKind.QUESTION` | `Issue` | Open research question / investigation target |
| `ClaimKind.ASSUMPTION` | `Belief` (`judgement` mapped from `EpistemicStatus`) | Premises, definitions, regime bounds, and imported external assumptions; store original `ClaimKind`, `regime`, `artifacts`, `conventions_sha256` in 64 KiB `Inquiry.app` JSONB bag (`types/inquiries.py:305-322`) |
| `ClaimKind.ANALYTIC` | `Belief` (`judgement` mapped from `EpistemicStatus`, or `"disproven"` when `status == REFUTED`) | Derivations, theorems, lemmas, and analytical obstructions |
| `ClaimKind.NUMERIC` | `Experiment` / `Belief` (`judgement` mapped from `EpistemicStatus`, or `"disproven"` when `status == REFUTED`) | Simulations, sweeps, and numerical audits backed by `ArtifactRef(run_id, hdf5_path, file)` and passing `VerificationReceipt`s |
| `ArtifactRef(arxiv_id/zotero_key)` | `Paper` (`arXiv:` / `doi:` validated) | Literature stays on `ArtifactRef` chips per ADR `0001` (no dedicated citation node kind) |
| `EdgeKind.DEPENDS_ON` / `ASSUMES` | `requires` | Cascades staleness from parent → dependent |
| `EdgeKind.SUPPORTS` | `proves` or `favors` (`valence = +1.0`) | Feeds `derived_confidence` log-odds fold |
| `EdgeKind.REFUTES` | `proves` (`valence = -1.0`) | Shifts downstream derived confidence immediately |
| `EdgeKind.DERIVED_FROM` / `VISUALIZES` | `produced_by` | Structural provenance link |
| `EdgeKind.SUPERSEDES` | `supersedes` | Native M:N knowledge surgery |
| `EdgeKind.CITES` | `cites_paper` | Cycle-tolerant bibliographic citation |

---

## 4. Step-by-Step Migration Checklist

### Step 1 — Stand Up Local `trackinizer[server]`
```bash
# Zero-PostgreSQL-install start using embedded WASM PGlite (or point at PostgresEngine on a Linux server)
uvx 'trackinizer[server]' --host 127.0.0.1 --port 8765
```
Verify `/trax/` loads on loopback and `trax doctor` passes.

### Step 2. Import Git-tracked `lemmata/claims/*.md`
1. Verify event-chain integrity first (`lemmata-kg` `verify_event_log()`).
2. Read every `ClaimNode` and `KnowledgeEdge` from `lemmata/claims/*.md` (canonical Git truth).
3. Upsert nodes and edges through `TrackinizerGraphAdapter` using `Idempotency-Key` headers (`cascade.py:398-468`) so retries are safely deduplicated.
4. Preserve visual-edit isolation. Never write `layout_x`, `layout_y`, `color`, or `cluster` into `Inquiry` semantic body fields. Let `/trax/` `force-graph` compute layout dynamically or store visual hints strictly outside hashed fields.

### Step 3. Guard against audited `trackinizer` caveats
1. **Staleness subscription caveat (`server/store/cascade.py:541-555`).** `Store._cascade_dependency_changed` only emits alerts when `peer_subscribed` is true. In `TrackinizerGraphAdapter.propagate_staleness()`, either ensure all active claims are subscribed or run an explicit client-side BFS over `requires`, `proves`, and `produced_by` edges and cross-check `affected_manuscript_files` so zero downstream claims are silently missed.
2. **Git portability and zero DB lock-in.** Schedule `trax export` (`Store.export_graph`, `REPEATABLE READ` deterministic PK-ordered JSONL) and mirror changes back to `lemmata/claims/*.md` on Proposed Change approval so Git remains the durable source of truth.
3. **Math rendering gap.** Stock `/trax/` does not render KaTeX equations (`web/src/markdown/Markdown.tsx`). Keep full derivation prose and LaTeX viewing inside VS Code or Acpira while using `/trax/` for graph topology and confidence inspection.

### Step 4. Switch `lemmata/config.yaml`
```yaml
adapters:
  knowledge_graph: trackinizer
```

---

## 5. Verification and rollback

**Verification checklist:**
- [ ] Node count and edge count in `trackinizer` match `lemmata/claims/*.md` 1:1.
- [ ] Refuting an assumption claim (`valence = -1.0`) flags every downstream dependent claim in `propagate_staleness()` and drops `derived_confidence`.
- [ ] Visual-only layout changes trigger zero `dependency_changed` cascades.
- [ ] `trax export` produces deterministic diff-clean snapshots that round-trip cleanly into `ClaimNode` records.
- [ ] `uv run pytest tests/test_kg.py -v` passes against the adapter contract.

**Instant rollback:**
1. Export any new or updated inquiries from `trackinizer` back into `lemmata/claims/*.md` and append to `.lemmata/events.jsonl`.
2. Set `adapters.knowledge_graph: lemmata-kg` in `lemmata/config.yaml`.
3. Call `rebuild_index()` to regenerate `.lemmata/kg.sqlite` directly from `lemmata/claims/*.md`.
