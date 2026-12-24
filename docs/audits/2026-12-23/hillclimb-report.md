# Audit implementation and independent review

This follows the [original audit](audit-report.md) at `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`. The implementation is on local branch `codex/package-audit-hillclimb`. The original findings and user-direction sections remain historical records; this report describes the subsequent repairs.

The hill-climb closure loop is complete at `09d028c90c358dbec68cf41b49cdba9008516f96`. The final closure round independently confirmed all four operational repairs (catching and fixing one macOS/Darwin zombie-group `EPERM` edge case in `2b34f1c`), aligned tracked reference documentation (`09d028c`), and verified exact final wheel/sdist/VSIX artifacts, browser suites, and full test/static gates at `09d028c`. The register distinguishes implemented local behavior from broader guarantees that have not been established; comprehensive README and promotional-image revision remains explicitly deferred. See [HANDOFF.md](HANDOFF.md).

## Scope and decisions

- Resource limits come from the task estimate and the user's constraints. No universal supervisor duration, cycle duration, or concurrent-job count is imposed. Local supervisor cancellation and independently submitted jobs have separate lifetimes.
- Development reference and agent documentation follow development code. Published-release installation and current-development installation are distinguished. The comprehensive README and promotional-image revision remains deferred; neither the README nor `docs/assets/` was changed.
- The four claim kinds, canonical Markdown, human ownership, and local recovery design remain. Repairs reuse shared policy and storage operations instead of introducing a new research ontology.
- Changes are local commits. No push, release, publication, real cluster submission, native client installation, or paid live-agent run was performed.

## Issue disposition

“Locally repaired” means the reproduced failure has a regression check and the affected controls pass. It does not assert live host, scheduler, model, cross-platform, or arbitrary power-loss reliability.

| Audit issue | Implemented behavior | Disposition |
| --- | --- | --- |
| T1 | Select evidence by explicit claim/run/receipt association, current inputs and conventions, and failure chronology. Bind the inputs actually consumed. | Locally repaired |
| T2 | Require nonempty checks and meaningful distinct convergence samples; empty or vacuous coverage cannot qualify. | Locally repaired |
| T3 / AG-01 | Keep automated numerical results proposed until complete independent review of the exact statement, revision, and evidence. Failed/incomplete reviewers cannot publish; changed siblings are included. | Locally repaired |
| T4 | Enforce numerical publication policy across managed writers, reject bare citation verification in MCP/curator, validate local artifact ranges, and keep questions out of verified status. Analytical/assumption grounding does not uniformly assess source-passage applicability. | Partial; deliberate remaining limitation |
| O1 | Compare the actual proposal revision before apply; expose stale proposals and reject them without overwriting a human correction. | Locally repaired; actual browser replay |
| O2 | Restore ownership watermarks with undo, including legacy and undo-of-undo paths. | Locally repaired |
| O3 | Hold cooperating mutation locks through checks and writes; compare raw preimages and preserve deletion conflicts. Structural proposal previews bind their actual graph inputs. | Locally repaired within managed writers |
| O4 | Prevalidate batches and persist prepared claims, proposals, history, events, ownership, observation, and pending-review effects for explicit recovery. | Locally repaired; abrupt-process tests |
| O5 | Reconcile canonical Markdown edits and invalidate active descendants while preserving human formatting and retired claim status. | Locally repaired |
| O6 | Journal undo before applying it; restart and retry without duplicate history or forgotten effects. | Locally repaired; abrupt-process tests |
| O7 | Merge curator watermark changes against the observed revision instead of restoring an obsolete whole snapshot. | Locally repaired |
| DATA-1 | Empty pinned selections remain empty; no fallback to unrelated runs. | Locally repaired; browser checks |
| DATA-2 | Generic successful execution remains unchecked; convergence requires explicit regime coverage. | Locally repaired; browser checks |
| DATA-3 | Compare physical and numerical coordinates, retaining every run as matched, unmatched, or ambiguous. | Locally repaired |
| DATA-4 | Preserve duplicate observations, selected observables, finite contributor IDs, and explicit aggregation in saved/built-in heatmaps. | Locally repaired; browser checks |
| DATA-5 | Inspect NumPy metadata before bounded previews; isolate malformed archive members without losing readable siblings. | Locally repaired |
| AG-02 | Share remaining deadlines across worker and reviewer; terminate owned POSIX process groups (including main-thread SIGTERM forwarding/restoration and Darwin zombie-group `EPERM` suppression) and bound output. | Locally repaired; fresh confirmation passed |
| AG-03 | Persist task-selected admission policy and enforce outstanding-job capacity across active intents and tracked legacy jobs without double counting. | Locally repaired; fresh confirmation passed |
| AG-04 | Invoke deterministic convention/backtrack preflight and scoped text postchecks in terminal loops. Invalid edits remain available for repair. | Locally repaired; no raw-filesystem sandbox claim |
| AG-05 | Count failed admitted attempts, retain failure diagnostics, and return unsuccessful CLI status rather than a completed finding. | Locally repaired |
| AG-06 | Use the same semantic supporting/refuting hypothesis witnesses for selection and worker context; citations alone do not assert competing pictures. | Locally repaired |
| AG-07 | Bound serialized context, worker/reviewer prompts, and subprocess streams; retain exact pointers and disclose omissions. | Locally repaired; discovery itself remains unbounded |
| Infrastructure 1 | Revalidate every cleanup candidate and current references before moving any member of the original approved plan. | Locally repaired |
| Infrastructure 2 | Include pinned general dataset references, fragments, and protection settings in cleanup reachability. | Locally repaired |
| Infrastructure 3 | Track cluster plus job identity, preserve live `squeue` precedence over stale `sacct` accounting during reconciliation, wait for accounting when queue evidence is absent, and retain per-job manifest/pull retry state. | Locally repaired; fresh confirmation passed |
| Infrastructure 4 | Validate and persist manifest snapshots and submission intent before dispatch; reconcile lost replies, reserve uncertain capacity, refuse silent duplication on legacy manifest-bound implicit intents, and distinguish explicit repeated experiments. | Locally repaired; fresh confirmation passed |
| Infrastructure 5 | Stage received files, report only actual transferred content, and recover interrupted publication without replacing conflicting human edits. | Locally repaired; abrupt-process tests |
| A1 | Edit Codex TOML structurally and preserve unrelated tables, arrays, and values. | Locally repaired |
| A2 | Declare supported client scopes and reject unsupported project/global binding requests before writing. | Locally repaired |
| A3 | Refuse unsupported global runtime-layout overrides; preserve supported per-contract convention paths and disclose the exact path to reviewers. | Locally repaired |
| A4 | Prove active uv installation ownership before upgrading, stop failed upgrades, require pinned extension assets, and load replacement integration code in a fresh owned `-I` interpreter. | Locally repaired; fresh confirmation passed |
| A5 | Retain partial endpoint errors, distinguish a known absent release, resolve exact playbook targets, and bundle required metadata in all tested wheels. | Locally repaired |
| A6 | Distinguish installed configuration from observed activation; stale activity remains unknown rather than being labeled completed. | Locally repaired |

