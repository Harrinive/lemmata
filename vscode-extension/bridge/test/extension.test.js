'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const Module = require('node:module');

function loadExtensionWithMockVscode(mockVscode) {
  const originalLoad = Module._load;
  Module._load = function patchedLoad(request, parent, isMain) {
    if (request === 'vscode') {
      return mockVscode;
    }
    return originalLoad.call(this, request, parent, isMain);
  };
  try {
    const extPath = require.resolve('../dist/extension.js');
    delete require.cache[extPath];
    return require(extPath);
  } finally {
    Module._load = originalLoad;
  }
}

function hexJson(obj) {
  return Buffer.from(JSON.stringify(obj), 'utf8').toString('hex');
}

test('handleBridgeRequest enforces trust, protocolVersion, endpoint allowlist, and folder confinement', async () => {
  const { handleBridgeRequest, handleBridgePing } = loadExtensionWithMockVscode({
    workspace: { isTrusted: true, workspaceFolders: [] },
    commands: { registerCommand: () => ({ dispose() {} }) },
  });

  const remoteFolder = {
    scheme: 'vscode-remote',
    authority: `ssh-remote+${hexJson({ hostName: 'Mononoke' })}`,
    path: '/srv/projects/Fluxonium-Tree',
  };

  const posted = [];
  const makeDeps = (overrides = {}) => ({
    isTrusted: true,
    workspaceFolders: [remoteFolder],
    postToLocalBridge: async (endpoint, payload, options) => {
      posted.push({ endpoint, payload, options });
      return { delivered: true, via: 'acpira', session: 'sess-1' };
    },
    readBridgeState: () => ({ port: 12345, token: 'hidden-secret' }),
    ...overrides,
  });

  // Ping exposes boolean only (never port/token).
  const ping = handleBridgePing(makeDeps());
  assert.deepEqual(ping, { ok: true, protocolVersion: 1, bridgeAvailable: true });
  assert.equal(JSON.stringify(ping).includes('hidden-secret'), false);

  const untrustedPing = handleBridgePing(makeDeps({ isTrusted: false }));
  assert.deepEqual(untrustedPing, { ok: true, protocolVersion: 1, bridgeAvailable: false });

  // Untrusted workspace rejected for both /quote and /focus.
  const untrustedQuote = await handleBridgeRequest(
    remoteFolder,
    { protocolVersion: 1, endpoint: '/quote', payload: { text: 'hi' } },
    makeDeps({ isTrusted: false }),
  );
  assert.equal(untrustedQuote.delivered, false);
  assert.equal(untrustedQuote.via, 'clipboard_fallback');
  assert.match(untrustedQuote.reason ?? '', /not trusted/i);

  const untrustedFocus = await handleBridgeRequest(
    undefined,
    { protocolVersion: 1, endpoint: '/focus', payload: { session_id: 's1' } },
    makeDeps({ isTrusted: false }),
  );
  assert.equal(untrustedFocus.delivered, false);
  assert.equal(untrustedFocus.via, 'unavailable');

  // Wrong protocolVersion rejected.
  const badVer = await handleBridgeRequest(
    remoteFolder,
    { protocolVersion: 2, endpoint: '/quote', payload: { text: 'hi' } },
    makeDeps(),
  );
  assert.equal(badVer.delivered, false);
  assert.match(badVer.reason ?? '', /protocol version/i);

  // Disallowed endpoint rejected.
  const badEndpoint = await handleBridgeRequest(
    remoteFolder,
    { protocolVersion: 1, endpoint: '/exec', payload: {} },
    makeDeps(),
  );
  assert.equal(badEndpoint.delivered, false);
  assert.match(badEndpoint.reason ?? '', /endpoint/i);

  // Out-of-workspace URI rejected.
  const outside = await handleBridgeRequest(
    { scheme: 'vscode-remote', authority: remoteFolder.authority, path: '/etc' },
    { protocolVersion: 1, endpoint: '/quote', payload: { text: 'hi' } },
    makeDeps(),
  );
  assert.equal(outside.delivered, false);
  assert.match(outside.reason ?? '', /outside open trusted workspace/i);
  assert.equal(posted.length, 0);

  // Valid /quote injects resolved ssh:// cwd and overwrites any caller-supplied cwd.
  const quoteRes = await handleBridgeRequest(
    {
      scheme: 'vscode-remote',
      authority: remoteFolder.authority,
      path: '/srv/projects/Fluxonium-Tree/sub/',
    },
    {
      protocolVersion: 1,
      endpoint: '/quote',
      remoteName: 'ssh-remote',
      workspacePath: '/srv/projects/Fluxonium-Tree/sub',
      payload: { text: '(C-01)', cwd: '/spoofed/path', require_session: true },
      timeoutMs: 3500,
    },
    makeDeps(),
  );
  assert.equal(quoteRes.delivered, true);
  assert.equal(posted.length, 1);
  assert.equal(posted[0].endpoint, '/quote');
  assert.equal(posted[0].payload.cwd, 'ssh://Mononoke/srv/projects/Fluxonium-Tree/sub');
  assert.equal(posted[0].payload.require_session, true);
  assert.equal(posted[0].options.timeoutMs, 3500);

  // Non-SSH remote preserves remote_name and remote_authority metadata.
  const wslFolder = {
    scheme: 'vscode-remote',
    authority: 'wsl+Ubuntu',
    path: '/srv/work',
  };
  const wslRes = await handleBridgeRequest(
    wslFolder,
    { protocolVersion: 1, endpoint: '/crosscheck', payload: { prompt: 'Check [C-01]' } },
    makeDeps({ workspaceFolders: [wslFolder] }),
  );
  assert.equal(wslRes.delivered, true);
  assert.equal(posted[1].payload.cwd, '/srv/work');
  assert.equal(posted[1].payload.remote_name, 'wsl');
  assert.equal(posted[1].payload.remote_authority, 'wsl+Ubuntu');

  // /focus validates session_id and works without workspaceUri.
  const emptyFocus = await handleBridgeRequest(
    undefined,
    { protocolVersion: 1, endpoint: '/focus', payload: { session_id: '   ' } },
    makeDeps(),
  );
  assert.equal(emptyFocus.delivered, false);
  assert.equal(emptyFocus.via, 'unavailable');

  const okFocus = await handleBridgeRequest(
    undefined,
    { protocolVersion: 1, endpoint: '/focus', payload: { session_id: '  sess-42  ' }, timeoutMs: 3000 },
    makeDeps(),
  );
  assert.equal(okFocus.delivered, true);
  assert.equal(posted[2].endpoint, '/focus');
  assert.deepEqual(posted[2].payload, { session_id: 'sess-42' });
});

test('activate registers hidden _lemmata.acpiraBridge commands', () => {
  const registered = new Map();
  const mockVscode = {
    workspace: { isTrusted: true, workspaceFolders: [] },
    commands: {
      registerCommand(id, fn) {
        registered.set(id, fn);
        return { dispose() {} };
      },
    },
  };
  const ext = loadExtensionWithMockVscode(mockVscode);
  const subscriptions = [];
  ext.activate({ subscriptions });

  assert.equal(subscriptions.length, 2);
  assert.equal(registered.has('_lemmata.acpiraBridge.ping'), true);
  assert.equal(registered.has('_lemmata.acpiraBridge.request'), true);
});
