import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react';
import {
  Button,
  Card,
  Dot,
  Text,
  call,
  useMessage,
  useSession,
} from '@acpira/plugin-ui';
import { MathText, stripLatexToAccessibleText } from './shared/math_text';
import { extractSessionContext } from './shared/statusbar_launcher';
import {
  FLAT_ROW_STYLE,
  GROUP_COUNT_STYLE,
  GROUP_HEADER_ROW_STYLE,
  GROUP_LIST_CONTAINER_STYLE,
  HEADER_COUNT_LEAD_STYLE,
  HEADER_ROW_STYLE,
  HEADER_SUMMARY_STYLE,
  MONO_META_STYLE,
  PANEL_STYLE,
  QUIET_LAUNCHER_BTN_STYLE,
  SECTION_HEADING_STYLE,
  SHARED_PANEL_CSS,
  SUBTLE_META_STYLE,
  TABULAR_NUMS,
  type SemanticTone,
  attentionCardStyle,
  isZeroElapsed,
  pluralize,
  statusTextStyle,
} from './shared/panel_style';

interface RunProgress {
  state: string;
  completed?: number | null;
  total?: number | null;
  pct?: number | null;
  stage?: string;
  elapsed_seconds?: number | null;
}

interface StudySummary {
  study_id: string;
  title: string;
  run_count: number;
  planned_count?: number;
  running_count?: number;
  converged_count?: number;
  failed_count?: number;
  superseded_failed_count?: number;
  superseded_wrapper_count?: number;
  warned_count?: number;
  unchecked_count?: number;
  passed_count?: number;
  coverage_pct?: number | null;
  overall_health: string;
  pinned?: boolean;
  live_progress?: RunProgress | null;
}

interface StudiesResponse {
  studies: StudySummary[];
  counts: {
    active: number;
    pinned?: number;
    archived?: number;
    all?: number;
    total_runs: number;
  };
  filter: string;
}

interface StudiesProgressEntry {
  run_count: number;
  planned_count: number;
  running_count: number;
  live_progress: RunProgress | null;
}

interface StudiesProgressResponse {
  studies: Record<string, StudiesProgressEntry>;
  has_active_runs: boolean;
}

interface ClusterSummary {
  name: string;
  display_name?: string;
  hostname: string;
  running: number;
  pending: number;
  failed: number;
  total_jobs: number;
  auth_tripped: boolean;
  cooldown_s: number;
  last_error: string;
}

interface JobItem {
  job_id: string;
  cluster: string;
  name: string;
  partition: string;
  state: string;
  ui_state?: 'waiting' | 'working' | 'done' | 'error';
  elapsed: string;
}

interface ClusterResponse {
  configured: boolean;
  clusters: ClusterSummary[];
  jobs: JobItem[];
  active_jobs?: JobItem[];
  any_tripped: boolean;
}

type UiJobState = 'waiting' | 'working' | 'done' | 'error';

interface StudyStatusInfo {
  label: string;
  tone: SemanticTone;
  dotTone: 'ok' | 'warn' | 'danger' | 'brand' | undefined;
}

function normalizeJobUiState(job: JobItem): UiJobState {
  if (
    job.ui_state === 'waiting' ||
    job.ui_state === 'working' ||
    job.ui_state === 'done' ||
    job.ui_state === 'error'
  ) {
    return job.ui_state;
  }
  const s = (job.state || '').toLowerCase();
  if (s === 'running' || s === 'completing') return 'working';
  if (s === 'completed') return 'done';
  if (s === 'failed' || s === 'timeout' || s === 'out_of_memory') return 'error';
  return 'waiting';
}

function jobTone(state: UiJobState): 'ok' | 'warn' | 'danger' | 'brand' | undefined {
  if (state === 'working') return 'brand';
  if (state === 'done') return 'ok';
  if (state === 'waiting') return 'warn';
  if (state === 'error') return 'danger';
  return undefined;
}

function jobSemanticTone(state: UiJobState): SemanticTone {
  if (state === 'working') return 'brand';
  if (state === 'done') return 'ok';
  if (state === 'waiting') return 'warn';
  if (state === 'error') return 'danger';
  return 'neutral';
}

function formatJobStateLabel(state: UiJobState): string {
  if (state === 'waiting') return 'Queued';
  if (state === 'working') return 'Running';
  if (state === 'done') return 'Done';
  return 'Error';
}

