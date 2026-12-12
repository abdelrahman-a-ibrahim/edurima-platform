import { describe, expect, it } from "vitest";

import { dir, isLocale, negotiateLocale, switchLocalePath } from "./config";

describe("locale negotiation", () => {
  it("prefers the highest-ranked supported language", () => {
    expect(negotiateLocale("en-GB,en;q=0.9,ar;q=0.8")).toBe("en");
    expect(negotiateLocale("fr-FR,ar;q=0.7,en;q=0.5")).toBe("ar");
  });

  it("falls back to Arabic", () => {
    expect(negotiateLocale(null)).toBe("ar");
    expect(negotiateLocale("fr,de;q=0.8")).toBe("ar");
  });
});

describe("paths and direction", () => {
  it("switches the locale prefix and keeps the rest of the path", () => {
    expect(switchLocalePath("/ar/cohorts/k8s", "en")).toBe("/en/cohorts/k8s");
    expect(switchLocalePath("/en", "ar")).toBe("/ar");
    expect(switchLocalePath("/cohorts", "en")).toBe("/en/cohorts");
  });

  it("knows supported locales and their direction", () => {
    expect(isLocale("ar") && isLocale("en") && !isLocale("fr")).toBe(true);
    expect(dir("ar")).toBe("rtl");
    expect(dir("en")).toBe("ltr");
  });
});
