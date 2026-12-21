"""Hierarchical Editorial Board Knowledge Graph Synthesizer (`lemmata-kg`).

Implements a 4-stage, volume-bias-resistant synthesis pipeline (`contender_y`) that
turns a raw multi-folder physics research workspace into a prioritized Living
Knowledge Graph under `knowledge/claims/`:

1. **Stage 1 — Deterministic Cartography (`scan_research_corpus`):**
   Pure-Python (< 1 s) corpus inventory collapsing draft version series into
   workstream families and grouping them into topical batches of up to
   `max_families_per_batch` families with clear lineage boundaries.
2. **Stage 2 — Parallel Workstream Dossier Map (`ThreadPoolExecutor`):**
   Read-only parallel `claude -p --model <map_model>` workers inspect canonical
   and key supporting/audit files in each batch and emit compact JSON dossiers
   including a mandatory critical assessment of why each branch may be dead or
   tangential (neutralizing file-volume bias).
3. **Stage 3 — Chief-Editor Spine Synthesis (`claude -p --model <editor_model>`):**
   Equipped with full `lemmata-mcp` + upgraded organizer context, reads
   all dossiers + the `CorpusInventory` centrality table and builds the graph via
   `record_claims_batch` (3–7 `core` spine claims, `supporting`, `exploratory`,
   `archived`, `knowledge/BACKTRACKS.md`, and `audit_knowledge_structure`).
4. **Stage 4 — Cold Devil's Advocate Pruner (`claude -p --model <pruner_model>`):**
   Adversarially challenges every `core` claim against central-thesis criteria,
   audits epistemic honesty against validation files, fixes every structural
   issue flagged by `audit_knowledge_structure`, and ensures a clean
   `knowledge/lenses/main-paper.yaml` lens is persisted via `save_lens`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml
from lemmata_core.models import ClaimPriority
from pydantic import BaseModel, Field

from lemmata_kg.engine import KnowledgeGraphEngine
from lemmata_kg.markdown_store import parse_claim_markdown
from lemmata_kg.organizer import (
    CorpusFamily,
    CorpusInventory,
    GraphStructureAudit,
    LensSpec,
    _canonical_file_cap,
    analyze_knowledge_graph,
    save_lens,
    scan_research_corpus,
)

# Patterns flagging black-box workbench source dives in agent tool inputs
_PLUGIN_SOURCE_DIVE_RE = re.compile(
    r"(?:"
    r"\.acpira/plugins"
    r"|workspace_bin\.json"
    r"|workbench_mcp\.py"
    r"|workbench_service\.py"
    r"|(?<![A-Za-z0-9_])lemmata_kg/"
    r"|(?<![A-Za-z0-9_])lemmata_core/"
    r"|lemmata/packages"
    r")",
    re.IGNORECASE,
)

_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)
_VALID_VERIFICATION_STATUSES = frozenset(
    {"verified", "partial", "audit_caveats", "unverified", "superseded", "dropped"}
)
_AUDIT_PATH_RE = re.compile(
    r"(?:^|[\s_\-/\.])(audit|audits|validation|validate|verify|verification|check|checks|review|critique|benchmark)(?:$|[\s_\-/\.])",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Public Data Models
# ---------------------------------------------------------------------------


AgentBackend = Literal["claude", "codex"]
_DEFAULT_CODEX_MODEL = os.environ.get("LEMMATA_CODEX_MODEL", "").strip()


class WorkstreamDossier(BaseModel):
    """Structured Stage-2 summary for one research corpus workstream family."""

    family_id: str
    summary: str = ""
    central_results: list[Any] = Field(default_factory=list)
    verification_status: str = "unverified"
    candidate_claims: list[dict[str, Any]] = Field(default_factory=list)
    reasons_this_branch_may_be_dead_or_tangential: list[str] = Field(default_factory=list)
    cross_family_dependencies: list[str] = Field(default_factory=list)
    from_fallback: bool = False
    parse_error: str | None = None


@dataclass(frozen=True)
class ClaudeInvocationResult:
    """Captured stdout/stderr/exit status of one headless `claude -p` call."""

    exit_code: int
    stdout: str
    stderr: str
    wall_seconds: float


class ClaudeRunner(Protocol):
    def __call__(
        self,
        argv: list[str],
        cwd: Path,
        env: dict[str, str],
        timeout_s: int,
    ) -> ClaudeInvocationResult: ...


@dataclass
class StageSummary:
    """Execution telemetry for one stage (or map worker batch) of synthesis."""

    stage: str
    wall_seconds: float
    exit_code: int = 0
    tool_calls_count: int = 0
    error_count: int = 0
    plugin_source_dive_count: int = 0
    transcript_path: str | None = None


@dataclass
class SynthesisResult:
    """Structured outcome of `run_editorial_board_synthesis`."""

    workspace_root: str
    stage_wall_seconds: dict[str, float]
    total_wall_seconds: float
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_calls_count: int = 0
    error_count: int = 0
    plugin_source_dive_count: int = 0
    dossier_count: int = 0
    fallback_dossier_count: int = 0
    batch_count: int = 0
    lens_path: str | None = None
    transcript_paths: dict[str, str] = field(default_factory=dict)
    dossiers: list[dict[str, Any]] = field(default_factory=list)
    stage_details: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RefereePolishResult:
    """Structured outcome of `run_cold_referee_polish`."""

    workspace_root: str
    wall_seconds: float
    exit_code: int = 0
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_calls_count: int = 0
    error_count: int = 0
    plugin_source_dive_count: int = 0
    initial_issue_count: int = 0
    final_issue_count: int = 0
    lens_path: str | None = None
    transcript_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Pure Helpers: Stream Parsing, Source-Dive Detection, Batching & JSON Parsing
# ---------------------------------------------------------------------------


def _iter_strings(obj: Any) -> list[str]:
    """Recursively collect string scalars from nested tool-call input structures."""
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, Mapping):
        for k, v in obj.items():
            if isinstance(k, str):
                out.append(k)
            out.extend(_iter_strings(v))
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            out.extend(_iter_strings(item))
    return out


def count_plugin_source_dives(tool_calls: Sequence[Mapping[str, Any]]) -> int:
    """Count tool calls inspecting installed plugin internals or workbench source files."""
    dives = 0
    for tc in tool_calls:
        payloads: list[str] = []
        for key in ("input", "arguments", "command"):
            if key in tc and tc[key] is not None:
                payloads.extend(_iter_strings(tc[key]))
        if any(_PLUGIN_SOURCE_DIVE_RE.search(text) for text in payloads):
            dives += 1
    return dives


def parse_claude_stream_json(raw_jsonl: str) -> tuple[str, list[dict[str, Any]]]:
    """Parse headless `claude -p --output-format stream-json --verbose` JSONL output."""
    assistant_chunks: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    tool_by_id: dict[str, dict[str, Any]] = {}
    tool_starts: dict[str, float] = {}

    for idx, line in enumerate(raw_jsonl.splitlines()):
        stripped = line.strip()
        if not stripped or not stripped.startswith("{"):
            continue
        try:
            ev = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue

        ev_type = str(ev.get("type") or "")
        if ev_type == "assistant":
            raw_msg = ev.get("message")
            msg: dict[str, Any] = raw_msg if isinstance(raw_msg, dict) else {}
            for block in msg.get("content") or []:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text" and block.get("text"):
                    assistant_chunks.append(str(block["text"]))
                elif btype == "tool_use":
                    tid = str(block.get("id") or f"tc-{idx}")
                    name = str(block.get("name") or "")
                    tc: dict[str, Any] = {
                        "id": tid,
                        "name": name,
                        "input": block.get("input"),
                        "duration_s": None,
                        "is_error": False,
                    }
                    tool_starts[tid] = float(ev.get("timestamp_ms", 0) or 0) / 1000.0
                    tool_calls.append(tc)
                    tool_by_id[tid] = tc
        elif ev_type == "user":
            raw_msg = ev.get("message")
            msg = raw_msg if isinstance(raw_msg, dict) else {}
            for block in msg.get("content") or []:
                if not isinstance(block, dict) or block.get("type") != "tool_result":
                    continue
                tid = str(block.get("tool_use_id") or "")
                tc_ref = tool_by_id.get(tid)
                if tc_ref is None:
                    continue
                t_end = float(ev.get("timestamp_ms", 0) or 0) / 1000.0
                t_start = tool_starts.get(tid, 0.0)
                if t_end > t_start > 0:
                    tc_ref["duration_s"] = round(t_end - t_start, 3)
                is_err = bool(block.get("is_error"))
                result_text = _extract_tool_result_text(block.get("content"))
                if not is_err and _looks_like_mcp_error_payload(tc_ref["name"], result_text):
                    is_err = True
                tc_ref["is_error"] = is_err
        elif ev_type == "result" and ev.get("result") and not assistant_chunks:
            assistant_chunks.append(str(ev["result"]))
        elif ev_type == "item.completed":
            item = ev.get("item")
            if not isinstance(item, dict):
                continue
            itype = str(item.get("type") or "")
            if itype in ("agent_message", "assistant_message", "message") and item.get("text"):
                assistant_chunks.append(str(item["text"]))
            elif itype == "mcp_tool_call":
                server = str(item.get("server") or "mcp")
                tool = str(item.get("tool") or "")
                full_name = f"mcp__{server}__{tool}" if tool else server
                result_obj = item.get("result")
                result_text = (
                    _extract_tool_result_text(result_obj.get("content"))
                    if isinstance(result_obj, dict)
                    else _extract_tool_result_text(result_obj)
                )
                is_err = bool(item.get("error")) or str(item.get("status") or "") == "failed"
                if not is_err and _looks_like_mcp_error_payload(full_name, result_text):
                    is_err = True
                tool_calls.append(
                    {
                        "id": str(item.get("id") or f"cx-mcp-{idx}"),
                        "name": full_name,
                        "input": item.get("arguments"),
                        "duration_s": item.get("duration_s"),
                        "is_error": is_err,
                    }
                )
            elif itype in ("command_execution", "tool_call", "function_call"):
                tool_calls.append(
                    {
                        "id": str(item.get("id") or f"cx-tc-{idx}"),
                        "name": str(item.get("tool") or item.get("name") or itype),
                        "input": item.get("arguments") or item.get("command") or item.get("input"),
                        "duration_s": item.get("duration_s"),
                        "is_error": str(item.get("status") or "") == "failed",
                    }
                )

    return "\n\n".join(c.strip() for c in assistant_chunks if c.strip()), tool_calls


def _extract_tool_result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    return ""


def _looks_like_mcp_error_payload(tool_name: str, result_text: str) -> bool:
    if not tool_name.startswith("mcp__"):
        return False
    stripped = result_text.strip()
    if not stripped.startswith("{"):
        return False
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return False
    return isinstance(parsed, dict) and bool(parsed.get("error"))


def count_mcp_tool_errors(tool_calls: Sequence[Mapping[str, Any]]) -> int:
    """Count MCP workbench tool calls that returned an error."""
    return sum(
        1
        for tc in tool_calls
        if str(tc.get("name") or "").startswith("mcp__") and bool(tc.get("is_error"))
    )


def batch_corpus_families(
    families: Sequence[CorpusFamily],
    *,
    max_families_per_batch: int = 4,
) -> list[list[CorpusFamily]]:
    """Group corpus families into topical batches of <= `max_families_per_batch` keeping lineage clear."""
    limit = max(1, int(max_families_per_batch))
    if not families:
        return []

    # Preserve lineage separation while grouping by lineage + top directory
    by_lineage: dict[str, dict[str, list[CorpusFamily]]] = defaultdict(lambda: defaultdict(list))
    lineage_order: list[str] = []
    for fam in families:
        lineage_key = str(fam.lineage_hint)
        if lineage_key not in by_lineage:
            lineage_order.append(lineage_key)
        top_dir = fam.directory.split("/", 1)[0] if fam.directory else "_root"
        by_lineage[lineage_key][top_dir].append(fam)

    batches: list[list[CorpusFamily]] = []
    for lineage_key in lineage_order:
        dir_groups = by_lineage[lineage_key]
        pending_small: list[CorpusFamily] = []
        for _top_dir, group_fams in dir_groups.items():
            # Keep deterministic centrality-first ordering from scan_research_corpus
            if len(group_fams) >= limit:
                for i in range(0, len(group_fams), limit):
                    chunk = group_fams[i : i + limit]
                    if len(chunk) == limit:
                        batches.append(chunk)
                    else:
                        pending_small.extend(chunk)
            else:
                pending_small.extend(group_fams)

            while len(pending_small) >= limit:
                batches.append(pending_small[:limit])
                pending_small = pending_small[limit:]

        if pending_small:
            batches.append(pending_small)

    return batches


def _normalize_verification_status(raw: Any, lineage_hint: str) -> str:
    val = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    if val in _VALID_VERIFICATION_STATUSES:
        return val
    if "caveat" in val or "audit" in val or "issue" in val:
        return "audit_caveats"
    if "supersed" in val:
        return "superseded"
    if "drop" in val or "obsolete" in val or "abandon" in val:
        return "dropped"
    if "part" in val or "prelim" in val:
        return "partial"
    if "verif" in val or "proven" in val or "confirm" in val:
        return "verified"
    if lineage_hint in {"superseded_draft", "obsolete_draft"}:
        return "superseded"
    return "unverified"


def _as_str_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        return [s] if s else []
    if isinstance(raw, list):
        out: list[str] = []
        for item in raw:
            if isinstance(item, str):
                s = item.strip()
                if s:
                    out.append(s)
            elif item is not None:
                out.append(json.dumps(item, ensure_ascii=False))
        return out
    return [str(raw)]


def _extract_json_payloads(text: str) -> list[Any]:
    """Extract JSON values from fenced code blocks first, falling back to raw JSON scan."""
    payloads: list[Any] = []

    for m in _FENCED_JSON_RE.finditer(text):
        block = m.group(1).strip()
        if not block:
            continue
        try:
            payloads.append(json.loads(block))
        except json.JSONDecodeError:
            continue
    if payloads:
        return payloads

    stripped = text.strip()
    if stripped:
        try:
            return [json.loads(stripped)]
        except json.JSONDecodeError:
            pass

    decoder = json.JSONDecoder()
    idx = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if ch in "{[":
            try:
                val, end_idx = decoder.raw_decode(text, idx)
                payloads.append(val)
                idx = end_idx
                continue
            except json.JSONDecodeError:
                pass
        idx += 1
    return payloads


def _flatten_dossier_dicts(payloads: Sequence[Any]) -> list[dict[str, Any]]:
    """Flatten parsed JSON payloads into candidate dossier dicts."""
    out: list[dict[str, Any]] = []
    for payload in payloads:
        if isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    out.append(item)
        elif isinstance(payload, dict):
            if isinstance(payload.get("dossiers"), list):
                for item in payload["dossiers"]:
                    if isinstance(item, dict):
                        out.append(item)
            elif isinstance(payload.get("families"), list):
                for item in payload["families"]:
                    if isinstance(item, dict):
                        out.append(item)
            elif any(
                k in payload
                for k in (
                    "family_id",
                    "summary",
                    "central_results",
                    "candidate_claims",
                    "reasons_this_branch_may_be_dead_or_tangential",
                )
            ):
                out.append(payload)
    return out


def _build_fallback_dossier(fam: CorpusFamily, error_reason: str) -> WorkstreamDossier:
    default_status = (
        "superseded"
        if fam.lineage_hint in {"superseded_draft", "obsolete_draft"}
        else ("audit_caveats" if fam.has_audit_or_validation else "unverified")
    )
    return WorkstreamDossier(
        family_id=fam.family_id,
        summary=fam.excerpt or f"Workstream family '{fam.label}' ({fam.total_files} files).",
        central_results=[],
        verification_status=default_status,
        candidate_claims=[],
        reasons_this_branch_may_be_dead_or_tangential=[
            f"Fallback dossier from CorpusInventory (lineage={fam.lineage_hint}; {error_reason})."
        ],
        cross_family_dependencies=list(fam.referenced_by_families),
        from_fallback=True,
        parse_error=error_reason,
    )


def extract_dossiers_from_text(
    reply_text: str,
    batch_families: Sequence[CorpusFamily],
) -> tuple[list[WorkstreamDossier], list[str]]:
    """Parse Stage-2 map worker JSON output into `WorkstreamDossier` objects with graceful fallback.

    Returns `(dossiers, parse_errors)`. Any family missing from valid JSON output
    falls back to its deterministic `CorpusInventory` excerpt and records an error.
    """
    fam_by_id = {f.family_id: f for f in batch_families}
    payloads = _extract_json_payloads(reply_text)
    raw_dicts = _flatten_dossier_dicts(payloads)

    parse_errors: list[str] = []
    parsed_by_id: dict[str, WorkstreamDossier] = {}

    if not raw_dicts:
        parse_errors.append("No valid JSON dossier object/array found in map worker reply.")
    else:
        for idx, item in enumerate(raw_dicts):
            raw_fid = str(item.get("family_id") or "").strip()
            if not raw_fid and len(batch_families) == 1:
                raw_fid = batch_families[0].family_id
            if not raw_fid:
                parse_errors.append(f"Dossier entry #{idx} missing family_id.")
                continue

            fam_ref = fam_by_id.get(raw_fid)
            lineage = fam_ref.lineage_hint if fam_ref is not None else "active_note"
            raw_claims = item.get("candidate_claims")
            clean_claims = (
                [c for c in raw_claims if isinstance(c, dict)]
                if isinstance(raw_claims, list)
                else []
            )
            raw_results = item.get("central_results")
            clean_results = (
                list(raw_results)
                if isinstance(raw_results, list)
                else ([raw_results] if raw_results else [])
            )
            reasons = _as_str_list(item.get("reasons_this_branch_may_be_dead_or_tangential"))
            if not reasons:
                reasons = ["No dead-end or tangentiality caveats explicitly noted by map worker."]

            dossier = WorkstreamDossier(
                family_id=raw_fid,
                summary=str(item.get("summary") or (fam_ref.excerpt if fam_ref else "")).strip(),
                central_results=clean_results,
                verification_status=_normalize_verification_status(
                    item.get("verification_status"), lineage
                ),
                candidate_claims=clean_claims,
                reasons_this_branch_may_be_dead_or_tangential=reasons,
                cross_family_dependencies=_as_str_list(item.get("cross_family_dependencies")),
                from_fallback=False,
                parse_error=None,
            )
            parsed_by_id[raw_fid] = dossier

    ordered: list[WorkstreamDossier] = []
    for fam in batch_families:
        if fam.family_id in parsed_by_id:
            ordered.append(parsed_by_id[fam.family_id])
        else:
            err = f"Missing parsed dossier for family '{fam.family_id}'"
            if not parse_errors or all(fam.family_id not in pe for pe in parse_errors):
                parse_errors.append(err)
            ordered.append(_build_fallback_dossier(fam, err))

    # Preserve any extra valid dossiers returned by the worker (if ids didn't match batch keys)
    for fid, dos in parsed_by_id.items():
        if fid not in fam_by_id:
            ordered.append(dos)

    return ordered, parse_errors


# ---------------------------------------------------------------------------
# Repo & Subprocess Plumbing
# ---------------------------------------------------------------------------


def _find_repo_root() -> Path | None:
    cur = Path(__file__).resolve().parent
    for parent in (cur, *cur.parents):
        if (parent / "plugins" / "lemmata" / "run_mcp.py").is_file():
            return parent
    try:
        import lemmata_cli

        bundled = Path(lemmata_cli.__file__).resolve().parent / "_bundled"
        if (bundled / "plugins" / "lemmata" / "run_mcp.py").is_file():
            return bundled
    except Exception:
        pass
    return None


def load_workbench_system_context(repo_root: Path | None = None) -> str:
    """Load the upgraded `physics_context.md` + `SKILL.md` organizer system context."""
    root = repo_root or _find_repo_root()
    if root is None:
        return ""
    parts: list[str] = []
    for rel in (
        "plugins/lemmata/prompts/physics_context.md",
        "plugins/lemmata/skills/lemmata/SKILL.md",
    ):
        p = root / rel
        if p.is_file():
            parts.append(p.read_text(encoding="utf-8").strip())
    return "\n\n---\n\n".join(parts)


def resolve_workbench_mcp_spec(
    workspace_root: Path,
    *,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Return `{command, args, env}` for launching `lemmata-mcp` against `workspace_root`."""
    resolved_ws = workspace_root.expanduser().resolve()
    root = repo_root or _find_repo_root()
    mcp_env = {"LEMMATA_PROJECT_ROOT": str(resolved_ws)}

    if root is not None:
        run_mcp = root / "plugins" / "lemmata" / "run_mcp.py"
        venv_py = root / ".venv" / "bin" / "python"
        py_exe = str(venv_py) if venv_py.is_file() else sys.executable
        return {
            "command": py_exe,
            "args": [str(run_mcp), "lemmata-mcp"],
            "env": mcp_env,
        }
    return {
        "command": "lemmata-mcp",
        "args": [],
        "env": mcp_env,
    }


