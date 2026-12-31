import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ComponentProps,
  type ComponentType,
} from 'react';

import { isActiveWorkItem } from './activeWork';
import {
  effectiveStatusOf,
  formatClaimCount,
  normalizeClaimKind,
  resolveClaimCrosscheck,
} from './physicsFormat';
import type {
  ClusterStatusData,
  ComputeSubTab,
  FocusRequest,
  GraphData,
  OverviewData,
  RefreshScope,
  StudiesProgressPayload,
  StudyDetail,
  StudyProgressEntry,
  StudySummary,
  ThemeMode,
  WorkActivityItem,
  WorkbenchTab,
  WorkbenchTransport,
} from './types';
import { ComputeMatrixView } from './components/ComputeMatrixView';
import { KnowledgeMapView } from './components/KnowledgeMapView';

type UnifiedComputeProps = ComponentProps<typeof ComputeMatrixView> & {
  headerLeftSlot?: HTMLDivElement | null;
  headerActionSlot?: HTMLDivElement | null;
};

const UnifiedComputeMatrixView: ComponentType<UnifiedComputeProps> = ComputeMatrixView;

function patchGraphForAcceptedClaims(
  prev: GraphData,
  acceptedSet: ReadonlySet<string>,
  clearedSet: ReadonlySet<string>,
): { graph: GraphData; staleCount: number } | null {
  let changed = false;
  const nextNodes = prev.nodes.map((node) => {
    if (acceptedSet.has(node.id)) {
      changed = true;
      return {
        ...node,
        status: 'accepted',
        effective_status: 'accepted',
        ...(node.staleness
          ? {
              staleness: {
                ...node.staleness,
                level: 'fresh' as const,
                severity: 'none' as const,
                causes: [],
                waiting_on: [],
                direct_root_ids: [],
              },
            }
          : {}),
      };
    }
    if (clearedSet.has(node.id)) {
      changed = true;
      return {
        ...node,
        ...(node.status === 'accepted' ? { effective_status: 'accepted' } : {}),
        ...(node.staleness
          ? {
              staleness: {
                ...node.staleness,
                level: 'fresh' as const,
                severity: 'none' as const,
                causes: [],
                waiting_on: [],
                direct_root_ids: [],
              },
            }
          : {}),
      };
    }
    return node;
  });
  if (!changed) return null;

  let accepted = 0;
  let draft = 0;
  let cleanDraft = 0;
  let stale = 0;
  let staleHard = 0;
  let staleSoft = 0;
  let staleIndirect = 0;
  for (const n of nextNodes) {
    const eff = effectiveStatusOf(n);
    if (eff === 'accepted') {
      accepted += 1;
    } else if (eff === 'draft') {
      draft += 1;
      if (
        normalizeClaimKind(n.kind) !== 'question' &&
        resolveClaimCrosscheck(n)?.outcome === 'clean'
      ) {
        cleanDraft += 1;
      }
    }
    if (n.staleness) {
      if (n.staleness.level === 'direct') {
        stale += 1;
        if (n.staleness.severity === 'hard') staleHard += 1;
        else if (n.staleness.severity === 'soft') staleSoft += 1;
      } else if (n.staleness.level === 'indirect') {
        staleIndirect += 1;
      }
    } else if (eff === 'stale') {
      stale += 1;
    }
  }

  let nextCounts: GraphData['counts'];
  if (prev.counts) {
    const { working: _legacyWorking, clean_working: _legacyCleanWorking, ...restCounts } =
      prev.counts;
    nextCounts = {
      ...restCounts,
      accepted,
      draft,
      clean_draft: cleanDraft,
      stale,
      stale_hard: staleHard,
      stale_soft: staleSoft,
      stale_indirect: staleIndirect,
    };
  }

  return {
    graph: {
      ...prev,
      nodes: nextNodes,
      ...(nextCounts ? { counts: nextCounts } : {}),
    },
    staleCount: stale,
  };
}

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
  const graphRef = useRef<GraphData | null>(graph);
  graphRef.current = graph;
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
  const studiesRef = useRef<StudySummary[]>(studies);
  studiesRef.current = studies;
  const studyCountsRef = useRef(studyCounts);
  studyCountsRef.current = studyCounts;
  const prevProgressMapRef = useRef<Record<string, StudyProgressEntry> | null>(null);
  const prevHasActiveRunsRef = useRef<boolean>(false);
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
  const [headerLeftSlot, setHeaderLeftSlot] = useState<HTMLDivElement | null>(null);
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

  const refreshGraphOnly = useCallback(async () => {
    const seq = ++graphSeq.current;
    try {
      setError(null);
      const gr = await transport.call<GraphData>('kg.graph');
      if (seq !== graphSeq.current) return;
      setGraph(gr);
      const claimsCount = gr.counts?.total ?? gr.total_nodes ?? gr.nodes.length;
      const staleClaims =
        gr.counts?.stale ??
        gr.nodes.filter((n) =>
          n.staleness ? n.staleness.level === 'direct' : (n.effective_status ?? n.status) === 'stale',
        ).length;
      const edgesCount = gr.counts?.edges ?? gr.total_edges ?? gr.edges.length;
      setOverview((prev) =>
        prev
          ? {
              ...prev,
              claims_count: claimsCount,
              stale_claims: staleClaims,
              edges_count: edgesCount,
            }
          : prev,
      );
    } catch (err) {
      if (seq !== graphSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load workspace data');
    } finally {
      if (seq === graphSeq.current) {
        setInitialLoading(false);
      }
    }
  }, [transport]);

  const patchAcceptedClaims = useCallback(
    (acceptedIds: string[], clearedIndirect: string[] = []) => {
      const acceptedSet = new Set(acceptedIds);
      const clearedSet = new Set(clearedIndirect);
      if (acceptedSet.size === 0 && clearedSet.size === 0) return;

      const cur = graphRef.current;
      const previewPatched = cur ? patchGraphForAcceptedClaims(cur, acceptedSet, clearedSet) : null;
      if (previewPatched) {
        graphRef.current = previewPatched.graph;
      }

      setGraph((prev) =>
        prev ? (patchGraphForAcceptedClaims(prev, acceptedSet, clearedSet)?.graph ?? prev) : prev,
      );

      if (previewPatched) {
        setOverview((prev) =>
          prev && prev.stale_claims !== previewPatched.staleCount
            ? { ...prev, stale_claims: previewPatched.staleCount }
            : prev,
        );
      }
    },
    [],
  );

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
      studiesRef.current = list;
      setStudies(list);
      prevProgressMapRef.current = null;
      prevHasActiveRunsRef.current = list.some((s) => (s.running_count ?? 0) > 0);
      if (res.counts) {
        studyCountsRef.current = res.counts;
        setStudyCounts(res.counts);
      }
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
      let progressPayload: StudiesProgressPayload | null = null;
      try {
        progressPayload = await transport.call<StudiesProgressPayload>('studies.progress');
      } catch {
        progressPayload = null;
      }

      if (!progressPayload || typeof progressPayload.studies !== 'object' || progressPayload.studies === null) {
        // Graceful fallback when backend does not support lightweight `studies.progress`.
        const prevSelectedId = selectedStudyIdRef.current;
        const prevSelected = prevSelectedId
          ? studiesRef.current.find((s) => s.study_id === prevSelectedId)
          : undefined;
        await loadStudies();
        const nextSelectedId = selectedStudyIdRef.current;
        const nextSelected = nextSelectedId
          ? studiesRef.current.find((s) => s.study_id === nextSelectedId)
          : undefined;
        const selectedChanged =
          Boolean(nextSelectedId) &&
          (nextSelectedId !== prevSelectedId ||
            (prevSelected?.run_count ?? 0) !== (nextSelected?.run_count ?? 0) ||
            (prevSelected?.running_count ?? 0) !== (nextSelected?.running_count ?? 0));
        if (!userDetailInFlightRef.current && selectedChanged) {
          await loadStudyDetail({ background: true });
        }
        return;
      }

      const progressMap = progressPayload.studies;
      const currentStudies = studiesRef.current;
      const currentById = new Map(currentStudies.map((s) => [s.study_id, s]));
      const prevMap = prevProgressMapRef.current;
      const prevHasActive =
        prevHasActiveRunsRef.current || currentStudies.some((s) => (s.running_count ?? 0) > 0);

      let studyAppearedOrDisappeared = false;
      for (const s of currentStudies) {
        if (!(s.study_id in progressMap)) {
          studyAppearedOrDisappeared = true;
          break;
        }
      }
      if (!studyAppearedOrDisappeared) {
        if (prevMap !== null) {
          const prevKeys = Object.keys(prevMap);
          const nextKeys = Object.keys(progressMap);
          if (
            prevKeys.length !== nextKeys.length ||
            nextKeys.some((k) => !(k in prevMap)) ||
            prevKeys.some((k) => !(k in progressMap))
          ) {
            studyAppearedOrDisappeared = true;
          }
        } else {
          const nextKeys = Object.keys(progressMap);
          const hasUnknownKey = nextKeys.some((id) => !currentById.has(id));
          if (
            hasUnknownKey &&
            ((studyCountsRef.current.all > 0 &&
              nextKeys.length > Math.max(studyCountsRef.current.all, currentStudies.length)) ||
              (studyFilterRef.current === 'active' && studyCountsRef.current.archived === 0))
          ) {
            studyAppearedOrDisappeared = true;
          }
        }
      }

      let runCountChanged = false;
      let runningDecreased = false;
      for (const [sid, nextEntry] of Object.entries(progressMap)) {
        const prevEntry = prevMap?.[sid];
        const curStudy = currentById.get(sid);
        if (!prevEntry && !curStudy) continue;
        const prevRunCount = prevEntry ? prevEntry.run_count : (curStudy?.run_count ?? 0);
        const prevRunningCount = prevEntry ? prevEntry.running_count : (curStudy?.running_count ?? 0);
        if (nextEntry.run_count !== prevRunCount) {
          runCountChanged = true;
        }
        if (nextEntry.running_count < prevRunningCount) {
          runningDecreased = true;
        }
      }

      const activeEnded = prevHasActive && !progressPayload.has_active_runs;

      const selectedId = selectedStudyIdRef.current;
      let selectedTransitioned = false;
      if (selectedId) {
        const prevSel = prevMap?.[selectedId];
        const curSel = currentById.get(selectedId);
        const nextSel = progressMap[selectedId];
        if ((prevSel || curSel) && !nextSel) {
          selectedTransitioned = true;
        } else if (!prevSel && !curSel && nextSel) {
          selectedTransitioned = true;
        } else if (nextSel && (prevSel || curSel)) {
          const prevRunCount = prevSel ? prevSel.run_count : (curSel?.run_count ?? 0);
          const prevRunningCount = prevSel ? prevSel.running_count : (curSel?.running_count ?? 0);
          if (
            nextSel.run_count !== prevRunCount ||
            nextSel.running_count !== prevRunningCount
          ) {
            selectedTransitioned = true;
          }
        }
      }

      prevProgressMapRef.current = progressMap;
      prevHasActiveRunsRef.current = Boolean(progressPayload.has_active_runs);

      // Patch live progress counters in place so steady polling does not trigger full reloads.
      setStudies((prev) => {
        let changed = false;
        const next = prev.map((s) => {
          const patch = progressMap[s.study_id];
          if (!patch) return s;
          const liveChanged =
            JSON.stringify(s.live_progress ?? null) !== JSON.stringify(patch.live_progress ?? null);
          if (
            (s.running_count ?? 0) === patch.running_count &&
            (s.planned_count ?? 0) === patch.planned_count &&
            !liveChanged
          ) {
            return s;
          }
          changed = true;
          return {
            ...s,
            running_count: patch.running_count,
            planned_count: patch.planned_count,
            live_progress: patch.live_progress,
          };
        });
        if (changed) {
          studiesRef.current = next;
          return next;
        }
        return prev;
      });

      if (selectedId && progressMap[selectedId]) {
        const patch = progressMap[selectedId];
        setStudyDetail((prev) => {
          if (!prev || prev.study_id !== selectedId) return prev;
          const liveChanged =
            JSON.stringify(prev.live_progress ?? null) !==
            JSON.stringify(patch.live_progress ?? null);
          if (
            (prev.running_count ?? 0) === patch.running_count &&
            (prev.planned_count ?? 0) === patch.planned_count &&
            !liveChanged
          ) {
            return prev;
          }
          return {
            ...prev,
            running_count: patch.running_count,
            planned_count: patch.planned_count,
            live_progress: patch.live_progress,
          };
        });
      }

      const needsFullList =
        studyAppearedOrDisappeared || runCountChanged || runningDecreased || activeEnded;
      if (needsFullList) {
        await loadStudies();
      }
      if (!userDetailInFlightRef.current && selectedTransitioned) {
        await loadStudyDetail({ background: true });
      }
    } finally {
      studyPollInFlightRef.current = false;
    }
  }, [transport, loadStudies, loadStudyDetail]);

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
    try {
      await refreshAll();
    } finally {
      setIsRefreshing(false);
    }
  }, [isRefreshing, refreshAll]);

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

  const hasActiveKnowledgeWork = (graph?.active_work ?? []).some(isActiveWorkItem);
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
      if (ev.subTab) {
        computeSubTabSeqRef.current += 1;
        setComputeSubTabRequest({ subTab: ev.subTab, seq: computeSubTabSeqRef.current });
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

  const [computeSubTabRequest, setComputeSubTabRequest] = useState<{
    subTab: ComputeSubTab;
    seq: number;
  } | null>(null);
  const computeSubTabSeqRef = useRef(0);

  const handleOpenClaimFromCompute = useCallback(
    (claimId: string) => {
      if (!claimId) return;
      if (transport.openView) {
        void transport.openView('knowledge', { focusId: claimId });
        return;
      }
      focusSeqRef.current += 1;
      setFocusRequest({ id: claimId, seq: focusSeqRef.current });
      setTab('knowledge');
    },
    [transport],
  );

  const handleOpenComputeView = useCallback(
    (studyId?: string | null, subTab?: ComputeSubTab) => {
      if (transport.openView) {
        void transport.openView('compute', { studyId: studyId ?? undefined, subTab });
        return;
      }
      if (studyId) {
        pinnedStudyIdRef.current = studyId;
        if (selectedStudyIdRef.current !== studyId) {
          setStudyDetail((cur) => (cur?.study_id === studyId ? cur : null));
          setStudyDetailLoading(true);
        }
        selectedStudyIdRef.current = studyId;
        setSelectedStudyId(studyId);
      }
      if (subTab) {
        computeSubTabSeqRef.current += 1;
        setComputeSubTabRequest({ subTab, seq: computeSubTabSeqRef.current });
      }
      setTab('compute');
    },
    [transport],
  );

  const compactCountLabel = overview
    ? tab === 'knowledge'
      ? formatClaimCount(overview.claims_count)
      : `${overview.studies_count} ${overview.studies_count === 1 ? 'study' : 'studies'}`
    : null;

  return (
    <div className="wb-root" data-theme={theme} data-standalone={standalone ? 'true' : undefined}>
      <header className="wb-topbar">
        <div className="wb-topbar-lead">
          <div className="wb-brand-block">
            <h1 className="wb-project-name wb-truncate" title={overview?.project_name || 'Lemmata Workbench'}>
              {overview?.project_name || 'Lemmata Workbench'}
            </h1>
            {!standalone && compactCountLabel && (
              <span className="wb-project-sub wb-num">{compactCountLabel}</span>
            )}
          </div>

          {standalone && (
            <>
              <span className="wb-topbar-sep" aria-hidden="true" />
              <nav className="wb-nav-tabs" role="tablist" aria-label="Workbench views">
                <button
                  type="button"
                  role="tab"
                  data-tab="knowledge"
                  aria-selected={tab === 'knowledge'}
                  className={`wb-nav-tab ${tab === 'knowledge' ? 'is-active' : ''}`}
                  onClick={() => setTab('knowledge')}
                >
                  <span>Knowledge Map</span>
                  {overview && overview.stale_claims > 0 && (
                    <span className="wb-nav-stale wb-num" title={`${overview.stale_claims} stale`}>
                      {overview.stale_claims}
                    </span>
                  )}
                </button>
                <button
                  type="button"
                  role="tab"
                  data-tab="compute"
                  aria-selected={tab === 'compute'}
                  className={`wb-nav-tab ${tab === 'compute' ? 'is-active' : ''}`}
                  onClick={() => setTab('compute')}
                >
                  <span>Compute &amp; Data</span>
                  {overview && overview.studies_count > 0 && (
                    <span className="wb-nav-count wb-num">{overview.studies_count}</span>
                  )}
                </button>
              </nav>
            </>
          )}
        </div>

        <span className="wb-topbar-sep wb-topbar-sep-slot" aria-hidden="true" />
        <div ref={setHeaderLeftSlot} className="wb-topbar-left-slot" />
        <div className="wb-topbar-spacer" />

        <div className="wb-topbar-right">
          <div ref={setHeaderActionSlot} className="wb-topbar-slot" />
          {standalone && (
            <button
              type="button"
              className="wb-icon-btn wb-topbar-icon-btn wb-theme-toggle-btn"
              aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            >
              {theme === 'dark' ? (
                <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <circle cx="8" cy="8" r="3" stroke="currentColor" strokeWidth="1.4" />
                  <path
                    d="M8 1.75V3.25M8 12.75V14.25M1.75 8H3.25M12.75 8H14.25M3.6 3.6L4.65 4.65M11.35 11.35L12.4 12.4M12.4 3.6L11.35 4.65M4.65 11.35L3.6 12.4"
                    stroke="currentColor"
                    strokeWidth="1.35"
                    strokeLinecap="round"
                  />
                </svg>
              ) : (
                <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path
                    d="M13.2 9.65A5.5 5.5 0 0 1 6.35 2.8a5.5 5.5 0 1 0 6.85 6.85Z"
                    stroke="currentColor"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              )}
            </button>
          )}
          <button
            type="button"
            className={`wb-icon-btn wb-topbar-icon-btn wb-refresh-btn ${isRefreshing ? 'is-refreshing' : ''}`}
            disabled={isRefreshing}
            aria-busy={isRefreshing}
            aria-label={isRefreshing ? 'Refreshing' : 'Refresh'}
            title={isRefreshing ? 'Refreshing…' : 'Refresh'}
            onClick={() => void handleManualRefresh()}
          >
            <svg
              width="14"
              height="14"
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
        <div key={tab} className="wb-view-stage">
          {tab === 'knowledge' ? (
            <KnowledgeMapView
              graph={graph}
              loading={initialLoading}
              loadError={error}
              onRetry={handleRetryLoad}
              refreshing={isRefreshing}
              headerLeftSlot={headerLeftSlot}
              headerActionSlot={headerActionSlot}
              transport={transport}
              theme={theme}
              focusRequest={focusRequest}
              onConsumeFocusRequest={handleConsumeFocusRequest}
              onPatchAcceptedClaims={patchAcceptedClaims}
              onRefreshGraph={refreshGraphOnly}
              onOpenComputeView={handleOpenComputeView}
            />
          ) : (
            <UnifiedComputeMatrixView
              studies={studies}
              studyCounts={studyCounts}
              studyFilter={studyFilter}
              onChangeFilter={handleChangeStudyFilter}
              selectedStudyId={selectedStudyId}
              onSelectStudy={handleSelectStudy}
              requestedSubTab={computeSubTabRequest}
              onOpenClaim={handleOpenClaimFromCompute}
              studyDetail={studyDetail}
              studyDetailLoading={studyDetailLoading}
              clusterStatus={clusterStatus}
              headerLeftSlot={headerLeftSlot}
              headerActionSlot={headerActionSlot}
              transport={transport}
              onRefreshAll={refreshAll}
              onPollCluster={handlePollCluster}
              onResetBreaker={handleResetBreaker}
              onTogglePin={handleTogglePin}
              onToggleArchive={handleToggleArchive}
            />
          )}
        </div>
      </main>
    </div>
  );
}
