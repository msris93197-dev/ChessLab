import { useEffect, useRef, useState } from "react";

/** P15.12: one countdown clock (the player's). Counts down only while `running`; calls `onTimeout` once at zero.
 *  Elapsed time comes from performance.now(), so a throttled background tab still loses the right amount. */
export function useClock(startMs: number | null, running: boolean, onTimeout: () => void): number | null {
  const [remaining, setRemaining] = useState(startMs);
  const onTimeoutRef = useRef(onTimeout);
  useEffect(() => { onTimeoutRef.current = onTimeout; }, [onTimeout]);

  const enabled = remaining !== null;
  useEffect(() => {
    if (!running || !enabled) return;
    let last = performance.now();
    const charge = () => {
      const now = performance.now();
      const spent = now - last;
      last = now;
      setRemaining((r) => (r === null ? r : Math.max(0, r - spent)));
    };
    const id = window.setInterval(charge, 100);
    return () => {
      window.clearInterval(id);
      charge(); // the part of a tick between the last interval and the move
    };
  }, [running, enabled]);

  useEffect(() => {
    if (remaining === 0) onTimeoutRef.current();
  }, [remaining]);

  return remaining;
}

/** 5:00, 0:42, 0:09.3 (tenths in the last ten seconds). */
export function formatClock(ms: number): string {
  if (ms < 10_000) return `0:0${(Math.floor(ms / 100) / 10).toFixed(1)}`;
  const s = Math.ceil(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
