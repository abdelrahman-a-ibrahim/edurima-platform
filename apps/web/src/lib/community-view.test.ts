/** Feed addresses, times and image checks of the community (#360). */
import { describe, expect, it } from "vitest";

import { ago, feedHref, feedQuery, IMAGE_MAX_BYTES, imageProblem, threads } from "./community-view";

const SPACE = "0192f0c1-0000-7000-8000-000000000001";

describe("feedQuery", () => {
  it("reads what is valid and drops the rest", () => {
    expect(feedQuery({ space: SPACE, view: "mine", q: "  pods ", cursor: "abc_-1" })).toEqual({
      space: SPACE,
      view: "mine",
      q: "pods",
      cursor: "abc_-1",
    });
    expect(feedQuery({ space: "x", view: "all?", q: ["a", "b"], cursor: "a b" })).toEqual({
      space: undefined,
      view: "all",
      q: "",
      cursor: undefined,
    });
  });
});

describe("feedHref", () => {
  it("leaves out the defaults and escapes the search", () => {
    expect(feedHref("ar", { view: "all", q: "" })).toBe("/ar/community");
    expect(feedHref("en", { space: SPACE, view: "unanswered", q: "a&b" })).toBe(
      `/en/community?space=${SPACE}&view=unanswered&q=a%26b`,
    );
  });
});

describe("ago", () => {
  const now = Date.parse("2026-12-24T12:00:00Z");
  it("uses the largest unit that fits", () => {
    expect(ago("2026-12-24T11:59:50Z", now, "en")).toBe("this minute");
    expect(ago("2026-12-24T09:00:00Z", now, "en")).toBe("3 hours ago");
    expect(ago("2026-12-23T11:00:00Z", now, "en")).toBe("yesterday");
    expect(ago("2026-12-24T09:00:00Z", now, "ar")).toContain("٣");
    // A clock slightly behind never says "in 5 minutes".
    expect(ago("2026-12-24T12:05:00Z", now, "en")).toBe("this minute");
  });
});

describe("imageProblem", () => {
  it("checks the type and the size", () => {
    expect(imageProblem({ type: "image/png", size: 10 })).toBeNull();
    expect(imageProblem({ type: "image/svg+xml", size: 10 })).toBe("type");
    expect(imageProblem({ type: "image/png", size: 0 })).toBe("type");
    expect(imageProblem({ type: "image/png", size: IMAGE_MAX_BYTES + 1 })).toBe("size");
  });
});

describe("threads", () => {
  it("puts replies under their comment", () => {
    const row = (id: string, parent_id: string | null) => ({ id, parent_id });
    const all = [row("a", null), row("b", null), row("c", "a"), row("d", "a")];
    expect(threads(all).map((t) => [t.comment.id, t.replies.map((r) => r.id)])).toEqual([
      ["a", ["c", "d"]],
      ["b", []],
    ]);
  });
});