def build_workbench_mcp_config(
    workspace_root: Path,
    cfg_path: Path,
    *,
    repo_root: Path | None = None,
) -> Path:
    """Write an MCP JSON config pointing headless Claude at `lemmata-mcp`."""
    server_spec = resolve_workbench_mcp_spec(workspace_root, repo_root=repo_root)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps({"mcpServers": {"lemmata": server_spec}}, indent=2) + "\n",
        encoding="utf-8",
    )
    return cfg_path


def _toml_inline_table(mapping: Mapping[str, str]) -> str:
    pairs = [f"{k}={json.dumps(v)}" for k, v in mapping.items()]
    return "{" + ", ".join(pairs) + "}"


def build_agent_command(
    backend: AgentBackend,
    prompt: str,
    *,
    workspace_root: Path,
    model: str,
    system_context: str = "",
    mcp_config_path: Path | None = None,
    with_mcp: bool = True,
    disallowed_tools: Sequence[str] = (),
    reasoning_effort: str = "high",
    allow_unsafe_bypass: bool = False,
) -> list[str]:
    """Build headless CLI argv for either `claude` or `codex` with identical MCP wiring."""
    root = workspace_root.expanduser().resolve()
    if backend == "claude":
        argv = [
            "claude",
            "-p",
            prompt,
            "--model",
            model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
        ]
        if allow_unsafe_bypass:
            argv.extend(["--permission-mode", "bypassPermissions"])
        else:
            allowed = "Read,Glob,Grep,mcp__lemmata__*" if with_mcp else "Read,Glob,Grep"
            argv.extend(["--allowedTools", allowed])
        if with_mcp and mcp_config_path is not None:
            argv.extend(["--mcp-config", str(mcp_config_path), "--strict-mcp-config"])
        if disallowed_tools:
            argv.extend(["--disallowedTools", ",".join(disallowed_tools)])
        if system_context:
            argv.extend(["--append-system-prompt", system_context])
        return argv

    if backend == "codex":
        effective_model = _DEFAULT_CODEX_MODEL if model in ("sonnet", "haiku", "opus", "") else model
        full_prompt = f"{system_context}\n\n---\n\n{prompt}" if system_context else prompt
        argv = [
            "codex",
            "exec",
        ]
        if effective_model:
            argv.extend(["-m", effective_model])
        argv.extend(
            [
                "-c",
                f"model_reasoning_effort={json.dumps(reasoning_effort)}",
                "--skip-git-repo-check",
                "--json",
                "-C",
                str(root),
            ]
        )
        if allow_unsafe_bypass:
            argv.extend(["-c", 'approval_policy="never"', "--dangerously-bypass-approvals-and-sandbox"])
        else:
            argv.extend(["--sandbox", "workspace-write"])
        if with_mcp:
            spec = resolve_workbench_mcp_spec(root)
            argv.extend(
                [
                    "-c",
                    f"mcp_servers.lemmata.command={json.dumps(spec['command'])}",
                    "-c",
                    f"mcp_servers.lemmata.args={json.dumps(spec['args'])}",
                    "-c",
                    f"mcp_servers.lemmata.env={_toml_inline_table(spec['env'])}",
                ]
            )
        argv.append(full_prompt)
        return argv

    raise ValueError(f"Unsupported backend: {backend!r}")


