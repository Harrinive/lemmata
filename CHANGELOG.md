# Changelog

All notable changes to `lemmata` are documented here.
See [ROADMAP.md](ROADMAP.md) for the four-gate maturity matrix (`Unit`, `Live`, `UX`, `Dogfood`) and active milestones.

## [0.4.0] - 2026-12-20 (External Release Packaging, Generalization, Micro-View Zoom & Knowledge Graph Organization)

### External Release Readiness, Generalization & Security Hardening
- **Unified Packaging & Bundled Wheel Assets (`pyproject.toml`, `hatch_build.py`, `lemmata-cli`, `lemmata-upstream`):**
  - Made root `pyproject.toml` a self-contained Hatchling-built `lemmata` distribution (`0.4.0`, PEP 639 `license = "MIT"`) installable via `uv tool install`, `pip install`, or `uv sync`, and synchronized all nine workspace packages and extension manifests to `0.4.0`.
  - Bundled `templates/`, `hooks/`, `plugins/lemmata/`, `stack.yaml`, `scripts/h5grove_server.py`, and `upstream/registry.yaml` into wheels so `lemmata init`, `lemmata publish init`, `lemmata install-plugins`, `lemmata upstream`, `lemmata status`, and `lemmata h5serve` work cleanly outside a git checkout.
  - Added root `LICENSE`, `THIRD_PARTY_LICENSES.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `.github/workflows/ci.yml`, `scripts/check_release_readiness.py`, and `esbuild --legal-comments=linked` license preservation on built JS bundles.
- **Domain & Infrastructure Generalization:**
  - Removed personal lab hostnames, institutional cluster names, local filesystem paths, and non-public model defaults across CLI diagnostics, templates, HPC presets, UI headers, and benchmarks.
  - Switched `lemmata init`, `LemmataConfig`, `ConventionLock`, `templates/conventions.yaml`, `templates/paper_main.tex`, `templates/BACKTRACKS.md`, and `templates/srunx_cluster.toml` to domain-neutral `general-physics` defaults while keeping `--domain superconducting-qubits` as a first-class opt-in preset.
  - Scoped `scqubits` dispersive-shift pitfall checks in `lemmata-verify` to superconducting-qubit conventions, stopped bare `_half`/`_zero` suffixes from rewriting general physics variables as magnetic flux, expanded general physics unit recognition, and enabled cross-platform scroll-wheel zoom in Knowledge Map.
- **Security Boundary Hardening:**
  - Added strict SSH target validation (`validate_ssh_target`) and `--` separators across `lemmata-hpc`, `WorkbenchService`, and `scripts/bootstrap_remote_server.sh`.
  - Enforced `vscode.workspace.isTrusted`, open-workspace URI confinement, and `fs.realpathSync` symlink confinement in `vscode-extension/`, and added `npm run package` (`.vsix`) support.
  - Hardened `lemmata view` with CSP sandboxing on workspace `.html`/`.xml`/`.svg` files, `.env`/`.git`/key blocking on `/api/file`, loopback `Host` header DNS-rebinding protection, and explicit `--allow-remote` gating for non-loopback binds.
  - Confined `lemmata-gc` `restore_trash` paths inside the workspace root, hardened shell binary guards against newline/pipe/wrapper/`find -delete` bypasses, removed unsafe default permission/sandbox bypass flags in `lemmata-kg/synthesizer.py`, and shared arXiv rate-limiting across `ZoteroArxivAdapter` instances.

### Micro-View 3-Tier Zoom, Claim Priority & Living Knowledge Graph Organizer
- **Claim Priority & Lens Contracts (`lemmata-core`, `lemmata-kg`):**
  - Added `ClaimPriority` (`core`, `supporting`, `exploratory`, `archived`), `priority_rationale`, and `spine_order` on `ClaimNode` across Markdown frontmatter, SQLite index, and background curator, separating narrative importance from epistemic truth status.
  - Added `KnowledgeEdge.valence` bounds (`[-1.0, 1.0]`) and `propagate_staleness: bool = True` on `KnowledgeGraphEngine.apply_proposal`.
- **Micro-View 3-Tier Semantic Zoom & Priority UI (`vscode-extension/`, `plugins/lemmata/`):**
  - Built Macro/Meso/Micro ELK layouts (`elkLayout.ts`) with shared `orientEdgeForFlow`, wrapped regime-chip height estimation, linear camera framing, automatic Macro-to-Meso expansion for filtered Core Spine views, `Superseded` status filters, and priority filter pills.
  - Added delimiter-aware balanced math truncation (`MathText.tsx`, `math_text.tsx`), `<MathText>` regime value rendering in `ClaimInspector.tsx`, all-caps acronym guards, and inline backtick code rendering.
- **Living Knowledge Graph Organizer (`lemmata_kg/organizer.py`, `synthesizer.py`, `workbench_mcp.py`):**
  - Added `scan_research_corpus`, `LensSpec` / `project_lens` / `save_lens` (Python API), and `analyze_knowledge_graph` with 12 structural and epistemic audits.
  - Exposed typed MCP organizer tools (`survey_research_corpus`, `record_claims_batch`, `audit_knowledge_structure`) with empty-title rejection at the MCP boundary and Stage-2 Cold Referee polish.
  - Validated spoiler-free corpus organization on primary and held-out multi-workstream physics corpora (`100%` file grounding, zero UI leaks or card overlaps).

## [0.3.0] - 2026-12-20 (2-Window Visual Workbench, Background Curator & Evaluation Suite)

- **Shared Contracts (`lemmata-core`):** Added optional `primary_observable`, `observable_labels`, `parameter_labels`, and `source_files` on `RunCard`/`StudyGroup`, cosmetic `labels:` on `ConventionLock`, `curated_by`/`user_locked` on `ClaimNode`, `CuratorConfig` on `LemmataConfig`, and `stage_files`/`remote_output_dir` on `ClusterJobSpec`.
- **Slim 320 px Acpira Research Manager (`plugins/lemmata`):** Retired Side-Chat plugin UI and shims, shipped two 320 px tabs (`Compute` and `Knowledge`) with one-click `"Open in VS Code"` jump, offline CSP-safe KaTeX MathML, Knowledge PR triage banners, cached Pillow thumbnail downscaling, and deduplicated per-file `H5Web` links.
- **VS Code Visual Workbench Extension (`vscode-extension/` and `lemmata view`):** Built `lemmata.lemmata` with offline KaTeX fonts, cross-workspace Python bridge discovery, Knowledge Map (`@xyflow/react` + `elkjs`), and Compute/Sweep Matrix (2D heatmaps, 1D stepper, changed-only comparison tables).
- **Fast SSH Stdin Slurm Submit & Selective Pull (`lemmata-hpc`):** Added 1-RTT SSH stdin `.sbatch` submission, targeted `stage_files` without `--delete`, safe `$HOME`/`$USER`/`$SCRATCH` expansion, and `execute_selective_pull()`.
- **Background Knowledge Curator (`lemmata-kg/curator.py` + `runtime.py`):** Added debounced non-blocking `CuratorScheduler`, Stage-A zero-token pre-gate and staleness sweeps, receipt-gated `verified` status, and `semantic_sha256` human-edit Knowledge PR protection.
- **Automated Evaluation Suite (`evals/`):** Added `UI_UX_CANON.md`, `HARNESS_CANON.md`, Playwright + Chrome + offline `axe-core` checks (`evals/ui_hillclimb.py`), CI-blocking offline evals (`evals/test_offline_harness.py`), and live trajectory evals (`evals/run_live_evals.py`).

## [0.2.0] - 2026-12-19 (Product Redesign & Unified Lifecycle)

- Switched IDE focus to VS Code (`hotic.acpira`, `h5web.vscode-h5web`, `marimo-team.vscode-marimo`, `james-yu.latex-workshop`, `mblode.zotero`).
- Refactored `lemmata init` into a single-`uv`-environment exploratory project initializer and moved LaTeX/Calkit publication setup to opt-in `lemmata publish init`.
- Consolidated five `v1` plugins into unified `plugins/lemmata/`, added `lemmata-mcp` and `lemmata view`, and introduced declarative `stack.yaml` lifecycle management (`lemmata setup`, `lemmata status`, `lemmata update`).

## [0.1.0] - 2026-12-19 (Initial Core Packages)

- Archived the 117-repository ecosystem study under `docs/study/`.
- Built nine MIT-licensed `uv` workspace packages (`lemmata-core`, `lemmata-upstream`, `lemmata-runs`, `lemmata-hpc`, `lemmata-verify`, `lemmata-gc`, `lemmata-kg`, `lemmata-sidechat`, `lemmata-cli`), Upstream Repo Radar, and initial offline test suite.
