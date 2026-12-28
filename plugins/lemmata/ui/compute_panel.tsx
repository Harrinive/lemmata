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
  CARD_SHADOW_CORE,
  ELEVATED_CARD_STYLE,
  GROUP_COUNT_PILL_STYLE,
  GROUP_HEADER_ROW_STYLE,
  GROUP_HEADER_RULE_STYLE,
  OPEN_WORKBENCH_BTN_STYLE,
  PANEL_H1_STYLE,
  PANEL_STYLE,
  SECTION_HEADING_STYLE,
  SHARED_PANEL_CSS,
  SUBTLE_META_STYLE,
  TABULAR_NUMS,
  type TonalPillKind,
  attentionCardStyle,
  isZeroElapsed,
  pluralize,
  statusPillStyle,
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

interface StudyBadgeInfo {
  label: string;
  tone: TonalPillKind;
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

function jobPillKind(state: UiJobState): TonalPillKind {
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

function resolveStudyBadge(study: StudySummary): StudyBadgeInfo {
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
    return { label: 'Running', tone: 'brand', dotTone: 'brand' };
  }
  if (planned > 0 && planned === total) {
    return { label: 'Planned', tone: 'neutral', dotTone: undefined };
  }
  if (activeFailed > 0 && activeFailed === activeTotal) {
    return { label: 'Failed', tone: 'danger', dotTone: 'danger' };
  }
  if (activeFailed > 0 || warned > 0 || study.overall_health === 'warn') {
    return { label: 'Warning', tone: 'warn', dotTone: 'warn' };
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
  if (converged > 0) {
    return { label: 'Partially converged', tone: 'warn', dotTone: 'warn' };
  }
  if (study.overall_health === 'pass' && unchecked === 0) {
    return { label: 'Passed', tone: 'ok', dotTone: 'ok' };
  }
  if (study.overall_health === 'fail') {
    return { label: 'Failed', tone: 'danger', dotTone: 'danger' };
  }
  return { label: 'Unchecked', tone: 'neutral', dotTone: undefined };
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
      width="13"
      height="13"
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

function PinStarIcon() {
  return (
    <svg
      width="11"
      height="11"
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
  const activeLocalCount = studies.reduce((acc, st) => acc + (st.running_count ?? 0), 0);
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

      {/* Compact Header */}
      <header
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 6,
          minWidth: 0,
        }}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 1, minWidth: 0 }}>
          <h1 style={PANEL_H1_STYLE}>Compute</h1>
          {counts && (
            <span style={{ ...SUBTLE_META_STYLE, fontSize: 11 }}>
              {pluralize(counts.active, 'study', 'studies')} · {pluralize(counts.total_runs, 'run')}
              {activeLocalCount > 0 ? ` · ${activeLocalCount} running` : ''}
            </span>
          )}
        </div>
        <Button
          variant="icon"
          className="lemmata-icon-btn"
          title="Refresh studies and cluster status"
          aria-label="Refresh compute status"
          disabled={polling}
          style={{ height: 26, width: 26, flex: 'none', color: 'var(--fg-2)' }}
          onClick={() => void handleRefreshAll()}
        >
          <RefreshIcon spinning={polling} />
        </Button>
      </header>

