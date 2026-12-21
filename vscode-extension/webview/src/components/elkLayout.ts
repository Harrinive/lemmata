import ELK, { type ElkEdgeSection, type ElkExtendedEdge, type ElkNode } from 'elkjs/lib/elk.bundled.js';

import { normalizeClaimPriority } from '../physicsFormat';
import type { ClaimPriority, GraphEdge, GraphNode, ZoomTier } from '../types';
import { stripLatexToAccessibleText } from './MathText';

export const CLAIM_CARD_WIDTH = 248;
export const CLAIM_CARD_MESO_HEIGHT = 86;
export const CLAIM_CARD_SLOT_HEIGHT = 98;
export const CLAIM_CARD_MICRO_WIDTH = 396;
export const CLAIM_CARD_MICRO_HEIGHT = 152;
export const CLAIM_CARD_MICRO_SLOT_HEIGHT = 174;
export const TOPIC_MACRO_WIDTH = 620;
export const TOPIC_MACRO_HEIGHT = 136;
export const TOPIC_MACRO_TALL_HEIGHT = 184;
export const TOPIC_MACRO_EXTRA_TALL_HEIGHT = 230;
export const TOPIC_COLLAPSED_WIDTH = 340;
export const TOPIC_COLLAPSED_HEIGHT = 112;
export const CONTAINER_HEADER_CLEARANCE = 50;
export const CONTAINER_HEADER_CLEARANCE_MICRO = 58;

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
}

export interface ClusterSummary {
  id: string;
  label: string;
  nodeIds: string[];
  total: number;
  counts: {
    verified: number;
    stale: number;
    refuted: number;
    proposed: number;
    superseded: number;
    other: number;
  };
  priorityCounts: {
    core: number;
    supporting: number;
    exploratory: number;
    archived: number;
  };
  minCoreSpineOrder: number | null;
}

export interface LayoutContainerRect {
  id: string;
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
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
}

export interface AggregatedClusterEdge {
  id: string;
  sourceClusterId: string;
  targetClusterId: string;
  count: number;
  kinds: string[];
}

export interface ComputedMapLayout {
  mode: ZoomTier;
  filterKey: string;
  containers: LayoutContainerRect[];
  claims: LayoutClaimPos[];
  clusterEdges: AggregatedClusterEdge[];
  nodeToCluster: Map<string, string>;
  edgeRoutes: Map<string, RoutedEdgePath>;
}

