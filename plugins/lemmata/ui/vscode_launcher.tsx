import { useCallback, useEffect, useRef, useState } from 'react';
import { call, useMessage, useSession } from '@acpira/plugin-ui';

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
.lemmata-vscode-launcher {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 0 6px;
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
.lemmata-vscode-launcher:hover,
.lemmata-vscode-launcher:focus-visible {
  background: color-mix(in srgb, var(--fg-1) 9%, transparent);
  opacity: 1;
}
.lemmata-vscode-launcher:focus-visible {
  outline: 1.5px solid var(--brand);
  outline-offset: -1.5px;
}
.lemmata-vscode-launcher:active {
  background: color-mix(in srgb, var(--fg-1) 14%, transparent);
}
.lemmata-vscode-launcher:disabled {
  cursor: default;
}
`;

export function parseProjectName(raw: unknown): string | null {
  if (typeof raw !== 'object' || raw === null || !('project_name' in raw)) {
    return null;
  }
  const value = (raw as Record<string, unknown>).project_name;
  if (typeof value !== 'string') {
    return null;
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export function formatVSCodeTooltip(projectName: string | null): string {
  const trimmed = projectName?.trim() ?? '';
  return trimmed ? `Open ${trimmed} in VS Code` : 'Open workspace in VS Code';
}

export default function VSCodeLauncher() {
  const session = useSession();
  const lastMsg = useMessage<RefreshMessage>();
  const sessionId = session?.session ?? undefined;

  const [projectName, setProjectName] = useState<string | null>(null);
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
        setProjectName(parseProjectName(res));
      })
      .catch(() => {
        if (!mountedRef.current || seq !== reqSeq.current) return;
        setProjectName(null);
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

  const handleOpen = useCallback(() => {
    if (pendingRef.current) return;
    pendingRef.current = true;
    setOpening(true);
    const params = sessionId
      ? { session: sessionId, view: 'workspace' }
      : { view: 'workspace' };
    void call('workbench.open_vscode', params)
      .catch(() => {})
      .finally(() => {
        pendingRef.current = false;
        setOpening(false);
      });
  }, [sessionId]);

  const tooltip = formatVSCodeTooltip(projectName);

  return (
    <>
      <style>{LAUNCHER_CSS}</style>
      <button
        type="button"
        className="lemmata-vscode-launcher"
        title={tooltip}
        aria-label={tooltip}
        aria-busy={opening}
        disabled={opening}
        onClick={handleOpen}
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
          <rect x="2" y="2.5" width="12" height="11" rx="1.75" />
          <path d="M2 5.75h12" />
          <path d="M6.25 8.5L4.75 10l1.5 1.5" />
          <path d="M9.75 8.5L11.25 10l-1.5 1.5" />
        </svg>
        <span>VS Code</span>
      </button>
    </>
  );
}
