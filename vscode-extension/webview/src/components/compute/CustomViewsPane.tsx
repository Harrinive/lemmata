import { useMemo, useState } from 'react';

import {
  basenameOf,
  formatNumber,
  humanizePhysicsKey,
  humanizeRegimeValue,
  rankObservableKeys,
  sanitizeDisplayText,
} from '../../physicsFormat';
import type {
  AxisScale,
  InspectorCard,
  InspectorParamSpec,
  InspectorRunResult,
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
  deriveStudyAxes,
  getRunAxisValue,
  getRunObservableValue,
  StaticHeatmapGrid,
  summarizeHeatmapCell,
} from './HeatmapExplorer';
import { type ChartSeries, InteractiveChart } from './InteractiveChart';
import { cleanRunDisplayName, healthLabel } from './RunInspectorDrawer';

export interface CustomViewsPaneProps {
  studyDetail: StudyDetail;
  transport: WorkbenchTransport;
  onRefreshStudy: () => Promise<void>;
  onSelectRunId?: (runId: string) => void;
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

export function CustomViewsPane({
  studyDetail,
  transport,
  onRefreshStudy,
  onSelectRunId,
}: CustomViewsPaneProps) {
  const axes = useMemo(() => deriveStudyAxes(studyDetail), [studyDetail]);
  const observables = useMemo(() => {
    const keys = new Set<string>(studyDetail.changed_columns?.observables ?? []);
    for (const r of studyDetail.runs) {
      for (const k of Object.keys(r.all_observables ?? r.observables)) keys.add(k);
    }
    return rankObservableKeys(Array.from(keys), studyDetail.headline_observable);
  }, [studyDetail]);

  const customViews = studyDetail.custom_views ?? [];
  const viewWarnings = studyDetail.custom_view_warnings ?? [];
  const inspectors = studyDetail.inspectors ?? [];
  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  const [showBuilder, setShowBuilder] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newKind, setNewKind] = useState<'curve' | 'scatter' | 'heatmap' | 'table'>('curve');
  const [newX, setNewX] = useState<string>(axes[0]?.key ?? '');
  const [newY, setNewY] = useState<string>(observables[0] ?? '');
  const [newZ, setNewZ] = useState<string>(observables[0] ?? '');
  const [newColorBy, setNewColorBy] = useState<string>('');
  const [newXScale, setNewXScale] = useState<AxisScale>('linear');
  const [newYScale, setNewYScale] = useState<AxisScale>('linear');
  const [scopeToStudy, setScopeToStudy] = useState(true);
  const [savingView, setSavingView] = useState(false);
  const [viewError, setViewError] = useState<string | null>(null);

  const [paramStateById, setParamStateById] = useState<Record<string, Record<string, unknown>>>({});
  const [runningById, setRunningById] = useState<Record<string, boolean>>({});
  const [resultsById, setResultsById] = useState<Record<string, InspectorRunResult>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const getInspectorParams = (spec: StudyInspectorSpec): Record<string, unknown> => {
    return paramStateById[spec.id] ?? defaultInspectorParamValues(spec.params);
  };

