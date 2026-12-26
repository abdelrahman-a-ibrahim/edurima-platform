/** Applying without an account, the emailed link, and the two sides of the login (#482). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { LoginForm } from "@/components/auth/login-form";
import { LEGAL_UPDATED } from "@/content/legal";
import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";

import { ApplicationForm } from "./application-form";
import { OpenAccount } from "./open-account";

// The API client, the address bar and full page loads are the edges.
const { post, get, go, query } = vi.hoisted(() => ({
  post: vi.fn(),
  get: vi.fn(),
  go: vi.fn(),
  query: { value: "" },
}));
vi.mock("@/lib/api/client", () => ({
  api: { POST: post, GET: get },
  withRefresh: (call: () => unknown) => call(),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(query.value) }));
vi.mock("@/lib/full-load", () => ({ replaceWithFullLoad: go }));

const t = en as unknown as Dictionary;
const x = en.teach;
const answer = (status: number, rest: object = {}) => ({
  ...rest,
  response: new Response(null, { status }),
});
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  query.value = "";
});

test("a visitor applies, and reads where the answer goes", async () => {
  post.mockResolvedValue(answer(202, { data: {} }));
  render(<ApplicationForm locale="ar" t={t} />);
  type(x.name, "Mona Adel");
  type(x.email, "mona@example.com");
  type(x.topic, "Kubernetes");
  type(x.about, "Eight years of running clusters.");
  press(x.send);
  await waitFor(() => screen.getByText(/the answer comes to mona@example.com/));
  expect(post.mock.calls[0]![0]).toBe("/instructor-applications");
  expect(post.mock.calls[0]![1].body).toEqual({
    full_name: "Mona Adel",
    email: "mona@example.com",
    locale: "ar",
    topic: "Kubernetes",
    about: "Eight years of running clusters.",
    link: null,
    website: "",
  });
});

const invitation = {
  email: "mona@example.com",
  full_name: "Mona Adel",
  has_account: false,
  expires_at: "2027-01-09T10:00:00Z",
};

test("somebody new chooses a password behind the link", async () => {
  query.value = "token=secret";
  post.mockResolvedValueOnce(answer(200, { data: invitation }));
  post.mockResolvedValue(answer(204));
  render(<OpenAccount locale="en" t={t} />);
  await waitFor(() => screen.getByText("mona@example.com"));
  type(en.auth.password, "a long password 12");
  // The browser stops the form until the terms are accepted (#486).
  press(x.openSubmit);
  expect(post).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("checkbox"));
  press(x.openSubmit);
  await waitFor(() => screen.getByText(x.openDoneTitle));
  expect(post.mock.calls[1]![1].body).toEqual({
    token: "secret",
    full_name: "Mona Adel",
    password: "a long password 12",
    terms: { version: LEGAL_UPDATED, locale: "en" },
  });
  // Somebody else's session in this browser stays.
  expect(post).toHaveBeenCalledTimes(2);
  expect(screen.getByRole("link").getAttribute("href")).toBe(
    "/en/login?as=instructor&next=/en/teaching/profile",
  );
});

test("somebody with an account only confirms, and is signed out", async () => {
  query.value = "token=secret";
  post.mockResolvedValueOnce(answer(200, { data: { ...invitation, has_account: true } }));
  post.mockResolvedValue(answer(204));
  render(<OpenAccount locale="en" t={t} />);
  await waitFor(() => screen.getByText(x.openHasAccount));
  expect(screen.queryByLabelText(en.auth.password)).toBeNull();
  press(x.openConfirm);
  await waitFor(() => screen.getByText(x.openDoneTitle));
  expect(post.mock.calls[1]![1].body).toEqual({ token: "secret" });
  expect(post.mock.calls[2]![0]).toBe("/auth/logout");
});

test("a dead link says what to do", async () => {
  post.mockResolvedValue(answer(404, { error: { code: "not_found" } }));
  render(<OpenAccount locale="en" t={t} />);
  await waitFor(() => screen.getByText(x.openGoneTitle));
});

async function login(side: "student" | "instructor") {
  render(<LoginForm locale="en" side={side} teach={x.title} t={t} />);
  type(en.auth.emailOrUsername, "mona@example.com");
  type(en.auth.password, "secret");
  press(en.auth.loginSubmit);
  await waitFor(() => expect(post).toHaveBeenCalled());
}

test("each side says who logs in, and offers its own way to an account", async () => {
  post.mockResolvedValue(answer(200, { data: { role: "student" } }));
  get.mockResolvedValue(answer(200, { data: { role: "student" } }));
  await login("student");
  expect(post.mock.calls[0]![1].body.as_instructor).toBe(false);
  expect(screen.queryByText(x.title)).toBeNull();
  await waitFor(() => expect(go).toHaveBeenCalledWith("/en/dashboard"));
});

test("a student's account is refused on the instructor's side", async () => {
  post.mockResolvedValue(answer(403, { error: { code: "not_instructor" } }));
  await login("instructor");
  expect(post.mock.calls[0]![1].body.as_instructor).toBe(true);
  await waitFor(() => screen.getByText(en.errors.not_instructor));
  expect(screen.getByText(x.title).getAttribute("href")).toBe("/en/teach-with-us");
  expect(screen.queryByText(en.auth.signupSubmit)).toBeNull();
  expect(go).not.toHaveBeenCalled();
});
