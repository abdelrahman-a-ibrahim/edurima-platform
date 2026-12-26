/** Setting the team's email address from the admin panel (#474). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { TeamInboxForm } from "./team-inbox-form";

// The API client is the edge.
const { put, del } = vi.hoisted(() => ({ put: vi.fn(), del: vi.fn() }));
vi.mock("@/lib/api/client", () => ({
  api: { PUT: put, DELETE: del },
  withRefresh: (call: () => unknown) => call(),
}));

const t = en as unknown as Dictionary;
const s = en.adminSettings;
const ok = (data?: object) => ({ data, response: new Response(null, { status: 200 }) });
const button = (name: string) => screen.getByRole("button", { name });

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

test("a first address is saved and named, and the warning goes", async () => {
  put.mockResolvedValue(ok({ email: "team@example.com", locale: "en" }));
  render(<TeamInboxForm initial={{ email: null, locale: "ar" }} t={t} />);
  expect(screen.getByText(s.none)).toBeTruthy();
  expect(screen.queryByRole("button", { name: s.remove })).toBeNull();
  fireEvent.change(screen.getByLabelText(new RegExp(s.email)), {
    target: { value: " Team@example.com " },
  });
  fireEvent.click(screen.getByLabelText(s.languages.en));
  fireEvent.click(button(s.save));
  await waitFor(() => screen.getByText(/We sent an email to team@example.com/));
  expect(put.mock.calls[0]![1].body).toEqual({ email: "Team@example.com", locale: "en" });
  expect(screen.queryByText(s.none)).toBeNull();
});

test("a refused address changes nothing", async () => {
  put.mockResolvedValue({
    error: { code: "validation_error" },
    response: new Response(null, { status: 422 }),
  });
  render(<TeamInboxForm initial={{ email: "old@example.com", locale: "ar" }} t={t} />);
  fireEvent.click(button(s.save));
  await waitFor(() => expect(screen.getByRole("alert").textContent).toBe(s.emailWrong));
  expect(screen.queryByRole("status")).toBeNull();
});

test("removing asks first", async () => {
  del.mockResolvedValue(ok());
  render(<TeamInboxForm initial={{ email: "old@example.com", locale: "ar" }} t={t} />);
  fireEvent.click(button(s.remove));
  expect(del).not.toHaveBeenCalled();
  fireEvent.click(button(s.removeYes));
  await waitFor(() => screen.getByText(s.removed));
  expect(screen.getByText(s.none)).toBeTruthy();
});