def _default_claude_runner(
    argv: list[str],
    cwd: Path,
    env: dict[str, str],
    timeout_s: int,
) -> ClaudeInvocationResult:
    """Invoke headless `claude -p` in `cwd` and capture full stdout/stderr/wall time."""
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        return ClaudeInvocationResult(
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            wall_seconds=time.perf_counter() - t0,
        )
    except subprocess.TimeoutExpired as exc:
        raw_out = (
            exc.stdout.decode("utf-8", errors="ignore")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        )
        return ClaudeInvocationResult(
            exit_code=124,
            stdout=raw_out,
            stderr=f"Timeout after {timeout_s}s",
            wall_seconds=time.perf_counter() - t0,
        )
    except FileNotFoundError as exc:
        return ClaudeInvocationResult(
            exit_code=127,
            stdout="",
            stderr=f"CLI binary not found: {exc}",
            wall_seconds=time.perf_counter() - t0,
        )


# ---------------------------------------------------------------------------
# Stage Prompts
# ---------------------------------------------------------------------------


def _format_inventory_table(inventory: CorpusInventory) -> str:
    lines = [
        "| family_id | lineage | files | kb | superseded | audit | in_deg | centrality | canonical_files |",
        "| --- | --- | ---: | ---: | ---: | :---: | ---: | ---: | --- |",
    ]
    for fam in inventory.families:
        cap = _canonical_file_cap(fam.lineage_hint)
        canon = ", ".join(fam.canonical_files[:cap])
        if len(fam.canonical_files) > cap:
            canon += f" (+{len(fam.canonical_files) - cap})"
        lines.append(
            f"| `{fam.family_id}` | `{fam.lineage_hint}` | {fam.total_files} | "
            f"{fam.total_kb:.1f} | {fam.superseded_version_count} | "
            f"{'yes' if fam.has_audit_or_validation else 'no'} | "
            f"{fam.cross_family_in_degree} | {fam.size_normalized_centrality:.3f} | {canon} |"
        )
    return "\n".join(lines)


