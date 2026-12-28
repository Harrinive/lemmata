import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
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
  MONO_FONT_FAMILY,
  MONO_META_STYLE,
  PANEL_STYLE,
  QUIET_LAUNCHER_BTN_STYLE,
  SECTION_HEADING_STYLE,
  SHARED_PANEL_CSS,
  SUBTLE_META_STYLE,
  TABULAR_NUMS,
  type ClaimPriority,
  type SemanticTone,
  attentionCardStyle,
  normalizePriority,
  pluralize,
  statusTextColor,
  statusTextStyle,
} from './shared/panel_style';

interface ClaimItem {
  review_finding?: { outcome: 'error' | 'unresolved'; evidence: string };
  id: string;
  title: string;
  kind?: string;
  status: string;
  priority?: string | null;
  is_stale: boolean;
  is_refuted: boolean;
  topic?: string;
  cluster?: string | null;
}

interface FeedGroup {
  label: string;
  count: number;
  items: ClaimItem[];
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
    edges: number;
    pending_proposals: number;
  };
  group_by: string;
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
  stale_reason?: string;
}

interface ProposalRefreshNotice {
  status: 'already_applied' | 'unapplicable';
  reason: string;
}

interface LastProposalRuling {
  change_id: string;
  label: string;
}

const PRIORITY_RANK: Record<ClaimPriority, number> = {
  core: 0,
  supporting: 1,
  archived: 2,
};

function statusTone(status: string): 'ok' | 'warn' | 'danger' | undefined {
  if (status === 'verified') return 'ok';
  if (status === 'stale') return 'warn';
  if (status === 'refuted') return 'danger';
  return undefined;
}

function claimSemanticTone(item: ClaimItem): SemanticTone {
  if (item.is_refuted || item.status === 'refuted') return 'danger';
  if (item.is_stale || item.status === 'stale') return 'warn';
  if (item.status === 'verified') return 'ok';
  return 'neutral';
}

export function formatStatusLabel(status?: string | null): string {
  const clean = (status ?? 'proposed').trim().toLowerCase();
  if (!clean || clean === 'proposed') return 'Working';
  if (clean === 'verified') return 'Accepted';
  return clean.charAt(0).toUpperCase() + clean.slice(1);
}

function sortClaimsForRail(items: ClaimItem[]): ClaimItem[] {
  return items
    .map((item, idx) => ({ item, idx }))
    .sort((a, b) => {
      const pa = PRIORITY_RANK[normalizePriority(a.item.priority)];
      const pb = PRIORITY_RANK[normalizePriority(b.item.priority)];
      if (pa !== pb) return pa - pb;
      return a.idx - b.idx;
    })
    .map((entry) => entry.item);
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

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <span className="lemmata-chevron" data-open={open ? 'true' : 'false'} aria-hidden="true">
      <svg
        width="11"
        height="11"
        viewBox="0 0 16 16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        style={{ display: 'block' }}
      >
        <path d="M6 3.75L10.25 8 6 12.25" />
      </svg>
    </span>
  );
}

