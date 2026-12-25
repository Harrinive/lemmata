import type { CSSProperties } from 'react';

export const EASE_OUT_EXPO = 'cubic-bezier(0.16, 1, 0.3, 1)';
export const EASE_STANDARD = 'cubic-bezier(0.2, 0, 0, 1)';
export const DUR_FAST = '160ms';
export const DUR_BASE = '200ms';
export const DUR_ENTER = '220ms';

export const CARD_SHADOW =
  '0 1px 2px rgba(0, 0, 0, 0.08), 0 1px 3px rgba(0, 0, 0, 0.04)';
export const CARD_SHADOW_CORE =
  '0 2px 6px rgba(0, 0, 0, 0.12), 0 1px 2px rgba(0, 0, 0, 0.05)';

export const PANEL_STYLE: CSSProperties = {
  width: '100%',
  maxWidth: '100%',
  boxSizing: 'border-box',
  padding:
    '10px var(--frame-trail, var(--pad, 10px)) var(--pad, 14px) var(--frame-lead, var(--pad, 10px))',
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
  fontSize: 10.5,
  fontWeight: 600,
  letterSpacing: '0.05em',
  textTransform: 'uppercase',
  color: 'var(--fg-2)',
  lineHeight: 1.2,
  whiteSpace: 'nowrap',
  overflow: 'hidden',
  textOverflow: 'ellipsis',
};

export const GROUP_HEADER_ROW_STYLE: CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 6,
  padding: '2px 2px 1px 2px',
  minWidth: 0,
};

export const GROUP_HEADER_RULE_STYLE: CSSProperties = {
  flex: 1,
  minWidth: 8,
  height: 1,
  background: 'var(--line)',
};

export const GROUP_COUNT_PILL_STYLE: CSSProperties = {
  display: 'inline-flex',
  alignItems: 'center',
  justifyContent: 'center',
  flex: 'none',
  minWidth: 18,
  height: 16,
  padding: '0 5px',
  borderRadius: 99,
  background: 'color-mix(in srgb, var(--fg-2) 10%, var(--bg-1))',
  border: '1px solid color-mix(in srgb, var(--fg-2) 18%, transparent)',
  color: 'var(--fg-2)',
  fontSize: 10,
  fontWeight: 600,
  lineHeight: 1,
  ...TABULAR_NUMS,
};

export const PANEL_H1_STYLE: CSSProperties = {
  margin: 0,
  fontSize: 14,
  fontWeight: 600,
  letterSpacing: '-0.01em',
  lineHeight: 1.25,
  color: 'var(--fg-strong, var(--fg-1))',
};

export const SUBTLE_META_STYLE: CSSProperties = {
  fontSize: 11.5,
  color: 'var(--fg-2)',
  lineHeight: 1.35,
  fontVariantNumeric: 'tabular-nums',
};

export type TonalPillKind = 'ok' | 'warn' | 'danger' | 'brand' | 'neutral';

export const BADGE_PILL_STYLE: CSSProperties = {
  display: 'inline-flex',
  alignItems: 'center',
  gap: 4,
  flex: 'none',
  fontSize: 10.5,
  fontWeight: 500,
  lineHeight: 1.2,
  letterSpacing: '0.005em',
  padding: '1.5px 7px',
  borderRadius: 99,
  border: '1px solid var(--line)',
  background: 'color-mix(in srgb, var(--fg-2) 9%, var(--bg-1))',
  color: 'var(--fg-2)',
  fontVariantNumeric: 'tabular-nums',
};