def _build_stage2_map_prompt(batch: Sequence[CorpusFamily], batch_index: int) -> str:
    family_specs = []
    for fam in batch:
        family_specs.append(
            {
                "family_id": fam.family_id,
                "label": fam.label,
                "lineage_hint": fam.lineage_hint,
                "directory": fam.directory,
                "total_files": fam.total_files,
                "total_kb": fam.total_kb,
                "superseded_version_count": fam.superseded_version_count,
                "has_audit_or_validation": fam.has_audit_or_validation,
                "size_normalized_centrality": fam.size_normalized_centrality,
                "canonical_files": fam.canonical_files[:15],
                "supporting_files": fam.supporting_files[:15],
                "superseded_files": fam.superseded_files[:6],
                "excerpt": fam.excerpt,
            }
        )

    return (
        f"You are Workstream Map Analyst #{batch_index + 1} on an Editorial Board organizing a "
        "physics research workspace into a Living Knowledge Graph.\n\n"
        "Strictly read-only task: inspect the canonical and key supporting/audit files for EACH "
        "assigned workstream family below, using only file-reading tools inside the current workspace. "
        "NEVER read `~/.acpira/plugins`, `workspace_bin.json`, or workbench package source files.\n\n"
        "Assigned workstream families:\n"
        f"```json\n{json.dumps(family_specs, indent=2, ensure_ascii=False)}\n```\n\n"
        "Instructions:\n"
        "1. Read the canonical file(s) and any audit/validation/critique files for each assigned family. "
        "If a family contains many files (`total_files > 10`), use `Glob` inside its `directory` to "
        "discover all distinct sub-notes/topics before summarizing so no major theorem or audit is missed.\n"
        "2. Do NOT inflate importance based on file length or folder size. Actively look for evidence "
        "that a branch is tangential, an exploratory side application, superseded by a newer note, or "
        "blocked by unresolved numerical/analytical caveats.\n"
        "3. Emit a single fenced ```json ... ``` block containing a JSON array with ONE object per "
        "assigned `family_id`, using this exact schema:\n"
        "```json\n"
        "[\n"
        "  {\n"
        '    "family_id": "<exact family_id>",\n'
        '    "summary": "<2-4 sentence physics summary>",\n'
        '    "central_results": [\n'
        '      {"result": "<equation/theorem/numerical result>", "file": "<exact workspace-relative path>"}\n'
        "    ],\n"
        '    "verification_status": "verified|partial|audit_caveats|unverified|superseded|dropped",\n'
        '    "candidate_claims": [\n'
        "      {\n"
        '        "id_hint": "<short slug>",\n'
        '        "title": "<concise physics title>",\n'
        '        "kind": "question|claim|lemma|derivation|evidence|assumption|regime|negative_result|source|figure",\n'
        '        "statement": "<atomic physical statement with clean $...$ LaTeX>",\n'
        '        "status": "proposed|stale|refuted|superseded",\n'
        '        "artifacts": ["<exact workspace-relative path>"],\n'
        '        "edges_hint": ["<depends_on|supports|supersedes|refutes|assumes> -> <target topic/family>"]\n'
        "      }\n"
        "    ],\n"
        '    "reasons_this_branch_may_be_dead_or_tangential": [\n'
        '      "<explicit critical reason this branch could be supporting, exploratory, superseded, or dead>"\n'
        "    ],\n"
        '    "cross_family_dependencies": ["<other family_id or topic it relies on or feeds into>"]\n'
        "  }\n"
        "]\n"
        "```\n"
        "Every file path in `central_results` and `artifacts` MUST exist in this workspace."
    )


def _compact_dossiers_json(dossiers: Sequence[WorkstreamDossier], max_chars: int = 48000) -> str:
    raw_list = [d.model_dump(mode="json") for d in dossiers]
    text = json.dumps(raw_list, indent=2, ensure_ascii=False)
    if len(text) <= max_chars:
        return text
    # Trim verbose fields evenly across dossiers while preserving critical fields
    trimmed = []
    for d in raw_list:
        trimmed.append(
            {
                "family_id": d["family_id"],
                "verification_status": d["verification_status"],
                "summary": str(d.get("summary", ""))[:500],
                "central_results": list(d.get("central_results", []))[:4],
                "candidate_claims": list(d.get("candidate_claims", []))[:3],
                "reasons_this_branch_may_be_dead_or_tangential": list(
                    d.get("reasons_this_branch_may_be_dead_or_tangential", [])
                )[:3],
                "cross_family_dependencies": list(d.get("cross_family_dependencies", []))[:5],
            }
        )
    out = json.dumps(trimmed, indent=2, ensure_ascii=False)
    return out[:max_chars]


def _build_stage3_editor_prompt(
    inventory: CorpusInventory,
    dossiers: Sequence[WorkstreamDossier],
) -> str:
    inv_table = _format_inventory_table(inventory)
    dossiers_json = _compact_dossiers_json(dossiers)
    return (
        "You are the Chief Editor on an Editorial Board synthesizing a complete Living Knowledge "
        "Graph for this physics research workspace.\n\n"
        "## Corpus Inventory (Equalized Structural Cartography)\n"
        f"{inv_table}\n\n"
        "## Workstream Dossiers (Stage-2 Parallel Map)\n"
        f"```json\n{dossiers_json}\n```\n\n"
        "## Chief-Editor Synthesis Mandate\n"
        "Use `record_claims_batch` to build a clean, grounded, non-circular Living Knowledge Graph "
        "covering ALL significant workstream families (active, exploratory, script, archive, obsolete) "
        "without discarding dropped or exploratory ideas.\n\n"
        "Follow these strict rules:\n"
        "1. **Hard Scarcity & Card-First Focus on `core`:** Designate ONLY 3–7 foundational physical "
        "claims/theorems/no-go results as `priority=\"core\"` with sequential `spine_order` (`1..K`) "
        "answering the project's central physical question (`core_share <= 0.35`), focused on primary "
        "thesis results without over-bundling auxiliary/ruled-out appendix constructions. Keep every "
        "`core` title concise (`<= 68` chars, ~6–10 words) so cards never truncate, and link `core` "
        "nodes directly by core-to-core edges into one connected spine.\n"
        "2. **Priority Tiers (Orthogonal to Epistemic Status):**\n"
        "   - `core`: 3–7 headline pillars with `spine_order` (`1..K`) and concrete `priority_rationale`.\n"
        "   - `supporting`: formal proofs, lemmas, methods, numerical verifications, and audit/caveat studies.\n"
        "   - `exploratory`: side applications, downstream extensions, and unfinished directions.\n"
        "   - `archived`: obsolete drafts, abandoned approaches, and superseded/falsified framings "
        "(`status=\"superseded\"` or `\"refuted\"`, never `\"stale\"`), each linked by an explicit "
        "incoming `newer --supersedes--> archived` or `counterexample --refutes--> archived` edge "
        "(not merely `cites`) and concrete `priority_rationale`.\n"
        "3. **Institutional Memory (`knowledge/BACKTRACKS.md`):** Append any major ruled-out physical regimes, "
        "abandoned approaches, or falsified directions to `knowledge/BACKTRACKS.md`.\n"
        "4. **Uniform Epistemic Honesty Across Derivation Cones:** Apply ONE verification rubric across "
        "theorems, lemmas, and audits. Do NOT stamp constituent lemmas `verified` while marking the "
        "theorem built from them `proposed` for the same file's pending-review caveat (nor mark an "
        "exploratory ansatz `verified` while its parent numerical study is `proposed`). Use "
        "`kind=\"derivation\"` or `\"lemma\"` for closed-form mathematical results that are genuinely "
        "verified; reserve `proposed` for genuinely unverified, conditional, or by-inspection claims; "
        "reserve `stale` strictly for *active* claims needing re-verification (never `archived` claims); "
        "link audit/validation files explicitly (`role=\"audit_log\"`).\n"
        "5. **Grounding, Coverage & Clean DAG Cross-References:** Every claim MUST cite existing "
        "workspace-relative file paths in `artifacts` (zero hallucinated paths). Represent at least 90% "
        "of corpus families (target 100% of non-trivial families) with zero orphan nodes and zero "
        "dependency cycles (`depends_on`, `derived_from`, `assumes`). Forbid redundant antiparallel "
        "pairs (`A --depends_on/derived_from/assumes--> B` with `B --supports--> A`), never hardcode "
        "mutable `\"Core N\"` indices in edge notes (use concepts/titles instead), and point "
        "`synthesis --assumes/depends_on--> evaluation_criteria` (not criteria citing synthesis).\n"
        "6. **Punchlines, Scaling Rigor, Universal `$...$` KaTeX & Clean `regime` Pills:** Open every "
        "statement with a crisp 1–2 sentence physical punchline before technical details, and break long "
        "statements into short readable paragraphs (no walls of text). Audit every scaling law (e.g., "
        "inertia vs stiffness vs frequency $\\omega \\sim \\sqrt{K/M}$, bulk vs average scaling) and "
        "parallel energy/coupling terms from first principles for dimensional homogeneity and asymptotic "
        "exponents. Use proper `$...$` LaTeX consistently across ALL tiers (`core`, `supporting`, "
        "`exploratory`, and `archived` — never raw ASCII-TeX outside `$...$`), avoid literal Markdown "
        "backticks around filenames in statements, and keep `regime` keys/values concise human-readable "
        "text or valid `$...$` math (no `snake_case` slugs or bare `{}` outside `$...$`).\n"
        "7. **Mandatory Self-Audit:** Call `audit_knowledge_structure` at the end of Stage 3 and report the "
        "resulting structure concisely.\n"
        "8. **Black-Box Rule:** Never read `~/.acpira/plugins`, `workspace_bin.json`, or workbench source files."
    )


