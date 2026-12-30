import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  ACPIRA_BRIDGE_PROTOCOL_VERSION,
  AcpiraRelayController,
  CROSSCHECK_TIMEOUT_MS,
  FOCUS_TIMEOUT_MS,
  INSTALL_EXTENSION_COMMAND,
  MISSING_COMPANION_REASON,
  QUOTE_TIMEOUT_MS,
  isAcpiraRelayMethod,
  isCompanionCommandNotFoundError,
  isRpcMethodNotFoundError,
  type AcpiraRelayHost,
  type BridgeRelayRequest,
  type PythonRpcCaller,
} from './acpiraRelay';

interface MockCall {
  method: string;
  params: Record<string, unknown>;
}

interface MockHint {
  message: string;
  copyActionLabel: string;
  commandText: string;
}

function createHarness(options: {
  remoteName?: string;
  onPythonCall?: (method: string, params: Record<string, unknown>) => Promise<unknown> | unknown;
  onBridgeRequest?: (workspacePath: string, req: BridgeRelayRequest) => Promise<unknown> | unknown;
}) {
  const pythonCalls: MockCall[] = [];
  const bridgeRequests: Array<{ workspacePath: string; req: BridgeRelayRequest }> = [];
  const hints: MockHint[] = [];

  const bridge: PythonRpcCaller = {
    async call<T = unknown>(method: string, params: Record<string, unknown> = {}): Promise<T> {
      pythonCalls.push({ method, params });
      if (options.onPythonCall) {
        return (await options.onPythonCall(method, params)) as T;
      }
      return {} as T;
    },
  };

  const host: AcpiraRelayHost = {
    getRemoteName: () => options.remoteName,
    async executeBridgeRequest(workspacePath: string, req: BridgeRelayRequest): Promise<unknown> {
      bridgeRequests.push({ workspacePath, req });
      if (options.onBridgeRequest) {
        return await options.onBridgeRequest(workspacePath, req);
      }
      return undefined;
    },
    showMissingCompanionHint(message: string, copyActionLabel: string, commandText: string): void {
      hints.push({ message, copyActionLabel, commandText });
    },
  };

  const controller = new AcpiraRelayController(host);
  return { controller, bridge, pythonCalls, bridgeRequests, hints };
}

describe('acpiraRelay helpers', () => {
  it('recognizes only the four Acpira relay methods', () => {
    assert.equal(isAcpiraRelayMethod('acpira.quote'), true);
    assert.equal(isAcpiraRelayMethod('acpira.crosscheck'), true);
    assert.equal(isAcpiraRelayMethod('acpira.verify'), true);
    assert.equal(isAcpiraRelayMethod('acpira.focus'), true);
    assert.equal(isAcpiraRelayMethod('acpira.prepare_quote'), false);
    assert.equal(isAcpiraRelayMethod('kg.graph'), false);
  });

  it('classifies RPC and companion command-not-found errors accurately', () => {
    assert.equal(
      isRpcMethodNotFoundError(new Error('Unknown RPC method: acpira.prepare_quote')),
      true,
    );
    assert.equal(isRpcMethodNotFoundError(new Error('Method not found')), true);
    assert.equal(isRpcMethodNotFoundError(new Error('Missing text')), false);

    assert.equal(
      isCompanionCommandNotFoundError(
        new Error("command '_lemmata.acpiraBridge.request' not found"),
      ),
      true,
    );
    assert.equal(isCompanionCommandNotFoundError(new Error('Command not registered')), true);
    assert.equal(isCompanionCommandNotFoundError(new Error('Workspace is not trusted')), false);
  });
});

