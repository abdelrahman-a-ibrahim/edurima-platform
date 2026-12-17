/**
 * Proxy (formerly "middleware"), run before every page request:
 *
 * 1. Locale: sends visitors without a locale in the URL to /ar or /en. An
 *    explicit choice (cookie set by the language switcher) wins; otherwise the
 *    browser's Accept-Language decides; Arabic is the fallback.
 * 2. Content-Security-Policy (#120): a fresh nonce per request. Next.js reads
 *    it from the request's CSP header and stamps it on its own scripts.
 */
import { type NextRequest, NextResponse } from "next/server";

import { buildCsp } from "./lib/csp";
import { isLocale, LOCALE_COOKIE, negotiateLocale } from "./i18n/config";

// Read once per server process; set per environment (see .env.example).
const API_ORIGIN = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const JITSI_DOMAIN = process.env.JITSI_DOMAIN ?? "meet.edurima.com";
const IS_DEV = process.env.NODE_ENV === "development";

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  // Not localised yet: redirect to /ar/... or /en/... (the target gets its CSP).
  const first = pathname.split("/")[1] ?? "";
  if (!isLocale(first)) {
    // Choose the locale: saved preference, then browser languages.
    const saved = request.cookies.get(LOCALE_COOKIE)?.value;
    const locale =
      saved && isLocale(saved) ? saved : negotiateLocale(request.headers.get("accept-language"));
    request.nextUrl.pathname = `/${locale}${pathname === "/" ? "" : pathname}`;
    return NextResponse.redirect(request.nextUrl);
  }

  // Fresh, unguessable nonce for this response only.
  const nonce = btoa(crypto.randomUUID());
  const csp = buildCsp({ nonce, apiOrigin: API_ORIGIN, jitsiDomain: JITSI_DOMAIN, isDev: IS_DEV });

  // Pass the policy to the renderer (it extracts the nonce) and to the browser.
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);
  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  // Skip Next internals, static files (anything with a dot) and the brand assets.
  matcher: ["/((?!_next|api|brand|favicon.ico|.*\\..*).*)"],
};
