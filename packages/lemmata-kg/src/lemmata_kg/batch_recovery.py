"""Prepared local batch effects; canonical Markdown remains the source of truth.

Only domain text is staged. Evidence is always read from the original workspace.
A journal is published before live writes; recovery compares pre/postimages and
merges append-only records and JSON leaves, never restoring whole sidecar files.
"""
from __future__ import annotations

import copy
import json
import tempfile
import uuid
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Any

from lemmata_core.config import LOCAL_STATE_DIR, TRACKED_RECEIPTS_REL
from lemmata_core.models import select_verification_receipt
from lemmata_core.paths import file_lock

from .markdown_store import _atomic_write_text, parse_claim_markdown, render_claim_markdown

if TYPE_CHECKING:
    from .engine import KnowledgeGraphEngine

SIDECARS = ('kg_curator_state.json', 'review_cycle.json', 'claim_observations.json', 'crosschecks.json')


def read(path: Path) -> str | None:
    return path.read_text(encoding='utf-8') if path.is_file() else None


def snapshot(engine: KnowledgeGraphEngine) -> dict[str, str]:
    root = engine.project_root
    paths = [
        *engine.store.claims_dir.glob('*.md'),
        *engine.proposals_dir.glob('*.json'),
        *(root / TRACKED_RECEIPTS_REL).glob('*.json'),
    ]
    paths += [engine.history_path, engine.store.events_path]
    paths += [root / LOCAL_STATE_DIR / name for name in SIDECARS]
    return {str(p.relative_to(root)): p.read_text(encoding='utf-8') for p in paths if p.is_file()}


def json_delta(before: dict, after: dict, keys: tuple = ()) -> list[dict]:
    changes = []
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        if isinstance(old, dict) and isinstance(new, dict):
            changes += json_delta(old, new, (*keys, key))
        elif old != new or (key in before) != (key in after):
            if isinstance(new, dict) and new and key not in before:
                changes += json_delta({}, new, (*keys, key))
            else:
                changes.append({'keys': [*keys, key], 'before': old, 'after': new,
                                'had_before': key in before, 'has_after': key in after})
    return changes


def merge_delta(current: dict, changes: list[dict]) -> dict:
    result = copy.deepcopy(current)
    for change in changes:
        target = result
        for key in change['keys'][:-1]:
            if key not in target:
                target[key] = {}
            if not isinstance(target[key], dict):
                raise ValueError(f"Interrupted batch conflict: sidecar {change['keys']}")
            target = target[key]
        key = change['keys'][-1]
        actual = (key in target, target.get(key))
        before = (change['had_before'], change['before'])
        after = (change['has_after'], change['after'])
        if actual not in (before, after):
            raise ValueError(f"Interrupted batch conflict: modified sidecar {change['keys']}")
        if change['has_after']:
            target[key] = change['after']
        else:
            target.pop(key, None)
    return result