export function statusPillStyle(
  tone: TonalPillKind,
  extra?: CSSProperties,
): CSSProperties {
  if (tone === 'ok') {
    return {
      ...BADGE_PILL_STYLE,
      background: 'color-mix(in srgb, var(--ok) 13%, var(--bg-1))',
      borderColor: 'color-mix(in srgb, var(--ok) 36%, transparent)',
      color: 'color-mix(in srgb, var(--ok) 58%, var(--fg-1))',
      ...extra,
    };
  }
  if (tone === 'warn') {
    return {
      ...BADGE_PILL_STYLE,
      background: 'color-mix(in srgb, var(--warn) 14%, var(--bg-1))',
      borderColor: 'color-mix(in srgb, var(--warn) 38%, transparent)',
      color: 'color-mix(in srgb, var(--warn) 56%, var(--fg-1))',
      ...extra,
    };
  }
  if (tone === 'danger') {
    return {
      ...BADGE_PILL_STYLE,
      background: 'color-mix(in srgb, var(--danger) 14%, var(--bg-1))',
      borderColor: 'color-mix(in srgb, var(--danger) 38%, transparent)',
      color: 'color-mix(in srgb, var(--danger) 58%, var(--fg-1))',
      ...extra,
    };
  }
  if (tone === 'brand') {
    return {
      ...BADGE_PILL_STYLE,
      background: 'color-mix(in srgb, var(--brand) 14%, var(--bg-1))',
      borderColor: 'color-mix(in srgb, var(--brand) 42%, transparent)',
      color: 'color-mix(in srgb, var(--brand) 58%, var(--fg-1))',
      ...extra,
    };
  }
  return {
    ...BADGE_PILL_STYLE,
    background: 'color-mix(in srgb, var(--fg-2) 10%, var(--bg-1))',
    borderColor: 'color-mix(in srgb, var(--fg-2) 22%, transparent)',
    color: 'var(--fg-2)',
    ...extra,
  };
}

export const ELEVATED_CARD_STYLE: CSSProperties = {
  background: 'var(--bg-1)',
  border: '1px solid var(--line)',
  borderRadius: 'var(--r-md, 9px)',
  boxShadow: CARD_SHADOW,
  boxSizing: 'border-box',
  minWidth: 0,
};

export function attentionCardStyle(
  tone: TonalPillKind,
  extra?: CSSProperties,
): CSSProperties {
  if (tone === 'neutral') {
    return {
      ...ELEVATED_CARD_STYLE,
      background: 'color-mix(in srgb, var(--bg-2) 55%, var(--bg-1))',
      borderColor: 'var(--line)',
      ...extra,
    };
  }
  const token =
    tone === 'ok'
      ? 'var(--ok)'
      : tone === 'warn'
        ? 'var(--warn)'
        : tone === 'danger'
          ? 'var(--danger)'
          : 'var(--brand)';
  return {
    ...ELEVATED_CARD_STYLE,
    background: `color-mix(in srgb, ${token} 6%, var(--bg-1))`,
    borderColor: `color-mix(in srgb, ${token} 36%, var(--line))`,
    borderLeft: `3px solid ${token}`,
    ...extra,
  };
}

export const OPEN_WORKBENCH_BTN_STYLE: CSSProperties = {
  width: '100%',
  height: 'var(--ctl-sm, 30px)',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  gap: 6,
  padding: '0 10px',
  borderRadius: 'var(--r-md, 8px)',
  border: '1px solid color-mix(in srgb, var(--brand) 34%, var(--line))',
  background: 'color-mix(in srgb, var(--brand) 10%, var(--bg-1))',
  color: 'var(--fg-strong, var(--fg-1))',
  boxShadow: '0 1px 2px rgba(0, 0, 0, 0.06)',
  font: 'inherit',
  fontSize: 12,
  fontWeight: 600,
  letterSpacing: '-0.005em',
  lineHeight: 1,
  whiteSpace: 'nowrap',
  cursor: 'pointer',
  boxSizing: 'border-box',
};

export function filterChipStyle(active: boolean, extra?: CSSProperties): CSSProperties {
  return {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    padding: '2px 8px',
    borderRadius: 99,
    fontSize: 10.5,
    lineHeight: 1.3,
    fontWeight: active ? 600 : 500,
    background: active
      ? 'color-mix(in srgb, var(--brand) 14%, var(--bg-1))'
      : 'var(--bg-1)',
    border: active
      ? '1px solid color-mix(in srgb, var(--brand) 48%, transparent)'
      : '1px solid var(--line)',
    boxShadow: 'none',
    color: active ? 'color-mix(in srgb, var(--brand) 58%, var(--fg-1))' : 'var(--fg-2)',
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
    return statusPillStyle('brand', { fontWeight: 600 });
  }
  if (priority === 'archived') {
    return {
      ...BADGE_PILL_STYLE,
      borderColor: 'color-mix(in srgb, var(--fg-2) 22%, transparent)',
      background: 'transparent',
      color: 'var(--fg-2)',
    };
  }
  return statusPillStyle('neutral');
}

