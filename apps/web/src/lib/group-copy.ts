/**
 * Dates of a copied group (#447), as the server computes them: every lecture moves
 * by the days between the two start dates and keeps its local time.
 */
import { utcToZoned, zonedToUtcIso } from "./format";

const DAY = 86_400_000;

/** Whole days from one "YYYY-MM-DD" to another. */
export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(to) - Date.parse(from)) / DAY);
}

/** The start of a lecture in the copy, as a UTC time. */
export function movedStart(
  startsAt: string,
  oldStart: string,
  newStart: string,
  timeZone: string,
): string {
  const { date, time } = utcToZoned(startsAt, timeZone);
  const moved = new Date(Date.parse(date) + daysBetween(oldStart, newStart) * DAY);
  return zonedToUtcIso(moved.toISOString().slice(0, 10), time, timeZone);
}

/** A free address for the copy in most cases: the course and its new start date. */
export function copySlug(courseSlug: string, startsOn: string): string {
  // 80 is the longest address; the date must stay whole.
  return `${courseSlug.slice(0, 80 - startsOn.length - 1).replace(/-+$/, "")}-${startsOn}`;
}
