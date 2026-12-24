import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from lemmata_core import ClaimNode
from lemmata_kg import KnowledgeGraphEngine


def seed(root):
    engine = KnowledgeGraphEngine(root)
    with engine.change_batch():
        for cid in ('C-A', 'C-B'):
            engine.upsert_node(ClaimNode(id=cid, title=cid, statement='Original.'))
    return engine, engine.list_change_history()['changes'][0]['change_id']


@pytest.mark.parametrize('boundary', ['file', 'history', 'event', 'ownership'])
def test_interrupted_undo_restart(tmp_path, monkeypatch, boundary):
    engine, change = seed(tmp_path)
    if boundary == 'file':
        original = engine.store.delete_claim
        def fail(cid):
            if cid == 'C-B':
                raise OSError('injected')
            return original(cid)
        monkeypatch.setattr(engine.store, 'delete_claim', fail)
    elif boundary == 'ownership':
        monkeypatch.setattr(engine, '_sync_curator_state_after_revert', lambda **kw: (_ for _ in ()).throw(OSError('injected')))
    else:
        owner, name = (engine, '_save_history_state') if boundary == 'history' else (engine.store, 'append_event')
        original = getattr(owner, name)
        def fail(*a, **kw):
            original(*a, **kw)
            raise OSError('injected after write')
        monkeypatch.setattr(owner, name, fail)
    with pytest.raises(OSError):
        engine.revert_change(change)
    pending = tmp_path / '.research' / 'pending_revert.json'
    assert pending.is_file()
    with pytest.raises(ValueError, match='Interrupted undo'):
        engine.get_node('C-A')
    restarted = KnowledgeGraphEngine(tmp_path)
    result = restarted.revert_change(change)
    assert result['deleted_nodes'] == ['C-A', 'C-B']
    assert restarted.list_nodes() == []
    entries = restarted.list_change_history()['changes']
    assert len([e for e in entries if e['action'] == 'revert_change']) == 1
    events = [e for e in restarted.store.read_events() if e.action == 'revert_change']
    assert len(events) == 1
    assert events[0].payload['deleted_nodes'] == ['C-A', 'C-B']
    assert not pending.exists()


def test_interrupted_undo_preserves_editor_save(tmp_path, monkeypatch):
    engine, change = seed(tmp_path)
    original = engine.store.delete_claim
    def fail(cid):
        if cid == 'C-B':
            raise OSError('injected')
        return original(cid)
    monkeypatch.setattr(engine.store, 'delete_claim', fail)
    with pytest.raises(OSError):
        engine.revert_change(change)
    path = engine.store.claim_path('C-B')
    path.write_text(path.read_text().replace('Original.', 'Human correction.'))
    restarted = KnowledgeGraphEngine(tmp_path)
    with pytest.raises(ValueError, match='modified|conflict'):
        restarted.revert_change(change)
    assert 'Human correction.' in path.read_text()
    assert (tmp_path / '.research/pending_revert.json').exists()


def test_shared_engine_scopes_serialize(tmp_path):
    engine = KnowledgeGraphEngine(tmp_path)
    entered = threading.Event()
    attempted = threading.Event()
    release = threading.Event()
    second_entered = threading.Event()
    def first():
        with engine._change_scope():
            entered.set()
            assert release.wait(3)
    def second():
        assert entered.wait(3)
        attempted.set()
        with engine._change_scope():
            second_entered.set()
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.submit(first), pool.submit(second)
        try:
            assert attempted.wait(3)
            assert not second_entered.wait(.1)
        finally:
            release.set()
        a.result()
        b.result()
    assert second_entered.is_set()
