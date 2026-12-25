/** The days of the sales report (#436). */
import { expect, it } from "vitest";

import { salesPresets, salesRange } from "./sales";

it("knows the usual ranges, also in January", () => {
  expect(salesPresets("2027-01-15")).toEqual({
    thisMonth: { from: "2027-01-01", to: "2027-01-15" },
    lastMonth: { from: "2026-12-01", to: "2026-12-31" },
    thisYear: { from: "2027-01-01", to: "2027-01-15" },
  });
  expect(salesPresets("2028-03-31").lastMonth).toEqual({ from: "2028-02-01", to: "2028-02-29" });
});

it("uses the days in the address, or this month", () => {
  const today = "2027-01-15";
  const month = { from: "2027-01-01", to: today };
  expect(salesRange({}, today)).toEqual({ ...month, valid: true });
  const year = { from: "2026-01-01", to: "2026-12-31" };
  expect(salesRange(year, today)).toEqual({ ...year, valid: true });
  // The wrong way round, no such day, more than a year, twice the same field.
  for (const bad of [
    { from: "2027-01-02", to: "2027-01-01" },
    { from: "2027-02-31", to: "2027-03-01" },
    { from: "2025-01-01", to: "2027-01-01" },
    { from: ["2027-01-01", "2027-01-02"], to: "2027-01-03" },
    { from: "2027-01-01" },
  ]) {
    expect(salesRange(bad, today)).toEqual({ ...month, valid: false });
  }
});
