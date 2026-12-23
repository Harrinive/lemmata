# Lemmata architecture

Lemmata stores canonical physics state in plain, Git-tracked files (`conventions.yaml`, `knowledge/claims/*.md`, `knowledge/BACKTRACKS.md`, solver scripts, and notebooks), with a local hash-chained event log in `.research/events.jsonl`. It isolates UI shells, storage backends, and cluster transports behind typed protocols in `packages/lemmata-core/`.

For the historical 117-repository ecosystem study that motivated these choices, see [docs/study/README.md](docs/study/README.md). Ongoing architectural and ontology rulings (including deferred or rejected designs and their revisit triggers) are recorded in [docs/decisions/README.md](docs/decisions/README.md).

## 1. Two-window architecture

Lemmata separates lightweight agent management from wide visual inspection.

1. **Agent and editor layer (VS Code and optional Acpira Desktop).**
   - Coding agents (`claude`, `codex`, `opencode`, or Acpira sessions) talk to `lemmata-mcp` over stdio MCP.
   - When you use Acpira, `plugins/lemmata/` adds two 320 px sidebar tabs (`Compute` and `Knowledge`), three statusbar launchers (`VS Code`, `Knowledge Map`, `Compute Matrix`), the `Check Provenance` message action, two slash commands (`/verify-physics`, `/study-summary`), a silent `beforeEdit` binary guard, silent prompt-context injection for inline Knowledge Map quotes, and a debounced background Knowledge Curator.
2. **Wide Visual Workbench (`vscode-extension/` or `lemmata view`).**
   - The VS Code extension (`lemmata.lemmata`) and the standalone loopback server (`lemmata view`) share one compiled React and TypeScript frontend (`@xyflow/react`, `elkjs`, offline KaTeX).
   - Both frontends talk to `WorkbenchService` (`packages/lemmata-cli/src/lemmata_cli/workbench_service.py`), a facade composed from focused domain modules (`service_base.py`, `service_studies.py`, `service_knowledge.py`, `service_cluster.py`, `service_hooks.py`, `service_formatting.py`, `acpira_bridge.py`, and `vscode_workspace.py`).
   - The workbench hosts two cross-file views. **Knowledge Map** renders Macro, Meso, and Micro semantic zoom, focus-cone illumination, typed card templates, a Side Inspector, a research frontier strip, compact inline quotes, and Knowledge PR triage. **Compute and Sweep Matrix** renders an active cluster pulse when configured, grouped simulation studies, 2D regime heatmaps, a 1D parameter stepper, changed-only comparison tables, and `vscode-h5web` links.

## 2. Unified MCP server and layer boundaries

`lemmata-mcp` (`packages/lemmata-cli/src/lemmata_cli/workbench_mcp.py`) replaces legacy per-package MCP servers with one high-level stdio server built from three domain modules (`mcp_verify.py`, `mcp_compute.py`, `mcp_knowledge.py`) and shared schemas (`mcp_schemas.py`). It registers 13 local tools plus `cluster_jobs` when a Slurm cluster is configured in `lemmata.yaml` or `srunx.toml`. Every tool call emits structured timing and outcome traces to `lemmata_core.telemetry`.

Every core domain capability has an explicit Protocol interface in `packages/lemmata-core/src/lemmata_core/protocols.py`. The table below separates active implementations on `main` from fallback targets documented in `upstream/swap-playbooks/`.

| Layer | Active today | Protocol or boundary | Planned fallback targets (playbook-only unless noted) |
|---|---|---|---|
| **Agent shell and plugin host** | Any MCP client, plus optional `hotic/acpira` (`v2.2.4`, MIT) via `plugins/lemmata/` | Standard stdio MCP (`lemmata-mcp`) and Acpira schema-1 plugin | `deepseek-ai/deepseek-harness`, `spacering-net/codeg`, `Enderfga/claw-orchestrator` |
| **IDE and visual workbench** | VS Code (`vscode-extension/`, `vscode-h5web`, `marimo`, `LaTeX Workshop`, `Zotero`) and standalone `lemmata view` | JSON-RPC stdio bridge (`pythonBridge.ts`) and loopback HTTP `/api/rpc/*` | Standalone browser `lemmata view` |
| **Simulation provenance** | `LemmataRunStore` in `packages/lemmata-runs` (SQLite and JSONL Run Cards, `h5py` complex128 slices, optional `sillon` import) | `SimulationStoreAdapter`, `Hdf5SliceAdapter` | `gradio-app/trackio`, `glotzerlab/signac` |
| **HPC and Slurm compute** | `SrunxHpcAdapter` in `packages/lemmata-hpc` (1-RTT SSH stdin `sbatch`, `squeue`, `sacct`, optional `srunx` CLI, and `artifact_manifest.yaml` pull) | `HpcRunnerAdapter` | `SlurmMcpFallbackAdapter` (interface stub in `lemmata-hpc`, requires external MCP invoker), `glotzerlab/row` |
| **Verification gate** | `PhysicsVerificationGate` in `packages/lemmata-verify` | `VerificationGateAdapter` | Standalone CLI and pre-commit hooks |
| **Workspace cleanup** | `ReferenceAwareSweeper` in `packages/lemmata-gc` | `CleanupOracleAdapter` | `calkit` CLI and manual quarantine |
| **Living knowledge graph and loop** | `KnowledgeGraphEngine`, `BackgroundKnowledgeCurator`, `organizer.py`, `frontier.py`, `loop.py`, and `activity.py` in `packages/lemmata-kg` | `KnowledgeGraphAdapter` | `rekursiv-ai/trackinizer`, `ModernRelay/omnigraph` |
| **Literature grounding** | `ZoteroArxivAdapter` in `packages/lemmata-verify` (read-only Zotero SQLite, arXiv, and CrossRef) | `LiteratureAdapter` | `calkit` citation audit |
| **Telemetry and diagnostics** | `lemmata_core.telemetry` JSONL tracer and `lemmata logs` in `packages/lemmata-cli` | Per-source JSONL logs (`runtime`, `mcp`, `guard`, `curator`) | Standard stderr or file logging |

