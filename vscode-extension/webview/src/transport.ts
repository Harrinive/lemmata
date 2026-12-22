import type {
  HostNavigateEvent,
  OpenFileOptions,
  ThemeMode,
  WorkbenchTab,
  WorkbenchTransport,
} from './types';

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

const VSCODE_INLINE_THUMBNAIL_MIN_WIDTH = 1200;
const CARD_PREVIEW_WIDTH = 920;

function isResolvedWebviewUrl(url?: string | null): url is string {
  return Boolean(
    url &&
      (url.startsWith('https://') ||
        url.startsWith('vscode-webview-resource:') ||
        url.startsWith('data:')),
  );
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

  const resolveVscodeImageUrl = (
    relPath?: string | null,
    preferredUrl?: string | null,
    dataUri?: string | null,
  ): string | null => {
    if (isResolvedWebviewUrl(preferredUrl)) return preferredUrl;
    if (dataUri) return dataUri;
    if (relPath && relPath.startsWith('data:')) return relPath;
    return null;
  };

  return {
    kind: 'vscode',
    call,
    async openFile(relPath: string, line?: number, opts?: OpenFileOptions): Promise<void> {
      if (!relPath) return;
      await call('host.openFile', {
        path: relPath,
        line,
        lineEnd: opts?.lineEnd ?? undefined,
        anchor: opts?.anchor ?? undefined,
      });
    },
    async openView(
      view: WorkbenchTab,
      opts?: { focusId?: string; studyId?: string },
    ): Promise<void> {
      await call('host.openView', {
        view,
        focusId: opts?.focusId,
        studyId: opts?.studyId,
      });
    },
    async copyText(text: string): Promise<boolean> {
      try {
        await call('host.copyText', { text });
        return true;
      } catch {
        return false;
      }
    },
    resolveImageUrl: resolveVscodeImageUrl,
    resolveCardPreviewUrl(
      relPath?: string | null,
      _previewUrl?: string | null,
      preferredUrl?: string | null,
      dataUri?: string | null,
      naturalWidth?: number | null,
    ): string | null {
      if (
        dataUri &&
        typeof naturalWidth === 'number' &&
        naturalWidth > VSCODE_INLINE_THUMBNAIL_MIN_WIDTH
      ) {
        return dataUri;
      }
      return resolveVscodeImageUrl(relPath, preferredUrl, dataUri);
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
    async copyText(text: string): Promise<boolean> {
      if (navigator.clipboard?.writeText) {
        try {
          await navigator.clipboard.writeText(text);
          return true;
        } catch {}
      }
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.top = '-9999px';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        const ok = document.execCommand('copy');
        document.body.removeChild(ta);
        return ok;
      } catch {
        return false;
      }
    },
    resolveImageUrl(relPath?: string | null, preferredUrl?: string | null, dataUri?: string | null): string | null {
      if (preferredUrl) return preferredUrl;
      if (relPath && relPath.trim()) {
        const clean = relPath.split('#', 1)[0]?.trim() ?? '';
        if (clean) return '/api/file?path=' + encodeURIComponent(clean);
      }
      return dataUri ?? null;
    },
    resolveCardPreviewUrl(
      relPath?: string | null,
      previewUrl?: string | null,
      preferredUrl?: string | null,
      dataUri?: string | null,
    ): string | null {
      if (previewUrl) return previewUrl;
      if (relPath && relPath.trim()) {
        const clean = relPath.split('#', 1)[0]?.trim() ?? '';
        if (clean) return `/api/file?path=${encodeURIComponent(clean)}&w=${CARD_PREVIEW_WIDTH}`;
      }
      if (preferredUrl) return preferredUrl;
      return dataUri ?? null;
    },
  };
}
