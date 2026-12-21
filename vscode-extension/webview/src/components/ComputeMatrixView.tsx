import { useEffect, useMemo, useState } from 'react';

import {
  basenameOf,
  cleanStudyTitle,
  dedupeH5Files,
  formatClusterTitle,
  formatDatasetCount,
  formatFixedNumber,
  formatJobState,
  formatNumber,
  formatRunCount,
  formatStudyHeadline,
  heatmapCellStyle,
  humanizePhysicsKey,
  inferUniformDecimals,
  isZeroElapsed,
  rankObservableKeys,
} from '../physicsFormat';
import type {
  ClusterStatusData,
  HeatmapSpec,
  StudyDetail,
  StudySummary,
  WorkbenchTransport,
} from '../types';
import { MathText, stripLatexToAccessibleText } from './MathText';

interface ComputeMatrixViewProps {
  studies: StudySummary[];
  studyCounts: { active: number; pinned: number; archived: number; all: number; total_runs: number };
  studyFilter: 'active' | 'pinned' | 'archived';
  onChangeFilter: (filter: 'active' | 'pinned' | 'archived') => void;
  selectedStudyId: string | null;
  onSelectStudy: (studyId: string) => void;
  studyDetail: StudyDetail | null;
  clusterStatus: ClusterStatusData | null;
  transport: WorkbenchTransport;
  onRefreshAll: () => Promise<void>;
  onPollCluster: () => Promise<void>;
  onResetBreaker: (cluster: string) => Promise<void>;
  onTogglePin: (studyId: string) => Promise<void>;
  onToggleArchive: (studyId: string) => Promise<void>;
}

type StudySubTab = 'overview' | 'heatmap' | 'stepper' | 'diff';

const ACTIVE_JOB_STATES = new Set([
  'running',
  'pending',
  'queued',
  'completing',
  'failed',
  'timeout',
  'out_of_memory',
]);

function healthLabel(health: string): string {
  const h = (health || 'unverified').toLowerCase();
  if (h === 'pass') return 'Converged';
  if (h === 'warn') return 'Warning';
  if (h === 'fail') return 'Failed';
  return 'Unverified';
}

function cleanRowLabel(name: string, idx: number): string {
  const trimmed = (name ?? '').trim();
  if (!trimmed || /^[0-9a-f-]{16,}$/i.test(trimmed)) {
    return `Run ${idx + 1}`;
  }
  return `Run ${idx + 1}`;
}

const HEALTH_SEVERITY: Record<string, number> = {
  pass: 0,
  unverified: 1,
  warn: 2,
  fail: 3,
};

function resolveHeatmapHealthGrid(
  heatmap: HeatmapSpec | null,
  studyDetail: StudyDetail | null,
): (string | null)[][] {
  if (!heatmap) return [];
  if (Array.isArray(heatmap.health_grid) && heatmap.health_grid.length === heatmap.y_values.length) {
    return heatmap.health_grid;
  }
  const grid: (string | null)[][] = heatmap.y_values.map(() =>
    heatmap.x_values.map(() => null),
  );
  if (!studyDetail?.runs?.length) return grid;

  const lookupAxisVal = (row: StudyDetail['runs'][number], axisKey: string): number | null => {
    const clean = axisKey.startsWith('num.') ? axisKey.slice(4) : axisKey;
    const raw = row.params[clean] ?? row.numerical[clean];
    return typeof raw === 'number' && Number.isFinite(raw) ? raw : null;
  };

  for (const row of studyDetail.runs) {
    const xv = lookupAxisVal(row, heatmap.x_label);
    const yv = lookupAxisVal(row, heatmap.y_label);
    if (xv === null || yv === null) continue;
    const xi = heatmap.x_values.findIndex((v) => Math.abs(v - xv) < 1e-9);
    const yi = heatmap.y_values.findIndex((v) => Math.abs(v - yv) < 1e-9);
    if (xi < 0 || yi < 0) continue;
    const prev = grid[yi][xi];
    const nextH = row.health || 'unverified';
    if (!prev || (HEALTH_SEVERITY[nextH] ?? 0) > (HEALTH_SEVERITY[prev] ?? 0)) {
      grid[yi][xi] = nextH;
    }
  }
  return grid;
}

