import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Button,
  Card,
  Chip,
  Dot,
  Stack,
  Text,
  call,
  useMessage,
  useSession,
} from '@acpira/plugin-ui';
import { MathText, stripLatexToAccessibleText } from './shared/math_text';
import {
  BADGE_PILL_STYLE,
  ELEVATED_CARD_STYLE,
  PANEL_H1_STYLE,
  PANEL_STYLE,
  PLOT_THUMB_INNER_STYLE,
  PLOT_THUMB_OUTER_STYLE,
  SECTION_HEADING_STYLE,
  SUBTLE_META_STYLE,
  TABULAR_NUMS,
  filterChipStyle,
  isZeroElapsed,
  pluralize,
} from './shared/panel_style';

interface FigureItem {
  path: string;
  name: string;
  run_count?: number;
  data_uri?: string | null;
  full_url?: string | null;
}

interface Hdf5FileItem {
  path: string;
  name: string;
  datasets: string[];
}

interface StudySummary {
  study_id: string;
  title: string;
  scientific_intent: string;
  run_count: number;
  converged_count: number;
  unchecked_count?: number;
  failed_count: number;
  coverage_pct: number;
  overall_health: string;
  pinned: boolean;
  archived: boolean;
  constant_params?: Record<string, unknown>;
  parameter_labels?: Record<string, string>;
  observable_labels?: Record<string, string>;
  headline_observable: string | null;
  headline_observable_label?: string | null;
  headline_range: string | null;
  varying_summary: string[];
  thumbnail_data_uri: string | null;
  figure_items?: FigureItem[];
  figures: string[];
  hdf5_files?: Hdf5FileItem[];
  hdf5_datasets: string[];
  claim_ids: string[];
}

