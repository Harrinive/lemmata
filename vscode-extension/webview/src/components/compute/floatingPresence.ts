import { useEffect, useRef, useState } from 'react';

export type FloatingPresencePhase = 'hidden' | 'entering' | 'open' | 'closing';

export interface FloatingPresenceResult {
  mounted: boolean;
  phase: FloatingPresencePhase;
  dataState: 'entering' | 'open' | 'closing';
}

function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/**
 * Drives GPU-accelerated enter AND exit CSS transitions for floating panels and
 * anchored popovers without unmounting before the exit transition completes.
 *
 * State machine:
 *   false -> 'hidden'
 *   true  -> 'entering' -> (2× rAF) -> 'open'
 *   false -> 'closing'  -> (exitMs) -> 'hidden'
 */
export function useFloatingPresence(
  isOpen: boolean,
  exitDurationMs = 145,
  onExited?: () => void,
): FloatingPresenceResult {
  const [phase, setPhase] = useState<FloatingPresencePhase>(() =>
    isOpen ? 'open' : 'hidden',
  );
  const phaseRef = useRef<FloatingPresencePhase>(phase);
  phaseRef.current = phase;
  const onExitedRef = useRef(onExited);
  onExitedRef.current = onExited;

  useEffect(() => {
    if (isOpen) {
      if (phaseRef.current === 'open') return;
      if (prefersReducedMotion()) {
        setPhase('open');
        return;
      }
      setPhase('entering');
      let raf2 = 0;
      const raf1 = window.requestAnimationFrame(() => {
        raf2 = window.requestAnimationFrame(() => {
          setPhase('open');
        });
      });
      return () => {
        window.cancelAnimationFrame(raf1);
        if (raf2) window.cancelAnimationFrame(raf2);
      };
    }

    if (phaseRef.current === 'hidden') return;
    if (prefersReducedMotion() || exitDurationMs <= 0) {
      setPhase('hidden');
      onExitedRef.current?.();
      return;
    }

    setPhase('closing');
    const timer = window.setTimeout(() => {
      setPhase('hidden');
      onExitedRef.current?.();
    }, exitDurationMs);
    return () => {
      window.clearTimeout(timer);
    };
  }, [isOpen, exitDurationMs]);

  const effectivePhase: FloatingPresencePhase =
    isOpen && phase === 'hidden'
      ? prefersReducedMotion()
        ? 'open'
        : 'entering'
      : phase;

  return {
    mounted: effectivePhase !== 'hidden',
    phase: effectivePhase,
    dataState: effectivePhase === 'hidden' ? 'closing' : effectivePhase,
  };
}

/**
 * Retains the last non-null value while a floating panel/popover is animating
 * closed, clearing the reference once unmounted.
 */
export function useRetainedValue<T>(
  value: T | null | undefined,
  mounted: boolean,
): T | null {
  const retainedRef = useRef<T | null>(value ?? null);
  if (value !== null && value !== undefined) {
    retainedRef.current = value;
    return value;
  }
  if (!mounted) {
    retainedRef.current = null;
    return null;
  }
  return retainedRef.current;
}
