"""Transport envelopes with explicit omissions, independent of scientific budgets."""
from __future__ import annotations

import json
from typing import Any

_POINTER_FIELDS = {'id', 'claim_id', 'target_id', 'source', 'target', 'file', 'claim_file',
                   'run_id', 'receipt_id', 'semantic_sha256', 'conventions_sha256', 'conventions_file'}


def bounded_text(text: str, max_bytes: int, *, label: str = 'text') -> str:
    encoded = text.encode('utf-8')
    if len(encoded) <= max_bytes:
        return text
    marker = f'\n[{label} omitted beyond transport limit; read the original source.]'
    return encoded[:max(0, max_bytes - len(marker.encode()))].decode('utf-8', errors='ignore') + marker


def compact_value(value: Any, *, width: int = 2048, items: int = 16, field: str = '') -> tuple[Any, int]:
    """Excerpt prose without fabricating shortened artifact paths or claim IDs."""
    omitted = 0
    if isinstance(value, str):
        if field not in _POINTER_FIELDS and len(value.encode()) > width:
            return bounded_text(value, width), 1
        return value, 0
    if isinstance(value, list):
        result = []
        omitted += max(0, len(value) - items)
        for item in value[:items]:
            row, count = compact_value(item, width=width, items=items, field=field)
            result.append(row)
            omitted += count
        return result, omitted
    if isinstance(value, dict):
        mapping = {}
        # Preserve schema keys; budget callers select entire rows rather than
        # silently dropping fields such as applicability or missing checks.
        for key, item in value.items():
            row, count = compact_value(item, width=width, items=items, field=key)
            mapping[key] = row
            omitted += count
        return mapping, omitted
    return value, 0


def bounded_json(payload: dict[str, Any], max_bytes: int) -> str:
    raw = json.dumps(payload, ensure_ascii=False)
    if len(raw.encode()) <= max_bytes:
        return raw
    for width, items in ((2048, 16), (512, 4), (128, 1)):
        compact, count = compact_value(payload, width=width, items=items)
        compact['context_omissions'] = {'excerpted_fields_or_items': count}
        compact['read_more'] = 'Read the full canonical claim and listed artifacts before drawing conclusions.'
        raw = json.dumps(compact, ensure_ascii=False)
        if len(raw.encode()) <= max_bytes:
            return raw
    raise ValueError('Context cannot fit while retaining exact claim/artifact pointers; narrow the task context.')
