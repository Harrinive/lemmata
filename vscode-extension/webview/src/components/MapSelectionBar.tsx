import { useEffect, useRef, useState } from 'react';

import {
  canAcceptClaim,
  canCrosscheckClaim,
  canMarkClaimStale,
  formatClaimCount,
  formatLinkCount,
  normalizeClaimPriority,
  resolveClaimCrosscheck,
} from '../physicsFormat';
import type { ClaimPriority, GraphEdge, GraphNode } from '../types';
import type { ContextMenuSectionOption } from './ContextMenu';
import { clusterIdForLabel, getNodeClusterLabel } from './elkLayout';

export interface SelectedSectionSummary {
  clusterId: string;
  label: string;
  sectionIndex: number;
  claimIds: string[];
  collapsed?: boolean;
}

export interface SelectedEdgeSummary {
  edge: GraphEdge;
  sourceTitle: string;
  targetTitle: string;
  relationLabel: string;
}

export type MapSelectionPayload =
  | { kind: 'claims'; claims: GraphNode[] }
  | {
      kind: 'sections';
      sections: SelectedSectionSummary[];
      isMacro: boolean;
      uncheckedClaims?: GraphNode[];
    }
  | { kind: 'edges'; edges: SelectedEdgeSummary[] };

export interface MapSelectionBarProps {
  selection: MapSelectionPayload;
  sections: ReadonlyArray<ContextMenuSectionOption>;
  busy?: boolean;
  onClear: () => void;
  // Claim batch actions
  onQuoteClaims: (claims: GraphNode[]) => void;
  onAcceptClaims: (claims: GraphNode[]) => void;
  onMarkClaimsStale: (claims: GraphNode[]) => void;
  onCrosscheckClaims: (claims: GraphNode[], mode?: 'crosscheck' | 'revise') => void;
  onMoveClaimsSection: (claims: GraphNode[], cluster: string) => void;
  onPromptNewSectionForClaims: (claims: GraphNode[]) => void;
  onSetClaimsRole: (claims: GraphNode[], priority: ClaimPriority) => void;
  onLinkTwoClaims: (source: GraphNode, target: GraphNode) => void;
  onCopyClaimIds: (claims: GraphNode[]) => void;
  onDeleteClaims: (claims: GraphNode[]) => void;
  // Section batch actions
  onQuoteSections: (sections: SelectedSectionSummary[]) => void;
  onCrosscheckSectionsUnchecked?: (sections: SelectedSectionSummary[], claims: GraphNode[]) => void;
  onMergeSections: (sections: SelectedSectionSummary[]) => void;
  onSelectSectionClaims: (sections: SelectedSectionSummary[]) => void;
  onToggleCollapseSections: (sections: SelectedSectionSummary[], collapse: boolean) => void;
  onCopySectionIds: (sections: SelectedSectionSummary[]) => void;
  // Edge batch actions
  onQuoteEdges: (edges: SelectedEdgeSummary[]) => void;
  onRemoveEdges: (edges: SelectedEdgeSummary[]) => void;
}

const ROLE_OPTIONS: ReadonlyArray<{ value: ClaimPriority; label: string }> = [
  { value: 'core', label: 'Core' },
  { value: 'supporting', label: 'Supporting' },
  { value: 'archived', label: 'Archived' },
];

