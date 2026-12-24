"""Audit regressions using disposable workspaces and genuine cleanup approvals."""
import json
import sqlite3

import pytest
from lemmata_gc import ReferenceAwareSweeper


@pytest.mark.parametrize('change', ['manuscript', 'claim', 'pin', 'lease', 'replacement'])
def test_cleanup_revalidates_before_any_move(tmp_path, change):
    first, second = tmp_path / 'first.txt', tmp_path / 'second.png'
    first.write_text('first')
    second.write_text('old')
    sweeper = ReferenceAwareSweeper(tmp_path)
    plan = sweeper.plan_cleanup([first, second], protect_gitignored_binaries=True)
    (tmp_path / '.research').mkdir()
    if change == 'manuscript':
        (tmp_path / 'paper.tex').write_text(r'\includegraphics{second.png}')
    elif change == 'claim':
        claims = tmp_path / 'knowledge' / 'claims'
        claims.mkdir(parents=True)
        (claims / 'C-1.md').write_text('---\nid: C-1\nstatus: verified\nartifacts:\n  - file: second.png\n---\n')
    elif change == 'pin':
        (tmp_path / '.research/pins.json').write_text(json.dumps(['second.png']))
    elif change == 'lease':
        (tmp_path / '.research/cluster_leases.json').write_text(json.dumps([{'job_id': '42', 'state': 'running', 'path': 'second.png'}]))
    else:
        second.unlink()
        second.write_text('new')
    with pytest.raises(ValueError, match='changed|stale'):
        sweeper.execute_cleanup(plan, plan.plan_token)
    assert first.read_text() == 'first'
    assert second.exists()
    assert sweeper.list_trash() == []


@pytest.mark.parametrize('backend', ['jsonl', 'sqlite'])
@pytest.mark.parametrize('pinned', [True, False])
@pytest.mark.parametrize('ref', ['outputs/data.csv', 'outputs/data.csv#column', 'outputs/data.h5#/values'])
def test_cleanup_pinned_data_files(tmp_path, backend, pinned, ref):
    target = tmp_path / ref.partition('#')[0]
    target.parent.mkdir()
    target.write_text('values')
    card = {'run_id': 'run-1', 'pinned': pinned, 'data_files': [ref]}
    if backend == 'jsonl':
        (tmp_path / 'runs').mkdir()
        (tmp_path / 'runs/runs.jsonl').write_text(json.dumps(card) + '\n')
    else:
        (tmp_path / '.research').mkdir()
        with sqlite3.connect(tmp_path / '.research/runs.sqlite') as conn:
            conn.execute('CREATE TABLE runs (run_id TEXT, pinned INTEGER, card_json TEXT)')
            conn.execute('INSERT INTO runs VALUES (?, ?, ?)', ('run-1', pinned, json.dumps(card)))
    sweeper = ReferenceAwareSweeper(tmp_path)
    for candidate in [target, target.parent]:
        plan = sweeper.plan_cleanup([candidate])
        assert bool(plan.blocked) is pinned


def test_cleanup_unchanged_approval_control(tmp_path):
    target = tmp_path / 'scratch.txt'
    target.write_text('scratch')
    sweeper = ReferenceAwareSweeper(tmp_path)
    plan = sweeper.plan_cleanup([target], protect_gitignored_binaries=True)
    record, = sweeper.execute_cleanup(plan, plan.plan_token)
    assert not target.exists()
    assert sweeper.restore_trash(record.trash_id).read_text() == 'scratch'

@pytest.mark.parametrize('marker', ['pending_revert.json', 'pending_batch.json'])
def test_cleanup_refuses_unresolved_knowledge_transaction(tmp_path, marker):
    target = tmp_path / 'scratch.txt'
    target.write_text('scratch')
    sweeper = ReferenceAwareSweeper(tmp_path)
    plan = sweeper.plan_cleanup([target])
    (tmp_path / '.research').mkdir()
    (tmp_path / '.research' / marker).write_text('{}')
    with pytest.raises(ValueError, match='knowledge.*pending|pending.*knowledge'):
        sweeper.execute_cleanup(plan, plan.plan_token)
    assert target.read_text() == 'scratch'

@pytest.mark.parametrize('exit_code', [0, 23])
def test_selective_pull_stages_and_reports_only_received_files(tmp_path, exit_code):
    from lemmata_core.runs import ArtifactManifest
    from lemmata_hpc.adapter import CommandResult, SrunxHpcAdapter
    target = tmp_path / 'outputs'
    target.mkdir()
    (target / 'metrics.json').write_text('old')
    (target / 'notes.txt').write_text('researcher note')
    def receiver(argv, timeout):
        dest = __import__('pathlib').Path(argv[-1])
        dest.mkdir(parents=True, exist_ok=True)
        (dest / 'metrics.json').write_text('new')
        return CommandResult(returncode=exit_code, stderr='partial' if exit_code else '')
    adapter = SrunxHpcAdapter(tmp_path, runner=receiver)
    manifest = ArtifactManifest(job_id='42', run_id='run-42', remote_dir='/scratch/job42', local_target_dir=str(target))
    result = adapter.execute_selective_pull(manifest)
    assert (target / 'notes.txt').read_text() == 'researcher note'
    assert (target / 'metrics.json').read_text() == ('old' if exit_code else 'new')
    assert result['pulled_files'] == ([] if exit_code else ['metrics.json'])
    assert set(result['checksums']) == (set() if exit_code else {'metrics.json'})
    if not exit_code:
        adapter = SrunxHpcAdapter(tmp_path, runner=lambda argv, timeout: CommandResult(returncode=0))
        result = adapter.execute_selective_pull(manifest)
        assert result['pulled_files'] == []
        assert result['bytes_pulled'] == 0
        assert result['checksums'] == {}

def test_pull_receipt_excludes_previous_manifest_checksums(tmp_path):
    from lemmata_core.runs import ArtifactManifest
    from lemmata_hpc.adapter import CommandResult, SrunxHpcAdapter
    adapter = SrunxHpcAdapter(tmp_path, runner=lambda argv, timeout: CommandResult(returncode=0))
    manifest = ArtifactManifest(job_id='42', run_id='run-42', remote_dir='/scratch/job42', local_target_dir=str(tmp_path / 'outputs'), recorded_checksums={'old.json': 'old'})
    assert adapter.execute_selective_pull(manifest)['checksums'] == {}


def test_pull_publication_failure_restores_previous_files(tmp_path, monkeypatch):
    from pathlib import Path

    import lemmata_hpc.adapter as module
    from lemmata_core.runs import ArtifactManifest
    target = tmp_path / 'outputs'
    target.mkdir()
    for name in ['a.json', 'b.json']:
        (target / name).write_text('old')
    def receiver(argv, timeout):
        for name in ['a.json', 'b.json']:
            (Path(argv[-1]) / name).write_text('new')
        return module.CommandResult(returncode=0)
    original_replace = module.os.replace
    def fail_second(src, dst):
        if Path(dst) == target / 'b.json' and Path(src).parent.name.startswith('.lemmata-pull-'):
            raise OSError('simulated publication failure')
        return original_replace(src, dst)
    monkeypatch.setattr(module.os, 'replace', fail_second)
    manifest = ArtifactManifest(job_id='42', run_id='run-42', remote_dir='/scratch/job42', local_target_dir=str(target))
    with pytest.raises(OSError, match='simulated'):
        module.SrunxHpcAdapter(tmp_path, runner=receiver).execute_selective_pull(manifest)
    assert {p.name: p.read_text() for p in target.iterdir()} == {'a.json': 'old', 'b.json': 'old'}
