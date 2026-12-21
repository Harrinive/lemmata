import fs from 'node:fs';
import path from 'node:path';
import { load as loadYaml } from 'js-yaml';

export type ClaimPriority = 'core' | 'supporting' | 'exploratory' | 'archived';

export interface ClaimRef {
  readonly id: string;
  readonly title: string;
  readonly priority: ClaimPriority;
  readonly spineOrder: number | null;
  readonly status: string;
  readonly cluster: string | null;
  readonly role: 'claim_file' | 'artifact';
  readonly artifactRole: string | null;
}

export interface ClaimFileIndex {
  readonly workspaceRoot: string;
  readonly hasKnowledgeDir: boolean;
  readonly knowledgeDirPaths: readonly string[];
  readonly claimCount: number;
  readonly byCanonicalPath: ReadonlyMap<string, readonly ClaimRef[]>;
  readonly mappedPaths: readonly string[];
}

export interface ParsedClaimArtifactPath {
  readonly rawPath: string;
  readonly artifactRole: string | null;
}

export interface ParsedClaimFrontmatter {
  readonly id: string;
  readonly title: string;
  readonly priority: ClaimPriority;
  readonly spineOrder: number | null;
  readonly status: string;
  readonly cluster: string | null;
  readonly artifactPaths: readonly ParsedClaimArtifactPath[];
}

const MAX_SYMLINK_HOPS = 40;
const MAX_YAML_ALIASES = 50;
const URI_SCHEME_RE = /^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//;
const SAFE_CLAIM_ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
const CASE_INSENSITIVE_FS = process.platform === 'win32' || process.platform === 'darwin';

const PRIORITY_RANK: Record<ClaimPriority, number> = {
  core: 0,
  supporting: 1,
  exploratory: 2,
  archived: 3,
};

function realpathNative(targetPath: string): string {
  return typeof fs.realpathSync.native === 'function'
    ? fs.realpathSync.native(targetPath)
    : fs.realpathSync(targetPath);
}

function normalizePathKey(targetPath: string): string {
  return CASE_INSENSITIVE_FS ? targetPath.toLowerCase() : targetPath;
}

function isExistingDirectory(targetPath: string): boolean {
  try {
    return fs.statSync(targetPath).isDirectory();
  } catch {
    return false;
  }
}

function isStrictlyInside(rootPath: string, candidatePath: string): boolean {
  const rel = path.relative(normalizePathKey(rootPath), normalizePathKey(candidatePath));
  return rel !== '' && rel !== '..' && !rel.startsWith(`..${path.sep}`) && !path.isAbsolute(rel);
}

function resolveCanonicalPathChecked(targetPath: string): string | null {
  let current = path.resolve(targetPath);

  for (let hop = 0; hop <= MAX_SYMLINK_HOPS; hop += 1) {
    try {
      return realpathNative(current);
    } catch {
      const trailing: string[] = [];
      let cursor = current;
      let redirected = false;

      while (true) {
        let stat: fs.Stats | null = null;
        try {
          stat = fs.lstatSync(cursor);
        } catch {
          stat = null;
        }

        if (stat) {
          if (stat.isSymbolicLink()) {
            let linkTarget: string;
            try {
              linkTarget = fs.readlinkSync(cursor);
            } catch {
              return null;
            }
            const nextBase = path.resolve(path.dirname(cursor), linkTarget);
            current = trailing.length > 0 ? path.join(nextBase, ...trailing) : nextBase;
            redirected = true;
            break;
          }

          let baseReal: string;
          try {
            baseReal = realpathNative(cursor);
          } catch {
            return null;
          }
          return trailing.length > 0 ? path.join(baseReal, ...trailing) : baseReal;
        }

        const parent = path.dirname(cursor);
        if (parent === cursor) {
          return trailing.length > 0 ? path.join(cursor, ...trailing) : cursor;
        }
        trailing.unshift(path.basename(cursor));
        cursor = parent;
      }

      if (!redirected) {
        return current;
      }
    }
  }

  return null;
}

export function resolveCanonicalPath(targetPath: string): string {
  return resolveCanonicalPathChecked(targetPath) ?? path.resolve(targetPath);
}

function stripFragmentAndTrim(rawPath: string): string {
  return rawPath.split('#', 1)[0]?.trim() ?? '';
}

export function resolveWorkspaceConfinedFile(
  workspaceRoot: string,
  rawPath: string,
): string | null {
  if (!rawPath || rawPath.includes('\0')) return null;
  const cleanRel = stripFragmentAndTrim(rawPath);
  if (!cleanRel || URI_SCHEME_RE.test(cleanRel)) return null;

  const rootResolved = resolveCanonicalPathChecked(workspaceRoot);
  if (!rootResolved) return null;

  const candidateRaw = path.isAbsolute(cleanRel)
    ? path.resolve(cleanRel)
    : path.resolve(rootResolved, cleanRel);
  const candidate = resolveCanonicalPathChecked(candidateRaw);
  if (!candidate) return null;

  return isStrictlyInside(rootResolved, candidate) ? candidate : null;
}

