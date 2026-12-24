# Lemmata package audit plan

Identify the largest obstacles to Lemmata delivering trustworthy, understandable physics research with coding agents. Cover implementation, scientific meaning, researcher experience, agent behavior, distribution, and public presentation. Produce a ranked repair plan supported by evidence.

This is the original planning deliverable. The user subsequently authorized execution; the [completed audit](2026-12-23/audit-report.md) and [coverage ledger](2026-12-23/coverage.md) record the results and unobserved live checks. No implementation fixes were made. The baseline is commit `001cd0d`. Initial package reading from the preceding conversation is retained. The checkout was clean before this plan was added.

## Definition of done

The audit is complete when every coverage area below has a reviewed dependency map, an evidence record, and an explicit outcome. Every consequential finding must have a reproducible case or a complete source trace. Missing credentials, hosts, or observations remain documented gaps.

The audit need not find every check passing. A failed check is an audit result. Reviewers must distinguish a demonstrated defect, a documented limitation, a design judgment, and an untested hypothesis.

The final report must identify which issues most threaten scientific trust, retained work, usability, adoption, and maintainability. Recommend the smallest credible repair for each root cause and the evidence needed to validate that repair.

## Planning checklist

- [x] Recover the requested mode and read its instructions.
- [x] Confirm the baseline and retain the preceding package reading.
- [x] Obtain scoped context reports for trust, presentation, and engineering.
- [x] Turn the broad review areas into scenarios and completion criteria.
- [x] Execute the audit phases after the user's instruction to begin; record live-observation limitations in the coverage ledger.

## What is distinctive about this package

Lemmata connects research propositions, numerical evidence, agent actions, persistent records, and visual review. The central audit question is whether these parts preserve the same scientific meaning throughout a research session.

The audit must distinguish three things wherever the word `verified` appears.

1. Numerical or structural checks passed.
2. The evidence supports this particular proposition under its stated assumptions.
3. An independent review assessed that support.

Audit assumptions, analytic results, numerical findings, imported literature, open questions, counterexamples, and retired directions. Preserve the deliberate four-kind ontology while assessing its accepted limitations and revisit conditions in ADR 0001. Treat the Git storage and ownership decisions in ADR 0002, and the three-tier inspection design in ADR 0003, as explicit design choices.

Assess both intended users. A physicist must understand the result and its limits. A coding agent must receive sufficient, compatible instructions to perform the intended actions.

## Sources and coverage

The following paths are entry points. Follow definitions, callers, tests, configuration, generated assets, and downstream consumers until each relevant behavior is understood. Do not infer whole-project coverage from reading one entry point.

| Area | Primary sources | Required outcome |
|---|---|---|
| Purpose and scientific framing | `README.md`, `ARCHITECTURE.md`, `docs/decisions/`, `docs/canons/`, relevant `docs/study/` rationale | Separate present capability, accepted compromise, and future aspiration. Assess fit beyond the oscillator and qubit examples. |
| Domain and package architecture | All eight `packages/lemmata-*`, root and package manifests, `lemmata_core/models.py`, `protocols.py`, runtime composition | Map ownership of validation and state. Compare declared extension interfaces with actual runtime wiring. Identify duplication and expensive coupling. |
| Verification and knowledge | `mcp_knowledge.py`, `mcp_verify.py`, `lemmata-verify`, `lemmata-kg` engine, curator, frontier, loop, and stores | Enumerate status-writing routes and establish what evidence each route requires. Trace protection, staleness, recovery, and retained negative results. |
| Agent operation | `templates/AGENTS.md`, `plugins/lemmata/`, `hooks/`, agent runner, CLI loop configuration | Classify each guarantee as enforced in code, supplied by the host, or dependent on instructions. Check context selection, resource caps, and failure recovery. |
| Data and compute | `lemmata-runs`, `lemmata-hpc`, `lemmata-gc`, study and inspector services, compute components | Preserve coordinates, units, data types, provenance, and uncertainty through storage and display. Check transfers and cleanup using disposable data. |
| Researcher interface | `vscode-extension/src/`, `webview/src/`, browser service and transport, UI evaluations | Check real tasks in the browser, VS Code, and Acpira where available. Cover accessibility, narrow panels, both themes, and realistic project sizes. |
| Public and agent presentation | README, extension README, `docs/install-agent.md`, all `docs/assets/` images, `scripts/capture_doc_screenshots.py`, prompts and skill | Link each consequential promise to implementation and evidence. Assess comprehension, terminology, image provenance, and onboarding decisions. |
| Distribution and readiness | Build hooks, installers, CI and release workflows, `ROADMAP.md`, `CHANGELOG.md`, `tests/`, `evals/`, `tests/COVERAGE.md`, `SECURITY.md`, license notices, upstream registry | Reconcile source checkout, built artifacts, published release, and maturity claims. Distinguish measured evidence from fixtures, mocks, and historical reports. |

