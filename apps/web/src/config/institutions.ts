/**
 * The pages for organisations (#380): who they are for, and the services each
 * one sees. The order is the order on the page and in the form; the first
 * service is the one the form starts with.
 */
export const AUDIENCES = [
  {
    slug: "schools",
    orgType: "school",
    tone: "bg-sun",
    services: ["platform_access", "curriculum", "teacher_training"],
  },
  {
    slug: "universities",
    orgType: "university",
    tone: "bg-teal",
    services: ["platform_access", "curriculum", "teacher_training"],
  },
  {
    slug: "companies",
    orgType: "company",
    tone: "bg-accent",
    services: ["team_training", "platform_access", "infra_review", "consultation"],
  },
] as const;

export type Audience = (typeof AUDIENCES)[number];
export type AudienceSlug = Audience["slug"];

/** The audience of a page's URL, or null. */
export function audienceOf(slug: string): Audience | null {
  return AUDIENCES.find((a) => a.slug === slug) ?? null;
}
