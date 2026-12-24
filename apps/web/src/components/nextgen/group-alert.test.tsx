/** "Tell me when a group opens" uses the visitor's account (#371). */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { GroupAlert } from "./group-alert";

const { api } = vi.hoisted(() => ({ api: { GET: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() } }));
vi.mock("@/lib/api/client", () => ({ api, withRefresh: (call: () => unknown) => call() }));

const n = en.nextgen;
const answer = (status: number, data?: unknown) => ({
  data,
  response: new Response(null, { status }),
});
const show = () =>
  render(
    <GroupAlert
      courseId="c1"
      path="/en/nextgen/courses/x"
      locale="en"
      t={en as unknown as Dictionary}
    />,
  );

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

test("a visitor is sent to log in and comes back to the course", async () => {
  api.GET.mockResolvedValue(answer(401));
  show();
  const link = await screen.findByText(n.alertLogin);
  expect(link.getAttribute("href")).toBe("/en/login?next=%2Fen%2Fnextgen%2Fcourses%2Fx");
});

test("a member turns the alert on and off", async () => {
  api.GET.mockResolvedValue(answer(200, { on: false }));
  api.PUT.mockResolvedValue(answer(200, { on: true }));
  api.DELETE.mockResolvedValue(answer(200, { on: false }));
  show();
  fireEvent.click(await screen.findByText(n.alertOn));
  expect(await screen.findByText(n.alertOnTitle)).toBeTruthy();
  fireEvent.click(screen.getByText(n.alertOff));
  expect(await screen.findByText(n.alertOn)).toBeTruthy();
});
