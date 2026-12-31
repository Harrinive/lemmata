from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from lemmata_core import VISUAL_LAYOUT_FIELDS, ClaimNode, EpistemicStatus
from lemmata_core.config import LOCAL_STATE_DIR

from .markdown_store import MarkdownClaimStore, _atomic_write_text


def _matches_published_sha(node: ClaimNode, published_sha: object) -> bool:
    if not isinstance(published_sha, str) or not published_sha:
        return False
    if published_sha == node.semantic_sha256():
        return True
    legacy_statuses = {
        EpistemicStatus.DRAFT: ("working", "proposed"),
        EpistemicStatus.ACCEPTED: ("verified",),
    }.get(node.status, ())
    if not legacy_statuses:
        return False
    semantic = node.model_dump(
        mode="json",
        exclude={
            *VISUAL_LAYOUT_FIELDS,
            "summary",
            "spine_order",
            "tags",
            "curated_by",
            "user_locked",
            "created_at",
            "updated_at",
        },
    )
    for legacy in legacy_statuses:
        semantic["status"] = legacy
        payload = json.dumps(semantic, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if published_sha == hashlib.sha256(payload).hexdigest():
            return True
    return False


def save_review_findings(
    root: Path, claims: Mapping[str, str], findings: Mapping[str, tuple[str, str]]
) -> None:
    directory = root / LOCAL_STATE_DIR
    if directory.is_symlink():
        raise ValueError("Refusing a linked review directory")
    records = {
        target: {
            "revision": hashlib.sha256(claims[target].encode()).hexdigest(),
            "outcome": outcome,
            "evidence": evidence[:1200],
        }
        for target, (outcome, evidence) in findings.items()
        if target in claims
    }
    _atomic_write_text(directory / "review-findings.json", json.dumps(records, ensure_ascii=False))


def review_findings(root: Path, nodes: Iterable[ClaimNode]) -> dict[str, dict[str, str]]:
    """Only expose findings on the reviewed claim revision."""
    report = root / LOCAL_STATE_DIR / "review-findings.json"
    result: dict[str, dict[str, str]] = {}
    if report.parent.is_symlink():
        return result
    store = MarkdownClaimStore(root)
    by_id = {node.id: node for node in nodes}
    events = store.events_path
    if events.is_file() and not events.is_symlink():
        try:
            with events.open("rb") as stream:
                for line in stream:
                    if b'"independent_review"' not in line:
                        continue
                    event = json.loads(line)
                    if (
                        not isinstance(event, dict)
                        or event.get("action") != "independent_review"
                        or event.get("actor") != "lemmata-verifier"
                    ):
                        continue
                    data = event.get("payload")
                    if not isinstance(data, dict):
                        continue
                    node = by_id.get(str(data.get("claim_id")))
                    if not node or not _matches_published_sha(node, data.get("published_sha256")):
                        continue
                    verdict = data.get("verdict")
                    if verdict in ("draft", "working", "proposed", "refuted"):
                        result[node.id] = {
                            "outcome": "error" if verdict == "refuted" else "unresolved",
                            "evidence": str(data.get("rationale") or "Recheck the evidence.")[:1200],
                        }
                    elif verdict in ("accepted", "verified"):
                        result.pop(node.id, None)
        except (OSError, ValueError, RecursionError):
            pass
    if not report.is_file() or report.is_symlink():
        return result
    try:
        if report.stat().st_size > 1024 * 1024:
            return result
        records = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return result
    if not isinstance(records, dict):
        return result
    for node in by_id.values():
        record = records.get(node.id)
        if not isinstance(record, dict) or record.get("outcome") not in ("error", "unresolved"):
            continue
        try:
            path = store.claim_path(node.id)
            if path.resolve() != path.absolute() or not path.is_file():
                continue
            revision = hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
        except (OSError, ValueError, RuntimeError):
            continue
        evidence = record.get("evidence")
        if record.get("revision") == revision and isinstance(evidence, str):
            result[node.id] = {"outcome": record["outcome"], "evidence": evidence[:1200]}
    return result
