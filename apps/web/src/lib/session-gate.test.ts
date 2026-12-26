import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { ACCESS_COOKIE, SESSION_HINT_COOKIE, sessionRedirect } from "./session-gate";

const visit = (path: string, search = "", ...cookies: string[]) =>
  sessionRedirect(path, search, (name) => cookies.includes(name));

describe("sessionRedirect", () => {
  it("sends visitors to login and keeps the address with its query", () => {
    expect(visit("/ar/orders/1", "?success=true")).toBe(
      `/ar/login?next=${encodeURIComponent("/ar/orders/1?success=true")}`,
    );
  });

  it("renews an ended session instead of asking for the password", () => {
    expect(visit("/en/dashboard", "", SESSION_HINT_COOKIE)).toBe(
      "/en/session/refresh?next=%2Fen%2Fdashboard",
    );
  });

  it("lets sessions and public pages through", () => {
    expect(visit("/en/dashboard", "", ACCESS_COOKIE)).toBeNull();
    for (const path of ["/en", "/en/courses", "/ar/login", "/en/session/refresh"]) {
      expect(visit(path)).toBeNull();
    }
  });

  it("renews a session on a public page that shows the visitor's own part", () => {
    expect(visit("/ar/teach-with-us")).toBeNull();
    expect(visit("/ar/teach-with-us", "", SESSION_HINT_COOKIE, ACCESS_COOKIE)).toBeNull();
    expect(visit("/ar/teach-with-us", "", SESSION_HINT_COOKIE)).toBe(
      "/ar/session/refresh?next=%2Far%2Fteach-with-us",
    );
  });

  it("knows every page that calls requireUser or requireRole", () => {
    const app = join(__dirname, "../app/[lang]");
    const files = readdirSync(app, { recursive: true, encoding: "utf8" });
    const sections = files
      .filter((f) => /(page|layout)\.tsx$/.test(f))
      .filter((f) => /require(User|Role)\(/.test(readFileSync(join(app, f), "utf8")))
      .map((f) => f.split("/")[0]);
    expect(sections.length).toBeGreaterThan(5);
    for (const section of sections) expect(visit(`/en/${section}/x`), section).not.toBeNull();
  });
});