class PreparedBatch:
    def __init__(self, live: KnowledgeGraphEngine, staged: KnowledgeGraphEngine, before: dict):
        self.live, self.engine, self.before = live, staged, before

    def commit(self, result: dict[str, Any]) -> dict[str, Any]:
        after = snapshot(self.engine)
        root = self.live.project_root
        effects: list[dict[str, Any]] = []
        event_rel = str(self.live.store.events_path.relative_to(root))
        history_rel = str(self.live.history_path.relative_to(root))
        json_paths = {f'{LOCAL_STATE_DIR}/{name}' for name in SIDECARS}
        for rel in sorted(self.before.keys() | after.keys()):
            old, new = self.before.get(rel), after.get(rel)
            if old == new:
                continue
            if rel == event_rel:
                old_events = [json.loads(s) for s in (old or '').splitlines() if s.strip()]
                new_events = [json.loads(s) for s in (new or '').splitlines() if s.strip()]
                if new_events[:len(old_events)] != old_events:
                    raise ValueError('Batch staging modified existing events')
                for event in new_events[len(old_events):]:
                    effects.append({'kind': 'event', 'event': event})
            elif rel == history_rel:
                old_ids = {e['change_id'] for e in json.loads(old or '{}').get('entries', [])}
                for entry in json.loads(new or '{}').get('entries', []):
                    if entry['change_id'] not in old_ids:
                        effects.append({'kind': 'history', 'entry': entry})
            elif rel in json_paths:
                old_json, new_json = json.loads(old or '{}'), json.loads(new or '{}')
                effect = {'kind': 'json', 'path': rel, 'changes': json_delta(old_json, new_json)}
                if rel.endswith('review_cycle.json'):
                    effect['cycle'] = {k: new_json.get(k) for k in ('cycle_id', 'pid')}
                effects.append(effect)
            else:
                kind = 'claim' if (root / rel).parent == self.live.store.claims_dir else 'file'
                effects.append({'kind': kind, 'path': rel, 'before': old, 'after': new})
        undo_effects = [
            copy.deepcopy(e)
            for e in effects
            if (e['kind'] == 'file' and (root / e['path']).parent == self.live.proposals_dir)
            or (e['kind'] == 'json' and e['path'].endswith('review_cycle.json'))
        ]
        history_effects = [e for e in effects if e['kind'] == 'history' and e['entry']['action'] == 'batch_record']
        if undo_effects and not history_effects:
            self.engine._record_change(
                actor='lemmata', action='batch_record', summary='Batch record: proposed updates',
                affected_nodes=[], affected_titles=[], node_actions={}, before_files={},
            )
            entry = self.engine._load_history_state()['entries'][-1]
            entry['reversible'] = True
            history_effects = [{'kind': 'history', 'entry': entry}]
            effects.extend(history_effects)
        for effect in history_effects:
            effect['entry']['batch_effects'] = undo_effects
        order = {'claim': 0, 'file': 1, 'event': 2, 'history': 3, 'json': 4}
        effects.sort(key=lambda e: order[e['kind']])
        operation = uuid.uuid4().hex
        for index, effect in enumerate(effects):
            effect['id'] = f'{operation}:{index}'
        plan = {'schema_version': 1, 'operation_id': operation, 'effects': effects,
                'result': result, 'completed': []}
        for rel, raw in self.before.items():
            if (root / rel).parent == self.live.store.claims_dir and read(root / rel) != raw:
                raise ValueError(f'Batch preparation conflict: modified {rel}')
        validate(self.live, plan)
        _atomic_write_text(self.live._pending_batch_path, json.dumps(plan, indent=2) + '\n')
        return recover(self.live)


@contextmanager
def prepare(engine: KnowledgeGraphEngine):
    from .engine import KnowledgeGraphEngine

    with engine.mutation_lock():
        auto_recover(engine)
        engine._check_pending_revert()
        before = snapshot(engine)
        with tempfile.TemporaryDirectory(prefix='lemmata-batch-') as directory:
            stage_root = Path(directory)
            for rel, raw in before.items():
                path = stage_root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(raw, encoding='utf-8')
            staged = KnowledgeGraphEngine(
                stage_root,
                claims_rel=str(engine.store.claims_dir.relative_to(engine.project_root)),
                events_rel=str(engine.store.events_path.relative_to(engine.project_root)),
                proposals_rel=str(engine.proposals_dir.relative_to(engine.project_root)),
            )
            staged.evidence_root = engine.evidence_root
            yield PreparedBatch(engine, staged, before)


def validate(engine: KnowledgeGraphEngine, plan: dict) -> None:
    for effect in plan['effects']:
        if effect['kind'] in ('claim', 'file'):
            actual = read(engine.project_root / effect['path'])
            if actual not in (effect['before'], effect['after']):
                raise ValueError(f"Interrupted batch conflict: modified {effect['path']}")
        elif effect['kind'] == 'json':
            current = json.loads(read(engine.project_root / effect['path']) or '{}')
            if 'cycle' in effect and any(current.get(k) != v for k, v in effect['cycle'].items()):
                raise ValueError('Interrupted batch conflict: review cycle changed')
            merge_delta(current, effect['changes'])


