/** Ages in the browser must match the API's (#373). */
import { describe, expect, it } from "vitest";

import { ageOn, cairoToday } from "./family";

describe("ageOn", () => {
  it("changes on the birthday", () => {
    expect(ageOn("2012-06-10", "2027-06-09")).toBe(14);
    expect(ageOn("2012-06-10", "2027-06-10")).toBe(15);
  });
  it("counts 29 February on 1 March", () => {
    expect(ageOn("2012-02-29", "2027-02-28")).toBe(14);
    expect(ageOn("2012-02-29", "2027-03-01")).toBe(15);
  });
  it("is null while the date is being typed", () => {
    expect(ageOn("", "2027-01-01")).toBeNull();
  });
});

it("uses Cairo's date", () => {
  expect(cairoToday(new Date("2026-12-24T23:00:00Z"))).toBe("2026-12-25");
});
