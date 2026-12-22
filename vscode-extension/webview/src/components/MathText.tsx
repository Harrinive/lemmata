import katex from 'katex';
import { memo, useMemo } from 'react';

export interface MathSegment {
  kind: 'text' | 'code' | 'inline' | 'display';
  content: string;
}

const MATH_CONTENT_HINT_RE = /[\\_^={}|<>+\-*/~≈≠≤≥±×·∈∀∃∞∂∇α-ωΑ-Ω]/;
const CURRENCY_SPAN_RE =
  /^\d[\d,.]*\s+(?:and|or|to|per|vs|for|in|at|of|with|is|was|are|were|from|by)\b/i;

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
  const text = input ?? '';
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
          return <span key={item.key}>{item.content}</span>;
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
