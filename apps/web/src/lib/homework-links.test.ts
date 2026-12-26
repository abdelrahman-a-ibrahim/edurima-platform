/** Links typed with homework (#456). */
import { describe, expect, it } from "vitest";

import { readLinks } from "./homework-links";

describe("readLinks", () => {
  it("reads one link per line and completes the short ones", () => {
    expect(readLinks(" https://github.com/me/app \n\nexample.com/demo\n")).toEqual([
      "https://github.com/me/app",
      "https://example.com/demo",
    ]);
    expect(readLinks("  ")).toEqual([]);
  });

  it("refuses what isn't a web address, and too many", () => {
    for (const bad of ["javascript:alert(1)", "ftp://example.com", "hello", "https://"]) {
      expect(readLinks(bad)).toBeNull();
    }
    expect(readLinks("a.com b.com c.com d.com e.com f.com")).toBeNull();
  });
});