function normalizePriority(raw: unknown): ClaimPriority {
  if (typeof raw !== 'string') return 'supporting';
  const clean = raw.trim().toLowerCase();
  if (clean === 'core' || clean === 'supporting' || clean === 'exploratory' || clean === 'archived') {
    return clean;
  }
  return 'supporting';
}

function parseSpineOrder(raw: unknown): number | null {
  if (typeof raw === 'number' && Number.isFinite(raw) && Number.isInteger(raw)) {
    return raw;
  }
  if (typeof raw === 'string' && /^-?\d+$/.test(raw.trim())) {
    const parsed = Number.parseInt(raw.trim(), 10);
    return Number.isSafeInteger(parsed) ? parsed : null;
  }
  return null;
}

function extractFrontmatterYaml(markdownText: string): string | null {
  const normalized = markdownText.replace(/\r\n/g, '\n');
  if (!normalized.startsWith('---\n')) {
    return null;
  }

  let searchPos = 4;
  let endIdx = -1;
  while (true) {
    const candidate = normalized.indexOf('\n---', searchPos);
    if (candidate === -1) {
      break;
    }
    const after = candidate + 4;
    if (after === normalized.length || normalized[after] === '\n') {
      endIdx = candidate;
      break;
    }
    searchPos = after;
  }

  if (endIdx === -1) {
    return null;
  }
  return normalized.slice(4, endIdx);
}

export function parseClaimFrontmatter(
  markdownText: string,
  defaultId = '',
): ParsedClaimFrontmatter | null {
  const rawYaml = extractFrontmatterYaml(markdownText);
  if (rawYaml === null) {
    return null;
  }

  let parsed: unknown;
  try {
    parsed = loadYaml(rawYaml, { maxAliases: MAX_YAML_ALIASES });
  } catch {
    return null;
  }

  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return null;
  }

  const meta = parsed as Record<string, unknown>;
  const rawId =
    typeof meta.id === 'string'
      ? meta.id.trim()
      : typeof meta.id === 'number' && Number.isFinite(meta.id)
        ? String(meta.id)
        : '';
  const id = rawId || defaultId.trim();
  if (!id || id.includes('..') || !SAFE_CLAIM_ID_RE.test(id)) {
    return null;
  }

  const title = typeof meta.title === 'string' && meta.title.trim() ? meta.title.trim() : id;
  const priority = normalizePriority(meta.priority);
  const spineOrder = parseSpineOrder(meta.spine_order);
  const status =
    typeof meta.status === 'string' && meta.status.trim() ? meta.status.trim() : 'proposed';
  const cluster = typeof meta.cluster === 'string' && meta.cluster.trim() ? meta.cluster.trim() : null;

  const artifactPaths: ParsedClaimArtifactPath[] = [];
  if (Array.isArray(meta.artifacts)) {
    for (const item of meta.artifacts) {
      if (!item || typeof item !== 'object' || Array.isArray(item)) continue;
      const rec = item as Record<string, unknown>;
      const artifactRole =
        typeof rec.role === 'string' && rec.role.trim() ? rec.role.trim() : null;

      for (const field of ['file', 'hdf5_path'] as const) {
        const value = rec[field];
        if (typeof value !== 'string') continue;
        const clean = stripFragmentAndTrim(value);
        if (clean) {
          artifactPaths.push({ rawPath: clean, artifactRole });
        }
      }
    }
  }

  return {
    id,
    title,
    priority,
    spineOrder,
    status,
    cluster,
    artifactPaths,
  };
}

function compareClaimRefs(a: ClaimRef, b: ClaimRef): number {
  const prioDiff = PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority];
  if (prioDiff !== 0) return prioDiff;

  const spineA = a.spineOrder ?? Number.POSITIVE_INFINITY;
  const spineB = b.spineOrder ?? Number.POSITIVE_INFINITY;
  if (spineA !== spineB) return spineA - spineB;

  const titleDiff = a.title.localeCompare(b.title);
  if (titleDiff !== 0) return titleDiff;

  return a.id.localeCompare(b.id);
}

function upsertClaimRef(
  buckets: Map<string, Map<string, ClaimRef>>,
  canonicalPath: string,
  ref: ClaimRef,
): void {
  const key = normalizePathKey(canonicalPath);
  let byClaimId = buckets.get(key);
  if (!byClaimId) {
    byClaimId = new Map<string, ClaimRef>();
    buckets.set(key, byClaimId);
  }
  const existing = byClaimId.get(ref.id);
  if (!existing) {
    byClaimId.set(ref.id, ref);
    return;
  }
  if (existing.role !== 'claim_file' && ref.role === 'claim_file') {
    byClaimId.set(ref.id, ref);
    return;
  }
  if (existing.role === 'artifact' && existing.artifactRole === null && ref.artifactRole !== null) {
    byClaimId.set(ref.id, ref);
  }
}

