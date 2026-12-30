'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');

const {
  _postToLocalBridge,
  readBridgeState,
  resolveBridgeStatePaths,
} = require('../dist/bridgeClient.js');

function startMockBridge(handler) {
  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      const chunks = [];
      req.on('data', (c) => chunks.push(c));
      req.on('end', () => {
        const rawBody = Buffer.concat(chunks).toString('utf8');
        let jsonBody = null;
        try {
          jsonBody = rawBody ? JSON.parse(rawBody) : {};
        } catch {
          jsonBody = null;
        }
        handler(req, res, jsonBody, rawBody);
      });
    });
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({
        server,
        port: addr.port,
        close: () => new Promise((done) => server.close(() => done())),
      });
    });
  });
}

function makeTempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'lemmata-bridge-test-'));
}

test('resolveBridgeStatePaths honors ACPIRA_HOME and ACPIRA_PLUGIN_DATA', () => {
  const dir = makeTempDir();
  try {
    const customHome = path.join(dir, 'custom-acpira');
    const customData = path.join(dir, 'plugin-data');
    const paths = resolveBridgeStatePaths({
      env: { ACPIRA_HOME: customHome, ACPIRA_PLUGIN_DATA: customData },
      homeDir: dir,
    });
    assert.deepEqual(paths, [
      path.join(customHome, 'plugins', '.data', 'lemmata', 'bridge.json'),
      path.join(customData, 'bridge.json'),
    ]);

    // Fallback to ACPIRA_PLUGIN_DATA when canonical bridge.json is absent.
    fs.mkdirSync(customData, { recursive: true });
    fs.writeFileSync(
      path.join(customData, 'bridge.json'),
      JSON.stringify({ port: 43210, token: 'tok-fallback', pid: 123 }),
    );
    const state = readBridgeState({
      env: { ACPIRA_HOME: customHome, ACPIRA_PLUGIN_DATA: customData },
      homeDir: dir,
    });
    assert.deepEqual(state, { port: 43210, token: 'tok-fallback', pid: 123 });
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('_postToLocalBridge sends Bearer auth and Host header for /quote delivery', async () => {
  const dir = makeTempDir();
  const statePath = path.join(dir, 'bridge.json');
  const token = 'secret-bridge-token-xyz';
  const received = [];

  const mock = await startMockBridge((req, res, body) => {
    received.push({
      method: req.method,
      url: req.url,
      auth: req.headers.authorization,
      host: req.headers.host,
      contentType: req.headers['content-type'],
      body,
    });
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ ok: true, session: 'sess-remote-1' }));
  });

  try {
    fs.writeFileSync(statePath, JSON.stringify({ port: mock.port, token }));
    const resp = await _postToLocalBridge(
      '/quote',
      {
        text: '(Half-flux parity [C-01])',
        cwd: 'ssh://Mononoke/srv/projects/Fluxonium-Tree',
        require_session: true,
      },
      { statePath },
    );

    assert.equal(resp.delivered, true);
    assert.equal(resp.via, 'acpira');
    assert.equal(resp.session, 'sess-remote-1');
    assert.equal(received.length, 1);
    assert.equal(received[0].method, 'POST');
    assert.equal(received[0].url, '/quote');
    assert.equal(received[0].auth, `Bearer ${token}`);
    assert.equal(received[0].host, `127.0.0.1:${mock.port}`);
    assert.match(received[0].contentType, /^application\/json/i);
    assert.equal(received[0].body.cwd, 'ssh://Mononoke/srv/projects/Fluxonium-Tree');
  } finally {
    await mock.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('_postToLocalBridge preserves explicit delivered: false inside HTTP 200 JSON', async () => {
  const dir = makeTempDir();
  const statePath = path.join(dir, 'bridge.json');
  const mock = await startMockBridge((_req, res) => {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(
      JSON.stringify({
        ok: true,
        delivered: false,
        via: 'clipboard_fallback',
        session: null,
        reason: 'No matching Acpira session for workspace',
      }),
    );
  });

  try {
    fs.writeFileSync(statePath, JSON.stringify({ port: mock.port, token: 'tok-200-false' }));
    const resp = await _postToLocalBridge('/quote', { text: 'hello', require_session: true }, { statePath });
    assert.equal(resp.delivered, false);
    assert.equal(resp.via, 'clipboard_fallback');
    assert.equal(resp.session, null);
    assert.equal(resp.reason, 'No matching Acpira session for workspace');
  } finally {
    await mock.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('_postToLocalBridge falls back from /crosscheck HTTP 404 to /verify', async () => {
  const dir = makeTempDir();
  const statePath = path.join(dir, 'bridge.json');
  const seenUrls = [];
  const mock = await startMockBridge((req, res, body) => {
    seenUrls.push(req.url);
    if (req.url === '/crosscheck') {
      res.writeHead(404, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Not found' }));
      return;
    }
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ ok: true, session: 'sess-verify-9', claim_id: body.claim_id }));
  });

  try {
    fs.writeFileSync(statePath, JSON.stringify({ port: mock.port, token: 'tok-fallback-404' }));
    const resp = await _postToLocalBridge(
      '/crosscheck',
      {
        prompt: 'Cross-check [C-01]',
        cwd: 'ssh://lab-box/srv/work',
        claim_id: 'C-01',
      },
      { statePath },
    );

    assert.deepEqual(seenUrls, ['/crosscheck', '/verify']);
    assert.equal(resp.delivered, true);
    assert.equal(resp.via, 'acpira');
    assert.equal(resp.session, 'sess-verify-9');
    assert.equal(resp.claim_id, 'C-01');
  } finally {
    await mock.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('_postToLocalBridge handles stale bridge.json (ECONNREFUSED), missing state, and port rotation', async () => {
  const dir = makeTempDir();
  const statePath = path.join(dir, 'bridge.json');

  // Missing bridge.json
  const missingQuote = await _postToLocalBridge('/quote', { text: 'x' }, { statePath });
  assert.equal(missingQuote.delivered, false);
  assert.equal(missingQuote.via, 'clipboard_fallback');

  const missingFocus = await _postToLocalBridge('/focus', { session_id: 'sess-1' }, { statePath });
  assert.equal(missingFocus.delivered, false);
  assert.equal(missingFocus.via, 'unavailable');
  assert.equal(missingFocus.session_id, 'sess-1');

  // Stale bridge.json pointing to an immediately closed port (ECONNREFUSED)
  const temp = await startMockBridge((_req, res) => res.end('{}'));
  const deadPort = temp.port;
  await temp.close();

  fs.writeFileSync(statePath, JSON.stringify({ port: deadPort, token: 'stale-tok' }));
  const staleRes = await _postToLocalBridge('/quote', { text: 'x' }, { statePath });
  assert.equal(staleRes.delivered, false);
  assert.equal(staleRes.via, 'clipboard_fallback');
  assert.ok(staleRes.reason && !staleRes.reason.includes('stale-tok'));

  // Acpira restarts on a new port & rotated token -> picked up on next call without caching.
  const freshMock = await startMockBridge((req, res) => {
    assert.equal(req.headers.authorization, 'Bearer rotated-tok-2');
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ ok: true, session_id: 'sess-live' }));
  });
  try {
    fs.writeFileSync(statePath, JSON.stringify({ port: freshMock.port, token: 'rotated-tok-2' }));
    const focusRes = await _postToLocalBridge('/focus', { session_id: 'sess-live' }, { statePath });
    assert.equal(focusRes.delivered, true);
    assert.equal(focusRes.via, 'acpira');
    assert.equal(focusRes.session_id, 'sess-live');
  } finally {
    await freshMock.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('_postToLocalBridge enforces 6 MB cap, blocks redirects, and never leaks token', async () => {
  const dir = makeTempDir();
  const statePath = path.join(dir, 'bridge.json');
  const secretToken = 'super-secret-bearer-token-999';
  let hits = 0;

  const mock = await startMockBridge((req, res) => {
    hits += 1;
    if (req.url === '/verify') {
      res.writeHead(302, { Location: 'http://127.0.0.1:9/evil' });
      res.end();
      return;
    }
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(
      JSON.stringify({
        ok: true,
        token: secretToken,
        note: `echo ${secretToken}`,
      }),
    );
  });

  try {
    fs.writeFileSync(statePath, JSON.stringify({ port: mock.port, token: secretToken }));

    // Oversized body (> 6 MB) rejected before any HTTP request is made.
    const huge = 'A'.repeat(6 * 1024 * 1024 + 64);
    const overRes = await _postToLocalBridge('/quote', { text: huge }, { statePath });
    assert.equal(overRes.delivered, false);
    assert.equal(overRes.via, 'clipboard_fallback');
    assert.match(overRes.reason ?? '', /exceeds/i);
    assert.equal(hits, 0);

    // HTTP 302 redirect is never followed.
    const redirectRes = await _postToLocalBridge('/verify', { prompt: 'x', cwd: '/srv/w' }, { statePath });
    assert.equal(redirectRes.delivered, false);
    assert.match(redirectRes.reason ?? '', /HTTP 302/);

    // Token key stripped and secret scrubbed from string fields.
    const sanitizedRes = await _postToLocalBridge('/quote', { text: 'ok' }, { statePath });
    assert.equal(sanitizedRes.delivered, true);
    assert.equal('token' in sanitizedRes, false);
    assert.equal(sanitizedRes.note, 'echo [redacted]');
    assert.equal(JSON.stringify(sanitizedRes).includes(secretToken), false);
  } finally {
    await mock.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('_postToLocalBridge returns clipboard_fallback on request timeout', async () => {
  const dir = makeTempDir();
  const statePath = path.join(dir, 'bridge.json');
  const timers = [];
  const mock = await startMockBridge((_req, res) => {
    const t = setTimeout(() => {
      if (!res.writableEnded) {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end('{}');
      }
    }, 1000);
    t.unref();
    timers.push(t);
  });

  try {
    fs.writeFileSync(statePath, JSON.stringify({ port: mock.port, token: 'tok-timeout' }));
    const res = await _postToLocalBridge('/quote', { text: 'slow' }, { statePath, timeoutMs: 250 });
    assert.equal(res.delivered, false);
    assert.equal(res.via, 'clipboard_fallback');
    assert.match(res.reason ?? '', /timed out/i);
  } finally {
    for (const t of timers) {
      clearTimeout(t);
    }
    await mock.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
