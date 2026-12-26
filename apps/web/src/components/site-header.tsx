/**
 * Site header, matching edurima.com: brand lockup with the coloured slogan on
 * one side; navigation, language and theme pills and the login button on the
 * other. Social links live in the footer to keep this bar focused.
 */
import { Suspense } from "react";

import { BrandLockup } from "@/components/brand-lockup";
import {
  HeaderAccount,
  LoginButton,
  MobileAccount,
  MobileLogin,
} from "@/components/header-account";
import { LanguageSwitcher, LanguageSwitcherLink } from "@/components/language-switcher";
import { MobileMenu } from "@/components/mobile-menu";
import { NavLinks, NavLinksView } from "@/components/nav-links";
import { ThemeToggle } from "@/components/theme-toggle";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

// Main navigation: every product area (unlaunched ones open their coming-soon page).
const MAIN_LINKS = [
  { path: "/courses", label: "courses" },
  { path: "/courses/workshops", label: "workshops" },
  { path: "/labs", label: "labs" },
  { path: "/nextgen", label: "nextgen" },
  { path: "/institutions", label: "consulting" },
] as const;

export function SiteHeader({ locale, t }: { locale: Locale; t: Dictionary }) {
  const other: Locale = locale === "ar" ? "en" : "ar";
  const links = MAIN_LINKS.map((l) => ({ href: `/${locale}${l.path}`, label: t.nav[l.label] }));
  return (
    <header className="border-stroke bg-page/85 sticky top-0 z-40 border-b backdrop-blur-md">
      <div className="mx-auto grid max-w-6xl grid-cols-[auto_1fr] items-center gap-3 px-4 py-4 lg:grid-cols-[auto_1fr_auto] lg:gap-6 xl:gap-4">
        <BrandLockup locale={locale} t={t} />

        {/* Main navigation, centred between the logo and the buttons, which differ in width (on phones and tablets it moves into the mobile menu,
            and the header becomes two columns: logo block, then actions). */}
        <nav
          className="hidden items-center gap-2 justify-self-center text-sm lg:flex xl:gap-0"
          aria-label="Main"
        >
          <Suspense fallback={<NavLinksView items={links} variant="desktop" />}>
            <NavLinks items={links} variant="desktop" />
          </Suspense>
        </nav>

        {/* Preferences and account actions at the far end (left in Arabic). */}
        <div className="col-start-2 flex items-center gap-2 justify-self-end lg:col-start-3">
          {/* usePathname() is request data on dynamic routes: keep it inside Suspense.
              The fallback is the same pill linking to the other language's home. */}
          <Suspense
            fallback={
              <LanguageSwitcherLink
                target={other}
                href={`/${other}`}
                text={t.nav.language}
                short={t.nav.languageShort}
                label={t.nav.languageLabel}
              />
            }
          >
            <LanguageSwitcher
              target={other}
              text={t.nav.language}
              short={t.nav.languageShort}
              label={t.nav.languageLabel}
            />
          </Suspense>
          <ThemeToggle toDark={t.nav.themeToDark} toLight={t.nav.themeToLight} />
          {/* Account: "Log in", or "My learning" + log out (needs the session, so streamed). */}
          <Suspense fallback={<LoginButton locale={locale} t={t} />}>
            <HeaderAccount locale={locale} t={t} />
          </Suspense>
          {/* Phones and tablets: the links and login live in a menu. */}
          <MobileMenu
            label={t.nav.menu}
            links={
              <Suspense fallback={<NavLinksView items={links} variant="mobile" />}>
                <NavLinks items={links} variant="mobile" />
              </Suspense>
            }
            account={
              <Suspense fallback={<MobileLogin locale={locale} t={t} />}>
                <MobileAccount locale={locale} t={t} />
              </Suspense>
            }
          />
        </div>
      </div>
    </header>
  );
}
