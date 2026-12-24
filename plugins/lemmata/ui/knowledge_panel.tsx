import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type MouseEvent } from 'react';
import {
  Button,
  Card,
  Chip,
  Dot,
  Input,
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
  FULL_WIDTH_INPUT_STYLE,
  PANEL_H1_STYLE,
  PANEL_STYLE,
  PLOT_THUMB_INNER_STYLE,
  PLOT_THUMB_OUTER_STYLE,
  SECTION_HEADING_STYLE,
  SEGMENTED_GROUP_STYLE,
  SR_ONLY_STYLE,
  SUBTLE_META_STYLE,
  TABULAR_NUMS,
  type ClaimPriority,
  filterChipStyle,
  formatPriorityLabel,
  humanizeKind,
  normalizePriority,
  pluralize,
  priorityCardStyle,
  priorityChipStyle,
  segmentedBtnStyle,
} from './shared/panel_style';

interface ArtifactChip {
  kind: string;
  label: string;
  human_label?: string | null;
  role?: string | null;
  target: string;
  path?: string | null;
  line_start?: number | null;
  line_end?: number | null;
  anchor?: string | null;
  vscode_uri?: string | null;
  thumbnail_data_uri?: string | null;
}

interface FigurePreview {
  path: string;
  name: string;
  data_uri?: string | null;
  full_url?: string | null;
}

interface ClaimItem {
  id: string;
  title: string;
  kind: string;
  status: string;
  priority?: ClaimPriority;
  priority_rationale?: string;
  spine_order?: number | null;
  is_stale: boolean;
  is_refuted: boolean;
  topic: string;
  cluster?: string | null;
  file?: string | null;
  summary?: string;
  takeaway: string;
  statement: string;
  regime_chips: string[];
  artifacts: ArtifactChip[];
  figure_previews?: FigurePreview[];
  plot_thumbnail?: string | null;
  tags: string[];
  incoming_count: number;
  outgoing_count: number;
}

interface FeedGroup {
  label: string;
  count: number;
  items: ClaimItem[];
}

interface PriorityCounts {
  core: number;
  supporting: number;
  exploratory: number;
  archived: number;
}

interface FeedResponse {
  groups: FeedGroup[];
  items?: ClaimItem[];
  counts: {
    total: number;
    verified: number;
    stale: number;
    proposed: number;
    refuted: number;
    superseded?: number;
    quarantined?: number;
    edges: number;
    pending_proposals: number;
    priority_counts?: PriorityCounts;
  };
  group_by: string;
}

type PriorityScope = 'all' | 'main';

const PRIORITY_SORT_RANK: Record<ClaimPriority, number> = {
  core: 0,
  supporting: 1,
  exploratory: 2,
  archived: 3,
};

function sortClaimsByPriority(items: ClaimItem[]): ClaimItem[] {
  return [...items].sort((a, b) => {
    const pa = PRIORITY_SORT_RANK[normalizePriority(a.priority)];
    const pb = PRIORITY_SORT_RANK[normalizePriority(b.priority)];
    if (pa !== pb) return pa - pb;
    const sa =
      typeof a.spine_order === 'number' && Number.isFinite(a.spine_order)
        ? a.spine_order
        : Number.POSITIVE_INFINITY;
    const sb =
      typeof b.spine_order === 'number' && Number.isFinite(b.spine_order)
        ? b.spine_order
        : Number.POSITIVE_INFINITY;
    if (sa !== sb) return sa - sb;
    return a.title.toLowerCase().localeCompare(b.title.toLowerCase());
  });
}

interface FrontierItem {
  claim_id: string;
  title: string;
  kind: string;
  status: string;
  priority: ClaimPriority;
  queue: 'verify' | 'explore';
  reason: string;
  blast_radius: number;
  dependencies_verified: boolean;
  suggested_action: string;
}

interface FrontierResponse {
  lens_id: string;
  event_seq: number;
  verify_queue: FrontierItem[];
  explore_queue: FrontierItem[];
  parallel_groups: string[][];
  lens_ready: boolean;
  blocking_reasons: string[];
}

function formatFrontierReason(reason: string): string {
  switch (reason) {
    case 'stale_root':
      return 'Stale root';
    case 'ready_core_leaf':
      return 'Ready to verify';
    case 'competing_pictures':
      return 'Competing pictures';
    case 'open_question':
      return 'Open question';
    case 'untested_bottleneck':
      return 'Bottleneck assumption';
    default:
      return reason.replace(/_/g, ' ');
  }
}

function FrontierQueueSection({
  label,
  items,
  onSelect,
}: {
  label: string;
  items: FrontierItem[];
  onSelect: (claimId: string) => void;
}) {
  if (items.length === 0) return null;
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
      <span style={{ ...SUBTLE_META_STYLE, fontSize: 10.5, fontWeight: 600 }}>
        {label} ({items.length})
      </span>
      {items.slice(0, 4).map((item) => (
        <button
          key={`${label}-${item.claim_id}`}
          type="button"
          onClick={() => onSelect(item.claim_id)}
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 6,
            padding: '3px 6px',
            borderRadius: 'var(--r-sm, 4px)',
            border: '1px solid var(--line)',
            background: 'var(--bg-2)',
            color: 'var(--fg-1)',
            font: 'inherit',
            fontSize: 11,
            textAlign: 'left',
            cursor: 'pointer',
          }}
        >
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 }}>
            <MathText text={item.title} />
          </span>
          <span style={{ ...SUBTLE_META_STYLE, fontSize: 10, flex: 'none' }}>
            {formatFrontierReason(item.reason)}
          </span>
        </button>
      ))}
    </div>
  );
}

