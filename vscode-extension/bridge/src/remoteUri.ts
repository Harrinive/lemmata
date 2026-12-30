import * as path from 'node:path';

export interface UriLike {
  readonly scheme: string;
  readonly authority: string;
  readonly path: string;
  readonly fsPath?: string;
}

export interface ParsedSshAuthority {
  readonly host: string;
  readonly user?: string;
  readonly port?: number;
}

export interface ResolvedWorkspaceTarget {
  readonly cwd: string;
  readonly isRemote: boolean;
  readonly remoteName?: string;
  readonly remoteAuthority?: string;
  readonly ssh?: ParsedSshAuthority;
  readonly posixPath?: string;
}

export interface ConfinedWorkspaceMatch {
  readonly targetUri: UriLike;
  readonly folderUri: UriLike;
}

const SSH_REMOTE_PREFIX = 'ssh-remote+';
const HEX_PATTERN = /^[0-9a-fA-F]+$/;
const ASCII_DIGITS = /^[0-9]+$/;

function hasControlChars(value: string): boolean {
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i);
    if (code < 0x20 || code === 0x7f) {
      return true;
    }
  }
  return false;
}

function hasWhitespaceOrControl(value: string): boolean {
  return hasControlChars(value) || /\s/.test(value);
}

function hasPathControlChars(value: string): boolean {
  return value.includes('\0') || value.includes('\r') || value.includes('\n');
}

