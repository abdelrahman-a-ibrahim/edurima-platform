/**
 * Tests for the display helpers: money in minor units, dates/times in a
 * cohort's own time zone, and safe redirect targets.
 */
import { describe, expect, it } from "vitest";

import {
  formatDate,
  formatDateTime,
  formatDay,
  formatMoney,
  formatMinutes,
  formatNumber,
  formatTime,
  interpolate,
  plainAmount,
  utcToZoned,
  zonedToUtcIso,
  safeNext,
  groupName,
  formatBytes,
  formatDuration,
} from "./format";

describe("formatMoney", () => {
  // Minor units are converted to whole currency units.
  it("formats EGP and USD from minor units", () => {
    expect(formatMoney(450000, "EGP", "en")).toMatch(/4,500/);
    expect(formatMoney(9900, "USD", "en")).toMatch(/\$99/);
  });

  // Arabic uses Arabic-Indic digits for the Egyptian locale.
  it("uses Arabic digits in Arabic", () => {
    expect(formatMoney(450000, "EGP", "ar")).toMatch(/٤٬?٥٠٠/);
  });
});

describe("formatDate / formatTime", () => {
  // 19:00 UTC is 21:00 in Cairo in winter (UTC+2).
  const instant = "2027-01-15T19:00:00Z";

  it("shows the date in the given time zone", () => {
    expect(formatDate(instant, "en", "Africa/Cairo")).toMatch(/15 January 2027/);
    // Certificates: no weekday, always the day in Cairo (22:30 UTC is already tomorrow there).
    expect(formatDay("2027-01-14T22:30:00Z", "en")).toBe("15 January 2027");
    expect(formatDay("2027-01-14T22:30:00Z", "ar")).toBe("١٥ يناير ٢٠٢٧");
  });

  it("joins date and time", () => {
    expect(formatDateTime(instant, "en", "Africa/Cairo")).toMatch(/2027, 21:00 \(GMT\+2\)$/);
  });

  it("shows the time in the given time zone", () => {
    expect(formatTime(instant, "en", "Africa/Cairo")).toMatch(/21:00/);
    // Cairo moves to GMT+3 in summer; the label follows the date.
    expect(formatTime("2027-07-15T18:00:00Z", "en", "Africa/Cairo")).toBe("21:00 (GMT+3)");
    expect(formatTime(instant, "en", "UTC")).toMatch(/\(GMT\)$/);
  });
});

describe("plainAmount", () => {
  it("gives digits a banking app accepts", () => {
    expect(plainAmount(450000)).toBe("4500");
    expect(plainAmount(450050)).toBe("4500.50");
  });
});

describe("formatMinutes", () => {
  it("uses the right plural in both languages", () => {
    expect(formatMinutes(5, "ar")).toBe("٥ دقائق");
    expect(formatMinutes(15, "ar")).toBe("١٥ دقيقة");
    expect(formatMinutes(15, "en")).toBe("15 mins");
  });
});

describe("formatNumber", () => {
  it("localizes digits", () => {
    expect(formatNumber(120, "en")).toBe("120");
    expect(formatNumber(120, "ar")).toBe("١٢٠");
  });
});

describe("interpolate / safeNext", () => {
  it("fills placeholders", () => {
    expect(interpolate("{n} seats left", { n: "3" })).toBe("3 seats left");
  });

  // Only same-site paths are accepted as redirect targets.
  it("rejects off-site redirects", () => {
    expect(safeNext("//evil.com", "en", "/en")).toBe("/en");
    expect(safeNext("https://evil.com", "en", "/en")).toBe("/en");
    expect(safeNext(null, "en", "/en")).toBe("/en");
    expect(safeNext("/en/dashboard", "en", "/en")).toBe("/en/dashboard");
  });
});

describe("zonedToUtcIso / utcToZoned", () => {
  // Cairo is UTC+2 in January; Riyadh is UTC+3 all year.
  it("converts wall-clock time in a zone to UTC and back", () => {
    expect(zonedToUtcIso("2027-01-24", "20:00", "Africa/Cairo")).toBe("2027-01-24T18:00:00.000Z");
    expect(zonedToUtcIso("2027-01-24", "20:00", "Asia/Riyadh")).toBe("2027-01-24T17:00:00.000Z");
    expect(utcToZoned("2027-01-24T18:00:00Z", "Africa/Cairo")).toEqual({
      date: "2027-01-24",
      time: "20:00",
    });
  });
});

describe("groupName", () => {
  it("names a group by its full start date, so groups in one month differ", () => {
    expect(groupName("Kubernetes", "2027-01-24", "en")).toBe("Kubernetes, 24 January 2027 group");
    expect(groupName("Kubernetes", "2027-01-24", "ar")).toBe("Kubernetes، مجموعة 24 يناير 2027");
    expect(groupName("Kubernetes", "2027-01-10", "en")).not.toBe(
      groupName("Kubernetes", "2027-01-24", "en"),
    );
  });
});

describe("formatDuration and formatBytes", () => {
  it("shows hours only when there are any", () => {
    expect(formatDuration(5)).toBe("0:05");
    expect(formatDuration(245.4)).toBe("4:05");
    expect(formatDuration(3729)).toBe("1:02:09");
  });

  it("picks a unit people read easily", () => {
    expect(formatBytes(10, "en")).toBe("1 kB");
    expect(formatBytes(2_440_000, "en")).toBe("2.4 MB");
  });
});
