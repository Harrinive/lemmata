import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import {
  basenameOf,
  dedupeH5Files,
  formatComplexProjectionLabel,
  formatDatasetCount,
  formatNumber,
  humanizePhysicsKey,
  humanizeRegimeValue,
  sanitizeDisplayText,
} from '../../physicsFormat';
import type {
  AxisScale,
  ComplexMode,
  DataEntryInfo,
  DataFileInspection,
  DataFileRef,
  DatasetSlicePayload,
  StudyDetail,
  WorkbenchTransport,
} from '../../types';
import { MathText } from '../MathText';
import { InteractiveChart } from './InteractiveChart';
import { StaticHeatmapGrid } from './HeatmapExplorer';

function formatBytes(nbytes: number): string {
  if (!Number.isFinite(nbytes) || nbytes < 0) return '—';
  if (nbytes < 1024) return `${nbytes} B`;
  if (nbytes < 1024 * 1024) return `${(nbytes / 1024).toFixed(1)} KiB`;
  if (nbytes < 1024 * 1024 * 1024) return `${(nbytes / (1024 * 1024)).toFixed(1)} MiB`;
  return `${(nbytes / (1024 * 1024 * 1024)).toFixed(2)} GiB`;
}

function defaultSelectionForEntry(entry: DataEntryInfo): string {
  if (entry.ndim <= 2) return ':';
  const leading = entry.shape.slice(0, -2).map(() => '0');
  return [...leading, ':', ':'].join(', ');
}

export interface DatasetBrowserPaneProps {
  studyDetail: StudyDetail;
  transport: WorkbenchTransport;
  initialFilePath?: string | null;
}

