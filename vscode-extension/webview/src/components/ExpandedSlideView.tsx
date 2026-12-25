import { useEffect, useState, type ReactNode } from 'react';

import { openFigureFile } from '../transport';
import type { WorkbenchTransport } from '../types';
import { MathText, normalizeProseEscapes, stripLatexToAccessibleText } from './MathText';

function normalizeTextForDedupe(raw: string): string {
  return stripLatexToAccessibleText(normalizeProseEscapes(raw))
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .replace(/[.,;:!?…]+$/g, '')
    .trim();
}

function splitFirstSentenceBoundary(text: string): { first: string; rest: string } | null {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (!clean) return null;
  let inMath = false;
  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i];
    if (ch === '\\') {
      i += 1;
      continue;
    }
    if (ch === '$') {
      inMath = !inMath;
      continue;
    }
    if (inMath) continue;
    if (ch === '.' || ch === '?' || ch === '!') {
      const prev = clean[i - 1] ?? '';
      const next = clean[i + 1];
      if (ch === '.' && /\d/.test(prev) && next && /\d/.test(next)) continue;
      const tail = clean.slice(Math.max(0, i - 6), i + 1).toLowerCase();
      if (
        ch === '.' &&
        /(?:\bvs\.|\be\.g\.|\bi\.e\.|\bfig\.|\beq\.|\bref\.|\bet al\.|\bcf\.|\bapprox\.)$/.test(
          tail,
        )
      ) {
        continue;
      }
      if (!next || /\s/.test(next)) {
        return {
          first: clean.slice(0, i + 1).trim(),
          rest: clean.slice(i + 1).trim(),
        };
      }
    }
  }
  return { first: clean, rest: '' };
}

/**
 * Strip a leading paragraph (or leading sentence) from Speaker Notes `statement`
 * when it verbatim duplicates the slide `punchline` shown directly above it.
 * Returns `""` when the statement has only one paragraph identical to `punchline`.
 */
export function deduplicateStatementForNotes(statement: string, punchline?: string | null): string {
  const normalizedStmt = normalizeProseEscapes(statement ?? '').trim();
  if (!normalizedStmt) return '';
  const normalizedPunch = normalizeProseEscapes(punchline ?? '').trim();
  if (!normalizedPunch) return normalizedStmt;

  const normPunch = normalizeTextForDedupe(normalizedPunch);
  if (!normPunch) return normalizedStmt;

  const blocks = normalizedStmt
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean);
  if (blocks.length === 0) return '';

  const firstBlock = blocks[0];
  const restBlocks = blocks.slice(1);
  const normFirst = normalizeTextForDedupe(firstBlock);

  if (normFirst === normPunch) {
    return restBlocks.join('\n\n');
  }

  // Handle punchline covering the first two short paragraphs verbatim.
  if (
    restBlocks.length > 0 &&
    normalizeTextForDedupe(`${firstBlock} ${restBlocks[0]}`) === normPunch
  ) {
    return restBlocks.slice(1).join('\n\n');
  }

  // Handle single-paragraph multi-sentence statements where punchline is the opening sentence(s).
  const flatFirst = firstBlock.replace(/\s+/g, ' ').trim();
  const flatPunch = normalizedPunch.replace(/\s+/g, ' ').trim();
  if (flatFirst.startsWith(flatPunch)) {
    const trailing = flatFirst.slice(flatPunch.length);
    if (!trailing || /^[\s.,;:!?]/.test(trailing)) {
      const rem = trailing.replace(/^[\s]+/, '').trim();
      return [rem, ...restBlocks].filter(Boolean).join('\n\n');
    }
  }

  const split = splitFirstSentenceBoundary(firstBlock);
  if (split && split.first && normalizeTextForDedupe(split.first) === normPunch) {
    return [split.rest, ...restBlocks].filter(Boolean).join('\n\n');
  }

  return normalizedStmt;
}

export interface ExpandedSlideViewProps {
  src: string;
  alt?: string;
  figurePath?: string;
  figureFilename?: string;
  eyebrow?: string;
  title: string;
  badges?: ReactNode;
  punchline?: string;
  notesHeading?: string;
  notesContent?: ReactNode;
  actions?: ReactNode;
  transport: WorkbenchTransport;
  onClose: () => void;
}

