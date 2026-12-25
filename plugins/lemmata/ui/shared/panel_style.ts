import type { CSSProperties } from 'react';

export const PANEL_STYLE: CSSProperties = {
  width: '100%',
  maxWidth: '100%',
  boxSizing: 'border-box',
  padding:
    '8px var(--frame-trail, var(--pad, 10px)) var(--pad, 12px) var(--frame-lead, var(--pad, 10px))',
  display: 'flex',
  flexDirection: 'column',
  gap: '10px',
  minWidth: 0,
  overflowX: 'hidden',
};

export const TABULAR_NUMS: CSSProperties = {
  fontVariantNumeric: 'tabular-nums',
};

export const SECTION_HEADING_STYLE: CSSProperties = {
  margin: 0,
  fontSize: 11,
  fontWeight: 600,
  letterSpacing: '0.04em',
  textTransform: 'uppercase',
  color: 'var(--fg-2)',
  paddingLeft: 2,
};

export const PANEL_H1_STYLE: CSSProperties = {
  margin: 0,
  fontSize: 14,
  fontWeight: 600,
  lineHeight: 1.25,
  color: 'var(--fg-1)',
};

export const SUBTLE_META_STYLE: CSSProperties = {
  fontSize: 11.5,
  color: 'var(--fg-2)',
  lineHeight: 1.35,
  fontVariantNumeric: 'tabular-nums',
};

export const BADGE_PILL_STYLE: CSSProperties = {
  display: 'inline-flex',
  alignItems: 'center',
  gap: 4,
  flex: 'none',
  fontSize: 10.5,
  fontWeight: 500,
  lineHeight: 1.2,
  padding: '1px 6px',
  borderRadius: 'var(--r-sm, 4px)',
  border: '1px solid var(--line)',
  background: 'var(--bg-2)',
  color: 'var(--fg-1)',
  fontVariantNumeric: 'tabular-nums',
};

export const ELEVATED_CARD_STYLE: CSSProperties = {
  background: 'var(--bg-1)',
  border: '1px solid var(--line)',
  borderRadius: 'var(--r-md, 8px)',
  boxSizing: 'border-box',
  minWidth: 0,
};

export const OPEN_WORKBENCH_BTN_STYLE: CSSProperties = {
  width: '100%',
  height: 'var(--ctl-sm, 28px)',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  gap: 6,
  padding: '0 9px',
  borderRadius: 'var(--r-sm, 6px)',
  border: '1px solid var(--line-strong, var(--line))',
  background: 'var(--bg-2)',
  color: 'var(--fg-1)',
  font: 'inherit',
  fontSize: 11.5,
  fontWeight: 500,
  lineHeight: 1,
  whiteSpace: 'nowrap',
  cursor: 'pointer',
  boxSizing: 'border-box',
};

export function filterChipStyle(active: boolean, extra?: CSSProperties): CSSProperties {
  return {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 4,
    padding: '2px 7px',
    borderRadius: 'var(--r-sm, 6px)',
    fontSize: 11,
    lineHeight: 1.3,
    fontWeight: active ? 600 : 400,
    background: active ? 'var(--bg-2)' : 'transparent',
    border: active ? '1px solid var(--brand)' : '1px solid var(--line)',
    boxShadow: active ? 'inset 0 0 0 1px var(--brand)' : 'none',
    color: active ? 'var(--fg-strong, var(--fg-1))' : 'var(--fg-2)',
    cursor: 'pointer',
    ...TABULAR_NUMS,
    ...extra,
  };
}

export function isZeroElapsed(elapsed?: string | null): boolean {
  const clean = (elapsed ?? '').trim();
  if (!clean) return true;
  return /^0+(?:[-:]0+)*$/.test(clean);
}

export function pluralize(count: number, singular: string, plural?: string): string {
  const form = count === 1 ? singular : (plural ?? `${singular}s`);
  return `${count} ${form}`;
}

export type ClaimPriority = 'core' | 'supporting' | 'archived';

export function normalizePriority(raw?: string | null): ClaimPriority {
  const clean = (raw ?? '').trim().toLowerCase();
  if (clean === 'core' || clean === 'archived') {
    return clean;
  }
  // Gracefully treat legacy 'exploratory' or omitted priority as 'supporting'.
  return 'supporting';
}

export function formatPriorityLabel(priority?: string | null): string {
  const norm = normalizePriority(priority);
  if (norm === 'core') return 'Core';
  if (norm === 'archived') return 'Archived';
  return 'Supporting';
}

export function priorityChipStyle(priority: ClaimPriority): CSSProperties {
  if (priority === 'core') {
    return {
      ...BADGE_PILL_STYLE,
      fontWeight: 600,
      borderColor: 'var(--brand)',
      background: 'var(--bg-2)',
      color: 'var(--fg-strong, var(--fg-1))',
    };
  }
  if (priority === 'archived') {
    return {
      ...BADGE_PILL_STYLE,
      borderColor: 'var(--line)',
      background: 'transparent',
      color: 'var(--fg-3, var(--fg-2))',
    };
  }
  return {
    ...BADGE_PILL_STYLE,
    color: 'var(--fg-2)',
  };
}

export function priorityRowStyle(priority: ClaimPriority): CSSProperties {
  const base: CSSProperties = {
    ...ELEVATED_CARD_STYLE,
    width: '100%',
    padding: '7px 9px',
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
    textAlign: 'left',
    font: 'inherit',
    cursor: 'pointer',
  };
  if (priority === 'core') {
    return {
      ...base,
      borderColor: 'var(--brand)',
    };
  }
  if (priority === 'archived') {
    return {
      ...base,
      background: 'transparent',
      opacity: 0.72,
    };
  }
  return base;
}
