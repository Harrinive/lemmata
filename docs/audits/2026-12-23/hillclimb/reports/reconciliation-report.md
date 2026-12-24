# O5 reconciliation repair — PASS

Base: `58f8896d087c319dc0fe6ce27bd43e54c50681e8`.
Accepted commit: `e19343e88fa1a4a1abeb3d62dcbfe05f7c5db01c`.
Worktree: `/tmp/lemmata-hillclimb.SWoOt5/reconciliation`, branch `codex/hillclimb-reconciliation`.
No integration, merge, push, README, assets, canons, contracts, or user metadata changes. Working tree clean after commit.

## Ownership and behavior

Compared disposable SQLite/full alternate graph state with a small durable observation basis. Chose `.research/claim_observations.json`: existing scientific content digest, status, and normalized existing causal propagation pairs per claim. Canonical Markdown remains authoritative. Missing observation state reports `baseline_only: true` and establishes current observations; it does not claim unknown historical changes were detected. Malformed state fails rather than silently replacing history.

`observation.py` owns reconciliation and intended-postimage acknowledgement. It reuses `_content_sha256`, `_downstream_targets_for_edge`, `_build_downstream_adjacency`, and `_collect_downstream_bfs`. Union prior/current causal edges preserves removed prerequisites; changed causal pairs invalidate downstream endpoints and descendants. Citation and edge-note changes do not alter the causal basis. Refuted/superseded nodes stay retired. Invalidating status transitions follow existing engine semantics.

`KnowledgeGraphEngine.reconcile_claims()` acquires mutation lock, checks pending undo, reconciles, then refreshes cache when affected. Stage A calls it before rebuild and includes observed stale IDs. Public graph/point reads and direct canonical mutation snapshot reads reconcile before returning snapshots, outside active mutation scopes. This prevents an edge mutation from restoring a cached verified status after the prerequisite was externally changed. No observation code acquires history locks or treats SQLite refresh as revision evidence. Order remains mutation lock before history/review locks.

Engine `_write_claim(node, edges)` and `_delete_claim(cid)` acknowledge supplied intended postimages, never reread disk to claim authorship. All engine canonical persistence sites use these wrappers. Prepared undo acknowledges every planned after-file before journal removal, including already-complete retry writes. Pending undo blocks observation. Legacy undo with no observation basis does not manufacture a partial baseline.

Reconciliation replaces only status YAML value spans using parser source locations, preserving human comments, unknown metadata, quoted keys/scalars, flow mappings, delimiters embedded in titles, and prose. It checks raw preimages immediately before status replacement. An ambiguous alias-backed status is refused instead of changing its anchor or rewriting human YAML.

## Evidence

Frozen original four cases at exact base: 2 failed / 4; after repair 0 failed / 4.
Initial expanded suite at exact base: 6 failed / 9; after first repair 0 failed / 9.
Existing ownership/recovery/storage/KG/curator controls: 73 passed.
Final expanded combined gate: **0 failed / 122**, including 19 observation cases and existing prepared undo/recovery, ownership, storage, curator, KG, and Workbench controls.

Additional implementation-discovered regressions were frozen before their fixes: YAML title delimiter (1 failure), externally refuted prerequisite (1 failure), mutation reading a node before reconciliation then restoring verified (1 failure), quoted status key / flow YAML (2 failures). All pass in final gate. Observation-failure retry expectation was explicitly refined when invalidating status tracking was added: expected changed IDs are A/B/C, because failed basis persistence conservatively re-observes the already-completed stale status patches, while retaining A's original external revision. No safety/status expectation was relaxed.

Final command:

```sh
uv run --offline python -m pytest tests/test_claim_observations.py tests/test_recovery_continuation.py tests/test_audit_recovery_regressions.py tests/test_audit_ownership_regressions.py tests/test_kg_storage_workflow.py tests/test_kg.py tests/test_curator.py tests/test_workbench_phase1.py
```

`uv run --offline ruff check` passed the four changed files; `git diff --check` passed. Imports were explicitly asserted within this worktree; `reconciliation-imports.txt` records resolved engine/observation/curator paths. Tests use pytest temporary directories, and graph fixtures explicitly assert the temporary workspace boundary.

Logs under `/tmp/lemmata-hillclimb.SWoOt5/`:
- `reconciliation-before.txt`, `reconciliation-expanded-before.txt`, `reconciliation-after.txt`
- `reconciliation-controls.txt`, `reconciliation-final-tests.txt`
- `reconciliation-frontmatter-before.txt`, `reconciliation-status-before.txt`, `reconciliation-read-before.txt`, `reconciliation-yaml-before.txt`
- `reconciliation-imports.txt`, `reconciliation-consistency.txt`

Controls include actual Stage A direct edits, restart, removed prerequisites and causal edge removal, forward support/reverse dependency direction, layout/citation immunity, retired statuses, engine update+undo, pending undo block/restart, intended-write concurrent editor save, observation persistence failure/retry, human Markdown preservation, literal solver changes preserving logic pins, structural solver and convention drift (existing curator test).

## Limits / integration requirements

- Filesystem writes are per-file atomic replacements, not a filesystem-wide transaction or atomic compare-and-swap with arbitrary editors. An editor save after the last raw comparison remains a race; intended postimage recording cannot absorb it by rereading disk, and subsequent observations compare the supplied intended revision.
- Ordinary engine write followed by observation persistence interruption can conservatively appear as drift on the next pass. Prepared undo blocks until recovery; no claim of all ordinary engine mutations being journaled is made.
- Observation failures retain the prior basis and may leave already-applied stale statuses; retry is conservative and idempotent in scientific outcome. They do not overwrite the changed scientific content.
- Missing local observation history (fresh clone/deleted sidecar) cannot establish historical drift. It establishes an explicit baseline rather than staling every claim.
- Alias-backed status scalars whose YAML marks point at another key fail with an actionable message; no destructive rewrite fallback.
- O4 future pending batch journal integration must extend the shared pending-operation guard before reconciliation/reads, and acknowledge every intended prepared postimage before clearing the journal. Sent exact interfaces to `/root/fix_batch_recovery`; that branch is independent and not merged here.
- Source/config freshness continues using existing explicit convention and literal-normalized logic pins; this repair introduces no new fingerprint ontology or blanket constant-change claim.
- Fresh review and integration remain the lead's separate round. No performance claim or full-project test claim is made beyond the named 122-case gate.
