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
  Hdf5SeriesSource,
  StudyDetail,
  StudyViewSpec,
  WorkbenchTransport,
} from '../../types';
import { MathText, stripLatexToAccessibleText } from '../MathText';
import { type ChartSeries, InteractiveChart } from './InteractiveChart';
import { formatHdf5AxisLabel, StaticHeatmapGrid } from './HeatmapExplorer';

function formatBytes(nbytes: number): string {
  if (!Number.isFinite(nbytes) || nbytes < 0) return '—';
  if (nbytes < 1024) return `${nbytes} B`;
  if (nbytes < 1024 * 1024) return `${(nbytes / 1024).toFixed(1)} KiB`;
  if (nbytes < 1024 * 1024 * 1024) return `${(nbytes / (1024 * 1024)).toFixed(1)} MiB`;
  return `${(nbytes / (1024 * 1024 * 1024)).toFixed(2)} GiB`;
}

type DatasetModeFilter = 'all' | '1d' | '2d' | 'nd';

interface OverlayEntry {
  datasetPath: string;
  selection: string;
  label: string;
  payload: DatasetSlicePayload;
}

function defaultSelectionForEntry(entry: DataEntryInfo, modeFilter: DatasetModeFilter = 'all'): string {
  if (modeFilter === '1d' && entry.ndim === 2 && (entry.shape[0] ?? 0) <= 8) {
    return '0, :';
  }
  if (entry.ndim <= 2) return ':';
  const leading = entry.shape.slice(0, -2).map(() => '0');
  return [...leading, ':', ':'].join(', ');
}

function defaultLeadingIndices(entry: DataEntryInfo, modeFilter: DatasetModeFilter): number[] {
  if (modeFilter === '1d' && entry.ndim === 2 && (entry.shape[0] ?? 0) <= 8) {
    return [0];
  }
  return entry.ndim > 2 ? entry.shape.slice(0, -2).map(() => 0) : [];
}

function entryMatchesMode(entry: DataEntryInfo, modeFilter: DatasetModeFilter): boolean {
  if (modeFilter === 'all') return true;
  if (entry.kind !== 'array') return false;
  if (modeFilter === '1d') {
    return (entry.ndim === 1 && !entry.is_coordinate) || (entry.ndim === 2 && (entry.shape[0] ?? 0) <= 8);
  }
  if (modeFilter === '2d') {
    return entry.ndim >= 2;
  }
  return entry.ndim >= 3 || (entry.ndim === 2 && (entry.shape[0] ?? 0) <= 8);
}

function formatDatasetValueLabel(
  payload: DatasetSlicePayload,
  observableLabels?: Record<string, string>,
): string {
  const payloadLabel = typeof payload.label === 'string' && payload.label.trim() ? payload.label.trim() : '';
  const attrLabel =
    payloadLabel ||
    (typeof payload.attrs?.label === 'string' && payload.attrs.label.trim()
      ? payload.attrs.label.trim()
      : '');
  const attrUnits =
    typeof payload.attrs?.units === 'string' && payload.attrs.units.trim()
      ? payload.attrs.units.trim()
      : '';
  let base = attrLabel || humanizePhysicsKey(basenameOf(payload.dataset_path), observableLabels);
  if (attrUnits && !base.toLowerCase().includes(attrUnits.toLowerCase())) {
    base = `${base} (${attrUnits})`;
  }
  return payload.is_complex ? formatComplexProjectionLabel(base, payload.complex_mode) : base;
}

export interface DatasetBrowserPaneProps {
  studyDetail: StudyDetail;
  transport: WorkbenchTransport;
  initialFilePath?: string | null;
  modeFilter?: DatasetModeFilter;
  onRefreshStudy?: () => Promise<void>;
}