export function priorityRowStyle(priority: ClaimPriority): CSSProperties {
  const base: CSSProperties = {
    ...ELEVATED_CARD_STYLE,
    width: '100%',
    padding: '8px 10px',
    display: 'flex',
    flexDirection: 'column',
    gap: 5,
    textAlign: 'left',
    font: 'inherit',
    cursor: 'pointer',
  };
  if (priority === 'core') {
    return {
      ...base,
      background: 'color-mix(in srgb, var(--brand) 7%, var(--bg-1))',
      borderColor: 'color-mix(in srgb, var(--brand) 42%, var(--line))',
      borderLeft: '3px solid var(--brand)',
      boxShadow: CARD_SHADOW_CORE,
    };
  }
  if (priority === 'archived') {
    return {
      ...base,
      background: 'color-mix(in srgb, var(--bg-2) 55%, var(--bg-0, transparent))',
      borderColor: 'color-mix(in srgb, var(--line) 85%, transparent)',
      boxShadow: 'none',
      opacity: 0.88,
    };
  }
  return base;
}

export const SHARED_PANEL_CSS = `
@keyframes lemmataItemEnter {
  from {
    opacity: 0;
    transform: translateY(4px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
@keyframes lemmataDisclosureEnter {
  from {
    opacity: 0;
    transform: translateY(-4px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
@keyframes lemmataBannerEnter {
  from {
    opacity: 0;
    transform: translateY(-3px) scale(0.99);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}
@keyframes lemmataDotPulse {
  0%, 100% {
    box-shadow: 0 0 0 0 color-mix(in srgb, var(--brand) 46%, transparent);
  }
  50% {
    box-shadow: 0 0 0 4px color-mix(in srgb, var(--brand) 0%, transparent);
  }
}
@keyframes lemmataPulseSlide {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(300%);
  }
}
@keyframes lemmataSpin {
  to {
    transform: rotate(360deg);
  }
}
@keyframes lemmataSkeletonPulse {
  0%, 100% {
    opacity: 0.55;
  }
  50% {
    opacity: 0.9;
  }
}

::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}
::-webkit-scrollbar-track {
  background: transparent;
}
::-webkit-scrollbar-thumb {
  background: color-mix(in srgb, var(--fg-2) 22%, transparent);
  border-radius: 99px;
}
::-webkit-scrollbar-thumb:hover {
  background: color-mix(in srgb, var(--fg-2) 38%, transparent);
}

.lemmata-list-item {
  animation: lemmataItemEnter 200ms ${EASE_OUT_EXPO} both;
  animation-delay: calc(min(var(--item-idx, 0), 8) * 20ms);
}

.lemmata-attention-card {
  animation: lemmataBannerEnter 200ms ${EASE_OUT_EXPO} both;
  transition:
    border-color 180ms ${EASE_OUT_EXPO},
    background-color 180ms ${EASE_OUT_EXPO},
    box-shadow 180ms ${EASE_OUT_EXPO};
}

.lemmata-disclosure-body {
  animation: lemmataDisclosureEnter 190ms ${EASE_OUT_EXPO} both;
}

.lemmata-claim-row,
.lemmata-study-row {
  transition:
    transform 180ms ${EASE_OUT_EXPO},
    background-color 180ms ${EASE_OUT_EXPO},
    border-color 180ms ${EASE_OUT_EXPO},
    box-shadow 180ms ${EASE_OUT_EXPO},
    opacity 180ms ease;
  will-change: transform;
}

.lemmata-claim-row:hover,
.lemmata-study-row:hover {
  transform: translateY(-1px);
  background: color-mix(in srgb, var(--fg-1) 4%, var(--bg-1)) !important;
  border-color: color-mix(in srgb, var(--brand) 44%, var(--line-strong, var(--line))) !important;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12), 0 1px 3px rgba(0, 0, 0, 0.06) !important;
}

[data-priority="core"] .lemmata-claim-row:hover,
.lemmata-study-row[data-running="true"]:hover {
  background: color-mix(in srgb, var(--brand) 12%, var(--bg-1)) !important;
  border-color: color-mix(in srgb, var(--brand) 65%, var(--line)) !important;
  border-left-color: var(--brand) !important;
  box-shadow: 0 5px 14px color-mix(in srgb, var(--brand) 14%, rgba(0, 0, 0, 0.12)) !important;
}

[data-priority="archived"] .lemmata-claim-row:hover {
  background: color-mix(in srgb, var(--bg-2) 80%, var(--bg-1)) !important;
  border-color: var(--line-strong, var(--line)) !important;
  opacity: 0.96 !important;
}

.lemmata-claim-row:active,
.lemmata-study-row:active {
  transform: translateY(0) scale(0.992);
  transition-duration: 90ms;
}

.lemmata-claim-row:focus-visible,
.lemmata-study-row:focus-visible {
  outline: none;
  border-color: var(--brand) !important;
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--brand) 45%, transparent), 0 2px 6px rgba(0, 0, 0, 0.10) !important;
}

[data-priority="core"] .lemmata-claim-row:focus-visible,
.lemmata-study-row[data-running="true"]:focus-visible {
  border-left-color: var(--brand) !important;
}

.lemmata-open-wb-btn {
  transition:
    transform 180ms ${EASE_OUT_EXPO},
    background-color 180ms ${EASE_OUT_EXPO},
    border-color 180ms ${EASE_OUT_EXPO},
    box-shadow 180ms ${EASE_OUT_EXPO},
    color 180ms ease;
}

.lemmata-open-wb-btn:hover {
  transform: translateY(-1px);
  background: color-mix(in srgb, var(--brand) 16%, var(--bg-1)) !important;
  border-color: color-mix(in srgb, var(--brand) 60%, var(--line)) !important;
  box-shadow: 0 4px 12px color-mix(in srgb, var(--brand) 16%, rgba(0, 0, 0, 0.08)) !important;
}

.lemmata-open-wb-btn:active {
  transform: translateY(0) scale(0.985);
  transition-duration: 90ms;
}

.lemmata-open-wb-btn:focus-visible {
  outline: none;
  border-color: var(--brand) !important;
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--brand) 45%, transparent) !important;
}

.lemmata-open-wb-icon {
  color: var(--brand);
  transition: transform 180ms ${EASE_OUT_EXPO};
}

.lemmata-open-wb-arrow {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--fg-2);
  transition:
    transform 180ms ${EASE_OUT_EXPO},
    color 180ms ease;
}

.lemmata-open-wb-btn:hover .lemmata-open-wb-arrow,
.lemmata-open-wb-btn:focus-visible .lemmata-open-wb-arrow {
  transform: translateX(2px);
  color: var(--brand);
}

.lemmata-chip,
.lemmata-action-btn {
  appearance: none;
  -webkit-appearance: none;
  transition:
    transform 160ms ${EASE_OUT_EXPO},
    background-color 160ms ${EASE_OUT_EXPO},
    border-color 160ms ${EASE_OUT_EXPO},
    color 160ms ease,
    opacity 160ms ease;
}

.lemmata-action-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  border-radius: var(--r-sm, 6px);
  border: 1px solid var(--line-strong, var(--line));
  background: var(--bg-1);
  color: var(--fg-1);
  font: inherit;
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
}

.lemmata-action-btn:hover:not(:disabled) {
  background: color-mix(in srgb, var(--fg-1) 6%, var(--bg-1));
  border-color: color-mix(in srgb, var(--fg-1) 22%, var(--line));
}

.lemmata-action-btn.primary {
  background: color-mix(in srgb, var(--brand) 16%, var(--bg-1));
  border-color: color-mix(in srgb, var(--brand) 52%, transparent);
  color: color-mix(in srgb, var(--brand) 56%, var(--fg-1));
  font-weight: 600;
}

.lemmata-action-btn.primary:hover:not(:disabled) {
  background: color-mix(in srgb, var(--brand) 23%, var(--bg-1));
  border-color: var(--brand);
}

.lemmata-action-btn:disabled,
.lemmata-icon-btn:disabled {
  opacity: 0.52;
  cursor: default;
}

.lemmata-chip:hover:not(:disabled) {
  background: color-mix(in srgb, var(--brand) 12%, var(--bg-1)) !important;
  border-color: color-mix(in srgb, var(--brand) 46%, var(--line)) !important;
  color: var(--fg-strong, var(--fg-1)) !important;
}

.lemmata-chip:active:not(:disabled),
.lemmata-action-btn:active:not(:disabled) {
  transform: scale(0.97);
  transition-duration: 80ms;
}

.lemmata-chip:focus-visible,
.lemmata-action-btn:focus-visible,
.lemmata-icon-btn:focus-visible,
.lemmata-disclosure-btn:focus-visible,
.lemmata-sub-row:focus-visible {
  outline: 1.5px solid var(--brand);
  outline-offset: 1px;
}

.lemmata-icon-btn {
  appearance: none;
  -webkit-appearance: none;
  border: 1px solid transparent !important;
  background: transparent !important;
  padding: 0 !important;
  cursor: pointer;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  border-radius: var(--r-sm, 6px) !important;
  transition:
    transform 160ms ${EASE_OUT_EXPO},
    background-color 160ms ${EASE_OUT_EXPO},
    border-color 160ms ${EASE_OUT_EXPO},
    color 160ms ease;
}

.lemmata-icon-btn:hover:not(:disabled) {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 7%, transparent)) !important;
  border-color: var(--line) !important;
  color: var(--fg-strong, var(--fg-1)) !important;
}

.lemmata-icon-btn:active:not(:disabled) {
  transform: scale(0.94);
  transition-duration: 80ms;
}

.lemmata-spin {
  animation: lemmataSpin 750ms linear infinite;
}

.lemmata-disclosure-btn {
  border-radius: var(--r-sm, 6px);
  transition:
    background-color 160ms ${EASE_OUT_EXPO},
    color 160ms ease;
}

.lemmata-disclosure-btn:hover {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 5%, transparent)) !important;
}

.lemmata-chevron {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: var(--fg-2);
  transition: transform 180ms ${EASE_OUT_EXPO}, color 160ms ease;
}

.lemmata-chevron[data-open="true"] {
  transform: rotate(90deg);
  color: var(--fg-1);
}

.lemmata-sub-row {
  border-radius: var(--r-sm, 6px);
  transition:
    background-color 160ms ${EASE_OUT_EXPO},
    color 160ms ease,
    transform 160ms ${EASE_OUT_EXPO};
}

.lemmata-sub-row:hover {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 6%, transparent)) !important;
}

.lemmata-sub-row:active {
  transform: scale(0.99);
  transition-duration: 80ms;
}

.lemmata-dot-pulse {
  border-radius: 50%;
  animation: lemmataDotPulse 1.8s ease-in-out infinite;
}

.lemmata-progress-fill {
  height: 100%;
  background: var(--brand);
  border-radius: 99px;
  transition: width 360ms ${EASE_OUT_EXPO};
}

.lemmata-progress-indeterminate {
  width: 34%;
  height: 100%;
  border-radius: 99px;
  background: var(--brand);
  animation: lemmataPulseSlide 1.45s ease-in-out infinite;
}

.lemmata-skeleton-bar {
  border-radius: 99px;
  background: color-mix(in srgb, var(--fg-2) 14%, var(--bg-2));
  animation: lemmataSkeletonPulse 1.4s ease-in-out infinite;
}

@media (prefers-reduced-motion: reduce) {
  .lemmata-list-item,
  .lemmata-attention-card,
  .lemmata-disclosure-body,
  .lemmata-dot-pulse,
  .lemmata-spin,
  .lemmata-skeleton-bar {
    animation: none !important;
  }
  .lemmata-claim-row,
  .lemmata-study-row,
  .lemmata-open-wb-btn,
  .lemmata-open-wb-icon,
  .lemmata-open-wb-arrow,
  .lemmata-chip,
  .lemmata-action-btn,
  .lemmata-icon-btn,
  .lemmata-disclosure-btn,
  .lemmata-chevron,
  .lemmata-sub-row,
  .lemmata-progress-fill {
    transition: none !important;
  }
  .lemmata-claim-row:hover,
  .lemmata-study-row:hover,
  .lemmata-claim-row:active,
  .lemmata-study-row:active,
  .lemmata-open-wb-btn:hover,
  .lemmata-open-wb-btn:active,
  .lemmata-open-wb-btn:hover .lemmata-open-wb-arrow,
  .lemmata-open-wb-btn:focus-visible .lemmata-open-wb-arrow,
  .lemmata-chip:active,
  .lemmata-action-btn:active,
  .lemmata-icon-btn:active,
  .lemmata-sub-row:active {
    transform: none !important;
  }
  .lemmata-progress-indeterminate {
    width: 100%;
    animation: none !important;
    opacity: 0.7;
  }
}
`;
