import pytest
from lemmata_core import ClaimNode
from lemmata_kg import KnowledgeGraphEngine


@pytest.mark.parametrize('change', ['text', 'remove', 'layout', 'citation'])
def test_direct_markdown_changes_propagate_staleness(tmp_path, change):
    from lemmata_core import KnowledgeEdge
    from lemmata_kg.curator import run_stage_a
    engine = KnowledgeGraphEngine(tmp_path)
    for cid, kind, status in [('C-A', 'assumption', 'accepted'), ('C-B', 'analytic', 'accepted'),
                               ('C-C', 'analytic', 'accepted'), ('C-R', 'analytic', 'refuted')]:
        engine.upsert_node(ClaimNode(id=cid, title=cid, kind=kind, status=status, statement='Original.'), actor='human')
    engine.add_edge(KnowledgeEdge(source='C-B', target='C-A', kind='depends_on'))
    engine.add_edge(KnowledgeEdge(source='C-C', target='C-B', kind='depends_on'))
    engine.add_edge(KnowledgeEdge(source='C-R', target='C-A', kind='depends_on'))
    engine.rebuild_index()
    b_before = engine.store.claim_path('C-B').read_bytes()
    c_before = engine.store.claim_path('C-C').read_bytes()
    r_before = engine.store.claim_path('C-R').read_bytes()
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
    # Downstream Markdown files are NEVER rewritten during observation.
    assert engine.store.claim_path('C-B').read_bytes() == b_before
    assert engine.store.claim_path('C-C').read_bytes() == c_before
    assert engine.store.claim_path('C-R').read_bytes() == r_before
    assert engine.get_node('C-B').status.value == 'accepted'
    assert engine.get_node('C-C').status.value == 'accepted'
    assert engine.get_node('C-R').status.value == 'refuted'

    smap = engine.get_staleness_map()
    if change in {'text', 'remove'}:
        assert smap['C-B'].level == 'direct'
        assert smap['C-B'].severity == ('hard' if change == 'remove' else 'soft')
        assert smap['C-C'].level == 'indirect'
        assert smap['C-C'].waiting_on == ['C-B']
    else:
        assert smap['C-B'].level == 'fresh'
        assert smap['C-C'].level == 'fresh'
    assert smap['C-R'].level == 'fresh'


def _graph(root):
    from lemmata_core import KnowledgeEdge
    assert root.is_absolute() and 'pytest-' in str(root)
    kg = KnowledgeGraphEngine(root)
    for cid in ['C-A', 'C-B', 'C-C']:
        kg.upsert_node(ClaimNode(id=cid, title=cid, kind='assumption' if cid == 'C-A' else 'analytic', status='accepted', statement='Original.'), actor='human')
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
    smap = fresh.get_staleness_map()
    assert fresh.get_node('C-A').status.value == 'accepted'
    assert smap['C-A'].level == 'fresh'
    assert smap['C-B'].level == 'direct'
    assert smap['C-B'].severity == 'hard'
    assert any(c.kind == 'causal_edge_changed' for c in smap['C-B'].causes)
    # Soft `supports` edge C-B --supports--> C-C must NOT cascade staleness.
    assert smap['C-C'].level == 'fresh'


def test_engine_change_and_undo_are_intentional(tmp_path):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    kg.upsert_node(kg.get_node('C-A').model_copy(update={'statement': 'Engine change.'}))
    assert kg.get_claim_staleness('C-B').level == 'direct'
    change = kg.list_change_history()['changes'][0]['change_id']
    kg.revert_change(change)
    restarted = KnowledgeGraphEngine(tmp_path)
    run_stage_a(tmp_path, engine=restarted)
    assert kg.store.read_claim('C-B')[0].status.value == 'accepted'
    assert restarted.get_claim_staleness('C-B').level == 'fresh'


def test_legacy_baseline_is_explicit(tmp_path):
    kg = _graph(tmp_path)
    path = tmp_path / '.lemmata/claim_observations.json'
    path.unlink(missing_ok=True)
    result = kg.reconcile_claims()
    assert result['baseline_only'] is True
    assert result['stale_claim_ids'] == []
    assert kg.store.read_claim('C-B')[0].status.value == 'accepted'
    assert kg.get_claim_staleness('C-B').level == 'fresh'


def test_observation_preserves_human_markdown(tmp_path):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    target = kg.store.claim_path('C-B')
    raw = target.read_text().replace('title: C-B', 'title: C-B\n# human annotation\ncustom_field: retain-me')
    target.write_text(raw)
    source = kg.store.claim_path('C-A')
    source.write_text(source.read_text().replace('Original.', 'Changed.'))
    run_stage_a(tmp_path, engine=kg)
    assert target.read_text() == raw
    assert kg.get_claim_staleness('C-B').level == 'direct'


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
    assert kg.get_node('C-B').status.value == 'accepted'
    assert kg.get_claim_staleness('C-B').level == 'direct'