interface ProposalChangeRow {
  op: string;
  target: string;
  field?: string;
  summary: string;
}

interface ProposalItem {
  proposal_id: string;
  title: string;
  rationale: string;
  clean_rationale?: string;
  affected_nodes?: string[];
  affected_titles?: string[];
  affected_count?: number;
  change_summaries?: ProposalChangeRow[];
  concurrency_conflict?: boolean;
  stale_claims?: string[];
  stale_reason?: string;
  unified_diff: string;
}

interface ProposalRefreshNotice {
  status: 'already_applied' | 'unapplicable';
  reason: string;
}

interface LastProposalRuling {
  change_id: string;
  label: string;
}

function statusTone(status: string): 'ok' | 'warn' | 'danger' | undefined {
  if (status === 'verified') return 'ok';
  if (status === 'stale') return 'warn';
  if (status === 'refuted') return 'danger';
  return undefined;
}

function fallbackProposalSummaries(p: ProposalItem): ProposalChangeRow[] {
  if (Array.isArray(p.change_summaries) && p.change_summaries.length > 0) {
    return p.change_summaries;
  }
  const titles = p.affected_titles ?? [];
  if (titles.length > 0) {
    return titles.map((t) => ({
      op: 'Update',
      target: t,
      summary: 'Proposed claim revision',
    }));
  }
  return [];
}

