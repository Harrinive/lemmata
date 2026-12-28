import { useCallback, useEffect, useMemo, useState } from 'react';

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
  StudyComparisonResult,
  StudyDetail,
  StudyRunRow,
  StudySummary,
  WorkbenchTransport,
} from '../../types';
import { MathText, stripLatexToAccessibleText } from '../MathText';
import { axisValueKey, deriveStudyAxes } from './HeatmapExplorer';
import { cleanRunDisplayName, resolveRunRowStatus } from './RunInspectorDrawer';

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
}

export function ComparisonPane({
  studyDetail,
  studies,
  transport,
  onSelectRunId,
}: ComparisonPaneProps) {
  const [mode, setMode] = useState<CompareSubMode>('table');
  const [searchQuery, setSearchQuery] = useState('');
  const [healthFilter, setHealthFilter] = useState<'all' | 'pass' | 'warn' | 'fail'>('all');
  const [showFailedAttempts, setShowFailedAttempts] = useState(false);
  const [sortCol, setSortCol] = useState<string>('');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');

  const axes = useMemo(() => deriveStudyAxes(studyDetail), [studyDetail]);
  const otherStudies = useMemo(
    () => studies.filter((s) => s.study_id !== studyDetail.study_id),
    [studies, studyDetail.study_id],
  );

  const [intersectionKind, setIntersectionKind] = useState<IntersectionKind>(() =>
    axes.length === 0 && otherStudies.length > 0 ? 'studies' : 'slice',
  );
  const [sliceAxisKey, setSliceAxisKey] = useState<string>(axes[0]?.key ?? '');
  const [sliceValA, setSliceValA] = useState<string>('');
  const [sliceValB, setSliceValB] = useState<string>('');
  const [studyBId, setStudyBId] = useState<string>(otherStudies[0]?.study_id ?? '');

  const [compareResult, setCompareResult] = useState<StudyComparisonResult | null>(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);

  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  const canCompare = studyDetail.runs.length >= 2;
  const showTableFilters = studyDetail.runs.length > 5;

  useEffect(() => {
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
    setCompareResult(null);
    setCompareError(null);
    if (studyDetail.runs.length < 2) {
      setMode('table');
    }
  }, [studyDetail.study_id, studyDetail.runs.length, axes, otherStudies]);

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
    setCompareLoading(true);
    setCompareError(null);
    try {
      if (intersectionKind === 'slice') {
        if (!activeSliceAxis) {
          setCompareError('Select a varying axis to compare two slices.');
          return;
        }
        const valA = activeSliceAxis.values.find((v) => axisValueKey(v) === sliceValA);
        const valB = activeSliceAxis.values.find((v) => axisValueKey(v) === sliceValB);
        if (valA === undefined || valB === undefined) {
          setCompareError('Pick two distinct values on the selected axis.');
          return;
        }
        const res = await transport.call<StudyComparisonResult>('studies.compare', {
          mode: 'slice',
          study_id: studyDetail.study_id,
          axis: activeSliceAxis.key,
          value_a: valA,
          value_b: valB,
        });
        setCompareResult(res);
      } else {
        if (!studyBId) {
          setCompareError('Select another study to compare against.');
          return;
        }
        const res = await transport.call<StudyComparisonResult>('studies.compare', {
          mode: 'studies',
          study_a_id: studyDetail.study_id,
          study_b_id: studyBId,
        });
        setCompareResult(res);
      }
    } catch (err) {
      setCompareError(
        sanitizeDisplayText(err instanceof Error ? err.message : 'Comparison failed'),
      );
      setCompareResult(null);
    } finally {
      setCompareLoading(false);
    }
  }, [intersectionKind, activeSliceAxis, sliceValA, sliceValB, studyBId, studyDetail.study_id, transport]);

  useEffect(() => {
    if (mode !== 'compare') return;
    if (intersectionKind === 'slice' && activeSliceAxis && sliceValA && sliceValB && sliceValA !== sliceValB) {
      void runCompare();
    } else if (intersectionKind === 'studies' && studyBId) {
      void runCompare();
    }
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
          <div
            className="wb-diff-scroll"
            tabIndex={0}
            role="region"
            aria-label="Changed-only run comparison"
          >
            <table className="wb-diff-table">
              <thead>
                <tr>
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
                  return (
                    <tr
                      key={row.run_id}
                      className={onSelectRunId ? 'wb-tr-clickable' : undefined}
                      onClick={onSelectRunId ? () => onSelectRunId(row.run_id) : undefined}
                    >
                      <td className="wb-td-run">
                        <MathText text={cleanRunDisplayName(row.name, idx)} inlineOnly />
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
          {collapsedFailedCount > 0 && (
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
                  onClick={() => setIntersectionKind('slice')}
                >
                  Slice vs. Slice
                </button>
              )}
              <button
                type="button"
                className={`wb-pill ${intersectionKind === 'studies' ? 'is-active' : ''}`}
                aria-pressed={intersectionKind === 'studies'}
                disabled={otherStudies.length === 0}
                onClick={() => setIntersectionKind('studies')}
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
                  onChange={(e) => setStudyBId(e.target.value)}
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
