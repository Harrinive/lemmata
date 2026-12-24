import katex from 'katex';
import { memo, useMemo } from 'react';

export interface MathSegment {
  kind: 'text' | 'code' | 'inline' | 'display';
  content: string;
}

const MATH_CONTENT_HINT_RE = /[\\_^={}|<>+\-*/~≈≠≤≥±×·∈∀∃∞∂∇α-ωΑ-Ω]/;
const CURRENCY_SPAN_RE =
  /^\d[\d,.]*\s+(?:and|or|to|per|vs|for|in|at|of|with|is|was|are|were|from|by)\b/i;

const PROTECTED_SPAN_RE =
  /```[\s\S]*?```|``[^`\n]+``|`[^`\n]+`|\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+(?<!\\)\$/g;

const LITERAL_CRLF_RE = /(?<!\\)\\r\\n/g;
const LITERAL_LF_RE =
  /(?<!\\)\\n(?!(?:u|abla|eq|e|eg|ot|ewline|less|gtr|mid|parallel|ormalsize|oindent|atural|subset|supset|subseteq|supseteq|sim|cong|approx|vdash|models|i|otag|umber|onumber|orm|ewcommand|ewenvironment|ewtheorem|ode)\b)/g;
const LITERAL_TAB_RE = /(?<!\\)\\t(?![A-Za-z])/g;

const BARE_GREEK_LATEX: Record<string, string> = {
  omega: '\\omega',
  Omega: '\\Omega',
  chi: '\\chi',
  phi: '\\phi',
  Phi: '\\Phi',
  varphi: '\\varphi',
  Delta: '\\Delta',
  delta: '\\delta',
  alpha: '\\alpha',
  beta: '\\beta',
  gamma: '\\gamma',
  Gamma: '\\Gamma',
  kappa: '\\kappa',
  lambda: '\\lambda',
  Lambda: '\\Lambda',
  sigma: '\\sigma',
  Sigma: '\\Sigma',
  tau: '\\tau',
  theta: '\\theta',
  Theta: '\\Theta',
  psi: '\\psi',
  Psi: '\\Psi',
  eta: '\\eta',
  zeta: '\\zeta',
  xi: '\\xi',
  Xi: '\\Xi',
  epsilon: '\\epsilon',
  varepsilon: '\\varepsilon',
  mu: '\\mu',
  nu: '\\nu',
  rho: '\\rho',
};

const BARE_TEXT_SUBS = new Set([
  'crit', 'eff', 'ext', 'osc', 'res', 'cav', 'phot', 'rot', 'tot', 'int',
  'rms', 'avg', 'sat', 'ref', 'lab', 'min', 'max', 'ion', 'safe', 'leak',
  'cut', 'th', 'dc', 'ac', 'rf', 'qr', 'qd', 'qb', 'ph', 'tr', 'eq', 'in', 'out',
  'worst', 'dress', 'mist', 'pois', 'bare', 'full', 'rwa', 'ch', 'lk', 'lim',
  'peak', 'lo', 'hi', 'rel', 'abs', 'opt', 'best', 'nom', 'win', 'band',
]);

const BARE_GREEK_HEAD_PATTERN = Object.keys(BARE_GREEK_LATEX).join('|');
const BARE_SUB_WORDS =
  'crit|eff|ext|osc|res|cav|phot|rot|tot|int|rms|avg|sat|ref|lab|min|max|ion|safe|leak\\d?|lk\\d?|cut|bar|th|dc|ac|rf|qr|qd|qb|ph|tr|eq|in|out|worst|dress|mist|pois|bare|full|rwa|ch|lim|peak|lo|hi|rel|abs|opt|best|nom|win|band|phi|varphi';
const BARE_SUB_SEG_FIRST =
  `\\{[A-Za-z0-9\\\\,+\\-<>=]+\\}|(?:>=|<=|!=|[<>])\\d{1,3}|[0-9]{1,3}|(?:${BARE_SUB_WORDS})|[A-Za-z]{1,2}[0-9]?`;
const BARE_SUB_SEG_EXTRA =
  `(?:>=|<=|!=|[<>])\\d{1,3}|[0-9]{1,2}|(?:${BARE_SUB_WORDS})|[wxyz01]`;
const BARE_SUB_PATTERN = `(?:${BARE_SUB_SEG_FIRST})(?:_(?:${BARE_SUB_SEG_EXTRA})){0,2}`;
const BARE_SUP_PATTERN =
  '\\{[A-Za-z0-9\\\\,+\\-*]+\\}|\\([A-Za-z0-9,+\\-*]+\\)|[+-]?\\d{1,2}|[A-Za-z](?![A-Za-z0-9_])|\\*';

const BARE_MATH_FAST_RE = /[_>^|]|\bDelta\b|\blog10\(/;

const BARE_MATH_PROTECTED_RE =
  /```[\s\S]*?```|``[^`\n]+``|`[^`\n]+`|\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+(?<!\\)\$|https?:\/\/\S+|\b[\w./-]+\.(?:py|md|h5|hdf5|png|svg|jpe?g|webp|pdf|json|jsonl|ya?ml|csv|tsv|npz|npy|tex|bib|toml|sh|txt)\b/gi;

const BARE_ATOM_RE = new RegExp(
  [
    // 1. Ket notation: |0>, |1>, |g>, |e>
    `(\\|[0-9A-Za-z]{1,3}>)`,
    // 2. Absolute-value Greek symbols (with optional sub/sup/arg): |chi|, |chi_10|, |chi_10(0)|, |Delta|
    `(?<![A-Za-z0-9_\\\\$\`|])\\|((?:${BARE_GREEK_HEAD_PATTERN})(?:_${BARE_SUB_PATTERN})?(?:\\^${BARE_SUP_PATTERN})?(?:\\([0-9A-Za-z_.,+-]+\\))?)\\|(?![A-Za-z0-9_|])`,
    // 3. Scientific power of 10: 10^-5, 10^{-5}
    `(?<![A-Za-z0-9_\\\\$\`])(10)\\^(\\{[+-]?\\d+\\}|[+-]?\\d+)(?![A-Za-z0-9_])`,
    // 4. Subscripted and/or superscripted physics atom: n_ion^(0), n_ion_worst, P_>=3, N_t^(0), Delta^2, g^2
    `(?<![A-Za-z0-9_\\\\$\`])((?:${BARE_GREEK_HEAD_PATTERN})|[A-Za-z])(?:_(${BARE_SUB_PATTERN})(?:\\^(${BARE_SUP_PATTERN}))?|\\^(${BARE_SUP_PATTERN}))(?![A-Za-z0-9_]|\\.[A-Za-z])`,
    // 5. Standalone Delta symbol in physics prose
    `(?<![A-Za-z0-9_\\\\$\`/.-])(Delta)(?![A-Za-z0-9_\\^/.-])`,
  ].join('|'),
  'g',
);

const MATH_SENTINEL_OPEN = '\uE000';
const MATH_SENTINEL_CLOSE = '\uE001';

function formatBareSubPart(part: string): string {
  const cmpMatch = /^(>=|<=|!=|[<>])(\d+)$/.exec(part);
  if (cmpMatch) {
    return `${toTexOp(cmpMatch[1])} ${cmpMatch[2]}`;
  }
  if (part === 'phi' || part === 'varphi') {
    return `\\${part}`;
  }
  if (/^\d+$/.test(part) || part.length === 1) {
    return part;
  }
  const leakNum = /^(leak|lk)(\d+)$/i.exec(part);
  if (leakNum) {
    return `\\text{${leakNum[1]}}${leakNum[2]}`;
  }
  if (BARE_TEXT_SUBS.has(part.toLowerCase())) {
    return `\\text{${part}}`;
  }
  return part;
}

function formatBareSuperscript(rawSup: string): string {
  if (!rawSup) return '';
  if (rawSup.startsWith('{') && rawSup.endsWith('}')) {
    return `^${rawSup}`;
  }
  if (rawSup.startsWith('(') && rawSup.endsWith(')')) {
    return `^{${rawSup}}`;
  }
  if (rawSup === '*') {
    return '^{*}';
  }
  return rawSup.length === 1 ? `^${rawSup}` : `^{${rawSup}}`;
}

function formatBareAtom(head: string, rawSub?: string, rawSup?: string): string {
  const supTex = rawSup ? formatBareSuperscript(rawSup) : '';
  const macro = BARE_GREEK_LATEX[head] ?? head;

  if (!rawSub) {
    return `${macro}${supTex}`;
  }

  if (rawSub.startsWith('{') && rawSub.endsWith('}')) {
    return `${macro}_${rawSub}${supTex}`;
  }

  const parts = rawSub.split('_').filter(Boolean);
  if ((head === 'n' || head === 'N') && parts[0] === 'bar') {
    const rest = parts.slice(1);
    if (rest.length === 0) {
      return `\\bar{${head}}${supTex}`;
    }
    const restTex = rest.map(formatBareSubPart).join(',\\,');
    return `\\bar{${head}}_{${restTex}}${supTex}`;
  }

  if (parts.length === 1) {
    const single = parts[0];
    if (/^\d$/.test(single) || (single.length === 1 && /^[A-Za-z]$/.test(single))) {
      return `${macro}_${single}${supTex}`;
    }
    return `${macro}_{${formatBareSubPart(single)}}${supTex}`;
  }

  const joined = parts.map(formatBareSubPart).join(',\\,');
  return `${macro}_{${joined}}${supTex}`;
}

function formatBareAbsAtom(inner: string): string {
  const m = new RegExp(
    `^((?:${BARE_GREEK_HEAD_PATTERN}))(?:_(${BARE_SUB_PATTERN}))?(?:\\^(${BARE_SUP_PATTERN}))?(\\([0-9A-Za-z_.,+-]+\\))?$`,
  ).exec(inner);
  if (!m) {
    return `|${BARE_GREEK_LATEX[inner] ?? inner}|`;
  }
  const core = formatBareAtom(m[1], m[2], m[3]);
  const arg = m[4] ? m[4] : '';
  return `|${core}${arg}|`;
}

function toTexOp(op: string): string {
  switch (op) {
    case '<->':
      return '\\leftrightarrow';
    case '->':
      return '\\to';
    case '<=':
      return '\\leq';
    case '>=':
      return '\\geq';
    case '!=':
      return '\\neq';
    default:
      return op;
  }
}

function promoteBareMathChunk(chunk: string): string {
  if (!BARE_MATH_FAST_RE.test(chunk)) return chunk;
  let promoted = false;
  let out = chunk.replace(
    BARE_ATOM_RE,
    (
      _m,
      ket: string | undefined,
      absInner: string | undefined,
      tenBase: string | undefined,
      tenExp: string | undefined,
      head: string | undefined,
      sub: string | undefined,
      subSup: string | undefined,
      directSup: string | undefined,
      standaloneDelta: string | undefined,
    ) => {
      promoted = true;
      if (ket) {
        return `${MATH_SENTINEL_OPEN}|${ket.slice(1, -1)}\\rangle${MATH_SENTINEL_CLOSE}`;
      }
      if (absInner) {
        return `${MATH_SENTINEL_OPEN}${formatBareAbsAtom(absInner)}${MATH_SENTINEL_CLOSE}`;
      }
      if (tenBase && tenExp) {
        return `${MATH_SENTINEL_OPEN}10${formatBareSuperscript(tenExp)}${MATH_SENTINEL_CLOSE}`;
      }
      if (standaloneDelta) {
        return `${MATH_SENTINEL_OPEN}\\Delta${MATH_SENTINEL_CLOSE}`;
      }
      return `${MATH_SENTINEL_OPEN}${formatBareAtom(head ?? '', sub, subSup ?? directSup)}${MATH_SENTINEL_CLOSE}`;
    },
  );
  if (!promoted) return chunk;

  // Fold log10(max P_>=3) / log10(X) into clean LaTeX
  out = out.replace(
    /\blog10\(\s*(?:(max|min)\s+)?\uE000([^\uE001]+)\uE001\s*\)/g,
    (_m, agg: string | undefined, inner: string) =>
      `${MATH_SENTINEL_OPEN}\\log_{10}(${agg ? `\\${agg} ` : ''}${inner})${MATH_SENTINEL_CLOSE}`,
  );

  // Merge numeric factors, parenthesized denominators, function application, and binary operators
  for (let pass = 0; pass < 4; pass++) {
    const next = out
      .replace(
        /\((\d+(?:\.\d+)?)\s+\uE000([^\uE001]+)\uE001\)/g,
        `(${MATH_SENTINEL_OPEN}$1 $2${MATH_SENTINEL_CLOSE})`,
      )
      .replace(
        /\uE000([^\uE001]+)\uE001\s*\/\s*\(\uE000([^\uE001]+)\uE001\)/g,
        `${MATH_SENTINEL_OPEN}$1/($2)${MATH_SENTINEL_CLOSE}`,
      )
      .replace(
        /\uE000([^\uE001]+)\uE001\(\uE000([^\uE001]+)\uE001\)/g,
        `${MATH_SENTINEL_OPEN}$1($2)${MATH_SENTINEL_CLOSE}`,
      )
      .replace(
        /\uE000([^\uE001]+)\uE001(\s*)(<->|->|<=|>=|!=|\/|=|<|>)(\s*)\uE000([^\uE001]+)\uE001/g,
        (_m, lhs: string, _s1: string, op: string, _s2: string, rhs: string) => {
          const texOp = toTexOp(op);
          const sep = op === '/' ? '/' : ` ${texOp} `;
          return `${MATH_SENTINEL_OPEN}${lhs}${sep}${rhs}${MATH_SENTINEL_CLOSE}`;
        },
      );
    if (next === out) break;
    out = next;
  }

  // Fold trailing numeric comparison/value like N_t >= 16, n_g = 0, N_t^(0)=0.15, n_bar <= 20-32
  out = out.replace(
    /\uE000([^\uE001]+)\uE001\s*(<=|>=|!=|=|<|>)\s*(-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?)(?!\.\.|[A-Za-z_])/g,
    (_m, lhs: string, op: string, rhs: string) => {
      const formattedRhs = rhs.includes('-') && !rhs.startsWith('-')
        ? rhs.replace('-', '\\text{--}')
        : rhs;
      return `${MATH_SENTINEL_OPEN}${lhs} ${toTexOp(op)} ${formattedRhs}${MATH_SENTINEL_CLOSE}`;
    },
  );

  return out.replace(/\uE000/g, '$').replace(/\uE001/g, '$');
}

/**
 * Promote unambiguous bare physics notation (e.g. `E_6(n_g)`, `n_ion^(0)`, `n_ion_worst`,
 * `P_>=3`, `|chi|`, `Delta^2/(4 g^2)`, `N_t >= 16`, `|1> <-> |6>`) outside existing math,
 * code, URLs, and file paths.
 */
export function promoteBarePhysicsMath(input: string): string {
  if (!input || !BARE_MATH_FAST_RE.test(input)) return input;
  let out = '';
  let last = 0;
  BARE_MATH_PROTECTED_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = BARE_MATH_PROTECTED_RE.exec(input)) !== null) {
    if (m.index > last) {
      out += promoteBareMathChunk(input.slice(last, m.index));
    }
    out += m[0];
    last = m.index + m[0].length;
  }
  if (last < input.length) {
    out += promoteBareMathChunk(input.slice(last));
  }
  return out;
}

function unescapeProseChunk(chunk: string): string {
  if (!chunk.includes('\\')) return chunk;
  return chunk
    .replace(LITERAL_CRLF_RE, '\n')
    .replace(LITERAL_LF_RE, '\n')
    .replace(LITERAL_TAB_RE, ' ');
}

/**
 * Convert literal `\n`, `\r\n`, and `\t` escapes outside math and code spans into
 * real newlines/spaces while preserving LaTeX macros (`\nu`, `\nabla`, `\neq`, `\text`, etc.).
 */
export function normalizeProseEscapes(input?: string | null, singleLine = false): string {
  if (!input) return '';
  let raw = input.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  if (raw.includes('\\')) {
    let out = '';
    let last = 0;
    PROTECTED_SPAN_RE.lastIndex = 0;
    let m: RegExpExecArray | null;
    while ((m = PROTECTED_SPAN_RE.exec(raw)) !== null) {
      if (m.index > last) {
        out += unescapeProseChunk(raw.slice(last, m.index));
      }
      out += m[0];
      last = m.index + m[0].length;
    }
    if (last < raw.length) {
      out += unescapeProseChunk(raw.slice(last));
    }
    raw = out;
  }
  if (singleLine) {
    return raw.replace(/\s*\n+\s*/g, ' ').trim();
  }
  return raw;
}

function findUnescapedDelimiter(text: string, start: number, delim: string): number {
  let idx = start;
  const limit = text.length - delim.length;
  while (idx <= limit) {
    if (text[idx] === '\\') {
      if (delim.startsWith('\\') && text.startsWith(delim, idx)) {
        return idx;
      }
      idx += 2;
      continue;
    }
    if (text.startsWith(delim, idx)) {
      return idx;
    }
    idx += 1;
  }
  return -1;
}

function findInlineDollarEnd(text: string, openIdx: number): number {
  for (let j = openIdx + 1; j < text.length; j++) {
    const ch = text[j];
    if (ch === '\\') {
      j += 1;
      continue;
    }
    if (ch === '\n') return -1;
    if (ch === '$') {
      if (text[j + 1] === '$') return -1;
      const rawInner = text.slice(openIdx + 1, j);
      const trimmed = rawInner.trim();
      if (!trimmed) return -1;
      if (CURRENCY_SPAN_RE.test(trimmed)) return -1;
      const hasEdgeSpace = /\s/.test(rawInner[0]) || /\s/.test(rawInner[rawInner.length - 1]);
      const hasMathHint = MATH_CONTENT_HINT_RE.test(trimmed);
      if (hasEdgeSpace && !hasMathHint) return -1;
      const nextCh = text[j + 1];
      if (nextCh && /\d/.test(nextCh) && (/^\d/.test(trimmed) || !hasMathHint)) {
        return -1;
      }
      return j;
    }
  }
  return -1;
}

function findInlineCodeEnd(text: string, openIdx: number, tickRun: number): number {
  let j = openIdx + tickRun;
  while (j <= text.length - tickRun) {
    if (text[j] === '\n') return -1;
    if (text[j] === '`') {
      let closeRun = 0;
      while (j + closeRun < text.length && text[j + closeRun] === '`') {
        closeRun += 1;
      }
      if (closeRun === tickRun) {
        return j;
      }
      j += closeRun;
      continue;
    }
    j += 1;
  }
  return -1;
}

/**
 * Parse text containing `$$...$$`, `\[...\]`, `\(...\)`, `$...$` math spans and
 * inline Markdown `` `code` `` spans outside math mode while cleanly preserving
 * escaped `\$`, escaped `` \` ``, and bare currency amounts like `$100`.
 */
export function parseMathSegments(input: string): MathSegment[] {
  const segments: MathSegment[] = [];
  const text = promoteBarePhysicsMath(normalizeProseEscapes(input ?? ''));
  let i = 0;
  let textBuf = '';

  const flushText = () => {
    if (textBuf) {
      segments.push({ kind: 'text', content: textBuf });
      textBuf = '';
    }
  };

  while (i < text.length) {
    if (text[i] === '\\' && text[i + 1] === '$') {
      textBuf += '$';
      i += 2;
      continue;
    }

    if (text[i] === '\\' && text[i + 1] === '`') {
      textBuf += '`';
      i += 2;
      continue;
    }

    if (text[i] === '$' && text[i + 1] === '$') {
      const end = findUnescapedDelimiter(text, i + 2, '$$');
      if (end > i + 2) {
        const expr = text.slice(i + 2, end).trim();
        if (expr) {
          flushText();
          segments.push({ kind: 'display', content: expr });
          i = end + 2;
          continue;
        }
      }
    }

    if (text[i] === '\\' && text[i + 1] === '[') {
      const end = findUnescapedDelimiter(text, i + 2, '\\]');
      if (end > i + 2) {
        const expr = text.slice(i + 2, end).trim();
        if (expr) {
          flushText();
          segments.push({ kind: 'display', content: expr });
          i = end + 2;
          continue;
        }
      }
    }

    if (text[i] === '\\' && text[i + 1] === '(') {
      const end = findUnescapedDelimiter(text, i + 2, '\\)');
      if (end > i + 2) {
        const expr = text.slice(i + 2, end).trim();
        if (expr) {
          flushText();
          segments.push({ kind: 'inline', content: expr });
          i = end + 2;
          continue;
        }
      }
    }

    if (text[i] === '$' && text[i + 1] !== '$') {
      const end = findInlineDollarEnd(text, i);
      if (end > i + 1) {
        const expr = text.slice(i + 1, end).trim();
        if (expr) {
          flushText();
          segments.push({ kind: 'inline', content: expr });
          i = end + 1;
          continue;
        }
      }
    }

    if (text[i] === '`') {
      let tickRun = 0;
      while (i + tickRun < text.length && text[i + tickRun] === '`') {
        tickRun += 1;
      }
      if (tickRun === 1 || tickRun === 2) {
        const closeIdx = findInlineCodeEnd(text, i, tickRun);
        if (closeIdx !== -1) {
          const rawInner = text.slice(i + tickRun, closeIdx);
          if (rawInner.trim()) {
            flushText();
            const codeContent =
              rawInner.length >= 2 && rawInner.startsWith(' ') && rawInner.endsWith(' ')
                ? rawInner.slice(1, -1)
                : rawInner;
            segments.push({ kind: 'code', content: codeContent });
            i = closeIdx + tickRun;
            continue;
          }
        }
      }
      textBuf += text.slice(i, i + tickRun);
      i += tickRun;
      continue;
    }

    textBuf += text[i];
    i += 1;
  }

  flushText();
  return segments;
}

const LATEX_MACRO_SPEECH: ReadonlyArray<readonly [RegExp, string]> = [
  [/\\(?:left|right|bigl?|bigr?|Bigl?|Bigr?|biggl?|biggr?|Biggl?|Biggr?|displaystyle|textstyle|scriptstyle)\b/g, ''],
  [/\\(?:quad|qquad|enspace|thinspace)\b/g, ' '],
  [/\\[,;:!]/g, ' '],
  [/\\langle\b/g, '<'],
  [/\\rangle\b/g, '>'],
  [/\\lVert\b|\\rVert\b/g, '||'],
  [/\\lvert\b|\\rvert\b|\\vert\b|\\mid\b/g, '|'],
  [/\\Phi\b/g, 'Phi'],
  [/\\(?:varphi|phi)\b/g, 'phi'],
  [/\\chi\b/g, 'chi'],
  [/\\Omega\b/g, 'Omega'],
  [/\\omega\b/g, 'omega'],
  [/\\alpha\b/g, 'alpha'],
  [/\\beta\b/g, 'beta'],
  [/\\Gamma\b/g, 'Gamma'],
  [/\\gamma\b/g, 'gamma'],
  [/\\Delta\b/g, 'Delta'],
  [/\\delta\b/g, 'delta'],
  [/\\(?:varepsilon|epsilon)\b/g, 'epsilon'],
  [/\\zeta\b/g, 'zeta'],
  [/\\eta\b/g, 'eta'],
  [/\\Theta\b/g, 'Theta'],
  [/\\(?:vartheta|theta)\b/g, 'theta'],
  [/\\kappa\b/g, 'kappa'],
  [/\\Lambda\b/g, 'Lambda'],
  [/\\lambda\b/g, 'lambda'],
  [/\\mu\b/g, 'mu'],
  [/\\nu\b/g, 'nu'],
  [/\\Xi\b/g, 'Xi'],
  [/\\xi\b/g, 'xi'],
  [/\\Pi\b/g, 'Pi'],
  [/\\pi\b/g, 'pi'],
  [/\\(?:varrho|rho)\b/g, 'rho'],
  [/\\Sigma\b/g, 'Sigma'],
  [/\\sigma\b/g, 'sigma'],
  [/\\tau\b/g, 'tau'],
  [/\\Psi\b/g, 'Psi'],
  [/\\psi\b/g, 'psi'],
  [/\\hbar\b/g, 'hbar'],
  [/\\ell\b/g, 'l'],
  [/\\infty\b/g, 'infinity'],
  [/\\partial\b/g, 'd'],
  [/\\nabla\b/g, 'grad'],
  [/\\dagger\b/g, 'dagger'],
  [/\\times\b/g, ' x '],
  [/\\cdot\b/g, ' * '],
  [/\\pm\b/g, ' +/- '],
  [/\\mp\b/g, ' -/+ '],
  [/\\approx\b/g, ' approx '],
  [/\\equiv\b/g, ' = '],
  [/\\sim\b/g, ' ~ '],
  [/\\neq\b|\\ne\b/g, ' != '],
  [/\\leq\b|\\le\b/g, ' <= '],
  [/\\geq\b|\\ge\b/g, ' >= '],
  [/\\ll\b/g, ' << '],
  [/\\gg\b/g, ' >> '],
  [/\\(?:to|rightarrow)\b/g, ' to '],
  [/\\leftarrow\b/g, ' from '],
  [/\\leftrightarrow\b/g, ' <-> '],
  [/\\Rightarrow\b/g, ' => '],
  [/\\in\b/g, ' in '],
  [/\\propto\b/g, ' proportional to '],
];

function latexExprToAccessibleText(expr: string): string {
  let out = expr;
  for (let pass = 0; pass < 3; pass++) {
    const next = out.replace(/\\d?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, '$1 / $2');
    if (next === out) break;
    out = next;
  }
  for (let pass = 0; pass < 4; pass++) {
    const next = out
      .replace(
        /\\(?:text|textrm|textit|textbf|mathrm|mathbf|mathit|mathcal|mathbb|mathsf|operatorname|hat|bar|tilde|vec|dot|ddot|overline|underline)\s*\{([^{}]*)\}/g,
        ' $1 ',
      )
      .replace(/\\(?:hat|bar|tilde|vec|dot|ddot)\s+([A-Za-z0-9\\]+)/g, ' $1 ');
    if (next === out) break;
    out = next;
  }
  for (const [re, repl] of LATEX_MACRO_SPEECH) {
    out = out.replace(re, repl);
  }
  out = out.replace(/\\([A-Za-z]+)/g, ' $1 ');
  out = out
    .replace(/_\s*\{([0-9]+)\}/g, '$1')
    .replace(/_\s*\{([^{}]*)\}/g, ' $1')
    .replace(/_\s*([0-9]+)/g, '$1')
    .replace(/_\s*([A-Za-z])/g, ' $1')
    .replace(/\^\s*\{([^{}]*)\}/g, ' $1')
    .replace(/\^\s*([A-Za-z0-9+\-]+)/g, ' $1')
    .replace(/[{}]/g, '');
  return out.replace(/\s+/g, ' ').trim();
}

/**
 * Strip LaTeX delimiters and convert math macros into clean screen-reader text
 * so interactive buttons wrapping pure-KaTeX controls always carry an accessible name.
 */
export function stripLatexToAccessibleText(input?: string | null): string {
  if (!input) return '';
  const segments = parseMathSegments(input);
  let out = '';
  for (const seg of segments) {
    if (seg.kind === 'text' || seg.kind === 'code') {
      out += seg.content;
    } else {
      const spoken = latexExprToAccessibleText(seg.content);
      if (spoken) {
        out += `${out && !/\s$/.test(out) ? ' ' : ''}${spoken} `;
      }
    }
  }
  return out
    .replace(/\s+/g, ' ')
    .replace(/\s+([,.;:?!)\]])/g, '$1')
    .replace(/([(\[])\s+/g, '$1')
    .trim();
}

export interface MathTextProps {
  text: string;
  className?: string;
  inlineOnly?: boolean;
  htmlOnly?: boolean;
}

const TRAILING_PUNCT_RE = /^([),.;:!?\]}\u201d\u2019]+)/;
const LEADING_OPEN_RE = /([(\[{\u201c\u2018]+)$/;

type BoundMathItem =
  | { key: number; kind: 'text'; content: string }
  | { key: number; kind: 'code'; content: string }
  | { key: number; kind: 'display'; html: string }
  | { key: number; kind: 'inline'; html: string; lead: string; trail: string };

const INLINE_BOLD_RE = /(^|[^\w])(\*\*(?!\s)([^\n*](?:[^\n]*?[^\n\s*])?)\*\*)(?=[^\w]|$)/g;

function renderProseWithBold(content: string, keyPrefix: number) {
  if (!content.includes('**')) {
    return <span key={keyPrefix}>{content}</span>;
  }
  const parts: Array<string | { bold: string }> = [];
  let last = 0;
  INLINE_BOLD_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = INLINE_BOLD_RE.exec(content)) !== null) {
    const lead = m[1] ?? '';
    const boldStart = m.index + lead.length;
    if (boldStart > last) {
      parts.push(content.slice(last, boldStart));
    }
    parts.push({ bold: m[3] });
    last = boldStart + m[2].length;
  }
  if (parts.length === 0) {
    return <span key={keyPrefix}>{content}</span>;
  }
  if (last < content.length) {
    parts.push(content.slice(last));
  }
  return (
    <span key={keyPrefix}>
      {parts.map((part, idx) =>
        typeof part === 'string' ? (
          <span key={idx}>{part}</span>
        ) : (
          <strong key={idx}>{part.bold}</strong>
        ),
      )}
    </span>
  );
}

export const MathText = memo(function MathText({
  text,
  className,
  inlineOnly = false,
  htmlOnly = false,
}: MathTextProps) {
  const rendered = useMemo<BoundMathItem[]>(() => {
    const rawSegs = parseMathSegments(text ?? '');
    const items: BoundMathItem[] = [];

    // Bind immediate leading openers `(` / `[` and trailing punctuation `)`, `,`, `.`, `;`, `:`
    // onto adjacent inline KaTeX spans so punctuation never orphans onto its own line.
    const leads = new Array<string>(rawSegs.length).fill('');
    const trails = new Array<string>(rawSegs.length).fill('');

    for (let idx = 0; idx < rawSegs.length; idx++) {
      const seg = rawSegs[idx];
      const isInline = seg.kind === 'inline' || (inlineOnly && seg.kind === 'display');
      if (!isInline) continue;

      if (idx + 1 < rawSegs.length && rawSegs[idx + 1].kind === 'text') {
        const mTrail = TRAILING_PUNCT_RE.exec(rawSegs[idx + 1].content);
        if (mTrail) {
          trails[idx] = mTrail[1];
          rawSegs[idx + 1].content = rawSegs[idx + 1].content.slice(mTrail[1].length);
        }
      }
      if (idx - 1 >= 0 && rawSegs[idx - 1].kind === 'text') {
        const mLead = LEADING_OPEN_RE.exec(rawSegs[idx - 1].content);
        if (mLead) {
          leads[idx] = mLead[1];
          rawSegs[idx - 1].content = rawSegs[idx - 1].content.slice(
            0,
            rawSegs[idx - 1].content.length - mLead[1].length,
          );
        }
      }
    }

    for (let idx = 0; idx < rawSegs.length; idx++) {
      const seg = rawSegs[idx];
      if (seg.kind === 'text') {
        if (!seg.content) continue;
        items.push({ key: idx, kind: 'text', content: seg.content });
        continue;
      }
      if (seg.kind === 'code') {
        items.push({ key: idx, kind: 'code', content: seg.content });
        continue;
      }
      const displayMode = !inlineOnly && seg.kind === 'display';
      const html = katex.renderToString(seg.content, {
        displayMode,
        throwOnError: false,
        strict: 'ignore',
        trust: false,
        output: htmlOnly ? 'html' : 'htmlAndMathml',
      });
      if (displayMode) {
        items.push({ key: idx, kind: 'display', html });
      } else {
        items.push({ key: idx, kind: 'inline', html, lead: leads[idx], trail: trails[idx] });
      }
    }
    return items;
  }, [text, inlineOnly, htmlOnly]);

  const hasMath = rendered.some((r) => r.kind === 'inline' || r.kind === 'display');
  const accessibleLabel = useMemo(
    () => (htmlOnly && hasMath ? stripLatexToAccessibleText(text) : undefined),
    [htmlOnly, hasMath, text],
  );

  return (
    <span
      className={className}
      aria-label={accessibleLabel}
      data-math-rendered={hasMath ? 'true' : undefined}
    >
      {rendered.map((item) => {
        if (item.kind === 'text') {
          return renderProseWithBold(item.content, item.key);
        }
        if (item.kind === 'code') {
          return (
            <code key={item.key} className="wb-inline-code">
              {item.content}
            </code>
          );
        }
        if (item.kind === 'display') {
          return (
            <span
              key={item.key}
              className="phys-math-display"
              data-math-rendered="true"
              dangerouslySetInnerHTML={{ __html: item.html }}
            />
          );
        }
        if (item.lead || item.trail) {
          return (
            <span key={item.key} className="phys-math-nowrap">
              {item.lead}
              <span
                className="phys-math-inline"
                data-math-rendered="true"
                dangerouslySetInnerHTML={{ __html: item.html }}
              />
              {item.trail}
            </span>
          );
        }
        return (
          <span
            key={item.key}
            className="phys-math-inline"
            data-math-rendered="true"
            dangerouslySetInnerHTML={{ __html: item.html }}
          />
        );
      })}
    </span>
  );
});
