import type {
  ArtifactChip,
  ClaimCrosscheck,
  ClaimKind,
  ClaimPriority,
  ClaimStatus,
  CrosscheckOutcome,
  DriftCause,
  GraphEdge,
  GraphNode,
  H5FileEntry,
  ProposalChangeRow,
  StudyDetail,
  StudySummary,
  WorkbenchTransport,
} from './types';
import { parseMathSegments, stripLatexToAccessibleText } from './components/MathText';

const UNIT_SUFFIXES: ReadonlyArray<readonly [string, string]> = [
  ['_THz', '(THz)'],
  ['_GHz', '(GHz)'],
  ['_MHz', '(MHz)'],
  ['_kHz', '(kHz)'],
  ['_Hz', '(Hz)'],
  ['_TeV', '(TeV)'],
  ['_GeV', '(GeV)'],
  ['_MeV', '(MeV)'],
  ['_keV', '(keV)'],
  ['_meV', '(meV)'],
  ['_ueV', '($\\mu$eV)'],
  ['_eV', '(eV)'],
  ['_fs', '(fs)'],
  ['_ps', '(ps)'],
  ['_ns', '(ns)'],
  ['_us', '($\\mu$s)'],
  ['_ms', '(ms)'],
  ['_s', '(s)'],
  ['_mK', '(mK)'],
  ['_K', '(K)'],
  ['_mT', '(mT)'],
  ['_T', '(T)'],
  ['_Pa', '(Pa)'],
  ['_J', '(J)'],
  ['_W', '(W)'],
  ['_mV', '(mV)'],
  ['_V', '(V)'],
  ['_mA', '(mA)'],
  ['_A', '(A)'],
  ['_Ohm', '($\\Omega$)'],
  ['_rad', '(rad)'],
  ['_deg', '(deg)'],
  ['_dBm', '(dBm)'],
  ['_dB', '(dB)'],
  ['_pct', '(%)'],
];

const CANONICAL_SI_UNITS: Record<string, string> = {
  thz: 'THz',
  ghz: 'GHz',
  mhz: 'MHz',
  khz: 'kHz',
  hz: 'Hz',
  tev: 'TeV',
  gev: 'GeV',
  kev: 'keV',
  uev: 'µeV',
  ev: 'eV',
  fs: 'fs',
  ps: 'ps',
  ns: 'ns',
  us: 'µs',
  ms: 'ms',
  mk: 'mK',
  mt: 'mT',
  pa: 'Pa',
  mv: 'mV',
  ma: 'mA',
  dbm: 'dBm',
  db: 'dB',
};

const UNAMBIGUOUS_SI_WORD_RE = /\b(thz|ghz|mhz|khz|tev|gev|kev|uev|dbm)\b/gi;
const PAREN_SI_UNIT_RE = /\((thz|ghz|mhz|khz|hz|tev|gev|kev|uev|ev|fs|ps|ns|us|ms|mk|mt|pa|mv|ma|dbm|db)\)/gi;
const TRAILING_SI_UNIT_RE = /(\s+)(hz|db|mk|ns|ms)$/i;

/**
 * Normalize mis-cased SI unit tokens (e.g. `mhz`/`MHZ` -> `MHz`, `ghz`/`GHZ` -> `GHz`,
 * `(us)` -> `(µs)`) outside math spans so backend-supplied or auto-humanized labels
 * always render with canonical SI capitalization.
 */
export function normalizeSiUnitTokens(label: string): string {
  if (!label) return label;
  const rewriteChunk = (chunk: string): string =>
    chunk
      .replace(PAREN_SI_UNIT_RE, (_m, u: string) => `(${CANONICAL_SI_UNITS[u.toLowerCase()] ?? u})`)
      .replace(UNAMBIGUOUS_SI_WORD_RE, (u: string) => CANONICAL_SI_UNITS[u.toLowerCase()] ?? u)
      .replace(
        TRAILING_SI_UNIT_RE,
        (_m, ws: string, u: string) => `${ws}${CANONICAL_SI_UNITS[u.toLowerCase()] ?? u}`,
      );

  if (!label.includes('$')) {
    return rewriteChunk(label);
  }
  const { spans } = scanMathSpans(label);
  if (spans.length === 0) {
    return rewriteChunk(label);
  }
  let out = '';
  let cursor = 0;
  for (const sp of spans) {
    if (sp.start > cursor) {
      out += rewriteChunk(label.slice(cursor, sp.start));
    }
    out += label.slice(sp.start, sp.end);
    cursor = sp.end;
  }
  if (cursor < label.length) {
    out += rewriteChunk(label.slice(cursor));
  }
  return out;
}

const EXACT_PHYSICS_MAP: Record<string, string> = {
  f01: '$f_{01}$',
  f_01: '$f_{01}$',
  f02: '$f_{02}$',
  f_02: '$f_{02}$',
  f12: '$f_{12}$',
  f_12: '$f_{12}$',
  fr: '$f_r$',
  f_r: '$f_r$',
  f_res: '$f_r$',
  f_q: '$f_q$',
  fq: '$f_q$',
  f_d: '$f_d$',
  fd: '$f_d$',
  omega_01: '$\\omega_{01}$',
  w01: '$\\omega_{01}$',
  omega_r: '$\\omega_r$',
  wr: '$\\omega_r$',
  w_r: '$\\omega_r$',
  omega_q: '$\\omega_q$',
  wq: '$\\omega_q$',
  w_q: '$\\omega_q$',
  omega_d: '$\\omega_d$',
  wd: '$\\omega_d$',
  w_d: '$\\omega_d$',
  omega: '$\\omega$',
  nbar: '$\\bar{n}$',
  n_bar: '$\\bar{n}$',
  nphot: '$n_{\\text{phot}}$',
  n_phot: '$n_{\\text{phot}}$',
  chi: '$\\chi$',
  chi_01: '$\\chi_{01}$',
  chi01: '$\\chi_{01}$',
  chi_01_2pi: '$\\chi_{01}/2\\pi$',
  chi_2pi: '$\\chi/2\\pi$',
  e_j: '$E_J$',
  ej: '$E_J$',
  e_c: '$E_C$',
  ec: '$E_C$',
  e_l: '$E_L$',
  el: '$E_L$',
  phi_ext: '$\\Phi_{\\text{ext}}/\\Phi_0$',
  phi_ext_over_phi0: '$\\Phi_{\\text{ext}}/\\Phi_0$',
  varphi_ext: '$\\varphi_{\\text{ext}}$',
  phi_0: '$\\Phi_0$',
  phi0: '$\\Phi_0$',
  n_g: '$n_g$',
  ng: '$n_g$',
  abs_n_01: '$|\\langle 0|\\hat{n}|1\\rangle|$',
  n_01: '$|\\langle 0|\\hat{n}|1\\rangle|$',
  abs_phi_01: '$|\\langle 0|\\hat{\\varphi}|1\\rangle|$',
  phi_01: '$|\\langle 0|\\hat{\\varphi}|1\\rangle|$',
  g_qr: '$g_{\\text{qr}}$',
  g: '$g$',
  t1: '$T_1$',
  t_1: '$T_1$',
  t1_purcell: '$T_1^{\\text{Purcell}}$',
  t2: '$T_2$',
  t_2: '$T_2$',
  t2_echo: '$T_2^{\\text{echo}}$',
  kappa: '$\\kappa$',
  kappa_r: '$\\kappa_r$',
  gamma: '$\\gamma$',
  gamma_1: '$\\gamma_1$',
  gamma_phi: '$\\gamma_\\varphi$',
  n_cut: '$N_{\\text{cut}}$',
  ncut: '$N_{\\text{cut}}$',
  n_cut_ladder: '$N_{\\text{cut}}$ ladder',
  n_cut_prod: '$N_{\\text{cut}}$ (prod)',
  n_levels: '$N_{\\text{levels}}$',
  n_dim: '$N_{\\text{dim}}$',
  hilbert_dim: '$N_{\\text{dim}}$',
  alpha: '$\\alpha$',
  beta: '$\\beta$',
  anharmonicity: '$\\alpha$',
  delta: '$\\Delta$',
  detuning: '$\\Delta$',
  eta: '$\\eta$',
  lambda: '$\\lambda$',
  sigma: '$\\sigma$',
  tau: '$\\tau$',
  theta: '$\\theta$',
  psi: '$\\psi$',
  fidelity: 'Fidelity',
  purcell_rate: '$\\Gamma_{\\text{Purcell}}$',
  max_err: 'Max Error',
  rel_err: 'Relative Error',
  conv_err: 'Convergence Error',
};

const GREEK_LATEX_LOWER: Record<string, string> = {
  psi: '\\psi',
  phi: '\\phi',
  chi: '\\chi',
  omega: '\\omega',
  delta: '\\delta',
  alpha: '\\alpha',
  beta: '\\beta',
  gamma: '\\gamma',
  kappa: '\\kappa',
  lambda: '\\lambda',
  sigma: '\\sigma',
  tau: '\\tau',
  eta: '\\eta',
  theta: '\\theta',
};

const GREEK_LATEX_UPPER: Record<string, string> = {
  psi: '\\Psi',
  phi: '\\Phi',
  omega: '\\Omega',
  delta: '\\Delta',
  gamma: '\\Gamma',
  lambda: '\\Lambda',
  sigma: '\\Sigma',
  theta: '\\Theta',
};

const PROSE_NOUN_SUFFIXES = new Set([
  'parameter', 'parameters', 'param', 'params', 'regime', 'regimes', 'model', 'models',
  'scheme', 'schemes', 'coupling', 'couplings', 'method', 'methods', 'framework', 'frameworks',
  'ratio', 'ratios', 'metric', 'metrics', 'study', 'studies', 'limit', 'limits',
  'application', 'applications', 'hamiltonian', 'hamiltonians', 'architecture', 'circuit',
  'design', 'mode', 'modes', 'phase', 'state', 'states', 'type', 'value', 'values', 'range',
  'sweep', 'scan', 'check', 'test', 'analysis', 'condition', 'criterion', 'approximation',
  'protocol', 'mechanism', 'effect', 'term', 'factor', 'scale', 'shift', 'rate', 'time',
  'frequency', 'energy', 'bandwidth', 'noise', 'loss', 'decay', 'error', 'bound', 'threshold',
  'window', 'zone', 'region', 'class', 'family', 'variant', 'version', 'config', 'setting',
  'option', 'flag', 'index', 'level', 'order', 'basis', 'space', 'matrix', 'operator',
  'element', 'spectrum', 'branch', 'channel', 'path', 'loop', 'gate', 'pulse', 'drive',
  'readout', 'qubit', 'resonator', 'system',
]);

const PHYSICS_SUBSCRIPT_ABBREVS = new Set([
  'ext', 'eff', 'osc', 'res', 'cav', 'phot', 'rot', 'crit', 'tot', 'int',
  'rms', 'avg', 'sat', 'ref', 'lab', 'th', 'phi', 'varphi', 'dc', 'ac', 'rf', 'qr', 'qd', 'qb',
  'min', 'max', 'bar', 'cut', 'ion', 'safe', 'leak', 'worst', 'bare', 'full',
  'lim', 'peak', 'rel', 'abs', 'opt', 'best', 'nom', 'win', 'band',
  'par', 'gnd', 'arm', 'bot', 'top', 'rail', 'bulk', 'sys', 'env', 'ind',
  'cap', 'odd', 'even', 'sym', 'asym', 'kin', 'pot', 'shunt', 'sub', 'loc',
  'net', 'mid', 'diag', 'lin', 'iso', 'vac', 'cpl', 'drv',
]);