@pytest.mark.parametrize('status', ['refuted', 'superseded'])
def test_retired_descendants_stay_retired(tmp_path, status):
    from lemmata_core import KnowledgeEdge
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    kg.upsert_node(ClaimNode(id='C-D', title='C-D', kind='analytic', status='accepted', statement='Original.'), actor='human')
    kg.add_edge(KnowledgeEdge(source='C-D', target='C-B', kind='depends_on'))
    p = kg.store.claim_path('C-B')
    p.write_text(p.read_text().replace('status: accepted', 'status: ' + status))
    kg.reconcile_claims()
    b_before = p.read_bytes()
    d_before = kg.store.claim_path('C-D').read_bytes()
    kg.store.claim_path('C-A').unlink()
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_node('C-B').status.value == status
    assert p.read_bytes() == b_before
    assert kg.store.claim_path('C-D').read_bytes() == d_before
    smap = kg.get_staleness_map()
    assert smap['C-B'].level == 'fresh'
    # Soft `supports` target stays fresh; hard dependent C-D behind retired bridge becomes direct/hard.
    assert smap['C-C'].level == 'fresh'
    assert smap['C-D'].level == 'direct'
    assert smap['C-D'].severity == 'hard'


def test_retry_observation_failure_keeps_old_basis(tmp_path, monkeypatch):
    from lemmata_kg import observation
    kg = _graph(tmp_path)
    b_before = kg.store.claim_path('C-B').read_bytes()
    source = kg.store.claim_path('C-A')
    source.write_text(source.read_text().replace('Original.', 'Changed.'))
    save = observation._save
    monkeypatch.setattr(observation, '_save', lambda *a: (_ for _ in ()).throw(OSError('injected')))
    with pytest.raises(OSError, match='injected'):
        kg.reconcile_claims()
    monkeypatch.setattr(observation, '_save', save)
    restarted = KnowledgeGraphEngine(tmp_path)
    result = restarted.reconcile_claims()
    assert result['changed_claim_ids'] == ['C-A']
    assert result['stale_claim_ids'] == ['C-B']
    assert kg.store.claim_path('C-B').read_bytes() == b_before
    assert restarted.get_claim_staleness('C-B').level == 'direct'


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
    assert fresh.get_node('C-B').status.value == 'accepted'
    assert fresh.get_claim_staleness('C-B').level == 'fresh'


def test_literal_solver_change_keeps_logic_pin_valid(tmp_path):
    from lemmata_core import ArtifactRef
    from lemmata_core.codehash import compute_python_logic_hash
    from lemmata_kg.curator import run_stage_a
    path = tmp_path / 'solver.py'
    path.write_text('def f(x):\n    return 2 * x\n')
    pin = compute_python_logic_hash(path)
    kg = _graph(tmp_path)
    node = kg.get_node('C-A')
    kg.upsert_node(node.model_copy(update={'artifacts': [ArtifactRef(file='solver.py', logic_hash=pin)]}), actor='human', auto_propagate=False)
    kg.accept_claim('C-B', actor='researcher')
    path.write_text('def f(x):\n    return 3 * x\n')
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_claim_staleness('C-B').level == 'fresh'
    path.write_text('def f(x):\n    return 3 + x\n')
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_node('C-A').status.value == 'stale'
    assert kg.get_node('C-B').status.value == 'accepted'
    assert kg.get_claim_staleness('C-B').level == 'direct'
    assert kg.get_claim_staleness('C-B').severity == 'hard'


def test_frontmatter_separator_in_human_title_is_preserved(tmp_path):
    kg = _graph(tmp_path)
    target = kg.store.claim_path('C-B')
    raw = target.read_text().replace('title: C-B', "title: 'C-B --- annotated'")
    target.write_text(raw)
    source = kg.store.claim_path('C-A')
    source.unlink()
    kg.reconcile_claims()
    assert target.read_text() == raw
    assert kg.get_claim_staleness('C-B').level == 'direct'
    assert kg.get_claim_staleness('C-B').severity == 'hard'


def test_external_refutation_invalidates_active_descendants(tmp_path):
    from lemmata_kg.curator import run_stage_a
    kg = _graph(tmp_path)
    source = kg.store.claim_path('C-A')
    source.write_text(source.read_text().replace('status: accepted', 'status: refuted'))
    run_stage_a(tmp_path, engine=kg)
    assert kg.get_node('C-A').status.value == 'refuted'
    assert kg.get_node('C-B').status.value == 'accepted'
    st_b = kg.get_claim_staleness('C-B')
    assert st_b.level == 'direct'
    assert st_b.severity == 'hard'
    assert any(c.kind == 'upstream_refuted' for c in st_b.causes)


def test_engine_edge_update_does_not_restore_pre_reconciliation_status(tmp_path):
    from lemmata_core import KnowledgeEdge
    kg = _graph(tmp_path)
    source = kg.store.claim_path('C-A')
    source.write_text(source.read_text().replace('Original.', 'Changed.'))
    kg.add_edge(KnowledgeEdge(source='C-B', target='C-C', kind='cites'))
    assert kg.store.read_claim('C-B')[0].status.value == 'accepted'
    assert kg.get_claim_staleness('C-B').level == 'direct'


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
    assert path.read_text() == raw
    assert kg.store.read_claim('C-B')[0].status.value == 'accepted'
    assert kg.get_claim_staleness('C-B').level == 'direct'
    assert kg.get_claim_staleness('C-B').severity == 'hard'
