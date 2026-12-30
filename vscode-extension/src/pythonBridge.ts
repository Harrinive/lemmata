import { ChildProcessWithoutNullStreams, spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import readline from 'node:readline';

interface Waiter {
  resolve: (value: unknown) => void;
  reject: (err: Error) => void;
}

interface PendingRequest {
  waiters: Waiter[];
  timer: NodeJS.Timeout;
}

interface QueuedRequest {
  method: string;
  params: Record<string, unknown>;
  coalesceKey: string | null;
  priority: 'interactive' | 'mutation' | 'background';
  waiters: Waiter[];
}

const INTERACTIVE_READ_METHODS = new Set([
  'studies.detail',
  'data.slice',
  'data.inspect_file',
  'studies.compare',
  'studies.run_inspector',
  'runs.diff',
]);

const BACKGROUND_READ_METHODS = new Set([
  'workbench.overview',
  'cluster.status',
  'studies.list',
  'studies.progress',
  'kg.graph',
  'activity.list',
]);

function classifyRpcPriority(method: string): 'interactive' | 'mutation' | 'background' {
  if (INTERACTIVE_READ_METHODS.has(method)) return 'interactive';
  if (BACKGROUND_READ_METHODS.has(method)) return 'background';
  return 'mutation';
}

interface PythonCandidate {
  command: string;
  argsPrefix: string[];
  label: string;
  extraPythonPath?: string[];
}

const BRIDGE_SCRIPT = `
import json
import sys
from pathlib import Path

from lemmata_cli.view_server import dispatch_canvas_rpc, sanitize_json_payload

ws = Path(sys.argv[1]).expanduser().resolve()
sys.stdout.write(json.dumps({"ready": True, "workspace": str(ws)}) + "\\n")
sys.stdout.flush()

for raw in sys.stdin:
    line = raw.strip()
    if not line:
        continue
    req_id = None
    try:
        msg = json.loads(line)
        req_id = msg.get("id")
        method = str(msg.get("method") or "")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        result = dispatch_canvas_rpc(ws, method, params)
        out = {"id": req_id, "result": sanitize_json_payload(result)}
    except Exception as exc:
        out = {"id": req_id, "error": str(exc)}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, allow_nan=False) + "\\n")
    sys.stdout.flush()
`.trim();

const POSIX_SHELL_RE = /^(?:sh|bash|zsh|dash|ash|ksh)$/;
const SHELL_EXEC_RE = /(?:^|\s)(?:'''exec'|exec)\s+(?:'([^']+)'|"([^"]+)"|(\S+))/;
const PYTHON_BIN_NAMES = ['python', 'python3', 'python.exe'] as const;

function isExistingFile(filePath: string): boolean {
  try {
    return fs.statSync(filePath).isFile();
  } catch {
    return false;
  }
}

function executableSearchDirs(): string[] {
  const dirs: string[] = [];
  const seen = new Set<string>();
  const envDirs = (process.env.PATH ?? '').split(path.delimiter);
  const standardDirs = [
    path.join(os.homedir(), '.local', 'bin'),
    '/opt/homebrew/bin',
    '/usr/local/bin',
  ];

  for (const rawDir of [...envDirs, ...standardDirs]) {
    const dir = rawDir.trim();
    if (!dir) continue;
    const normalized = path.resolve(dir);
    if (seen.has(normalized)) continue;
    seen.add(normalized);
    dirs.push(normalized);
  }
  return dirs;
}

function findExecutables(binName: string): string[] {
  const found: string[] = [];
  for (const dir of executableSearchDirs()) {
    const candidate = path.join(dir, binName);
    if (isExistingFile(candidate)) {
      found.push(candidate);
    }
  }
  return found;
}

interface AcpiraWorkbenchConfig {
  pythonPath: string;
  extraPythonPath: string[];
}

function readAcpiraWorkbenchConfig(): AcpiraWorkbenchConfig | null {
  const acpiraHome = process.env.ACPIRA_HOME?.trim() || path.join(os.homedir(), '.acpira');
  const metadataPath = path.join(acpiraHome, 'plugins', 'lemmata', 'workspace_bin.json');
  let raw: unknown;
  try {
    raw = JSON.parse(fs.readFileSync(metadataPath, 'utf8'));
  } catch {
    return null;
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return null;
  }

  const record = raw as Record<string, unknown>;
  const extraPythonPath = Array.isArray(record.pythonpath)
    ? record.pythonpath
        .filter((entry): entry is string => typeof entry === 'string')
        .map((entry) => entry.trim())
        .filter((entry) => entry.length > 0)
    : [];

  let pythonPath: string | null = null;
  if (typeof record.venv_bin === 'string' && record.venv_bin.trim()) {
    const venvBin = path.resolve(record.venv_bin.trim());
    for (const name of PYTHON_BIN_NAMES) {
      const candidate = path.join(venvBin, name);
      if (isExistingFile(candidate)) {
        pythonPath = candidate;
        break;
      }
    }
  }
  if (!pythonPath && typeof record.venv_python === 'string' && record.venv_python.trim()) {
    const candidate = path.resolve(record.venv_python.trim());
    if (isExistingFile(candidate)) {
      pythonPath = candidate;
    }
  }
  return pythonPath ? { pythonPath, extraPythonPath } : null;
}

function extractShebangPython(scriptPath: string): string | null {
  let fd: number | null = null;
  try {
    fd = fs.openSync(scriptPath, 'r');
    const buf = Buffer.alloc(512);
    const bytes = fs.readSync(fd, buf, 0, 512, 0);
    const lines = buf.subarray(0, bytes).toString('utf8').split(/\r?\n/);
    const firstLine = lines[0] ?? '';
    if (!firstLine.startsWith('#!')) return null;

    const parts = firstLine.slice(2).trim().split(/\s+/);
    const interp = parts[0] ?? '';
    const interpBase = path.basename(interp);

    if (interpBase === 'env') {
      const target = parts.slice(1).find((part) => !part.startsWith('-'));
      if (!target) return null;
      const targetBase = path.basename(target);
      if (/python/i.test(targetBase)) {
        return path.isAbsolute(target) && !isExistingFile(target) ? null : target;
      }
      if (!POSIX_SHELL_RE.test(targetBase)) {
        return null;
      }
    } else if (/python/i.test(interpBase)) {
      return isExistingFile(interp) ? interp : null;
    } else if (!POSIX_SHELL_RE.test(interpBase)) {
      return null;
    }

    for (const line of lines.slice(1)) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith('#')) continue;
      const match = trimmed.match(SHELL_EXEC_RE);
      const candidate = match?.[1] ?? match?.[2] ?? match?.[3];
      if (candidate && /python/i.test(path.basename(candidate)) && isExistingFile(candidate)) {
        return candidate;
      }
    }
  } catch {
    return null;
  } finally {
    if (fd !== null) {
      try {
        fs.closeSync(fd);
      } catch {
      }
    }
  }
  return null;
}

function extractLemmataInterpreters(lemmataBin: string): string[] {
  const interpreters: string[] = [];
  const shebangPy = extractShebangPython(lemmataBin);
  if (shebangPy) {
    interpreters.push(shebangPy);
  }
  try {
    const realDir = path.dirname(fs.realpathSync(lemmataBin));
    for (const name of PYTHON_BIN_NAMES) {
      const sibling = path.join(realDir, name);
      if (isExistingFile(sibling)) {
        interpreters.push(sibling);
        break;
      }
    }
  } catch {
  }
  return interpreters;
}

function* buildCandidates(
  workspaceRoot: string,
  extensionPath: string,
  explicitPythonPath?: string,
): Generator<PythonCandidate> {
  const findVenvPython = (baseDir: string): { full: string; rel: string } | null => {
    for (const rel of [
      path.join('.venv', 'bin', 'python'),
      path.join('.venv', 'bin', 'python3'),
      path.join('.venv', 'Scripts', 'python.exe'),
    ]) {
      const full = path.join(baseDir, rel);
      if (isExistingFile(full)) {
        return { full, rel };
      }
    }
    return null;
  };

  if (explicitPythonPath && explicitPythonPath.trim()) {
    yield { command: explicitPythonPath.trim(), argsPrefix: [], label: 'configured pythonPath' };
  }

  const dataHome = path.join(os.homedir(), '.local', 'share');
  try {
    const python = fs.readFileSync(path.join(dataHome, 'lemmata', 'vscode-python'), 'utf8').trim();
    if (path.isAbsolute(python) && isExistingFile(python)) {
      yield { command: python, argsPrefix: ['-I'], label: 'shared Lemmata Python' };
    }
  } catch {
  }

  const toolDir = process.env.UV_TOOL_DIR || path.join(
    (process.platform === 'win32' ? process.env.APPDATA : process.env.XDG_DATA_HOME) || dataHome,
    'uv', 'tools',
  );
  const toolPython = path.join(
    toolDir, 'lemmata', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python',
  );
  if (path.isAbsolute(toolPython) && isExistingFile(toolPython)) {
    yield { command: toolPython, argsPrefix: ['-I'], label: 'uv tool lemmata' };
  }

  const wsVenv = findVenvPython(workspaceRoot);
  if (wsVenv) {
    yield { command: wsVenv.full, argsPrefix: [], label: `workspace ${wsVenv.rel}` };
  }

  const acpiraConfig = readAcpiraWorkbenchConfig();
  if (acpiraConfig) {
    yield {
      command: acpiraConfig.pythonPath,
      argsPrefix: [],
      label: 'acpira workspace_bin.json',
      extraPythonPath: acpiraConfig.extraPythonPath,
    };
  }

  for (const binName of process.platform === 'win32' ? ['lemmata.exe', 'lemmata.cmd', 'lemmata'] : ['lemmata']) {
    for (const lemmataBin of findExecutables(binName)) {
      for (const interpreter of extractLemmataInterpreters(lemmataBin)) {
        yield { command: interpreter, argsPrefix: [], label: `lemmata CLI (${lemmataBin})` };
      }
    }
  }

  const repoRoot = path.resolve(extensionPath, '..');
  if (isExistingFile(path.join(repoRoot, 'pyproject.toml'))) {
    const repoVenv = findVenvPython(repoRoot);
    if (repoVenv) {
      yield { command: repoVenv.full, argsPrefix: [], label: 'repo .venv python' };
    }

    const uvBin =
      (process.platform === 'win32' ? findExecutables('uv.exe')[0] : undefined) ??
      findExecutables('uv')[0];
    if (uvBin) {
      yield { command: uvBin, argsPrefix: ['run', '--project', repoRoot, 'python'], label: 'uv run repo python' };
    }
  }

  if (process.platform === 'win32') {
    yield { command: 'python', argsPrefix: [], label: 'system python' };
  }
  yield { command: 'python3', argsPrefix: [], label: 'system python3' };
}

export class PythonWorkbenchBridge {
  private workspaceRoot: string;
  private readonly extensionPath: string;
  private explicitPythonPath?: string;

  private proc: ChildProcessWithoutNullStreams | null = null;
  private activeSpawningChild: ChildProcessWithoutNullStreams | null = null;
  private startPromise: Promise<void> | null = null;
  private generation = 0;
  private nextId = 1;
  private inFlightId: number | null = null;
  private pending = new Map<number, PendingRequest>();
  private queue: QueuedRequest[] = [];

  constructor(workspaceRoot: string, extensionPath: string, explicitPythonPath?: string) {
    this.workspaceRoot = path.resolve(workspaceRoot);
    this.extensionPath = path.resolve(extensionPath);
    this.explicitPythonPath = explicitPythonPath;
  }

  public getWorkspaceRoot(): string {
    return this.workspaceRoot;
  }

  public setWorkspace(workspaceRoot: string, explicitPythonPath?: string): void {
    const resolved = path.resolve(workspaceRoot);
    if (resolved === this.workspaceRoot && explicitPythonPath === this.explicitPythonPath) {
      return;
    }
    this.workspaceRoot = resolved;
    this.explicitPythonPath = explicitPythonPath;
    this.dispose();
  }

  public async call<T = unknown>(method: string, params: Record<string, unknown> = {}): Promise<T> {
    const gen = this.generation;
    await this.ensureStarted();
    if (gen !== this.generation) {
      throw new Error('Workbench bridge workspace changed');
    }
    const proc = this.proc;
    if (!proc || proc.killed || !proc.stdin.writable) {
      throw new Error('Workbench Python bridge is not running');
    }

    const priority = classifyRpcPriority(method);
    const coalesceKey = priority === 'mutation' ? null : `${method}\0${JSON.stringify(params)}`;

    return new Promise<T>((resolve, reject) => {
      const waiter: Waiter = {
        resolve: (val) => resolve(val as T),
        reject,
      };

      // Coalesce duplicate read-only requests that are still waiting in the queue
      // after the most recent queued mutation (never coalescing across a mutation).
      if (coalesceKey !== null) {
        for (let i = this.queue.length - 1; i >= 0; i--) {
          const item = this.queue[i];
          if (item.priority === 'mutation') break;
          if (item.coalesceKey === coalesceKey) {
            item.waiters.push(waiter);
            return;
          }
        }
      }

      const entry: QueuedRequest = {
        method,
        params,
        coalesceKey,
        priority,
        waiters: [waiter],
      };

      // Allow user-interactive reads (e.g. clicking a study or slicing HDF5) to jump
      // ahead of queued background refreshes without ever jumping ahead of a mutation.
      if (priority === 'interactive') {
        let insertAt = this.queue.length;
        for (let i = this.queue.length - 1; i >= 0; i--) {
          if (this.queue[i].priority !== 'background') break;
          insertAt = i;
        }
        this.queue.splice(insertAt, 0, entry);
      } else {
        this.queue.push(entry);
      }

      this.pumpQueue();
    });
  }

  private pumpQueue(): void {
    if (this.inFlightId !== null) return;
    const next = this.queue.shift();
    if (!next) return;

    const proc = this.proc;
    if (!proc || proc.killed || !proc.stdin.writable) {
      const err = new Error('Workbench Python bridge is not running');
      for (const w of next.waiters) w.reject(err);
      this.pumpQueue();
      return;
    }

    const id = this.nextId++;
    this.inFlightId = id;
    const payload = JSON.stringify({ id, method: next.method, params: next.params }) + '\n';

    const timer = setTimeout(() => {
      const entry = this.pending.get(id);
      if (!entry) return;
      this.pending.delete(id);
      if (this.inFlightId === id) {
        this.inFlightId = null;
      }
      const err = new Error(`RPC timeout calling ${next.method}`);
      for (const w of entry.waiters) w.reject(err);
      this.pumpQueue();
    }, 20_000);

    this.pending.set(id, {
      waiters: next.waiters,
      timer,
    });

    proc.stdin.write(payload, 'utf8', (err) => {
      if (err) {
        clearTimeout(timer);
        this.pending.delete(id);
        if (this.inFlightId === id) {
          this.inFlightId = null;
        }
        for (const w of next.waiters) w.reject(err);
        this.pumpQueue();
      }
    });
  }

  private async ensureStarted(): Promise<void> {
    if (this.proc && !this.proc.killed) {
      return;
    }
    if (this.startPromise) {
      return this.startPromise;
    }
    const gen = this.generation;
    const promise = this.spawnBestCandidate(gen).finally(() => {
      if (this.startPromise === promise) {
        this.startPromise = null;
      }
    });
    this.startPromise = promise;
    return promise;
  }

  private async spawnBestCandidate(gen: number): Promise<void> {
    const targetWorkspace = this.workspaceRoot;
    const targetPythonPath = this.explicitPythonPath;
    const candidates = buildCandidates(
      targetWorkspace,
      this.extensionPath,
      targetPythonPath,
    );
    const errors: string[] = [];

    const seen = new Set<string>();
    for (const candidate of candidates) {
      const key = JSON.stringify([candidate.command, candidate.argsPrefix, candidate.extraPythonPath ?? []]);
      if (seen.has(key)) continue;
      seen.add(key);

      if (gen !== this.generation) {
        throw new Error('Workbench bridge workspace changed during startup');
      }
      try {
        const proc = await this.trySpawnCandidate(candidate, targetWorkspace, gen);
        if (gen !== this.generation) {
          try {
            proc.stdin.end();
            proc.kill();
          } catch {
          }
          throw new Error('Workbench bridge workspace changed during startup');
        }
        this.attachProcess(proc, gen);
        return;
      } catch (err) {
        if (gen !== this.generation) {
          throw err instanceof Error ? err : new Error(String(err));
        }
        const msg = err instanceof Error ? err.message : String(err);
        errors.push(`${candidate.label}: ${msg}`);
      }
    }

    throw new Error(
      `Unable to start lemmata-cli Python bridge. Run lemmata install-vscode-extension or set lemmata.pythonPath. Tried: ${errors.join(' | ')}`,
    );
  }

  private trySpawnCandidate(
    candidate: PythonCandidate,
    workspaceRoot: string,
    gen: number,
  ): Promise<ChildProcessWithoutNullStreams> {
    return new Promise((resolve, reject) => {
      if (gen !== this.generation) {
        reject(new Error('Workbench bridge workspace changed during startup'));
        return;
      }
      const args = [...candidate.argsPrefix, '-u', '-c', BRIDGE_SCRIPT, workspaceRoot];
      const env: NodeJS.ProcessEnv = { ...process.env, PYTHONUNBUFFERED: '1' };
      if (candidate.extraPythonPath?.length) {
        const existing = env.PYTHONPATH;
        env.PYTHONPATH = existing
          ? [...candidate.extraPythonPath, existing].join(path.delimiter)
          : candidate.extraPythonPath.join(path.delimiter);
      }
      const child = spawn(candidate.command, args, {
        cwd: workspaceRoot,
        env,
        stdio: ['pipe', 'pipe', 'pipe'],
      });
      this.activeSpawningChild = child;

      let stderrBuf = '';
      let settled = false;

      const cleanupListeners = () => {
        clearTimeout(startupTimer);
        child.removeListener('error', onError);
        child.removeListener('exit', onExit);
        if (this.activeSpawningChild === child) {
          this.activeSpawningChild = null;
        }
      };

      const fail = (err: Error) => {
        if (settled) return;
        settled = true;
        cleanupListeners();
        try {
          child.kill();
        } catch {
        }
        reject(err);
      };

      const startupTimer = setTimeout(() => {
        fail(new Error('startup timed out'));
      }, 20_000);

      const onError = (err: Error) => fail(err);
      const onExit = (code: number | null) => {
        fail(new Error(`exited (${code ?? 'null'}): ${stderrBuf.trim().slice(0, 180)}`));
      };

      child.stderr.on('data', (chunk: Buffer) => {
        if (stderrBuf.length < 2000) {
          stderrBuf += chunk.toString('utf8');
        }
      });
      child.once('error', onError);
      child.once('exit', onExit);

      const rl = readline.createInterface({ input: child.stdout });
      rl.once('line', (line: string) => {
        rl.close();
        if (settled) return;
        if (gen !== this.generation) {
          fail(new Error('Workbench bridge workspace changed during startup'));
          return;
        }
        try {
          const parsed = JSON.parse(line) as { ready?: boolean };
          if (parsed.ready) {
            settled = true;
            cleanupListeners();
            resolve(child);
            return;
          }
        } catch {
        }
        fail(new Error(`unexpected handshake: ${line.slice(0, 120)}`));
      });
    });
  }

  private attachProcess(proc: ChildProcessWithoutNullStreams, gen: number): void {
    this.proc = proc;
    const rl = readline.createInterface({ input: proc.stdout });

    rl.on('line', (line: string) => {
      const trimmed = line.trim();
      if (!trimmed) return;
      try {
        const msg = JSON.parse(trimmed) as {
          id?: number | null;
          result?: unknown;
          error?: string;
        };
        if (typeof msg.id !== 'number') return;
        const entry = this.pending.get(msg.id);
        if (!entry) return;
        this.pending.delete(msg.id);
        if (this.inFlightId === msg.id) {
          this.inFlightId = null;
        }
        clearTimeout(entry.timer);
        if (msg.error) {
          const err = new Error(msg.error);
          for (const w of entry.waiters) w.reject(err);
        } else {
          for (const w of entry.waiters) w.resolve(msg.result);
        }
        this.pumpQueue();
      } catch {
      }
    });

    const onTerminate = (reason: string) => {
      rl.close();
      if (this.proc === proc) {
        this.proc = null;
      }
      if (this.generation !== gen) {
        return;
      }
      this.inFlightId = null;
      const err = new Error(reason);
      for (const [id, entry] of this.pending.entries()) {
        clearTimeout(entry.timer);
        for (const w of entry.waiters) w.reject(err);
        this.pending.delete(id);
      }
      const queued = this.queue.splice(0);
      for (const item of queued) {
        for (const w of item.waiters) w.reject(err);
      }
    };

    proc.once('exit', (code) => {
      onTerminate(`Workbench Python bridge exited (code ${code ?? 'unknown'})`);
    });
    proc.once('error', (err) => {
      onTerminate(`Workbench Python bridge error: ${err.message}`);
    });
  }

  public dispose(): void {
    this.generation += 1;
    this.startPromise = null;
    const spawning = this.activeSpawningChild;
    this.activeSpawningChild = null;
    if (spawning && !spawning.killed) {
      try {
        spawning.stdin.end();
        spawning.kill();
      } catch {
      }
    }
    const proc = this.proc;
    this.proc = null;
    if (proc && !proc.killed) {
      try {
        proc.stdin.end();
        proc.kill();
      } catch {
      }
    }
    this.inFlightId = null;
    const disposeErr = new Error('Workbench bridge disposed');
    for (const [id, entry] of this.pending.entries()) {
      clearTimeout(entry.timer);
      for (const w of entry.waiters) w.reject(disposeErr);
      this.pending.delete(id);
    }
    const queued = this.queue.splice(0);
    for (const item of queued) {
      for (const w of item.waiters) w.reject(disposeErr);
    }
  }
}
