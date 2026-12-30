import {
  formatSourceLocation,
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
const DETAILED_MAX_HEIGHT = 560;
const FIG_MIN_HEIGHT = 112;
const FIG_MAX_HEIGHT = 196;
const FIG_DEFAULT_HEIGHT = 148;
const TAKEAWAY_MAX_VISIBLE_CHARS = 360;

const DISPLAY_EQ_DOLLAR_RE = /\$\$([\s\S]+?)\$\$/;
const DISPLAY_EQ_BRACKET_RE = /\\\[([\s\S]+?)\\\]/;

export function primaryClaimFigureKey(node: GraphNode): string | null {
  const firstPreview = node.figure_previews?.find(
    (p) => p.path || p.preview_url || p.full_url || p.data_uri,
  );
  const previewKey = (
    firstPreview?.path ||
    firstPreview?.full_url ||
    firstPreview?.preview_url ||
    firstPreview?.data_uri ||
    ''
  ).trim();
  if (previewKey) return previewKey.replace(/^\.?\//, '');

  const plotArt = (node.artifacts ?? []).find(
    (a) => a.kind === 'plot' && Boolean(a.target || a.full_url || a.thumbnail_data_uri),
  );
  const artKey = (
    plotArt?.target ||
    plotArt?.full_url ||
    plotArt?.thumbnail_data_uri ||
    ''
  ).trim();
  if (artKey) return artKey.replace(/^\.?\//, '');

  const thumb = (node.plot_thumbnail ?? '').trim();
  return thumb || null;
}

export function hasClaimFigure(node: GraphNode): boolean {
  return primaryClaimFigureKey(node) !== null;
}

/**
 * Deduplicate identical figure PNGs across visible Micro cards so the Knowledge Map
 * never renders two side-by-side cards with the exact same thumbnail.
 * The primary owner (core before non-core, then lower spine_order, then earlier ID)
 * renders the Figure slide; secondary claims sharing the same file automatically fall
 * back to their non-figure slide layout (Equation / Metric / Statement) while keeping
 * the full figure accessible in the claim inspector.
 */
export function selectUniqueFigureSlideNodeIds(nodes: readonly GraphNode[]): Set<string> {
  const candidates: Array<{ node: GraphNode; key: string }> = [];
  for (const node of nodes) {
    const key = primaryClaimFigureKey(node);
    if (key) candidates.push({ node, key });
  }
  candidates.sort((a, b) => {
    const aCore = a.node.priority === 'core' ? 0 : 1;
    const bCore = b.node.priority === 'core' ? 0 : 1;
    if (aCore !== bCore) return aCore - bCore;
    const aSpine = typeof a.node.spine_order === 'number' ? a.node.spine_order : Number.POSITIVE_INFINITY;
    const bSpine = typeof b.node.spine_order === 'number' ? b.node.spine_order : Number.POSITIVE_INFINITY;
    if (aSpine !== bSpine) return aSpine - bSpine;
    return a.node.id.localeCompare(b.node.id);
  });
  const seenKeys = new Set<string>();
  const owners = new Set<string>();
  for (const { node, key } of candidates) {
    if (seenKeys.has(key)) continue;
    seenKeys.add(key);
    owners.add(node.id);
  }
  return owners;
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

const ATX_HEADING_LINE_RE = /^[ \t]{0,3}(#{1,6})[ \t]+(.*)$/;

function extractAtxHeadingText(rawLine: string): string | null {
  const m = ATX_HEADING_LINE_RE.exec(rawLine);
  if (!m) return null;
  const text = m[2].replace(/(?:^|[ \t]+)#+[ \t]*$/, '').trim();
  return text || null;
}

function extractFirstParagraph(rawText: string): string {
  const normalized = normalizeProseEscapes(rawText).trim();
  if (!normalized) return '';
  const blocks = normalized
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean);
  let headingFallback = '';
  for (const block of blocks) {
    const proseLines: string[] = [];
    for (const rawLine of block.split('\n')) {
      const trimmed = rawLine.trim();
      if (!trimmed) continue;
      const headingText = extractAtxHeadingText(trimmed);
      if (headingText !== null) {
        if (!headingFallback) headingFallback = headingText;
        continue;
      }
      const cleanedLine = trimmed.replace(/^[-*•]\s+/, '').trim();
      if (cleanedLine) proseLines.push(cleanedLine);
    }
    const cleaned = proseLines.join(' ').replace(/\s+/g, ' ').trim();
    if (cleaned) return cleaned;
  }
  return headingFallback;
}

function visibleTextLength(text: string): number {
  return stripLatexToAccessibleText(text).length;
}

function endsWithTruncationEllipsis(text: string): boolean {
  const trimmed = text.trim();
  return trimmed.endsWith('…') || trimmed.endsWith('...');
}

/**
 * Pick 1–2 complete sentences cleanly using visible (LaTeX-stripped) character count —
 * NEVER chopping mid-sentence with `"..."` or `"…"`!
 */
function pickCompletePunchline(raw: string, maxVisibleChars = TAKEAWAY_MAX_VISIBLE_CHARS): string {
  const cleaned = raw.replace(/\s+/g, ' ').trim();
  if (!cleaned) return '';
  if (visibleTextLength(cleaned) <= maxVisibleChars) return cleaned;
  const sentences = splitCompleteSentences(cleaned);
  if (sentences.length === 0) return cleaned;
  if (sentences.length === 1) return sentences[0];
  const two = `${sentences[0]} ${sentences[1]}`;
  if (visibleTextLength(two) <= maxVisibleChars) return two;
  return sentences[0];
}

/**
 * Derive the complete short slide punchline shown on Micro cards.
 * Never truncates mid-sentence with `"..."` or `"…"`.
 */
export function selectCardTakeawayText(node: GraphNode): string {
  const rawStmt = normalizeProseEscapes(node.statement ?? '').trim();
  const stmtPara1 = rawStmt
    ? extractFirstParagraph(extractDisplayEquation(rawStmt)?.strippedText ?? rawStmt)
    : '';

  const directSummary = normalizeProseEscapes(node.summary ?? '').trim();
  if (directSummary) {
    const stripped = extractDisplayEquation(directSummary)?.strippedText ?? directSummary;
    const para = extractFirstParagraph(stripped);
    if (para && (!endsWithTruncationEllipsis(para) || !stmtPara1)) {
      return pickCompletePunchline(para, TAKEAWAY_MAX_VISIBLE_CHARS);
    }
  }
  const directTakeaway = normalizeProseEscapes(node.takeaway ?? '').trim();
  if (directTakeaway) {
    const stripped = extractDisplayEquation(directTakeaway)?.strippedText ?? directTakeaway;
    const para = extractFirstParagraph(stripped);
    if (para && (!endsWithTruncationEllipsis(para) || !stmtPara1)) {
      return pickCompletePunchline(para, TAKEAWAY_MAX_VISIBLE_CHARS);
    }
  }
  if (stmtPara1) {
    return pickCompletePunchline(stmtPara1, TAKEAWAY_MAX_VISIBLE_CHARS);
  }
  return '';
}

export const selectCardBodyText = selectCardTakeawayText;

const UNIT_TOKEN =
  '(?:%|×|x|dB|Hz|kHz|MHz|GHz|THz|eV|meV|keV|MeV|GeV|ns|µs|μs|us|ms|s|K|mK|µK|μK|nm|µm|μm|mm|cm|m|T|mT|G|V|mV|µV|μV|A|mA|µA|μA|nA|W|mW|µW|μW|rad|deg|°|Φ₀|Φ_0|photons?)';
const UNIT_PRESENT_RE = new RegExp(`(?:^|[\\s\\d}])(${UNIT_TOKEN})(?=[\\s),.;:\\]}]|$)`);
const NUM_CORE =
  '[+-]?(?:10\\^\\{?[+-]?\\d+\\}?|\\d+(?:\\.\\d+)?(?:[eE][+-]?\\d+)?(?:\\s*[×x]\\s*10\\^\\{?[+-]?\\d+\\}?)?)';
const NUM_RANGE = `${NUM_CORE}(?:\\s*(?:–|—|-|\\.\\.)\\s*${NUM_CORE})?`;
const QUANT_EXPR = `(?:[≤≥<>≈~±]\\s*)?${NUM_RANGE}(?:\\s*${UNIT_TOKEN})?`;
const QUANT_WITH_UNIT = `(?:[≤≥<>≈~±]\\s*)?${NUM_CORE}\\s*${UNIT_TOKEN}`;
const QUANT_LIST = `${QUANT_EXPR}(?:\\s*,\\s*${QUANT_EXPR})*`;
const UNIT_LIST = `(?:${QUANT_EXPR}\\s*,\\s*)*${NUM_RANGE}\\s*${UNIT_TOKEN}`;
const QUANT_END = '(?![\\w^]|\\.\\d|\\s*(?:[-–—]\\s*\\d|,\\s*[+-]?\\d))';

const CONTRAST_ARROW_RE = new RegExp(
  `(${QUANT_EXPR})\\s*(?:→|->)\\s*(${QUANT_EXPR})`,
);
const CONTRAST_VS_RE = new RegExp(
  `(${QUANT_EXPR})\\s+(?:vs\\.?|versus)\\s+(${QUANT_EXPR})`,
  'i',
);
const CONTRAST_FROM_TO_RE = new RegExp(
  `\\bfrom\\s+(${QUANT_EXPR})\\s+to\\s+(${QUANT_EXPR})`,
  'i',
);
const CONTRAST_UNIT_TO_RE = new RegExp(
  `(${QUANT_WITH_UNIT})\\s+to\\s+(${QUANT_WITH_UNIT})`,
  'i',
);
const PROSE_NAMED_METRIC_RE = new RegExp(
  `(?<![\\\\A-Za-z0-9_])([A-Za-z][A-Za-z0-9_\\-/]{0,16})\\s*(<=|>=|[=≈≤≥<>])\\s*(${QUANT_LIST})${QUANT_END}`,
  'g',
);
const LEADING_OP_QUANT_RE = new RegExp(
  `^\\s*(<=|>=|[=≈≤≥<>])\\s*(${QUANT_LIST})${QUANT_END}`,
);
const STANDALONE_METRIC_RE = new RegExp(
  `(?<![\\w.])(${UNIT_LIST}|\\d+-photons?)${QUANT_END}`,
  'g',
);
const MATH_CLAUSE_REL_RE =
  /^(.+?)\s*(=|\\approx|\\simeq|\\sim|\\leq|\\le|\\geq|\\ge|<=|>=|≤|≥|<|>)\s*(.+)$/;
const MATH_RHS_NUMERIC_RE = new RegExp(`^${QUANT_LIST}$`);
const MATH_STANDALONE_UNIT_RE = new RegExp(
  `^[≤≥<>≈~±]?\\s*${UNIT_LIST}$`,
);
const TRAILING_UNIT_RE = new RegExp(`^\\s+${UNIT_TOKEN}(?=[\\s,.;:?!)]|$)`);
const CONTRAST_VERB_RE =
  /\b(?:refutes?|exceeds?|improves?|reduces?|suppresses?|doubles?|halves?|outperforms?|vs\.?|versus)\b/i;

const DISCRETIZATION_PRECOND_LHS_RE =
  /^(?:[nmlk]_(?:cut|trunc|max|phot|ph|cav|res|trans|tr|q|t|r|b|f|ng|grid|pts|steps|levels|modes|basis|hilb|dim)|ncut|nt|nr|nphot|nmax|nng|ngrid|dim|dt|dx|dy|dz|dng|dn_g|delta_ng|delta_nbar|delta_t|delta_x|tol|rtol|atol|eps_tol|seed|n_iter|max_iter)$/i;

const BARE_SETUP_LHS_RE =
  /^(?:n_g|ng|phi_ext|varphi_ext|flux_ext|e_[a-z]+\/e_[a-z]+|[ijklmnpqrs])$/i;

const OUTCOME_DIMENSIONLESS_LHS_RE =
  /(?:fidelity|snr|q_?factor|speedup|gain|margin|error|err|leak|safe|crit|ion|purcell|ratio|factor|p_err|p_leak|r2|r\^2|corr)/i;
const OUTCOME_CUE_RE =
  /\b(?:achiev\w*|bound(?:ed|s)?|ceilings?|certif\w*|chang\w*|decreas\w*|drops?|exceeds?|falls?|finds?|gains?|increas\w*|improv\w*|measur\w*|median|observ\w*|peaks?|plateau|predict\w*|reach\w*|reduc\w*|remain\w*|rises?|shift\w*|suppress\w*|yields?)\b/i;
const SETUP_CUE_RE =
  /^(?:(?:calculated|evaluated|measured|scanned|tested)\s+)?(?:across|assuming|at|between|for|given|over|under|using|when|where|with|within)\b/i;
const SETUP_LABEL_RE = /^(?:band|frequency|grid|input|operating|parameter|scan|sweep|threshold)\b/i;
const CRITERION_CUE_RE = /\b(?:acceptance threshold|criterion|precondition|tolerance)(?:\s+(?:is|of|was|at))?$/i;

interface InlineTextSegment {
  kind: 'prose' | 'math';
  text: string;
  raw: string;
}

/**
 * Split text into prose chunks and complete inline `$...$` math spans without
 * ever slicing inside a math span.
 */
function splitInlineMathSpans(text: string): InlineTextSegment[] {
  const segs: InlineTextSegment[] = [];
  let buf = '';
  let i = 0;

  const flushProse = () => {
    if (buf) {
      segs.push({ kind: 'prose', text: buf, raw: buf });
      buf = '';
    }
  };

  while (i < text.length) {
    if (text[i] === '\\' && text[i + 1] === '$') {
      buf += '\\$';
      i += 2;
      continue;
    }
    if (text[i] === '$' && text[i + 1] === '$') {
      // Skip display math spans (already handled by `extractDisplayEquation`).
      const end = text.indexOf('$$', i + 2);
      if (end > i + 2) {
        flushProse();
        i = end + 2;
        continue;
      }
    }
    if (text[i] === '$' && text[i + 1] !== '$') {
      let j = i + 1;
      let close = -1;
      while (j < text.length) {
        if (text[j] === '\\') {
          j += 2;
          continue;
        }
        if (text[j] === '\n') break;
        if (text[j] === '$' && text[j + 1] !== '$') {
          close = j;
          break;
        }
        j += 1;
      }
      if (close > i + 1) {
        flushProse();
        const raw = text.slice(i, close + 1);
        segs.push({ kind: 'math', text: text.slice(i + 1, close).trim(), raw });
        i = close + 1;
        continue;
      }
    }
    buf += text[i];
    i += 1;
  }
  flushProse();
  return segs;
}

function normalizeLatexForMetricScan(raw: string): string {
  let out = raw;
  for (let pass = 0; pass < 3; pass++) {
    const next = out.replace(
      /\\(?:text|textrm|mathrm|mathbf|mathit|operatorname)\s*\{([^{}]*)\}/g,
      ' $1 ',
    );
    if (next === out) break;
    out = next;
  }
  return out
    .replace(/\\(?:longrightarrow|rightarrow|to)\b/g, ' → ')
    .replace(/\\(?:leq|le)\b/g, '≤')
    .replace(/\\(?:geq|ge)\b/g, '≥')
    .replace(/\\approx\b/g, '≈')
    .replace(/\\pm\b/g, '±')
    .replace(/\\times\b/g, '×')
    .replace(/\\mu\b/g, 'µ')
    .replace(/\\%/g, '%')
    .replace(/\\[,;:! ]/g, ' ')
    .replace(/\\(?:left|right)\b/g, '')
    .replace(/\$/g, '')
    .replace(/--+/g, '–')
    .replace(/µ\s+s\b/g, 'µs')
    .replace(/\s+/g, ' ')
    .trim();
}

function splitTopLevelMathClauses(mathInner: string): string[] {
  const out: string[] = [];
  let depthBrace = 0;
  let depthParen = 0;
  let depthBracket = 0;
  let start = 0;
  for (let i = 0; i < mathInner.length; i++) {
    const ch = mathInner[i];
    if (ch === '\\') {
      i += 1;
      continue;
    }
    if (ch === '{') depthBrace += 1;
    else if (ch === '}') depthBrace = Math.max(0, depthBrace - 1);
    else if (ch === '(') depthParen += 1;
    else if (ch === ')') depthParen = Math.max(0, depthParen - 1);
    else if (ch === '[') depthBracket += 1;
    else if (ch === ']') depthBracket = Math.max(0, depthBracket - 1);
    else if (
      (ch === ';' || (ch === ',' && !/^\s*[+-]?\d/.test(mathInner.slice(i + 1)))) &&
      depthBrace === 0 && depthParen === 0 && depthBracket === 0
    ) {
      const piece = mathInner.slice(start, i).trim();
      if (piece) out.push(piece);
      start = i + 1;
    }
  }
  const tail = mathInner.slice(start).trim();
  if (tail) out.push(tail);
  return out;
}

function normalizeLhsIdentifier(lhs: string): string {
  let out = lhs;
  for (let pass = 0; pass < 3; pass++) {
    const next = out.replace(
      /\\(?:text|textrm|mathrm|mathbf|mathit|bar|hat|tilde|vec|overline|operatorname)\s*\{([^{}]*)\}/g,
      '$1',
    );
    if (next === out) break;
    out = next;
  }
  return out
    .replace(/\\(?:left|right)\b/g, '')
    .replace(/\\([A-Za-z]+)/g, '$1')
    .replace(/[|{}()\s]/g, '')
    .trim();
}

function isInequalityOp(op: string): boolean {
  return /^(?:<=|>=|<|>|≤|≥|\\le|\\leq|\\ge|\\geq)$/.test(op.trim());
}

function isMeaningfulContrastPair(a: string, b: string, requireUnit: boolean): boolean {
  const hasUnit = UNIT_PRESENT_RE.test(a) || UNIT_PRESENT_RE.test(b);
  if (requireUnit) return hasUnit;
  if (hasUnit) return true;
  // Without units, accept decimal or scientific contrasts (e.g. `0.10 → 1.23`),
  // skipping bare small integer ranges like `0 → 1` or `1 → 3`.
  return /[.eE^]/.test(a) || /[.eE^]/.test(b);
}

interface RankedMetricCandidate {
  score: number;
  highlight: MetricHighlight;
}

function metricContext(text: string, start: number, end: number) {
  const before = text.slice(0, start).replace(/\$[^$]*\$/g, ' ');
  const after = text.slice(end).trimStart();
  const lead = before.split(/(?:[!?;]|\.(?!\d)|,)(?=\s|$)/).pop()?.trim() ?? '';
  const setupCue = SETUP_CUE_RE.exec(lead);
  const outcome = OUTCOME_CUE_RE.test(lead.slice(setupCue?.[0].length ?? 0));
  const reportedValue = /\b(?:median|peak|maximum|minimum|mean|average|ceiling|floor)\b[^.!?;]*\b(?:is|was|are|were)\b/i.test(lead);
  const parenthetical = /\(\s*$/.test(lead) && /^\)/.test(after);
  const setup =
    (!outcome && (Boolean(setupCue) || SETUP_LABEL_RE.test(after) || CRITERION_CUE_RE.test(lead))) ||
    parenthetical;
  const standaloneScore = reportedValue ? 42 : outcome ? 27 : 15;
  return { outcome, setup, standaloneScore };
}

function extractContrastFromText(text: string): MetricHighlight | null {
  const norm = normalizeLatexForMetricScan(text);
  for (const [pattern, separator, requireUnit] of [
    [CONTRAST_ARROW_RE, ' → ', false],
    [CONTRAST_VS_RE, ' vs. ', false],
    [CONTRAST_FROM_TO_RE, ' → ', true],
    [CONTRAST_UNIT_TO_RE, ' → ', true],
  ] as const) {
    const match = pattern.exec(norm);
    if (!match || !isMeaningfulContrastPair(match[1], match[2], requireUnit)) continue;
    if (metricContext(norm, match.index, match.index + match[0].length).setup) continue;
    return { primary: `${match[1].trim()}${separator}${match[2].trim()}`, isContrast: true };
  }
  return null;
}

function extractMetricCandidate(text: string): RankedMetricCandidate | null {
  const segs = splitInlineMathSpans(text);
  const isContrastCtx = CONTRAST_VERB_RE.test(text);
  const contrast = extractContrastFromText(text);
  let best: RankedMetricCandidate | null = contrast ? { score: 60, highlight: contrast } : null;

  const consider = (primary: string, score: number) => {
    if (visibleTextLength(primary) > 60) return;
    if (!best || score > best.score) {
      best = { score, highlight: { primary, isContrast: isContrastCtx } };
    }
  };

  const considerNamed = (
    lhs: string, op: string, rhs: string, primary: string, start: number, end: number,
  ) => {
    const normLhs = normalizeLhsIdentifier(lhs);
    if (!normLhs || DISCRETIZATION_PRECOND_LHS_RE.test(normLhs)) return;
    const context = metricContext(text, start, end);
    if (context.setup) return;
    const hasUnit = UNIT_PRESENT_RE.test(rhs);
    const isBound = isInequalityOp(op);
    const isRange = /\d\s*(?:–|—|-|\.\.)\s*[+-]?\d/.test(rhs);
    const namedOutcome = OUTCOME_DIMENSIONLESS_LHS_RE.test(normLhs);
    if (!hasUnit && !isBound && !namedOutcome) {
      if (!context.outcome || (BARE_SETUP_LHS_RE.test(normLhs) && op === '=' && !isRange)) return;
    }
    const score = 25 + (hasUnit ? 15 : 0) + (isRange ? 8 : 0) + (context.outcome ? 15 : 0);
    consider(primary, score);
  };

  let cursor = 0;
  for (const [idx, seg] of segs.entries()) {
    const start = text.indexOf(seg.raw, cursor);
    const end = start + seg.raw.length;
    cursor = end;

    if (seg.kind === 'math') {
      const next = segs[idx + 1];
      const proseAfter = next?.kind === 'prose' ? next.text : '';
      const lead = LEADING_OP_QUANT_RE.exec(proseAfter);
      if (lead && seg.text.length <= 34 && !MATH_CLAUSE_REL_RE.test(seg.text)) {
        const op = lead[1].trim();
        const rhs = lead[2].trim();
        considerNamed(seg.text, op, rhs, `${seg.raw} ${op} ${rhs}`, start, end + lead[0].length);
      }

      const proseUnit = TRAILING_UNIT_RE.exec(proseAfter)?.[0] ?? '';
      for (const clause of splitTopLevelMathClauses(seg.text)) {
        const rel = MATH_CLAUSE_REL_RE.exec(clause);
        if (!rel) continue;
        const lhs = rel[1].trim();
        const op = rel[2].trim();
        const rhs = normalizeLatexForMetricScan(rel[3].replace(/[.,;:]+$/, ''));
        if (!lhs || /^\d/.test(lhs) || !MATH_RHS_NUMERIC_RE.test(rhs)) continue;
        considerNamed(lhs, op, rhs + proseUnit, `$${clause}$${proseUnit}`, start, end + proseUnit.length);
      }

      const standalone = normalizeLatexForMetricScan(seg.text) + proseUnit;
      const context = metricContext(text, start, end + proseUnit.length);
      if (!context.setup && MATH_STANDALONE_UNIT_RE.test(standalone)) {
        consider(`${seg.raw}${proseUnit}`, context.standaloneScore);
      }
      continue;
    }

    for (const m of seg.text.matchAll(PROSE_NAMED_METRIC_RE)) {
      const [equation, lhs, op, rhs] = m;
      considerNamed(lhs, op, rhs.trim(), equation, start + m.index, start + m.index + equation.length);
    }
    for (const m of seg.text.matchAll(STANDALONE_METRIC_RE)) {
      const [raw] = m;
      const context = metricContext(text, start + m.index, start + m.index + raw.length);
      if (!context.setup) {
        const quantity = raw.replace(/^(\d+)-photon(?:s)?$/, (_, n: string) => `${n} photon${n === '1' ? '' : 's'}`);
        consider(quantity, context.standaloneScore);
      }
    }
  }
  return best;
}

function extractMetricHighlight(node: GraphNode, punchline: string): MetricHighlight | null {
  const kind = normalizeClaimKind(node.kind);
  if (kind === 'question' || kind === 'assumption') return null;

  const sources = [
    { text: punchline, weight: 18 },
    { text: node.title, weight: 14 },
    { text: node.statement ?? '', weight: 0 },
  ];
  let best: RankedMetricCandidate | null = null;
  for (const { text, weight } of sources) {
    const candidate = extractMetricCandidate(text);
    if (candidate && (!best || candidate.score + weight > best.score)) {
      best = { score: candidate.score + weight, highlight: candidate.highlight };
    }
  }
  return best?.highlight ?? null;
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
