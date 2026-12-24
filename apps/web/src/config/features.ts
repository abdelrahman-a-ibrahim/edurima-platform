/**
 * Feature switches: which products are live and which are still being built.
 *
 * The whole product range is visible in the UI from day one; a feature marked
 * "soon" shows a friendly "under construction" page instead of its real screens.
 * Launching a feature = changing one line here (and shipping its screens).
 */

/** The products Edurima sells (each has a name, a description and a page). */
export type ProductKey =
  "liveCourses" | "recordedCourses" | "workshops" | "labs" | "consulting" | "nextgen";

/** Everything that can be switched on: products plus capabilities such as online booking. */
export type FeatureKey = ProductKey | "booking" | "paymob" | "series" | "apps" | "community";
export type FeatureStatus = "available" | "soon";

export const features: Record<FeatureKey, FeatureStatus> = {
  // Phase 1: live courses (run as cohorts) launch first.
  liveCourses: "available",
  // Phase 2: recorded courses, built from live-course recordings. Everything is built (#30):
  // switch it on when the first course is published in the admin panel.
  recordedCourses: "soon",
  // One-time short live events (e.g. "Build an MCP server" in 2 hours), sold as cohorts (#194).
  workshops: "available",
  // Courses of one topic sold together (#322). Nothing shows until a series is published.
  series: "available",
  // Phase 3: hands-on labs in the browser.
  labs: "soon",
  // Expertise on request: consultations, reviews, team training, through a form (#32).
  consulting: "available",
  // Programming and AI for ages 9 to 17 (#369), next to the adults' courses.
  nextgen: "available",
  // Online booking (checkout) for live courses (#104). InstaPay works today.
  booking: "available",
  // Card and mobile-wallet payments through Paymob (#17): waiting for the merchant account.
  paymob: "soon",
  // Discussions between members (#355). Everything is behind login.
  community: "available",
  // Our mobile and desktop apps (#157). Until they exist, admins can't make a course or lesson
  // "app only" (#170): its students would have nowhere to watch it.
  apps: "soon",
};

/** True when the feature is live. */
export function isAvailable(key: FeatureKey): boolean {
  return features[key] === "available";
}

/** Where each product lives in the site (localised by prefixing /ar or /en). */
export const featurePaths: Record<ProductKey, string> = {
  liveCourses: "/courses",
  recordedCourses: "/courses/recorded",
  workshops: "/courses/workshops",
  labs: "/labs",
  consulting: "/consulting",
  nextgen: "/nextgen",
};
