import { beforeEach, describe, expect, it, vi } from "vitest";
import { doneCount, finishGame, loadQueue, newQueue, saveQueue } from "./bulkQueue";

/** Vitest runs in Node, which has no localStorage: a small in-memory one is enough here. */
function memoryStorage(): Storage {
    const items = new Map<string, string>();
    return {
        get length() { return items.size; },
        clear: () => items.clear(),
        getItem: (k) => items.get(k) ?? null,
        key: (i) => [...items.keys()][i] ?? null,
        removeItem: (k) => { items.delete(k); },
        setItem: (k, v) => { items.set(k, String(v)); },
    };
}

describe("bulk analysis queue", () => {
    beforeEach(() => vi.stubGlobal("localStorage", memoryStorage()));

    it("removes finished games and remembers failed ones", () => {
        let q = newQueue(["a", "b", "c"]);
        q = finishGame(q, "a", true);
        q = finishGame(q, "b", false);
        expect(q).toEqual({ version: 1, total: 3, remaining: ["c"], failed: ["b"] });
        expect(doneCount(q)).toBe(2);
    });

    it("survives a reload", () => {
        const q = finishGame(newQueue(["a", "b"]), "a", true);
        saveQueue(q);
        expect(loadQueue()).toEqual(q);
    });

    it("forgets a finished queue", () => {
        saveQueue(finishGame(newQueue(["a"]), "a", true));
        expect(localStorage.getItem("chesslab.bulkAnalysis")).toBeNull();
        expect(loadQueue()).toBeNull();
    });

    it("drops data it does not understand", () => {
        localStorage.setItem("chesslab.bulkAnalysis", JSON.stringify({ version: 2, remaining: ["a"] }));
        expect(loadQueue()).toBeNull();
        expect(localStorage.getItem("chesslab.bulkAnalysis")).toBeNull();
        localStorage.setItem("chesslab.bulkAnalysis", "not json");
        expect(loadQueue()).toBeNull();
    });
});
