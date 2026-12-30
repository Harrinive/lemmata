import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';

import { usePresenceTransition, type PresencePhase } from '../hooks/usePresenceTransition';

import {
  canAcceptClaim,
  canCrosscheckClaim,
  canMarkClaimStale,
  formatClaimCount,
  formatSourcePathLine,
  normalizeClaimPriority,
  resolveClaimCrosscheck,
} from '../physicsFormat';
import type {
  ArtifactChip,
  ClaimPriority,
  GraphEdge,
  GraphNode,
  WorkActivityItem,
} from '../types';
import { clusterIdForLabel, getNodeClusterLabel } from './elkLayout';

export type ContextMenuTarget =
  | {
      kind: 'claim';
      claim: GraphNode;
      primarySource: ArtifactChip | null;
      activeWork?: WorkActivityItem[];
    }
  | {
      kind: 'macro-section';
      clusterId: string;
      label: string;
      sectionIndex: number;
      claimIds: string[];
    }
  | {
      kind: 'section-header';
      clusterId: string;
      label: string;
      sectionIndex: number;
      claimIds: string[];
      collapsed: boolean;
    }
  | {
      kind: 'edge';
      edge: GraphEdge;
      sourceTitle: string;
      targetTitle: string;
      relationLabel: string;
    };

export interface ContextMenuState {
  x: number;
  y: number;
  target: ContextMenuTarget;
}

export interface ContextMenuSectionOption {
  clusterId: string;
  label: string;
  sectionIndex: number;
}

export interface ContextMenuActions {
  onQuoteClaim: (claim: GraphNode) => void;
  onAcceptClaim?: (claim: GraphNode) => void;
  onCrosscheckClaim: (claim: GraphNode) => void;
  onFocusAcpiraSession: (sessionId: string) => void;
  onOpenComputeView: (studyId?: string | null) => void;
  onMarkClaimStale: (claim: GraphNode) => void;
  onCopyClaimId: (claim: GraphNode) => void;
  onOpenSource: (artifact: ArtifactChip) => void;
  onMoveClaimSection: (claim: GraphNode, cluster: string) => void;
  onPromptNewSection: (claim: GraphNode) => void;
  onSetClaimRole: (claim: GraphNode, priority: ClaimPriority) => void;
  onDeleteClaim: (claim: GraphNode) => void;
  onQuoteSection: (
    label: string,
    sectionIndex: number,
    claimIds: string[],
  ) => void;
  onCopySectionIds: (label: string, claimIds: string[]) => void;
  onOpenSectionInDetailed: (clusterId: string) => void;
  onToggleCollapseSection: (clusterId: string) => void;
  onPromptRenameSection: (oldCluster: string, sectionIndex: number) => void;
  onQuoteEdge: (
    edge: GraphEdge,
    relationLabel: string,
  ) => void;
  onRemoveEdge: (
    edge: GraphEdge,
    sourceTitle: string,
    targetTitle: string,
    relationLabel: string,
  ) => void;
}

interface ContextMenuProps {
  menu: ContextMenuState;
  state?: Exclude<PresencePhase, 'hidden'>;
  bounds: { width: number; height: number };
  sections: ReadonlyArray<ContextMenuSectionOption>;
  actions: ContextMenuActions;
  onClose: () => void;
}

const ROLE_OPTIONS: ReadonlyArray<{ value: ClaimPriority; label: string }> = [
  { value: 'core', label: 'Core' },
  { value: 'supporting', label: 'Supporting' },
  { value: 'archived', label: 'Archived' },
];

const EDGE_PAD_PX = 8;
const SUBMENU_ESTIMATED_WIDTH_PX = 216;
const SUBMENU_ESTIMATED_HEIGHT_PX = 280;

interface ContextSubmenuProps {
  label: string;
  ariaLabel: string;
  isOpen: boolean;
  flipLeft: boolean;
  defaultFlipUp: boolean;
  menuTop: number;
  boundsHeight: number;
  onOpen: () => void;
  onCloseSubmenu: () => void;
  onToggle: () => void;
  children: ReactNode;
}

