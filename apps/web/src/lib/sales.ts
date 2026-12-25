/** The days of the sales report (#436), as "YYYY-MM-DD" in Cairo. */

export type Range = { from: string; to: string };

/** The API answers at most a year at a time. */
export const MAX_SALES_DAYS = 366;

/** A real calendar day in the query, else undefined. */
function day(value: string | string[] | undefined): string | undefined {
  if (typeof value !== "string" || !/^\d{4}-\d\d-\d\d$/.test(value)) return undefined;
  const parsed = new Date(`${value}T00:00:00Z`);
  // "2027-02-31" is read as a day in March, or not at all.
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(value)
    ? value
    : undefined;
}

/** The ranges people ask for most: this month, the last one, and this year. */
export function salesPresets(today: string): Record<"thisMonth" | "lastMonth" | "thisYear", Range> {
  const [year, month] = today.split("-").map(Number) as [number, number];
  const iso = (y: number, m: number, d: number) =>
    new Date(Date.UTC(y, m, d)).toISOString().slice(0, 10);
  return {
    thisMonth: { from: iso(year, month - 1, 1), to: today },
    // Day 0 is the last day of the month before.
    lastMonth: { from: iso(year, month - 2, 1), to: iso(year, month - 1, 0) },
    thisYear: { from: iso(year, 0, 1), to: today },
  };
}

/** The range in the page's address; this month when it is missing or can't be answered. */
export function salesRange(
  query: { from?: string | string[]; to?: string | string[] },
  today: string,
): Range & { valid: boolean } {
  const asked = query.from !== undefined || query.to !== undefined;
  const [from, to] = [day(query.from), day(query.to)];
  if (from && to) {
    const days = (Date.parse(to) - Date.parse(from)) / 86_400_000 + 1;
    if (days >= 1 && days <= MAX_SALES_DAYS) return { from, to, valid: true };
  }
  return { ...salesPresets(today).thisMonth, valid: !asked };
}