At execution start, inventory tracked source and documentation, map excluded material, and assign every relevant area an owner. Consult historical study files when they explain a current decision or contradiction. Do not reread an unrelated archive wholesale.

## Execution order and delegation

Use three concurrent subagents plus the lead reviewer. Context discovery uses cost-efficient models. Give each worker a bounded scope, exact baseline, input files, scenario list, and separate report location. Require file-specific evidence, dependencies, contradictions, and gaps. Agents must not edit shared implementation files during the audit.

| Phase | Work | Depends on | Evidence required before synthesis |
|---|---|---|---|
| A0 | Capture baseline, inventory, dependency map, and existing check results. Separate release artifacts from checkout behavior. | Planning complete | Coverage ledger, environment record, check commands, and unresolved dependencies. |
| A1 | Parallel reviews of scientific trust; ownership and recovery; agent enforcement and stopping behavior. | A0 | Status-transition map, controlled cases, state before and after, and host conditions. |
| A2 | Parallel reviews of architecture and distribution; scientific data and compute; interface and public presentation. | A0; use A1's meaning of evidence and status | Source traces, isolated installation results, scientific data comparisons, host observations, and image review matrix. |
| A3 | Cross-check consequential findings and run complete researcher and agent journeys. | A1 and A2 | Reproduction on the unchanged baseline, contrary evidence considered, and explicit separation of product defects from test defects. |
| A4 | Rank root causes and propose a repair sequence. | A3 | Issue register, coverage statement, public-claim corrections, and validation criteria for each proposed repair. |

A1 and A2 are separate scheduling waves because three worker slots are available. Independent A2 preparation can proceed while an A1 report finishes. The lead reviewer owns boundary cases, source-of-truth verification, and conflicting reports. A worker self-report alone does not establish a result.

Do not preassign implementation PRs before the findings establish what must change. The final audit will identify independent repairs and repairs that depend on others.

## First investigations

The checkboxes in this original scenario list are retained as planning requirements. The executed subset, controlled substitutes, and remaining native/live observations are recorded in the [coverage ledger](2026-12-23/coverage.md), including a disposition for each complete journey.

### A1. Scientific trust, ownership, and agent operation

- [ ] Enumerate every supported route that creates or changes `verified`, including individual and batch recording, proposals, curator updates, loop outcomes, UI actions, and imported Markdown. Distinguish raw human edits from automated promotion. Start with `mcp_knowledge.py:125`, `service_knowledge.py:600`, and `loop.py:221`. Record which routes run numerical checks and which run independent review. Compare this with `README.md:96`.
- [ ] Use evidence for calculation A while requesting verification of proposition B. Also test missing evidence, vacuous checks, changed source or conventions, conflicting receipts, and an obsolete artifact. A passing result must preserve the documented relationship between the proposition, its computation, its assumptions, and its evidence. Record any weaker guarantee accurately.
- [ ] Exercise all four claim kinds. Include an imported theorem, an external measurement, a locally reproduced benchmark, and an unresolved question. Check citation identity separately from whether a source supports the attributed proposition. Apply ADR 0001's explicit limits on external-paper review.
- [ ] Control independent-verifier outcomes, including disagreement, malformed output, timeout, and incomplete evidence. Observe the persisted claim and the visible status after each outcome. Confirm that a failed or absent review cannot be presented as completed review.
- [ ] Interleave a human edit, an agent draft update, curator edge changes, a proposal acceptance, and a batch import. Include stale context. The documented protected text must survive, and conflicts must remain visible. Reuse `tests/test_kg_storage_workflow.py` and existing workbench ownership cases before adding a new probe.
- [ ] Undo an import and a deletion after a neighbor or the target has changed. Check restored files, edges, ownership, and conflict handling. Rebuild derived state from tracked claims in a fresh clone. Judge recovery against ADR 0002's distinction between canonical files and machine-local history.
- [ ] Change an assumption, a source calculation, and a cited reference separately. Verify dependency-direction and staleness behavior. Keep rhetorical citations distinct from actual prerequisites. Check that archived or refuted work remains discoverable without reentering active verification queues incorrectly.
- [ ] Run the same bounded research request with host hooks present and absent. Check conventions, backtracks, context sufficiency, worker termination, child-process cleanup, repeated failures, and resource caps. Separate deterministic enforcement from prompt-dependent compliance.

