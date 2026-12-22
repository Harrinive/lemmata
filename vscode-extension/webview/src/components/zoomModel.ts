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

export const AUTO_ZOOM_THRESHOLDS = {
  macroToMeso: 1.48,
  mesoToMacroMax: 0.30,
  mesoToMacroFitFactor: 0.78,
  mesoToMicro: 1.62,
  microToMeso: 0.54,
  overviewMinFitZoom: 0.5,
  overviewMaxFitZoom: 1.0,
  mapMaxFitZoom: 0.74,
  clusterFitMinZoom: 0.65,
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
  const padTop = opts?.padTop ?? 52;
  const padBottom = opts?.padBottom ?? 48;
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
      padTop: 40,
      padBottom: 58,
      minZoom: AUTO_ZOOM_THRESHOLDS.overviewMinFitZoom,
      maxZoom: AUTO_ZOOM_THRESHOLDS.overviewMaxFitZoom,
    });
    return { minZoom, maxZoom, fitAllZoom };
  }

  if (tier === 'micro') {
    const fitAllZoom = computeFitAllZoom(bounds, viewport, {
      padX: 40,
      padTop: 56,
      padBottom: 56,
      minZoom: 0.18,
      maxZoom: 1.0,
    });
    return { minZoom, maxZoom, fitAllZoom };
  }

  const fitAllZoom = computeFitAllZoom(bounds, viewport, {
    padX: 32,
    padTop: 54,
    padBottom: 44,
    minZoom: 0.18,
    maxZoom: AUTO_ZOOM_THRESHOLDS.mapMaxFitZoom,
  });
  return { minZoom, maxZoom, fitAllZoom };
}

export function resolveMesoToMacroThreshold(mapFitAllZoom: number): number {
  return Math.min(
    AUTO_ZOOM_THRESHOLDS.mesoToMacroMax,
    mapFitAllZoom * AUTO_ZOOM_THRESHOLDS.mesoToMacroFitFactor,
  );
}

/**
 * Pure discrete tier transition with wide hysteresis bands so zooming smoothly
 * transitions Macro <-> Meso <-> Micro without oscillation or premature snaps.
 */
