import { useCallback, useEffect, useRef, useState } from 'react';
import { call, useMessage, useSession } from '@acpira/plugin-ui';
import { pluralize } from './shared/panel_style';

export type WindowPlacement = 'main' | 'new_window';

interface RefreshMessage {
  kind?: string;
  source?: string;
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
.lemmata-map-launcher {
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
.lemmata-map-pill {
  box-sizing: border-box;
  display: inline-flex;
  align-items: center;
  height: 100%;
  max-width: 100%;
  border-radius: var(--r-sm, 6px);
  overflow: hidden;
  transition: background 120ms ease;
}
.lemmata-map-launcher-btn {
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
.lemmata-map-launcher-main {
  flex: 0 1 auto;
  min-width: 0;
  gap: 4px;
  padding: 0 3px 0 6px;
  border-radius: 0;
}
.lemmata-map-launcher-popout {
  flex: 0 0 auto;
  width: 17px;
  padding: 0 3px 0 2px;
  border-radius: 0;
  border-left: 1px solid transparent;
  transition: background 120ms ease, opacity 120ms ease, color 120ms ease, border-color 120ms ease;
}
.lemmata-map-launcher[data-has-claims="true"] .lemmata-map-launcher-btn {
  color: var(--fg-1);
  opacity: 1;
}
.lemmata-map-launcher[data-has-claims="false"] .lemmata-map-launcher-btn {
  color: var(--fg-3, var(--fg-2));
  opacity: 0.55;
}
.lemmata-map-launcher[data-has-claims="true"] .lemmata-map-launcher-popout {
  opacity: 0.78;
}
.lemmata-map-pill:hover,
.lemmata-map-pill:focus-within {
  background: color-mix(in srgb, var(--fg-1) 6%, transparent);
}
.lemmata-map-launcher .lemmata-map-pill:hover .lemmata-map-launcher-btn,
.lemmata-map-launcher .lemmata-map-pill:focus-within .lemmata-map-launcher-btn {
  color: var(--fg-1);
  opacity: 1;
}
.lemmata-map-launcher .lemmata-map-pill:hover .lemmata-map-launcher-popout,
.lemmata-map-launcher .lemmata-map-pill:focus-within .lemmata-map-launcher-popout {
  border-left-color: color-mix(in srgb, var(--fg-1) 12%, transparent);
}
.lemmata-map-launcher .lemmata-map-launcher-btn:hover,
.lemmata-map-launcher .lemmata-map-launcher-btn:focus-visible {
  background: color-mix(in srgb, var(--fg-1) 9%, transparent);
  color: var(--fg-1);
  opacity: 1;
}
.lemmata-map-launcher .lemmata-map-launcher-btn:focus-visible {
  outline: 1.5px solid var(--brand);
  outline-offset: -1.5px;
}
.lemmata-map-launcher .lemmata-map-launcher-btn:active {
  background: color-mix(in srgb, var(--fg-1) 14%, transparent);
}
.lemmata-map-launcher .lemmata-map-launcher-btn:disabled {
  cursor: default;
}
`;

export function parseClaimsCount(raw: unknown): number {
  if (typeof raw !== 'object' || raw === null || !('claims_count' in raw)) {
    return 0;
  }
  const count = raw.claims_count;
  return typeof count === 'number' && Number.isFinite(count) && count > 0
    ? Math.floor(count)
    : 0;
}

export function formatMapTooltip(claimsCount: number): string {
  return claimsCount > 0
    ? `Open Knowledge Map (${pluralize(claimsCount, 'claim')})`
    : 'Open Knowledge Map';
}

export function formatMapNewWindowTooltip(claimsCount: number): string {
  return claimsCount > 0
    ? `Open Knowledge Map in new window (${pluralize(claimsCount, 'claim')})`
    : 'Open Knowledge Map in new window';
}

export default function MapLauncher() {
  const session = useSession();
  const lastMsg = useMessage<RefreshMessage>();
  const sessionId = session?.session ?? undefined;

  const [claimsCount, setClaimsCount] = useState(0);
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
        setClaimsCount(parseClaimsCount(res));
      })
      .catch(() => {
        if (!mountedRef.current || seq !== reqSeq.current) return;
        setClaimsCount(0);
      });
  }, []);

  useEffect(() => {
    refreshOverview(sessionId);
  }, [sessionId, refreshOverview]);

  useEffect(() => {
    if (!lastMsg || lastMsg === lastHandledMsgRef.current) return;
    lastHandledMsgRef.current = lastMsg;
    if (lastMsg.kind === 'refresh' && lastMsg.source !== 'slurm-poll') {
      refreshOverview(sessionId);
    }
  }, [lastMsg, sessionId, refreshOverview]);

  const handleOpen = useCallback(
    (placement: WindowPlacement) => {
      if (pendingRef.current) return;
      pendingRef.current = true;
      setOpening(true);
      const params = sessionId
        ? { session: sessionId, view: 'knowledge', window: placement }
        : { view: 'knowledge', window: placement };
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

  const hasClaims = claimsCount > 0;
  const tooltip = formatMapTooltip(claimsCount);
  const newWindowTooltip = formatMapNewWindowTooltip(claimsCount);

  return (
    <>
      <style>{LAUNCHER_CSS}</style>
      <div
        className="lemmata-map-launcher"
        data-has-claims={hasClaims ? 'true' : 'false'}
      >
        <div className="lemmata-map-pill">
          <button
            type="button"
            className="lemmata-map-launcher-btn lemmata-map-launcher-main"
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
              <circle cx="8" cy="3.25" r="2" />
              <circle cx="3.5" cy="12.5" r="2" />
              <circle cx="12.5" cy="12.5" r="2" />
              <path d="M8 5.25V8" />
              <path d="M3.5 10.5V9a1 1 0 0 1 1-1h7a1 1 0 0 1 1 1v1.5" />
            </svg>
            <span>Map</span>
          </button>
          <button
            type="button"
            className="lemmata-map-launcher-btn lemmata-map-launcher-popout"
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
