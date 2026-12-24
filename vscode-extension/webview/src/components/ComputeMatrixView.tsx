import { useEffect, useMemo, useState } from 'react';

import {
  basenameOf,
  cleanStudyTitle,
  dedupeH5Files,
  formatClusterTitle,
  formatDatasetCount,
  formatFixedNumber,
  formatJobState,
  formatLatexForSelectOption,
  formatNumber,
  formatRunCount,
  formatStudyHeadline,
  humanizePhysicsKey,
  humanizeRegimeValue,
  inferUniformDecimals,
  isZeroElapsed,
  rankObservableKeys,
} from '../physicsFormat';
import type {
  AxisScale,
  ClusterStatusData,
  DataFileRef,
  RunProgress,
  StudyDetail,
  StudyRunRow,
  StudySummary,
  StudyViewSpec,
  WorkbenchTransport,
} from '../types';
import { MathText, stripLatexToAccessibleText } from './MathText';
import { openFigureFile } from '../transport';
import { ComparisonPane } from './compute/ComparisonPane';
import { CustomViewsPane, StudyViewCard } from './compute/CustomViewsPane';
import { DatasetBrowserPane } from './compute/DatasetBrowserPane';
import {
  axisValueKey,
  deriveStudyAxes,
  getRunAxisValue,
  getRunObservableValue,
  HeatmapExplorer,
} from './compute/HeatmapExplorer';
import { type ChartSeries, InteractiveChart } from './compute/InteractiveChart';
import {
  cleanRunDisplayName,
  RunInspectorDrawer,
} from './compute/RunInspectorDrawer';

interface StudyBadgeInfo {
  label: string;
  tone: 'running' | 'planned' | 'pass' | 'warn' | 'fail' | 'unverified';
  spinning: boolean;
}

function resolveStudyBadge(study: StudySummary): StudyBadgeInfo {
  const running = study.running_count ?? 0;
  const planned = study.planned_count ?? 0;
  const rawFailed = study.failed_count ?? 0;
  const supersededFailed = study.superseded_failed_count ?? 0;
  const activeFailed = Math.max(0, rawFailed - supersededFailed);
  const warned = study.warned_count ?? 0;
  const converged = study.converged_count ?? 0;
  const unchecked = study.unchecked_count ?? 0;
  const total = study.run_count ?? 0;
  const activeTotal = Math.max(0, total - supersededFailed);
  const activeCompleted = Math.max(0, total - planned - running - supersededFailed);
  const passedCount = study.passed_count;

  if (running > 0) {
    return { label: 'Running', tone: 'running', spinning: true };
  }
  if (planned > 0 && planned === total) {
    return { label: 'Planned', tone: 'planned', spinning: false };
  }
  if (activeFailed > 0 && activeFailed === activeTotal) {
    return { label: 'Failed', tone: 'fail', spinning: false };
  }
  if (activeFailed > 0 || warned > 0 || study.overall_health === 'warn') {
    return { label: 'Warning', tone: 'warn', spinning: false };
  }
  if (converged > 0 && (converged >= Math.max(1, activeCompleted) || study.coverage_pct >= 100)) {
    return { label: 'Converged', tone: 'pass', spinning: false };
  }
  if (
    activeCompleted > 0 &&
    ((typeof passedCount === 'number' && passedCount >= activeCompleted) ||
      (study.overall_health === 'pass' && unchecked === 0))
  ) {
    return { label: 'Passed', tone: 'pass', spinning: false };
  }
  if (converged > 0) {
    return { label: 'Partially converged', tone: 'warn', spinning: false };
  }
  if (study.overall_health === 'pass' && unchecked === 0) {
    return { label: 'Passed', tone: 'pass', spinning: false };
  }
  return { label: 'Unchecked', tone: 'unverified', spinning: false };
}

function formatElapsedShort(seconds?: number | null): string {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds < 0) return '';
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const rem = Math.round(seconds % 60);
  return `${mins}m ${rem}s`;
}

function formatLiveProgressLabel(progress?: RunProgress | null): {
  primary: string;
  stage: string;
  pct: number | null;
} {
  if (!progress) {
    return { primary: 'Running…', stage: '', pct: null };
  }
  const hasCounts =
    typeof progress.completed === 'number' &&
    typeof progress.total === 'number' &&
    progress.total > 0;
  const pct =
    typeof progress.pct === 'number' && Number.isFinite(progress.pct)
      ? Math.max(0, Math.min(100, progress.pct))
      : hasCounts
        ? Math.max(0, Math.min(100, (100 * (progress.completed as number)) / (progress.total as number)))
        : null;

  const parts: string[] = [];
  if (hasCounts) {
    parts.push(`${progress.completed}/${progress.total}`);
  }
  if (pct !== null) {
    parts.push(`${Math.round(pct)}%`);
  } else {
    parts.push('Running');
  }
  const elapsed = formatElapsedShort(progress.elapsed_seconds);
  if (elapsed) {
    parts.push(elapsed);
  }
  return {
    primary: parts.join(' · '),
    stage: (progress.stage ?? '').trim(),
    pct,
  };
}

interface ComputeMatrixViewProps {
  studies: StudySummary[];
  studyCounts: { active: number; pinned: number; archived: number; all: number; total_runs: number };
  studyFilter: 'active' | 'pinned' | 'archived';
  onChangeFilter: (filter: 'active' | 'pinned' | 'archived') => void;
  selectedStudyId: string | null;
  onSelectStudy: (studyId: string) => void;
  studyDetail: StudyDetail | null;
  studyDetailLoading?: boolean;
  clusterStatus: ClusterStatusData | null;
  transport: WorkbenchTransport;
  onRefreshAll: () => Promise<void>;
  onPollCluster: () => Promise<void>;
  onResetBreaker: (cluster: string) => Promise<void>;
  onTogglePin: (studyId: string) => Promise<void>;
  onToggleArchive: (studyId: string) => Promise<void>;
}

type StudySubTab = 'overview' | 'explore' | 'heatmap' | 'stepper' | 'diff' | 'data' | 'custom';

const ACTIVE_JOB_STATES = new Set([
  'running',
  'pending',
  'queued',
  'completing',
  'failed',
  'timeout',
  'out_of_memory',
]);

