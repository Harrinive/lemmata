# Trial 11 · Final check of the transmon readout fixes

> Historical snapshot. Paths to material outside this package are shown as text.

**Hold version 0.4.0.** Independent review improved several operating recommendations. Four of the five completed reviewed runs still had at least one numerical contradiction in the answer or its saved claims. A separate cleanup check put tracked assets at risk. No fixes, version change, commit or publication were made.

## What changed with review

Six configurations produced a draft. Each draft received a fresh Neon XHigh review and a separate rewrite from the same saved draft without feedback. The two rewrites had the same time allowance, machine, processor allocation, model and effort. Each returned rewrite received a fresh Neon XHigh recheck. A recheck could flag a problem but could neither rewrite the answer nor publish a claim.

The table reports the **final recheck** for each rewrite. Counts refer to targets, including the answer as one target and the requested claims separately. One error may affect several targets. The number of targets can change after revision. A timeout produced no finished answer for that branch.

| Writer and host | With feedback | Without feedback | Main finding |
|---|---|---|---|
| Hydrogen Low · Host-A | 2 errors in 6 (`evidence/Host-A/hy/C/results/recheck.md`) | 3 in 4 (`evidence/Host-A/hy/D/results/recheck.md`) | Feedback withdrew an unsafe inference in the text. Two contrary claims remained active. |
| Helium Medium · Host-B | 0 in 4 (`evidence/Host-B/hm/C/results/recheck.md`) | 2 in 3 (`evidence/Host-B/hm/D/results/recheck.md`) | Both narrowed the band. Feedback also corrected the comparison between a gap threshold and a population threshold. |
| Orchestrator Neon · Host-B | 2 in 9, one more unresolved (`evidence/Host-B/on/C/results/recheck.md`) | 5 in 9 (`evidence/Host-B/on/D/results/recheck.md`) | A representative frequency still stood in for the entire interval. |
| Carbon High · Host-B | 2 in 7 (`evidence/Host-B/ca/C/results/recheck.md`) | Timed out (`evidence/Host-B/ca/D/results/status.json`) | The mean photon budget improved. The revision mixed results from two different calculations. |
| Neon XHigh · Host-B | 4 in 9 (`evidence/Host-B/nx/C/results/recheck.md`) | Timed out (`evidence/Host-B/nx/D/results/status.json`) | The proposed operating region survived the recheck. A broad numerical bound failed. |
| Neon Medium · Host-A | Timed out (`evidence/Host-A/nm/C/results/status.json`) | 4 in 7 (`evidence/Host-A/nm/D/results/recheck.md`) | The feedback branch reached its 46.1-minute revision limit. |

Helium High stopped twice before producing a draft. Antigravity returned HTTP 400 after 26.8 and 32.1 minutes with quota available. The second attempt used a fresh workspace. Helium Medium was a separate configuration. The cause of the provider error remains unknown. Retain both failures in reliability counts.

**How much did feedback help?** The initial reviewers challenged all six answers. Five feedback rewrites and four controls finished, leaving three complete pairs. A separate set of Neon XHigh assessments used copies with model names, intervention verdicts and transcripts withheld. In these assessments, Hydrogen had 2 flagged conclusions out of 11 with feedback versus 4 of 8 without. Orchestrator had 1 of 11 versus 3 of 12. Helium Medium had zero of 9 in both. These audits missed some contradictions the final rechecks caught, including Carbon's band edge. The counts describe the assessments and are not estimates of the true error rate. Three pairs on one question cannot establish a reliable average effect. Do not pool this trial with Trial 10.

## Release blockers and proposed fixes

### 1. Cleanup can select a tracked directory through a symlink

The requested scratch folder contained a link to 20 tracked font files. The cleanup preview listed the original font directory as eligible. I reproduced this using the candidate in a disposable Git project with a tracked directory outside the requested subtree. The two preview results (`checks/cleanup-symlink.jsonl`) show the difference with and without a link. No plan was executed. All 20 original fonts matched the committed bytes.

**Proposed fix** — Inspect directory entries without following links. Refuse targets outside the requested subtree and any tracked descendants. Repeat these checks immediately before moving an item. Test direct links, nested links and a link exchanged between planning and execution.

### 2. A corrected answer can leave obsolete advice on the map

Hydrogen's revised answer (`evidence/Host-A/hy/C/results/answer.md`) correctly withdrew the 7.1–7.3 GHz guarantee and the recommended mean of 12. Its old claim (`evidence/Host-A/hy/C/workspace/knowledge/claims/C-03.md`) still asserts both. The replacement (`evidence/Host-A/hy/C/workspace/knowledge/claims/C-05.md`) has no edge to it. Both are proposed core claims. The saved plot (`evidence/Host-A/hy/C/workspace/runs/fig_c03_cqed_window.png`) still labels the coarse sample as the worst case.

For a 100 MHz coefficient of the charge operator, at 7.25 GHz, 21 photons and offset charge 0.17637684, the higher-level population reaches approximately 50% against a 1% criterion. Independent charge-basis diagonalization (`evidence/Host-B/watch/heldout-725.log`) gives a 0.463135 MHz gap at two basis sizes. The old uniform bound fails. A static eigenstate population does not determine a transition probability during a pulse.

The draft supplied a receipt field that did not bind the evidence. The revision supplied replacement relationships as top-level fields. The write created two claims and zero edges. All five numerical claims in that workspace lacked linked verification records despite four current records on disk. The other four completed reviewed workspaces had current evidence for all 32 numerical claims. Only 6 of 16 core claims across the five had citation artifacts.

