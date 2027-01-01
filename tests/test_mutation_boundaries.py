import contextlib
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from lemmata_core import ClaimNode, KnowledgeEdge
from lemmata_kg import KnowledgeGraphEngine
from lemmata_kg.curator import ClaimProposalDelta, CurationDelta, apply_curation_delta
from lemmata_kg.engine import update_curator_watermarks


@pytest.fixture
def graph(tmp_path):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    kg = KnowledgeGraphEngine(tmp_path)
    saved = kg.upsert_node(ClaimNode(id='A', title='A', statement='Original', curated_by='curator'))
    kg.upsert_node(ClaimNode(id='B', title='B'))
    update_curator_watermarks(tmp_path, updates={'A': saved.semantic_sha256()}, create_if_missing=True)
    return kg


@pytest.mark.parametrize('operation', ['edge', 'priority', 'visual', 'stale', 'refute', 'remove'])
def test_writer_cannot_commit_between_mutation_read_and_write(graph, monkeypatch, operation):
    kg = graph
    if operation == 'remove':
        kg.add_edge(KnowledgeEdge(source='A', target='B', kind='cites'))
    other = KnowledgeGraphEngine(kg.project_root)
    human = kg.get_node('A').model_copy(update={'statement': 'Human correction', 'user_locked': True})
    original = kg._read_claim_for_mutation
    futures = []
    with ThreadPoolExecutor(max_workers=1) as pool:
        def read(cid):
            result = original(cid)
            if not futures:
                future = pool.submit(other.upsert_node, human, actor='human', auto_propagate=False)
                futures.append(future)
                with contextlib.suppress(TimeoutError):
                    future.result(timeout=0.1)
            return result
        monkeypatch.setattr(kg, '_read_claim_for_mutation', read)
        {'edge': lambda: kg.add_edge(KnowledgeEdge(source='A', target='B', kind='supports')),
         'priority': lambda: kg.set_claim_priority('A', 'core'),
         'visual': lambda: kg.update_visual_layout('A', cluster='New'),
         'stale': lambda: kg.mark_claim_stale('A'),
         'refute': lambda: kg.refute_claim('A', 'Reason'),
         'remove': lambda: kg.remove_edge('A', 'B', 'cites')}[operation]()
        futures[0].result(timeout=5)
    assert other.get_node('A').statement == 'Human correction'
    assert other.get_node('A').user_locked


@pytest.mark.parametrize('late_edit', [False, True])
def test_curator_retains_raw_editor_save_after_ownership_read(graph, monkeypatch, late_edit):
    import lemmata_kg.curator as curator
    original = curator.is_claim_protected
    path = graph.store.claim_path('A')
    def check(node, watermarks):
        result = original(node, watermarks)
        if late_edit:
            path.write_text(path.read_text().replace('Original', 'Human correction'))
        return result
    monkeypatch.setattr(curator, 'is_claim_protected', check)
    delta = CurationDelta(update_claims=[ClaimProposalDelta(id='A', title='A', statement='Replacement')])
    if late_edit:
        with pytest.raises(ValueError, match='changed|conflict'):
            apply_curation_delta(graph.project_root, delta, engine=graph)
        assert 'Human correction' in path.read_text()
    else:
        report = apply_curation_delta(graph.project_root, delta, engine=graph)
        assert report.updated_claims == ['A']


@pytest.mark.parametrize('phase', ['preview', 'simulation', 'write', 'none'])
def test_proposal_preserves_raw_human_metadata(graph, monkeypatch, phase):
    path = graph.store.claim_path('A')
    def edit():
        path.write_text(path.read_text().replace('title: A', 'title: A\nhuman_note: preserve'))
    proposal = graph.propose_refactor('Update', 'Reviewed update',
        [{'op': 'update_node', 'id': 'A', 'fields': {'statement': 'Approved'}}])
    if phase == 'preview':
        edit()
    elif phase == 'simulation':
        original = graph._simulate_operations
        def simulate(*args, **kwargs):
            result = original(*args, **kwargs)
            edit()
            return result
        monkeypatch.setattr(graph, '_simulate_operations', simulate)
    elif phase == 'write':
        original = graph._snapshot_claim_before_write
        def capture(cid):
            original(cid)
            edit()
        monkeypatch.setattr(graph, '_snapshot_claim_before_write', capture)
    if phase == 'none':
        graph.apply_proposal(proposal.proposal_id)
        assert graph.get_node('A').statement == 'Approved'
    else:
        with pytest.raises(ValueError, match='changed|stale|conflict'):
            graph.apply_proposal(proposal.proposal_id)
        assert 'human_note: preserve' in path.read_text()
        assert graph.load_proposal(proposal.proposal_id) is not None
        assert graph.get_node('A').statement == 'Original'


