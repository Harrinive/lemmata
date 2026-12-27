# Lemmata architecture

Lemmata stores canonical physics state in plain, Git-tracked files (`conventions.yaml`, `knowledge/claims/*.md`, `knowledge/BACKTRACKS.md`, solver scripts, and notebooks), with a local hash-chained event log in `.research/events.jsonl`. It plugs into existing tools (VS Code, stdio MCP clients, optional Acpira, Slurm, Zotero, and LaTeX) without forking an IDE or agent shell, and isolates storage, verification, HPC, and UI layers behind typed Python `Protocol` interfaces in `packages/lemmata-core/` so physicists can extend or swap individual components.

For the historical 117-repository ecosystem study that motivated these choices, see [docs/study/README.md](docs/study/README.md). Ongoing architectural and ontology rulings (including deferred or rejected designs and their revisit triggers) are recorded in [docs/decisions/README.md](docs/decisions/README.md).

## 1. Two-window architecture

Lemmata is designed first as a two-window setup pairing [Acpira](https://github.com/hotic/acpira) with VS Code, while keeping every core tool and visual view usable standalone through `lemmata-mcp`, the CLI, and `lemmata view`.

1. **Agent and editor layer ([Acpira](https://github.com/hotic/acpira) recommended, or any MCP client).**
   - Coding agents (`claude`, `codex`, `opencode`, or Acpira sessions) talk to `lemmata-mcp` over stdio MCP directly inside the interactive session.
   - Inside Acpira, `plugins/lemmata/` adds automatic `.agents/hooks.json` interception (`beforePrompt`, `beforeEdit`, `afterTurn`), a debounced background Knowledge Curator on `turn.ended`, a 2-minute `slurm-poll` selective pull schedule, live Quote/Verify/Focus delivery with silent prompt-context injection (`acpira_bridge.py`), two 320 px sidebar tabs (`Compute` and `Knowledge`), three statusbar launchers (`VS Code`, `Knowledge Map`, `Compute Matrix`), the `Check Provenance` message action, and two slash commands (`/verify-physics`, `/study-summary`).
   - Outside Acpira (Claude Code, Codex, Cursor, OpenCode), all `lemmata-mcp` tools, CLI commands, and Visual Workbench views work standalone, with Quote and Verify actions falling back to clipboard copy.
2. **Wide Visual Workbench (`vscode-extension/` or `lemmata view`).**
   - The VS Code extension (`lemmata.lemmata`, `standalone={false}`) and the standalone loopback server (`lemmata view`, `standalone={true}`) share one compiled React and TypeScript frontend (`@xyflow/react`, `elkjs`, offline KaTeX).
   - The extension installer verifies that Python can load the bridge. After VS Code accepts the extension, the installer writes the interpreter path to `~/.local/share/lemmata/vscode-python` with an atomic rename. A packaged install uses its own Python. A source checkout installs a separate copy in `~/.local/share/lemmata/vscode-venv`.
   - `pythonBridge.ts` tries `lemmata.pythonPath` first, then the registered interpreter and the Lemmata uv tool. Shared interpreters start in isolated mode. A successful start skips discovery of the project environment and remaining fallbacks.
   - Both frontends talk to `WorkbenchService` (`packages/lemmata-cli/src/lemmata_cli/workbench_service.py`), a facade composed from focused domain modules (`service_base.py`, `service_studies.py`, `service_inspectors.py`, `service_knowledge.py`, `service_cluster.py`, `service_hooks.py`, `service_formatting.py`, `acpira_bridge.py`, and `vscode_workspace.py`).
   - The workbench hosts two cross-file views. **Knowledge Map** renders Macro, Meso, and Micro semantic zoom, focus-cone illumination, typed card templates, a Side Inspector, compact inline quotes, one-click `Changes` revert history backed by `.research/change_history.json`, and Knowledge PR triage. **Compute and Sweep Matrix** implements a three-tier inspection stack. Tier 1 provides built-in nD inspection across **Overview & Plots**, **Explore**, **2D Heatmap** (with extra-axis pinning and a Canvas crosshair above 24 by 24 cells), **Slicer / Stepper**, **Compare & Diff**, a clickable **Run Inspector** drawer, and an in-panel **Data** browser for `.h5`, `.npz`, `.npy`, `.csv`, `.tsv`, and `.json` alongside deduplicated `vscode-h5web` links. Tier 2 renders declarative `StudyViewSpec` views from `.lemmata/views/` and `studies/views/`. Tier 3 discovers Python and Marimo inspectors under `inspectors/` via `ast.parse` and runs selected scripts on demand in a bounded subprocess.

## 2. Unified MCP server and layer boundaries

`lemmata-mcp` (`packages/lemmata-cli/src/lemmata_cli/workbench_mcp.py`) replaces legacy per-package MCP servers with one high-level stdio server built from three domain modules (`mcp_verify.py`, `mcp_compute.py`, `mcp_knowledge.py`) and shared schemas (`mcp_schemas.py`). It registers 14 local tools plus `cluster_jobs` when a Slurm cluster is configured in `lemmata.yaml` or `srunx.toml`. The local tools include `recover_pending_batch` for inspection and resumption of interrupted prepared claim batches. `tests/test_mcp_wire.py` declares the exact expected names in `MCP_SERVER_SPECS` and checks them over stdio. Tool registration remains in the domain modules; the test list is not a runtime registry. Every tool call emits structured timing and outcome traces to `lemmata_core.telemetry`.

Every core domain capability has an explicit Protocol interface in `packages/lemmata-core/src/lemmata_core/protocols.py`. The table below separates active implementations on `main` from fallback targets documented in `upstream/swap-playbooks/`.

| Layer | Active today | Protocol or boundary | Planned fallback targets (playbook-only unless noted) |
|---|---|---|---|
| **Agent shell and plugin host** | Any MCP client, plus optional `hotic/acpira` (`v2.2.4`, MIT) via `plugins/lemmata/` | Standard stdio MCP (`lemmata-mcp`) and Acpira schema-1 plugin | `deepseek-ai/deepseek-harness`, `spacering-net/codeg`, `Enderfga/claw-orchestrator` |
| **IDE and visual workbench** | VS Code (`vscode-extension/`, `vscode-h5web`, `marimo`, `LaTeX Workshop`, `Zotero`) and standalone `lemmata view` | JSON-RPC stdio bridge (`pythonBridge.ts`) and loopback HTTP `/api/rpc/*` | Standalone browser `lemmata view` |
| **Simulation provenance** | `LemmataRunStore`, `compare_runcards_intersection`, and `dataset_browser.py` in `packages/lemmata-runs` (SQLite and JSONL Run Cards, `complex128` HDF5, NPZ, NPY, CSV, and JSON slicing, optional `sillon` import) | `SimulationStoreAdapter`, `Hdf5SliceAdapter` | `gradio-app/trackio`, `glotzerlab/signac` |
| **HPC and Slurm compute** | `SrunxHpcAdapter` in `packages/lemmata-hpc` (1-RTT SSH stdin `sbatch`, `squeue`, `sacct`, optional `srunx` CLI, and `artifact_manifest.yaml` pull) | `HpcRunnerAdapter` | `SlurmMcpFallbackAdapter` (interface stub in `lemmata-hpc`, requires external MCP invoker), `glotzerlab/row` |
| **Verification gate** | `PhysicsVerificationGate` in `packages/lemmata-verify` | `VerificationGateAdapter` | Standalone CLI and pre-commit hooks |
| **Workspace cleanup** | `ReferenceAwareSweeper` in `packages/lemmata-gc` | `CleanupOracleAdapter` | `calkit` CLI and manual quarantine |
| **Living knowledge graph and loop** | `KnowledgeGraphEngine`, `BackgroundKnowledgeCurator`, `organizer.py`, `frontier.py`, `loop.py`, and `activity.py` in `packages/lemmata-kg` | `KnowledgeGraphAdapter` | `rekursiv-ai/trackinizer`, `ModernRelay/omnigraph` |
| **Literature grounding** | `ZoteroArxivAdapter` in `packages/lemmata-verify` (read-only Zotero SQLite, arXiv, and CrossRef) | `LiteratureAdapter` | `calkit` citation audit |
| **Telemetry and diagnostics** | `lemmata_core.telemetry` JSONL tracer and `lemmata logs` in `packages/lemmata-cli` | Per-source JSONL logs (`runtime`, `mcp`, `guard`, `curator`) | Standard stderr or file logging |

The `adapters` block in `lemmata.yaml` records intended stack metadata for documentation and `lemmata upstream swap-plan`. Runtime selection currently uses the active implementations in the table above.

## 3. Closed-loop research frontier, ownership, and verification

`packages/lemmata-kg/` keeps the four-kind claim ontology (`assumption`, `analytic`, `numeric`, `question`; see [ADR 0001](docs/decisions/0001-keep-four-claim-kinds-no-citation-node.md)) and separates tracked claim prose in `knowledge/claims/*.md` from local state under `.research/` (`.research/events.jsonl` under `file_lock`, `.research/change_history.json`, `.research/kg_curator_state.json`; see [ADR 0002](docs/decisions/0002-keep-claims-in-git-move-events-to-research.md)).

1. **Deterministic frontier (`frontier.py` and `lemmata frontier`).** Reads `knowledge/claims/*.md`, `.research/events.jsonl`, and optional lenses under `knowledge/lenses/` to rank `verify_queue` (outdated roots and ready prerequisites) and `explore_queue` (competing pictures, open questions, untested assumptions) alongside `ContextPacket` payloads.
2. **Bounded terminal runner (`loop.py`, `lemmata step`, and `lemmata run`).** Runs separately from interactive chat in `step`, `supervised`, or explicit-intent `autonomous` mode (`verify_lens` or `explore_question`) against `claude` or `codex` under selected local deadlines and retry/attempt caps (`--max-cycles`, `--max-probe-steps`, `--max-wall-seconds`, `--cycle-timeout-seconds`, `--max-consecutive-failures`); managed cluster admission (`--max-cluster-jobs`) and independently submitted jobs have a separate lifecycle (see [terminal loop boundaries](docs/research-loop.md)), writing exploration summaries under `.research/briefs/`.
3. **Fresh read-only verification.** Automated numeric writes retain `proposed` status and selected evidence after checks. An independent read-only verifier with no worker chat history assesses the exact statement, observable, regime, and current evidence before publication. Publication rechecks claim and evidence revisions. Local analytical and assumption recording retains the artifact-grounding contract described in [verification and review](docs/verification-review.md).
4. **Automated ownership, batch undo, and concurrency protection.** Automated writes set `curated_by` (`"agent"` or `"curator"`) so agents can refine their own `proposed` drafts directly and undo multi-claim imports as one `change_batch` entry (with post-edit hash conflict checks on revert). `verified`, `user_locked`, hand-authored, and human-edited claims stay protected behind Knowledge PR proposals across both MCP tools and background curator edges, reinforced by `expected_event_seq` and `expected_semantic_sha256` fences.

## 4. Deployment topology

Lemmata supports 1-machine, 2-machine, and 3-machine setups.

```mermaid
flowchart LR
    LAPTOP["Laptop or Desktop\nVS Code + lemmata CLI + optional Acpira Desktop + optional Zotero"]
    SRV["Optional Always-On Linux Server\nHeadless agent sessions, h5grove, Slurm watcher"]
    HPC["Optional Slurm HPC Cluster\nConfigured via ~/.ssh/config alias\nLarge .h5 stays on scratch; manifest pulls summaries"]

    LAPTOP <-->|"SSH port forwarding or Acpira SSH"| SRV
    LAPTOP <-->|"SSH stdin sbatch + selective rsync"| HPC
    SRV <-->|"SSH stdin sbatch + selective rsync"| HPC
```

All remote connections reference aliases in `~/.ssh/config`. Keep private hostnames, usernames, allocation IDs, and credentials outside Git in `~/.ssh/config` and `~/.config/lemmata/`.

## 5. Packaging and asset bundling

Lemmata ships in three build targets.

1. **Unified root distribution (`lemmata`).** Built from root `pyproject.toml` via Hatchling (`hatch_build.py`), bundling all eight `lemmata_*` packages and runtime assets (`templates/`, `hooks/`, `plugins/lemmata/`, `stack.yaml`, `scripts/h5grove_server.py`, `upstream/registry.yaml`, `upstream/status.json`, `upstream/swap-playbooks/`, `docs/study/02-repo-audits/_scores_index.json`).
2. **Modular subpackages (`packages/lemmata-*`).** Each of the eight workspace packages builds as its own wheel (`uv build --all-packages`). `lemmata-cli` and `lemmata-upstream` bundle their runtime assets via Hatchling build hooks so installed wheels work outside a git checkout.
3. **VS Code extension (`vscode-extension/`).** Compiled via `scripts/build_canvas_bundle.mjs` (`esbuild --legal-comments=linked`) and packaged into a `.vsix` file via `npm run package`.

## 6. Safety and security controls

1. **Gitignored scientific binary protection.** `hooks/guard_gitignored_binaries.py`, `plugins/lemmata/guard_hook.py`, `lemmata_core.write_guard`, and `WorkbenchService.check_permission_guard` block destructive `rm`, `unlink`, `find -delete`, `git worktree remove`, and `git clean` commands, including chained, piped, and wrapped invocations, when gitignored `.h5`, `.hdf5`, `.npz`, `.zarr`, `.ckpt`, or `.jld2` files exist.
2. **SSH and Slurm boundary validation.** `validate_ssh_target` rejects leading-dash option injection and shell metacharacters across `lemmata-hpc` and `WorkbenchService`, passes `--` before host aliases, enforces a 15-minute auth-failure circuit breaker, quotes container arguments with `shlex.quote`, and restricts `rsync` pulls to a dedicated local output folder without `--delete`.
3. **VS Code trust and path confinement.** `vscode-extension/src/extension.ts` enforces `vscode.workspace.isTrusted` before spawning Python, confines `vscode://` URI opens to currently open workspace folders, and resolves real paths with `fs.realpathSync` to block symlink escapes.
4. **Loopback web viewer hardening.** `lemmata view` binds to `127.0.0.1` by default, requires `--allow-remote` for non-loopback binds, rejects DNS-rebinding `Host` headers, applies strict CSP sandboxing to `.html`, `.htm`, `.xhtml`, `.xml`, and `.svg` workspace files, blocks `.env`, `.git`, and key files on `/api/file`, and enforces loopback `Origin` and JSON `Content-Type` on `/api/rpc/*`.
5. **Reversible reference-aware cleanup.** `lemmata-gc` scans LaTeX files, `calkit.yaml`, active knowledge graph claims, pinned runs, and cluster leases, requires two-phase SHA-256 plan tokens, quarantines files to `.research/trash/`, and confines `restore_trash` targets inside the workspace root.
6. **Verification and write-fence integrity.** `lemmata-verify` checks caller-owned SHA-256 verification contracts, `ASSERT_CONVENTION` locks, NaN/Inf, and numerical invariants, keeping `scqubits` pitfall checks opt-in to superconducting-qubit conventions. `lemmata step` and `lemmata run` perform deterministic preflight and post-run text checks. Their prompt rules do not intercept arbitrary filesystem writes: protected claims are enforced through managed mutation routes, and `contracts/` or scientific-binary write interception depends on a configured native host guard. Native host callback and sandbox behavior requires separate verification.
7. **Data browser and custom inspector confinement.** `service_inspectors.py` and `dataset_browser.py` confine all dataset reads and view writes inside the workspace root, reject `.git`, `.env`, and key files, load `.npy` and `.npz` archives with `allow_pickle=False`, validate view IDs strictly within `.lemmata/views/`, discover `inspectors/*.py` scripts via `ast.parse` without executing user code, and run selected inspectors on demand in a timeout-bounded, shell-free subprocess with a filtered environment and `MPLBACKEND=Agg`.
