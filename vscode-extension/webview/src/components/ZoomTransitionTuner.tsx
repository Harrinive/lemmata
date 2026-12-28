import { useStore } from '@xyflow/react';
import {
  memo,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from 'react';

import type { DetailMode, WorkbenchTransport, ZoomTier } from '../types';
import {
  AUTO_ZOOM_THRESHOLDS,
  DEFAULT_ZOOM_TRANSITION_COEFFICIENTS,
  clamp,
  resolveAutoZoomThresholds,
  type ZoomTransitionCoefficients,
} from './zoomModel';

/**
 * Archived developer tuner for dialing in Knowledge Map auto-zoom transition
 * coefficients. Hidden by default; summon with Alt+Shift+Z in Knowledge Map,
 * `?zoomTuner=1` in standalone view, or `localStorage['lemmata.debugZoomTuner'] = '1'`.
 */

const LEGACY_STORAGE_KEY = 'lemmata.tempZoomTransitionCoeffs.v1';
const STORAGE_KEY = 'lemmata.zoomTransitionCoeffs.v2';
const TUNER_VISIBLE_STORAGE_KEY = 'lemmata.debugZoomTuner';

function formatThreshold(value: number): string {
  return Math.abs(value * 100 - Math.round(value * 100)) < 1e-6
    ? value.toFixed(2)
    : value.toFixed(3);
}

interface SliderSpec {
  key: keyof ZoomTransitionCoefficients;
  label: string;
  op: '>' | '<';
  min: number;
  max: number;
  step: number;
  formula: string;
  activeInTier: ZoomTier;
  requiresMacro?: boolean;
}

const SLIDER_SPECS: readonly SliderSpec[] = [
  {
    key: 'macroToMeso',
    label: 'Macro → Meso',
    op: '>',
    min: 0.3,
    max: 2.0,
    step: 0.01,
    formula: `k × ${formatThreshold(AUTO_ZOOM_THRESHOLDS.macroToMeso)}`,
    activeInTier: 'macro',
    requiresMacro: true,
  },
  {
    key: 'mesoToMacro',
    label: 'Meso → Macro',
    op: '<',
    min: 0.3,
    max: 3.0,
    step: 0.01,
    formula: `k × min(${formatThreshold(AUTO_ZOOM_THRESHOLDS.mesoToMacroMax)}, ${formatThreshold(AUTO_ZOOM_THRESHOLDS.mesoToMacroFitFactor)}·fit)`,
    activeInTier: 'meso',
    requiresMacro: true,
  },
  {
    key: 'mesoToMicro',
    label: 'Meso → Micro',
    op: '>',
    min: 0.3,
    max: 2.0,
    step: 0.01,
    formula: `k × ${formatThreshold(AUTO_ZOOM_THRESHOLDS.mesoToMicro)}`,
    activeInTier: 'meso',
  },
  {
    key: 'microToMeso',
    label: 'Micro → Meso',
    op: '<',
    min: 0.3,
    max: 2.5,
    step: 0.01,
    formula: `k × ${formatThreshold(AUTO_ZOOM_THRESHOLDS.microToMeso)}`,
    activeInTier: 'micro',
  },
];

const SLIDER_BOUNDS: Record<keyof ZoomTransitionCoefficients, { min: number; max: number }> = {
  macroToMeso: { min: 0.3, max: 2.0 },
  mesoToMacro: { min: 0.3, max: 3.0 },
  mesoToMicro: { min: 0.3, max: 2.0 },
  microToMeso: { min: 0.3, max: 2.5 },
};

function sanitizeCoeff(raw: unknown, key: keyof ZoomTransitionCoefficients): number {
  if (typeof raw !== 'number' || !Number.isFinite(raw)) {
    return DEFAULT_ZOOM_TRANSITION_COEFFICIENTS[key];
  }
  const { min, max } = SLIDER_BOUNDS[key];
  return Math.round(clamp(raw, min, max) * 100) / 100;
}

export function isZoomTunerInitiallyEnabled(): boolean {
  try {
    window.localStorage.removeItem(LEGACY_STORAGE_KEY);
  } catch {
    // Ignore storage errors in restricted webviews.
  }
  try {
    const params = new URLSearchParams(window.location.search);
    const q = params.get('zoomTuner');
    if (q === '1' || q === 'true') return true;
  } catch {
    // Ignore URL parsing errors.
  }
  try {
    return window.localStorage.getItem(TUNER_VISIBLE_STORAGE_KEY) === '1';
  } catch {
    return false;
  }
}

export function saveZoomTunerEnabled(enabled: boolean): void {
  try {
    if (enabled) {
      window.localStorage.setItem(TUNER_VISIBLE_STORAGE_KEY, '1');
    } else {
      window.localStorage.removeItem(TUNER_VISIBLE_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors in restricted webviews.
  }
}

export function loadStoredZoomCoeffs(): ZoomTransitionCoefficients {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_ZOOM_TRANSITION_COEFFICIENTS };
    const parsed = JSON.parse(raw) as Partial<ZoomTransitionCoefficients> | null;
    if (!parsed || typeof parsed !== 'object') {
      return { ...DEFAULT_ZOOM_TRANSITION_COEFFICIENTS };
    }
    return {
      macroToMeso: sanitizeCoeff(parsed.macroToMeso, 'macroToMeso'),
      mesoToMacro: sanitizeCoeff(parsed.mesoToMacro, 'mesoToMacro'),
      mesoToMicro: sanitizeCoeff(parsed.mesoToMicro, 'mesoToMicro'),
      microToMeso: sanitizeCoeff(parsed.microToMeso, 'microToMeso'),
    };
  } catch {
    return { ...DEFAULT_ZOOM_TRANSITION_COEFFICIENTS };
  }
}

export function saveStoredZoomCoeffs(coeffs: ZoomTransitionCoefficients): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(coeffs));
  } catch {
    // Ignore storage errors in restricted webviews.
  }
}

