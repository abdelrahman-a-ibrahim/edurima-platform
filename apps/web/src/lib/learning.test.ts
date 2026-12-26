/**
 * Tests for picking upcoming lectures and the next lecture across groups.
 */
import { describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
vi.mock("./api/server", () => ({ userApi: vi.fn() }));

const { nextLecture, upcoming } = await import("./learning");

type S = Parameters<typeof upcoming>[0][number];
const session = (id: string, startsAt: string, status = "scheduled", minutes = 120): S => ({
  id,
  position: 1,
  title_en: id,
  title_ar: id,
  starts_at: startsAt,
  duration_minutes: minutes,
  status,
  join_available: false,
  join_reason: "not_open_yet",
  has_recording: false,
  files: [],
  feedback: null,
});
const now = Date.parse("2027-01-24T18:30:00Z");

describe("upcoming", () => {
  it("keeps running and future lectures, soonest first, and drops ended/cancelled", () => {
    const list = upcoming(
      [
        session("future", "2027-01-31T18:00:00Z"),
        session("running", "2027-01-24T18:00:00Z"),
        session("past", "2027-01-17T18:00:00Z"),
        session("cancelled", "2027-02-07T18:00:00Z", "cancelled"),
        session("ended-early", "2027-01-24T18:00:00Z", "ended"),
      ],
      now,
    );
    expect(list.map((s) => s.id)).toEqual(["running", "future"]);
  });
});

describe("nextLecture", () => {
  it("picks the soonest lecture across groups", () => {
    const cohort = (id: string, sessions: S[]) => ({
      id,
      slug: id,
      name_en: id,
      name_ar: id,
      status: "running",
      timezone: "Africa/Cairo",
      cancel_reason: "",
      app_only: false,
      messages: [],
      sessions,
    });
    const result = nextLecture(
      [
        cohort("k8s", [session("k1", "2027-01-31T18:00:00Z")]),
        cohort("ai", [session("a1", "2027-01-26T18:00:00Z")]),
      ],
      now,
    );
    expect(result?.cohort.id).toBe("ai");
    expect(nextLecture([], now)).toBeNull();
  });
});
