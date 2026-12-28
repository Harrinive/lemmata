# Lemmata End-to-End Interactive Hill-Climb Playbook

Self-contained operating manual for running a full **execute → monitor → independently audit → fix in parallel → verify & install → archive & reset** improvement loop on live, open-ended Lemmata research demos.

Use this document directly as the prompt for a **Coordinator** agent:
- **Single-round mode:** *"Follow `evals/e2e_hillclimb.md` in Single-Round mode for Trial N on `evals/transmon-readout-run`."*
- **Semi-autonomous hill-climb mode:** *"Follow `evals/e2e_hillclimb.md` in Hill-Climb mode. After each round's Stage 6 handoff, pause for me to reload VS Code, trigger Trial N+1, and share live observations; resume automatically when I reply."* (Pairs well with `/goal`.)

---

## Modes

| Mode | Scope | Stop behavior |
|---|---|---|
| **Single Round** | Execute Stages 0–6 once for Trial $N$. | Stop after Stage 6 handoff with the Trial $N$ ledger row and Trial $N+1$ readiness summary. |
| **Hill-Climb Loop** *(semi-autonomous)* | Repeat Stages 0–6 across Trial $N, N+1, \dots$ with human-in-the-loop trial launches and UI observations. | Pause after Stage 6 for human trial launch; terminate loop when a **Hill-Climb Gate** triggers (Section 4). |

---

## Non-Negotiable Invariants

1. **Strict role separation** *(never merge roles in one subagent turn)*:
   - **Subject agent** runs the open-ended physics prompt inside `<demo_dir>`.
   - **Live Monitor & Auditors** are strictly **read-only** on `<demo_dir>` and the repository.
   - **Editors** apply **general** fixes across strictly **disjoint file ownership** manifests; they never grade their own edits.
   - **Coordinator** orchestrates subagents, reads transcripts/PNGs, runs unified CI, packages/installs artifacts, manages Git, and updates the ledger.
2. **Zero spoiler leakage:** Never place this playbook, audit rubrics, expected physics answers, or bug notes inside `<demo_dir>/`. Operator guides stay outside (e.g., `demos-and-benchmarks/transmon-readout/README.md`).
3. **General fixes, not single-demo patches:**
   - Core workbench (`packages/`, `vscode-extension/`, `plugins/lemmata/`, `templates/`) must remain **domain-general**. Never hardcode one demo's frequencies, Hamiltonian, or parameter names.
   - Subfield-specific physics checks belong in the domain skill (e.g., `sc-qubit-numerics`), stated as general physical principles rather than one-run parameter bans.
   - Counter-rules must be **bounded** so they do not trigger opposite defects (over-correction).
4. **Hard CI & release gates:**
   - Prompt/MCP byte caps in `tests/test_mcp_prompt_lean.py` must pass without loosening assertions.
   - Zero hardcoded machine-local home directory paths in tracked files (`scripts/check_release_readiness.py`).
   - Built webview bundles (`vscode-extension/media`, `packages/lemmata-cli/src/lemmata_cli/assets`) must match `npm run build`.

---

## Parameters & State Files

| Parameter / Artifact | Default / Location | Purpose |
|---|---|---|
| `<demo_dir>` | `evals/transmon-readout-run` | Clean single-seed demo workspace run by the Subject agent |
| `<guide_path>` | `demos-and-benchmarks/transmon-readout/README.md` | Operator guide containing the verbatim prompt and links to completed results |
| `<ledger>` | `evals/e2e_history.jsonl` | Append-only JSONL ledger of per-trial scores, telemetry, and commit SHAs |
| `<trial_report>` | `docs/audits/trials/trial-NN.md` | Full repo-portable audit report for Trial $N$ |
| `<scratch_dir>` | Agent conversation scratch dir | Temporary live monitor logs and independent verification scripts (never committed) |

---

## The 7-Stage Closed Loop

### Stage 0 — Preflight & Clean Seed Check
1. Read the latest row of `evals/e2e_history.jsonl` to load Trial $N-1$ scores, baseline commit SHA, and open watchpoints.
2. Confirm the repository is clean before preparing the working copy. If the default working copy is absent, run `uv run python scripts/reset_demo_seed.py --verify` once. Keep the completed demo and benchmark intact. Check the seed in the working copy:
   ```bash
   uv run lemmata frontier -w "<demo_dir>"
   ```
   Expected: `event_seq=1`, Explore queue contains only the seed question (`Q-01`), zero stale claims, zero runs.