### A2. Architecture, data, installation, and interface

- [ ] Map package imports, shared models, adapters, and persistence formats. Trace representative CLI, MCP, browser, VS Code, and background-worker operations to their common implementation. Identify divergent policy and duplicated state rather than grading file size alone.
- [ ] Build the root distribution, supported subpackage distributions, and extension in isolated directories. Install without the source checkout on the import path. Exercise initialization, diagnostics, tool discovery, and the first useful view. Confirm templates, hooks, prompts, frontend assets, and registry data are present.
- [ ] Exercise client registration with a named client and automatic detection, with unrelated existing configuration, multiple workspaces, a second invocation, and missing optional tools. Compare outcomes with `docs/install-agent.md`. Use temporary configuration roots so audit runs do not alter the user's active setup.
- [ ] Use small arrays with independently known values for one-dimensional, multidimensional, categorical, sparse, duplicate-coordinate, singleton, and empty studies. Check slicing and comparison without silent averaging or coordinate overwrite. Vary numerical cutoffs separately from physical parameters.
- [ ] Test all advertised data formats and complex projections against independent expected values. Check axes, labels, missing values, phase conventions, log-scale restrictions, and tolerance coloring. Verify that a green display represents the documented check rather than merely a finite number.
- [ ] Exercise declarative views and custom inspectors. Discovery must not execute code. An explicit run must obey its documented process and path boundaries. Check errors, timeouts, cancellation, and returned figure paths in both browser and VS Code clients.
- [ ] Exercise Slurm submission uncertainty, rejected jobs, retry, cancellation, lost connections, and partial output transfer. Observe whether repeated actions create duplicate work or corrupt completed output. Local simulations establish adapter behavior only. Real scheduler outcomes require a separate live observation.
- [ ] Test reference-aware cleanup with disposable binary files, active references, pinned runs, leases, newly added references, and stale plans. Confirm quarantine and restoration, path confinement, and conflict reporting. Preserve all existing scientific data.
- [ ] Check trust handling for untrusted workspaces, local HTTP requests, workspace paths and symlinks, displayed HTML and SVG, subprocess arguments, and inspector environments. Match the implemented restrictions to `SECURITY.md` and public claims.
- [ ] Drive a complete task in the actual browser and VS Code interfaces. Read a claim, find its assumptions and evidence, inspect an unconverged result, compare runs, quote or focus it in the agent, review a proposed change, and undo it. Include the documented clipboard fallback.
- [ ] Measure loading, navigation, memory, data slicing, and cancellation responsiveness at representative project and dataset sizes. Record workload, hardware, repetitions, and the unchanged baseline. Use existing documented thresholds where available. Do not invent a pass threshold after observing a result.

Use these existing checks and entry points before building new probes. Line numbers refer to the planning baseline.

| Case | Starting evidence |
|---|---|
| Claim status and independent review | `packages/lemmata-cli/src/lemmata_cli/mcp_knowledge.py:125`, `packages/lemmata-kg/src/lemmata_kg/loop.py:221`, `tests/test_workbench_phase1.py:101` |
| Conflicting edits and undo | `packages/lemmata-kg/src/lemmata_kg/engine.py:1601`, `tests/test_kg_storage_workflow.py:393` |
| Wheel contents and installation | `packages/lemmata-cli/hatch_build.py:31`, `.github/workflows/release.yml:56`, `scripts/check_release_readiness.py` |
| Client configuration preservation | `packages/lemmata-cli/src/lemmata_cli/client_config.py:145` |
| Complex arrays and explicit multidimensional slices | `tests/test_dataset_browser.py:67`, `tests/test_dataset_browser.py:110` |
| Uncertain Slurm submission | `packages/lemmata-hpc/src/lemmata_hpc/adapter.py:843` |

## Public presentation and image review

Create a promise-to-evidence table with the exact wording, intended audience, host and version conditions, implementation path, available evidence, and recommended wording if the promise exceeds the evidence.

