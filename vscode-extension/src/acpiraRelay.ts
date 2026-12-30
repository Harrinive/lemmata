export const ACPIRA_BRIDGE_REQUEST_COMMAND = '_lemmata.acpiraBridge.request';
export const ACPIRA_BRIDGE_PROTOCOL_VERSION = 1 as const;
export const INSTALL_EXTENSION_COMMAND = 'lemmata install-vscode-extension';
export const MISSING_COMPANION_REASON =
  'Local Lemmata Acpira Bridge extension is not installed';

export const QUOTE_TIMEOUT_MS = 3500;
export const CROSSCHECK_TIMEOUT_MS = 12000;
export const FOCUS_TIMEOUT_MS = 3000;

export type AcpiraRelayMethod =
  | 'acpira.quote'
  | 'acpira.crosscheck'
  | 'acpira.verify'
  | 'acpira.focus';

export type BridgeRelayEndpoint = '/quote' | '/crosscheck' | '/verify' | '/focus';

export interface BridgeRelayRequest {
  readonly protocolVersion: 1;
  readonly endpoint: BridgeRelayEndpoint;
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

export interface PythonRpcCaller {
  call<T = unknown>(method: string, params?: Record<string, unknown>): Promise<T>;
}

export interface AcpiraRelayHost {
  getRemoteName(): string | undefined;
  executeBridgeRequest(
    workspacePath: string,
    req: BridgeRelayRequest,
  ): PromiseLike<unknown> | Promise<unknown>;
  showMissingCompanionHint(
    message: string,
    copyActionLabel: string,
    commandText: string,
  ): void;
}

const ACPIRA_RELAY_METHODS = new Set<string>([
  'acpira.quote',
  'acpira.crosscheck',
  'acpira.verify',
  'acpira.focus',
]);

export function isAcpiraRelayMethod(method: string): method is AcpiraRelayMethod {
  return ACPIRA_RELAY_METHODS.has(method);
}

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value));
}

export function isRpcMethodNotFoundError(err: unknown): boolean {
  const msg = err instanceof Error ? err.message : String(err ?? '');
  return /unknown\s+rpc\s+method|method\s+not\s+found|not\s+implemented/i.test(msg);
}

export function isCompanionCommandNotFoundError(err: unknown): boolean {
  const msg = err instanceof Error ? err.message : String(err ?? '');
  return /command\s+['"]?_lemmata\.acpiraBridge\.request['"]?\s+not\s+found|command\s+not\s+found|not\s+registered/i.test(
    msg,
  );
}

function firstNonEmptyString(...values: unknown[]): string | undefined {
  for (const val of values) {
    if (typeof val === 'string') {
      const trimmed = val.trim();
      if (trimmed.length > 0) return trimmed;
    }
  }
  return undefined;
}

function firstNonEmptyStringArray(...values: unknown[]): string[] | undefined {
  for (const val of values) {
    if (!Array.isArray(val)) continue;
    const seen = new Set<string>();
    const out: string[] = [];
    for (const item of val) {
      if (typeof item !== 'string') continue;
      const trimmed = item.trim();
      if (!trimmed || seen.has(trimmed)) continue;
      seen.add(trimmed);
      out.push(trimmed);
    }
    if (out.length > 0) return out;
  }
  return undefined;
}

function fallbackViaFor(method: AcpiraRelayMethod): 'clipboard_fallback' | 'unavailable' {
  return method === 'acpira.focus' ? 'unavailable' : 'clipboard_fallback';
}

export class AcpiraRelayController {
  private missingCompanionHintShown = false;

  constructor(private readonly host: AcpiraRelayHost) {}

