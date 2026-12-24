/** Google sign-in links and error codes (#82). */
import { describe, expect, it } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import { googleProblem, googleStartUrl } from "./google-sign-in";

describe("googleProblem", () => {
  it("keeps known codes, which all have a text", () => {
    for (const code of ["google_link", "google_staff", "device_limit"]) {
      const problem = googleProblem(code);
      expect(problem).toBe(code);
      expect(en.errors[problem!]).toBeTruthy();
    }
  });

  it("never passes unknown text through", () => {
    expect(googleProblem("<b>hi</b>")).toBe("google_failed");
    expect(googleProblem(undefined)).toBeNull();
    expect(googleProblem(["a", "b"])).toBeNull();
  });
});

describe("googleStartUrl", () => {
  it("encodes the page to return to", () => {
    const url = new URL(
      googleStartUrl("https://api.example.com", {
        locale: "ar",
        next: "/ar/checkout/x?a=1&b=2",
        signOutOldest: true,
      }),
    );
    expect(url.pathname).toBe("/auth/google/start");
    expect(url.searchParams.get("next")).toBe("/ar/checkout/x?a=1&b=2");
    expect(url.searchParams.get("sign_out_oldest")).toBe("true");
  });
});