interface BoxRect {
  id: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

const PRIORITY_SORT_ORDER: Record<ClaimPriority, number> = {
  core: 0,
  supporting: 1,
  exploratory: 2,
  archived: 3,
};

const STATUS_SORT_ORDER: Record<string, number> = {
  verified: 0,
  stale: 1,
  proposed: 2,
  refuted: 3,
  superseded: 4,
  quarantined: 5,
};

function spineRankOf(n: GraphNode): number {
  return typeof n.spine_order === 'number' && Number.isFinite(n.spine_order)
    ? n.spine_order
    : Number.POSITIVE_INFINITY;
}

function compareSummarySpineOrder(a: ClusterSummary, b: ClusterSummary): number {
  const aTier = a.minCoreSpineOrder !== null ? 0 : a.priorityCounts.core > 0 ? 1 : 2;
  const bTier = b.minCoreSpineOrder !== null ? 0 : b.priorityCounts.core > 0 ? 1 : 2;
  if (aTier !== bTier) return aTier - bTier;
  if (a.minCoreSpineOrder !== null && b.minCoreSpineOrder !== null && a.minCoreSpineOrder !== b.minCoreSpineOrder) {
    return a.minCoreSpineOrder - b.minCoreSpineOrder;
  }
  return a.label.toLowerCase().localeCompare(b.label.toLowerCase());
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

export function buildClusterSummaries(nodes: GraphNode[]): {
  summaries: ClusterSummary[];
  nodeToCluster: Map<string, string>;
} {
  const byCluster = new Map<string, { label: string; nodes: GraphNode[] }>();
  const nodeToCluster = new Map<string, string>();

  const sortedNodes = [...nodes].sort((a, b) => {
    const ca = getNodeClusterLabel(a).toLowerCase();
    const cb = getNodeClusterLabel(b).toLowerCase();
    if (ca !== cb) return ca.localeCompare(cb);
    const pa = PRIORITY_SORT_ORDER[normalizeClaimPriority(a.priority)];
    const pb = PRIORITY_SORT_ORDER[normalizeClaimPriority(b.priority)];
    if (pa !== pb) return pa - pb;
    const spa = spineRankOf(a);
    const spb = spineRankOf(b);
    if (spa !== spb) return spa - spb;
    const sa = STATUS_SORT_ORDER[a.status] ?? 9;
    const sb = STATUS_SORT_ORDER[b.status] ?? 9;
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
      const counts = { verified: 0, stale: 0, refuted: 0, proposed: 0, superseded: 0, other: 0 };
      const priorityCounts = { core: 0, supporting: 0, exploratory: 0, archived: 0 };
      let minCoreSpineOrder: number | null = null;
      for (const n of bucket.nodes) {
        if (n.status === 'verified') counts.verified++;
        else if (n.status === 'stale') counts.stale++;
        else if (n.status === 'refuted') counts.refuted++;
        else if (n.status === 'proposed') counts.proposed++;
        else if (n.status === 'superseded') counts.superseded++;
        else counts.other++;

        const prio = normalizeClaimPriority(n.priority);
        priorityCounts[prio]++;
        if (prio === 'core' && typeof n.spine_order === 'number' && Number.isFinite(n.spine_order)) {
          if (minCoreSpineOrder === null || n.spine_order < minCoreSpineOrder) {
            minCoreSpineOrder = n.spine_order;
          }
        }
      }
      return {
        id,
        label: bucket.label,
        nodeIds: bucket.nodes.map((n) => n.id),
        total: bucket.nodes.length,
        counts,
        priorityCounts,
        minCoreSpineOrder,
      };
    })
    .sort(compareSummarySpineOrder);

  return { summaries, nodeToCluster };
}

export function buildAggregatedClusterEdges(
  edges: GraphEdge[],
  nodeToCluster: Map<string, string>,
): AggregatedClusterEdge[] {
  const agg = new Map<string, { source: string; target: string; count: number; kinds: Set<string> }>();
  for (const e of edges) {
    const { flowSource, flowTarget } = orientEdgeForFlow(e);
    const sc = nodeToCluster.get(flowSource);
    const tc = nodeToCluster.get(flowTarget);
    if (!sc || !tc || sc === tc) continue;
    const key = `${sc}->${tc}`;
    let entry = agg.get(key);
    if (!entry) {
      entry = { source: sc, target: tc, count: 0, kinds: new Set() };
      agg.set(key, entry);
    }
    entry.count += 1;
    entry.kinds.add(e.kind);
  }

  return Array.from(agg.entries())
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([key, v]) => ({
      id: `cluster-edge:${key}`,
      sourceClusterId: v.source,
      targetClusterId: v.target,
      count: v.count,
      kinds: Array.from(v.kinds).sort(),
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

function pointInsideBox(x: number, y: number, box: BoxRect, margin = 10): boolean {
  return (
    x >= box.x - margin &&
    x <= box.x + box.width + margin &&
    y >= box.y - margin &&
    y <= box.y + box.height + margin
  );
}

function pickClearLabelPosition(points: RoutePoint[], obstacles: BoxRect[]): { labelX: number; labelY: number } {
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

    const fractions = len >= 140 ? [0.5, 0.35, 0.65] : [0.5];
    const isHorizontal = Math.abs(a.y - b.y) < 1;
    for (const frac of fractions) {
      const mx = a.x + (b.x - a.x) * frac;
      const my = a.y + (b.y - a.y) * frac;
      const blocked = obstacles.some((box) => pointInsideBox(mx, my, box, 16));
      const centerBonus = frac === 0.5 ? 12 : 0;
      const score = len + (isHorizontal ? 45 : 0) + centerBonus - (blocked ? 10000 : 0);
      if (score > bestScore) {
        bestScore = score;
        bestX = mx;
        bestY = my;
      }
    }
  }

  return { labelX: Math.round(bestX), labelY: Math.round(bestY) };
}

/**
 * Pick an intra-cluster label position anchored directly ON the edge's own orthogonal
 * stroke inside the inter-layer column gap (strictly clear of adjacent card borders)
 * and biased toward the source card's vertical lane when edges converge onto one target.
 */
function pickIntraClusterLabelPosition(
  points: RoutePoint[],
  obstacles: BoxRect[],
): { labelX: number; labelY: number } {
  if (points.length >= 4) {
    // Orthogonal Z-bend (`p0 -> p1 -> p2 -> p3`): `p0->p1` exits source horizontally,
    // `p1->p2` transitions vertically at x = p1.x, `p2->p3` enters target horizontally.
    const p0 = points[0];
    const p1 = points[1];
    const p2 = points[2];
    const p3 = points[points.length - 1];
    const isZ = Math.abs(p0.y - p1.y) < 2 && Math.abs(p1.x - p2.x) < 2 && Math.abs(p2.y - p3.y) < 2;
    if (isZ && Math.abs(p3.x - p0.x) >= 72) {
      const dy = p2.y - p1.y;
      if (Math.abs(dy) >= 24) {
        // Anchor directly ON the vertical transition stroke `x = p1.x` toward the source side!
        const candidateX = Math.round(p1.x);
        const candidateY = Math.round(p1.y + dy * 0.34);
        if (!obstacles.some((box) => pointInsideBox(candidateX, candidateY, box, 14))) {
          return { labelX: candidateX, labelY: candidateY };
        }
      } else {
        // Nearly straight horizontal segment -> anchor directly ON `y = p0.y` at gap midpoint
        const candidateX = Math.round((p0.x + p3.x) / 2);
        const candidateY = Math.round(p0.y);
        if (!obstacles.some((box) => pointInsideBox(candidateX, candidateY, box, 14))) {
          return { labelX: candidateX, labelY: candidateY };
        }
      }
    }
  }
  return pickClearLabelPosition(points, obstacles);
}

/**
 * Find the orthogonal segment in `points` that `(lx, ly)` lies on (if any).
 */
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

/**
 * Segment-anchored de-overlap pass: spreads colliding focus-cone pills cleanly along
 * their own orthogonal strokes (and across candidate segments or gentle perpendicular
 * offsets when parallel edges share a tight corridor) so labels never touch.
 */
function deoverlapEdgeLabels(
  edgeRoutes: Map<string, RoutedEdgePath>,
  obstacles: BoxRect[],
): void {
  const placed: Array<{ x: number; y: number }> = [];
  const entries = Array.from(edgeRoutes.entries()).sort((a, b) => {
    if (Math.abs(a[1].labelX - b[1].labelX) > 24) return a[1].labelX - b[1].labelX;
    return a[1].labelY - b[1].labelY;
  });

  const minDx = 96;
  const minDy = 36;
  const minDist = 48;

  const collides = (x: number, y: number) =>
    placed.some(
      (p) =>
        (Math.abs(p.x - x) < minDx && Math.abs(p.y - y) < minDy) ||
        Math.hypot(p.x - x, p.y - y) < minDist,
    );

  const isFree = (x: number, y: number) =>
    !collides(x, y) && !obstacles.some((box) => pointInsideBox(x, y, box, 12));

  for (const [, route] of entries) {
    let lx = route.labelX;
    let ly = route.labelY;

    if (collides(lx, ly)) {
      let resolved = false;

      // 1. Try sliding along the current host segment first
      const host = findHostSegment(route.points, lx, ly);
      if (host?.isHoriz) {
        const lo = Math.min(host.a.x, host.b.x) + 36;
        const hi = Math.max(host.a.x, host.b.x) - 36;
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
        const lo = Math.min(host.a.y, host.b.y) + 16;
        const hi = Math.max(host.a.y, host.b.y) - 16;
        for (const dy of [-38, 38, -74, 74, -110, 110]) {
          const candY = ly + dy;
          if (candY >= lo && candY <= hi && isFree(host.a.x, candY)) {
            lx = host.a.x;
            ly = candY;
            resolved = true;
            break;
          }
        }
      }

      // 2. Search alternative segments of this polyline (e.g. horizontal corridor vs vertical drop)
      if (!resolved && route.points.length >= 2) {
        const segs: Array<{ a: RoutePoint; b: RoutePoint; len: number }> = [];
        for (let i = 0; i < route.points.length - 1; i++) {
          const a = route.points[i];
          const b = route.points[i + 1];
          const len = Math.hypot(b.x - a.x, b.y - a.y);
          if (len >= 44) segs.push({ a, b, len });
        }
        segs.sort((u, v) => v.len - u.len);
        for (const seg of segs) {
          for (const frac of [0.5, 0.34, 0.66, 0.24, 0.76]) {
            const cx = seg.a.x + (seg.b.x - seg.a.x) * frac;
            const cy = seg.a.y + (seg.b.y - seg.a.y) * frac;
            if (isFree(cx, cy)) {
              lx = cx;
              ly = cy;
              resolved = true;
              break;
            }
          }
          if (resolved) break;
        }
      }

      // 3. Clean vertical stagger fallback when parallel corridors overlap closely
      if (!resolved) {
        for (const dy of [-36, 36, -68, 68, -100, 100]) {
          if (isFree(lx, ly + dy)) {
            ly += dy;
            resolved = true;
            break;
          }
        }
      }
      if (!resolved) {
        for (const [dx, dy] of [
          [0, -36],
          [0, 36],
          [64, -22],
          [-64, 22],
        ] as const) {
          if (!collides(lx + dx, ly + dy)) {
            lx += dx;
            ly += dy;
            break;
          }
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
    ? pickIntraClusterLabelPosition(points, obstacles)
    : pickClearLabelPosition(points, obstacles);
  return { points, labelX, labelY };
}

function horizSegmentHitsBox(x1: number, x2: number, y: number, box: BoxRect, pad = 10): boolean {
  const lo = Math.min(x1, x2);
  const hi = Math.max(x1, x2);
  return hi > box.x - pad && lo < box.x + box.width + pad && y >= box.y - pad && y <= box.y + box.height + pad;
}

function vertSegmentHitsBox(x: number, y1: number, y2: number, box: BoxRect, pad = 10): boolean {
  const lo = Math.min(y1, y2);
  const hi = Math.max(y1, y2);
  return x >= box.x - pad && x <= box.x + box.width + pad && hi > box.y - pad && lo < box.y + box.height + pad;
}

/**
 * Route a cross-cluster Meso edge strictly through open inter-container gutters
 * (between rows or between columns) and around sibling cards via container bottom
 * gutters — NEVER crossing or grazing container top header bars (`y .. y + HEADER_CLEARANCE`).
 */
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

  // Check if any sibling card sits to the right of `src` inside `srcContainer`
  const cardsRightOfSrc = otherCards.filter(
    (b) =>
      b.x >= sx - 4 &&
      b.x < srcRight &&
      b.y >= srcContainer.y &&
      b.y <= srcBottom &&
      horizSegmentHitsBox(sx, srcRight + 14, sy, b, 6),
  );

  // Check if any sibling card sits to the left of `tgt` inside `tgtContainer`
  const cardsLeftOfTgt = otherCards.filter(
    (b) =>
      b.x + b.width <= tx + 4 &&
      b.x >= tgtLeft &&
      b.y >= tgtContainer.y &&
      b.y <= tgtBottom &&
      horizSegmentHitsBox(tgtLeft - 14, tx, ty, b, 6),
  );

  const exitX = Math.max(sx + 20, srcRight + 22 + laneShift * 0.5);
  const entryX = Math.min(tx - 20, tgtLeft - 22 + laneShift * 0.5);

  const rawPoints: RoutePoint[] = [{ x: sx, y: sy }];

  const gapBetween = tgtLeft - srcRight;
  const sameRowForward = gapBetween >= 28 && Math.abs(srcContainer.y - tgtContainer.y) < Math.min(srcContainer.height, tgtContainer.height);

  const srcBottomGutter = srcBottom + 24 + laneShift * 0.5;
  const tgtBottomGutter = tgtBottom + 24 + laneShift * 0.5;

  if (sameRowForward) {
    const blocking = otherContainers.filter(
      (c) =>
        c.x + c.width > srcRight &&
        c.x < tgtLeft &&
        (horizSegmentHitsBox(exitX, entryX, sy, c, 12) ||
          horizSegmentHitsBox(exitX, entryX, ty, c, 12) ||
          vertSegmentHitsBox((exitX + entryX) / 2, sy, ty, c, 12)),
    );

    if (blocking.length === 0 && cardsRightOfSrc.length === 0 && cardsLeftOfTgt.length === 0) {
      // Pure unobstructed inter-column vertical gutter!
      const midX = srcRight + gapBetween / 2 + laneShift;
      rawPoints.push({ x: midX, y: sy });
      rawPoints.push({ x: midX, y: ty });
      rawPoints.push({ x: tx, y: ty });
    } else {
      // Route cleanly BELOW container(s) so horizontal trunks never cross or graze top headers!
      const maxBot = Math.max(
        srcBottom,
        tgtBottom,
        ...blocking.map((b) => b.y + b.height),
      );
      const corrY = maxBot + 26 + laneShift * 0.5;

      // Exit source cleanly downward (never upward into top header; hug source exit channel away from pill center)
      if (cardsRightOfSrc.length === 0) {
        rawPoints.push({ x: exitX, y: sy });
        rawPoints.push({ x: exitX, y: corrY });
      } else {
        const localOutX = sx + 14;
        rawPoints.push({ x: localOutX, y: sy });
        rawPoints.push({ x: localOutX, y: corrY });
      }

      // Enter target cleanly upward from below (hug target entry channel away from intra-cluster pill band)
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
    // Multi-row wrapped layout (or reverse horizontal direction)
    const targetIsBelow = tgtContainer.y >= srcBottom + 16;
    const targetIsAbove = srcContainer.y >= tgtBottom + 16;

    // 1. Choose clean inter-row horizontal corridor strictly BETWEEN container rows
    let corridorY: number;
    if (targetIsBelow) {
      corridorY = (srcBottom + tgtContainer.y) / 2 + laneShift * 0.55;
    } else if (targetIsAbove) {
      corridorY = (tgtBottom + srcContainer.y) / 2 + laneShift * 0.55;
    } else {
      corridorY = Math.max(srcBottom, tgtBottom) + 26 + laneShift * 0.55;
    }

    // 2. Exit source without ever grazing `srcContainer` top header or passing behind intra-cluster pills
    if (cardsRightOfSrc.length === 0) {
      rawPoints.push({ x: exitX, y: sy });
      rawPoints.push({ x: exitX, y: corridorY });
    } else if (targetIsBelow || !targetIsAbove) {
      // Drop straight through narrow exit channel (`sx + 14`) below `srcContainer` into `corridorY`
      const localOutX = sx + 14;
      rawPoints.push({ x: localOutX, y: sy });
      rawPoints.push({ x: localOutX, y: corridorY });
    } else {
      // Target is above, but sibling cards sit right of source: exit cleanly via bottom gutter then around right
      const localOutX = sx + 14;
      rawPoints.push({ x: localOutX, y: sy });
      rawPoints.push({ x: localOutX, y: srcBottomGutter });
      rawPoints.push({ x: exitX, y: srcBottomGutter });
      rawPoints.push({ x: exitX, y: corridorY });
    }

    // 3. Enter target without ever crossing or grazing `tgtContainer` top header (`▾` chevron / title)
    if (cardsLeftOfTgt.length === 0) {
      // Target is in leftmost column: run along `corridorY` to outside-left `entryX` (strictly left of container!),
      // then vertically down/up outside the container to `ty` (well below header!), then right into target!
      rawPoints.push({ x: entryX, y: corridorY });
      rawPoints.push({ x: entryX, y: ty });
      rawPoints.push({ x: tx, y: ty });
    } else if (targetIsAbove) {
      // Corridor is already strictly BELOW `tgtContainer`: rise cleanly in narrow entry channel (`tx - 14`)
      const localInX = tx - 14;
      rawPoints.push({ x: localInX, y: corridorY });
      rawPoints.push({ x: localInX, y: ty });
      rawPoints.push({ x: tx, y: ty });
    } else {
      // Target is on a lower row AND has sibling cards to its left:
      // Route along `corridorY` around the container's outer edge down into `tgtBottomGutter`,
      // then rise cleanly in narrow target entry channel (`tx - 14`), strictly clear of the intra-cluster pill band!
      const localInX = tx - 14;
      const distLeft = Math.abs(localInX - (tgtLeft - 22));
      const distRight = Math.abs(localInX - (tgtContainer.x + tgtContainer.width + 22));
      const wrapSideX =
        distLeft <= distRight
          ? tgtLeft - 22 + laneShift * 0.4
          : tgtContainer.x + tgtContainer.width + 22 + laneShift * 0.4;

      rawPoints.push({ x: wrapSideX, y: corridorY });
      rawPoints.push({ x: wrapSideX, y: tgtBottomGutter });
      rawPoints.push({ x: localInX, y: tgtBottomGutter });
      rawPoints.push({ x: localInX, y: ty });
      rawPoints.push({ x: tx, y: ty });
    }
  }

  const points = simplifyPolyline(rawPoints);
  const { labelX, labelY } = pickClearLabelPosition(points, labelObstacles);
  return { points, labelX, labelY };
}

/**
 * Aspect-ratio-aware topic container row packing for ANY number of containers (`>= 2`).
 * Evaluates 1-row, 2-row, and (when >= 4) 3-row topological partitions and selects the
 * layout maximizing comfortable fitZoom for a 16:9 viewport (~1400×760), so even 2 wide
 * multi-layer containers stack cleanly into 2 balanced rows instead of overflowing horizontally.
 */
function packContainersForViewport(
  containers: LayoutContainerRect[],
  isMicro = false,
): LayoutContainerRect[] {
  if (containers.length < 2) return containers;

  const minX = Math.min(...containers.map((c) => c.x));
  const maxX = Math.max(...containers.map((c) => c.x + c.width));
  const minY = Math.min(...containers.map((c) => c.y));
  const maxY = Math.max(...containers.map((c) => c.y + c.height));
  const totalW = maxX - minX;
  const totalH = Math.max(1, maxY - minY);

  const widthCap = isMicro ? 2200 : 1340;
  if (totalW <= widthCap && totalH <= (isMicro ? 1200 : 720)) {
    return containers;
  }
  if (totalW <= widthCap && totalW / totalH <= 2.1) {
    return containers;
  }

  // Preserve logical paper spine order when distinct spine orders exist, falling back to ELK topological order
  const hasSpineOrdering =
    containers.filter((c) => c.summary.minCoreSpineOrder !== null).length >= 2;
  const ordered = [...containers].sort((a, b) => {
    if (hasSpineOrdering) {
      const cmp = compareSummarySpineOrder(a.summary, b.summary);
      if (cmp !== 0) return cmp;
    }
    if (Math.abs(a.x - b.x) > 40) return a.x - b.x;
    return a.y - b.y;
  });

  const colGap = isMicro ? 72 : 52;
  const rowGap = isMicro ? 72 : 54;
  const targetViewportW = isMicro ? 2200 : 1380;
  const targetViewportH = isMicro ? 1200 : 720;

  const maxTierZoom = isMicro ? 1.26 : 0.88;

  const evaluatePartition = (
    rows: LayoutContainerRect[][],
  ): { zoom: number; maxRowW: number; widthSpread: number; rowCount: number } => {
    const widths: number[] = [];
    let maxRowW = 0;
    let sumH = 0;
    for (let r = 0; r < rows.length; r++) {
      const row = rows[r];
      const rw = row.reduce((acc, c) => acc + c.width, 0) + colGap * Math.max(0, row.length - 1);
      const rh = Math.max(...row.map((c) => c.height));
      widths.push(rw);
      if (rw > maxRowW) maxRowW = rw;
      sumH += rh + (r > 0 ? rowGap : 0);
    }
    const minRowW = Math.min(...widths);
    const rawZoom = Math.min(targetViewportW / (maxRowW * 1.06), targetViewportH / (sumH * 1.06));
    const zoom = Math.min(maxTierZoom, rawZoom);
    return { zoom, maxRowW, widthSpread: maxRowW - minRowW, rowCount: rows.length };
  };

  const isBetterPartition = (
    cand: { zoom: number; maxRowW: number; widthSpread: number; rowCount: number },
    best: { zoom: number; maxRowW: number; widthSpread: number; rowCount: number },
  ): boolean => {
    if (cand.zoom > best.zoom + 0.015) return true;
    if (best.zoom > cand.zoom + 0.015) return false;
    // When both partitions achieve the same capped zoom, prefer fewer rows (keeping a horizontal spine intact)
    if (cand.rowCount !== best.rowCount) return cand.rowCount < best.rowCount;
    if (Math.abs(cand.maxRowW - best.maxRowW) > 40) return cand.maxRowW < best.maxRowW;
    return cand.widthSpread < best.widthSpread;
  };

  let bestRows: LayoutContainerRect[][] = [ordered];
  let bestEval = evaluatePartition(bestRows);

  // Exact search over 2-row topological splits (works for 2, 3, 4, ... containers!)
  for (let i = 1; i < ordered.length; i++) {
    const candidate = [ordered.slice(0, i), ordered.slice(i)];
    const ev = evaluatePartition(candidate);
    if (isBetterPartition(ev, bestEval)) {
      bestEval = ev;
      bestRows = candidate;
    }
  }

  // Exact search over 3-row topological splits when there are >= 4 containers
  if (ordered.length >= 4) {
    for (let i = 1; i < ordered.length - 1; i++) {
      for (let j = i + 1; j < ordered.length; j++) {
        const candidate = [ordered.slice(0, i), ordered.slice(i, j), ordered.slice(j)];
        const ev = evaluatePartition(candidate);
        if (isBetterPartition(ev, bestEval)) {
          bestEval = ev;
          bestRows = candidate;
        }
      }
    }
  }

  const rowWidths = bestRows.map(
    (r) => r.reduce((acc, c) => acc + c.width, 0) + colGap * Math.max(0, r.length - 1),
  );
  const maxRowW = Math.max(...rowWidths);

  const packed: LayoutContainerRect[] = [];
  let cursorY = 16;
  bestRows.forEach((row, rIdx) => {
    const rHeight = Math.max(...row.map((c) => c.height));
    let cursorX = 16 + Math.round((maxRowW - rowWidths[rIdx]) / 2);
    for (const c of row) {
      packed.push({
        ...c,
        x: cursorX,
        y: cursorY,
      });
      cursorX += c.width + colGap;
    }
    cursorY += rHeight + rowGap;
  });

  return packed;
}

function estimateMacroHeight(s: ClusterSummary): number {
  const innerWidth = TOPIC_MACRO_WIDTH - 52; // 24px horizontal padding + 2px border each side
  const countText = `${s.total} ${s.total === 1 ? 'claim' : 'claims'}`;
  const countWidth = countText.length * 11.2 + 12;
  const availTitleW = Math.max(240, innerWidth - countWidth - 14);
  const plainLabel = stripLatexToAccessibleText(s.label).trim();
  const words = plainLabel ? plainLabel.split(/\s+/) : [];
  let titleLines = 1;
  let lineW = 0;
  for (const word of words) {
    const wordW = word.length * 18.2;
    if (lineW > 0 && lineW + 10 + wordW > availTitleW) {
      titleLines += 1;
      lineW = wordW;
    } else {
      lineW += (lineW > 0 ? 10 : 0) + wordW;
    }
    while (lineW > availTitleW && availTitleW > 0) {
      titleLines += 1;
      lineW -= availTitleW;
    }
  }

  const pillLabels: string[] = [];
  if (s.priorityCounts.core > 0) pillLabels.push(`${s.priorityCounts.core} core`);
  if (s.counts.verified > 0) pillLabels.push(`${s.counts.verified} verified`);
  if (s.counts.stale > 0) pillLabels.push(`${s.counts.stale} stale`);
  if (s.counts.proposed > 0) pillLabels.push(`${s.counts.proposed} proposed`);
  if (s.counts.refuted > 0) pillLabels.push(`${s.counts.refuted} refuted`);
  if (s.counts.superseded > 0) pillLabels.push(`${s.counts.superseded} superseded`);

  let pillRows = pillLabels.length > 0 ? 1 : 0;
  let rowW = 0;
  for (const lbl of pillLabels) {
    // 21px pill font + dot + horizontal padding (26px) + dot/gap (16px)
    const pillW = Math.ceil(lbl.length * 10.2 + 42);
    if (rowW > 0 && rowW + 10 + pillW > innerWidth) {
      pillRows += 1;
      rowW = pillW;
    } else {
      rowW += (rowW > 0 ? 10 : 0) + pillW;
    }
  }

  const titleH = titleLines * 44 + (titleLines > 1 ? 26 : 0);
  const pillsH = pillRows > 0 ? 14 + pillRows * 40 + (pillRows - 1) * 10 : 0;
  return Math.max(TOPIC_MACRO_HEIGHT, Math.round(48 + titleH + pillsH));
}

function routeMacroEdge(params: {
  src: LayoutContainerRect;
  tgt: LayoutContainerRect;
  allContainers: LayoutContainerRect[];
  skipLane: number;
  backLane: number;
}): RoutedEdgePath {
  const { src, tgt, allContainers, skipLane, backLane } = params;
  const sx = src.x + src.width;
  const sy = Math.round(src.y + src.height / 2);
  const tx = tgt.x;
  const ty = Math.round(tgt.y + tgt.height / 2);
  const otherBoxes: BoxRect[] = allContainers
    .filter((c) => c.id !== src.id && c.id !== tgt.id)
    .map((c) => ({ id: c.id, x: c.x, y: c.y, width: c.width, height: c.height }));

  const stub = 42;
  const isForward = sx <= tx + 4;

  if (isForward) {
    const blocking = otherBoxes.filter(
      (b) =>
        b.x + b.width > sx - 12 &&
        b.x < tx + 12 &&
        (horizSegmentHitsBox(sx, tx, sy, b, 20) ||
          horizSegmentHitsBox(sx, tx, ty, b, 20) ||
          vertSegmentHitsBox((sx + tx) / 2, sy, ty, b, 20)),
    );

    if (blocking.length === 0) {
      const midX = Math.round((sx + tx) / 2);
      const pts =
        Math.abs(sy - ty) < 2
          ? [
              { x: sx, y: sy },
              { x: tx, y: ty },
            ]
          : simplifyPolyline([
              { x: sx, y: sy },
              { x: midX, y: sy },
              { x: midX, y: ty },
              { x: tx, y: ty },
            ]);
      return {
        points: pts,
        labelX: midX,
        labelY: Math.round((sy + ty) / 2),
      };
    }

    // Span cleanly ABOVE all intermediate cards with generous vertical clearance
    const minTop = Math.min(src.y, tgt.y, ...blocking.map((b) => b.y));
    const clearY = Math.round(minTop - 58 - skipLane * 44);
    const pts = simplifyPolyline([
      { x: sx, y: sy },
      { x: sx + stub, y: sy },
      { x: sx + stub, y: clearY },
      { x: tx - stub, y: clearY },
      { x: tx - stub, y: ty },
      { x: tx, y: ty },
    ]);
    return {
      points: pts,
      labelX: Math.round((sx + tx) / 2),
      labelY: clearY,
    };
  }

  // Backward / same-column macro link: route cleanly BELOW all cards
  const maxBot = Math.max(
    src.y + src.height,
    tgt.y + tgt.height,
    ...allContainers.map((c) => c.y + c.height),
  );
  const clearY = Math.round(maxBot + 58 + backLane * 44);
  const pts = simplifyPolyline([
    { x: sx, y: sy },
    { x: sx + stub, y: sy },
    { x: sx + stub, y: clearY },
    { x: tx - stub, y: clearY },
    { x: tx - stub, y: ty },
    { x: tx, y: ty },
  ]);
  return {
    points: pts,
    labelX: Math.round((sx + tx) / 2),
    labelY: clearY,
  };
}

function routeContainerBundleEdge(params: {
  src: LayoutContainerRect;
  tgt: LayoutContainerRect;
  allContainers: LayoutContainerRect[];
  laneIndex: number;
  topLane: number;
  botLane: number;
}): { route: RoutedEdgePath; usedTop: boolean; usedBot: boolean } {
  const { src, tgt, allContainers, laneIndex, topLane, botLane } = params;
  const sx = src.x + src.width;
  const sy = Math.round(src.y + src.height / 2);
  const tx = tgt.x;
  const ty = Math.round(tgt.y + tgt.height / 2);
  const laneShift = ((laneIndex % 5) - 2) * 8;

  const allContainerBoxes: BoxRect[] = allContainers.map((c) => ({
    id: c.id,
    x: c.x,
    y: c.y,
    width: c.width,
    height: c.height,
  }));
  const otherBoxes = allContainerBoxes.filter((b) => b.id !== src.id && b.id !== tgt.id);

  const pathClearOfOthers = (pts: RoutePoint[], margin = 10): boolean => {
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i];
      const b = pts[i + 1];
      if (Math.abs(a.y - b.y) < 1) {
        if (otherBoxes.some((box) => horizSegmentHitsBox(a.x, b.x, a.y, box, margin))) {
          return false;
        }
      } else if (Math.abs(a.x - b.x) < 1) {
        if (otherBoxes.some((box) => vertSegmentHitsBox(a.x, a.y, b.y, box, margin))) {
          return false;
        }
      }
    }
    return true;
  };

  const finish = (
    rawPts: RoutePoint[],
    usedTop = false,
    usedBot = false,
  ): { route: RoutedEdgePath; usedTop: boolean; usedBot: boolean } => {
    const points = simplifyPolyline(rawPts);
    const { labelX, labelY } = pickClearLabelPosition(points, allContainerBoxes);
    return { route: { points, labelX, labelY }, usedTop, usedBot };
  };

  const gapBetween = tx - sx;
  const sameRowForward =
    gapBetween >= 24 &&
    Math.abs(src.y - tgt.y) < Math.min(src.height, tgt.height);

  if (sameRowForward) {
    const midX = Math.round(sx + gapBetween / 2 + Math.max(-10, Math.min(10, laneShift)));
    const directPts: RoutePoint[] =
      Math.abs(sy - ty) < 2
        ? [
            { x: sx, y: sy },
            { x: tx, y: ty },
          ]
        : [
            { x: sx, y: sy },
            { x: midX, y: sy },
            { x: midX, y: ty },
            { x: tx, y: ty },
          ];
    if (pathClearOfOthers(directPts, 10)) {
      return finish(directPts);
    }
  }

  const exitX = Math.round(sx + 22 + laneShift * 0.4);
  const entryX = Math.round(tx - 22 + laneShift * 0.4);
  const targetIsBelow = tgt.y >= src.y + src.height + 16;
  const targetIsAbove = src.y >= tgt.y + tgt.height + 16;

  if (targetIsBelow || targetIsAbove) {
    const lowerTop = targetIsBelow ? tgt.y : src.y;
    const upperBottoms = allContainers
      .filter((c) => c.y + c.height <= lowerTop + 4)
      .map((c) => c.y + c.height);
    if (upperBottoms.length > 0) {
      const gapTop = Math.max(...upperBottoms);
      if (lowerTop - gapTop >= 28) {
        const corridorY = Math.round((gapTop + lowerTop) / 2 + laneShift * 0.35);
        const gutterPts: RoutePoint[] = [
          { x: sx, y: sy },
          { x: exitX, y: sy },
          { x: exitX, y: corridorY },
          { x: entryX, y: corridorY },
          { x: entryX, y: ty },
          { x: tx, y: ty },
        ];
        if (pathClearOfOthers(gutterPts, 8)) {
          return finish(gutterPts);
        }
      }
    }
  }

  const minTop = Math.min(...allContainers.map((c) => c.y));
  const topY = Math.round(minTop - 36 - topLane * 28);
  const topPts: RoutePoint[] = [
    { x: sx, y: sy },
    { x: exitX, y: sy },
    { x: exitX, y: topY },
    { x: entryX, y: topY },
    { x: entryX, y: ty },
    { x: tx, y: ty },
  ];
  if (sameRowForward && pathClearOfOthers(topPts, 8)) {
    return finish(topPts, true, false);
  }

  const maxBot = Math.max(...allContainers.map((c) => c.y + c.height));
  const botY = Math.round(maxBot + 36 + botLane * 28);
  const botPts: RoutePoint[] = [
    { x: sx, y: sy },
    { x: exitX, y: sy },
    { x: exitX, y: botY },
    { x: entryX, y: botY },
    { x: entryX, y: ty },
    { x: tx, y: ty },
  ];
  if (pathClearOfOthers(botPts, 8)) {
    return finish(botPts, false, true);
  }

  if (pathClearOfOthers(topPts, 8)) {
    return finish(topPts, true, false);
  }

  const minLeft = Math.min(...allContainers.map((c) => c.x));
  const maxRight = Math.max(...allContainers.map((c) => c.x + c.width));
  const safeExitX = otherBoxes.some((b) => vertSegmentHitsBox(exitX, sy, botY, b, 8))
    ? Math.round(maxRight + 28 + botLane * 14)
    : exitX;
  const safeEntryX = otherBoxes.some((b) => vertSegmentHitsBox(entryX, botY, ty, b, 8))
    ? Math.round(minLeft - 28 - botLane * 14)
    : entryX;
  return finish(
    [
      { x: sx, y: sy },
      { x: safeExitX, y: sy },
      { x: safeExitX, y: botY },
      { x: safeEntryX, y: botY },
      { x: safeEntryX, y: ty },
      { x: tx, y: ty },
    ],
    false,
    true,
  );
}

function minContainerWidthForHeader(summary: ClusterSummary, isMicro: boolean): number {
  const baseMin = (isMicro ? CLAIM_CARD_MICRO_WIDTH : CLAIM_CARD_WIDTH) + 36;
  const labelVisualLen = stripLatexToAccessibleText(summary.label).length;
  const charPx = isMicro ? 10.0 : 9.4;
  const countText =
    summary.priorityCounts.core > 0
      ? `${summary.total} ${summary.total === 1 ? 'claim' : 'claims'} · ${summary.priorityCounts.core} core`
      : `${summary.total} ${summary.total === 1 ? 'claim' : 'claims'}`;
  const countPx = countText.length * (isMicro ? 7.2 : 6.6) + 18;
  const headerChromePx = 80;
  const needed = Math.ceil(headerChromePx + labelVisualLen * charPx + countPx);
  return Math.min(isMicro ? 560 : 440, Math.max(baseMin, needed));
}

const MICRO_LEFT_BASE_PX = 22 + 16 + 5;
const MICRO_TITLE_LINE_PX = 19;
const MICRO_BODY_LINE_PX = 15.4;
const MICRO_TALL_MATH_HEADROOM_PX = 16;
const MICRO_THUMB_HEIGHT_PX = 96;
const MICRO_SLOT_BUFFER_PX = 24;

function estimateMicroCardSize(node: GraphNode): { cardHeight: number; slotHeight: number } {
  const hasThumb = Boolean(
    node.plot_thumbnail ||
      (node.figure_previews?.length ?? 0) > 0 ||
      (node.artifacts ?? []).some((a) => a.kind === 'plot'),
  );
  const regimeChips = (node.regime_chips ?? []).slice(0, hasThumb ? 2 : 3);
  const nonPlotArtCount = hasThumb
    ? 0
    : (node.artifacts ?? []).filter((a) => a.kind !== 'plot').slice(0, 2).length;
  const hasRight = hasThumb || regimeChips.length > 0 || nonPlotArtCount > 0;

  const titleVisualLen = Math.min(
    hasRight ? 78 : 114,
    stripLatexToAccessibleText(node.title).length,
  );
  const titleLines = Math.max(1, Math.ceil(titleVisualLen / (hasRight ? 24 : 44)));

  const rawBody = (node.statement || node.takeaway || '').trim();
  const bodyVisualLen = Math.min(
    hasRight ? 168 : 220,
    stripLatexToAccessibleText(rawBody).length,
  );
  const hasTallMath = /\\frac|\\sum|\\int|\\left|\\begin/.test(rawBody);
  const bodyLines = bodyVisualLen > 0 ? Math.max(1, Math.ceil(bodyVisualLen / (hasRight ? 31 : 58))) : 0;

  const leftH =
    MICRO_LEFT_BASE_PX +
    titleLines * MICRO_TITLE_LINE_PX +
    (bodyLines > 0 ? 5 + bodyLines * MICRO_BODY_LINE_PX + (hasTallMath ? MICRO_TALL_MATH_HEADROOM_PX : 0) : 0);

  let rightH = 0;
  if (hasRight) {
    let chipsH = 0;
    let hasChips = false;
    if (regimeChips.length > 0) {
      hasChips = true;
      let lineW = 0;
      let curRowH = 0;
      for (const ch of regimeChips) {
        const visualLen = stripLatexToAccessibleText(ch).length;
        const rawW = visualLen * 6.0 + 16;
        const w = Math.min(144, rawW);
        const chipLines = Math.max(1, Math.ceil(rawW / 134));
        const chipH = chipLines * 14 + 9;
        if (lineW > 0 && lineW + 4 + w > 144) {
          chipsH += curRowH + 4;
          lineW = w;
          curRowH = chipH;
        } else {
          lineW += (lineW > 0 ? 4 : 0) + w;
          curRowH = Math.max(curRowH, chipH);
        }
      }
      chipsH += curRowH;
    }
    const thumbH = hasThumb ? MICRO_THUMB_HEIGHT_PX + (hasChips ? 6 : 0) : 0;
    const artH = nonPlotArtCount > 0 ? (hasChips ? 10 : 0) + nonPlotArtCount * 16 + 8 : 0;
    rightH = 26 + thumbH + chipsH + artH;
  }

  const minH = hasThumb ? 156 : 118;
  const cardHeight = Math.min(310, Math.max(minH, Math.ceil(Math.max(leftH, rightH))));
  return { cardHeight, slotHeight: cardHeight + MICRO_SLOT_BUFFER_PX };
}

export async function computeDeterministicElkLayout(
  nodes: GraphNode[],
  edges: GraphEdge[],
  options: {
    zoomTier: ZoomTier;
    collapsedClusters: ReadonlySet<string>;
    filterKey?: string;
  },
): Promise<ComputedMapLayout> {
  const filterKey = options.filterKey ?? 'all|all';
  const { summaries, nodeToCluster } = buildClusterSummaries(nodes);
  const clusterEdges = buildAggregatedClusterEdges(edges, nodeToCluster);
  const edgeRoutes = new Map<string, RoutedEdgePath>();

  if (nodes.length === 0) {
    return {
      mode: options.zoomTier,
      filterKey,
      containers: [],
      claims: [],
      clusterEdges: [],
      nodeToCluster,
      edgeRoutes,
    };
  }

  const nodeById = new Map(nodes.map((n) => [n.id, n]));
  const isMacro = options.zoomTier === 'macro';

  // --- MACRO MODE: bold snug topic containers ordered by Core spine_order + box-clear orthogonal edges ---
  if (isMacro) {
    const distinctSpines = Array.from(
      new Set(
        summaries
          .map((s) => s.minCoreSpineOrder)
          .filter((v): v is number => v !== null),
      ),
    ).sort((a, b) => a - b);
    const spineRankMap = new Map<number, number>(distinctSpines.map((val, idx) => [val, idx]));
    const hasUnnumberedCore = summaries.some(
      (s) => s.minCoreSpineOrder === null && s.priorityCounts.core > 0,
    );
    const unnumberedCoreRank = distinctSpines.length;
    const nonCoreRank = distinctSpines.length + (hasUnnumberedCore ? 1 : 0);

    const partitionForSummary = (s: ClusterSummary, idx: number): number | null => {
      if (distinctSpines.length >= 2) {
        if (s.minCoreSpineOrder !== null) return spineRankMap.get(s.minCoreSpineOrder) ?? 0;
        if (s.priorityCounts.core > 0) return unnumberedCoreRank;
        return nonCoreRank;
      }
      if (distinctSpines.length === 1 && summaries.length >= 2) {
        if (s.minCoreSpineOrder !== null) return 0;
        if (s.priorityCounts.core > 0) return 1;
        return hasUnnumberedCore ? 2 : 1;
      }
      if (clusterEdges.length === 0 && summaries.length >= 2) {
        return idx % Math.min(3, summaries.length);
      }
      return null;
    };

    const partById = new Map<string, number>();
    let usePartitioning = false;
    summaries.forEach((s, idx) => {
      const part = partitionForSummary(s, idx);
      if (part !== null) {
        partById.set(s.id, part);
        usePartitioning = true;
      }
    });

    const macroLayoutOptions: Record<string, string> = {
      'elk.algorithm': 'layered',
      'elk.direction': 'RIGHT',
      'elk.edgeRouting': 'ORTHOGONAL',
      'elk.layered.spacing.nodeNodeBetweenLayers': '164',
      'elk.spacing.nodeNode': '78',
      'elk.spacing.edgeNode': '54',
      'elk.layered.spacing.edgeNodeBetweenLayers': '54',
      'elk.spacing.edgeEdge': '30',
      'elk.layered.considerModelOrder.strategy': 'NODES_AND_EDGES',
      'elk.layered.crossingMinimization.strategy': 'LAYER_SWEEP',
      'elk.layered.nodePlacement.strategy': 'BRANDES_KOEPF',
    };
    if (usePartitioning) {
      macroLayoutOptions['elk.separateConnectedComponents'] = 'false';
      macroLayoutOptions['elk.partitioning.activate'] = 'true';
    }

    const elkGraph: ElkNode = {
      id: 'root',
      layoutOptions: macroLayoutOptions,
      children: summaries.map((s) => {
        const part = partById.get(s.id);
        return {
          id: s.id,
          width: TOPIC_MACRO_WIDTH,
          height: estimateMacroHeight(s),
          ...(usePartitioning && part !== undefined
            ? { layoutOptions: { 'elk.partitioning.partition': String(part) } }
            : {}),
        };
      }),
      edges: clusterEdges.map((ce) => ({
        id: ce.id,
        sources: [ce.sourceClusterId],
        targets: [ce.targetClusterId],
      })),
    };

    const laid = await elk.layout(elkGraph);
    const posMap = new Map<string, { x: number; y: number; width: number; height: number }>();
    for (const child of laid.children ?? []) {
      posMap.set(child.id, {
        x: Math.round(child.x ?? 0),
        y: Math.round(child.y ?? 0),
        width: Math.round(child.width ?? TOPIC_MACRO_WIDTH),
        height: Math.round(child.height ?? TOPIC_MACRO_HEIGHT),
      });
    }

    const containers: LayoutContainerRect[] = summaries.map((s, idx) => {
      const defaultH = estimateMacroHeight(s);
      const box = posMap.get(s.id) ?? {
        x: idx * (TOPIC_MACRO_WIDTH + 164),
        y: 0,
        width: TOPIC_MACRO_WIDTH,
        height: defaultH,
      };
      return {
        id: s.id,
        label: s.label,
        x: box.x,
        y: box.y,
        width: box.width,
        height: box.height,
        summary: s,
        collapsed: true,
      };
    });

    // If all Macro containers occupy distinct horizontal columns (1 per column), align their vertical
    // centers on a calm horizontal baseline so skip-edges arch cleanly overhead without staggering cards.
    const distinctColumns = new Set(containers.map((c) => Math.round(c.x / 60)));
    if (containers.length >= 2 && distinctColumns.size === containers.length) {
      const maxH = Math.max(...containers.map((c) => c.height));
      for (const c of containers) {
        c.y = Math.round((maxH - c.height) / 2);
      }
    }

    const containerById = new Map(containers.map((c) => [c.id, c]));
    let skipLane = 0;
    let backLane = 0;
    for (const ce of clusterEdges) {
      const src = containerById.get(ce.sourceClusterId);
      const tgt = containerById.get(ce.targetClusterId);
      if (!src || !tgt) continue;
      const isForward = src.x + src.width <= tgt.x + 4;
      const route = routeMacroEdge({
        src,
        tgt,
        allContainers: containers,
        skipLane,
        backLane,
      });
      if (isForward && route.points.length > 4) skipLane += 1;
      if (!isForward) backLane += 1;
      edgeRoutes.set(ce.id, route);
    }

    const containerBoxes: BoxRect[] = containers.map((c) => ({
      id: c.id,
      x: c.x,
      y: c.y,
      width: c.width,
      height: c.height,
    }));
    deoverlapEdgeLabels(edgeRoutes, containerBoxes);

    return {
      mode: 'macro',
      filterKey,
      containers,
      claims: [],
      clusterEdges,
      nodeToCluster,
      edgeRoutes,
    };
  }

  // --- MESO / MICRO MODE: 2-pass deterministic ELK layout with causal left-to-right flow ---
  const isMicro = options.zoomTier === 'micro';
  const cardWidth = isMicro ? CLAIM_CARD_MICRO_WIDTH : CLAIM_CARD_WIDTH;
  const headerClearance = isMicro ? CONTAINER_HEADER_CLEARANCE_MICRO : CONTAINER_HEADER_CLEARANCE;
  const sortedEdges = [...edges].sort((a, b) => a.id.localeCompare(b.id));

  const nodeSizeById = new Map<string, { cardHeight: number; slotHeight: number }>();
  for (const n of nodes) {
    if (isMicro) {
      nodeSizeById.set(n.id, estimateMicroCardSize(n));
    } else {
      nodeSizeById.set(n.id, {
        cardHeight: CLAIM_CARD_MESO_HEIGHT,
        slotHeight: CLAIM_CARD_SLOT_HEIGHT,
      });
    }
  }

  // Pass 1: Lay out each expanded cluster internally with upstream -> downstream flow
  const intraLayouts = new Map<
    string,
    {
      width: number;
      height: number;
      centerDx: number;
      claims: Array<{ id: string; x: number; y: number }>;
      intraEdgeSections: Map<string, ElkEdgeSection>;
    }
  >();

  for (const summary of summaries) {
    if (options.collapsedClusters.has(summary.id)) continue;
    const memberSet = new Set(summary.nodeIds);
    const intraEdges = sortedEdges.filter(
      (e) =>
        e.source !== e.target &&
        memberSet.has(e.source) &&
        memberSet.has(e.target),
    );

    const clusterElk: ElkNode = {
      id: summary.id,
      layoutOptions: {
        'elk.algorithm': 'layered',
        'elk.direction': 'RIGHT',
        'elk.edgeRouting': 'ORTHOGONAL',
        'elk.separateConnectedComponents': 'false',
        'elk.padding': `[top=${headerClearance},left=16,bottom=18,right=16]`,
        'elk.spacing.nodeNode': isMicro ? '22' : '16',
        'elk.layered.spacing.nodeNodeBetweenLayers': isMicro ? '88' : '78',
        'elk.spacing.edgeNode': '18',
        'elk.layered.spacing.edgeNodeBetweenLayers': '24',
        'elk.layered.considerModelOrder.strategy': 'NODES_AND_EDGES',
        'elk.layered.crossingMinimization.strategy': 'LAYER_SWEEP',
        'elk.layered.nodePlacement.strategy': 'NETWORK_SIMPLEX',
      },
      children: summary.nodeIds.map((nid) => ({
        id: nid,
        width: cardWidth,
        height: nodeSizeById.get(nid)?.slotHeight ?? (isMicro ? CLAIM_CARD_MICRO_SLOT_HEIGHT : CLAIM_CARD_SLOT_HEIGHT),
      })),
      edges: intraEdges.map((e) => {
        const { flowSource, flowTarget } = orientEdgeForFlow(e);
        return {
          id: e.id,
          sources: [flowSource],
          targets: [flowTarget],
        };
      }),
    };

    const laidCluster = await elk.layout(clusterElk);
    const naturalW = Math.max(cardWidth + 32, Math.round(laidCluster.width ?? cardWidth + 32));
    const minHeaderW = minContainerWidthForHeader(summary, isMicro);
    const finalW = Math.max(naturalW, minHeaderW);
    const centerDx = Math.round((finalW - naturalW) / 2);

    const childPositions: Array<{ id: string; x: number; y: number }> = [];
    for (const ch of laidCluster.children ?? []) {
      childPositions.push({
        id: ch.id,
        x: Math.round(ch.x ?? 16) + centerDx,
        y: Math.round(ch.y ?? headerClearance),
      });
    }

    const sectionMap = new Map<string, ElkEdgeSection>();
    for (const le of laidCluster.edges ?? []) {
      const ext = le as ElkExtendedEdge;
      if (ext.sections?.[0]) {
        sectionMap.set(ext.id, ext.sections[0]);
      }
    }

    const fallbackSlotH = isMicro ? CLAIM_CARD_MICRO_SLOT_HEIGHT : CLAIM_CARD_SLOT_HEIGHT;
    intraLayouts.set(summary.id, {
      width: finalW,
      height: Math.max(
        fallbackSlotH + headerClearance + 18,
        Math.round(laidCluster.height ?? fallbackSlotH + headerClearance + 18),
      ),
      centerDx,
      claims: childPositions,
      intraEdgeSections: sectionMap,
    });
  }

  // Pass 2: Lay out topic containers topologically with ELK layered (left-to-right causal flow)
  const rootElk: ElkNode = {
    id: 'root',
    layoutOptions: {
      'elk.algorithm': 'layered',
      'elk.direction': 'RIGHT',
      'elk.edgeRouting': 'ORTHOGONAL',
      'elk.spacing.nodeNode': isMicro ? '72' : '54',
      'elk.layered.spacing.nodeNodeBetweenLayers': isMicro ? '84' : '64',
      'elk.spacing.edgeNode': '28',
      'elk.layered.considerModelOrder.strategy': 'NODES_AND_EDGES',
      'elk.layered.crossingMinimization.strategy': 'LAYER_SWEEP',
      'elk.layered.nodePlacement.strategy': 'NETWORK_SIMPLEX',
    },
    children: summaries.map((summary) => {
      const isCollapsed = options.collapsedClusters.has(summary.id);
      const intra = intraLayouts.get(summary.id);
      const fallbackSlotH = isMicro ? CLAIM_CARD_MICRO_SLOT_HEIGHT : CLAIM_CARD_SLOT_HEIGHT;
      return {
        id: summary.id,
        width: isCollapsed ? TOPIC_COLLAPSED_WIDTH : (intra?.width ?? cardWidth + 32),
        height: isCollapsed
          ? TOPIC_COLLAPSED_HEIGHT
          : (intra?.height ?? fallbackSlotH + headerClearance + 18),
      };
    }),
    edges: clusterEdges.map((ce) => ({
      id: ce.id,
      sources: [ce.sourceClusterId],
      targets: [ce.targetClusterId],
    })),
  };

  const laidRoot = await elk.layout(rootElk);
  const summaryById = new Map(summaries.map((s) => [s.id, s]));

  const rawContainers: LayoutContainerRect[] = [];
  for (const cNode of laidRoot.children ?? []) {
    const summary = summaryById.get(cNode.id);
    if (!summary) continue;
    const collapsed = options.collapsedClusters.has(summary.id);
    const intra = intraLayouts.get(summary.id);
    const fallbackSlotH = isMicro ? CLAIM_CARD_MICRO_SLOT_HEIGHT : CLAIM_CARD_SLOT_HEIGHT;
    rawContainers.push({
      id: summary.id,
      label: summary.label,
      x: Math.round(cNode.x ?? 0),
      y: Math.round(cNode.y ?? 0),
      width: Math.round(
        cNode.width ?? (collapsed ? TOPIC_COLLAPSED_WIDTH : (intra?.width ?? cardWidth + 32)),
      ),
      height: Math.round(
        cNode.height ??
          (collapsed
            ? TOPIC_COLLAPSED_HEIGHT
            : (intra?.height ?? fallbackSlotH + headerClearance + 18)),
      ),
      summary,
      collapsed,
    });
  }

  // Pack wide container rows cleanly for ANY cluster count (`>= 2`) targeting 16:9 viewport
  const containers = packContainersForViewport(rawContainers, isMicro);
  const containerById = new Map(containers.map((c) => [c.id, c]));

  const claims: LayoutClaimPos[] = [];
  const absClaimBoxById = new Map<string, BoxRect>();

  for (const c of containers) {
    if (c.collapsed) continue;
    const intra = intraLayouts.get(c.id);
    if (!intra) continue;

    for (const pos of intra.claims) {
      const rawNode = nodeById.get(pos.id);
      const sz = nodeSizeById.get(pos.id) ?? {
        cardHeight: isMicro ? CLAIM_CARD_MICRO_HEIGHT : CLAIM_CARD_MESO_HEIGHT,
        slotHeight: isMicro ? CLAIM_CARD_MICRO_SLOT_HEIGHT : CLAIM_CARD_SLOT_HEIGHT,
      };
      let rx = pos.x;
      let ry = pos.y;
      if (
        rawNode?.pinned_layout &&
        typeof rawNode.layout_x === 'number' &&
        typeof rawNode.layout_y === 'number' &&
        Number.isFinite(rawNode.layout_x) &&
        Number.isFinite(rawNode.layout_y)
      ) {
        rx = Math.max(16, Math.round(rawNode.layout_x - c.x));
        ry = Math.max(headerClearance, Math.round(rawNode.layout_y - c.y));
        c.width = Math.max(c.width, rx + cardWidth + 16);
        c.height = Math.max(c.height, ry + sz.slotHeight + 18);
      }

      claims.push({
        id: pos.id,
        parentId: c.id,
        x: rx,
        y: ry,
        width: cardWidth,
        height: sz.cardHeight,
      });

      absClaimBoxById.set(pos.id, {
        id: pos.id,
        x: c.x + rx,
        y: c.y + ry,
        width: cardWidth,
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

  const claimEdgeRoutes = new Map<string, RoutedEdgePath>();

  for (const c of containers) {
    if (c.collapsed) continue;
    const intra = intraLayouts.get(c.id);
    if (!intra) continue;
    const clusterCards = allCardBoxes.filter((b) => nodeToCluster.get(b.id) === c.id);
    const clusterObstacles = [...clusterCards, ...headerObstacles];
    for (const [edgeId, sec] of intra.intraEdgeSections.entries()) {
      const route = sectionToRoute(sec, c.x + intra.centerDx, c.y, clusterObstacles, true);
      if (route) {
        claimEdgeRoutes.set(edgeId, route);
      }
    }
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
      ? { id: srcContainer.id, x: srcContainer.x, y: srcContainer.y, width: srcContainer.width, height: srcContainer.height }
      : absClaimBoxById.get(flowSource);
    const tgtBox = tgtContainer.collapsed
      ? { id: tgtContainer.id, x: tgtContainer.x, y: tgtContainer.y, width: tgtContainer.width, height: tgtContainer.height }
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
    });
    claimEdgeRoutes.set(e.id, route);
  }

  const bundleRoutes = new Map<string, RoutedEdgePath>();
  let bundleLane = 0;
  let bundleTopLane = 0;
  let bundleBotLane = 0;
  for (const ce of clusterEdges) {
    const src = containerById.get(ce.sourceClusterId);
    const tgt = containerById.get(ce.targetClusterId);
    if (!src || !tgt) continue;
    const res = routeContainerBundleEdge({
      src,
      tgt,
      allContainers: containers,
      laneIndex: bundleLane++,
      topLane: bundleTopLane,
      botLane: bundleBotLane,
    });
    if (res.usedTop) bundleTopLane += 1;
    if (res.usedBot) bundleBotLane += 1;
    bundleRoutes.set(ce.id, res.route);
  }

  const allContainerBoxes: BoxRect[] = containers.map((c) => ({
    id: c.id,
    x: c.x,
    y: c.y,
    width: c.width,
    height: c.height,
  }));
  deoverlapEdgeLabels(bundleRoutes, allContainerBoxes);
  deoverlapEdgeLabels(claimEdgeRoutes, [...allCardBoxes, ...headerObstacles]);

  for (const [id, route] of bundleRoutes.entries()) {
    edgeRoutes.set(id, route);
  }
  for (const [id, route] of claimEdgeRoutes.entries()) {
    edgeRoutes.set(id, route);
  }

  return {
    mode: options.zoomTier,
    filterKey,
    containers,
    claims,
    clusterEdges,
    nodeToCluster,
    edgeRoutes,
  };
}
