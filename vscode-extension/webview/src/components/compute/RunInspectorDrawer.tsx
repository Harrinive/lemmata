import { useEffect, type KeyboardEvent as ReactKeyboardEvent, type PointerEvent as ReactPointerEvent } from 'react';

import {
  basenameOf,
  formatNumber,
  humanizePhysicsKey,
  humanizeRegimeValue,
  rankObservableKeys,
  sanitizeDisplayText,
} from '../../physicsFormat';
import type { StudyDetail, StudyRunRow, WorkbenchTransport } from '../../types';
import { MathText, stripLatexToAccessibleText } from '../MathText';
import { openFigureFile } from '../../transport';

export interface RunRowStatusInfo {
  tone: 'running' | 'planned' | 'pass' | 'warn' | 'fail' | 'unverified';
  label: string;
  spinning: boolean;
}

export function resolveRunRowStatus(
  run: Pick<StudyRunRow, 'status' | 'health'>,
): RunRowStatusInfo {
  const status = (run.status || '').toLowerCase();
  if (status === 'running') {
    return { tone: 'running', label: 'Running', spinning: true };
  }
  if (status === 'planned') {
    return { tone: 'planned', label: 'Planned', spinning: false };
  }
  const h = (run.health || 'unverified').toLowerCase();
  if (h === 'pass') return { tone: 'pass', label: 'Converged', spinning: false };
  if (h === 'warn') return { tone: 'warn', label: 'Warning', spinning: false };
  if (h === 'fail') return { tone: 'fail', label: 'Failed', spinning: false };
  return { tone: 'unverified', label: 'Unverified', spinning: false };
}

export function healthLabel(health?: string | null): string {
  const h = (health || 'unverified').toLowerCase();
  if (h === 'pass') return 'Converged';
  if (h === 'warn') return 'Warning';
  if (h === 'fail') return 'Failed';
  return 'Unverified';
}

export function cleanRunDisplayName(name?: string | null, idx?: number): string {
  const raw = sanitizeDisplayText(name ?? '');
  if (!raw || /^[0-9a-f-]{16,}$/i.test(raw)) {
    return typeof idx === 'number' ? `Run ${idx + 1}` : 'Run';
  }
  if (raw.includes('$')) {
    return raw;
  }
  const cleaned = raw
    .replace(/\bnum\./g, '')
    .replace(/_/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return cleaned || (typeof idx === 'number' ? `Run ${idx + 1}` : 'Run');
}

function formatInspectorParamValue(val: unknown): string {
  if (Array.isArray(val)) {
    const items = val.map((item) =>
      Array.isArray(item)
        ? `[${item.map((sub) => humanizeRegimeValue(sub)).join(', ')}]`
        : typeof item === 'object' && item !== null
          ? JSON.stringify(item)
          : humanizeRegimeValue(item),
    );
    return `[${items.join(', ')}]`;
  }
  if (val !== null && typeof val === 'object') {
    const entries = Object.entries(val as Record<string, unknown>);
    if (entries.length === 0) return '{}';
    return entries.map(([k, v]) => `${k}: ${formatInspectorParamValue(v)}`).join(', ');
  }
  return humanizeRegimeValue(val);
}

function formatDuration(seconds?: number | null): string | null {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds < 0) return null;
  if (seconds < 1) return `${Math.round(seconds * 1000)} ms`;
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  const mins = Math.floor(seconds / 60);
  const rem = Math.round(seconds % 60);
  return `${mins}m ${rem}s`;
}

export interface RunInspectorDrawerProps {
  run: StudyRunRow;
  runIndex: number;
  studyDetail: StudyDetail;
  transport: WorkbenchTransport;
  state?: 'entering' | 'open' | 'closing';
  docked?: boolean;
  width?: number;
  minWidth?: number;
  maxWidth?: number;
  isResizing?: boolean;
  onResizeStart?: (ev: ReactPointerEvent<HTMLDivElement>) => void;
  onResizeKeyDown?: (ev: ReactKeyboardEvent<HTMLDivElement>) => void;
  onClose: () => void;
  onBrowseDataFile?: (path: string) => void;
}