export function DatasetBrowserPane({
  studyDetail,
  transport,
  initialFilePath,
  modeFilter: initialModeFilter = 'all',
  onRefreshStudy,
}: DatasetBrowserPaneProps) {
  const [dimFilter, setDimFilter] = useState<DatasetModeFilter>(initialModeFilter);

  const dataFiles = useMemo<DataFileRef[]>(() => {
    return Array.isArray(studyDetail.data_files) && studyDetail.data_files.length > 0
      ? studyDetail.data_files
      : dedupeH5Files(studyDetail).map((h5) => ({
          path: h5.path,
          name: h5.name || basenameOf(h5.path),
          format: 'hdf5' as const,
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
  const [heatmapZScale, setHeatmapZScale] = useState<AxisScale>('linear');

  const [slicePayload, setSlicePayload] = useState<DatasetSlicePayload | null>(null);
  const [sliceLoading, setSliceLoading] = useState(false);
  const [sliceError, setSliceError] = useState<string | null>(null);

  const [overlays, setOverlays] = useState<OverlayEntry[]>([]);
  const [overlayBusy, setOverlayBusy] = useState(false);
  const [pinNotice, setPinNotice] = useState<string | null>(null);
  const [pinning, setPinning] = useState(false);

  useEffect(() => {
    setDimFilter(initialModeFilter);
    setOverlays([]);
    setPinNotice(null);
  }, [studyDetail.study_id, initialModeFilter]);

  useEffect(() => {
    if (initialFilePath && dataFiles.some((f) => f.path === initialFilePath)) {
      setSelectedFilePath(initialFilePath);
    } else if (!dataFiles.some((f) => f.path === selectedFilePath)) {
      setSelectedFilePath(dataFiles[0]?.path ?? '');
    }
  }, [studyDetail.study_id, initialFilePath, dataFiles, selectedFilePath]);

  const activeFile = dataFiles.find((f) => f.path === selectedFilePath) ?? dataFiles[0] ?? null;

  const pickDefaultEntry = useCallback(
    (entries: DataEntryInfo[], mode: DatasetModeFilter): DataEntryInfo | null => {
      if (entries.length === 0) return null;
      const modeMatches = entries.filter((e) => entryMatchesMode(e, mode));
      if (mode === '2d') {
        const dense2d = modeMatches.find(
          (e) => e.ndim >= 3 || (e.ndim === 2 && (e.shape[0] ?? 0) > 4),
        );
        if (dense2d) return dense2d;
      }
      if (mode === 'nd') {
        const trueNd = modeMatches.find((e) => e.ndim >= 3);
        if (trueNd) return trueNd;
      }
      if (modeMatches.length > 0) return modeMatches[0];
      return entries.find((e) => !e.is_coordinate) ?? entries[0];
    },
    [],
  );

  useEffect(() => {
    if (!activeFile) {
      setInspection(null);
      setSelectedEntryPath('');
      setSlicePayload(null);
      setOverlays([]);
      return;
    }
    let cancelled = false;
    setInspectLoading(true);
    setInspectError(null);
    setInspection(null);
    setSlicePayload(null);
    setOverlays([]);
    setDimFilter('all');

    transport
      .call<DataFileInspection>('data.inspect_file', { path: activeFile.path })
      .then((res) => {
        if (cancelled) return;
        setInspection(res);
        if (res.error) {
          setInspectError(sanitizeDisplayText(res.error));
        }
        const firstEntry = pickDefaultEntry(res.entries ?? [], 'all');
        if (firstEntry) {
          setSelectedEntryPath(firstEntry.path);
          const defSel = defaultSelectionForEntry(firstEntry, 'all');
          setSelectionExpr(defSel);
          setAxisIndices(defaultLeadingIndices(firstEntry, 'all'));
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
  }, [activeFile?.path, transport, pickDefaultEntry]);

  const dimCounts = useMemo(() => {
    const entries = inspection?.entries ?? [];
    return {
      all: entries.length,
      '1d': entries.filter((e) => entryMatchesMode(e, '1d')).length,
      '2d': entries.filter((e) => entryMatchesMode(e, '2d')).length,
      nd: entries.filter((e) => entryMatchesMode(e, 'nd')).length,
    };
  }, [inspection]);

  const displayedEntries = useMemo(() => {
    if (!inspection) return [];
    if (dimFilter === 'all') return inspection.entries;
    return inspection.entries.filter((e) => entryMatchesMode(e, dimFilter));
  }, [inspection, dimFilter]);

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
          max_grid_2d: 256,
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

  const overlayCandidates = useMemo(() => {
    if (!inspection || !activeEntry || slicePayload?.view_kind !== '1d') return [];
    const activeOverlayPaths = new Set(overlays.map((o) => o.datasetPath));
    return inspection.entries.filter((e) => {
      if (e.kind !== 'array' || e.is_coordinate) return false;
      if (e.path === activeEntry.path || activeOverlayPaths.has(e.path)) return false;
      return e.ndim === 1 || (e.ndim === 2 && (e.shape[0] ?? 0) <= 8);
    });
  }, [inspection, activeEntry, slicePayload?.view_kind, overlays]);

  const handleAddOverlay = async (datasetPath: string) => {
    if (!activeFile || !datasetPath || !inspection) return;
    const entry = inspection.entries.find((e) => e.path === datasetPath);
    if (!entry) return;
    const sel = entry.ndim === 2 ? '0, :' : ':';
    setOverlayBusy(true);
    try {
      const payload = await transport.call<DatasetSlicePayload>('data.slice', {
        path: activeFile.path,
        dataset: datasetPath,
        selection: sel,
        complex_mode: complexMode,
        max_points_1d: 1024,
        max_grid_2d: 256,
      });
      if (payload.view_kind === '1d') {
        setOverlays((prev) => [
          ...prev,
          {
            datasetPath,
            selection: payload.selection,
            label: formatDatasetValueLabel(payload, studyDetail.observable_labels),
            payload,
          },
        ]);
      }
    } catch {
      // Ignore incompatible overlay error silently.
    } finally {
      setOverlayBusy(false);
    }
  };

  const handlePinAsView = async () => {
    if (!activeFile || !activeEntry || !slicePayload) return;
    if (slicePayload.view_kind !== '1d' && slicePayload.view_kind !== '2d') return;
    setPinning(true);
    setPinNotice(null);

    const varLabel = formatDatasetValueLabel(slicePayload, studyDetail.observable_labels);
    const slugBase = basenameOf(slicePayload.dataset_path)
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 32);

    let view: StudyViewSpec;
    if (slicePayload.view_kind === '1d') {
      const xRaw = slicePayload.axis_labels?.[0] ?? '';
      const xFmt = formatHdf5AxisLabel(xRaw, studyDetail.parameter_labels) || 'Index';
      const primarySrc: Hdf5SeriesSource = {
        path: activeFile.path,
        dataset: slicePayload.dataset_path,
        x_dataset: slicePayload.axis_names?.[0]?.startsWith('/') ? slicePayload.axis_names[0] : null,
        selection: slicePayload.selection,
        label: varLabel,
        complex_mode: slicePayload.complex_mode,
        mode: slicePayload.values_1d.length > 64 ? 'line' : 'both',
      };
      if (overlays.length > 0) {
        const allSources: Hdf5SeriesSource[] = [
          primarySrc,
          ...overlays.map((ov) => ({
            path: activeFile.path,
            dataset: ov.datasetPath,
            x_dataset: ov.payload.axis_names?.[0]?.startsWith('/')
              ? ov.payload.axis_names[0]
              : null,
            selection: ov.selection,
            label: ov.label,
            complex_mode: ov.payload.complex_mode,
            mode: (ov.payload.values_1d.length > 64 ? 'line' : 'both') as 'line' | 'both',
          })),
        ];
        view = {
          id: `h5-${slugBase || 'curve'}-${Date.now().toString(36).slice(-4)}`,
          title: `${stripLatexToAccessibleText(varLabel)} (+${overlays.length} overlay${overlays.length === 1 ? '' : 's'})`,
          kind: 'curve',
          study_match: studyDetail.study_id,
          series_sources: allSources,
          x_label: xFmt,
          y_label: varLabel,
          y_scale: lineYScale,
        };
      } else {
        view = {
          id: `h5-${slugBase || 'curve'}-${Date.now().toString(36).slice(-4)}`,
          title: `${stripLatexToAccessibleText(varLabel)} vs ${stripLatexToAccessibleText(xFmt)}`,
          kind: 'curve',
          study_match: studyDetail.study_id,
          data_source: primarySrc,
          x_label: xFmt,
          y_label: varLabel,
          y_scale: lineYScale,
        };
      }
    } else {
      const yRaw = slicePayload.axis_labels?.[0] ?? '';
      const xRaw = slicePayload.axis_labels?.[1] ?? '';
      const yFmt = formatHdf5AxisLabel(yRaw, studyDetail.parameter_labels) || 'Row';
      const xFmt = formatHdf5AxisLabel(xRaw, studyDetail.parameter_labels) || 'Column';
      const sliceAxes =
        activeEntry.ndim > 2 ? activeEntry.shape.slice(0, -2).map((_, idx) => idx) : [];
      view = {
        id: `h5-${slugBase || 'map'}-${Date.now().toString(36).slice(-4)}`,
        title: `${stripLatexToAccessibleText(varLabel)} (${stripLatexToAccessibleText(yFmt)} × ${stripLatexToAccessibleText(xFmt)})`,
        kind: 'heatmap',
        study_match: studyDetail.study_id,
        data_source: {
          path: activeFile.path,
          dataset: slicePayload.dataset_path,
          y_dataset: slicePayload.axis_names?.[0]?.startsWith('/') ? slicePayload.axis_names[0] : null,
          x_dataset: slicePayload.axis_names?.[1]?.startsWith('/') ? slicePayload.axis_names[1] : null,
          selection: slicePayload.selection,
          slice_axes: sliceAxes,
          label: varLabel,
          complex_mode: slicePayload.complex_mode,
        },
        x_label: xFmt,
        y_label: yFmt,
        z_label: varLabel,
        z_scale: heatmapZScale,
      };
    }

    try {
      await transport.call('studies.save_view', { view });
      setPinNotice('Pinned to Overview');
      await onRefreshStudy?.();
      window.setTimeout(() => setPinNotice(null), 2600);
    } catch {
      setPinNotice('Unable to pin view');
      window.setTimeout(() => setPinNotice(null), 2600);
    } finally {
      setPinning(false);
    }
  };

  const handleSelectDimFilter = (nextMode: DatasetModeFilter) => {
    setDimFilter(nextMode);
    if (!inspection) return;
    const nextMatches =
      nextMode === 'all'
        ? inspection.entries
        : inspection.entries.filter((e) => entryMatchesMode(e, nextMode));
    const currentStillMatches = nextMatches.some((e) => e.path === selectedEntryPath);
    const target = currentStillMatches
      ? (inspection.entries.find((e) => e.path === selectedEntryPath) ?? null)
      : pickDefaultEntry(inspection.entries, nextMode);
    if (target) {
      setSelectedEntryPath(target.path);
      setOverlays([]);
      const defSel = defaultSelectionForEntry(target, nextMode);
      setSelectionExpr(defSel);
      setAxisIndices(defaultLeadingIndices(target, nextMode));
      if (activeFile) {
        void loadSlice(activeFile.path, target.path, defSel, complexMode);
      }
    }
  };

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
            <div className="wb-data-tree-head-right">
              {inspection && (
                <span className="wb-muted wb-num">{formatBytes(inspection.size_bytes)}</span>
              )}
            </div>
          </div>
          {inspection && inspection.entries.some((e) => e.kind === 'array') && (
            <div className="wb-data-dim-filters" role="group" aria-label="Filter datasets by dimensionality">
              {(
                [
                  ['all', 'All', dimCounts.all],
                  ['1d', '1D', dimCounts['1d']],
                  ['2d', '2D', dimCounts['2d']],
                  ['nd', 'N-D', dimCounts.nd],
                ] as const
              ).map(([fk, lbl, cnt]) => (
                <button
                  key={fk}
                  type="button"
                  className={`wb-pill ${dimFilter === fk ? 'is-active' : ''}`}
                  aria-pressed={dimFilter === fk}
                  disabled={fk !== 'all' && cnt === 0}
                  onClick={() => handleSelectDimFilter(fk)}
                >
                  <span>{lbl}</span>
                  {cnt > 0 && fk !== 'all' && <span className="wb-pill-count wb-num">{cnt}</span>}
                </button>
              ))}
            </div>
          )}
          {inspectLoading ? (
            <div className="wb-data-tree-empty wb-muted">Inspecting file…</div>
          ) : !inspection || displayedEntries.length === 0 ? (
            <div className="wb-data-tree-empty wb-muted">No matching datasets in this filter.</div>
          ) : (
            <div className="wb-data-entry-list">
              {displayedEntries.map((entry) => {
                const isSelected = entry.path === selectedEntryPath;
                const resolvedAxes = (entry.axis_labels ?? []).filter(Boolean);
                return (
                  <button
                    key={entry.path}
                    type="button"
                    className={`wb-data-entry-btn ${isSelected ? 'is-selected' : ''}`}
                    aria-pressed={isSelected}
                    onClick={() => {
                      setSelectedEntryPath(entry.path);
                      setOverlays([]);
                      const defSel = defaultSelectionForEntry(entry, dimFilter);
                      setSelectionExpr(defSel);
                      setAxisIndices(defaultLeadingIndices(entry, dimFilter));
                      if (activeFile) {
                        void loadSlice(activeFile.path, entry.path, defSel, complexMode);
                      }
                    }}
                  >
                    <div className="wb-data-entry-top">
                      <span
                        className="wb-data-entry-path wb-truncate"
                        title={entry.label ? `${entry.path} — ${entry.label}` : entry.path}
                      >
                        {entry.path}
                      </span>
                      {entry.is_complex && <span className="wb-badge-complex">complex</span>}
                      {entry.is_coordinate && <span className="wb-meta-tag">axis</span>}
                    </div>
                    <div className="wb-data-entry-meta wb-num">
                      <span>
                        {entry.shape.length > 0 ? entry.shape.join(' × ') : entry.kind}
                      </span>
                      <span className="wb-muted">{entry.dtype}</span>
                      <span className="wb-muted">{formatBytes(entry.nbytes)}</span>
                    </div>
                    {resolvedAxes.length > 0 && (
                      <div className="wb-data-entry-axes wb-muted wb-truncate">
                        {resolvedAxes.join(' × ')}
                      </div>
                    )}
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
              {((activeEntry.kind === 'array' && activeEntry.ndim >= 2) || activeEntry.is_complex) && (
                <div className="wb-data-controls">
                  {activeEntry.kind === 'array' && activeEntry.ndim >= 2 && (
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
                  )}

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
              )}

              {axisIndices.length > 0 && (
                <div className="wb-data-nd-sliders">
                  {axisIndices.map((val, axIdx) => {
                    const dimLen = Math.max(1, activeEntry.shape[axIdx] ?? 1);
                    const rawAxLabel =
                      activeEntry.axis_labels?.[axIdx] ||
                      slicePayload?.full_axis_labels?.[axIdx] ||
                      '';
                    const axTitle =
                      formatHdf5AxisLabel(rawAxLabel, studyDetail.parameter_labels) ||
                      (dimLen <= 4 && axIdx === 0 ? 'Branch' : `Axis ${axIdx}`);
                    const trailingCount = activeEntry.ndim - axisIndices.length;
                    const trailingTokens = Array.from({ length: Math.max(1, trailingCount) }, () => ':');

                    const applyLeading = (nextVal: number) => {
                      const nextIndices = axisIndices.map((old, i) =>
                        i === axIdx ? nextVal : old,
                      );
                      setAxisIndices(nextIndices);
                      const expr = [...nextIndices.map(String), ...trailingTokens].join(', ');
                      setSelectionExpr(expr);
                      if (activeFile) {
                        void loadSlice(activeFile.path, activeEntry.path, expr, complexMode);
                      }
                    };

                    if (dimLen <= 6) {
                      return (
                        <div key={axIdx} className="wb-hdf5-slice-group">
                          <span className="wb-nd-pins-label">
                            <MathText text={axTitle} inlineOnly />
                          </span>
                          <div className="wb-chip-row" role="group" aria-label={`Leading axis ${axIdx}`}>
                            {Array.from({ length: dimLen }, (_, idx) => (
                              <button
                                key={idx}
                                type="button"
                                className={`wb-pill wb-pill-brand ${val === idx ? 'is-active' : ''}`}
                                aria-pressed={val === idx}
                                onClick={() => applyLeading(idx)}
                              >
                                {idx}
                              </button>
                            ))}
                          </div>
                        </div>
                      );
                    }

                    return (
                      <label key={axIdx} className="wb-data-nd-slider">
                        <span className="wb-num">
                          <MathText text={axTitle} inlineOnly />: <strong>{val}</strong> / {dimLen - 1}
                        </span>
                        <input
                          type="range"
                          className="wb-range"
                          aria-label={`Leading axis ${axIdx} index`}
                          min={0}
                          max={Math.max(0, dimLen - 1)}
                          step={1}
                          value={val}
                          onChange={(e) => applyLeading(Number(e.target.value))}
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
                    <span className="wb-data-meta-line wb-muted">
                      <span>{slicePayload.sliced_shape.join(' × ') || 'scalar'}</span>
                      <span aria-hidden="true">·</span>
                      <span>{slicePayload.dtype}</span>
                      {slicePayload.min_value !== null &&
                        slicePayload.min_value !== undefined &&
                        slicePayload.max_value !== null &&
                        slicePayload.max_value !== undefined && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span>
                              [{formatNumber(slicePayload.min_value)}, {formatNumber(slicePayload.max_value)}]
                            </span>
                          </>
                        )}
                    </span>
                    {slicePayload.has_nan && (
                      <span className="wb-status-pill wb-health-fail">NaN</span>
                    )}
                    {slicePayload.has_inf && (
                      <span className="wb-status-pill wb-health-warn">Inf</span>
                    )}
                    {slicePayload.downsampled && (
                      <span className="wb-status-pill wb-health-warn">Downsampled</span>
                    )}

                    {(slicePayload.view_kind === '1d' || slicePayload.view_kind === '2d') && (
                      <div className="wb-data-pin-bar">
                        {pinNotice && (
                          <span className="wb-refresh-done" role="status">
                            {pinNotice}
                          </span>
                        )}
                        <button
                          type="button"
                          className="wb-btn wb-btn-subtle wb-btn-sm"
                          disabled={pinning}
                          onClick={() => void handlePinAsView()}
                        >
                          {pinning ? 'Pinning…' : 'Pin to Overview'}
                        </button>
                      </div>
                    )}
                  </div>

                  {slicePayload.view_kind === '1d' && (() => {
                    const seriesLabel = formatDatasetValueLabel(
                      slicePayload,
                      studyDetail.observable_labels,
                    );
                    const xRawLabel = slicePayload.axis_labels?.[0] ?? '';
                    const xAxisLabel =
                      formatHdf5AxisLabel(xRawLabel, studyDetail.parameter_labels) || 'Index';

                    const chartSeries: ChartSeries[] = [
                      {
                        label: seriesLabel,
                        x:
                          slicePayload.coords_1d.length === slicePayload.values_1d.length
                            ? slicePayload.coords_1d
                            : slicePayload.values_1d.map((_, i) => i),
                        y: slicePayload.values_1d,
                        mode: slicePayload.values_1d.length > 64 ? 'line' : 'both',
                      },
                      ...overlays.map((ov) => ({
                        label: ov.label,
                        x:
                          ov.payload.coords_1d.length === ov.payload.values_1d.length
                            ? ov.payload.coords_1d
                            : ov.payload.values_1d.map((_, i) => i),
                        y: ov.payload.values_1d,
                        mode: (ov.payload.values_1d.length > 64 ? 'line' : 'both') as
                          | 'line'
                          | 'both',
                      })),
                    ];

                    return (
                      <div className="wb-data-viz-card">
                        <div className="wb-pane-toolbar">
                          <div className="wb-data-overlay-bar">
                            {overlayCandidates.length > 0 && (
                              <label className="wb-inline-select">
                                <span className="wb-inline-select-lbl">+ Overlay</span>
                                <select
                                  className="wb-select wb-select-sm"
                                  aria-label="Overlay dataset"
                                  disabled={overlayBusy}
                                  value=""
                                  onChange={(e) => {
                                    const val = e.target.value;
                                    if (val) void handleAddOverlay(val);
                                  }}
                                >
                                  <option value="">Add 1D dataset…</option>
                                  {overlayCandidates.map((cand) => (
                                    <option key={cand.path} value={cand.path}>
                                      {cand.path} ({cand.shape.join('×')})
                                    </option>
                                  ))}
                                </select>
                              </label>
                            )}
                            {overlays.length > 0 && (
                              <div className="wb-data-overlay-chips">
                                {overlays.map((ov) => (
                                  <button
                                    key={ov.datasetPath}
                                    type="button"
                                    className="wb-pill is-active"
                                    title={`Remove overlay ${ov.datasetPath}`}
                                    onClick={() =>
                                      setOverlays((prev) =>
                                        prev.filter((item) => item.datasetPath !== ov.datasetPath),
                                      )
                                    }
                                  >
                                    <span>{basenameOf(ov.datasetPath)}</span>
                                    <span aria-hidden="true">×</span>
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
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
                          series={chartSeries}
                          xLabel={xAxisLabel}
                          yLabel={overlays.length > 0 ? 'Value' : seriesLabel}
                          yScale={lineYScale}
                          height={285}
                        />
                      </div>
                    );
                  })()}

                  {slicePayload.view_kind === '2d' && (() => {
                    const yRawLabel = slicePayload.axis_labels?.[0] ?? '';
                    const xRawLabel = slicePayload.axis_labels?.[1] ?? '';
                    const yAxisLabel =
                      formatHdf5AxisLabel(yRawLabel, studyDetail.parameter_labels) || 'Row';
                    const xAxisLabel =
                      formatHdf5AxisLabel(xRawLabel, studyDetail.parameter_labels) || 'Column';
                    const zAxisLabel = formatDatasetValueLabel(
                      slicePayload,
                      studyDetail.observable_labels,
                    );
                    return (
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
                        xLabel={xAxisLabel}
                        yLabel={yAxisLabel}
                        zLabel={zAxisLabel}
                        zScale={heatmapZScale}
                        onChangeZScale={setHeatmapZScale}
                        ariaLabel="2D dataset slice heatmap"
                      />
                    );
                  })()}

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
                        Dataset Attributes ({Object.keys(slicePayload.attrs).length})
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

                  {Object.keys(inspection?.root_attrs ?? slicePayload.root_attrs ?? {}).length > 0 && (
                    <details className="wb-data-attrs">
                      <summary className="wb-data-attrs-summary">
                        File Metadata ({Object.keys(inspection?.root_attrs ?? slicePayload.root_attrs ?? {}).length})
                      </summary>
                      <dl className="wb-kv-grid wb-data-attrs-grid">
                        {Object.entries(inspection?.root_attrs ?? slicePayload.root_attrs ?? {}).map(
                          ([ak, av]) => (
                            <div key={ak} className="wb-kv-item">
                              <dt className="wb-kv-key">
                                <MathText text={humanizePhysicsKey(ak)} inlineOnly />
                              </dt>
                              <dd className="wb-kv-val wb-num">{humanizeRegimeValue(av)}</dd>
                            </div>
                          ),
                        )}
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
