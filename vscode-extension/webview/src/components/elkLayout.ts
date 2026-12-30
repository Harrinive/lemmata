import ELK, { type ElkEdgeSection, type ElkExtendedEdge, type ElkNode } from 'elkjs/lib/elk.bundled.js';

import {
  effectiveStatusOf,
  isSoftStale,
  normalizeClaimKind,
  normalizeClaimPriority,
} from '../physicsFormat';
import type { ClaimPriority, ClaimStatus, GraphEdge, GraphNode, SlideKind, ZoomTier } from '../types';
import {
  COMPACT_CARD_WIDTH,
  COMPACT_SLOT_BUFFER_PX,
  DETAILED_CARD_WIDTH,
  DETAILED_SLOT_BUFFER_PX,
  estimateCompactCardSize,
  estimateDetailedCardSize,
  selectUniqueFigureSlideNodeIds,
  type CardLayoutSize,
} from './cardTemplates';
import { stripLatexToAccessibleText } from './MathText';
import type { LayoutBounds } from './zoomModel';

export const OVERVIEW_CARD_WIDTH = 320;
export const CLAIM_CARD_DEFAULT_WIDTH = DETAILED_CARD_WIDTH;
export const CLAIM_CARD_DEFAULT_HEIGHT = 136;
export const SLOT_BUFFER_PX = DETAILED_SLOT_BUFFER_PX;
export const CLAIM_CARD_DEFAULT_SLOT_HEIGHT = CLAIM_CARD_DEFAULT_HEIGHT + SLOT_BUFFER_PX;
export const TOPIC_COLLAPSED_WIDTH = 300;
export const TOPIC_COLLAPSED_HEIGHT = 104;
export const MAP_HEADER_CLEARANCE = 44;
export const DETAIL_HEADER_CLEARANCE = 52;
export const MIN_MAP_CLUSTER_WIDTH = 300;
export const MIN_MAP_CLUSTER_HEIGHT = 132;
export const MIN_DETAIL_CLUSTER_WIDTH = 440;
export const MIN_DETAIL_CLUSTER_HEIGHT = 220;

/**
 * Dependency edge kinds where `source --kind--> target` means `target` is the upstream
 * foundation/prerequisite and `source` is the downstream dependent claim.
 * Evidential edge kinds (`supports`, `visualizes`, `refutes`) already flow upstream -> downstream.
 */
export const BACKWARD_DEPENDENCY_KINDS = new Set([
  'depends_on',
  'assumes',
  'derived_from',
  'valid_in',
  'cites',
  'supersedes',
]);

const CORE_STRUCTURAL_KINDS = new Set([
  'assumes',
  'depends_on',
  'derived_from',
  'supersedes',
]);

const KIND_TOPO_ORDER: Record<string, number> = {
  question: 0,
  assumption: 1,
  analytic: 2,
  numeric: 3,
};

/**
 * Select a cycle-free subset of edges to feed into the left-to-right layered rank solver.
 *
 * 1. Build the structural DAG first from dependency edges (`assumes`, `depends_on`,
 *    `derived_from`, `supersedes`, then `valid_in`, `cites`), orienting prerequisites
 *    left of dependents.
 * 2. Add evidential edges (`supports`, `refutes`, `visualizes`) ONLY when doing so
 *    does NOT introduce a cycle in the directed layout graph.
 *
 * Excluded edges are still rendered visually in React Flow; omitting them from the
 * rank solver prevents cycle-breaking from inverting the causal flow backwards.
 */
export function selectAcyclicLayoutEdges(
  edges: readonly GraphEdge[],
  _nodeById?: ReadonlyMap<string, GraphNode>,
): { layoutEdges: GraphEdge[]; excludedEdges: GraphEdge[] } {
  const structural: GraphEdge[] = [];
  const evidential: GraphEdge[] = [];

  for (const e of edges) {
    if (e.source === e.target) continue;
    if (BACKWARD_DEPENDENCY_KINDS.has(e.kind)) {
      structural.push(e);
    } else {
      evidential.push(e);
    }
  }

  structural.sort((a, b) => {
    const ca = CORE_STRUCTURAL_KINDS.has(a.kind) ? 0 : 1;
    const cb = CORE_STRUCTURAL_KINDS.has(b.kind) ? 0 : 1;
    if (ca !== cb) return ca - cb;
    return a.id.localeCompare(b.id);
  });

  evidential.sort((a, b) => a.id.localeCompare(b.id));

  const adj = new Map<string, Set<string>>();
  const canReach = (start: string, target: string): boolean => {
    if (start === target) return true;
    const seen = new Set<string>([start]);
    const stack = [start];
    while (stack.length > 0) {
      const cur = stack.pop()!;
      const nexts = adj.get(cur);
      if (!nexts) continue;
      for (const nxt of nexts) {
        if (nxt === target) return true;
        if (!seen.has(nxt)) {
          seen.add(nxt);
          stack.push(nxt);
        }
      }
    }
    return false;
  };

  const addDirected = (u: string, v: string) => {
    let bucket = adj.get(u);
    if (!bucket) {
      bucket = new Set<string>();
      adj.set(u, bucket);
    }
    bucket.add(v);
  };

  const layoutEdges: GraphEdge[] = [];
  const excludedEdges: GraphEdge[] = [];

  for (const e of structural) {
    const { flowSource, flowTarget } = orientEdgeForFlow(e);
    if (canReach(flowTarget, flowSource)) {
      excludedEdges.push(e);
      continue;
    }
    addDirected(flowSource, flowTarget);
    layoutEdges.push(e);
  }

  for (const e of evidential) {
    const { flowSource, flowTarget } = orientEdgeForFlow(e);
    if (canReach(flowTarget, flowSource)) {
      excludedEdges.push(e);
      continue;
    }
    addDirected(flowSource, flowTarget);
    layoutEdges.push(e);
  }

  return { layoutEdges, excludedEdges };
}

/**
 * Derive a deterministic 1-indexed order for all `core` claims directly from the
 * acyclic causal DAG (upstream prerequisites first, downstream results later).
 */
export function computeDerivedCoreOrder(
  nodes: readonly GraphNode[],
  edges: readonly GraphEdge[],
): Map<string, number> {
  const result = new Map<string, number>();
  if (nodes.length === 0) return result;

  const nodeById = new Map(nodes.map((n) => [n.id, n]));
  const relevantEdges = edges.filter(
    (e) => e.source !== e.target && nodeById.has(e.source) && nodeById.has(e.target),
  );
  const { layoutEdges } = selectAcyclicLayoutEdges(relevantEdges, nodeById);

  const inDegree = new Map<string, number>();
  const outgoing = new Map<string, string[]>();
  for (const n of nodes) {
    inDegree.set(n.id, 0);
    outgoing.set(n.id, []);
  }
  for (const e of layoutEdges) {
    const { flowSource, flowTarget } = orientEdgeForFlow(e);
    if (!nodeById.has(flowSource) || !nodeById.has(flowTarget)) continue;
    outgoing.get(flowSource)!.push(flowTarget);
    inDegree.set(flowTarget, (inDegree.get(flowTarget) ?? 0) + 1);
  }

  const compareTieBreak = (idA: string, idB: string): number => {
    const a = nodeById.get(idA)!;
    const b = nodeById.get(idB)!;
    const ka = KIND_TOPO_ORDER[normalizeClaimKind(a.kind)] ?? 9;
    const kb = KIND_TOPO_ORDER[normalizeClaimKind(b.kind)] ?? 9;
    if (ka !== kb) return ka - kb;
    const ca = getNodeClusterLabel(a).toLowerCase();
    const cb = getNodeClusterLabel(b).toLowerCase();
    if (ca !== cb) return ca.localeCompare(cb);
    const ta = a.title.toLowerCase();
    const tb = b.title.toLowerCase();
    if (ta !== tb) return ta.localeCompare(tb);
    return a.id.localeCompare(b.id);
  };

  const ready: string[] = [];
  for (const [id, deg] of inDegree.entries()) {
    if (deg === 0) ready.push(id);
  }
  ready.sort(compareTieBreak);

  const topoOrder: string[] = [];
  while (ready.length > 0) {
    const cur = ready.shift()!;
    topoOrder.push(cur);
    for (const nxt of outgoing.get(cur) ?? []) {
      const nextDeg = (inDegree.get(nxt) ?? 1) - 1;
      inDegree.set(nxt, nextDeg);
      if (nextDeg === 0) {
        ready.push(nxt);
        ready.sort(compareTieBreak);
      }
    }
  }

  // Defensive fallback if any node remained unvisited.
  if (topoOrder.length < nodes.length) {
    const visited = new Set(topoOrder);
    const remaining = nodes
      .map((n) => n.id)
      .filter((id) => !visited.has(id))
      .sort(compareTieBreak);
    topoOrder.push(...remaining);
  }

  let seq = 1;
  for (const id of topoOrder) {
    const n = nodeById.get(id);
    if (n && normalizeClaimPriority(n.priority) === 'core') {
      result.set(id, seq++);
    }
  }
  return result;
}

export function orientEdgeForFlow(
  edge: Pick<GraphEdge, 'source' | 'target' | 'kind'>,
): { flowSource: string; flowTarget: string; reversed: boolean } {
  if (BACKWARD_DEPENDENCY_KINDS.has(edge.kind)) {
    return { flowSource: edge.target, flowTarget: edge.source, reversed: true };
  }
  return { flowSource: edge.source, flowTarget: edge.target, reversed: false };
}

export interface RoutePoint {
  x: number;
  y: number;
}

export interface RoutedEdgePath {
  points: RoutePoint[];
  labelX: number;
  labelY: number;
  fixedEndpoints?: boolean;
}

export interface ClusterHighlight {
  id: string;
  title: string;
  priority: ClaimPriority;
  status: ClaimStatus;
  softStale?: boolean;
  coreOrder: number | null;
}

export interface ClusterSummary {
  id: string;
  label: string;
  sectionIndex: number;
  nodeIds: string[];
  total: number;
  counts: {
    accepted: number;
    stale: number;
    refuted: number;
    working: number;
    superseded: number;
    other: number;
  };
  priorityCounts: {
    core: number;
    supporting: number;
    archived: number;
  };
  minCoreOrder: number | null;
  highlights: ClusterHighlight[];
  inLinks: number;
  outLinks: number;
}

export interface LayoutContainerRect {
  id: string;
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
  gridRow: number;
  gridCol: number;
  summary: ClusterSummary;
  collapsed: boolean;
}

export interface LayoutClaimPos {
  id: string;
  parentId: string | null;
  x: number;
  y: number;
  width: number;
  height: number;
  figureHeight: number;
  hasFigure: boolean;
  slideKind: SlideKind;
}

export interface ClusterEdgePair {
  sourceId: string;
  sourceTitle: string;
  targetId: string;
  targetTitle: string;
  kind: string;
}

export interface AggregatedClusterEdge {
  id: string;
  sourceClusterId: string;
  targetClusterId: string;
  count: number;
  kinds: string[];
  kindCounts: Record<string, number>;
  pairs: ClusterEdgePair[];
}

export interface ComputedMapLayout {
  mode: ZoomTier;
  filterKey: string;
  clusterCount: number;
  showContainers: boolean;
  containers: LayoutContainerRect[];
  claims: LayoutClaimPos[];
  clusterEdges: AggregatedClusterEdge[];
  nodeToCluster: Map<string, string>;
  edgeRoutes: Map<string, RoutedEdgePath>;
  bounds: LayoutBounds | null;
  geometryKey?: string;
}

