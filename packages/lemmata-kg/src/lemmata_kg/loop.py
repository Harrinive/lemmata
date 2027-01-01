"""Unified idempotent research loop (`lemmata-kg`) serving step, supervised, and autonomous modes."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from lemmata_core.admission import configure_admission
from lemmata_core.agent_runner import (
    AgentRunner,
    build_agent_command,
    parse_agent_stream_json,
    run_agent_subprocess,
)
from lemmata_core.config import (
    BACKTRACKS_REL,
    CLAIMS_REL,
    CONTRACTS_REL,
    LOCAL_STATE_DIR,
    load_lemmata_config,
    workspace_config_path,
)
from lemmata_core.context_limits import bounded_json, bounded_text
from lemmata_core.models import (
    ANALYTICAL_GROUNDED_VERIFIED_KINDS,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ContextPacket,
    CycleOutcome,
    EpistemicStatus,
    LoopConfig,
    ResearchFrontier,
    WorkActivity,
    load_workspace_receipts,
)
from lemmata_core.write_guard import is_scientific_binary
from pydantic import BaseModel, Field, ValidationError

from lemmata_kg.activity import record_activity, update_activity_state
from lemmata_kg.curator import DEFAULT_STATE_REL, load_curator_state
from lemmata_kg.engine import KnowledgeGraphEngine, is_claim_protected
from lemmata_kg.frontier import build_context_packet, compute_research_frontier
from lemmata_kg.synthesizer import (
    build_workbench_mcp_config,
    load_workbench_system_context,
    resolve_workbench_mcp_spec,
)
from lemmata_kg.terminal_checks import (
    artifact_sources,
    check_sources,
    load_terminal_conventions,
    source_snapshot,
)

ApprovalCallback = Callable[[str, str, ContextPacket], bool]

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


class VerifierResult(BaseModel):
    """Structured decision returned by the stripped-context independent verifier."""

    verdict: Literal["verified", "accepted", "proposed", "working", "draft", "refuted", "needs_revision"] = "needs_revision"
    rationale: str = ""
    missing_checks: list[str] = Field(default_factory=list)


def _count_active_cluster_jobs(root: Path) -> int:
    jobs_file = root / LOCAL_STATE_DIR / "cluster_jobs.json"
    if not jobs_file.is_file():
        return 0
    try:
        raw = json.loads(jobs_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0
    entries = raw if isinstance(raw, list) else raw.get("jobs", [])
    if not isinstance(entries, list):
        return 0
    return sum(
        1
        for item in entries
        if isinstance(item, dict)
        and str(item.get("state", "")).lower() in {"pending", "running", "configuring", "completing"}
    )


def _claim_passes_artifact_and_receipt_gate(root: Path, node: ClaimNode) -> tuple[bool, str]:
    if node.kind == ClaimKind.QUESTION:
        return False, f"Open question '{node.id}' cannot be marked verified."
    from lemmata_core.paths import resolve_workspace_file
    existing_artifacts = [
        a
        for a in node.artifacts
        if a.file and (root / a.file).is_file() and resolve_workspace_file(
            root, a.file, line_start=a.line_start, line_end=a.line_end) is not None
    ]
    from lemmata_core.models import select_claim_receipt
    receipt = select_claim_receipt(root, node.artifacts)
    passing_receipts = [receipt] if receipt else []
    if node.kind in ANALYTICAL_GROUNDED_VERIFIED_KINDS:
        if existing_artifacts:
            return True, "Grounded analytical claim artifacts found."
        return False, f"Analytical {node.kind.value} '{node.id}' has no grounded workspace artifact."
    if passing_receipts:
        return True, f"Found {len(passing_receipts)} passing VerificationReceipt(s)."
    return (
        False,
        f"Numerical {node.kind.value} '{node.id}' lacks a passing non-vacuous VerificationReceipt.",
    )


def _select_target(
    frontier: ResearchFrontier,
    eng: KnowledgeGraphEngine,
    config: LoopConfig,
) -> tuple[str | None, Literal["verify", "explore"], str, str | None]:
    """Select `(target_id, queue, suggested_action, stop_reason)` from canonical frontier state."""
    if config.target_id:
        node = eng.get_node(config.target_id)
        if node is None:
            raise KeyError(f"Target claim '{config.target_id}' does not exist.")
        if config.intent == "explore_question" or node.kind == ClaimKind.QUESTION:
            return (
                node.id,
                "explore",
                f"Run a bounded discriminating probe or limiting-case check for '{node.id}'.",
                None,
            )
        return (
            node.id,
            "verify",
            f"Verify or update '{node.id}' against its upstream cone and receipts.",
            None,
        )

    if config.intent == "verify_lens":
        if frontier.lens_ready:
            return None, "verify", "", "lens_ready"
        if frontier.verify_queue:
            top = frontier.verify_queue[0]
            return top.claim_id, "verify", top.suggested_action, None
        return None, "verify", "", "verify_queue_empty"

    if config.intent == "explore_question":
        if frontier.explore_queue:
            top = frontier.explore_queue[0]
            return top.claim_id, "explore", top.suggested_action, None
        return None, "explore", "", "explore_queue_empty"

    if frontier.verify_queue:
        top = frontier.verify_queue[0]
        return top.claim_id, "verify", top.suggested_action, None
    if frontier.explore_queue:
        top = frontier.explore_queue[0]
        return top.claim_id, "explore", top.suggested_action, None
    return None, "verify", "", "frontier_empty"


def _build_worker_prompt(
    packet: ContextPacket,
    *,
    queue: Literal["verify", "explore"],
    suggested_action: str,
    cluster_budget_exhausted: bool,
) -> str:
    packet_json = packet.model_dump_json()
    cluster_rule = (
        "- Cluster budget reached: do NOT submit new Slurm jobs this cycle; run local checks only.\n"
        if cluster_budget_exhausted
        else ""
    )
    queue_guidance = (
        "Focus on verification: check units/conventions, run convergence or analytical checks, "
        "call verify_physics before any verified numerical claim, and pass "
        f"expected_event_seq={packet.event_seq} when updating existing claims."
        if queue == "verify"
        else "Focus on bounded exploration: test the cheapest discriminating toy model or extreme limit "
        "for this question or physical obstruction. Record speculative hypotheses freely as status='proposed', "
        f"log technical dead ends to {BACKTRACKS_REL}, and record unexpected physical obstructions or "
        "counterexamples as analytic or numeric claims linked via refutes edges."
    )
    return (
        f"You are executing one scoped Lemmata research cycle targeting `{packet.target_id}` "
        f"(queue: `{queue}`).\n"
        f"Suggested action: {bounded_text(suggested_action, 2048)}\n\n"
        "Operating rules:\n"
        f"- {queue_guidance}\n"
        "- Soft read fence: start from the ContextPacket below and its listed artifacts. Skip speculative "
        "repo-wide scans and archive/obsolete directories. If a needed definition or contradiction is missing, "
        "do a targeted read of that specific file and add a dependency edge only if it is a real mathematical "
        "or physical prerequisite.\n"
        f"- Workspace write rules (native host enforcement varies): never edit files under {CONTRACTS_REL}/, never delete gitignored scientific binaries "
        "(*.h5, *.hdf5, *.npz, *.zarr, *.ckpt, *.jld2), and never overwrite verified, user_locked, or "
        "human-edited claims directly (use propose_knowledge_refactor for protected claims).\n"
        f"{cluster_rule}\n"
        "ContextPacket (canonical snapshot; context_omissions counts excluded/excerpted content; read full claims/artifacts by ID when needed):\n"
        f"```json\n{packet_json}\n```\n\n"
        "Finish with a concise physics summary stating what changed, key numbers or analytical checks, "
        "and any remaining open checks."
    )


def _parse_verifier_result(raw_text: str) -> VerifierResult:
    cleaned = raw_text.strip()
    candidates = [cleaned]
    for m in _JSON_FENCE_RE.finditer(cleaned):
        candidates.insert(0, m.group(1))
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(cleaned[first_brace : last_brace + 1])

    for cand in candidates:
        try:
            data = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "verdict" in data:
            try:
                result = VerifierResult.model_validate(data)
                if result.verdict in ("verified", "accepted") and (not result.rationale.strip() or result.missing_checks or "missing_checks" not in data):
                    continue
                return result
            except ValidationError:
                continue
    return VerifierResult(
        verdict="needs_revision",
        rationale="Independent verifier did not return a valid structured verdict JSON.",
        missing_checks=["Provide a valid JSON verdict with verdict, rationale, and missing_checks."],
    )


def run_independent_verifier(
    workspace_root: Path,
    target_node: ClaimNode,
    *,
    config: LoopConfig,
    verifier_runner: AgentRunner | None = None,
    deadline: float | None = None,
    clock: Callable[[], float] | None = None,
) -> VerifierResult:
    """Run a stripped-context, read-only independent verifier with zero worker chat history."""
    root = workspace_root.expanduser().resolve()
    gate_ok, gate_reason = _claim_passes_artifact_and_receipt_gate(root, target_node)
    if not gate_ok:
        return VerifierResult(
            verdict="needs_revision",
            rationale=gate_reason,
            missing_checks=[gate_reason],
        )

    from lemmata_core.models import select_claim_receipt
    selected_receipt = select_claim_receipt(root, target_node.artifacts)
    receipts = [r for r in load_workspace_receipts(root) if selected_receipt and
                r.run_id == selected_receipt.run_id and r.contract_id == selected_receipt.contract_id]
    receipt_summaries = [
        {
            "receipt_id": r.receipt_id,
            "run_id": r.run_id,
            "passed": r.passed,
            "checks": [
                {"name": res.name, "passed": res.passed, "message": res.message}
                for res in r.results
            ],
        }
        for r in receipts
    ]
    conventions_path = root / (selected_receipt.conventions_file if selected_receipt else
                               load_lemmata_config(workspace_config_path(root)).paths.conventions_file)
    conventions_full = (conventions_path.read_text(encoding="utf-8")
                        if conventions_path.is_file() else "(file absent)")
    conventions_text = conventions_full[:1500]
    conventions_notice = (
        f"context_omissions: conventions excerpt truncated; {len(conventions_full) - 1500} characters omitted. "
        f"Read the full conventions_file at {conventions_path} before assessment.\n"
        if len(conventions_full) > 1500 else ""
    )

    payload = {
        "claim_id": target_node.id,
        "claim_file": f"{CLAIMS_REL}/{target_node.id}.md",
        "kind": target_node.kind.value,
        "title": target_node.title,
        "summary": target_node.summary,
        "status": target_node.status.value,
        "statement": target_node.statement,
        "regime": target_node.regime,
        "artifacts": [a.model_dump(mode="json", exclude_none=True) for a in target_node.artifacts],
        "selected_receipt_id": selected_receipt.receipt_id if selected_receipt else None,
        "conventions_file": str(conventions_path),
        "verification_checks": receipt_summaries,
    }
    verifier_prompt = (
        "You are an independent read-only physics verifier. You have NO prior conversation context.\n"
        "Inspect ONLY the claim below, its canonical claim_file, the exact conventions_file below, and the listed artifact files on disk. If context_omissions is present, read the full claim and evidence before assessing it.\n"
        "Assess support for this exact statement, observable and regime in the listed evidence. "
        "For numerical claims, check units, the selected range, extrema and their locations. "
        "Look for interior exceptions and distinguish sampled results from uniform bounds. "
        "Check how the computed observable supports any recommendation. "
        "Finite numbers and citation identity alone do not establish applicability. "
        "Return needs_revision for missing source passages or unsupported scope. "
        "Your assessment is an attributable review, not software proof of a theorem.\n"
        "Reply with ONLY a single JSON object matching:\n"
        '{"verdict": "verified" | "proposed" | "refuted" | "needs_revision", '
        '"rationale": "<concise physical assessment>", "missing_checks": ["..."]}\n\n'
        f"conventions_file: {conventions_path}\n{conventions_notice}{conventions_text}\n\n"
        f"Claim under review:\n```json\n{bounded_json(payload, 49152)}\n```"
    )

    verifier_model = config.verifier_model or config.model
    argv = build_agent_command(
        config.backend,
        verifier_prompt,
        workspace_root=root,
        model=verifier_model,
        with_mcp=False,
        allowed_tools="Read,Glob,Grep",
        sandbox="read-only",
        max_turns=6,
    )
    env = dict(os.environ)
    env["LEMMATA_PROJECT_ROOT"] = str(root)
    invoke = verifier_runner or run_agent_subprocess
    now = clock or time.monotonic
    timeout = deadline - now() if deadline is not None else config.cycle_timeout_seconds
    if timeout is None:
        raise ValueError("Choose cycle_timeout_seconds from the task estimate before verification.")
    if timeout <= 0:
        return VerifierResult(rationale="Independent review deadline exhausted.",
                              missing_checks=["Re-run independent verification within its task budget."])
    res = invoke(argv, root, env, timeout)
    if res.exit_code != 0:
        return VerifierResult(
            verdict="needs_revision",
            rationale=f"Independent verifier exited with code {res.exit_code}: {res.stderr.strip()[:240]}",
            missing_checks=["Re-run independent verification cleanly."],
        )
    reply, _ = parse_agent_stream_json(res.stdout)
    text = reply if reply.strip() else res.stdout
    return _parse_verifier_result(text)


def write_physics_brief(
    workspace_root: Path,
    *,
    target_id: str | None,
    target_title: str,
    queue: Literal["verify", "explore"],
    read_event_seq: int,
    worker_summary: str,
    verifier_verdict: str,
    missing_checks: list[str] | None = None,
) -> Path:
    """Write a concise human-readable Physics Brief under `.lemmata/briefs/`."""
    root = workspace_root.expanduser().resolve()
    briefs_dir = root / LOCAL_STATE_DIR / "briefs"
    briefs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    safe_target = _SAFE_FILENAME_RE.sub("_", target_id or "frontier").strip("_") or "frontier"
    brief_path = briefs_dir / f"{stamp}_{safe_target}.md"
    if brief_path.exists():
        brief_path = briefs_dir / f"{stamp}_{int(time.time() * 1000) % 10000}_{safe_target}.md"

    checks_block = ""
    if missing_checks:
        checks_lines = "\n".join(f"- {item}" for item in missing_checks)
        checks_block = f"\n## Open Checks\n\n{checks_lines}\n"

    content = (
        f"# Physics Brief: {target_title or target_id or 'Research Frontier'}\n\n"
        f"- Target: `{target_id or 'none'}`\n"
        f"- Queue: `{queue}`\n"
        f"- Snapshot event sequence: `{read_event_seq}`\n"
        f"- Verdict: `{verifier_verdict}`\n\n"
        f"## Findings\n\n"
        f"{worker_summary.strip() or 'No summary produced.'}\n"
        f"{checks_block}"
    )
    brief_path.write_text(content, encoding="utf-8")
    return brief_path


@contextmanager
def isolated_worktree(
    workspace_root: Path,
    *,
    prefix: str = "lemmata-worker-",
) -> Iterator[Path]:
    """Create a detached Git worktree for parallel disjoint-cone work and clean it up safely."""
    root = workspace_root.expanduser().resolve()
    wt_parent = Path(tempfile.mkdtemp(prefix=prefix))
    wt_dir = wt_parent / "worktree"
    proc = subprocess.run(
        ["git", "worktree", "add", "--detach", str(wt_dir), "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to create isolated git worktree: {proc.stderr.strip()}")
    try:
        yield wt_dir
    finally:
        protected_bins = [
            str(p.relative_to(wt_dir))
            for p in wt_dir.rglob("*")
            if p.is_file() and is_scientific_binary(p)
        ]
        if protected_bins:
            raise RuntimeError(
                f"Refusing to remove worktree {wt_dir} containing scientific binaries: "
                f"{', '.join(protected_bins[:5])}"
            )
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(wt_dir)],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        with suppress(OSError):
            wt_parent.rmdir()


def run_single_cycle(
    workspace_root: Path | str,
    config: LoopConfig,
    *,
    cycle_index: int = 1,
    runner: AgentRunner | None = None,
    verifier_runner: AgentRunner | None = None,
    approval_callback: ApprovalCallback | None = None,
    system_context: str | None = None,
    run_deadline: float | None = None,
    clock: Callable[[], float] | None = None,
    probe_steps_remaining: int | None = None,
    managed_scope: str | None = None,
) -> CycleOutcome:
    """Execute one idempotent research cycle from canonical frontier state."""
    t0 = time.perf_counter()
    now = clock or time.monotonic
    cycle_started = now()
    if config.mode == "autonomous" and config.intent == "auto":
        raise ValueError(
            "Autonomous mode requires an explicit intent ('verify_lens' or 'explore_question')."
        )

    root = Path(workspace_root).expanduser().resolve()
    eng = KnowledgeGraphEngine(root)
    frontier = compute_research_frontier(root, lens_id=config.target_lens, engine=eng)
    target_id, queue, suggested_action, stop_reason = _select_target(frontier, eng, config)

    if target_id is None:
        return CycleOutcome(
            cycle_index=cycle_index,
            target_id=None,
            queue=queue,
            read_event_seq=frontier.event_seq,
            worker_summary=f"No pending items ({stop_reason}).",
            verifier_verdict="brief_only",
            commit_action="no_op",
            stop_reason=stop_reason,
            wall_seconds=round(time.perf_counter() - t0, 3),
        )

    packet = build_context_packet(root, target_id=target_id, lens_id=config.target_lens, engine=eng)
    pre_node = eng.get_node(target_id)
    if pre_node is None:
        raise KeyError(f"Target claim '{target_id}' disappeared before cycle execution.")
    pre_status = pre_node.status
    pre_sha = pre_node.semantic_sha256()

    if config.dry_run:
        return CycleOutcome(
            cycle_index=cycle_index,
            target_id=target_id,
            queue=queue,
            read_event_seq=packet.event_seq,
            worker_summary=f"Dry run planned for '{target_id}' ({queue}): {suggested_action}",
            verifier_verdict="brief_only",
            commit_action="no_op",
            stop_reason="dry_run",
            wall_seconds=round(time.perf_counter() - t0, 3),
        )

    if queue == "explore" and probe_steps_remaining is not None and probe_steps_remaining <= 0:
        return CycleOutcome(cycle_index=cycle_index, target_id=target_id, queue=queue,
            read_event_seq=packet.event_seq, worker_summary="Exploratory attempt budget exhausted.",
            verifier_verdict="brief_only", commit_action="no_op", stop_reason="max_probe_steps")

    curator_state, _ = load_curator_state(root / DEFAULT_STATE_REL)
    protected, protect_reason = is_claim_protected(
        pre_node, curator_state.curator_last_semantic_sha256
    )
    needs_checkpoint = (
        config.mode == "supervised"
        and (pre_node.priority == ClaimPriority.CORE or pre_node.user_locked or protected)
    )
    if needs_checkpoint:
        checkpoint_reason = (
            f"Target '{target_id}' requires supervised approval "
            f"(priority={pre_node.priority.value}, user_locked={pre_node.user_locked}, "
            f"protected={protected}: {protect_reason or 'core claim'})."
        )
        if approval_callback is None:
            return CycleOutcome(
                cycle_index=cycle_index,
                target_id=target_id,
                queue=queue,
                read_event_seq=packet.event_seq,
                worker_summary=checkpoint_reason,
                verifier_verdict="brief_only",
                commit_action="no_op",
                stop_reason="checkpoint_required",
                wall_seconds=round(time.perf_counter() - t0, 3),
            )
        if not approval_callback(target_id, checkpoint_reason, packet):
            return CycleOutcome(
                cycle_index=cycle_index,
                target_id=target_id,
                queue=queue,
                read_event_seq=packet.event_seq,
                worker_summary=f"Operator declined checkpoint: {checkpoint_reason}",
                verifier_verdict="brief_only",
                commit_action="no_op",
                stop_reason="checkpoint_declined",
                wall_seconds=round(time.perf_counter() - t0, 3),
            )

    for field in ("max_wall_seconds", "cycle_timeout_seconds"):
        if getattr(config, field) is None:
            raise ValueError(f"Choose explicit {field} from the task estimate and user constraints before execution.")
    assert config.max_wall_seconds is not None and config.cycle_timeout_seconds is not None
    run_deadline = run_deadline if run_deadline is not None else cycle_started + config.max_wall_seconds
    cycle_deadline = cycle_started + config.cycle_timeout_seconds
    deadline = min(run_deadline, cycle_deadline)

    def deadline_reason() -> str | None:
        current = now()
        if current >= run_deadline:
            return "max_wall_seconds"
        if current >= cycle_deadline:
            return "cycle_timeout"
        return None

    selected_budgets = {name: getattr(config, name) for name in
                        ("max_wall_seconds", "cycle_timeout_seconds", "max_cluster_jobs")}

    def failed_outcome(reason: str, summary: str, *, exit_code: int | None = None,
                       admitted: bool = False, truncated: bool = False) -> CycleOutcome:
        return CycleOutcome(cycle_index=cycle_index, target_id=target_id, queue=queue,
            read_event_seq=packet.event_seq, worker_summary=summary[:2000],
            verifier_verdict="needs_revision", commit_action="no_op", stop_reason=reason,
            failure_reason=reason, worker_exit_code=exit_code, worker_admitted=admitted,
            selected_budgets=selected_budgets,
            output_truncated=truncated, wall_seconds=round(time.perf_counter() - t0, 3))

    if reason := deadline_reason():
        return failed_outcome(reason, "Local supervisor budget exhausted during preparation.")
    managed_scope = managed_scope or uuid.uuid4().hex
    configure_admission(root, managed_scope, config.max_cluster_jobs)
    active_jobs = _count_active_cluster_jobs(root)
    cluster_exhausted = config.max_cluster_jobs is not None and active_jobs >= config.max_cluster_jobs
    prompt = _build_worker_prompt(
        packet,
        queue=queue,
        suggested_action=suggested_action,
        cluster_budget_exhausted=cluster_exhausted,
    )
    before_sources = source_snapshot(root)
    checked_artifacts = artifact_sources(root, packet)
    locked_conventions = load_terminal_conventions(root)
    preflight = {"conventions": locked_conventions,
                 "matched_backtracks": packet.matching_backtracks,
                 "findings": check_sources(root, checked_artifacts, locked_conventions),
                 "scope": "Warnings before execution; changed supported text and target artifacts checked afterward. Not a filesystem sandbox."}
    prompt += "\n\nTerminal preflight:\n" + bounded_json(preflight, 8192)
    sys_ctx = load_workbench_system_context() if system_context is None else system_context
    sys_ctx = bounded_text(sys_ctx, 16384, label="system context")
    env = dict(os.environ)
    env["LEMMATA_PROJECT_ROOT"] = str(root)
    env["LEMMATA_MANAGED_ADMISSION_SCOPE"] = managed_scope
    invoke_worker = runner or run_agent_subprocess

    existing_proposals_before = (
        {p.name for p in eng.proposals_dir.glob("*.json")} if eng.proposals_dir.is_dir() else set()
    )

    activity_id = f"loop-{target_id}-{os.getpid()}"
    final_activity_state: Literal["done", "failed"] = "failed"
    final_activity_summary: str | None = None
    review_cycle_id = eng.begin_review_cycle()
    try:
        record_activity(
            root,
            WorkActivity(
                id=activity_id,
                kind="agent",
                role=queue,
                state="running",
                claim_ids=[target_id],
                title=f"{'Verify' if queue == 'verify' else 'Explore'}: {pre_node.title}",
                summary=suggested_action[:160],
                source="loop",
                pid=os.getpid(),
            ),
        )
        with tempfile.TemporaryDirectory(prefix="lemmata-loop-mcp-") as tmp_mcp:
            mcp_cfg = build_workbench_mcp_config(root, Path(tmp_mcp) / "mcp_config.json", managed_scope=managed_scope)
            mcp_spec = resolve_workbench_mcp_spec(root, managed_scope=managed_scope) if config.backend == "codex" else None
            argv = build_agent_command(
                config.backend,
                prompt,
                workspace_root=root,
                model=config.model,
                system_context=sys_ctx,
                mcp_config_path=mcp_cfg,
                mcp_server_spec=mcp_spec,
                with_mcp=True,
                allowed_tools="Read,Glob,Grep,Edit,Write,Bash,mcp__lemmata__*",
                max_turns=config.max_worker_turns,
            )
            if reason := deadline_reason():
                final_activity_summary = reason
                return failed_outcome(reason, "Local supervisor budget exhausted before worker admission.")
            worker_res = invoke_worker(argv, root, env, deadline - now())

        reply_text, _ = parse_agent_stream_json(worker_res.stdout)
        worker_summary = (reply_text or worker_res.stdout or worker_res.stderr).strip()
        truncated = worker_res.stdout_truncated or worker_res.stderr_truncated
        if truncated:
            worker_summary = "[Subprocess output omitted; retained bounded stream tails.]\n" + worker_summary
        reason = deadline_reason()
        if worker_res.exit_code != 0 or reason:
            reason = reason or "worker_failed"
            final_activity_summary = f"{reason}: worker exit {worker_res.exit_code}"
            return failed_outcome(reason,
                f"Worker exit {worker_res.exit_code}. Diagnostics (not completed findings):\n{worker_summary}",
                exit_code=worker_res.exit_code, admitted=True, truncated=truncated)

        after_sources = source_snapshot(root)
        changed_sources = {rel for rel, metadata in after_sources.items() if before_sources.get(rel) != metadata}
        post_errors = check_sources(root, checked_artifacts | changed_sources, locked_conventions)
        if post_errors:
            final_activity_summary = "postcheck_failed"
            return failed_outcome("postcheck_failed", "Terminal post-run checks failed; edits remain on disk:\n" +
                                  "\n".join(post_errors), exit_code=worker_res.exit_code, admitted=True,
                                  truncated=truncated)

        post_node = eng.get_node(target_id)
        post_sha = post_node.semantic_sha256() if post_node is not None else pre_sha
        existing_proposals_after = (
            {p.name for p in eng.proposals_dir.glob("*.json")} if eng.proposals_dir.is_dir() else set()
        )
        new_proposals = sorted(existing_proposals_after - existing_proposals_before)
        proposal_id = Path(new_proposals[-1]).stem if new_proposals else None

        commit_action: Literal["direct", "knowledge_pr", "conflict_deferred", "no_op"] = "no_op"
        if proposal_id:
            commit_action = "knowledge_pr"
            try:
                prop_data = json.loads((eng.proposals_dir / new_proposals[-1]).read_text(encoding="utf-8"))
                if bool(prop_data.get("concurrency_conflict")):
                    commit_action = "conflict_deferred"
            except (OSError, json.JSONDecodeError):
                pass
        elif post_node is not None and (post_sha != pre_sha or post_node.status != pre_status):
            commit_action = "direct"

        verdict: Literal["verified", "accepted", "proposed", "working", "draft", "refuted", "needs_revision", "brief_only"] = "brief_only"
        missing_checks: list[str] = []

        pending = eng.pending_review_claims(review_cycle_id)
        if post_node is not None and queue == "verify" and post_node.kind != ClaimKind.QUESTION:
            pending.setdefault(post_node.id, post_node.semantic_sha256())
        reviewed = []
        if pending:
            update_activity_state(root, activity_id, "running", summary="Running independent verifier")
        for claim_id, expected_hash in pending.items():
            raw_preimage = eng._current_disk_hashes([claim_id])[claim_id] or "absent"
            candidate = eng.get_node(claim_id)
            if candidate is None or candidate.semantic_sha256() != expected_hash:
                verdict = "needs_revision"
                missing_checks.append(f"Claim {claim_id} changed before independent review.")
                continue
            evidence = eng.review_evidence_snapshot(candidate)
            v_res = run_independent_verifier(root, candidate, config=config, verifier_runner=verifier_runner,
                                             deadline=deadline, clock=now)
            if deadline_reason():
                v_res = VerifierResult(rationale="Independent review exceeded the local supervisor deadline.",
                                       missing_checks=["Repeat the review within the selected task budget."])
            eng.store.append_event(action="independent_review_result", actor="lemmata-verifier",
                payload={"claim_id": candidate.id, "reviewed_sha256": expected_hash,
                         "cycle_id": review_cycle_id, "evidence_sha256": evidence, **v_res.model_dump(mode="json")})
            reviewed.append((candidate.id, expected_hash, raw_preimage, evidence, v_res))
            if candidate.id == target_id:
                verdict = v_res.verdict
            missing_checks.extend(v_res.missing_checks)
        for claim_id, expected_hash, raw_preimage, evidence, v_res in reviewed:
            if deadline_reason():
                v_res = VerifierResult(rationale="Review publication deadline exhausted.",
                                       missing_checks=["Repeat the review within the selected task budget."])
                verdict = "needs_revision"
            status = (EpistemicStatus.ACCEPTED if v_res.verdict in ("verified", "accepted")
                      else EpistemicStatus.REFUTED if v_res.verdict == "refuted"
                      else EpistemicStatus.DRAFT)
            if eng.publish_reviewed_claim(claim_id, expected_hash, review_cycle_id,
                                          rationale=v_res.rationale, status=status, evidence=evidence,
                                          expected_markdown_sha256=raw_preimage):
                commit_action = "direct"
            else:
                verdict = "needs_revision"
                missing_checks.append(f"Claim {claim_id} or its evidence changed during independent review.")
        if not pending and post_node is not None and queue != "explore":
            verdict = "refuted" if post_node.status == EpistemicStatus.REFUTED else "draft"

        brief_path_str: str | None = None
        if queue == "explore" or config.intent == "explore_question":
            bp = write_physics_brief(
                root,
                target_id=target_id,
                target_title=pre_node.title,
                queue=queue,
                read_event_seq=packet.event_seq,
                worker_summary=worker_summary,
                verifier_verdict=verdict,
                missing_checks=missing_checks,
            )
            brief_path_str = str(bp.relative_to(root))
        with suppress(Exception):
            from lemmata_kg.curate_trigger import trigger_async_curation

            trigger_async_curation(root, reason="loop_cycle")

        failure = deadline_reason() or ("review_failed" if verdict == "needs_revision" else None)
        final_activity_state = "failed" if failure else "done"
        final_activity_summary = failure or f"Finished ({verdict})"
        return CycleOutcome(
            cycle_index=cycle_index,
            target_id=target_id,
            queue=queue,
            read_event_seq=packet.event_seq,
            worker_summary=worker_summary[:2000],
            verifier_verdict=verdict,
            commit_action=commit_action,
            brief_path=brief_path_str,
            proposal_id=proposal_id,
            stop_reason=failure,
            failure_reason=failure,
            worker_exit_code=worker_res.exit_code,
            worker_admitted=True,
            output_truncated=truncated,
            selected_budgets=selected_budgets,
            wall_seconds=round(time.perf_counter() - t0, 3),
        )
    finally:
        eng.finish_review_cycle(review_cycle_id)
        with suppress(Exception):
            update_activity_state(
                root,
                activity_id,
                final_activity_state,
                summary=final_activity_summary,
            )


def run_research_loop(
    workspace_root: Path | str,
    config: LoopConfig,
    *,
    runner: AgentRunner | None = None,
    verifier_runner: AgentRunner | None = None,
    approval_callback: ApprovalCallback | None = None,
    system_context: str | None = None,
    clock: Callable[[], float] | None = None,
) -> list[CycleOutcome]:
    """Run bounded idempotent cycles under hard external budgets until goal or cap trips."""
    if config.mode == "autonomous" and config.intent == "auto":
        raise ValueError(
            "Autonomous mode requires an explicit intent ('verify_lens' or 'explore_question')."
        )

    root = Path(workspace_root).expanduser().resolve()
    now = clock or time.monotonic
    start_t = now()
    run_deadline = start_t + config.max_wall_seconds if config.max_wall_seconds is not None else None
    outcomes: list[CycleOutcome] = []
    consecutive_failures = 0
    probe_steps = 0
    cycle_limit = 1 if config.mode == "step" else config.max_cycles

    managed_scope = uuid.uuid4().hex

    for idx in range(1, cycle_limit + 1):
        if not config.dry_run and run_deadline is not None and now() >= run_deadline:
            outcomes.append(
                CycleOutcome(
                    cycle_index=idx,
                    target_id=config.target_id,
                    queue="explore" if config.intent == "explore_question" else "verify",
                    read_event_seq=KnowledgeGraphEngine(root).latest_event_seq(),
                    worker_summary=f"Stopped: reached max_wall_seconds={config.max_wall_seconds}.",
                    verifier_verdict="brief_only",
                    commit_action="no_op",
                    stop_reason="max_wall_seconds",
                    failure_reason="max_wall_seconds",
                )
            )
            break

        outcome = run_single_cycle(
            workspace_root,
            config,
            cycle_index=idx,
            runner=runner,
            verifier_runner=verifier_runner,
            approval_callback=approval_callback,
            system_context=system_context,
            run_deadline=run_deadline,
            clock=now,
            probe_steps_remaining=config.max_probe_steps - probe_steps,
            managed_scope=managed_scope,
        )
        outcomes.append(outcome)

        if outcome.queue == "explore" and outcome.worker_admitted:
            probe_steps += 1

        if outcome.stop_reason in {
            "lens_ready",
            "verify_queue_empty",
            "explore_queue_empty",
            "frontier_empty",
            "checkpoint_required",
            "checkpoint_declined",
            "dry_run",
            "max_probe_steps",
            "max_wall_seconds",
            "cycle_timeout",
        }:
            break

        is_failure = (
            outcome.stop_reason == "worker_failed"
            or outcome.verifier_verdict == "needs_revision"
        )
        if is_failure:
            consecutive_failures += 1
            if consecutive_failures >= config.max_consecutive_failures:
                outcomes[-1] = outcome.model_copy(
                    update={"stop_reason": "max_consecutive_failures"}
                )
                break
        else:
            consecutive_failures = 0

    return outcomes
