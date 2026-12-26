/**
 * Account area of the header. Logged in: "My learning" + the account menu (#219). Logged out:
 * "Teach with us" (#482) and the "Log in" button. Reads the visitor's session (cookies), so it is
 * rendered inside <Suspense> by the header, with "Log in" as the fallback.
 *
 * If the 15-minute access token expired but a refresh session exists, the
 * logged-out view also mounts <SilentRefresh/>, which renews the session in
 * the background and re-renders (tokens renew silently, by design).
 */
import Link from "next/link";

import { AccountMenu } from "@/components/account-menu";
import { LogoutButton } from "@/components/logout-button";
import { NavLinks } from "@/components/nav-links";
import { SilentRefresh } from "@/components/session/silent-refresh";
import { TeachLink } from "@/components/teach-link";
import { ButtonLink, buttonClass } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { getCurrentUser, hasRenewableSession } from "@/lib/session";

/** The logged-out state (also used as the Suspense fallback). */
export function LoginButton({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <ButtonLink href={`/${locale}/login`} className="ms-2 hidden lg:inline-flex">
      {t.nav.login}
    </ButtonLink>
  );
}

export async function HeaderAccount({ locale, t }: { locale: Locale; t: Dictionary }) {
  const user = await getCurrentUser();
  if (!user) {
    return (
      <>
        {/* From wide screens on; below them it is in the menu and the footer. */}
        <TeachLink
          locale={locale}
          t={t}
          className={buttonClass("pill", "hidden whitespace-nowrap xl:inline-flex")}
        />
        <LoginButton locale={locale} t={t} />
        {(await hasRenewableSession()) && <SilentRefresh />}
      </>
    );
  }
  // Logged in: "My learning" link and the account menu (#219).
  return (
    <AccountMenu
      name={user.full_name}
      login={user.email ?? user.username ?? ""}
      isAdmin={user.role === "admin"}
      locale={locale}
      labels={{
        dashboard: t.nav.dashboard,
        // The community is for adults (#375).
        community: isAvailable("community") && !user.managed ? t.nav.community : null,
        teaching:
          user.role === "instructor"
            ? { groups: t.teaching.title, profile: t.instructors.mine }
            : null,
        admin: t.nav.admin,
        payments: user.role === "admin" ? null : t.payments.title,
        settings: t.nav.settings,
        logout: t.nav.logout,
        loggingOut: t.auth.loggingOut,
        account: t.nav.account,
      }}
    />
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
  if (!user) {
    return (
      <>
        <TeachLink
          locale={locale}
          t={t}
          className="hover:bg-surface-2 rounded-lg border-2 border-transparent px-3 py-2 font-semibold"
        />
        <MobileLogin locale={locale} t={t} />
      </>
    );
  }
  return (
    <div className="border-stroke mt-2 flex flex-col gap-1 border-t pt-2">
      {/* Same highlighted links as the main menu (current page stands out). */}
      <NavLinks
        variant="mobile"
        items={[
          // An instructor's own pages come first (#482).
          ...(user.role === "instructor"
            ? [
                { href: `/${locale}/teaching`, label: t.teaching.title },
                { href: `/${locale}/teaching/profile`, label: t.instructors.mine },
              ]
            : []),
          { href: `/${locale}/dashboard`, label: t.nav.dashboard },
          ...(isAvailable("community") && !user.managed
            ? [{ href: `/${locale}/community`, label: t.nav.community }]
            : []),
          ...(user.role === "admin" ? [{ href: `/${locale}/admin`, label: t.nav.admin }] : []),
          ...(user.role === "admin"
            ? []
            : [{ href: `/${locale}/orders`, label: t.payments.title }]),
          { href: `/${locale}/settings`, label: t.nav.settings },
        ]}
      />
      <LogoutButton
        label={t.nav.logout}
        busyLabel={t.auth.loggingOut}
        home={`/${locale}`}
        className="text-danger hover:bg-danger/5 rounded-lg px-3 py-2 text-start font-semibold"
      />
    </div>
  );
}
