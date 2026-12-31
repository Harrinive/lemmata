const PROTECTED_SPAN_RE =
  /```[\s\S]*?```|``[^`\n]+``|`[^`\n]+`|\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+(?<!\\)\$/g;

const LITERAL_CRLF_RE = /(?<!\\)\\r\\n/g;
const LITERAL_LF_RE =
  /(?<!\\)\\n(?!(?:u|abla|eq|e|eg|ot|ewline|less|gtr|mid|parallel|ormalsize|oindent|atural|subset|supset|subseteq|supseteq|sim|cong|approx|vdash|models|i|otag|umber|onumber|orm|ewcommand|ewenvironment|ewtheorem|ode)\b)/g;
const LITERAL_TAB_RE = /(?<!\\)\\t(?![A-Za-z])/g;

function unescapeProseChunk(chunk: string): string {
  if (!chunk.includes('\\')) return chunk;
  return chunk
    .replace(LITERAL_CRLF_RE, '\n')
    .replace(LITERAL_LF_RE, '\n')
    .replace(LITERAL_TAB_RE, ' ');
}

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