describe('AcpiraRelayController — local mode', () => {
  it('calls Python bridge directly for acpira.quote with require_session: true', async () => {
    const { controller, bridge, pythonCalls, bridgeRequests, hints } = createHarness({
      remoteName: undefined,
      onPythonCall: () => ({ delivered: true, via: 'acpira', session: 'local-sess-1' }),
    });

    const res = await controller.handle(
      'acpira.quote',
      { text: '(Parity [C-01])', claim_ids: ['C-01'], quote: { kind: 'claim', id: 'C-01' } },
      '/work/local-project',
      bridge,
    );

    assert.deepEqual(res, { delivered: true, via: 'acpira', session: 'local-sess-1' });
    assert.equal(bridgeRequests.length, 0);
    assert.equal(hints.length, 0);
    assert.deepEqual(pythonCalls, [
      {
        method: 'acpira.quote',
        params: {
          text: '(Parity [C-01])',
          claim_ids: ['C-01'],
          quote: { kind: 'claim', id: 'C-01' },
          require_session: true,
        },
      },
    ]);
  });

  it('calls Python bridge directly for crosscheck, verify, and focus without companion', async () => {
    const { controller, bridge, pythonCalls, bridgeRequests } = createHarness({
      remoteName: '',
      onPythonCall: (method) => ({ delivered: true, via: 'acpira', method }),
    });

    await controller.handle(
      'acpira.crosscheck',
      { prompt: 'Check C-01', claim_id: 'C-01' },
      '/work/local-project',
      bridge,
    );
    await controller.handle(
      'acpira.verify',
      { prompt: 'Verify C-02', claim_id: 'C-02' },
      '/work/local-project',
      bridge,
    );
    await controller.handle('acpira.focus', { session_id: 'sess-7' }, '/work/local-project', bridge);

    assert.equal(bridgeRequests.length, 0);
    assert.deepEqual(pythonCalls, [
      { method: 'acpira.crosscheck', params: { prompt: 'Check C-01', claim_id: 'C-01' } },
      { method: 'acpira.verify', params: { prompt: 'Verify C-02', claim_id: 'C-02' } },
      { method: 'acpira.focus', params: { session_id: 'sess-7' } },
    ]);
  });
});

