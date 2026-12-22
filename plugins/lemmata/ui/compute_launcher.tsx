import { useCallback, useEffect, useRef, useState } from 'react';
import { call, useMessage, useSession } from '@acpira/plugin-ui';
import { pluralize } from './shared/panel_style';

export type WindowPlacement = 'main' | 'new_window';

interface RefreshMessage {
  kind?: string;
  source?: string;
}

export interface ComputeOverviewCounts {
  studiesCount: number;
  runsCount: number;
  activeJobsCount: number;
}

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
.lemmata-compute-launcher {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 0;
  overflow: hidden;
}
.lemmata-compute-pill {
  box-sizing: border-box;
  display: inline-flex;
  align-items: center;
  height: 100%;
  max-width: 100%;
  border-radius: var(--r-sm, 6px);
  overflow: hidden;
  transition: background 120ms ease;
}
.lemmata-compute-launcher-btn {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  min-height: 0;
  margin: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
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
.lemmata-compute-launcher-main {
  flex: 0 1 auto;
  min-width: 0;
  gap: 4px;
  padding: 0 3px 0 6px;
  border-radius: 0;
}
.lemmata-compute-launcher-popout {
  flex: 0 0 auto;
  width: 17px;
  padding: 0 3px 0 2px;
  border-radius: 0;
  border-left: 1px solid transparent;
  transition: background 120ms ease, opacity 120ms ease, color 120ms ease, border-color 120ms ease;
}
.lemmata-compute-launcher[data-has-compute="true"] .lemmata-compute-launcher-btn {
  color: var(--fg-1);
  opacity: 1;
}
.lemmata-compute-launcher[data-has-compute="false"] .lemmata-compute-launcher-btn {
  color: var(--fg-3, var(--fg-2));
  opacity: 0.55;
}
.lemmata-compute-launcher[data-has-compute="true"] .lemmata-compute-launcher-popout {
  opacity: 0.78;
}
.lemmata-compute-pill:hover,
.lemmata-compute-pill:focus-within {
  background: color-mix(in srgb, var(--fg-1) 6%, transparent);
}
.lemmata-compute-launcher .lemmata-compute-pill:hover .lemmata-compute-launcher-btn,
.lemmata-compute-launcher .lemmata-compute-pill:focus-within .lemmata-compute-launcher-btn {
  color: var(--fg-1);
  opacity: 1;
}
.lemmata-compute-launcher .lemmata-compute-pill:hover .lemmata-compute-launcher-popout,
.lemmata-compute-launcher .lemmata-compute-pill:focus-within .lemmata-compute-launcher-popout {
  border-left-color: color-mix(in srgb, var(--fg-1) 12%, transparent);
}
.lemmata-compute-launcher .lemmata-compute-launcher-btn:hover,
.lemmata-compute-launcher .lemmata-compute-launcher-btn:focus-visible {
  background: color-mix(in srgb, var(--fg-1) 9%, transparent);
  color: var(--fg-1);
  opacity: 1;
}
.lemmata-compute-launcher .lemmata-compute-launcher-btn:focus-visible {
  outline: 1.5px solid var(--brand);
  outline-offset: -1.5px;
}
.lemmata-compute-launcher .lemmata-compute-launcher-btn:active {
  background: color-mix(in srgb, var(--fg-1) 14%, transparent);
}
.lemmata-compute-launcher .lemmata-compute-launcher-btn:disabled {
  cursor: default;
}
`;

function nonNegativeInt(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
    ? Math.floor(value)
    : 0;
}

export function parseComputeOverview(raw: unknown): ComputeOverviewCounts {
  if (typeof raw !== 'object' || raw === null) {
    return { studiesCount: 0, runsCount: 0, activeJobsCount: 0 };
  }
  const obj = raw as Record<string, unknown>;
  return {
    studiesCount: nonNegativeInt(obj.studies_count),
    runsCount: nonNegativeInt(obj.runs_count),
    activeJobsCount: nonNegativeInt(obj.active_jobs_count),
  };
}

function formatComputeSummaryParts(counts: ComputeOverviewCounts): string[] {
  const parts: string[] = [];
  if (counts.studiesCount > 0) {
    parts.push(pluralize(counts.studiesCount, 'study', 'studies'));
  }
  if (counts.runsCount > 0) {
    parts.push(pluralize(counts.runsCount, 'run'));
  }
  if (counts.activeJobsCount > 0) {
    parts.push(pluralize(counts.activeJobsCount, 'active job'));
  }
  return parts;
}

export function formatComputeTooltip(counts: ComputeOverviewCounts): string {
  const parts = formatComputeSummaryParts(counts);
  return parts.length > 0
    ? `Open Compute Matrix (${parts.join(', ')})`
    : 'Open Compute Matrix';
}

export function formatComputeNewWindowTooltip(counts: ComputeOverviewCounts): string {
  const parts = formatComputeSummaryParts(counts);
  return parts.length > 0
    ? `Open Compute Matrix in new window (${parts.join(', ')})`
    : 'Open Compute Matrix in new window';
}

export default function ComputeLauncher() {
  const session = useSession();
  const lastMsg = useMessage<RefreshMessage>();
  const sessionId = session?.session ?? undefined;

  const [counts, setCounts] = useState<ComputeOverviewCounts>({
    studiesCount: 0,
    runsCount: 0,
    activeJobsCount: 0,
  });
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
        setCounts(parseComputeOverview(res));
      })
      .catch(() => {
        if (!mountedRef.current || seq !== reqSeq.current) return;
        setCounts({ studiesCount: 0, runsCount: 0, activeJobsCount: 0 });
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

  const handleOpen = useCallback(
    (placement: WindowPlacement) => {
      if (pendingRef.current) return;
      pendingRef.current = true;
      setOpening(true);
      const params = sessionId
        ? { session: sessionId, view: 'compute', window: placement }
        : { view: 'compute', window: placement };
      void call('workbench.open_vscode', params)
        .catch(() => {})
        .finally(() => {
          pendingRef.current = false;
          if (mountedRef.current) {
            setOpening(false);
          }
        });
    },
    [sessionId],
  );

  const hasCompute = counts.studiesCount > 0 || counts.activeJobsCount > 0;
  const tooltip = formatComputeTooltip(counts);
  const newWindowTooltip = formatComputeNewWindowTooltip(counts);

  return (
    <>
      <style>{LAUNCHER_CSS}</style>
      <div
        className="lemmata-compute-launcher"
        data-has-compute={hasCompute ? 'true' : 'false'}
      >
        <div className="lemmata-compute-pill">
          <button
            type="button"
            className="lemmata-compute-launcher-btn lemmata-compute-launcher-main"
            title={tooltip}
            aria-label={tooltip}
            aria-busy={opening}
            disabled={opening}
            onClick={() => handleOpen('main')}
          >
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
              <rect x="2.25" y="2.25" width="4.5" height="4.5" rx="1" />
              <rect x="9.25" y="2.25" width="4.5" height="4.5" rx="1" />
              <rect x="2.25" y="9.25" width="4.5" height="4.5" rx="1" />
              <rect x="9.25" y="9.25" width="4.5" height="4.5" rx="1" />
            </svg>
            <span>Compute</span>
          </button>
          <button
            type="button"
            className="lemmata-compute-launcher-btn lemmata-compute-launcher-popout"
            data-placement="new_window"
            title={newWindowTooltip}
            aria-label={newWindowTooltip}
            aria-busy={opening}
            disabled={opening}
            onClick={() => handleOpen('new_window')}
          >
            <svg
              width="11"
              height="11"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              style={{ flexShrink: 0 }}
            >
              <path d="M9.5 2.5H13.5V6.5" />
              <path d="M13.5 2.5L7.5 8.5" />
              <path d="M12 9.5V12.25A1.25 1.25 0 0 1 10.75 13.5H3.75A1.25 1.25 0 0 1 2.5 12.25V5.25A1.25 1.25 0 0 1 3.75 4H6.5" />
            </svg>
          </button>
        </div>
      </div>
    </>
  );
}