interface BoxRect {
  id: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

interface LabelSize {
  halfW: number;
  halfH: number;
}

const PRIORITY_SORT_ORDER: Record<ClaimPriority, number> = {
  core: 0,
  supporting: 1,
  archived: 2,
};

const STATUS_SORT_ORDER: Record<ClaimStatus, number> = {
  accepted: 0,
  stale: 1,
  working: 2,
  refuted: 3,
  superseded: 4,
  quarantined: 5,
};

const MATH_PRESENT_RE = /\$|\\/;

function compareSummaryCoreOrder(a: ClusterSummary, b: ClusterSummary): number {
  const aTier = a.minCoreOrder !== null ? 0 : a.priorityCounts.core > 0 ? 1 : 2;
  const bTier = b.minCoreOrder !== null ? 0 : b.priorityCounts.core > 0 ? 1 : 2;
  if (aTier !== bTier) return aTier - bTier;
  if (
    a.minCoreOrder !== null &&
    b.minCoreOrder !== null &&
    a.minCoreOrder !== b.minCoreOrder
  ) {
    return a.minCoreOrder - b.minCoreOrder;
  }
  return a.label.toLowerCase().localeCompare(b.label.toLowerCase());
}

/**
 * Deterministic multi-row spine partition shared identically by Overview, Map, and Detail
 * so every section stays in the exact same (row, col) grid slot across view transitions.
 */
export function partitionSpineRows<T>(items: readonly T[]): T[][] {
  const n = items.length;
  if (n === 0) return [];
  if (n <= 3) return [[...items]];
  const rowCount =
    n <= 6 ? 2 : n <= 9 ? 3 : Math.ceil(n / Math.ceil(Math.sqrt(n * 1.5)));
  const rows: T[][] = [];
  let idx = 0;
  for (let r = 0; r < rowCount; r++) {
    const remainingItems = n - idx;
    const remainingRows = rowCount - r;
    const take = Math.ceil(remainingItems / remainingRows);
    rows.push(items.slice(idx, idx + take));
    idx += take;
  }
  return rows;
}

const elk = new ELK();

export function clusterIdForLabel(label: string): string {
  const slug = label
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return `cluster:${slug || 'general'}`;
}

export function getNodeClusterLabel(node: GraphNode): string {
  const raw = (node.cluster || node.topic || '').trim();
  return raw || 'General';
}

/**
 * Order sections by inter-section causal topological flow first so root foundational
 * sections (`inLinks == 0`) land in layer 0 (`§1`) and inter-section arrows flow
 * forward `§1 → §2 → §3`. Uses `compareSummaryCoreOrder` strictly as the tie-breaker
 * within the same causal layer.
 */
export function orderClusterSummariesByCausalFlow(
  summaries: readonly ClusterSummary[],
  clusterEdges: readonly AggregatedClusterEdge[],
): ClusterSummary[] {
  if (summaries.length <= 1) {
    return summaries.map((s, idx) => ({ ...s, sectionIndex: idx + 1 }));
  }

  const summaryById = new Map(summaries.map((s) => [s.id, s]));
  const candidates = clusterEdges.filter(
    (ce) =>
      ce.sourceClusterId !== ce.targetClusterId &&
      summaryById.has(ce.sourceClusterId) &&
      summaryById.has(ce.targetClusterId),
  );

  const outgoing = new Map(summaries.map((s) => [s.id, new Set<string>()]));
  const incoming = new Map(summaries.map((s) => [s.id, new Set<string>()]));
  for (const edge of candidates) {
    outgoing.get(edge.sourceClusterId)!.add(edge.targetClusterId);
    incoming.get(edge.targetClusterId)!.add(edge.sourceClusterId);
  }
  const reachable = (graph: ReadonlyMap<string, Set<string>>, start: string): Set<string> => {
    const seen = new Set<string>([start]);
    const stack = [start];
    while (stack.length > 0) {
      for (const next of graph.get(stack.pop()!) ?? []) {
        if (!seen.has(next)) {
          seen.add(next);
          stack.push(next);
        }
      }
    }
    return seen;
  };

  // Sections that can reach one another share a causal layer and use the core spine as their tie-breaker.
  const component = new Map<string, string>();
  for (const { id } of summaries) {
    if (component.has(id)) continue;
    const ancestors = reachable(incoming, id);
    for (const descendant of reachable(outgoing, id)) {
      if (ancestors.has(descendant)) component.set(descendant, id);
    }
  }

  const adj = new Map<string, Set<string>>();
  const inDeg = new Map<string, number>();
  for (const id of new Set(component.values())) {
    adj.set(id, new Set());
    inDeg.set(id, 0);
  }

  for (const edge of candidates) {
    const source = component.get(edge.sourceClusterId)!;
    const target = component.get(edge.targetClusterId)!;
    if (source === target) continue;
    const bucket = adj.get(source)!;
    if (!bucket.has(target)) {
      bucket.add(target);
      inDeg.set(target, inDeg.get(target)! + 1);
    }
  }

  // Kahn's algorithm + longest-path topological layering so roots (`inDeg === 0`) sit in layer 0.
  const layer = new Map<string, number>();
  const queue: string[] = [];
  for (const [id, degree] of inDeg) {
    layer.set(id, 0);
    if (degree === 0) queue.push(id);
  }

  while (queue.length > 0) {
    const u = queue.shift()!;
    const uLayer = layer.get(u) ?? 0;
    for (const v of adj.get(u) ?? []) {
      const prevLayer = layer.get(v) ?? 0;
      if (uLayer + 1 > prevLayer) {
        layer.set(v, uLayer + 1);
      }
      const nextDeg = (inDeg.get(v) ?? 1) - 1;
      inDeg.set(v, nextDeg);
      if (nextDeg === 0) {
        queue.push(v);
      }
    }
  }

  return [...summaries]
    .sort((a, b) => {
      const la = layer.get(component.get(a.id)!) ?? 0;
      const lb = layer.get(component.get(b.id)!) ?? 0;
      if (la !== lb) return la - lb;
      // Within layer 0, place active causal foundations (outgoing links > 0) ahead of isolated sections.
      if (la === 0) {
        const aRoot = a.outLinks > 0 ? 0 : 1;
        const bRoot = b.outLinks > 0 ? 0 : 1;
        if (aRoot !== bRoot) return aRoot - bRoot;
      }
      return compareSummaryCoreOrder(a, b);
    })
    .map((summary, idx) => ({
      ...summary,
      sectionIndex: idx + 1,
    }));
}

export function buildClusterSummaries(
  nodes: GraphNode[],
  coreOrderById?: ReadonlyMap<string, number>,
  edges?: readonly GraphEdge[],
): {
  summaries: ClusterSummary[];
  nodeToCluster: Map<string, string>;
} {
  const byCluster = new Map<string, { label: string; nodes: GraphNode[] }>();
  const nodeToCluster = new Map<string, string>();

  const coreRankOf = (n: GraphNode): number =>
    coreOrderById?.get(n.id) ?? Number.POSITIVE_INFINITY;

  const sortedNodes = [...nodes].sort((a, b) => {
    const ca = getNodeClusterLabel(a).toLowerCase();
    const cb = getNodeClusterLabel(b).toLowerCase();
    if (ca !== cb) return ca.localeCompare(cb);
    const pa = PRIORITY_SORT_ORDER[normalizeClaimPriority(a.priority)];
    const pb = PRIORITY_SORT_ORDER[normalizeClaimPriority(b.priority)];
    if (pa !== pb) return pa - pb;
    const spa = coreRankOf(a);
    const spb = coreRankOf(b);
    if (spa !== spb) return spa - spb;
    const sa = STATUS_SORT_ORDER[effectiveStatusOf(a)] ?? 9;
    const sb = STATUS_SORT_ORDER[effectiveStatusOf(b)] ?? 9;
    if (sa !== sb) return sa - sb;
    const ta = a.title.toLowerCase();
    const tb = b.title.toLowerCase();
    if (ta !== tb) return ta.localeCompare(tb);
    return a.id.localeCompare(b.id);
  });

  for (const n of sortedNodes) {
    const label = getNodeClusterLabel(n);
    const cid = clusterIdForLabel(label);
    nodeToCluster.set(n.id, cid);
    let bucket = byCluster.get(cid);
    if (!bucket) {
      bucket = { label, nodes: [] };
      byCluster.set(cid, bucket);
    }
    bucket.nodes.push(n);
  }

  const summaries: ClusterSummary[] = Array.from(byCluster.entries())
    .map(([id, bucket]) => {
      const counts = { accepted: 0, stale: 0, refuted: 0, working: 0, superseded: 0, other: 0 };
      const priorityCounts = { core: 0, supporting: 0, archived: 0 };
      let minCoreOrder: number | null = null;
      for (const n of bucket.nodes) {
        const effStatus = effectiveStatusOf(n);
        if (effStatus === 'accepted') counts.accepted++;
        else if (effStatus === 'stale') counts.stale++;
        else if (effStatus === 'refuted') counts.refuted++;
        else if (effStatus === 'working') counts.working++;
        else if (effStatus === 'superseded') counts.superseded++;
        else counts.other++;

        const prio = normalizeClaimPriority(n.priority);
        priorityCounts[prio]++;
        const order = coreOrderById?.get(n.id) ?? null;
        if (prio === 'core' && order !== null) {
          if (minCoreOrder === null || order < minCoreOrder) {
            minCoreOrder = order;
          }
        }
      }

      const highlights: ClusterHighlight[] = bucket.nodes.slice(0, 2).map((n) => ({
        id: n.id,
        title: n.title,
        priority: normalizeClaimPriority(n.priority),
        status: effectiveStatusOf(n),
        softStale: isSoftStale(n),
        coreOrder: coreOrderById?.get(n.id) ?? null,
      }));

      return {
        id,
        label: bucket.label,
        sectionIndex: 0,
        nodeIds: bucket.nodes.map((n) => n.id),
        total: bucket.nodes.length,
        counts,
        priorityCounts,
        minCoreOrder,
        highlights,
        inLinks: 0,
        outLinks: 0,
      };
    })
    .sort(compareSummaryCoreOrder)
    .map((summary, idx) => ({
      ...summary,
      sectionIndex: idx + 1,
    }));

  if (edges && edges.length > 0 && summaries.length > 1) {
    const nodeById = new Map(nodes.map((n) => [n.id, n]));
    const clusterEdges = buildAggregatedClusterEdges(edges, nodeToCluster, nodeById);
    const withLinks = attachLinkCounts(summaries, clusterEdges);
    return {
      summaries: orderClusterSummariesByCausalFlow(withLinks, clusterEdges),
      nodeToCluster,
    };
  }

  return { summaries, nodeToCluster };
}

export function buildAggregatedClusterEdges(
  edges: readonly GraphEdge[],
  nodeToCluster: Map<string, string>,
  nodeById?: ReadonlyMap<string, GraphNode>,
): AggregatedClusterEdge[] {
  const agg = new Map<
    string,
    {
      source: string;
      target: string;
      count: number;
      kindCounts: Record<string, number>;
      pairs: ClusterEdgePair[];
    }
  >();

  for (const e of edges) {
    const { flowSource, flowTarget } = orientEdgeForFlow(e);
    const sc = nodeToCluster.get(flowSource);
    const tc = nodeToCluster.get(flowTarget);
    if (!sc || !tc || sc === tc) continue;
    const key = `${sc}->${tc}`;
    let entry = agg.get(key);
    if (!entry) {
      entry = { source: sc, target: tc, count: 0, kindCounts: {}, pairs: [] };
      agg.set(key, entry);
    }
    entry.count += 1;
    entry.kindCounts[e.kind] = (entry.kindCounts[e.kind] ?? 0) + 1;
    if (entry.pairs.length < 12) {
      entry.pairs.push({
        sourceId: flowSource,
        sourceTitle: nodeById?.get(flowSource)?.title ?? flowSource,
        targetId: flowTarget,
        targetTitle: nodeById?.get(flowTarget)?.title ?? flowTarget,
        kind: e.kind,
      });
    }
  }

  return Array.from(agg.entries())
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([key, v]) => ({
      id: `cluster-edge:${key}`,
      sourceClusterId: v.source,
      targetClusterId: v.target,
      count: v.count,
      kinds: Object.keys(v.kindCounts).sort(),
      kindCounts: v.kindCounts,
      pairs: v.pairs,
    }));
}

