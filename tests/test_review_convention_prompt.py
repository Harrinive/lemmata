"""Capture the actual offline reviewer prompt; never approve a scientific claim."""
import json

import pytest
from lemmata_core import (
    AgentInvocationResult,
    ArtifactRef,
    ClaimNode,
    ConventionLock,
    LoopConfig,
    VerificationContract,
    save_conventions,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_kg.loop import run_independent_verifier
from lemmata_verify import PhysicsVerificationGate


@pytest.mark.parametrize('filename', ['lemmata/conventions.yaml', 'custom-contract.yaml'])
@pytest.mark.parametrize('long', [False, True])
def test_review_authorizes_exact_conventions_and_discloses_excerpt(tmp_path, filename, long):
    conv = tmp_path / filename
    save_conventions(ConventionLock(hbar='1', frequency_unit='MHz', custom={'scope_marker': 'tail_value'}), conv)
    if long:
        conv.write_text('# Local context\n' * 400 + conv.read_text())
    receipt = PhysicsVerificationGate(tmp_path).verify_contract(
        VerificationContract(contract_id='scope', title='Scope', conventions_file=filename),
        metrics={'gap': 0.5}, run_id='r')
    assert receipt.has_non_vacuous_pass()
    node = ClaimNode(id='N', title='Gap', kind='numeric', statement='Gap = 0.5 MHz',
        artifacts=[ArtifactRef(file=f'.lemmata/receipts/{receipt.receipt_id}.json', run_id='r', role='verification_receipt')])
    prompts = []
    def runner(argv, *args):
        prompts.append(argv[argv.index('-p') + 1])
        return AgentInvocationResult(0, json.dumps({'verdict': 'needs_revision', 'rationale': 'Capture only.', 'missing_checks': ['Full evidence read']}), '', 0)
    result = run_independent_verifier(tmp_path, node, config=LoopConfig(backend='claude', cycle_timeout_seconds=10), verifier_runner=runner)
    assert result.verdict == 'needs_revision'
    prompt = prompts[0]
    assert str(conv) in prompt
    assert 'conventions_file' in prompt
    assert str(conv) in KnowledgeGraphEngine(tmp_path).review_evidence_snapshot(node)
    assert len(prompt.encode()) < 65536
    if long:
        assert 'context_omissions' in prompt.split('Claim under review:')[0]
        assert 'truncated' in prompt and 'Read the full' in prompt
    else:
        assert 'tail_value' in prompt