def _list_audit_files(inventory: CorpusInventory) -> list[str]:
    audit_files: list[str] = []
    seen: set[str] = set()
    for fam in inventory.families:
        for path in (*fam.canonical_files, *fam.supporting_files):
            if path not in seen and _AUDIT_PATH_RE.search(path):
                seen.add(path)
                audit_files.append(path)
    return audit_files[:40]


def _list_figure_files(inventory: CorpusInventory) -> list[str]:
    figure_files: list[str] = []
    seen: set[str] = set()
    for fam in inventory.families:
        for path in (*fam.canonical_files, *fam.supporting_files, *fam.superseded_files):
            if path not in seen and Path(path).suffix.lower() in {".png", ".svg"}:
                seen.add(path)
                figure_files.append(path)
    return sorted(figure_files)[:60]


def _summarize_current_claims(workspace_root: Path) -> list[dict[str, Any]]:
    eng = KnowledgeGraphEngine(workspace_root)
    eng.rebuild_index()
    nodes = eng.list_nodes()
    edges_by_src: dict[str, list[dict[str, str]]] = defaultdict(list)
    for edge in eng.list_edges():
        edges_by_src[edge.source].append({"target": edge.target, "kind": edge.kind.value})

    priority_rank = {
        ClaimPriority.CORE: 0,
        ClaimPriority.SUPPORTING: 1,
        ClaimPriority.EXPLORATORY: 2,
        ClaimPriority.ARCHIVED: 3,
    }
    nodes.sort(
        key=lambda n: (
            priority_rank.get(n.priority, 9),
            n.spine_order if n.spine_order is not None else 9999,
            n.id,
        )
    )
    summary: list[dict[str, Any]] = []
    for n in nodes:
        art_list: list[str] = []
        for a in n.artifacts:
            if a.file:
                art_list.append(f"{a.file} ({a.role})" if a.role else a.file)
            elif a.run_id:
                art_list.append(f"run:{a.run_id}")
        summary.append(
            {
                "id": n.id,
                "kind": n.kind.value,
                "priority": n.priority.value,
                "spine_order": n.spine_order,
                "status": n.status.value,
                "cluster": n.cluster,
                "title": n.title,
                "regime": dict(n.regime),
                "priority_rationale": n.priority_rationale,
                "artifacts": art_list,
                "edges": edges_by_src.get(n.id, []),
            }
        )
    return summary


def _build_cold_referee_prompt(
    claims_summary: Sequence[Mapping[str, Any]],
    audit: GraphStructureAudit,
    figure_files: Sequence[str],
    audit_files: Sequence[str],
) -> str:
    return (
        "You are an independent Cold Referee performing a fast structural, epistemic, and "
        "mathematical polish pass on a freshly synthesized Living Knowledge Graph.\n\n"
        "## Deterministic Structural Audit (`GraphStructureAudit`)\n"
        f"```json\n{json.dumps(audit.model_dump(mode='json'), indent=2, ensure_ascii=False)}\n```\n\n"
        "## Complete Claim Roster (Compact Dossier)\n"
        f"```json\n{json.dumps(list(claims_summary), indent=2, ensure_ascii=False)}\n```\n\n"
        "## Available Corpus Figure Files (`.png` / `.svg`)\n"
        f"{json.dumps(list(figure_files), indent=2, ensure_ascii=False)}\n\n"
        "## Corpus Audit / Validation Files\n"
        f"{json.dumps(list(audit_files), indent=2, ensure_ascii=False)}\n\n"
        "## Cold Referee Polish Mandate\n"
        "1. **Fix EVERY Deterministic Audit Issue:** Clear every non-empty diagnostic above:\n"
        "   - `reversed_supersedes_edges`: invert so `newer_active --supersedes--> older_retired` "
        "and remove any reverse `cites`/`depends_on` creating a 2-node cross-kind cycle.\n"
        "   - `unmarked_refuted_ids`: set `status: refuted` (and `priority: archived` with rationale) "
        "on every claim targeted by an incoming `refutes` edge.\n"
        "   - `question_as_prerequisite_edges`: never target a `question` node with `depends_on`, "
        "`derived_from`, or `assumes`; invert (`question --cites--> claim`) or wire to the real premise.\n"
        "   - `caveat_as_supports_edges`: `negative_result` and `question` nodes must use `refutes`, "
        "`assumes`, or `cites`, never `supports`.\n"
        "   - `priority_inversion_edges`: align each `supporting` node's priority with the tier it backs "
        "(demote to `exploratory`/`archived` if it only serves exploratory/archived nodes; promote "
        "`exploratory` nodes that directly `supports` a `core` claim to `supporting`).\n"
        "   - `antiparallel_edge_pairs`: remove redundant bidirectional `A --depends_on/derived_from/assumes--> B` "
        "plus `B --supports--> A` loops (keep one direction).\n"
        "   - `archived_stale_ids`: switch archived remediated items from `stale` to `superseded` or `refuted` "
        "(reserve `stale` strictly for *active* claims needing re-verification).\n"
        "   - `archived_without_lineage_ids`: wire explicit incoming `newer --supersedes--> archived` or "
        "`counterexample --refutes--> archived` edges (not merely `cites`).\n"
        "   - `long_core_title_ids`: tighten every `core` title to `<= 68` chars (~6–10 words) so Meso and "
        "Micro core cards never truncate.\n"
        "   - `cluster_hygiene_issues`: consolidate into 3-7 concise Title-Case conceptual themes "
        "(zero singletons, zero raw kebab-case folder slugs, shared foundations in the earliest cluster).\n"
        "   - `stub_or_boilerplate_ids`: fold tiny empty stubs (< 180 B) or pure style files into a "
        "parent claim's `artifacts`, remove any incoming edge references to the stub ID, and delete "
        "`knowledge/claims/<stub_id>.md`.\n"
        "   - `core_subgraph_disconnected_ids` & `disconnected_core_ids`: ensure direct core-to-core "
        "causal/logical edges form one connected `core`-only spine (`3-7` core claims, `core_share <= 0.35`, "
        "sequential `spine_order: 1..K`, concise `priority_rationale`, focused on primary thesis results "
        "without over-bundling auxiliary/ruled-out appendix constructions).\n"
        "   - `has_dependency_cycle`, `misprioritized_archived_ids`, `missing_rationale_ids`, "
        "`ungrounded_claim_ids`, `orphan_claim_ids`, `uncovered_families`.\n"
        "2. **First-Principles Rigor, Front-Loaded Prose & Universal Formatting:** Inspect backing source files "
        "for every `core`, `derivation`, and `lemma` claim. Verify each opens with a crisp 1–2 sentence physical "
        "punchline before technical details (broken into short readable paragraphs, never walls of text), states "
        "its explicit governing equation or bound, defines every symbol inline, states exact signs/units/hypotheses "
        "(replace opaque internal label shorthand with the explicit mathematical condition), verifies dimensional "
        "homogeneity and asymptotic scaling exponents from first principles (e.g., mode inertia vs stiffness vs "
        "frequency $\\omega \\sim \\sqrt{K/M}$, bulk vs average scaling, parallel energy/coupling terms), and "
        "reconciles cross-file convention conflicts. Enforce proper `$...$` LaTeX consistently across ALL tiers "
        "including `archived` (zero raw ASCII-TeX outside `$...$`), remove literal Markdown backticks around "
        "filenames in statements, keep `regime` keys/values concise human-readable text or valid `$...$` math "
        "(no `snake_case` slugs or bare `{}` outside `$...$`), replace mutable `\"Core N\"` indices in edge notes "
        "with concept/title wording, and point `synthesis --assumes/depends_on--> evaluation_criteria` (not "
        "criteria citing synthesis).\n"
        "3. **Refutations, Real Figures, Regimes & Uniform Epistemic Calibration:**\n"
        "   - Represent disproved draft hypotheses as atomic `negative_result --refutes--> archived(status='refuted')` "
        "pairs and keep `knowledge/BACKTRACKS.md` aligned.\n"
        "   - Replace zero-data diagram-inventory nodes with inline `ArtifactRef(file=..., role='figure')` "
        "attachments from the `.png`/`.svg` list above directly on the claims they illustrate.\n"
        "   - Populate concise human-readable or `$...$` `regime` dicts on `core` and key `supporting` claims.\n"
        "   - Apply ONE uniform epistemic rubric across derivation cones: never leave constituent lemmas `verified` "
        "while marking the theorem built from them `proposed` for the same pending-review caveat (nor mark an "
        "exploratory ansatz `verified` while its parent numerical study is `proposed`). Use `verified` for genuinely "
        "verified grounded definitions, conventions, closed-form analytical derivations (`derivation`/`lemma`), and "
        "explicit counterexamples (`assumption`, `lemma`, `derivation`, `negative_result`, `regime`); reserve "
        "`proposed` for genuinely unverified, conditional, by-inspection, or unaudited numerical claims; reserve "
        "`stale` strictly for *active* claims needing re-verification (never `archived` claims, which take "
        "`superseded` or `refuted`).\n"
        "4. **Editing Mechanics:** Use `record_claims_batch` to add new claims (validates disk paths and "
        "checks edge semantics). For editing existing draft claims under `knowledge/claims/<id>.md` "
        "(removing bad edges in YAML `edges:`, updating fields/statements/artifacts, or deleting empty "
        "stub files after folding artifacts), edit those Markdown files directly while keeping valid YAML "
        "frontmatter and clean `$...$` LaTeX (use `propose_knowledge_refactor` only for `user_locked` claims).\n"
        "5. **Surgical Budget & Re-Verify:** You ALREADY have the full claim roster and structural audit "
        "above. Do NOT crawl the whole workspace — inspect at most 4–6 specific cited files to verify "
        "equations, counterexamples, or convention conflicts, apply your fixes promptly in 1–2 targeted "
        "edits/batches, call `audit_knowledge_structure` once to confirm zero blocking issues, and ensure "
        "`knowledge/lenses/main-paper.yaml` matches the final `core` spine.\n"
        "6. **Black-Box Rule:** Never read `~/.acpira/plugins`, `workspace_bin.json`, or workbench source files."
    )