  public async handle(
    method: AcpiraRelayMethod,
    rawParams: Record<string, unknown> | undefined,
    workspacePath: string,
    bridge: PythonRpcCaller,
  ): Promise<unknown> {
    const params: Record<string, unknown> = isPlainRecord(rawParams) ? rawParams : {};
    const remoteName = this.host.getRemoteName()?.trim() || undefined;

    // Local mode: talk directly to the local Python bridge (zero companion dependency).
    if (!remoteName) {
      if (method === 'acpira.quote') {
        return bridge.call('acpira.quote', { ...params, require_session: true });
      }
      return bridge.call(method, params);
    }

    // Remote mode: prepare portable payload on the remote workspace, then relay via local UI companion.
    let prepared: Record<string, unknown> = params;
    let req: BridgeRelayRequest;

    if (method === 'acpira.quote') {
      prepared = await this.prepareOnRemote(bridge, 'acpira.prepare_quote', params);
      req = {
        protocolVersion: ACPIRA_BRIDGE_PROTOCOL_VERSION,
        endpoint: '/quote',
        remoteName,
        workspacePath,
        payload: { ...prepared, require_session: true },
        timeoutMs: QUOTE_TIMEOUT_MS,
      };
    } else if (method === 'acpira.crosscheck' || method === 'acpira.verify') {
      prepared = await this.prepareOnRemote(bridge, 'acpira.prepare_crosscheck', params);
      req = {
        protocolVersion: ACPIRA_BRIDGE_PROTOCOL_VERSION,
        endpoint: '/crosscheck',
        remoteName,
        workspacePath,
        payload: prepared,
        timeoutMs: CROSSCHECK_TIMEOUT_MS,
      };
    } else {
      const sessionId =
        typeof params.session_id === 'string'
          ? params.session_id.trim()
          : String(params.session_id ?? '').trim();
      req = {
        protocolVersion: ACPIRA_BRIDGE_PROTOCOL_VERSION,
        endpoint: '/focus',
        remoteName,
        workspacePath,
        payload: { session_id: sessionId },
        timeoutMs: FOCUS_TIMEOUT_MS,
      };
    }

    let rawResponse: unknown;
    try {
      rawResponse = await this.host.executeBridgeRequest(workspacePath, req);
    } catch (err) {
      if (isCompanionCommandNotFoundError(err)) {
        return this.handleMissingCompanion(method, params, bridge);
      }
      return {
        delivered: false,
        via: fallbackViaFor(method),
        reason: err instanceof Error ? err.message : String(err),
      } satisfies BridgeRelayResponse;
    }

    if (!isPlainRecord(rawResponse)) {
      return this.handleMissingCompanion(method, params, bridge);
    }

    if (
      (method === 'acpira.crosscheck' || method === 'acpira.verify') &&
      Boolean(rawResponse.delivered) &&
      typeof rawResponse.session === 'string' &&
      rawResponse.session.trim().length > 0
    ) {
      await this.recordRemoteCrosscheckBestEffort(
        bridge,
        rawResponse.session.trim(),
        rawResponse,
        prepared,
        params,
      );
    }

    return rawResponse;
  }

  private async prepareOnRemote(
    bridge: PythonRpcCaller,
    prepareMethod: 'acpira.prepare_quote' | 'acpira.prepare_crosscheck',
    params: Record<string, unknown>,
  ): Promise<Record<string, unknown>> {
    try {
      const prepared = await bridge.call(prepareMethod, params);
      if (isPlainRecord(prepared)) {
        return { ...params, ...prepared };
      }
      return { ...params };
    } catch (err) {
      if (isRpcMethodNotFoundError(err)) {
        return { ...params };
      }
      throw err;
    }
  }

  private async recordRemoteCrosscheckBestEffort(
    bridge: PythonRpcCaller,
    sessionId: string,
    response: Record<string, unknown>,
    prepared: Record<string, unknown>,
    params: Record<string, unknown>,
  ): Promise<void> {
    const recordParams: Record<string, unknown> = { session_id: sessionId };
    const claimId = firstNonEmptyString(response.claim_id, prepared.claim_id, params.claim_id);
    if (claimId) {
      recordParams.claim_id = claimId;
    }
    const claimIds = firstNonEmptyStringArray(
      response.claim_ids,
      prepared.claim_ids,
      params.claim_ids,
    );
    if (claimIds) {
      recordParams.claim_ids = claimIds;
    }
    const claimTitle = firstNonEmptyString(
      prepared.claim_title,
      response.claim_title,
      params.claim_title,
    );
    if (claimTitle) {
      recordParams.claim_title = claimTitle;
    }
    const explicitTitle = firstNonEmptyString(
      response.title,
      prepared.title,
      params.title,
    );
    if (explicitTitle) {
      recordParams.title = explicitTitle;
    }
    try {
      await bridge.call('acpira.record_remote_crosscheck', recordParams);
    } catch {
      // Older remote CLI or transient disk failure must not disrupt a delivered cross-check.
    }
  }

  private async handleMissingCompanion(
    method: AcpiraRelayMethod,
    params: Record<string, unknown>,
    bridge: PythonRpcCaller,
  ): Promise<BridgeRelayResponse> {
    const fallbackParams =
      method === 'acpira.quote' ? { ...params, require_session: true } : params;
    try {
      const fallbackRes = await bridge.call(method, fallbackParams);
      if (isPlainRecord(fallbackRes) && Boolean(fallbackRes.delivered)) {
        return fallbackRes as BridgeRelayResponse;
      }
    } catch {
      // Fall through to missing-companion hint and clipboard/unavailable fallback.
    }

    if (!this.missingCompanionHintShown) {
      this.missingCompanionHintShown = true;
      this.host.showMissingCompanionHint(
        `Lemmata: Remote Acpira actions require the local Lemmata Acpira Bridge extension. Run \`${INSTALL_EXTENSION_COMMAND}\` on your local machine.`,
        'Copy Command',
        INSTALL_EXTENSION_COMMAND,
      );
    }

    return {
      delivered: false,
      via: fallbackViaFor(method),
      reason: MISSING_COMPANION_REASON,
    };
  }
}
