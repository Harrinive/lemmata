import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Button,
  Card,
  Chip,
  Dot,
  Text,
  call,
  useMessage,
  useSession,
} from '@acpira/plugin-ui';
import { MathText, stripLatexToAccessibleText } from './shared/math_text';
import { extractSessionContext } from './shared/statusbar_launcher';
import {
  BADGE_PILL_STYLE,
  ELEVATED_CARD_STYLE,
  OPEN_WORKBENCH_BTN_STYLE,
  PANEL_H1_STYLE,
  PANEL_STYLE,
  SECTION_HEADING_STYLE,
  SUBTLE_META_STYLE,
  TABULAR_NUMS,
  type ClaimPriority,
  filterChipStyle,
  normalizePriority,
  pluralize,
  priorityChipStyle,
  priorityRowStyle,
} from './shared/panel_style';

interface ClaimItem {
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

const ROW_INTERACTION_CSS = `
.lemmata-claim-row:hover,
.lemmata-claim-row:focus-visible,
.lemmata-open-wb-btn:hover,
.lemmata-open-wb-btn:focus-visible {
  background: var(--hover, var(--bg-2)) !important;
}
.lemmata-claim-row:focus-visible,
.lemmata-open-wb-btn:focus-visible {
  outline: 1.5px solid var(--brand);
  outline-offset: -1.5px;
}
`;

function statusTone(status: string): 'ok' | 'warn' | 'danger' | undefined {
  if (status === 'verified') return 'ok';
  if (status === 'stale') return 'warn';
  if (status === 'refuted') return 'danger';
  return undefined;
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

export default function KnowledgePanel() {
  const session = useSession();
  const lastMsg = useMessage<{ kind?: string }>();
  const { sessionId, cwd: sessionCwd } = extractSessionContext(session);

  const [feed, setFeed] = useState<FeedResponse | null>(null);
  const [proposals, setProposals] = useState<ProposalItem[]>([]);
  const [loading, setLoading] = useState(true);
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

  const loadFeed = useCallback(async () => {
    const seq = ++reqSeq.current;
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
      if (seq === reqSeq.current) setLoading(false);
    }
  }, [sessionId]);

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

  const renderClaimRow = (item: ClaimItem) => {
    const priority = normalizePriority(item.priority);
    const isCore = priority === 'core';
    const isArchived = priority === 'archived';
    const accessibleTitle = stripLatexToAccessibleText(item.title);
    const statusLabel = formatStatusLabel(item.status);
    return (
      <article key={item.id} data-claim-card={item.id} data-priority={priority} data-status={item.status}>
        <button
          type="button"
          className="lemmata-claim-row"
          title={`${statusLabel} · Open in VS Code Knowledge Map`}
          aria-label={`${item.id} (${statusLabel}): ${accessibleTitle} — Open in Knowledge Map`}
          style={priorityRowStyle(priority)}
          onClick={() => void handleOpenKnowledgeMap()}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 5,
              flexWrap: 'wrap',
              minWidth: 0,
            }}
          >
            <span
              aria-hidden="true"
              style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
            >
              <Dot tone={statusTone(item.status)} size={7} />
            </span>
            <span
              style={{
                fontFamily: 'var(--font-mono, ui-monospace, Menlo, monospace)',
                fontSize: 10.5,
                color: 'var(--fg-2)',
                ...TABULAR_NUMS,
              }}
            >
              {item.id}
            </span>
            {isCore && <span style={priorityChipStyle('core')}>Core</span>}
            {isArchived && <span style={priorityChipStyle('archived')}>Archived</span>}
            <span
              style={{
                ...BADGE_PILL_STYLE,
                borderColor:
                  item.status === 'verified'
                    ? 'var(--ok)'
                    : item.is_stale || item.status === 'stale'
                      ? 'var(--warn)'
                      : item.is_refuted || item.status === 'refuted'
                        ? 'var(--danger)'
                        : 'var(--line)',
                color: 'var(--fg-1)',
              }}
            >
              {statusLabel}
            </span>
          </div>
          <div
            style={{
              fontSize: 12.5,
              fontWeight: isCore ? 600 : isArchived ? 400 : 500,
              lineHeight: 1.35,
              color: isArchived ? 'var(--fg-3, var(--fg-2))' : 'var(--fg-1)',
              textDecoration: isArchived ? 'line-through' : 'none',
              textDecorationColor: 'var(--fg-3, var(--fg-2))',
              overflowWrap: 'break-word',
            }}
          >
            <MathText text={item.title} />
          </div>
        </button>
      </article>
    );
  };

  return (
    <main aria-label="Knowledge Research Manager" style={PANEL_STYLE}>
      <style>{ROW_INTERACTION_CSS}</style>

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
          <h1 style={PANEL_H1_STYLE}>Knowledge</h1>
          {counts && (
            <span style={{ ...SUBTLE_META_STYLE, fontSize: 11 }}>
              {pluralize(counts.total, 'claim')} · {pluralize(counts.edges, 'link')}
            </span>
          )}
        </div>
        <Button
          variant="icon"
          title="Refresh knowledge feed"
          aria-label="Refresh knowledge feed"
          style={{ height: 24, width: 24, flex: 'none', color: 'var(--fg-1)' }}
          onClick={() => void loadFeed()}
        >
          ↻
        </Button>
      </header>

      {/* 1-Click Knowledge Map Jump */}
      <button
        type="button"
        className="lemmata-open-wb-btn"
        style={OPEN_WORKBENCH_BTN_STYLE}
        title="Open Knowledge Map in VS Code"
        aria-label="Open Knowledge Map"
        onClick={() => void handleOpenKnowledgeMap()}
      >
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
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
            style={{ flexShrink: 0 }}
          >
            <circle cx="8" cy="3.25" r="2" />
            <circle cx="3.5" cy="12.5" r="2" />
            <circle cx="12.5" cy="12.5" r="2" />
            <path d="M8 5.25V8" />
            <path d="M3.5 10.5V9a1 1 0 0 1 1-1h7a1 1 0 0 1 1 1v1.5" />
          </svg>
          <span>Open Knowledge Map</span>
        </span>
        <span aria-hidden="true" style={{ color: 'var(--fg-2)', fontSize: 12 }}>
          ↗
        </span>
      </button>

      {error && (
        <div role="alert">
          <Card style={{ borderColor: 'var(--danger)', padding: '6px 8px' }}>
            <Text style={{ color: 'var(--fg-1)', fontSize: 12 }}>{error}</Text>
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
                  padding: '6px 8px',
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
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                    <span
                      aria-hidden="true"
                      style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                    >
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
                    {!showProposals &&
                      proposals.length === 1 &&
                      !refreshNotices[proposals[0].proposal_id] && (
                        <>
                          {proposals[0].concurrency_conflict ? (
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
                              onClick={() => void handleApproveProposal(proposals[0].proposal_id)}
                            >
                              {applyingId === proposals[0].proposal_id ? 'Approving…' : 'Approve'}
                            </Button>
                          )}
                          <Button
                            disabled={
                              applyingId === proposals[0].proposal_id ||
                              dismissingId === proposals[0].proposal_id ||
                              refreshingId === proposals[0].proposal_id
                            }
                            style={{ height: 20, padding: '0 6px', fontSize: 10.5 }}
                            onClick={() => void handleDismissProposal(proposals[0].proposal_id)}
                          >
                            {dismissingId === proposals[0].proposal_id ? '…' : 'Dismiss'}
                          </Button>
                        </>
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
                          paddingTop: 7,
                          display: 'flex',
                          flexDirection: 'column',
                          gap: 6,
                          minWidth: 0,
                        }}
                      >
                        <div
                          style={{
                            fontWeight: 500,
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
                              color: 'var(--warn)',
                              padding: '4px 6px',
                              borderRadius: 'var(--r-sm, 4px)',
                              background: 'var(--bg-2)',
                              border: '1px solid var(--warn)',
                              lineHeight: 1.35,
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
                                lineHeight: 1.35,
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
                              lineHeight: 1.4,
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
                              padding: '5px 7px',
                              borderRadius: 'var(--r-sm, 5px)',
                              background: 'var(--bg-2)',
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
                                  paddingTop: rIdx > 0 ? 4 : 0,
                                  borderTop: rIdx > 0 ? '1px solid var(--line)' : 'none',
                                  fontSize: 11,
                                  lineHeight: 1.35,
                                }}
                              >
                                <div
                                  style={{
                                    display: 'flex',
                                    alignItems: 'center',
                                    gap: 5,
                                    minWidth: 0,
                                  }}
                                >
                                  <span style={{ ...BADGE_PILL_STYLE, fontSize: 10 }}>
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
                                    paddingLeft: 2,
                                    overflowWrap: 'break-word',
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
                            <span style={{ ...SUBTLE_META_STYLE, fontSize: 11 }}>
                              {pluralize(affectedCount, 'claim')} affected
                            </span>
                          ) : (
                            <span />
                          )}
                          <div style={{ display: 'flex', alignItems: 'center', gap: 5, flex: 'none' }}>
                            <Button
                              variant={notice ? 'primary' : undefined}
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
                                  disabled={busy}
                                  style={{ height: 24, padding: '0 9px', fontSize: 11 }}
                                  onClick={() => void handleRefreshProposal(p.proposal_id)}
                                >
                                  {refreshingId === p.proposal_id ? 'Refreshing…' : 'Refresh'}
                                </Button>
                              ) : (
                                <Button
                                  variant="primary"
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
              </Card>
            </div>
          )}

          {staleClaims.length > 0 && (
            <div data-attention-stale="true">
              <Card
                style={{
                  ...ELEVATED_CARD_STYLE,
                  borderColor: 'var(--warn)',
                  padding: '6px 8px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 5,
                }}
              >
                <button
                  type="button"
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
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                    <span
                      aria-hidden="true"
                      style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                    >
                      <Dot tone="warn" size={7} />
                    </span>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {pluralize(staleClaims.length, 'stale claim')} to re-verify
                    </span>
                  </span>
                  <span aria-hidden="true" style={{ fontSize: 10.5, color: 'var(--fg-2)' }}>
                    {showStaleList ? '▾' : '▸'}
                  </span>
                </button>
                {showStaleList && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {staleClaims.map((sc) => (
                      <button
                        key={sc.id}
                        type="button"
                        aria-label={`${sc.id}: ${stripLatexToAccessibleText(sc.title)} — Open in Knowledge Map`}
                        onClick={() => void handleOpenKnowledgeMap()}
                        style={{
                          border: 0,
                          borderTop: '1px solid var(--line)',
                          background: 'transparent',
                          padding: '5px 0 0 0',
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
                            fontFamily: 'var(--font-mono, ui-monospace, Menlo, monospace)',
                            fontSize: 10.5,
                            color: 'var(--fg-2)',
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
                style={{
                  ...ELEVATED_CARD_STYLE,
                  borderColor: 'var(--danger)',
                  padding: '6px 8px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 5,
                }}
              >
                <button
                  type="button"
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
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                    <span
                      aria-hidden="true"
                      style={{ display: 'inline-flex', alignItems: 'center', flex: 'none' }}
                    >
                      <Dot tone="danger" size={7} />
                    </span>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {pluralize(refutedClaims.length, 'refuted claim')}
                    </span>
                  </span>
                  <span aria-hidden="true" style={{ fontSize: 10.5, color: 'var(--fg-2)' }}>
                    {showRefutedList ? '▾' : '▸'}
                  </span>
                </button>
                {showRefutedList && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {refutedClaims.map((rc) => (
                      <button
                        key={rc.id}
                        type="button"
                        aria-label={`${rc.id}: ${stripLatexToAccessibleText(rc.title)} — Open in Knowledge Map`}
                        onClick={() => void handleOpenKnowledgeMap()}
                        style={{
                          border: 0,
                          borderTop: '1px solid var(--line)',
                          background: 'transparent',
                          padding: '5px 0 0 0',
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
                            fontFamily: 'var(--font-mono, ui-monospace, Menlo, monospace)',
                            fontSize: 10.5,
                            color: 'var(--fg-2)',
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

      {/* Compact Clickable Claim List */}
      {loading ? (
        <Text style={{ color: 'var(--fg-2)', fontSize: 12 }}>Reading physics knowledge base…</Text>
      ) : !feed || (activeGroups.length === 0 && archivedItems.length === 0) ? (
        <Card style={{ display: 'flex', flexDirection: 'column', gap: 5, padding: '8px 10px' }}>
          <Text style={{ fontWeight: 500, color: 'var(--fg-1)', fontSize: 12.5 }}>
            No claims recorded yet
          </Text>
          <Text style={{ color: 'var(--fg-2)', fontSize: 11.5, lineHeight: 1.45 }}>
            Verified derivations and numerical findings appear here automatically. Open Knowledge
            Map in VS Code to inspect full statements, figures, and causal links.
          </Text>
        </Card>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 9 }}>
          {activeGroups.map((group) => (
            <section
              key={group.label}
              aria-label={group.label}
              style={{ display: 'flex', flexDirection: 'column', gap: 5 }}
            >
              {showGroupHeadings && (
                <h2 style={{ ...SECTION_HEADING_STYLE, ...TABULAR_NUMS }}>
                  {group.label} · {group.count}
                </h2>
              )}
              {group.items.map(renderClaimRow)}
            </section>
          ))}

          {archivedItems.length > 0 && (
            <section aria-label="Archived Claims" style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              <button
                type="button"
                aria-expanded={showArchived}
                onClick={() => setShowArchived((v) => !v)}
                style={{
                  alignSelf: 'flex-start',
                  border: 0,
                  background: 'transparent',
                  padding: '2px 2px',
                  font: 'inherit',
                  fontSize: 11,
                  color: 'var(--fg-2)',
                  cursor: 'pointer',
                  ...TABULAR_NUMS,
                }}
              >
                {showArchived ? 'Hide' : 'Show'} archived ({archivedItems.length})
              </button>
              {showArchived && archivedItems.map(renderClaimRow)}
            </section>
          )}
        </div>
      )}
    </main>
  );
}
