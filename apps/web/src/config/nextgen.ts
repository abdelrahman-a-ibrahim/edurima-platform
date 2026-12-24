/**
 * Age groups of Edurima NextGen (#371): courses for ages 9 to 17.
 *
 * A group is a page, not a rule: a course belongs to every group its ages touch,
 * so changing a course's ages in the admin panel is enough to move it. The
 * secondary school track is chosen course by course in the admin panel.
 */
export const AGE_GROUPS = [
  { slug: "9-11", min: 9, max: 11, tone: "bg-sun" },
  { slug: "12-14", min: 12, max: 14, tone: "bg-teal" },
  { slug: "15-17", min: 15, max: 17, tone: "bg-accent" },
] as const;

export type AgeGroup = (typeof AGE_GROUPS)[number];
export type AgeGroupSlug = AgeGroup["slug"];

/** The page that needs no age: secondary school students know what they study. */
export const SECONDARY = "secondary";

/** Subjects, in the order of the pages. */
export const SUBJECTS = ["programming", "ai"] as const;

type Ages = { age_min: number; age_max: number; secondary: boolean };

/** Whether a course is listed on the page `slug`. */
export function listedOn(course: Ages, slug: AgeGroupSlug | typeof SECONDARY): boolean {
  if (slug === SECONDARY) return course.secondary;
  const group = AGE_GROUPS.find((g) => g.slug === slug);
  return group !== undefined && course.age_min <= group.max && course.age_max >= group.min;
}

/** A page's slug from the URL, or null. */
export function groupPage(slug: string): AgeGroupSlug | typeof SECONDARY | null {
  if (slug === SECONDARY) return SECONDARY;
  return AGE_GROUPS.find((g) => g.slug === slug)?.slug ?? null;
}