interface StudiesResponse {
  studies: StudySummary[];
  counts: {
    active: number;
    pinned: number;
    archived: number;
    all: number;
    total_runs: number;
  };
  filter: string;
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

function healthTone(health: string): 'ok' | 'warn' | 'danger' | undefined {
  if (health === 'pass') return 'ok';
  if (health === 'warn') return 'warn';
  if (health === 'fail') return 'danger';
  return undefined;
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

function dedupeStudyHdf5Files(study: StudySummary): Hdf5FileItem[] {
  if (Array.isArray(study.hdf5_files) && study.hdf5_files.length > 0) {
    const seen = new Set<string>();
    const out: Hdf5FileItem[] = [];
    for (const item of study.hdf5_files) {
      const p = (item.path || '').trim();
      if (!p || seen.has(p)) continue;
      seen.add(p);
      out.push({
        path: p,
        name: item.name || p.split('/').pop() || p,
        datasets: Array.isArray(item.datasets) ? item.datasets : [],
      });
    }
    return out;
  }
  const byFile = new Map<string, string[]>();
  for (const ds of study.hdf5_datasets ?? []) {
    const hashIdx = ds.indexOf('#');
    const filePart = (hashIdx >= 0 ? ds.slice(0, hashIdx) : ds).trim();
    const dsetPart = (hashIdx >= 0 ? ds.slice(hashIdx + 1) : '/').trim() || '/';
    if (!filePart) continue;
    const bucket = byFile.get(filePart) ?? [];
    if (!bucket.includes(dsetPart)) bucket.push(dsetPart);
    byFile.set(filePart, bucket);
  }
  return Array.from(byFile.entries()).map(([p, datasets]) => ({
    path: p,
    name: p.split('/').pop() || p,
    datasets,
  }));
}

function normalizeHeadlineText(raw: string | null): string | null {
  if (!raw) return null;
  // Normalize single-value `label = value` outside `$...$` to consistent `label: value`
  return raw.replace(/^((?:[^$]*\$[^$]+\$[^$=]*|[^$=]+?))\s*=\s*([-+]?\d.*)$/, '$1: $2');
}

function formatShortValue(val: unknown): string {
  if (typeof val === 'number' && Number.isFinite(val)) {
    if (Math.abs(val) >= 1e4 || (Math.abs(val) > 0 && Math.abs(val) < 1e-3)) {
      return val.toExponential(2);
    }
    return Number(val.toPrecision(4)).toString();
  }
  return String(val ?? '');
}

export default function ComputePanel() {
  const session = useSession();
  const lastMsg = useMessage<{ kind?: string }>();
  const sessionId = session?.session ?? undefined;

  const [studiesData, setStudiesData] = useState<StudiesResponse | null>(null);
  const [clusterData, setClusterData] = useState<ClusterResponse | null>(null);
  const [filterMode, setFilterMode] = useState<'active' | 'pinned' | 'archived'>('active');
  const [loading, setLoading] = useState(true);
  const [polling, setPolling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [busyStudyId, setBusyStudyId] = useState<string | null>(null);
  const [busyCluster, setBusyCluster] = useState(false);
  const reqSeq = useRef(0);

  const loadAll = useCallback(async () => {
    const seq = ++reqSeq.current;
    try {
      setError(null);
      const [studiesRes, clusterRes] = await Promise.all([
        call<StudiesResponse>('studies.list', {
          session: sessionId,
          filter: filterMode,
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
  }, [sessionId, filterMode]);

  useEffect(() => {
    void loadAll();
  }, [loadAll, lastMsg]);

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

  const handleOpenVscode = async (opts: { view?: 'compute' | 'knowledge'; path?: string }) => {
    setError(null);
    try {
      await call('workbench.open_vscode', {
        session: sessionId,
        view: opts.view ?? 'compute',
        path: opts.path,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open VS Code');
    }
  };

  const handlePin = async (e: React.MouseEvent, studyId: string) => {
    e.stopPropagation();
    setBusyStudyId(studyId);
    setError(null);
    try {
      await call('studies.toggle_pin', { session: sessionId, study_id: studyId });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update pin state');
    } finally {
      setBusyStudyId(null);
    }
  };

  const handleArchive = async (e: React.MouseEvent, studyId: string) => {
    e.stopPropagation();
    setBusyStudyId(studyId);
    setError(null);
    try {
      await call('studies.archive', { session: sessionId, study_id: studyId });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update archive state');
    } finally {
      setBusyStudyId(null);
    }
  };

  const counts = studiesData?.counts;
  const studies = studiesData?.studies ?? [];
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
  if (runningCount > 0) questSummaryParts.push(`${runningCount} working`);
  if (waitingCount > 0) questSummaryParts.push(`${waitingCount} waiting`);
  if (errorCount > 0) questSummaryParts.push(`${errorCount} error`);

  return (
    <main aria-label="Compute Research Manager" style={PANEL_STYLE}>
      {/* Top Header */}
      <header
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 6,
          minWidth: 0,
        }}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0 }}>
          <h1 style={PANEL_H1_STYLE}>Compute</h1>
          {counts && (
            <span style={SUBTLE_META_STYLE}>
              {pluralize(counts.active, 'study', 'studies')} · {pluralize(counts.total_runs, 'run')}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, flex: 'none' }}>
          <Button
            title="Open Compute Matrix in VS Code"
            aria-label="Open in VS Code"
            style={{
              height: 'var(--ctl-sm, 26px)',
              padding: '0 8px',
              fontSize: 11.5,
              color: 'var(--fg-1)',
            }}
            onClick={() => void handleOpenVscode({ view: 'compute' })}
          >
            Open in VS Code
          </Button>
          <Button
            variant="icon"
            title="Refresh studies and cluster status"
            aria-label="Refresh compute status"
            disabled={polling}
            style={{ height: 'var(--ctl-sm, 26px)', width: 'var(--ctl-sm, 26px)', color: 'var(--fg-1)' }}
            onClick={() => void handleRefreshAll()}
          >
            {polling ? '…' : '↻'}
          </Button>
        </div>
      </header>

      {error && (
        <div role="alert">
          <Card style={{ borderColor: 'var(--danger)', padding: '8px 10px' }}>
            <Text style={{ color: 'var(--fg-1)', fontSize: 12 }}>{error}</Text>
          </Card>
        </div>
      )}

      {showQuestStrip && (
        <section
          aria-label="Active Cluster Jobs"
          data-quest-strip="active"
          style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
        >
          {trippedClusters.map((c) => {
            const label = c.display_name || (c.name ? c.name.charAt(0).toUpperCase() + c.name.slice(1) : 'Cluster');
            return (
              <Card
                key={`breaker-${c.name}`}
                style={{
                  borderColor: 'var(--warn)',
                  padding: '8px 10px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span aria-hidden="true">
                    <Dot tone="warn" />
                  </span>
                  <span style={{ fontSize: 12, fontWeight: 500, color: 'var(--fg-1)', ...TABULAR_NUMS }}>
                    {label} SSH auth paused ({c.cooldown_s}s)
                  </span>
                </div>
                <div>
                  <Button
                    disabled={busyCluster}
                    style={{ height: 'var(--ctl-sm, 24px)', padding: '0 8px', fontSize: 11.5, color: 'var(--fg-1)' }}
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
              style={{
                ...ELEVATED_CARD_STYLE,
                padding: '8px 10px',
                display: 'flex',
                flexDirection: 'column',
                gap: 6,
              }}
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
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                  <h2 style={SECTION_HEADING_STYLE}>
                    {clusterData?.clusters?.[0]?.display_name ||
                      (clusterData?.clusters?.[0]?.name
                        ? clusterData.clusters[0].name.charAt(0).toUpperCase() +
                          clusterData.clusters[0].name.slice(1)
                        : 'Cluster')}
                  </h2>
                  {questSummaryParts.length > 0 && (
                    <span style={SUBTLE_META_STYLE}>{questSummaryParts.join(' · ')}</span>
                  )}
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                {rawActiveJobs.map((job) => {
                  const uiState = normalizeJobUiState(job);
                  const showElapsed = uiState !== 'waiting' && !isZeroElapsed(job.elapsed);
                  const stateLabel = uiState === 'waiting' ? 'Queued' : uiState;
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
                        paddingTop: 5,
                        borderTop: '1px solid var(--line)',
                        minWidth: 0,
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0, flex: 1 }}>
                        <span aria-hidden="true" style={{ flex: 'none' }}>
                          <Dot tone={jobTone(uiState)} />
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
                          gap: 6,
                          flex: 'none',
                          ...TABULAR_NUMS,
                        }}
                      >
                        <span
                          style={{
                            ...BADGE_PILL_STYLE,
                            borderColor: uiState === 'waiting' ? 'var(--warn)' : 'var(--line)',
                          }}
                        >
                          {stateLabel}
                        </span>
                        {showElapsed ? (
                          <span style={SUBTLE_META_STYLE}>{job.elapsed}</span>
                        ) : uiState === 'waiting' && job.partition ? (
                          <span style={SUBTLE_META_STYLE}>{job.partition}</span>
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

      {/* Filter Pills */}
      <nav aria-label="Study filters" style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
        <Chip
          on={filterMode === 'active'}
          style={filterChipStyle(filterMode === 'active')}
          onClick={() => setFilterMode('active')}
        >
          Active{counts ? ` (${counts.active})` : ''}
        </Chip>
        <Chip
          on={filterMode === 'pinned'}
          style={filterChipStyle(filterMode === 'pinned')}
          onClick={() => setFilterMode('pinned')}
        >
          Pinned{counts ? ` (${counts.pinned})` : ''}
        </Chip>
        <Chip
          on={filterMode === 'archived'}
          style={filterChipStyle(filterMode === 'archived')}
          onClick={() => setFilterMode('archived')}
        >
          Archived{counts ? ` (${counts.archived})` : ''}
        </Chip>
      </nav>

      {/* Study Cards */}
      {loading ? (
        <Text style={{ color: 'var(--fg-2)', fontSize: 12 }}>Loading simulation studies…</Text>
      ) : studies.length === 0 ? (
        <Card style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <Text style={{ fontWeight: 500, color: 'var(--fg-1)' }}>
            {filterMode === 'active' ? 'No simulation studies yet' : `No ${filterMode} studies`}
          </Text>
          <Text style={{ color: 'var(--fg-2)', fontSize: 12, lineHeight: 1.45 }}>
            Local sweeps and completed cluster runs appear here automatically with convergence
            coverage, headline observables, and plot previews.
          </Text>
        </Card>
      ) : (
        <section aria-label="Simulation Studies" style={{ display: 'flex', flexDirection: 'column', gap: 9 }}>
          {studies.map((st) => {
            const isExpanded = expandedId === st.study_id;
            const thumbSrc = st.thumbnail_data_uri || st.figure_items?.[0]?.data_uri || null;
            const h5Files = dedupeStudyHdf5Files(st);
            const headlineText = normalizeHeadlineText(
              st.headline_range || st.headline_observable_label || null,
            );
            const isPartialConvergence =
              st.run_count > 0 && st.converged_count < st.run_count;
            const barColor =
              st.overall_health === 'fail'
                ? 'var(--danger)'
                : st.overall_health === 'warn' || st.failed_count > 0 || isPartialConvergence
                  ? 'var(--warn)'
                  : st.overall_health === 'pass'
                    ? 'var(--ok)'
                    : 'var(--fg-3, var(--fg-2))';
            const pct = Math.min(100, Math.max(0, Math.round(st.coverage_pct)));
            const constantEntries = Object.entries(st.constant_params ?? {})
              .filter(
                ([, v]) =>
                  v !== null &&
                  v !== undefined &&
                  !Array.isArray(v) &&
                  typeof v !== 'object' &&
                  String(v).length <= 28,
              )
              .slice(0, 4);
            const showExtraIntent =
              Boolean(st.scientific_intent) &&
              st.scientific_intent.trim() !== st.title.trim();

            return (
              <article key={st.study_id} data-study-card={st.study_id}>
                <Card
                  onClick={() => setExpandedId(isExpanded ? null : st.study_id)}
                  style={{
                    ...ELEVATED_CARD_STYLE,
                    cursor: 'pointer',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 8,
                    padding: '10px',
                  }}
                >
                {/* Title Row */}
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6, minWidth: 0 }}>
                  <span aria-hidden="true" style={{ marginTop: 6, flex: 'none' }}>
                    <Dot tone={healthTone(st.overall_health)} />
                  </span>
                  <button
                    type="button"
                    aria-expanded={isExpanded}
                    aria-label={stripLatexToAccessibleText(st.title)}
                    onClick={(e) => {
                      e.stopPropagation();
                      setExpandedId(isExpanded ? null : st.study_id);
                    }}
                    style={{
                      flex: 1,
                      minWidth: 0,
                      border: 0,
                      background: 'transparent',
                      padding: 0,
                      textAlign: 'left',
                      cursor: 'pointer',
                      font: 'inherit',
                      fontSize: 'var(--text-2, 13px)',
                      fontWeight: 500,
                      lineHeight: 1.38,
                      color: 'var(--fg-1)',
                      overflowWrap: 'break-word',
                    }}
                  >
                    <MathText text={st.title.replace(/\.{3}$/, '\u2026')} />
                  </button>
                  <button
                    type="button"
                    disabled={busyStudyId === st.study_id}
                    aria-label={st.pinned ? 'Unpin study' : 'Pin study'}
                    title={st.pinned ? 'Unpin study' : 'Pin study'}
                    onClick={(e) => void handlePin(e, st.study_id)}
                    style={{
                      flex: 'none',
                      border: 0,
                      background: 'transparent',
                      cursor: 'pointer',
                      padding: '0 2px',
                      color: st.pinned ? 'var(--brand)' : 'var(--fg-2)',
                      fontSize: 13,
                      lineHeight: 1.2,
                    }}
                  >
                    {st.pinned ? '★' : '☆'}
                  </button>
                </div>

                {/* Plot Thumbnail (aspect-matched subtle frame, zero glaring side pillars) */}
                {thumbSrc && (
                  <div style={PLOT_THUMB_OUTER_STYLE}>
                    <div style={PLOT_THUMB_INNER_STYLE}>
                      <img
                        src={thumbSrc}
                        alt={stripLatexToAccessibleText(`Plot preview for ${st.title}`)}
                        style={{
                          display: 'block',
                          width: 'auto',
                          maxWidth: '100%',
                          height: 'auto',
                          maxHeight: 170,
                          objectFit: 'contain',
                          borderRadius: 3,
                        }}
                      />
                    </div>
                  </div>
                )}

                {/* Rendered Math Headline Observable */}
                {headlineText && (
                  <div
                    style={{
                      fontSize: 12.5,
                      lineHeight: 1.38,
                      color: 'var(--fg-1)',
                      padding: '5px 8px',
                      borderRadius: 'var(--r-sm, 4px)',
                      background: 'var(--bg-2)',
                      overflowWrap: 'anywhere',
                      ...TABULAR_NUMS,
                    }}
                  >
                    <MathText text={headlineText} />
                  </div>
                )}

                {/* Run Count & Convergence Coverage Bar */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 6,
                      ...SUBTLE_META_STYLE,
                    }}
                  >
                    <span>
                      {pluralize(st.run_count, 'run')} · {st.converged_count}/{st.run_count} converged · {st.unchecked_count ?? 0} unchecked
                    </span>
                    <span>{pct}%</span>
                  </div>
                  <div
                    role="progressbar"
                    aria-label="Convergence coverage"
                    aria-valuenow={pct}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    style={{
                      height: 4,
                      borderRadius: 99,
                      background: 'var(--bg-2)',
                      overflow: 'hidden',
                    }}
                  >
                    <div
                      style={{
                        height: '100%',
                        width: `${pct}%`,
                        background: barColor,
                        borderRadius: 99,
                      }}
                    />
                  </div>
                </div>

                {/* Varying Axes & Deduplicated Per-File H5Web Chips */}
                {(st.varying_summary.length > 0 || h5Files.length > 0) && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {st.varying_summary.map((vs) => (
                      <span
                        key={vs}
                        style={{
                          fontSize: 11.5,
                          lineHeight: 1.3,
                          padding: '2px 6px',
                          borderRadius: 'var(--r-sm, 4px)',
                          background: 'var(--chip)',
                          color: 'var(--fg-1)',
                          overflowWrap: 'anywhere',
                          ...TABULAR_NUMS,
                        }}
                      >
                        <MathText text={vs} />
                      </span>
                    ))}
                    {h5Files.map((h5) => (
                      <button
                        key={h5.path}
                        type="button"
                        data-h5web-file={h5.path}
                        title={`Open ${h5.name} in VS Code H5Web`}
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleOpenVscode({ path: h5.path });
                        }}
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 4,
                          fontSize: 11.5,
                          lineHeight: 1.3,
                          padding: '2px 7px',
                          borderRadius: 'var(--r-sm, 4px)',
                          border: '1px solid var(--line-strong)',
                          background: 'var(--bg-2)',
                          color: 'var(--fg-1)',
                          cursor: 'pointer',
                          font: 'inherit',
                          maxWidth: '100%',
                          overflowWrap: 'anywhere',
                          ...TABULAR_NUMS,
                        }}
                      >
                        <span>H5Web</span>
                        <span style={{ color: 'var(--fg-2)' }}>
                          {h5.name}
                          {h5.datasets.length > 1 ? ` (${h5.datasets.length})` : ''}
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {/* Progressive Disclosure Expanded Details Peek */}
                {isExpanded && (
                  <div
                    data-study-details={st.study_id}
                    style={{
                      paddingTop: 7,
                      borderTop: '1px solid var(--line)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 7,
                    }}
                  >
                    {showExtraIntent && (
                      <div style={{ fontSize: 12, color: 'var(--fg-2)', lineHeight: 1.45, overflowWrap: 'break-word' }}>
                        <MathText text={st.scientific_intent} />
                      </div>
                    )}

                    {constantEntries.length > 0 && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                        {constantEntries.map(([k, v]) => {
                          const lbl = st.parameter_labels?.[k] || k;
                          return (
                            <span
                              key={k}
                              style={{
                                fontSize: 11,
                                padding: '2px 6px',
                                borderRadius: 'var(--r-sm, 4px)',
                                border: '1px solid var(--line)',
                                color: 'var(--fg-2)',
                                ...TABULAR_NUMS,
                              }}
                            >
                              <MathText text={`${lbl} = ${formatShortValue(v)}`} />
                            </span>
                          );
                        })}
                      </div>
                    )}

                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, ...SUBTLE_META_STYLE }}>
                      {st.figures.length > 0 && <span>{pluralize(st.figures.length, 'plot')}</span>}
                      {h5Files.length > 0 && <span>· {pluralize(h5Files.length, 'HDF5 file')}</span>}
                      {st.claim_ids.length > 0 && <span>· {pluralize(st.claim_ids.length, 'linked claim')}</span>}
                    </div>

                    <Stack row style={{ gap: 6, flexWrap: 'wrap' }}>
                      <Chip
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleOpenVscode({ view: 'compute' });
                        }}
                      >
                        Open Matrix in VS Code
                      </Chip>
                      <Chip
                        disabled={busyStudyId === st.study_id}
                        onClick={(e) => void handleArchive(e, st.study_id)}
                      >
                        {st.archived ? 'Restore study' : 'Archive study'}
                      </Chip>
                    </Stack>
                  </div>
                )}
                </Card>
              </article>
            );
          })}
        </section>
      )}
    </main>
  );
}
