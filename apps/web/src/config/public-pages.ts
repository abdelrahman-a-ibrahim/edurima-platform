/**
 * Public pages that always exist, without their language prefix. The sitemap
 * lists them, and a test checks that each has its own title and description.
 */
import { AUDIENCES } from "@/config/institutions";
import { AGE_GROUPS, SECONDARY } from "@/config/nextgen";

export const STATIC_PATHS = [
  "",
  "/courses",
  "/courses/recorded",
  "/courses/workshops",
  "/labs",
  "/nextgen",
  ...AGE_GROUPS.map((g) => `/nextgen/${g.slug}`),
  `/nextgen/${SECONDARY}`,
  "/nextgen/games",
  "/institutions",
  ...AUDIENCES.map((a) => `/institutions/${a.slug}`),
  "/institutions/curriculum",
  "/teach-with-us",
  "/help",
  "/signup",
  "/login",
  "/legal/terms",
  "/legal/privacy",
  "/legal/refunds",
  "/legal/cookies",
  "/legal/young",
];
