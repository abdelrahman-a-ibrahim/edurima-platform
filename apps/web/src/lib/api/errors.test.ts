import { describe, expect, it } from "vitest";

import en from "@/i18n/dictionaries/en.json";

import { errorMessage } from "./errors";

describe("errorMessage", () => {
  it("translates known API error codes", () => {
    expect(errorMessage(en, { code: "sold_out" })).toBe(en.errors.sold_out);
  });

  it("falls back to a generic message", () => {
    expect(errorMessage(en, { code: "something_new" })).toBe(en.errors.generic);
    expect(errorMessage(en, undefined)).toBe(en.errors.generic);
  });
});
