import {
  Background,
  BackgroundVariant,
  BaseEdge,
  EdgeLabelRenderer,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  getSmoothStepPath,
  useReactFlow,
  useStore,
  useUpdateNodeInternals,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
} from '@xyflow/react';
import {
  createContext,
  memo,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent as ReactMouseEvent,
} from 'react';

import { createPortal } from 'react-dom';
import {
  basenameOf,
  formatClaimCount,
  formatClaimKindLabel,
  formatClaimPriorityLabel,
  formatEdgeKind,
  formatFlowEdgeKind,
  formatInlineClaimQuote,
  formatInlineEdgeQuote,
  formatInlineSectionQuote,
  formatLinkCount,
  formatSourceLocation,
  formatSourcePathLine,
  formatSourceRoleLabel,
  formatStatusLabel,
  isCodeArtifact,
  isSoftReferenceEdgeKind,
  normalizeClaimKind,
  normalizeClaimPriority,
  openSourceArtifact,
  resolveArtifactOpenTarget,
  selectPrimarySourceArtifact,
  selectSourceArtifacts,
} from '../physicsFormat';
import type {
  ArtifactChip,
  CardTemplate,
  ChangeHistoryEntry,
  ClaimPriority,
  DetailMode,
  FocusRequest,
  GraphData,
  GraphEdge,
  GraphNode,
  PriorityScope,
  ProposalItem,
  ThemeMode,
  WorkActivityItem,
  WorkbenchTransport,
  ZoomTier,
} from '../types';
import {
  CARD_TEMPLATE_SPECS,
  extractCardSourceArtifacts,
  hasClaimFigure,
  resolveCardTemplate,
  selectCardBodyText,
} from './cardTemplates';
import { ClaimInspector } from './ClaimInspector';
import { openFigureFile } from '../transport';
import {
  ContextMenu,
  type ContextMenuActions,
  type ContextMenuSectionOption,
  type ContextMenuState,
  type ContextMenuTarget,
} from './ContextMenu';
import {
  BACKWARD_DEPENDENCY_KINDS,
  buildClusterSummaries,
  clusterIdForLabel,
  computeAllTierLayouts,
  getNodeClusterLabel,
  orientEdgeForFlow,
  type ClusterEdgePair,
  type ClusterSummary,
  type ComputedMapLayout,
  type RoutePoint,
  type RoutedEdgePath,
} from './elkLayout';
import { MathText, stripLatexToAccessibleText } from './MathText';
import {
  buildProposalPreviewOverlay,
  type PreviewNodeAction,
  type ProposalPreviewOverlay,
} from './proposalPreview';
import {
  AUTO_ZOOM_THRESHOLDS,
  availableCanvasSize,
  captureViewportAnchor,
  clamp,
  classifyWheelGesture,
  computeAnchoredCamera,
  computeClusterFitCamera,
  computeFitBoundsCamera,
  computeInspectorSafePan,
  computeMapFitCamera,
  computeMicroFocusCamera,
  computeOverviewFitCamera,
  computeSizeMatchedTransitionZoom,
  computeTierZoomLimits,
  findClusterAtViewportCenter,
  resolveNextAutoTier,
  type ViewportMetrics,
  type ViewportTransform,
  type WheelGestureSession,
} from './zoomModel';

interface KnowledgeMapViewProps {
  graph: GraphData | null;
  loading?: boolean;
  loadError?: string | null;
  onRetry?: () => Promise<void> | void;
  refreshing?: boolean;
  headerActionSlot?: HTMLElement | null;
  transport: WorkbenchTransport;
  theme: ThemeMode;
  focusRequest?: FocusRequest | null;
  onConsumeFocusRequest?: (seq: number) => void;
  onRefreshGraph: () => Promise<void>;
  onOpenComputeView?: (studyId?: string | null) => void;
}

type SectionDialogState =
  | { kind: 'new-section'; claim: GraphNode }
  | { kind: 'rename-section'; oldCluster: string; sectionIndex: number }
  | null;

type ConfirmDeleteState =
  | { kind: 'claim'; claim: GraphNode; connectedEdgeCount: number }
  | {
      kind: 'edge';
      edge: GraphEdge;
      sourceTitle: string;
      targetTitle: string;
      relationLabel: string;
    }
  | null;

type ChangesPreviewTarget =
  | { kind: 'proposal'; proposalId: string }
  | { kind: 'history'; changeId: string }
  | null;

type LiveWorkState = 'running' | 'waiting_input';

const EMPTY_ACTIVE_WORK_MAP: ReadonlyMap<string, WorkActivityItem[]> = new Map();
const EMPTY_PULSING_SET: ReadonlySet<string> = new Set();

function isActiveWorkItem(item: WorkActivityItem): boolean {
  return item.state === 'running' || item.state === 'queued' || item.state === 'waiting_input';
}

function resolveClaimLiveState(items: readonly WorkActivityItem[] | undefined): LiveWorkState | null {
  if (!items || items.length === 0) return null;
  if (items.some((w) => w.state === 'running' || w.state === 'queued')) return 'running';
  if (items.some((w) => w.state === 'waiting_input')) return 'waiting_input';
  return null;
}

interface ClaimLiveProgressInfo {
  pct: number | null;
  countLabel: string | null;
  stage: string;
  elapsedLabel: string | null;
  hasDetails: boolean;
}

function formatCompactElapsed(seconds?: number | null): string | null {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds < 0) return null;
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const rem = Math.round(seconds % 60);
  return `${mins}m ${rem}s`;
}

function summarizeClaimLiveProgress(
  items: readonly WorkActivityItem[] | undefined,
): ClaimLiveProgressInfo | null {
  if (!items || items.length === 0) return null;
  const preferred =
    items.find((w) => (w.state === 'running' || w.state === 'queued') && w.progress) ??
    items.find((w) => w.progress) ??
    null;
  const prog = preferred?.progress;
  if (!prog) return null;

  const hasCounts =
    typeof prog.current === 'number' &&
    Number.isFinite(prog.current) &&
    typeof prog.total === 'number' &&
    Number.isFinite(prog.total) &&
    prog.total > 0;
  const pct =
    typeof prog.pct === 'number' && Number.isFinite(prog.pct)
      ? Math.max(0, Math.min(100, prog.pct))
      : hasCounts
        ? Math.max(0, Math.min(100, (100 * (prog.current as number)) / (prog.total as number)))
        : null;
  const countLabel = hasCounts ? `${prog.current}/${prog.total}` : null;
  const stage = (prog.stage ?? '').trim();
  const elapsedLabel = formatCompactElapsed(prog.elapsed_s);
  const hasDetails = pct !== null || countLabel !== null || stage.length > 0 || elapsedLabel !== null;
  if (!hasDetails) return null;
  return { pct, countLabel, stage, elapsedLabel, hasDetails };
}

function formatLiveWorkTooltip(items: readonly WorkActivityItem[]): string {
  if (items.length === 0) return '';
  if (items.length === 1) {
    const item = items[0];
    const stateLabel =
      item.state === 'waiting_input'
        ? 'Waiting on you'
        : item.state === 'queued'
          ? 'Queued'
          : 'Running';
    const prog = summarizeClaimLiveProgress(items);
    const progBits: string[] = [];
    if (prog?.countLabel) progBits.push(prog.countLabel);
    if (prog && prog.pct !== null) progBits.push(`${Math.round(prog.pct)}%`);
    if (prog?.stage) progBits.push(prog.stage);
    return progBits.length > 0
      ? `${item.title} · ${stateLabel} (${progBits.join(' · ')})`
      : `${item.title} · ${stateLabel}`;
  }
  const names = items.slice(0, 2).map((w) => w.title).join(', ');
  const extra = items.length > 2 ? ` +${items.length - 2}` : '';
  return `${items.length} active: ${names}${extra}`;
}

function summarizeClusterActiveWork(
  nodeIds: readonly string[],
  activeWorkByClaim: ReadonlyMap<string, WorkActivityItem[]>,
): { count: number; state: LiveWorkState } | null {
  let count = 0;
  let anyRunning = false;
  let anyWaiting = false;
  for (const nid of nodeIds) {
    const items = activeWorkByClaim.get(nid);
    const live = resolveClaimLiveState(items);
    if (!live) continue;
    count += 1;
    if (live === 'running') anyRunning = true;
    else anyWaiting = true;
  }
  if (count === 0) return null;
  return { count, state: anyRunning ? 'running' : anyWaiting ? 'waiting_input' : 'running' };
}

function buildHistoryPreviewOverlay(entry: ChangeHistoryEntry): ProposalPreviewOverlay {
  const affectedNodeIds = new Set<string>(entry.affected_nodes ?? []);
  const nodeActionById = new Map<string, PreviewNodeAction>();
  for (const [nid, rawAction] of Object.entries(entry.node_actions ?? {})) {
    affectedNodeIds.add(nid);
    if (
      rawAction === 'added' ||
      rawAction === 'updated' ||
      rawAction === 'removed' ||
      rawAction === 'linked'
    ) {
      nodeActionById.set(nid, rawAction);
    } else {
      nodeActionById.set(nid, 'updated');
    }
  }
  for (const nid of affectedNodeIds) {
    if (!nodeActionById.has(nid)) {
      nodeActionById.set(nid, 'updated');
    }
  }
  return {
    proposalId: `history:${entry.change_id}`,
    affectedNodeIds,
    nodeActionById,
    removedEdgeIds: new Set<string>(),
    addedEdges: [],
    humanOperations: [],
  };
}

function formatRelativeTimestamp(iso: string): string {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return '';
  const diffSec = Math.max(0, Math.round((Date.now() - ms) / 1000));
  if (diffSec < 45) return 'just now';
  const diffMin = Math.round(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.round(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.round(diffHr / 24);
  if (diffDay < 7) return `${diffDay}d ago`;
  return new Date(ms).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function formatHistoryActionLabel(action: string): string {
  if (action === 'apply_proposal') return 'Approved proposal';
  if (action === 'dismiss_proposal') return 'Dismissed proposal';
  const clean = (action || '').trim().replace(/_/g, ' ');
  if (!clean) return 'Updated';
  return clean.charAt(0).toUpperCase() + clean.slice(1);
}

interface MapToastAction {
  label: string;
  onClick: () => void | Promise<void>;
}

interface MapToastState {
  id: number;
  message: string;
  tone: 'neutral' | 'ok' | 'warn';
  action?: MapToastAction;
}

interface ProposalRefreshNotice {
  status: 'already_applied' | 'unapplicable';
  reason: string;
}

interface LightboxFigure {
  src: string;
  title: string;
  name: string;
  path: string;
}

type FilterHighlightKind =
  | 'active'
  | 'verified'
  | 'stale'
  | 'proposed'
  | 'refuted'
  | 'superseded'
  | 'main';

interface FilterHighlightState {
  kind: FilterHighlightKind;
  nodeIds: ReadonlySet<string>;
}

interface FocusConeState {
  activeTier: ZoomTier;
  activeFocusId: string | null;
  selectedNodeId: string | null;
  focusedClusterId: string | null;
  hoveredClusterId: string | null;
  hoveredEdgeId: string | null;
  hoveredEdgeEndpoints: readonly [string, string] | null;
  hoveredClaimEdgeId: string | null;
  nodeIds: ReadonlySet<string> | null;
  edgeIds: ReadonlySet<string> | null;
  filterHighlight: FilterHighlightState | null;
  previewOverlay: ProposalPreviewOverlay | null;
  activeWorkByClaim: ReadonlyMap<string, WorkActivityItem[]>;
  pulsingNodeIds: ReadonlySet<string>;
}

const FocusConeContext = createContext<FocusConeState>({
  activeTier: 'meso',
  activeFocusId: null,
  selectedNodeId: null,
  focusedClusterId: null,
  hoveredClusterId: null,
  hoveredEdgeId: null,
  hoveredEdgeEndpoints: null,
  hoveredClaimEdgeId: null,
  nodeIds: null,
  edgeIds: null,
  filterHighlight: null,
  previewOverlay: null,
  activeWorkByClaim: EMPTY_ACTIVE_WORK_MAP,
  pulsingNodeIds: EMPTY_PULSING_SET,
});

interface OverviewCardData extends Record<string, unknown> {
  label: string;
  summary: ClusterSummary;
  onOpenSection: (clusterId: string) => void;
  onHoverCluster: (clusterId: string | null) => void;
  onContextMenuSection: (
    ev: ReactMouseEvent,
    clusterId: string,
    label: string,
    summary: ClusterSummary,
  ) => void;
}

interface TopicContainerData extends Record<string, unknown> {
  label: string;
  summary: ClusterSummary;
  collapsed: boolean;
  onToggleCollapse: (clusterId: string) => void;
  onFocusContainer: (clusterId: string) => void;
  onHoverCluster: (clusterId: string | null) => void;
  onContextMenuSectionHeader: (
    ev: ReactMouseEvent,
    clusterId: string,
    label: string,
    summary: ClusterSummary,
    collapsed: boolean,
  ) => void;
}

interface ClaimCardData extends Record<string, unknown> {
  claim: GraphNode;
  mode: 'meso' | 'micro';
  clusterId: string | null;
  width: number;
  minHeight: number;
  template: CardTemplate;
  hasPlot: boolean;
  hasHdf5: boolean;
  hasCode: boolean;
  previewSrc: string | null;
  fullSrc: string | null;
  figureName: string;
  figurePath: string;
  onSelectClaim: (claimId: string) => void;
  onHoverClaim: (claimId: string | null) => void;
  onOpenPrimarySource: (claim: GraphNode) => void;
  onOpenSource: (art: ArtifactChip) => void;
  onOpenLightbox: (fig: LightboxFigure) => void;
  onContextMenuClaim: (ev: ReactMouseEvent, claim: GraphNode) => void;
}

type EdgeRole = 'meso-bundle' | 'intra-claim' | 'cross-claim' | 'preview-add';

type HeaderPopover = 'none' | 'changes';
type PresencePhase = 'hidden' | 'entering' | 'open' | 'closing';

function usePresenceTransition(
  isOpen: boolean,
  durationMs: number,
  onExited?: () => void,
): PresencePhase {
  const [phase, setPhase] = useState<PresencePhase>(isOpen ? 'open' : 'hidden');
  const phaseRef = useRef<PresencePhase>(phase);
  phaseRef.current = phase;
  const onExitedRef = useRef(onExited);
  onExitedRef.current = onExited;

  useEffect(() => {
    if (isOpen) {
      if (phaseRef.current === 'open') return;
      setPhase('entering');
      let raf2 = 0;
      const raf1 = requestAnimationFrame(() => {
        raf2 = requestAnimationFrame(() => {
          setPhase('open');
        });
      });
      return () => {
        cancelAnimationFrame(raf1);
        cancelAnimationFrame(raf2);
      };
    }

    if (phaseRef.current === 'hidden') return;
    setPhase('closing');
    const timer = window.setTimeout(() => {
      setPhase('hidden');
      onExitedRef.current?.();
    }, durationMs);
    return () => window.clearTimeout(timer);
  }, [isOpen, durationMs]);

  return phase;
}

const PREVIEW_ACTION_LABELS: Record<PreviewNodeAction, string> = {
  updated: 'Edited',
  added: 'Added',
  removed: 'Removed',
  linked: 'Linked',
};

interface CausalEdgeData extends Record<string, unknown> {
  rawEdgeId: string;
  edge?: GraphEdge;
  sourceTitle?: string;
  targetTitle?: string;
  kind: string;
  labelText: string;
  tooltipText?: string;
  bundleCount?: number;
  bundlePairs?: ReadonlyArray<ClusterEdgePair>;
  isPreviewRemove?: boolean;
  role: EdgeRole;
  clusterId?: string | null;
  sourceClusterId?: string | null;
  targetClusterId?: string | null;
  route?: RoutedEdgePath;
  onHoverEdge?: (edgeId: string | null, endpoints: readonly [string, string] | null) => void;
  onHoverClaimEdge?: (entering: boolean) => void;
  onBundlePillMouseEnter?: (ev: ReactMouseEvent, data: CausalEdgeData) => void;
  onBundlePillMouseMove?: (ev: ReactMouseEvent, data: CausalEdgeData) => void;
  onBundlePillMouseLeave?: (data: CausalEdgeData) => void;
  onBundlePillClick?: (ev: ReactMouseEvent, data: CausalEdgeData) => void;
  onContextMenuEdge?: (
    ev: ReactMouseEvent,
    edge: GraphEdge,
    sourceTitle: string,
    targetTitle: string,
    relationLabel: string,
  ) => void;
}

interface EdgeTooltipState {
  edgeId: string;
  pinned: boolean;
  x: number;
  y: number;
  role: EdgeRole;
  edge?: GraphEdge;
  kind: string;
  relationLabel: string;
  sourceTitle: string;
  targetTitle: string;
  note?: string;
  bundlePairs?: ReadonlyArray<ClusterEdgePair>;
  bundleCount?: number;
  isPreviewRemove?: boolean;
}

const LEGEND_STORAGE_KEY = 'lemmata-map-show-legend';
const INSPECTOR_WIDTH_PX = 402;
const INSPECTOR_TRANSITION_MS = 190;
const LEGEND_TRANSITION_MS = 170;
const SNAP_COOLDOWN_MS = 380;

function detectMacPlatform(): boolean {
  if (typeof navigator === 'undefined') return true;
  const plat = `${navigator.platform ?? ''} ${navigator.userAgent ?? ''}`;
  return /Mac|iPhone|iPad|iPod/i.test(plat);
}

function accessBoolStorage(key: string, action: 'get' | 'set', value?: boolean): boolean | null {
  try {
    if (action === 'set' && typeof value === 'boolean') {
      localStorage.setItem(key, value ? '1' : '0');
      return value;
    }
    const raw = localStorage.getItem(key);
    if (raw === '1') return true;
    if (raw === '0') return false;
    return null;
  } catch {
    // Sandboxed VS Code webviews throw SecurityError on localStorage access.
    return null;
  }
}

type SemanticEdgeCategory = 'dependency' | 'supports' | 'refutes' | 'supersedes';

function getEdgeSemanticCategory(kind: string): SemanticEdgeCategory {
  if (kind === 'refutes') return 'refutes';
  if (kind === 'supports') return 'supports';
  if (kind === 'supersedes') return 'supersedes';
  return 'dependency';
}

function activeEdgeColor(kind: string): string {
  switch (getEdgeSemanticCategory(kind)) {
    case 'refutes':
      return 'var(--ep-refuted)';
    case 'supports':
      return 'var(--edge-supports)';
    case 'supersedes':
      return 'var(--edge-supersedes)';
    default:
      return 'var(--edge-active)';
  }
}

function edgeStrokeDasharray(kind: string): string | undefined {
  switch (getEdgeSemanticCategory(kind)) {
    case 'supports':
      return '2 3.5';
    case 'refutes':
    case 'supersedes':
      return '5 4';
    default:
      return undefined;
  }
}

function edgeArrowMarkerForColor(color: string): string | undefined {
  switch (color) {
    case 'var(--brand)':
      return 'url(#wb-arrow-brand)';
    case 'var(--edge-incoming)':
      return 'url(#wb-arrow-incoming)';
    case 'var(--ep-verified)':
      return 'url(#wb-arrow-verified)';
    case 'var(--edge-supports)':
      return 'url(#wb-arrow-supports)';
    case 'var(--ep-refuted)':
      return 'url(#wb-arrow-refuted)';
    case 'var(--edge-supersedes)':
      return 'url(#wb-arrow-supersedes)';
    case 'var(--edge-active)':
      return 'url(#wb-arrow-active)';
    case 'var(--edge-macro)':
      return 'url(#wb-arrow-macro)';
    default:
      return undefined;
  }
}

function formatEdgeRelationHeading(label: string): string {
  const clean = (label || '').trim();
  if (!clean) return 'Relates to';
  return clean.charAt(0).toUpperCase() + clean.slice(1);
}

function formatSemanticKindCount(kind: string, count: number): string {
  switch (kind) {
    case 'depends_on':
      return `${count} req`;
    case 'assumes':
      return `${count} assumed`;
    case 'derived_from':
      return `${count} yields`;
    case 'supports':
      return count === 1 ? '1 support' : `${count} supports`;
    case 'refutes':
      return `${count} refutes`;
    case 'visualizes':
    case 'cites':
      return count === 1 ? '1 soft ref' : `${count} soft refs`;
    case 'valid_in':
      return count === 1 ? '1 regime' : `${count} regimes`;
    case 'supersedes':
      return `${count} superseded`;
    default:
      return `${count} ${formatEdgeKind(kind)}`;
  }
}

function formatBundleKindsSummary(
  kindCounts: Record<string, number>,
  totalCount: number,
  srcSectionIdx?: number,
  tgtSectionIdx?: number,
): string {
  const entries = Object.entries(kindCounts).sort((a, b) => {
    if (b[1] !== a[1]) return b[1] - a[1];
    return a[0].localeCompare(b[0]);
  });
  const prefix =
    typeof srcSectionIdx === 'number' && typeof tgtSectionIdx === 'number'
      ? `§${srcSectionIdx}→§${tgtSectionIdx} · `
      : '';
  if (entries.length === 0) return `${prefix}${totalCount} req`;
  const parts = entries.slice(0, 2).map(([k, n]) => formatSemanticKindCount(k, n));
  if (entries.length > 2) {
    const rest = entries.slice(2).reduce((acc, [, n]) => acc + n, 0);
    parts.push(`+${rest}`);
  }
  return `${prefix}${parts.join(' · ')}`;
}

function formatBundleTooltip(pairs: readonly ClusterEdgePair[], totalCount: number): string {
  if (pairs.length === 0) return '';
  const lines = pairs.map((p) => {
    const src = stripLatexToAccessibleText(p.sourceTitle);
    const tgt = stripLatexToAccessibleText(p.targetTitle);
    const verb = formatFlowEdgeKind(p.kind, BACKWARD_DEPENDENCY_KINDS.has(p.kind));
    return `${src} → ${tgt} (${verb})`;
  });
  if (totalCount > pairs.length) {
    lines.push(`+${totalCount - pairs.length} more`);
  }
  return lines.join('\n');
}

function formatLinkDirectionBadge(inLinks: number, outLinks: number): string | null {
  if (inLinks <= 0 && outLinks <= 0) return null;
  if (inLinks > 0 && outLinks > 0) return `${inLinks} in · ${outLinks} out`;
  if (inLinks > 0) return `${inLinks} in`;
  return `${outLinks} out`;
}

function projectPointOntoPolyline(
  pts: readonly RoutePoint[],
  targetX: number,
  targetY: number,
  cornerPad = 14,
): { x: number; y: number } {
  if (pts.length === 0) return { x: targetX, y: targetY };
  if (pts.length === 1) return { x: pts[0].x, y: pts[0].y };

  let bestX = pts[0].x;
  let bestY = pts[0].y;
  let bestDistSq = Infinity;

  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i];
    const b = pts[i + 1];
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const lenSq = dx * dx + dy * dy;
    if (lenSq < 1e-4) continue;
    const len = Math.sqrt(lenSq);
    const padT = len > cornerPad * 2.5 ? cornerPad / len : 0.25;
    const rawT = ((targetX - a.x) * dx + (targetY - a.y) * dy) / lenSq;
    const t = clamp(rawT, padT, 1 - padT);
    const px = a.x + dx * t;
    const py = a.y + dy * t;
    const distSq = (px - targetX) * (px - targetX) + (py - targetY) * (py - targetY);
    if (distSq < bestDistSq) {
      bestDistSq = distSq;
      bestX = px;
      bestY = py;
    }
  }
  return { x: Math.round(bestX), y: Math.round(bestY) };
}

function buildRoundedOrthogonalPath(
  route: RoutedEdgePath,
  sourceX: number,
  sourceY: number,
  targetX: number,
  targetY: number,
  radius = 12,
): { path: string; labelX: number; labelY: number } {
  const pts: RoutePoint[] = route.points.map((p) => ({ x: p.x, y: p.y }));
  if (pts.length < 2) {
    return {
      path: `M ${sourceX} ${sourceY} L ${targetX} ${targetY}`,
      labelX: Math.round((sourceX + targetX) / 2),
      labelY: Math.round((sourceY + targetY) / 2),
    };
  }

  if (!route.fixedEndpoints) {
    const p0 = pts[0];
    const p1 = pts[1];
    if (Math.abs(p0.y - p1.y) < 2 && Math.abs(p1.x - p0.x) > 4) {
      pts[0] = { x: sourceX, y: sourceY };
      pts[1] = { x: p1.x, y: sourceY };
    } else {
      pts[0] = { x: sourceX, y: sourceY };
    }

    const lastIdx = pts.length - 1;
    const pn = pts[lastIdx];
    const pPrev = pts[lastIdx - 1];
    if (Math.abs(pn.y - pPrev.y) < 2 && Math.abs(pn.x - pPrev.x) > 4) {
      pts[lastIdx] = { x: targetX, y: targetY };
      pts[lastIdx - 1] = { x: pPrev.x, y: targetY };
    } else {
      pts[lastIdx] = { x: targetX, y: targetY };
    }
  }

  const clean: RoutePoint[] = [pts[0]];
  for (let i = 1; i < pts.length; i++) {
    const prev = clean[clean.length - 1];
    if (Math.hypot(pts[i].x - prev.x, pts[i].y - prev.y) >= 1) {
      clean.push(pts[i]);
    }
  }
  if (clean.length < 2) {
    return {
      path: `M ${sourceX} ${sourceY} L ${targetX} ${targetY}`,
      labelX: Math.round((sourceX + targetX) / 2),
      labelY: Math.round((sourceY + targetY) / 2),
    };
  }

  let d = `M ${clean[0].x} ${clean[0].y}`;
  for (let i = 1; i < clean.length - 1; i++) {
    const prev = clean[i - 1];
    const curr = clean[i];
    const next = clean[i + 1];

    const v1x = curr.x - prev.x;
    const v1y = curr.y - prev.y;
    const len1 = Math.hypot(v1x, v1y);

    const v2x = next.x - curr.x;
    const v2y = next.y - curr.y;
    const len2 = Math.hypot(v2x, v2y);

    if (len1 < 1 || len2 < 1) {
      d += ` L ${curr.x} ${curr.y}`;
      continue;
    }

    const r = Math.min(radius, len1 / 2, len2 / 2);
    const sx = curr.x - (v1x / len1) * r;
    const sy = curr.y - (v1y / len1) * r;
    const ex = curr.x + (v2x / len2) * r;
    const ey = curr.y + (v2y / len2) * r;
    d += ` L ${sx} ${sy} Q ${curr.x} ${curr.y} ${ex} ${ey}`;
  }
  const end = clean[clean.length - 1];
  d += ` L ${end.x} ${end.y}`;

  const projected = projectPointOntoPolyline(clean, route.labelX, route.labelY, radius + 2);
  return { path: d, labelX: projected.x, labelY: projected.y };
}

const TopicStatusPills = memo(function TopicStatusPills({
  summary,
  className = '',
}: {
  summary: ClusterSummary;
  className?: string;
}) {
  const focus = useContext(FocusConeContext);
  const activeSummary = summarizeClusterActiveWork(summary.nodeIds, focus.activeWorkByClaim);

  return (
    <div className={`wb-topic-pills ${className}`.trim()}>
      {activeSummary && (
        <span
          className={`wb-ep-pill wb-ep-active ${
            activeSummary.state === 'waiting_input' ? 'is-waiting' : ''
          } wb-num`}
        >
          <span
            className={`wb-live-ring wb-live-ring-sm ${
              activeSummary.state === 'waiting_input'
                ? 'wb-live-ring-waiting'
                : 'wb-live-ring-running'
            }`}
            aria-hidden="true"
          />
          {activeSummary.count} {activeSummary.state === 'waiting_input' ? 'waiting' : 'running'}
        </span>
      )}
      {summary.priorityCounts.core > 0 && (
        <span className="wb-ep-pill wb-ep-core wb-num">
          <span className="wb-core-mark" aria-hidden="true" />
          {summary.priorityCounts.core} core
        </span>
      )}
      {summary.counts.verified > 0 && (
        <span className="wb-ep-pill wb-ep-verified wb-num">
          <span className="wb-dot wb-dot-verified" aria-hidden="true" />
          {summary.counts.verified} verified
        </span>
      )}
      {summary.counts.stale > 0 && (
        <span className="wb-ep-pill wb-ep-stale wb-num">
          <span className="wb-dot wb-dot-stale" aria-hidden="true" />
          {summary.counts.stale} stale
        </span>
      )}
      {summary.counts.proposed > 0 && (
        <span className="wb-ep-pill wb-ep-proposed wb-num">
          <span className="wb-dot wb-dot-proposed" aria-hidden="true" />
          {summary.counts.proposed} proposed
        </span>
      )}
      {summary.counts.refuted > 0 && (
        <span className="wb-ep-pill wb-ep-refuted wb-num">
          <span className="wb-dot wb-dot-refuted" aria-hidden="true" />
          {summary.counts.refuted} refuted
        </span>
      )}
      {summary.counts.superseded > 0 && (
        <span className="wb-ep-pill wb-ep-superseded wb-num">
          <span className="wb-dot wb-dot-superseded" aria-hidden="true" />
          {summary.counts.superseded} superseded
        </span>
      )}
    </div>
  );
});

const OverviewCardNode = memo(function OverviewCardNode({
  id,
  data,
}: NodeProps<Node<OverviewCardData, 'overviewCard'>>) {
  const { label, summary, onOpenSection, onHoverCluster, onContextMenuSection } = data;
  const focus = useContext(FocusConeContext);
  const previewOverlay = focus.previewOverlay;
  const previewAffected =
    previewOverlay !== null &&
    summary.nodeIds.some((nid) => previewOverlay.affectedNodeIds.has(nid));
  const previewDimmed = previewOverlay !== null && !previewAffected;
  const filterHighlight = previewOverlay === null ? focus.filterHighlight : null;
  const filterActive =
    filterHighlight !== null &&
    summary.nodeIds.some((nid) => filterHighlight.nodeIds.has(nid));
  const filterDimmed = filterHighlight !== null && !filterActive;
  const activeCluster = focus.hoveredClusterId ?? focus.focusedClusterId;
  const edgeEndpointActive =
    focus.hoveredEdgeEndpoints !== null &&
    (focus.hoveredEdgeEndpoints[0] === id || focus.hoveredEdgeEndpoints[1] === id);
  const hasHighlight =
    previewOverlay === null &&
    filterHighlight === null &&
    (activeCluster !== null || focus.hoveredEdgeEndpoints !== null);
  const isActive =
    previewOverlay === null &&
    filterHighlight === null &&
    (activeCluster === id || edgeEndpointActive);
  const isDimmed = hasHighlight && !isActive;
  const accessibleLabel = stripLatexToAccessibleText(label);
  const linkBadge = formatLinkDirectionBadge(summary.inLinks, summary.outLinks);

  return (
    <div
      className="wb-topic-container wb-overview-card nodrag"
      role="button"
      tabIndex={0}
      aria-label={`Open section ${summary.sectionIndex}: ${accessibleLabel} (${formatClaimCount(summary.total)})`}
      data-cluster-id={id}
      data-overview-active={isActive ? 'true' : undefined}
      data-overview-dimmed={isDimmed ? 'true' : undefined}
      data-filter-highlight={filterActive ? filterHighlight!.kind : undefined}
      data-filter-dimmed={filterDimmed ? 'true' : undefined}
      data-preview-affected={previewAffected ? 'true' : undefined}
      data-preview-dimmed={previewDimmed ? 'true' : undefined}
      onClick={(e) => {
        e.stopPropagation();
        onOpenSection(id);
      }}
      onContextMenu={(e) => {
        e.preventDefault();
        e.stopPropagation();
        onContextMenuSection(e, id, label, summary);
      }}
      onMouseEnter={() => onHoverCluster(id)}
      onMouseLeave={() => onHoverCluster(null)}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          e.stopPropagation();
          onOpenSection(id);
        }
      }}
    >
      <Handle type="target" position={Position.Left} className="wb-handle-hidden" />
      <Handle type="source" position={Position.Right} className="wb-handle-hidden" />

      <div className="wb-overview-top">
        <span className="wb-topic-section-badge wb-num" aria-hidden="true">
          §{summary.sectionIndex}
        </span>
        <span className="wb-overview-count wb-num">{formatClaimCount(summary.total)}</span>
      </div>

      <div className="wb-topic-title wb-overview-title">
        <MathText text={label} inlineOnly htmlOnly />
      </div>

      {summary.highlights.length > 0 && (
        <ul className="wb-overview-highlights" aria-label="Key findings">
          {summary.highlights.map((h) => (
            <li key={h.id} className="wb-overview-highlight">
              <span className={`wb-dot wb-dot-${h.status}`} aria-hidden="true" />
              <span className="wb-overview-highlight-text">
                {h.priority === 'core' && h.spineOrder !== null && (
                  <span className="wb-overview-spine wb-num">#{h.spineOrder} </span>
                )}
                <MathText text={h.title} inlineOnly htmlOnly />
              </span>
            </li>
          ))}
          {summary.total > summary.highlights.length && (
            <li className="wb-overview-more wb-num">
              +{summary.total - summary.highlights.length} more
            </li>
          )}
        </ul>
      )}

      <div className="wb-overview-bottom">
        <TopicStatusPills summary={summary} />
        {linkBadge && <span className="wb-overview-links wb-num">{linkBadge}</span>}
      </div>
    </div>
  );
});

