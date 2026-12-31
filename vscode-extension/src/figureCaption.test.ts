import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { resolveClaimFigureCaption, resolveFigureCaption } from '../webview/src/figureCaption';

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

  it('normalizes escaped newlines while protecting LaTeX delimiters and escaped dollars', () => {
    const caption = resolveFigureCaption(
      'X-axis: grid size.\\nY-axis: step time (ms) with \\(\\nexists\\) blow-up at \\$5 budget.',
      'fig_scaling.png',
      'runs/fig_scaling.png',
    );
    assert.equal(
      caption,
      'X-axis: grid size. Y-axis: step time (ms) with \\(\\nexists\\) blow-up at \\$5 budget.',
    );
  });
});

describe('resolveClaimFigureCaption', () => {
  it('does not bleed a later PNG artifact label onto an uncaptioned TeX preview', () => {
    const caption = resolveClaimFigureCaption(
      '.lemmata/rendered_figures/schematic.png',
      'schematic.tex',
      [{ path: '.lemmata/rendered_figures/schematic.png', source_path: 'figs/schematic.tex', name: 'schematic.tex' }],
      [
        { target: 'figs/schematic.tex', human_label: null },
        { target: 'runs/second.png', human_label: 'Second PNG caption: drive power vs error (%).' },
      ],
    );
    assert.equal(caption, undefined);
  });

  it('refreshes live preview captions and clears them when removed on the live node', () => {
    const updated = resolveClaimFigureCaption(
      'runs/fig_a.png',
      'fig_a.png',
      [{ path: 'runs/fig_a.png', name: 'fig_a.png', caption: 'Updated live caption.' }],
      [{ target: 'runs/fig_a.png', human_label: 'Updated live caption.' }],
      'Stale click-time caption.',
    );
    assert.equal(updated, 'Updated live caption.');

    const cleared = resolveClaimFigureCaption(
      'runs/fig_a.png',
      'fig_a.png',
      [{ path: 'runs/fig_a.png', name: 'fig_a.png' }],
      [{ target: 'runs/fig_a.png', human_label: null }],
      'Stale click-time caption.',
    );
    assert.equal(cleared, undefined);
  });
});
