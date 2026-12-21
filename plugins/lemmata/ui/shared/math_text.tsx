import type { CSSProperties } from 'react';
import { renderToString } from './katex_mathml.js';

export interface MathSegment {
  kind: 'text' | 'code' | 'inline' | 'display';
  value: string;
}

const HAS_LATEX_SYNTAX_RE = /[\\^_{}=<>+\-*/|~≈≠≤≥±×·∈∀∃∞∂∇α-ωΑ-Ω]/;
const CURRENCY_SPAN_RE =
  /^\d[\d,.]*\s+(?:and|or|to|per|vs|for|in|at|of|with|is|was|are|were|from|by)\b/i;

function isWhitespace(ch: string | undefined): boolean {
  return ch === ' ' || ch === '\t' || ch === '\n' || ch === '\r';
}

function isDigit(ch: string | undefined): boolean {
  return ch !== undefined && ch >= '0' && ch <= '9';
}

function findUnescapedDelimiter(input: string, start: number, delim: string): number {
  let idx = start;
  while (idx <= input.length - delim.length) {
    if (input[idx] === '\\') {
      if (delim.startsWith('\\') && input.startsWith(delim, idx)) {
        return idx;
      }
      idx += 2;
      continue;
    }
    if (input.startsWith(delim, idx)) {
      return idx;
    }
    idx += 1;
  }
  return -1;
}

function findInlineDollarEnd(input: string, openIdx: number): number {
  let idx = openIdx + 1;
  while (idx < input.length) {
    const ch = input[idx];
    if (ch === '\\') {
      idx += 2;
      continue;
    }
    if (ch === '\n' && input[idx + 1] === '\n') {
      return -1;
    }
    if (ch === '$') {
      if (input[idx + 1] === '$') {
        return -1;
      }
      const inner = input.slice(openIdx + 1, idx);
      const trimmed = inner.trim();
      if (!trimmed) {
        return -1;
      }
      if (CURRENCY_SPAN_RE.test(trimmed)) {
        return -1;
      }
      const hasEdgeSpace = isWhitespace(inner[0]) || isWhitespace(inner[inner.length - 1]);
      const hasMathHint = HAS_LATEX_SYNTAX_RE.test(trimmed);
      if (hasEdgeSpace && !hasMathHint) {
        return -1;
      }
      const nextCh = input[idx + 1];
      if (isDigit(nextCh) && (isDigit(trimmed[0]) || !hasMathHint)) {
        return -1;
      }
      return idx;
    }
    idx += 1;
  }
  return -1;
}

function findInlineCodeEnd(input: string, openIdx: number, tickRun: number): number {
  let idx = openIdx + tickRun;
  while (idx <= input.length - tickRun) {
    if (input[idx] === '\n') {
      return -1;
    }
    if (input[idx] === '`') {
      let closeRun = 0;
      while (idx + closeRun < input.length && input[idx + closeRun] === '`') {
        closeRun += 1;
      }
      if (closeRun === tickRun) {
        return idx;
      }
      idx += closeRun;
      continue;
    }
    idx += 1;
  }
  return -1;
}

/**
 * Tokenize prose containing `$...$`, `$$...$$`, `\(...\)`, `\[...\]`, and inline
 * Markdown `` `code` `` spans outside math mode while preserving escaped `\$`, `` \` ``,
 * and bare currency.
 */