const TopicContainerNode = memo(function TopicContainerNode({
  id,
  data,
}: NodeProps<Node<TopicContainerData, 'topicContainer'>>) {
  const {
    label,
    summary,
    collapsed,
    onToggleCollapse,
    onFocusContainer,
    onHoverCluster,
    onContextMenuSectionHeader,
  } = data;
  const focus = useContext(FocusConeContext);
  const previewOverlay = focus.previewOverlay;
  const previewDimmed =
    previewOverlay !== null &&
    !summary.nodeIds.some((nid) => previewOverlay.affectedNodeIds.has(nid));
  const filterHighlight = previewOverlay === null ? focus.filterHighlight : null;
  const filterHasMatch =
    filterHighlight !== null &&
    summary.nodeIds.some((nid) => filterHighlight.nodeIds.has(nid));
  const filterDimmed = filterHighlight !== null && !filterHasMatch;
  const focusDimmed =
    previewOverlay === null &&
    filterHighlight === null &&
    focus.nodeIds !== null &&
    !summary.nodeIds.some((nid) => focus.nodeIds!.has(nid));
  const sectionFocused =
    previewOverlay === null && filterHighlight === null && focus.focusedClusterId === id;
  const sectionDimmed =
    previewOverlay === null &&
    filterHighlight === null &&
    focus.nodeIds === null &&
    focus.focusedClusterId !== null &&
    focus.focusedClusterId !== id;
  const accessibleLabel = stripLatexToAccessibleText(label);

  return (
    <div
      className={`wb-topic-container ${collapsed ? 'wb-topic-compact' : 'wb-topic-expanded'}`}
      data-cluster-id={id}
      data-collapsed={collapsed ? 'true' : undefined}
      data-focus-dimmed={focusDimmed ? 'true' : undefined}
      data-section-focused={sectionFocused ? 'true' : undefined}
      data-section-dimmed={sectionDimmed ? 'true' : undefined}
      data-filter-highlight={collapsed && filterHasMatch ? filterHighlight!.kind : undefined}
      data-filter-dimmed={filterDimmed ? 'true' : undefined}
      data-preview-dimmed={previewDimmed ? 'true' : undefined}
      onDoubleClick={(e) => {
        e.stopPropagation();
        onFocusContainer(id);
      }}
      onContextMenu={
        collapsed
          ? (e) => {
              e.preventDefault();
              e.stopPropagation();
              onContextMenuSectionHeader(e, id, label, summary, collapsed);
            }
          : undefined
      }
    >
      <Handle type="target" position={Position.Left} className="wb-handle-hidden" />
      <Handle type="source" position={Position.Right} className="wb-handle-hidden" />

      <div
        className="wb-topic-header"
        onMouseEnter={() => onHoverCluster(id)}
        onMouseLeave={() => onHoverCluster(null)}
        onContextMenu={(e) => {
          e.preventDefault();
          e.stopPropagation();
          onContextMenuSectionHeader(e, id, label, summary, collapsed);
        }}
      >
        <button
          type="button"
          className="wb-topic-toggle nodrag"
          aria-label={collapsed ? `Expand ${accessibleLabel}` : `Collapse ${accessibleLabel}`}
          onClick={(e) => {
            e.stopPropagation();
            onToggleCollapse(id);
          }}
        >
          {collapsed ? '▸' : '▾'}
        </button>
        <span className="wb-topic-section-badge wb-num" aria-hidden="true">
          §{summary.sectionIndex}
        </span>
        <button
          type="button"
          className="wb-topic-title-btn nodrag"
          aria-label={`Focus section ${summary.sectionIndex}: ${accessibleLabel}`}
          title={`Focus section: ${accessibleLabel}`}
          onClick={(e) => {
            e.stopPropagation();
            onFocusContainer(id);
          }}
        >
          <span className="wb-topic-title">
            <MathText text={label} inlineOnly htmlOnly />
          </span>
        </button>
        <span className="wb-topic-count wb-num">
          {formatClaimCount(summary.total)}
          {!collapsed && summary.priorityCounts.core > 0
            ? ` · ${summary.priorityCounts.core} core`
            : ''}
        </span>
      </div>

      {collapsed && <TopicStatusPills summary={summary} />}
    </div>
  );
});

