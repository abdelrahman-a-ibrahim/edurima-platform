/**
 * Proxy (formerly "middleware"), run before every page request:
 *
 * 1. Locale: sends visitors without a locale in the URL to /ar or /en. An
 *    explicit choice (cookie set by the language switcher) wins; otherwise the
 *    browser's Accept-Language decides; Arabic is the fallback.
 * 2. Session: private pages without one go to login, or to its renewal, with a
 *    real HTTP redirect (lib/session-gate.ts says why).
 * 3. Content-Security-Policy (#120): a fresh nonce per request. Next.js reads
 *    it from the request's CSP header and stamps it on its own scripts.
 * 4. Permissions-Policy (#58, #467): camera and microphone for the lecture and the
 *    device check only. It names this environment's Jitsi host, so it is set here
 *    at runtime rather than baked into next.config at build time.
 */
import { type NextRequest, NextResponse } from "next/server";

import { buildCsp, permissionsPolicy } from "./lib/csp";
import { isLocale, LOCALE_COOKIE, negotiateLocale } from "./i18n/config";
import { sessionRedirect } from "./lib/session-gate";
import { jitsiDomain, publicApiUrl, storageOrigin } from "./lib/runtime-config";

// Read once per server process from its runtime environment (#58).
const API_ORIGIN = publicApiUrl();
const JITSI_DOMAIN = jitsiDomain();
const STORAGE_ORIGIN = storageOrigin();
const IS_DEV = process.env.NODE_ENV === "development";

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  // Not localised yet: redirect to /ar/... or /en/... (the target gets its CSP).
  const [, first = "", section = ""] = pathname.split("/");
  if (!isLocale(first)) {
    // Choose the locale: saved preference, then browser languages.
    const saved = request.cookies.get(LOCALE_COOKIE)?.value;
    const locale =
      saved && isLocale(saved) ? saved : negotiateLocale(request.headers.get("accept-language"));
    request.nextUrl.pathname = `/${locale}${pathname === "/" ? "" : pathname}`;
    return NextResponse.redirect(request.nextUrl);
  }

  // Private page without a session: leave before anything is rendered.
  const elsewhere = sessionRedirect(pathname, request.nextUrl.search, (name) =>
    request.cookies.has(name),
  );
  if (elsewhere) return NextResponse.redirect(new URL(elsewhere, request.nextUrl));

  // Fresh, unguessable nonce for this response only.
  const nonce = btoa(crypto.randomUUID());
  const csp = buildCsp({
    nonce,
    apiOrigin: API_ORIGIN,
    jitsiDomain: JITSI_DOMAIN,
    storageOrigin: STORAGE_ORIGIN,
    isDev: IS_DEV,
  });

  // Pass the policy to the renderer (it extracts the nonce) and to the browser.
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);
  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  // Camera and microphone only for the lecture and the device check.
  response.headers.set("Permissions-Policy", permissionsPolicy(JITSI_DOMAIN, section));
  return response;
}

export const config = {
  // Skip Next internals, static files (anything with a dot) and the brand assets.
  matcher: ["/((?!_next|api|brand|favicon.ico|.*\\..*).*)"],
};