const SUBSCRIPT_ENGLISH_STOPWORDS = new Set([
  'in', 'at', 'of', 'to', 'by', 'on', 'or', 'is', 'as', 'no', 'vs', 'up', 'id',
]);

const FILE_EXT_RE = /\.[A-Za-z][A-Za-z0-9]{0,5}$/;
const SNAKE_VALUE_TOKEN_RE = /\b[A-Za-z0-9]{2,}(?:_[A-Za-z0-9]+)+\b/g;
const PI_WORD_RE = /^(\d*)pi$/;

function isAllCapsGreek(token: string): boolean {
  return (
    token.length >= 2 &&
    token === token.toUpperCase() &&
    /^[A-Z]+$/.test(token) &&
    Object.prototype.hasOwnProperty.call(GREEK_LATEX_LOWER, token.toLowerCase())
  );
}

function isAllCapsAcronym(token: string): boolean {
  return token.length >= 2 && token.length <= 5 && /^[A-Z0-9]+$/.test(token) && /[A-Z]/.test(token);
}

function formatGreekSubscript(head: string, sub: string): string | null {
  const lowHead = head.toLowerCase();
  if (!Object.prototype.hasOwnProperty.call(GREEK_LATEX_LOWER, lowHead) || isAllCapsGreek(head)) {
    return null;
  }
  const lowSub = sub.toLowerCase();
  if (!lowSub || PROSE_NOUN_SUFFIXES.has(lowSub) || SUBSCRIPT_ENGLISH_STOPWORDS.has(lowSub)) {
    return null;
  }
  const isDigits = /^\d+$/.test(sub);
  const isShortIndex = /^[A-Za-z]{1,2}\d*$/.test(sub);
  const isAbbrev = PHYSICS_SUBSCRIPT_ABBREVS.has(lowSub);
  if (!isDigits && !isShortIndex && !isAbbrev) {
    return null;
  }
  const macro =
    head[0] >= 'A' && head[0] <= 'Z' && GREEK_LATEX_UPPER[lowHead]
      ? GREEK_LATEX_UPPER[lowHead]
      : GREEK_LATEX_LOWER[lowHead];
  let subTex: string;
  if (isDigits) {
    subTex = sub.length === 1 ? sub : `{${sub}}`;
  } else if (sub.length === 1) {
    subTex = sub;
  } else if (lowSub === 'phi' || lowSub === 'varphi') {
    subTex = `{\\${lowSub}}`;
  } else {
    subTex = `{\\text{${sub}}}`;
  }
  return `$${macro}_${subTex}$`;
}

const HEADLINE_PRIORITY: ReadonlyArray<RegExp> = [
  /^f_?01/i,
  /^omega_?01/i,
  /^chi/i,
  /^gap/i,
  /^fidelity/i,
  /^t_?1/i,
  /^t_?2/i,
  /^alpha|^anharm/i,
  /^f_?02|^f_?12|^f_?r/i,
  /^energy|^e_?01/i,
];

const AUXILIARY_DEPRIORITIZE = /^(?:abs_n_|abs_phi_|matrix_elem|norm|err|rel_err|max_err|resid)/i;

