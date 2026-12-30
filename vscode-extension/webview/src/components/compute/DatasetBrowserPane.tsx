import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from 'react';

import {
  basenameOf,
  dedupeH5Files,
  formatComplexProjectionLabel,
  formatDatasetCount,
  formatFixedNumber,
  formatNumber,
  humanizePhysicsKey,
  humanizeRegimeValue,
  inferUniformDecimals,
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
import { useFloatingPresence } from './floatingPresence';
import { type ChartSeries, InteractiveChart } from './InteractiveChart';
import { formatHdf5AxisLabel, StaticHeatmapGrid } from './HeatmapExplorer';

function formatBytes(nbytes: number): string {
  if (!Number.isFinite(nbytes) || nbytes < 0) return '—';
  if (nbytes < 1024) return `${nbytes} B`;
  if (nbytes < 1024 * 1024) return `${(nbytes / 1024).toFixed(1)} KiB`;
  if (nbytes < 1024 * 1024 * 1024) return `${(nbytes / (1024 * 1024)).toFixed(1)} MiB`;
  return `${(nbytes / (1024 * 1024 * 1024)).toFixed(2)} GiB`;
}

function DatasetPath({ path, className, title }: { path: string; className: string; title?: string }) {
  const split = path.lastIndexOf('/') + 1;
  return (
    <span className={`wb-data-path ${className}`} title={title}>
      {split > 0 && <span className="wb-data-path-prefix wb-truncate">{path.slice(0, split)}</span>}
      <span className="wb-data-path-leaf wb-truncate">{path.slice(split)}</span>
    </span>
  );
}

type DatasetModeFilter = 'all' | '1d' | '2d' | 'nd';

interface OverlayEntry {
  datasetPath: string;
  selection: string;
  label: string;
  payload: DatasetSlicePayload;
}

/**
 * Pick pinned axes for an array entry.
 * For 3D+ arrays, mirrors backend smart slicing: keeps the 2 largest (preferring non-small >4
 * and coordinate-resolved) axes as `:` in original axis order, pinning remaining axes to 0.
 */
function defaultPinnedAxesForEntry(
  entry: DataEntryInfo,
  modeFilter: DatasetModeFilter = 'all',
): Record<number, number> {
  if (modeFilter === '1d' && entry.ndim === 2 && (entry.shape[0] ?? 0) <= 8) {
    return { 0: 0 };
  }
  if (entry.ndim <= 2) return {};

  const ranked = entry.shape.map((dimLen, idx) => {
    const size = Number.isFinite(dimLen) ? dimLen : 0;
    const hasCoord = Boolean(
      entry.axis_names?.[idx]?.trim() || entry.axis_labels?.[idx]?.trim(),
    );
    return {
      idx,
      size,
      nonSmall: size > 4 ? 1 : 0,
      hasCoord: hasCoord ? 1 : 0,
    };
  });

  ranked.sort((a, b) => {
    if (b.nonSmall !== a.nonSmall) return b.nonSmall - a.nonSmall;
    if (b.hasCoord !== a.hasCoord) return b.hasCoord - a.hasCoord;
    if (b.size !== a.size) return b.size - a.size;
    return a.idx - b.idx;
  });

  const keepAxes = new Set(ranked.slice(0, 2).map((r) => r.idx));
  const pinned: Record<number, number> = {};
  for (let idx = 0; idx < entry.ndim; idx++) {
    if (!keepAxes.has(idx) && (entry.shape[idx] ?? 0) > 0) {
      pinned[idx] = 0;
    }
  }
  return pinned;
}

function buildSelectionExpr(ndim: number, pinnedAxes: Record<number, number>): string {
  if (ndim <= 0 || Object.keys(pinnedAxes).length === 0) return ':';
  return Array.from({ length: ndim }, (_, idx) =>
    idx in pinnedAxes ? String(pinnedAxes[idx]) : ':',
  ).join(', ');
}

function defaultSelectionForEntry(entry: DataEntryInfo, modeFilter: DatasetModeFilter = 'all'): string {
  return buildSelectionExpr(entry.ndim, defaultPinnedAxesForEntry(entry, modeFilter));
}

function parsePinnedAxesFromExpr(expr: string, shape: number[]): Record<number, number> | null {
  const trimmed = expr.trim();
  if (!trimmed || trimmed === ':' || trimmed === '...') return null;
  const parts = trimmed.split(',').map((p) => p.trim());
  if (parts.length !== shape.length) return null;
  const pinned: Record<number, number> = {};
  for (let i = 0; i < parts.length; i++) {
    const tok = parts[i];
    if (tok === ':') continue;
    if (!/^-?\d+$/.test(tok)) return null;
    const dimLen = shape[i] ?? 0;
    if (dimLen <= 0) return null;
    let idx = Number(tok);
    if (idx < 0) idx = dimLen + idx;
    if (idx < 0 || idx >= dimLen) return null;
    pinned[i] = idx;
  }
  return pinned;
}

function formatCoordValueAt(coords: ReadonlyArray<number> | undefined, idx: number): string | null {
  if (!coords || idx < 0 || idx >= coords.length) return null;
  const val = coords[idx];
  if (typeof val !== 'number' || !Number.isFinite(val)) return null;
  const samples = [coords[0], val, coords[coords.length - 1]];
  const baseDec = inferUniformDecimals(samples, 3);
  if (baseDec < 0) {
    return formatFixedNumber(val, -1);
  }
  const step =
    idx + 1 < coords.length
      ? Math.abs(coords[idx + 1] - val)
      : idx > 0
        ? Math.abs(val - coords[idx - 1])
        : 0;
  let dec = baseDec;
  if (step > 0 && Number.isFinite(step)) {
    const stepDec = Math.max(0, Math.ceil(-Math.log10(step) - 1e-9));
    dec = Math.min(6, Math.max(dec, stepDec));
  }
  return formatFixedNumber(val, dec);
}

function entryMatchesMode(entry: DataEntryInfo, modeFilter: DatasetModeFilter): boolean {
  if (modeFilter === 'all') return true;
  if (entry.kind !== 'array') return false;
  if (modeFilter === '1d') {
    return entry.ndim === 1 && !entry.is_coordinate;
  }
  if (modeFilter === '2d') {
    return entry.ndim === 2;
  }
  return entry.ndim >= 3;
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
  onDeliverQuote?: (text: string, label: string) => void;
  onShowToast?: (message: string, tone?: 'neutral' | 'ok' | 'warn') => void;
}

const DATASETS_WIDTH_STORAGE_KEY = 'lemmata-cm-datasets-width';
const DATASETS_MIN_WIDTH = 220;
const DATASETS_MAX_WIDTH = 420;
const DATASETS_DEFAULT_WIDTH = 276;

function readStoredDatasetsWidth(): number {
  try {
    const raw = window.localStorage.getItem(DATASETS_WIDTH_STORAGE_KEY);
    if (!raw) return DATASETS_DEFAULT_WIDTH;
    const parsed = Number(raw);
    if (Number.isFinite(parsed)) {
      return Math.max(DATASETS_MIN_WIDTH, Math.min(DATASETS_MAX_WIDTH, Math.round(parsed)));
    }
  } catch {
    // Ignore restricted storage.
  }
  return DATASETS_DEFAULT_WIDTH;
}

export function DatasetBrowserPane({
  studyDetail,
  transport,
  initialFilePath,
  modeFilter: initialModeFilter = 'all',
  onRefreshStudy,
  onDeliverQuote,
  onShowToast,
}: DatasetBrowserPaneProps) {
  const paneRef = useRef<HTMLDivElement | null>(null);
  const [datasetsOpen, setDatasetsOpen] = useState(false);
  const datasetsPresence = useFloatingPresence(datasetsOpen, 135);
  const [dimFilter, setDimFilter] = useState<DatasetModeFilter>(initialModeFilter);
  const [isNarrowViewport, setIsNarrowViewport] = useState<boolean>(() =>
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(max-width: 899px)').matches
      : false,
  );
  const [datasetsWidth, setDatasetsWidth] = useState<number>(() => readStoredDatasetsWidth());
  const [resizingDatasets, setResizingDatasets] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia('(max-width: 899px)');
    const onChange = () => setIsNarrowViewport(mq.matches);
    onChange();
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  const persistDatasetsWidth = useCallback((nextWidth: number) => {
    const clamped = Math.max(DATASETS_MIN_WIDTH, Math.min(DATASETS_MAX_WIDTH, Math.round(nextWidth)));
    setDatasetsWidth(clamped);
    try {
      window.localStorage.setItem(DATASETS_WIDTH_STORAGE_KEY, String(clamped));
    } catch {
      // Ignore storage failures.
    }
  }, []);

  const handleDatasetsSashPointerDown = useCallback(
    (ev: ReactPointerEvent<HTMLDivElement>) => {
      ev.preventDefault();
      const startX = ev.clientX;
      const startWidth = datasetsWidth;
      setResizingDatasets(true);
      const prevCursor = document.body.style.cursor;
      const prevSelect = document.body.style.userSelect;
      document.body.style.cursor = 'col-resize';
      document.body.style.userSelect = 'none';

      const onMove = (moveEv: PointerEvent) => {
        const delta = moveEv.clientX - startX;
        const clamped = Math.max(
          DATASETS_MIN_WIDTH,
          Math.min(DATASETS_MAX_WIDTH, Math.round(startWidth + delta)),
        );
        setDatasetsWidth(clamped);
      };
      const onUp = (upEv: PointerEvent) => {
        const delta = upEv.clientX - startX;
        persistDatasetsWidth(startWidth + delta);
        setResizingDatasets(false);
        document.body.style.cursor = prevCursor;
        document.body.style.userSelect = prevSelect;
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        window.removeEventListener('pointercancel', onUp);
      };

      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
      window.addEventListener('pointercancel', onUp);
    },
    [datasetsWidth, persistDatasetsWidth],
  );

  const handleDatasetsSashKeyDown = useCallback(
    (ev: ReactKeyboardEvent<HTMLDivElement>) => {
      if (ev.key === 'ArrowLeft') {
        ev.preventDefault();
        persistDatasetsWidth(datasetsWidth - 16);
      } else if (ev.key === 'ArrowRight') {
        ev.preventDefault();
        persistDatasetsWidth(datasetsWidth + 16);
      }
    },
    [datasetsWidth, persistDatasetsWidth],
  );

  const isDockedDatasets = !isNarrowViewport;

  useEffect(() => {
    if (!datasetsOpen) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        ev.preventDefault();
        setDatasetsOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [datasetsOpen]);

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
  const [pinnedAxes, setPinnedAxes] = useState<Record<number, number>>({});
  const [coordCache, setCoordCache] = useState<Record<string, number[]>>({});
  const coordRequestedRef = useRef<Set<string>>(new Set());
  const activeFilePathRef = useRef<string>('');
  const [complexMode, setComplexMode] = useState<ComplexMode>('magnitude');
  const [lineYScale, setLineYScale] = useState<AxisScale>('linear');
  const [heatmapZScale, setHeatmapZScale] = useState<AxisScale>('linear');

  const [slicePayload, setSlicePayload] = useState<DatasetSlicePayload | null>(null);
  const [sliceLoading, setSliceLoading] = useState(false);
  const [sliceError, setSliceError] = useState<string | null>(null);

  const [overlays, setOverlays] = useState<OverlayEntry[]>([]);
  const [overlayBusy, setOverlayBusy] = useState(false);
  const [selectedDatasetPaths, setSelectedDatasetPaths] = useState<string[]>([]);
  const [pinNotice, setPinNotice] = useState<string | null>(null);
  const [pinning, setPinning] = useState(false);

  useEffect(() => {
    setDimFilter(initialModeFilter);
    setOverlays([]);
    setSelectedDatasetPaths([]);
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
  activeFilePathRef.current = activeFile?.path ?? '';

  const pickDefaultEntry = useCallback(
    (entries: DataEntryInfo[], mode: DatasetModeFilter): DataEntryInfo | null => {
      if (entries.length === 0) return null;
      if (mode === 'all') {
        return entries.find((e) => !e.is_coordinate) ?? entries[0];
      }
      const modeMatches = entries.filter((e) => entryMatchesMode(e, mode));
      if (mode === '2d') {
        const dense2d = modeMatches.find((e) => (e.shape[0] ?? 0) > 4);
        if (dense2d) return dense2d;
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
    setSelectedDatasetPaths([]);
    setDimFilter('all');
    setCoordCache({});
    coordRequestedRef.current = new Set();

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
          const defPins = defaultPinnedAxesForEntry(firstEntry, 'all');
          setPinnedAxes(defPins);
          setSelectionExpr(buildSelectionExpr(firstEntry.ndim, defPins));
        } else {
          setSelectedEntryPath('');
          setPinnedAxes({});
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

  // Lazily fetch 1D coordinate arrays for pinned axes so sliders display physical coordinate values.
  useEffect(() => {
    if (!activeFile || !activeEntry) return;
    const pinnedAxisIndices = Object.keys(pinnedAxes).map(Number);
    if (pinnedAxisIndices.length === 0) return;

    const targetFilePath = activeFile.path;
    for (const axIdx of pinnedAxisIndices) {
      if (slicePayload?.full_axis_coords?.[axIdx]?.length === activeEntry.shape[axIdx]) {
        continue;
      }
      const coordPath = (
        activeEntry.axis_names?.[axIdx] ||
        slicePayload?.full_axis_names?.[axIdx] ||
        ''
      ).trim();
      if (!coordPath.startsWith('/')) continue;
      const cacheKey = `${targetFilePath}::${coordPath}`;
      if (coordRequestedRef.current.has(cacheKey)) continue;
      coordRequestedRef.current.add(cacheKey);
      const dimLen = Math.max(1, activeEntry.shape[axIdx] ?? 1);
      transport
        .call<DatasetSlicePayload>('data.slice', {
          path: targetFilePath,
          dataset: coordPath,
          selection: ':',
          complex_mode: 'magnitude',
          max_points_1d: Math.max(1024, dimLen),
          max_grid_2d: 16,
        })
        .then((res) => {
          if (activeFilePathRef.current !== targetFilePath) return;
          if (res.view_kind !== '1d' || !Array.isArray(res.values_1d) || res.values_1d.length !== dimLen) {
            return;
          }
          const nums = res.values_1d.map((v) => (typeof v === 'number' && Number.isFinite(v) ? v : NaN));
          if (nums.some((v) => Number.isFinite(v))) {
            setCoordCache((prev) => ({ ...prev, [cacheKey]: nums }));
          }
        })
        .catch(() => {
          coordRequestedRef.current.delete(cacheKey);
        });
    }
  }, [activeFile?.path, activeEntry, pinnedAxes, slicePayload?.full_axis_names, slicePayload?.full_axis_coords, transport]);

  const overlayCandidates = useMemo(() => {
    if (!inspection || !activeEntry || slicePayload?.view_kind !== '1d') return [];
    const activeOverlayPaths = new Set(overlays.map((o) => o.datasetPath));
    return inspection.entries.filter((e) => {
      if (e.kind !== 'array' || e.is_coordinate) return false;
      if (e.path === activeEntry.path || activeOverlayPaths.has(e.path)) return false;
      return e.ndim === 1 || (e.ndim === 2 && (e.shape[0] ?? 0) <= 8);
    });
  }, [inspection, activeEntry, slicePayload?.view_kind, overlays]);

  const selectedDatasetEntries = useMemo(() => {
    if (!inspection || selectedDatasetPaths.length === 0) return [];
    const byPath = new Map(inspection.entries.map((e) => [e.path, e]));
    return selectedDatasetPaths
      .map((p) => byPath.get(p))
      .filter((e): e is DataEntryInfo => Boolean(e));
  }, [inspection, selectedDatasetPaths]);

  const compatible1DSelected = useMemo(
    () =>
      selectedDatasetEntries.filter(
        (e) =>
          e.kind === 'array' &&
          !e.is_coordinate &&
          (e.ndim === 1 || (e.ndim === 2 && (e.shape[0] ?? 0) <= 8)),
      ),
    [selectedDatasetEntries],
  );

  const handleToggleDatasetSelection = useCallback((datasetPath: string) => {
    setSelectedDatasetPaths((prev) =>
      prev.includes(datasetPath) ? prev.filter((p) => p !== datasetPath) : [...prev, datasetPath],
    );
  }, []);

  const handleOverlaySelected1D = useCallback(async () => {
    if (!activeFile || compatible1DSelected.length < 2) return;
    const [primary, ...rest] = compatible1DSelected;
    const primarySel = primary.ndim === 2 ? '0, :' : ':';
    const primaryPins: Record<number, number> = primary.ndim === 2 ? { 0: 0 } : {};
    setSelectedEntryPath(primary.path);
    setPinnedAxes(primaryPins);
    setSelectionExpr(primarySel);
    setOverlays([]);
    setOverlayBusy(true);
    try {
      await loadSlice(activeFile.path, primary.path, primarySel, complexMode);
      const nextOverlays: OverlayEntry[] = [];
      for (const entry of rest) {
        const sel = entry.ndim === 2 ? '0, :' : ':';
        try {
          const payload = await transport.call<DatasetSlicePayload>('data.slice', {
            path: activeFile.path,
            dataset: entry.path,
            selection: sel,
            complex_mode: complexMode,
            max_points_1d: 1024,
            max_grid_2d: 256,
          });
          if (payload.view_kind === '1d') {
            nextOverlays.push({
              datasetPath: entry.path,
              selection: payload.selection,
              label: formatDatasetValueLabel(payload, studyDetail.observable_labels),
              payload,
            });
          }
        } catch {
          // Skip incompatible entry.
        }
      }
      setOverlays(nextOverlays);
      setSelectedDatasetPaths([]);
      setDatasetsOpen(false);
    } finally {
      setOverlayBusy(false);
    }
  }, [activeFile, compatible1DSelected, complexMode, loadSlice, transport, studyDetail.observable_labels]);

  const handleQuoteSelectedDatasets = useCallback(() => {
    if (!activeFile || selectedDatasetEntries.length === 0) return;
    const lines = selectedDatasetEntries.map(
      (e) =>
        `- ${activeFile.path}::${e.path} (${e.shape.length > 0 ? e.shape.join('×') : e.kind}, ${e.dtype})`,
    );
    const text = `Datasets (${selectedDatasetEntries.length}) in ${activeFile.path}:\n${lines.join('\n')}`;
    if (onDeliverQuote) {
      onDeliverQuote(text, `${selectedDatasetEntries.length} datasets`);
      return;
    }
    void transport.copyText(text);
  }, [activeFile, selectedDatasetEntries, onDeliverQuote, transport]);

  const handleCopySelectedDatasetSpecs = useCallback(async () => {
    if (!activeFile || selectedDatasetEntries.length === 0) return;
    const text = selectedDatasetEntries.map((e) => `${activeFile.path}::${e.path}`).join('\n');
    const ok = await transport.copyText(text);
    onShowToast?.(
      ok ? `Copied ${selectedDatasetEntries.length} dataset specs` : 'Unable to copy specs',
      ok ? 'ok' : 'warn',
    );
  }, [activeFile, selectedDatasetEntries, transport, onShowToast]);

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
      const sliceAxes = Object.keys(pinnedAxes)
        .map(Number)
        .filter((n) => Number.isInteger(n) && n >= 0)
        .sort((a, b) => a - b);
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
      const defPins = defaultPinnedAxesForEntry(target, nextMode);
      const defSel = buildSelectionExpr(target.ndim, defPins);
      setPinnedAxes(defPins);
      setSelectionExpr(defSel);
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
    <div
      ref={paneRef}
      className="wb-data-pane"
      data-datasets-open={datasetsOpen ? 'true' : 'false'}
      data-datasets-docked={isDockedDatasets ? 'true' : 'false'}
    >
      <div className="wb-data-filebar">
        <div className="wb-data-filebar-left">
          <button
            type="button"
            className={`wb-btn wb-btn-subtle wb-btn-sm wb-sidebar-toggle-btn wb-cm-datasets-trigger ${datasetsOpen ? 'is-active' : ''}`}
            data-testid="toggle-datasets-sidebar-btn"
            aria-expanded={datasetsOpen}
            title={datasetsOpen ? 'Hide Datasets panel' : 'Browse Datasets'}
            onClick={() => setDatasetsOpen((v) => !v)}
          >
            <svg
              className="wb-cm-studies-icon"
              width="13"
              height="13"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
            >
              <ellipse cx="8" cy="4" rx="5.5" ry="2.2" stroke="currentColor" strokeWidth="1.35" />
              <path
                d="M2.5 4v4c0 1.22 2.46 2.2 5.5 2.2s5.5-.98 5.5-2.2V4M2.5 8v4c0 1.22 2.46 2.2 5.5 2.2s5.5-.98 5.5-2.2V8"
                stroke="currentColor"
                strokeWidth="1.35"
              />
            </svg>
            <span>Datasets</span>
            {inspection && <span className="wb-cm-studies-count wb-num">{inspection.entries.length}</span>}
            <svg
              className={`wb-cm-chevron ${datasetsOpen ? 'is-open' : ''}`}
              width="10"
              height="10"
              viewBox="0 0 12 12"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M2.5 4.5L6 8L9.5 4.5"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>

          {activeEntry && (
            <button
              type="button"
              className="wb-cm-active-ds-pill"
              title={`Active dataset: ${activeEntry.path}${activeEntry.label ? ` — ${activeEntry.label}` : ''}. Click to switch.`}
              onClick={() => setDatasetsOpen(true)}
            >
              <DatasetPath path={activeEntry.path} className="wb-cm-active-ds-path" />
              {activeEntry.shape.length > 0 && (
                <span className="wb-cm-active-ds-shape wb-num">
                  {activeEntry.shape.join(' × ')}
                </span>
              )}
            </button>
          )}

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
                {(df.datasets?.length ?? df.dataset_count ?? 0) > 0 && (
                  <span className="wb-muted wb-num">
                    ({formatDatasetCount(df.datasets?.length ?? df.dataset_count ?? 0)})
                  </span>
                )}
              </button>
            ))}
          </div>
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

      <div className={`wb-data-layout ${datasetsOpen && isDockedDatasets ? 'is-docked-open' : 'is-sidebar-collapsed'}`}>
        {(isDockedDatasets ? datasetsOpen : datasetsPresence.mounted) && (
          <>
            {!isDockedDatasets && (
              <div
                className="wb-sidebar-scrim wb-cm-scrim"
                data-state={datasetsPresence.dataState}
                aria-hidden="true"
                onClick={() => setDatasetsOpen(false)}
              />
            )}
            <aside
              className={`wb-data-tree ${
                isDockedDatasets
                  ? 'wb-cm-docked-pane wb-cm-docked-datasets'
                  : 'wb-cm-overlay-pane wb-cm-overlay-left is-overlay'
              }`}
              aria-label="Dataset entries"
              data-testid="datasets-sidebar"
              data-docked={isDockedDatasets ? 'true' : undefined}
              data-overlay={!isDockedDatasets ? 'true' : undefined}
              data-state={isDockedDatasets ? 'open' : datasetsPresence.dataState}
              aria-hidden={!isDockedDatasets && datasetsPresence.dataState === 'closing' ? true : undefined}
              style={isDockedDatasets ? { width: `${datasetsWidth}px` } : undefined}
            >
              <div className="wb-data-tree-head">
                <span>Datasets</span>
                <div className="wb-data-tree-head-right">
                  {inspection && (
                    <span className="wb-muted wb-num">{formatBytes(inspection.size_bytes)}</span>
                  )}
                  <button
                    type="button"
                    className="wb-icon-btn wb-sidebar-close-btn"
                    aria-label="Close datasets panel"
                    title="Close Datasets"
                    onClick={() => setDatasetsOpen(false)}
                  >
                    ✕
                  </button>
                </div>
              </div>
              {inspection && inspection.entries.some((e) => e.kind === 'array') && (
                <div className="wb-data-dim-filters" role="group" aria-label="Filter datasets by dimensionality">
                  {(
                    [
                      ['all', 'All', dimCounts.all],
                      ['1d', '1D', dimCounts['1d']],
                      ['2d', '2D', dimCounts['2d']],
                      ['nd', '3D+', dimCounts.nd],
                    ] as const
                  )
                    .filter(([fk, , cnt]) => fk === 'all' || cnt > 0)
                    .map(([fk, lbl, cnt]) => (
                      <button
                        key={fk}
                        type="button"
                        className={`wb-pill ${dimFilter === fk ? 'is-active' : ''}`}
                        aria-pressed={dimFilter === fk}
                        onClick={() => handleSelectDimFilter(fk)}
                      >
                        <span>{lbl}</span>
                        {cnt > 0 && fk !== 'all' && <span className="wb-pill-count wb-num">{cnt}</span>}
                      </button>
                    ))}
                </div>
              )}
              {selectedDatasetEntries.length >= 2 && (
                <div
                  className="wb-cm-rail-selbar"
                  role="toolbar"
                  aria-label="Selected datasets actions"
                  data-testid="datasets-selection-bar"
                >
                  <div className="wb-cm-rail-selbar-top">
                    <span className="wb-cm-rail-sel-count wb-num">
                      {selectedDatasetEntries.length} selected
                    </span>
                    <button
                      type="button"
                      className="wb-icon-btn wb-cm-close-btn"
                      aria-label="Clear dataset selection"
                      onClick={() => setSelectedDatasetPaths([])}
                    >
                      ✕
                    </button>
                  </div>
                  <div className="wb-cm-rail-selbar-actions">
                    {compatible1DSelected.length >= 2 && (
                      <button
                        type="button"
                        className="wb-btn wb-btn-accent wb-btn-xs"
                        disabled={overlayBusy}
                        data-testid="datasets-sel-overlay-btn"
                        onClick={() => void handleOverlaySelected1D()}
                      >
                        Overlay ({compatible1DSelected.length})
                      </button>
                    )}
                    <button
                      type="button"
                      className="wb-btn wb-btn-subtle wb-btn-xs"
                      data-testid="datasets-sel-quote-btn"
                      onClick={handleQuoteSelectedDatasets}
                    >
                      Quote
                    </button>
                    <button
                      type="button"
                      className="wb-btn wb-btn-subtle wb-btn-xs"
                      onClick={() => void handleCopySelectedDatasetSpecs()}
                    >
                      Copy
                    </button>
                  </div>
                </div>
              )}
              {inspectLoading ? (
                <div className="wb-data-tree-empty wb-muted">Inspecting file…</div>
              ) : !inspection || displayedEntries.length === 0 ? (
                <div className="wb-data-tree-empty wb-muted">No matching datasets in this filter.</div>
              ) : (
                <div
                  className={`wb-data-entry-list ${
                    selectedDatasetPaths.length > 0 ? 'has-multi-select' : ''
                  }`}
                >
                  {displayedEntries.map((entry) => {
                    const isSelected = entry.path === selectedEntryPath;
                    const isMultiChecked = selectedDatasetPaths.includes(entry.path);
                    const resolvedAxes = (entry.axis_labels ?? []).filter(Boolean);
                    return (
                      <div
                        key={entry.path}
                        role="button"
                        tabIndex={0}
                        className={`wb-data-entry-btn ${isSelected ? 'is-selected' : ''} ${
                          isMultiChecked ? 'is-multi-checked' : ''
                        }`}
                        data-dataset-path={entry.path}
                        data-multi-checked={isMultiChecked ? 'true' : undefined}
                        aria-pressed={isSelected}
                        onClick={(ev) => {
                          if (ev.metaKey || ev.ctrlKey || ev.shiftKey) {
                            ev.preventDefault();
                            handleToggleDatasetSelection(entry.path);
                            return;
                          }
                          setSelectedDatasetPaths([]);
                          setSelectedEntryPath(entry.path);
                          setOverlays([]);
                          const defPins = defaultPinnedAxesForEntry(entry, dimFilter);
                          const defSel = buildSelectionExpr(entry.ndim, defPins);
                          setPinnedAxes(defPins);
                          setSelectionExpr(defSel);
                          setDatasetsOpen(false);
                          if (activeFile) {
                            void loadSlice(activeFile.path, entry.path, defSel, complexMode);
                          }
                        }}
                        onKeyDown={(ev) => {
                          if (ev.key === 'Enter' || ev.key === ' ') {
                            ev.preventDefault();
                            setSelectedDatasetPaths([]);
                            setSelectedEntryPath(entry.path);
                            setOverlays([]);
                            const defPins = defaultPinnedAxesForEntry(entry, dimFilter);
                            const defSel = buildSelectionExpr(entry.ndim, defPins);
                            setPinnedAxes(defPins);
                            setSelectionExpr(defSel);
                            setDatasetsOpen(false);
                            if (activeFile) {
                              void loadSlice(activeFile.path, entry.path, defSel, complexMode);
                            }
                          }
                        }}
                      >
                        <div className="wb-data-entry-top">
                          <label
                            className="wb-cm-row-check-wrap"
                            title="Select dataset"
                            onClick={(ev) => ev.stopPropagation()}
                          >
                            <input
                              type="checkbox"
                              className="wb-cm-row-check"
                              aria-label={`Select dataset ${entry.path}`}
                              checked={isMultiChecked}
                              onChange={() => handleToggleDatasetSelection(entry.path)}
                            />
                          </label>
                          <DatasetPath
                            path={entry.path}
                            className="wb-data-entry-path"
                            title={entry.label ? `${entry.path} — ${entry.label}` : entry.path}
                          />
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
                      </div>
                    );
                  })}
                </div>
              )}
            </aside>
            {isDockedDatasets && (
              <div
                className={`wb-cm-split-sash wb-cm-split-sash-left ${resizingDatasets ? 'is-dragging' : ''}`}
                role="separator"
                aria-orientation="vertical"
                aria-label="Resize datasets panel"
                aria-valuenow={datasetsWidth}
                aria-valuemin={DATASETS_MIN_WIDTH}
                aria-valuemax={DATASETS_MAX_WIDTH}
                tabIndex={0}
                onPointerDown={handleDatasetsSashPointerDown}
                onKeyDown={handleDatasetsSashKeyDown}
              />
            )}
          </>
        )}

        <div key={`${activeFile?.path ?? ''}::${selectedEntryPath}`} className="wb-data-stage">
          {!activeEntry ? (
            <div className="wb-empty wb-empty-compact">
              <p className="wb-empty-sub">Select an entry from the dataset tree to slice and visualize.</p>
            </div>
          ) : (
            <>
              {(((activeEntry.kind === 'array' && activeEntry.ndim >= 2) || activeEntry.is_complex) ||
                slicePayload) && (
                <div className="wb-cm-data-strip">
                  {slicePayload && (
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
                    </div>
                  )}

                  <div className="wb-data-controls">
                    {activeEntry.kind === 'array' && activeEntry.ndim >= 2 && (
                      <form
                        className="wb-slice-form"
                        onSubmit={(ev) => {
                          ev.preventDefault();
                          const parsedPins = parsePinnedAxesFromExpr(selectionExpr, activeEntry.shape);
                          if (parsedPins) {
                            setPinnedAxes(parsedPins);
                          }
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
                      <div className="wb-segmented" role="group" aria-label="Complex projection">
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
                            className={`wb-segmented-btn ${complexMode === modeKey ? 'is-active' : ''}`}
                            aria-pressed={complexMode === modeKey}
                            onClick={() => setComplexMode(modeKey)}
                          >
                            {lbl}
                          </button>
                        ))}
                      </div>
                    )}

                    {slicePayload &&
                      (slicePayload.view_kind === '1d' || slicePayload.view_kind === '2d') && (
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
                </div>
              )}

              {Object.keys(pinnedAxes).length > 0 && (
                <div className="wb-data-nd-sliders">
                  {Object.keys(pinnedAxes)
                    .map(Number)
                    .sort((a, b) => a - b)
                    .map((axIdx) => {
                      const val = pinnedAxes[axIdx] ?? 0;
                      const dimLen = Math.max(1, activeEntry.shape[axIdx] ?? 1);
                      const rawAxLabel =
                        activeEntry.axis_labels?.[axIdx] ||
                        slicePayload?.full_axis_labels?.[axIdx] ||
                        '';
                      const axTitle =
                        formatHdf5AxisLabel(rawAxLabel, studyDetail.parameter_labels) ||
                        (dimLen <= 4 ? 'Branch' : `Axis ${axIdx}`);
                      const coordPath = (
                        activeEntry.axis_names?.[axIdx] ||
                        slicePayload?.full_axis_names?.[axIdx] ||
                        ''
                      ).trim();
                      const coordValues =
                        slicePayload?.full_axis_coords?.[axIdx] ??
                        (activeFile && coordPath.startsWith('/')
                          ? coordCache[`${activeFile.path}::${coordPath}`]
                          : undefined);
                      const physValStr = formatCoordValueAt(coordValues, val);

                      const applyPin = (nextVal: number) => {
                        const nextPins = { ...pinnedAxes, [axIdx]: nextVal };
                        setPinnedAxes(nextPins);
                        const expr = buildSelectionExpr(activeEntry.ndim, nextPins);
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
                            <div className="wb-chip-row" role="group" aria-label={`Pinned axis ${axIdx}`}>
                              {Array.from({ length: dimLen }, (_, idx) => {
                                const pillVal = formatCoordValueAt(coordValues, idx);
                                return (
                                  <button
                                    key={idx}
                                    type="button"
                                    className={`wb-pill wb-pill-brand ${val === idx ? 'is-active' : ''}`}
                                    aria-pressed={val === idx}
                                    title={pillVal !== null ? `${pillVal} (index ${idx})` : `Index ${idx}`}
                                    onClick={() => applyPin(idx)}
                                  >
                                    {pillVal ?? idx}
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
                            {physValStr !== null ? (
                              <>
                                <strong>{physValStr}</strong>{' '}
                                <span className="wb-muted">
                                  ({val} / {dimLen - 1})
                                </span>
                              </>
                            ) : (
                              <>
                                <strong>{val}</strong> / {dimLen - 1}
                              </>
                            )}
                          </span>
                          <input
                            type="range"
                            className="wb-range"
                            aria-label={`Pinned axis ${axIdx} index`}
                            min={0}
                            max={Math.max(0, dimLen - 1)}
                            step={1}
                            value={val}
                            onChange={(e) => applyPin(Number(e.target.value))}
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
                          <div className="wb-segmented" role="group" aria-label="Y axis scale">
                            <button
                              type="button"
                              className={`wb-segmented-btn ${lineYScale === 'linear' ? 'is-active' : ''}`}
                              aria-pressed={lineYScale === 'linear'}
                              onClick={() => setLineYScale('linear')}
                            >
                              Linear Y
                            </button>
                            <button
                              type="button"
                              className={`wb-segmented-btn ${lineYScale === 'log' ? 'is-active' : ''}`}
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
                        resetKey={`${activeFile?.path ?? ''}::${activeEntry?.path ?? ''}`}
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
