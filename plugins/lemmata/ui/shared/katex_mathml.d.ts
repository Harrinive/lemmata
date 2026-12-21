export interface KatexMathmlOptions {
  output?: 'mathml' | 'html' | 'htmlAndMathml';
  displayMode?: boolean;
  throwOnError?: boolean;
  strict?: boolean | string;
}

export function renderToString(tex: string, options?: KatexMathmlOptions): string;

declare const katexMathml: {
  renderToString: typeof renderToString;
};

export default katexMathml;
