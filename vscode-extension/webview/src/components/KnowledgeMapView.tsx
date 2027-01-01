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
  useUpdateNodeInternals,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
  type OnMove,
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
  useSyncExternalStore,
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
} from 'react';

import { createPortal } from 'react-dom';
import { groupActiveWorkByClaim, listUnlinkedActiveCompute } from '../activeWork';
import { resolveClaimFigureCaption } from '../figureCaption';
import {
  usePresenceTransition,
  useRetainedPresence,
  type PresencePhase,
} from '../hooks/usePresenceTransition';
import {
  basenameOf,
  canAcceptClaim,
  canCrosscheckClaim,
  collectUncheckedClaimsByIds,
  collectUpstreamCrosscheckClaims,
  effectiveStatusOf,
  formatClaimCount,
  formatClaimKindLabel,
  formatClaimPriorityLabel,
  formatEdgeKind,
  formatEdgeSentenceVerb,
  formatFlowEdgeKind,
  formatInlineClaimQuote,
  formatInlineEdgeQuote,
  formatInlineSectionQuote,
  formatLinkCount,
  formatNodeStatusLabel,
  formatSourceLocation,
  formatSourcePathLine,
  formatSourceRoleLabel,
  formatWaitingOnSummary,
  isDirectStale,
  isIndirectWaiting,
  isOpenQuestion,
  isSoftReferenceEdgeKind,
  isSoftStale,
  normalizeClaimKind,
  normalizeClaimPriority,
  openSourceArtifact,
  resolveArtifactOpenTarget,
  resolveClaimCrosscheck,
  selectPrimarySourceArtifact,
  selectSourceArtifacts,
} from '../physicsFormat';
import type {
  ArtifactChip,
  ComputeSubTab,
  ChangeHistoryEntry,
  ClaimPriority,
  DetailMode,
  FocusRequest,
  GraphData,
  GraphEdge,
  GraphNode,
  ProposalItem,
  ThemeMode,
  WorkActivityItem,
  WorkbenchTransport,
  ZoomTier,
} from '../types';
import {
  MAX_CARD_SOURCES,
  classifyClaimSlide,
  extractCardSourceArtifacts,
  selectCardTakeawayText,
  selectUniqueFigureSlideNodeIds,
} from './cardTemplates';
import {
  ArchiveBoxIcon,
  ClaimInspector,
  CrosscheckStrip,
  parseStatementBlocks,
  renderStatementBlocks,
} from './ClaimInspector';
import { ExpandedSlideView, deduplicateStatementForNotes } from './ExpandedSlideView';
import {
  ContextMenu,
  type ContextMenuActions,
  type ContextMenuSectionOption,
  type ContextMenuState,
  type ContextMenuTarget,
} from './ContextMenu';
import { LinkClaimsModal, type LinkEdgeKind } from './LinkClaimsModal';
import {
  MapSelectionBar,
  type MapSelectionPayload,
  type SelectedEdgeSummary,
  type SelectedSectionSummary,
} from './MapSelectionBar';
import {
  BACKWARD_DEPENDENCY_KINDS,
  buildClusterSummaries,
  clusterIdForLabel,
  computeAllModeLayouts,
  computeConnectedClusterIds,
  computeDerivedCoreOrder,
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
  DEFAULT_ZOOM_TRANSITION_COEFFICIENTS,
  DETAILED_FOCUS_ZOOM,
  availableCanvasSize,
  captureViewportAnchor,
  clamp,
  classifyWheelGesture,
  computeAnchoredCamera,
  computeClusterFitCamera,
  computeFitBoundsCamera,
  computeInspectorSafePan,
  computeMicroFocusCamera,
  computeModeFitCamera,
  computeSizeMatchedTransitionZoom,
  computeTierZoomLimits,
  resolveAutoZoomThresholds,
  resolveNextAutoTier,
  type ViewportMetrics,
  type ViewportTransform,
  type WheelGestureSession,
  type ZoomTransitionCoefficients,
} from './zoomModel';
import {
  ZoomTransitionTuner,
  isZoomTunerInitiallyEnabled,
  loadStoredZoomCoeffs,
  saveStoredZoomCoeffs,
  saveZoomTunerEnabled,
} from './ZoomTransitionTuner';

interface KnowledgeMapViewProps {
  graph: GraphData | null;
  loading?: boolean;
  loadError?: string | null;
  onRetry?: () => Promise<void> | void;
  refreshing?: boolean;
  headerLeftSlot?: HTMLElement | null;
  headerActionSlot?: HTMLElement | null;
  transport: WorkbenchTransport;
  theme: ThemeMode;
  focusRequest?: FocusRequest | null;
  onConsumeFocusRequest?: (seq: number) => void;
  onPatchAcceptedClaims?: (acceptedIds: string[], clearedIndirect?: string[]) => void;
  onRefreshGraph: () => Promise<void>;
  onOpenComputeView?: (studyId?: string | null, subTab?: ComputeSubTab) => void;
}

type CanvasDragMode = 'select' | 'pan';

const MAP_DRAG_MODE_STORAGE_KEY = 'lemmata-map-drag-mode';

function loadStoredDragMode(): CanvasDragMode {
  try {
    const raw = localStorage.getItem(MAP_DRAG_MODE_STORAGE_KEY);
    if (raw === 'pan' || raw === 'select') return raw;
  } catch {
    // Ignore restricted storage.
  }
  return 'select';
}

function saveStoredDragMode(mode: CanvasDragMode): void {
  try {
    localStorage.setItem(MAP_DRAG_MODE_STORAGE_KEY, mode);
  } catch {
    // Ignore restricted storage.
  }
}

type SectionDialogState =
  | { kind: 'new-section'; claim: GraphNode }
  | { kind: 'new-section-batch'; claims: GraphNode[] }
  | { kind: 'rename-section'; oldCluster: string; sectionIndex: number }
  | { kind: 'merge-sections'; sourceLabels: string[]; claimCount: number; defaultTarget: string }
  | null;

type ConfirmDeleteState =
  | { kind: 'claim'; claim: GraphNode; connectedEdgeCount: number }
  | { kind: 'claims-batch'; claims: GraphNode[]; connectedEdgeCount: number }
  | {
      kind: 'edge';
      edge: GraphEdge;
      sourceTitle: string;
      targetTitle: string;
      relationLabel: string;
    }
  | { kind: 'edges-batch'; edges: SelectedEdgeSummary[] }
  | null;

type LinkDialogState = { source: GraphNode; target: GraphNode } | null;

type ChangesPreviewTarget =
  | { kind: 'proposal'; proposalId: string }
  | { kind: 'history'; changeId: string }
  | null;

type LiveWorkState = 'running' | 'waiting_input';

const EMPTY_ACTIVE_WORK_MAP: ReadonlyMap<string, WorkActivityItem[]> = new Map();
const EMPTY_PULSING_SET: ReadonlySet<string> = new Set();
const EMPTY_NODES: GraphNode[] = [];
const EMPTY_EDGES: GraphEdge[] = [];
const EMPTY_WORK_ITEMS: WorkActivityItem[] = [];

const CLAIM_RENDER_SIG_CACHE = new WeakMap<GraphNode, string>();

function claimRenderSignature(claim: GraphNode): string {
  const cached = CLAIM_RENDER_SIG_CACHE.get(claim);
  if (cached !== undefined) return cached;
  const st = claim.staleness;
  const cc = claim.crosscheck;
  const rf = claim.review_finding;
  const sig = JSON.stringify([
    claim.id,
    claim.title,
    claim.kind,
    claim.status,
    claim.effective_status ?? '',
    claim.priority ?? '',
    claim.priority_rationale ?? '',
    claim.topic,
    claim.cluster ?? '',
    claim.file ?? '',
    claim.summary ?? '',
    claim.takeaway ?? '',
    claim.statement,
    claim.plot_thumbnail ?? '',
    st ? [st.level, st.severity, st.waiting_on, st.causes] : null,
    cc ? [cc.outcome, cc.note, cc.revision] : null,
    rf ? [rf.outcome, rf.evidence] : null,
    claim.artifacts,
    claim.figure_previews ?? null,
    claim.linked_study_id ?? '',
    claim.linked_view_count ?? 0,
  ]);
  CLAIM_RENDER_SIG_CACHE.set(claim, sig);
  return sig;
}

const CLUSTER_SUMMARY_SIG_CACHE = new WeakMap<ClusterSummary, string>();

function clusterSummarySignature(summary: ClusterSummary): string {
  const cached = CLUSTER_SUMMARY_SIG_CACHE.get(summary);
  if (cached !== undefined) return cached;
  const sig = JSON.stringify(summary);
  CLUSTER_SUMMARY_SIG_CACHE.set(summary, sig);
  return sig;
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
  caption?: string;
  node?: GraphNode;
}

type FilterHighlightKind =
  | 'active'
  | 'accepted'
  | 'draft'
  | 'stale'
  | 'refuted'
  | 'superseded';

interface FilterHighlightState {
  kind: FilterHighlightKind;
  nodeIds: ReadonlySet<string>;
}

const EMPTY_SELECTED_SET: ReadonlySet<string> = new Set();

interface MarqueeSelection {
  kind: 'claims' | 'sections';
  ids: ReadonlySet<string>;
}

function setsEqual(a: ReadonlySet<string>, b: ReadonlySet<string>): boolean {
  if (a.size !== b.size) return false;
  for (const item of a) {
    if (!b.has(item)) return false;
  }
  return true;
}

function arraysEqual(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}

