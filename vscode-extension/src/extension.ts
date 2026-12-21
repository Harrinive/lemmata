import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import * as vscode from 'vscode';

import { PythonWorkbenchBridge } from './pythonBridge';

type WorkbenchView = 'knowledge' | 'compute';

interface WebviewIncomingMessage {
  type: string;
  id?: number;
  method?: string;
  params?: Record<string, unknown>;
  path?: string;
  line?: number;
}

const IMAGE_EXTS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif']);
const TEXT_LINE_EXTS = new Set([
  '.md',
  '.tex',
  '.py',
  '.yaml',
  '.yml',
  '.json',
  '.toml',
  '.txt',
  '.csv',
  '.sh',
  '.sbatch',
  '.ts',
  '.tsx',
  '.js',
]);

function normalizeView(raw?: string | null): WorkbenchView {
  const v = (raw ?? '').trim().toLowerCase();
  if (v === 'compute' || v === 'studies' || v === 'matrix' || v === 'sweep') {
    return 'compute';
  }
  return 'knowledge';
}

function getThemeKind(): 'dark' | 'light' {
  const kind = vscode.window.activeColorTheme.kind;
  return kind === vscode.ColorThemeKind.Light || kind === vscode.ColorThemeKind.HighContrastLight
    ? 'light'
    : 'dark';
}

function isExistingDirectory(targetPath: string): boolean {
  try {
    return fs.statSync(targetPath).isDirectory();
  } catch {
    return false;
  }
}

function resolveRealOrNearest(targetPath: string): string {
  const resolved = path.resolve(targetPath);
  if (fs.existsSync(resolved)) {
    try {
      return fs.realpathSync(resolved);
    } catch {
      return resolved;
    }
  }
  const missingParts: string[] = [];
  let cursor = resolved;
  while (!fs.existsSync(cursor)) {
    const parent = path.dirname(cursor);
    if (parent === cursor) break;
    missingParts.unshift(path.basename(cursor));
    cursor = parent;
  }
  let baseReal = cursor;
  try {
    baseReal = fs.realpathSync(cursor);
  } catch {
    baseReal = cursor;
  }
  return path.join(baseReal, ...missingParts);
}

function resolveWorkspaceConfinedFile(workspaceRoot: string, rawPath: string): string | null {
  if (!rawPath || rawPath.includes('\0')) return null;
  const cleanRel = rawPath.split('#', 1)[0]?.trim() ?? '';
  if (!cleanRel) return null;
  const rootResolved = resolveRealOrNearest(workspaceRoot);
  const candidateRaw = path.isAbsolute(cleanRel)
    ? path.resolve(cleanRel)
    : path.resolve(rootResolved, cleanRel);
  const candidate = resolveRealOrNearest(candidateRaw);
  const rel = path.relative(rootResolved, candidate);
  if (rel.startsWith('..') || path.isAbsolute(rel)) {
    return null;
  }
  return candidate;
}

function isWithinOpenWorkspaceFolders(targetDir: string): boolean {
  const folders = vscode.workspace.workspaceFolders;
  if (!folders || folders.length === 0) return false;
  const targetReal = resolveRealOrNearest(targetDir);
  return folders.some((folder) => {
    const folderReal = resolveRealOrNearest(folder.uri.fsPath);
    const rel = path.relative(folderReal, targetReal);
    return rel === '' || (!rel.startsWith('..') && !path.isAbsolute(rel));
  });
}

function isImagePath(relOrAbs: string): boolean {
  const clean = relOrAbs.split('#', 1)[0] ?? '';
  return IMAGE_EXTS.has(path.extname(clean).toLowerCase());
}

function toWebviewAssetUri(
  webview: vscode.Webview,
  workspaceRoot: string,
  relPath: string,
): string | null {
  const resolved = resolveWorkspaceConfinedFile(workspaceRoot, relPath);
  if (!resolved || !fs.existsSync(resolved)) return null;
  return webview.asWebviewUri(vscode.Uri.file(resolved)).toString();
}