      {/* 1-Click Compute & Data Jump */}
      <button
        type="button"
        className="lemmata-open-wb-btn"
        style={OPEN_WORKBENCH_BTN_STYLE}
        title="Open Compute & Data in VS Code"
        aria-label="Open Compute & Data"
        onClick={() => void handleOpenComputeMatrix()}
      >
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7, minWidth: 0 }}>
          <svg
            width="13"
            height="13"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            className="lemmata-open-wb-icon"
            style={{ display: 'block', flexShrink: 0 }}
          >
            <rect x="2.25" y="2.25" width="4.5" height="4.5" rx="1" />
            <rect x="9.25" y="2.25" width="4.5" height="4.5" rx="1" />
            <rect x="2.25" y="9.25" width="4.5" height="4.5" rx="1" />
            <rect x="9.25" y="9.25" width="4.5" height="4.5" rx="1" />
          </svg>
          <span>Open Compute &amp; Data</span>
        </span>
        <span aria-hidden="true" className="lemmata-open-wb-arrow">
          <svg
            width="12"
            height="12"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ display: 'block' }}
          >
            <path d="M4.5 11.5L11.5 4.5" />
            <path d="M6 4.5h5.5V10" />
          </svg>
        </span>
      </button>

      {error && (
        <div role="alert" className="lemmata-attention-card">
          <Card style={attentionCardStyle('danger', { padding: '7px 9px' })}>
            <Text style={{ color: 'var(--fg-1)', fontSize: 12 }}>{error}</Text>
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
                    <Dot tone="warn" size={7} />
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
                      height: 24,
                      padding: '0 8px',
                      fontSize: 11,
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
                          <Dot tone={jobTone(uiState)} size={7} />
                        </span>
                        <span
                          style={{
                            fontSize: 12,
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
                          display: 'flex',
                          alignItems: 'center',
                          gap: 5,
                          flex: 'none',
                          ...TABULAR_NUMS,
                        }}
                      >
                        <span style={statusPillStyle(jobPillKind(uiState))}>{stateLabel}</span>
                        {showElapsed ? (
                          <span style={{ ...SUBTLE_META_STYLE, fontSize: 10.5 }}>
                            {job.elapsed}
                          </span>
                        ) : uiState === 'waiting' && job.partition ? (
                          <span style={{ ...SUBTLE_META_STYLE, fontSize: 10.5 }}>
                            {job.partition}
                          </span>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}
        </section>
      )}

      {/* Concise Clickable Study List */}
      {loading ? (
        <div aria-busy="true" style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
          <Text style={{ color: 'var(--fg-2)', fontSize: 11.5 }}>
            Loading simulation studies…
          </Text>
          {[0, 1, 2].map((n) => (
            <div
              key={n}
              aria-hidden="true"
              style={{
                ...ELEVATED_CARD_STYLE,
                padding: '9px 10px',
                display: 'flex',
                flexDirection: 'column',
                gap: 7,
              }}
            >
              <div className="lemmata-skeleton-bar" style={{ width: '74%', height: 11 }} />
              <div className="lemmata-skeleton-bar" style={{ width: '46%', height: 9 }} />
            </div>
          ))}
        </div>
      ) : studies.length === 0 ? (
        <Card
          style={{
            ...ELEVATED_CARD_STYLE,
            display: 'flex',
            flexDirection: 'column',
            gap: 5,
            padding: '10px 11px',
          }}
        >
          <Text style={{ fontWeight: 600, color: 'var(--fg-1)', fontSize: 12.5 }}>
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
          style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
        >
          <div style={GROUP_HEADER_ROW_STYLE}>
            <h2 style={SECTION_HEADING_STYLE}>Studies</h2>
            <span aria-hidden="true" style={GROUP_HEADER_RULE_STYLE} />
            <span style={GROUP_COUNT_PILL_STYLE}>{studies.length}</span>
          </div>

          {studies.map((st, idx) => {
            const running = isStudyRunning(st);
            const badge = resolveStudyBadge(st);
            const pct = running ? resolveProgressPct(st.live_progress) : null;
            const elapsedStr = running
              ? formatElapsedSeconds(st.live_progress?.elapsed_seconds)
              : null;
            const stageStr = running ? (st.live_progress?.stage ?? '').trim() : '';
            const countRatio =
              running &&
              typeof st.live_progress?.completed === 'number' &&
              typeof st.live_progress?.total === 'number' &&
              st.live_progress.total > 0
                ? `${st.live_progress.completed}/${st.live_progress.total}`
                : null;
            const cleanTitle = st.title.replace(/\.{3}$/, '\u2026');

            const metaParts: string[] = [pluralize(st.run_count, 'run')];
            if (running) {
              if (countRatio) metaParts.push(countRatio);
              else if (pct !== null) metaParts.push(`${pct}%`);
              if (elapsedStr) metaParts.push(elapsedStr);
            } else if ((st.failed_count ?? 0) > 0 && st.overall_health === 'fail') {
              metaParts.push(`${st.failed_count} failed`);
            }

            const rowStyle: CSSProperties = running
              ? {
                  ...ELEVATED_CARD_STYLE,
                  background: 'color-mix(in srgb, var(--brand) 7%, var(--bg-1))',
                  borderColor: 'color-mix(in srgb, var(--brand) 42%, var(--line))',
                  borderLeft: '3px solid var(--brand)',
                  boxShadow: CARD_SHADOW_CORE,
                  width: '100%',
                  padding: '8px 10px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                  textAlign: 'left',
                  font: 'inherit',
                  cursor: 'pointer',
                }
              : {
                  ...ELEVATED_CARD_STYLE,
                  width: '100%',
                  padding: '8px 10px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                  textAlign: 'left',
                  font: 'inherit',
                  cursor: 'pointer',
                };

            return (
              <article
                key={st.study_id}
                className="lemmata-list-item"
                data-study-card={st.study_id}
                style={{ '--item-idx': idx } as CSSProperties}
              >
                <button
                  type="button"
                  className="lemmata-study-row"
                  data-running={running ? 'true' : 'false'}
                  aria-label={`Open ${stripLatexToAccessibleText(cleanTitle)} in Compute & Data`}
                  title={`${badge.label} · Open in VS Code Compute & Data`}
                  onClick={() => void handleOpenComputeMatrix()}
                  style={rowStyle}
                >
                  <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6, minWidth: 0 }}>
                    <span
                      aria-hidden="true"
                      className={running ? 'lemmata-dot-pulse' : undefined}
                      style={{ marginTop: 5, display: 'inline-flex', flex: 'none' }}
                    >
                      <Dot tone={badge.dotTone} size={7} />
                    </span>
                    <span
                      style={{
                        flex: 1,
                        minWidth: 0,
                        fontSize: 12.5,
                        fontWeight: running ? 600 : 500,
                        lineHeight: 1.38,
                        color: 'var(--fg-1)',
                        overflowWrap: 'break-word',
                      }}
                    >
                      <MathText text={cleanTitle} />
                    </span>
                    {st.pinned && (
                      <span
                        aria-label="Pinned study"
                        title="Pinned"
                        style={{
                          flex: 'none',
                          marginTop: 2,
                          display: 'inline-flex',
                          alignItems: 'center',
                          color: 'var(--brand)',
                        }}
                      >
                        <PinStarIcon />
                      </span>
                    )}
                  </div>

                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 6,
                      flexWrap: 'wrap',
                      paddingLeft: 13,
                      minWidth: 0,
                    }}
                  >
                    <div
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: 6,
                        flexWrap: 'wrap',
                        minWidth: 0,
                      }}
                    >
                      <span style={statusPillStyle(badge.tone)}>{badge.label}</span>
                      <span style={{ ...SUBTLE_META_STYLE, fontSize: 11 }}>
                        {metaParts.join(' · ')}
                      </span>
                    </div>
                    {running && stageStr && (
                      <span
                        style={{
                          ...SUBTLE_META_STYLE,
                          fontSize: 10.5,
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                          maxWidth: '100%',
                          color: 'var(--fg-2)',
                        }}
                      >
                        {stageStr}
                      </span>
                    )}
                  </div>

                  {/* Running Progress Bar ONLY while active */}
                  {running && (
                    <div
                      role="progressbar"
                      aria-label="Active run progress"
                      aria-valuenow={pct ?? undefined}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      style={{
                        marginLeft: 13,
                        height: 4,
                        borderRadius: 99,
                        background: 'color-mix(in srgb, var(--brand) 14%, var(--bg-2))',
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
        </section>
      )}
    </main>
  );
}
