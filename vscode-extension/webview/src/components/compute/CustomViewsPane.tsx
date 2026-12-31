import { useEffect, useMemo, useState } from 'react';

import {
  basenameOf,
  formatComplexProjectionLabel,
  formatNumber,
  humanizePhysicsKey,
  humanizeRegimeValue,
  rankObservableKeys,
  sanitizeDisplayText,
} from '../../physicsFormat';
import type {
  AxisScale,
  ComplexMode,
  DatasetSlicePayload,
  Hdf5SeriesSource,
  InspectorCard,
  InspectorParamSpec,
  InspectorRunResult,
  ReferenceLineSpec,
  StudyDetail,
  StudyInspectorSpec,
  StudyRunRow,
  StudyViewSpec,
  WorkbenchTransport,
} from '../../types';
import { MathText, normalizeProseEscapes, stripLatexToAccessibleText } from '../MathText';
import { openFigureFile } from '../../transport';
import {
  axisValueKey,
  formatHdf5AxisLabel,
  getRunAxisValue,
  getRunObservableValue,
  StaticHeatmapGrid,
  summarizeHeatmapCell,
} from './HeatmapExplorer';
import { type ChartSeries, InteractiveChart } from './InteractiveChart';
import { InteractiveScatter3D, type Scatter3DSeries } from './InteractiveScatter3D';
import { cleanRunDisplayName, healthLabel } from './RunInspectorDrawer';

export interface StudyInspectorsSectionProps {
  studyDetail: StudyDetail;
  transport: WorkbenchTransport;
}

function filterRunsByFixed(runs: StudyRunRow[], sliceFixed?: Record<string, unknown>): StudyRunRow[] {
  if (!sliceFixed || Object.keys(sliceFixed).length === 0) return runs;
  const entries = Object.entries(sliceFixed);
  return runs.filter((r) =>
    entries.every(([k, expected]) => axisValueKey(getRunAxisValue(r, k)) === axisValueKey(expected)),
  );
}

function buildViewSeries(
  view: StudyViewSpec,
  studyDetail: StudyDetail,
): { series: ChartSeries[]; xLabel: string; yLabel: string } {
  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  if (view.kind === 'series_data' || (view.series && view.series.length > 0)) {
    return {
      series: (view.series ?? []).map((s) => ({ ...s })),
      xLabel: view.x_label || (view.x ? humanizePhysicsKey(view.x, paramLabels) : ''),
      yLabel:
        view.y_label ||
        (view.y && view.y.length === 1 ? humanizePhysicsKey(view.y[0], obsLabels) : ''),
    };
  }

  const xKey = view.x || '';
  const yKeys = view.y && view.y.length > 0 ? view.y : [];
  const filteredRuns = filterRunsByFixed(studyDetail.runs, view.slice_fixed);
  const mode = view.kind === 'scatter' ? 'scatter' : 'both';

  const series: ChartSeries[] = [];
  if (view.color_by && yKeys.length >= 1) {
    const groups = new Map<string, { display: string; runs: StudyRunRow[] }>();
    for (const r of filteredRuns) {
      const gv = getRunAxisValue(r, view.color_by);
      const gk = axisValueKey(gv);
      const existing = groups.get(gk);
      if (existing) {
        existing.runs.push(r);
      } else {
        groups.set(gk, {
          display: `${humanizePhysicsKey(view.color_by, paramLabels)} = ${humanizeRegimeValue(gv)}`,
          runs: [r],
        });
      }
    }
    for (const yKey of yKeys) {
      for (const grp of groups.values()) {
        const xs: Array<number | string> = [];
        const ys: Array<number | null> = [];
        const runIds: Array<string | null> = [];
        const healths: Array<string | null> = [];
        for (const r of grp.runs) {
          const xv = getRunAxisValue(r, xKey);
          const yv = getRunObservableValue(r, yKey);
          if (xv === undefined || xv === null) continue;
          xs.push(typeof xv === 'number' ? xv : String(xv));
          ys.push(typeof yv === 'number' && Number.isFinite(yv) ? yv : null);
          runIds.push(r.run_id);
          healths.push(r.health);
        }
        const label =
          yKeys.length > 1
            ? `${humanizePhysicsKey(yKey, obsLabels)} · ${grp.display}`
            : grp.display;
        series.push({ label, x: xs, y: ys, mode, runIds, healths });
      }
    }
  } else {
    for (const yKey of yKeys) {
      const xs: Array<number | string> = [];
      const ys: Array<number | null> = [];
      const runIds: Array<string | null> = [];
      const healths: Array<string | null> = [];
      for (const r of filteredRuns) {
        const xv = getRunAxisValue(r, xKey);
        const yv = getRunObservableValue(r, yKey);
        if (xv === undefined || xv === null) continue;
        xs.push(typeof xv === 'number' ? xv : String(xv));
        ys.push(typeof yv === 'number' && Number.isFinite(yv) ? yv : null);
        runIds.push(r.run_id);
        healths.push(r.health);
      }
      series.push({
        label: humanizePhysicsKey(yKey, obsLabels),
        x: xs,
        y: ys,
        mode,
        runIds,
        healths,
      });
    }
  }

  return {
    series,
    xLabel: view.x_label || humanizePhysicsKey(xKey, paramLabels),
    yLabel:
      view.y_label ||
      (yKeys.length === 1 ? humanizePhysicsKey(yKeys[0], obsLabels) : 'Observables'),
  };
}

function buildViewScatter3D(
  view: StudyViewSpec,
  studyDetail: StudyDetail,
): { series: Scatter3DSeries[]; xLabel: string; yLabel: string; zLabel: string } {
  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  if (view.series && view.series.length > 0) {
    return {
      series: view.series.map((s) => ({ ...s })),
      xLabel: view.x_label || (view.x ? humanizePhysicsKey(view.x, paramLabels) : 'X'),
      yLabel:
        view.y_label ||
        (view.y && view.y.length >= 1 ? humanizePhysicsKey(view.y[0], obsLabels) : 'Y'),
      zLabel: view.z_label || (view.z ? humanizePhysicsKey(view.z, obsLabels) : 'Z'),
    };
  }

  const xKey = view.x || '';
  const yKey = view.y?.[0] || '';
  const zKey = view.z || '';
  const filteredRuns = filterRunsByFixed(studyDetail.runs, view.slice_fixed);

  const readVal = (r: StudyRunRow, k: string): number | null => {
    const raw = getRunObservableValue(r, k) ?? getRunAxisValue(r, k);
    return typeof raw === 'number' && Number.isFinite(raw) ? raw : null;
  };

  const groups = new Map<string, { display: string; runs: StudyRunRow[] }>();
  if (view.color_by) {
    for (const r of filteredRuns) {
      const gv = getRunAxisValue(r, view.color_by);
      const gk = axisValueKey(gv);
      const existing = groups.get(gk);
      if (existing) {
        existing.runs.push(r);
      } else {
        groups.set(gk, {
          display: `${humanizePhysicsKey(view.color_by, paramLabels)} = ${humanizeRegimeValue(gv)}`,
          runs: [r],
        });
      }
    }
  } else {
    groups.set('__all__', { display: view.title || 'Runs', runs: filteredRuns });
  }

  const series: Scatter3DSeries[] = [];
  for (const grp of groups.values()) {
    const xs: number[] = [];
    const ys: Array<number | null> = [];
    const zs: Array<number | null> = [];
    const runIds: Array<string | null> = [];
    const healths: Array<string | null> = [];
    for (const r of grp.runs) {
      const xv = readVal(r, xKey);
      const yv = readVal(r, yKey);
      const zv = readVal(r, zKey);
      if (xv === null || yv === null || zv === null) continue;
      xs.push(xv);
      ys.push(yv);
      zs.push(zv);
      runIds.push(r.run_id);
      healths.push(r.health);
    }
    if (xs.length > 0) {
      series.push({ label: grp.display, x: xs, y: ys, z: zs, mode: 'scatter', runIds, healths });
    }
  }

  return {
    series,
    xLabel: view.x_label || (xKey ? humanizePhysicsKey(xKey, { ...paramLabels, ...obsLabels }) : 'X') || 'X',
    yLabel: view.y_label || (yKey ? humanizePhysicsKey(yKey, { ...paramLabels, ...obsLabels }) : 'Y') || 'Y',
    zLabel: view.z_label || (zKey ? humanizePhysicsKey(zKey, { ...paramLabels, ...obsLabels }) : 'Z') || 'Z',
  };
}

