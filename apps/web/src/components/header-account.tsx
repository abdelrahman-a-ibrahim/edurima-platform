/**
 * Account area of the header. Logged in: "My learning" + log out. Logged out:
 * the "Log in" button. Reads the visitor's session (cookies), so it is
 * rendered inside <Suspense> by the header, with "Log in" as the fallback.
 */
import { LogoutButton } from "@/components/logout-button";
import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { getCurrentUser } from "@/lib/session";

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
  if (!user) return <LoginButton locale={locale} t={t} />;
  return (
    <div className="ms-2 hidden items-center gap-2 md:flex">
      <ButtonLink href={`/${locale}/dashboard`}>{t.nav.dashboard}</ButtonLink>
      <LogoutButton label={t.nav.logout} busyLabel={t.auth.loggingOut} home={`/${locale}`} />
    </div>
  );
}