@pytest.mark.parametrize('route', ['edge', 'remove_edge', 'create'])
def test_curator_late_edit_is_guarded_on_all_write_routes(graph, monkeypatch, route):
    import lemmata_kg.curator as curator
    from lemmata_kg.markdown_store import render_claim_markdown
    if route == 'edge':
        original = curator.is_claim_protected
        path = graph.store.claim_path('A')
        def check(node, watermarks):
            result = original(node, watermarks)
            path.write_text(path.read_text().replace('Original', 'Human correction'))
            return result
        monkeypatch.setattr(curator, 'is_claim_protected', check)
        delta = CurationDelta(new_edges=[{'source': 'A', 'target': 'B', 'kind': 'cites'}])
    elif route == 'remove_edge':
        graph.add_edge(KnowledgeEdge(source='A', target='B', kind='cites'))
        original = curator.is_claim_protected
        path = graph.store.claim_path('A')
        def check(node, watermarks):
            result = original(node, watermarks)
            path.write_text(path.read_text().replace('Original', 'Human correction'))
            return result
        monkeypatch.setattr(curator, 'is_claim_protected', check)
        delta = CurationDelta(new_edges=[{'source': 'A', 'target': 'B', 'kind': 'cites', 'remove': True}])
    else:
        original = curator._validate_artifacts_for_claim
        path = graph.store.claim_path('C')
        def artifacts(*args, **kwargs):
            path.write_text(render_claim_markdown(ClaimNode(id='C', title='Human', statement='Human correction'), []))
            return original(*args, **kwargs)
        monkeypatch.setattr(curator, '_validate_artifacts_for_claim', artifacts)
        delta = CurationDelta(new_claims=[ClaimProposalDelta(id='C', title='New', statement='Distinct new content')])
    with pytest.raises(ValueError, match='changed|conflict'):
        apply_curation_delta(graph.project_root, delta, engine=graph)
    assert 'Human correction' in path.read_text()


def test_curator_sibling_late_edit_survives_earlier_claim_update(graph, monkeypatch):
    import lemmata_kg.curator as curator
    b_saved = graph.upsert_node(ClaimNode(id='B', title='B', statement='Initial B', curated_by='curator'))
    update_curator_watermarks(graph.project_root, updates={'B': b_saved.semantic_sha256()}, create_if_missing=True)
    path_b = graph.store.claim_path('B')
    original_upsert = graph.upsert_node
    injected = False

    def upsert_with_sibling_edit(node, *args, **kwargs):
        nonlocal injected
        res = original_upsert(node, *args, **kwargs)
        if node.id == 'A' and not injected:
            injected = True
            path_b.write_text(path_b.read_text().replace('Initial B', 'Human B correction'))
        return res

    monkeypatch.setattr(graph, 'upsert_node', upsert_with_sibling_edit)
    delta = CurationDelta(
        update_claims=[
            ClaimProposalDelta(id='A', title='A', statement='Curator A update'),
            ClaimProposalDelta(id='B', title='B', statement='Curator B overwrite attempt'),
        ]
    )
    with pytest.raises(ValueError, match='changed|conflict'):
        apply_curation_delta(graph.project_root, delta, engine=graph)
    assert 'Human B correction' in path_b.read_text()
    # Earlier committed claim A still had its watermark synced on disk
    st, _ = curator.load_curator_state(graph.project_root / curator.DEFAULT_STATE_REL)
    assert st.curator_last_semantic_sha256.get('A') == graph.get_node('A').semantic_sha256()


def test_structural_proposal_new_neighbor_during_simulation(graph, monkeypatch):
    from lemmata_kg.markdown_store import render_claim_markdown
    proposal = graph.propose_refactor('Delete', 'Reviewed deletion', [{'op': 'delete_node', 'id': 'A'}])
    original = graph._simulate_operations
    def simulate(*args, **kwargs):
        result = original(*args, **kwargs)
        graph.store.claim_path('C').write_text(render_claim_markdown(ClaimNode(id='C', title='New neighbor'), [
            KnowledgeEdge(source='C', target='A', kind='cites')]))
        return result
    monkeypatch.setattr(graph, '_simulate_operations', simulate)
    with pytest.raises(ValueError, match='changed|stale|conflict'):
        graph.apply_proposal(proposal.proposal_id)
    assert graph.store.read_claim('A') is not None
    assert graph.load_proposal(proposal.proposal_id) is not None


