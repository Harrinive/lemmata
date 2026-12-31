import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { groupActiveWorkByClaim } from '../webview/src/activeWork';
import type { WorkActivityItem } from '../webview/src/types';

function makeWork(overrides: Partial<WorkActivityItem>): WorkActivityItem {
  return {
    id: 'work-1',
    kind: 'compute',
    role: 'sweep',
    state: 'running',
    claim_ids: ['A-01'],
    title: 'baseline_sweep',
    source: 'local_run',
    ...overrides,
  };
}

describe('groupActiveWorkByClaim', () => {
  it('displays running and queued compute sweeps linked to accepted claims', () => {
    const statusById = new Map<string, string>([
      ['A-01', 'accepted'],
      ['A-02', 'accepted'],
    ]);
    const runningSweep = makeWork({
      id: 'run:r1',
      kind: 'compute',
      role: 'sweep',
      state: 'running',
      claim_ids: ['A-01'],
    });
    const queuedSlurm = makeWork({
      id: 'slurm:j1',
      kind: 'compute',
      role: 'sweep',
      state: 'queued',
      claim_ids: ['A-02'],
      source: 'slurm',
    });

    const grouped = groupActiveWorkByClaim([runningSweep, queuedSlurm], statusById);
    assert.deepEqual(
      grouped.get('A-01')?.map((w) => w.id),
      ['run:r1'],
    );
    assert.deepEqual(
      grouped.get('A-02')?.map((w) => w.id),
      ['slurm:j1'],
    );
  });

  it('keeps non-verify agent chats hidden on accepted claims while keeping verify sessions visible', () => {
    const statusById = new Map<string, string>([
      ['A-01', 'accepted'],
      ['W-01', 'working'],
    ]);
    const discussChat = makeWork({
      id: 'sess-discuss',
      kind: 'agent',
      role: 'discuss',
      state: 'running',
      claim_ids: ['A-01', 'W-01'],
      source: 'acpira',
    });
    const verifyChat = makeWork({
      id: 'sess-verify',
      kind: 'agent',
      role: 'verify',
      state: 'running',
      claim_ids: ['A-01'],
      source: 'acpira',
    });

    const grouped = groupActiveWorkByClaim([discussChat, verifyChat], statusById);
    assert.deepEqual(
      grouped.get('A-01')?.map((w) => w.id),
      ['sess-verify'],
    );
    assert.deepEqual(
      grouped.get('W-01')?.map((w) => w.id),
      ['sess-discuss'],
    );
  });

  it('omits done and failed items regardless of claim status', () => {
    const statusById = new Map<string, string>([['W-01', 'working']]);
    const doneRun = makeWork({ id: 'run:done', state: 'done', claim_ids: ['W-01'] });
    const failedRun = makeWork({ id: 'run:fail', state: 'failed', claim_ids: ['W-01'] });

    const grouped = groupActiveWorkByClaim([doneRun, failedRun], statusById);
    assert.equal(grouped.size, 0);
  });

  it('normalizes status case, deduplicates claim IDs, and keeps waiting_input visible on accepted claims', () => {
    const statusById = new Map<string, string>([['A-01', 'Accepted']]);
    const runningChat = makeWork({
      id: 'sess-chat',
      kind: 'agent',
      role: 'discuss',
      state: 'running',
      claim_ids: ['A-01'],
      source: 'acpira',
    });
    const waitingChat = makeWork({
      id: 'sess-wait',
      kind: 'agent',
      role: 'discuss',
      state: 'waiting_input',
      claim_ids: ['A-01', ' A-01 ', ''],
      source: 'acpira',
    });
    const dupSweep = makeWork({
      id: 'run:dup',
      kind: 'compute',
      role: 'sweep',
      state: 'running',
      claim_ids: ['A-01', 'A-01'],
    });

    const grouped = groupActiveWorkByClaim([runningChat, waitingChat, dupSweep], statusById);
    assert.deepEqual(
      grouped.get('A-01')?.map((w) => w.id),
      ['sess-wait', 'run:dup'],
    );
    assert.equal(grouped.size, 1);
  });
});
