/**
 * Course reviews (#458), for Server Components: those of a course page, the
 * courses the visitor can review, and the admin's list. Request-time reads:
 * call inside <Suspense>.
 */
import "server-only";

import type { components } from "./api/schema";
import { publicApi, userApi } from "./api/server";
import type { Loaded } from "./catalog";

type Schemas = components["schemas"];
export type CourseReviews = Schemas["CourseReviewsOut"];
export type Reviewable = Schemas["ReviewableOut"];
export type AdminReview = Schemas["AdminReviewOut"];
export type ReviewStatus = AdminReview["status"];

/** Published reviews of a course; null when they can't be loaded (the course matters more). */
export async function getCourseReviews(slug: string): Promise<CourseReviews | null> {
  try {
    const { data, response } = await publicApi.GET("/catalog/courses/{slug}/reviews", {
      params: { path: { slug } },
    });
    return response.ok && data ? data : null;
  } catch {
    return null;
  }
}

/** Courses the visitor or their children finished, with the review if there is one. */
export async function getMyReviews(): Promise<Loaded<Reviewable[]>> {
  try {
    const { data, response } = await (await userApi()).GET("/me/reviews");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Reviews for admins: those that wait (oldest first), the published or the hidden ones. */
export async function listAdminReviews(status: ReviewStatus): Promise<Loaded<AdminReview[]>> {
  try {
    const { data, response } = await (
      await userApi()
    ).GET("/admin/reviews", { params: { query: { status } } });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
