import { useCallback, useEffect, useRef, useState } from 'react';
import { call, useMessage, useSession } from '@acpira/plugin-ui';
import { pluralize } from './shared/panel_style';

interface RefreshMessage {
  kind?: string;
  source?: string;
}

export interface WorkbenchOverview {
  projectName: string | null;
  claimsCount: number;
  staleClaims: number;
  studiesCount: number;
  runsCount: number;
  activeJobsCount: number;
}

export type WorkbenchStatusTone = 'idle' | 'active' | 'warn' | 'ready';

const EMPTY_OVERVIEW: WorkbenchOverview = {
  projectName: null,
  claimsCount: 0,
  staleClaims: 0,
  studiesCount: 0,
  runsCount: 0,
  activeJobsCount: 0,
};

const LAUNCHER_CSS = `
html,
body,
#root,
#app,
body > div:first-of-type {
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: transparent;
}
.lemmata-workbench-launcher {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 0 7px;
  border: 0;
  border-radius: var(--r-sm, 6px);
  background: transparent;
  color: var(--fg-1);
  opacity: 1;
  font-family: var(--font, inherit);
  font-size: 12px;
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
  overflow: hidden;
  appearance: none;
  -webkit-appearance: none;
  user-select: none;
  cursor: pointer;
  transition: background 120ms ease, opacity 120ms ease, color 120ms ease;
}
.lemmata-workbench-launcher[data-status="idle"] {
  color: var(--fg-2);
  opacity: 0.85;
}
.lemmata-workbench-launcher:hover,
.lemmata-workbench-launcher:focus-visible {
  background: color-mix(in srgb, var(--fg-1) 9%, transparent);
  color: var(--fg-1);
  opacity: 1;
}
.lemmata-workbench-launcher:focus-visible {
  outline: 1.5px solid var(--brand);
  outline-offset: -1.5px;
}
.lemmata-workbench-launcher:active {
  background: color-mix(in srgb, var(--fg-1) 14%, transparent);
}
.lemmata-workbench-launcher:disabled {
  cursor: default;
}
.lemmata-workbench-dot {
  width: 6px;
  height: 6px;
  border-radius: 99px;
  flex-shrink: 0;
  background: var(--fg-3, var(--fg-2));
  opacity: 0.55;
}
.lemmata-workbench-launcher[data-status="active"] .lemmata-workbench-dot {
  background: var(--brand);
  opacity: 1;
}
.lemmata-workbench-launcher[data-status="warn"] .lemmata-workbench-dot {
  background: var(--warn);
  opacity: 1;
}
.lemmata-workbench-launcher[data-status="ready"] .lemmata-workbench-dot {
  background: var(--ok);
  opacity: 0.9;
}
`;

function nonNegativeInt(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
    ? Math.floor(value)
    : 0;
}

export function parseWorkbenchOverview(raw: unknown): WorkbenchOverview {
  if (typeof raw !== 'object' || raw === null) {
    return { ...EMPTY_OVERVIEW };
  }
  const obj = raw as Record<string, unknown>;
  const rawName = typeof obj.project_name === 'string' ? obj.project_name.trim() : '';
  return {
    projectName: rawName.length > 0 ? rawName : null,
    claimsCount: nonNegativeInt(obj.claims_count),
    staleClaims: nonNegativeInt(obj.stale_claims),
    studiesCount: nonNegativeInt(obj.studies_count),
    runsCount: nonNegativeInt(obj.runs_count),
    activeJobsCount: nonNegativeInt(obj.active_jobs_count),
  };
}

export function getWorkbenchStatusTone(overview: WorkbenchOverview): WorkbenchStatusTone {
  if (overview.activeJobsCount > 0) return 'active';
  if (overview.staleClaims > 0) return 'warn';
  if (overview.claimsCount > 0 || overview.studiesCount > 0) return 'ready';
  return 'idle';
}

export function resolveWorkbenchView(overview: WorkbenchOverview): 'knowledge' | 'compute' {
  if (overview.claimsCount === 0 && (overview.studiesCount > 0 || overview.activeJobsCount > 0)) {
    return 'compute';
  }
  return 'knowledge';
}

export function formatWorkbenchTooltip(overview: WorkbenchOverview): string {
  const parts: string[] = [];
  if (overview.claimsCount > 0) {
    parts.push(pluralize(overview.claimsCount, 'claim'));
  }
  if (overview.staleClaims > 0) {
    parts.push(`${overview.staleClaims} stale`);
  }
  if (overview.studiesCount > 0) {
    parts.push(pluralize(overview.studiesCount, 'study', 'studies'));
  }
  if (overview.activeJobsCount > 0) {
    parts.push(pluralize(overview.activeJobsCount, 'active job'));
  }
  const base = overview.projectName
    ? `Open ${overview.projectName} Workbench`
    : 'Open Lemmata Workbench';
  return parts.length > 0 ? `${base} (${parts.join(', ')})` : base;
}

export default function WorkbenchLauncher() {
  const session = useSession();
  const lastMsg = useMessage<RefreshMessage>();
  const sessionId = session?.session ?? undefined;

  const [overview, setOverview] = useState<WorkbenchOverview>(EMPTY_OVERVIEW);
  const [opening, setOpening] = useState(false);
  const reqSeq = useRef(0);
  const pendingRef = useRef(false);
  const mountedRef = useRef(true);
  const lastHandledMsgRef = useRef<RefreshMessage | null | undefined>(undefined);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const refreshOverview = useCallback((activeSessionId: string | undefined) => {
    const seq = ++reqSeq.current;
    const params = activeSessionId ? { session: activeSessionId } : {};
    void call<unknown>('workbench.overview', params)
      .then((res) => {
        if (!mountedRef.current || seq !== reqSeq.current) return;
        setOverview(parseWorkbenchOverview(res));
      })
      .catch(() => {
        if (!mountedRef.current || seq !== reqSeq.current) return;
        setOverview({ ...EMPTY_OVERVIEW });
      });
  }, []);

  useEffect(() => {
    refreshOverview(sessionId);
  }, [sessionId, refreshOverview]);

  useEffect(() => {
    if (!lastMsg || lastMsg === lastHandledMsgRef.current) return;
    lastHandledMsgRef.current = lastMsg;
    if (lastMsg.kind === 'refresh') {
      refreshOverview(sessionId);
    }
  }, [lastMsg, sessionId, refreshOverview]);

  const handleOpen = useCallback(() => {
    if (pendingRef.current) return;
    pendingRef.current = true;
    setOpening(true);
    const view = resolveWorkbenchView(overview);
    const params = sessionId
      ? { session: sessionId, view, window: 'main' }
      : { view, window: 'main' };
    void call('workbench.open_vscode', params)
      .catch(() => {})
      .finally(() => {
        pendingRef.current = false;
        if (mountedRef.current) {
          setOpening(false);
        }
      });
  }, [sessionId, overview]);

  const statusTone = getWorkbenchStatusTone(overview);
  const tooltip = formatWorkbenchTooltip(overview);

  return (
    <>
      <style>{LAUNCHER_CSS}</style>
      <button
        type="button"
        className="lemmata-workbench-launcher"
        data-status={statusTone}
        title={tooltip}
        aria-label={tooltip}
        aria-busy={opening}
        disabled={opening}
        onClick={handleOpen}
      >
        <span className="lemmata-workbench-dot" aria-hidden="true" />
        <span>Workbench</span>
      </button>
    </>
  );
}
