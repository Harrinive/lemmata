# `lemmata` Architecture

`lemmata` keeps canonical physics state in plain, Git-tracked files (`conventions.yaml`, `knowledge/claims/*.md`, `knowledge/events.jsonl`, `knowledge/BACKTRACKS.md`, solver scripts, and notebooks) and isolates UI shells, storage backends, and cluster transports behind typed contracts in `packages/lemmata-core/`.

For the historical 117-repository ecosystem study that motivated these choices, see [docs/study/README.md](docs/study/README.md).

## 1. Two-window architecture (`v0.4.0`)

`lemmata` separates lightweight agent management from wide visual inspection:

1. **Agent and editor layer (VS Code + optional Acpira Desktop).**
   - Coding agents (`claude`, `codex`, `opencode`, or Acpira sessions) talk to `lemmata-mcp` over standard stdio MCP.
   - When using Acpira, `plugins/lemmata/` provides two narrow 320 px sidebar tabs (`Compute` and `Knowledge`), a silent `beforeEdit` binary guard, and a background debounced Knowledge Curator.
2. **Wide Visual Workbench (`vscode-extension/` or `lemmata view`).**
   - The VS Code extension (`lemmata.lemmata`) and the standalone loopback server (`lemmata view`) share one compiled React/TypeScript frontend (`@xyflow/react`, `elkjs`, offline KaTeX) backed by `WorkbenchService` (`packages/lemmata-cli/src/lemmata_cli/workbench_service.py`).
   - It hosts two cross-file views: **Knowledge Map** (Macro/Meso/Micro semantic zoom, focus-cone illumination, Side Inspector, Knowledge PR triage) and **Compute and Sweep Matrix** (active cluster pulse when configured, grouped studies, 2D regime heatmaps, 1D parameter stepper, changed-only comparison tables, and `vscode-h5web` links).

## 2. Layer boundaries and current implementation status

Every core domain capability has an explicit Protocol interface in `packages/lemmata-core/src/lemmata_core/protocols.py` (with `SideChatTreeAdapter` in `packages/lemmata-core/src/lemmata_core/sidechat.py`). The table below separates what is wired and active today from planned swap targets documented in `upstream/swap-playbooks/`.

| Layer | Active today (`v0.4.0`) | Protocol / boundary | Planned fallback targets (playbook-only unless noted) |
|---|---|---|---|
| **Agent shell and plugin host** | Any MCP client, plus optional `hotic/acpira` (`v2.2.4`, MIT) via `plugins/lemmata/` | Standard stdio MCP (`lemmata-mcp`) + Acpira schema-1 plugin | `deepseek-ai/deepseek-harness`, `spacering-net/codeg`, `Enderfga/claw-orchestrator` |
| **IDE and visual workbench** | VS Code (`vscode-extension/` + `vscode-h5web`, `marimo`, `LaTeX Workshop`, `Zotero`) + standalone `lemmata view` | JSON-RPC stdio bridge (`pythonBridge.ts`) and loopback HTTP `/api/rpc/*` | Standalone browser `lemmata view` |
| **Simulation provenance** | `LemmataRunStore` in `packages/lemmata-runs` (SQLite/JSONL Run Cards + `h5py` complex128 + optional `sillon` import) | `SimulationStoreAdapter`, `Hdf5SliceAdapter` | `gradio-app/trackio`, `glotzerlab/signac` |
| **HPC / Slurm compute** | `SrunxHpcAdapter` in `packages/lemmata-hpc` (1-RTT SSH stdin `sbatch`/`squeue`/`sacct` + optional `srunx` CLI + `artifact_manifest.yaml` pull) | `HpcRunnerAdapter` | `SlurmMcpFallbackAdapter` (interface scaffold in `lemmata-hpc`, requires external MCP invoker), `glotzerlab/row` |
| **Verification gate** | `PhysicsVerificationGate` in `packages/lemmata-verify` | `VerificationGateAdapter` | Standalone CLI and pre-commit hooks |
| **Workspace cleanup** | `ReferenceAwareSweeper` in `packages/lemmata-gc` | `CleanupOracleAdapter` | `calkit` CLI + manual quarantine |
| **Logical knowledge graph** | `KnowledgeGraphEngine`, `BackgroundKnowledgeCurator`, and `organizer.py` in `packages/lemmata-kg` | `KnowledgeGraphAdapter` | `rekursiv-ai/trackinizer`, `ModernRelay/omnigraph` |
| **Literature grounding** | `ZoteroArxivAdapter` in `packages/lemmata-verify` (read-only Zotero SQLite + arXiv + CrossRef) | `LiteratureAdapter` | `calkit` citation audit |
| **Side-chat library** | `packages/lemmata-sidechat` backend library and MCP server (Acpira plugin UI retired in `v0.3.0`) | `SideChatTreeAdapter` | Upstream `hotic/acpira#19` |

