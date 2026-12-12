/**
 * Locale configuration shared by the proxy, layouts and components.
 *
 * Arabic is the default (Edurima's main audience); English is fully supported.
 * Every page lives under /ar/... or /en/..., and the document direction follows
 * the locale (Arabic is right-to-left).
 */

export const locales = ["ar", "en"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "ar";

// Cookie remembering an explicit language choice (set by the language switcher).
export const LOCALE_COOKIE = "NEXT_LOCALE";

/** Type guard: is `value` a supported locale? */
export function isLocale(value: string): value is Locale {
  return (locales as readonly string[]).includes(value);
}

/** Text direction for a locale. */
export function dir(locale: Locale): "rtl" | "ltr" {
  return locale === "ar" ? "rtl" : "ltr";
}

/**
 * Pick the best supported locale from an Accept-Language header.
 * Small built-in parser (no dependency): honours q-values and language prefixes,
 * e.g. "en-GB,en;q=0.9,ar;q=0.8" -> "en".
 */
export function negotiateLocale(acceptLanguage: string | null | undefined): Locale {
  if (!acceptLanguage) return defaultLocale;
  const ranked = acceptLanguage
    .split(",")
    .map((part) => {
      const [tag, ...params] = part.trim().split(";");
      const q = params.find((p) => p.trim().startsWith("q="));
      return { lang: tag.trim().toLowerCase().split("-")[0], q: q ? Number(q.split("=")[1]) : 1 };
    })
    .filter((entry) => entry.lang && !Number.isNaN(entry.q))
    .sort((a, b) => b.q - a.q);
  const match = ranked.find((entry) => isLocale(entry.lang));
  return match ? (match.lang as Locale) : defaultLocale;
}

/** Return `pathname` with its locale prefix replaced by `locale`. */
export function switchLocalePath(pathname: string, locale: Locale): string {
  const segments = pathname.split("/");
  if (segments.length > 1 && isLocale(segments[1])) {
    segments[1] = locale;
    return segments.join("/") || `/${locale}`;
  }
  return `/${locale}${pathname === "/" ? "" : pathname}`;
}
