import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import {
  formatFixedNumber,
  formatLatexForSelectOption,
  formatNumber,
  heatmapCellStyle,
  humanizePhysicsKey,
  humanizeRegimeValue,
  inferUniformDecimals,
  rankObservableKeys,
} from '../../physicsFormat';
import type {
  AxisScale,
  StudyAxisInfo,
  StudyDetail,
  StudyRunRow,
  StudyViewSpec,
  WorkbenchTransport,
} from '../../types';
import { MathText, stripLatexToAccessibleText } from '../MathText';

const HEALTH_SEVERITY: Record<string, number> = {
  pass: 0,
  unverified: 1,
  warn: 2,
  fail: 3,
};

export interface HeatmapReadout {
  kind: 'heatmap';
  xLabel: string;
  xText: string;
  yLabel: string;
  yText: string;
  zLabel: string;
  zText: string;
  health?: string | null;
  overlapNote?: string;
  runId?: string | null;
}

export function axisValueKey(val: unknown): string {
  if (val === null || val === undefined) return '';
  if (typeof val === 'number' && Number.isFinite(val)) {
    return `n:${Number(val.toPrecision(12))}`;
  }
  if (typeof val === 'boolean') return `b:${val ? '1' : '0'}`;
  return `s:${String(val)}`;
}

export function getRunAxisValue(run: StudyRunRow, axisKey: string): unknown {
  const isNum = axisKey.startsWith('num.');
  const clean = isNum ? axisKey.slice(4) : axisKey;
  if (isNum) {
    if (run.all_numerical && clean in run.all_numerical) return run.all_numerical[clean];
    if (clean in run.numerical) return run.numerical[clean];
  } else {
    if (run.all_params && clean in run.all_params) return run.all_params[clean];
    if (clean in run.params) return run.params[clean];
    if (run.all_numerical && clean in run.all_numerical) return run.all_numerical[clean];
    if (clean in run.numerical) return run.numerical[clean];
  }
  return undefined;
}

export function getRunObservableValue(run: StudyRunRow, obsKey: string): unknown {
  if (run.all_observables && obsKey in run.all_observables) {
    return run.all_observables[obsKey];
  }
  return run.observables[obsKey];
}

export function deriveStudyAxes(studyDetail: StudyDetail | null): StudyAxisInfo[] {
  if (!studyDetail) return [];
  if (Array.isArray(studyDetail.all_axes) && studyDetail.all_axes.length > 0) {
    return studyDetail.all_axes;
  }
  const paramLabels = studyDetail.parameter_labels;
  const axes: StudyAxisInfo[] = [];
  for (const [key, rawVals] of Object.entries(studyDetail.varying_params ?? {})) {
    const isNumSource = key.startsWith('num.');
    const clean = isNumSource ? key.slice(4) : key;
    const vals: Array<number | string | boolean> = [];
    const seen = new Set<string>();
    for (const v of rawVals) {
      if (typeof v !== 'number' && typeof v !== 'string' && typeof v !== 'boolean') continue;
      const k = axisValueKey(v);
      if (seen.has(k)) continue;
      seen.add(k);
      vals.push(v);
    }
    const isNumeric = vals.length > 0 && vals.every((v) => typeof v === 'number' && Number.isFinite(v));
    if (isNumeric) {
      vals.sort((a, b) => Number(a) - Number(b));
    }
    axes.push({
      key,
      clean_key: clean,
      source: isNumSource ? 'numerical' : 'physical',
      label: humanizePhysicsKey(key, paramLabels),
      is_numeric: isNumeric,
      values: vals,
    });
  }
  return axes;
}

export function formatAxisTick(val: number | string | boolean, decimals: number): string {
  if (typeof val === 'number') return formatFixedNumber(val, decimals);
  return humanizeRegimeValue(val);
}

const AXIS_STRUCTURAL_TOKEN_RE =
  /(?:^|_)(?:grid|sweep|ladder|axis|axes|coord|coords|mesh|ticks|pts|points|all)(?=_|$)/gi;

/**
 * Format an HDF5 coordinate axis label (dimension scale label, dataset attr, or sibling coord
 * dataset basename such as `wr_grid_ghz`, `wr_all_GHz`, `ng_sweep_grid`, `n_phot_grid`, `nbar_grid`).
 */
export function formatHdf5AxisLabel(
  rawLabel?: string | null,
  explicitLabels?: Record<string, string> | null,
): string {
  const cleaned = (rawLabel ?? '').trim().replace(/^\/+/, '');
  if (!cleaned) return '';
  if (cleaned.includes('$')) return cleaned;
  if (explicitLabels && explicitLabels[cleaned]) return explicitLabels[cleaned];

  const parenMatch = /^(.*?)\s*(\([^()]+\))$/.exec(cleaned);
  const rawCore = parenMatch ? parenMatch[1].trim() : cleaned;
  const parenUnit = parenMatch ? parenMatch[2] : '';

  const strippedCore = rawCore
    .replace(AXIS_STRUCTURAL_TOKEN_RE, '_')
    .replace(/^_+|_+$/g, '')
    .replace(/_+/g, '_');
  const candidate = strippedCore || rawCore;

  if (explicitLabels && explicitLabels[candidate]) {
    const lbl = explicitLabels[candidate];
    return parenUnit && !lbl.toLowerCase().includes(parenUnit.toLowerCase())
      ? `${lbl} ${parenUnit}`
      : lbl;
  }

  const lowerCand = candidate.toLowerCase();
  if (lowerCand === 'ng' || /^ng_(?:q|fl)$/.test(lowerCand)) {
    return parenUnit ? `$n_g$ ${parenUnit}` : '$n_g$';
  }
  if (/^n_?phot(?:_(?:red|blue))?$/.test(lowerCand)) {
    return parenUnit ? `$n_{\\text{phot}}$ ${parenUnit}` : '$n_{\\text{phot}}$';
  }
  if (/^n_?bar(?:_(?:floquet|pois|fine|eval))?$/.test(lowerCand)) {
    return parenUnit ? `$\\bar{n}$ ${parenUnit}` : '$\\bar{n}$';
  }

  const humanized = humanizePhysicsKey(candidate, explicitLabels);
  if (parenUnit && !humanized.toLowerCase().includes(parenUnit.toLowerCase())) {
    return `${humanized} ${parenUnit}`;
  }
  return humanized;
}

