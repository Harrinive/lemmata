import {
  formatFlowEdgeKind,
  humanizePhysicsKey,
  humanizeRegimeValue,
  parseProposalChangesFallback,
  sanitizeDisplayText,
} from '../physicsFormat';
import type {
  GraphEdge,
  GraphNode,
  ProposalChangeRow,
  ProposalItem,
  ProposalOperation,
} from '../types';
import { orientEdgeForFlow } from './elkLayout';

export type PreviewNodeAction = 'added' | 'updated' | 'removed' | 'linked';

export interface PreviewAddedEdge {
  id: string;
  rawSource: string;
  rawTarget: string;
  flowSource: string;
  flowTarget: string;
  kind: string;
  labelText: string;
  note: string;
}

export interface ProposalHumanOp {
  verb: 'add' | 'remove' | 'update';
  badge: string;
  headline: string;
  detail?: string;
}

export interface ProposalPreviewOverlay {
  proposalId: string;
  affectedNodeIds: ReadonlySet<string>;
  nodeActionById: ReadonlyMap<string, PreviewNodeAction>;
  removedEdgeIds: ReadonlySet<string>;
  addedEdges: ReadonlyArray<PreviewAddedEdge>;
  humanOperations: ReadonlyArray<ProposalHumanOp>;
}

const ACTION_PRECEDENCE: Record<PreviewNodeAction, number> = {
  linked: 0,
  updated: 1,
  added: 2,
  removed: 3,
};

function asCleanString(value: unknown): string {
  return typeof value === 'string' ? value.trim() : '';
}

function asStringList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.map((item) => asCleanString(item)).filter(Boolean);
}

function summarizeFields(fields: Record<string, unknown> | undefined): string {
  if (!fields) return '';
  const parts: string[] = [];
  for (const [key, value] of Object.entries(fields)) {
    const label = humanizePhysicsKey(key);
    if (key === 'statement' || key === 'append_statement') {
      parts.push(key === 'append_statement' ? 'Append statement' : 'Update statement');
      continue;
    }
    if (Array.isArray(value)) {
      parts.push(`${label} (${value.length})`);
      continue;
    }
    const formatted = sanitizeDisplayText(humanizeRegimeValue(value));
    const clipped = formatted.length > 180 ? `${formatted.slice(0, 179)}…` : formatted;
    parts.push(`${label}: ${clipped}`);
  }
  return parts.slice(0, 3).join(' · ');
}

const UPDATE_NODE_FIELD_KEYS = [
  'title',
  'summary',
  'statement',
  'append_statement',
  'status',
  'priority',
  'priority_rationale',
  'spine_order',
  'kind',
  'regime',
  'add_regime',
  'merge_regime',
  'artifacts',
  'add_artifacts',
  'tags',
  'add_tags',
  'cluster',
  'color',
  'card_template',
  'user_locked',
  'conventions_sha256',
] as const;

function asPlainRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function extractUpdateNodeFields(op: ProposalOperation): Record<string, unknown> | undefined {
  const nested =
    asPlainRecord(op.fields) ??
    asPlainRecord(op.updates) ??
    asPlainRecord(op.changes) ??
    asPlainRecord(op.patch);
  const merged: Record<string, unknown> = nested ? { ...nested } : {};
  for (const key of UPDATE_NODE_FIELD_KEYS) {
    if (key in op && op[key] !== undefined && !(key in merged)) {
      merged[key] = op[key];
    }
  }
  return Object.keys(merged).length > 0 ? merged : undefined;
}

function resolveEdgeSpec(op: ProposalOperation): { source: string; target: string; kind: string } {
  return {
    source: asCleanString(op.source) || asCleanString(op.from),
    target: asCleanString(op.target) || asCleanString(op.to),
    kind: asCleanString(op.kind) || asCleanString(op.edge_kind),
  };
}

function mapChangeRowToHumanOp(row: ProposalChangeRow): ProposalHumanOp {
  const opLow = (row.op || '').trim().toLowerCase();
  const detail = row.field ? `${row.field}: ${row.summary}` : row.summary || undefined;
  if (opLow === 'add' || opLow === 'link') {
    return {
      verb: 'add',
      badge: opLow === 'link' ? '+ Link' : '+ Add',
      headline: row.target,
      detail,
    };
  }
  if (opLow === 'delete' || opLow === 'remove' || opLow === 'unlink') {
    return {
      verb: 'remove',
      badge: opLow === 'unlink' ? '− Link' : opLow === 'delete' ? 'Delete' : '− Remove',
      headline: row.target,
      detail,
    };
  }
  return {
    verb: 'update',
    badge: '~ Update',
    headline: row.target,
    detail,
  };
}

