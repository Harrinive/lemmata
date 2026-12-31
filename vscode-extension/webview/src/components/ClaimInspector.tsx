import { memo, useMemo, type CSSProperties } from 'react';

import { resolveFigureCaption } from '../figureCaption';
import {
  basenameOf,
  canAcceptClaim,
  canCrosscheckClaim,
  effectiveStatusOf,
  formatClaimKindLabel,
  formatClaimPriorityLabel,
  formatDriftCause,
  formatDriftCausePredicate,
  formatEdgeKind,
  formatNodeStatusLabel,
  formatNumber,
  formatSourcePathLine,
  formatSourceRoleLabel,
  formatSourceTooltip,
  humanizePhysicsKey,
  isDirectStale,
  isIndirectWaiting,
  isSoftReferenceEdgeKind,
  isSoftStale,
  normalizeClaimKind,
  normalizeClaimPriority,
  openSourceArtifact,
  resolveClaimCrosscheck,
  sanitizeDisplayText,
  selectPrimarySourceArtifact,
  selectSourceArtifacts,
} from '../physicsFormat';
import type {
  ArtifactChip,
  ComputeSubTab,
  DriftCause,
  GraphEdge,
  GraphNode,
  ProposalItem,
  WorkActivityItem,
  WorkbenchTransport,
} from '../types';
import { orientEdgeForFlow } from './elkLayout';
import { MathText, normalizeProseEscapes, stripLatexToAccessibleText } from './MathText';

interface ClaimInspectorProps {
  node: GraphNode;
  coreOrder?: number | null;
  state?: 'entering' | 'open' | 'closing';
  style?: CSSProperties;
  allNodes: GraphNode[];
  edges: GraphEdge[];
  proposals: ProposalItem[];
  activeWork?: WorkActivityItem[];
  transport: WorkbenchTransport;
  onSelectNode: (nodeId: string) => void;
  onClose: () => void;
  onOpenProposals: (proposalId?: string) => void;
  onQuoteClaim: (node: GraphNode) => void;
  onAcceptClaim?: (node: GraphNode) => void;
  acceptingClaim?: boolean;
  onCrosscheckClaim: (node: GraphNode) => void;
  onReviseClaim?: (node: GraphNode) => void;
  onFocusAcpiraSession?: (sessionId: string) => void;
  onOpenComputeView?: (studyId?: string | null, subTab?: ComputeSubTab) => void;
  onUnlinkActivity?: (activityId: string, claimId: string) => void;
  onZoomFigure?: (fig: {
    title: string;
    name: string;
    path: string;
    src: string;
    caption?: string;
    node?: GraphNode;
  }) => void;
}

interface RegimeEntry {
  label: string;
  value: string;
}

export function ArchiveBoxIcon() {
  return (
    <svg
      className="wb-archive-icon"
      width="10"
      height="10"
      viewBox="0 0 12 12"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="1.2" y="1.8" width="9.6" height="2.4" rx="0.7" />
      <path d="M2.2 4.2v5.3c0 .4.3.7.7.7h6.2c.4 0 .7-.3.7-.7V4.2" />
      <path d="M4.7 6.8h2.6" />
    </svg>
  );
}

function buildRegimeEntries(node: GraphNode): RegimeEntry[] {
  const entries: RegimeEntry[] = [];
  if (node.regime && Object.keys(node.regime).length > 0) {
    for (const [k, v] of Object.entries(node.regime)) {
      const label = node.regime_labels?.[k] ?? humanizePhysicsKey(k);
      entries.push({ label, value: formatNumber(v) });
    }
    return entries;
  }

  for (const chip of node.regime_chips ?? []) {
    const match = /^([^:=]+)\s*([:=])\s*(.+)$/.exec(chip.trim());
    if (match) {
      entries.push({
        label: humanizePhysicsKey(match[1].trim()),
        value: match[3].trim(),
      });
    } else if (chip.trim()) {
      entries.push({ label: 'Regime', value: sanitizeDisplayText(chip) });
    }
  }
  return entries;
}

function formatNeighborRelation(edge: GraphEdge): {
  subjectId: string;
  verb: string;
  objectId: string;
} {
  if (isSoftReferenceEdgeKind(edge.kind)) {
    return { subjectId: edge.source, verb: 'references', objectId: edge.target };
  }
  switch (edge.kind) {
    case 'depends_on':
      return { subjectId: edge.source, verb: 'depends on', objectId: edge.target };
    case 'assumes':
      return { subjectId: edge.source, verb: 'assumes', objectId: edge.target };
    case 'derived_from':
      return { subjectId: edge.target, verb: 'yields', objectId: edge.source };
    case 'valid_in':
      return { subjectId: edge.source, verb: 'is valid in', objectId: edge.target };
    case 'supports':
      return { subjectId: edge.source, verb: 'supports', objectId: edge.target };
    case 'refutes':
      return { subjectId: edge.source, verb: 'refutes', objectId: edge.target };
    case 'supersedes':
      return { subjectId: edge.source, verb: 'supersedes', objectId: edge.target };
    default:
      return { subjectId: edge.source, verb: formatEdgeKind(edge.kind), objectId: edge.target };
  }
}

function normalizeComparisonText(text: string): string {
  return text.replace(/\s+/g, ' ').trim().toLowerCase();
}

function cleanActivityTitle(
  rawTitle: string | undefined,
  roleLabel: string,
  claimTitle: string,
  claimId: string,
): string {
  const trimmed = (rawTitle ?? '').trim();
  if (!trimmed) return '';
  const escapedRole = roleLabel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const stripped = trimmed
    .replace(new RegExp(`^${escapedRole}\\s*[:—–-]\\s*`, 'i'), '')
    .trim();
  if (!stripped) return '';
  const norm = normalizeComparisonText(stripped);
  if (
    norm === normalizeComparisonText(claimTitle) ||
    norm === normalizeComparisonText(claimId)
  ) {
    return '';
  }
  return stripped;
}

export interface StatementListItem {
  text: string;
  children?: StatementListBlock[];
}

export interface StatementListBlock {
  kind: 'ul' | 'ol';
  items: StatementListItem[];
}

export interface StatementHeadingBlock {
  kind: 'heading';
  level: 1 | 2 | 3 | 4 | 5 | 6;
  text: string;
}