export function ComputeMatrixView({
  studies,
  studyCounts,
  studyFilter,
  onChangeFilter,
  selectedStudyId,
  onSelectStudy,
  studyDetail,
  studyDetailLoading = false,
  clusterStatus,
  transport,
  onRefreshAll,
  onResetBreaker,
  onTogglePin,
  onToggleArchive,
}: ComputeMatrixViewProps) {
  const [subTab, setSubTab] = useState<StudySubTab>('overview');
  const [overviewSection, setOverviewSection] = useState<'figures' | 'views'>('figures');
  const [exploreSource, setExploreSource] = useState<'auto' | 'hdf5' | 'runs'>('auto');
  const [heatmapSource, setHeatmapSource] = useState<'auto' | 'hdf5' | 'runs'>('auto');
  const [stepperSource, setStepperSource] = useState<'auto' | 'hdf5' | 'runs'>('auto');
  const [stepperAxisIdx, setStepperAxisIdx] = useState(0);
  const [stepIdx, setStepIdx] = useState(0);
  const [stepperPins, setStepperPins] = useState<Record<string, string>>({});
  const [mutatingStudy, setMutatingStudy] = useState(false);

  const [compareFigPaths, setCompareFigPaths] = useState<string[]>([]);
  const [lightboxFig, setLightboxFig] = useState<{ path: string; name: string; src: string } | null>(
    null,
  );

  const [exploreXKey, setExploreXKey] = useState<string>('');
  const [exploreYKeys, setExploreYKeys] = useState<string[]>([]);
  const [exploreColorBy, setExploreColorBy] = useState<string>('');
  const [explorePins, setExplorePins] = useState<Record<string, string>>({});
  const [exploreXScale, setExploreXScale] = useState<AxisScale>('linear');
  const [exploreYScale, setExploreYScale] = useState<AxisScale>('linear');
  const [exploreSaveNotice, setExploreSaveNotice] = useState<string | null>(null);

  const [browseDataPath, setBrowseDataPath] = useState<string | null>(null);
  const [inspectedRunId, setInspectedRunId] = useState<string | null>(null);

  const studyAxes = useMemo(() => deriveStudyAxes(studyDetail), [studyDetail]);

  const rankedObservables = useMemo(() => {
    if (!studyDetail) return [];
    const keys = new Set<string>(studyDetail.changed_columns?.observables ?? []);
    for (const r of studyDetail.runs ?? []) {
      for (const [k, v] of Object.entries(r.all_observables ?? r.observables)) {
        if (typeof v === 'number' && Number.isFinite(v)) keys.add(k);
      }
    }
    return rankObservableKeys(Array.from(keys), studyDetail.headline_observable);
  }, [studyDetail]);

  useEffect(() => {
    setOverviewSection('figures');
    setExploreSource('auto');
    setHeatmapSource('auto');
    setStepperSource('auto');
    setStepperAxisIdx(0);
    setStepIdx(0);
    setStepperPins({});
    setCompareFigPaths([]);
    setLightboxFig(null);
    setInspectedRunId(null);
    setBrowseDataPath(null);
    setExploreSaveNotice(null);
    setExplorePins({});
    setExploreXScale('linear');
    setExploreYScale('linear');
    const defaultX = studyAxes.find((a) => a.is_numeric) ?? studyAxes[0];
    const remainingAxes = studyAxes.filter((a) => a.key !== defaultX?.key);
    const defaultSeries =
      remainingAxes.find((a) => !a.is_numeric) ?? remainingAxes[0] ?? null;
    setExploreXKey(defaultX?.key ?? '');
    setExploreYKeys(rankedObservables[0] ? [rankedObservables[0]] : []);
    setExploreColorBy(defaultSeries?.key ?? '');
  }, [studyDetail?.study_id, studyAxes, rankedObservables]);

  useEffect(() => {
    if (!lightboxFig) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') setLightboxFig(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [lightboxFig]);

  const stepperAxes = studyDetail?.stepper_axes ?? [];
  const activeAxis = stepperAxes[stepperAxisIdx] ?? stepperAxes[0] ?? null;
  const activeStep = activeAxis?.steps[stepIdx] ?? activeAxis?.steps[0] ?? null;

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

  const allDataFiles = useMemo<DataFileRef[]>(() => {
    if (!studyDetail) return [];
    if (Array.isArray(studyDetail.data_files) && studyDetail.data_files.length > 0) {
      return studyDetail.data_files;
    }
    return h5Files.map((h5) => ({
      path: h5.path,
      name: h5.name || basenameOf(h5.path),
      format: 'hdf5',
      datasets: h5.datasets,
      vscode_uri: h5.vscode_uri,
    }));
  }, [studyDetail, h5Files]);

  const nonH5DataFiles = useMemo(
    () => allDataFiles.filter((f) => f.format !== 'hdf5'),
    [allDataFiles],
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

  const compareGalleryPair = useMemo(
    () =>
      compareFigPaths
        .map((p) => galleryItems.find((g) => g.path === p))
        .filter(
          (g): g is { path: string; name: string; runCount: number; src: string } => Boolean(g),
        ),
    [compareFigPaths, galleryItems],
  );

  const constantEntries = useMemo(
    () => Object.entries(studyDetail?.constant_params ?? {}),
    [studyDetail],
  );

  const { scalarConstantEntries, nestedConstantEntries } = useMemo(() => {
    const scalars: Array<[string, unknown]> = [];
    const nested: Array<[string, unknown]> = [];
    for (const entry of constantEntries) {
      const [, val] = entry;
      const isComplexVal =
        Array.isArray(val) ||
        (val !== null && typeof val === 'object') ||
        (typeof val === 'string' && val.length > 36);
      if (isComplexVal) {
        nested.push(entry);
      } else {
        scalars.push(entry);
      }
    }
    return { scalarConstantEntries: scalars, nestedConstantEntries: nested };
  }, [constantEntries]);

  const varyingEntries = useMemo(
    () => Object.entries(studyDetail?.varying_params ?? {}),
    [studyDetail],
  );

  const stepperExtraAxes = useMemo(() => {
    if (!activeAxis) return [];
    const cleanActive = activeAxis.axis.startsWith('num.')
      ? activeAxis.axis.slice(4)
      : activeAxis.axis;
    return studyAxes.filter(
      (a) => a.key !== activeAxis.axis && a.clean_key !== cleanActive,
    );
  }, [activeAxis, studyAxes]);

  const effectiveStepperPins = useMemo(() => {
    const out: Record<string, string> = {};
    for (const ax of stepperExtraAxes) {
      if (ax.key in stepperPins) {
        out[ax.key] = stepperPins[ax.key];
      } else {
        out[ax.key] = ax.values.length > 0 ? axisValueKey(ax.values[0]) : '__all__';
      }
    }
    return out;
  }, [stepperExtraAxes, stepperPins]);

  const activeStepRuns = useMemo<StudyRunRow[]>(() => {
    if (!studyDetail || !activeAxis || !activeStep) return [];
    const stepKey = axisValueKey(activeStep.value);
    const matchingStep = studyDetail.runs.filter(
      (r) => axisValueKey(getRunAxisValue(r, activeAxis.axis)) === stepKey,
    );
    if (stepperExtraAxes.length === 0) return matchingStep;

    const pinned = matchingStep.filter((r) =>
      stepperExtraAxes.every((ax) => {
        const pin = effectiveStepperPins[ax.key];
        if (!pin || pin === '__all__') return true;
        return axisValueKey(getRunAxisValue(r, ax.key)) === pin;
      }),
    );
    return pinned;
  }, [studyDetail, activeAxis, activeStep, stepperExtraAxes, effectiveStepperPins]);

  const stepperDisplayObservables = useMemo(() => {
    if (!activeStep) return {} as Record<string, number>;
    if (activeStepRuns.length === 0) return studyDetail?.runs.length ? {} : activeStep.observables;
    const obsKeys = rankObservableKeys(
      Object.keys(activeStep.observables).length > 0
        ? Object.keys(activeStep.observables)
        : rankedObservables,
      studyDetail?.headline_observable,
    );
    const out: Record<string, number> = {};
    for (const ok of obsKeys) {
      const nums = activeStepRuns
        .map((r) => getRunObservableValue(r, ok))
        .filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
      if (nums.length > 0) {
        out[ok] = nums.reduce((a, b) => a + b, 0) / nums.length;
      }
    }
    return out;
  }, [activeStep, activeStepRuns, rankedObservables, studyDetail?.headline_observable, studyDetail?.runs.length]);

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
    for (const ok of Object.keys(stepperDisplayObservables)) {
      map.set(
        ok,
        inferUniformDecimals(
          activeAxis.steps.map((s) => s.observables[ok]),
          4,
        ),
      );
    }
    return map;
  }, [activeAxis, stepperDisplayObservables]);

  const exploreExtraAxes = useMemo(
    () => studyAxes.filter((a) => a.key !== exploreXKey && a.key !== exploreColorBy),
    [studyAxes, exploreXKey, exploreColorBy],
  );

  const effectiveExplorePins = useMemo(() => {
    const out: Record<string, string> = {};
    for (const ax of exploreExtraAxes) {
      out[ax.key] =
        ax.key in explorePins
          ? explorePins[ax.key]
          : ax.values.length > 0
            ? axisValueKey(ax.values[0])
            : '__all__';
    }
    return out;
  }, [exploreExtraAxes, explorePins]);

  const exploreSeries = useMemo<ChartSeries[]>(() => {
    if (!studyDetail || !exploreXKey || exploreYKeys.length === 0) return [];
    const filtered = studyDetail.runs.filter((r) =>
      exploreExtraAxes.every((ax) => {
        const pin = effectiveExplorePins[ax.key];
        if (!pin || pin === '__all__') return true;
        return axisValueKey(getRunAxisValue(r, ax.key)) === pin;
      }),
    );

    const out: ChartSeries[] = [];
    if (exploreColorBy) {
      const groups = new Map<string, { display: string; runs: StudyRunRow[] }>();
      for (const r of filtered) {
        const gv = getRunAxisValue(r, exploreColorBy);
        const gk = axisValueKey(gv);
        const cur = groups.get(gk);
        if (cur) cur.runs.push(r);
        else {
          groups.set(gk, {
            display: `${humanizePhysicsKey(exploreColorBy, paramLabels)} = ${humanizeRegimeValue(gv)}`,
            runs: [r],
          });
        }
      }
      for (const yk of exploreYKeys) {
        for (const grp of groups.values()) {
          const xs: Array<number | string> = [];
          const ys: Array<number | null> = [];
          const runIds: Array<string | null> = [];
          const healths: Array<string | null> = [];
          for (const r of grp.runs) {
            const xv = getRunAxisValue(r, exploreXKey);
            const yv = getRunObservableValue(r, yk);
            if (xv === undefined || xv === null) continue;
            xs.push(typeof xv === 'number' ? xv : String(xv));
            ys.push(typeof yv === 'number' && Number.isFinite(yv) ? yv : null);
            runIds.push(r.run_id);
            healths.push(r.health);
          }
          const lbl =
            exploreYKeys.length > 1
              ? `${humanizePhysicsKey(yk, obsLabels)} · ${grp.display}`
              : grp.display;
          out.push({ label: lbl, x: xs, y: ys, mode: 'both', runIds, healths });
        }
      }
    } else {
      for (const yk of exploreYKeys) {
        const xs: Array<number | string> = [];
        const ys: Array<number | null> = [];
        const runIds: Array<string | null> = [];
        const healths: Array<string | null> = [];
        for (const r of filtered) {
          const xv = getRunAxisValue(r, exploreXKey);
          const yv = getRunObservableValue(r, yk);
          if (xv === undefined || xv === null) continue;
          xs.push(typeof xv === 'number' ? xv : String(xv));
          ys.push(typeof yv === 'number' && Number.isFinite(yv) ? yv : null);
          runIds.push(r.run_id);
          healths.push(r.health);
        }
        out.push({
          label: humanizePhysicsKey(yk, obsLabels),
          x: xs,
          y: ys,
          mode: 'both',
          runIds,
          healths,
        });
      }
    }
    return out;
  }, [
    studyDetail,
    exploreXKey,
    exploreYKeys,
    exploreColorBy,
    exploreExtraAxes,
    effectiveExplorePins,
    paramLabels,
    obsLabels,
  ]);

  const inspectedRunEntry = useMemo(() => {
    if (!studyDetail || !inspectedRunId) return null;
    const idx = studyDetail.runs.findIndex((r) => r.run_id === inspectedRunId);
    if (idx < 0) return null;
    return { run: studyDetail.runs[idx], idx };
  }, [studyDetail, inspectedRunId]);

  const handleSaveExploreAsView = async () => {
    if (!studyDetail || !exploreXKey || exploreYKeys.length === 0) return;
    const sliceFixed: Record<string, unknown> = {};
    for (const ax of exploreExtraAxes) {
      const pinKey = effectiveExplorePins[ax.key];
      if (!pinKey || pinKey === '__all__') continue;
      const val = ax.values.find((v) => axisValueKey(v) === pinKey);
      if (val !== undefined) sliceFixed[ax.key] = val;
    }
    const yLabel = humanizePhysicsKey(exploreYKeys[0], obsLabels);
    const xLabel = humanizePhysicsKey(exploreXKey, paramLabels);
    const view: StudyViewSpec = {
      id: `explore-${Date.now().toString(36)}`,
      title: `${stripLatexToAccessibleText(yLabel)} vs ${stripLatexToAccessibleText(xLabel)}`,
      kind: 'curve',
      study_match: studyDetail.study_id,
      x: exploreXKey,
      y: exploreYKeys,
      color_by: exploreColorBy || null,
      slice_fixed: sliceFixed,
      x_scale: exploreXScale,
      y_scale: exploreYScale,
    };
    try {
      await transport.call('studies.save_view', { view });
      setExploreSaveNotice('Saved to Custom Views');
      await onRefreshAll();
      window.setTimeout(() => setExploreSaveNotice(null), 2400);
    } catch {
      setExploreSaveNotice('Unable to save view');
      window.setTimeout(() => setExploreSaveNotice(null), 2400);
    }
  };

  const customViews = studyDetail?.custom_views ?? [];
  const customCount = customViews.length + (studyDetail?.inspectors?.length ?? 0);

  const hasRunExplore = studyAxes.length > 0 && rankedObservables.length > 0;
  const hasRunHeatmap = studyAxes.length >= 2 || (studyDetail?.heatmaps?.length ?? 0) > 0;
  const hasRunStepper = stepperAxes.length > 0;
  const hasH5Data =
    h5Files.length > 0 ||
    allDataFiles.some((f) => f.format === 'hdf5' || f.format === 'npz');

  const hdf5Capabilities = useMemo(() => {
    const entries = allDataFiles
      .filter((f) => f.format === 'hdf5' || f.format === 'npz')
      .flatMap((f) => f.entries ?? []);
    const count1D = entries.filter(
      (e) =>
        e.kind === 'array' &&
        ((e.ndim === 1 && !e.is_coordinate) || (e.ndim === 2 && (e.shape[0] ?? 0) <= 8)),
    ).length;
    const count2D = entries.filter((e) => e.kind === 'array' && e.ndim >= 2).length;
    const countND = entries.filter((e) => e.kind === 'array' && e.ndim >= 3).length;
    return { total: entries.length, count1D, count2D, countND };
  }, [allDataFiles]);

  const hasH5Explore = hasH5Data && (hdf5Capabilities.count1D > 0 || hdf5Capabilities.total === 0);
  const hasH5Heatmap = hasH5Data && hdf5Capabilities.count2D > 0;
  const hasH5Stepper = hasH5Data && hdf5Capabilities.countND > 0;

  const hasPhysicalRunAxis = useMemo(
    () => studyAxes.some((a) => a.source === 'physical' && a.values.length >= 2),
    [studyAxes],
  );
  const maxRunAxisLen = useMemo(
    () => studyAxes.reduce((mx, a) => Math.max(mx, a.values.length), 0),
    [studyAxes],
  );

  const hasRichRunHeatmap = useMemo(() => {
    if (!studyDetail || !hasRunHeatmap) return false;
    const axisSourceByKey = new Map<string, 'physical' | 'numerical'>();
    for (const ax of studyAxes) {
      axisSourceByKey.set(ax.key, ax.source);
      if (!axisSourceByKey.has(ax.clean_key)) {
        axisSourceByKey.set(ax.clean_key, ax.source);
      }
    }
    const isPhysicalKey = (k: string) => {
      if (k.startsWith('num.')) return false;
      const src = axisSourceByKey.get(k);
      return src ? src === 'physical' : true;
    };

    const specs = studyDetail.heatmaps ?? [];
    if (specs.length > 0) {
      return specs.some((hm) => {
        const hasPhys = isPhysicalKey(hm.x_label) || isPhysicalKey(hm.y_label);
        const xLen = hm.x_values?.length ?? 0;
        const yLen = hm.y_values?.length ?? 0;
        if (!hasPhys || xLen <= 2 || yLen <= 2) return false;
        const totalCells = xLen * yLen;
        if (totalCells === 0) return false;
        let populated = 0;
        for (const row of hm.grid ?? []) {
          for (const cell of row ?? []) {
            if (typeof cell === 'number' && Number.isFinite(cell)) populated += 1;
          }
        }
        return populated / totalCells >= 0.5;
      });
    }

    if (!hasPhysicalRunAxis || studyAxes.length < 2) return false;
    const wideAxes = studyAxes.filter((a) => a.values.length > 2);
    if (wideAxes.length < 2) return false;
    for (let i = 0; i < wideAxes.length; i++) {
      for (let j = i + 1; j < wideAxes.length; j++) {
        const axA = wideAxes[i];
        const axB = wideAxes[j];
        if (axA.source !== 'physical' && axB.source !== 'physical') continue;
        const totalCells = axA.values.length * axB.values.length;
        if (totalCells === 0) continue;
        const cells = new Set<string>();
        for (const r of studyDetail.runs ?? []) {
          const va = getRunAxisValue(r, axA.key);
          const vb = getRunAxisValue(r, axB.key);
          if (va === undefined || va === null || vb === undefined || vb === null) continue;
          const hasFiniteObs = Object.values(r.all_observables ?? r.observables ?? {}).some(
            (v) => typeof v === 'number' && Number.isFinite(v),
          );
          if (!hasFiniteObs) continue;
          cells.add(`${axisValueKey(va)}\0${axisValueKey(vb)}`);
        }
        if (cells.size / totalCells >= 0.5) return true;
      }
    }
    return false;
  }, [studyDetail, hasRunHeatmap, studyAxes, hasPhysicalRunAxis]);

  const preferH5Explore =
    hasH5Explore &&
    (!hasRunExplore ||
      (!hasPhysicalRunAxis && hdf5Capabilities.count1D > 0) ||
      (maxRunAxisLen <= 2 && hdf5Capabilities.count1D >= 3));
  const preferH5Heatmap = hasH5Heatmap && (!hasRunHeatmap || !hasRichRunHeatmap);
  const preferH5Stepper =
    hasH5Stepper &&
    (!hasRunStepper || (!hasPhysicalRunAxis && hdf5Capabilities.countND > 0));

  const useH5Explore =
    hasH5Explore &&
    (exploreSource === 'hdf5' ||
      (exploreSource === 'auto' && preferH5Explore) ||
      !hasRunExplore);
  const useH5Heatmap =
    hasH5Heatmap &&
    (heatmapSource === 'hdf5' ||
      (heatmapSource === 'auto' && preferH5Heatmap) ||
      !hasRunHeatmap);
  const useH5Stepper =
    hasH5Stepper &&
    (stepperSource === 'hdf5' ||
      (stepperSource === 'auto' && preferH5Stepper) ||
      !hasRunStepper);

  const visibleSubTabs = useMemo(() => {
    const tabs: Array<{ key: StudySubTab; label: string; count: number }> = [
      { key: 'overview', label: 'Overview & Plots', count: galleryItems.length + customViews.length },
    ];
    if (hasRunExplore || hasH5Explore) {
      tabs.push({
        key: 'explore',
        label: 'Explore',
        count: useH5Explore ? hdf5Capabilities.count1D : (studyDetail?.runs.length ?? 0),
      });
    }
    if (hasRunHeatmap || hasH5Heatmap) {
      tabs.push({
        key: 'heatmap',
        label: '2D Heatmap',
        count: useH5Heatmap ? hdf5Capabilities.count2D : (studyDetail?.heatmaps?.length ?? 0),
      });
    }
    if (hasRunStepper || hasH5Stepper) {
      tabs.push({
        key: 'stepper',
        label: 'Slicer / Stepper',
        count: useH5Stepper ? hdf5Capabilities.countND : stepperAxes.length,
      });
    }
    if ((studyDetail?.runs.length ?? 0) > 1 || studies.length > 1) {
      tabs.push({ key: 'diff', label: 'Compare & Diff', count: studyDetail?.runs.length ?? 0 });
    }
    if (allDataFiles.length > 0) {
      tabs.push({ key: 'data', label: 'Data', count: allDataFiles.length });
    }
    if (customCount > 0 || studyAxes.length > 0 || allDataFiles.length > 0) {
      tabs.push({ key: 'custom', label: 'Custom Views', count: customCount });
    }
    return tabs;
  }, [
    galleryItems.length,
    customViews.length,
    hasRunExplore,
    hasRunHeatmap,
    hasRunStepper,
    hasH5Explore,
    hasH5Heatmap,
    hasH5Stepper,
    useH5Explore,
    useH5Heatmap,
    useH5Stepper,
    hdf5Capabilities,
    studyDetail,
    stepperAxes.length,
    studies.length,
    allDataFiles.length,
    customCount,
    studyAxes.length,
  ]);

  const selectedStudySummary = useMemo(
    () => studies.find((s) => s.study_id === selectedStudyId) ?? null,
    [studies, selectedStudyId],
  );
  const effectiveOverviewSection: 'figures' | 'views' =
    galleryItems.length > 0 && customViews.length > 0
      ? overviewSection
      : galleryItems.length > 0
        ? 'figures'
        : 'views';

  useEffect(() => {
    if (!visibleSubTabs.some((t) => t.key === subTab)) {
      setSubTab('overview');
    }
  }, [visibleSubTabs, subTab]);

  const handleDeleteOverviewView = async (viewId: string) => {
    try {
      await transport.call('studies.delete_view', { view_id: viewId });
      await onRefreshAll();
    } catch {
      // Ignore delete error here; full error banner lives in Custom Views tab.
    }
  };

  return (
    <div className="wb-compute-shell">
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
                const badge = resolveStudyBadge(s);
                const isRunning = (s.running_count ?? 0) > 0;
                const isPlannedOnly = (s.planned_count ?? 0) > 0 && (s.planned_count ?? 0) === s.run_count;
                const activeRunCount = Math.max(0, s.run_count - (s.superseded_failed_count ?? 0));
                const displayRunCount = activeRunCount > 0 ? activeRunCount : s.run_count;
                const liveProg = isRunning ? formatLiveProgressLabel(s.live_progress) : null;
                const thumbSrc = transport.resolveImageUrl(
                  s.representative_figure ?? s.figure_items?.[0]?.path ?? null,
                  s.representative_figure_url ?? s.figure_items?.[0]?.full_url ?? null,
                  s.thumbnail_data_uri ?? s.figure_items?.[0]?.data_uri ?? null,
                );

                return (
                  <button
                    key={s.study_id}
                    type="button"
                    className={`wb-study-card ${isSelected ? 'is-selected' : ''} ${
                      isRunning ? 'is-running' : isPlannedOnly ? 'is-planned' : ''
                    }`}
                    data-study-id={s.study_id}
                    aria-pressed={isSelected}
                    onClick={() => onSelectStudy(s.study_id)}
                  >
                    <div className="wb-study-card-top">
                      {badge.spinning ? (
                        <span className="wb-live-ring wb-live-ring-running" aria-hidden="true" />
                      ) : (
                        <span className={`wb-dot wb-dot-health-${badge.tone}`} aria-hidden="true" />
                      )}
                      <span className="wb-study-card-title">
                        <MathText text={displayTitle} inlineOnly />
                      </span>
                      {isRunning && (
                        <span className="wb-study-running-pill">Running</span>
                      )}
                    </div>

                    <div className="wb-study-card-meta">
                      <span className="wb-num">
                        {isPlannedOnly
                          ? 'Planned'
                          : isRunning
                            ? (liveProg?.primary ?? 'Running')
                            : formatRunCount(displayRunCount)}
                      </span>
                      <span className="wb-muted wb-num">
                        {isRunning
                          ? formatRunCount(displayRunCount)
                          : isPlannedOnly
                            ? formatRunCount(s.run_count)
                            : s.converged_count > 0 && badge.label !== 'Passed'
                              ? `${Math.round(s.coverage_pct)}% converged`
                              : badge.label}
                      </span>
                    </div>

                    {isRunning ? (
                      <>
                        <div
                          className="wb-progress-track wb-progress-track-live"
                          role="progressbar"
                          aria-label={`Progress for ${stripLatexToAccessibleText(displayTitle)}`}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-valuenow={liveProg?.pct !== null && liveProg?.pct !== undefined ? Math.round(liveProg.pct) : undefined}
                        >
                          {liveProg && liveProg.pct !== null ? (
                            <div
                              className="wb-progress-fill wb-progress-running"
                              style={{ width: `${Math.max(4, Math.min(100, liveProg.pct))}%` }}
                            />
                          ) : (
                            <div className="wb-progress-fill wb-progress-running wb-progress-indeterminate" />
                          )}
                        </div>
                        {liveProg?.stage && (
                          <div className="wb-study-card-stage wb-truncate" title={liveProg.stage}>
                            {liveProg.stage}
                          </div>
                        )}
                      </>
                    ) : !isPlannedOnly ? (
                      <div className="wb-progress-track" aria-hidden="true">
                        <div
                          className={`wb-progress-fill wb-progress-${badge.tone}`}
                          style={{
                            width: `${Math.max(
                              0,
                              Math.min(100, badge.tone === 'pass' ? 100 : s.coverage_pct),
                            )}%`,
                          }}
                        />
                      </div>
                    ) : null}

                    {headline && (
                      <div className="wb-study-headline wb-num">
                        <MathText text={headline.label} inlineOnly />
                        {headline.valueText && (
                          <span className="wb-study-headline-val"> = {headline.valueText}</span>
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

        <section className="wb-study-main" aria-label="Study details">
          {!studyDetail ? (
            selectedStudyId && studyDetailLoading ? (
              <div className="wb-empty" role="status" aria-live="polite" data-testid="study-loading">
                <span className="wb-live-ring wb-live-ring-running" aria-hidden="true" />
                <p className="wb-empty-title">
                  {selectedStudySummary ? (
                    <>
                      Loading <MathText text={cleanStudyTitle(selectedStudySummary)} inlineOnly />…
                    </>
                  ) : (
                    'Loading study…'
                  )}
                </p>
                <p className="wb-empty-sub">Fetching runs, plots, and attached HDF5 metadata.</p>
              </div>
            ) : (
              <div className="wb-empty">
                <p className="wb-empty-title">Select a study to explore</p>
                <p className="wb-empty-sub">
                  Inspect full-DPI plots, interactive 1D/2D slices, controlled comparisons, raw datasets, and custom views.
                </p>
              </div>
            )
          ) : (
            <>
              <div className="wb-study-header">
                <div className="wb-study-header-text">
                  {(() => {
                    const detailBadge = resolveStudyBadge(studyDetail);
                    const runningN = studyDetail.running_count ?? 0;
                    const plannedN = studyDetail.planned_count ?? 0;
                    const supersededFailedN = studyDetail.superseded_failed_count ?? 0;
                    const activeRunN = Math.max(0, studyDetail.run_count - supersededFailedN);
                    const displayRunN = activeRunN > 0 ? activeRunN : studyDetail.run_count;
                    const finishedN = Math.max(
                      0,
                      studyDetail.run_count - runningN - plannedN - supersededFailedN,
                    );
                    return (
                      <div className="wb-study-header-badges">
                        <span className={`wb-status-pill wb-health-${detailBadge.tone}`}>
                          {detailBadge.spinning ? (
                            <span
                              className="wb-live-ring wb-live-ring-running"
                              aria-hidden="true"
                            />
                          ) : (
                            <span
                              className={`wb-dot wb-dot-health-${detailBadge.tone}`}
                              aria-hidden="true"
                            />
                          )}
                          {detailBadge.label}
                        </span>
                        <span className="wb-meta-tag wb-num">
                          {formatRunCount(displayRunN)}
                        </span>
                        {runningN > 0 && (
                          <span className="wb-meta-tag wb-num">{runningN} running</span>
                        )}
                        {plannedN > 0 && (
                          <span className="wb-meta-tag wb-num">{plannedN} planned</span>
                        )}
                        {finishedN > 0 && (
                          <span className="wb-meta-tag wb-num">
                            {detailBadge.label === 'Passed' && studyDetail.converged_count < finishedN
                              ? studyDetail.converged_count > 0
                                ? `${studyDetail.converged_count}/${finishedN} converged · ${finishedN}/${finishedN} passed`
                                : `${finishedN}/${finishedN} passed`
                              : `${studyDetail.converged_count}/${finishedN} converged`}
                            {(studyDetail.unchecked_count ?? 0) > 0
                              ? ` · ${studyDetail.unchecked_count} unchecked`
                              : ''}
                          </span>
                        )}
                      </div>
                    );
                  })()}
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

              {(studyDetail.running_count ?? 0) > 0 && (() => {
                const liveProg = formatLiveProgressLabel(studyDetail.live_progress);
                return (
                  <div
                    className="wb-live-progress-banner"
                    role="status"
                    aria-live="polite"
                    data-testid="study-live-progress"
                  >
                    <div className="wb-live-progress-head">
                      <span className="wb-live-progress-title">
                        <span className="wb-live-ring wb-live-ring-running" aria-hidden="true" />
                        <span>Simulation in progress</span>
                        {liveProg.stage && (
                          <span className="wb-live-progress-stage">· {liveProg.stage}</span>
                        )}
                      </span>
                      <span className="wb-live-progress-meta wb-num">{liveProg.primary}</span>
                    </div>
                    <div
                      className="wb-progress-track wb-progress-track-banner"
                      role="progressbar"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={liveProg.pct !== null ? Math.round(liveProg.pct) : undefined}
                    >
                      {liveProg.pct !== null ? (
                        <div
                          className="wb-progress-fill wb-progress-running"
                          style={{ width: `${Math.max(4, Math.min(100, liveProg.pct))}%` }}
                        />
                      ) : (
                        <div className="wb-progress-fill wb-progress-running wb-progress-indeterminate" />
                      )}
                    </div>
                  </div>
                );
              })()}

              {(scalarConstantEntries.length > 0 ||
                nestedConstantEntries.length > 0 ||
                (subTab !== 'data' && allDataFiles.length > 0)) && (
                <div className="wb-const-bar">
                  {(scalarConstantEntries.length > 0 || nestedConstantEntries.length > 0) && (
                    <div className="wb-const-group" aria-label="Constant parameters">
                      <span className="wb-const-label">Fixed</span>
                      <div className="wb-const-chips">
                        {scalarConstantEntries.map(([k, v]) => (
                          <span key={k} className="wb-const-chip wb-num">
                            <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                            <span className="wb-const-eq">=</span>
                            <span>{formatNumber(v)}</span>
                          </span>
                        ))}
                        {nestedConstantEntries.length > 0 && (
                          <button
                            type="button"
                            className="wb-const-chip wb-const-more-btn wb-num"
                            title={nestedConstantEntries
                              .map(([k]) => stripLatexToAccessibleText(humanizePhysicsKey(k, paramLabels)))
                              .join(', ')}
                            onClick={() => {
                              const firstRunId = studyDetail.runs[0]?.run_id;
                              if (firstRunId) setInspectedRunId(firstRunId);
                            }}
                          >
                            +{nestedConstantEntries.length} grid{' '}
                            {nestedConstantEntries.length === 1 ? 'param' : 'params'}
                          </button>
                        )}
                      </div>
                    </div>
                  )}

                  {subTab !== 'data' && allDataFiles.length > 0 && (
                    <div className="wb-h5-group" aria-label="Attached data files">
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
                      {nonH5DataFiles.slice(0, 3).map((df) => (
                        <button
                          key={df.path}
                          type="button"
                          className="wb-btn wb-btn-subtle wb-btn-sm"
                          onClick={() => {
                            setBrowseDataPath(df.path);
                            setSubTab('data');
                          }}
                        >
                          <span className="wb-data-fmt-tag">{df.format.toUpperCase()}</span>
                          <span>{df.name || basenameOf(df.path)}</span>
                        </button>
                      ))}
                      <button
                        type="button"
                        className="wb-link-btn"
                        onClick={() => {
                          setBrowseDataPath(allDataFiles[0]?.path ?? null);
                          setSubTab('data');
                        }}
                      >
                        Browse Data
                      </button>
                    </div>
                  )}
                </div>
              )}

              <div className="wb-subtabs" role="tablist" aria-label="Study visualizations">
                {visibleSubTabs.map(({ key, label, count }) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    data-subview={key}
                    aria-selected={subTab === key}
                    className={`wb-subtab ${subTab === key ? 'is-active' : ''}`}
                    onClick={() => setSubTab(key)}
                  >
                    <span>{label}</span>
                    {count > 0 && <span className="wb-subtab-count wb-num">{count}</span>}
                  </button>
                ))}
              </div>

              <div className="wb-study-content-shell">
                <div className="wb-subview-content">
                  {subTab === 'overview' && (
                    <div className="wb-overview-pane">
                      {varyingEntries.length > 0 && (
                        <div className="wb-sweep-axes">
                          {varyingEntries.map(([k, vals]) => {
                            const nums = vals.filter(
                              (v): v is number => typeof v === 'number' && Number.isFinite(v),
                            );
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

                      {compareGalleryPair.length === 2 && (
                        <section className="wb-gallery-compare" aria-label="Side-by-side plot comparison">
                          <div className="wb-pane-toolbar">
                            <span className="wb-section-heading">Side-by-Side Comparison</span>
                            <button
                              type="button"
                              className="wb-btn wb-btn-subtle wb-btn-sm"
                              onClick={() => setCompareFigPaths([])}
                            >
                              Clear comparison
                            </button>
                          </div>
                          <div className="wb-gallery-compare-grid">
                            {compareGalleryPair.map((fig) => (
                              <figure key={`cmp:${fig.path}`} className="wb-gallery-card">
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
                                  <span className="wb-gallery-name wb-truncate">{fig.name}</span>
                                  <div className="wb-figure-actions">
                                    <button
                                      type="button"
                                      className="wb-link-btn"
                                      onClick={(ev) =>
                                        openFigureFile(transport, fig.path, 'split', ev.currentTarget)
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
                                        openFigureFile(transport, fig.path, 'window', ev.currentTarget)
                                      }
                                    >
                                      New window
                                    </button>
                                  </div>
                                </figcaption>
                              </figure>
                            ))}
                          </div>
                        </section>
                      )}

                      {galleryItems.length > 0 && customViews.length > 0 && (
                        <div className="wb-overview-switcher">
                          <div className="wb-segmented" role="group" aria-label="Overview display">
                            <button
                              type="button"
                              className={`wb-segmented-btn ${effectiveOverviewSection === 'figures' ? 'is-active' : ''}`}
                              aria-pressed={effectiveOverviewSection === 'figures'}
                              onClick={() => setOverviewSection('figures')}
                            >
                              Figures ({galleryItems.length})
                            </button>
                            <button
                              type="button"
                              className={`wb-segmented-btn ${effectiveOverviewSection === 'views' ? 'is-active' : ''}`}
                              aria-pressed={effectiveOverviewSection === 'views'}
                              onClick={() => setOverviewSection('views')}
                            >
                              Interactive Views ({customViews.length})
                            </button>
                          </div>
                          {effectiveOverviewSection === 'views' && (
                            <button
                              type="button"
                              className="wb-link-btn"
                              onClick={() => setSubTab('custom')}
                            >
                              Manage Views ({customViews.length})
                            </button>
                          )}
                        </div>
                      )}

                      {hasH5Data && !hasPhysicalRunAxis && customViews.length === 0 && (
                        <div className="wb-overview-hdf5-hint" role="region" aria-label="Interactive HDF5 sweep data">
                          <span className="wb-muted">
                            Sweep arrays live in attached HDF5 outputs ({hdf5Capabilities.total}{' '}
                            {hdf5Capabilities.total === 1 ? 'dataset' : 'datasets'}) — explore physical axes or pin interactive views directly to Overview.
                          </span>
                          <div className="wb-chip-row">
                            {visibleSubTabs.some((t) => t.key === 'explore') && (
                              <button
                                type="button"
                                className="wb-btn wb-btn-subtle wb-btn-sm"
                                onClick={() => setSubTab('explore')}
                              >
                                Explore 1D Curves
                              </button>
                            )}
                            {visibleSubTabs.some((t) => t.key === 'heatmap') && (
                              <button
                                type="button"
                                className="wb-btn wb-btn-subtle wb-btn-sm"
                                onClick={() => setSubTab('heatmap')}
                              >
                                Open 2D Heatmap
                              </button>
                            )}
                            {visibleSubTabs.some((t) => t.key === 'stepper') && (
                              <button
                                type="button"
                                className="wb-btn wb-btn-subtle wb-btn-sm"
                                onClick={() => setSubTab('stepper')}
                              >
                                Slice N-D Array
                              </button>
                            )}
                          </div>
                        </div>
                      )}

                      {galleryItems.length === 0 && customViews.length === 0 ? (
                        <div className="wb-empty wb-empty-compact">
                          {(studyDetail.running_count ?? 0) > 0 ? (
                            <>
                              <p className="wb-empty-title">Simulation running…</p>
                              <p className="wb-empty-sub">
                                Plots, observables, and datasets will appear here automatically once this run completes.
                              </p>
                            </>
                          ) : (studyDetail.planned_count ?? 0) > 0 &&
                            (studyDetail.planned_count ?? 0) === studyDetail.run_count ? (
                            <>
                              <p className="wb-empty-title">Planned study — ready to run</p>
                              <p className="wb-empty-sub">
                                Parameters and scope are registered on the board; results and plots will populate here as execution runs.
                              </p>
                            </>
                          ) : (
                            <>
                              <p className="wb-empty-title">No plots attached to this study yet</p>
                              <p className="wb-empty-sub">
                                Switch to Explore, 2D Heatmap, Data, or Compare &amp; Diff to inspect numerical observables.
                              </p>
                            </>
                          )}
                        </div>
                      ) : effectiveOverviewSection === 'figures' && galleryItems.length > 0 ? (
                        <div className="wb-gallery-grid">
                          {galleryItems.map((fig) => {
                            const isCompared = compareFigPaths.includes(fig.path);
                            return (
                              <figure key={fig.path} className="wb-gallery-card">
                                <div className="wb-gallery-img-wrap">
                                  <button
                                    type="button"
                                    className="wb-figure-zoom-trigger"
                                    aria-label={`Zoom ${fig.name}`}
                                    onClick={() => setLightboxFig(fig)}
                                  >
                                    <div className="wb-figure-mat">
                                      <img
                                        src={fig.src}
                                        alt={fig.name}
                                        className="wb-gallery-img"
                                        loading="eager"
                                      />
                                    </div>
                                  </button>
                                </div>
                                <figcaption className="wb-gallery-cap">
                                  <div className="wb-gallery-cap-meta">
                                    <span className="wb-gallery-name wb-truncate">{fig.name}</span>
                                    <span className="wb-muted wb-num wb-gallery-run-count">
                                      {formatRunCount(fig.runCount)}
                                    </span>
                                  </div>
                                  <div className="wb-gallery-cap-actions">
                                    {galleryItems.length >= 2 && (
                                      <button
                                        type="button"
                                        className={`wb-pill ${isCompared ? 'is-active' : ''}`}
                                        aria-pressed={isCompared}
                                        onClick={() =>
                                          setCompareFigPaths((prev) => {
                                            if (prev.includes(fig.path)) {
                                              return prev.filter((p) => p !== fig.path);
                                            }
                                            return prev.length >= 2
                                              ? [prev[1], fig.path]
                                              : [...prev, fig.path];
                                          })
                                        }
                                      >
                                        {isCompared ? 'Comparing' : 'Compare'}
                                      </button>
                                    )}
                                    <div className="wb-figure-actions">
                                      <button
                                        type="button"
                                        className="wb-link-btn"
                                        onClick={(ev) =>
                                          openFigureFile(transport, fig.path, 'split', ev.currentTarget)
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
                                          openFigureFile(transport, fig.path, 'window', ev.currentTarget)
                                        }
                                      >
                                        New window
                                      </button>
                                    </div>
                                  </div>
                                </figcaption>
                              </figure>
                            );
                          })}
                        </div>
                      ) : customViews.length > 0 ? (
                        <section
                          className="wb-overview-views"
                          aria-label="Interactive study views"
                        >
                          {galleryItems.length === 0 && (
                            <div className="wb-overview-section-head">
                              <h3 className="wb-section-heading">Interactive Views</h3>
                              <button
                                type="button"
                                className="wb-link-btn"
                                onClick={() => setSubTab('custom')}
                              >
                                Manage Views ({customViews.length})
                              </button>
                            </div>
                          )}
                          <div className="wb-custom-views-list">
                            {customViews.map((view) => (
                              <StudyViewCard
                                key={view.id}
                                view={view}
                                studyDetail={studyDetail}
                                transport={transport}
                                onSelectRunId={setInspectedRunId}
                                onDelete={(id) => void handleDeleteOverviewView(id)}
                              />
                            ))}
                          </div>
                        </section>
                      ) : null}
                    </div>
                  )}

                  {subTab === 'explore' && (
                    <div className="wb-explore-pane">
                      {hasH5Explore && hasRunExplore && (
                        <div className="wb-source-switch-bar">
                          <div className="wb-segmented" role="group" aria-label="Explore data source">
                            <button
                              type="button"
                              className={`wb-segmented-btn ${useH5Explore ? 'is-active' : ''}`}
                              aria-pressed={useH5Explore}
                              onClick={() => setExploreSource('hdf5')}
                            >
                              HDF5 Arrays{hdf5Capabilities.count1D > 0 ? ` (${hdf5Capabilities.count1D})` : ''}
                            </button>
                            <button
                              type="button"
                              className={`wb-segmented-btn ${!useH5Explore ? 'is-active' : ''}`}
                              aria-pressed={!useH5Explore}
                              onClick={() => setExploreSource('runs')}
                            >
                              Run Sweep ({studyDetail.runs.length})
                            </button>
                          </div>
                        </div>
                      )}
                      {useH5Explore ? (
                        <DatasetBrowserPane
                          studyDetail={studyDetail}
                          transport={transport}
                          modeFilter="1d"
                          onRefreshStudy={onRefreshAll}
                        />
                      ) : studyAxes.length === 0 || rankedObservables.length === 0 ? (
                        <div className="wb-empty wb-empty-compact">
                          <p className="wb-empty-title">Explore requires at least one varying parameter and observable</p>
                          <p className="wb-empty-sub">
                            Inspect runs directly in Compare &amp; Diff or attach sweep parameters to plot curves.
                          </p>
                        </div>
                      ) : (
                        <>
                          <div className="wb-pane-toolbar">
                            <div className="wb-axis-controls">
                              <label className="wb-inline-select">
                                <span className="wb-inline-select-lbl">X</span>
                                <select
                                  className="wb-select"
                                  aria-label="Explore X axis"
                                  value={exploreXKey}
                                  onChange={(e) => {
                                    const nextX = e.target.value;
                                    setExploreXKey(nextX);
                                    if (exploreColorBy === nextX) setExploreColorBy('');
                                  }}
                                >
                                  {studyAxes.map((ax) => (
                                    <option key={ax.key} value={ax.key}>
                                      {formatLatexForSelectOption(ax.label) || ax.clean_key}
                                    </option>
                                  ))}
                                </select>
                              </label>

                              {studyAxes.length >= 2 && (
                                <label className="wb-inline-select">
                                  <span className="wb-inline-select-lbl">Series</span>
                                  <select
                                    className="wb-select"
                                    aria-label="Group series by axis"
                                    value={exploreColorBy}
                                    onChange={(e) => setExploreColorBy(e.target.value)}
                                  >
                                    <option value="">None</option>
                                    {studyAxes
                                      .filter((ax) => ax.key !== exploreXKey)
                                      .map((ax) => (
                                        <option key={ax.key} value={ax.key}>
                                          {formatLatexForSelectOption(ax.label) || ax.clean_key}
                                        </option>
                                      ))}
                                  </select>
                                </label>
                              )}

                              <button
                                type="button"
                                className={`wb-pill wb-pill-brand ${exploreXScale === 'log' ? 'is-active' : ''}`}
                                aria-pressed={exploreXScale === 'log'}
                                onClick={() =>
                                  setExploreXScale((s) => (s === 'linear' ? 'log' : 'linear'))
                                }
                              >
                                Log X
                              </button>
                              <button
                                type="button"
                                className={`wb-pill wb-pill-brand ${exploreYScale === 'log' ? 'is-active' : ''}`}
                                aria-pressed={exploreYScale === 'log'}
                                onClick={() =>
                                  setExploreYScale((s) => (s === 'linear' ? 'log' : 'linear'))
                                }
                              >
                                Log Y
                              </button>
                            </div>

                            <div className="wb-custom-view-actions">
                              {exploreSaveNotice && (
                                <span className="wb-refresh-done" role="status">
                                  {exploreSaveNotice}
                                </span>
                              )}
                              <button
                                type="button"
                                className="wb-btn wb-btn-subtle wb-btn-sm"
                                onClick={() => void handleSaveExploreAsView()}
                              >
                                Save as Custom View
                              </button>
                            </div>
                          </div>

                          <div className="wb-chip-row" role="group" aria-label="Observables to plot">
                            {rankedObservables.map((ok) => {
                              const active = exploreYKeys.includes(ok);
                              const lbl = humanizePhysicsKey(ok, obsLabels);
                              return (
                                <button
                                  key={ok}
                                  type="button"
                                  className={`wb-pill wb-pill-brand ${active ? 'is-active' : ''}`}
                                  aria-pressed={active}
                                  aria-label={stripLatexToAccessibleText(lbl) || ok}
                                  onClick={() =>
                                    setExploreYKeys((prev) => {
                                      if (prev.includes(ok)) {
                                        return prev.length > 1 ? prev.filter((k) => k !== ok) : prev;
                                      }
                                      return [...prev, ok];
                                    })
                                  }
                                >
                                  <MathText text={lbl} inlineOnly />
                                </button>
                              );
                            })}
                          </div>

                          {exploreExtraAxes.length > 0 && (
                            <div className="wb-nd-pins" role="group" aria-label="Pinned extra dimensions">
                              <span className="wb-nd-pins-label">Slice pins</span>
                              {exploreExtraAxes.map((ax) => (
                                <label key={ax.key} className="wb-nd-pin-item">
                                  <span className="wb-nd-pin-name">
                                    <MathText text={ax.label} inlineOnly />
                                  </span>
                                  <select
                                    className="wb-select wb-select-sm"
                                    aria-label={`Pin ${stripLatexToAccessibleText(ax.label) || ax.clean_key}`}
                                    value={effectiveExplorePins[ax.key] ?? '__all__'}
                                    onChange={(e) =>
                                      setExplorePins((prev) => ({ ...prev, [ax.key]: e.target.value }))
                                    }
                                  >
                                    {ax.values.map((v) => {
                                      const k = axisValueKey(v);
                                      return (
                                        <option key={k} value={k}>
                                          {humanizeRegimeValue(v)}
                                        </option>
                                      );
                                    })}
                                    <option value="__all__">All</option>
                                  </select>
                                </label>
                              ))}
                            </div>
                          )}

                          <InteractiveChart
                            series={exploreSeries}
                            xLabel={humanizePhysicsKey(exploreXKey, paramLabels)}
                            yLabel={
                              exploreYKeys.length === 1
                                ? humanizePhysicsKey(exploreYKeys[0], obsLabels)
                                : 'Observables'
                            }
                            xScale={exploreXScale}
                            yScale={exploreYScale}
                            onSelectRunId={setInspectedRunId}
                          />
                        </>
                      )}
                    </div>
                  )}

                  {subTab === 'heatmap' && (
                    <>
                      {hasH5Heatmap && hasRunHeatmap && (
                        <div className="wb-source-switch-bar">
                          <div className="wb-segmented" role="group" aria-label="Heatmap data source">
                            <button
                              type="button"
                              className={`wb-segmented-btn ${useH5Heatmap ? 'is-active' : ''}`}
                              aria-pressed={useH5Heatmap}
                              onClick={() => setHeatmapSource('hdf5')}
                            >
                              HDF5 Arrays ({hdf5Capabilities.count2D})
                            </button>
                            <button
                              type="button"
                              className={`wb-segmented-btn ${!useH5Heatmap ? 'is-active' : ''}`}
                              aria-pressed={!useH5Heatmap}
                              onClick={() => setHeatmapSource('runs')}
                            >
                              Run Sweep
                            </button>
                          </div>
                        </div>
                      )}
                      {useH5Heatmap ? (
                        <DatasetBrowserPane
                          studyDetail={studyDetail}
                          transport={transport}
                          modeFilter="2d"
                          onRefreshStudy={onRefreshAll}
                        />
                      ) : (
                        <HeatmapExplorer
                          studyDetail={studyDetail}
                          onSelectRunId={setInspectedRunId}
                        />
                      )}
                    </>
                  )}

                  {subTab === 'stepper' && (
                    <div className="wb-stepper-pane">
                      {hasH5Stepper && hasRunStepper && (
                        <div className="wb-source-switch-bar">
                          <div className="wb-segmented" role="group" aria-label="Slicer data source">
                            <button
                              type="button"
                              className={`wb-segmented-btn ${useH5Stepper ? 'is-active' : ''}`}
                              aria-pressed={useH5Stepper}
                              onClick={() => setStepperSource('hdf5')}
                            >
                              HDF5 Arrays ({hdf5Capabilities.countND})
                            </button>
                            <button
                              type="button"
                              className={`wb-segmented-btn ${!useH5Stepper ? 'is-active' : ''}`}
                              aria-pressed={!useH5Stepper}
                              onClick={() => setStepperSource('runs')}
                            >
                              Run Sweep ({stepperAxes.length})
                            </button>
                          </div>
                        </div>
                      )}
                      {useH5Stepper ? (
                        <DatasetBrowserPane
                          studyDetail={studyDetail}
                          transport={transport}
                          modeFilter="nd"
                          onRefreshStudy={onRefreshAll}
                        />
                      ) : !activeAxis || !activeStep ? (
                        <div className="wb-empty wb-empty-compact">
                          <p className="wb-empty-title">No numeric sweep axis available</p>
                          <p className="wb-empty-sub">
                            Slicer / Stepper activates when a study sweeps at least one numeric parameter across multiple values.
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

                          {stepperExtraAxes.length > 0 && (
                            <div className="wb-nd-pins" role="group" aria-label="Pinned extra dimensions">
                              <span className="wb-nd-pins-label">Slice pins</span>
                              {stepperExtraAxes.map((ax) => (
                                <label key={ax.key} className="wb-nd-pin-item">
                                  <span className="wb-nd-pin-name">
                                    <MathText text={ax.label} inlineOnly />
                                  </span>
                                  <select
                                    className="wb-select wb-select-sm"
                                    aria-label={`Pin ${stripLatexToAccessibleText(ax.label) || ax.clean_key}`}
                                    value={effectiveStepperPins[ax.key] ?? '__all__'}
                                    onChange={(e) =>
                                      setStepperPins((prev) => ({
                                        ...prev,
                                        [ax.key]: e.target.value,
                                      }))
                                    }
                                  >
                                    {ax.values.map((v) => {
                                      const k = axisValueKey(v);
                                      return (
                                        <option key={k} value={k}>
                                          {humanizeRegimeValue(v)}
                                        </option>
                                      );
                                    })}
                                    <option value="__all__">All (mean across slice)</option>
                                  </select>
                                </label>
                              ))}
                            </div>
                          )}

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
                                      text={
                                        activeAxis.axis_label ||
                                        humanizePhysicsKey(activeAxis.axis, paramLabels)
                                      }
                                      inlineOnly
                                    />
                                    {' = '}
                                    <strong className="wb-num">
                                      {formatFixedNumber(activeStep.value, stepperAxisDecimals)}
                                    </strong>
                                  </span>
                                  <span className="wb-muted wb-num">
                                    {formatRunCount(
                                      studyDetail.runs.length > 0
                                        ? activeStepRuns.length
                                        : activeStep.run_count,
                                    )}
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

                            {Object.keys(stepperDisplayObservables).length > 0 && (
                              <div className="wb-stepper-obs-row">
                                {rankObservableKeys(
                                  Object.keys(stepperDisplayObservables),
                                  studyDetail.headline_observable,
                                ).map((ok) => (
                                  <div key={ok} className="wb-obs-chip">
                                    <span className="wb-obs-chip-key">
                                      <MathText text={humanizePhysicsKey(ok, obsLabels)} inlineOnly />
                                    </span>
                                    <span className="wb-obs-chip-val wb-num">
                                      {formatFixedNumber(
                                        stepperDisplayObservables[ok],
                                        stepperObsDecimals.get(ok) ?? 4,
                                      )}
                                    </span>
                                  </div>
                                ))}
                              </div>
                            )}

                            {activeStepRuns.length > 0 && (
                              <div className="wb-stepper-run-chips">
                                <span className="wb-muted">Runs:</span>
                                {activeStepRuns.slice(0, 6).map((r, rIdx) => (
                                  <button
                                    key={r.run_id}
                                    type="button"
                                    className={`wb-pill ${inspectedRunId === r.run_id ? 'is-active' : ''}`}
                                    onClick={() => setInspectedRunId(r.run_id)}
                                  >
                                    <span
                                      className={`wb-dot wb-dot-health-${r.health}`}
                                      aria-hidden="true"
                                    />
                                    <MathText text={cleanRunDisplayName(r.name, rIdx)} inlineOnly />
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>

                          {(() => {
                            if (studyDetail.runs.length > 0 && activeStepRuns.length === 0) {
                              return <p role="status">No matching runs for the selected pins.</p>;
                            }
                            const pinnedFig = activeStepRuns.find((r) => r.figures?.length)?.figures?.[0] ?? null;
                            const chosenFig = studyDetail.runs.length > 0 ? pinnedFig : activeStep.figure;
                            const stepImgSrc =
                              studyDetail.runs.length > 0
                                ? transport.resolveImageUrl(pinnedFig, null, null)
                                : pinnedFig && pinnedFig !== activeStep.figure
                                ? transport.resolveImageUrl(pinnedFig, null, null)
                                : transport.resolveImageUrl(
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
                                      alt={chosenFig ? basenameOf(chosenFig) : 'Step plot'}
                                      className="wb-stepper-img"
                                      loading="eager"
                                    />
                                  </div>
                                </div>
                                {chosenFig && (
                                  <figcaption className="wb-gallery-cap">
                                    <span className="wb-truncate">{basenameOf(chosenFig)}</span>
                                    <div className="wb-figure-actions">
                                      <button
                                        type="button"
                                        className="wb-link-btn"
                                        onClick={(ev) =>
                                          openFigureFile(transport, chosenFig, 'split', ev.currentTarget)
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
                                          openFigureFile(transport, chosenFig, 'window', ev.currentTarget)
                                        }
                                      >
                                        New window
                                      </button>
                                    </div>
                                  </figcaption>
                                )}
                              </figure>
                            );
                          })()}
                        </>
                      )}
                    </div>
                  )}

                  {subTab === 'diff' && (
                    <ComparisonPane
                      studyDetail={studyDetail}
                      studies={studies}
                      transport={transport}
                      onSelectRunId={setInspectedRunId}
                    />
                  )}

                  {subTab === 'data' && (
                    <DatasetBrowserPane
                      studyDetail={studyDetail}
                      transport={transport}
                      initialFilePath={browseDataPath}
                      onRefreshStudy={onRefreshAll}
                    />
                  )}

                  {subTab === 'custom' && (
                    <CustomViewsPane
                      studyDetail={studyDetail}
                      transport={transport}
                      onRefreshStudy={onRefreshAll}
                      onSelectRunId={setInspectedRunId}
                    />
                  )}
                </div>

                {inspectedRunEntry && (
                  <RunInspectorDrawer
                    run={inspectedRunEntry.run}
                    runIndex={inspectedRunEntry.idx}
                    studyDetail={studyDetail}
                    transport={transport}
                    onClose={() => setInspectedRunId(null)}
                    onBrowseDataFile={(path) => {
                      setBrowseDataPath(path);
                      setSubTab('data');
                    }}
                  />
                )}
              </div>
            </>
          )}
        </section>
      </div>

      {lightboxFig && (
        <div
          className="wb-lightbox-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label={`Zoomed figure: ${lightboxFig.name}`}
          onClick={() => setLightboxFig(null)}
        >
          <div className="wb-lightbox-card" onClick={(ev) => ev.stopPropagation()}>
            <div className="wb-lightbox-head">
              <span className="wb-gallery-name wb-truncate">{lightboxFig.name}</span>
              <div className="wb-custom-view-actions">
                <button
                  type="button"
                  className="wb-link-btn"
                  onClick={(ev) =>
                    openFigureFile(transport, lightboxFig.path, 'split', ev.currentTarget)
                  }
                >
                  Open split
                </button>
                <span className="wb-figure-action-sep" aria-hidden="true">
                  ·
                </span>
                <button
                  type="button"
                  className="wb-link-btn"
                  onClick={(ev) =>
                    openFigureFile(transport, lightboxFig.path, 'window', ev.currentTarget)
                  }
                >
                  New window
                </button>
                <button
                  type="button"
                  className="wb-icon-btn"
                  aria-label="Close figure zoom"
                  onClick={() => setLightboxFig(null)}
                >
                  ✕
                </button>
              </div>
            </div>
            <div className="wb-lightbox-body">
              <div className="wb-figure-mat">
                <img
                  src={lightboxFig.src}
                  alt={lightboxFig.name}
                  className="wb-lightbox-img"
                />
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
