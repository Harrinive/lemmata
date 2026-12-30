import { useCallback, useEffect, useRef, useState } from 'react';

export type PresencePhase = 'hidden' | 'entering' | 'open' | 'closing';

export interface PresenceTransitionOptions {
  /** Exit duration in ms before transitioning to 'hidden'. Defaults to 160ms. */
  exitDurationMs?: number;
  /** Invoked once the exit transition finishes and phase becomes 'hidden'. */
  onExited?: () => void;
  /** Whether mounting already open should animate 'entering' -> 'open'. Defaults to true. */
  appear?: boolean;
}

export function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

/**
 * Shared GPU-friendly mount/unmount presence transition state machine.
 * Drives `data-state="entering" | "open" | "closing"` so floating panels, popovers,
 * modals, menus, and tooltips animate smoothly both in and out while respecting
 * `prefers-reduced-motion: reduce`.
 */
export function usePresenceTransition(
  isOpen: boolean,
  durationOrOptions?: number | PresenceTransitionOptions,
  onExitedArg?: () => void,
): PresencePhase {
  const opts: PresenceTransitionOptions =
    typeof durationOrOptions === 'number'
      ? { exitDurationMs: durationOrOptions, onExited: onExitedArg }
      : (durationOrOptions ?? {});
  const exitDurationMs = opts.exitDurationMs ?? 160;
  const appear = opts.appear ?? true;
  const onExited = opts.onExited ?? onExitedArg;

  const [phase, setPhase] = useState<PresencePhase>(() => {
    if (!isOpen) return 'hidden';
    if (!appear || prefersReducedMotion()) return 'open';
    return 'entering';
  });
  const phaseRef = useRef<PresencePhase>(phase);
  phaseRef.current = phase;
  const onExitedRef = useRef(onExited);
  onExitedRef.current = onExited;

  useEffect(() => {
    const reduced = prefersReducedMotion();

    if (isOpen) {
      if (phaseRef.current === 'open') return;
      if (reduced) {
        setPhase('open');
        return;
      }
      if (phaseRef.current === 'hidden' || phaseRef.current === 'closing') {
        setPhase('entering');
      }
      let raf2 = 0;
      const raf1 = requestAnimationFrame(() => {
        raf2 = requestAnimationFrame(() => {
          setPhase('open');
        });
      });
      return () => {
        cancelAnimationFrame(raf1);
        cancelAnimationFrame(raf2);
      };
    }

    if (phaseRef.current === 'hidden') return;
    if (reduced || exitDurationMs <= 0) {
      setPhase('hidden');
      onExitedRef.current?.();
      return;
    }

    setPhase('closing');
    const timer = window.setTimeout(() => {
      setPhase('hidden');
      onExitedRef.current?.();
    }, exitDurationMs);
    return () => window.clearTimeout(timer);
  }, [isOpen, exitDurationMs]);

  const effectivePhase: PresencePhase =
    isOpen && phase === 'hidden'
      ? prefersReducedMotion()
        ? 'open'
        : 'entering'
      : phase;

  return effectivePhase;
}

/**
 * Retains the last non-null value while a floating overlay runs its exit transition,
 * clearing it automatically once `phase` reaches `'hidden'`.
 */
export function useRetainedPresence<T>(
  value: T | null,
  exitDurationMs = 160,
): { presented: T | null; phase: PresencePhase; mounted: boolean } {
  const [retained, setRetained] = useState<T | null>(value);

  useEffect(() => {
    if (value !== null) {
      setRetained(value);
    }
  }, [value]);

  const handleExited = useCallback(() => {
    setRetained(null);
  }, []);

  const phase = usePresenceTransition(value !== null, {
    exitDurationMs,
    onExited: handleExited,
    appear: true,
  });

  const presented = value ?? retained;
  const mounted = presented !== null && phase !== 'hidden';
  return { presented, phase, mounted };
}