function safeDecodeComponent(value: string): string {
  if (!value.includes('%')) {
    return value;
  }
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

function isValidHost(host: string): boolean {
  if (!host || host.startsWith('-') || hasWhitespaceOrControl(host)) {
    return false;
  }
  if (host.includes('/') || host.includes('\\') || host.includes('@')) {
    return false;
  }
  return true;
}

function isValidUser(user: string): boolean {
  if (!user || hasWhitespaceOrControl(user)) {
    return false;
  }
  if (user.includes('/') || user.includes('\\') || user.includes('@')) {
    return false;
  }
  return true;
}

function isValidPort(port: number): boolean {
  return Number.isInteger(port) && port >= 1 && port <= 65535;
}

function stripOuterBrackets(host: string): string {
  if (host.startsWith('[') && host.endsWith(']') && host.length > 2) {
    return host.slice(1, -1);
  }
  return host;
}

/**
 * Normalize a remote POSIX path: leading `/`, collapsed `.`/`..`/`//`,
 * no trailing `/` except for root `/`, preserving literal spaces.
 */
export function normalizeRemotePosixPath(rawPath: string): string {
  if (!rawPath) {
    return '/';
  }
  const collapsed = '/' + rawPath.replace(/^\/+/, '');
  let normalized = path.posix.normalize(collapsed);
  if (normalized.length > 1) {
    normalized = normalized.replace(/\/+$/, '') || '/';
  }
  return normalized.startsWith('/') ? normalized : '/' + normalized;
}

function isWindowsDrivePath(rawPath: string): boolean {
  return /^\/?[A-Za-z]:(?:[\\/]|$)/.test(rawPath);
}

/**
 * Normalize a local file path from a `file://` URI or OS path string.
 */
export function normalizeLocalPath(rawPath: string): string {
  if (!rawPath) {
    return '';
  }
  if (isWindowsDrivePath(rawPath)) {
    const stripped = rawPath.startsWith('/') ? rawPath.slice(1) : rawPath;
    const drive = stripped.slice(0, 2).toUpperCase();
    const rest = stripped.slice(2).replace(/\\/g, '/');
    const normRest = normalizeRemotePosixPath(rest || '/');
    return `${drive}${normRest}`;
  }
  if (rawPath.includes('\\') && !rawPath.startsWith('/')) {
    return path.win32.normalize(rawPath).replace(/[\\/]+$/, '') || rawPath;
  }
  return normalizeRemotePosixPath(rawPath);
}

function localPathFromUri(uri: UriLike): string | null {
  const candidate = uri.fsPath && uri.fsPath.length > 0 ? uri.fsPath : uri.path;
  if (!candidate || hasPathControlChars(candidate)) {
    return null;
  }
  if (isWindowsDrivePath(candidate)) {
    return normalizeLocalPath(candidate);
  }
  return normalizeRemotePosixPath(candidate);
}

/**
 * Exact inverse of `format_vscode_ssh_remote_authority`:
 * parses `ssh-remote+<authority>` in both hex-encoded JSON (`{hostName, user?, port?}`)
 * and plain `[user@]host[:port]` (including IPv6 `[...]`) forms while preserving host case.
 */
export function parseVscodeSshRemoteAuthority(authority: string): ParsedSshAuthority | null {
  if (!authority || !authority.startsWith(SSH_REMOTE_PREFIX)) {
    return null;
  }
  const raw = authority.slice(SSH_REMOTE_PREFIX.length).trim();
  if (!raw) {
    return null;
  }

  // 1. Hex-encoded JSON descriptor emitted by VS Code Remote-SSH for uppercase hosts,
  // user/port, or special characters (including IPv6 colons).
  if (raw.length >= 2 && raw.length % 2 === 0 && HEX_PATTERN.test(raw)) {
    try {
      const decoded = Buffer.from(raw, 'hex').toString('utf8');
      const parsed: unknown = JSON.parse(decoded);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        const record = parsed as Record<string, unknown>;
        if (typeof record.hostName === 'string') {
          const host = stripOuterBrackets(record.hostName.trim());
          if (!isValidHost(host)) {
            return null;
          }

          let user: string | undefined;
          if (record.user !== undefined && record.user !== null) {
            if (typeof record.user !== 'string') {
              return null;
            }
            const trimmedUser = record.user.trim();
            if (trimmedUser) {
              if (!isValidUser(trimmedUser)) {
                return null;
              }
              user = trimmedUser;
            }
          }

          let port: number | undefined;
          if (record.port !== undefined && record.port !== null) {
            if (typeof record.port === 'number') {
              if (!isValidPort(record.port)) {
                return null;
              }
              port = record.port;
            } else if (typeof record.port === 'string' && ASCII_DIGITS.test(record.port.trim())) {
              const num = Number(record.port.trim());
              if (!isValidPort(num)) {
                return null;
              }
              port = num;
            } else {
              return null;
            }
          }

          return {
            host,
            ...(user !== undefined ? { user } : {}),
            ...(port !== undefined ? { port } : {}),
          };
        }
      }
    } catch {
      // Fall through: a plain lowercase hex-only host alias (e.g., "cafe") is valid.
    }
  }

  // 2. Plain `[user@]host[:port]` (or IPv6 `[...][:port]`) form.
  let user: string | undefined;
  let hostport = raw;
  const atIndex = raw.lastIndexOf('@');
  if (atIndex !== -1) {
    const rawUser = raw.slice(0, atIndex).split(':', 1)[0];
    const decodedUser = safeDecodeComponent(rawUser).trim();
    if (decodedUser) {
      if (!isValidUser(decodedUser)) {
        return null;
      }
      user = decodedUser;
    }
    hostport = raw.slice(atIndex + 1);
  }

  let rawHost: string;
  let port: number | undefined;

  if (hostport.startsWith('[')) {
    const endBracket = hostport.indexOf(']');
    if (endBracket <= 1) {
      return null;
    }
    rawHost = hostport.slice(1, endBracket);
    const remainder = hostport.slice(endBracket + 1);
    if (remainder) {
      if (!remainder.startsWith(':') || !ASCII_DIGITS.test(remainder.slice(1))) {
        return null;
      }
      const parsedPort = Number(remainder.slice(1));
      if (!isValidPort(parsedPort)) {
        return null;
      }
      port = parsedPort;
    }
  } else {
    const colonCount = (hostport.match(/:/g) ?? []).length;
    if (colonCount > 1) {
      // Bare IPv6 address without brackets (no port).
      rawHost = hostport;
    } else if (colonCount === 1) {
      const colonIndex = hostport.lastIndexOf(':');
      const right = hostport.slice(colonIndex + 1);
      if (!ASCII_DIGITS.test(right)) {
        return null;
      }
      const parsedPort = Number(right);
      if (!isValidPort(parsedPort)) {
        return null;
      }
      rawHost = hostport.slice(0, colonIndex);
      port = parsedPort;
    } else {
      rawHost = hostport;
    }
  }

  const host = stripOuterBrackets(safeDecodeComponent(rawHost).trim());
  if (!isValidHost(host)) {
    return null;
  }

  return {
    host,
    ...(user !== undefined ? { user } : {}),
    ...(port !== undefined ? { port } : {}),
  };
}

/**
 * Format parsed SSH target + POSIX path as Acpira canonical
 * `ssh://[user@]<host>[:port]<norm_posix_path>` preserving host case and literal spaces.
 */
