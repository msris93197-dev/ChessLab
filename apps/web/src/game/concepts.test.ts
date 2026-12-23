import { describe, expect, it } from "vitest";
import { conceptLabel, findingSummary, PRACTICE_CONCEPTS } from "./concepts";

describe("conceptLabel", () => {
  it("uses the known name", () => {
    expect(conceptLabel("fork")).toBe("Fork");
    expect(conceptLabel("hanging_piece")).toBe("Hanging piece");
    expect(conceptLabel("pin")).toBe("Pin");
    expect(conceptLabel("skewer")).toBe("Skewer");
    expect(conceptLabel("discovered_attack")).toBe("Discovered attack");
    expect(conceptLabel("back_rank_mate")).toBe("Back-rank mate");
  });

  it("makes an unknown id readable", () => {
    expect(conceptLabel("smothered_mate")).toBe("Smothered mate");
  });
});

describe("findingSummary", () => {
  const base = { candidate_san: "Qh5#", actual_san: "Nc3" };

  it("says what was missed", () => {
    expect(findingSummary({ ...base, concept: "mate", kind: "missed_opportunity" })).toBe("missed Qh5#");
  });

  it("says which move allowed it", () => {
    expect(findingSummary({ ...base, concept: "back_rank_mate", kind: "allowed_tactic" })).toBe("Nc3 allowed a back-rank mate");
  });

  it("keeps the hanging-piece wording", () => {
    expect(findingSummary({ ...base, concept: "hanging_piece", kind: "left_piece_capturable" })).toBe("left a piece hanging to Qh5#");
  });
});

describe("PRACTICE_CONCEPTS", () => {
  it("lists every concept with puzzles (P16.14)", () => {
    expect([...PRACTICE_CONCEPTS]).toEqual(["fork", "pin", "skewer", "discovered_attack", "mate", "back_rank_mate", "hanging_piece"]);
    expect(PRACTICE_CONCEPTS.has("knight_fork")).toBe(false);
  });
});
