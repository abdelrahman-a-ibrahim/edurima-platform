/** Setting a lower price for a group until a moment (#485). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { EarlyPrice } from "./early-price";

// The API client and the router are the edges.
const { put, del } = vi.hoisted(() => ({ put: vi.fn(), del: vi.fn() }));
vi.mock("@/lib/api/client", () => ({
  api: { PUT: put, DELETE: del },
  withRefresh: (call: () => unknown) => call(),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

const t = en as unknown as Dictionary;
const a = en.adminCohorts;
const EARLY = {
  price_egp_minor: 400000,
  price_usd_minor: null,
  until: "2027-01-10T21:59:00Z",
  active: true,
};
const ok = (early: unknown) => ({ data: { early }, response: new Response(null, { status: 200 }) });
const show = (early: typeof EARLY | null) =>
  render(<EarlyPrice cohortId="g" timeZone="Africa/Cairo" early={early} locale="en" t={t} />);

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

test("the moment is read in the group's time zone", async () => {
  put.mockResolvedValue(ok(EARLY));
  show(null);
  const type = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  type(a.earlyEgp, "4000");
  type(a.earlyDate, "2027-01-10");
  fireEvent.click(screen.getByRole("button", { name: a.earlySave }));
  // 23:59 in Cairo is 21:59 UTC in winter.
  await waitFor(() => screen.getByRole("status"));
  const { until, ...body } = put.mock.calls[0]![1].body;
  expect(new Date(until).toISOString()).toBe("2027-01-10T21:59:00.000Z");
  expect(body).toEqual({ price_egp_minor: 400000, price_usd_minor: null });
});

test("one that is over says so and can be removed", async () => {
  del.mockResolvedValue(ok(null));
  show({ ...EARLY, active: false });
  expect(screen.getByRole("status").textContent).toMatch(/doesn't count/);
  fireEvent.click(screen.getByRole("button", { name: a.earlyRemove }));
  await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
});
