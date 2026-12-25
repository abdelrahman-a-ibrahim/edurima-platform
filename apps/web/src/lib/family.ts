/** Families (#373): ages, and the guardian's children for Server Components. */
import type { components } from "./api/schema";

export type Child = components["schemas"]["ChildOut"];
export type StudentReport = components["schemas"]["StudentReport"];
export type FamilyRules = components["schemas"]["RulesOut"];

/** Full years between a "YYYY-MM-DD" birth date and `today` (same format); null if unreadable. */
export function ageOn(birthDate: string, today: string): number | null {
  const [born, now] = [birthDate, today].map((d) => /^(\d{4})-(\d\d-\d\d)$/.exec(d));
  if (!born || !now) return null;
  // Month and day compare as text; the API counts the same way.
  return Number(now[1]) - Number(born[1]) - (now[2] >= born[2] ? 0 : 1);
}

/** Today's date in Cairo, where the API counts ages. */
export function cairoToday(now = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Cairo" }).format(now);
}

/** Lectures attended and held, over all of a child's groups. */
export function attendanceOf(report: Pick<StudentReport, "groups">): {
  attended: number;
  held: number;
} {
  return report.groups.reduce(
    (sum, g) => ({ attended: sum.attended + g.attended, held: sum.held + g.held }),
    { attended: 0, held: 0 },
  );
}
