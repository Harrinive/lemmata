import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { formatNumber } from '../../physicsFormat';
import type { InlineSeriesSpec } from '../../types';
import { MathText, stripLatexToAccessibleText } from '../MathText';

export interface Scatter3DSeries extends InlineSeriesSpec {
  runIds?: Array<string | null>;
  healths?: Array<string | null>;
}

export interface InteractiveScatter3DProps {
  series: Scatter3DSeries[];
  xLabel?: string;
  yLabel?: string;
  zLabel?: string;
  height?: number;
  onSelectRunId?: (runId: string) => void;
  ariaLabel?: string;
}

type ProjectionPreset = '3d' | 'xy' | 'xz' | 'yz';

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

interface Point3D {
  seriesIdx: number;
  pointIdx: number;
  seriesLabel: string;
  pointLabel: string | null;
  color: string;
  rawX: number;
  rawY: number;
  rawZ: number;
  nx: number;
  ny: number;
  nz: number;
  radius: number;
  runId: string | null;
}

interface ProjectedPoint {
  point: Point3D;
  sx: number;
  sy: number;
  depth: number;
  r: number;
}

function axisBounds(vals: number[]): [number, number] {
  if (vals.length === 0) return [0, 1];
  let lo = Infinity;
  let hi = -Infinity;
  for (const v of vals) {
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return [0, 1];
  if (Math.abs(hi - lo) < 1e-12) {
    const pad = Math.abs(lo) > 1e-6 ? Math.abs(lo) * 0.1 : 1.0;
    return [lo - pad, hi + pad];
  }
  const pad = (hi - lo) * 0.04;
  return [lo - pad, hi + pad];
}

function normToCube(val: number, lo: number, hi: number, halfSpan: number): number {
  const span = hi - lo;
  if (span <= 1e-15) return 0;
  return ((val - lo) / span * 2 - 1) * halfSpan;
}

export function InteractiveScatter3D({
  series,
  xLabel = 'X',
  yLabel = 'Y',
  zLabel = 'Z',
  height = 360,
  onSelectRunId,
  ariaLabel,
}: InteractiveScatter3DProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const projectedRef = useRef<ProjectedPoint[]>([]);
  const dragRef = useRef<{ active: boolean; lastX: number; lastY: number; moved: boolean }>({
    active: false,
    lastX: 0,
    lastY: 0,
    moved: false,
  });

  const [preset, setPreset] = useState<ProjectionPreset>('3d');
  const [yaw, setYaw] = useState(-0.68);
  const [pitch, setPitch] = useState(0.42);
  const [zoom, setZoom] = useState(1.0);
  const [spinning, setSpinning] = useState(false);
  const [hiddenSeries, setHiddenSeries] = useState<Record<number, boolean>>({});
  const [hovered, setHovered] = useState<Point3D | null>(null);
  const [pinned, setPinned] = useState<Point3D | null>(null);
  const [canvasWidth, setCanvasWidth] = useState(640);

  const halfSpan = 0.68;

  const { points, xBounds, yBounds, zBounds, seriesMeta } = useMemo(() => {
    const xs: number[] = [];
    const ys: number[] = [];
    const zs: number[] = [];
    const rawPts: Array<{
      seriesIdx: number;
      pointIdx: number;
      seriesLabel: string;
      pointLabel: string | null;
      color: string;
      rawX: number;
      rawY: number;
      rawZ: number;
      size: number | null;
      runId: string | null;
    }> = [];

    const meta = series.map((s, si) => ({
      index: si,
      label: s.label || `Series ${si + 1}`,
      color: (s.color && s.color.trim()) || SCIENTIFIC_PALETTE[si % SCIENTIFIC_PALETTE.length],
      count: 0,
    }));

    series.forEach((s, si) => {
      const color = meta[si].color;
      const zArr = s.z ?? [];
      const n = Math.min(s.x.length, s.y.length, zArr.length);
      for (let i = 0; i < n; i++) {
        const vx = typeof s.x[i] === 'number' ? Number(s.x[i]) : Number(s.x[i]);
        const vy = s.y[i];
        const vz = zArr[i];
        if (
          typeof vx !== 'number' ||
          typeof vy !== 'number' ||
          typeof vz !== 'number' ||
          !Number.isFinite(vx) ||
          !Number.isFinite(vy) ||
          !Number.isFinite(vz)
        ) {
          continue;
        }
        xs.push(vx);
        ys.push(vy);
        zs.push(vz);
        meta[si].count += 1;
        const sz = s.sizes && i < s.sizes.length ? s.sizes[i] : null;
        rawPts.push({
          seriesIdx: si,
          pointIdx: i,
          seriesLabel: meta[si].label,
          pointLabel: s.labels && i < s.labels.length ? s.labels[i] : null,
          color,
          rawX: vx,
          rawY: vy,
          rawZ: vz,
          size: typeof sz === 'number' && Number.isFinite(sz) ? sz : null,
          runId: s.runIds && i < s.runIds.length ? s.runIds[i] : null,
        });
      }
    });

    const xb = axisBounds(xs);
    const yb = axisBounds(ys);
    const zb = axisBounds(zs);

    const normalized: Point3D[] = rawPts.map((p) => {
      const radius =
        p.size !== null ? Math.max(2.6, Math.min(8.5, p.size)) : 3.8;
      return {
        seriesIdx: p.seriesIdx,
        pointIdx: p.pointIdx,
        seriesLabel: p.seriesLabel,
        pointLabel: p.pointLabel,
        color: p.color,
        rawX: p.rawX,
        rawY: p.rawY,
        rawZ: p.rawZ,
        nx: normToCube(p.rawX, xb[0], xb[1], halfSpan),
        ny: normToCube(p.rawY, yb[0], yb[1], halfSpan),
        nz: normToCube(p.rawZ, zb[0], zb[1], halfSpan),
        radius,
        runId: p.runId,
      };
    });

    return {
      points: normalized,
      xBounds: xb,
      yBounds: yb,
      zBounds: zb,
      seriesMeta: meta,
    };
  }, [series]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || typeof ResizeObserver === 'undefined') return;
    const obs = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width;
      if (w && w > 120) setCanvasWidth(Math.floor(w));
    });
    obs.observe(canvas);
    return () => obs.disconnect();
  }, []);

  useEffect(() => {
    if (!spinning || preset !== '3d') return;
    let raf = 0;
    const tick = () => {
      setYaw((prev) => prev + 0.0075);
      raf = window.requestAnimationFrame(tick);
    };
    raf = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(raf);
  }, [spinning, preset]);

  const applyPreset = useCallback((next: ProjectionPreset) => {
    setPreset(next);
    if (next !== '3d') setSpinning(false);
    if (next === '3d') {
      setYaw(-0.68);
      setPitch(0.42);
      setZoom(1.0);
    } else if (next === 'xy') {
      setYaw(0);
      setPitch(0);
    } else if (next === 'xz') {
      setYaw(0);
      setPitch(Math.PI / 2);
    } else if (next === 'yz') {
      setYaw(-Math.PI / 2);
      setPitch(0);
    }
  }, []);

  const toggleSeries = useCallback((si: number) => {
    setHiddenSeries((prev) => {
      const next = { ...prev, [si]: !prev[si] };
      const anyVisible = seriesMeta.some((m) => !next[m.index]);
      return anyVisible ? next : {};
    });
  }, [seriesMeta]);

  const activePoint = hovered ?? pinned;

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const W = Math.max(260, canvasWidth);
    const H = height;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(H * dpr);
    }

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    const cs = getComputedStyle(canvas);
    const fgStrong = cs.getPropertyValue('--fg-strong').trim() || '#e5e7eb';
    const fgMuted = cs.getPropertyValue('--fg-2').trim() || '#9ca3af';
    const lineColor = cs.getPropertyValue('--line').trim() || 'rgba(148,163,184,0.28)';
    const lineStrong = cs.getPropertyValue('--line-strong').trim() || 'rgba(148,163,184,0.48)';
    const monoFont = cs.getPropertyValue('--cm-font-mono').trim() || 'ui-monospace, Menlo, monospace';

    const cy = Math.cos(yaw);
    const sy = Math.sin(yaw);
    const cp = Math.cos(pitch);
    const sp = Math.sin(pitch);

    const proj = (x: number, y: number, z: number) => {
      const x1 = x * cy - z * sy;
      const z1 = x * sy + z * cy;
      const y2 = y * cp - z1 * sp;
      const z2 = y * sp + z1 * cp;
      const fov = Math.min(W, H) * 0.92 * zoom;
      if (preset !== '3d') {
        const s = fov * 0.36;
        return { sx: W * 0.5 + x1 * s, sy: H * 0.52 - y2 * s, depth: z2 };
      }
      const dist = 3.25;
      const s = fov / (dist - z2);
      return { sx: W * 0.5 + x1 * s, sy: H * 0.52 - y2 * s, depth: z2 };
    };

    const S = halfSpan;
    const corners = [
      [-S, -S, -S],
      [S, -S, -S],
      [S, S, -S],
      [-S, S, -S],
      [-S, -S, S],
      [S, -S, S],
      [S, S, S],
      [-S, S, S],
    ].map(([x, y, z]) => proj(x, y, z));

    const cubeEdges: Array<[number, number]> = [
      [0, 1], [1, 2], [2, 3], [3, 0],
      [4, 5], [5, 6], [6, 7], [7, 4],
      [0, 4], [1, 5], [2, 6], [3, 7],
    ];
    ctx.strokeStyle = lineColor;
    ctx.lineWidth = 1;
    for (const [a, b] of cubeEdges) {
      ctx.beginPath();
      ctx.moveTo(corners[a].sx, corners[a].sy);
      ctx.lineTo(corners[b].sx, corners[b].sy);
      ctx.stroke();
    }

    // Highlight primary coordinate triad from (-S, -S, -S)
    ctx.strokeStyle = lineStrong;
    ctx.lineWidth = 1.4;
    for (const endIdx of [1, 3, 4]) {
      ctx.beginPath();
      ctx.moveTo(corners[0].sx, corners[0].sy);
      ctx.lineTo(corners[endIdx].sx, corners[endIdx].sy);
      ctx.stroke();
    }

    // Axis endpoint labels + numeric min/max hints
    const xTitle = stripLatexToAccessibleText(xLabel) || 'X';
    const yTitle = stripLatexToAccessibleText(yLabel) || 'Y';
    const zTitle = stripLatexToAccessibleText(zLabel) || 'Z';

    ctx.font = `11px ${monoFont}`;
    ctx.fillStyle = fgMuted;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    const labelDefs = [
      { pos: [0, -S - 0.16, -S - 0.08] as const, text: `${xTitle} [${formatNumber(xBounds[0])}, ${formatNumber(xBounds[1])}]` },
      { pos: [-S - 0.18, 0, -S - 0.08] as const, text: `${yTitle} [${formatNumber(yBounds[0])}, ${formatNumber(yBounds[1])}]` },
      { pos: [-S - 0.12, -S - 0.14, 0.12] as const, text: `${zTitle} [${formatNumber(zBounds[0])}, ${formatNumber(zBounds[1])}]` },
    ];
    for (const ld of labelDefs) {
      const p = proj(ld.pos[0], ld.pos[1], ld.pos[2]);
      ctx.fillText(ld.text, p.sx, p.sy);
    }

    // Project and depth-sort visible points
    const projected: ProjectedPoint[] = [];
    for (const pt of points) {
      if (hiddenSeries[pt.seriesIdx]) continue;
      const p = proj(pt.nx, pt.ny, pt.nz);
      const depthBoost = preset === '3d' ? 0.78 + 0.26 * (p.depth + 1) : 1.0;
      projected.push({
        point: pt,
        sx: p.sx,
        sy: p.sy,
        depth: p.depth,
        r: Math.max(2.2, pt.radius * depthBoost * Math.min(1.25, Math.max(0.8, zoom * 0.92))),
      });
    }
    projected.sort((a, b) => a.depth - b.depth);
    projectedRef.current = projected;

    for (const item of projected) {
      const isSelected =
        activePoint !== null &&
        item.point.seriesIdx === activePoint.seriesIdx &&
        item.point.pointIdx === activePoint.pointIdx;

      ctx.beginPath();
      ctx.arc(item.sx, item.sy, isSelected ? item.r + 3 : item.r, 0, Math.PI * 2);
      ctx.fillStyle = item.point.color;
      ctx.globalAlpha = isSelected ? 1.0 : 0.84;
      ctx.fill();
      ctx.globalAlpha = 1.0;
      ctx.lineWidth = isSelected ? 2.2 : 0.75;
      ctx.strokeStyle = isSelected ? fgStrong : 'rgba(0,0,0,0.45)';
      ctx.stroke();
    }
  }, [
    activePoint,
    canvasWidth,
    height,
    hiddenSeries,
    pitch,
    points,
    preset,
    xBounds,
    xLabel,
    yBounds,
    yLabel,
    yaw,
    zBounds,
    zLabel,
    zoom,
  ]);

  useEffect(() => {
    draw();
  }, [draw]);

  const hitTest = useCallback((clientX: number, clientY: number): Point3D | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const cx = clientX - rect.left;
    const cy = clientY - rect.top;
    const pts = projectedRef.current;
    let best: Point3D | null = null;
    let bestDist = 14;
    for (let i = pts.length - 1; i >= 0; i--) {
      const d = Math.hypot(pts[i].sx - cx, pts[i].sy - cy);
      if (d < bestDist) {
        bestDist = d;
        best = pts[i].point;
      }
    }
    return best;
  }, []);

  if (points.length === 0) {
    return (
      <div className="wb-empty wb-empty-compact">
        <p className="wb-muted">No finite 3D coordinates available for this view.</p>
      </div>
    );
  }

  return (
    <div
      className="wb-chart-shell wb-scatter3d-shell"
      role="region"
      aria-label={ariaLabel || 'Interactive 3D scatter plot'}
    >
      <div className="wb-chart-header wb-scatter3d-toolbar">
        <div className="wb-chip-row">
          <div className="wb-segmented" role="group" aria-label="3D view projection">
            {(
              [
                ['3d', '3D'],
                ['xy', 'X–Y'],
                ['xz', 'X–Z'],
                ['yz', 'Y–Z'],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className={`wb-segmented-btn ${preset === k ? 'is-active' : ''}`}
                aria-pressed={preset === k}
                onClick={() => applyPreset(k)}
              >
                {lbl}
              </button>
            ))}
          </div>

          {preset === '3d' && (
            <button
              type="button"
              className={`wb-btn wb-btn-subtle wb-btn-xs ${spinning ? 'is-active' : ''}`}
              aria-pressed={spinning}
              onClick={() => setSpinning((v) => !v)}
            >
              {spinning ? 'Spin: On' : 'Spin'}
            </button>
          )}
          <button
            type="button"
            className="wb-btn wb-btn-subtle wb-btn-xs"
            onClick={() => applyPreset('3d')}
          >
            Reset
          </button>
        </div>

        <div className="wb-chart-readout">
          {activePoint ? (
            <>
              <span
                className="wb-scatter3d-swatch"
                style={{ backgroundColor: activePoint.color }}
                aria-hidden="true"
              />
              <span className="wb-chart-readout-series">
                {activePoint.pointLabel
                  ? `${activePoint.seriesLabel} · ${activePoint.pointLabel}`
                  : activePoint.seriesLabel}
              </span>
              <span className="wb-chart-readout-eq">·</span>
              <span>
                <MathText text={xLabel} inlineOnly />=<strong>{formatNumber(activePoint.rawX)}</strong>
              </span>
              <span>
                <MathText text={yLabel} inlineOnly />=<strong>{formatNumber(activePoint.rawY)}</strong>
              </span>
              <span>
                <MathText text={zLabel} inlineOnly />=<strong>{formatNumber(activePoint.rawZ)}</strong>
              </span>
            </>
          ) : (
            <span className="wb-chart-readout-hint">
              Drag to orbit · Scroll to zoom · Hover or click points ({points.length} pts)
            </span>
          )}
        </div>
      </div>

      {seriesMeta.length > 0 && (
        <div className="wb-scatter3d-legend" role="group" aria-label="Toggle 3D series">
          {seriesMeta.map((m) => {
            const isHidden = Boolean(hiddenSeries[m.index]);
            return (
              <button
                key={m.index}
                type="button"
                className={`wb-pill wb-scatter3d-pill ${isHidden ? 'is-muted' : 'is-active'}`}
                aria-pressed={!isHidden}
                onClick={() => toggleSeries(m.index)}
              >
                <span
                  className="wb-scatter3d-swatch"
                  style={{ backgroundColor: m.color }}
                  aria-hidden="true"
                />
                <MathText text={m.label} inlineOnly />
                <span className="wb-muted">({m.count})</span>
              </button>
            );
          })}
        </div>
      )}

      <div className="wb-scatter3d-stage" style={{ height }}>
        <canvas
          ref={canvasRef}
          className="wb-scatter3d-canvas"
          style={{ width: '100%', height: `${height}px` }}
          onPointerDown={(ev) => {
            dragRef.current = {
              active: true,
              lastX: ev.clientX,
              lastY: ev.clientY,
              moved: false,
            };
            ev.currentTarget.setPointerCapture(ev.pointerId);
          }}
          onPointerMove={(ev) => {
            if (dragRef.current.active) {
              const dx = ev.clientX - dragRef.current.lastX;
              const dy = ev.clientY - dragRef.current.lastY;
              if (Math.abs(dx) > 2 || Math.abs(dy) > 2) {
                dragRef.current.moved = true;
                if (preset !== '3d') setPreset('3d');
                if (spinning) setSpinning(false);
                setYaw((prev) => prev + dx * 0.01);
                setPitch((prev) => Math.max(-1.5, Math.min(1.5, prev + dy * 0.01)));
                dragRef.current.lastX = ev.clientX;
                dragRef.current.lastY = ev.clientY;
              }
              return;
            }
            const hit = hitTest(ev.clientX, ev.clientY);
            setHovered(hit);
          }}
          onPointerUp={(ev) => {
            const wasMoved = dragRef.current.moved;
            dragRef.current.active = false;
            if (!wasMoved) {
              const hit = hitTest(ev.clientX, ev.clientY);
              setPinned((prev) =>
                hit &&
                prev &&
                prev.seriesIdx === hit.seriesIdx &&
                prev.pointIdx === hit.pointIdx
                  ? null
                  : hit,
              );
              if (hit?.runId && onSelectRunId) {
                onSelectRunId(hit.runId);
              }
            }
          }}
          onPointerLeave={() => {
            dragRef.current.active = false;
            setHovered(null);
          }}
          onWheel={(ev) => {
            ev.preventDefault();
            const factor = ev.deltaY < 0 ? 1.08 : 0.92;
            setZoom((prev) => Math.max(0.55, Math.min(2.4, prev * factor)));
          }}
        />
      </div>
    </div>
  );
}