export function MapSelectionBar({
  selection,
  sections,
  busy = false,
  onClear,
  onQuoteClaims,
  onAcceptClaims,
  onMarkClaimsStale,
  onCrosscheckClaims,
  onMoveClaimsSection,
  onPromptNewSectionForClaims,
  onSetClaimsRole,
  onLinkTwoClaims,
  onCopyClaimIds,
  onDeleteClaims,
  onQuoteSections,
  onCrosscheckSectionsUnchecked,
  onMergeSections,
  onSelectSectionClaims,
  onToggleCollapseSections,
  onCopySectionIds,
  onQuoteEdges,
  onRemoveEdges,
}: MapSelectionBarProps) {
  const [openMenu, setOpenMenu] = useState<'move' | 'role' | 'more' | null>(null);
  const barRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setOpenMenu(null);
  }, [selection.kind, selection.kind === 'claims' ? selection.claims.length : selection.kind === 'sections' ? selection.sections.length : selection.edges.length]);

  useEffect(() => {
    if (!openMenu) return;
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as globalThis.Node | null;
      if (target && barRef.current?.contains(target)) return;
      setOpenMenu(null);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        setOpenMenu(null);
      }
    };
    document.addEventListener('pointerdown', onPointerDown, true);
    window.addEventListener('keydown', onKeyDown, true);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown, true);
      window.removeEventListener('keydown', onKeyDown, true);
    };
  }, [openMenu]);

  const closeAndRun = (fn: () => void) => {
    setOpenMenu(null);
    fn();
  };

  if (selection.kind === 'claims') {
    const { claims } = selection;
    const total = claims.length;
    const acceptable = claims.filter((c) => canAcceptClaim(c));
    const staleable = claims.filter((c) => canMarkClaimStale(c));
    const crosscheckable = claims.filter((c) => canCrosscheckClaim(c));
    const allDiscrepancy =
      crosscheckable.length > 0 &&
      crosscheckable.every((c) => resolveClaimCrosscheck(c)?.outcome === 'discrepancy');
    const canLink = total === 2;

    const clusterIds = new Set(claims.map((c) => clusterIdForLabel(getNodeClusterLabel(c))));
    const commonClusterId = clusterIds.size === 1 ? Array.from(clusterIds)[0] : null;
    const priorities = new Set(claims.map((c) => normalizeClaimPriority(c.priority)));
    const commonPriority = priorities.size === 1 ? Array.from(priorities)[0] : null;

    return (
      <div
        ref={barRef}
        className="wb-selection-bar"
        role="toolbar"
        aria-label="Selected claim actions"
        data-testid="map-selection-bar"
        data-selection-kind="claims"
        onMouseDown={(e) => e.stopPropagation()}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => e.stopPropagation()}
      >
        <span className="wb-selection-count wb-num" data-testid="selection-count">
          {total} selected
        </span>
        <span className="wb-selection-sep" aria-hidden="true" />

        <button
          type="button"
          className="wb-sel-btn"
          disabled={busy}
          data-testid="sel-quote-btn"
          title="Quote selected claims in Acpira"
          onClick={() => closeAndRun(() => onQuoteClaims(claims))}
        >
          Quote
        </button>

        {acceptable.length > 0 && (
          <button
            type="button"
            className="wb-sel-btn wb-sel-btn-ok"
            disabled={busy}
            data-testid="sel-accept-btn"
            title={
              acceptable.length < total
                ? `Accept ${acceptable.length} of ${total} eligible claims`
                : `Accept ${formatClaimCount(acceptable.length)}`
            }
            onClick={() => closeAndRun(() => onAcceptClaims(acceptable))}
          >
            Accept
            {acceptable.length < total ? (
              <span className="wb-sel-sub wb-num">
                {acceptable.length}/{total}
              </span>
            ) : (
              <span className="wb-sel-sub wb-num">{acceptable.length}</span>
            )}
          </button>
        )}

        {crosscheckable.length > 0 && (
          <button
            type="button"
            className="wb-sel-btn"
            disabled={busy}
            data-testid="sel-crosscheck-btn"
            title={
              allDiscrepancy
                ? `Open revision chat in Acpira for ${formatClaimCount(crosscheckable.length)}`
                : `Cross-check ${formatClaimCount(crosscheckable.length)} in Acpira`
            }
            onClick={() =>
              closeAndRun(() =>
                onCrosscheckClaims(crosscheckable, allDiscrepancy ? 'revise' : 'crosscheck'),
              )
            }
          >
            {allDiscrepancy ? 'Revise' : 'Cross-check'}
          </button>
        )}

        {canLink && (
          <button
            type="button"
            className="wb-sel-btn wb-sel-btn-brand"
            disabled={busy}
            data-testid="sel-link-btn"
            title={`Link ${claims[0].id} and ${claims[1].id}`}
            onClick={() => closeAndRun(() => onLinkTwoClaims(claims[0], claims[1]))}
          >
            Link…
          </button>
        )}

        <div className="wb-sel-dropdown-wrap">
          <button
            type="button"
            className={`wb-sel-btn ${openMenu === 'move' ? 'is-open' : ''}`}
            disabled={busy}
            aria-haspopup="menu"
            aria-expanded={openMenu === 'move'}
            data-testid="sel-move-btn"
            onClick={() => setOpenMenu((m) => (m === 'move' ? null : 'move'))}
          >
            <span>Move</span>
            <span className="wb-sel-caret" aria-hidden="true">▾</span>
          </button>
          {openMenu === 'move' && (
            <div className="wb-sel-menu" role="menu" aria-label="Move selected claims to section">
              {sections.map((sec) => {
                const isAll = commonClusterId === sec.clusterId;
                const isSome =
                  !isAll && clusterIds.has(sec.clusterId);
                return (
                  <button
                    key={sec.clusterId}
                    type="button"
                    role="menuitem"
                    className="wb-context-item"
                    onClick={() => {
                      if (isAll) {
                        setOpenMenu(null);
                        return;
                      }
                      closeAndRun(() => onMoveClaimsSection(claims, sec.label));
                    }}
                  >
                    <span className="wb-context-check" aria-hidden="true">
                      {isAll ? '✓' : isSome ? '–' : ''}
                    </span>
                    <span className="wb-context-label wb-truncate">{sec.label}</span>
                    <span className="wb-context-hint wb-num">§{sec.sectionIndex}</span>
                  </button>
                );
              })}
              {sections.length > 0 && <div className="wb-context-divider" role="separator" />}
              <button
                type="button"
                role="menuitem"
                className="wb-context-item"
                onClick={() => closeAndRun(() => onPromptNewSectionForClaims(claims))}
              >
                <span className="wb-context-check" aria-hidden="true" />
                <span className="wb-context-label">New section…</span>
              </button>
            </div>
          )}
        </div>

        <div className="wb-sel-dropdown-wrap">
          <button
            type="button"
            className={`wb-sel-btn ${openMenu === 'role' ? 'is-open' : ''}`}
            disabled={busy}
            aria-haspopup="menu"
            aria-expanded={openMenu === 'role'}
            data-testid="sel-role-btn"
            onClick={() => setOpenMenu((m) => (m === 'role' ? null : 'role'))}
          >
            <span>Role</span>
            <span className="wb-sel-caret" aria-hidden="true">▾</span>
          </button>
          {openMenu === 'role' && (
            <div className="wb-sel-menu" role="menu" aria-label="Set role for selected claims">
              {ROLE_OPTIONS.map((opt) => {
                const isAll = commonPriority === opt.value;
                const isSome = !isAll && priorities.has(opt.value);
                return (
                  <button
                    key={opt.value}
                    type="button"
                    role="menuitem"
                    className="wb-context-item"
                    onClick={() => {
                      if (isAll) {
                        setOpenMenu(null);
                        return;
                      }
                      closeAndRun(() => onSetClaimsRole(claims, opt.value));
                    }}
                  >
                    <span className="wb-context-check" aria-hidden="true">
                      {isAll ? '✓' : isSome ? '–' : ''}
                    </span>
                    <span className="wb-context-label">{opt.label}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="wb-sel-dropdown-wrap">
          <button
            type="button"
            className={`wb-sel-btn wb-sel-btn-icon ${openMenu === 'more' ? 'is-open' : ''}`}
            disabled={busy}
            aria-label="More actions for selected claims"
            aria-haspopup="menu"
            aria-expanded={openMenu === 'more'}
            data-testid="sel-more-btn"
            title="More actions"
            onClick={() => setOpenMenu((m) => (m === 'more' ? null : 'more'))}
          >
            ⋯
          </button>
          {openMenu === 'more' && (
            <div className="wb-sel-menu wb-sel-menu-right" role="menu" aria-label="More claim actions">
              {staleable.length > 0 && (
                <button
                  type="button"
                  role="menuitem"
                  className="wb-context-item"
                  onClick={() => closeAndRun(() => onMarkClaimsStale(staleable))}
                >
                  <span className="wb-context-label">Mark stale</span>
                  {staleable.length < total && (
                    <span className="wb-context-hint wb-num">
                      {staleable.length}/{total}
                    </span>
                  )}
                </button>
              )}
              <button
                type="button"
                role="menuitem"
                className="wb-context-item"
                onClick={() => closeAndRun(() => onCopyClaimIds(claims))}
              >
                <span className="wb-context-label">Copy IDs</span>
                <span className="wb-context-hint wb-num">{total}</span>
              </button>
              <div className="wb-context-divider" role="separator" />
              <button
                type="button"
                role="menuitem"
                className="wb-context-item is-danger"
                onClick={() => closeAndRun(() => onDeleteClaims(claims))}
              >
                <span className="wb-context-label">Delete {formatClaimCount(total)}…</span>
              </button>
            </div>
          )}
        </div>

        <span className="wb-selection-sep" aria-hidden="true" />
        <button
          type="button"
          className="wb-sel-clear-btn"
          aria-label="Clear selection"
          title="Clear selection (Esc)"
          data-testid="sel-clear-btn"
          onClick={onClear}
        >
          ×
        </button>
      </div>
    );
  }

  if (selection.kind === 'sections') {
    const { sections: selSections, isMacro, uncheckedClaims = [] } = selection;
    const total = selSections.length;
    const memberClaimIds = Array.from(new Set(selSections.flatMap((s) => s.claimIds)));
    const anyExpanded = selSections.some((s) => !s.collapsed);

    return (
      <div
        ref={barRef}
        className="wb-selection-bar"
        role="toolbar"
        aria-label="Selected section actions"
        data-testid="map-selection-bar"
        data-selection-kind="sections"
        onMouseDown={(e) => e.stopPropagation()}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => e.stopPropagation()}
      >
        <span className="wb-selection-count wb-num" data-testid="selection-count">
          {total} {total === 1 ? 'section' : 'sections'}
        </span>
        <span className="wb-selection-sep" aria-hidden="true" />

        <button
          type="button"
          className="wb-sel-btn"
          disabled={busy}
          data-testid="sel-quote-btn"
          onClick={() => onQuoteSections(selSections)}
        >
          Quote
        </button>

        {onCrosscheckSectionsUnchecked && uncheckedClaims.length > 0 && (
          <button
            type="button"
            className="wb-sel-btn"
            disabled={busy}
            data-testid="sel-crosscheck-unchecked-btn"
            title={`Cross-check ${formatClaimCount(uncheckedClaims.length)} without a clean cross-check`}
            onClick={() => onCrosscheckSectionsUnchecked(selSections, uncheckedClaims)}
          >
            Cross-check
            <span className="wb-sel-sub wb-num">{uncheckedClaims.length}</span>
          </button>
        )}

        <button
          type="button"
          className="wb-sel-btn wb-sel-btn-brand"
          disabled={busy}
          data-testid="sel-merge-btn"
          onClick={() => onMergeSections(selSections)}
        >
          Merge…
        </button>

        {memberClaimIds.length > 0 && (
          <button
            type="button"
            className="wb-sel-btn"
            disabled={busy}
            data-testid="sel-member-claims-btn"
            onClick={() => onSelectSectionClaims(selSections)}
          >
            Select {formatClaimCount(memberClaimIds.length)}
          </button>
        )}

        {!isMacro && (
          <button
            type="button"
            className="wb-sel-btn"
            disabled={busy}
            onClick={() => onToggleCollapseSections(selSections, anyExpanded)}
          >
            {anyExpanded ? 'Collapse' : 'Expand'}
          </button>
        )}

        <button
          type="button"
          className="wb-sel-btn"
          disabled={busy}
          onClick={() => onCopySectionIds(selSections)}
        >
          Copy IDs
        </button>

        <span className="wb-selection-sep" aria-hidden="true" />
        <button
          type="button"
          className="wb-sel-clear-btn"
          aria-label="Clear selection"
          title="Clear selection (Esc)"
          data-testid="sel-clear-btn"
          onClick={onClear}
        >
          ×
        </button>
      </div>
    );
  }

  const { edges: selEdges } = selection;
  return (
    <div
      ref={barRef}
      className="wb-selection-bar"
      role="toolbar"
      aria-label="Selected link actions"
      data-testid="map-selection-bar"
      data-selection-kind="edges"
      onMouseDown={(e) => e.stopPropagation()}
      onPointerDown={(e) => e.stopPropagation()}
      onClick={(e) => e.stopPropagation()}
    >
      <span className="wb-selection-count wb-num" data-testid="selection-count">
        {formatLinkCount(selEdges.length)}
      </span>
      <span className="wb-selection-sep" aria-hidden="true" />

      <button
        type="button"
        className="wb-sel-btn"
        disabled={busy}
        data-testid="sel-quote-btn"
        onClick={() => onQuoteEdges(selEdges)}
      >
        Quote
      </button>

      <button
        type="button"
        className="wb-sel-btn wb-sel-btn-danger"
        disabled={busy}
        data-testid="sel-remove-edges-btn"
        onClick={() => onRemoveEdges(selEdges)}
      >
        Remove…
      </button>

      <span className="wb-selection-sep" aria-hidden="true" />
      <button
        type="button"
        className="wb-sel-clear-btn"
        aria-label="Clear selection"
        title="Clear selection (Esc)"
        data-testid="sel-clear-btn"
        onClick={onClear}
      >
        ×
      </button>
    </div>
  );
}