function isStudyRunning(st: StudySummary): boolean {
  return (st.running_count ?? 0) > 0 || st.live_progress?.state === 'running';
}

function resolveProgressPct(progress?: RunProgress | null): number | null {
  if (!progress) return null;
  if (typeof progress.pct === 'number' && Number.isFinite(progress.pct)) {
    return Math.min(100, Math.max(0, Math.round(progress.pct)));
  }
  if (
    typeof progress.completed === 'number' &&
    typeof progress.total === 'number' &&
    progress.total > 0
  ) {
    return Math.min(100, Math.max(0, Math.round((100 * progress.completed) / progress.total)));
  }
  return null;
}

function resolveStudyStatus(study: StudySummary): StudyStatusInfo {
  const running = isStudyRunning(study);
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
    total - planned - (study.running_count ?? 0) - supersededFailed - supersededWrappers,
  );
  const passedCount = study.passed_count;
  const covPct =
    typeof study.coverage_pct === 'number' && Number.isFinite(study.coverage_pct)
      ? study.coverage_pct
      : null;

  if (running) {
    const pct = resolveProgressPct(study.live_progress);
    const countRatio =
      typeof study.live_progress?.completed === 'number' &&
      typeof study.live_progress?.total === 'number' &&
      study.live_progress.total > 0
        ? `${study.live_progress.completed}/${study.live_progress.total}`
        : null;
    const label = countRatio
      ? `Running · ${countRatio}`
      : pct !== null
        ? `Running · ${pct}%`
        : 'Running';
    return { label, tone: 'brand', dotTone: 'brand' };
  }
  if (planned > 0 && planned === total) {
    return { label: 'Planned', tone: 'neutral', dotTone: undefined };
  }
  if (activeFailed > 0 && activeFailed === activeTotal) {
    return { label: 'Failed', tone: 'danger', dotTone: 'danger' };
  }
  if (activeFailed > 0) {
    return {
      label: activeTotal > 1 ? `${activeFailed}/${activeTotal} failed` : 'Failed',
      tone: 'warn',
      dotTone: 'warn',
    };
  }
  if (converged > 0 && activeCompleted > 0 && converged < activeCompleted) {
    return {
      label: `${converged}/${activeCompleted} converged`,
      tone: 'warn',
      dotTone: 'warn',
    };
  }
  if (warned > 0 || study.overall_health === 'warn') {
    return {
      label:
        warned > 0 && activeTotal > 1
          ? `${warned} ${warned === 1 ? 'warning' : 'warnings'}`
          : 'Warning',
      tone: 'warn',
      dotTone: 'warn',
    };
  }
  if (
    converged > 0 &&
    (converged >= Math.max(1, activeCompleted) || (covPct !== null && covPct >= 100))
  ) {
    return { label: 'Converged', tone: 'ok', dotTone: 'ok' };
  }
  if (
    activeCompleted > 0 &&
    ((typeof passedCount === 'number' && passedCount >= activeCompleted) ||
      (study.overall_health === 'pass' && unchecked === 0))
  ) {
    return { label: 'Passed', tone: 'ok', dotTone: 'ok' };
  }
  if (study.overall_health === 'pass' && unchecked === 0) {
    return { label: 'Passed', tone: 'ok', dotTone: 'ok' };
  }
  if (study.overall_health === 'fail') {
    return { label: 'Failed', tone: 'danger', dotTone: 'danger' };
  }
  return { label: 'Unchecked', tone: 'neutral', dotTone: undefined };
}

function formatElapsedSeconds(seconds?: number | null): string | null {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds < 1) {
    return null;
  }
  const total = Math.floor(seconds);
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  if (mins >= 60) {
    const hrs = Math.floor(mins / 60);
    return `${hrs}h ${mins % 60}m`;
  }
  if (mins > 0) return `${mins}m ${secs}s`;
  return `${secs}s`;
}

function RefreshIcon({ spinning }: { spinning: boolean }) {
  return (
    <svg
      width="12"
      height="12"
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={spinning ? 'lemmata-spin' : undefined}
      style={{ display: 'block', flexShrink: 0 }}
    >
      <path d="M13.25 8a5.25 5.25 0 1 1-1.3-3.46" />
      <path d="M13.25 2.75v2.75H10.5" />
    </svg>
  );
}