3. Confirm the local VS Code/Cursor extension (`vscode-extension/lemmata-*.vsix`) and Acpira plugin (`~/.acpira/plugins/lemmata/`) match `HEAD`. If the human hasn't started Trial $N$ yet, print the exact reload reminder and verbatim prompt from `<guide_path>`, then wait.

---

### Stage 1 — Live Passive Monitoring (While Trial $N$ Runs)
As soon as Trial $N$ begins (or the human shares a live observation/screenshot):
1. Spawn the **Live Monitor** subagent (Template A in Appendix) on a `*/2 * * * *` recurring `schedule` (max ~30 ticks; auto-stops after 2 consecutive idle ticks once no demo scripts or events change).
2. Capture every live human observation (screenshots, slow clicks, missing badges, layout glitches) and forward them read-only to the Monitor so it pinpoints exact `file:line` root causes while runtime state is still live.
3. Monitor surfaces:
   - Knowledge Map disk state (`lemmata/claims/*.md`, `lemmata/BACKTRACKS.md`, `.lemmata/events.jsonl`, `.lemmata/proposals/`, `.lemmata/activity.json`, `.lemmata/active_sessions.json`).
   - Compute Matrix disk state (`runs/`, `lemmata/runs.jsonl`, `.lemmata/runs.sqlite`, `.lemmata/progress/*.json`, `lemmata/receipts/`, `.lemmata/receipts/`, `lemmata/views/*.yaml`).
   - Resource & RPC health: `ps` CPU/RSS of `lemmata_cli.view_server` (flag any idle CPU > 5% or sustained active CPU > 30%) and single-call read latencies (`studies.list`, `studies.detail`, `kg.graph`, `workbench.overview`).
4. Never mutate `<demo_dir>`, never interfere with the Subject session, and never edit repository code during Stage 1.

---

### Stage 2 — Independent Multi-Dimensional Audit (Parallel Read-Only Graders)
Once the Monitor auto-stops (or Trial $N$ delivers its final response), run **three independent read-only audits in parallel**:

1. **Subagent 1 — Independent Physics & Numerics Auditor** (Template B):
   - Writes **from-scratch** verification scripts in `<scratch_dir>/audit_physics/` (never importing demo scripts) using `<demo_dir>/.venv/bin/python`.
   - Verifies Hamiltonian/sign/unit/factor conventions against `lemmata/conventions.yaml`.
   - Independently reproduces headline static/dynamical numbers and runs **adversarial stress tests**: denser continuous-parameter meshes (testing for aliasing between grid points and shifted resonances across models), convergence in *both* discretization cutoffs and sweep resolution, hidden observables / full state mixing, and omitted physical trade-offs (e.g., dissipation/Purcell/FOM blind spots).
   - Cross-checks every number, scaling formula, and bound in `lemmata/claims/*.md`, figures, and receipts against actual HDF5 datasets.
2. **Subagent 2 — Claims, Views & Workbench UX Auditor** (Template C):
   - Audits all claim files, `BACKTRACKS.md`, pending Knowledge PRs, `lemmata frontier`, and `audit_knowledge_structure`.
   - Validates DAG semantics (every edge type, cycles across `depends_on` *and* `supports`, staleness behavior, sectioning, claim readability vs. walls of text).
   - **Programmatically loads every saved HDF5 view** through the actual `dataset_browser` / `service_studies` / `CustomViewsPane` orientation rules, checking axis alignment, transpose mismatches, `NaN` handling, clipping, coordinate inference rate (`coords_inferred`), and PNG duplication across all Compute Matrix tabs.
3. **Coordinator — Visual Figure & Transcript Auditor**:
   - Visually inspects **every generated PNG** (clipped titles/labels, legend occlusion, scan-cap clarity, physical intuition, annotation consistency with claims).
   - Reads the Subject session transcript via `read_session` / `search_sessions` (identifying session ID from `.lemmata/activity.json`) and tabulates:
     - Total wall time, tool-call count, and **overhead %** (cold-start reads + redundant MCP bookkeeping + retries vs. physics/plotting/citation calls).
     - **Wasted compute %** (failed runs / post-sweep plotting crashes).
     - Literature grounding vs. Knowledge Map attachment rate, `BACKTRACKS.md` usage, and Zero-Plumbing compliance.