def test_curator_cooperating_writer_waits_for_ownership_operation(graph, monkeypatch):
    import contextlib

    import lemmata_kg.curator as curator
    original = curator.is_claim_protected
    human = graph.get_node('A').model_copy(update={'statement': 'Human correction', 'user_locked': True})
    other = KnowledgeGraphEngine(graph.project_root)
    futures = []
    with ThreadPoolExecutor(max_workers=1) as pool:
        def check(node, watermarks):
            result = original(node, watermarks)
            if not futures:
                future = pool.submit(other.upsert_node, human, actor='human', auto_propagate=False)
                futures.append(future)
                with contextlib.suppress(TimeoutError):
                    future.result(timeout=0.1)
            return result
        monkeypatch.setattr(curator, 'is_claim_protected', check)
        apply_curation_delta(graph.project_root, CurationDelta(update_claims=[
            ClaimProposalDelta(id='A', title='A', statement='Curator update')]), engine=graph)
        futures[0].result(timeout=5)
    assert other.get_node('A').statement == 'Human correction'
    assert other.get_node('A').user_locked


def test_curator_repeated_update_and_edges_keep_intended_basis(graph):
    report = apply_curation_delta(graph.project_root, CurationDelta(update_claims=[
        ClaimProposalDelta(id='A', statement='First update'),
        ClaimProposalDelta(id='A', statement='Second update'),
    ], new_edges=[{'source': 'A', 'target': 'B', 'kind': 'cites'},
                  {'source': 'A', 'target': 'B', 'kind': 'supports'}]), engine=graph)
    assert report.updated_claims == ['A', 'A']
    assert report.created_edges == 2
    assert graph.get_node('A').statement == 'Second update'


@pytest.mark.parametrize('operation', ['conventions', 'logic'])
def test_drift_sweep_keeps_snapshot_inside_writer_boundary(graph, monkeypatch, operation):
    from lemmata_core import ArtifactRef
    seeded = graph.get_node('A').model_copy(update={
        'conventions_sha256': 'old-conventions',
        'artifacts': [ArtifactRef(file='solver.py', logic_hash='old-logic')],
    })
    graph.upsert_node(seeded, actor='human')
    human = graph.get_node('A').model_copy(update={'statement': 'Human correction', 'user_locked': True})
    other = KnowledgeGraphEngine(graph.project_root)
    original = graph._load_graph_snapshot
    futures = []
    with ThreadPoolExecutor(max_workers=1) as pool:
        def snapshot():
            result = original()
            if not futures:
                future = pool.submit(other.upsert_node, human, actor='human', auto_propagate=False)
                futures.append(future)
                with contextlib.suppress(TimeoutError):
                    future.result(timeout=0.1)
            return result
        monkeypatch.setattr(graph, '_load_graph_snapshot', snapshot)
        if operation == 'conventions':
            graph.flag_conventions_change('new-conventions')
        else:
            graph.flag_logic_hash_change('old-logic', 'new-logic')
        futures[0].result(timeout=5)
    assert other.get_node('A').statement == 'Human correction'
    assert other.get_node('A').user_locked


def test_stage_a_receipt_revalidation_serializes_human_writer(graph, monkeypatch):
    from lemmata_core import (
        ArtifactRef,
        ConventionLock,
        EpistemicStatus,
        VerificationContract,
        save_conventions,
    )
    from lemmata_kg.curator import run_stage_a
    from lemmata_verify import PhysicsVerificationGate
    root = graph.project_root
    save_conventions(ConventionLock(hbar='1', frequency_unit='GHz'), root / 'lemmata/conventions.yaml')
    source = root / 'solver.py'
    source.write_text('x = 0.5\n')
    receipt = PhysicsVerificationGate(root).verify_contract(
        VerificationContract(contract_id='c', title='C'), metrics={'x': 0.5}, source_files=[source])
    assert receipt.has_non_vacuous_pass()
    graph.upsert_node(graph.get_node('A').model_copy(update={
        'status': EpistemicStatus.ACCEPTED,
        'artifacts': [ArtifactRef(file=f'.lemmata/receipts/{receipt.receipt_id}.json', role='verification_receipt')],
    }), actor='human')
    human = graph.get_node('A').model_copy(update={'statement': 'Human correction', 'user_locked': True})
    source.write_text('x = 0.6\n')
    other = KnowledgeGraphEngine(root)
    original = graph.list_nodes
    futures = []
    with ThreadPoolExecutor(max_workers=1) as pool:
        def nodes(*args, **kwargs):
            result = original(*args, **kwargs)
            if not futures:
                future = pool.submit(other.upsert_node, human, actor='human', auto_propagate=False)
                futures.append(future)
                with contextlib.suppress(TimeoutError):
                    future.result(timeout=0.1)
            return result
        monkeypatch.setattr(graph, 'list_nodes', nodes)
        run_stage_a(root, engine=graph)
        futures[0].result(timeout=5)
    assert other.get_node('A').statement == 'Human correction'
    assert other.get_node('A').user_locked