export type ClusterConnectionDirection = 'incoming' | 'outgoing' | 'both';

export function computeConnectedClusterDirections(
  activeClusterId: string | null,
  clusterEdges: readonly Pick<AggregatedClusterEdge, 'sourceClusterId' | 'targetClusterId'>[],
): Map<string, ClusterConnectionDirection> {
  const dirs = new Map<string, ClusterConnectionDirection>();
  if (!activeClusterId) return dirs;
  for (const ce of clusterEdges) {
    if (ce.sourceClusterId === activeClusterId && ce.targetClusterId !== activeClusterId) {
      const prev = dirs.get(ce.targetClusterId);
      dirs.set(
        ce.targetClusterId,
        prev === 'incoming' || prev === 'both' ? 'both' : 'outgoing',
      );
    } else if (ce.targetClusterId === activeClusterId && ce.sourceClusterId !== activeClusterId) {
      const prev = dirs.get(ce.sourceClusterId);
      dirs.set(
        ce.sourceClusterId,
        prev === 'outgoing' || prev === 'both' ? 'both' : 'incoming',
      );
    }
  }
  return dirs;
}

function attachLinkCounts(
  summaries: ClusterSummary[],
  clusterEdges: AggregatedClusterEdge[],
): ClusterSummary[] {
  const inMap = new Map<string, number>();
  const outMap = new Map<string, number>();
  for (const ce of clusterEdges) {
    outMap.set(ce.sourceClusterId, (outMap.get(ce.sourceClusterId) ?? 0) + ce.count);
    inMap.set(ce.targetClusterId, (inMap.get(ce.targetClusterId) ?? 0) + ce.count);
  }
  return summaries.map((s) => ({
    ...s,
    inLinks: inMap.get(s.id) ?? 0,
    outLinks: outMap.get(s.id) ?? 0,
  }));
}

function simplifyPolyline(raw: RoutePoint[]): RoutePoint[] {
  const pts: RoutePoint[] = [];
  for (const p of raw) {
    const prev = pts[pts.length - 1];
    if (prev && Math.hypot(p.x - prev.x, p.y - prev.y) < 0.5) continue;
    pts.push({ x: Math.round(p.x * 10) / 10, y: Math.round(p.y * 10) / 10 });
  }
  if (pts.length <= 2) return pts;

  const cleaned: RoutePoint[] = [pts[0]];
  for (let i = 1; i < pts.length - 1; i++) {
    const a = cleaned[cleaned.length - 1];
    const b = pts[i];
    const c = pts[i + 1];
    const sameX = Math.abs(a.x - b.x) < 0.5 && Math.abs(b.x - c.x) < 0.5;
    const sameY = Math.abs(a.y - b.y) < 0.5 && Math.abs(b.y - c.y) < 0.5;
    if (sameX || sameY) continue;
    cleaned.push(b);
  }
  cleaned.push(pts[pts.length - 1]);
  return cleaned;
}

function labelBoxOverlapsRect(
  cx: number,
  cy: number,
  size: LabelSize,
  box: BoxRect,
  pad = 4,
): boolean {
  return (
    cx + size.halfW > box.x - pad &&
    cx - size.halfW < box.x + box.width + pad &&
    cy + size.halfH > box.y - pad &&
    cy - size.halfH < box.y + box.height + pad
  );
}

function pickClearLabelPosition(
  points: RoutePoint[],
  obstacles: BoxRect[],
  labelSize: LabelSize,
): { labelX: number; labelY: number } {
  if (points.length < 2) {
    const p = points[0] ?? { x: 0, y: 0 };
    return { labelX: p.x, labelY: p.y };
  }

  let bestScore = -Infinity;
  let bestX = (points[0].x + points[points.length - 1].x) / 2;
  let bestY = (points[0].y + points[points.length - 1].y) / 2;

  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    const len = Math.hypot(b.x - a.x, b.y - a.y);
    if (len < 12) continue;

    const fractions = len >= 140 ? [0.5, 0.35, 0.65, 0.25, 0.75] : [0.5, 0.38, 0.62];
    const isHorizontal = Math.abs(a.y - b.y) < 1;
    for (const frac of fractions) {
      const mx = a.x + (b.x - a.x) * frac;
      const my = a.y + (b.y - a.y) * frac;
      const blocked = obstacles.some((box) => labelBoxOverlapsRect(mx, my, labelSize, box, 4));
      const centerBonus = frac === 0.5 ? 14 : 0;
      const score = len + (isHorizontal ? 48 : 0) + centerBonus - (blocked ? 10000 : 0);
      if (score > bestScore) {
        bestScore = score;
        bestX = mx;
        bestY = my;
      }
    }
  }

  return { labelX: Math.round(bestX), labelY: Math.round(bestY) };
}

function pickIntraClusterLabelPosition(
  points: RoutePoint[],
  obstacles: BoxRect[],
  labelSize: LabelSize,
): { labelX: number; labelY: number } {
  if (points.length >= 4) {
    const p0 = points[0];
    const p1 = points[1];
    const p2 = points[2];
    const p3 = points[points.length - 1];
    const isZ =
      Math.abs(p0.y - p1.y) < 2 && Math.abs(p1.x - p2.x) < 2 && Math.abs(p2.y - p3.y) < 2;
    if (isZ && Math.abs(p3.x - p0.x) >= 48) {
      const dy = p2.y - p1.y;
      if (Math.abs(dy) >= 24) {
        const candidateX = Math.round(p1.x);
        const candidateY = Math.round(p1.y + dy * 0.34);
        if (!obstacles.some((box) => labelBoxOverlapsRect(candidateX, candidateY, labelSize, box, 3))) {
          return { labelX: candidateX, labelY: candidateY };
        }
      } else {
        const candidateX = Math.round((p0.x + p3.x) / 2);
        const candidateY = Math.round(p0.y);
        if (!obstacles.some((box) => labelBoxOverlapsRect(candidateX, candidateY, labelSize, box, 3))) {
          return { labelX: candidateX, labelY: candidateY };
        }
      }
    }
  }
  return pickClearLabelPosition(points, obstacles, labelSize);
}

function findHostSegment(
  points: RoutePoint[],
  lx: number,
  ly: number,
): { a: RoutePoint; b: RoutePoint; isHoriz: boolean; isVert: boolean } | null {
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    const isHoriz = Math.abs(a.y - b.y) < 2;
    const isVert = Math.abs(a.x - b.x) < 2;
    if (isHoriz) {
      const lo = Math.min(a.x, b.x);
      const hi = Math.max(a.x, b.x);
      if (Math.abs(ly - a.y) < 3 && lx >= lo - 2 && lx <= hi + 2) {
        return { a, b, isHoriz: true, isVert: false };
      }
    } else if (isVert) {
      const lo = Math.min(a.y, b.y);
      const hi = Math.max(a.y, b.y);
      if (Math.abs(lx - a.x) < 3 && ly >= lo - 2 && ly <= hi + 2) {
        return { a, b, isHoriz: false, isVert: true };
      }
    }
  }
  return null;
}

function deoverlapEdgeLabels(
  edgeRoutes: Map<string, RoutedEdgePath>,
  obstacles: BoxRect[],
  labelSize: LabelSize,
): void {
  const placed: Array<{ x: number; y: number }> = [];
  const entries = Array.from(edgeRoutes.entries()).sort((a, b) => {
    if (Math.abs(a[1].labelX - b[1].labelX) > 24) return a[1].labelX - b[1].labelX;
    return a[1].labelY - b[1].labelY;
  });

  const minDx = labelSize.halfW * 2 + 8;
  const minDy = labelSize.halfH * 2 + 6;

  const collidesPlaced = (x: number, y: number) =>
    placed.some((p) => Math.abs(p.x - x) < minDx && Math.abs(p.y - y) < minDy);

  const hitsObstacle = (x: number, y: number) =>
    obstacles.some((box) => labelBoxOverlapsRect(x, y, labelSize, box, 4));

  const isFree = (x: number, y: number) => !collidesPlaced(x, y) && !hitsObstacle(x, y);

  for (const [, route] of entries) {
    let lx = route.labelX;
    let ly = route.labelY;

    if (!isFree(lx, ly)) {
      let resolved = false;

      const host = findHostSegment(route.points, lx, ly);
      if (host?.isHoriz) {
        const lo = Math.min(host.a.x, host.b.x) + labelSize.halfW;
        const hi = Math.max(host.a.x, host.b.x) - labelSize.halfW;
        for (const dx of [-88, 88, -142, 142, -196, 196]) {
          const candX = lx + dx;
          if (candX >= lo && candX <= hi && isFree(candX, host.a.y)) {
            lx = candX;
            ly = host.a.y;
            resolved = true;
            break;
          }
        }
      } else if (host?.isVert) {
        const lo = Math.min(host.a.y, host.b.y) + labelSize.halfH;
        const hi = Math.max(host.a.y, host.b.y) - labelSize.halfH;
        for (const dy of [-34, 34, -68, 68, -102, 102]) {
          const candY = ly + dy;
          if (candY >= lo && candY <= hi && isFree(host.a.x, candY)) {
            lx = host.a.x;
            ly = candY;
            resolved = true;
            break;
          }
        }
      }

      if (!resolved && route.points.length >= 2) {
        const segs: Array<{ a: RoutePoint; b: RoutePoint; len: number }> = [];
        for (let i = 0; i < route.points.length - 1; i++) {
          const a = route.points[i];
          const b = route.points[i + 1];
          const len = Math.hypot(b.x - a.x, b.y - a.y);
          if (len >= 24) segs.push({ a, b, len });
        }
        segs.sort((u, v) => v.len - u.len);
        const fracs = [0.5, 0.36, 0.64, 0.25, 0.75, 0.16, 0.84];
        let bestX = lx;
        let bestY = ly;
        let bestScore = -Infinity;
        for (const seg of segs) {
          for (const frac of fracs) {
            const cx = seg.a.x + (seg.b.x - seg.a.x) * frac;
            const cy = seg.a.y + (seg.b.y - seg.a.y) * frac;
            if (isFree(cx, cy)) {
              lx = cx;
              ly = cy;
              resolved = true;
              break;
            }
            const clearObs = !hitsObstacle(cx, cy);
            const minPlacedDist = placed.reduce(
              (acc, p) => Math.min(acc, Math.hypot(p.x - cx, p.y - cy)),
              999,
            );
            const score = (clearObs ? 1000 : 0) + minPlacedDist + Math.min(seg.len, 220) * 0.1;
            if (score > bestScore) {
              bestScore = score;
              bestX = cx;
              bestY = cy;
            }
          }
          if (resolved) break;
        }
        if (!resolved && bestScore > -Infinity) {
          lx = bestX;
          ly = bestY;
        }
      }
    }

    route.labelX = Math.round(lx);
    route.labelY = Math.round(ly);
    placed.push({ x: route.labelX, y: route.labelY });
  }
}

