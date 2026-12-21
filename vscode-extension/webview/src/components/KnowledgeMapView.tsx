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
  useViewport,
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
  useMemo,
  useRef,
  useState,
} from 'react';

import {
  basenameOf,
  formatClaimCount,
  formatClaimPriorityLabel,
  formatEdgeKind,
  formatLinkCount,
  formatStatusLabel,
  normalizeClaimPriority,
  parseProposalChangesFallback,
  sanitizeDisplayText,
  truncateMathAwareTitle,
} from '../physicsFormat';
import type {
  FocusRequest,
  GraphData,
  GraphNode,
  PriorityScope,
  ResearchFrontierData,
  ThemeMode,
  WorkbenchTransport,
  ZoomTier,
} from '../types';
import { ClaimInspector } from './ClaimInspector';
import {
  CLAIM_CARD_MICRO_WIDTH,
  CLAIM_CARD_WIDTH,
  clusterIdForLabel,
  computeDeterministicElkLayout,
  getNodeClusterLabel,
  orientEdgeForFlow,
  type ClusterSummary,
  type ComputedMapLayout,
  type RoutePoint,
  type RoutedEdgePath,
} from './elkLayout';
import { MathText, stripLatexToAccessibleText } from './MathText';

interface KnowledgeMapViewProps {
  graph: GraphData | null;
  frontier?: ResearchFrontierData | null;
  transport: WorkbenchTransport;
  theme: ThemeMode;
  focusRequest?: FocusRequest | null;
  onConsumeFocusRequest?: (seq: number) => void;
  onRefreshGraph: () => Promise<void>;
}

interface FocusConeState {
  activeFocusId: string | null;
  selectedNodeId: string | null;
  nodeIds: ReadonlySet<string> | null;
  edgeIds: ReadonlySet<string> | null;
  zoomTier: ZoomTier;
}

const FocusConeContext = createContext<FocusConeState>({
  activeFocusId: null,
  selectedNodeId: null,
  nodeIds: null,
  edgeIds: null,
  zoomTier: 'meso',
});

interface TopicContainerData extends Record<string, unknown> {
  label: string;
  summary: ClusterSummary;
  collapsed: boolean;
  onToggleCollapse: (clusterId: string) => void;
  onFitContainer: (clusterId: string) => void;
}

interface ClaimCardData extends Record<string, unknown> {
  claim: GraphNode;
  hasPlot: boolean;
  hasHdf5: boolean;
  hasCode: boolean;
  thumbSrc: string | null;
  onSelectClaim: (claimId: string) => void;
  onHoverClaim: (claimId: string | null) => void;
  onOpenClaimFile: (claimId: string) => void;
}

type EdgeRole = 'macro-bundle' | 'meso-bundle' | 'intra-claim' | 'cross-claim';

interface CausalEdgeData extends Record<string, unknown> {
  rawEdgeId: string;
  kind: string;
  labelText: string;
  role: EdgeRole;
  route?: RoutedEdgePath;
}

function activeEdgeColor(kind: string): string {
  if (kind === 'refutes') return 'var(--ep-refuted)';
  if (kind === 'supports' || kind === 'derived_from') return 'var(--ep-verified)';
  return 'var(--edge-active)';
}

/**
 * Anchor an ELK/corridor orthogonal polyline cleanly onto the rendered React Flow
 * source/target handle coordinates and generate a smooth rounded-corner SVG path.
 */
