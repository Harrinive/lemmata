import {
  formatSourceLocation,
  resolveArtifactOpenTarget,
  selectSourceArtifacts,
  truncateMathAwareTitle,
} from '../physicsFormat';
import type { ArtifactChip, CardTemplate, GraphNode } from '../types';
import { stripLatexToAccessibleText } from './MathText';

export interface FigureMatSpec {
  readonly width: number;
  readonly height: number;
}

export interface CardTemplateSpec {
  readonly template: CardTemplate;
  readonly width: number;
  readonly requiresFigure: boolean;
  readonly titleMaxChars: number;
  readonly maxRegimeChips: number;
  readonly maxArtifacts: number;
  readonly figureMat: FigureMatSpec | null;
  readonly minHeight: number;
  readonly maxHeight: number;
}

export interface CardLayoutSize {
  template: CardTemplate;
  width: number;
  cardHeight: number;
  slotHeight: number;
}

export const CARD_SLOT_BUFFER_PX = 20;
export const MAP_CLAIM_WIDTH = 244;
export const MAP_SLOT_BUFFER_PX = 16;

export const CARD_TEMPLATE_SPECS: Record<CardTemplate, CardTemplateSpec> = {
  statement_only: {
    template: 'statement_only',
    width: 348,
    requiresFigure: false,
    titleMaxChars: 120,
    maxRegimeChips: 0,
    maxArtifacts: 2,
    figureMat: null,
    minHeight: 118,
    maxHeight: 400,
  },
  regime_summary: {
    template: 'regime_summary',
    width: 368,
    requiresFigure: false,
    titleMaxChars: 116,
    maxRegimeChips: 4,
    maxArtifacts: 2,
    figureMat: null,
    minHeight: 136,
    maxHeight: 440,
  },
  figure_split: {
    template: 'figure_split',
    width: 408,
    requiresFigure: true,
    titleMaxChars: 78,
    maxRegimeChips: 2,
    maxArtifacts: 2,
    figureMat: { width: 194, height: 148 },
    minHeight: 178,
    maxHeight: 420,
  },
  figure_wide: {
    template: 'figure_wide',
    width: 424,
    requiresFigure: true,
    titleMaxChars: 110,
    maxRegimeChips: 3,
    maxArtifacts: 2,
    figureMat: { width: 400, height: 176 },
    minHeight: 276,
    maxHeight: 480,
  },
  figure_focus: {
    template: 'figure_focus',
    width: 420,
    requiresFigure: true,
    titleMaxChars: 108,
    maxRegimeChips: 2,
    maxArtifacts: 2,
    figureMat: { width: 396, height: 244 },
    minHeight: 328,
    maxHeight: 500,
  },
};

export const VALID_CARD_TEMPLATES: ReadonlySet<CardTemplate> = new Set<CardTemplate>(
  Object.keys(CARD_TEMPLATE_SPECS) as CardTemplate[],
);

export function normalizeCardTemplate(raw?: string | null): CardTemplate | null {
  const clean = (raw ?? '').trim().toLowerCase();
  if (!clean) return null;
  return VALID_CARD_TEMPLATES.has(clean as CardTemplate) ? (clean as CardTemplate) : null;
}

export function hasClaimFigure(node: GraphNode): boolean {
  return Boolean(
    node.plot_thumbnail ||
      node.figure_previews?.some((p) => Boolean(p.path || p.preview_url || p.full_url || p.data_uri)) ||
      (node.artifacts ?? []).some(
        (a) => a.kind === 'plot' && Boolean(a.target || a.full_url || a.thumbnail_data_uri),
      ),
  );
}

const WIDE_FIGURE_ASPECT_THRESHOLD = 1.35;
const TALL_FIGURE_ASPECT_THRESHOLD = 0.85;
const SHORT_STATEMENT_FOCUS_CHARS = 95;
export const MAP_TITLE_MAX_CHARS = 90;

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