def _build_stage4_pruner_prompt(
    claims_summary: Sequence[Mapping[str, Any]],
    audit: GraphStructureAudit,
    audit_files: Sequence[str],
) -> str:
    return (
        "You are the Cold Devil's Advocate Pruner on an Editorial Board auditing the Stage-3 "
        "Living Knowledge Graph.\n\n"
        "## Current Claims Summary\n"
        f"```json\n{json.dumps(list(claims_summary), indent=2, ensure_ascii=False)}\n```\n\n"
        "## Structural Audit (`analyze_knowledge_graph`)\n"
        f"```json\n{json.dumps(audit.model_dump(mode='json'), indent=2, ensure_ascii=False)}\n```\n\n"
        "## Workspace Audit / Validation Files to Cross-Check\n"
        f"{json.dumps(list(audit_files), indent=2, ensure_ascii=False)}\n\n"
        "## Adversarial Quality-Control Mandate\n"
        "1. **Challenge Every `core` Claim:** Scrutinize each `core` node. Is it truly an indispensable "
        "pillar of the central thesis, or a bulky side application, tangential exploration, technical lemma, "
        "auxiliary appendix construction, or unverified draft? Demote inflated or tangential nodes to "
        "`supporting`, `exploratory`, or `archived` via `record_claims_batch` (clearing `spine_order: null` "
        "when demoting out of `core`), tighten `core` titles (`<= 68` chars, ~6–10 words), and tighten "
        "`spine_order` (`1..K`, strictly 3–7 `core` claims, `core_share <= 0.35`) and `priority_rationale`.\n"
        "2. **Uniform Epistemic Honesty & First-Principles Audit:** Inspect key validation/audit files listed "
        "above. Apply ONE verification rubric across derivation cones (never leave constituent lemmas `verified` "
        "while their parent theorem is `proposed` for the same review caveat, nor an exploratory ansatz "
        "`verified` while its parent study is `proposed`). Reserve `stale` strictly for *active* claims needing "
        "re-verification (archived items take `superseded` or `refuted`), link audit files (`role=\"audit_log\"`), "
        "and sanity-check dimensional homogeneity and scaling exponents (e.g., $\\omega \\sim \\sqrt{K/M}$, "
        "bulk vs average scaling, parallel energy/coupling terms).\n"
        "3. **Resolve EVERY Structural Audit & Formatting Issue:** Fix all of the following if non-empty/failing:\n"
        "   - `priority_inflation` / `missing_core_spine`\n"
        "   - `disconnected_core_ids` / `core_subgraph_disconnected_ids` (ensure direct core-to-core edges form one connected spine)\n"
        "   - `reversed_supersedes_edges`, `unmarked_refuted_ids`, `question_as_prerequisite_edges`, "
        "`caveat_as_supports_edges`, `priority_inversion_edges`, `antiparallel_edge_pairs`, "
        "`cluster_hygiene_issues`, `stub_or_boilerplate_ids`, `long_core_title_ids`, "
        "`archived_stale_ids`, `archived_without_lineage_ids`\n"
        "   - `has_dependency_cycle` (if a cycle edge must be removed, edit the outgoing edge in "
        "`knowledge/claims/<source_id>.md` cleanly and re-audit)\n"
        "   - `misprioritized_archived_ids` (never leave `superseded`/`refuted`/`quarantined` at `core`)\n"
        "   - `missing_rationale_ids` (add concise `priority_rationale` to every `core` and `archived` claim)\n"
        "   - `ungrounded_claim_ids` (attach valid existing workspace-relative file paths)\n"
        "   - `orphan_claim_ids` (wire missing physical edges)\n"
        "   - `uncovered_families` (ensure `family_coverage_rate >= 0.90`)\n"
        "   - Clean formatting & cross-references: front-loaded 1–2 sentence punchlines with short readable "
        "paragraphs, universal `$...$` LaTeX across all tiers including `archived` (no raw ASCII-TeX outside "
        "`$...$`, no backtick filenames in prose), clean human-readable/`$...$` `regime` pills (no `snake_case` "
        "slugs or bare `{}`), no mutable `\"Core N\"` indices in edge notes, and `synthesis --assumes/depends_on--> criteria`.\n"
        "4. **Narrative Lens:** Ensure a clean narrative lens `knowledge/lenses/main-paper.yaml` reflects "
        "the final `core` spine, `supporting` appendix, and deferred `exploratory`/`archived` clusters "
        "(you may write `knowledge/lenses/main-paper.yaml` with `id`, `title`, `spine`, `appendix`, "
        "`deferred_clusters`, or leave it for the post-stage lens writer).\n"
        "5. **Re-Verify:** Call `audit_knowledge_structure` after all edits to confirm zero blocking issues.\n"
        "6. **Black-Box Rule:** Never read `~/.acpira/plugins`, `workspace_bin.json`, or workbench source files."
    )


