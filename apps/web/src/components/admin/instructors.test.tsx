/** The admin's side of becoming an instructor (#476). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { ApplicationDecision } from "./application-decision";
import { InstructorInvitations } from "./instructor-invitations";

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

const t = en as unknown as Dictionary;
const a = en.adminInstructors;
const ok = (data?: object) => ({ data, response: new Response(null, { status: 200 }) });
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const mona = { id: "a1", full_name: "Mona Adel" };

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

test("approving asks once more, by name", async () => {
  post.mockResolvedValue(ok());
  render(<ApplicationDecision application={mona} t={t} />);
  fireEvent.click(button(a.approve));
  expect(post).not.toHaveBeenCalled();
  expect(screen.getByText(/We send Mona Adel a congratulations email/)).toBeTruthy();
  fireEvent.click(button(a.approveYes));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(post.mock.calls[0]![0]).toContain("/approve");
});

test("rejecting needs a reason, and sends it", async () => {
  post.mockResolvedValue(ok());
  render(<ApplicationDecision application={mona} t={t} />);
  fireEvent.click(button(a.reject));
  const yes = button(a.rejectYes) as HTMLButtonElement;
  expect(yes.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(a.reason), { target: { value: "Add a video." } });
  expect(yes.disabled).toBe(false);
  fireEvent.click(yes);
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(post.mock.calls[0]![0]).toContain("/reject");
  expect(post.mock.calls[0]![1].body).toEqual({ reason: "Add a video." });
});

test("a decision that came too late says so", async () => {
  post.mockResolvedValue({
    error: { code: "conflict", reason: "application_decided" },
    response: new Response(null, { status: 409 }),
  });
  render(<ApplicationDecision application={mona} t={t} />);
  fireEvent.click(button(a.approve));
  fireEvent.click(button(a.approveYes));
  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toBe(en.errors.conflict_application_decided),
  );
});

const invitation = {
  id: "i1",
  email: "omar@example.com",
  locale: "ar",
  expires_at: "2027-01-09T10:00:00Z",
  accepted_at: null,
  expired: false,
  user_id: null,
};

test("an invitation is sent in the chosen language, and named", async () => {
  post.mockResolvedValue(ok({ ...invitation, email: "mona@example.com" }));
  render(<InstructorInvitations invitations={[]} locale="en" t={t} />);
  const field = screen.getByLabelText(a.email) as HTMLInputElement;
  fireEvent.change(field, { target: { value: "Mona@example.com" } });
  fireEvent.click(screen.getByLabelText(a.languages.ar));
  fireEvent.click(button(a.invite));
  await waitFor(() => screen.getByText(/We sent an invitation to mona@example.com/));
  expect(post.mock.calls[0]![1].body).toEqual({ email: "Mona@example.com", locale: "ar" });
  expect(field.value).toBe("");
});

test("an open invitation can be sent again or taken back", async () => {
  post.mockResolvedValue(ok(invitation));
  del.mockResolvedValue(ok());
  render(<InstructorInvitations invitations={[invitation]} locale="en" t={t} />);
  fireEvent.click(button(new RegExp(`^${a.sendAgain}`)));
  await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
  // In the language it had, whatever the form says.
  expect(post.mock.calls[0]![1].body).toEqual({ email: invitation.email, locale: "ar" });
  fireEvent.click(button(new RegExp(`^${a.takeBack}`)));
  await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
  expect(del.mock.calls[0]![1].params.path).toEqual({ invitation_id: "i1" });
});
