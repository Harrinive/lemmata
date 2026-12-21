import type { HostNavigateEvent, ThemeMode, WorkbenchTab, WorkbenchTransport } from './types';

interface VsCodeApi {
  postMessage(message: unknown): void;
  getState(): unknown;
  setState(state: unknown): void;
}

declare global {
  interface Window {
    acquireVsCodeApi?: () => VsCodeApi;
  }
}

function normalizeTab(raw?: string | null): WorkbenchTab {
  const v = (raw ?? '').trim().toLowerCase();
  return v === 'compute' || v === 'studies' || v === 'matrix' ? 'compute' : 'knowledge';
}

export function createVscodeTransport(): WorkbenchTransport {
  const api = window.acquireVsCodeApi?.();
  if (!api) {
    return createHttpTransport();
  }

  let nextId = 1;
  const pending = new Map<number, { resolve: (v: unknown) => void; reject: (e: Error) => void }>();
  const themeListeners = new Set<(t: ThemeMode) => void>();
  const refreshListeners = new Set<() => void>();
  const navigateListeners = new Set<(ev: HostNavigateEvent) => void>();

  window.addEventListener('message', (event: MessageEvent) => {
    const msg = event.data as Record<string, unknown> | null;
    if (!msg || typeof msg.type !== 'string') return;

    if (msg.type === 'rpc:result' && typeof msg.id === 'number') {
      const entry = pending.get(msg.id);
      if (entry) {
        pending.delete(msg.id);
        entry.resolve(msg.result);
      }
      return;
    }

    if (msg.type === 'rpc:error' && typeof msg.id === 'number') {
      const entry = pending.get(msg.id);
      if (entry) {
        pending.delete(msg.id);
        entry.reject(new Error(typeof msg.error === 'string' ? msg.error : 'RPC error'));
      }
      return;
    }

    if (msg.type === 'host:theme' && (msg.theme === 'dark' || msg.theme === 'light')) {
      for (const cb of themeListeners) cb(msg.theme);
      return;
    }

    if (msg.type === 'host:refresh') {
      for (const cb of refreshListeners) cb();
      return;
    }

    if (msg.type === 'host:navigate') {
      const ev: HostNavigateEvent = {
        view: normalizeTab(typeof msg.view === 'string' ? msg.view : undefined),
        focusId: typeof msg.focusId === 'string' ? msg.focusId : null,
        studyId: typeof msg.studyId === 'string' ? msg.studyId : null,
        refresh: Boolean(msg.refresh),
      };
      for (const cb of navigateListeners) cb(ev);
    }
  });

  api.postMessage({ type: 'webview:ready' });

  const call = <T = unknown>(method: string, params?: Record<string, unknown>): Promise<T> => {
    const id = nextId++;
    return new Promise<T>((resolve, reject) => {
      pending.set(id, {
        resolve: (val) => resolve(val as T),
        reject,
      });
      api.postMessage({ type: 'rpc', id, method, params: params ?? {} });
    });
  };

  return {
    kind: 'vscode',
    call,
    async openFile(relPath: string, line?: number): Promise<void> {
      if (!relPath) return;
      api.postMessage({ type: 'openFile', path: relPath, line });
    },
    resolveImageUrl(relPath?: string | null, preferredUrl?: string | null, dataUri?: string | null): string | null {
      // Extension host hydrates full_url via webview.asWebviewUri; fall back to dataUri if needed.
      if (preferredUrl && (preferredUrl.startsWith('https://') || preferredUrl.startsWith('vscode-webview-resource:') || preferredUrl.startsWith('data:'))) {
        return preferredUrl;
      }
      if (dataUri) return dataUri;
      // Only fall back to non-relative URL if already resolved
      if (relPath && relPath.startsWith('data:')) return relPath;
      return null;
    },
    onThemeChange(cb: (theme: ThemeMode) => void): () => void {
      themeListeners.add(cb);
      return () => themeListeners.delete(cb);
    },
    onRefresh(cb: () => void): () => void {
      refreshListeners.add(cb);
      return () => refreshListeners.delete(cb);
    },
    onNavigate(cb: (ev: HostNavigateEvent) => void): () => void {
      navigateListeners.add(cb);
      return () => navigateListeners.delete(cb);
    },
  };
}

export function createHttpTransport(onShowFileNotice?: (relPath: string) => void): WorkbenchTransport {
  return {
    kind: 'http',
    async call<T = unknown>(method: string, params?: Record<string, unknown>): Promise<T> {
      const resp = await fetch('/api/rpc/' + encodeURIComponent(method), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params ?? {}),
      });
      const payload = (await resp.json()) as { result?: T; error?: string };
      if (!resp.ok || payload.error) {
        throw new Error(payload.error || `RPC failed (${resp.status})`);
      }
      return payload.result as T;
    },
    async openFile(relPath: string): Promise<void> {
      if (!relPath) return;
      const cleanPath = relPath.split('#', 1)[0] ?? relPath;
      if (cleanPath.endsWith('.h5') || cleanPath.endsWith('.hdf5')) {
        onShowFileNotice?.(relPath);
        return;
      }
      const url = '/api/file?path=' + encodeURIComponent(cleanPath);
      window.open(url, '_blank', 'noopener,noreferrer');
    },
    resolveImageUrl(relPath?: string | null, preferredUrl?: string | null, dataUri?: string | null): string | null {
      if (preferredUrl) return preferredUrl;
      if (relPath && relPath.trim()) {
        const clean = relPath.split('#', 1)[0]?.trim() ?? '';
        if (clean) return '/api/file?path=' + encodeURIComponent(clean);
      }
      return dataUri ?? null;
    },
  };
}
