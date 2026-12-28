import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { call, useMessage, useSession } from '@acpira/plugin-ui';

export type LauncherView = 'workspace' | 'knowledge' | 'compute';

interface RefreshMessage {
  kind?: string;
  source?: string;
}

export interface LauncherOverview {
  projectName: string | null;
  claimsCount: number;
  staleClaims: number;
  studiesCount: number;
  runsCount: number;
  activeJobsCount: number;
}

export const EMPTY_LAUNCHER_OVERVIEW: LauncherOverview = {
  projectName: null,
  claimsCount: 0,
  staleClaims: 0,
  studiesCount: 0,
  runsCount: 0,
  activeJobsCount: 0,
};

const STATUSBAR_LAUNCHER_CSS = `
@keyframes lemmataSbPulse {
  0%, 100% {
    box-shadow: 0 0 0 0 color-mix(in srgb, var(--brand) 52%, transparent);
    transform: scale(1);
  }
  50% {
    box-shadow: 0 0 0 3.5px color-mix(in srgb, var(--brand) 0%, transparent);
    transform: scale(1.1);
  }
}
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
.lemmata-sb-launcher {
  box-sizing: border-box;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 0 3px;
  border: 0;
  border-radius: var(--r-sm, 6px);
  box-shadow: inset 0 0 0 1px transparent;
  background: transparent;
  color: var(--fg-1);
  opacity: 1;
  font-family: var(--font, inherit);
  font-size: 10.75px;
  font-weight: 500;
  letter-spacing: -0.015em;
  line-height: 1;
  white-space: nowrap;
  overflow: hidden;
  appearance: none;
  -webkit-appearance: none;
  user-select: none;
  cursor: pointer;
  transform-origin: center;
  transition:
    background-color 160ms cubic-bezier(0.16, 1, 0.3, 1),
    box-shadow 160ms cubic-bezier(0.16, 1, 0.3, 1),
    color 160ms cubic-bezier(0.16, 1, 0.3, 1),
    transform 140ms cubic-bezier(0.16, 1, 0.3, 1),
    opacity 160ms ease;
}
.lemmata-sb-launcher:hover:not(:disabled),
.lemmata-sb-launcher:focus-visible {
  background: color-mix(in srgb, var(--fg-1) 8%, transparent);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--fg-1) 10%, transparent);
  color: var(--fg-strong, var(--fg-1));
  opacity: 1;
}
.lemmata-sb-launcher:focus-visible {
  outline: 1.5px solid var(--brand);
  outline-offset: -1.5px;
}
.lemmata-sb-launcher:active:not(:disabled) {
  background: color-mix(in srgb, var(--fg-1) 14%, transparent);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--fg-1) 14%, transparent);
  transform: scale(0.98);
  transition-duration: 80ms;
}
.lemmata-sb-launcher[aria-busy="true"] {
  background: color-mix(in srgb, var(--brand) 10%, transparent);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--brand) 24%, transparent);
  opacity: 0.82;
  cursor: default;
}
.lemmata-sb-launcher:disabled {
  cursor: default;
}
.lemmata-sb-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 13px;
  height: 13px;
  flex-shrink: 0;
  color: var(--fg-2);
  transition: color 160ms cubic-bezier(0.16, 1, 0.3, 1);
}
.lemmata-sb-launcher:hover:not(:disabled) .lemmata-sb-icon,
.lemmata-sb-launcher:focus-visible .lemmata-sb-icon,
.lemmata-sb-launcher[aria-busy="true"] .lemmata-sb-icon {
  color: var(--brand);
}
.lemmata-sb-label {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  line-height: 1;
}
.lemmata-sb-dot {
  width: 5px;
  height: 5px;
  border-radius: 99px;
  flex-shrink: 0;
  background: var(--fg-3, var(--fg-2));
  opacity: 0.55;
  transition:
    background-color 180ms cubic-bezier(0.16, 1, 0.3, 1),
    opacity 180ms ease;
}
.lemmata-sb-dot[data-tone="active"] {
  background: var(--brand);
  opacity: 1;
  animation: lemmataSbPulse 1.8s ease-in-out infinite;
}
.lemmata-sb-dot[data-tone="warn"] {
  background: var(--warn);
  opacity: 1;
}
.lemmata-sb-dot[data-tone="ready"] {
  background: var(--ok);
  opacity: 0.92;
}
@media (max-width: 56px) {
  .lemmata-sb-launcher {
    position: relative;
    gap: 0;
    padding: 0;
  }
  .lemmata-sb-icon {
    width: 15px;
    height: 15px;
  }
  .lemmata-sb-icon > svg {
    width: 15px;
    height: 15px;
  }
  .lemmata-sb-label {
    display: none;
  }
  .lemmata-sb-dot {
    position: absolute;
    top: 2.5px;
    right: 2px;
    width: 4.5px;
    height: 4.5px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .lemmata-sb-launcher,
  .lemmata-sb-icon,
  .lemmata-sb-dot {
    transition: none !important;
  }
  .lemmata-sb-launcher:active:not(:disabled) {
    transform: none !important;
  }
  .lemmata-sb-dot[data-tone="active"] {
    animation: none !important;
  }
}
`;