function buildViewHeatmap(view: StudyViewSpec, studyDetail: StudyDetail) {
  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  if (view.grid && view.grid.length > 0) {
    return {
      grid: view.grid,
      xValues:
        view.x_values && view.x_values.length > 0
          ? view.x_values
          : (view.grid[0] ?? []).map((_, i) => i),
      yValues:
        view.y_values && view.y_values.length > 0
          ? view.y_values
          : view.grid.map((_, i) => i),
      xLabel: view.x_label || (view.x ? humanizePhysicsKey(view.x, paramLabels) : 'X'),
      yLabel: view.y_label || (view.y?.[0] ? humanizePhysicsKey(view.y[0], paramLabels) : 'Y'),
      zLabel: view.z_label || (view.z ? humanizePhysicsKey(view.z, obsLabels) : 'Value'),
    };
  }

  const xKey = view.x || '';
  const yKey = view.y?.[0] || '';
  const zKey = view.z || '';
  if (!xKey || !yKey || !zKey) return null;

  const runs = filterRunsByFixed(studyDetail.runs, view.slice_fixed);
  const xVals: Array<number | string | boolean> = [];
  const yVals: Array<number | string | boolean> = [];
  const seenX = new Set<string>();
  const seenY = new Set<string>();
  for (const r of runs) {
    const xv = getRunAxisValue(r, xKey);
    const yv = getRunAxisValue(r, yKey);
    if (typeof xv === 'number' || typeof xv === 'string' || typeof xv === 'boolean') {
      const k = axisValueKey(xv);
      if (!seenX.has(k)) {
        seenX.add(k);
        xVals.push(xv);
      }
    }
    if (typeof yv === 'number' || typeof yv === 'string' || typeof yv === 'boolean') {
      const k = axisValueKey(yv);
      if (!seenY.has(k)) {
        seenY.add(k);
        yVals.push(yv);
      }
    }
  }
  if (xVals.every((v) => typeof v === 'number')) xVals.sort((a, b) => Number(a) - Number(b));
  if (yVals.every((v) => typeof v === 'number')) yVals.sort((a, b) => Number(a) - Number(b));

  const xIdx = new Map(xVals.map((v, i) => [axisValueKey(v), i]));
  const yIdx = new Map(yVals.map((v, i) => [axisValueKey(v), i]));
  const grid: Array<Array<number | null>> = yVals.map(() => xVals.map(() => null));
  const runIdGrid: Array<Array<string | null>> = yVals.map(() => xVals.map(() => null));

  const buckets: StudyRunRow[][][] = yVals.map(() => xVals.map(() => []));
  for (const r of runs) {
    const xi = xIdx.get(axisValueKey(getRunAxisValue(r, xKey)));
    const yi = yIdx.get(axisValueKey(getRunAxisValue(r, yKey)));
    if (xi === undefined || yi === undefined) continue;
    buckets[yi][xi].push(r);
  }

  const cells = buckets.map(row => row.map(runs => summarizeHeatmapCell(runs, zKey)));
  cells.forEach((row, yi) => row.forEach((cell, xi) => {
    grid[yi][xi] = cell.value;
    runIdGrid[yi][xi] = cell.runId;
  }));
  return {
    overlapGrid: cells.map(row => row.map(cell => cell.runIds.length)),
    contributorIdsGrid: cells.map(row => row.map(cell => cell.contributorIds)),
    runIdsGrid: cells.map(row => row.map(cell => cell.runIds)),
    healthGrid: cells.map(row => row.map(cell => cell.health)),
    grid,
    xValues: xVals,
    yValues: yVals,
    xLabel: view.x_label || humanizePhysicsKey(xKey, paramLabels),
    yLabel: view.y_label || humanizePhysicsKey(yKey, paramLabels),
    zLabel: view.z_label || humanizePhysicsKey(zKey, obsLabels),
    runIdGrid,
  };
}

