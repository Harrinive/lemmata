import '../styles/compute-matrix.css';

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from 'react';
import { createPortal } from 'react-dom';

import { resolveFigureCaption } from '../figureCaption';
import {
  basenameOf,
  cleanStudyTitle,
  dedupeH5Files,
  formatClusterTitle,
  formatJobState,
  formatLatexForSelectOption,
  formatNumber,
  formatRunCount,
  humanizeFigureTitle,
  humanizePhysicsKey,
  humanizeRegimeValue,
  isZeroElapsed,
  rankObservableKeys,
  sanitizeDisplayText,
} from '../physicsFormat';
import type {
  AxisScale,
  ClusterStatusData,
  ComputeSubTab,
  DataFileRef,
  RunProgress,
  StudyDetail,
  StudyRunRow,
  StudySummary,
  StudyViewSpec,
  WorkbenchTransport,
} from '../types';
import { ExpandedSlideView } from './ExpandedSlideView';
import { MathText, stripLatexToAccessibleText } from './MathText';
import { openFigureFile } from '../transport';
import { ComparisonPane } from './compute/ComparisonPane';
import { StudyInspectorsSection, StudyViewCard } from './compute/CustomViewsPane';
import { DatasetBrowserPane } from './compute/DatasetBrowserPane';
import { useFloatingPresence, useRetainedValue } from './compute/floatingPresence';
import {
  axisValueKey,
  deriveStudyAxes,
  getRunAxisValue,
  getRunObservableValue,
  HeatmapExplorer,
  type HeatmapReadout,
} from './compute/HeatmapExplorer';
import {
  type ChartHoverReadout,
  type ChartSeries,
  InteractiveChart,
} from './compute/InteractiveChart';
import { healthLabel, RunInspectorDrawer } from './compute/RunInspectorDrawer';

interface StudyBadgeInfo {
  label: string;
  tone: 'running' | 'planned' | 'pass' | 'warn' | 'fail' | 'unverified';
  spinning: boolean;
}

const STUDIES_WIDTH_STORAGE_KEY = 'lemmata-cm-studies-width';
const STUDIES_MIN_WIDTH = 220;
const STUDIES_MAX_WIDTH = 440;
const STUDIES_DEFAULT_WIDTH = 272;

const INSPECTOR_WIDTH_STORAGE_KEY = 'lemmata-cm-inspector-width';
const INSPECTOR_MIN_WIDTH = 300;
const INSPECTOR_MAX_WIDTH = 560;
const INSPECTOR_DEFAULT_WIDTH = 390;

function readStoredWidth(key: string, min: number, max: number, fallback: number): number {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return fallback;
    const parsed = Number(raw);
    if (Number.isFinite(parsed)) {
      return Math.max(min, Math.min(max, Math.round(parsed)));
    }
  } catch {
    // Ignore restricted storage.
  }
  return fallback;
}

function isSupersededRunRow(run: StudyRunRow, study?: StudyDetail | null): boolean {
  if (run.superseded || run.superseded_wrapper || run.superseded_failed) return true;
  const status = (run.status ?? '').toLowerCase();
  const health = (run.health ?? '').toLowerCase();
  if (
    (status === 'failed' || status === 'crashed' || health === 'fail') &&
    (study?.superseded_failed_count ?? 0) > 0 &&
    (study?.overall_health === 'pass' || (study?.passed_count ?? 0) > 0)
  ) {
    return true;
  }
  if (
    (study?.superseded_wrapper_count ?? 0) > 0 &&
    status === 'success' &&
    (health === 'unverified' || health === 'unchecked' || health === '') &&
    Object.keys(run.all_params ?? run.params ?? {}).length === 0 &&
    Object.keys(run.all_observables ?? run.observables ?? {}).length === 0 &&
    (run.health_checks?.length ?? 0) === 0
  ) {
    return true;
  }
  return false;
}

function computeEffectiveRunCount(study: StudySummary | StudyDetail): number {
  if (
    typeof study.effective_run_count === 'number' &&
    Number.isFinite(study.effective_run_count)
  ) {
    return Math.max(0, study.effective_run_count);
  }
  const total = study.run_count ?? ('runs' in study ? study.runs.length : 0);
  const supersededWrappers = study.superseded_wrapper_count ?? 0;
  const supersededFailed = study.superseded_failed_count ?? 0;
  if (supersededWrappers > 0 || supersededFailed > 0) {
    return Math.max(0, total - supersededWrappers - supersededFailed);
  }
  if ('runs' in study && Array.isArray(study.runs) && study.runs.length > 0) {
    return study.runs.filter((r) => !isSupersededRunRow(r, study)).length;
  }
  return total;
}

function selectPrimaryVerifiedRun(studyDetail: StudyDetail): StudyRunRow | null {
  const runs = studyDetail.runs ?? [];
  if (runs.length === 0) return null;
  const nonSuperseded = runs.filter((r) => !isSupersededRunRow(r, studyDetail));
  const pool = nonSuperseded.length > 0 ? nonSuperseded : runs;
  const score = (r: StudyRunRow): number => {
    let s = 0;
    const st = (r.status ?? '').toLowerCase();
    const h = (r.health ?? '').toLowerCase();
    if (st === 'success') s += 100;
    if (h === 'pass') s += 60;
    else if (h === 'warn') s += 20;
    else if (h === 'fail') s -= 100;
    if ((r.health_checks?.length ?? 0) > 0) s += 30;
    if (Object.keys(r.all_params ?? r.params ?? {}).length > 0) s += 15;
    if (Object.keys(r.all_observables ?? r.observables ?? {}).length > 0) s += 15;
    if ((r.data_files?.length ?? 0) > 0) s += 10;
    return s;
  };
  let best = pool[0];
  let bestScore = score(best);
  for (let i = 1; i < pool.length; i++) {
    const sc = score(pool[i]);
    if (sc >= bestScore) {
      best = pool[i];
      bestScore = sc;
    }
  }
  return best;
}

