/** Replace `{name}` placeholders in a translated string, e.g. "Sent to {email}". */
export function interpolate(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => values[key] ?? match);
}

/**
 * Return `next` if it is a safe in-app path for this locale, else `fallback`.
 * Prevents open redirects like ?next=https://evil.example.
 */
export function safeNext(
  next: string | null | undefined,
  locale: string,
  fallback: string,
): string {
  return next && next.startsWith(`/${locale}/`) && !next.startsWith("//") ? next : fallback;
}

/** BCP 47 locale used for numbers and dates (Arabic digits in Egypt's style). */
function intlLocale(locale: string): string {
  return locale === "ar" ? "ar-EG" : "en-GB";
}

/** Format an amount in minor units (piasters/cents), e.g. 450000 EGP -> "4,500 EGP". */
export function formatMoney(minor: number, currency: string, locale: string): string {
  return new Intl.NumberFormat(intlLocale(locale), {
    style: "currency",
    currency,
    maximumFractionDigits: minor % 100 === 0 ? 0 : 2,
  }).format(minor / 100);
}

/** Format a plain number with the locale's digits (Arabic-Indic in Arabic). */
export function formatNumber(value: number, locale: string): string {
  return new Intl.NumberFormat(intlLocale(locale)).format(value);
}

/** Minutes with the right plural: Arabic says "٥ دقائق" but "١٥ دقيقة". */
export function formatMinutes(value: number, locale: string): string {
  return new Intl.NumberFormat(intlLocale(locale), {
    style: "unit",
    unit: "minute",
    unitDisplay: locale === "ar" ? "long" : "short",
  }).format(value);
}

/** Format a date (YYYY-MM-DD or ISO datetime) as a long date, e.g. "Sunday, 24 January 2027". */
export function formatDate(value: string, locale: string, timeZone: string): string {
  return new Intl.DateTimeFormat(intlLocale(locale), {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone,
  }).format(new Date(value));
}

/** The month of a "YYYY-MM-DD" day: "January 2027" (sales, #436). */
export function formatMonth(day: string, locale: string): string {
  return new Intl.DateTimeFormat(intlLocale(locale), {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));
}

/** A calendar day without the weekday, in Cairo: "24 January 2027" (certificates, #425). */
export function formatDay(value: string, locale: string): string {
  return new Intl.DateTimeFormat(intlLocale(locale), {
    dateStyle: "long",
    timeZone: "Africa/Cairo",
  }).format(new Date(value));
}

/** Offset of a time zone from GMT at a moment, e.g. "GMT+2" (Cairo in winter; +3 in summer). */
export function gmtOffset(value: string, timeZone: string): string {
  const minutes = Math.round(zoneOffsetMs(new Date(value).getTime(), timeZone) / 60_000);
  if (minutes === 0) return "GMT";
  const abs = Math.abs(minutes);
  const rest = abs % 60 ? `:${String(abs % 60).padStart(2, "0")}` : "";
  return `GMT${minutes > 0 ? "+" : "-"}${Math.floor(abs / 60)}${rest}`;
}

/**
 * Format the time of an ISO datetime in a time zone, e.g. "20:00 (GMT+2)".
 * The offset is always shown: students live in several countries.
 */
export function formatTime(value: string, locale: string, timeZone: string): string {
  const time = new Intl.DateTimeFormat(intlLocale(locale), {
    hour: "numeric",
    minute: "2-digit",
    timeZone,
  }).format(new Date(value));
  return `${time} (${gmtOffset(value, timeZone)})`;
}

/** Date and time together, e.g. "Thursday, 17 December 2026, 13:53 (GMT+2)" ("، " in Arabic). */
export function formatDateTime(value: string, locale: string, timeZone: string): string {
  const sep = locale === "ar" ? "، " : ", ";
  return formatDate(value, locale, timeZone) + sep + formatTime(value, locale, timeZone);
}

/**
 * Default name of a group: the course and its full start date, because several
 * groups can start in the same month. Western digits in both languages, e.g.
 * "Kubernetes, 24 January 2027 group" / "Kubernetes، مجموعة 24 يناير 2027".
 */
export function groupName(courseTitle: string, startsOn: string, locale: string): string {
  const day = new Intl.DateTimeFormat(locale === "ar" ? "ar-EG-u-nu-latn" : "en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(startsOn));
  return locale === "ar" ? `${courseTitle}، مجموعة ${day}` : `${courseTitle}, ${day} group`;
}

/** Plain amount for typing into banking apps: 4500 or 4500.50 (no currency, no separators). */
export function plainAmount(minor: number): string {
  return minor % 100 === 0 ? String(minor / 100) : (minor / 100).toFixed(2);
}

/** Offset of `timeZone` from UTC at instant `utcMs`, in ms (e.g. +2h for Cairo in winter). */
function zoneOffsetMs(utcMs: number, timeZone: string): number {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).formatToParts(new Date(utcMs));
  const get = (type: string) => Number(parts.find((p) => p.type === type)?.value);
  // Whole seconds only: the formatter drops milliseconds.
  const asUtc = Date.UTC(
    get("year"),
    get("month") - 1,
    get("day"),
    get("hour"),
    get("minute"),
    get("second"),
  );
  return asUtc - Math.floor(utcMs / 1000) * 1000;
}

/**
 * Wall-clock date and time in a time zone -> UTC ISO string, e.g.
 * ("2027-01-24", "20:00", "Africa/Cairo") -> "2027-01-24T18:00:00.000Z".
 * Used by admin forms, where times are entered in the cohort's own zone.
 */
export function zonedToUtcIso(date: string, time: string, timeZone: string): string {
  const [y, m, d] = date.split("-").map(Number);
  const [h, min] = time.split(":").map(Number);
  const wall = Date.UTC(y!, m! - 1, d!, h!, min!);
  // Two passes so times near a daylight-saving change get the right offset.
  let utc = wall - zoneOffsetMs(wall, timeZone);
  utc = wall - zoneOffsetMs(utc, timeZone);
  return new Date(utc).toISOString();
}

/** UTC ISO -> wall-clock { date: "YYYY-MM-DD", time: "HH:MM" } in a time zone (form defaults). */
export function utcToZoned(iso: string, timeZone: string): { date: string; time: string } {
  const local = new Date(new Date(iso).getTime() + zoneOffsetMs(new Date(iso).getTime(), timeZone));
  const [date, rest] = local.toISOString().split("T");
  return { date: date!, time: rest!.slice(0, 5) };
}

/** Length of a video: "4:05" or "1:02:09". */
export function formatDuration(seconds: number): string {
  const total = Math.round(seconds);
  const pad = (n: number) => String(n).padStart(2, "0");
  const minutes = Math.floor(total / 60);
  const hours = Math.floor(minutes / 60);
  return hours > 0
    ? `${hours}:${pad(minutes % 60)}:${pad(total % 60)}`
    : `${minutes}:${pad(total % 60)}`;
}

/** File size in KB or MB, e.g. "2.4 MB". */
export function formatBytes(bytes: number, locale: string): string {
  const mb = bytes >= 1_000_000;
  return new Intl.NumberFormat(locale === "ar" ? "ar-EG" : "en-GB", {
    style: "unit",
    unit: mb ? "megabyte" : "kilobyte",
    maximumFractionDigits: mb ? 1 : 0,
  }).format(mb ? bytes / 1_000_000 : Math.max(1, bytes / 1000));
}
