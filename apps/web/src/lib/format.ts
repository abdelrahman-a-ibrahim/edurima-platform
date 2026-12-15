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

/** Format the time of an ISO datetime in a time zone, e.g. "20:00". */
export function formatTime(value: string, locale: string, timeZone: string): string {
  return new Intl.DateTimeFormat(intlLocale(locale), {
    hour: "numeric",
    minute: "2-digit",
    timeZone,
  }).format(new Date(value));
}

/** Date and time together, e.g. "Thursday, 17 December 2026, 13:53" ("، " in Arabic). */
export function formatDateTime(value: string, locale: string, timeZone: string): string {
  const sep = locale === "ar" ? "، " : ", ";
  return formatDate(value, locale, timeZone) + sep + formatTime(value, locale, timeZone);
}

/** Plain amount for typing into banking apps: 4500 or 4500.50 (no currency, no separators). */
export function plainAmount(minor: number): string {
  return minor % 100 === 0 ? String(minor / 100) : (minor / 100).toFixed(2);
}
