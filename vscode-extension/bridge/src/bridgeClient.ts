import * as fs from 'node:fs';
import * as http from 'node:http';
import * as os from 'node:os';
import * as path from 'node:path';

export const PROTOCOL_VERSION = 1 as const;

export const ALLOWED_ENDPOINTS = ['/quote', '/crosscheck', '/verify', '/focus'] as const;
export type AllowedEndpoint = (typeof ALLOWED_ENDPOINTS)[number];

export const MAX_BRIDGE_BODY_BYTES = 6 * 1024 * 1024;
export const MAX_BRIDGE_RESPONSE_BYTES = 2 * 1024 * 1024;

export const DEFAULT_TIMEOUT_MS: Readonly<Record<AllowedEndpoint, number>> = {
  '/quote': 3500,
  '/focus': 3000,
  '/crosscheck': 12000,
  '/verify': 12000,
};

export interface BridgeRelayRequest {
  readonly protocolVersion: 1;
  readonly endpoint: AllowedEndpoint;
  readonly remoteName?: string;
  readonly workspacePath?: string;
  readonly payload: Record<string, unknown>;
  readonly timeoutMs?: number;
}

export interface BridgeRelayResponse {
  readonly delivered: boolean;
  readonly via: 'acpira' | 'clipboard_fallback' | 'unavailable';
  readonly reason?: string;
  readonly session?: string | null;
  readonly session_id?: string;
  readonly [key: string]: unknown;
}

export interface BridgeState {
  readonly port: number;
  readonly token: string;
  readonly pid?: number;
}

export interface BridgeClientOptions {
  readonly statePath?: string;
  readonly env?: NodeJS.ProcessEnv;
  readonly homeDir?: string;
  readonly maxBodyBytes?: number;
  readonly timeoutMs?: number;
}

export function isAllowedEndpoint(value: unknown): value is AllowedEndpoint {
  return (
    typeof value === 'string' &&
    (ALLOWED_ENDPOINTS as readonly string[]).includes(value)
  );
}

function expandHomeDir(rawPath: string, homeDir: string): string {
  if (rawPath === '~') {
    return homeDir;
  }
  if (rawPath.startsWith('~/') || rawPath.startsWith('~\\')) {
    return path.join(homeDir, rawPath.slice(2));
  }
  return rawPath;
}

/**
 * Resolve candidate `bridge.json` paths matching `acpira_bridge.py`:
 * 1. Explicit `statePath` when provided.
 * 2. `$ACPIRA_HOME/plugins/.data/lemmata/bridge.json` (or `~/.acpira/plugins/.data/lemmata/bridge.json`).
 * 3. Fallback `$ACPIRA_PLUGIN_DATA/bridge.json` when set and distinct.
 */
export function resolveBridgeStatePaths(options?: BridgeClientOptions): string[] {
  if (options?.statePath) {
    return [options.statePath];
  }
  const env = options?.env ?? process.env;
  const homeDir = options?.homeDir ?? os.homedir();
  const rawHome = (env.ACPIRA_HOME ?? '').trim();
  const canonical = rawHome
    ? path.join(expandHomeDir(rawHome, homeDir), 'plugins', '.data', 'lemmata', 'bridge.json')
    : path.join(homeDir, '.acpira', 'plugins', '.data', 'lemmata', 'bridge.json');

  const candidates = [canonical];
  const rawData = (env.ACPIRA_PLUGIN_DATA ?? '').trim();
  if (rawData) {
    const fallback = path.join(expandHomeDir(rawData, homeDir), 'bridge.json');
    if (fallback !== canonical) {
      candidates.push(fallback);
    }
  }
  return candidates;
}

/**
 * Read local Acpira `bridge.json` fresh from disk (never cached across calls so port/token
 * rotation on Acpira restarts is picked up immediately).
 */
