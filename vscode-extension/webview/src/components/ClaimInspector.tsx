import { useMemo } from 'react';

import {
  basenameOf,
  formatEdgeKind,
  formatInspectorPriorityLabel,
  formatNumber,
  humanizeClaimKind,
  humanizePhysicsKey,
  normalizeClaimPriority,
  sanitizeDisplayText,
} from '../physicsFormat';
import type { GraphEdge, GraphNode, ProposalItem, WorkbenchTransport } from '../types';
import { orientEdgeForFlow } from './elkLayout';
import { MathText, stripLatexToAccessibleText } from './MathText';

interface ClaimInspectorProps {
  node: GraphNode;
  allNodes: GraphNode[];
  edges: GraphEdge[];
  proposals: ProposalItem[];
  transport: WorkbenchTransport;
  onSelectNode: (nodeId: string) => void;
  onClose: () => void;
  onOpenProposals: () => void;
}

interface RegimeEntry {
  label: string;
  value: string;
}

function buildRegimeEntries(node: GraphNode): RegimeEntry[] {
  const entries: RegimeEntry[] = [];
  if (node.regime && Object.keys(node.regime).length > 0) {
    for (const [k, v] of Object.entries(node.regime)) {
      const label = humanizePhysicsKey(k);
      const value =
        Array.isArray(v) && v.length === 2
          ? `${formatNumber(v[0])} – ${formatNumber(v[1])}`
          : formatNumber(v);
      entries.push({ label, value });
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

function statusLabel(status: string): string {
  const clean = (status || 'proposed').toLowerCase();
  return clean.charAt(0).toUpperCase() + clean.slice(1);
}

function downstreamRoleLabel(kind: string, isBackwardDep: boolean): string {
  if (!isBackwardDep) return formatEdgeKind(kind);
  switch (kind) {
    case 'depends_on':
      return 'depends on this';
    case 'assumes':
      return 'assumes this';
    case 'derived_from':
      return 'derived from this';
    case 'supersedes':
      return 'supersedes this';
    case 'valid_in':
      return 'valid in this';
    case 'cites':
      return 'cites this';
    default:
      return formatEdgeKind(kind);
  }
}

export function ClaimInspector({
  node,
  allNodes,
  edges,
  proposals,
  transport,
  onSelectNode,
  onClose,
  onOpenProposals,
}: ClaimInspectorProps) {
  const nodeById = useMemo(() => new Map(allNodes.map((n) => [n.id, n])), [allNodes]);

  const { upstream, downstream } = useMemo(() => {
    const up: Array<{ edge: GraphEdge; neighbor: GraphNode; roleLabel: string }> = [];
    const down: Array<{ edge: GraphEdge; neighbor: GraphNode; roleLabel: string }> = [];
    for (const e of edges) {
      const { flowSource, flowTarget, reversed } = orientEdgeForFlow(e);
      if (flowTarget === node.id) {
        const src = nodeById.get(flowSource);
        if (src) {
          up.push({ edge: e, neighbor: src, roleLabel: formatEdgeKind(e.kind) });
        }
      } else if (flowSource === node.id) {
        const dst = nodeById.get(flowTarget);
        if (dst) {
          down.push({ edge: e, neighbor: dst, roleLabel: downstreamRoleLabel(e.kind, reversed) });
        }
      }
    }
    return { upstream: up, downstream: down };
  }, [edges, node.id, nodeById]);

  const figures = useMemo(() => {
    const seen = new Set<string>();
    const items: Array<{ path: string; name: string; src: string }> = [];

    for (const fp of node.figure_previews ?? []) {
      if (!fp.path || seen.has(fp.path)) continue;
      const src = transport.resolveImageUrl(fp.path, fp.full_url, fp.data_uri);
      if (!src) continue;
      seen.add(fp.path);
      items.push({ path: fp.path, name: fp.name || basenameOf(fp.path), src });
    }

    for (const art of node.artifacts ?? []) {
      if (art.kind !== 'plot' || !art.target || seen.has(art.target)) continue;
      const src = transport.resolveImageUrl(art.target, art.full_url, art.thumbnail_data_uri);
      if (!src) continue;
      seen.add(art.target);
      items.push({ path: art.target, name: basenameOf(art.target), src });
    }

    if (items.length === 0 && node.plot_thumbnail) {
      items.push({ path: '', name: 'Attached plot', src: node.plot_thumbnail });
    }
    return items;
  }, [node, transport]);

  const nonPlotArtifacts = useMemo(() => {
    const seen = new Set<string>();
    return (node.artifacts ?? []).filter((art) => {
      if (art.kind === 'plot') return false;
      const key = `${art.kind}:${art.target}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [node.artifacts]);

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

  const claimSourcePath = `knowledge/claims/${node.id}.md`;
  const priority = normalizeClaimPriority(node.priority);
  const priorityLabel = formatInspectorPriorityLabel(priority, node.spine_order);
  const priorityRationale = (node.priority_rationale ?? '').trim();

  return (
    <aside
      className="wb-inspector"
      aria-label="Claim Inspector"
      data-testid="claim-inspector"
    >
      <div className="wb-inspector-head">
        <div className="wb-inspector-badges">
          <span className={`wb-status-pill wb-status-${node.status}`}>
            <span className={`wb-dot wb-dot-${node.status}`} aria-hidden="true" />
            {statusLabel(node.status)}
          </span>
          <span className={`wb-prio-pill wb-prio-${priority} wb-num`}>
            {priorityLabel}
          </span>
        </div>
        <button
          type="button"
          className="wb-icon-btn"
          aria-label="Close inspector"
          onClick={onClose}
        >
          ✕
        </button>
      </div>

      <div className="wb-inspector-body">
        <div className="wb-inspector-title-block">
          <div className="wb-inspector-eyebrow">
            <span>{node.cluster || node.topic || 'General'}</span>
            <span aria-hidden="true">·</span>
            <span>{humanizeClaimKind(node.kind)}</span>
          </div>
          <h2 className="wb-inspector-title">
            <MathText text={node.title} />
          </h2>
        </div>

        {priorityRationale && (
          <div className={`wb-priority-rationale wb-prio-rationale-${priority}`}>
            <span className="wb-priority-rationale-label">{priorityLabel} rationale</span>
            <p className="wb-priority-rationale-text">
              <MathText text={priorityRationale} />
            </p>
          </div>
        )}

        <div className="wb-inspector-actions">
          <button
            type="button"
            className="wb-btn wb-btn-subtle"
            onClick={() => void transport.openFile(claimSourcePath)}
          >
            Open file
          </button>
          {matchingProposals.length > 0 && (
            <button
              type="button"
              className="wb-btn wb-btn-accent"
              onClick={onOpenProposals}
            >
              Review PR ({matchingProposals.length})
            </button>
          )}
        </div>

        {/* Full Scientific Statement */}
        {node.statement && (
          <section className="wb-section" aria-label="Scientific statement">
            <h3 className="wb-section-title">Statement</h3>
            <div className="wb-statement">
              {node.statement
                .split(/\n{2,}/)
                .map((para) => para.trim())
                .filter(Boolean)
                .map((para, idx) => (
                  <p key={idx} className="wb-statement-para">
                    <MathText text={para} />
                  </p>
                ))}
            </div>
          </section>
        )}

        {/* Full-DPI Figures */}
        {figures.length > 0 && (
          <section className="wb-section" aria-label="Attached figures">
            <h3 className="wb-section-title">Figures</h3>
            <div className="wb-figure-stack">
              {figures.map((fig, idx) => (
                <figure key={`${fig.path}-${idx}`} className="wb-figure-card">
                  <div className="wb-figure-frame">
                    <div className="wb-figure-mat">
                      <img
                        src={fig.src}
                        alt={fig.name}
                        className="wb-figure-img"
                        loading="eager"
                      />
                    </div>
                  </div>
                  <figcaption className="wb-figure-cap">
                    <span className="wb-truncate">{fig.name}</span>
                    {fig.path && (
                      <button
                        type="button"
                        className="wb-link-btn"
                        onClick={() => void transport.openFile(fig.path)}
                      >
                        Open split
                      </button>
                    )}
                  </figcaption>
                </figure>
              ))}
            </div>
          </section>
        )}

        {/* Parameter Regime Table */}
        {regimeEntries.length > 0 && (
          <section className="wb-section" aria-label="Parameter regime">
            <h3 className="wb-section-title">Parameter Regime</h3>
            <dl className="wb-regime-table">
              {regimeEntries.map((entry, idx) => (
                <div key={`${entry.label}-${idx}`} className="wb-regime-row">
                  <dt className="wb-regime-key">
                    <MathText text={entry.label} inlineOnly />
                  </dt>
                  <dd className="wb-regime-val wb-num">
                    <MathText text={entry.value} inlineOnly />
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        )}

        {/* Causal Neighbors */}
        {(upstream.length > 0 || downstream.length > 0) && (
          <section className="wb-section" aria-label="Causal links">
            <h3 className="wb-section-title">Causal Neighborhood</h3>
            {upstream.length > 0 && (
              <div className="wb-neighbor-group">
                <div className="wb-neighbor-subhead">
                  Upstream · Prerequisites &amp; Evidence ({upstream.length})
                </div>
                <div className="wb-neighbor-list">
                  {upstream.map(({ edge, neighbor, roleLabel }) => (
                    <button
                      key={edge.id}
                      type="button"
                      className="wb-neighbor-btn"
                      aria-label={`${stripLatexToAccessibleText(neighbor.title)} (${roleLabel})`}
                      onClick={() => onSelectNode(neighbor.id)}
                    >
                      <span
                        className={`wb-dot wb-dot-${neighbor.status}`}
                        aria-hidden="true"
                      />
                      <span className="wb-neighbor-title">
                        <MathText text={neighbor.title} inlineOnly />
                      </span>
                      <span className="wb-edge-tag">{roleLabel}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {downstream.length > 0 && (
              <div className="wb-neighbor-group">
                <div className="wb-neighbor-subhead">
                  Downstream · Dependents ({downstream.length})
                </div>
                <div className="wb-neighbor-list">
                  {downstream.map(({ edge, neighbor, roleLabel }) => (
                    <button
                      key={edge.id}
                      type="button"
                      className="wb-neighbor-btn"
                      aria-label={`${stripLatexToAccessibleText(neighbor.title)} (${roleLabel})`}
                      onClick={() => onSelectNode(neighbor.id)}
                    >
                      <span
                        className={`wb-dot wb-dot-${neighbor.status}`}
                        aria-hidden="true"
                      />
                      <span className="wb-neighbor-title">
                        <MathText text={neighbor.title} inlineOnly />
                      </span>
                      <span className="wb-edge-tag">{roleLabel}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </section>
        )}

        {/* Attached Code / HDF5 / Papers */}
        {nonPlotArtifacts.length > 0 && (
          <section className="wb-section" aria-label="Artifacts">
            <h3 className="wb-section-title">Artifacts</h3>
            <div className="wb-artifact-list">
              {nonPlotArtifacts.map((art, idx) => {
                const isHdf5 = art.kind === 'hdf5';
                const isFile = art.kind === 'file';
                const isPaper = art.kind === 'paper';
                const isRun = art.kind === 'run';
                const displayLabel = isRun
                  ? 'Linked simulation run'
                  : isHdf5
                    ? `H5Web · ${basenameOf(art.target)}`
                    : isFile
                      ? basenameOf(art.target) + (art.line_start ? `:${art.line_start}` : '')
                      : sanitizeDisplayText(art.label);

                if (isPaper && art.target.startsWith('http')) {
                  return (
                    <a
                      key={idx}
                      href={art.target}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="wb-artifact-chip"
                    >
                      <span className="wb-artifact-kind">Paper</span>
                      <span className="wb-truncate">{displayLabel}</span>
                    </a>
                  );
                }

                if (isFile || isHdf5) {
                  return (
                    <button
                      key={idx}
                      type="button"
                      className="wb-artifact-chip"
                      onClick={() =>
                        void transport.openFile(art.target, art.line_start ?? undefined)
                      }
                    >
                      <span className="wb-artifact-kind">
                        {isHdf5 ? 'HDF5' : 'Source'}
                      </span>
                      <span className="wb-truncate">{displayLabel}</span>
                    </button>
                  );
                }

                return (
                  <span key={idx} className="wb-artifact-chip wb-artifact-static">
                    <span className="wb-artifact-kind">{art.kind}</span>
                    <span className="wb-truncate">{displayLabel}</span>
                  </span>
                );
              })}
            </div>
          </section>
        )}
      </div>
    </aside>
  );
}
