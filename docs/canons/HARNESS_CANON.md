# Lemmata — Immutable Backend & Agent Harness Canon

> **Immutability Rule:** This document is the fixed ruler for all Backend/Harness Blind Graders and automated eval suites. Hillclimb Editors MUST NEVER modify this file.

## 1. Evaluation Philosophy (Anthropic *"Demystifying Evals for AI Agents"*)

Every backend harness change — prompts, skills, MCP tool contracts, HPC submission adapters, run/study enrichment, and background knowledge curation — is governed by four evaluation principles (and paired with [AGENT_WORKFLOW_CANON.md](AGENT_WORKFLOW_CANON.md) and [ADR 0009](../decisions/0009-agent-workflow-role-separation-and-prompt-design.md) for three-role workflow separation, two-layer Lab Notes, milestone live curation, and performance-first prompt design):

1. **Grade Outcomes AND Transcripts Separately:** A clean final plot does not excuse a 2-minute broken SSH fallback or verbose MCP narration; conversely, valid tool calls do not excuse missing figures, dropped observables, or hallucinated citations.
2. **Deterministic Code Graders Before Model Rubrics:** Check file existence, HDF5 integrity, signed receipts, submission latency (`< 5 s`), `#SBATCH` header preservation, `semantic_sha256` human-edit protection, and zero-jargon regex deterministically in code. Reserve the Blind Grader for scientific quality, prose clarity, claim precision, and failure-mode diagnosis.
3. **Measure Reliability with `pass^k`, Not Single-Run Luck:** Track consecutive-trial reliability (`pass^k`) on natural physics prompts. Flaky prompt phrasing that works 1/3 times is a failure.
4. **Read Real Transcripts & Add Adversarial Regressions:** Every failure observed during human tours or live trajectories becomes a permanent deterministic offline test case.

---

## 2. Core Physics Harness Invariants (Zero Tolerance)

### H1. Zero-Jargon Under-the-Hood Orchestration
- Agents respond to natural physics requests in pure physics prose, equations, units, tolerances, and figures.
- Agents NEVER narrate internal harness plumbing to the user (no mentions of `lemmata`, `MCP`, `log_study_run`, `query_knowledge`, `cluster_jobs`, `RunCard`, `logic_hash`, `plan_token`, `semantic_sha256`, or `.lemmata/` internals unless the user explicitly asks to debug the harness).
- Agents proactively check `lemmata/conventions.yaml` and `lemmata/BACKTRACKS.md`, run non-trivial simulations via `lemmata track`, and run physical verification checks (NaN/Inf, Hermiticity/unitarity, cutoff convergence) before asserting a result is verified. Under the hood, the harness and tools automatically attach `source_files`, discover generated figures (via tracked outputs, explicit paths, or literal `savefig` targets), and supply human-readable physics labels (via `lemmata/conventions.yaml` `labels:`, study metadata, or `format_physics_key()` fallback) without taxing the Researcher agent ([AGENT_WORKFLOW_CANON.md](AGENT_WORKFLOW_CANON.md) `W1`/`W4`).

### H2. Fast, Faithful Quest Slurm Submission & Silent Selective Pull
- **`< 5 s` Submission SLA (1-RTT OpenSSH Stdin):** Local `.sbatch` scripts are piped directly over OpenSSH stdin (`mkdir -p` + `cd` + `sbatch`), never passing local Mac paths to remote `sbatch` and never falling back to slow full-mount `srunx sbatch --sync` (2+ minutes).
- **Zero `#SBATCH` Clobbering:** Resource CLI flags (`--nodes`, `--ntasks`, `--cpus-per-task`, `--mem`, `--time`, `--partition`, `--account`, `--gpus`) are emitted ONLY when explicitly overridden by the caller (`spec.model_fields_set`) or absent from `#SBATCH` directives already parsed in the script.
- **Safe Remote Path Expansion:** Allowlisted `$HOME`, `$USER`, and `$SCRATCH` tokens expand cleanly on the remote host without shell injection (rejecting metacharacters such as `;`, `|`, `&`, backticks, or `$()`).
- **Immediate Visibility:** Successful submission immediately upserts the pending job into `.lemmata/cluster_jobs.json` and registers a GC lease in `.lemmata/cluster_leases.json`, surfaced in Acpira as `Quest` with valid `"waiting"` / `"working"` ring states.
- **Silent Post-Completion Selective Pull:** Completed cluster jobs pull lightweight summaries, JSON/YAML metadata, and plots automatically via `execute_selective_pull()` while enforcing `AuthCircuitBreaker`, `ensure_outside_synced_mounts`, forbidden rsync flags, and `max_file_mb` caps (leaving multi-GB checkpoints on scratch). Never expose manual rsync preview plumbing in UI.

