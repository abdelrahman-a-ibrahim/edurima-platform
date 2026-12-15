/**
 * Server-side session helpers used by protected pages (#87).
 *
 * `getCurrentUser()` asks the API who the visitor is (null if logged out).
 * `requireUser()` / `requireRole()` redirect to the login page, keeping the
 * current path in `next` so the user returns after logging in.
 */
import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import type { Locale } from "@/i18n/config";

import { userApi } from "./api/server";
import type { components } from "./api/schema";

export type CurrentUser = components["schemas"]["UserOut"];

/** Return the logged-in user, or null. */
export async function getCurrentUser(): Promise<CurrentUser | null> {
  const client = await userApi();
  try {
    const { data, response } = await client.GET("/me");
    return response.ok && data ? data : null;
  } catch {
    // API unreachable: treat as logged out rather than crashing the page.
    return null;
  }
}

/**
 * True when the browser still holds a session that can be renewed.
 *
 * The access cookie lives 15 minutes; the refresh cookie lives 30 days but is
 * only sent to the API's /auth path, so the web server never sees it. The CSRF
 * cookie is set and cleared together with the refresh cookie and is visible
 * here, so it tells us a silent refresh is worth trying.
 */
export async function hasRenewableSession(): Promise<boolean> {
  return (await cookies()).has(SESSION_HINT_COOKIE);
}

/** Cookie whose presence means "a refresh token probably exists". */
export const SESSION_HINT_COOKIE = "edurima_csrf";

/**
 * Return the logged-in user. Otherwise renew the session silently when
 * possible (via /session/refresh), or go to login; both come back to `next`.
 */
export async function requireUser(locale: Locale, next: string): Promise<CurrentUser> {
  const user = await getCurrentUser();
  if (user) return user;
  const target = encodeURIComponent(next);
  if (await hasRenewableSession()) redirect(`/${locale}/session/refresh?next=${target}`);
  redirect(`/${locale}/login?next=${target}`);
}

/** Like requireUser, but also requires one of `roles` (else back to the home page). */
export async function requireRole(
  locale: Locale,
  next: string,
  roles: CurrentUser["role"][],
): Promise<CurrentUser> {
  const user = await requireUser(locale, next);
  if (!roles.includes(user.role)) redirect(`/${locale}`);
  return user;
}
