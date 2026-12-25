import type { MapViewMode } from '../types';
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
export const MAP_MAX_ZOOM = 4.0;
export const DETAILED_FOCUS_ZOOM = 0.96;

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
  mode: MapViewMode,
  layout: ComputedMapLayout,
  viewport: ViewportMetrics,
  opts?: { showMinimap?: boolean },
): ViewportTransform | null {
  if (!layout.bounds) return null;
  if (mode === 'sections') {
    return computeFitBoundsCamera(layout.bounds, viewport, {
      padX: 48,
      padTop: 36,
      padBottom: 68,
      minZoom: 0.45,
      maxZoom: 1.0,
    });
  }
  if (mode === 'detailed') {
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
      minZoom: 0.55,
      maxZoom: 1.15,
    },
  );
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
