"""Terminal supervisor checks without native host hook installation."""
import tempfile
from pathlib import Path

import pytest
from lemmata_core import (
    AgentInvocationResult,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ConventionLock,
    LoopConfig,
    save_conventions,
)
from lemmata_core.backtracks import BacktrackEntry, append_backtrack
from lemmata_kg import KnowledgeGraphEngine, run_single_cycle


@pytest.fixture
def workspace(tmp_path):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    save_conventions(ConventionLock(hbar='1'), tmp_path / 'conventions.yaml')
    (tmp_path / 'solver.py').write_text('# ASSERT_CONVENTION(hbar == 1)\n')
    KnowledgeGraphEngine(tmp_path).upsert_node(ClaimNode(id='Q', kind=ClaimKind.QUESTION,
        title='Rotational splitting', statement='Explain rotational splitting.', artifacts=[ArtifactRef(file='solver.py')]))
    append_backtrack(tmp_path / 'knowledge/BACKTRACKS.md', BacktrackEntry(id='BT', title='Rotational attempt',
        hypothesis='Rotational splitting.', reason_ruled_out='Wrong sign in the previous expansion.'))
    return tmp_path


def cfg():
    return LoopConfig(target_id='Q', max_wall_seconds=10, cycle_timeout_seconds=5)


def test_terminal_preflight_is_structured_context_without_host_hooks(workspace):
    def worker(argv, *args):
        prompt = argv[2]
        assert 'Terminal preflight' in prompt
        assert 'Wrong sign in the previous expansion.' in prompt
        assert '"hbar": "1"' in prompt
        return AgentInvocationResult(0, 'Bounded local probe.', '', 0)
    assert run_single_cycle(workspace, cfg(), runner=worker).failure_reason is None


@pytest.mark.parametrize('file,text', [('solver.py', '# ASSERT_CONVENTION(hbar == 2)\n'),
                                      ('new_solver.py', '# ASSERT_CONVENTION(hbar == 2)\n'),
                                      ('summary.json', '{"gap": NaN}')])
def test_terminal_postcheck_reports_changed_file_without_claiming_rollback(workspace, file, text):
    def worker(*args):
        (workspace / file).write_text(text)
        return AgentInvocationResult(0, 'Completed.', '', 0)
    outcome = run_single_cycle(workspace, cfg(), runner=worker)
    assert outcome.failure_reason == 'postcheck_failed'
    assert outcome.brief_path is None
    assert file in outcome.worker_summary
    assert (workspace / file).read_text() == text


def test_preflight_warning_can_be_repaired_in_cycle(workspace):
    (workspace / 'solver.py').write_text('# ASSERT_CONVENTION(hbar == 2)\n')
    def worker(argv, *args):
        assert 'Convention drift' in argv[2]
        (workspace / 'solver.py').write_text('# ASSERT_CONVENTION(hbar == 1)\n')
        return AgentInvocationResult(0, 'Repaired sign.', '', 0)
    outcome = run_single_cycle(workspace, cfg(), runner=worker)
    assert outcome.failure_reason is None
    assert outcome.brief_path


def test_clean_terminal_probe_control(workspace):
    outcome = run_single_cycle(workspace, cfg(), runner=lambda *a: AgentInvocationResult(0, 'Clean probe.', '', 0))
    assert outcome.failure_reason is None
    assert outcome.brief_path