export default function KnowledgePanel() {
  const session = useSession();
  const lastMsg = useMessage<{ kind?: string }>();
  const { sessionId, cwd: sessionCwd } = extractSessionContext(session);

  const [feed, setFeed] = useState<FeedResponse | null>(null);
  const [proposals, setProposals] = useState<ProposalItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showProposals, setShowProposals] = useState(false);
  const [showStaleList, setShowStaleList] = useState(false);
  const [showRefutedList, setShowRefutedList] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [applyingId, setApplyingId] = useState<string | null>(null);
  const [dismissingId, setDismissingId] = useState<string | null>(null);
  const [refreshingId, setRefreshingId] = useState<string | null>(null);
  const [revertingRuling, setRevertingRuling] = useState(false);
  const [lastRuling, setLastRuling] = useState<LastProposalRuling | null>(null);
  const [refreshNotices, setRefreshNotices] = useState<Record<string, ProposalRefreshNotice>>({});
  const reqSeq = useRef(0);

  const loadFeed = useCallback(
    async (opts?: { manual?: boolean }) => {
      const seq = ++reqSeq.current;
      if (opts?.manual) setRefreshing(true);
      try {
        setError(null);
        const res = await call<FeedResponse>('kg.feed', {
          session: sessionId,
          group_by: 'topic',
        });
        if (seq !== reqSeq.current) return;
        setFeed(res);

        if (res.counts.pending_proposals > 0) {
          const pr = await call<{ proposals: ProposalItem[] }>('kg.proposals', {
            session: sessionId,
          });
          if (seq !== reqSeq.current) return;
          setProposals(pr.proposals ?? []);
        } else {
          setProposals([]);
        }
      } catch (err) {
        if (seq !== reqSeq.current) return;
        setError(err instanceof Error ? err.message : 'Unable to load knowledge feed');
      } finally {
        if (seq === reqSeq.current) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    },
    [sessionId],
  );

  useEffect(() => {
    void loadFeed();
  }, [loadFeed, lastMsg]);

  const handleApproveProposal = async (proposalId: string) => {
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
        setLastRuling({ change_id: res.change_id, label: 'Approved proposal' });
      }
      await loadFeed();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not approve proposal');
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

  const handleOpenKnowledgeMap = async () => {
    setError(null);
    try {
      await call('workbench.open_vscode', {
        ...(sessionId ? { session: sessionId } : {}),
        ...(sessionCwd ? { cwd: sessionCwd } : {}),
        view: 'knowledge',
        window: 'main',
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open VS Code');
    }
  };

  const allItems = useMemo(() => {
    if (!feed) return [] as ClaimItem[];
    if (Array.isArray(feed.groups) && feed.groups.length > 0) {
      return feed.groups.flatMap((g) => g.items ?? []);
    }
    return Array.isArray(feed.items) ? feed.items : [];
  }, [feed]);

  const staleClaims = useMemo(
    () => allItems.filter((it) => it.is_stale || it.status === 'stale'),
    [allItems],
  );
  const refutedClaims = useMemo(
    () => allItems.filter((it) => it.is_refuted || it.status === 'refuted'),
    [allItems],
  );

  const { activeGroups, archivedItems } = useMemo(() => {
    if (!feed) return { activeGroups: [] as FeedGroup[], archivedItems: [] as ClaimItem[] };
    const groups: FeedGroup[] = [];
    const archived: ClaimItem[] = [];
    for (const grp of feed.groups ?? []) {
      const kept: ClaimItem[] = [];
      for (const item of grp.items ?? []) {
        if (normalizePriority(item.priority) === 'archived') {
          archived.push(item);
        } else {
          kept.push(item);
        }
      }
      if (kept.length > 0) {
        const sorted = sortClaimsForRail(kept);
        groups.push({ label: grp.label, count: sorted.length, items: sorted });
      }
    }
    return { activeGroups: groups, archivedItems: archived };
  }, [feed]);

  const counts = feed?.counts;
  const hasAttention =
    proposals.length > 0 ||
    staleClaims.length > 0 ||
    refutedClaims.length > 0 ||
    lastRuling !== null;
  const showGroupHeadings = activeGroups.length > 1;

  const renderClaimRow = (item: ClaimItem, itemIndex: number) => {
    const priority = normalizePriority(item.priority);
    const isCore = priority === 'core';
    const isArchived = priority === 'archived';
    const accessibleTitle = stripLatexToAccessibleText(item.title);
    const statusLabel = formatStatusLabel(item.status);
    const tone = claimSemanticTone(item);

    return (
      <article
        key={item.id}
        className="lemmata-list-item"
        data-claim-card={item.id}
        data-priority={priority}
        data-status={item.status}
        style={{ '--item-idx': itemIndex } as CSSProperties}
      >
        <button
          type="button"
          className="lemmata-claim-row"
          title={`${statusLabel} · Open in VS Code Knowledge Map`}
          aria-label={`${item.id} (${statusLabel}): ${accessibleTitle} — Open in Knowledge Map`}
          style={FLAT_ROW_STYLE}
          onClick={() => void handleOpenKnowledgeMap()}
        >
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
                style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
              >
                <Dot tone={statusTone(item.status)} size={6} />
              </span>
              <span
                style={{
                  ...MONO_META_STYLE,
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {item.id}
              </span>
              {isCore && (
                <>
                  <span
                    aria-hidden="true"
                    style={{
                      fontSize: 10.5,
                      color: 'var(--fg-3, var(--fg-2))',
                      flex: 'none',
                    }}
                  >
                    ·
                  </span>
                  <span
                    style={{
                      fontSize: 10.5,
                      fontWeight: 600,
                      lineHeight: 1.25,
                      color: statusTextColor('brand'),
                      flex: 'none',
                    }}
                  >
                    Core
                  </span>
                </>
              )}
              {isArchived && (
                <>
                  <span
                    aria-hidden="true"
                    style={{
                      fontSize: 10.5,
                      color: 'var(--fg-3, var(--fg-2))',
                      flex: 'none',
                    }}
                  >
                    ·
                  </span>
                  <span
                    style={{
                      fontSize: 10.5,
                      fontWeight: 500,
                      lineHeight: 1.25,
                      color: 'var(--fg-2)',
                      flex: 'none',
                    }}
                  >
                    Archived
                  </span>
                </>
              )}
            </div>
            <span style={statusTextStyle(tone)}>{statusLabel}</span>
          </div>

          <div
            style={{
              fontFamily: 'var(--font, inherit)',
              fontSize: 12,
              fontWeight: isCore ? 600 : isArchived ? 400 : 500,
              lineHeight: 1.38,
              color: isArchived ? 'var(--fg-2)' : 'var(--fg-1)',
              textDecoration: isArchived ? 'line-through' : 'none',
              textDecorationColor: 'color-mix(in srgb, var(--fg-2) 60%, transparent)',
              overflowWrap: 'break-word',
            }}
          >
            <MathText text={item.title} />
          </div>

          {item.review_finding && (
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 5,
                fontSize: 10.5,
                fontWeight: 500,
                lineHeight: 1.3,
                color: statusTextColor('warn'),
              }}
              title={item.review_finding.evidence}
            >
              <Dot tone="warn" size={5} />
              <span>
                {item.review_finding.outcome === 'error'
                  ? 'Review found a contradiction'
                  : 'Review unresolved'}
              </span>
            </div>
          )}
        </button>
      </article>
    );
  };

  let runningRowIdx = 0;

  return (
    <main aria-label="Knowledge Research Manager" style={PANEL_STYLE}>
      <style>{SHARED_PANEL_CSS}</style>

      {/* Compact Single-Row Header */}
      <header style={HEADER_ROW_STYLE}>
        <h1 className="sr-only">Knowledge</h1>
        <div style={HEADER_SUMMARY_STYLE}>
          {counts ? (
            <>
              <strong style={HEADER_COUNT_LEAD_STYLE}>{counts.total}</strong>{' '}
              {counts.total === 1 ? 'claim' : 'claims'}
              <span aria-hidden="true" style={{ margin: '0 4px', opacity: 0.55 }}>
                ·
              </span>
              {pluralize(counts.edges, 'link')}
            </>
          ) : (
            <strong style={HEADER_COUNT_LEAD_STYLE}>Knowledge</strong>
          )}
        </div>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4, flex: 'none' }}>
          <button
            type="button"
            className="lemmata-open-wb-btn"
            style={QUIET_LAUNCHER_BTN_STYLE}
            title="Open Knowledge Map in VS Code"
            aria-label="Open Knowledge Map"
            onClick={() => void handleOpenKnowledgeMap()}
          >
            <span>Knowledge Map</span>
            <span aria-hidden="true" className="lemmata-open-wb-arrow">
              <ExternalArrowIcon />
            </span>
          </button>
          <Button
            variant="icon"
            className="lemmata-icon-btn"
            title="Refresh knowledge feed"
            aria-label="Refresh knowledge feed"
            disabled={refreshing}
            style={{ height: 24, width: 24, flex: 'none', color: 'var(--fg-2)' }}
            onClick={() => void loadFeed({ manual: true })}
          >
            <RefreshIcon spinning={refreshing} />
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

      {/* Attention Triage Queue */}
      {hasAttention && (
        <section
          aria-label="Attention Queue"
          data-attention-queue="active"
          style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
        >
          {lastRuling && (
            <div data-last-ruling-undo="true">
              <Card
                className="lemmata-attention-card"
                style={attentionCardStyle('neutral', {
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
                    className="lemmata-action-btn"
                    disabled={revertingRuling}
                    style={{ height: 22, padding: '0 8px', fontSize: 10.5 }}
                    onClick={() => void handleUndoLastRuling()}
                  >
                    {revertingRuling ? 'Undoing…' : 'Undo'}
                  </Button>
                  <Button
                    variant="icon"
                    className="lemmata-icon-btn"
                    aria-label="Hide undo banner"
                    style={{ height: 22, width: 22, fontSize: 11, color: 'var(--fg-2)' }}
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
                className="lemmata-attention-card"
                style={attentionCardStyle('brand', {
                  padding: '7px 9px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                })}
              >
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 6,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                    <span
                      aria-hidden="true"
                      className="lemmata-dot-pulse"
                      style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                    >
                      <Dot tone="brand" size={6} />
                    </span>
                    <span
                      style={{
                        fontWeight: 600,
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
                    <Button
                      className="lemmata-action-btn"
                      aria-expanded={showProposals}
                      style={{ height: 22, padding: '0 8px', fontSize: 10.5 }}
                      onClick={() => setShowProposals((v) => !v)}
                    >
                      {showProposals ? 'Hide' : 'Review'}
                    </Button>
                  </div>
                </div>

                {!showProposals &&
                  proposals.length === 1 &&
                  !refreshNotices[proposals[0].proposal_id] && (
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 5,
                        paddingLeft: 12,
                      }}
                    >
                      {proposals[0].concurrency_conflict ? (
                        <Button
                          variant="primary"
                          className="lemmata-action-btn"
                          disabled={
                            refreshingId === proposals[0].proposal_id ||
                            dismissingId === proposals[0].proposal_id
                          }
                          style={{ height: 22, padding: '0 9px', fontSize: 10.5 }}
                          onClick={() => void handleRefreshProposal(proposals[0].proposal_id)}
                        >
                          {refreshingId === proposals[0].proposal_id ? 'Refreshing…' : 'Refresh'}
                        </Button>
                      ) : (
                        <Button
                          variant="primary"
                          className="lemmata-action-btn"
                          disabled={
                            applyingId === proposals[0].proposal_id ||
                            dismissingId === proposals[0].proposal_id
                          }
                          style={{ height: 22, padding: '0 9px', fontSize: 10.5 }}
                          onClick={() => void handleApproveProposal(proposals[0].proposal_id)}
                        >
                          {applyingId === proposals[0].proposal_id ? 'Approving…' : 'Approve'}
                        </Button>
                      )}
                      <Button
                        className="lemmata-action-btn"
                        disabled={
                          applyingId === proposals[0].proposal_id ||
                          dismissingId === proposals[0].proposal_id ||
                          refreshingId === proposals[0].proposal_id
                        }
                        style={{ height: 22, padding: '0 8px', fontSize: 10.5 }}
                        onClick={() => void handleDismissProposal(proposals[0].proposal_id)}
                      >
                        {dismissingId === proposals[0].proposal_id ? '…' : 'Dismiss'}
                      </Button>
                    </div>
                  )}

                {showProposals && (
                  <div
                    className="lemmata-disclosure-body"
                    style={{ display: 'flex', flexDirection: 'column', gap: 7, minWidth: 0 }}
                  >
                    {proposals.map((p) => {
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
                            paddingTop: 7,
                            display: 'flex',
                            flexDirection: 'column',
                            gap: 6,
                            minWidth: 0,
                          }}
                        >
                          <div
                            style={{
                              fontWeight: 600,
                              fontSize: 12,
                              color: 'var(--fg-1)',
                              overflowWrap: 'break-word',
                              lineHeight: 1.35,
                            }}
                          >
                            <MathText text={p.title} />
                          </div>
                          {notice ? (
                            <div
                              role="status"
                              style={{
                                fontSize: 11,
                                color: statusTextColor('warn'),
                                padding: '5px 7px',
                                borderRadius: 'var(--r-sm, 6px)',
                                background: 'color-mix(in srgb, var(--warn) 10%, var(--bg-1))',
                                border: '1px solid color-mix(in srgb, var(--warn) 32%, var(--line))',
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
                                  color: statusTextColor('warn'),
                                  padding: '5px 7px',
                                  borderRadius: 'var(--r-sm, 6px)',
                                  background: 'color-mix(in srgb, var(--warn) 10%, var(--bg-1))',
                                  border:
                                    '1px solid color-mix(in srgb, var(--warn) 32%, var(--line))',
                                  lineHeight: 1.38,
                                }}
                              >
                                {p.stale_reason ||
                                  'Modified since draft. Refresh preview before approving.'}
                              </div>
                            )
                          )}
                          {displayRationale && (
                            <div
                              style={{
                                fontSize: 11.5,
                                color: 'var(--fg-2)',
                                lineHeight: 1.42,
                                overflowWrap: 'break-word',
                              }}
                            >
                              <MathText text={displayRationale} />
                            </div>
                          )}
                          {changeRows.length > 0 && (
                            <div
                              style={{
                                display: 'flex',
                                flexDirection: 'column',
                                gap: 4,
                                padding: '6px 8px',
                                borderRadius: 'var(--r-sm, 6px)',
                                background: 'var(--bg-1)',
                                border: '1px solid var(--line)',
                              }}
                            >
                              {changeRows.slice(0, 5).map((row, rIdx) => (
                                <div
                                  key={`${row.op}-${row.target}-${rIdx}`}
                                  style={{
                                    display: 'flex',
                                    flexDirection: 'column',
                                    gap: 2,
                                    paddingTop: rIdx > 0 ? 5 : 0,
                                    borderTop: rIdx > 0 ? '1px solid var(--line)' : 'none',
                                    fontSize: 11,
                                    lineHeight: 1.35,
                                  }}
                                >
                                  <div
                                    style={{
                                      display: 'flex',
                                      alignItems: 'baseline',
                                      gap: 6,
                                      minWidth: 0,
                                    }}
                                  >
                                    <span
                                      style={{
                                        fontFamily: MONO_FONT_FAMILY,
                                        fontSize: 9.5,
                                        fontWeight: 600,
                                        letterSpacing: '0.03em',
                                        textTransform: 'uppercase',
                                        color: statusTextColor('brand'),
                                        flex: 'none',
                                      }}
                                    >
                                      {row.op}
                                    </span>
                                    <span
                                      style={{
                                        fontWeight: 500,
                                        color: 'var(--fg-1)',
                                        overflowWrap: 'break-word',
                                        minWidth: 0,
                                      }}
                                    >
                                      <MathText text={row.target} />
                                    </span>
                                  </div>
                                  <div
                                    style={{
                                      color: 'var(--fg-2)',
                                      overflowWrap: 'anywhere',
                                    }}
                                  >
                                    {row.field ? `${row.field}: ` : ''}
                                    <MathText text={row.summary} />
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                          <div
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'space-between',
                              gap: 6,
                            }}
                          >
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
                                className="lemmata-action-btn"
                                disabled={busy}
                                style={{ height: 24, padding: '0 8px', fontSize: 11 }}
                                onClick={() => void handleDismissProposal(p.proposal_id)}
                              >
                                {dismissingId === p.proposal_id ? 'Dismissing…' : 'Dismiss'}
                              </Button>
                              {!notice &&
                                (isStale ? (
                                  <Button
                                    variant="primary"
                                    className="lemmata-action-btn"
                                    disabled={busy}
                                    style={{ height: 24, padding: '0 9px', fontSize: 11 }}
                                    onClick={() => void handleRefreshProposal(p.proposal_id)}
                                  >
                                    {refreshingId === p.proposal_id ? 'Refreshing…' : 'Refresh'}
                                  </Button>
                                ) : (
                                  <Button
                                    variant="primary"
                                    className="lemmata-action-btn"
                                    disabled={busy}
                                    style={{ height: 24, padding: '0 9px', fontSize: 11 }}
                                    onClick={() => void handleApproveProposal(p.proposal_id)}
                                  >
                                    {applyingId === p.proposal_id ? 'Approving…' : 'Approve'}
                                  </Button>
                                ))}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </Card>
            </div>
          )}

          {staleClaims.length > 0 && (
            <div data-attention-stale="true">
              <Card
                className="lemmata-attention-card"
                style={attentionCardStyle('warn', {
                  padding: '6px 8px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 4,
                })}
              >
                <button
                  type="button"
                  className="lemmata-disclosure-btn"
                  aria-expanded={showStaleList}
                  aria-label={`${pluralize(staleClaims.length, 'stale claim')} to re-verify`}
                  onClick={() => setShowStaleList((v) => !v)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 6,
                    width: '100%',
                    border: 0,
                    padding: '2px 3px',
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
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                    <span
                      aria-hidden="true"
                      style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                    >
                      <Dot tone="warn" size={6} />
                    </span>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {pluralize(staleClaims.length, 'stale claim')} to re-verify
                    </span>
                  </span>
                  <ChevronIcon open={showStaleList} />
                </button>
                {showStaleList && (
                  <div
                    className="lemmata-disclosure-body"
                    style={{ display: 'flex', flexDirection: 'column', gap: 2 }}
                  >
                    {staleClaims.map((sc) => (
                      <button
                        key={sc.id}
                        type="button"
                        className="lemmata-sub-row"
                        aria-label={`${sc.id}: ${stripLatexToAccessibleText(sc.title)} — Open in Knowledge Map`}
                        onClick={() => void handleOpenKnowledgeMap()}
                        style={{
                          border: 0,
                          borderTop: '1px solid var(--line)',
                          background: 'transparent',
                          padding: '5px 4px',
                          textAlign: 'left',
                          cursor: 'pointer',
                          font: 'inherit',
                          fontSize: 11.5,
                          color: 'var(--fg-1)',
                          lineHeight: 1.35,
                          overflowWrap: 'break-word',
                        }}
                      >
                        <span
                          style={{
                            ...MONO_META_STYLE,
                            marginRight: 5,
                          }}
                        >
                          {sc.id}
                        </span>
                        <MathText text={sc.title} />
                      </button>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}

          {refutedClaims.length > 0 && (
            <div data-attention-refuted="true">
              <Card
                className="lemmata-attention-card"
                style={attentionCardStyle('danger', {
                  padding: '6px 8px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 4,
                })}
              >
                <button
                  type="button"
                  className="lemmata-disclosure-btn"
                  aria-expanded={showRefutedList}
                  aria-label={`${pluralize(refutedClaims.length, 'refuted claim')}`}
                  onClick={() => setShowRefutedList((v) => !v)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 6,
                    width: '100%',
                    border: 0,
                    padding: '2px 3px',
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
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                    <span
                      aria-hidden="true"
                      style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                    >
                      <Dot tone="danger" size={6} />
                    </span>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {pluralize(refutedClaims.length, 'refuted claim')}
                    </span>
                  </span>
                  <ChevronIcon open={showRefutedList} />
                </button>
                {showRefutedList && (
                  <div
                    className="lemmata-disclosure-body"
                    style={{ display: 'flex', flexDirection: 'column', gap: 2 }}
                  >
                    {refutedClaims.map((rc) => (
                      <button
                        key={rc.id}
                        type="button"
                        className="lemmata-sub-row"
                        aria-label={`${rc.id}: ${stripLatexToAccessibleText(rc.title)} — Open in Knowledge Map`}
                        onClick={() => void handleOpenKnowledgeMap()}
                        style={{
                          border: 0,
                          borderTop: '1px solid var(--line)',
                          background: 'transparent',
                          padding: '5px 4px',
                          textAlign: 'left',
                          cursor: 'pointer',
                          font: 'inherit',
                          fontSize: 11.5,
                          color: 'var(--fg-1)',
                          lineHeight: 1.35,
                          overflowWrap: 'break-word',
                        }}
                      >
                        <span
                          style={{
                            ...MONO_META_STYLE,
                            marginRight: 5,
                          }}
                        >
                          {rc.id}
                        </span>
                        <MathText text={rc.title} />
                      </button>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}
        </section>
      )}

      {/* Grouped Flat Claim Lists */}
      {loading ? (
        <div
          aria-busy="true"
          style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
        >
          <Text style={{ color: 'var(--fg-2)', fontSize: 11.5 }}>
            Reading physics knowledge base…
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
                <div className="lemmata-skeleton-bar" style={{ width: '40%', height: 9 }} />
                <div className="lemmata-skeleton-bar" style={{ width: '86%', height: 11 }} />
              </div>
            ))}
          </div>
        </div>
      ) : !feed || (activeGroups.length === 0 && archivedItems.length === 0) ? (
        <Card
          style={{
            ...GROUP_LIST_CONTAINER_STYLE,
            gap: 4,
            padding: '10px 11px',
          }}
        >
          <Text style={{ fontWeight: 600, color: 'var(--fg-1)', fontSize: 12 }}>
            No claims recorded yet
          </Text>
          <Text style={{ color: 'var(--fg-2)', fontSize: 11.5, lineHeight: 1.48 }}>
            Derivations and numerical findings appear here automatically. Open Knowledge
            Map in VS Code to inspect full statements, figures, and causal links.
          </Text>
        </Card>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {activeGroups.map((group) => (
            <section
              key={group.label}
              aria-label={group.label}
              style={{ display: 'flex', flexDirection: 'column', gap: 5 }}
            >
              {showGroupHeadings && (
                <div style={GROUP_HEADER_ROW_STYLE}>
                  <h2 style={SECTION_HEADING_STYLE}>{group.label}</h2>
                  <span style={GROUP_COUNT_STYLE}>{group.count}</span>
                </div>
              )}
              <div className="lemmata-list-group" style={GROUP_LIST_CONTAINER_STYLE}>
                {group.items.map((item) => renderClaimRow(item, runningRowIdx++))}
              </div>
            </section>
          ))}

          {archivedItems.length > 0 && (
            <section
              aria-label="Archived Claims"
              style={{ display: 'flex', flexDirection: 'column', gap: 5 }}
            >
              <button
                type="button"
                className="lemmata-disclosure-btn"
                aria-expanded={showArchived}
                onClick={() => setShowArchived((v) => !v)}
                style={{
                  alignSelf: 'flex-start',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 5,
                  border: 0,
                  background: 'transparent',
                  padding: '3px 4px',
                  borderRadius: 'var(--r-sm, 6px)',
                  font: 'inherit',
                  fontSize: 11,
                  fontWeight: 500,
                  color: 'var(--fg-2)',
                  cursor: 'pointer',
                  ...TABULAR_NUMS,
                }}
              >
                <ChevronIcon open={showArchived} />
                <span>
                  {showArchived ? 'Hide' : 'Show'} archived ({archivedItems.length})
                </span>
              </button>
              {showArchived && (
                <div
                  className="lemmata-disclosure-body lemmata-list-group"
                  style={GROUP_LIST_CONTAINER_STYLE}
                >
                  {archivedItems.map((item, aIdx) => renderClaimRow(item, aIdx))}
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </main>
  );
}
