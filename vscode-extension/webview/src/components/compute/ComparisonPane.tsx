import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import {
  cleanStudyTitle,
  formatFixedNumber,
  formatNumber,
  humanizePhysicsKey,
  humanizeRegimeValue,
  inferUniformDecimals,
  rankObservableKeys,
  sanitizeDisplayText,
} from '../../physicsFormat';
import type {
  RunDiffResult,
  StudyComparisonResult,
  StudyDetail,
  StudyRunRow,
  StudySummary,
  WorkbenchTransport,
} from '../../types';
import { MathText, stripLatexToAccessibleText } from '../MathText';
import { axisValueKey, deriveStudyAxes } from './HeatmapExplorer';
import { cleanRunDisplayName, healthLabel, resolveRunRowStatus } from './RunInspectorDrawer';

type CompareSubMode = 'table' | 'compare';
type IntersectionKind = 'slice' | 'studies';

function hasPopulatedObservables(row: StudyRunRow): boolean {
  return Object.values(row.observables ?? {}).some(
    (v) => v !== null && v !== undefined && v !== '',
  );
}

function isFailedAttemptRun(row: StudyRunRow): boolean {
  const st = (row.status || '').toLowerCase();
  if (st === 'failed' || st === 'crashed' || st === 'error') {
    return true;
  }
  return (row.health || '').toLowerCase() === 'fail' && !hasPopulatedObservables(row);
}

export interface ComparisonPaneProps {
  studyDetail: StudyDetail;
  studies: StudySummary[];
  transport: WorkbenchTransport;
  onSelectRunId?: (runId: string) => void;
  initialCompareStudyB?: { studyId: string; seq: number } | null;
  onConsumeCompareStudyB?: () => void;
  onRefreshStudy?: () => Promise<void>;
  onDeliverQuote?: (text: string, label: string, quoteMeta?: Record<string, unknown>) => void;
  onShowToast?: (message: string, tone?: 'neutral' | 'ok' | 'warn') => void;
}

