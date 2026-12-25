import {
  formatSourceLocation,
  humanizePhysicsKey,
  normalizeClaimKind,
  resolveArtifactOpenTarget,
  selectSourceArtifacts,
} from '../physicsFormat';
import type { ArtifactChip, GraphNode, SlideKind } from '../types';
import { normalizeProseEscapes, stripLatexToAccessibleText } from './MathText';

export interface CardLayoutSize {
  width: number;
  cardHeight: number;
  slotHeight: number;
  figureHeight: number;
  hasFigure: boolean;
  slideKind: SlideKind;
}

export interface MetricHighlight {
  primary: string;
  secondary?: string;
  isContrast: boolean;
}

export interface ClaimSlideSpec {
  kind: SlideKind;
  punchline: string;
  equation?: string;
  metric?: MetricHighlight;
}

export const COMPACT_CARD_WIDTH = 248;
export const COMPACT_SLOT_BUFFER_PX = 16;
export const DETAILED_CARD_WIDTH = 372;
export const DETAILED_SLOT_BUFFER_PX = 18;
export const MAX_CARD_SOURCES = 2;

const DETAILED_MIN_HEIGHT = 82;
const DETAILED_MAX_HEIGHT = 520;
const FIG_MIN_HEIGHT = 112;
const FIG_MAX_HEIGHT = 196;
const FIG_DEFAULT_HEIGHT = 148;

const DISPLAY_EQ_DOLLAR_RE = /\$\$([\s\S]+?)\$\$/;
const DISPLAY_EQ_BRACKET_RE = /\\\[([\s\S]+?)\\\]/;

