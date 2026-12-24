# Installation/configuration/maintenance repair

Status: ISSUES (controlled fixtures pass; live release/host observations remain unavailable).
Base: 001cd0d0bab511c0eea595f4ef8fe72e0560c6dc.

Source and consumer map: `client_config` owns TOML/JSON configuration and `main` formats results. Root and CLI manifests jointly own dependencies; root hook imports modular asset manifests. `LayoutPaths` owns layout, curator reads it, while MCP resolution, browser `_ServiceBase`, and terminal/graph engine had independent canonical defaults. The selected common policy validates canonical runtime paths before access, preserving publication metadata. `lifecycle` owns update planning and plugin/VSIX dispatch; upstream registry/checker/swap/dashboard own health and artifact discovery; logs/doctor share plugin activation, activity projection feeds the knowledge view.

Shape choices: A1 regex spans versus syntax tree: chose tomlkit document edits and parsed-document equality. A2 silent global routing versus declared scope errors: chose explicit supported scopes. A3 propagate eleven movable paths versus reject unsupported runtime overrides: chose fail-fast canonical runtime paths, retaining paper/notebook/contracts metadata. A4 reuse initial plan versus refresh manifest/replan: chose post-upgrade refresh and stop on failed upgrade. A5 collapse partial snapshots versus retain endpoint errors: chose endpoint_errors and unreachable/incomplete alerts, preserving known release absence. Explicit target mapping replaces filename guessing. A6 add new UI activity enum versus keep last observed state plus liveness summary: chose existing states, keeping stale work visible and source reconciliation authoritative.

Accepted worker commits so far: 81aff46 (A1/A2), 5e3d747 (A3), 48daf90 (A6), efc94c0 (A4). Integration acceptance is owned by the lead; no main changes or pushes here.

A1: structural TOML editing preserves unrelated arrays, quoted/dotted tables, multiline strings and comments; malformed input is no-write, dry runs unchanged, repeated application byte-identical. Added tomlkit to root/modular CLI manifests and lock. Initial frozen test: 7 failed/11 total across A1/A2 (later strengthened unsupported scope diagnostic to avoid fixture path false-positive).
A2: Antigravity/Acpira reject project scope before any config discovery/write. Explicit user workspace binding reports its global effect; Acpira rejects an installer binding it cannot implement.
A3: all eight unsupported runtime path overrides error consistently through core/MCP/browser/engine/curator; default and publication metadata controls remain valid. No migration or existing data rewriting. 40 failed/41 layout cases before, 0/41 after. Terminal entry constructs the guarded engine; MCP tool workspace resolution is guarded, including explicit workspace overrides.
A4: successful upgrade reloads installed on-disk manifest and replans integrations; failed upgrade stops. Missing pinned extension assets never install an unversioned Marketplace fallback. 2/2 frozen cases failed before, 0/2 after. Remaining limitation: same-process code and existing wheel-to-uv-tool provenance heuristic are retained; this fixture does not establish live released-tool upgrade provenance or fresh Python implementation reload. Existing VSIX payload identity checks remain outside this focused repair.
A5: partial endpoint errors remain in snapshot/errors and alerts, classify incomplete checks unreachable, and enter existing urgent CLI exit handling; release HTTP 404 is known absence. Exact capability/repository target mapping prevents unrelated playbooks. Root/modular wheels include playbooks and audit index; bundled registry resolves asset paths; dashboard shares default status resolver. Unified status carries upstream_offline. Additional installed unified-wheel smoke passed outside checkout: default registry, index, dedicated playbook and dashboard.
A6: explicit absent/unreadable/invalid/disabled/pending/active activation; doctor separates clean install from unknown activation. TTL does not fabricate completion or update timestamp. Live PID remains visible; expired no-PID observation states liveness unknown and remains visible for authoritative reconciliation. Explicit done remains done. Activity fixture was corrected to include claim_ids required by the map's existing active filter, then rerun on exact base.

All commands used isolated worktree uv environment and temporary fixture homes/projects; no real install/upgrade/client/home changes. Import assertions require the worktree under test. Evidence prefix: `/tmp/lemmata-hillclimb.SWoOt5/installation-`. `imports.txt` records CLI/tomlkit, `exact-base.txt` freezes all cases on detached exact baseline with package PYTHONPATH, `final-gate.txt` covers audit + lifecycle + upstream + activity + plugins + curator + MCP. `build.txt` builds root and modular upstream wheels; `wheel-smoke.txt` tests unified installed wheel outside checkout. These are correctness counts, not performance measurements.

## Final evidence and review follow-ups