export function ComputeMatrixView({
  studies,
  studyCounts,
  studyFilter,
  onChangeFilter,
  selectedStudyId,
  onSelectStudy,
  studyDetail,
  clusterStatus,
  transport,
  onResetBreaker,
  onTogglePin,
  onToggleArchive,
}: ComputeMatrixViewProps) {
  const [subTab, setSubTab] = useState<StudySubTab>('overview');
  const [heatmapIdx, setHeatmapIdx] = useState(0);
  const [stepperAxisIdx, setStepperAxisIdx] = useState(0);
  const [stepIdx, setStepIdx] = useState(0);
  const [mutatingStudy, setMutatingStudy] = useState(false);

  // Reset sub-indices cleanly when switching study
  useEffect(() => {
    setHeatmapIdx(0);
    setStepperAxisIdx(0);
    setStepIdx(0);
  }, [studyDetail?.study_id]);

  // Rank heatmaps so primary physical observables come first (e.g. f01 before abs_n_01)
  const rankedHeatmaps = useMemo(() => {
    const hms = studyDetail?.heatmaps ?? [];
    if (hms.length <= 1) return hms;
    const order = rankObservableKeys(
      hms.map((h) => h.metric),
      studyDetail?.headline_observable,
    );
    const rankMap = new Map(order.map((k, i) => [k, i]));
    return [...hms].sort((a, b) => (rankMap.get(a.metric) ?? 99) - (rankMap.get(b.metric) ?? 99));
  }, [studyDetail]);

  const activeHeatmap = rankedHeatmaps[heatmapIdx] ?? rankedHeatmaps[0] ?? null;
  const stepperAxes = studyDetail?.stepper_axes ?? [];
  const activeAxis = stepperAxes[stepperAxisIdx] ?? stepperAxes[0] ?? null;
  const activeStep = activeAxis?.steps[stepIdx] ?? activeAxis?.steps[0] ?? null;

  // Keyboard arrow stepping in 1D Stepper
  useEffect(() => {
    if (subTab !== 'stepper' || !activeAxis || activeAxis.steps.length <= 1) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      const target = ev.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return;
      }
      if (ev.key === 'ArrowRight') {
        ev.preventDefault();
        setStepIdx((i) => Math.min(activeAxis.steps.length - 1, i + 1));
      } else if (ev.key === 'ArrowLeft') {
        ev.preventDefault();
        setStepIdx((i) => Math.max(0, i - 1));
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [subTab, activeAxis]);

  // Active Quest jobs strip — COMPLETELY HIDDEN when zero active jobs and breaker closed
  const activeJobs = useMemo(
    () =>
      (clusterStatus?.jobs ?? []).filter((j) =>
        ACTIVE_JOB_STATES.has((j.state ?? '').trim().toLowerCase()),
      ),
    [clusterStatus],
  );
  const trippedClusters = useMemo(
    () => (clusterStatus?.clusters ?? []).filter((c) => c.auth_tripped),
    [clusterStatus],
  );
  const showClusterStrip = activeJobs.length > 0 || trippedClusters.length > 0;

  const paramLabels = studyDetail?.parameter_labels;
  const obsLabels = studyDetail?.observable_labels;

  const h5Files = useMemo(
    () => (studyDetail ? dedupeH5Files(studyDetail) : []),
    [studyDetail],
  );

  const galleryItems = useMemo(() => {
    if (!studyDetail) return [];
    const raw = studyDetail.gallery ?? [];
    if (raw.length > 0) {
      return raw
        .map((g) => ({
          path: g.path,
          name: g.name || basenameOf(g.path),
          runCount: g.run_count,
          src: transport.resolveImageUrl(g.path, g.full_url, g.data_uri),
        }))
        .filter((g): g is { path: string; name: string; runCount: number; src: string } =>
          Boolean(g.src),
        );
    }
    return (studyDetail.figures ?? [])
      .map((f) => ({
        path: f,
        name: basenameOf(f),
        runCount: studyDetail.run_count,
        src: transport.resolveImageUrl(f, null, null),
      }))
      .filter((g): g is { path: string; name: string; runCount: number; src: string } =>
        Boolean(g.src),
      );
  }, [studyDetail, transport]);

  const constantEntries = useMemo(
    () => Object.entries(studyDetail?.constant_params ?? {}),
    [studyDetail],
  );

  const varyingEntries = useMemo(
    () => Object.entries(studyDetail?.varying_params ?? {}),
    [studyDetail],
  );

  const rankedObsColumns = useMemo(
    () =>
      rankObservableKeys(
        studyDetail?.changed_columns?.observables ?? [],
        studyDetail?.headline_observable,
      ),
    [studyDetail],
  );

  // Uniform tabular decimal precision for 2D Heatmap grid & axes
  const heatmapPrecision = useMemo(() => {
    if (!activeHeatmap) return { grid: 3, x: 2, y: 0 };
    const flatGrid: (number | null)[] = [];
    for (const row of activeHeatmap.grid) {
      for (const cell of row) flatGrid.push(cell);
    }
    return {
      grid: inferUniformDecimals(flatGrid, 4),
      x: inferUniformDecimals(activeHeatmap.x_values, 4),
      y: inferUniformDecimals(activeHeatmap.y_values, 4),
    };
  }, [activeHeatmap]);

  const heatmapHealthGrid = useMemo(
    () => resolveHeatmapHealthGrid(activeHeatmap, studyDetail),
    [activeHeatmap, studyDetail],
  );

  const heatmapHasWarn = useMemo(
    () => heatmapHealthGrid.some((row) => row.some((h) => h === 'warn')),
    [heatmapHealthGrid],
  );
  const heatmapHasFail = useMemo(
    () => heatmapHealthGrid.some((row) => row.some((h) => h === 'fail')),
    [heatmapHealthGrid],
  );

  // Uniform tabular decimal precision per column in Changed-Only Diff
  const diffColumnDecimals = useMemo(() => {
    const phys = new Map<string, number>();
    const num = new Map<string, number>();
    const obs = new Map<string, number>();
    const runs = studyDetail?.runs ?? [];
    for (const k of studyDetail?.changed_columns?.physical ?? []) {
      phys.set(k, inferUniformDecimals(runs.map((r) => r.params[k]), 4));
    }
    for (const k of studyDetail?.changed_columns?.numerical ?? []) {
      num.set(k, inferUniformDecimals(runs.map((r) => r.numerical[k]), 4));
    }
    for (const k of rankedObsColumns) {
      obs.set(k, inferUniformDecimals(runs.map((r) => r.observables[k]), 4));
    }
    return { phys, num, obs };
  }, [studyDetail, rankedObsColumns]);

  // Only show Plots column in Changed-Only Diff when plot counts actually vary across runs
  const showDiffPlotsCol = useMemo(() => {
    const runs = studyDetail?.runs ?? [];
    if (runs.length === 0) return false;
    const distinct = new Set(runs.map((r) => r.figures?.length ?? 0));
    return distinct.size > 1;
  }, [studyDetail]);

  // Harmonize 1D Stepper axis & observable decimal precision with 2D Heatmap & Changed-Only Diff
  const stepperAxisDecimals = useMemo(() => {
    if (!activeAxis) return 2;
    return inferUniformDecimals(
      activeAxis.steps.map((s) => s.value),
      4,
    );
  }, [activeAxis]);

  const stepperObsDecimals = useMemo(() => {
    const map = new Map<string, number>();
    if (!activeAxis) return map;
    const obsKeys = new Set<string>();
    for (const st of activeAxis.steps) {
      for (const k of Object.keys(st.observables)) obsKeys.add(k);
    }
    for (const ok of obsKeys) {
      const fromDiff = diffColumnDecimals.obs.get(ok);
      if (fromDiff !== undefined) {
        map.set(ok, fromDiff);
      } else {
        map.set(
          ok,
          inferUniformDecimals(
            activeAxis.steps.map((s) => s.observables[ok]),
            4,
          ),
        );
      }
    }
    return map;
  }, [activeAxis, diffColumnDecimals]);

  return (
    <div className="wb-compute-shell">
      {/* Active Quest Jobs Strip — completely hidden when idle & breaker closed */}
      {showClusterStrip && (
        <section
          className="wb-quest-strip"
          aria-label="Active cluster jobs"
          data-testid="active-quest-strip"
        >
          <div className="wb-quest-strip-left">
            <span className="wb-quest-brand">
              {formatClusterTitle(
                clusterStatus?.clusters?.[0]?.display_name ||
                  clusterStatus?.clusters?.[0]?.name ||
                  activeJobs[0]?.cluster ||
                  '',
              )}
            </span>
            {trippedClusters.map((c) => (
              <span key={c.name} className="wb-quest-alert">
                SSH auth paused ({c.cooldown_s}s)
                <button
                  type="button"
                  className="wb-link-btn"
                  onClick={() => void onResetBreaker(c.name)}
                >
                  Retry
                </button>
              </span>
            ))}
            <div className="wb-quest-jobs">
              {activeJobs.slice(0, 6).map((job) => {
                const st = formatJobState(job.state);
                const clusterLabel = formatClusterTitle(job.cluster);
                const primaryLabel = formatClusterTitle(
                  clusterStatus?.clusters?.[0]?.display_name ||
                    clusterStatus?.clusters?.[0]?.name ||
                    activeJobs[0]?.cluster ||
                    '',
                );
                const showElapsed = st.tone !== 'waiting' && !isZeroElapsed(job.elapsed);
                const displayState = st.tone === 'waiting' ? 'Queued' : st.label;
                return (
                  <div key={`${job.cluster}-${job.job_id}`} className="wb-quest-job-pill">
                    <span className={`wb-ring wb-ring-${st.tone}`} aria-hidden="true" />
                    {clusterLabel !== primaryLabel && (
                      <span className="wb-quest-cluster">{clusterLabel}</span>
                    )}
                    <span className="wb-quest-job-name">{job.name || `Job ${job.job_id}`}</span>
                    <span className={`wb-quest-state wb-quest-state-${st.tone}`}>
                      {displayState}
                    </span>
                    {showElapsed ? (
                      <span className="wb-muted wb-num">{job.elapsed}</span>
                    ) : st.tone === 'waiting' && job.partition ? (
                      <span className="wb-muted">{job.partition}</span>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      )}

      <div className="wb-compute-body">
        {/* Left Rail: Grouped Studies List */}
        <aside className="wb-study-rail" aria-label="Studies list">
          <div className="wb-rail-filters" role="group" aria-label="Filter studies">
            {(
              [
                ['active', 'Active', studyCounts.active],
                ['pinned', 'Pinned', studyCounts.pinned],
                ['archived', 'Archived', studyCounts.archived],
              ] as const
            ).map(([key, label, count]) => (
              <button
                key={key}
                type="button"
                className={`wb-pill ${studyFilter === key ? 'is-active' : ''}`}
                aria-pressed={studyFilter === key}
                onClick={() => onChangeFilter(key)}
              >
                <span>{label}</span>
                <span className="wb-pill-count wb-num">{count}</span>
              </button>
            ))}
          </div>

          <div className="wb-study-list">
            {studies.length === 0 ? (
              <div className="wb-empty wb-empty-compact">
                <p className="wb-empty-title">No studies in this view</p>
                <p className="wb-empty-sub">Logged sweeps and single runs group here automatically.</p>
              </div>
            ) : (
              studies.map((s) => {
                const isSelected = s.study_id === selectedStudyId;
                const displayTitle = cleanStudyTitle(s);
                const headline = formatStudyHeadline(s);
                const thumbSrc = transport.resolveImageUrl(
                  s.representative_figure ?? s.figure_items?.[0]?.path ?? null,
                  s.representative_figure_url ?? s.figure_items?.[0]?.full_url ?? null,
                  s.thumbnail_data_uri ?? s.figure_items?.[0]?.data_uri ?? null,
                );

                return (
                  <button
                    key={s.study_id}
                    type="button"
                    className={`wb-study-card ${isSelected ? 'is-selected' : ''}`}
                    data-study-id={s.study_id}
                    aria-pressed={isSelected}
                    aria-label={stripLatexToAccessibleText(displayTitle)}
                    onClick={() => onSelectStudy(s.study_id)}
                  >
                    <div className="wb-study-card-top">
                      <span className={`wb-dot wb-dot-health-${s.overall_health}`} aria-hidden="true" />
                      <span className="wb-study-card-title">
                        <MathText text={displayTitle} inlineOnly />
                      </span>
                    </div>

                    <div className="wb-study-card-meta">
                      <span className="wb-num">{formatRunCount(s.run_count)}</span>
                      <span className="wb-muted wb-num">
                        {Math.round(s.coverage_pct)}% converged
                      </span>
                    </div>

                    <div className="wb-progress-track" aria-hidden="true">
                      <div
                        className={`wb-progress-fill wb-progress-${s.overall_health}`}
                        style={{ width: `${Math.max(0, Math.min(100, s.coverage_pct))}%` }}
                      />
                    </div>

                    {headline && (
                      <div className="wb-study-headline wb-num">
                        <MathText text={headline.label} inlineOnly />
                        {headline.valueText && (
                          <span className="wb-study-headline-val">: {headline.valueText}</span>
                        )}
                      </div>
                    )}

                    {thumbSrc && (
                      <div className="wb-study-thumb-wrap">
                        <div className="wb-study-thumb-mat">
                          <img
                            src={thumbSrc}
                            alt={stripLatexToAccessibleText(displayTitle)}
                            className="wb-study-thumb"
                            loading="eager"
                          />
                        </div>
                      </div>
                    )}
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* Main Study Exploration Workspace */}
        <section className="wb-study-main" aria-label="Study details">
          {!studyDetail ? (
            <div className="wb-empty">
              <p className="wb-empty-title">Select a study to explore</p>
              <p className="wb-empty-sub">
                Inspect full-DPI plots, 2D regime heatmaps, 1D parameter steppers, and changed-only diffs.
              </p>
            </div>
          ) : (
            <>
              {/* Study Header */}
              <div className="wb-study-header">
                <div className="wb-study-header-text">
                  <div className="wb-study-header-badges">
                    <span className={`wb-status-pill wb-health-${studyDetail.overall_health}`}>
                      <span
                        className={`wb-dot wb-dot-health-${studyDetail.overall_health}`}
                        aria-hidden="true"
                      />
                      {healthLabel(studyDetail.overall_health)}
                    </span>
                    <span className="wb-meta-tag wb-num">
                      {formatRunCount(studyDetail.run_count)}
                    </span>
                    <span className="wb-meta-tag wb-num">
                      {studyDetail.converged_count}/{studyDetail.run_count} converged
                    </span>
                  </div>
                  <h2 className="wb-study-title">
                    <MathText text={cleanStudyTitle(studyDetail)} />
                  </h2>
                  {studyDetail.scientific_intent &&
                    studyDetail.scientific_intent.trim() !== cleanStudyTitle(studyDetail) && (
                      <p className="wb-study-intent">
                        <MathText text={studyDetail.scientific_intent} />
                      </p>
                    )}
                </div>

                <div className="wb-study-header-actions">
                  <button
                    type="button"
                    className={`wb-btn ${studyDetail.pinned ? 'wb-btn-accent' : 'wb-btn-subtle'}`}
                    disabled={mutatingStudy}
                    onClick={async () => {
                      setMutatingStudy(true);
                      try {
                        await onTogglePin(studyDetail.study_id);
                      } finally {
                        setMutatingStudy(false);
                      }
                    }}
                  >
                    {studyDetail.pinned ? 'Pinned' : 'Pin'}
                  </button>
                  <button
                    type="button"
                    className="wb-btn wb-btn-subtle"
                    disabled={mutatingStudy}
                    onClick={async () => {
                      setMutatingStudy(true);
                      try {
                        await onToggleArchive(studyDetail.study_id);
                      } finally {
                        setMutatingStudy(false);
                      }
                    }}
                  >
                    {studyDetail.archived ? 'Restore' : 'Archive'}
                  </button>
                </div>
              </div>

              {/* Constant Parameters Strip & Deduplicated Per-File H5Web Buttons */}
              {(constantEntries.length > 0 || h5Files.length > 0) && (
                <div className="wb-const-bar">
                  {constantEntries.length > 0 && (
                    <div className="wb-const-group" aria-label="Constant parameters">
                      <span className="wb-const-label">Fixed</span>
                      <div className="wb-const-chips">
                        {constantEntries.map(([k, v]) => (
                          <span key={k} className="wb-const-chip wb-num">
                            <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                            <span className="wb-const-eq">=</span>
                            <span>{formatNumber(v)}</span>
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {h5Files.length > 0 && (
                    <div className="wb-h5-group" aria-label="HDF5 data files">
                      {h5Files.map((h5) => (
                        <button
                          key={h5.path}
                          type="button"
                          className="wb-btn wb-btn-h5"
                          data-h5-file={h5.path}
                          onClick={() => void transport.openFile(h5.path)}
                        >
                          <span>H5Web</span>
                          <span className="wb-h5-name">{h5.name || basenameOf(h5.path)}</span>
                          {h5.datasets.length > 0 && (
                            <span className="wb-muted wb-num">
                              ({formatDatasetCount(h5.datasets.length)})
                            </span>
                          )}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Sub-View Tab Bar */}
              <div className="wb-subtabs" role="tablist" aria-label="Study visualizations">
                {(
                  [
                    ['overview', 'Overview & Plots', galleryItems.length],
                    ['heatmap', '2D Heatmap', rankedHeatmaps.length],
                    ['stepper', '1D Stepper', stepperAxes.length],
                    ['diff', 'Changed-Only Diff', studyDetail.runs.length],
                  ] as const
                ).map(([key, label, count]) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={subTab === key}
                    className={`wb-subtab ${subTab === key ? 'is-active' : ''}`}
                    onClick={() => setSubTab(key)}
                  >
                    <span>{label}</span>
                    {count > 0 && <span className="wb-subtab-count wb-num">{count}</span>}
                  </button>
                ))}
              </div>

              {/* Sub-View Content */}
              <div className="wb-subview-content">
                {/* 1. Overview & Plots */}
                {subTab === 'overview' && (
                  <div className="wb-overview-pane">
                    {varyingEntries.length > 0 && (
                      <div className="wb-sweep-axes">
                        {varyingEntries.map(([k, vals]) => {
                          const nums = vals.filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
                          const summary =
                            nums.length >= 2
                              ? `${nums.length} pts · ${formatNumber(nums[0])} – ${formatNumber(nums[nums.length - 1])}`
                              : `${vals.length} values`;
                          return (
                            <div key={k} className="wb-axis-kpi">
                              <span className="wb-axis-kpi-name">
                                <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                              </span>
                              <span className="wb-axis-kpi-val wb-num">{summary}</span>
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {galleryItems.length === 0 ? (
                      <div className="wb-empty wb-empty-compact">
                        <p className="wb-empty-title">No plots attached to this study yet</p>
                        <p className="wb-empty-sub">
                          Switch to 2D Heatmap, 1D Stepper, or Changed-Only Diff to inspect numerical observables.
                        </p>
                      </div>
                    ) : (
                      <div className="wb-gallery-grid">
                        {galleryItems.map((fig) => (
                          <figure key={fig.path} className="wb-gallery-card">
                            <div className="wb-gallery-img-wrap">
                              <div className="wb-figure-mat">
                                <img
                                  src={fig.src}
                                  alt={fig.name}
                                  className="wb-gallery-img"
                                  loading="eager"
                                />
                              </div>
                            </div>
                            <figcaption className="wb-gallery-cap">
                              <div className="wb-gallery-cap-meta">
                                <span className="wb-gallery-name wb-truncate">{fig.name}</span>
                                <span className="wb-muted wb-num">
                                  {formatRunCount(fig.runCount)}
                                </span>
                              </div>
                              <button
                                type="button"
                                className="wb-link-btn"
                                onClick={() => void transport.openFile(fig.path)}
                              >
                                Open split
                              </button>
                            </figcaption>
                          </figure>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* 2. 2D Regime Heatmap (WCAG AA >= 4.5:1 Guaranteed) */}
                {subTab === 'heatmap' && (
                  <div className="wb-heatmap-pane">
                    {!activeHeatmap ? (
                      <div className="wb-empty wb-empty-compact">
                        <p className="wb-empty-title">2D Heatmap requires at least two swept parameters</p>
                        <p className="wb-empty-sub">
                          This study has {formatRunCount(studyDetail.run_count)}. Inspect Overview &amp; Plots or Changed-Only Diff instead.
                        </p>
                      </div>
                    ) : (
                      <>
                        <div className="wb-pane-toolbar">
                          <div className="wb-chip-row" role="group" aria-label="Heatmap observable">
                            {rankedHeatmaps.map((hm, idx) => {
                              const metricText =
                                hm.metric_label || humanizePhysicsKey(hm.metric, obsLabels);
                              return (
                                <button
                                  key={hm.metric}
                                  type="button"
                                  className={`wb-pill ${idx === heatmapIdx ? 'is-active' : ''}`}
                                  aria-pressed={idx === heatmapIdx}
                                  aria-label={stripLatexToAccessibleText(metricText) || hm.metric}
                                  onClick={() => setHeatmapIdx(idx)}
                                >
                                  <MathText text={metricText} inlineOnly />
                                </button>
                              );
                            })}
                          </div>
                          <div className="wb-heatmap-legend-group">
                            {(heatmapHasWarn || heatmapHasFail) && (
                              <span className="wb-hm-status-legend">
                                {heatmapHasWarn && (
                                  <span className="wb-hm-status-legend-item">
                                    <span className="wb-hm-swatch-warn" aria-hidden="true" />
                                    <span>Amber border: unconverged / warning</span>
                                  </span>
                                )}
                                {heatmapHasFail && (
                                  <span className="wb-hm-status-legend-item">
                                    <span className="wb-hm-swatch-fail" aria-hidden="true" />
                                    <span>Crimson border: failed</span>
                                  </span>
                                )}
                              </span>
                            )}
                            <div className="wb-heatmap-legend wb-num">
                              <span>{formatFixedNumber(activeHeatmap.z_min, heatmapPrecision.grid)}</span>
                              <span className="wb-legend-bar" aria-hidden="true" />
                              <span>{formatFixedNumber(activeHeatmap.z_max, heatmapPrecision.grid)}</span>
                            </div>
                          </div>
                        </div>

                        <div
                          className="wb-heatmap-scroll"
                          tabIndex={0}
                          role="region"
                          aria-label="2D parameter heatmap"
                        >
                          <table className="wb-heatmap-table">
                            <thead>
                              <tr>
                                <th scope="col" className="wb-hm-corner">
                                  <span className="wb-hm-corner-axes">
                                    <MathText
                                      text={
                                        activeHeatmap.y_display_label ||
                                        humanizePhysicsKey(activeHeatmap.y_label, paramLabels)
                                      }
                                      inlineOnly
                                    />
                                    <span className="wb-hm-sep" aria-hidden="true">/</span>
                                    <MathText
                                      text={
                                        activeHeatmap.x_display_label ||
                                        humanizePhysicsKey(activeHeatmap.x_label, paramLabels)
                                      }
                                      inlineOnly
                                    />
                                  </span>
                                </th>
                                {activeHeatmap.x_values.map((xv, xi) => (
                                  <th key={xi} scope="col" className="wb-hm-colhead wb-num">
                                    {formatFixedNumber(xv, heatmapPrecision.x)}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {activeHeatmap.y_values.map((yv, yi) => (
                                <tr key={yi}>
                                  <th scope="row" className="wb-hm-rowhead wb-num">
                                    {formatFixedNumber(yv, heatmapPrecision.y)}
                                  </th>
                                  {activeHeatmap.x_values.map((xv, xi) => {
                                    const val = activeHeatmap.grid[yi]?.[xi] ?? null;
                                    const cellHealth = heatmapHealthGrid[yi]?.[xi] ?? null;
                                    if (val === null || !Number.isFinite(val)) {
                                      return (
                                        <td key={xi} className="wb-hm-cell wb-hm-empty wb-num">
                                          —
                                        </td>
                                      );
                                    }
                                    const span = activeHeatmap.z_max - activeHeatmap.z_min;
                                    const t = span > 1e-12 ? (val - activeHeatmap.z_min) / span : 0.5;
                                    const style = heatmapCellStyle(t);
                                    const formattedVal = formatFixedNumber(val, heatmapPrecision.grid);
                                    const healthClass =
                                      cellHealth === 'fail'
                                        ? 'wb-hm-cell-fail'
                                        : cellHealth === 'warn'
                                          ? 'wb-hm-cell-warn'
                                          : '';
                                    const healthNote =
                                      cellHealth === 'fail'
                                        ? ' (failed)'
                                        : cellHealth === 'warn'
                                          ? ' (warning — unconverged)'
                                          : '';
                                    return (
                                      <td
                                        key={xi}
                                        className={`wb-hm-cell wb-num ${healthClass}`}
                                        data-heatmap-cell="true"
                                        data-cell-health={cellHealth || undefined}
                                        style={{
                                          backgroundColor: style.background,
                                          color: style.color,
                                        }}
                                        title={`${formatFixedNumber(xv, heatmapPrecision.x)}, ${formatFixedNumber(yv, heatmapPrecision.y)} → ${formattedVal}${healthNote}`}
                                      >
                                        {formattedVal}
                                      </td>
                                    );
                                  })}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </>
                    )}
                  </div>
                )}

                {/* 3. 1D Parameter Stepper */}
                {subTab === 'stepper' && (
                  <div className="wb-stepper-pane">
                    {!activeAxis || !activeStep ? (
                      <div className="wb-empty wb-empty-compact">
                        <p className="wb-empty-title">No numeric sweep axis available</p>
                        <p className="wb-empty-sub">
                          1D Stepper activates when a study sweeps at least one numeric parameter across multiple values.
                        </p>
                      </div>
                    ) : (
                      <>
                        <div className="wb-pane-toolbar">
                          <div className="wb-chip-row" role="group" aria-label="Stepper axis">
                            {stepperAxes.map((ax, idx) => {
                              const axisText =
                                ax.axis_label || humanizePhysicsKey(ax.axis, paramLabels);
                              return (
                                <button
                                  key={ax.axis}
                                  type="button"
                                  className={`wb-pill ${idx === stepperAxisIdx ? 'is-active' : ''}`}
                                  aria-pressed={idx === stepperAxisIdx}
                                  aria-label={stripLatexToAccessibleText(axisText) || ax.axis}
                                  onClick={() => {
                                    setStepperAxisIdx(idx);
                                    setStepIdx(0);
                                  }}
                                >
                                  <MathText text={axisText} inlineOnly />
                                </button>
                              );
                            })}
                          </div>
                          <span className="wb-muted wb-num">
                            Step {Math.min(stepIdx + 1, activeAxis.steps.length)} / {activeAxis.steps.length}
                          </span>
                        </div>

                        <div className="wb-stepper-control-card">
                          <div className="wb-stepper-slider-row">
                            <button
                              type="button"
                              className="wb-btn wb-btn-subtle"
                              disabled={stepIdx <= 0}
                              onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
                            >
                              Prev
                            </button>
                            <div className="wb-stepper-slider-center">
                              <div className="wb-stepper-readout">
                                <span className="wb-stepper-axis-label">
                                  <MathText
                                    text={activeAxis.axis_label || humanizePhysicsKey(activeAxis.axis, paramLabels)}
                                    inlineOnly
                                  />
                                  {' = '}
                                  <strong className="wb-num">
                                    {formatFixedNumber(activeStep.value, stepperAxisDecimals)}
                                  </strong>
                                </span>
                                <span className="wb-muted wb-num">
                                  {formatRunCount(activeStep.run_count)}
                                </span>
                              </div>
                              <input
                                type="range"
                                className="wb-range"
                                aria-label="Step parameter value"
                                min={0}
                                max={Math.max(0, activeAxis.steps.length - 1)}
                                step={1}
                                value={Math.min(stepIdx, Math.max(0, activeAxis.steps.length - 1))}
                                onChange={(e) => setStepIdx(Number(e.target.value))}
                              />
                            </div>
                            <button
                              type="button"
                              className="wb-btn wb-btn-subtle"
                              disabled={stepIdx >= activeAxis.steps.length - 1}
                              onClick={() =>
                                setStepIdx((i) => Math.min(activeAxis.steps.length - 1, i + 1))
                              }
                            >
                              Next
                            </button>
                          </div>

                          {Object.keys(activeStep.observables).length > 0 && (
                            <div className="wb-stepper-obs-row">
                              {rankObservableKeys(
                                Object.keys(activeStep.observables),
                                studyDetail.headline_observable,
                              ).map((ok) => (
                                <div key={ok} className="wb-obs-chip">
                                  <span className="wb-obs-chip-key">
                                    <MathText text={humanizePhysicsKey(ok, obsLabels)} inlineOnly />
                                  </span>
                                  <span className="wb-obs-chip-val wb-num">
                                    {formatFixedNumber(
                                      activeStep.observables[ok],
                                      stepperObsDecimals.get(ok) ?? 4,
                                    )}
                                  </span>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>

                        {(() => {
                          const stepImgSrc = transport.resolveImageUrl(
                            activeStep.figure,
                            activeStep.figure_full_url,
                            activeStep.figure_data_uri,
                          );
                          if (!stepImgSrc) {
                            return (
                              <div className="wb-empty wb-empty-compact">
                                <p className="wb-empty-sub">No plot recorded at this parameter step.</p>
                              </div>
                            );
                          }
                          return (
                            <figure className="wb-stepper-figure">
                              <div className="wb-stepper-stage">
                                <div className="wb-figure-mat">
                                  <img
                                    src={stepImgSrc}
                                    alt={activeStep.figure ? basenameOf(activeStep.figure) : 'Step plot'}
                                    className="wb-stepper-img"
                                    loading="eager"
                                  />
                                </div>
                              </div>
                              {activeStep.figure && (
                                <figcaption className="wb-gallery-cap">
                                  <span className="wb-truncate">{basenameOf(activeStep.figure)}</span>
                                  <button
                                    type="button"
                                    className="wb-link-btn"
                                    onClick={() => void transport.openFile(activeStep.figure!)}
                                  >
                                    Open split
                                  </button>
                                </figcaption>
                              )}
                            </figure>
                          );
                        })()}
                      </>
                    )}
                  </div>
                )}

                {/* 4. Changed-Only Diff Table */}
                {subTab === 'diff' && (
                  <div className="wb-diff-pane">
                    <div
                      className="wb-diff-scroll"
                      tabIndex={0}
                      role="region"
                      aria-label="Changed-only run comparison"
                    >
                      <table className="wb-diff-table">
                        <thead>
                          <tr>
                            <th scope="col">Run</th>
                            <th scope="col">Health</th>
                            {studyDetail.changed_columns.physical.map((k) => (
                              <th key={`p:${k}`} scope="col" className="wb-th-num">
                                <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                              </th>
                            ))}
                            {studyDetail.changed_columns.numerical.map((k) => (
                              <th key={`n:${k}`} scope="col" className="wb-th-num">
                                <MathText text={humanizePhysicsKey(`num.${k}`, paramLabels)} inlineOnly />
                              </th>
                            ))}
                            {rankedObsColumns.map((k) => (
                              <th key={`o:${k}`} scope="col" className="wb-th-num wb-th-obs">
                                <MathText text={humanizePhysicsKey(k, obsLabels)} inlineOnly />
                              </th>
                            ))}
                            {showDiffPlotsCol && (
                              <th scope="col" className="wb-th-num">Figures</th>
                            )}
                          </tr>
                        </thead>
                        <tbody>
                          {studyDetail.runs.map((row, idx) => (
                            <tr key={row.run_id}>
                              <td className="wb-td-run wb-num">{cleanRowLabel(row.name, idx)}</td>
                              <td>
                                <span className="wb-td-health">
                                  <span
                                    className={`wb-dot wb-dot-health-${row.health}`}
                                    aria-hidden="true"
                                  />
                                  <span>{healthLabel(row.health)}</span>
                                </span>
                              </td>
                              {studyDetail.changed_columns.physical.map((k) => (
                                <td key={`p:${k}`} className="wb-td-num wb-num">
                                  {formatFixedNumber(
                                    row.params[k],
                                    diffColumnDecimals.phys.get(k) ?? 3,
                                  )}
                                </td>
                              ))}
                              {studyDetail.changed_columns.numerical.map((k) => (
                                <td key={`n:${k}`} className="wb-td-num wb-num">
                                  {formatFixedNumber(
                                    row.numerical[k],
                                    diffColumnDecimals.num.get(k) ?? 0,
                                  )}
                                </td>
                              ))}
                              {rankedObsColumns.map((k) => (
                                <td key={`o:${k}`} className="wb-td-num wb-td-obs wb-num">
                                  {formatFixedNumber(
                                    row.observables[k],
                                    diffColumnDecimals.obs.get(k) ?? 4,
                                  )}
                                </td>
                              ))}
                              {showDiffPlotsCol && (
                                <td className="wb-td-num wb-num">
                                  {row.figures && row.figures.length > 0
                                    ? String(row.figures.length)
                                    : '—'}
                                </td>
                              )}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
