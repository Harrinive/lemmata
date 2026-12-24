import pytest
from lemmata_core import ClaimNode
from lemmata_kg import KnowledgeGraphEngine


@pytest.mark.parametrize('change', ['text', 'remove', 'layout', 'citation'])
def test_direct_markdown_changes_propagate_staleness(tmp_path, change):
    from lemmata_core import KnowledgeEdge
    from lemmata_kg.curator import run_stage_a
    engine = KnowledgeGraphEngine(tmp_path)
    for cid, kind, status in [('C-A', 'assumption', 'verified'), ('C-B', 'analytic', 'verified'),
                               ('C-C', 'analytic', 'verified'), ('C-R', 'analytic', 'refuted')]:
        engine.upsert_node(ClaimNode(id=cid, title=cid, kind=kind, status=status, statement='Original.'))
    engine.add_edge(KnowledgeEdge(source='C-B', target='C-A', kind='depends_on'))
    engine.add_edge(KnowledgeEdge(source='C-C', target='C-B', kind='depends_on'))
    engine.add_edge(KnowledgeEdge(source='C-R', target='C-A', kind='depends_on'))
    engine.rebuild_index()
    path = engine.store.claim_path('C-A')
    if change == 'text':
        path.write_text(path.read_text().replace('Original.', 'Changed premise.'))
    elif change == 'remove':
        path.unlink()
    elif change == 'layout':
        path.write_text(path.read_text().replace('title: C-A', 'title: C-A\nlayout_x: 42'))
    else:
        path.write_text(path.read_text().replace('edges: []', 'edges:\n- target: C-C\n  kind: cites'))
    run_stage_a(tmp_path, engine=engine)
    expected = 'stale' if change in {'text', 'remove'} else 'verified'
    assert engine.get_node('C-B').status.value == expected
    assert engine.get_node('C-C').status.value == expected
    assert engine.get_node('C-R').status.value == 'refuted'


def _graph(root):
    from lemmata_core import KnowledgeEdge
    assert root.is_absolute() and 'pytest-' in str(root)
    kg = KnowledgeGraphEngine(root)
    for cid in ['C-A', 'C-B', 'C-C']:
        kg.upsert_node(ClaimNode(id=cid, title=cid, kind='assumption' if cid == 'C-A' else 'analytic', status='verified', statement='Original.'))
    kg.add_edge(KnowledgeEdge(source='C-B', target='C-A', kind='depends_on'))
    kg.add_edge(KnowledgeEdge(source='C-B', target='C-C', kind='supports'))
    return kg


def test_restart_and_missing_causal_edge(tmp_path):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    p = kg.store.claim_path('C-B')
    p.write_text(p.read_text().replace('kind: depends_on', 'kind: cites'))
    fresh = KnowledgeGraphEngine(tmp_path)
    run_stage_a(tmp_path, engine=fresh)
    assert fresh.get_node('C-A').status.value == 'verified'
    assert fresh.get_node('C-B').status.value == 'stale'
    assert fresh.get_node('C-C').status.value == 'stale'


def test_engine_change_and_undo_are_intentional(tmp_path):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    kg.upsert_node(kg.get_node('C-A').model_copy(update={'statement': 'Engine change.'}))
    change = kg.list_change_history()['changes'][0]['change_id']
    kg.revert_change(change)
    run_stage_a(tmp_path, engine=KnowledgeGraphEngine(tmp_path))
    assert kg.store.read_claim('C-B')[0].status.value == 'verified'


def test_legacy_baseline_is_explicit(tmp_path):
    kg = _graph(tmp_path)
    path = tmp_path / '.research/claim_observations.json'
    path.unlink(missing_ok=True)
    result = kg.reconcile_claims()
    assert result['baseline_only'] is True
    assert result['stale_claim_ids'] == []
    assert kg.store.read_claim('C-B')[0].status.value == 'verified'


def test_observation_preserves_human_markdown(tmp_path):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    target = kg.store.claim_path('C-B')
    raw = target.read_text().replace('title: C-B', 'title: C-B\n# human annotation\ncustom_field: retain-me')
    target.write_text(raw)
    source = kg.store.claim_path('C-A')
    source.write_text(source.read_text().replace('Original.', 'Changed.'))
    run_stage_a(tmp_path, engine=kg)
    assert target.read_text() == raw.replace('status: verified', 'status: stale')


def test_postimage_does_not_absorb_editor_save(tmp_path, monkeypatch):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    write = kg.store.write_claim
    def write_then_edit(node, edges=None):
        path = write(node, edges)
        if node.id == 'C-A':
            path.write_text(path.read_text().replace('Original.', 'Concurrent human edit.'))
        return path
    monkeypatch.setattr(kg.store, 'write_claim', write_then_edit)
    kg.upsert_node(kg.get_node('C-A').model_copy(update={'layout_x': 42.0}))
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_node('C-B').status.value == 'stale'


