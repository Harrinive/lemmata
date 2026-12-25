import {
  formatSourceLocation,
  resolveArtifactOpenTarget,
  selectSourceArtifacts,
  truncateMathAwareTitle,
} from '../physicsFormat';
import type { ArtifactChip, GraphNode } from '../types';
import { normalizeProseEscapes, stripLatexToAccessibleText } from './MathText';

export interface CardLayoutSize {
  width: number;
  cardHeight: number;
  slotHeight: number;
  figureHeight: number;
  hasFigure: boolean;
}

export const COMPACT_CARD_WIDTH = 248;
export const COMPACT_SLOT_BUFFER_PX = 16;
export const DETAILED_CARD_WIDTH = 372;
export const DETAILED_SLOT_BUFFER_PX = 20;
export const MAX_CARD_SOURCES = 2;

const DETAILED_MIN_HEIGHT = 108;
const DETAILED_MAX_HEIGHT = 500;
const FIG_MIN_HEIGHT = 132;
const FIG_MAX_HEIGHT = 208;
const FIG_DEFAULT_HEIGHT = 164;
const TAKEAWAY_MAX_CHARS = 220;

export function hasClaimFigure(node: GraphNode): boolean {
  return Boolean(
    node.plot_thumbnail ||
      node.figure_previews?.some((p) =>
        Boolean(p.path || p.preview_url || p.full_url || p.data_uri),
      ) ||
      (node.artifacts ?? []).some(
        (a) => a.kind === 'plot' && Boolean(a.target || a.full_url || a.thumbnail_data_uri),
      ),
  );
}

function firstFigureAspect(node: GraphNode): number | null {
  const firstPreview = node.figure_previews?.find(
    (p) => p.path || p.preview_url || p.full_url || p.data_uri,
  );
  if (
    typeof firstPreview?.width === 'number' &&
    typeof firstPreview?.height === 'number' &&
    firstPreview.width > 0 &&
    firstPreview.height > 0
  ) {
    return firstPreview.width / firstPreview.height;
  }
  return null;
}

export function computeFigureMatHeight(
  node: GraphNode,
  innerWidthPx = DETAILED_CARD_WIDTH - 24,
): number {
  const aspect = firstFigureAspect(node);
  if (aspect === null || !Number.isFinite(aspect) || aspect <= 0) {
    return FIG_DEFAULT_HEIGHT;
  }
  const ideal = Math.round(innerWidthPx / aspect);
  return Math.max(FIG_MIN_HEIGHT, Math.min(FIG_MAX_HEIGHT, ideal));
}

