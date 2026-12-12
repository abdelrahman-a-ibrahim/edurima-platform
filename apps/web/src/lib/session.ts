/**
 * Server-side session helpers used by protected pages (#87).
 *
 * `getCurrentUser()` asks the API who the visitor is (null if logged out).
 * `requireUser()` / `requireRole()` redirect to the login page, keeping the
 * current path in `next` so the user returns after logging in.
 */
import "server-only";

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

/** Return the logged-in user or redirect to login. */
export async function requireUser(locale: Locale, next: string): Promise<CurrentUser> {
  const user = await getCurrentUser();
  if (!user) redirect(`/${locale}/login?next=${encodeURIComponent(next)}`);
  return user;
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