## Independent review rounds

The work was partitioned into trust, ownership/recovery, scientific data, execution, cluster lifecycle, and installation/maintenance. Each slice used reproductions and positive controls before integration. Fresh reviewers found additional failures after the initial fixes; those findings triggered further repair rounds.

The consequential follow-ups included malformed proposal-cache isolation; corrupt NumPy headers and finite-contributor accounting; current-evidence checks at review publication; durable batch and undo composition; retirement guards; exact conventions pointers; and retention of the closing review owner until batch recovery completes. A separate operational review reproduced four more defects despite 196 passing existing checks: ordinary SIGTERM orphaning, upgrading an unrelated installation, invalid manifests being rejected only after scheduler acceptance, and stale accounting overriding a live queue result. A final independent operational confirmation round at `657e8de` confirmed P2–P4 across 50 adversarial edge cases and uncovered one macOS/Darwin `EPERM` defect when `os.killpg` re-signaled an unreaped zombie group during raising-handler chaining or exception unwind (`agent_runner.py`). That defect was fixed with two POSIX regression tests in `2b34f1c`, six tracked-documentation inconsistencies were aligned in `09d028c`, and fresh re-verification passed at `09d028c`.

The review used independent agent contexts from the same model provider. It did not establish cross-provider agreement or live model compliance. A focused comment review removed redundant newly added implementation narration and retained public contracts and documented external constraints.

## Validation record