export function resolveNextAutoTier(
  zoom: number,
  currentTier: ZoomTier,
  mapFitAllZoom: number,
): ZoomTier {
  if (currentTier === 'macro') {
    if (zoom > AUTO_ZOOM_THRESHOLDS.macroToMeso) return 'meso';
    return 'macro';
  }
  if (currentTier === 'micro') {
    if (zoom < AUTO_ZOOM_THRESHOLDS.microToMeso) return 'meso';
    return 'micro';
  }
  const mesoDown = resolveMesoToMacroThreshold(mapFitAllZoom);
  if (zoom < mesoDown) return 'macro';
  if (zoom > AUTO_ZOOM_THRESHOLDS.mesoToMicro) return 'micro';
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
}): number {
  const { fromTier, toTier, currentZoom, fromLayout, toLayout, anchor, mapFitAllZoom, overviewFitZoom } =
    params;
  const mesoDown = resolveMesoToMacroThreshold(mapFitAllZoom);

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

  const ratio =
    fromRect && toRect ? rectGeomSize(fromRect) / Math.max(1, rectGeomSize(toRect)) : 1;
  const matched = currentZoom * ratio;

  if (fromTier === 'macro' && toTier === 'meso') {
    const low = Math.max(mesoDown * 1.65, 0.48);
    const high = Math.min(AUTO_ZOOM_THRESHOLDS.mesoToMicro * 0.56, 0.88);
    return clamp(matched, low, Math.max(low, high));
  }
  if (fromTier === 'meso' && toTier === 'macro') {
    const high = Math.min(overviewFitZoom, AUTO_ZOOM_THRESHOLDS.macroToMeso * 0.72);
    const low = Math.min(high, Math.max(0.55, overviewFitZoom * 0.72));
    return clamp(matched, low, high);
  }
  if (fromTier === 'meso' && toTier === 'micro') {
    return clamp(matched, 0.78, 1.08);
  }
  if (fromTier === 'micro' && toTier === 'meso') {
    const low = Math.max(mesoDown * 1.65, 0.54);
    const high = Math.min(AUTO_ZOOM_THRESHOLDS.mesoToMicro * 0.74, 1.18);
    return clamp(matched, low, Math.max(low, high));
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

export function computeOverviewFitCamera(
  layout: ComputedMapLayout,
  viewport: ViewportMetrics,
): ViewportTransform | null {
  if (!layout.bounds) return null;
  return computeFitBoundsCamera(layout.bounds, viewport, {
    padX: 48,
    padTop: 40,
    padBottom: 58,
    minZoom: AUTO_ZOOM_THRESHOLDS.overviewMinFitZoom,
    maxZoom: AUTO_ZOOM_THRESHOLDS.overviewMaxFitZoom,
  });
}

export function computeMapFitCamera(
  layout: ComputedMapLayout,
  viewport: ViewportMetrics,
  opts?: { showMinimap?: boolean },
): ViewportTransform | null {
  if (!layout.bounds) return null;
  return computeFitBoundsCamera(layout.bounds, viewport, {
    padX: 32,
    padTop: 54,
    padBottom: opts?.showMinimap ? 92 : 58,
    minZoom: 0.18,
    maxZoom: AUTO_ZOOM_THRESHOLDS.mapMaxFitZoom,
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
      padTop: 56,
      padBottom: 44,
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
  const safeZoom = Math.max(0.05, transform.zoom);
  return {
    x: (screenX - transform.x) / safeZoom,
    y: (screenY - transform.y) / safeZoom,
  };
}

function viewportCenterWorld(
  transform: ViewportTransform,
  viewport: ViewportMetrics,
): { x: number; y: number } {
  const { width: availW, height: availH } = availableCanvasSize(viewport);
  return viewportPointToWorld(availW / 2, availH / 2, transform);
}

export function findClusterAtPoint(
  worldX: number,
  worldY: number,
  containers: LayoutContainerRect[],
): LayoutContainerRect | null {
  if (containers.length === 0) return null;

  for (const c of containers) {
    if (
      worldX >= c.x &&
      worldX <= c.x + c.width &&
      worldY >= c.y &&
      worldY <= c.y + c.height
    ) {
      return c;
    }
  }

  let best = containers[0];
  let bestBorderDist = Infinity;
  let bestCenterDist = Infinity;
  for (const c of containers) {
    const clampedX = clamp(worldX, c.x, c.x + c.width);
    const clampedY = clamp(worldY, c.y, c.y + c.height);
    const borderDist = Math.hypot(worldX - clampedX, worldY - clampedY);
    const centerDist = Math.hypot(
      worldX - (c.x + c.width / 2),
      worldY - (c.y + c.height / 2),
    );
    if (
      borderDist < bestBorderDist - 0.5 ||
      (Math.abs(borderDist - bestBorderDist) <= 0.5 && centerDist < bestCenterDist)
    ) {
      best = c;
      bestBorderDist = borderDist;
      bestCenterDist = centerDist;
    }
  }
  return best;
}

export function findClusterAtViewportCenter(
  transform: ViewportTransform,
  viewport: ViewportMetrics,
  containers: LayoutContainerRect[],
): LayoutContainerRect | null {
  const center = viewportCenterWorld(transform, viewport);
  return findClusterAtPoint(center.x, center.y, containers);
}

/**
 * Capture which claim or section sits under the pointer (or viewport center) and its
 * normalized (u, v) coordinate BEFORE a discrete tier snap so the next layout stays anchored.
 */
export function captureViewportAnchor(
  transform: ViewportTransform,
  viewport: ViewportMetrics,
  layout: ComputedMapLayout,
  pointerScreen?: { x: number; y: number } | null,
): ViewportAnchor {
  const { width: availW, height: availH } = availableCanvasSize(viewport);
  const hasPointer =
    pointerScreen !== null &&
    pointerScreen !== undefined &&
    pointerScreen.x >= 0 &&
    pointerScreen.x <= availW &&
    pointerScreen.y >= 0 &&
    pointerScreen.y <= availH;
  const screenX = hasPointer ? pointerScreen.x : availW / 2;
  const screenY = hasPointer ? pointerScreen.y : availH / 2;
  const world = viewportPointToWorld(screenX, screenY, transform);

  const containerById = new Map(layout.containers.map((c) => [c.id, c]));

  if (layout.claims.length > 0) {
    let bestClaim: (typeof layout.claims)[number] | null = null;
    let bestDist = Infinity;
    for (const cl of layout.claims) {
      const parent = cl.parentId ? containerById.get(cl.parentId) : undefined;
      const ax = (parent?.x ?? 0) + cl.x;
      const ay = (parent?.y ?? 0) + cl.y;
      if (
        world.x >= ax &&
        world.x <= ax + cl.width &&
        world.y >= ay &&
        world.y <= ay + cl.height
      ) {
        return {
          clusterId: cl.parentId,
          claimId: cl.id,
          u: clamp((world.x - ax) / Math.max(1, cl.width), 0, 1),
          v: clamp((world.y - ay) / Math.max(1, cl.height), 0, 1),
          screenX,
          screenY,
        };
      }
      const cx = clamp(world.x, ax, ax + cl.width);
      const cy = clamp(world.y, ay, ay + cl.height);
      const d = Math.hypot(world.x - cx, world.y - cy);
      if (d < bestDist) {
        bestDist = d;
        bestClaim = cl;
      }
    }
    if (bestClaim && bestDist <= 42) {
      const parent = bestClaim.parentId ? containerById.get(bestClaim.parentId) : undefined;
      const ax = (parent?.x ?? 0) + bestClaim.x;
      const ay = (parent?.y ?? 0) + bestClaim.y;
      return {
        clusterId: bestClaim.parentId,
        claimId: bestClaim.id,
        u: clamp((world.x - ax) / Math.max(1, bestClaim.width), 0, 1),
        v: clamp((world.y - ay) / Math.max(1, bestClaim.height), 0, 1),
        screenX,
        screenY,
      };
    }
  }

  const cluster = findClusterAtPoint(world.x, world.y, layout.containers);
  if (cluster) {
    return {
      clusterId: cluster.id,
      claimId: null,
      u: clamp((world.x - cluster.x) / Math.max(1, cluster.width), 0, 1),
      v: clamp((world.y - cluster.y) / Math.max(1, cluster.height), 0, 1),
      screenX,
      screenY,
    };
  }

  if (layout.bounds) {
    const bw = Math.max(1, layout.bounds.maxX - layout.bounds.minX);
    const bh = Math.max(1, layout.bounds.maxY - layout.bounds.minY);
    return {
      clusterId: null,
      claimId: null,
      u: clamp((world.x - layout.bounds.minX) / bw, 0, 1),
      v: clamp((world.y - layout.bounds.minY) / bh, 0, 1),
      screenX,
      screenY,
    };
  }

  return { clusterId: null, claimId: null, u: 0.5, v: 0.5, screenX, screenY };
}

/**
 * Place the captured claim or section at the same (screenX, screenY) in `nextLayout`,
 * clamped gently so the canvas always keeps content comfortably inside the viewport.
 */
export function computeAnchoredCamera(
  nextLayout: ComputedMapLayout,
  anchor: ViewportAnchor,
  viewport: ViewportMetrics,
  nextZoom: number,
): ViewportTransform {
  const { width: availW, height: availH } = availableCanvasSize(viewport);
  const containerById = new Map(nextLayout.containers.map((c) => [c.id, c]));

  let targetX: number | null = null;
  let targetY: number | null = null;

  if (anchor.claimId) {
    const cl = nextLayout.claims.find((c) => c.id === anchor.claimId);
    if (cl) {
      const parent = cl.parentId ? containerById.get(cl.parentId) : undefined;
      targetX = (parent?.x ?? 0) + cl.x + anchor.u * cl.width;
      targetY = (parent?.y ?? 0) + cl.y + anchor.v * cl.height;
    }
  }

  if (targetX === null && anchor.clusterId) {
    const c = containerById.get(anchor.clusterId);
    if (c) {
      targetX = c.x + anchor.u * c.width;
      targetY = c.y + anchor.v * c.height;
    }
  }

  if (targetX === null && nextLayout.bounds) {
    const bw = Math.max(1, nextLayout.bounds.maxX - nextLayout.bounds.minX);
    const bh = Math.max(1, nextLayout.bounds.maxY - nextLayout.bounds.minY);
    targetX = nextLayout.bounds.minX + anchor.u * bw;
    targetY = nextLayout.bounds.minY + anchor.v * bh;
  }

  if (targetX === null || targetY === null) {
    return { x: 0, y: 0, zoom: nextZoom };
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
  if (layout.containers.length === 0) return null;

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

  if (!focalClaim) {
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
