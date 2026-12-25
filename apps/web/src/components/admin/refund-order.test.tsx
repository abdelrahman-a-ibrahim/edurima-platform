/** The refund form checks the amount and sends exactly what the admin chose (#421). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { RefundOrder } from "./refund-order";

// The API client is the edge: record the calls and answer "ok".
const { post } = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("@/lib/api/client", () => ({
  api: { POST: post },
  withRefresh: (call: () => unknown) => call(),
}));

const a = en.adminOrders;

beforeEach(() => {
  post.mockResolvedValue({ response: new Response(null, { status: 200 }) });
  render(
    <RefundOrder
      orderId="o1"
      leftMinor={450_000}
      currency="EGP"
      courses={[
        { id: "c1", name: "Kubernetes" },
        { id: "c2", name: "Kafka" },
      ]}
      locale="en"
      t={en as unknown as Dictionary}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: a.refund }));
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const amount = () => screen.getByLabelText(/Amount sent back/);
const save = () => fireEvent.click(screen.getByRole("button", { name: a.refundSave }));

test("starts with everything, and sends what is left chosen", async () => {
  fireEvent.click(screen.getByLabelText("Kafka"));
  fireEvent.change(amount(), { target: { value: "1500.50" } });
  save();
  await waitFor(() => expect(screen.getByText(a.refundDone)).toBeTruthy());
  const [, request] = post.mock.calls[0]!;
  expect(request.body).toEqual({
    amount_minor: 150_050,
    reason: "window",
    reference: null,
    item_ids: ["c1"],
  });
});

test("refuses too much, and nothing at all", () => {
  fireEvent.change(amount(), { target: { value: "4500.01" } });
  save();
  expect(screen.getByText(/between 0 and/)).toBeTruthy();
  fireEvent.change(amount(), { target: { value: "0" } });
  for (const name of ["Kubernetes", "Kafka"]) fireEvent.click(screen.getByLabelText(name));
  save();
  expect(screen.getByText(a.refundNothing)).toBeTruthy();
  expect(post).not.toHaveBeenCalled();
});

test("a retry after an error sends the same key", async () => {
  post.mockResolvedValueOnce({ response: new Response(null, { status: 500 }), error: {} });
  save();
  await waitFor(() => expect(screen.getByText(en.errors.generic)).toBeTruthy());
  save();
  await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
  const keys = post.mock.calls.map(([, request]) => request.params.header["idempotency-key"]);
  expect(keys[0]).toBe(keys[1]);
});
