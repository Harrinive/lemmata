import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import * as vscode from 'vscode';

import {
  buildClaimFileIndex,
  lookupClaimsForPath,
  resolveCanonicalPath,
  resolveWorkspaceConfinedFile,
  type ClaimFileIndex,
  type ClaimRef,
} from './claimFileIndex';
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

function isWithinOpenWorkspaceFolders(targetDir: string): boolean {
  const folders = vscode.workspace.workspaceFolders;
  if (!folders || folders.length === 0) return false;
  const targetReal = resolveCanonicalPath(targetDir);
  return folders.some((folder) => {
    const folderReal = resolveCanonicalPath(folder.uri.fsPath);
    const rel = path.relative(folderReal, targetReal);
    return (
      rel === '' ||
      (rel !== '..' && !rel.startsWith(`..${path.sep}`) && !path.isAbsolute(rel))
    );
  });
}

function escapeHtmlAttr(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/"/g, '&quot;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function formatPriorityBadge(claim: ClaimRef): string {
  if (claim.priority === 'core') {
    return claim.spineOrder !== null ? `#${claim.spineOrder} Core` : 'Core';
  }
  if (claim.priority === 'exploratory') return 'Exploratory';
  if (claim.priority === 'archived') return 'Archived';
  return 'Supporting';
}

function formatStatusBadge(status: string): string {
  const clean = status.trim().toLowerCase();
  if (!clean) return 'Proposed';
  return clean.charAt(0).toUpperCase() + clean.slice(1);
}

function resolveTargetUri(explicitUri?: unknown): vscode.Uri | null {
  if (explicitUri instanceof vscode.Uri) {
    return explicitUri;
  }
  const editorUri = vscode.window.activeTextEditor?.document.uri;
  if (editorUri && editorUri.scheme === 'file') {
    return editorUri;
  }
  const input = vscode.window.tabGroups.activeTabGroup.activeTab?.input;
  if (
    input instanceof vscode.TabInputText ||
    input instanceof vscode.TabInputCustom ||
    input instanceof vscode.TabInputNotebook
  ) {
    return input.uri;
  }
  if (
    input instanceof vscode.TabInputTextDiff ||
    input instanceof vscode.TabInputNotebookDiff
  ) {
    return input.modified;
  }
  return editorUri ?? null;
}

interface ClaimQuickPickItem extends vscode.QuickPickItem {
  readonly claim: ClaimRef;
}

class ClaimIndexController implements vscode.Disposable {
  private readonly statusBarItem: vscode.StatusBarItem;
  private indices: ClaimFileIndex[] = [];
  private folderWatchers: vscode.FileSystemWatcher[] = [];
  private readonly disposables: vscode.Disposable[] = [];
  private rebuildTimer: NodeJS.Timeout | null = null;

  constructor() {
    this.statusBarItem = vscode.window.createStatusBarItem(
      vscode.StatusBarAlignment.Right,
      100,
    );
    this.statusBarItem.text = '$(type-hierarchy) Knowledge Map';
    this.statusBarItem.command = 'lemmata.openKnowledgeMap';

    this.disposables.push(
      vscode.workspace.onDidChangeWorkspaceFolders(() => {
        this.setupWatchers();
        this.scheduleRebuild();
      }),
    );

    this.setupWatchers();
    this.rebuildNow();
  }

  private clearWatchers(): void {
    for (const watcher of this.folderWatchers) {
      watcher.dispose();
    }
    this.folderWatchers = [];
  }

  private setupWatchers(): void {
    this.clearWatchers();
    const folders = vscode.workspace.workspaceFolders ?? [];
    for (const folder of folders) {
      for (const glob of ['knowledge/claims/*.md', 'knowledge/claims', 'knowledge']) {
        const watcher = vscode.workspace.createFileSystemWatcher(
          new vscode.RelativePattern(folder, glob),
        );
        watcher.onDidChange(() => this.scheduleRebuild());
        watcher.onDidCreate(() => this.scheduleRebuild());
        watcher.onDidDelete(() => this.scheduleRebuild());
        this.folderWatchers.push(watcher);
      }
    }
  }

  private scheduleRebuild(): void {
    if (this.rebuildTimer) {
      clearTimeout(this.rebuildTimer);
    }
    this.rebuildTimer = setTimeout(() => {
      this.rebuildTimer = null;
      this.rebuildNow();
    }, 150);
  }

