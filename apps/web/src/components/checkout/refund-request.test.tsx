/** Asking for a refund from the order's page (#487). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";

import { RefundRequest } from "./refund-request";

// The API client and the router are the edges.
const { post, del, refresh } = vi.hoisted(() => ({
  post: vi.fn(),
  del: vi.fn(),
  refresh: vi.fn(),
}));
vi.mock("@/lib/api/client", () => ({
  api: { POST: post, DELETE: del },
  withRefresh: (call: () => unknown) => call(),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

type View = components["schemas"]["OrderRefundViewOut"];
const r = en.refundRequest;
const course = { item_id: "a", rule: "workshop", until: "2027-02-01T18:00:00Z", percent: null };
const inside = {
  can_ask: true,
  policy: { inside: "all", amount_minor: 150000, courses: [{ ...course, inside: true }] },
  request: null,
} as View;

const show = (view: View) =>
  render(
    <RefundRequest
      orderId="1"
      view={view}
      names={{}}
      currency="EGP"
      locale="en"
      t={en as unknown as Dictionary}
    />,
  );

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

test("shows the policy, then sends the reason", async () => {
  post.mockResolvedValue({ response: new Response(null, { status: 204 }) });
  show(inside);
  expect(screen.getByText(r.inside)).toBeTruthy();
  expect(screen.getByText(/EGP\s1,500/)).toBeTruthy();
  fireEvent.click(screen.getByText(r.ask));
  fireEvent.change(screen.getByLabelText(r.reason), { target: { value: " I moved abroad. " } });
  fireEvent.click(screen.getByText(r.send));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(post.mock.calls[0]![1].body).toEqual({ reason: "I moved abroad." });
});

test("an open request can only be taken back", async () => {
  del.mockResolvedValue({ response: new Response(null, { status: 204 }) });
  const request = { status: "open", reason: "x", answer: null, answered_at: null };
  show({
    ...inside,
    can_ask: false,
    request: { ...request, created_at: "2027-01-20T10:00:00Z" } as View["request"],
  });
  expect(screen.queryByText(r.ask)).toBeNull();
  fireEvent.click(screen.getByText(r.withdraw));
  await waitFor(() => expect(del).toHaveBeenCalledTimes(1));
});

test("outside the policy it promises nothing, and an order without money shows nothing", () => {
  show({
    ...inside,
    policy: { inside: "none", amount_minor: 0, courses: [{ ...course, inside: false }] },
  } as View);
  expect(screen.getByText(r.outside)).toBeTruthy();
  expect(screen.getByText(new RegExp(r.byHand.slice(0, 30)))).toBeTruthy();
  cleanup();
  const { container } = show({ can_ask: false, policy: null, request: null });
  expect(container.innerHTML).toBe("");
});