function tierLabel(tier: ZoomTier): string {
  if (tier === 'macro') return 'Macro';
  if (tier === 'micro') return 'Micro';
  return 'Meso';
}

export interface ZoomTransitionTunerProps {
  coeffs: ZoomTransitionCoefficients;
  onChangeCoeffs: (next: ZoomTransitionCoefficients) => void;
  effectiveMode: ZoomTier;
  detailMode: DetailMode;
  canMacro: boolean;
  mapFitAllZoom: number;
  canvasSize: { width: number; height: number };
  transport: WorkbenchTransport;
  onEnableAutoMode: () => void;
  onClose: () => void;
}

export const ZoomTransitionTuner = memo(function ZoomTransitionTuner({
  coeffs,
  onChangeCoeffs,
  effectiveMode,
  detailMode,
  canMacro,
  mapFitAllZoom,
  canvasSize,
  transport,
  onEnableAutoMode,
  onClose,
}: ZoomTransitionTunerProps) {
  const liveZoom = useStore((s) => s.transform[2]);
  const [collapsed, setCollapsed] = useState(false);
  const [copied, setCopied] = useState(false);
  const [dragPos, setDragPos] = useState<{ left: number; top: number } | null>(null);
  const panelRef = useRef<HTMLElement | null>(null);
  const dragStateRef = useRef<{
    pointerId: number;
    startClientX: number;
    startClientY: number;
    startLeft: number;
    startTop: number;
    moved: boolean;
  } | null>(null);
  const copiedTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copiedTimerRef.current !== null) {
        window.clearTimeout(copiedTimerRef.current);
      }
    };
  }, []);

  // Keep a user-dragged tuner inside the canvas if the window shrinks.
  useEffect(() => {
    if (!dragPos || !panelRef.current || canvasSize.width <= 0 || canvasSize.height <= 0) return;
    const rect = panelRef.current.getBoundingClientRect();
    const maxLeft = Math.max(8, canvasSize.width - rect.width - 8);
    const maxTop = Math.max(8, canvasSize.height - rect.height - 8);
    const nextLeft = clamp(dragPos.left, 8, maxLeft);
    const nextTop = clamp(dragPos.top, 8, maxTop);
    if (nextLeft !== dragPos.left || nextTop !== dragPos.top) {
      setDragPos({ left: nextLeft, top: nextTop });
    }
  }, [canvasSize.width, canvasSize.height, collapsed, dragPos]);

  const effective = useMemo(
    () => resolveAutoZoomThresholds(mapFitAllZoom, coeffs),
    [mapFitAllZoom, coeffs],
  );

  const isModified = useMemo(
    () =>
      Math.abs(coeffs.macroToMeso - 1) > 1e-4 ||
      Math.abs(coeffs.mesoToMacro - 1) > 1e-4 ||
      Math.abs(coeffs.mesoToMicro - 1) > 1e-4 ||
      Math.abs(coeffs.microToMeso - 1) > 1e-4,
    [coeffs],
  );

  const hasMesoOverlap = canMacro && effective.mesoToMacro >= effective.mesoToMicro;

  const handleSliderChange = useCallback(
    (key: keyof ZoomTransitionCoefficients, rawValue: string) => {
      const parsed = Number.parseFloat(rawValue);
      if (!Number.isFinite(parsed)) return;
      onChangeCoeffs({
        ...coeffs,
        [key]: sanitizeCoeff(parsed, key),
      });
    },
    [coeffs, onChangeCoeffs],
  );

  const handleResetOne = useCallback(
    (key: keyof ZoomTransitionCoefficients) => {
      onChangeCoeffs({
        ...coeffs,
        [key]: DEFAULT_ZOOM_TRANSITION_COEFFICIENTS[key],
      });
    },
    [coeffs, onChangeCoeffs],
  );

  const handleResetAll = useCallback(() => {
    onChangeCoeffs({ ...DEFAULT_ZOOM_TRANSITION_COEFFICIENTS });
  }, [onChangeCoeffs]);

  const handleCopy = useCallback(async () => {
    const lines = [
      'Zoom transition coefficients:',
      `  macroToMeso = ${coeffs.macroToMeso.toFixed(2)}  (effective > ${effective.macroToMeso.toFixed(2)}, base ${formatThreshold(AUTO_ZOOM_THRESHOLDS.macroToMeso)})`,
      `  mesoToMacro = ${coeffs.mesoToMacro.toFixed(2)}  (effective < ${effective.mesoToMacro.toFixed(2)}, base min(${formatThreshold(AUTO_ZOOM_THRESHOLDS.mesoToMacroMax)}, ${formatThreshold(AUTO_ZOOM_THRESHOLDS.mesoToMacroFitFactor)} * fitAll), fitAll = ${mapFitAllZoom.toFixed(2)})`,
      `  mesoToMicro = ${coeffs.mesoToMicro.toFixed(2)}  (effective > ${effective.mesoToMicro.toFixed(2)}, base ${formatThreshold(AUTO_ZOOM_THRESHOLDS.mesoToMicro)})`,
      `  microToMeso = ${coeffs.microToMeso.toFixed(2)}  (effective < ${effective.microToMeso.toFixed(2)}, base ${formatThreshold(AUTO_ZOOM_THRESHOLDS.microToMeso)})`,
      `  viewport = ${Math.round(canvasSize.width)}x${Math.round(canvasSize.height)}, dpr = ${typeof window !== 'undefined' ? window.devicePixelRatio : 1}`,
    ];
    const ok = await transport.copyText(lines.join('\n'));
    if (ok) {
      setCopied(true);
      if (copiedTimerRef.current !== null) {
        window.clearTimeout(copiedTimerRef.current);
      }
      copiedTimerRef.current = window.setTimeout(() => {
        setCopied(false);
        copiedTimerRef.current = null;
      }, 1600);
    }
  }, [coeffs, effective, mapFitAllZoom, canvasSize.width, canvasSize.height, transport]);

  const handleHeaderPointerDown = useCallback((ev: ReactPointerEvent<HTMLDivElement>) => {
    if (ev.button !== 0) return;
    if ((ev.target as HTMLElement | null)?.closest('button')) return;
    const panelEl = panelRef.current;
    const parentEl = panelEl?.offsetParent as HTMLElement | null;
    if (!panelEl || !parentEl) return;

    const panelRect = panelEl.getBoundingClientRect();
    const parentRect = parentEl.getBoundingClientRect();
    const startLeft = panelRect.left - parentRect.left;
    const startTop = panelRect.top - parentRect.top;

    ev.currentTarget.setPointerCapture(ev.pointerId);
    dragStateRef.current = {
      pointerId: ev.pointerId,
      startClientX: ev.clientX,
      startClientY: ev.clientY,
      startLeft,
      startTop,
      moved: false,
    };
  }, []);

  const handleHeaderPointerMove = useCallback((ev: ReactPointerEvent<HTMLDivElement>) => {
    const state = dragStateRef.current;
    if (!state || state.pointerId !== ev.pointerId) return;
    const panelEl = panelRef.current;
    const parentEl = panelEl?.offsetParent as HTMLElement | null;
    if (!panelEl || !parentEl) return;

    const dx = ev.clientX - state.startClientX;
    const dy = ev.clientY - state.startClientY;
    if (!state.moved && Math.hypot(dx, dy) < 3) return;
    state.moved = true;

    const maxLeft = Math.max(8, parentEl.clientWidth - panelEl.offsetWidth - 8);
    const maxTop = Math.max(8, parentEl.clientHeight - panelEl.offsetHeight - 8);
    setDragPos({
      left: Math.round(clamp(state.startLeft + dx, 8, maxLeft)),
      top: Math.round(clamp(state.startTop + dy, 8, maxTop)),
    });
  }, []);

  const handleHeaderPointerUp = useCallback((ev: ReactPointerEvent<HTMLDivElement>) => {
    const state = dragStateRef.current;
    if (!state || state.pointerId !== ev.pointerId) return;
    dragStateRef.current = null;
    if (ev.currentTarget.hasPointerCapture(ev.pointerId)) {
      ev.currentTarget.releasePointerCapture(ev.pointerId);
    }
  }, []);

  const posStyle = dragPos
    ? { left: `${dragPos.left}px`, top: `${dragPos.top}px`, right: 'auto' }
    : undefined;

  return (
    <aside
      ref={panelRef}
      className={`wb-zoom-tuner ${collapsed ? 'is-collapsed' : ''} ${dragPos ? 'is-dragged' : ''}`}
      style={posStyle}
      aria-label="Zoom transition tuner"
      data-testid="zoom-transition-tuner"
      onPointerDown={(e) => e.stopPropagation()}
      onMouseDown={(e) => e.stopPropagation()}
      onWheel={(e) => e.stopPropagation()}
    >
      <div
        className="wb-zoom-tuner-head"
        title="Drag to move · double-click to snap back to top-right"
        onPointerDown={handleHeaderPointerDown}
        onPointerMove={handleHeaderPointerMove}
        onPointerUp={handleHeaderPointerUp}
        onPointerCancel={handleHeaderPointerUp}
        onDoubleClick={() => setDragPos(null)}
      >
        <div className="wb-zoom-tuner-title-group">
          <span className="wb-zoom-tuner-grip" aria-hidden="true">
            ⋮⋮
          </span>
          <span className="wb-zoom-tuner-title">Zoom Tuner</span>
          {collapsed ? (
            <span className="wb-zoom-tuner-compact-meta wb-num">
              {tierLabel(effectiveMode)} {liveZoom.toFixed(2)}×
            </span>
          ) : (
            <span className="wb-zoom-tuner-badge">DEV</span>
          )}
        </div>
        <div className="wb-zoom-tuner-actions">
          <button
            type="button"
            className="wb-zoom-tuner-icon-btn"
            aria-label={collapsed ? 'Expand zoom tuner' : 'Collapse zoom tuner'}
            title={collapsed ? 'Expand' : 'Collapse'}
            onClick={() => setCollapsed((v) => !v)}
          >
            {collapsed ? '+' : '−'}
          </button>
          <button
            type="button"
            className="wb-zoom-tuner-icon-btn"
            aria-label="Hide zoom tuner"
            title="Hide tuner (Alt+Shift+Z to reopen)"
            onClick={onClose}
          >
            ×
          </button>
        </div>
      </div>

      {!collapsed && (
        <div className="wb-zoom-tuner-body">
          <div className="wb-zoom-tuner-telemetry wb-num">
            <span className="wb-zoom-tuner-chip">
              <span className={`wb-zoom-tuner-dot ${detailMode === 'auto' ? 'is-auto' : ''}`} />
              {detailMode === 'auto' ? 'Auto' : 'Pinned'} · {tierLabel(effectiveMode)}
            </span>
            <span className="wb-zoom-tuner-readout">
              zoom <strong>{liveZoom.toFixed(2)}×</strong>
            </span>
            <span className="wb-zoom-tuner-readout" title="Meso fit-all zoom for current window & graph">
              fit <strong>{mapFitAllZoom.toFixed(2)}×</strong>
            </span>
          </div>

          {detailMode !== 'auto' && (
            <div className="wb-zoom-tuner-notice">
              <span>View is pinned to {tierLabel(effectiveMode)}.</span>
              <button
                type="button"
                className="wb-link-btn"
                onClick={onEnableAutoMode}
              >
                Switch to Auto
              </button>
            </div>
          )}

          <div className="wb-zoom-tuner-sliders">
            {SLIDER_SPECS.map((spec) => {
              const coeff = coeffs[spec.key];
              const effVal = effective[spec.key];
              const disabledMacro = Boolean(spec.requiresMacro && !canMacro);
              const isRelevant = !disabledMacro && effectiveMode === spec.activeInTier;
              const isDefault = Math.abs(coeff - 1) < 1e-4;
              return (
                <div
                  key={spec.key}
                  className={`wb-zoom-tuner-row ${isRelevant ? 'is-relevant' : ''} ${disabledMacro ? 'is-muted' : ''}`}
                >
                  <div className="wb-zoom-tuner-row-top">
                    <label
                      className="wb-zoom-tuner-label"
                      htmlFor={`wb-zoom-slider-${spec.key}`}
                    >
                      {spec.label}
                      {disabledMacro && (
                        <span className="wb-zoom-tuner-note"> (≥2 sections)</span>
                      )}
                    </label>
                    <span className="wb-zoom-tuner-vals wb-num">
                      <button
                        type="button"
                        className={`wb-zoom-tuner-coeff ${isDefault ? '' : 'is-changed'}`}
                        title="Double-click to reset this coefficient to 1.00"
                        onDoubleClick={() => handleResetOne(spec.key)}
                      >
                        ×{coeff.toFixed(2)}
                      </button>
                      <span className="wb-zoom-tuner-eff" title={`Effective trigger: zoom ${spec.op} ${effVal.toFixed(2)}`}>
                        {spec.op} {effVal.toFixed(2)}
                      </span>
                    </span>
                  </div>
                  <input
                    id={`wb-zoom-slider-${spec.key}`}
                    type="range"
                    className="wb-zoom-tuner-range"
                    min={spec.min}
                    max={spec.max}
                    step={spec.step}
                    value={coeff}
                    aria-label={`${spec.label} coefficient`}
                    onChange={(e) => handleSliderChange(spec.key, e.target.value)}
                  />
                  <div className="wb-zoom-tuner-formula wb-num">{spec.formula}</div>
                </div>
              );
            })}
          </div>

          {hasMesoOverlap && (
            <div className="wb-zoom-tuner-warn" role="alert">
              Meso → Macro ({effective.mesoToMacro.toFixed(2)}) ≥ Meso → Micro (
              {effective.mesoToMicro.toFixed(2)}): bands overlap.
            </div>
          )}

          <div className="wb-zoom-tuner-foot">
            <button
              type="button"
              className="wb-btn wb-btn-subtle wb-btn-compact"
              disabled={!isModified}
              onClick={handleResetAll}
            >
              Reset (1.00)
            </button>
            <button
              type="button"
              className="wb-btn wb-btn-accent wb-btn-compact"
              onClick={() => void handleCopy()}
            >
              {copied ? 'Copied!' : 'Copy values'}
            </button>
          </div>
        </div>
      )}
    </aside>
  );
});
