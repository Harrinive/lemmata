"""Overall context envelopes disclose omissions and retain decision witnesses."""
import json
import tempfile
from pathlib import Path

from lemmata_core import (
    AgentInvocationResult,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    EdgeKind,
    KnowledgeEdge,
    LoopConfig,
)
from lemmata_kg import KnowledgeGraphEngine, build_context_packet, run_single_cycle
from lemmata_kg.loop import run_independent_verifier


def seed(root):
    assert root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    (root / 'proof.txt').write_text('Local evidence.')
    eng = KnowledgeGraphEngine(root)
    eng.upsert_node(ClaimNode(id='Q', kind=ClaimKind.QUESTION, title='Question', statement='q'*120000))
    for i in range(45):
        eng.upsert_node(ClaimNode(id=f'P{i:02}', kind=ClaimKind.ANALYTIC, title=f'Proposal {i}',
            statement='a'*3000, artifacts=[ArtifactRef(file='proof.txt')]),
            edges=[KnowledgeEdge(source=f'P{i:02}', target='Q', kind=EdgeKind.SUPPORTS)])
    return eng


def test_context_packet_has_overall_bound_and_discloses_omissions(tmp_path):
    seed(tmp_path)
    packet = build_context_packet(tmp_path, target_id='Q')
    assert len(packet.model_dump_json().encode()) <= 32768
    assert packet.context_omissions
    assert packet.cone_nodes[0]['id'] == 'Q'
    assert packet.selection_witnesses
    assert packet.node_hashes['Q'] == KnowledgeGraphEngine(tmp_path).get_node('Q').semantic_sha256()
    for witness in packet.selection_witnesses:
        assert any(n['id'] == witness['claim_id'] for n in packet.cone_nodes)


def test_worker_entire_prompt_and_system_context_are_bounded(tmp_path):
    seed(tmp_path)
    def worker(argv, *args):
        combined = argv[2] + argv[argv.index('--append-system-prompt') + 1]
        assert len(combined.encode()) <= 65536
        assert 'omitt' in combined.lower()
        assert 'Q' in combined and 'selection_witnesses' in combined
        return AgentInvocationResult(0, 'Bounded context read.', '', 0)
    result = run_single_cycle(tmp_path, LoopConfig(target_id='Q', max_wall_seconds=20, cycle_timeout_seconds=10),
                              runner=worker, system_context='s'*120000)
    assert result.failure_reason is None


def test_verifier_large_statement_preserves_parseable_scoped_payload(tmp_path):
    eng = seed(tmp_path)
    def reviewer(argv, *args):
        prompt = argv[2]
        assert len(prompt.encode()) <= 65536
        payload = json.loads(prompt.split('```json\n')[1].split('\n```')[0])
        assert payload['claim_id'] == 'P00'
        assert payload['artifacts'][0]['file'] == 'proof.txt'
        assert 'omitt' in prompt.lower()
        return AgentInvocationResult(0, '{"verdict":"verified","rationale":"supported","missing_checks":[]}', '', 0)
    node = eng.get_node('P00').model_copy(update={'statement':'v'*120000})
    result = run_independent_verifier(tmp_path, node, config=LoopConfig(cycle_timeout_seconds=10), verifier_runner=reviewer)
    assert result.verdict == 'verified'