function extractFirstParagraph(rawText: string): string {
  const normalized = normalizeProseEscapes(rawText).trim();
  if (!normalized) return '';
  const blocks = normalized
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean);
  for (const block of blocks) {
    const cleaned = block
      .split('\n')
      .map((line) => line.trim().replace(/^#{1,6}\s+/, '').replace(/^[-*•]\s+/, ''))
      .filter(Boolean)
      .join(' ')
      .replace(/\s+/g, ' ')
      .trim();
    if (cleaned) return cleaned;
  }
  return '';
}

/**
 * Derive the concise paragraph-1 takeaway shown on unified Detailed claim cards:
 * prefers backend-supplied `takeaway`, else derives paragraph 1 of `statement`,
 * falling back to legacy `summary` only if both are empty.
 */
export function selectCardTakeawayText(node: GraphNode): string {
  const directTakeaway = (node.takeaway ?? '').trim();
  if (directTakeaway) {
    return truncateMathAwareTitle(directTakeaway, TAKEAWAY_MAX_CHARS);
  }
  const para1 = extractFirstParagraph(node.statement ?? '');
  if (para1) {
    return truncateMathAwareTitle(para1, TAKEAWAY_MAX_CHARS);
  }
  const legacySummary = (node.summary ?? '').trim();
  return legacySummary ? truncateMathAwareTitle(legacySummary, TAKEAWAY_MAX_CHARS) : '';
}

export const selectCardBodyText = selectCardTakeawayText;

export function extractCardSourceArtifacts(
  node: GraphNode,
  maxCount = MAX_CARD_SOURCES,
): ArtifactChip[] {
  if (maxCount <= 0) return [];
  const clickable = (node.artifacts ?? []).filter((art) => {
    if (art.kind === 'run') return false;
    if (art.kind === 'paper' && !(art.target || '').startsWith('http')) return false;
    return Boolean(resolveArtifactOpenTarget(art));
  });
  return selectSourceArtifacts(clickable, maxCount);
}

const MATH_PRESENT_RE = /\$|\\/;
const TALL_MATH_RE = /\\frac|\\sum|\\int|\\left|\\begin/;

const CARD_PAD_V_PX = 22;
const DETAIL_HEAD_PX = 22;
const DETAIL_TITLE_LINE_PX = 20.5;
const DETAIL_BODY_LINE_PX = 16.5;

function estimateTitleHeight(title: string, colWidthPx: number): number {
  const clean = title.trim();
  const visualLen = stripLatexToAccessibleText(clean).length;
  const charsPerLine = Math.max(12, Math.floor(colWidthPx / 9.1));
  const lines = Math.max(1, Math.ceil(visualLen / charsPerLine));
  const hasMath = MATH_PRESENT_RE.test(clean);
  const hasTallMath = TALL_MATH_RE.test(clean);
  return lines * DETAIL_TITLE_LINE_PX + (hasMath ? 6 : 0) + (hasTallMath ? 12 : 0);
}

function estimateBodyHeight(rawBody: string, colWidthPx: number): number {
  const trimmed = rawBody.trim();
  if (!trimmed) return 0;
  const visualLen = stripLatexToAccessibleText(trimmed).length;
  if (visualLen === 0) return 0;
  const charsPerLine = Math.max(16, Math.floor(colWidthPx / 6.7));
  const lines = Math.max(1, Math.ceil(visualLen / charsPerLine));
  const hasMath = MATH_PRESENT_RE.test(trimmed);
  const hasTallMath = TALL_MATH_RE.test(trimmed);
  const dollarCount = (trimmed.match(/\$/g) ?? []).length;
  return (
    lines * DETAIL_BODY_LINE_PX +
    (hasMath ? 10 : 0) +
    (hasTallMath ? 20 : 0) +
    (dollarCount >= 6 ? 6 : 0)
  );
}

function estimateArtifactRowHeight(sources: readonly ArtifactChip[], colWidthPx: number): number {
  if (sources.length === 0) return 0;
  let rows = 1;
  let lineW = 0;
  for (const art of sources) {
    const lbl = formatSourceLocation(art);
    const chipW = Math.min(colWidthPx, lbl.length * 5.9 + 18);
    if (lineW > 0 && lineW + 6 + chipW > colWidthPx) {
      rows += 1;
      lineW = chipW;
    } else {
      lineW += (lineW > 0 ? 6 : 0) + chipW;
    }
  }
  return 10 + rows * 22 + Math.max(0, rows - 1) * 4;
}

export function estimateCompactCardSize(node: GraphNode): CardLayoutSize {
  const clean = node.title.trim();
  const visualLen = stripLatexToAccessibleText(clean).length;

  const innerW = COMPACT_CARD_WIDTH - 22;
  const charsPerLine = Math.max(16, Math.floor(innerW / 8.0));
  const lines = Math.max(1, Math.ceil(visualLen / charsPerLine));
  const hasMath = MATH_PRESENT_RE.test(clean);
  const hasTallMath = TALL_MATH_RE.test(clean);
  const metaRowH = 24;

  const rawHeight = Math.ceil(
    18 + metaRowH + lines * 19.2 + (hasMath ? 6 : 0) + (hasTallMath ? 12 : 0),
  );
  const cardHeight = Math.min(210, Math.max(72, rawHeight));
  return {
    width: COMPACT_CARD_WIDTH,
    cardHeight,
    slotHeight: Math.max(cardHeight, rawHeight) + COMPACT_SLOT_BUFFER_PX,
    figureHeight: 0,
    hasFigure: false,
  };
}

export function estimateDetailedCardSize(
  node: GraphNode,
  hasFigureOverride?: boolean,
): CardLayoutSize {
  const hasFig = hasFigureOverride ?? hasClaimFigure(node);
  const width = DETAILED_CARD_WIDTH;
  const innerW = width - 24;
  const titleH = estimateTitleHeight(node.title, innerW);
  const bodyText = selectCardTakeawayText(node);
  const bodyH = estimateBodyHeight(bodyText, innerW);
  const figH = hasFig ? computeFigureMatHeight(node, innerW) : 0;
  const sources = extractCardSourceArtifacts(node, MAX_CARD_SOURCES);
  const artH = estimateArtifactRowHeight(sources, innerW);

  const rawHeight = Math.ceil(
    CARD_PAD_V_PX +
      DETAIL_HEAD_PX +
      6 +
      titleH +
      (figH > 0 ? 8 + figH : 0) +
      (bodyH > 0 ? 8 + bodyH : 0) +
      (artH > 0 ? 8 + artH : 0),
  );
  const minH = hasFig ? Math.max(DETAILED_MIN_HEIGHT, figH + 92) : DETAILED_MIN_HEIGHT;
  const cardHeight = Math.min(DETAILED_MAX_HEIGHT, Math.max(minH, rawHeight));
  return {
    width,
    cardHeight,
    slotHeight: Math.max(cardHeight, rawHeight) + DETAILED_SLOT_BUFFER_PX,
    figureHeight: figH,
    hasFigure: hasFig,
  };
}
