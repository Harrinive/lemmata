# Goal

Preserve human edits and coherent ownership across proposal approval, undo, automated updates, and curator state while retaining canonical Markdown and ADR 0002 local recovery.

Status: ISSUES. Scoped O1/O2/O7 and the missing-claim portion of O3 are repaired and tested. O3 write races, O4, O5, and O6 remain for a fresh worker. No pushes.

Base: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`.
Final: `3b0ccdf41ed0cedaa83974192dd9ca2c1386287e`.
Worktree: `/tmp/lemmata-hillclimb.SWoOt5/ownership`.

Accepted commits, in order:

- `e357810f60d00b918794b9a156c92c4f4a15a645` records ownership preimages alongside undo Markdown and restores those preimages rather than laundering restored text into automated ownership.
- `f9dd31d95ff069b9eb742934f628041fe53728ae` binds proposals to preview revisions, includes the revision in proposal identity, marks stale proposals in Workbench listings, and refuses stale acceptance while retaining the proposal.
- `b3acd8663c1a98593dabb9e544bb8ca1c1c604fb` merges changed ownership entries against their loaded values under the same sidecar lock as MCP; Stage C reloads ownership before making decisions.
- `2fc895485cae3e18493ea18be8cd68bfb7de67da` verifies conservative legacy undo and undo-of-undo, clears scoped ownership state, and removes an unused restore argument.
- `3b0ccdf41ed0cedaa83974192dd9ca2c1386287e` returns a concurrency conflict for an expected revision whose claim no longer exists, preserving normal new-claim creation.

# Design and context

Canonical Markdown owns claim/edge content. Local change history owns restoration preimages, including ownership evidence. Proposal JSON owns the reviewed graph revision. Curator state tracks a private loaded watermark baseline so save computes only intended entry deltas and compares against current entries.

Compared a broad persistence transaction rewrite with extending these existing domain records. Chose the latter for these independently testable repairs. Ordinary update_node proposals depend on their target Markdown including outgoing edges. Structural operations conservatively depend on the graph, since they may discover new incoming neighbors. This conservative fallback is explicit in code. A fresh preview creates a distinct proposal ID.

Read ADR 0002, audited ownership report and both probes, engine history/proposal/graph-snapshot paths, MCP mutation flow, curator state load/save/apply callers, shared Workbench proposal listing, storage/graph/curator/Workbench tests. Principles read and applied: Laziness Protocol kept ownership in existing records; Test Behavior, Not Implementation drove observable routing/content/conflict tests; Architect compared two state ownership shapes before edits. No contracts, canons, README, user metadata, or audit baseline artifacts changed.

# Verification

Isolated environment created with `uv sync --group dev`. Verified imports resolve to:

- `/private/tmp/lemmata-hillclimb.SWoOt5/ownership/packages/lemmata-kg/src/lemmata_kg/engine.py`
- `/private/tmp/lemmata-hillclimb.SWoOt5/ownership/packages/lemmata-cli/src/lemmata_cli/mcp_knowledge.py`

Frozen new behavior cases live in `tests/test_audit_ownership_regressions.py`. Final 15-case file was replayed against packages extracted with `git archive 001cd0d0bab511c0eea595f4ef8fe72e0560c6dc packages`, adding their src directories before imports and asserting module locations under the temporary baseline tree. Baseline: 10 failed, 5 passed. Final: 0 failed, 15 passed. The baseline tree was removed after measurement.

Incremental measurements before fixes: O2 1 failed/2 cases; O1 3 failed/4 cases; O7 3 failed/3 added cases (normal saves also covered by passing existing curator/storage controls); missing-claim O3 2 failed/3 cases. Later legacy/undo-of-undo controls were checked against exact base as part of the final frozen file.

Final command:

`uv run python -m pytest tests/test_audit_ownership_regressions.py tests/test_kg_storage_workflow.py tests/test_kg.py tests/test_curator.py tests/test_workbench_phase1.py`

Result: 75 passed. These include clean automated undo, human-edited undo, legacy missing ownership evidence, undo-of-undo, clean proposal acceptance, stale text/edges/new neighbor, unrelated update_node control, same-ID/disjoint/skipped watermark saves, deletion and undo-created absence, and normal creation.

`uv run ruff check` on changed implementation files and new regression file passed. `git diff --check` passed. Project-wide symbol consistency search recorded in `ownership-consistency.txt`.

Intentional existing expectation change: `test_propose_and_apply_rebuild_sqlite_index_and_support_non_destructive_aliases` previously replayed an approval after a human appended another note. It now asserts stale refusal, regenerates a preview, then checks both notes survive accepted application. No frozen defect expectation was relaxed.

Evidence:

- `/tmp/lemmata-hillclimb.SWoOt5/ownership-baseline.txt`
- `/tmp/lemmata-hillclimb.SWoOt5/ownership-final-tests.txt`
- `/tmp/lemmata-hillclimb.SWoOt5/ownership-consistency.txt`

# Remaining issues and next targets

- O1/O3: proposal validation repeats immediately before mutation, but no shared transaction boundary or file compare-and-swap is introduced. External-editor changes after the final check can still race writes. The audited injection ordering needs dedicated boundary work. No claim that advisory locks solve uncooperative editor races.
- O1: structural proposal guard invalidates on unrelated graph changes; ordinary update_node proposals remain local. Legacy proposals lacking revision evidence require regeneration. Stale listings show a conflict and preserve the old reviewed diff; generating a new proposal is necessary to obtain a new diff/approval.
- O3: missing expected revisions are repaired only through the shared MCP claim helper. Batch schemas still lack declared version fields. Fresh-version write races remain.
- O4: deterministic all-member preflight and coherent batch persistence/recovery not implemented. Late invalid members and write faults remain baseline defects.
- O5: direct Markdown changes still do not propagate dependency staleness. Reconciliation against prior revisions remains untouched.
- O6: interrupted multi-file undo still needs a durable prepared record and recovery across claim/history/event/cache boundaries.
- O7: watermark delta merge protects newer sidecar entries, but it does not make curator claim writes atomic with their ownership checks. Other curator metadata fields still use the existing full snapshot save semantics. Fault interruption and arbitrary process interleavings were not simulated in this unit.
- O2: delete-neighbor merge semantics remain unchanged and existing storage tests pass; dedicated edge-removal undo ownership and late interleaved undo/save tests remain useful review targets.

Trust worker owns review-cycle lifecycle/upsert hooks and loop enforcement in separate engine regions; this branch does not implement or claim those guarantees. Lead should integrate and review independently.
