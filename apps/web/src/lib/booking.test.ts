/** Tests for the booking state shown on cohort pages. */
import { describe, expect, it } from "vitest";

import { bookingState } from "./booking";

const CLOSES = "2027-01-24T17:00:00Z"; // First lecture at 18:00 UTC.
const open = { status: "open", seats_left: 3, booking_closes_at: CLOSES };

describe("bookingState", () => {
  it("is open until one hour before the first lecture, then closed", () => {
    expect(bookingState(open, Date.parse("2027-01-24T16:59:59Z"))).toBe("open");
    expect(bookingState(open, Date.parse(CLOSES))).toBe("closed");
    expect(bookingState(open, Date.parse("2027-02-01T00:00:00Z"))).toBe("closed");
  });

  it("reports full and running groups", () => {
    const before = Date.parse("2027-01-01T00:00:00Z");
    expect(bookingState({ ...open, seats_left: 0 }, before)).toBe("full");
    expect(bookingState({ ...open, status: "running" }, before)).toBe("running");
  });

  it("stays open when no lecture is scheduled yet", () => {
    expect(bookingState({ ...open, booking_closes_at: null })).toBe("open");
  });
});