export function buildClaimFileIndex(workspaceRoot: string): ClaimFileIndex {
  const wsResolved = path.resolve(workspaceRoot);
  const wsCanonical = resolveCanonicalPath(wsResolved);
  const knowledgeDir = path.join(wsResolved, 'knowledge');
  const hasKnowledgeDir = isExistingDirectory(knowledgeDir);

  if (!hasKnowledgeDir) {
    return {
      workspaceRoot: wsResolved,
      hasKnowledgeDir: false,
      knowledgeDirPaths: [],
      claimCount: 0,
      byCanonicalPath: new Map(),
      mappedPaths: [],
    };
  }

  const knowledgeDirCanonical = resolveWorkspaceConfinedFile(wsResolved, 'knowledge');
  const knowledgeDirSet = new Set<string>([knowledgeDir]);
  if (knowledgeDirCanonical) {
    knowledgeDirSet.add(knowledgeDirCanonical);
  }
  const knowledgeDirPaths = Array.from(knowledgeDirSet).sort();

  const claimsDir = path.join(knowledgeDir, 'claims');
  if (!isExistingDirectory(claimsDir)) {
    return {
      workspaceRoot: wsResolved,
      hasKnowledgeDir: true,
      knowledgeDirPaths,
      claimCount: 0,
      byCanonicalPath: new Map(),
      mappedPaths: [],
    };
  }

  let entries: string[];
  try {
    entries = fs.readdirSync(claimsDir).filter((name) => name.endsWith('.md')).sort();
  } catch {
    return {
      workspaceRoot: wsResolved,
      hasKnowledgeDir: true,
      knowledgeDirPaths,
      claimCount: 0,
      byCanonicalPath: new Map(),
      mappedPaths: [],
    };
  }

  const buckets = new Map<string, Map<string, ClaimRef>>();
  const mappedPathSet = new Set<string>();
  let claimCount = 0;

  const recordMappedVariants = (canonicalPath: string, rawRelativePath?: string): void => {
    mappedPathSet.add(canonicalPath);
    const relFromCanonical = path.relative(wsCanonical, canonicalPath);
    if (
      relFromCanonical &&
      relFromCanonical !== '..' &&
      !relFromCanonical.startsWith(`..${path.sep}`) &&
      !path.isAbsolute(relFromCanonical)
    ) {
      mappedPathSet.add(path.resolve(wsResolved, relFromCanonical));
    }
    if (rawRelativePath && !path.isAbsolute(rawRelativePath)) {
      const wsDirect = path.resolve(wsResolved, rawRelativePath);
      if (isStrictlyInside(wsResolved, wsDirect)) {
        mappedPathSet.add(wsDirect);
      }
    }
  };

  for (const fileName of entries) {
    const claimRelPath = path.join('knowledge', 'claims', fileName);
    const claimCanonical = resolveWorkspaceConfinedFile(wsResolved, claimRelPath);
    if (!claimCanonical) continue;

    let markdownText: string;
    try {
      if (!fs.statSync(claimCanonical).isFile()) continue;
      markdownText = fs.readFileSync(claimCanonical, 'utf8');
    } catch {
      continue;
    }

    const parsed = parseClaimFrontmatter(markdownText, path.basename(fileName, '.md'));
    if (!parsed) continue;

    claimCount += 1;
    upsertClaimRef(buckets, claimCanonical, {
      id: parsed.id,
      title: parsed.title,
      priority: parsed.priority,
      spineOrder: parsed.spineOrder,
      status: parsed.status,
      cluster: parsed.cluster,
      role: 'claim_file',
      artifactRole: null,
    });
    recordMappedVariants(claimCanonical, claimRelPath);

    for (const art of parsed.artifactPaths) {
      const artCanonical = resolveWorkspaceConfinedFile(wsResolved, art.rawPath);
      if (!artCanonical) continue;

      upsertClaimRef(buckets, artCanonical, {
        id: parsed.id,
        title: parsed.title,
        priority: parsed.priority,
        spineOrder: parsed.spineOrder,
        status: parsed.status,
        cluster: parsed.cluster,
        role: 'artifact',
        artifactRole: art.artifactRole,
      });
      recordMappedVariants(artCanonical, art.rawPath);
    }
  }

  const byCanonicalPath = new Map<string, readonly ClaimRef[]>();
  for (const [canonicalPath, byClaimId] of buckets.entries()) {
    const sorted = Array.from(byClaimId.values()).sort(compareClaimRefs);
    byCanonicalPath.set(canonicalPath, sorted);
  }

  const mappedPaths = Array.from(mappedPathSet).sort();

  return {
    workspaceRoot: wsResolved,
    hasKnowledgeDir: true,
    knowledgeDirPaths,
    claimCount,
    byCanonicalPath,
    mappedPaths,
  };
}

export function lookupClaimsForPath(
  index: ClaimFileIndex,
  targetFsPath: string,
): readonly ClaimRef[] {
  if (!targetFsPath) return [];
  const canonical = resolveCanonicalPath(targetFsPath);
  return index.byCanonicalPath.get(normalizePathKey(canonical)) ?? [];
}
