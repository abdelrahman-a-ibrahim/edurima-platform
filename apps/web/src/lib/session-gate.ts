/**
 * Sends people without a session away from private pages before rendering starts.
 *
 * Private pages stream: their shell is sent first, then `requireUser()` runs. A
 * redirect at that point can't be an HTTP redirect any more, so Next.js adds
 * `<meta http-equiv="refresh" content="1;…">`. That one still fires after the
 * router has moved on, and reloads the login form one second later: typed text
 * is lost and a login in progress is cancelled. The proxy decides earlier, from
 * the cookies alone. `requireUser()` stays the real check.
 */

/** Pages that need a login, right after the locale. */
const PRIVATE = new Set([
  "admin",
  "certificates",
  "checkout",
  "community",
  "dashboard",
  "exercises",
  "homework",
  "family",
  "join",
  "learn",
  "live",
  "orders",
  "organisations",
  "points",
  "recordings",
  "reviews",
  "settings",
  "teaching",
  "two-step",
]);

/**
 * Public pages with something of the visitor on them. Without a login they still
 * open, but a session that can be renewed is renewed first.
 */
const PERSONAL = new Set(["teach-with-us"]);

/** Set by the API at login: the 15-minute session, and a sign that it can be renewed. */
export const ACCESS_COOKIE = "edurima_access";
export const SESSION_HINT_COOKIE = "edurima_csrf";

/** Where to send this request instead, or null to let it through. */
export function sessionRedirect(
  pathname: string,
  search: string,
  hasCookie: (name: string) => boolean,
): string | null {
  const [, locale, section] = pathname.split("/");
  if (!section || hasCookie(ACCESS_COOKIE)) return null;
  const renewable = hasCookie(SESSION_HINT_COOKIE);
  if (!PRIVATE.has(section) && !(PERSONAL.has(section) && renewable)) return null;
  // The query comes along: Paymob's answer is in it (#101).
  const next = encodeURIComponent(pathname + search);
  const page = renewable ? "session/refresh" : "login";
  return `/${locale}/${page}?next=${next}`;
}
