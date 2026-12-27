#!/usr/bin/env python3
"""Universal Stage-0 `beforePrompt` hook: surface ruled-out regimes from `knowledge/BACKTRACKS.md`.

Compatible with `hotic/acpira` `.agents/hooks.json`, Claude Code `beforePrompt` JSON context
injection, and standalone CLI invocation (`--prompt`, `--workspace`).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

_ENTRY_BLOCK_RE = re.compile(r"```yaml\s+backtrack\n(.*?)```", re.DOTALL)
_KV_RE = re.compile(
    r"\b([A-Za-z_][A-Za-z0-9_.-]*)\s*(?:==|=|:|~)\s*(['\"]?)([A-Za-z0-9_.+-]+)\2"
)
_SWEEP_INTENT_RE = re.compile(
    r"\b(?:sweep|scan|grid|regime|parameter|params?|truncation|cutoff|convergence|rwa|"
    r"floquet|drive|flux|omega|detuning|coupling|optimize|explore)\b",
    re.IGNORECASE,
)


def _coerce_scalar(raw: str) -> Any:
    try:
        if "." in raw or "e" in raw.lower():
            return float(raw)
        return int(raw)
    except ValueError:
        return raw


def _parse_backtrack_blocks(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    blocks: list[dict[str, Any]] = []
    for match in _ENTRY_BLOCK_RE.finditer(text):
        body = match.group(1)
        try:
            import yaml  # type: ignore[import-untyped]

            parsed = yaml.safe_load(body)
            if isinstance(parsed, dict):
                blocks.append(parsed)
                continue
        except ImportError:
            pass
        # Pure-stdlib minimal fallback parser for simple YAML backtrack blocks.
        entry: dict[str, Any] = {}
        regime: dict[str, Any] = {}
        in_regime = False
        active_subkey: str | None = None
        for raw_line in body.splitlines():
            if not raw_line.strip() or raw_line.lstrip().startswith("#"):
                continue
            indent = len(raw_line) - len(raw_line.lstrip())
            stripped = raw_line.strip()
            if indent == 0:
                in_regime = stripped == "regime:"
                active_subkey = None
                if not in_regime and ":" in stripped:
                    k, v = stripped.split(":", 1)
                    entry[k.strip()] = v.strip().strip("'\"")
            elif in_regime and ":" in stripped:
                k, v = stripped.split(":", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if indent <= 2:
                    if v:
                        regime[k] = _coerce_scalar(v)
                        active_subkey = None
                    else:
                        regime[k] = {}
                        active_subkey = k
                elif active_subkey and isinstance(regime.get(active_subkey), dict):
                    regime[active_subkey][k] = _coerce_scalar(v)
        if regime:
            entry["regime"] = regime
        if entry:
            blocks.append(entry)
    return blocks


def _value_matches(target: Any, rule: Any) -> bool:
    if isinstance(rule, dict) and ("min" in rule or "max" in rule):
        try:
            val = float(target)
        except (TypeError, ValueError):
            return False
        if "min" in rule and val < float(rule["min"]):
            return False
        return not ("max" in rule and val > float(rule["max"]))
    if isinstance(rule, list):
        return target in rule or str(target) in [str(x) for x in rule]
    if isinstance(target, (int, float)) and isinstance(rule, (int, float)):
        return abs(float(target) - float(rule)) <= 1e-12 * max(1.0, abs(float(rule)))
    return str(target).lower() == str(rule).lower()


def extract_prompt_params(prompt: str) -> dict[str, Any]:
    """Extract explicit `key=value` / `key: value` parameter hints from a user prompt."""
    params: dict[str, Any] = {}
    for m in _KV_RE.finditer(prompt):
        key = m.group(1)
        val = _coerce_scalar(m.group(3))
        params[key] = val
    return params


def match_backtracks_for_prompt(
    entries: list[dict[str, Any]],
    prompt: str,
) -> list[dict[str, Any]]:
    """Return backtrack entries relevant to `prompt` (exact regime match or sweep/keyword hit)."""
    if not entries or not prompt.strip():
        return []

    prompt_lower = prompt.lower()
    extracted = extract_prompt_params(prompt)
    has_sweep_intent = bool(_SWEEP_INTENT_RE.search(prompt))

    matched: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for entry in entries:
        entry_id = str(entry.get("id", ""))
        regime = entry.get("regime") or {}
        if not isinstance(regime, dict):
            regime = {}

        # 1. Exact regime rule match against extracted key=value pairs.
        exact_hit = False
        if regime and extracted:
            hits = 0
            for k, rule in regime.items():
                if k in extracted and _value_matches(extracted[k], rule):
                    hits += 1
            if hits == len(regime):
                exact_hit = True

        # 2. Keyword/topic overlap when prompt discusses sweeps/regimes or references regime keys/values.
        topic_hit = False
        if not exact_hit and has_sweep_intent:
            tokens: set[str] = set()
            for k, v in regime.items():
                tokens.add(str(k).lower())
                if isinstance(v, str) and len(v) >= 3:
                    tokens.add(v.lower())
                elif isinstance(v, list):
                    for elem in v:
                        if isinstance(elem, str) and len(elem) >= 3:
                            tokens.add(elem.lower())
            title = str(entry.get("title", "")).lower()
            for word in re.findall(r"[a-z0-9_]{3,}", title):
                if word not in {"the", "and", "for", "with", "breaks", "fails", "when", "using"}:
                    tokens.add(word)
            if any(tok in prompt_lower for tok in tokens):
                topic_hit = True

        if (exact_hit or topic_hit) and entry_id not in seen_ids:
            seen_ids.add(entry_id)
            matched.append(entry)

    return matched


def _parse_claim_frontmatter(path: Path) -> dict[str, Any] | None:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if not raw.startswith("---"):
        return None
    end = raw.find("\n---", 3)
    if end == -1:
        return None
    header = raw[3:end]
    if "status:" not in header:
        return None
    meta: dict[str, Any] = {}
    for line in header.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        k, v = s.split(":", 1)
        key = k.strip()
        if key in {"id", "title", "status", "kind", "priority"}:
            meta[key] = v.strip().strip("'\"")
    status = str(meta.get("status", "")).lower()
    if status not in {"stale", "refuted"} or not meta.get("id"):
        return None
    body = raw[end + 4 :].strip()
    meta["excerpt"] = body[:240].replace("\n", " ")
    return meta


def _scan_warn_claims(claims_dir: Path) -> list[dict[str, Any]]:
    if not claims_dir.is_dir():
        return []
    claims: list[dict[str, Any]] = []
    for path in sorted(claims_dir.glob("*.md")):
        meta = _parse_claim_frontmatter(path)
        if meta is not None:
            claims.append(meta)
    return claims


def match_warn_claims_for_prompt(
    claims: list[dict[str, Any]],
    prompt: str,
) -> list[dict[str, Any]]:
    """Return matching stale or refuted claims relevant to `prompt`."""
    if not claims or not prompt.strip():
        return []
    prompt_lower = prompt.lower()
    stopwords = {
        "the", "and", "for", "with", "from", "that", "this", "into", "over",
        "when", "where", "using", "check", "run", "test", "fix", "typo",
    }
    prompt_tokens = {
        tok for tok in re.findall(r"[a-z0-9_]{3,}", prompt_lower) if tok not in stopwords
    }
    matched: list[dict[str, Any]] = []
    for claim in claims:
        cid = str(claim.get("id", ""))
        title = str(claim.get("title", ""))
        hay = f"{title} {claim.get('excerpt', '')}".lower()
        hay_tokens = {
            tok for tok in re.findall(r"[a-z0-9_]{3,}", hay) if tok not in stopwords
        }
        id_hit = len(cid) >= 3 and cid.lower() in prompt_lower
        overlap = len(prompt_tokens & hay_tokens)
        if id_hit or overlap >= 2:
            matched.append(claim)
            if len(matched) >= 5:
                break
    return matched


def format_context(
    matches: list[dict[str, Any]],
    claim_matches: list[dict[str, Any]] | None = None,
) -> str:
    """Format matched backtracks and stale/refuted claims as a concise preflight warning block."""
    sections: list[str] = []
    if matches:
        lines = ["Preflight warning - matching ruled-out regimes in knowledge/BACKTRACKS.md:"]
        for entry in matches:
            eid = entry.get("id", "BT")
            title = entry.get("title", "Untitled")
            reason = entry.get("reason_ruled_out", "")
            reconsider = entry.get("reconsider_when", "")
            line = f"- [{eid}] {title}: {reason}"
            if reconsider:
                line += f" (Reconsider when: {reconsider})"
            lines.append(line)
        sections.append("\n".join(lines))
    if claim_matches:
        lines = ["Preflight warning - matching stale or refuted claims in knowledge/claims/:"]
        for claim in claim_matches:
            cid = claim.get("id", "CLAIM")
            status = claim.get("status", "stale")
            title = claim.get("title", "Untitled")
            lines.append(f"- [{cid}] ({status}) {title}")
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


def _read_stdin_payload() -> dict[str, Any] | None:
    if sys.stdin.isatty():
        return None
    raw = sys.stdin.read().strip()
    if not raw:
        return None
    parsed = json.loads(raw)
    return parsed if isinstance(parsed, dict) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Surface matching knowledge/BACKTRACKS.md entries on beforePrompt."
    )
    parser.add_argument("--prompt", help="User prompt text.")
    parser.add_argument("--workspace", "--cwd", dest="cwd", help="Workspace root directory.")
    parser.add_argument("--backtracks", help="Explicit path to BACKTRACKS.md.")
    parser.add_argument(
        "--format",
        choices=("json", "text"),
        default="json",
        help="Output format (default: json for Acpira/Claude Code hooks).",
    )
    args = parser.parse_args(argv)

    payload: dict[str, Any] | None = None
    if args.prompt is None:
        try:
            payload = _read_stdin_payload()
        except ValueError:
            return 0

    prompt = args.prompt or ""
    if not prompt and isinstance(payload, dict):
        for key in ("prompt", "user_prompt", "message", "text"):
            if isinstance(payload.get(key), str):
                prompt = payload[key]
                break

    cwd_raw = args.cwd or (payload.get("cwd") if isinstance(payload, dict) else None)
    cwd = Path(cwd_raw).expanduser() if cwd_raw else Path.cwd()
    bt_path = (
        Path(args.backtracks).expanduser()
        if args.backtracks
        else (cwd / "knowledge" / "BACKTRACKS.md")
    )

    entries = _parse_backtrack_blocks(bt_path)
    matches = match_backtracks_for_prompt(entries, prompt)
    claim_matches = match_warn_claims_for_prompt(_scan_warn_claims(cwd / "knowledge" / "claims"), prompt)
    if not matches and not claim_matches:
        return 0

    context = format_context(matches, claim_matches)
    if args.format == "text":
        print(context)
    else:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "beforePrompt",
                "additionalContext": context,
            },
            "matched_backtracks": [
                {
                    "id": m.get("id"),
                    "title": m.get("title"),
                    "reason_ruled_out": m.get("reason_ruled_out"),
                    "reconsider_when": m.get("reconsider_when", ""),
                }
                for m in matches
            ],
            "matched_claims": [
                {
                    "id": c.get("id"),
                    "title": c.get("title"),
                    "status": c.get("status"),
                }
                for c in claim_matches
            ],
        }
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