export function summarizeHeatmapCell(runs: StudyRunRow[], observable: string) {
  const contributors = runs.filter(r => {
    const value = getRunObservableValue(r, observable);
    return typeof value === 'number' && Number.isFinite(value);
  });
  const contributorIds = contributors.map(r => r.run_id).sort();
  const values = contributors.map(r => getRunObservableValue(r, observable))
    .filter((v): v is number => typeof v === 'number' && Number.isFinite(v))
    .sort((a, b) => a - b);
  const runIds = runs.map(r => r.run_id).sort();
  const health = runs.reduce<string | null>((worst, r) =>
    !worst || (HEALTH_SEVERITY[r.health || 'unverified'] ?? 0) > (HEALTH_SEVERITY[worst] ?? 0)
      ? r.health || 'unverified' : worst, null);
  return {
    value: values.length ? values.reduce((a, b) => a + b, 0) / values.length : null,
    health,
    runIds,
    contributorIds,
    runId: runIds.length === 1 ? runIds[0] : null,
  };
}

export interface StaticHeatmapGridProps {
  grid: Array<Array<number | null>>;
  xValues: Array<number | string | boolean>;
  yValues: Array<number | string | boolean>;
  xLabel: string;
  yLabel: string;
  zLabel?: string;
  showZLabelInBar?: boolean;
  hideToolbar?: boolean;
  zScale?: AxisScale;
  onChangeZScale?: (scale: AxisScale) => void;
  clipOutliers?: boolean;
  onChangeClipOutliers?: (clip: boolean) => void;
  onCanClipChange?: (canClip: boolean) => void;
  onHoverReadout?: (readout: HeatmapReadout | null) => void;
  healthGrid?: Array<Array<string | null>>;
  overlapGrid?: number[][];
  runIdGrid?: Array<Array<string | null>>;
  runIdsGrid?: string[][][];
  contributorIdsGrid?: string[][][];
  onSelectRunId?: (runId: string) => void;
  ariaLabel?: string;
  resetKey?: string;
}

function percentileSorted(sorted: number[], p: number): number {
  if (sorted.length === 0) return 0;
  if (sorted.length === 1) return sorted[0];
  const idx = Math.max(0, Math.min(sorted.length - 1, p * (sorted.length - 1)));
  const lo = Math.floor(idx);
  const hi = Math.ceil(idx);
  const frac = idx - lo;
  return sorted[lo] * (1 - frac) + sorted[hi] * frac;
}