function sectionToRoute(
  section: ElkEdgeSection | undefined,
  offsetX: number,
  offsetY: number,
  obstacles: BoxRect[],
  labelSize: LabelSize,
  intraCluster = false,
): RoutedEdgePath | null {
  if (!section?.startPoint || !section?.endPoint) return null;
  const raw: RoutePoint[] = [
    { x: section.startPoint.x + offsetX, y: section.startPoint.y + offsetY },
    ...(section.bendPoints ?? []).map((bp) => ({ x: bp.x + offsetX, y: bp.y + offsetY })),
    { x: section.endPoint.x + offsetX, y: section.endPoint.y + offsetY },
  ];
  const points = simplifyPolyline(raw);
  const { labelX, labelY } = intraCluster
    ? pickIntraClusterLabelPosition(points, obstacles, labelSize)
    : pickClearLabelPosition(points, obstacles, labelSize);
  return { points, labelX, labelY };
}

function horizSegmentHitsBox(x1: number, x2: number, y: number, box: BoxRect, pad = 10): boolean {
  const lo = Math.min(x1, x2);
  const hi = Math.max(x1, x2);
  return (
    hi > box.x - pad &&
    lo < box.x + box.width + pad &&
    y >= box.y - pad &&
    y <= box.y + box.height + pad
  );
}

function vertSegmentHitsBox(x: number, y1: number, y2: number, box: BoxRect, pad = 10): boolean {
  const lo = Math.min(y1, y2);
  const hi = Math.max(y1, y2);
  return (
    x >= box.x - pad &&
    x <= box.x + box.width + pad &&
    hi > box.y - pad &&
    lo < box.y + box.height + pad
  );
}

function routeCrossClusterEdge(params: {
  sx: number;
  sy: number;
  tx: number;
  ty: number;
  srcContainer: LayoutContainerRect;
  tgtContainer: LayoutContainerRect;
  allContainers: LayoutContainerRect[];
  allCardBoxes: BoxRect[];
  headerObstacles: BoxRect[];
  srcNodeId: string;
  tgtNodeId: string;
  laneIndex: number;
  labelSize: LabelSize;
}): RoutedEdgePath {
  const {
    sx,
    sy,
    tx,
    ty,
    srcContainer,
    tgtContainer,
    allContainers,
    allCardBoxes,
    headerObstacles,
    srcNodeId,
    tgtNodeId,
    laneIndex,
    labelSize,
  } = params;

  const laneShift = ((laneIndex % 5) - 2) * 8;
  const otherContainers = allContainers.filter(
    (c) => c.id !== srcContainer.id && c.id !== tgtContainer.id,
  );
  const otherCards = allCardBoxes.filter((b) => b.id !== srcNodeId && b.id !== tgtNodeId);
  const labelObstacles: BoxRect[] = [...otherCards, ...headerObstacles];

  const srcRight = srcContainer.x + srcContainer.width;
  const srcBottom = srcContainer.y + srcContainer.height;
  const tgtLeft = tgtContainer.x;
  const tgtBottom = tgtContainer.y + tgtContainer.height;

  const cardsRightOfSrc = otherCards.filter(
    (b) =>
      b.x >= sx - 4 &&
      b.x < srcRight &&
      b.y >= srcContainer.y &&
      b.y <= srcBottom &&
      horizSegmentHitsBox(sx, srcRight + 14, sy, b, 6),
  );

  const cardsLeftOfTgt = otherCards.filter(
    (b) =>
      b.x + b.width <= tx + 4 &&
      b.x >= tgtLeft &&
      b.y >= tgtContainer.y &&
      b.y <= tgtBottom &&
      horizSegmentHitsBox(tgtLeft - 14, tx, ty, b, 6),
  );

  const exitX = Math.max(sx + 18, srcRight + 18 + laneShift * 0.5);
  const entryX = Math.min(tx - 18, tgtLeft - 18 + laneShift * 0.5);
  const rawPoints: RoutePoint[] = [{ x: sx, y: sy }];

  const gapBetween = tgtLeft - srcRight;
  const sameRowForward =
    gapBetween >= 24 &&
    Math.abs(srcContainer.y - tgtContainer.y) < Math.min(srcContainer.height, tgtContainer.height);

  const srcBottomGutter = srcBottom + 20 + laneShift * 0.5;
  const tgtBottomGutter = tgtBottom + 20 + laneShift * 0.5;

  if (sameRowForward) {
    const blocking = otherContainers.filter(
      (c) =>
        c.x + c.width > srcRight &&
        c.x < tgtLeft &&
        (horizSegmentHitsBox(exitX, entryX, sy, c, 10) ||
          horizSegmentHitsBox(exitX, entryX, ty, c, 10) ||
          vertSegmentHitsBox((exitX + entryX) / 2, sy, ty, c, 10)),
    );

    if (blocking.length === 0 && cardsRightOfSrc.length === 0 && cardsLeftOfTgt.length === 0) {
      const midX = Math.max(
        srcRight + 8,
        Math.min(tgtLeft - 8, srcRight + gapBetween / 2 + laneShift),
      );
      rawPoints.push({ x: midX, y: sy });
      rawPoints.push({ x: midX, y: ty });
      rawPoints.push({ x: tx, y: ty });
    } else {
      const maxBot = Math.max(
        srcBottom,
        tgtBottom,
        ...blocking.map((b) => b.y + b.height),
      );
      const corrY = maxBot + 22 + laneShift * 0.5;

      if (cardsRightOfSrc.length === 0) {
        rawPoints.push({ x: exitX, y: sy });
        rawPoints.push({ x: exitX, y: corrY });
      } else {
        const localOutX = sx + 14;
        rawPoints.push({ x: localOutX, y: sy });
        rawPoints.push({ x: localOutX, y: corrY });
      }

      if (cardsLeftOfTgt.length === 0) {
        rawPoints.push({ x: entryX, y: corrY });
        rawPoints.push({ x: entryX, y: ty });
        rawPoints.push({ x: tx, y: ty });
      } else {
        const localInX = tx - 14;
        rawPoints.push({ x: localInX, y: corrY });
        rawPoints.push({ x: localInX, y: ty });
        rawPoints.push({ x: tx, y: ty });
      }
    }
  } else {
    const targetIsBelow = tgtContainer.y >= srcBottom + 14;
    const targetIsAbove = srcContainer.y >= tgtBottom + 14;
    const minCanvasLeft = Math.min(...allContainers.map((c) => c.x));
    const maxCanvasRight = Math.max(...allContainers.map((c) => c.x + c.width));

    let corridorY: number;
    if (targetIsBelow) {
      const aboveTgtBottom = allContainers
        .filter((c) => c.y + c.height <= tgtContainer.y - 12)
        .reduce((mx, c) => Math.max(mx, c.y + c.height), srcBottom);
      corridorY = (aboveTgtBottom + tgtContainer.y) / 2 + laneShift * 0.5;
    } else if (targetIsAbove) {
      const aboveSrcBottom = allContainers
        .filter((c) => c.y + c.height <= srcContainer.y - 12)
        .reduce((mx, c) => Math.max(mx, c.y + c.height), tgtBottom);
      corridorY = (aboveSrcBottom + srcContainer.y) / 2 + laneShift * 0.5;
    } else {
      const minSpanX = Math.min(srcContainer.x, tgtContainer.x);
      const maxSpanX = Math.max(srcRight, tgtContainer.x + tgtContainer.width);
      const rowMinY = Math.min(srcContainer.y, tgtContainer.y);
      const rowMaxBot = Math.max(srcBottom, tgtBottom);
      const blockingSameRow = otherContainers.filter(
        (c) =>
          c.x + c.width > minSpanX &&
          c.x < maxSpanX &&
          c.y + c.height > rowMinY &&
          c.y < rowMaxBot + 24,
      );
      const maxBot = Math.max(
        srcBottom,
        tgtBottom,
        ...blockingSameRow.map((b) => b.y + b.height),
      );
      corridorY = maxBot + 22 + laneShift * 0.5;
    }

    const srcExitX = cardsRightOfSrc.length === 0 ? exitX : sx + 14;
    if (cardsRightOfSrc.length === 0 || !targetIsAbove) {
      rawPoints.push({ x: srcExitX, y: sy });
      const midRowDropBlocked =
        targetIsBelow &&
        otherContainers.some(
          (c) =>
            c.y >= srcBottom - 4 &&
            c.y + c.height <= tgtContainer.y + 4 &&
            vertSegmentHitsBox(srcExitX, sy, corridorY, c, 6),
        );
      if (midRowDropBlocked) {
        const srcRowBottom = allContainers
          .filter((c) => c.gridRow === srcContainer.gridRow)
          .reduce((mx, c) => Math.max(mx, c.y + c.height), srcBottom);
        const srcRowAlleyY = srcRowBottom + 22 + laneShift * 0.5;
        const goRight = srcExitX >= (minCanvasLeft + maxCanvasRight) / 2;
        const sideX = goRight
          ? maxCanvasRight + 24 + laneShift * 0.5
          : minCanvasLeft - 24 + laneShift * 0.5;
        rawPoints.push({ x: srcExitX, y: srcRowAlleyY });
        rawPoints.push({ x: sideX, y: srcRowAlleyY });
        rawPoints.push({ x: sideX, y: corridorY });
      } else {
        rawPoints.push({ x: srcExitX, y: corridorY });
      }
    } else {
      const localOutX = sx + 14;
      rawPoints.push({ x: localOutX, y: sy });
      rawPoints.push({ x: localOutX, y: srcBottomGutter });
      rawPoints.push({ x: exitX, y: srcBottomGutter });
      rawPoints.push({ x: exitX, y: corridorY });
    }

    const tgtEntryX = cardsLeftOfTgt.length === 0 ? entryX : tx - 14;
    if (cardsLeftOfTgt.length === 0 || !targetIsBelow) {
      const midRowRiseBlocked =
        targetIsAbove &&
        otherContainers.some(
          (c) =>
            c.y >= tgtBottom - 4 &&
            c.y + c.height <= srcContainer.y + 4 &&
            vertSegmentHitsBox(tgtEntryX, corridorY, ty, c, 6),
        );
      if (midRowRiseBlocked) {
        const tgtRowBottom = allContainers
          .filter((c) => c.gridRow === tgtContainer.gridRow)
          .reduce((mx, c) => Math.max(mx, c.y + c.height), tgtBottom);
        const tgtRowAlleyY = tgtRowBottom + 22 + laneShift * 0.5;
        const goRight = tgtEntryX >= (minCanvasLeft + maxCanvasRight) / 2;
        const sideX = goRight
          ? maxCanvasRight + 24 + laneShift * 0.5
          : minCanvasLeft - 24 + laneShift * 0.5;
        rawPoints.push({ x: sideX, y: corridorY });
        rawPoints.push({ x: sideX, y: tgtRowAlleyY });
        rawPoints.push({ x: tgtEntryX, y: tgtRowAlleyY });
      } else {
        rawPoints.push({ x: tgtEntryX, y: corridorY });
      }
      rawPoints.push({ x: tgtEntryX, y: ty });
      rawPoints.push({ x: tx, y: ty });
    } else {
      const localInX = tx - 14;
      const distLeft = Math.abs(localInX - (tgtLeft - 20));
      const distRight = Math.abs(localInX - (tgtContainer.x + tgtContainer.width + 20));
      const wrapSideX =
        distLeft <= distRight
          ? tgtLeft - 20 + laneShift * 0.4
          : tgtContainer.x + tgtContainer.width + 20 + laneShift * 0.4;

      rawPoints.push({ x: wrapSideX, y: corridorY });
      rawPoints.push({ x: wrapSideX, y: tgtBottomGutter });
      rawPoints.push({ x: localInX, y: tgtBottomGutter });
      rawPoints.push({ x: localInX, y: ty });
      rawPoints.push({ x: tx, y: ty });
    }
  }

  const points = simplifyPolyline(rawPoints);
  const { labelX, labelY } = pickClearLabelPosition(points, labelObstacles, labelSize);
  return { points, labelX, labelY };
}

