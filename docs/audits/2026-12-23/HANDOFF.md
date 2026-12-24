# Package improvement closure summary (updated from handoff)

The hill-climb closure loop resumed from `657e8de` and completed all technical closure items (fresh independent operational confirmation, exact final artifact/browser/full-gate checks, and tracked-documentation/register reconciliation) at `09d028c90c358dbec68cf41b49cdba9008516f96`. All swarm workers have finished; no push, release, or PR was performed. Comprehensive README and promotional-image revision remains explicitly deferred as a separate request.

## Current checkout

- Project: `/Users/harry/Documents/Programs/Auto Research`
- Branch: `codex/package-audit-hillclimb`
- Original audit base: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`
- Final local revision: `09d028c90c358dbec68cf41b49cdba9008516f96` (closure commits `2b34f1c` and `09d028c` on top of `657e8de`). All swarm workers and verification gates have finished; no command or worker remains running.
- Tracked implementation is committed. The original audit and this handoff live in the untracked `docs/audits/` directory; preserve them. There is no push, release, or PR.
- Scratch worktrees, full worker logs, and original external probes: `/tmp/lemmata-hillclimb.SWoOt5`. These are retained deliberately. Other preexisting worktrees also exist; do not clean them up indiscriminately.

Read [the implementation report](hillclimb-report.md), [the original audit](audit-report.md), and its two “User direction” sections before choosing follow-up scope. The issue register has 33 technical groups; AG-01 duplicates T3. It does not count all groups closed merely because tests pass.

## User decisions that remain binding

1. Keep reliable execution limits, with values estimated and selected for the task within user constraints. Seconds, overnight, and week-long work are legitimate. Do not restore universal duration or job-count defaults. Local supervisor lifetime is separate from independent scheduler jobs.
2. Development documentation follows development code. Unreleased features on main are legitimate; installation paths and version expectations must be explicit.
3. Comprehensive README and promotional-image revision remains deferred. No README or `docs/assets/` change has been made. Necessary reference, agent, validation, and release-workflow documentation was updated.
4. Preserve the four claim kinds, canonical Markdown, human ownership, and local recovery architecture. No package-wide rewrite or new research ontology is authorized by the audit evidence.

## Completed review and integration

- Ownership and data received independent reviews, repair rounds, and real standalone browser replays. The stale-approval case preserves the newer 2 MHz correction. Both data browser suites pass 8/8.
- State/trust integration received a further independent confirmation at `3534b44`: 309 related/frozen cases plus eight new probes passed. That covers retired-status guards, actual conventions pointers, closing review ownership, journal/owner removal ordering, conflicts, and recovery. See [state confirmation](hillclimb/reports/state-confirmation-review.md).
- The separate operational review at `f0a29c1` found four defects despite 196 existing passing cases. The original nine probes produced five failures and four passes. See [operational review](hillclimb/reports/operations-final-review.md).
- The operational repair worker completed those four assigned fixes. Integrated commits: `66b8e06` (SIGTERM process-group cleanup), `7dc30c5` (active install ownership and fresh Python integration handoff), `ba5c49f` (manifest preflight and persisted association), `57c58b5` (live queue precedence), and `657e8de` (its required type annotation). The worker amended its P4 commit from `7507986` to `1dfb5f4`; the parent applied only the annotation delta after integrating the original P4.
- CI now runs both data browser suites and both 137-check synthetic UI fixtures. Release packaging verifies rebuilt frontend bundles before Python and VSIX packaging. Worker checks passed for both UI fixtures, exact wheel installs, wheel/sdist/VSIX builds, and packaged asset bytes. See [pipeline report](hillclimb/reports/ci-coverage-report.md). Hosted GitHub Actions was not launched.
- The offline transfer fixture now writes to the actual staged receiver and checks exact transferred bytes while excluding preserved local files. All nine offline evaluations pass.

## Closure round results (`657e8de` → `09d028c`)

- **Fresh independent operational confirmation (`PASS` at `09d028c`):** Replayed adapted frozen probes (**9/9**), 16-file operational gate (**220/220**), and 57 adversarial edge probes across P1–P4. At `657e8de`, P2 (24/24), P3 (16/16), and P4 (10/10) passed cleanly while P1 exposed a macOS/Darwin `PermissionError` (`EPERM`) when `os.killpg` re-signaled an unreaped zombie group during raising-handler chaining or exception unwind. Fixed in `2b34f1c` (`suppress(ProcessLookupError, PermissionError)` + 2 POSIX regression tests in `tests/test_agent_process_limits.py`); fresh re-run at `09d028c` passed **57/57** edge probes, **9/9** frozen probes, and **220/220** operational gate. See [operations confirmation](hillclimb/reports/operations-confirmation-review.md).
- **Exact final artifact, browser, and full-gate verification (`PASS` at `09d028c`):** Verified in an isolated share workspace at exact `09d028c`. Frontend `npm ci`/typecheck/build/tracked-bundle equality passed; `scripts/check_release_readiness.py --verify-wheels` passed; rebuilt `lemmata-0.4.0-py3-none-any.whl`, `lemmata-0.4.0.tar.gz`, and `lemmata-vscode.vsix` matched byte-for-byte across 23/23 CLI wheel, 23/23 CLI sdist, 23/23 VSIX media, and 2/2 VSIX dist files. Combined offline pytest + evals passed **752 passed, 2 skipped** (only the 2 optional external corpora); tracked Python Ruff clean; mypy clean across **80 source files**; both data browser suites passed **8/8 + 8/8**. At `657e8de` (zero frontend/KG diff to `09d028c`), stale-approval browser replay preserved the `2 MHz` human correction with 0 page errors, both synthetic UI evaluations passed **137/137** (`fluxonium` and `transmon`, both themes), and both GitHub Actions workflows + 26 `run:` blocks parsed cleanly. See [09d028c artifact report](hillclimb/reports/final-artifact-verification-09d028c.md) and [657e8de artifact report](hillclimb/reports/final-artifact-verification-657e8de.md).
- **Final consistency and documentation audit (`PASS` at `09d028c`):** Fixed 6 targeted tracked-doc contradictions/omissions in `09d028c` (`ARCHITECTURE.md`, `docs/install-agent.md`, `tests/COVERAGE.md`, `CONTRIBUTING.md`, `SECURITY.md`), reconciled `hillclimb-report.md`, `decisions.tsv`, and `archive-manifest.json`, verified zero diff on `README.md`, `docs/assets/`, `contracts/`, `docs/canons/`, and `docs/decisions/`, and verified clean comment/docstring hygiene on `54e487a..09d028c`. See [docs audit](hillclimb/reports/docs-consistency-audit.md).

## Closure status

1. **Fresh independent operational confirmation:** Completed (`PASS` at `09d028c`).
2. **Exact final artifact checks:** Completed (`PASS` at `09d028c`). Hosted Linux CI, native clients, live upgrades, and Slurm remain unobserved by design.
3. **Final consistency/report review:** Completed (`PASS` at `09d028c`). T4 analytical/source-passage applicability remains explicitly partial; local fixture passes are not inflated into universal scientific, host, or power-loss guarantees.
4. **Presentation remains a separate deferred request.** The original audit contains the public story, installation/version, caption, provenance, and image recommendations. No `README.md` or `docs/assets/` edit was made.

The ordinary operational source-only note about aggregate sibling review visibility was not a reproduced fifth defect. Exploration may legitimately retain proposed drafts; a negative scientific result is not itself a process failure. Keep that distinction if investigating later.

## Test and evidence discipline

- Run scripts through the project `uv` environment. Fixtures must use temporary homes/workspaces; callbacks take `cwd`, not `workspace`, and must assert the selected temporary root.
- Never run real cluster jobs, upgrades, native client installs, or live model calls merely to reproduce these fixtures. Existing tests use stand-ins. No external action was needed in this round.
- Original external probes often assert their exact review checkout. Adapt a copy's provenance check, not its behavioral assertions. Some state probes hard-code prompt capture filenames; use unique names for replays. Original baseline prompt captures were once overwritten and explicitly re-captured, with that event disclosed in the repair report.
- Full Ruff over `.` includes untracked historical audit probes. The authoritative local lint gate uses tracked Python files. Do not weaken code lint rules to accommodate archival artifacts.
- Two optional external-corpus tests are expected skips without their configured corpora; frontend skips due missing dependencies are not passes.
- Recovery tests cover process interruption and explicit retry. They do not prove power-loss durability, arbitrary raw-editor atomicity, torn event-tail recovery, or PID reuse safety.

The original audit's accidental synthetic metadata write remains disclosed in the original report; prior JSON contents were not recoverable. This implementation round did not repeat that incident. Temporary evidence was archived under [hillclimb](hillclimb/) without changing the original audit findings.
