/**
 * Who may open an account (#373), under the sign-up form. The same rule covers
 * "Continue with Google", which has no box to tick.
 */
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatNumber, interpolate } from "@/lib/format";

export function AgeNote({
  locale,
  age,
  t,
}: {
  locale: Locale;
  age: number;
  t: Pick<Dictionary, "auth">;
}) {
  return (
    <p className="border-stroke text-ink-muted mt-6 border-t pt-4 text-sm">
      {interpolate(t.auth.ageNote, { n: formatNumber(age, locale) })}{" "}
      <Link href={`/${locale}/family`} className="text-accent font-semibold">
        {t.auth.ageNoteLink}
      </Link>
    </p>
  );
}