function hydrateRpcPayloadUris(
  method: string,
  payload: unknown,
  webview: vscode.Webview,
  workspaceRoot: string,
): unknown {
  if (!payload || typeof payload !== 'object') return payload;

  const mapPath = (p: unknown): string | null => {
    if (typeof p !== 'string' || !p.trim() || !isImagePath(p)) return null;
    return toWebviewAssetUri(webview, workspaceRoot, p);
  };

  if (method === 'kg.graph') {
    const data = payload as { nodes?: Array<Record<string, unknown>> };
    if (Array.isArray(data.nodes)) {
      for (const node of data.nodes) {
        if (Array.isArray(node.artifacts)) {
          for (const art of node.artifacts as Array<Record<string, unknown>>) {
            const uri = mapPath(art.target);
            if (uri) art.full_url = uri;
          }
        }
        if (Array.isArray(node.figure_previews)) {
          for (const fig of node.figure_previews as Array<Record<string, unknown>>) {
            const uri = mapPath(fig.path);
            if (uri) fig.full_url = uri;
          }
        }
      }
    }
    return payload;
  }

  if (method === 'studies.list') {
    const data = payload as { studies?: Array<Record<string, unknown>> };
    if (Array.isArray(data.studies)) {
      for (const study of data.studies) {
        const uri = mapPath(study.representative_figure);
        if (uri) study.representative_figure_url = uri;
        if (Array.isArray(study.figure_items)) {
          for (const item of study.figure_items as Array<Record<string, unknown>>) {
            const u = mapPath(item.path);
            if (u) item.full_url = u;
          }
        }
      }
    }
    return payload;
  }

  if (method === 'studies.detail') {
    const study = payload as Record<string, unknown>;
    const repUri = mapPath(study.representative_figure);
    if (repUri) study.representative_figure_url = repUri;
    if (Array.isArray(study.gallery)) {
      for (const item of study.gallery as Array<Record<string, unknown>>) {
        const u = mapPath(item.path);
        if (u) item.full_url = u;
      }
    }
    if (Array.isArray(study.figure_items)) {
      for (const item of study.figure_items as Array<Record<string, unknown>>) {
        const u = mapPath(item.path);
        if (u) item.full_url = u;
      }
    }
    if (Array.isArray(study.stepper_axes)) {
      for (const axis of study.stepper_axes as Array<Record<string, unknown>>) {
        if (Array.isArray(axis.steps)) {
          for (const step of axis.steps as Array<Record<string, unknown>>) {
            const u = mapPath(step.figure);
            if (u) step.figure_full_url = u;
          }
        }
      }
    }
    return payload;
  }

  return payload;
}

class WorkbenchPanelManager implements vscode.Disposable {
  private panel: vscode.WebviewPanel | null = null;
  private bridge: PythonWorkbenchBridge | null = null;
  private watchers: vscode.FileSystemWatcher[] = [];
  private refreshTimer: NodeJS.Timeout | null = null;
  private currentWorkspaceRoot: string | null = null;
  private disposables: vscode.Disposable[] = [];

  constructor(private readonly context: vscode.ExtensionContext) {
    this.disposables.push(
      vscode.window.onDidChangeActiveColorTheme(() => {
        if (this.panel) {
          void this.panel.webview.postMessage({
            type: 'host:theme',
            theme: getThemeKind(),
          });
        }
      }),
    );
  }

  private resolveDefaultWorkspace(): string | null {
    const folders = vscode.workspace.workspaceFolders;
    if (folders && folders.length > 0) {
      return folders[0].uri.fsPath;
    }
    const activeUri = vscode.window.activeTextEditor?.document.uri;
    if (activeUri && activeUri.scheme === 'file') {
      return path.dirname(activeUri.fsPath);
    }
    return null;
  }

