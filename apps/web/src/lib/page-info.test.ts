/** Every public page has its own title, description and picture, in both languages (#443). */
import { beforeEach, describe, expect, it, vi } from "vitest";

import { STATIC_PATHS } from "@/config/public-pages";
import { locales } from "@/i18n/config";

vi.mock("server-only", () => ({}));
const getCohort = vi.hoisted(() => vi.fn());
vi.mock("@/lib/catalog", () => ({
  getCohort,
  getGame: vi.fn(),
  getRecordedCourse: vi.fn(),
  getSeries: vi.fn(),
  getYoungCourse: vi.fn(),
}));

const getInstructor = vi.hoisted(() => vi.fn());
vi.mock("@/lib/instructors", () => ({ getInstructor }));

const { pageInfo, pageMetadata, pictureOf, pictureUrl } = await import("./page-info");

const cohort = {
  kind: "live",
  audience: "adult",
  status: "open",
  seats_left: 2,
  booking_closes_at: "2999-01-01T00:00:00Z",
  starts_on: "2027-01-24",
  timezone: "Africa/Cairo",
  course_title_en: "Kubernetes",
  course_title_ar: "كوبرنيتس",
  summary_en: "From zero",
  summary_ar: "من الصفر",
};

beforeEach(() => getCohort.mockResolvedValue({ ok: true, data: cohort }));

describe("fixed pages", () => {
  it.each(locales)("all have their own texts (%s)", async (locale) => {
    const infos = await Promise.all(STATIC_PATHS.map((path) => pageInfo(path, locale)));
    STATIC_PATHS.forEach((path, i) => {
      expect(infos[i]?.title, path).toBeTruthy();
      expect(infos[i]?.description, path).toBeTruthy();
    });
    expect(new Set(infos.map((info) => info!.title)).size).toBe(STATIC_PATHS.length);
  });

  it("don't exist for other addresses", async () => {
    for (const path of [
      "/admin",
      "/legal/other",
      "/nextgen/constructor",
      "/courses/live",
      "/a/b/c",
    ])
      expect(await pageInfo(path, "en"), path).toBeNull();
  });
});

describe("an instructor", () => {
  it("is named by the published profile, and has no page without one", async () => {
    getInstructor.mockResolvedValue({
      ok: true,
      data: { name_en: "Mona", name_ar: "منى", headline_en: "SRE", headline_ar: "مهندسة" },
    });
    expect(await pageInfo("/instructors/mona-1a2b", "ar")).toMatchObject({
      title: "منى",
      description: "مهندسة",
    });
    getInstructor.mockResolvedValue({ ok: false, reason: "missing" });
    expect(await pageInfo("/instructors/mona-1a2b", "ar")).toBeNull();
  });
});

describe("a course", () => {
  it("shows its type and start date on the picture", async () => {
    const info = await pageInfo("/courses/live/k8s", "en");
    expect(info).toMatchObject({
      title: "Kubernetes · 24 January 2027",
      picture: {
        title: "Kubernetes",
        badge: "Live course",
        detail: "Starts Sunday, 24 January 2027",
      },
    });
  });

  it("doesn't promise a start that has passed", async () => {
    getCohort.mockResolvedValue({ ok: true, data: { ...cohort, status: "running" } });
    expect((await pageInfo("/courses/live/k8s", "en"))?.picture?.detail).toBeUndefined();
  });

  it("falls back to the general texts when it can't be read", async () => {
    getCohort.mockResolvedValue({ ok: false, reason: "unavailable" });
    expect(await pageMetadata("/courses/live/k8s", "ar")).toEqual({});
  });
});

describe("pictures", () => {
  it("have an address that leads back to their page", () => {
    for (const path of ["", "/help", "/courses/live/k8s"]) {
      const parts = new URL(pictureUrl(path, "ar")).pathname.split("/").slice(3);
      expect(pictureOf(parts)).toBe(path);
    }
    expect(pictureOf(["help"])).toBeNull();
  });
});