function resolveOpNodeId(op: ProposalOperation): string {
  return asCleanString(op.node_id) || asCleanString(op.id) || asCleanString(op.claim_id);
}

export function buildProposalPreviewOverlay(
  proposal: ProposalItem,
  nodes: readonly GraphNode[],
  edges: readonly GraphEdge[],
): ProposalPreviewOverlay {
  const nodeIdSet = new Set(nodes.map((n) => n.id));
  const titleById = new Map(nodes.map((n) => [n.id, n.title]));
  const affectedNodeIds = new Set<string>();
  const nodeActionById = new Map<string, PreviewNodeAction>();
  const removedEdgeIds = new Set<string>();
  const addedEdges: PreviewAddedEdge[] = [];
  const humanOperations: ProposalHumanOp[] = [];

  const titleOf = (id: string): string => {
    if (!id) return 'Claim';
    return titleById.get(id) ?? id.replace(/[_-]+/g, ' ');
  };

  const markNode = (id: string, action: PreviewNodeAction) => {
    if (!id) return;
    affectedNodeIds.add(id);
    const existing = nodeActionById.get(id);
    if (!existing || ACTION_PRECEDENCE[action] > ACTION_PRECEDENCE[existing]) {
      nodeActionById.set(id, action);
    }
  };

  const ops = Array.isArray(proposal.operations) ? proposal.operations : [];
  for (let idx = 0; idx < ops.length; idx++) {
    const opSpec = ops[idx];
    if (!opSpec || typeof opSpec !== 'object') continue;
    const opName = asCleanString(opSpec.op).toLowerCase();
    const note = sanitizeDisplayText(asCleanString(opSpec.note));

    if (opName === 'remove_edge') {
      const { source, target, kind } = resolveEdgeSpec(opSpec);
      for (const edge of edges) {
        if (edge.source === source && edge.target === target && (!kind || edge.kind === kind)) {
          removedEdgeIds.add(edge.id);
        }
      }
      markNode(source, 'linked');
      markNode(target, 'linked');
      const effectiveKind = kind || 'depends_on';
      const { flowSource, flowTarget, reversed } = orientEdgeForFlow({
        source,
        target,
        kind: effectiveKind,
      });
      const flowVerb = formatFlowEdgeKind(effectiveKind, reversed);
      humanOperations.push({
        verb: 'remove',
        badge: '− Link',
        headline: `${titleOf(flowSource)} → ${titleOf(flowTarget)} (${flowVerb})`,
        detail: note || undefined,
      });
      continue;
    }

    if (opName === 'add_edge') {
      const { source, target, kind: rawKind } = resolveEdgeSpec(opSpec);
      const kind = rawKind || 'depends_on';
      const { flowSource, flowTarget, reversed } = orientEdgeForFlow({ source, target, kind });
      const flowVerb = formatFlowEdgeKind(kind, reversed);
      const labelText = `+ ${flowVerb}`;
      if (nodeIdSet.has(flowSource) && nodeIdSet.has(flowTarget)) {
        addedEdges.push({
          id: `preview-add:${proposal.proposal_id}:${idx}:${flowSource}->${flowTarget}:${kind}`,
          rawSource: source,
          rawTarget: target,
          flowSource,
          flowTarget,
          kind,
          labelText,
          note,
        });
      }
      markNode(source, 'linked');
      markNode(target, 'linked');
      humanOperations.push({
        verb: 'add',
        badge: '+ Link',
        headline: `${titleOf(flowSource)} → ${titleOf(flowTarget)} (${flowVerb})`,
        detail: note || undefined,
      });
      continue;
    }

    if (opName === 'delete_node') {
      const nid = resolveOpNodeId(opSpec);
      markNode(nid, 'removed');
      let incidentCount = 0;
      for (const edge of edges) {
        if (edge.source === nid || edge.target === nid) {
          removedEdgeIds.add(edge.id);
          incidentCount += 1;
        }
      }
      humanOperations.push({
        verb: 'remove',
        badge: 'Delete',
        headline: titleOf(nid),
        detail:
          note ||
          (incidentCount > 0
            ? `Removes claim and ${incidentCount} incident ${incidentCount === 1 ? 'link' : 'links'}`
            : 'Removes claim from map'),
      });
      continue;
    }

    if (opName === 'update_node') {
      const nid = resolveOpNodeId(opSpec);
      markNode(nid, 'updated');
      const summary = summarizeFields(extractUpdateNodeFields(opSpec));
      humanOperations.push({
        verb: 'update',
        badge: '~ Update',
        headline: titleOf(nid),
        detail: summary || note || undefined,
      });
      continue;
    }

    if (opName === 'recluster') {
      const nodeIds = asStringList(opSpec.node_ids ?? opSpec.claim_ids ?? opSpec.ids);
      const cluster = asCleanString(opSpec.cluster) || 'General';
      for (const nid of nodeIds) {
        markNode(nid, 'updated');
      }
      const targetHeadline =
        nodeIds.length === 1 ? titleOf(nodeIds[0]) : `${nodeIds.length} claims`;
      humanOperations.push({
        verb: 'update',
        badge: '~ Update',
        headline: targetHeadline,
        detail: `Move to section: ${cluster}`,
      });
      continue;
    }

    if (opName === 'merge') {
      const targetId = asCleanString(opSpec.target_id) || resolveOpNodeId(opSpec);
      const sourceIds = asStringList(opSpec.source_ids);
      markNode(targetId, nodeIdSet.has(targetId) ? 'updated' : 'added');
      const deleteSources = Boolean(opSpec.delete_sources);
      for (const sid of sourceIds) {
        markNode(sid, deleteSources ? 'removed' : 'updated');
      }
      const summary =
        sourceIds.length > 0
          ? `Merge ${sourceIds.map(titleOf).slice(0, 2).join(', ')}`
          : 'Merge claims';
      humanOperations.push({
        verb: 'update',
        badge: '~ Update',
        headline: titleOf(targetId),
        detail: summary,
      });
      continue;
    }

    if (opName === 'split') {
      const sourceId = asCleanString(opSpec.source_id) || resolveOpNodeId(opSpec);
      markNode(sourceId, 'updated');
      const rawNewNodes = Array.isArray(opSpec.new_nodes) ? opSpec.new_nodes : [];
      for (const item of rawNewNodes) {
        if (item && typeof item === 'object') {
          const newId = asCleanString((item as Record<string, unknown>).id);
          if (newId) markNode(newId, 'added');
        }
      }
      humanOperations.push({
        verb: 'update',
        badge: '~ Update',
        headline: titleOf(sourceId),
        detail: `Split into ${rawNewNodes.length || 2} claims`,
      });
      continue;
    }

    if (opName === 'supersede') {
      const oldId = asCleanString(opSpec.old_id);
      const newId = asCleanString(opSpec.new_id);
      markNode(oldId, 'updated');
      if (newId) {
        markNode(newId, nodeIdSet.has(newId) ? 'updated' : 'added');
      }
      const newNodeObj =
        opSpec.new_node && typeof opSpec.new_node === 'object'
          ? (opSpec.new_node as Record<string, unknown>)
          : null;
      const newTitle = asCleanString(newNodeObj?.title) || titleOf(newId);
      humanOperations.push({
        verb: 'update',
        badge: '~ Update',
        headline: titleOf(oldId),
        detail: `Replaced by ${newTitle}`,
      });
    }
  }

  for (const cid of proposal.affected_nodes ?? []) {
    const cleanId = asCleanString(cid);
    if (cleanId) {
      markNode(cleanId, 'updated');
    }
  }

  if (humanOperations.length === 0) {
    const fallbackRows =
      proposal.change_summaries && proposal.change_summaries.length > 0
        ? proposal.change_summaries
        : parseProposalChangesFallback(proposal.unified_diff, titleById);
    for (const row of fallbackRows) {
      humanOperations.push(mapChangeRowToHumanOp(row));
    }
  }

  return {
    proposalId: proposal.proposal_id,
    affectedNodeIds,
    nodeActionById,
    removedEdgeIds,
    addedEdges,
    humanOperations,
  };
}