  public async open(options: {
    view: WorkbenchView;
    workspace?: string;
    focusId?: string;
    studyId?: string;
    fromUri?: boolean;
  }): Promise<void> {
    if (!vscode.workspace.isTrusted) {
      void vscode.window.showWarningMessage(
        'Lemmata Workbench requires a trusted VS Code workspace before starting its Python backend.',
      );
      return;
    }

    const requestedWs = options.workspace?.trim()
      ? path.resolve(options.workspace.trim())
      : this.currentWorkspaceRoot ?? this.resolveDefaultWorkspace();

    if (!requestedWs || !isExistingDirectory(requestedWs)) {
      void vscode.window.showWarningMessage(
        'Lemmata: Open a physics research workspace folder first.',
      );
      return;
    }

    if (options.fromUri && !isWithinOpenWorkspaceFolders(requestedWs)) {
      void vscode.window.showWarningMessage(
        'Lemmata Workbench refused to open a URI workspace outside the currently open trusted VS Code workspace.',
      );
      return;
    }

    const pythonPath = vscode.workspace
      .getConfiguration('lemmata')
      .get<string>('pythonPath', '');

    const workspaceChanged = this.currentWorkspaceRoot !== requestedWs;
    this.currentWorkspaceRoot = requestedWs;

    if (!this.bridge) {
      this.bridge = new PythonWorkbenchBridge(
        requestedWs,
        this.context.extensionPath,
        pythonPath,
      );
    } else {
      this.bridge.setWorkspace(requestedWs, pythonPath);
    }

    const mediaUri = vscode.Uri.joinPath(this.context.extensionUri, 'media');
    const wsUri = vscode.Uri.file(requestedWs);

    if (this.panel) {
      if (workspaceChanged) {
        this.panel.webview.options = {
          enableScripts: true,
          localResourceRoots: [mediaUri, wsUri],
        };
        this.setupWatchers(requestedWs);
      }
      this.panel.reveal(vscode.ViewColumn.One, false);
      void this.panel.webview.postMessage({
        type: 'host:navigate',
        view: options.view,
        focusId: options.focusId ?? null,
        studyId: options.studyId ?? null,
        refresh: workspaceChanged,
      });
      return;
    }

    const panel = vscode.window.createWebviewPanel(
      'lemmata.visualWorkbench',
      'Lemmata Workbench',
      vscode.ViewColumn.One,
      {
        enableScripts: true,
        retainContextWhenHidden: true,
        localResourceRoots: [mediaUri, wsUri],
      },
    );

    this.panel = panel;
    panel.webview.html = this.renderHtml(panel.webview, options.view, getThemeKind());

    panel.onDidDispose(() => {
      this.panel = null;
      this.currentWorkspaceRoot = null;
      this.clearWatchers();
      if (this.bridge) {
        this.bridge.dispose();
        this.bridge = null;
      }
    });

    panel.webview.onDidReceiveMessage((msg: WebviewIncomingMessage) => {
      void this.handleMessage(panel.webview, msg);
    });

    this.setupWatchers(requestedWs);

    if (options.focusId || options.studyId) {
      setTimeout(() => {
        void panel.webview.postMessage({
          type: 'host:navigate',
          view: options.view,
          focusId: options.focusId ?? null,
          studyId: options.studyId ?? null,
        });
      }, 250);
    }
  }

  private renderHtml(
    webview: vscode.Webview,
    initialView: WorkbenchView,
    initialTheme: 'dark' | 'light',
  ): string {
    const nonce = crypto.randomBytes(16).toString('base64');
    const mediaDir = vscode.Uri.joinPath(this.context.extensionUri, 'media');
    const scriptUri = webview.asWebviewUri(vscode.Uri.joinPath(mediaDir, 'workbench.js'));
    const styleUri = webview.asWebviewUri(vscode.Uri.joinPath(mediaDir, 'workbench.css'));
    const csp = [
      "default-src 'none'",
      `img-src ${webview.cspSource} data: blob:`,
      `font-src ${webview.cspSource} data:`,
      `style-src ${webview.cspSource} 'unsafe-inline'`,
      `script-src 'nonce-${nonce}'`,
    ].join('; ');

    return `<!doctype html>
<html lang="en" data-theme="${initialTheme}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta http-equiv="Content-Security-Policy" content="${csp}" />
  <title>Lemmata Workbench</title>
  <link rel="stylesheet" href="${styleUri.toString()}" />
</head>
<body>
  <div id="root" data-initial-tab="${initialView}" data-initial-theme="${initialTheme}" data-host="vscode"></div>
  <script nonce="${nonce}" src="${scriptUri.toString()}"></script>
</body>
</html>`;
  }

  private async handleMessage(
    webview: vscode.Webview,
    msg: WebviewIncomingMessage,
  ): Promise<void> {
    if (!msg || typeof msg.type !== 'string') return;

    if (msg.type === 'rpc' && typeof msg.id === 'number' && typeof msg.method === 'string') {
      const ws = this.currentWorkspaceRoot;
      if (!ws || !this.bridge) {
        void webview.postMessage({
          type: 'rpc:error',
          id: msg.id,
          error: 'No active workspace',
        });
        return;
      }

      if (msg.method === 'host.resolveAssetUri') {
        const rel = typeof msg.params?.path === 'string' ? msg.params.path : '';
        const uri = toWebviewAssetUri(webview, ws, rel);
        void webview.postMessage({
          type: 'rpc:result',
          id: msg.id,
          result: { uri },
        });
        return;
      }

      if (msg.method === 'host.openFile') {
        const rel = typeof msg.params?.path === 'string' ? msg.params.path : '';
        const line = typeof msg.params?.line === 'number' ? msg.params.line : undefined;
        await this.openWorkspaceFile(rel, line);
        void webview.postMessage({
          type: 'rpc:result',
          id: msg.id,
          result: { ok: true },
        });
        return;
      }

      try {
        const rawResult = await this.bridge.call(msg.method, msg.params ?? {});
        const hydrated = hydrateRpcPayloadUris(msg.method, rawResult, webview, ws);
        void webview.postMessage({
          type: 'rpc:result',
          id: msg.id,
          result: hydrated,
        });
      } catch (err) {
        void webview.postMessage({
          type: 'rpc:error',
          id: msg.id,
          error: err instanceof Error ? err.message : String(err),
        });
      }
      return;
    }

    if (msg.type === 'openFile' && typeof msg.path === 'string') {
      await this.openWorkspaceFile(msg.path, msg.line);
      return;
    }

    if (msg.type === 'resolveAssetUri' && typeof msg.id === 'number' && typeof msg.path === 'string') {
      const ws = this.currentWorkspaceRoot;
      const uri = ws ? toWebviewAssetUri(webview, ws, msg.path) : null;
      void webview.postMessage({
        type: 'rpc:result',
        id: msg.id,
        result: { uri },
      });
    }
  }

