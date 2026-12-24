import { useCallback, useEffect, useRef, useState } from 'react';

import { formatClaimCount, formatRunCount } from './physicsFormat';
import type {
  ClusterStatusData,
  FocusRequest,
  GraphData,
  OverviewData,
  StudyDetail,
  StudySummary,
  ThemeMode,
  WorkbenchTab,
  WorkbenchTransport,
} from './types';
import { ComputeMatrixView } from './components/ComputeMatrixView';
import { KnowledgeMapView } from './components/KnowledgeMapView';

export interface WorkbenchAppProps {
  transport: WorkbenchTransport;
  initialTab: WorkbenchTab;
  initialTheme: ThemeMode;
  initialFocusId?: string | null;
  initialStudyId?: string | null;
  standalone?: boolean;
  onChangeTheme?: (theme: ThemeMode) => void;
  fileNotice?: string | null;
  onDismissFileNotice?: () => void;
}

export function WorkbenchApp({
  transport,
  initialTab,
  initialTheme,
  initialFocusId,
  initialStudyId,
  standalone = false,
  onChangeTheme,
  fileNotice,
  onDismissFileNotice,
}: WorkbenchAppProps) {
  const [tab, setTab] = useState<WorkbenchTab>(initialTab);
  const [theme, setTheme] = useState<ThemeMode>(initialTheme);
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [graph, setGraph] = useState<GraphData | null>(null);
  const focusSeqRef = useRef(initialFocusId?.trim() ? 1 : 0);
  const [focusRequest, setFocusRequest] = useState<FocusRequest | null>(() => {
    const trimmed = initialFocusId?.trim();
    return trimmed ? { id: trimmed, seq: 1 } : null;
  });

  const [studyFilter, setStudyFilter] = useState<'active' | 'pinned' | 'archived'>('active');
  const [studies, setStudies] = useState<StudySummary[]>([]);
  const [studyCounts, setStudyCounts] = useState({
    active: 0,
    pinned: 0,
    archived: 0,
    all: 0,
    total_runs: 0,
  });
  const [selectedStudyId, setSelectedStudyId] = useState<string | null>(
    () => initialStudyId?.trim() || null,
  );
  const pinnedStudyIdRef = useRef<string | null>(initialStudyId?.trim() || null);
  const studyFilterRef = useRef<'active' | 'pinned' | 'archived'>(studyFilter);
  studyFilterRef.current = studyFilter;
  const [studyDetail, setStudyDetail] = useState<StudyDetail | null>(null);
  const [clusterStatus, setClusterStatus] = useState<ClusterStatusData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [refreshFeedback, setRefreshFeedback] = useState(false);
  const [headerActionSlot, setHeaderActionSlot] = useState<HTMLDivElement | null>(null);

  const graphSeq = useRef(0);
  const studiesSeq = useRef(0);
  const detailSeq = useRef(0);
  const refreshFeedbackTimerRef = useRef<number | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    onChangeTheme?.(theme);
  }, [theme, onChangeTheme]);

  const loadGraphAndOverview = useCallback(async () => {
    const seq = ++graphSeq.current;
    try {
      setError(null);
      const [ov, gr, cl] = await Promise.all([
        transport.call<OverviewData>('workbench.overview'),
        transport.call<GraphData>('kg.graph'),
        transport.call<ClusterStatusData>('cluster.status'),
      ]);
      if (seq !== graphSeq.current) return;
      setOverview(ov);
      setGraph(gr);
      setClusterStatus(cl);
    } catch (err) {
      if (seq !== graphSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load workspace data');
    } finally {
      if (seq === graphSeq.current) {
        setInitialLoading(false);
      }
    }
  }, [transport]);

  const loadStudies = useCallback(async () => {
    const seq = ++studiesSeq.current;
    try {
      const res = await transport.call<{
        studies: StudySummary[];
        counts: { active: number; pinned: number; archived: number; all: number; total_runs: number };
      }>('studies.list', { filter: studyFilter });
      if (seq !== studiesSeq.current) return;
      const list = res.studies ?? [];
      setStudies(list);
      if (res.counts) setStudyCounts(res.counts);
      const pinnedId = pinnedStudyIdRef.current;
      if (pinnedId) {
        if (list.some((s) => s.study_id === pinnedId)) {
          pinnedStudyIdRef.current = null;
        }
        setSelectedStudyId(pinnedId);
      } else {
        setSelectedStudyId((cur) =>
          cur && list.some((s) => s.study_id === cur) ? cur : (list[0]?.study_id ?? null),
        );
      }
    } catch (err) {
      if (seq !== studiesSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load studies');
    }
  }, [transport, studyFilter]);

  const loadStudyDetail = useCallback(async () => {
    const seq = ++detailSeq.current;
    if (!selectedStudyId) {
      setStudyDetail(null);
      return;
    }
    try {
      const det = await transport.call<StudyDetail>('studies.detail', {
        study_id: selectedStudyId,
      });
      if (seq !== detailSeq.current) return;
      setStudyDetail(det);
      if (pinnedStudyIdRef.current === selectedStudyId) {
        const curFilter = studyFilterRef.current;
        if (det.archived && curFilter !== 'archived') {
          setStudyFilter('archived');
        } else if (!det.archived && curFilter === 'archived') {
          setStudyFilter('active');
        } else if (!det.pinned && curFilter === 'pinned') {
          setStudyFilter('active');
        }
      }
    } catch (err) {
      if (seq !== detailSeq.current) return;
      if (pinnedStudyIdRef.current === selectedStudyId) {
        pinnedStudyIdRef.current = null;
      }
      setError(err instanceof Error ? err.message : 'Unable to load study detail');
    }
  }, [transport, selectedStudyId]);

  const refreshAll = useCallback(async () => {
    await Promise.all([loadGraphAndOverview(), loadStudies()]);
    await loadStudyDetail();
  }, [loadGraphAndOverview, loadStudies, loadStudyDetail]);

  const handleRetryLoad = useCallback(async () => {
    if (graph === null) {
      setInitialLoading(true);
    }
    await refreshAll();
  }, [graph, refreshAll]);

  const handleManualRefresh = useCallback(async () => {
    if (isRefreshing) return;
    setIsRefreshing(true);
    setRefreshFeedback(false);
    try {
      await refreshAll();
      setRefreshFeedback(true);
      if (refreshFeedbackTimerRef.current !== null) {
        window.clearTimeout(refreshFeedbackTimerRef.current);
      }
      refreshFeedbackTimerRef.current = window.setTimeout(() => {
        setRefreshFeedback(false);
        refreshFeedbackTimerRef.current = null;
      }, 1800);
    } finally {
      setIsRefreshing(false);
    }
  }, [isRefreshing, refreshAll]);

  useEffect(() => {
    return () => {
      if (refreshFeedbackTimerRef.current !== null) {
        window.clearTimeout(refreshFeedbackTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    void loadGraphAndOverview();
  }, [loadGraphAndOverview]);

  useEffect(() => {
    void loadStudies();
  }, [loadStudies]);

  useEffect(() => {
    void loadStudyDetail();
  }, [loadStudyDetail]);

  const hasRunningStudy = studies.some((s) => (s.running_count ?? 0) > 0);
  useEffect(() => {
    if (!hasRunningStudy) return;
    const timer = window.setInterval(() => {
      void loadStudies();
      void loadStudyDetail();
    }, 1200);
    return () => window.clearInterval(timer);
  }, [hasRunningStudy, loadStudies, loadStudyDetail]);

  useEffect(() => {
    const unsubTheme = transport.onThemeChange?.((nextTheme) => setTheme(nextTheme));
    const unsubRefresh = transport.onRefresh?.(() => {
      void refreshAll();
    });
    const unsubNav = transport.onNavigate?.((ev) => {
      setTab(ev.view);
      const nextFocusId = ev.focusId?.trim();
      const nextStudyId = ev.studyId?.trim();
      if (ev.refresh) {
        setError(null);
        setInitialLoading(true);
        setGraph(null);
        setOverview(null);
        setClusterStatus(null);
        setStudies([]);
        setStudyDetail(null);
        pinnedStudyIdRef.current = nextStudyId || null;
        setSelectedStudyId(nextStudyId || null);
      } else if (nextStudyId) {
        pinnedStudyIdRef.current = nextStudyId;
        setSelectedStudyId(nextStudyId);
      }
      if (nextFocusId) {
        focusSeqRef.current += 1;
        setFocusRequest({ id: nextFocusId, seq: focusSeqRef.current });
      }
      if (ev.refresh) void refreshAll();
    });
    return () => {
      unsubTheme?.();
      unsubRefresh?.();
      unsubNav?.();
    };
  }, [transport, refreshAll]);

  const handlePollCluster = useCallback(async () => {
    const next = await transport.call<ClusterStatusData>('cluster.poll');
    setClusterStatus(next);
  }, [transport]);

  const handleResetBreaker = useCallback(
    async (cluster: string) => {
      const next = await transport.call<ClusterStatusData>('cluster.reset_breaker', { cluster });
      setClusterStatus(next);
    },
    [transport],
  );

  const handleTogglePin = useCallback(
    async (studyId: string) => {
      await transport.call('studies.toggle_pin', { study_id: studyId });
      await Promise.all([loadStudies(), loadStudyDetail()]);
    },
    [transport, loadStudies, loadStudyDetail],
  );

  const handleToggleArchive = useCallback(
    async (studyId: string) => {
      await transport.call('studies.archive', { study_id: studyId });
      await Promise.all([loadStudies(), loadStudyDetail()]);
    },
    [transport, loadStudies, loadStudyDetail],
  );

  const handleConsumeFocusRequest = useCallback((seq: number) => {
    setFocusRequest((cur) => (cur && cur.seq === seq ? null : cur));
  }, []);

  const handleSelectStudy = useCallback((studyId: string) => {
    pinnedStudyIdRef.current = null;
    setSelectedStudyId(studyId);
  }, []);

  const handleChangeStudyFilter = useCallback((nextFilter: 'active' | 'pinned' | 'archived') => {
    pinnedStudyIdRef.current = null;
    setStudyFilter(nextFilter);
  }, []);

  const handleOpenComputeView = useCallback(
    (studyId?: string | null) => {
      if (transport.openView) {
        void transport.openView('compute', { studyId: studyId ?? undefined });
        return;
      }
      if (studyId) {
        pinnedStudyIdRef.current = studyId;
        setSelectedStudyId(studyId);
      }
      setTab('compute');
    },
    [transport],
  );

  const viewSubtitle = standalone
    ? overview
      ? `${formatClaimCount(overview.claims_count)} · ${formatRunCount(overview.runs_count)}`
      : 'Knowledge Map & Sweep Matrix'
    : tab === 'knowledge'
      ? overview
        ? `Knowledge Map · ${formatClaimCount(overview.claims_count)}${
            overview.stale_claims > 0 ? ` · ${overview.stale_claims} stale` : ''
          }`
        : 'Knowledge Map'
      : overview
        ? `Compute Matrix · ${overview.studies_count} ${
            overview.studies_count === 1 ? 'study' : 'studies'
          } · ${formatRunCount(overview.runs_count)}`
        : 'Compute Matrix';

  return (
    <div className="wb-root" data-theme={theme}>
      <header className="wb-topbar">
        <div className="wb-topbar-left">
          <div className="wb-brand-block">
            <h1 className="wb-project-name">
              {overview?.project_name || 'Lemmata Workbench'}
            </h1>
            <span className="wb-project-sub wb-num">{viewSubtitle}</span>
          </div>

          {standalone && (
            <nav className="wb-nav-tabs" role="tablist" aria-label="Workbench views">
              <button
                type="button"
                role="tab"
                aria-selected={tab === 'knowledge'}
                className={`wb-nav-tab ${tab === 'knowledge' ? 'is-active' : ''}`}
                onClick={() => setTab('knowledge')}
              >
                <span>Knowledge Map</span>
                {overview && overview.stale_claims > 0 && (
                  <span className="wb-badge-warn wb-num">{overview.stale_claims} stale</span>
                )}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === 'compute'}
                className={`wb-nav-tab ${tab === 'compute' ? 'is-active' : ''}`}
                onClick={() => setTab('compute')}
              >
                <span>Compute Matrix</span>
                {overview && overview.studies_count > 0 && (
                  <span className="wb-nav-count wb-num">{overview.studies_count}</span>
                )}
              </button>
            </nav>
          )}
        </div>

        <div className="wb-topbar-right">
          {standalone && (
            <button
              type="button"
              className="wb-btn wb-btn-subtle"
              onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            >
              {theme === 'dark' ? 'Light theme' : 'Dark theme'}
            </button>
          )}
          <div ref={setHeaderActionSlot} className="wb-topbar-slot" />
          {refreshFeedback && !isRefreshing && (
            <span className="wb-refresh-done wb-num" role="status" aria-live="polite">
              Refreshed
            </span>
          )}
          <button
            type="button"
            className={`wb-btn wb-btn-subtle wb-refresh-btn ${isRefreshing ? 'is-refreshing' : ''}`}
            disabled={isRefreshing}
            aria-busy={isRefreshing}
            onClick={() => void handleManualRefresh()}
          >
            <svg
              width="13"
              height="13"
              viewBox="0 0 16 16"
              fill="none"
              className={`wb-refresh-icon ${isRefreshing ? 'is-spinning' : ''}`}
              aria-hidden="true"
            >
              <path
                d="M13.5 8a5.5 5.5 0 1 1-1.35-3.6M13.5 2.5v2.4h-2.4"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span>{isRefreshing ? 'Refreshing…' : 'Refresh'}</span>
          </button>
        </div>
      </header>

      {error && (
        <div className="wb-banner-error" role="alert">
          <span>{error}</span>
          <button
            type="button"
            className="wb-link-btn"
            onClick={() => setError(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      {fileNotice && (
        <div className="wb-banner-info" role="status">
          <span>
            Open <strong>{fileNotice}</strong> inside VS Code with H5Web to browse HDF5 datasets.
          </span>
          {onDismissFileNotice && (
            <button type="button" className="wb-link-btn" onClick={onDismissFileNotice}>
              Dismiss
            </button>
          )}
        </div>
      )}

      <main className="wb-main">
        {isRefreshing && <div className="wb-refresh-bar" aria-hidden="true" />}
        {tab === 'knowledge' ? (
          <KnowledgeMapView
            graph={graph}
            loading={initialLoading}
            loadError={error}
            onRetry={handleRetryLoad}
            refreshing={isRefreshing}
            headerActionSlot={headerActionSlot}
            transport={transport}
            theme={theme}
            focusRequest={focusRequest}
            onConsumeFocusRequest={handleConsumeFocusRequest}
            onRefreshGraph={loadGraphAndOverview}
            onOpenComputeView={handleOpenComputeView}
          />
        ) : (
          <ComputeMatrixView
            studies={studies}
            studyCounts={studyCounts}
            studyFilter={studyFilter}
            onChangeFilter={handleChangeStudyFilter}
            selectedStudyId={selectedStudyId}
            onSelectStudy={handleSelectStudy}
            studyDetail={studyDetail}
            clusterStatus={clusterStatus}
            transport={transport}
            onRefreshAll={refreshAll}
            onPollCluster={handlePollCluster}
            onResetBreaker={handleResetBreaker}
            onTogglePin={handleTogglePin}
            onToggleArchive={handleToggleArchive}
          />
        )}
      </main>
    </div>
  );
}
