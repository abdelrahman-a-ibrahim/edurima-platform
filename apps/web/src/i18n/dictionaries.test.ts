import { describe, expect, it } from "vitest";

import ar from "./dictionaries/ar.json";
import en from "./dictionaries/en.json";

/** All "a.b.c" key paths of a nested object. */
function keys(obj: object, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === "object" ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe("dictionaries", () => {
  it("Arabic has exactly the same keys as English", () => {
    // A missing translation would show an empty string or crash a page.
    expect(keys(ar).sort()).toEqual(keys(en).sort());
  });

  it("has no empty strings", () => {
    const empty = (d: object) =>
      keys(d).filter((k) => !k.split(".").reduce<any>((o, p) => o[p], d)); // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(empty(en)).toEqual([]);
    expect(empty(ar)).toEqual([]);
  });
});
