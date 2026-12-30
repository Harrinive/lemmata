import * as vscode from 'vscode';

import {
  _postToLocalBridge,
  type AllowedEndpoint,
  type BridgeClientOptions,
  type BridgeRelayRequest,
  type BridgeRelayResponse,
  isAllowedEndpoint,
  PROTOCOL_VERSION,
  readBridgeState,
} from './bridgeClient';
import {
  findConfinedWorkspaceFolder,
  type UriLike,
  vscodeUriToAcpiraCwd,
} from './remoteUri';

export { _postToLocalBridge };

export const CMD_BRIDGE_PING = '_lemmata.acpiraBridge.ping';
export const CMD_BRIDGE_REQUEST = '_lemmata.acpiraBridge.request';

export interface BridgePingResponse {
  readonly ok: true;
  readonly protocolVersion: typeof PROTOCOL_VERSION;
  readonly bridgeAvailable: boolean;
}

export interface BridgeHandlerDeps {
  readonly isTrusted: boolean;
  readonly workspaceFolders: readonly UriLike[];
  readonly postToLocalBridge: (
    endpoint: AllowedEndpoint,
    payload: Record<string, unknown>,
    options?: BridgeClientOptions,
  ) => Promise<BridgeRelayResponse>;
  readonly readBridgeState: (options?: BridgeClientOptions) => unknown;
}

export function handleBridgePing(deps: Pick<BridgeHandlerDeps, 'isTrusted' | 'readBridgeState'>): BridgePingResponse {
  return {
    ok: true,
    protocolVersion: PROTOCOL_VERSION,
    bridgeAvailable: deps.isTrusted && deps.readBridgeState() !== null,
  };
}

export async function handleBridgeRequest(
  workspaceUri: UriLike | undefined,
  req: BridgeRelayRequest | unknown,
  deps: BridgeHandlerDeps,
): Promise<BridgeRelayResponse> {
  if (!req || typeof req !== 'object' || Array.isArray(req)) {
    return {
      delivered: false,
      via: 'clipboard_fallback',
      reason: 'Invalid bridge relay request',
    };
  }

  const candidate = req as Partial<BridgeRelayRequest>;
  const fallbackVia: 'clipboard_fallback' | 'unavailable' =
    candidate.endpoint === '/focus' ? 'unavailable' : 'clipboard_fallback';

  if (!deps.isTrusted) {
    return {
      delivered: false,
      via: fallbackVia,
      reason: 'Workspace is not trusted',
    };
  }

  if (candidate.protocolVersion !== PROTOCOL_VERSION) {
    return {
      delivered: false,
      via: fallbackVia,
      reason: `Unsupported bridge protocol version: ${String(candidate.protocolVersion)}`,
    };
  }

  if (!isAllowedEndpoint(candidate.endpoint)) {
    return {
      delivered: false,
      via: fallbackVia,
      reason: `Unsupported bridge endpoint: ${String(candidate.endpoint)}`,
    };
  }

  if (!candidate.payload || typeof candidate.payload !== 'object' || Array.isArray(candidate.payload)) {
    return {
      delivered: false,
      via: fallbackVia,
      reason: 'Bridge relay request payload must be a JSON object',
    };
  }

  const endpoint = candidate.endpoint;
  const outboundPayload: Record<string, unknown> = { ...candidate.payload };

  if (endpoint === '/focus') {
    const rawSessionId = outboundPayload.session_id;
    if (typeof rawSessionId !== 'string' || !rawSessionId.trim()) {
      return {
        delivered: false,
        via: 'unavailable',
        reason: 'Missing non-empty session_id',
      };
    }
    outboundPayload.session_id = rawSessionId.trim();
  } else {
    const confined = findConfinedWorkspaceFolder(
      workspaceUri,
      typeof candidate.workspacePath === 'string' ? candidate.workspacePath : undefined,
      deps.workspaceFolders,
    );
    if (!confined) {
      return {
        delivered: false,
        via: fallbackVia,
        reason: 'Target workspace URI is outside open trusted workspace folders',
      };
    }

    const resolved = vscodeUriToAcpiraCwd(confined.targetUri);
    if (!resolved) {
      return {
        delivered: false,
        via: fallbackVia,
        reason: 'Unsupported workspace URI scheme or authority',
      };
    }

    outboundPayload.cwd = resolved.cwd;
    if (resolved.isRemote && resolved.remoteName && resolved.remoteName !== 'ssh-remote') {
      outboundPayload.remote_name = resolved.remoteName;
      if (resolved.remoteAuthority) {
        outboundPayload.remote_authority = resolved.remoteAuthority;
      }
    }
  }

  return deps.postToLocalBridge(endpoint, outboundPayload, {
    timeoutMs: candidate.timeoutMs,
  });
}

function liveDeps(): BridgeHandlerDeps {
  return {
    isTrusted: vscode.workspace.isTrusted,
    workspaceFolders: (vscode.workspace.workspaceFolders ?? []).map((folder) => folder.uri),
    postToLocalBridge: _postToLocalBridge,
    readBridgeState,
  };
}

export function activate(context: vscode.ExtensionContext): void {
  context.subscriptions.push(
    vscode.commands.registerCommand(CMD_BRIDGE_PING, () => handleBridgePing(liveDeps())),
    vscode.commands.registerCommand(
      CMD_BRIDGE_REQUEST,
      (workspaceUri: vscode.Uri | undefined, req: BridgeRelayRequest) =>
        handleBridgeRequest(workspaceUri, req, liveDeps()),
    ),
  );
}

export function deactivate(): void {
  // Stateless companion; nothing to tear down.
}