/**
 * Wide, fully lit side-by-side Expanded Slide / Expanded Figure overlay shared by
 * Knowledge Map and Compute Matrix.
 * - Solid lit surface (`var(--bg-0)` / `var(--bg-1)`), zero dark text-dimming overlay.
 * - Left (~62%): large full-resolution figure on a clean figure mat with fit/100% zoom toggle
 *   and split/new-window file controls.
 * - Right (~38%): crisp un-dimmed title, badges, punchline, speaker notes / study context,
 *   and compact action buttons.
 */
export function ExpandedSlideView({
  src,
  alt,
  figurePath,
  figureFilename,
  eyebrow,
  title,
  badges,
  punchline,
  notesHeading = 'Speaker Notes',
  notesContent,
  actions,
  transport,
  onClose,
}: ExpandedSlideViewProps) {
  const [zoomedActual, setZoomedActual] = useState(false);

  useEffect(() => {
    setZoomedActual(false);
  }, [src]);

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        ev.preventDefault();
        ev.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [onClose]);

  const accessibleTitle = stripLatexToAccessibleText(title);
  const effectiveNotesContent =
    typeof notesContent === 'string'
      ? deduplicateStatementForNotes(notesContent, punchline) || null
      : notesContent;

  return (
    <div
      className="wb-expanded-slide"
      role="dialog"
      aria-modal="true"
      aria-label={`Expanded slide: ${accessibleTitle}`}
      data-testid="expanded-slide-view"
    >
      <div className="wb-expanded-slide-figure-pane">
        <div className="wb-expanded-slide-figure-bar">
          <div className="wb-expanded-slide-figure-meta">
            {figureFilename && (
              <span className="wb-expanded-slide-filename wb-num wb-truncate" title={figurePath || figureFilename}>
                {figureFilename}
              </span>
            )}
          </div>
          <div className="wb-expanded-slide-figure-controls">
            <button
              type="button"
              className={`wb-btn wb-btn-subtle wb-btn-compact ${zoomedActual ? 'is-active' : ''}`}
              aria-pressed={zoomedActual}
              onClick={() => setZoomedActual((v) => !v)}
            >
              {zoomedActual ? 'Fit' : '100%'}
            </button>
            {figurePath && (
              <>
                <button
                  type="button"
                  className="wb-btn wb-btn-subtle wb-btn-compact"
                  onClick={(ev) => openFigureFile(transport, figurePath, 'split', ev.currentTarget)}
                >
                  Open split
                </button>
                <button
                  type="button"
                  className="wb-btn wb-btn-subtle wb-btn-compact"
                  onClick={(ev) => openFigureFile(transport, figurePath, 'window', ev.currentTarget)}
                >
                  New window
                </button>
              </>
            )}
          </div>
        </div>

        <div className={`wb-expanded-slide-stage ${zoomedActual ? 'is-actual-size' : ''}`}>
          <div className="wb-expanded-slide-mat">
            <img
              src={src}
              alt={alt || accessibleTitle}
              className={`wb-expanded-slide-img ${zoomedActual ? 'is-actual-size' : ''}`}
              onClick={() => setZoomedActual((v) => !v)}
            />
          </div>
        </div>
      </div>

      <aside className="wb-expanded-slide-notes-pane" aria-label={notesHeading}>
        <div className="wb-expanded-slide-notes-head">
          <div className="wb-expanded-slide-badges">{badges}</div>
          <button
            type="button"
            className="wb-btn wb-btn-subtle wb-btn-compact"
            aria-label="Close expanded view"
            onClick={onClose}
          >
            Close
          </button>
        </div>

        <div className="wb-expanded-slide-notes-body">
          {eyebrow && <div className="wb-expanded-slide-eyebrow">{eyebrow}</div>}
          <h2 className="wb-expanded-slide-title">
            <MathText text={title} />
          </h2>

          {punchline && (
            <div className="wb-expanded-slide-punchline">
              <MathText text={punchline} />
            </div>
          )}

          {effectiveNotesContent && (
            <section className="wb-expanded-slide-notes-section">
              <h3 className="wb-section-title">{notesHeading}</h3>
              <div className="wb-expanded-slide-notes-content">{effectiveNotesContent}</div>
            </section>
          )}
        </div>

        {actions && <div className="wb-expanded-slide-actions">{actions}</div>}
      </aside>
    </div>
  );
}
