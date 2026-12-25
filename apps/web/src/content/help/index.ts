/** Entry point for the help page's questions (#446). */
import type { Locale } from "@/i18n/config";

import { helpAr } from "./ar";
import { helpEn } from "./en";
import type { HelpTopic } from "./types";

export type { HelpItem, HelpTopic } from "./types";

/** The questions in a language, by topic. */
export function getHelp(locale: Locale): HelpTopic[] {
  return locale === "ar" ? helpAr : helpEn;
}