export type StatementBlock =
  | { kind: 'paragraph'; text: string }
  | StatementHeadingBlock
  | StatementListBlock;

const HEADING_LINE_RE = /^[ \t]{0,3}(#{1,6})[ \t]+(.*)$/;
const BULLET_LINE_RE = /^([ \t]*)[-*•]\s+(.+)$/;
const ORDERED_LINE_RE = /^([ \t]*)\d+[.)]\s+(.+)$/;

function indentWidth(ws: string): number {
  let w = 0;
  for (const ch of ws) w += ch === '\t' ? 2 : 1;
  return w;
}

export function parseStatementBlocks(rawStatement: string): StatementBlock[] {
  const normalized = normalizeProseEscapes(rawStatement);
  const blocks: StatementBlock[] = [];
  let paraLines: string[] = [];
  const listStack: Array<{ indent: number; block: StatementListBlock }> = [];
  let inFence = false;
  let inDisplayMath = false;

  const flushPara = () => {
    if (paraLines.length > 0) {
      blocks.push({ kind: 'paragraph', text: paraLines.join('\n') });
      paraLines = [];
    }
  };
  const flushLists = () => {
    listStack.length = 0;
  };

  const pushListItem = (kind: 'ul' | 'ol', indent: number, text: string) => {
    flushPara();
    while (listStack.length > 0 && indent < listStack[listStack.length - 1].indent) {
      listStack.pop();
    }
    const top = listStack[listStack.length - 1];
    if (!top) {
      const block: StatementListBlock = { kind, items: [{ text }] };
      blocks.push(block);
      listStack.push({ indent, block });
      return;
    }
    if (indent > top.indent) {
      const parentItem = top.block.items[top.block.items.length - 1];
      const subBlock: StatementListBlock = { kind, items: [{ text }] };
      if (!parentItem.children) parentItem.children = [];
      parentItem.children.push(subBlock);
      listStack.push({ indent, block: subBlock });
      return;
    }
    if (top.block.kind === kind) {
      top.block.items.push({ text });
      return;
    }
    listStack.pop();
    const parentFrame = listStack[listStack.length - 1];
    const newBlock: StatementListBlock = { kind, items: [{ text }] };
    if (!parentFrame) {
      blocks.push(newBlock);
    } else {
      const parentItem = parentFrame.block.items[parentFrame.block.items.length - 1];
      if (!parentItem.children) parentItem.children = [];
      parentItem.children.push(newBlock);
    }
    listStack.push({ indent, block: newBlock });
  };

  for (const rawLine of normalized.split('\n')) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      if (!inFence && !inDisplayMath) {
        flushPara();
        flushLists();
      } else {
        paraLines.push('');
      }
      continue;
    }
    if (trimmed.startsWith('```')) {
      inFence = !inFence;
      flushLists();
      paraLines.push(trimmed);
      continue;
    }
    if (!inFence && trimmed === '$$') {
      inDisplayMath = !inDisplayMath;
      flushLists();
      paraLines.push(trimmed);
      continue;
    }
    if (!inFence && !inDisplayMath) {
      const headingMatch = HEADING_LINE_RE.exec(rawLine);
      if (headingMatch) {
        const headingText = headingMatch[2].replace(/(?:^|[ \t]+)#+[ \t]*$/, '').trim();
        if (headingText) {
          flushPara();
          flushLists();
          blocks.push({
            kind: 'heading',
            level: headingMatch[1].length as 1 | 2 | 3 | 4 | 5 | 6,
            text: headingText,
          });
          continue;
        }
      }
      const ulMatch = BULLET_LINE_RE.exec(rawLine);
      if (ulMatch) {
        pushListItem('ul', indentWidth(ulMatch[1]), ulMatch[2].trim());
        continue;
      }
      const olMatch = ORDERED_LINE_RE.exec(rawLine);
      if (olMatch) {
        pushListItem('ol', indentWidth(olMatch[1]), olMatch[2].trim());
        continue;
      }
      const leadingWs = /^([ \t]*)/.exec(rawLine)?.[1] ?? '';
      const lineIndent = indentWidth(leadingWs);
      if (listStack.length > 0 && lineIndent > listStack[listStack.length - 1].indent) {
        const top = listStack[listStack.length - 1];
        const lastItem = top.block.items[top.block.items.length - 1];
        if (lastItem) {
          lastItem.text = `${lastItem.text} ${trimmed}`;
          continue;
        }
      }
    }
    flushLists();
    paraLines.push(trimmed);
  }
  flushPara();
  flushLists();
  return blocks;
}

export function renderStatementList(
  block: StatementListBlock,
  key: number | string,
  nested = false,
  htmlOnly = true,
) {
  const Tag = block.kind;
  const cls = nested ? 'wb-statement-list wb-statement-sublist' : 'wb-statement-list';
  return (
    <Tag key={key} className={cls}>
      {block.items.map((item, itemIdx) => (
        <li key={itemIdx}>
          <MathText text={item.text} htmlOnly={htmlOnly} />
          {item.children?.map((child, childIdx) =>
            renderStatementList(child, `${key}-${itemIdx}-${childIdx}`, true, htmlOnly),
          )}
        </li>
      ))}
    </Tag>
  );
}

/**
 * Render parsed claim statement blocks (paragraphs, nested lists, and ATX headings).
 * Headings inside Notes (`<h3>Notes</h3>`) are monotonically mapped into `<h4>`–`<h6>`
 * so `axe-core` heading order is always valid regardless of raw `#` depth.
 */
export function renderStatementBlocks(
  blocks: readonly StatementBlock[],
  options?: { htmlOnly?: boolean },
) {
  const htmlOnly = options?.htmlOnly ?? true;
  const headingStack: Array<{ mdLevel: number; htmlLevel: 4 | 5 | 6 }> = [];

  const resolveHeadingHtmlLevel = (mdLevel: number): 4 | 5 | 6 => {
    while (
      headingStack.length > 0 &&
      headingStack[headingStack.length - 1].mdLevel >= mdLevel
    ) {
      headingStack.pop();
    }
    const parent = headingStack[headingStack.length - 1];
    const htmlLevel = (parent ? Math.min(6, parent.htmlLevel + 1) : 4) as 4 | 5 | 6;
    headingStack.push({ mdLevel, htmlLevel });
    return htmlLevel;
  };

  return blocks.map((block, idx) => {
    if (block.kind === 'heading') {
      const htmlLevel = resolveHeadingHtmlLevel(block.level);
      const HeadingTag = (`h${htmlLevel}`) as 'h4' | 'h5' | 'h6';
      const tier = htmlLevel - 3;
      return (
        <HeadingTag
          key={idx}
          className={`wb-statement-heading wb-statement-heading-${tier}`}
        >
          <MathText text={block.text} inlineOnly htmlOnly={htmlOnly} />
        </HeadingTag>
      );
    }
    if (block.kind !== 'paragraph') {
      return renderStatementList(block, idx, false, htmlOnly);
    }
    return (
      <p key={idx} className="wb-statement-para">
        <MathText text={block.text} htmlOnly={htmlOnly} />
      </p>
    );
  });
}