function ContextSubmenu({
  label,
  ariaLabel,
  isOpen,
  flipLeft,
  defaultFlipUp,
  menuTop,
  boundsHeight,
  onOpen,
  onCloseSubmenu,
  onToggle,
  children,
}: ContextSubmenuProps) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const subRef = useRef<HTMLDivElement | null>(null);
  const [flipUp, setFlipUp] = useState(defaultFlipUp);
  const subPhase = usePresenceTransition(isOpen, 110);

  useLayoutEffect(() => {
    if (!isOpen) {
      setFlipUp(defaultFlipUp);
      return;
    }
    const wrapEl = wrapRef.current;
    const subEl = subRef.current;
    if (!wrapEl || !subEl) {
      setFlipUp(defaultFlipUp);
      return;
    }
    const subHeight = subEl.offsetHeight || SUBMENU_ESTIMATED_HEIGHT_PX;
    const triggerTop = menuTop + wrapEl.offsetTop;
    const triggerBottom = triggerTop + wrapEl.offsetHeight;
    const spaceBelow = boundsHeight - EDGE_PAD_PX - triggerTop;
    const spaceAbove = triggerBottom - EDGE_PAD_PX;
    setFlipUp(subHeight > spaceBelow && spaceAbove > spaceBelow);
  }, [isOpen, subPhase, defaultFlipUp, menuTop, boundsHeight]);

  return (
    <div
      ref={wrapRef}
      className={`wb-context-submenu-wrap ${isOpen ? 'is-open' : ''}`}
      onMouseEnter={onOpen}
      onMouseLeave={onCloseSubmenu}
    >
      <button
        type="button"
        role="menuitem"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        className="wb-context-item"
        onClick={onToggle}
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight' || e.key === 'Enter') {
            e.preventDefault();
            onOpen();
          }
        }}
      >
        <span className="wb-context-label">{label}</span>
        <svg
          width="10"
          height="10"
          viewBox="0 0 12 12"
          fill="none"
          className="wb-context-chevron"
          aria-hidden="true"
        >
          <path
            d="M4.5 2.75L7.75 6L4.5 9.25"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>
      {subPhase !== 'hidden' && (
        <div
          ref={subRef}
          className="wb-context-submenu"
          role="menu"
          aria-label={ariaLabel}
          data-state={subPhase}
          aria-hidden={subPhase === 'closing' ? true : undefined}
          data-side={flipLeft ? 'left' : 'right'}
          data-vside={flipUp ? 'up' : 'down'}
        >
          {children}
        </div>
      )}
    </div>
  );
}

