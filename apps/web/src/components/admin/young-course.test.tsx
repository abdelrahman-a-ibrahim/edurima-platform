/** The NextGen editor sends the profile and the curriculum as the admin left them (#370). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminYoung } from "@/lib/admin";

import { YoungCourse } from "./young-course";

// The API client and the router are the edges: record the calls and answer "ok".
const { api, refresh } = vi.hoisted(() => ({
  api: { PUT: vi.fn(), DELETE: vi.fn() },
  refresh: vi.fn(),
}));
vi.mock("@/lib/api/client", () => ({ api, withRefresh: (call: () => unknown) => call() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const t = en as unknown as Dictionary;
const y = en.adminYoung;
const unit = (title: string) => ({ title_en: title, title_ar: title, body_en: "", body_ar: "" });
const young: AdminYoung = {
  profile: {
    subject: "ai",
    age_min: 12,
    age_max: 14,
    secondary: false,
    position: 0,
    needs_en: "",
    needs_ar: "",
    project_en: "",
    project_ar: "",
  },
  units: [unit("First"), unit("Second")],
};
const show = (state: AdminYoung) =>
  render(<YoungCourse courseId="c1" young={state} locale="en" t={t} />);

beforeEach(() => {
  for (const call of Object.values(api)) {
    call.mockResolvedValue({ response: new Response(null, { status: 200 }) });
  }
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

test("an adults' course shows the form only when asked", async () => {
  show({ profile: null, units: [] });
  expect(screen.queryByLabelText(y.subject)).toBeNull();
  fireEvent.click(screen.getByText(y.open));
  fireEvent.change(screen.getByLabelText(y.ageMax), { target: { value: "17" } });
  fireEvent.click(screen.getByText(y.join));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(api.PUT.mock.calls[0]![1].body).toMatchObject({
    subject: "programming",
    age_min: 9,
    age_max: 17,
  });
});

test("ages in the wrong order can't be saved", () => {
  show(young);
  fireEvent.change(screen.getByLabelText(y.ageMin), { target: { value: "16" } });
  expect(screen.getByText(y.errAges)).toBeTruthy();
  expect(screen.getByText(y.save).closest("button")!.disabled).toBe(true);
});

test("units are sent in the order on the page, and need both titles", async () => {
  show(young);
  const save = screen.getByText(y.saveUnits).closest("button")!;
  fireEvent.click(screen.getByLabelText("Move unit 2 up"));
  fireEvent.click(screen.getByText(y.addUnit));
  expect(save.disabled).toBe(true);
  fireEvent.change(screen.getAllByLabelText(y.unitTitleEn)[2]!, { target: { value: "Third" } });
  fireEvent.change(screen.getAllByLabelText(y.unitTitleAr)[2]!, { target: { value: "الثالثة" } });
  fireEvent.click(save);
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  const sent = api.PUT.mock.calls[0]![1].body.units as { title_en: string }[];
  expect(sent.map((u) => u.title_en)).toEqual(["Second", "First", "Third"]);
});

test("leaving the section asks first and explains a refusal", async () => {
  api.DELETE.mockResolvedValue({
    response: new Response(null, { status: 409 }),
    error: { code: "conflict", reason: "has_cohorts" },
  });
  show(young);
  fireEvent.click(screen.getByText(y.leave));
  expect(api.DELETE).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText(y.leaveYes));
  expect(await screen.findByText(y.errHasCohorts)).toBeTruthy();
});
