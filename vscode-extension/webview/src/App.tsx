import { useCallback, useEffect, useRef, useState } from 'react';

import { formatClaimCount, formatRunCount } from './physicsFormat';
import type {
  ClusterStatusData,
  FocusRequest,
  GraphData,
  OverviewData,
  ResearchFrontierData,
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
  const [frontier, setFrontier] = useState<ResearchFrontierData | null>(null);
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
  const [studyDetail, setStudyDetail] = useState<StudyDetail | null>(null);
  const [clusterStatus, setClusterStatus] = useState<ClusterStatusData | null>(null);
  const [error, setError] = useState<string | null>(null);

  const graphSeq = useRef(0);
  const studiesSeq = useRef(0);
  const detailSeq = useRef(0);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    onChangeTheme?.(theme);
  }, [theme, onChangeTheme]);

  const loadGraphAndOverview = useCallback(async () => {
    const seq = ++graphSeq.current;
    try {
      setError(null);
      const [ov, gr, fr, cl] = await Promise.all([
        transport.call<OverviewData>('workbench.overview'),
        transport.call<GraphData>('kg.graph'),
        transport.call<ResearchFrontierData>('kg.frontier').catch(() => null),
        transport.call<ClusterStatusData>('cluster.status'),
      ]);
      if (seq !== graphSeq.current) return;
      setOverview(ov);
      setGraph(gr);
      setFrontier(fr);
      setClusterStatus(cl);
    } catch (err) {
      if (seq !== graphSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load workspace data');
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
      setSelectedStudyId((cur) =>
        cur && list.some((s) => s.study_id === cur) ? cur : (list[0]?.study_id ?? null),
      );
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
    } catch (err) {
      if (seq !== detailSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load study detail');
    }
  }, [transport, selectedStudyId]);

  const refreshAll = useCallback(async () => {
    await Promise.all([loadGraphAndOverview(), loadStudies()]);
    await loadStudyDetail();
  }, [loadGraphAndOverview, loadStudies, loadStudyDetail]);

  useEffect(() => {
    void loadGraphAndOverview();
  }, [loadGraphAndOverview]);

  useEffect(() => {
    void loadStudies();
  }, [loadStudies]);

  useEffect(() => {
    void loadStudyDetail();
  }, [loadStudyDetail]);

  useEffect(() => {
    const unsubTheme = transport.onThemeChange?.((nextTheme) => setTheme(nextTheme));
    const unsubRefresh = transport.onRefresh?.(() => {
      void refreshAll();
    });
    const unsubNav = transport.onNavigate?.((ev) => {
      setTab(ev.view);
      if (ev.refresh) {
        setGraph(null);
      }
      const nextFocusId = ev.focusId?.trim();
      if (nextFocusId) {
        focusSeqRef.current += 1;
        setFocusRequest({ id: nextFocusId, seq: focusSeqRef.current });
      }
      const nextStudyId = ev.studyId?.trim();
      if (nextStudyId) setSelectedStudyId(nextStudyId);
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

  return (
    <div className="wb-root" data-theme={theme}>
      <header className="wb-topbar">
        <div className="wb-topbar-left">
          <div className="wb-brand-block">
            <h1 className="wb-project-name">
              {overview?.project_name || 'Lemmata Workbench'}
            </h1>
            <span className="wb-project-sub wb-num">
              {overview
                ? `${formatClaimCount(overview.claims_count)} · ${formatRunCount(overview.runs_count)}`
                : 'Knowledge Map & Sweep Matrix'}
            </span>
          </div>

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
          <button
            type="button"
            className="wb-btn wb-btn-subtle"
            onClick={() => void refreshAll()}
          >
            Refresh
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
        {tab === 'knowledge' ? (
          <KnowledgeMapView
            graph={graph}
            frontier={frontier}
            transport={transport}
            theme={theme}
            focusRequest={focusRequest}
            onConsumeFocusRequest={handleConsumeFocusRequest}
            onRefreshGraph={loadGraphAndOverview}
          />
        ) : (
          <ComputeMatrixView
            studies={studies}
            studyCounts={studyCounts}
            studyFilter={studyFilter}
            onChangeFilter={setStudyFilter}
            selectedStudyId={selectedStudyId}
            onSelectStudy={setSelectedStudyId}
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
