import { normalizeProseEscapes } from './proseEscapes';

const GENERIC_FIGURE_LABELS = new Set([
  'figure',
  'plot',
  'chart',
  'image',
  'attached plot',
  'claim figure',
]);

function stripExtension(name: string): string {
  const dot = name.lastIndexOf('.');
  return dot > 0 ? name.slice(0, dot) : name;
}

function baseName(raw: string): string {
  const parts = raw.replace(/\\/g, '/').split('/');
  return parts[parts.length - 1] ?? raw;
}

export function resolveFigureCaption(
  caption?: string | null,
  filename?: string | null,
  path?: string | null,
): string | undefined {
  if (!caption) return undefined;
  const cleaned = normalizeProseEscapes(caption, true).replace(/\s+/g, ' ').trim();
  if (!cleaned) return undefined;
  const low = cleaned.toLowerCase();
  if (GENERIC_FIGURE_LABELS.has(low)) return undefined;

  for (const candidate of [filename, path]) {
    const trimmed = (candidate ?? '').trim();
    if (!trimmed) continue;
    const norm = trimmed.replace(/\\/g, '/');
    const base = baseName(norm);
    const stem = stripExtension(base);
    if (low === norm.toLowerCase() || low === base.toLowerCase() || low === stem.toLowerCase()) {
      return undefined;
    }
  }
  return cleaned;
}

export interface CaptionPreviewRef {
  path?: string;
  source_path?: string;
  name?: string;
  caption?: string;
}

export interface CaptionArtifactRef {
  target?: string;
  human_label?: string | null;
}

export function resolveClaimFigureCaption(
  figurePath: string | null | undefined,
  figureName: string | null | undefined,
  previews?: readonly CaptionPreviewRef[] | null,
  artifacts?: readonly CaptionArtifactRef[] | null,
  fallbackCaption?: string | null,
): string | undefined {
  const targetPath = (figurePath ?? '').trim();
  const matchedPreview = previews?.find(
    (fp) =>
      (targetPath && (fp.path === targetPath || fp.source_path === targetPath)) ||
      (!targetPath && Boolean(figureName) && fp.name === figureName),
  );
  if (matchedPreview) {
    const resolvedName = matchedPreview.name || figureName;
    const resolvedPath = matchedPreview.path || targetPath;
    const fromPreview = resolveFigureCaption(matchedPreview.caption, resolvedName, resolvedPath);
    if (fromPreview) return fromPreview;
    const matchedArt = artifacts?.find(
      (art) =>
        Boolean(art.target) &&
        (art.target === matchedPreview.path ||
          (matchedPreview.source_path ? art.target === matchedPreview.source_path : false)),
    );
    return resolveFigureCaption(matchedArt?.human_label, resolvedName, resolvedPath);
  }
  if (targetPath) {
    const matchedArt = artifacts?.find((art) => art.target === targetPath);
    if (matchedArt) {
      return resolveFigureCaption(matchedArt.human_label, figureName, targetPath);
    }
  }
  return resolveFigureCaption(fallbackCaption, figureName, targetPath);
}