export function ContextMenu({
  menu,
  state = 'open',
  bounds,
  sections,
  actions,
  onClose,
}: ContextMenuProps) {
  const menuRef = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState<{ left: number; top: number; flipLeft: boolean; flipUp: boolean }>({
    left: menu.x,
    top: menu.y,
    flipLeft: false,
    flipUp: false,
  });
  const [openSubmenu, setOpenSubmenu] = useState<'move' | 'role' | null>(null);

  useEffect(() => {
    setOpenSubmenu(null);
  }, [menu]);

  useLayoutEffect(() => {
    const el = menuRef.current;
    if (!el) return;
    const width = el.offsetWidth || 224;
    const height = el.offsetHeight || 180;
    const maxLeft = Math.max(EDGE_PAD_PX, bounds.width - width - EDGE_PAD_PX);
    const maxTop = Math.max(EDGE_PAD_PX, bounds.height - height - EDGE_PAD_PX);
    const left = Math.max(EDGE_PAD_PX, Math.min(menu.x, maxLeft));
    const top = Math.max(EDGE_PAD_PX, Math.min(menu.y, maxTop));
    const flipLeft = left + width + SUBMENU_ESTIMATED_WIDTH_PX > bounds.width - EDGE_PAD_PX;
    const flipUp = top + height + SUBMENU_ESTIMATED_HEIGHT_PX / 2 > bounds.height - EDGE_PAD_PX;
    setPos({ left, top, flipLeft, flipUp });
  }, [menu, bounds.width, bounds.height]);

  useEffect(() => {
    if (state === 'closing') return;
    const onPointerDown = (e: PointerEvent) => {
      if (e.button === 2) return;
      const target = e.target as globalThis.Node | null;
      if (target && menuRef.current?.contains(target)) return;
      onClose();
    };
    const onContextMenu = (e: MouseEvent) => {
      const target = e.target as globalThis.Node | null;
      if (target && menuRef.current?.contains(target)) return;
      onClose();
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      } else if (e.key === 'ArrowLeft' && openSubmenu !== null) {
        e.preventDefault();
        setOpenSubmenu(null);
      }
    };
    document.addEventListener('pointerdown', onPointerDown, true);
    document.addEventListener('contextmenu', onContextMenu);
    window.addEventListener('keydown', onKeyDown, true);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown, true);
      document.removeEventListener('contextmenu', onContextMenu);
      window.removeEventListener('keydown', onKeyDown, true);
    };
  }, [onClose, openSubmenu, state]);

  const runAndClose = (fn: () => void) => {
    onClose();
    fn();
  };

  const renderContent = () => {
    const { target } = menu;

    if (target.kind === 'claim') {
      const { claim, primarySource, activeWork = [] } = target;
      const currentPriority = normalizeClaimPriority(claim.priority);
      const currentClusterId = clusterIdForLabel(getNodeClusterLabel(claim));
      const showAccept = Boolean(actions.onAcceptClaim) && canAcceptClaim(claim);
      const showMarkStale = canMarkClaimStale(claim);
      const showCrosscheck = canCrosscheckClaim(claim);
      const hasStatusGroup = showAccept || showMarkStale || showCrosscheck;
      const crosscheck = showCrosscheck ? resolveClaimCrosscheck(claim) : null;
      const sourceHint = primarySource ? formatSourcePathLine(primarySource) : '';
      const activeCrosscheckSession =
        activeWork.find((w) => w.kind === 'agent' && w.role === 'verify' && Boolean(w.session_id)) ??
        null;
      const useActiveCrosscheck = showCrosscheck && Boolean(activeCrosscheckSession?.session_id);
      const activeChatSession =
        activeWork.find(
          (w) =>
            w.kind === 'agent' &&
            Boolean(w.session_id) &&
            (!useActiveCrosscheck || w !== activeCrosscheckSession),
        ) ?? null;
      const activeComputeJob = activeWork.find((w) => w.kind === 'compute') ?? null;

      return (
        <>
          {hasStatusGroup && (
            <>
              {showAccept && (
                <button
                  type="button"
                  role="menuitem"
                  className="wb-context-item"
                  onMouseEnter={() => setOpenSubmenu(null)}
                  onClick={() => runAndClose(() => actions.onAcceptClaim?.(claim))}
                >
                  <span className="wb-context-label">Accept</span>
                </button>
              )}

              {showMarkStale && (
                <button
                  type="button"
                  role="menuitem"
                  className="wb-context-item"
                  onMouseEnter={() => setOpenSubmenu(null)}
                  onClick={() => runAndClose(() => actions.onMarkClaimStale(claim))}
                >
                  <span className="wb-context-label">Mark stale</span>
                </button>
              )}

              {useActiveCrosscheck ? (
                <button
                  type="button"
                  role="menuitem"
                  className="wb-context-item"
                  onMouseEnter={() => setOpenSubmenu(null)}
                  onClick={() =>
                    runAndClose(() =>
                      actions.onFocusAcpiraSession(activeCrosscheckSession!.session_id!),
                    )
                  }
                >
                  <span className="wb-context-label">Open active cross-check</span>
                </button>
              ) : (
                showCrosscheck && (
                  <button
                    type="button"
                    role="menuitem"
                    className="wb-context-item"
                    onMouseEnter={() => setOpenSubmenu(null)}
                    onClick={() => runAndClose(() => actions.onCrosscheckClaim(claim))}
                  >
                    <span className="wb-context-label">
                      {crosscheck ? 'Cross-check again' : 'Cross-check in Acpira'}
                    </span>
                  </button>
                )
              )}

              <div className="wb-context-divider" role="separator" />
            </>
          )}

          <button
            type="button"
            role="menuitem"
            className="wb-context-item"
            onMouseEnter={() => setOpenSubmenu(null)}
            onClick={() => runAndClose(() => actions.onQuoteClaim(claim))}
          >
            <span className="wb-context-label">Quote in Acpira</span>
          </button>

          {activeChatSession?.session_id && (
            <button
              type="button"
              role="menuitem"
              className="wb-context-item"
              onMouseEnter={() => setOpenSubmenu(null)}
              onClick={() =>
                runAndClose(() => actions.onFocusAcpiraSession(activeChatSession.session_id!))
              }
            >
              <span className="wb-context-label">Open active chat in Acpira</span>
            </button>
          )}

          {primarySource && (
            <button
              type="button"
              role="menuitem"
              className="wb-context-item"
              onMouseEnter={() => setOpenSubmenu(null)}
              onClick={() => runAndClose(() => actions.onOpenSource(primarySource))}
            >
              <span className="wb-context-label">Open source</span>
              <span className="wb-context-hint wb-num">{sourceHint}</span>
            </button>
          )}

          {activeComputeJob && (
            <button
              type="button"
              role="menuitem"
              className="wb-context-item"
              onMouseEnter={() => setOpenSubmenu(null)}
              onClick={() =>
                runAndClose(() => actions.onOpenComputeView(activeComputeJob.study_id))
              }
            >
              <span className="wb-context-label">View active job in Compute &amp; Data</span>
            </button>
          )}

          <button
            type="button"
            role="menuitem"
            className="wb-context-item"
            onMouseEnter={() => setOpenSubmenu(null)}
            onClick={() => runAndClose(() => actions.onCopyClaimId(claim))}
          >
            <span className="wb-context-label">Copy ID</span>
            <span className="wb-context-hint wb-num">{claim.id}</span>
          </button>

          <div className="wb-context-divider" role="separator" />

          <ContextSubmenu
            label="Move to section"
            ariaLabel="Move claim to section"
            isOpen={openSubmenu === 'move'}
            flipLeft={pos.flipLeft}
            defaultFlipUp={pos.flipUp}
            menuTop={pos.top}
            boundsHeight={bounds.height}
            onOpen={() => setOpenSubmenu('move')}
            onCloseSubmenu={() => setOpenSubmenu((cur) => (cur === 'move' ? null : cur))}
            onToggle={() => setOpenSubmenu((cur) => (cur === 'move' ? null : 'move'))}
          >
            {sections.map((sec) => {
              const isCurrent = sec.clusterId === currentClusterId;
              return (
                <button
                  key={sec.clusterId}
                  type="button"
                  role="menuitemradio"
                  aria-checked={isCurrent}
                  className="wb-context-item"
                  onClick={() => {
                    if (isCurrent) {
                      onClose();
                      return;
                    }
                    runAndClose(() => actions.onMoveClaimSection(claim, sec.label));
                  }}
                >
                  <span className="wb-context-check" aria-hidden="true">
                    {isCurrent ? '✓' : ''}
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
              onClick={() => runAndClose(() => actions.onPromptNewSection(claim))}
            >
              <span className="wb-context-check" aria-hidden="true" />
              <span className="wb-context-label">New section…</span>
            </button>
          </ContextSubmenu>

          <ContextSubmenu
            label="Set role"
            ariaLabel="Set claim role"
            isOpen={openSubmenu === 'role'}
            flipLeft={pos.flipLeft}
            defaultFlipUp={pos.flipUp}
            menuTop={pos.top}
            boundsHeight={bounds.height}
            onOpen={() => setOpenSubmenu('role')}
            onCloseSubmenu={() => setOpenSubmenu((cur) => (cur === 'role' ? null : cur))}
            onToggle={() => setOpenSubmenu((cur) => (cur === 'role' ? null : 'role'))}
          >
            {ROLE_OPTIONS.map((opt) => {
              const isCurrent = opt.value === currentPriority;
              return (
                <button
                  key={opt.value}
                  type="button"
                  role="menuitemradio"
                  aria-checked={isCurrent}
                  className="wb-context-item"
                  onClick={() => {
                    if (isCurrent) {
                      onClose();
                      return;
                    }
                    runAndClose(() => actions.onSetClaimRole(claim, opt.value));
                  }}
                >
                  <span className="wb-context-check" aria-hidden="true">
                    {isCurrent ? '✓' : ''}
                  </span>
                  <span className="wb-context-label">{opt.label}</span>
                </button>
              );
            })}
          </ContextSubmenu>

          <div className="wb-context-divider" role="separator" />

          <button
            type="button"
            role="menuitem"
            className="wb-context-item is-danger"
            onMouseEnter={() => setOpenSubmenu(null)}
            onClick={() => runAndClose(() => actions.onDeleteClaim(claim))}
          >
            <span className="wb-context-label">Delete claim…</span>
          </button>
        </>
      );
    }

    if (target.kind === 'macro-section' || target.kind === 'section-header') {
      return (
        <>
          <button
            type="button"
            role="menuitem"
            className="wb-context-item"
            onClick={() =>
              runAndClose(() =>
                actions.onQuoteSection(
                  target.label,
                  target.sectionIndex,
                  target.claimIds,
                ),
              )
            }
          >
            <span className="wb-context-label">Quote section in Acpira</span>
          </button>

          <button
            type="button"
            role="menuitem"
            className="wb-context-item"
            onClick={() =>
              runAndClose(() => actions.onCopySectionIds(target.label, target.claimIds))
            }
          >
            <span className="wb-context-label">Copy section IDs</span>
            <span className="wb-context-hint wb-num">
              {formatClaimCount(target.claimIds.length)}
            </span>
          </button>

          {target.kind === 'macro-section' && (
            <button
              type="button"
              role="menuitem"
              className="wb-context-item"
              onClick={() => runAndClose(() => actions.onOpenSectionInDetailed(target.clusterId))}
            >
              <span className="wb-context-label">Open in Detailed</span>
            </button>
          )}

          <div className="wb-context-divider" role="separator" />

          {target.kind === 'section-header' && (
            <button
              type="button"
              role="menuitem"
              className="wb-context-item"
              onClick={() => runAndClose(() => actions.onToggleCollapseSection(target.clusterId))}
            >
              <span className="wb-context-label">
                {target.collapsed ? 'Expand section' : 'Collapse section'}
              </span>
            </button>
          )}

          <button
            type="button"
            role="menuitem"
            className="wb-context-item"
            onClick={() =>
              runAndClose(() => actions.onPromptRenameSection(target.label, target.sectionIndex))
            }
          >
            <span className="wb-context-label">Rename section…</span>
          </button>
        </>
      );
    }

    return (
      <>
        <button
          type="button"
          role="menuitem"
          className="wb-context-item"
          onClick={() =>
            runAndClose(() =>
              actions.onQuoteEdge(
                target.edge,
                target.relationLabel,
              ),
            )
          }
        >
          <span className="wb-context-label">Quote link in Acpira</span>
        </button>

        <div className="wb-context-divider" role="separator" />

        <button
          type="button"
          role="menuitem"
          className="wb-context-item is-danger"
          onClick={() =>
            runAndClose(() =>
              actions.onRemoveEdge(
                target.edge,
                target.sourceTitle,
                target.targetTitle,
                target.relationLabel,
              ),
            )
          }
        >
          <span className="wb-context-label">Remove link…</span>
        </button>
      </>
    );
  };

  return (
    <div
      ref={menuRef}
      className="wb-context-menu"
      role="menu"
      data-testid="map-context-menu"
      data-state={state}
      aria-hidden={state === 'closing' ? true : undefined}
      style={{ left: pos.left, top: pos.top }}
      onContextMenu={(e) => {
        e.preventDefault();
        e.stopPropagation();
      }}
    >
      {renderContent()}
    </div>
  );
}