export function resolveCardTemplate(node: GraphNode, hasFigure?: boolean): CardTemplate {
  const hasFig = hasFigure ?? hasClaimFigure(node);
  const requested = normalizeCardTemplate(node.card_template);
  const aspect = hasFig ? firstFigureAspect(node) : null;

  if (requested !== null) {
    if (!hasFig && CARD_TEMPLATE_SPECS[requested].requiresFigure) {
      return (node.regime_chips?.length ?? 0) > 0 ? 'regime_summary' : 'statement_only';
    }
    if (requested === 'figure_split' && aspect !== null && aspect >= WIDE_FIGURE_ASPECT_THRESHOLD) {
      return 'figure_wide';
    }
    return requested;
  }

  if (hasFig) {
    if (aspect !== null) {
      if (aspect >= WIDE_FIGURE_ASPECT_THRESHOLD) return 'figure_wide';
      if (aspect <= TALL_FIGURE_ASPECT_THRESHOLD) return 'figure_focus';
    }
    if ((node.summary || node.statement || '').trim().length < SHORT_STATEMENT_FOCUS_CHARS) {
      return 'figure_focus';
    }
    return 'figure_split';
  }

  if ((node.regime_chips?.length ?? 0) > 0) {
    return 'regime_summary';
  }
  return 'statement_only';
}

export function selectCardBodyText(node: GraphNode): string {
  return (node.summary || '').trim();
}

export function extractCardSourceArtifacts(node: GraphNode, maxCount: number): ArtifactChip[] {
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
const MICRO_HEAD_PX = 22;
const MICRO_TITLE_LINE_PX = 21;
const MICRO_BODY_LINE_PX = 16.5;

function estimateTitleHeight(title: string, maxChars: number, colWidthPx: number): number {
  const truncated = truncateMathAwareTitle(title, maxChars);
  const visualLen = stripLatexToAccessibleText(truncated).length;
  const charsPerLine = Math.max(12, Math.floor(colWidthPx / 9.2));
  const lines = Math.max(1, Math.ceil(visualLen / charsPerLine));
  const hasMath = MATH_PRESENT_RE.test(truncated);
  const hasTallMath = TALL_MATH_RE.test(truncated);
  return lines * MICRO_TITLE_LINE_PX + (hasMath ? 6 : 0) + (hasTallMath ? 12 : 0);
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
    lines * MICRO_BODY_LINE_PX +
    (hasMath ? 10 : 0) +
    (hasTallMath ? 20 : 0) +
    (dollarCount >= 6 ? 6 : 0)
  );
}

