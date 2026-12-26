/**
 * Admin sections (#112): where each lives and whether it is built yet.
 * Shared by the side navigation and the overview page.
 */
import { isAvailable } from "@/config/features";
import type { Dictionary } from "@/i18n/get-dictionary";

export type AdminSection = {
  /** Path under /{locale}/admin. */
  path: string;
  label: keyof Dictionary["admin"];
  body: keyof Dictionary["admin"];
  /** False until the section's screens ship (shown with a "Soon" tag). */
  ready: boolean;
  /** Icon (see components/admin/section-icon.tsx) and its tile colour (#219). */
  icon:
    | "orders"
    | "sales"
    | "courses"
    | "cohorts"
    | "enrollments"
    | "people"
    | "coupons"
    | "leads"
    | "videos"
    | "series"
    | "community"
    | "protection"
    | "young"
    | "games"
    | "points"
    | "organisations"
    | "projects"
    | "reviews"
    | "instructors"
    | "settings"
    | "emails"
    | "audit";
  tone: string;
};

export const ADMIN_SECTIONS: AdminSection[] = [
  {
    path: "/orders",
    label: "orders",
    body: "ordersBody",
    ready: true,
    icon: "orders",
    tone: "bg-accent",
  },
  {
    path: "/sales",
    label: "sales",
    body: "salesBody",
    ready: true,
    icon: "sales",
    tone: "bg-coral",
  },
  {
    path: "/courses",
    label: "courses",
    body: "coursesBody",
    ready: true,
    icon: "courses",
    tone: "bg-teal",
  },
  {
    path: "/series",
    label: "series",
    body: "seriesBody",
    ready: true,
    icon: "series",
    tone: "bg-slogan-1",
  },
  {
    path: "/videos",
    label: "videos",
    body: "videosBody",
    ready: true,
    icon: "videos",
    tone: "bg-accent",
  },
  {
    path: "/cohorts",
    label: "cohorts",
    body: "cohortsBody",
    ready: true,
    icon: "cohorts",
    tone: "bg-coral",
  },
  {
    path: "/enrollments",
    label: "enrollments",
    body: "enrollmentsBody",
    ready: true,
    icon: "enrollments",
    tone: "bg-slogan-1",
  },
  {
    path: "/people",
    label: "people",
    body: "peopleBody",
    ready: true,
    icon: "people",
    tone: "bg-accent",
  },
  {
    path: "/young-students",
    label: "young",
    body: "youngBody",
    ready: true,
    icon: "young",
    tone: "bg-teal",
  },
  {
    path: "/games",
    label: "games",
    body: "gamesBody",
    ready: true,
    icon: "games",
    tone: "bg-coral",
  },
  {
    path: "/points",
    label: "points",
    body: "pointsBody",
    ready: true,
    icon: "points",
    tone: "bg-sun",
  },
  {
    path: "/coupons",
    label: "coupons",
    body: "couponsBody",
    ready: true,
    icon: "coupons",
    tone: "bg-sun",
  },
  {
    path: "/requests",
    label: "leads",
    body: "leadsBody",
    ready: true,
    icon: "leads",
    tone: "bg-coral",
  },
  {
    path: "/organisations",
    label: "organisations",
    body: "organisationsBody",
    ready: true,
    icon: "organisations",
    tone: "bg-accent",
  },
  {
    path: "/projects",
    label: "projects",
    body: "projectsBody",
    ready: true,
    icon: "projects",
    tone: "bg-slogan-1",
  },
  {
    path: "/reviews",
    label: "reviews",
    body: "reviewsBody",
    ready: true,
    icon: "reviews",
    tone: "bg-sun",
  },
  {
    path: "/instructors",
    label: "instructors",
    body: "instructorsBody",
    ready: true,
    icon: "instructors",
    tone: "bg-teal",
  },
  {
    path: "/community",
    label: "community",
    body: "communityBody",
    ready: isAvailable("community"),
    icon: "community",
    tone: "bg-teal",
  },
  {
    path: "/protection",
    label: "protection",
    body: "protectionBody",
    // Only our apps can report attempts (#169).
    ready: isAvailable("apps"),
    icon: "protection",
    tone: "bg-sun",
  },
  {
    path: "/settings",
    label: "settings",
    body: "settingsBody",
    ready: true,
    icon: "settings",
    tone: "bg-slogan-1",
  },
  {
    path: "/emails",
    label: "emails",
    body: "emailsBody",
    ready: true,
    icon: "emails",
    tone: "bg-coral",
  },
  {
    path: "/audit",
    label: "audit",
    body: "auditBody",
    ready: true,
    icon: "audit",
    tone: "bg-teal",
  },
];