function renderDriftCauseContent(
  cause: DriftCause,
  nodeById?: ReadonlyMap<string, GraphNode>,
  onSelectNode?: (nodeId: string) => void,
) {
  const srcId = (cause.source_id ?? '').trim();
  const predicate = formatDriftCausePredicate(cause);
  if (srcId && predicate) {
    const srcNode = nodeById?.get(srcId);
    return (
      <>
        {srcNode && onSelectNode ? (
          <button
            type="button"
            className="wb-drift-chip wb-num"
            title={stripLatexToAccessibleText(srcNode.title)}
            onClick={() => onSelectNode(srcId)}
          >
            {srcId}
          </button>
        ) : (
          <span className="wb-drift-chip is-static wb-num">{srcId}</span>
        )}{' '}
        {predicate}
      </>
    );
  }
  return formatDriftCause(cause);
}

export interface CrosscheckStripProps {
  node: GraphNode;
  nodeById?: ReadonlyMap<string, GraphNode>;
  activeCrosscheckWork?: WorkActivityItem | null;
  onSelectNode?: (nodeId: string) => void;
  onCrosscheckClaim: (node: GraphNode) => void;
  onReviseClaim?: (node: GraphNode) => void;
  onFocusAcpiraSession?: (sessionId: string) => void;
  onUnlinkActivity?: (activityId: string, claimId: string) => void;
  testId?: string;
}

export function CrosscheckStrip({
  node,
  nodeById,
  activeCrosscheckWork = null,
  onSelectNode,
  onCrosscheckClaim,
  onReviseClaim,
  onFocusAcpiraSession,
  onUnlinkActivity,
  testId = 'inspector-crosscheck',
}: CrosscheckStripProps) {
  if (!canCrosscheckClaim(node)) return null;

  const directStale = isDirectStale(node);
  const softStale = isSoftStale(node);
  const driftCauses = node.staleness?.causes ?? [];
  const crosscheck = resolveClaimCrosscheck(node);
  const handleRevise = onReviseClaim ?? onCrosscheckClaim;

  const causesBlock =
    directStale && driftCauses.length > 0 ? (
      driftCauses.length === 1 ? (
        <p className="wb-crosscheck-cause" title={driftCauses[0].detail || undefined}>
          {renderDriftCauseContent(driftCauses[0], nodeById, onSelectNode)}
        </p>
      ) : (
        <ul className="wb-drift-causes">
          {driftCauses.map((cause, idx) => (
            <li
              key={`${cause.kind}-${(cause.source_id ?? '').trim()}-${idx}`}
              title={cause.detail || undefined}
            >
              {renderDriftCauseContent(cause, nodeById, onSelectNode)}
            </li>
          ))}
        </ul>
      )
    ) : null;

  if (activeCrosscheckWork) {
    return (
      <section
        className="wb-crosscheck-strip is-running"
        aria-label="Cross-check"
        data-testid={testId}
        data-crosscheck-state="running"
        data-staleness-level={directStale ? 'direct' : undefined}
        data-staleness-severity={directStale ? (softStale ? 'soft' : 'hard') : undefined}
      >
        <div className="wb-crosscheck-row">
          <span className="wb-crosscheck-lead">
            <span className="wb-crosscheck-glyph is-running" aria-hidden="true">
              ◌
            </span>
            {directStale ? (
              <>
                <span className={`wb-crosscheck-stale-label ${softStale ? 'is-soft' : 'is-hard'}`}>
                  Stale
                </span>
                <span className="wb-meta-sep" aria-hidden="true">·</span>
                <span className="wb-crosscheck-label">Cross-checking in Acpira…</span>
              </>
            ) : (
              <span className="wb-crosscheck-label">Cross-checking in Acpira…</span>
            )}
          </span>
          <span className="wb-crosscheck-actions">
            {activeCrosscheckWork.session_id && onFocusAcpiraSession && (
              <button
                type="button"
                className="wb-link-btn wb-crosscheck-btn"
                onClick={() => onFocusAcpiraSession(activeCrosscheckWork.session_id!)}
              >
                Open chat
              </button>
            )}
            {onUnlinkActivity && (
              <button
                type="button"
                className="wb-icon-btn wb-live-work-unlink"
                aria-label="Unlink from claim"
                title="Unlink from claim"
                onClick={() => onUnlinkActivity(activeCrosscheckWork.id, node.id)}
              >
                ×
              </button>
            )}
          </span>
        </div>
        {causesBlock}
      </section>
    );
  }

  if (crosscheck?.outcome === 'clean') {
    return (
      <section
        className={`wb-crosscheck-strip is-clean${directStale ? ` is-stale ${softStale ? 'is-soft' : 'is-hard'}` : ''}`}
        aria-label="Cross-check"
        data-testid={testId}
        data-crosscheck-state="clean"
        data-staleness-level={directStale ? 'direct' : undefined}
        data-staleness-severity={directStale ? (softStale ? 'soft' : 'hard') : undefined}
      >
        <div className="wb-crosscheck-row">
          <span className="wb-crosscheck-lead">
            <span className="wb-crosscheck-glyph is-clean" aria-hidden="true">
              ✓
            </span>
            {directStale ? (
              <>
                <span className={`wb-crosscheck-stale-label ${softStale ? 'is-soft' : 'is-hard'}`}>
                  Stale
                </span>
                <span className="wb-meta-sep" aria-hidden="true">·</span>
                <span className="wb-crosscheck-outcome is-clean">cross-check clean</span>
              </>
            ) : (
              <>
                <span className="wb-crosscheck-label">Cross-check</span>
                <span className="wb-meta-sep" aria-hidden="true">·</span>
                <span className="wb-crosscheck-outcome is-clean">clean</span>
              </>
            )}
          </span>
          <button
            type="button"
            className="wb-link-btn wb-crosscheck-btn"
            onClick={() => onCrosscheckClaim(node)}
          >
            Cross-check again
          </button>
        </div>
        {causesBlock}
        {crosscheck.note && (
          <p
            className="wb-crosscheck-note is-one-line wb-truncate"
            title={stripLatexToAccessibleText(crosscheck.note)}
          >
            <MathText text={crosscheck.note} inlineOnly htmlOnly />
          </p>
        )}
      </section>
    );
  }

  if (crosscheck?.outcome === 'discrepancy') {
    return (
      <section
        className="wb-crosscheck-strip is-discrepancy"
        aria-label="Cross-check"
        data-testid={testId}
        data-crosscheck-state="discrepancy"
        data-staleness-level={directStale ? 'direct' : undefined}
        data-staleness-severity={directStale ? (softStale ? 'soft' : 'hard') : undefined}
      >
        <div className="wb-crosscheck-row">
          <span className="wb-crosscheck-lead">
            <span className="wb-crosscheck-glyph is-discrepancy" aria-hidden="true">
              △
            </span>
            {directStale ? (
              <span className={`wb-crosscheck-stale-label ${softStale ? 'is-soft' : 'is-hard'}`}>
                Stale
              </span>
            ) : (
              <span className="wb-crosscheck-label">Cross-check</span>
            )}
            <span className="wb-meta-sep" aria-hidden="true">·</span>
            <span className="wb-crosscheck-outcome is-discrepancy">discrepancy</span>
          </span>
          <button
            type="button"
            className="wb-link-btn wb-crosscheck-btn"
            onClick={() => handleRevise(node)}
          >
            Revise claim in Acpira
          </button>
        </div>
        {causesBlock}
        {crosscheck.note && (
          <div className="wb-crosscheck-note is-prose">
            <MathText text={crosscheck.note} htmlOnly />
          </div>
        )}
      </section>
    );
  }

  if (directStale) {
    return (
      <section
        className={`wb-crosscheck-strip is-stale ${softStale ? 'is-soft' : 'is-hard'}`}
        aria-label="Cross-check"
        data-testid={testId}
        data-crosscheck-state="stale"
        data-staleness-level="direct"
        data-staleness-severity={softStale ? 'soft' : 'hard'}
      >
        <div className="wb-crosscheck-row">
          <span className="wb-crosscheck-lead">
            <span
              className={`wb-dot wb-dot-stale${softStale ? ' wb-dot-stale-soft' : ''}`}
              aria-hidden="true"
            />
            <span className={`wb-crosscheck-stale-label ${softStale ? 'is-soft' : 'is-hard'}`}>
              Stale
            </span>
            <span className="wb-meta-sep" aria-hidden="true">·</span>
            <span className="wb-crosscheck-outcome is-stale">
              {softStale ? 'upstream changed' : 'needs cross-check'}
            </span>
          </span>
          <button
            type="button"
            className="wb-link-btn wb-crosscheck-btn"
            onClick={() => onCrosscheckClaim(node)}
          >
            Cross-check again
          </button>
        </div>
        {causesBlock}
      </section>
    );
  }

  return (
    <section
      className="wb-crosscheck-strip is-not-run"
      aria-label="Cross-check"
      data-testid={testId}
      data-crosscheck-state="not-run"
    >
      <div className="wb-crosscheck-row">
        <span className="wb-crosscheck-lead">
          <span className="wb-crosscheck-label">Cross-check</span>
          <span className="wb-meta-sep" aria-hidden="true">·</span>
          <span className="wb-crosscheck-outcome is-not-run">not run</span>
        </span>
        <button
          type="button"
          className="wb-link-btn wb-crosscheck-btn"
          onClick={() => onCrosscheckClaim(node)}
        >
          Cross-check in Acpira
        </button>
      </div>
    </section>
  );
}

