/** The list of places where the account is signed in (#468). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";
import { signInRow } from "@/lib/sign-ins";

import { ScrollToLinked } from "./scroll-to-linked";
import { SignIns } from "./sign-ins";

// The API client is the edge; the server-only marker has no meaning here.
const { del } = vi.hoisted(() => ({ del: vi.fn() }));
vi.mock("server-only", () => ({}));
vi.mock("@/lib/api/server", () => ({ userApi: vi.fn() }));
vi.mock("@/lib/api/client", () => ({
  api: { DELETE: del },
  withRefresh: (call: () => unknown) => call(),
}));

const t = en as unknown as Dictionary;
const s = en.signIns;
const session = (id: string, changes = {}) => ({
  id,
  browser: "Chrome",
  system: "Windows",
  country: "EG",
  first_used_at: "2026-12-20T10:00:00Z",
  last_used_at: "2026-12-26T12:00:00Z",
  current: false,
  ...changes,
});
const rows = [
  session("a", { current: true }),
  session("b", { browser: "Safari", system: "iPhone" }),
  session("c", { browser: "Firefox", system: "Linux" }),
].map((x) => signInRow(x, "en", t.signIns));
const answer = (status: number, error?: object) => ({
  response: new Response(null, { status }),
  error,
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

test("a line says the browser, the country and the times in plain words", () => {
  const row = signInRow(session("a"), "en", t.signIns);
  expect(row.title).toBe("Chrome on Windows");
  expect(row.details[0]).toBe("Egypt");
  expect(row.details[1]).toContain("26 December 2026, 14:00 (GMT+2)");
  // What the browser didn't say is left out.
  const bare = { browser: null, system: null, country: null };
  const unknown = signInRow(session("a", bare), "en", t.signIns);
  expect(unknown.title).toBe(s.unknown);
  expect(unknown.details).toHaveLength(2);
  expect(signInRow(session("a", { browser: null }), "en", t.signIns).title).toBe("Windows");
});

test("one is signed out; this device has no button", async () => {
  del.mockResolvedValue(answer(204));
  render(<SignIns rows={rows} t={t} />);
  expect(screen.queryByRole("button", { name: `${s.end}: Chrome on Windows` })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: `${s.end}: Safari on iPhone` }));
  await waitFor(() => screen.getByText("Signed out: Safari on iPhone."));
  expect(del.mock.calls[0]![1].params.path).toEqual({ sign_in_id: "b" });
  expect(screen.queryByText("Safari on iPhone")).toBeNull();
  expect(screen.getByText("Firefox on Linux")).toBeTruthy();
});

test("one that ended a moment ago just leaves the list", async () => {
  del.mockResolvedValue(answer(404, { code: "not_found" }));
  render(<SignIns rows={rows} t={t} />);
  fireEvent.click(screen.getByRole("button", { name: `${s.end}: Firefox on Linux` }));
  await waitFor(() => expect(screen.queryByText("Firefox on Linux")).toBeNull());
});

test("all the others go at once, and a failure keeps them", async () => {
  del.mockResolvedValueOnce(answer(500, { code: "internal" })).mockResolvedValueOnce(answer(204));
  render(<SignIns rows={rows} t={t} />);
  const all = screen.getByRole("button", { name: s.endOthers });
  fireEvent.click(all);
  await waitFor(() => screen.getByRole("alert"));
  expect(screen.getByText("Safari on iPhone")).toBeTruthy();
  fireEvent.click(all);
  await waitFor(() => screen.getByText(s.endedOthers));
  expect(screen.getAllByRole("listitem")).toHaveLength(1);
});

test("a list that can't be read says so", () => {
  render(<SignIns rows={null} t={t} />);
  expect(screen.getByText(s.unavailable)).toBeTruthy();
});

test("a link to a card goes there once the cards arrive", () => {
  const scroll = vi.fn();
  Element.prototype.scrollIntoView = scroll;
  window.location.hash = "#sign-ins";
  render(
    <>
      <ScrollToLinked />
      <SignIns rows={rows} t={t} />
    </>,
  );
  expect(scroll).toHaveBeenCalledOnce();
  window.location.hash = "";
});
