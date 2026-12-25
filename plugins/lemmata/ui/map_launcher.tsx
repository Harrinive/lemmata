import { pluralize } from './shared/panel_style';
import {
  StatusbarLauncher,
  type LauncherOverview,
} from './shared/statusbar_launcher';

export function formatMapTooltip(overview: LauncherOverview): string {
  const base = overview.projectName
    ? `Open ${overview.projectName} Knowledge Map`
    : 'Open Knowledge Map in VS Code';
  const parts: string[] = [];
  if (overview.claimsCount > 0) {
    parts.push(pluralize(overview.claimsCount, 'claim'));
  }
  if (overview.staleClaims > 0) {
    parts.push(`${overview.staleClaims} stale`);
  }
  return parts.length > 0 ? `${base} (${parts.join(', ')})` : base;
}

export default function MapLauncher() {
  return (
    <StatusbarLauncher
      view="knowledge"
      label="Knowledge Map"
      skipSlurmPollRefresh
      formatTooltip={formatMapTooltip}
      dotTone={(ov) =>
        ov.staleClaims > 0 ? 'warn' : ov.claimsCount > 0 ? 'ready' : 'idle'
      }
      icon={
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
          style={{ display: 'block', flexShrink: 0 }}
        >
          <circle cx="8" cy="3.25" r="2" />
          <circle cx="3.5" cy="12.5" r="2" />
          <circle cx="12.5" cy="12.5" r="2" />
          <path d="M8 5.25V8" />
          <path d="M3.5 10.5V9a1 1 0 0 1 1-1h7a1 1 0 0 1 1 1v1.5" />
        </svg>
      }
    />
  );
}
