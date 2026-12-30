import katex from 'katex';
import { memo, useMemo } from 'react';

export interface MathSegment {
  kind: 'text' | 'code' | 'inline' | 'display';
  content: string;
}

const MATH_CACHE_LIMIT = 2048;
const PARSE_SEGMENTS_CACHE = new Map<string, readonly MathSegment[]>();
const KATEX_HTML_CACHE = new Map<string, string>();
const ACCESSIBLE_TEXT_CACHE = new Map<string, string>();

function cacheSetBounded<V>(cache: Map<string, V>, key: string, value: V): V {
  if (cache.size >= MATH_CACHE_LIMIT) {
    const oldest = cache.keys().next();
    if (!oldest.done) {
      cache.delete(oldest.value);
    }
  }
  cache.set(key, value);
  return value;
}

function renderKatexCached(
  content: string,
  displayMode: boolean,
  htmlOnly: boolean,
): string {
  const key = `${displayMode ? 1 : 0}|${htmlOnly ? 1 : 0}|${content}`;
  const cached = KATEX_HTML_CACHE.get(key);
  if (cached !== undefined) return cached;
  const html = katex.renderToString(content, {
    displayMode,
    throwOnError: false,
    strict: 'ignore',
    trust: false,
    output: htmlOnly ? 'html' : 'htmlAndMathml',
  });
  return cacheSetBounded(KATEX_HTML_CACHE, key, html);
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
  'par', 'gnd', 'arm', 'bot', 'top', 'rail', 'bulk', 'sys', 'env', 'ind',
  'cap', 'odd', 'even', 'sym', 'asym', 'kin', 'pot', 'shunt', 'sub', 'loc',
  'net', 'mid', 'diag', 'lin', 'iso', 'vac', 'cpl', 'drv',
]);

const BARE_GREEK_HEAD_PATTERN = Object.keys(BARE_GREEK_LATEX).join('|');
const HYPHEN_GREEK_ALLOWLIST = [
  'omega', 'Omega', 'chi', 'phi', 'Phi', 'varphi',
  'Delta', 'delta', 'alpha', 'beta', 'gamma', 'Gamma',
  'kappa', 'lambda', 'Lambda', 'sigma', 'Sigma',
  'tau', 'theta', 'Theta', 'eta', 'zeta', 'xi', 'Xi',
  'epsilon', 'varepsilon', 'mu', 'nu', 'rho', 'psi', 'Psi',
];
const HYPHEN_GREEK_PATTERN = HYPHEN_GREEK_ALLOWLIST.join('|');
const HYPHEN_GREEK_SUFFIX_WORDS =
  'matched|limited|dominated|dependent|independent|biased|tuned|resolved|enhanced|suppressed|induced|driven|coupled|shifted|broadened|protected|insensitive|sensitive|squared|like|type|only|free|rich|poor|scale|scales|regime|band|window|sweep|scan|branch|mode|point|points|axis|grid|rate|shift|gap|split|splitting|ray|rays|function|functions';
const BARE_SUB_WORDS =
  'crit|eff|ext|osc|res|cav|phot|rot|tot|int|rms|avg|sat|ref|lab|min|max|ion|safe|leak\\d?|lk\\d?|cut|bar|th|dc|ac|rf|qr|qd|qb|ph|tr|eq|in|out|worst|dress|mist|pois|bare|full|rwa|ch|lim|peak|lo|hi|rel|abs|opt|best|nom|win|band|par|gnd|arm|bot|top|rail|bulk|sys|env|ind|cap|odd|even|sym|asym|kin|pot|shunt|sub|loc|net|mid|diag|lin|iso|vac|cpl|drv|phi|varphi';
const BARE_BRACED_SUB_PATTERN =
  '\\{(?=[ \\t]*[^}\\s])(?:\\\\[A-Za-z]+\\{[A-Za-z0-9,+\\- ]+\\}|[A-Za-z0-9\\\\,+\\-<>=!*/().\' ]){1,32}\\}';
const BARE_BRACED_SUP_PATTERN =
  '\\{(?=[ \\t]*[^}\\s])(?:\\\\[A-Za-z]+\\{[A-Za-z0-9,+\\- ]+\\}|[A-Za-z0-9\\\\,+\\-<>=!*/().\' ]){1,24}\\}';
const BARE_SUB_SEG_UNBRACED =
  `(?:>=|<=|!=|[<>])\\d{1,3}|[0-9]{1,3}|(?:${BARE_SUB_WORDS})|[A-Za-z]{1,2}[0-9]?|\\*`;
const BARE_SUB_SEG_EXTRA =
  `(?:>=|<=|!=|[<>])\\d{1,3}|[0-9]{1,2}|(?:${BARE_SUB_WORDS})|[wxyz01]|\\*`;
const BARE_SUB_PATTERN =
  `(?:${BARE_BRACED_SUB_PATTERN}|(?:${BARE_SUB_SEG_UNBRACED})(?:_(?:${BARE_SUB_SEG_EXTRA})|,(?:${BARE_SUB_SEG_UNBRACED})(?!_)){0,2})`;
const BARE_SUP_PATTERN =
  `${BARE_BRACED_SUP_PATTERN}|\\([A-Za-z0-9,+\\-*]+\\)|[+-]?(?:\\d{1,2}|inf(?:ty)?)(?![A-Za-z0-9_])|[A-Za-z]{1,8}(?![A-Za-z0-9_])|\\*`;

const BARE_MATH_FAST_RE = new RegExp(
  `[_<>^|=]|\\bDelta\\b|\\blog10\\(|\\bO\\((?:${BARE_GREEK_HEAD_PATTERN})\\)|\\/\\s*2pi(?![A-Za-z0-9_])|(?:[A-Za-z]{2,}-(?:${HYPHEN_GREEK_PATTERN})|(?:${HYPHEN_GREEK_PATTERN})-(?:${HYPHEN_GREEK_SUFFIX_WORDS}))(?![A-Za-z0-9_])`,
);

