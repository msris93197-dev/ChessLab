import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";
import { buildPgn, canStillMate, isPromotion, parseTypedMove, parseUci, positionsFromPgn, statusOf, uciOf } from "./chessHelpers";
import { formatClock } from "./useClock";

describe("chess helpers", () => {
  it("detects a promotion square", () => {
    const chess = new Chess("8/P7/8/8/8/8/8/k6K w - - 0 1");
    expect(isPromotion(chess, "a7", "a8")).toBe(true);
    expect(isPromotion(chess, "h1", "h2")).toBe(false);
  });

  it("round-trips UCI", () => {
    expect(uciOf(parseUci("e7e8q"))).toBe("e7e8q");
    expect(parseUci("e2e4").promotion).toBeUndefined();
  });

  it("reports checkmate with the right result", () => {
    const chess = new Chess();
    ["f3", "e5", "g4", "Qh4#"].forEach((m) => chess.move(m));
    expect(statusOf(chess)).toMatchObject({ over: true, result: "0-1" });
  });

  it("builds a PGN that chess.js can read back", () => {
    const pgn = buildPgn(["e4", "e5", "Nf3"], { White: "me", Black: "Stockfish", Result: "*" });
    const { sans, positions } = positionsFromPgn(pgn);
    expect(sans).toEqual(["e4", "e5", "Nf3"]);
    expect(positions).toHaveLength(4);
  });
});

describe("parseTypedMove (P15.11)", () => {
  const start = () => new Chess();
  const at = (fen: string) => new Chess(fen);

  it("accepts SAN and UCI for the same move", () => {
    expect(parseTypedMove(start(), "Nf3")).toEqual({ from: "g1", to: "f3", promotion: undefined });
    expect(parseTypedMove(start(), "nf3")).toEqual({ from: "g1", to: "f3", promotion: undefined });
    expect(parseTypedMove(start(), "g1f3")).toEqual({ from: "g1", to: "f3", promotion: undefined });
    expect(parseTypedMove(start(), " e4 ")).toEqual({ from: "e2", to: "e4", promotion: undefined });
    expect(parseTypedMove(start(), "E2E4")).toEqual({ from: "e2", to: "e4", promotion: undefined });
  });

  it("accepts captures, checks and castling written several ways", () => {
    const capture = at("rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 2");
    expect(parseTypedMove(capture, "exd5")).toMatchObject({ from: "e4", to: "d5" });
    const castle = at("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1");
    for (const text of ["O-O", "0-0", "o-o", "O-O+"]) expect(parseTypedMove(castle, text)).toMatchObject({ from: "e1", to: "g1" });
    expect(parseTypedMove(castle, "O-O-O")).toMatchObject({ from: "e1", to: "c1" });
  });

  it("returns the promotion piece only when one was typed", () => {
    const promo = at("8/4P3/8/8/8/8/k7/4K3 w - - 0 1");
    for (const text of ["e8=Q", "e8Q", "e8q", "e7e8q"]) expect(parseTypedMove(promo, text)).toEqual({ from: "e7", to: "e8", promotion: "q" });
    expect(parseTypedMove(promo, "e8=N")).toEqual({ from: "e7", to: "e8", promotion: "n" });
    expect(parseTypedMove(promo, "e8")).toEqual({ from: "e7", to: "e8", promotion: undefined }); // the dialog asks
    expect(parseTypedMove(promo, "e7e8")).toEqual({ from: "e7", to: "e8", promotion: undefined });
    expect(parseTypedMove(start(), "e2e4q")).toEqual({ error: "e2e4q is not a legal move here." }); // not a promotion
  });

  it("explains ambiguous and illegal moves", () => {
    const twoKnights = at("4k3/8/8/8/8/8/8/1N2KN2 w - - 0 1"); // Nb1 and Nf1 can both reach d2
    expect(parseTypedMove(twoKnights, "Nd2")).toEqual({ error: "Nd2 is ambiguous: write Nbd2 or Nfd2." });
    expect(parseTypedMove(twoKnights, "Nbd2")).toMatchObject({ from: "b1", to: "d2" });
    expect(parseTypedMove(twoKnights, "b1d2")).toMatchObject({ from: "b1", to: "d2" });
    expect(parseTypedMove(start(), "Ke5")).toEqual({ error: "Ke5 is not a legal move here." });
    expect(parseTypedMove(start(), "hello")).toEqual({ error: "hello is not a legal move here." });
    expect(parseTypedMove(start(), "   ")).toEqual({ error: "Type a move, for example Nf3 or e2e4." });
  });
});

describe("loss on time and the clock (P15.12)", () => {
  it("a flag fall loses, and is recorded as a time forfeit", () => {
    const chess = new Chess();
    ["e4", "e5"].forEach((m) => chess.move(m));
    expect(statusOf(chess, { by: "time", side: "w" })).toEqual({
      over: true, text: "White lost on time.", result: "0-1", termination: "time forfeit" });
    expect(statusOf(chess, { by: "resign", side: "b" })).toMatchObject({ over: true, result: "1-0" });
  });

  it("is a draw when the side with time left cannot checkmate", () => {
    const loneKnight = new Chess("8/8/8/4k3/8/8/3n4/6K1 w - - 0 1");
    expect(canStillMate(loneKnight, "b")).toBe(false);
    expect(statusOf(loneKnight, { by: "time", side: "w" })).toMatchObject({ result: "1/2-1/2", termination: "time forfeit" });
    expect(canStillMate(new Chess(), "b")).toBe(true);
  });

  it("formats the clock", () => {
    expect(formatClock(300_000)).toBe("5:00");
    expect(formatClock(42_100)).toBe("0:43");
    expect(formatClock(9_340)).toBe("0:09.3");
    expect(formatClock(0)).toBe("0:00.0");
  });
});