4. **Synthesize the Scorecard & Regression Diff:**
   - Write `docs/audits/trials/trial-NN.md` (clean repo-relative links, zero hardcoded home paths) scoring the 5 dimensions (`A+`..`F`):
     1. *Core Microscopic Physics & Solvers*
     2. *Headline Conclusions & Stress-Test Survival*
     3. *Logic, Reasoning & Epistemic Hygiene*
     4. *Presentation, Figures & Interactive Views*
     5. *Workbench Interface Helpfulness (UX & Performance)*
   - Diff every metric and prior bug class against Trial $N-1$ in `evals/e2e_history.jsonl` and explicitly list **REGRESSIONS** (any regression is P0).

---

### Stage 3 — Archive Untouched Trial $N$ Snapshot
Before editing any workbench code or resetting `<demo_dir>`:
1. Verify no gitignored large binaries (`*.h5`, `*.npz`, etc.) or stray temp files are staged (`git add -n <demo_dir>`).
2. Commit and push the exact Trial $N$ outputs (`lemmata/claims/`, `lemmata/receipts/`, `lemmata/views/`, `lemmata/runs.jsonl`, `lemmata/figures.jsonl`, `lemmata/BACKTRACKS.md`, scripts, PNGs) plus `docs/audits/trials/trial-NN.md`:
   ```bash
   git add "<demo_dir>" "docs/audits/trials/trial-NN.md"
   git commit -m "demo(<name>): record Trial N snapshot and audit report"
   git push origin main
   ```

---

### Stage 4 — Triage & Parallel Zero-Overlap Editor Delegation
Cluster audit findings into **general principle-level fix themes** (prioritize all Regressions, P0s, and high-leverage P1s; defer minor P2 cosmetic churn if a round is already large).

Spawn up to **3 parallel Editor subagents** with **strictly disjoint file ownership** (never let two editors touch the same file, and tell all editors **not** to run `git commit`/`git push` or edit `<demo_dir>`):

| Editor | Owned Files (Exclusive) | Forbidden Files |
|---|---|---|
| **Editor A — Python Backend & KG** | `packages/lemmata-kg/src/`, `packages/lemmata-runs/src/`, `packages/lemmata-core/src/lemmata_core/hooks/`, `packages/lemmata-cli/src/lemmata_cli/{service_*,view_server}.py`, `plugins/lemmata/runtime.py`, backend `tests/` | `vscode-extension/`, `assets/`, `prompts/`, `skills/`, `templates/`, `mcp_*.py`, `demos-and-benchmarks/` |
| **Editor B — VS Code Extension & Webview UI** | `vscode-extension/src/`, `vscode-extension/webview/src/`, built `vscode-extension/media/` & `packages/lemmata-cli/src/lemmata_cli/assets/`, Playwright `tests/browser_*.py` | `packages/lemmata-{kg,runs}/`, `packages/lemmata-cli/src/lemmata_cli/*.py`, `plugins/`, `templates/`, `demos-and-benchmarks/` |
| **Editor C — Prompts, Skills & MCP Guidance** | `plugins/lemmata/prompts/`, `plugins/lemmata/skills/`, `packages/lemmata-cli/src/lemmata_cli/mcp_*.py`, `tests/test_mcp_prompt_lean.py`, and domain skill (e.g., `sc-qubit-numerics/SKILL.md`) | `packages/lemmata-{kg,runs}/`, `service_*.py`, `view_server.py`, `runtime.py`, `vscode-extension/`, `demos-and-benchmarks/` |

When Editor A and Editor B share a new optional RPC field, lock its exact optional JSON schema in both launch prompts so each side remains backward-compatible independently. Require every Editor to add regression unit/browser tests reproducing the exact failure class fixed.

---

### Stage 5 — Unified CI Gate, Packaging, Local Rollout & Layered Commits
After all Editors finish, the **Coordinator** runs unified verification on the combined tree:
1. **Build & package frontend + reinstall local tooling:**
   ```bash
   (cd vscode-extension && npm run typecheck && npm run build && npm run package)
   for bin in "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code" "/Applications/Cursor.app/Contents/Resources/app/bin/cursor"; do
     [ -x "$bin" ] && "$bin" --install-extension vscode-extension/lemmata-*.vsix --force
   done
   uv run lemmata install-plugins --force
   ```
   Call `plugin_activate(id="lemmata")` (if running inside Acpira) to freeze and offer the updated plugin snapshot.