const UUID_RE = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/gi;
const HOST_PATH_RE = /(?:\/Users\/|\/home\/|C:\\Users\\)[^\s"'<>)]+/g;

const PROSE_KEY_HINT_RE = /[\s(),/]/;

function stripMatchedOuterQuotes(text: string): string {
  let cleaned = text.trim();
  while (
    cleaned.length >= 2 &&
    cleaned[0] === cleaned[cleaned.length - 1] &&
    (cleaned[0] === '"' || cleaned[0] === "'")
  ) {
    const q = cleaned[0];
    const inner = cleaned.slice(1, -1);
    if (inner.includes(q)) break;
    cleaned = inner.trim();
  }
  return cleaned;
}

export function humanizePhysicsKey(
  rawKey: string,
  explicitLabels?: Record<string, string> | null,
): string {
  const rawTrimmed = (rawKey ?? '').trim();
  if (!rawTrimmed) return '';
  const key = stripMatchedOuterQuotes(rawTrimmed);
  if (!key) return '';

  if (explicitLabels) {
    if (explicitLabels[rawTrimmed]) return normalizeSiUnitTokens(explicitLabels[rawTrimmed]);
    if (explicitLabels[key]) return normalizeSiUnitTokens(explicitLabels[key]);
    const withoutNum = key.startsWith('num.') ? key.slice(4) : key;
    if (explicitLabels[withoutNum]) return normalizeSiUnitTokens(explicitLabels[withoutNum]);
  }

  if (key.includes('$') && !key.startsWith('num.')) {
    return key;
  }

  let stem = key.startsWith('num.') ? key.slice(4) : key;
  if (PROSE_KEY_HINT_RE.test(stem)) {
    return normalizeSiUnitTokens(stem);
  }
  let unit = '';
  for (const [suffix, label] of UNIT_SUFFIXES) {
    if (stem.endsWith(suffix) && stem.length > suffix.length) {
      unit = label;
      stem = stem.slice(0, -suffix.length);
      break;
    }
  }
  if (!unit) {
    const lowerStem = stem.toLowerCase();
    for (const [suffix, label] of UNIT_SUFFIXES) {
      // Match multi-letter SI unit suffixes case-insensitively (e.g. `_mhz`, `_ghz`, `_us`, `_mk`, `_db`)
      // while avoiding 1-letter suffixes like `_j`/`_k`/`_t` that collide with physics subscripts (`e_j`, `e_k`, `n_t`).
      if (suffix.length >= 3 && lowerStem.endsWith(suffix.toLowerCase()) && stem.length > suffix.length) {
        unit = label;
        stem = stem.slice(0, -suffix.length);
        break;
      }
    }
  }

  let qualifier = '';
  if (stem.endsWith('_half_flux')) {
    qualifier = '($\\Phi_{\\text{ext}} = 0.5$)';
    stem = stem.slice(0, -'_half_flux'.length);
  } else if (stem.endsWith('_zero_flux')) {
    qualifier = '($\\Phi_{\\text{ext}} = 0$)';
    stem = stem.slice(0, -'_zero_flux'.length);
  }

  const lower = stem.toLowerCase();
  if (explicitLabels) {
    const explicitStem = explicitLabels[stem] ?? explicitLabels[lower];
    if (explicitStem) {
      const normalized = normalizeSiUnitTokens(explicitStem);
      return unit && !normalized.toLowerCase().includes(unit.toLowerCase())
        ? [normalized, qualifier, unit].filter(Boolean).join(' ')
        : [normalized, qualifier].filter(Boolean).join(' ');
    }
  }
  const firstPart = stem.split('_', 1)[0] ?? '';
  const mapped =
    isAllCapsGreek(stem) || isAllCapsGreek(firstPart) ? undefined : EXACT_PHYSICS_MAP[lower];
  if (mapped) {
    return [mapped, qualifier, unit].filter(Boolean).join(' ');
  }

  const indexed = /^([A-Za-z])_?(\d+)$/.exec(stem);
  if (indexed) {
    return [`$${indexed[1]}_{${indexed[2]}}$`, qualifier, unit].filter(Boolean).join(' ');
  }

  if (stem.includes('_over_')) {
    const splitIdx = stem.indexOf('_over_');
    const lhsRaw = stem.slice(0, splitIdx);
    const rhsRaw = stem.slice(splitIdx + '_over_'.length);
    if (lhsRaw && rhsRaw && !rhsRaw.includes('_over_')) {
      const lhsLbl = humanizePhysicsKey(lhsRaw);
      const rhsLbl = humanizePhysicsKey(rhsRaw);
      if (
        lhsLbl.startsWith('$') &&
        lhsLbl.endsWith('$') &&
        rhsLbl.startsWith('$') &&
        rhsLbl.endsWith('$') &&
        (lhsLbl.match(/\$/g) ?? []).length === 2 &&
        (rhsLbl.match(/\$/g) ?? []).length === 2
      ) {
        return [`$${lhsLbl.slice(1, -1)} / ${rhsLbl.slice(1, -1)}$`, qualifier, unit]
          .filter(Boolean)
          .join(' ');
      }
    }
  }

  if (stem.includes('_')) {
    const parts = stem.split('_');
    if (parts.length === 2) {
      const greekSub = formatGreekSubscript(parts[0], parts[1]);
      if (greekSub) {
        return [greekSub, qualifier, unit].filter(Boolean).join(' ');
      }
    }
  }

  const mixedCaseUnits = new Set([
    'THz', 'GHz', 'MHz', 'kHz', 'Hz',
    'TeV', 'GeV', 'MeV', 'keV', 'meV', 'ueV', 'eV',
    'mK', 'mT', 'Pa', 'mV', 'mA', 'dBm', 'dB',
  ]);
  const rawWords: string[] = [];
  for (const seg of stem.split(/[_.\/]+/)) {
    if (!seg) continue;
    if (mixedCaseUnits.has(seg) || EXACT_PHYSICS_MAP[seg.toLowerCase()]) {
      rawWords.push(seg);
      continue;
    }
    for (const sub of seg.split(/(?<=[a-z0-9])(?=[A-Z])/)) {
      if (!sub) continue;
      if (mixedCaseUnits.has(sub)) {
        rawWords.push(sub);
      } else {
        for (const piece of sub.split(/(?<=[A-Z])(?=[A-Z][a-z])/)) {
          if (piece) rawWords.push(piece);
        }
      }
    }
  }
  const words = rawWords.map((w, idx) => {
    if (mixedCaseUnits.has(w)) {
      return w;
    }
    const canonicalUnit = CANONICAL_SI_UNITS[w.toLowerCase()];
    if (canonicalUnit) {
      return canonicalUnit;
    }
    if (/^(snr|qed|rf|h5|hdf5|dc|ac)$/i.test(w)) {
      return w.toUpperCase();
    }
    if (/^[a-z]\d+$/i.test(w)) {
      return `$${w[0]}_{${w.slice(1)}}$`;
    }
    if (isAllCapsAcronym(w)) {
      return w;
    }
    if (idx === 0) {
      return w.charAt(0).toUpperCase() + w.slice(1).toLowerCase();
    }
    if (rawWords.length > 1) {
      return w.toLowerCase();
    }
    return w.charAt(0).toUpperCase() + w.slice(1).toLowerCase();
  });
  const base = words.join(' ') || key.replace(/_/g, ' ');
  return [base, qualifier, unit].filter(Boolean).join(' ');
}

export const formatPhysicsKey = humanizePhysicsKey;

const BARE_MATH_OP_HEADS = new Set(['sum', 'prod']);
const OP_INDEX_STOPWORDS = new Set([
  'in', 'at', 'of', 'to', 'by', 'on', 'or', 'is', 'as', 'no', 'vs', 'up', 'id',
  'if', 'it', 'do', 'go', 'so', 'an', 'be', 'we', 'he', 'me', 'my', 'us', 'ok',
]);

function humanizeSnakeToken(tok: string): string {
  if (EXACT_PHYSICS_MAP[tok.toLowerCase()]) {
    return tok;
  }
  const parts = tok.split('_');
  if (parts.length === 2 && formatGreekSubscript(parts[0], parts[1]) !== null) {
    return tok;
  }
  if (
    parts.length === 2 &&
    BARE_MATH_OP_HEADS.has(parts[0]) &&
    /^[A-Za-z]{1,2}\d*$/.test(parts[1]) &&
    !OP_INDEX_STOPWORDS.has(parts[1].toLowerCase())
  ) {
    return tok;
  }
  const alphaParts = parts.filter((p) => /[A-Za-z]/.test(p));
  const hasLowerWord = parts.some((p) => /^[a-z]{2,}$/.test(p));
  if (alphaParts.length < 2 || !hasLowerWord) {
    return tok;
  }
  return parts.map((p) => p.replace(PI_WORD_RE, '$1π')).join(' ');
}

function isRegimeBand(value: unknown): boolean {
  const finite = (endpoint: unknown) => typeof endpoint === 'number' && Number.isFinite(endpoint);
  if (Array.isArray(value)) {
    return value.length === 2 && value.every(finite);
  }
  if (value === null || typeof value !== 'object') return false;
  const band = value as Record<string, unknown>;
  return Object.keys(band).length === 2 && finite(band.min) && finite(band.max);
}

export function humanizeRegimeValue(val: unknown): string {
  if (val === null || val === undefined) return '—';
  if (typeof val === 'boolean') return val ? 'true' : 'false';
  if (typeof val === 'number') {
    if (!Number.isFinite(val)) return '—';
    if (val === 0) return '0';
    if (Math.abs(val) >= 1e4 || Math.abs(val) < 1e-3) {
      return withUnicodeMinus(val.toExponential(2));
    }
    return withUnicodeMinus(Number(val.toPrecision(4)).toString());
  }
  if (Array.isArray(val)) {
    if (val.length > 0 && val.every(isRegimeBand)) {
      return val.map(humanizeRegimeValue).join(' ∪ ');
    }
    if (val.length === 2) {
      return `${humanizeRegimeValue(val[0])}–${humanizeRegimeValue(val[1])}`;
    }
    return val.slice(0, 6).map((v) => humanizeRegimeValue(v)).join(', ');
  }
  if (typeof val === 'object') {
    const rec = val as Record<string, unknown>;
    const keys = Object.keys(rec);
    if (keys.length > 0 && keys.every((k) => k === 'min' || k === 'max')) {
      if ('min' in rec && 'max' in rec) {
        return `${humanizeRegimeValue(rec.min)}–${humanizeRegimeValue(rec.max)}`;
      }
      if ('min' in rec) {
        return `≥ ${humanizeRegimeValue(rec.min)}`;
      }
      return `≤ ${humanizeRegimeValue(rec.max)}`;
    }
    return keys
      .slice(0, 4)
      .map((k) => `${humanizePhysicsKey(k)} = ${humanizeRegimeValue(rec[k])}`)
      .join(', ');
  }

  const text = String(val).trim();
  if (!text) return '—';

  const { spans } = scanMathSpans(text);
  const segments: Array<{ text: string; isMath: boolean }> = [];
  if (spans.length === 0) {
    segments.push({ text, isMath: false });
  } else {
    let cursor = 0;
    for (const sp of spans) {
      if (sp.start > cursor) {
        segments.push({ text: text.slice(cursor, sp.start), isMath: false });
      }
      segments.push({ text: text.slice(sp.start, sp.end), isMath: true });
      cursor = sp.end;
    }
    if (cursor < text.length) {
      segments.push({ text: text.slice(cursor), isMath: false });
    }
  }

  return segments
    .map((seg) => {
      if (seg.isMath || seg.text.includes('\\')) {
        return seg.text;
      }
      return seg.text
        .split(/(\s+)/)
        .map((chunk) => {
          if (!chunk || /^\s+$/.test(chunk)) return chunk;
          const strippedChunk = chunk.replace(/^[()\[\]{}.,;:'"]+|[()\[\]{}.,;:'"]+$/g, '');
          const baseChunk = strippedChunk.split('#', 1)[0] ?? '';
          if (baseChunk.includes('/') || baseChunk.includes('://') || FILE_EXT_RE.test(baseChunk)) {
            return chunk;
          }
          return chunk.replace(SNAKE_VALUE_TOKEN_RE, humanizeSnakeToken);
        })
        .join('');
    })
    .join('');
}

export function formatRegimeBadge(
  key: string,
  value: unknown,
  explicitLabels?: Record<string, string> | null,
): string {
  const label = humanizePhysicsKey(key, explicitLabels);
  if (Array.isArray(value) && (value.length === 2 || (value.length > 0 && value.every(isRegimeBand)))) {
    return `${label}: ${humanizeRegimeValue(value)}`;
  }
  if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
    const rec = value as Record<string, unknown>;
    const keys = Object.keys(rec);
    if (keys.length > 0 && keys.every((k) => k === 'min' || k === 'max')) {
      if ('min' in rec && 'max' in rec) {
        return `${label}: ${humanizeRegimeValue(rec.min)}–${humanizeRegimeValue(rec.max)}`;
      }
      if ('min' in rec) {
        return `${label} ≥ ${humanizeRegimeValue(rec.min)}`;
      }
      return `${label} ≤ ${humanizeRegimeValue(rec.max)}`;
    }
  }
  return `${label} = ${humanizeRegimeValue(value)}`;
}

export function formatRunCount(n: number): string {
  return n === 1 ? '1 run' : `${n} runs`;
}

export function formatClaimCount(n: number): string {
  return n === 1 ? '1 claim' : `${n} claims`;
}

export function formatPlotCount(n: number): string {
  return n === 1 ? '1 plot' : `${n} plots`;
}

export function formatDatasetCount(n: number): string {
  return n === 1 ? '1 dataset' : `${n} datasets`;
}

export function formatLinkCount(n: number): string {
  return n === 1 ? '1 link' : `${n} links`;
}

function withUnicodeMinus(raw: string): string {
  return raw.startsWith('-') ? `\u2212${raw.slice(1)}` : raw;
}

export function formatNumber(val: unknown): string {
  return humanizeRegimeValue(val);
}

/**
 * Infer a uniform decimal precision across a column or heatmap grid so tabular
 * numbers align cleanly vertically on their decimal points for scanning convergence.
 * Returns `-1` when values require uniform scientific notation (`toExponential(2)`).
 */
export function inferUniformDecimals(
  values: ReadonlyArray<unknown>,
  maxDecimals = 4,
): number {
  const nums: number[] = [];
  for (const v of values) {
    if (typeof v === 'number' && Number.isFinite(v)) {
      nums.push(v);
    }
  }
  if (nums.length === 0) return 0;

  let allInt = true;
  let maxAbs = 0;
  let minNonZeroAbs = Infinity;
  for (const n of nums) {
    const a = Math.abs(n);
    if (a > maxAbs) maxAbs = a;
    if (a > 0 && a < minNonZeroAbs) minNonZeroAbs = a;
    if (Math.abs(n - Math.round(n)) > 1e-9) {
      allInt = false;
    }
  }
  if (allInt && maxAbs < 1e5) return 0;
  if (maxAbs >= 1e4 || (minNonZeroAbs < 1e-3 && minNonZeroAbs > 0)) {
    return -1;
  }

  let bestDecimals = 0;
  for (const n of nums) {
    const sigStr = Number(n.toPrecision(4)).toString();
    const dotIdx = sigStr.indexOf('.');
    if (dotIdx >= 0 && !sigStr.includes('e') && !sigStr.includes('E')) {
      const fracLen = sigStr.length - dotIdx - 1;
      if (fracLen > bestDecimals) bestDecimals = fracLen;
    }
  }
  return Math.min(maxDecimals, bestDecimals);
}

/**
 * Format a numeric value with a uniform decimal precision (or `-1` for scientific notation).
 */
export function formatFixedNumber(val: unknown, decimals: number): string {
  if (val === null || val === undefined) return '—';
  if (typeof val === 'boolean') return val ? 'true' : 'false';
  if (typeof val !== 'number' || !Number.isFinite(val)) return String(val);
  if (decimals < 0) {
    return val === 0 ? '0.00e+0' : withUnicodeMinus(val.toExponential(2));
  }
  const fixed = val.toFixed(decimals);
  if (/^-(?:0\.0+|0)$/.test(fixed)) return fixed.slice(1);
  return withUnicodeMinus(fixed);
}

/**
 * Format numeric axis tick values with enough precision that distinct adjacent ticks
 * never collapse to duplicate labels (e.g. near-constant 1D plots like [3.39500, 3.39508]).
 */
export function formatAxisTickLabels(
  ticks: ReadonlyArray<number>,
  baseMaxDecimals = 3,
): { labels: string[]; decimals: number } {
  if (ticks.length === 0) return { labels: [], decimals: 0 };

  const uniqueNumericCount = new Set(
    ticks.filter((v) => Number.isFinite(v)).map((v) => Number(v.toPrecision(12))),
  ).size;

  const baseDec = inferUniformDecimals(ticks, baseMaxDecimals);

  const formatExpWith = (sigDigits: number): string[] =>
    ticks.map((v) => {
      if (!Number.isFinite(v)) return '—';
      if (v === 0) return `0.${'0'.repeat(Math.max(1, sigDigits))}e+0`;
      return withUnicodeMinus(v.toExponential(sigDigits));
    });

  if (baseDec < 0) {
    for (let sig = 2; sig <= 8; sig++) {
      const candidate = formatExpWith(sig);
      if (uniqueNumericCount <= 1 || new Set(candidate).size >= uniqueNumericCount) {
        return { labels: candidate, decimals: -sig };
      }
    }
    return { labels: formatExpWith(8), decimals: -8 };
  }

  let minStep = Infinity;
  const sorted = [...ticks].filter(Number.isFinite).sort((a, b) => a - b);
  for (let i = 1; i < sorted.length; i++) {
    const diff = sorted[i] - sorted[i - 1];
    if (diff > 0 && diff < minStep) minStep = diff;
  }

  let dec = baseDec;
  if (Number.isFinite(minStep) && minStep > 0) {
    const stepDec = Math.max(0, Math.ceil(-Math.log10(minStep) - 1e-9));
    if (stepDec > dec) dec = stepDec;
  }

  if (dec > 7) {
    for (let sig = 3; sig <= 9; sig++) {
      const candidate = formatExpWith(sig);
      if (uniqueNumericCount <= 1 || new Set(candidate).size >= uniqueNumericCount) {
        return { labels: candidate, decimals: -sig };
      }
    }
    return { labels: formatExpWith(9), decimals: -9 };
  }

  for (let d = dec; d <= 8; d++) {
    const candidate = ticks.map((v) => formatFixedNumber(v, d));
    if (uniqueNumericCount <= 1 || new Set(candidate).size >= uniqueNumericCount) {
      return { labels: candidate, decimals: d };
    }
  }
  return { labels: ticks.map((v) => formatFixedNumber(v, 8)), decimals: 8 };
}

export function isZeroElapsed(elapsed?: string | null): boolean {
  const clean = (elapsed ?? '').trim();
  if (!clean) return true;
  return /^0+(?:[-:]0+)*$/.test(clean);
}

const CLAIM_KIND_LABELS: Record<ClaimKind, string> = {
  assumption: 'Assumption',
  analytic: 'Analytic',
  numeric: 'Numeric',
  question: 'Question',
};

export function normalizeClaimKind(raw?: string | null): ClaimKind {
  const clean = (raw ?? '').trim().toLowerCase();
  if (clean === 'assumption' || clean === 'analytic' || clean === 'numeric' || clean === 'question') {
    return clean;
  }
  return 'numeric';
}

export function formatClaimKindLabel(kind?: string | null): string {
  return CLAIM_KIND_LABELS[normalizeClaimKind(kind)];
}

export function normalizeClaimPriority(raw?: string | null): ClaimPriority {
  const clean = (raw ?? '').trim().toLowerCase();
  if (clean === 'core' || clean === 'supporting' || clean === 'archived') {
    return clean;
  }
  // Defensively normalize legacy 'exploratory' (and unknown values) to 'supporting'.
  return 'supporting';
}

export function formatClaimPriorityLabel(
  priority?: string | null,
  coreOrder?: number | null,
): string {
  const norm = normalizeClaimPriority(priority);
  if (norm === 'core') {
    return typeof coreOrder === 'number' && Number.isFinite(coreOrder)
      ? `#${coreOrder} Core`
      : 'Core';
  }
  if (norm === 'archived') return 'Archived';
  return 'Supporting';
}

const CLAIM_STORAGE_PATH_RE = /^lemmata\/claims\/[^/]+\.md$/i;
const CODE_ARTIFACT_EXTS = new Set([
  '.py',
  '.ipynb',
  '.jl',
  '.ts',
  '.tsx',
  '.js',
  '.c',
  '.cpp',
  '.rs',
  '.sh',
  '.m',
  '.f90',
  '.sbatch',
]);

export function isClaimStorageArtifact(art: ArtifactChip): boolean {
  const raw = (art.path || art.target || '').trim().replace(/\\/g, '/').replace(/^\.\//, '');
  return CLAIM_STORAGE_PATH_RE.test(raw);
}

export function resolveArtifactOpenTarget(art: ArtifactChip): string {
  const raw = art.kind === 'hdf5' ? (art.target || art.path) : (art.path || art.target);
  return (raw || '').trim();
}

export function isCodeArtifact(art: ArtifactChip): boolean {
  if (isClaimStorageArtifact(art)) return false;
  if (art.kind !== 'file') return false;
  const roleLow = (art.role ?? '').trim().toLowerCase();
  if (roleLow === 'script') return true;
  const raw = (art.path || art.target || '').trim();
  const base = basenameOf(raw).toLowerCase();
  const dotIdx = base.lastIndexOf('.');
  if (dotIdx <= 0) return false;
  return CODE_ARTIFACT_EXTS.has(base.slice(dotIdx));
}

export function formatSourceRoleLabel(
  role?: string | null,
  artifactKind?: string | null,
): string {
  const kindLow = (artifactKind ?? '').trim().toLowerCase();
  if (kindLow === 'hdf5') return 'HDF5';
  if (kindLow === 'paper') return 'Paper';
  if (kindLow === 'run') return 'Run';

  const roleLow = (role ?? '').trim().toLowerCase();
  if (roleLow === 'lab_note') return 'Lab note';
  if (roleLow === 'derivation') return 'Derivation';
  if (roleLow === 'canonical') return 'Source';
  if (roleLow === 'script') return 'Code';
  if (roleLow === 'data') return 'Data';
  if (roleLow === 'audit_log') return 'Audit';
  if (roleLow === 'draft_history') return 'History';
  if (roleLow === 'dropped_note') return 'Archive';
  if (roleLow === 'figure' || kindLow === 'plot') return 'Figure';
  if (roleLow === 'note') return 'Note';
  return 'Source';
}

export function formatSourcePathLine(art: ArtifactChip): string {
  const rawTarget = resolveArtifactOpenTarget(art);
  if (art.kind === 'hdf5') {
    const hashIdx = rawTarget.indexOf('#');
    const filePart = hashIdx >= 0 ? rawTarget.slice(0, hashIdx) : rawTarget;
    const dset = hashIdx >= 0 ? rawTarget.slice(hashIdx + 1) : '';
    const base = basenameOf(filePart);
    return dset ? `${base}#${dset}` : base;
  }
  if (art.kind === 'paper') {
    return sanitizeDisplayText(art.label || art.target);
  }
  if (art.kind === 'run') {
    return 'Linked simulation run';
  }
  const base = basenameOf(rawTarget) || sanitizeDisplayText(art.label);
  const start = typeof art.line_start === 'number' && art.line_start > 0 ? Math.floor(art.line_start) : null;
  const end = typeof art.line_end === 'number' && art.line_end > 0 ? Math.floor(art.line_end) : null;
  if (start !== null) {
    return end !== null && end > start ? `${base}:${start}–${end}` : `${base}:${start}`;
  }
  return base;
}

export function formatSourceLocation(art: ArtifactChip): string {
  const human = (art.human_label ?? '').trim();
  if (human) return sanitizeDisplayText(human);
  return formatSourcePathLine(art);
}

export function formatSourceTooltip(art: ArtifactChip): string {
  const rawPath = resolveArtifactOpenTarget(art) || sanitizeDisplayText(art.label || '');
  const start = typeof art.line_start === 'number' && art.line_start > 0 ? Math.floor(art.line_start) : null;
  const end = typeof art.line_end === 'number' && art.line_end > 0 ? Math.floor(art.line_end) : null;
  let loc = rawPath;
  if (start !== null) {
    loc += end !== null && end > start ? `:${start}–${end}` : `:${start}`;
  }
  const anchor = (art.anchor ?? '').trim();
  return anchor ? `${loc} (${anchor})` : loc;
}

export function sourceArtifactPriorityRank(art: ArtifactChip): number {
  if (isClaimStorageArtifact(art)) return 999;
  const kindLow = (art.kind ?? '').trim().toLowerCase();
  const roleLow = (art.role ?? '').trim().toLowerCase();
  if (kindLow === 'file') {
    if (roleLow === 'derivation') return 0;
    if (roleLow === 'lab_note' || roleLow === 'canonical') return 1;
    if (roleLow === 'script') return 2;
    if (roleLow === 'audit_log') return 4;
    if (roleLow === 'draft_history' || roleLow === 'dropped_note') return 5;
    return 3;
  }
  if (kindLow === 'hdf5') return 6;
  if (kindLow === 'plot') return 7;
  if (kindLow === 'paper') return 8;
  return 9;
}

export function selectSourceArtifacts(
  artifacts: readonly ArtifactChip[],
  maxCount?: number,
): ArtifactChip[] {
  if (typeof maxCount === 'number' && maxCount <= 0) return [];
  const ranked = artifacts
    .map((art, index) => ({ art, index, rank: sourceArtifactPriorityRank(art) }))
    .filter(({ art }) => {
      if (art.kind === 'plot') return false;
      if (isClaimStorageArtifact(art)) return false;
      return Boolean(resolveArtifactOpenTarget(art) || (art.label ?? '').trim());
    })
    .sort((a, b) => a.rank - b.rank || a.index - b.index);

  const seen = new Set<string>();
  const out: ArtifactChip[] = [];
  for (const { art } of ranked) {
    const target = resolveArtifactOpenTarget(art);
    const key = `${art.kind}:${target}:${art.line_start ?? ''}:${art.line_end ?? ''}:${art.anchor ?? ''}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(art);
    if (typeof maxCount === 'number' && out.length >= maxCount) break;
  }
  return out;
}

export function selectPrimarySourceArtifact(
  artifacts: readonly ArtifactChip[],
): ArtifactChip | null {
  let best: ArtifactChip | null = null;
  let bestRank = Infinity;
  for (const art of artifacts) {
    if (isClaimStorageArtifact(art)) continue;
    const kindLow = (art.kind ?? '').trim().toLowerCase();
    if (kindLow !== 'file' && kindLow !== 'hdf5' && kindLow !== 'plot') continue;
    if (!resolveArtifactOpenTarget(art)) continue;
    const rank = sourceArtifactPriorityRank(art);
    if (rank < bestRank) {
      best = art;
      bestRank = rank;
    }
  }
  return best;
}

export async function openSourceArtifact(
  transport: WorkbenchTransport,
  art: ArtifactChip,
): Promise<void> {
  const target = resolveArtifactOpenTarget(art);
  if (!target) return;
  await transport.openFile(target, art.line_start ?? undefined, {
    lineEnd: art.line_end,
    anchor: art.anchor,
  });
}

const CLAIM_STATUS_LABELS: Record<ClaimStatus, string> = {
  draft: 'Draft',
  accepted: 'Accepted',
  stale: 'Stale',
  refuted: 'Refuted',
  superseded: 'Superseded',
  quarantined: 'Quarantined',
};

export function normalizeClaimStatus(status?: string | null): ClaimStatus {
  const clean = (status ?? '').trim().toLowerCase();
  if (!clean || clean === 'draft' || clean === 'working' || clean === 'proposed') return 'draft';
  if (clean === 'accepted' || clean === 'verified') return 'accepted';
  if (clean === 'stale') return 'stale';
  if (clean === 'refuted') return 'refuted';
  if (clean === 'superseded') return 'superseded';
  if (clean === 'quarantined') return 'quarantined';
  return 'draft';
}

export const normalizeStatusKey = normalizeClaimStatus;

export function formatStatusLabel(status?: string | null): string {
  return CLAIM_STATUS_LABELS[normalizeClaimStatus(status)];
}

export type StatusBearingNode = Pick<GraphNode, 'status' | 'effective_status' | 'staleness'> & {
  kind?: string | null;
  priority?: string | null;
};
export type EligibilityBearingNode = Pick<
  GraphNode,
  'kind' | 'status' | 'effective_status' | 'staleness' | 'priority'
>;

export function effectiveStatusOf(node: StatusBearingNode): ClaimStatus {
  if (node.effective_status && node.effective_status.trim()) {
    return normalizeClaimStatus(node.effective_status);
  }
  if (node.staleness?.level === 'direct') return 'stale';
  return normalizeClaimStatus(node.status);
}

export function isDirectStale(node: StatusBearingNode): boolean {
  return node.staleness?.level === 'direct' || normalizeClaimStatus(node.status) === 'stale';
}

export function isSoftStale(node: StatusBearingNode): boolean {
  return isDirectStale(node) && node.staleness?.severity === 'soft';
}

export function isIndirectWaiting(node: StatusBearingNode): boolean {
  return node.staleness?.level === 'indirect' && (node.staleness.waiting_on?.length ?? 0) > 0;
}

export function isOpenQuestion(node: StatusBearingNode): boolean {
  return (
    normalizeClaimKind(node.kind) === 'question' &&
    effectiveStatusOf(node) === 'draft' &&
    normalizeClaimPriority(node.priority) !== 'archived'
  );
}

export function formatNodeStatusLabel(node: StatusBearingNode): string {
  if (isOpenQuestion(node)) return 'Open';
  return formatStatusLabel(effectiveStatusOf(node));
}

export function isActiveClaim(
  node: Pick<GraphNode, 'kind' | 'status' | 'effective_status' | 'staleness'>,
): boolean {
  if (normalizeClaimKind(node.kind) === 'question') return false;
  const raw = normalizeClaimStatus(node.status);
  const eff = effectiveStatusOf(node);
  return (
    raw !== 'refuted' &&
    raw !== 'superseded' &&
    raw !== 'quarantined' &&
    eff !== 'refuted' &&
    eff !== 'superseded' &&
    eff !== 'quarantined'
  );
}

export function canAcceptClaim(
  node: Pick<GraphNode, 'kind' | 'status' | 'effective_status' | 'staleness'>,
): boolean {
  if (!isActiveClaim(node)) return false;
  const eff = effectiveStatusOf(node);
  return eff === 'draft' || isDirectStale(node);
}

export function canCrosscheckClaim(
  node: Pick<GraphNode, 'kind' | 'status' | 'effective_status' | 'staleness'>,
): boolean {
  return isActiveClaim(node);
}

const UPSTREAM_TARGET_TO_SOURCE_KINDS = new Set([
  'depends_on',
  'assumes',
  'derived_from',
  'valid_in',
  'visualizes',
]);

const CROSSCHECK_KIND_ORDER: Record<string, number> = {
  assumption: 0,
  analytic: 1,
  numeric: 2,
  question: 3,
};

export function claimNeedsCrosscheck(
  node: Pick<
    GraphNode,
    'kind' | 'status' | 'effective_status' | 'priority' | 'staleness' | 'crosscheck' | 'review_finding'
  >,
): boolean {
  if (!canCrosscheckClaim(node)) return false;
  if (normalizeClaimPriority(node.priority) === 'archived') return false;
  if (isDirectStale(node)) return true;
  return resolveClaimCrosscheck(node)?.outcome !== 'clean';
}

function causalEdgePair(
  edge: Pick<GraphEdge, 'source' | 'target' | 'kind'>,
): { upstream: string; downstream: string } | null {
  if (edge.source === edge.target) return null;
  if (UPSTREAM_TARGET_TO_SOURCE_KINDS.has(edge.kind)) {
    return { upstream: edge.target, downstream: edge.source };
  }
  if (edge.kind === 'supports') {
    return { upstream: edge.source, downstream: edge.target };
  }
  return null;
}

export function sortClaimsFoundationFirst(
  claims: readonly GraphNode[],
  edges: readonly GraphEdge[],
  anchorLastId?: string,
): GraphNode[] {
  if (claims.length <= 1) return [...claims];
  const byId = new Map<string, GraphNode>();
  for (const c of claims) byId.set(c.id, c);

  const inDegree = new Map<string, number>();
  const outgoing = new Map<string, Set<string>>();
  for (const c of claims) {
    inDegree.set(c.id, 0);
    outgoing.set(c.id, new Set());
  }

  for (const e of edges) {
    const pair = causalEdgePair(e);
    if (!pair) continue;
    if (!byId.has(pair.upstream) || !byId.has(pair.downstream)) continue;
    const outs = outgoing.get(pair.upstream)!;
    if (!outs.has(pair.downstream)) {
      outs.add(pair.downstream);
      inDegree.set(pair.downstream, (inDegree.get(pair.downstream) ?? 0) + 1);
    }
  }

  const compareIds = (a: string, b: string): number => {
    if (anchorLastId) {
      if (a === anchorLastId && b !== anchorLastId) return 1;
      if (b === anchorLastId && a !== anchorLastId) return -1;
    }
    const na = byId.get(a);
    const nb = byId.get(b);
    const ka = CROSSCHECK_KIND_ORDER[normalizeClaimKind(na?.kind)] ?? 9;
    const kb = CROSSCHECK_KIND_ORDER[normalizeClaimKind(nb?.kind)] ?? 9;
    if (ka !== kb) return ka - kb;
    return a.localeCompare(b);
  };

  const ready: string[] = [];
  for (const [id, deg] of inDegree.entries()) {
    if (deg === 0) ready.push(id);
  }
  ready.sort(compareIds);

  const ordered: GraphNode[] = [];
  const placed = new Set<string>();
  while (ready.length > 0) {
    const cur = ready.shift()!;
    if (placed.has(cur)) continue;
    placed.add(cur);
    const node = byId.get(cur);
    if (node) ordered.push(node);
    for (const nxt of outgoing.get(cur) ?? []) {
      const nextDeg = (inDegree.get(nxt) ?? 0) - 1;
      inDegree.set(nxt, nextDeg);
      if (nextDeg === 0 && !placed.has(nxt)) {
        ready.push(nxt);
        ready.sort(compareIds);
      }
    }
  }

  if (placed.size < byId.size) {
    const remaining = Array.from(byId.keys())
      .filter((id) => !placed.has(id))
      .sort(compareIds);
    for (const id of remaining) {
      const node = byId.get(id);
      if (node) ordered.push(node);
    }
  }

  return ordered;
}

/**
 * Collect unchecked active transitive upstream prerequisites plus the clicked claim itself
 * (when unchecked), ordered foundation -> downstream.
 *
 * Returns `[]` when no upstream prerequisite needs a cross-check (single-claim cross-check
 * already covers the clicked claim alone).
 */
export function collectUpstreamCrosscheckClaims(
  claimId: string,
  nodes: readonly GraphNode[],
  edges: readonly GraphEdge[],
): GraphNode[] {
  const byId = new Map<string, GraphNode>();
  for (const n of nodes) byId.set(n.id, n);
  const clicked = byId.get(claimId);
  if (!clicked || !canCrosscheckClaim(clicked)) return [];

  const upstreamOf = new Map<string, Set<string>>();
  for (const e of edges) {
    const pair = causalEdgePair(e);
    if (!pair) continue;
    if (!byId.has(pair.upstream) || !byId.has(pair.downstream)) continue;
    let set = upstreamOf.get(pair.downstream);
    if (!set) {
      set = new Set();
      upstreamOf.set(pair.downstream, set);
    }
    set.add(pair.upstream);
  }

  const visited = new Set<string>([claimId]);
  const queue: string[] = [claimId];
  const uncheckedUpstream: GraphNode[] = [];

  while (queue.length > 0) {
    const cur = queue.shift()!;
    for (const upId of upstreamOf.get(cur) ?? []) {
      if (visited.has(upId)) continue;
      visited.add(upId);
      const upNode = byId.get(upId);
      if (!upNode) continue;
      const rawStatus = normalizeClaimStatus(upNode.status);
      const effStatus = effectiveStatusOf(upNode);
      const isRetired =
        rawStatus === 'refuted' ||
        rawStatus === 'superseded' ||
        rawStatus === 'quarantined' ||
        effStatus === 'refuted' ||
        effStatus === 'superseded' ||
        effStatus === 'quarantined';
      if (isRetired) continue;
      if (claimNeedsCrosscheck(upNode)) {
        uncheckedUpstream.push(upNode);
      }
      queue.push(upId);
    }
  }

  if (uncheckedUpstream.length === 0) return [];
  const selected = claimNeedsCrosscheck(clicked)
    ? [...uncheckedUpstream, clicked]
    : uncheckedUpstream;
  return sortClaimsFoundationFirst(selected, edges, claimId);
}

/**
 * Collect unchecked active claims belonging to a set of claim IDs (e.g. a section),
 * ordered foundation -> downstream.
 */
export function collectUncheckedClaimsByIds(
  claimIds: readonly string[],
  nodes: readonly GraphNode[],
  edges: readonly GraphEdge[],
): GraphNode[] {
  const byId = new Map<string, GraphNode>();
  for (const n of nodes) byId.set(n.id, n);
  const seen = new Set<string>();
  const unchecked: GraphNode[] = [];
  for (const id of claimIds) {
    if (seen.has(id)) continue;
    seen.add(id);
    const node = byId.get(id);
    if (node && claimNeedsCrosscheck(node)) {
      unchecked.push(node);
    }
  }
  return sortClaimsFoundationFirst(unchecked, edges);
}

export function canMarkClaimStale(node: EligibilityBearingNode): boolean {
  return (
    normalizeClaimStatus(node.status) === 'accepted' &&
    !isDirectStale(node) &&
    normalizeClaimPriority(node.priority) !== 'archived' &&
    normalizeClaimKind(node.kind) !== 'question'
  );
}

export interface ResolvedClaimCrosscheck {
  outcome: CrosscheckOutcome;
  note: string;
  revision?: string;
  actor?: string;
  session_id?: string | null;
  updated_at?: string;
  fromLegacyReview?: boolean;
}

export function resolveClaimCrosscheck(
  node: Pick<GraphNode, 'crosscheck' | 'review_finding'>,
): ResolvedClaimCrosscheck | null {
  const cc: ClaimCrosscheck | null | undefined = node.crosscheck;
  if (cc && (cc.outcome === 'clean' || cc.outcome === 'discrepancy')) {
    return {
      outcome: cc.outcome,
      note: (cc.note ?? '').trim(),
      revision: cc.revision,
      actor: cc.actor,
      session_id: cc.session_id,
      updated_at: cc.updated_at,
    };
  }
  const legacy = node.review_finding;
  if (legacy) {
    const fallbackNote =
      (legacy.evidence ?? '').trim() ||
      (legacy.outcome === 'error' ? 'Review found a contradiction' : 'Review unresolved');
    return {
      outcome: 'discrepancy',
      note: fallbackNote,
      fromLegacyReview: true,
    };
  }
  return null;
}

export function formatWaitingOnSummary(waitingOn?: readonly string[] | null): string {
  if (!waitingOn || waitingOn.length === 0) return '';
  if (waitingOn.length === 1) return `Waiting on ${waitingOn[0]}`;
  return `Waiting on ${waitingOn[0]} +${waitingOn.length - 1}`;
}

export function formatDriftCausePredicate(cause: DriftCause): string | null {
  switch (cause.kind) {
    case 'upstream_edited':
      return 'was edited';
    case 'upstream_refuted':
      return 'was refuted';
    case 'upstream_superseded':
      return 'was superseded';
    case 'upstream_quarantined':
      return 'was quarantined';
    case 'upstream_stale':
      return 'is stale';
    case 'upstream_deleted':
      return 'was removed';
    default:
      return null;
  }
}

export function formatDriftCause(cause: DriftCause): string {
  const src = (cause.source_id ?? '').trim();
  const predicate = formatDriftCausePredicate(cause);
  if (predicate) {
    return src ? `${src} ${predicate}` : `Upstream claim ${predicate}`;
  }
  switch (cause.kind) {
    case 'explicit_stale':
      return 'Marked stale';
    case 'conventions_drift':
      return 'Conventions changed';
    case 'logic_hash_drift':
      return 'Solver code changed';
    case 'receipt_drift':
      return 'Linked run changed';
    case 'causal_edge_changed':
      return 'Dependencies changed';
    default:
      return cause.detail?.trim() || 'Upstream changed';
  }
}

/**
 * Turn a raw figure filename or relative path (e.g. `runs/fig1_bare_spectrum_summary.png`)
 * into a crisp, human-readable physics figure title (`Bare spectrum summary`).
 * Preserves already-humanized titles (containing spaces or LaTeX `$`) cleanly.
 */
export function humanizeFigureTitle(rawNameOrPath?: string | null): string {
  const raw = (rawNameOrPath ?? '').trim();
  if (!raw) return 'Attached figure';
  const base = basenameOf(raw);
  if (base.includes('$')) return base;
  const noExt = base.replace(/\.(?:png|jpe?g|webp|gif|svg|pdf)$/i, '').trim();
  if (!noExt) return base;
  // If already contains spaces and no underscores, preserve cleanly.
  if (noExt.includes(' ') && !noExt.includes('_')) {
    return noExt.charAt(0).toUpperCase() + noExt.slice(1);
  }
  // Strip common leading figure/plot index prefixes like `fig1_`, `fig_02-`, `plot3_`, `figure_`.
  let stripped = noExt.replace(/^(?:fig(?:ure)?|plot|chart|panel)\s*[_\-]?\d*[a-z]?[_\-]+/i, '');
  if (!stripped.trim()) stripped = noExt;
  const words = stripped
    .replace(/[_\-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  if (!words) return noExt;
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export interface MathSpanInterval {
  start: number;
  end: number;
  kind: 'inline' | 'display';
}

const MATH_CONTENT_HINT_RE = /[\\_^={}|<>+\-*/~≈≠≤≥±×·∈∀∃∞∂∇α-ωΑ-Ω]/;
const CURRENCY_SPAN_RE =
  /^\d[\d,.]*\s+(?:and|or|to|per|vs|for|in|at|of|with|is|was|are|were|from|by)\b/i;
const UNCLOSED_MATH_OPEN_RE = /^\s*(?:\\[A-Za-z]+|[{(\[]|[A-Za-z][_^=])/;

function findUnescapedMathDelim(text: string, start: number, delim: string): number {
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

function findInlineDollarClose(text: string, openIdx: number): number {
  for (let idx = openIdx + 1; idx < text.length; idx++) {
    const ch = text[idx];
    if (ch === '\\') {
      idx += 1;
      continue;
    }
    if (ch === '\n' && text[idx + 1] === '\n') return -1;
    if (ch === '$') {
      if (text[idx + 1] === '$') return -1;
      const rawInner = text.slice(openIdx + 1, idx);
      const trimmed = rawInner.trim();
      if (!trimmed) return -1;
      if (CURRENCY_SPAN_RE.test(trimmed)) return -1;
      const hasEdgeSpace = /\s/.test(rawInner[0]) || /\s/.test(rawInner[rawInner.length - 1]);
      const hasMathHint = MATH_CONTENT_HINT_RE.test(trimmed);
      if (hasEdgeSpace && !hasMathHint) return -1;
      const nextCh = text[idx + 1];
      if (nextCh && /\d/.test(nextCh) && (/^\d/.test(trimmed) || !hasMathHint)) {
        return -1;
      }
      return idx;
    }
  }
  return -1;
}

/**
 * Balanced delimiter scanner covering `$$...$$`, `\[...\]`, `\(...\)`, and `$...$`
 * while ignoring escaped `\$` and bare currency like `$100`.
 */
export function scanMathSpans(text: string): {
  spans: MathSpanInterval[];
  unclosedStarts: number[];
} {
  const spans: MathSpanInterval[] = [];
  const unclosedStarts: number[] = [];
  let i = 0;

  while (i < text.length) {
    const ch = text[i];
    if (ch === '\\' && i + 1 < text.length) {
      const nxt = text[i + 1];
      if (nxt === '\\' || nxt === '$') {
        i += 2;
        continue;
      }
      if (nxt === '[') {
        const end = findUnescapedMathDelim(text, i + 2, '\\]');
        if (end !== -1 && text.slice(i + 2, end).trim()) {
          spans.push({ start: i, end: end + 2, kind: 'display' });
          i = end + 2;
          continue;
        }
        unclosedStarts.push(i);
        i += 2;
        continue;
      }
      if (nxt === '(') {
        const end = findUnescapedMathDelim(text, i + 2, '\\)');
        if (end !== -1 && text.slice(i + 2, end).trim()) {
          spans.push({ start: i, end: end + 2, kind: 'inline' });
          i = end + 2;
          continue;
        }
        unclosedStarts.push(i);
        i += 2;
        continue;
      }
      i += 1;
      continue;
    }

    if (ch === '$') {
      if (text[i + 1] === '$') {
        const end = findUnescapedMathDelim(text, i + 2, '$$');
        if (end !== -1 && text.slice(i + 2, end).trim()) {
          spans.push({ start: i, end: end + 2, kind: 'display' });
          i = end + 2;
          continue;
        }
        unclosedStarts.push(i);
        i += 2;
        continue;
      }
      const end = findInlineDollarClose(text, i);
      if (end !== -1) {
        spans.push({ start: i, end: end + 1, kind: 'inline' });
        i = end + 1;
        continue;
      }
      if (UNCLOSED_MATH_OPEN_RE.test(text.slice(i + 1))) {
        unclosedStarts.push(i);
      }
      i += 1;
      continue;
    }

    i += 1;
  }

  return { spans, unclosedStarts };
}

function stripScannedMathSpans(text: string, spans: MathSpanInterval[]): string {
  if (spans.length === 0) return text;
  const parts: string[] = [];
  let cursor = 0;
  for (const sp of spans) {
    parts.push(text.slice(cursor, sp.start));
    cursor = sp.end;
  }
  parts.push(text.slice(cursor));
  return parts.join(' ').replace(/\s+/g, ' ').trim();
}

function scanInlineCodeSpans(
  text: string,
  mathSpans: MathSpanInterval[],
): Array<{ start: number; end: number }> {
  const spans: Array<{ start: number; end: number }> = [];
  let i = 0;
  while (i < text.length) {
    const insideMath = mathSpans.find((sp) => sp.start <= i && i < sp.end);
    if (insideMath) {
      i = insideMath.end;
      continue;
    }
    if (text[i] === '\\' && text[i + 1] === '`') {
      i += 2;
      continue;
    }
    if (text[i] === '`') {
      let tickRun = 0;
      while (i + tickRun < text.length && text[i + tickRun] === '`') {
        tickRun += 1;
      }
      if (tickRun === 1 || tickRun === 2) {
        let j = i + tickRun;
        let closeIdx = -1;
        while (j <= text.length - tickRun) {
          if (text[j] === '\n') break;
          if (mathSpans.some((sp) => sp.start <= j && j < sp.end)) break;
          if (text[j] === '`') {
            let closeRun = 0;
            while (j + closeRun < text.length && text[j + closeRun] === '`') {
              closeRun += 1;
            }
            if (closeRun === tickRun) {
              closeIdx = j;
              break;
            }
            j += closeRun;
            continue;
          }
          j += 1;
        }
        if (closeIdx !== -1 && text.slice(i + tickRun, closeIdx).trim()) {
          spans.push({ start: i, end: closeIdx + tickRun });
          i = closeIdx + tickRun;
          continue;
        }
      }
      i += tickRun;
      continue;
    }
    i += 1;
  }
  return spans;
}

/**
 * Truncate a physics title or takeaway BEFORE KaTeX rendering based on visual (rendered)
 * character budget. Uses the balanced delimiter scanner covering `$$...$$`, `\[...\]`,
 * `\(...\)`, `$...$`, and inline backtick code spans so delimiters are never split.
 */
export function truncateMathAwareTitle(text: string, maxVisualChars = 84): string {
  const clean = (text ?? '').replace(/\s+/g, ' ').replace(/\.{3}/g, '\u2026').trim();
  if (!clean) return '';

  const { spans, unclosedStarts } = scanMathSpans(clean);
  const safeClean = unclosedStarts.length > 0 ? clean.slice(0, unclosedStarts[0]).trim() : clean;
  if (!safeClean) {
    return truncateWordBoundary(clean, maxVisualChars);
  }

  const safeSpans = spans.filter((sp) => sp.end <= safeClean.length);
  const safeCodeSpans = scanInlineCodeSpans(safeClean, safeSpans);
  const totalVisual = stripLatexToAccessibleText(safeClean).length;
  if (totalVisual <= maxVisualChars && unclosedStarts.length === 0) {
    return safeClean;
  }

  const tokens: Array<{ text: string; endsDisplay: boolean }> = [];
  let idx = 0;
  while (idx < safeClean.length) {
    while (idx < safeClean.length && safeClean[idx] === ' ') idx += 1;
    if (idx >= safeClean.length) break;

    const tokStart = idx;
    let endsDisplay = false;
    while (idx < safeClean.length && safeClean[idx] !== ' ') {
      const span = safeSpans.find((sp) => sp.start === idx);
      if (span) {
        idx = span.end;
        endsDisplay = span.kind === 'display';
      } else {
        const codeSpan = safeCodeSpans.find((sp) => sp.start === idx);
        if (codeSpan) {
          idx = codeSpan.end;
          endsDisplay = false;
        } else {
          idx += 1;
          endsDisplay = false;
        }
      }
    }
    tokens.push({ text: safeClean.slice(tokStart, idx), endsDisplay });
  }

  const kept: Array<{ text: string; endsDisplay: boolean }> = [];
  let visualUsed = 0;
  for (const tok of tokens) {
    const tokVisual = Math.max(1, stripLatexToAccessibleText(tok.text).length);
    const nextUsed = visualUsed + (kept.length > 0 ? 1 : 0) + tokVisual;
    if (nextUsed > maxVisualChars - 1 && kept.length >= 1) {
      break;
    }
    kept.push(tok);
    visualUsed = nextUsed;
  }

  const DANGLING_RE = /^(?:[=(\[{\-–—/:;,+×∈≤≥<>]|at|in|on|of|for|to|by|via|with|near|from|and|or|the|a|an|where|which|that|when|while|whose)$/i;
  while (kept.length > 1) {
    const last = kept[kept.length - 1].text;
    const lastHasMath = scanMathSpans(last).spans.length > 0;
    if (!lastHasMath && (DANGLING_RE.test(last) || /[=(\[{\-–—/]$/.test(last))) {
      kept.pop();
      continue;
    }
    const joined = kept.map((t) => t.text).join(' ');
    const openParens = (joined.match(/\(/g) ?? []).length;
    const closeParens = (joined.match(/\)/g) ?? []).length;
    if (openParens > closeParens && last.includes('(') && !last.includes(')')) {
      kept.pop();
      continue;
    }
    break;
  }

  const lastTok = kept[kept.length - 1];
  let out = kept.map((t) => t.text).join(' ').trim();
  const outScan = scanMathSpans(out);
  const endsExactSpan = outScan.spans.some((sp) => sp.end === out.length);
  if (!endsExactSpan) {
    out = out.replace(/[,:;.\-–—(\[/\s]+$/, '').trim();
  }

  if (!out) {
    return truncateWordBoundary(clean, maxVisualChars);
  }
  if (lastTok?.endsDisplay && endsExactSpan) {
    return out;
  }
  if (out.length === clean.length && unclosedStarts.length === 0) {
    return out;
  }
  return `${out}…`;
}

/**
 * Frontend fallback parser for unified diff proposals when structured `change_summaries`
 * are absent, ensuring human-readable math-aware summaries without raw diff leaks.
 */
export function parseProposalChangesFallback(
  unifiedDiff: string,
  titleById?: ReadonlyMap<string, string>,
): ProposalChangeRow[] {
  const rows: ProposalChangeRow[] = [];
  if (!unifiedDiff?.trim()) return rows;

  let currentTarget = 'Claim';
  const removedKv = new Map<string, string>();
  const addedKv = new Map<string, string>();

  const flush = () => {
    const seen = new Set<string>();
    for (const [k, newV] of addedKv.entries()) {
      seen.add(k);
      const field = humanizePhysicsKey(k);
      const oldV = removedKv.get(k);
      rows.push({
        op: oldV ? 'Update' : 'Add',
        target: currentTarget,
        field,
        summary: oldV ? `${oldV.replace(/_/g, ' ')} → ${newV.replace(/_/g, ' ')}` : newV.replace(/_/g, ' '),
      });
    }
    for (const [k, oldV] of removedKv.entries()) {
      if (seen.has(k)) continue;
      rows.push({
        op: 'Remove',
        target: currentTarget,
        field: humanizePhysicsKey(k),
        summary: oldV.replace(/_/g, ' '),
      });
    }
    removedKv.clear();
    addedKv.clear();
  };

  for (const line of unifiedDiff.split('\n')) {
    const mFile = /^(?:---|\+\+\+)\s+[ab]\/(?:lemmata\/claims\/)?(.+?)(?:\.md)?\s*$/.exec(line);
    if (mFile) {
      if (line.startsWith('---')) flush();
      const cid = basenameOf(mFile[1].trim()).replace(/\.md$/i, '');
      currentTarget = titleById?.get(cid) || cid.replace(/[_-]+/g, ' ');
      continue;
    }
    if (line.startsWith('@@')) continue;
    const isMinus = line.startsWith('-') && !line.startsWith('---');
    const isPlus = line.startsWith('+') && !line.startsWith('+++');
    if (!isMinus && !isPlus) continue;
    const body = line.slice(1).trim();
    const mKv = /^([A-Za-z_][A-Za-z0-9_.\-]*)\s*:\s*(.+)$/.exec(body);
    if (mKv && !['id', 'updated_at', 'created_at'].includes(mKv[1])) {
      if (isMinus) removedKv.set(mKv[1], mKv[2].trim());
      else addedKv.set(mKv[1], mKv[2].trim());
    }
  }
  flush();
  return rows;
}

export function truncateWordBoundary(text: string, maxChars: number): string {
  const clean = (text ?? '').replace(/\s+/g, ' ').replace(/\.{3}/g, '\u2026').trim();
  if (!clean) return '';

  const { spans, unclosedStarts } = scanMathSpans(clean);
  const codeSpans = scanInlineCodeSpans(clean, spans);
  const atomicSpans: Array<{ start: number; end: number }> = [...spans, ...codeSpans];
  if (clean.length <= maxChars && unclosedStarts.length === 0) {
    return clean;
  }

  let cut = clean.length > maxChars ? Math.max(1, maxChars - 1) : clean.length;
  if (unclosedStarts.length > 0 && unclosedStarts[0] < cut) {
    cut = unclosedStarts[0];
  }

  for (const sp of atomicSpans) {
    if (sp.start < cut && cut < sp.end) {
      cut = sp.start;
      break;
    }
  }

  if (cut < clean.length && clean[cut] !== ' ') {
    const alreadyAfterSpace = cut > 0 && clean[cut - 1] === ' ';
    const endsExactSpan =
      atomicSpans.some((sp) => sp.end === cut) && /[,.;:!?)\]}]/.test(clean[cut]);
    if (!alreadyAfterSpace && !endsExactSpan) {
      let safeSpace = -1;
      for (let i = cut - 1; i >= 0; i--) {
        if (clean[i] === ' ' && !atomicSpans.some((sp) => sp.start <= i && i < sp.end)) {
          safeSpace = i;
          break;
        }
      }
      if (safeSpace > 0) {
        cut = safeSpace;
      } else if (atomicSpans.some((sp) => sp.start < cut)) {
        const prevEnds = atomicSpans.filter((sp) => sp.end <= cut).map((sp) => sp.end);
        cut = prevEnds.length > 0 ? Math.max(...prevEnds) : 0;
      }
    }
  }

  let candidate = clean.slice(0, cut).trimEnd();
  const endedSpan = spans.find((sp) => sp.end === candidate.length);
  if (!endedSpan) {
    candidate = candidate.replace(/[,:;.\-–—(\[/\s]+$/, '').trim();
  }

  if (!candidate) {
    let plain = stripScannedMathSpans(clean, spans);
    if (unclosedStarts.length > 0) {
      plain = plain.slice(0, unclosedStarts[0]).trim();
    }
    if (plain) {
      const budget = Math.max(1, maxChars - 1);
      if (plain.length > budget) {
        let sub = plain.slice(0, budget);
        if (plain[budget] !== ' ' && sub.includes(' ')) {
          sub = sub.slice(0, sub.lastIndexOf(' '));
        }
        return sub.replace(/[,:;.\-–—(\[/\s]+$/, '').trim() + '…';
      }
      return plain.replace(/[,:;.\-–—(\[/\s]+$/, '').trim() + '…';
    }
    if (spans.length > 0) {
      return clean.slice(spans[0].start, spans[0].end);
    }
    return clean.slice(0, Math.max(1, maxChars - 1)).replace(/[,:;.\-–—(\[/\s]+$/, '').trim() + '…';
  }

  if (endedSpan?.kind === 'display') {
    return candidate;
  }
  return `${candidate}…`;
}

export function cleanStudyTitle(study: Pick<StudySummary, 'title' | 'scientific_intent'>): string {
  const rawTitle = (study.title ?? '').trim().replace(/\.{3}$/, '\u2026');
  const intent = (study.scientific_intent ?? '').trim();
  if (
    intent &&
    rawTitle.length >= 68 &&
    !rawTitle.endsWith('\u2026') &&
    intent.startsWith(rawTitle) &&
    intent.length > rawTitle.length
  ) {
    return truncateWordBoundary(intent, 76);
  }
  if (!rawTitle && intent) {
    return truncateWordBoundary(intent, 76);
  }
  if (/^[a-z0-9]+(?:[_-][a-z0-9]+)+$/i.test(rawTitle) && !rawTitle.includes('$')) {
    const stageMatch = /^stage[_-]?(\d+)[_-](.+)$/i.exec(rawTitle);
    const prefix = stageMatch ? `Stage ${stageMatch[1]}: ` : '';
    const body = stageMatch ? stageMatch[2] : rawTitle;
    return (
      prefix +
      body
        .split(/[_-]+/)
        .filter(Boolean)
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(' ')
    );
  }
  return sanitizeDisplayText(rawTitle).replace(/\.{3}$/, '\u2026');
}

export function sanitizeDisplayText(text: string): string {
  return (text ?? '')
    .replace(HOST_PATH_RE, (m) => m.split(/[\\/]/).pop() ?? 'file')
    .replace(UUID_RE, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

export function rankObservableKeys(keys: string[], primary?: string | null): string[] {
  const effectivePrimary = primary && !AUXILIARY_DEPRIORITIZE.test(primary) ? primary : null;
  return [...keys].sort((a, b) => {
    if (effectivePrimary) {
      if (a === effectivePrimary) return -1;
      if (b === effectivePrimary) return 1;
    }
    const aAux = AUXILIARY_DEPRIORITIZE.test(a) ? 1 : 0;
    const bAux = AUXILIARY_DEPRIORITIZE.test(b) ? 1 : 0;
    if (aAux !== bAux) return aAux - bAux;

    const aPrio = HEADLINE_PRIORITY.findIndex((re) => re.test(a));
    const bPrio = HEADLINE_PRIORITY.findIndex((re) => re.test(b));
    const aScore = aPrio === -1 ? 99 : aPrio;
    const bScore = bPrio === -1 ? 99 : bPrio;
    if (aScore !== bScore) return aScore - bScore;
    return a.localeCompare(b);
  });
}

export function dedupeH5Files(detail: StudyDetail): H5FileEntry[] {
  const byPath = new Map<string, { datasets: Set<string>; vscode_uri?: string | null }>();

  const register = (filePath: string, dataset?: string | null, vscodeUri?: string | null) => {
    const cleanFile = (filePath ?? '').trim();
    if (!cleanFile) return;
    let entry = byPath.get(cleanFile);
    if (!entry) {
      entry = { datasets: new Set<string>(), vscode_uri: vscodeUri };
      byPath.set(cleanFile, entry);
    }
    if (dataset && dataset.trim() && dataset.trim() !== '/') {
      entry.datasets.add(dataset.trim().replace(/^\/+/, ''));
    }
    if (!entry.vscode_uri && vscodeUri) {
      entry.vscode_uri = vscodeUri;
    }
  };

  if (Array.isArray(detail.hdf5_files) && detail.hdf5_files.length > 0) {
    for (const f of detail.hdf5_files) {
      register(f.path, null, f.vscode_uri);
      for (const ds of f.datasets ?? []) {
        register(f.path, ds, f.vscode_uri);
      }
    }
  }

  if (byPath.size === 0 && Array.isArray(detail.h5web_targets)) {
    for (const t of detail.h5web_targets) {
      register(t.file, t.dataset, t.vscode_uri);
    }
  }

  if (byPath.size === 0 && Array.isArray(detail.hdf5_datasets)) {
    for (const spec of detail.hdf5_datasets) {
      const idx = spec.indexOf('#');
      if (idx >= 0) {
        register(spec.slice(0, idx), spec.slice(idx + 1));
      } else {
        register(spec);
      }
    }
  }

  return Array.from(byPath.entries()).map(([filePath, entry]) => ({
    path: filePath,
    name: filePath.split(/[\\/]/).pop() ?? filePath,
    datasets: Array.from(entry.datasets).sort(),
    vscode_uri: entry.vscode_uri,
  }));
}

export function formatClusterTitle(rawName: string): string {
  const clean = (rawName ?? '').trim();
  if (!clean) return 'Cluster';
  return clean.charAt(0).toUpperCase() + clean.slice(1);
}

export function formatJobState(rawState: string): { label: string; tone: 'waiting' | 'working' | 'error' | 'done' } {
  const s = (rawState ?? '').trim().toLowerCase();
  if (s === 'running' || s === 'completing') return { label: 'running', tone: 'working' };
  if (s === 'pending' || s === 'queued') return { label: 'waiting', tone: 'waiting' };
  if (s === 'failed' || s === 'timeout' || s === 'out_of_memory' || s === 'cancelled') {
    return { label: s.replace(/_/g, ' '), tone: 'error' };
  }
  return { label: 'done', tone: 'done' };
}

export const SOFT_REFERENCE_EDGE_KINDS: ReadonlySet<string> = new Set([
  'cites',
  'visualizes',
]);

export function isSoftReferenceEdgeKind(kind: string): boolean {
  return SOFT_REFERENCE_EDGE_KINDS.has((kind ?? '').trim().toLowerCase());
}

export function formatEdgeKind(kind: string): string {
  if (isSoftReferenceEdgeKind(kind)) return 'soft reference';
  return (kind ?? '').replace(/_/g, ' ').trim() || 'relates to';
}

/**
 * Format an edge label aligned with its visual arrow direction (`flowSource -> flowTarget`),
 * so reading `A --[label]--> B` left to right is always grammatically true.
 */
export function formatFlowEdgeKind(kind: string, reversed: boolean): string {
  if (isSoftReferenceEdgeKind(kind)) return 'soft reference';
  if (!reversed) return formatEdgeKind(kind);
  switch (kind) {
    case 'depends_on':
      return 'required by';
    case 'assumes':
      return 'assumed by';
    case 'derived_from':
      return 'yields';
    case 'valid_in':
      return 'regime for';
    case 'supersedes':
      return 'superseded by';
    default:
      return formatEdgeKind(kind);
  }
}

/**
 * Format a plain-English verb phrase so `flowSource <verb> flowTarget` reads
 * naturally left-to-right (e.g. `MODEL-01 yields SPEC-02`, `MODEL-01 is required by SPEC-02`).
 */
export function formatEdgeSentenceVerb(kind: string, reversed: boolean): string {
  if (isSoftReferenceEdgeKind(kind)) return 'references';
  if (reversed) {
    switch (kind) {
      case 'depends_on':
        return 'is required by';
      case 'assumes':
        return 'is assumed by';
      case 'derived_from':
        return 'yields';
      case 'valid_in':
        return 'sets regime for';
      case 'supersedes':
        return 'is superseded by';
      default:
        return formatEdgeKind(kind);
    }
  }
  switch (kind) {
    case 'depends_on':
      return 'depends on';
    case 'assumes':
      return 'assumes';
    case 'derived_from':
      return 'is derived from';
    case 'valid_in':
      return 'is valid in';
    case 'supports':
      return 'supports';
    case 'refutes':
      return 'refutes';
    case 'supersedes':
      return 'supersedes';
    default:
      return formatEdgeKind(kind);
  }
}

export function basenameOf(filePath: string): string {
  const clean = (filePath ?? '').split('#', 1)[0] ?? '';
  return clean.split(/[\\/]/).pop() ?? clean;
}

const SELECT_LATEX_UNICODE: ReadonlyArray<readonly [RegExp, string]> = [
  [/\\(?:left|right|bigl?|bigr?|Bigl?|Bigr?|biggl?|biggr?|Biggl?|Biggr?|displaystyle|textstyle|scriptstyle)\b/g, ''],
  [/\\(?:quad|qquad|enspace|thinspace)\b/g, ' '],
  [/\\[,;:!]/g, ' '],
  [/\\langle\b/g, '⟨'],
  [/\\rangle\b/g, '⟩'],
  [/\\lVert\b|\\rVert\b/g, '‖'],
  [/\\lvert\b|\\rvert\b|\\vert\b|\\mid\b/g, '|'],
  [/\\Phi\b/g, 'Φ'],
  [/\\(?:varphi|phi)\b/g, 'φ'],
  [/\\chi\b/g, 'χ'],
  [/\\Omega\b/g, 'Ω'],
  [/\\omega\b/g, 'ω'],
  [/\\alpha\b/g, 'α'],
  [/\\beta\b/g, 'β'],
  [/\\Gamma\b/g, 'Γ'],
  [/\\gamma\b/g, 'γ'],
  [/\\Delta\b/g, 'Δ'],
  [/\\delta\b/g, 'δ'],
  [/\\(?:varepsilon|epsilon)\b/g, 'ε'],
  [/\\zeta\b/g, 'ζ'],
  [/\\eta\b/g, 'η'],
  [/\\Theta\b/g, 'Θ'],
  [/\\(?:vartheta|theta)\b/g, 'θ'],
  [/\\kappa\b/g, 'κ'],
  [/\\Lambda\b/g, 'Λ'],
  [/\\lambda\b/g, 'λ'],
  [/\\mu\b/g, 'μ'],
  [/\\nu\b/g, 'ν'],
  [/\\Xi\b/g, 'Ξ'],
  [/\\xi\b/g, 'ξ'],
  [/\\Pi\b/g, 'Π'],
  [/\\pi\b/g, 'π'],
  [/\\(?:varrho|rho)\b/g, 'ρ'],
  [/\\Sigma\b/g, 'Σ'],
  [/\\sigma\b/g, 'σ'],
  [/\\tau\b/g, 'τ'],
  [/\\Psi\b/g, 'Ψ'],
  [/\\psi\b/g, 'ψ'],
  [/\\hbar\b/g, 'ℏ'],
  [/\\ell\b/g, 'ℓ'],
  [/\\infty\b/g, '∞'],
  [/\\partial\b/g, '∂'],
  [/\\nabla\b/g, '∇'],
  [/\\dagger\b/g, '†'],
  [/\\times\b/g, '×'],
  [/\\cdot\b/g, '·'],
  [/\\pm\b/g, '±'],
  [/\\mp\b/g, '∓'],
  [/\\approx\b/g, '≈'],
  [/\\equiv\b/g, '≡'],
  [/\\sim\b/g, '∼'],
  [/\\neq\b|\\ne\b/g, '≠'],
  [/\\leq\b|\\le\b/g, '≤'],
  [/\\geq\b|\\ge\b/g, '≥'],
  [/\\to\b|\\rightarrow\b/g, '→'],
];

const UNICODE_SUB_DIGITS: Record<string, string> = {
  '0': '₀',
  '1': '₁',
  '2': '₂',
  '3': '₃',
  '4': '₄',
  '5': '₅',
  '6': '₆',
  '7': '₇',
  '8': '₈',
  '9': '₉',
};

const UNICODE_SUP_MAP: Record<string, string> = {
  '0': '⁰',
  '1': '¹',
  '2': '²',
  '3': '³',
  '4': '⁴',
  '5': '⁵',
  '6': '⁶',
  '7': '⁷',
  '8': '⁸',
  '9': '⁹',
  '+': '⁺',
  '-': '⁻',
};

function formatSubscriptForSelect(sub: string): string {
  const clean = sub.trim();
  if (!clean) return '';
  if (/^[0-9]+$/.test(clean)) {
    return clean
      .split('')
      .map((ch) => UNICODE_SUB_DIGITS[ch] ?? ch)
      .join('');
  }
  return `_${clean}`;
}

function formatSuperscriptForSelect(sup: string): string {
  const clean = sup.trim();
  if (!clean) return '';
  if (/^[0-9+-]+$/.test(clean)) {
    return clean
      .split('')
      .map((ch) => UNICODE_SUP_MAP[ch] ?? ch)
      .join('');
  }
  return `^${clean}`;
}

function latexExprToSelectUnicode(expr: string): string {
  let out = expr;
  for (let pass = 0; pass < 3; pass++) {
    const next = out.replace(/\\d?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, '$1/$2');
    if (next === out) break;
    out = next;
  }
  for (let pass = 0; pass < 4; pass++) {
    const next = out
      .replace(
        /\\(?:text|textrm|textit|textbf|mathrm|mathbf|mathit|mathcal|mathbb|mathsf|operatorname|hat|bar|tilde|vec|dot|ddot|overline|underline)\s*\{([^{}]*)\}/g,
        '$1',
      )
      .replace(/\\(?:hat|bar|tilde|vec|dot|ddot)\s+([A-Za-z0-9\\]+)/g, '$1');
    if (next === out) break;
    out = next;
  }
  for (const [re, repl] of SELECT_LATEX_UNICODE) {
    out = out.replace(re, repl);
  }
  out = out.replace(/\\([A-Za-z]+)/g, '$1');
  out = out
    .replace(/_\s*\{([^{}]*)\}/g, (_m, s: string) => formatSubscriptForSelect(s))
    .replace(/_\s*([A-Za-z0-9]+)/g, (_m, s: string) => formatSubscriptForSelect(s))
    .replace(/\^\s*\{([^{}]*)\}/g, (_m, s: string) => formatSuperscriptForSelect(s))
    .replace(/\^\s*([A-Za-z0-9+-]+)/g, (_m, s: string) => formatSuperscriptForSelect(s))
    .replace(/[{}]/g, '');
  return out.replace(/\s+/g, ' ').trim();
}

/**
 * Convert a KaTeX-formatted physics label into clean Unicode symbols suitable for
 * native `<select>` `<option>` labels (e.g. `$\lambda$` -> `λ`, `$N_{\text{cut}}$` -> `N_cut`).
 */
export function formatLatexForSelectOption(input?: string | null): string {
  if (!input) return '';
  const segments = parseMathSegments(input);
  let out = '';
  for (const seg of segments) {
    if (seg.kind === 'text' || seg.kind === 'code') {
      out += seg.content;
    } else {
      const sym = latexExprToSelectUnicode(seg.content);
      if (sym) {
        out += sym;
      }
    }
  }
  return out
    .replace(/\s+/g, ' ')
    .replace(/\s+([,.;:?!)\]])/g, '$1')
    .replace(/([(\[])\s+/g, '$1')
    .trim();
}

/**
 * Format a complex-valued dataset label with its active projection (`|z|`, `arg`, `Re`, `Im`)
 * so Y-axis titles and chart legends share clean mathematical notation.
 */
export function formatComplexProjectionLabel(
  baseLabel: string,
  complexMode?: string | null,
): string {
  const clean = (baseLabel ?? '').trim() || 'z';
  const mode = (complexMode ?? '').trim().toLowerCase();
  const isSingleMathSpan =
    clean.startsWith('$') && clean.endsWith('$') && (clean.match(/\$/g) ?? []).length === 2;

  if (isSingleMathSpan) {
    const inner = clean.slice(1, -1).trim();
    if (mode === 'magnitude') return `$|${inner}|$`;
    if (mode === 'phase') return `$\\arg(${inner})$`;
    if (mode === 'real') return `$\\operatorname{Re}(${inner})$`;
    if (mode === 'imag') return `$\\operatorname{Im}(${inner})$`;
    return clean;
  }

  if (mode === 'magnitude') return `|${clean}|`;
  if (mode === 'phase') return `arg(${clean})`;
  if (mode === 'real') return `Re(${clean})`;
  if (mode === 'imag') return `Im(${clean})`;
  return clean;
}

type Rgb = [number, number, number];

// Strict cool analogous spectrum (deep indigo -> slate navy -> ocean teal -> cyan -> sky)
// so warm amber remains reserved exclusively for unconverged/warning borders and highlights.
const RAMP_STOPS: ReadonlyArray<readonly [number, Rgb]> = [
  [0.0, [23, 37, 84]],
  [0.25, [29, 68, 118]],
  [0.5, [32, 108, 138]],
  [0.75, [88, 178, 204]],
  [1.0, [154, 218, 238]],
];

function srgbToLinear(channel: number): number {
  const s = channel / 255;
  return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
}

export function relativeLuminance(rgb: Rgb): number {
  return (
    0.2126 * srgbToLinear(rgb[0]) +
    0.7152 * srgbToLinear(rgb[1]) +
    0.0722 * srgbToLinear(rgb[2])
  );
}

export function wcagContrastRatio(rgbA: Rgb, rgbB: Rgb): number {
  const lA = relativeLuminance(rgbA);
  const lB = relativeLuminance(rgbB);
  const hi = Math.max(lA, lB);
  const lo = Math.min(lA, lB);
  return (hi + 0.05) / (lo + 0.05);
}

const DARK_INK_RGB: Rgb = [15, 23, 42];
const LIGHT_INK_RGB: Rgb = [248, 250, 252];

export function heatmapCellStyle(t: number): { background: string; color: string; rgb: Rgb } {
  const clamped = Math.max(0, Math.min(1, Number.isFinite(t) ? t : 0.5));
  let rgb: Rgb = RAMP_STOPS[0][1];

  for (let i = 0; i < RAMP_STOPS.length - 1; i++) {
    const [t0, c0] = RAMP_STOPS[i];
    const [t1, c1] = RAMP_STOPS[i + 1];
    if (clamped >= t0 && clamped <= t1) {
      const f = t1 === t0 ? 0 : (clamped - t0) / (t1 - t0);
      rgb = [
        Math.round(c0[0] + (c1[0] - c0[0]) * f),
        Math.round(c0[1] + (c1[1] - c0[1]) * f),
        Math.round(c0[2] + (c1[2] - c0[2]) * f),
      ];
      break;
    }
  }

  let crDark = wcagContrastRatio(rgb, DARK_INK_RGB);
  let crLight = wcagContrastRatio(rgb, LIGHT_INK_RGB);
  if (Math.max(crDark, crLight) < 4.8) {
    if (crLight >= crDark) {
      rgb = [Math.round(rgb[0] * 0.8), Math.round(rgb[1] * 0.8), Math.round(rgb[2] * 0.8)];
    } else {
      rgb = [
        Math.min(255, Math.round(rgb[0] + (255 - rgb[0]) * 0.25)),
        Math.min(255, Math.round(rgb[1] + (255 - rgb[1]) * 0.25)),
        Math.min(255, Math.round(rgb[2] + (255 - rgb[2]) * 0.25)),
      ];
    }
    crDark = wcagContrastRatio(rgb, DARK_INK_RGB);
    crLight = wcagContrastRatio(rgb, LIGHT_INK_RGB);
  }

  const color = crDark >= crLight ? '#0f172a' : '#f8fafc';
  return {
    background: `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`,
    color,
    rgb,
  };
}

export const INLINE_QUOTE_MAX_TITLE_CHARS = 42;

export function formatInlineClaimQuote(
  claim: { id: string; title?: string | null },
  maxTitleChars = INLINE_QUOTE_MAX_TITLE_CHARS,
): string {
  const id = (claim.id ?? '').trim();
  const rawTitle = (claim.title ?? '').replace(/\s+/g, ' ').trim();
  const shortTitle =
    rawTitle && rawTitle !== id ? truncateMathAwareTitle(rawTitle, maxTitleChars) : '';
  return shortTitle ? `(${shortTitle} [${id}])` : `([${id}])`;
}

export function formatInlineSectionQuote(
  label: string,
  sectionIndex: number,
  maxLabelChars = INLINE_QUOTE_MAX_TITLE_CHARS,
): string {
  const rawLabel = (label ?? '').replace(/\s+/g, ' ').trim();
  const shortLabel = rawLabel ? truncateMathAwareTitle(rawLabel, maxLabelChars) : '';
  return shortLabel ? `(§${sectionIndex}: ${shortLabel})` : `(§${sectionIndex})`;
}

export function formatInlineEdgeQuote(
  sourceId: string,
  targetId: string,
  relationLabel?: string | null,
): string {
  const src = (sourceId ?? '').trim();
  const tgt = (targetId ?? '').trim();
  const rel = (relationLabel ?? '').replace(/\s+/g, ' ').trim();
  return rel ? `(${src} → ${tgt}, ${rel})` : `(${src} → ${tgt})`;
}
