import type { CSSProperties } from 'react';

export const EASE_OUT_EXPO = 'cubic-bezier(0.16, 1, 0.3, 1)';
export const EASE_STANDARD = 'cubic-bezier(0.2, 0, 0, 1)';
export const DUR_FAST = '140ms';
export const DUR_BASE = '180ms';
export const DUR_ENTER = '200ms';

export const MONO_FONT_FAMILY =
  'var(--font-mono, ui-monospace, "SF Mono", Menlo, monospace)';

export const PANEL_STYLE: CSSProperties = {
  width: '100%',
  maxWidth: '100%',
  boxSizing: 'border-box',
  fontFamily: 'var(--font, inherit)',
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

export const MONO_META_STYLE: CSSProperties = {
  fontFamily: MONO_FONT_FAMILY,
  fontSize: 10.5,
  fontWeight: 500,
  color: 'var(--fg-2)',
  lineHeight: 1.25,
  ...TABULAR_NUMS,
};

export const HEADER_ROW_STYLE: CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  gap: 6,
  minWidth: 0,
  paddingBottom: 6,
  borderBottom: '1px solid var(--line)',
};

export const HEADER_SUMMARY_STYLE: CSSProperties = {
  fontSize: 11.5,
  color: 'var(--fg-2)',
  lineHeight: 1.25,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  minWidth: 0,
  flex: 1,
  ...TABULAR_NUMS,
};

export const HEADER_COUNT_LEAD_STYLE: CSSProperties = {
  fontWeight: 600,
  color: 'var(--fg-strong, var(--fg-1))',
};

export const QUIET_LAUNCHER_BTN_STYLE: CSSProperties = {
  height: 24,
  display: 'inline-flex',
  alignItems: 'center',
  justifyContent: 'center',
  gap: 4,
  padding: '0 7px',
  borderRadius: 'var(--r-sm, 6px)',
  border: '1px solid var(--line-strong, var(--line))',
  background: 'var(--bg-1)',
  color: 'var(--fg-1)',
  boxShadow: 'none',
  font: 'inherit',
  fontSize: 11,
  fontWeight: 500,
  letterSpacing: '-0.005em',
  lineHeight: 1,
  whiteSpace: 'nowrap',
  cursor: 'pointer',
  boxSizing: 'border-box',
  flex: 'none',
};

export const SECTION_HEADING_STYLE: CSSProperties = {
  margin: 0,
  fontSize: 10,
  fontWeight: 600,
  letterSpacing: '0.055em',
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
  justifyContent: 'space-between',
  gap: 6,
  padding: '2px 2px 0 2px',
  minWidth: 0,
};

export const GROUP_COUNT_STYLE: CSSProperties = {
  flex: 'none',
  fontFamily: MONO_FONT_FAMILY,
  fontSize: 10,
  fontWeight: 500,
  color: 'var(--fg-2)',
  lineHeight: 1.2,
  ...TABULAR_NUMS,
};

export const SUBTLE_META_STYLE: CSSProperties = {
  fontSize: 11,
  color: 'var(--fg-2)',
  lineHeight: 1.35,
  fontVariantNumeric: 'tabular-nums',
};

export const GROUP_LIST_CONTAINER_STYLE: CSSProperties = {
  background: 'var(--bg-1)',
  border: '1px solid var(--line)',
  borderRadius: 'var(--r-md, 10px)',
  overflow: 'hidden',
  boxShadow: 'none',
  boxSizing: 'border-box',
  minWidth: 0,
  display: 'flex',
  flexDirection: 'column',
};

export const FLAT_ROW_STYLE: CSSProperties = {
  position: 'relative',
  width: '100%',
  padding: '8px 10px',
  margin: 0,
  border: 0,
  borderRadius: 0,
  background: 'transparent',
  boxShadow: 'none',
  display: 'flex',
  flexDirection: 'column',
  gap: 4,
  textAlign: 'left',
  font: 'inherit',
  fontFamily: 'var(--font, inherit)',
  color: 'var(--fg-1)',
  cursor: 'pointer',
  boxSizing: 'border-box',
  minWidth: 0,
};

export type SemanticTone = 'ok' | 'warn' | 'danger' | 'brand' | 'neutral';

export function statusTextColor(tone: SemanticTone): string {
  if (tone === 'ok') return 'color-mix(in srgb, var(--ok) 68%, var(--fg-1))';
  if (tone === 'warn') return 'color-mix(in srgb, var(--warn) 66%, var(--fg-1))';
  if (tone === 'danger') return 'color-mix(in srgb, var(--danger) 68%, var(--fg-1))';
  if (tone === 'brand') return 'color-mix(in srgb, var(--brand) 70%, var(--fg-1))';
  return 'var(--fg-2)';
}

export function statusTextStyle(
  tone: SemanticTone,
  extra?: CSSProperties,
): CSSProperties {
  return {
    fontSize: 10.5,
    fontWeight: 500,
    lineHeight: 1.25,
    color: statusTextColor(tone),
    flex: 'none',
    whiteSpace: 'nowrap',
    ...TABULAR_NUMS,
    ...extra,
  };
}

