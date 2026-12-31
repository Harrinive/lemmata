import { useCallback, useMemo, useRef, useState } from 'react';

import { formatAxisTickLabels, formatFixedNumber, formatNumber } from '../../physicsFormat';
import type { AxisScale, InlineSeriesSpec, ReferenceLineSpec } from '../../types';
import { MathText, stripLatexToAccessibleText } from '../MathText';

export interface ChartSeries extends InlineSeriesSpec {
  runIds?: Array<string | null>;
  healths?: Array<string | null>;
  color?: string | null;
}

export interface ChartHoverReadout {
  kind: 'curve';
  xLabel: string;
  xText: string;
  yLabel: string;
  yText: string;
  yErrText?: string | null;
  seriesLabel?: string;
  color: string;
  health?: string | null;
  runId?: string | null;
}

export interface InteractiveChartProps {
  series: ChartSeries[];
  xLabel?: string;
  yLabel?: string;
  xScale?: AxisScale;
  yScale?: AxisScale;
  referenceLines?: ReferenceLineSpec[];
  height?: number;
  frameless?: boolean;
  hidePinnedReadout?: boolean;
  onHoverReadout?: (readout: ChartHoverReadout | null) => void;
  onSelectRunId?: (runId: string) => void;
  ariaLabel?: string;
}

const SCIENTIFIC_PALETTE = [
  '#4e8ff7',
  '#2db894',
  '#df9b36',
  '#dc6b6b',
  '#9c7ce8',
  '#30b0d8',
  '#8fb339',
  '#d472a6',
];

interface PlottedPoint {
  seriesIdx: number;
  pointIdx: number;
  rawX: number | string;
  rawY: number;
  yErr: number | null;
  px: number;
  py: number;
  runId: string | null;
  health: string | null;
  seriesLabel: string;
  color: string;
  isolated?: boolean;
}

function niceTicks(minVal: number, maxVal: number, count = 5, isLog = false): number[] {
  if (!Number.isFinite(minVal) || !Number.isFinite(maxVal)) return [];
  if (isLog) {
    if (minVal <= 0 || maxVal <= 0) return [];
    const loExp = Math.floor(Math.log10(minVal));
    const hiExp = Math.ceil(Math.log10(maxVal));
    const ticks: number[] = [];
    const step = Math.max(1, Math.ceil((hiExp - loExp) / 6));
    for (let e = loExp; e <= hiExp; e += step) {
      const v = Math.pow(10, e);
      if (v >= minVal * 0.999 && v <= maxVal * 1.001) {
        ticks.push(v);
      }
    }
    if (ticks.length < 2) {
      return [minVal, maxVal];
    }
    return ticks;
  }

  if (Math.abs(maxVal - minVal) <= Math.max(1e-15, Math.max(Math.abs(minVal), Math.abs(maxVal)) * 1e-12)) {
    return [minVal];
  }
  const rawStep = (maxVal - minVal) / Math.max(1, count - 1);
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const norm = rawStep / mag;
  const niceNorm = norm <= 1.5 ? 1 : norm <= 3 ? 2 : norm <= 7 ? 5 : 10;
  const step = niceNorm * mag;
  const start = Math.ceil(minVal / step - 1e-9) * step;
  const ticks: number[] = [];
  for (let v = start; v <= maxVal + step * 1e-6 && ticks.length < 10; v += step) {
    ticks.push(Math.abs(v) < 1e-12 ? 0 : v);
  }
  return ticks.length >= 2 ? ticks : [minVal, maxVal];
}

