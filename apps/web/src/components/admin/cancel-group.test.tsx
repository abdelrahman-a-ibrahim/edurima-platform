/** Cancelling a group shows whom it concerns and needs a reason people can read (#465). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { CancelGroup } from "./cancel-group";

// The API client and the router are the edges.
const { get, post, refresh } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  refresh: vi.fn(),
}));
vi.mock("@/lib/api/client", () => ({
  api: { GET: get, POST: post },
  withRefresh: (call: () => unknown) => call(),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const c = en.cancelGroup;
const answer = { reason: "", students: 7, unpaid: 2, waiting: 1, to_return: [], sent: [] };

beforeEach(async () => {
  get.mockResolvedValue({ data: answer });
  post.mockResolvedValue({ response: new Response(null, { status: 200 }) });
  render(<CancelGroup cohortId="g1" locale="en" t={en as unknown as Dictionary} />);
  fireEvent.click(screen.getByRole("button", { name: c.open }));
  await waitFor(() => screen.getByText("Students in the group: 7"));
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const confirm = () => fireEvent.click(screen.getByRole("button", { name: c.confirm }));

test("asks for a real reason, then sends it", async () => {
  confirm();
  expect(screen.getByText(c.reasonShort)).toBeTruthy();
  expect(post).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText(/The reason/), {
    target: { value: "  Too few students joined.  " },
  });
  confirm();
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(post.mock.calls[0]![1].body).toEqual({ reason: "Too few students joined." });
});

test("a refusal is explained, and keeping the group sends nothing", async () => {
  post.mockResolvedValueOnce({
    response: new Response(null, { status: 409 }),
    error: { code: "conflict", reason: "lecture_live" },
  });
  fireEvent.change(screen.getByLabelText(/The reason/), {
    target: { value: "Too few students joined." },
  });
  confirm();
  await waitFor(() => screen.getByText(en.errors.conflict_lecture_live));
  fireEvent.click(screen.getByRole("button", { name: c.keep }));
  expect(screen.getByRole("button", { name: c.open })).toBeTruthy();
  expect(refresh).not.toHaveBeenCalled();
});