describe('AcpiraRelayController — remote mode', () => {
  it('prepares portable drafts on remote Python and relays /quote with require_session: true', async () => {
    const preparedDrafts = [
      {
        kind: 'text',
        name: 'C-01',
        text: '[C-01] Half-flux parity',
        context: { sourceId: 'plugin:lemmata:claims', uri: 'lemmata/claims/C-01.md' },
      },
    ];
    const { controller, bridge, pythonCalls, bridgeRequests, hints } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_quote') {
          return {
            text: '(Half-flux parity [C-01])',
            claim_ids: ['C-01'],
            quote: { kind: 'claim', id: 'C-01' },
            drafts: preparedDrafts,
          };
        }
        throw new Error(`unexpected python method: ${method}`);
      },
      onBridgeRequest: () => ({ delivered: true, via: 'acpira', session: 'remote-sess-1' }),
    });

    const res = await controller.handle(
      'acpira.quote',
      { text: '(Half-flux parity [C-01])', claim_ids: ['C-01'], quote: { kind: 'claim', id: 'C-01' } },
      '/srv/projects/fluxonium-tree',
      bridge,
    );

    assert.deepEqual(res, { delivered: true, via: 'acpira', session: 'remote-sess-1' });
    assert.equal(hints.length, 0);
    assert.deepEqual(pythonCalls, [
      {
        method: 'acpira.prepare_quote',
        params: {
          text: '(Half-flux parity [C-01])',
          claim_ids: ['C-01'],
          quote: { kind: 'claim', id: 'C-01' },
        },
      },
    ]);
    assert.deepEqual(bridgeRequests, [
      {
        workspacePath: '/srv/projects/fluxonium-tree',
        req: {
          protocolVersion: ACPIRA_BRIDGE_PROTOCOL_VERSION,
          endpoint: '/quote',
          remoteName: 'ssh-remote',
          workspacePath: '/srv/projects/fluxonium-tree',
          payload: {
            text: '(Half-flux parity [C-01])',
            claim_ids: ['C-01'],
            quote: { kind: 'claim', id: 'C-01' },
            drafts: preparedDrafts,
            require_session: true,
          },
          timeoutMs: QUOTE_TIMEOUT_MS,
        },
      },
    ]);
  });

  it('gracefully falls back to raw params when remote CLI lacks acpira.prepare_quote', async () => {
    const { controller, bridge, pythonCalls, bridgeRequests } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_quote') {
          throw new Error('Unknown RPC method: acpira.prepare_quote');
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => ({ delivered: true, via: 'acpira', session: 'remote-sess-2' }),
    });

    const res = await controller.handle(
      'acpira.quote',
      { text: 'Study "Flux sweep"', quote: { kind: 'study', study_id: 's1', title: 'Flux sweep' } },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(res, { delivered: true, via: 'acpira', session: 'remote-sess-2' });
    assert.equal(pythonCalls.length, 1);
    assert.equal(pythonCalls[0].method, 'acpira.prepare_quote');
    assert.deepEqual(bridgeRequests[0].req.payload, {
      text: 'Study "Flux sweep"',
      quote: { kind: 'study', study_id: 's1', title: 'Flux sweep' },
      require_session: true,
    });
  });

  it('relays /crosscheck and records remote activity when delivered with a session ID', async () => {
    const { controller, bridge, pythonCalls, bridgeRequests } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_crosscheck') {
          return {
            prompt: 'Cross-check claim [C-01]',
            claim_id: 'C-01',
            claim_ids: ['C-01'],
            claim_title: 'Half-flux parity splitting vanishes',
          };
        }
        if (method === 'acpira.record_remote_crosscheck') {
          return { recorded: true, session_id: 'sess-cc-9' };
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => ({
        delivered: true,
        via: 'acpira',
        session: ' sess-cc-9 ',
        claim_id: 'C-01',
        claim_ids: ['C-01'],
        opened: true,
      }),
    });

    const res = await controller.handle(
      'acpira.crosscheck',
      { prompt: 'Cross-check claim [C-01]', claim_id: 'C-01' },
      '/srv/projects/repo',
      bridge,
    );

    assert.equal((res as { delivered?: boolean }).delivered, true);
    assert.equal(bridgeRequests.length, 1);
    assert.deepEqual(bridgeRequests[0].req, {
      protocolVersion: ACPIRA_BRIDGE_PROTOCOL_VERSION,
      endpoint: '/crosscheck',
      remoteName: 'ssh-remote',
      workspacePath: '/srv/projects/repo',
      payload: {
        prompt: 'Cross-check claim [C-01]',
        claim_id: 'C-01',
        claim_ids: ['C-01'],
        claim_title: 'Half-flux parity splitting vanishes',
      },
      timeoutMs: CROSSCHECK_TIMEOUT_MS,
    });
    assert.deepEqual(pythonCalls, [
      {
        method: 'acpira.prepare_crosscheck',
        params: { prompt: 'Cross-check claim [C-01]', claim_id: 'C-01' },
      },
      {
        method: 'acpira.record_remote_crosscheck',
        params: {
          session_id: 'sess-cc-9',
          claim_id: 'C-01',
          claim_ids: ['C-01'],
          claim_title: 'Half-flux parity splitting vanishes',
        },
      },
    ]);
  });

  it('forwards claim_ids and claim_title without overriding title on multi-claim cross-checks', async () => {
    const { controller, bridge, pythonCalls } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_crosscheck') {
          return {
            prompt: 'Cross-check 2 claims',
            claim_id: 'C-01',
            claim_ids: ['C-01', 'C-02'],
            claim_title: 'Half-flux parity splitting vanishes',
          };
        }
        if (method === 'acpira.record_remote_crosscheck') {
          return { recorded: true, session_id: 'sess-cc-multi' };
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => ({
        delivered: true,
        via: 'acpira',
        session: 'sess-cc-multi',
        claim_id: 'C-01',
        claim_ids: ['C-01', 'C-02'],
        opened: true,
      }),
    });

    const res = await controller.handle(
      'acpira.crosscheck',
      { prompt: 'Cross-check 2 claims', claim_id: 'C-01', claim_ids: ['C-01', 'C-02'] },
      '/srv/projects/repo',
      bridge,
    );

    assert.equal((res as { delivered?: boolean }).delivered, true);
    assert.deepEqual(pythonCalls[1], {
      method: 'acpira.record_remote_crosscheck',
      params: {
        session_id: 'sess-cc-multi',
        claim_id: 'C-01',
        claim_ids: ['C-01', 'C-02'],
        claim_title: 'Half-flux parity splitting vanishes',
      },
    });
    assert.equal('title' in pythonCalls[1].params, false);
  });

  it('forwards explicit title override alongside claim_title when provided', async () => {
    const { controller, bridge, pythonCalls } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_crosscheck') {
          return {
            prompt: 'Revise claim [C-01]',
            claim_id: 'C-01',
            claim_ids: ['C-01'],
            claim_title: 'Half-flux parity splitting vanishes',
          };
        }
        if (method === 'acpira.record_remote_crosscheck') {
          return { recorded: true, session_id: 'sess-cc-override' };
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => ({
        delivered: true,
        via: 'acpira',
        session: 'sess-cc-override',
      }),
    });

    await controller.handle(
      'acpira.crosscheck',
      { prompt: 'Revise claim [C-01]', claim_id: 'C-01', title: 'Revise: Half-flux parity' },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(pythonCalls[1], {
      method: 'acpira.record_remote_crosscheck',
      params: {
        session_id: 'sess-cc-override',
        claim_id: 'C-01',
        claim_ids: ['C-01'],
        claim_title: 'Half-flux parity splitting vanishes',
        title: 'Revise: Half-flux parity',
      },
    });
  });

  it('routes acpira.verify through /crosscheck and swallows older-CLI errors on prepare/record', async () => {
    const { controller, bridge, pythonCalls, bridgeRequests } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_crosscheck') {
          throw new Error('Unknown RPC method: acpira.prepare_crosscheck');
        }
        if (method === 'acpira.record_remote_crosscheck') {
          throw new Error('Unknown RPC method: acpira.record_remote_crosscheck');
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => ({
        delivered: true,
        via: 'acpira',
        session: 'sess-old-cli',
      }),
    });

    const res = await controller.handle(
      'acpira.verify',
      { prompt: 'Verify C-03', claim_id: 'C-03', claim_ids: ['C-03'] },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(res, { delivered: true, via: 'acpira', session: 'sess-old-cli' });
    assert.equal(bridgeRequests[0].req.endpoint, '/crosscheck');
    assert.equal(bridgeRequests[0].req.timeoutMs, CROSSCHECK_TIMEOUT_MS);
    assert.deepEqual(
      pythonCalls.map((c) => c.method),
      ['acpira.prepare_crosscheck', 'acpira.record_remote_crosscheck'],
    );
  });

  it('does not call record_remote_crosscheck when crosscheck delivery fails', async () => {
    const { controller, bridge, pythonCalls } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_crosscheck') {
          return { prompt: 'Cross-check', claim_id: 'C-01', claim_ids: ['C-01'], claim_title: 'T' };
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => ({
        delivered: false,
        via: 'clipboard_fallback',
        reason: 'Bridge not running',
      }),
    });

    const res = await controller.handle(
      'acpira.crosscheck',
      { prompt: 'Cross-check', claim_id: 'C-01' },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(res, {
      delivered: false,
      via: 'clipboard_fallback',
      reason: 'Bridge not running',
    });
    assert.deepEqual(
      pythonCalls.map((c) => c.method),
      ['acpira.prepare_crosscheck'],
    );
  });

  it('relays acpira.focus directly without calling remote Python', async () => {
    const { controller, bridge, pythonCalls, bridgeRequests } = createHarness({
      remoteName: 'ssh-remote',
      onBridgeRequest: () => ({ delivered: true, via: 'acpira', session_id: 'sess-42' }),
    });

    const res = await controller.handle(
      'acpira.focus',
      { session_id: ' sess-42 ' },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(res, { delivered: true, via: 'acpira', session_id: 'sess-42' });
    assert.equal(pythonCalls.length, 0);
    assert.deepEqual(bridgeRequests, [
      {
        workspacePath: '/srv/projects/repo',
        req: {
          protocolVersion: ACPIRA_BRIDGE_PROTOCOL_VERSION,
          endpoint: '/focus',
          remoteName: 'ssh-remote',
          workspacePath: '/srv/projects/repo',
          payload: { session_id: 'sess-42' },
          timeoutMs: FOCUS_TIMEOUT_MS,
        },
      },
    ]);
  });

  it('falls back once to remote Python when companion is missing and preserves ssh -R delivery', async () => {
    const { controller, bridge, pythonCalls, hints } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_quote') {
          return { text: 'Quote', drafts: [] };
        }
        if (method === 'acpira.quote') {
          return { delivered: true, via: 'acpira', session: 'tunnel-sess' };
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => {
        throw new Error("command '_lemmata.acpiraBridge.request' not found");
      },
    });

    const res = await controller.handle(
      'acpira.quote',
      { text: 'Quote' },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(res, { delivered: true, via: 'acpira', session: 'tunnel-sess' });
    assert.equal(hints.length, 0);
    assert.deepEqual(pythonCalls, [
      { method: 'acpira.prepare_quote', params: { text: 'Quote' } },
      { method: 'acpira.quote', params: { text: 'Quote', require_session: true } },
    ]);
  });

  it('shows a one-time non-modal hint when companion is missing and remote fallback also fails', async () => {
    const { controller, bridge, hints } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_quote') {
          return { text: 'Quote', drafts: [] };
        }
        if (method === 'acpira.quote' || method === 'acpira.focus') {
          return { delivered: false, via: 'clipboard_fallback', reason: 'No local bridge' };
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => undefined,
    });

    const first = await controller.handle(
      'acpira.quote',
      { text: 'Quote 1' },
      '/srv/projects/repo',
      bridge,
    );
    const second = await controller.handle(
      'acpira.focus',
      { session_id: 'sess-9' },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(first, {
      delivered: false,
      via: 'clipboard_fallback',
      reason: MISSING_COMPANION_REASON,
    });
    assert.deepEqual(second, {
      delivered: false,
      via: 'unavailable',
      reason: MISSING_COMPANION_REASON,
    });
    assert.equal(hints.length, 1);
    assert.equal(hints[0].commandText, INSTALL_EXTENSION_COMMAND);
    assert.match(hints[0].message, /lemmata install-vscode-extension/);
  });

  it('returns clean fallback without missing-companion hint when installed companion throws non-missing error', async () => {
    const { controller, bridge, hints, pythonCalls } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_quote') {
          return { text: 'Quote', drafts: [] };
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => {
        throw new Error('Workspace is not trusted');
      },
    });

    const res = await controller.handle(
      'acpira.quote',
      { text: 'Quote' },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(res, {
      delivered: false,
      via: 'clipboard_fallback',
      reason: 'Workspace is not trusted',
    });
    assert.equal(hints.length, 0);
    assert.deepEqual(
      pythonCalls.map((c) => c.method),
      ['acpira.prepare_quote'],
    );
  });

  it('handles remote Python fallback errors cleanly when companion is missing', async () => {
    const { controller, bridge, hints } = createHarness({
      remoteName: 'ssh-remote',
      onPythonCall: (method) => {
        if (method === 'acpira.prepare_crosscheck') {
          return { prompt: 'Check C-01', claim_id: 'C-01' };
        }
        if (method === 'acpira.crosscheck') {
          throw new Error('Bridge connection failed');
        }
        throw new Error(`unexpected method: ${method}`);
      },
      onBridgeRequest: () => {
        throw new Error("command '_lemmata.acpiraBridge.request' not found");
      },
    });

    const res = await controller.handle(
      'acpira.crosscheck',
      { prompt: 'Check C-01', claim_id: 'C-01' },
      '/srv/projects/repo',
      bridge,
    );

    assert.deepEqual(res, {
      delivered: false,
      via: 'clipboard_fallback',
      reason: MISSING_COMPANION_REASON,
    });
    assert.equal(hints.length, 1);
  });
});