export function ComparisonPane({
  studyDetail,
  studies,
  transport,
  onSelectRunId,
  initialCompareStudyB = null,
  onConsumeCompareStudyB,
  onRefreshStudy,
  onDeliverQuote,
  onShowToast,
}: ComparisonPaneProps) {
  const [mode, setMode] = useState<CompareSubMode>(() =>
    initialCompareStudyB ? 'compare' : 'table',
  );
  const [searchQuery, setSearchQuery] = useState('');
  const [healthFilter, setHealthFilter] = useState<'all' | 'pass' | 'warn' | 'fail'>('all');
  const [showFailedAttempts, setShowFailedAttempts] = useState(false);
  const [sortCol, setSortCol] = useState<string>('');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');

  const [selectedRunIds, setSelectedRunIds] = useState<string[]>([]);
  const lastRunAnchorRef = useRef<string | null>(null);
  const [runDiffOpen, setRunDiffOpen] = useState(false);
  const [runDiffData, setRunDiffData] = useState<RunDiffResult | null>(null);
  const [runDiffLoading, setRunDiffLoading] = useState(false);
  const [runDiffError, setRunDiffError] = useState<string | null>(null);
  const [pinningRuns, setPinningRuns] = useState(false);

  const axes = useMemo(() => deriveStudyAxes(studyDetail), [studyDetail]);
  const otherStudies = useMemo(
    () => studies.filter((s) => s.study_id !== studyDetail.study_id),
    [studies, studyDetail.study_id],
  );

  const [intersectionKind, setIntersectionKind] = useState<IntersectionKind>(() =>
    initialCompareStudyB || (axes.length === 0 && otherStudies.length > 0) ? 'studies' : 'slice',
  );
  const [sliceAxisKey, setSliceAxisKey] = useState<string>(axes[0]?.key ?? '');
  const [sliceValA, setSliceValA] = useState<string>('');
  const [sliceValB, setSliceValB] = useState<string>('');
  const [studyBId, setStudyBId] = useState<string>(
    () => initialCompareStudyB?.studyId ?? otherStudies[0]?.study_id ?? '',
  );

  const [compareResult, setCompareResult] = useState<StudyComparisonResult | null>(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const compareSeqRef = useRef(0);
  const runDiffSeqRef = useRef(0);
  const prevStudyIdRef = useRef(studyDetail.study_id);
  const consumedCompareSeqRef = useRef<number | null>(null);
  const onConsumeCompareStudyBRef = useRef(onConsumeCompareStudyB);
  onConsumeCompareStudyBRef.current = onConsumeCompareStudyB;

  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  const canCompare = studyDetail.runs.length >= 2 || otherStudies.length > 0;
  const showTableFilters = studyDetail.runs.length > 5;

  useEffect(() => {
    if (prevStudyIdRef.current === studyDetail.study_id) return;
    prevStudyIdRef.current = studyDetail.study_id;
    compareSeqRef.current += 1;
    runDiffSeqRef.current += 1;
    const firstAx = axes[0] ?? null;
    setSliceAxisKey(firstAx?.key ?? '');
    if (firstAx && firstAx.values.length >= 2) {
      setIntersectionKind('slice');
      setSliceValA(axisValueKey(firstAx.values[0]));
      setSliceValB(axisValueKey(firstAx.values[firstAx.values.length - 1]));
    } else {
      setSliceValA('');
      setSliceValB('');
      if (otherStudies.length > 0) {
        setIntersectionKind('studies');
      }
    }
    setStudyBId(otherStudies[0]?.study_id ?? '');
    setShowFailedAttempts(false);
    setSearchQuery('');
    setHealthFilter('all');
    setSelectedRunIds([]);
    setRunDiffOpen(false);
    setRunDiffData(null);
    setRunDiffError(null);
    setCompareResult(null);
    setCompareError(null);
    if (!initialCompareStudyB && studyDetail.runs.length < 2 && otherStudies.length === 0) {
      setMode('table');
    }
  }, [studyDetail.study_id, studyDetail.runs.length, axes, otherStudies, initialCompareStudyB]);

  useEffect(() => {
    if (!initialCompareStudyB) return;
    if (consumedCompareSeqRef.current === initialCompareStudyB.seq) return;
    if (!otherStudies.some((s) => s.study_id === initialCompareStudyB.studyId)) return;
    consumedCompareSeqRef.current = initialCompareStudyB.seq;
    compareSeqRef.current += 1;
    setCompareResult(null);
    setCompareError(null);
    setIntersectionKind('studies');
    setStudyBId(initialCompareStudyB.studyId);
    setMode('compare');
    onConsumeCompareStudyBRef.current?.();
  }, [initialCompareStudyB, otherStudies]);

  useEffect(() => {
    if (otherStudies.length === 0) {
      if (studyBId !== '') setStudyBId('');
      if (intersectionKind === 'studies' && axes.length > 0) {
        setIntersectionKind('slice');
      }
      return;
    }
    if (!studyBId || !otherStudies.some((s) => s.study_id === studyBId)) {
      setStudyBId(otherStudies[0].study_id);
    }
    if (axes.length === 0 && intersectionKind === 'slice') {
      setIntersectionKind('studies');
    }
  }, [otherStudies, studyBId, axes.length, intersectionKind]);

  const activeSliceAxis = axes.find((a) => a.key === sliceAxisKey) ?? axes[0] ?? null;

  useEffect(() => {
    if (!activeSliceAxis || activeSliceAxis.values.length < 2) return;
    const keys = activeSliceAxis.values.map((v) => axisValueKey(v));
    if (!keys.includes(sliceValA)) {
      setSliceValA(keys[0]);
    }
    if (!keys.includes(sliceValB) || sliceValB === sliceValA) {
      setSliceValB(keys[keys.length - 1]);
    }
  }, [activeSliceAxis, sliceValA, sliceValB]);

  const runCompare = useCallback(async () => {
    const seq = ++compareSeqRef.current;
    setCompareLoading(true);
    setCompareError(null);
    setCompareResult(null);
    try {
      if (intersectionKind === 'slice') {
        if (!activeSliceAxis) {
          if (seq === compareSeqRef.current) {
            setCompareError('Select a varying axis to compare two slices.');
          }
          return;
        }
        const valA = activeSliceAxis.values.find((v) => axisValueKey(v) === sliceValA);
        const valB = activeSliceAxis.values.find((v) => axisValueKey(v) === sliceValB);
        if (valA === undefined || valB === undefined) {
          if (seq === compareSeqRef.current) {
            setCompareError('Pick two distinct values on the selected axis.');
          }
          return;
        }
        const res = await transport.call<StudyComparisonResult>('studies.compare', {
          mode: 'slice',
          study_id: studyDetail.study_id,
          axis: activeSliceAxis.key,
          value_a: valA,
          value_b: valB,
        });
        if (seq !== compareSeqRef.current) return;
        setCompareResult(res);
      } else {
        if (!studyBId) {
          if (seq === compareSeqRef.current) {
            setCompareError('Select another study to compare against.');
          }
          return;
        }
        const res = await transport.call<StudyComparisonResult>('studies.compare', {
          mode: 'studies',
          study_a_id: studyDetail.study_id,
          study_b_id: studyBId,
        });
        if (seq !== compareSeqRef.current) return;
        setCompareResult(res);
      }
    } catch (err) {
      if (seq !== compareSeqRef.current) return;
      setCompareError(
        sanitizeDisplayText(err instanceof Error ? err.message : 'Comparison failed'),
      );
      setCompareResult(null);
    } finally {
      if (seq === compareSeqRef.current) {
        setCompareLoading(false);
      }
    }
  }, [intersectionKind, activeSliceAxis, sliceValA, sliceValB, studyBId, studyDetail.study_id, transport]);

  useEffect(() => {
    if (mode !== 'compare') return;
    if (intersectionKind === 'slice' && activeSliceAxis && sliceValA && sliceValB && sliceValA !== sliceValB) {
      void runCompare();
    } else if (intersectionKind === 'studies' && studyBId) {
      void runCompare();
    }
    return () => {
      compareSeqRef.current += 1;
    };
  }, [mode, intersectionKind, sliceAxisKey, sliceValA, sliceValB, studyBId, activeSliceAxis, runCompare]);

  const rankedObsColumns = useMemo(() => {
    const changed = studyDetail.changed_columns?.observables ?? [];
    if (changed.length > 0) {
      return rankObservableKeys(changed);
    }
    const keys = new Set<string>();
    for (const r of studyDetail.runs ?? []) {
      for (const k of Object.keys(r.observables ?? {})) keys.add(k);
    }
    return rankObservableKeys(Array.from(keys));
  }, [studyDetail]);

  const diffColumnDecimals = useMemo(() => {
    const phys = new Map<string, number>();
    const num = new Map<string, number>();
    const obs = new Map<string, number>();
    const runs = studyDetail.runs ?? [];
    for (const k of studyDetail.changed_columns?.physical ?? []) {
      phys.set(k, inferUniformDecimals(runs.map((r) => r.params[k]), 4));
    }
    for (const k of studyDetail.changed_columns?.numerical ?? []) {
      num.set(k, inferUniformDecimals(runs.map((r) => r.numerical[k]), 4));
    }
    for (const k of rankedObsColumns) {
      obs.set(k, inferUniformDecimals(runs.map((r) => r.observables[k]), 4));
    }
    return { phys, num, obs };
  }, [studyDetail, rankedObsColumns]);

  const showDiffPlotsCol = useMemo(() => {
    const runs = studyDetail.runs ?? [];
    if (runs.length === 0) return false;
    const distinct = new Set(runs.map((r) => r.figures?.length ?? 0));
    return distinct.size > 1;
  }, [studyDetail]);

  const hasPassingRuns = useMemo(
    () =>
      studyDetail.runs.some(
        (r) =>
          !isFailedAttemptRun(r) &&
          ((r.health || '').toLowerCase() === 'pass' ||
            (r.status || '').toLowerCase() === 'success'),
      ),
    [studyDetail.runs],
  );

  const { filteredSortedRuns, collapsedFailedCount } = useMemo(() => {
    const q = showTableFilters ? searchQuery.trim().toLowerCase() : '';
    const effectiveHealthFilter = showTableFilters ? healthFilter : 'all';
    const indexed = studyDetail.runs.map((row, idx) => ({ row, idx }));

    const matchesQueryAndHealth = indexed.filter(({ row, idx }) => {
      const rowStatus = resolveRunRowStatus(row);
      if (effectiveHealthFilter !== 'all' && rowStatus.tone !== effectiveHealthFilter) {
        return false;
      }
      if (!q) return true;
      const display = cleanRunDisplayName(row.name, idx).toLowerCase();
      if (display.includes(q)) return true;
      for (const v of Object.values(row.params)) {
        if (String(v ?? '').toLowerCase().includes(q)) return true;
      }
      for (const v of Object.values(row.numerical)) {
        if (String(v ?? '').toLowerCase().includes(q)) return true;
      }
      return false;
    });

    const canCollapseFailed = hasPassingRuns && effectiveHealthFilter !== 'fail';
    const failedCount = canCollapseFailed
      ? matchesQueryAndHealth.filter(({ row }) => isFailedAttemptRun(row)).length
      : 0;
    const filtered =
      canCollapseFailed && !showFailedAttempts
        ? matchesQueryAndHealth.filter(({ row }) => !isFailedAttemptRun(row))
        : matchesQueryAndHealth;

    if (!sortCol) return { filteredSortedRuns: filtered, collapsedFailedCount: failedCount };

    const getVal = (item: { row: StudyDetail['runs'][number]; idx: number }): number | string => {
      if (sortCol === '__run') return cleanRunDisplayName(item.row.name, item.idx);
      if (sortCol === '__health') return resolveRunRowStatus(item.row).label;
      if (sortCol.startsWith('p:')) {
        const v = item.row.params[sortCol.slice(2)];
        return typeof v === 'number' ? v : String(v ?? '');
      }
      if (sortCol.startsWith('n:')) {
        const v = item.row.numerical[sortCol.slice(2)];
        return typeof v === 'number' ? v : String(v ?? '');
      }
      if (sortCol.startsWith('o:')) {
        const v = item.row.observables[sortCol.slice(2)];
        return typeof v === 'number' ? v : String(v ?? '');
      }
      return item.idx;
    };

    const dir = sortDir === 'asc' ? 1 : -1;
    const sorted = [...filtered].sort((a, b) => {
      const va = getVal(a);
      const vb = getVal(b);
      if (typeof va === 'number' && typeof vb === 'number') {
        return (va - vb) * dir;
      }
      return String(va).localeCompare(String(vb)) * dir;
    });
    return { filteredSortedRuns: sorted, collapsedFailedCount: failedCount };
  }, [studyDetail.runs, showTableFilters, searchQuery, healthFilter, hasPassingRuns, showFailedAttempts, sortCol, sortDir]);

  const toggleSort = (col: string) => {
    if (sortCol === col) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortCol(col);
      setSortDir('asc');
    }
  };

  const compareObsKeys = useMemo(() => {
    if (!compareResult) return [];
    const matchedRows = Array.isArray(compareResult.matched) ? compareResult.matched : [];
    const raw = Array.from(
      new Set(matchedRows.flatMap((r) => Object.keys(r.observable_deltas ?? {}))),
    );
    return rankObservableKeys(raw);
  }, [compareResult]);

  const selectedRunEntries = useMemo(() => {
    if (selectedRunIds.length === 0) return [];
    const byId = new Map(filteredSortedRuns.map((item) => [item.row.run_id, item]));
    const fallbackById = new Map(studyDetail.runs.map((row, idx) => [row.run_id, { row, idx }]));
    return selectedRunIds
      .map((id) => byId.get(id) ?? fallbackById.get(id))
      .filter((x): x is { row: StudyRunRow; idx: number } => Boolean(x));
  }, [selectedRunIds, filteredSortedRuns, studyDetail.runs]);

  const selectedRunIdSet = useMemo(() => new Set(selectedRunIds), [selectedRunIds]);

  const allVisibleSelected =
    filteredSortedRuns.length > 0 &&
    filteredSortedRuns.every(({ row }) => selectedRunIdSet.has(row.run_id));
  const someVisibleSelected =
    !allVisibleSelected && filteredSortedRuns.some(({ row }) => selectedRunIdSet.has(row.run_id));

  const toggleRunRowSelection = useCallback(
    (runId: string, shiftKey = false) => {
      setSelectedRunIds((prev) => {
        if (shiftKey && lastRunAnchorRef.current) {
          const anchorIdx = filteredSortedRuns.findIndex(
            (item) => item.row.run_id === lastRunAnchorRef.current,
          );
          const targetIdx = filteredSortedRuns.findIndex((item) => item.row.run_id === runId);
          if (anchorIdx >= 0 && targetIdx >= 0) {
            const [lo, hi] =
              anchorIdx <= targetIdx ? [anchorIdx, targetIdx] : [targetIdx, anchorIdx];
            const rangeIds = filteredSortedRuns.slice(lo, hi + 1).map((i) => i.row.run_id);
            return Array.from(new Set([...prev, ...rangeIds]));
          }
        }
        lastRunAnchorRef.current = runId;
        return prev.includes(runId) ? prev.filter((id) => id !== runId) : [...prev, runId];
      });
    },
    [filteredSortedRuns],
  );

  const toggleSelectAllVisible = useCallback(() => {
    if (allVisibleSelected) {
      const visibleSet = new Set(filteredSortedRuns.map((i) => i.row.run_id));
      setSelectedRunIds((prev) => prev.filter((id) => !visibleSet.has(id)));
    } else {
      setSelectedRunIds((prev) =>
        Array.from(new Set([...prev, ...filteredSortedRuns.map((i) => i.row.run_id)])),
      );
    }
  }, [allVisibleSelected, filteredSortedRuns]);

  const linkedClaimsForSelectedRuns = useMemo(() => {
    const out: string[] = [];
    const seen = new Set<string>();
    for (const { row } of selectedRunEntries) {
      for (const cid of row.claim_ids ?? []) {
        if (cid && !seen.has(cid)) {
          seen.add(cid);
          out.push(cid);
        }
      }
    }
    return out;
  }, [selectedRunEntries]);

  const buildSelectedRunsTableText = useCallback(
    (format: 'markdown' | 'csv') => {
      const physCols = studyDetail.changed_columns.physical;
      const numCols = studyDetail.changed_columns.numerical;
      const headers = [
        'Run',
        'Health',
        ...physCols.map((k) => stripLatexToAccessibleText(humanizePhysicsKey(k, paramLabels)) || k),
        ...numCols.map((k) => stripLatexToAccessibleText(humanizePhysicsKey(`num.${k}`, paramLabels)) || k),
        ...rankedObsColumns.map((k) => stripLatexToAccessibleText(humanizePhysicsKey(k, obsLabels)) || k),
      ];
      const rows = selectedRunEntries.map(({ row, idx }) => {
        const st = resolveRunRowStatus(row);
        return [
          stripLatexToAccessibleText(cleanRunDisplayName(row.name, idx)),
          st.label,
          ...physCols.map((k) => humanizeRegimeValue(row.params[k])),
          ...numCols.map((k) => humanizeRegimeValue(row.numerical[k])),
          ...rankedObsColumns.map((k) => formatNumber(row.observables[k])),
        ];
      });
      if (format === 'csv') {
        const esc = (cell: string) =>
          /[",\n]/.test(cell) ? `"${cell.replace(/"/g, '""')}"` : cell;
        return [headers.map(esc).join(','), ...rows.map((r) => r.map(esc).join(','))].join('\n');
      }
      const escMd = (cell: string) => cell.replace(/\|/g, '\\|');
      return [
        `| ${headers.map(escMd).join(' | ')} |`,
        `| ${headers.map(() => '---').join(' | ')} |`,
        ...rows.map((r) => `| ${r.map(escMd).join(' | ')} |`),
      ].join('\n');
    },
    [selectedRunEntries, studyDetail.changed_columns, rankedObsColumns, paramLabels, obsLabels],
  );

  const handleQuoteSelectedRuns = useCallback(() => {
    if (selectedRunEntries.length === 0) return;
    const studyTitle = stripLatexToAccessibleText(cleanStudyTitle(studyDetail));
    const mdTable = buildSelectedRunsTableText('markdown');
    const text = `Selected runs (${selectedRunEntries.length}) from study "${studyTitle}":\n\n${mdTable}`;
    if (onDeliverQuote) {
      onDeliverQuote(
        text,
        `${selectedRunEntries.length} ${selectedRunEntries.length === 1 ? 'run' : 'runs'}`,
      );
      return;
    }
    void transport.copyText(text);
  }, [selectedRunEntries, studyDetail, buildSelectedRunsTableText, onDeliverQuote, transport]);

  const handleCopySelectedRuns = useCallback(
    async (format: 'markdown' | 'csv') => {
      if (selectedRunEntries.length === 0) return;
      const ok = await transport.copyText(buildSelectedRunsTableText(format));
      onShowToast?.(
        ok
          ? `Copied ${selectedRunEntries.length} runs as ${format === 'csv' ? 'CSV' : 'Markdown'}`
          : 'Unable to copy selected runs',
        ok ? 'ok' : 'warn',
      );
    },
    [selectedRunEntries.length, buildSelectedRunsTableText, transport, onShowToast],
  );

  const handleCompareSelectedRuns = useCallback(async () => {
    if (selectedRunEntries.length < 2) return;
    const seq = ++runDiffSeqRef.current;
    setRunDiffOpen(true);
    setRunDiffLoading(true);
    setRunDiffError(null);
    setRunDiffData(null);
    try {
      const res = await transport.call<RunDiffResult>('runs.diff', {
        study_id: studyDetail.study_id,
        run_ids: selectedRunEntries.map((e) => e.row.run_id),
      });
      if (seq !== runDiffSeqRef.current) return;
      setRunDiffData(res);
    } catch (err) {
      if (seq !== runDiffSeqRef.current) return;
      setRunDiffError(sanitizeDisplayText(err instanceof Error ? err.message : 'Unable to diff runs'));
      setRunDiffData(null);
    } finally {
      if (seq === runDiffSeqRef.current) {
        setRunDiffLoading(false);
      }
    }
  }, [selectedRunEntries, studyDetail.study_id, transport]);

  const handlePinSelectedRuns = useCallback(async () => {
    if (selectedRunEntries.length === 0 || pinningRuns) return;
    const nextPinned = selectedRunEntries.some((e) => !e.row.pinned);
    const ids = selectedRunEntries.map((e) => e.row.run_id);
    setPinningRuns(true);
    try {
      await transport.call('runs.set_pinned', { run_ids: ids, pinned: nextPinned });
      await onRefreshStudy?.();
      onShowToast?.(
        `${nextPinned ? 'Pinned' : 'Unpinned'} ${ids.length} ${ids.length === 1 ? 'run' : 'runs'}`,
        'ok',
      );
    } catch (err) {
      onShowToast?.(err instanceof Error ? err.message : 'Unable to update run pins', 'warn');
    } finally {
      setPinningRuns(false);
    }
  }, [selectedRunEntries, pinningRuns, transport, onRefreshStudy, onShowToast]);

  const effectiveMode: CompareSubMode = canCompare ? mode : 'table';

  return (
    <div className="wb-diff-pane">
      {(canCompare || showTableFilters) && (
        <div className="wb-pane-toolbar">
          {canCompare && (
            <div className="wb-segmented" role="group" aria-label="Runs view mode">
              <button
                type="button"
                className={`wb-segmented-btn ${effectiveMode === 'table' ? 'is-active' : ''}`}
                aria-pressed={effectiveMode === 'table'}
                onClick={() => setMode('table')}
              >
                Run Table
              </button>
              <button
                type="button"
                className={`wb-segmented-btn ${effectiveMode === 'compare' ? 'is-active' : ''}`}
                aria-pressed={effectiveMode === 'compare'}
                onClick={() => setMode('compare')}
              >
                Compare
              </button>
            </div>
          )}

          {effectiveMode === 'table' && showTableFilters && (
            <div className="wb-table-filters">
              <input
                type="search"
                className="wb-input wb-input-search"
                aria-label="Filter runs"
                placeholder="Filter runs or parameters…"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              <div className="wb-chip-row" role="group" aria-label="Filter by health">
                {(
                  [
                    ['all', 'All'],
                    ['pass', 'Converged'],
                    ['warn', 'Warning'],
                    ['fail', 'Failed'],
                  ] as const
                ).map(([hk, hlbl]) => (
                  <button
                    key={hk}
                    type="button"
                    className={`wb-pill ${healthFilter === hk ? 'is-active' : ''}`}
                    aria-pressed={healthFilter === hk}
                    onClick={() => setHealthFilter(hk)}
                  >
                    {hlbl}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {effectiveMode === 'table' ? (
        <div key="runs-table-view" className="wb-compare-view-enter">
          {selectedRunEntries.length > 0 && (
            <div
              className="wb-cm-inline-selbar"
              role="toolbar"
              aria-label="Selected runs actions"
              data-testid="runs-selection-bar"
            >
              <span className="wb-cm-rail-sel-count wb-num">
                {selectedRunEntries.length} {selectedRunEntries.length === 1 ? 'run' : 'runs'} selected
              </span>
              <div className="wb-cm-inline-selbar-actions">
                <button
                  type="button"
                  className="wb-btn wb-btn-subtle wb-btn-sm"
                  data-testid="runs-sel-quote-btn"
                  onClick={handleQuoteSelectedRuns}
                >
                  Quote
                </button>
                {selectedRunEntries.length >= 2 && (
                  <button
                    type="button"
                    className={`wb-btn wb-btn-sm ${runDiffOpen ? 'wb-btn-accent' : 'wb-btn-subtle'}`}
                    data-testid="runs-sel-compare-btn"
                    onClick={() => {
                      if (runDiffOpen) {
                        setRunDiffOpen(false);
                      } else {
                        void handleCompareSelectedRuns();
                      }
                    }}
                  >
                    {runDiffOpen ? 'Back to table' : `Compare (${selectedRunEntries.length})`}
                  </button>
                )}
                <button
                  type="button"
                  className="wb-btn wb-btn-subtle wb-btn-sm"
                  disabled={pinningRuns}
                  data-testid="runs-sel-pin-btn"
                  title="Pinned runs are protected from safe cleanup"
                  onClick={() => void handlePinSelectedRuns()}
                >
                  {selectedRunEntries.some((e) => !e.row.pinned) ? 'Pin' : 'Unpin'}
                </button>
                <button
                  type="button"
                  className="wb-btn wb-btn-subtle wb-btn-sm"
                  onClick={() => void handleCopySelectedRuns('csv')}
                >
                  Copy CSV
                </button>
                <button
                  type="button"
                  className="wb-btn wb-btn-subtle wb-btn-sm"
                  onClick={() => void handleCopySelectedRuns('markdown')}
                >
                  Copy MD
                </button>
                {linkedClaimsForSelectedRuns.length > 0 && transport.openView && (
                  <button
                    type="button"
                    className="wb-btn wb-btn-subtle wb-btn-sm"
                    onClick={() =>
                      void transport.openView?.('knowledge', {
                        focusId: linkedClaimsForSelectedRuns[0],
                      })
                    }
                  >
                    Linked claims ({linkedClaimsForSelectedRuns.length})
                  </button>
                )}
                <button
                  type="button"
                  className="wb-btn wb-btn-subtle wb-btn-sm"
                  onClick={() => {
                    setSelectedRunIds([]);
                    setRunDiffOpen(false);
                    setRunDiffData(null);
                  }}
                >
                  Clear
                </button>
              </div>
            </div>
          )}

          {runDiffOpen ? (
            <section
              className="wb-run-diff-panel"
              aria-label="Selected runs comparison"
              data-testid="runs-diff-panel"
            >
              {runDiffError && (
                <div className="wb-overlap-warning" role="alert">
                  {runDiffError}
                </div>
              )}
              {runDiffLoading && !runDiffData && (
                <div className="wb-empty wb-empty-compact">
                  <p className="wb-muted">Comparing selected runs…</p>
                </div>
              )}
              {runDiffData && (() => {
                const dParamLabels = runDiffData.parameter_labels ?? paramLabels;
                const dObsLabels = runDiffData.observable_labels ?? obsLabels;
                const isPair = runDiffData.runs.length === 2;
                const constEntries = [
                  ...Object.entries(runDiffData.constant_physical ?? {}),
                  ...Object.entries(runDiffData.constant_numerical ?? {}).map(
                    ([k, v]) => [`num.${k}`, v] as [string, unknown],
                  ),
                ];
                return (
                  <>
                    {constEntries.length > 0 && (
                      <div className="wb-run-diff-const">
                        <span className="wb-const-label">Shared</span>
                        <div className="wb-const-chips">
                          {constEntries.slice(0, 8).map(([k, v]) => (
                            <span key={k} className="wb-const-chip wb-num">
                              <MathText text={humanizePhysicsKey(k, dParamLabels)} inlineOnly />
                              <span className="wb-const-eq">=</span>
                              <span>{humanizeRegimeValue(v)}</span>
                            </span>
                          ))}
                          {constEntries.length > 8 && (
                            <span className="wb-muted wb-num">+{constEntries.length - 8} more</span>
                          )}
                        </div>
                      </div>
                    )}
                    <div
                      className="wb-diff-scroll"
                      tabIndex={0}
                      role="region"
                      aria-label="Side-by-side run differences"
                    >
                      <table className="wb-diff-table wb-run-diff-table">
                        <thead>
                          <tr>
                            <th scope="col">Field</th>
                            {runDiffData.runs.map((r, rIdx) => (
                              <th key={r.run_id} scope="col" className="wb-th-num">
                                <button
                                  type="button"
                                  className="wb-th-sort-btn"
                                  onClick={() => onSelectRunId?.(r.run_id)}
                                >
                                  <MathText text={cleanRunDisplayName(r.name, rIdx)} inlineOnly />
                                </button>
                              </th>
                            ))}
                            {isPair && (
                              <th scope="col" className="wb-th-num wb-th-obs">
                                Δ (B − A)
                              </th>
                            )}
                          </tr>
                        </thead>
                        <tbody>
                          <tr>
                            <td className="wb-td-run">Health</td>
                            {runDiffData.runs.map((r) => {
                              const st = resolveRunRowStatus(r);
                              return (
                                <td key={r.run_id} className="wb-td-num">
                                  <span className={`wb-td-health wb-td-health-${st.tone}`}>
                                    <span
                                      className={`wb-dot wb-dot-health-${st.tone}`}
                                      aria-hidden="true"
                                    />
                                    <span>{st.label}</span>
                                  </span>
                                </td>
                              );
                            })}
                            {isPair && <td className="wb-td-num wb-muted">—</td>}
                          </tr>
                          {runDiffData.unique_logic_hashes.length > 1 && (
                            <tr>
                              <td className="wb-td-run">Solver hash</td>
                              {runDiffData.runs.map((r) => (
                                <td key={r.run_id} className="wb-td-num wb-num">
                                  {r.logic_hash ? r.logic_hash.slice(0, 10) : '—'}
                                </td>
                              ))}
                              {isPair && <td className="wb-td-num wb-health-text-warn">Differs</td>}
                            </tr>
                          )}
                          {runDiffData.diff_physical_keys.map((k) => (
                            <tr key={`dp:${k}`}>
                              <td className="wb-td-run">
                                <MathText text={humanizePhysicsKey(k, dParamLabels)} inlineOnly />
                              </td>
                              {runDiffData.runs.map((r) => (
                                <td key={r.run_id} className="wb-td-num wb-num">
                                  {humanizeRegimeValue(r.params[k])}
                                </td>
                              ))}
                              {isPair && <td className="wb-td-num wb-muted">—</td>}
                            </tr>
                          ))}
                          {runDiffData.diff_numerical_keys.map((k) => (
                            <tr key={`dn:${k}`}>
                              <td className="wb-td-run">
                                <MathText
                                  text={humanizePhysicsKey(`num.${k}`, dParamLabels)}
                                  inlineOnly
                                />
                              </td>
                              {runDiffData.runs.map((r) => (
                                <td key={r.run_id} className="wb-td-num wb-num">
                                  {humanizeRegimeValue(r.numerical[k])}
                                </td>
                              ))}
                              {isPair && <td className="wb-td-num wb-muted">—</td>}
                            </tr>
                          ))}
                          {runDiffData.observable_keys.map((ok) => {
                            const delta = isPair ? runDiffData.observable_deltas?.[ok] : undefined;
                            const dVal =
                              typeof delta?.delta === 'number' && Number.isFinite(delta.delta)
                                ? delta.delta
                                : null;
                            const relPct =
                              typeof delta?.rel_diff === 'number' && Number.isFinite(delta.rel_diff)
                                ? Math.abs(delta.rel_diff) < 1e-4
                                  ? delta.rel_diff.toExponential(1)
                                  : `${(delta.rel_diff * 100).toFixed(2)}%`
                                : null;
                            return (
                              <tr key={`do:${ok}`}>
                                <td className="wb-td-run wb-td-obs">
                                  <MathText text={humanizePhysicsKey(ok, dObsLabels)} inlineOnly />
                                </td>
                                {runDiffData.runs.map((r) => (
                                  <td key={r.run_id} className="wb-td-num wb-td-obs wb-num">
                                    {formatNumber(r.observables[ok])}
                                  </td>
                                ))}
                                {isPair && (
                                  <td className="wb-td-num wb-td-obs wb-num">
                                    {dVal !== null ? (
                                      <span className="wb-compare-delta">
                                        {dVal >= 0 ? '+' : ''}
                                        {formatNumber(dVal)}
                                        {relPct ? ` (${relPct})` : ''}
                                      </span>
                                    ) : (
                                      '—'
                                    )}
                                  </td>
                                )}
                              </tr>
                            );
                          })}
                          {runDiffData.runs.some((r) => (r.health_checks?.length ?? 0) > 0) && (
                            <tr>
                              <td className="wb-td-run">Checks</td>
                              {runDiffData.runs.map((r) => {
                                const chks = r.health_checks ?? [];
                                const passed = chks.filter(
                                  (c) => (c.status || '').toLowerCase() === 'pass',
                                ).length;
                                return (
                                  <td key={r.run_id} className="wb-td-num wb-num">
                                    {chks.length > 0
                                      ? `${passed}/${chks.length} ${healthLabel(r.health)}`
                                      : '—'}
                                  </td>
                                );
                              })}
                              {isPair && <td className="wb-td-num wb-muted">—</td>}
                            </tr>
                          )}
                        </tbody>
                      </table>
                    </div>
                  </>
                );
              })()}
            </section>
          ) : (
            <div
              className="wb-diff-scroll"
              tabIndex={0}
              role="region"
              aria-label="Changed-only run comparison"
            >
              <table className="wb-diff-table">
                <thead>
                  <tr>
                    <th scope="col" className="wb-th-check">
                      <input
                        type="checkbox"
                        className="wb-cm-row-check"
                        aria-label="Select all visible runs"
                        checked={allVisibleSelected}
                        ref={(el) => {
                          if (el) el.indeterminate = someVisibleSelected;
                        }}
                        onChange={toggleSelectAllVisible}
                      />
                    </th>
                    <th scope="col">
                      <button
                        type="button"
                        className="wb-th-sort-btn"
                        onClick={() => toggleSort('__run')}
                      >
                        Run {sortCol === '__run' ? (sortDir === 'asc' ? '↑' : '↓') : ''}
                      </button>
                    </th>
                  <th scope="col">
                    <button
                      type="button"
                      className="wb-th-sort-btn"
                      onClick={() => toggleSort('__health')}
                    >
                      Health {sortCol === '__health' ? (sortDir === 'asc' ? '↑' : '↓') : ''}
                    </button>
                  </th>
                  {studyDetail.changed_columns.physical.map((k) => {
                    const lbl = humanizePhysicsKey(k, paramLabels);
                    return (
                      <th key={`p:${k}`} scope="col" className="wb-th-num">
                        <button
                          type="button"
                          className="wb-th-sort-btn wb-th-sort-num"
                          aria-label={`Sort by ${stripLatexToAccessibleText(lbl) || k}`}
                          onClick={() => toggleSort(`p:${k}`)}
                        >
                          <MathText text={lbl} inlineOnly />
                          {sortCol === `p:${k}` ? (sortDir === 'asc' ? ' ↑' : ' ↓') : ''}
                        </button>
                      </th>
                    );
                  })}
                  {studyDetail.changed_columns.numerical.map((k) => {
                    const lbl = humanizePhysicsKey(`num.${k}`, paramLabels);
                    return (
                      <th key={`n:${k}`} scope="col" className="wb-th-num">
                        <button
                          type="button"
                          className="wb-th-sort-btn wb-th-sort-num"
                          aria-label={`Sort by ${stripLatexToAccessibleText(lbl) || k}`}
                          onClick={() => toggleSort(`n:${k}`)}
                        >
                          <MathText text={lbl} inlineOnly />
                          {sortCol === `n:${k}` ? (sortDir === 'asc' ? ' ↑' : ' ↓') : ''}
                        </button>
                      </th>
                    );
                  })}
                  {rankedObsColumns.map((k) => {
                    const lbl = humanizePhysicsKey(k, obsLabels);
                    return (
                      <th key={`o:${k}`} scope="col" className="wb-th-num wb-th-obs">
                        <button
                          type="button"
                          className="wb-th-sort-btn wb-th-sort-num"
                          aria-label={`Sort by ${stripLatexToAccessibleText(lbl) || k}`}
                          onClick={() => toggleSort(`o:${k}`)}
                        >
                          <MathText text={lbl} inlineOnly />
                          {sortCol === `o:${k}` ? (sortDir === 'asc' ? ' ↑' : ' ↓') : ''}
                        </button>
                      </th>
                    );
                  })}
                  {showDiffPlotsCol && (
                    <th scope="col" className="wb-th-num">
                      Figures
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {filteredSortedRuns.map(({ row, idx }) => {
                  const rowStatus = resolveRunRowStatus(row);
                  const isRowChecked = selectedRunIdSet.has(row.run_id);
                  return (
                    <tr
                      key={row.run_id}
                      className={`${onSelectRunId ? 'wb-tr-clickable' : ''} ${
                        isRowChecked ? 'is-multi-checked' : ''
                      }`.trim()}
                      data-run-id={row.run_id}
                      data-multi-checked={isRowChecked ? 'true' : undefined}
                      onClick={(ev) => {
                        if (ev.metaKey || ev.ctrlKey || ev.shiftKey) {
                          ev.preventDefault();
                          toggleRunRowSelection(row.run_id, ev.shiftKey);
                          return;
                        }
                        lastRunAnchorRef.current = row.run_id;
                        onSelectRunId?.(row.run_id);
                      }}
                    >
                      <td
                        className="wb-td-check"
                        onClick={(ev) => ev.stopPropagation()}
                      >
                        <input
                          type="checkbox"
                          className="wb-cm-row-check"
                          aria-label={`Select ${stripLatexToAccessibleText(cleanRunDisplayName(row.name, idx))}`}
                          checked={isRowChecked}
                          onChange={(ev) =>
                            toggleRunRowSelection(
                              row.run_id,
                              (ev.nativeEvent as MouseEvent | undefined)?.shiftKey ?? false,
                            )
                          }
                        />
                      </td>
                      <td className="wb-td-run">
                        <span className="wb-run-name-cell">
                          <MathText text={cleanRunDisplayName(row.name, idx)} inlineOnly />
                          {row.pinned && (
                            <span
                              className="wb-run-pin-mark"
                              title="Pinned run (protected from cleanup)"
                              aria-label="Pinned"
                            >
                              ★
                            </span>
                          )}
                        </span>
                      </td>
                      <td>
                        <span className={`wb-td-health wb-td-health-${rowStatus.tone}`}>
                          {rowStatus.spinning ? (
                            <span
                              className="wb-live-ring wb-live-ring-sm wb-live-ring-running"
                              aria-hidden="true"
                            />
                          ) : (
                            <span
                              className={`wb-dot wb-dot-health-${rowStatus.tone}`}
                              aria-hidden="true"
                            />
                          )}
                          <span>{rowStatus.label}</span>
                        </span>
                      </td>
                      {studyDetail.changed_columns.physical.map((k) => (
                        <td key={`p:${k}`} className="wb-td-num wb-num">
                          {typeof row.params[k] === 'number'
                            ? formatFixedNumber(row.params[k], diffColumnDecimals.phys.get(k) ?? 3)
                            : humanizeRegimeValue(row.params[k])}
                        </td>
                      ))}
                      {studyDetail.changed_columns.numerical.map((k) => (
                        <td key={`n:${k}`} className="wb-td-num wb-num">
                          {typeof row.numerical[k] === 'number'
                            ? formatFixedNumber(row.numerical[k], diffColumnDecimals.num.get(k) ?? 0)
                            : humanizeRegimeValue(row.numerical[k])}
                        </td>
                      ))}
                      {rankedObsColumns.map((k) => (
                        <td key={`o:${k}`} className="wb-td-num wb-td-obs wb-num">
                          {typeof row.observables[k] === 'number'
                            ? formatFixedNumber(row.observables[k], diffColumnDecimals.obs.get(k) ?? 4)
                            : humanizeRegimeValue(row.observables[k])}
                        </td>
                      ))}
                      {showDiffPlotsCol && (
                        <td className="wb-td-num wb-num">
                          {row.figures && row.figures.length > 0 ? String(row.figures.length) : '—'}
                        </td>
                      )}
                    </tr>
                  );
                })}
                </tbody>
              </table>
            </div>
          )}
          {!runDiffOpen && collapsedFailedCount > 0 && (
            <div className="wb-failed-toggle-bar">
              <button
                type="button"
                className="wb-btn wb-btn-subtle wb-btn-sm"
                aria-expanded={showFailedAttempts}
                onClick={() => setShowFailedAttempts((v) => !v)}
              >
                {showFailedAttempts
                  ? `Hide ${collapsedFailedCount} failed ${collapsedFailedCount === 1 ? 'attempt' : 'attempts'}`
                  : `Show ${collapsedFailedCount} failed ${collapsedFailedCount === 1 ? 'attempt' : 'attempts'}`}
              </button>
            </div>
          )}
        </div>
      ) : (
        <div key="runs-compare-view" className="wb-compare-panel wb-compare-view-enter">
          <div className="wb-compare-controls">
            <div className="wb-chip-row" role="group" aria-label="Intersection compare mode">
              {axes.length > 0 && (
                <button
                  type="button"
                  className={`wb-pill ${intersectionKind === 'slice' ? 'is-active' : ''}`}
                  aria-pressed={intersectionKind === 'slice'}
                  onClick={() => {
                    if (intersectionKind !== 'slice') {
                      compareSeqRef.current += 1;
                      setCompareResult(null);
                      setCompareError(null);
                      setIntersectionKind('slice');
                    }
                  }}
                >
                  Slice vs. Slice
                </button>
              )}
              <button
                type="button"
                className={`wb-pill ${intersectionKind === 'studies' ? 'is-active' : ''}`}
                aria-pressed={intersectionKind === 'studies'}
                disabled={otherStudies.length === 0}
                onClick={() => {
                  if (intersectionKind !== 'studies') {
                    compareSeqRef.current += 1;
                    setCompareResult(null);
                    setCompareError(null);
                    setIntersectionKind('studies');
                  }
                }}
              >
                Study vs. Study
              </button>
            </div>

            {intersectionKind === 'slice' ? (
              axes.length === 0 ? (
                <span className="wb-muted">No varying axes to slice inside this study.</span>
              ) : (
                <div className="wb-compare-selectors">
                  <label className="wb-inline-select">
                    <span className="wb-inline-select-lbl">Axis</span>
                    <select
                      className="wb-select"
                      aria-label="Slice comparison axis"
                      value={activeSliceAxis?.key ?? ''}
                      onChange={(e) => setSliceAxisKey(e.target.value)}
                    >
                      {axes.map((ax) => (
                        <option key={ax.key} value={ax.key}>
                          {stripLatexToAccessibleText(ax.label) || ax.clean_key}
                        </option>
                      ))}
                    </select>
                  </label>

                  {activeSliceAxis && (
                    <>
                      <label className="wb-inline-select">
                        <span className="wb-inline-select-lbl">A</span>
                        <select
                          className="wb-select"
                          aria-label="Slice value A"
                          value={sliceValA}
                          onChange={(e) => setSliceValA(e.target.value)}
                        >
                          {activeSliceAxis.values.map((v) => {
                            const k = axisValueKey(v);
                            return (
                              <option key={k} value={k}>
                                {humanizeRegimeValue(v)}
                              </option>
                            );
                          })}
                        </select>
                      </label>

                      <label className="wb-inline-select">
                        <span className="wb-inline-select-lbl">B</span>
                        <select
                          className="wb-select"
                          aria-label="Slice value B"
                          value={sliceValB}
                          onChange={(e) => setSliceValB(e.target.value)}
                        >
                          {activeSliceAxis.values.map((v) => {
                            const k = axisValueKey(v);
                            return (
                              <option key={k} value={k}>
                                {humanizeRegimeValue(v)}
                              </option>
                            );
                          })}
                        </select>
                      </label>
                    </>
                  )}
                </div>
              )
            ) : (
              <label className="wb-inline-select">
                <span className="wb-inline-select-lbl">Compare with</span>
                <select
                  className="wb-select"
                  aria-label="Study to compare against"
                  value={studyBId}
                  onChange={(e) => {
                    const nextId = e.target.value;
                    if (nextId !== studyBId) {
                      compareSeqRef.current += 1;
                      setCompareResult(null);
                      setCompareError(null);
                      setStudyBId(nextId);
                    }
                  }}
                >
                  {otherStudies.map((st) => (
                    <option key={st.study_id} value={st.study_id}>
                      {stripLatexToAccessibleText(cleanStudyTitle(st))}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>

          {compareError && (
            <div className="wb-overlap-warning" role="alert">
              {compareError}
            </div>
          )}

          {compareLoading && !compareResult && (
            <div className="wb-empty wb-empty-compact">
              <p className="wb-muted">Matching shared parameter coordinates…</p>
            </div>
          )}

          {compareResult && (() => {
            const matchedRows = Array.isArray(compareResult.matched) ? compareResult.matched : [];
            const onlyACount = Array.isArray(compareResult.only_in_a) ? compareResult.only_in_a.length : 0;
            const onlyBCount = Array.isArray(compareResult.only_in_b) ? compareResult.only_in_b.length : 0;
            const hasNumDiff = matchedRows.some(
              (r) => r.numerical_diff && Object.keys(r.numerical_diff).length > 0,
            );
            return (
              <>
                <div className="wb-compare-summary wb-num">
                  <span className="wb-cm-compare-stat">
                    <strong>{matchedRows.length}</strong>{' '}
                    matched {matchedRows.length === 1 ? 'coordinate' : 'coordinates'}
                  </span>
                  <span className="wb-cm-eyebrow-sep" aria-hidden="true">·</span>
                  <span className="wb-cm-compare-stat">
                    {onlyACount} only in <MathText text={compareResult.label_a} inlineOnly />
                  </span>
                  <span className="wb-cm-eyebrow-sep" aria-hidden="true">·</span>
                  <span className="wb-cm-compare-stat">
                    {onlyBCount} only in <MathText text={compareResult.label_b} inlineOnly />
                  </span>
                </div>

                {(compareResult.ambiguous ?? []).map((bucket, i) => (
                  <p role="status" key={i}>Ambiguous coordinate {JSON.stringify(bucket.physical_point)}.
                    {' '}A: {bucket.run_a_ids.join(', ')}; B: {bucket.run_b_ids.join(', ')}.
                    {' '}Specify numerical match keys to disambiguate.
                  </p>
                ))}
                {matchedRows.length === 0 ? (
                  <div className="wb-empty wb-empty-compact">
                    <p className="wb-empty-title">No unambiguous shared coordinates matched</p>
                    <p className="wb-empty-sub">
                      Controlled comparison requires one run on each side at the selected coordinates. Duplicate coordinates remain ambiguous.
                    </p>
                  </div>
                ) : (
                  <div
                    className="wb-diff-scroll"
                    tabIndex={0}
                    role="region"
                    aria-label="Controlled intersection comparison"
                  >
                    <table className="wb-diff-table wb-compare-table">
                      <thead>
                        <tr>
                          {compareResult.match_keys.map((mk) => (
                            <th key={`mk:${mk}`} scope="col" className="wb-th-num">
                              <MathText
                                text={humanizePhysicsKey(
                                  mk,
                                  compareResult.match_key_labels ?? paramLabels,
                                )}
                                inlineOnly
                              />
                            </th>
                          ))}
                          {hasNumDiff && (
                            <th scope="col">Numerical diff</th>
                          )}
                          {compareObsKeys.map((ok) => {
                            const oLbl = humanizePhysicsKey(
                              ok,
                              compareResult.observable_labels ?? obsLabels,
                            );
                            return (
                              <th key={`obs:${ok}`} scope="col" className="wb-th-num wb-th-obs">
                                <MathText text={oLbl} inlineOnly /> (A → B, Δ, rel)
                              </th>
                            );
                          })}
                        </tr>
                      </thead>
                      <tbody>
                        {matchedRows.map((r, rIdx) => (
                          <tr
                            key={`${r.run_a_id}:${r.run_b_id}:${rIdx}`}
                            className={
                              onSelectRunId && (r.run_a_id || r.run_b_id)
                                ? 'wb-tr-clickable'
                                : undefined
                            }
                            onClick={() => {
                              const rid = r.run_b_id || r.run_a_id;
                              if (rid && onSelectRunId) onSelectRunId(rid);
                            }}
                          >
                            {compareResult.match_keys.map((mk) => (
                              <td key={`mk:${mk}`} className="wb-td-num wb-num">
                                {humanizeRegimeValue(r.physical_point?.[mk])}
                              </td>
                            ))}
                            {hasNumDiff && (
                              <td className="wb-num">
                                {Object.keys(r.numerical_diff ?? {}).length === 0 ? (
                                  <span className="wb-muted">Same</span>
                                ) : (
                                  Object.entries(r.numerical_diff).map(([nk, pair]) => (
                                    <span key={nk} className="wb-meta-tag">
                                      <MathText
                                        text={humanizePhysicsKey(`num.${nk}`, paramLabels)}
                                        inlineOnly
                                      />
                                      {': '}
                                      {humanizeRegimeValue(pair.a)} → {humanizeRegimeValue(pair.b)}
                                    </span>
                                  ))
                                )}
                              </td>
                            )}
                            {compareObsKeys.map((ok) => {
                              const d = r.observable_deltas?.[ok];
                              if (!d) {
                                return (
                                  <td key={`obs:${ok}`} className="wb-td-num wb-num">
                                    —
                                  </td>
                                );
                              }
                              const deltaVal =
                                typeof d.delta === 'number' && Number.isFinite(d.delta)
                                  ? d.delta
                                  : null;
                              const relPct =
                                typeof d.rel_diff === 'number' && Number.isFinite(d.rel_diff)
                                  ? Math.abs(d.rel_diff) < 1e-4
                                    ? d.rel_diff.toExponential(1)
                                    : `${(d.rel_diff * 100).toFixed(2)}%`
                                  : null;
                              return (
                                <td key={`obs:${ok}`} className="wb-td-num wb-num">
                                  <span className="wb-compare-cell">
                                    <span>{formatNumber(d.a)}</span>
                                    <span className="wb-muted">→</span>
                                    <strong>{formatNumber(d.b)}</strong>
                                    {deltaVal !== null && (
                                      <span className="wb-compare-delta">
                                        ({deltaVal >= 0 ? '+' : ''}
                                        {formatNumber(deltaVal)}
                                        {relPct ? `, ${relPct}` : ''})
                                      </span>
                                    )}
                                  </span>
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            );
          })()}
        </div>
      )}
    </div>
  );
}