function buildRoundedOrthogonalPath(
  route: RoutedEdgePath,
  sourceX: number,
  sourceY: number,
  targetX: number,
  targetY: number,
  radius = 12,
): string {
  const pts: RoutePoint[] = route.points.map((p) => ({ x: p.x, y: p.y }));
  if (pts.length < 2) {
    return `M ${sourceX} ${sourceY} L ${targetX} ${targetY}`;
  }

  // Anchor start point cleanly to rendered source handle while keeping orthogonal bends intact
  const p0 = pts[0];
  const p1 = pts[1];
  if (Math.abs(p0.y - p1.y) < 2 && Math.abs(p1.x - p0.x) > 4) {
    pts[0] = { x: sourceX, y: sourceY };
    pts[1] = { x: p1.x, y: sourceY };
  } else {
    pts[0] = { x: sourceX, y: sourceY };
  }

  // Anchor end point cleanly to rendered target handle while keeping orthogonal bends intact
  const lastIdx = pts.length - 1;
  const pn = pts[lastIdx];
  const pPrev = pts[lastIdx - 1];
  if (Math.abs(pn.y - pPrev.y) < 2 && Math.abs(pn.x - pPrev.x) > 4) {
    pts[lastIdx] = { x: targetX, y: targetY };
    pts[lastIdx - 1] = { x: pPrev.x, y: targetY };
  } else {
    pts[lastIdx] = { x: targetX, y: targetY };
  }

  // Remove duplicate or near-zero segments
  const clean: RoutePoint[] = [pts[0]];
  for (let i = 1; i < pts.length; i++) {
    const prev = clean[clean.length - 1];
    if (Math.hypot(pts[i].x - prev.x, pts[i].y - prev.y) >= 1) {
      clean.push(pts[i]);
    }
  }
  if (clean.length < 2) {
    return `M ${sourceX} ${sourceY} L ${targetX} ${targetY}`;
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
  return d;
}

function computeFullLayoutBounds(layout: ComputedMapLayout): {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
} | null {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;

  for (const c of layout.containers) {
    if (c.x < minX) minX = c.x;
    if (c.y < minY) minY = c.y;
    if (c.x + c.width > maxX) maxX = c.x + c.width;
    if (c.y + c.height > maxY) maxY = c.y + c.height;
  }

  for (const route of layout.edgeRoutes.values()) {
    for (const pt of route.points) {
      if (pt.x - 10 < minX) minX = pt.x - 10;
      if (pt.y - 10 < minY) minY = pt.y - 10;
      if (pt.x + 10 > maxX) maxX = pt.x + 10;
      if (pt.y + 10 > maxY) maxY = pt.y + 10;
    }
  }

  if (!Number.isFinite(minX) || !Number.isFinite(minY)) return null;
  return { minX, minY, maxX, maxY };
}

function zoomToTier(zoom: number): ZoomTier {
  if (zoom < 0.55) return 'macro';
  if (zoom < 1.15) return 'meso';
  return 'micro';
}

const TopicContainerNode = memo(function TopicContainerNode({
  id,
  data,
}: NodeProps<Node<TopicContainerData, 'topicContainer'>>) {
  const { label, summary, collapsed, onToggleCollapse, onFitContainer } = data;
  const focus = useContext(FocusConeContext);
  const isMacro = focus.zoomTier === 'macro';
  const isMacroOrCollapsed = isMacro || collapsed;
  const focusDimmed =
    focus.nodeIds !== null && !summary.nodeIds.some((nid) => focus.nodeIds!.has(nid));

  return (
    <div
      className={`wb-topic-container ${isMacro ? 'wb-topic-macro wb-topic-compact' : isMacroOrCollapsed ? 'wb-topic-compact' : 'wb-topic-expanded'}`}
      data-cluster-id={id}
      data-focus-dimmed={focusDimmed ? 'true' : undefined}
      onDoubleClick={(e) => {
        e.stopPropagation();
        onFitContainer(id);
      }}
    >
      <Handle type="target" position={Position.Left} className="wb-handle-hidden" />
      <Handle type="source" position={Position.Right} className="wb-handle-hidden" />

      <div className="wb-topic-header">
        {focus.zoomTier !== 'macro' && (
          <button
            type="button"
            className="wb-topic-toggle nodrag"
            aria-label={
              collapsed
                ? `Expand ${stripLatexToAccessibleText(label)}`
                : `Collapse ${stripLatexToAccessibleText(label)}`
            }
            onClick={(e) => {
              e.stopPropagation();
              onToggleCollapse(id);
            }}
          >
            {collapsed ? '▸' : '▾'}
          </button>
        )}
        <span className="wb-topic-title">
          <MathText text={label} inlineOnly />
        </span>
        <span className="wb-topic-count wb-num">
          {formatClaimCount(summary.total)}
          {!isMacroOrCollapsed && summary.priorityCounts.core > 0
            ? ` · ${summary.priorityCounts.core} core`
            : ''}
        </span>
      </div>

      {isMacroOrCollapsed && (
        <div className="wb-topic-pills">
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
      )}
    </div>
  );
});

const ClaimCardNode = memo(function ClaimCardNode({
  data,
}: NodeProps<Node<ClaimCardData, 'claimCard'>>) {
  const {
    claim,
    hasPlot,
    hasHdf5,
    hasCode,
    thumbSrc,
    onSelectClaim,
    onHoverClaim,
    onOpenClaimFile,
  } = data;

  const focus = useContext(FocusConeContext);
  const selected = focus.selectedNodeId === claim.id;
  const focusActive = focus.nodeIds !== null && focus.nodeIds.has(claim.id);
  const focusDimmed = focus.nodeIds !== null && !focusActive;
  const isMicro = focus.zoomTier === 'micro';
  const priority = normalizeClaimPriority(claim.priority);
  const priorityLabel = formatClaimPriorityLabel(priority, claim.spine_order);
  const statusText = formatStatusLabel(claim.status);
  const cardWidth = isMicro ? CLAIM_CARD_MICRO_WIDTH : CLAIM_CARD_WIDTH;

  const microRegimeChips = useMemo(
    () => (claim.regime_chips ?? []).slice(0, thumbSrc ? 2 : 3),
    [claim.regime_chips, thumbSrc],
  );
  const microArtifactChips = useMemo(() => {
    if (thumbSrc) return [];
    const seen = new Set<string>();
    const out: string[] = [];
    for (const art of claim.artifacts ?? []) {
      if (art.kind === 'plot') continue;
      const lbl =
        art.kind === 'file' || art.kind === 'hdf5'
          ? basenameOf(art.target) + (art.line_start ? `:${art.line_start}` : '')
          : sanitizeDisplayText(art.label);
      if (!lbl || seen.has(lbl)) continue;
      seen.add(lbl);
      out.push(lbl);
      if (out.length >= 2) break;
    }
    return out;
  }, [claim.artifacts, thumbSrc]);

  const hasMicroRightCol = Boolean(
    thumbSrc || microRegimeChips.length > 0 || microArtifactChips.length > 0,
  );

  const mesoTitle = useMemo(
    () => truncateMathAwareTitle(claim.title, 82),
    [claim.title],
  );
  const microTitle = useMemo(
    () => truncateMathAwareTitle(claim.title, hasMicroRightCol ? 78 : 114),
    [claim.title, hasMicroRightCol],
  );
  const microTakeaway = useMemo(
    () =>
      truncateMathAwareTitle(
        claim.statement || claim.takeaway || '',
        hasMicroRightCol ? 168 : 220,
      ),
    [claim.statement, claim.takeaway, hasMicroRightCol],
  );

  const attachIcons = (hasPlot || hasHdf5 || hasCode) ? (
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

  return (
    <div
      className={`wb-claim-card nodrag nopan ${selected ? 'is-selected' : ''} ${isMicro ? `is-micro ${thumbSrc ? 'has-thumb' : 'no-thumb'}` : ''}`}
      data-claim-id={claim.id}
      data-status={claim.status}
      data-priority={priority}
      data-focus-active={focusActive ? 'true' : undefined}
      data-focus-dimmed={focusDimmed ? 'true' : undefined}
      style={{ width: cardWidth }}
      onClick={(e) => {
        e.stopPropagation();
        onSelectClaim(claim.id);
      }}
      onMouseEnter={() => onHoverClaim(claim.id)}
      onMouseLeave={() => onHoverClaim(null)}
      onDoubleClick={(e) => {
        e.stopPropagation();
        onOpenClaimFile(claim.id);
      }}
    >
      <Handle type="target" position={Position.Left} className="wb-handle-hidden" />
      <Handle type="source" position={Position.Right} className="wb-handle-hidden" />

      {isMicro ? (
        <div className={`wb-micro-layout ${hasMicroRightCol ? 'has-right' : 'is-full'}`}>
          <div className="wb-micro-left">
            <div className="wb-micro-head">
              <span
                className={`wb-dot wb-dot-${claim.status}`}
                title={statusText}
                aria-hidden="true"
              />
              <span className="wb-micro-status wb-num">
                <span className={`wb-prio-text-${priority}`}>{priorityLabel}</span>
                <span className="wb-micro-status-ep"> · {statusText}</span>
              </span>
              {attachIcons}
            </div>
            <div className="wb-micro-title">
              <MathText text={microTitle} inlineOnly />
            </div>
            {microTakeaway && (
              <div className="wb-claim-micro-text">
                <MathText text={microTakeaway} inlineOnly />
              </div>
            )}
          </div>

          {hasMicroRightCol && (
            <div className={`wb-micro-right ${thumbSrc ? 'has-thumb' : 'no-thumb'}`}>
              {thumbSrc && (
                <div className="wb-micro-fig-mat">
                  <img
                    src={thumbSrc}
                    alt={stripLatexToAccessibleText(`Figure for ${claim.title}`)}
                    className="wb-micro-fig-img"
                  />
                </div>
              )}
              {microRegimeChips.length > 0 && (
                <div className="wb-micro-chips">
                  {microRegimeChips.map((chip, idx) => (
                    <span key={`r-${idx}`} className="wb-micro-chip wb-num">
                      <MathText text={chip} inlineOnly />
                    </span>
                  ))}
                </div>
              )}
              {microArtifactChips.length > 0 && (
                <div className="wb-micro-artifacts">
                  {microArtifactChips.map((artLabel, idx) => (
                    <span key={`a-${idx}`} className="wb-micro-artifact-link">
                      {artLabel}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      ) : (
        <>
          {priority !== 'supporting' && (
            <div className="wb-claim-prio-row">
              <span className={`wb-prio-pill wb-prio-${priority} wb-num`}>
                {priorityLabel}
              </span>
              {attachIcons}
            </div>
          )}
          <div className="wb-claim-row">
            <span
              className={`wb-dot wb-dot-${claim.status}`}
              title={statusText}
              aria-hidden="true"
            />
            <div className="wb-claim-title">
              <MathText text={mesoTitle} inlineOnly />
            </div>
            {priority === 'supporting' && attachIcons}
          </div>
        </>
      )}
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
  const isMacro = role === 'macro-bundle';
  const isMesoBundle = role === 'meso-bundle';
  const isBundle = isMacro || isMesoBundle;
  const rawEdgeId = data?.rawEdgeId ?? id;
  const hasFocus = focus.edgeIds !== null;
  const focusActive = !isBundle && hasFocus && focus.edgeIds!.has(rawEdgeId);
  const focusDimmed = !isBundle && hasFocus && !focusActive;

  if (role === 'cross-claim' && !focusActive) {
    return null;
  }

  let edgePath: string;
  let labelX: number;
  let labelY: number;

  if (data?.route && data.route.points.length >= 2) {
    edgePath = buildRoundedOrthogonalPath(
      data.route,
      sourceX,
      sourceY,
      targetX,
      targetY,
      isMacro ? 16 : 12,
    );
    labelX = data.route.labelX;
    labelY = data.route.labelY;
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
  const strokeColor = isBundle
    ? 'var(--edge-macro)'
    : focusActive
      ? activeEdgeColor(kind)
      : 'var(--edge-quiet)';

  const opacity = isMacro
    ? 0.65
    : isMesoBundle
      ? hasFocus
        ? 0.08
        : 0.42
      : focusActive
        ? 0.95
        : focusDimmed
          ? 0.14
          : 0.44;
  const strokeWidth = focusActive ? 2 : isMacro ? 1.8 : isMesoBundle ? 1.4 : 1.25;
  const strokeDasharray = isBundle
    ? undefined
    : kind === 'refutes'
      ? '5 4'
      : kind === 'visualizes' || kind === 'cites'
        ? '3 3'
        : undefined;
  const showLabel = Boolean(data?.labelText) && (isMacro || (isMesoBundle && !hasFocus) || focusActive);
  const labelClass = isMacro ? 'is-macro' : isMesoBundle ? 'is-bundle' : 'is-active';

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        className={`wb-edge-path wb-edge-${role}${focusActive ? ' is-focus-active' : ''}`}
        markerEnd={isMesoBundle && hasFocus ? undefined : markerEnd}
        style={{
          stroke: strokeColor,
          strokeWidth,
          opacity,
          strokeDasharray,
          transition: 'opacity 140ms ease, stroke-width 140ms ease',
        }}
      />
      {showLabel && (
        <EdgeLabelRenderer>
          <div
            className={`wb-edge-label ${labelClass}`}
            data-focus-active={focusActive ? 'true' : undefined}
            style={{
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
            }}
          >
            {data?.labelText}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
});

const NODE_TYPES = {
  topicContainer: TopicContainerNode,
  claimCard: ClaimCardNode,
};

const EDGE_TYPES = {
  causalEdge: CausalEdge,
};

function KnowledgeMapInner({
  graph,
  frontier,
  transport,
  theme,
  focusRequest,
  onConsumeFocusRequest,
  onRefreshGraph,
}: KnowledgeMapViewProps) {
  const { fitView, zoomTo, getZoom, setViewport } = useReactFlow();
  const viewport = useViewport();
  const shellRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLDivElement | null>(null);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [priorityScope, setPriorityScope] = useState<PriorityScope>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [collapsedClusters, setCollapsedClusters] = useState<Set<string>>(() => new Set());
  const [showMinimap, setShowMinimap] = useState(true);
  const [showFrontierStrip, setShowFrontierStrip] = useState(true);
  const [showPrDrawer, setShowPrDrawer] = useState(false);
  const [expandedRawDiffs, setExpandedRawDiffs] = useState<Set<string>>(() => new Set());
  const [applyingPrId, setApplyingPrId] = useState<string | null>(null);
  const [prError, setPrError] = useState<string | null>(null);
  const [layout, setLayout] = useState<ComputedMapLayout | null>(null);
  const didInitialFitRef = useRef(false);
  const prevResolvedModeRef = useRef<ZoomTier | null>(null);
  const prevFilterKeyRef = useRef<string>('all|all');
  const prevAutoExpandFilterKeyRef = useRef<string>('all|all');
  const pendingFitClusterRef = useRef<string | null>(null);
  const pendingMacroCenterRef = useRef(false);
  const pendingMesoCenterRef = useRef(false);
  const pendingMicroFocusRef = useRef(false);
  const preparedFocusSeqRef = useRef(0);

  const zoomTier = zoomToTier(viewport.zoom);

  const cancelPendingFocus = useCallback(() => {
    if (focusRequest) {
      onConsumeFocusRequest?.(focusRequest.seq);
    }
  }, [focusRequest, onConsumeFocusRequest]);

  const ensureNodeVisibleInFilters = useCallback(
    (nodeId: string) => {
      const target = graph?.nodes.find((n) => n.id === nodeId);
      if (!target) return;
      const prio = normalizeClaimPriority(target.priority);
      if (priorityScope === 'main' && prio !== 'core' && prio !== 'supporting') {
        setPriorityScope('all');
      }
      if (statusFilter !== 'all' && target.status !== statusFilter) {
        setStatusFilter('all');
      }
    },
    [graph, priorityScope, statusFilter],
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

    setSelectedNodeId(focusRequest.id);

    if (zoomTier === 'macro') {
      void zoomTo(0.84, { duration: 0 });
    }
  }, [focusRequest, graph, ensureNodeVisibleInFilters, onConsumeFocusRequest, zoomTier, zoomTo]);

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

  const statusCounts = useMemo(
    () => ({
      all: priorityScopedNodes.length,
      verified: priorityScopedNodes.filter((n) => n.status === 'verified').length,
      stale: priorityScopedNodes.filter((n) => n.status === 'stale').length,
      proposed: priorityScopedNodes.filter((n) => n.status === 'proposed').length,
      refuted: priorityScopedNodes.filter((n) => n.status === 'refuted').length,
      superseded: priorityScopedNodes.filter((n) => n.status === 'superseded').length,
    }),
    [priorityScopedNodes],
  );

  const effectiveStatusFilter =
    statusFilter === 'all' || priorityScopedNodes.some((n) => n.status === statusFilter)
      ? statusFilter
      : 'all';

  const filteredNodes = useMemo(() => {
    if (effectiveStatusFilter === 'all') return priorityScopedNodes;
    return priorityScopedNodes.filter((n) => n.status === effectiveStatusFilter);
  }, [priorityScopedNodes, effectiveStatusFilter]);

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
        (e) => filteredNodeIdSet.has(e.source) && filteredNodeIdSet.has(e.target),
      ),
    [graph, filteredNodeIdSet],
  );

  const layoutMode: ZoomTier = zoomTier;
  const activeFilterKey = `${priorityScope}|${effectiveStatusFilter}`;

  useEffect(() => {
    if (prevAutoExpandFilterKeyRef.current === activeFilterKey) return;
    prevAutoExpandFilterKeyRef.current = activeFilterKey;
    if (zoomTier === 'macro' && filteredNodes.length > 0 && filteredNodes.length <= 16) {
      pendingMesoCenterRef.current = true;
      void zoomTo(0.80, { duration: 0 });
    }
  }, [activeFilterKey, zoomTier, filteredNodes.length, zoomTo]);
  useEffect(() => {
    let cancelled = false;
    void computeDeterministicElkLayout(filteredNodes, filteredEdges, {
      zoomTier: layoutMode,
      collapsedClusters,
      filterKey: activeFilterKey,
    }).then((res) => {
      if (!cancelled) {
        setLayout(res);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [filteredNodes, filteredEdges, layoutMode, collapsedClusters, activeFilterKey]);

  const frameFullGraph = useCallback(
    (
      targetLayout: ComputedMapLayout,
      opts: { inspectorOpen: boolean; isMacro: boolean; duration: number },
    ) => {
      const bounds = computeFullLayoutBounds(targetLayout);
      const canvasEl = canvasRef.current;
      const shellEl = shellRef.current;
      if (!bounds || !canvasEl) return;

      const inspectorEl = opts.inspectorOpen
        ? (shellEl?.querySelector<HTMLElement>('.wb-inspector') ?? null)
        : null;
      const inspectorW = opts.inspectorOpen ? (inspectorEl?.offsetWidth || 390) : 0;
      const shellW = shellEl ? shellEl.clientWidth : canvasEl.clientWidth + inspectorW;
      const availW = Math.max(320, shellW - inspectorW);
      const availH = Math.max(260, canvasEl.clientHeight);

      const padX = opts.isMacro ? 80 : 28;
      const padTop = opts.isMacro ? 64 : 22;
      const padBottom = opts.isMacro ? 64 : showMinimap ? 96 : 26;
      const boxW = Math.max(1, bounds.maxX - bounds.minX);
      const boxH = Math.max(1, bounds.maxY - bounds.minY);
      const usableW = Math.max(200, availW - padX * 2);
      const usableH = Math.max(180, availH - padTop - padBottom);

      const rawZoom = Math.min(usableW / boxW, usableH / boxH);
      const zoom = opts.isMacro
        ? Math.max(0.34, Math.min(0.46, rawZoom))
        : Math.max(0.58, Math.min(0.88, rawZoom));
      const x = Math.round((availW - boxW * zoom) / 2 - bounds.minX * zoom);
      const y = Math.round(padTop + (usableH - boxH * zoom) / 2 - bounds.minY * zoom);

      void setViewport({ x, y, zoom }, { duration: opts.duration, interpolate: 'linear' });
    },
    [setViewport, showMinimap],
  );

  const focusMicroNode = useCallback(
    (
      targetLayout: ComputedMapLayout,
      opts: { inspectorOpen: boolean; duration: number; targetNodeId?: string | null },
    ) => {
      const canvasEl = canvasRef.current;
      const shellEl = shellRef.current;
      if (!canvasEl) return;

      const inspectorEl = opts.inspectorOpen
        ? (shellEl?.querySelector<HTMLElement>('.wb-inspector') ?? null)
        : null;
      const inspectorW = opts.inspectorOpen ? (inspectorEl?.offsetWidth || 390) : 0;
      const shellW = shellEl ? shellEl.clientWidth : canvasEl.clientWidth + inspectorW;
      const availW = Math.max(320, shellW - inspectorW);
      const availH = Math.max(260, canvasEl.clientHeight);

      const containerById = new Map(targetLayout.containers.map((c) => [c.id, c]));
      const claimById = new Map(targetLayout.claims.map((c) => [c.id, c]));

      const preferredId = opts.targetNodeId ?? selectedNodeId;
      let focalClaim = preferredId ? claimById.get(preferredId) : undefined;

      if (!focalClaim) {
        const coreCandidate = filteredNodes.find(
          (n) => normalizeClaimPriority(n.priority) === 'core' && claimById.has(n.id),
        );
        if (coreCandidate) {
          focalClaim = claimById.get(coreCandidate.id);
        }
      }

      if (!focalClaim && targetLayout.claims.length > 0) {
        let best = targetLayout.claims[0];
        let bestAbsY = Infinity;
        let bestAbsX = Infinity;
        for (const cl of targetLayout.claims) {
          const parent = cl.parentId ? containerById.get(cl.parentId) : undefined;
          const ax = (parent?.x ?? 0) + cl.x;
          const ay = (parent?.y ?? 0) + cl.y;
          if (ay < bestAbsY - 8 || (Math.abs(ay - bestAbsY) <= 8 && ax < bestAbsX)) {
            best = cl;
            bestAbsX = ax;
            bestAbsY = ay;
          }
        }
        focalClaim = best;
      }

      const zoom = 1.26;
      let cx: number;
      let cy: number;
      if (focalClaim) {
        const parent = focalClaim.parentId ? containerById.get(focalClaim.parentId) : undefined;
        const absX = (parent?.x ?? 0) + focalClaim.x;
        const absY = (parent?.y ?? 0) + focalClaim.y;
        cx = absX + focalClaim.width / 2;
        cy = absY + focalClaim.height / 2;
        // When entering Micro generically (no explicit selection), pull camera slightly
        // toward the focal cluster's center so 2–3 neighboring Micro cards frame together cleanly.
        if (!preferredId && parent) {
          const parentCenterX = parent.x + parent.width / 2;
          cx = cx + Math.max(-160, Math.min(180, (parentCenterX - cx) * 0.55));
        }
      } else if (targetLayout.containers.length > 0) {
        const first = targetLayout.containers[0];
        cx = first.x + first.width / 2;
        cy = first.y + first.height / 2;
      } else {
        return;
      }

      const x = Math.round(availW / 2 - cx * zoom);
      const y = Math.round(availH / 2 - cy * zoom);
      void setViewport({ x, y, zoom }, { duration: opts.duration, interpolate: 'linear' });
    },
    [selectedNodeId, filteredNodes, setViewport],
  );

  const centerOnClaimNode = useCallback(
    (
      targetLayout: ComputedMapLayout,
      nodeId: string,
      opts: { inspectorOpen: boolean; duration: number },
    ): boolean => {
      const canvasEl = canvasRef.current;
      const shellEl = shellRef.current;
      if (!canvasEl) return false;

      const claim = targetLayout.claims.find((c) => c.id === nodeId);
      if (!claim) return false;

      const inspectorEl = opts.inspectorOpen
        ? (shellEl?.querySelector<HTMLElement>('.wb-inspector') ?? null)
        : null;
      const inspectorW = opts.inspectorOpen ? (inspectorEl?.offsetWidth || 390) : 0;
      const shellW = shellEl ? shellEl.clientWidth : canvasEl.clientWidth + inspectorW;
      const availW = Math.max(320, shellW - inspectorW);
      const availH = Math.max(260, canvasEl.clientHeight);

      const parent = claim.parentId
        ? targetLayout.containers.find((c) => c.id === claim.parentId)
        : undefined;
      const cx = (parent?.x ?? 0) + claim.x + claim.width / 2;
      const cy = (parent?.y ?? 0) + claim.y + claim.height / 2;
      const zoom =
        targetLayout.mode === 'micro'
          ? 1.26
          : Math.max(0.78, Math.min(1.02, getZoom()));

      const x = Math.round(availW / 2 - cx * zoom);
      const y = Math.round(availH / 2 - cy * zoom);
      void setViewport({ x, y, zoom }, { duration: opts.duration, interpolate: 'linear' });
      return true;
    },
    [getZoom, setViewport],
  );

  useEffect(() => {
    if (filteredNodes.length === 0) {
      didInitialFitRef.current = false;
      prevFilterKeyRef.current = '';
      return;
    }
    if (!layout || layout.containers.length === 0) return;
    if (layout.mode !== layoutMode) return;
    if (layout.filterKey !== activeFilterKey) return;

    const prevMode = prevResolvedModeRef.current;
    prevResolvedModeRef.current = layout.mode;
    const filterChanged = prevFilterKeyRef.current !== layout.filterKey;
    prevFilterKeyRef.current = layout.filterKey;

    if (focusRequest) {
      if (
        layout.mode === 'macro' ||
        selectedNodeId !== focusRequest.id ||
        !layout.claims.some((c) => c.id === focusRequest.id)
      ) {
        return;
      }
      pendingMacroCenterRef.current = false;
      pendingMesoCenterRef.current = false;
      pendingMicroFocusRef.current = false;
      pendingFitClusterRef.current = null;
      let raf2 = 0;
      const raf1 = requestAnimationFrame(() => {
        raf2 = requestAnimationFrame(() => {
          const isInitial = !didInitialFitRef.current;
          didInitialFitRef.current = true;
          centerOnClaimNode(layout, focusRequest.id, {
            inspectorOpen: Boolean(selectedNodeId),
            duration: isInitial ? 0 : 220,
          });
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
      requestAnimationFrame(() => {
        if (layout.mode === 'micro') {
          focusMicroNode(layout, { inspectorOpen: Boolean(selectedNodeId), duration: 0 });
        } else {
          frameFullGraph(layout, {
            inspectorOpen: Boolean(selectedNodeId),
            isMacro: layout.mode === 'macro',
            duration: 0,
          });
        }
      });
      return;
    }

    if (layout.mode === 'macro' && (pendingMacroCenterRef.current || prevMode !== 'macro' || filterChanged)) {
      pendingMacroCenterRef.current = false;
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          frameFullGraph(layout, {
            inspectorOpen: Boolean(selectedNodeId),
            isMacro: true,
            duration: 180,
          });
        });
      });
      return;
    }

    if (layout.mode === 'micro' && (pendingMicroFocusRef.current || prevMode !== 'micro' || filterChanged)) {
      pendingMicroFocusRef.current = false;
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          focusMicroNode(layout, {
            inspectorOpen: Boolean(selectedNodeId),
            duration: 200,
          });
        });
      });
      return;
    }

    if ((pendingMesoCenterRef.current || filterChanged) && layout.mode === 'meso') {
      pendingMesoCenterRef.current = false;
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          frameFullGraph(layout, {
            inspectorOpen: Boolean(selectedNodeId),
            isMacro: false,
            duration: 180,
          });
        });
      });
      return;
    }

    if (pendingFitClusterRef.current && layout.mode !== 'macro') {
      const targetId = pendingFitClusterRef.current;
      pendingFitClusterRef.current = null;
      requestAnimationFrame(() => {
        void fitView({
          nodes: [{ id: targetId }],
          padding: 0.14,
          minZoom: 0.25,
          maxZoom: 1.12,
          duration: 240,
        });
      });
    }
  }, [
    filteredNodes.length,
    layout,
    layoutMode,
    activeFilterKey,
    selectedNodeId,
    focusRequest,
    onConsumeFocusRequest,
    fitView,
    frameFullGraph,
    focusMicroNode,
    centerOnClaimNode,
  ]);

  const prevInspectorKeyRef = useRef<string>('closed');
  useEffect(() => {
    if (
      !layout ||
      layout.containers.length === 0 ||
      layout.mode !== layoutMode ||
      layout.filterKey !== activeFilterKey
    ) {
      return;
    }
    const isInspectorOpen = Boolean(selectedNodeId);
    const nextInspectorKey = isInspectorOpen
      ? layout.mode === 'micro'
        ? `micro:${selectedNodeId}`
        : 'open'
      : 'closed';
    const prevInspectorKey = prevInspectorKeyRef.current;
    prevInspectorKeyRef.current = nextInspectorKey;

    if (focusRequest) {
      return;
    }

    if (nextInspectorKey === prevInspectorKey) return;

    let raf2 = 0;
    const raf1 = requestAnimationFrame(() => {
      raf2 = requestAnimationFrame(() => {
        if (layout.mode === 'micro') {
          focusMicroNode(layout, {
            inspectorOpen: isInspectorOpen,
            duration: 220,
          });
        } else {
          frameFullGraph(layout, {
            inspectorOpen: isInspectorOpen,
            isMacro: layout.mode === 'macro',
            duration: 220,
          });
        }
      });
    });
    return () => {
      cancelAnimationFrame(raf1);
      cancelAnimationFrame(raf2);
    };
  }, [
    selectedNodeId,
    layout,
    layoutMode,
    activeFilterKey,
    focusRequest,
    frameFullGraph,
    focusMicroNode,
  ]);

  const activeFocusId = selectedNodeId ?? hoveredNodeId;
  const focusCone = useMemo(() => {
    if (!activeFocusId) return null;
    const nodeIds = new Set<string>([activeFocusId]);
    const edgeIds = new Set<string>();
    for (const e of filteredEdges) {
      if (e.source === activeFocusId || e.target === activeFocusId) {
        nodeIds.add(e.source);
        nodeIds.add(e.target);
        edgeIds.add(e.id);
      }
    }
    return { nodeIds, edgeIds };
  }, [activeFocusId, filteredEdges]);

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

  const handleFitContainer = useCallback(
    (clusterId: string) => {
      if (getZoom() < 0.55) {
        pendingFitClusterRef.current = clusterId;
        void zoomTo(0.85, { duration: 180 });
        return;
      }
      void fitView({
        nodes: [{ id: clusterId }],
        padding: 0.14,
        maxZoom: 1.12,
        duration: 260,
      });
    },
    [fitView, getZoom, zoomTo],
  );

  const handleClickClaimCard = useCallback(
    (claimId: string) => {
      cancelPendingFocus();
      setSelectedNodeId(claimId);
    },
    [cancelPendingFocus],
  );

  const handleOpenClaimFile = useCallback(
    (claimId: string) => {
      void transport.openFile(`knowledge/claims/${claimId}.md`);
    },
    [transport],
  );

  const nodeById = useMemo(
    () => new Map(filteredNodes.map((n) => [n.id, n])),
    [filteredNodes],
  );

  const focusContextValue = useMemo<FocusConeState>(
    () => ({
      activeFocusId,
      selectedNodeId,
      nodeIds: focusCone?.nodeIds ?? null,
      edgeIds: focusCone?.edgeIds ?? null,
      zoomTier,
    }),
    [activeFocusId, selectedNodeId, focusCone, zoomTier],
  );

  // Build React Flow nodes (stable across hover/selection — FocusConeContext drives dimming!)
  const rfNodes = useMemo<Node[]>(() => {
    if (!layout) return [];
    const items: Node[] = [];

    for (const c of layout.containers) {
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
          onFitContainer: handleFitContainer,
        } satisfies TopicContainerData,
      });
    }

    if (layoutMode !== 'macro') {
      for (const pos of layout.claims) {
        const claim = nodeById.get(pos.id);
        if (!claim) continue;

        const hasPlot =
          Boolean(claim.plot_thumbnail) ||
          (claim.figure_previews?.length ?? 0) > 0 ||
          claim.artifacts.some((a) => a.kind === 'plot');
        const hasHdf5 = claim.artifacts.some((a) => a.kind === 'hdf5');
        const hasCode = claim.artifacts.some((a) => a.kind === 'file');

        let thumbSrc: string | null = null;
        if (hasPlot) {
          const firstPreview = claim.figure_previews?.[0];
          const firstPlotArt = claim.artifacts.find((a) => a.kind === 'plot');
          thumbSrc = transport.resolveImageUrl(
            firstPreview?.path ?? firstPlotArt?.target ?? null,
            firstPreview?.full_url ?? firstPlotArt?.full_url ?? null,
            firstPreview?.data_uri ?? firstPlotArt?.thumbnail_data_uri ?? claim.plot_thumbnail ?? null,
          );
        }

        items.push({
          id: claim.id,
          type: 'claimCard',
          parentId: pos.parentId ?? undefined,
          extent: pos.parentId ? 'parent' : undefined,
          position: { x: pos.x, y: pos.y },
          width: pos.width,
          initialWidth: pos.width,
          initialHeight: pos.height,
          draggable: false,
          selectable: true,
          zIndex: 2,
          data: {
            claim,
            hasPlot,
            hasHdf5,
            hasCode,
            thumbSrc,
            onSelectClaim: handleClickClaimCard,
            onHoverClaim: setHoveredNodeId,
            onOpenClaimFile: handleOpenClaimFile,
          } satisfies ClaimCardData,
        });
      }
    }

    return items;
  }, [
    layout,
    layoutMode,
    nodeById,
    transport,
    handleToggleCollapse,
    handleFitContainer,
    handleClickClaimCard,
    handleOpenClaimFile,
  ]);

  const rfEdges = useMemo<Edge[]>(() => {
    if (!layout) return [];

    if (layoutMode === 'macro') {
      return layout.clusterEdges.map((ce) => ({
        id: ce.id,
        source: ce.sourceClusterId,
        target: ce.targetClusterId,
        type: 'causalEdge',
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 14,
          height: 14,
          color: 'var(--edge-macro)',
        },
        data: {
          rawEdgeId: ce.id,
          kind: ce.kinds[0] ?? 'depends_on',
          labelText: formatLinkCount(ce.count),
          role: 'macro-bundle',
          route: layout.edgeRoutes.get(ce.id),
        } satisfies CausalEdgeData,
      }));
    }

    const items: Edge[] = layout.clusterEdges.map((ce) => ({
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
        labelText: formatLinkCount(ce.count),
        role: 'meso-bundle',
        route: layout.edgeRoutes.get(ce.id),
      } satisfies CausalEdgeData,
    }));

    const seen = new Set<string>();
    for (const e of filteredEdges) {
      const { flowSource, flowTarget } = orientEdgeForFlow(e);
      const sc = layout.nodeToCluster.get(flowSource);
      const tc = layout.nodeToCluster.get(flowTarget);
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

      items.push({
        id: e.id,
        source: sourceId,
        target: targetId,
        type: 'causalEdge',
        zIndex: isCrossCluster ? 3 : 1,
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 12,
          height: 12,
          color: isCrossCluster ? activeEdgeColor(e.kind) : 'var(--edge-quiet)',
        },
        data: {
          rawEdgeId: e.id,
          kind: e.kind,
          labelText: formatEdgeKind(e.kind),
          role,
          route: layout.edgeRoutes.get(e.id),
        } satisfies CausalEdgeData,
      });
    }
    return items;
  }, [layout, layoutMode, filteredEdges, collapsedClusters]);

  const selectedNode = useMemo(
    () => (selectedNodeId ? (graph?.nodes.find((n) => n.id === selectedNodeId) ?? null) : null),
    [graph, selectedNodeId],
  );

  const handleSelectNode = useCallback(
    (nodeId: string) => {
      cancelPendingFocus();
      ensureNodeVisibleInFilters(nodeId);
      setSelectedNodeId(nodeId);
      const cid = layout?.nodeToCluster.get(nodeId);
      if (cid && collapsedClusters.has(cid)) {
        setCollapsedClusters((prev) => {
          const next = new Set(prev);
          next.delete(cid);
          return next;
        });
      }
      if (getZoom() < 0.6) {
        void zoomTo(0.80, { duration: 240 });
      } else if (layout && layout.mode === 'micro') {
        focusMicroNode(layout, { inspectorOpen: true, duration: 220, targetNodeId: nodeId });
      }
    },
    [ensureNodeVisibleInFilters, layout, collapsedClusters, getZoom, zoomTo, focusMicroNode],
  );

  const handleSetTier = useCallback(
    (tier: ZoomTier) => {
      cancelPendingFocus();
      if (tier === 'macro') {
        pendingMacroCenterRef.current = true;
        void zoomTo(0.45, { duration: 0 });
      } else if (tier === 'meso') {
        pendingMesoCenterRef.current = true;
        void zoomTo(0.80, { duration: 0 });
      } else {
        if (collapsedClusters.size > 0) {
          setCollapsedClusters(new Set());
        }
        pendingMicroFocusRef.current = true;
        void zoomTo(1.26, { duration: 0 });
      }
    },
    [zoomTo, collapsedClusters.size],
  );

  const proposals = graph?.proposals ?? [];
  const titleById = useMemo(
    () => new Map((graph?.nodes ?? []).map((n) => [n.id, n.title])),
    [graph],
  );

  return (
    <div className="wb-map-shell" ref={shellRef}>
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
                  onClick={() => {
                    cancelPendingFocus();
                    setPriorityScope(scopeKey);
                    if (statusFilter !== 'all') {
                      const nextScoped =
                        scopeKey === 'all'
                          ? (graph?.nodes ?? [])
                          : (graph?.nodes ?? []).filter((n) => {
                              const p = normalizeClaimPriority(n.priority);
                              return p === 'core' || p === 'supporting';
                            });
                      if (!nextScoped.some((n) => n.status === statusFilter)) {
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
                    className={`wb-pill ${effectiveStatusFilter === key ? 'is-active' : ''}`}
                    aria-pressed={effectiveStatusFilter === key}
                    onClick={() => {
                      cancelPendingFocus();
                      setStatusFilter(key);
                    }}
                  >
                    {key !== 'all' && (
                      <span className={`wb-dot wb-dot-${key}`} aria-hidden="true" />
                    )}
                    <span>{label}</span>
                    <span className="wb-pill-count wb-num">{count}</span>
                  </button>
                ))}
            </div>
          </div>

          <div className="wb-subbar-right">
            <span className="wb-muted wb-num">
              {formatClaimCount(filteredNodes.length)} · {formatLinkCount(filteredEdges.length)}
            </span>
            {frontier && (frontier.verify_queue.length > 0 || frontier.explore_queue.length > 0 || frontier.lens_ready) && (
              <button
                type="button"
                className={`wb-btn ${showFrontierStrip ? 'wb-btn-accent' : 'wb-btn-subtle'}`}
                aria-pressed={showFrontierStrip}
                onClick={() => setShowFrontierStrip((v) => !v)}
              >
                Frontier ({frontier.verify_queue.length}/{frontier.explore_queue.length})
              </button>
            )}
            {proposals.length > 0 && (
              <button
                type="button"
                className={`wb-btn ${showPrDrawer ? 'wb-btn-accent' : 'wb-btn-subtle'}`}
                onClick={() => setShowPrDrawer((v) => !v)}
              >
                Knowledge PRs ({proposals.length})
              </button>
            )}
          </div>
        </div>

        {showFrontierStrip &&
          frontier &&
          (frontier.verify_queue.length > 0 || frontier.explore_queue.length > 0 || frontier.lens_ready) && (
            <section
              className="wb-frontier-strip"
              aria-label="Research Frontier"
              data-testid="research-frontier-strip"
            >
              <span
                className={`wb-frontier-badge ${frontier.lens_ready ? 'is-ready' : 'is-open'}`}
              >
                <span
                  className={`wb-dot ${frontier.lens_ready ? 'wb-dot-verified' : 'wb-dot-stale'}`}
                  aria-hidden="true"
                />
                <span>
                  {frontier.lens_id} · {frontier.lens_ready ? 'Ready' : 'Open'}
                </span>
              </span>
              {frontier.verify_queue.length > 0 && (
                <div className="wb-frontier-group" role="group" aria-label="Verify obligations">
                  <span className="wb-frontier-label">Verify</span>
                  {frontier.verify_queue.slice(0, 3).map((item) => (
                    <button
                      key={`fv-${item.claim_id}`}
                      type="button"
                      className={`wb-frontier-chip ${selectedNodeId === item.claim_id ? 'is-active' : ''}`}
                      title={item.suggested_action}
                      onClick={() => handleSelectNode(item.claim_id)}
                    >
                      <span
                        className={`wb-dot wb-dot-${item.status === 'stale' ? 'stale' : 'proposed'}`}
                        aria-hidden="true"
                      />
                      <span className="wb-frontier-chip-text">
                        {truncateMathAwareTitle(sanitizeDisplayText(item.title), 36)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
              {frontier.explore_queue.length > 0 && (
                <div className="wb-frontier-group" role="group" aria-label="Explore leads">
                  <span className="wb-frontier-label">Explore</span>
                  {frontier.explore_queue.slice(0, 3).map((item) => (
                    <button
                      key={`fe-${item.claim_id}`}
                      type="button"
                      className={`wb-frontier-chip ${selectedNodeId === item.claim_id ? 'is-active' : ''}`}
                      title={item.suggested_action}
                      onClick={() => handleSelectNode(item.claim_id)}
                    >
                      <span className="wb-frontier-chip-text">
                        {truncateMathAwareTitle(sanitizeDisplayText(item.title), 36)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </section>
          )}

        <div
          ref={canvasRef}
          className="wb-map-canvas"
          data-zoom-tier={zoomTier}
          data-testid="knowledge-map-canvas"
        >
          {!graph || graph.nodes.length === 0 ? (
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
          ) : (
            <FocusConeContext.Provider value={focusContextValue}>
              <ReactFlow
                nodes={rfNodes}
                edges={rfEdges}
                nodeTypes={NODE_TYPES}
                edgeTypes={EDGE_TYPES}
                minZoom={0.25}
                maxZoom={2.2}
                panOnScroll={false}
                zoomOnScroll
                zoomOnPinch
                panOnDrag
                zoomOnDoubleClick={false}
                nodesDraggable={false}
                nodesConnectable={false}
                elementsSelectable
                proOptions={{ hideAttribution: true }}
                onNodeClick={(_ev, node) => {
                  if (node.type === 'claimCard') {
                    cancelPendingFocus();
                    setSelectedNodeId(node.id);
                  }
                }}
                onPaneClick={() => {
                  cancelPendingFocus();
                  setSelectedNodeId(null);
                }}
              >
                <Background
                  variant={BackgroundVariant.Dots}
                  gap={24}
                  size={1.1}
                  color={theme === 'light' ? 'rgba(20, 24, 34, 0.14)' : 'rgba(255, 255, 255, 0.10)'}
                />

                {showMinimap && (
                  <MiniMap
                    position="bottom-right"
                    pannable
                    zoomable
                    className="wb-minimap"
                    style={{ width: 136, height: 84 }}
                    nodeColor={(n) => {
                      if (n.type === 'topicContainer') {
                        if (layoutMode === 'macro') {
                          return theme === 'light' ? '#94a3b8' : '#526075';
                        }
                        return theme === 'light' ? 'rgba(71, 85, 105, 0.22)' : 'rgba(148, 163, 184, 0.24)';
                      }
                      const status = (n.data as ClaimCardData | undefined)?.claim?.status ?? 'proposed';
                      if (status === 'verified') return '#3ec280';
                      if (status === 'stale') return '#e3a73b';
                      if (status === 'refuted') return '#de6262';
                      if (status === 'superseded') return '#6c7382';
                      return '#8e99ad';
                    }}
                    nodeStrokeColor={
                      theme === 'light' ? 'rgba(15, 23, 42, 0.32)' : 'rgba(226, 232, 240, 0.28)'
                    }
                    nodeStrokeWidth={2}
                    maskColor={
                      theme === 'light' ? 'rgba(247, 247, 245, 0.56)' : 'rgba(14, 16, 20, 0.56)'
                    }
                  />
                )}
              </ReactFlow>
            </FocusConeContext.Provider>
          )}
        </div>

        {/* Slim Docked Zoom & Semantic-Tier Footer (outside canvas so controls never cover cards) */}
        <div className="wb-map-footer">
          <div className="wb-zoom-dock" role="toolbar" aria-label="Map zoom controls">
            <div className="wb-tier-group" role="group" aria-label="Semantic zoom tier">
              {(['macro', 'meso', 'micro'] as const).map((tier) => (
                <button
                  key={tier}
                  type="button"
                  className={`wb-dock-btn ${zoomTier === tier ? 'is-active' : ''}`}
                  aria-pressed={zoomTier === tier}
                  onClick={() => handleSetTier(tier)}
                >
                  {tier.charAt(0).toUpperCase() + tier.slice(1)}
                </button>
              ))}
            </div>

            <span className="wb-dock-sep" aria-hidden="true" />

            <button
              type="button"
              className="wb-dock-btn"
              aria-label="Zoom out"
              onClick={() => void zoomTo(Math.max(0.25, getZoom() / 1.25), { duration: 180 })}
            >
              −
            </button>
            <span className="wb-dock-pct wb-num" aria-live="polite">
              {Math.round(viewport.zoom * 100)}%
            </span>
            <button
              type="button"
              className="wb-dock-btn"
              aria-label="Zoom in"
              onClick={() => void zoomTo(Math.min(2.2, getZoom() * 1.25), { duration: 180 })}
            >
              +
            </button>
            <button
              type="button"
              className="wb-dock-btn"
              onClick={() => {
                cancelPendingFocus();
                if (layoutMode === 'micro') {
                  pendingMesoCenterRef.current = true;
                  void zoomTo(0.80, { duration: 0 });
                } else if (layout && layout.containers.length > 0) {
                  frameFullGraph(layout, {
                    inspectorOpen: Boolean(selectedNode),
                    isMacro: layoutMode === 'macro',
                    duration: 220,
                  });
                } else {
                  void fitView({ padding: 0.08, minZoom: 0.25, maxZoom: 1.0, duration: 220 });
                }
              }}
            >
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
          </div>
          <span className="wb-map-hint wb-muted">
            Click a claim to inspect · Double-click to open source
          </span>
        </div>

        {/* Collapsible Knowledge PR Drawer (structured math-aware change rows; raw diff collapsed) */}
        {showPrDrawer && proposals.length > 0 && (
          <section className="wb-pr-drawer" aria-label="Knowledge PR proposals">
            <div className="wb-pr-head">
              <strong className="wb-pr-heading">Knowledge PR Proposals ({proposals.length})</strong>
              <button
                type="button"
                className="wb-icon-btn"
                aria-label="Close proposals drawer"
                onClick={() => setShowPrDrawer(false)}
              >
                ✕
              </button>
            </div>
            {prError && <div className="wb-inline-error">{prError}</div>}
            <div className="wb-pr-list">
              {proposals.map((pr) => {
                const changeRows =
                  pr.change_summaries && pr.change_summaries.length > 0
                    ? pr.change_summaries
                    : parseProposalChangesFallback(pr.unified_diff, titleById);
                const showRaw = expandedRawDiffs.has(pr.proposal_id);
                const affectedCount =
                  typeof pr.affected_count === 'number'
                    ? pr.affected_count
                    : (pr.affected_nodes?.length ?? changeRows.length);
                return (
                  <div key={pr.proposal_id} className="wb-pr-card">
                    <div className="wb-pr-card-top">
                      <div className="wb-pr-card-head-text">
                        <div className="wb-pr-card-title">
                          <MathText text={pr.title} inlineOnly />
                        </div>
                        {affectedCount > 0 && (
                          <span className="wb-meta-tag wb-num">
                            {formatClaimCount(affectedCount)} affected
                          </span>
                        )}
                      </div>
                      <div className="wb-pr-card-actions">
                        {pr.unified_diff && (
                          <button
                            type="button"
                            className="wb-btn wb-btn-subtle"
                            aria-expanded={showRaw}
                            onClick={() =>
                              setExpandedRawDiffs((prev) => {
                                const next = new Set(prev);
                                if (next.has(pr.proposal_id)) next.delete(pr.proposal_id);
                                else next.add(pr.proposal_id);
                                return next;
                              })
                            }
                          >
                            {showRaw ? 'Hide raw diff' : 'Raw diff'}
                          </button>
                        )}
                        <button
                          type="button"
                          className="wb-btn wb-btn-accent"
                          disabled={applyingPrId !== null}
                          onClick={async () => {
                            setApplyingPrId(pr.proposal_id);
                            setPrError(null);
                            try {
                              await transport.call('kg.apply_proposal', {
                                proposal_id: pr.proposal_id,
                              });
                              await onRefreshGraph();
                            } catch (err) {
                              setPrError(err instanceof Error ? err.message : 'Unable to apply proposal');
                            } finally {
                              setApplyingPrId(null);
                            }
                          }}
                        >
                          {applyingPrId === pr.proposal_id ? 'Applying…' : 'Apply Update'}
                        </button>
                      </div>
                    </div>
                    {(pr.clean_rationale || pr.rationale) && (
                      <p className="wb-pr-rationale">
                        <MathText text={pr.clean_rationale || pr.rationale} inlineOnly />
                      </p>
                    )}
                    {changeRows.length > 0 && (
                      <div className="wb-pr-changes">
                        {changeRows.map((row, idx) => (
                          <div key={`${row.op}-${row.target}-${idx}`} className="wb-pr-change-row">
                            <span className="wb-pr-op-badge">{row.op}</span>
                            <span className="wb-pr-change-target">
                              <MathText text={row.target} inlineOnly />
                            </span>
                            <span className="wb-pr-change-detail">
                              {row.field ? `${row.field}: ` : ''}
                              <MathText text={row.summary} inlineOnly />
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                    {showRaw && pr.unified_diff && (
                      <pre
                        className="wb-diff-pre"
                        tabIndex={0}
                        role="region"
                        aria-label="Unified change preview"
                      >
                        {pr.unified_diff}
                      </pre>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        )}
      </div>

      {/* Single-Click Side Inspector */}
      {selectedNode && (
        <ClaimInspector
          node={selectedNode}
          allNodes={graph?.nodes ?? []}
          edges={graph?.edges ?? []}
          proposals={proposals}
          transport={transport}
          onSelectNode={handleSelectNode}
          onClose={() => {
            cancelPendingFocus();
            setSelectedNodeId(null);
          }}
          onOpenProposals={() => setShowPrDrawer(true)}
        />
      )}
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
