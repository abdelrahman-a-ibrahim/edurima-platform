"use client";
/**
 * Switch between Arabic and English while staying on the same page.
 * Saves the choice in a cookie so the proxy remembers it next time.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";

import { type Locale, LOCALE_COOKIE, switchLocalePath } from "@/i18n/config";

export function LanguageSwitcher({
  target,
  text,
  label,
}: {
  target: Locale;
  text: string;
  label: string;
}) {
  const pathname = usePathname() ?? "/";

  // Remember the explicit choice for one year.
  function remember() {
    document.cookie = `${LOCALE_COOKIE}=${target}; path=/; max-age=31536000; samesite=lax`;
  }

  return (
    <Link
      href={switchLocalePath(pathname, target)}
      onClick={remember}
      hrefLang={target}
      lang={target}
      aria-label={label}
      className="text-ink hover:bg-surface rounded-lg px-3 py-2 text-sm font-semibold"
    >
      {text}
    </Link>
  );
}