Evaluate whether a newcomer can explain Lemmata's purpose, choose an installation path, understand what `verified` means, and reach a useful research result. Evaluate whether an agent can do the same from the installation runbook and generated instructions. Keep human comprehension judgments separate from automated checks. Do not call agent role-play a real user study.

Review these six image types in both dark and light themes. The preceding reading inspected all twelve images. This audit will validate their implications against the product.

| Image pair | Primary question |
|---|---|
| `hero-overview` | Does the overview explain the central benefit and the meaning of provenance, causal relationships, and approval? |
| `workflow-overview` | Does automation depend on host integration, configuration, or voluntary agent actions that the diagram should state? |
| `knowledge-map` | Do displayed status, edges, equations, and figures accurately represent the example and remain understandable at realistic project sizes? |
| `compute-matrix` | Do coordinates, numerical cutoffs, values, and convergence indicators agree with the underlying dataset and criteria? |
| `compute-data` | Does the shown complex-array inspection match native behavior and the advertised supported formats? |
| `frontier-loop` | Do stopping limits, independent review, and status changes match actual terminal-loop behavior? |

For every image, record whether it is an explanatory illustration, rendered demonstration, or native-host capture. Trace its data and generation path. Check equations and numerical values, captions, alt text, normal README display size, contrast, cropping, theme selection, and consistency with current UI terminology. A rendered demo can be appropriate marketing material, but its evidence does not establish native-host interactions.

Assess the information order and installation choices, not merely sentence quality. Separate current benefits from architectural aspirations. Propose an improved README outline, specific claim corrections, and an image revision brief where warranted. Do not regenerate images or rewrite public material during the audit.

## Complete journeys and evidence standard

Cross-check at least these journeys across the relevant components.

1. A new standalone user installs the released package, initializes a general-physics workspace, records a small calculation, and inspects its evidence.
2. An existing Acpira and VS Code user changes an assumption, sees affected conclusions, verifies a revised result, reviews an update, and recovers from an unwanted change.
3. A theoretical project imports a load-bearing literature result, links a proof, records a counterexample, and preserves the rejected direction.
4. A numerical project compares solvers or cutoffs in a multidimensional study, inspects complex data, and distinguishes missing checks from convergence.
5. A bounded unattended or remote job encounters failure and resumes without losing protected work or misrepresenting completion.

Attach commands or actions, fixtures, versions, relevant logs, and observed files or UI states to each result. Reuse existing tests and evaluations where they establish the desired behavior. Add a small reproducible probe only for a material gap. Avoid a second parallel test framework.

Classify evidence as source inspection, deterministic test, controlled integration, real-host observation, or external live observation. The roadmap's Unit, Live, UX, and Dogfood labels must cite evidence of the matching kind. A mock cannot satisfy a live requirement. A screenshot cannot establish an interactive action.

Record unavailable hosts, release services, model access, Zotero, or Slurm as gaps with the exact missing observation. Browse official release and installation sources during execution before making claims about current public availability. Do not infer released behavior from this checkout.

## Final deliverables

- A concise overall assessment and ranked list of the largest issues.
- An issue register with trigger, expected and observed behavior, sources, reproduction, affected users, confidence, root cause, repair options, and validation criteria.
- A coverage ledger showing what was read, exercised, excluded, or blocked.
- A public-claim table and annotated image review, with concrete presentation recommendations.
- A repair sequence ordered by scientific impact, data-loss risk, breadth, and dependencies. Keep effort estimates separate from severity and confidence.

Finish with a project-wide consistency search for the affected concepts and guarantees. Inspect contradictory evidence before finalizing each high-impact finding. Do not treat a documented tradeoff as an accidental defect or a useful design decision as immune to reassessment.

## How Poteto mode changed this plan

- **Experience First** makes researcher and agent journeys, onboarding, and public comprehension first-class audit work.
- **Prove It Works** requires observation of real artifacts and interfaces. It separates rendered demonstrations, mocked tests, and actual host behavior.
- **Sequence Work into Verifiable Units** gives each phase a bounded scope and explicit evidence before synthesis.
- **Guard the Context Window** keeps exploration in scoped worker reports while the lead verifies authoritative sources and cross-component conclusions.

These principles were read from the corresponding leaf skills under `/Users/harry/.agents/skills/poteto-mode/bundled-skills/`. The skill's planning playbook and the user's initial request kept the original turn at planning. The later instruction to continue authorized the audit now linked above. No implementation PR, deployment, or public edit was part of either deliverable.
