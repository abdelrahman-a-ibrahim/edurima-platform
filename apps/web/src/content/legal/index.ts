/**
 * Entry point for the legal texts (#24): pick a document in a language.
 */
import type { Locale } from "@/i18n/config";

import { legalAr } from "./ar";
import { legalEn } from "./en";
import type { LegalDoc, LegalDocKey } from "./types";

export * from "./types";

const BY_LOCALE: Record<Locale, Record<LegalDocKey, LegalDoc>> = { ar: legalAr, en: legalEn };

/** The document `key` in `locale`. */
export function getLegalDoc(locale: Locale, key: LegalDocKey): LegalDoc {
  return BY_LOCALE[locale][key];
}