export function StaticHeatmapGrid({
  grid,
  xValues,
  yValues,
  xLabel,
  yLabel,
  zLabel,
  showZLabelInBar = true,
  hideToolbar = false,
  zScale: controlledScale,
  onChangeZScale,
  clipOutliers: controlledClip,
  onChangeClipOutliers,
  onCanClipChange,
  onHoverReadout,
  healthGrid,
  overlapGrid,
  runIdGrid,
  runIdsGrid,
  contributorIdsGrid,
  onSelectRunId,
  ariaLabel = '2D parameter heatmap',
  resetKey,
}: StaticHeatmapGridProps) {
  const [internalScale, setInternalScale] = useState<AxisScale>(controlledScale ?? 'linear');
  const [internalClip, setInternalClip] = useState(false);
  const [transposed, setTransposed] = useState(false);

  const zScale = controlledScale ?? internalScale;
  const setZScale = (next: AxisScale) => {
    setInternalScale(next);
    onChangeZScale?.(next);
  };

  const clipOutliers = controlledClip ?? internalClip;
  const setClipOutliers = (next: boolean) => {
    setInternalClip(next);
    onChangeClipOutliers?.(next);
  };

  useEffect(() => {
    setTransposed(false);
  }, [resetKey]);

  const {
    effGrid,
    effXValues,
    effYValues,
    effXLabel,
    effYLabel,
    effHealthGrid,
    effOverlapGrid,
    effRunIdGrid,
    effRunIdsGrid,
    effContributorIdsGrid,
  } = useMemo(() => {
    if (!transposed) {
      return {
        effGrid: grid,
        effXValues: xValues,
        effYValues: yValues,
        effXLabel: xLabel,
        effYLabel: yLabel,
        effHealthGrid: healthGrid,
        effOverlapGrid: overlapGrid,
        effRunIdGrid: runIdGrid,
        effRunIdsGrid: runIdsGrid,
        effContributorIdsGrid: contributorIdsGrid,
      };
    }
    const newRows = xValues.length;
    const newCols = yValues.length;
    const transpose2D = <T,>(src: ReadonlyArray<ReadonlyArray<T>> | undefined, fallback: T): T[][] | undefined => {
      if (!src) return undefined;
      return Array.from({ length: newRows }, (_, r) =>
        Array.from({ length: newCols }, (_, c) => src[c]?.[r] ?? fallback),
      );
    };
    return {
      effGrid: Array.from({ length: newRows }, (_, r) =>
        Array.from({ length: newCols }, (_, c) => grid[c]?.[r] ?? null),
      ),
      effXValues: yValues,
      effYValues: xValues,
      effXLabel: yLabel,
      effYLabel: xLabel,
      effHealthGrid: transpose2D(healthGrid, null),
      effOverlapGrid: transpose2D(overlapGrid, 0),
      effRunIdGrid: transpose2D(runIdGrid, null),
      effRunIdsGrid: transpose2D(runIdsGrid, [] as string[]),
      effContributorIdsGrid: transpose2D(contributorIdsGrid, [] as string[]),
    };
  }, [
    transposed,
    grid,
    xValues,
    yValues,
    xLabel,
    yLabel,
    healthGrid,
    overlapGrid,
    runIdGrid,
    runIdsGrid,
    contributorIdsGrid,
  ]);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [hoverInfo, setHoverInfo] = useState<{
    xi: number;
    yi: number;
    val: number | null;
    health: string | null;
    overlap: number;
  } | null>(null);

  useEffect(() => {
    setHoverInfo(null);
    onHoverReadout?.(null);
  }, [transposed, resetKey, onHoverReadout]);

  const membershipNote = useCallback(
    (yi: number, xi: number) => {
      const members = effRunIdsGrid?.[yi]?.[xi] ?? [];
      const contributors = effContributorIdsGrid?.[yi]?.[xi] ?? [];
      if (!members.length) return '';
      const valueNote = contributors.length > 1 ? 'Mean of' : 'Value from';
      return `${members.length} overlapping runs: ${members.join(', ')}; ${
        contributors.length
          ? `${valueNote} ${contributors.length} finite contributor${contributors.length === 1 ? '' : 's'}: ${contributors.join(', ')}`
          : 'No finite contributors'
      }`;
    },
    [effRunIdsGrid, effContributorIdsGrid],
  );

  const isDense = effXValues.length > 24 || effYValues.length > 24;
  const isNumericY =
    effYValues.length > 1 &&
    effYValues.every((v) => typeof v === 'number' && Number.isFinite(v));
  const invertY =
    isNumericY && Number(effYValues[effYValues.length - 1]) > Number(effYValues[0]);

  const yRowOrder = useMemo(
    () =>
      invertY
        ? effYValues.map((_, i) => effYValues.length - 1 - i)
        : effYValues.map((_, i) => i),
    [invertY, effYValues],
  );

  const stats = useMemo(() => {
    const finiteVals: number[] = [];
    let nonPositiveCount = 0;
    let hasWarn = false;
    let hasFail = false;

    for (let yi = 0; yi < effYValues.length; yi++) {
      const row = effGrid[yi] ?? [];
      const hRow = effHealthGrid?.[yi];
      for (let xi = 0; xi < effXValues.length; xi++) {
        const v = row[xi];
        if (typeof v === 'number' && Number.isFinite(v)) {
          if (zScale === 'log' && v <= 0) {
            nonPositiveCount += 1;
          } else {
            finiteVals.push(v);
          }
        }
        const h = hRow?.[xi];
        if (h === 'warn') hasWarn = true;
        if (h === 'fail') hasFail = true;
      }
    }

    const zMin = finiteVals.length > 0 ? Math.min(...finiteVals) : 0;
    const zMax = finiteVals.length > 0 ? Math.max(...finiteVals) : 1;
    let p2 = zMin;
    let p98 = zMax;
    let canClip = false;
    if (finiteVals.length >= 25) {
      const sorted = [...finiteVals].sort((a, b) => a - b);
      p2 = percentileSorted(sorted, 0.02);
      p98 = percentileSorted(sorted, 0.98);
      canClip = p98 - p2 > 1e-12 && (p2 > zMin + 1e-12 || p98 < zMax - 1e-12);
    }
    const effMin = clipOutliers && canClip ? p2 : zMin;
    const effMax = clipOutliers && canClip ? p98 : zMax;
    const gridDec = inferUniformDecimals(finiteVals, 4);
    const xDec = inferUniformDecimals(
      effXValues.filter((v): v is number => typeof v === 'number'),
      4,
    );
    const yDec = inferUniformDecimals(
      effYValues.filter((v): v is number => typeof v === 'number'),
      4,
    );

    return {
      zMin,
      zMax,
      effMin,
      effMax,
      canClip,
      gridDec,
      xDec,
      yDec,
      nonPositiveCount,
      hasWarn,
      hasFail,
    };
  }, [effGrid, effXValues, effYValues, zScale, effHealthGrid, clipOutliers]);

  useEffect(() => {
    onCanClipChange?.(stats.canClip);
  }, [stats.canClip, onCanClipChange]);

  const computeT = useCallback(
    (val: number): number | null => {
      if (zScale === 'log') {
        if (val <= 0 || stats.effMin <= 0 || stats.effMax <= 0) return null;
        const lMin = Math.log10(stats.effMin);
        const lMax = Math.log10(stats.effMax);
        const rawT = lMax - lMin > 1e-12 ? (Math.log10(val) - lMin) / (lMax - lMin) : 0.5;
        return Math.max(0, Math.min(1, rawT));
      }
      const span = stats.effMax - stats.effMin;
      const rawT = span > 1e-12 ? (val - stats.effMin) / span : 0.5;
      return Math.max(0, Math.min(1, rawT));
    },
    [zScale, stats.effMin, stats.effMax],
  );

  const emitCellHover = useCallback(
    (
      info: {
        xi: number;
        yi: number;
        val: number | null;
        health: string | null;
        overlap: number;
        runId?: string | null;
      } | null,
    ) => {
      if (!info) {
        setHoverInfo(null);
        onHoverReadout?.(null);
        return;
      }
      setHoverInfo({
        xi: info.xi,
        yi: info.yi,
        val: info.val,
        health: info.health,
        overlap: info.overlap,
      });
      if (!onHoverReadout) return;
      const xv = effXValues[info.xi];
      const yv = effYValues[info.yi];
      onHoverReadout({
        kind: 'heatmap',
        xLabel: effXLabel,
        xText: xv !== undefined ? formatAxisTick(xv, stats.xDec) : '—',
        yLabel: effYLabel,
        yText: yv !== undefined ? formatAxisTick(yv, stats.yDec) : '—',
        zLabel: zLabel || 'Value',
        zText:
          info.val !== null && Number.isFinite(info.val)
            ? formatFixedNumber(info.val, stats.gridDec)
            : '—',
        health: info.health,
        overlapNote: info.overlap > 1 ? membershipNote(info.yi, info.xi) : undefined,
        runId: info.runId ?? effRunIdGrid?.[info.yi]?.[info.xi] ?? null,
      });
    },
    [
      onHoverReadout,
      effXValues,
      effYValues,
      effXLabel,
      effYLabel,
      zLabel,
      stats.xDec,
      stats.yDec,
      stats.gridDec,
      membershipNote,
      effRunIdGrid,
    ],
  );

  useEffect(() => {
    if (!isDense || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const cols = Math.max(1, effXValues.length);
    const rows = Math.max(1, effYValues.length);
    const cw = canvas.width;
    const ch = canvas.height;
    const cellW = cw / cols;
    const cellH = ch / rows;

    ctx.clearRect(0, 0, cw, ch);
    for (let yi = 0; yi < rows; yi++) {
      const visualRow = invertY ? rows - 1 - yi : yi;
      const row = effGrid[yi] ?? [];
      for (let xi = 0; xi < cols; xi++) {
        const val = row[xi];
        if (val === null || val === undefined || !Number.isFinite(val)) {
          ctx.fillStyle = 'rgba(128, 134, 150, 0.16)';
        } else {
          const t = computeT(val);
          ctx.fillStyle = t === null ? 'rgba(128, 134, 150, 0.25)' : heatmapCellStyle(t).background;
        }
        ctx.fillRect(
          Math.floor(xi * cellW),
          Math.floor(visualRow * cellH),
          Math.ceil(cellW) + 1,
          Math.ceil(cellH) + 1,
        );
      }
    }

    if (hoverInfo) {
      const hoverVisualRow = invertY ? rows - 1 - hoverInfo.yi : hoverInfo.yi;
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 1.5;
      ctx.strokeRect(
        hoverInfo.xi * cellW + 0.5,
        hoverVisualRow * cellH + 0.5,
        Math.max(2, cellW - 1),
        Math.max(2, cellH - 1),
      );
    }
  }, [isDense, invertY, effGrid, effXValues, effYValues, computeT, hoverInfo]);

  const statusLegendBlock = (stats.hasWarn || stats.hasFail) && (
    <span className="wb-hm-status-legend">
      {stats.hasWarn && (
        <span className="wb-hm-status-legend-item">
          <span className="wb-hm-swatch-warn" aria-hidden="true" />
          <span>Hatched / amber corner: unconverged</span>
        </span>
      )}
      {stats.hasFail && (
        <span className="wb-hm-status-legend-item">
          <span className="wb-hm-swatch-fail" aria-hidden="true" />
          <span>Crimson corner: failed</span>
        </span>
      )}
    </span>
  );

  const colorbarBlock = (
    <div className="wb-heatmap-legend wb-num">
      <span>{formatFixedNumber(stats.effMin, stats.gridDec)}</span>
      <span className="wb-legend-bar" aria-hidden="true" />
      <span>{formatFixedNumber(stats.effMax, stats.gridDec)}</span>
    </div>
  );

  return (
    <div className="wb-hm-static" data-transposed={transposed ? 'true' : undefined}>
      {!hideToolbar && (
        <div className="wb-hm-colorbar-row">
          <div className="wb-hm-scale-toggle" role="group" aria-label="Color scale and orientation">
            <div className="wb-segmented" role="group" aria-label="Color scale">
              <button
                type="button"
                className={`wb-segmented-btn ${zScale === 'linear' ? 'is-active' : ''}`}
                aria-pressed={zScale === 'linear'}
                onClick={() => setZScale('linear')}
              >
                Linear
              </button>
              <button
                type="button"
                className={`wb-segmented-btn ${zScale === 'log' ? 'is-active' : ''}`}
                aria-pressed={zScale === 'log'}
                onClick={() => setZScale('log')}
              >
                Log
              </button>
            </div>
            <button
              type="button"
              className={`wb-pill wb-pill-brand ${transposed ? 'is-active' : ''}`}
              aria-pressed={transposed}
              data-testid="heatmap-swap-xy-btn"
              title="Transpose heatmap axes (swap X and Y)"
              onClick={() => setTransposed((v) => !v)}
            >
              <svg width="11" height="11" viewBox="0 0 14 14" fill="none" aria-hidden="true">
                <path
                  d="M2.5 4.5H11.5M11.5 4.5L9 2M11.5 4.5L9 7M11.5 9.5H2.5M2.5 9.5L5 7M2.5 9.5L5 12"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Swap X/Y</span>
            </button>
            {stats.canClip && (
              <button
                type="button"
                className={`wb-pill wb-pill-brand ${clipOutliers ? 'is-active' : ''}`}
                aria-pressed={clipOutliers}
                title="Clamp color scale to 2nd–98th percentiles to improve contrast"
                onClick={() => setClipOutliers(!clipOutliers)}
              >
                Clip 2–98%
              </button>
            )}
            {showZLabelInBar && zLabel && (
              <span className="wb-hm-zlabel">
                <MathText text={zLabel} inlineOnly />
              </span>
            )}
            {zScale === 'log' && stats.nonPositiveCount > 0 && (
              <span className="wb-muted wb-num">
                ({stats.nonPositiveCount} non-positive masked)
              </span>
            )}
          </div>

          <div className="wb-heatmap-legend-group">
            {statusLegendBlock}
            {colorbarBlock}
          </div>
        </div>
      )}

      {isDense ? (
        <div className="wb-hm-canvas-card">
          {!onHoverReadout && (
            <div className="wb-hm-canvas-readout wb-num">
              {hoverInfo ? (
                <>
                  <span>
                    <MathText text={effXLabel} inlineOnly /> ={' '}
                    <strong>{formatAxisTick(effXValues[hoverInfo.xi], stats.xDec)}</strong>
                  </span>
                  <span>
                    <MathText text={effYLabel} inlineOnly /> ={' '}
                    <strong>{formatAxisTick(effYValues[hoverInfo.yi], stats.yDec)}</strong>
                  </span>
                  <span>
                    {zLabel ? <MathText text={zLabel} inlineOnly /> : 'Value'} ={' '}
                    <strong>
                      {hoverInfo.val !== null && Number.isFinite(hoverInfo.val)
                        ? formatFixedNumber(hoverInfo.val, stats.gridDec)
                        : '—'}
                    </strong>
                  </span>
                  {hoverInfo.overlap > 1 && (
                    <span className="wb-badge-warn">{membershipNote(hoverInfo.yi, hoverInfo.xi)}</span>
                  )}
                </>
              ) : (
                <span className="wb-muted">
                  Dense {effYValues.length} × {effXValues.length} grid — hover to inspect cell values
                </span>
              )}
            </div>
          )}
          <div className="wb-hm-canvas-stage">
            <div className="wb-hm-canvas-ylabel">
              <span className="wb-hm-canvas-ylabel-inner">
                <MathText text={effYLabel} inlineOnly />
              </span>
            </div>
            <div className="wb-hm-canvas-inner">
              <div className="wb-hm-canvas-plotrow">
                {effYValues.length > 0 && (
                  <div className="wb-hm-canvas-yticks wb-num" aria-hidden="true">
                    <span>
                      {formatAxisTick(
                        invertY ? effYValues[effYValues.length - 1] : effYValues[0],
                        stats.yDec,
                      )}
                    </span>
                    {effYValues.length >= 3 && (
                      <span>
                        {formatAxisTick(
                          effYValues[Math.floor((effYValues.length - 1) / 2)],
                          stats.yDec,
                        )}
                      </span>
                    )}
                    <span>
                      {formatAxisTick(
                        invertY ? effYValues[0] : effYValues[effYValues.length - 1],
                        stats.yDec,
                      )}
                    </span>
                  </div>
                )}
                <canvas
                  ref={canvasRef}
                  width={640}
                  height={360}
                  className="wb-hm-canvas"
                  aria-label={ariaLabel}
                  onMouseMove={(ev) => {
                    const rect = ev.currentTarget.getBoundingClientRect();
                    const fx = Math.max(0, Math.min(0.9999, (ev.clientX - rect.left) / rect.width));
                    const fy = Math.max(0, Math.min(0.9999, (ev.clientY - rect.top) / rect.height));
                    const xi = Math.floor(fx * effXValues.length);
                    const visualRow = Math.floor(fy * effYValues.length);
                    const yi = invertY ? effYValues.length - 1 - visualRow : visualRow;
                    emitCellHover({
                      xi,
                      yi,
                      val: effGrid[yi]?.[xi] ?? null,
                      health: effHealthGrid?.[yi]?.[xi] ?? null,
                      overlap: effOverlapGrid?.[yi]?.[xi] ?? 0,
                      runId: effRunIdGrid?.[yi]?.[xi] ?? null,
                    });
                  }}
                  onMouseLeave={() => emitCellHover(null)}
                  onClick={() => {
                    if (!hoverInfo || !onSelectRunId) return;
                    const rid = effRunIdGrid?.[hoverInfo.yi]?.[hoverInfo.xi];
                    if (rid) onSelectRunId(rid);
                  }}
                />
              </div>
              <div className="wb-hm-canvas-ticks wb-hm-canvas-ticks-offset wb-num">
                <span>{formatAxisTick(effXValues[0], stats.xDec)}</span>
                <span className="wb-hm-canvas-xlabel">
                  <MathText text={effXLabel} inlineOnly />
                </span>
                <span>{formatAxisTick(effXValues[effXValues.length - 1], stats.xDec)}</span>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div
          className="wb-heatmap-scroll"
          tabIndex={0}
          role="region"
          aria-label={ariaLabel}
        >
          <table className="wb-heatmap-table">
            <thead>
              <tr>
                <th scope="col" className="wb-hm-corner">
                  <span className="wb-hm-corner-axes">
                    <MathText text={effYLabel} inlineOnly />
                    <span className="wb-hm-sep" aria-hidden="true">/</span>
                    <MathText text={effXLabel} inlineOnly />
                  </span>
                </th>
                {effXValues.map((xv, xi) => (
                  <th
                    key={xi}
                    scope="col"
                    className={`wb-hm-colhead wb-num ${hoverInfo?.xi === xi ? 'is-axis-hovered' : ''}`}
                  >
                    {formatAxisTick(xv, stats.xDec)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody onMouseLeave={() => emitCellHover(null)}>
              {yRowOrder.map((yi) => {
                const yv = effYValues[yi];
                return (
                  <tr key={yi}>
                    <th
                      scope="row"
                      className={`wb-hm-rowhead wb-num ${hoverInfo?.yi === yi ? 'is-axis-hovered' : ''}`}
                    >
                      {formatAxisTick(yv, stats.yDec)}
                    </th>
                    {effXValues.map((xv, xi) => {
                      const val = effGrid[yi]?.[xi] ?? null;
                      const cellHealth = effHealthGrid?.[yi]?.[xi] ?? null;
                      const overlapCount = effOverlapGrid?.[yi]?.[xi] ?? 0;
                      const runId = effRunIdGrid?.[yi]?.[xi] ?? null;
                      if (val === null || val === undefined || !Number.isFinite(val)) {
                        return (
                          <td
                            key={xi}
                            className="wb-hm-cell wb-hm-empty wb-num"
                            onMouseEnter={() =>
                              emitCellHover({ xi, yi, val: null, health: cellHealth, overlap: overlapCount, runId })
                            }
                          >
                            —
                          </td>
                        );
                      }
                      const t = computeT(val);
                      if (t === null) {
                        return (
                          <td
                            key={xi}
                            className="wb-hm-cell wb-hm-empty wb-num"
                            title={`Non-positive value (${formatNumber(val)}) masked on log scale`}
                            onMouseEnter={() =>
                              emitCellHover({ xi, yi, val, health: cellHealth, overlap: overlapCount, runId })
                            }
                          >
                            ≤0
                          </td>
                        );
                      }
                      const style = heatmapCellStyle(t);
                      const formattedVal = formatFixedNumber(val, stats.gridDec);
                      const healthClass =
                        cellHealth === 'fail'
                          ? 'wb-hm-cell-fail'
                          : cellHealth === 'warn'
                            ? 'wb-hm-cell-warn'
                            : '';
                      const clickable = Boolean(runId && onSelectRunId);
                      const healthNote =
                        cellHealth === 'fail'
                          ? ' (failed)'
                          : cellHealth === 'warn'
                            ? ' (warning — unconverged)'
                            : '';
                      const overlapNote =
                        overlapCount > 0 ? ` · ${membershipNote(yi, xi)}` : '';
                      const triggerHover = () =>
                        emitCellHover({ xi, yi, val, health: cellHealth, overlap: overlapCount, runId });
                      return (
                        <td
                          key={xi}
                          className={`wb-hm-cell wb-num ${healthClass} ${clickable ? 'wb-hm-cell-clickable' : ''}`}
                          data-heatmap-cell="true"
                          data-cell-health={cellHealth || undefined}
                          tabIndex={clickable ? 0 : undefined}
                          style={{
                            backgroundColor: style.background,
                            color: style.color,
                          }}
                          title={`${formatAxisTick(xv, stats.xDec)}, ${formatAxisTick(yv, stats.yDec)} → ${formattedVal}${healthNote}${overlapNote}`}
                          onMouseEnter={triggerHover}
                          onFocus={triggerHover}
                          onKeyDown={(ev) => {
                            if (clickable && (ev.key === 'Enter' || ev.key === ' ')) {
                              ev.preventDefault();
                              onSelectRunId?.(runId!);
                            }
                          }}
                          onClick={() => {
                            triggerHover();
                            if (clickable) onSelectRunId?.(runId!);
                          }}
                        >
                          <span>{formattedVal}</span>
                          {overlapCount > 1 && (
                            <span className="wb-hm-overlap-tag" aria-label={`${overlapCount} runs`}>
                              ×{overlapCount}
                            </span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {hideToolbar && (
        <div className="wb-hm-footer-legend">
          <div className="wb-hm-footer-left">
            {statusLegendBlock}
            {zScale === 'log' && stats.nonPositiveCount > 0 && (
              <span className="wb-muted wb-num">
                {stats.nonPositiveCount} non-positive masked on log scale
              </span>
            )}
          </div>
          {colorbarBlock}
        </div>
      )}
    </div>
  );
}

interface HeatmapExplorerProps {
  studyDetail: StudyDetail;
  transport?: WorkbenchTransport;
  onRefreshStudy?: () => Promise<void>;
  onSelectRunId?: (runId: string) => void;
  modeSwitchSlot?: ReactNode;
  onHoverReadout?: (readout: HeatmapReadout | null) => void;
}

export function HeatmapExplorer({
  studyDetail,
  transport,
  onRefreshStudy,
  onSelectRunId,
  modeSwitchSlot,
  onHoverReadout,
}: HeatmapExplorerProps) {
  const obsLabels = studyDetail.observable_labels;

  const axes = useMemo(() => deriveStudyAxes(studyDetail), [studyDetail]);

  const rankedObservables = useMemo(() => {
    const keys = new Set<string>();
    for (const k of studyDetail.changed_columns?.observables ?? []) keys.add(k);
    for (const r of studyDetail.runs ?? []) {
      for (const [k, v] of Object.entries(r.all_observables ?? r.observables)) {
        if (typeof v === 'number' && Number.isFinite(v)) keys.add(k);
      }
    }
    return rankObservableKeys(Array.from(keys));
  }, [studyDetail]);

  const defaultXKey = axes[0]?.key ?? '';
  const defaultYKey = axes.find((a) => a.key !== defaultXKey)?.key ?? '';

  const [xAxisKey, setXAxisKey] = useState<string>(defaultXKey);
  const [yAxisKey, setYAxisKey] = useState<string>(defaultYKey);
  const [selectedObs, setSelectedObs] = useState<string>(rankedObservables[0] ?? '');
  const [pinnedSlices, setPinnedSlices] = useState<Record<string, string>>({});
  const [zScale, setZScale] = useState<AxisScale>('linear');
  const [clipOutliers, setClipOutliers] = useState(false);
  const [canClip, setCanClip] = useState(false);
  const [pinNotice, setPinNotice] = useState<string | null>(null);
  const [pinning, setPinning] = useState(false);

  useEffect(() => {
    setXAxisKey(defaultXKey);
    setYAxisKey(defaultYKey);
    setSelectedObs(rankedObservables[0] ?? '');
    setPinnedSlices({});
    setZScale('linear');
    setClipOutliers(false);
    setPinNotice(null);
    onHoverReadout?.(null);
  }, [studyDetail.study_id, defaultXKey, defaultYKey, rankedObservables, onHoverReadout]);

  const xAxis = axes.find((a) => a.key === xAxisKey) ?? axes[0] ?? null;
  const yAxis =
    axes.find((a) => a.key === yAxisKey && a.key !== xAxis?.key) ??
    axes.find((a) => a.key !== xAxis?.key) ??
    null;

  const extraAxes = useMemo(
    () => axes.filter((a) => a.key !== xAxis?.key && a.key !== yAxis?.key),
    [axes, xAxis, yAxis],
  );

  const effectivePins = useMemo(() => {
    const out: Record<string, string> = {};
    for (const ax of extraAxes) {
      if (ax.key in pinnedSlices) {
        out[ax.key] = pinnedSlices[ax.key];
      } else {
        const counts = new Map<string, number>();
        for (const run of studyDetail.runs) {
          const val = getRunAxisValue(run, ax.key);
          if (val === undefined) continue;
          const k = axisValueKey(val);
          counts.set(k, (counts.get(k) ?? 0) + 1);
        }
        let bestKey = ax.values.length > 0 ? axisValueKey(ax.values[0]) : '__all__';
        let bestCount = -1;
        for (const v of ax.values) {
          const k = axisValueKey(v);
          const c = counts.get(k) ?? 0;
          if (c > bestCount) {
            bestCount = c;
            bestKey = k;
          }
        }
        out[ax.key] = bestKey;
      }
    }
    return out;
  }, [extraAxes, pinnedSlices, studyDetail.runs]);

  const dynamicGrid = useMemo(() => {
    if (!xAxis || !yAxis || !selectedObs || studyDetail.runs.length === 0) return null;

    const xKeyToIdx = new Map(xAxis.values.map((v, i) => [axisValueKey(v), i]));
    const yKeyToIdx = new Map(yAxis.values.map((v, i) => [axisValueKey(v), i]));

    const buckets: StudyRunRow[][][] = yAxis.values.map(() =>
      xAxis.values.map(() => []),
    );

    for (const run of studyDetail.runs) {
      let pinMismatch = false;
      for (const ax of extraAxes) {
        const pin = effectivePins[ax.key];
        if (!pin || pin === '__all__') continue;
        const rv = getRunAxisValue(run, ax.key);
        if (axisValueKey(rv) !== pin) {
          pinMismatch = true;
          break;
        }
      }
      if (pinMismatch) continue;

      const xv = getRunAxisValue(run, xAxis.key);
      const yv = getRunAxisValue(run, yAxis.key);
      const xi = xKeyToIdx.get(axisValueKey(xv));
      const yi = yKeyToIdx.get(axisValueKey(yv));
      if (xi === undefined || yi === undefined) continue;
      buckets[yi][xi].push(run);
    }

    const grid: Array<Array<number | null>> = [];
    const healthGrid: Array<Array<string | null>> = [];
    const overlapGrid: number[][] = [];
    const runIdGrid: Array<Array<string | null>> = [];
    const runIdsGrid: string[][][] = [];
    const contributorIdsGrid: string[][][] = [];

    let overlappingCells = 0;
    let maxOverlap = 0;
    let populatedCells = 0;

    for (let yi = 0; yi < yAxis.values.length; yi++) {
      const gRow: Array<number | null> = [];
      const hRow: Array<string | null> = [];
      const oRow: number[] = [];
      const rRow: Array<string | null> = [];
      const cRow: string[][] = [];
      for (let xi = 0; xi < xAxis.values.length; xi++) {
        const cellRuns = buckets[yi][xi];
        oRow.push(cellRuns.length);
        if (cellRuns.length > 1) {
          overlappingCells += 1;
          if (cellRuns.length > maxOverlap) maxOverlap = cellRuns.length;
        }
        if (cellRuns.length === 0) {
          gRow.push(null);
          hRow.push(null);
          rRow.push(null);
          cRow.push([]);
          continue;
        }
        const cell = summarizeHeatmapCell(cellRuns, selectedObs);
        if (cell.value !== null) populatedCells += 1;
        gRow.push(cell.value);
        hRow.push(cell.health);
        rRow.push(cell.runId);
        cRow.push(cell.contributorIds);
      }
      grid.push(gRow);
      healthGrid.push(hRow);
      overlapGrid.push(oRow);
      runIdGrid.push(rRow);
      runIdsGrid.push(buckets[yi].map(runs => runs.map(r => r.run_id).sort()));
      contributorIdsGrid.push(cRow);
    }

    return {
      grid,
      healthGrid,
      overlapGrid,
      runIdGrid,
      runIdsGrid,
      contributorIdsGrid,
      overlappingCells,
      maxOverlap,
      populatedCells,
    };
  }, [xAxis, yAxis, selectedObs, studyDetail.runs, extraAxes, effectivePins]);

  const handlePinHeatmap = async () => {
    if (!transport || !xAxis || !yAxis || !selectedObs) return;
    setPinning(true);
    setPinNotice(null);
    const sliceFixed: Record<string, unknown> = {};
    for (const ax of extraAxes) {
      const pinKey = effectivePins[ax.key];
      if (!pinKey || pinKey === '__all__') continue;
      const val = ax.values.find((v) => axisValueKey(v) === pinKey);
      if (val !== undefined) sliceFixed[ax.key] = val;
    }
    const zLbl = humanizePhysicsKey(selectedObs, obsLabels);
    const view: StudyViewSpec = {
      id: `heatmap-${Date.now().toString(36)}`,
      title: `${stripLatexToAccessibleText(zLbl)} (${stripLatexToAccessibleText(yAxis.label)} × ${stripLatexToAccessibleText(xAxis.label)})`,
      kind: 'heatmap',
      study_match: studyDetail.study_id,
      x: xAxis.key,
      y: [yAxis.key],
      z: selectedObs,
      slice_fixed: sliceFixed,
      z_scale: zScale,
    };
    try {
      await transport.call('studies.save_view', { view });
      setPinNotice('Pinned to Overview');
      await onRefreshStudy?.();
      window.setTimeout(() => setPinNotice(null), 2400);
    } catch {
      setPinNotice('Unable to pin view');
      window.setTimeout(() => setPinNotice(null), 2400);
    } finally {
      setPinning(false);
    }
  };

  if (!xAxis || !yAxis || !dynamicGrid) {
    return (
      <div className="wb-empty wb-empty-compact">
        <p className="wb-empty-title">2D Heatmap requires at least two swept parameters</p>
        <p className="wb-empty-sub">
          Switch to 1D Curve or inspect Runs for single-axis sweeps.
        </p>
      </div>
    );
  }

  return (
    <div className="wb-heatmap-pane">
      {/* Unified Row 2: Underline-tabbed observables + compact inline controls (single Swap!) */}
      <div className="wb-cm-sweep-bar">
        <div className="wb-cm-obs-tabs" role="group" aria-label="Heatmap observable">
          {rankedObservables.map((obsKey) => {
            const metricText = humanizePhysicsKey(obsKey, obsLabels);
            const active = obsKey === selectedObs;
            return (
              <button
                key={obsKey}
                type="button"
                className={`wb-cm-obs-tab ${active ? 'is-active' : ''}`}
                aria-pressed={active}
                aria-label={stripLatexToAccessibleText(metricText) || obsKey}
                onClick={() => setSelectedObs(obsKey)}
              >
                <MathText text={metricText} inlineOnly />
              </button>
            );
          })}
        </div>

        <div className="wb-cm-sweep-controls">
          {modeSwitchSlot}
          {modeSwitchSlot && <span className="wb-cm-ctrl-sep" aria-hidden="true" />}

          {axes.length >= 2 && (
            <>
              <label className="wb-inline-select">
                <span className="wb-inline-select-lbl">X</span>
                <select
                  aria-label="Heatmap X axis"
                  className="wb-select wb-select-sm"
                  value={xAxis.key}
                  onChange={(e) => {
                    const nextX = e.target.value;
                    if (nextX === yAxis.key) {
                      setYAxisKey(xAxis.key);
                    }
                    setXAxisKey(nextX);
                  }}
                >
                  {axes.map((ax) => (
                    <option key={ax.key} value={ax.key}>
                      {formatLatexForSelectOption(ax.label) || ax.clean_key}
                    </option>
                  ))}
                </select>
              </label>

              <button
                type="button"
                className="wb-icon-btn wb-cm-swap-btn"
                data-testid="heatmap-swap-xy-btn"
                aria-label="Swap X and Y axes"
                title="Swap X and Y axes"
                onClick={() => {
                  const prevX = xAxis.key;
                  setXAxisKey(yAxis.key);
                  setYAxisKey(prevX);
                }}
              >
                <svg width="13" height="13" viewBox="0 0 14 14" fill="none" aria-hidden="true">
                  <path
                    d="M2.5 4.5H11.5M11.5 4.5L9 2M11.5 4.5L9 7M11.5 9.5H2.5M2.5 9.5L5 7M2.5 9.5L5 12"
                    stroke="currentColor"
                    strokeWidth="1.35"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>

              <label className="wb-inline-select">
                <span className="wb-inline-select-lbl">Y</span>
                <select
                  aria-label="Heatmap Y axis"
                  className="wb-select wb-select-sm"
                  value={yAxis.key}
                  onChange={(e) => {
                    const nextY = e.target.value;
                    if (nextY === xAxis.key) {
                      setXAxisKey(yAxis.key);
                    }
                    setYAxisKey(nextY);
                  }}
                >
                  {axes.map((ax) => (
                    <option key={ax.key} value={ax.key}>
                      {formatLatexForSelectOption(ax.label) || ax.clean_key}
                    </option>
                  ))}
                </select>
              </label>

              <span className="wb-cm-ctrl-sep" aria-hidden="true" />
            </>
          )}

          <div className="wb-segmented wb-cm-inline-seg" role="group" aria-label="Color scale">
            <button
              type="button"
              className={`wb-segmented-btn ${zScale === 'linear' ? 'is-active' : ''}`}
              aria-pressed={zScale === 'linear'}
              onClick={() => setZScale('linear')}
            >
              Linear
            </button>
            <button
              type="button"
              className={`wb-segmented-btn ${zScale === 'log' ? 'is-active' : ''}`}
              aria-pressed={zScale === 'log'}
              onClick={() => setZScale('log')}
            >
              Log
            </button>
          </div>

          {canClip && (
            <button
              type="button"
              className={`wb-cm-flat-toggle ${clipOutliers ? 'is-active' : ''}`}
              aria-pressed={clipOutliers}
              title="Clamp color scale to 2nd–98th percentiles to improve contrast"
              onClick={() => setClipOutliers((c) => !c)}
            >
              Clip 2–98%
            </button>
          )}

          {transport && (
            <div className="wb-custom-view-actions">
              {pinNotice && (
                <span className="wb-cm-notice wb-num" role="status">
                  {pinNotice}
                </span>
              )}
              <button
                type="button"
                className="wb-btn wb-btn-subtle wb-btn-sm"
                disabled={pinning}
                onClick={() => void handlePinHeatmap()}
              >
                {pinning ? 'Pinning…' : 'Pin to Overview'}
              </button>
            </div>
          )}
        </div>
      </div>

      {extraAxes.length > 0 && (
        <div className="wb-nd-pins" role="group" aria-label="Pinned extra dimensions">
          <span className="wb-nd-pins-label">Slice pins</span>
          {extraAxes.map((ax) => (
            <label key={ax.key} className="wb-nd-pin-item">
              <span className="wb-nd-pin-name">
                <MathText text={ax.label} inlineOnly />
              </span>
              <select
                className="wb-select wb-select-sm"
                aria-label={`Pin ${stripLatexToAccessibleText(ax.label) || ax.clean_key}`}
                value={effectivePins[ax.key] ?? '__all__'}
                onChange={(e) =>
                  setPinnedSlices((prev) => ({ ...prev, [ax.key]: e.target.value }))
                }
              >
                {ax.values.map((v) => {
                  const k = axisValueKey(v);
                  return (
                    <option key={k} value={k}>
                      {humanizeRegimeValue(v)}
                    </option>
                  );
                })}
                <option value="__all__">All (warn on overlap)</option>
              </select>
            </label>
          ))}
        </div>
      )}

      {dynamicGrid && dynamicGrid.overlappingCells > 0 && (
        <div className="wb-overlap-warning" role="status">
          <span>
            {dynamicGrid.maxOverlap} overlapping runs in {dynamicGrid.overlappingCells}{' '}
            {dynamicGrid.overlappingCells === 1 ? 'cell' : 'cells'} — cell shows mean of finite observations when available; pin remaining
            axes to isolate individual runs.
          </span>
        </div>
      )}

      {dynamicGrid.populatedCells === 0 && <p role="status">No matching observations for the selected pins.</p>}
      <StaticHeatmapGrid
        grid={dynamicGrid.grid}
        xValues={xAxis.values}
        yValues={yAxis.values}
        xLabel={xAxis.label}
        yLabel={yAxis.label}
        zLabel={humanizePhysicsKey(selectedObs, obsLabels)}
        showZLabelInBar={false}
        hideToolbar={true}
        zScale={zScale}
        onChangeZScale={setZScale}
        clipOutliers={clipOutliers}
        onChangeClipOutliers={setClipOutliers}
        onCanClipChange={setCanClip}
        onHoverReadout={onHoverReadout}
        healthGrid={dynamicGrid.healthGrid}
        overlapGrid={dynamicGrid.overlapGrid}
        runIdGrid={dynamicGrid.runIdGrid}
        runIdsGrid={dynamicGrid.runIdsGrid}
        contributorIdsGrid={dynamicGrid.contributorIdsGrid}
        onSelectRunId={onSelectRunId}
        resetKey={`${studyDetail.study_id}:${xAxis.key}:${yAxis.key}:${selectedObs}`}
      />
    </div>
  );
}