const BARE_MATH_PROTECTED_RE =
  /```[\s\S]*?```|``[^`\n]+``|`[^`\n]+`|\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+(?<!\\)\$|https?:\/\/\S+|\b[\w./-]+\.(?:py|md|h5|hdf5|png|svg|jpe?g|webp|pdf|json|jsonl|ya?ml|csv|tsv|npz|npy|tex|bib|toml|sh|txt)\b/gi;

const BARE_OP_LATEX: Record<string, string> = {
  sum: '\\sum',
  prod: '\\prod',
  int: '\\int',
  lim: '\\lim',
  min: '\\min',
  max: '\\max',
  sup: '\\sup',
  inf: '\\inf',
  argmin: '\\operatorname*{arg\\,min}',
  argmax: '\\operatorname*{arg\\,max}',
};

const UNBRACED_OP_SUB_STOPWORDS = new Set([
  'in', 'at', 'of', 'to', 'by', 'on', 'or', 'is', 'as', 'no', 'vs', 'up', 'id',
  'if', 'it', 'do', 'go', 'so', 'an', 'be', 'we', 'he', 'me', 'my', 'us', 'ok',
  'eq', 'th', 'dc', 'ac', 'rf', 'ch', 'lo', 'hi',
]);

const BARE_ATOM_RE = new RegExp(
  [
    // 1. Ket notation: |0>, |1>, |g>, |e>
    `(?<ket>\\|[0-9A-Za-z]{1,3}>)`,
    // 2. Absolute-value physics symbols (with optional sub/sup/arg): |chi|, |chi_10|, |chi_10(0)|, |Delta|, |g_jk|, |L_jk|
    `(?<![A-Za-z0-9_\\\\$\`|])\\|(?<absInner>(?:(?:${BARE_GREEK_HEAD_PATTERN})(?:_${BARE_SUB_PATTERN})?(?:\\^${BARE_SUP_PATTERN})?(?:\\([0-9A-Za-z_.,+-]+\\))?)|(?:[A-Za-z](?:_${BARE_SUB_PATTERN}(?:\\^${BARE_SUP_PATTERN})?|\\^${BARE_SUP_PATTERN})(?:\\([0-9A-Za-z_.,+-]+\\))?))\\|(?![A-Za-z0-9_|])`,
    // 3. Expectation value brackets around a physics math atom: <N_t>, <N_t^(0)>, <n_bar>, <chi>
    `(?<![A-Za-z0-9_\\\\$\`<])<(?<expectInner>(?:(?:${BARE_GREEK_HEAD_PATTERN})(?:_${BARE_SUB_PATTERN})?(?:\\^${BARE_SUP_PATTERN})?)|(?:[A-Za-z](?:_${BARE_SUB_PATTERN}(?:\\^${BARE_SUP_PATTERN})?|\\^${BARE_SUP_PATTERN})))>(?![A-Za-z0-9_>])`,
    // 4. Scientific power of 10: 10^-5, 10^{-5}
    `(?<![A-Za-z0-9_\\\\$\`])(?<tenBase>10)\\^(?<tenExp>\\{[+-]?\\d+\\}|[+-]?\\d+)(?![A-Za-z0-9_])`,
    // 5. Bare big math operators with braced subscripts (optional sup): sum_{k!=j}, sum_{k=1}^N, int_{-inf}^{inf}, lim_{eta->0+}, max_{k!=j}
    `(?<![A-Za-z0-9_\\\\$\`])(?<bracedOp>sum|prod|int|lim|min|max|sup|inf|argmin|argmax)_(?<bracedOpSub>${BARE_BRACED_SUB_PATTERN})(?:\\^(?<bracedOpSup>${BARE_SUP_PATTERN}))?`,
    // 6. Bare sum/prod with short unbraced index or digit+sup: sum_k, sum_jk, sum_k^N, sum_0^N, prod_j
    `(?<![A-Za-z0-9_\\\\$\`])(?<simpleOp>sum|prod)_(?:(?<simpleOpSub>(?:${BARE_GREEK_HEAD_PATTERN})|[A-Za-z]{1,2})(?:\\^(?<simpleOpSup>${BARE_SUP_PATTERN}))?|(?<simpleOpNumSub>\\d{1,2})\\^(?<simpleOpNumSup>${BARE_SUP_PATTERN}))(?![A-Za-z0-9_]|\\.[A-Za-z])`,
    // 7. Bare integral with unbraced limits (both sub and sup required): int_0^inf, int_a^b, int_-inf^inf
    `(?<![A-Za-z0-9_\\\\$\`])(?<intOp>int)_(?<intSub>[+-]?(?:\\d{1,2}|inf(?:ty)?)|(?:${BARE_GREEK_HEAD_PATTERN})|[A-Za-z])\\^(?<intSup>${BARE_SUP_PATTERN})(?![A-Za-z0-9_]|\\.[A-Za-z])`,
    // 8. Subscripted and/or superscripted physics atom: n_ion^(0), n_ion_worst, P_>=3, N_t^(0), E_k^Kerr, E_k^cos, Delta^2, g^2
    `(?<![A-Za-z0-9_\\\\$\`])(?<head>(?:${BARE_GREEK_HEAD_PATTERN})|[A-Za-z])(?:_(?<sub>${BARE_SUB_PATTERN})(?:\\^(?<subSup>${BARE_SUP_PATTERN}))?|\\^(?<directSup>${BARE_SUP_PATTERN}))(?![A-Za-z0-9_]|\\.[A-Za-z])`,
    // 9. Bare Greek or single-letter symbol divided by 2pi: chi/2pi, omega/2pi, g/2pi
    `(?<![A-Za-z0-9_\\\\$\`/])(?<div2piHead>(?:${BARE_GREEK_HEAD_PATTERN})|[A-Za-z])\\s*\\/\\s*2pi(?![A-Za-z0-9_])`,
    // 10. Big-O of bare Greek symbol: O(rho), O(eta), O(epsilon)
    `(?<![A-Za-z0-9_\\\\$\`/.])O\\((?<bigOGreek>${BARE_GREEK_HEAD_PATTERN})\\)`,
    // 11. Hyphenated modifier + bare Greek physics token: Large-chi, zero-phi, high-kappa, half-Phi
    `(?<![A-Za-z0-9_\\\\$\`/-])(?<hyphenPrefix>[A-Za-z]{2,})-(?<hyphenGreek>${HYPHEN_GREEK_PATTERN})(?![A-Za-z0-9_])`,
    // 12. Hyphenated bare Greek + physics adjective/noun: chi-matched, phi-biased, kappa-limited
    `(?<![A-Za-z0-9_\\\\$\`/-])(?<leadingHyphenGreek>${HYPHEN_GREEK_PATTERN})-(?=(?:${HYPHEN_GREEK_SUFFIX_WORDS})(?![A-Za-z0-9_]))`,
    // 13. Standalone Delta symbol in physics prose
    `(?<![A-Za-z0-9_\\\\$\`/.-])(?<standaloneDelta>Delta)(?![A-Za-z0-9_\\^/.-])`,
  ].join('|'),
  'g',
);

const MATH_SENTINEL_OPEN = '\uE000';
const MATH_SENTINEL_CLOSE = '\uE001';

const BRACED_LATEX_PROTECT_RE = /\\[A-Za-z]+(?:\{[^{}]*\})?/g;
const BRACED_GREEK_RE = new RegExp(`(?<![A-Za-z\\\\])(${BARE_GREEK_HEAD_PATTERN})(?![A-Za-z])`, 'g');

function normalizeBareBracedChunk(chunk: string): string {
  return chunk
    .replace(/<->|->|<=|>=|!=|<<|>>|\+\/-/g, (op) => ` ${toTexOp(op)} `)
    .replace(/(?<=[A-Za-z0-9])\s+in\s+(?=[A-Za-z0-9])/g, ' \\in ')
    .replace(/(?<![A-Za-z\\])(?:infty|inf)(?![A-Za-z])/g, '\\infty')
    .replace(/(?<![A-Za-z\\])(\d+)?pi(?![A-Za-z])/g, (_m, n: string | undefined) => `${n ?? ''}\\pi`)
    .replace(BRACED_GREEK_RE, (_m, greek: string) => BARE_GREEK_LATEX[greek] ?? greek)
    .replace(/(\\to\s+-?\d+(?:\.\d+)?)([+-])(?![A-Za-z0-9])/g, '$1^{$2}');
}

function normalizeBareBracedTex(rawBraced: string): string {
  const inner = rawBraced.slice(1, -1);
  let out = '';
  let last = 0;
  BRACED_LATEX_PROTECT_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = BRACED_LATEX_PROTECT_RE.exec(inner)) !== null) {
    if (m.index > last) {
      out += normalizeBareBracedChunk(inner.slice(last, m.index));
    }
    out += m[0];
    last = m.index + m[0].length;
  }
  if (last < inner.length) {
    out += normalizeBareBracedChunk(inner.slice(last));
  }
  return `{${out.replace(/\s+/g, ' ').trim()}}`;
}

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
    return `^${normalizeBareBracedTex(rawSup)}`;
  }
  if (rawSup.startsWith('(') && rawSup.endsWith(')')) {
    return `^{${rawSup}}`;
  }
  if (rawSup === '*') {
    return '^{*}';
  }
  if (rawSup === 'inf' || rawSup === 'infty') {
    return '^{\\infty}';
  }
  if (rawSup === '-inf' || rawSup === '-infty') {
    return '^{-\\infty}';
  }
  if (rawSup === '+inf' || rawSup === '+infty') {
    return '^{+\\infty}';
  }
  if (/^[A-Za-z]{2,8}$/.test(rawSup)) {
    return `^{\\text{${rawSup}}}`;
  }
  return rawSup.length === 1 ? `^${rawSup}` : `^{${rawSup}}`;
}