export const ClaimInspector = memo(function ClaimInspector({
  node,
  coreOrder = null,
  state = 'open',
  style,
  allNodes,
  edges,
  proposals,
  activeWork = [],
  transport,
  onSelectNode,
  onClose,
  onOpenProposals,
  onQuoteClaim,
  onAcceptClaim,
  acceptingClaim = false,
  onCrosscheckClaim,
  onReviseClaim,
  onFocusAcpiraSession,
  onOpenComputeView,
  onUnlinkActivity,
  onZoomFigure,
}: ClaimInspectorProps) {
  const nodeById = useMemo(() => new Map(allNodes.map((n) => [n.id, n])), [allNodes]);

  const { upstream, downstream, softRefs } = useMemo(() => {
    type NeighborItem = {
      edge: GraphEdge;
      neighbor: GraphNode;
      relation: { subjectId: string; verb: string; objectId: string };
    };
    const up: NeighborItem[] = [];
    const down: NeighborItem[] = [];
    const soft: NeighborItem[] = [];
    for (const e of edges) {
      if (isSoftReferenceEdgeKind(e.kind)) {
        const otherId = e.source === node.id ? e.target : e.target === node.id ? e.source : null;
        if (otherId) {
          const neighbor = nodeById.get(otherId);
          if (neighbor) {
            soft.push({ edge: e, neighbor, relation: formatNeighborRelation(e) });
          }
        }
        continue;
      }
      const { flowSource, flowTarget } = orientEdgeForFlow(e);
      if (flowTarget === node.id) {
        const src = nodeById.get(flowSource);
        if (src) {
          up.push({ edge: e, neighbor: src, relation: formatNeighborRelation(e) });
        }
      } else if (flowSource === node.id) {
        const dst = nodeById.get(flowTarget);
        if (dst) {
          down.push({ edge: e, neighbor: dst, relation: formatNeighborRelation(e) });
        }
      }
    }
    return { upstream: up, downstream: down, softRefs: soft };
  }, [edges, node.id, nodeById]);

  const figures = useMemo(() => {
    const seen = new Set<string>();
    const items: Array<{
      path: string;
      name: string;
      caption?: string;
      src: string;
      width?: number | null;
      height?: number | null;
    }> = [];

    for (const fp of node.figure_previews ?? []) {
      const key = fp.path || fp.full_url || fp.preview_url || fp.data_uri || '';
      if (!key || seen.has(key)) continue;
      const src = transport.resolveImageUrl(
        fp.path || null,
        fp.full_url ?? fp.preview_url ?? null,
        fp.data_uri ?? null,
      );
      if (!src) continue;
      seen.add(key);
      const name = fp.name || (fp.path ? basenameOf(fp.path) : 'Attached plot');
      items.push({
        path: fp.path || '',
        name,
        caption: resolveFigureCaption(fp.caption, name, fp.path),
        src,
        width: fp.width,
        height: fp.height,
      });
    }

    for (const art of node.artifacts ?? []) {
      if (art.kind !== 'plot' || !art.target || seen.has(art.target)) continue;
      const src = transport.resolveImageUrl(art.target, art.full_url, art.thumbnail_data_uri);
      if (!src) continue;
      seen.add(art.target);
      const name = basenameOf(art.target);
      items.push({
        path: art.target,
        name,
        caption: resolveFigureCaption(art.human_label, name, art.target),
        src,
      });
    }

    if (items.length === 0 && node.plot_thumbnail) {
      items.push({ path: '', name: 'Attached plot', src: node.plot_thumbnail });
    }
    return items;
  }, [node, transport]);

  const primarySource = useMemo(
    () => selectPrimarySourceArtifact(node.artifacts ?? []),
    [node.artifacts],
  );

  const sources = useMemo(
    () => selectSourceArtifacts(node.artifacts ?? []),
    [node.artifacts],
  );

  const regimeEntries = useMemo(() => buildRegimeEntries(node), [node]);

  const matchingProposals = useMemo(
    () =>
      proposals.filter(
        (p) =>
          (p.affected_nodes ?? []).includes(node.id) ||
          (p.unified_diff ?? '').includes(node.id),
      ),
    [proposals, node.id],
  );

  const priority = normalizeClaimPriority(node.priority);
  const priorityLabel = formatClaimPriorityLabel(priority, coreOrder);
  const archiveReason = priority === 'archived' ? (node.priority_rationale ?? '').trim() : '';
  const claimKind = normalizeClaimKind(node.kind);
  const kindLabel = formatClaimKindLabel(claimKind);
  const effStatus = effectiveStatusOf(node);
  const directStale = isDirectStale(node);
  const softStale = isSoftStale(node);
  const indirectWaiting = isIndirectWaiting(node);
  const statusLabel = formatNodeStatusLabel(node);
  const driftCauses = node.staleness?.causes ?? [];
  const waitingOn = node.staleness?.waiting_on ?? [];
  const canCrosscheck = canCrosscheckClaim(node);
  const canAccept = Boolean(onAcceptClaim) && canAcceptClaim(node);
  const activeCrosscheckWork = useMemo(
    () =>
      activeWork.find((w) => w.kind === 'agent' && w.role === 'verify') ?? null,
    [activeWork],
  );
  const otherActiveWork = useMemo(
    () =>
      canCrosscheck && activeCrosscheckWork
        ? activeWork.filter((w) => w !== activeCrosscheckWork)
        : activeWork,
    [activeWork, canCrosscheck, activeCrosscheckWork],
  );

  const openSource = (art: ArtifactChip) => {
    void openSourceArtifact(transport, art).catch(() => undefined);
  };

  const claimFilePath = (node.file ?? '').trim() || `lemmata/claims/${node.id}.md`;
  const openClaimFile = () => {
    void transport.openFile(claimFilePath).catch(() => undefined);
  };

  const primaryRoleLabel = primarySource
    ? formatSourceRoleLabel(primarySource.role, primarySource.kind)
    : '';
  const primaryActionLabel = primaryRoleLabel
    ? `Open ${primaryRoleLabel === 'HDF5' ? 'HDF5' : primaryRoleLabel.toLowerCase()}`
    : '';

  return (
    <aside
      className="wb-inspector"
      style={style}
      aria-label="Claim Inspector"
      data-testid="claim-inspector"
      data-state={state}
      aria-hidden={state === 'closing' ? true : undefined}
    >
      <div className="wb-inspector-head">
        <div className="wb-inspector-meta-line wb-num">
          <span
            className={`wb-dot wb-dot-${effStatus}${softStale ? ' wb-dot-stale-soft' : ''}`}
            aria-hidden="true"
          />
          <span className="wb-inspector-meta-main">
            <span className="wb-inspector-id" title={node.id}>
              {node.id}
            </span>
            <span className="wb-meta-sep" aria-hidden="true">·</span>
            <span
              className={`wb-inspector-status wb-status-text-${effStatus}${softStale ? ' wb-status-text-stale-soft' : ''}`}
            >
              {statusLabel}
            </span>
            <span className="wb-meta-sep" aria-hidden="true">·</span>
            <span className="wb-inspector-kind">{kindLabel}</span>
          </span>
          {priority === 'core' && (
            <span className="wb-inspector-prio wb-inspector-prio-core" title={priorityLabel}>
              <span className="wb-core-mark" aria-hidden="true" />
              <span>{coreOrder !== null ? `#${coreOrder} Core` : 'Core'}</span>
            </span>
          )}
          {priority === 'archived' && (
            <span className="wb-inspector-prio wb-inspector-prio-archived" title={priorityLabel}>
              <ArchiveBoxIcon />
              <span>Archived</span>
            </span>
          )}
        </div>
        <button
          type="button"
          className="wb-icon-btn wb-inspector-close-btn"
          aria-label="Close inspector"
          title="Close (Esc)"
          onClick={onClose}
        >
          <svg width="13" height="13" viewBox="0 0 14 14" fill="none" aria-hidden="true">
            <path
              d="M3.5 3.5L10.5 10.5M10.5 3.5L3.5 10.5"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
            />
          </svg>
        </button>
      </div>

      <div className="wb-inspector-body">
        <div className="wb-inspector-title-block">
          <div className="wb-inspector-eyebrow">
            <span>{node.cluster || node.topic || 'General'}</span>
          </div>
          <h2 className="wb-inspector-title">
            <MathText text={node.title} htmlOnly />
          </h2>
        </div>

        {archiveReason && (
          <p className="wb-archive-note">
            <span className="wb-archive-note-label">Archived:</span>{' '}
            <MathText text={archiveReason} inlineOnly htmlOnly />
          </p>
        )}

        {directStale && !canCrosscheck && (
          <div
            className={`wb-drift-notice is-direct ${softStale ? 'is-soft' : 'is-hard'}`}
            role="status"
            data-testid="inspector-drift-notice"
            data-staleness-level="direct"
            data-staleness-severity={softStale ? 'soft' : 'hard'}
          >
            <div className="wb-drift-notice-head">
              {softStale ? 'Upstream changed' : 'Invalidated'}
            </div>
            {driftCauses.length > 0 && (
              <ul className="wb-drift-causes">
                {driftCauses.map((cause, idx) => (
                  <li
                    key={`${cause.kind}-${(cause.source_id ?? '').trim()}-${idx}`}
                    title={cause.detail || undefined}
                  >
                    {renderDriftCauseContent(cause, nodeById, onSelectNode)}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {!directStale && indirectWaiting && (
          <div
            className="wb-drift-notice is-indirect"
            role="status"
            data-testid="inspector-drift-notice"
            data-staleness-level="indirect"
          >
            <p className="wb-drift-indirect-text">
              Waiting on{' '}
              {waitingOn.map((wid, idx) => {
                const target = nodeById.get(wid);
                return (
                  <span key={wid}>
                    {idx > 0 && ', '}
                    {target ? (
                      <button
                        type="button"
                        className="wb-drift-chip wb-num"
                        title={stripLatexToAccessibleText(target.title)}
                        onClick={() => onSelectNode(wid)}
                      >
                        {wid}
                      </button>
                    ) : (
                      <span className="wb-drift-chip is-static wb-num">{wid}</span>
                    )}
                  </span>
                );
              })}{' '}
              (accepting {waitingOn.length === 1 ? waitingOn[0] : 'them'} unchanged keeps this
              claim accepted)
            </p>
          </div>
        )}

        {canCrosscheck && (
          <CrosscheckStrip
            node={node}
            nodeById={nodeById}
            activeCrosscheckWork={activeCrosscheckWork}
            onSelectNode={onSelectNode}
            onCrosscheckClaim={onCrosscheckClaim}
            onReviseClaim={onReviseClaim}
            onFocusAcpiraSession={onFocusAcpiraSession}
            onUnlinkActivity={onUnlinkActivity}
            testId="inspector-crosscheck"
          />
        )}

        {otherActiveWork.length > 0 && (
          <div className="wb-live-work-strip" role="region" aria-label="Active work on this claim">
            {otherActiveWork.map((item) => {
              const isWaiting = item.state === 'waiting_input';
              const stateLabel = isWaiting
                ? 'Waiting on you'
                : item.state === 'queued'
                  ? 'Queued'
                  : 'Running';
              const roleLabel = item.role
                ? item.role.charAt(0).toUpperCase() + item.role.slice(1)
                : item.kind === 'compute'
                  ? 'Compute'
                  : 'Agent';
              const displayTitle = cleanActivityTitle(
                item.title,
                roleLabel,
                node.title,
                node.id,
              );
              const ctaButton =
                item.kind === 'agent' && item.session_id && onFocusAcpiraSession ? (
                  <button
                    type="button"
                    className="wb-link-btn wb-live-work-cta"
                    onClick={() => onFocusAcpiraSession(item.session_id!)}
                  >
                    Open in Acpira
                  </button>
                ) : item.kind === 'compute' && onOpenComputeView ? (
                  <button
                    type="button"
                    className="wb-link-btn wb-live-work-cta"
                    onClick={() => onOpenComputeView(item.study_id)}
                  >
                    View in Compute &amp; Data
                  </button>
                ) : null;
              const unlinkButton =
                (item.kind === 'agent' || item.source === 'slurm') && onUnlinkActivity ? (
                  <button
                    type="button"
                    className="wb-icon-btn wb-live-work-unlink"
                    aria-label="Unlink from claim"
                    title="Unlink from claim"
                    onClick={() => onUnlinkActivity(item.id, node.id)}
                  >
                    ×
                  </button>
                ) : null;

              const prog = item.progress;
              const progHasCounts =
                typeof prog?.current === 'number' &&
                Number.isFinite(prog.current) &&
                typeof prog?.total === 'number' &&
                Number.isFinite(prog.total) &&
                prog.total > 0;
              const progPct =
                typeof prog?.pct === 'number' && Number.isFinite(prog.pct)
                  ? Math.max(0, Math.min(100, prog.pct))
                  : progHasCounts
                    ? Math.max(
                        0,
                        Math.min(100, (100 * (prog!.current as number)) / (prog!.total as number)),
                      )
                    : null;
              const progStage = (prog?.stage ?? '').trim();
              const progMetaParts: string[] = [];
              if (progHasCounts) progMetaParts.push(`${prog!.current}/${prog!.total}`);
              if (progPct !== null) progMetaParts.push(`${Math.round(progPct)}%`);
              if (
                typeof prog?.elapsed_s === 'number' &&
                Number.isFinite(prog.elapsed_s) &&
                prog.elapsed_s >= 0
              ) {
                const secs = Math.round(prog.elapsed_s);
                progMetaParts.push(
                  secs < 60 ? `${secs}s` : `${Math.floor(secs / 60)}m ${secs % 60}s`,
                );
              }
              const progressBlock =
                prog && (progPct !== null || progStage || progMetaParts.length > 0) ? (
                  <div className="wb-claim-progress wb-inspector-progress">
                    <div
                      className="wb-claim-progress-track"
                      role="progressbar"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={progPct !== null ? Math.round(progPct) : undefined}
                    >
                      {progPct !== null ? (
                        <div
                          className={`wb-claim-progress-fill ${isWaiting ? 'is-waiting' : 'is-running'}`}
                          style={{ width: `${Math.max(4, Math.min(100, progPct))}%` }}
                        />
                      ) : (
                        <div className="wb-claim-progress-fill is-running wb-progress-indeterminate" />
                      )}
                    </div>
                    {(progMetaParts.length > 0 || progStage) && (
                      <div className="wb-claim-progress-meta wb-num">
                        {progMetaParts.length > 0 && <span>{progMetaParts.join(' · ')}</span>}
                        {progStage && (
                          <span className="wb-claim-progress-stage wb-truncate" title={progStage}>
                            {progStage}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                ) : null;

              if (!displayTitle) {
                return (
                  <div
                    key={item.id}
                    className={`wb-live-work-row is-compact ${isWaiting ? 'is-waiting' : 'is-running'}`}
                  >
                    <div className="wb-live-work-meta">
                      <span
                        className={`wb-live-ring ${
                          isWaiting ? 'wb-live-ring-waiting' : 'wb-live-ring-running'
                        }`}
                        aria-hidden="true"
                      />
                      <span className="wb-live-work-role">{roleLabel}</span>
                      <span
                        className={`wb-live-work-state ${isWaiting ? 'is-waiting' : 'is-running'}`}
                      >
                        {stateLabel}
                      </span>
                      {item.cluster && <span className="wb-num">· {item.cluster}</span>}
                      {item.job_id && <span className="wb-num">· #{item.job_id}</span>}
                    </div>
                    {progressBlock}
                    {(ctaButton || unlinkButton) && (
                      <div className="wb-live-work-actions">
                        {ctaButton}
                        {unlinkButton}
                      </div>
                    )}
                  </div>
                );
              }

              return (
                <div
                  key={item.id}
                  className={`wb-live-work-row ${isWaiting ? 'is-waiting' : 'is-running'}`}
                >
                  <div className="wb-live-work-head">
                    <span
                      className={`wb-live-ring ${
                        isWaiting ? 'wb-live-ring-waiting' : 'wb-live-ring-running'
                      }`}
                      aria-hidden="true"
                    />
                    <span className="wb-live-work-title-text wb-truncate" title={displayTitle}>
                      {displayTitle}
                    </span>
                    {unlinkButton}
                  </div>
                  {progressBlock}
                  <div className="wb-live-work-foot">
                    <div className="wb-live-work-meta">
                      <span className="wb-live-work-role">{roleLabel}</span>
                      <span
                        className={`wb-live-work-state ${isWaiting ? 'is-waiting' : 'is-running'}`}
                      >
                        {stateLabel}
                      </span>
                      {item.cluster && <span className="wb-num">· {item.cluster}</span>}
                      {item.job_id && <span className="wb-num">· #{item.job_id}</span>}
                    </div>
                    {ctaButton}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        <div className="wb-inspector-actions">
          {(canAccept || matchingProposals.length > 0) && (
            <div className="wb-inspector-actions-primary">
              {canAccept && (
                <button
                  type="button"
                  className="wb-btn wb-btn-accept"
                  data-testid="inspector-accept-btn"
                  disabled={acceptingClaim}
                  title={
                    directStale
                      ? 'Accept this claim without editing — clears staleness and stops downstream cascade'
                      : 'Accept this claim as reviewed'
                  }
                  onClick={() => onAcceptClaim?.(node)}
                >
                  {acceptingClaim ? 'Accepting…' : 'Accept'}
                </button>
              )}
              {matchingProposals.length > 0 && (
                <button
                  type="button"
                  className="wb-btn wb-btn-accent"
                  onClick={() => onOpenProposals(matchingProposals[0]?.proposal_id)}
                >
                  Changes ({matchingProposals.length})
                </button>
              )}
            </div>
          )}
          <div className="wb-inspector-actions-utils">
            {onOpenComputeView && node.linked_study_id && (
              <>
                <button
                  type="button"
                  className="wb-link-btn wb-inspector-util-btn wb-inspector-views-btn"
                  data-testid="inspector-compute-link"
                  title={
                    node.linked_study_title
                      ? `Open ${node.linked_study_title} in Compute & Data`
                      : 'Open linked study in Compute & Data'
                  }
                  onClick={() =>
                    onOpenComputeView(node.linked_study_id, 'overview')
                  }
                >
                  {(node.linked_view_count ?? 0) > 0
                    ? node.linked_view_count === 1
                      ? 'Interactive Plot (1)'
                      : `Interactive Plots (${node.linked_view_count})`
                    : 'Compute & Data'}
                </button>
                <span className="wb-meta-sep" aria-hidden="true">·</span>
              </>
            )}
            {primarySource && (
              <>
                <button
                  type="button"
                  className="wb-link-btn wb-inspector-util-btn"
                  title={formatSourceTooltip(primarySource)}
                  onClick={() => openSource(primarySource)}
                >
                  {primaryActionLabel}
                </button>
                <span className="wb-meta-sep" aria-hidden="true">·</span>
              </>
            )}
            <button
              type="button"
              className="wb-link-btn wb-inspector-util-btn"
              onClick={() => onQuoteClaim(node)}
            >
              Quote in Acpira
            </button>
          </div>
        </div>

        {node.statement && (
          <section className="wb-section" aria-label="Notes">
            <h3 className="wb-section-title">Notes</h3>
            <div className="wb-statement">
              {renderStatementBlocks(parseStatementBlocks(node.statement), { htmlOnly: true })}
            </div>
            <div className="wb-statement-actions">
              <button
                type="button"
                className="wb-link-btn wb-statement-edit-btn"
                title={`Open ${claimFilePath}`}
                aria-label={`Edit claim ${node.id} (${claimFilePath})`}
                onClick={openClaimFile}
              >
                Edit claim
              </button>
            </div>
          </section>
        )}

        {figures.length > 0 && (
          <section className="wb-section" aria-label="Attached figures">
            <h3 className="wb-section-title">Figures</h3>
            <div className="wb-figure-stack">
              {figures.map((fig, idx) => (
                <figure key={`${fig.path}-${idx}`} className="wb-figure-card">
                  <div className="wb-figure-frame">
                    {onZoomFigure ? (
                      <button
                        type="button"
                        className="wb-figure-zoom-trigger"
                        aria-label={`Zoom ${fig.name}`}
                        onClick={() =>
                          onZoomFigure({
                            title: node.title,
                            name: fig.name,
                            path: fig.path,
                            src: fig.src,
                            caption: fig.caption,
                            node,
                          })
                        }
                      >
                        <div className="wb-figure-mat">
                          <img
                            src={fig.src}
                            alt={fig.name}
                            className="wb-figure-img"
                            loading="eager"
                          />
                        </div>
                      </button>
                    ) : (
                      <div className="wb-figure-mat">
                        <img
                          src={fig.src}
                          alt={fig.name}
                          className="wb-figure-img"
                          loading="eager"
                        />
                      </div>
                    )}
                  </div>
                  <figcaption className={`wb-figure-cap${fig.caption ? ' has-caption' : ''}`}>
                    {fig.caption ? (
                      <>
                        <span className="wb-figure-cap-text">
                          <MathText text={fig.caption} inlineOnly />
                        </span>
                        <span className="wb-figure-cap-file wb-truncate" title={fig.name}>
                          {fig.name}
                        </span>
                      </>
                    ) : (
                      <span className="wb-truncate" title={fig.name}>
                        {fig.name}
                      </span>
                    )}
                  </figcaption>
                </figure>
              ))}
            </div>
          </section>
        )}

        {sources.length > 0 && (
          <section className="wb-section" aria-label="Provenance">
            <h3 className="wb-section-title">Provenance</h3>
            <div className="wb-source-list">
              {sources.map((art, idx) => {
                const isHdf5 = art.kind === 'hdf5';
                const isFile = art.kind === 'file';
                const isPaper = art.kind === 'paper';
                const isPinnedViewFile =
                  isFile &&
                  typeof art.path === 'string' &&
                  /(?:^|\/)(?:lemmata|studies)\/views\/[^/]+\.(?:ya?ml|json)$/i.test(art.path);
                const roleLabel = isPinnedViewFile
                  ? 'View'
                  : formatSourceRoleLabel(art.role, art.kind);
                const humanLabel = (art.human_label ?? '').trim()
                  ? sanitizeDisplayText(art.human_label ?? '')
                  : '';
                const pathLine = formatSourcePathLine(art);
                const tooltip = formatSourceTooltip(art);

                const bodyEl = (
                  <span className="wb-source-body">
                    {humanLabel ? (
                      <>
                        <span className="wb-source-label">
                          <MathText text={humanLabel} inlineOnly htmlOnly />
                        </span>
                        <span className="wb-source-loc wb-num">{pathLine}</span>
                      </>
                    ) : (
                      <span className="wb-source-loc wb-source-loc-primary wb-num">
                        {pathLine}
                      </span>
                    )}
                  </span>
                );

                if (isPaper && art.target.startsWith('http')) {
                  return (
                    <a
                      key={idx}
                      href={art.target}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="wb-source-row"
                      title={tooltip}
                    >
                      <span className="wb-source-role">{roleLabel}</span>
                      {bodyEl}
                    </a>
                  );
                }

                if (isPinnedViewFile && onOpenComputeView && node.linked_study_id) {
                  return (
                    <button
                      key={idx}
                      type="button"
                      className="wb-source-row"
                      title="Open interactive plot in Compute & Data"
                      onClick={() => onOpenComputeView(node.linked_study_id, 'overview')}
                    >
                      <span className="wb-source-role">{roleLabel}</span>
                      {bodyEl}
                    </button>
                  );
                }

                if (isFile || isHdf5) {
                  return (
                    <button
                      key={idx}
                      type="button"
                      className="wb-source-row"
                      title={tooltip}
                      onClick={() => openSource(art)}
                    >
                      <span className="wb-source-role">{roleLabel}</span>
                      {bodyEl}
                    </button>
                  );
                }

                return (
                  <div key={idx} className="wb-source-row" title={tooltip}>
                    <span className="wb-source-role">{roleLabel}</span>
                    {bodyEl}
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {regimeEntries.length > 0 && (
          <section className="wb-section" aria-label="Parameter regime">
            <h3 className="wb-section-title">Parameter Regime</h3>
            <dl className="wb-regime-table">
              {regimeEntries.map((entry, idx) => (
                <div key={`${entry.label}-${idx}`} className="wb-regime-row">
                  <dt className="wb-regime-key">
                    <MathText text={entry.label} inlineOnly htmlOnly />
                  </dt>
                  <dd className="wb-regime-val wb-num">
                    <MathText text={entry.value} inlineOnly htmlOnly />
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        )}

        {(upstream.length > 0 || downstream.length > 0 || softRefs.length > 0) && (
          <section className="wb-section" aria-label="Causal links">
            <h3 className="wb-section-title">Connections</h3>
            {(
              [
                {
                  key: 'upstream',
                  heading: `Feeds into ${node.id}`,
                  items: upstream,
                },
                {
                  key: 'downstream',
                  heading: `Follows from ${node.id}`,
                  items: downstream,
                },
                {
                  key: 'soft',
                  heading: 'Related references',
                  items: softRefs,
                },
              ] as const
            ).map(
              (group) =>
                group.items.length > 0 && (
                  <div key={group.key} className="wb-neighbor-group">
                    <div className="wb-neighbor-subhead">
                      {group.heading} ({group.items.length})
                    </div>
                    <div className="wb-neighbor-list">
                      {group.items.map(({ edge, neighbor, relation }) => {
                        const relSentence = `${relation.subjectId} ${relation.verb} ${relation.objectId}`;
                        const edgeNote = (edge.note ?? '').trim();
                        return (
                          <button
                            key={edge.id}
                            type="button"
                            className="wb-neighbor-btn"
                            aria-label={`${relSentence}: ${stripLatexToAccessibleText(neighbor.title)}`}
                            onClick={() => onSelectNode(neighbor.id)}
                          >
                            <span
                              className={`wb-dot wb-dot-${effectiveStatusOf(neighbor)}${isSoftStale(neighbor) ? ' wb-dot-stale-soft' : ''}`}
                              aria-hidden="true"
                            />
                            <span className="wb-neighbor-body">
                              <span className="wb-neighbor-rel" data-testid="neighbor-relation">
                                <span
                                  className={`wb-num ${relation.subjectId === neighbor.id ? 'wb-neighbor-rel-target' : 'wb-neighbor-rel-self'}`}
                                >
                                  {relation.subjectId}
                                </span>
                                {' '}
                                <span className="wb-neighbor-rel-verb">{relation.verb}</span>
                                {' '}
                                <span
                                  className={`wb-num ${relation.objectId === neighbor.id ? 'wb-neighbor-rel-target' : 'wb-neighbor-rel-self'}`}
                                >
                                  {relation.objectId}
                                </span>
                              </span>
                              <span className="wb-neighbor-title">
                                <MathText text={neighbor.title} inlineOnly htmlOnly />
                              </span>
                              {edgeNote && (
                                <span className="wb-neighbor-note">
                                  <MathText text={edgeNote} inlineOnly htmlOnly />
                                </span>
                              )}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ),
            )}
          </section>
        )}
      </div>
    </aside>
  );
});
