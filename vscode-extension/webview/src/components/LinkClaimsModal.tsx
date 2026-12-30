import { useEffect, useRef, useState } from 'react';

import type { PresencePhase } from '../hooks/usePresenceTransition';
import type { GraphNode } from '../types';
import { BACKWARD_DEPENDENCY_KINDS } from './elkLayout';
import { MathText } from './MathText';

export type LinkEdgeKind =
  | 'depends_on'
  | 'derived_from'
  | 'assumes'
  | 'supports'
  | 'refutes'
  | 'supersedes'
  | 'valid_in';

const LINK_KIND_OPTIONS: ReadonlyArray<{
  value: LinkEdgeKind;
  label: string;
  sentence: string;
}> = [
  { value: 'depends_on', label: 'Depends on', sentence: 'depends on' },
  { value: 'derived_from', label: 'Derived from', sentence: 'is derived from' },
  { value: 'assumes', label: 'Assumes', sentence: 'assumes' },
  { value: 'supports', label: 'Supports', sentence: 'supports' },
  { value: 'refutes', label: 'Refutes', sentence: 'refutes' },
  { value: 'supersedes', label: 'Supersedes', sentence: 'supersedes' },
  { value: 'valid_in', label: 'Valid in', sentence: 'is valid in' },
];

export interface LinkClaimsModalProps {
  source: GraphNode;
  target: GraphNode;
  state: Exclude<PresencePhase, 'hidden'>;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (payload: { sourceId: string; targetId: string; kind: LinkEdgeKind; note: string }) => void;
}

export function LinkClaimsModal({
  source,
  target,
  state,
  busy,
  error,
  onClose,
  onSubmit,
}: LinkClaimsModalProps) {
  const [swapped, setSwapped] = useState(false);
  const [kind, setKind] = useState<LinkEdgeKind>('depends_on');
  const [note, setNote] = useState('');
  const noteInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    setSwapped(false);
    setKind('depends_on');
    setNote('');
  }, [source.id, target.id]);

  const activeSource = swapped ? target : source;
  const activeTarget = swapped ? source : target;
  const kindMeta = LINK_KIND_OPTIONS.find((k) => k.value === kind) ?? LINK_KIND_OPTIONS[0];
  const isBackwardFlow = BACKWARD_DEPENDENCY_KINDS.has(kind);
  const flowFromId = isBackwardFlow ? activeTarget.id : activeSource.id;
  const flowToId = isBackwardFlow ? activeSource.id : activeTarget.id;

  return (
    <div
      className="wb-modal-backdrop"
      data-state={state}
      aria-hidden={state === 'closing' ? true : undefined}
      onClick={() => {
        if (!busy) onClose();
      }}
    >
      <form
        className="wb-modal-dialog wb-link-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Link two claims"
        data-testid="link-claims-modal"
        data-state={state}
        onClick={(e) => e.stopPropagation()}
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit({
            sourceId: activeSource.id,
            targetId: activeTarget.id,
            kind,
            note: note.trim(),
          });
        }}
      >
        <div className="wb-modal-head">
          <strong className="wb-modal-title">Link claims</strong>
          <button
            type="button"
            className="wb-icon-btn"
            aria-label="Close dialog"
            disabled={busy}
            onClick={onClose}
          >
            <svg width="13" height="13" viewBox="0 0 14 14" fill="none" aria-hidden="true">
              <path
                d="M3.5 3.5L10.5 10.5M10.5 3.5L3.5 10.5"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>

        <div className="wb-link-endpoints">
          <div className="wb-link-endpoint-box">
            <span className="wb-link-endpoint-role">Source</span>
            <span className="wb-link-endpoint-id wb-num">{activeSource.id}</span>
            <span className="wb-link-endpoint-title wb-truncate">
              <MathText text={activeSource.title} inlineOnly htmlOnly />
            </span>
          </div>

          <button
            type="button"
            className="wb-btn wb-btn-subtle wb-btn-compact wb-link-swap-btn"
            aria-label="Swap link direction"
            title="Swap direction"
            data-testid="link-swap-btn"
            disabled={busy}
            onClick={() => setSwapped((v) => !v)}
          >
            ⇄ Swap
          </button>

          <div className="wb-link-endpoint-box">
            <span className="wb-link-endpoint-role">Target</span>
            <span className="wb-link-endpoint-id wb-num">{activeTarget.id}</span>
            <span className="wb-link-endpoint-title wb-truncate">
              <MathText text={activeTarget.title} inlineOnly htmlOnly />
            </span>
          </div>
        </div>

        <div className="wb-link-field">
          <label htmlFor="wb-link-kind-select" className="wb-link-field-label">
            Relation
          </label>
          <select
            id="wb-link-kind-select"
            className="wb-modal-input wb-link-select"
            value={kind}
            disabled={busy}
            data-testid="link-kind-select"
            onChange={(e) => setKind(e.target.value as LinkEdgeKind)}
          >
            {LINK_KIND_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="wb-link-preview wb-num" data-testid="link-direction-preview">
          <span>
            <strong>{activeSource.id}</strong> {kindMeta.sentence} <strong>{activeTarget.id}</strong>
          </span>
          <span className="wb-link-preview-flow">
            Map arrow: {flowFromId} → {flowToId}
          </span>
        </div>

        <div className="wb-link-field">
          <label htmlFor="wb-link-note-input" className="wb-link-field-label">
            Handoff note <span className="wb-muted">(optional)</span>
          </label>
          <input
            ref={noteInputRef}
            id="wb-link-note-input"
            type="text"
            className="wb-modal-input"
            placeholder="Brief note on what crosses the arrow…"
            value={note}
            disabled={busy}
            data-testid="link-note-input"
            onChange={(e) => setNote(e.target.value)}
          />
        </div>

        {error && <div className="wb-inline-error">{error}</div>}

        <div className="wb-modal-actions">
          <button
            type="button"
            className="wb-btn wb-btn-subtle wb-btn-compact"
            disabled={busy}
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="wb-btn wb-btn-accent wb-btn-compact"
            disabled={busy}
            data-testid="link-submit-btn"
          >
            {busy ? 'Linking…' : 'Create link'}
          </button>
        </div>
      </form>
    </div>
  );
}