function estimateWrappedChipsHeight(chips: readonly string[], colWidthPx: number): number {
  if (chips.length === 0) return 0;
  let totalH = 0;
  let lineW = 0;
  let curRowH = 0;
  for (const chip of chips) {
    const visualLen = stripLatexToAccessibleText(chip).length;
    const hasMath = MATH_PRESENT_RE.test(chip);
    const hasTallMath = TALL_MATH_RE.test(chip);
    const rawW = visualLen * 6.5 + 18 + (hasMath ? 8 : 0);
    const w = Math.min(colWidthPx, rawW);
    const chipLines = Math.max(1, Math.ceil(rawW / Math.max(72, colWidthPx - 10)));
    const chipH = chipLines * (hasMath ? 17.5 : 14.5) + 8 + (hasTallMath ? 8 : 0);
    if (lineW > 0 && lineW + 4 + w > colWidthPx) {
      totalH += curRowH + 4;
      lineW = w;
      curRowH = chipH;
    } else {
      lineW += (lineW > 0 ? 4 : 0) + w;
      curRowH = Math.max(curRowH, chipH);
    }
  }
  return totalH + curRowH;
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

export function estimateMapCardSize(node: GraphNode): CardLayoutSize {
  const truncated = truncateMathAwareTitle(node.title, MAP_TITLE_MAX_CHARS);
  const visualLen = stripLatexToAccessibleText(truncated).length;

  const innerW = MAP_CLAIM_WIDTH - 22;
  const charsPerLine = Math.max(16, Math.floor(innerW / 8.0));
  const lines = Math.max(1, Math.ceil(visualLen / charsPerLine));
  const hasMath = MATH_PRESENT_RE.test(truncated);
  const hasTallMath = TALL_MATH_RE.test(truncated);
  const metaRowH = 24;

  const rawHeight = Math.ceil(
    18 + metaRowH + lines * 19.2 + (hasMath ? 6 : 0) + (hasTallMath ? 12 : 0),
  );
  const cardHeight = Math.min(148, Math.max(72, rawHeight));
  return {
    template: resolveCardTemplate(node),
    width: MAP_CLAIM_WIDTH,
    cardHeight,
    slotHeight: Math.max(cardHeight, rawHeight) + MAP_SLOT_BUFFER_PX,
  };
}

export function estimateCardLayoutSize(node: GraphNode): CardLayoutSize {
  const template = resolveCardTemplate(node);
  const spec = CARD_TEMPLATE_SPECS[template];
  const bodyText = selectCardBodyText(node);
  const chips = (node.regime_chips ?? []).slice(0, spec.maxRegimeChips);
  const sources = extractCardSourceArtifacts(node, spec.maxArtifacts);

  let microH = spec.minHeight;

  switch (template) {
    case 'statement_only': {
      const innerW = spec.width - 24;
      const titleH = estimateTitleHeight(node.title, spec.titleMaxChars, innerW);
      const bodyH = estimateBodyHeight(bodyText, innerW);
      const artH = estimateArtifactRowHeight(sources, innerW);
      microH =
        CARD_PAD_V_PX +
        MICRO_HEAD_PX +
        6 +
        titleH +
        (bodyH > 0 ? 6 + bodyH : 0) +
        (artH > 0 ? 8 + artH : 0);
      break;
    }
    case 'regime_summary': {
      const innerW = spec.width - 24;
      const titleH = estimateTitleHeight(node.title, spec.titleMaxChars, innerW);
      const bodyH = estimateBodyHeight(bodyText, innerW);
      const chipsH = estimateWrappedChipsHeight(chips, innerW);
      const artH = estimateArtifactRowHeight(sources, innerW);
      const hasBand = chipsH > 0 || artH > 0;
      const bandH = hasBand
        ? 14 + chipsH + (chipsH > 0 && artH > 0 ? 6 : 0) + artH
        : 0;
      microH =
        CARD_PAD_V_PX +
        MICRO_HEAD_PX +
        6 +
        titleH +
        (bodyH > 0 ? 6 + bodyH : 0) +
        bandH;
      break;
    }
    case 'figure_split': {
      const rightColW = (spec.figureMat?.width ?? 194) + 10;
      const leftW = spec.width - 24 - rightColW - 10;
      const titleH = estimateTitleHeight(node.title, spec.titleMaxChars, leftW);
      const bodyH = estimateBodyHeight(bodyText, leftW);
      const chipsH = estimateWrappedChipsHeight(chips, leftW);
      const artH = estimateArtifactRowHeight(sources, leftW);
      const leftH =
        CARD_PAD_V_PX +
        MICRO_HEAD_PX +
        6 +
        titleH +
        (bodyH > 0 ? 6 + bodyH : 0) +
        (chipsH > 0 ? 8 + chipsH : 0) +
        (artH > 0 ? 6 + artH : 0);
      const rightH = CARD_PAD_V_PX + (spec.figureMat?.height ?? 148) + 4;
      microH = Math.max(leftH, rightH);
      break;
    }
    case 'figure_wide':
    case 'figure_focus': {
      const innerW = spec.width - 22;
      const titleH = estimateTitleHeight(node.title, spec.titleMaxChars, innerW);
      const figH = spec.figureMat?.height ?? 176;
      const bodyH = estimateBodyHeight(bodyText, innerW);
      const chipsH = estimateWrappedChipsHeight(chips, innerW);
      const artH = estimateArtifactRowHeight(sources, innerW);
      const hasBottom = bodyH > 0 || chipsH > 0 || artH > 0;
      const bottomH = hasBottom
        ? 8 +
          bodyH +
          (bodyH > 0 && chipsH > 0 ? 6 : 0) +
          chipsH +
          ((bodyH > 0 || chipsH > 0) && artH > 0 ? 6 : 0) +
          artH
        : 0;
      microH = CARD_PAD_V_PX + MICRO_HEAD_PX + 6 + titleH + 8 + figH + bottomH;
      break;
    }
  }

  const rawHeight = Math.ceil(microH);
  const cardHeight = Math.min(spec.maxHeight, Math.max(spec.minHeight, rawHeight));
  return {
    template,
    width: spec.width,
    cardHeight,
    slotHeight: Math.max(cardHeight, rawHeight) + CARD_SLOT_BUFFER_PX,
  };
}
