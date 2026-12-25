import { pluralize } from './shared/panel_style';
import {
  StatusbarLauncher,
  type LauncherOverview,
} from './shared/statusbar_launcher';

export function formatComputeTooltip(overview: LauncherOverview): string {
  const base = overview.projectName
    ? `Open ${overview.projectName} Compute Matrix`
    : 'Open Compute Matrix in VS Code';
  const parts: string[] = [];
  if (overview.studiesCount > 0) {
    parts.push(pluralize(overview.studiesCount, 'study', 'studies'));
  }
  if (overview.activeJobsCount > 0) {
    parts.push(pluralize(overview.activeJobsCount, 'active job'));
  }
  return parts.length > 0 ? `${base} (${parts.join(', ')})` : base;
}

export default function ComputeLauncher() {
  return (
    <StatusbarLauncher
      view="compute"
      label="Compute Matrix"
      formatTooltip={formatComputeTooltip}
      dotTone={(ov) =>
        ov.activeJobsCount > 0 ? 'active' : ov.studiesCount > 0 ? 'ready' : 'idle'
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
          <rect x="2.25" y="2.25" width="4.5" height="4.5" rx="1.1" />
          <rect x="9.25" y="2.25" width="4.5" height="4.5" rx="1.1" />
          <rect x="2.25" y="9.25" width="4.5" height="4.5" rx="1.1" />
          <rect x="9.25" y="9.25" width="4.5" height="4.5" rx="1.1" />
        </svg>
      }
    />
  );
}