**Proposed fix** — Reject unsupported field names with a specific diagnostic. Read back the affected claims and check the replacement edge, status and evidence before reporting success. Show outstanding objections next to the answer and mark withdrawn figures. Keep completion, scientific review and publication separate.

### 3. Interval claims still fail direct checks

- **Carbon High.** At 7.24 and 7.25 GHz the quantized calculation (`evidence/Host-B/ca/C/workspace/runs/study05_quantized_certification.h5`) last passes the 15% dressing test at 20 photons. At 7.26 GHz it passes at 21. With a Poisson mean of 10.288, the probability above 20 is 0.002209, exceeding the 0.001 target. Above 21 it is 0.0009998. The revision correctly lowered the full-band mean to about 9.62, with an unrounded limit of 9.61926. Elsewhere the revision quoted 4–5 photons for the Floquet survey (`evidence/Host-B/ca/C/workspace/runs/study03_floquet_landscape.h5`) over 6.16–6.24 GHz. All five Floquet samples gave 5. The 4–5 range belonged to quantized diagonalization.
- **Neon XHigh.** On the saved survey (`evidence/Host-B/nx/C/workspace/runs/stage2_floquet_survey.h5`), I took the median over offset charge of the excited-state bare-state infidelity and located the first value above 10%. The preceding photon number exceeded 0.16 times the critical photon number at 86 of 141 frequencies from 5.80 to 8.60 GHz. The maximum ratio was 0.2198 at 5.96 GHz. At 8.50–8.58 GHz the last pass was 33 and the first failure was 34.
- **Orchestrator Neon.** At a common linewidth of 5 MHz, C-10 (`evidence/Host-B/on/C/workspace/knowledge/claims/C-10.md`) gives a maximum measurement rate divided by 2π of 17.5 MHz and minimum Purcell lifetime of 10.2 µs for 7.23–7.34 GHz. The 7.23 GHz endpoint (`evidence/Host-B/on/C/workspace/runs/study5_operating_recommendations.h5`) gives 17.732 MHz and 10.071 µs. The stated range begins at 7.24 GHz. The reviewer also found distinct crossing branches merged solely by proximity in offset charge.

**Proposed fix** — For each headline result, calculate the extrema using the stated model, observable, statistic and interval, including both endpoints. Preserve the limiting sample, first failure and last contiguous pass. Distinguish crossing branches before merging candidates. Recalculate changed claims and downstream Poisson tails from those same selections. Limit claims to sampled points wherever continuity remains unproved.

### 4. Interrupted work still appears active

Across the five completed feedback cases, 74 of 91 recorded attempts succeeded, eight failed and nine still said running. Those nine lacked captured output. The final study views still counted seven running attempts across Carbon, Helium Medium and Neon XHigh, with no trial processes left. Host-B (`evidence/Host-B/watch/process-sample`) and Host-A (`evidence/Host-A/watch/process-sample`) show that process IDs recorded in a sandbox can be absent on the host or identify unrelated kernel workers.

**Proposed fix** — Track the process namespace, start time and heartbeat. Finalize interruptions and reconcile stale attempts against the supervisor. Reserve time for a minimal answer before starting another large computation. Preserve failed drafts separately. On the five completed feedback runs, review, revision and recheck together took a median 89.3 minutes, ranging from 40.5 to 107.6 minutes.

### 5. Release checks still reject personal paths

The release readiness check found 12 hardcoded home paths in six older audit documents, identical to the Trial 9 findings. Replace the private paths with repository-relative references or redact them before release. The isolated wheel checks passed. No release was attempted.

## Checks that passed and scope

- All 38 new claim summaries plus the five seed summaries omitted plot filenames. All 703 dataset entries tested could be read and serialized. Of 596 non-coordinate arrays, 558 had names for every axis. All 26 PNGs decoded and were distinct. Hydrogen's three plots were absent from its study listing. All five saved answers opened with progress narration. Capture the final scientific message separately.
- The isolated candidate passed 890 tests with four skips and all nine offline evaluations. Lint, type checks, the extension build and packaging, bundle parity, six browser regression suites and both UI fixtures passed. The first test environment placed temporary files inside an ignored checkout directory. I reran the affected checks outside Git. A separate 52-test pass included the existing local plugin edits, which were excluded from the remote build.
- Design (`inputs/design.md`) · Decision log (`decisions.tsv`) · Tested revision (`inputs/revision`). Host-B assigned seven cores per writer and Host-A five. Each feedback case had four hours including checks. All 35 research and review phases used distinct sessions. The launch records (`evidence/Host-B/watch/`) and Host-A records (`evidence/Host-A/watch/`) and provider startup events identify the models. The runner's generic Antigravity label alone reports Neon for every writer.
- The extra audits covered six drafts, five feedback answers and four controls. One independent audit timed out and was repeated on identical data. None of the verdicts was supplied to the writers beyond the planned first review. The same model family performed these audits, so correlated mistakes remain possible. UI checks used automated browser fixtures and projections from saved workspaces. The live IDE was outside the remote test.
- The two hosts recorded 440 monitoring snapshots. All 2,020 selected evidence files matched the originals by SHA-256. No trial jobs or temporary service registrations remained. Previous scratch work was archived reversibly. Original workspaces, frozen inputs and reports were retained.
