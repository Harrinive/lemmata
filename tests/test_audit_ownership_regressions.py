from pathlib import Path

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_kg import KnowledgeGraphEngine


def record(root, statement):
    server = build_workbench_mcp_server(root)
    return server._tool_manager._tools['record_claim'].fn(
        claim_id='C-A', title='Draft', statement=statement, workspace=str(root)
    )


@pytest.mark.parametrize('human_edit', [False, True])
def test_delete_undo_preserves_prior_ownership(tmp_path: Path, human_edit: bool):
    record(tmp_path, 'Original draft.')
    engine = KnowledgeGraphEngine(tmp_path)
    if human_edit:
        path = engine.store.claim_path('C-A')
        path.write_text(path.read_text().replace('Original draft.', 'Human correction.'))
    engine.delete_claim('C-A', actor='researcher')
    change = engine.list_change_history(limit=1)['changes'][0]['change_id']
    engine.revert_change(change)
    result = record(tmp_path, 'Agent replacement.')
    assert bool(result.get('routed_to_proposal')) is human_edit
    assert engine.store.read_claim('C-A')[0].statement == (
        'Human correction.' if human_edit else 'Agent replacement.'
    )