def ensure_main_paper_lens(workspace_root: Path, *, overwrite: bool = False) -> Path:
    """Persist a clean `knowledge/lenses/main-paper.yaml` from the final graph if missing or stale."""
    root = workspace_root.expanduser().resolve()
    target = root / "knowledge" / "lenses" / "main-paper.yaml"

    eng = KnowledgeGraphEngine(root)
    eng.rebuild_index()
    nodes = eng.list_nodes()

    core_nodes = [n for n in nodes if n.priority == ClaimPriority.CORE]
    core_nodes.sort(key=lambda n: (n.spine_order if n.spine_order is not None else 9999, n.id))
    spine_ids = [n.id for n in core_nodes]

    if not overwrite and target.is_file() and target.stat().st_size > 20:
        try:
            existing_raw = yaml.safe_load(target.read_text(encoding="utf-8"))
            if isinstance(existing_raw, Mapping) and list(existing_raw.get("spine") or []) == spine_ids:
                return target
        except (OSError, yaml.YAMLError):
            pass

    supporting_ids = sorted(n.id for n in nodes if n.priority == ClaimPriority.SUPPORTING)

    deferred_map: dict[str, str] = {}
    for n in nodes:
        if n.priority in {ClaimPriority.EXPLORATORY, ClaimPriority.ARCHIVED} and n.cluster:
            deferred_map.setdefault(
                n.cluster,
                f"Deferred {n.priority.value} workstream preserved outside the main core spine.",
            )

    lens = LensSpec(
        id="main-paper",
        title="Main Research Narrative Spine",
        spine=spine_ids,
        appendix=supporting_ids,
        deferred_clusters=[
            {"cluster": cluster, "reason": reason}
            for cluster, reason in sorted(deferred_map.items())
        ],
    )
    return save_lens(root, lens)


