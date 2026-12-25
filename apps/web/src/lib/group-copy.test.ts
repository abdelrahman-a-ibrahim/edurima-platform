/** Dates of a copied group (#447). */
import { describe, expect, it } from "vitest";

import { copySlug, movedStart } from "./group-copy";

describe("movedStart", () => {
  it("moves by the days between the start dates", () => {
    // 20:00 in Cairo, one week after the start.
    expect(movedStart("2027-01-31T18:00:00Z", "2027-01-24", "2027-03-07", "Africa/Cairo")).toBe(
      new Date("2027-03-14T18:00:00Z").toISOString(),
    );
  });

  it("keeps the local time over a daylight saving change", () => {
    // Summer time in Cairo starts on 30 April 2027: 20:00 is 17:00 UTC then.
    expect(movedStart("2027-01-24T18:00:00Z", "2027-01-24", "2027-05-02", "Africa/Cairo")).toBe(
      new Date("2027-05-02T17:00:00Z").toISOString(),
    );
  });
});

describe("copySlug", () => {
  it("adds the date and stays within the limit", () => {
    expect(copySlug("kubernetes", "2027-03-07")).toBe("kubernetes-2027-03-07");
    const long = copySlug("a".repeat(68) + "-bcdefghijkl", "2027-03-07");
    expect(long).toBe(`${"a".repeat(68)}-2027-03-07`);
  });
});
