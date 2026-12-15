/** P16.06: the games "Analyse all in this browser" still has to do. Kept in localStorage so that after a reload (or a
 *  closed tab) the Games page can continue where it stopped. Only game ids are stored, nothing about the games. */
const KEY = "chesslab.bulkAnalysis";

export type BulkQueue = { version: 1; total: number; remaining: string[]; failed: string[] };

export function newQueue(ids: string[]): BulkQueue {
    return { version: 1, total: ids.length, remaining: [...ids], failed: [] };
}

/** The queue after one game: removed from `remaining`, and remembered in `failed` if it could not be done. */
export function finishGame(queue: BulkQueue, id: string, ok: boolean): BulkQueue {
    return { ...queue, remaining: queue.remaining.filter((x) => x !== id), failed: ok ? queue.failed : [...queue.failed, id] };
}

export const doneCount = (queue: BulkQueue) => queue.total - queue.remaining.length;

/** Saves the queue; an empty or missing queue removes the key. */
export function saveQueue(queue: BulkQueue | null): void {
    try {
        if (queue && queue.remaining.length > 0) localStorage.setItem(KEY, JSON.stringify(queue));
        else localStorage.removeItem(KEY);
    } catch { /* private window or storage full: the run still works, it just cannot continue after a reload */ }
}

/** The saved queue if it is valid and unfinished; otherwise null (and bad data is removed). */
export function loadQueue(): BulkQueue | null {
    try {
        const raw = localStorage.getItem(KEY);
        if (!raw) return null;
        const q = JSON.parse(raw);
        const ids = (v: unknown) => Array.isArray(v) && v.every((x) => typeof x === "string");
        const ok = q?.version === 1 && ids(q.remaining) && ids(q.failed) && Number.isInteger(q.total)
            && q.remaining.length > 0 && q.remaining.length <= q.total;
        if (!ok) throw new Error("unknown format");
        return q as BulkQueue;
    } catch {
        saveQueue(null);
        return null;
    }
}