export default function KnowledgePanel() {
  const session = useSession();
  const lastMsg = useMessage<{ kind?: string }>();
  const sessionId = session?.session ?? undefined;

  const [feed, setFeed] = useState<FeedResponse | null>(null);
  const [frontier, setFrontier] = useState<FrontierResponse | null>(null);
  const [showFrontier, setShowFrontier] = useState(false);
  const [proposals, setProposals] = useState<ProposalItem[]>([]);
  const [staleQueue, setStaleQueue] = useState<ClaimItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [priorityScope, setPriorityScope] = useState<PriorityScope>('all');
  const [groupBy, setGroupBy] = useState<'topic' | 'status'>('topic');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [showProposals, setShowProposals] = useState(false);
  const [showStaleList, setShowStaleList] = useState(false);
  const [applyingId, setApplyingId] = useState<string | null>(null);
  const [dismissingId, setDismissingId] = useState<string | null>(null);
  const [refreshingId, setRefreshingId] = useState<string | null>(null);
  const [revertingRuling, setRevertingRuling] = useState(false);
  const [lastRuling, setLastRuling] = useState<LastProposalRuling | null>(null);
  const [refreshNotices, setRefreshNotices] = useState<Record<string, ProposalRefreshNotice>>({});
  const reqSeq = useRef(0);

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedQuery(query.trim()), 150);
    return () => window.clearTimeout(t);
  }, [query]);

  const loadFeed = useCallback(async () => {
    const seq = ++reqSeq.current;
    try {
      setError(null);
      const [res, frontRes] = await Promise.all([
        call<FeedResponse>('kg.feed', {
          session: sessionId,
          status: statusFilter,
          group_by: groupBy,
          query: debouncedQuery || undefined,
        }),
        call<FrontierResponse>('kg.frontier', {
          session: sessionId,
          max_explore: 5,
        }).catch(() => null),
      ]);
      if (seq !== reqSeq.current) return;
      setFeed(res);
      setFrontier(frontRes);

      if (
        (statusFilter === 'stale' && res.counts.stale === 0) ||
        (statusFilter === 'refuted' && res.counts.refuted === 0) ||
        (statusFilter === 'superseded' && (res.counts.superseded ?? 0) === 0)
      ) {
        setStatusFilter('all');
      }

      if (res.counts.stale > 0) {
        const inlineStale = (res.items ?? []).filter((it) => it.is_stale);
        if (inlineStale.length > 0 || (statusFilter === 'all' && !debouncedQuery)) {
          setStaleQueue(inlineStale);
        } else {
          const staleRes = await call<FeedResponse>('kg.feed', {
            session: sessionId,
            status: 'stale',
            group_by: 'status',
          }).catch(() => null);
          if (seq !== reqSeq.current) return;
          setStaleQueue(staleRes?.items ?? []);
        }
      } else {
        setStaleQueue([]);
      }

      if (res.counts.pending_proposals > 0) {
        const pr = await call<{ proposals: ProposalItem[] }>('kg.proposals', { session: sessionId });
        if (seq !== reqSeq.current) return;
        setProposals(pr.proposals ?? []);
      } else {
        setProposals([]);
      }
    } catch (err) {
      if (seq !== reqSeq.current) return;
      setError(err instanceof Error ? err.message : 'Unable to load knowledge feed');
    } finally {
      if (seq === reqSeq.current) setLoading(false);
    }
  }, [sessionId, statusFilter, groupBy, debouncedQuery]);

  useEffect(() => {
    void loadFeed();
  }, [loadFeed, lastMsg]);

  const handleApplyProposal = async (proposalId: string) => {
    setApplyingId(proposalId);
    setError(null);
    try {
      const res = await call<{ applied_ids?: string[]; change_id?: string | null }>(
        'kg.apply_proposal',
        { session: sessionId, proposal_id: proposalId },
      );
      setRefreshNotices((prev) => {
        if (!(proposalId in prev)) return prev;
        const next = { ...prev };
        delete next[proposalId];
        return next;
      });
      if (res?.change_id) {
        setLastRuling({ change_id: res.change_id, label: 'Applied update' });
      }
      await loadFeed();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not apply proposal');
    } finally {
      setApplyingId(null);
    }
  };

  const handleDismissProposal = async (proposalId: string) => {
    setDismissingId(proposalId);
    setError(null);
    try {
      const res = await call<{ dismissed?: boolean; change_id?: string | null }>(
        'kg.dismiss_proposal',
        { session: sessionId, proposal_id: proposalId },
      );
      setRefreshNotices((prev) => {
        if (!(proposalId in prev)) return prev;
        const next = { ...prev };
        delete next[proposalId];
        return next;
      });
      if (res?.change_id) {
        setLastRuling({ change_id: res.change_id, label: 'Dismissed proposal' });
      }
      await loadFeed();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not dismiss proposal');
    } finally {
      setDismissingId(null);
    }
  };

  const handleRefreshProposal = async (proposalId: string) => {
    setRefreshingId(proposalId);
    setError(null);
    try {
      const res = await call<{
        status?: 'refreshed' | 'already_applied' | 'unapplicable';
        reason?: string;
      }>('kg.refresh_proposal', { session: sessionId, proposal_id: proposalId });
      if (res?.status === 'already_applied' || res?.status === 'unapplicable') {
        const fallbackReason =
          res.status === 'already_applied'
            ? 'All changes in this proposal are already present in the graph.'
            : 'Target claims changed or were deleted; this proposal can no longer be applied.';
        setRefreshNotices((prev) => ({
          ...prev,
          [proposalId]: {
            status: res.status as 'already_applied' | 'unapplicable',
            reason: res.reason || fallbackReason,
          },
        }));
      } else {
        setRefreshNotices((prev) => {
          if (!(proposalId in prev)) return prev;
          const next = { ...prev };
          delete next[proposalId];
          return next;
        });
      }
      await loadFeed();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not refresh proposal preview');
    } finally {
      setRefreshingId(null);
    }
  };

  const handleUndoLastRuling = async () => {
    if (!lastRuling || revertingRuling) return;
    setRevertingRuling(true);
    setError(null);
    try {
      await call('kg.revert_change', { session: sessionId, change_id: lastRuling.change_id });
      setLastRuling(null);
      await loadFeed();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not undo last proposal action');
    } finally {
      setRevertingRuling(false);
    }
  };

  const handleOpenVscode = async (opts: { view?: 'knowledge' | 'compute'; path?: string; line?: number }) => {
    setError(null);
    try {
      await call('workbench.open_vscode', {
        session: sessionId,
        view: opts.view ?? 'knowledge',
        path: opts.path,
        line: opts.line,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open VS Code');
    }
  };

  const counts = feed?.counts;
  const hasAttention = proposals.length > 0 || staleQueue.length > 0 || lastRuling !== null;

  const scopeCounts = useMemo(() => {
    const pc = counts?.priority_counts;
    if (pc) {
      return {
        all: counts.total,
        main: pc.core + pc.supporting,
      };
    }
    const items = feed?.items ?? [];
    let main = 0;
    for (const it of items) {
      const p = normalizePriority(it.priority);
      if (p === 'core' || p === 'supporting') {
        main += 1;
      }
    }
    return { all: counts?.total ?? items.length, main };
  }, [counts, feed]);

  const visibleGroups = useMemo(() => {
    if (!feed) return [] as FeedGroup[];
    const groups: FeedGroup[] = [];

    for (const grp of feed.groups) {
      const kept: ClaimItem[] = [];
      for (const item of grp.items) {
        const prio = normalizePriority(item.priority);
        if (priorityScope === 'main') {
          if (prio === 'core' || prio === 'supporting') kept.push(item);
        } else {
          kept.push(item);
        }
      }
      if (kept.length > 0) {
        const sorted = sortClaimsByPriority(kept);
        groups.push({ label: grp.label, count: sorted.length, items: sorted });
      }
    }

    return groups;
  }, [feed, priorityScope]);

  const totalVisible = visibleGroups.reduce((acc, g) => acc + g.count, 0);

  const renderClaimCard = (item: ClaimItem) => {
    const isExpanded = expandedId === item.id;
    const priority = normalizePriority(item.priority);
    const priorityLabel = formatPriorityLabel(priority, item.spine_order);
    const thumbSrc = item.plot_thumbnail || item.figure_previews?.[0]?.data_uri || null;
    const summaryText = item.summary ?? item.takeaway;
    const rawBody = isExpanded ? item.statement || summaryText : summaryText;
    const bodyText =
      !isExpanded && rawBody
        ? rawBody.replace(/(\$\$|\\\])\s*(?:…|\.{3})\s*$/, '$1')
        : rawBody;
    const rationale = (item.priority_rationale ?? '').trim();
    const nonFigureLocalSources = item.artifacts.filter(
      (art) =>
        (art.kind === 'file' || art.kind === 'hdf5') &&
        art.role !== 'figure' &&
        Boolean(art.path || art.target.split('#')[0]),
    );
    const primarySource =
      nonFigureLocalSources.find((art) => art.role === 'canonical') ??
      nonFigureLocalSources.find((art) => art.role === 'script') ??
      nonFigureLocalSources[0] ??
      null;
    const primarySourcePath = primarySource
      ? primarySource.path || primarySource.target.split('#')[0]
      : null;

    return (
      <article key={item.id} data-claim-card={item.id} data-priority={priority}>
        <Card
          onClick={() => setExpandedId(isExpanded ? null : item.id)}
          style={priorityCardStyle(priority, { isExpanded })}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap', minWidth: 0 }}>
            <span aria-hidden="true" style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}>
              <Dot tone={statusTone(item.status)} size={7} />
            </span>
            <span style={priorityChipStyle(priority)}>{priorityLabel}</span>
            {item.is_stale && (
              <span style={{ ...BADGE_PILL_STYLE, fontSize: 10.5, padding: '1px 6px', color: 'var(--fg-2)' }}>
                Stale
              </span>
            )}
            {item.is_refuted && (
              <span style={{ ...BADGE_PILL_STYLE, fontSize: 10.5, padding: '1px 6px', color: 'var(--fg-2)' }}>
                Refuted
              </span>
            )}
          </div>

          <button
            type="button"
            aria-expanded={isExpanded}
            aria-label={stripLatexToAccessibleText(item.title)}
            onClick={(e) => {
              e.stopPropagation();
              setExpandedId(isExpanded ? null : item.id);
            }}
            style={{
              width: '100%',
              minWidth: 0,
              border: 0,
              background: 'transparent',
              padding: 0,
              textAlign: 'left',
              cursor: 'pointer',
              font: 'inherit',
              fontSize: 'var(--text-2, 13px)',
              fontWeight: priority === 'core' ? 600 : priority === 'archived' ? 400 : 500,
              lineHeight: 1.38,
              color:
                priority === 'archived' && !isExpanded
                  ? 'var(--fg-3, var(--fg-2))'
                  : 'var(--fg-1)',
              textDecoration: priority === 'archived' && !isExpanded ? 'line-through' : 'none',
              textDecorationColor: 'var(--fg-3, var(--fg-2))',
              overflowWrap: 'break-word',
            }}
          >
            <MathText text={item.title} />
          </button>

          {bodyText && (
            <div
              style={{
                fontSize: 12,
                color: 'var(--fg-2)',
                lineHeight: 1.48,
                overflowWrap: 'break-word',
                whiteSpace: isExpanded ? 'pre-wrap' : 'normal',
              }}
            >
              <MathText text={bodyText} />
            </div>
          )}

          {thumbSrc && (
            <div>
              <div style={PLOT_THUMB_OUTER_STYLE}>
                <div style={PLOT_THUMB_INNER_STYLE}>
                  <img
                    src={thumbSrc}
                    alt={stripLatexToAccessibleText(`Figure for ${item.title}`)}
                    style={{
                      display: 'block',
                      width: 'auto',
                      maxWidth: '100%',
                      height: 'auto',
                      maxHeight: 132,
                      objectFit: 'contain',
                      borderRadius: 3,
                    }}
                  />
                </div>
              </div>
            </div>
          )}

          {(item.regime_chips.length > 0 || item.artifacts.length > 0) && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
              {item.regime_chips.slice(0, 3).map((rc) => (
                <span
                  key={rc}
                  style={{
                    fontSize: 11.5,
                    padding: '2px 6px',
                    borderRadius: 'var(--r-sm, 4px)',
                    background: 'var(--chip)',
                    color: 'var(--fg-1)',
                    overflowWrap: 'anywhere',
                    ...TABULAR_NUMS,
                  }}
                >
                  <MathText text={rc} />
                </span>
              ))}
              {item.artifacts.slice(0, isExpanded ? 6 : 2).map((art, i) => {
                const canOpenLocal =
                  art.kind === 'file' || art.kind === 'plot' || art.kind === 'hdf5';
                const openPath = art.path || art.target.split('#')[0];
                if (canOpenLocal && openPath) {
                  return (
                    <button
                      key={`${art.label}-${i}`}
                      type="button"
                      title={`Open ${art.label} in VS Code`}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleOpenVscode({
                          path: openPath,
                          line: art.line_start ?? undefined,
                        });
                      }}
                      style={{
                        fontSize: 11,
                        padding: '2px 6px',
                        borderRadius: 'var(--r-sm, 4px)',
                        border: '1px solid var(--line)',
                        background: 'var(--bg-2)',
                        color: 'var(--fg-1)',
                        cursor: 'pointer',
                        font: 'inherit',
                        maxWidth: '100%',
                        overflowWrap: 'anywhere',
                      }}
                    >
                      {art.label}
                    </button>
                  );
                }
                return (
                  <span
                    key={`${art.label}-${i}`}
                    style={{
                      fontSize: 11,
                      padding: '2px 6px',
                      borderRadius: 'var(--r-sm, 4px)',
                      border: '1px solid var(--line)',
                      color: 'var(--fg-2)',
                      maxWidth: '100%',
                      overflowWrap: 'anywhere',
                    }}
                  >
                    {art.label}
                  </span>
                );
              })}
            </div>
          )}

          {isExpanded && (
            <div
              data-claim-details={item.id}
              style={{
                paddingTop: 7,
                borderTop: '1px solid var(--line)',
                display: 'flex',
                flexDirection: 'column',
                gap: 6,
              }}
            >
              {rationale && (
                <div
                  style={{
                    fontSize: 11.5,
                    color: 'var(--fg-2)',
                    lineHeight: 1.42,
                    padding: '5px 7px',
                    borderRadius: 'var(--r-sm, 5px)',
                    background: 'var(--bg-2)',
                    border: '1px solid var(--line)',
                    overflowWrap: 'break-word',
                  }}
                >
                  <MathText text={rationale} />
                </div>
              )}
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: 6,
                  ...SUBTLE_META_STYLE,
                }}
              >
                <span>
                  {pluralize(item.incoming_count, 'supporting link')} ·{' '}
                  {pluralize(item.outgoing_count, 'outgoing link')}
                </span>
                <span>{humanizeKind(item.kind)}</span>
              </div>
              <Stack row style={{ gap: 6, flexWrap: 'wrap' }}>
                {primarySource && primarySourcePath && (
                  <Chip
                    title={`Open ${primarySource.human_label || primarySource.label} in VS Code`}
                    onClick={(e: MouseEvent) => {
                      e.stopPropagation();
                      void handleOpenVscode({
                        path: primarySourcePath,
                        line: primarySource.line_start ?? undefined,
                      });
                    }}
                  >
                    Open source
                  </Chip>
                )}
                <Chip
                  onClick={(e: MouseEvent) => {
                    e.stopPropagation();
                    void handleOpenVscode({ view: 'knowledge' });
                  }}
                >
                  View in Map
                </Chip>
              </Stack>
            </div>
          )}
        </Card>
      </article>
    );
  };

  return (
    <main
      aria-label="Knowledge Research Manager"
      style={{
        ...PANEL_STYLE,
        gap: '7px',
        padding:
          '8px var(--frame-trail, var(--pad, 10px)) var(--pad, 12px) var(--frame-lead, var(--pad, 10px))',
      }}
    >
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
          <h1 style={PANEL_H1_STYLE}>Knowledge</h1>
          {counts && (
            <span style={{ ...SUBTLE_META_STYLE, fontSize: 11 }}>
              {pluralize(counts.total, 'claim')} · {pluralize(counts.edges, 'link')}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, flex: 'none' }}>
          <Button
            title="Open Knowledge Map in VS Code"
            aria-label="Open in VS Code"
            style={{
              height: 24,
              padding: '0 8px',
              fontSize: 11,
              color: 'var(--fg-1)',
            }}
            onClick={() => void handleOpenVscode({ view: 'knowledge' })}
          >
            Open in VS Code
          </Button>
          <Button
            variant="icon"
            title="Refresh knowledge feed"
            aria-label="Refresh knowledge feed"
            style={{ height: 24, width: 24, color: 'var(--fg-1)' }}
            onClick={() => void loadFeed()}
          >
            ↻
          </Button>
        </div>
      </header>

      {frontier && (frontier.verify_queue.length > 0 || frontier.explore_queue.length > 0 || frontier.lens_ready) && (
        <section
          aria-label="Research Frontier"
          data-research-frontier="active"
          style={{ display: 'flex', flexDirection: 'column', gap: 5 }}
        >
          <Card
            style={{
              ...ELEVATED_CARD_STYLE,
              padding: '5px 8px',
              display: 'flex',
              flexDirection: 'column',
              gap: 6,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
              <button
                type="button"
                aria-expanded={showFrontier}
                onClick={() => setShowFrontier((v) => !v)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 6,
                  minWidth: 0,
                  flex: 1,
                  padding: 0,
                  border: 0,
                  background: 'transparent',
                  color: 'var(--fg-1)',
                  font: 'inherit',
                  textAlign: 'left',
                  cursor: 'pointer',
                }}
              >
                <span aria-hidden="true" style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}>
                  <Dot tone={frontier.lens_ready ? 'ok' : 'warn'} size={7} />
                </span>
                <span
                  style={{
                    fontWeight: 600,
                    fontSize: 11.5,
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  Frontier · {frontier.lens_ready ? 'Lens ready' : `${frontier.verify_queue.length} verify · ${frontier.explore_queue.length} explore`}
                </span>
              </button>
              <Chip
                on={showFrontier}
                style={filterChipStyle(showFrontier, { padding: '1px 6px', fontSize: 10.5 })}
                onClick={() => setShowFrontier((v) => !v)}
              >
                {showFrontier ? 'Hide' : 'Show'}
              </Chip>
            </div>
            {showFrontier && (
              <div style={{ borderTop: '1px solid var(--line)', paddingTop: 6, display: 'flex', flexDirection: 'column', gap: 6 }}>
                <FrontierQueueSection
                  label="Verify"
                  items={frontier.verify_queue}
                  onSelect={(cid) => {
                    setExpandedId(cid);
                    setStatusFilter('all');
                    setPriorityScope('all');
                  }}
                />
                <FrontierQueueSection
                  label="Explore"
                  items={frontier.explore_queue}
                  onSelect={(cid) => {
                    setExpandedId(cid);
                    setStatusFilter('all');
                    setPriorityScope('all');
                  }}
                />
              </div>
            )}
          </Card>
        </section>
      )}

      {hasAttention && (
        <section
          aria-label="Attention Queue"
          data-attention-queue="active"
          style={{ display: 'flex', flexDirection: 'column', gap: 5 }}
        >
          {lastRuling && (
            <div data-last-ruling-undo="true">
              <Card
                style={{
                  ...ELEVATED_CARD_STYLE,
                  padding: '4px 8px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 6,
                }}
              >
                <span
                  style={{
                    fontSize: 11,
                    color: 'var(--fg-2)',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {lastRuling.label}
                </span>
                <div style={{ display: 'flex', alignItems: 'center', gap: 4, flex: 'none' }}>
                  <Button
                    disabled={revertingRuling}
                    style={{ height: 20, padding: '0 7px', fontSize: 10.5 }}
                    onClick={() => void handleUndoLastRuling()}
                  >
                    {revertingRuling ? 'Undoing…' : 'Undo'}
                  </Button>
                  <Button
                    variant="icon"
                    aria-label="Hide undo banner"
                    style={{ height: 20, width: 20, fontSize: 11, color: 'var(--fg-3)' }}
                    onClick={() => setLastRuling(null)}
                  >
                    ×
                  </Button>
                </div>
              </Card>
            </div>
          )}

          {proposals.length > 0 && (
            <div data-attention-proposals="true">
              <Card
                style={{
                  ...ELEVATED_CARD_STYLE,
                  borderColor: 'var(--brand)',
                  padding: '5px 8px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                    <span aria-hidden="true" style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}>
                      <Dot tone="brand" size={7} />
                    </span>
                    <span
                      style={{
                        fontWeight: 500,
                        fontSize: 11.5,
                        color: 'var(--fg-1)',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                        ...TABULAR_NUMS,
                      }}
                    >
                      {pluralize(proposals.length, 'proposed update')}
                    </span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 4, flex: 'none' }}>
                    <Chip
                      on={showProposals}
                      style={filterChipStyle(showProposals, { padding: '1px 6px', fontSize: 10.5 })}
                      onClick={() => setShowProposals((v) => !v)}
                    >
                      {showProposals ? 'Hide' : 'Review'}
                    </Chip>
                    {!showProposals && proposals.length === 1 && !refreshNotices[proposals[0].proposal_id] && (
                      proposals[0].concurrency_conflict ? (
                        <Button
                          variant="primary"
                          disabled={
                            refreshingId === proposals[0].proposal_id ||
                            dismissingId === proposals[0].proposal_id
                          }
                          style={{ height: 20, padding: '0 7px', fontSize: 10.5 }}
                          onClick={() => void handleRefreshProposal(proposals[0].proposal_id)}
                        >
                          {refreshingId === proposals[0].proposal_id ? 'Refreshing…' : 'Refresh'}
                        </Button>
                      ) : (
                        <Button
                          variant="primary"
                          disabled={
                            applyingId === proposals[0].proposal_id ||
                            dismissingId === proposals[0].proposal_id
                          }
                          style={{ height: 20, padding: '0 7px', fontSize: 10.5 }}
                          onClick={() => void handleApplyProposal(proposals[0].proposal_id)}
                        >
                          {applyingId === proposals[0].proposal_id ? 'Applying…' : 'Apply'}
                        </Button>
                      )
                    )}
                  </div>
                </div>
                {showProposals &&
                  proposals.map((p) => {
                    const changeRows = fallbackProposalSummaries(p);
                    const affectedCount =
                      typeof p.affected_count === 'number'
                        ? p.affected_count
                        : (p.affected_nodes?.length ?? changeRows.length);
                    const displayRationale = p.clean_rationale || p.rationale;
                    const notice = refreshNotices[p.proposal_id];
                    const isStale = Boolean(p.concurrency_conflict);
                    const busy =
                      applyingId === p.proposal_id ||
                      dismissingId === p.proposal_id ||
                      refreshingId === p.proposal_id;
                    return (
                      <div
                        key={p.proposal_id}
                        style={{
                          borderTop: '1px solid var(--line)',
                          paddingTop: 8,
                          display: 'flex',
                          flexDirection: 'column',
                          gap: 6,
                          minWidth: 0,
                        }}
                      >
                        <div style={{ fontWeight: 500, fontSize: 12.5, color: 'var(--fg-1)', overflowWrap: 'break-word', lineHeight: 1.35 }}>
                          <MathText text={p.title} />
                        </div>
                        {notice ? (
                          <div
                            role="status"
                            style={{
                              fontSize: 11,
                              color: 'var(--warn)',
                              padding: '4px 6px',
                              borderRadius: 'var(--r-sm, 4px)',
                              background: 'var(--bg-2)',
                              border: '1px solid var(--warn)',
                              lineHeight: 1.38,
                            }}
                          >
                            {notice.reason}
                          </div>
                        ) : (
                          isStale && (
                            <div
                              role="status"
                              style={{
                                fontSize: 11,
                                color: 'var(--warn)',
                                padding: '4px 6px',
                                borderRadius: 'var(--r-sm, 4px)',
                                background: 'var(--bg-2)',
                                border: '1px solid var(--warn)',
                                lineHeight: 1.38,
                              }}
                            >
                              {p.stale_reason ||
                                'Modified since draft. Refresh preview before applying.'}
                            </div>
                          )
                        )}
                        {displayRationale && (
                          <div style={{ fontSize: 11.5, color: 'var(--fg-2)', lineHeight: 1.42, overflowWrap: 'break-word' }}>
                            <MathText text={displayRationale} />
                          </div>
                        )}
                        {changeRows.length > 0 && (
                          <div
                            style={{
                              display: 'flex',
                              flexDirection: 'column',
                              gap: 4,
                              padding: '6px 7px',
                              borderRadius: 'var(--r-sm, 5px)',
                              background: 'var(--bg-2)',
                              border: '1px solid var(--line)',
                            }}
                          >
                            {changeRows.slice(0, 6).map((row, rIdx) => (
                              <div
                                key={`${row.op}-${row.target}-${rIdx}`}
                                style={{
                                  display: 'flex',
                                  flexDirection: 'column',
                                  gap: 2,
                                  paddingTop: rIdx > 0 ? 4 : 0,
                                  borderTop: rIdx > 0 ? '1px solid var(--line)' : 'none',
                                  fontSize: 11.5,
                                  lineHeight: 1.35,
                                }}
                              >
                                <div style={{ display: 'flex', alignItems: 'center', gap: 5, minWidth: 0 }}>
                                  <span style={{ ...BADGE_PILL_STYLE, padding: '1px 5px', fontSize: 10 }}>
                                    {row.op}
                                  </span>
                                  <span style={{ fontWeight: 500, color: 'var(--fg-1)', overflowWrap: 'break-word', minWidth: 0 }}>
                                    <MathText text={row.target} />
                                  </span>
                                </div>
                                <div style={{ color: 'var(--fg-2)', paddingLeft: 2, overflowWrap: 'break-word' }}>
                                  {row.field ? `${row.field}: ` : ''}
                                  <MathText text={row.summary} />
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                          {affectedCount > 0 ? (
                            <span style={SUBTLE_META_STYLE}>
                              {pluralize(affectedCount, 'claim')} affected
                            </span>
                          ) : (
                            <span />
                          )}
                          <div style={{ display: 'flex', alignItems: 'center', gap: 5, flex: 'none' }}>
                            <Button
                              variant={notice ? 'primary' : undefined}
                              disabled={busy}
                              style={{ height: 'var(--ctl-sm, 26px)', padding: '0 8px', fontSize: 11.5 }}
                              onClick={() => void handleDismissProposal(p.proposal_id)}
                            >
                              {dismissingId === p.proposal_id ? 'Dismissing…' : 'Dismiss'}
                            </Button>
                            {!notice &&
                              (isStale ? (
                                <Button
                                  variant="primary"
                                  disabled={busy}
                                  style={{ height: 'var(--ctl-sm, 26px)', padding: '0 10px', fontSize: 11.5 }}
                                  onClick={() => void handleRefreshProposal(p.proposal_id)}
                                >
                                  {refreshingId === p.proposal_id
                                    ? 'Refreshing…'
                                    : 'Refresh preview'}
                                </Button>
                              ) : (
                                <Button
                                  variant="primary"
                                  disabled={busy}
                                  style={{ height: 'var(--ctl-sm, 26px)', padding: '0 10px', fontSize: 11.5 }}
                                  onClick={() => void handleApplyProposal(p.proposal_id)}
                                >
                                  {applyingId === p.proposal_id ? 'Applying…' : 'Apply Update'}
                                </Button>
                              ))}
                          </div>
                        </div>
                      </div>
                    );
                  })}
              </Card>
            </div>
          )}

          {staleQueue.length > 0 && (
            <div data-attention-stale="true">
              <Card
                style={{
                  ...ELEVATED_CARD_STYLE,
                  borderColor: 'var(--warn)',
                  padding: '5px 8px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 5,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                  <button
                    type="button"
                    aria-expanded={showStaleList}
                    aria-label={`${pluralize(staleQueue.length, 'stale claim')} to re-verify`}
                    onClick={() => setShowStaleList((v) => !v)}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      minWidth: 0,
                      flex: 1,
                      border: 0,
                      padding: 0,
                      background: 'transparent',
                      textAlign: 'left',
                      cursor: 'pointer',
                      font: 'inherit',
                      fontWeight: 500,
                      fontSize: 11.5,
                      color: 'var(--fg-1)',
                      ...TABULAR_NUMS,
                    }}
                  >
                    <span aria-hidden="true" style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}>
                      <Dot tone="warn" size={7} />
                    </span>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {pluralize(staleQueue.length, 'stale claim')} to re-verify
                    </span>
                  </button>
                  <Chip
                    on={statusFilter === 'stale'}
                    style={filterChipStyle(statusFilter === 'stale', { padding: '1px 6px', fontSize: 10.5 })}
                    onClick={() => setStatusFilter((cur) => (cur === 'stale' ? 'all' : 'stale'))}
                  >
                    {statusFilter === 'stale' ? 'Show all' : 'Focus'}
                  </Chip>
                </div>
                {showStaleList && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {staleQueue.slice(0, 4).map((sc) => (
                      <button
                        key={sc.id}
                        type="button"
                        aria-label={stripLatexToAccessibleText(sc.title)}
                        onClick={() => setExpandedId(sc.id)}
                        style={{
                          border: 0,
                          borderTop: '1px solid var(--line)',
                          background: 'transparent',
                          padding: '5px 0 0 0',
                          textAlign: 'left',
                          cursor: 'pointer',
                          font: 'inherit',
                          fontSize: 12,
                          color: 'var(--fg-1)',
                          lineHeight: 1.35,
                          overflowWrap: 'break-word',
                        }}
                      >
                        <MathText text={sc.title} />
                      </button>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}
        </section>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
        <label style={{ display: 'block', width: '100%' }}>
          <span style={SR_ONLY_STYLE}>Filter claims</span>
          <Input
            placeholder="Filter claims or topics…"
            value={query}
            style={{ ...FULL_WIDTH_INPUT_STYLE, padding: '4px 8px', fontSize: 11.5 }}
            onChange={(e: ChangeEvent<HTMLInputElement>) => setQuery(e.target.value)}
          />
        </label>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 5,
            minWidth: 0,
          }}
        >
          <div
            role="group"
            aria-label="Filter claims by narrative priority"
            style={{ ...SEGMENTED_GROUP_STYLE, gap: 1, padding: 2 }}
          >
            {(
              [
                ['all', 'All', 'All claims', scopeCounts.all],
                ['main', 'Main', 'Core + Supporting claims', scopeCounts.main],
              ] as const
            ).map(([scopeKey, label, title, count]) => (
              <button
                key={scopeKey}
                type="button"
                title={title}
                aria-label={`${title} (${count})`}
                aria-pressed={priorityScope === scopeKey}
                style={{
                  ...segmentedBtnStyle(priorityScope === scopeKey),
                  padding: '2px 5px',
                  fontSize: 10.5,
                  ...TABULAR_NUMS,
                }}
                onClick={() => setPriorityScope(scopeKey)}
              >
                {label} {count}
              </button>
            ))}
          </div>

          <div
            role="group"
            aria-label="Group claims by"
            style={{ ...SEGMENTED_GROUP_STYLE, gap: 1, padding: 2 }}
          >
            <button
              type="button"
              aria-pressed={groupBy === 'topic'}
              style={{ ...segmentedBtnStyle(groupBy === 'topic'), padding: '2px 6px', fontSize: 10.5 }}
              onClick={() => setGroupBy('topic')}
            >
              Topic
            </button>
            <button
              type="button"
              aria-pressed={groupBy === 'status'}
              style={{ ...segmentedBtnStyle(groupBy === 'status'), padding: '2px 6px', fontSize: 10.5 }}
              onClick={() => setGroupBy('status')}
            >
              Status
            </button>
          </div>
        </div>

        <nav
          aria-label="Knowledge status filters"
          style={{ display: 'flex', alignItems: 'center', gap: 3, flexWrap: 'wrap' }}
        >
          <Chip
            on={statusFilter === 'all'}
            style={filterChipStyle(statusFilter === 'all', { padding: '2px 5px', fontSize: 10.5 })}
            onClick={() => setStatusFilter('all')}
          >
            All
          </Chip>
          {(
            [
              ['verified', 'Verified', 'ok', counts?.verified ?? 0],
              ['stale', 'Stale', 'warn', counts?.stale ?? 0],
              ['proposed', 'Proposed', undefined, counts?.proposed ?? 0],
              ['refuted', 'Refuted', 'danger', counts?.refuted ?? 0],
              ['superseded', 'Superseded', undefined, counts?.superseded ?? 0],
            ] as const
          )
            .filter(([key, , , cnt]) => (key === 'superseded' ? cnt > 0 : !counts || cnt > 0))
            .map(([key, label, tone, cnt]) => (
              <Chip
                key={key}
                on={statusFilter === key}
                style={filterChipStyle(statusFilter === key, { padding: '2px 5px', fontSize: 10.5, gap: 3 })}
                onClick={() => setStatusFilter(key)}
              >
                <span aria-hidden="true" style={{ display: 'inline-flex', alignItems: 'center' }}>
                  <Dot tone={tone} size={5} style={key === 'superseded' ? { opacity: 0.65 } : undefined} />
                </span>
                <span>
                  {label}
                  {counts ? ` ${cnt}` : ''}
                </span>
              </Chip>
            ))}
        </nav>
      </div>

      {error && (
        <div role="alert">
          <Card style={{ borderColor: 'var(--danger)', padding: '6px 8px' }}>
            <Text style={{ color: 'var(--fg-1)', fontSize: 12 }}>{error}</Text>
          </Card>
        </div>
      )}

      {loading ? (
        <Text style={{ color: 'var(--fg-2)', fontSize: 12 }}>Reading physics knowledge base…</Text>
      ) : !feed || totalVisible === 0 ? (
        <Card style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <Text style={{ fontWeight: 500, color: 'var(--fg-1)' }}>
            {counts && counts.total > 0 ? 'No matching claims' : 'No claims recorded yet'}
          </Text>
          <Text style={{ color: 'var(--fg-2)', fontSize: 12, lineHeight: 1.45 }}>
            {counts && counts.total > 0
              ? 'Clear the search box or switch the priority/status filter to see all recorded claims.'
              : 'Verified derivations, numerical findings, and figure links appear here automatically as you work.'}
          </Text>
        </Card>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {visibleGroups.map((group) => (
            <section key={group.label} aria-label={group.label} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <h2 style={{ ...SECTION_HEADING_STYLE, ...TABULAR_NUMS }}>
                {group.label} · {group.count}
              </h2>
              {group.items.map(renderClaimCard)}
            </section>
          ))}
        </div>
      )}
    </main>
  );
}
