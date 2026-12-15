/**
 * Admin sections (#112): where each lives and whether it is built yet.
 * Shared by the side navigation and the overview page.
 */
import type { Dictionary } from "@/i18n/get-dictionary";

export type AdminSection = {
  /** Path under /{locale}/admin. */
  path: string;
  label: keyof Dictionary["admin"];
  body: keyof Dictionary["admin"];
  /** False until the section's screens ship (shown with a "Soon" tag). */
  ready: boolean;
};

export const ADMIN_SECTIONS: AdminSection[] = [
  { path: "/orders", label: "orders", body: "ordersBody", ready: false },
  { path: "/cohorts", label: "cohorts", body: "cohortsBody", ready: false },
  { path: "/enrollments", label: "enrollments", body: "enrollmentsBody", ready: false },
  { path: "/coupons", label: "coupons", body: "couponsBody", ready: false },
];
