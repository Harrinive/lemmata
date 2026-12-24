# Comment review report

Reviewed head: `6c482acfa85a2bf0203a25b0f9b98d048dd3c974`. Diff base: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`.
Comment-only commit: `447d888caf58813ae79d5744c161a766b410996e` on `codex/hillclimb-comment-review`.

## Deletions

Removed 23 docstrings (47 source lines), 64 newly introduced/reworded hash-comment lines, and one unchanged continuation belonging to a reworded two-line comment: 112 comment/docstring source lines across 42 files. This covers 87 of the 136 candidate entries; 49 entries remain under the exceptions below. Two removed comments were inline suffixes. No application logic, type, assertion, fixture, test case, or suppression changed.

| Touched file | Comment/docstring lines removed |
| --- | ---: |
| `packages/lemmata-cli/src/lemmata_cli/client_config.py` | 1 |
| `packages/lemmata-cli/src/lemmata_cli/lifecycle.py` | 4 |
| `packages/lemmata-cli/src/lemmata_cli/mcp_knowledge.py` | 1 |
| `packages/lemmata-cli/src/lemmata_cli/service_cluster.py` | 3 |
| `packages/lemmata-cli/src/lemmata_cli/workbench_mcp.py` | 5 |
| `packages/lemmata-core/src/lemmata_core/agent_runner.py` | 2 |
| `packages/lemmata-core/src/lemmata_core/config.py` | 2 |
| `packages/lemmata-core/src/lemmata_core/context_limits.py` | 3 |
| `packages/lemmata-gc/src/lemmata_gc/sweeper.py` | 2 |
| `packages/lemmata-hpc/src/lemmata_hpc/adapter.py` | 3 |
| `packages/lemmata-hpc/src/lemmata_hpc/publication.py` | 2 |
| `packages/lemmata-hpc/src/lemmata_hpc/submissions.py` | 3 |
| `packages/lemmata-kg/src/lemmata_kg/activity.py` | 2 |
| `packages/lemmata-kg/src/lemmata_kg/batch_recovery.py` | 13 |
| `packages/lemmata-kg/src/lemmata_kg/curator.py` | 19 |
| `packages/lemmata-kg/src/lemmata_kg/engine.py` | 3 |
| `packages/lemmata-kg/src/lemmata_kg/frontier.py` | 8 |
| `packages/lemmata-kg/src/lemmata_kg/loop.py` | 1 |
| `packages/lemmata-kg/src/lemmata_kg/observation.py` | 8 |
| `packages/lemmata-kg/src/lemmata_kg/terminal_checks.py` | 1 |
| `plugins/lemmata/runtime.py` | 1 |
| `tests/browser_data_helpers.py` | 1 |
| `tests/test_agent_process_limits.py` | 1 |
| `tests/test_audit_data_regressions.py` | 1 |
| `tests/test_audit_infrastructure_regressions.py` | 1 |
| `tests/test_audit_installation_regressions.py` | 1 |
| `tests/test_audit_trust_regressions.py` | 1 |
| `tests/test_batch_recovery.py` | 3 |
| `tests/test_claim_observations.py` | 1 |
| `tests/test_context_limits.py` | 1 |
| `tests/test_execution_limits.py` | 1 |
| `tests/test_hpc_lifecycle_regressions.py` | 1 |
| `tests/test_hpc_publish_recovery.py` | 1 |
| `tests/test_hpc_scope_handoff.py` | 1 |
| `tests/test_hpc_submission_regressions.py` | 1 |
| `tests/test_kg.py` | 1 |
| `tests/test_mutation_boundaries.py` | 1 |
| `tests/test_plugins.py` | 1 |
| `tests/test_point_read_freshness.py` | 1 |
| `tests/test_selection_witnesses.py` | 1 |
| `tests/test_terminal_checks.py` | 1 |
| `tests/test_workbench_phase1.py` | 3 |

## MUST KILL

- `lemmata_kg.batch_recovery.apply` — explicit writer dependency cleanup: proposal-file writes currently dynamically import `engine._atomic_write_text` at `batch_recovery.py:200–201` even though the module already imports the same Markdown-store writer; `tests/test_batch_recovery.py:49,102` monkeypatch the engine alias. This is present private-module indirection and test coupling, not a demonstrated runtime failure. Parent accepted direct use of the existing local writer plus retargeting those fault injections; this commit changes only the explanatory comment.

No additional current-code flags. The accepted flag remains present at the comment commit above and is not a hypothetical consequence of deleting comments.

## REVIEW keeps

`packages/lemmata-hpc/src/lemmata_hpc/adapter.py::SlurmMcpFallbackAdapter` retains the following docstring word for word. The inserted paragraph defines the public invoker/resource contract. The inherited final paragraph claims that the local OpenSSH control-master check prevents MFA prompts or lockouts for every subsequent MCP call. The supplied invoker is arbitrary and no deployed invoker is present in this review, so that end-to-end foreign behavior could not be established. This is a retained documentation uncertainty, not a proven bug or a gate.

```python
"""Drop-in fallback `HpcRunnerAdapter` skeleton for `Charlie-Z-work/slurm-mcp-server` (MIT).

    The wired invoker must persist the supplied comment in Slurm Comment metadata.
    Reconciliation uses SSH queue/accounting queries; if metadata is unavailable,
    uncertainty remains reserved. Only name/script/work_dir/mem/time are supported
    by this skeleton; other requested resource/staging options fail explicitly.

    Demonstrates the swappable adapter seam: if `ksterx/srunx` ever needs replacement (e.g. on a
    strict Duo/MFA university cluster), swap `lemmata.yaml` `adapters.hpc_runner: slurm-mcp-server`.
    Checks OpenSSH `ControlMaster` locally (`ssh -O check -o ProxyCommand=false -o BatchMode=yes`)
    before any remote MCP call so MFA prompts or lockouts never occur (`OpenResearch#713`).
    """
