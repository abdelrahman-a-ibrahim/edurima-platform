/**
 * Account area of the header. Logged in: "My learning" + log out. Logged out:
 * the "Log in" button. Reads the visitor's session (cookies), so it is
 * rendered inside <Suspense> by the header, with "Log in" as the fallback.
 *
 * If the 15-minute access token expired but a refresh session exists, the
 * logged-out view also mounts <SilentRefresh/>, which renews the session in
 * the background and re-renders (tokens renew silently, by design).
 */
import Link from "next/link";

import { LogoutButton } from "@/components/logout-button";
import { SilentRefresh } from "@/components/session/silent-refresh";
import { ButtonLink, buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { getCurrentUser, hasRenewableSession } from "@/lib/session";

/** The logged-out state (also used as the Suspense fallback). */
export function LoginButton({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <ButtonLink href={`/${locale}/login`} className="ms-2 hidden md:inline-flex">
      {t.nav.login}
    </ButtonLink>
  );
}

export async function HeaderAccount({ locale, t }: { locale: Locale; t: Dictionary }) {
  const user = await getCurrentUser();
  if (!user) {
    return (
      <>
        <LoginButton locale={locale} t={t} />
        {(await hasRenewableSession()) && <SilentRefresh />}
      </>
    );
  }
  return (
    <div className="ms-2 hidden items-center gap-2 md:flex">
      {/* Admins get a shortcut to the admin panel (#112). */}
      {user.role === "admin" && (
        <ButtonLink href={`/${locale}/admin`} variant="pill" className="h-10">
          {t.nav.admin}
        </ButtonLink>
      )}
      <ButtonLink href={`/${locale}/dashboard`}>{t.nav.dashboard}</ButtonLink>
      <LogoutButton label={t.nav.logout} busyLabel={t.auth.loggingOut} home={`/${locale}`} />
    </div>
  );
}

/** Mobile menu's logged-out state (also its Suspense fallback). */
export function MobileLogin({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <Link href={`/${locale}/login`} className={buttonClass("primary", "mt-2")}>
      {t.nav.login}
    </Link>
  );
}

/** Account part of the mobile menu: "My learning" + log out, or "Log in". */
export async function MobileAccount({ locale, t }: { locale: Locale; t: Dictionary }) {
  const user = await getCurrentUser();
  if (!user) return <MobileLogin locale={locale} t={t} />;
  return (
    <div className="mt-2 flex flex-col gap-2">
      {user.role === "admin" && (
        <Link href={`/${locale}/admin`} className={buttonClass("pill")}>
          {t.nav.admin}
        </Link>
      )}
      <Link href={`/${locale}/dashboard`} className={buttonClass("primary")}>
        {t.nav.dashboard}
      </Link>
      <LogoutButton label={t.nav.logout} busyLabel={t.auth.loggingOut} home={`/${locale}`} />
    </div>
  );
}