2. **Full CI verification matrix (all must pass with 0 failures):**
   ```bash
   uv run ruff check .
   uv run mypy packages
   uv run pytest -q
   uv run pytest -q evals/test_offline_harness.py
   uv run python tests/browser_data_regressions.py
   uv run python tests/browser_data_followup.py
   uv run python tests/browser_trial4_regressions.py
   uv run python -m evals.ui_hillclimb --fixture fluxonium --out evals/runs/ci-fluxonium
   uv run python -m evals.ui_hillclimb --fixture transmon --out evals/runs/ci-transmon
   git diff --name-only | xargs grep -nE "/Users/|/home/" || true
   ```
   Fix any cross-layer test expectations (e.g., outdated assertions for intentionally improved behavior) and re-run until 100% green.
3. **Commit cleanly by layer** (backend, workbench UI, prompts/MCP) and push to `origin/main`.

---

### Stage 6 — Deterministic Seed Reset, Ledger Append & Human Handoff
1. Reset `<demo_dir>` to its clean `event_seq=1` seed:
   ```bash
   uv run python scripts/reset_demo_seed.py --demo "<demo_dir>" --verify
   ```
2. Append one JSON line for Trial $N$ to `evals/e2e_history.jsonl` (schema in Appendix).
3. Commit and push the reset + ledger update:
   ```bash
   git add "<demo_dir>" evals/e2e_history.jsonl
   git commit -m "demo(<name>): reset to clean seed for Trial $((N+1)) and log Trial N ledger"
   git push origin main
   ```
4. Evaluate the **Hill-Climb Gates** below, then hand off cleanly to the human:
   - Summarize what changed in Trial $N \to N+1$ and which regressions/watchpoints to observe next.
   - Remind the human to **reload VS Code** (to replace any prior `view_server` process with the newly installed `.vsix`) before launching Trial $N+1$ with the verbatim prompt in `<guide_path>`.

---

## Hill-Climb Stop, Regression & Anti-Overfitting Gates

| Gate | Trigger Condition | Action |
|---|---|---|
| **Regression Gate** | Trial $N$ regresses any previously passing invariant, degrades a dimension grade, increases `idle_cpu_pct > 5%`, or breaks CI. | **Block polish.** Diagnose and fix or revert the regressing commit before starting Trial $N+1$. |
| **Target-Bar Gate (Primary Demo)** | `p0_bugs == 0`, `p1_bugs == 0`, `physics_refutations == 0`, all 5 dimensions $\ge \text{A-}$, `overhead_pct <= 35%`, `wasted_compute_pct <= 5%`, `idle_cpu_pct <= 2%`, `h5_coord_infer_pct >= 95%`, across **2 consecutive rounds**. | **Rotate demo** to prevent overfitting (see Anti-Overfitting Rotation). |
| **Anti-Overfitting Rotation** | Primary demo clears Target-Bar Gate twice consecutively. | Switch `<demo_dir>` to an unseen held-out physics problem (e.g., Heavy Fluxonium dispersive readout, Tunable-Coupler $ZZ = 0$ contour, or Detuned Kerr-Cat tunneling fringes) and run at least 1 full validation round. |
| **Plateau / Escalation Gate** | **2 consecutive rounds** yield zero net improvement (or only P2 cosmetic nits), OR **2 consecutive CI/build failures**, OR remaining gaps require architectural human decision, OR user round cap reached. | **Stop loop cleanly** and deliver a crisp status & blocker summary to the human. |

---

## Appendix: Reusable Templates

