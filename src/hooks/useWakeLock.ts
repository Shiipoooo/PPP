import { useCallback, useEffect, useRef, useState } from 'react';

export interface WakeLockState {
  isSupported: boolean;
  isActive: boolean;
  toggle: () => Promise<void>;
}

/**
 * Manages the Screen Wake Lock API with automatic visibilitychange re-acquisition
 * and safe no-op fallback when unsupported.
 */
export function useWakeLock(): WakeLockState {
  const isSupported =
    typeof navigator !== 'undefined' &&
    'wakeLock' in navigator &&
    typeof navigator.wakeLock?.request === 'function';

  const [isActive, setIsActive] = useState(false);
  const desiredRef = useRef(false);
  const sentinelRef = useRef<WakeLockSentinel | null>(null);

  const releaseSentinel = useCallback(async () => {
    const sentinel = sentinelRef.current;
    sentinelRef.current = null;
    if (!sentinel) {
      return;
    }
    try {
      await sentinel.release();
    } catch {
      // Ignore release errors when sentinel was already released by the browser.
    }
  }, []);

  const acquireSentinel = useCallback(async () => {
    if (!isSupported || !desiredRef.current) {
      return;
    }
    if (sentinelRef.current && !sentinelRef.current.released) {
      setIsActive(true);
      return;
    }
    try {
      const sentinel = await navigator.wakeLock.request('screen');
      if (!desiredRef.current) {
        try {
          await sentinel.release();
        } catch {
          // Ignore.
        }
        return;
      }
      sentinel.addEventListener('release', () => {
        if (sentinelRef.current === sentinel) {
          sentinelRef.current = null;
        }
        if (!desiredRef.current || document.visibilityState !== 'visible') {
          setIsActive(false);
        }
      });
      sentinelRef.current = sentinel;
      setIsActive(true);
    } catch {
      sentinelRef.current = null;
      setIsActive(false);
    }
  }, [isSupported]);

  const toggle = useCallback(async () => {
    if (!isSupported) {
      return;
    }
    if (desiredRef.current) {
      desiredRef.current = false;
      setIsActive(false);
      await releaseSentinel();
    } else {
      desiredRef.current = true;
      await acquireSentinel();
    }
  }, [acquireSentinel, isSupported, releaseSentinel]);

  useEffect(() => {
    if (!isSupported) {
      return;
    }

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible' && desiredRef.current) {
        void acquireSentinel();
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      desiredRef.current = false;
      void releaseSentinel();
    };
  }, [acquireSentinel, isSupported, releaseSentinel]);

  return { isSupported, isActive, toggle };
}
