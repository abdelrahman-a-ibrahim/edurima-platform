/** Addresses of game files (#406). */
import type { Locale } from "@/i18n/config";

/**
 * The game reads `lang` to show itself in the visitor's language; `v` changes
 * with every new file, so a browser never plays an old copy.
 */
export function gameUrl(path: string, version: string, locale: Locale): string {
  return `${path}?${new URLSearchParams({ lang: locale, v: version })}`;
}