export function readBridgeState(options?: BridgeClientOptions): BridgeState | null {
  for (const candidate of resolveBridgeStatePaths(options)) {
    let rawText: string;
    try {
      rawText = fs.readFileSync(candidate, 'utf8');
    } catch {
      continue;
    }

    let parsed: unknown;
    try {
      parsed = JSON.parse(rawText);
    } catch {
      continue;
    }
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      continue;
    }

    const record = parsed as Record<string, unknown>;
    const port = record.port;
    const token = record.token;
    if (
      typeof port === 'number' &&
      Number.isInteger(port) &&
      port >= 1 &&
      port <= 65535 &&
      typeof token === 'string' &&
      token.trim().length > 0
    ) {
      const pid = typeof record.pid === 'number' && Number.isInteger(record.pid) ? record.pid : undefined;
      return {
        port,
        token: token.trim(),
        ...(pid !== undefined ? { pid } : {}),
      };
    }
  }
  return null;
}

function scrubSecret(message: string, token: string): string {
  if (!token || !message.includes(token)) {
    return message;
  }
  return message.split(token).join('[redacted]');
}

function sanitizeParsedObject(raw: Record<string, unknown>, token: string): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(raw)) {
    if (key === 'token') {
      continue;
    }
    if (typeof value === 'string') {
      out[key] = scrubSecret(value, token);
    } else {
      out[key] = value;
    }
  }
  return out;
}

function clampTimeout(endpoint: AllowedEndpoint, requested?: number): number {
  const fallback = DEFAULT_TIMEOUT_MS[endpoint];
  if (typeof requested !== 'number' || !Number.isFinite(requested) || requested <= 0) {
    return fallback;
  }
  return Math.min(Math.max(Math.trunc(requested), 250), 30000);
}

interface RawHttpResult {
  readonly statusCode: number;
  readonly statusMessage: string;
  readonly bodyText: string;
}

function postLoopbackOnce(
  port: number,
  token: string,
  endpoint: AllowedEndpoint,
  body: Buffer,
  timeoutMs: number,
): Promise<RawHttpResult> {
  return new Promise<RawHttpResult>((resolve, reject) => {
    let settled = false;
    const finish = (err: Error | null, res?: RawHttpResult): void => {
      if (settled) {
        return;
      }
      settled = true;
      if (err) {
        reject(err);
      } else if (res) {
        resolve(res);
      }
    };

    const req = http.request(
      {
        host: '127.0.0.1',
        port,
        path: endpoint,
        method: 'POST',
        agent: false,
        headers: {
          Host: `127.0.0.1:${port}`,
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json; charset=utf-8',
          'Content-Length': String(body.byteLength),
          Connection: 'close',
        },
      },
      (res) => {
        const chunks: Buffer[] = [];
        let total = 0;

        res.on('data', (chunk: Buffer | string) => {
          const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
          total += buf.byteLength;
          if (total > MAX_BRIDGE_RESPONSE_BYTES) {
            res.destroy();
            finish(new Error(`Bridge response exceeded ${MAX_BRIDGE_RESPONSE_BYTES} bytes limit`));
            return;
          }
          chunks.push(buf);
        });

        res.on('end', () => {
          finish(null, {
            statusCode: res.statusCode ?? 0,
            statusMessage: res.statusMessage ?? '',
            bodyText: Buffer.concat(chunks).toString('utf8'),
          });
        });

        res.on('error', (err) => finish(err));
      },
    );

    req.setTimeout(timeoutMs, () => {
      req.destroy(new Error(`Bridge request timed out after ${timeoutMs} ms`));
    });
    req.on('error', (err) => finish(err));
    req.end(body);
  });
}

function withFocusSessionId(
  endpoint: AllowedEndpoint,
  payload: Record<string, unknown>,
  response: BridgeRelayResponse,
): BridgeRelayResponse {
  if (
    endpoint === '/focus' &&
    response.session_id === undefined &&
    typeof payload.session_id === 'string' &&
    payload.session_id.trim().length > 0
  ) {
    return { ...response, session_id: payload.session_id.trim() };
  }
  return response;
}