export function DatasetBrowserPane({
  studyDetail,
  transport,
  initialFilePath,
}: DatasetBrowserPaneProps) {
  const dataFiles = useMemo<DataFileRef[]>(() => {
    if (Array.isArray(studyDetail.data_files) && studyDetail.data_files.length > 0) {
      return studyDetail.data_files;
    }
    return dedupeH5Files(studyDetail).map((h5) => ({
      path: h5.path,
      name: h5.name || basenameOf(h5.path),
      format: 'hdf5',
      datasets: h5.datasets,
      vscode_uri: h5.vscode_uri,
    }));
  }, [studyDetail]);

  const [selectedFilePath, setSelectedFilePath] = useState<string>(
    () => initialFilePath || dataFiles[0]?.path || '',
  );
  const [inspection, setInspection] = useState<DataFileInspection | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);

  const [selectedEntryPath, setSelectedEntryPath] = useState<string>('');
  const [selectionExpr, setSelectionExpr] = useState<string>(':');
  const [axisIndices, setAxisIndices] = useState<number[]>([]);
  const [complexMode, setComplexMode] = useState<ComplexMode>('magnitude');
  const [lineYScale, setLineYScale] = useState<AxisScale>('linear');

  const [slicePayload, setSlicePayload] = useState<DatasetSlicePayload | null>(null);
  const [sliceLoading, setSliceLoading] = useState(false);
  const [sliceError, setSliceError] = useState<string | null>(null);

  useEffect(() => {
    if (initialFilePath && dataFiles.some((f) => f.path === initialFilePath)) {
      setSelectedFilePath(initialFilePath);
    } else if (!dataFiles.some((f) => f.path === selectedFilePath)) {
      setSelectedFilePath(dataFiles[0]?.path ?? '');
    }
  }, [studyDetail.study_id, initialFilePath, dataFiles, selectedFilePath]);

  const activeFile = dataFiles.find((f) => f.path === selectedFilePath) ?? dataFiles[0] ?? null;

  useEffect(() => {
    if (!activeFile) {
      setInspection(null);
      setSelectedEntryPath('');
      setSlicePayload(null);
      return;
    }
    let cancelled = false;
    setInspectLoading(true);
    setInspectError(null);
    setInspection(null);
    setSlicePayload(null);

    transport
      .call<DataFileInspection>('data.inspect_file', { path: activeFile.path })
      .then((res) => {
        if (cancelled) return;
        setInspection(res);
        if (res.error) {
          setInspectError(sanitizeDisplayText(res.error));
        }
        const firstEntry = res.entries?.[0] ?? null;
        if (firstEntry) {
          setSelectedEntryPath(firstEntry.path);
          const defSel = defaultSelectionForEntry(firstEntry);
          setSelectionExpr(defSel);
          setAxisIndices(
            firstEntry.ndim > 2 ? firstEntry.shape.slice(0, -2).map(() => 0) : [],
          );
        } else {
          setSelectedEntryPath('');
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setInspectError(
          sanitizeDisplayText(err instanceof Error ? err.message : 'Unable to inspect data file'),
        );
      })
      .finally(() => {
        if (!cancelled) setInspectLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeFile?.path, transport]);

  const activeEntry = useMemo(
    () =>
      inspection && activeFile && inspection.file_path === activeFile.path
        ? (inspection.entries.find((e) => e.path === selectedEntryPath) ?? null)
        : null,
    [inspection, activeFile, selectedEntryPath],
  );

  const sliceSeqRef = useRef(0);

  const loadSlice = useCallback(
    async (filePath: string, datasetPath: string, sel: string, cMode: ComplexMode) => {
      const seq = ++sliceSeqRef.current;
      setSliceLoading(true);
      setSliceError(null);
      try {
        const res = await transport.call<DatasetSlicePayload>('data.slice', {
          path: filePath,
          dataset: datasetPath,
          selection: sel,
          complex_mode: cMode,
          max_points_1d: 1024,
          max_grid_2d: 64,
        });
        if (seq !== sliceSeqRef.current) return;
        setSlicePayload(res);
      } catch (err) {
        if (seq !== sliceSeqRef.current) return;
        setSliceError(
          sanitizeDisplayText(err instanceof Error ? err.message : 'Failed to load slice'),
        );
        setSlicePayload(null);
      } finally {
        if (seq === sliceSeqRef.current) setSliceLoading(false);
      }
    },
    [transport],
  );

  useEffect(() => {
    if (!activeFile || !activeEntry) return;
    void loadSlice(activeFile.path, activeEntry.path, selectionExpr, complexMode);
  }, [activeFile?.path, activeEntry?.path, complexMode, loadSlice]);

  if (dataFiles.length === 0) {
    return (
      <div className="wb-empty wb-empty-compact">
        <p className="wb-empty-title">No data files attached to this study</p>
        <p className="wb-empty-sub">
          Attach HDF5, NPZ, NPY, CSV, or JSON outputs to runs to inspect arrays and slices directly here.
        </p>
      </div>
    );
  }

  return (
    <div className="wb-data-pane">
      <div className="wb-data-filebar">
        <div className="wb-chip-row" role="group" aria-label="Study data files">
          {dataFiles.map((df) => (
            <button
              key={df.path}
              type="button"
              className={`wb-pill wb-pill-brand ${activeFile?.path === df.path ? 'is-active' : ''}`}
              aria-pressed={activeFile?.path === df.path}
              onClick={() => setSelectedFilePath(df.path)}
            >
              <span className="wb-data-fmt-tag">{df.format.toUpperCase()}</span>
              <span>{df.name || basenameOf(df.path)}</span>
              {df.datasets.length > 0 && (
                <span className="wb-muted wb-num">({formatDatasetCount(df.datasets.length)})</span>
              )}
            </button>
          ))}
        </div>

        {activeFile && (
          <button
            type="button"
            className={activeFile.format === 'hdf5' ? 'wb-btn wb-btn-h5' : 'wb-btn wb-btn-subtle'}
            data-h5-file={activeFile.format === 'hdf5' ? activeFile.path : undefined}
            onClick={() => void transport.openFile(activeFile.path)}
          >
            {activeFile.format === 'hdf5' ? 'Open in H5Web' : 'Open File'}
          </button>
        )}
      </div>

      {inspectError && (
        <div className="wb-overlap-warning" role="alert">
          {inspectError}
        </div>
      )}

      <div className="wb-data-layout">
        <aside className="wb-data-tree" aria-label="Dataset entries">
          <div className="wb-data-tree-head">
            <span>Datasets</span>
            {inspection && (
              <span className="wb-muted wb-num">{formatBytes(inspection.size_bytes)}</span>
            )}
          </div>
          {inspectLoading ? (
            <div className="wb-data-tree-empty wb-muted">Inspecting file…</div>
          ) : !inspection || inspection.entries.length === 0 ? (
            <div className="wb-data-tree-empty wb-muted">No inspectable entries found.</div>
          ) : (
            <div className="wb-data-entry-list">
              {inspection.entries.map((entry) => {
                const isSelected = entry.path === selectedEntryPath;
                return (
                  <button
                    key={entry.path}
                    type="button"
                    className={`wb-data-entry-btn ${isSelected ? 'is-selected' : ''}`}
                    aria-pressed={isSelected}
                    onClick={() => {
                      setSelectedEntryPath(entry.path);
                      const defSel = defaultSelectionForEntry(entry);
                      setSelectionExpr(defSel);
                      setAxisIndices(
                        entry.ndim > 2 ? entry.shape.slice(0, -2).map(() => 0) : [],
                      );
                      if (activeFile) {
                        void loadSlice(activeFile.path, entry.path, defSel, complexMode);
                      }
                    }}
                  >
                    <div className="wb-data-entry-top">
                      <span className="wb-data-entry-path wb-truncate">{entry.path}</span>
                      {entry.is_complex && <span className="wb-badge-complex">complex</span>}
                    </div>
                    <div className="wb-data-entry-meta wb-num">
                      <span>
                        {entry.shape.length > 0 ? entry.shape.join(' × ') : entry.kind}
                      </span>
                      <span className="wb-muted">{entry.dtype}</span>
                      <span className="wb-muted">{formatBytes(entry.nbytes)}</span>
                    </div>
                    {entry.columns.length > 0 && (
                      <div className="wb-data-entry-cols wb-muted">
                        {entry.columns.length}{' '}
                        {entry.columns.length === 1 ? 'column' : 'columns'}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </aside>

        <div className="wb-data-stage">
          {!activeEntry ? (
            <div className="wb-empty wb-empty-compact">
              <p className="wb-empty-sub">Select an entry from the dataset tree to slice and visualize.</p>
            </div>
          ) : (
            <>
              <div className="wb-data-controls">
                <form
                  className="wb-slice-form"
                  onSubmit={(ev) => {
                    ev.preventDefault();
                    if (activeFile) {
                      void loadSlice(activeFile.path, activeEntry.path, selectionExpr, complexMode);
                    }
                  }}
                >
                  <label className="wb-slice-label">
                    <span>Slice</span>
                    <input
                      type="text"
                      className="wb-input wb-num"
                      aria-label="Array slice expression"
                      value={selectionExpr}
                      onChange={(e) => setSelectionExpr(e.target.value)}
                      placeholder=": or 0, :, :"
                    />
                  </label>
                  <button
                    type="submit"
                    className="wb-btn wb-btn-subtle wb-btn-sm"
                    disabled={sliceLoading}
                  >
                    Apply
                  </button>
                </form>

                {activeEntry.is_complex && (
                  <div className="wb-chip-row" role="group" aria-label="Complex projection">
                    {(
                      [
                        ['magnitude', '|z|'],
                        ['phase', 'Phase'],
                        ['real', 'Re'],
                        ['imag', 'Im'],
                      ] as const
                    ).map(([modeKey, lbl]) => (
                      <button
                        key={modeKey}
                        type="button"
                        className={`wb-pill wb-pill-brand ${complexMode === modeKey ? 'is-active' : ''}`}
                        aria-pressed={complexMode === modeKey}
                        onClick={() => setComplexMode(modeKey)}
                      >
                        {lbl}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {activeEntry.ndim > 2 && axisIndices.length > 0 && (
                <div className="wb-data-nd-sliders">
                  {axisIndices.map((val, axIdx) => {
                    const dimLen = Math.max(1, activeEntry.shape[axIdx] ?? 1);
                    return (
                      <label key={axIdx} className="wb-data-nd-slider">
                        <span className="wb-num">
                          Axis {axIdx}: <strong>{val}</strong> / {dimLen - 1}
                        </span>
                        <input
                          type="range"
                          className="wb-range"
                          aria-label={`Leading axis ${axIdx} index`}
                          min={0}
                          max={Math.max(0, dimLen - 1)}
                          step={1}
                          value={val}
                          onChange={(e) => {
                            const nextVal = Number(e.target.value);
                            const nextIndices = axisIndices.map((old, i) =>
                              i === axIdx ? nextVal : old,
                            );
                            setAxisIndices(nextIndices);
                            const expr = [...nextIndices.map(String), ':', ':'].join(', ');
                            setSelectionExpr(expr);
                            if (activeFile) {
                              void loadSlice(activeFile.path, activeEntry.path, expr, complexMode);
                            }
                          }}
                        />
                      </label>
                    );
                  })}
                </div>
              )}

              {sliceError && (
                <div className="wb-overlap-warning" role="alert">
                  {sliceError}
                </div>
              )}

              {sliceLoading && !slicePayload && (
                <div className="wb-empty wb-empty-compact">
                  <p className="wb-muted">Loading slice…</p>
                </div>
              )}

              {slicePayload && (
                <>
                  <div className="wb-data-health-strip wb-num">
                    <span className="wb-meta-tag">
                      Shape: {slicePayload.sliced_shape.join(' × ') || 'scalar'}
                    </span>
                    <span className="wb-meta-tag">{slicePayload.dtype}</span>
                    {slicePayload.min_value !== null && slicePayload.min_value !== undefined && (
                      <span className="wb-meta-tag">
                        Min: {formatNumber(slicePayload.min_value)}
                      </span>
                    )}
                    {slicePayload.max_value !== null && slicePayload.max_value !== undefined && (
                      <span className="wb-meta-tag">
                        Max: {formatNumber(slicePayload.max_value)}
                      </span>
                    )}
                    {slicePayload.mean_value !== null && slicePayload.mean_value !== undefined && (
                      <span className="wb-meta-tag">
                        Mean: {formatNumber(slicePayload.mean_value)}
                      </span>
                    )}
                    {slicePayload.has_nan && (
                      <span className="wb-status-pill wb-health-fail">Contains NaN</span>
                    )}
                    {slicePayload.has_inf && (
                      <span className="wb-status-pill wb-health-warn">Contains Inf</span>
                    )}
                    {slicePayload.downsampled && (
                      <span className="wb-status-pill wb-health-warn">Downsampled preview</span>
                    )}
                    {slicePayload.truncated && (
                      <span className="wb-status-pill wb-health-unverified">Bounded slice</span>
                    )}
                  </div>

                  {slicePayload.view_kind === '1d' && (() => {
                    const baseLabel = humanizePhysicsKey(
                      basenameOf(slicePayload.dataset_path),
                      studyDetail.observable_labels,
                    );
                    const seriesLabel = slicePayload.is_complex
                      ? formatComplexProjectionLabel(baseLabel, slicePayload.complex_mode)
                      : baseLabel;
                    return (
                      <div className="wb-data-viz-card">
                        <div className="wb-pane-toolbar">
                          <span className="wb-muted">1D Array Slice</span>
                          <div className="wb-chip-row" role="group" aria-label="Y axis scale">
                            <button
                              type="button"
                              className={`wb-pill wb-pill-brand ${lineYScale === 'linear' ? 'is-active' : ''}`}
                              aria-pressed={lineYScale === 'linear'}
                              onClick={() => setLineYScale('linear')}
                            >
                              Linear Y
                            </button>
                            <button
                              type="button"
                              className={`wb-pill wb-pill-brand ${lineYScale === 'log' ? 'is-active' : ''}`}
                              aria-pressed={lineYScale === 'log'}
                              onClick={() => setLineYScale('log')}
                            >
                              Log Y
                            </button>
                          </div>
                        </div>
                        <InteractiveChart
                          series={[
                            {
                              label: seriesLabel,
                              x:
                                slicePayload.coords_1d.length === slicePayload.values_1d.length
                                  ? slicePayload.coords_1d
                                  : slicePayload.values_1d.map((_, i) => i),
                              y: slicePayload.values_1d,
                              mode: slicePayload.values_1d.length > 64 ? 'line' : 'both',
                            },
                          ]}
                          xLabel="Index"
                          yLabel={seriesLabel}
                          yScale={lineYScale}
                          height={285}
                        />
                      </div>
                    );
                  })()}

                  {slicePayload.view_kind === '2d' && (
                    <StaticHeatmapGrid
                      grid={slicePayload.grid_2d}
                      xValues={
                        slicePayload.x_coords_2d.length === (slicePayload.grid_2d[0]?.length ?? 0)
                          ? slicePayload.x_coords_2d
                          : (slicePayload.grid_2d[0] ?? []).map((_, i) => i)
                      }
                      yValues={
                        slicePayload.y_coords_2d.length === slicePayload.grid_2d.length
                          ? slicePayload.y_coords_2d
                          : slicePayload.grid_2d.map((_, i) => i)
                      }
                      xLabel="Column"
                      yLabel="Row"
                      zLabel={
                        slicePayload.is_complex
                          ? formatComplexProjectionLabel(
                              humanizePhysicsKey(
                                basenameOf(slicePayload.dataset_path),
                                studyDetail.observable_labels,
                              ),
                              slicePayload.complex_mode,
                            )
                          : humanizePhysicsKey(
                              basenameOf(slicePayload.dataset_path),
                              studyDetail.observable_labels,
                            )
                      }
                      ariaLabel="2D dataset slice heatmap"
                    />
                  )}

                  {slicePayload.view_kind === 'table' && (
                    <div className="wb-diff-scroll" tabIndex={0} role="region" aria-label="Dataset table preview">
                      <table className="wb-diff-table">
                        <thead>
                          <tr>
                            {slicePayload.table_columns.map((col) => (
                              <th key={col} scope="col">
                                <MathText
                                  text={humanizePhysicsKey(col, studyDetail.observable_labels)}
                                  inlineOnly
                                />
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {slicePayload.table_rows.map((row, rIdx) => (
                            <tr key={rIdx}>
                              {slicePayload.table_columns.map((col) => (
                                <td key={col} className="wb-num">
                                  {humanizeRegimeValue(row[col])}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {(slicePayload.view_kind === 'scalar' || slicePayload.view_kind === 'json') && (
                    <div className="wb-data-json-card">
                      <pre className="wb-data-pre wb-num">
                        {typeof slicePayload.scalar_value === 'object' &&
                        slicePayload.scalar_value !== null
                          ? JSON.stringify(slicePayload.scalar_value, null, 2)
                          : String(slicePayload.scalar_value ?? '—')}
                      </pre>
                    </div>
                  )}

                  {Object.keys(slicePayload.attrs ?? {}).length > 0 && (
                    <details className="wb-data-attrs">
                      <summary className="wb-data-attrs-summary">
                        Attributes ({Object.keys(slicePayload.attrs).length})
                      </summary>
                      <dl className="wb-kv-grid wb-data-attrs-grid">
                        {Object.entries(slicePayload.attrs).map(([ak, av]) => (
                          <div key={ak} className="wb-kv-item">
                            <dt className="wb-kv-key">
                              <MathText text={humanizePhysicsKey(ak)} inlineOnly />
                            </dt>
                            <dd className="wb-kv-val wb-num">{humanizeRegimeValue(av)}</dd>
                          </div>
                        ))}
                      </dl>
                    </details>
                  )}
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
