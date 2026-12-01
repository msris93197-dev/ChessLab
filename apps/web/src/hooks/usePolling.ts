import { useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";

/** Polls `fetcher` until `isDone(value)` is true. Backs off over time, slows down in hidden tabs,
 *  and stops on unmount. This is how the UI follows background jobs without WebSockets. */
export function usePolling<T>(fetcher: () => Promise<T>, isDone: (value: T) => boolean, key: string, baseMs = 1500) {
    const [data, setData] = useState<T | null>(null);
    const [error, setError] = useState<ApiError | null>(null);
    const fetchRef = useRef(fetcher);
    const doneRef = useRef(isDone);
    useEffect(() => {
        // "Latest ref" pattern: the polling loop always calls the newest callbacks without restarting.
        fetchRef.current = fetcher;
        doneRef.current = isDone;
    });

    useEffect(() => {
        let cancelled = false;
        let timer: number | undefined;
        let delay = baseMs;
        const tick = async () => {
            try {
                const value = await fetchRef.current();
                if (cancelled) return;
                setData(value);
                setError(null);
                if (doneRef.current(value)) return; // terminal state: stop polling
                delay = Math.min(delay * 1.3, 10_000);
            } catch (e) {
                if (cancelled) return;
                setError(e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", String(e)));
                delay = Math.min(delay * 2, 15_000);
            }
            timer = window.setTimeout(tick, document.hidden ? delay * 4 : delay);
        };
        tick();
        return () => {
            cancelled = true;
            if (timer) window.clearTimeout(timer);
        };
    }, [key, baseMs]);

    return { data, error };
}