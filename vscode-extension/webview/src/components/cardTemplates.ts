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
 * the full figure accessible in Speaker Notes.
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
  '(?:%|×|x|dB|Hz|kHz|MHz|GHz|THz|eV|meV|keV|MeV|GeV|ns|µs|μs|us|ms|s|K|mK|µK|μK|nm|µm|μm|mm|cm|m|T|mT|G|V|mV|µV|μV|A|mA|µA|μA|nA|W|mW|µW|μW|rad|deg|°|Φ₀|Φ_0)';
const UNIT_PRESENT_RE = new RegExp(`(?:^|[\\s\\d}])(${UNIT_TOKEN})(?=[\\s),.;:\\]}]|$)`);
const NUM_CORE =
  '[+-]?(?:\\d+(?:\\.\\d+)?(?:[eE][+-]?\\d+)?(?:\\s*[×x]\\s*10\\^\\{?[+-]?\\d+\\}?)?|10\\^\\{?[+-]?\\d+\\}?)';
const QUANT_EXPR = `(?:[≤≥<>≈~±]\\s*)?${NUM_CORE}(?:\\s*${UNIT_TOKEN})?`;
const QUANT_WITH_UNIT = `(?:[≤≥<>≈~±]\\s*)?${NUM_CORE}\\s*${UNIT_TOKEN}`;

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
  `(?<![\\\\A-Za-z0-9_])([A-Za-z][A-Za-z0-9_\\-/]{0,16})\\s*(<=|>=|[=≈≤≥<>])\\s*(${QUANT_EXPR})`,
  'g',
);
const LEADING_OP_QUANT_RE = new RegExp(
  `^\\s*(<=|>=|[=≈≤≥<>])\\s*(${QUANT_EXPR})`,
);
const STANDALONE_METRIC_RE = new RegExp(
  `(?:^|[\\s(,;:])(([≤≥<>≈~±]\\s*)?${NUM_CORE}\\s*${UNIT_TOKEN})(?=[\\s),.;:]|$)`,
);
const MATH_CLAUSE_REL_RE =
  /^(.+?)\s*(=|\\approx|\\simeq|\\sim|\\leq|\\le|\\geq|\\ge|<=|>=|≤|≥|<|>)\s*(.+)$/;
const MATH_RHS_NUMERIC_RE = new RegExp(
  `^(?:[≤≥<>≈~±]\\s*)?${NUM_CORE}(?:\\s*(?:–|—|-|\\.\\.)\\s*${NUM_CORE})?(?:\\s*${UNIT_TOKEN})?$`,
);
const MATH_STANDALONE_UNIT_RE = new RegExp(
  `^(?:[≤≥<>≈~±]\\s*)?${NUM_CORE}\\s*${UNIT_TOKEN}$`,
);
const CONTRAST_VERB_RE =
  /\b(?:refutes?|exceeds?|improves?|reduces?|suppresses?|doubles?|halves?|outperforms?|vs\.?|versus)\b/i;

const DISCRETIZATION_PRECOND_LHS_RE =
  /^(?:[nmlk]_(?:cut|trunc|max|phot|ph|cav|res|trans|tr|q|t|r|b|f|ng|grid|pts|steps|levels|modes|basis|hilb|dim)|ncut|nt|nr|nphot|nmax|nng|ngrid|dim|dt|dx|dy|dz|dng|dn_g|delta_ng|delta_nbar|delta_t|delta_x|tol|rtol|atol|eps_tol|seed|n_iter|max_iter)$/i;

const BARE_SETUP_LHS_RE =
  /^(?:n_g|ng|phi_ext|varphi_ext|flux_ext|e_[a-z]+\/e_[a-z]+|[ijklmnpqrs])$/i;

