/**
 * Booking state of a cohort, shared by the catalog card, course page and
 * checkout. Booking closes an hour before the first lecture; the API sends that
 * moment (`booking_closes_at`) and enforces it again at checkout.
 */

type Bookable = { status: string; seats_left: number; booking_closes_at: string | null };

/** "open", "closed" (too close to the first lecture, or past it), "full" or "running". */
export function bookingState(cohort: Bookable, now: number = Date.now()): string {
  if (cohort.status !== "open") return cohort.status;
  const closesAt = cohort.booking_closes_at;
  if (closesAt && new Date(closesAt).getTime() <= now) return "closed";
  return cohort.seats_left > 0 ? "open" : "full";
}
