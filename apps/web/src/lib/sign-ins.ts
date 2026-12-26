/** Where the visitor's account is signed in (#468), for Server Components. */
import "server-only";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

import type { components } from "./api/schema";
import { userApi } from "./api/server";
import { formatDateTime, interpolate } from "./format";

export type SignIn = components["schemas"]["SignInOut"];

/** One line of the list, in the visitor's language. */
export type SignInRow = { id: string; title: string; details: string[]; current: boolean };

/** The live sessions, last used first; null: they couldn't be read. */
export async function getSignIns(): Promise<SignIn[] | null> {
  try {
    const { data } = await (await userApi()).GET("/me/sign-ins");
    return data ?? null;
  } catch {
    return null;
  }
}

/** "Chrome on Windows", or as much of it as the browser said. */
function signInTitle(s: SignIn, t: Dictionary["signIns"]): string {
  if (s.browser && s.system) return interpolate(t.on, { browser: s.browser, system: s.system });
  return s.browser ?? s.system ?? t.unknown;
}

/** The texts of a line. Made on the server: browsers name countries differently. */
export function signInRow(s: SignIn, locale: Locale, t: Dictionary["signIns"]): SignInRow {
  const when = (value: string) => formatDateTime(value, locale, "Africa/Cairo");
  const country = s.country && new Intl.DisplayNames([locale], { type: "region" }).of(s.country);
  return {
    id: s.id,
    title: signInTitle(s, t),
    details: [
      ...(country ? [country] : []),
      interpolate(t.lastUsed, { when: when(s.last_used_at) }),
      interpolate(t.firstUsed, { when: when(s.first_used_at) }),
    ],
    current: s.current,
  };
}