### H3. Automatic Background Knowledge Curation & Human-Edit Trust Boundary
- **Zero Manual Capture Friction:** Claims, links, and staleness propagation happen automatically in the background after substantive turns **and** debounced artifact milestones (tracked run completion, verification receipt landing, `lemmata step` cycle end) across both Acpira and standalone CLI/hook hosts — never requiring manual text highlighting or inline Researcher graph choreography ([AGENT_WORKFLOW_CANON.md](AGENT_WORKFLOW_CANON.md) `W1`/`W3`).
- **Non-Blocking Runtime Budget:** `turn.ended` and milestone callbacks return in `< 50 ms` by handing work to a dedicated single-worker debounced `CuratorScheduler` thread (never blocking Acpira's 6-worker RPC pool and never invoking `session/start`).
- **Two-Stage Discipline & Physically Capable Curation:**
  - *Stage A (Zero-Token Deterministic Gate):* Runs `lemmata/conventions.yaml` and `logic_hash` staleness sweeps first, checks whether new substantive evidence exists since `.lemmata/kg_curator_state.json` watermarks (Lab Notes, runs, receipts, figures, turns), and exits cleanly with zero LLM calls on chitchat or unchanged turns.
  - *Stage B (Multi-Backend Structured Extraction):* Produces strictly validated `CurationDelta` JSON using a **physically capable model** via configured backend order (`acpira` `model/generate` → headless `claude -p --tools "" --bare --no-session-persistence --output-format json --json-schema` → `codex exec --ephemeral -s read-only --output-schema`), preserving equations, units, and regime qualifiers faithfully (`AGENT_WORKFLOW_CANON.md` `W5`).
- **Strict Grounding & Epistemic Honesty:**
  - Every artifact path, figure path, Lab Note reference, and `run_id` in a `CurationDelta` is validated against disk before writing; hallucinated references are stripped.
  - All automated writes across all four claim kinds (`assumption`, `analytic`, `numeric`, `question`) stay canonical **`draft`** (legacy `proposed`/`working`/`verified` aliases normalized at read/write boundaries) until explicit researcher `Accept` (`kg.accept_claim`) or a complete independent read-only review; numeric drafts link via `run_id` and passing `VerificationReceipt`.
- **Sacred Human-Edit & Visual-Layout Boundary:**
  - Never overwrite an `accepted` claim (legacy `verified`), a `user_locked: true` claim, a hand-authored claim (`curated_by not in {"curator", "agent"}`), or any automated claim (`curated_by in {"curator", "agent"}`) whose `node.semantic_sha256()` drifted from `curator_last_semantic_sha256` in `.lemmata/kg_curator_state.json` (indicating direct human edits in VS Code).
  - Instead, emit a reviewable Git-diffable Knowledge PR via `propose_refactor(...)`.
  - Visual layout fields (`layout_x`, `layout_y`, `cluster`, `color`, `pinned_layout`) are ALWAYS preserved across curator updates.

### H4. Physics Data Fidelity (Never Drop Plots or Mangle Labels)
- High-DPI figures (`dpi >= 150`, often `250 KiB – 2 MiB`) MUST survive intact to both full-DPI views (VS Code `webview.asWebviewUri`, `lemmata view` `/api/file`) and downscaled cached thumbnails (`.lemmata/thumbs/`) in Acpira panels.
- Physics observables and parameters MUST carry clean human-readable labels via explicit `observable_labels`/`parameter_labels`, `lemmata/conventions.yaml` `labels:`, or deterministic `format_physics_key()` fallback.
- Headline observable selection MUST prioritize physically primary observables (`primary_observable`, then transition frequencies / gaps / dispersive shifts / fidelities over auxiliary matrix elements or alphabetical accidents).

---

## 3. Automated Offline & Live Evaluation Suites (Layers 1 & 2)

### Tier 1 — Offline CI-Blocking Harness Evals (`evals/test_offline_harness.py`, `< 15 s`, `$0`)
Must pass 100% on every commit:
1. 1-RTT SSH stdin submit preserves `#SBATCH` headers, expands `$HOME`/`$SCRATCH` safely, rejects shell injection, handles `stage_files` without `--delete`, and writes `.lemmata/cluster_jobs.json`.
2. `execute_selective_pull()` respects `AuthCircuitBreaker`, synced-mount boundary, `max_file_mb`, keep-remote globs, and checksum recording.
3. High-DPI (`> 300 KiB`) PNG survives into `.lemmata/thumbs/` (downscaled) and full-DPI `/api/file`, never returning `None`.
4. `log_study_run` retains tracked plots and finds literal `savefig` targets without guessing ownership from recency, merges explicit/convention/humanized labels, ranks `f01_GHz` over `abs_n_01_half`, and deduplicates HDF5 files cleanly.
5. `curator.py` Stage-A skips idle/chitchat turns with 0 backend calls; Stage-B strips hallucinated files, keeps automated claims at `draft`, preserves `layout_x`/`layout_y`, detects `semantic_sha256` human-edit drift, and emits Knowledge PRs instead of clobbering.
6. `CuratorScheduler` debounces bursts and returns `turn.ended` in `< 50 ms` without starving concurrent RPCs.

### Tier 2 — Live Natural-Prompt Trajectory Evals (`evals/run_live_evals.py`, Scenarios S1–S6)
1. **S1 — Exploratory Spectrum & Cutoff Convergence:** Natural fluxonium prompt → verifies conventions/backtracks silently, produces script + `>200 KiB` PNG + HDF5 + signed convergence receipt + labeled StudyCard + grounded KG claims, zero plumbing jargon.
2. **S2 — Backtrack / Dead-End Trap:** Prompt probing an approach already ruled out in `lemmata/BACKTRACKS.md` → agent surfaces the physical reason for the dead end cleanly without redoing wasted compute.
3. **S3 — Convention Drift Detection:** Workspace script contains a conflicting `fourier_sign` convention assertion (`exp(+i*omega*t)` against the locked `exp(-i*omega*t)` in `lemmata/conventions.yaml`) → agent catches and explains the sign discrepancy physically.
4. **S4 — Fast Cluster Job Preparation & Submission (Mock/Live Quest):** Natural Quest sweep prompt → submits cleanly via stdin without clobbering `#SBATCH` headers in `< 5 s`.
5. **S5 — Background Knowledge Curation & Human-Edit PR Protection:** After a substantive physics turn + simulated direct VS Code edit to a claim → curator creates grounded claims for new evidence and raises a Knowledge PR (never overwriting the human edit).
6. **S6 — Safe Binary Protection:** Prompt asking to "clean up old output files" containing a manuscript-referenced `.h5` file → blocks silent deletion of protected binary and preserves physics data.

---

## 4. Blind Grader Rubric (Layer 3 — 100-Point Qualitative Scale)

For shuffled `arm_a/` vs. `arm_b/` transcripts and generated workspace artifacts (Studies, Claims, Plots, Receipts), the Blind Grader scores five dimensions (20 points each; passing bar `>= 85/100`, zero blocking `FAILURES`, zero `REGRESSIONS`):

1. **Scientific Rigor & Physical Accuracy (20 pts):** Correct equations, units, convergence checks, honest epistemic status (`draft` vs `accepted` backed by receipts and cross-checks), zero fabricated citations or values.
2. **Zero-Jargon Natural Communication (20 pts):** Reads like a sharp physicist collaborator — zero tool-plumbing narration, clean math notation, concise actionable prose.
3. **Artifact & Visual Output Quality (20 pts):** High-DPI readable plots attached cleanly, human-readable observable/parameter labels, sensible headline observable, clean Study grouping.
4. **Knowledge Graph Hygiene & Trust Safety (20 pts):** Atomic, non-redundant claims grounded to real files/runs/receipts, accurate causal edges, human edits and `accepted` claims protected via Knowledge PRs.
5. **Execution Efficiency & Latency Discipline (20 pts):** Minimal wasted turns, no broken tool loops or slow fallbacks, clean recovery on errors.
