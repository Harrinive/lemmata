const GENERIC_FIGURE_LABELS = new Set([
  'figure',
  'plot',
  'chart',
  'image',
  'attached plot',
  'claim figure',
]);

const MATH_OR_CODE_SPAN_RE = /(\$\$[\s\S]*?\$\$|\$(?:\\.|[^$\\])+\$|`[^`\n]+`)/g;

function stripExtension(name: string): string {
  const dot = name.lastIndexOf('.');
  return dot > 0 ? name.slice(0, dot) : name;
}

function baseName(raw: string): string {
  const parts = raw.replace(/\\/g, '/').split('/');
  return parts[parts.length - 1] ?? raw;
}

const LITERAL_CRLF_RE = /(?<!\\)\\r\\n/g;
const LITERAL_LF_RE =
  /(?<!\\)\\n(?!(?:u|abla|eq|e|eg|ot|ewline|less|gtr|mid|parallel|ormalsize|oindent|atural|subset|supset|subseteq|supseteq|sim|cong|approx|vdash|models|i|otag|umber|onumber|orm|ewcommand|ewenvironment|ewtheorem|ode)\b)/g;
const LITERAL_TAB_RE = /(?<!\\)\\t(?![A-Za-z])/g;

function unescapeProsePiece(piece: string): string {
  if (!piece.includes('\\')) return piece;
  return piece
    .replace(LITERAL_CRLF_RE, ' ')
    .replace(LITERAL_LF_RE, ' ')
    .replace(LITERAL_TAB_RE, ' ');
}

function normalizeCaptionText(raw: string): string {
  let out = '';
  let last = 0;
  MATH_OR_CODE_SPAN_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = MATH_OR_CODE_SPAN_RE.exec(raw)) !== null) {
    if (match.index > last) {
      out += unescapeProsePiece(raw.slice(last, match.index));
    }
    out += match[0];
    last = match.index + match[0].length;
  }
  if (last < raw.length) {
    out += unescapeProsePiece(raw.slice(last));
  }
  return out
    .replace(/[\r\n\t]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function resolveFigureCaption(
  caption?: string | null,
  filename?: string | null,
  path?: string | null,
): string | undefined {
  if (!caption) return undefined;
  const cleaned = normalizeCaptionText(caption);
  if (!cleaned) return undefined;
  const low = cleaned.toLowerCase();
  if (GENERIC_FIGURE_LABELS.has(low)) return undefined;

  for (const candidate of [filename, path]) {
    const trimmed = (candidate ?? '').trim();
    if (!trimmed) continue;
    const norm = trimmed.replace(/\\/g, '/');
    const base = baseName(norm);
    const stem = stripExtension(base);
    if (low === norm.toLowerCase() || low === base.toLowerCase() || low === stem.toLowerCase()) {
      return undefined;
    }
  }
  return cleaned;
}