const OUTCOME_DIMENSIONLESS_LHS_RE =
  /(?:fidelity|snr|q_?factor|speedup|gain|margin|error|err|leak|safe|crit|ion|purcell|ratio|factor|p_err|p_leak|r2|r\^2|corr)/i;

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
    else if ((ch === ',' || ch === ';') && depthBrace === 0 && depthParen === 0 && depthBracket === 0) {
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

function shouldSkipPreconditionEquality(
  rawLhs: string,
  op: string,
  rhsHasUnit: boolean,
): boolean {
  const normLhs = normalizeLhsIdentifier(rawLhs);
  if (!normLhs) return true;
  // Always skip discretization, truncation, grid-step, and solver tolerance preconditions.
  if (DISCRETIZATION_PRECOND_LHS_RE.test(normLhs)) {
    return true;
  }
  const isBound = isInequalityOp(op);
  if (isBound) {
    // Keep genuine outcome bounds (e.g., `n <= 20`, `\bar{n} \le 27`, `\Delta_{\min} >= 0.35 MHz`).
    return false;
  }
  if (rhsHasUnit) {
    // Full physical equations carrying explicit units (MHz, GHz, kHz, µs, %, dB, ...) are valid highlights.
    return false;
  }
  // Bare dimensionless equalities: skip setup/bias/ratio/index preconditions (`n_g = 0`, `E_J/E_C = 50`, `n = 21`)
  // and skip any other dimensionless equality unless LHS clearly names an outcome metric.
  if (BARE_SETUP_LHS_RE.test(normLhs)) {
    return true;
  }
  return !OUTCOME_DIMENSIONLESS_LHS_RE.test(normLhs);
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

function extractContrastFromText(text: string): MetricHighlight | null {
  const norm = normalizeLatexForMetricScan(text);
  const arrowMatch = CONTRAST_ARROW_RE.exec(norm);
  if (arrowMatch && isMeaningfulContrastPair(arrowMatch[1], arrowMatch[2], false)) {
    return {
      primary: `${arrowMatch[1].trim()} → ${arrowMatch[2].trim()}`,
      isContrast: true,
    };
  }
  const vsMatch = CONTRAST_VS_RE.exec(norm);
  if (vsMatch && isMeaningfulContrastPair(vsMatch[1], vsMatch[2], false)) {
    return {
      primary: `${vsMatch[1].trim()} vs. ${vsMatch[2].trim()}`,
      isContrast: true,
    };
  }
  const fromToMatch = CONTRAST_FROM_TO_RE.exec(norm);
  if (fromToMatch && isMeaningfulContrastPair(fromToMatch[1], fromToMatch[2], true)) {
    return {
      primary: `${fromToMatch[1].trim()} → ${fromToMatch[2].trim()}`,
      isContrast: true,
    };
  }
  const unitToMatch = CONTRAST_UNIT_TO_RE.exec(norm);
  if (unitToMatch && isMeaningfulContrastPair(unitToMatch[1], unitToMatch[2], true)) {
    return {
      primary: `${unitToMatch[1].trim()} → ${unitToMatch[2].trim()}`,
      isContrast: true,
    };
  }
  return null;
}

function extractBestEquationOrBound(text: string): RankedMetricCandidate | null {
  const segs = splitInlineMathSpans(text);
  const isContrastCtx = CONTRAST_VERB_RE.test(text);
  let best: RankedMetricCandidate | null = null;

  const consider = (score: number, primary: string) => {
    if (!best || score > best.score) {
      best = { score, highlight: { primary, isContrast: isContrastCtx } };
    }
  };

  for (let idx = 0; idx < segs.length; idx++) {
    const seg = segs[idx];

    if (seg.kind === 'math') {
      // Check hybrid form: complete `$LHS$` immediately followed by prose `= 2.41 MHz` or `<= 20`.
      const nextSeg = segs[idx + 1];
      if (
        nextSeg &&
        nextSeg.kind === 'prose' &&
        !/[=<>]|\\(?:le|leq|ge|geq|approx|simeq|sim)\b/.test(seg.text) &&
        seg.text.length <= 34
      ) {
        const lead = LEADING_OP_QUANT_RE.exec(nextSeg.text);
        if (lead) {
          const op = lead[1].trim();
          const rhs = lead[2].trim();
          const rhsHasUnit = UNIT_PRESENT_RE.test(rhs);
          if (!shouldSkipPreconditionEquality(seg.text, op, rhsHasUnit)) {
            const score = (rhsHasUnit ? 30 : 0) + (isInequalityOp(op) ? 20 : 10);
            consider(score, `${seg.raw} ${op} ${rhs}`);
          }
        }
      }

      // Inspect complete equations/bounds INSIDE `$...$` without ever matching partial LaTeX macros.
      for (const clause of splitTopLevelMathClauses(seg.text)) {
        if (clause.length > 56) continue;
        if (/\\(?:to|rightarrow|leftrightarrow|implies)\b|\\\\/.test(clause)) continue;
        const rel = MATH_CLAUSE_REL_RE.exec(clause);
        if (!rel) continue;
        const lhs = rel[1].trim();
        const op = rel[2].trim();
        const rhs = rel[3].trim().replace(/[.,;:]+$/, '').trim();
        if (!lhs || !rhs || lhs.length > 36 || /^\d/.test(lhs)) continue;
        // Skip chained comparisons like `0 < x < 1` where RHS still contains another relation.
        if (/[=<>]|\\(?:le|leq|ge|geq|approx)\b/.test(rhs)) continue;

        const normRhs = normalizeLatexForMetricScan(rhs);
        if (!MATH_RHS_NUMERIC_RE.test(normRhs)) continue;
        const rhsHasUnit = UNIT_PRESENT_RE.test(normRhs);
        if (shouldSkipPreconditionEquality(lhs, op, rhsHasUnit)) continue;

        const score = (rhsHasUnit ? 32 : 0) + (isInequalityOp(op) ? 22 : 10);
        consider(score, `$${clause}$`);
      }
      continue;
    }

    // Prose segment strictly outside `$...$`: safe to match prose `var = value` with backslash guard.
    PROSE_NAMED_METRIC_RE.lastIndex = 0;
    let m: RegExpExecArray | null;
    while ((m = PROSE_NAMED_METRIC_RE.exec(seg.text)) !== null) {
      const lhs = m[1].trim();
      const op = m[2].trim();
      const rhs = m[3].trim();
      const rhsHasUnit = UNIT_PRESENT_RE.test(rhs);
      if (shouldSkipPreconditionEquality(lhs, op, rhsHasUnit)) continue;
      const score = (rhsHasUnit ? 30 : 0) + (isInequalityOp(op) ? 20 : 10);
      consider(score, `${lhs} ${op} ${rhs}`);
    }
  }

  return best;
}

function extractStandaloneUnitMetric(text: string): MetricHighlight | null {
  const segs = splitInlineMathSpans(text);
  const isContrastCtx = CONTRAST_VERB_RE.test(text);

  for (const seg of segs) {
    if (seg.kind === 'prose') {
      const standalone = STANDALONE_METRIC_RE.exec(seg.text);
      if (standalone) {
        return {
          primary: standalone[1].trim(),
          isContrast: isContrastCtx,
        };
      }
    } else if (seg.kind === 'math' && seg.text.length <= 32) {
      if (/[=]|\\(?:approx|simeq|sim)\b/.test(seg.text)) continue;
      const norm = normalizeLatexForMetricScan(seg.text);
      if (MATH_STANDALONE_UNIT_RE.test(norm)) {
        return {
          primary: norm,
          isContrast: isContrastCtx,
        };
      }
    }
  }
  return null;
}

function extractMetricHighlight(node: GraphNode, punchline: string): MetricHighlight | null {
  const kind = normalizeClaimKind(node.kind);
  // Assumptions and questions always use the clean Statement / Question focal box (ADR 0004).
  if (kind === 'question' || kind === 'assumption') return null;

  const primaryTexts = [punchline, node.title].filter(Boolean);
  const allTexts = [...primaryTexts, node.statement ?? ''].filter(Boolean);

  // Tier 1: Outcome contrasts (`15.2% → 25.0%`, `2.4 MHz → 0.18 MHz`, `37.7 µs vs. 1.39 µs`).
  for (const text of allTexts) {
    const contrast = extractContrastFromText(text);
    if (contrast) return contrast;
  }

  // Tier 2: Full physical equations with units or outcome bounds (`n <= 20`, `$g_{01}/2\pi = 0.10\text{ GHz}$`),
  // skipping bare parameter/precondition equalities (`n_g = 0`, `E_J/E_C = 50`, `N_cut = 80`, `n = 21`).
  let bestPrimaryEq: RankedMetricCandidate | null = null;
  for (const text of primaryTexts) {
    const cand = extractBestEquationOrBound(text);
    if (cand && (!bestPrimaryEq || cand.score > bestPrimaryEq.score)) {
      bestPrimaryEq = cand;
    }
  }
  if (bestPrimaryEq) return bestPrimaryEq.highlight;

  if (node.statement) {
    const stmtEq = extractBestEquationOrBound(node.statement);
    if (stmtEq) return stmtEq.highlight;
  }

  // Tier 3: Standalone physical quantities with explicit units (e.g. `3%`, `37.7 µs`, `≤ 100 kHz`).
  for (const text of allTexts) {
    const standalone = extractStandaloneUnitMetric(text);
    if (standalone) return standalone;
  }

  // No genuine outcome metric found -> fall back cleanly to `'statement'` slide layout.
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