  const handleSaveView = async (ev: React.FormEvent) => {
    ev.preventDefault();
    const title = newTitle.trim();
    if (!title) {
      setViewError('Enter a view title before saving.');
      return;
    }
    setSavingView(true);
    setViewError(null);
    const slug = title
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 40);
    const spec: StudyViewSpec = {
      id: `${slug || 'view'}-${Date.now().toString(36).slice(-4)}`,
      title,
      kind: newKind,
      study_match: scopeToStudy ? studyDetail.study_id : null,
      x: newX || axes[0]?.key || null,
      y: newKind === 'heatmap' ? [axes.find((a) => a.key !== newX)?.key || axes[1]?.key || ''] : newY ? [newY] : [],
      z: newKind === 'heatmap' ? newZ || observables[0] || null : null,
      color_by: newColorBy || null,
      x_scale: newXScale,
      y_scale: newYScale,
      z_scale: 'linear',
    };
    try {
      await transport.call('studies.save_view', { view: spec });
      setNewTitle('');
      setShowBuilder(false);
      await onRefreshStudy();
    } catch (err) {
      setViewError(sanitizeDisplayText(err instanceof Error ? err.message : 'Unable to save view'));
    } finally {
      setSavingView(false);
    }
  };

  const handleDeleteView = async (viewId: string) => {
    try {
      await transport.call('studies.delete_view', { view_id: viewId });
      await onRefreshStudy();
    } catch (err) {
      setViewError(
        sanitizeDisplayText(err instanceof Error ? err.message : 'Unable to delete view'),
      );
    }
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
    <div className="wb-custom-pane">
      <section className="wb-custom-section" aria-label="Saved declarative views">
        <div className="wb-pane-toolbar">
          <div>
            <h3 className="wb-section-heading">Declarative Views</h3>
            <p className="wb-muted">
              Saved YAML specs in <code className="wb-inline-code">.lemmata/views/</code> rendered live over study runs.
            </p>
          </div>
          <button
            type="button"
            className="wb-btn wb-btn-accent"
            onClick={() => setShowBuilder((v) => !v)}
          >
            {showBuilder ? 'Cancel' : '+ Create View'}
          </button>
        </div>

        {viewError && (
          <div className="wb-overlap-warning" role="alert">
            {viewError}
          </div>
        )}

        {viewWarnings.length > 0 && (
          <div className="wb-overlap-warning" role="status">
            <strong>View spec warnings:</strong>{' '}
            {viewWarnings
              .map((w) => `${basenameOf(w.path)}: ${sanitizeDisplayText(w.error)}`)
              .join(' · ')}
          </div>
        )}

        {showBuilder && (
          <form className="wb-view-builder" onSubmit={(ev) => void handleSaveView(ev)}>
            <div className="wb-builder-grid">
              <label className="wb-field">
                <span>View title</span>
                <input
                  type="text"
                  className="wb-input"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="e.g. Qubit frequency convergence"
                  required
                />
              </label>

              <label className="wb-field">
                <span>Kind</span>
                <select
                  className="wb-select"
                  value={newKind}
                  onChange={(e) =>
                    setNewKind(e.target.value as 'curve' | 'scatter' | 'heatmap' | 'table')
                  }
                >
                  <option value="curve">Line + Scatter Curve</option>
                  <option value="scatter">Scatter</option>
                  <option value="heatmap">2D Heatmap</option>
                  <option value="table">Table</option>
                </select>
              </label>

              {axes.length > 0 && (
                <label className="wb-field">
                  <span>X axis</span>
                  <select
                    className="wb-select"
                    value={newX || axes[0]?.key || ''}
                    onChange={(e) => setNewX(e.target.value)}
                  >
                    {axes.map((ax) => (
                      <option key={ax.key} value={ax.key}>
                        {stripLatexToAccessibleText(ax.label) || ax.clean_key}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              {newKind !== 'heatmap' && observables.length > 0 && (
                <label className="wb-field">
                  <span>Y observable</span>
                  <select
                    className="wb-select"
                    value={newY || observables[0] || ''}
                    onChange={(e) => setNewY(e.target.value)}
                  >
                    {observables.map((ok) => (
                      <option key={ok} value={ok}>
                        {stripLatexToAccessibleText(humanizePhysicsKey(ok, obsLabels)) || ok}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              {newKind === 'heatmap' && observables.length > 0 && (
                <label className="wb-field">
                  <span>Z observable</span>
                  <select
                    className="wb-select"
                    value={newZ || observables[0] || ''}
                    onChange={(e) => setNewZ(e.target.value)}
                  >
                    {observables.map((ok) => (
                      <option key={ok} value={ok}>
                        {stripLatexToAccessibleText(humanizePhysicsKey(ok, obsLabels)) || ok}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              {newKind !== 'heatmap' && axes.length > 1 && (
                <label className="wb-field">
                  <span>Color / group by</span>
                  <select
                    className="wb-select"
                    value={newColorBy}
                    onChange={(e) => setNewColorBy(e.target.value)}
                  >
                    <option value="">None</option>
                    {axes.map((ax) => (
                      <option key={ax.key} value={ax.key}>
                        {stripLatexToAccessibleText(ax.label) || ax.clean_key}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              <label className="wb-field">
                <span>X scale</span>
                <select
                  className="wb-select"
                  value={newXScale}
                  onChange={(e) => setNewXScale(e.target.value as AxisScale)}
                >
                  <option value="linear">Linear</option>
                  <option value="log">Log</option>
                </select>
              </label>

              <label className="wb-field">
                <span>Y scale</span>
                <select
                  className="wb-select"
                  value={newYScale}
                  onChange={(e) => setNewYScale(e.target.value as AxisScale)}
                >
                  <option value="linear">Linear</option>
                  <option value="log">Log</option>
                </select>
              </label>
            </div>

            <div className="wb-builder-footer">
              <label className="wb-checkbox-label">
                <input
                  type="checkbox"
                  checked={scopeToStudy}
                  onChange={(e) => setScopeToStudy(e.target.checked)}
                />
                <span>Scope to this study only</span>
              </label>
              <button type="submit" className="wb-btn wb-btn-accent" disabled={savingView}>
                {savingView ? 'Saving…' : 'Save View'}
              </button>
            </div>
          </form>
        )}

        {customViews.length === 0 ? (
          <div className="wb-empty wb-empty-compact">
            <p className="wb-empty-title">No custom declarative views saved yet</p>
            <p className="wb-empty-sub">
              Click “Create View” above or save a view from the Explore tab to persist reusable plots alongside this workspace.
            </p>
          </div>
        ) : (
          <div className="wb-custom-views-list">
            {customViews.map((view) => {
              const chartBuilt =
                view.kind === 'curve' || view.kind === 'scatter' || view.kind === 'series_data'
                  ? buildViewSeries(view, studyDetail)
                  : null;
              const hmBuilt = view.kind === 'heatmap' ? buildViewHeatmap(view, studyDetail) : null;
              const tableRuns =
                view.kind === 'table' || view.kind === 'comparison'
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
                <article key={view.id} className="wb-custom-view-card">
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
                      <span className="wb-meta-tag">{view.kind.replace('_', ' ')}</span>
                      {view.source_path && (
                        <button
                          type="button"
                          className="wb-link-btn"
                          onClick={() => void transport.openFile(view.source_path!)}
                        >
                          Edit YAML
                        </button>
                      )}
                      <button
                        type="button"
                        className="wb-btn wb-btn-subtle wb-btn-sm"
                        onClick={() => void handleDeleteView(view.id)}
                      >
                        Delete
                      </button>
                    </div>
                  </div>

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

                  {(view.kind === 'table' || view.kind === 'comparison') && (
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
                              <td>{healthLabel(r.health)}</td>
                              {tableCols.map((col) => {
                                const val =
                                  getRunObservableValue(r, col) ?? getRunAxisValue(r, col);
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
            })}
          </div>
        )}
      </section>

      <section className="wb-custom-section" aria-label="Custom Python and Marimo inspectors">
        <div className="wb-pane-toolbar">
          <div>
            <h3 className="wb-section-heading">Custom Python &amp; Marimo Inspectors</h3>
            <p className="wb-muted">
              Workspace scripts in <code className="wb-inline-code">inspectors/</code> execute only when you click Run Inspector.
            </p>
          </div>
        </div>

        {inspectors.length === 0 ? (
          <div className="wb-empty wb-empty-compact">
            <p className="wb-empty-title">No custom inspectors discovered</p>
            <p className="wb-empty-sub">
              Add a Python or Marimo inspector under <code className="wb-inline-code">inspectors/</code> to run bespoke domain diagnostics on demand.
            </p>
          </div>
        ) : (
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
                        {isRunning ? 'Running…' : 'Run Inspector'}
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
                        <span
                          className={`wb-status-pill ${result.ok ? 'wb-health-pass' : 'wb-health-fail'}`}
                        >
                          {result.ok ? 'Completed' : 'Error'}
                        </span>
                        {typeof result.duration_ms === 'number' && result.duration_ms > 0 && (
                          <span className="wb-muted">{Math.round(result.duration_ms)} ms</span>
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
        )}
      </section>
    </div>
  );
}