function renderInspectorCard(
  card: InspectorCard,
  idx: number,
  studyDetail: StudyDetail,
  transport: WorkbenchTransport,
) {
  const obsLabels = studyDetail.observable_labels;
  const paramLabels = studyDetail.parameter_labels;

  return (
    <div key={idx} className="wb-inspector-card">
      {card.title && (
        <h5 className="wb-inspector-card-title">
          <MathText text={sanitizeDisplayText(card.title)} />
        </h5>
      )}

      {card.kind === 'markdown' && card.markdown && (
        <div className="wb-inspector-md">
          {normalizeProseEscapes(card.markdown).split(/\n{2,}/).map((block, pIdx) => {
            const trimmed = block.trim();
            const fence = /^```[a-zA-Z0-9_-]*\n([\s\S]*?)\n```$/.exec(trimmed);
            if (fence) {
              return (
                <pre key={pIdx} className="wb-inspector-code">
                  <code>{fence[1]}</code>
                </pre>
              );
            }
            return (
              <p key={pIdx}>
                <MathText text={sanitizeDisplayText(trimmed)} />
              </p>
            );
          })}
        </div>
      )}

      {card.kind === 'metrics' && card.metrics && (
        <dl className="wb-kv-grid wb-inspector-metrics">
          {Object.entries(card.metrics).map(([mk, mv]) => (
            <div key={mk} className="wb-kv-item">
              <dt className="wb-kv-key">
                <MathText text={humanizePhysicsKey(mk, obsLabels)} inlineOnly />
              </dt>
              <dd className="wb-kv-val wb-num">{humanizeRegimeValue(mv)}</dd>
            </div>
          ))}
        </dl>
      )}

      {card.kind === 'table' && card.columns && card.rows && (
        <div className="wb-diff-scroll" tabIndex={0} role="region" aria-label={card.title || 'Inspector table'}>
          <table className="wb-diff-table">
            <thead>
              <tr>
                {card.columns.map((col) => (
                  <th key={col} scope="col">
                    <MathText text={humanizePhysicsKey(col, obsLabels ?? paramLabels)} inlineOnly />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {card.rows.map((r, rIdx) => (
                <tr key={rIdx}>
                  {card.columns!.map((col) => (
                    <td key={col} className="wb-num">
                      {humanizeRegimeValue(r[col])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {card.kind === 'curve' && card.series && (
        <InteractiveChart
          series={card.series}
          xLabel={card.x_label}
          yLabel={card.y_label}
          xScale={card.x_scale ?? 'linear'}
          yScale={card.y_scale ?? 'linear'}
          referenceLines={card.reference_lines}
        />
      )}

      {card.kind === 'scatter3d' && card.series && (
        <InteractiveScatter3D
          series={card.series}
          xLabel={card.x_label}
          yLabel={card.y_label}
          zLabel={card.z_label}
          ariaLabel={stripLatexToAccessibleText(card.title) || 'Inspector 3D scatter'}
        />
      )}

      {card.kind === 'heatmap' && card.grid && card.grid.length > 0 && (
        <StaticHeatmapGrid
          grid={card.grid}
          xValues={
            card.x_values && card.x_values.length > 0
              ? card.x_values
              : (card.grid[0] ?? []).map((_, i) => i)
          }
          yValues={
            card.y_values && card.y_values.length > 0
              ? card.y_values
              : card.grid.map((_, i) => i)
          }
          xLabel={card.x_label || 'X'}
          yLabel={card.y_label || 'Y'}
          zLabel={card.z_label}
          zScale={card.z_scale ?? 'linear'}
        />
      )}

      {card.kind === 'figure' && (() => {
        const src = transport.resolveImageUrl(
          card.figure_path,
          card.figure_url,
          card.figure_data_uri,
        );
        return (
          <figure className="wb-gallery-card">
            {src && (
              <div className="wb-gallery-img-wrap">
                <div className="wb-figure-mat">
                  <img
                    src={src}
                    alt={stripLatexToAccessibleText(card.title || card.caption) || 'Inspector figure'}
                    className="wb-gallery-img"
                    loading="eager"
                  />
                </div>
              </div>
            )}
            <figcaption className="wb-gallery-cap">
              <span className="wb-muted">
                {card.caption ? (
                  <MathText text={sanitizeDisplayText(card.caption)} inlineOnly />
                ) : card.figure_path ? (
                  basenameOf(card.figure_path)
                ) : (
                  'Generated figure'
                )}
              </span>
              {card.figure_path && (
                <div className="wb-figure-actions">
                  <button
                    type="button"
                    className="wb-link-btn"
                    onClick={(ev) =>
                      openFigureFile(transport, card.figure_path!, 'split', ev.currentTarget)
                    }
                  >
                    Split
                  </button>
                  <span className="wb-figure-action-sep" aria-hidden="true">
                    ·
                  </span>
                  <button
                    type="button"
                    className="wb-link-btn"
                    onClick={(ev) =>
                      openFigureFile(transport, card.figure_path!, 'window', ev.currentTarget)
                    }
                  >
                    New window
                  </button>
                </div>
              )}
            </figcaption>
          </figure>
        );
      })()}
    </div>
  );
}

function defaultInspectorParamValues(params: InspectorParamSpec[]): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const p of params) {
    if (p.default !== undefined && p.default !== null) {
      out[p.name] = p.default;
    } else if (p.kind === 'boolean') {
      out[p.name] = false;
    } else if (p.kind === 'select' && p.options && p.options.length > 0) {
      out[p.name] = p.options[0];
    } else if (p.kind === 'slider' || p.kind === 'number') {
      out[p.name] = p.min ?? 0;
    } else {
      out[p.name] = '';
    }
  }
  return out;
}

function isHdf5BackedView(view: StudyViewSpec): boolean {
  return Boolean(view.data_source || (view.series_sources && view.series_sources.length > 0));
}

function parseInitialSliceIndices(
  selection: string | undefined,
  sliceAxes: number[],
): Record<number, number> {
  const out: Record<number, number> = {};
  const tokens = (selection ?? '')
    .split(',')
    .map((t) => t.trim())
    .filter(Boolean);
  for (const ax of sliceAxes) {
    const tok = tokens[ax];
    const parsed = tok !== undefined && /^-?\d+$/.test(tok) ? Number(tok) : 0;
    out[ax] = Number.isFinite(parsed) && parsed >= 0 ? parsed : 0;
  }
  return out;
}

function buildSelectionWithOverrides(
  baseSelection: string | undefined,
  shape: number[],
  overrides: Record<number, number>,
): string {
  const ndim = shape.length;
  const raw = (baseSelection ?? ':').trim();
  if (ndim === 0) return raw || ':';

  let tokens: string[];
  if (!raw || raw === ':' || raw === '...') {
    tokens =
      ndim > 2
        ? [...shape.slice(0, -2).map(() => '0'), ':', ':']
        : shape.map(() => ':');
  } else {
    tokens = raw.split(',').map((t) => t.trim());
    const ellIdx = tokens.indexOf('...');
    if (ellIdx >= 0) {
      const missing = Math.max(0, ndim - (tokens.length - 1));
      tokens = [
        ...tokens.slice(0, ellIdx),
        ...Array.from({ length: missing }, () => ':'),
        ...tokens.slice(ellIdx + 1),
      ];
    }
    while (tokens.length < ndim) tokens.push(':');
  }

  for (const [axKey, val] of Object.entries(overrides)) {
    const ax = Number(axKey);
    if (Number.isInteger(ax) && ax >= 0 && ax < tokens.length) {
      const maxIdx = Math.max(0, (shape[ax] ?? 1) - 1);
      tokens[ax] = String(Math.max(0, Math.min(maxIdx, val)));
    }
  }
  return tokens.join(', ');
}

function resampleCoordsToLen(raw: number[], targetLen: number): number[] | null {
  if (targetLen <= 0 || raw.length === 0) return null;
  if (raw.length === targetLen) return raw;
  if (raw.length > targetLen) {
    const stride = Math.ceil(raw.length / targetLen);
    const sampled: number[] = [];
    for (let i = 0; i < raw.length; i += stride) sampled.push(raw[i]);
    if (sampled.length === targetLen) return sampled;
  }
  return null;
}

function transposeGrid2D<T>(grid: T[][]): T[][] {
  const rows = grid.length;
  const cols = grid[0]?.length ?? 0;
  if (rows === 0 || cols === 0) return [];
  const out: T[][] = Array.from({ length: cols }, () => new Array<T>(rows));
  for (let r = 0; r < rows; r++) {
    const row = grid[r];
    for (let c = 0; c < cols; c++) {
      out[c][r] = row[c];
    }
  }
  return out;
}

async function fetchHdf5SourceSlice(
  transport: WorkbenchTransport,
  src: Hdf5SeriesSource,
  selection: string,
  complexMode: ComplexMode,
): Promise<{
  payload: DatasetSlicePayload;
  grid2D: Array<Array<number | null>>;
  xCoords?: number[];
  yCoords?: number[];
  xLabel?: string;
  yLabel?: string;
  transposed: boolean;
  xMismatch: boolean;
  yMismatch: boolean;
  axisWarning?: string;
}> {
  const payload = await transport.call<DatasetSlicePayload>('data.slice', {
    path: src.path,
    dataset: src.dataset,
    selection,
    complex_mode: complexMode,
    max_points_1d: 1024,
    max_grid_2d: 256,
    ...(src.x_dataset ? { x_dataset: src.x_dataset } : {}),
    ...(src.y_dataset ? { y_dataset: src.y_dataset } : {}),
  });

  const normDs = (p?: string | null) => (p ? '/' + p.trim().replace(/^\/+/, '') : '');
  const resolvedXName =
    payload.view_kind === '2d' ? normDs(payload.axis_names?.[1]) : normDs(payload.axis_names?.[0]);
  const resolvedYName = payload.view_kind === '2d' ? normDs(payload.axis_names?.[0]) : '';
  const reqXName = normDs(src.x_dataset);
  const reqYName = normDs(src.y_dataset);

  const loadCoordNums = async (
    dsPath: string | null | undefined,
    reqNorm: string,
  ): Promise<{ nums: number[] | null; fetchError: boolean }> => {
    if (!dsPath || !reqNorm) return { nums: null, fetchError: false };
    if (payload.view_kind === '2d') {
      if (reqNorm === resolvedXName && payload.x_coords_2d.length > 0) {
        return { nums: payload.x_coords_2d, fetchError: false };
      }
      if (reqNorm === resolvedYName && payload.y_coords_2d.length > 0) {
        return { nums: payload.y_coords_2d, fetchError: false };
      }
    } else if (reqNorm === resolvedXName && payload.coords_1d.length > 0) {
      return { nums: payload.coords_1d, fetchError: false };
    }
    try {
      const sl = await transport.call<DatasetSlicePayload>('data.slice', {
        path: src.path,
        dataset: dsPath,
        selection: ':',
        complex_mode: 'real',
        max_points_1d: 2048,
        max_grid_2d: 256,
      });
      const nums = sl.values_1d.filter(
        (v): v is number => typeof v === 'number' && Number.isFinite(v),
      );
      return { nums, fetchError: false };
    } catch {
      return { nums: null, fetchError: true };
    }
  };

  if (payload.view_kind !== '2d') {
    let xCoords: number[] | undefined;
    let xLabel: string | undefined;
    let xMismatch = false;
    let axisWarning: string | undefined;

    if (src.x_dataset) {
      const { nums, fetchError } = await loadCoordNums(src.x_dataset, reqXName);
      const targetLen = payload.values_1d.length;
      const aligned = nums ? resampleCoordsToLen(nums, targetLen) : null;
      if (aligned) {
        xCoords = aligned;
        xLabel = basenameOf(src.x_dataset);
      } else {
        xMismatch = true;
        axisWarning = fetchError
          ? `Could not load x_dataset (${basenameOf(src.x_dataset)}); showing index coordinates.`
          : `Axis length mismatch: x_dataset (${basenameOf(src.x_dataset)}, len ${nums?.length ?? 0}) does not match 1D dataset length ${targetLen}; showing index coordinates.`;
      }
    }

    return {
      payload,
      grid2D: payload.grid_2d,
      xCoords,
      yCoords: undefined,
      xLabel,
      yLabel: undefined,
      transposed: false,
      xMismatch,
      yMismatch: false,
      axisWarning,
    };
  }

  const rows = payload.grid_2d.length;
  const cols = payload.grid_2d[0]?.length ?? 0;

  const [xLoaded, yLoaded] = await Promise.all([
    loadCoordNums(src.x_dataset, reqXName),
    loadCoordNums(src.y_dataset, reqYName),
  ]);

  const xDirect = xLoaded.nums ? resampleCoordsToLen(xLoaded.nums, cols) : null;
  const yDirect = yLoaded.nums ? resampleCoordsToLen(yLoaded.nums, rows) : null;
  const xTrans = xLoaded.nums ? resampleCoordsToLen(xLoaded.nums, rows) : null;
  const yTrans = yLoaded.nums ? resampleCoordsToLen(yLoaded.nums, cols) : null;

  const explicitSquareSwap =
    rows === cols &&
    Boolean(resolvedXName && resolvedYName && resolvedXName !== resolvedYName) &&
    ((Boolean(reqXName) && reqXName === resolvedYName) ||
      (Boolean(reqYName) && reqYName === resolvedXName));

  const backendTransposed = Boolean(payload.transposed);
  let shouldTranspose = false;
  if (!backendTransposed) {
    if (src.x_dataset && src.y_dataset) {
      const directOk = xDirect !== null && yDirect !== null;
      const transOk = xTrans !== null && yTrans !== null;
      if (transOk && (!directOk || explicitSquareSwap)) {
        shouldTranspose = true;
      }
    } else if (src.x_dataset && !src.y_dataset) {
      if (xTrans !== null && (xDirect === null || explicitSquareSwap)) {
        shouldTranspose = true;
      }
    } else if (!src.x_dataset && src.y_dataset) {
      if (yTrans !== null && (yDirect === null || explicitSquareSwap)) {
        shouldTranspose = true;
      }
    }
  }

  const grid2D = shouldTranspose ? transposeGrid2D(payload.grid_2d) : payload.grid_2d;
  const effRows = grid2D.length;
  const effCols = grid2D[0]?.length ?? 0;

  let xCoords: number[] | undefined;
  let yCoords: number[] | undefined;
  let xLabel: string | undefined;
  let yLabel: string | undefined;
  let xMismatch = false;
  let yMismatch = false;
  const mismatchNotes: string[] = [];

  if (src.x_dataset) {
    const chosenX = shouldTranspose ? xTrans : xDirect;
    if (chosenX) {
      xCoords = chosenX;
      xLabel = basenameOf(src.x_dataset);
    } else {
      xMismatch = true;
      mismatchNotes.push(
        xLoaded.fetchError
          ? `x_dataset (${basenameOf(src.x_dataset)}) could not be read`
          : `x_dataset (${basenameOf(src.x_dataset)}, len ${xLoaded.nums?.length ?? 0}) does not match grid shape (${rows}×${cols})`,
      );
    }
  } else if (shouldTranspose && payload.y_coords_2d.length === effCols) {
    xCoords = payload.y_coords_2d;
    xLabel = payload.axis_labels?.[0] || undefined;
  }

  if (src.y_dataset) {
    const chosenY = shouldTranspose ? yTrans : yDirect;
    if (chosenY) {
      yCoords = chosenY;
      yLabel = basenameOf(src.y_dataset);
    } else {
      yMismatch = true;
      mismatchNotes.push(
        yLoaded.fetchError
          ? `y_dataset (${basenameOf(src.y_dataset)}) could not be read`
          : `y_dataset (${basenameOf(src.y_dataset)}, len ${yLoaded.nums?.length ?? 0}) does not match grid shape (${rows}×${cols})`,
      );
    }
  } else if (shouldTranspose && payload.x_coords_2d.length === effRows) {
    yCoords = payload.x_coords_2d;
    yLabel = payload.axis_labels?.[1] || undefined;
  }

  const axisWarning =
    mismatchNotes.length > 0
      ? `Axis coordinate mismatch: ${mismatchNotes.join('; ')}. Unmatched axes are displayed using raw array indices.`
      : undefined;

  return {
    payload,
    grid2D,
    xCoords,
    yCoords,
    xLabel,
    yLabel,
    transposed: shouldTranspose,
    xMismatch,
    yMismatch,
    axisWarning,
  };
}

function Hdf5BackedViewBody({
  view,
  studyDetail,
  transport,
}: {
  view: StudyViewSpec;
  studyDetail: StudyDetail;
  transport: WorkbenchTransport;
}) {
  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  const primarySource = view.data_source ?? view.series_sources?.[0] ?? null;
  const declaredSliceAxes = useMemo(
    () => (primarySource?.slice_axes ? [...primarySource.slice_axes] : []),
    [primarySource?.slice_axes],
  );

  const [sliceIndices, setSliceIndices] = useState<Record<number, number>>(() =>
    parseInitialSliceIndices(primarySource?.selection, declaredSliceAxes),
  );
  const [complexMode, setComplexMode] = useState<ComplexMode>(
    primarySource?.complex_mode ?? 'magnitude',
  );
  const [yScale, setYScale] = useState<AxisScale>(view.y_scale ?? 'linear');
  const [zScale, setZScale] = useState<AxisScale>(view.z_scale ?? 'linear');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [resolved1D, setResolved1D] = useState<{
    series: ChartSeries[];
    xLabel: string;
    yLabel: string;
    isComplex: boolean;
    coordsInferred: boolean;
    shape: number[];
    fullAxisLabels: string[];
    axisWarning?: string;
  } | null>(null);
  const [resolved2D, setResolved2D] = useState<{
    grid: Array<Array<number | null>>;
    xValues: number[];
    yValues: number[];
    xLabel: string;
    yLabel: string;
    zLabel: string;
    isComplex: boolean;
    coordsInferred: boolean;
    shape: number[];
    fullAxisLabels: string[];
    axisWarning?: string;
  } | null>(null);

  const sliceKey = JSON.stringify(sliceIndices);
  const sourcesKey = JSON.stringify({
    d: view.data_source ?? null,
    s: view.series_sources ?? [],
  });

  useEffect(() => {
    setSliceIndices(parseInitialSliceIndices(primarySource?.selection, declaredSliceAxes));
    setComplexMode(primarySource?.complex_mode ?? 'magnitude');
    setYScale(view.y_scale ?? 'linear');
    setZScale(view.z_scale ?? 'linear');
  }, [view.id, sourcesKey]);

  const [knownShape, setKnownShape] = useState<number[]>([]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    const run = async () => {
      const seriesSources = view.series_sources ?? [];
      if (seriesSources.length > 0) {
        const results = await Promise.all(
          seriesSources.map((src) => {
            const effSel =
              Object.keys(sliceIndices).length > 0 && knownShape.length > 0
                ? buildSelectionWithOverrides(src.selection, knownShape, sliceIndices)
                : (src.selection ?? ':');
            return fetchHdf5SourceSlice(transport, src, effSel, complexMode);
          }),
        );
        if (cancelled) return;
        const series: ChartSeries[] = [];
        let inferredAny = false;
        let complexAny = false;
        let firstXLabel = '';
        let firstShape: number[] = [];
        let firstFullAxisLabels: string[] = [];
        const axisWarnings: string[] = [];
        let anyXMismatch = false;

        results.forEach(({ payload, xCoords, xLabel: ovXLabel, xMismatch, axisWarning }, idx) => {
          const src = seriesSources[idx];
          if (idx === 0) {
            firstShape = payload.shape;
            firstFullAxisLabels = payload.full_axis_labels ?? [];
          }
          inferredAny = inferredAny || Boolean(payload.coords_inferred);
          complexAny = complexAny || Boolean(payload.is_complex);
          if (xMismatch) anyXMismatch = true;
          if (axisWarning && !axisWarnings.includes(axisWarning)) {
            axisWarnings.push(axisWarning);
          }
          if (!firstXLabel) {
            firstXLabel =
              ovXLabel ||
              (payload.axis_labels?.[0] ?? '');
          }
          const rawLabel =
            src.label ||
            humanizePhysicsKey(basenameOf(src.dataset), obsLabels);
          const lbl = payload.is_complex
            ? formatComplexProjectionLabel(rawLabel, payload.complex_mode)
            : rawLabel;
          const xs =
            xCoords && xCoords.length === payload.values_1d.length
              ? xCoords
              : !xMismatch && payload.coords_1d.length === payload.values_1d.length
                ? payload.coords_1d
                : payload.values_1d.map((_, i) => i);
          series.push({
            label: lbl,
            x: xs,
            y: payload.values_1d,
            mode: src.mode ?? (payload.values_1d.length > 64 ? 'line' : 'both'),
          });
        });

        setKnownShape((prev) => (prev.length === firstShape.length ? prev : firstShape));
        setResolved2D(null);
        const defaultXLabel = view.x_label || formatHdf5AxisLabel(firstXLabel, paramLabels) || 'Index';
        setResolved1D({
          series,
          xLabel: anyXMismatch
            ? `Index (expected ${stripLatexToAccessibleText(defaultXLabel) || 'x'})`
            : defaultXLabel,
          yLabel: view.y_label || (series.length === 1 ? series[0].label : 'Value'),
          isComplex: complexAny,
          coordsInferred: inferredAny,
          shape: firstShape,
          fullAxisLabels: firstFullAxisLabels,
          axisWarning: axisWarnings.length > 0 ? axisWarnings.join(' · ') : undefined,
        });
        return;
      }

      if (view.data_source) {
        const src = view.data_source;
        const effSel =
          Object.keys(sliceIndices).length > 0 && knownShape.length > 0
            ? buildSelectionWithOverrides(src.selection, knownShape, sliceIndices)
            : Object.keys(sliceIndices).length > 0
              ? buildSelectionWithOverrides(
                  src.selection,
                  Array.from(
                    { length: Math.max(...Object.keys(sliceIndices).map(Number), 0) + 3 },
                    () => 1000,
                  ),
                  sliceIndices,
                )
              : (src.selection ?? ':');

        const {
          payload,
          grid2D,
          xCoords,
          yCoords,
          xLabel: ovXLabel,
          yLabel: ovYLabel,
          transposed,
          xMismatch,
          yMismatch,
          axisWarning,
        } = await fetchHdf5SourceSlice(transport, src, effSel, complexMode);
        if (cancelled) return;

        setKnownShape((prev) =>
          prev.length === payload.shape.length &&
          prev.every((v, i) => v === payload.shape[i])
            ? prev
            : payload.shape,
        );

        const dsFallback = humanizePhysicsKey(basenameOf(src.dataset), obsLabels);
        const payloadLabel =
          typeof payload.label === 'string' && payload.label.trim() ? payload.label.trim() : '';
        const attrLabel =
          payloadLabel ||
          (typeof payload.attrs?.label === 'string' && payload.attrs.label.trim()
            ? payload.attrs.label.trim()
            : '');
        const baseVarLabel = src.label || attrLabel || dsFallback;
        const varLabel = payload.is_complex
          ? formatComplexProjectionLabel(baseVarLabel, payload.complex_mode)
          : baseVarLabel;

        if (payload.view_kind === '2d') {
          const gridRows = grid2D.length;
          const gridCols = grid2D[0]?.length ?? 0;
          const yRaw = ovYLabel || (transposed ? payload.axis_labels?.[1] : payload.axis_labels?.[0]) || '';
          const xRaw = ovXLabel || (transposed ? payload.axis_labels?.[0] : payload.axis_labels?.[1]) || '';
          const fallbackXValues =
            !xMismatch && !transposed && payload.x_coords_2d.length === gridCols
              ? payload.x_coords_2d
              : (grid2D[0] ?? []).map((_, i) => i);
          const fallbackYValues =
            !yMismatch && !transposed && payload.y_coords_2d.length === gridRows
              ? payload.y_coords_2d
              : grid2D.map((_, i) => i);
          const resolvedXLabel = view.x_label || formatHdf5AxisLabel(xRaw, paramLabels) || 'Column';
          const resolvedYLabel = view.y_label || formatHdf5AxisLabel(yRaw, paramLabels) || 'Row';

          setResolved1D(null);
          setResolved2D({
            grid: grid2D,
            xValues:
              xCoords && xCoords.length === gridCols ? xCoords : fallbackXValues,
            yValues:
              yCoords && yCoords.length === gridRows ? yCoords : fallbackYValues,
            xLabel: xMismatch
              ? `Column index (expected ${stripLatexToAccessibleText(resolvedXLabel) || 'x'})`
              : resolvedXLabel,
            yLabel: yMismatch
              ? `Row index (expected ${stripLatexToAccessibleText(resolvedYLabel) || 'y'})`
              : resolvedYLabel,
            zLabel: view.z_label || varLabel,
            isComplex: payload.is_complex,
            coordsInferred: Boolean(payload.coords_inferred) || Boolean(xCoords || yCoords),
            shape: payload.shape,
            fullAxisLabels: payload.full_axis_labels ?? [],
            axisWarning,
          });
        } else if (payload.view_kind === '1d') {
          const xRaw = ovXLabel || payload.axis_labels?.[0] || '';
          const resolvedXLabel = view.x_label || formatHdf5AxisLabel(xRaw, paramLabels) || 'Index';
          setResolved2D(null);
          setResolved1D({
            series: [
              {
                label: varLabel,
                x:
                  xCoords && xCoords.length === payload.values_1d.length
                    ? xCoords
                    : !xMismatch && payload.coords_1d.length === payload.values_1d.length
                      ? payload.coords_1d
                      : payload.values_1d.map((_, i) => i),
                y: payload.values_1d,
                mode: src.mode ?? (payload.values_1d.length > 64 ? 'line' : 'both'),
              },
            ],
            xLabel: xMismatch
              ? `Index (expected ${stripLatexToAccessibleText(resolvedXLabel) || 'x'})`
              : resolvedXLabel,
            yLabel: view.y_label || varLabel,
            isComplex: payload.is_complex,
            coordsInferred: Boolean(payload.coords_inferred) || Boolean(xCoords),
            shape: payload.shape,
            fullAxisLabels: payload.full_axis_labels ?? [],
            axisWarning,
          });
        } else {
          setError(`Unsupported HDF5 view slice kind: ${payload.view_kind}`);
        }
      }
    };

    run()
      .catch((err) => {
        if (!cancelled) {
          setError(
            sanitizeDisplayText(err instanceof Error ? err.message : 'Unable to load HDF5 view'),
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [sourcesKey, sliceKey, complexMode, transport]);

  const activeShape = resolved2D?.shape ?? resolved1D?.shape ?? knownShape;
  const fullAxisLabels = resolved2D?.fullAxisLabels ?? resolved1D?.fullAxisLabels ?? [];
  const effectiveSliceAxes = useMemo(() => {
    if (declaredSliceAxes.length > 0) return declaredSliceAxes;
    if (activeShape.length > 2) {
      return activeShape.slice(0, -2).map((_, idx) => idx);
    }
    return [];
  }, [declaredSliceAxes, activeShape]);

  const mergedRefLines = useMemo<ReferenceLineSpec[]>(() => {
    const out: ReferenceLineSpec[] = [...(view.reference_lines ?? [])];
    if (view.data_source?.reference_lines) out.push(...view.data_source.reference_lines);
    for (const src of view.series_sources ?? []) {
      if (src.reference_lines) out.push(...src.reference_lines);
    }
    return out;
  }, [view]);

  const isComplex = Boolean(resolved1D?.isComplex || resolved2D?.isComplex);

  return (
    <div className="wb-hdf5-view-body">
      {(effectiveSliceAxes.length > 0 || isComplex || resolved1D) && (
        <div className="wb-pane-toolbar wb-hdf5-view-controls">
          {effectiveSliceAxes.length > 0 && (
            <div className="wb-hdf5-slice-controls" role="group" aria-label="Interactive slice selectors">
              {effectiveSliceAxes.map((axIdx) => {
                const dimLen = Math.max(1, activeShape[axIdx] ?? 1);
                const curVal = Math.max(0, Math.min(dimLen - 1, sliceIndices[axIdx] ?? 0));
                const customLabels = primarySource?.slice_axis_labels?.[String(axIdx)];
                const axTitle =
                  formatHdf5AxisLabel(fullAxisLabels[axIdx], paramLabels) ||
                  (dimLen <= 4 ? 'Branch' : `Axis ${axIdx}`);

                if (dimLen <= 6) {
                  return (
                    <div key={axIdx} className="wb-hdf5-slice-group">
                      <span className="wb-nd-pins-label">
                        <MathText text={axTitle} inlineOnly />
                      </span>
                      <div className="wb-chip-row">
                        {Array.from({ length: dimLen }, (_, idx) => {
                          const pillLabel = customLabels?.[idx] || `${idx}`;
                          return (
                            <button
                              key={idx}
                              type="button"
                              className={`wb-pill wb-pill-brand ${curVal === idx ? 'is-active' : ''}`}
                              aria-pressed={curVal === idx}
                              onClick={() =>
                                setSliceIndices((prev) => ({ ...prev, [axIdx]: idx }))
                              }
                            >
                              <MathText text={pillLabel} inlineOnly />
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                }

                return (
                  <label key={axIdx} className="wb-data-nd-slider">
                    <span className="wb-num">
                      <MathText text={axTitle} inlineOnly />:{' '}
                      <strong>{customLabels?.[curVal] || curVal}</strong> / {dimLen - 1}
                    </span>
                    <input
                      type="range"
                      className="wb-range"
                      min={0}
                      max={Math.max(0, dimLen - 1)}
                      step={1}
                      value={curVal}
                      onChange={(e) =>
                        setSliceIndices((prev) => ({ ...prev, [axIdx]: Number(e.target.value) }))
                      }
                    />
                  </label>
                );
              })}
            </div>
          )}

          <div className="wb-chip-row">
            {isComplex && (
              <div className="wb-segmented" role="group" aria-label="Complex projection">
                {(
                  [
                    ['magnitude', '|z|'],
                    ['phase', 'Phase'],
                    ['real', 'Re'],
                    ['imag', 'Im'],
                  ] as const
                ).map(([mk, lbl]) => (
                  <button
                    key={mk}
                    type="button"
                    className={`wb-segmented-btn ${complexMode === mk ? 'is-active' : ''}`}
                    aria-pressed={complexMode === mk}
                    onClick={() => setComplexMode(mk)}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            )}
            {resolved1D && (
              <div className="wb-segmented" role="group" aria-label="Y axis scale">
                <button
                  type="button"
                  className={`wb-segmented-btn ${yScale === 'linear' ? 'is-active' : ''}`}
                  aria-pressed={yScale === 'linear'}
                  onClick={() => setYScale('linear')}
                >
                  Linear Y
                </button>
                <button
                  type="button"
                  className={`wb-segmented-btn ${yScale === 'log' ? 'is-active' : ''}`}
                  aria-pressed={yScale === 'log'}
                  onClick={() => setYScale('log')}
                >
                  Log Y
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {error && (
        <div className="wb-overlap-warning" role="alert">
          {error}
        </div>
      )}

      {(resolved2D?.axisWarning || resolved1D?.axisWarning) && (
        <div className="wb-overlap-warning" role="alert">
          {resolved2D?.axisWarning || resolved1D?.axisWarning}
        </div>
      )}

      {loading && !resolved1D && !resolved2D && (
        <div className="wb-empty wb-empty-compact">
          <p className="wb-muted">Loading HDF5 view…</p>
        </div>
      )}

      {resolved1D && (
        <InteractiveChart
          series={resolved1D.series}
          xLabel={resolved1D.xLabel}
          yLabel={resolved1D.yLabel}
          xScale={view.x_scale ?? 'linear'}
          yScale={yScale}
          referenceLines={mergedRefLines}
          height={295}
        />
      )}

      {resolved2D && (
        <StaticHeatmapGrid
          grid={resolved2D.grid}
          xValues={resolved2D.xValues}
          yValues={resolved2D.yValues}
          xLabel={resolved2D.xLabel}
          yLabel={resolved2D.yLabel}
          zLabel={resolved2D.zLabel}
          zScale={zScale}
          onChangeZScale={setZScale}
          ariaLabel={stripLatexToAccessibleText(view.title) || 'HDF5 study heatmap view'}
        />
      )}
    </div>
  );
}

export interface StudyViewCardProps {
  view: StudyViewSpec;
  studyDetail: StudyDetail;
  transport: WorkbenchTransport;
  onSelectRunId?: (runId: string) => void;
  onDelete?: (viewId: string) => void;
}

export function StudyViewCard({
  view,
  studyDetail,
  transport,
  onSelectRunId,
  onDelete,
}: StudyViewCardProps) {
  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  const observables = useMemo(() => {
    const keys = new Set<string>(studyDetail.changed_columns?.observables ?? []);
    for (const r of studyDetail.runs) {
      for (const k of Object.keys(r.all_observables ?? r.observables)) keys.add(k);
    }
    return rankObservableKeys(Array.from(keys));
  }, [studyDetail]);

  const hdf5Backed = isHdf5BackedView(view);
  const chartBuilt =
    !hdf5Backed && (view.kind === 'curve' || view.kind === 'scatter' || view.kind === 'series_data')
      ? buildViewSeries(view, studyDetail)
      : null;
  const scatter3dBuilt =
    !hdf5Backed && view.kind === 'scatter3d' ? buildViewScatter3D(view, studyDetail) : null;
  const hmBuilt = !hdf5Backed && view.kind === 'heatmap' ? buildViewHeatmap(view, studyDetail) : null;
  const tableRuns =
    !hdf5Backed && (view.kind === 'table' || view.kind === 'comparison')
      ? filterRunsByFixed(studyDetail.runs, view.slice_fixed)
      : [];
  const tableCols =
    view.columns && view.columns.length > 0
      ? view.columns
      : [
          ...studyDetail.changed_columns.physical,
          ...studyDetail.changed_columns.numerical.map((k) => `num.${k}`),
          ...observables.slice(0, 4),
        ];

  return (
    <article className="wb-custom-view-card" data-view-id={view.id}>
      <div className="wb-custom-view-head">
        <div>
          <h4 className="wb-custom-view-title">
            <MathText text={sanitizeDisplayText(view.title)} />
          </h4>
          {view.description && (
            <p className="wb-muted">
              <MathText text={sanitizeDisplayText(view.description)} />
            </p>
          )}
        </div>
        <div className="wb-custom-view-actions">
          {view.source_path && (
            <button
              type="button"
              className="wb-link-btn"
              onClick={() => void transport.openFile(view.source_path!)}
            >
              Edit YAML
            </button>
          )}
          {onDelete && (
            <button
              type="button"
              className="wb-btn wb-btn-subtle wb-btn-sm"
              title="Unpin from Overview"
              aria-label={`Unpin ${stripLatexToAccessibleText(view.title) || 'view'} from Overview`}
              onClick={() => onDelete(view.id)}
            >
              Unpin
            </button>
          )}
        </div>
      </div>

      {hdf5Backed && (
        <Hdf5BackedViewBody view={view} studyDetail={studyDetail} transport={transport} />
      )}

      {chartBuilt && (
        <InteractiveChart
          series={chartBuilt.series}
          xLabel={chartBuilt.xLabel}
          yLabel={chartBuilt.yLabel}
          xScale={view.x_scale ?? 'linear'}
          yScale={view.y_scale ?? 'linear'}
          referenceLines={view.reference_lines}
          onSelectRunId={onSelectRunId}
        />
      )}

      {scatter3dBuilt && (
        <InteractiveScatter3D
          series={scatter3dBuilt.series}
          xLabel={scatter3dBuilt.xLabel}
          yLabel={scatter3dBuilt.yLabel}
          zLabel={scatter3dBuilt.zLabel}
          onSelectRunId={onSelectRunId}
          ariaLabel={stripLatexToAccessibleText(view.title) || 'Interactive 3D scatter view'}
        />
      )}

      {hmBuilt && (
        <StaticHeatmapGrid
          grid={hmBuilt.grid}
          xValues={hmBuilt.xValues}
          yValues={hmBuilt.yValues}
          xLabel={hmBuilt.xLabel}
          yLabel={hmBuilt.yLabel}
          zLabel={hmBuilt.zLabel}
          zScale={view.z_scale ?? 'linear'}
          runIdGrid={hmBuilt.runIdGrid}
          runIdsGrid={hmBuilt.runIdsGrid}
          contributorIdsGrid={hmBuilt.contributorIdsGrid}
          overlapGrid={hmBuilt.overlapGrid}
          healthGrid={hmBuilt.healthGrid}
          onSelectRunId={onSelectRunId}
        />
      )}

      {!hdf5Backed && (view.kind === 'table' || view.kind === 'comparison') && (
        <div className="wb-diff-scroll" tabIndex={0} role="region" aria-label={view.title}>
          <table className="wb-diff-table">
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Health</th>
                {tableCols.map((col) => (
                  <th key={col} scope="col" className="wb-th-num">
                    <MathText
                      text={humanizePhysicsKey(col, { ...paramLabels, ...obsLabels })}
                      inlineOnly
                    />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRuns.map((r, rIdx) => (
                <tr
                  key={r.run_id}
                  className={onSelectRunId ? 'wb-tr-clickable' : undefined}
                  onClick={onSelectRunId ? () => onSelectRunId(r.run_id) : undefined}
                >
                  <td className="wb-td-run">
                    <MathText text={cleanRunDisplayName(r.name, rIdx)} inlineOnly />
                  </td>
                  <td>
                    {(r.status || '').toLowerCase() === 'running'
                      ? 'Running'
                      : (r.status || '').toLowerCase() === 'planned'
                        ? 'Planned'
                        : healthLabel(r.health)}
                  </td>
                  {tableCols.map((col) => {
                    const val = getRunObservableValue(r, col) ?? getRunAxisValue(r, col);
                    return (
                      <td key={col} className="wb-td-num wb-num">
                        {formatNumber(val)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </article>
  );
}

export function StudyInspectorsSection({
  studyDetail,
  transport,
}: StudyInspectorsSectionProps) {
  const inspectors = studyDetail.inspectors ?? [];
  const paramLabels = studyDetail.parameter_labels;

  const [paramStateById, setParamStateById] = useState<Record<string, Record<string, unknown>>>({});
  const [runningById, setRunningById] = useState<Record<string, boolean>>({});
  const [resultsById, setResultsById] = useState<Record<string, InspectorRunResult>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  if (inspectors.length === 0) {
    return null;
  }

  const getInspectorParams = (spec: StudyInspectorSpec): Record<string, unknown> => {
    return paramStateById[spec.id] ?? defaultInspectorParamValues(spec.params);
  };

  const handleRunInspector = async (spec: StudyInspectorSpec) => {
    setRunningById((prev) => ({ ...prev, [spec.id]: true }));
    try {
      const params = getInspectorParams(spec);
      const res = await transport.call<InspectorRunResult>('studies.run_inspector', {
        study_id: studyDetail.study_id,
        inspector_id: spec.id,
        params,
      });
      setResultsById((prev) => ({ ...prev, [spec.id]: res }));
    } catch (err) {
      setResultsById((prev) => ({
        ...prev,
        [spec.id]: {
          ok: false,
          inspector_id: spec.id,
          cards: [],
          error: sanitizeDisplayText(err instanceof Error ? err.message : 'Inspector execution failed'),
        },
      }));
    } finally {
      setRunningById((prev) => ({ ...prev, [spec.id]: false }));
    }
  };

  return (
    <section className="wb-custom-section" aria-label="Custom inspectors">
      <div className="wb-overview-section-head">
        <h3 className="wb-section-heading">Custom Inspectors</h3>
      </div>

      <div className="wb-inspector-list">
        {inspectors.map((spec) => {
          const pVals = getInspectorParams(spec);
          const isRunning = Boolean(runningById[spec.id]);
          const result = resultsById[spec.id];

          return (
            <article key={spec.id} className="wb-inspector-panel">
              <div className="wb-inspector-head">
                <div>
                  <div className="wb-inspector-title-row">
                    <h4 className="wb-custom-view-title">
                      <MathText text={sanitizeDisplayText(spec.name)} />
                    </h4>
                    <span
                      className={`wb-meta-tag ${spec.kind === 'marimo' ? 'wb-tag-marimo' : ''}`}
                    >
                      {spec.kind === 'marimo' ? 'Marimo' : 'Python'}
                    </span>
                  </div>
                  {spec.description && (
                    <p className="wb-muted">
                      <MathText text={sanitizeDisplayText(spec.description)} />
                    </p>
                  )}
                </div>

                <div className="wb-custom-view-actions">
                  <button
                    type="button"
                    className="wb-btn wb-btn-subtle wb-btn-sm"
                    onClick={() => void transport.openFile(spec.path)}
                  >
                    Open Script
                  </button>
                  {spec.kind === 'marimo' && (
                    <button
                      type="button"
                      className="wb-btn wb-btn-subtle wb-btn-sm"
                      onClick={async () => {
                        const ok = await transport.copyText(`uv run marimo edit ${spec.path}`);
                        if (ok) {
                          setCopiedId(spec.id);
                          window.setTimeout(() => setCopiedId((c) => (c === spec.id ? null : c)), 1800);
                        }
                      }}
                    >
                      {copiedId === spec.id ? 'Copied command' : 'Copy marimo edit'}
                    </button>
                  )}
                  <button
                    type="button"
                    className="wb-btn wb-btn-accent"
                    disabled={isRunning}
                    onClick={() => void handleRunInspector(spec)}
                  >
                    {isRunning ? 'Running…' : 'Run Script'}
                  </button>
                </div>
              </div>

              {spec.params.length > 0 && (
                <div className="wb-inspector-params">
                  {spec.params.map((p) => {
                    const labelText = p.label || humanizePhysicsKey(p.name, paramLabels);
                    const val = pVals[p.name];
                    const updateVal = (next: unknown) =>
                      setParamStateById((prev) => ({
                        ...prev,
                        [spec.id]: { ...pVals, [p.name]: next },
                      }));

                    if (p.kind === 'boolean') {
                      return (
                        <label key={p.name} className="wb-checkbox-label">
                          <input
                            type="checkbox"
                            checked={Boolean(val)}
                            onChange={(e) => updateVal(e.target.checked)}
                          />
                          <MathText text={labelText} inlineOnly />
                        </label>
                      );
                    }

                    if (p.kind === 'select') {
                      return (
                        <label key={p.name} className="wb-field">
                          <span>
                            <MathText text={labelText} inlineOnly />
                          </span>
                          <select
                            className="wb-select"
                            value={String(val ?? '')}
                            onChange={(e) => updateVal(e.target.value)}
                          >
                            {(p.options ?? []).map((opt, oi) => (
                              <option key={oi} value={String(opt)}>
                                {humanizeRegimeValue(opt)}
                              </option>
                            ))}
                          </select>
                        </label>
                      );
                    }

                    if (p.kind === 'slider') {
                      const numVal = typeof val === 'number' ? val : Number(val ?? p.min ?? 0);
                      return (
                        <label key={p.name} className="wb-field">
                          <span className="wb-num">
                            <MathText text={labelText} inlineOnly />: <strong>{formatNumber(numVal)}</strong>
                          </span>
                          <input
                            type="range"
                            className="wb-range"
                            min={p.min ?? 0}
                            max={p.max ?? 100}
                            step={p.step ?? 1}
                            value={numVal}
                            onChange={(e) => updateVal(Number(e.target.value))}
                          />
                        </label>
                      );
                    }

                    if (p.kind === 'number') {
                      return (
                        <label key={p.name} className="wb-field">
                          <span>
                            <MathText text={labelText} inlineOnly />
                          </span>
                          <input
                            type="number"
                            className="wb-input wb-num"
                            min={p.min ?? undefined}
                            max={p.max ?? undefined}
                            step={p.step ?? 'any'}
                            value={val !== undefined && val !== null ? String(val) : ''}
                            onChange={(e) => updateVal(Number(e.target.value))}
                          />
                        </label>
                      );
                    }

                    return (
                      <label key={p.name} className="wb-field">
                        <span>
                          <MathText text={labelText} inlineOnly />
                        </span>
                        <input
                          type="text"
                          className="wb-input"
                          value={String(val ?? '')}
                          onChange={(e) => updateVal(e.target.value)}
                        />
                      </label>
                    );
                  })}
                </div>
              )}

              {result && (
                <div className="wb-inspector-output">
                  <div className="wb-inspector-out-meta wb-num">
                    <span className={`wb-cm-inline-status ${result.ok ? 'is-pass' : 'is-fail'}`}>
                      <span
                        className={`wb-dot ${result.ok ? 'wb-dot-health-pass' : 'wb-dot-health-fail'}`}
                        aria-hidden="true"
                      />
                      <span>{result.ok ? 'Completed' : 'Error'}</span>
                    </span>
                    {typeof result.duration_ms === 'number' && result.duration_ms > 0 && (
                      <>
                        <span className="wb-cm-eyebrow-sep" aria-hidden="true">·</span>
                        <span className="wb-muted">{Math.round(result.duration_ms)} ms</span>
                      </>
                    )}
                  </div>

                  {!result.ok && result.error && (
                    <div className="wb-overlap-warning" role="alert">
                      <div>{sanitizeDisplayText(result.error)}</div>
                      {result.stderr_excerpt && (
                        <pre className="wb-data-pre wb-num">
                          {sanitizeDisplayText(result.stderr_excerpt)}
                        </pre>
                      )}
                    </div>
                  )}

                  {result.cards.length > 0 && (
                    <div className="wb-inspector-cards">
                      {result.cards.map((card, cIdx) =>
                        renderInspectorCard(card, cIdx, studyDetail, transport),
                      )}
                    </div>
                  )}
                </div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
