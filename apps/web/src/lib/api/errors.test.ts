import { describe, expect, it } from "vitest";

import en from "@/i18n/dictionaries/en.json";

import { errorMessage } from "./errors";

describe("errorMessage", () => {
  it("translates known API error codes", () => {
    expect(errorMessage(en, { code: "sold_out" })).toBe(en.errors.sold_out);
  });

  it("falls back to a generic message", () => {
    expect(errorMessage(en, { code: "something_new" })).toBe(en.errors.generic);
  });

  it("prefers the code_reason entry, so the API's English detail never shows", () => {
    expect(errorMessage(en, { code: "weak_password", reason: "breached", detail: "x" })).toBe(
      en.errors.weak_password_breached,
    );
    // An unknown reason falls back to the code's message.
    expect(errorMessage(en, { code: "weak_password", reason: "new_rule" })).toBe(
      en.errors.weak_password,
    );
    expect(errorMessage(en, undefined)).toBe(en.errors.generic);
  });
});