export function formatAcpiraSshUri(parsed: ParsedSshAuthority, rawPosixPath: string): string | null {
  if (!isValidHost(parsed.host) || hasPathControlChars(rawPosixPath)) {
    return null;
  }
  if (parsed.user !== undefined && !isValidUser(parsed.user)) {
    return null;
  }
  if (parsed.port !== undefined && !isValidPort(parsed.port)) {
    return null;
  }

  const hostPart = parsed.host.includes(':') ? `[${parsed.host}]` : parsed.host;
  const userPart = parsed.user ? `${encodeURIComponent(parsed.user)}@` : '';
  const portPart = parsed.port !== undefined ? `:${parsed.port}` : '';
  const normPath = normalizeRemotePosixPath(rawPosixPath);
  return `ssh://${userPart}${hostPart}${portPart}${normPath}`;
}

/**
 * Convert a VS Code `vscode-remote://` or `file://` URI into an Acpira `cwd` target.
 */
export function vscodeUriToAcpiraCwd(uri: UriLike): ResolvedWorkspaceTarget | null {
  if (!uri || typeof uri.scheme !== 'string' || typeof uri.path !== 'string') {
    return null;
  }
  const scheme = uri.scheme.toLowerCase();
  if (hasPathControlChars(uri.path)) {
    return null;
  }

  if (scheme === 'vscode-remote') {
    const authority = typeof uri.authority === 'string' ? uri.authority : '';
    const posixPath = normalizeRemotePosixPath(uri.path);
    if (authority.startsWith(SSH_REMOTE_PREFIX)) {
      const ssh = parseVscodeSshRemoteAuthority(authority);
      if (!ssh) {
        return null;
      }
      const cwd = formatAcpiraSshUri(ssh, posixPath);
      if (!cwd) {
        return null;
      }
      return {
        cwd,
        isRemote: true,
        remoteName: 'ssh-remote',
        remoteAuthority: authority,
        ssh,
        posixPath,
      };
    }

    const plusIndex = authority.indexOf('+');
    const remoteName = plusIndex > 0 ? authority.slice(0, plusIndex) : authority || undefined;
    return {
      cwd: posixPath,
      isRemote: true,
      ...(remoteName ? { remoteName } : {}),
      ...(authority ? { remoteAuthority: authority } : {}),
      posixPath,
    };
  }

  if (scheme === 'file') {
    const authority = (uri.authority || '').toLowerCase();
    if (authority && authority !== 'localhost') {
      return null;
    }
    const localPath = localPathFromUri(uri);
    if (!localPath) {
      return null;
    }
    return {
      cwd: localPath,
      isRemote: false,
    };
  }

  return null;
}

function authoritiesMatch(scheme: string, a: string, b: string): boolean {
  if (scheme === 'file') {
    const normA = (a || '').toLowerCase();
    const normB = (b || '').toLowerCase();
    if ((!normA || normA === 'localhost') && (!normB || normB === 'localhost')) {
      return true;
    }
    return normA === normB;
  }

  if (a === b) {
    return true;
  }

  if (scheme === 'vscode-remote' && a.startsWith(SSH_REMOTE_PREFIX) && b.startsWith(SSH_REMOTE_PREFIX)) {
    const parsedA = parseVscodeSshRemoteAuthority(a);
    const parsedB = parseVscodeSshRemoteAuthority(b);
    if (!parsedA || !parsedB) {
      return false;
    }
    return (
      parsedA.host === parsedB.host &&
      (parsedA.user ?? '') === (parsedB.user ?? '') &&
      (parsedA.port ?? 0) === (parsedB.port ?? 0)
    );
  }

  return false;
}

function isNormalizedPathWithin(targetPath: string, folderPath: string, caseInsensitive: boolean): boolean {
  const t = caseInsensitive ? targetPath.toLowerCase() : targetPath;
  const f = caseInsensitive ? folderPath.toLowerCase() : folderPath;
  if (t === f) {
    return true;
  }
  if (f === '/' || /^[a-z]:\/$/.test(f)) {
    return t.startsWith(f);
  }
  return t.startsWith(`${f}/`);
}

/**
 * Verify that `target` is equal to or strictly nested within `folder`
 * under the same scheme and authority, preventing prefix confusion and `..` escapes.
 */