def run_cold_referee_polish(
    workspace_root: Path | str,
    *,
    backend: AgentBackend = "claude",
    model: str = "sonnet",
    transcript_dir: Path | str | None = None,
    timeout_s: int = 300,
    runner: ClaudeRunner | None = None,
    system_context: str | None = None,
    mcp_config_path: Path | str | None = None,
) -> RefereePolishResult:
    """Run a single fresh Cold Referee polish pass to fix audit issues and tighten rigor."""
    root = Path(workspace_root).expanduser().resolve()
    invoke = runner or _default_claude_runner
    t0 = time.perf_counter()

    inventory = scan_research_corpus(root, max_families=500)
    initial_audit = analyze_knowledge_graph(
        root, include_corpus_coverage=True, corpus=inventory
    )
    if initial_audit.total_claims == 0:
        lens_path = ensure_main_paper_lens(root)
        return RefereePolishResult(
            workspace_root=str(root),
            wall_seconds=round(time.perf_counter() - t0, 3),
            exit_code=1,
            tool_calls=[],
            tool_calls_count=0,
            error_count=1,
            plugin_source_dive_count=0,
            initial_issue_count=len(initial_audit.issues),
            final_issue_count=len(initial_audit.issues),
            lens_path=str(lens_path),
            transcript_path=None,
        )
    claims_summary = _summarize_current_claims(root)
    figure_files = _list_figure_files(inventory)
    audit_files = _list_audit_files(inventory)
    prompt = _build_cold_referee_prompt(
        claims_summary, initial_audit, figure_files, audit_files
    )

    sys_ctx = load_workbench_system_context() if system_context is None else system_context
    env = dict(os.environ)
    env["LEMMATA_PROJECT_ROOT"] = str(root)

    with tempfile.TemporaryDirectory(prefix="lemmata-kg-referee-mcp-") as tmp_mcp_dir:
        if mcp_config_path is not None:
            resolved_mcp_cfg = Path(mcp_config_path).expanduser().resolve()
        else:
            resolved_mcp_cfg = build_workbench_mcp_config(
                root, Path(tmp_mcp_dir) / "mcp_config.json"
            )

        argv = build_agent_command(
            backend,
            prompt,
            workspace_root=root,
            model=model,
            system_context=sys_ctx,
            mcp_config_path=resolved_mcp_cfg,
            with_mcp=True,
        )

        res = invoke(argv, root, env, timeout_s)

    reply, tool_calls = parse_claude_stream_json(res.stdout)
    dives = count_plugin_source_dives(tool_calls)
    mcp_errors = count_mcp_tool_errors(tool_calls)
    invalid_claim_count, _ = count_invalid_claim_files(root)
    error_count = (1 if res.exit_code != 0 else 0) + mcp_errors + invalid_claim_count

    lens_path = ensure_main_paper_lens(root)
    final_audit = analyze_knowledge_graph(
        root, include_corpus_coverage=True, corpus=inventory
    )

    tx_path: str | None = None
    if transcript_dir is not None:
        tx_dir = Path(transcript_dir).expanduser().resolve()
        tx_dir.mkdir(parents=True, exist_ok=True)
        jsonl_path = tx_dir / "cold_referee_polish.jsonl"
        jsonl_path.write_text(res.stdout, encoding="utf-8")
        if res.stderr:
            (tx_dir / "cold_referee_polish.stderr.log").write_text(
                res.stderr, encoding="utf-8"
            )
        (tx_dir / "cold_referee_polish.reply.md").write_text(
            reply + "\n", encoding="utf-8"
        )
        (tx_dir / "cold_referee_polish.tool_calls.json").write_text(
            json.dumps(tool_calls, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tx_path = str(jsonl_path)

    return RefereePolishResult(
        workspace_root=str(root),
        wall_seconds=round(time.perf_counter() - t0, 3),
        exit_code=res.exit_code,
        tool_calls=tool_calls,
        tool_calls_count=len(tool_calls),
        error_count=error_count,
        plugin_source_dive_count=dives,
        initial_issue_count=len(initial_audit.issues),
        final_issue_count=len(final_audit.issues),
        lens_path=str(lens_path),
        transcript_path=tx_path,
    )


def count_invalid_claim_files(workspace_root: Path) -> tuple[int, list[str]]:
    """Validate every `knowledge/claims/*.md` file against `parse_claim_markdown`."""
    claims_dir = workspace_root.expanduser().resolve() / "knowledge" / "claims"
    if not claims_dir.is_dir():
        return 0, []
    invalid: list[str] = []
    for path in sorted(claims_dir.glob("*.md")):
        try:
            parse_claim_markdown(path.read_text(encoding="utf-8"))
        except Exception as exc:
            invalid.append(f"{path.name}: {exc}")
    return len(invalid), invalid


# ---------------------------------------------------------------------------
# Main Reusable 4-Stage Pipeline Entrypoint
# ---------------------------------------------------------------------------


def run_editorial_board_synthesis(
    workspace_root: Path | str,
    *,
    map_model: str = "haiku",
    editor_model: str = "sonnet",
    pruner_model: str = "sonnet",
    max_workers: int = 4,
    max_families_per_batch: int = 4,
    transcript_dir: Path | str | None = None,
    timeout_s: int = 480,
    runner: ClaudeRunner | None = None,
    system_context: str | None = None,
    mcp_config_path: Path | str | None = None,
    allow_unsafe_bypass: bool = False,
) -> SynthesisResult:
    """Run the 4-stage Hierarchical Editorial Board synthesis pipeline on `workspace_root`."""
    root = Path(workspace_root).expanduser().resolve()
    invoke = runner or _default_claude_runner
    t_total_start = time.perf_counter()

    tx_dir: Path | None = None
    if transcript_dir is not None:
        tx_dir = Path(transcript_dir).expanduser().resolve()
        tx_dir.mkdir(parents=True, exist_ok=True)

    stage_wall_seconds: dict[str, float] = {}
    stage_details: list[dict[str, Any]] = []
    all_tool_calls: list[dict[str, Any]] = []
    transcript_paths: dict[str, str] = {}
    total_errors = 0
    total_dives = 0

    def _save_transcript(label: str, res: ClaudeInvocationResult, reply: str, tcs: list[dict[str, Any]]) -> str | None:
        if tx_dir is None:
            return None
        jsonl_path = tx_dir / f"{label}.jsonl"
        jsonl_path.write_text(res.stdout, encoding="utf-8")
        if res.stderr:
            (tx_dir / f"{label}.stderr.log").write_text(res.stderr, encoding="utf-8")
        (tx_dir / f"{label}.reply.md").write_text(reply + "\n", encoding="utf-8")
        (tx_dir / f"{label}.tool_calls.json").write_text(
            json.dumps(tcs, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        transcript_paths[label] = str(jsonl_path)
        return str(jsonl_path)

    # ------------------------------------------------------------------
    # Stage 1: Deterministic Cartography
    # ------------------------------------------------------------------
    t1 = time.perf_counter()
    inventory = scan_research_corpus(root, max_families=500)
    mappable_families = [
        fam
        for fam in inventory.families
        if not (fam.lineage_hint == "figure_bundle" and fam.total_files <= 3)
    ]
    batches = batch_corpus_families(
        mappable_families,
        max_families_per_batch=max_families_per_batch,
    )
    stage1_wall = round(time.perf_counter() - t1, 3)
    stage_wall_seconds["stage1_cartography"] = stage1_wall
    stage_details.append(
        asdict(
            StageSummary(
                stage="stage1_cartography",
                wall_seconds=stage1_wall,
                exit_code=0,
            )
        )
    )

    # ------------------------------------------------------------------
    # Stage 2: Parallel Read-Only Workstream Dossier Map
    # ------------------------------------------------------------------
    t2 = time.perf_counter()
    base_env = dict(os.environ)
    base_env["LEMMATA_PROJECT_ROOT"] = str(root)

    def _run_map_batch(batch_idx: int, batch_fams: list[CorpusFamily]) -> tuple[
        int,
        list[WorkstreamDossier],
        list[str],
        ClaudeInvocationResult,
        str,
        list[dict[str, Any]],
    ]:
        prompt = _build_stage2_map_prompt(batch_fams, batch_idx)
        argv = [
            "claude",
            "-p",
            prompt,
            "--model",
            map_model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
            "--strict-mcp-config",
            "--tools",
            "Read,Glob,Grep",
        ]
        if allow_unsafe_bypass:
            argv.extend(["--permission-mode", "bypassPermissions"])
        else:
            argv.extend(["--allowedTools", "Read,Glob,Grep"])
        res = invoke(argv, root, dict(base_env), timeout_s)
        reply, tcs = parse_claude_stream_json(res.stdout)
        dossiers_out, parse_errs = extract_dossiers_from_text(reply, batch_fams)
        return batch_idx, dossiers_out, parse_errs, res, reply, tcs

    dossiers_by_batch: dict[int, list[WorkstreamDossier]] = {}
    if batches:
        worker_count = max(1, min(int(max_workers), len(batches)))
        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            futures = [
                pool.submit(_run_map_batch, idx, batch_fams)
                for idx, batch_fams in enumerate(batches)
            ]
            for fut in as_completed(futures):
                batch_idx, batch_dossiers, parse_errs, res, reply, tcs = fut.result()
                dossiers_by_batch[batch_idx] = batch_dossiers
                all_tool_calls.extend(tcs)
                dives = count_plugin_source_dives(tcs)
                total_dives += dives
                batch_err_count = (1 if res.exit_code != 0 else 0) + len(parse_errs)
                total_errors += batch_err_count
                tx_path = _save_transcript(f"stage2_map_batch_{batch_idx:02d}", res, reply, tcs)
                stage_details.append(
                    asdict(
                        StageSummary(
                            stage=f"stage2_map_batch_{batch_idx:02d}",
                            wall_seconds=round(res.wall_seconds, 3),
                            exit_code=res.exit_code,
                            tool_calls_count=len(tcs),
                            error_count=batch_err_count,
                            plugin_source_dive_count=dives,
                            transcript_path=tx_path,
                        )
                    )
                )

    all_dossiers: list[WorkstreamDossier] = []
    for idx in range(len(batches)):
        all_dossiers.extend(dossiers_by_batch.get(idx, []))

    stage2_wall = round(time.perf_counter() - t2, 3)
    stage_wall_seconds["stage2_map"] = stage2_wall

    # Save compiled dossiers alongside transcripts if transcript_dir is provided
    if tx_dir is not None:
        (tx_dir / "stage2_dossiers.json").write_text(
            json.dumps([d.model_dump(mode="json") for d in all_dossiers], indent=2, ensure_ascii=False)
            + "\n",
            encoding="utf-8",
        )

    # Prepare MCP config & upgraded system context for Stages 3 & 4
    sys_ctx = load_workbench_system_context() if system_context is None else system_context

    with tempfile.TemporaryDirectory(prefix="lemmata-kg-synth-mcp-") as tmp_mcp_dir:
        if mcp_config_path is not None:
            resolved_mcp_cfg = Path(mcp_config_path).expanduser().resolve()
        else:
            resolved_mcp_cfg = build_workbench_mcp_config(
                root,
                Path(tmp_mcp_dir) / "mcp_config.json",
            )

        # ------------------------------------------------------------------
        # Stage 3: Chief-Editor Spine Synthesis
        # ------------------------------------------------------------------
        t3 = time.perf_counter()
        editor_prompt = _build_stage3_editor_prompt(inventory, all_dossiers)
        editor_argv = [
            "claude",
            "-p",
            editor_prompt,
            "--model",
            editor_model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
            "--mcp-config",
            str(resolved_mcp_cfg),
            "--strict-mcp-config",
        ]
        if allow_unsafe_bypass:
            editor_argv.extend(["--permission-mode", "bypassPermissions"])
        else:
            editor_argv.extend(["--allowedTools", "Read,Glob,Grep,mcp__lemmata__*"])
        if sys_ctx:
            editor_argv.extend(["--append-system-prompt", sys_ctx])

        editor_res = invoke(editor_argv, root, dict(base_env), timeout_s)
        editor_reply, editor_tcs = parse_claude_stream_json(editor_res.stdout)
        all_tool_calls.extend(editor_tcs)
        editor_dives = count_plugin_source_dives(editor_tcs)
        total_dives += editor_dives
        editor_errs = (1 if editor_res.exit_code != 0 else 0) + count_mcp_tool_errors(editor_tcs)
        total_errors += editor_errs
        editor_tx = _save_transcript("stage3_chief_editor", editor_res, editor_reply, editor_tcs)
        stage3_wall = round(time.perf_counter() - t3, 3)
        stage_wall_seconds["stage3_chief_editor"] = stage3_wall
        stage_details.append(
            asdict(
                StageSummary(
                    stage="stage3_chief_editor",
                    wall_seconds=stage3_wall,
                    exit_code=editor_res.exit_code,
                    tool_calls_count=len(editor_tcs),
                    error_count=editor_errs,
                    plugin_source_dive_count=editor_dives,
                    transcript_path=editor_tx,
                )
            )
        )

        # ------------------------------------------------------------------
        # Stage 4: Cold Devil's Advocate Pruner
        # ------------------------------------------------------------------
        t4 = time.perf_counter()
        claims_summary = _summarize_current_claims(root)
        stage3_audit = analyze_knowledge_graph(
            root, include_corpus_coverage=True, corpus=inventory
        )
        audit_files = _list_audit_files(inventory)

        pruner_prompt = _build_stage4_pruner_prompt(claims_summary, stage3_audit, audit_files)
        pruner_argv = [
            "claude",
            "-p",
            pruner_prompt,
            "--model",
            pruner_model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
            "--mcp-config",
            str(resolved_mcp_cfg),
            "--strict-mcp-config",
        ]
        if allow_unsafe_bypass:
            pruner_argv.extend(["--permission-mode", "bypassPermissions"])
        else:
            pruner_argv.extend(["--allowedTools", "Read,Glob,Grep,mcp__lemmata__*"])
        if sys_ctx:
            pruner_argv.extend(["--append-system-prompt", sys_ctx])

        pruner_res = invoke(pruner_argv, root, dict(base_env), timeout_s)
        pruner_reply, pruner_tcs = parse_claude_stream_json(pruner_res.stdout)
        all_tool_calls.extend(pruner_tcs)
        pruner_dives = count_plugin_source_dives(pruner_tcs)
        total_dives += pruner_dives
        pruner_errs = (1 if pruner_res.exit_code != 0 else 0) + count_mcp_tool_errors(pruner_tcs)
        total_errors += pruner_errs
        pruner_tx = _save_transcript("stage4_pruner", pruner_res, pruner_reply, pruner_tcs)
        stage4_wall = round(time.perf_counter() - t4, 3)
        stage_wall_seconds["stage4_pruner"] = stage4_wall
        stage_details.append(
            asdict(
                StageSummary(
                    stage="stage4_pruner",
                    wall_seconds=stage4_wall,
                    exit_code=pruner_res.exit_code,
                    tool_calls_count=len(pruner_tcs),
                    error_count=pruner_errs,
                    plugin_source_dive_count=pruner_dives,
                    transcript_path=pruner_tx,
                )
            )
        )

    # Ensure a clean `knowledge/lenses/main-paper.yaml` exists and check invalid claim files
    lens_path = ensure_main_paper_lens(root)
    invalid_claim_count, _ = count_invalid_claim_files(root)
    total_errors += invalid_claim_count

    total_wall = round(time.perf_counter() - t_total_start, 3)
    fallback_count = sum(1 for d in all_dossiers if d.from_fallback)

    return SynthesisResult(
        workspace_root=str(root),
        stage_wall_seconds=stage_wall_seconds,
        total_wall_seconds=total_wall,
        tool_calls=all_tool_calls,
        tool_calls_count=len(all_tool_calls),
        error_count=total_errors,
        plugin_source_dive_count=total_dives,
        dossier_count=len(all_dossiers),
        fallback_dossier_count=fallback_count,
        batch_count=len(batches),
        lens_path=str(lens_path),
        transcript_paths=transcript_paths,
        dossiers=[d.model_dump(mode="json") for d in all_dossiers],
        stage_details=stage_details,
    )
