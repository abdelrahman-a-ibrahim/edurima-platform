/**
 * Site header: logo, main navigation, language and theme switches.
 * The account menu (login state) is added with the auth pages (#11).
 */
import Image from "next/image";
import Link from "next/link";

import { LanguageSwitcher } from "@/components/language-switcher";
import { ThemeToggle } from "@/components/theme-toggle";
import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

export function SiteHeader({ locale, t }: { locale: Locale; t: Dictionary }) {
  const other: Locale = locale === "ar" ? "en" : "ar";
  return (
    <header className="border-stroke bg-page/90 border-b backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-3">
        <Link href={`/${locale}`} className="flex items-center gap-2" aria-label="Edurima">
          <Image
            src="/brand/logo.svg"
            alt=""
            width={32}
            height={32}
            priority
            className="dark:rounded-md dark:bg-white dark:p-0.5"
          />
          <Image
            src="/brand/wordmark.svg"
            alt="Edurima"
            width={110}
            height={24}
            className="dark:brightness-0 dark:invert"
          />
        </Link>
        <nav className="ms-6 hidden gap-4 text-sm font-medium sm:flex" aria-label="Main">
          <Link href={`/${locale}/cohorts`} className="hover:text-accent">
            {t.nav.cohorts}
          </Link>
          <Link href={`/${locale}/dashboard`} className="hover:text-accent">
            {t.nav.dashboard}
          </Link>
        </nav>
        <div className="ms-auto flex items-center gap-1">
          <LanguageSwitcher target={other} text={t.nav.language} label={t.nav.languageLabel} />
          <ThemeToggle label={t.nav.themeLabel} />
          <ButtonLink href={`/${locale}/login`} variant="secondary" className="ms-2">
            {t.nav.login}
          </ButtonLink>
        </div>
      </div>
    </header>
  );
}
