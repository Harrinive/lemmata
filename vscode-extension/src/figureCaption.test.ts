import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { resolveFigureCaption } from '../webview/src/figureCaption';

describe('resolveFigureCaption', () => {
  it('returns sanitized explanatory captions with math intact', () => {
    const caption = resolveFigureCaption(
      '  Y-axis: mean memory magnitude $|\\tanh(0.01 r)|$ across living pairs; 24x24 flat grid, 12 seeds.  ',
      'fig_f08_memory.png',
      'runs/fig_f08_memory.png',
    );
    assert.equal(
      caption,
      'Y-axis: mean memory magnitude $|\\tanh(0.01 r)|$ across living pairs; 24x24 flat grid, 12 seeds.',
    );
  });

  it('drops empty, generic, or filename-only labels', () => {
    assert.equal(resolveFigureCaption('', 'fig_a.png', 'runs/fig_a.png'), undefined);
    assert.equal(resolveFigureCaption('   ', 'fig_a.png', 'runs/fig_a.png'), undefined);
    assert.equal(resolveFigureCaption('fig_a.png', 'fig_a.png', 'runs/fig_a.png'), undefined);
    assert.equal(resolveFigureCaption('fig_a', 'fig_a.png', 'runs/fig_a.png'), undefined);
    assert.equal(resolveFigureCaption('runs/fig_a.png', 'fig_a.png', 'runs/fig_a.png'), undefined);
    assert.equal(resolveFigureCaption('Attached plot', 'fig_a.png', 'runs/fig_a.png'), undefined);
    assert.equal(resolveFigureCaption('Figure', 'fig_a.png', 'runs/fig_a.png'), undefined);
  });

  it('normalizes escaped newlines into single-line readable prose', () => {
    const caption = resolveFigureCaption(
      'X-axis: grid size.\\nY-axis: step time (ms) across 8 seeds.',
      'fig_scaling.png',
      'runs/fig_scaling.png',
    );
    assert.equal(caption, 'X-axis: grid size. Y-axis: step time (ms) across 8 seeds.');
  });
});
