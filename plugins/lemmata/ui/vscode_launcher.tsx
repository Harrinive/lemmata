import {
  StatusbarLauncher,
  type LauncherOverview,
} from './shared/statusbar_launcher';

export function formatVSCodeTooltip(overview: LauncherOverview): string {
  const name = overview.projectName?.trim() ?? '';
  return name ? `Open ${name} in VS Code` : 'Open workspace in VS Code';
}

export default function VSCodeLauncher() {
  return (
    <StatusbarLauncher
      view="workspace"
      label="VS Code"
      skipSlurmPollRefresh
      formatTooltip={formatVSCodeTooltip}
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
          <rect x="2" y="2.25" width="12" height="11.5" rx="2" />
          <path d="M2 5.75h12" />
          <path d="M6.25 8.5L4.75 10l1.5 1.5" />
          <path d="M9.75 8.5L11.25 10l-1.5 1.5" />
        </svg>
      }
    />
  );
}