@pytest.mark.parametrize('status', ['refuted', 'superseded'])
def test_retired_descendants_stay_retired(tmp_path, status):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    p = kg.store.claim_path('C-B')
    p.write_text(p.read_text().replace('status: verified', 'status: ' + status))
    p = kg.store.claim_path('C-A')
    p.unlink()
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_node('C-B').status.value == status
    assert kg.get_node('C-C').status.value == 'stale'


def test_retry_observation_failure_keeps_old_basis(tmp_path, monkeypatch):
    from lemmata_kg import observation
    kg = _graph(tmp_path)
    source = kg.store.claim_path('C-A')
    source.write_text(source.read_text().replace('Original.', 'Changed.'))
    save = observation._save
    monkeypatch.setattr(observation, '_save', lambda *a: (_ for _ in ()).throw(OSError('injected')))
    with pytest.raises(OSError, match='injected'):
        kg.reconcile_claims()
    monkeypatch.setattr(observation, '_save', save)
    result = KnowledgeGraphEngine(tmp_path).reconcile_claims()
    # A failed basis save conservatively re-observes the completed status patches.
    assert result['changed_claim_ids'] == ['C-A', 'C-B', 'C-C']
    assert kg.store.read_claim('C-B')[0].status.value == 'stale'


def test_pending_undo_blocks_observation(tmp_path, monkeypatch):
    kg = _graph(tmp_path)
    kg.upsert_node(kg.get_node('C-A').model_copy(update={'statement': 'Engine change.'}))
    change = kg.list_change_history()['changes'][0]['change_id']
    monkeypatch.setattr(kg, '_save_history_state', lambda *a: (_ for _ in ()).throw(OSError('injected')))
    with pytest.raises(OSError):
        kg.revert_change(change)
    with pytest.raises(ValueError, match='Interrupted undo'):
        KnowledgeGraphEngine(tmp_path).reconcile_claims()
    fresh = KnowledgeGraphEngine(tmp_path)
    fresh.revert_change(change)
    assert fresh.reconcile_claims()['stale_claim_ids'] == []
    assert fresh.get_node('C-B').status.value == 'verified'


def test_literal_solver_change_keeps_logic_pin_valid(tmp_path):
    from lemmata_core import ArtifactRef
    from lemmata_core.codehash import compute_python_logic_hash
    from lemmata_kg.curator import run_stage_a
    path = tmp_path / 'solver.py'
    path.write_text('def f(x):\n    return 2 * x\n')
    pin = compute_python_logic_hash(path)
    kg = _graph(tmp_path)
    node = kg.get_node('C-A')
    kg.upsert_node(node.model_copy(update={'artifacts': [ArtifactRef(file='solver.py', logic_hash=pin)]}), auto_propagate=False)
    path.write_text('def f(x):\n    return 3 * x\n')
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_node('C-B').status.value == 'verified'
    path.write_text('def f(x):\n    return 3 + x\n')
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_node('C-B').status.value == 'stale'


def test_frontmatter_separator_in_human_title_is_preserved(tmp_path):
    kg = _graph(tmp_path)
    target = kg.store.claim_path('C-B')
    raw = target.read_text().replace('title: C-B', "title: 'C-B --- annotated'")
    target.write_text(raw)
    source = kg.store.claim_path('C-A')
    source.unlink()
    kg.reconcile_claims()
    assert target.read_text() == raw.replace('status: verified', 'status: stale')


def test_external_refutation_invalidates_active_descendants(tmp_path):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    source = kg.store.claim_path('C-A')
    source.write_text(source.read_text().replace('status: verified', 'status: refuted'))
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_node('C-A').status.value == 'refuted'
    assert kg.get_node('C-B').status.value == 'stale'


def test_engine_edge_update_does_not_restore_pre_reconciliation_status(tmp_path):
    from lemmata_core import KnowledgeEdge
    kg = _graph(tmp_path)
    source = kg.store.claim_path('C-A')
    source.write_text(source.read_text().replace('Original.', 'Changed.'))
    kg.add_edge(KnowledgeEdge(source='C-B', target='C-C', kind='cites'))
    assert kg.store.read_claim('C-B')[0].status.value == 'stale'


@pytest.mark.parametrize('front', [
    'id: C-B\ntitle: C-B\nkind: analytic\n"status": "verified" # keep me\ncustom: untouched\n',
    '{id: C-B, title: C-B, kind: analytic, status: verified, custom: untouched}\n',
])
def test_alternate_yaml_status_forms(tmp_path, front):
    kg = _graph(tmp_path)
    path = kg.store.claim_path('C-B')
    raw = '---\n' + front + '---\n\nHuman prose.\n'
    path.write_text(raw)
    kg.store.claim_path('C-A').unlink()
    kg.reconcile_claims()
    assert path.read_text() == raw.replace('verified', 'stale')
    assert kg.store.read_claim('C-B')[0].status.value == 'stale'
