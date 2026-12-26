/**
 * "Teach with us" (#482), for people who aren't logged in. A student never sees it,
 * and an instructor doesn't need it. Reads cookies: render it inside Suspense, with
 * nothing as the fallback, so it never flashes for somebody who is logged in.
 */
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { isVisitor } from "@/lib/session";

export async function TeachLink({
  locale,
  t,
  className,
}: {
  locale: Locale;
  t: Dictionary;
  className: string;
}) {
  if (!(await isVisitor())) return null;
  return (
    <Link href={`/${locale}/teach-with-us`} className={className}>
      {t.teach.title}
    </Link>
  );
}