export function hasClaimFigure(node: GraphNode): boolean {
  return Boolean(
    node.figure_previews?.some((p) =>
      Boolean(p.path || p.preview_url || p.full_url || p.data_uri),
    ) ||
      node.plot_thumbnail ||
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

/**
 * Extract the first non-empty display equation (`$$...$$` or `\[...\]`) from text.
 */
export function extractDisplayEquation(rawText: string): {
  equation: string;
  strippedText: string;
} | null {
  const normalized = normalizeProseEscapes(rawText);
  const dollarMatch = DISPLAY_EQ_DOLLAR_RE.exec(normalized);
  const bracketMatch = DISPLAY_EQ_BRACKET_RE.exec(normalized);

  let match: RegExpExecArray | null = null;
  if (dollarMatch && bracketMatch) {
    match = dollarMatch.index <= bracketMatch.index ? dollarMatch : bracketMatch;
  } else {
    match = dollarMatch ?? bracketMatch;
  }
  if (!match) return null;
  const inner = match[1].trim();
  if (!inner) return null;

  const before = normalized.slice(0, match.index).trim();
  const after = normalized.slice(match.index + match[0].length).trim();
  const strippedText = [before, after].filter(Boolean).join('\n\n');
  return {
    equation: `$$${inner}$$`,
    strippedText,
  };
}

/**
 * Split prose into complete sentences without breaking inside `$...$` math spans or decimal numbers.
 */
function splitCompleteSentences(text: string): string[] {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (!clean) return [];
  const sentences: string[] = [];
  let start = 0;
  let inMath = false;

  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i];
    if (ch === '\\') {
      i += 1;
      continue;
    }
    if (ch === '$') {
      inMath = !inMath;
      continue;
    }
    if (inMath) continue;

    if (ch === '.' || ch === '?' || ch === '!') {
      const next = clean[i + 1];
      const prev = clean[i - 1] ?? '';
      // Do not split decimal numbers (e.g. `2.5`) or common abbreviations (`vs.`, `e.g.`, `i.e.`, `Fig.`, `Eq.`).
      if (ch === '.' && /\d/.test(prev) && next && /\d/.test(next)) continue;
      const tail = clean.slice(Math.max(start, i - 6), i + 1).toLowerCase();
      if (
        ch === '.' &&
        /(?:\bvs\.|\be\.g\.|\bi\.e\.|\bfig\.|\beq\.|\bref\.|\bet al\.|\bcf\.|\bapprox\.)$/.test(
          tail,
        )
      ) {
        continue;
      }
      if (!next || /\s/.test(next)) {
        const piece = clean.slice(start, i + 1).trim();
        if (piece) sentences.push(piece);
        start = i + 1;
      }
    }
  }
  const rest = clean.slice(start).trim();
  if (rest) sentences.push(rest);
  return sentences;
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
 * Pick 1–2 complete sentences cleanly — NEVER chopping mid-sentence with `"..."`!
 */
function pickCompletePunchline(raw: string, maxSoftChars = 240): string {
  const cleaned = raw.replace(/\s+/g, ' ').trim();
  if (!cleaned) return '';
  if (cleaned.length <= maxSoftChars) return cleaned;
  const sentences = splitCompleteSentences(cleaned);
  if (sentences.length === 0) return cleaned;
  if (sentences.length === 1) return sentences[0];
  const two = `${sentences[0]} ${sentences[1]}`;
  if (two.length <= maxSoftChars + 60) return two;
  return sentences[0];
}

/**
 * Derive the complete short slide punchline shown on Micro cards.
 * Never truncates mid-sentence with `"..."`.
 */
export function selectCardTakeawayText(node: GraphNode): string {
  const directSummary = normalizeProseEscapes(node.summary ?? '').trim();
  if (directSummary) {
    const stripped = extractDisplayEquation(directSummary)?.strippedText ?? directSummary;
    const para = extractFirstParagraph(stripped);
    if (para) return pickCompletePunchline(para, 260);
  }
  const directTakeaway = normalizeProseEscapes(node.takeaway ?? '').trim();
  if (directTakeaway) {
    const stripped = extractDisplayEquation(directTakeaway)?.strippedText ?? directTakeaway;
    const para = extractFirstParagraph(stripped);
    if (para) return pickCompletePunchline(para, 260);
  }
  const rawStmt = normalizeProseEscapes(node.statement ?? '').trim();
  if (rawStmt) {
    const stripped = extractDisplayEquation(rawStmt)?.strippedText ?? rawStmt;
    const para1 = extractFirstParagraph(stripped);
    if (para1) return pickCompletePunchline(para1, 240);
  }
  return '';
}

export const selectCardBodyText = selectCardTakeawayText;

const UNIT_TOKEN =
  '(?:%|×|x|dB|Hz|kHz|MHz|GHz|THz|eV|meV|keV|MeV|GeV|ns|µs|us|ms|s|K|mK|µK|nm|µm|mm|cm|m|T|mT|G|V|mV|µV|A|mA|µA|nA|W|mW|µW|rad|deg|°|Φ₀|Φ_0)';
const NUM_CORE = '[+-]?(?:\\d+(?:\\.\\d+)?(?:[eE][+-]?\\d+)?|10\\^\\{?[+-]?\\d+\\}?)';
const QUANT_EXPR = `(?:[≤≥<>≈~±]\\s*)?${NUM_CORE}(?:\\s*${UNIT_TOKEN})?`;

const CONTRAST_ARROW_RE = new RegExp(
  `(${QUANT_EXPR})\\s*(?:→|->|to)\\s*(${QUANT_EXPR})`,
  'i',
);
const CONTRAST_VS_RE = new RegExp(
  `(${QUANT_EXPR})\\s+(?:vs\\.?|versus)\\s+(${QUANT_EXPR})`,
  'i',
);
const NAMED_METRIC_RE = new RegExp(
  `(\\$[^$]{1,28}\\$|[A-Za-z][A-Za-z0-9_\\-/]{0,14})\\s*([=≈≤≥<>])\\s*(${QUANT_EXPR})`,
);
const STANDALONE_METRIC_RE = new RegExp(
  `(?:^|[\\s(,;:])(([≤≥<>≈~±]\\s*)?${NUM_CORE}\\s*${UNIT_TOKEN})(?=[\\s),.;:]|$)`,
);
const CONTRAST_VERB_RE = /\b(?:refutes?|exceeds?|improves?|reduces?|suppresses?|doubles?|halves?|outperforms?|vs\.?|versus)\b/i;

function extractMetricHighlight(node: GraphNode, punchline: string): MetricHighlight | null {
  const kind = normalizeClaimKind(node.kind);
  if (kind === 'question') return null;

  const searchTexts = [punchline, node.title, node.statement ?? ''].filter(Boolean);
  for (const text of searchTexts) {
    const arrowMatch = CONTRAST_ARROW_RE.exec(text);
    if (arrowMatch) {
      return {
        primary: `${arrowMatch[1].trim()} → ${arrowMatch[2].trim()}`,
        isContrast: true,
      };
    }
    const vsMatch = CONTRAST_VS_RE.exec(text);
    if (vsMatch) {
      return {
        primary: `${vsMatch[1].trim()} vs. ${vsMatch[2].trim()}`,
        isContrast: true,
      };
    }
  }

  for (const text of searchTexts) {
    const named = NAMED_METRIC_RE.exec(text);
    if (named) {
      const lhs = named[1].trim();
      const op = named[2].trim();
      const rhs = named[3].trim();
      // Skip trivial integer indices like `n = 0` or `k = 1` unless units/comparator present.
      if (/^[ijkmn]$/i.test(lhs) && op === '=' && /^[012]$/.test(rhs)) {
        continue;
      }
      return {
        primary: `${lhs} ${op} ${rhs}`,
        isContrast: CONTRAST_VERB_RE.test(text),
      };
    }
  }

  for (const text of searchTexts) {
    const standalone = STANDALONE_METRIC_RE.exec(text);
    if (standalone) {
      return {
        primary: standalone[1].trim(),
        isContrast: CONTRAST_VERB_RE.test(text),
      };
    }
  }

  // Fallback to a crisp single headline regime value when no prose metric was matched
  // on numeric/analytic findings that carry a compact contrast or regime bound.
  if (kind === 'numeric' && node.regime && Object.keys(node.regime).length > 0) {
    const entries = Object.entries(node.regime);
    for (const [k, v] of entries) {
      if (typeof v === 'number' && Number.isFinite(v)) {
        const label = node.regime_labels?.[k] ?? humanizePhysicsKey(k);
        return {
          primary: `${label} = ${v}`,
          isContrast: CONTRAST_VERB_RE.test(punchline),
        };
      }
      if (Array.isArray(v) && v.length === 2 && typeof v[0] === 'number' && typeof v[1] === 'number') {
        const label = node.regime_labels?.[k] ?? humanizePhysicsKey(k);
        return {
          primary: `${label}: ${v[0]} – ${v[1]}`,
          isContrast: false,
        };
      }
    }
  }

  return null;
}

/**
 * Purely programmatic 4-way Micro slide classification from existing GraphNode fields
 * (zero extra agent schema):
 *   1. figure    — claim has an attached figure preview
 *   2. equation  — claim carries a display equation (`$$...$$` or `\[...\]`)
 *   3. metric    — claim carries a crisp headline metric or baseline-vs-finding contrast
 *   4. statement — focal box for assumptions, open questions, or conceptual findings
 */
export function classifyClaimSlide(
  node: GraphNode,
  hasFigureOverride?: boolean,
): ClaimSlideSpec {
  const hasFig = hasFigureOverride ?? hasClaimFigure(node);
  const punchline = selectCardTakeawayText(node);

  if (hasFig) {
    return { kind: 'figure', punchline };
  }

  const eqFromSummary = extractDisplayEquation(node.summary ?? '');
  const eqFromStmt = eqFromSummary ? null : extractDisplayEquation(node.statement ?? '');
  const eqMatch = eqFromSummary ?? eqFromStmt;
  if (eqMatch) {
    return {
      kind: 'equation',
      equation: eqMatch.equation,
      punchline,
    };
  }

  const metric = extractMetricHighlight(node, punchline);
  if (metric) {
    return {
      kind: 'metric',
      metric,
      punchline,
    };
  }

  return {
    kind: 'statement',
    punchline,
  };
}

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

const CARD_PAD_V_PX = 18;
const DETAIL_HEAD_PX = 20;
const DETAIL_TITLE_LINE_PX = 19.5;
const DETAIL_BODY_LINE_PX = 16.0;

function estimateTitleHeight(title: string, colWidthPx: number): number {
  const clean = title.trim();
  const visualLen = stripLatexToAccessibleText(clean).length;
  const charsPerLine = Math.max(14, Math.floor(colWidthPx / 8.8));
  const lines = Math.max(1, Math.ceil(visualLen / charsPerLine));
  const hasMath = MATH_PRESENT_RE.test(clean);
  const hasTallMath = TALL_MATH_RE.test(clean);
  return lines * DETAIL_TITLE_LINE_PX + (hasMath ? 4 : 0) + (hasTallMath ? 10 : 0);
}

function estimateBodyHeight(rawBody: string, colWidthPx: number): number {
  const trimmed = rawBody.trim();
  if (!trimmed) return 0;
  const visualLen = stripLatexToAccessibleText(trimmed).length;
  if (visualLen === 0) return 0;
  const charsPerLine = Math.max(18, Math.floor(colWidthPx / 6.4));
  const lines = Math.max(1, Math.ceil(visualLen / charsPerLine));
  const hasMath = MATH_PRESENT_RE.test(trimmed);
  const hasTallMath = TALL_MATH_RE.test(trimmed);
  const dollarCount = (trimmed.match(/\$/g) ?? []).length;
  return (
    lines * DETAIL_BODY_LINE_PX +
    (hasMath ? 6 : 0) +
    (hasTallMath ? 14 : 0) +
    (dollarCount >= 6 ? 4 : 0)
  );
}

function estimateArtifactRowHeight(sources: readonly ArtifactChip[], colWidthPx: number): number {
  if (sources.length === 0) return 0;
  let rows = 1;
  let lineW = 0;
  for (const art of sources) {
    const lbl = formatSourceLocation(art);
    const chipW = Math.min(colWidthPx, lbl.length * 5.8 + 16);
    if (lineW > 0 && lineW + 6 + chipW > colWidthPx) {
      rows += 1;
      lineW = chipW;
    } else {
      lineW += (lineW > 0 ? 6 : 0) + chipW;
    }
  }
  return 8 + rows * 20 + Math.max(0, rows - 1) * 4;
}

export function estimateCompactCardSize(node: GraphNode): CardLayoutSize {
  const clean = node.title.trim();
  const visualLen = stripLatexToAccessibleText(clean).length;

  const innerW = COMPACT_CARD_WIDTH - 22;
  const charsPerLine = Math.max(16, Math.floor(innerW / 8.0));
  const lines = Math.max(1, Math.ceil(visualLen / charsPerLine));
  const hasMath = MATH_PRESENT_RE.test(clean);
  const hasTallMath = TALL_MATH_RE.test(clean);
  const metaRowH = 22;

  const rawHeight = Math.ceil(
    16 + metaRowH + lines * 18.8 + (hasMath ? 5 : 0) + (hasTallMath ? 10 : 0),
  );
  const cardHeight = Math.min(204, Math.max(68, rawHeight));
  return {
    width: COMPACT_CARD_WIDTH,
    cardHeight,
    slotHeight: Math.max(cardHeight, rawHeight) + COMPACT_SLOT_BUFFER_PX,
    figureHeight: 0,
    hasFigure: false,
    slideKind: 'statement',
  };
}

export function estimateDetailedCardSize(
  node: GraphNode,
  hasFigureOverride?: boolean,
): CardLayoutSize {
  const slide = classifyClaimSlide(node, hasFigureOverride);
  const hasFig = slide.kind === 'figure';
  const width = DETAILED_CARD_WIDTH;
  const innerW = width - 24;
  const titleH = estimateTitleHeight(node.title, innerW);
  const bodyH = estimateBodyHeight(slide.punchline, innerW);
  const figH = hasFig ? computeFigureMatHeight(node, innerW) : 0;
  const eqH =
    slide.kind === 'equation' && slide.equation
      ? TALL_MATH_RE.test(slide.equation)
        ? 54
        : 40
      : 0;
  const metricH = slide.kind === 'metric' && slide.metric ? 30 : 0;
  const focalPad = slide.kind === 'statement' && slide.punchline ? 14 : 0;
  const sources = extractCardSourceArtifacts(node, MAX_CARD_SOURCES);
  const artH = estimateArtifactRowHeight(sources, innerW);

  const rawHeight = Math.ceil(
    CARD_PAD_V_PX +
      DETAIL_HEAD_PX +
      5 +
      titleH +
      (figH > 0 ? 6 + figH : 0) +
      (eqH > 0 ? 6 + eqH : 0) +
      (metricH > 0 ? 6 + metricH : 0) +
      (bodyH > 0 ? 6 + bodyH + focalPad : 0) +
      (artH > 0 ? 6 + artH : 0),
  );
  const cardHeight = Math.min(DETAILED_MAX_HEIGHT, Math.max(DETAILED_MIN_HEIGHT, rawHeight));
  return {
    width,
    cardHeight,
    slotHeight: Math.max(cardHeight, rawHeight) + DETAILED_SLOT_BUFFER_PX,
    figureHeight: figH,
    hasFigure: hasFig,
    slideKind: slide.kind,
  };
}
