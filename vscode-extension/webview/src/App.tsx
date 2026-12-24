import { useCallback, useEffect, useRef, useState } from 'react';

import { formatClaimCount, formatRunCount } from './physicsFormat';
import type {
  ClusterStatusData,
  FocusRequest,
  GraphData,
  OverviewData,
  RefreshScope,
  StudyDetail,
  StudySummary,
  ThemeMode,
  WorkActivityItem,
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
  const tabRef = useRef<WorkbenchTab>(tab);
  tabRef.current = tab;
  const selectedStudyIdRef = useRef<string | null>(selectedStudyId);
  selectedStudyIdRef.current = selectedStudyId;
  const [studyDetail, setStudyDetail] = useState<StudyDetail | null>(null);
  const [studyDetailLoading, setStudyDetailLoading] = useState(false);
  const [clusterStatus, setClusterStatus] = useState<ClusterStatusData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [refreshFeedback, setRefreshFeedback] = useState(false);
  const [headerActionSlot, setHeaderActionSlot] = useState<HTMLDivElement | null>(null);
  const [isPageVisible, setIsPageVisible] = useState<boolean>(
    () => typeof document === 'undefined' || document.visibilityState === 'visible',
  );

  const graphSeq = useRef(0);
  const computeMetaSeq = useRef(0);
  const studiesSeq = useRef(0);
  const detailSeq = useRef(0);
  const userDetailInFlightRef = useRef(false);
  const studyPollInFlightRef = useRef(false);
  const activityPollInFlightRef = useRef(false);
  const refreshFeedbackTimerRef = useRef<number | null>(null);

  useEffect(() => {
    const onVisibilityChange = () => {
      setIsPageVisible(document.visibilityState === 'visible');
    };
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => document.removeEventListener('visibilitychange', onVisibilityChange);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    onChangeTheme?.(theme);
  }, [theme, onChangeTheme]);

  const loadGraphAndOverview = useCallback(async () => {
    const seq = ++graphSeq.current;
    try {
      setError(null);
      const [ov, gr] = await Promise.all([
        transport.call<OverviewData>('workbench.overview'),
        transport.call<GraphData>('kg.graph'),
      ]);
      if (seq !== graphSeq.current) return;
      setOverview(ov);
      setGraph(gr);
    } catch (err) {
      if (seq !== graphSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load workspace data');
    } finally {
      if (seq === graphSeq.current) {
        setInitialLoading(false);
      }
    }
  }, [transport]);

  const loadComputeOverviewAndCluster = useCallback(async () => {
    const seq = ++computeMetaSeq.current;
    try {
      const [ov, cl] = await Promise.all([
        transport.call<OverviewData>('workbench.overview'),
        transport.call<ClusterStatusData>('cluster.status'),
      ]);
      if (seq !== computeMetaSeq.current) return;
      setOverview(ov);
      setClusterStatus(cl);
    } catch (err) {
      if (seq !== computeMetaSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load workspace overview');
    }
  }, [transport]);

  const loadActivityOnly = useCallback(async () => {
    if (activityPollInFlightRef.current) return;
    activityPollInFlightRef.current = true;
    try {
      const res = await transport.call<{ activities?: WorkActivityItem[] }>('activity.list');
      const nextWork = Array.isArray(res?.activities) ? res.activities : [];
      setGraph((prev) => (prev ? { ...prev, active_work: nextWork } : prev));
    } catch {
      // Ignore transient activity poll failures.
    } finally {
      activityPollInFlightRef.current = false;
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
        selectedStudyIdRef.current = pinnedId;
        setSelectedStudyId(pinnedId);
      } else {
        setSelectedStudyId((cur) => {
          const next = cur && list.some((s) => s.study_id === cur) ? cur : (list[0]?.study_id ?? null);
          selectedStudyIdRef.current = next;
          return next;
        });
      }
    } catch (err) {
      if (seq !== studiesSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load studies');
    }
  }, [transport, studyFilter]);

  const loadStudyDetail = useCallback(
    async (opts?: { background?: boolean }) => {
      const targetStudyId = selectedStudyIdRef.current;
      if (!targetStudyId) {
        detailSeq.current += 1;
        userDetailInFlightRef.current = false;
        setStudyDetail(null);
        setStudyDetailLoading(false);
        return;
      }
      // Never let a background poll tick cancel or race a user-initiated study click.
      if (opts?.background && userDetailInFlightRef.current) {
        return;
      }
      const seq = ++detailSeq.current;
      const isBackground = Boolean(opts?.background);
      if (!isBackground) {
        userDetailInFlightRef.current = true;
        setStudyDetailLoading(true);
      }
      try {
        const det = await transport.call<StudyDetail>('studies.detail', {
          study_id: targetStudyId,
        });
        if (seq !== detailSeq.current || selectedStudyIdRef.current !== targetStudyId) return;
        setStudyDetail(det);
        if (pinnedStudyIdRef.current === targetStudyId) {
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
        if (seq !== detailSeq.current || selectedStudyIdRef.current !== targetStudyId) return;
        if (pinnedStudyIdRef.current === targetStudyId) {
          pinnedStudyIdRef.current = null;
        }
        if (!isBackground) {
          setError(err instanceof Error ? err.message : 'Unable to load study detail');
        }
      } finally {
        if (seq === detailSeq.current) {
          setStudyDetailLoading(false);
          if (!isBackground) {
            userDetailInFlightRef.current = false;
          }
        }
      }
    },
    [transport],
  );

  const refreshStudyProgress = useCallback(async () => {
    if (studyPollInFlightRef.current) return;
    studyPollInFlightRef.current = true;
    try {
      await loadStudies();
      if (!userDetailInFlightRef.current && selectedStudyIdRef.current) {
        await loadStudyDetail({ background: true });
      }
    } finally {
      studyPollInFlightRef.current = false;
    }
  }, [loadStudies, loadStudyDetail]);

  const refreshAll = useCallback(async () => {
    if (tabRef.current === 'knowledge') {
      await loadGraphAndOverview();
      return;
    }
    await Promise.all([loadComputeOverviewAndCluster(), loadStudies()]);
    await loadStudyDetail();
  }, [loadGraphAndOverview, loadComputeOverviewAndCluster, loadStudies, loadStudyDetail]);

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
    if (tab === 'knowledge') {
      void loadGraphAndOverview();
    } else {
      void loadComputeOverviewAndCluster();
    }
  }, [tab, loadGraphAndOverview, loadComputeOverviewAndCluster]);

  useEffect(() => {
    if (tab !== 'compute') return;
    void loadStudies();
  }, [tab, loadStudies]);

  useEffect(() => {
    if (tab !== 'compute') return;
    void loadStudyDetail();
  }, [tab, selectedStudyId, loadStudyDetail]);

  const hasRunningStudy = studies.some((s) => (s.running_count ?? 0) > 0);
  useEffect(() => {
    if (tab !== 'compute' || !hasRunningStudy || !isPageVisible) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      void refreshStudyProgress();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [tab, hasRunningStudy, isPageVisible, refreshStudyProgress]);

  const hasActiveKnowledgeWork = (graph?.active_work ?? []).some(
    (w) => w.state === 'running' || w.state === 'queued' || w.state === 'waiting_input',
  );
  useEffect(() => {
    if (tab !== 'knowledge' || !hasActiveKnowledgeWork || !isPageVisible) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      void loadActivityOnly();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [tab, hasActiveKnowledgeWork, isPageVisible, loadActivityOnly]);

  useEffect(() => {
    const unsubTheme = transport.onThemeChange?.((nextTheme) => setTheme(nextTheme));
    const unsubRefresh = transport.onRefresh?.((scope?: RefreshScope) => {
      if (scope === 'progress') {
        if (tabRef.current === 'knowledge') {
          void loadActivityOnly();
        } else {
          void refreshStudyProgress();
        }
        return;
      }
      void refreshAll();
    });
    const unsubNav = transport.onNavigate?.((ev) => {
      tabRef.current = ev.view;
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
        setStudyDetailLoading(Boolean(nextStudyId));
        pinnedStudyIdRef.current = nextStudyId || null;
        selectedStudyIdRef.current = nextStudyId || null;
        setSelectedStudyId(nextStudyId || null);
      } else if (nextStudyId) {
        pinnedStudyIdRef.current = nextStudyId;
        if (selectedStudyIdRef.current !== nextStudyId) {
          setStudyDetail((cur) => (cur?.study_id === nextStudyId ? cur : null));
          setStudyDetailLoading(true);
        }
        selectedStudyIdRef.current = nextStudyId;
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
  }, [transport, refreshAll, loadActivityOnly, refreshStudyProgress]);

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
    if (selectedStudyIdRef.current !== studyId) {
      setStudyDetail((cur) => (cur?.study_id === studyId ? cur : null));
      setStudyDetailLoading(true);
    }
    selectedStudyIdRef.current = studyId;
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
            studyDetailLoading={studyDetailLoading}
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
