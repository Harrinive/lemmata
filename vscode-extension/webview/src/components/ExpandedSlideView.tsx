import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import { resolveFigureCaption } from '../figureCaption';
import { usePresenceTransition } from '../hooks/usePresenceTransition';
import { openFigureFile } from '../transport';
import type { WorkbenchTransport } from '../types';
import { MathText, normalizeProseEscapes, stripLatexToAccessibleText } from './MathText';

const EXPANDED_SLIDE_EXIT_MS = 155;

const LOWERCASE_WORDS = new Set(['vs', 'of', 'in', 'at', 'to', 'for', 'and', 'or', 'on', 'by', 'with', 'from']);
const UPPERCASE_WORDS = new Set(['ed', 'qec', 'snr', 'hdf5', 'iq', 'rf', 'dc', 'ac', 'fft', '2d', '3d', '1d']);

function formatFigureWord(word: string, index: number): string {
  const unitMatch = /^(\d+(?:\.\d+)?)(ghz|mhz|khz|hz|ns|us|ms|mk)$/i.exec(word);
  if (unitMatch) {
    const unitMap: Record<string, string> = {
      ghz: 'GHz',
      mhz: 'MHz',
      khz: 'kHz',
      hz: 'Hz',
      ns: 'ns',
      us: 'µs',
      ms: 'ms',
      mk: 'mK',
    };
    return `${unitMatch[1]} ${unitMap[unitMatch[2].toLowerCase()] ?? unitMatch[2]}`;
  }
  const low = word.toLowerCase();
  if (UPPERCASE_WORDS.has(low)) return low.toUpperCase();
  if (index > 0 && LOWERCASE_WORDS.has(low)) return low;
  return low.charAt(0).toUpperCase() + low.slice(1);
}

function humanizeFigureFilename(filename: string): string {
  const stem = filename
    .trim()
    .replace(/\.(?:png|svg|jpe?g|webp|pdf)$/i, '')
    .trim();
  if (!stem) return '';
  const figMatch = /^fig(?:ure)?[_\s-]*(\d+[a-z]?)[_\s-]+(.+)$/i.exec(stem);
  const prefix = figMatch ? `Fig. ${figMatch[1].toUpperCase()}` : '';
  const body = figMatch ? figMatch[2] : stem;
  const words = body
    .split(/[_\s-]+/)
    .filter(Boolean)
    .map((w, idx) => formatFigureWord(w, idx))
    .join(' ');
  if (prefix && words) return `${prefix} · ${words}`;
  return prefix || words || stem;
}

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