  private async openWorkspaceFile(rawPath: string, line?: number): Promise<void> {
    const ws = this.currentWorkspaceRoot;
    if (!ws) return;
    const resolved = resolveWorkspaceConfinedFile(ws, rawPath);
    if (!resolved) {
      void vscode.window.showWarningMessage(
        `Lemmata: Refused to open path outside workspace (${rawPath}).`,
      );
      return;
    }
    if (!fs.existsSync(resolved)) {
      void vscode.window.showWarningMessage(
        `Lemmata: File not found in workspace (${path.basename(resolved)}).`,
      );
      return;
    }
    const uri = vscode.Uri.file(resolved);
    const ext = path.extname(resolved).toLowerCase();

    if (line && line > 0 && TEXT_LINE_EXTS.has(ext)) {
      const zeroLine = Math.max(0, Math.floor(line) - 1);
      const pos = new vscode.Position(zeroLine, 0);
      await vscode.window.showTextDocument(uri, {
        viewColumn: vscode.ViewColumn.Beside,
        selection: new vscode.Range(pos, pos),
        preserveFocus: false,
      });
      return;
    }

    await vscode.commands.executeCommand('vscode.open', uri, {
      viewColumn: vscode.ViewColumn.Beside,
    });
  }

  private setupWatchers(workspaceRoot: string): void {
    this.clearWatchers();
    const patterns = [
      'knowledge/claims/*.md',
      '.research/runs/**',
      'runs/runs.jsonl',
      '.research/cluster_jobs.json',
      '.research/proposals/*.json',
      'conventions.yaml',
    ];

    const triggerRefresh = () => {
      if (this.refreshTimer) clearTimeout(this.refreshTimer);
      this.refreshTimer = setTimeout(() => {
        if (this.panel) {
          void this.panel.webview.postMessage({ type: 'host:refresh' });
        }
      }, 250);
    };

    for (const glob of patterns) {
      const watcher = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(workspaceRoot, glob),
      );
      watcher.onDidChange(triggerRefresh);
      watcher.onDidCreate(triggerRefresh);
      watcher.onDidDelete(triggerRefresh);
      this.watchers.push(watcher);
    }
  }

  private clearWatchers(): void {
    if (this.refreshTimer) {
      clearTimeout(this.refreshTimer);
      this.refreshTimer = null;
    }
    for (const w of this.watchers) {
      w.dispose();
    }
    this.watchers = [];
  }

  public dispose(): void {
    this.clearWatchers();
    if (this.bridge) {
      this.bridge.dispose();
      this.bridge = null;
    }
    if (this.panel) {
      this.panel.dispose();
      this.panel = null;
    }
    for (const d of this.disposables) {
      d.dispose();
    }
    this.disposables = [];
  }
}

export function activate(context: vscode.ExtensionContext): void {
  const manager = new WorkbenchPanelManager(context);
  context.subscriptions.push(manager);

  context.subscriptions.push(
    vscode.commands.registerCommand('lemmata.openKnowledgeMap', () => {
      void manager.open({ view: 'knowledge' });
    }),
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('lemmata.openComputeMatrix', () => {
      void manager.open({ view: 'compute' });
    }),
  );

  context.subscriptions.push(
    vscode.window.registerUriHandler({
      handleUri(uri: vscode.Uri) {
        const params = new URLSearchParams(uri.query);
        const view = normalizeView(params.get('view') ?? params.get('tab'));
        const workspace = params.get('workspace') ?? undefined;
        const focusId = params.get('focus') ?? undefined;
        const studyId = params.get('study') ?? undefined;
        void manager.open({ view, workspace, focusId, studyId, fromUri: true });
      },
    }),
  );
}

export function deactivate(): void {
}
