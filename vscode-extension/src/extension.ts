import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import * as vscode from 'vscode';

import {
  ACPIRA_BRIDGE_REQUEST_COMMAND,
  AcpiraRelayController,
  isAcpiraRelayMethod,
} from './acpiraRelay';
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
type WindowPlacement = 'main' | 'new_window';

interface WebviewIncomingMessage {
  type: string;
  id?: number;
  method?: string;
  params?: Record<string, unknown>;
}

const IMAGE_EXTS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif']);
const TEXT_LINE_EXTS = new Set([
  '.md',
  '.tex',
  '.bib',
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

function parseWindowPlacement(raw: unknown): WindowPlacement | undefined {
  if (typeof raw !== 'string') return undefined;
  const normalized = raw.trim().toLowerCase();
  if (
    normalized === 'new_window' ||
    normalized === 'new' ||
    normalized === 'detach' ||
    normalized === 'standalone'
  ) {
    return 'new_window';
  }
  if (normalized === 'main' || normalized === 'dock' || normalized === 'inline') {
    return 'main';
  }
  return undefined;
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

function isExistingFile(targetPath: string): boolean {
  try {
    return fs.statSync(targetPath).isFile();
  } catch {
    return false;
  }
}

function hasLemmataProject(workspaceRoot: string): boolean {
  return (
    isExistingDirectory(path.join(workspaceRoot, 'lemmata')) ||
    isExistingFile(path.join(workspaceRoot, 'lemmata', 'config.yaml')) ||
    isExistingFile(path.join(workspaceRoot, 'lemmata', 'conventions.yaml')) ||
    isExistingFile(path.join(workspaceRoot, 'lemmata', 'runs.jsonl')) ||
    isExistingDirectory(path.join(workspaceRoot, '.lemmata'))
  );
}

function hasComputeRunsOrCluster(workspaceRoot: string): boolean {
  return (
    isExistingDirectory(path.join(workspaceRoot, '.lemmata', 'runs')) ||
    isExistingFile(path.join(workspaceRoot, '.lemmata', 'runs.sqlite')) ||
    isExistingFile(path.join(workspaceRoot, '.lemmata', 'cluster_jobs.json')) ||
    isExistingFile(path.join(workspaceRoot, 'lemmata', 'runs.jsonl'))
  );
}

function hasComputeWorkspace(workspaceRoot: string): boolean {
  return (
    hasComputeRunsOrCluster(workspaceRoot) ||
    isExistingFile(path.join(workspaceRoot, 'lemmata', 'config.yaml'))
  );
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
    return 'Core';
  }
  if (claim.priority === 'archived') return 'Archived';
  return 'Supporting';
}

function formatStatusBadge(status: string): string {
  const clean = status.trim().toLowerCase();
  if (!clean || clean === 'draft' || clean === 'working' || clean === 'proposed') return 'Draft';
  if (clean === 'accepted' || clean === 'verified') return 'Accepted';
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
  private readonly knowledgeStatusBarItem: vscode.StatusBarItem;
  private readonly knowledgeNewWindowStatusBarItem: vscode.StatusBarItem;
  private readonly computeStatusBarItem: vscode.StatusBarItem;
  private readonly computeNewWindowStatusBarItem: vscode.StatusBarItem;
  private indices: ClaimFileIndex[] = [];
  private projectFolderRoots: string[] = [];
  private folderWatchers: vscode.FileSystemWatcher[] = [];
  private readonly disposables: vscode.Disposable[] = [];
  private rebuildTimer: NodeJS.Timeout | null = null;

  constructor() {
    this.knowledgeStatusBarItem = vscode.window.createStatusBarItem(
      vscode.StatusBarAlignment.Right,
      101.2,
    );
    this.knowledgeStatusBarItem.text = '$(type-hierarchy) Knowledge Map';
    this.knowledgeStatusBarItem.command = 'lemmata.openKnowledgeMap';

    this.knowledgeNewWindowStatusBarItem = vscode.window.createStatusBarItem(
      vscode.StatusBarAlignment.Right,
      101.1,
    );
    this.knowledgeNewWindowStatusBarItem.text = '$(link-external)';
    this.knowledgeNewWindowStatusBarItem.command = 'lemmata.openKnowledgeMapNewWindow';
    this.knowledgeNewWindowStatusBarItem.tooltip =
      'Open Lemmata Knowledge Map in new window';

    this.computeStatusBarItem = vscode.window.createStatusBarItem(
      vscode.StatusBarAlignment.Right,
      100.2,
    );
    this.computeStatusBarItem.text = '$(graph) Compute & Data';
    this.computeStatusBarItem.command = 'lemmata.openComputeMatrix';
    this.computeStatusBarItem.tooltip = 'Open Lemmata Compute & Data in main window';

    this.computeNewWindowStatusBarItem = vscode.window.createStatusBarItem(
      vscode.StatusBarAlignment.Right,
      100.1,
    );
    this.computeNewWindowStatusBarItem.text = '$(link-external)';
    this.computeNewWindowStatusBarItem.command = 'lemmata.openComputeMatrixNewWindow';
    this.computeNewWindowStatusBarItem.tooltip =
      'Open Lemmata Compute & Data in new window';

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
      const dirGlobs = new Set(['lemmata/claims', 'lemmata', '.lemmata']);
      for (const glob of [
        'lemmata/claims/*.md',
        'lemmata/claims',
        'lemmata',
        'lemmata/config.yaml',
        'lemmata/conventions.yaml',
        '.lemmata',
        '.lemmata/cluster_jobs.json',
        'lemmata/runs.jsonl',
      ]) {
        const ignoreChange = dirGlobs.has(glob);
        const watcher = vscode.workspace.createFileSystemWatcher(
          new vscode.RelativePattern(folder, glob),
          false,
          ignoreChange,
          false,
        );
        if (!ignoreChange) {
          watcher.onDidChange(() => this.scheduleRebuild());
        }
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
    this.projectFolderRoots = folders
      .map((folder) => folder.uri.fsPath)
      .filter((fsPath) => hasLemmataProject(fsPath));

    const hasAnyKnowledgeDir = this.indices.some((idx) => idx.hasKnowledgeDir);
    const hasAnyLemmataProject = hasAnyKnowledgeDir || this.projectFolderRoots.length > 0;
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
    this.knowledgeStatusBarItem.tooltip = `Open Lemmata Knowledge Map in main window${claimSuffix} · ${shortcut}`;

    if (hasAnyLemmataProject) {
      this.knowledgeStatusBarItem.show();
      this.knowledgeNewWindowStatusBarItem.show();
      this.computeStatusBarItem.show();
      this.computeNewWindowStatusBarItem.show();
    } else {
      this.knowledgeStatusBarItem.hide();
      this.knowledgeNewWindowStatusBarItem.hide();
      this.computeStatusBarItem.hide();
      this.computeNewWindowStatusBarItem.hide();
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
        if (hasLemmataProject(folder.uri.fsPath)) return folder.uri.fsPath;
      }
    }
    const firstKnowledge = this.indices.find((idx) => idx.hasKnowledgeDir);
    if (firstKnowledge) return firstKnowledge.workspaceRoot;
    return this.projectFolderRoots[0] ?? null;
  }

  public resolvePreferredComputeWorkspace(preferredUri?: vscode.Uri | null): string | null {
    if (this.rebuildTimer) {
      this.rebuildNow();
    }
    const uri = preferredUri ?? resolveTargetUri();
    if (uri && uri.scheme === 'file') {
      const folder = vscode.workspace.getWorkspaceFolder(uri);
      if (folder && hasComputeWorkspace(folder.uri.fsPath)) {
        return folder.uri.fsPath;
      }
    }
    const folders = vscode.workspace.workspaceFolders ?? [];
    const runFolder = folders.find((f) => hasComputeRunsOrCluster(f.uri.fsPath));
    if (runFolder) return runFolder.uri.fsPath;
    const yamlFolder = folders.find((f) =>
      isExistingFile(path.join(f.uri.fsPath, 'lemmata', 'config.yaml')),
    );
    if (yamlFolder) return yamlFolder.uri.fsPath;
    return this.resolvePreferredWorkspace(preferredUri);
  }

  public dispose(): void {
    if (this.rebuildTimer) {
      clearTimeout(this.rebuildTimer);
      this.rebuildTimer = null;
    }
    this.clearWatchers();
    this.knowledgeStatusBarItem.dispose();
    this.knowledgeNewWindowStatusBarItem.dispose();
    this.computeStatusBarItem.dispose();
    this.computeNewWindowStatusBarItem.dispose();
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
    return payload;
  }

  if (method === 'studies.run_inspector') {
    const res = payload as { cards?: Array<Record<string, unknown>> };
    if (Array.isArray(res.cards)) {
      for (const card of res.cards) {
        const u = mapPath(card.figure_path);
        if (u) card.figure_url = u;
      }
    }
    return payload;
  }

  return payload;
}

type ComputeSubTab = 'overview' | 'data' | 'runs' | 'sweep';

function normalizeComputeSubTab(raw: unknown): ComputeSubTab | undefined {
  if (raw === 'overview' || raw === 'data' || raw === 'runs' || raw === 'sweep') {
    return raw;
  }
  return undefined;
}

interface OpenPanelOptions {
  view: WorkbenchView;
  workspace?: string;
  focusId?: string;
  studyId?: string;
  subTab?: ComputeSubTab;
  fromUri?: boolean;
  window?: WindowPlacement;
}

interface PendingNavigatePayload {
  view: WorkbenchView;
  focusId: string | null;
  studyId: string | null;
  subTab: ComputeSubTab | null;
  refresh: boolean;
}

interface ManagedPanel {
  readonly view: WorkbenchView;
  readonly panel: vscode.WebviewPanel;
  detached: boolean;
  suppressCleanupOnDispose: boolean;
  webviewReady: boolean;
  pendingNavigate: PendingNavigatePayload | null;
  pendingRefreshScope: 'progress' | 'full' | null;
}

const PANEL_META: Record<WorkbenchView, { viewType: string; title: string }> = {
  knowledge: { viewType: 'lemmata.knowledgeMap', title: 'Knowledge Map' },
  compute: { viewType: 'lemmata.computeMatrix', title: 'Compute & Data' },
};

function siblingViewOf(view: WorkbenchView): WorkbenchView {
  return view === 'knowledge' ? 'compute' : 'knowledge';
}

class WorkbenchPanelManager implements vscode.Disposable {
  private readonly panels: Record<WorkbenchView, ManagedPanel | null> = {
    knowledge: null,
    compute: null,
  };
  private readonly acpiraRelay: AcpiraRelayController;
  private bridge: PythonWorkbenchBridge | null = null;
  private watchers: vscode.FileSystemWatcher[] = [];
  private refreshTimer: NodeJS.Timeout | null = null;
  private pendingRefreshScope: 'progress' | 'full' | null = null;
  private currentWorkspaceRoot: string | null = null;
  private openQueue: Promise<void> = Promise.resolve();
  private disposables: vscode.Disposable[] = [];

  constructor(private readonly context: vscode.ExtensionContext) {
    this.acpiraRelay = new AcpiraRelayController({
      getRemoteName: () => vscode.env.remoteName,
      executeBridgeRequest: (workspacePath, req) =>
        vscode.commands.executeCommand(
          ACPIRA_BRIDGE_REQUEST_COMMAND,
          vscode.Uri.file(workspacePath),
          req,
        ),
      showMissingCompanionHint: (message, copyActionLabel, commandText) => {
        void vscode.window.showInformationMessage(message, copyActionLabel).then(
          (selection) => {
            if (selection === copyActionLabel) {
              void vscode.env.clipboard.writeText(commandText);
            }
          },
          () => undefined,
        );
      },
    });
    this.disposables.push(
      vscode.window.onDidChangeActiveColorTheme(() => {
        const theme = getThemeKind();
        for (const managed of this.getOpenPanels()) {
          void managed.panel.webview.postMessage({
            type: 'host:theme',
            theme,
          });
        }
      }),
    );
  }

  private getOpenPanels(): ManagedPanel[] {
    const out: ManagedPanel[] = [];
    if (this.panels.knowledge) out.push(this.panels.knowledge);
    if (this.panels.compute) out.push(this.panels.compute);
    return out;
  }

  private findTabGroupForPanel(managed: ManagedPanel): vscode.TabGroup | null {
    try {
      const viewType = PANEL_META[managed.view].viewType;
      for (const group of vscode.window.tabGroups.all) {
        for (const tab of group.tabs) {
          if (
            tab.input instanceof vscode.TabInputWebview &&
            (tab.input.viewType === viewType || tab.input.viewType.endsWith(`-${viewType}`))
          ) {
            return group;
          }
        }
      }
    } catch {
      return null;
    }
    return null;
  }

  private syncDetachedState(managed: ManagedPanel): void {
    if (!managed.detached) return;
    try {
      const groups = vscode.window.tabGroups.all;
      if (groups.length <= 1) {
        managed.detached = false;
        return;
      }
      const panelGroup = this.findTabGroupForPanel(managed);
      if (panelGroup && panelGroup === groups[0]) {
        managed.detached = false;
      }
    } catch {
      // Hosts without tabGroups support keep tracked detached state.
    }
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

  private deliverNavigation(
    managed: ManagedPanel,
    options: OpenPanelOptions,
    workspaceChanged: boolean,
  ): void {
    const shouldNavigate =
      workspaceChanged ||
      Boolean(options.focusId?.trim()) ||
      Boolean(options.studyId?.trim()) ||
      Boolean(options.subTab) ||
      Boolean(managed.pendingNavigate);
    if (!shouldNavigate) return;
    const preservePending = !workspaceChanged;
    const navPayload: PendingNavigatePayload = {
      view: options.view,
      focusId:
        options.focusId?.trim() ||
        (preservePending ? managed.pendingNavigate?.focusId : null) ||
        null,
      studyId:
        options.studyId?.trim() ||
        (preservePending ? managed.pendingNavigate?.studyId : null) ||
        null,
      subTab:
        options.subTab ??
        (preservePending ? managed.pendingNavigate?.subTab ?? null : null),
      refresh: workspaceChanged || Boolean(managed.pendingNavigate?.refresh),
    };
    if (managed.webviewReady) {
      void managed.panel.webview.postMessage({
        type: 'host:navigate',
        ...navPayload,
      });
    } else {
      managed.pendingNavigate = navPayload;
    }
  }

  public open(options: OpenPanelOptions): Promise<void> {
    const task = this.openQueue.then(
      () => this.openInternal(options),
      () => this.openInternal(options),
    );
    this.openQueue = task.catch(() => undefined);
    return task;
  }

  private async openInternal(options: OpenPanelOptions): Promise<void> {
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

    const cfg = vscode.workspace.getConfiguration('lemmata');
    const pythonPath = cfg.get<string>('pythonPath', '');
    const openInNewWindow = cfg.get<boolean>('openInNewWindow', true);
    const wantNewWindow =
      options.window !== undefined ? options.window === 'new_window' : openInNewWindow;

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

    if (workspaceChanged) {
      for (const openPanel of this.getOpenPanels()) {
        openPanel.panel.webview.options = {
          enableScripts: true,
          localResourceRoots: [mediaUri, wsUri],
        };
      }
      this.setupWatchers(requestedWs);
    }

    const existing = this.panels[options.view];
    const sibling = this.panels[siblingViewOf(options.view)];

    if (workspaceChanged && sibling) {
      const siblingNav: PendingNavigatePayload = {
        view: sibling.view,
        focusId: null,
        studyId: null,
        subTab: null,
        refresh: true,
      };
      if (sibling.webviewReady) {
        void sibling.panel.webview.postMessage({
          type: 'host:navigate',
          ...siblingNav,
        });
      } else {
        sibling.pendingNavigate = siblingNav;
      }
    }

    let recreatedFocusId: string | undefined;
    let recreatedStudyId: string | undefined;

    if (existing) {
      this.syncDetachedState(existing);

      if (options.window === 'new_window' && !existing.detached) {
        existing.panel.reveal(undefined, false);
        await new Promise<void>((resolve) => setTimeout(resolve, 40));
        if (this.panels[options.view] === existing) {
          try {
            await vscode.commands.executeCommand('workbench.action.moveEditorToNewWindow');
            if (this.panels[options.view] === existing) {
              existing.detached = true;
            }
          } catch {
            // Hosts without auxiliary window support keep the panel docked.
          }
          if (this.panels[options.view] === existing) {
            this.deliverNavigation(existing, options, workspaceChanged);
            return;
          }
        }
      } else if (options.window === 'main' && existing.detached) {
        existing.panel.reveal(undefined, false);
        await new Promise<void>((resolve) => setTimeout(resolve, 40));
        if (this.panels[options.view] === existing) {
          try {
            await vscode.commands.executeCommand('workbench.action.moveEditorToFirstGroup');
            await new Promise<void>((resolve) => setTimeout(resolve, 60));
            if (this.panels[options.view] === existing) {
              this.syncDetachedState(existing);
            }
          } catch {
            // Fall back to recreating the panel docked in the main window below.
          }
          if (this.panels[options.view] === existing && !existing.detached) {
            this.deliverNavigation(existing, options, workspaceChanged);
            return;
          }
          if (this.panels[options.view] === existing) {
            recreatedFocusId = existing.pendingNavigate?.focusId ?? undefined;
            recreatedStudyId = existing.pendingNavigate?.studyId ?? undefined;
            existing.suppressCleanupOnDispose = true;
            this.panels[options.view] = null;
            existing.panel.dispose();
          }
        }
      } else {
        existing.panel.reveal(undefined, false);
        this.deliverNavigation(existing, options, workspaceChanged);
        return;
      }
    }

    let targetColumn: vscode.ViewColumn = vscode.ViewColumn.One;
    let shouldDetachToNewWindow = false;
    let inheritedDetached = false;

    const currentSibling = this.panels[siblingViewOf(options.view)];
    if (currentSibling) {
      this.syncDetachedState(currentSibling);
    }

    if (wantNewWindow) {
      if (currentSibling && currentSibling.detached) {
        currentSibling.panel.reveal(undefined, false);
        await new Promise<void>((resolve) => setTimeout(resolve, 60));
        if (this.panels[currentSibling.view] === currentSibling) {
          targetColumn = vscode.ViewColumn.Active;
          inheritedDetached = true;
        } else {
          shouldDetachToNewWindow = true;
        }
      } else {
        targetColumn = vscode.ViewColumn.One;
        shouldDetachToNewWindow = true;
      }
    } else {
      targetColumn =
        currentSibling && !currentSibling.detached
          ? (currentSibling.panel.viewColumn ?? vscode.ViewColumn.One)
          : vscode.ViewColumn.One;
      shouldDetachToNewWindow = false;
      inheritedDetached = false;
    }

    const meta = PANEL_META[options.view];
    const panel = vscode.window.createWebviewPanel(
      meta.viewType,
      meta.title,
      targetColumn,
      {
        enableScripts: true,
        retainContextWhenHidden: true,
        localResourceRoots: [mediaUri, wsUri],
      },
    );

    const managed: ManagedPanel = {
      view: options.view,
      panel,
      detached: inheritedDetached,
      suppressCleanupOnDispose: false,
      webviewReady: false,
      pendingNavigate: null,
      pendingRefreshScope: null,
    };
    this.panels[options.view] = managed;

    panel.webview.html = this.renderHtml(
      panel.webview,
      options.view,
      getThemeKind(),
      options.focusId ?? recreatedFocusId,
      options.studyId ?? recreatedStudyId,
    );

    panel.onDidDispose(() => {
      if (this.panels[managed.view] === managed) {
        this.panels[managed.view] = null;
      }
      if (!managed.suppressCleanupOnDispose && this.getOpenPanels().length === 0) {
        this.currentWorkspaceRoot = null;
        this.clearWatchers();
        if (this.bridge) {
          this.bridge.dispose();
          this.bridge = null;
        }
      }
    });

    panel.onDidChangeViewState(() => {
      this.syncDetachedState(managed);
      if (managed.panel.visible && managed.webviewReady && managed.pendingRefreshScope) {
        const scope = managed.pendingRefreshScope;
        managed.pendingRefreshScope = null;
        void managed.panel.webview.postMessage({ type: 'host:refresh', scope });
      }
    });

    panel.webview.onDidReceiveMessage((msg: WebviewIncomingMessage) => {
      void this.handleMessage(managed, msg);
    });

    if (this.watchers.length === 0) {
      this.setupWatchers(requestedWs);
    }

    if (shouldDetachToNewWindow) {
      try {
        await vscode.commands.executeCommand('workbench.action.moveEditorToNewWindow');
        if (this.panels[options.view] === managed) {
          managed.detached = true;
        }
      } catch {
        // Hosts without auxiliary window support keep the panel docked.
      }
    }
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
    const pageTitle = PANEL_META[initialView].title;

    return `<!doctype html>
<html lang="en" data-theme="${initialTheme}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta http-equiv="Content-Security-Policy" content="${csp}" />
  <title>${escapeHtmlAttr(pageTitle)}</title>
  <link rel="stylesheet" href="${styleUri.toString()}" />
</head>
<body>
  <div id="root" data-initial-tab="${initialView}" data-initial-theme="${initialTheme}" data-host="vscode"${focusAttr}${studyAttr}></div>
  <script nonce="${nonce}" src="${scriptUri.toString()}"></script>
</body>
</html>`;
  }

  private async handleMessage(
    managed: ManagedPanel,
    msg: WebviewIncomingMessage,
  ): Promise<void> {
    if (!msg || typeof msg.type !== 'string') return;
    const webview = managed.panel.webview;

    if (!managed.webviewReady) {
      managed.webviewReady = true;
      if (managed.pendingNavigate) {
        const nav = managed.pendingNavigate;
        managed.pendingNavigate = null;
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
      try {
        if (msg.method === 'host.copyText') {
          const text = typeof msg.params?.text === 'string' ? msg.params.text : '';
          await vscode.env.clipboard.writeText(text);
          void webview.postMessage({
            type: 'rpc:result',
            id: msg.id,
            result: { ok: true },
          });
          return;
        }

        const ws = this.currentWorkspaceRoot;
        if (!ws || !this.bridge) {
          throw new Error('No active workspace');
        }

        if (msg.method === 'host.openView') {
          const view = normalizeView(
            typeof msg.params?.view === 'string' ? msg.params.view : undefined,
          );
          const focusId =
            typeof msg.params?.focusId === 'string' ? msg.params.focusId : undefined;
          const studyId =
            typeof msg.params?.studyId === 'string' ? msg.params.studyId : undefined;
          const subTab = normalizeComputeSubTab(msg.params?.subTab);
          const windowPlacement = parseWindowPlacement(msg.params?.window);
          await this.open({ view, workspace: ws, focusId, studyId, subTab, window: windowPlacement });
          void webview.postMessage({
            type: 'rpc:result',
            id: msg.id,
            result: { ok: true },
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
          const lineEnd = typeof msg.params?.lineEnd === 'number' ? msg.params.lineEnd : undefined;
          const anchor = typeof msg.params?.anchor === 'string' ? msg.params.anchor : undefined;
          const target =
            msg.params?.target === 'split' || msg.params?.target === 'window'
              ? msg.params.target
              : undefined;
          await this.openWorkspaceFile(managed, rel, line, lineEnd, anchor, target);
          void webview.postMessage({
            type: 'rpc:result',
            id: msg.id,
            result: { ok: true },
          });
          return;
        }

        if (isAcpiraRelayMethod(msg.method)) {
          const result = await this.acpiraRelay.handle(
            msg.method,
            msg.params ?? {},
            ws,
            this.bridge,
          );
          void webview.postMessage({
            type: 'rpc:result',
            id: msg.id,
            result,
          });
          return;
        }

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
  }

  private async openWorkspaceFile(
    sourceManaged: ManagedPanel,
    rawPath: string,
    line?: number,
    lineEnd?: number,
    anchor?: string,
    target?: 'split' | 'window',
  ): Promise<void> {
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
    this.syncDetachedState(sourceManaged);
    const isDetached = Boolean(sourceManaged?.detached);
    const targetColumn =
      target === 'split'
        ? vscode.ViewColumn.Beside
        : target === 'window'
          ? vscode.ViewColumn.Beside
          : isDetached
            ? vscode.ViewColumn.One
            : vscode.ViewColumn.Beside;

    if (TEXT_LINE_EXTS.has(ext)) {
      const doc = await vscode.workspace.openTextDocument(uri);
      let targetZeroLine: number | null = null;
      let matchedByAnchor = false;
      const trimmedAnchor = (anchor ?? '').trim();

      if (trimmedAnchor) {
        const findLineContaining = (needle: string): number => {
          for (let i = 0; i < doc.lineCount; i++) {
            if (doc.lineAt(i).text.includes(needle)) return i;
          }
          return -1;
        };
        const hasLabelWrapper = trimmedAnchor.includes('\\label{');
        let foundIdx = findLineContaining(
          hasLabelWrapper ? trimmedAnchor : `\\label{${trimmedAnchor}}`,
        );
        if (foundIdx < 0 && !hasLabelWrapper) {
          foundIdx = findLineContaining(trimmedAnchor);
        }
        if (foundIdx >= 0) {
          targetZeroLine = foundIdx;
          matchedByAnchor = true;
        }
      }

      if (targetZeroLine === null && typeof line === 'number' && Number.isFinite(line) && line > 0) {
        targetZeroLine = Math.max(0, Math.floor(line) - 1);
      }

      if (targetZeroLine !== null) {
        const maxLine = Math.max(0, doc.lineCount - 1);
        const startLine = Math.min(targetZeroLine, maxLine);
        const targetOneBased = targetZeroLine + 1;
        const rangeMatchesAnchor =
          !matchedByAnchor ||
          (typeof line === 'number' && Number.isFinite(line) && Math.floor(line) === targetOneBased);
        const validLineEnd =
          rangeMatchesAnchor &&
          typeof lineEnd === 'number' &&
          Number.isFinite(lineEnd) &&
          Math.floor(lineEnd) >= targetOneBased
            ? Math.min(Math.floor(lineEnd) - 1, maxLine)
            : null;
        const startPos = new vscode.Position(startLine, 0);
        const endPos =
          validLineEnd !== null
            ? new vscode.Position(validLineEnd, doc.lineAt(validLineEnd).text.length)
            : startPos;
        const range = new vscode.Range(startPos, endPos);
        const editor = await vscode.window.showTextDocument(doc, {
          viewColumn: targetColumn,
          selection: range,
          preserveFocus: false,
        });
        editor.revealRange(range, vscode.TextEditorRevealType.InCenterIfOutsideViewport);
        return;
      }

      await vscode.window.showTextDocument(doc, {
        viewColumn: targetColumn,
        preserveFocus: false,
      });
      return;
    }

    await vscode.commands.executeCommand('vscode.open', uri, {
      viewColumn: targetColumn,
      preview: target !== 'window',
    });
    if (target === 'window') {
      try {
        await vscode.commands.executeCommand('workbench.action.moveEditorToNewWindow');
      } catch {
        // Hosts without auxiliary window support keep the editor in the split pane.
      }
    }
  }

  private scheduleRefresh(scope: 'progress' | 'full'): void {
    if (scope === 'full') {
      this.pendingRefreshScope = 'full';
      if (this.refreshTimer) clearTimeout(this.refreshTimer);
      this.refreshTimer = setTimeout(() => this.flushRefresh(), 320);
      return;
    }

    // Coalesce rapid progress/activity writes without restarting an active timer
    // or downgrading a pending full refresh.
    if (this.pendingRefreshScope === 'full') {
      return;
    }
    this.pendingRefreshScope = 'progress';
    if (!this.refreshTimer) {
      this.refreshTimer = setTimeout(() => this.flushRefresh(), 800);
    }
  }

  private flushRefresh(): void {
    this.refreshTimer = null;
    const scope = this.pendingRefreshScope ?? 'full';
    this.pendingRefreshScope = null;

    for (const managed of this.getOpenPanels()) {
      if (!managed.webviewReady) continue;
      if (!managed.panel.visible) {
        if (managed.pendingRefreshScope !== 'full') {
          managed.pendingRefreshScope = scope;
        }
        continue;
      }
      managed.pendingRefreshScope = null;
      void managed.panel.webview.postMessage({ type: 'host:refresh', scope });
    }
  }

  private setupWatchers(workspaceRoot: string): void {
    this.clearWatchers();
    // Watch ONLY canonical non-WAL workspace files (never *.sqlite*, *-wal, or *-shm,
    // because read-only SQLite RPCs create/delete WAL sidecars and cause an infinite CPU loop).
    const fullPatterns = [
      'lemmata/claims/*.md',
      'lemmata/receipts/*.json',
      '.lemmata/receipts/*.json',
      'lemmata/runs.jsonl',
      'lemmata/figures.jsonl',
      'lemmata/views/*.yaml',
      'lemmata/views/*.yml',
      'lemmata/conventions.yaml',
      '.lemmata/events.jsonl',
      '.lemmata/runs/*.json',
      '.lemmata/cluster_jobs.json',
      '.lemmata/proposals/*.json',
      '.lemmata/change_history.json',
    ];
    const progressPatterns = [
      '.lemmata/progress/*.json',
      '.lemmata/activity.json',
    ];

    const addWatcher = (glob: string, scope: 'progress' | 'full') => {
      const watcher = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(workspaceRoot, glob),
      );
      const onEvent = () => this.scheduleRefresh(scope);
      watcher.onDidChange(onEvent);
      watcher.onDidCreate(onEvent);
      watcher.onDidDelete(onEvent);
      this.watchers.push(watcher);
    };

    for (const glob of fullPatterns) {
      addWatcher(glob, 'full');
    }
    for (const glob of progressPatterns) {
      addWatcher(glob, 'progress');
    }
  }

  private clearWatchers(): void {
    if (this.refreshTimer) {
      clearTimeout(this.refreshTimer);
      this.refreshTimer = null;
    }
    this.pendingRefreshScope = null;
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
    for (const managed of this.getOpenPanels()) {
      managed.panel.dispose();
    }
    this.panels.knowledge = null;
    this.panels.compute = null;
    for (const d of this.disposables) {
      d.dispose();
    }
    this.disposables = [];
  }
}

const CASE_INSENSITIVE_FS = process.platform === 'win32' || process.platform === 'darwin';
const PENDING_VIEW_REL_PATH = path.join('.lemmata', '.pending_vscode_view.json');
const PENDING_VIEW_GLOB = '.lemmata/.pending_vscode_view.json';
const MAX_CONSUMED_PENDING_TOKENS = 256;

interface PendingVSCodeViewRequest {
  readonly view: WorkbenchView;
  readonly workspace: string;
  readonly createdAt: number;
  readonly expiresAt: number;
  readonly token: string;
  readonly window: WindowPlacement;
}

function canonicalPathKey(targetPath: string): string {
  const canonical = resolveCanonicalPath(targetPath);
  return CASE_INSENSITIVE_FS ? canonical.toLowerCase() : canonical;
}

function parsePendingVSCodeView(raw: string): PendingVSCodeViewRequest | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return null;
  }
  const obj = parsed as Record<string, unknown>;
  const view = obj.view;
  if (view !== 'knowledge' && view !== 'compute') {
    return null;
  }
  const workspace = obj.workspace;
  if (typeof workspace !== 'string' || !workspace.trim()) {
    return null;
  }
  const token = obj.token;
  if (typeof token !== 'string' || !token.trim()) {
    return null;
  }
  const expiresAt = obj.expires_at;
  if (typeof expiresAt !== 'number' || !Number.isFinite(expiresAt)) {
    return null;
  }
  const createdAt =
    typeof obj.created_at === 'number' && Number.isFinite(obj.created_at) ? obj.created_at : 0;
  let windowPlacement: WindowPlacement = 'main';
  if (obj.window !== undefined && obj.window !== null) {
    const parsedWindow = parseWindowPlacement(obj.window);
    if (!parsedWindow) {
      return null;
    }
    windowPlacement = parsedWindow;
  }

  return {
    view,
    workspace: workspace.trim(),
    createdAt,
    expiresAt,
    token: token.trim(),
    window: windowPlacement,
  };
}

class ConsumedTokenCache {
  private readonly tokens = new Set<string>();

  public has(token: string): boolean {
    return this.tokens.has(token);
  }

  public add(token: string): void {
    if (!token) return;
    if (this.tokens.size >= MAX_CONSUMED_PENDING_TOKENS) {
      const oldest = this.tokens.values().next().value;
      if (oldest !== undefined) {
        this.tokens.delete(oldest);
      }
    }
    this.tokens.add(token);
  }
}

class PendingViewConsumer implements vscode.Disposable {
  private folderWatchers: vscode.FileSystemWatcher[] = [];
  private fsWatchers: fs.FSWatcher[] = [];
  private readonly disposables: vscode.Disposable[] = [];

  constructor(
    private readonly manager: WorkbenchPanelManager,
    private readonly consumedTokens: ConsumedTokenCache,
  ) {
    this.disposables.push(
      vscode.workspace.onDidChangeWorkspaceFolders(() => {
        this.setupWatchers();
        this.scanAllFolders();
      }),
      vscode.workspace.onDidGrantWorkspaceTrust(() => {
        this.scanAllFolders();
      }),
      vscode.window.onDidChangeWindowState((state) => {
        if (state.focused) {
          this.scanAllFolders();
        }
      }),
    );

    this.setupWatchers();
    this.scanAllFolders();
  }

  private clearWatchers(): void {
    for (const watcher of this.folderWatchers) {
      watcher.dispose();
    }
    this.folderWatchers = [];
    for (const fsw of this.fsWatchers) {
      try {
        fsw.close();
      } catch {
        // Ignore close errors.
      }
    }
    this.fsWatchers = [];
  }

  private watchLocalStateDirFs(folderRoot: string): void {
    const localStateDir = path.join(folderRoot, '.lemmata');
    try {
      if (fs.existsSync(localStateDir)) {
        const fsw = fs.watch(localStateDir, (_eventType, filename) => {
          if (!filename || filename === '.pending_vscode_view.json') {
            this.consumeForFolder(folderRoot);
          }
        });
        fsw.on('error', () => {
          // Ignore transient watcher errors (e.g., directory removed).
        });
        this.fsWatchers.push(fsw);
        return;
      }
      // If `.lemmata` does not exist yet, watch workspace root non-recursively so we catch its creation.
      const rootWatcher = fs.watch(folderRoot, (_eventType, filename) => {
        if (!filename || filename === '.lemmata') {
          if (fs.existsSync(localStateDir)) {
            this.consumeForFolder(folderRoot);
            this.setupWatchers();
          }
        }
      });
      rootWatcher.on('error', () => {
        // Ignore transient watcher errors.
      });
      this.fsWatchers.push(rootWatcher);
    } catch {
      // Ignore platforms/filesystems where fs.watch is unavailable.
    }
  }

  private setupWatchers(): void {
    this.clearWatchers();
    const folders = vscode.workspace.workspaceFolders ?? [];
    for (const folder of folders) {
      const folderRoot = folder.uri.fsPath;
      const watcher = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(folder, PENDING_VIEW_GLOB),
      );
      watcher.onDidCreate(() => this.consumeForFolder(folderRoot));
      watcher.onDidChange(() => this.consumeForFolder(folderRoot));
      this.folderWatchers.push(watcher);
      this.watchLocalStateDirFs(folderRoot);
    }
  }

  public scanAllFolders(): void {
    const folders = vscode.workspace.workspaceFolders ?? [];
    for (const folder of folders) {
      this.consumeForFolder(folder.uri.fsPath);
    }
  }

  private unlinkQuietly(filePath: string): void {
    try {
      fs.unlinkSync(filePath);
    } catch {
      // Ignore ENOENT or concurrent unlink.
    }
  }

  private consumeForFolder(folderRoot: string): void {
    const pendingPath = path.join(folderRoot, PENDING_VIEW_REL_PATH);
    let raw: string;
    try {
      raw = fs.readFileSync(pendingPath, 'utf-8');
    } catch {
      return;
    }

    const request = parsePendingVSCodeView(raw);
    if (!request) {
      this.unlinkQuietly(pendingPath);
      return;
    }

    if (request.expiresAt < Date.now() / 1000) {
      this.unlinkQuietly(pendingPath);
      return;
    }

    if (canonicalPathKey(request.workspace) !== canonicalPathKey(folderRoot)) {
      return;
    }

    if (this.consumedTokens.has(request.token)) {
      this.unlinkQuietly(pendingPath);
      return;
    }

    if (!vscode.workspace.isTrusted) {
      return;
    }

    this.consumedTokens.add(request.token);
    this.unlinkQuietly(pendingPath);
    void this.manager.open({
      view: request.view,
      workspace: folderRoot,
      window: request.window,
    });
  }

  public dispose(): void {
    this.clearWatchers();
    for (const d of this.disposables) {
      d.dispose();
    }
    this.disposables.length = 0;
  }
}

export function activate(context: vscode.ExtensionContext): void {
  const manager = new WorkbenchPanelManager(context);
  const claimIndex = new ClaimIndexController();
  const consumedTokens = new ConsumedTokenCache();
  const pendingViewConsumer = new PendingViewConsumer(manager, consumedTokens);
  context.subscriptions.push(manager, claimIndex, pendingViewConsumer);

  context.subscriptions.push(
    vscode.commands.registerCommand('lemmata.openKnowledgeMap', (uri?: unknown) => {
      const explicitUri = uri instanceof vscode.Uri ? uri : undefined;
      const workspace = explicitUri
        ? vscode.workspace.getWorkspaceFolder(explicitUri)?.uri.fsPath
        : claimIndex.resolvePreferredWorkspace() ?? undefined;
      void manager.open({ view: 'knowledge', workspace, window: 'main' });
    }),
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('lemmata.openKnowledgeMapNewWindow', (uri?: unknown) => {
      const explicitUri = uri instanceof vscode.Uri ? uri : undefined;
      const workspace = explicitUri
        ? vscode.workspace.getWorkspaceFolder(explicitUri)?.uri.fsPath
        : claimIndex.resolvePreferredWorkspace() ?? undefined;
      void manager.open({ view: 'knowledge', workspace, window: 'new_window' });
    }),
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('lemmata.openComputeMatrix', (uri?: unknown) => {
      const explicitUri = uri instanceof vscode.Uri ? uri : undefined;
      const workspace = explicitUri
        ? vscode.workspace.getWorkspaceFolder(explicitUri)?.uri.fsPath
        : claimIndex.resolvePreferredComputeWorkspace() ?? undefined;
      void manager.open({ view: 'compute', workspace, window: 'main' });
    }),
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('lemmata.openComputeMatrixNewWindow', (uri?: unknown) => {
      const explicitUri = uri instanceof vscode.Uri ? uri : undefined;
      const workspace = explicitUri
        ? vscode.workspace.getWorkspaceFolder(explicitUri)?.uri.fsPath
        : claimIndex.resolvePreferredComputeWorkspace() ?? undefined;
      void manager.open({ view: 'compute', workspace, window: 'new_window' });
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
        const workspace = params.get('workspace')?.trim() || undefined;
        const focusId = params.get('focus') ?? undefined;
        const studyId = params.get('study') ?? undefined;
        const token = params.get('token')?.trim() || '';
        const windowPlacement = parseWindowPlacement(params.get('window'));

        if (workspace && !isWithinOpenWorkspaceFolders(workspace)) {
          return;
        }
        if (token) {
          if (consumedTokens.has(token)) {
            return;
          }
          consumedTokens.add(token);
        }

        void manager.open({
          view,
          workspace,
          focusId,
          studyId,
          fromUri: true,
          window: windowPlacement,
        });
      },
    }),
  );
}

export function deactivate(): void {
}
