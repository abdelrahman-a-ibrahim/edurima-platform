/** Structured data: safe inside HTML, and the same prices and dates as the page (#443). */
import { describe, expect, it } from "vitest";

import type { CohortDetail, YoungCourseDetail } from "@/lib/catalog";
import type { CourseReviews } from "@/lib/reviews";
import {
  breadcrumbs,
  isoDuration,
  liveCourse,
  ratings,
  toScriptJson,
  youngCourse,
} from "./structured-data";

const place = { site: "https://www.example.com", path: "/courses/live/k8s", locale: "en" } as const;

// A group with two lectures; the last one is after midnight in UTC terms of the day before.
const cohort = {
  slug: "k8s",
  kind: "live",
  audience: "adult",
  status: "open",
  seats_left: 3,
  booking_closes_at: "2999-01-01T00:00:00Z",
  starts_on: "2027-01-24",
  timezone: "Africa/Cairo",
  teaching_language: "mixed",
  name_en: "January group",
  name_ar: "مجموعة يناير",
  course_title_en: "Kubernetes",
  course_title_ar: "كوبرنيتس",
  summary_en: "From zero </script><script>alert(1)</script>",
  summary_ar: "من الصفر",
  price: { egp_minor: 450050, usd_minor: 9000 },
  sessions: [
    { position: 1, starts_at: "2027-01-24T18:00:00Z", duration_minutes: 120 },
    { position: 2, starts_at: "2027-01-31T22:30:00Z", duration_minutes: 90 },
  ],
} as unknown as CohortDetail;

describe("toScriptJson", () => {
  it("keeps text of admins inside the script element, unchanged for the reader", () => {
    const json = toScriptJson(liveCourse(place, cohort));
    expect(json).not.toMatch(/[<>&\u2028\u2029]/);
    expect(JSON.parse(json).description).toBe(cohort.summary_en);
  });
});

describe("liveCourse", () => {
  it("has the group's prices, dates and length", () => {
    const data = JSON.parse(toScriptJson(liveCourse(place, cohort)));
    expect(data.offers).toMatchObject([
      { price: "4500.50", priceCurrency: "EGP", availability: "https://schema.org/InStock" },
      { price: "90", priceCurrency: "USD" },
    ]);
    // 22:30 UTC on 31 January is already 1 February in Cairo.
    expect(data.hasCourseInstance).toMatchObject([
      { startDate: "2027-01-24", endDate: "2027-02-01", courseWorkload: "PT3H30M" },
    ]);
    expect(data.inLanguage).toEqual(["ar", "en"]);
    expect(data.url).toBe("https://www.example.com/en/courses/live/k8s");
  });

  it("says when a group is full or closed", () => {
    const offerOf = (change: Partial<CohortDetail>) =>
      (liveCourse(place, { ...cohort, ...change }).offers as { availability: string }[])[0]!;
    expect(offerOf({ seats_left: 0 }).availability).toBe("https://schema.org/SoldOut");
    expect(offerOf({ status: "running" }).availability).toBe("https://schema.org/OutOfStock");
  });
});

describe("youngCourse", () => {
  const course = {
    kind: "live",
    title_en: "Python",
    title_ar: "بايثون",
    summary_en: "",
    summary_ar: "",
    age_min: 12,
    age_max: 14,
    teaching_language: "ar",
    price: { egp_minor: 0, usd_minor: 0 },
    groups: [cohort],
  } as unknown as YoungCourseDetail;

  it("has no offer before the price is announced", () => {
    const data = JSON.parse(toScriptJson(youngCourse(place, course, null)));
    expect(data.offers).toBeUndefined();
    expect(data.hasCourseInstance[0].offers).toBeUndefined();
    expect(data.typicalAgeRange).toBe("12-14");
  });

  it("gives each group its own price", () => {
    const priced = { ...course, price: { egp_minor: 300000, usd_minor: 6000 } };
    const data = JSON.parse(toScriptJson(youngCourse(place, priced, null)));
    expect(data.offers[0].price).toBe("3000");
    expect(data.hasCourseInstance[0].offers[0].price).toBe("4500.50");
  });
});

describe("ratings", () => {
  const review = { id: "1", rating: 5, text: "Good", by_guardian: false, month: "2027-03" };
  const reviews: CourseReviews = {
    published: 3,
    average: 4.7,
    needed: 3,
    hidden: 1,
    waiting: 0,
    reviews: [
      { ...review, name: "Mona" },
      { ...review, name: "", by_guardian: true },
    ],
  };

  it("says what the page says: the average of all, and only reviews with a name", () => {
    const data = ratings(reviews);
    expect(data.aggregateRating).toMatchObject({ ratingValue: 4.7, reviewCount: 3 });
    expect(data.review).toMatchObject([{ author: { name: "Mona" }, reviewBody: "Good" }]);
  });

  it("says nothing while there are too few", () => {
    expect(ratings({ ...reviews, average: null })).toEqual({});
    expect(ratings(null)).toEqual({});
  });
});

describe("helpers", () => {
  it("writes lengths as ISO 8601", () => {
    expect([0, 45, 60, 150].map(isoDuration)).toEqual(["PT0M", "PT45M", "PT1H", "PT2H30M"]);
  });

  it("numbers the steps to a page", () => {
    const data = breadcrumbs({ ...place, locale: "ar" }, [
      { name: "إديوريما", path: "" },
      { name: "الدورات", path: "/courses" },
    ]);
    expect(data.itemListElement).toMatchObject([
      { position: 1, item: "https://www.example.com/ar" },
      { position: 2, item: "https://www.example.com/ar/courses" },
    ]);
  });
});
