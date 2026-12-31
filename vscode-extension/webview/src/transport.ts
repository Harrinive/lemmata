import type {
  ComputeSubTab,
  HostNavigateEvent,
  OpenFileOptions,
  RefreshScope,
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
const IMAGE_FILE_EXT_RE = /\.(?:png|jpe?g|webp|gif|svg)$/i;

export function computeFigureWindowSize(
  naturalWidth?: number | null,
  naturalHeight?: number | null,
): { width: number; height: number; left: number; top: number } {
  const availW =
    typeof window !== 'undefined' && window.screen?.availWidth ? window.screen.availWidth : 1440;
  const availH =
    typeof window !== 'undefined' && window.screen?.availHeight ? window.screen.availHeight : 900;
  const maxW = Math.max(480, Math.min(980, Math.round(availW * 0.72)));
  const maxH = Math.max(360, Math.min(720, Math.round(availH * 0.72)));
  const minW = 440;
  const minH = 300;
  const chromeW = 36;
  const chromeH = 68;

  let width = 760;
  let height = 520;
  if (
    typeof naturalWidth === 'number' &&
    typeof naturalHeight === 'number' &&
    Number.isFinite(naturalWidth) &&
    Number.isFinite(naturalHeight) &&
    naturalWidth > 0 &&
    naturalHeight > 0
  ) {
    // High-DPI publication plots (150-300 DPI) scale down to crisp CSS px while keeping aspect ratio.
    const baseScale = naturalWidth > 1400 || naturalHeight > 1000 ? 0.5 : 1;
    let imgW = naturalWidth * baseScale;
    let imgH = naturalHeight * baseScale;
    const fitScale = Math.min((maxW - chromeW) / imgW, (maxH - chromeH) / imgH, 1);
    imgW *= fitScale;
    imgH *= fitScale;
    const minScale = Math.max(1, Math.min((minW - chromeW) / imgW, (minH - chromeH) / imgH));
    imgW *= minScale;
    imgH *= minScale;
    width = Math.round(Math.max(minW, Math.min(maxW, imgW + chromeW)));
    height = Math.round(Math.max(minH, Math.min(maxH, imgH + chromeH)));
  }

  const left = Math.max(0, Math.round((availW - width) / 2));
  const top = Math.max(0, Math.round((availH - height) / 2));
  return { width, height, left, top };
}

export function openFigureFile(
  transport: WorkbenchTransport,
  path: string,
  target: 'split' | 'window',
  sourceEl?: HTMLElement | null,
  fallbackDims?: { width?: number | null; height?: number | null },
): void {
  if (!path) return;
  if (target === 'split') {
    void transport.openFile(path, undefined, { target: 'split' });
    return;
  }
  const container = sourceEl?.closest(
    'figure, .wb-drawer-fig-card, .wb-lightbox-panel, .wb-lightbox-card',
  );
  const img = container?.querySelector('img');
  const width =
    (img && img.naturalWidth > 0 ? img.naturalWidth : fallbackDims?.width) ?? undefined;
  const height =
    (img && img.naturalHeight > 0 ? img.naturalHeight : fallbackDims?.height) ?? undefined;
  void transport.openFile(path, undefined, { target: 'window', width, height });
}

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

function normalizeComputeSubTab(raw: unknown): ComputeSubTab | null {
  if (raw === 'overview' || raw === 'data' || raw === 'runs' || raw === 'sweep') {
    return raw;
  }
  return null;
}

export function createVscodeTransport(): WorkbenchTransport {
  const api = window.acquireVsCodeApi?.();
  if (!api) {
    return createHttpTransport();
  }

  let nextId = 1;
  const pending = new Map<number, { resolve: (v: unknown) => void; reject: (e: Error) => void }>();
  const themeListeners = new Set<(t: ThemeMode) => void>();
  const refreshListeners = new Set<(scope?: RefreshScope) => void>();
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
      const scope: RefreshScope = msg.scope === 'progress' ? 'progress' : 'full';
      for (const cb of refreshListeners) cb(scope);
      return;
    }

    if (msg.type === 'host:navigate') {
      const ev: HostNavigateEvent = {
        view: normalizeTab(typeof msg.view === 'string' ? msg.view : undefined),
        focusId: typeof msg.focusId === 'string' ? msg.focusId : null,
        studyId: typeof msg.studyId === 'string' ? msg.studyId : null,
        subTab: normalizeComputeSubTab(msg.subTab),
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
      const bounds =
        opts?.target === 'window'
          ? computeFigureWindowSize(opts.width, opts.height)
          : undefined;
      await call('host.openFile', {
        path: relPath,
        line,
        lineEnd: opts?.lineEnd ?? undefined,
        anchor: opts?.anchor ?? undefined,
        target: opts?.target ?? undefined,
        width: bounds?.width ?? undefined,
        height: bounds?.height ?? undefined,
      });
    },
    async openView(
      view: WorkbenchTab,
      opts?: { focusId?: string; studyId?: string; subTab?: ComputeSubTab },
    ): Promise<void> {
      await call('host.openView', {
        view,
        focusId: opts?.focusId,
        studyId: opts?.studyId,
        subTab: opts?.subTab,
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
    onRefresh(cb: (scope?: RefreshScope) => void): () => void {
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
    async openFile(relPath: string, _line?: number, opts?: OpenFileOptions): Promise<void> {
      if (!relPath) return;
      const cleanPath = relPath.split('#', 1)[0] ?? relPath;
      if (cleanPath.endsWith('.h5') || cleanPath.endsWith('.hdf5')) {
        onShowFileNotice?.(relPath);
        return;
      }
      if (opts?.target === 'window') {
        const bounds = computeFigureWindowSize(opts.width, opts.height);
        const theme =
          typeof document !== 'undefined' &&
          document.documentElement.getAttribute('data-theme') === 'light'
            ? 'light'
            : 'dark';
        const url = IMAGE_FILE_EXT_RE.test(cleanPath)
          ? `/api/figure?path=${encodeURIComponent(cleanPath)}&theme=${theme}`
          : `/api/file?path=${encodeURIComponent(cleanPath)}`;
        window.open(
          url,
          '_blank',
          `popup=yes,width=${bounds.width},height=${bounds.height},left=${bounds.left},top=${bounds.top},resizable=yes,scrollbars=yes`,
        );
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
