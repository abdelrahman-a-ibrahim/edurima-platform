/**
 * The sample curriculum for schools (#385): pick it in a language. It is content,
 * not interface text, so it lives here and not in the dictionaries.
 */
import type { Locale } from "@/i18n/config";

import { ar } from "./ar";
import { en } from "./en";
import type { Curriculum } from "./types";

export * from "./types";

const BY_LOCALE: Record<Locale, Curriculum> = { ar, en };

/** The curriculum in `locale`. */
export function getCurriculum(locale: Locale): Curriculum {
  return BY_LOCALE[locale];
}