Note on `lemmata.yaml`: `adapters` records the intended stack metadata for documentation and `lemmata upstream swap` planning; concrete runtime selection currently uses the active implementations listed above.

## 3. Deployment topology (1-, 2-, or 3-machine)

```mermaid
flowchart LR
    LAPTOP["Laptop or Desktop\nVS Code + lemmata CLI + optional Acpira Desktop + optional Zotero"]
    SRV["Optional Always-On Linux Server\nHeadless agent sessions, h5grove, Slurm watcher"]
    HPC["Optional Slurm HPC Cluster\nConfigured via ~/.ssh/config alias\nLarge .h5 stays on scratch; manifest pulls summaries"]

    LAPTOP <-->|"SSH port forwarding or Acpira SSH"| SRV
    LAPTOP <-->|"SSH stdin sbatch + selective rsync"| HPC
    SRV <-->|"SSH stdin sbatch + selective rsync"| HPC
```

All remote connections reference aliases defined in `~/.ssh/config`. Keep private hostnames, usernames, allocation IDs, and credentials outside Git in `~/.ssh/config` and `~/.config/lemmata/`.

## 4. Packaging and asset bundling

`lemmata` ships as:

1. **Unified root distribution (`lemmata`).** Built from root `pyproject.toml` via Hatchling (`hatch_build.py`), bundling all nine `lemmata_*` packages and runtime assets (`templates/`, `hooks/`, `plugins/lemmata/`, `stack.yaml`, `scripts/h5grove_server.py`, `upstream/registry.yaml`, `upstream/status.json`).
2. **Modular subpackages (`packages/lemmata-*`).** Each workspace package builds cleanly as its own wheel (`uv build --all-packages`), with `lemmata-cli` and `lemmata-upstream` bundling their runtime assets via Hatchling build hooks so installed wheels work outside a git checkout.
3. **VS Code extension (`vscode-extension/`).** Compiled via `scripts/build_canvas_bundle.mjs` (`esbuild --legal-comments=linked`) and packaged into a `.vsix` via `npm run package`.

## 5. Safety and security controls

1. **Gitignored scientific binary protection.** `hooks/guard_gitignored_binaries.py`, `plugins/lemmata/guard_hook.py`, and `WorkbenchService.check_permission_guard` block destructive `rm`, `unlink`, `find -delete`, `git worktree remove`, and `git clean` commands (including chained/piped/wrapped invocations) when gitignored `.h5`, `.hdf5`, `.npz`, `.zarr`, `.ckpt`, or `.jld2` files exist.
2. **SSH and Slurm boundary validation.** `validate_ssh_target` rejects leading-`-` option injection and shell metacharacters across `lemmata-hpc` and `WorkbenchService`, passes `--` before host aliases, enforces an auth-failure circuit breaker (15-minute cooldown), quotes container arguments with `shlex.quote`, and restricts `rsync` pulls to a dedicated local output folder without `--delete`.
3. **VS Code trust and path confinement.** `vscode-extension/src/extension.ts` enforces `vscode.workspace.isTrusted` before spawning Python, confines `vscode://` URI opens to currently open workspace folders, and resolves real paths with `fs.realpathSync` to block symlink escapes.
4. **Loopback web viewer hardening.** `lemmata view` binds to `127.0.0.1` by default (requiring explicit `--allow-remote` for non-loopback binds), rejects DNS-rebinding `Host` headers, applies strict CSP sandboxing to `.html`, `.htm`, `.xhtml`, `.xml`, and `.svg` workspace files, blocks `.env`/`.git`/key files on `/api/file`, and enforces loopback `Origin` and JSON `Content-Type` on `/api/rpc/*`.
5. **Reversible reference-aware cleanup.** `lemmata-gc` scans LaTeX files, `calkit.yaml`, active Knowledge Graph claims, pinned runs, and cluster leases, requires two-phase SHA-256 plan tokens, quarantines files to `.research/trash/`, and confines `restore_trash` targets strictly inside the workspace root.
6. **Verification and convention integrity.** `lemmata-verify` checks caller-owned SHA-256 verification contracts, `ASSERT_CONVENTION` locks, NaN/Inf and numerical invariants, and keeps domain-specific `scqubits` pitfall checks opt-in to superconducting-qubit conventions.
