import type { ZoomTier } from '../types';
import type { ComputedMapLayout, LayoutContainerRect } from './elkLayout';

export interface LayoutBounds {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

export interface ViewportMetrics {
  shellWidth: number;
  height: number;
  inspectorWidth: number;
}

export interface ViewportTransform {
  x: number;
  y: number;
  zoom: number;
}

export interface TierZoomLimits {
  minZoom: number;
  maxZoom: number;
  fitAllZoom: number;
}

export interface ZoomTransitionCoefficients {
  macroToMeso: number;
  mesoToMacro: number;
  mesoToMicro: number;
  microToMeso: number;
}

export interface EffectiveAutoZoomThresholds {
  macroToMeso: number;
  mesoToMacro: number;
  mesoToMicro: number;
  microToMeso: number;
}

export const DEFAULT_ZOOM_TRANSITION_COEFFICIENTS: ZoomTransitionCoefficients = {
  macroToMeso: 1,
  mesoToMacro: 1,
  mesoToMicro: 1,
  microToMeso: 1,
};

export interface ViewportAnchor {
  clusterId: string | null;
  claimId: string | null;
  u: number;
  v: number;
  screenX: number;
  screenY: number;
}

export interface WheelGestureSession {
  mode: 'pan' | 'zoom' | null;
  lastTs: number;
}

export interface WheelLikeEvent {
  deltaX: number;
  deltaY: number;
  deltaMode: number;
  ctrlKey: boolean;
  metaKey: boolean;
  wheelDeltaY?: number;
}

export const MAP_MIN_ZOOM = 0.08;
export const MAP_MAX_ZOOM = 6.0;
export const DETAILED_FOCUS_ZOOM = 0.96;

export const AUTO_ZOOM_THRESHOLDS = {
  macroToMeso: 1.3,
  mesoToMacroMax: 0.435,
  mesoToMacroFitFactor: 0.81,
  mesoToMicro: 1.3,
  microToMeso: 0.54,
  overviewMinFitZoom: 0.5,
  overviewMaxFitZoom: 1.0,
  mapMaxFitZoom: 0.78,
  clusterFitMinZoom: 0.62,
  clusterFitMaxZoom: 1.15,
  microTargetZoom: 0.96,
  autoMinZoom: 0.08,
  autoMaxZoom: 6.0,
  pinnedMinZoom: 0.05,
  pinnedMaxZoom: 8.0,
} as const;

const WHEEL_SESSION_IDLE_MS = 220;

/**
 * Distinguish precision trackpad two-finger scroll (pan) from discrete mouse wheel notches
 * and trackpad pinch (zoom), locking unmodified gestures across inertial frames.
 */
export function classifyWheelGesture(
  ev: WheelLikeEvent,
  session: WheelGestureSession,
  now = performance.now(),
): 'pan' | 'zoom' {
  if (ev.ctrlKey || ev.metaKey) {
    return 'zoom';
  }
  if (session.mode === null || now - session.lastTs > WHEEL_SESSION_IDLE_MS) {
    let detected: 'pan' | 'zoom' = 'pan';
    if (ev.deltaMode !== 0) {
      detected = 'zoom';
    } else if (Math.abs(ev.deltaX) > 0) {
      detected = 'pan';
    } else if (typeof ev.wheelDeltaY === 'number' && ev.wheelDeltaY !== 0) {
      const absWheel = Math.abs(ev.wheelDeltaY);
      const expectedTrackpadWheel = Math.abs(ev.deltaY) * 3;
      if (absWheel % 120 === 0 && Math.abs(absWheel - expectedTrackpadWheel) > 3) {
        detected = 'zoom';
      }
    } else if (Math.abs(ev.deltaY) >= 50 && Number.isInteger(ev.deltaY)) {
      detected = 'zoom';
    }
    session.mode = detected;
  }
  session.lastTs = now;
  return session.mode;
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function availableCanvasSize(viewport: ViewportMetrics): { width: number; height: number } {
  return {
    width: Math.max(320, viewport.shellWidth - viewport.inspectorWidth),
    height: Math.max(260, viewport.height),
  };
}

export function computeFitAllZoom(
  bounds: LayoutBounds | null,
  viewport: ViewportMetrics,
  opts?: {
    padX?: number;
    padTop?: number;
    padBottom?: number;
    minZoom?: number;
    maxZoom?: number;
  },
): number {
  if (!bounds) return 0.6;
  const { width: availW, height: availH } = availableCanvasSize(viewport);
  const padX = opts?.padX ?? 40;
  const padTop = opts?.padTop ?? 44;
  const padBottom = opts?.padBottom ?? 56;
  const minZoom = opts?.minZoom ?? 0.16;
  const maxZoom = opts?.maxZoom ?? 1.0;

  const boxW = Math.max(1, bounds.maxX - bounds.minX);
  const boxH = Math.max(1, bounds.maxY - bounds.minY);
  const usableW = Math.max(200, availW - padX * 2);
  const usableH = Math.max(180, availH - padTop - padBottom);
  return clamp(Math.min(usableW / boxW, usableH / boxH), minZoom, maxZoom);
}

export function computeTierZoomLimits(
  tier: ZoomTier,
  bounds: LayoutBounds | null,
  viewport: ViewportMetrics,
  isPinned = false,
): TierZoomLimits {
  const minZoom = isPinned ? AUTO_ZOOM_THRESHOLDS.pinnedMinZoom : AUTO_ZOOM_THRESHOLDS.autoMinZoom;
  const maxZoom = isPinned ? AUTO_ZOOM_THRESHOLDS.pinnedMaxZoom : AUTO_ZOOM_THRESHOLDS.autoMaxZoom;

  if (tier === 'macro') {
    const fitAllZoom = computeFitAllZoom(bounds, viewport, {
      padX: 48,
      padTop: 36,
      padBottom: 68,
      minZoom: AUTO_ZOOM_THRESHOLDS.overviewMinFitZoom,
      maxZoom: AUTO_ZOOM_THRESHOLDS.overviewMaxFitZoom,
    });
    return { minZoom, maxZoom, fitAllZoom };
  }

  if (tier === 'micro') {
    const fitAllZoom = computeFitAllZoom(bounds, viewport, {
      padX: 40,
      padTop: 36,
      padBottom: 68,
      minZoom: 0.18,
      maxZoom: 1.0,
    });
    return { minZoom, maxZoom, fitAllZoom };
  }

  const fitAllZoom = computeFitAllZoom(bounds, viewport, {
    padX: 36,
    padTop: 36,
    padBottom: 68,
    minZoom: 0.18,
    maxZoom: AUTO_ZOOM_THRESHOLDS.mapMaxFitZoom,
  });
  return { minZoom, maxZoom, fitAllZoom };
}

export function resolveMesoToMacroThreshold(
  mapFitAllZoom: number,
  mesoToMacroCoeff = 1,
): number {
  const base = Math.min(
    AUTO_ZOOM_THRESHOLDS.mesoToMacroMax,
    mapFitAllZoom * AUTO_ZOOM_THRESHOLDS.mesoToMacroFitFactor,
  );
  return base * mesoToMacroCoeff;
}

export function resolveAutoZoomThresholds(
  mapFitAllZoom: number,
  coeffs: ZoomTransitionCoefficients = DEFAULT_ZOOM_TRANSITION_COEFFICIENTS,
): EffectiveAutoZoomThresholds {
  return {
    macroToMeso: AUTO_ZOOM_THRESHOLDS.macroToMeso * coeffs.macroToMeso,
    mesoToMacro: resolveMesoToMacroThreshold(mapFitAllZoom, coeffs.mesoToMacro),
    mesoToMicro: AUTO_ZOOM_THRESHOLDS.mesoToMicro * coeffs.mesoToMicro,
    microToMeso: AUTO_ZOOM_THRESHOLDS.microToMeso * coeffs.microToMeso,
  };
}

/**
 * Pure discrete tier transition with wide hysteresis bands so zooming smoothly
 * transitions Macro <-> Meso <-> Micro without oscillation or premature snaps.
 * Single-section graphs (`canMacro = false`) stay within Meso <-> Micro.
 */
export function resolveNextAutoTier(
  zoom: number,
  currentTier: ZoomTier,
  mapFitAllZoom: number,
  canMacro = true,
  coeffs: ZoomTransitionCoefficients = DEFAULT_ZOOM_TRANSITION_COEFFICIENTS,
): ZoomTier {
  const t = resolveAutoZoomThresholds(mapFitAllZoom, coeffs);
  if (currentTier === 'macro') {
    if (!canMacro || zoom > t.macroToMeso) return 'meso';
    return 'macro';
  }
  if (currentTier === 'micro') {
    if (zoom < t.microToMeso) return 'meso';
    return 'micro';
  }
  if (canMacro && zoom < t.mesoToMacro) return 'macro';
  if (zoom > t.mesoToMicro) return 'micro';
  return 'meso';
}

function rectGeomSize(rect: { width: number; height: number }): number {
  return Math.sqrt(Math.max(1, rect.width) * Math.max(1, rect.height));
}

/**
 * Compute a target zoom for `nextTier` that preserves the on-screen area (sqrt(W * H))
 * of the anchored section or claim card across the tier boundary while keeping ample
 * hysteresis headroom inside `nextTier`.
 */
export function computeSizeMatchedTransitionZoom(params: {
  fromTier: ZoomTier;
  toTier: ZoomTier;
  currentZoom: number;
  fromLayout: ComputedMapLayout;
  toLayout: ComputedMapLayout;
  anchor: ViewportAnchor;
  mapFitAllZoom: number;
  overviewFitZoom: number;
  coeffs?: ZoomTransitionCoefficients;
}): number {
  const {
    fromTier,
    toTier,
    currentZoom,
    fromLayout,
    toLayout,
    anchor,
    mapFitAllZoom,
    overviewFitZoom,
    coeffs = DEFAULT_ZOOM_TRANSITION_COEFFICIENTS,
  } = params;
  const t = resolveAutoZoomThresholds(mapFitAllZoom, coeffs);
  const mesoDown = t.mesoToMacro;

  let fromRect: { width: number; height: number } | undefined;
  let toRect: { width: number; height: number } | undefined;

  if (fromTier !== 'macro' && toTier !== 'macro' && anchor.claimId) {
    fromRect = fromLayout.claims.find((c) => c.id === anchor.claimId);
    toRect = toLayout.claims.find((c) => c.id === anchor.claimId);
  }
  if ((!fromRect || !toRect) && anchor.clusterId) {
    fromRect = fromLayout.containers.find((c) => c.id === anchor.clusterId);
    toRect = toLayout.containers.find((c) => c.id === anchor.clusterId);
  }
  if ((!fromRect || !toRect) && fromLayout.containers[0] && toLayout.containers[0]) {
    fromRect = fromLayout.containers[0];
    toRect = toLayout.containers[0];
  }
  if ((!fromRect || !toRect) && fromLayout.claims[0] && toLayout.claims[0]) {
    fromRect = fromLayout.claims[0];
    toRect = toLayout.claims[0];
  }

  const ratio =
    fromRect && toRect ? rectGeomSize(fromRect) / Math.max(1, rectGeomSize(toRect)) : 1;
  const matched = currentZoom * ratio;

  if (fromTier === 'macro' && toTier === 'meso') {
    const safeLow = mesoDown * 1.08;
    const safeHigh = t.mesoToMicro * 0.92;
    if (safeLow >= safeHigh) {
      return clamp(
        (mesoDown + t.mesoToMicro) / 2,
        AUTO_ZOOM_THRESHOLDS.autoMinZoom,
        AUTO_ZOOM_THRESHOLDS.autoMaxZoom,
      );
    }
    const rawLow = Math.max(mesoDown * 1.65, 0.48);
    const rawHigh = Math.min(t.mesoToMicro * 0.56, 0.88);
    const low = rawLow <= rawHigh ? clamp(rawLow, safeLow, safeHigh) : safeLow;
    const high = rawLow <= rawHigh ? clamp(rawHigh, low, safeHigh) : safeHigh;
    return clamp(matched, low, high);
  }
  if (fromTier === 'meso' && toTier === 'macro') {
    const high = Math.max(
      AUTO_ZOOM_THRESHOLDS.autoMinZoom,
      Math.min(overviewFitZoom, t.macroToMeso * 0.72),
    );
    const low = Math.max(
      AUTO_ZOOM_THRESHOLDS.autoMinZoom,
      Math.min(high, Math.max(0.55, overviewFitZoom * 0.72)),
    );
    return clamp(matched, low, high);
  }
  if (fromTier === 'meso' && toTier === 'micro') {
    const microLow = Math.max(t.microToMeso * 1.15, Math.min(0.78, t.microToMeso * 1.45));
    const microHigh = Math.max(microLow, 1.08);
    return clamp(matched, microLow, microHigh);
  }
  if (fromTier === 'micro' && toTier === 'meso') {
    const safeLow = mesoDown * 1.08;
    const safeHigh = t.mesoToMicro * 0.92;
    if (safeLow >= safeHigh) {
      return clamp(
        (mesoDown + t.mesoToMicro) / 2,
        AUTO_ZOOM_THRESHOLDS.autoMinZoom,
        AUTO_ZOOM_THRESHOLDS.autoMaxZoom,
      );
    }
    const rawLow = Math.max(mesoDown * 1.65, 0.54);
    const rawHigh = Math.min(t.mesoToMicro * 0.74, 1.18);
    const low = rawLow <= rawHigh ? clamp(rawLow, safeLow, safeHigh) : safeLow;
    const high = rawLow <= rawHigh ? clamp(rawHigh, low, safeHigh) : safeHigh;
    return clamp(matched, low, high);
  }
  return clamp(matched, AUTO_ZOOM_THRESHOLDS.autoMinZoom, AUTO_ZOOM_THRESHOLDS.autoMaxZoom);
}

export function computeFitBoundsCamera(
  bounds: LayoutBounds,
  viewport: ViewportMetrics,
  opts: {
    padX: number;
    padTop: number;
    padBottom: number;
    minZoom: number;
    maxZoom: number;
  },
): ViewportTransform {
  const { width: availW, height: availH } = availableCanvasSize(viewport);
  const boxW = Math.max(1, bounds.maxX - bounds.minX);
  const boxH = Math.max(1, bounds.maxY - bounds.minY);
  const usableW = Math.max(200, availW - opts.padX * 2);
  const usableH = Math.max(180, availH - opts.padTop - opts.padBottom);

  const rawZoom = Math.min(usableW / boxW, usableH / boxH);
  const zoom = clamp(rawZoom, opts.minZoom, opts.maxZoom);
  const x = Math.round((availW - boxW * zoom) / 2 - bounds.minX * zoom);
  const renderedH = boxH * zoom;
  const y =
    renderedH <= usableH
      ? Math.round(opts.padTop + (usableH - renderedH) / 2 - bounds.minY * zoom)
      : Math.round(opts.padTop - bounds.minY * zoom);
  return { x, y, zoom };
}

export function computeModeFitCamera(
  tier: ZoomTier,
  layout: ComputedMapLayout,
  viewport: ViewportMetrics,
  opts?: { showMinimap?: boolean },
): ViewportTransform | null {
  if (!layout.bounds) return null;
  if (tier === 'macro') {
    return computeFitBoundsCamera(layout.bounds, viewport, {
      padX: 48,
      padTop: 36,
      padBottom: 68,
      minZoom: AUTO_ZOOM_THRESHOLDS.overviewMinFitZoom,
      maxZoom: AUTO_ZOOM_THRESHOLDS.overviewMaxFitZoom,
    });
  }
  if (tier === 'micro') {
    return computeFitBoundsCamera(layout.bounds, viewport, {
      padX: 40,
      padTop: 32,
      padBottom: opts?.showMinimap ? 104 : 68,
      minZoom: 0.2,
      maxZoom: 1.0,
    });
  }
  return computeFitBoundsCamera(layout.bounds, viewport, {
    padX: 36,
    padTop: 32,
    padBottom: opts?.showMinimap ? 104 : 68,
    minZoom: 0.18,
    maxZoom: 0.95,
  });
}

export function computeClusterFitCamera(
  container: LayoutContainerRect,
  viewport: ViewportMetrics,
): ViewportTransform {
  return computeFitBoundsCamera(
    {
      minX: container.x,
      minY: container.y,
      maxX: container.x + container.width,
      maxY: container.y + container.height,
    },
    viewport,
    {
      padX: 40,
      padTop: 36,
      padBottom: 68,
      minZoom: AUTO_ZOOM_THRESHOLDS.clusterFitMinZoom,
      maxZoom: AUTO_ZOOM_THRESHOLDS.clusterFitMaxZoom,
    },
  );
}

function viewportPointToWorld(
  screenX: number,
  screenY: number,
  transform: ViewportTransform,
): { x: number; y: number } {
  return {
    x: (screenX - transform.x) / transform.zoom,
    y: (screenY - transform.y) / transform.zoom,
  };
}

function viewportCenterWorld(
  transform: ViewportTransform,
  viewport: ViewportMetrics,
): { x: number; y: number } {
  const { width, height } = availableCanvasSize(viewport);
  return viewportPointToWorld(width / 2, height / 2, transform);
}

export function findClusterAtViewportCenter(
  transform: ViewportTransform,
  viewport: ViewportMetrics,
  containers: readonly LayoutContainerRect[],
): LayoutContainerRect | null {
  if (containers.length === 0) return null;
  const { x: cx, y: cy } = viewportCenterWorld(transform, viewport);
  for (const c of containers) {
    if (cx >= c.x && cx <= c.x + c.width && cy >= c.y && cy <= c.y + c.height) {
      return c;
    }
  }
  let best = containers[0];
  let bestDist = Infinity;
  for (const c of containers) {
    const mx = c.x + c.width / 2;
    const my = c.y + c.height / 2;
    const d = Math.hypot(mx - cx, my - cy);
    if (d < bestDist) {
      bestDist = d;
      best = c;
    }
  }
  return best;
}

export function captureViewportAnchor(
  transform: ViewportTransform,
  viewport: ViewportMetrics,
  layout: ComputedMapLayout,
  pointerLocal?: { x: number; y: number } | null,
): ViewportAnchor {
  const { width: availW, height: availH } = availableCanvasSize(viewport);
  const screenX = pointerLocal
    ? clamp(pointerLocal.x, 16, Math.max(16, availW - 16))
    : availW / 2;
  const screenY = pointerLocal
    ? clamp(pointerLocal.y, 16, Math.max(16, availH - 16))
    : availH / 2;
  const world = viewportPointToWorld(screenX, screenY, transform);

  const containerById = new Map(layout.containers.map((c) => [c.id, c]));

  let bestClaim: { id: string; parentId: string | null; x: number; y: number; width: number; height: number } | null = null;
  let bestClaimDist = Infinity;
  for (const cl of layout.claims) {
    const parent = cl.parentId ? containerById.get(cl.parentId) : undefined;
    const ax = (parent?.x ?? 0) + cl.x;
    const ay = (parent?.y ?? 0) + cl.y;
    const inside =
      world.x >= ax && world.x <= ax + cl.width && world.y >= ay && world.y <= ay + cl.height;
    if (inside) {
      return {
        clusterId: cl.parentId,
        claimId: cl.id,
        u: clamp((world.x - ax) / Math.max(1, cl.width), 0, 1),
        v: clamp((world.y - ay) / Math.max(1, cl.height), 0, 1),
        screenX,
        screenY,
      };
    }
    const d = Math.hypot(ax + cl.width / 2 - world.x, ay + cl.height / 2 - world.y);
    if (d < bestClaimDist) {
      bestClaimDist = d;
      bestClaim = { id: cl.id, parentId: cl.parentId, x: ax, y: ay, width: cl.width, height: cl.height };
    }
  }

  for (const c of layout.containers) {
    if (
      world.x >= c.x &&
      world.x <= c.x + c.width &&
      world.y >= c.y &&
      world.y <= c.y + c.height
    ) {
      return {
        clusterId: c.id,
        claimId: null,
        u: clamp((world.x - c.x) / Math.max(1, c.width), 0, 1),
        v: clamp((world.y - c.y) / Math.max(1, c.height), 0, 1),
        screenX,
        screenY,
      };
    }
  }

  if (bestClaim && layout.containers.length === 0) {
    return {
      clusterId: bestClaim.parentId,
      claimId: bestClaim.id,
      u: 0.5,
      v: 0.5,
      screenX,
      screenY,
    };
  }

  const nearestCluster = findClusterAtViewportCenter(transform, viewport, layout.containers);
  if (nearestCluster) {
    return {
      clusterId: nearestCluster.id,
      claimId: null,
      u: 0.5,
      v: 0.5,
      screenX,
      screenY,
    };
  }

  return {
    clusterId: null,
    claimId: bestClaim?.id ?? null,
    u: 0.5,
    v: 0.5,
    screenX,
    screenY,
  };
}

export function computeAnchoredCamera(
  anchor: ViewportAnchor,
  nextLayout: ComputedMapLayout,
  nextZoom: number,
  viewport: ViewportMetrics,
): ViewportTransform | null {
  const { width: availW, height: availH } = availableCanvasSize(viewport);
  const containerById = new Map(nextLayout.containers.map((c) => [c.id, c]));

  let targetX: number | null = null;
  let targetY: number | null = null;

  if (anchor.claimId) {
    const cl = nextLayout.claims.find((c) => c.id === anchor.claimId);
    if (cl) {
      const parent = cl.parentId ? containerById.get(cl.parentId) : undefined;
      targetX = (parent?.x ?? 0) + cl.x + cl.width * anchor.u;
      targetY = (parent?.y ?? 0) + cl.y + cl.height * anchor.v;
    }
  }

  if (targetX === null && anchor.clusterId) {
    const c = containerById.get(anchor.clusterId);
    if (c) {
      targetX = c.x + c.width * anchor.u;
      targetY = c.y + c.height * anchor.v;
    }
  }

  if (targetX === null || targetY === null) {
    if (!nextLayout.bounds) return null;
    targetX = (nextLayout.bounds.minX + nextLayout.bounds.maxX) / 2;
    targetY = (nextLayout.bounds.minY + nextLayout.bounds.maxY) / 2;
  }

  let x = anchor.screenX - targetX * nextZoom;
  let y = anchor.screenY - targetY * nextZoom;

  if (nextLayout.bounds) {
    const margin = 120;
    const minWorldScreenX = nextLayout.bounds.minX * nextZoom + x;
    const maxWorldScreenX = nextLayout.bounds.maxX * nextZoom + x;
    const minWorldScreenY = nextLayout.bounds.minY * nextZoom + y;
    const maxWorldScreenY = nextLayout.bounds.maxY * nextZoom + y;

    if (maxWorldScreenX < margin) {
      x += margin - maxWorldScreenX;
    } else if (minWorldScreenX > availW - margin) {
      x -= minWorldScreenX - (availW - margin);
    }

    if (maxWorldScreenY < margin) {
      y += margin - maxWorldScreenY;
    } else if (minWorldScreenY > availH - margin) {
      y -= minWorldScreenY - (availH - margin);
    }
  }

  return {
    x: Math.round(x),
    y: Math.round(y),
    zoom: nextZoom,
  };
}

export function computeMicroFocusCamera(
  layout: ComputedMapLayout,
  transform: ViewportTransform,
  viewport: ViewportMetrics,
  opts: {
    selectedNodeId: string | null;
    focusedClusterId: string | null;
    targetZoom?: number;
  },
): ViewportTransform | null {
  if (layout.containers.length === 0 && layout.claims.length === 0) return null;

  const { width: availW, height: availH } = availableCanvasSize(viewport);
  const containerById = new Map(layout.containers.map((c) => [c.id, c]));
  const claimById = new Map(layout.claims.map((c) => [c.id, c]));
  const center = viewportCenterWorld(transform, viewport);

  const absCenterOf = (claim: (typeof layout.claims)[number]) => {
    const parent = claim.parentId ? containerById.get(claim.parentId) : undefined;
    return {
      cx: (parent?.x ?? 0) + claim.x + claim.width / 2,
      cy: (parent?.y ?? 0) + claim.y + claim.height / 2,
      parent,
    };
  };

  const closestClaimIn = (candidates: typeof layout.claims) => {
    let best: (typeof layout.claims)[number] | undefined;
    let bestDist = Infinity;
    for (const cl of candidates) {
      const { cx, cy } = absCenterOf(cl);
      const d = Math.hypot(cx - center.x, cy - center.y);
      if (d < bestDist) {
        bestDist = d;
        best = cl;
      }
    }
    return best;
  };

  let focalClaim = opts.selectedNodeId ? claimById.get(opts.selectedNodeId) : undefined;

  if (!focalClaim && layout.containers.length > 0) {
    const activeContainer =
      (opts.focusedClusterId ? containerById.get(opts.focusedClusterId) : undefined) ??
      findClusterAtViewportCenter(transform, viewport, layout.containers);

    if (activeContainer) {
      const clusterClaims = layout.claims.filter((cl) => cl.parentId === activeContainer.id);
      if (clusterClaims.length > 0) {
        focalClaim =
          activeContainer.summary.nodeIds
            .map((nid) => claimById.get(nid))
            .find((cl) => cl !== undefined) ?? closestClaimIn(clusterClaims);
      }
    }
  }

  if (!focalClaim && layout.claims.length > 0) {
    focalClaim = closestClaimIn(layout.claims) ?? layout.claims[0];
  }

  const zoom = opts.targetZoom ?? AUTO_ZOOM_THRESHOLDS.microTargetZoom;
  let cx: number;
  let cy: number;
  if (focalClaim) {
    const pos = absCenterOf(focalClaim);
    cx = pos.cx;
    cy = pos.cy;
    if (!opts.selectedNodeId && pos.parent) {
      const parentCenterX = pos.parent.x + pos.parent.width / 2;
      cx += clamp((parentCenterX - cx) * 0.35, -160, 160);
    }
  } else {
    const active =
      (opts.focusedClusterId ? containerById.get(opts.focusedClusterId) : undefined) ??
      findClusterAtViewportCenter(transform, viewport, layout.containers) ??
      layout.containers[0];
    cx = active.x + active.width / 2;
    cy = active.y + active.height / 2;
  }

  return {
    x: Math.round(availW / 2 - cx * zoom),
    y: Math.round(availH / 2 - cy * zoom),
    zoom,
  };
}

export function computeInspectorSafePan(
  claimAbsRect: { x: number; y: number; width: number; height: number },
  current: ViewportTransform,
  shellWidth: number,
  inspectorWidth: number,
): ViewportTransform | null {
  if (inspectorWidth <= 0) return null;
  const { width: availW } = availableCanvasSize({ shellWidth, height: 260, inspectorWidth });
  const margin = 24;
  const screenLeft = claimAbsRect.x * current.zoom + current.x;
  const screenRight = (claimAbsRect.x + claimAbsRect.width) * current.zoom + current.x;

  if (screenRight <= availW - margin) {
    return null;
  }

  const cardScreenW = claimAbsRect.width * current.zoom;
  let shiftX = availW - margin - screenRight;
  if (cardScreenW <= availW - margin * 2) {
    if (screenLeft + shiftX < margin) {
      shiftX = margin - screenLeft;
    }
  } else {
    const desiredLeft = (availW - cardScreenW) / 2;
    shiftX = desiredLeft - screenLeft;
  }

  return {
    x: Math.round(current.x + shiftX),
    y: current.y,
    zoom: current.zoom,
  };
}