export function InteractiveChart({
  series,
  xLabel,
  yLabel,
  xScale = 'linear',
  yScale = 'linear',
  referenceLines = [],
  height = 310,
  frameless = false,
  hidePinnedReadout = false,
  onHoverReadout,
  onSelectRunId,
  ariaLabel,
}: InteractiveChartProps) {
  const [hovered, setHovered] = useState<PlottedPoint | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const width = 760;
  const basePad = { top: 14, right: 20, bottom: 32, left: 42 };

  const layout = useMemo(() => {
    const allXRaw: Array<number | string> = [];
    for (const s of series) {
      for (const xv of s.x) {
        if (xv !== null && xv !== undefined) allXRaw.push(xv);
      }
    }
    const isNumericX =
      allXRaw.length > 0 &&
      allXRaw.every((v) => typeof v === 'number' && Number.isFinite(v));

    const categories: string[] = [];
    if (!isNumericX) {
      for (const xv of allXRaw) {
        const key = String(xv);
        if (!categories.includes(key)) categories.push(key);
      }
    }

    const effXScale: AxisScale = isNumericX ? xScale : 'linear';
    let skippedLogCount = 0;

    const validNumsX: number[] = [];
    const validNumsY: number[] = [];

    for (const s of series) {
      const len = Math.min(s.x.length, s.y.length);
      for (let i = 0; i < len; i++) {
        const xv = s.x[i];
        const yv = s.y[i];
        if (yv === null || yv === undefined || typeof yv !== 'number' || !Number.isFinite(yv)) {
          continue;
        }
        if (yScale === 'log' && yv <= 0) {
          skippedLogCount += 1;
          continue;
        }
        if (isNumericX) {
          const xn = xv as number;
          if (effXScale === 'log' && xn <= 0) {
            skippedLogCount += 1;
            continue;
          }
          validNumsX.push(xn);
        }
        validNumsY.push(yv);
        const err = s.y_err?.[i];
        if (typeof err === 'number' && Number.isFinite(err) && err > 0) {
          if (yScale !== 'log' || yv - err > 0) {
            validNumsY.push(yv - err);
          }
          validNumsY.push(yv + err);
        }
      }
    }

    for (const ref of referenceLines) {
      if (!Number.isFinite(ref.value)) continue;
      if (ref.axis === 'y' && (yScale !== 'log' || ref.value > 0)) {
        validNumsY.push(ref.value);
      } else if (ref.axis === 'x' && isNumericX && (effXScale !== 'log' || ref.value > 0)) {
        validNumsX.push(ref.value);
      }
    }

    let xMin = 0;
    let xMax = 1;
    if (isNumericX && validNumsX.length > 0) {
      xMin = Math.min(...validNumsX);
      xMax = Math.max(...validNumsX);
      if (effXScale === 'log') {
        if (xMin === xMax) {
          xMin = xMin / 2;
          xMax = xMax * 2;
        } else {
          const logSpan = Math.log10(xMax) - Math.log10(xMin);
          xMin = Math.pow(10, Math.log10(xMin) - logSpan * 0.04);
          xMax = Math.pow(10, Math.log10(xMax) + logSpan * 0.04);
        }
      } else if (Math.abs(xMax - xMin) < 1e-12) {
        const delta = Math.abs(xMin) > 1e-9 ? Math.abs(xMin) * 0.1 : 1;
        xMin -= delta;
        xMax += delta;
      } else {
        const span = xMax - xMin;
        xMin -= span * 0.04;
        xMax += span * 0.04;
      }
    }

    let yMin = 0;
    let yMax = 1;
    if (validNumsY.length > 0) {
      yMin = Math.min(...validNumsY);
      yMax = Math.max(...validNumsY);
      if (yScale === 'log') {
        if (yMin === yMax) {
          yMin = yMin / 2;
          yMax = yMax * 2;
        } else {
          const logSpan = Math.log10(yMax) - Math.log10(yMin);
          yMin = Math.pow(10, Math.log10(yMin) - logSpan * 0.08);
          yMax = Math.pow(10, Math.log10(yMax) + logSpan * 0.08);
        }
      } else if (Math.abs(yMax - yMin) < 1e-12) {
        const delta = Math.abs(yMin) > 1e-9 ? Math.abs(yMin) * 0.1 : 1;
        yMin -= delta;
        yMax += delta;
      } else {
        const span = yMax - yMin;
        yMin -= span * 0.08;
        yMax += span * 0.08;
      }
    }

    const xTicksNum = isNumericX ? niceTicks(xMin, xMax, 6, effXScale === 'log') : [];
    const yTicksNum = validNumsY.length > 0 ? niceTicks(yMin, yMax, 5, yScale === 'log') : [];
    const xFmt = formatAxisTickLabels(xTicksNum, 3);
    const yFmt = formatAxisTickLabels(yTicksNum, 3);
    const maxYTickChars = yFmt.labels.reduce((m, s) => Math.max(m, s.length), 1);
    const pad = {
      ...basePad,
      left: Math.max(basePad.left, Math.min(112, Math.ceil(22 + maxYTickChars * 7.4))),
    };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    const mapX = (xv: number | string, seriesIdx = 0): number | null => {
      if (!isNumericX) {
        const idx = categories.indexOf(String(xv));
        if (idx < 0) return null;
        const step = plotW / Math.max(1, categories.length);
        const jitter =
          series.length > 1
            ? ((seriesIdx - (series.length - 1) / 2) / Math.max(1, series.length)) *
              Math.min(28, step * 0.42)
            : 0;
        return pad.left + (idx + 0.5) * step + jitter;
      }
      const xn = Number(xv);
      if (!Number.isFinite(xn)) return null;
      if (effXScale === 'log') {
        if (xn <= 0 || xMin <= 0 || xMax <= 0) return null;
        const t = (Math.log10(xn) - Math.log10(xMin)) / (Math.log10(xMax) - Math.log10(xMin));
        return pad.left + t * plotW;
      }
      const t = (xn - xMin) / (xMax - xMin);
      return pad.left + t * plotW;
    };

    const mapY = (yv: number): number | null => {
      if (!Number.isFinite(yv)) return null;
      if (yScale === 'log') {
        if (yv <= 0 || yMin <= 0 || yMax <= 0) return null;
        const t = (Math.log10(yv) - Math.log10(yMin)) / (Math.log10(yMax) - Math.log10(yMin));
        return pad.top + (1 - t) * plotH;
      }
      const t = (yv - yMin) / (yMax - yMin);
      return pad.top + (1 - t) * plotH;
    };

    const points: PlottedPoint[] = [];
    const seriesPaths: Array<{
      seriesIdx: number;
      color: string;
      mode: 'line' | 'scatter' | 'both';
      label: string;
      pathD: string;
      pts: PlottedPoint[];
    }> = [];

    series.forEach((s, si) => {
      const color = s.color || SCIENTIFIC_PALETTE[si % SCIENTIFIC_PALETTE.length];
      const mode = s.mode ?? (isNumericX ? 'both' : 'scatter');
      const slots: Array<{ rawX: number | string; origIdx: number; pt: PlottedPoint | null }> = [];
      const len = Math.min(s.x.length, s.y.length);

      for (let i = 0; i < len; i++) {
        const rawX = s.x[i];
        const rawY = s.y[i];
        if (rawX === null || rawX === undefined) {
          slots.push({ rawX: i, origIdx: i, pt: null });
          continue;
        }
        if (isNumericX && (typeof rawX !== 'number' || !Number.isFinite(rawX))) {
          continue;
        }
        if (rawY === null || rawY === undefined || typeof rawY !== 'number' || !Number.isFinite(rawY)) {
          slots.push({ rawX, origIdx: i, pt: null });
          continue;
        }
        const px = mapX(rawX, si);
        const py = mapY(rawY);
        if (px === null || py === null) {
          slots.push({ rawX, origIdx: i, pt: null });
          continue;
        }
        const err = s.y_err?.[i];
        const pt: PlottedPoint = {
          seriesIdx: si,
          pointIdx: i,
          rawX,
          rawY,
          yErr: typeof err === 'number' && Number.isFinite(err) && err > 0 ? err : null,
          px,
          py,
          runId: s.runIds?.[i] ?? null,
          health: s.healths?.[i] ?? null,
          seriesLabel: s.label,
          color,
        };
        slots.push({ rawX, origIdx: i, pt });
        points.push(pt);
      }

      if (isNumericX) {
        slots.sort((a, b) => Number(a.rawX) - Number(b.rawX) || a.origIdx - b.origIdx);
      }

      const pts: PlottedPoint[] = [];
      const pathSegments: string[] = [];
      let runPts: PlottedPoint[] = [];

      const flushRun = () => {
        if (runPts.length === 1) {
          runPts[0].isolated = true;
        } else if (isNumericX && (mode === 'line' || mode === 'both') && runPts.length >= 2) {
          pathSegments.push(
            runPts
              .map((p, idx) => `${idx === 0 ? 'M' : 'L'}${p.px.toFixed(1)},${p.py.toFixed(1)}`)
              .join(' '),
          );
        }
        runPts = [];
      };

      for (const slot of slots) {
        if (slot.pt) {
          pts.push(slot.pt);
          runPts.push(slot.pt);
        } else {
          flushRun();
        }
      }
      flushRun();

      seriesPaths.push({
        seriesIdx: si,
        color,
        mode,
        label: s.label,
        pathD: pathSegments.join(' '),
        pts,
      });
    });

    // Tufte range-frame axis extents: span strictly across the observed data domain
    let rangeXMin = pad.left;
    let rangeXMax = width - pad.right;
    let rangeYTop = pad.top;
    let rangeYBottom = height - pad.bottom;

    if (points.length > 0) {
      let minPx = Infinity;
      let maxPx = -Infinity;
      let minPy = Infinity;
      let maxPy = -Infinity;
      for (const pt of points) {
        if (pt.px < minPx) minPx = pt.px;
        if (pt.px > maxPx) maxPx = pt.px;
        if (pt.py < minPy) minPy = pt.py;
        if (pt.py > maxPy) maxPy = pt.py;
      }
      if (Number.isFinite(minPx) && Number.isFinite(maxPx)) {
        if (maxPx - minPx < 4) {
          rangeXMin = Math.max(pad.left, minPx - 12);
          rangeXMax = Math.min(width - pad.right, maxPx + 12);
        } else {
          rangeXMin = minPx;
          rangeXMax = maxPx;
        }
      }
      if (Number.isFinite(minPy) && Number.isFinite(maxPy)) {
        if (maxPy - minPy < 4) {
          rangeYTop = Math.max(pad.top, minPy - 12);
          rangeYBottom = Math.min(height - pad.bottom, maxPy + 12);
        } else {
          rangeYTop = minPy;
          rangeYBottom = maxPy;
        }
      }
    }

    return {
      pad,
      plotW,
      plotH,
      isNumericX,
      effXScale,
      categories,
      points,
      seriesPaths,
      xTicksNum,
      yTicksNum,
      xTickLabels: xFmt.labels,
      yTickLabels: yFmt.labels,
      xDec: xFmt.decimals,
      yDec: yFmt.decimals,
      mapX,
      mapY,
      rangeXMin,
      rangeXMax,
      rangeYTop,
      rangeYBottom,
      skippedLogCount,
      hasData: points.length > 0,
    };
  }, [series, xScale, yScale, referenceLines, height]);

  const emitHover = useCallback(
    (pt: PlottedPoint | null) => {
      setHovered(pt);
      if (!onHoverReadout) return;
      if (!pt) {
        onHoverReadout(null);
        return;
      }
      const xText =
        typeof pt.rawX === 'number' && layout.xDec > 3
          ? formatFixedNumber(pt.rawX, layout.xDec)
          : formatNumber(pt.rawX);
      const yText =
        layout.yDec > 3 ? formatFixedNumber(pt.rawY, layout.yDec) : formatNumber(pt.rawY);
      onHoverReadout({
        kind: 'curve',
        xLabel: xLabel || 'x',
        xText,
        yLabel: yLabel || 'y',
        yText,
        yErrText: pt.yErr !== null ? formatNumber(pt.yErr) : null,
        seriesLabel: pt.seriesLabel,
        color: pt.color,
        health: pt.health,
        runId: pt.runId,
      });
    },
    [onHoverReadout, layout.xDec, layout.yDec, xLabel, yLabel],
  );

  const handleSvgPointerMove = useCallback(
    (ev: React.MouseEvent<SVGSVGElement>) => {
      if (!svgRef.current || layout.points.length === 0) return;
      const rect = svgRef.current.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const vx = ((ev.clientX - rect.left) / rect.width) * width;
      const vy = ((ev.clientY - rect.top) / rect.height) * height;
      if (
        vx < layout.pad.left - 12 ||
        vx > width - layout.pad.right + 12 ||
        vy < layout.pad.top - 12 ||
        vy > height - layout.pad.bottom + 12
      ) {
        if (hovered) emitHover(null);
        return;
      }
      let best: PlottedPoint | null = null;
      let bestScore = Infinity;
      for (const pt of layout.points) {
        const dx = pt.px - vx;
        const dy = pt.py - vy;
        // Weight horizontal distance slightly stronger for crisp vertical crosshair snapping,
        // while allowing exact selection among stacked multi-series points at the same X.
        const score = dx * dx * 1.4 + dy * dy * 0.6;
        if (score < bestScore) {
          bestScore = score;
          best = pt;
        }
      }
      if (best && (!hovered || hovered.seriesIdx !== best.seriesIdx || hovered.pointIdx !== best.pointIdx)) {
        emitHover(best);
      }
    },
    [layout.points, layout.pad, width, height, hovered, emitHover],
  );

  const showLegend = series.length > 1 || (series.length === 1 && series[0].label.trim().length > 0);
  const showHeaderStrip = showLegend || !hidePinnedReadout || layout.skippedLogCount > 0;
  const xAxisY = height - layout.pad.bottom + 4;
  const yAxisX = layout.pad.left - 4;

  const hoveredXText = hovered
    ? typeof hovered.rawX === 'number' && layout.xDec > 3
      ? formatFixedNumber(hovered.rawX, layout.xDec)
      : formatNumber(hovered.rawX)
    : '';
  const hoveredYText = hovered
    ? layout.yDec > 3
      ? formatFixedNumber(hovered.rawY, layout.yDec)
      : formatNumber(hovered.rawY)
    : '';

  return (
    <div
      className={`wb-chart-shell ${frameless ? 'is-frameless' : ''}`}
      role="figure"
      aria-label={
        ariaLabel ||
        `${stripLatexToAccessibleText(yLabel) || 'Observable'} versus ${stripLatexToAccessibleText(xLabel) || 'parameter'}`
      }
    >
      {showHeaderStrip && (
        <div className="wb-chart-header">
          <div className="wb-chart-legend">
            {showLegend &&
              layout.seriesPaths.map((sp) => (
                <span key={`${sp.seriesIdx}:${sp.label}`} className="wb-chart-legend-item">
                  <span
                    className="wb-chart-swatch"
                    style={{ backgroundColor: sp.color }}
                    aria-hidden="true"
                  />
                  <MathText text={sp.label} inlineOnly />
                </span>
              ))}
            {layout.skippedLogCount > 0 && (
              <span className="wb-chart-log-note wb-muted wb-num">
                {layout.skippedLogCount} non-positive {layout.skippedLogCount === 1 ? 'value' : 'values'} omitted on log scale
              </span>
            )}
          </div>

          {!hidePinnedReadout && layout.hasData && (
            <div className="wb-chart-readout wb-num" aria-live="polite">
              {hovered ? (
                <>
                  <span
                    className="wb-chart-swatch"
                    style={{ backgroundColor: hovered.color }}
                    aria-hidden="true"
                  />
                  {series.length > 1 && hovered.seriesLabel && (
                    <span className="wb-chart-readout-series">
                      <MathText text={hovered.seriesLabel} inlineOnly />
                    </span>
                  )}
                  <span>
                    {xLabel ? <MathText text={xLabel} inlineOnly /> : 'x'}
                    <span className="wb-chart-readout-eq">=</span>
                    <strong>{hoveredXText}</strong>
                  </span>
                  <span className="wb-chart-readout-arrow" aria-hidden="true">→</span>
                  <span>
                    {yLabel ? <MathText text={yLabel} inlineOnly /> : 'y'}
                    <span className="wb-chart-readout-eq">=</span>
                    <strong>
                      {hoveredYText}
                      {hovered.yErr !== null ? ` ± ${formatNumber(hovered.yErr)}` : ''}
                    </strong>
                  </span>
                  {hovered.health && hovered.health !== 'pass' && (
                    <span className={`wb-chart-readout-health is-${hovered.health}`}>
                      · {hovered.health === 'warn' ? 'unconverged' : hovered.health}
                    </span>
                  )}
                  {hovered.runId && onSelectRunId && (
                    <span className="wb-chart-readout-hint">· click to inspect</span>
                  )}
                </>
              ) : (
                <span className="wb-muted">
                  {layout.points.length} {layout.points.length === 1 ? 'point' : 'points'} · hover curve to inspect
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {!layout.hasData ? (
        <div className="wb-empty wb-empty-compact">
          <p className="wb-empty-title">No plottable points for this selection</p>
          <p className="wb-empty-sub">
            {layout.skippedLogCount > 0
              ? 'All points have non-positive coordinates and cannot be drawn on a logarithmic axis. Switch to linear scale.'
              : 'Choose a numeric observable or relax slice filters.'}
          </p>
        </div>
      ) : (
        <div className="wb-chart-stage">
          {yLabel && (
            <div className="wb-chart-ylabel">
              <span className="wb-chart-ylabel-inner">
                <MathText text={yLabel} inlineOnly />
              </span>
            </div>
          )}

          <div className="wb-chart-svg-wrap">
            <svg
              ref={svgRef}
              className="wb-chart-svg"
              viewBox={`0 0 ${width} ${height}`}
              preserveAspectRatio="xMidYMid meet"
              onMouseMove={handleSvgPointerMove}
              onMouseLeave={() => emitHover(null)}
            >
              {/* Minimal Tufte horizontal hairlines + outward Y ticks */}
              {layout.yTicksNum.map((tv, idx) => {
                const py = layout.mapY(tv);
                if (py === null) return null;
                return (
                  <g key={`yt:${idx}`}>
                    <line
                      x1={layout.pad.left}
                      x2={width - layout.pad.right}
                      y1={py}
                      y2={py}
                      className="wb-chart-gridline"
                    />
                    <line
                      x1={yAxisX - 4}
                      x2={yAxisX}
                      y1={py}
                      y2={py}
                      className="wb-chart-tick-mark"
                    />
                    <text
                      x={yAxisX - 8}
                      y={py + 3.5}
                      textAnchor="end"
                      className="wb-chart-tick wb-num"
                    >
                      {layout.yTickLabels[idx] ?? formatFixedNumber(tv, layout.yDec)}
                    </text>
                  </g>
                );
              })}

              {/* Clean outward X ticks (zero vertical gridline clutter) */}
              {layout.isNumericX
                ? layout.xTicksNum.map((tv, idx) => {
                    const px = layout.mapX(tv);
                    if (px === null) return null;
                    return (
                      <g key={`xt:${idx}`}>
                        <line
                          x1={px}
                          x2={px}
                          y1={xAxisY}
                          y2={xAxisY + 4}
                          className="wb-chart-tick-mark"
                        />
                        <text
                          x={px}
                          y={xAxisY + 16}
                          textAnchor="middle"
                          className="wb-chart-tick wb-num"
                        >
                          {layout.xTickLabels[idx] ?? formatFixedNumber(tv, layout.xDec)}
                        </text>
                      </g>
                    );
                  })
                : layout.categories.map((cat, idx) => {
                    const px = layout.mapX(cat, 0);
                    if (px === null) return null;
                    const shortCat = cat.length > 16 ? `${cat.slice(0, 15)}…` : cat;
                    return (
                      <g key={`xc:${idx}`}>
                        <line
                          x1={px}
                          x2={px}
                          y1={xAxisY}
                          y2={xAxisY + 4}
                          className="wb-chart-tick-mark"
                        />
                        <text
                          x={px}
                          y={xAxisY + 16}
                          textAnchor="middle"
                          className="wb-chart-tick"
                        >
                          {shortCat}
                        </text>
                      </g>
                    );
                  })}

              {/* Tufte range-frame X & Y axes spanning exact observed data extent */}
              <line
                x1={layout.rangeXMin}
                x2={layout.rangeXMax}
                y1={xAxisY}
                y2={xAxisY}
                className="wb-chart-axis wb-chart-range-axis"
              />
              <line
                x1={yAxisX}
                x2={yAxisX}
                y1={layout.rangeYTop}
                y2={layout.rangeYBottom}
                className="wb-chart-axis wb-chart-range-axis"
              />

              {referenceLines.map((ref, ri) => {
                const dash = ref.style === 'solid' ? undefined : '4 3';
                if (ref.axis === 'y') {
                  const py = layout.mapY(ref.value);
                  if (py === null || py < layout.pad.top - 2 || py > height - layout.pad.bottom + 2) return null;
                  return (
                    <g key={`ref:${ri}`}>
                      <line
                        x1={layout.pad.left}
                        x2={width - layout.pad.right}
                        y1={py}
                        y2={py}
                        stroke="var(--ep-stale)"
                        strokeWidth={1.2}
                        strokeDasharray={dash}
                      />
                      {ref.label && (
                        <text
                          x={width - layout.pad.right - 4}
                          y={py - 5}
                          textAnchor="end"
                          className="wb-chart-reflabel"
                        >
                          {stripLatexToAccessibleText(ref.label)}
                        </text>
                      )}
                    </g>
                  );
                }
                if (!layout.isNumericX) return null;
                const px = layout.mapX(ref.value);
                if (px === null || px < layout.pad.left - 2 || px > width - layout.pad.right + 2) return null;
                const nearRightEdge = px - layout.pad.left > layout.plotW * 0.68 || px > layout.plotW * 0.72;
                const xRefIndex = referenceLines
                  .slice(0, ri)
                  .filter((prev) => prev.axis === 'x').length;
                return (
                  <g key={`ref:${ri}`}>
                    <line
                      x1={px}
                      x2={px}
                      y1={layout.pad.top}
                      y2={height - layout.pad.bottom}
                      stroke="var(--ep-stale)"
                      strokeWidth={1.2}
                      strokeDasharray={dash}
                    />
                    {ref.label && (
                      <text
                        x={nearRightEdge ? px - 5 : px + 4}
                        y={layout.pad.top + 12 + (xRefIndex % 3) * 14}
                        textAnchor={nearRightEdge ? 'end' : 'start'}
                        className="wb-chart-reflabel"
                      >
                        {stripLatexToAccessibleText(ref.label)}
                      </text>
                    )}
                  </g>
                );
              })}

              {/* Interactive vertical crosshair on hover/focus */}
              {hovered && (
                <g className="wb-chart-crosshairs" aria-hidden="true">
                  <line
                    x1={hovered.px}
                    x2={hovered.px}
                    y1={layout.pad.top}
                    y2={height - layout.pad.bottom}
                    className="wb-chart-crosshair"
                  />
                  <circle
                    cx={hovered.px}
                    cy={hovered.py}
                    r={8}
                    fill={hovered.color}
                    fillOpacity={0.16}
                    className="wb-chart-halo"
                  />
                </g>
              )}

              {layout.seriesPaths.map((sp) =>
                sp.pathD ? (
                  <path
                    key={`line:${sp.seriesIdx}`}
                    d={sp.pathD}
                    fill="none"
                    stroke={sp.color}
                    strokeWidth={1.85}
                    strokeLinejoin="round"
                    strokeLinecap="round"
                  />
                ) : null,
              )}

              {layout.seriesPaths.map((sp) => {
                const showDots = sp.mode !== 'line' || sp.pts.length <= 24;
                return (
                  <g key={`pts:${sp.seriesIdx}`}>
                    {sp.pts.map((pt) => {
                      const isHovered =
                        hovered &&
                        hovered.seriesIdx === pt.seriesIdx &&
                        hovered.pointIdx === pt.pointIdx;
                      const errHi = pt.yErr !== null ? layout.mapY(pt.rawY + pt.yErr) : null;
                      const errLo = pt.yErr !== null ? layout.mapY(pt.rawY - pt.yErr) : null;
                      const healthStroke =
                        pt.health === 'fail'
                          ? 'var(--ep-refuted)'
                          : pt.health === 'warn'
                            ? 'var(--ep-stale)'
                            : 'var(--bg-0)';
                      const clickable = Boolean(pt.runId && onSelectRunId);

                      return (
                        <g key={`p:${pt.seriesIdx}:${pt.pointIdx}`}>
                          {errHi !== null && errLo !== null && (
                            <g stroke={sp.color} strokeWidth={1.2} opacity={0.75}>
                              <line x1={pt.px} x2={pt.px} y1={errHi} y2={errLo} />
                              <line x1={pt.px - 3} x2={pt.px + 3} y1={errHi} y2={errHi} />
                              <line x1={pt.px - 3} x2={pt.px + 3} y1={errLo} y2={errLo} />
                            </g>
                          )}
                          {(showDots || pt.isolated) && (
                            <circle
                              cx={pt.px}
                              cy={pt.py}
                              r={isHovered ? 5 : pt.isolated && !showDots ? 3 : 3.4}
                              fill={sp.color}
                              stroke={healthStroke}
                              strokeWidth={pt.health === 'fail' || pt.health === 'warn' ? 1.8 : 1.15}
                              className={clickable ? 'wb-chart-pt-clickable' : undefined}
                              tabIndex={clickable ? 0 : undefined}
                              role={clickable ? 'button' : undefined}
                              aria-label={
                                clickable
                                  ? `Inspect run at ${formatNumber(pt.rawX)}, ${formatNumber(pt.rawY)}`
                                  : undefined
                              }
                              onMouseEnter={() => emitHover(pt)}
                              onFocus={() => emitHover(pt)}
                              onBlur={() => emitHover(null)}
                              onKeyDown={(ev) => {
                                if (clickable && (ev.key === 'Enter' || ev.key === ' ')) {
                                  ev.preventDefault();
                                  onSelectRunId?.(pt.runId!);
                                }
                              }}
                              onClick={() => {
                                if (pt.runId && onSelectRunId) onSelectRunId(pt.runId);
                              }}
                            />
                          )}
                          {!showDots && !pt.isolated && (
                            <circle
                              cx={pt.px}
                              cy={pt.py}
                              r={isHovered ? 4.2 : 6}
                              fill={isHovered ? sp.color : 'transparent'}
                              className={clickable ? 'wb-chart-pt-clickable' : undefined}
                              onMouseEnter={() => emitHover(pt)}
                              onClick={() => {
                                if (pt.runId && onSelectRunId) onSelectRunId(pt.runId);
                              }}
                            />
                          )}
                        </g>
                      );
                    })}
                  </g>
                );
              })}
            </svg>
          </div>

          {xLabel && (
            <div className="wb-chart-xlabel">
              <MathText text={xLabel} inlineOnly />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
