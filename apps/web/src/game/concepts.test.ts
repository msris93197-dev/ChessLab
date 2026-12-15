import { describe, expect, it } from "vitest";
import { conceptLabel } from "./concepts";

describe("conceptLabel", () => {
  it("uses the known name", () => {
    expect(conceptLabel("knight_fork")).toBe("Knight fork");
    expect(conceptLabel("hanging_piece")).toBe("Hanging piece");
  });

  it("makes an unknown id readable", () => {
    expect(conceptLabel("back_rank_mate")).toBe("Back rank mate");
  });
});