type ContainerFace = 'top' | 'right' | 'bottom' | 'left';

interface BundlePortAssignment {
  edgeId: string;
  src: LayoutContainerRect;
  tgt: LayoutContainerRect;
  exitFace: ContainerFace;
  entryFace: ContainerFace;
}

function chooseBundleFaces(
  src: LayoutContainerRect,
  tgt: LayoutContainerRect,
  maxRow: number,
): { exitFace: ContainerFace; entryFace: ContainerFace } {
  if (src.gridRow === tgt.gridRow) {
    const colDiff = tgt.gridCol - src.gridCol;
    if (colDiff === 1) return { exitFace: 'right', entryFace: 'left' };
    if (colDiff === -1) return { exitFace: 'left', entryFace: 'right' };
    const archFace: ContainerFace = src.gridRow === 0 || src.gridRow < maxRow ? 'top' : 'bottom';
    return { exitFace: archFace, entryFace: archFace };
  }
  if (tgt.gridRow > src.gridRow) {
    return { exitFace: 'bottom', entryFace: 'top' };
  }
  return { exitFace: 'top', entryFace: 'bottom' };
}

function distributeFacePortCoords(
  container: LayoutContainerRect,
  face: ContainerFace,
  count: number,
  index: number,
): RoutePoint {
  const isHorizFace = face === 'top' || face === 'bottom';
  const span = isHorizFace ? container.width : container.height;
  const usable = Math.min(span * 0.66, Math.max(0, (count - 1) * 42));
  const t = count <= 1 ? 0 : (index / (count - 1) - 0.5) * usable;
  if (face === 'top') {
    return { x: Math.round(container.x + container.width / 2 + t), y: container.y };
  }
  if (face === 'bottom') {
    return {
      x: Math.round(container.x + container.width / 2 + t),
      y: container.y + container.height,
    };
  }
  if (face === 'left') {
    return { x: container.x, y: Math.round(container.y + container.height / 2 + t) };
  }
  return {
    x: container.x + container.width,
    y: Math.round(container.y + container.height / 2 + t),
  };
}

function routeAllContainerBundles(
  containers: LayoutContainerRect[],
  clusterEdges: AggregatedClusterEdge[],
  labelSize: LabelSize,
): Map<string, RoutedEdgePath> {
  const routes = new Map<string, RoutedEdgePath>();
  if (containers.length === 0 || clusterEdges.length === 0) return routes;

  const containerById = new Map(containers.map((c) => [c.id, c]));
  const maxRow = Math.max(0, ...containers.map((c) => c.gridRow));
  const allContainerBoxes: BoxRect[] = containers.map((c) => ({
    id: c.id,
    x: c.x,
    y: c.y,
    width: c.width,
    height: c.height,
  }));

  const assignments: BundlePortAssignment[] = [];
  for (const ce of clusterEdges) {
    const src = containerById.get(ce.sourceClusterId);
    const tgt = containerById.get(ce.targetClusterId);
    if (!src || !tgt) continue;
    const { exitFace, entryFace } = chooseBundleFaces(src, tgt, maxRow);
    assignments.push({ edgeId: ce.id, src, tgt, exitFace, entryFace });
  }

  interface PortBucketItem {
    edgeId: string;
    isExit: boolean;
    otherCoord: number;
  }
  interface PortBucket {
    containerId: string;
    face: ContainerFace;
    items: PortBucketItem[];
  }
  const portBuckets = new Map<string, PortBucket>();
  const addBucket = (containerId: string, face: ContainerFace, item: PortBucketItem) => {
    const key = `${containerId}\0${face}`;
    let bucket = portBuckets.get(key);
    if (!bucket) {
      bucket = { containerId, face, items: [] };
      portBuckets.set(key, bucket);
    }
    bucket.items.push(item);
  };

  for (const a of assignments) {
    const srcCx = a.src.x + a.src.width / 2;
    const srcCy = a.src.y + a.src.height / 2;
    const tgtCx = a.tgt.x + a.tgt.width / 2;
    const tgtCy = a.tgt.y + a.tgt.height / 2;
    const exitHoriz = a.exitFace === 'top' || a.exitFace === 'bottom';
    const entryHoriz = a.entryFace === 'top' || a.entryFace === 'bottom';
    addBucket(a.src.id, a.exitFace, {
      edgeId: a.edgeId,
      isExit: true,
      otherCoord: exitHoriz ? tgtCx : tgtCy,
    });
    addBucket(a.tgt.id, a.entryFace, {
      edgeId: a.edgeId,
      isExit: false,
      otherCoord: entryHoriz ? srcCx : srcCy,
    });
  }

  const startPorts = new Map<string, RoutePoint>();
  const endPorts = new Map<string, RoutePoint>();
  for (const { containerId, face, items } of portBuckets.values()) {
    const container = containerById.get(containerId);
    if (!container) continue;
    items.sort((u, v) => u.otherCoord - v.otherCoord || u.edgeId.localeCompare(v.edgeId));
    items.forEach((item, idx) => {
      const pt = distributeFacePortCoords(container, face, items.length, idx);
      if (item.isExit) startPorts.set(item.edgeId, pt);
      else endPorts.set(item.edgeId, pt);
    });
  }

  const rowBounds = new Map<number, { top: number; bottom: number }>();
  for (const c of containers) {
    const cur = rowBounds.get(c.gridRow);
    const bot = c.y + c.height;
    if (!cur) rowBounds.set(c.gridRow, { top: c.y, bottom: bot });
    else {
      cur.top = Math.min(cur.top, c.y);
      cur.bottom = Math.max(cur.bottom, bot);
    }
  }

  const alleyEdges = new Map<string, BundlePortAssignment[]>();
  const topArchEdges: BundlePortAssignment[] = [];
  const botArchEdges: BundlePortAssignment[] = [];

  for (const a of assignments) {
    if (a.exitFace === 'top' && a.entryFace === 'top') {
      topArchEdges.push(a);
    } else if (a.exitFace === 'bottom' && a.entryFace === 'bottom') {
      botArchEdges.push(a);
    } else if (
      (a.exitFace === 'bottom' && a.entryFace === 'top') ||
      (a.exitFace === 'top' && a.entryFace === 'bottom')
    ) {
      const upperRow = Math.min(a.src.gridRow, a.tgt.gridRow);
      const lowerRow = Math.max(a.src.gridRow, a.tgt.gridRow);
      if (lowerRow - upperRow === 1) {
        const pStart = startPorts.get(a.edgeId)!;
        const pEnd = endPorts.get(a.edgeId)!;
        if (Math.abs(pStart.x - pEnd.x) > 4) {
          const alleyKey = `${upperRow}-${lowerRow}`;
          const list = alleyEdges.get(alleyKey) ?? [];
          list.push(a);
          alleyEdges.set(alleyKey, list);
        }
      }
    }
  }

  const alleyLaneY = new Map<string, number>();
  for (const [alleyKey, list] of alleyEdges.entries()) {
    const [upperRow, lowerRow] = alleyKey.split('-').map(Number);
    const upperBot = rowBounds.get(upperRow)?.bottom ?? 0;
    const lowerTop = rowBounds.get(lowerRow)?.top ?? upperBot + 80;
    const margin = Math.min(24, Math.max(14, (lowerTop - upperBot) * 0.22));
    const usableH = Math.max(12, lowerTop - upperBot - margin * 2);
    list.sort((u, v) => {
      const ux = (startPorts.get(u.edgeId)!.x + endPorts.get(u.edgeId)!.x) / 2;
      const vx = (startPorts.get(v.edgeId)!.x + endPorts.get(v.edgeId)!.x) / 2;
      return ux - vx || u.edgeId.localeCompare(v.edgeId);
    });
    list.forEach((a, idx) => {
      const frac = list.length === 1 ? 0.5 : idx / (list.length - 1);
      alleyLaneY.set(a.edgeId, Math.round(upperBot + margin + frac * usableH));
    });
  }

  const minTop = Math.min(...containers.map((c) => c.y));
  const maxBot = Math.max(...containers.map((c) => c.y + c.height));
  const minLeft = Math.min(...containers.map((c) => c.x));
  const maxRight = Math.max(...containers.map((c) => c.x + c.width));

  topArchEdges.sort((u, v) => {
    const spanU = Math.abs(u.tgt.gridCol - u.src.gridCol);
    const spanV = Math.abs(v.tgt.gridCol - v.src.gridCol);
    return spanU - spanV || u.edgeId.localeCompare(v.edgeId);
  });
  botArchEdges.sort((u, v) => {
    const spanU = Math.abs(u.tgt.gridCol - u.src.gridCol);
    const spanV = Math.abs(v.tgt.gridCol - v.src.gridCol);
    return spanU - spanV || u.edgeId.localeCompare(v.edgeId);
  });

  let outerSideLane = 0;

  for (const a of assignments) {
    const pStart = startPorts.get(a.edgeId)!;
    const pEnd = endPorts.get(a.edgeId)!;
    let rawPts: RoutePoint[];

    if (
      (a.exitFace === 'right' && a.entryFace === 'left') ||
      (a.exitFace === 'left' && a.entryFace === 'right')
    ) {
      if (Math.abs(pStart.y - pEnd.y) <= 2) {
        rawPts = [pStart, pEnd];
      } else {
        const midX = Math.round((pStart.x + pEnd.x) / 2);
        rawPts = [pStart, { x: midX, y: pStart.y }, { x: midX, y: pEnd.y }, pEnd];
      }
    } else if (a.exitFace === 'top' && a.entryFace === 'top') {
      const idx = Math.max(0, topArchEdges.indexOf(a));
      const archY = Math.round(minTop - 34 - idx * 24);
      rawPts = [pStart, { x: pStart.x, y: archY }, { x: pEnd.x, y: archY }, pEnd];
    } else if (a.exitFace === 'bottom' && a.entryFace === 'bottom') {
      const idx = Math.max(0, botArchEdges.indexOf(a));
      const archY = Math.round(maxBot + 34 + idx * 24);
      rawPts = [pStart, { x: pStart.x, y: archY }, { x: pEnd.x, y: archY }, pEnd];
    } else {
      const rowDiff = Math.abs(a.tgt.gridRow - a.src.gridRow);
      if (rowDiff === 1) {
        if (Math.abs(pStart.x - pEnd.x) <= 4) {
          const midX = Math.round((pStart.x + pEnd.x) / 2);
          rawPts = [
            { x: midX, y: pStart.y },
            { x: midX, y: pEnd.y },
          ];
        } else {
          const corrY = alleyLaneY.get(a.edgeId) ?? Math.round((pStart.y + pEnd.y) / 2);
          rawPts = [pStart, { x: pStart.x, y: corrY }, { x: pEnd.x, y: corrY }, pEnd];
        }
      } else {
        const goRight = a.src.x + a.src.width / 2 >= (minLeft + maxRight) / 2;
        const sideX = goRight
          ? Math.round(maxRight + 32 + outerSideLane * 18)
          : Math.round(minLeft - 32 - outerSideLane * 18);
        outerSideLane += 1;
        const srcRowB = rowBounds.get(a.src.gridRow);
        const tgtRowB = rowBounds.get(a.tgt.gridRow);
        const exitStepY =
          a.exitFace === 'bottom'
            ? Math.max(pStart.y, srcRowB?.bottom ?? pStart.y) + 20
            : Math.min(pStart.y, srcRowB?.top ?? pStart.y) - 20;
        const entryStepY =
          a.entryFace === 'top'
            ? Math.min(pEnd.y, tgtRowB?.top ?? pEnd.y) - 20
            : Math.max(pEnd.y, tgtRowB?.bottom ?? pEnd.y) + 20;
        rawPts = [
          pStart,
          { x: pStart.x, y: exitStepY },
          { x: sideX, y: exitStepY },
          { x: sideX, y: entryStepY },
          { x: pEnd.x, y: entryStepY },
          pEnd,
        ];
      }
    }

    const points = simplifyPolyline(rawPts);
    const { labelX, labelY } = pickClearLabelPosition(points, allContainerBoxes, labelSize);
    routes.set(a.edgeId, { points, labelX, labelY, fixedEndpoints: true });
  }

  deoverlapEdgeLabels(routes, allContainerBoxes, labelSize);
  return routes;
}