function ExternalArrowIcon() {
  return (
    <svg
      width="10"
      height="10"
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={{ display: 'block', flexShrink: 0 }}
    >
      <path d="M4.5 11.5L11.5 4.5" />
      <path d="M6 4.5h5.5V10" />
    </svg>
  );
}

function PinStarIcon() {
  return (
    <svg
      width="10"
      height="10"
      viewBox="0 0 16 16"
      fill="currentColor"
      aria-hidden="true"
      style={{ display: 'block', flexShrink: 0 }}
    >
      <path d="M8 1.6l1.94 3.93 4.34.63-3.14 3.06.74 4.32L8 11.5l-3.88 2.04.74-4.32-3.14-3.06 4.34-.63L8 1.6z" />
    </svg>
  );
}

export default function ComputePanel() {
  const session = useSession();
  const lastMsg = useMessage<{ kind?: string }>();
  const { sessionId, cwd: sessionCwd } = extractSessionContext(session);

  const [studiesData, setStudiesData] = useState<StudiesResponse | null>(null);
  const [clusterData, setClusterData] = useState<ClusterResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [polling, setPolling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busyCluster, setBusyCluster] = useState(false);
  const [selectedStudyIds, setSelectedStudyIds] = useState<string[]>([]);
  const [quotingStudies, setQuotingStudies] = useState(false);
  const lastStudyAnchorRef = useRef<string | null>(null);
  const reqSeq = useRef(0);

  const loadAll = useCallback(async () => {
    const seq = ++reqSeq.current;
    try {
      setError(null);
      const [studiesRes, clusterRes] = await Promise.all([
        call<StudiesResponse>('studies.list', {
          session: sessionId,
          filter: 'active',
          include_thumbnails: false,
        }),
        call<ClusterResponse>('cluster.status', { session: sessionId }).catch(
          () =>
            ({
              configured: false,
              clusters: [],
              jobs: [],
              active_jobs: [],
              any_tripped: false,
            }) as ClusterResponse,
        ),
      ]);
      if (seq !== reqSeq.current) return;
      setStudiesData(studiesRes);
      setClusterData(clusterRes);
    } catch (err) {
      if (seq !== reqSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load compute status');
    } finally {
      if (seq === reqSeq.current) setLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll, lastMsg]);

  const studies = studiesData?.studies ?? [];
  const hasActiveLocalRuns = studies.some(isStudyRunning);

  useEffect(() => {
    if (selectedStudyIds.length === 0) return;
    const valid = new Set(studies.map((s) => s.study_id));
    setSelectedStudyIds((prev) => {
      const kept = prev.filter((id) => valid.has(id));
      return kept.length === prev.length ? prev : kept;
    });
  }, [studies, selectedStudyIds.length]);

  useEffect(() => {
    if (selectedStudyIds.length === 0) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        setSelectedStudyIds([]);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [selectedStudyIds.length]);

  const selectedStudies = studies.filter((s) => selectedStudyIds.includes(s.study_id));

  const toggleSelectStudy = (studyId: string, shiftKey = false) => {
    setSelectedStudyIds((prev) => {
      if (shiftKey && lastStudyAnchorRef.current) {
        const anchorIdx = studies.findIndex((s) => s.study_id === lastStudyAnchorRef.current);
        const targetIdx = studies.findIndex((s) => s.study_id === studyId);
        if (anchorIdx >= 0 && targetIdx >= 0) {
          const [lo, hi] =
            anchorIdx <= targetIdx ? [anchorIdx, targetIdx] : [targetIdx, anchorIdx];
          const range = studies.slice(lo, hi + 1).map((s) => s.study_id);
          return Array.from(new Set([...prev, ...range]));
        }
      }
      lastStudyAnchorRef.current = studyId;
      return prev.includes(studyId) ? prev.filter((id) => id !== studyId) : [...prev, studyId];
    });
  };

  const handleQuoteSelectedStudies = async () => {
    if (selectedStudies.length === 0 || quotingStudies) return;
    setQuotingStudies(true);
    setError(null);
    try {
      const lines = selectedStudies.map((st) => {
        const title = stripLatexToAccessibleText(st.title.replace(/\.{3}$/, '\u2026'));
        const status = resolveStudyStatus(st);
        return `- Study "${title}" (${pluralize(st.run_count, 'run')}, ${status.label})`;
      });
      const text =
        selectedStudies.length === 1
          ? lines[0].replace(/^- /, '')
          : `Studies (${selectedStudies.length}):\n${lines.join('\n')}`;
      await call('acpira.quote', {
        ...(sessionId ? { session: sessionId } : {}),
        text,
        quote: { kind: 'studies', study_ids: selectedStudies.map((s) => s.study_id) },
      });
      setSelectedStudyIds([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not quote selected studies');
    } finally {
      setQuotingStudies(false);
    }
  };

  // Lightweight in-place progress polling ONLY while a local run is active.
  useEffect(() => {
    if (!hasActiveLocalRuns) return;
    let cancelled = false;
    const timer = window.setInterval(() => {
      void call<StudiesProgressResponse>('studies.progress', { session: sessionId })
        .then((prog) => {
          if (cancelled || !prog) return;
          if (!prog.has_active_runs) {
            void loadAll();
            return;
          }
          setStudiesData((prev) => {
            if (!prev) return prev;
            const nextStudies = prev.studies.map((st) => {
              const live = prog.studies[st.study_id];
              if (!live) return st;
              return {
                ...st,
                run_count: live.run_count,
                planned_count: live.planned_count,
                running_count: live.running_count,
                live_progress: live.live_progress,
              };
            });
            return { ...prev, studies: nextStudies };
          });
        })
        .catch(() => {});
    }, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [hasActiveLocalRuns, sessionId, loadAll]);

  const handleRefreshAll = async () => {
    setPolling(true);
    setError(null);
    try {
      await loadAll();
      if (clusterData?.configured) {
        const res = await call<ClusterResponse>('cluster.poll', { session: sessionId }).catch(
          () => null,
        );
        if (res) setClusterData(res);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Refresh failed');
    } finally {
      setPolling(false);
    }
  };

  const handleResetBreaker = async (clusterName: string) => {
    setBusyCluster(true);
    setError(null);
    try {
      const res = await call<ClusterResponse>('cluster.reset_breaker', {
        session: sessionId,
        cluster: clusterName,
      });
      setClusterData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not reset cluster cooldown');
    } finally {
      setBusyCluster(false);
    }
  };

  const handleOpenComputeMatrix = async () => {
    setError(null);
    try {
      await call('workbench.open_vscode', {
        ...(sessionId ? { session: sessionId } : {}),
        ...(sessionCwd ? { cwd: sessionCwd } : {}),
        view: 'compute',
        window: 'main',
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open VS Code');
    }
  };

  const counts = studiesData?.counts;
  const rawActiveJobs =
    clusterData?.active_jobs ??
    (clusterData?.jobs ?? []).filter((j) => {
      const s = (j.state || '').toLowerCase();
      return s !== 'completed' && s !== 'cancelled';
    });
  const trippedClusters = (clusterData?.clusters ?? []).filter((c) => c.auth_tripped);
  const showQuestStrip = rawActiveJobs.length > 0 || trippedClusters.length > 0;

  const runningCount = rawActiveJobs.filter((j) => normalizeJobUiState(j) === 'working').length;
  const waitingCount = rawActiveJobs.filter((j) => normalizeJobUiState(j) === 'waiting').length;
  const errorCount = rawActiveJobs.filter((j) => normalizeJobUiState(j) === 'error').length;

  const questSummaryParts: string[] = [];
  if (runningCount > 0) questSummaryParts.push(`${runningCount} running`);
  if (waitingCount > 0) questSummaryParts.push(`${waitingCount} waiting`);
  if (errorCount > 0) questSummaryParts.push(`${errorCount} error`);

  const clusterDisplayName =
    clusterData?.clusters?.[0]?.display_name ||
    (clusterData?.clusters?.[0]?.name
      ? clusterData.clusters[0].name.charAt(0).toUpperCase() +
        clusterData.clusters[0].name.slice(1)
      : 'Cluster');

  return (
    <main aria-label="Compute Research Manager" style={PANEL_STYLE}>
      <style>{SHARED_PANEL_CSS}</style>

      {/* Compact Single-Row Header */}
      <header style={HEADER_ROW_STYLE}>
        <h1 className="sr-only">Compute</h1>
        <div style={HEADER_SUMMARY_STYLE}>
          {counts ? (
            <>
              <strong style={HEADER_COUNT_LEAD_STYLE}>{counts.active}</strong>{' '}
              {counts.active === 1 ? 'study' : 'studies'}
              <span aria-hidden="true" style={{ margin: '0 4px', opacity: 0.55 }}>
                ·
              </span>
              {pluralize(counts.total_runs, 'run')}
            </>
          ) : (
            <strong style={HEADER_COUNT_LEAD_STYLE}>Compute</strong>
          )}
        </div>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4, flex: 'none' }}>
          <button
            type="button"
            className="lemmata-open-wb-btn"
            style={QUIET_LAUNCHER_BTN_STYLE}
            title="Open Compute & Data in VS Code"
            aria-label="Open Compute & Data"
            onClick={() => void handleOpenComputeMatrix()}
          >
            <span>Compute &amp; Data</span>
            <span aria-hidden="true" className="lemmata-open-wb-arrow">
              <ExternalArrowIcon />
            </span>
          </button>
          <Button
            variant="icon"
            className="lemmata-icon-btn"
            title="Refresh studies and cluster status"
            aria-label="Refresh compute status"
            disabled={polling}
            style={{ height: 24, width: 24, flex: 'none', color: 'var(--fg-2)' }}
            onClick={() => void handleRefreshAll()}
          >
            <RefreshIcon spinning={polling} />
          </Button>
        </div>
      </header>

      {error && (
        <div role="alert" className="lemmata-attention-card">
          <Card style={attentionCardStyle('danger', { padding: '7px 9px' })}>
            <Text style={{ color: 'var(--fg-1)', fontSize: 11.5 }}>{error}</Text>
          </Card>
        </div>
      )}

      {selectedStudies.length > 0 && (
        <div data-sidebar-selection-bar="compute">
          <Card
            className="lemmata-attention-card"
            style={attentionCardStyle('brand', {
              padding: '5px 8px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 6,
            })}
          >
            <span
              style={{
                fontSize: 11,
                fontWeight: 600,
                color: 'var(--fg-1)',
                ...TABULAR_NUMS,
                whiteSpace: 'nowrap',
              }}
            >
              {selectedStudies.length} selected
            </span>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4, flex: 'none' }}>
              <Button
                className="lemmata-action-btn"
                disabled={quotingStudies}
                style={{ height: 22, padding: '0 8px', fontSize: 10.5 }}
                onClick={() => void handleQuoteSelectedStudies()}
              >
                Quote
              </Button>
              <Button
                variant="icon"
                className="lemmata-icon-btn"
                aria-label="Clear selection"
                title="Clear selection (Esc)"
                style={{ height: 22, width: 22, fontSize: 11, color: 'var(--fg-2)' }}
                onClick={() => setSelectedStudyIds([])}
              >
                ×
              </Button>
            </div>
          </Card>
        </div>
      )}

      {/* Live Slurm Cluster Pulse (hidden when idle) */}
      {showQuestStrip && (
        <section
          aria-label="Active Cluster Jobs"
          data-quest-strip="active"
          style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
        >
          {trippedClusters.map((c) => {
            const label =
              c.display_name ||
              (c.name ? c.name.charAt(0).toUpperCase() + c.name.slice(1) : 'Cluster');
            return (
              <Card
                key={`breaker-${c.name}`}
                className="lemmata-attention-card"
                style={attentionCardStyle('warn', {
                  padding: '7px 9px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                })}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span
                    aria-hidden="true"
                    style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                  >
                    <Dot tone="warn" size={6} />
                  </span>
                  <span
                    style={{
                      fontSize: 11.5,
                      fontWeight: 500,
                      color: 'var(--fg-1)',
                      ...TABULAR_NUMS,
                    }}
                  >
                    {label} SSH auth paused ({c.cooldown_s}s)
                  </span>
                </div>
                <div>
                  <Button
                    className="lemmata-action-btn"
                    disabled={busyCluster}
                    style={{
                      height: 22,
                      padding: '0 8px',
                      fontSize: 10.5,
                      color: 'var(--fg-1)',
                    }}
                    onClick={() => void handleResetBreaker(c.name)}
                  >
                    Resume Polling
                  </Button>
                </div>
              </Card>
            );
          })}

          {rawActiveJobs.length > 0 && (
            <Card
              className="lemmata-attention-card"
              style={attentionCardStyle(
                runningCount > 0 ? 'brand' : errorCount > 0 ? 'danger' : 'warn',
                {
                  padding: '8px 10px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                },
              )}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 6,
                  minWidth: 0,
                }}
              >
                <h2 style={SECTION_HEADING_STYLE}>{clusterDisplayName}</h2>
                {questSummaryParts.length > 0 && (
                  <span style={{ ...SUBTLE_META_STYLE, fontSize: 10.5 }}>
                    {questSummaryParts.join(' · ')}
                  </span>
                )}
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                {rawActiveJobs.map((job) => {
                  const uiState = normalizeJobUiState(job);
                  const showElapsed = uiState !== 'waiting' && !isZeroElapsed(job.elapsed);
                  const stateLabel = formatJobStateLabel(uiState);
                  const rightInfo = showElapsed
                    ? job.elapsed
                    : uiState === 'waiting' && job.partition
                      ? job.partition
                      : null;

                  return (
                    <div
                      key={`${job.cluster}-${job.job_id}`}
                      data-quest-job={job.job_id}
                      data-job-state={uiState}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 6,
                        paddingTop: 6,
                        borderTop: '1px solid var(--line)',
                        minWidth: 0,
                      }}
                    >
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 6,
                          minWidth: 0,
                          flex: 1,
                        }}
                      >
                        <span
                          aria-hidden="true"
                          className={uiState === 'working' ? 'lemmata-dot-pulse' : undefined}
                          style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                        >
                          <Dot tone={jobTone(uiState)} size={6} />
                        </span>
                        <span
                          style={{
                            fontSize: 11.5,
                            fontWeight: 500,
                            color: 'var(--fg-1)',
                            overflowWrap: 'anywhere',
                            lineHeight: 1.3,
                          }}
                        >
                          {job.name || 'Simulation job'}
                        </span>
                      </div>
                      <div
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 5,
                          flex: 'none',
                          ...TABULAR_NUMS,
                        }}
                      >
                        <span style={statusTextStyle(jobSemanticTone(uiState))}>{stateLabel}</span>
                        {rightInfo && (
                          <>
                            <span
                              aria-hidden="true"
                              style={{ fontSize: 10.5, color: 'var(--fg-3, var(--fg-2))' }}
                            >
                              ·
                            </span>
                            <span style={MONO_META_STYLE}>{rightInfo}</span>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}
        </section>
      )}

      {/* Grouped Flat Study List */}
      {loading ? (
        <div aria-busy="true" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <Text style={{ color: 'var(--fg-2)', fontSize: 11.5 }}>
            Loading simulation studies…
          </Text>
          <div style={GROUP_LIST_CONTAINER_STYLE}>
            {[0, 1, 2].map((n) => (
              <div
                key={n}
                aria-hidden="true"
                style={{
                  padding: '9px 10px',
                  borderTop: n > 0 ? '1px solid var(--line)' : 'none',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                }}
              >
                <div className="lemmata-skeleton-bar" style={{ width: '46%', height: 9 }} />
                <div className="lemmata-skeleton-bar" style={{ width: '78%', height: 11 }} />
              </div>
            ))}
          </div>
        </div>
      ) : studies.length === 0 ? (
        <Card
          style={{
            ...GROUP_LIST_CONTAINER_STYLE,
            gap: 4,
            padding: '10px 11px',
          }}
        >
          <Text style={{ fontWeight: 600, color: 'var(--fg-1)', fontSize: 12 }}>
            No simulation studies yet
          </Text>
          <Text style={{ color: 'var(--fg-2)', fontSize: 11.5, lineHeight: 1.48 }}>
            Local sweeps and cluster runs appear here automatically. Open Compute &amp; Data in VS Code
            for full plots, data slicing, and run comparisons.
          </Text>
        </Card>
      ) : (
        <section
          aria-label="Simulation Studies"
          style={{ display: 'flex', flexDirection: 'column', gap: 5 }}
        >
          <div style={GROUP_HEADER_ROW_STYLE}>
            <h2 style={SECTION_HEADING_STYLE}>Studies</h2>
            <span style={GROUP_COUNT_STYLE}>{studies.length}</span>
          </div>

          <div className="lemmata-list-group" style={GROUP_LIST_CONTAINER_STYLE}>
            {studies.map((st, idx) => {
              const running = isStudyRunning(st);
              const status = resolveStudyStatus(st);
              const pct = running ? resolveProgressPct(st.live_progress) : null;
              const elapsedStr = running
                ? formatElapsedSeconds(st.live_progress?.elapsed_seconds)
                : null;
              const stageStr = running ? (st.live_progress?.stage ?? '').trim() : '';
              const cleanTitle = st.title.replace(/\.{3}$/, '\u2026');
              const rightMeta = running
                ? elapsedStr || pluralize(st.run_count, 'run')
                : pluralize(st.run_count, 'run');

              const isRowSelected = selectedStudyIds.includes(st.study_id);

              return (
                <article
                  key={st.study_id}
                  className="lemmata-list-item"
                  data-study-card={st.study_id}
                  data-selected={isRowSelected ? 'true' : undefined}
                  style={{ '--item-idx': idx } as CSSProperties}
                >
                  <button
                    type="button"
                    className="lemmata-study-row"
                    data-running={running ? 'true' : 'false'}
                    aria-label={`Open ${stripLatexToAccessibleText(cleanTitle)} in Compute & Data`}
                    aria-pressed={isRowSelected || undefined}
                    title={`${status.label} · Click to open Compute & Data · ⌘/Ctrl+click to multi-select`}
                    onClick={(ev) => {
                      if (ev.metaKey || ev.ctrlKey || ev.shiftKey) {
                        ev.preventDefault();
                        toggleSelectStudy(st.study_id, ev.shiftKey);
                        return;
                      }
                      if (selectedStudyIds.length > 0) {
                        setSelectedStudyIds([]);
                      }
                      lastStudyAnchorRef.current = st.study_id;
                      void handleOpenComputeMatrix();
                    }}
                    style={{
                      ...FLAT_ROW_STYLE,
                      ...(isRowSelected
                        ? {
                            background: 'color-mix(in srgb, var(--brand) 12%, transparent)',
                            boxShadow: 'inset 2px 0 0 var(--brand)',
                          }
                        : {}),
                    }}
                  >
                    {/* Top Metadata Line: Dot + Status on left, tabular mono metadata + pin on right */}
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 6,
                        minWidth: 0,
                        width: '100%',
                      }}
                    >
                      <div
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 5,
                          minWidth: 0,
                          overflow: 'hidden',
                        }}
                      >
                        <span
                          aria-hidden="true"
                          className={running ? 'lemmata-dot-pulse' : undefined}
                          style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                        >
                          <Dot tone={status.dotTone} size={6} />
                        </span>
                        <span
                          style={{
                            ...statusTextStyle(status.tone),
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                          }}
                        >
                          {status.label}
                        </span>
                      </div>

                      <div
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 5,
                          flex: 'none',
                        }}
                      >
                        <span style={MONO_META_STYLE}>{rightMeta}</span>
                        {st.pinned && (
                          <span
                            aria-label="Pinned study"
                            title="Pinned"
                            style={{
                              display: 'inline-flex',
                              alignItems: 'center',
                              color: 'var(--brand)',
                            }}
                          >
                            <PinStarIcon />
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Study Title (Pure Acpira Sans 12px) */}
                    <div
                      style={{
                        fontFamily: 'var(--font, inherit)',
                        fontSize: 12,
                        fontWeight: running ? 600 : 500,
                        lineHeight: 1.38,
                        color: 'var(--fg-1)',
                        overflowWrap: 'break-word',
                      }}
                    >
                      <MathText text={cleanTitle} />
                    </div>

                    {/* Optional active stage description */}
                    {running && stageStr && (
                      <div
                        style={{
                          ...SUBTLE_META_STYLE,
                          fontSize: 10.5,
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        {stageStr}
                      </div>
                    )}

                    {/* Sleek 3px Running Progress Track ONLY while actively running */}
                    {running && (
                      <div
                        role="progressbar"
                        aria-label="Active run progress"
                        aria-valuenow={pct ?? undefined}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        style={{
                          marginTop: 2,
                          height: 3,
                          borderRadius: 99,
                          background: 'color-mix(in srgb, var(--brand) 16%, var(--bg-2))',
                          overflow: 'hidden',
                        }}
                      >
                        {pct !== null ? (
                          <div className="lemmata-progress-fill" style={{ width: `${pct}%` }} />
                        ) : (
                          <div className="lemmata-progress-indeterminate" />
                        )}
                      </div>
                    )}
                  </button>
                </article>
              );
            })}
          </div>
        </section>
      )}
    </main>
  );
}