function nonNegativeInt(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
    ? Math.floor(value)
    : 0;
}

export function parseLauncherOverview(raw: unknown): LauncherOverview {
  if (typeof raw !== 'object' || raw === null) {
    return { ...EMPTY_LAUNCHER_OVERVIEW };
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

export function extractSessionContext(session: unknown): {
  sessionId?: string;
  cwd?: string;
} {
  if (typeof session !== 'object' || session === null) return {};
  const rec = session as Record<string, unknown>;
  const sessionId =
    typeof rec.session === 'string' && rec.session.trim() ? rec.session.trim() : undefined;
  const cwd = typeof rec.cwd === 'string' && rec.cwd.trim() ? rec.cwd.trim() : undefined;
  return { sessionId, cwd };
}

export interface StatusbarLauncherProps {
  view: LauncherView;
  label: string;
  icon: ReactNode;
  formatTooltip: (overview: LauncherOverview) => string;
  dotTone?: (overview: LauncherOverview) => 'idle' | 'ready' | 'warn' | 'active' | null;
  skipSlurmPollRefresh?: boolean;
}

export function StatusbarLauncher({
  view,
  label,
  icon,
  formatTooltip,
  dotTone,
  skipSlurmPollRefresh = false,
}: StatusbarLauncherProps) {
  const session = useSession();
  const lastMsg = useMessage<RefreshMessage>();
  const { sessionId, cwd } = extractSessionContext(session);

  const [overview, setOverview] = useState<LauncherOverview>(EMPTY_LAUNCHER_OVERVIEW);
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

  const refreshOverview = useCallback(
    (activeSessionId: string | undefined, activeCwd: string | undefined) => {
      const seq = ++reqSeq.current;
      const params: Record<string, unknown> = {};
      if (activeSessionId) params.session = activeSessionId;
      if (activeCwd) params.cwd = activeCwd;
      void call<unknown>('workbench.overview', params)
        .then((res) => {
          if (!mountedRef.current || seq !== reqSeq.current) return;
          setOverview(parseLauncherOverview(res));
        })
        .catch(() => {
          if (!mountedRef.current || seq !== reqSeq.current) return;
          setOverview({ ...EMPTY_LAUNCHER_OVERVIEW });
        });
    },
    [],
  );

  useEffect(() => {
    refreshOverview(sessionId, cwd);
  }, [sessionId, cwd, refreshOverview]);

  useEffect(() => {
    if (!lastMsg || lastMsg === lastHandledMsgRef.current) return;
    lastHandledMsgRef.current = lastMsg;
    if (
      lastMsg.kind === 'refresh' &&
      (!skipSlurmPollRefresh || lastMsg.source !== 'slurm-poll')
    ) {
      refreshOverview(sessionId, cwd);
    }
  }, [lastMsg, sessionId, cwd, skipSlurmPollRefresh, refreshOverview]);

  const handleOpen = useCallback(() => {
    if (pendingRef.current) return;
    pendingRef.current = true;
    setOpening(true);
    const params: Record<string, unknown> = {
      view,
      window: 'main',
    };
    if (sessionId) params.session = sessionId;
    if (cwd) params.cwd = cwd;
    void call('workbench.open_vscode', params)
      .catch(() => {})
      .finally(() => {
        pendingRef.current = false;
        if (mountedRef.current) {
          setOpening(false);
        }
      });
  }, [sessionId, cwd, view]);

  const tooltip = formatTooltip(overview);
  const tone = dotTone ? dotTone(overview) : null;

  return (
    <>
      <style>{STATUSBAR_LAUNCHER_CSS}</style>
      <button
        type="button"
        className="lemmata-sb-launcher"
        data-launcher-view={view}
        title={tooltip}
        aria-label={tooltip}
        aria-busy={opening}
        disabled={opening}
        onClick={handleOpen}
      >
        <span className="lemmata-sb-icon" aria-hidden="true">
          {icon}
        </span>
        <span className="lemmata-sb-label">{label}</span>
        {tone && tone !== 'idle' && (
          <span className="lemmata-sb-dot" data-tone={tone} aria-hidden="true" />
        )}
      </button>
    </>
  );
}