function packRowsOnSpineGrid(
  items: LayoutContainerRect[],
  colGap: number,
  rowGap: number,
  unifyRowHeight = false,
): LayoutContainerRect[] {
  const rows = partitionSpineRows(items);
  const rowWidths = rows.map(
    (r) => r.reduce((acc, c) => acc + c.width, 0) + colGap * Math.max(0, r.length - 1),
  );
  const maxRowW = Math.max(0, ...rowWidths);

  const packed: LayoutContainerRect[] = [];
  let cursorY = 16;
  rows.forEach((row, rIdx) => {
    const rHeight = Math.max(...row.map((c) => c.height));
    let cursorX = 16 + Math.round((maxRowW - rowWidths[rIdx]) / 2);
    row.forEach((c, cIdx) => {
      packed.push({
        ...c,
        x: cursorX,
        y: cursorY,
        height: unifyRowHeight ? rHeight : c.height,
        gridRow: rIdx,
        gridCol: cIdx,
      });
      cursorX += c.width + colGap;
    });
    cursorY += rHeight + rowGap;
  });

  return packed;
}

function estimateOverviewCardHeight(
  summary: ClusterSummary,
  activeClaimIds?: ReadonlySet<string>,
): number {
  const innerW = OVERVIEW_CARD_WIDTH - 32;
  const titleVisualLen = stripLatexToAccessibleText(summary.label).length;
  const titleLines = Math.max(1, Math.ceil(titleVisualLen / Math.max(16, Math.floor(innerW / 10.6))));
  const titleH = titleLines * 22.5 + (MATH_PRESENT_RE.test(summary.label) ? 4 : 0);

  let highlightsH = 0;
  if (summary.highlights.length > 0) {
    highlightsH = 10;
    for (const h of summary.highlights) {
      const vLen = stripLatexToAccessibleText(h.title).length;
      const hLines = Math.min(4, Math.max(1, Math.ceil(vLen / 38)));
      highlightsH += hLines * 18 + (MATH_PRESENT_RE.test(h.title) ? 4 : 0) + 6;
    }
    if (summary.total > summary.highlights.length) {
      highlightsH += 18;
    }
  }

  let activePills = 0;
  if (activeClaimIds && summary.nodeIds.some((nid) => activeClaimIds.has(nid))) activePills++;
  if (summary.priorityCounts.core > 0) activePills++;
  if (summary.counts.accepted > 0) activePills++;
  if (summary.counts.stale > 0) activePills++;
  if (summary.counts.working > 0) activePills++;
  if (summary.counts.refuted > 0) activePills++;
  if (summary.counts.superseded > 0) activePills++;
  const pillRows = activePills >= 3 ? 2 : 1;
  const bottomH = pillRows * 24 + (summary.inLinks + summary.outLinks > 0 ? 18 : 0);

  return Math.min(360, Math.max(168, Math.ceil(28 + 20 + 8 + titleH + highlightsH + 10 + bottomH)));
}

function minContainerWidthForHeader(
  summary: ClusterSummary,
  maxClaimWidth: number,
  mode: ZoomTier,
): number {
  const isCompact = mode === 'meso';
  const baseMin = maxClaimWidth + (isCompact ? 28 : 32);
  const labelVisualLen = stripLatexToAccessibleText(summary.label).length;
  const charPx = isCompact ? 8.6 : 9.4;
  const countText =
    summary.priorityCounts.core > 0
      ? `${summary.total} ${summary.total === 1 ? 'claim' : 'claims'} · ${summary.priorityCounts.core} core`
      : `${summary.total} ${summary.total === 1 ? 'claim' : 'claims'}`;
  const countPx = countText.length * 6.5 + 16;
  const headerChromePx = 98;
  const needed = Math.ceil(headerChromePx + labelVisualLen * charPx + countPx);
  const cap = isCompact ? 460 : 560;
  return Math.max(baseMin, Math.min(cap, needed));
}

function countConnectedComponents(
  nodeIds: readonly string[],
  edges: readonly GraphEdge[],
): number {
  if (nodeIds.length <= 1) return nodeIds.length;
  const adj = new Map<string, string[]>();
  for (const id of nodeIds) adj.set(id, []);
  for (const e of edges) {
    adj.get(e.source)?.push(e.target);
    adj.get(e.target)?.push(e.source);
  }
  const seen = new Set<string>();
  let count = 0;
  for (const id of nodeIds) {
    if (seen.has(id)) continue;
    count += 1;
    const stack = [id];
    seen.add(id);
    while (stack.length > 0) {
      const cur = stack.pop()!;
      for (const nxt of adj.get(cur) ?? []) {
        if (!seen.has(nxt)) {
          seen.add(nxt);
          stack.push(nxt);
        }
      }
    }
  }
  return count;
}

