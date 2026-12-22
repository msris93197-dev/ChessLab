import { describe, expect, it } from "vitest";
import { conceptLabel } from "./concepts";

describe("conceptLabel", () => {
  it("uses the known name", () => {
    expect(conceptLabel("fork")).toBe("Fork");
    expect(conceptLabel("hanging_piece")).toBe("Hanging piece");
    expect(conceptLabel("pin")).toBe("Pin");
    expect(conceptLabel("skewer")).toBe("Skewer");
    expect(conceptLabel("discovered_attack")).toBe("Discovered attack");
  });

  it("makes an unknown id readable", () => {
    expect(conceptLabel("back_rank_mate")).toBe("Back rank mate");
  });
});