export function isUriWithinFolder(target: UriLike, folder: UriLike): boolean {
  if (!target || !folder) {
    return false;
  }
  const targetScheme = (target.scheme || '').toLowerCase();
  const folderScheme = (folder.scheme || '').toLowerCase();
  if (!targetScheme || targetScheme !== folderScheme) {
    return false;
  }
  if (!authoritiesMatch(targetScheme, target.authority || '', folder.authority || '')) {
    return false;
  }

  if (targetScheme === 'vscode-remote') {
    if (hasPathControlChars(target.path) || hasPathControlChars(folder.path)) {
      return false;
    }
    const normTarget = normalizeRemotePosixPath(target.path);
    const normFolder = normalizeRemotePosixPath(folder.path);
    return isNormalizedPathWithin(normTarget, normFolder, false);
  }

  if (targetScheme === 'file') {
    const normTarget = localPathFromUri(target);
    const normFolder = localPathFromUri(folder);
    if (!normTarget || !normFolder) {
      return false;
    }
    const caseInsensitive = isWindowsDrivePath(normTarget) || isWindowsDrivePath(normFolder);
    return isNormalizedPathWithin(normTarget, normFolder, caseInsensitive);
  }

  return false;
}

function matchPathAgainstFolders(
  rawPath: string,
  folders: readonly UriLike[],
  allowedSchemes?: ReadonlySet<string>,
): ConfinedWorkspaceMatch | null {
  if (!rawPath || hasPathControlChars(rawPath)) {
    return null;
  }

  let best: { match: ConfinedWorkspaceMatch; score: number } | null = null;
  for (const folder of folders) {
    const scheme = (folder.scheme || '').toLowerCase();
    if (allowedSchemes && !allowedSchemes.has(scheme)) {
      continue;
    }

    if (scheme === 'vscode-remote') {
      const normTarget = normalizeRemotePosixPath(rawPath);
      const normFolder = normalizeRemotePosixPath(folder.path);
      if (isNormalizedPathWithin(normTarget, normFolder, false)) {
        const candidate: UriLike = {
          scheme: folder.scheme,
          authority: folder.authority,
          path: normTarget,
        };
        if (!best || normFolder.length > best.score) {
          best = { match: { targetUri: candidate, folderUri: folder }, score: normFolder.length };
        }
      }
    } else if (scheme === 'file') {
      const normFolder = localPathFromUri(folder);
      if (!normFolder) {
        continue;
      }
      const normTarget = normalizeLocalPath(rawPath);
      const caseInsensitive = isWindowsDrivePath(normTarget) || isWindowsDrivePath(normFolder);
      if (isNormalizedPathWithin(normTarget, normFolder, caseInsensitive)) {
        const candidate: UriLike = {
          scheme: 'file',
          authority: folder.authority || '',
          path: isWindowsDrivePath(normTarget) ? `/${normTarget}` : normTarget,
          fsPath: normTarget,
        };
        if (!best || normFolder.length > best.score) {
          best = { match: { targetUri: candidate, folderUri: folder }, score: normFolder.length };
        }
      }
    }
  }

  return best ? best.match : null;
}

/**
 * Confine a caller-provided `workspaceUri` (or fallback `workspacePath`) to currently open
 * VS Code workspace folders.
 */
export function findConfinedWorkspaceFolder(
  target: UriLike | undefined,
  workspacePath: string | undefined,
  folders: readonly UriLike[],
): ConfinedWorkspaceMatch | null {
  if (!folders || folders.length === 0) {
    return null;
  }

  if (target) {
    let bestFolder: UriLike | null = null;
    let bestLen = -1;
    for (const folder of folders) {
      if (isUriWithinFolder(target, folder)) {
        const len = (folder.path || '').length;
        if (len > bestLen) {
          bestFolder = folder;
          bestLen = len;
        }
      }
    }
    if (bestFolder) {
      return { targetUri: target, folderUri: bestFolder };
    }

    // Fallback when a remote host sent an untransformed `file://` URI into a remote-only window.
    const targetScheme = (target.scheme || '').toLowerCase();
    const allRemote = folders.every((f) => (f.scheme || '').toLowerCase() === 'vscode-remote');
    if (targetScheme === 'file' && allRemote) {
      const candidatePath =
        workspacePath && workspacePath.trim() ? workspacePath.trim() : target.path;
      return matchPathAgainstFolders(candidatePath, folders, new Set(['vscode-remote']));
    }
    return null;
  }

  if (workspacePath && workspacePath.trim()) {
    return matchPathAgainstFolders(workspacePath.trim(), folders);
  }

  return null;
}