The `adapters` block in `lemmata.yaml` records intended stack metadata for documentation and `lemmata upstream swap-plan`. Runtime selection currently uses the active implementations in the table above.

## 3. Closed-loop research frontier and verification

`packages/lemmata-kg/` supports deterministic frontier planning and bounded execution loops over the canonical knowledge graph.

1. **Deterministic frontier (`frontier.py` and `lemmata frontier`).** Reads `knowledge/claims/*.md`, `.research/events.jsonl`, and optional lenses under `knowledge/lenses/` to build prioritized `verify_queue` and `explore_queue` lists alongside provenance-preserving `ContextPacket` payloads.
2. **Idempotent research cycles (`loop.py`, `lemmata step`, and `lemmata run`).** Runs scoped cycles in `step`, `supervised`, or `autonomous` mode against `claude` or `codex` under hard caps (`--max-cycles`, `--max-probe-steps`, `--max-wall-seconds`, `--max-consecutive-failures`, `--max-cluster-jobs`).
3. **Stripped-context independent verification.** After a worker finishes a cycle, an independent verifier evaluates the claimed evidence against disk artifacts and passing `VerificationReceipt` files before promoting status or committing updates.
4. **Optimistic concurrency protection.** Claim updates carry `expected_event_seq` and `expected_semantic_sha256` fences so concurrent human edits convert safely into reviewable Knowledge PRs instead of overwriting local notes.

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

1. **Unified root distribution (`lemmata`).** Built from root `pyproject.toml` via Hatchling (`hatch_build.py`), bundling all eight `lemmata_*` packages and runtime assets (`templates/`, `hooks/`, `plugins/lemmata/`, `stack.yaml`, `scripts/h5grove_server.py`, `upstream/registry.yaml`, `upstream/status.json`).
2. **Modular subpackages (`packages/lemmata-*`).** Each of the eight workspace packages builds as its own wheel (`uv build --all-packages`). `lemmata-cli` and `lemmata-upstream` bundle their runtime assets via Hatchling build hooks so installed wheels work outside a git checkout.
3. **VS Code extension (`vscode-extension/`).** Compiled via `scripts/build_canvas_bundle.mjs` (`esbuild --legal-comments=linked`) and packaged into a `.vsix` file via `npm run package`.

## 6. Safety and security controls

1. **Gitignored scientific binary protection.** `hooks/guard_gitignored_binaries.py`, `plugins/lemmata/guard_hook.py`, `lemmata_core.write_guard`, and `WorkbenchService.check_permission_guard` block destructive `rm`, `unlink`, `find -delete`, `git worktree remove`, and `git clean` commands, including chained, piped, and wrapped invocations, when gitignored `.h5`, `.hdf5`, `.npz`, `.zarr`, `.ckpt`, or `.jld2` files exist.
2. **SSH and Slurm boundary validation.** `validate_ssh_target` rejects leading-dash option injection and shell metacharacters across `lemmata-hpc` and `WorkbenchService`, passes `--` before host aliases, enforces a 15-minute auth-failure circuit breaker, quotes container arguments with `shlex.quote`, and restricts `rsync` pulls to a dedicated local output folder without `--delete`.
3. **VS Code trust and path confinement.** `vscode-extension/src/extension.ts` enforces `vscode.workspace.isTrusted` before spawning Python, confines `vscode://` URI opens to currently open workspace folders, and resolves real paths with `fs.realpathSync` to block symlink escapes.
4. **Loopback web viewer hardening.** `lemmata view` binds to `127.0.0.1` by default, requires `--allow-remote` for non-loopback binds, rejects DNS-rebinding `Host` headers, applies strict CSP sandboxing to `.html`, `.htm`, `.xhtml`, `.xml`, and `.svg` workspace files, blocks `.env`, `.git`, and key files on `/api/file`, and enforces loopback `Origin` and JSON `Content-Type` on `/api/rpc/*`.
5. **Reversible reference-aware cleanup.** `lemmata-gc` scans LaTeX files, `calkit.yaml`, active knowledge graph claims, pinned runs, and cluster leases, requires two-phase SHA-256 plan tokens, quarantines files to `.research/trash/`, and confines `restore_trash` targets inside the workspace root.
6. **Verification and write-fence integrity.** `lemmata-verify` checks caller-owned SHA-256 verification contracts, `ASSERT_CONVENTION` locks, NaN/Inf, and numerical invariants, keeping `scqubits` pitfall checks opt-in to superconducting-qubit conventions. `lemmata step` and `lemmata run` enforce hard write fences over `contracts/`, protected claims, and scientific binaries.