```

## Other exception keeps

- Public MCP/tool and adapter contracts, public model/field meanings, record/recovery preconditions and results, and the public sweep-coordinate contract remain. In particular, MCP docstrings are tool descriptions, not implementation narration; deleting them would change the exposed interface.
- `SrunxHpcAdapter._execute_selective_pull` retains the receipt contract: the public `execute_selective_pull` directly returns this result, and callers need the stated meaning of transferred byte counts and recovery conflicts.
- Admission scope, process ownership, terminal checks, `WriteFence`, advisory locking, mutation/review ownership, and semantic-observation limitations remain. These describe actual boundary limitations or caller obligations; intentional managed-boundary limits were not classified as bugs.
- `service_cluster.py` retains `# Queue disappearance is not a terminal result: accounting may lag.` Slurm documents cached job/accounting records waiting for SlurmDBD recovery, and the live method queries accounting for missing jobs before merging state. Evidence: [Slurm accounting documentation](https://slurm.schedmd.com/accounting.html), infrastructure/cache discussion.
- `observation.py` retains the three-line parser-marks comment. Installed PyYAML 6.0.5 `Composer.compose_node` returns the anchor node for an alias. A local compose probe of `original: &saved verified` followed by `status: *saved` yielded key end 32 and value start 10, reproducing the exact backwards source mark guarded by the live code. Quoted scalar and flow-mapping controls also matched the slicing assumptions. See [PyYAML source-position documentation](https://pyyaml.org/wiki/PyYAMLDocumentation).
- `agent_runner.py` retains the two-line descendant-group cleanup comment. The live subprocess uses `start_new_session=True` and cleanup targets `os.killpg(proc.pid, ...)`; the public docstring states the escaped-session limitation. Python documents the `setsid()` operation for this option: [subprocess documentation](https://docs.python.org/3/library/subprocess.html#subprocess.Popen).
- Browser-test invocation docstrings remain because their foreign binary requirement is live: both scripts launch `pw.chromium`, and the helper selects local Chrome or Playwright defaults. [Playwright browser requirements](https://playwright.dev/python/docs/browsers) confirm the required browser installation.

## Skips

- Unchanged comments, including comments moved only by indentation, were excluded by normalized before/after comment and docstring inventory. The unchanged continuation removed in `tests/test_workbench_phase1.py` is part of the reworded comment, not an independently reviewed old comment.
- All 6 changed TypeScript/TSX files were inspected; their diff introduced no code comments or docstrings.
- Generated JavaScript/CSS/assets, immutable canons/contracts, README files, audit artifacts, standalone prose documents, packaging/configuration-only files, real runtime state, and main were not edited. Executable Python regression tests bearing `audit` in their names are source/tests, not audit artifacts.
- No newly introduced/reworded lint or type suppression appeared in scope; no suppression was added or changed.
- No application-code refactor or recursive delegation was performed.

## Verification

- Parsed and compiled every changed Python source in memory; all passed.
- Compared complete before/after Python ASTs with docstring nodes excluded: all 42 matched exactly.
- Ruff on all 42 changed files: zero baseline diagnostics and zero final diagnostics, using the existing project Ruff configuration. No cache or dependency installation was needed.
- `git diff --check` passed before commit. Explicit staged path allowlist matched exactly; the worktree is clean after commit.
- A consistency search confirmed every selected removed candidate no longer exists in its file. Runtime tests were not repeated for this comment-only edit; the parent will verify the separate accepted writer change with its behavioral matrix.

Inventory and evidence manifests: `/tmp/lemmata-hillclimb.SWoOt5/comment-candidates.json`, `/tmp/lemmata-hillclimb.SWoOt5/comment-deletions.json`, and `/tmp/lemmata-hillclimb.SWoOt5/comment-lint.json`.
