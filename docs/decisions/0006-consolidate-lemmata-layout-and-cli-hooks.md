# 0006: Consolidate workspace layout under `lemmata/` and `.lemmata/` and move hooks to CLI

- **Status:** Accepted (extended with tracked `lemmata/notes/` Lab Notes by [0009](0009-agent-workflow-role-separation-and-prompt-design.md))
- **Date:** `2026-12-28`

## Context

Earlier Lemmata workspaces spread project metadata, research state, and helper scripts across eleven top-level paths (`lemmata.yaml`, `conventions.yaml`, `knowledge/`, `runs/runs.jsonl`, `runs/figures.jsonl`, `contracts/`, `.research/`, `.lemmata/views/`, `hooks/`, `.agents/hooks.json`, and `AGENTS.md`). That layout caused four recurring problems in real physics repositories.

1. **Top-level clutter and split ownership.** Researchers who already had code, scripts, and papers in a Git repository saw seven new top-level files and directories after running `lemmata init`. Local caches lived in `.research/` while UI-pinned views lived in `.lemmata/views/`, even though pinned views are reusable YAML specs meant to be shared in Git.
2. **Missing verification evidence on fresh clones.** `PhysicsVerificationGate` wrote every receipt to gitignored `.research/receipts/`. Fresh Git clones kept tracked numeric claims under `knowledge/claims/*.md` but lost the signed receipts referenced by those claims. Tracking every scratch or failed check attempt would instead add noisy JSON churn to Git.
3. **Drifting vendored hook scripts.** `lemmata init` copied five Python scripts into each repository's `hooks/` folder. Security fixes and parser bug fixes in Lemmata never propagated to existing workspaces, and every project carried duplicated boilerplate scripts in Git.
4. **Clobbered user-owned agent files.** `lemmata init` wrote `AGENTS.md` and `.agents/hooks.json` into the project root. Those files belong to the researcher and their coding agent, not to Lemmata.

## Decision

We supersede the path layout in [ADR 0002](0002-keep-claims-in-git-move-events-to-research.md) while keeping its claim storage, `file_lock` event serialization, omitted visual defaults, `curated_by` ownership, and batched undo rules. We adopt four coordinated changes.

### 1. Consolidate tracked state under `lemmata/` and local state under `.lemmata/`

All Git-tracked Lemmata project files move under one `lemmata/` directory, and all gitignored disposable or machine-local state moves under `.lemmata/`.

| Directory | Git status | Contents |
|---|---|---|
| `lemmata/` | Tracked | `config.yaml` (schema version 2), `conventions.yaml`, `BACKTRACKS.md`, `runs.jsonl`, `figures.jsonl`, `claims/*.md`, `lenses/*.yaml`, `receipts/*.json`, `views/*.yaml`, and `contracts/` |
| `.lemmata/` | Gitignored | `runs.sqlite`, `kg.sqlite`, `events.jsonl`, `change_history.json`, `kg_curator_state.json`, `proposals/`, `receipts/`, `progress/`, `run-metrics/`, `run-stdout/`, `thumbs/`, `trash/`, `briefs/`, `cleanup_plans/`, `cluster_jobs.json`, `cluster_leases.json`, `cluster_admission.json`, `hpc_circuit.json`, `activity.json`, `active_sessions.json`, `session_watermarks.json`, and advisory `.lock` files |

Pinned Tier 2 study views move out of `.lemmata/views/` into tracked `lemmata/views/*.yaml` so saved views travel with the repository and are not ignored by `.lemmata/`. `service_inspectors.py` continues reading `studies/views/` alongside `lemmata/views/`. Simulation outputs remain in `runs/`, and `notebooks/`, `paper/`, and `inspectors/` stay at the project root.

`LayoutPaths` in `packages/lemmata-core/src/lemmata_core/config.py` enforces canonical runtime paths and rejects overrides of those fields in `lemmata/config.yaml` before reading or writing research data. `paper_dir`, `notebooks_dir`, and `contracts_dir` remain configurable metadata.

For shared collaborator or Overleaf repositories where teammates do not want Lemmata metadata in Git, add one line to `.git/info/exclude`:

```text
lemmata/
```

### 2. Split local scratch receipts from tracked claim-attached receipts

`PhysicsVerificationGate` (`verify_physics`) writes every verification attempt, whether passing or failing, to gitignored `.lemmata/receipts/<receipt_id>.json`. When a passing, tamper-valid receipt is attached to a claim, `promote_receipt_to_tracked()` in `packages/lemmata-core/src/lemmata_core/models.py` atomically copies that receipt into tracked `lemmata/receipts/<receipt_id>.json`.

`load_workspace_receipts()` loads tamper-verified receipts from both `lemmata/receipts/` and `.lemmata/receipts/` and drops any receipt ID whose digests conflict across locations. Because selection checks all loaded receipts for the same run and contract, a newer local failure in `.lemmata/receipts/` still blocks an older tracked pass in `lemmata/receipts/`, while a fresh Git clone retains the passing receipts attached to tracked claims.

