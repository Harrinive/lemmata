# Ownership repair independent review

Status: **ISSUES** — one newly introduced, reproduced resilience defect in proposal listing. The claimed ownership repairs pass their frozen suite and the additional ownership controls. No implementation edits or commits made.

Base: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`.
Treatment: `3b0ccdf41ed0cedaa83974192dd9ca2c1386287e`.
Detached review worktree: `/tmp/lemmata-hillclimb.SWoOt5/review-ownership` (HEAD verified; clean at conclusion).

## Proven issue R1: malformed proposal blocks graph and valid proposal listing

Severity: **medium**. New in treatment, at `packages/lemmata-cli/src/lemmata_cli/service_knowledge.py:596`.

Minimal reproduction (temporary workspace only): create a claim, create `.research/proposals/broken.json` containing `{}`, then call `WorkbenchService(root).get_knowledge_graph()`. Treatment raises Pydantic `ValidationError` for missing `proposal_id`, `title`, and `rationale`. Exact base returns graph nodes normally. With a valid proposal alongside a dictionary file named `bad name.json`, treatment instead raises `ValueError` from `validate_claim_id`, hiding the valid proposal too; exact base still lists the valid proposal.

The added `engine.load_proposal(p.stem)` validates a file which previously passed only through tolerant JSON loading. Its per-file validation exceptions escape the whole listing. `get_knowledge_graph` calls that listing, and browser/VS Code shared RPC and Acpira proposal routes consume these service methods. A malformed local cached proposal can therefore make the knowledge graph unavailable until the offending file is removed. Syntactically invalid JSON and a `subdir.json` directory remain skipped, showing that failure isolation is inconsistent rather than wholly absent.

Smallest fix: isolate expected per-proposal read/validation failures and skip or visibly mark that entry without aborting valid entries or the graph. Keep missing-preview-hash legacy entries stale; do not weaken apply-time revision checks. Avoid broadly swallowing unrelated engine errors. A separate read followed by `load_proposal` also permits a file disappearance/read failure between reads; catch relevant I/O errors at this per-file boundary.

External reproducible tests: `/tmp/lemmata-hillclimb.SWoOt5/ownership-review-extra.py`, specifically `test_invalid_proposal_does_not_break_graph` and `test_bad_neighbor_keeps_valid_proposal_visible[invalid_name]`. Evidence: `ownership-review-extra-final.txt` (treatment stack traces), `ownership-review-base-final.txt` (four exact-base controls pass), `ownership-review-neighbor-final.txt` (treatment neighbor reproduction).

## Verification and work counts

Environment created locally with `uv sync --offline --group dev`. No external calls. Frozen run asserted both `lemmata_kg.engine.__file__` and `lemmata_cli.mcp_knowledge.__file__` resolve beneath the review worktree. Exact-base comparison extracted `git archive 001cd0d0bab511c0eea595f4ef8fe72e0560c6dc packages` into an external temporary directory and asserted engine/service module paths under that directory. Temporary fixture guards are in the extra test helper; no user settings or real workspace fixtures were used.

One deterministic frozen run:

```
uv run --offline python -c 'from pathlib import Path; import lemmata_kg.engine as e, lemmata_cli.mcp_knowledge as m; root=Path.cwd().resolve(); print(e.__file__,m.__file__); assert all(Path(x.__file__).resolve().is_relative_to(root) for x in (e,m)); import pytest; raise SystemExit(pytest.main(["tests/test_audit_ownership_regressions.py","tests/test_kg_storage_workflow.py","tests/test_kg.py","tests/test_curator.py","tests/test_workbench_phase1.py"]))'
```

Result: **0 failures / 75 cases** (15 frozen regression cases, 60 existing controls). Log: `ownership-review-frozen.txt`. Did not rerun the frozen suite.

Additional independent behavior coverage, 18 cases:

- 4 link/delete-neighbor undo cases, both clean and human-edited automated sources: pass, protected prose remains protected.
- 5 proposal UI field/acceptance cases: legacy preview, changed prose, unchanged preview, changed target outgoing edge, and changed user lock: pass. Stale flags retain reviewed diff and proposal; fresh apply succeeds.
- 4 watermark cases: own removal, stale replacement after concurrent removal, stale removal after newer update, and stale save after undo removed a newly created claim: pass.
- 1 missing preview target case: pass; listed stale, apply refused, claim stays absent.
- 4 malformed-neighbor/graph cases: syntactically invalid JSON and directory pass; malformed dictionary and invalid basename fail (R1).

Final behavior result: **2 failures / 18 cases**, both R1. Command:

```
uv run --offline python -m pytest /tmp/lemmata-hillclimb.SWoOt5/ownership-review-extra.py -q --basetemp=/tmp/lemmata-hillclimb.SWoOt5/ownership-review-fixtures2
```

Exact-base issue/control comparison: **0 failures / 4 selected cases**, using `uv run --offline python /tmp/lemmata-hillclimb.SWoOt5/ownership-review-base-run.py`. After correcting an extra-test lookup to tolerate base's malformed dictionary row, only the three neighbor cases were repeated on treatment: **1 failure / 3 cases**. Both defects remained identical.

Review harness corrections are not product defects: initial 14-case extra attempt stopped at an overly narrow temp-directory assertion (macOS pytest defaults beneath `/private/var/folders`); reran with explicit external `--basetemp`. A first target-lock fixture tried replacing a default key omitted by the renderer, so it made no edit; corrected to insert the actual field. One baseline neighbor assertion accessed malformed row `proposal_id` directly; changed to `.get` so the assertion measures valid-proposal availability. Logs retained as `ownership-review-fixture-error.txt`, `ownership-review-extra.txt`, and `ownership-review-base-results.txt`. No author test expectations were changed.

## Context, scope, and expectation review

Read worker protocol, repair report, baseline ownership audit, ADR 0002, architecture sections and source defining Markdown parsing, ownership predicate/hash, undo snapshots/restoration, proposal simulation/preview/apply, state load/save and Stage C refresh. Followed shared service graph/list callers and browser/VS Code and Acpira acceptance/display paths. Existing frozen test covers unrelated update-node changes; additional tests cover affected target dependencies, deleted target, and lock changes. No browser interaction or arbitrary process-race simulation was claimed.

The changed existing `test_kg.py` expectation intentionally now refuses stale approval, regenerates preview, then retains the existing human notes checks. This is consistent with O1's new contract, not failure masking. New test coverage is behavior-based; the main missing negative case was malformed proposal isolation. Structural proposals' graph-wide invalidation and legacy preview regeneration are acknowledged design choices. UI still displays saved diff and offers approval which errors when stale; the report already discloses this scope.

O3 write races and O4/O5/O6 remain known scheduled base defects, not newly introduced regressions from this review. No performance claims.

## Scoped comment review (report only)

Read the full requested `comment-sicko.md` prompt. Introduced-comment scope: `engine.py` and `tests/test_kg.py`; no new suppressions. Suggested deletion count: **3 comment lines in 2 blocks**. These are nonblocking style/refactor suggestions, separate from R1.

- `engine.py:2829–2830`: delete the two lines describing target-only versus full-graph binding. **MUST KILL: `KnowledgeGraphEngine._proposal_hashes`** — rename/extract the dependency-selection branch so its local-versus-graph policy is expressed by code, rather than this explanation of internal behavior. Existing policy itself is intentional; this is not a correctness defect.
- `tests/test_kg.py:788`: delete “An intervening human note requires a fresh preview before approval.” The immediately following stale-error assertion and reproposal express the behavior.

REVIEW keeps: none. Skips: unchanged comments/docstrings, unrelated modules, all application edits. No comment removals were performed.
