/** The emails of a person and sending a failed one again (#488). */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { EmailList } from "./email-list";

// The API client and the router are the edges.
const { post } = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("@/lib/api/client", () => ({
  api: { POST: post },
  withRefresh: (call: () => unknown) => call(),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

const e = en.adminEmails;
const at = "2027-01-20T10:00:00Z";
const email = { created_at: at, at, can_retry: false };

afterEach(cleanup);

test("only a failed email that still makes sense can be sent again", async () => {
  post.mockResolvedValue({ data: { count: 1 }, response: new Response(null, { status: 200 }) });
  render(
    <EmailList
      emails={[
        { ...email, id: "1", kind: "payment_receipt", state: "sent" },
        { ...email, id: "2", kind: "password_reset_email", state: "failed" },
        { ...email, id: "3", kind: "refund", state: "failed", can_retry: true },
      ]}
      locale="en"
      t={en as unknown as Dictionary}
    />,
  );
  expect(screen.getByText(e.kinds.payment_receipt)).toBeTruthy();
  expect(screen.getByText(e.tooLate)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: e.again }));
  expect(await screen.findByText(e.queued)).toBeTruthy();
  expect(post.mock.calls[0]![1].body).toEqual({ ids: ["3"] });
});