  public rebuildNow(): void {
    if (this.rebuildTimer) {
      clearTimeout(this.rebuildTimer);
      this.rebuildTimer = null;
    }

    const folders = vscode.workspace.workspaceFolders ?? [];
    this.indices = folders.map((folder) => buildClaimFileIndex(folder.uri.fsPath));

    const hasAnyKnowledgeDir = this.indices.some((idx) => idx.hasKnowledgeDir);
    const totalClaims = this.indices.reduce((sum, idx) => sum + idx.claimCount, 0);
    const uriRecord: Record<string, true> = {};
    const knowledgeDirRecord: Record<string, true> = {};

    for (const idx of this.indices) {
      for (const mappedPath of idx.mappedPaths) {
        uriRecord[vscode.Uri.file(mappedPath).toString()] = true;
      }
      for (const dirPath of idx.knowledgeDirPaths) {
        knowledgeDirRecord[vscode.Uri.file(dirPath).toString()] = true;
      }
    }

    void vscode.commands.executeCommand(
      'setContext',
      'lemmata.hasKnowledgeGraph',
      hasAnyKnowledgeDir,
    );
    void vscode.commands.executeCommand(
      'setContext',
      'lemmata.mappedFileUris',
      uriRecord,
    );
    void vscode.commands.executeCommand(
      'setContext',
      'lemmata.knowledgeDirUris',
      knowledgeDirRecord,
    );

    const shortcut = process.platform === 'darwin' ? 'Cmd+Option+K' : 'Ctrl+Alt+K';
    const claimSuffix =
      totalClaims === 0
        ? ''
        : totalClaims === 1
          ? ' (1 claim)'
          : ` (${totalClaims} claims)`;
    this.statusBarItem.tooltip = `Open Lemmata Knowledge Map${claimSuffix} · ${shortcut}`;

    if (hasAnyKnowledgeDir) {
      this.statusBarItem.show();
    } else {
      this.statusBarItem.hide();
    }
  }

  public lookup(
    targetUri: vscode.Uri,
  ): { workspaceRoot: string; claims: readonly ClaimRef[] } | null {
    if (targetUri.scheme !== 'file') return null;
    if (this.rebuildTimer) {
      this.rebuildNow();
    }

    const directFolder = vscode.workspace.getWorkspaceFolder(targetUri);
    let matchedIndex: ClaimFileIndex | undefined;
    if (directFolder) {
      const folderCanonical = resolveCanonicalPath(directFolder.uri.fsPath);
      matchedIndex = this.indices.find(
        (idx) =>
          idx.workspaceRoot === directFolder.uri.fsPath ||
          resolveCanonicalPath(idx.workspaceRoot) === folderCanonical,
      );
    }

    if (!matchedIndex) {
      const targetCanonical = resolveCanonicalPath(targetUri.fsPath);
      let bestDepth = -1;
      for (const idx of this.indices) {
        const wsCanonical = resolveCanonicalPath(idx.workspaceRoot);
        const rel = path.relative(wsCanonical, targetCanonical);
        if (rel !== '' && rel !== '..' && !rel.startsWith(`..${path.sep}`) && !path.isAbsolute(rel)) {
          if (wsCanonical.length > bestDepth) {
            bestDepth = wsCanonical.length;
            matchedIndex = idx;
          }
        }
      }
    }

    if (!matchedIndex) return null;
    return {
      workspaceRoot: matchedIndex.workspaceRoot,
      claims: lookupClaimsForPath(matchedIndex, targetUri.fsPath),
    };
  }

  public resolvePreferredWorkspace(preferredUri?: vscode.Uri | null): string | null {
    if (this.rebuildTimer) {
      this.rebuildNow();
    }
    const uri = preferredUri ?? resolveTargetUri();
    if (uri && uri.scheme === 'file') {
      const folder = vscode.workspace.getWorkspaceFolder(uri);
      if (folder) {
        const folderCanonical = resolveCanonicalPath(folder.uri.fsPath);
        const match = this.indices.find(
          (idx) =>
            idx.hasKnowledgeDir &&
            (idx.workspaceRoot === folder.uri.fsPath ||
              resolveCanonicalPath(idx.workspaceRoot) === folderCanonical),
        );
        if (match) return match.workspaceRoot;
      }
    }
    const firstKg = this.indices.find((idx) => idx.hasKnowledgeDir);
    return firstKg ? firstKg.workspaceRoot : null;
  }

  public dispose(): void {
    if (this.rebuildTimer) {
      clearTimeout(this.rebuildTimer);
      this.rebuildTimer = null;
    }
    this.clearWatchers();
    this.statusBarItem.dispose();
    for (const d of this.disposables) {
      d.dispose();
    }
    this.disposables.length = 0;
  }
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

interface PendingNavigatePayload {
  view: WorkbenchView;
  focusId: string | null;
  studyId: string | null;
  refresh: boolean;
}

class WorkbenchPanelManager implements vscode.Disposable {
  private panel: vscode.WebviewPanel | null = null;
  private bridge: PythonWorkbenchBridge | null = null;
  private watchers: vscode.FileSystemWatcher[] = [];
  private refreshTimer: NodeJS.Timeout | null = null;
  private currentWorkspaceRoot: string | null = null;
  private webviewReady = false;
  private pendingNavigate: PendingNavigatePayload | null = null;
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
      const navPayload: PendingNavigatePayload = {
        view: options.view,
        focusId: options.focusId ?? null,
        studyId: options.studyId ?? null,
        refresh: workspaceChanged || Boolean(this.pendingNavigate?.refresh),
      };
      if (this.webviewReady) {
        void this.panel.webview.postMessage({
          type: 'host:navigate',
          ...navPayload,
        });
      } else {
        this.pendingNavigate = navPayload;
      }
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
    this.webviewReady = false;
    this.pendingNavigate = null;
    panel.webview.html = this.renderHtml(
      panel.webview,
      options.view,
      getThemeKind(),
      options.focusId,
      options.studyId,
    );