### 3. Replace vendored `hooks/` with packaged modules, CLI commands, and a plugin dispatcher

We delete the top-level `hooks/` directory from the repository, wheel bundles, and `lemmata init`. All hook logic lives in `packages/lemmata-core/src/lemmata_core/hooks/` (`preflight_backtracks.py`, `before_edit.py`, `guard_binaries.py`, `check_conventions.py`), and live run tracking lives in `packages/lemmata-runs/src/lemmata_runs/track_run.py`.

Users and external agent hosts invoke these tools through two CLI entry points in `packages/lemmata-cli/src/lemmata_cli/main.py`:

- `lemmata track` wraps local simulation scripts with live progress updates in `.lemmata/progress/`, artifact discovery, `METRICS_JSON:` capture into `.lemmata/run-metrics/`, optional stdout capture into `.lemmata/run-stdout/`, and `RunCard` logging into `.lemmata/runs.sqlite` and `lemmata/runs.jsonl`.
- `lemmata hook <before-prompt|before-edit|after-turn|guard-binaries|check-conventions>` runs the corresponding packaged stdlib hook directly.

Inside Acpira, `plugins/lemmata/plugin.json` wires `beforeEdit` and `afterTurn` to `plugins/lemmata/run_hook.py`. That pure-stdlib dispatcher loads `lemmata_core/hooks/*.py` directly without importing heavy package dependencies and falls back fail-closed to `plugins/lemmata/guard_hook.py` if `before_edit.py` cannot be located.

### 4. Stop creating or modifying user-owned `AGENTS.md` and `.agents/hooks.json`

`lemmata init` no longer creates or modifies `AGENTS.md`, `.agents/hooks.json`, or `hooks/`. In Acpira, project guidance loads from `plugins/lemmata/prompts/physics_context.md` and hooks run from `plugins/lemmata/plugin.json`. Outside Acpira, researchers keep full ownership of their own agent instruction files and can opt in to calling `lemmata hook` from their client configuration or relying on `lemmata-mcp`.

### Rejected alternatives

- **Keep `.research/` and add `.lemmata/` beside it.** Running two hidden directories splits local state with no clear boundary and forces users to maintain two `.gitignore` entries.
- **Track all receipts in `lemmata/receipts/`.** Committing exploratory and failed check attempts reintroduces outer Git churn similar to the tracked event log retired in ADR 0002.
- **Continue vendoring `hooks/` and add a `lemmata upgrade-hooks` command.** Copying Python scripts into every workspace duplicates packaged code and leaves unupgraded repositories vulnerable to stale binary or convention guards.
- **Append a Lemmata section into existing `AGENTS.md` files.** Editing user-owned instruction files creates merge conflicts and surprises researchers who manage agent prompts across teams.

## Consequences

### Benefits

- A new workspace adds only two Lemmata directories at the repository root (`lemmata/` tracked and `.lemmata/` gitignored), plus standard project files (`pyproject.toml`, `.gitignore`, `runs/`, `notebooks/`).
- Pinned study views in `lemmata/views/` and claim-attached passing receipts in `lemmata/receipts/` survive Git clones and code review without committing failed check runs or SQLite caches.
- Bug fixes to binary guards, convention checks, backtrack matching, and run tracking ship automatically with `lemmata update` instead of waiting for per-project script updates.
- Researchers' `AGENTS.md` and `.agents/hooks.json` files stay untouched by `lemmata init`.

### Accepted trade-offs

- Existing repositories initialized under the pre-0006 layout (`lemmata.yaml`, `conventions.yaml`, `knowledge/`, `.research/`, `.lemmata/views/`, `hooks/`) are not migrated automatically and must move files to `lemmata/` and `.lemmata/` manually or reinitialize.
- Standalone coding agents outside Acpira do not get automatic hook execution out of the box unless the researcher wires `lemmata hook` commands into their agent host configuration.
- `lemmata/receipts/` adds one tracked JSON file per passing verification receipt attached to a claim.

## Revisit when

Supersede this record if real workspace usage meets any of the following conditions:

1. **Automated workspace migration is needed.** A large base of pre-0006 workspaces needs a one-shot `lemmata migrate` command rather than manual file moves.
2. **Standalone clients standardize a cross-agent hook config.** Antigravity, Claude Code, Codex, Cursor, and OpenCode converge on one user-safe declarative hook registration format that supports non-destructive opt-in wiring like `lemmata mcp-install`.
3. **Tracked receipt volume slows Git operations.** Workspaces accumulate thousands of promoted receipts in `lemmata/receipts/` and need garbage collection of receipts whose parent claims were archived or deleted.

### Guardrails if revisited

- Keep tracked semantic state (`lemmata/`) strictly separated from disposable caches and machine-local runtime files (`.lemmata/`).
- Never overwrite or modify an existing user-owned `AGENTS.md` or `.agents/hooks.json` without an explicit opt-in CLI flag.
- Keep `load_workspace_receipts()` reading both tracked and local receipt directories so newer local failures always block older tracked passes.