def apply(
    engine: KnowledgeGraphEngine,
    effect: dict,
    *,
    review_locked: bool = False,
    skip_observation_record: bool = False,
) -> None:
    kind = effect['kind']
    if kind in ('claim', 'file'):
        path = engine.project_root / effect['path']
        actual = read(path)
        if actual not in (effect['before'], effect['after']):
            raise ValueError(f'Interrupted batch conflict: modified {path.name}')
        if actual == effect['after']:
            return
        if kind == 'claim':
            if effect['after'] is None:
                if skip_observation_record:
                    engine.store.delete_claim(path.stem)
                else:
                    engine._delete_claim(path.stem)
            else:
                node, edges = parse_claim_markdown(effect['after'], default_id=path.stem)
                if render_claim_markdown(node, edges) == effect['after']:
                    if skip_observation_record:
                        engine.store.write_claim(node, edges)
                    else:
                        engine._write_claim(node, edges)
                else:
                    _atomic_write_text(path, effect['after'])
        elif effect['after'] is None:
            path.unlink(missing_ok=True)
        else:
            _atomic_write_text(path, effect['after'])
    elif kind == 'event':
        event = effect['event']
        if not any(e.payload.get('batch_effect_id') == effect['id'] for e in engine.store.read_events()):
            engine.store.append_event(action=event['action'], actor=event['actor'],
                                      payload={**event['payload'], 'batch_effect_id': effect['id']})
    elif kind == 'history':
        with file_lock(engine.history_path):
            state = engine._load_history_state()
            entry = copy.deepcopy(effect['entry'])
            if not any(e['change_id'] == entry['change_id'] for e in state['entries']):
                entry['seq'] = state['next_seq']
                state['next_seq'] += 1
                state['entries'].append(entry)
                engine._save_history_state(state)
    elif kind == 'json':
        path = engine.project_root / effect['path']
        lock = (
            nullcontext()
            if review_locked and path.name == 'review_cycle.json'
            else (engine.review_cycle_lock() if path.name == 'review_cycle.json' else file_lock(path))
        )
        with lock:
            current = json.loads(read(path) or '{}')
            if 'cycle' in effect and any(current.get(k) != v for k, v in effect['cycle'].items()):
                raise ValueError('Interrupted batch conflict: review cycle changed')
            merged = merge_delta(current, effect['changes'])
            if merged != current:
                if path.name == 'claim_observations.json':
                    from . import observation
                    observation._atomic_write_text(path, json.dumps(merged, indent=2) + '\n')
                else:
                    _atomic_write_text(path, json.dumps(merged, indent=2) + '\n')
    else:
        raise ValueError(f'Unknown prepared batch effect: {kind}')


def _recover_locked(engine: KnowledgeGraphEngine, plan: dict[str, Any]) -> dict[str, Any]:
    """Execute validated batch recovery while caller holds `mutation_lock` and `review_cycle` lock."""
    validate(engine, plan)
    has_obs_json = any(
        e.get('kind') == 'json' and str(e.get('path', '')).endswith('claim_observations.json')
        for e in plan['effects']
    )
    for effect in plan['effects']:
        apply(engine, effect, review_locked=True, skip_observation_record=has_obs_json)
        if effect['id'] not in plan['completed']:
            plan['completed'].append(effect['id'])
            _atomic_write_text(engine._pending_batch_path, json.dumps(plan, indent=2) + '\n')
    for effect in plan['effects']:
        if effect['kind'] == 'claim' and read(engine.project_root / effect['path']) != effect['after']:
            raise ValueError(
                f"Interrupted batch: could not confirm {effect['path']}. "
                "Inspect and resume with recover_pending_batch."
            )
    result: dict[str, Any] = plan['result']
    for cid, effect in result.get('claim_effects', {}).items():
        receipt_id = effect.get('receipt_id')
        if receipt_id and not select_verification_receipt(engine.evidence_root, receipt_id=receipt_id):
            effect['receipt_id'] = None
            result['warnings'].append(
                f"Claim '{cid}': receipt_id '{receipt_id}' is no longer current. Recheck the run."
            )
    engine._pending_batch_path.unlink()
    # A failed worker may have closed its owner while leaving these effects
    # prepared. Every effect, including the pending-review delta, is durable
    # before retiring that owner. Never publish a review during recovery.
    # Journal removal precedes owner removal so a crash cannot strand a plan.
    from .engine import ReviewCycleState
    review_path = engine.project_root / LOCAL_STATE_DIR / 'review_cycle.json'
    if review_path.exists():
        owner = ReviewCycleState.model_validate_json(review_path.read_text())
        if owner.state == 'closing':
            review_path.unlink()
    return result


