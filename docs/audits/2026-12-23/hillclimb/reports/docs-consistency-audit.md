# Final Documentation, Reference, and Issue-Register Consistency Audit

- **Verdict:** `ISSUES` (targeted tracked-doc contradictions/omissions to fix in closure; zero protected-path violations; zero comment/docstring hygiene defects in `54e487a..657e8de`)
- **Audited commit:** `657e8de65363653179dce9930468a69a70b48141` (`codex/package-audit-hillclimb`)
- **Baseline:** `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`
- **Repository:** `/Users/harry/Documents/Programs/Auto Research` (read-only audit; zero tracked or `docs/audits/` edits made)

---

## 1. Protected Paths Verification

Verified with `git diff 001cd0d..657e8de -- README.md docs/assets/ contracts/`:

- `README.md`: **0 lines changed** (deferred presentation work preserved)
- `docs/assets/`: **0 lines changed** (deferred promotional images preserved)
- `contracts/`: **0 lines changed** (immutable verification contracts preserved)
- `docs/canons/`: **0 lines changed** (immutable canons preserved; `HARNESS_CANON.md`, `KG_ORG_CANON.md`, `UI_UX_CANON.md` contain no breakage requiring edits)
- `docs/decisions/`: **0 lines changed** (append-only ADRs `0001`–`0003` remain consistent with binding decision #4)

---

## 2. Tracked Documentation Contradictions and Gaps to Fix in Closure

All maintained non-README tracked `.md` files (`ARCHITECTURE.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `ROADMAP.md`, `SECURITY.md`, `docs/install-agent.md`, `docs/research-loop.md`, `docs/verification-review.md`, `docs/decisions/*`, `docs/canons/*`, `evals/README.md`, `plugins/lemmata/prompts/physics_context.md`, `plugins/lemmata/skills/lemmata/SKILL.md`, `templates/AGENTS.md`, `tests/COVERAGE.md`, `upstream/swap-playbooks/*.md`, `vscode-extension/README.md`) were inspected against `657e8de`.

### Required closure fixes (contradictions / concrete omissions)

1. **`ARCHITECTURE.md:45` — Stale "cluster guidance" wording contradicts enforced admission (`AG-03`)**
   - **Current text:**
     > `...under selected local deadlines and retry/attempt caps (--max-cycles, --max-probe-steps, --max-wall-seconds, --cycle-timeout-seconds, --max-consecutive-failures); cluster guidance and independently submitted jobs have a separate lifecycle (see [terminal loop boundaries](docs/research-loop.md)), writing exploration summaries under .research/briefs/.`
   - **Why it is wrong:** At `657e8de`, `--max-cluster-jobs` is no longer guidance-only; it is a persisted supervisor-owned admission policy enforced atomically across cooperating adapters (`lemmata_core/admission.py`, `lemmata_hpc/submissions.py`, `docs/research-loop.md:13`).
   - **Minimal exact correction:** Replace `cluster guidance and independently submitted jobs` with `managed cluster admission (--max-cluster-jobs) and independently submitted jobs`.

2. **`docs/install-agent.md:38-51` — Step 2 does not distinguish published PyPI (`0.4.0`) from unreleased `main` features/repairs**
   - **Current text:**
     > `Install the published PyPI package as a global uv tool (no git clone required):`
     > `uv tool install --upgrade lemmata`
     > `If PyPI is unreachable in the current environment, fall back to GitHub:`
     > `uv tool install --upgrade git+https://github.com/Harrinive/lemmata.git`
   - **Why it is wrong:** Binding decision #2 requires explicit installation/version expectations when development docs cover unreleased `main` behavior, and `hillclimb-report.md:10` asserts `"Published-release installation and current-development installation are distinguished."` Lines 142–186 of `docs/install-agent.md` document post-`0.4.0` development behavior (scope enforcement, runtime path restrictions, uv ownership verification, fresh-interpreter handoff, upstream offline states), while Step 2 frames the GitHub install only as an unreachable-PyPI fallback.
   - **Minimal exact correction:** Clarify in Step 2 that `uv tool install --upgrade lemmata` installs the latest published PyPI release (currently `0.4.0`), whereas installing unreleased `main` features and maintenance behavior documented in this guide (or falling back when PyPI is unreachable) requires `uv tool install --upgrade git+https://github.com/Harrinive/lemmata.git` (or `uv sync` from a local checkout).

3. **`tests/COVERAGE.md:42, 46, 48` — Maintained test table omits three new regression test modules added in `001cd0d..657e8de`**
   - **Current text:**
     - Line 42 (`Proposal, undo, and interrupted batch recovery`): `test_audit_recovery_regressions.py`, `test_recovery_continuation.py`, `test_batch_recovery.py`, `test_review_batch_lifecycle.py`
     - Line 46 (`Installation, activation, and upstream status`): `test_audit_installation_regressions.py`, `test_cli.py`, `test_telemetry.py`, `test_lifecycle.py`, `test_upstream.py`
     - Line 48 (`Cleanup and cluster integration`): `test_audit_infrastructure_regressions.py`, `test_gc.py`, `test_hpc.py`, `test_hpc_lifecycle_regressions.py`, `test_hpc_submission_regressions.py`, `test_hpc_publish_recovery.py`, `test_hpc_scope_handoff.py`
   - **Why it is wrong:** Three newly added regression suites in `001cd0d..657e8de` are missing from the maintained mapping:
     - `test_proposal_raw_preview.py` (added in `b7a03ca`, O3 raw preimage previews)
     - `test_lifecycle_ownership.py` (added in `7dc30c5`, A4 active uv ownership & fresh-interpreter handoff)
     - `test_hpc_operation_review.py` (added in `ba5c49f` / `57c58b5`, Infra-3/4/AG-03 manifest preflight/persisted snapshots & live queue precedence)
   - **Minimal exact correction:** Add `test_proposal_raw_preview.py` to line 42, `test_lifecycle_ownership.py` to line 46, and `test_hpc_operation_review.py` to line 48. (Optionally note in `## Changelog` at line 475 that entries below `## Historical coverage inventory` / `## Changelog` stop at pre-audit baseline `305 passed, 2 skipped` and refer to the validation report for integrated counts.)

### Minor consistency alignments recommended in the same closure pass

4. **`ARCHITECTURE.md:63` — Incomplete bundled wheel asset list (`A5`)**
   - **Current text:**
     > `...bundling all eight lemmata_* packages and runtime assets (templates/, hooks/, plugins/lemmata/, stack.yaml, scripts/h5grove_server.py, upstream/registry.yaml, upstream/status.json).`
   - **Reality at `657e8de`:** `packages/lemmata-upstream/hatch_build.py:8-13` and root `hatch_build.py` also bundle `upstream/swap-playbooks/` and `docs/study/02-repo-audits/_scores_index.json` (added in `a28f555`).
   - **Minimal exact correction:** Append `, upstream/swap-playbooks/, docs/study/02-repo-audits/_scores_index.json` inside the parenthetical list.

5. **`CONTRIBUTING.md:27-36, 67` — Local verification and release summary lag `.github/workflows/ci.yml` and `.github/workflows/release.yml` (`21ec502`)**
   - **Current text:**
     - Lines 27–35 omit the browser regression commands now gated in `.github/workflows/ci.yml:64-71`.
     - Line 67 says: `The workflow runs scripts/check_release_readiness.py --verify-wheels, builds the unified Python wheel/sdist and lemmata-<version>.vsix...`
   - **Reality at `657e8de`:** `.github/workflows/ci.yml` runs `uv run python tests/browser_data_regressions.py`, `uv run python tests/browser_data_followup.py`, and `uv run python -m evals.ui_hillclimb --fixture fluxonium` / `transmon` on frontend changes. `.github/workflows/release.yml:54-75` runs `npm ci`, `typecheck`, `build`, and `git diff --exit-code` before `scripts/check_release_readiness.py --verify-wheels`, then packages Python and VSIX from those verified bundles.
   - **Minimal exact correction:** Add the browser regression commands to the frontend verification block in `CONTRIBUTING.md:27-36`, and update line 67 to reflect frontend build/bundle verification before `--verify-wheels`.

6. **`SECURITY.md:11, 16` — Bullet count mismatch and unqualified host-guard wording**
   - **Current text:**
     - Line 11: `Security boundaries cover four areas.` (followed by **five** bullets on lines 13–17).
     - Line 16: `Protecting gitignored scientific data files (*.h5, *.hdf5, *.npz, *.zarr, *.ckpt, *.jld2), contracts/, and human-edited or verified claims from silent deletion or overwrite.`
   - **Minimal exact correction:** Change `four areas` to `five areas` on line 11, and align line 16 with `ARCHITECTURE.md:81` by noting that protected claims are enforced on managed mutation routes while `contracts/` and scientific-binary write interception depend on a configured native host guard.

### Verified clean tracked documents (no changes needed)

- **`docs/research-loop.md`**: All constants and contracts match `657e8de` exactly (`_CAPTURE_BYTES = 256 * 1024`, `_CLEANUP_SECONDS = 1.0`, `32768` packet limit, `49152` verifier JSON limit, `.py/.tex/.md/.json/.csv`, main-thread SIGTERM vs thread-caller/detached-session/Windows limits, enforced `--max-cluster-jobs`, manifest snapshots, legacy intent refusal, live queue precedence). No hardcoded duration/job defaults presented as active rules.
- **`docs/verification-review.md`**: Matches `657e8de` across numeric `proposed` retention, independent revision-checked publication, T4 analytical/assumption limits, lock ordering, `recover_pending_batch`, and closing-cycle owner retention.
- **`ROADMAP.md`**: Accurate validation-scope boundaries, `14 local tools include recover_pending_batch` + conditional `cluster_jobs`, zero overclaims on native/live/Slurm/power-loss guarantees.
- **`CHANGELOG.md`**: `## [Unreleased] / ### Maintenance validation` accurately summarizes integrated behavior and explicitly separates fixtures from unobserved native/live/remote environments.
- **`plugins/lemmata/prompts/physics_context.md`, `plugins/lemmata/skills/lemmata/SKILL.md`, `templates/AGENTS.md`**: All accurately reflect numeric `proposed` retention pending independent review, four claim kinds, optimistic concurrency, and protected-claim rules.
- **`evals/README.md`, `vscode-extension/README.md`, `upstream/swap-playbooks/*.md`**: Consistent with `657e8de` (`shell-acpira-to-deepseek-harness.md:27` already lists 14 local tools including `recover_pending_batch`).

---

## 3. Issue Register and Audit Artifact Consistency (`docs/audits/2026-12-23/`)

### Cross-check of all 33 technical issue groups at `657e8de`

All 33 groups (`T1`–`T4`, `O1`–`O7`, `DATA-1`–`DATA-5`, `AG-02`–`AG-07`, `Infrastructure 1`–`5`, `A1`–`A6`; with `AG-01` deduplicated into `T3`) were verified against `audit-report.md`, `docs/audits/2026-12-23/reports/*.md`, `hillclimb-report.md`, and code at `657e8de`:

- **Accurate with zero overclaims as written at `657e8de`:**
  - `T1`, `T2`, `T3 / AG-01` (`Locally repaired`)
  - `T4` (`Partial; deliberate remaining limitation` — explicitly notes analytical/assumption source-passage applicability is not uniformly assessed)
  - `O1`–`O7` (`Locally repaired`, with `O1` browser replay, `O3` scoped to managed writers, `O4`/`O6` abrupt-process tests)
  - `DATA-1`–`DATA-5` (`Locally repaired`, with browser checks on `DATA-1`/`DATA-2`/`DATA-4`)
  - `AG-04` (`no raw-filesystem sandbox claim`), `AG-05`, `AG-06`, `AG-07` (`discovery itself remains unbounded`)
  - `Infrastructure 1`, `Infrastructure 2`, `Infrastructure 5` (`abrupt-process tests`)
  - `A1`, `A2`, `A3`, `A5`, `A6`
  - **Deferred presentation items (`D1`, `D2`, README, `docs/assets/`):** Correctly excluded from the 33 technical groups and explicitly recorded as deferred in `hillclimb-report.md` and `HANDOFF.md`.
- **Archive manifest integrity:** `docs/audits/2026-12-23/hillclimb/archive-manifest.json` currently has **139 entries** (`reports`: 25, `evidence`: 103, `probes`: 8, plus `decisions.tsv`, `TODO.md`, `WORKER_PROTOCOL.md`); **0 missing files** and **0 byte-size mismatches**.

### Updates needed once `ops-reviewer`, `artifact-verifier`, and closure doc fixes finish

1. **`docs/audits/2026-12-23/hillclimb-report.md`**
   - Update header commit SHA (if a closure docs-fix commit is added on top of `657e8de`) and replace the "last operational repairs still need fresh independent confirmation" sentence with the final closure verdict.
   - Update the **five** `fresh confirmation deferred` rows once `ops-reviewer` passes:
     - `AG-02`: `Locally repaired; fresh confirmation deferred` → `Locally repaired; fresh confirmation passed` (mention main-thread POSIX SIGTERM handler forwarding/restoration if helpful).
     - `AG-03`: `Locally repaired; fresh confirmation deferred` → `Locally repaired; fresh confirmation passed`.
     - `Infrastructure 3`: `Locally repaired; fresh confirmation deferred` → `Locally repaired; fresh confirmation passed` (also note live `squeue` precedence over stale `sacct` accounting in Implemented behavior).
     - `Infrastructure 4`: `Locally repaired; fresh confirmation deferred` → `Locally repaired; fresh confirmation passed` (also note pre-dispatch validated manifest snapshot and legacy manifest-bound intent refusal in Implemented behavior).
     - `A4`: `Locally repaired; fresh confirmation deferred` → `Locally repaired; fresh confirmation passed`.
   - Keep `T4` as `Partial; deliberate remaining limitation`, `O3` as `within managed writers`, `O4`/`O6`/`Infrastructure 5` as `abrupt-process tests`, `AG-04` as `no raw-filesystem sandbox claim`, `AG-07` as `discovery itself remains unbounded`, and keep all Remaining Limits (native clients, live Slurm, Windows, hosted CI, power-loss durability, deferred presentation).
   - Update the **Validation record** table with:
     - Final commit SHA for full pytest + offline evals, Ruff, mypy, and static release readiness.
     - Fresh `ops-reviewer` confirmation result (frozen probes 9/9, 16-file operational gate, new adversarial edge probes) and evidence links.
     - Final `artifact-verifier` exact-commit results (frontend typecheck/build/tracked-bundle equality, `--verify-wheels`, built wheel/sdist/VSIX byte-for-byte asset checks, both 8/8 data browser suites, stale-approval browser replay, both 137/137 UI fixtures, workflow YAML/`bash -n` checks), replacing the `"not a final-artifact claim for 657e8de"` qualifier.
     - Final `docs-auditor` consistency check + any closure docs-fix commit.

2. **`docs/audits/2026-12-23/HANDOFF.md`** (and **`docs/audits/2026-12-23/hillclimb/TODO.md`**)
   - Update `Final local revision`, mark items 1–3 of `Remaining closure work for the fork` complete (keeping item 4 — deferred README & promotional images — explicitly open/deferred), and record the final closure confirmation counts and exact commit SHA.

3. **`docs/audits/2026-12-23/hillclimb/decisions.tsv`**
   - Append closure row(s) recording:
     - Closure verification pass (`ops-reviewer` confirmation, `artifact-verifier` exact build/browser/gate pass, `docs-auditor` audit)
     - Any final tracked-doc consistency commit (if applied) and final closure commit SHA, preserving the deferred presentation boundary.

4. **`docs/audits/2026-12-23/hillclimb/archive-manifest.json`**
   - After archiving the new closure artifacts from `/tmp/lemmata-hillclimb.SWoOt5/closure/` into `docs/audits/2026-12-23/hillclimb/` (e.g., `reports/operations-confirmation-review.md`, `reports/final-artifact-verification.md`, `reports/docs-consistency-audit.md`, copied closure probes under `probes/`, and closure evidence logs under `evidence/`), append matching `{source, file, bytes}` entries to `archive-manifest.json` and update the `bytes` entry for modified `decisions.tsv` and `TODO.md` so all archived files remain 100% byte-verified.

---

## 4. Code Comment and Diff Hygiene Spot-Check (`54e487a..657e8de`)

Inspected the complete diff of the final five commits (`66b8e06`, `7dc30c5`, `ba5c49f`, `57c58b5`, `657e8de`) across `packages/` and `tests/`:

- **Production modules (`agent_runner.py`, `lifecycle.py`, `adapter.py`, `submissions.py`):**
  - Zero redundant implementation-narration comments added.
  - Zero dead code or unused imports introduced.
  - Only docstring change is `packages/lemmata-core/src/lemmata_core/agent_runner.py:199-201`, which concisely and accurately documents the main-thread SIGTERM forwarding vs thread-caller limitation.
- **Test files (`test_agent_process_limits.py`, `test_audit_installation_regressions.py`, `test_hpc_operation_review.py`, `test_lifecycle.py`, `test_lifecycle_ownership.py`):**
  - Two concise module docstrings (`test_hpc_operation_review.py:1`, `test_lifecycle_ownership.py:1`) and one brief rationale comment (`test_lifecycle.py`: `# A wheel layout alone does not establish update ownership.`). All accurate and non-redundant.
- **Result:** Clean; no comment or docstring cleanup required in `54e487a..657e8de`.

---

## 5. Final Closure Re-Verification at `09d028c90c358dbec68cf41b49cdba9008516f96`

- **Final verdict:** `PASS`
- **Verified HEAD:** `09d028c90c358dbec68cf41b49cdba9008516f96` (`codex/package-audit-hillclimb`, verified strictly read-only; `git status --short` shows only preexisting untracked `?? docs/audits/`)
- **Commits inspected:** `2b34f1c` (P1 Darwin zombie-group `EPERM` fix + 2 regression tests) and `09d028c` (tracked-doc consistency updates)

### Verification checklist

1. **Protected paths (`git diff 001cd0d..09d028c -- README.md docs/assets/ contracts/ docs/canons/ docs/decisions/`):** **0 lines changed** (deferred README/promotional assets and immutable contracts/canons/ADRs untouched).
2. **All 6 tracked-doc findings resolved in `09d028c`:**
   - `ARCHITECTURE.md:45`: Updated to `managed cluster admission (--max-cluster-jobs) and independently submitted jobs`, matching AG-03 and `docs/research-loop.md:13`.
   - `ARCHITECTURE.md:63` (line 70): Added `upstream/swap-playbooks/` and `docs/study/02-repo-audits/_scores_index.json` to the unified wheel asset list, matching `hatch_build.py` / A5.
   - `docs/install-agent.md:40-46`: Distinguished the latest published PyPI release (`0.4.0`) from unreleased `main` features and maintenance behavior (`git+https://github.com/Harrinive/lemmata.git` or local `uv sync`), satisfying Binding Decision #2 and aligning with `hillclimb-report.md:10`.
   - `tests/COVERAGE.md:35, 39, 41`: Added `test_proposal_raw_preview.py`, `test_lifecycle_ownership.py`, and `test_hpc_operation_review.py` (with matching scope descriptions) to the maintained test table.
   - `CONTRIBUTING.md:27-39, 72`: Added the gated browser regression commands (`browser_data_regressions.py`, `browser_data_followup.py`, `evals.ui_hillclimb` for `fluxonium`/`transmon`) and updated the release workflow summary to show frontend build/typecheck/bundle-equality before `--verify-wheels`.
   - `SECURITY.md:12, 17`: Fixed bullet count (`five areas`) and aligned the write-protection bullet with `ARCHITECTURE.md:81` (managed mutation routes vs configured native host guard).
3. **Static hygiene & shorthand check:** `uv run --offline python scripts/check_release_readiness.py` → **`Release readiness check PASSED (static).`** Zero overclaims and zero forbidden internal shorthand violations introduced.
4. **Comment/docstring hygiene on `2b34f1c`:** Clean — 2-line minimal suppression (`ProcessLookupError, PermissionError`) around `os.killpg(proc.pid, signal.SIGKILL)` in `packages/lemmata-core/src/lemmata_core/agent_runner.py` plus two self-contained POSIX regression tests in `tests/test_agent_process_limits.py`; zero redundant narration comments, dead code, or misleading docstrings.
5. **Remaining audit-archive closure updates (in untracked `docs/audits/2026-12-23/`):** Once `ops-reviewer` and `final-verifier` complete at `09d028c`, apply the Section 3 updates to `hillclimb-report.md`, `HANDOFF.md`, `hillclimb/TODO.md`, `hillclimb/decisions.tsv`, and `hillclimb/archive-manifest.json` referencing final HEAD `09d028c90c358dbec68cf41b49cdba9008516f96`.
