import type { CSSProperties } from 'react';

export const PANEL_STYLE: CSSProperties = {
  width: '100%',
  maxWidth: '100%',
  boxSizing: 'border-box',
  padding:
    'var(--gap, 10px) var(--frame-trail, var(--pad, 10px)) var(--pad, 14px) var(--frame-lead, var(--pad, 10px))',
  display: 'flex',
  flexDirection: 'column',
  gap: '12px',
  minWidth: 0,
  overflowX: 'hidden',
};

export const TABULAR_NUMS: CSSProperties = {
  fontVariantNumeric: 'tabular-nums',
};

export const SR_ONLY_STYLE: CSSProperties = {
  position: 'absolute',
  width: 1,
  height: 1,
  padding: 0,
  margin: -1,
  overflow: 'hidden',
  clip: 'rect(0, 0, 0, 0)',
  whiteSpace: 'nowrap',
  border: 0,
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
  gap: 5,
  flex: 'none',
  fontSize: 11,
  fontWeight: 500,
  lineHeight: 1.2,
  padding: '2px 7px',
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

export const FULL_WIDTH_INPUT_STYLE: CSSProperties = {
  width: '100%',
  maxWidth: '100%',
  boxSizing: 'border-box',
  padding: '6px 9px',
  fontSize: 12,
  borderRadius: 'var(--r-sm, 6px)',
  border: '1px solid var(--line-strong, var(--line))',
  background: 'var(--input-bg, var(--bg-1))',
  color: 'var(--fg-1)',
};

export function filterChipStyle(active: boolean, extra?: CSSProperties): CSSProperties {
  return {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 5,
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

export const SEGMENTED_GROUP_STYLE: CSSProperties = {
  display: 'inline-flex',
  alignItems: 'center',
  gap: 2,
  padding: 2,
  borderRadius: 'var(--r-sm, 6px)',
  border: '1px solid var(--line)',
  background: 'var(--bg-1)',
};

export function segmentedBtnStyle(active: boolean): CSSProperties {
  return {
    border: 0,
    borderRadius: 'var(--r-sm, 4px)',
    padding: '3px 8px',
    font: 'inherit',
    fontSize: 11.5,
    lineHeight: 1.25,
    fontWeight: active ? 600 : 400,
    background: active ? 'var(--bg-2)' : 'transparent',
    color: active ? 'var(--fg-strong, var(--fg-1))' : 'var(--fg-2)',
    cursor: 'pointer',
  };
}

export const PLOT_THUMB_OUTER_STYLE: CSSProperties = {
  display: 'flex',
  justifyContent: 'center',
  alignItems: 'center',
  width: '100%',
  boxSizing: 'border-box',
  padding: 4,
  borderRadius: 'var(--r-sm, 6px)',
  background: 'var(--bg-2)',
  border: '1px solid var(--line)',
};

export const PLOT_THUMB_INNER_STYLE: CSSProperties = {
  display: 'inline-flex',
  justifyContent: 'center',
  alignItems: 'center',
  width: 'fit-content',
  maxWidth: '100%',
  padding: 4,
  borderRadius: 5,
  background: 'rgba(255, 255, 255, 0.94)',
  border: '1px solid var(--line)',
  boxSizing: 'border-box',
};

export function isZeroElapsed(elapsed?: string | null): boolean {
  const clean = (elapsed ?? '').trim();
  if (!clean) return true;
  return /^0+(?:[-:]0+)*$/.test(clean);
}

export function pluralize(count: number, singular: string, plural?: string): string {
  const form = count === 1 ? singular : (plural ?? `${singular}s`);
  return `${count} ${form}`;
}

export type ClaimPriority = 'core' | 'supporting' | 'exploratory' | 'archived';

export function normalizePriority(raw?: string | null): ClaimPriority {
  const clean = (raw ?? '').trim().toLowerCase();
  if (clean === 'core' || clean === 'supporting' || clean === 'exploratory' || clean === 'archived') {
    return clean;
  }
  return 'supporting';
}

export function formatPriorityLabel(
  priority?: string | null,
  spineOrder?: number | null,
): string {
  const norm = normalizePriority(priority);
  if (norm === 'core') {
    return typeof spineOrder === 'number' && Number.isFinite(spineOrder)
      ? `#${spineOrder} Core`
      : 'Core';
  }
  if (norm === 'exploratory') return 'Side Branch';
  if (norm === 'archived') return 'Archived';
  return 'Supporting';
}

export function priorityChipStyle(priority: ClaimPriority): CSSProperties {
  if (priority === 'core') {
    return {
      ...BADGE_PILL_STYLE,
      fontSize: 10.5,
      fontWeight: 600,
      padding: '1px 6px',
      borderColor: 'var(--brand)',
      background: 'var(--bg-2)',
      color: 'var(--fg-strong, var(--fg-1))',
    };
  }
  if (priority === 'exploratory') {
    return {
      ...BADGE_PILL_STYLE,
      fontSize: 10.5,
      fontWeight: 500,
      padding: '1px 6px',
      borderWidth: '1.5px',
      borderStyle: 'dashed',
      borderColor: 'var(--line-strong, var(--line))',
      background: 'transparent',
      color: 'var(--fg-2)',
    };
  }
  if (priority === 'archived') {
    return {
      ...BADGE_PILL_STYLE,
      fontSize: 10.5,
      fontWeight: 500,
      padding: '1px 6px',
      borderStyle: 'solid',
      borderColor: 'var(--line)',
      backgroundColor: 'transparent',
      backgroundImage:
        'repeating-linear-gradient(-45deg, transparent 0 5px, rgba(128, 136, 152, 0.08) 5px 6.5px)',
      color: 'var(--fg-3, var(--fg-2))',
    };
  }
  return {
    ...BADGE_PILL_STYLE,
    fontSize: 10.5,
    fontWeight: 500,
    padding: '1px 6px',
    color: 'var(--fg-2)',
  };
}

export function priorityCardStyle(
  priority: ClaimPriority,
  opts: { isStale?: boolean; isExpanded: boolean },
): CSSProperties {
  // Zero Color Collision: card borders encode Priority ONLY; epistemic status lives
  // exclusively in the status dot and quiet status label.
  const base: CSSProperties = {
    ...ELEVATED_CARD_STYLE,
    cursor: 'pointer',
    display: 'flex',
    flexDirection: 'column',
    gap: 5,
    padding: '8px 9px',
  };
  if (priority === 'core') {
    return {
      ...base,
      borderWidth: '1.5px',
      borderColor: 'var(--brand)',
    };
  }
  if (priority === 'exploratory') {
    return {
      ...base,
      borderWidth: '2px',
      borderStyle: 'dashed',
      borderColor: 'var(--line-strong, var(--line))',
      background: 'transparent',
      boxShadow: 'none',
    };
  }
  if (priority === 'archived') {
    return {
      ...base,
      borderWidth: '1px',
      borderStyle: 'solid',
      borderColor: 'var(--line)',
      backgroundColor: opts.isExpanded ? 'var(--bg-1, transparent)' : 'transparent',
      backgroundImage:
        'repeating-linear-gradient(-45deg, transparent 0 6px, rgba(128, 136, 152, 0.065) 6px 7.5px)',
      boxShadow: 'none',
    };
  }
  return {
    ...base,
    borderColor: 'var(--line)',
  };
}

export function humanizeKind(kind: string): string {
  const cleaned = kind.replace(/_/g, ' ').trim();
  if (!cleaned) return 'Claim';
  return cleaned
    .split(/\s+/)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}