def auto_recover(engine: KnowledgeGraphEngine) -> dict[str, Any]:
    """Fail-closed auto-recovery for clean interrupted batches before new writes.

    If a pending batch has ZERO external/human file conflicts, automatically reconciles
    and finishes it. If any file or sidecar has conflicting external/human edits, leaves
    the journal untouched and raises `ValueError` pointing to CLI `lemmata kg recover`.
    """
    with engine.mutation_lock():
        if engine._pending_revert_path.exists():
            raise ValueError(
                "Interrupted undo pending; finish undo before new writes or run 'lemmata kg recover'"
            )
        if not engine._pending_batch_path.exists():
            return {'status': 'no_pending_batch', 'recovered': False}
        with engine.review_cycle_lock():
            if not engine._pending_batch_path.exists():
                return {'status': 'no_pending_batch', 'recovered': False}
            plan = json.loads(engine._pending_batch_path.read_text(encoding='utf-8'))
            try:
                validate(engine, plan)
            except ValueError as exc:
                raise ValueError(
                    f"Interrupted batch {plan['operation_id']} has conflicting external/human edits "
                    f"({exc}); resolve conflicts and run 'lemmata kg recover' before retrying."
                ) from exc
            result = _recover_locked(engine, plan)
            return {
                'status': 'recovered',
                'recovered': True,
                'operation_id': plan['operation_id'],
                'result': result,
            }


def recover(engine: KnowledgeGraphEngine) -> dict:
    with engine.mutation_lock(), engine.review_cycle_lock():
        if engine._pending_revert_path.exists():
            raise ValueError('Interrupted undo pending; finish undo before batch recovery')
        if not engine._pending_batch_path.exists():
            return {'status': 'no_pending_batch'}
        plan = json.loads(engine._pending_batch_path.read_text(encoding='utf-8'))
        return _recover_locked(engine, plan)


def status(engine: KnowledgeGraphEngine) -> dict:
    """Inspect actual effects, including a write completed before its acknowledgement."""
    with engine.mutation_lock():
        if not engine._pending_batch_path.exists():
            return {'status': 'no_pending_batch'}
        plan = json.loads(engine._pending_batch_path.read_text(encoding='utf-8'))
        completed: list[dict[str, Any]] = []
        remaining: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        for effect in plan['effects']:
            item = {'id': effect['id'], 'kind': effect['kind']}
            if 'path' in effect:
                item['path'] = effect['path']
            try:
                validate(engine, {'effects': [effect]})
            except ValueError:
                conflicts.append(item)
                continue
            if effect['kind'] in ('claim', 'file'):
                done = read(engine.project_root / effect['path']) == effect['after']
            elif effect['kind'] == 'json':
                current = json.loads(read(engine.project_root / effect['path']) or '{}')
                done = merge_delta(current, effect['changes']) == current
            elif effect['kind'] == 'history':
                done = any(e['change_id'] == effect['entry']['change_id']
                           for e in engine._load_history_state()['entries'])
            else:
                done = any(e.payload.get('batch_effect_id') == effect['id']
                           for e in engine.store.read_events())
            (completed if done else remaining).append(item)
        return {'status': 'pending', 'operation_id': plan['operation_id'],
                'completed': completed, 'remaining': remaining, 'conflicts': conflicts}


def reverse_effects(
    engine: KnowledgeGraphEngine,
    effects: list[dict],
    *,
    force: bool = False,
) -> list[dict]:
    """Prepare side-effect undo with the same conflict rules as batch recovery."""
    reversed_effects = copy.deepcopy(effects)
    kept = []
    for effect in reversed_effects:
        if effect['kind'] == 'file':
            effect['before'], effect['after'] = effect['after'], effect['before']
        elif effect['kind'] == 'json':
            current = json.loads(read(engine.project_root / effect['path']) or '{}')
            if 'cycle' in effect and any(current.get(k) != v for k, v in effect['cycle'].items()):
                continue
            for change in effect['changes']:
                change['before'], change['after'] = change['after'], change['before']
                change['had_before'], change['has_after'] = change['has_after'], change['had_before']
            if force and str(effect.get('path', '')).endswith('claim_observations.json'):
                try:
                    validate(engine, {'effects': [effect]})
                except ValueError:
                    continue
        kept.append(effect)
    validate(engine, {'effects': kept})
    return kept