    panel.onDidDispose(() => {
      this.panel = null;
      this.currentWorkspaceRoot = null;
      this.webviewReady = false;
      this.pendingNavigate = null;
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
  }

  private renderHtml(
    webview: vscode.Webview,
    initialView: WorkbenchView,
    initialTheme: 'dark' | 'light',
    initialFocusId?: string,
    initialStudyId?: string,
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

    const focusAttr = initialFocusId?.trim()
      ? ` data-initial-focus="${escapeHtmlAttr(initialFocusId.trim())}"`
      : '';
    const studyAttr = initialStudyId?.trim()
      ? ` data-initial-study="${escapeHtmlAttr(initialStudyId.trim())}"`
      : '';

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
  <div id="root" data-initial-tab="${initialView}" data-initial-theme="${initialTheme}" data-host="vscode"${focusAttr}${studyAttr}></div>
  <script nonce="${nonce}" src="${scriptUri.toString()}"></script>
</body>
</html>`;
  }

  private async handleMessage(
    webview: vscode.Webview,
    msg: WebviewIncomingMessage,
  ): Promise<void> {
    if (!msg || typeof msg.type !== 'string') return;

    if (!this.webviewReady) {
      this.webviewReady = true;
      if (this.pendingNavigate) {
        const nav = this.pendingNavigate;
        this.pendingNavigate = null;
        void webview.postMessage({
          type: 'host:navigate',
          ...nav,
        });
      }
    }

    if (msg.type === 'webview:ready') {
      return;
    }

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
  const claimIndex = new ClaimIndexController();
  context.subscriptions.push(manager, claimIndex);

  context.subscriptions.push(
    vscode.commands.registerCommand('lemmata.openKnowledgeMap', (uri?: unknown) => {
      const explicitUri = uri instanceof vscode.Uri ? uri : undefined;
      const workspace = explicitUri
        ? vscode.workspace.getWorkspaceFolder(explicitUri)?.uri.fsPath
        : claimIndex.resolvePreferredWorkspace() ?? undefined;
      void manager.open({ view: 'knowledge', workspace });
    }),
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('lemmata.openComputeMatrix', () => {
      void manager.open({ view: 'compute' });
    }),
  );

  context.subscriptions.push(
    vscode.commands.registerCommand(
      'lemmata.revealFileInKnowledgeMap',
      async (uri?: unknown) => {
        const targetUri = resolveTargetUri(uri);
        if (!targetUri || targetUri.scheme !== 'file') {
          void vscode.window.showInformationMessage(
            'Lemmata: This file is not linked to any claim in the Knowledge Map.',
          );
          return;
        }

        const match = claimIndex.lookup(targetUri);
        if (!match || match.claims.length === 0) {
          void vscode.window.showInformationMessage(
            `Lemmata: "${path.basename(targetUri.fsPath)}" is not linked to any claim in the Knowledge Map.`,
          );
          return;
        }

        if (match.claims.length === 1) {
          await manager.open({
            view: 'knowledge',
            workspace: match.workspaceRoot,
            focusId: match.claims[0].id,
          });
          return;
        }

        const items: ClaimQuickPickItem[] = match.claims.map((claim) => {
          const roleText =
            claim.role === 'claim_file'
              ? 'Claim file'
              : claim.artifactRole
                ? `Linked artifact (${claim.artifactRole})`
                : 'Linked artifact';
          return {
            label: claim.title,
            description: `${formatPriorityBadge(claim)} · ${formatStatusBadge(claim.status)}`,
            detail: claim.cluster ? `${claim.cluster} · ${roleText}` : roleText,
            claim,
          };
        });

        const picked = await vscode.window.showQuickPick(items, {
          placeHolder: `Select a claim linked to ${path.basename(targetUri.fsPath)}`,
          matchOnDescription: true,
          matchOnDetail: true,
        });
        if (!picked) return;

        await manager.open({
          view: 'knowledge',
          workspace: match.workspaceRoot,
          focusId: picked.claim.id,
        });
      },
    ),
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