| Check | Result and scope | Evidence |
| --- | --- | --- |
| Combined Python tests and offline evaluations (`09d028c`) | **752 passed, 2 skipped**; skips are the two unconfigured external corpora | [Final pytest/evals](hillclimb/evidence/closure-pytest-and-evals-09d028c.log), [Final artifact report](hillclimb/reports/final-artifact-verification-09d028c.md) |
| Fresh independent operational confirmation (`09d028c`) | **9/9** adapted frozen probes, **57/57** adversarial edge probes (after fixing 2 Darwin zombie-group `EPERM` failures found at `657e8de`), and **220/220** 16-file operational gate | [Operational confirmation](hillclimb/reports/operations-confirmation-review.md), [Adversarial log](hillclimb/evidence/closure-ops-adversarial-edges-09d028c.log), [Gate log](hillclimb/evidence/closure-ops-gate-09d028c.log) |
| Fresh state confirmation (`3534b44`) | **309 related/frozen + 8 additional probes passed** | [Independent report](hillclimb/reports/state-confirmation-review.md) |
| Static checks (`09d028c`) | Tracked Python Ruff clean; mypy clean across **80 source files**; static + `--verify-wheels` release readiness passed | [Static/provenance](hillclimb/evidence/closure-static-and-provenance-09d028c.log), [Release/packaging](hillclimb/evidence/closure-release-and-packaging-09d028c.log) |
| Exact final artifact checks (`09d028c`) | Frontend `npm ci`/typecheck/build/tracked-bundle equality passed; `--verify-wheels` passed; wheel/sdist/VSIX rebuilt and verified byte-for-byte (23/23 CLI wheel, 23/23 CLI sdist, 23/23 VSIX media, 2/2 VSIX dist) | [Final artifact report](hillclimb/reports/final-artifact-verification-09d028c.md), [Asset JSON](hillclimb/evidence/closure-asset-verification-09d028c.json) |
| Browser data regressions (`09d028c`) | **8/8 + 8/8** with actual local backend and built bundle | [Browser log](hillclimb/evidence/closure-browser-regressions-09d028c.log) |
| Synthetic UI evaluations (`657e8de`; zero frontend diff to `09d028c`) | **137/137 fluxonium + 137/137 transmon** in Chrome, both themes; workflow YAML + 26 `run:` blocks `bash -n` passed | [657e8de artifact report](hillclimb/reports/final-artifact-verification-657e8de.md) |
| Stale proposal browser replay (`657e8de`; zero frontend/KG diff to `09d028c`) | Visible `Modified since draft` conflict, rejected approval, newer **2 MHz** human correction preserved, 0 page errors | [657e8de artifact report](hillclimb/reports/final-artifact-verification-657e8de.md), [Earlier observation](hillclimb/evidence/browser-approval.json) |
| Documentation & register consistency audit (`09d028c`) | All 6 tracked-doc findings resolved; zero diff on `README.md`, `docs/assets/`, `contracts/`, `docs/canons/`, `docs/decisions/`; comment hygiene clean | [Docs audit](hillclimb/reports/docs-consistency-audit.md) |

The final combined command at `09d028c` ran in an isolated share workspace: `uv run --offline python -m pytest tests evals/test_offline_harness.py -q -ra -o addopts='--strict-markers'` (**752 passed, 2 skipped**). The two additional passing tests over the `657e8de` checkpoint (`750 passed, 2 skipped`) are the Darwin zombie-group `EPERM` regressions added in `2b34f1c`. Frontend bundles, VS Code extension sources, and knowledge-graph/review code had zero diff between `657e8de` and `09d028c`, while wheel, sdist, VSIX, `--verify-wheels`, Ruff, mypy, and both data browser suites were re-executed at exact `09d028c`.

[Archived worker reports](hillclimb/reports/), [evidence manifest](hillclimb/archive-manifest.json), and [decision log](hillclimb/decisions.tsv) preserve all repair, review, and closure rounds. Original temporary worktree paths inside those reports identify where their observations were made. All workers have finished; no background command remains running.

## Remaining limits

- Analytical/assumption artifact grounding is not a universal source-passage assessment or theorem proof. Independent model review remains an attributable assessment.
- Cooperating writers, raw preimage comparisons, and prepared journals are not a filesystem transaction. Noncooperating saves after the final check, torn event tails, power-loss durability, PID reuse, and malformed historical owner markers remain outside the established guarantees.
- Full-corpus reconciliation is still performed by point reads. No production-scale latency or memory claim was measured.
- Native client callbacks, actual release-to-release upgrades, live SSH/Slurm accounting, Windows process supervision, and real model behavior remain unobserved. Deliberately detached processes and independent remote jobs have separate lifetimes.
- The README, public illustrations/captures, and their version/provenance labels remain the explicitly deferred presentation work. The audit's concern is mismatched expectations, not the presence of unreleased features in development documentation.

## Evidence integrity

The original audit's synthetic-state side effect and its incomplete prior-state recovery remain disclosed in the original report. This implementation round used temporary workspaces and did not repeat that incident.

During review integration, an overly broad merge-resolution edit removed source tails. Diff inspection caught it before test execution; the complete intended source was restored in a corrective commit and the combined gate was then run. The commit history retains that correction.

An external state-review replay overwrote two temporary prompt-capture filenames. Repaired captures were archived separately; the unchanged original review checkout regenerated explicitly labeled baseline re-captures. Original failure logs were preserved. Subsequent replays use unique output paths.

One independent confirmation initially used a pytest temporary base outside the platform temporary root, so confinement assertions rejected that invocation. Its failed log was retained, and the same tests were rerun using the normal temporary root. This invocation error is not counted as a product failure.