function computeLayoutBounds(
  containers: LayoutContainerRect[],
  claims: LayoutClaimPos[],
  edgeRoutes: Map<string, RoutedEdgePath>,
): LayoutBounds | null {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;

  for (const c of containers) {
    if (c.x < minX) minX = c.x;
    if (c.y < minY) minY = c.y;
    if (c.x + c.width > maxX) maxX = c.x + c.width;
    if (c.y + c.height > maxY) maxY = c.y + c.height;
  }

  for (const cl of claims) {
    if (cl.parentId !== null) continue;
    if (cl.x < minX) minX = cl.x;
    if (cl.y < minY) minY = cl.y;
    if (cl.x + cl.width > maxX) maxX = cl.x + cl.width;
    if (cl.y + cl.height > maxY) maxY = cl.y + cl.height;
  }

  for (const route of edgeRoutes.values()) {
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

function buildSectionsOverviewLayout(
  summaries: ClusterSummary[],
  clusterEdges: AggregatedClusterEdge[],
  nodeToCluster: Map<string, string>,
  filterKey: string,
  activeClaimIds?: ReadonlySet<string>,
): ComputedMapLayout {
  const edgeRoutes = new Map<string, RoutedEdgePath>();
  if (summaries.length < 2) {
    return {
      mode: 'macro',
      filterKey,
      clusterCount: summaries.length,
      showContainers: false,
      containers: [],
      claims: [],
      clusterEdges: [],
      nodeToCluster,
      edgeRoutes,
      bounds: null,
    };
  }

  const rawContainers: LayoutContainerRect[] = summaries.map((summary) => ({
    id: summary.id,
    label: summary.label,
    x: 0,
    y: 0,
    width: OVERVIEW_CARD_WIDTH,
    height: estimateOverviewCardHeight(summary, activeClaimIds),
    gridRow: 0,
    gridCol: 0,
    summary,
    collapsed: true,
  }));

  const containers = packRowsOnSpineGrid(rawContainers, 148, 120, true);
  const bundleLabelSize: LabelSize = { halfW: 54, halfH: 14 };
  const bundleRoutes = routeAllContainerBundles(containers, clusterEdges, bundleLabelSize);

  for (const [id, route] of bundleRoutes.entries()) {
    edgeRoutes.set(id, route);
  }

  return {
    mode: 'macro',
    filterKey,
    clusterCount: summaries.length,
    showContainers: true,
    containers,
    claims: [],
    clusterEdges,
    nodeToCluster,
    edgeRoutes,
    bounds: computeLayoutBounds(containers, [], edgeRoutes),
  };
}

function clusterSummariesEqual(a: ClusterSummary, b: ClusterSummary): boolean {
  if (a === b) return true;
  if (
    a.id !== b.id ||
    a.label !== b.label ||
    a.sectionIndex !== b.sectionIndex ||
    a.total !== b.total ||
    a.minCoreOrder !== b.minCoreOrder ||
    a.inLinks !== b.inLinks ||
    a.outLinks !== b.outLinks ||
    a.counts.accepted !== b.counts.accepted ||
    a.counts.stale !== b.counts.stale ||
    a.counts.refuted !== b.counts.refuted ||
    a.counts.working !== b.counts.working ||
    a.counts.superseded !== b.counts.superseded ||
    a.counts.other !== b.counts.other ||
    a.priorityCounts.core !== b.priorityCounts.core ||
    a.priorityCounts.supporting !== b.priorityCounts.supporting ||
    a.priorityCounts.archived !== b.priorityCounts.archived ||
    a.nodeIds.length !== b.nodeIds.length ||
    a.highlights.length !== b.highlights.length
  ) {
    return false;
  }
  for (let i = 0; i < a.nodeIds.length; i++) {
    if (a.nodeIds[i] !== b.nodeIds[i]) return false;
  }
  for (let i = 0; i < a.highlights.length; i++) {
    const ha = a.highlights[i];
    const hb = b.highlights[i];
    if (
      ha.id !== hb.id ||
      ha.title !== hb.title ||
      ha.priority !== hb.priority ||
      ha.status !== hb.status ||
      Boolean(ha.softStale) !== Boolean(hb.softStale) ||
      ha.coreOrder !== hb.coreOrder
    ) {
      return false;
    }
  }
  return true;
}

async function buildClaimModeLayout(
  mode: 'meso' | 'micro',
  nodes: GraphNode[],
  edges: GraphEdge[],
  summaries: ClusterSummary[],
  clusterEdges: AggregatedClusterEdge[],
  nodeToCluster: Map<string, string>,
  collapsedClusters: ReadonlySet<string>,
  filterKey: string,
  previousLayout?: ComputedMapLayout | null,
): Promise<ComputedMapLayout> {
  const edgeRoutes = new Map<string, RoutedEdgePath>();
  if (nodes.length === 0) {
    return {
      mode,
      filterKey,
      clusterCount: summaries.length,
      showContainers: false,
      containers: [],
      claims: [],
      clusterEdges: [],
      nodeToCluster,
      edgeRoutes,
      bounds: null,
      geometryKey: `${mode}\n${filterKey}\nempty`,
    };
  }

  const isCompact = mode === 'meso';
  const showContainers = summaries.length >= 2;
  const nodeById = new Map(nodes.map((n) => [n.id, n]));
  const headerClearance = showContainers
    ? isCompact
      ? MAP_HEADER_CLEARANCE
      : DETAIL_HEADER_CLEARANCE
    : 16;
  const padSide = isCompact ? 14 : 16;
  const padBot = isCompact ? 14 : 18;
  const minClusterW = isCompact ? MIN_MAP_CLUSTER_WIDTH : MIN_DETAIL_CLUSTER_WIDTH;
  const minClusterH = isCompact ? MIN_MAP_CLUSTER_HEIGHT : MIN_DETAIL_CLUSTER_HEIGHT;
  const defaultCardW = isCompact ? COMPACT_CARD_WIDTH : DETAILED_CARD_WIDTH;
  const defaultSlotH = isCompact ? 84 + COMPACT_SLOT_BUFFER_PX : CLAIM_CARD_DEFAULT_SLOT_HEIGHT;
  const sortedEdges = [...edges].sort((a, b) => a.id.localeCompare(b.id));

  const figureSlideOwners = isCompact ? null : selectUniqueFigureSlideNodeIds(nodes);
  const nodeSizeById = new Map<string, CardLayoutSize>();
  for (const n of nodes) {
    nodeSizeById.set(
      n.id,
      isCompact
        ? estimateCompactCardSize(n)
        : estimateDetailedCardSize(n, figureSlideOwners?.has(n.id) ?? false),
    );
  }

  const minHeaderWByCluster = new Map<string, number>();
  const summaryKeyParts: string[] = [];
  for (const summary of summaries) {
    let maxClaimWidth = defaultCardW;
    for (const nid of summary.nodeIds) {
      const w = nodeSizeById.get(nid)?.width ?? defaultCardW;
      if (w > maxClaimWidth) maxClaimWidth = w;
    }
    const minHeaderW = showContainers
      ? minContainerWidthForHeader(summary, maxClaimWidth, mode)
      : 0;
    minHeaderWByCluster.set(summary.id, minHeaderW);
    const sortedMemberIds = [...summary.nodeIds].sort().join(',');
    summaryKeyParts.push(
      `${summary.id}\t${summary.label}\t${summary.sectionIndex}\t${minHeaderW}\t${sortedMemberIds}`,
    );
  }

  const claimKeyParts = [...nodes]
    .sort((a, b) => a.id.localeCompare(b.id))
    .map((n) => {
      const sz = nodeSizeById.get(n.id);
      const cid = nodeToCluster.get(n.id) ?? '';
      return `${n.id}\t${cid}\t${sz?.width ?? defaultCardW}\t${sz?.cardHeight ?? 0}\t${sz?.slotHeight ?? defaultSlotH}\t${sz?.figureHeight ?? 0}\t${sz?.hasFigure ? 1 : 0}\t${sz?.slideKind ?? ''}`;
    });

  const edgeKeyParts: string[] = [];
  for (const e of sortedEdges) {
    if (e.source === e.target || !nodeById.has(e.source) || !nodeById.has(e.target)) continue;
    edgeKeyParts.push(`${e.id}\t${e.source}\t${e.target}\t${e.kind}`);
  }

  const geometryKey = [
    mode,
    filterKey,
    showContainers ? '1' : '0',
    Array.from(collapsedClusters).sort().join(','),
    summaryKeyParts.join(';'),
    claimKeyParts.join(';'),
    edgeKeyParts.join(';'),
  ].join('\n');

  if (previousLayout && previousLayout.geometryKey === geometryKey) {
    const summaryById = new Map(summaries.map((s) => [s.id, s]));
    let anyContainerChanged = false;
    const updatedContainers = previousLayout.containers.map((c) => {
      const nextSummary = summaryById.get(c.id) ?? c.summary;
      if (clusterSummariesEqual(c.summary, nextSummary)) {
        return c;
      }
      anyContainerChanged = true;
      return { ...c, summary: nextSummary };
    });
    return {
      ...previousLayout,
      containers: anyContainerChanged ? updatedContainers : previousLayout.containers,
      clusterEdges,
    };
  }

  const intraLayouts = new Map<
    string,
    {
      width: number;
      height: number;
      centerDx: number;
      centerDy: number;
      claims: Array<{ id: string; x: number; y: number }>;
      intraEdgeSections: Map<string, ElkEdgeSection>;
      excludedIntraEdges: GraphEdge[];
    }
  >();

  for (const summary of summaries) {
    if (showContainers && collapsedClusters.has(summary.id)) continue;
    const memberSet = new Set(summary.nodeIds);
    const intraEdges = sortedEdges.filter(
      (e) =>
        e.source !== e.target &&
        memberSet.has(e.source) &&
        memberSet.has(e.target),
    );
    const { layoutEdges: acyclicIntraEdges, excludedEdges: excludedIntraEdges } =
      selectAcyclicLayoutEdges(intraEdges, nodeById);
    const maxClaimWidth = Math.max(
      defaultCardW,
      ...summary.nodeIds.map((nid) => nodeSizeById.get(nid)?.width ?? defaultCardW),
    );
    const maxClaimSlotH = Math.max(
      defaultSlotH,
      ...summary.nodeIds.map((nid) => nodeSizeById.get(nid)?.slotHeight ?? defaultSlotH),
    );
    const minHeaderW = minHeaderWByCluster.get(summary.id) ?? 0;

    if (acyclicIntraEdges.length === 0 && summary.nodeIds.length >= 3) {
      const cols = summary.nodeIds.length >= 7 ? 3 : 2;
      const gapX = isCompact ? 18 : 24;
      const gapY = isCompact ? 6 : 10;
      const rows: string[][] = [];
      for (let i = 0; i < summary.nodeIds.length; i += cols) {
        rows.push(summary.nodeIds.slice(i, i + cols));
      }

      const colWidths: number[] = Array.from({ length: cols }, (_, cIdx) =>
        Math.max(
          defaultCardW,
          ...rows.map((row) =>
            row[cIdx] ? (nodeSizeById.get(row[cIdx])?.width ?? defaultCardW) : 0,
          ),
        ),
      );
      const rowSlotHeights = rows.map((row) =>
        Math.max(...row.map((nid) => nodeSizeById.get(nid)?.slotHeight ?? defaultSlotH)),
      );
      const contentW =
        colWidths.reduce((acc, w) => acc + w, 0) + gapX * Math.max(0, cols - 1);
      const gridH =
        rowSlotHeights.reduce((acc, h) => acc + h, 0) + gapY * Math.max(0, rows.length - 1);
      const naturalW = padSide + contentW + padSide;
      const naturalH = headerClearance + gridH + padBot;
      const finalW = showContainers ? Math.max(naturalW, minHeaderW, minClusterW) : naturalW;
      const finalH = showContainers ? Math.max(naturalH, minClusterH) : naturalH;
      const centerDx = Math.round((finalW - naturalW) / 2);
      const centerDy = Math.round((finalH - naturalH) / 2);

      const childPositions: Array<{ id: string; x: number; y: number }> = [];
      let cursorY = headerClearance + centerDy;
      rows.forEach((row, rIdx) => {
        if (row.length === cols) {
          let colX = padSide + centerDx;
          row.forEach((nid, cIdx) => {
            const w = nodeSizeById.get(nid)?.width ?? defaultCardW;
            const colW = colWidths[cIdx];
            childPositions.push({
              id: nid,
              x: colX + Math.round((colW - w) / 2),
              y: cursorY,
            });
            colX += colW + gapX;
          });
        } else {
          const rowW =
            row.reduce((acc, nid) => acc + (nodeSizeById.get(nid)?.width ?? defaultCardW), 0) +
            gapX * Math.max(0, row.length - 1);
          let cursorX = padSide + centerDx + Math.round((contentW - rowW) / 2);
          for (const nid of row) {
            const w = nodeSizeById.get(nid)?.width ?? defaultCardW;
            childPositions.push({
              id: nid,
              x: cursorX,
              y: cursorY,
            });
            cursorX += w + gapX;
          }
        }
        cursorY += rowSlotHeights[rIdx] + gapY;
      });

      intraLayouts.set(summary.id, {
        width: finalW,
        height: finalH,
        centerDx,
        centerDy,
        claims: childPositions,
        intraEdgeSections: new Map(),
        excludedIntraEdges,
      });
      continue;
    }

    const componentCount = countConnectedComponents(summary.nodeIds, acyclicIntraEdges);
    const layoutOptions: Record<string, string> = {
      'elk.algorithm': 'layered',
      'elk.direction': 'RIGHT',
      'elk.edgeRouting': 'ORTHOGONAL',
      'elk.separateConnectedComponents': componentCount > 1 ? 'true' : 'false',
      'elk.padding': `[top=${headerClearance},left=${padSide},bottom=${padBot},right=${padSide}]`,
      'elk.spacing.nodeNode': isCompact ? '14' : '20',
      'elk.layered.spacing.nodeNodeBetweenLayers': isCompact ? '38' : '56',
      'elk.spacing.edgeNode': isCompact ? '14' : '16',
      'elk.layered.spacing.edgeNodeBetweenLayers': isCompact ? '16' : '22',
      'elk.layered.considerModelOrder.strategy': 'NODES_AND_EDGES',
      'elk.layered.crossingMinimization.strategy': 'LAYER_SWEEP',
      'elk.layered.nodePlacement.strategy': 'NETWORK_SIMPLEX',
      'elk.layered.cycleBreaking.strategy': 'DEPTH_FIRST',
    };
    if (componentCount > 1) {
      layoutOptions['elk.aspectRatio'] = isCompact ? '1.35' : '1.65';
      layoutOptions['elk.spacing.componentComponent'] = isCompact ? '18' : '26';
    }

    const clusterElk: ElkNode = {
      id: summary.id,
      layoutOptions,
      children: summary.nodeIds.map((nid) => {
        const sz = nodeSizeById.get(nid);
        return {
          id: nid,
          width: sz?.width ?? defaultCardW,
          height: sz?.slotHeight ?? defaultSlotH,
        };
      }),
      edges: acyclicIntraEdges.map((e) => {
        const { flowSource, flowTarget } = orientEdgeForFlow(e);
        return {
          id: e.id,
          sources: [flowSource],
          targets: [flowTarget],
        };
      }),
    };

    const laidCluster = await elk.layout(clusterElk);
    const naturalW = Math.max(
      maxClaimWidth + padSide * 2,
      Math.round(laidCluster.width ?? maxClaimWidth + padSide * 2),
    );
    const naturalH = Math.max(
      maxClaimSlotH + headerClearance + padBot,
      Math.round(laidCluster.height ?? maxClaimSlotH + headerClearance + padBot),
    );
    const finalW = showContainers ? Math.max(naturalW, minHeaderW, minClusterW) : naturalW;
    const finalH = showContainers ? Math.max(naturalH, minClusterH) : naturalH;
    const centerDx = Math.round((finalW - naturalW) / 2);
    const centerDy = Math.round((finalH - naturalH) / 2);

    const childPositions: Array<{ id: string; x: number; y: number }> = [];
    for (const ch of laidCluster.children ?? []) {
      childPositions.push({
        id: ch.id,
        x: Math.round(ch.x ?? padSide) + centerDx,
        y: Math.round(ch.y ?? headerClearance) + centerDy,
      });
    }

    const sectionMap = new Map<string, ElkEdgeSection>();
    for (const le of laidCluster.edges ?? []) {
      const ext = le as ElkExtendedEdge;
      if (ext.sections?.[0]) {
        sectionMap.set(ext.id, ext.sections[0]);
      }
    }

    intraLayouts.set(summary.id, {
      width: finalW,
      height: finalH,
      centerDx,
      centerDy,
      claims: childPositions,
      intraEdgeSections: sectionMap,
      excludedIntraEdges,
    });
  }

  // Single-cluster mode: omit outer TopicContainerNode frame and place claims directly on canvas.
  if (!showContainers) {
    const singleSummary = summaries[0];
    const intra = singleSummary ? intraLayouts.get(singleSummary.id) : undefined;
    const claims: LayoutClaimPos[] = [];
    const absClaimBoxById = new Map<string, BoxRect>();
    const claimLabelSize: LabelSize = { halfW: 42, halfH: 13 };
    const claimEdgeRoutes = new Map<string, RoutedEdgePath>();

    if (intra) {
      for (const pos of intra.claims) {
        const sz: CardLayoutSize = nodeSizeById.get(pos.id) ?? {
          width: defaultCardW,
          cardHeight: isCompact ? 84 : CLAIM_CARD_DEFAULT_HEIGHT,
          slotHeight: defaultSlotH,
          figureHeight: 0,
          hasFigure: false,
          slideKind: 'statement',
        };
        claims.push({
          id: pos.id,
          parentId: null,
          x: pos.x,
          y: pos.y,
          width: sz.width,
          height: sz.cardHeight,
          figureHeight: sz.figureHeight,
          hasFigure: sz.hasFigure,
          slideKind: sz.slideKind,
        });
        absClaimBoxById.set(pos.id, {
          id: pos.id,
          x: pos.x,
          y: pos.y,
          width: sz.width,
          height: sz.cardHeight,
        });
      }

      const allCardBoxes = Array.from(absClaimBoxById.values());
      for (const [edgeId, sec] of intra.intraEdgeSections.entries()) {
        const route = sectionToRoute(
          sec,
          intra.centerDx,
          intra.centerDy,
          allCardBoxes,
          claimLabelSize,
          true,
        );
        if (route) {
          claimEdgeRoutes.set(edgeId, route);
        }
      }

      const bottomY = allCardBoxes.reduce((mx, b) => Math.max(mx, b.y + b.height), intra.height);
      intra.excludedIntraEdges.forEach((e, backIdx) => {
        const { flowSource, flowTarget } = orientEdgeForFlow(e);
        const srcBox = absClaimBoxById.get(flowSource);
        const tgtBox = absClaimBoxById.get(flowTarget);
        if (!srcBox || !tgtBox) return;
        const sx = srcBox.x + srcBox.width;
        const sy = srcBox.y + srcBox.height / 2;
        const tx = tgtBox.x;
        const ty = tgtBox.y + tgtBox.height / 2;
        const gutterY = bottomY + 18 + backIdx * 14;
        const outX = sx + 16;
        const inX = tx - 16;
        const points = simplifyPolyline([
          { x: sx, y: sy },
          { x: outX, y: sy },
          { x: outX, y: gutterY },
          { x: inX, y: gutterY },
          { x: inX, y: ty },
          { x: tx, y: ty },
        ]);
        const { labelX, labelY } = pickClearLabelPosition(points, allCardBoxes, claimLabelSize);
        claimEdgeRoutes.set(e.id, { points, labelX, labelY });
      });

      deoverlapEdgeLabels(claimEdgeRoutes, allCardBoxes, claimLabelSize);
      for (const [id, route] of claimEdgeRoutes.entries()) {
        edgeRoutes.set(id, route);
      }
    }

    return {
      mode,
      filterKey,
      clusterCount: summaries.length,
      showContainers: false,
      containers: [],
      claims,
      clusterEdges: [],
      nodeToCluster,
      edgeRoutes,
      bounds: computeLayoutBounds([], claims, edgeRoutes),
      geometryKey,
    };
  }

  const rawContainers: LayoutContainerRect[] = summaries.map((summary) => {
    const collapsed = collapsedClusters.has(summary.id);
    const intra = intraLayouts.get(summary.id);
    return {
      id: summary.id,
      label: summary.label,
      x: 0,
      y: 0,
      width: collapsed ? TOPIC_COLLAPSED_WIDTH : (intra?.width ?? minClusterW),
      height: collapsed ? TOPIC_COLLAPSED_HEIGHT : (intra?.height ?? minClusterH),
      gridRow: 0,
      gridCol: 0,
      summary,
      collapsed,
    };
  });

  const containers = packRowsOnSpineGrid(
    rawContainers,
    isCompact ? 96 : 108,
    isCompact ? 88 : 88,
    false,
  );
  const containerById = new Map(containers.map((c) => [c.id, c]));

  const claims: LayoutClaimPos[] = [];
  const absClaimBoxById = new Map<string, BoxRect>();

  for (const c of containers) {
    if (c.collapsed) continue;
    const intra = intraLayouts.get(c.id);
    if (!intra) continue;

    for (const pos of intra.claims) {
      const sz: CardLayoutSize = nodeSizeById.get(pos.id) ?? {
        width: defaultCardW,
        cardHeight: isCompact ? 84 : CLAIM_CARD_DEFAULT_HEIGHT,
        slotHeight: defaultSlotH,
        figureHeight: 0,
        hasFigure: false,
        slideKind: 'statement',
      };

      claims.push({
        id: pos.id,
        parentId: c.id,
        x: pos.x,
        y: pos.y,
        width: sz.width,
        height: sz.cardHeight,
        figureHeight: sz.figureHeight,
        hasFigure: sz.hasFigure,
        slideKind: sz.slideKind,
      });

      absClaimBoxById.set(pos.id, {
        id: pos.id,
        x: c.x + pos.x,
        y: c.y + pos.y,
        width: sz.width,
        height: sz.cardHeight,
      });
    }
  }

  const allCardBoxes = Array.from(absClaimBoxById.values());
  const headerObstacles: BoxRect[] = containers.map((c) => ({
    id: `${c.id}:header`,
    x: c.x,
    y: c.y,
    width: c.width,
    height: headerClearance,
  }));

  const claimLabelSize: LabelSize = { halfW: 42, halfH: 13 };
  const bundleLabelSize: LabelSize = { halfW: 54, halfH: 14 };
  const claimEdgeRoutes = new Map<string, RoutedEdgePath>();

  for (const c of containers) {
    if (c.collapsed) continue;
    const intra = intraLayouts.get(c.id);
    if (!intra) continue;
    const clusterCards = allCardBoxes.filter((b) => nodeToCluster.get(b.id) === c.id);
    const clusterObstacles = [...clusterCards, ...headerObstacles];
    for (const [edgeId, sec] of intra.intraEdgeSections.entries()) {
      const route = sectionToRoute(
        sec,
        c.x + intra.centerDx,
        c.y + intra.centerDy,
        clusterObstacles,
        claimLabelSize,
        true,
      );
      if (route) {
        claimEdgeRoutes.set(edgeId, route);
      }
    }
    const clusterBottomY = clusterCards.reduce(
      (maxY, b) => Math.max(maxY, b.y + b.height),
      c.y + c.height,
    );
    intra.excludedIntraEdges.forEach((e, backIdx) => {
      const { flowSource, flowTarget } = orientEdgeForFlow(e);
      const srcBox = absClaimBoxById.get(flowSource);
      const tgtBox = absClaimBoxById.get(flowTarget);
      if (!srcBox || !tgtBox) return;
      const sx = srcBox.x + srcBox.width;
      const sy = srcBox.y + srcBox.height / 2;
      const tx = tgtBox.x;
      const ty = tgtBox.y + tgtBox.height / 2;
      const gutterY = clusterBottomY + 18 + backIdx * 14;
      const outX = sx + 16;
      const inX = tx - 16;
      const points = simplifyPolyline([
        { x: sx, y: sy },
        { x: outX, y: sy },
        { x: outX, y: gutterY },
        { x: inX, y: gutterY },
        { x: inX, y: ty },
        { x: tx, y: ty },
      ]);
      const { labelX, labelY } = pickClearLabelPosition(points, clusterObstacles, claimLabelSize);
      claimEdgeRoutes.set(e.id, { points, labelX, labelY });
    });
  }

  let crossLaneIdx = 0;
  for (const e of sortedEdges) {
    if (!nodeById.has(e.source) || !nodeById.has(e.target) || e.source === e.target) continue;
    const { flowSource, flowTarget } = orientEdgeForFlow(e);
    const scId = nodeToCluster.get(flowSource);
    const tcId = nodeToCluster.get(flowTarget);
    if (!scId || !tcId || scId === tcId) continue;

    const srcContainer = containerById.get(scId);
    const tgtContainer = containerById.get(tcId);
    if (!srcContainer || !tgtContainer) continue;

    const srcBox = srcContainer.collapsed
      ? {
          id: srcContainer.id,
          x: srcContainer.x,
          y: srcContainer.y,
          width: srcContainer.width,
          height: srcContainer.height,
        }
      : absClaimBoxById.get(flowSource);
    const tgtBox = tgtContainer.collapsed
      ? {
          id: tgtContainer.id,
          x: tgtContainer.x,
          y: tgtContainer.y,
          width: tgtContainer.width,
          height: tgtContainer.height,
        }
      : absClaimBoxById.get(flowTarget);
    if (!srcBox || !tgtBox) continue;

    const route = routeCrossClusterEdge({
      sx: srcBox.x + srcBox.width,
      sy: srcBox.y + srcBox.height / 2,
      tx: tgtBox.x,
      ty: tgtBox.y + tgtBox.height / 2,
      srcContainer,
      tgtContainer,
      allContainers: containers,
      allCardBoxes,
      headerObstacles,
      srcNodeId: srcBox.id,
      tgtNodeId: tgtBox.id,
      laneIndex: crossLaneIdx++,
      labelSize: claimLabelSize,
    });
    claimEdgeRoutes.set(e.id, route);
  }

  const bundleRoutes = routeAllContainerBundles(containers, clusterEdges, bundleLabelSize);
  deoverlapEdgeLabels(claimEdgeRoutes, [...allCardBoxes, ...headerObstacles], claimLabelSize);

  for (const [id, route] of bundleRoutes.entries()) {
    edgeRoutes.set(id, route);
  }
  for (const [id, route] of claimEdgeRoutes.entries()) {
    edgeRoutes.set(id, route);
  }

  return {
    mode,
    filterKey,
    clusterCount: summaries.length,
    showContainers: true,
    containers,
    claims,
    clusterEdges,
    nodeToCluster,
    edgeRoutes,
    bounds: computeLayoutBounds(containers, claims, edgeRoutes),
    geometryKey,
  };
}

/**
 * Compute deterministic ELK layouts for Macro (section overview), Meso (compact claims),
 * and Micro (full slide cards) sharing one forward-causal DAG-derived section ordering.
 */
export async function computeAllModeLayouts(
  nodes: GraphNode[],
  edges: GraphEdge[],
  options: {
    collapsedClusters: ReadonlySet<string>;
    filterKey?: string;
    activeClaimIds?: ReadonlySet<string>;
    coreOrderById?: ReadonlyMap<string, number>;
    previousLayouts?: Record<ZoomTier, ComputedMapLayout> | null;
  },
): Promise<Record<ZoomTier, ComputedMapLayout>> {
  const filterKey = options.filterKey ?? 'all|all';
  const nodeById = new Map(nodes.map((n) => [n.id, n]));
  const coreOrder = options.coreOrderById ?? computeDerivedCoreOrder(nodes, edges);
  const { summaries: rawSummaries, nodeToCluster } = buildClusterSummaries(nodes, coreOrder);
  const clusterEdges = buildAggregatedClusterEdges(edges, nodeToCluster, nodeById);
  const withLinks = attachLinkCounts(rawSummaries, clusterEdges);
  const summaries = orderClusterSummariesByCausalFlow(withLinks, clusterEdges);

  const macro = buildSectionsOverviewLayout(
    summaries,
    clusterEdges,
    nodeToCluster,
    filterKey,
    options.activeClaimIds,
  );
  const meso = await buildClaimModeLayout(
    'meso',
    nodes,
    edges,
    summaries,
    clusterEdges,
    nodeToCluster,
    options.collapsedClusters,
    filterKey,
    options.previousLayouts?.meso ?? null,
  );
  const micro = await buildClaimModeLayout(
    'micro',
    nodes,
    edges,
    summaries,
    clusterEdges,
    nodeToCluster,
    options.collapsedClusters,
    filterKey,
    options.previousLayouts?.micro ?? null,
  );

  return { macro, meso, micro };
}
