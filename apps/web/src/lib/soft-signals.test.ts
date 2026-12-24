import { describe, expect, it } from "vitest";

import { devtoolsLikelyOpen } from "./soft-signals";

const open = (outerWidth: number, outerHeight: number, innerWidth: number, innerHeight: number) =>
  devtoolsLikelyOpen({ outerWidth, outerHeight, innerWidth, innerHeight });

describe("devtoolsLikelyOpen", () => {
  it("sees tools docked at the side or the bottom", () => {
    expect(open(1440, 900, 900, 780)).toBe(true);
    expect(open(1440, 900, 1440, 450)).toBe(true);
  });

  it("isn't fooled by zoom, side panels or phones", () => {
    expect(open(1440, 900, 1440, 780)).toBe(false);
    // 150% and 80% zoom.
    expect(open(1440, 900, 960, 520)).toBe(false);
    expect(open(1440, 900, 1800, 975)).toBe(false);
    // Vertical tabs of 240 px.
    expect(open(1440, 900, 1200, 780)).toBe(false);
    expect(open(0, 0, 390, 700)).toBe(false);
    expect(open(390, 844, 390, 664)).toBe(false);
  });
});