function resolveStudyBadge(study: StudySummary): StudyBadgeInfo {
  const running = study.running_count ?? 0;
  const planned = study.planned_count ?? 0;
  const rawFailed = study.failed_count ?? 0;
  const supersededFailed = study.superseded_failed_count ?? 0;
  const supersededWrappers = study.superseded_wrapper_count ?? 0;
  const activeFailed = Math.max(0, rawFailed - supersededFailed);
  const warned = study.warned_count ?? 0;
  const converged = study.converged_count ?? 0;
  const unchecked = study.unchecked_count ?? 0;
  const total = study.run_count ?? 0;
  const activeTotal = Math.max(0, total - supersededFailed - supersededWrappers);
  const activeCompleted = Math.max(
    0,
    total - planned - running - supersededFailed - supersededWrappers,
  );
  const passedCount = study.passed_count;

  const covPct =
    typeof study.coverage_pct === 'number' && Number.isFinite(study.coverage_pct)
      ? study.coverage_pct
      : null;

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
  if (converged > 0 && (converged >= Math.max(1, activeCompleted) || (covPct !== null && covPct >= 100))) {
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
        ? Math.max(
            0,
            Math.min(100, (100 * (progress.completed as number)) / (progress.total as number)),
          )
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
  requestedSubTab?: { subTab: ComputeSubTab; seq: number } | null;
  onOpenClaim?: (claimId: string) => void;
  studyDetail: StudyDetail | null;
  studyDetailLoading?: boolean;
  clusterStatus: ClusterStatusData | null;
  transport: WorkbenchTransport;
  headerLeftSlot?: HTMLDivElement | null;
  headerActionSlot?: HTMLDivElement | null;
  onRefreshAll: () => Promise<void>;
  onPollCluster: () => Promise<void>;
  onResetBreaker: (cluster: string) => Promise<void>;
  onTogglePin: (studyId: string) => Promise<void>;
  onToggleArchive: (studyId: string) => Promise<void>;
}

type SweepMode = 'curve' | 'heatmap';
type SweepLiveReadout = HeatmapReadout | ChartHoverReadout;

const MAX_FIXED_PHYSICAL_CHIPS = 5;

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
  requestedSubTab = null,
  onOpenClaim,
  studyDetail,
  studyDetailLoading = false,
  clusterStatus,
  transport,
  headerLeftSlot = null,
  headerActionSlot = null,
  onRefreshAll,
  onResetBreaker,
  onTogglePin,
  onToggleArchive,
}: ComputeMatrixViewProps) {
  const shellRef = useRef<HTMLDivElement | null>(null);
  const [studiesOpen, setStudiesOpen] = useState(false);
  const studiesPresence = useFloatingPresence(studiesOpen, 135);

  const [isNarrowViewport, setIsNarrowViewport] = useState<boolean>(() =>
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(max-width: 899px)').matches
      : false,
  );
  const [studiesWidth, setStudiesWidth] = useState<number>(() =>
    readStoredWidth(STUDIES_WIDTH_STORAGE_KEY, STUDIES_MIN_WIDTH, STUDIES_MAX_WIDTH, STUDIES_DEFAULT_WIDTH),
  );
  const [inspectorWidth, setInspectorWidth] = useState<number>(() =>
    readStoredWidth(INSPECTOR_WIDTH_STORAGE_KEY, INSPECTOR_MIN_WIDTH, INSPECTOR_MAX_WIDTH, INSPECTOR_DEFAULT_WIDTH),
  );
  const [resizingPane, setResizingPane] = useState<'studies' | 'inspector' | null>(null);

  const [subTab, setSubTab] = useState<ComputeSubTab>('overview');
  const lastDefaultedStudyIdRef = useRef<string | null>(null);
  const [sweepMode, setSweepMode] = useState<SweepMode>('curve');
  const [sweepReadout, setSweepReadout] = useState<SweepLiveReadout | null>(null);
  const [mutatingStudy, setMutatingStudy] = useState(false);

  const [compareFigPaths, setCompareFigPaths] = useState<string[]>([]);
  const [compareGalleryOpen, setCompareGalleryOpen] = useState(false);
  const [selectedStudyIds, setSelectedStudyIds] = useState<string[]>([]);
  const lastStudyAnchorRef = useRef<string | null>(null);
  const [compareStudyRequest, setCompareStudyRequest] = useState<{
    studyId: string;
    seq: number;
  } | null>(null);
  const compareStudySeqRef = useRef(0);
  const [lightboxFig, setLightboxFig] = useState<{
    path: string;
    name: string;
    displayTitle: string;
    caption?: string;
    src: string;
  } | null>(null);

  const [openParamPopover, setOpenParamPopover] = useState<'more' | 'numerical' | null>(null);
  const [singleRunPopoverOpen, setSingleRunPopoverOpen] = useState(false);
  const [provenanceAnchorPos, setProvenanceAnchorPos] = useState<{ top: number; right: number } | null>(null);
  const moreParamPresence = useFloatingPresence(openParamPopover === 'more', 115);
  const numParamPresence = useFloatingPresence(openParamPopover === 'numerical', 115);
  const provenancePresence = useFloatingPresence(singleRunPopoverOpen, 115);
  const paramBarRef = useRef<HTMLDivElement | null>(null);
  const provenanceBtnRef = useRef<HTMLButtonElement | null>(null);
  const provenancePopoverRef = useRef<HTMLDivElement | null>(null);

  const [toast, setToast] = useState<{
    id: number;
    message: string;
    tone: 'neutral' | 'ok' | 'warn';
    action?: { label: string; onClick: () => void | Promise<void> };
  } | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const toastSeqRef = useRef(0);

  const [exploreXKey, setExploreXKey] = useState<string>('');
  const [exploreYKeys, setExploreYKeys] = useState<string[]>([]);
  const [exploreColorBy, setExploreColorBy] = useState<string>('');
  const [explorePins, setExplorePins] = useState<Record<string, string>>({});
  const [exploreXScale, setExploreXScale] = useState<AxisScale>('linear');
  const [exploreYScale, setExploreYScale] = useState<AxisScale>('linear');
  const [exploreSaveNotice, setExploreSaveNotice] = useState<string | null>(null);

  const [browseDataPath, setBrowseDataPath] = useState<string | null>(null);
  const [inspectedRunId, setInspectedRunId] = useState<string | null>(null);

  const isDockedLayout = !isNarrowViewport;

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia('(max-width: 899px)');
    const onChange = () => setIsNarrowViewport(mq.matches);
    onChange();
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  const persistPaneWidth = useCallback((pane: 'studies' | 'inspector', rawWidth: number) => {
    if (pane === 'studies') {
      const clamped = Math.max(STUDIES_MIN_WIDTH, Math.min(STUDIES_MAX_WIDTH, Math.round(rawWidth)));
      setStudiesWidth(clamped);
      try {
        window.localStorage.setItem(STUDIES_WIDTH_STORAGE_KEY, String(clamped));
      } catch {
        // Ignore storage failures.
      }
    } else {
      const clamped = Math.max(INSPECTOR_MIN_WIDTH, Math.min(INSPECTOR_MAX_WIDTH, Math.round(rawWidth)));
      setInspectorWidth(clamped);
      try {
        window.localStorage.setItem(INSPECTOR_WIDTH_STORAGE_KEY, String(clamped));
      } catch {
        // Ignore storage failures.
      }
    }
  }, []);

  const handlePaneResizeStart = useCallback(
    (pane: 'studies' | 'inspector', ev: ReactPointerEvent<HTMLDivElement>) => {
      ev.preventDefault();
      const startX = ev.clientX;
      const startWidth = pane === 'studies' ? studiesWidth : inspectorWidth;
      const minW = pane === 'studies' ? STUDIES_MIN_WIDTH : INSPECTOR_MIN_WIDTH;
      const maxW = pane === 'studies' ? STUDIES_MAX_WIDTH : INSPECTOR_MAX_WIDTH;
      const sign = pane === 'studies' ? 1 : -1;

      setResizingPane(pane);
      const prevCursor = document.body.style.cursor;
      const prevSelect = document.body.style.userSelect;
      document.body.style.cursor = 'col-resize';
      document.body.style.userSelect = 'none';

      const onMove = (moveEv: PointerEvent) => {
        const nextW = Math.max(minW, Math.min(maxW, Math.round(startWidth + (moveEv.clientX - startX) * sign)));
        if (pane === 'studies') setStudiesWidth(nextW);
        else setInspectorWidth(nextW);
      };
      const onUp = (upEv: PointerEvent) => {
        persistPaneWidth(pane, startWidth + (upEv.clientX - startX) * sign);
        setResizingPane(null);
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
    [studiesWidth, inspectorWidth, persistPaneWidth],
  );

  const handlePaneResizeKeyDown = useCallback(
    (pane: 'studies' | 'inspector', ev: ReactKeyboardEvent<HTMLDivElement>) => {
      const sign = pane === 'studies' ? 1 : -1;
      const cur = pane === 'studies' ? studiesWidth : inspectorWidth;
      if (ev.key === 'ArrowLeft') {
        ev.preventDefault();
        persistPaneWidth(pane, cur - 16 * sign);
      } else if (ev.key === 'ArrowRight') {
        ev.preventDefault();
        persistPaneWidth(pane, cur + 16 * sign);
      }
    },
    [studiesWidth, inspectorWidth, persistPaneWidth],
  );

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  const showToast = useCallback(
    (
      message: string,
      tone: 'neutral' | 'ok' | 'warn' = 'neutral',
      action?: { label: string; onClick: () => void | Promise<void> },
    ) => {
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
      const id = ++toastSeqRef.current;
      setToast({ id, message, tone, action });
      toastTimerRef.current = window.setTimeout(() => {
        setToast((cur) => (cur && cur.id === id ? null : cur));
        toastTimerRef.current = null;
      }, action ? 6000 : 3200);
    },
    [],
  );

  const formatAcpiraFallbackToast = useCallback((baseMessage: string, reason?: string): string => {
    const cleanReason = (reason ?? '').trim();
    if (!cleanReason) return baseMessage;
    let prefix: string | null = null;
    if (/no matching.*session/i.test(cleanReason)) {
      prefix = 'No open Acpira session for this workspace';
    } else if (
      /bridge.*not installed|not installed.*bridge|lemmata acpira bridge.*(?:not installed|missing|unavailable)/i.test(
        cleanReason,
      )
    ) {
      prefix = 'Install Lemmata Acpira Bridge locally';
    }
    if (!prefix) return baseMessage;
    if (baseMessage.startsWith('Acpira offline · ')) {
      return `${prefix} · ${baseMessage.slice('Acpira offline · '.length)}`;
    }
    return `${prefix} · ${baseMessage}`;
  }, []);

  const deliverQuote = useCallback(
    async (text: string, label: string, quoteMeta?: Record<string, unknown>) => {
      let delivered = false;
      let failureReason: string | undefined;
      try {
        const params: Record<string, unknown> = { text };
        if (quoteMeta) params.quote = quoteMeta;
        const res = await transport.call<{ delivered?: boolean; reason?: string }>(
          'acpira.quote',
          params,
        );
        delivered = Boolean(res?.delivered);
        if (!delivered && typeof res?.reason === 'string') {
          failureReason = res.reason;
        }
      } catch {
        delivered = false;
      }
      if (delivered) {
        showToast(`Quoted ${label} in Acpira`, 'ok');
        return;
      }
      const copied = await transport.copyText(text);
      const baseMessage = copied
        ? 'Acpira offline · copied quote to clipboard'
        : 'Acpira offline · unable to copy quote';
      showToast(
        formatAcpiraFallbackToast(baseMessage, failureReason),
        copied ? 'neutral' : 'warn',
      );
    },
    [transport, showToast, formatAcpiraFallbackToast],
  );

  const studyAxes = useMemo(() => deriveStudyAxes(studyDetail), [studyDetail]);

  const rankedObservables = useMemo(() => {
    if (!studyDetail) return [];
    const keys = new Set<string>(studyDetail.changed_columns?.observables ?? []);
    for (const r of studyDetail.runs ?? []) {
      for (const [k, v] of Object.entries(r.all_observables ?? r.observables)) {
        if (typeof v === 'number' && Number.isFinite(v)) keys.add(k);
      }
    }
    return rankObservableKeys(Array.from(keys));
  }, [studyDetail]);

  useEffect(() => {
    setSweepMode('curve');
    setSweepReadout(null);
    setCompareFigPaths([]);
    setCompareGalleryOpen(false);
    setLightboxFig(null);
    setInspectedRunId(null);
    setBrowseDataPath(null);
    setExploreSaveNotice(null);
    setOpenParamPopover(null);
    setSingleRunPopoverOpen(false);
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
    setSelectedStudyIds((prev) => {
      if (prev.length === 0) return prev;
      const valid = new Set(studies.map((s) => s.study_id));
      const kept = prev.filter((id) => valid.has(id));
      return kept.length === prev.length ? prev : kept;
    });
  }, [studies]);

  useEffect(() => {
    setSweepReadout(null);
  }, [subTab, sweepMode, exploreXKey, exploreYKeys]);

  const updateProvenanceAnchorPos = useCallback(() => {
    const btn = provenanceBtnRef.current;
    if (!btn) return;
    const rect = btn.getBoundingClientRect();
    setProvenanceAnchorPos({
      top: Math.round(rect.bottom + 6),
      right: Math.max(12, Math.round(window.innerWidth - rect.right)),
    });
  }, []);

  useEffect(() => {
    if (!singleRunPopoverOpen) return;
    updateProvenanceAnchorPos();
    window.addEventListener('resize', updateProvenanceAnchorPos);
    return () => window.removeEventListener('resize', updateProvenanceAnchorPos);
  }, [singleRunPopoverOpen, updateProvenanceAnchorPos]);

  useEffect(() => {
    if (!openParamPopover && !singleRunPopoverOpen) return;
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as globalThis.Node | null;
      if (!target) return;
      if (openParamPopover && paramBarRef.current?.contains(target)) return;
      if (
        singleRunPopoverOpen &&
        (provenanceBtnRef.current?.contains(target) || provenancePopoverRef.current?.contains(target))
      ) {
        return;
      }
      setOpenParamPopover(null);
      setSingleRunPopoverOpen(false);
    };
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        setOpenParamPopover(null);
        setSingleRunPopoverOpen(false);
      }
    };
    document.addEventListener('pointerdown', onPointerDown, true);
    window.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown, true);
      window.removeEventListener('keydown', onKey);
    };
  }, [openParamPopover, singleRunPopoverOpen]);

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

  const galleryItems = useMemo(() => {
    if (!studyDetail) return [];
    const seen = new Set<string>();
    const out: Array<{
      path: string;
      name: string;
      displayTitle: string;
      caption?: string;
      runCount: number;
      src: string;
    }> = [];
    const raw = [...(studyDetail.figure_items ?? []), ...(studyDetail.gallery ?? [])];
    for (const g of raw) {
      const key = g.path || g.full_url || g.data_uri || '';
      if (!key || seen.has(key)) continue;
      const src = transport.resolveImageUrl(g.path, g.full_url, g.data_uri);
      if (!src) continue;
      seen.add(key);
      const rawName = g.name || basenameOf(g.path);
      out.push({
        path: g.path,
        name: rawName,
        displayTitle: humanizeFigureTitle(rawName || g.path),
        caption: resolveFigureCaption(g.caption, rawName, g.path),
        runCount:
          'run_count' in g && typeof g.run_count === 'number'
            ? g.run_count
            : studyDetail.run_count,
        src,
      });
    }
    if (out.length === 0) {
      for (const f of studyDetail.figures ?? []) {
        if (!f || seen.has(f)) continue;
        const src = transport.resolveImageUrl(f, null, null);
        if (!src) continue;
        seen.add(f);
        const rawName = basenameOf(f);
        out.push({
          path: f,
          name: rawName,
          displayTitle: humanizeFigureTitle(rawName),
          runCount: studyDetail.run_count,
          src,
        });
      }
    }
    return out;
  }, [studyDetail, transport]);

  const compareGalleryPair = useMemo(
    () =>
      compareFigPaths
        .slice(0, 4)
        .map((p) => galleryItems.find((g) => g.path === p))
        .filter(
          (
            g,
          ): g is {
            path: string;
            name: string;
            displayTitle: string;
            caption?: string;
            runCount: number;
            src: string;
          } => Boolean(g),
        ),
    [compareFigPaths, galleryItems],
  );

  const selectedGalleryItems = useMemo(
    () =>
      compareFigPaths
        .map((p) => galleryItems.find((g) => g.path === p))
        .filter(
          (
            g,
          ): g is {
            path: string;
            name: string;
            displayTitle: string;
            caption?: string;
            runCount: number;
            src: string;
          } => Boolean(g),
        ),
    [compareFigPaths, galleryItems],
  );

  const selectedStudies = useMemo(() => {
    if (selectedStudyIds.length === 0) return [];
    const byId = new Map(studies.map((s) => [s.study_id, s]));
    return selectedStudyIds
      .map((id) => byId.get(id))
      .filter((s): s is StudySummary => Boolean(s));
  }, [selectedStudyIds, studies]);

  const handleToggleStudyMultiSelect = useCallback(
    (studyId: string, shiftKey = false) => {
      setSelectedStudyIds((prev) => {
        if (shiftKey && lastStudyAnchorRef.current) {
          const anchorIdx = studies.findIndex((s) => s.study_id === lastStudyAnchorRef.current);
          const targetIdx = studies.findIndex((s) => s.study_id === studyId);
          if (anchorIdx >= 0 && targetIdx >= 0) {
            const [lo, hi] = anchorIdx <= targetIdx ? [anchorIdx, targetIdx] : [targetIdx, anchorIdx];
            const sliceIds = studies.slice(lo, hi + 1).map((s) => s.study_id);
            return Array.from(new Set([...prev, ...sliceIds]));
          }
        }
        lastStudyAnchorRef.current = studyId;
        return prev.includes(studyId) ? prev.filter((id) => id !== studyId) : [...prev, studyId];
      });
    },
    [studies],
  );

  const handleQuoteStudiesBatch = useCallback(() => {
    if (selectedStudies.length === 0) return;
    const lines = selectedStudies.map((s) => {
      const title = stripLatexToAccessibleText(cleanStudyTitle(s));
      const badge = resolveStudyBadge(s);
      return `- Study "${title}" (${formatRunCount(computeEffectiveRunCount(s) || s.run_count)}, ${badge.label})`;
    });
    const text =
      selectedStudies.length === 1
        ? lines[0].replace(/^- /, '')
        : `Studies (${selectedStudies.length}):\n${lines.join('\n')}`;
    void deliverQuote(
      text,
      `${selectedStudies.length} ${selectedStudies.length === 1 ? 'study' : 'studies'}`,
      { kind: 'studies', study_ids: selectedStudies.map((s) => s.study_id) },
    );
  }, [selectedStudies, deliverQuote]);

  const handleCopyStudiesSummary = useCallback(async () => {
    if (selectedStudies.length === 0) return;
    const lines = [
      '| Study | Runs | Status |',
      '|---|---:|---|',
      ...selectedStudies.map((s) => {
        const title = stripLatexToAccessibleText(cleanStudyTitle(s)).replace(/\|/g, '\\|');
        const badge = resolveStudyBadge(s);
        return `| ${title} | ${computeEffectiveRunCount(s) || s.run_count} | ${badge.label} |`;
      }),
    ];
    const ok = await transport.copyText(lines.join('\n'));
    showToast(
      ok ? `Copied summary for ${selectedStudies.length} studies` : 'Unable to copy summary',
      ok ? 'ok' : 'warn',
    );
  }, [selectedStudies, transport, showToast]);

  const handleBatchPinStudies = useCallback(async () => {
    if (selectedStudies.length === 0 || mutatingStudy) return;
    const nextPinned = selectedStudies.some((s) => !s.pinned);
    const ids = selectedStudies.map((s) => s.study_id);
    setMutatingStudy(true);
    try {
      await transport.call('studies.batch_pin', { study_ids: ids, pinned: nextPinned });
      await onRefreshAll();
      showToast(
        `${nextPinned ? 'Pinned' : 'Unpinned'} ${ids.length} ${ids.length === 1 ? 'study' : 'studies'}`,
        'ok',
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unable to update pin state', 'warn');
    } finally {
      setMutatingStudy(false);
    }
  }, [selectedStudies, mutatingStudy, transport, onRefreshAll, showToast]);

  const handleBatchArchiveStudies = useCallback(async () => {
    if (selectedStudies.length === 0 || mutatingStudy) return;
    const nextArchived = selectedStudies.some((s) => !s.archived);
    const ids = selectedStudies.map((s) => s.study_id);
    setMutatingStudy(true);
    try {
      await transport.call('studies.batch_archive', { study_ids: ids, archived: nextArchived });
      setSelectedStudyIds([]);
      await onRefreshAll();
      showToast(
        `${nextArchived ? 'Archived' : 'Restored'} ${ids.length} ${ids.length === 1 ? 'study' : 'studies'}`,
        'ok',
        {
          label: 'Undo',
          onClick: async () => {
            await transport.call('studies.batch_archive', {
              study_ids: ids,
              archived: !nextArchived,
            });
            await onRefreshAll();
            showToast(
              `${nextArchived ? 'Restored' : 'Re-archived'} ${ids.length} ${ids.length === 1 ? 'study' : 'studies'}`,
              'ok',
            );
          },
        },
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unable to archive studies', 'warn');
    } finally {
      setMutatingStudy(false);
    }
  }, [selectedStudies, mutatingStudy, transport, onRefreshAll, showToast]);

  const handleConsumeCompareStudyB = useCallback(() => {
    setCompareStudyRequest(null);
  }, []);

  const handleCompareTwoSelectedStudies = useCallback(() => {
    if (selectedStudies.length !== 2) return;
    const [studyA, studyB] = selectedStudies;
    compareStudySeqRef.current += 1;
    setCompareStudyRequest({ studyId: studyB.study_id, seq: compareStudySeqRef.current });
    onSelectStudy(studyA.study_id);
    setSubTab('runs');
    setSelectedStudyIds([]);
  }, [selectedStudies, onSelectStudy]);

  const handleQuoteFiguresBatch = useCallback(() => {
    if (selectedGalleryItems.length === 0) return;
    const studyTitle = studyDetail ? stripLatexToAccessibleText(cleanStudyTitle(studyDetail)) : '';
    const lines = selectedGalleryItems.map((fig) => {
      const ft = stripLatexToAccessibleText(fig.displayTitle);
      return `- Figure "${ft}" (${fig.path})`;
    });
    const header = studyTitle
      ? `Figures (${selectedGalleryItems.length}) from study "${studyTitle}":`
      : `Figures (${selectedGalleryItems.length}):`;
    void deliverQuote(`${header}\n${lines.join('\n')}`, `${selectedGalleryItems.length} figures`, {
      kind: 'figures',
      paths: selectedGalleryItems.map((g) => g.path),
    });
  }, [selectedGalleryItems, studyDetail, deliverQuote]);

  const handleCopyFigurePathsBatch = useCallback(async () => {
    if (selectedGalleryItems.length === 0) return;
    const ok = await transport.copyText(selectedGalleryItems.map((g) => g.path).join('\n'));
    showToast(
      ok
        ? `Copied ${selectedGalleryItems.length} figure ${selectedGalleryItems.length === 1 ? 'path' : 'paths'}`
        : 'Unable to copy paths',
      ok ? 'ok' : 'warn',
    );
  }, [selectedGalleryItems, transport, showToast]);

  const handleOpenFiguresSplitBatch = useCallback(() => {
    const targets = selectedGalleryItems.slice(0, 4);
    if (targets.length === 0) return;
    for (const fig of targets) {
      void transport.openFile(fig.path, undefined, { target: 'split' }).catch(() => undefined);
    }
    showToast(`Opened ${targets.length} figures in split`, 'ok');
  }, [selectedGalleryItems, transport, showToast]);

  const effectiveRunCount = useMemo(
    () => (studyDetail ? computeEffectiveRunCount(studyDetail) : 0),
    [studyDetail],
  );

  const primaryEffectiveRun = useMemo(
    () => (studyDetail ? selectPrimaryVerifiedRun(studyDetail) : null),
    [studyDetail],
  );

  const { visiblePhysicalConstants, extraPhysicalConstants, numericalConstants } = useMemo(() => {
    const scalarPhys: Array<[string, unknown]> = [];
    const complexPhys: Array<[string, unknown]> = [];
    const numerical: Array<[string, unknown]> = [];

    for (const [k, val] of Object.entries(studyDetail?.constant_params ?? {})) {
      if (k.startsWith('num.')) {
        numerical.push([k, val]);
        continue;
      }
      const isComplexVal =
        Array.isArray(val) ||
        (val !== null && typeof val === 'object') ||
        (typeof val === 'string' && val.length > 36);
      if (isComplexVal) {
        complexPhys.push([k, val]);
      } else {
        scalarPhys.push([k, val]);
      }
    }

    if (numerical.length === 0 && effectiveRunCount === 1 && primaryEffectiveRun) {
      const varyingKeys = new Set(Object.keys(studyDetail?.varying_params ?? {}));
      const firstNum = primaryEffectiveRun.all_numerical ?? primaryEffectiveRun.numerical ?? {};
      for (const [nk, nv] of Object.entries(firstNum)) {
        const fullKey = nk.startsWith('num.') ? nk : `num.${nk}`;
        if (!varyingKeys.has(fullKey) && !varyingKeys.has(nk)) {
          numerical.push([fullKey, nv]);
        }
      }
    }

    const visiblePhys = scalarPhys.slice(0, MAX_FIXED_PHYSICAL_CHIPS);
    const overflowPhys = [...scalarPhys.slice(MAX_FIXED_PHYSICAL_CHIPS), ...complexPhys];
    return {
      visiblePhysicalConstants: visiblePhys,
      extraPhysicalConstants: overflowPhys,
      numericalConstants: numerical,
    };
  }, [studyDetail, effectiveRunCount, primaryEffectiveRun]);

  const varyingEntries = useMemo(
    () => Object.entries(studyDetail?.varying_params ?? {}),
    [studyDetail],
  );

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

  const runDrawerPresence = useFloatingPresence(Boolean(inspectedRunEntry), 135);
  const retainedRunEntry = useRetainedValue(inspectedRunEntry, runDrawerPresence.mounted);

  const handleInspectRun = useCallback((runId: string) => {
    setOpenParamPopover(null);
    setSingleRunPopoverOpen(false);
    setInspectedRunId(runId);
  }, []);

  const handlePinCurveToOverview = async () => {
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
      id: `sweep-${Date.now().toString(36)}`,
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
      setExploreSaveNotice('Pinned to Overview');
      await onRefreshAll();
      window.setTimeout(() => setExploreSaveNotice(null), 2400);
    } catch {
      setExploreSaveNotice('Unable to pin view');
      window.setTimeout(() => setExploreSaveNotice(null), 2400);
    }
  };

  const customViews = studyDetail?.custom_views ?? [];
  const viewWarnings = studyDetail?.custom_view_warnings ?? [];
  const inspectors = studyDetail?.inspectors ?? [];

  const isHealthySingleRun = useMemo(() => {
    if (!studyDetail) return false;
    if (effectiveRunCount > 1) return false;
    if ((studyDetail.running_count ?? 0) > 0) return false;
    const activeFailed = Math.max(
      0,
      (studyDetail.failed_count ?? 0) - (studyDetail.superseded_failed_count ?? 0),
    );
    if (activeFailed > 0) return false;
    if ((studyDetail.warned_count ?? 0) > 0) return false;
    if (studyDetail.overall_health === 'warn' || studyDetail.overall_health === 'fail') {
      return false;
    }
    if (primaryEffectiveRun) {
      const h = (primaryEffectiveRun.health ?? '').toLowerCase();
      if (h === 'warn' || h === 'fail') return false;
      if (
        (primaryEffectiveRun.health_checks ?? []).some(
          (c) => c.status === 'warn' || c.status === 'fail',
        )
      ) {
        return false;
      }
    }
    return true;
  }, [studyDetail, effectiveRunCount, primaryEffectiveRun]);

  const isMultiRunSweep =
    (studyDetail?.runs.length ?? 0) >= 3 &&
    effectiveRunCount >= 3 &&
    studyAxes.length >= 1 &&
    rankedObservables.length >= 1;
  const canSweepHeatmap = studyAxes.length >= 2;
  const effectiveSweepMode: SweepMode = canSweepHeatmap ? sweepMode : 'curve';

  const linkedStudyClaims = useMemo(() => {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const r of studyDetail?.runs ?? []) {
      for (const cid of r.claim_ids ?? []) {
        const clean = String(cid || '').trim();
        if (clean && !seen.has(clean)) {
          seen.add(clean);
          out.push(clean);
        }
      }
    }
    return out;
  }, [studyDetail?.runs]);

  const visibleSubTabs = useMemo(() => {
    const curatedCount = customViews.length + inspectors.length + galleryItems.length;
    const tabs: Array<{ key: ComputeSubTab; label: string; count: number; secondary?: boolean }> = [
      { key: 'overview', label: 'Plots', count: curatedCount },
    ];
    if (!isHealthySingleRun || compareStudyRequest !== null) {
      tabs.push({ key: 'runs', label: 'Runs', count: studyDetail?.runs.length ?? 0, secondary: true });
    }
    if (allDataFiles.length > 0) {
      tabs.push({ key: 'data', label: 'Raw Data', count: allDataFiles.length, secondary: true });
    }
    if (isMultiRunSweep) {
      tabs.push({ key: 'sweep', label: 'Sweep', count: studyAxes.length, secondary: true });
    }
    return tabs;
  }, [
    galleryItems.length,
    customViews.length,
    inspectors.length,
    allDataFiles.length,
    isHealthySingleRun,
    compareStudyRequest,
    studyDetail?.runs.length,
    isMultiRunSweep,
    studyAxes.length,
  ]);

  const selectedStudySummary = useMemo(
    () => studies.find((s) => s.study_id === selectedStudyId) ?? null,
    [studies, selectedStudyId],
  );

  const activeStudyIndex = useMemo(
    () => (selectedStudyId ? studies.findIndex((s) => s.study_id === selectedStudyId) : -1),
    [studies, selectedStudyId],
  );
  const prevStudy = activeStudyIndex > 0 ? studies[activeStudyIndex - 1] : null;
  const nextStudy =
    activeStudyIndex >= 0 && activeStudyIndex < studies.length - 1
      ? studies[activeStudyIndex + 1]
      : null;

  const lastRequestedSubTabSeqRef = useRef<number>(0);

  useEffect(() => {
    if (!requestedSubTab || requestedSubTab.seq === lastRequestedSubTabSeqRef.current) return;
    if (!studyDetail || (selectedStudyId && studyDetail.study_id !== selectedStudyId)) return;
    const resolvedTab = requestedSubTab.subTab;
    if (visibleSubTabs.some((t) => t.key === resolvedTab)) {
      lastRequestedSubTabSeqRef.current = requestedSubTab.seq;
      setSubTab(resolvedTab);
    }
  }, [requestedSubTab, studyDetail, selectedStudyId, visibleSubTabs]);

  useEffect(() => {
    if (!studyDetail) {
      if (!selectedStudyId) {
        lastDefaultedStudyIdRef.current = null;
      }
      return;
    }
    if (selectedStudyId && studyDetail.study_id !== selectedStudyId) return;
    if (lastDefaultedStudyIdRef.current === studyDetail.study_id) return;
    lastDefaultedStudyIdRef.current = studyDetail.study_id;
    if (requestedSubTab && requestedSubTab.seq !== lastRequestedSubTabSeqRef.current) {
      const resolvedTab = requestedSubTab.subTab;
      if (visibleSubTabs.some((t) => t.key === resolvedTab)) {
        lastRequestedSubTabSeqRef.current = requestedSubTab.seq;
        setSubTab(resolvedTab);
        return;
      }
    }
    if (compareStudyRequest !== null) {
      setSubTab('runs');
      return;
    }
    const isDataOnly =
      galleryItems.length === 0 &&
      customViews.length === 0 &&
      inspectors.length === 0 &&
      allDataFiles.length > 0;
    setSubTab(isDataOnly ? 'data' : 'overview');
  }, [
    studyDetail,
    selectedStudyId,
    requestedSubTab,
    visibleSubTabs,
    compareStudyRequest,
    galleryItems.length,
    customViews.length,
    inspectors.length,
    allDataFiles.length,
  ]);

  useEffect(() => {
    if (!visibleSubTabs.some((t) => t.key === subTab)) {
      setSubTab('overview');
    }
  }, [visibleSubTabs, subTab]);

  const handleUnpinOverviewView = async (viewId: string) => {
    try {
      await transport.call('studies.delete_view', { view_id: viewId });
      await onRefreshAll();
    } catch {
      // Ignore transient delete errors.
    }
  };

  const showRailFilters =
    studyCounts.pinned > 0 || studyCounts.archived > 0 || studyFilter !== 'active';

  const handleQuoteStudy = useCallback(() => {
    if (!studyDetail) return;
    const title = stripLatexToAccessibleText(cleanStudyTitle(studyDetail));
    const regimeBits: string[] = [];
    for (const [k, v] of visiblePhysicalConstants.slice(0, 4)) {
      const lbl = stripLatexToAccessibleText(humanizePhysicsKey(k, paramLabels));
      regimeBits.push(`${lbl} = ${formatNumber(v)}`);
    }
    const intent = (studyDetail.scientific_intent ?? '').trim();
    const parts = [`Study "${title}"`];
    if (regimeBits.length > 0) {
      parts.push(`(${regimeBits.join(', ')})`);
    }
    if (intent && intent !== title) {
      parts.push(`— ${stripLatexToAccessibleText(intent)}`);
    }
    void deliverQuote(parts.join(' '), title, {
      kind: 'study',
      study_id: studyDetail.study_id,
      title,
    });
  }, [studyDetail, visiblePhysicalConstants, paramLabels, deliverQuote]);

  const handleQuoteFigure = useCallback(
    (fig: { path: string; name: string; displayTitle: string }) => {
      const studyTitle = studyDetail ? stripLatexToAccessibleText(cleanStudyTitle(studyDetail)) : '';
      const figTitle = stripLatexToAccessibleText(fig.displayTitle);
      const ref = studyTitle
        ? `Figure "${figTitle}" (${fig.path}) from study "${studyTitle}"`
        : `Figure "${figTitle}" (${fig.path})`;
      const quoteMeta: Record<string, unknown> = {
        kind: 'figure',
        path: fig.path,
        title: figTitle,
      };
      if (studyDetail?.study_id) {
        quoteMeta.study_id = studyDetail.study_id;
      }
      void deliverQuote(ref, figTitle, quoteMeta);
    },
    [studyDetail, deliverQuote],
  );

  // Build unified 36px topbar left controls (Studies toggle, stepper, underline tabs)
  const topbarLeftContent = (
    <div className="wb-cm-topbar-left">
      <button
        type="button"
        className={`wb-cm-studies-btn wb-sidebar-toggle-btn ${studiesOpen ? 'is-active' : ''}`}
        data-testid="toggle-studies-sidebar-btn"
        aria-expanded={studiesOpen}
        title={studiesOpen ? 'Close Studies panel' : 'Browse Studies'}
        onClick={() => {
          setOpenParamPopover(null);
          setSingleRunPopoverOpen(false);
          if (!isDockedLayout) setInspectedRunId(null);
          setStudiesOpen((v) => !v);
        }}
      >
        <svg
          className="wb-cm-studies-icon"
          width="13"
          height="13"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M8 2.2L14 5.4L8 8.6L2 5.4L8 2.2Z"
            stroke="currentColor"
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          <path
            d="M2.4 8.4L8 11.4L13.6 8.4M2.4 11.2L8 14.2L13.6 11.2"
            stroke="currentColor"
            strokeWidth="1.35"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        <span>Studies</span>
        {studies.length > 0 && (
          <span className="wb-cm-studies-count wb-num">
            {activeStudyIndex >= 0 && studies.length > 1
              ? `${activeStudyIndex + 1}/${studies.length}`
              : studies.length}
          </span>
        )}
        <svg
          className={`wb-cm-chevron ${studiesOpen ? 'is-open' : ''}`}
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

      {studies.length > 1 && (
        <div className="wb-cm-stepper-group" role="group" aria-label="Switch study">
          <button
            type="button"
            className="wb-cm-stepper-btn"
            disabled={!prevStudy}
            aria-label="Previous study"
            title={
              prevStudy
                ? `Previous: ${stripLatexToAccessibleText(cleanStudyTitle(prevStudy))}`
                : 'No previous study'
            }
            onClick={() => prevStudy && onSelectStudy(prevStudy.study_id)}
          >
            <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path
                d="M7.5 2.5L4 6L7.5 9.5"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
          <button
            type="button"
            className="wb-cm-stepper-btn"
            disabled={!nextStudy}
            aria-label="Next study"
            title={
              nextStudy
                ? `Next: ${stripLatexToAccessibleText(cleanStudyTitle(nextStudy))}`
                : 'No next study'
            }
            onClick={() => nextStudy && onSelectStudy(nextStudy.study_id)}
          >
            <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path
                d="M4.5 2.5L8 6L4.5 9.5"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>
      )}

      {studyDetail && (
        <>
          <span className="wb-cm-topbar-sep" aria-hidden="true" />
          <div className="wb-subtabs wb-cm-underline-tabs" role="tablist" aria-label="Study views">
            {visibleSubTabs.map(({ key, label, count, secondary }, idx) => (
              <span key={key} className="wb-cm-subtab-wrap">
                {secondary && idx > 0 && !visibleSubTabs[idx - 1]?.secondary && (
                  <span className="wb-cm-subtab-divider" aria-hidden="true" />
                )}
                <button
                  type="button"
                  role="tab"
                  data-subview={key}
                  aria-selected={subTab === key}
                  className={`wb-subtab wb-cm-subtab ${subTab === key ? 'is-active' : ''} ${secondary ? 'is-secondary' : ''}`}
                  onClick={() => setSubTab(key)}
                >
                  <span>{label}</span>
                  {count > 0 && <span className="wb-subtab-count wb-cm-subtab-count wb-num">{count}</span>}
                </button>
              </span>
            ))}
          </div>
        </>
      )}
    </div>
  );

  // Build unified 36px topbar right controls (plain dot + convergence summary + Quote/Pin/Archive)
  const detailBadge = studyDetail ? resolveStudyBadge(studyDetail) : null;
  const singleRun = isHealthySingleRun ? primaryEffectiveRun : null;
  const singleRunDuration =
    typeof singleRun?.runtime_seconds === 'number' &&
    Number.isFinite(singleRun.runtime_seconds)
      ? formatElapsedShort(singleRun.runtime_seconds) ||
        `${Math.round(singleRun.runtime_seconds * 1000)} ms`
      : null;

  const topbarStatusSummaryText = useMemo(() => {
    if (!studyDetail || !detailBadge) return '';
    const runningN = studyDetail.running_count ?? 0;
    const plannedN = studyDetail.planned_count ?? 0;
    const supersededFailedN = studyDetail.superseded_failed_count ?? 0;
    const supersededWrapperN = studyDetail.superseded_wrapper_count ?? 0;
    const activeFailedN = Math.max(0, (studyDetail.failed_count ?? 0) - supersededFailedN);
    const displayRunN = effectiveRunCount > 0 ? effectiveRunCount : studyDetail.run_count;
    const finishedN = Math.max(
      0,
      studyDetail.run_count - runningN - plannedN - supersededFailedN - supersededWrapperN,
    );

    const convergedN =
      studyDetail.converged_count > 0
        ? studyDetail.converged_count
        : typeof studyDetail.passed_count === 'number' && studyDetail.passed_count > 0
          ? studyDetail.passed_count
          : (studyDetail.runs ?? []).filter(
              (r) => !isSupersededRunRow(r, studyDetail) && (r.health || '').toLowerCase() === 'pass',
            ).length;

    if (runningN > 0) {
      const live = formatLiveProgressLabel(studyDetail.live_progress);
      return `Running · ${live.primary}`;
    }
    if (plannedN > 0 && plannedN === studyDetail.run_count) {
      return `Planned · ${formatRunCount(studyDetail.run_count)}`;
    }
    if (activeFailedN > 0 && activeFailedN === displayRunN) {
      return `Failed · ${formatRunCount(displayRunN)}`;
    }
    if (convergedN > 0 && finishedN > 0) {
      const base = `${convergedN}/${finishedN} converged`;
      return activeFailedN > 0 ? `${base} · ${activeFailedN} failed` : base;
    }
    return `${detailBadge.label} · ${formatRunCount(displayRunN)}`;
  }, [studyDetail, detailBadge, effectiveRunCount]);

  const topbarActionContent = studyDetail && detailBadge ? (
    <div className="wb-cm-topbar-actions">
      {isHealthySingleRun ? (
        <button
          ref={provenanceBtnRef}
          type="button"
          className={`wb-cm-provenance-trigger wb-num ${singleRunPopoverOpen ? 'is-open' : ''}`}
          data-testid="single-run-provenance-btn"
          aria-expanded={singleRunPopoverOpen}
          aria-haspopup="dialog"
          title="View single-run provenance and numerical checks"
          onClick={() => {
            setOpenParamPopover(null);
            setSingleRunPopoverOpen((v) => !v);
          }}
        >
          <span className={`wb-dot wb-dot-health-${detailBadge.tone}`} aria-hidden="true" />
          <span className={`wb-cm-status-text is-${detailBadge.tone}`}>
            {detailBadge.label} · {formatRunCount(effectiveRunCount > 0 ? effectiveRunCount : studyDetail.run_count)}
          </span>
          <svg
            className={`wb-cm-chevron ${singleRunPopoverOpen ? 'is-open' : ''}`}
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
      ) : (
        <span className="wb-cm-status-summary wb-num">
          {detailBadge.spinning ? (
            <span className="wb-live-ring wb-live-ring-sm wb-live-ring-running" aria-hidden="true" />
          ) : (
            <span className={`wb-dot wb-dot-health-${detailBadge.tone}`} aria-hidden="true" />
          )}
          <span className={`wb-cm-status-text is-${detailBadge.tone}`}>
            {topbarStatusSummaryText}
          </span>
        </span>
      )}

      <span className="wb-cm-topbar-sep" aria-hidden="true" />

      <div className="wb-cm-subbar-actions">
        <button
          type="button"
          className="wb-cm-ghost-btn"
          data-testid="quote-study-btn"
          title="Quote this study in Acpira"
          onClick={handleQuoteStudy}
        >
          Quote
        </button>
        <button
          type="button"
          className={`wb-icon-btn wb-cm-topbar-icon ${studyDetail.pinned ? 'is-pinned-action' : ''}`}
          disabled={mutatingStudy}
          aria-pressed={studyDetail.pinned}
          aria-label={studyDetail.pinned ? 'Unpin study' : 'Pin study'}
          title={studyDetail.pinned ? 'Pinned (click to unpin)' : 'Pin study'}
          onClick={async () => {
            setMutatingStudy(true);
            try {
              await onTogglePin(studyDetail.study_id);
            } finally {
              setMutatingStudy(false);
            }
          }}
        >
          <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M9.8 2.4L13.6 6.2L12.2 7.6L11.2 6.8L8.4 9.6L9.1 11.4L7.9 12.6L5.5 10.2L2.6 13.4L2.6 13.4L5.8 10.5L3.4 8.1L4.6 6.9L6.4 7.6L9.2 4.8L8.4 3.8L9.8 2.4Z"
              stroke="currentColor"
              strokeWidth="1.35"
              strokeLinejoin="round"
              fill={studyDetail.pinned ? 'currentColor' : 'none'}
            />
          </svg>
        </button>
        <button
          type="button"
          className="wb-icon-btn wb-cm-topbar-icon"
          disabled={mutatingStudy}
          aria-label={studyDetail.archived ? 'Restore study' : 'Archive study'}
          title={studyDetail.archived ? 'Restore study' : 'Archive study'}
          onClick={async () => {
            setMutatingStudy(true);
            try {
              await onToggleArchive(studyDetail.study_id);
            } finally {
              setMutatingStudy(false);
            }
          }}
        >
          {studyDetail.archived ? (
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M3.5 7.5A4.5 4.5 0 1 1 5 11.5M3.5 4.5v3h3"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          ) : (
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <rect
                x="2.2"
                y="2.5"
                width="11.6"
                height="3"
                rx="0.8"
                stroke="currentColor"
                strokeWidth="1.3"
              />
              <path
                d="M3.2 5.5V12.5C3.2 13.05 3.65 13.5 4.2 13.5H11.8C12.35 13.5 12.8 13.05 12.8 12.5V5.5M6.4 8.5H9.6"
                stroke="currentColor"
                strokeWidth="1.3"
                strokeLinecap="round"
              />
            </svg>
          )}
        </button>
      </div>
    </div>
  ) : null;

  const sweepModeSwitch = canSweepHeatmap ? (
    <div className="wb-segmented wb-cm-inline-seg" role="group" aria-label="Sweep visualization mode">
      <button
        type="button"
        className={`wb-segmented-btn ${effectiveSweepMode === 'curve' ? 'is-active' : ''}`}
        aria-pressed={effectiveSweepMode === 'curve'}
        onClick={() => setSweepMode('curve')}
      >
        1D Curve
      </button>
      <button
        type="button"
        className={`wb-segmented-btn ${effectiveSweepMode === 'heatmap' ? 'is-active' : ''}`}
        aria-pressed={effectiveSweepMode === 'heatmap'}
        onClick={() => setSweepMode('heatmap')}
      >
        2D Heatmap
      </button>
    </div>
  ) : null;

  const hasConstItems =
    visiblePhysicalConstants.length > 0 ||
    extraPhysicalConstants.length > 0 ||
    numericalConstants.length > 0;
  const showConstBarRow = hasConstItems || (subTab === 'sweep' && isMultiRunSweep);

  return (
    <div
      ref={shellRef}
      className="wb-compute-shell"
      data-studies-open={studiesOpen ? 'true' : 'false'}
      data-studies-docked={isDockedLayout ? 'true' : 'false'}
    >
      {/* Unified 36px Topbar Portal Integration (zero duplicate subbar when headerLeftSlot is provided) */}
      {headerLeftSlot && createPortal(topbarLeftContent, headerLeftSlot)}
      {headerActionSlot && topbarActionContent && createPortal(topbarActionContent, headerActionSlot)}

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

      {/* Graceful 36px flat fallback subbar ONLY when headerLeftSlot is not provided */}
      {!headerLeftSlot && (
        <div className="wb-subbar wb-compute-subbar">
          {topbarLeftContent}
          {!headerActionSlot && topbarActionContent}
        </div>
      )}

      {/* Origin-aware Run Provenance popover (fixed to trigger rect so topbar overflow never clips) */}
      {isHealthySingleRun && provenancePresence.mounted && studyDetail && (
        <div
          ref={provenancePopoverRef}
          className="wb-inline-popover wb-provenance-popover wb-cm-fixed-popover"
          role="dialog"
          aria-label="Single run provenance and checks"
          data-testid="single-run-provenance-popover"
          data-state={provenancePresence.dataState}
          aria-hidden={provenancePresence.dataState === 'closing' ? true : undefined}
          style={
            provenanceAnchorPos
              ? { top: `${provenanceAnchorPos.top}px`, right: `${provenanceAnchorPos.right}px` }
              : { top: '42px', right: '16px' }
          }
        >
          <div className="wb-inline-popover-head">
            <span>Run Provenance</span>
            <button
              type="button"
              className="wb-icon-btn wb-cm-close-btn"
              aria-label="Close provenance popover"
              onClick={() => setSingleRunPopoverOpen(false)}
            >
              ✕
            </button>
          </div>
          <div className="wb-inline-popover-body">
            <dl className="wb-popover-kv">
              {singleRun?.source_files && singleRun.source_files.length > 0 && (
                <div className="wb-popover-kv-row">
                  <dt>Script</dt>
                  <dd>
                    {singleRun.source_files.map((sf) => (
                      <button
                        key={sf}
                        type="button"
                        className="wb-link-btn wb-num"
                        onClick={() => void transport.openFile(sf)}
                      >
                        {basenameOf(sf)}
                      </button>
                    ))}
                  </dd>
                </div>
              )}
              {singleRun?.logic_hash && (
                <div className="wb-popover-kv-row">
                  <dt>Hash</dt>
                  <dd className="wb-num">
                    <code className="wb-inline-code">
                      {singleRun.logic_hash.slice(0, 10)}
                    </code>
                  </dd>
                </div>
              )}
              {singleRunDuration && (
                <div className="wb-popover-kv-row">
                  <dt>Duration</dt>
                  <dd className="wb-num">{singleRunDuration}</dd>
                </div>
              )}
              {singleRun?.host && (
                <div className="wb-popover-kv-row">
                  <dt>Host</dt>
                  <dd className="wb-num">{sanitizeDisplayText(singleRun.host)}</dd>
                </div>
              )}
              {allDataFiles.length > 0 && (
                <div className="wb-popover-kv-row">
                  <dt>Outputs</dt>
                  <dd className="wb-popover-file-links">
                    {allDataFiles.map((df) => (
                      <button
                        key={df.path}
                        type="button"
                        className="wb-link-btn wb-num"
                        onClick={() => {
                          setBrowseDataPath(df.path);
                          setSubTab('data');
                          setSingleRunPopoverOpen(false);
                        }}
                      >
                        {df.name || basenameOf(df.path)}
                      </button>
                    ))}
                  </dd>
                </div>
              )}
            </dl>
            {(singleRun?.health_checks?.length ?? 0) > 0 && (
              <div className="wb-popover-checks">
                <div className="wb-popover-subhead">Numerical Checks</div>
                {singleRun!.health_checks!.map((chk, idx) => {
                  const chkTone = (chk.status || 'unverified').toLowerCase();
                  return (
                    <div key={`${chk.name}-${idx}`} className="wb-popover-check-row">
                      <span className="wb-popover-check-name">
                        <MathText
                          text={humanizePhysicsKey(chk.name, obsLabels)}
                          inlineOnly
                        />
                      </span>
                      <span className={`wb-cm-inline-status is-${chkTone} wb-num`}>
                        <span className={`wb-dot wb-dot-health-${chkTone}`} aria-hidden="true" />
                        <span>{healthLabel(chk.status)}</span>
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Docked Resizable VS Code Split Body (Studies left | Main content | RunInspector right) */}
      <div className="wb-compute-body">
        {(isDockedLayout ? studiesOpen : studiesPresence.mounted) && (
          <>
            {!isDockedLayout && (
              <div
                className="wb-sidebar-scrim wb-cm-scrim"
                data-state={studiesPresence.dataState}
                aria-hidden="true"
              />
            )}
            <aside
              className={`wb-study-rail ${
                isDockedLayout
                  ? 'wb-cm-docked-pane wb-cm-docked-left'
                  : 'wb-cm-overlay-pane wb-cm-overlay-left is-overlay'
              }`}
              aria-label="Studies list"
              data-testid="studies-sidebar"
              data-docked={isDockedLayout ? 'true' : undefined}
              data-overlay={!isDockedLayout ? 'true' : undefined}
              data-state={isDockedLayout ? 'open' : studiesPresence.dataState}
              aria-hidden={!isDockedLayout && studiesPresence.dataState === 'closing' ? true : undefined}
              style={isDockedLayout ? { width: `${studiesWidth}px` } : undefined}
            >
              <div className="wb-study-rail-head">
                <span className="wb-study-rail-title">
                  Studies
                  {studies.length > 0 && (
                    <span className="wb-cm-rail-count wb-num">{studies.length}</span>
                  )}
                </span>
              </div>
              {showRailFilters && (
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
              )}

              {selectedStudies.length > 0 && (
                <div
                  className="wb-cm-rail-selbar"
                  role="toolbar"
                  aria-label="Selected studies actions"
                  data-testid="studies-selection-bar"
                >
                  <div className="wb-cm-rail-selbar-top">
                    <span className="wb-cm-rail-sel-count wb-num">
                      {selectedStudies.length} selected
                    </span>
                    <button
                      type="button"
                      className="wb-icon-btn wb-cm-close-btn"
                      aria-label="Clear study selection"
                      title="Clear selection"
                      onClick={() => setSelectedStudyIds([])}
                    >
                      ✕
                    </button>
                  </div>
                  <div className="wb-cm-rail-selbar-actions">
                    <button
                      type="button"
                      className="wb-btn wb-btn-subtle wb-btn-xs"
                      disabled={mutatingStudy}
                      data-testid="studies-sel-quote-btn"
                      onClick={handleQuoteStudiesBatch}
                    >
                      Quote
                    </button>
                    {selectedStudies.length === 2 && (
                      <button
                        type="button"
                        className="wb-btn wb-btn-accent wb-btn-xs"
                        disabled={mutatingStudy}
                        data-testid="studies-sel-compare-btn"
                        onClick={handleCompareTwoSelectedStudies}
                      >
                        Compare
                      </button>
                    )}
                    <button
                      type="button"
                      className="wb-btn wb-btn-subtle wb-btn-xs"
                      disabled={mutatingStudy}
                      data-testid="studies-sel-pin-btn"
                      onClick={() => void handleBatchPinStudies()}
                    >
                      {selectedStudies.some((s) => !s.pinned) ? 'Pin' : 'Unpin'}
                    </button>
                    <button
                      type="button"
                      className="wb-btn wb-btn-subtle wb-btn-xs"
                      disabled={mutatingStudy}
                      data-testid="studies-sel-archive-btn"
                      onClick={() => void handleBatchArchiveStudies()}
                    >
                      {selectedStudies.some((s) => !s.archived) ? 'Archive' : 'Restore'}
                    </button>
                    <button
                      type="button"
                      className="wb-btn wb-btn-subtle wb-btn-xs"
                      disabled={mutatingStudy}
                      onClick={() => void handleCopyStudiesSummary()}
                    >
                      Copy
                    </button>
                  </div>
                </div>
              )}

              <div className={`wb-study-list ${selectedStudyIds.length > 0 ? 'has-multi-select' : ''}`}>
                {studies.length === 0 ? (
                  <div className="wb-empty wb-empty-compact">
                    <p className="wb-empty-title">No studies in this view</p>
                    <p className="wb-empty-sub">Logged sweeps and single runs group here automatically.</p>
                  </div>
                ) : (
                  studies.map((s) => {
                    const isSelected = s.study_id === selectedStudyId;
                    const isMultiChecked = selectedStudyIds.includes(s.study_id);
                    const displayTitle = cleanStudyTitle(s);
                    const badge = resolveStudyBadge(s);
                    const isRunning = (s.running_count ?? 0) > 0;
                    const isPlannedOnly =
                      (s.planned_count ?? 0) > 0 && (s.planned_count ?? 0) === s.run_count;
                    const activeRunCount = computeEffectiveRunCount(s);
                    const displayRunCount = activeRunCount > 0 ? activeRunCount : s.run_count;
                    const liveProg = isRunning ? formatLiveProgressLabel(s.live_progress) : null;
                    const thumbSrc = transport.resolveImageUrl(
                      s.representative_figure ?? s.figure_items?.[0]?.path ?? null,
                      s.representative_figure_url ?? s.figure_items?.[0]?.full_url ?? null,
                      s.thumbnail_data_uri ?? s.figure_items?.[0]?.data_uri ?? null,
                    );

                    const covPct =
                      typeof s.coverage_pct === 'number' && Number.isFinite(s.coverage_pct)
                        ? s.coverage_pct
                        : null;

                    const rightMetaText = isRunning
                      ? formatRunCount(displayRunCount)
                      : isPlannedOnly
                        ? formatRunCount(s.run_count)
                        : badge.tone === 'pass'
                          ? null
                          : s.converged_count > 0 && covPct !== null && covPct < 100
                            ? `${Math.round(covPct)}% converged`
                            : badge.label;

                    return (
                      <div
                        key={s.study_id}
                        role="button"
                        tabIndex={0}
                        className={`wb-study-card ${isSelected ? 'is-selected' : ''} ${
                          isMultiChecked ? 'is-multi-checked' : ''
                        } ${isRunning ? 'is-running' : isPlannedOnly ? 'is-planned' : ''}`}
                        data-study-card="true"
                        data-study-id={s.study_id}
                        data-multi-checked={isMultiChecked ? 'true' : undefined}
                        aria-pressed={isSelected}
                        onClick={(ev) => {
                          if (ev.metaKey || ev.ctrlKey || ev.shiftKey) {
                            ev.preventDefault();
                            handleToggleStudyMultiSelect(s.study_id, ev.shiftKey);
                            return;
                          }
                          lastStudyAnchorRef.current = s.study_id;
                          setSelectedStudyIds([]);
                          onSelectStudy(s.study_id);
                        }}
                        onKeyDown={(ev) => {
                          if (ev.key === 'Enter' || ev.key === ' ') {
                            ev.preventDefault();
                            lastStudyAnchorRef.current = s.study_id;
                            setSelectedStudyIds([]);
                            onSelectStudy(s.study_id);
                          }
                        }}
                      >
                        <div className="wb-study-card-top">
                          <label
                            className="wb-cm-row-check-wrap"
                            title="Select study for batch actions"
                            onClick={(ev) => ev.stopPropagation()}
                          >
                            <input
                              type="checkbox"
                              className="wb-cm-row-check"
                              aria-label={`Select ${stripLatexToAccessibleText(displayTitle)}`}
                              checked={isMultiChecked}
                              onChange={(ev) =>
                                handleToggleStudyMultiSelect(
                                  s.study_id,
                                  (ev.nativeEvent as MouseEvent | undefined)?.shiftKey ?? false,
                                )
                              }
                            />
                          </label>
                          {badge.spinning ? (
                            <span className="wb-live-ring wb-live-ring-running" aria-hidden="true" />
                          ) : (
                            <span className={`wb-dot wb-dot-health-${badge.tone}`} aria-hidden="true" />
                          )}
                          <span className="wb-study-card-title">
                            <MathText text={displayTitle} inlineOnly />
                          </span>
                        </div>

                        <div className="wb-study-card-meta">
                          <span className="wb-num">
                            {isPlannedOnly
                              ? 'Planned'
                              : isRunning
                                ? (liveProg?.primary ?? 'Running')
                                : formatRunCount(displayRunCount)}
                          </span>
                          {rightMetaText && (
                            <span className="wb-muted wb-num">{rightMetaText}</span>
                          )}
                        </div>

                        {isRunning && (
                          <>
                            <div
                              className="wb-progress-track wb-progress-track-live"
                              role="progressbar"
                              aria-label={`Progress for ${stripLatexToAccessibleText(displayTitle)}`}
                              aria-valuemin={0}
                              aria-valuemax={100}
                              aria-valuenow={
                                liveProg?.pct !== null && liveProg?.pct !== undefined
                                  ? Math.round(liveProg.pct)
                                  : undefined
                              }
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
                      </div>
                    );
                  })
                )}
              </div>
            </aside>
            {isDockedLayout && (
              <div
                className={`wb-cm-split-sash wb-cm-split-sash-left ${resizingPane === 'studies' ? 'is-dragging' : ''}`}
                role="separator"
                aria-orientation="vertical"
                aria-label="Resize studies panel"
                aria-valuenow={studiesWidth}
                aria-valuemin={STUDIES_MIN_WIDTH}
                aria-valuemax={STUDIES_MAX_WIDTH}
                tabIndex={0}
                onPointerDown={(ev) => handlePaneResizeStart('studies', ev)}
                onKeyDown={(ev) => handlePaneResizeKeyDown('studies', ev)}
              />
            )}
          </>
        )}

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
                  Open Studies above to inspect plots, raw datasets, runs, and sweep slices.
                </p>
              </div>
            )
          ) : (
            <div className="wb-cm-stage">
              {/* Row 1: Proposal B Editorial Serif Study Title + Fixed Parameters + Live Sweep Readout */}
              <div className="wb-study-header">
                <div className="wb-study-header-text">
                  <h2 className="wb-study-title">
                    <MathText text={cleanStudyTitle(studyDetail)} />
                  </h2>
                  {studyDetail.scientific_intent &&
                    studyDetail.scientific_intent.trim() !== cleanStudyTitle(studyDetail) && (
                      <p className="wb-study-intent">
                        <MathText text={studyDetail.scientific_intent} />
                      </p>
                    )}
                  {linkedStudyClaims.length > 0 && onOpenClaim && (
                    <div className="wb-study-claims-row" aria-label="Linked claims in Knowledge Map">
                      <span className="wb-const-label">Claims</span>
                      <div className="wb-study-claim-pills">
                        {linkedStudyClaims.map((cid) => (
                          <button
                            key={cid}
                            type="button"
                            className="wb-study-claim-pill wb-num"
                            title={`Jump to ${cid} in Knowledge Map`}
                            onClick={() => onOpenClaim(cid)}
                          >
                            {cid} ↗
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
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

                {showConstBarRow && (
                  <div className="wb-const-bar" ref={paramBarRef}>
                    {hasConstItems && (
                      <div className="wb-const-group" aria-label="Fixed physical parameters">
                        <span className="wb-const-label">Fixed</span>
                        <div className="wb-const-chips">
                          {visiblePhysicalConstants.map(([k, v]) => (
                            <span key={k} className="wb-const-chip wb-num">
                              <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                              <span className="wb-const-eq">=</span>
                              <span>{formatNumber(v)}</span>
                            </span>
                          ))}
                          {extraPhysicalConstants.length > 0 && (
                            <div className="wb-popover-anchor">
                              <button
                                type="button"
                                className={`wb-const-chip wb-const-more-btn wb-num ${
                                  openParamPopover === 'more' ? 'is-active' : ''
                                }`}
                                aria-expanded={openParamPopover === 'more'}
                                aria-haspopup="dialog"
                                data-testid="fixed-params-more-btn"
                                onClick={() => {
                                  setSingleRunPopoverOpen(false);
                                  setOpenParamPopover((cur) => (cur === 'more' ? null : 'more'));
                                }}
                              >
                                <span>+{extraPhysicalConstants.length} more</span>
                                <svg
                                  className={`wb-cm-chevron ${openParamPopover === 'more' ? 'is-open' : ''}`}
                                  width="9"
                                  height="9"
                                  viewBox="0 0 12 12"
                                  fill="none"
                                  aria-hidden="true"
                                >
                                  <path
                                    d="M2.5 4.5L6 8L9.5 4.5"
                                    stroke="currentColor"
                                    strokeWidth="1.7"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                  />
                                </svg>
                              </button>
                              {moreParamPresence.mounted && (
                                <div
                                  className="wb-inline-popover"
                                  role="dialog"
                                  aria-label="Additional fixed physical parameters"
                                  data-testid="fixed-params-popover"
                                  data-state={moreParamPresence.dataState}
                                  aria-hidden={moreParamPresence.dataState === 'closing' ? true : undefined}
                                >
                                  <div className="wb-inline-popover-head">
                                    <span>Additional Fixed Parameters</span>
                                    <button
                                      type="button"
                                      className="wb-icon-btn wb-cm-close-btn"
                                      aria-label="Close parameters popover"
                                      onClick={() => setOpenParamPopover(null)}
                                    >
                                      ✕
                                    </button>
                                  </div>
                                  <dl className="wb-popover-kv wb-inline-popover-body">
                                    {extraPhysicalConstants.map(([k, v]) => (
                                      <div key={k} className="wb-popover-kv-row">
                                        <dt>
                                          <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                                        </dt>
                                        <dd className="wb-num">{humanizeRegimeValue(v)}</dd>
                                      </div>
                                    ))}
                                  </dl>
                                </div>
                              )}
                            </div>
                          )}
                          {numericalConstants.length > 0 && (
                            <div className="wb-popover-anchor">
                              <button
                                type="button"
                                className={`wb-const-chip wb-const-more-btn wb-num ${
                                  openParamPopover === 'numerical' ? 'is-active' : ''
                                }`}
                                aria-expanded={openParamPopover === 'numerical'}
                                aria-haspopup="dialog"
                                data-testid="numerical-params-btn"
                                onClick={() => {
                                  setSingleRunPopoverOpen(false);
                                  setOpenParamPopover((cur) => (cur === 'numerical' ? null : 'numerical'));
                                }}
                              >
                                <span>+{numericalConstants.length} numerical</span>
                                <svg
                                  className={`wb-cm-chevron ${openParamPopover === 'numerical' ? 'is-open' : ''}`}
                                  width="9"
                                  height="9"
                                  viewBox="0 0 12 12"
                                  fill="none"
                                  aria-hidden="true"
                                >
                                  <path
                                    d="M2.5 4.5L6 8L9.5 4.5"
                                    stroke="currentColor"
                                    strokeWidth="1.7"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                  />
                                </svg>
                              </button>
                              {numParamPresence.mounted && (
                                <div
                                  className="wb-inline-popover"
                                  role="dialog"
                                  aria-label="Numerical discretization parameters"
                                  data-testid="numerical-params-popover"
                                  data-state={numParamPresence.dataState}
                                  aria-hidden={numParamPresence.dataState === 'closing' ? true : undefined}
                                >
                                  <div className="wb-inline-popover-head">
                                    <span>Numerical Parameters</span>
                                    <button
                                      type="button"
                                      className="wb-icon-btn wb-cm-close-btn"
                                      aria-label="Close numerical parameters popover"
                                      onClick={() => setOpenParamPopover(null)}
                                    >
                                      ✕
                                    </button>
                                  </div>
                                  <dl className="wb-popover-kv wb-inline-popover-body">
                                    {numericalConstants.map(([k, v]) => (
                                      <div key={k} className="wb-popover-kv-row">
                                        <dt>
                                          <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                                        </dt>
                                        <dd className="wb-num">{humanizeRegimeValue(v)}</dd>
                                      </div>
                                    ))}
                                  </dl>
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    {/* Pinned 0ms monospace live crosshair readout in Sweep view */}
                    {subTab === 'sweep' && isMultiRunSweep && (
                      <div
                        className="wb-cm-sweep-readout wb-num"
                        aria-live="polite"
                        data-testid="sweep-live-readout"
                      >
                        {sweepReadout ? (
                          sweepReadout.kind === 'heatmap' ? (
                            <>
                              <span>
                                <MathText text={sweepReadout.yLabel} inlineOnly />
                                <span className="wb-const-eq">=</span>
                                <strong>{sweepReadout.yText}</strong>
                                <span className="wb-cm-readout-comma">,</span>
                              </span>
                              <span>
                                <MathText text={sweepReadout.xLabel} inlineOnly />
                                <span className="wb-const-eq">=</span>
                                <strong>{sweepReadout.xText}</strong>
                              </span>
                              <span className="wb-cm-readout-arrow" aria-hidden="true">→</span>
                              <span>
                                <MathText text={sweepReadout.zLabel} inlineOnly />
                                <span className="wb-const-eq">=</span>
                                <strong>{sweepReadout.zText}</strong>
                              </span>
                              {sweepReadout.health && sweepReadout.health !== 'pass' && (
                                <span className={`wb-cm-readout-status is-${sweepReadout.health}`}>
                                  · {sweepReadout.health === 'warn' ? 'unconverged' : sweepReadout.health}
                                </span>
                              )}
                              {sweepReadout.overlapNote && (
                                <span className="wb-cm-readout-status is-warn">
                                  · {sweepReadout.overlapNote}
                                </span>
                              )}
                            </>
                          ) : (
                            <>
                              <span
                                className="wb-chart-swatch"
                                style={{ backgroundColor: sweepReadout.color }}
                                aria-hidden="true"
                              />
                              {sweepReadout.seriesLabel && exploreColorBy && (
                                <span className="wb-cm-readout-series">
                                  <MathText text={sweepReadout.seriesLabel} inlineOnly />
                                  <span className="wb-cm-readout-comma">,</span>
                                </span>
                              )}
                              <span>
                                <MathText text={sweepReadout.xLabel} inlineOnly />
                                <span className="wb-const-eq">=</span>
                                <strong>{sweepReadout.xText}</strong>
                              </span>
                              <span className="wb-cm-readout-arrow" aria-hidden="true">→</span>
                              <span>
                                <MathText text={sweepReadout.yLabel} inlineOnly />
                                <span className="wb-const-eq">=</span>
                                <strong>
                                  {sweepReadout.yText}
                                  {sweepReadout.yErrText ? ` ± ${sweepReadout.yErrText}` : ''}
                                </strong>
                              </span>
                              {sweepReadout.health && sweepReadout.health !== 'pass' && (
                                <span className={`wb-cm-readout-status is-${sweepReadout.health}`}>
                                  · {sweepReadout.health === 'warn' ? 'unconverged' : sweepReadout.health}
                                </span>
                              )}
                            </>
                          )
                        ) : (
                          <span className="wb-muted">
                            Hover {effectiveSweepMode === 'heatmap' ? 'cell' : 'curve'} to inspect · click to open run
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="wb-study-content-shell">
                <div className="wb-subview-content">
                  {subTab === 'overview' && (
                    <div key={`${studyDetail.study_id}:overview`} className="wb-overview-pane">
                      {viewWarnings.length > 0 && (
                        <div className="wb-overlap-warning" role="status">
                          <strong>Interactive plot warnings:</strong>{' '}
                          {viewWarnings
                            .map((w) => `${basenameOf(w.path)}: ${sanitizeDisplayText(w.error)}`)
                            .join(' · ')}
                        </div>
                      )}

                      {customViews.length > 0 && (
                        <section
                          className="wb-overview-views wb-overview-views-primary"
                          aria-label="Interactive views"
                        >
                          <div className="wb-overview-section-head">
                            <h3 className="wb-section-heading">Interactive Views</h3>
                          </div>
                          <div className="wb-custom-views-list">
                            {customViews.map((view) => (
                              <StudyViewCard
                                key={view.id}
                                view={view}
                                studyDetail={studyDetail}
                                transport={transport}
                                onSelectRunId={handleInspectRun}
                                onDelete={(id) => void handleUnpinOverviewView(id)}
                              />
                            ))}
                          </div>
                        </section>
                      )}

                      {inspectors.length > 0 && (
                        <StudyInspectorsSection
                          studyDetail={studyDetail}
                          transport={transport}
                        />
                      )}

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

                      {selectedGalleryItems.length >= 2 && (
                        <div
                          className="wb-cm-inline-selbar"
                          role="toolbar"
                          aria-label="Selected figures actions"
                          data-testid="gallery-selection-bar"
                        >
                          <span className="wb-cm-rail-sel-count wb-num">
                            {selectedGalleryItems.length} figures selected
                          </span>
                          <div className="wb-cm-inline-selbar-actions">
                            <button
                              type="button"
                              className={`wb-btn wb-btn-sm ${compareGalleryOpen ? 'wb-btn-accent' : 'wb-btn-subtle'}`}
                              data-testid="gallery-sel-compare-btn"
                              onClick={() => setCompareGalleryOpen((v) => !v)}
                            >
                              {compareGalleryOpen
                                ? 'Hide comparison'
                                : `Compare (${Math.min(4, selectedGalleryItems.length)})`}
                            </button>
                            <button
                              type="button"
                              className="wb-btn wb-btn-subtle wb-btn-sm"
                              data-testid="gallery-sel-quote-btn"
                              onClick={handleQuoteFiguresBatch}
                            >
                              Quote
                            </button>
                            <button
                              type="button"
                              className="wb-btn wb-btn-subtle wb-btn-sm"
                              onClick={handleOpenFiguresSplitBatch}
                            >
                              Open Split ({Math.min(4, selectedGalleryItems.length)})
                            </button>
                            <button
                              type="button"
                              className="wb-btn wb-btn-subtle wb-btn-sm"
                              onClick={() => void handleCopyFigurePathsBatch()}
                            >
                              Copy paths
                            </button>
                            <button
                              type="button"
                              className="wb-btn wb-btn-subtle wb-btn-sm"
                              onClick={() => {
                                setCompareFigPaths([]);
                                setCompareGalleryOpen(false);
                              }}
                            >
                              Clear
                            </button>
                          </div>
                        </div>
                      )}

                      {compareGalleryOpen && compareGalleryPair.length >= 2 && (
                        <section className="wb-gallery-compare" aria-label="Side-by-side plot comparison">
                          <div className="wb-pane-toolbar">
                            <span className="wb-section-heading">
                              Side-by-Side Comparison ({compareGalleryPair.length})
                            </span>
                            <button
                              type="button"
                              className="wb-btn wb-btn-subtle wb-btn-sm"
                              onClick={() => {
                                setCompareFigPaths([]);
                                setCompareGalleryOpen(false);
                              }}
                            >
                              Clear comparison
                            </button>
                          </div>
                          <div
                            className={`wb-gallery-compare-grid ${
                              compareGalleryPair.length === 3 ? 'is-three-up' : ''
                            }`}
                          >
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
                                  <div className="wb-gallery-cap-meta">
                                    <span className="wb-gallery-name wb-truncate" title={fig.name}>
                                      <MathText text={fig.displayTitle} inlineOnly />
                                    </span>
                                  </div>
                                  {fig.caption && (
                                    <p className="wb-gallery-cap-desc">
                                      <MathText text={fig.caption} inlineOnly />
                                    </p>
                                  )}
                                  <div className="wb-gallery-cap-actions">
                                    <button
                                      type="button"
                                      className="wb-btn wb-btn-subtle wb-btn-xs"
                                      data-testid="quote-figure-btn"
                                      onClick={() => handleQuoteFigure(fig)}
                                    >
                                      Quote
                                    </button>
                                    <button
                                      type="button"
                                      className="wb-btn wb-btn-subtle wb-btn-xs"
                                      title="Open beside workbench"
                                      onClick={(ev) =>
                                        openFigureFile(transport, fig.path, 'split', ev.currentTarget)
                                      }
                                    >
                                      Split
                                    </button>
                                    <button
                                      type="button"
                                      className="wb-btn wb-btn-subtle wb-btn-xs"
                                      title="Open in new window"
                                      onClick={(ev) =>
                                        openFigureFile(transport, fig.path, 'window', ev.currentTarget)
                                      }
                                    >
                                      Window
                                    </button>
                                  </div>
                                </figcaption>
                              </figure>
                            ))}
                          </div>
                        </section>
                      )}

                      {galleryItems.length === 0 &&
                      customViews.length === 0 &&
                      inspectors.length === 0 ? (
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
                                {(() => {
                                  const secondaryLabels = visibleSubTabs
                                    .filter((t) => t.secondary)
                                    .map((t) => t.label);
                                  if (secondaryLabels.length === 0) {
                                    return 'Run or attach a plot to populate this study.';
                                  }
                                  const joined =
                                    secondaryLabels.length === 1
                                      ? secondaryLabels[0]
                                      : `${secondaryLabels.slice(0, -1).join(', ')} or ${secondaryLabels[secondaryLabels.length - 1]}`;
                                  return `Switch to ${joined} to inspect datasets and observables.`;
                                })()}
                              </p>
                            </>
                          )}
                        </div>
                      ) : (
                        <>
                          {galleryItems.length > 0 && (customViews.length > 0 || inspectors.length > 0) && (
                            <div className="wb-overview-section-head wb-overview-figures-head">
                              <h3 className="wb-section-heading">Summary Figures</h3>
                            </div>
                          )}
                          {galleryItems.length > 0 && (
                            <div
                              className={`wb-gallery-grid ${galleryItems.length === 1 ? 'is-single' : ''} ${
                                compareFigPaths.length > 0 ? 'has-multi-select' : ''
                              }`}
                            >
                              {galleryItems.map((fig) => {
                                const isSelectedFig = compareFigPaths.includes(fig.path);
                                const toggleFigSelection = (openCompareIfPair = false) => {
                                  setCompareFigPaths((prev) => {
                                    const next = prev.includes(fig.path)
                                      ? prev.filter((p) => p !== fig.path)
                                      : [...prev, fig.path];
                                    if (next.length < 2) {
                                      setCompareGalleryOpen(false);
                                    } else if (openCompareIfPair) {
                                      setCompareGalleryOpen(true);
                                    }
                                    return next;
                                  });
                                };
                                return (
                                  <figure
                                    key={fig.path}
                                    className={`wb-gallery-card ${isSelectedFig ? 'is-multi-checked' : ''}`}
                                    data-figure-path={fig.path}
                                    data-multi-checked={isSelectedFig ? 'true' : undefined}
                                  >
                                    <div className="wb-gallery-img-wrap">
                                      {galleryItems.length >= 2 && (
                                        <label
                                          className="wb-gallery-select-check"
                                          title="Select figure for batch actions"
                                          onClick={(ev) => ev.stopPropagation()}
                                        >
                                          <input
                                            type="checkbox"
                                            className="wb-cm-row-check"
                                            aria-label={`Select ${fig.displayTitle}`}
                                            checked={isSelectedFig}
                                            onChange={() => toggleFigSelection(false)}
                                          />
                                        </label>
                                      )}
                                      <button
                                        type="button"
                                        className="wb-figure-zoom-trigger"
                                        aria-label={`Inspect ${fig.displayTitle}`}
                                        onClick={(ev) => {
                                          if ((ev.metaKey || ev.ctrlKey || ev.shiftKey) && galleryItems.length >= 2) {
                                            ev.preventDefault();
                                            toggleFigSelection(false);
                                            return;
                                          }
                                          setLightboxFig(fig);
                                        }}
                                      >
                                        <div className="wb-figure-mat">
                                          <img
                                            src={fig.src}
                                            alt={fig.displayTitle}
                                            className="wb-gallery-img"
                                            loading="eager"
                                          />
                                        </div>
                                        <span className="wb-cm-zoom-hint" aria-hidden="true">
                                          Expand ↗
                                        </span>
                                      </button>
                                    </div>
                                    <figcaption className="wb-gallery-cap">
                                      <div className="wb-gallery-cap-meta">
                                        <span className="wb-gallery-name wb-truncate" title={fig.name}>
                                          <MathText text={fig.displayTitle} inlineOnly />
                                        </span>
                                      </div>
                                      {fig.caption && (
                                        <p className="wb-gallery-cap-desc">
                                          <MathText text={fig.caption} inlineOnly />
                                        </p>
                                      )}
                                      <div className="wb-gallery-cap-actions">
                                        <button
                                          type="button"
                                          className="wb-btn wb-btn-subtle wb-btn-xs"
                                          data-testid="quote-figure-btn"
                                          title="Quote this figure in Acpira"
                                          onClick={() => handleQuoteFigure(fig)}
                                        >
                                          Quote
                                        </button>
                                        {galleryItems.length >= 2 && (
                                          <button
                                            type="button"
                                            className={`wb-btn wb-btn-subtle wb-btn-xs ${isSelectedFig ? 'is-active' : ''}`}
                                            aria-pressed={isSelectedFig}
                                            onClick={() => toggleFigSelection(true)}
                                          >
                                            {isSelectedFig ? 'Selected' : 'Compare'}
                                          </button>
                                        )}
                                        <button
                                          type="button"
                                          className="wb-btn wb-btn-subtle wb-btn-xs"
                                          title="Open beside workbench"
                                          onClick={(ev) =>
                                            openFigureFile(transport, fig.path, 'split', ev.currentTarget)
                                          }
                                        >
                                          Split
                                        </button>
                                        <button
                                          type="button"
                                          className="wb-btn wb-btn-subtle wb-btn-xs"
                                          title="Open in new window"
                                          onClick={(ev) =>
                                            openFigureFile(transport, fig.path, 'window', ev.currentTarget)
                                          }
                                        >
                                          Window
                                        </button>
                                      </div>
                                    </figcaption>
                                  </figure>
                                );
                              })}
                            </div>
                          )}

                        </>
                      )}
                    </div>
                  )}

                  {subTab === 'data' && (
                    <DatasetBrowserPane
                      studyDetail={studyDetail}
                      transport={transport}
                      initialFilePath={browseDataPath}
                      onRefreshStudy={onRefreshAll}
                      onDeliverQuote={(text, label) => void deliverQuote(text, label)}
                      onShowToast={(msg, tone) => showToast(msg, tone)}
                    />
                  )}

                  {subTab === 'runs' && (
                    <ComparisonPane
                      key={`${studyDetail.study_id}:runs`}
                      studyDetail={studyDetail}
                      studies={studies}
                      transport={transport}
                      onSelectRunId={handleInspectRun}
                      initialCompareStudyB={compareStudyRequest}
                      onConsumeCompareStudyB={handleConsumeCompareStudyB}
                      onRefreshStudy={onRefreshAll}
                      onDeliverQuote={(text, label, meta) => void deliverQuote(text, label, meta)}
                      onShowToast={(msg, tone) => showToast(msg, tone)}
                    />
                  )}

                  {subTab === 'sweep' && isMultiRunSweep && (
                    <div key={`${studyDetail.study_id}:sweep`} className="wb-explore-pane">
                      {effectiveSweepMode === 'heatmap' ? (
                        <HeatmapExplorer
                          studyDetail={studyDetail}
                          transport={transport}
                          onRefreshStudy={onRefreshAll}
                          onSelectRunId={handleInspectRun}
                          modeSwitchSlot={sweepModeSwitch}
                          onHoverReadout={setSweepReadout}
                        />
                      ) : (
                        <>
                          {/* Unified Row 2 for 1D Curve: underline observable strip + inline controls */}
                          <div className="wb-cm-sweep-bar">
                            <div className="wb-cm-obs-tabs" role="group" aria-label="Observables to plot">
                              {rankedObservables.map((ok) => {
                                const active = exploreYKeys.includes(ok);
                                const lbl = humanizePhysicsKey(ok, obsLabels);
                                return (
                                  <button
                                    key={ok}
                                    type="button"
                                    className={`wb-cm-obs-tab ${active ? 'is-active' : ''}`}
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

                            <div className="wb-cm-sweep-controls">
                              {sweepModeSwitch}
                              {sweepModeSwitch && <span className="wb-cm-ctrl-sep" aria-hidden="true" />}

                              <label className="wb-inline-select">
                                <span className="wb-inline-select-lbl">X</span>
                                <select
                                  className="wb-select wb-select-sm"
                                  aria-label="Sweep X axis"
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
                                    className="wb-select wb-select-sm"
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

                              <span className="wb-cm-ctrl-sep" aria-hidden="true" />

                              <button
                                type="button"
                                className={`wb-cm-flat-toggle ${exploreXScale === 'log' ? 'is-active' : ''}`}
                                aria-pressed={exploreXScale === 'log'}
                                onClick={() =>
                                  setExploreXScale((s) => (s === 'linear' ? 'log' : 'linear'))
                                }
                              >
                                Log X
                              </button>
                              <button
                                type="button"
                                className={`wb-cm-flat-toggle ${exploreYScale === 'log' ? 'is-active' : ''}`}
                                aria-pressed={exploreYScale === 'log'}
                                onClick={() =>
                                  setExploreYScale((s) => (s === 'linear' ? 'log' : 'linear'))
                                }
                              >
                                Log Y
                              </button>

                              <div className="wb-custom-view-actions">
                                {exploreSaveNotice && (
                                  <span className="wb-cm-notice wb-num" role="status">
                                    {exploreSaveNotice}
                                  </span>
                                )}
                                <button
                                  type="button"
                                  className="wb-btn wb-btn-subtle wb-btn-sm"
                                  onClick={() => void handlePinCurveToOverview()}
                                >
                                  Pin to Overview
                                </button>
                              </div>
                            </div>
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
                            frameless={true}
                            hidePinnedReadout={true}
                            onHoverReadout={setSweepReadout}
                            onSelectRunId={handleInspectRun}
                          />
                        </>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </section>

        {(isDockedLayout ? Boolean(inspectedRunEntry) : runDrawerPresence.mounted) &&
          (isDockedLayout ? inspectedRunEntry : retainedRunEntry) &&
          studyDetail && (
            <RunInspectorDrawer
              run={(isDockedLayout ? inspectedRunEntry! : retainedRunEntry!).run}
              runIndex={(isDockedLayout ? inspectedRunEntry! : retainedRunEntry!).idx}
              studyDetail={studyDetail}
              transport={transport}
              state={isDockedLayout ? 'open' : runDrawerPresence.dataState}
              docked={isDockedLayout}
              width={inspectorWidth}
              minWidth={INSPECTOR_MIN_WIDTH}
              maxWidth={INSPECTOR_MAX_WIDTH}
              isResizing={resizingPane === 'inspector'}
              onResizeStart={(ev) => handlePaneResizeStart('inspector', ev)}
              onResizeKeyDown={(ev) => handlePaneResizeKeyDown('inspector', ev)}
              onClose={() => setInspectedRunId(null)}
              onBrowseDataFile={(path) => {
                setBrowseDataPath(path);
                setSubTab('data');
                setInspectedRunId(null);
              }}
            />
          )}
      </div>

      {toast && (
        <div
          key={toast.id}
          className={`wb-map-toast is-${toast.tone}`}
          role="status"
          aria-live="polite"
          data-testid="compute-toast"
          style={
            toast.action
              ? { pointerEvents: 'auto', display: 'inline-flex', alignItems: 'center', gap: 10 }
              : undefined
          }
        >
          <span>{toast.message}</span>
          {toast.action && (
            <button
              type="button"
              className="wb-link-btn"
              style={{ flex: 'none', fontWeight: 600 }}
              onClick={() => {
                const act = toast.action;
                setToast(null);
                if (act) void act.onClick();
              }}
            >
              {toast.action.label}
            </button>
          )}
        </div>
      )}

      {lightboxFig && (
        <ExpandedSlideView
          src={lightboxFig.src}
          alt={lightboxFig.displayTitle}
          figurePath={lightboxFig.path}
          figureFilename={lightboxFig.name}
          figureCaption={lightboxFig.caption}
          eyebrow={studyDetail ? stripLatexToAccessibleText(cleanStudyTitle(studyDetail)) : undefined}
          title={lightboxFig.displayTitle}
          badges={
            studyDetail && detailBadge ? (
              <span className={`wb-cm-inline-status is-${detailBadge.tone}`}>
                <span
                  className={`wb-dot wb-dot-health-${detailBadge.tone}`}
                  aria-hidden="true"
                />
                <span>{detailBadge.label}</span>
              </span>
            ) : undefined
          }
          punchline={
            studyDetail?.scientific_intent &&
            studyDetail.scientific_intent.trim() !== cleanStudyTitle(studyDetail)
              ? studyDetail.scientific_intent
              : undefined
          }
          notesHeading="Study Context"
          notesContent={
            visiblePhysicalConstants.length > 0 ? (
              <dl className="wb-regime-table">
                {visiblePhysicalConstants.map(([k, v]) => (
                  <div key={k} className="wb-regime-row">
                    <dt className="wb-regime-key">
                      <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                    </dt>
                    <dd className="wb-regime-val wb-num">{formatNumber(v)}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="wb-muted" style={{ margin: 0 }}>
                Source file: <code className="wb-inline-code">{lightboxFig.path}</code>
              </p>
            )
          }
          actions={
            <button
              type="button"
              className="wb-btn wb-btn-subtle wb-btn-compact"
              data-testid="expanded-quote-figure-btn"
              onClick={() => handleQuoteFigure(lightboxFig)}
            >
              Quote
            </button>
          }
          transport={transport}
          onClose={() => setLightboxFig(null)}
        />
      )}
    </div>
  );
}