export function RunInspectorDrawer({
  run,
  runIndex,
  studyDetail,
  transport,
  state = 'open',
  docked = true,
  width = 390,
  minWidth = 300,
  maxWidth = 560,
  isResizing = false,
  onResizeStart,
  onResizeKeyDown,
  onClose,
  onBrowseDataFile,
}: RunInspectorDrawerProps) {
  useEffect(() => {
    if (state === 'closing') return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, state]);

  const paramLabels = studyDetail.parameter_labels;
  const obsLabels = studyDetail.observable_labels;

  const physEntries = Object.entries(run.all_params ?? run.params ?? {});
  const numEntries = Object.entries(run.all_numerical ?? run.numerical ?? {});
  const rawObs = run.all_observables ?? run.observables ?? {};
  const obsKeys = rankObservableKeys(Object.keys(rawObs));
  const healthChecks = run.health_checks ?? [];
  const figures = run.figures ?? [];
  const sourceFiles = run.source_files ?? [];
  const claimIds = run.claim_ids ?? [];
  const dataFiles = run.data_files ?? [];
  const runtimeLabel = formatDuration(run.runtime_seconds);
  const displayName = cleanRunDisplayName(run.name, runIndex);

  const runStatusInfo = resolveRunRowStatus(run);
  const rawStatusLower = (run.status || '').toLowerCase();
  const showRawStatus =
    Boolean(run.status) &&
    rawStatusLower !== runStatusInfo.tone &&
    rawStatusLower !== 'success' &&
    rawStatusLower !== runStatusInfo.label.toLowerCase();

  return (
    <>
      {!docked && (
        <div
          className="wb-run-drawer-scrim wb-cm-scrim"
          data-state={state}
          aria-hidden="true"
          onClick={onClose}
        />
      )}
      {docked && (
        <div
          className={`wb-cm-split-sash wb-cm-split-sash-right ${isResizing ? 'is-dragging' : ''}`}
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize run inspector"
          aria-valuenow={width}
          aria-valuemin={minWidth}
          aria-valuemax={maxWidth}
          tabIndex={0}
          onPointerDown={onResizeStart}
          onKeyDown={onResizeKeyDown}
        />
      )}
      <aside
        className={`wb-run-drawer ${
          docked
            ? 'wb-cm-docked-pane wb-cm-docked-right'
            : 'wb-cm-overlay-pane wb-cm-overlay-right'
        }`}
        role="complementary"
        data-testid="run-inspector"
        data-docked={docked ? 'true' : undefined}
        data-overlay={!docked ? 'true' : undefined}
        data-state={state}
        aria-hidden={state === 'closing' ? true : undefined}
        aria-label={`Run details: ${stripLatexToAccessibleText(displayName)}`}
        style={docked ? { width: `${width}px` } : undefined}
      >
        <div className="wb-run-drawer-head">
          <div className="wb-run-drawer-title-block">
            <div className="wb-run-drawer-eyebrow wb-num">
              {runStatusInfo.spinning ? (
                <span className="wb-live-ring wb-live-ring-sm wb-live-ring-running" aria-hidden="true" />
              ) : (
                <span className={`wb-dot wb-dot-health-${runStatusInfo.tone}`} aria-hidden="true" />
              )}
              <span className={`wb-cm-eyebrow-status is-${runStatusInfo.tone}`}>
                {runStatusInfo.label}
              </span>
              {showRawStatus && (
                <>
                  <span className="wb-cm-eyebrow-sep" aria-hidden="true">·</span>
                  <span className="wb-cm-eyebrow-meta">{run.status}</span>
                </>
              )}
              {runtimeLabel && (
                <>
                  <span className="wb-cm-eyebrow-sep" aria-hidden="true">·</span>
                  <span className="wb-cm-eyebrow-meta">{runtimeLabel}</span>
                </>
              )}
            </div>
            <h3 className="wb-run-drawer-title">
              <MathText text={displayName} />
            </h3>
            {run.scientific_intent && (
              <p className="wb-run-drawer-intent">
                <MathText text={sanitizeDisplayText(run.scientific_intent)} />
              </p>
            )}
          </div>
          <button
            type="button"
            className="wb-icon-btn wb-cm-close-btn"
            aria-label="Close run details"
            title="Close Run Inspector"
            onClick={onClose}
          >
            ✕
          </button>
        </div>

        <div className="wb-run-drawer-body">
          {(run.host || run.started_at || run.logic_hash) && (
            <div className="wb-run-meta-strip wb-num">
              {run.host && (
                <span>
                  <span className="wb-muted">Host:</span> {sanitizeDisplayText(run.host)}
                </span>
              )}
              {run.logic_hash && (
                <span>
                  <span className="wb-muted">Solver hash:</span>{' '}
                  <code className="wb-inline-code">{run.logic_hash.slice(0, 10)}</code>
                </span>
              )}
              {run.started_at && (
                <span>
                  <span className="wb-muted">Started:</span> {run.started_at.slice(0, 19).replace('T', ' ')}
                </span>
              )}
            </div>
          )}

          {run.coverage && run.coverage.total_points > 0 && (
            <section className="wb-drawer-section">
              <h4 className="wb-drawer-heading">Regime Coverage</h4>
              <div className="wb-coverage-row wb-num">
                <span>
                  {run.coverage.converged_points}/{run.coverage.total_points} converged
                </span>
                {run.coverage.failed_points > 0 && (
                  <span className="wb-health-text-fail">{run.coverage.failed_points} failed</span>
                )}
                {run.coverage.oom_points > 0 && (
                  <span className="wb-health-text-warn">{run.coverage.oom_points} out of memory</span>
                )}
              </div>
              {run.coverage.unconverged_reason && (
                <p className="wb-muted">
                  <MathText text={sanitizeDisplayText(run.coverage.unconverged_reason)} />
                </p>
              )}
            </section>
          )}

          <section className="wb-drawer-section">
            <h4 className="wb-drawer-heading">Tolerance Checks</h4>
            {healthChecks.length === 0 ? (
              <p className="wb-muted">No tolerance checks recorded for this run.</p>
            ) : (
              <div className="wb-tolerance-list">
                {healthChecks.map((chk, idx) => {
                  const chkTone = (chk.status || 'unverified').toLowerCase();
                  return (
                    <div key={`${chk.name}:${idx}`} className="wb-tolerance-row">
                      <div className="wb-tolerance-top">
                        <span className="wb-tolerance-name">
                          <MathText text={humanizePhysicsKey(chk.name, obsLabels)} inlineOnly />
                        </span>
                        <span className={`wb-cm-inline-status is-${chkTone} wb-num`}>
                          <span className={`wb-dot wb-dot-health-${chkTone}`} aria-hidden="true" />
                          <span>{healthLabel(chk.status)}</span>
                        </span>
                      </div>
                      <div className="wb-tolerance-vals wb-num">
                        <span>
                          Value: <strong>{chk.value !== undefined && chk.value !== null ? formatNumber(chk.value) : '—'}</strong>
                        </span>
                        {chk.tolerance !== undefined && chk.tolerance !== null && (
                          <span className="wb-muted">Tol: {formatNumber(chk.tolerance)}</span>
                        )}
                      </div>
                      {chk.detail && (
                        <div className="wb-tolerance-detail">
                          <MathText text={sanitizeDisplayText(chk.detail)} />
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {obsKeys.length > 0 && (
            <section className="wb-drawer-section">
              <h4 className="wb-drawer-heading">Observables</h4>
              <dl className="wb-kv-grid">
                {obsKeys.map((k) => (
                  <div key={k} className="wb-kv-item">
                    <dt className="wb-kv-key">
                      <MathText text={humanizePhysicsKey(k, obsLabels)} inlineOnly />
                    </dt>
                    <dd className="wb-kv-val wb-num">{formatNumber(rawObs[k])}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}

          {physEntries.length > 0 && (
            <section className="wb-drawer-section">
              <h4 className="wb-drawer-heading">Physical Parameters</h4>
              <dl className="wb-kv-grid">
                {physEntries.map(([k, v]) => (
                  <div key={k} className="wb-kv-item">
                    <dt className="wb-kv-key">
                      <MathText text={humanizePhysicsKey(k, paramLabels)} inlineOnly />
                    </dt>
                    <dd className="wb-kv-val wb-num">{formatInspectorParamValue(v)}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}

          {numEntries.length > 0 && (
            <section className="wb-drawer-section">
              <h4 className="wb-drawer-heading">Numerical Discretization</h4>
              <dl className="wb-kv-grid">
                {numEntries.map(([k, v]) => (
                  <div key={k} className="wb-kv-item">
                    <dt className="wb-kv-key">
                      <MathText text={humanizePhysicsKey(`num.${k}`, paramLabels)} inlineOnly />
                    </dt>
                    <dd className="wb-kv-val wb-num">{formatInspectorParamValue(v)}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}

          {figures.length > 0 && (
            <section className="wb-drawer-section">
              <h4 className="wb-drawer-heading">Attached Figures</h4>
              <div className="wb-drawer-figs">
                {figures.map((figPath) => {
                  const match = (studyDetail.figure_items ?? studyDetail.gallery)?.find(
                    (g) => g.path === figPath,
                  );
                  const src = transport.resolveImageUrl(
                    figPath,
                    match?.full_url ?? null,
                    match?.data_uri ?? null,
                  );
                  return (
                    <div key={figPath} className="wb-drawer-fig-card">
                      {src && (
                        <div className="wb-figure-mat">
                          <img
                            src={src}
                            alt={basenameOf(figPath)}
                            className="wb-drawer-fig-img"
                            loading="eager"
                          />
                        </div>
                      )}
                      <div className="wb-drawer-fig-cap">
                        <span className="wb-truncate">{basenameOf(figPath)}</span>
                        <div className="wb-figure-actions">
                          <button
                            type="button"
                            className="wb-link-btn"
                            onClick={(ev) =>
                              openFigureFile(transport, figPath, 'split', ev.currentTarget)
                            }
                          >
                            Split
                          </button>
                          <span className="wb-figure-action-sep" aria-hidden="true">
                            ·
                          </span>
                          <button
                            type="button"
                            className="wb-link-btn"
                            onClick={(ev) =>
                              openFigureFile(transport, figPath, 'window', ev.currentTarget)
                            }
                          >
                            New window
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {claimIds.length > 0 && (
            <section className="wb-drawer-section">
              <h4 className="wb-drawer-heading">Linked Claims</h4>
              <div className="wb-chip-row">
                {claimIds.map((cid) => (
                  <button
                    key={cid}
                    type="button"
                    className="wb-pill"
                    onClick={() => void transport.openView?.('knowledge', { focusId: cid })}
                  >
                    {cid.replace(/_/g, ' ')}
                  </button>
                ))}
              </div>
            </section>
          )}

          {sourceFiles.length > 0 && (
            <section className="wb-drawer-section">
              <h4 className="wb-drawer-heading">Source Code</h4>
              <div className="wb-drawer-links">
                {sourceFiles.map((sf) => (
                  <button
                    key={sf}
                    type="button"
                    className="wb-btn wb-btn-subtle wb-btn-sm"
                    onClick={() => void transport.openFile(sf)}
                  >
                    {basenameOf(sf)}
                  </button>
                ))}
              </div>
            </section>
          )}

          {dataFiles.length > 0 && (
            <section className="wb-drawer-section">
              <h4 className="wb-drawer-heading">Data Files</h4>
              <div className="wb-drawer-links">
                {dataFiles.map((df) => (
                  <button
                    key={df}
                    type="button"
                    className="wb-btn wb-btn-subtle wb-btn-sm"
                    onClick={() =>
                      onBrowseDataFile ? onBrowseDataFile(df) : void transport.openFile(df)
                    }
                  >
                    {basenameOf(df)}
                  </button>
                ))}
              </div>
            </section>
          )}
        </div>
      </aside>
    </>
  );
}
