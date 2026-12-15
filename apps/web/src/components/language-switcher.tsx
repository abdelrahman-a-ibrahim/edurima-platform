"use client";
/**
 * Switch between Arabic and English while staying on the same page (pill
 * button, as on edurima.com). Saves the choice in a cookie for the proxy.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";

import { buttonClass } from "@/components/ui/button";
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
  return (
    <LanguageSwitcherLink
      target={target}
      href={switchLocalePath(pathname, target)}
      text={text}
      label={label}
    />
  );
}

/** The pill link itself; also the Suspense fallback (links to the other language's home). */
export function LanguageSwitcherLink({
  target,
  href,
  text,
  label,
}: {
  target: Locale;
  href: string;
  text: string;
  label: string;
}) {
  // Remember the explicit choice for one year.
  function remember() {
    document.cookie = `${LOCALE_COOKIE}=${target}; path=/; max-age=31536000; samesite=lax`;
  }

  return (
    <Link
      href={href}
      onClick={remember}
      hrefLang={target}
      lang={target}
      aria-label={label}
      className={buttonClass("pill", "h-10")}
    >
      {text}
    </Link>
  );
}
