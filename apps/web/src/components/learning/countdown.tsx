"use client";
/**
 * "Starts in 2 days" / "تبدأ خلال يومين" countdown to a lecture, or "Live now"
 * while it runs. Uses Intl.RelativeTimeFormat so wording and digits are
 * natural in each language. Ticks every 15 seconds.
 */
import { useEffect, useState } from "react";

import type { Locale } from "@/i18n/config";
import { interpolate } from "@/lib/format";

/** Largest sensible unit: days, then hours, then minutes. */
function relative(ms: number, locale: Locale): string {
  const rtf = new Intl.RelativeTimeFormat(locale === "ar" ? "ar-EG" : "en-GB", { numeric: "auto" });
  const minutes = Math.max(1, Math.round(ms / 60_000));
  if (minutes < 60) return rtf.format(minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (hours < 48) return rtf.format(hours, "hour");
  return rtf.format(Math.round(hours / 24), "day");
}

export function Countdown({
  startsAt,
  endsAt,
  locale,
  startsIn,
  liveNow,
}: {
  startsAt: string;
  /** End time in ms (start + duration). */
  endsAt: number;
  locale: Locale;
  /** Template like "Starts {when}". */
  startsIn: string;
  liveNow: string;
}) {
  const [now, setNow] = useState(() => Date.now());

  // Tick often enough for minute precision.
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 15_000);
    return () => clearInterval(id);
  }, []);

  const start = new Date(startsAt).getTime();
  if (now >= start && now < endsAt) {
    return (
      <span className="text-danger inline-flex items-center gap-1.5 font-semibold">
        <span className="bg-danger size-2 animate-pulse rounded-full" aria-hidden />
        {liveNow}
      </span>
    );
  }
  // Server and browser clocks differ slightly: the text may change on hydration.
  return (
    <span suppressHydrationWarning className="font-semibold">
      {interpolate(startsIn, { when: relative(start - now, locale) })}
    </span>
  );
}
