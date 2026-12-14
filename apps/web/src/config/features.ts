/**
 * Feature switches: which products are live and which are still being built.
 *
 * The whole product range is visible in the UI from day one; a feature marked
 * "soon" shows a friendly "under construction" page instead of its real screens.
 * Launching a feature = changing one line here (and shipping its screens).
 */

export type FeatureKey = "liveCourses" | "recordedCourses" | "workshops" | "labs" | "consulting";
export type FeatureStatus = "available" | "soon";

export const features: Record<FeatureKey, FeatureStatus> = {
  // Phase 1: live courses (run as cohorts) launch first.
  liveCourses: "available",
  // Phase 2: recorded courses, built from live-course recordings.
  recordedCourses: "soon",
  // One-time short live events (e.g. "Build an MCP server" in 2 hours).
  workshops: "soon",
  // Phase 3: hands-on labs in the browser.
  labs: "soon",
  // Expertise on request: consultations, reviews, team training.
  consulting: "soon",
};

/** True when the feature is live. */
export function isAvailable(key: FeatureKey): boolean {
  return features[key] === "available";
}

/** Where each product lives in the site (localised by prefixing /ar or /en). */
export const featurePaths: Record<FeatureKey, string> = {
  liveCourses: "/courses",
  recordedCourses: "/courses/recorded",
  workshops: "/courses/workshops",
  labs: "/labs",
  consulting: "/consulting",
};
