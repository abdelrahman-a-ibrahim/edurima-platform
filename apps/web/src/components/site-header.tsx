/**
 * Site header, matching edurima.com: brand lockup with the coloured slogan on
 * one side; navigation, language and theme pills and the login button on the
 * other. Social links live in the footer to keep this bar focused.
 * The logged-in account menu replaces "Log in" with the auth pages (#11).
 */
import Link from "next/link";

import { BrandLockup } from "@/components/brand-lockup";
import { LanguageSwitcher } from "@/components/language-switcher";
import { MobileMenu } from "@/components/mobile-menu";
import { ThemeToggle } from "@/components/theme-toggle";
import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

export function SiteHeader({ locale, t }: { locale: Locale; t: Dictionary }) {
  const other: Locale = locale === "ar" ? "en" : "ar";
  return (
    <header className="border-stroke bg-page/85 sticky top-0 z-40 border-b backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-4">
        <BrandLockup locale={locale} t={t} />

        {/* Main navigation (on small screens it moves into the mobile menu). */}
        <nav className="hidden items-center gap-6 text-sm font-semibold md:flex" aria-label="Main">
          <Link href={`/${locale}/cohorts`} className="hover:text-accent">
            {t.nav.cohorts}
          </Link>
          <Link href={`/${locale}/dashboard`} className="hover:text-accent">
            {t.nav.dashboard}
          </Link>
        </nav>

        {/* Preferences and account actions, pushed to the far end (left in Arabic). */}
        <div className="ms-auto flex items-center gap-2">
          <LanguageSwitcher target={other} text={t.nav.language} label={t.nav.languageLabel} />
          <ThemeToggle toDark={t.nav.themeToDark} toLight={t.nav.themeToLight} />
          <ButtonLink href={`/${locale}/login`} className="ms-2 hidden md:inline-flex">
            {t.nav.login}
          </ButtonLink>
          {/* Small screens: the links and login live in a menu. */}
          <MobileMenu
            label={t.nav.menu}
            links={[
              { href: `/${locale}/cohorts`, label: t.nav.cohorts },
              { href: `/${locale}/dashboard`, label: t.nav.dashboard },
            ]}
            login={{ href: `/${locale}/login`, label: t.nav.login }}
          />
        </div>
      </div>
    </header>
  );
}
