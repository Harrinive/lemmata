# 0002: Keep claims in Git and move events to `.research/events.jsonl`

- **Status:** Superseded by 0006
- **Date:** `2026-12-23`

## Context

Lemmata stores atomic physics claims in `knowledge/claims/*.md` and previously tracked the append-only audit log in `knowledge/events.jsonl`. Measuring real workspaces in `evals/runs/` and auditing the knowledge graph write paths exposed four concrete sources of outer Git noise and update friction.

1. **Tracked event log churn and broken merges.** Across 20 to 87 claims in `evals/runs/`, `knowledge/events.jsonl` grew to 21 KB through 109 KB of unreadable hash-chained JSON lines, ranging from 21,282 bytes across 20 claims in `kg_flux_r1_contender_x_v2` to 112,052 bytes across 51 claims in `kg_flux_r2_agy`. Non-claim actions such as proposal dismissals dirtied outer Git. Linear `seq` and `prev_hash` links also fail `MarkdownClaimStore.verify_chain()` after cross-branch Git merges, and `MarkdownClaimStore.append_event()` wrote without a file lock, creating a concurrent append race.
2. **Unset canvas metadata in every claim file.** `render_claim_markdown()` wrote `layout_x: null`, `layout_y: null`, `color: null`, and `pinned_layout: false` on every claim even though freeform canvas dragging is disabled (`nodesDraggable={false}` in `vscode-extension/webview/src/components/KnowledgeMapView.tsx`).
3. **Broken draft ownership and uneven protection.** Interactive agents are meant to update unverified draft claims directly, with chat intent and one-click UI Revert backed by `.research/change_history.json`. However, `record_claim` and `record_claims_batch` left `curated_by=None`. Because `is_claim_protected()` allowed direct edits only when `curated_by == "curator"`, follow-up edits to agent-created `proposed` claims diverted into stray Knowledge PR proposals, reaching 13 pending proposals in the 51-claim `kg_flux_r2_agy` eval run. At the same time, background curator `new_edges` skipped `is_claim_protected()`.
4. **Undo cap overflow and narrow conflict checks.** `record_claims_batch` did not wrap its mutations in one change scope, so a single multi-claim corpus import could overflow `_MAX_CHANGE_HISTORY_ENTRIES = 100` in `.research/change_history.json`. In addition, `revert_change()` lacked post-edit hash conflict checks before restoring files, and `check_claim_concurrency()` did not inspect `restored_nodes`, `deleted_nodes`, `modified_neighbors`, or `claim_ids` event payloads.

We evaluated five storage and versioning options before choosing Option 1:

| Option | Storage model | Outer Git noise | Diffs and collaboration | Implementation risk | Verdict |
|---|---|---|---|---|---|
| 0. Unchanged | Track `knowledge/claims/*.md` and `knowledge/events.jsonl` as before | High (21 KB to 109 KB event churn plus null layout lines) | Broken `verify_chain()` on branch merges and stray draft PRs | Low | Rejected |
| 1. Clean tracked claims | Keep `knowledge/claims/*.md` in outer Git, move events to `.research/events.jsonl`, omit null layout keys, and model automated ownership | Low (semantic diffs on claim files only) | Standard Git diffs, blame, and clean per-claim merges | Low | Accepted |
| 2. Gitignore `knowledge/` | Keep per-claim Markdown on disk and ignore `knowledge/` in outer Git | None in outer Git | Loses shared Git history and code-to-claim review by default | Low | Deferred (local exclude supported) |
| 3. Separate Git repository | Track `knowledge/` in bare `GIT_DIR=.research/kg.git` | None in outer Git | Separate history from code with no native outer PR review | High (subprocess overhead and lock races) | Rejected |
| 4. Single monolithic file | Combine all claims into one tracked graph file | High (150 KB to 280 KB diffs per edit) | Frequent branch merge conflicts and bloated agent reads | High (large rewrite) | Rejected |

## Decision

We adopt Option 1 and establish the following storage, ownership, and undo rules:

1. **Keep canonical knowledge files in outer Git.** Keep per-claim Markdown (`knowledge/claims/*.md`), `knowledge/BACKTRACKS.md`, and `knowledge/lenses/*.yaml` tracked in the workspace Git repository.
2. **Move the hash-chained event log to `.research/events.jsonl`.** Store the append-only event log under gitignored `.research/events.jsonl`, serialize appends with `file_lock`, and run an idempotent one-time migration from `knowledge/events.jsonl` when an existing workspace still holds the legacy file.
3. **Omit unset or default visual fields on write.** Stop emitting unset or default canvas fields (`layout_x`, `layout_y`, `color`, `pinned_layout`, `cluster`) in `render_claim_markdown()` while continuing to parse them in `parse_claim_markdown()` on read. Do not add `.research/layout.json` while canvas dragging remains disabled (`nodesDraggable={false}`).
4. **Model automated claim ownership explicitly and keep direct draft updates.** Set `curated_by` in `{"curator", "agent"}` on automated writes and track `semantic_sha256` watermarks in `.research/kg_curator_state.json`. Interactive agents and the background curator update their own unverified draft claims directly. Claims that are `verified`, `user_locked`, hand-authored (`curated_by` unset, `"human"`, or `"researcher"`), or human-edited with a drifted `semantic_sha256` stay protected behind Knowledge PR proposals across both MCP tools and background curator `new_edges`. Do not add a global proposal-only curator mode.
5. **Harden batch undo, revert conflict checks, and concurrency coverage.** Wrap `record_claims_batch` in one `change_batch` undo entry so a corpus import consumes one slot in `.research/change_history.json`. Record `after_hashes` on change entries, check them in `revert_change()` before restoring files unless `force=True` is passed, and synchronize watermarks after a revert. Extend `check_claim_concurrency()` to cover `restored_nodes`, `deleted_nodes`, `modified_neighbors`, and `claim_ids` in event payloads.
6. **Support shared repositories with `.git/info/exclude`.** When attaching Lemmata to a shared collaborator or Overleaf repository where teammates do not want knowledge graph files or run logs committed, exclude them locally without changing shared `.gitignore` by adding two lines to `.git/info/exclude`:

```text
knowledge/
runs/*.jsonl
```

### Rejected alternatives

- **Option 3 (separate Git repository via `GIT_DIR=.research/kg.git`).** Running Git subprocesses on every write adds latency and risks `.git/index.lock` races across concurrent MCP calls, background curation, and UI actions. A separate repository also cannot replace `.research/change_history.json`, which still owns actor attribution, unseen-change state, and graph-aware edge cleanup on revert.
- **Option 4 (single monolithic tracked graph file).** Collapsing all claims into one tracked file requires a large rewrite, produces 150 KB to 280 KB diffs on routine edits, triggers frequent branch merge conflicts, and inflates agent context whenever one claim changes.
- **Global proposal-only curator mode.** Diverting every draft creation or update through Knowledge PR triage slows down interactive work, fills review queues with exploratory drafts, and duplicates the one-click Revert safety net already provided by `.research/change_history.json`.

## Consequences

### Benefits

- Outer Git diffs stop carrying 21 KB to 109 KB of hash-chained event churn, proposal-dismissal noise, and four to five unset layout lines per claim.
- Cross-branch Git merges no longer break `verify_chain()`, and `file_lock` removes the concurrent append race on `.research/events.jsonl`.
- Interactive agents refine their own `proposed` drafts in place without spawning stray Knowledge PR proposals, while `verified`, `user_locked`, hand-authored, and human-edited claims stay protected across both MCP tools and background curator `new_edges`.
- Multi-claim batch imports undo cleanly as one entry, and `revert_change()` refuses to overwrite post-edit changes silently.

### Accepted trade-offs

- Direct agent and curator claim edits under `knowledge/claims/*.md` and run logs under `runs/*.jsonl` still appear in outer `git status` unless excluded via `.git/info/exclude`.
- Local undo history in `.research/change_history.json` and event logs in `.research/events.jsonl` remain single-machine state rather than Git-synced artifacts.
- Existing repositories that already committed `knowledge/events.jsonl` must run `git rm knowledge/events.jsonl` once after migration to drop the legacy file from Git tracking.

## Revisit when

Supersede this record if real workspace usage meets one or more of the following conditions:

1. **Default gitignored `knowledge/` (Option 2).** Shared collaborator or Overleaf repository friction dominates typical usage and researchers repeatedly ask `lemmata init` to keep `knowledge/` out of outer Git by default.
2. **Plumbing-only bare `GIT_DIR=.research/kg.git` (Option 3).** Private remote knowledge graph synchronization decoupled from the main code repository, or whole-graph time-travel scrubbing across hundreds of historical states, becomes a priority.
3. **Sidecar `.research/layout.json`.** Freeform canvas node dragging is enabled (`nodesDraggable={true}`) and frequent coordinate saves start polluting claim diffs.

### Guardrails if revisited

- **Plumbing-only bare repository.** If adopting `GIT_DIR=.research/kg.git`, use serialized Git plumbing commands (`hash-object`, `mktree`, `commit-tree`, `update-ref`) under `file_lock` with no working-tree index, so `.git/index.lock` races cannot occur, and preserve graph-aware edge cleanup on revert.
- **Default gitignored knowledge directory.** If defaulting `knowledge/` to gitignored, keep per-claim Markdown files intact on disk so external editors, search tools, and optional manual Git tracking continue to work unchanged.
- **Separate canvas layout sidecar.** If adding `.research/layout.json`, keep `semantic_sha256` independent of visual coordinates and never write null layout defaults back into claim Markdown frontmatter.
