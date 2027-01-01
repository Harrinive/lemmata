import type { WorkActivityItem } from './types';

export function isActiveWorkItem(item: WorkActivityItem): boolean {
  return item.state === 'running' || item.state === 'queued' || item.state === 'waiting_input';
}

export function listUnlinkedActiveCompute(
  activeWork: readonly WorkActivityItem[] | undefined,
): WorkActivityItem[] {
  return (activeWork ?? []).filter(
    (item) =>
      isActiveWorkItem(item) &&
      item.kind === 'compute' &&
      (!item.claim_ids || item.claim_ids.length === 0),
  );
}

export function groupActiveWorkByClaim(
  activeWork: readonly WorkActivityItem[] | undefined,
  nodeStatusById: ReadonlyMap<string, string>,
): Map<string, WorkActivityItem[]> {
  const map = new Map<string, WorkActivityItem[]>();
  for (const item of activeWork ?? []) {
    if (!isActiveWorkItem(item)) continue;
    const seenClaims = new Set<string>();
    for (const rawCid of item.claim_ids ?? []) {
      const cid = rawCid.trim();
      if (!cid || seenClaims.has(cid)) continue;
      seenClaims.add(cid);
      const nodeStatus = nodeStatusById.get(cid)?.trim().toLowerCase();
      if (
        nodeStatus === 'accepted' &&
        item.kind !== 'compute' &&
        item.role !== 'verify' &&
        (item.state === 'running' || item.state === 'queued')
      ) {
        continue;
      }
      let bucket = map.get(cid);
      if (!bucket) {
        bucket = [];
        map.set(cid, bucket);
      }
      bucket.push(item);
    }
  }
  return map;
}
