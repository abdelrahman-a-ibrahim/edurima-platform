/** Amounts typed in admin forms. */
import { describe, expect, it } from "vitest";

import { toMinor } from "./money";

describe("toMinor", () => {
  it("reads whole and decimal amounts exactly", () => {
    expect(toMinor("0")).toBe(0);
    expect(toMinor(" 1250.5 ")).toBe(125050);
    // 19.99 * 100 is 1998.9999... in floating point.
    expect(toMinor("19.99")).toBe(1999);
  });

  it("refuses everything that isn't an amount", () => {
    for (const bad of ["", "-5", "1,000", "1e3", "12.345", "abc"]) expect(toMinor(bad)).toBeNull();
  });
});