export function tokenizeMathText(input: string): MathSegment[] {
  const segments: MathSegment[] = [];
  let textBuf = '';
  let i = 0;

  const flushText = () => {
    if (textBuf) {
      segments.push({ kind: 'text', value: textBuf });
      textBuf = '';
    }
  };

  while (i < input.length) {
    const ch = input[i];

    if (ch === '\\' && input[i + 1] === '$') {
      textBuf += '$';
      i += 2;
      continue;
    }

    if (ch === '\\' && input[i + 1] === '`') {
      textBuf += '`';
      i += 2;
      continue;
    }

    if (ch === '\\' && input[i + 1] === '[') {
      const end = findUnescapedDelimiter(input, i + 2, '\\]');
      if (end !== -1) {
        const expr = input.slice(i + 2, end).trim();
        if (expr) {
          flushText();
          segments.push({ kind: 'display', value: expr });
          i = end + 2;
          continue;
        }
      }
    }

    if (ch === '\\' && input[i + 1] === '(') {
      const end = findUnescapedDelimiter(input, i + 2, '\\)');
      if (end !== -1) {
        const expr = input.slice(i + 2, end).trim();
        if (expr) {
          flushText();
          segments.push({ kind: 'inline', value: expr });
          i = end + 2;
          continue;
        }
      }
    }

    if (ch === '$' && input[i + 1] === '$') {
      const end = findUnescapedDelimiter(input, i + 2, '$$');
      if (end !== -1) {
        const expr = input.slice(i + 2, end).trim();
        if (expr) {
          flushText();
          segments.push({ kind: 'display', value: expr });
          i = end + 2;
          continue;
        }
      }
      textBuf += '$$';
      i += 2;
      continue;
    }

    if (ch === '$') {
      const end = findInlineDollarEnd(input, i);
      if (end !== -1) {
        const expr = input.slice(i + 1, end).trim();
        if (expr) {
          flushText();
          segments.push({ kind: 'inline', value: expr });
          i = end + 1;
          continue;
        }
      }
      textBuf += '$';
      i += 1;
      continue;
    }

    if (ch === '`') {
      let tickRun = 0;
      while (i + tickRun < input.length && input[i + tickRun] === '`') {
        tickRun += 1;
      }
      if (tickRun === 1 || tickRun === 2) {
        const closeIdx = findInlineCodeEnd(input, i, tickRun);
        if (closeIdx !== -1) {
          const rawInner = input.slice(i + tickRun, closeIdx);
          if (rawInner.trim()) {
            flushText();
            const codeValue =
              rawInner.length >= 2 && rawInner.startsWith(' ') && rawInner.endsWith(' ')
                ? rawInner.slice(1, -1)
                : rawInner;
            segments.push({ kind: 'code', value: codeValue });
            i = closeIdx + tickRun;
            continue;
          }
        }
      }
      textBuf += input.slice(i, i + tickRun);
      i += tickRun;
      continue;
    }

    textBuf += ch;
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
  // Unwrap fractions `\frac{a}{b}` -> `a / b`
  for (let pass = 0; pass < 3; pass++) {
    const next = out.replace(/\\d?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, '$1 / $2');
    if (next === out) break;
    out = next;
  }
  // Unwrap text/font/accent wrappers (`\text{...}`, `\hat{n}`, `\mathrm{...}`, etc.)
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
  // Remaining unknown LaTeX commands `\foo` -> `foo`
  out = out.replace(/\\([A-Za-z]+)/g, ' $1 ');
  // Clean subscripts & superscripts without introducing snake_case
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
 * Convert prose + LaTeX math (`$...$`, `$$...$$`, `\(...\)`, `\[...\]`) into clean
 * screen-reader text for accessible button labels (`aria-label`) across any physics domain.
 */
export function stripLatexToAccessibleText(input?: string | null): string {
  if (!input) return '';
  const segments = tokenizeMathText(input);
  let out = '';
  for (const seg of segments) {
    if (seg.kind === 'text' || seg.kind === 'code') {
      out += seg.value;
    } else {
      const spoken = latexExprToAccessibleText(seg.value);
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

function liftMathmlAccents(html: string): string {
  // Lift MathML `<mover accent="true">` accent glyphs cleanly above base letters so
  // Chromium fallback MathML metrics never collide `\hat{n}`, `\hat{\varphi}`, `\bar{n}`, etc.
  return html.replace(
    /(<mover\s+accent="true">(?:(?!<\/mover>)[\s\S])*?)(<mo\b[^>]*>)([^<]+)(<\/mo><\/mover>)/g,
    (_m, head: string, moOpen: string, glyph: string, tail: string) => {
      const cleanGlyph = glyph === '^' ? '\u02c6' : glyph;
      const liftedOpen = moOpen.includes('style=')
        ? moOpen
        : moOpen.replace(/>$/, ' style="transform:translateY(-0.22em)">');
      return `${head}${liftedOpen}${cleanGlyph}${tail}`;
    },
  );
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function renderKatexMathml(expr: string, displayMode: boolean): string {
  try {
    const raw = renderToString(expr, {
      output: 'mathml',
      displayMode,
      throwOnError: false,
      strict: 'ignore',
    });
    return liftMathmlAccents(raw);
  } catch {
    return escapeHtml(expr);
  }
}

export interface MathTextProps {
  text?: string | null;
  className?: string;
  style?: CSSProperties;
}

const TRAILING_PUNCT_RE = /^([),.;:!?\]}\u201d\u2019]+)/;
const LEADING_OPEN_RE = /([(\[{\u201c\u2018]+)$/;

const INLINE_CODE_STYLE: CSSProperties = {
  fontFamily: 'var(--font-mono, ui-monospace, "SF Mono", "JetBrains Mono", Menlo, monospace)',
  fontSize: '0.9em',
  padding: '0.08em 0.34em',
  borderRadius: 'var(--r-sm, 4px)',
  background: 'var(--bg-2)',
  border: '1px solid var(--line)',
  color: 'var(--fg-1)',
  overflowWrap: 'anywhere',
};

/**
 * CSP-safe offline LaTeX renderer for Acpira sandboxed iframes
 * (`default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:`).
 * Binds immediate leading openers and trailing punctuation onto inline math spans so
 * closing parentheses `)` never orphan onto their own line.
 */
export function MathText({ text, className, style }: MathTextProps) {
  if (!text) return null;
  const segments = tokenizeMathText(text).map((s) => ({ ...s }));
  const leads = new Array<string>(segments.length).fill('');
  const trails = new Array<string>(segments.length).fill('');

  for (let idx = 0; idx < segments.length; idx++) {
    if (segments[idx].kind !== 'inline') continue;
    if (idx + 1 < segments.length && segments[idx + 1].kind === 'text') {
      const mTrail = TRAILING_PUNCT_RE.exec(segments[idx + 1].value);
      if (mTrail) {
        trails[idx] = mTrail[1];
        segments[idx + 1].value = segments[idx + 1].value.slice(mTrail[1].length);
      }
    }
    if (idx - 1 >= 0 && segments[idx - 1].kind === 'text') {
      const mLead = LEADING_OPEN_RE.exec(segments[idx - 1].value);
      if (mLead) {
        leads[idx] = mLead[1];
        segments[idx - 1].value = segments[idx - 1].value.slice(
          0,
          segments[idx - 1].value.length - mLead[1].length,
        );
      }
    }
  }

  return (
    <span className={className} style={style}>
      {segments.map((seg, idx) => {
        if (seg.kind === 'text') {
          if (!seg.value) return null;
          return <span key={idx}>{seg.value}</span>;
        }
        if (seg.kind === 'code') {
          return (
            <code key={idx} className="wb-inline-code" style={INLINE_CODE_STYLE}>
              {seg.value}
            </code>
          );
        }
        const isDisplay = seg.kind === 'display';
        const html = renderKatexMathml(seg.value, isDisplay);
        if (isDisplay) {
          return (
            <span
              key={idx}
              data-math-rendered="true"
              data-math-display="block"
              tabIndex={0}
              role="region"
              aria-label={stripLatexToAccessibleText(seg.value) || 'Equation'}
              style={{
                display: 'block',
                margin: '6px 0',
                maxWidth: '100%',
                overflowX: 'auto',
                overflowY: 'hidden',
                fontSize: '0.92em',
                lineHeight: 1.4,
              }}
              dangerouslySetInnerHTML={{ __html: html }}
            />
          );
        }
        const mathSpan = (
          <span
            data-math-rendered="true"
            data-math-display="inline"
            style={{
              display: 'inline',
              verticalAlign: 'baseline',
            }}
            dangerouslySetInnerHTML={{ __html: html }}
          />
        );
        if (leads[idx] || trails[idx]) {
          return (
            <span key={idx} style={{ whiteSpace: 'nowrap' }}>
              {leads[idx]}
              {mathSpan}
              {trails[idx]}
            </span>
          );
        }
        return (
          <span
            key={idx}
            data-math-rendered="true"
            data-math-display="inline"
            style={{
              display: 'inline',
              verticalAlign: 'baseline',
            }}
            dangerouslySetInnerHTML={{ __html: html }}
          />
        );
      })}
    </span>
  );
}