/**
 * Direct loopback HTTP POST to Acpira Desktop's local bridge (`127.0.0.1:<port>`).
 * No proxy, no redirect following, strict 6 MB payload cap, fresh `bridge.json` read per call,
 * `/crosscheck` -> `/verify` HTTP 404 fallback, and strict secret redaction.
 */
export async function _postToLocalBridge(
  endpoint: AllowedEndpoint,
  payload: Record<string, unknown>,
  options?: BridgeClientOptions,
): Promise<BridgeRelayResponse> {
  const fallbackVia: 'clipboard_fallback' | 'unavailable' =
    endpoint === '/focus' ? 'unavailable' : 'clipboard_fallback';

  if (!isAllowedEndpoint(endpoint)) {
    return {
      delivered: false,
      via: fallbackVia,
      reason: `Unsupported bridge endpoint: ${String(endpoint)}`,
    };
  }

  let body: Buffer;
  try {
    body = Buffer.from(JSON.stringify(payload), 'utf8');
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return withFocusSessionId(endpoint, payload, {
      delivered: false,
      via: fallbackVia,
      reason: `Failed to serialize bridge payload: ${msg}`,
    });
  }

  const maxBodyBytes = options?.maxBodyBytes ?? MAX_BRIDGE_BODY_BYTES;
  if (body.byteLength > maxBodyBytes) {
    return withFocusSessionId(endpoint, payload, {
      delivered: false,
      via: fallbackVia,
      reason: `Payload exceeds ${maxBodyBytes} bytes limit`,
    });
  }

  const state = readBridgeState(options);
  if (!state) {
    return withFocusSessionId(endpoint, payload, {
      delivered: false,
      via: fallbackVia,
      reason: 'Acpira local bridge is not running',
    });
  }

  const timeoutMs = clampTimeout(endpoint, options?.timeoutMs);

  const attempt = async (targetEndpoint: AllowedEndpoint): Promise<RawHttpResult> =>
    postLoopbackOnce(state.port, state.token, targetEndpoint, body, timeoutMs);

  let result: RawHttpResult;
  try {
    result = await attempt(endpoint);
    if (result.statusCode === 404 && endpoint === '/crosscheck') {
      result = await attempt('/verify');
    }
  } catch (err) {
    const rawMsg = err instanceof Error ? err.message : String(err);
    return withFocusSessionId(endpoint, payload, {
      delivered: false,
      via: fallbackVia,
      reason: scrubSecret(rawMsg, state.token),
    });
  }

  if (result.statusCode !== 200) {
    const statusText = result.statusMessage ? `: ${result.statusMessage}` : '';
    return withFocusSessionId(endpoint, payload, {
      delivered: false,
      via: fallbackVia,
      reason: scrubSecret(`HTTP ${result.statusCode}${statusText}`, state.token),
    });
  }

  let parsed: unknown = {};
  if (result.bodyText.trim().length > 0) {
    try {
      parsed = JSON.parse(result.bodyText);
    } catch {
      return withFocusSessionId(endpoint, payload, {
        delivered: false,
        via: fallbackVia,
        reason: 'Invalid JSON response from Acpira bridge',
      });
    }
  }

  const sanitized =
    parsed && typeof parsed === 'object' && !Array.isArray(parsed)
      ? sanitizeParsedObject(parsed as Record<string, unknown>, state.token)
      : {};

  const delivered = sanitized.delivered === undefined ? true : Boolean(sanitized.delivered);
  const rawVia = sanitized.via;
  const via: 'acpira' | 'clipboard_fallback' | 'unavailable' =
    rawVia === 'acpira' || rawVia === 'clipboard_fallback' || rawVia === 'unavailable'
      ? rawVia
      : delivered
        ? 'acpira'
        : fallbackVia;

  const response: BridgeRelayResponse = {
    ...sanitized,
    delivered,
    via,
  };
  return withFocusSessionId(endpoint, payload, response);
}
