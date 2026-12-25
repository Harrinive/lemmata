import { useEffect, useState, type ReactNode } from 'react';

import { openFigureFile } from '../transport';
import type { WorkbenchTransport } from '../types';
import { MathText, stripLatexToAccessibleText } from './MathText';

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

          {notesContent && (
            <section className="wb-expanded-slide-notes-section">
              <h3 className="wb-section-title">{notesHeading}</h3>
              <div className="wb-expanded-slide-notes-content">{notesContent}</div>
            </section>
          )}
        </div>

        {actions && <div className="wb-expanded-slide-actions">{actions}</div>}
      </aside>
    </div>
  );
}
