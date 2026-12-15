/** Which header tab is highlighted for a URL (#209). */
import { describe, expect, it } from "vitest";

import { activeHref } from "./nav-links";

const items = [
  { href: "/ar/courses", label: "" },
  { href: "/ar/courses/workshops", label: "" },
  { href: "/ar/labs", label: "" },
];

describe("activeHref", () => {
  it("prefers the longest matching path", () => {
    expect(activeHref(items, "/ar/courses/workshops")).toBe("/ar/courses/workshops");
    expect(activeHref(items, "/ar/courses/live/kubernetes-jan-2027")).toBe("/ar/courses");
    expect(activeHref(items, "/ar/courses")).toBe("/ar/courses");
  });

  it("doesn't match look-alike prefixes or other pages", () => {
    expect(activeHref(items, "/ar/labs-extra")).toBeNull();
    expect(activeHref(items, "/ar")).toBeNull();
  });
});
