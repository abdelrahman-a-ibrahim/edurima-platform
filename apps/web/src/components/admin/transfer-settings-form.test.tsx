/** Setting where students send InstaPay transfers (#484). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { TransferSettingsForm } from "./transfer-settings-form";

// The API client is the edge.
const { put } = vi.hoisted(() => ({ put: vi.fn() }));
vi.mock("@/lib/api/client", () => ({
  api: { PUT: put },
  withRefresh: (call: () => unknown) => call(),
}));

const t = en as unknown as Dictionary;
const s = en.adminTransfers;
const EMPTY = { address: null, holder: null, hold_hours: 48, reminder_hours: 12, open: false };
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

test("the first address is saved as the API wrote it, and the warning goes", async () => {
  put.mockResolvedValue({
    data: { ...EMPTY, address: "academy@instapay", holder: "Edurima", open: true },
    response: new Response(null, { status: 200 }),
  });
  render(<TransferSettingsForm initial={EMPTY} t={t} />);
  expect(screen.getByText(s.none)).toBeTruthy();
  type(s.address, " Academy@instapay ");
  type(s.holder, "Edurima");
  fireEvent.click(screen.getByRole("button", { name: s.save }));
  await waitFor(() => screen.getByText(/Students now pay to academy@instapay/));
  expect(put.mock.calls[0]![1].body).toEqual({
    address: "Academy@instapay",
    holder: "Edurima",
    hold_hours: 48,
    reminder_hours: 12,
  });
  expect(screen.queryByText(s.none)).toBeNull();
});

test("a reminder in the first half of the hold isn't sent", () => {
  render(<TransferSettingsForm initial={{ ...EMPTY, address: "a@b", holder: "Me" }} t={t} />);
  type(s.reminder, "25");
  expect(screen.getByText(s.reminderEarly)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: s.save }));
  expect(put).not.toHaveBeenCalled();
});