interface FocusConeState {
  activeMode: ZoomTier;
  activeFocusId: string | null;
  selectedNodeId: string | null;
  selectedClaimIds: ReadonlySet<string>;
  selectedSectionIds: ReadonlySet<string>;
  selectedEdgeIds: ReadonlySet<string>;
  marqueeSelection: MarqueeSelection | null;
  focusedClusterId: string | null;
  hoveredClusterId: string | null;
  connectedClusterIds: ReadonlySet<string> | null;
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

type HoveredEdgeState = {
  id: string;
  endpoints: readonly [string, string];
} | null;

function hoveredEdgeStatesEqual(a: HoveredEdgeState, b: HoveredEdgeState): boolean {
  if (a === b) return true;
  if (!a || !b) return false;
  return a.id === b.id && a.endpoints[0] === b.endpoints[0] && a.endpoints[1] === b.endpoints[1];
}

interface FocusConeBase {
  activeMode: ZoomTier;
  selectedNodeId: string | null;
  selectedClaimIds: readonly string[];
  selectedClaimIdSet: ReadonlySet<string>;
  selectedSectionIds: ReadonlySet<string>;
  selectedEdgeIds: readonly string[];
  selectedEdgeIdSet: ReadonlySet<string>;
  marqueeSelection: MarqueeSelection | null;
  focusedClusterId: string | null;
  hoveredClaimEdgeId: string | null;
  contextMenuEdge: GraphEdge | null;
  pinnedTooltipEdge: GraphEdge | null;
  filteredEdges: readonly GraphEdge[];
  activeLayout: ComputedMapLayout | null;
  filterHighlight: FilterHighlightState | null;
  previewOverlay: ProposalPreviewOverlay | null;
  activeWorkByClaim: ReadonlyMap<string, WorkActivityItem[]>;
  pulsingNodeIds: ReadonlySet<string>;
}

interface FocusConeHover {
  hoveredNodeId: string | null;
  hoveredClusterId: string | null;
  hoveredEdgeState: HoveredEdgeState;
}

function buildFocusConeState(base: FocusConeBase, hover: FocusConeHover): FocusConeState {
  const activeFocusId =
    base.activeMode === 'macro' ||
    base.selectedClaimIds.length >= 2 ||
    base.selectedEdgeIds.length >= 2
      ? null
      : (base.selectedNodeId ?? hover.hoveredNodeId);

  let nodeIds: Set<string> | null = null;
  let edgeIds: Set<string> | null = null;

  if (base.marqueeSelection === null) {
    const hasMultiClaims = base.activeMode !== 'macro' && base.selectedClaimIds.length >= 2;
    const hasMultiEdges = base.activeMode !== 'macro' && base.selectedEdgeIds.length >= 2;
    if (
      hasMultiClaims ||
      hasMultiEdges ||
      activeFocusId ||
      base.contextMenuEdge ||
      base.pinnedTooltipEdge
    ) {
      nodeIds = new Set<string>();
      edgeIds = new Set<string>();
      if (hasMultiClaims) {
        for (const id of base.selectedClaimIds) nodeIds.add(id);
        for (const e of base.filteredEdges) {
          if (base.selectedClaimIdSet.has(e.source) && base.selectedClaimIdSet.has(e.target)) {
            edgeIds.add(e.id);
          }
        }
      }
      if (hasMultiEdges) {
        for (const e of base.filteredEdges) {
          if (base.selectedEdgeIdSet.has(e.id)) {
            edgeIds.add(e.id);
            nodeIds.add(e.source);
            nodeIds.add(e.target);
          }
        }
      }
      if (activeFocusId) {
        nodeIds.add(activeFocusId);
        for (const e of base.filteredEdges) {
          if (e.source === activeFocusId || e.target === activeFocusId) {
            nodeIds.add(e.source);
            nodeIds.add(e.target);
            edgeIds.add(e.id);
          }
        }
      }
      if (base.contextMenuEdge) {
        nodeIds.add(base.contextMenuEdge.source);
        nodeIds.add(base.contextMenuEdge.target);
        edgeIds.add(base.contextMenuEdge.id);
      }
      if (base.pinnedTooltipEdge) {
        nodeIds.add(base.pinnedTooltipEdge.source);
        nodeIds.add(base.pinnedTooltipEdge.target);
        edgeIds.add(base.pinnedTooltipEdge.id);
      }
    }
  }

  const activeClusterForOverview =
    base.activeMode === 'macro' && hover.hoveredEdgeState === null
      ? (hover.hoveredClusterId ?? base.focusedClusterId)
      : null;

  const connectedClusterIds =
    activeClusterForOverview && base.activeLayout
      ? computeConnectedClusterIds(activeClusterForOverview, base.activeLayout.clusterEdges)
      : null;

  return {
    activeMode: base.activeMode,
    activeFocusId,
    selectedNodeId: base.selectedNodeId,
    selectedClaimIds: base.selectedClaimIdSet,
    selectedSectionIds: base.selectedSectionIds,
    selectedEdgeIds: base.selectedEdgeIdSet,
    marqueeSelection: base.marqueeSelection,
    focusedClusterId: base.focusedClusterId,
    hoveredClusterId: hover.hoveredClusterId,
    connectedClusterIds,
    hoveredEdgeId: hover.hoveredEdgeState?.id ?? null,
    hoveredEdgeEndpoints: hover.hoveredEdgeState?.endpoints ?? null,
    hoveredClaimEdgeId: base.hoveredClaimEdgeId,
    nodeIds,
    edgeIds,
    filterHighlight: base.filterHighlight,
    previewOverlay: base.previewOverlay,
    activeWorkByClaim: base.activeWorkByClaim,
    pulsingNodeIds: base.pulsingNodeIds,
  };
}

interface FocusConeStore {
  getSnapshot: () => FocusConeState;
  subscribe: (listener: () => void) => () => void;
  setState: (next: FocusConeState) => void;
}

const DEFAULT_FOCUS_CONE_STATE: FocusConeState = {
  activeMode: 'meso',
  activeFocusId: null,
  selectedNodeId: null,
  selectedClaimIds: EMPTY_SELECTED_SET,
  selectedSectionIds: EMPTY_SELECTED_SET,
  selectedEdgeIds: EMPTY_SELECTED_SET,
  marqueeSelection: null,
  focusedClusterId: null,
  hoveredClusterId: null,
  connectedClusterIds: null,
  hoveredEdgeId: null,
  hoveredEdgeEndpoints: null,
  hoveredClaimEdgeId: null,
  nodeIds: null,
  edgeIds: null,
  filterHighlight: null,
  previewOverlay: null,
  activeWorkByClaim: EMPTY_ACTIVE_WORK_MAP,
  pulsingNodeIds: EMPTY_PULSING_SET,
};

function createFocusConeStore(initial: FocusConeState): FocusConeStore {
  let state = initial;
  const listeners = new Set<() => void>();
  return {
    getSnapshot: () => state,
    subscribe: (listener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    setState: (next) => {
      if (Object.is(state, next)) return;
      state = next;
      for (const listener of listeners) {
        listener();
      }
    },
  };
}

const DEFAULT_FOCUS_CONE_STORE = createFocusConeStore(DEFAULT_FOCUS_CONE_STATE);
const FocusConeStoreContext = createContext<FocusConeStore>(DEFAULT_FOCUS_CONE_STORE);

function useFocusSelector(selector: (state: FocusConeState) => string): string {
  const store = useContext(FocusConeStoreContext);
  return useSyncExternalStore(
    store.subscribe,
    () => selector(store.getSnapshot()),
    () => selector(store.getSnapshot()),
  );
}

interface OverviewCardData extends Record<string, unknown> {
  label: string;
  summary: ClusterSummary;
  onOpenSection: (clusterId: string, ev?: ReactMouseEvent) => void;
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
  onFocusContainer: (clusterId: string, ev?: ReactMouseEvent) => void;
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
  coreOrder: number | null;
  mode: 'meso' | 'micro';
  clusterId: string | null;
  width: number;
  figureHeight: number;
  previewSrc: string | null;
  fullSrc: string | null;
  figureName: string;
  figurePath: string;
  figureCaption?: string;
  onSelectClaim: (claimId: string, ev?: ReactMouseEvent) => void;
  onHoverClaim: (claimId: string | null) => void;
  onOpenPrimarySource: (claim: GraphNode) => void;
  onOpenSource: (art: ArtifactChip) => void;
  onOpenLightbox: (fig: LightboxFigure) => void;
  onOpenComputeView?: (studyId?: string | null, subTab?: ComputeSubTab) => void;
  onContextMenuClaim: (ev: ReactMouseEvent, claim: GraphNode) => void;
}

type EdgeRole = 'meso-bundle' | 'intra-claim' | 'cross-claim' | 'preview-add';

type HeaderPopover = 'none' | 'changes';

const PREVIEW_ACTION_LABELS: Record<PreviewNodeAction, string> = {
  updated: 'Edited',
  added: 'Added',
  removed: 'Removed',
  linked: 'Linked',
};

interface CausalEdgeData extends Record<string, unknown> {
  rawEdgeId: string;
  edge?: GraphEdge;
  flowSourceId?: string;
  flowTargetId?: string;
  sourceTitle?: string;
  targetTitle?: string;
  kind: string;
  labelText: string;
  sentenceVerb?: string;
  bundleHeading?: string;
  bundleSummary?: string;
  tooltipText?: string;
  bundleCount?: number;
  bundlePairs?: ReadonlyArray<ClusterEdgePair>;
  isPreviewRemove?: boolean;
  touchesArchived?: boolean;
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
  bundleSummary?: string;
  sentenceVerb?: string;
  sourceId?: string;
  targetId?: string;
  sourceTitle: string;
  targetTitle: string;
  note?: string;
  bundlePairs?: ReadonlyArray<ClusterEdgePair>;
  bundleCount?: number;
  isPreviewRemove?: boolean;
}

const INSPECTOR_DEFAULT_WIDTH_PX = 390;
const INSPECTOR_MIN_WIDTH_PX = 300;
const INSPECTOR_MAX_WIDTH_PX = 560;
const INSPECTOR_WIDTH_STORAGE_KEY = 'lemmata-inspector-width';
const LEGEND_TRANSITION_MS = 150;
const CHANGES_TRANSITION_MS = 160;
const SEARCH_TRANSITION_MS = 150;
const MODAL_TRANSITION_MS = 150;
const CONTEXT_MENU_TRANSITION_MS = 120;
const EDGE_TOOLTIP_TRANSITION_MS = 110;
const SNAP_COOLDOWN_MS = 380;

function loadStoredInspectorWidth(): number {
  try {
    const raw = localStorage.getItem(INSPECTOR_WIDTH_STORAGE_KEY);
    if (!raw) return INSPECTOR_DEFAULT_WIDTH_PX;
    const parsed = Number.parseInt(raw, 10);
    if (!Number.isFinite(parsed)) return INSPECTOR_DEFAULT_WIDTH_PX;
    return clamp(parsed, INSPECTOR_MIN_WIDTH_PX, INSPECTOR_MAX_WIDTH_PX);
  } catch {
    return INSPECTOR_DEFAULT_WIDTH_PX;
  }
}

function saveStoredInspectorWidth(width: number): void {
  try {
    localStorage.setItem(INSPECTOR_WIDTH_STORAGE_KEY, String(Math.round(width)));
  } catch {
    // Ignore storage quota or sandbox restrictions.
  }
}

const TIER_BUTTONS: ReadonlyArray<{ tier: ZoomTier; label: string }> = [
  { tier: 'macro', label: 'Macro' },
  { tier: 'meso', label: 'Meso' },
  { tier: 'micro', label: 'Micro' },
];

function detectMacPlatform(): boolean {
  if (typeof navigator === 'undefined') return true;
  const plat = `${navigator.platform ?? ''} ${navigator.userAgent ?? ''}`;
  return /Mac|iPhone|iPad|iPod/i.test(plat);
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
      return formatLinkCount(count);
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
      return count === 1 ? '1 reference' : `${count} references`;
    case 'valid_in':
      return count === 1 ? '1 regime' : `${count} regimes`;
    case 'supersedes':
      return `${count} superseded`;
    default:
      return `${count} ${formatEdgeKind(kind)}`;
  }
}

function formatBundleRelationTag(kind: string): string {
  const reversed = BACKWARD_DEPENDENCY_KINDS.has(kind);
  if (reversed) {
    switch (kind) {
      case 'depends_on':
        return 'used by';
      case 'assumes':
        return 'assumed by';
      case 'derived_from':
        return 'yields';
      case 'valid_in':
        return 'regime for';
      default:
        return formatFlowEdgeKind(kind, true);
    }
  }
  return formatFlowEdgeKind(kind, false);
}

function formatBundleCountText(kindCounts: Record<string, number>, totalCount: number): string {
  const entries = Object.entries(kindCounts).sort((a, b) => {
    if (b[1] !== a[1]) return b[1] - a[1];
    return a[0].localeCompare(b[0]);
  });
  if (entries.length === 1 && entries[0][0] === 'depends_on') {
    const n = entries[0][1];
    return n === 1 ? '1 dependency' : `${n} dependencies`;
  }
  return formatBundleKindsSummary(kindCounts, totalCount);
}

function formatBundleKindsSummary(
  kindCounts: Record<string, number>,
  totalCount: number,
  _srcSectionIdx?: number,
  _tgtSectionIdx?: number,
): string {
  const entries = Object.entries(kindCounts).sort((a, b) => {
    if (b[1] !== a[1]) return b[1] - a[1];
    return a[0].localeCompare(b[0]);
  });
  if (entries.length === 0) return formatLinkCount(totalCount);
  if (entries.length === 1) {
    return formatSemanticKindCount(entries[0][0], entries[0][1]);
  }
  const compactTwo = entries
    .slice(0, 2)
    .map(([k, n]) => formatSemanticKindCount(k, n))
    .join(' · ');
  if (entries.length === 2 && compactTwo.length <= 22) {
    return compactTwo;
  }
  return formatLinkCount(totalCount);
}

function formatBundleHoverHeading(
  srcSectionIdx?: number,
  srcSectionLabel?: string,
  tgtSectionIdx?: number,
  tgtSectionLabel?: string,
): string {
  const srcPart =
    typeof srcSectionIdx === 'number'
      ? srcSectionLabel
        ? `§${srcSectionIdx} ${srcSectionLabel}`
        : `§${srcSectionIdx}`
      : srcSectionLabel || '';
  const tgtPart =
    typeof tgtSectionIdx === 'number'
      ? tgtSectionLabel
        ? `§${tgtSectionIdx} ${tgtSectionLabel}`
        : `§${tgtSectionIdx}`
      : tgtSectionLabel || '';
  if (srcPart && tgtPart) return `${srcPart} → ${tgtPart}`;
  return srcPart || tgtPart || 'Section links';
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
    if (pts.length === 2) {
      if (Math.abs(sourceY - targetY) < 1) {
        pts[0] = { x: sourceX, y: sourceY };
        pts[1] = { x: targetX, y: targetY };
      } else {
        const midX = Math.round((sourceX + targetX) / 2);
        pts.splice(
          0,
          pts.length,
          { x: sourceX, y: sourceY },
          { x: midX, y: sourceY },
          { x: midX, y: targetY },
          { x: targetX, y: targetY },
        );
      }
    } else {
      const p0 = pts[0];
      const p1 = pts[1];
      const lastIdx = pts.length - 1;
      const pn = pts[lastIdx];
      const pPrev = pts[lastIdx - 1];
      const startHoriz = Math.abs(p0.y - p1.y) < 2 && Math.abs(p1.x - p0.x) > 4;
      const endHoriz = Math.abs(pn.y - pPrev.y) < 2 && Math.abs(pn.x - pPrev.x) > 4;

      pts[0] = { x: sourceX, y: sourceY };
      if (startHoriz && !(pts.length === 3 && endHoriz)) {
        pts[1] = { x: p1.x, y: sourceY };
      }

      pts[lastIdx] = { x: targetX, y: targetY };
      if (endHoriz && !(pts.length === 3 && startHoriz)) {
        pts[lastIdx - 1] = { x: pPrev.x, y: targetY };
      }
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
  const activeKey = useFocusSelector((focus) => {
    const active = summarizeClusterActiveWork(summary.nodeIds, focus.activeWorkByClaim);
    return active ? `${active.count}\0${active.state}` : '';
  });
  const activeSummary = activeKey
    ? {
        count: Number(activeKey.slice(0, activeKey.indexOf('\0'))),
        state: activeKey.slice(activeKey.indexOf('\0') + 1) as LiveWorkState,
      }
    : null;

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
      {summary.counts.accepted > 0 && (
        <span className="wb-ep-pill wb-ep-accepted wb-num">
          <span className="wb-dot wb-dot-accepted" aria-hidden="true" />
          {summary.counts.accepted} accepted
        </span>
      )}
      {summary.counts.stale > 0 && (
        <span className="wb-ep-pill wb-ep-stale wb-num">
          <span className="wb-dot wb-dot-stale" aria-hidden="true" />
          {summary.counts.stale} stale
        </span>
      )}
      {summary.counts.draft > 0 && (
        <span className="wb-ep-pill wb-ep-draft wb-num">
          <span className="wb-dot wb-dot-draft" aria-hidden="true" />
          {summary.counts.draft} draft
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
  const focusKey = useFocusSelector((focus) => {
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
    const isMarquee = focus.marqueeSelection !== null;
    const hasHoveredEdge = focus.hoveredEdgeEndpoints !== null;
    const edgeEndpointActive =
      hasHoveredEdge &&
      (focus.hoveredEdgeEndpoints![0] === id || focus.hoveredEdgeEndpoints![1] === id);
    const activeCluster = hasHoveredEdge ? null : (focus.hoveredClusterId ?? focus.focusedClusterId);
    const isConnected =
      !isMarquee &&
      previewOverlay === null &&
      filterHighlight === null &&
      !hasHoveredEdge &&
      activeCluster !== null &&
      activeCluster !== id &&
      Boolean(focus.connectedClusterIds?.has(id));
    const hasHighlight =
      previewOverlay === null &&
      filterHighlight === null &&
      (hasHoveredEdge || activeCluster !== null);
    const isSectionSelected = isMarquee
      ? focus.marqueeSelection!.kind === 'sections' && focus.marqueeSelection!.ids.has(id)
      : focus.selectedSectionIds.has(id);
    const hasSectionMultiSelect = !isMarquee && focus.selectedSectionIds.size > 0;
    const isActive =
      previewOverlay === null &&
      filterHighlight === null &&
      (isMarquee
        ? isSectionSelected
        : isSectionSelected || (hasHoveredEdge ? edgeEndpointActive : activeCluster === id));
    const isDimmed = isMarquee
      ? false
      : (hasSectionMultiSelect && !isSectionSelected) ||
        (!hasSectionMultiSelect && hasHighlight && !isActive && !isConnected);
    const filterKind = filterActive ? filterHighlight!.kind : '';
    return `${isSectionSelected ? 1 : 0}\0${isActive ? 1 : 0}\0${isConnected ? 1 : 0}\0${isDimmed ? 1 : 0}\0${filterKind}\0${filterDimmed ? 1 : 0}\0${previewAffected ? 1 : 0}\0${previewDimmed ? 1 : 0}`;
  });
  const focusParts = focusKey.split('\0');
  const isSectionSelected = focusParts[0] === '1';
  const isActive = focusParts[1] === '1';
  const isConnected = focusParts[2] === '1';
  const isDimmed = focusParts[3] === '1';
  const filterHighlightKind = focusParts[4] || undefined;
  const filterDimmed = focusParts[5] === '1';
  const previewAffected = focusParts[6] === '1';
  const previewDimmed = focusParts[7] === '1';
  const accessibleLabel = stripLatexToAccessibleText(label);
  const linkBadge = formatLinkDirectionBadge(summary.inLinks, summary.outLinks);

  return (
    <div
      className={`wb-topic-container wb-overview-card nodrag ${isSectionSelected ? 'is-selected' : ''}`}
      role="button"
      tabIndex={0}
      aria-label={`Open section ${summary.sectionIndex}: ${accessibleLabel} (${formatClaimCount(summary.total)})`}
      data-cluster-id={id}
      data-section-selected={isSectionSelected ? 'true' : undefined}
      data-overview-active={isActive ? 'true' : undefined}
      data-overview-connected={isConnected ? 'true' : undefined}
      data-overview-dimmed={isDimmed ? 'true' : undefined}
      data-filter-highlight={filterHighlightKind}
      data-filter-dimmed={filterDimmed ? 'true' : undefined}
      data-preview-affected={previewAffected ? 'true' : undefined}
      data-preview-dimmed={previewDimmed ? 'true' : undefined}
      onClick={(e) => {
        e.stopPropagation();
        onOpenSection(id, e);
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
              <span
                className={`wb-dot wb-dot-${h.status}${h.softStale ? ' wb-dot-stale-soft' : ''}`}
                aria-hidden="true"
              />
              <span className="wb-overview-highlight-text">
                {h.priority === 'core' && h.coreOrder !== null && (
                  <span className="wb-overview-spine wb-num">#{h.coreOrder} </span>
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
  const focusKey = useFocusSelector((focus) => {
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
    const isMarquee = focus.marqueeSelection !== null;
    const isSectionSelected = isMarquee ? false : focus.selectedSectionIds.has(id);
    const sectionFocused =
      !isMarquee &&
      previewOverlay === null &&
      filterHighlight === null &&
      (focus.focusedClusterId === id || isSectionSelected);
    const sectionDimmed =
      !isMarquee &&
      previewOverlay === null &&
      filterHighlight === null &&
      focus.nodeIds === null &&
      ((focus.selectedSectionIds.size > 0 && !isSectionSelected) ||
        (focus.selectedSectionIds.size === 0 &&
          focus.focusedClusterId !== null &&
          focus.focusedClusterId !== id));
    const filterHighlightKind = collapsed && filterHasMatch ? filterHighlight!.kind : '';
    return `${isSectionSelected ? 1 : 0}\0${sectionFocused ? 1 : 0}\0${sectionDimmed ? 1 : 0}\0${focusDimmed ? 1 : 0}\0${filterHighlightKind}\0${filterDimmed ? 1 : 0}\0${previewDimmed ? 1 : 0}`;
  });
  const focusParts = focusKey.split('\0');
  const isSectionSelected = focusParts[0] === '1';
  const sectionFocused = focusParts[1] === '1';
  const sectionDimmed = focusParts[2] === '1';
  const focusDimmed = focusParts[3] === '1';
  const filterHighlightKind = focusParts[4] || undefined;
  const filterDimmed = focusParts[5] === '1';
  const previewDimmed = focusParts[6] === '1';
  const accessibleLabel = stripLatexToAccessibleText(label);

  return (
    <div
      className={`wb-topic-container ${collapsed ? 'wb-topic-compact' : 'wb-topic-expanded'} ${isSectionSelected ? 'is-section-selected' : ''}`}
      data-cluster-id={id}
      data-collapsed={collapsed ? 'true' : undefined}
      data-section-selected={isSectionSelected ? 'true' : undefined}
      data-focus-dimmed={focusDimmed ? 'true' : undefined}
      data-section-focused={sectionFocused ? 'true' : undefined}
      data-section-dimmed={sectionDimmed ? 'true' : undefined}
      data-filter-highlight={filterHighlightKind}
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
          title={`Focus section: ${accessibleLabel} (⌘/Ctrl+click to select section, Shift+click to select all claims)`}
          onClick={(e) => {
            e.stopPropagation();
            onFocusContainer(id, e);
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

interface ClaimCardFaceProps {
  claim: GraphNode;
  coreOrder: number | null;
  mode: 'meso' | 'micro';
  slideSpec: ReturnType<typeof classifyClaimSlide> | null;
  figureHeight: number;
  previewSrc: string | null;
  fullSrc: string | null;
  figureName: string;
  figurePath: string;
  figureCaption?: string;
  liveState: LiveWorkState | null;
  liveProgress: ClaimLiveProgressInfo | null;
  liveTooltip: string;
  hasActiveCrosscheck: boolean;
  onOpenSource: (art: ArtifactChip) => void;
  onOpenLightbox: (fig: LightboxFigure) => void;
  onOpenComputeView?: (studyId?: string | null, subTab?: ComputeSubTab) => void;
}

const ClaimCardFace = memo(function ClaimCardFace({
  claim,
  coreOrder,
  mode,
  slideSpec,
  figureHeight,
  previewSrc,
  fullSrc,
  figureName,
  figurePath,
  figureCaption,
  liveState,
  liveProgress,
  liveTooltip,
  hasActiveCrosscheck,
  onOpenSource,
  onOpenLightbox,
  onOpenComputeView,
}: ClaimCardFaceProps) {
  const priority = normalizeClaimPriority(claim.priority);
  const priorityLabel = formatClaimPriorityLabel(priority, coreOrder);
  const claimKind = normalizeClaimKind(claim.kind);
  const kindLabel = formatClaimKindLabel(claimKind);
  const effStatus = effectiveStatusOf(claim);
  const softStale = isSoftStale(claim);
  const indirectWaiting = isIndirectWaiting(claim);
  const openQuestion = isOpenQuestion(claim);
  const statusText = formatNodeStatusLabel(claim);
  const waitingLabel = indirectWaiting
    ? formatWaitingOnSummary(claim.staleness?.waiting_on)
    : '';
  const waitingTitle = indirectWaiting
    ? `Waiting on ${((claim.staleness?.waiting_on ?? []).join(', '))}`
    : '';
  const showCrosscheck = canCrosscheckClaim(claim);
  const claimCrosscheck = showCrosscheck ? resolveClaimCrosscheck(claim) : null;
  const crosscheckCornerIcon =
    showCrosscheck && hasActiveCrosscheck ? (
      <span
        className="wb-card-cc-icon is-running"
        data-testid="card-crosscheck-icon"
        data-crosscheck="running"
        title="Cross-checking in Acpira…"
        aria-label="Cross-checking in Acpira"
      >
        ◌
      </span>
    ) : claimCrosscheck?.outcome === 'clean' ? (
      <span
        className="wb-card-cc-icon is-clean"
        data-testid="card-crosscheck-icon"
        data-crosscheck="clean"
        title={
          claimCrosscheck.note
            ? `Cross-check clean · ${stripLatexToAccessibleText(claimCrosscheck.note)}`
            : 'Cross-check clean'
        }
        aria-label="Cross-check clean"
      >
        ✓
      </span>
    ) : claimCrosscheck?.outcome === 'discrepancy' ? (
      <span
        className="wb-card-cc-icon is-discrepancy"
        data-testid="card-crosscheck-icon"
        data-crosscheck="discrepancy"
        title={
          claimCrosscheck.note
            ? `Cross-check discrepancy · ${stripLatexToAccessibleText(claimCrosscheck.note)}`
            : 'Cross-check discrepancy'
        }
        aria-label="Cross-check discrepancy"
      >
        △
      </span>
    ) : null;

  const cardTitle = claim.title.trim();
  const detailedSourceChips = useMemo(
    () => (mode === 'micro' ? extractCardSourceArtifacts(claim, MAX_CARD_SOURCES) : []),
    [mode, claim],
  );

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
    <span
      className={`wb-dot wb-dot-${effStatus}${softStale ? ' wb-dot-stale-soft' : ''}`}
      title={statusText}
      aria-hidden="true"
    />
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

  if (mode === 'meso') {
    const compactRightBadge =
      priority === 'core' ? (
        <span className="wb-claim-meta-core" title={priorityLabel}>
          <span className="wb-core-mark" aria-hidden="true" />
          <span>{coreOrder !== null ? `#${coreOrder}` : 'Core'}</span>
        </span>
      ) : priority === 'archived' ? (
        <span className="wb-claim-meta-archived">
          <ArchiveBoxIcon />
          <span>Archived</span>
        </span>
      ) : openQuestion ? (
        <span className="wb-claim-meta-open">○ Open</span>
      ) : null;

    return (
      <div className="wb-claim-meso-face">
        <div className="wb-claim-meta-row wb-num">
          {statusIndicator}
          <span className="wb-claim-meta-main">
            <span className="wb-claim-meta-id" title={claim.id}>
              {claim.id}
            </span>
            <span className="wb-meta-sep" aria-hidden="true">·</span>
            <span className={`wb-claim-meta-kind wb-kind-text-${claimKind}`}>{kindLabel}</span>
          </span>
          {(compactRightBadge || crosscheckCornerIcon) && (
            <span className="wb-claim-meta-right">
              {compactRightBadge}
              {crosscheckCornerIcon}
            </span>
          )}
        </div>
        <div className="wb-claim-title">
          <MathText text={cardTitle} inlineOnly htmlOnly />
        </div>
        {waitingLabel && (
          <div
            className="wb-waiting-meta wb-num"
            title={waitingTitle}
            data-testid="waiting-on-pill"
          >
            <span className="wb-waiting-dot" aria-hidden="true" />
            <span className="wb-truncate">{waitingLabel}</span>
          </div>
        )}
        {liveProgressStrip}
      </div>
    );
  }

  // Four auto-inferred Micro slide layouts (ADR 0004): figure, equation, metric, statement.
  // Complete short punchlines with zero mid-sentence "..." truncation and snug content-fitted height.
  const slide = slideSpec ?? classifyClaimSlide(claim, Boolean(previewSrc));
  return (
    <div className={`wb-micro-stack wb-unified-card wb-slide-${slide.kind}`}>
      <div className="wb-micro-head wb-num">
        {statusIndicator}
        <span className="wb-claim-meta-main">
          <span className="wb-claim-meta-id" title={claim.id}>
            {claim.id}
          </span>
          <span className="wb-meta-sep" aria-hidden="true">·</span>
          <span className={`wb-claim-meta-kind wb-kind-text-${claimKind}`}>{kindLabel}</span>
        </span>
        <span className="wb-micro-status wb-num">
          {priority === 'core' && (
            <>
              <span className="wb-claim-meta-core" title={priorityLabel}>
                <span className="wb-core-mark" aria-hidden="true" />
                <span>{coreOrder !== null ? `#${coreOrder}` : 'Core'}</span>
              </span>
              <span className="wb-meta-sep" aria-hidden="true">·</span>
            </>
          )}
          {priority === 'archived' && (
            <>
              <span className="wb-claim-meta-archived">
                <ArchiveBoxIcon />
                <span>Archived</span>
              </span>
              <span className="wb-meta-sep" aria-hidden="true">·</span>
            </>
          )}
          {openQuestion ? (
            <span className="wb-claim-meta-open">○ Open</span>
          ) : (
            <span
              className={`wb-micro-status-ep wb-status-text-${effStatus}${softStale ? ' wb-status-text-stale-soft' : ''}`}
            >
              {statusText}
            </span>
          )}
          {crosscheckCornerIcon}
        </span>
      </div>
      {waitingLabel && (
        <div
          className="wb-waiting-meta wb-num"
          title={waitingTitle}
          data-testid="waiting-on-pill"
        >
          <span className="wb-waiting-dot" aria-hidden="true" />
          <span className="wb-truncate">{waitingLabel}</span>
        </div>
      )}
      {liveProgressStrip}
      <div className="wb-micro-title">
        <MathText text={cardTitle} inlineOnly htmlOnly />
      </div>

      {slide.kind === 'figure' && previewSrc && (
        <button
          type="button"
          className="wb-micro-fig-mat wb-micro-fig-btn wb-micro-fig-unified nodrag"
          style={figureHeight > 0 ? { height: figureHeight } : undefined}
          aria-label={`Inspect full-resolution figure: ${figureName || stripLatexToAccessibleText(claim.title)}`}
          title="Click to open expanded slide view"
          onClick={(e) => {
            e.stopPropagation();
            onOpenLightbox({
              src: fullSrc || previewSrc,
              title: claim.title,
              name: figureName,
              path: figurePath,
              caption: figureCaption,
              node: claim,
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
      )}

      {slide.kind === 'equation' && slide.equation && (
        <div className="wb-slide-equation-box" data-testid="slide-equation-box">
          <MathText text={slide.equation} />
        </div>
      )}

      {slide.kind === 'metric' && slide.metric && (
        <div
          className={`wb-slide-metric-strip wb-num ${slide.metric.isContrast ? 'is-contrast' : ''}`}
          data-testid="slide-metric-strip"
        >
          <span className="wb-slide-metric-val">
            <MathText text={slide.metric.primary} inlineOnly htmlOnly />
          </span>
          {slide.metric.secondary && (
            <span className="wb-slide-metric-sub">{slide.metric.secondary}</span>
          )}
        </div>
      )}

      {slide.punchline && (
        <div
          className={
            slide.kind === 'statement'
              ? `wb-claim-micro-text wb-slide-focal-box wb-slide-focal-${claimKind}`
              : 'wb-claim-micro-text'
          }
        >
          <MathText text={slide.punchline} inlineOnly htmlOnly />
        </div>
      )}

      {(detailedSourceChips.length > 0 || ((claim.linked_view_count ?? 0) > 0 && claim.linked_study_id && onOpenComputeView)) && (
        <div className="wb-micro-artifacts">
          {(claim.linked_view_count ?? 0) > 0 && claim.linked_study_id && onOpenComputeView && (() => {
            const viewCount = claim.linked_view_count ?? 0;
            const plotLabel =
              viewCount === 1
                ? 'Interactive Plot (1) →'
                : `Interactive Plots (${viewCount}) →`;
            const plotTitle =
              viewCount === 1
                ? 'Open 1 interactive plot in Compute & Data'
                : `Open ${viewCount} interactive plots in Compute & Data`;
            return (
              <button
                type="button"
                className="wb-micro-artifact-btn wb-micro-views-btn nodrag"
                data-testid="card-interactive-plots-btn"
                title={plotTitle}
                onClick={(e) => {
                  e.stopPropagation();
                  onOpenComputeView(claim.linked_study_id, 'overview');
                }}
              >
                <span className="wb-truncate">{plotLabel}</span>
              </button>
            );
          })()}
          {detailedSourceChips.map((art, idx) => {
            const chipText = formatSourceLocation(art);
            const isPinnedViewFile =
              art.kind === 'file' &&
              typeof art.path === 'string' &&
              /(?:^|\/)(?:lemmata|studies)\/views\/[^/]+\.(?:ya?ml|json)$/i.test(art.path);
            const roleLabel = isPinnedViewFile
              ? 'View'
              : formatSourceRoleLabel(art.role, art.kind);
            const locHint = formatSourcePathLine(art);
            const tooltip =
              isPinnedViewFile && claim.linked_study_id && onOpenComputeView
                ? 'Open interactive plot in Compute & Data'
                : `${roleLabel} · ${locHint}`;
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
                  <span className="wb-truncate">{chipText}</span>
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
                  if (isPinnedViewFile && claim.linked_study_id && onOpenComputeView) {
                    onOpenComputeView(claim.linked_study_id, 'overview');
                    return;
                  }
                  onOpenSource(art);
                }}
              >
                <span className="wb-truncate">{chipText}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
});

const ClaimCardNode = memo(function ClaimCardNode({
  data,
}: NodeProps<Node<ClaimCardData, 'claimCard'>>) {
  const {
    claim,
    coreOrder,
    mode,
    clusterId,
    width,
    figureHeight,
    previewSrc,
    fullSrc,
    figureName,
    figurePath,
    figureCaption,
    onSelectClaim,
    onHoverClaim,
    onOpenPrimarySource,
    onOpenSource,
    onOpenLightbox,
    onOpenComputeView,
    onContextMenuClaim,
  } = data;

  const focusStore = useContext(FocusConeStoreContext);
  const focusKey = useFocusSelector((focus) => {
    const previewOverlay = focus.previewOverlay;
    const previewAction = previewOverlay?.nodeActionById.get(claim.id) ?? '';
    const previewDimmed = previewOverlay !== null && previewAction === '';
    const filterHighlight = previewOverlay === null ? focus.filterHighlight : null;
    const filterActiveKind =
      filterHighlight !== null && filterHighlight.nodeIds.has(claim.id)
        ? filterHighlight.kind
        : '';
    const filterDimmed = filterHighlight !== null && filterActiveKind === '';
    const isMarquee = focus.marqueeSelection !== null;
    const activeClaimSelection = isMarquee
      ? focus.marqueeSelection!.kind === 'claims'
        ? focus.marqueeSelection!.ids
        : EMPTY_SELECTED_SET
      : focus.selectedClaimIds;
    const selected = isMarquee
      ? activeClaimSelection.has(claim.id)
      : focus.selectedNodeId === claim.id || activeClaimSelection.has(claim.id);
    const multiSelected = activeClaimSelection.size >= 2 && activeClaimSelection.has(claim.id);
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
      !isMarquee &&
      previewOverlay === null &&
      filterHighlight === null &&
      focus.nodeIds === null &&
      focus.focusedClusterId !== null &&
      clusterId !== focus.focusedClusterId;
    const isJustChanged = focus.pulsingNodeIds.has(claim.id);
    const claimActiveWork = focus.activeWorkByClaim.get(claim.id);
    const liveState = resolveClaimLiveState(claimActiveWork) ?? '';
    let liveProgKey = '';
    if (liveState && claimActiveWork) {
      const prog = summarizeClaimLiveProgress(claimActiveWork);
      const hasVerify = claimActiveWork.some((w) => w.kind === 'agent' && w.role === 'verify')
        ? '1'
        : '0';
      const tip = formatLiveWorkTooltip(claimActiveWork);
      liveProgKey = prog
        ? `${hasVerify}:${prog.pct ?? ''}:${prog.countLabel ?? ''}:${prog.stage}:${prog.elapsedLabel ?? ''}:${tip}`
        : `${hasVerify}:::::${tip}`;
    }
    return `${selected ? 1 : 0}\0${multiSelected ? 1 : 0}\0${focusActive ? 1 : 0}\0${focusDimmed ? 1 : 0}\0${sectionDimmed ? 1 : 0}\0${filterActiveKind}\0${filterDimmed ? 1 : 0}\0${previewAction}\0${previewDimmed ? 1 : 0}\0${isJustChanged ? 1 : 0}\0${liveState}\0${liveProgKey}`;
  });

  const focusParts = focusKey.split('\0');
  const selected = focusParts[0] === '1';
  const multiSelected = focusParts[1] === '1';
  const focusActive = focusParts[2] === '1';
  const focusDimmed = focusParts[3] === '1';
  const sectionDimmed = focusParts[4] === '1';
  const filterActiveKind = focusParts[5] || undefined;
  const filterDimmed = focusParts[6] === '1';
  const previewAction = (focusParts[7] || null) as PreviewNodeAction | null;
  const previewDimmed = focusParts[8] === '1';
  const isJustChanged = focusParts[9] === '1';
  const liveState = (focusParts[10] || null) as LiveWorkState | null;
  const liveProgKey = focusParts[11] ?? '';

  const { liveProgress, liveTooltip, hasActiveCrosscheck } = useMemo(() => {
    if (!liveState) {
      return { liveProgress: null, liveTooltip: '', hasActiveCrosscheck: false };
    }
    const claimActiveWork = focusStore.getSnapshot().activeWorkByClaim.get(claim.id);
    return {
      liveProgress: summarizeClaimLiveProgress(claimActiveWork),
      liveTooltip: claimActiveWork ? formatLiveWorkTooltip(claimActiveWork) : '',
      hasActiveCrosscheck: Boolean(
        claimActiveWork?.some((w) => w.kind === 'agent' && w.role === 'verify'),
      ),
    };
  }, [liveState, liveProgKey, focusStore, claim.id]);

  const priority = normalizeClaimPriority(claim.priority);
  const claimKind = normalizeClaimKind(claim.kind);
  const effStatus = effectiveStatusOf(claim);
  const directStale = isDirectStale(claim);
  const stalenessLevel = claim.staleness?.level ?? (directStale ? 'direct' : 'fresh');
  const stalenessSeverity = claim.staleness?.severity ?? (directStale ? 'hard' : 'none');
  const slideSpec = useMemo(
    () => (mode === 'micro' ? classifyClaimSlide(claim, Boolean(previewSrc)) : null),
    [mode, claim, previewSrc],
  );

  return (
    <div
      className={`wb-claim-card nodrag wb-claim-mode-${mode} ${selected ? 'is-selected' : ''} ${multiSelected ? 'is-multi-selected' : ''} ${previewSrc && mode === 'micro' ? 'has-thumb' : 'no-thumb'}`}
      data-claim-id={claim.id}
      data-card-mode={mode}
      data-slide-kind={mode === 'micro' ? (slideSpec?.kind ?? 'statement') : undefined}
      data-status={effStatus}
      data-staleness-level={stalenessLevel}
      data-staleness-severity={stalenessSeverity}
      data-priority={priority}
      data-kind={claimKind}
      data-multi-selected={multiSelected ? 'true' : undefined}
      data-focus-active={focusActive ? 'true' : undefined}
      data-focus-dimmed={focusDimmed ? 'true' : undefined}
      data-section-dimmed={sectionDimmed ? 'true' : undefined}
      data-filter-highlight={filterActiveKind}
      data-filter-dimmed={filterDimmed ? 'true' : undefined}
      data-preview-action={previewAction ?? undefined}
      data-preview-dimmed={previewDimmed ? 'true' : undefined}
      data-live-state={liveState ?? undefined}
      data-just-changed={isJustChanged ? 'true' : undefined}
      style={{ width }}
      onClick={(e) => {
        e.stopPropagation();
        onSelectClaim(claim.id, e);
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
      <ClaimCardFace
        claim={claim}
        coreOrder={coreOrder}
        mode={mode}
        slideSpec={slideSpec}
        figureHeight={figureHeight}
        previewSrc={previewSrc}
        fullSrc={fullSrc}
        figureName={figureName}
        figurePath={figurePath}
        figureCaption={figureCaption}
        liveState={liveState}
        liveProgress={liveProgress}
        liveTooltip={liveTooltip}
        hasActiveCrosscheck={hasActiveCrosscheck}
        onOpenSource={onOpenSource}
        onOpenLightbox={onOpenLightbox}
        onOpenComputeView={onOpenComputeView}
      />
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
  const role: EdgeRole = data?.role ?? 'intra-claim';
  const isMesoBundle = role === 'meso-bundle';
  const isPreviewAdd = role === 'preview-add';
  const isArchivedEdge = Boolean(data?.touchesArchived);
  const rawEdgeId = data?.rawEdgeId ?? id;

  const focusFlags = useFocusSelector((focus) => {
    const isSections = focus.activeMode === 'macro';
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
    const isMarquee = focus.marqueeSelection !== null;
    const isEdgeSelected =
      !isMarquee && !isMesoBundle && !isPreviewAdd && focus.selectedEdgeIds.has(rawEdgeId);
    const hasClaimFocus = !hasPreview && focus.edgeIds !== null;
    const focusActive =
      !isMesoBundle && !isPreviewAdd && (isEdgeSelected || (hasClaimFocus && focus.edgeIds!.has(rawEdgeId)));
    const focusDimmed = hasClaimFocus && (isMesoBundle || !focusActive);
    const activeCluster = isMarquee ? null : (focus.hoveredClusterId ?? focus.focusedClusterId);
    const isHoveredEdge =
      !isMarquee && isMesoBundle && !hasPreview && focus.hoveredEdgeId === rawEdgeId;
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
      ((!isMarquee && focus.hoveredEdgeId !== null && !isHoveredEdge) ||
        (focus.hoveredEdgeId === null && activeCluster !== null && !bundleIncident));
    const sectionDimmed =
      !isMarquee &&
      !hasPreview &&
      !hasClaimFocus &&
      !isSections &&
      focus.focusedClusterId !== null &&
      (isMesoBundle
        ? data?.sourceClusterId !== focus.focusedClusterId &&
          data?.targetClusterId !== focus.focusedClusterId
        : data?.clusterId !== focus.focusedClusterId);
    const isClaimEdgeHovered = !isMesoBundle && focus.hoveredClaimEdgeId === rawEdgeId;
    return (
      (isEdgeSelected ? '1' : '0') +
      (focusActive ? '1' : '0') +
      (focusDimmed ? '1' : '0') +
      (isHoveredEdge ? '1' : '0') +
      (bundleIncident ? '1' : '0') +
      (bundleDimmedByCluster ? '1' : '0') +
      (sectionDimmed ? '1' : '0') +
      (isClaimEdgeHovered ? '1' : '0') +
      (isPreviewRemove ? '1' : '0') +
      (previewDimmed ? '1' : '0') +
      (filterDimmed ? '1' : '0') +
      (isSections ? '1' : '0')
    );
  });

  const isEdgeSelected = focusFlags[0] === '1';
  const focusActive = focusFlags[1] === '1';
  const focusDimmed = focusFlags[2] === '1';
  const bundleIncident = focusFlags[4] === '1';
  const bundleDimmedByCluster = focusFlags[5] === '1';
  const sectionDimmed = focusFlags[6] === '1';
  const isClaimEdgeHovered = focusFlags[7] === '1';
  const isPreviewRemove = focusFlags[8] === '1';
  const previewDimmed = focusFlags[9] === '1';
  const filterDimmed = focusFlags[10] === '1';

  const isHiddenCrossClaim = role === 'cross-claim' && !focusActive && !isPreviewRemove;

  const { edgePath, labelX, labelY } = useMemo(() => {
    if (isHiddenCrossClaim) {
      return { edgePath: '', labelX: 0, labelY: 0 };
    }
    if (data?.route && data.route.points.length >= 2) {
      const built = buildRoundedOrthogonalPath(
        data.route,
        sourceX,
        sourceY,
        targetX,
        targetY,
        12,
      );
      return { edgePath: built.path, labelX: built.labelX, labelY: built.labelY };
    }
    const [path, lx, ly] = getSmoothStepPath({
      sourceX,
      sourceY,
      targetX,
      targetY,
      sourcePosition,
      targetPosition,
      borderRadius: 12,
      offset: 24,
    });
    return { edgePath: path, labelX: lx, labelY: ly };
  }, [
    isHiddenCrossClaim,
    data?.route,
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
  ]);

  const kind = data?.kind ?? 'depends_on';
  const semanticCategory = getEdgeSemanticCategory(kind);
  const bundleCount = data?.bundleCount ?? 1;
  const bundleHighlighted = isMesoBundle && !focusDimmed && !previewDimmed && bundleIncident;

  const strokeColor = isPreviewAdd
    ? 'var(--ep-verified)'
    : isPreviewRemove
      ? 'var(--ep-refuted)'
      : isEdgeSelected
        ? 'var(--brand)'
        : isMesoBundle
          ? bundleHighlighted
            ? 'var(--brand)'
            : 'var(--edge-macro)'
          : activeEdgeColor(kind);

  const resolvedMarkerEnd = isPreviewAdd
    ? 'url(#wb-arrow-verified)'
    : isPreviewRemove
      ? 'url(#wb-arrow-refuted)'
      : isMesoBundle && focusDimmed
        ? undefined
        : edgeArrowMarkerForColor(strokeColor) ??
          (isMesoBundle ? 'url(#wb-arrow-macro)' : markerEnd);

  const strokeWidth = isPreviewAdd
    ? 2.5
    : isPreviewRemove
      ? 2.4
      : isEdgeSelected
        ? 2.6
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
        : isArchivedEdge && !isEdgeSelected && !focusActive && !isClaimEdgeHovered
          ? '2.5 3.5'
          : edgeStrokeDasharray(kind);
  const strokeLinecap =
    !isMesoBundle && !isPreviewAdd && !isPreviewRemove && semanticCategory === 'supports'
      ? ('round' as const)
      : undefined;

  const edgeStyle = useMemo(
    () => ({
      stroke: strokeColor,
      strokeDasharray,
      ...(strokeLinecap ? { strokeLinecap } : {}),
      ...(strokeWidth !== undefined ? { strokeWidth } : {}),
    }),
    [strokeColor, strokeDasharray, strokeLinecap, strokeWidth],
  );

  if (isHiddenCrossClaim) {
    return null;
  }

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
    (isPreviewAdd || isPreviewRemove || bundleHighlighted);
  const labelClass = isPreviewAdd
    ? 'is-preview-add'
    : isPreviewRemove
      ? 'is-preview-remove'
      : isMesoBundle
        ? 'is-bundle'
        : 'is-active';

  const edgeClasses = [
    'wb-edge-path',
    `wb-edge-${role}`,
    !isMesoBundle && !isPreviewAdd ? `wb-edge-cat-${semanticCategory}` : '',
    isArchivedEdge ? 'is-archived-edge' : '',
    isPreviewAdd ? 'is-preview-add' : '',
    isPreviewRemove ? 'is-preview-remove' : '',
    previewDimmed ? 'is-preview-dimmed' : '',
    bundleHighlighted ? 'is-bundle-active' : '',
    bundleDimmedByCluster ? 'is-bundle-dimmed' : '',
    focusActive ? 'is-focus-active' : '',
    isEdgeSelected ? 'is-edge-selected' : '',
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
        style={edgeStyle}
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
  state = 'open',
  bounds,
  onClose,
}: {
  tooltip: EdgeTooltipState;
  state?: Exclude<PresencePhase, 'hidden'>;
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
  const visiblePairs = pairs.slice(0, 8);
  const hiddenCount = Math.max(0, totalCount - visiblePairs.length);

  // Group bundled pairs by source claim for compact, scannable hover popovers (ADR 0004).
  const groupedBySource = useMemo(() => {
    if (!isBundle || visiblePairs.length === 0) return [];
    const groups = new Map<
      string,
      { sourceId: string; sourceTitle: string; targets: ClusterEdgePair[] }
    >();
    for (const p of visiblePairs) {
      let g = groups.get(p.sourceId);
      if (!g) {
        g = { sourceId: p.sourceId, sourceTitle: p.sourceTitle, targets: [] };
        groups.set(p.sourceId, g);
      }
      g.targets.push(p);
    }
    return Array.from(groups.values());
  }, [isBundle, visiblePairs]);

  const isCrossClaim = tooltip.role === 'cross-claim';
  const hasSentenceIds = !isBundle && Boolean(tooltip.sourceId && tooltip.targetId);
  const sentenceVerb =
    tooltip.sentenceVerb ||
    formatEdgeSentenceVerb(tooltip.kind, BACKWARD_DEPENDENCY_KINDS.has(tooltip.kind));
  const showEndpointRows =
    !isBundle &&
    isCrossClaim &&
    Boolean(tooltip.sourceTitle || tooltip.targetTitle);
  const isCompactSingleLine =
    !isBundle && !showEndpointRows && !tooltip.note;

  return (
    <div
      ref={tipRef}
      className={`wb-edge-tooltip ${tooltip.pinned ? 'is-pinned' : ''} ${isBundle ? 'is-bundle' : ''} ${isCompactSingleLine ? 'is-compact' : ''}`.trim()}
      role={tooltip.pinned ? 'region' : 'tooltip'}
      aria-label={tooltip.pinned ? 'Link details' : undefined}
      data-testid="edge-tooltip"
      data-state={state}
      aria-hidden={state === 'closing' ? true : undefined}
      data-pinned={tooltip.pinned ? 'true' : undefined}
      style={{ left: `${pos.left}px`, top: `${pos.top}px` }}
      onClick={(e) => e.stopPropagation()}
      onMouseDown={(e) => e.stopPropagation()}
    >
      <div className="wb-edge-tooltip-head">
        <span className="wb-edge-tooltip-kind">
          <svg width="14" height="8" viewBox="0 0 14 8" aria-hidden="true">
            <line
              x1="0"
              y1="4"
              x2="14"
              y2="4"
              stroke={swatchColor}
              strokeWidth={semanticCat === 'supports' && !isBundle && !isPreviewAdd && !isPreviewRemove ? '1.6' : '2'}
              strokeDasharray={swatchDash}
              strokeLinecap={swatchLineCap}
            />
          </svg>
          {hasSentenceIds ? (
            <span className="wb-edge-tooltip-sentence" data-testid="edge-tooltip-sentence">
              {isPreviewAdd ? (
                <span className="wb-edge-tooltip-prefix">+ </span>
              ) : isPreviewRemove ? (
                <span className="wb-edge-tooltip-prefix">− </span>
              ) : null}
              <span className="wb-edge-tooltip-id wb-num">{tooltip.sourceId}</span>
              {' '}
              <span className="wb-edge-tooltip-rel">{sentenceVerb}</span>
              {' '}
              <span className="wb-edge-tooltip-id wb-num">{tooltip.targetId}</span>
            </span>
          ) : (
            <span className="wb-edge-tooltip-heading">
              <span>{heading}</span>
              {isBundle && tooltip.bundleSummary && (
                <span className="wb-edge-tooltip-count">{tooltip.bundleSummary}</span>
              )}
            </span>
          )}
        </span>
        {tooltip.pinned && (
          <button
            type="button"
            className="wb-edge-tooltip-close"
            aria-label="Close link details"
            title="Close"
            onClick={onClose}
          >
            <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path
                d="M3 3L9 9M9 3L3 9"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
            </svg>
          </button>
        )}
      </div>

      {isBundle ? (
        groupedBySource.length > 0 && (
          <div className="wb-edge-tooltip-groups" data-testid="edge-tooltip-groups">
            {groupedBySource.map((grp) => (
              <div key={grp.sourceId} className="wb-edge-tooltip-group">
                <div className="wb-edge-tooltip-src-head">
                  <span className="wb-edge-tooltip-src-title">
                    <MathText text={grp.sourceTitle} inlineOnly htmlOnly />
                  </span>
                </div>
                <ul className="wb-edge-tooltip-targets">
                  {grp.targets.map((p, idx) => {
                    const verb = formatBundleRelationTag(p.kind);
                    const cat = getEdgeSemanticCategory(p.kind);
                    return (
                      <li key={`${p.sourceId}-${p.targetId}-${idx}`} className="wb-edge-tooltip-target-row">
                        <span className={`wb-edge-rel-tag wb-edge-rel-${cat}`}>{verb}</span>
                        <span className="wb-edge-tooltip-target-title">
                          <MathText text={p.targetTitle} inlineOnly htmlOnly />
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
            {hiddenCount > 0 && (
              <div className="wb-edge-tooltip-more">+{hiddenCount} more</div>
            )}
          </div>
        )
      ) : (
        <>
          {showEndpointRows && (
            <div className="wb-edge-tooltip-endpoints" data-testid="edge-tooltip-endpoints">
              {tooltip.sourceTitle && (
                <div className="wb-edge-tooltip-endpoint-row">
                  <span className="wb-edge-tooltip-endpoint-label">From</span>
                  <span className="wb-edge-tooltip-endpoint-title">
                    <MathText text={tooltip.sourceTitle} inlineOnly htmlOnly />
                  </span>
                </div>
              )}
              {tooltip.targetTitle && (
                <div className="wb-edge-tooltip-endpoint-row">
                  <span className="wb-edge-tooltip-endpoint-label">To</span>
                  <span className="wb-edge-tooltip-endpoint-title">
                    <MathText text={tooltip.targetTitle} inlineOnly htmlOnly />
                  </span>
                </div>
              )}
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

const NODE_TYPES = {
  overviewCard: OverviewCardNode,
  topicContainer: TopicContainerNode,
  claimCard: ClaimCardNode,
};

const EDGE_TYPES = {
  causalEdge: CausalEdge,
};

const MINIMAP_STYLE = { width: 136, height: 84 } as const;
const MINIMAP_NODE_THRESHOLD = 15;
const PAN_ON_DRAG_PAN = [0, 1];
const PAN_ON_DRAG_SELECT = [1];
const FLOW_PRO_OPTIONS = { hideAttribution: true } as const;

function KnowledgeMapInner({
  graph,
  loading = false,
  loadError = null,
  onRetry,
  headerLeftSlot = null,
  headerActionSlot = null,
  transport,
  theme,
  focusRequest,
  onConsumeFocusRequest,
  onPatchAcceptedClaims,
  onRefreshGraph,
  onOpenComputeView,
}: KnowledgeMapViewProps) {
  const { zoomTo, getZoom, getViewport, setViewport, viewportInitialized } = useReactFlow();
  const updateNodeInternals = useUpdateNodeInternals();
  const shellRef = useRef<HTMLDivElement | null>(null);
  const workspaceRef = useRef<HTMLDivElement | null>(null);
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
  const [showZoomTuner, setShowZoomTuner] = useState<boolean>(() => isZoomTunerInitiallyEnabled());
  const [zoomCoeffs, setZoomCoeffs] = useState<ZoomTransitionCoefficients>(() =>
    loadStoredZoomCoeffs(),
  );
  const effectiveZoomCoeffs = showZoomTuner ? zoomCoeffs : DEFAULT_ZOOM_TRANSITION_COEFFICIENTS;
  const [acceptingClaimId, setAcceptingClaimId] = useState<string | null>(null);
  const [acceptingCleanBatch, setAcceptingCleanBatch] = useState(false);

  const [selectedClaimIds, setSelectedClaimIds] = useState<string[]>([]);
  const [selectedSectionIds, setSelectedSectionIds] = useState<string[]>([]);
  const [selectedEdgeIds, setSelectedEdgeIds] = useState<string[]>([]);
  const selectedNodeId = selectedClaimIds.length === 1 ? selectedClaimIds[0] : null;
  const setSelectedNodeId = useCallback((id: string | null) => {
    setSelectedSectionIds([]);
    setSelectedEdgeIds([]);
    setSelectedClaimIds(id ? [id] : []);
  }, []);
  const clearAllSelections = useCallback(() => {
    setSelectedClaimIds([]);
    setSelectedSectionIds([]);
    setSelectedEdgeIds([]);
  }, []);
  const selectedClaimIdSet = useMemo(() => new Set(selectedClaimIds), [selectedClaimIds]);
  const selectedSectionIdSet = useMemo(() => new Set(selectedSectionIds), [selectedSectionIds]);
  const selectedEdgeIdSet = useMemo(() => new Set(selectedEdgeIds), [selectedEdgeIds]);

  const [dragMode, setDragMode] = useState<CanvasDragMode>(() => loadStoredDragMode());
  const [spacePanning, setSpacePanning] = useState(false);
  const effectiveDragMode: CanvasDragMode = spacePanning ? 'pan' : dragMode;
  const handleSetDragMode = useCallback((next: CanvasDragMode) => {
    setDragMode(next);
    saveStoredDragMode(next);
  }, []);
  const [marqueeSelection, setMarqueeSelection] = useState<MarqueeSelection | null>(null);
  const isMarqueeDraggingRef = useRef(false);
  const marqueeBoxRef = useRef<HTMLDivElement | null>(null);
  const marqueeRectRef = useRef<{
    left: number;
    top: number;
    width: number;
    height: number;
  } | null>(null);
  const justFinishedMarqueeRef = useRef<number>(0);
  const [batchBusy, setBatchBusy] = useState(false);
  const [linkDialog, setLinkDialog] = useState<LinkDialogState>(null);
  const [linkDialogBusy, setLinkDialogBusy] = useState(false);
  const [linkDialogError, setLinkDialogError] = useState<string | null>(null);

  const hoveredNodeIdRef = useRef<string | null>(null);
  const [focusedClusterId, setFocusedClusterId] = useState<string | null>(null);
  const hoveredClusterIdRef = useRef<string | null>(null);
  const hoveredEdgeStateRef = useRef<HoveredEdgeState>(null);
  const focusStoreRef = useRef<FocusConeStore | null>(null);
  if (focusStoreRef.current === null) {
    focusStoreRef.current = createFocusConeStore(DEFAULT_FOCUS_CONE_STATE);
  }
  const focusStore = focusStoreRef.current;
  const focusBaseRef = useRef<FocusConeBase | null>(null);

  const syncFocusStoreFromHover = useCallback(() => {
    const base = focusBaseRef.current;
    if (!base) return;
    focusStore.setState(
      buildFocusConeState(base, {
        hoveredNodeId: hoveredNodeIdRef.current,
        hoveredClusterId: hoveredClusterIdRef.current,
        hoveredEdgeState: hoveredEdgeStateRef.current,
      }),
    );
  }, [focusStore]);

  const setHoveredNode = useCallback(
    (next: string | null) => {
      if (hoveredNodeIdRef.current === next) return;
      hoveredNodeIdRef.current = next;
      const base = focusBaseRef.current;
      if (
        base &&
        base.activeMode !== 'macro' &&
        base.selectedNodeId === null &&
        base.selectedClaimIds.length < 2 &&
        base.selectedEdgeIds.length < 2
      ) {
        syncFocusStoreFromHover();
      }
    },
    [syncFocusStoreFromHover],
  );

  const setHoveredCluster = useCallback(
    (next: string | null) => {
      if (hoveredClusterIdRef.current === next) return;
      hoveredClusterIdRef.current = next;
      syncFocusStoreFromHover();
    },
    [syncFocusStoreFromHover],
  );

  const setHoveredEdge = useCallback(
    (next: HoveredEdgeState) => {
      if (hoveredEdgeStatesEqual(hoveredEdgeStateRef.current, next)) return;
      hoveredEdgeStateRef.current = next;
      syncFocusStoreFromHover();
    },
    [syncFocusStoreFromHover],
  );

  const clearHoverState = useCallback(
    (opts?: { node?: boolean; cluster?: boolean; edge?: boolean }) => {
      const clearNode = opts?.node ?? true;
      const clearCluster = opts?.cluster ?? true;
      const clearEdge = opts?.edge ?? true;
      let changed = false;
      if (clearNode && hoveredNodeIdRef.current !== null) {
        hoveredNodeIdRef.current = null;
        changed = true;
      }
      if (clearCluster && hoveredClusterIdRef.current !== null) {
        hoveredClusterIdRef.current = null;
        changed = true;
      }
      if (clearEdge && hoveredEdgeStateRef.current !== null) {
        hoveredEdgeStateRef.current = null;
        changed = true;
      }
      if (changed) {
        syncFocusStoreFromHover();
      }
    },
    [syncFocusStoreFromHover],
  );
  const [edgeTooltip, setEdgeTooltip] = useState<EdgeTooltipState | null>(null);
  const [showArchived, setShowArchived] = useState<boolean>(false);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [hoveredFilter, setHoveredFilter] = useState<FilterHighlightKind | null>(null);
  const [collapsedClusters, setCollapsedClusters] = useState<Set<string>>(() => new Set());
  const [showMinimap, setShowMinimap] = useState(false);
  const [showLegend, setShowLegend] = useState(false);
  const [activePopover, setActivePopover] = useState<HeaderPopover>('none');
  const [changesPreview, setChangesPreview] = useState<ChangesPreviewTarget>(null);
  const [applyingPrId, setApplyingPrId] = useState<string | null>(null);
  const [applyingPrMode, setApplyingPrMode] = useState<'normal' | 'editorial' | null>(null);
  const [dismissingPrId, setDismissingPrId] = useState<string | null>(null);
  const [refreshingPrId, setRefreshingPrId] = useState<string | null>(null);
  const [prRefreshNotices, setPrRefreshNotices] = useState<Record<string, ProposalRefreshNotice>>({});
  const [revertingChangeId, setRevertingChangeId] = useState<string | null>(null);
  const [prError, setPrError] = useState<string | null>(null);
  const [lightboxFigure, setLightboxFigure] = useState<LightboxFigure | null>(null);
  const [presentedLightbox, setPresentedLightbox] = useState<LightboxFigure | null>(null);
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

  const [inspectorWidth, setInspectorWidth] = useState<number>(() => loadStoredInspectorWidth());
  const [isResizingInspector, setIsResizingInspector] = useState(false);
  const inspectorWidthRef = useRef<number>(inspectorWidth);
  inspectorWidthRef.current = inspectorWidth;
  const inspectorDragRef = useRef<{ startX: number; startWidth: number } | null>(null);

  const [modeLayouts, setModeLayouts] = useState<Record<ZoomTier, ComputedMapLayout> | null>(null);
  const [layoutError, setLayoutError] = useState<string | null>(null);
  const [layoutAttempt, setLayoutAttempt] = useState(0);
  const [canvasSize, setCanvasSize] = useState<{ width: number; height: number }>({
    width: 0,
    height: 0,
  });
  const [workspaceWidth, setWorkspaceWidth] = useState<number>(0);
  const workspaceWidthRef = useRef<number>(workspaceWidth);
  workspaceWidthRef.current = workspaceWidth;
  const cameraReady = viewportInitialized && canvasSize.width > 0 && canvasSize.height > 0;

  const clusterCount = modeLayouts?.meso.clusterCount ?? 0;
  const rawActiveTier: ZoomTier = detailMode === 'auto' ? autoTier : detailMode;
  const effectiveMode: ZoomTier =
    rawActiveTier === 'macro' && clusterCount < 2 ? 'meso' : rawActiveTier;
  const prevAnimatedModeRef = useRef<ZoomTier>(effectiveMode);
  const activeLayout = modeLayouts ? modeLayouts[effectiveMode] : null;

  const didInitialFitRef = useRef(false);
  const userMovedViewportRef = useRef(false);
  const prevNodeCountRef = useRef(0);
  const prevClusterCountRef = useRef(0);
  const prevFilterKeyRef = useRef<string>('all|all');
  const pendingFitClusterRef = useRef<string | null>(null);
  const pendingCenterClaimIdRef = useRef<string | null>(null);
  const pendingDetailedFocusClusterRef = useRef<string | null>(null);
  const pendingFrameProposalIdRef = useRef<string | null>(null);
  const lastFramedProposalIdRef = useRef<string | null>(null);
  const pendingCameraRef = useRef<{ cam: ViewportTransform; duration: number } | null>(null);
  const preparedFocusSeqRef = useRef(0);
  const legendBtnRef = useRef<HTMLButtonElement | null>(null);
  const legendPopoverRef = useRef<HTMLElement | null>(null);
  const snapCooldownUntilRef = useRef<number>(0);
  const suppressSelectAllUntilRef = useRef<number>(0);
  const lastPointerClientRef = useRef<{ clientX: number; clientY: number } | null>(null);

  const canvasSizeRef = useRef(canvasSize);
  const stageOriginRef = useRef<{ left: number; top: number }>({ left: 0, top: 0 });
  const detailModeRef = useRef<DetailMode>(detailMode);
  const effectiveModeRef = useRef<ZoomTier>(effectiveMode);
  const focusedClusterIdRef = useRef<string | null>(focusedClusterId);
  const modeLayoutsRef = useRef<Record<ZoomTier, ComputedMapLayout> | null>(modeLayouts);
  const inspectorOpenRef = useRef<boolean>(false);
  const mapFitAllZoomRef = useRef<number>(0.6);
  const overviewFitAllZoomRef = useRef<number>(0.75);
  const zoomCoeffsRef = useRef<ZoomTransitionCoefficients>(effectiveZoomCoeffs);

  canvasSizeRef.current = canvasSize;
  detailModeRef.current = detailMode;
  effectiveModeRef.current = effectiveMode;
  focusedClusterIdRef.current = focusedClusterId;
  modeLayoutsRef.current = modeLayouts;
  inspectorOpenRef.current = Boolean(selectedNodeId);
  zoomCoeffsRef.current = effectiveZoomCoeffs;

  const handleChangeZoomCoeffs = useCallback((next: ZoomTransitionCoefficients) => {
    zoomCoeffsRef.current = next;
    setZoomCoeffs(next);
    saveStoredZoomCoeffs(next);
  }, []);

  const handleToggleZoomTuner = useCallback((force?: boolean) => {
    setShowZoomTuner((prev) => {
      const next = typeof force === 'boolean' ? force : !prev;
      saveZoomTunerEnabled(next);
      return next;
    });
  }, []);

  useEffect(() => {
    if (clusterCount < 2 && modeLayouts) {
      if (detailMode === 'macro') setDetailMode('meso');
      if (autoTier === 'macro') setAutoTier('meso');
    }
  }, [detailMode, autoTier, clusterCount, modeLayouts]);

  useEffect(() => {
    const workspaceEl = workspaceRef.current;
    const canvasEl = canvasRef.current;
    if (!workspaceEl && !canvasEl) return;

    const measure = () => {
      const nextCanvasW = canvasEl?.clientWidth ?? 0;
      const nextCanvasH = canvasEl?.clientHeight ?? 0;
      const nextWorkspaceW = workspaceEl?.clientWidth ?? nextCanvasW;
      const originTarget = flowStageRef.current ?? canvasEl;
      if (originTarget) {
        const r = originTarget.getBoundingClientRect();
        stageOriginRef.current = { left: r.left, top: r.top };
      }
      workspaceWidthRef.current = nextWorkspaceW;
      setWorkspaceWidth((prev) => (prev === nextWorkspaceW ? prev : nextWorkspaceW));
      setCanvasSize((prev) =>
        prev.width === nextCanvasW && prev.height === nextCanvasH
          ? prev
          : { width: nextCanvasW, height: nextCanvasH },
      );
    };
    measure();

    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(measure);
    if (workspaceEl) ro.observe(workspaceEl);
    if (canvasEl && canvasEl !== workspaceEl) ro.observe(canvasEl);
    return () => ro.disconnect();
  }, []);

  const resolveClampedInspectorWidth = useCallback((rawWidth: number, totalWidth: number): number => {
    const upperByViewport =
      totalWidth > 0
        ? Math.max(INSPECTOR_MIN_WIDTH_PX, Math.min(INSPECTOR_MAX_WIDTH_PX, Math.round(totalWidth * 0.48)))
        : INSPECTOR_MAX_WIDTH_PX;
    return clamp(rawWidth, INSPECTOR_MIN_WIDTH_PX, upperByViewport);
  }, []);

  const effectiveInspectorWidth = useMemo(
    () => resolveClampedInspectorWidth(inspectorWidth, workspaceWidth),
    [inspectorWidth, workspaceWidth, resolveClampedInspectorWidth],
  );

  const getViewportMetrics = useCallback(
    (willHaveInspector: boolean): ViewportMetrics => {
      const sz = canvasSizeRef.current;
      const totalW = workspaceWidthRef.current || sz.width;
      const height = Math.max(260, sz.height);
      if (willHaveInspector === inspectorOpenRef.current) {
        // Canvas element already reflects its genuine flex-split box width.
        return {
          shellWidth: Math.max(320, sz.width),
          height,
          inspectorWidth: 0,
        };
      }
      if (willHaveInspector) {
        const nextInspW = resolveClampedInspectorWidth(inspectorWidthRef.current, totalW);
        return {
          shellWidth: Math.max(320, totalW),
          height,
          inspectorWidth: nextInspW,
        };
      }
      return {
        shellWidth: Math.max(320, totalW),
        height,
        inspectorWidth: 0,
      };
    },
    [resolveClampedInspectorWidth],
  );

  const handleInspectorSashPointerDown = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      if (ev.button !== 0) return;
      ev.preventDefault();
      ev.currentTarget.setPointerCapture(ev.pointerId);
      inspectorDragRef.current = {
        startX: ev.clientX,
        startWidth: resolveClampedInspectorWidth(inspectorWidthRef.current, workspaceWidthRef.current),
      };
      setIsResizingInspector(true);
    },
    [resolveClampedInspectorWidth],
  );

  const handleInspectorSashPointerMove = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      const drag = inspectorDragRef.current;
      if (!drag) return;
      const delta = drag.startX - ev.clientX;
      const next = resolveClampedInspectorWidth(drag.startWidth + delta, workspaceWidthRef.current);
      inspectorWidthRef.current = next;
      setInspectorWidth(next);
    },
    [resolveClampedInspectorWidth],
  );

  const handleInspectorSashPointerUp = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      if (!inspectorDragRef.current) return;
      inspectorDragRef.current = null;
      if (ev.currentTarget.hasPointerCapture(ev.pointerId)) {
        ev.currentTarget.releasePointerCapture(ev.pointerId);
      }
      setIsResizingInspector(false);
      saveStoredInspectorWidth(inspectorWidthRef.current);
    },
    [],
  );

  const handleResetInspectorWidth = useCallback(() => {
    const next = resolveClampedInspectorWidth(INSPECTOR_DEFAULT_WIDTH_PX, workspaceWidthRef.current);
    inspectorWidthRef.current = next;
    setInspectorWidth(next);
    saveStoredInspectorWidth(next);
  }, [resolveClampedInspectorWidth]);

  const handleInspectorSashKeyDown = useCallback(
    (ev: ReactKeyboardEvent<HTMLDivElement>) => {
      const step = ev.shiftKey ? 40 : 16;
      if (ev.key === 'ArrowLeft') {
        ev.preventDefault();
        const next = resolveClampedInspectorWidth(
          inspectorWidthRef.current + step,
          workspaceWidthRef.current,
        );
        inspectorWidthRef.current = next;
        setInspectorWidth(next);
        saveStoredInspectorWidth(next);
      } else if (ev.key === 'ArrowRight') {
        ev.preventDefault();
        const next = resolveClampedInspectorWidth(
          inspectorWidthRef.current - step,
          workspaceWidthRef.current,
        );
        inspectorWidthRef.current = next;
        setInspectorWidth(next);
        saveStoredInspectorWidth(next);
      } else if (ev.key === 'Home') {
        ev.preventDefault();
        handleResetInspectorWidth();
      }
    },
    [resolveClampedInspectorWidth, handleResetInspectorWidth],
  );

  const zoomLimits = useMemo(() => {
    const metrics = getViewportMetrics(Boolean(selectedNodeId));
    const mesoLimits = computeTierZoomLimits(
      'meso',
      modeLayouts?.meso.bounds ?? null,
      metrics,
      detailMode !== 'auto',
    );
    const macroLimits = computeTierZoomLimits(
      'macro',
      modeLayouts?.macro.bounds ?? null,
      metrics,
      detailMode !== 'auto',
    );
    mapFitAllZoomRef.current = mesoLimits.fitAllZoom;
    overviewFitAllZoomRef.current = macroLimits.fitAllZoom;
    const activeLimits = computeTierZoomLimits(
      effectiveMode,
      activeLayout?.bounds ?? null,
      metrics,
      detailMode !== 'auto',
    );
    return {
      ...activeLimits,
      mapFitAllZoom: mesoLimits.fitAllZoom,
    };
  }, [effectiveMode, activeLayout, modeLayouts, detailMode, selectedNodeId, canvasSize, getViewportMetrics]);

  const commitCamera = useCallback(
    (cam: ViewportTransform, duration: number) => {
      snapCooldownUntilRef.current = Date.now() + Math.max(SNAP_COOLDOWN_MS, duration + 160);
      return setViewport(cam, { duration });
    },
    [setViewport],
  );

  const scheduleModeTransition = useCallback(
    (nextMode: ZoomTier, nextCam: ViewportTransform | null, nextDetailMode?: DetailMode) => {
      const modeChanged = nextMode !== effectiveModeRef.current;
      effectiveModeRef.current = nextMode;
      if (nextDetailMode !== undefined) {
        detailModeRef.current = nextDetailMode;
        setDetailMode(nextDetailMode);
      }
      if (nextDetailMode === 'auto' || (nextDetailMode === undefined && detailModeRef.current === 'auto')) {
        setAutoTier(nextMode);
      } else if (nextDetailMode === undefined) {
        detailModeRef.current = nextMode;
        setDetailMode(nextMode);
      }

      if (modeChanged) {
        if (hoverClearTimerRef.current !== null) {
          window.clearTimeout(hoverClearTimerRef.current);
          hoverClearTimerRef.current = null;
        }
        setContextMenu(null);
        clearHoverState();
        snapCooldownUntilRef.current = Date.now() + SNAP_COOLDOWN_MS;
        if (nextCam) {
          pendingCameraRef.current = { cam: nextCam, duration: 0 };
        }
      } else if (nextCam) {
        commitCamera(nextCam, 240);
      }
    },
    [commitCamera, clearHoverState],
  );

  const evaluateAutoZoomTransition = useCallback(
    (vp: ViewportTransform) => {
      if (detailModeRef.current !== 'auto') return false;
      if (Date.now() < snapCooldownUntilRef.current) return false;
      const layouts = modeLayoutsRef.current;
      if (!layouts) return false;

      const curTier = effectiveModeRef.current;
      const canMacro = layouts.meso.clusterCount >= 2;
      const activeCoeffs = zoomCoeffsRef.current;
      const nextTier = resolveNextAutoTier(
        vp.zoom,
        curTier,
        mapFitAllZoomRef.current,
        canMacro,
        activeCoeffs,
      );
      if (nextTier === curTier) return false;

      const nextLayout = layouts[nextTier];
      const metrics = getViewportMetrics(inspectorOpenRef.current);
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
        coeffs: activeCoeffs,
      });

      const nextCam =
        computeAnchoredCamera(anchor, nextLayout, nextZoom, metrics) ??
        computeModeFitCamera(nextTier, nextLayout, metrics);
      if (nextTier === 'macro') {
        focusedClusterIdRef.current = null;
        setFocusedClusterId(null);
      }
      scheduleModeTransition(nextTier, nextCam, 'auto');
      return true;
    },
    [getViewportMetrics, scheduleModeTransition],
  );

  useLayoutEffect(() => {
    const modeChanged = prevAnimatedModeRef.current !== effectiveMode;
    if (modeChanged) {
      prevAnimatedModeRef.current = effectiveMode;
      flowStageRef.current?.animate?.([{ opacity: 0.28 }, { opacity: 1 }], {
        duration: 140,
        easing: 'ease-out',
      });
    }
    const pending = pendingCameraRef.current;
    if (!pending || !cameraReady) return;
    pendingCameraRef.current = null;
    void commitCamera(pending.cam, pending.duration);
  }, [effectiveMode, modeLayouts, cameraReady, commitCamera]);

  const cancelPendingFocus = useCallback(() => {
    pendingFitClusterRef.current = null;
    pendingCenterClaimIdRef.current = null;
    pendingDetailedFocusClusterRef.current = null;
    if (focusRequest) {
      onConsumeFocusRequest?.(focusRequest.seq);
    }
  }, [focusRequest, onConsumeFocusRequest]);

  const activeWorkByClaim = useMemo(() => {
    const nodeStatusById = new Map<string, string>();
    for (const n of graph?.nodes ?? []) {
      nodeStatusById.set(n.id, effectiveStatusOf(n).toLowerCase());
    }
    return groupActiveWorkByClaim(graph?.active_work, nodeStatusById);
  }, [graph?.active_work, graph?.nodes]);

  const activeClaimIdsKey = useMemo(
    () => Array.from(activeWorkByClaim.keys()).sort().join(','),
    [activeWorkByClaim],
  );
  const graphRef = useRef<GraphData | null>(graph);
  graphRef.current = graph;
  const activeWorkByClaimRef = useRef<ReadonlyMap<string, WorkActivityItem[]>>(activeWorkByClaim);
  activeWorkByClaimRef.current = activeWorkByClaim;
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
      setModeLayouts(null);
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
      if (isMarqueeDraggingRef.current) return;
      cancelHoverClear();
      if (claimId !== null) {
        setHoveredNode(claimId);
        return;
      }
      hoverClearTimerRef.current = window.setTimeout(() => {
        hoverClearTimerRef.current = null;
        setHoveredNode(null);
      }, 160);
    },
    [cancelHoverClear, setHoveredNode],
  );

  const handleHoverCluster = useCallback(
    (clusterId: string | null) => {
      if (isMarqueeDraggingRef.current) return;
      setHoveredCluster(clusterId);
    },
    [setHoveredCluster],
  );

  const handleHoverClaimEdge = useCallback(
    (entering: boolean) => {
      if (isMarqueeDraggingRef.current) return;
      cancelHoverClear();
      if (!entering) {
        hoverClearTimerRef.current = window.setTimeout(() => {
          hoverClearTimerRef.current = null;
          setHoveredNode(null);
        }, 160);
      }
    },
    [cancelHoverClear, setHoveredNode],
  );

  const coreOrderById = useMemo(() => {
    const derived = computeDerivedCoreOrder(graph?.nodes ?? [], graph?.edges ?? []);
    const merged = new Map<string, number>(derived);
    for (const n of graph?.nodes ?? []) {
      if (
        normalizeClaimPriority(n.priority) === 'core' &&
        typeof n.core_order === 'number' &&
        Number.isFinite(n.core_order) &&
        n.core_order > 0
      ) {
        merged.set(n.id, Math.round(n.core_order));
      }
    }
    return merged;
  }, [graph?.nodes, graph?.edges]);

  const priorityStats = useMemo(() => {
    const raw = graph?.nodes ?? [];
    let core = 0;
    let supporting = 0;
    let archived = 0;
    for (const n of raw) {
      const p = normalizeClaimPriority(n.priority);
      if (p === 'core') core += 1;
      else if (p === 'archived') archived += 1;
      else supporting += 1;
    }
    return { core, supporting, archived, total: raw.length };
  }, [graph]);

  useEffect(() => {
    if (showArchived && priorityStats.archived === 0) {
      setShowArchived(false);
    }
  }, [showArchived, priorityStats.archived]);

  const priorityScopedNodes = useMemo(() => {
    const raw = graph?.nodes ?? [];
    return raw.filter((n) => {
      const p = normalizeClaimPriority(n.priority);
      if (p === 'archived' && !showArchived) return false;
      return true;
    });
  }, [graph, showArchived]);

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
      active: activeClaimCount,
      accepted: priorityScopedNodes.filter((n) => effectiveStatusOf(n) === 'accepted').length,
      draft: priorityScopedNodes.filter((n) => effectiveStatusOf(n) === 'draft').length,
      stale: priorityScopedNodes.filter((n) => effectiveStatusOf(n) === 'stale').length,
      refuted: priorityScopedNodes.filter((n) => effectiveStatusOf(n) === 'refuted').length,
      superseded: priorityScopedNodes.filter((n) => effectiveStatusOf(n) === 'superseded').length,
    }),
    [priorityScopedNodes, activeClaimCount],
  );

  const cleanDraftIds = useMemo(
    () =>
      priorityScopedNodes
        .filter(
          (n) =>
            normalizeClaimKind(n.kind) !== 'question' &&
            effectiveStatusOf(n) === 'draft' &&
            resolveClaimCrosscheck(n)?.outcome === 'clean',
        )
        .map((n) => n.id),
    [priorityScopedNodes],
  );

  const effectiveStatusFilter =
    statusFilter === 'all'
      ? 'all'
      : statusFilter === 'active'
        ? activeClaimCount > 0
          ? 'active'
          : 'all'
        : priorityScopedNodes.some((n) => effectiveStatusOf(n) === statusFilter)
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
      if (prio === 'archived' && !showArchived) {
        setShowArchived(true);
      }
      if (
        effectiveStatusFilter !== 'all' &&
        (effectiveStatusFilter === 'active'
          ? !activeWorkByClaim.has(target.id)
          : effectiveStatusOf(target) !== effectiveStatusFilter)
      ) {
        setStatusFilter('all');
      }
    },
    [graph, showArchived, effectiveStatusFilter, activeWorkByClaim],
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
    if (effectiveModeRef.current === 'macro') {
      scheduleModeTransition('meso', null);
    }
  }, [focusRequest, graph, ensureNodeVisibleInFilters, onConsumeFocusRequest, scheduleModeTransition]);

  const filteredNodes = useMemo(() => {
    if (effectiveStatusFilter === 'all') return priorityScopedNodes;
    if (effectiveStatusFilter === 'active') {
      return priorityScopedNodes.filter((n) => activeWorkByClaim.has(n.id));
    }
    return priorityScopedNodes.filter((n) => effectiveStatusOf(n) === effectiveStatusFilter);
  }, [priorityScopedNodes, effectiveStatusFilter, activeWorkByClaim]);

  useEffect(() => {
    if (selectedClaimIds.length === 0) return;
    const valid = new Set(filteredNodes.map((n) => n.id));
    const kept = selectedClaimIds.filter((id) => valid.has(id));
    if (kept.length !== selectedClaimIds.length) {
      setSelectedClaimIds(kept);
      if (
        selectedClaimIds.length === 1 &&
        kept.length === 0 &&
        focusRequest &&
        preparedFocusSeqRef.current === focusRequest.seq
      ) {
        onConsumeFocusRequest?.(focusRequest.seq);
      }
    }
  }, [filteredNodes, selectedClaimIds, focusRequest, onConsumeFocusRequest]);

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

  const activeFilterKey = `${showArchived ? 'arch' : 'noarch'}|${effectiveStatusFilter}`;

  useEffect(() => {
    if (!graph) return;
    let cancelled = false;
    setLayoutError(null);
    computeAllModeLayouts(filteredNodes, filteredEdges, {
      collapsedClusters,
      filterKey: activeFilterKey,
      activeClaimIds,
      coreOrderById,
      previousLayouts: modeLayoutsRef.current,
    })
      .then((res) => {
        if (!cancelled) {
          setModeLayouts(res);
          setLayoutError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setModeLayouts(null);
          setLayoutError(
            err instanceof Error ? err.message : 'Unable to arrange Knowledge Map',
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [
    graph,
    filteredNodes,
    filteredEdges,
    collapsedClusters,
    activeFilterKey,
    activeClaimIds,
    coreOrderById,
    layoutAttempt,
  ]);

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
        targetLayout.mode === 'micro'
          ? DETAILED_FOCUS_ZOOM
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

  const canShowMinimap =
    filteredNodes.length >= MINIMAP_NODE_THRESHOLD && effectiveMode !== 'macro';
  const minimapVisible = showMinimap && canShowMinimap;

  const computeFullFitForMode = useCallback(
    (mode: ZoomTier, layouts: Record<ZoomTier, ComputedMapLayout>, inspectorOpen: boolean) => {
      const metrics = getViewportMetrics(inspectorOpen);
      return computeModeFitCamera(mode, layouts[mode], metrics, { showMinimap: minimapVisible });
    },
    [getViewportMetrics, minimapVisible],
  );

  const commitFullFit = useCallback(
    (
      mode: ZoomTier,
      layouts: Record<ZoomTier, ComputedMapLayout>,
      inspectorOpen: boolean,
      duration: number,
    ) => {
      const cam = computeFullFitForMode(mode, layouts, inspectorOpen);
      const microToMesoThreshold = resolveAutoZoomThresholds(
        mapFitAllZoomRef.current,
        zoomCoeffsRef.current,
      ).microToMeso;
      if (cam && detailModeRef.current === 'auto' && mode === 'micro' && cam.zoom < microToMesoThreshold) {
        const mesoCam = computeFullFitForMode('meso', layouts, inspectorOpen);
        if (mesoCam) {
          scheduleModeTransition('meso', null, 'auto');
          return commitCamera(mesoCam, 0);
        }
      }
      return cam ? commitCamera(cam, duration) : Promise.resolve(false);
    },
    [computeFullFitForMode, scheduleModeTransition, commitCamera],
  );

  useEffect(() => {
    if (filteredNodes.length === 0) {
      didInitialFitRef.current = false;
      prevNodeCountRef.current = 0;
      prevClusterCountRef.current = 0;
      prevFilterKeyRef.current = '';
      return;
    }
    if (!modeLayouts || !cameraReady) return;
    const layout = modeLayouts[effectiveMode];
    if (!layout || (layout.containers.length === 0 && layout.claims.length === 0)) return;
    if (layout.filterKey !== activeFilterKey) return;

    const layoutNodeCount = modeLayouts.meso.claims.length;
    const layoutClusterCount = modeLayouts.meso.clusterCount;
    const filterChanged = prevFilterKeyRef.current !== layout.filterKey;
    const rememberLayout = () => {
      prevNodeCountRef.current = layoutNodeCount;
      prevClusterCountRef.current = layoutClusterCount;
      prevFilterKeyRef.current = layout.filterKey;
    };

    if (
      focusedClusterIdRef.current &&
      !layout.containers.some((c) => c.id === focusedClusterIdRef.current)
    ) {
      focusedClusterIdRef.current = null;
      setFocusedClusterId(null);
    }

    if (focusRequest) {
      const claimLayout = effectiveMode === 'micro' ? modeLayouts.micro : modeLayouts.meso;
      if (
        selectedNodeId !== focusRequest.id ||
        !claimLayout.claims.some((c) => c.id === focusRequest.id)
      ) {
        return;
      }
      pendingFitClusterRef.current = null;
      pendingCenterClaimIdRef.current = null;
      pendingDetailedFocusClusterRef.current = null;
      let raf2 = 0;
      const raf1 = requestAnimationFrame(() => {
        raf2 = requestAnimationFrame(() => {
          const isInitial = !didInitialFitRef.current;
          const cam = computeClaimCenterCamera(claimLayout, focusRequest.id, {
            inspectorOpen: true,
            zoomOverride: claimLayout.mode === 'micro' ? DETAILED_FOCUS_ZOOM : 0.86,
          });
          if (!cam) return;
          const consume = () => {
            rememberLayout();
            onConsumeFocusRequest?.(focusRequest.seq);
          };
          if (isInitial) {
            void commitCamera(cam, 0).then((committed) => {
              if (!committed) return;
              didInitialFitRef.current = true;
              consume();
            });
          } else {
            void commitCamera(cam, 240);
            consume();
          }
        });
      });
      return () => {
        cancelAnimationFrame(raf1);
        cancelAnimationFrame(raf2);
      };
    }

    if (!didInitialFitRef.current) {
      const raf = requestAnimationFrame(() => {
        void commitFullFit(effectiveMode, modeLayouts, Boolean(selectedNodeId), 0).then((committed) => {
          if (!committed) return;
          didInitialFitRef.current = true;
          rememberLayout();
        });
      });
      return () => cancelAnimationFrame(raf);
    }

    // Continuous live expansion auto-fit: whenever nodes or sections grow and the user
    // has not manually panned/zoomed since mount, smoothly refit the updated layout bounds.
    const graphGrew =
      !userMovedViewportRef.current &&
      prevNodeCountRef.current > 0 &&
      (layoutNodeCount > prevNodeCountRef.current ||
        layoutClusterCount > prevClusterCountRef.current);
    if (
      graphGrew &&
      !pendingCenterClaimIdRef.current &&
      !pendingDetailedFocusClusterRef.current &&
      !pendingFitClusterRef.current
    ) {
      const raf = requestAnimationFrame(() => {
        if (userMovedViewportRef.current) return;
        rememberLayout();
        void commitFullFit(effectiveMode, modeLayouts, Boolean(selectedNodeId), 220);
      });
      return () => cancelAnimationFrame(raf);
    }

    rememberLayout();

    if (pendingCenterClaimIdRef.current) {
      const targetId = pendingCenterClaimIdRef.current;
      if (layout.claims.some((c) => c.id === targetId)) {
        pendingCenterClaimIdRef.current = null;
        const raf = requestAnimationFrame(() => {
          const cam = computeClaimCenterCamera(layout, targetId, {
            inspectorOpen: true,
            zoomOverride:
              layout.mode === 'micro' ? DETAILED_FOCUS_ZOOM : clamp(getZoom(), 0.72, 1.0),
          });
          if (cam) commitCamera(cam, 240);
        });
        return () => cancelAnimationFrame(raf);
      }
    }

    if (pendingDetailedFocusClusterRef.current) {
      const targetClusterId = pendingDetailedFocusClusterRef.current;
      const detailedLayout = modeLayouts.micro;
      const targetContainer = detailedLayout.containers.find((c) => c.id === targetClusterId);
      if (!targetContainer) {
        pendingDetailedFocusClusterRef.current = null;
      } else if (
        !targetContainer.collapsed &&
        detailedLayout.claims.some((c) => c.parentId === targetClusterId)
      ) {
        pendingDetailedFocusClusterRef.current = null;
        const raf = requestAnimationFrame(() => {
          const metrics = getViewportMetrics(Boolean(selectedNodeId));
          const cam = computeClusterFitCamera(targetContainer, metrics);
          commitCamera(cam, 240);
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
        void commitFullFit(effectiveMode, modeLayouts, Boolean(selectedNodeId), 220);
      });
      return () => cancelAnimationFrame(raf);
    }
  }, [
    filteredNodes.length,
    modeLayouts,
    cameraReady,
    effectiveMode,
    activeFilterKey,
    selectedNodeId,
    focusRequest,
    onConsumeFocusRequest,
    computeClaimCenterCamera,
    commitFullFit,
    commitCamera,
    getViewportMetrics,
    getZoom,
  ]);

  const closePopover = useCallback(() => {
    setActivePopover('none');
    setChangesPreview(null);
    pendingFrameProposalIdRef.current = null;
  }, []);

  useEffect(() => {
    const isEditableElement = (el: EventTarget | null): boolean =>
      el instanceof HTMLElement &&
      (el.tagName === 'INPUT' ||
        el.tagName === 'TEXTAREA' ||
        el.tagName === 'SELECT' ||
        el.isContentEditable);

    // Clear any delayed host/Electron Edit -> Select All text highlight right after Cmd/Ctrl+A.
    const onSelectionChange = () => {
      if (performance.now() > suppressSelectAllUntilRef.current) return;
      if (isEditableElement(document.activeElement)) return;
      const sel = window.getSelection();
      if (sel && !sel.isCollapsed) {
        sel.removeAllRanges();
      }
    };
    const clearSelectAllSuppression = () => {
      suppressSelectAllUntilRef.current = 0;
    };

    const onKeyDown = (e: KeyboardEvent) => {
      const isEditing =
        isEditableElement(e.target) || isEditableElement(document.activeElement);

      if (e.altKey && e.shiftKey && !e.ctrlKey && !e.metaKey && e.code === 'KeyZ' && !isEditing) {
        e.preventDefault();
        e.stopPropagation();
        handleToggleZoomTuner();
        return;
      }

      if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        e.stopPropagation();
        setLightboxFigure(null);
        closePopover();
        setSearchOpen((prev) => !prev);
        setSearchActiveIdx(0);
        return;
      }

      if (e.key === '/' && !isEditing && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        e.stopPropagation();
        setLightboxFigure(null);
        closePopover();
        setSearchOpen(true);
        setSearchActiveIdx(0);
        return;
      }

      if (e.code === 'Space' && !isEditing && !e.metaKey && !e.ctrlKey && !e.altKey) {
        if (
          confirmDelete === null &&
          sectionDialog === null &&
          linkDialog === null &&
          lightboxFigure === null &&
          !searchOpen
        ) {
          e.preventDefault();
          e.stopPropagation();
          if (!e.repeat) setSpacePanning(true);
        }
        return;
      }

      if (
        !isEditing &&
        !e.metaKey &&
        !e.ctrlKey &&
        !e.altKey &&
        confirmDelete === null &&
        sectionDialog === null &&
        linkDialog === null &&
        lightboxFigure === null &&
        !searchOpen
      ) {
        const lowerKey = e.key.toLowerCase();
        if (lowerKey === 'v') {
          e.preventDefault();
          e.stopPropagation();
          handleSetDragMode('select');
          return;
        }
        if (lowerKey === 'h') {
          e.preventDefault();
          e.stopPropagation();
          handleSetDragMode('pan');
          return;
        }
      }

      if (
        (e.metaKey || e.ctrlKey) &&
        !e.altKey &&
        !e.shiftKey &&
        e.key.toLowerCase() === 'a' &&
        !isEditing &&
        confirmDelete === null &&
        sectionDialog === null &&
        linkDialog === null &&
        lightboxFigure === null &&
        !searchOpen &&
        activePopover === 'none'
      ) {
        e.preventDefault();
        e.stopPropagation();
        suppressSelectAllUntilRef.current = performance.now() + 250;
        window.getSelection()?.removeAllRanges();
        setContextMenu(null);
        setEdgeTooltip(null);
        const curLayout = modeLayoutsRef.current?.[effectiveModeRef.current];
        if (effectiveModeRef.current === 'macro' && curLayout) {
          setSelectedClaimIds([]);
          setSelectedEdgeIds([]);
          setSelectedSectionIds(curLayout.containers.map((c) => c.id));
        } else if (curLayout) {
          setSelectedSectionIds([]);
          setSelectedEdgeIds([]);
          setSelectedClaimIds(curLayout.claims.map((c) => c.id));
        }
        return;
      }

      if (e.key === 'Escape') {
        if (linkDialog !== null) {
          e.preventDefault();
          if (!linkDialogBusy) setLinkDialog(null);
          return;
        }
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
        if (showLegend) {
          e.preventDefault();
          setShowLegend(false);
          return;
        }
        if (edgeTooltip?.pinned) {
          e.preventDefault();
          setEdgeTooltip(null);
          return;
        }
        if (edgeTooltip !== null) {
          setEdgeTooltip(null);
        }
        if (isEditing) return;
        if (
          selectedClaimIds.length > 0 ||
          selectedSectionIds.length > 0 ||
          selectedEdgeIds.length > 0
        ) {
          cancelPendingFocus();
          clearAllSelections();
        } else if (focusedClusterIdRef.current !== null) {
          focusedClusterIdRef.current = null;
          setFocusedClusterId(null);
        }
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.code === 'Space') {
        setSpacePanning(false);
      }
    };
    const onWindowBlur = () => {
      setSpacePanning(false);
    };
    // Listen on document capture so handled shortcuts (e.g. Cmd/Ctrl+A) stop before
    // VS Code's window bubble listener relays `did-keydown` -> `execCommand('selectAll')`,
    // while still yielding to window-capture overlays (ContextMenu, MapSelectionBar, Lightbox).
    document.addEventListener('keydown', onKeyDown, true);
    document.addEventListener('selectionchange', onSelectionChange);
    document.addEventListener('pointerdown', clearSelectAllSuppression, true);
    window.addEventListener('keyup', onKeyUp);
    window.addEventListener('blur', onWindowBlur);
    return () => {
      document.removeEventListener('keydown', onKeyDown, true);
      document.removeEventListener('selectionchange', onSelectionChange);
      document.removeEventListener('pointerdown', clearSelectAllSuppression, true);
      window.removeEventListener('keyup', onKeyUp);
      window.removeEventListener('blur', onWindowBlur);
    };
  }, [
    linkDialog,
    linkDialogBusy,
    confirmDelete,
    confirmDeleteBusy,
    sectionDialog,
    sectionDialogBusy,
    lightboxFigure,
    searchOpen,
    activePopover,
    showLegend,
    edgeTooltip,
    selectedClaimIds.length,
    selectedSectionIds.length,
    selectedEdgeIds.length,
    clearAllSelections,
    handleSetDragMode,
    cancelPendingFocus,
    closePopover,
    handleToggleZoomTuner,
  ]);

  useEffect(() => {
    if (!showLegend) return;
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as globalThis.Node | null;
      if (!target) return;
      if (legendPopoverRef.current?.contains(target)) return;
      if (legendBtnRef.current?.contains(target)) return;
      setShowLegend(false);
    };
    document.addEventListener('pointerdown', onPointerDown, true);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown, true);
    };
  }, [showLegend]);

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
  }, [effectiveMode, activeFilterKey]);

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
    (clusterId: string, ev?: ReactMouseEvent) => {
      cancelPendingFocus();
      const layouts = modeLayoutsRef.current;
      if (!layouts) return;

      const isModifier = Boolean(ev && (ev.metaKey || ev.ctrlKey));
      const isShift = Boolean(ev && ev.shiftKey);

      if (isModifier) {
        closePopover();
        setContextMenu(null);
        setEdgeTooltip(null);
        setSelectedClaimIds([]);
        setSelectedEdgeIds([]);
        setSelectedSectionIds((prev) =>
          prev.includes(clusterId) ? prev.filter((id) => id !== clusterId) : [...prev, clusterId],
        );
        return;
      }

      if (isShift && effectiveModeRef.current !== 'macro') {
        closePopover();
        setContextMenu(null);
        setEdgeTooltip(null);
        const curLayout = layouts[effectiveModeRef.current];
        const container = curLayout.containers.find((c) => c.id === clusterId);
        const memberIds = container ? container.summary.nodeIds : [];
        if (memberIds.length > 0) {
          setSelectedSectionIds([]);
          setSelectedEdgeIds([]);
          setSelectedClaimIds((prev) => Array.from(new Set([...prev, ...memberIds])));
        }
        return;
      }

      clearAllSelections();

      const targetMode: ZoomTier =
        effectiveModeRef.current === 'macro' ? 'meso' : effectiveModeRef.current;
      const targetLayout = layouts[targetMode];
      const container = targetLayout.containers.find((c) => c.id === clusterId);
      if (!container) return;

      focusedClusterIdRef.current = clusterId;
      setFocusedClusterId(clusterId);
      setHoveredCluster(null);

      if (container.collapsed) {
        pendingFitClusterRef.current = clusterId;
        if (effectiveModeRef.current === 'macro') {
          scheduleModeTransition('meso', null);
        }
        setCollapsedClusters((prev) => {
          const next = new Set(prev);
          next.delete(clusterId);
          return next;
        });
        return;
      }

      const metrics = getViewportMetrics(inspectorOpenRef.current);
      const cam = computeClusterFitCamera(container, metrics);

      if (effectiveModeRef.current === 'macro') {
        scheduleModeTransition('meso', cam);
      } else {
        commitCamera(cam, 260);
      }
    },
    [
      cancelPendingFocus,
      clearAllSelections,
      closePopover,
      commitCamera,
      getViewportMetrics,
      scheduleModeTransition,
      setHoveredCluster,
    ],
  );

  const handleClickClaimCard = useCallback(
    (claimId: string, ev?: ReactMouseEvent) => {
      cancelPendingFocus();
      closePopover();
      setContextMenu(null);
      setEdgeTooltip(null);

      const isMultiToggle = Boolean(ev && (ev.metaKey || ev.ctrlKey || ev.shiftKey));
      if (isMultiToggle) {
        setSelectedSectionIds([]);
        setSelectedEdgeIds([]);
        setSelectedClaimIds((prev) =>
          prev.includes(claimId) ? prev.filter((id) => id !== claimId) : [...prev, claimId],
        );
        return;
      }

      setSelectedNodeId(claimId);

      const layouts = modeLayoutsRef.current;
      const curLayout = layouts ? layouts[effectiveModeRef.current] : null;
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
      const totalW = workspaceWidthRef.current || canvasSizeRef.current.width;
      const nextInspW = resolveClampedInspectorWidth(inspectorWidthRef.current, totalW);
      const safePan = computeInspectorSafePan(
        absRect,
        getViewport(),
        Math.max(320, totalW),
        nextInspW,
      );
      if (safePan) {
        commitCamera(safePan, 220);
      }
    },
    [
      cancelPendingFocus,
      closePopover,
      commitCamera,
      getViewport,
      resolveClampedInspectorWidth,
      setSelectedNodeId,
    ],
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
          relationLabel: edgeData.bundleHeading || edgeData.labelText,
          bundleSummary: edgeData.bundleSummary,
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
          sentenceVerb: edgeData.sentenceVerb,
          sourceId: edgeData.flowSourceId,
          targetId: edgeData.flowTargetId,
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
      if (isMarqueeDraggingRef.current) return;
      const coords = getCanvasPointerCoords(ev);
      const next = buildEdgeTooltipPayload(edgeData, coords, false);
      if (!next) return;
      setEdgeTooltip((prev) => (prev?.pinned ? prev : next));
    },
    [getCanvasPointerCoords, buildEdgeTooltipPayload],
  );

  const handleEdgeTooltipMove = useCallback(
    (ev: ReactMouseEvent, edgeData: CausalEdgeData) => {
      if (isMarqueeDraggingRef.current) return;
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

  const formatAcpiraFallbackToast = useCallback((baseMessage: string, reason?: string): string => {
    const cleanReason = (reason ?? '').trim();
    if (!cleanReason) return baseMessage;
    let prefix: string | null = null;
    if (/no matching.*session/i.test(cleanReason)) {
      prefix = 'No open Acpira session for this workspace';
    } else if (
      /bridge.*not installed|not installed.*bridge|lemmata acpira bridge.*(?:not installed|missing|unavailable)/i.test(
        cleanReason,
      )
    ) {
      prefix = 'Install Lemmata Acpira Bridge locally';
    }
    if (!prefix) return baseMessage;
    if (baseMessage.startsWith('Acpira offline · ')) {
      return `${prefix} · ${baseMessage.slice('Acpira offline · '.length)}`;
    }
    return `${prefix} · ${baseMessage}`;
  }, []);

  const deliverToAcpiraOrCopy = useCallback(
    async (
      method: 'acpira.quote' | 'acpira.crosscheck',
      params: Record<string, unknown>,
      fallbackText: string,
      messages: { delivered: string; copied: string; failed: string },
    ) => {
      let delivered = false;
      let failureReason: string | undefined;
      try {
        const res = await transport.call<{ delivered?: boolean; reason?: string }>(method, params);
        delivered = Boolean(res?.delivered);
        if (!delivered && typeof res?.reason === 'string') {
          failureReason = res.reason;
        }
      } catch {
        delivered = false;
      }
      if (delivered) {
        showToast(messages.delivered, 'ok');
        return;
      }
      const copied = await transport.copyText(fallbackText);
      const baseMessage = copied ? messages.copied : messages.failed;
      showToast(
        formatAcpiraFallbackToast(baseMessage, failureReason),
        copied ? 'neutral' : 'warn',
      );
    },
    [transport, showToast, formatAcpiraFallbackToast],
  );

  const revertChangeByIdRef = useRef<
    ((changeId: string, successMessage: string) => Promise<void>) | null
  >(null);

  const handleQuoteText = useCallback(
    (
      text: string,
      subjectLabel: string,
      claimIds?: string[],
      quoteMeta?: Record<string, unknown>,
    ) => {
      const params: Record<string, unknown> = { text };
      if (claimIds && claimIds.length > 0) {
        params.claim_ids = claimIds;
      }
      if (quoteMeta) {
        params.quote = quoteMeta;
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
      handleQuoteText(formatInlineClaimQuote(claim), claim.id, [claim.id], {
        kind: 'claim',
        id: claim.id,
      });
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
    (studyId?: string | null, subTab?: ComputeSubTab) => {
      if (onOpenComputeView) {
        onOpenComputeView(studyId, subTab);
        return;
      }
      if (transport.openView) {
        void transport.openView('compute', { studyId: studyId ?? undefined, subTab });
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

  const handleCrosscheckClaim = useCallback(
    async (claim: GraphNode, mode: 'crosscheck' | 'revise' = 'crosscheck') => {
      const existingCc = resolveClaimCrosscheck(claim);
      const isRevise = mode === 'revise';
      const lines = [
        isRevise
          ? `Revise claim [${claim.id}] to resolve cross-check discrepancy: ${claim.title}`
          : `Cross-check claim [${claim.id}]: ${claim.title}`,
        `Kind: ${formatClaimKindLabel(claim.kind)} | Status: ${formatNodeStatusLabel(claim)} | Section: ${getNodeClusterLabel(claim)}`,
      ];
      const summary = selectCardTakeawayText(claim);
      if (summary) {
        lines.push(`Summary: ${summary}`);
      }
      if (isRevise && existingCc?.note) {
        lines.push(`Discrepancy: ${existingCc.note}`);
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
        isRevise
          ? `Investigate the cross-check discrepancy above and improve or correct claim [${claim.id}] (and its underlying derivation, code, or data if needed). Update the claim via record_claims(...) — or propose_knowledge_refactor if it is accepted/protected — and record the updated crosscheck outcome once resolved.`
          : `Independently cross-check the underlying derivation, code, or data against the claim statement, units/conventions, parameter regime, and attached figure labels/captions (re-derive, test a limiting case, or spot-check numerically rather than trusting prose; flag undefined jargon/abbreviations, raw code identifiers, or uncaptioned/ambiguous axes and controls). Record the result with record_claims(claims=[{"id": "${claim.id}", "crosscheck": {"outcome": "clean"|"discrepancy", "note": "..."}}]). Cross-checking does not auto-accept the claim; if wording, figure captions, or data need fixing, also record or propose the correction.`,
      );
      const prompt = lines.join('\n');

      await deliverToAcpiraOrCopy(
        'acpira.crosscheck',
        { prompt, claim_id: claim.id },
        prompt,
        isRevise
          ? {
              delivered: `Opened revision chat for ${claim.id} in Acpira`,
              copied: 'Acpira offline · copied revision prompt',
              failed: 'Acpira offline · unable to copy revision prompt',
            }
          : {
              delivered: `Opened cross-check chat for ${claim.id} in Acpira`,
              copied: 'Acpira offline · copied cross-check prompt',
              failed: 'Acpira offline · unable to copy cross-check prompt',
            },
      );
    },
    [deliverToAcpiraOrCopy],
  );

  const handleAcceptClaim = useCallback(
    async (claim: GraphNode) => {
      if (acceptingClaimId !== null) return;
      if (!canAcceptClaim(claim)) return;
      setAcceptingClaimId(claim.id);
      try {
        const res = await transport.call<{
          claim_id: string;
          status: string;
          change_id?: string;
          confirmed_staleness?: boolean;
          cleared_indirect?: string[];
        }>('kg.accept_claim', { claim_id: claim.id });
        const cleared = Array.isArray(res?.cleared_indirect) ? res.cleared_indirect : [];
        onPatchAcceptedClaims?.([claim.id], cleared);
        if (res?.confirmed_staleness) {
          showToast(
            cleared.length > 0
              ? `Accepted ${claim.id} (${cleared.length} downstream ${cleared.length === 1 ? 'claim' : 'claims'} kept accepted)`
              : `Accepted ${claim.id}`,
            'ok',
          );
        } else {
          showToast(`Accepted ${claim.id}`, 'ok');
        }
        void onRefreshGraph();
      } catch (err) {
        showToast(err instanceof Error ? err.message : `Unable to accept ${claim.id}`, 'warn');
      } finally {
        setAcceptingClaimId(null);
      }
    },
    [acceptingClaimId, transport, onPatchAcceptedClaims, onRefreshGraph, showToast],
  );

  const handleMarkClaimStale = useCallback(
    async (claim: GraphNode) => {
      try {
        const report = await transport.call<{
          directly_affected?: string[];
          indirectly_affected?: string[];
          transitively_affected?: string[];
        }>('kg.mark_claim_stale', { claim_id: claim.id });
        await onRefreshGraph();
        const directSet = new Set<string>(report?.directly_affected ?? []);
        directSet.delete(claim.id);
        if (Array.isArray(report?.indirectly_affected)) {
          const indirectSet = new Set<string>(report.indirectly_affected);
          indirectSet.delete(claim.id);
          for (const id of directSet) indirectSet.delete(id);
          const directCount = directSet.size;
          const indirectCount = indirectSet.size;
          let msg = `Marked ${claim.id} stale`;
          if (directCount > 0 && indirectCount > 0) {
            msg = `Marked ${claim.id} stale (${directCount} direct, ${indirectCount} waiting downstream)`;
          } else if (directCount > 0) {
            msg = `Marked ${claim.id} stale (${directCount} direct downstream)`;
          } else if (indirectCount > 0) {
            msg = `Marked ${claim.id} stale (${indirectCount} waiting downstream)`;
          }
          showToast(msg, 'warn');
        } else {
          const downstream = new Set<string>([
            ...directSet,
            ...(report?.transitively_affected ?? []),
          ]);
          downstream.delete(claim.id);
          showToast(
            downstream.size > 0
              ? `Marked ${claim.id} stale (${downstream.size} downstream flagged)`
              : `Marked ${claim.id} stale`,
            'warn',
          );
        }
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
        {
          kind: 'section',
          index: String(sectionIndex),
          label,
        },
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

  const handleOpenSectionInDetailed = useCallback(
    (clusterId: string) => {
      cancelPendingFocus();
      setContextMenu(null);
      const layouts = modeLayoutsRef.current;
      if (!layouts) return;

      focusedClusterIdRef.current = clusterId;
      setFocusedClusterId(clusterId);
      clearHoverState({ node: false, cluster: true, edge: true });

      if (collapsedClusters.has(clusterId)) {
        pendingDetailedFocusClusterRef.current = clusterId;
        scheduleModeTransition('micro', null);
        setCollapsedClusters((prev) => {
          const next = new Set(prev);
          next.delete(clusterId);
          return next;
        });
        return;
      }

      const container = layouts.micro.containers.find((c) => c.id === clusterId);
      const metrics = getViewportMetrics(inspectorOpenRef.current);
      const cam = container
        ? computeClusterFitCamera(container, metrics)
        : computeModeFitCamera('micro', layouts.micro, metrics, { showMinimap: minimapVisible });
      scheduleModeTransition('micro', cam);
    },
    [
      cancelPendingFocus,
      clearHoverState,
      collapsedClusters,
      getViewportMetrics,
      minimapVisible,
      scheduleModeTransition,
    ],
  );

  const handleQuoteEdge = useCallback(
    (edge: GraphEdge, relationLabel: string) => {
      const { flowSource, flowTarget } = orientEdgeForFlow(edge);
      void handleQuoteText(
        formatInlineEdgeQuote(flowSource, flowTarget, relationLabel),
        `link ${flowSource} → ${flowTarget}`,
        [flowSource, flowTarget],
        {
          kind: 'edge',
          source: flowSource,
          target: flowTarget,
          relation: relationLabel,
        },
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
        const res = await transport.call<{
          deleted_id?: string;
          removed_edges?: number;
          change_id?: string;
        }>('kg.delete_claim', { claim_id: confirmDelete.claim.id });
        if (selectedNodeId === confirmDelete.claim.id) {
          setSelectedNodeId(null);
        }
        await onRefreshGraph();
        setConfirmDelete(null);
        const cid = res?.change_id;
        showToast(
          `Deleted ${confirmDelete.claim.id}`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(cid, `Restored ${confirmDelete.claim.id}`),
              }
            : undefined,
        );
      } else if (confirmDelete.kind === 'claims-batch') {
        const ids = confirmDelete.claims.map((c) => c.id);
        const res = await transport.call<{
          deleted_ids?: string[];
          removed_edges?: number;
          change_id?: string;
        }>('kg.delete_claims', { claim_ids: ids });
        clearAllSelections();
        await onRefreshGraph();
        setConfirmDelete(null);
        const count = Array.isArray(res?.deleted_ids) ? res.deleted_ids.length : ids.length;
        const cid = res?.change_id;
        showToast(
          `Deleted ${formatClaimCount(count)}`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(
                    cid,
                    `Restored ${formatClaimCount(count)}`,
                  ),
              }
            : undefined,
        );
      } else if (confirmDelete.kind === 'edges-batch') {
        const edgePayload = confirmDelete.edges.map((item) => ({
          source: item.edge.source,
          target: item.edge.target,
          kind: item.edge.kind,
        }));
        const res = await transport.call<{ removed_count?: number; change_id?: string }>(
          'kg.remove_edges',
          { edges: edgePayload },
        );
        clearAllSelections();
        await onRefreshGraph();
        setConfirmDelete(null);
        const count =
          typeof res?.removed_count === 'number' ? res.removed_count : edgePayload.length;
        const cid = res?.change_id;
        showToast(
          `Removed ${formatLinkCount(count)}`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(
                    cid,
                    `Restored ${formatLinkCount(count)}`,
                  ),
              }
            : undefined,
        );
      } else {
        const res = await transport.call<{ change_id?: string }>('kg.remove_edge', {
          source: confirmDelete.edge.source,
          target: confirmDelete.edge.target,
          kind: confirmDelete.edge.kind,
        });
        await onRefreshGraph();
        setConfirmDelete(null);
        const cid = res?.change_id;
        showToast(
          `Removed ${confirmDelete.relationLabel} link`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(cid, 'Restored link'),
              }
            : undefined,
        );
      }
    } catch (err) {
      setConfirmDeleteError(err instanceof Error ? err.message : 'Unable to complete deletion');
    } finally {
      setConfirmDeleteBusy(false);
    }
  }, [
    confirmDelete,
    confirmDeleteBusy,
    transport,
    selectedNodeId,
    setSelectedNodeId,
    clearAllSelections,
    onRefreshGraph,
    showToast,
  ]);

  const handleOpenNewSectionDialog = useCallback((claim: GraphNode) => {
    setSectionDialogError(null);
    setSectionDialogInput('');
    setSectionDialog({ kind: 'new-section', claim });
  }, []);

  const handleOpenNewSectionBatchDialog = useCallback((claims: GraphNode[]) => {
    if (claims.length === 0) return;
    setSectionDialogError(null);
    setSectionDialogInput('');
    setSectionDialog({ kind: 'new-section-batch', claims });
  }, []);

  const handleOpenRenameSectionDialog = useCallback((oldCluster: string, sectionIndex: number) => {
    setSectionDialogError(null);
    setSectionDialogInput(oldCluster);
    setSectionDialog({ kind: 'rename-section', oldCluster, sectionIndex });
  }, []);

  const handleOpenMergeSectionsDialog = useCallback((selSections: SelectedSectionSummary[]) => {
    if (selSections.length < 2) return;
    const defaultTarget = selSections[0]?.label ?? '';
    const claimCount = new Set(selSections.flatMap((s) => s.claimIds)).size;
    setSectionDialogError(null);
    setSectionDialogInput(defaultTarget);
    setSectionDialog({
      kind: 'merge-sections',
      sourceLabels: selSections.map((s) => s.label),
      claimCount,
      defaultTarget,
    });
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
      } else if (sectionDialog.kind === 'new-section-batch') {
        const ids = sectionDialog.claims.map((c) => c.id);
        const res = await transport.call<{ updated_ids?: string[]; change_id?: string | null }>(
          'kg.move_claims_section',
          { claim_ids: ids, cluster: trimmed },
        );
        await onRefreshGraph();
        setSectionDialog(null);
        const count = Array.isArray(res?.updated_ids) ? res.updated_ids.length : ids.length;
        const cid = res?.change_id;
        showToast(
          `Moved ${formatClaimCount(count)} to ${trimmed}`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(
                    cid,
                    `Reverted move of ${formatClaimCount(count)}`,
                  ),
              }
            : undefined,
        );
      } else if (sectionDialog.kind === 'merge-sections') {
        const res = await transport.call<{ updated_count?: number; change_id?: string | null }>(
          'kg.merge_sections',
          { source_clusters: sectionDialog.sourceLabels, target_cluster: trimmed },
        );
        clearAllSelections();
        await onRefreshGraph();
        setSectionDialog(null);
        const count = typeof res?.updated_count === 'number' ? res.updated_count : 0;
        const cid = res?.change_id;
        showToast(
          `Merged ${sectionDialog.sourceLabels.length} sections into ${trimmed} (${formatClaimCount(count)})`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(cid, 'Reverted section merge'),
              }
            : undefined,
        );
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
          if (hoveredClusterIdRef.current === oldClusterId) {
            setHoveredCluster(newClusterId);
          }
        }
        setSectionDialog(null);
        showToast(`Renamed section to ${trimmed}`, 'ok');
      }
    } catch (err) {
      setSectionDialogError(err instanceof Error ? err.message : 'Unable to update section');
    } finally {
      setSectionDialogBusy(false);
    }
  }, [
    sectionDialog,
    sectionDialogBusy,
    sectionDialogInput,
    transport,
    clearAllSelections,
    onRefreshGraph,
    setHoveredCluster,
    showToast,
  ]);

  // ── Batch claim, section, and edge handlers ──
  const handleQuoteClaimsBatch = useCallback(
    (claims: GraphNode[]) => {
      if (claims.length === 0) return;
      if (claims.length === 1) {
        handleQuoteClaim(claims[0]);
        return;
      }
      const inlineList = claims.map((c) => formatInlineClaimQuote(c)).join(', ');
      handleQuoteText(
        inlineList,
        formatClaimCount(claims.length),
        claims.map((c) => c.id),
      );
    },
    [handleQuoteClaim, handleQuoteText],
  );

  const handleCrosscheckClaimsBatch = useCallback(
    async (
      claims: GraphNode[],
      mode: 'crosscheck' | 'revise' = 'crosscheck',
      options?: { heading?: string; foundationFirst?: boolean },
    ) => {
      if (claims.length === 0) return;
      if (claims.length === 1 && !options?.heading) {
        await handleCrosscheckClaim(claims[0], mode);
        return;
      }
      const isRevise = mode === 'revise';
      const lines: string[] = [
        options?.heading ??
          (isRevise
            ? `Revise ${claims.length} claims to resolve cross-check discrepancies:`
            : `Cross-check ${claims.length} claims:`),
      ];
      claims.forEach((claim, idx) => {
        const existingCc = resolveClaimCrosscheck(claim);
        lines.push('');
        lines.push(`${idx + 1}. [${claim.id}] ${claim.title}`);
        lines.push(
          `   Kind: ${formatClaimKindLabel(claim.kind)} | Status: ${formatNodeStatusLabel(claim)} | Section: ${getNodeClusterLabel(claim)}`,
        );
        const summary = selectCardTakeawayText(claim);
        if (summary) {
          lines.push(`   Summary: ${summary}`);
        }
        if (isRevise && existingCc?.note) {
          lines.push(`   Discrepancy: ${existingCc.note}`);
        }
        const sources = selectSourceArtifacts(claim.artifacts ?? []).filter((art) =>
          Boolean(resolveArtifactOpenTarget(art)),
        );
        if (sources.length > 0) {
          lines.push('   Sources:');
          for (const art of sources) {
            const rawPath = resolveArtifactOpenTarget(art);
            const range =
              art.line_start && art.line_start > 0
                ? art.line_end && art.line_end > art.line_start
                  ? `:${art.line_start}-${art.line_end}`
                  : `:${art.line_start}`
                : '';
            const anchor = (art.anchor ?? '').trim() ? ` (${art.anchor!.trim()})` : '';
            lines.push(`   - ${rawPath}${range}${anchor}`);
          }
        }
      });
      lines.push('');
      lines.push(
        isRevise
          ? `Investigate the cross-check discrepancies above and improve or correct each claim (and its underlying derivation, code, or data if needed). Where your environment supports subagents, consider spawning parallel subagents (for example, one per independent claim or closely related group) to divide the work efficiently, though you may handle tightly coupled or quick claims sequentially. Update each claim via record_claims(...) — or propose_knowledge_refactor for accepted/protected claims — and record the updated crosscheck outcome once resolved.`
          : options?.foundationFirst
            ? `Independently cross-check each claim above in foundation-to-downstream order against its underlying derivation, code, or data, verifying the exact statement, units/conventions, parameter regime, and attached figure labels/captions (re-derive, test a limiting case, or spot-check numerically rather than trusting prose; flag undefined jargon/abbreviations, raw code identifiers, or uncaptioned/ambiguous axes and controls). Where your environment supports subagents, consider spawning parallel subagents for independent claims at the same layer while checking prerequisites before claims that rely on them. Record each result individually with record_claims(claims=[{"id": "<claim_id>", "crosscheck": {"outcome": "clean"|"discrepancy", "note": "..."}}]). Cross-checking does not auto-accept claims; if wording, figure captions, or data need fixing, also record or propose the correction.`
            : `Independently cross-check each claim above against its underlying derivation, code, or data, verifying the exact statement, units/conventions, parameter regime, and attached figure labels/captions (re-derive, test a limiting case, or spot-check numerically rather than trusting prose; flag undefined jargon/abbreviations, raw code identifiers, or uncaptioned/ambiguous axes and controls). Where your environment supports subagents, consider spawning parallel subagents (for example, one per claim or closely related group) to divide the verification work efficiently, though you may verify tightly coupled or quick claims sequentially. Record each result individually with record_claims(claims=[{"id": "<claim_id>", "crosscheck": {"outcome": "clean"|"discrepancy", "note": "..."}}]). Cross-checking does not auto-accept claims; if wording, figure captions, or data need fixing, also record or propose the correction.`,
      );
      const prompt = lines.join('\n');
      const ids = claims.map((c) => c.id);

      await deliverToAcpiraOrCopy(
        'acpira.crosscheck',
        { prompt, claim_id: ids[0], claim_ids: ids },
        prompt,
        isRevise
          ? {
              delivered: `Opened revision chat for ${formatClaimCount(ids.length)} in Acpira`,
              copied: 'Acpira offline · copied revision prompt',
              failed: 'Acpira offline · unable to copy revision prompt',
            }
          : {
              delivered: `Opened cross-check chat for ${formatClaimCount(ids.length)} in Acpira`,
              copied: 'Acpira offline · copied cross-check prompt',
              failed: 'Acpira offline · unable to copy cross-check prompt',
            },
      );
    },
    [handleCrosscheckClaim, deliverToAcpiraOrCopy],
  );

  const handleCrosscheckUpstreamClaims = useCallback(
    async (claim: GraphNode, upstreamClaims: GraphNode[]) => {
      if (upstreamClaims.length === 0) return;
      await handleCrosscheckClaimsBatch(upstreamClaims, 'crosscheck', {
        heading: `Cross-check ${formatClaimCount(upstreamClaims.length)} for [${claim.id}] ${claim.title} (ordered foundation → downstream):`,
        foundationFirst: true,
      });
    },
    [handleCrosscheckClaimsBatch],
  );

  const handleCrosscheckSectionClaims = useCallback(
    async (label: string, uncheckedClaims: GraphNode[]) => {
      if (uncheckedClaims.length === 0) return;
      if (uncheckedClaims.length === 1) {
        await handleCrosscheckClaim(uncheckedClaims[0], 'crosscheck');
        return;
      }
      await handleCrosscheckClaimsBatch(uncheckedClaims, 'crosscheck', {
        heading: `Cross-check ${formatClaimCount(uncheckedClaims.length)} unchecked in section "${label}" (ordered foundation → downstream):`,
        foundationFirst: true,
      });
    },
    [handleCrosscheckClaim, handleCrosscheckClaimsBatch],
  );

  const handleCrosscheckSectionsUnchecked = useCallback(
    async (selSections: SelectedSectionSummary[], uncheckedClaims: GraphNode[]) => {
      if (uncheckedClaims.length === 0) return;
      const label =
        selSections.length === 1
          ? selSections[0].label
          : `${selSections.length} sections`;
      await handleCrosscheckSectionClaims(label, uncheckedClaims);
    },
    [handleCrosscheckSectionClaims],
  );

  const handleAcceptClaimsBatch = useCallback(
    async (claims: GraphNode[]) => {
      if (batchBusy || claims.length === 0) return;
      const ids = claims.map((c) => c.id);
      setBatchBusy(true);
      try {
        const res = await transport.call<{
          accepted_ids?: string[];
          cleared_indirect?: string[];
          change_id?: string | null;
        }>('kg.accept_claims', { claim_ids: ids });
        const acceptedIds = Array.isArray(res?.accepted_ids) ? res.accepted_ids : ids;
        const clearedIndirect = Array.isArray(res?.cleared_indirect) ? res.cleared_indirect : [];
        onPatchAcceptedClaims?.(acceptedIds, clearedIndirect);
        const count = acceptedIds.length;
        const cid = res?.change_id;
        showToast(
          `Accepted ${formatClaimCount(count)}`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(
                    cid,
                    `Reverted accept (${formatClaimCount(count)})`,
                  ),
              }
            : undefined,
        );
        void onRefreshGraph();
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Unable to accept selected claims', 'warn');
      } finally {
        setBatchBusy(false);
      }
    },
    [batchBusy, transport, onPatchAcceptedClaims, onRefreshGraph, showToast],
  );

  const handleMarkClaimsStaleBatch = useCallback(
    async (claims: GraphNode[]) => {
      if (batchBusy || claims.length === 0) return;
      const ids = claims.map((c) => c.id);
      setBatchBusy(true);
      try {
        const res = await transport.call<{
          marked_ids?: string[];
          directly_affected?: string[];
          indirectly_affected?: string[];
          change_id?: string | null;
        }>('kg.mark_claims_stale', { claim_ids: ids });
        await onRefreshGraph();
        const marked = Array.isArray(res?.marked_ids) ? res.marked_ids : ids;
        const markedSet = new Set(marked);
        const downstream = new Set([
          ...(res?.directly_affected ?? []),
          ...(res?.indirectly_affected ?? []),
        ]);
        for (const m of markedSet) downstream.delete(m);
        const suffix = downstream.size > 0 ? ` (${downstream.size} downstream flagged)` : '';
        const cid = res?.change_id;
        showToast(
          `Marked ${formatClaimCount(marked.length)} stale${suffix}`,
          'warn',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(
                    cid,
                    `Reverted mark stale (${formatClaimCount(marked.length)})`,
                  ),
              }
            : undefined,
        );
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : 'Unable to mark selected claims stale',
          'warn',
        );
      } finally {
        setBatchBusy(false);
      }
    },
    [batchBusy, transport, onRefreshGraph, showToast],
  );

  const handleMoveClaimsSectionBatch = useCallback(
    async (claims: GraphNode[], cluster: string) => {
      if (batchBusy || claims.length === 0) return;
      const ids = claims.map((c) => c.id);
      setBatchBusy(true);
      try {
        const res = await transport.call<{ updated_ids?: string[]; change_id?: string | null }>(
          'kg.move_claims_section',
          { claim_ids: ids, cluster },
        );
        await onRefreshGraph();
        const count = Array.isArray(res?.updated_ids) ? res.updated_ids.length : ids.length;
        const cid = res?.change_id;
        showToast(
          `Moved ${formatClaimCount(count)} to ${cluster}`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(
                    cid,
                    `Reverted move of ${formatClaimCount(count)}`,
                  ),
              }
            : undefined,
        );
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Unable to move selected claims', 'warn');
      } finally {
        setBatchBusy(false);
      }
    },
    [batchBusy, transport, onRefreshGraph, showToast],
  );

  const handleSetClaimsRoleBatch = useCallback(
    async (claims: GraphNode[], priority: ClaimPriority) => {
      if (batchBusy || claims.length === 0) return;
      const ids = claims.map((c) => c.id);
      setBatchBusy(true);
      try {
        const res = await transport.call<{ updated_ids?: string[]; change_id?: string | null }>(
          'kg.set_claims_role',
          { claim_ids: ids, priority },
        );
        await onRefreshGraph();
        const count = Array.isArray(res?.updated_ids) ? res.updated_ids.length : ids.length;
        const cid = res?.change_id;
        showToast(
          `Set ${formatClaimCount(count)} role to ${formatClaimPriorityLabel(priority)}`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () =>
                  void revertChangeByIdRef.current?.(
                    cid,
                    `Reverted role update (${formatClaimCount(count)})`,
                  ),
              }
            : undefined,
        );
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Unable to update role', 'warn');
      } finally {
        setBatchBusy(false);
      }
    },
    [batchBusy, transport, onRefreshGraph, showToast],
  );

  const handleCopyClaimIdsBatch = useCallback(
    async (claims: GraphNode[]) => {
      const ids = claims.map((c) => c.id);
      const ok = await transport.copyText(ids.join(', '));
      showToast(
        ok ? `Copied ${ids.length} claim ${ids.length === 1 ? 'ID' : 'IDs'}` : 'Unable to copy IDs',
        ok ? 'ok' : 'warn',
      );
    },
    [transport, showToast],
  );

  const handleRequestDeleteClaimsBatch = useCallback(
    (claims: GraphNode[]) => {
      if (claims.length === 0) return;
      if (claims.length === 1) {
        handleRequestDeleteClaim(claims[0]);
        return;
      }
      const idSet = new Set(claims.map((c) => c.id));
      const connectedEdgeCount = (graph?.edges ?? []).filter(
        (e) => idSet.has(e.source) || idSet.has(e.target),
      ).length;
      setConfirmDeleteError(null);
      setConfirmDelete({ kind: 'claims-batch', claims, connectedEdgeCount });
    },
    [graph?.edges, handleRequestDeleteClaim],
  );

  const handleOpenLinkClaimsDialog = useCallback((source: GraphNode, target: GraphNode) => {
    setLinkDialogError(null);
    setLinkDialog({ source, target });
  }, []);

  const handleSubmitLinkDialog = useCallback(
    async (payload: { sourceId: string; targetId: string; kind: LinkEdgeKind; note: string }) => {
      if (linkDialogBusy) return;
      setLinkDialogBusy(true);
      setLinkDialogError(null);
      try {
        const res = await transport.call<{ change_id?: string | null }>('kg.add_edge', {
          source: payload.sourceId,
          target: payload.targetId,
          kind: payload.kind,
          note: payload.note,
        });
        await onRefreshGraph();
        setLinkDialog(null);
        const cid = res?.change_id;
        showToast(
          `Linked ${payload.sourceId} (${formatEdgeKind(payload.kind)}) ${payload.targetId}`,
          'ok',
          cid
            ? {
                label: 'Undo',
                onClick: () => void revertChangeByIdRef.current?.(cid, 'Removed added link'),
              }
            : undefined,
        );
      } catch (err) {
        setLinkDialogError(err instanceof Error ? err.message : 'Unable to create link');
      } finally {
        setLinkDialogBusy(false);
      }
    },
    [linkDialogBusy, transport, onRefreshGraph, showToast],
  );

  const handleSelectAllInSection = useCallback(
    (claimIds: string[], isMacro: boolean) => {
      if (claimIds.length === 0) return;
      cancelPendingFocus();
      setContextMenu(null);
      setEdgeTooltip(null);
      setSelectedSectionIds([]);
      setSelectedEdgeIds([]);
      setSelectedClaimIds(Array.from(new Set(claimIds)));
      if (isMacro) {
        scheduleModeTransition('meso', null);
      }
    },
    [cancelPendingFocus, scheduleModeTransition],
  );

  const handleQuoteSectionsBatch = useCallback(
    (selSections: SelectedSectionSummary[]) => {
      if (selSections.length === 0) return;
      const text = selSections
        .map((s) => formatInlineSectionQuote(s.label, s.sectionIndex))
        .join(', ');
      const claimIds = Array.from(new Set(selSections.flatMap((s) => s.claimIds)));
      handleQuoteText(
        text,
        `${selSections.length} ${selSections.length === 1 ? 'section' : 'sections'}`,
        claimIds,
        {
          kind: 'sections',
          sections: selSections.map((s) => ({
            index: String(s.sectionIndex),
            label: s.label,
            claim_ids: s.claimIds,
          })),
        },
      );
    },
    [handleQuoteText],
  );

  const handleSelectSectionClaimsBatch = useCallback(
    (selSections: SelectedSectionSummary[]) => {
      const claimIds = Array.from(new Set(selSections.flatMap((s) => s.claimIds)));
      handleSelectAllInSection(claimIds, effectiveModeRef.current === 'macro');
    },
    [handleSelectAllInSection],
  );

  const handleToggleCollapseSectionsBatch = useCallback(
    (selSections: SelectedSectionSummary[], collapse: boolean) => {
      cancelPendingFocus();
      setCollapsedClusters((prev) => {
        const next = new Set(prev);
        for (const s of selSections) {
          if (collapse) next.add(s.clusterId);
          else next.delete(s.clusterId);
        }
        return next;
      });
    },
    [cancelPendingFocus],
  );

  const handleCopySectionIdsBatch = useCallback(
    async (selSections: SelectedSectionSummary[]) => {
      const ids = Array.from(new Set(selSections.flatMap((s) => s.claimIds)));
      const ok = await transport.copyText(ids.join(', '));
      showToast(
        ok ? `Copied ${ids.length} claim ${ids.length === 1 ? 'ID' : 'IDs'}` : 'Unable to copy IDs',
        ok ? 'ok' : 'warn',
      );
    },
    [transport, showToast],
  );

  const handleQuoteEdgesBatch = useCallback(
    (selEdges: SelectedEdgeSummary[]) => {
      if (selEdges.length === 0) return;
      const parts: string[] = [];
      const endpointIds = new Set<string>();
      const edgeMeta: Array<{ source: string; target: string; relation: string }> = [];
      for (const item of selEdges) {
        const { flowSource, flowTarget } = orientEdgeForFlow(item.edge);
        parts.push(formatInlineEdgeQuote(flowSource, flowTarget, item.relationLabel));
        endpointIds.add(flowSource);
        endpointIds.add(flowTarget);
        edgeMeta.push({ source: flowSource, target: flowTarget, relation: item.relationLabel });
      }
      handleQuoteText(
        parts.join(', '),
        formatLinkCount(selEdges.length),
        Array.from(endpointIds),
        { kind: 'edges', edges: edgeMeta },
      );
    },
    [handleQuoteText],
  );

  const handleRequestRemoveEdgesBatch = useCallback((selEdges: SelectedEdgeSummary[]) => {
    if (selEdges.length === 0) return;
    setConfirmDeleteError(null);
    setConfirmDelete({ kind: 'edges-batch', edges: selEdges });
  }, []);

  const selectedClaimNodes = useMemo(() => {
    if (selectedClaimIds.length === 0 || !graph) return [];
    const byId = new Map(graph.nodes.map((n) => [n.id, n]));
    return selectedClaimIds
      .map((id) => byId.get(id))
      .filter((n): n is GraphNode => Boolean(n));
  }, [selectedClaimIds, graph]);

  const selectedSectionSummaries = useMemo<SelectedSectionSummary[]>(() => {
    if (selectedSectionIds.length === 0 || !activeLayout) return [];
    const byId = new Map(activeLayout.containers.map((c) => [c.id, c]));
    return selectedSectionIds
      .map((cid) => byId.get(cid))
      .filter((c): c is NonNullable<typeof c> => Boolean(c))
      .map((c) => ({
        clusterId: c.id,
        label: c.label,
        sectionIndex: c.summary.sectionIndex,
        claimIds: c.summary.nodeIds,
        collapsed: c.collapsed,
      }));
  }, [selectedSectionIds, activeLayout]);

  const selectedEdgeSummaries = useMemo<SelectedEdgeSummary[]>(() => {
    if (selectedEdgeIds.length === 0) return [];
    const edgeById = new Map(filteredEdges.map((e) => [e.id, e]));
    const nById = new Map((graph?.nodes ?? []).map((n) => [n.id, n]));
    return selectedEdgeIds
      .map((eid) => edgeById.get(eid))
      .filter((e): e is GraphEdge => Boolean(e))
      .map((e) => {
        const { flowSource, flowTarget, reversed } = orientEdgeForFlow(e);
        return {
          edge: e,
          sourceTitle: nById.get(flowSource)?.title ?? flowSource,
          targetTitle: nById.get(flowTarget)?.title ?? flowTarget,
          relationLabel: formatFlowEdgeKind(e.kind, reversed),
        };
      });
  }, [selectedEdgeIds, filteredEdges, graph?.nodes]);

  const selectedSectionsUncheckedClaims = useMemo(() => {
    if (selectedSectionSummaries.length === 0 || !graph) return [];
    const memberIds = Array.from(
      new Set(selectedSectionSummaries.flatMap((s) => s.claimIds)),
    );
    return collectUncheckedClaimsByIds(memberIds, graph.nodes, graph.edges);
  }, [selectedSectionSummaries, graph]);

  const selectionSnapshotRef = useRef({
    claimIds: selectedClaimIds,
    claimIdSet: selectedClaimIdSet,
    claimNodes: selectedClaimNodes,
    sectionIds: selectedSectionIds,
    sectionIdSet: selectedSectionIdSet,
    sectionSummaries: selectedSectionSummaries,
    sectionsUncheckedClaims: selectedSectionsUncheckedClaims,
    edgeIds: selectedEdgeIds,
    edgeIdSet: selectedEdgeIdSet,
    edgeSummaries: selectedEdgeSummaries,
  });
  selectionSnapshotRef.current = {
    claimIds: selectedClaimIds,
    claimIdSet: selectedClaimIdSet,
    claimNodes: selectedClaimNodes,
    sectionIds: selectedSectionIds,
    sectionIdSet: selectedSectionIdSet,
    sectionSummaries: selectedSectionSummaries,
    sectionsUncheckedClaims: selectedSectionsUncheckedClaims,
    edgeIds: selectedEdgeIds,
    edgeIdSet: selectedEdgeIdSet,
    edgeSummaries: selectedEdgeSummaries,
  };

  const activeMultiSelection = useMemo<MapSelectionPayload | null>(() => {
    if (effectiveMode !== 'macro' && selectedClaimNodes.length >= 2) {
      return { kind: 'claims', claims: selectedClaimNodes };
    }
    if (selectedSectionSummaries.length >= 2) {
      return {
        kind: 'sections',
        sections: selectedSectionSummaries,
        isMacro: effectiveMode === 'macro',
        uncheckedClaims: selectedSectionsUncheckedClaims,
      };
    }
    if (effectiveMode !== 'macro' && selectedEdgeSummaries.length >= 2) {
      return { kind: 'edges', edges: selectedEdgeSummaries };
    }
    return null;
  }, [
    selectedClaimNodes,
    selectedSectionSummaries,
    selectedSectionsUncheckedClaims,
    selectedEdgeSummaries,
    effectiveMode,
  ]);

  const handleContextMenuClaim = useCallback(
    (ev: ReactMouseEvent, claim: GraphNode) => {
      const sel = selectionSnapshotRef.current;
      if (sel.claimNodes.length >= 2 && sel.claimIdSet.has(claim.id)) {
        openContextMenuAt(ev, {
          kind: 'claims-batch',
          claims: sel.claimNodes,
        });
        return;
      }
      if (sel.claimNodes.length >= 2 || sel.sectionIds.length > 0 || sel.edgeIds.length > 0) {
        setSelectedNodeId(claim.id);
      }
      const curGraph = graphRef.current;
      const upstreamCrosscheckClaims = curGraph
        ? collectUpstreamCrosscheckClaims(claim.id, curGraph.nodes, curGraph.edges)
        : [];
      openContextMenuAt(ev, {
        kind: 'claim',
        claim,
        primarySource: selectPrimarySourceArtifact(claim.artifacts ?? []),
        activeWork: activeWorkByClaimRef.current.get(claim.id) ?? [],
        upstreamCrosscheckClaims,
      });
    },
    [openContextMenuAt, setSelectedNodeId],
  );

  const handleContextMenuSection = useCallback(
    (ev: ReactMouseEvent, clusterId: string, label: string, summary: ClusterSummary) => {
      const sel = selectionSnapshotRef.current;
      if (sel.sectionSummaries.length >= 2 && sel.sectionIdSet.has(clusterId)) {
        openContextMenuAt(ev, {
          kind: 'sections-batch',
          sections: sel.sectionSummaries,
          isMacro: true,
          uncheckedClaims: sel.sectionsUncheckedClaims,
        });
        return;
      }
      const curGraph = graphRef.current;
      const uncheckedClaims = curGraph
        ? collectUncheckedClaimsByIds(summary.nodeIds, curGraph.nodes, curGraph.edges)
        : [];
      openContextMenuAt(ev, {
        kind: 'macro-section',
        clusterId,
        label,
        sectionIndex: summary.sectionIndex,
        claimIds: summary.nodeIds,
        uncheckedClaims,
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
      const sel = selectionSnapshotRef.current;
      if (sel.sectionSummaries.length >= 2 && sel.sectionIdSet.has(clusterId)) {
        openContextMenuAt(ev, {
          kind: 'sections-batch',
          sections: sel.sectionSummaries,
          isMacro: false,
          uncheckedClaims: sel.sectionsUncheckedClaims,
        });
        return;
      }
      const curGraph = graphRef.current;
      const uncheckedClaims = curGraph
        ? collectUncheckedClaimsByIds(summary.nodeIds, curGraph.nodes, curGraph.edges)
        : [];
      openContextMenuAt(ev, {
        kind: 'section-header',
        clusterId,
        label,
        sectionIndex: summary.sectionIndex,
        claimIds: summary.nodeIds,
        uncheckedClaims,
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
      const sel = selectionSnapshotRef.current;
      if (sel.edgeSummaries.length >= 2 && sel.edgeIdSet.has(edge.id)) {
        openContextMenuAt(ev, {
          kind: 'edges-batch',
          edges: sel.edgeSummaries,
        });
        return;
      }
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
    const { summaries } = buildClusterSummaries(
      graph?.nodes ?? [],
      coreOrderById,
      graph?.edges ?? [],
    );
    return summaries.map((s) => ({
      clusterId: s.id,
      label: s.label,
      sectionIndex: s.sectionIndex,
    }));
  }, [graph?.nodes, graph?.edges, coreOrderById]);

  const contextMenuActions = useMemo<ContextMenuActions>(
    () => ({
      onQuoteClaim: handleQuoteClaim,
      onAcceptClaim: (claim) => void handleAcceptClaim(claim),
      onCrosscheckClaim: (claim) => void handleCrosscheckClaim(claim),
      onCrosscheckUpstreamClaims: (claim, claims) =>
        void handleCrosscheckUpstreamClaims(claim, claims),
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
      onCrosscheckSectionClaims: (label, claims) =>
        void handleCrosscheckSectionClaims(label, claims),
      onCopySectionIds: (label, claimIds) => void handleCopySectionIds(label, claimIds),
      onOpenSectionInDetailed: handleOpenSectionInDetailed,
      onToggleCollapseSection: handleToggleCollapse,
      onPromptRenameSection: handleOpenRenameSectionDialog,
      onQuoteEdge: handleQuoteEdge,
      onRemoveEdge: handleRequestRemoveEdge,
      onSelectAllInSection: handleSelectAllInSection,
      onQuoteClaims: handleQuoteClaimsBatch,
      onAcceptClaims: (claims) => void handleAcceptClaimsBatch(claims),
      onMarkClaimsStale: (claims) => void handleMarkClaimsStaleBatch(claims),
      onCrosscheckClaims: (claims, mode) => void handleCrosscheckClaimsBatch(claims, mode),
      onMoveClaimsSection: (claims, cluster) => void handleMoveClaimsSectionBatch(claims, cluster),
      onPromptNewSectionForClaims: handleOpenNewSectionBatchDialog,
      onSetClaimsRole: (claims, priority) => void handleSetClaimsRoleBatch(claims, priority),
      onLinkTwoClaims: handleOpenLinkClaimsDialog,
      onCopyClaimIds: (claims) => void handleCopyClaimIdsBatch(claims),
      onDeleteClaims: handleRequestDeleteClaimsBatch,
      onQuoteSections: handleQuoteSectionsBatch,
      onMergeSections: handleOpenMergeSectionsDialog,
      onSelectSectionClaims: handleSelectSectionClaimsBatch,
      onToggleCollapseSections: handleToggleCollapseSectionsBatch,
      onCopySectionIdsBatch: (secs) => void handleCopySectionIdsBatch(secs),
      onQuoteEdges: handleQuoteEdgesBatch,
      onRemoveEdges: handleRequestRemoveEdgesBatch,
    }),
    [
      handleQuoteClaim,
      handleAcceptClaim,
      handleCrosscheckClaim,
      handleCrosscheckUpstreamClaims,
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
      handleCrosscheckSectionClaims,
      handleCopySectionIds,
      handleOpenSectionInDetailed,
      handleToggleCollapse,
      handleOpenRenameSectionDialog,
      handleQuoteEdge,
      handleRequestRemoveEdge,
      handleSelectAllInSection,
      handleQuoteClaimsBatch,
      handleAcceptClaimsBatch,
      handleMarkClaimsStaleBatch,
      handleCrosscheckClaimsBatch,
      handleMoveClaimsSectionBatch,
      handleOpenNewSectionBatchDialog,
      handleSetClaimsRoleBatch,
      handleOpenLinkClaimsDialog,
      handleCopyClaimIdsBatch,
      handleRequestDeleteClaimsBatch,
      handleQuoteSectionsBatch,
      handleOpenMergeSectionsDialog,
      handleSelectSectionClaimsBatch,
      handleToggleCollapseSectionsBatch,
      handleCopySectionIdsBatch,
      handleQuoteEdgesBatch,
      handleRequestRemoveEdgesBatch,
    ],
  );

  const handleOpenLightbox = useCallback((fig: LightboxFigure) => {
    setLightboxFigure(fig);
  }, []);

  const handleHoverEdge = useCallback(
    (edgeId: string | null, endpoints: readonly [string, string] | null) => {
      if (isMarqueeDraggingRef.current) return;
      setHoveredEdge(edgeId && endpoints ? { id: edgeId, endpoints } : null);
    },
    [setHoveredEdge],
  );

  const handleToggleLegend = useCallback(() => {
    setShowLegend((prev) => !prev);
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
      userMovedViewportRef.current = true;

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
      lastPointerClientRef.current = { clientX: e.clientX, clientY: e.clientY };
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
      const minZ =
        detailModeRef.current === 'auto'
          ? AUTO_ZOOM_THRESHOLDS.autoMinZoom
          : AUTO_ZOOM_THRESHOLDS.pinnedMinZoom;
      const maxZ =
        detailModeRef.current === 'auto'
          ? AUTO_ZOOM_THRESHOLDS.autoMaxZoom
          : AUTO_ZOOM_THRESHOLDS.pinnedMaxZoom;
      const nextZoom = clamp(vp.zoom * factor, minZ, maxZ);
      if (Math.abs(nextZoom - vp.zoom) < 1e-6) return;

      const wx = (mx - vp.x) / vp.zoom;
      const wy = (my - vp.y) / vp.zoom;
      const nextVp: ViewportTransform = {
        x: mx - wx * nextZoom,
        y: my - wy * nextZoom,
        zoom: nextZoom,
      };
      if (evaluateAutoZoomTransition(nextVp)) {
        return;
      }
      void setViewport(nextVp, { duration: 0 });
    };

    stageEl.addEventListener('wheel', onWheel, { passive: false, capture: true });
    window.addEventListener('resize', refreshOrigin);
    return () => {
      stageEl.removeEventListener('wheel', onWheel, { capture: true });
      window.removeEventListener('resize', refreshOrigin);
    };
  }, [getViewport, setViewport, hasVisibleGraph, evaluateAutoZoomTransition]);

  useEffect(() => {
    const stageEl = flowStageRef.current;
    if (!stageEl || !hasVisibleGraph || effectiveDragMode !== 'select') {
      isMarqueeDraggingRef.current = false;
      marqueeRectRef.current = null;
      setMarqueeSelection(null);
      return;
    }

    const MARQUEE_BLOCKED_SEL = [
      '.react-flow__minimap',
      '.wb-zoom-dock',
      '.wb-selection-bar',
      '.wb-popover',
      '.wb-context-menu',
      '.wb-edge-tooltip',
      '.wb-zoom-tuner',
      'input',
      'select',
      'textarea',
    ].join(', ');

    const setEmptyIfNonEmpty = (prev: string[]) => (prev.length === 0 ? prev : []);

    let cancelActiveDrag: (() => void) | null = null;
    let clearClickSuppression: (() => void) | null = null;

    const armClickSuppression = () => {
      clearClickSuppression?.();
      const suppressClick = (ev: MouseEvent) => {
        ev.preventDefault();
        ev.stopPropagation();
        clearClickSuppression?.();
      };
      const timer = window.setTimeout(() => {
        clearClickSuppression?.();
      }, 0);
      clearClickSuppression = () => {
        window.clearTimeout(timer);
        window.removeEventListener('click', suppressClick, true);
        clearClickSuppression = null;
      };
      window.addEventListener('click', suppressClick, true);
    };

    const onPointerDown = (e: PointerEvent) => {
      clearClickSuppression?.();
      if (e.button !== 0 || e.altKey) return;
      const target = e.target instanceof Element ? e.target : null;
      if (!target || target.closest(MARQUEE_BLOCKED_SEL)) return;

      const curMode = effectiveModeRef.current;
      const curLayout = modeLayoutsRef.current?.[curMode];
      if (!curLayout) return;

      cancelActiveDrag?.();

      const pointerId = e.pointerId;
      const startClientX = e.clientX;
      const startClientY = e.clientY;
      const additive = e.shiftKey || e.metaKey || e.ctrlKey;
      const selSnap = selectionSnapshotRef.current;
      const baseClaimIds = additive ? [...selSnap.claimIds] : [];
      const baseSectionIds = additive ? [...selSnap.sectionIds] : [];
      const marqueeKind: 'claims' | 'sections' = curMode === 'macro' ? 'sections' : 'claims';
      let dragging = false;
      let latestIds: string[] = [];
      let latestIdSet: Set<string> | null = null;
      const prevUserSelect = document.body.style.userSelect;

      const containerById = new Map(curLayout.containers.map((c) => [c.id, c]));

      const onDragStart = (ev: DragEvent) => {
        ev.preventDefault();
      };

      const cleanupListeners = () => {
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        window.removeEventListener('pointercancel', onCancel);
        window.removeEventListener('dragstart', onDragStart);
        if (dragging) {
          document.body.style.userSelect = prevUserSelect;
          isMarqueeDraggingRef.current = false;
        }
        cancelActiveDrag = null;
      };

      const onMove = (mv: PointerEvent) => {
        if (mv.pointerId !== pointerId) return;
        const dx = mv.clientX - startClientX;
        const dy = mv.clientY - startClientY;
        if (!dragging) {
          if (Math.hypot(dx, dy) < 5) return;
          dragging = true;
          isMarqueeDraggingRef.current = true;
          cancelHoverClear();
          clearHoverState();
          setEdgeTooltip(null);
          setContextMenu(null);
          document.body.style.userSelect = 'none';
          window.getSelection()?.removeAllRanges();
        }

        const stageRect = stageEl.getBoundingClientRect();
        const rawLeft = Math.min(startClientX, mv.clientX) - stageRect.left;
        const rawTop = Math.min(startClientY, mv.clientY) - stageRect.top;
        const rawRight = Math.max(startClientX, mv.clientX) - stageRect.left;
        const rawBottom = Math.max(startClientY, mv.clientY) - stageRect.top;
        const left = clamp(rawLeft, 0, stageRect.width);
        const top = clamp(rawTop, 0, stageRect.height);
        const right = clamp(rawRight, 0, stageRect.width);
        const bottom = clamp(rawBottom, 0, stageRect.height);
        const width = Math.max(0, right - left);
        const height = Math.max(0, bottom - top);

        marqueeRectRef.current = { left, top, width, height };
        const boxEl = marqueeBoxRef.current;
        if (boxEl) {
          boxEl.style.left = `${left}px`;
          boxEl.style.top = `${top}px`;
          boxEl.style.width = `${width}px`;
          boxEl.style.height = `${height}px`;
        }

        const vp = getViewport();
        const worldMinX = (left - vp.x) / vp.zoom;
        const worldMaxX = (left + width - vp.x) / vp.zoom;
        const worldMinY = (top - vp.y) / vp.zoom;
        const worldMaxY = (top + height - vp.y) / vp.zoom;

        let merged: string[];
        if (marqueeKind === 'sections') {
          const hit: string[] = [];
          for (const c of curLayout.containers) {
            if (
              c.x + c.width >= worldMinX &&
              c.x <= worldMaxX &&
              c.y + c.height >= worldMinY &&
              c.y <= worldMaxY
            ) {
              hit.push(c.id);
            }
          }
          merged = additive ? Array.from(new Set([...baseSectionIds, ...hit])) : hit;
        } else {
          const hit: string[] = [];
          for (const pos of curLayout.claims) {
            const parent = pos.parentId ? containerById.get(pos.parentId) : undefined;
            const absX = (parent?.x ?? 0) + pos.x;
            const absY = (parent?.y ?? 0) + pos.y;
            if (
              absX + pos.width >= worldMinX &&
              absX <= worldMaxX &&
              absY + pos.height >= worldMinY &&
              absY <= worldMaxY
            ) {
              hit.push(pos.id);
            }
          }
          merged = additive ? Array.from(new Set([...baseClaimIds, ...hit])) : hit;
        }

        latestIds = merged;
        const nextIdSet = new Set(merged);
        if (latestIdSet === null || !setsEqual(latestIdSet, nextIdSet)) {
          latestIdSet = nextIdSet;
          setMarqueeSelection({ kind: marqueeKind, ids: nextIdSet });
        }
      };

      const onUp = (up: PointerEvent) => {
        if (up.pointerId !== pointerId) return;
        cleanupListeners();
        if (dragging) {
          justFinishedMarqueeRef.current = performance.now();
          armClickSuppression();
          marqueeRectRef.current = null;
          setMarqueeSelection(null);
          setEdgeTooltip(null);
          if (marqueeKind === 'sections') {
            setSelectedClaimIds(setEmptyIfNonEmpty);
            setSelectedEdgeIds(setEmptyIfNonEmpty);
            setSelectedSectionIds((prev) => (arraysEqual(prev, latestIds) ? prev : latestIds));
          } else {
            setSelectedSectionIds(setEmptyIfNonEmpty);
            setSelectedEdgeIds(setEmptyIfNonEmpty);
            setSelectedClaimIds((prev) => (arraysEqual(prev, latestIds) ? prev : latestIds));
          }
        }
      };

      const onCancel = (ev?: PointerEvent) => {
        if (ev && ev.pointerId !== pointerId) return;
        cleanupListeners();
        if (dragging) {
          marqueeRectRef.current = null;
          setMarqueeSelection(null);
        }
      };

      cancelActiveDrag = () => onCancel();

      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
      window.addEventListener('pointercancel', onCancel);
      window.addEventListener('dragstart', onDragStart);
    };

    stageEl.addEventListener('pointerdown', onPointerDown);
    return () => {
      cancelActiveDrag?.();
      clearClickSuppression?.();
      stageEl.removeEventListener('pointerdown', onPointerDown);
    };
  }, [hasVisibleGraph, effectiveDragMode, getViewport, cancelHoverClear, clearHoverState]);

  const proposals = graph?.proposals ?? [];
  const changeHistory = graph?.change_history ?? [];
  const hasAnyChanges = proposals.length > 0 || changeHistory.length > 0;
  const pendingReviewCount = proposals.length;

  const selectedNode = useMemo(
    () => (selectedNodeId ? (graph?.nodes.find((n) => n.id === selectedNodeId) ?? null) : null),
    [graph, selectedNodeId],
  );

  useEffect(() => {
    if (lightboxFigure) {
      setPresentedLightbox(lightboxFigure);
    }
  }, [lightboxFigure]);

  const activeLightbox = lightboxFigure ?? presentedLightbox;

  const legendPhase = usePresenceTransition(showLegend && hasVisibleGraph, LEGEND_TRANSITION_MS);
  const changesPhase = usePresenceTransition(
    activePopover === 'changes' && hasAnyChanges,
    CHANGES_TRANSITION_MS,
  );
  const searchPhase = usePresenceTransition(searchOpen, SEARCH_TRANSITION_MS);
  const contextMenuPresence = useRetainedPresence(contextMenu, CONTEXT_MENU_TRANSITION_MS);
  const edgeTooltipPresence = useRetainedPresence(
    contextMenu ? null : edgeTooltip,
    EDGE_TOOLTIP_TRANSITION_MS,
  );
  const confirmDeletePresence = useRetainedPresence(confirmDelete, MODAL_TRANSITION_MS);
  const sectionDialogPresence = useRetainedPresence(sectionDialog, MODAL_TRANSITION_MS);
  const linkDialogPresence = useRetainedPresence(linkDialog, MODAL_TRANSITION_MS);

  useEffect(() => {
    if (!sectionDialog || !sectionDialogPresence.mounted) return;
    const raf = requestAnimationFrame(() => {
      sectionDialogInputRef.current?.focus();
      if (
        sectionDialog.kind === 'rename-section' ||
        sectionDialog.kind === 'merge-sections'
      ) {
        sectionDialogInputRef.current?.select();
      }
    });
    return () => cancelAnimationFrame(raf);
  }, [sectionDialog, sectionDialogPresence.mounted]);

  useEffect(() => {
    if (searchOpen && searchPhase !== 'hidden') {
      const raf = requestAnimationFrame(() => searchInputRef.current?.focus());
      return () => cancelAnimationFrame(raf);
    }
    if (!searchOpen && searchPhase === 'hidden') {
      setSearchQuery('');
      setSearchActiveIdx(0);
    }
    return undefined;
  }, [searchOpen, searchPhase]);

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
  revertChangeByIdRef.current = handleRevertChangeById;

  const handleRevertChange = useCallback(
    async (entry: ChangeHistoryEntry) => {
      const prefix = entry.action === 'dismiss_proposal' ? 'Restored' : 'Reverted';
      await handleRevertChangeById(entry.change_id, `${prefix}: ${entry.summary}`);
    },
    [handleRevertChangeById],
  );

  const handleAcceptCleanClaims = useCallback(async () => {
    if (acceptingCleanBatch || acceptingClaimId !== null || cleanDraftIds.length === 0) return;
    setAcceptingCleanBatch(true);
    try {
      const res = await transport.call<{
        accepted_ids?: string[];
        cleared_indirect?: string[];
        change_id?: string | null;
      }>('kg.accept_claims', { claim_ids: cleanDraftIds });
      const acceptedIds = Array.isArray(res?.accepted_ids) ? res.accepted_ids : cleanDraftIds;
      const clearedIndirect = Array.isArray(res?.cleared_indirect) ? res.cleared_indirect : [];
      onPatchAcceptedClaims?.(acceptedIds, clearedIndirect);
      const acceptedCount = acceptedIds.length;
      const changeId = res?.change_id;
      showToast(
        `Accepted ${acceptedCount} clean ${acceptedCount === 1 ? 'claim' : 'claims'}`,
        'ok',
        changeId
          ? {
              label: 'Undo',
              onClick: () =>
                void handleRevertChangeById(
                  changeId,
                  `Reverted batch accept (${acceptedCount} ${acceptedCount === 1 ? 'claim' : 'claims'})`,
                ),
            }
          : undefined,
      );
      void onRefreshGraph();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unable to accept clean claims', 'warn');
    } finally {
      setAcceptingCleanBatch(false);
    }
  }, [
    acceptingCleanBatch,
    acceptingClaimId,
    cleanDraftIds,
    transport,
    onPatchAcceptedClaims,
    onRefreshGraph,
    showToast,
    handleRevertChangeById,
  ]);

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

  const handleApplyProposal = useCallback(
    async (pr: ProposalItem, opts?: { propagateStaleness?: boolean }) => {
      if (refreshingPrId !== null || applyingPrId !== null || dismissingPrId !== null) return;
      const editorial = opts?.propagateStaleness === false;
      setApplyingPrId(pr.proposal_id);
      setApplyingPrMode(editorial ? 'editorial' : 'normal');
      setPrError(null);
      try {
        const params: Record<string, unknown> = { proposal_id: pr.proposal_id };
        if (editorial) {
          params.propagate_staleness = false;
        }
        const res = await transport.call<{
          applied_ids?: string[];
          proposal_id?: string;
          change_id?: string | null;
        }>('kg.apply_proposal', params);
        setPrRefreshNotices((prev) => {
          if (!(pr.proposal_id in prev)) return prev;
          const next = { ...prev };
          delete next[pr.proposal_id];
          return next;
        });
        await onRefreshGraph();
        const changeId = res?.change_id;
        showToast(
          editorial ? `Approved "${pr.title}" (editorial)` : `Approved "${pr.title}"`,
          'ok',
          changeId
            ? {
                label: 'Undo',
                onClick: () => void handleRevertChangeById(changeId, `Reverted "${pr.title}"`),
              }
            : undefined,
        );
      } catch (err) {
        setPrError(err instanceof Error ? err.message : 'Unable to approve proposal');
      } finally {
        setApplyingPrId(null);
        setApplyingPrMode(null);
      }
    },
    [
      refreshingPrId,
      applyingPrId,
      dismissingPrId,
      transport,
      onRefreshGraph,
      showToast,
      handleRevertChangeById,
    ],
  );

  const toggleChangesPopover = useCallback(() => {
    if (activePopover === 'changes') {
      closePopover();
    } else {
      openChangesPopover();
    }
  }, [activePopover, closePopover, openChangesPopover]);

  const frameProposalOnMap = useCallback(
    (overlay: ProposalPreviewOverlay, opts?: { switchToCompactIfSections?: boolean }) => {
      const layouts = modeLayoutsRef.current;
      if (!layouts || overlay.affectedNodeIds.size === 0) return;

      const curMode = effectiveModeRef.current;
      const switchToCompact = curMode === 'macro' && Boolean(opts?.switchToCompactIfSections);
      const targetMode: ZoomTier = switchToCompact ? 'meso' : curMode;
      if (targetMode === 'macro') return;

      let needsRecompute = false;
      const affectedClusters = new Set<string>();
      for (const nid of overlay.affectedNodeIds) {
        const targetNode = graph?.nodes.find((n) => n.id === nid);
        if (!targetNode) continue;
        const prio = normalizeClaimPriority(targetNode.priority);
        if (prio === 'archived' && !showArchived) {
          needsRecompute = true;
        }
        if (
          effectiveStatusFilter !== 'all' &&
          (effectiveStatusFilter === 'active'
            ? !activeWorkByClaim.has(targetNode.id)
            : effectiveStatusOf(targetNode) !== effectiveStatusFilter)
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
        if (switchToCompact) {
          scheduleModeTransition('meso', null);
        }
        return;
      }

      const targetLayout = layouts[targetMode];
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
          padTop: 48,
          padBottom: 68,
          minZoom: 0.28,
          maxZoom: 0.92,
        },
      );

      if (switchToCompact) {
        scheduleModeTransition('meso', cam);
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
      showArchived,
      scheduleModeTransition,
      effectiveStatusFilter,
    ],
  );

  useEffect(() => {
    if (!activeProposalPreview) {
      lastFramedProposalIdRef.current = null;
      pendingFrameProposalIdRef.current = null;
      return;
    }
    if (effectiveMode === 'macro') return;
    if (
      pendingFrameProposalIdRef.current === activeProposalPreview.proposalId &&
      modeLayouts &&
      modeLayouts[effectiveMode].filterKey === activeFilterKey
    ) {
      pendingFrameProposalIdRef.current = null;
      lastFramedProposalIdRef.current = activeProposalPreview.proposalId;
      const raf = requestAnimationFrame(() => frameProposalOnMap(activeProposalPreview));
      return () => cancelAnimationFrame(raf);
    }
    if (lastFramedProposalIdRef.current === activeProposalPreview.proposalId) return;
    lastFramedProposalIdRef.current = activeProposalPreview.proposalId;
    frameProposalOnMap(activeProposalPreview);
  }, [activeProposalPreview, effectiveMode, activeFilterKey, modeLayouts, frameProposalOnMap]);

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
    if (effectiveStatusFilter === hoveredFilter) return null;
    const nodeIds = new Set<string>();
    for (const n of filteredNodes) {
      if (hoveredFilter === 'active') {
        if (activeWorkByClaim.has(n.id)) nodeIds.add(n.id);
      } else if (effectiveStatusOf(n) === hoveredFilter) {
        nodeIds.add(n.id);
      }
    }
    return nodeIds.size > 0 ? { kind: hoveredFilter, nodeIds } : null;
  }, [hoveredFilter, effectiveStatusFilter, filteredNodes, activeWorkByClaim]);

  const contextMenuEdge = contextMenu?.target.kind === 'edge' ? contextMenu.target.edge : null;
  const pinnedTooltipEdge =
    edgeTooltip?.pinned && edgeTooltip.role !== 'meso-bundle' ? (edgeTooltip.edge ?? null) : null;

  const focusBase = useMemo<FocusConeBase>(
    () => ({
      activeMode: effectiveMode,
      selectedNodeId,
      selectedClaimIds,
      selectedClaimIdSet,
      selectedSectionIds: selectedSectionIdSet,
      selectedEdgeIds,
      selectedEdgeIdSet,
      marqueeSelection,
      focusedClusterId,
      hoveredClaimEdgeId,
      contextMenuEdge,
      pinnedTooltipEdge,
      filteredEdges,
      activeLayout,
      filterHighlight,
      previewOverlay: activeProposalPreview,
      activeWorkByClaim,
      pulsingNodeIds,
    }),
    [
      effectiveMode,
      selectedNodeId,
      selectedClaimIds,
      selectedClaimIdSet,
      selectedSectionIdSet,
      selectedEdgeIds,
      selectedEdgeIdSet,
      marqueeSelection,
      focusedClusterId,
      hoveredClaimEdgeId,
      contextMenuEdge,
      pinnedTooltipEdge,
      filteredEdges,
      activeLayout,
      filterHighlight,
      activeProposalPreview,
      activeWorkByClaim,
      pulsingNodeIds,
    ],
  );

  useLayoutEffect(() => {
    focusBaseRef.current = focusBase;
    focusStore.setState(
      buildFocusConeState(focusBase, {
        hoveredNodeId: hoveredNodeIdRef.current,
        hoveredClusterId: hoveredClusterIdRef.current,
        hoveredEdgeState: hoveredEdgeStateRef.current,
      }),
    );
  }, [focusStore, focusBase]);

  const cancelPendingFocusRef = useRef(cancelPendingFocus);
  cancelPendingFocusRef.current = cancelPendingFocus;
  const evaluateAutoZoomTransitionRef = useRef(evaluateAutoZoomTransition);
  evaluateAutoZoomTransitionRef.current = evaluateAutoZoomTransition;

  const handleFlowMoveStart = useCallback(() => {
    setEdgeTooltip(null);
  }, []);

  const handleFlowMove = useCallback<OnMove>((event, vp) => {
    if (event) userMovedViewportRef.current = true;
    evaluateAutoZoomTransitionRef.current(vp);
  }, []);

  const handleFlowPaneClick = useCallback(() => {
    if (performance.now() - justFinishedMarqueeRef.current < 140) {
      return;
    }
    cancelPendingFocusRef.current();
    closePopover();
    setShowLegend(false);
    setContextMenu(null);
    setEdgeTooltip(null);
    clearAllSelections();
    clearHoverState({ node: false, cluster: true, edge: true });
    focusedClusterIdRef.current = null;
    setFocusedClusterId(null);
  }, [closePopover, clearAllSelections, clearHoverState]);

  const handleFlowPaneContextMenu = useCallback((e: ReactMouseEvent | MouseEvent) => {
    e.preventDefault();
    setContextMenu(null);
    setEdgeTooltip(null);
  }, []);

  const handleFlowEdgeClick = useCallback(
    (e: ReactMouseEvent, edge: Edge) => {
      const edgeData = edge.data as CausalEdgeData | undefined;
      if (!edgeData) return;
      e.stopPropagation();
      if (
        (e.metaKey || e.ctrlKey || e.shiftKey) &&
        (edgeData.role === 'intra-claim' || edgeData.role === 'cross-claim') &&
        edgeData.edge
      ) {
        setContextMenu(null);
        setEdgeTooltip(null);
        setSelectedClaimIds([]);
        setSelectedSectionIds([]);
        setSelectedEdgeIds((prev) =>
          prev.includes(edgeData.edge!.id)
            ? prev.filter((id) => id !== edgeData.edge!.id)
            : [...prev, edgeData.edge!.id],
        );
        return;
      }
      handleEdgeTooltipClick(e, edgeData);
    },
    [handleEdgeTooltipClick],
  );

  const handleFlowEdgeContextMenu = useCallback(
    (e: ReactMouseEvent, edge: Edge) => {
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
    },
    [handleContextMenuEdge],
  );

  const handleFlowEdgeMouseEnter = useCallback(
    (e: ReactMouseEvent, edge: Edge) => {
      const edgeData = edge.data as CausalEdgeData | undefined;
      if (!edgeData) return;
      if (edgeData.role === 'intra-claim' || edgeData.role === 'cross-claim') {
        handleHoverClaimEdge(true);
      } else if (
        edgeData.role === 'meso-bundle' &&
        edgeData.sourceClusterId &&
        edgeData.targetClusterId
      ) {
        handleHoverEdge(edgeData.rawEdgeId, [edgeData.sourceClusterId, edgeData.targetClusterId]);
      }
      handleEdgeTooltipEnter(e, edgeData);
    },
    [handleHoverClaimEdge, handleHoverEdge, handleEdgeTooltipEnter],
  );

  const handleFlowEdgeMouseMove = useCallback(
    (e: ReactMouseEvent, edge: Edge) => {
      const edgeData = edge.data as CausalEdgeData | undefined;
      if (!edgeData) return;
      handleEdgeTooltipMove(e, edgeData);
    },
    [handleEdgeTooltipMove],
  );

  const handleFlowEdgeMouseLeave = useCallback(
    (_e: ReactMouseEvent, edge: Edge) => {
      const edgeData = edge.data as CausalEdgeData | undefined;
      if (!edgeData) return;
      if (edgeData.role === 'intra-claim' || edgeData.role === 'cross-claim') {
        handleHoverClaimEdge(false);
      } else if (edgeData.role === 'meso-bundle') {
        handleHoverEdge(null, null);
      }
      handleEdgeTooltipLeave(edgeData);
    },
    [handleHoverClaimEdge, handleHoverEdge, handleEdgeTooltipLeave],
  );

  const prevRfNodesByIdRef = useRef<Map<string, Node>>(new Map());

  const rfNodes = useMemo<Node[]>(() => {
    if (!activeLayout) {
      prevRfNodesByIdRef.current = new Map();
      return [];
    }
    const prevById = prevRfNodesByIdRef.current;
    const nextById = new Map<string, Node>();
    const items: Node[] = [];

    if (effectiveMode === 'macro') {
      for (const c of activeLayout.containers) {
        const prev = prevById.get(c.id);
        const prevData = prev?.type === 'overviewCard' ? (prev.data as OverviewCardData) : null;
        if (
          prev &&
          prevData &&
          prev.position.x === c.x &&
          prev.position.y === c.y &&
          prev.width === c.width &&
          prev.height === c.height &&
          prevData.label === c.label &&
          (prevData.summary === c.summary ||
            clusterSummarySignature(prevData.summary) === clusterSummarySignature(c.summary)) &&
          prevData.onOpenSection === handleFocusContainer &&
          prevData.onHoverCluster === handleHoverCluster &&
          prevData.onContextMenuSection === handleContextMenuSection
        ) {
          items.push(prev);
          nextById.set(c.id, prev);
          continue;
        }
        const nextNode: Node = {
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
            onHoverCluster: handleHoverCluster,
            onContextMenuSection: handleContextMenuSection,
          } satisfies OverviewCardData,
        };
        items.push(nextNode);
        nextById.set(c.id, nextNode);
      }
      prevRfNodesByIdRef.current = nextById;
      return items;
    }

    if (activeLayout.showContainers) {
      for (const c of activeLayout.containers) {
        const prev = prevById.get(c.id);
        const prevData = prev?.type === 'topicContainer' ? (prev.data as TopicContainerData) : null;
        if (
          prev &&
          prevData &&
          prev.position.x === c.x &&
          prev.position.y === c.y &&
          prev.width === c.width &&
          prev.height === c.height &&
          prevData.label === c.label &&
          prevData.collapsed === c.collapsed &&
          (prevData.summary === c.summary ||
            clusterSummarySignature(prevData.summary) === clusterSummarySignature(c.summary)) &&
          prevData.onToggleCollapse === handleToggleCollapse &&
          prevData.onFocusContainer === handleFocusContainer &&
          prevData.onHoverCluster === handleHoverCluster &&
          prevData.onContextMenuSectionHeader === handleContextMenuSectionHeader
        ) {
          items.push(prev);
          nextById.set(c.id, prev);
          continue;
        }
        const nextNode: Node = {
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
            onHoverCluster: handleHoverCluster,
            onContextMenuSectionHeader: handleContextMenuSectionHeader,
          } satisfies TopicContainerData,
        };
        items.push(nextNode);
        nextById.set(c.id, nextNode);
      }
    }

    const isDetailed = effectiveMode === 'micro';
    const nextMode: 'meso' | 'micro' = isDetailed ? 'micro' : 'meso';
    const figureSlideOwners = isDetailed
      ? selectUniqueFigureSlideNodeIds(
          activeLayout.claims
            .map((pos) => nodeById.get(pos.id))
            .filter((n): n is GraphNode => Boolean(n)),
        )
      : null;
    for (const pos of activeLayout.claims) {
      const claim = nodeById.get(pos.id);
      if (!claim) continue;

      const hasPlot = Boolean(figureSlideOwners?.has(claim.id));
      let previewSrc: string | null = null;
      let fullSrc: string | null = null;
      let figureName = '';
      let figurePath = '';
      let figureCaption: string | undefined;

      if (isDetailed && hasPlot) {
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
        figureCaption = resolveClaimFigureCaption(
          figurePath,
          figureName,
          preview ? [preview] : undefined,
          claim.artifacts,
        );
      }

      const nextParentId = pos.parentId ?? undefined;
      const nextExtent = pos.parentId ? ('parent' as const) : undefined;
      const nextCoreOrder = coreOrderById.get(claim.id) ?? null;
      const nextFigureHeight = previewSrc ? pos.figureHeight : 0;
      const prev = prevById.get(claim.id);
      const prevData = prev?.type === 'claimCard' ? (prev.data as ClaimCardData) : null;
      if (
        prev &&
        prevData &&
        prev.parentId === nextParentId &&
        prev.extent === nextExtent &&
        prev.position.x === pos.x &&
        prev.position.y === pos.y &&
        prev.width === pos.width &&
        prev.initialWidth === pos.width &&
        prev.initialHeight === pos.height &&
        prevData.coreOrder === nextCoreOrder &&
        prevData.mode === nextMode &&
        prevData.clusterId === pos.parentId &&
        prevData.width === pos.width &&
        prevData.figureHeight === nextFigureHeight &&
        prevData.previewSrc === previewSrc &&
        prevData.fullSrc === fullSrc &&
        prevData.figureName === figureName &&
        prevData.figurePath === figurePath &&
        prevData.figureCaption === figureCaption &&
        prevData.onSelectClaim === handleClickClaimCard &&
        prevData.onHoverClaim === handleHoverClaim &&
        prevData.onOpenPrimarySource === handleOpenPrimarySource &&
        prevData.onOpenSource === handleOpenSource &&
        prevData.onOpenLightbox === handleOpenLightbox &&
        prevData.onOpenComputeView === handleOpenComputeJob &&
        prevData.onContextMenuClaim === handleContextMenuClaim &&
        (prevData.claim === claim ||
          claimRenderSignature(prevData.claim) === claimRenderSignature(claim))
      ) {
        items.push(prev);
        nextById.set(claim.id, prev);
        continue;
      }

      const nextNode: Node = {
        id: claim.id,
        type: 'claimCard',
        parentId: nextParentId,
        extent: nextExtent,
        position: { x: pos.x, y: pos.y },
        width: pos.width,
        initialWidth: pos.width,
        initialHeight: pos.height,
        draggable: false,
        selectable: true,
        zIndex: 2,
        data: {
          claim,
          coreOrder: nextCoreOrder,
          mode: nextMode,
          clusterId: pos.parentId,
          width: pos.width,
          figureHeight: nextFigureHeight,
          previewSrc,
          fullSrc,
          figureName,
          figurePath,
          figureCaption,
          onSelectClaim: handleClickClaimCard,
          onHoverClaim: handleHoverClaim,
          onOpenPrimarySource: handleOpenPrimarySource,
          onOpenSource: handleOpenSource,
          onOpenLightbox: handleOpenLightbox,
          onOpenComputeView: handleOpenComputeJob,
          onContextMenuClaim: handleContextMenuClaim,
        } satisfies ClaimCardData,
      };
      items.push(nextNode);
      nextById.set(claim.id, nextNode);
    }

    prevRfNodesByIdRef.current = nextById;
    return items;
  }, [
    activeLayout,
    effectiveMode,
    nodeById,
    coreOrderById,
    transport,
    handleToggleCollapse,
    handleFocusContainer,
    handleHoverCluster,
    handleClickClaimCard,
    handleHoverClaim,
    handleOpenPrimarySource,
    handleOpenSource,
    handleOpenLightbox,
    handleOpenComputeJob,
    handleContextMenuClaim,
    handleContextMenuSection,
    handleContextMenuSectionHeader,
  ]);

  const nodeInternalsSync = useMemo(() => {
    const ids: string[] = [];
    const parts: string[] = [effectiveMode];
    for (const n of rfNodes) {
      ids.push(n.id);
      parts.push(
        `${n.id}:${n.type ?? ''}:${n.parentId ?? ''}:${Math.round(n.position.x)},${Math.round(n.position.y)}:${n.width ?? ''}x${n.height ?? ''}`,
      );
    }
    return { ids, sig: parts.join('|') };
  }, [effectiveMode, rfNodes]);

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

    const renderedNodeIds = new Set<string>(
      effectiveMode === 'macro'
        ? activeLayout.containers.map((c) => c.id)
        : [
            ...(activeLayout.showContainers ? activeLayout.containers.map((c) => c.id) : []),
            ...activeLayout.claims.filter((c) => nodeById.has(c.id)).map((c) => c.id),
          ],
    );
    const collapsedInLayout = new Set<string>(
      activeLayout.containers.filter((c) => c.collapsed).map((c) => c.id),
    );

    const sectionIdxById = new Map(
      activeLayout.containers.map((c) => [c.id, c.summary.sectionIndex]),
    );
    const sectionLabelById = new Map(
      activeLayout.containers.map((c) => [c.id, c.label]),
    );

    const items: Edge[] = activeLayout.clusterEdges
      .filter(
        (ce) =>
          renderedNodeIds.has(ce.sourceClusterId) &&
          renderedNodeIds.has(ce.targetClusterId),
      )
      .map((ce) => ({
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
        labelText: formatBundleKindsSummary(ce.kindCounts, ce.count),
        bundleHeading: formatBundleHoverHeading(
          sectionIdxById.get(ce.sourceClusterId),
          sectionLabelById.get(ce.sourceClusterId),
          sectionIdxById.get(ce.targetClusterId),
          sectionLabelById.get(ce.targetClusterId),
        ),
        bundleSummary: formatBundleCountText(ce.kindCounts, ce.count),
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

    if (effectiveMode === 'macro') {
      return items;
    }

    const seen = new Set<string>();
    for (const e of filteredEdges) {
      const { flowSource, flowTarget, reversed } = orientEdgeForFlow(e);
      const sc = activeLayout.nodeToCluster.get(flowSource);
      const tc = activeLayout.nodeToCluster.get(flowTarget);
      const sourceId =
        activeLayout.showContainers && sc && collapsedInLayout.has(sc) ? sc : flowSource;
      const targetId =
        activeLayout.showContainers && tc && collapsedInLayout.has(tc) ? tc : flowTarget;
      if (sourceId === targetId) continue;
      if (!renderedNodeIds.has(sourceId) || !renderedNodeIds.has(targetId)) continue;

      const key = `${sourceId}->${targetId}:${e.kind}`;
      if (seen.has(key)) continue;
      seen.add(key);

      const isCrossCluster =
        activeLayout.showContainers &&
        (sc !== tc ||
          Boolean(sc && collapsedInLayout.has(sc)) ||
          Boolean(tc && collapsedInLayout.has(tc)));
      const role: EdgeRole = isCrossCluster ? 'cross-claim' : 'intra-claim';
      const isPreviewRemove = Boolean(activeProposalPreview?.removedEdgeIds.has(e.id));
      const touchesArchived =
        normalizeClaimPriority(nodeById.get(e.source)?.priority) === 'archived' ||
        normalizeClaimPriority(nodeById.get(e.target)?.priority) === 'archived';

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
          flowSourceId: flowSource,
          flowTargetId: flowTarget,
          sourceTitle: nodeById.get(flowSource)?.title ?? flowSource,
          targetTitle: nodeById.get(flowTarget)?.title ?? flowTarget,
          kind: e.kind,
          labelText: formatFlowEdgeKind(e.kind, reversed),
          sentenceVerb: formatEdgeSentenceVerb(e.kind, reversed),
          isPreviewRemove,
          touchesArchived,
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
      for (const ae of activeProposalPreview.addedEdges) {
        if (isSoftReferenceEdgeKind(ae.kind)) continue;
        const sc = activeLayout.nodeToCluster.get(ae.flowSource);
        const tc = activeLayout.nodeToCluster.get(ae.flowTarget);
        const sourceId =
          activeLayout.showContainers && sc && collapsedInLayout.has(sc) ? sc : ae.flowSource;
        const targetId =
          activeLayout.showContainers && tc && collapsedInLayout.has(tc) ? tc : ae.flowTarget;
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
            flowSourceId: ae.flowSource,
            flowTargetId: ae.flowTarget,
            sourceTitle: nodeById.get(ae.flowSource)?.title ?? ae.flowSource,
            targetTitle: nodeById.get(ae.flowTarget)?.title ?? ae.flowTarget,
            kind: ae.kind,
            labelText: ae.labelText,
            sentenceVerb: formatEdgeSentenceVerb(ae.kind, ae.flowSource !== ae.rawSource),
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
    effectiveMode,
    filteredEdges,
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

  const inspectorStyle = useMemo(
    () => ({ width: `${effectiveInspectorWidth}px` }),
    [effectiveInspectorWidth],
  );
  const handleCloseInspector = useCallback(() => {
    cancelPendingFocus();
    setSelectedNodeId(null);
  }, [cancelPendingFocus, setSelectedNodeId]);
  const handleInspectorAcceptClaim = useCallback(
    (claim: GraphNode) => {
      void handleAcceptClaim(claim);
    },
    [handleAcceptClaim],
  );
  const handleInspectorCrosscheckClaim = useCallback(
    (claim: GraphNode) => {
      void handleCrosscheckClaim(claim);
    },
    [handleCrosscheckClaim],
  );
  const handleInspectorReviseClaim = useCallback(
    (claim: GraphNode) => {
      void handleCrosscheckClaim(claim, 'revise');
    },
    [handleCrosscheckClaim],
  );
  const handleInspectorFocusAcpiraSession = useCallback(
    (sessionId: string) => {
      void handleFocusAcpiraSession(sessionId);
    },
    [handleFocusAcpiraSession],
  );
  const handleInspectorUnlinkActivity = useCallback(
    (activityId: string, claimId: string) => {
      void handleUnlinkActivity(activityId, claimId);
    },
    [handleUnlinkActivity],
  );

  const handleSelectNode = useCallback(
    (nodeId: string) => {
      cancelPendingFocus();
      closePopover();
      setEdgeTooltip(null);
      ensureNodeVisibleInFilters(nodeId);
      setSelectedNodeId(nodeId);

      const layouts = modeLayoutsRef.current;
      const targetMode: ZoomTier =
        effectiveModeRef.current === 'macro' ? 'meso' : effectiveModeRef.current;
      const targetLayout = layouts ? layouts[targetMode] : null;
      const targetNode = graph?.nodes.find((n) => n.id === nodeId);
      const cid =
        targetLayout?.nodeToCluster.get(nodeId) ??
        (targetNode ? clusterIdForLabel(getNodeClusterLabel(targetNode)) : null);

      if (cid && focusedClusterIdRef.current && focusedClusterIdRef.current !== cid) {
        focusedClusterIdRef.current = cid;
        setFocusedClusterId(cid);
      }

      if (targetLayout?.showContainers && cid && collapsedClusters.has(cid)) {
        pendingCenterClaimIdRef.current = nodeId;
        if (effectiveModeRef.current === 'macro') {
          scheduleModeTransition('meso', null);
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
            targetLayout.mode === 'micro'
              ? DETAILED_FOCUS_ZOOM
              : clamp(getZoom(), 0.72, 1.0),
        });
        if (effectiveModeRef.current === 'macro') {
          scheduleModeTransition('meso', cam);
        } else if (cam) {
          commitCamera(cam, 240);
        }
      } else {
        pendingCenterClaimIdRef.current = nodeId;
        if (effectiveModeRef.current === 'macro') {
          scheduleModeTransition('meso', null);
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
      scheduleModeTransition,
    ],
  );

  const handleEnableAutoMode = useCallback(() => {
    cancelPendingFocus();
    const curTier = effectiveModeRef.current;
    const layouts = modeLayoutsRef.current;
    const microToMesoThreshold = resolveAutoZoomThresholds(
      mapFitAllZoomRef.current,
      zoomCoeffsRef.current,
    ).microToMeso;
    if (layouts && curTier === 'micro' && getZoom() < microToMesoThreshold) {
      const cam = computeFullFitForMode('meso', layouts, inspectorOpenRef.current);
      scheduleModeTransition('meso', cam, 'auto');
    } else {
      scheduleModeTransition(curTier, null, 'auto');
    }
  }, [cancelPendingFocus, computeFullFitForMode, getZoom, scheduleModeTransition]);

  const handleToggleAutoMode = useCallback(() => {
    if (detailModeRef.current === 'auto') {
      cancelPendingFocus();
      const curTier = effectiveModeRef.current;
      scheduleModeTransition(curTier, null, curTier);
      return;
    }
    handleEnableAutoMode();
  }, [cancelPendingFocus, handleEnableAutoMode, scheduleModeTransition]);

  const handleSetViewMode = useCallback(
    (nextMode: ZoomTier) => {
      cancelPendingFocus();
      const layouts = modeLayoutsRef.current;
      if (!layouts) {
        detailModeRef.current = nextMode;
        setDetailMode(nextMode);
        setAutoTier(nextMode);
        return;
      }
      if (nextMode === 'macro' && layouts.meso.clusterCount < 2) {
        return;
      }
      if (detailModeRef.current === nextMode) {
        handleEnableAutoMode();
        return;
      }
      if (nextMode === 'macro') {
        focusedClusterIdRef.current = null;
        setFocusedClusterId(null);
      }
      const metrics = getViewportMetrics(inspectorOpenRef.current);
      if (nextMode === 'micro') {
        if (selectedNodeId && layouts.micro.claims.some((c) => c.id === selectedNodeId)) {
          const cam = computeClaimCenterCamera(layouts.micro, selectedNodeId, {
            inspectorOpen: true,
            zoomOverride: DETAILED_FOCUS_ZOOM,
          });
          scheduleModeTransition('micro', cam, 'micro');
          return;
        }
        if (focusedClusterIdRef.current) {
          const cam =
            computeMicroFocusCamera(layouts.micro, getViewport(), metrics, {
              selectedNodeId,
              focusedClusterId: focusedClusterIdRef.current,
            }) ??
            computeModeFitCamera('micro', layouts.micro, metrics, {
              showMinimap: showMinimap && filteredNodes.length >= MINIMAP_NODE_THRESHOLD,
            });
          scheduleModeTransition('micro', cam, 'micro');
          return;
        }
      }
      const cam = computeModeFitCamera(nextMode, layouts[nextMode], metrics, {
        showMinimap: showMinimap && filteredNodes.length >= MINIMAP_NODE_THRESHOLD && nextMode !== 'macro',
      });
      scheduleModeTransition(nextMode, cam, nextMode);
    },
    [
      cancelPendingFocus,
      computeClaimCenterCamera,
      filteredNodes.length,
      getViewport,
      getViewportMetrics,
      handleEnableAutoMode,
      scheduleModeTransition,
      selectedNodeId,
      showMinimap,
    ],
  );

  const handleFitFullGraph = useCallback(() => {
    cancelPendingFocus();
    focusedClusterIdRef.current = null;
    setFocusedClusterId(null);
    const layouts = modeLayoutsRef.current;
    if (!layouts) return;
    userMovedViewportRef.current = false;
    void commitFullFit(effectiveModeRef.current, layouts, inspectorOpenRef.current, 240);
  }, [cancelPendingFocus, commitFullFit]);

  const searchResults = useMemo(() => {
    if (!searchOpen && searchPhase === 'hidden') return [];
    const allNodes = graph?.nodes ?? [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) {
      return [...allNodes]
        .sort((a, b) => {
          const pa = normalizeClaimPriority(a.priority) === 'core' ? 0 : 1;
          const pb = normalizeClaimPriority(b.priority) === 'core' ? 0 : 1;
          if (pa !== pb) return pa - pb;
          return (coreOrderById.get(a.id) ?? 9999) - (coreOrderById.get(b.id) ?? 9999);
        })
        .slice(0, 12);
    }
    const tokens = q.split(/\s+/).filter(Boolean);
    const scored: Array<{ node: GraphNode; score: number }> = [];
    for (const n of allNodes) {
      const idLow = n.id.toLowerCase();
      const titleClean = stripLatexToAccessibleText(n.title).toLowerCase();
      const clusterLow = getNodeClusterLabel(n).toLowerCase();
      const stmtLow = (n.statement ?? '').toLowerCase();
      const hay = `${idLow} ${titleClean} ${n.title.toLowerCase()} ${clusterLow} ${stmtLow}`;
      if (!tokens.every((tok) => hay.includes(tok))) continue;
      let score = 0;
      if (idLow.includes(q)) score += 60;
      if (titleClean.includes(q)) score += 40;
      if (clusterLow.includes(q)) score += 20;
      if (normalizeClaimPriority(n.priority) === 'core') score += 5;
      scored.push({ node: n, score });
    }
    scored.sort((a, b) => b.score - a.score || a.node.id.localeCompare(b.node.id));
    return scored.slice(0, 12).map((s) => s.node);
  }, [searchOpen, searchPhase, graph?.nodes, searchQuery, coreOrderById]);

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
      const claim = (n.data as ClaimCardData | undefined)?.claim;
      const status = claim ? effectiveStatusOf(claim) : 'draft';
      if (status === 'accepted') return '#3ec280';
      if (status === 'stale') return claim && isSoftStale(claim) ? '#d6ad58' : '#e3a73b';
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

  const showArchivedToggle = priorityStats.archived > 0;
  const activeStatusPills = (
    [
      ['active', 'Active', statusCounts.active],
      ['accepted', 'Accepted', statusCounts.accepted],
      ['draft', 'Draft', statusCounts.draft],
      ['stale', 'Stale', statusCounts.stale],
      ['refuted', 'Refuted', statusCounts.refuted],
      ['superseded', 'Superseded', statusCounts.superseded],
    ] as const
  ).filter(([, , count]) => count > 0);
  const showPrioritySection = showArchivedToggle;

  const filterControlsContent = (
    <>
      {activeStatusPills.length > 0 && (
        <div className="wb-status-group" role="group" aria-label="Filter claims by status">
          {activeStatusPills.map(([key, label, count]) => (
            <button
              key={key}
              type="button"
              className={`wb-filter-btn ${key === 'active' ? 'wb-pill-active-work' : ''} ${
                effectiveStatusFilter === key ? 'is-active' : ''
              }`.trim()}
              aria-pressed={effectiveStatusFilter === key}
              onMouseEnter={() => setHoveredFilter(key)}
              onMouseLeave={() =>
                setHoveredFilter((cur) => (cur === key ? null : cur))
              }
              onFocus={() => setHoveredFilter(key)}
              onBlur={() =>
                setHoveredFilter((cur) => (cur === key ? null : cur))
              }
              onClick={() => {
                cancelPendingFocus();
                setHoveredFilter(null);
                setStatusFilter(effectiveStatusFilter === key ? 'all' : key);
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
                <span className={`wb-dot wb-dot-${key}`} aria-hidden="true" />
              )}
              <span>{label}</span>
              <span className="wb-pill-count wb-num">{count}</span>
            </button>
          ))}
        </div>
      )}

      {showPrioritySection && activeStatusPills.length > 0 && (
        <span className="wb-subbar-sep" aria-hidden="true" />
      )}

      {showPrioritySection && (
        <div className="wb-scope-group" role="group" aria-label="Filter archived claims">
          {showArchivedToggle && (
            <button
              type="button"
              className={`wb-scope-btn ${showArchived ? 'is-active' : ''}`}
              aria-pressed={showArchived}
              onClick={() => {
                cancelPendingFocus();
                setShowArchived((v) => !v);
              }}
            >
              <span>Show archived ({priorityStats.archived})</span>
            </button>
          )}
        </div>
      )}
    </>
  );

  const searchTriggerButton = (
    <button
      type="button"
      className={`wb-btn wb-btn-compact wb-topbar-action-btn ${searchOpen ? 'wb-btn-accent' : 'wb-btn-ghost'}`}
      aria-label="Search claims"
      aria-expanded={searchOpen}
      onClick={() => {
        closePopover();
        setContextMenu(null);
        setSearchOpen((v) => !v);
      }}
    >
      <svg
        width="12"
        height="12"
        viewBox="0 0 16 16"
        fill="none"
        aria-hidden="true"
      >
        <circle cx="7.25" cy="7.25" r="4.75" stroke="currentColor" strokeWidth="1.45" />
        <path
          d="M11 11L14 14"
          stroke="currentColor"
          strokeWidth="1.45"
          strokeLinecap="round"
        />
      </svg>
      <span>Search</span>
      <kbd className="wb-kbd">{isMac ? '⌘K' : 'Ctrl+K'}</kbd>
    </button>
  );

  const acceptCleanTriggerButton =
    cleanDraftIds.length >= 2 ? (
      <button
        type="button"
        className="wb-btn wb-btn-compact wb-btn-ghost wb-accept-clean-btn"
        data-testid="accept-clean-btn"
        disabled={acceptingCleanBatch || acceptingClaimId !== null}
        title={`Accept all ${cleanDraftIds.length} draft claims with a clean cross-check (reversible in Changes)`}
        onClick={() => void handleAcceptCleanClaims()}
      >
        <span>
          {acceptingCleanBatch ? 'Accepting…' : `Accept clean (${cleanDraftIds.length})`}
        </span>
      </button>
    ) : null;

  const changesTriggerButton = hasAnyChanges ? (
    <button
      ref={changesBtnRef}
      type="button"
      className={`wb-btn wb-btn-compact wb-changes-header-btn ${
        activePopover === 'changes'
          ? 'wb-btn-accent'
          : pendingReviewCount > 0
            ? 'wb-btn-changes-unread'
            : 'wb-btn-ghost'
      }`}
      aria-expanded={activePopover === 'changes'}
      aria-haspopup="dialog"
      data-testid="changes-menu-btn"
      onClick={toggleChangesPopover}
    >
      <span>Changes</span>
      {pendingReviewCount > 0 && (
        <span className="wb-changes-badge wb-num">{pendingReviewCount}</span>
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
    </button>
  ) : null;

  const headerLeftPortal =
    headerLeftSlot && (activeStatusPills.length > 0 || showPrioritySection)
      ? createPortal(filterControlsContent, headerLeftSlot)
      : null;

  const unlinkedActiveCompute = useMemo(
    () => listUnlinkedActiveCompute(graph?.active_work),
    [graph?.active_work],
  );

  const liveComputePulseButton = useMemo(() => {
    if (unlinkedActiveCompute.length === 0) return null;
    const primary = unlinkedActiveCompute[0];
    const pct =
      typeof primary.progress?.pct === 'number' && Number.isFinite(primary.progress.pct)
        ? `${Math.round(primary.progress.pct)}%`
        : null;
    const extra = unlinkedActiveCompute.length > 1 ? ` +${unlinkedActiveCompute.length - 1}` : '';
    const shortTitle =
      primary.title.length > 26 ? `${primary.title.slice(0, 25).trimEnd()}…` : primary.title;
    const detail = [primary.summary, primary.progress?.stage].filter(Boolean).join(' · ');
    return (
      <button
        type="button"
        className="wb-btn wb-btn-compact wb-btn-ghost wb-live-compute-pulse"
        data-testid="live-compute-pulse"
        title={detail ? `${primary.title} — ${detail}` : `${primary.title} running`}
        onClick={() => onOpenComputeView?.(primary.study_id ?? null)}
      >
        <span className="wb-status-dot wb-status-running" aria-hidden="true" />
        <span>
          {shortTitle}
          {pct ? ` ${pct}` : ''}
          {extra}
        </span>
      </button>
    );
  }, [unlinkedActiveCompute, onOpenComputeView]);

  const headerActionsPortal = headerActionSlot
    ? createPortal(
        <>
          {liveComputePulseButton}
          {acceptCleanTriggerButton}
          {changesTriggerButton}
          {searchTriggerButton}
        </>,
        headerActionSlot,
      )
    : null;

  return (
    <div className="wb-map-shell" ref={shellRef}>
      {headerLeftPortal}
      {headerActionsPortal}
      <div className="wb-map-main">
        {!headerLeftSlot && (
          <div className="wb-subbar">
            <div className="wb-subbar-left">{filterControlsContent}</div>
            <div className="wb-subbar-right">
              {!headerActionSlot && acceptCleanTriggerButton}
              {!headerActionSlot && changesTriggerButton}
              {!headerActionSlot && searchTriggerButton}
            </div>
          </div>
        )}

        <div
          ref={workspaceRef}
          className={`wb-map-workspace ${isResizingInspector ? 'is-resizing' : ''}`}
        >
        <div
          ref={canvasRef}
          className="wb-map-canvas"
          data-view-mode={effectiveMode}
          data-zoom-tier={effectiveMode}
          data-detail-mode={detailMode}
          data-inspector-open={selectedNode ? 'true' : undefined}
          data-minimap-open={minimapVisible ? 'true' : undefined}
          data-legend-open={legendPhase !== 'hidden' ? 'true' : undefined}
          data-popover-open={activePopover !== 'none' ? activePopover : undefined}
          data-testid="knowledge-map-canvas"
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
              <p className="wb-empty-title">No claims match the active filters</p>
              <p className="wb-empty-sub">
                Clear the active filter{priorityStats.archived > 0 && !showArchived ? ' or show archived claims' : ''} to inspect the map.
              </p>
              <button
                type="button"
                className="wb-btn wb-btn-subtle"
                onClick={() => {
                  cancelPendingFocus();
                  setStatusFilter('all');
                  if (priorityStats.archived > 0 && priorityStats.core === 0 && priorityStats.supporting === 0) {
                    setShowArchived(true);
                  }
                }}
              >
                Reset filters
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
            <div
              ref={flowStageRef}
              className="wb-tier-stage"
              data-drag-mode={effectiveDragMode}
              data-space-panning={spacePanning ? 'true' : undefined}
              data-marquee-dragging={marqueeSelection !== null ? 'true' : undefined}
            >
              <FocusConeStoreContext.Provider value={focusStore}>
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
                  panOnDrag={effectiveDragMode === 'pan' ? PAN_ON_DRAG_PAN : PAN_ON_DRAG_SELECT}
                  selectionKeyCode={null}
                  paneClickDistance={6}
                  zoomOnDoubleClick={false}
                  nodesDraggable={false}
                  nodesConnectable={false}
                  elementsSelectable
                  proOptions={FLOW_PRO_OPTIONS}
                  onMoveStart={handleFlowMoveStart}
                  onMove={handleFlowMove}
                  onPaneClick={handleFlowPaneClick}
                  onPaneContextMenu={handleFlowPaneContextMenu}
                  onEdgeClick={handleFlowEdgeClick}
                  onEdgeContextMenu={handleFlowEdgeContextMenu}
                  onEdgeMouseEnter={handleFlowEdgeMouseEnter}
                  onEdgeMouseMove={handleFlowEdgeMouseMove}
                  onEdgeMouseLeave={handleFlowEdgeMouseLeave}
                >
                  <svg className="wb-arrow-defs" aria-hidden="true">
                    <defs>
                      {(
                        [
                          ['wb-arrow-macro', 'var(--edge-macro)'],
                          ['wb-arrow-brand', 'var(--brand)'],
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
                    variant={BackgroundVariant.Lines}
                    gap={28}
                    lineWidth={1}
                    color={
                      theme === 'light'
                        ? 'rgba(0, 0, 0, 0.045)'
                        : 'rgba(255, 255, 255, 0.035)'
                    }
                  />

                  {minimapVisible && (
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
              </FocusConeStoreContext.Provider>
              {marqueeSelection !== null && marqueeRectRef.current && (
                <div
                  ref={marqueeBoxRef}
                  className="wb-marquee-box"
                  data-testid="map-marquee-box"
                  style={{
                    left: `${marqueeRectRef.current.left}px`,
                    top: `${marqueeRectRef.current.top}px`,
                    width: `${marqueeRectRef.current.width}px`,
                    height: `${marqueeRectRef.current.height}px`,
                  }}
                  aria-hidden="true"
                />
              )}
            </div>
          )}

          {changesPhase !== 'hidden' && (
            <div
              ref={popoverRef}
              className="wb-popover wb-popover-changes"
              role="dialog"
              aria-label="Map changes and review queue"
              data-testid="changes-dropdown"
              data-state={changesPhase}
              aria-hidden={changesPhase === 'closing' ? true : undefined}
            >
              <div className="wb-popover-head">
                <div className="wb-popover-head-title">
                  <strong className="wb-popover-heading">Changes</strong>
                  {pendingReviewCount > 0 && (
                    <span className="wb-changes-badge wb-num">{pendingReviewCount}</span>
                  )}
                </div>
                <button
                  type="button"
                  className="wb-icon-btn"
                  aria-label="Close changes menu"
                  title="Close (Esc)"
                  onClick={closePopover}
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
                        const affectedCount =
                          typeof pr.affected_count === 'number'
                            ? pr.affected_count
                            : overlay.affectedNodeIds.size;
                        const busy =
                          applyingPrId !== null ||
                          dismissingPrId !== null ||
                          refreshingPrId !== null;
                        const refreshNotice = prRefreshNotices[pr.proposal_id];
                        const isOutdatedDraft = Boolean(pr.outdated ?? pr.concurrency_conflict);
                        const canEditorialApprove =
                          Array.isArray(pr.operations) &&
                          pr.operations.some(
                            (op) => (op?.op ?? '').trim().toLowerCase() === 'update_node',
                          );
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
                                  isOutdatedDraft && (
                                    <span className="wb-conflict-pill">Outdated</span>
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
                              <div role="status" className="wb-change-notice">
                                {refreshNotice.reason}
                              </div>
                            ) : (
                              isOutdatedDraft && (
                                <div role="status" className="wb-change-notice">
                                  {pr.stale_reason ||
                                    'Outdated draft: target claims changed since draft. Refresh preview before approving.'}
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
                                  frameProposalOnMap(overlay, { switchToCompactIfSections: true });
                                }}
                              >
                                Focus on map
                              </button>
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
                                (isOutdatedDraft ? (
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
                                  <>
                                    {canEditorialApprove && (
                                      <button
                                        type="button"
                                        className="wb-btn wb-btn-subtle wb-btn-compact"
                                        data-testid="approve-editorial-btn"
                                        title="Apply wording or clarification edits without marking downstream claims stale"
                                        disabled={busy}
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          void handleApplyProposal(pr, {
                                            propagateStaleness: false,
                                          });
                                        }}
                                      >
                                        {applyingPrId === pr.proposal_id &&
                                        applyingPrMode === 'editorial'
                                          ? 'Approving…'
                                          : 'Approve (editorial)'}
                                      </button>
                                    )}
                                    <button
                                      type="button"
                                      className="wb-btn wb-btn-accent wb-btn-compact"
                                      disabled={busy}
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        void handleApplyProposal(pr);
                                      }}
                                    >
                                      {applyingPrId === pr.proposal_id &&
                                      applyingPrMode !== 'editorial'
                                        ? 'Approving…'
                                        : 'Approve'}
                                    </button>
                                  </>
                                ))}
                            </div>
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
                    </div>

                    <div className="wb-history-list">
                      {changeHistory.map((entry) => {
                        const overlay =
                          historyOverlaysById.get(entry.change_id) ??
                          buildHistoryPreviewOverlay(entry);
                        const isPreviewing =
                          changesPreview?.kind === 'history' &&
                          changesPreview.changeId === entry.change_id;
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
                              entry.reverted ? 'is-reverted' : ''
                            }`}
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
                                frameProposalOnMap(overlay, { switchToCompactIfSections: true });
                              }
                            }}
                          >
                            <div className="wb-history-meta">
                              <span
                                className={`wb-history-actor ${
                                  entry.actor_kind === 'researcher' ? 'is-researcher' : 'is-agent'
                                }`}
                              >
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
                                      frameProposalOnMap(overlay, { switchToCompactIfSections: true });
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
                  </section>
                )}
              </div>
            </div>
          )}

          {legendPhase !== 'hidden' && (
            <aside
              ref={legendPopoverRef}
              className="wb-map-legend wb-map-legend-popover"
              data-state={legendPhase}
              aria-hidden={legendPhase === 'closing' ? true : undefined}
              aria-label="Knowledge map legend"
              data-testid="map-legend"
            >
              <div className="wb-map-legend-groups">
                <div className="wb-map-legend-group" role="group" aria-label="Card">
                  <span className="wb-map-legend-heading">Card</span>
                  <span className="wb-map-legend-items">
                    <span className="wb-map-legend-item">
                      <span className="wb-map-legend-swatch wb-map-legend-swatch-core" aria-hidden="true" />
                      Core
                    </span>
                    <span className="wb-map-legend-item">
                      <span className="wb-map-legend-swatch wb-map-legend-swatch-supporting" aria-hidden="true" />
                      Supporting
                    </span>
                    {showArchived && (
                      <span className="wb-map-legend-item">
                        <span className="wb-map-legend-swatch wb-map-legend-swatch-archived" aria-hidden="true" />
                        Archived
                      </span>
                    )}
                  </span>
                </div>
                <div className="wb-map-legend-group" role="group" aria-label="Cross-check">
                  <span className="wb-map-legend-heading">Cross-check</span>
                  <span className="wb-map-legend-items">
                    <span className="wb-map-legend-item">
                      <span className="wb-card-cc-icon is-clean" aria-hidden="true">✓</span>
                      Clean
                    </span>
                    <span className="wb-map-legend-item">
                      <span className="wb-card-cc-icon is-discrepancy" aria-hidden="true">△</span>
                      Discrepancy
                    </span>
                  </span>
                </div>
                {effectiveMode !== 'macro' && (
                  <div className="wb-map-legend-group" role="group" aria-label="Edges">
                    <span className="wb-map-legend-heading">Edges</span>
                    <span className="wb-map-legend-items">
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
                    </span>
                  </div>
                )}
              </div>
              <button
                type="button"
                className="wb-map-legend-close"
                aria-label="Hide legend"
                title="Hide legend"
                onClick={handleToggleLegend}
              >
                <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true">
                  <path
                    d="M3 3L9 9M9 3L3 9"
                    stroke="currentColor"
                    strokeWidth="1.5"
                    strokeLinecap="round"
                  />
                </svg>
              </button>
            </aside>
          )}

          {hasVisibleGraph && activeMultiSelection && (
            <MapSelectionBar
              selection={activeMultiSelection}
              sections={allSections}
              busy={batchBusy}
              onClear={clearAllSelections}
              onQuoteClaims={handleQuoteClaimsBatch}
              onAcceptClaims={(claims) => void handleAcceptClaimsBatch(claims)}
              onMarkClaimsStale={(claims) => void handleMarkClaimsStaleBatch(claims)}
              onCrosscheckClaims={(claims, mode) => void handleCrosscheckClaimsBatch(claims, mode)}
              onMoveClaimsSection={(claims, cluster) =>
                void handleMoveClaimsSectionBatch(claims, cluster)
              }
              onPromptNewSectionForClaims={handleOpenNewSectionBatchDialog}
              onSetClaimsRole={(claims, priority) => void handleSetClaimsRoleBatch(claims, priority)}
              onLinkTwoClaims={handleOpenLinkClaimsDialog}
              onCopyClaimIds={(claims) => void handleCopyClaimIdsBatch(claims)}
              onDeleteClaims={handleRequestDeleteClaimsBatch}
              onQuoteSections={handleQuoteSectionsBatch}
              onCrosscheckSectionsUnchecked={(secs, claims) =>
                void handleCrosscheckSectionsUnchecked(secs, claims)
              }
              onMergeSections={handleOpenMergeSectionsDialog}
              onSelectSectionClaims={handleSelectSectionClaimsBatch}
              onToggleCollapseSections={handleToggleCollapseSectionsBatch}
              onCopySectionIds={(secs) => void handleCopySectionIdsBatch(secs)}
              onQuoteEdges={handleQuoteEdgesBatch}
              onRemoveEdges={handleRequestRemoveEdgesBatch}
            />
          )}

          {hasVisibleGraph && (
            <div className="wb-zoom-dock wb-zoom-dock-floating" role="toolbar" aria-label="Map view and zoom controls">
              <div className="wb-tier-group wb-drag-mode-group" role="group" aria-label="Canvas drag tool">
                <button
                  type="button"
                  data-drag-tool="select"
                  className={`wb-dock-btn wb-dock-tool-btn ${effectiveDragMode === 'select' ? 'is-active' : ''}`}
                  aria-pressed={effectiveDragMode === 'select'}
                  aria-label="Select tool (V)"
                  title="Select tool (V) — drag to marquee-select, Space+drag or middle-drag to pan"
                  onClick={() => handleSetDragMode('select')}
                >
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path
                      d="M3.2 2.4L12.6 8.3L8.2 9.4L6.1 13.4L3.2 2.4Z"
                      stroke="currentColor"
                      strokeWidth="1.4"
                      strokeLinejoin="round"
                    />
                  </svg>
                </button>
                <button
                  type="button"
                  data-drag-tool="pan"
                  className={`wb-dock-btn wb-dock-tool-btn ${effectiveDragMode === 'pan' ? 'is-active' : ''}`}
                  aria-pressed={effectiveDragMode === 'pan'}
                  aria-label="Hand pan tool (H)"
                  title="Hand tool (H) — drag to pan (or hold Space anytime)"
                  onClick={() => handleSetDragMode('pan')}
                >
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path
                      d="M5.2 8.2V3.8C5.2 3.25 5.65 2.8 6.2 2.8C6.75 2.8 7.2 3.25 7.2 3.8V7.4M7.2 7.2V2.9C7.2 2.35 7.65 1.9 8.2 1.9C8.75 1.9 9.2 2.35 9.2 2.9V7.4M9.2 7.2V3.7C9.2 3.15 9.65 2.7 10.2 2.7C10.75 2.7 11.2 3.15 11.2 3.7V7.6M11.2 7.6V5.1C11.2 4.55 11.65 4.1 12.2 4.1C12.75 4.1 13.2 4.55 13.2 5.1V9.5C13.2 12 11.4 13.9 8.9 13.9H7.4C5.7 13.9 4.5 13 3.7 11.6L2.4 9.2C2.1 8.65 2.3 7.95 2.85 7.65C3.35 7.38 4 7.55 4.35 8.05L5.2 9.2"
                      stroke="currentColor"
                      strokeWidth="1.25"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </button>
              </div>
              <span className="wb-dock-sep" aria-hidden="true" />
              <div className="wb-tier-group" role="group" aria-label="View detail mode">
                <button
                  type="button"
                  data-detail-mode="auto"
                  className={`wb-dock-btn wb-dock-auto ${detailMode === 'auto' ? 'is-active' : ''}`}
                  aria-pressed={detailMode === 'auto'}
                  title={
                    detailMode === 'auto'
                      ? 'Auto zoom is on (click to turn off and pin the current view)'
                      : 'Automatically switch between Macro, Meso, and Micro when zooming'
                  }
                  onClick={handleToggleAutoMode}
                >
                  <span className="wb-auto-dot" aria-hidden="true" />
                  Auto
                </button>
                {TIER_BUTTONS.filter(({ tier }) => tier !== 'macro' || clusterCount >= 2).map(
                  ({ tier, label }) => {
                    const isPinned = detailMode === tier;
                    const isCurrent = effectiveMode === tier;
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
                        onClick={() => handleSetViewMode(tier)}
                      >
                        {label}
                      </button>
                    );
                  },
                )}
              </div>

              <span className="wb-dock-sep" aria-hidden="true" />

              <button
                type="button"
                className="wb-dock-btn"
                aria-label="Zoom out"
                title="Zoom out"
                onClick={() => {
                  userMovedViewportRef.current = true;
                  const vp = getViewport();
                  const nextZoom = Math.max(zoomLimits.minZoom, vp.zoom / 1.25);
                  const metrics = getViewportMetrics(inspectorOpenRef.current);
                  const { width: availW, height: availH } = availableCanvasSize(metrics);
                  const cx = availW / 2;
                  const cy = availH / 2;
                  const wx = (cx - vp.x) / vp.zoom;
                  const wy = (cy - vp.y) / vp.zoom;
                  const nextVp: ViewportTransform = {
                    x: cx - wx * nextZoom,
                    y: cy - wy * nextZoom,
                    zoom: nextZoom,
                  };
                  if (evaluateAutoZoomTransition(nextVp)) return;
                  void zoomTo(nextZoom, { duration: 180 });
                }}
              >
                −
              </button>
              <button
                type="button"
                className="wb-dock-btn"
                aria-label="Zoom in"
                title="Zoom in"
                onClick={() => {
                  userMovedViewportRef.current = true;
                  const vp = getViewport();
                  const nextZoom = Math.min(zoomLimits.maxZoom, vp.zoom * 1.25);
                  const metrics = getViewportMetrics(inspectorOpenRef.current);
                  const { width: availW, height: availH } = availableCanvasSize(metrics);
                  const cx = availW / 2;
                  const cy = availH / 2;
                  const wx = (cx - vp.x) / vp.zoom;
                  const wy = (cy - vp.y) / vp.zoom;
                  const nextVp: ViewportTransform = {
                    x: cx - wx * nextZoom,
                    y: cy - wy * nextZoom,
                    zoom: nextZoom,
                  };
                  if (evaluateAutoZoomTransition(nextVp)) return;
                  void zoomTo(nextZoom, { duration: 180 });
                }}
              >
                +
              </button>
              <button
                type="button"
                className="wb-dock-btn"
                title="Fit map to view"
                onClick={handleFitFullGraph}
              >
                Fit
              </button>
              {canShowMinimap && (
                <button
                  type="button"
                  className={`wb-dock-btn ${showMinimap ? 'is-active' : ''}`}
                  aria-pressed={showMinimap}
                  onClick={() => setShowMinimap((v) => !v)}
                >
                  Minimap
                </button>
              )}
              <button
                ref={legendBtnRef}
                type="button"
                className={`wb-dock-btn wb-dock-help-btn ${showLegend ? 'is-active' : ''}`}
                aria-label="Map legend"
                aria-expanded={showLegend}
                title="Legend"
                onClick={handleToggleLegend}
              >
                ?
              </button>
            </div>
          )}

          {hasVisibleGraph && showZoomTuner && (
            <ZoomTransitionTuner
              coeffs={zoomCoeffs}
              onChangeCoeffs={handleChangeZoomCoeffs}
              effectiveMode={effectiveMode}
              detailMode={detailMode}
              canMacro={clusterCount >= 2}
              mapFitAllZoom={zoomLimits.mapFitAllZoom}
              canvasSize={canvasSize}
              transport={transport}
              onEnableAutoMode={handleEnableAutoMode}
              onClose={() => handleToggleZoomTuner(false)}
            />
          )}

          {edgeTooltipPresence.mounted && edgeTooltipPresence.presented && (
            <EdgeTooltip
              tooltip={edgeTooltipPresence.presented}
              state={edgeTooltipPresence.phase as Exclude<PresencePhase, 'hidden'>}
              bounds={canvasSize}
              onClose={() => setEdgeTooltip(null)}
            />
          )}

          {contextMenuPresence.mounted && contextMenuPresence.presented && (
            <ContextMenu
              menu={contextMenuPresence.presented}
              state={contextMenuPresence.phase as Exclude<PresencePhase, 'hidden'>}
              bounds={canvasSize}
              sections={allSections}
              actions={contextMenuActions}
              onClose={() => setContextMenu(null)}
            />
          )}

          {linkDialogPresence.mounted && linkDialogPresence.presented && (
            <LinkClaimsModal
              source={linkDialogPresence.presented.source}
              target={linkDialogPresence.presented.target}
              state={linkDialogPresence.phase as Exclude<PresencePhase, 'hidden'>}
              busy={linkDialogBusy}
              error={linkDialogError}
              onClose={() => {
                if (!linkDialogBusy) setLinkDialog(null);
              }}
              onSubmit={(payload) => void handleSubmitLinkDialog(payload)}
            />
          )}

          {confirmDeletePresence.mounted && confirmDeletePresence.presented && (() => {
            const activeConfirmDelete = confirmDeletePresence.presented;
            const confirmPhase = confirmDeletePresence.phase;
            const isClaimsDelete =
              activeConfirmDelete.kind === 'claim' || activeConfirmDelete.kind === 'claims-batch';
            const modalTitle =
              activeConfirmDelete.kind === 'claim'
                ? 'Delete claim'
                : activeConfirmDelete.kind === 'claims-batch'
                  ? `Delete ${formatClaimCount(activeConfirmDelete.claims.length)}`
                  : activeConfirmDelete.kind === 'edges-batch'
                    ? `Remove ${formatLinkCount(activeConfirmDelete.edges.length)}`
                    : 'Remove link';
            return (
              <div
                className="wb-modal-backdrop"
                data-state={confirmPhase}
                aria-hidden={confirmPhase === 'closing' ? true : undefined}
                onClick={() => {
                  if (!confirmDeleteBusy) setConfirmDelete(null);
                }}
              >
                <div
                  className="wb-modal wb-modal-dialog"
                  role="dialog"
                  aria-modal="true"
                  aria-label={modalTitle}
                  data-testid="confirm-delete-modal"
                  data-state={confirmPhase}
                  onClick={(e) => e.stopPropagation()}
                >
                  <div className="wb-modal-head">
                    <strong className="wb-modal-title">{modalTitle}</strong>
                    <button
                      type="button"
                      className="wb-icon-btn"
                      aria-label="Close dialog"
                      disabled={confirmDeleteBusy}
                      onClick={() => setConfirmDelete(null)}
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
                  <p className="wb-modal-sub">
                    {activeConfirmDelete.kind === 'claim' ? (
                      activeConfirmDelete.connectedEdgeCount > 0 ? (
                        <>
                          Delete claim <span className="wb-num">{activeConfirmDelete.claim.id}</span> and
                          remove{' '}
                          <span className="wb-num">
                            {formatLinkCount(activeConfirmDelete.connectedEdgeCount)}
                          </span>
                          ? You can undo this later in Changes.
                        </>
                      ) : (
                        <>
                          Delete claim <span className="wb-num">{activeConfirmDelete.claim.id}</span>? You
                          can undo this later in Changes.
                        </>
                      )
                    ) : activeConfirmDelete.kind === 'claims-batch' ? (
                      <>
                        Delete{' '}
                        <span className="wb-num">
                          {activeConfirmDelete.claims
                            .slice(0, 5)
                            .map((c) => c.id)
                            .join(', ')}
                          {activeConfirmDelete.claims.length > 5
                            ? ` +${activeConfirmDelete.claims.length - 5} more`
                            : ''}
                        </span>
                        {activeConfirmDelete.connectedEdgeCount > 0 ? (
                          <>
                            {' '}
                            and remove{' '}
                            <span className="wb-num">
                              {formatLinkCount(activeConfirmDelete.connectedEdgeCount)}
                            </span>
                          </>
                        ) : null}
                        ? You can undo this as one step in Changes.
                      </>
                    ) : activeConfirmDelete.kind === 'edges-batch' ? (
                      <>
                        Remove{' '}
                        <span className="wb-num">
                          {formatLinkCount(activeConfirmDelete.edges.length)}
                        </span>{' '}
                        from the Knowledge Map? You can undo this as one step in Changes.
                      </>
                    ) : (
                      <>
                        Remove <strong>{activeConfirmDelete.relationLabel}</strong> link between{' '}
                        <strong>
                          {stripLatexToAccessibleText(
                            activeConfirmDelete.sourceTitle || activeConfirmDelete.edge.source,
                          )}
                        </strong>{' '}
                        and{' '}
                        <strong>
                          {stripLatexToAccessibleText(
                            activeConfirmDelete.targetTitle || activeConfirmDelete.edge.target,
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
                        ? isClaimsDelete
                          ? 'Deleting…'
                          : 'Removing…'
                        : isClaimsDelete
                          ? 'Delete'
                          : 'Remove'}
                    </button>
                  </div>
                </div>
              </div>
            );
          })()}

          {sectionDialogPresence.mounted && sectionDialogPresence.presented && (() => {
            const activeSectionDialog = sectionDialogPresence.presented;
            const sectionPhase = sectionDialogPresence.phase;
            const dialogHeading =
              activeSectionDialog.kind === 'new-section' ||
              activeSectionDialog.kind === 'new-section-batch'
                ? 'Move to new section'
                : activeSectionDialog.kind === 'merge-sections'
                  ? 'Merge sections'
                  : 'Rename section';
            const submitLabel =
              activeSectionDialog.kind === 'new-section' ||
              activeSectionDialog.kind === 'new-section-batch'
                ? 'Move'
                : activeSectionDialog.kind === 'merge-sections'
                  ? 'Merge'
                  : 'Rename';
            return (
              <div
                className="wb-modal-backdrop"
                data-state={sectionPhase}
                aria-hidden={sectionPhase === 'closing' ? true : undefined}
                onClick={() => {
                  if (!sectionDialogBusy) setSectionDialog(null);
                }}
              >
                <form
                  className="wb-modal-dialog"
                  role="dialog"
                  aria-modal="true"
                  aria-label={dialogHeading}
                  data-testid="section-modal-dialog"
                  data-state={sectionPhase}
                  onClick={(e) => e.stopPropagation()}
                  onSubmit={(e) => {
                    e.preventDefault();
                    void handleSubmitSectionDialog();
                  }}
                >
                  <div className="wb-modal-head">
                    <strong className="wb-modal-title">{dialogHeading}</strong>
                    <button
                      type="button"
                      className="wb-icon-btn"
                      aria-label="Close dialog"
                      disabled={sectionDialogBusy}
                      onClick={() => setSectionDialog(null)}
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
                  <p className="wb-modal-sub">
                    {activeSectionDialog.kind === 'new-section' ? (
                      <>
                        Assign <span className="wb-num">{activeSectionDialog.claim.id}</span> to a new map
                        section.
                      </>
                    ) : activeSectionDialog.kind === 'new-section-batch' ? (
                      <>
                        Move{' '}
                        <span className="wb-num">
                          {formatClaimCount(activeSectionDialog.claims.length)}
                        </span>{' '}
                        to a new map section.
                      </>
                    ) : activeSectionDialog.kind === 'merge-sections' ? (
                      <>
                        Merge{' '}
                        <span className="wb-num">
                          {activeSectionDialog.sourceLabels.length} sections
                        </span>{' '}
                        (
                        <span className="wb-num">
                          {formatClaimCount(activeSectionDialog.claimCount)}
                        </span>
                        ) into one section name.
                      </>
                    ) : (
                      <>
                        Rename section <span className="wb-num">§{activeSectionDialog.sectionIndex}</span>{' '}
                        across all claims currently in &ldquo;{activeSectionDialog.oldCluster}&rdquo;.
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
                      {sectionDialogBusy ? 'Saving…' : submitLabel}
                    </button>
                  </div>
                </form>
              </div>
            );
          })()}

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

          {searchPhase !== 'hidden' && (
            <div
              className="wb-search-backdrop"
              data-state={searchPhase}
              aria-hidden={searchPhase === 'closing' ? true : undefined}
              onClick={() => setSearchOpen(false)}
            >
              <div
                className="wb-search-dialog"
                role="dialog"
                aria-modal="true"
                aria-label="Jump to claim"
                data-state={searchPhase}
                onClick={(e) => e.stopPropagation()}
              >
                <div className="wb-search-input-row">
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 16 16"
                    fill="none"
                    className="wb-search-icon"
                    aria-hidden="true"
                  >
                    <circle cx="7.25" cy="7.25" r="4.75" stroke="currentColor" strokeWidth="1.45" />
                    <path
                      d="M11 11L14 14"
                      stroke="currentColor"
                      strokeWidth="1.45"
                      strokeLinecap="round"
                    />
                  </svg>
                  <input
                    ref={searchInputRef}
                    type="text"
                    className="wb-search-input"
                    aria-label="Search claims"
                    placeholder="Jump to claim by ID, title, or section…"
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
                    title="Close (Esc)"
                    onClick={() => setSearchOpen(false)}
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
                          <span
                            className={`wb-dot wb-dot-${effectiveStatusOf(item)}${isSoftStale(item) ? ' wb-dot-stale-soft' : ''}`}
                            aria-hidden="true"
                          />
                          <span className="wb-search-row-body">
                            <span className="wb-search-row-title">
                              <MathText text={item.title} inlineOnly htmlOnly />
                            </span>
                            <span className="wb-search-row-meta wb-num">
                              <span>{item.id}</span>
                              <span aria-hidden="true">·</span>
                              <span>{getNodeClusterLabel(item)}</span>
                              <span aria-hidden="true">·</span>
                              <span>{formatClaimPriorityLabel(prio, coreOrderById.get(item.id) ?? null)}</span>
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

        </div>

        {selectedNode && (
          <>
            <div
              className={`wb-split-sash ${isResizingInspector ? 'is-dragging' : ''}`}
              role="separator"
              aria-orientation="vertical"
              aria-label="Resize claim inspector"
              aria-valuemin={INSPECTOR_MIN_WIDTH_PX}
              aria-valuemax={INSPECTOR_MAX_WIDTH_PX}
              aria-valuenow={effectiveInspectorWidth}
              tabIndex={0}
              title="Drag to resize · Double-click to reset"
              onPointerDown={handleInspectorSashPointerDown}
              onPointerMove={handleInspectorSashPointerMove}
              onPointerUp={handleInspectorSashPointerUp}
              onPointerCancel={handleInspectorSashPointerUp}
              onDoubleClick={handleResetInspectorWidth}
              onKeyDown={handleInspectorSashKeyDown}
            />
            <ClaimInspector
              node={selectedNode}
              coreOrder={coreOrderById.get(selectedNode.id) ?? null}
              state="open"
              style={inspectorStyle}
              allNodes={graph?.nodes ?? EMPTY_NODES}
              edges={graph?.edges ?? EMPTY_EDGES}
              proposals={proposals}
              activeWork={activeWorkByClaim.get(selectedNode.id) ?? EMPTY_WORK_ITEMS}
              transport={transport}
              onSelectNode={handleSelectNode}
              onClose={handleCloseInspector}
              onOpenProposals={openChangesPopover}
              onQuoteClaim={handleQuoteClaim}
              onAcceptClaim={handleInspectorAcceptClaim}
              acceptingClaim={acceptingClaimId === selectedNode.id}
              onCrosscheckClaim={handleInspectorCrosscheckClaim}
              onReviseClaim={handleInspectorReviseClaim}
              onFocusAcpiraSession={handleInspectorFocusAcpiraSession}
              onOpenComputeView={handleOpenComputeJob}
              onUnlinkActivity={handleInspectorUnlinkActivity}
              onZoomFigure={handleOpenLightbox}
            />
          </>
        )}
        </div>

        {activeLightbox && (() => {
            const slideNode =
              activeLightbox.node ??
              (selectedNodeId ? graph?.nodes.find((n) => n.id === selectedNodeId) : undefined);
            const liveSlideNode = slideNode
              ? (graph?.nodes.find((n) => n.id === slideNode.id) ?? slideNode)
              : undefined;
            const slideEffStatus = liveSlideNode ? effectiveStatusOf(liveSlideNode) : 'draft';
            const slideDirectStale = liveSlideNode ? isDirectStale(liveSlideNode) : false;
            const slideSoftStale = liveSlideNode ? isSoftStale(liveSlideNode) : false;
            const canAcceptSlide = Boolean(liveSlideNode && canAcceptClaim(liveSlideNode));
            const canCrosscheckSlide = Boolean(liveSlideNode && canCrosscheckClaim(liveSlideNode));
            const slideActiveCrosscheck = liveSlideNode
              ? ((activeWorkByClaim.get(liveSlideNode.id) ?? []).find(
                  (w) => w.kind === 'agent' && w.role === 'verify',
                ) ?? null)
              : null;
            const slidePunchline = liveSlideNode ? selectCardTakeawayText(liveSlideNode) : '';
            const deduplicatedNotesStmt = liveSlideNode?.statement
              ? deduplicateStatementForNotes(liveSlideNode.statement, slidePunchline)
              : '';
            const slideNotesBlocks = deduplicatedNotesStmt
              ? parseStatementBlocks(deduplicatedNotesStmt)
              : [];
            const slideFilePath = liveSlideNode
              ? (liveSlideNode.file ?? '').trim() || `lemmata/claims/${liveSlideNode.id}.md`
              : '';

            const slideFigureCaption = liveSlideNode
              ? resolveClaimFigureCaption(
                  activeLightbox.path,
                  activeLightbox.name,
                  liveSlideNode.figure_previews,
                  liveSlideNode.artifacts,
                  activeLightbox.caption,
                )
              : activeLightbox.caption;

            return (
              <ExpandedSlideView
                open={Boolean(lightboxFigure)}
                src={activeLightbox.src}
                alt={stripLatexToAccessibleText(activeLightbox.name || activeLightbox.title)}
                figurePath={activeLightbox.path}
                figureFilename={activeLightbox.name}
                figureCaption={slideFigureCaption}
                eyebrow={
                  liveSlideNode
                    ? `${liveSlideNode.cluster || liveSlideNode.topic || 'General'} · ${liveSlideNode.id}`
                    : undefined
                }
                title={liveSlideNode?.title ?? activeLightbox.title}
                badges={
                  liveSlideNode ? (
                    <div className="wb-inspector-meta-line wb-num">
                      <span
                        className={`wb-dot wb-dot-${slideEffStatus}${slideSoftStale ? ' wb-dot-stale-soft' : ''}`}
                        aria-hidden="true"
                      />
                      <span className="wb-inspector-meta-main">
                        <span className="wb-inspector-id" title={liveSlideNode.id}>
                          {liveSlideNode.id}
                        </span>
                        <span className="wb-meta-sep" aria-hidden="true">·</span>
                        <span
                          className={`wb-inspector-status wb-status-text-${slideEffStatus}${slideSoftStale ? ' wb-status-text-stale-soft' : ''}`}
                        >
                          {formatNodeStatusLabel(liveSlideNode)}
                        </span>
                        <span className="wb-meta-sep" aria-hidden="true">·</span>
                        <span className="wb-inspector-kind">
                          {formatClaimKindLabel(liveSlideNode.kind)}
                        </span>
                      </span>
                    </div>
                  ) : undefined
                }
                crosscheckBar={
                  liveSlideNode && canCrosscheckSlide ? (
                    <CrosscheckStrip
                      node={liveSlideNode}
                      nodeById={nodeById}
                      activeCrosscheckWork={slideActiveCrosscheck}
                      onSelectNode={handleSelectNode}
                      onCrosscheckClaim={(claim) => void handleCrosscheckClaim(claim)}
                      onReviseClaim={(claim) => void handleCrosscheckClaim(claim, 'revise')}
                      onFocusAcpiraSession={(sessionId) => void handleFocusAcpiraSession(sessionId)}
                      testId="expanded-slide-crosscheck"
                    />
                  ) : undefined
                }
                punchline={slidePunchline || undefined}
                notesContent={
                  slideNotesBlocks.length > 0 ? (
                    <div className="wb-statement">
                      {renderStatementBlocks(slideNotesBlocks, { htmlOnly: false })}
                    </div>
                  ) : undefined
                }
                actions={
                  liveSlideNode ? (
                    <>
                      {canAcceptSlide && (
                        <button
                          type="button"
                          className="wb-btn wb-btn-accept wb-btn-compact"
                          data-testid="expanded-slide-accept-btn"
                          title={
                            slideDirectStale
                              ? 'Accept this claim without editing — clears staleness and stops downstream cascade'
                              : 'Accept this claim as reviewed'
                          }
                          disabled={acceptingClaimId === liveSlideNode.id}
                          onClick={() => void handleAcceptClaim(liveSlideNode)}
                        >
                          {acceptingClaimId === liveSlideNode.id ? 'Accepting…' : 'Accept'}
                        </button>
                      )}
                      <button
                        type="button"
                        className="wb-btn wb-btn-subtle wb-btn-compact"
                        onClick={() => handleQuoteClaim(liveSlideNode)}
                      >
                        Quote
                      </button>
                      {slideFilePath && (
                        <button
                          type="button"
                          className="wb-btn wb-btn-subtle wb-btn-compact"
                          onClick={() => void transport.openFile(slideFilePath)}
                        >
                          Open file
                        </button>
                      )}
                    </>
                  ) : undefined
                }
                transport={transport}
                onClose={() => setLightboxFigure(null)}
                onExited={() => setPresentedLightbox(null)}
              />
            );
          })()}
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