export function attentionCardStyle(
  tone: SemanticTone,
  extra?: CSSProperties,
): CSSProperties {
  const base: CSSProperties = {
    borderRadius: 'var(--r-md, 10px)',
    boxShadow: 'none',
    boxSizing: 'border-box',
    minWidth: 0,
  };
  if (tone === 'neutral') {
    return {
      ...base,
      background: 'var(--bg-1)',
      border: '1px solid var(--line)',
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
    ...base,
    background: `color-mix(in srgb, ${token} 6.5%, var(--bg-1))`,
    border: `1px solid color-mix(in srgb, ${token} 28%, var(--line))`,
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

export const SHARED_PANEL_CSS = `
@keyframes lemmataItemEnter {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}
@keyframes lemmataDisclosureEnter {
  from {
    opacity: 0;
    transform: translateY(-2px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
@keyframes lemmataBannerEnter {
  from {
    opacity: 0;
    transform: translateY(-2px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
@keyframes lemmataDotPulse {
  0%, 100% {
    box-shadow: 0 0 0 0 color-mix(in srgb, var(--brand) 46%, transparent);
  }
  50% {
    box-shadow: 0 0 0 3.5px color-mix(in srgb, var(--brand) 0%, transparent);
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
    opacity: 0.5;
  }
  50% {
    opacity: 0.85;
  }
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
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
  animation: lemmataItemEnter 160ms ${EASE_OUT_EXPO} both;
  animation-delay: calc(min(var(--item-idx, 0), 8) * 14ms);
}

.lemmata-list-group > .lemmata-list-item + .lemmata-list-item {
  border-top: 1px solid var(--line);
}

.lemmata-attention-card {
  animation: lemmataBannerEnter 160ms ${EASE_OUT_EXPO} both;
  transition:
    border-color 140ms ease,
    background-color 140ms ease;
}

.lemmata-disclosure-body {
  animation: lemmataDisclosureEnter 160ms ${EASE_OUT_EXPO} both;
}

.lemmata-claim-row,
.lemmata-study-row {
  appearance: none;
  -webkit-appearance: none;
  position: relative;
  transition:
    background-color 140ms ease,
    color 140ms ease,
    opacity 140ms ease;
}

.lemmata-claim-row:hover,
.lemmata-study-row:hover {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 5%, transparent)) !important;
}

.lemmata-claim-row:active,
.lemmata-study-row:active {
  background: var(--active, color-mix(in srgb, var(--fg-1) 9%, transparent)) !important;
}

.lemmata-claim-row:focus-visible,
.lemmata-study-row:focus-visible {
  outline: none;
  box-shadow: inset 0 0 0 1.5px var(--brand) !important;
}

[data-priority="core"] .lemmata-claim-row::before,
.lemmata-study-row[data-running="true"]::before {
  content: '';
  position: absolute;
  left: 0;
  top: 6px;
  bottom: 6px;
  width: 2px;
  border-radius: 2px;
  background: var(--brand);
  pointer-events: none;
}

.lemmata-archived-group {
  background: transparent !important;
  border: 1px dashed color-mix(in srgb, var(--fg-2) 38%, transparent) !important;
}

.lemmata-archived-group > .lemmata-list-item + .lemmata-list-item {
  border-top: 1px dashed color-mix(in srgb, var(--fg-2) 30%, transparent);
}

[data-priority="archived"] .lemmata-claim-row {
  opacity: 0.78;
}

[data-priority="archived"] .lemmata-claim-row:hover,
[data-priority="archived"] .lemmata-claim-row:focus-visible,
[data-priority="archived"][data-selected="true"] .lemmata-claim-row {
  opacity: 1;
}

.lemmata-archived-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: transparent;
  border: 1.5px solid color-mix(in srgb, var(--fg-2) 65%, transparent);
  box-sizing: border-box;
}

[data-status="refuted"] .lemmata-archived-dot {
  border-color: color-mix(in srgb, var(--danger) 58%, var(--fg-2));
}

.lemmata-archived-pill {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 0.5px 4.5px;
  border-radius: 3px;
  border: 1px dashed color-mix(in srgb, var(--fg-2) 45%, transparent);
  color: var(--fg-2);
  font-size: 9px;
  font-weight: 600;
  letter-spacing: 0.045em;
  text-transform: uppercase;
  line-height: 1.3;
  white-space: nowrap;
  flex: none;
}

.lemmata-archived-title {
  font-style: italic;
  font-weight: 400;
  color: var(--fg-2);
  text-decoration: line-through;
  text-decoration-color: color-mix(in srgb, var(--fg-2) 55%, transparent);
  text-decoration-thickness: 1px;
  transition: color 140ms ease;
}

[data-priority="archived"] .lemmata-claim-row:hover .lemmata-archived-title,
[data-priority="archived"] .lemmata-claim-row:focus-visible .lemmata-archived-title,
[data-priority="archived"][data-selected="true"] .lemmata-archived-title {
  font-style: normal;
  color: var(--fg-1);
  text-decoration: none;
}

[data-priority="archived"] .lemmata-archived-status {
  color: var(--fg-2) !important;
  opacity: 0.82;
}

.lemmata-open-wb-btn {
  appearance: none;
  -webkit-appearance: none;
  transition:
    background-color 140ms ease,
    border-color 140ms ease,
    color 140ms ease;
}

.lemmata-open-wb-btn:hover {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 6%, var(--bg-1))) !important;
  color: var(--fg-strong, var(--fg-1)) !important;
}

.lemmata-open-wb-btn:active {
  background: var(--active, color-mix(in srgb, var(--fg-1) 10%, var(--bg-1))) !important;
}

.lemmata-open-wb-btn:focus-visible {
  outline: 1.5px solid var(--brand);
  outline-offset: 1px;
}

.lemmata-open-wb-arrow {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--fg-2);
  transition: color 140ms ease;
}

.lemmata-open-wb-btn:hover .lemmata-open-wb-arrow,
.lemmata-open-wb-btn:focus-visible .lemmata-open-wb-arrow {
  color: var(--fg-strong, var(--fg-1));
}

.lemmata-action-btn {
  appearance: none;
  -webkit-appearance: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  border-radius: var(--r-sm, 6px);
  border: 1px solid var(--line-strong, var(--line));
  background: var(--bg-1);
  color: var(--fg-1);
  box-shadow: none;
  font: inherit;
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color 140ms ease,
    border-color 140ms ease,
    color 140ms ease,
    opacity 140ms ease;
}

.lemmata-action-btn:hover:not(:disabled) {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 6%, var(--bg-1)));
  color: var(--fg-strong, var(--fg-1));
}

.lemmata-action-btn:active:not(:disabled) {
  background: var(--active, color-mix(in srgb, var(--fg-1) 10%, var(--bg-1)));
}

.lemmata-action-btn.primary {
  background: color-mix(in srgb, var(--brand) 14%, var(--bg-1));
  border-color: color-mix(in srgb, var(--brand) 44%, var(--line));
  color: color-mix(in srgb, var(--brand) 70%, var(--fg-1));
  font-weight: 600;
}

.lemmata-action-btn.primary:hover:not(:disabled) {
  background: color-mix(in srgb, var(--brand) 21%, var(--bg-1));
  border-color: color-mix(in srgb, var(--brand) 62%, var(--line));
}

.lemmata-action-btn:disabled,
.lemmata-icon-btn:disabled {
  opacity: 0.52;
  cursor: default;
}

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
    background-color 140ms ease,
    border-color 140ms ease,
    color 140ms ease;
}

.lemmata-icon-btn:hover:not(:disabled) {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 6%, transparent)) !important;
  border-color: var(--line) !important;
  color: var(--fg-strong, var(--fg-1)) !important;
}

.lemmata-icon-btn:active:not(:disabled) {
  background: var(--active, color-mix(in srgb, var(--fg-1) 10%, transparent)) !important;
}

.lemmata-spin {
  animation: lemmataSpin 750ms linear infinite;
}

.lemmata-disclosure-btn {
  appearance: none;
  -webkit-appearance: none;
  border-radius: var(--r-sm, 6px);
  transition:
    background-color 140ms ease,
    color 140ms ease;
}

.lemmata-disclosure-btn:hover {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 5%, transparent)) !important;
  color: var(--fg-1) !important;
}

.lemmata-chevron {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: var(--fg-2);
  transition: transform 160ms ${EASE_OUT_EXPO}, color 140ms ease;
}

.lemmata-chevron[data-open="true"] {
  transform: rotate(90deg);
  color: var(--fg-1);
}

.lemmata-sub-row {
  appearance: none;
  -webkit-appearance: none;
  border-radius: var(--r-sm, 6px);
  transition:
    background-color 140ms ease,
    color 140ms ease;
}

.lemmata-sub-row:hover {
  background: var(--hover, color-mix(in srgb, var(--fg-1) 6%, transparent)) !important;
}

.lemmata-dot-pulse {
  border-radius: 50%;
  animation: lemmataDotPulse 1.8s ease-in-out infinite;
}

.lemmata-progress-fill {
  height: 100%;
  background: var(--brand);
  border-radius: 99px;
  transition: width 320ms ${EASE_OUT_EXPO};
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
  .lemmata-archived-title,
  .lemmata-open-wb-btn,
  .lemmata-open-wb-arrow,
  .lemmata-action-btn,
  .lemmata-icon-btn,
  .lemmata-disclosure-btn,
  .lemmata-chevron,
  .lemmata-sub-row,
  .lemmata-progress-fill {
    transition: none !important;
  }
  .lemmata-progress-indeterminate {
    width: 100%;
    animation: none !important;
    opacity: 0.7;
  }
}
`;
