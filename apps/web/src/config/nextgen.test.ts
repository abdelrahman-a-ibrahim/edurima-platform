/** Courses show on every age page their ages touch (#371). */
import { expect, test } from "vitest";

import { AGE_GROUPS, groupPage, listedOn, SECONDARY } from "./nextgen";

const pagesOf = (age_min: number, age_max: number, secondary = false) =>
  [...AGE_GROUPS.map((g) => g.slug), SECONDARY as typeof SECONDARY].filter((slug) =>
    listedOn({ age_min, age_max, secondary }, slug),
  );

test("a course is on the page of each age group it touches", () => {
  expect(pagesOf(9, 11)).toEqual(["9-11"]);
  expect(pagesOf(11, 12)).toEqual(["9-11", "12-14"]);
  expect(pagesOf(9, 17)).toEqual(["9-11", "12-14", "15-17"]);
});

test("the secondary track lists only courses chosen for it", () => {
  expect(pagesOf(15, 17)).toEqual(["15-17"]);
  expect(pagesOf(15, 17, true)).toEqual(["15-17", "secondary"]);
});

test("the age groups cover 9 to 17 without a gap", () => {
  const ages = AGE_GROUPS.flatMap((g) =>
    Array.from({ length: g.max - g.min + 1 }, (_, i) => g.min + i),
  );
  expect(ages).toEqual([9, 10, 11, 12, 13, 14, 15, 16, 17]);
});

test("unknown pages are refused", () => {
  expect(groupPage("12-14")).toBe("12-14");
  expect(groupPage("secondary")).toBe("secondary");
  expect(groupPage("18-20")).toBeNull();
});