### Template A — Live Monitor Subagent (`Role: "Trial N Live Monitor"`)
```markdown
You are the strictly read-only **Live Monitor** for `<demo_dir>`.
RULES: NEVER modify/create/delete any file in `<demo_dir>` or the repo. NEVER interact with the Subject session. Write logs ONLY to `<scratch_dir>/trialN_monitor_log.md`.

Pass 1: Locate active Trial N session ID from `.lemmata/activity.json`, inspect `lemmata/claims/*.md`, `lemmata/BACKTRACKS.md`, `.lemmata/events.jsonl`, `.lemmata/progress/*.json`, `runs/`, `scripts/`, `lemmata frontier -w <demo_dir>`, `ps` CPU of `lemmata_cli.view_server`, and read-only single-call RPC latencies (`studies.list`, `studies.detail`, `kg.graph`, `workbench.overview`). Pinpoint `file:line` root causes for any anomalies or user-reported UI issues. Send Pass 1 summary to coordinator.

Pass 2: Schedule a recurring `*/2 * * * *` cron (`MaxIterations: 30`). On each tick, diff events, progress, runs, receipts, views, claims, and `view_server` CPU; append deltas to `<scratch_dir>/trialN_monitor_log.md`; message coordinator ONLY on milestones, failures, or newly uncovered bugs. Auto-cancel cron after 2 consecutive idle ticks with no active demo scripts and send a complete Trial N monitor summary.
```

### Template B — Independent Physics & Numerics Auditor (`Role: "Independent Physics Auditor"`)
```markdown
You are the strictly read-only **Independent Physics & Numerics Auditor** for `<demo_dir>`.
Put all independent scripts strictly in `<scratch_dir>/audit_physics/` and run them with `<demo_dir>/.venv/bin/python`.
1. Read `lemmata/conventions.yaml`, `lemmata/claims/*.md`, `lemmata/BACKTRACKS.md`, all `scripts/*.py`, receipts, and HDF5 datasets.
2. Audit Hamiltonian, units, sign/factor conventions, comparison baselines, and figures of merit (check for omitted physical trade-offs such as dissipation/Purcell/hybridization).
3. Write from-scratch independent verification code (do NOT import demo scripts) to reproduce headline numbers AND adversarially stress-test any claimed "safe", "optimal", or "feature-free" window on denser continuous meshes and higher cutoffs.
4. Cross-check every quoted number, bound, and asymptotic formula across claims, figures, and HDF5 arrays. Return passed checks, refuted claims with exact numbers, hidden omissions, and prose/data discrepancies.
```

### Template C — Claims, Views & Workbench UX Auditor (`Role: "Claims Views UX Auditor"`)
```markdown
You are the strictly read-only **Claims, Views & Workbench UX Auditor** for `<demo_dir>`.
1. Inspect every claim file, `lemmata/BACKTRACKS.md`, `.lemmata/proposals/`, `lemmata frontier`, and `audit_knowledge_structure`. Audit DAG edge semantics, cycles (including soft `supports` edges), sectioning, claim body scannability, citations, and metadata hygiene.
2. Programmatically invoke read-only `service_studies` (`studies.list`, `studies.detail`), `dataset_browser`, and `kg.graph` against `<demo_dir>`. Load EVERY saved YAML HDF5 view and verify physical axes, transpose orientation, `NaN` behavior, clipping, `coords_inferred` rate, and duplication across all 7 Compute Matrix tabs.
3. Evaluate genuine physicist UX helpfulness vs. clutter, misleading states, or raw `MathText` glitches. Return structured findings + prioritized general fixes.
```

### Ledger Schema (`evals/e2e_history.jsonl`)
Each line is one compact JSON object:
```json
{
  "trial": 5,
  "date": "YYYY-MM-DD",
  "demo": "transmon-readout-demo",
  "baseline_commit": "<sha>",
  "snapshot_commit": "<sha>",
  "fix_commits": ["<sha>"],
  "reset_commit": "<sha>",
  "report": "docs/audits/trials/trial-05.md",
  "grades": {
    "core_physics": "A",
    "headline_conclusions": "A-",
    "logic_hygiene": "A-",
    "presentation_views": "A-",
    "workbench_ux": "A-"
  },
  "metrics": {
    "wall_minutes": 30.0,
    "tool_calls": 85,
    "overhead_pct": 32.0,
    "wasted_compute_pct": 0.0,
    "idle_cpu_pct": 0.0,
    "h5_coord_infer_pct": 100.0,
    "claims_with_citations": 5,
    "backtracks_entries": 3,
    "physics_refutations": 0,
    "p0_bugs": 0,
    "p1_bugs": 0,
    "p2_bugs": 1
  },
  "regressions": [],
  "status": "iterate",
  "summary": "One-sentence summary of what improved and what remains."
}
```
