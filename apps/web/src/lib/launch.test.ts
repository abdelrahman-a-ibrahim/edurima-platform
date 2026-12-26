/** The wish of a visitor without an account (#454). */
import { afterEach, describe, expect, it, vi } from "vitest";

import { rememberWish, takeWish } from "./launch";

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("a remembered wish", () => {
  it("is given back once", () => {
    rememberWish("labs");
    expect(takeWish()).toBe("labs");
    expect(takeWish()).toBeNull();
  });

  it("is only a product we know", () => {
    localStorage.setItem("launch-alert", "../admin");
    expect(takeWish()).toBeNull();
  });

  it("doesn't break the page when storage is blocked", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => rememberWish("live")).not.toThrow();
    expect(takeWish()).toBeNull();
  });
});
