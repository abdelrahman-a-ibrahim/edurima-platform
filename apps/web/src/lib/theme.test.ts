/** The theme script in <head> (#364). */
import { readFileSync } from "node:fs";
import { afterEach, expect, it } from "vitest";

import { THEME_KEY, themeBootScript } from "./theme";

afterEach(() => {
  localStorage.clear();
  document.documentElement.className = "";
});

it("applies only a saved dark theme", () => {
  const run = () => new Function(themeBootScript)();
  run();
  expect(document.documentElement.classList.contains("dark")).toBe(false);
  localStorage.setItem(THEME_KEY, "dark");
  run();
  expect(document.documentElement.classList.contains("dark")).toBe(true);
});

it("reaches the layout as text, not as a reference to a client chunk", () => {
  const layout = readFileSync("src/app/[lang]/layout.tsx", "utf8");
  expect(layout).toContain('from "@/lib/theme"');
  expect(readFileSync("src/lib/theme.ts", "utf8")).not.toMatch(/^\s*["']use client["']/m);
});
