/** The admin's community forms send what the API expects, and ask before what can't be undone (#361). */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminSpace } from "@/lib/admin";

import { ReportActions } from "./report-actions";
import { SpaceControls, SpaceForm } from "./space-form";

// The API client and the router are the edges: record the calls and answer "ok".
const { api, refresh } = vi.hoisted(() => ({
  api: { POST: vi.fn(), PUT: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() },
  refresh: vi.fn(),
}));
vi.mock("@/lib/api/client", () => ({ api, withRefresh: (call: () => unknown) => call() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const t = en as unknown as Dictionary;
const c = en.adminCommunity;
const space: AdminSpace = {
  id: "s1",
  slug: "general",
  title_en: "General",
  title_ar: "عام",
  description_en: "",
  description_ar: "",
  course_id: null,
  staff_posts_only: false,
  position: 4,
  archived: false,
  post_count: 2,
};

beforeEach(() => {
  for (const call of Object.values(api)) {
    call.mockResolvedValue({ response: new Response(null, { status: 200 }) });
  }
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.restoreAllMocks();
});

test("taking down asks first, and does nothing when the admin says no", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  render(<ReportActions target={{ comment_id: "c1" }} authorId="u1" suspended={false} t={t} />);
  fireEvent.click(screen.getByText(c.takeDown));
  expect(api.POST).not.toHaveBeenCalled();

  confirm.mockReturnValue(true);
  fireEvent.click(screen.getByText(c.takeDown));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(api.POST).toHaveBeenCalledWith("/admin/community/reports/decide", {
    body: { comment_id: "c1", keep: false },
  });
});

test("an open-ended suspension is sent without days", async () => {
  render(<ReportActions target={{ post_id: "p1" }} authorId="u1" suspended={false} t={t} />);
  fireEvent.click(screen.getByText(c.suspend));
  fireEvent.change(screen.getByLabelText(c.length), { target: { value: "open" } });
  fireEvent.click(screen.getByText(c.suspendSend));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(api.PUT).toHaveBeenCalledWith("/admin/community/members/{user_id}/suspension", {
    params: { path: { user_id: "u1" } },
    body: { days: null, reason: "" },
  });
});

test("a suspended writer can't be suspended again", () => {
  render(<ReportActions target={{ post_id: "p1" }} authorId="u1" suspended t={t} />);
  expect(screen.queryByText(c.suspend)).toBeNull();
});

test("a new space can belong to a course; an existing one can't change that", () => {
  const { rerender } = render(
    <SpaceForm key="new" courses={[{ id: "k1", name: "Kubernetes" }]} t={t} />,
  );
  expect(screen.getByLabelText(c.course)).toBeTruthy();
  expect(screen.getByLabelText(c.slug)).toBeTruthy();
  rerender(<SpaceForm key="edit" space={space} t={t} />);
  expect(screen.queryByLabelText(c.course)).toBeNull();
  expect(screen.queryByLabelText(c.slug)).toBeNull();
});

test("closing a space keeps its other settings", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  render(<SpaceControls space={space} t={t} />);
  fireEvent.click(screen.getByText(c.close));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(api.PATCH.mock.calls[0][1].body).toMatchObject({
    title_en: "General",
    position: 4,
    archived: true,
  });
});
