/**
 * Load the UI dictionary for a locale (server only: dictionaries never ship
 * whole to the browser; pages pass down just the strings a client component needs).
 */
import "server-only";

import type { Locale } from "./config";
import type en from "./dictionaries/en.json";

/** The dictionary shape, taken from the English file (Arabic must match it; see tests). */
export type Dictionary = typeof en;

const loaders: Record<Locale, () => Promise<Dictionary>> = {
  en: () => import("./dictionaries/en.json").then((m) => m.default),
  ar: () => import("./dictionaries/ar.json").then((m) => m.default),
};

/** Return the dictionary for `locale`. */
export async function getDictionary(locale: Locale): Promise<Dictionary> {
  return loaders[locale]();
}