const ATX_HEADING_LINE_RE = /^[ \t]{0,3}(#{1,6})[ \t]+(.*)$/;

function extractAtxHeadingText(rawLine: string): string | null {
  const m = ATX_HEADING_LINE_RE.exec(rawLine);
  if (!m) return null;
  const text = m[2].replace(/(?:^|[ \t]+)#+[ \t]*$/, '').trim();
  return text || null;
}

function startsWithAtxHeading(block: string): boolean {
  const firstLine = block
    .split('\n')
    .map((l) => l.trim())
    .find(Boolean);
  return firstLine !== undefined && extractAtxHeadingText(firstLine) !== null;
}

/**
 * Strip a leading paragraph (or leading sentence) from the notes `statement`
 * when it verbatim duplicates the slide `punchline` shown directly above it.
 * Leading ATX headings above a duplicated opening paragraph are preserved only
 * when non-heading prose remains directly beneath them; returns `""` when nothing
 * distinct remains.
 */
export function deduplicateStatementForNotes(statement: string, punchline?: string | null): string {
  const normalizedStmt = normalizeProseEscapes(statement ?? '').trim();
  if (!normalizedStmt) return '';
  const normalizedPunch = normalizeProseEscapes(punchline ?? '').trim();
  if (!normalizedPunch) return normalizedStmt;

  const normPunch = normalizeTextForDedupe(normalizedPunch);
  if (!normPunch) return normalizedStmt;

  const rawBlocks = normalizedStmt
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean);
  if (rawBlocks.length === 0) return '';

  // Peel off leading ATX heading lines so statements starting with e.g. `### Overview`
  // still deduplicate their opening prose paragraph cleanly.
  const leadingHeadings: string[] = [];
  const proseBlocks: string[] = [];
  let peeling = true;
  for (const block of rawBlocks) {
    if (!peeling) {
      proseBlocks.push(block);
      continue;
    }
    const lines = block.split('\n');
    let idx = 0;
    while (idx < lines.length) {
      const trimmed = lines[idx].trim();
      if (!trimmed) {
        idx += 1;
        continue;
      }
      if (extractAtxHeadingText(trimmed) !== null) {
        leadingHeadings.push(trimmed);
        idx += 1;
        continue;
      }
      break;
    }
    const remaining = lines.slice(idx).join('\n').trim();
    if (remaining) {
      peeling = false;
      proseBlocks.push(remaining);
    }
  }

  if (proseBlocks.length === 0) {
    if (leadingHeadings.length === 1) {
      const headingText = extractAtxHeadingText(leadingHeadings[0]) ?? '';
      if (normalizeTextForDedupe(headingText) === normPunch) {
        return '';
      }
    }
    return normalizedStmt;
  }

  const firstBlock = proseBlocks[0];
  const restBlocks = proseBlocks.slice(1);
  const normFirst = normalizeTextForDedupe(firstBlock);

  const finalize = (afterBlocks: string[], firstConsumed: boolean): string => {
    if (afterBlocks.length === 0) return '';
    if (leadingHeadings.length === 0) return afterBlocks.join('\n\n');
    if (firstConsumed && startsWithAtxHeading(afterBlocks[0])) {
      return afterBlocks.join('\n\n');
    }
    return [...leadingHeadings, ...afterBlocks].join('\n\n');
  };

  if (normFirst === normPunch) {
    return finalize(restBlocks, true);
  }

  // Handle punchline covering the first two short paragraphs verbatim.
  if (
    restBlocks.length > 0 &&
    !startsWithAtxHeading(restBlocks[0]) &&
    normalizeTextForDedupe(`${firstBlock} ${restBlocks[0]}`) === normPunch
  ) {
    return finalize(restBlocks.slice(1), true);
  }

  // Handle single-paragraph multi-sentence statements where punchline is the opening sentence(s).
  const flatFirst = firstBlock.replace(/\s+/g, ' ').trim();
  const flatPunch = normalizedPunch.replace(/\s+/g, ' ').trim();
  if (flatFirst.startsWith(flatPunch)) {
    const trailing = flatFirst.slice(flatPunch.length);
    if (!trailing || /^[\s.,;:!?]/.test(trailing)) {
      const rem = trailing.replace(/^[\s]+/, '').trim();
      return finalize([rem, ...restBlocks].filter(Boolean), !rem);
    }
  }

  const split = splitFirstSentenceBoundary(firstBlock);
  if (split && split.first && normalizeTextForDedupe(split.first) === normPunch) {
    return finalize([split.rest, ...restBlocks].filter(Boolean), !split.rest);
  }

  return normalizedStmt;
}

export interface ExpandedSlideViewProps {
  /** Optional controlled open state; when omitted, mounts open and runs animated internal close before calling onClose. */
  open?: boolean;
  src: string;
  alt?: string;
  figurePath?: string;
  figureFilename?: string;
  figureCaption?: string;
  eyebrow?: string;
  title: string;
  badges?: ReactNode;
  crosscheckBar?: ReactNode;
  punchline?: string;
  notesHeading?: string;
  notesContent?: ReactNode;
  actions?: ReactNode;
  transport: WorkbenchTransport;
  onClose: () => void;
  /** Optional callback invoked after the exit transition finishes. */
  onExited?: () => void;
}

/**
 * Side-by-side Expanded Slide / Expanded Figure modal shared by
 * Knowledge Map and Compute Matrix.
 * - Clean native VS Code modal frame (`6px` radius, crisp 1px border, zero glass blur).
 * - Left (~64%): lit figure stage on a crisp figure mat with Fit/100%, Split, and New window controls.
 * - Right (~36%): editorial serif title, punchline, and notes paired with crisp monospace metadata and footer actions.
 */
export function ExpandedSlideView({
  open,
  src,
  alt,
  figurePath,
  figureFilename,
  figureCaption,
  eyebrow,
  title,
  badges,
  crosscheckBar,
  punchline,
  notesHeading = 'Notes',
  notesContent,
  actions,
  transport,
  onClose,
  onExited,
}: ExpandedSlideViewProps) {
  const [zoomedActual, setZoomedActual] = useState(false);
  const [closingInternal, setClosingInternal] = useState(false);

  const isControlled = open !== undefined;
  const closingInternalRef = useRef(false);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const onExitedRef = useRef(onExited);
  onExitedRef.current = onExited;

  useEffect(() => {
    setZoomedActual(false);
  }, [src]);

  useEffect(() => {
    if (open) {
      closingInternalRef.current = false;
      setClosingInternal(false);
    }
  }, [open]);

  const effectiveOpen = isControlled ? Boolean(open) : !closingInternal;

  const handleExited = useCallback(() => {
    if (!isControlled && closingInternalRef.current) {
      onCloseRef.current();
    }
    onExitedRef.current?.();
  }, [isControlled]);

  const phase = usePresenceTransition(effectiveOpen, {
    exitDurationMs: EXPANDED_SLIDE_EXIT_MS,
    appear: true,
    onExited: handleExited,
  });

  const requestClose = useCallback(() => {
    if (isControlled) {
      onCloseRef.current();
      return;
    }
    if (closingInternalRef.current) return;
    closingInternalRef.current = true;
    setClosingInternal(true);
  }, [isControlled]);

  useEffect(() => {
    if (!effectiveOpen) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        ev.preventDefault();
        ev.stopPropagation();
        requestClose();
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [effectiveOpen, requestClose]);

  const accessibleTitle = stripLatexToAccessibleText(title);
  const extensionIndex = figureFilename?.lastIndexOf('.') ?? -1;
  const filenameStem = extensionIndex > 0 ? figureFilename?.slice(0, extensionIndex) : figureFilename;
  const filenameExtension = extensionIndex > 0 ? figureFilename?.slice(extensionIndex) : '';
  const figureBarTitle = useMemo(() => {
    if (figureFilename) {
      const pretty = humanizeFigureFilename(figureFilename);
      if (pretty) return pretty;
    }
    return accessibleTitle;
  }, [figureFilename, accessibleTitle]);

  const resolvedFigureCaption = useMemo(
    () => resolveFigureCaption(figureCaption, figureFilename, figurePath),
    [figureCaption, figureFilename, figurePath],
  );

  const effectiveNotesContent =
    typeof notesContent === 'string'
      ? deduplicateStatementForNotes(notesContent, punchline) || null
      : notesContent;

  if (phase === 'hidden') return null;

  return (
    <div
      className="wb-expanded-slide-backdrop"
      data-state={phase}
      aria-hidden={phase === 'closing' ? true : undefined}
      onClick={requestClose}
    >
      <div
        className="wb-expanded-slide"
        role="dialog"
        aria-modal="true"
        aria-label={`Expanded slide: ${accessibleTitle}`}
        data-testid="expanded-slide-view"
        data-state={phase}
        onClick={(ev) => ev.stopPropagation()}
      >
        <div className="wb-expanded-slide-figure-pane">
          <div className="wb-expanded-slide-figure-bar">
            <div className="wb-expanded-slide-figure-meta">
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                className="wb-expanded-slide-figure-icon"
                aria-hidden="true"
              >
                <rect
                  x="2"
                  y="2.5"
                  width="12"
                  height="11"
                  rx="2"
                  stroke="currentColor"
                  strokeWidth="1.35"
                />
                <path
                  d="M4.5 10.5L7.1 7.6L9.4 9.7L11.5 6.8"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              {figureBarTitle && (
                <span
                  className="wb-expanded-slide-figure-label wb-truncate"
                  title={figurePath || figureFilename || accessibleTitle}
                >
                  {figureBarTitle}
                </span>
              )}
              {figureFilename && (
                <span
                  className="wb-expanded-slide-filename wb-num"
                  title={figurePath || figureFilename}
                >
                  <span className="wb-truncate">{filenameStem}</span>
                  {filenameExtension && (
                    <span className="wb-expanded-slide-extension">{filenameExtension}</span>
                  )}
                </span>
              )}
            </div>
            <div className="wb-expanded-slide-figure-controls">
              <button
                type="button"
                className={`wb-btn wb-btn-subtle wb-btn-compact wb-expanded-ctrl-btn ${zoomedActual ? 'is-active' : ''}`}
                aria-pressed={zoomedActual}
                title={zoomedActual ? 'Fit figure to panel' : 'Inspect figure at 100% scale'}
                onClick={() => setZoomedActual((v) => !v)}
              >
                {zoomedActual ? 'Fit' : '100%'}
              </button>
              {figurePath && (
                <>
                  <button
                    type="button"
                    className="wb-btn wb-btn-subtle wb-btn-compact wb-expanded-ctrl-btn"
                    title="Open figure in split editor"
                    onClick={(ev) => openFigureFile(transport, figurePath, 'split', ev.currentTarget)}
                  >
                    Split
                  </button>
                  <button
                    type="button"
                    className="wb-btn wb-btn-subtle wb-btn-compact wb-expanded-ctrl-btn"
                    title="Open figure in new window"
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
          {resolvedFigureCaption && (
            <div
              className="wb-expanded-slide-figure-caption"
              data-testid="expanded-slide-figure-caption"
            >
              <MathText text={resolvedFigureCaption} inlineOnly />
            </div>
          )}
        </div>

        <aside className="wb-expanded-slide-notes-pane" aria-label={notesHeading}>
          <div className="wb-expanded-slide-notes-head">
            <div className="wb-expanded-slide-badges">{badges}</div>
            <button
              type="button"
              className="wb-btn wb-btn-subtle wb-btn-compact wb-expanded-close-btn"
              aria-label="Close expanded view"
              title="Close (Esc)"
              onClick={requestClose}
            >
              <span>Close</span>
              <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true">
                <path
                  d="M3 3L9 9M9 3L3 9"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
            </button>
          </div>

          <div className="wb-expanded-slide-notes-body">
            {eyebrow && <div className="wb-expanded-slide-eyebrow">{eyebrow}</div>}
            <h2 className="wb-expanded-slide-title">
              <MathText text={title} />
            </h2>

            {crosscheckBar}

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
    </div>
  );
}