const ClaimCardNode = memo(function ClaimCardNode({
  data,
}: NodeProps<Node<ClaimCardData, 'claimCard'>>) {
  const {
    claim,
    mode,
    clusterId,
    width,
    minHeight,
    template,
    hasPlot,
    hasHdf5,
    hasCode,
    previewSrc,
    fullSrc,
    figureName,
    figurePath,
    onSelectClaim,
    onHoverClaim,
    onOpenPrimarySource,
    onOpenSource,
    onOpenLightbox,
    onContextMenuClaim,
  } = data;

  const focus = useContext(FocusConeContext);
  const previewOverlay = focus.previewOverlay;
  const previewAction = previewOverlay?.nodeActionById.get(claim.id) ?? null;
  const previewDimmed = previewOverlay !== null && previewAction === null;
  const filterHighlight = previewOverlay === null ? focus.filterHighlight : null;
  const filterActive = filterHighlight !== null && filterHighlight.nodeIds.has(claim.id);
  const filterDimmed = filterHighlight !== null && !filterActive;
  const selected = focus.selectedNodeId === claim.id;
  const focusActive =
    previewOverlay === null &&
    filterHighlight === null &&
    focus.nodeIds !== null &&
    focus.nodeIds.has(claim.id);
  const focusDimmed =
    previewOverlay === null &&
    filterHighlight === null &&
    focus.nodeIds !== null &&
    !focusActive;
  const sectionDimmed =
    previewOverlay === null &&
    filterHighlight === null &&
    focus.nodeIds === null &&
    focus.focusedClusterId !== null &&
    clusterId !== focus.focusedClusterId;
  const claimActiveWork = focus.activeWorkByClaim.get(claim.id);
  const liveState = resolveClaimLiveState(claimActiveWork);
  const liveProgress = summarizeClaimLiveProgress(claimActiveWork);
  const liveTooltip = liveState && claimActiveWork ? formatLiveWorkTooltip(claimActiveWork) : '';
  const isJustChanged = focus.pulsingNodeIds.has(claim.id);
  const priority = normalizeClaimPriority(claim.priority);
  const priorityLabel = formatClaimPriorityLabel(priority, claim.spine_order);
  const claimKind = normalizeClaimKind(claim.kind);
  const kindLabel = formatClaimKindLabel(claimKind);
  const statusText = formatStatusLabel(claim.status);
  const spec = CARD_TEMPLATE_SPECS[template];

  const mesoTitle = claim.title.trim();
  const microTitle = mode === 'micro' ? claim.title.trim() : '';
  const microBody = useMemo(
    () => (mode === 'micro' ? selectCardBodyText(claim) : ''),
    [mode, claim],
  );
  const microRegimeChips = useMemo(
    () => (mode === 'micro' ? (claim.regime_chips ?? []).slice(0, spec.maxRegimeChips) : []),
    [mode, claim.regime_chips, spec.maxRegimeChips],
  );
  const microSourceChips = useMemo(
    () => (mode === 'micro' ? extractCardSourceArtifacts(claim, spec.maxArtifacts) : []),
    [mode, claim, spec.maxArtifacts],
  );

  const attachIcons =
    hasPlot || hasHdf5 || hasCode ? (
      <div className="wb-claim-icons" aria-hidden="true">
        {hasPlot && (
          <svg width="11" height="11" viewBox="0 0 16 16" fill="none" className="wb-attach-icon">
            <rect x="2" y="2.5" width="12" height="11" rx="1.8" stroke="currentColor" strokeWidth="1.4" />
            <path d="M4.2 10.8L6.8 8.1L8.9 10L11.8 6.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
        {hasHdf5 && (
          <svg width="11" height="11" viewBox="0 0 16 16" fill="none" className="wb-attach-icon">
            <ellipse cx="8" cy="4.2" rx="5" ry="2" stroke="currentColor" strokeWidth="1.3" />
            <path d="M3 4.2V11.8C3 12.9 5.24 13.8 8 13.8C10.76 13.8 13 12.9 13 11.8V4.2" stroke="currentColor" strokeWidth="1.3" />
          </svg>
        )}
        {hasCode && (
          <svg width="11" height="11" viewBox="0 0 16 16" fill="none" className="wb-attach-icon">
            <path d="M5.5 4.8L2.5 8L5.5 11.2M10.5 4.8L13.5 8L10.5 11.2" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
      </div>
    ) : null;

  const statusIndicator = liveState ? (
    <span
      className={`wb-live-badge ${
        liveState === 'waiting_input' ? 'wb-live-badge-waiting' : 'wb-live-badge-running'
      } wb-num`}
      title={liveTooltip}
      aria-label={liveTooltip || (liveState === 'waiting_input' ? 'Waiting' : 'Running')}
    >
      <span
        className={`wb-live-ring wb-live-ring-sm ${
          liveState === 'waiting_input' ? 'wb-live-ring-waiting' : 'wb-live-ring-running'
        }`}
        aria-hidden="true"
      />
      <span>{liveState === 'waiting_input' ? 'Waiting' : 'Running'}</span>
      {liveProgress && liveProgress.pct !== null && (
        <span className="wb-live-badge-pct">{Math.round(liveProgress.pct)}%</span>
      )}
    </span>
  ) : (
    <span className={`wb-dot wb-dot-${claim.status}`} title={statusText} aria-hidden="true" />
  );

  const liveProgressStrip =
    liveState && liveProgress ? (
      <div className="wb-claim-progress" title={liveTooltip}>
        <div
          className="wb-claim-progress-track"
          role="progressbar"
          aria-label={liveTooltip || 'Claim run progress'}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={liveProgress.pct !== null ? Math.round(liveProgress.pct) : undefined}
        >
          {liveProgress.pct !== null ? (
            <div
              className={`wb-claim-progress-fill ${
                liveState === 'waiting_input' ? 'is-waiting' : 'is-running'
              }`}
              style={{ width: `${Math.max(4, Math.min(100, liveProgress.pct))}%` }}
            />
          ) : (
            <div className="wb-claim-progress-fill is-running wb-progress-indeterminate" />
          )}
        </div>
        {(liveProgress.countLabel || liveProgress.stage || liveProgress.elapsedLabel) && (
          <div className="wb-claim-progress-meta wb-num">
            {liveProgress.countLabel && <span>{liveProgress.countLabel}</span>}
            {liveProgress.stage && (
              <span className="wb-claim-progress-stage wb-truncate">{liveProgress.stage}</span>
            )}
            {liveProgress.elapsedLabel && (
              <span className="wb-claim-progress-elapsed">{liveProgress.elapsedLabel}</span>
            )}
          </div>
        )}
      </div>
    ) : null;

  const renderMesoFace = () => (
    <div className="wb-claim-meso-face">
      <div className="wb-claim-meta-row">
        {statusIndicator}
        <span className={`wb-kind-pill wb-kind-${claimKind}`}>{kindLabel}</span>
        {priority === 'core' && (
          <span className="wb-prio-pill wb-prio-core wb-num">{priorityLabel}</span>
        )}
        {attachIcons}
      </div>
      <div className="wb-claim-title">
        <MathText text={mesoTitle} inlineOnly htmlOnly />
      </div>
      {liveProgressStrip}
    </div>
  );

  const renderMicroContent = () => {
    const microHeadEl = (
      <>
        <div className="wb-micro-head">
          {statusIndicator}
          <span className={`wb-kind-pill wb-kind-${claimKind}`}>{kindLabel}</span>
          <span className="wb-micro-status wb-num">
            <span className={`wb-prio-text-${priority}`}>{priorityLabel}</span>
            <span className="wb-micro-status-ep"> · {statusText}</span>
          </span>
          {attachIcons}
        </div>
        {liveProgressStrip}
      </>
    );

    const microTitleEl = (
      <div className="wb-micro-title">
        <MathText text={microTitle} inlineOnly htmlOnly />
      </div>
    );

    const microBodyEl = microBody ? (
      <div className="wb-claim-micro-text">
        <MathText text={microBody} inlineOnly htmlOnly />
      </div>
    ) : null;

    const microChipsEl =
      microRegimeChips.length > 0 ? (
        <div className="wb-micro-chips">
          {microRegimeChips.map((chip, idx) => (
            <span key={`r-${idx}`} className="wb-micro-chip wb-num">
              <MathText text={chip} inlineOnly htmlOnly />
            </span>
          ))}
        </div>
      ) : null;

    const microArtifactsEl =
      microSourceChips.length > 0 ? (
        <div className="wb-micro-artifacts">
          {microSourceChips.map((art, idx) => {
            const chipText = formatSourceLocation(art);
            const roleLabel = formatSourceRoleLabel(art.role, art.path ?? art.target, art.kind);
            const locHint = formatSourcePathLine(art);
            const tooltip = `${roleLabel} · ${locHint}`;
            if (art.kind === 'paper' && art.target.startsWith('http')) {
              return (
                <a
                  key={`a-${idx}`}
                  href={art.target}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="wb-micro-artifact-btn nodrag"
                  title={tooltip}
                  onClick={(e) => e.stopPropagation()}
                >
                  {chipText}
                </a>
              );
            }
            return (
              <button
                key={`a-${idx}`}
                type="button"
                className="wb-micro-artifact-btn nodrag"
                title={tooltip}
                onClick={(e) => {
                  e.stopPropagation();
                  onOpenSource(art);
                }}
              >
                {chipText}
              </button>
            );
          })}
        </div>
      ) : null;

    const renderFigureMat = (variantClass: string) =>
      previewSrc ? (
        <button
          type="button"
          className={`wb-micro-fig-mat wb-micro-fig-btn nodrag ${variantClass}`}
          aria-label={`Inspect full-resolution figure: ${figureName || stripLatexToAccessibleText(claim.title)}`}
          title="Click to inspect full-resolution figure"
          onClick={(e) => {
            e.stopPropagation();
            onOpenLightbox({
              src: fullSrc || previewSrc,
              title: claim.title,
              name: figureName,
              path: figurePath,
            });
          }}
        >
          <img
            src={previewSrc}
            alt={stripLatexToAccessibleText(`Figure for ${claim.title}`)}
            className="wb-micro-fig-img"
            decoding="async"
          />
        </button>
      ) : null;

    switch (template) {
      case 'statement_only':
        return (
          <div className="wb-micro-stack wb-micro-statement">
            {microHeadEl}
            {microTitleEl}
            {microBodyEl}
            {microArtifactsEl}
          </div>
        );
      case 'regime_summary':
        return (
          <div className="wb-micro-stack wb-micro-regime">
            <div className="wb-micro-regime-top">
              {microHeadEl}
              {microTitleEl}
              {microBodyEl}
            </div>
            {(microChipsEl || microArtifactsEl) && (
              <div className="wb-micro-regime-band">
                {microChipsEl}
                {microArtifactsEl}
              </div>
            )}
          </div>
        );
      case 'figure_split':
        return (
          <div className="wb-micro-split">
            <div className="wb-micro-split-left">
              {microHeadEl}
              {microTitleEl}
              {microBodyEl}
              {microChipsEl}
              {microArtifactsEl}
            </div>
            {previewSrc && (
              <div className="wb-micro-split-right">
                {renderFigureMat('wb-micro-fig-split')}
              </div>
            )}
          </div>
        );
      case 'figure_wide':
        return (
          <div className="wb-micro-stack wb-micro-wide">
            <div className="wb-micro-top-bar">
              {microHeadEl}
              {microTitleEl}
            </div>
            {renderFigureMat('wb-micro-fig-wide')}
            {(microBodyEl || microChipsEl || microArtifactsEl) && (
              <div className="wb-micro-bottom-strip">
                {microBodyEl}
                {microChipsEl}
                {microArtifactsEl}
              </div>
            )}
          </div>
        );
      case 'figure_focus':
        return (
          <div className="wb-micro-stack wb-micro-focus">
            <div className="wb-micro-top-bar">
              {microHeadEl}
              {microTitleEl}
            </div>
            {renderFigureMat('wb-micro-fig-focus')}
            {(microBodyEl || microChipsEl || microArtifactsEl) && (
              <div className="wb-micro-caption-strip">
                {microBodyEl}
                {microChipsEl}
                {microArtifactsEl}
              </div>
            )}
          </div>
        );
    }
  };

  return (
    <div
      className={`wb-claim-card nodrag wb-claim-mode-${mode} ${selected ? 'is-selected' : ''} ${previewSrc && mode === 'micro' ? 'has-thumb' : 'no-thumb'}`}
      data-claim-id={claim.id}
      data-card-template={mode === 'micro' ? template : 'map_compact'}
      data-status={claim.status}
      data-priority={priority}
      data-kind={claimKind}
      data-focus-active={focusActive ? 'true' : undefined}
      data-focus-dimmed={focusDimmed ? 'true' : undefined}
      data-section-dimmed={sectionDimmed ? 'true' : undefined}
      data-filter-highlight={filterActive ? filterHighlight!.kind : undefined}
      data-filter-dimmed={filterDimmed ? 'true' : undefined}
      data-preview-action={previewAction ?? undefined}
      data-preview-dimmed={previewDimmed ? 'true' : undefined}
      data-live-state={liveState ?? undefined}
      data-just-changed={isJustChanged ? 'true' : undefined}
      style={{ width, minHeight }}
      onClick={(e) => {
        e.stopPropagation();
        onSelectClaim(claim.id);
      }}
      onContextMenu={(e) => {
        e.preventDefault();
        e.stopPropagation();
        onContextMenuClaim(e, claim);
      }}
      onMouseEnter={() => onHoverClaim(claim.id)}
      onMouseLeave={() => onHoverClaim(null)}
      onDoubleClick={(e) => {
        e.stopPropagation();
        onOpenPrimarySource(claim);
      }}
    >
      <Handle type="target" position={Position.Left} className="wb-handle-hidden" />
      <Handle type="source" position={Position.Right} className="wb-handle-hidden" />
      {previewAction && (
        <span className={`wb-preview-corner-tag is-${previewAction}`}>
          {PREVIEW_ACTION_LABELS[previewAction]}
        </span>
      )}
      {mode === 'meso' ? renderMesoFace() : renderMicroContent()}
    </div>
  );
});

const CausalEdge = memo(function CausalEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  markerEnd,
  data,
}: EdgeProps<Edge<CausalEdgeData, 'causalEdge'>>) {
  const focus = useContext(FocusConeContext);
  const role: EdgeRole = data?.role ?? 'intra-claim';
  const isMesoBundle = role === 'meso-bundle';
  const isPreviewAdd = role === 'preview-add';
  const isMacro = focus.activeTier === 'macro';
  const rawEdgeId = data?.rawEdgeId ?? id;
  const hasPreview = focus.previewOverlay !== null;
  const isPreviewRemove =
    !isMesoBundle && !isPreviewAdd && Boolean(focus.previewOverlay?.removedEdgeIds.has(rawEdgeId));
  const previewDimmed = hasPreview && !isPreviewAdd && !isPreviewRemove;
  const filterHighlight = !hasPreview ? focus.filterHighlight : null;
  const filterDimmed =
    filterHighlight !== null &&
    (isMesoBundle
      ? true
      : !data?.edge ||
        !filterHighlight.nodeIds.has(data.edge.source) ||
        !filterHighlight.nodeIds.has(data.edge.target));
  const hasClaimFocus = !hasPreview && focus.edgeIds !== null;
  const focusActive = !isMesoBundle && !isPreviewAdd && hasClaimFocus && focus.edgeIds!.has(rawEdgeId);
  const focusDimmed = hasClaimFocus && (isMesoBundle || !focusActive);

  const activeCluster = focus.hoveredClusterId ?? focus.focusedClusterId;
  const isHoveredEdge = isMesoBundle && !hasPreview && focus.hoveredEdgeId === rawEdgeId;
  const bundleIncident =
    isMesoBundle &&
    !hasPreview &&
    (isHoveredEdge ||
      (focus.hoveredEdgeId === null &&
        activeCluster !== null &&
        (data?.sourceClusterId === activeCluster || data?.targetClusterId === activeCluster)));
  const bundleDimmedByCluster =
    isMesoBundle &&
    !hasPreview &&
    ((focus.hoveredEdgeId !== null && !isHoveredEdge) ||
      (focus.hoveredEdgeId === null && activeCluster !== null && !bundleIncident));
  const bundleIncoming =
    bundleIncident &&
    !isHoveredEdge &&
    activeCluster !== null &&
    data?.targetClusterId === activeCluster &&
    data?.sourceClusterId !== activeCluster;

  const sectionDimmed =
    !hasPreview &&
    !hasClaimFocus &&
    !isMacro &&
    focus.focusedClusterId !== null &&
    (isMesoBundle
      ? data?.sourceClusterId !== focus.focusedClusterId &&
        data?.targetClusterId !== focus.focusedClusterId
      : data?.clusterId !== focus.focusedClusterId);

  if (role === 'cross-claim' && !focusActive && !isPreviewRemove) {
    return null;
  }

  let edgePath: string;
  let labelX: number;
  let labelY: number;

  if (data?.route && data.route.points.length >= 2) {
    const built = buildRoundedOrthogonalPath(
      data.route,
      sourceX,
      sourceY,
      targetX,
      targetY,
      12,
    );
    edgePath = built.path;
    labelX = built.labelX;
    labelY = built.labelY;
  } else {
    [edgePath, labelX, labelY] = getSmoothStepPath({
      sourceX,
      sourceY,
      targetX,
      targetY,
      sourcePosition,
      targetPosition,
      borderRadius: 12,
      offset: 24,
    });
  }

  const kind = data?.kind ?? 'depends_on';
  const semanticCategory = getEdgeSemanticCategory(kind);
  const bundleCount = data?.bundleCount ?? 1;
  const bundleHighlighted = isMesoBundle && !hasClaimFocus && !hasPreview && bundleIncident;
  const isClaimEdgeHovered = !isMesoBundle && focus.hoveredClaimEdgeId === rawEdgeId;

  const strokeColor = isPreviewAdd
    ? 'var(--ep-verified)'
    : isPreviewRemove
      ? 'var(--ep-refuted)'
      : isMesoBundle
        ? bundleHighlighted
          ? bundleIncoming
            ? 'var(--edge-incoming)'
            : 'var(--brand)'
          : 'var(--edge-macro)'
        : activeEdgeColor(kind);

  const resolvedMarkerEnd = isPreviewAdd
    ? 'url(#wb-arrow-verified)'
    : isPreviewRemove
      ? 'url(#wb-arrow-refuted)'
      : isMesoBundle && hasClaimFocus
        ? undefined
        : edgeArrowMarkerForColor(strokeColor) ??
          (isMesoBundle ? 'url(#wb-arrow-macro)' : markerEnd);

  const strokeWidth = isPreviewAdd
    ? 2.5
    : isPreviewRemove
      ? 2.4
      : isMesoBundle
        ? bundleHighlighted
          ? bundleCount >= 3
            ? 2.6
            : 2.0
          : bundleCount >= 3
            ? 2.0
            : 1.3
        : undefined;

  const strokeDasharray = isPreviewAdd
    ? '7 4'
    : isPreviewRemove
      ? '6 4'
      : isMesoBundle
        ? undefined
        : edgeStrokeDasharray(kind);
  const strokeLinecap =
    !isMesoBundle && !isPreviewAdd && !isPreviewRemove && semanticCategory === 'supports'
      ? 'round'
      : undefined;

  const rawLabelText = data?.labelText ?? '';
  const resolvedLabelText = isPreviewAdd
    ? rawLabelText.startsWith('+ ')
      ? rawLabelText
      : `+ ${rawLabelText}`
    : isPreviewRemove
      ? rawLabelText.startsWith('− ')
        ? rawLabelText
        : `− ${rawLabelText}`
      : rawLabelText;

  const showLabel =
    Boolean(resolvedLabelText) &&
    (isPreviewAdd ||
      isPreviewRemove ||
      (isMesoBundle && !hasClaimFocus && !hasPreview && bundleIncident));
  const labelClass = isPreviewAdd
    ? 'is-preview-add'
    : isPreviewRemove
      ? 'is-preview-remove'
      : isMesoBundle
        ? bundleIncoming
          ? 'is-bundle is-incoming'
          : 'is-bundle'
        : 'is-active';

  const edgeClasses = [
    'wb-edge-path',
    `wb-edge-${role}`,
    !isMesoBundle && !isPreviewAdd ? `wb-edge-cat-${semanticCategory}` : '',
    isPreviewAdd ? 'is-preview-add' : '',
    isPreviewRemove ? 'is-preview-remove' : '',
    previewDimmed ? 'is-preview-dimmed' : '',
    bundleHighlighted ? 'is-bundle-active' : '',
    bundleDimmedByCluster ? 'is-bundle-dimmed' : '',
    focusActive ? 'is-focus-active' : '',
    isClaimEdgeHovered ? 'is-edge-hovered' : '',
    focusDimmed && !isClaimEdgeHovered ? 'is-focus-dimmed' : '',
    sectionDimmed && !isClaimEdgeHovered ? 'is-section-dimmed' : '',
    filterDimmed ? 'is-filter-dimmed' : '',
  ]
    .filter(Boolean)
    .join(' ');

  const hoverEndpoints: readonly [string, string] | null =
    data?.sourceClusterId && data?.targetClusterId
      ? [data.sourceClusterId, data.targetClusterId]
      : null;

  const isContextClaimEdge =
    (role === 'intra-claim' || role === 'cross-claim') &&
    Boolean(data?.edge && data?.onContextMenuEdge);

  const handleEdgeContextMenu = isContextClaimEdge
    ? (e: ReactMouseEvent) => {
        e.preventDefault();
        e.stopPropagation();
        data!.onContextMenuEdge!(
          e,
          data!.edge!,
          data!.sourceTitle ?? '',
          data!.targetTitle ?? '',
          rawLabelText,
        );
      }
    : undefined;

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        className={edgeClasses}
        markerEnd={resolvedMarkerEnd}
        interactionWidth={isContextClaimEdge ? 26 : isMesoBundle || isPreviewAdd ? 20 : 0}
        style={{
          stroke: strokeColor,
          strokeDasharray,
          ...(strokeLinecap ? { strokeLinecap } : {}),
          ...(strokeWidth !== undefined ? { strokeWidth } : {}),
        }}
      />
      {showLabel && (
        <EdgeLabelRenderer>
          <div
            className={`wb-edge-label ${labelClass} ${isContextClaimEdge ? 'is-context-target' : ''}`.trim()}
            data-focus-active={focusActive ? 'true' : undefined}
            style={{
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
            }}
            onClick={
              isMesoBundle && data?.onBundlePillClick
                ? (e) => {
                    e.stopPropagation();
                    data.onBundlePillClick?.(e, data);
                  }
                : undefined
            }
            onContextMenu={
              isContextClaimEdge
                ? handleEdgeContextMenu
                : isMesoBundle
                  ? (e) => {
                      e.preventDefault();
                      e.stopPropagation();
                    }
                  : undefined
            }
            onMouseEnter={
              isMesoBundle
                ? (e) => {
                    if (hoverEndpoints) data?.onHoverEdge?.(rawEdgeId, hoverEndpoints);
                    if (data) data.onBundlePillMouseEnter?.(e, data);
                  }
                : isContextClaimEdge && data?.onHoverClaimEdge
                  ? () => data.onHoverClaimEdge?.(true)
                  : undefined
            }
            onMouseMove={
              isMesoBundle && data?.onBundlePillMouseMove
                ? (e) => data.onBundlePillMouseMove?.(e, data)
                : undefined
            }
            onMouseLeave={
              isMesoBundle
                ? () => {
                    data?.onHoverEdge?.(null, null);
                    if (data) data.onBundlePillMouseLeave?.(data);
                  }
                : isContextClaimEdge && data?.onHoverClaimEdge
                  ? () => data.onHoverClaimEdge?.(false)
                  : undefined
            }
          >
            {resolvedLabelText}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
});

const EDGE_TOOLTIP_PAD_PX = 10;
const EDGE_TOOLTIP_OFFSET_PX = 14;

const EdgeTooltip = memo(function EdgeTooltip({
  tooltip,
  bounds,
  onClose,
}: {
  tooltip: EdgeTooltipState;
  bounds: { width: number; height: number };
  onClose: () => void;
}) {
  const tipRef = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState<{ left: number; top: number }>({
    left: tooltip.x + EDGE_TOOLTIP_OFFSET_PX,
    top: tooltip.y + EDGE_TOOLTIP_OFFSET_PX,
  });

  useLayoutEffect(() => {
    const el = tipRef.current;
    const width = el?.offsetWidth || 272;
    const height = el?.offsetHeight || 72;
    const maxW = Math.max(EDGE_TOOLTIP_PAD_PX * 2, bounds.width);
    const maxH = Math.max(EDGE_TOOLTIP_PAD_PX * 2, bounds.height);

    let left = tooltip.x + EDGE_TOOLTIP_OFFSET_PX;
    if (left + width > maxW - EDGE_TOOLTIP_PAD_PX) {
      left = tooltip.x - width - EDGE_TOOLTIP_OFFSET_PX;
    }
    left = clamp(left, EDGE_TOOLTIP_PAD_PX, Math.max(EDGE_TOOLTIP_PAD_PX, maxW - width - EDGE_TOOLTIP_PAD_PX));

    let top = tooltip.y + EDGE_TOOLTIP_OFFSET_PX;
    if (top + height > maxH - EDGE_TOOLTIP_PAD_PX) {
      top = tooltip.y - height - EDGE_TOOLTIP_OFFSET_PX;
    }
    top = clamp(top, EDGE_TOOLTIP_PAD_PX, Math.max(EDGE_TOOLTIP_PAD_PX, maxH - height - EDGE_TOOLTIP_PAD_PX));

    setPos({ left: Math.round(left), top: Math.round(top) });
  }, [tooltip.x, tooltip.y, tooltip.edgeId, tooltip.pinned, bounds.width, bounds.height]);

  const isBundle = tooltip.role === 'meso-bundle';
  const isPreviewAdd = tooltip.role === 'preview-add';
  const isPreviewRemove = Boolean(tooltip.isPreviewRemove);
  const swatchColor = isPreviewAdd
    ? 'var(--ep-verified)'
    : isPreviewRemove
      ? 'var(--ep-refuted)'
      : isBundle
        ? 'var(--brand)'
        : activeEdgeColor(tooltip.kind);
  const semanticCat = getEdgeSemanticCategory(tooltip.kind);
  const swatchDash =
    isPreviewAdd || isPreviewRemove
      ? '4 2.5'
      : isBundle
        ? undefined
        : semanticCat === 'supports'
          ? '2 2.5'
          : semanticCat === 'refutes' || semanticCat === 'supersedes'
            ? '3.5 2.5'
            : undefined;
  const swatchLineCap = !isBundle && !isPreviewAdd && !isPreviewRemove && semanticCat === 'supports'
    ? 'round'
    : undefined;

  const heading = isBundle
    ? tooltip.relationLabel
    : isPreviewAdd
      ? tooltip.relationLabel.startsWith('+ ')
        ? tooltip.relationLabel
        : `+ ${formatEdgeRelationHeading(tooltip.relationLabel)}`
      : isPreviewRemove
        ? `− ${formatEdgeRelationHeading(tooltip.relationLabel)}`
        : formatEdgeRelationHeading(tooltip.relationLabel);

  const pairs = tooltip.bundlePairs ?? [];
  const totalCount = tooltip.bundleCount ?? pairs.length;
  const visiblePairs = pairs.slice(0, 5);
  const hiddenCount = Math.max(0, totalCount - visiblePairs.length);

  return (
    <div
      ref={tipRef}
      className={`wb-edge-tooltip ${tooltip.pinned ? 'is-pinned' : ''}`}
      role={tooltip.pinned ? 'region' : 'tooltip'}
      aria-label={tooltip.pinned ? 'Link details' : undefined}
      data-testid="edge-tooltip"
      data-pinned={tooltip.pinned ? 'true' : undefined}
      style={{ left: `${pos.left}px`, top: `${pos.top}px` }}
      onClick={(e) => e.stopPropagation()}
      onMouseDown={(e) => e.stopPropagation()}
    >
      <div className="wb-edge-tooltip-head">
        <span className="wb-edge-tooltip-kind">
          <svg width="18" height="8" viewBox="0 0 18 8" aria-hidden="true">
            <line
              x1="0"
              y1="4"
              x2="13"
              y2="4"
              stroke={swatchColor}
              strokeWidth={semanticCat === 'supports' && !isBundle && !isPreviewAdd && !isPreviewRemove ? '1.5' : '1.8'}
              strokeDasharray={swatchDash}
              strokeLinecap={swatchLineCap}
            />
            <polygon points="12,1.5 18,4 12,6.5" fill={swatchColor} />
          </svg>
          <span>{heading}</span>
        </span>
        {tooltip.pinned && (
          <button
            type="button"
            className="wb-edge-tooltip-close"
            aria-label="Close link details"
            title="Close"
            onClick={onClose}
          >
            ✕
          </button>
        )}
      </div>

      {isBundle ? (
        visiblePairs.length > 0 && (
          <ul className="wb-edge-tooltip-pairs">
            {visiblePairs.map((p, idx) => {
              const verb = formatFlowEdgeKind(p.kind, BACKWARD_DEPENDENCY_KINDS.has(p.kind));
              return (
                <li key={`${p.sourceTitle}-${p.targetTitle}-${idx}`} className="wb-edge-tooltip-pair">
                  <span className="wb-edge-tooltip-flow">
                    <MathText text={p.sourceTitle} inlineOnly htmlOnly />
                    <span className="wb-edge-tooltip-arrow" aria-hidden="true">
                      →
                    </span>
                    <MathText text={p.targetTitle} inlineOnly htmlOnly />
                  </span>
                  <span className="wb-edge-tooltip-verb">{verb}</span>
                </li>
              );
            })}
            {hiddenCount > 0 && (
              <li className="wb-edge-tooltip-more">+{hiddenCount} more</li>
            )}
          </ul>
        )
      ) : (
        <>
          {(tooltip.sourceTitle || tooltip.targetTitle) && (
            <div className="wb-edge-tooltip-flow">
              <MathText text={tooltip.sourceTitle} inlineOnly htmlOnly />
              <span className="wb-edge-tooltip-arrow" aria-hidden="true">
                →
              </span>
              <MathText text={tooltip.targetTitle} inlineOnly htmlOnly />
            </div>
          )}
          {tooltip.note && (
            <div className="wb-edge-tooltip-note">
              <MathText text={tooltip.note} inlineOnly htmlOnly />
            </div>
          )}
        </>
      )}
    </div>
  );
});

const ZoomPctReadout = memo(function ZoomPctReadout() {
  const pct = useStore((s) => Math.round(s.transform[2] * 100));
  return (
    <span className="wb-dock-pct wb-num" aria-live="polite">
      {pct}%
    </span>
  );
});

const NODE_TYPES = {
  overviewCard: OverviewCardNode,
  topicContainer: TopicContainerNode,
  claimCard: ClaimCardNode,
};

const EDGE_TYPES = {
  causalEdge: CausalEdge,
};

const MINIMAP_STYLE = { width: 136, height: 84 } as const;

const TIER_BUTTONS: ReadonlyArray<{ tier: ZoomTier; label: string }> = [
  { tier: 'macro', label: 'Macro' },
  { tier: 'meso', label: 'Meso' },
  { tier: 'micro', label: 'Micro' },
];

function KnowledgeMapInner({
  graph,
  loading = false,
  loadError = null,
  onRetry,
  headerActionSlot = null,
  transport,
  theme,
  focusRequest,
  onConsumeFocusRequest,
  onRefreshGraph,
  onOpenComputeView,
}: KnowledgeMapViewProps) {
  const { zoomTo, getZoom, getViewport, setViewport } = useReactFlow();
  const updateNodeInternals = useUpdateNodeInternals();
  const shellRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const flowStageRef = useRef<HTMLDivElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const sectionDialogInputRef = useRef<HTMLInputElement | null>(null);
  const changesBtnRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const wheelSessionRef = useRef<WheelGestureSession>({ mode: null, lastTs: 0 });
  const toastTimerRef = useRef<number | null>(null);
  const toastSeqRef = useRef(0);
  const hoverClearTimerRef = useRef<number | null>(null);
  const lastKnownSeqRef = useRef<number | null>(null);
  const pulsingTimersRef = useRef<Map<string, number>>(new Map());
  const isMac = useMemo(() => detectMacPlatform(), []);

  const [detailMode, setDetailMode] = useState<DetailMode>('auto');
  const [autoTier, setAutoTier] = useState<ZoomTier>('meso');
  const activeTier: ZoomTier = detailMode === 'auto' ? autoTier : detailMode;
  const prevAnimatedTierRef = useRef<ZoomTier>(activeTier);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [focusedClusterId, setFocusedClusterId] = useState<string | null>(null);
  const [hoveredClusterId, setHoveredClusterId] = useState<string | null>(null);
  const [hoveredEdgeState, setHoveredEdgeState] = useState<{
    id: string;
    endpoints: readonly [string, string];
  } | null>(null);
  const [edgeTooltip, setEdgeTooltip] = useState<EdgeTooltipState | null>(null);
  const [viewportClusterId, setViewportClusterId] = useState<string | null>(null);
  const [priorityScope, setPriorityScope] = useState<PriorityScope>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [hoveredFilter, setHoveredFilter] = useState<FilterHighlightKind | null>(null);
  const [collapsedClusters, setCollapsedClusters] = useState<Set<string>>(() => new Set());
  const [showMinimap, setShowMinimap] = useState(true);
  const [showLegend, setShowLegend] = useState<boolean>(
    () => accessBoolStorage(LEGEND_STORAGE_KEY, 'get') ?? true,
  );
  const [activePopover, setActivePopover] = useState<HeaderPopover>('none');
  const [changesPreview, setChangesPreview] = useState<ChangesPreviewTarget>(null);
  const [showResearcherEdits, setShowResearcherEdits] = useState(false);
  const [expandedRawDiffs, setExpandedRawDiffs] = useState<Set<string>>(() => new Set());
  const [applyingPrId, setApplyingPrId] = useState<string | null>(null);
  const [dismissingPrId, setDismissingPrId] = useState<string | null>(null);
  const [refreshingPrId, setRefreshingPrId] = useState<string | null>(null);
  const [prRefreshNotices, setPrRefreshNotices] = useState<Record<string, ProposalRefreshNotice>>({});
  const [revertingChangeId, setRevertingChangeId] = useState<string | null>(null);
  const [markingSeen, setMarkingSeen] = useState(false);
  const [prError, setPrError] = useState<string | null>(null);
  const [lightboxFigure, setLightboxFigure] = useState<LightboxFigure | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchActiveIdx, setSearchActiveIdx] = useState(0);
  const [contextMenu, setContextMenu] = useState<ContextMenuState | null>(null);
  const [sectionDialog, setSectionDialog] = useState<SectionDialogState>(null);
  const [sectionDialogInput, setSectionDialogInput] = useState('');
  const [sectionDialogError, setSectionDialogError] = useState<string | null>(null);
  const [sectionDialogBusy, setSectionDialogBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState<ConfirmDeleteState>(null);
  const [confirmDeleteBusy, setConfirmDeleteBusy] = useState(false);
  const [confirmDeleteError, setConfirmDeleteError] = useState<string | null>(null);
  const [pulsingNodeIds, setPulsingNodeIds] = useState<ReadonlySet<string>>(() => new Set());
  const [toast, setToast] = useState<MapToastState | null>(null);

  const [presentedNode, setPresentedNode] = useState<GraphNode | null>(null);

  const [tierLayouts, setTierLayouts] = useState<Record<ZoomTier, ComputedMapLayout> | null>(null);
  const [layoutError, setLayoutError] = useState<string | null>(null);
  const [layoutAttempt, setLayoutAttempt] = useState(0);
  const [canvasSize, setCanvasSize] = useState<{ width: number; height: number }>({
    width: 1440,
    height: 760,
  });

  const activeLayout = tierLayouts ? tierLayouts[activeTier] : null;

  const didInitialFitRef = useRef(false);
  const prevFilterKeyRef = useRef<string>('all|all');
  const pendingFitClusterRef = useRef<string | null>(null);
  const pendingCenterClaimIdRef = useRef<string | null>(null);
  const pendingMicroFocusClusterRef = useRef<string | null>(null);
  const pendingFrameProposalIdRef = useRef<string | null>(null);
  const lastFramedProposalIdRef = useRef<string | null>(null);
  const pendingCameraRef = useRef<{ cam: ViewportTransform; duration: number } | null>(null);
  const preparedFocusSeqRef = useRef(0);

  const canvasSizeRef = useRef(canvasSize);
  const stageOriginRef = useRef<{ left: number; top: number }>({ left: 0, top: 0 });
  const detailModeRef = useRef<DetailMode>(detailMode);
  const activeTierRef = useRef<ZoomTier>(activeTier);
  const focusedClusterIdRef = useRef<string | null>(focusedClusterId);
  const viewportClusterIdRef = useRef<string | null>(viewportClusterId);
  const tierLayoutsRef = useRef<Record<ZoomTier, ComputedMapLayout> | null>(tierLayouts);
  const inspectorOpenRef = useRef<boolean>(false);
  const snapCooldownUntilRef = useRef<number>(0);
  const lastPointerClientRef = useRef<{ clientX: number; clientY: number } | null>(null);

  canvasSizeRef.current = canvasSize;
  detailModeRef.current = detailMode;
  activeTierRef.current = activeTier;
  focusedClusterIdRef.current = focusedClusterId;
  tierLayoutsRef.current = tierLayouts;
  inspectorOpenRef.current = Boolean(selectedNodeId);

  useEffect(() => {
    const shellEl = shellRef.current;
    const canvasEl = canvasRef.current;
    if (!shellEl && !canvasEl) return;

    const measure = () => {
      const nextW = Math.round(shellEl?.clientWidth || canvasEl?.clientWidth || 1440);
      const nextH = Math.round(canvasEl?.clientHeight || shellEl?.clientHeight || 760);
      const originTarget = flowStageRef.current ?? canvasEl;
      if (originTarget) {
        const r = originTarget.getBoundingClientRect();
        stageOriginRef.current = { left: r.left, top: r.top };
      }
      setCanvasSize((prev) =>
        prev.width === nextW && prev.height === nextH ? prev : { width: nextW, height: nextH },
      );
    };
    measure();

    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(measure);
    if (shellEl) ro.observe(shellEl);
    if (canvasEl && canvasEl !== shellEl) ro.observe(canvasEl);
    return () => ro.disconnect();
  }, []);

  const getViewportMetrics = useCallback((inspectorOpen: boolean): ViewportMetrics => {
    const sz = canvasSizeRef.current;
    const inspectorWidth = inspectorOpen ? Math.min(INSPECTOR_WIDTH_PX, Math.round(sz.width * 0.42)) : 0;
    return {
      shellWidth: Math.max(320, sz.width),
      height: Math.max(260, sz.height),
      inspectorWidth,
    };
  }, []);

  const zoomLimits = useMemo(
    () =>
      computeTierZoomLimits(
        activeTier,
        activeLayout?.bounds ?? null,
        {
          shellWidth: canvasSize.width,
          height: canvasSize.height,
          inspectorWidth: 0,
        },
        detailMode !== 'auto',
      ),
    [activeTier, activeLayout?.bounds, canvasSize.width, canvasSize.height, detailMode],
  );

  const zoomLimitsRef = useRef(zoomLimits);
  zoomLimitsRef.current = zoomLimits;

  const mapFitAllZoom = useMemo(
    () =>
      computeTierZoomLimits('meso', tierLayouts?.meso.bounds ?? null, {
        shellWidth: canvasSize.width,
        height: canvasSize.height,
        inspectorWidth: 0,
      }).fitAllZoom,
    [tierLayouts?.meso.bounds, canvasSize.width, canvasSize.height],
  );

  const overviewFitAllZoom = useMemo(
    () =>
      computeTierZoomLimits('macro', tierLayouts?.macro.bounds ?? null, {
        shellWidth: canvasSize.width,
        height: canvasSize.height,
        inspectorWidth: 0,
      }).fitAllZoom,
    [tierLayouts?.macro.bounds, canvasSize.width, canvasSize.height],
  );

  const mapFitAllZoomRef = useRef(mapFitAllZoom);
  mapFitAllZoomRef.current = mapFitAllZoom;
  const overviewFitAllZoomRef = useRef(overviewFitAllZoom);
  overviewFitAllZoomRef.current = overviewFitAllZoom;

  const commitCamera = useCallback(
    (cam: ViewportTransform, duration: number, cooldownMs = SNAP_COOLDOWN_MS) => {
      snapCooldownUntilRef.current = Date.now() + Math.max(cooldownMs, duration + 100);
      void setViewport(cam, { duration });
    },
    [setViewport],
  );

  const scheduleTierTransition = useCallback(
    (nextTier: ZoomTier, nextCam: ViewportTransform | null, nextDetailMode?: DetailMode) => {
      const tierChanged = nextTier !== activeTierRef.current;
      snapCooldownUntilRef.current = Date.now() + SNAP_COOLDOWN_MS;

      if (nextDetailMode !== undefined) {
        detailModeRef.current = nextDetailMode;
        setDetailMode(nextDetailMode);
      }
      if (nextDetailMode === 'auto' || (nextDetailMode === undefined && detailModeRef.current === 'auto')) {
        setAutoTier(nextTier);
      }
      activeTierRef.current = nextTier;

      if (tierChanged) {
        if (hoverClearTimerRef.current !== null) {
          window.clearTimeout(hoverClearTimerRef.current);
          hoverClearTimerRef.current = null;
        }
        setContextMenu(null);
        setHoveredClusterId(null);
        setHoveredEdgeState(null);
        setHoveredNodeId(null);
        if (nextCam) {
          pendingCameraRef.current = { cam: nextCam, duration: 0 };
        }
      } else if (nextCam) {
        commitCamera(nextCam, 240);
      }
    },
    [commitCamera],
  );

  useLayoutEffect(() => {
    const tierChanged = prevAnimatedTierRef.current !== activeTier;
    if (tierChanged) {
      prevAnimatedTierRef.current = activeTier;
      flowStageRef.current?.animate?.([{ opacity: 0.22 }, { opacity: 1 }], {
        duration: 150,
        easing: 'ease-out',
      });
    }
    const pending = pendingCameraRef.current;
    if (!pending) return;
    pendingCameraRef.current = null;
    snapCooldownUntilRef.current = Date.now() + SNAP_COOLDOWN_MS;
    void setViewport(pending.cam, { duration: pending.duration });
  }, [activeTier, tierLayouts, setViewport]);

  const handleViewportChange = useCallback(
    (vp: ViewportTransform) => {
      const layouts = tierLayoutsRef.current;
      if (!layouts) return;

      const curTier = activeTierRef.current;
      const metrics = getViewportMetrics(inspectorOpenRef.current);

      if (detailModeRef.current === 'auto' && Date.now() >= snapCooldownUntilRef.current) {
        const nextTier = resolveNextAutoTier(vp.zoom, curTier, mapFitAllZoomRef.current);
        if (nextTier !== curTier) {
          const nextLayout = layouts[nextTier];
          let pointerLocal: { x: number; y: number } | null = null;
          const lastPtr = lastPointerClientRef.current;
          const canvasEl = canvasRef.current;
          if (lastPtr && canvasEl) {
            const rect = canvasEl.getBoundingClientRect();
            pointerLocal = {
              x: lastPtr.clientX - rect.left,
              y: lastPtr.clientY - rect.top,
            };
          }
          const anchor = captureViewportAnchor(vp, metrics, layouts[curTier], pointerLocal);
          const nextZoom = computeSizeMatchedTransitionZoom({
            fromTier: curTier,
            toTier: nextTier,
            currentZoom: vp.zoom,
            fromLayout: layouts[curTier],
            toLayout: nextLayout,
            anchor,
            mapFitAllZoom: mapFitAllZoomRef.current,
            overviewFitZoom: overviewFitAllZoomRef.current,
          });

          let nextCam: ViewportTransform | null;
          if (nextTier === 'macro') {
            focusedClusterIdRef.current = null;
            setFocusedClusterId(null);
            nextCam =
              nextZoom >= overviewFitAllZoomRef.current * 0.94
                ? computeOverviewFitCamera(nextLayout, metrics)
                : computeAnchoredCamera(nextLayout, anchor, metrics, nextZoom);
          } else {
            nextCam = computeAnchoredCamera(nextLayout, anchor, metrics, nextZoom);
          }

          scheduleTierTransition(nextTier, nextCam, 'auto');
          return;
        }
      }

      const curLayout = layouts[curTier];
      if (curTier !== 'macro' && curLayout.containers.length > 0) {
        const centerCluster = findClusterAtViewportCenter(vp, metrics, curLayout.containers);
        const nextClusterId = centerCluster?.id ?? null;
        if (nextClusterId !== viewportClusterIdRef.current) {
          viewportClusterIdRef.current = nextClusterId;
          setViewportClusterId(nextClusterId);
        }
      }
    },
    [getViewportMetrics, scheduleTierTransition],
  );

  const cancelPendingFocus = useCallback(() => {
    pendingFitClusterRef.current = null;
    pendingCenterClaimIdRef.current = null;
    pendingMicroFocusClusterRef.current = null;
    if (focusRequest) {
      onConsumeFocusRequest?.(focusRequest.seq);
    }
  }, [focusRequest, onConsumeFocusRequest]);

  const activeWorkByClaim = useMemo(() => {
    const map = new Map<string, WorkActivityItem[]>();
    const nodeStatusById = new Map<string, string>();
    for (const n of graph?.nodes ?? []) {
      nodeStatusById.set(n.id, (n.status ?? '').toLowerCase());
    }
    for (const item of graph?.active_work ?? []) {
      if (!isActiveWorkItem(item)) continue;
      for (const cid of item.claim_ids ?? []) {
        const nodeStatus = nodeStatusById.get(cid);
        if (
          nodeStatus === 'verified' &&
          item.role !== 'verify' &&
          (item.state === 'running' || item.state === 'queued')
        ) {
          continue;
        }
        let bucket = map.get(cid);
        if (!bucket) {
          bucket = [];
          map.set(cid, bucket);
        }
        bucket.push(item);
      }
    }
    return map;
  }, [graph?.active_work, graph?.nodes]);

  const activeClaimIdsKey = useMemo(
    () => Array.from(activeWorkByClaim.keys()).sort().join(','),
    [activeWorkByClaim],
  );
  const activeClaimIds = useMemo<ReadonlySet<string>>(
    () => (activeClaimIdsKey ? new Set(activeClaimIdsKey.split(',')) : EMPTY_PULSING_SET),
    [activeClaimIdsKey],
  );

  useEffect(() => {
    if (!graph) {
      lastKnownSeqRef.current = null;
      for (const timer of pulsingTimersRef.current.values()) {
        window.clearTimeout(timer);
      }
      pulsingTimersRef.current.clear();
      setPulsingNodeIds((prev) => (prev.size > 0 ? new Set() : prev));
      setTierLayouts(null);
      setLayoutError(null);
      focusedClusterIdRef.current = null;
      setFocusedClusterId(null);
      return;
    }
    const history = graph.change_history ?? [];
    let maxSeq = 0;
    for (const entry of history) {
      if (entry.seq > maxSeq) maxSeq = entry.seq;
    }
    if (lastKnownSeqRef.current === null) {
      lastKnownSeqRef.current = maxSeq;
      return;
    }
    if (maxSeq < lastKnownSeqRef.current) {
      lastKnownSeqRef.current = maxSeq;
      return;
    }
    if (maxSeq === lastKnownSeqRef.current) return;

    const prevSeq = lastKnownSeqRef.current;
    lastKnownSeqRef.current = maxSeq;
    const newlyChangedNodes = new Set<string>();
    for (const entry of history) {
      if (entry.seq > prevSeq && entry.actor_kind === 'agent') {
        for (const nid of entry.affected_nodes ?? []) {
          newlyChangedNodes.add(nid);
        }
      }
    }
    if (newlyChangedNodes.size === 0) return;

    setPulsingNodeIds((prev) => {
      const next = new Set(prev);
      for (const nid of newlyChangedNodes) next.add(nid);
      return next;
    });
    for (const nid of newlyChangedNodes) {
      const existingTimer = pulsingTimersRef.current.get(nid);
      if (existingTimer !== undefined) {
        window.clearTimeout(existingTimer);
      }
      const timer = window.setTimeout(() => {
        pulsingTimersRef.current.delete(nid);
        setPulsingNodeIds((prev) => {
          if (!prev.has(nid)) return prev;
          const next = new Set(prev);
          next.delete(nid);
          return next;
        });
      }, 1600);
      pulsingTimersRef.current.set(nid, timer);
    }
  }, [graph]);

  const cancelHoverClear = useCallback(() => {
    if (hoverClearTimerRef.current !== null) {
      window.clearTimeout(hoverClearTimerRef.current);
      hoverClearTimerRef.current = null;
    }
  }, []);

  const handleHoverClaim = useCallback(
    (claimId: string | null) => {
      cancelHoverClear();
      if (claimId !== null) {
        setHoveredNodeId(claimId);
        return;
      }
      hoverClearTimerRef.current = window.setTimeout(() => {
        hoverClearTimerRef.current = null;
        setHoveredNodeId(null);
      }, 160);
    },
    [cancelHoverClear],
  );

  const handleHoverClaimEdge = useCallback(
    (entering: boolean) => {
      cancelHoverClear();
      if (!entering) {
        hoverClearTimerRef.current = window.setTimeout(() => {
          hoverClearTimerRef.current = null;
          setHoveredNodeId(null);
        }, 160);
      }
    },
    [cancelHoverClear],
  );

  const priorityScopeCounts = useMemo(() => {
    const raw = graph?.nodes ?? [];
    let main = 0;
    for (const n of raw) {
      const p = normalizeClaimPriority(n.priority);
      if (p === 'core' || p === 'supporting') {
        main += 1;
      }
    }
    return { all: raw.length, main };
  }, [graph]);

  const priorityScopedNodes = useMemo(() => {
    const raw = graph?.nodes ?? [];
    if (priorityScope === 'all') return raw;
    return raw.filter((n) => {
      const p = normalizeClaimPriority(n.priority);
      return p === 'core' || p === 'supporting';
    });
  }, [graph, priorityScope]);

  const activeWorkSummary = useMemo(
    () =>
      summarizeClusterActiveWork(
        priorityScopedNodes.map((n) => n.id),
        activeWorkByClaim,
      ),
    [priorityScopedNodes, activeWorkByClaim],
  );
  const activeClaimCount = activeWorkSummary?.count ?? 0;
  const activePillLiveState: LiveWorkState = activeWorkSummary?.state ?? 'running';

  const statusCounts = useMemo(
    () => ({
      all: priorityScopedNodes.length,
      active: activeClaimCount,
      verified: priorityScopedNodes.filter((n) => n.status === 'verified').length,
      stale: priorityScopedNodes.filter((n) => n.status === 'stale').length,
      proposed: priorityScopedNodes.filter((n) => n.status === 'proposed').length,
      refuted: priorityScopedNodes.filter((n) => n.status === 'refuted').length,
      superseded: priorityScopedNodes.filter((n) => n.status === 'superseded').length,
    }),
    [priorityScopedNodes, activeClaimCount],
  );

  const effectiveStatusFilter =
    statusFilter === 'all'
      ? 'all'
      : statusFilter === 'active'
        ? activeClaimCount > 0
          ? 'active'
          : 'all'
        : priorityScopedNodes.some((n) => n.status === statusFilter)
          ? statusFilter
          : 'all';

  useEffect(() => {
    if (statusFilter !== 'all' && effectiveStatusFilter === 'all') {
      setStatusFilter('all');
    }
  }, [statusFilter, effectiveStatusFilter]);

  const ensureNodeVisibleInFilters = useCallback(
    (nodeId: string) => {
      const target = graph?.nodes.find((n) => n.id === nodeId);
      if (!target) return;
      const prio = normalizeClaimPriority(target.priority);
      if (priorityScope === 'main' && prio !== 'core' && prio !== 'supporting') {
        setPriorityScope('all');
      }
      if (
        effectiveStatusFilter !== 'all' &&
        (effectiveStatusFilter === 'active'
          ? !activeWorkByClaim.has(target.id)
          : target.status !== effectiveStatusFilter)
      ) {
        setStatusFilter('all');
      }
    },
    [graph, priorityScope, effectiveStatusFilter, activeWorkByClaim],
  );

  useEffect(() => {
    if (!focusRequest || !graph) return;
    if (focusRequest.seq === preparedFocusSeqRef.current) return;
    const target = graph.nodes.find((n) => n.id === focusRequest.id);
    if (!target) {
      onConsumeFocusRequest?.(focusRequest.seq);
      return;
    }

    preparedFocusSeqRef.current = focusRequest.seq;
    ensureNodeVisibleInFilters(focusRequest.id);

    const clusterId = clusterIdForLabel(getNodeClusterLabel(target));
    setCollapsedClusters((prev) => {
      if (!prev.has(clusterId)) return prev;
      const next = new Set(prev);
      next.delete(clusterId);
      return next;
    });
    setFocusedClusterId(clusterId);
    setSelectedNodeId(focusRequest.id);
    if (activeTierRef.current === 'macro') {
      const nextMode: DetailMode = detailModeRef.current === 'macro' ? 'meso' : detailModeRef.current;
      scheduleTierTransition('meso', null, nextMode);
    }
  }, [focusRequest, graph, ensureNodeVisibleInFilters, onConsumeFocusRequest, scheduleTierTransition]);

  const filteredNodes = useMemo(() => {
    if (effectiveStatusFilter === 'all') return priorityScopedNodes;
    if (effectiveStatusFilter === 'active') {
      return priorityScopedNodes.filter((n) => activeWorkByClaim.has(n.id));
    }
    return priorityScopedNodes.filter((n) => n.status === effectiveStatusFilter);
  }, [priorityScopedNodes, effectiveStatusFilter, activeWorkByClaim]);

  useEffect(() => {
    if (!selectedNodeId) return;
    if (!filteredNodes.some((n) => n.id === selectedNodeId)) {
      setSelectedNodeId(null);
      if (focusRequest && preparedFocusSeqRef.current === focusRequest.seq) {
        onConsumeFocusRequest?.(focusRequest.seq);
      }
    }
  }, [filteredNodes, selectedNodeId, focusRequest, onConsumeFocusRequest]);

  const filteredNodeIdSet = useMemo(
    () => new Set(filteredNodes.map((n) => n.id)),
    [filteredNodes],
  );

  const filteredEdges = useMemo(
    () =>
      (graph?.edges ?? []).filter(
        (e) =>
          !isSoftReferenceEdgeKind(e.kind) &&
          filteredNodeIdSet.has(e.source) &&
          filteredNodeIdSet.has(e.target),
      ),
    [graph, filteredNodeIdSet],
  );

  const activeFilterKey = `${priorityScope}|${effectiveStatusFilter}`;

  useEffect(() => {
    if (!graph) return;
    let cancelled = false;
    setLayoutError(null);
    computeAllTierLayouts(filteredNodes, filteredEdges, {
      collapsedClusters,
      filterKey: activeFilterKey,
      activeClaimIds,
    })
      .then((res) => {
        if (!cancelled) {
          setTierLayouts(res);
          setLayoutError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setTierLayouts(null);
          setLayoutError(
            err instanceof Error ? err.message : 'Unable to arrange Knowledge Map',
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [graph, filteredNodes, filteredEdges, collapsedClusters, activeFilterKey, activeClaimIds, layoutAttempt]);

  const computeClaimCenterCamera = useCallback(
    (
      targetLayout: ComputedMapLayout,
      nodeId: string,
      opts: { inspectorOpen: boolean; zoomOverride?: number },
    ): ViewportTransform | null => {
      const claim = targetLayout.claims.find((c) => c.id === nodeId);
      if (!claim) return null;
      const parent = claim.parentId
        ? targetLayout.containers.find((c) => c.id === claim.parentId)
        : undefined;
      const metrics = getViewportMetrics(opts.inspectorOpen);
      const { width: availW, height: availH } = availableCanvasSize(metrics);
      const cx = (parent?.x ?? 0) + claim.x + claim.width / 2;
      const cy = (parent?.y ?? 0) + claim.y + claim.height / 2;
      const defaultZoom =
        targetLayout.tier === 'micro'
          ? AUTO_ZOOM_THRESHOLDS.microTargetZoom
          : clamp(getZoom(), 0.62, 1.05);
      const zoom = opts.zoomOverride ?? defaultZoom;
      return {
        x: Math.round(availW / 2 - cx * zoom),
        y: Math.round(availH / 2 - cy * zoom),
        zoom,
      };
    },
    [getViewportMetrics, getZoom],
  );

  const computeFullFitForTier = useCallback(
    (tier: ZoomTier, layouts: Record<ZoomTier, ComputedMapLayout>, inspectorOpen: boolean) => {
      const metrics = getViewportMetrics(inspectorOpen);
      if (tier === 'macro') {
        return computeOverviewFitCamera(layouts.macro, metrics);
      }
      if (tier === 'meso') {
        return computeMapFitCamera(layouts.meso, metrics, { showMinimap });
      }
      return computeMicroFocusCamera(layouts.micro, getViewport(), metrics, {
        selectedNodeId,
        focusedClusterId: focusedClusterIdRef.current,
        targetZoom: AUTO_ZOOM_THRESHOLDS.microTargetZoom,
      });
    },
    [getViewport, getViewportMetrics, selectedNodeId, showMinimap],
  );

  useEffect(() => {
    if (filteredNodes.length === 0) {
      didInitialFitRef.current = false;
      prevFilterKeyRef.current = '';
      return;
    }
    if (!tierLayouts) return;
    const layout = tierLayouts[activeTier];
    if (!layout || layout.containers.length === 0) return;
    if (layout.filterKey !== activeFilterKey) return;

    const filterChanged = prevFilterKeyRef.current !== layout.filterKey;
    prevFilterKeyRef.current = layout.filterKey;

    if (
      focusedClusterIdRef.current &&
      !layout.containers.some((c) => c.id === focusedClusterIdRef.current)
    ) {
      focusedClusterIdRef.current = null;
      setFocusedClusterId(null);
    }

    if (focusRequest) {
      const claimLayout = activeTier === 'micro' ? tierLayouts.micro : tierLayouts.meso;
      if (
        selectedNodeId !== focusRequest.id ||
        !claimLayout.claims.some((c) => c.id === focusRequest.id)
      ) {
        return;
      }
      pendingFitClusterRef.current = null;
      pendingCenterClaimIdRef.current = null;
      pendingMicroFocusClusterRef.current = null;
      let raf2 = 0;
      const raf1 = requestAnimationFrame(() => {
        raf2 = requestAnimationFrame(() => {
          const isInitial = !didInitialFitRef.current;
          didInitialFitRef.current = true;
          const cam = computeClaimCenterCamera(claimLayout, focusRequest.id, {
            inspectorOpen: true,
            zoomOverride:
              claimLayout.tier === 'micro' ? AUTO_ZOOM_THRESHOLDS.microTargetZoom : 0.86,
          });
          if (cam) commitCamera(cam, isInitial ? 0 : 240);
          onConsumeFocusRequest?.(focusRequest.seq);
        });
      });
      return () => {
        cancelAnimationFrame(raf1);
        cancelAnimationFrame(raf2);
      };
    }

    if (!didInitialFitRef.current) {
      didInitialFitRef.current = true;
      const raf = requestAnimationFrame(() => {
        const cam = computeFullFitForTier(activeTier, tierLayouts, Boolean(selectedNodeId));
        if (cam) commitCamera(cam, 0, 320);
      });
      return () => cancelAnimationFrame(raf);
    }

    if (pendingCenterClaimIdRef.current) {
      const targetId = pendingCenterClaimIdRef.current;
      if (layout.claims.some((c) => c.id === targetId)) {
        pendingCenterClaimIdRef.current = null;
        const raf = requestAnimationFrame(() => {
          const cam = computeClaimCenterCamera(layout, targetId, {
            inspectorOpen: true,
            zoomOverride:
              layout.tier === 'micro'
                ? AUTO_ZOOM_THRESHOLDS.microTargetZoom
                : clamp(getZoom(), 0.72, 1.0),
          });
          if (cam) commitCamera(cam, 240);
        });
        return () => cancelAnimationFrame(raf);
      }
    }

    if (pendingMicroFocusClusterRef.current) {
      const targetClusterId = pendingMicroFocusClusterRef.current;
      const microLayout = tierLayouts.micro;
      const targetContainer = microLayout.containers.find((c) => c.id === targetClusterId);
      if (!targetContainer) {
        pendingMicroFocusClusterRef.current = null;
      } else if (
        !targetContainer.collapsed &&
        microLayout.claims.some((c) => c.parentId === targetClusterId)
      ) {
        pendingMicroFocusClusterRef.current = null;
        const raf = requestAnimationFrame(() => {
          const metrics = getViewportMetrics(Boolean(selectedNodeId));
          const cam = computeMicroFocusCamera(microLayout, getViewport(), metrics, {
            selectedNodeId,
            focusedClusterId: targetClusterId,
            targetZoom: AUTO_ZOOM_THRESHOLDS.microTargetZoom,
          });
          if (cam) commitCamera(cam, 240);
        });
        return () => cancelAnimationFrame(raf);
      }
    }

    if (pendingFitClusterRef.current) {
      const targetClusterId = pendingFitClusterRef.current;
      const targetContainer = layout.containers.find(
        (c) => c.id === targetClusterId && !c.collapsed,
      );
      if (targetContainer) {
        pendingFitClusterRef.current = null;
        const raf = requestAnimationFrame(() => {
          const metrics = getViewportMetrics(Boolean(selectedNodeId));
          const cam = computeClusterFitCamera(targetContainer, metrics);
          commitCamera(cam, 260);
        });
        return () => cancelAnimationFrame(raf);
      }
    }

    if (filterChanged) {
      const raf = requestAnimationFrame(() => {
        const cam = computeFullFitForTier(activeTier, tierLayouts, Boolean(selectedNodeId));
        if (cam) commitCamera(cam, 220, 320);
      });
      return () => cancelAnimationFrame(raf);
    }
  }, [
    filteredNodes.length,
    tierLayouts,
    activeTier,
    activeFilterKey,
    selectedNodeId,
    focusRequest,
    onConsumeFocusRequest,
    computeClaimCenterCamera,
    computeFullFitForTier,
    commitCamera,
    getViewport,
    getViewportMetrics,
    getZoom,
  ]);

  const closePopover = useCallback(() => {
    setActivePopover('none');
    setChangesPreview(null);
    pendingFrameProposalIdRef.current = null;
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isEditing =
        target !== null &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable);

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setLightboxFigure(null);
        closePopover();
        setSearchOpen((prev) => !prev);
        setSearchActiveIdx(0);
        return;
      }

      if (e.key === '/' && !isEditing && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        setLightboxFigure(null);
        closePopover();
        setSearchOpen(true);
        setSearchActiveIdx(0);
        return;
      }

      if (e.key === 'Escape') {
        if (confirmDelete !== null) {
          e.preventDefault();
          if (!confirmDeleteBusy) setConfirmDelete(null);
          return;
        }
        if (sectionDialog !== null) {
          e.preventDefault();
          if (!sectionDialogBusy) setSectionDialog(null);
          return;
        }
        if (lightboxFigure !== null) {
          e.preventDefault();
          setLightboxFigure(null);
          return;
        }
        if (searchOpen) {
          e.preventDefault();
          setSearchOpen(false);
          return;
        }
        if (activePopover !== 'none') {
          e.preventDefault();
          closePopover();
          return;
        }
        if (edgeTooltip !== null) {
          e.preventDefault();
          setEdgeTooltip(null);
          return;
        }
        if (isEditing) return;
        if (selectedNodeId !== null) {
          cancelPendingFocus();
          setSelectedNodeId(null);
        } else if (focusedClusterIdRef.current !== null) {
          focusedClusterIdRef.current = null;
          setFocusedClusterId(null);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [
    confirmDelete,
    confirmDeleteBusy,
    sectionDialog,
    sectionDialogBusy,
    lightboxFigure,
    searchOpen,
    activePopover,
    edgeTooltip,
    selectedNodeId,
    cancelPendingFocus,
    closePopover,
  ]);

  useEffect(() => {
    if (activePopover === 'none') return;
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as globalThis.Node | null;
      if (!target) return;
      if (popoverRef.current?.contains(target)) return;
      if (changesBtnRef.current?.contains(target)) return;
      if (target instanceof HTMLElement && target.closest('.wb-map-toast')) return;
      closePopover();
    };
    document.addEventListener('pointerdown', onPointerDown, true);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown, true);
    };
  }, [activePopover, closePopover]);

  useEffect(() => {
    if (!contextMenu) return;
    const closeOnScroll = () => setContextMenu(null);
    window.addEventListener('wheel', closeOnScroll, true);
    window.addEventListener('resize', closeOnScroll);
    return () => {
      window.removeEventListener('wheel', closeOnScroll, true);
      window.removeEventListener('resize', closeOnScroll);
    };
  }, [contextMenu]);

  useEffect(() => {
    if (!sectionDialog) return;
    const raf = requestAnimationFrame(() => {
      sectionDialogInputRef.current?.focus();
      if (sectionDialog.kind === 'rename-section') {
        sectionDialogInputRef.current?.select();
      }
    });
    return () => cancelAnimationFrame(raf);
  }, [sectionDialog]);

  useEffect(() => {
    const timers = pulsingTimersRef.current;
    return () => {
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
      if (hoverClearTimerRef.current !== null) {
        window.clearTimeout(hoverClearTimerRef.current);
      }
      for (const timer of timers.values()) {
        window.clearTimeout(timer);
      }
      timers.clear();
    };
  }, []);

  useEffect(() => {
    if (searchOpen) {
      requestAnimationFrame(() => searchInputRef.current?.focus());
    } else {
      setSearchQuery('');
      setSearchActiveIdx(0);
    }
  }, [searchOpen]);

  useEffect(() => {
    if (!edgeTooltip) return;
    const closeOnScroll = () => setEdgeTooltip(null);
    window.addEventListener('wheel', closeOnScroll, true);
    window.addEventListener('resize', closeOnScroll);
    return () => {
      window.removeEventListener('wheel', closeOnScroll, true);
      window.removeEventListener('resize', closeOnScroll);
    };
  }, [edgeTooltip !== null]);

  useEffect(() => {
    setEdgeTooltip(null);
  }, [activeTier, activeFilterKey]);

  const activeFocusId = activeTier === 'macro' ? null : (selectedNodeId ?? hoveredNodeId);
  const contextMenuEdge = contextMenu?.target.kind === 'edge' ? contextMenu.target.edge : null;
  const pinnedTooltipEdge =
    edgeTooltip?.pinned && edgeTooltip.role !== 'meso-bundle' ? (edgeTooltip.edge ?? null) : null;
  const focusCone = useMemo(() => {
    if (!activeFocusId && !contextMenuEdge && !pinnedTooltipEdge) return null;
    const nodeIds = new Set<string>();
    const edgeIds = new Set<string>();
    if (activeFocusId) {
      nodeIds.add(activeFocusId);
      for (const e of filteredEdges) {
        if (e.source === activeFocusId || e.target === activeFocusId) {
          nodeIds.add(e.source);
          nodeIds.add(e.target);
          edgeIds.add(e.id);
        }
      }
    }
    if (contextMenuEdge) {
      nodeIds.add(contextMenuEdge.source);
      nodeIds.add(contextMenuEdge.target);
      edgeIds.add(contextMenuEdge.id);
    }
    if (pinnedTooltipEdge) {
      nodeIds.add(pinnedTooltipEdge.source);
      nodeIds.add(pinnedTooltipEdge.target);
      edgeIds.add(pinnedTooltipEdge.id);
    }
    return { nodeIds, edgeIds };
  }, [activeFocusId, contextMenuEdge, pinnedTooltipEdge, filteredEdges]);

  const handleToggleCollapse = useCallback(
    (clusterId: string) => {
      cancelPendingFocus();
      setCollapsedClusters((prev) => {
        const next = new Set(prev);
        if (next.has(clusterId)) next.delete(clusterId);
        else next.add(clusterId);
        return next;
      });
    },
    [cancelPendingFocus],
  );

  const handleFocusContainer = useCallback(
    (clusterId: string) => {
      cancelPendingFocus();
      const layouts = tierLayoutsRef.current;
      if (!layouts) return;

      const targetTier: ZoomTier = activeTierRef.current === 'macro' ? 'meso' : activeTierRef.current;
      const targetLayout = layouts[targetTier];
      const container = targetLayout.containers.find((c) => c.id === clusterId);
      if (!container) return;

      focusedClusterIdRef.current = clusterId;
      setFocusedClusterId(clusterId);
      setHoveredClusterId(null);

      const nextDetailMode: DetailMode | undefined =
        activeTierRef.current === 'macro'
          ? detailModeRef.current === 'macro'
            ? 'meso'
            : 'auto'
          : undefined;

      if (container.collapsed) {
        pendingFitClusterRef.current = clusterId;
        if (activeTierRef.current === 'macro') {
          scheduleTierTransition('meso', null, nextDetailMode);
        }
        setCollapsedClusters((prev) => {
          const next = new Set(prev);
          next.delete(clusterId);
          return next;
        });
        return;
      }

      const metrics = getViewportMetrics(inspectorOpenRef.current);
      const cam =
        targetTier === 'micro'
          ? computeMicroFocusCamera(targetLayout, getViewport(), metrics, {
              selectedNodeId: null,
              focusedClusterId: clusterId,
              targetZoom: AUTO_ZOOM_THRESHOLDS.microTargetZoom,
            })
          : computeClusterFitCamera(container, metrics);

      if (activeTierRef.current === 'macro') {
        scheduleTierTransition('meso', cam, nextDetailMode);
      } else if (cam) {
        commitCamera(cam, 260);
      }
    },
    [cancelPendingFocus, commitCamera, getViewport, getViewportMetrics, scheduleTierTransition],
  );

  const handleGoOverview = useCallback(() => {
    cancelPendingFocus();
    focusedClusterIdRef.current = null;
    setFocusedClusterId(null);
    setHoveredClusterId(null);
    const layouts = tierLayoutsRef.current;
    if (!layouts) return;
    const cam = computeOverviewFitCamera(layouts.macro, getViewportMetrics(inspectorOpenRef.current));
    scheduleTierTransition('macro', cam, 'macro');
  }, [cancelPendingFocus, getViewportMetrics, scheduleTierTransition]);

  const handleClickClaimCard = useCallback(
    (claimId: string) => {
      cancelPendingFocus();
      closePopover();
      setEdgeTooltip(null);
      setSelectedNodeId(claimId);

      const layouts = tierLayoutsRef.current;
      const curLayout = layouts ? layouts[activeTierRef.current] : null;
      if (!curLayout) return;

      const cid = curLayout.nodeToCluster.get(claimId) ?? null;
      if (focusedClusterIdRef.current && cid && cid !== focusedClusterIdRef.current) {
        focusedClusterIdRef.current = cid;
        setFocusedClusterId(cid);
      }

      const claimPos = curLayout.claims.find((c) => c.id === claimId);
      if (!claimPos) return;
      const parent = claimPos.parentId
        ? curLayout.containers.find((c) => c.id === claimPos.parentId)
        : undefined;
      const absRect = {
        x: (parent?.x ?? 0) + claimPos.x,
        y: (parent?.y ?? 0) + claimPos.y,
        width: claimPos.width,
        height: claimPos.height,
      };
      const metrics = getViewportMetrics(true);
      const safePan = computeInspectorSafePan(
        absRect,
        getViewport(),
        metrics.shellWidth,
        metrics.inspectorWidth,
      );
      if (safePan) {
        commitCamera(safePan, 220);
      }
    },
    [cancelPendingFocus, closePopover, commitCamera, getViewport, getViewportMetrics],
  );

  const showToast = useCallback(
    (
      message: string,
      tone: 'neutral' | 'ok' | 'warn' = 'neutral',
      action?: MapToastAction,
    ) => {
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
      const id = ++toastSeqRef.current;
      setToast({ id, message, tone, action });
      toastTimerRef.current = window.setTimeout(() => {
        setToast((cur) => (cur && cur.id === id ? null : cur));
        toastTimerRef.current = null;
      }, action ? 6500 : 3400);
    },
    [],
  );

  const openContextMenuAt = useCallback(
    (ev: ReactMouseEvent, target: ContextMenuTarget) => {
      const rect = canvasRef.current?.getBoundingClientRect();
      const x = rect ? Math.round(ev.clientX - rect.left) : ev.clientX;
      const y = rect ? Math.round(ev.clientY - rect.top) : ev.clientY;
      setEdgeTooltip(null);
      setContextMenu({ x, y, target });
    },
    [],
  );

  const getCanvasPointerCoords = useCallback((ev: ReactMouseEvent): { x: number; y: number } => {
    const rect = canvasRef.current?.getBoundingClientRect();
    return {
      x: rect ? Math.round(ev.clientX - rect.left) : ev.clientX,
      y: rect ? Math.round(ev.clientY - rect.top) : ev.clientY,
    };
  }, []);

  const buildEdgeTooltipPayload = useCallback(
    (
      edgeData: CausalEdgeData,
      coords: { x: number; y: number },
      pinned: boolean,
    ): EdgeTooltipState | null => {
      if (edgeData.role === 'meso-bundle') {
        const pairs = edgeData.bundlePairs ?? [];
        if (pairs.length === 0 && !edgeData.labelText) return null;
        return {
          edgeId: edgeData.rawEdgeId,
          pinned,
          x: coords.x,
          y: coords.y,
          role: 'meso-bundle',
          kind: edgeData.kind,
          relationLabel: edgeData.labelText,
          sourceTitle: '',
          targetTitle: '',
          bundlePairs: pairs,
          bundleCount: edgeData.bundleCount,
        };
      }
      if (
        edgeData.role === 'intra-claim' ||
        edgeData.role === 'cross-claim' ||
        edgeData.role === 'preview-add'
      ) {
        const note = (edgeData.edge?.note ?? edgeData.tooltipText ?? '').trim();
        return {
          edgeId: edgeData.rawEdgeId,
          pinned,
          x: coords.x,
          y: coords.y,
          role: edgeData.role,
          edge: edgeData.edge,
          kind: edgeData.kind,
          relationLabel: edgeData.labelText,
          sourceTitle: edgeData.sourceTitle ?? '',
          targetTitle: edgeData.targetTitle ?? '',
          note: note || undefined,
          isPreviewRemove: Boolean(edgeData.isPreviewRemove),
        };
      }
      return null;
    },
    [],
  );

  const handleEdgeTooltipEnter = useCallback(
    (ev: ReactMouseEvent, edgeData: CausalEdgeData) => {
      const coords = getCanvasPointerCoords(ev);
      const next = buildEdgeTooltipPayload(edgeData, coords, false);
      if (!next) return;
      setEdgeTooltip((prev) => (prev?.pinned ? prev : next));
    },
    [getCanvasPointerCoords, buildEdgeTooltipPayload],
  );

  const handleEdgeTooltipMove = useCallback(
    (ev: ReactMouseEvent, edgeData: CausalEdgeData) => {
      const coords = getCanvasPointerCoords(ev);
      setEdgeTooltip((prev) => {
        if (!prev || prev.pinned || prev.edgeId !== edgeData.rawEdgeId) return prev;
        if (Math.abs(prev.x - coords.x) < 2 && Math.abs(prev.y - coords.y) < 2) return prev;
        return { ...prev, x: coords.x, y: coords.y };
      });
    },
    [getCanvasPointerCoords],
  );

  const handleEdgeTooltipLeave = useCallback((edgeData: CausalEdgeData) => {
    setEdgeTooltip((prev) =>
      prev && !prev.pinned && prev.edgeId === edgeData.rawEdgeId ? null : prev,
    );
  }, []);

  const handleEdgeTooltipClick = useCallback(
    (ev: ReactMouseEvent, edgeData: CausalEdgeData) => {
      setContextMenu(null);
      const coords = getCanvasPointerCoords(ev);
      const next = buildEdgeTooltipPayload(edgeData, coords, true);
      if (!next) return;
      setEdgeTooltip((prev) =>
        prev && prev.pinned && prev.edgeId === edgeData.rawEdgeId ? null : next,
      );
    },
    [getCanvasPointerCoords, buildEdgeTooltipPayload],
  );

  const handleOpenSource = useCallback(
    (art: ArtifactChip) => {
      openSourceArtifact(transport, art).catch((err) => {
        showToast(err instanceof Error ? err.message : 'Unable to open source file', 'warn');
      });
    },
    [transport, showToast],
  );

  const handleOpenPrimarySource = useCallback(
    (claim: GraphNode) => {
      const primary = selectPrimarySourceArtifact(claim.artifacts ?? []);
      if (!primary) return;
      handleOpenSource(primary);
    },
    [handleOpenSource],
  );

  const deliverToAcpiraOrCopy = useCallback(
    async (
      method: 'acpira.quote' | 'acpira.verify',
      params: Record<string, unknown>,
      fallbackText: string,
      messages: { delivered: string; copied: string; failed: string },
    ) => {
      let delivered = false;
      try {
        const res = await transport.call<{ delivered?: boolean }>(method, params);
        delivered = Boolean(res?.delivered);
      } catch {
        delivered = false;
      }
      if (delivered) {
        showToast(messages.delivered, 'ok');
        return;
      }
      const copied = await transport.copyText(fallbackText);
      showToast(copied ? messages.copied : messages.failed, copied ? 'neutral' : 'warn');
    },
    [transport, showToast],
  );

  const handleQuoteText = useCallback(
    (text: string, subjectLabel: string, claimIds?: string[]) => {
      const params: Record<string, unknown> = { text };
      if (claimIds && claimIds.length > 0) {
        params.claim_ids = claimIds;
      }
      void deliverToAcpiraOrCopy('acpira.quote', params, text, {
        delivered: `Quoted ${subjectLabel} in Acpira`,
        copied: 'Acpira offline · copied quote to clipboard',
        failed: 'Acpira offline · unable to copy quote',
      });
    },
    [deliverToAcpiraOrCopy],
  );

  const handleQuoteClaim = useCallback(
    (claim: GraphNode) => {
      handleQuoteText(formatInlineClaimQuote(claim), claim.id, [claim.id]);
    },
    [handleQuoteText],
  );

  const handleFocusAcpiraSession = useCallback(
    async (sessionId: string) => {
      try {
        const res = await transport.call<{ delivered?: boolean; reason?: string }>('acpira.focus', {
          session_id: sessionId,
        });
        if (res?.delivered) {
          showToast('Focused session in Acpira', 'ok');
        } else {
          showToast(res?.reason || 'Acpira offline · unable to focus session', 'warn');
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Unable to focus Acpira session', 'warn');
      }
    },
    [transport, showToast],
  );

  const handleOpenComputeJob = useCallback(
    (studyId?: string | null) => {
      if (onOpenComputeView) {
        onOpenComputeView(studyId);
        return;
      }
      if (transport.openView) {
        void transport.openView('compute', { studyId: studyId ?? undefined });
      }
    },
    [onOpenComputeView, transport],
  );

  const handleUnlinkActivity = useCallback(
    async (activityId: string, claimId: string) => {
      try {
        const res = await transport.call<{ unlinked?: boolean }>('activity.unlink', {
          activity_id: activityId,
          claim_id: claimId,
        });
        await onRefreshGraph();
        if (res?.unlinked) {
          showToast(`Unlinked activity from ${claimId}`, 'ok');
        } else {
          showToast(`Could not unlink activity from ${claimId}`, 'warn');
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Unable to unlink activity', 'warn');
      }
    },
    [transport, onRefreshGraph, showToast],
  );

  const handleVerifyClaim = useCallback(
    async (claim: GraphNode) => {
      const lines = [
        `Verify claim [${claim.id}]: ${claim.title}`,
        `Kind: ${formatClaimKindLabel(claim.kind)} | Status: ${formatStatusLabel(claim.status)} | Section: ${getNodeClusterLabel(claim)}`,
      ];
      const summary = selectCardBodyText(claim);
      if (summary) {
        lines.push(`Summary: ${summary}`);
      }
      const sources = selectSourceArtifacts(claim.artifacts ?? []).filter((art) =>
        Boolean(resolveArtifactOpenTarget(art)),
      );
      if (sources.length > 0) {
        lines.push('Sources:');
        for (const art of sources) {
          const rawPath = resolveArtifactOpenTarget(art);
          const range =
            art.line_start && art.line_start > 0
              ? art.line_end && art.line_end > art.line_start
                ? `:${art.line_start}-${art.line_end}`
                : `:${art.line_start}`
              : '';
          const anchor = (art.anchor ?? '').trim() ? ` (${art.anchor!.trim()})` : '';
          lines.push(`- ${rawPath}${range}${anchor}`);
        }
      }
      lines.push(
        'Check the underlying derivation, code, or data against the claim statement and parameter regime, then update the claim status and evidence if verified or report any discrepancy.',
      );
      const prompt = lines.join('\n');

      await deliverToAcpiraOrCopy(
        'acpira.verify',
        { prompt, claim_id: claim.id },
        prompt,
        {
          delivered: `Opened verification chat for ${claim.id} in Acpira`,
          copied: 'Acpira offline · copied verification prompt',
          failed: 'Acpira offline · unable to copy verification prompt',
        },
      );
    },
    [deliverToAcpiraOrCopy],
  );

  const handleMarkClaimStale = useCallback(
    async (claim: GraphNode) => {
      try {
        const report = await transport.call<{
          directly_affected?: string[];
          transitively_affected?: string[];
        }>('kg.mark_claim_stale', { claim_id: claim.id });
        await onRefreshGraph();
        const downstream = new Set<string>([
          ...(report?.directly_affected ?? []),
          ...(report?.transitively_affected ?? []),
        ]);
        downstream.delete(claim.id);
        showToast(
          downstream.size > 0
            ? `Marked ${claim.id} stale (${downstream.size} downstream flagged)`
            : `Marked ${claim.id} stale`,
          'warn',
        );
      } catch (err) {
        showToast(err instanceof Error ? err.message : `Unable to mark ${claim.id} stale`, 'warn');
      }
    },
    [transport, onRefreshGraph, showToast],
  );

  const handleCopyClaimId = useCallback(
    async (claim: GraphNode) => {
      const ok = await transport.copyText(claim.id);
      showToast(ok ? `Copied ${claim.id}` : 'Unable to copy ID', ok ? 'ok' : 'warn');
    },
    [transport, showToast],
  );

  const handleMoveClaimSection = useCallback(
    async (claim: GraphNode, cluster: string) => {
      try {
        await transport.call('kg.move_claim_section', { claim_id: claim.id, cluster });
        await onRefreshGraph();
        showToast(`Moved ${claim.id} to ${cluster}`, 'ok');
      } catch (err) {
        showToast(err instanceof Error ? err.message : `Unable to move ${claim.id}`, 'warn');
      }
    },
    [transport, onRefreshGraph, showToast],
  );

  const handleSetClaimRole = useCallback(
    async (claim: GraphNode, priority: ClaimPriority) => {
      try {
        await transport.call('kg.set_claim_role', { claim_id: claim.id, priority });
        await onRefreshGraph();
        showToast(`Set ${claim.id} role to ${formatClaimPriorityLabel(priority)}`, 'ok');
      } catch (err) {
        showToast(err instanceof Error ? err.message : `Unable to update role`, 'warn');
      }
    },
    [transport, onRefreshGraph, showToast],
  );

  const handleRequestDeleteClaim = useCallback(
    (claim: GraphNode) => {
      const connectedEdgeCount = (graph?.edges ?? []).filter(
        (e) => e.source === claim.id || e.target === claim.id,
      ).length;
      setConfirmDeleteError(null);
      setConfirmDelete({ kind: 'claim', claim, connectedEdgeCount });
    },
    [graph?.edges],
  );

  const handleQuoteSection = useCallback(
    (label: string, sectionIndex: number, claimIds: string[]) => {
      void handleQuoteText(
        formatInlineSectionQuote(label, sectionIndex),
        `§${sectionIndex} ${label}`,
        claimIds,
      );
    },
    [handleQuoteText],
  );

  const handleCopySectionIds = useCallback(
    async (label: string, claimIds: string[]) => {
      const ok = await transport.copyText(claimIds.join(', '));
      const countLabel = claimIds.length === 1 ? '1 claim ID' : `${claimIds.length} claim IDs`;
      showToast(
        ok ? `Copied ${countLabel} from ${label}` : 'Unable to copy IDs',
        ok ? 'ok' : 'warn',
      );
    },
    [transport, showToast],
  );

  const handleOpenSectionInMicro = useCallback(
    (clusterId: string) => {
      cancelPendingFocus();
      setContextMenu(null);
      const layouts = tierLayoutsRef.current;
      if (!layouts) return;

      focusedClusterIdRef.current = clusterId;
      setFocusedClusterId(clusterId);
      setHoveredClusterId(null);
      setHoveredEdgeState(null);

      if (collapsedClusters.has(clusterId)) {
        pendingMicroFocusClusterRef.current = clusterId;
        scheduleTierTransition('micro', null, 'micro');
        setCollapsedClusters((prev) => {
          const next = new Set(prev);
          next.delete(clusterId);
          return next;
        });
        return;
      }

      const metrics = getViewportMetrics(inspectorOpenRef.current);
      const cam = computeMicroFocusCamera(layouts.micro, getViewport(), metrics, {
        selectedNodeId: null,
        focusedClusterId: clusterId,
        targetZoom: AUTO_ZOOM_THRESHOLDS.microTargetZoom,
      });
      scheduleTierTransition('micro', cam, 'micro');
    },
    [cancelPendingFocus, collapsedClusters, getViewport, getViewportMetrics, scheduleTierTransition],
  );

  const handleQuoteEdge = useCallback(
    (edge: GraphEdge, relationLabel: string) => {
      const { flowSource, flowTarget } = orientEdgeForFlow(edge);
      void handleQuoteText(
        formatInlineEdgeQuote(flowSource, flowTarget, relationLabel),
        `link ${flowSource} → ${flowTarget}`,
        [flowSource, flowTarget],
      );
    },
    [handleQuoteText],
  );

  const handleRequestRemoveEdge = useCallback(
    (edge: GraphEdge, sourceTitle: string, targetTitle: string, relationLabel: string) => {
      setConfirmDeleteError(null);
      setConfirmDelete({ kind: 'edge', edge, sourceTitle, targetTitle, relationLabel });
    },
    [],
  );

  const handleSubmitConfirmDelete = useCallback(async () => {
    if (!confirmDelete || confirmDeleteBusy) return;
    setConfirmDeleteBusy(true);
    setConfirmDeleteError(null);
    try {
      if (confirmDelete.kind === 'claim') {
        await transport.call<{ deleted_id?: string; removed_edges?: number; change_id?: string }>(
          'kg.delete_claim',
          { claim_id: confirmDelete.claim.id },
        );
        if (selectedNodeId === confirmDelete.claim.id) {
          setSelectedNodeId(null);
        }
        await onRefreshGraph();
        setShowResearcherEdits(true);
        setConfirmDelete(null);
        showToast(`Deleted ${confirmDelete.claim.id} · Undo in Changes`, 'ok');
      } else {
        await transport.call<{ change_id?: string }>('kg.remove_edge', {
          source: confirmDelete.edge.source,
          target: confirmDelete.edge.target,
          kind: confirmDelete.edge.kind,
        });
        await onRefreshGraph();
        setShowResearcherEdits(true);
        setConfirmDelete(null);
        showToast(`Removed ${confirmDelete.relationLabel} link · Undo in Changes`, 'ok');
      }
    } catch (err) {
      setConfirmDeleteError(err instanceof Error ? err.message : 'Unable to complete deletion');
    } finally {
      setConfirmDeleteBusy(false);
    }
  }, [confirmDelete, confirmDeleteBusy, transport, selectedNodeId, onRefreshGraph, showToast]);

  const handleOpenNewSectionDialog = useCallback((claim: GraphNode) => {
    setSectionDialogError(null);
    setSectionDialogInput('');
    setSectionDialog({ kind: 'new-section', claim });
  }, []);

  const handleOpenRenameSectionDialog = useCallback((oldCluster: string, sectionIndex: number) => {
    setSectionDialogError(null);
    setSectionDialogInput(oldCluster);
    setSectionDialog({ kind: 'rename-section', oldCluster, sectionIndex });
  }, []);

  const handleSubmitSectionDialog = useCallback(async () => {
    if (!sectionDialog || sectionDialogBusy) return;
    const trimmed = sectionDialogInput.trim();
    if (!trimmed) {
      setSectionDialogError('Section name cannot be empty.');
      return;
    }
    if (sectionDialog.kind === 'rename-section' && trimmed === sectionDialog.oldCluster) {
      setSectionDialog(null);
      return;
    }
    setSectionDialogBusy(true);
    setSectionDialogError(null);
    try {
      if (sectionDialog.kind === 'new-section') {
        await transport.call('kg.move_claim_section', {
          claim_id: sectionDialog.claim.id,
          cluster: trimmed,
        });
        await onRefreshGraph();
        setSectionDialog(null);
        showToast(`Moved ${sectionDialog.claim.id} to ${trimmed}`, 'ok');
      } else {
        const res = await transport.call<{ updated_count?: number }>('kg.rename_section', {
          old_cluster: sectionDialog.oldCluster,
          new_cluster: trimmed,
        });
        const updatedCount = typeof res?.updated_count === 'number' ? res.updated_count : 0;
        if (updatedCount === 0) {
          await onRefreshGraph();
          setSectionDialog(null);
          showToast(`No claims matched section "${sectionDialog.oldCluster}"`, 'warn');
          return;
        }
        const oldClusterId = clusterIdForLabel(sectionDialog.oldCluster);
        const newClusterId = clusterIdForLabel(trimmed);
        await onRefreshGraph();
        if (oldClusterId !== newClusterId) {
          setCollapsedClusters((prev) => {
            if (!prev.has(oldClusterId)) return prev;
            const next = new Set(prev);
            next.delete(oldClusterId);
            next.add(newClusterId);
            return next;
          });
          if (focusedClusterIdRef.current === oldClusterId) {
            focusedClusterIdRef.current = newClusterId;
            setFocusedClusterId(newClusterId);
          }
          setHoveredClusterId((cur) => (cur === oldClusterId ? newClusterId : cur));
        }
        setSectionDialog(null);
        showToast(`Renamed section to ${trimmed}`, 'ok');
      }
    } catch (err) {
      setSectionDialogError(err instanceof Error ? err.message : 'Unable to update section');
    } finally {
      setSectionDialogBusy(false);
    }
  }, [sectionDialog, sectionDialogBusy, sectionDialogInput, transport, onRefreshGraph, showToast]);

  const handleContextMenuClaim = useCallback(
    (ev: ReactMouseEvent, claim: GraphNode) => {
      openContextMenuAt(ev, {
        kind: 'claim',
        claim,
        primarySource: selectPrimarySourceArtifact(claim.artifacts ?? []),
        activeWork: activeWorkByClaim.get(claim.id) ?? [],
      });
    },
    [openContextMenuAt, activeWorkByClaim],
  );

  const handleContextMenuSection = useCallback(
    (ev: ReactMouseEvent, clusterId: string, label: string, summary: ClusterSummary) => {
      openContextMenuAt(ev, {
        kind: 'macro-section',
        clusterId,
        label,
        sectionIndex: summary.sectionIndex,
        claimIds: summary.nodeIds,
      });
    },
    [openContextMenuAt],
  );

  const handleContextMenuSectionHeader = useCallback(
    (
      ev: ReactMouseEvent,
      clusterId: string,
      label: string,
      summary: ClusterSummary,
      collapsed: boolean,
    ) => {
      openContextMenuAt(ev, {
        kind: 'section-header',
        clusterId,
        label,
        sectionIndex: summary.sectionIndex,
        claimIds: summary.nodeIds,
        collapsed,
      });
    },
    [openContextMenuAt],
  );

  const handleContextMenuEdge = useCallback(
    (
      ev: ReactMouseEvent,
      edge: GraphEdge,
      sourceTitle: string,
      targetTitle: string,
      relationLabel: string,
    ) => {
      openContextMenuAt(ev, {
        kind: 'edge',
        edge,
        sourceTitle,
        targetTitle,
        relationLabel,
      });
    },
    [openContextMenuAt],
  );

  const allSections = useMemo<ContextMenuSectionOption[]>(() => {
    const { summaries } = buildClusterSummaries(graph?.nodes ?? []);
    return summaries.map((s) => ({
      clusterId: s.id,
      label: s.label,
      sectionIndex: s.sectionIndex,
    }));
  }, [graph?.nodes]);

  const contextMenuActions = useMemo<ContextMenuActions>(
    () => ({
      onQuoteClaim: handleQuoteClaim,
      onVerifyClaim: (claim) => void handleVerifyClaim(claim),
      onFocusAcpiraSession: (sessionId) => void handleFocusAcpiraSession(sessionId),
      onOpenComputeView: handleOpenComputeJob,
      onMarkClaimStale: (claim) => void handleMarkClaimStale(claim),
      onCopyClaimId: (claim) => void handleCopyClaimId(claim),
      onOpenSource: handleOpenSource,
      onMoveClaimSection: (claim, cluster) => void handleMoveClaimSection(claim, cluster),
      onPromptNewSection: handleOpenNewSectionDialog,
      onSetClaimRole: (claim, priority) => void handleSetClaimRole(claim, priority),
      onDeleteClaim: handleRequestDeleteClaim,
      onQuoteSection: handleQuoteSection,
      onCopySectionIds: (label, claimIds) => void handleCopySectionIds(label, claimIds),
      onOpenSectionInMicro: handleOpenSectionInMicro,
      onToggleCollapseSection: handleToggleCollapse,
      onPromptRenameSection: handleOpenRenameSectionDialog,
      onQuoteEdge: handleQuoteEdge,
      onRemoveEdge: handleRequestRemoveEdge,
    }),
    [
      handleQuoteClaim,
      handleVerifyClaim,
      handleFocusAcpiraSession,
      handleOpenComputeJob,
      handleMarkClaimStale,
      handleCopyClaimId,
      handleOpenSource,
      handleMoveClaimSection,
      handleOpenNewSectionDialog,
      handleSetClaimRole,
      handleRequestDeleteClaim,
      handleQuoteSection,
      handleCopySectionIds,
      handleOpenSectionInMicro,
      handleToggleCollapse,
      handleOpenRenameSectionDialog,
      handleQuoteEdge,
      handleRequestRemoveEdge,
    ],
  );

  const handleOpenLightbox = useCallback((fig: LightboxFigure) => {
    setLightboxFigure(fig);
  }, []);

  const handleHoverEdge = useCallback(
    (edgeId: string | null, endpoints: readonly [string, string] | null) => {
      setHoveredEdgeState(edgeId && endpoints ? { id: edgeId, endpoints } : null);
    },
    [],
  );

  const handleToggleLegend = useCallback(() => {
    setShowLegend((prev) => {
      const next = !prev;
      accessBoolStorage(LEGEND_STORAGE_KEY, 'set', next);
      return next;
    });
  }, []);

  const hasVisibleGraph = Boolean(
    !loading &&
      graph &&
      graph.nodes.length > 0 &&
      filteredNodes.length > 0 &&
      !layoutError &&
      activeLayout,
  );

  useEffect(() => {
    const stageEl = flowStageRef.current;
    if (!stageEl || !hasVisibleGraph) return;

    const refreshOrigin = () => {
      const r = stageEl.getBoundingClientRect();
      stageOriginRef.current = { left: r.left, top: r.top };
    };
    refreshOrigin();

    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      e.stopPropagation();
      lastPointerClientRef.current = { clientX: e.clientX, clientY: e.clientY };

      const wheelDeltaY = (e as WheelEvent & { wheelDeltaY?: number }).wheelDeltaY;
      const gesture = classifyWheelGesture(
        {
          deltaX: e.deltaX,
          deltaY: e.deltaY,
          deltaMode: e.deltaMode,
          ctrlKey: e.ctrlKey,
          metaKey: e.metaKey,
          wheelDeltaY,
        },
        wheelSessionRef.current,
      );

      const vp = getViewport();
      if (gesture === 'pan') {
        const scale = e.deltaMode === 1 ? 28 : e.deltaMode === 2 ? 280 : 1;
        void setViewport(
          { x: vp.x - e.deltaX * scale, y: vp.y - e.deltaY * scale, zoom: vp.zoom },
          { duration: 0 },
        );
        return;
      }

      const origin = stageOriginRef.current;
      const mx = e.clientX - origin.left;
      const my = e.clientY - origin.top;
      const factor =
        e.ctrlKey || e.metaKey
          ? Math.exp(-clamp(e.deltaY, -80, 80) * 0.01)
          : Math.pow(
              2,
              -clamp(
                e.deltaMode === 1 ? e.deltaY * 32 : e.deltaMode === 2 ? e.deltaY * 320 : e.deltaY,
                -240,
                240,
              ) / 380,
            );
      const limits = zoomLimitsRef.current;
      const nextZoom = clamp(vp.zoom * factor, limits.minZoom, limits.maxZoom);
      if (Math.abs(nextZoom - vp.zoom) < 1e-6) return;

      const wx = (mx - vp.x) / vp.zoom;
      const wy = (my - vp.y) / vp.zoom;
      void setViewport(
        { x: mx - wx * nextZoom, y: my - wy * nextZoom, zoom: nextZoom },
        { duration: 0 },
      );
    };

    stageEl.addEventListener('wheel', onWheel, { passive: false, capture: true });
    window.addEventListener('resize', refreshOrigin);
    return () => {
      stageEl.removeEventListener('wheel', onWheel, { capture: true });
      window.removeEventListener('resize', refreshOrigin);
    };
  }, [getViewport, setViewport, hasVisibleGraph]);

  const proposals = graph?.proposals ?? [];
  const changeHistory = graph?.change_history ?? [];
  const unseenAgentChanges = useMemo(() => {
    if (typeof graph?.unseen_agent_changes === 'number') {
      return Math.max(0, graph.unseen_agent_changes);
    }
    return changeHistory.filter((entry) => entry.actor_kind === 'agent' && !entry.seen).length;
  }, [graph?.unseen_agent_changes, changeHistory]);
  const hasAnyChanges = proposals.length > 0 || changeHistory.length > 0;
  const changesBadgeCount = proposals.length + unseenAgentChanges;
  const agentChangeCount = useMemo(
    () => changeHistory.filter((entry) => entry.actor_kind === 'agent').length,
    [changeHistory],
  );
  const researcherChangeCount = useMemo(
    () => changeHistory.filter((entry) => entry.actor_kind === 'researcher').length,
    [changeHistory],
  );
  const hiddenResearcherChangeCount = useMemo(
    () =>
      changeHistory.filter(
        (entry) =>
          entry.actor_kind === 'researcher' &&
          entry.action !== 'apply_proposal' &&
          entry.action !== 'dismiss_proposal',
      ).length,
    [changeHistory],
  );
  const effectiveShowResearcherEdits =
    showResearcherEdits || (agentChangeCount === 0 && researcherChangeCount > 0);
  const visibleChangeHistory = useMemo(
    () =>
      effectiveShowResearcherEdits
        ? changeHistory
        : changeHistory.filter(
            (entry) =>
              entry.actor_kind === 'agent' ||
              entry.action === 'apply_proposal' ||
              entry.action === 'dismiss_proposal',
          ),
    [changeHistory, effectiveShowResearcherEdits],
  );

  const selectedNode = useMemo(
    () => (selectedNodeId ? (graph?.nodes.find((n) => n.id === selectedNodeId) ?? null) : null),
    [graph, selectedNodeId],
  );

  useEffect(() => {
    if (selectedNode) {
      setPresentedNode(selectedNode);
    }
  }, [selectedNode]);

  const handleInspectorExited = useCallback(() => {
    setPresentedNode(null);
  }, []);

  const inspectorPhase = usePresenceTransition(
    Boolean(selectedNode),
    INSPECTOR_TRANSITION_MS,
    handleInspectorExited,
  );
  const legendPhase = usePresenceTransition(showLegend && hasVisibleGraph, LEGEND_TRANSITION_MS);

  const proposalOverlaysById = useMemo(() => {
    const map = new Map<string, ProposalPreviewOverlay>();
    if (!graph || proposals.length === 0) return map;
    for (const pr of proposals) {
      map.set(pr.proposal_id, buildProposalPreviewOverlay(pr, graph.nodes, graph.edges));
    }
    return map;
  }, [graph, proposals]);

  const historyOverlaysById = useMemo(() => {
    const map = new Map<string, ProposalPreviewOverlay>();
    for (const entry of changeHistory) {
      map.set(entry.change_id, buildHistoryPreviewOverlay(entry));
    }
    return map;
  }, [changeHistory]);

  const activeProposalPreview = useMemo<ProposalPreviewOverlay | null>(() => {
    if (activePopover !== 'changes' || !changesPreview) return null;
    if (changesPreview.kind === 'proposal') {
      return proposalOverlaysById.get(changesPreview.proposalId) ?? null;
    }
    return historyOverlaysById.get(changesPreview.changeId) ?? null;
  }, [activePopover, changesPreview, proposalOverlaysById, historyOverlaysById]);

  useEffect(() => {
    if (activePopover !== 'changes') return;
    if (!hasAnyChanges) {
      setActivePopover('none');
      setChangesPreview(null);
      return;
    }
    if (
      changesPreview?.kind === 'proposal' &&
      !proposals.some((p) => p.proposal_id === changesPreview.proposalId)
    ) {
      setChangesPreview(
        proposals.length > 0 ? { kind: 'proposal', proposalId: proposals[0].proposal_id } : null,
      );
    } else if (
      changesPreview?.kind === 'history' &&
      !changeHistory.some((h) => h.change_id === changesPreview.changeId)
    ) {
      setChangesPreview(null);
    }
  }, [activePopover, hasAnyChanges, proposals, changeHistory, changesPreview]);

  const openChangesPopover = useCallback(
    (requestedProposalId?: string) => {
      if (!hasAnyChanges) return;
      cancelPendingFocus();
      setContextMenu(null);
      setSearchOpen(false);
      setSelectedNodeId(null);
      setPrError(null);
      const nextPreview: ChangesPreviewTarget =
        requestedProposalId && proposals.some((p) => p.proposal_id === requestedProposalId)
          ? { kind: 'proposal', proposalId: requestedProposalId }
          : proposals.length > 0
            ? { kind: 'proposal', proposalId: proposals[0].proposal_id }
            : null;
      setActivePopover('changes');
      setChangesPreview(nextPreview);
    },
    [hasAnyChanges, proposals, cancelPendingFocus],
  );

  const handleMarkAllChangesSeen = useCallback(async () => {
    if (markingSeen) return;
    setMarkingSeen(true);
    setPrError(null);
    try {
      await transport.call('kg.mark_changes_seen', {});
      await onRefreshGraph();
    } catch (err) {
      setPrError(err instanceof Error ? err.message : 'Unable to mark changes as seen');
    } finally {
      setMarkingSeen(false);
    }
  }, [markingSeen, transport, onRefreshGraph]);

  const handleRevertChangeById = useCallback(
    async (changeId: string, successMessage: string) => {
      if (revertingChangeId !== null) return;
      setRevertingChangeId(changeId);
      setPrError(null);
      try {
        await transport.call('kg.revert_change', { change_id: changeId });
        await onRefreshGraph();
        showToast(successMessage, 'ok');
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Unable to revert change';
        setPrError(msg);
        showToast(msg, 'warn');
      } finally {
        setRevertingChangeId(null);
      }
    },
    [revertingChangeId, transport, onRefreshGraph, showToast],
  );

  const handleRevertChange = useCallback(
    async (entry: ChangeHistoryEntry) => {
      const prefix = entry.action === 'dismiss_proposal' ? 'Restored' : 'Reverted';
      await handleRevertChangeById(entry.change_id, `${prefix}: ${entry.summary}`);
    },
    [handleRevertChangeById],
  );

  const handleRefreshProposal = useCallback(
    async (pr: ProposalItem) => {
      if (refreshingPrId !== null || applyingPrId !== null || dismissingPrId !== null) return;
      setRefreshingPrId(pr.proposal_id);
      setPrError(null);
      try {
        const res = await transport.call<{
          status?: 'refreshed' | 'already_applied' | 'unapplicable';
          reason?: string;
        }>('kg.refresh_proposal', { proposal_id: pr.proposal_id });
        if (res?.status === 'already_applied' || res?.status === 'unapplicable') {
          const fallbackReason =
            res.status === 'already_applied'
              ? 'All changes in this proposal are already present in the graph.'
              : 'Target claims changed or were deleted; this proposal can no longer be applied.';
          setPrRefreshNotices((prev) => ({
            ...prev,
            [pr.proposal_id]: {
              status: res.status as 'already_applied' | 'unapplicable',
              reason: res.reason || fallbackReason,
            },
          }));
        } else {
          setPrRefreshNotices((prev) => {
            if (!(pr.proposal_id in prev)) return prev;
            const next = { ...prev };
            delete next[pr.proposal_id];
            return next;
          });
          showToast(`Refreshed preview for "${pr.title}"`, 'ok');
        }
        await onRefreshGraph();
      } catch (err) {
        setPrError(err instanceof Error ? err.message : 'Unable to refresh proposal preview');
      } finally {
        setRefreshingPrId(null);
      }
    },
    [refreshingPrId, applyingPrId, dismissingPrId, transport, onRefreshGraph, showToast],
  );

  const toggleChangesPopover = useCallback(() => {
    if (activePopover === 'changes') {
      closePopover();
    } else {
      openChangesPopover();
    }
  }, [activePopover, closePopover, openChangesPopover]);

  const frameProposalOnMap = useCallback(
    (overlay: ProposalPreviewOverlay, opts?: { switchToMesoIfMacro?: boolean }) => {
      const layouts = tierLayoutsRef.current;
      if (!layouts || overlay.affectedNodeIds.size === 0) return;

      const curTier = activeTierRef.current;
      const switchToMeso = curTier === 'macro' && Boolean(opts?.switchToMesoIfMacro);
      const targetTier: ZoomTier = switchToMeso ? 'meso' : curTier;
      if (targetTier === 'macro') return;

      let needsRecompute = false;
      const affectedClusters = new Set<string>();
      for (const nid of overlay.affectedNodeIds) {
        const targetNode = graph?.nodes.find((n) => n.id === nid);
        if (!targetNode) continue;
        const prio = normalizeClaimPriority(targetNode.priority);
        if (priorityScope === 'main' && prio !== 'core' && prio !== 'supporting') {
          needsRecompute = true;
        }
        if (
          effectiveStatusFilter !== 'all' &&
          (effectiveStatusFilter === 'active'
            ? !activeWorkByClaim.has(targetNode.id)
            : targetNode.status !== effectiveStatusFilter)
        ) {
          needsRecompute = true;
        }
        ensureNodeVisibleInFilters(nid);
        affectedClusters.add(clusterIdForLabel(getNodeClusterLabel(targetNode)));
      }
      if (affectedClusters.size > 0) {
        const collapsedToExpand: string[] = [];
        for (const cid of affectedClusters) {
          if (collapsedClusters.has(cid)) {
            collapsedToExpand.push(cid);
          }
        }
        if (collapsedToExpand.length > 0) {
          needsRecompute = true;
          setCollapsedClusters((prev) => {
            const next = new Set(prev);
            for (const cid of collapsedToExpand) {
              next.delete(cid);
            }
            return next;
          });
        }
      }

      if (needsRecompute) {
        pendingFrameProposalIdRef.current = overlay.proposalId;
        if (switchToMeso) {
          const nextMode: DetailMode =
            detailModeRef.current === 'macro' ? 'meso' : detailModeRef.current;
          scheduleTierTransition('meso', null, nextMode);
        }
        return;
      }

      const targetLayout = layouts[targetTier];
      const containerById = new Map(targetLayout.containers.map((c) => [c.id, c]));
      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;
      let matched = 0;

      for (const cl of targetLayout.claims) {
        if (!overlay.affectedNodeIds.has(cl.id)) continue;
        const parent = cl.parentId ? containerById.get(cl.parentId) : undefined;
        const ax = (parent?.x ?? 0) + cl.x;
        const ay = (parent?.y ?? 0) + cl.y;
        minX = Math.min(minX, ax);
        minY = Math.min(minY, ay);
        maxX = Math.max(maxX, ax + cl.width);
        maxY = Math.max(maxY, ay + cl.height);
        matched += 1;
      }

      if (matched === 0) {
        for (const c of targetLayout.containers) {
          if (!c.summary.nodeIds.some((nid) => overlay.affectedNodeIds.has(nid))) continue;
          minX = Math.min(minX, c.x);
          minY = Math.min(minY, c.y);
          maxX = Math.max(maxX, c.x + c.width);
          maxY = Math.max(maxY, c.y + c.height);
          matched += 1;
        }
      }

      if (matched === 0 || !Number.isFinite(minX)) return;

      const sz = canvasSizeRef.current;
      const metrics: ViewportMetrics = {
        shellWidth: Math.max(320, sz.width),
        height: Math.max(260, sz.height),
        inspectorWidth: Math.min(460, Math.round(sz.width * 0.45)),
      };
      const cam = computeFitBoundsCamera(
        { minX, minY, maxX, maxY },
        metrics,
        {
          padX: 52,
          padTop: 64,
          padBottom: 68,
          minZoom: 0.28,
          maxZoom: 0.92,
        },
      );

      if (switchToMeso) {
        const nextMode: DetailMode =
          detailModeRef.current === 'macro' ? 'meso' : detailModeRef.current;
        scheduleTierTransition('meso', cam, nextMode);
      } else {
        commitCamera(cam, 260);
      }
    },
    [
      activeWorkByClaim,
      collapsedClusters,
      commitCamera,
      ensureNodeVisibleInFilters,
      graph,
      priorityScope,
      scheduleTierTransition,
      effectiveStatusFilter,
    ],
  );

  useEffect(() => {
    if (!activeProposalPreview) {
      lastFramedProposalIdRef.current = null;
      pendingFrameProposalIdRef.current = null;
      return;
    }
    if (activeTier === 'macro') return;
    if (
      pendingFrameProposalIdRef.current === activeProposalPreview.proposalId &&
      tierLayouts &&
      tierLayouts[activeTier].filterKey === activeFilterKey
    ) {
      pendingFrameProposalIdRef.current = null;
      lastFramedProposalIdRef.current = activeProposalPreview.proposalId;
      const raf = requestAnimationFrame(() => frameProposalOnMap(activeProposalPreview));
      return () => cancelAnimationFrame(raf);
    }
    if (lastFramedProposalIdRef.current === activeProposalPreview.proposalId) return;
    lastFramedProposalIdRef.current = activeProposalPreview.proposalId;
    frameProposalOnMap(activeProposalPreview);
  }, [activeProposalPreview, activeTier, activeFilterKey, tierLayouts, frameProposalOnMap]);

  const allNodeIdSet = useMemo(
    () => new Set((graph?.nodes ?? []).map((n) => n.id)),
    [graph?.nodes],
  );

  const nodeById = useMemo(
    () => new Map(filteredNodes.map((n) => [n.id, n])),
    [filteredNodes],
  );

  const hoveredClaimEdgeId =
    edgeTooltip && edgeTooltip.role !== 'meso-bundle' ? edgeTooltip.edgeId : null;

  const filterHighlight = useMemo<FilterHighlightState | null>(() => {
    if (!hoveredFilter) return null;
    if (hoveredFilter === 'main' && priorityScope === 'main') return null;
    if (hoveredFilter !== 'main' && effectiveStatusFilter === hoveredFilter) return null;
    const nodeIds = new Set<string>();
    for (const n of filteredNodes) {
      if (hoveredFilter === 'main') {
        const p = normalizeClaimPriority(n.priority);
        if (p === 'core' || p === 'supporting') nodeIds.add(n.id);
      } else if (hoveredFilter === 'active') {
        if (activeWorkByClaim.has(n.id)) nodeIds.add(n.id);
      } else if (n.status === hoveredFilter) {
        nodeIds.add(n.id);
      }
    }
    return nodeIds.size > 0 ? { kind: hoveredFilter, nodeIds } : null;
  }, [hoveredFilter, priorityScope, effectiveStatusFilter, filteredNodes, activeWorkByClaim]);

  const focusContextValue = useMemo<FocusConeState>(
    () => ({
      activeTier,
      activeFocusId,
      selectedNodeId,
      focusedClusterId,
      hoveredClusterId,
      hoveredEdgeId: hoveredEdgeState?.id ?? null,
      hoveredEdgeEndpoints: hoveredEdgeState?.endpoints ?? null,
      hoveredClaimEdgeId,
      nodeIds: focusCone?.nodeIds ?? null,
      edgeIds: focusCone?.edgeIds ?? null,
      filterHighlight,
      previewOverlay: activeProposalPreview,
      activeWorkByClaim,
      pulsingNodeIds,
    }),
    [
      activeTier,
      activeFocusId,
      selectedNodeId,
      focusedClusterId,
      hoveredClusterId,
      hoveredEdgeState,
      hoveredClaimEdgeId,
      focusCone,
      filterHighlight,
      activeProposalPreview,
      activeWorkByClaim,
      pulsingNodeIds,
    ],
  );

  const rfNodes = useMemo<Node[]>(() => {
    if (!activeLayout) return [];
    const items: Node[] = [];

    if (activeTier === 'macro') {
      for (const c of activeLayout.containers) {
        items.push({
          id: c.id,
          type: 'overviewCard',
          position: { x: c.x, y: c.y },
          width: c.width,
          height: c.height,
          initialWidth: c.width,
          initialHeight: c.height,
          style: { width: c.width, height: c.height },
          draggable: false,
          selectable: false,
          zIndex: 2,
          data: {
            label: c.label,
            summary: c.summary,
            onOpenSection: handleFocusContainer,
            onHoverCluster: setHoveredClusterId,
            onContextMenuSection: handleContextMenuSection,
          } satisfies OverviewCardData,
        });
      }
      return items;
    }

    for (const c of activeLayout.containers) {
      items.push({
        id: c.id,
        type: 'topicContainer',
        position: { x: c.x, y: c.y },
        width: c.width,
        height: c.height,
        initialWidth: c.width,
        initialHeight: c.height,
        style: { width: c.width, height: c.height },
        draggable: false,
        selectable: false,
        zIndex: -1,
        data: {
          label: c.label,
          summary: c.summary,
          collapsed: c.collapsed,
          onToggleCollapse: handleToggleCollapse,
          onFocusContainer: handleFocusContainer,
          onHoverCluster: setHoveredClusterId,
          onContextMenuSectionHeader: handleContextMenuSectionHeader,
        } satisfies TopicContainerData,
      });
    }

    const isMicro = activeTier === 'micro';
    for (const pos of activeLayout.claims) {
      const claim = nodeById.get(pos.id);
      if (!claim) continue;

      const hasPlot = hasClaimFigure(claim);
      const hasHdf5 = claim.artifacts.some((a) => a.kind === 'hdf5');
      const hasCode = claim.artifacts.some((a) => isCodeArtifact(a));

      let previewSrc: string | null = null;
      let fullSrc: string | null = null;
      let figureName = '';
      let figurePath = '';

      if (isMicro && hasPlot) {
        const preview = claim.figure_previews?.find(
          (p) => p.path || p.preview_url || p.full_url || p.data_uri,
        );
        const plotArt = claim.artifacts.find(
          (a) => a.kind === 'plot' && (a.target || a.full_url || a.thumbnail_data_uri),
        );
        const relPath = preview?.path || plotArt?.target || null;
        const preferredUrl = preview?.full_url || plotArt?.full_url || null;
        const dataUri = preview?.data_uri || plotArt?.thumbnail_data_uri || claim.plot_thumbnail || null;

        fullSrc = transport.resolveImageUrl(relPath, preferredUrl, dataUri);
        previewSrc = transport.resolveCardPreviewUrl(
          relPath,
          preview?.preview_url ?? null,
          preferredUrl,
          dataUri,
          preview?.width ?? null,
        );
        figurePath = relPath ?? '';
        figureName = preview?.name || (relPath ? basenameOf(relPath) : 'Claim figure');
      }

      const effectiveTemplate =
        isMicro && !previewSrc && CARD_TEMPLATE_SPECS[pos.template].requiresFigure
          ? resolveCardTemplate(claim, false)
          : pos.template;
      const effectiveWidth =
        !isMicro || effectiveTemplate === pos.template
          ? pos.width
          : CARD_TEMPLATE_SPECS[effectiveTemplate].width;
      const minHeight = isMicro ? CARD_TEMPLATE_SPECS[effectiveTemplate].minHeight : pos.height;

      items.push({
        id: claim.id,
        type: 'claimCard',
        parentId: pos.parentId ?? undefined,
        extent: pos.parentId ? 'parent' : undefined,
        position: { x: pos.x, y: pos.y },
        width: effectiveWidth,
        initialWidth: effectiveWidth,
        initialHeight: pos.height,
        draggable: false,
        selectable: true,
        zIndex: 2,
        data: {
          claim,
          mode: isMicro ? 'micro' : 'meso',
          clusterId: pos.parentId,
          width: effectiveWidth,
          minHeight,
          template: effectiveTemplate,
          hasPlot,
          hasHdf5,
          hasCode,
          previewSrc,
          fullSrc,
          figureName,
          figurePath,
          onSelectClaim: handleClickClaimCard,
          onHoverClaim: handleHoverClaim,
          onOpenPrimarySource: handleOpenPrimarySource,
          onOpenSource: handleOpenSource,
          onOpenLightbox: handleOpenLightbox,
          onContextMenuClaim: handleContextMenuClaim,
        } satisfies ClaimCardData,
      });
    }

    return items;
  }, [
    activeLayout,
    activeTier,
    nodeById,
    transport,
    handleToggleCollapse,
    handleFocusContainer,
    handleClickClaimCard,
    handleHoverClaim,
    handleOpenPrimarySource,
    handleOpenSource,
    handleOpenLightbox,
    handleContextMenuClaim,
    handleContextMenuSection,
    handleContextMenuSectionHeader,
  ]);

  const nodeInternalsSync = useMemo(() => {
    const ids: string[] = [];
    const parts: string[] = [activeTier];
    for (const n of rfNodes) {
      ids.push(n.id);
      parts.push(
        `${n.id}:${n.type ?? ''}:${n.parentId ?? ''}:${Math.round(n.position.x)},${Math.round(n.position.y)}:${n.width ?? ''}x${n.height ?? ''}`,
      );
    }
    return { ids, sig: parts.join('|') };
  }, [activeTier, rfNodes]);

  // React Flow v12 requires updating node internals after dynamic layout/tier/parent changes
  // so parented claimCard handle bounds stay registered and intra-cluster edges never vanish.
  useEffect(() => {
    const ids = nodeInternalsSync.ids;
    if (ids.length === 0) return;
    let raf1 = 0;
    let raf2 = 0;
    raf1 = window.requestAnimationFrame(() => {
      updateNodeInternals(ids);
      raf2 = window.requestAnimationFrame(() => {
        updateNodeInternals(ids);
      });
    });
    return () => {
      if (raf1) window.cancelAnimationFrame(raf1);
      if (raf2) window.cancelAnimationFrame(raf2);
    };
  }, [nodeInternalsSync.sig, updateNodeInternals]);

  const rfEdges = useMemo<Edge[]>(() => {
    if (!activeLayout) return [];

    const sectionIdxById = new Map(
      activeLayout.containers.map((c) => [c.id, c.summary.sectionIndex]),
    );

    const items: Edge[] = activeLayout.clusterEdges.map((ce) => ({
      id: ce.id,
      source: ce.sourceClusterId,
      target: ce.targetClusterId,
      type: 'causalEdge',
      zIndex: 0,
      markerEnd: {
        type: MarkerType.ArrowClosed,
        width: 12,
        height: 12,
        color: 'var(--edge-macro)',
      },
      data: {
        rawEdgeId: ce.id,
        kind: ce.kinds[0] ?? 'depends_on',
        labelText: formatBundleKindsSummary(
          ce.kindCounts,
          ce.count,
          sectionIdxById.get(ce.sourceClusterId),
          sectionIdxById.get(ce.targetClusterId),
        ),
        tooltipText: formatBundleTooltip(ce.pairs, ce.count),
        bundleCount: ce.count,
        bundlePairs: ce.pairs,
        role: 'meso-bundle',
        sourceClusterId: ce.sourceClusterId,
        targetClusterId: ce.targetClusterId,
        route: activeLayout.edgeRoutes.get(ce.id),
        onHoverEdge: handleHoverEdge,
        onBundlePillMouseEnter: handleEdgeTooltipEnter,
        onBundlePillMouseMove: handleEdgeTooltipMove,
        onBundlePillMouseLeave: handleEdgeTooltipLeave,
        onBundlePillClick: handleEdgeTooltipClick,
      } satisfies CausalEdgeData,
    }));

    if (activeTier === 'macro') {
      return items;
    }

    const seen = new Set<string>();
    for (const e of filteredEdges) {
      const { flowSource, flowTarget, reversed } = orientEdgeForFlow(e);
      const sc = activeLayout.nodeToCluster.get(flowSource);
      const tc = activeLayout.nodeToCluster.get(flowTarget);
      const sourceId = sc && collapsedClusters.has(sc) ? sc : flowSource;
      const targetId = tc && collapsedClusters.has(tc) ? tc : flowTarget;
      if (sourceId === targetId) continue;

      const key = `${sourceId}->${targetId}:${e.kind}`;
      if (seen.has(key)) continue;
      seen.add(key);

      const isCrossCluster =
        sc !== tc ||
        Boolean(sc && collapsedClusters.has(sc)) ||
        Boolean(tc && collapsedClusters.has(tc));
      const role: EdgeRole = isCrossCluster ? 'cross-claim' : 'intra-claim';
      const isPreviewRemove = Boolean(activeProposalPreview?.removedEdgeIds.has(e.id));

      items.push({
        id: e.id,
        source: sourceId,
        target: targetId,
        type: 'causalEdge',
        zIndex: isPreviewRemove ? 7 : isCrossCluster ? 3 : 1,
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 12,
          height: 12,
          color: isPreviewRemove ? 'var(--ep-refuted)' : activeEdgeColor(e.kind),
        },
        data: {
          rawEdgeId: e.id,
          edge: e,
          sourceTitle: nodeById.get(flowSource)?.title ?? flowSource,
          targetTitle: nodeById.get(flowTarget)?.title ?? flowTarget,
          kind: e.kind,
          labelText: formatFlowEdgeKind(e.kind, reversed),
          isPreviewRemove,
          role,
          clusterId: isCrossCluster ? null : (sc ?? null),
          sourceClusterId: sc ?? null,
          targetClusterId: tc ?? null,
          route: activeLayout.edgeRoutes.get(e.id),
          onHoverClaimEdge: handleHoverClaimEdge,
          onContextMenuEdge: handleContextMenuEdge,
        } satisfies CausalEdgeData,
      });
    }

    if (activeProposalPreview && activeProposalPreview.addedEdges.length > 0) {
      const renderedNodeIds = new Set<string>([
        ...activeLayout.claims.map((c) => c.id),
        ...activeLayout.containers.map((c) => c.id),
      ]);
      for (const ae of activeProposalPreview.addedEdges) {
        if (isSoftReferenceEdgeKind(ae.kind)) continue;
        const sc = activeLayout.nodeToCluster.get(ae.flowSource);
        const tc = activeLayout.nodeToCluster.get(ae.flowTarget);
        const sourceId = sc && collapsedClusters.has(sc) ? sc : ae.flowSource;
        const targetId = tc && collapsedClusters.has(tc) ? tc : ae.flowTarget;
        if (sourceId === targetId) continue;
        if (!renderedNodeIds.has(sourceId) || !renderedNodeIds.has(targetId)) continue;

        items.push({
          id: ae.id,
          source: sourceId,
          target: targetId,
          type: 'causalEdge',
          zIndex: 8,
          markerEnd: {
            type: MarkerType.ArrowClosed,
            width: 12,
            height: 12,
            color: 'var(--ep-verified)',
          },
          data: {
            rawEdgeId: ae.id,
            sourceTitle: nodeById.get(ae.flowSource)?.title ?? ae.flowSource,
            targetTitle: nodeById.get(ae.flowTarget)?.title ?? ae.flowTarget,
            kind: ae.kind,
            labelText: ae.labelText,
            tooltipText: ae.note || undefined,
            role: 'preview-add',
            clusterId: sc && sc === tc ? sc : null,
            sourceClusterId: sc ?? null,
            targetClusterId: tc ?? null,
          } satisfies CausalEdgeData,
        });
      }
    }

    return items;
  }, [
    activeLayout,
    activeTier,
    filteredEdges,
    collapsedClusters,
    handleHoverEdge,
    handleHoverClaimEdge,
    handleEdgeTooltipEnter,
    handleEdgeTooltipMove,
    handleEdgeTooltipLeave,
    handleEdgeTooltipClick,
    handleContextMenuEdge,
    nodeById,
    activeProposalPreview,
  ]);

  const selectedCrossTargets = useMemo(() => {
    if (!selectedNodeId || !activeLayout || activeTier === 'macro') return [];
    const ownCluster = activeLayout.nodeToCluster.get(selectedNodeId);
    if (!ownCluster) return [];
    const counts = new Map<string, number>();
    for (const e of filteredEdges) {
      if (e.source !== selectedNodeId && e.target !== selectedNodeId) continue;
      const other = e.source === selectedNodeId ? e.target : e.source;
      const otherCluster = activeLayout.nodeToCluster.get(other);
      if (!otherCluster || otherCluster === ownCluster) continue;
      counts.set(otherCluster, (counts.get(otherCluster) ?? 0) + 1);
    }
    if (counts.size === 0) return [];
    const containerById = new Map(activeLayout.containers.map((c) => [c.id, c]));
    return Array.from(counts.entries())
      .map(([clusterId, count]) => {
        const container = containerById.get(clusterId);
        return container
          ? {
              clusterId,
              sectionIndex: container.summary.sectionIndex,
              label: container.label,
              count,
            }
          : null;
      })
      .filter((x): x is NonNullable<typeof x> => x !== null)
      .sort((a, b) => a.sectionIndex - b.sectionIndex);
  }, [selectedNodeId, activeLayout, activeTier, filteredEdges]);

  const handleSelectNode = useCallback(
    (nodeId: string) => {
      cancelPendingFocus();
      closePopover();
      setEdgeTooltip(null);
      ensureNodeVisibleInFilters(nodeId);
      setSelectedNodeId(nodeId);

      const layouts = tierLayoutsRef.current;
      const targetTier: ZoomTier = activeTierRef.current === 'macro' ? 'meso' : activeTierRef.current;
      const targetLayout = layouts ? layouts[targetTier] : null;
      const targetNode = graph?.nodes.find((n) => n.id === nodeId);
      const cid =
        targetLayout?.nodeToCluster.get(nodeId) ??
        (targetNode ? clusterIdForLabel(getNodeClusterLabel(targetNode)) : null);

      if (cid && focusedClusterIdRef.current && focusedClusterIdRef.current !== cid) {
        focusedClusterIdRef.current = cid;
        setFocusedClusterId(cid);
      }

      const nextMode: DetailMode | undefined =
        activeTierRef.current === 'macro'
          ? detailModeRef.current === 'macro'
            ? 'meso'
            : 'auto'
          : undefined;

      if (cid && collapsedClusters.has(cid)) {
        pendingCenterClaimIdRef.current = nodeId;
        if (activeTierRef.current === 'macro') {
          scheduleTierTransition('meso', null, nextMode);
        }
        setCollapsedClusters((prev) => {
          const next = new Set(prev);
          next.delete(cid);
          return next;
        });
        return;
      }

      if (targetLayout && targetLayout.claims.some((c) => c.id === nodeId)) {
        const cam = computeClaimCenterCamera(targetLayout, nodeId, {
          inspectorOpen: true,
          zoomOverride:
            targetLayout.tier === 'micro'
              ? AUTO_ZOOM_THRESHOLDS.microTargetZoom
              : clamp(getZoom(), 0.72, 1.0),
        });
        if (activeTierRef.current === 'macro') {
          scheduleTierTransition('meso', cam, nextMode);
        } else if (cam) {
          commitCamera(cam, 240);
        }
      } else {
        pendingCenterClaimIdRef.current = nodeId;
        if (activeTierRef.current === 'macro') {
          scheduleTierTransition('meso', null, nextMode);
        }
      }
    },
    [
      cancelPendingFocus,
      closePopover,
      commitCamera,
      ensureNodeVisibleInFilters,
      graph,
      collapsedClusters,
      getZoom,
      computeClaimCenterCamera,
      scheduleTierTransition,
    ],
  );

  const handleToggleAutoMode = useCallback(() => {
    cancelPendingFocus();
    detailModeRef.current = 'auto';
    setDetailMode('auto');
    setAutoTier(activeTierRef.current);
  }, [cancelPendingFocus]);

  const handleSetTier = useCallback(
    (tier: ZoomTier) => {
      cancelPendingFocus();
      const layouts = tierLayoutsRef.current;
      if (!layouts) return;

      if (detailModeRef.current === tier) {
        detailModeRef.current = 'auto';
        setDetailMode('auto');
        setAutoTier(tier);
        return;
      }

      const metrics = getViewportMetrics(inspectorOpenRef.current);

      if (tier === 'macro') {
        focusedClusterIdRef.current = null;
        setFocusedClusterId(null);
        const cam = computeOverviewFitCamera(layouts.macro, metrics);
        scheduleTierTransition('macro', cam, 'macro');
        return;
      }

      if (tier === 'meso') {
        const mesoLayout = layouts.meso;
        if (focusedClusterIdRef.current) {
          const container = mesoLayout.containers.find((c) => c.id === focusedClusterIdRef.current);
          if (container) {
            const cam = computeClusterFitCamera(container, metrics);
            scheduleTierTransition('meso', cam, 'meso');
            return;
          }
        }
        const cam = computeMapFitCamera(mesoLayout, metrics, { showMinimap });
        scheduleTierTransition('meso', cam, 'meso');
        return;
      }

      const microLayout = layouts.micro;
      const selectedClusterId = selectedNodeId
        ? (microLayout.nodeToCluster.get(selectedNodeId) ?? null)
        : null;
      const targetClusterId =
        selectedClusterId ??
        focusedClusterIdRef.current ??
        viewportClusterIdRef.current ??
        microLayout.containers[0]?.id ??
        null;

      if (targetClusterId && collapsedClusters.has(targetClusterId)) {
        pendingMicroFocusClusterRef.current = targetClusterId;
        scheduleTierTransition('micro', null, 'micro');
        setCollapsedClusters((prev) => {
          const next = new Set(prev);
          next.delete(targetClusterId);
          return next;
        });
        return;
      }

      const cam = computeMicroFocusCamera(microLayout, getViewport(), metrics, {
        selectedNodeId,
        focusedClusterId: focusedClusterIdRef.current,
        targetZoom: AUTO_ZOOM_THRESHOLDS.microTargetZoom,
      });
      scheduleTierTransition('micro', cam, 'micro');
    },
    [
      cancelPendingFocus,
      collapsedClusters,
      getViewport,
      getViewportMetrics,
      scheduleTierTransition,
      selectedNodeId,
      showMinimap,
    ],
  );

  const handleFitFullGraph = useCallback(() => {
    cancelPendingFocus();
    focusedClusterIdRef.current = null;
    setFocusedClusterId(null);
    const layouts = tierLayoutsRef.current;
    if (!layouts) return;
    const cam = computeFullFitForTier(activeTierRef.current, layouts, inspectorOpenRef.current);
    if (cam) commitCamera(cam, 240, 320);
  }, [cancelPendingFocus, commitCamera, computeFullFitForTier]);

  const activeSectionContainer = useMemo(() => {
    if (!activeLayout || activeTier === 'macro' || activeLayout.containers.length === 0) {
      return null;
    }
    const activeId = focusedClusterId ?? viewportClusterId ?? activeLayout.containers[0]?.id ?? null;
    if (!activeId) return null;
    return activeLayout.containers.find((c) => c.id === activeId) ?? null;
  }, [activeLayout, activeTier, focusedClusterId, viewportClusterId]);

  const searchResults = useMemo(() => {
    if (!searchOpen) return [];
    const allNodes = graph?.nodes ?? [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) {
      return [...allNodes]
        .sort((a, b) => {
          const pa = normalizeClaimPriority(a.priority) === 'core' ? 0 : 1;
          const pb = normalizeClaimPriority(b.priority) === 'core' ? 0 : 1;
          if (pa !== pb) return pa - pb;
          return (a.spine_order ?? 9999) - (b.spine_order ?? 9999);
        })
        .slice(0, 12);
    }
    const tokens = q.split(/\s+/).filter(Boolean);
    const scored: Array<{ node: GraphNode; score: number }> = [];
    for (const n of allNodes) {
      const idLow = n.id.toLowerCase();
      const titleClean = stripLatexToAccessibleText(n.title).toLowerCase();
      const clusterLow = getNodeClusterLabel(n).toLowerCase();
      const tagsLow = (n.tags ?? []).join(' ').toLowerCase();
      const stmtLow = (n.statement ?? '').toLowerCase();
      const hay = `${idLow} ${titleClean} ${n.title.toLowerCase()} ${clusterLow} ${tagsLow} ${stmtLow}`;
      if (!tokens.every((tok) => hay.includes(tok))) continue;
      let score = 0;
      if (idLow.includes(q)) score += 60;
      if (titleClean.includes(q)) score += 40;
      if (clusterLow.includes(q)) score += 20;
      if (tagsLow.includes(q)) score += 15;
      if (normalizeClaimPriority(n.priority) === 'core') score += 5;
      scored.push({ node: n, score });
    }
    scored.sort((a, b) => b.score - a.score || a.node.id.localeCompare(b.node.id));
    return scored.slice(0, 12).map((s) => s.node);
  }, [searchOpen, graph?.nodes, searchQuery]);

  const handleJumpSearchResult = useCallback(
    (claimId: string) => {
      setSearchOpen(false);
      handleSelectNode(claimId);
    },
    [handleSelectNode],
  );

  const minimapNodeColor = useCallback(
    (n: Node) => {
      if (n.type === 'topicContainer') {
        return theme === 'light' ? 'rgba(71, 85, 105, 0.22)' : 'rgba(148, 163, 184, 0.24)';
      }
      const status = (n.data as ClaimCardData | undefined)?.claim?.status ?? 'proposed';
      if (status === 'verified') return '#3ec280';
      if (status === 'stale') return '#e3a73b';
      if (status === 'refuted') return '#de6262';
      if (status === 'superseded') return '#6c7382';
      return '#8e99ad';
    },
    [theme],
  );

  const minimapNodeStrokeColor = useCallback(
    () => (theme === 'light' ? 'rgba(15, 23, 42, 0.32)' : 'rgba(226, 232, 240, 0.28)'),
    [theme],
  );

  const minimapMaskColor =
    theme === 'light' ? 'rgba(247, 247, 245, 0.56)' : 'rgba(14, 16, 20, 0.56)';

  const footerHint =
    activeTier === 'macro'
      ? 'Hover a section or arrow to trace links · Click a section to explore · Right-click for actions'
      : 'Scroll or drag to pan · Pinch or wheel to zoom · Right-click any card, section, or arrow';

  const headerChangesButton =
    headerActionSlot && hasAnyChanges
      ? createPortal(
          <button
            ref={changesBtnRef}
            type="button"
            className={`wb-btn wb-changes-header-btn ${
              activePopover === 'changes'
                ? 'wb-btn-accent'
                : changesBadgeCount > 0
                  ? 'wb-btn-changes-unread'
                  : 'wb-btn-subtle'
            }`}
            aria-expanded={activePopover === 'changes'}
            aria-haspopup="dialog"
            data-testid="changes-menu-btn"
            onClick={toggleChangesPopover}
          >
            {changesBadgeCount > 0 && <span className="wb-unread-dot" aria-hidden="true" />}
            <span>Changes</span>
            {changesBadgeCount > 0 && (
              <span className="wb-changes-badge wb-num">{changesBadgeCount}</span>
            )}
            <svg
              width="10"
              height="10"
              viewBox="0 0 12 12"
              fill="none"
              className="wb-menu-chevron"
              aria-hidden="true"
            >
              <path
                d="M3 4.5L6 7.5L9 4.5"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>,
          headerActionSlot,
        )
      : null;

  return (
    <div className="wb-map-shell" ref={shellRef}>
      {headerChangesButton}
      <div className="wb-map-main">
        <div className="wb-subbar">
          <div className="wb-subbar-left">
            <div className="wb-scope-group" role="group" aria-label="Filter claims by narrative priority">
              {(
                [
                  ['all', 'All', priorityScopeCounts.all],
                  ['main', 'Core + Supporting', priorityScopeCounts.main],
                ] as const
              ).map(([scopeKey, label, count]) => (
                <button
                  key={scopeKey}
                  type="button"
                  className={`wb-scope-btn ${priorityScope === scopeKey ? 'is-active' : ''}`}
                  aria-pressed={priorityScope === scopeKey}
                  onMouseEnter={
                    scopeKey === 'main' ? () => setHoveredFilter('main') : undefined
                  }
                  onMouseLeave={
                    scopeKey === 'main'
                      ? () => setHoveredFilter((cur) => (cur === 'main' ? null : cur))
                      : undefined
                  }
                  onFocus={scopeKey === 'main' ? () => setHoveredFilter('main') : undefined}
                  onBlur={
                    scopeKey === 'main'
                      ? () => setHoveredFilter((cur) => (cur === 'main' ? null : cur))
                      : undefined
                  }
                  onClick={() => {
                    cancelPendingFocus();
                    setHoveredFilter(null);
                    const nextScope =
                      scopeKey === 'all' || priorityScope === scopeKey ? 'all' : scopeKey;
                    setPriorityScope(nextScope);
                    if (statusFilter !== 'all') {
                      const nextScoped =
                        nextScope === 'all'
                          ? (graph?.nodes ?? [])
                          : (graph?.nodes ?? []).filter((n) => {
                              const p = normalizeClaimPriority(n.priority);
                              return p === 'core' || p === 'supporting';
                            });
                      const hasMatch =
                        statusFilter === 'active'
                          ? nextScoped.some((n) => activeWorkByClaim.has(n.id))
                          : nextScoped.some((n) => n.status === statusFilter);
                      if (!hasMatch) {
                        setStatusFilter('all');
                      }
                    }
                  }}
                >
                  <span>{label}</span>
                  <span className="wb-pill-count wb-num">{count}</span>
                </button>
              ))}
            </div>

            <span className="wb-subbar-sep" aria-hidden="true" />

            <div className="wb-status-group" role="group" aria-label="Filter claims by status">
              {(
                [
                  ['all', 'All', statusCounts.all],
                  ['active', 'Active', statusCounts.active],
                  ['verified', 'Verified', statusCounts.verified],
                  ['stale', 'Stale', statusCounts.stale],
                  ['proposed', 'Proposed', statusCounts.proposed],
                  ['refuted', 'Refuted', statusCounts.refuted],
                  ['superseded', 'Superseded', statusCounts.superseded],
                ] as const
              )
                .filter(([key, , count]) => key === 'all' || count > 0)
                .map(([key, label, count]) => (
                  <button
                    key={key}
                    type="button"
                    className={`wb-pill ${key === 'active' ? 'wb-pill-active-work' : ''} ${
                      effectiveStatusFilter === key ? 'is-active' : ''
                    }`.trim()}
                    aria-pressed={effectiveStatusFilter === key}
                    onMouseEnter={key !== 'all' ? () => setHoveredFilter(key) : undefined}
                    onMouseLeave={
                      key !== 'all'
                        ? () => setHoveredFilter((cur) => (cur === key ? null : cur))
                        : undefined
                    }
                    onFocus={key !== 'all' ? () => setHoveredFilter(key) : undefined}
                    onBlur={
                      key !== 'all'
                        ? () => setHoveredFilter((cur) => (cur === key ? null : cur))
                        : undefined
                    }
                    onClick={() => {
                      cancelPendingFocus();
                      setHoveredFilter(null);
                      setStatusFilter(key === 'all' || effectiveStatusFilter === key ? 'all' : key);
                    }}
                  >
                    {key === 'active' ? (
                      <span
                        className={`wb-live-ring wb-live-ring-sm ${
                          activePillLiveState === 'waiting_input'
                            ? 'wb-live-ring-waiting'
                            : 'wb-live-ring-running'
                        }`}
                        aria-hidden="true"
                      />
                    ) : (
                      key !== 'all' && (
                        <span className={`wb-dot wb-dot-${key}`} aria-hidden="true" />
                      )
                    )}
                    <span>{label}</span>
                    <span className="wb-pill-count wb-num">{count}</span>
                  </button>
                ))}
            </div>
          </div>

          <div className="wb-subbar-right">
            <span className="wb-subbar-summary wb-muted wb-num">
              {formatClaimCount(filteredNodes.length)} · {formatLinkCount(filteredEdges.length)}
            </span>
            <button
              type="button"
              className={`wb-btn wb-btn-compact ${searchOpen ? 'wb-btn-accent' : 'wb-btn-subtle'}`}
              aria-label="Search claims"
              aria-expanded={searchOpen}
              onClick={() => {
                closePopover();
                setContextMenu(null);
                setSearchOpen((v) => !v);
              }}
            >
              <span>Search</span>
              <kbd className="wb-kbd">{isMac ? '⌘K' : 'Ctrl+K'}</kbd>
            </button>
          </div>
        </div>

        <div
          ref={canvasRef}
          className="wb-map-canvas"
          data-zoom-tier={activeTier}
          data-detail-mode={detailMode}
          data-inspector-open={selectedNode ? 'true' : undefined}
          data-minimap-open={showMinimap && activeTier !== 'macro' ? 'true' : undefined}
          data-legend-open={legendPhase !== 'hidden' ? 'true' : undefined}
          data-popover-open={activePopover !== 'none' ? activePopover : undefined}
          data-testid="knowledge-map-canvas"
          onPointerMove={(e) => {
            lastPointerClientRef.current = { clientX: e.clientX, clientY: e.clientY };
          }}
        >
          {loading && graph === null ? (
            <div
              className="wb-loading-state"
              role="status"
              aria-live="polite"
              data-testid="map-loading-state"
            >
              <span className="wb-loading-spinner" aria-hidden="true" />
              <p className="wb-empty-title">Loading Knowledge Map…</p>
              <p className="wb-empty-sub">
                Reading claims, causal links, and live activity from the workspace.
              </p>
            </div>
          ) : graph === null ? (
            <div className="wb-empty" role="alert" data-testid="map-load-error-state">
              <p className="wb-empty-title">Unable to load Knowledge Map</p>
              <p className="wb-empty-sub">
                {loadError || 'Unable to read workspace claims from the backend.'}
              </p>
              <button
                type="button"
                className="wb-btn wb-btn-subtle"
                onClick={() => void (onRetry ?? onRefreshGraph)()}
              >
                Retry
              </button>
            </div>
          ) : graph.nodes.length === 0 ? (
            <div className="wb-empty">
              <p className="wb-empty-title">Knowledge Map is empty</p>
              <p className="wb-empty-sub">
                Claims, derivations, and causal links populate automatically as studies and verifications run.
              </p>
            </div>
          ) : filteredNodes.length === 0 ? (
            <div className="wb-empty">
              <p className="wb-empty-title">No claims match the active scope</p>
              <p className="wb-empty-sub">
                Switch back to All claims or clear the status filter to see the full knowledge map.
              </p>
              <button
                type="button"
                className="wb-btn wb-btn-subtle"
                onClick={() => {
                  cancelPendingFocus();
                  setPriorityScope('all');
                  setStatusFilter('all');
                }}
              >
                Show all claims
              </button>
            </div>
          ) : layoutError ? (
            <div className="wb-empty" role="alert" data-testid="map-layout-error-state">
              <p className="wb-empty-title">Unable to arrange Knowledge Map</p>
              <p className="wb-empty-sub">{layoutError}</p>
              <button
                type="button"
                className="wb-btn wb-btn-subtle"
                onClick={() => setLayoutAttempt((n) => n + 1)}
              >
                Retry
              </button>
            </div>
          ) : !activeLayout ? (
            <div
              className="wb-loading-state"
              role="status"
              aria-live="polite"
              data-testid="map-arranging-state"
            >
              <span className="wb-loading-spinner" aria-hidden="true" />
              <p className="wb-empty-title">Arranging Knowledge Map…</p>
            </div>
          ) : (
            <>
              {activeSectionContainer && (
                <nav
                  className="wb-section-context"
                  aria-label="Active map section"
                  data-testid="section-context-bar"
                >
                  <button type="button" className="wb-ctx-btn" onClick={handleGoOverview}>
                    Macro
                  </button>
                  <span className="wb-ctx-sep" aria-hidden="true">
                    /
                  </span>
                  <span className="wb-ctx-section">
                    <span className="wb-ctx-badge wb-num">
                      §{activeSectionContainer.summary.sectionIndex}
                    </span>
                    <span className="wb-ctx-title">
                      <MathText text={activeSectionContainer.label} inlineOnly htmlOnly />
                    </span>
                    <span className="wb-ctx-count wb-num">
                      {formatClaimCount(activeSectionContainer.summary.total)}
                    </span>
                  </span>
                  <span className="wb-ctx-divider" aria-hidden="true" />
                  <button
                    type="button"
                    className="wb-ctx-btn"
                    onClick={() => handleFocusContainer(activeSectionContainer.id)}
                  >
                    Fit section
                  </button>
                  {selectedCrossTargets.length > 0 && (
                    <>
                      <span className="wb-ctx-divider" aria-hidden="true" />
                      <span className="wb-ctx-links" role="group" aria-label="Linked sections">
                        <span className="wb-ctx-links-label">Links</span>
                        {selectedCrossTargets.map((tgt) => (
                          <button
                            key={tgt.clusterId}
                            type="button"
                            className="wb-ctx-link-chip wb-num"
                            title={`Jump to §${tgt.sectionIndex} ${stripLatexToAccessibleText(tgt.label)}`}
                            onClick={() => handleFocusContainer(tgt.clusterId)}
                          >
                            §{tgt.sectionIndex} ({tgt.count})
                          </button>
                        ))}
                      </span>
                    </>
                  )}
                </nav>
              )}

              <div ref={flowStageRef} className="wb-tier-stage">
                <FocusConeContext.Provider value={focusContextValue}>
                  <ReactFlow
                    nodes={rfNodes}
                    edges={rfEdges}
                    nodeTypes={NODE_TYPES}
                    edgeTypes={EDGE_TYPES}
                    minZoom={zoomLimits.minZoom}
                    maxZoom={zoomLimits.maxZoom}
                    panOnScroll={false}
                    zoomOnScroll={false}
                    zoomOnPinch={false}
                    panOnDrag
                    paneClickDistance={6}
                    zoomOnDoubleClick={false}
                    nodesDraggable={false}
                    nodesConnectable={false}
                    elementsSelectable
                    proOptions={{ hideAttribution: true }}
                    onViewportChange={handleViewportChange}
                    onMoveStart={() => {
                      setEdgeTooltip(null);
                    }}
                    onPaneClick={() => {
                      cancelPendingFocus();
                      closePopover();
                      setContextMenu(null);
                      setEdgeTooltip(null);
                      setSelectedNodeId(null);
                      setHoveredClusterId(null);
                      setHoveredEdgeState(null);
                      focusedClusterIdRef.current = null;
                      setFocusedClusterId(null);
                    }}
                    onPaneContextMenu={(e) => {
                      e.preventDefault();
                      setContextMenu(null);
                      setEdgeTooltip(null);
                    }}
                    onEdgeClick={(e, edge) => {
                      const edgeData = edge.data as CausalEdgeData | undefined;
                      if (!edgeData) return;
                      e.stopPropagation();
                      handleEdgeTooltipClick(e, edgeData);
                    }}
                    onEdgeContextMenu={(e, edge) => {
                      const edgeData = edge.data as CausalEdgeData | undefined;
                      if (
                        edgeData &&
                        (edgeData.role === 'intra-claim' || edgeData.role === 'cross-claim') &&
                        edgeData.edge
                      ) {
                        e.preventDefault();
                        e.stopPropagation();
                        handleContextMenuEdge(
                          e,
                          edgeData.edge,
                          edgeData.sourceTitle ?? '',
                          edgeData.targetTitle ?? '',
                          edgeData.labelText ?? '',
                        );
                        return;
                      }
                      if (edgeData?.role === 'meso-bundle') {
                        e.preventDefault();
                        e.stopPropagation();
                        setContextMenu(null);
                        setEdgeTooltip(null);
                      }
                    }}
                    onEdgeMouseEnter={(e, edge) => {
                      const edgeData = edge.data as CausalEdgeData | undefined;
                      if (!edgeData) return;
                      if (edgeData.role === 'intra-claim' || edgeData.role === 'cross-claim') {
                        handleHoverClaimEdge(true);
                      } else if (
                        edgeData.role === 'meso-bundle' &&
                        edgeData.sourceClusterId &&
                        edgeData.targetClusterId
                      ) {
                        handleHoverEdge(edgeData.rawEdgeId, [
                          edgeData.sourceClusterId,
                          edgeData.targetClusterId,
                        ]);
                      }
                      handleEdgeTooltipEnter(e, edgeData);
                    }}
                    onEdgeMouseMove={(e, edge) => {
                      const edgeData = edge.data as CausalEdgeData | undefined;
                      if (!edgeData) return;
                      handleEdgeTooltipMove(e, edgeData);
                    }}
                    onEdgeMouseLeave={(_e, edge) => {
                      const edgeData = edge.data as CausalEdgeData | undefined;
                      if (!edgeData) return;
                      if (edgeData.role === 'intra-claim' || edgeData.role === 'cross-claim') {
                        handleHoverClaimEdge(false);
                      } else if (edgeData.role === 'meso-bundle') {
                        handleHoverEdge(null, null);
                      }
                      handleEdgeTooltipLeave(edgeData);
                    }}
                  >
                    <svg className="wb-arrow-defs" aria-hidden="true">
                      <defs>
                        {(
                          [
                            ['wb-arrow-macro', 'var(--edge-macro)'],
                            ['wb-arrow-brand', 'var(--brand)'],
                            ['wb-arrow-incoming', 'var(--edge-incoming)'],
                            ['wb-arrow-active', 'var(--edge-active)'],
                            ['wb-arrow-supports', 'var(--edge-supports)'],
                            ['wb-arrow-verified', 'var(--ep-verified)'],
                            ['wb-arrow-refuted', 'var(--ep-refuted)'],
                            ['wb-arrow-supersedes', 'var(--edge-supersedes)'],
                          ] as const
                        ).map(([mid, fill]) => (
                          <marker
                            key={mid}
                            id={mid}
                            viewBox="-10 -10 20 20"
                            markerWidth={12}
                            markerHeight={12}
                            refX={0}
                            refY={0}
                            orient="auto-start-reverse"
                          >
                            <polyline
                              points="-5,-4 0,0 -5,4 -5,-4"
                              fill={fill}
                              stroke={fill}
                              strokeWidth={1}
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                          </marker>
                        ))}
                      </defs>
                    </svg>
                    <Background
                      variant={BackgroundVariant.Dots}
                      gap={24}
                      size={1.1}
                      color={theme === 'light' ? 'rgba(20, 24, 34, 0.14)' : 'rgba(255, 255, 255, 0.10)'}
                    />

                    {showMinimap && activeTier !== 'macro' && (
                      <MiniMap
                        position="bottom-right"
                        pannable
                        zoomable
                        className="wb-minimap"
                        style={MINIMAP_STYLE}
                        nodeColor={minimapNodeColor}
                        nodeStrokeColor={minimapNodeStrokeColor}
                        nodeStrokeWidth={2}
                        maskColor={minimapMaskColor}
                      />
                    )}
                  </ReactFlow>
                </FocusConeContext.Provider>
              </div>
            </>
          )}

          {activePopover === 'changes' && hasAnyChanges && (
            <div
              ref={popoverRef}
              className="wb-popover wb-popover-changes"
              role="dialog"
              aria-label="Map changes and review queue"
              data-testid="changes-dropdown"
            >
              <div className="wb-popover-head">
                <div className="wb-popover-head-title">
                  <strong className="wb-popover-heading">Changes</strong>
                  {changesBadgeCount > 0 && (
                    <span className="wb-changes-badge wb-num">{changesBadgeCount}</span>
                  )}
                </div>
                <button
                  type="button"
                  className="wb-icon-btn"
                  aria-label="Close changes menu"
                  onClick={closePopover}
                >
                  ✕
                </button>
              </div>
              {prError && <div className="wb-inline-error wb-popover-error">{prError}</div>}
              <div className="wb-popover-body">
                {proposals.length > 0 && (
                  <section className="wb-popover-section" aria-label="Changes needing review">
                    <div className="wb-popover-section-bar">
                      <span className="wb-popover-section-head">
                        Needs review ({proposals.length})
                      </span>
                    </div>
                    <div className="wb-change-list">
                      {proposals.map((pr) => {
                        const overlay =
                          proposalOverlaysById.get(pr.proposal_id) ??
                          buildProposalPreviewOverlay(pr, graph?.nodes ?? [], graph?.edges ?? []);
                        const isPreviewing =
                          changesPreview?.kind === 'proposal' &&
                          changesPreview.proposalId === pr.proposal_id;
                        const showRaw = expandedRawDiffs.has(pr.proposal_id);
                        const affectedCount =
                          typeof pr.affected_count === 'number'
                            ? pr.affected_count
                            : overlay.affectedNodeIds.size;
                        const busy =
                          applyingPrId !== null ||
                          dismissingPrId !== null ||
                          refreshingPrId !== null;
                        const refreshNotice = prRefreshNotices[pr.proposal_id];
                        const isStaleDraft = Boolean(pr.concurrency_conflict);
                        return (
                          <article
                            key={pr.proposal_id}
                            className={`wb-change-card ${isPreviewing ? 'is-previewing' : ''}`}
                            onMouseEnter={() =>
                              setChangesPreview({ kind: 'proposal', proposalId: pr.proposal_id })
                            }
                            onClick={() =>
                              setChangesPreview({ kind: 'proposal', proposalId: pr.proposal_id })
                            }
                          >
                            <div className="wb-change-card-top">
                              <div className="wb-change-card-title">
                                <MathText text={pr.title} inlineOnly />
                              </div>
                              <div className="wb-change-card-pills">
                                {isPreviewing && (
                                  <span className="wb-preview-pill">Previewing</span>
                                )}
                                {refreshNotice ? (
                                  <span className="wb-conflict-pill">
                                    {refreshNotice.status === 'already_applied'
                                      ? 'Already applied'
                                      : 'Cannot apply'}
                                  </span>
                                ) : (
                                  isStaleDraft && (
                                    <span className="wb-conflict-pill">Modified since draft</span>
                                  )
                                )}
                                {affectedCount > 0 && (
                                  <span className="wb-meta-tag wb-num">
                                    {formatClaimCount(affectedCount)}
                                  </span>
                                )}
                              </div>
                            </div>

                            {refreshNotice ? (
                              <div
                                role="status"
                                style={{
                                  padding: '6px 9px',
                                  borderRadius: 6,
                                  background: 'var(--ep-stale-bg)',
                                  color: 'var(--ep-stale-fg)',
                                  fontSize: 11.5,
                                  lineHeight: 1.4,
                                }}
                              >
                                {refreshNotice.reason}
                              </div>
                            ) : (
                              isStaleDraft && (
                                <div
                                  role="status"
                                  style={{
                                    padding: '6px 9px',
                                    borderRadius: 6,
                                    background: 'var(--ep-stale-bg)',
                                    color: 'var(--ep-stale-fg)',
                                    fontSize: 11.5,
                                    lineHeight: 1.4,
                                  }}
                                >
                                  {pr.stale_reason ||
                                    'Modified since draft. Refresh preview before approving.'}
                                </div>
                              )
                            )}

                            {(pr.clean_rationale || pr.rationale) && (
                              <p className="wb-change-rationale">
                                <MathText text={pr.clean_rationale || pr.rationale} inlineOnly />
                              </p>
                            )}

                            {overlay.humanOperations.length > 0 && (
                              <ul className="wb-change-ops" aria-label="Operations in this change">
                                {overlay.humanOperations.map((op, idx) => (
                                  <li key={`${pr.proposal_id}-op-${idx}`} className="wb-change-op">
                                    <span className={`wb-change-op-badge is-${op.verb}`}>
                                      {op.badge}
                                    </span>
                                    <span className="wb-change-op-text">
                                      <span className="wb-change-op-headline">
                                        <MathText text={op.headline} inlineOnly htmlOnly />
                                      </span>
                                      {op.detail && (
                                        <span className="wb-change-op-detail">
                                          <MathText text={op.detail} inlineOnly htmlOnly />
                                        </span>
                                      )}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            )}

                            <div className="wb-change-actions">
                              <button
                                type="button"
                                className="wb-btn wb-btn-subtle wb-btn-compact"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setChangesPreview({ kind: 'proposal', proposalId: pr.proposal_id });
                                  lastFramedProposalIdRef.current = pr.proposal_id;
                                  frameProposalOnMap(overlay, { switchToMesoIfMacro: true });
                                }}
                              >
                                Focus on map
                              </button>
                              {pr.unified_diff && (
                                <button
                                  type="button"
                                  className="wb-btn wb-btn-subtle wb-btn-compact"
                                  aria-expanded={showRaw}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setExpandedRawDiffs((prev) => {
                                      const next = new Set(prev);
                                      if (next.has(pr.proposal_id)) next.delete(pr.proposal_id);
                                      else next.add(pr.proposal_id);
                                      return next;
                                    });
                                  }}
                                >
                                  {showRaw ? 'Hide diff' : 'Raw diff'}
                                </button>
                              )}
                              <span className="wb-change-actions-spacer" />
                              <button
                                type="button"
                                className={`wb-btn ${refreshNotice ? 'wb-btn-accent' : 'wb-btn-subtle'} wb-btn-compact`}
                                disabled={busy}
                                onClick={async (e) => {
                                  e.stopPropagation();
                                  setDismissingPrId(pr.proposal_id);
                                  setPrError(null);
                                  try {
                                    const res = await transport.call<{
                                      dismissed?: boolean;
                                      proposal_id?: string;
                                      change_id?: string | null;
                                    }>('kg.dismiss_proposal', {
                                      proposal_id: pr.proposal_id,
                                    });
                                    setPrRefreshNotices((prev) => {
                                      if (!(pr.proposal_id in prev)) return prev;
                                      const next = { ...prev };
                                      delete next[pr.proposal_id];
                                      return next;
                                    });
                                    await onRefreshGraph();
                                    const changeId = res?.change_id;
                                    showToast(
                                      `Dismissed "${pr.title}"`,
                                      'neutral',
                                      changeId
                                        ? {
                                            label: 'Undo',
                                            onClick: () =>
                                              void handleRevertChangeById(
                                                changeId,
                                                `Restored "${pr.title}"`,
                                              ),
                                          }
                                        : undefined,
                                    );
                                  } catch (err) {
                                    setPrError(
                                      err instanceof Error
                                        ? err.message
                                        : 'Unable to dismiss proposal',
                                    );
                                  } finally {
                                    setDismissingPrId(null);
                                  }
                                }}
                              >
                                {dismissingPrId === pr.proposal_id ? 'Dismissing…' : 'Dismiss'}
                              </button>
                              {!refreshNotice &&
                                (isStaleDraft ? (
                                  <button
                                    type="button"
                                    className="wb-btn wb-btn-accent wb-btn-compact"
                                    disabled={busy}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      void handleRefreshProposal(pr);
                                    }}
                                  >
                                    {refreshingPrId === pr.proposal_id
                                      ? 'Refreshing…'
                                      : 'Refresh preview'}
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    className="wb-btn wb-btn-accent wb-btn-compact"
                                    disabled={busy}
                                    onClick={async (e) => {
                                      e.stopPropagation();
                                      setApplyingPrId(pr.proposal_id);
                                      setPrError(null);
                                      try {
                                        const res = await transport.call<{
                                          applied_ids?: string[];
                                          proposal_id?: string;
                                          change_id?: string | null;
                                        }>('kg.apply_proposal', {
                                          proposal_id: pr.proposal_id,
                                        });
                                        setPrRefreshNotices((prev) => {
                                          if (!(pr.proposal_id in prev)) return prev;
                                          const next = { ...prev };
                                          delete next[pr.proposal_id];
                                          return next;
                                        });
                                        await onRefreshGraph();
                                        const changeId = res?.change_id;
                                        showToast(
                                          `Approved "${pr.title}"`,
                                          'ok',
                                          changeId
                                            ? {
                                                label: 'Undo',
                                                onClick: () =>
                                                  void handleRevertChangeById(
                                                    changeId,
                                                    `Reverted "${pr.title}"`,
                                                  ),
                                              }
                                            : undefined,
                                        );
                                      } catch (err) {
                                        setPrError(
                                          err instanceof Error
                                            ? err.message
                                            : 'Unable to approve proposal',
                                        );
                                      } finally {
                                        setApplyingPrId(null);
                                      }
                                    }}
                                  >
                                    {applyingPrId === pr.proposal_id ? 'Approving…' : 'Approve'}
                                  </button>
                                ))}
                            </div>

                            {showRaw && pr.unified_diff && (
                              <pre
                                className="wb-diff-pre"
                                tabIndex={0}
                                role="region"
                                aria-label="Unified change preview"
                                onClick={(e) => e.stopPropagation()}
                              >
                                {pr.unified_diff}
                              </pre>
                            )}
                          </article>
                        );
                      })}
                    </div>
                  </section>
                )}

                {changeHistory.length > 0 && (
                  <section className="wb-popover-section" aria-label="Recent changes timeline">
                    <div className="wb-popover-section-bar">
                      <span className="wb-popover-section-head">Recent changes</span>
                      <div className="wb-popover-section-tools">
                        {hiddenResearcherChangeCount > 0 && agentChangeCount > 0 && (
                          <button
                            type="button"
                            className={`wb-history-toggle ${showResearcherEdits ? 'is-active' : ''}`}
                            aria-pressed={showResearcherEdits}
                            onClick={() => setShowResearcherEdits((v) => !v)}
                          >
                            My edits
                          </button>
                        )}
                        {unseenAgentChanges > 0 && (
                          <button
                            type="button"
                            className="wb-link-btn wb-history-seen-btn"
                            disabled={markingSeen}
                            onClick={() => void handleMarkAllChangesSeen()}
                          >
                            {markingSeen ? 'Marking…' : 'Mark all seen'}
                          </button>
                        )}
                      </div>
                    </div>

                    {visibleChangeHistory.length === 0 ? (
                      <div className="wb-history-empty">
                        <span>No recent agent changes.</span>
                        {hiddenResearcherChangeCount > 0 && (
                          <button
                            type="button"
                            className="wb-link-btn"
                            onClick={() => setShowResearcherEdits(true)}
                          >
                            Show my edits ({hiddenResearcherChangeCount})
                          </button>
                        )}
                      </div>
                    ) : (
                      <div className="wb-history-list">
                        {visibleChangeHistory.map((entry) => {
                          const overlay =
                            historyOverlaysById.get(entry.change_id) ??
                            buildHistoryPreviewOverlay(entry);
                          const isPreviewing =
                            changesPreview?.kind === 'history' &&
                            changesPreview.changeId === entry.change_id;
                          const isUnread = entry.actor_kind === 'agent' && !entry.seen;
                          const relTime = formatRelativeTimestamp(entry.timestamp);
                          const actorLabel =
                            entry.actor_kind === 'researcher'
                              ? 'You'
                              : entry.actor?.trim() || 'Agent';
                          const titleChips =
                            entry.affected_titles && entry.affected_titles.length > 0
                              ? entry.affected_titles
                              : entry.affected_nodes;
                          const hasLiveNodes = (entry.affected_nodes ?? []).some((nid) =>
                            allNodeIdSet.has(nid),
                          );

                          return (
                            <article
                              key={entry.change_id}
                              className={`wb-history-card ${isPreviewing ? 'is-previewing' : ''} ${
                                isUnread ? 'is-unread' : ''
                              } ${entry.reverted ? 'is-reverted' : ''}`}
                              onMouseEnter={() => {
                                if (hasLiveNodes) {
                                  setChangesPreview({ kind: 'history', changeId: entry.change_id });
                                } else {
                                  setChangesPreview(null);
                                }
                              }}
                              onClick={() => {
                                if (hasLiveNodes) {
                                  setChangesPreview({ kind: 'history', changeId: entry.change_id });
                                  lastFramedProposalIdRef.current = overlay.proposalId;
                                  frameProposalOnMap(overlay, { switchToMesoIfMacro: true });
                                }
                              }}
                            >
                              <div className="wb-history-meta">
                                <span
                                  className={`wb-history-actor ${
                                    entry.actor_kind === 'researcher' ? 'is-researcher' : 'is-agent'
                                  }`}
                                >
                                  {isUnread && <span className="wb-unread-dot" aria-hidden="true" />}
                                  {actorLabel}
                                </span>
                                <span className="wb-history-action">
                                  {formatHistoryActionLabel(entry.action)}
                                </span>
                                {entry.reverted && (
                                  <span className="wb-history-reverted-pill">Reverted</span>
                                )}
                                {relTime && (
                                  <span className="wb-history-time wb-num">{relTime}</span>
                                )}
                              </div>

                              <div className="wb-history-summary">
                                <MathText text={entry.summary} inlineOnly htmlOnly />
                              </div>

                              {titleChips.length > 0 && (
                                <div className="wb-history-nodes">
                                  {titleChips.slice(0, 3).map((labelText, idx) => (
                                    <span key={`${entry.change_id}-n-${idx}`} className="wb-history-node-chip">
                                      <MathText text={labelText} inlineOnly htmlOnly />
                                    </span>
                                  ))}
                                  {titleChips.length > 3 && (
                                    <span className="wb-history-node-more wb-num">
                                      +{titleChips.length - 3}
                                    </span>
                                  )}
                                </div>
                              )}

                              {(hasLiveNodes || (entry.reversible && !entry.reverted)) && (
                                <div className="wb-history-actions">
                                  {hasLiveNodes && (
                                    <button
                                      type="button"
                                      className="wb-btn wb-btn-subtle wb-btn-compact"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        setChangesPreview({
                                          kind: 'history',
                                          changeId: entry.change_id,
                                        });
                                        lastFramedProposalIdRef.current = overlay.proposalId;
                                        frameProposalOnMap(overlay, { switchToMesoIfMacro: true });
                                      }}
                                    >
                                      Focus on map
                                    </button>
                                  )}
                                  <span className="wb-change-actions-spacer" />
                                  {entry.reversible && !entry.reverted && (
                                    <button
                                      type="button"
                                      className="wb-btn wb-btn-subtle wb-btn-compact"
                                      disabled={revertingChangeId !== null}
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        void handleRevertChange(entry);
                                      }}
                                    >
                                      {revertingChangeId === entry.change_id
                                        ? entry.action === 'dismiss_proposal'
                                          ? 'Restoring…'
                                          : 'Reverting…'
                                        : entry.action === 'dismiss_proposal'
                                          ? 'Restore'
                                          : 'Revert'}
                                    </button>
                                  )}
                                </div>
                              )}
                            </article>
                          );
                        })}
                      </div>
                    )}
                  </section>
                )}
              </div>
            </div>
          )}

          {legendPhase !== 'hidden' && (
            <aside
              className="wb-map-legend"
              data-state={legendPhase}
              aria-hidden={legendPhase === 'closing' ? true : undefined}
              aria-label="Knowledge map legend"
              data-testid="map-legend"
            >
              <div className="wb-map-legend-groups">
                <span className="wb-map-legend-group">
                  <span className="wb-map-legend-item">
                    <span className="wb-map-legend-swatch wb-map-legend-swatch-core" aria-hidden="true" />
                    Core
                  </span>
                  <span className="wb-map-legend-item">
                    <span className="wb-map-legend-swatch wb-map-legend-swatch-supporting" aria-hidden="true" />
                    Supporting
                  </span>
                  <span className="wb-map-legend-item">
                    <span className="wb-map-legend-swatch wb-map-legend-swatch-exploratory" aria-hidden="true" />
                    Side Branch
                  </span>
                  <span className="wb-map-legend-item">
                    <span className="wb-map-legend-swatch wb-map-legend-swatch-archived" aria-hidden="true" />
                    Archived
                  </span>
                </span>
                <span className="wb-map-legend-sep" aria-hidden="true" />
                <span className="wb-map-legend-group">
                  {activeTier === 'macro' ? (
                    <>
                      <span className="wb-map-legend-item">
                        <svg width="18" height="8" viewBox="0 0 18 8" aria-hidden="true">
                          <line x1="0" y1="4" x2="13" y2="4" stroke="var(--brand)" strokeWidth="1.8" />
                          <polygon points="12,1.5 18,4 12,6.5" fill="var(--brand)" />
                        </svg>
                        Outgoing
                      </span>
                      <span className="wb-map-legend-item">
                        <svg width="18" height="8" viewBox="0 0 18 8" aria-hidden="true">
                          <line x1="0" y1="4" x2="13" y2="4" stroke="var(--edge-incoming)" strokeWidth="1.8" />
                          <polygon points="12,1.5 18,4 12,6.5" fill="var(--edge-incoming)" />
                        </svg>
                        Incoming
                      </span>
                    </>
                  ) : (
                    <>
                      <span className="wb-map-legend-item">
                        <svg width="18" height="8" viewBox="0 0 18 8" aria-hidden="true">
                          <line x1="0" y1="4" x2="13" y2="4" stroke="var(--edge-active)" strokeWidth="1.8" />
                          <polygon points="12,1.5 18,4 12,6.5" fill="var(--edge-active)" />
                        </svg>
                        Dependency
                      </span>
                      <span className="wb-map-legend-item">
                        <svg width="18" height="8" viewBox="0 0 18 8" aria-hidden="true">
                          <line
                            x1="0"
                            y1="4"
                            x2="13"
                            y2="4"
                            stroke="var(--edge-supports)"
                            strokeWidth="1.5"
                            strokeDasharray="2 2.5"
                            strokeLinecap="round"
                          />
                          <polygon points="12,1.5 18,4 12,6.5" fill="var(--edge-supports)" />
                        </svg>
                        Supports
                      </span>
                      <span className="wb-map-legend-item">
                        <svg width="18" height="8" viewBox="0 0 18 8" aria-hidden="true">
                          <line x1="0" y1="4" x2="13" y2="4" stroke="var(--ep-refuted)" strokeWidth="1.8" strokeDasharray="3.5 2.5" />
                          <polygon points="12,1.5 18,4 12,6.5" fill="var(--ep-refuted)" />
                        </svg>
                        Refutes
                      </span>
                      <span className="wb-map-legend-item">
                        <svg width="18" height="8" viewBox="0 0 18 8" aria-hidden="true">
                          <line x1="0" y1="4" x2="13" y2="4" stroke="var(--edge-supersedes)" strokeWidth="1.8" strokeDasharray="3.5 2.5" />
                          <polygon points="12,1.5 18,4 12,6.5" fill="var(--edge-supersedes)" />
                        </svg>
                        Supersedes
                      </span>
                    </>
                  )}
                </span>
              </div>
              <button
                type="button"
                className="wb-map-legend-close"
                aria-label="Hide legend"
                title="Hide legend"
                onClick={handleToggleLegend}
              >
                ✕
              </button>
            </aside>
          )}

          {presentedNode && inspectorPhase !== 'hidden' && (
            <ClaimInspector
              node={presentedNode}
              state={inspectorPhase}
              allNodes={graph?.nodes ?? []}
              edges={graph?.edges ?? []}
              proposals={proposals}
              activeWork={activeWorkByClaim.get(presentedNode.id) ?? []}
              transport={transport}
              onSelectNode={handleSelectNode}
              onClose={() => {
                cancelPendingFocus();
                setSelectedNodeId(null);
              }}
              onOpenProposals={(proposalId) => openChangesPopover(proposalId)}
              onQuoteClaim={handleQuoteClaim}
              onVerifyClaim={(claim) => void handleVerifyClaim(claim)}
              onFocusAcpiraSession={(sessionId) => void handleFocusAcpiraSession(sessionId)}
              onOpenComputeView={handleOpenComputeJob}
              onUnlinkActivity={(activityId, claimId) =>
                void handleUnlinkActivity(activityId, claimId)
              }
              onZoomFigure={(fig) => setLightboxFigure(fig)}
            />
          )}

          {edgeTooltip && !contextMenu && (
            <EdgeTooltip
              tooltip={edgeTooltip}
              bounds={canvasSize}
              onClose={() => setEdgeTooltip(null)}
            />
          )}

          {contextMenu && (
            <ContextMenu
              menu={contextMenu}
              bounds={canvasSize}
              sections={allSections}
              actions={contextMenuActions}
              onClose={() => setContextMenu(null)}
            />
          )}

          {confirmDelete && (
            <div
              className="wb-modal-backdrop"
              onClick={() => {
                if (!confirmDeleteBusy) setConfirmDelete(null);
              }}
            >
              <div
                className="wb-modal wb-modal-dialog"
                role="dialog"
                aria-modal="true"
                aria-label={confirmDelete.kind === 'claim' ? 'Delete claim' : 'Remove link'}
                data-testid="confirm-delete-modal"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="wb-modal-head">
                  <strong className="wb-modal-title">
                    {confirmDelete.kind === 'claim' ? 'Delete claim' : 'Remove link'}
                  </strong>
                  <button
                    type="button"
                    className="wb-icon-btn"
                    aria-label="Close dialog"
                    disabled={confirmDeleteBusy}
                    onClick={() => setConfirmDelete(null)}
                  >
                    ✕
                  </button>
                </div>
                <p className="wb-modal-sub">
                  {confirmDelete.kind === 'claim' ? (
                    confirmDelete.connectedEdgeCount > 0 ? (
                      <>
                        Delete claim <span className="wb-num">{confirmDelete.claim.id}</span> and
                        remove{' '}
                        <span className="wb-num">
                          {formatLinkCount(confirmDelete.connectedEdgeCount)}
                        </span>
                        ? You can undo this later in Changes.
                      </>
                    ) : (
                      <>
                        Delete claim <span className="wb-num">{confirmDelete.claim.id}</span>? You
                        can undo this later in Changes.
                      </>
                    )
                  ) : (
                    <>
                      Remove <strong>{confirmDelete.relationLabel}</strong> link between{' '}
                      <strong>
                        {stripLatexToAccessibleText(
                          confirmDelete.sourceTitle || confirmDelete.edge.source,
                        )}
                      </strong>{' '}
                      and{' '}
                      <strong>
                        {stripLatexToAccessibleText(
                          confirmDelete.targetTitle || confirmDelete.edge.target,
                        )}
                      </strong>
                      ? You can undo this later in Changes.
                    </>
                  )}
                </p>
                {confirmDeleteError && (
                  <div className="wb-inline-error">{confirmDeleteError}</div>
                )}
                <div className="wb-modal-actions">
                  <button
                    type="button"
                    className="wb-btn wb-btn-subtle wb-btn-compact"
                    disabled={confirmDeleteBusy}
                    onClick={() => setConfirmDelete(null)}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="wb-btn wb-btn-danger wb-btn-compact"
                    disabled={confirmDeleteBusy}
                    onClick={() => void handleSubmitConfirmDelete()}
                  >
                    {confirmDeleteBusy
                      ? confirmDelete.kind === 'claim'
                        ? 'Deleting…'
                        : 'Removing…'
                      : confirmDelete.kind === 'claim'
                        ? 'Delete'
                        : 'Remove'}
                  </button>
                </div>
              </div>
            </div>
          )}

          {sectionDialog && (
            <div
              className="wb-modal-backdrop"
              onClick={() => {
                if (!sectionDialogBusy) setSectionDialog(null);
              }}
            >
              <form
                className="wb-modal-dialog"
                role="dialog"
                aria-modal="true"
                aria-label={
                  sectionDialog.kind === 'new-section' ? 'Move claim to new section' : 'Rename section'
                }
                data-testid="section-modal-dialog"
                onClick={(e) => e.stopPropagation()}
                onSubmit={(e) => {
                  e.preventDefault();
                  void handleSubmitSectionDialog();
                }}
              >
                <div className="wb-modal-head">
                  <strong className="wb-modal-title">
                    {sectionDialog.kind === 'new-section' ? 'Move to new section' : 'Rename section'}
                  </strong>
                  <button
                    type="button"
                    className="wb-icon-btn"
                    aria-label="Close dialog"
                    disabled={sectionDialogBusy}
                    onClick={() => setSectionDialog(null)}
                  >
                    ✕
                  </button>
                </div>
                <p className="wb-modal-sub">
                  {sectionDialog.kind === 'new-section' ? (
                    <>
                      Assign <span className="wb-num">{sectionDialog.claim.id}</span> to a new map
                      section.
                    </>
                  ) : (
                    <>
                      Rename section <span className="wb-num">§{sectionDialog.sectionIndex}</span>{' '}
                      across all claims currently in &ldquo;{sectionDialog.oldCluster}&rdquo;.
                    </>
                  )}
                </p>
                <input
                  ref={sectionDialogInputRef}
                  type="text"
                  className="wb-modal-input"
                  aria-label="Section name"
                  placeholder="Section name…"
                  value={sectionDialogInput}
                  disabled={sectionDialogBusy}
                  onChange={(e) => {
                    setSectionDialogInput(e.target.value);
                    setSectionDialogError(null);
                  }}
                />
                {sectionDialogError && <div className="wb-inline-error">{sectionDialogError}</div>}
                <div className="wb-modal-actions">
                  <button
                    type="button"
                    className="wb-btn wb-btn-subtle wb-btn-compact"
                    disabled={sectionDialogBusy}
                    onClick={() => setSectionDialog(null)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="wb-btn wb-btn-accent wb-btn-compact"
                    disabled={sectionDialogBusy || !sectionDialogInput.trim()}
                  >
                    {sectionDialogBusy
                      ? 'Saving…'
                      : sectionDialog.kind === 'new-section'
                        ? 'Move'
                        : 'Rename'}
                  </button>
                </div>
              </form>
            </div>
          )}

          {toast && (
            <div
              key={toast.id}
              className={`wb-map-toast is-${toast.tone}`}
              role="status"
              aria-live="polite"
              data-testid="map-toast"
              style={
                toast.action
                  ? { pointerEvents: 'auto', display: 'inline-flex', alignItems: 'center', gap: 10 }
                  : undefined
              }
            >
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{toast.message}</span>
              {toast.action && (
                <button
                  type="button"
                  className="wb-link-btn"
                  style={{ flex: 'none', fontWeight: 600 }}
                  onClick={() => {
                    const act = toast.action;
                    setToast(null);
                    if (act) void act.onClick();
                  }}
                >
                  {toast.action.label}
                </button>
              )}
            </div>
          )}

          {searchOpen && (
            <div
              className="wb-search-backdrop"
              onClick={() => setSearchOpen(false)}
            >
              <div
                className="wb-search-dialog"
                role="dialog"
                aria-modal="true"
                aria-label="Jump to claim"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="wb-search-input-row">
                  <input
                    ref={searchInputRef}
                    type="text"
                    className="wb-search-input"
                    aria-label="Search claims"
                    placeholder="Jump to claim by ID, title, section, or tag…"
                    value={searchQuery}
                    onChange={(e) => {
                      setSearchQuery(e.target.value);
                      setSearchActiveIdx(0);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'ArrowDown') {
                        e.preventDefault();
                        setSearchActiveIdx((i) =>
                          searchResults.length > 0 ? (i + 1) % searchResults.length : 0,
                        );
                      } else if (e.key === 'ArrowUp') {
                        e.preventDefault();
                        setSearchActiveIdx((i) =>
                          searchResults.length > 0
                            ? (i - 1 + searchResults.length) % searchResults.length
                            : 0,
                        );
                      } else if (e.key === 'Enter' && searchResults.length > 0) {
                        e.preventDefault();
                        const chosen = searchResults[Math.min(searchActiveIdx, searchResults.length - 1)];
                        if (chosen) handleJumpSearchResult(chosen.id);
                      } else if (e.key === 'Escape') {
                        e.preventDefault();
                        setSearchOpen(false);
                      }
                    }}
                  />
                  <button
                    type="button"
                    className="wb-icon-btn"
                    aria-label="Close search"
                    onClick={() => setSearchOpen(false)}
                  >
                    ✕
                  </button>
                </div>
                <div className="wb-search-results" role="listbox" aria-label="Matching claims">
                  {searchResults.length === 0 ? (
                    <div className="wb-search-empty">No claims match &ldquo;{searchQuery}&rdquo;</div>
                  ) : (
                    searchResults.map((item, idx) => {
                      const prio = normalizeClaimPriority(item.priority);
                      return (
                        <button
                          key={item.id}
                          type="button"
                          role="option"
                          aria-selected={idx === searchActiveIdx}
                          className={`wb-search-row ${idx === searchActiveIdx ? 'is-highlighted' : ''}`}
                          onMouseEnter={() => setSearchActiveIdx(idx)}
                          onClick={() => handleJumpSearchResult(item.id)}
                        >
                          <span className={`wb-dot wb-dot-${item.status}`} aria-hidden="true" />
                          <span className="wb-search-row-body">
                            <span className="wb-search-row-title">
                              <MathText text={item.title} inlineOnly htmlOnly />
                            </span>
                            <span className="wb-search-row-meta wb-num">
                              <span>{item.id}</span>
                              <span aria-hidden="true">·</span>
                              <span>{getNodeClusterLabel(item)}</span>
                              <span aria-hidden="true">·</span>
                              <span>{formatClaimPriorityLabel(prio, item.spine_order)}</span>
                            </span>
                          </span>
                        </button>
                      );
                    })
                  )}
                </div>
              </div>
            </div>
          )}

          {lightboxFigure && (
            <div
              className="wb-lightbox"
              role="dialog"
              aria-modal="true"
              aria-label={`Figure preview: ${lightboxFigure.name || stripLatexToAccessibleText(lightboxFigure.title)}`}
              onClick={() => setLightboxFigure(null)}
            >
              <div className="wb-lightbox-panel" onClick={(e) => e.stopPropagation()}>
                <div className="wb-lightbox-head">
                  <div className="wb-lightbox-meta">
                    <div className="wb-lightbox-title">
                      <MathText text={lightboxFigure.title} inlineOnly />
                    </div>
                    {lightboxFigure.name && (
                      <span className="wb-lightbox-filename wb-num">{lightboxFigure.name}</span>
                    )}
                  </div>
                  <div className="wb-lightbox-actions">
                    {lightboxFigure.path && (
                      <>
                        <button
                          type="button"
                          className="wb-btn wb-btn-subtle wb-btn-compact"
                          onClick={(ev) =>
                            openFigureFile(transport, lightboxFigure.path, 'split', ev.currentTarget)
                          }
                        >
                          Open split
                        </button>
                        <button
                          type="button"
                          className="wb-btn wb-btn-subtle wb-btn-compact"
                          onClick={(ev) =>
                            openFigureFile(transport, lightboxFigure.path, 'window', ev.currentTarget)
                          }
                        >
                          New window
                        </button>
                      </>
                    )}
                    <button
                      type="button"
                      className="wb-btn wb-btn-subtle wb-btn-compact"
                      aria-label="Close figure preview"
                      onClick={() => setLightboxFigure(null)}
                    >
                      Close
                    </button>
                  </div>
                </div>
                <div className="wb-lightbox-stage">
                  <div className="wb-lightbox-mat">
                    <img
                      src={lightboxFigure.src}
                      alt={stripLatexToAccessibleText(lightboxFigure.name || lightboxFigure.title)}
                      className="wb-lightbox-img"
                    />
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="wb-map-footer">
          <div className="wb-zoom-dock" role="toolbar" aria-label="Map view and zoom controls">
            <div className="wb-tier-group" role="group" aria-label="View detail mode">
              <button
                type="button"
                data-detail-mode="auto"
                className={`wb-dock-btn wb-dock-auto ${detailMode === 'auto' ? 'is-active' : ''}`}
                aria-pressed={detailMode === 'auto'}
                title="Automatically switch between Macro, Meso, and Micro when zooming"
                onClick={handleToggleAutoMode}
              >
                <span className="wb-auto-dot" aria-hidden="true" />
                Auto
              </button>
              {TIER_BUTTONS.map(({ tier, label }) => {
                const isPinned = detailMode === tier;
                const isCurrent = activeTier === tier;
                return (
                  <button
                    key={tier}
                    type="button"
                    data-zoom-action={tier}
                    className={`wb-dock-btn ${isCurrent ? 'is-active' : ''} ${isPinned ? 'is-pinned' : ''}`}
                    aria-pressed={isCurrent}
                    title={
                      isPinned
                        ? `Pinned to ${label} (click again to return to Auto)`
                        : `Switch to ${label} view`
                    }
                    onClick={() => handleSetTier(tier)}
                  >
                    {label}
                  </button>
                );
              })}
            </div>

            <span className="wb-dock-sep" aria-hidden="true" />

            <button
              type="button"
              className="wb-dock-btn"
              aria-label="Zoom out"
              onClick={() =>
                void zoomTo(Math.max(zoomLimits.minZoom, getZoom() / 1.25), { duration: 180 })
              }
            >
              −
            </button>
            <ZoomPctReadout />
            <button
              type="button"
              className="wb-dock-btn"
              aria-label="Zoom in"
              onClick={() =>
                void zoomTo(Math.min(zoomLimits.maxZoom, getZoom() * 1.25), { duration: 180 })
              }
            >
              +
            </button>
            <button type="button" className="wb-dock-btn" onClick={handleFitFullGraph}>
              Fit
            </button>
            <button
              type="button"
              className={`wb-dock-btn ${showMinimap ? 'is-active' : ''}`}
              aria-pressed={showMinimap}
              onClick={() => setShowMinimap((v) => !v)}
            >
              Minimap
            </button>
            <button
              type="button"
              className={`wb-dock-btn ${showLegend ? 'is-active' : ''}`}
              aria-pressed={showLegend}
              onClick={handleToggleLegend}
            >
              Legend
            </button>
          </div>
          <span className="wb-map-hint wb-muted">{footerHint}</span>
        </div>
      </div>
    </div>
  );
}

export function KnowledgeMapView(props: KnowledgeMapViewProps) {
  return (
    <ReactFlowProvider>
      <KnowledgeMapInner {...props} />
    </ReactFlowProvider>
  );
}