function formatBareOperator(op: string, rawSub: string, rawSup?: string): string {
  const opMacro = BARE_OP_LATEX[op] ?? `\\${op}`;
  const supTex = rawSup ? formatBareSuperscript(rawSup) : '';
  let subTex: string;
  if (rawSub.startsWith('{') && rawSub.endsWith('}')) {
    subTex = normalizeBareBracedTex(rawSub);
  } else if (rawSub === 'inf' || rawSub === 'infty') {
    subTex = '{\\infty}';
  } else if (rawSub === '-inf' || rawSub === '-infty') {
    subTex = '{-\\infty}';
  } else if (rawSub === '+inf' || rawSub === '+infty') {
    subTex = '{+\\infty}';
  } else if (BARE_GREEK_LATEX[rawSub]) {
    subTex = `{${BARE_GREEK_LATEX[rawSub]}}`;
  } else if (rawSub.length === 1) {
    subTex = rawSub;
  } else {
    subTex = `{${rawSub}}`;
  }
  return `${opMacro}_${subTex}${supTex}`;
}

function formatBareAtom(head: string, rawSub?: string, rawSup?: string): string {
  const supTex = rawSup ? formatBareSuperscript(rawSup) : '';
  const macro = BARE_GREEK_LATEX[head] ?? head;

  if (!rawSub) {
    return `${macro}${supTex}`;
  }

  if (rawSub.startsWith('{') && rawSub.endsWith('}')) {
    return `${macro}_${normalizeBareBracedTex(rawSub)}${supTex}`;
  }

  if (rawSub.includes(',')) {
    const commaParts = rawSub
      .split(',')
      .filter(Boolean)
      .map((seg) =>
        seg
          .split('_')
          .filter(Boolean)
          .map(formatBareSubPart)
          .join(',\\,'),
      );
    return `${macro}_{${commaParts.join(',')}}${supTex}`;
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

const BARE_ABS_INNER_RE = new RegExp(
  `^((?:${BARE_GREEK_HEAD_PATTERN})|[A-Za-z])(?:_(${BARE_SUB_PATTERN})(?:\\^(${BARE_SUP_PATTERN}))?|\\^(${BARE_SUP_PATTERN}))?(\\([0-9A-Za-z_.,+-]+\\))?$`,
);

function formatBareAbsAtom(inner: string): string {
  const m = BARE_ABS_INNER_RE.exec(inner);
  if (!m) {
    return `|${BARE_GREEK_LATEX[inner] ?? inner}|`;
  }
  const core = formatBareAtom(m[1], m[2], m[3] ?? m[4]);
  const arg = m[5] ? m[5] : '';
  return `|${core}${arg}|`;
}

const BARE_EXPECT_INNER_RE = new RegExp(
  `^((?:${BARE_GREEK_HEAD_PATTERN})|[A-Za-z])(?:_(${BARE_SUB_PATTERN})(?:\\^(${BARE_SUP_PATTERN}))?|\\^(${BARE_SUP_PATTERN}))?$`,
);

function formatBareExpectAtom(inner: string): string {
  const m = BARE_EXPECT_INNER_RE.exec(inner);
  if (!m) {
    return `\\langle ${BARE_GREEK_LATEX[inner] ?? inner} \\rangle`;
  }
  const core = formatBareAtom(m[1], m[2], m[3] ?? m[4]);
  return `\\langle ${core} \\rangle`;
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
    case '<<':
      return '\\ll';
    case '>>':
      return '\\gg';
    case '+/-':
      return '\\pm';
    default:
      return op;
  }
}

const BARE_GREEK_REL_NUM_RE = new RegExp(
  `(?<![A-Za-z0-9_\\\\$\`])(${BARE_GREEK_HEAD_PATTERN})\\s*(<->|->|<=|>=|!=|<<|>>|=|<|>)\\s*(-?\\d+(?:\\.\\d+)?)([+-])?(?!\\.\\.|[A-Za-z0-9_])`,
  'g',
);

const BARE_SINGLE_INEQ_RE =
  /(?<![A-Za-z0-9_\\$`/-])([A-Za-z])\s*(<=|>=|!=|<<|>>)\s*(-?\d+(?:\.\d+)?)(?!\.\.|[A-Za-z_])/g;

const BARE_GREEK_MUL_SENTINEL_RE = new RegExp(
  `(?<=(?:<->|->|<=|>=|!=|<<|>>|[=+\\-*/(<\\[,]|^)\\s*)(${BARE_GREEK_HEAD_PATTERN})\\s+\\uE000([^\\uE001]+)\\uE001`,
  'g',
);

const RELATION_TEX_RE = /\\(?:leq|geq|neq|ll|gg|to|leftrightarrow)(?![A-Za-z])|[=<>]/;
const BIG_OP_PREFIX_RE =
  /^\\(?:sum|prod|int|lim|min|max|sup|inf|operatorname\*\{arg\\,(?:min|max)\})(?![A-Za-z])/;
const NAMED_MATH_FN_RE =
  /(?<![A-Za-z0-9_\\$`/.-])(sin|cos|tan|cot|sec|csc|sinh|cosh|tanh|arcsin|arccos|arctan|exp|log|ln|det|arg|diag|dim|ker|rank|Re|Im|Tr|sqrt)\(\uE000([^\uE001]+)\uE001\)/g;
const OPERATORNAME_FNS = new Set(['Re', 'Im', 'Tr', 'diag', 'rank']);

function stripBracedGroups(tex: string): string {
  let depth = 0;
  let out = '';
  for (let i = 0; i < tex.length; i++) {
    const ch = tex[i];
    if (ch === '\\' && i + 1 < tex.length) {
      if (depth === 0) out += ch + tex[i + 1];
      i += 1;
      continue;
    }
    if (ch === '{') {
      depth += 1;
      continue;
    }
    if (ch === '}') {
      depth = Math.max(0, depth - 1);
      continue;
    }
    if (depth === 0) out += ch;
  }
  return out;
}

function hasTopLevelRelation(tex: string): boolean {
  return RELATION_TEX_RE.test(stripBracedGroups(tex));
}

function promoteBareMathChunk(chunk: string): string {
  if (!BARE_MATH_FAST_RE.test(chunk)) return chunk;
  let promoted = false;
  let out = chunk.replace(BARE_ATOM_RE, (match, ...args) => {
    const g = args[args.length - 1] as Record<string, string | undefined>;
    if (g.hyphenPrefix && g.hyphenGreek) {
      // Avoid software release terms like pre-alpha / pre-beta
      if (
        g.hyphenPrefix.toLowerCase() === 'pre' &&
        (g.hyphenGreek === 'alpha' || g.hyphenGreek === 'beta')
      ) {
        return match;
      }
      const macro = BARE_GREEK_LATEX[g.hyphenGreek];
      if (!macro) return match;
      promoted = true;
      return `${g.hyphenPrefix}-${MATH_SENTINEL_OPEN}${macro}${MATH_SENTINEL_CLOSE}`;
    }
    if (g.leadingHyphenGreek) {
      const macro = BARE_GREEK_LATEX[g.leadingHyphenGreek];
      if (!macro) return match;
      promoted = true;
      return `${MATH_SENTINEL_OPEN}${macro}${MATH_SENTINEL_CLOSE}-`;
    }
    if (g.simpleOp) {
      const rawSub = g.simpleOpSub ?? g.simpleOpNumSub;
      if (!rawSub) return match;
      if (g.simpleOpSub && UNBRACED_OP_SUB_STOPWORDS.has(g.simpleOpSub.toLowerCase())) {
        return match;
      }
      promoted = true;
      return `${MATH_SENTINEL_OPEN}${formatBareOperator(g.simpleOp, rawSub, g.simpleOpSup ?? g.simpleOpNumSup)}${MATH_SENTINEL_CLOSE}`;
    }
    promoted = true;
    if (g.ket) {
      return `${MATH_SENTINEL_OPEN}|${g.ket.slice(1, -1)}\\rangle${MATH_SENTINEL_CLOSE}`;
    }
    if (g.absInner) {
      return `${MATH_SENTINEL_OPEN}${formatBareAbsAtom(g.absInner)}${MATH_SENTINEL_CLOSE}`;
    }
    if (g.expectInner) {
      return `${MATH_SENTINEL_OPEN}${formatBareExpectAtom(g.expectInner)}${MATH_SENTINEL_CLOSE}`;
    }
    if (g.tenBase && g.tenExp) {
      return `${MATH_SENTINEL_OPEN}10${formatBareSuperscript(g.tenExp)}${MATH_SENTINEL_CLOSE}`;
    }
    if (g.bracedOp && g.bracedOpSub) {
      return `${MATH_SENTINEL_OPEN}${formatBareOperator(g.bracedOp, g.bracedOpSub, g.bracedOpSup)}${MATH_SENTINEL_CLOSE}`;
    }
    if (g.intOp && g.intSub && g.intSup) {
      return `${MATH_SENTINEL_OPEN}${formatBareOperator(g.intOp, g.intSub, g.intSup)}${MATH_SENTINEL_CLOSE}`;
    }
    if (g.div2piHead) {
      const macro = BARE_GREEK_LATEX[g.div2piHead] ?? g.div2piHead;
      return `${MATH_SENTINEL_OPEN}${macro} / 2\\pi${MATH_SENTINEL_CLOSE}`;
    }
    if (g.bigOGreek) {
      const macro = BARE_GREEK_LATEX[g.bigOGreek] ?? g.bigOGreek;
      return `${MATH_SENTINEL_OPEN}O(${macro})${MATH_SENTINEL_CLOSE}`;
    }
    if (g.standaloneDelta) {
      return `${MATH_SENTINEL_OPEN}\\Delta${MATH_SENTINEL_CLOSE}`;
    }
    return `${MATH_SENTINEL_OPEN}${formatBareAtom(g.head ?? '', g.sub, g.subSup ?? g.directSup)}${MATH_SENTINEL_CLOSE}`;
  });

  // Promote bare Greek numeric relations like `eta -> 0+`, `phi = 0`, `rho << 1`
  out = out.replace(
    BARE_GREEK_REL_NUM_RE,
    (_m, greek: string, op: string, num: string, side: string | undefined) => {
      promoted = true;
      const rhs = side ? `${num}^{${side}}` : num;
      return `${MATH_SENTINEL_OPEN}${BARE_GREEK_LATEX[greek] ?? greek} ${toTexOp(op)} ${rhs}${MATH_SENTINEL_CLOSE}`;
    },
  );

  // Promote unambiguous single-letter numeric inequalities like `j <= 0.063`, `k >= 2`
  out = out.replace(
    BARE_SINGLE_INEQ_RE,
    (_m, sym: string, op: string, num: string) => {
      promoted = true;
      return `${MATH_SENTINEL_OPEN}${sym} ${toTexOp(op)} ${num}${MATH_SENTINEL_CLOSE}`;
    },
  );

  // Fold trailing `/2pi` onto any promoted math sentinel (e.g. `omega_r/2pi`, `E_k^Kerr/2pi`, `|chi|/2pi`)
  if (promoted) {
    out = out.replace(
      /\uE000([^\uE001]+)\uE001\s*\/\s*2pi(?![A-Za-z0-9_])/g,
      `${MATH_SENTINEL_OPEN}$1 / 2\\pi${MATH_SENTINEL_CLOSE}`,
    );
  }
  // Convert any remaining standalone `/2pi` (e.g. after `$...$` or closing paren)
  out = out.replace(
    /(?<![A-Za-z0-9_\uE001])\/\s*2pi(?![A-Za-z0-9_])/g,
    () => {
      promoted = true;
      return `${MATH_SENTINEL_OPEN}/ 2\\pi${MATH_SENTINEL_CLOSE}`;
    },
  );

  if (!promoted) return chunk;

  // Fold log10(max P_>=3) / log10(X) into clean LaTeX
  out = out.replace(
    /\blog10\(\s*(?:(max|min)\s+)?\uE000([^\uE001]+)\uE001\s*\)/g,
    (_m, agg: string | undefined, inner: string) =>
      `${MATH_SENTINEL_OPEN}\\log_{10}(${agg ? `\\${agg} ` : ''}${inner})${MATH_SENTINEL_CLOSE}`,
  );

  // Phase 1 (tight binding): unary signs, numeric/Greek prefactors, function application,
  // big-operator summands, juxtaposition products, fractions, and arithmetic (+/-).
  for (let pass = 0; pass < 8; pass++) {
    const next = out
      .replace(
        /(?<![A-Za-z0-9_\uE001+\-])(\+\/-)\s*\uE000([^\uE001]+)\uE001/g,
        `${MATH_SENTINEL_OPEN}\\pm $2${MATH_SENTINEL_CLOSE}`,
      )
      .replace(
        /(?<=(?:^|[\s(\[{,;:=<>*/~]))([+-])\uE000([^\uE001]+)\uE001/g,
        `${MATH_SENTINEL_OPEN}$1$2${MATH_SENTINEL_CLOSE}`,
      )
      .replace(
        /(?<=(?:<->|->|<=|>=|!=|<<|>>|[=<>]))([ \t]*)([+-])[ \t]*\uE000([^\uE001]+)\uE001/g,
        `$1${MATH_SENTINEL_OPEN}$2$3${MATH_SENTINEL_CLOSE}`,
      )
      .replace(
        /\((-?\d+(?:\.\d+)?)\s+\uE000([^\uE001]+)\uE001\)/g,
        `(${MATH_SENTINEL_OPEN}$1 $2${MATH_SENTINEL_CLOSE})`,
      )
      .replace(
        /(?<=(?:<->|->|<=|>=|!=|<<|>>|[=<>+*/])[ \t]*)(-?\d+(?:\.\d+)?(?:\/\d+)?)[ \t]+\uE000([^\uE001]+)\uE001/g,
        `${MATH_SENTINEL_OPEN}$1 $2${MATH_SENTINEL_CLOSE}`,
      )
      .replace(
        BARE_GREEK_MUL_SENTINEL_RE,
        (_m, greek: string, rhs: string) =>
          `${MATH_SENTINEL_OPEN}${BARE_GREEK_LATEX[greek] ?? greek} ${rhs}${MATH_SENTINEL_CLOSE}`,
      )
      .replace(NAMED_MATH_FN_RE, (_m, fn: string, inner: string) => {
        if (fn === 'sqrt') {
          return `${MATH_SENTINEL_OPEN}\\sqrt{${inner}}${MATH_SENTINEL_CLOSE}`;
        }
        const fnTex = OPERATORNAME_FNS.has(fn) ? `\\operatorname{${fn}}` : `\\${fn}`;
        return `${MATH_SENTINEL_OPEN}${fnTex}(${inner})${MATH_SENTINEL_CLOSE}`;
      })
      .replace(
        /(?<![A-Za-z0-9_\\$`/.])([A-Za-z])\(\uE000([^\uE001]+)\uE001\)/g,
        `${MATH_SENTINEL_OPEN}$1($2)${MATH_SENTINEL_CLOSE}`,
      )
      .replace(
        /\uE000([^\uE001]+)\uE001\(\uE000([^\uE001]+)\uE001\)/g,
        `${MATH_SENTINEL_OPEN}$1($2)${MATH_SENTINEL_CLOSE}`,
      )
      .replace(
        /\uE000([^\uE001]+)\uE001[ \t]*\uE000([^\uE001]+)\uE001/g,
        (match, lhs: string, rhs: string) => {
          if (BIG_OP_PREFIX_RE.test(lhs) && !hasTopLevelRelation(lhs)) {
            return `${MATH_SENTINEL_OPEN}${lhs} ${rhs}${MATH_SENTINEL_CLOSE}`;
          }
          return match;
        },
      )
      .replace(
        /\uE000([^\uE001]+)\uE001\uE000([^\uE001]+)\uE001/g,
        (match, lhs: string, rhs: string) => {
          if (hasTopLevelRelation(lhs) || hasTopLevelRelation(rhs)) {
            return match;
          }
          const needsSpace = /[A-Za-z\\]$/.test(lhs) && /^[A-Za-z]/.test(rhs);
          return `${MATH_SENTINEL_OPEN}${lhs}${needsSpace ? ' ' : ''}${rhs}${MATH_SENTINEL_CLOSE}`;
        },
      )
      .replace(
        /(?<!-)\uE000([^\uE001]+)\uE001[ \t]+\uE000([^\uE001]+)\uE001(?!-)/g,
        (match, lhs: string, rhs: string) => {
          if (hasTopLevelRelation(lhs) || hasTopLevelRelation(rhs)) {
            return match;
          }
          return `${MATH_SENTINEL_OPEN}${lhs} ${rhs}${MATH_SENTINEL_CLOSE}`;
        },
      )
      .replace(
        /\(\uE000([^\uE001]+)\uE001\)\s*\/\s*\(\uE000([^\uE001]+)\uE001\)/g,
        (match, lhs: string, rhs: string) => {
          if (hasTopLevelRelation(lhs) || hasTopLevelRelation(rhs)) return match;
          return `${MATH_SENTINEL_OPEN}(${lhs})/(${rhs})${MATH_SENTINEL_CLOSE}`;
        },
      )
      .replace(
        /\uE000([^\uE001]+)\uE001\s*\/\s*\(\uE000([^\uE001]+)\uE001\)/g,
        (match, lhs: string, rhs: string) => {
          if (hasTopLevelRelation(lhs) || hasTopLevelRelation(rhs)) return match;
          return `${MATH_SENTINEL_OPEN}${lhs}/(${rhs})${MATH_SENTINEL_CLOSE}`;
        },
      )
      .replace(
        /\(\uE000([^\uE001]+)\uE001\)\s*\/\s*\uE000([^\uE001]+)\uE001/g,
        (match, lhs: string, rhs: string) => {
          if (hasTopLevelRelation(lhs) || hasTopLevelRelation(rhs)) return match;
          return `${MATH_SENTINEL_OPEN}(${lhs})/${rhs}${MATH_SENTINEL_CLOSE}`;
        },
      )
      .replace(
        /(?<=(?:<->|->|<=|>=|!=|<<|>>|[=<>(\[,+\-\s]|^))(-?\d+(?:\.\d+)?)\s*\/\s*\(\uE000([^\uE001]+)\uE001\)/g,
        (match, num: string, rhs: string) => {
          if (hasTopLevelRelation(rhs)) return match;
          return `${MATH_SENTINEL_OPEN}${num}/(${rhs})${MATH_SENTINEL_CLOSE}`;
        },
      )
      .replace(
        /(?<=(?:<->|->|<=|>=|!=|<<|>>|[=<>(\[,+\-\s]|^))(-?\d+(?:\.\d+)?)\s*\/\s*\uE000([^\uE001]+)\uE001/g,
        (match, num: string, rhs: string) => {
          if (hasTopLevelRelation(rhs)) return match;
          return `${MATH_SENTINEL_OPEN}${num}/${rhs}${MATH_SENTINEL_CLOSE}`;
        },
      )
      .replace(
        /(?<=(?:<->|->|<=|>=|!=|<<|>>|[=<>(\[,]|^)\s*)(-?\d+(?:\.\d+)?)\s*([+-])\s*\uE000([^\uE001]+)\uE001/g,
        (match, num: string, op: string, rhs: string) => {
          if (hasTopLevelRelation(rhs)) return match;
          return `${MATH_SENTINEL_OPEN}${num} ${op} ${rhs}${MATH_SENTINEL_CLOSE}`;
        },
      )
      .replace(
        /\uE000([^\uE001]+)\uE001(\s*)(\/|\+|-)(\s*)\uE000([^\uE001]+)\uE001/g,
        (match, lhs: string, s1: string, op: string, s2: string, rhs: string) => {
          if (op === '-' && (!s1 || !s2)) return match;
          if (hasTopLevelRelation(lhs) || hasTopLevelRelation(rhs)) return match;
          const sep = op === '/' ? '/' : ` ${op} `;
          return `${MATH_SENTINEL_OPEN}${lhs}${sep}${rhs}${MATH_SENTINEL_CLOSE}`;
        },
      );
    if (next === out) break;
    out = next;
  }

  // Phase 2 (relations): merge binary relations between sentinels (`=`, `<=`, `>=`, `!=`, `<<`, `>>`, `->`, `<->`, `<`, `>`)
  for (let pass = 0; pass < 4; pass++) {
    const next = out.replace(
      /\uE000([^\uE001]+)\uE001\s*(<->|->|<=|>=|!=|<<|>>|=|<|>)\s*\uE000([^\uE001]+)\uE001/g,
      (_m, lhs: string, op: string, rhs: string) =>
        `${MATH_SENTINEL_OPEN}${lhs} ${toTexOp(op)} ${rhs}${MATH_SENTINEL_CLOSE}`,
    );
    if (next === out) break;
    out = next;
  }

  // Fold trailing numeric comparison/value like N_t >= 16, n_g = 0, N_t^(0)=0.15, n_bar <= 20-32
  out = out.replace(
    /\uE000([^\uE001]+)\uE001\s*(<=|>=|!=|<<|>>|->|=|<|>)\s*(-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?)(?!\.\.|[A-Za-z_])/g,
    (_m, lhs: string, op: string, rhs: string) => {
      const formattedRhs = rhs.includes('-') && !rhs.startsWith('-')
        ? rhs.replace('-', '\\text{--}')
        : rhs;
      return `${MATH_SENTINEL_OPEN}${lhs} ${toTexOp(op)} ${formattedRhs}${MATH_SENTINEL_CLOSE}`;
    },
  );

  // Wrap single-letter function calls around relation expressions like `P(N_t >= 16)`
  out = out.replace(
    /(?<![A-Za-z0-9_\\$`/.])([A-Za-z])\(\uE000([^\uE001]+)\uE001\)/g,
    `${MATH_SENTINEL_OPEN}$1($2)${MATH_SENTINEL_CLOSE}`,
  );

  // Merge shared-LHS comma lists into one math expression: `C_gt,j, C_gb,j >= c_min > 0`
  for (let pass = 0; pass < 3; pass++) {
    const next = out.replace(
      /\uE000([^\uE001]+)\uE001,\s+\uE000([^\uE001]+)\uE001/g,
      (match, lhs: string, rhs: string) => {
        if (hasTopLevelRelation(lhs) || !hasTopLevelRelation(rhs)) {
          return match;
        }
        return `${MATH_SENTINEL_OPEN}${lhs},\\; ${rhs}${MATH_SENTINEL_CLOSE}`;
      },
    );
    if (next === out) break;
    out = next;
  }

  // Never emit adjacent `$` pairs (`$$`) from back-to-back inline math sentinels
  out = out.replace(/\uE001\uE000/g, `${MATH_SENTINEL_CLOSE} ${MATH_SENTINEL_OPEN}`);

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
  const appendSafe = (piece: string) => {
    if (!piece) return;
    const outEndsSingleDollar =
      out.endsWith('$') && !out.endsWith('$$') && !out.endsWith('\\$');
    const pieceStartsSingleDollar = piece.startsWith('$') && !piece.startsWith('$$');
    out += outEndsSingleDollar && pieceStartsSingleDollar ? ` ${piece}` : piece;
  };
  BARE_MATH_PROTECTED_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = BARE_MATH_PROTECTED_RE.exec(input)) !== null) {
    if (m.index > last) {
      appendSafe(promoteBareMathChunk(input.slice(last, m.index)));
    }
    appendSafe(m[0]);
    last = m.index + m[0].length;
  }
  if (last < input.length) {
    appendSafe(promoteBareMathChunk(input.slice(last)));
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
export function parseMathSegments(input: string): readonly MathSegment[] {
  const cacheKey = input ?? '';
  const cached = PARSE_SEGMENTS_CACHE.get(cacheKey);
  if (cached !== undefined) return cached;

  const segments: MathSegment[] = [];
  const text = promoteBarePhysicsMath(normalizeProseEscapes(cacheKey));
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
  return cacheSetBounded(PARSE_SEGMENTS_CACHE, cacheKey, segments);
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
  const cached = ACCESSIBLE_TEXT_CACHE.get(input);
  if (cached !== undefined) return cached;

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
  const result = out
    .replace(/\s+/g, ' ')
    .replace(/\s+([,.;:?!)\]])/g, '$1')
    .replace(/([(\[])\s+/g, '$1')
    .trim();
  return cacheSetBounded(ACCESSIBLE_TEXT_CACHE, input, result);
}

export interface MathTextProps {
  text: string;
  className?: string;
  inlineOnly?: boolean;
  htmlOnly?: boolean;
}

const TRAILING_PUNCT_RE = /^([),.;:!?\]}\u201d\u2019]+)/;
const LEADING_OPEN_RE = /([(\[{\u201c\u2018]+)$/;

const INLINE_TOKEN_OPEN = '\uE100';
const INLINE_TOKEN_CLOSE = '\uE101';
const INLINE_TOKEN_RE = /\uE100(\d+)\uE101/g;

const INLINE_BOLD_ITALIC_RE =
  /(^|[^\w*])(\*\*\*(?!\s|\*)([^\n*]+?)(?<!\s)\*\*\*)(?!\*)(?=[^\w]|$)/g;
const INLINE_BOLD_RE =
  /(^|[^\w*])(\*\*(?!\s)([^\n]+?)(?<!\s)\*\*)(?!\*)(?=[^\w]|$)/g;
const INLINE_ITALIC_RE =
  /(^|[^\w*])(\*(?!\s|\*)([^\n*]+?)(?<!\s)\*)(?!\*)(?=[^\w]|$)/g;

type InlineLeafItem =
  | { kind: 'text'; content: string }
  | { kind: 'code'; content: string }
  | { kind: 'inline'; html: string; lead: string; trail: string };

type RenderNode =
  | InlineLeafItem
  | { kind: 'display'; html: string }
  | { kind: 'strong'; children: RenderNode[] }
  | { kind: 'em'; children: RenderNode[] };

type InlineTokenEntry =
  | { kind: 'code'; content: string }
  | { kind: 'inline'; html: string };

function expandTokenStringToLeaves(
  raw: string,
  tokens: ReadonlyArray<InlineTokenEntry>,
): InlineLeafItem[] {
  const rawLeaves: Array<
    | { kind: 'text'; content: string }
    | { kind: 'code'; content: string }
    | { kind: 'inline'; html: string }
  > = [];
  let last = 0;
  INLINE_TOKEN_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = INLINE_TOKEN_RE.exec(raw)) !== null) {
    if (m.index > last) {
      rawLeaves.push({ kind: 'text', content: raw.slice(last, m.index) });
    }
    const tok = tokens[Number(m[1])];
    if (tok) {
      rawLeaves.push(tok);
    }
    last = m.index + m[0].length;
  }
  if (last < raw.length) {
    rawLeaves.push({ kind: 'text', content: raw.slice(last) });
  }

  // Bind immediate leading openers `(` / `[` and trailing punctuation `)`, `,`, `.`, `;`, `:`
  // onto adjacent inline KaTeX spans so punctuation never orphans onto its own line.
  const leads = new Array<string>(rawLeaves.length).fill('');
  const trails = new Array<string>(rawLeaves.length).fill('');
  for (let idx = 0; idx < rawLeaves.length; idx++) {
    if (rawLeaves[idx].kind !== 'inline') continue;
    const next = rawLeaves[idx + 1];
    if (next && next.kind === 'text') {
      const mTrail = TRAILING_PUNCT_RE.exec(next.content);
      if (mTrail) {
        trails[idx] = mTrail[1];
        next.content = next.content.slice(mTrail[1].length);
      }
    }
    const prev = rawLeaves[idx - 1];
    if (prev && prev.kind === 'text') {
      const mLead = LEADING_OPEN_RE.exec(prev.content);
      if (mLead) {
        leads[idx] = mLead[1];
        prev.content = prev.content.slice(0, prev.content.length - mLead[1].length);
      }
    }
  }

  const out: InlineLeafItem[] = [];
  for (let idx = 0; idx < rawLeaves.length; idx++) {
    const leaf = rawLeaves[idx];
    if (leaf.kind === 'text') {
      if (leaf.content) out.push(leaf);
    } else if (leaf.kind === 'code') {
      out.push(leaf);
    } else {
      out.push({ kind: 'inline', html: leaf.html, lead: leads[idx], trail: trails[idx] });
    }
  }
  return out;
}

function parseItalicNodes(
  raw: string,
  tokens: ReadonlyArray<InlineTokenEntry>,
): RenderNode[] {
  if (!raw.includes('*')) {
    return expandTokenStringToLeaves(raw, tokens);
  }
  const out: RenderNode[] = [];
  let last = 0;
  INLINE_ITALIC_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = INLINE_ITALIC_RE.exec(raw)) !== null) {
    const lead = m[1] ?? '';
    const start = m.index + lead.length;
    if (start > last) {
      out.push(...expandTokenStringToLeaves(raw.slice(last, start), tokens));
    }
    out.push({
      kind: 'em',
      children: expandTokenStringToLeaves(m[3], tokens),
    });
    last = start + m[2].length;
  }
  if (last === 0) {
    return expandTokenStringToLeaves(raw, tokens);
  }
  if (last < raw.length) {
    out.push(...expandTokenStringToLeaves(raw.slice(last), tokens));
  }
  return out;
}

function parseBoldAndItalicNodes(
  raw: string,
  tokens: ReadonlyArray<InlineTokenEntry>,
): RenderNode[] {
  if (!raw.includes('*')) {
    return expandTokenStringToLeaves(raw, tokens);
  }

  // Handle ***bold italic*** spans first, then **bold** (allowing nested *italic*), then *italic*.
  const parseBoldPass = (chunk: string): RenderNode[] => {
    if (!chunk.includes('**')) {
      return parseItalicNodes(chunk, tokens);
    }
    const out: RenderNode[] = [];
    let last = 0;
    INLINE_BOLD_RE.lastIndex = 0;
    let m: RegExpExecArray | null;
    while ((m = INLINE_BOLD_RE.exec(chunk)) !== null) {
      const lead = m[1] ?? '';
      const start = m.index + lead.length;
      if (start > last) {
        out.push(...parseItalicNodes(chunk.slice(last, start), tokens));
      }
      out.push({
        kind: 'strong',
        children: parseItalicNodes(m[3], tokens),
      });
      last = start + m[2].length;
    }
    if (last === 0) {
      return parseItalicNodes(chunk, tokens);
    }
    if (last < chunk.length) {
      out.push(...parseItalicNodes(chunk.slice(last), tokens));
    }
    return out;
  };

  if (!raw.includes('***')) {
    return parseBoldPass(raw);
  }
  const out: RenderNode[] = [];
  let last = 0;
  INLINE_BOLD_ITALIC_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = INLINE_BOLD_ITALIC_RE.exec(raw)) !== null) {
    const lead = m[1] ?? '';
    const start = m.index + lead.length;
    if (start > last) {
      out.push(...parseBoldPass(raw.slice(last, start)));
    }
    out.push({
      kind: 'strong',
      children: [{ kind: 'em', children: expandTokenStringToLeaves(m[3], tokens) }],
    });
    last = start + m[2].length;
  }
  if (last === 0) {
    return parseBoldPass(raw);
  }
  if (last < raw.length) {
    out.push(...parseBoldPass(raw.slice(last)));
  }
  return out;
}

function renderInlineNodes(nodes: ReadonlyArray<RenderNode>, keyPrefix: string) {
  return nodes.map((item, idx) => {
    const k = `${keyPrefix}-${idx}`;
    if (item.kind === 'text') {
      return <span key={k}>{item.content}</span>;
    }
    if (item.kind === 'code') {
      return (
        <code key={k} className="wb-inline-code">
          {item.content}
        </code>
      );
    }
    if (item.kind === 'strong') {
      return <strong key={k}>{renderInlineNodes(item.children, k)}</strong>;
    }
    if (item.kind === 'em') {
      return <em key={k}>{renderInlineNodes(item.children, k)}</em>;
    }
    if (item.kind === 'display') {
      return (
        <span
          key={k}
          className="phys-math-display"
          data-math-rendered="true"
          dangerouslySetInnerHTML={{ __html: item.html }}
        />
      );
    }
    if (item.lead || item.trail) {
      return (
        <span key={k} className="phys-math-nowrap">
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
        key={k}
        className="phys-math-inline"
        data-math-rendered="true"
        dangerouslySetInnerHTML={{ __html: item.html }}
      />
    );
  });
}

export const MathText = memo(function MathText({
  text,
  className,
  inlineOnly = false,
  htmlOnly = false,
}: MathTextProps) {
  const { nodes, hasMath } = useMemo<{ nodes: RenderNode[]; hasMath: boolean }>(() => {
    const rawSegs = parseMathSegments(text ?? '');
    const out: RenderNode[] = [];
    let anyMath = false;

    let runBuf = '';
    let runTokens: InlineTokenEntry[] = [];

    const flushInlineRun = () => {
      if (!runBuf) return;
      out.push(...parseBoldAndItalicNodes(runBuf, runTokens));
      runBuf = '';
      runTokens = [];
    };

    for (const seg of rawSegs) {
      if (seg.kind === 'text') {
        runBuf += seg.content;
        continue;
      }
      if (seg.kind === 'code') {
        const tokIdx = runTokens.length;
        runTokens.push({ kind: 'code', content: seg.content });
        runBuf += `${INLINE_TOKEN_OPEN}${tokIdx}${INLINE_TOKEN_CLOSE}`;
        continue;
      }
      anyMath = true;
      const displayMode = !inlineOnly && seg.kind === 'display';
      const html = renderKatexCached(seg.content, displayMode, htmlOnly);
      if (displayMode) {
        flushInlineRun();
        out.push({ kind: 'display', html });
      } else {
        const tokIdx = runTokens.length;
        runTokens.push({ kind: 'inline', html });
        runBuf += `${INLINE_TOKEN_OPEN}${tokIdx}${INLINE_TOKEN_CLOSE}`;
      }
    }
    flushInlineRun();

    return { nodes: out, hasMath: anyMath };
  }, [text, inlineOnly, htmlOnly]);

  const accessibleLabel = useMemo(
    () => (htmlOnly && hasMath ? stripLatexToAccessibleText(text) : undefined),
    [htmlOnly, hasMath, text],
  );

  return (
    <span
      className={className}
      role={accessibleLabel ? 'math' : undefined}
      aria-label={accessibleLabel}
      data-math-rendered={hasMath ? 'true' : undefined}
    >
      {renderInlineNodes(nodes, 'm')}
    </span>
  );
});