Final head: `48717292b59b6f5b93b908956cfb1e8a2fbddd9e`; clean worktree. Exact base remains `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`.
Final frozen audit file: **70 failed / 75 total at exact base**, **0 failed / 75 total at final**. Baseline replay uses the exact detached base's eight source directories via PYTHONPATH, copies only frozen tests, and asserts imports originate under that baseline worktree. Several added schema/observability controls intentionally fail because the corresponding field did not exist on base; counts measure assertions, not 70 independent defects. No expectation was relaxed to make implementation pass. Two fixture corrections before the final freeze: linked activity needs claim_ids for the existing active-map view; unsupported scope must match the explicit diagnostic rather than accidentally match the temporary fixture directory's name.

Final expanded gate: **166 passed, 4 skipped**. Skips are the four existing frontend plugin rendering/launcher checks because this worktree lacks the esbuild prerequisite, listed individually in `installation-final-gate.txt`. Command:
`uv run --all-packages pytest tests/test_audit_installation_regressions.py tests/test_lifecycle.py tests/test_upstream.py tests/test_activity_archive.py tests/test_plugins.py tests/test_curator.py tests/test_mcp_wire.py tests/test_workbench_phase1.py -rs`

`uv run ruff check` on changed paths passes; targeted `uv run --all-packages mypy packages/lemmata-cli/src/lemmata_cli/client_config.py` passes. `git diff --check` passes. Project-wide changed symbol/consumer search is in `installation-consistency.txt`.

The release checker now passes exact locally built wheel filenames for all eight modular packages and the unified package, never an index-resolvable Lemmata package name. It checks distribution version, direct_url file origin (normalizing macOS path aliases), and imports beneath the isolated environment outside checkout. Both installations exercise bundled registry, audit index, dedicated playbook and default dashboard. `uv run --all-packages python` invoking `runpy.run_path('scripts/check_release_readiness.py')['check_wheel_installs']()` returned **[]** after the final metadata change; evidence `installation-release-wheel-gate.txt`. Root/modular CLI/upstream wheel and root sdist builds succeeded. No actual host client installation was performed.

Review found the temporary hardcoded target mapping would regress custom registries. Frozen custom-target case failed 1/1 at that intermediate head, then passed with registry-owned `swap_playbook_target` metadata. Core UpstreamEntry adds this optional exact owner/repository field, tracked registry entries declare it beside the playbook, and the resolver matches it case-insensitively; a different owner with the same repository basename cannot receive the playbook. No parallel hardcoded mapping remains. Custom registries lacking metadata now explicitly have no dedicated target match, documented in install-agent guidance.

Intentional compatibility expectation updates in `test_workbench_phase1`: expired no-PID work stays visible with unknown liveness and its original timestamp; reading remains byte-preserving. Known dead PID stays excluded. The stale-observation fixture then explicitly completes the activity before its independent Slurm/unlink/SQLite controls, preserving those checks. The explicit successful finish control remains terminal. Parent separately removed an unsupported global-layout override from one trust fixture; per-contract custom conventions remain supported and unchanged. The distinction is documented in install-agent.

A4 launch-failure follow-up: frozen OSError launch test failed at efc94c0, nonzero-exit control already passed. Both now stop before host assets; 83 combined audit/lifecycle cases passed at that repair. Original two-version fixture and pinned missing-version test continue passing.

Ordered worker commits (lead owns integration acceptance):
- `81aff4690deb155cc35ba65d38b57c082c76b9e5`
- `5e3d747a0c5a25dc67f94afca42ddac021e8798e`
- `48daf9030db15846dc59f892f4d41439b73e97d4`
- `efc94c06c7d7306616357e60d5115372bf65b806`
- `4253460da5f378e80344131853423c43733a7865`
- `b8be6ee785107e69c8da732987d1f269095094d1`
- `c66f648082da961938f301bd11fc2c9239a80e11`
- `5ff790ec39a7355d7de740e6b657d8b9b0ee282f`
- `7751fab62f438f92313552a5caac478a2c501c6e`
- `48717292b59b6f5b93b908956cfb1e8a2fbddd9e`

Final disposition: A1/A2/A3/A5/A6 PASS for controlled supported behaviors; A4 partial PASS with the stated inherited provenance/implementation-reload limitations, so overall ISSUES. Live native host scope/loading/activation, actual released upgrade and Marketplace behavior remain unobserved, not reported as success. Next review: integrate narrow engine constructor guard with root changes, then assess actual uv-tool installation provenance and fresh-process upgrade handoff separately. README/images/contracts/canons untouched.
