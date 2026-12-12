/**
 * Proxy (formerly "middleware"): sends visitors without a locale in the URL to
 * /ar or /en. An explicit choice (cookie set by the language switcher) wins;
 * otherwise the browser's Accept-Language decides; Arabic is the fallback.
 */
import { type NextRequest, NextResponse } from "next/server";

import { isLocale, LOCALE_COOKIE, negotiateLocale } from "./i18n/config";

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  // Already localised: /ar/..., /en/...
  const first = pathname.split("/")[1] ?? "";
  if (isLocale(first)) return;

  // Choose the locale: saved preference, then browser languages.
  const saved = request.cookies.get(LOCALE_COOKIE)?.value;
  const locale =
    saved && isLocale(saved) ? saved : negotiateLocale(request.headers.get("accept-language"));
  request.nextUrl.pathname = `/${locale}${pathname === "/" ? "" : pathname}`;
  return NextResponse.redirect(request.nextUrl);
}

export const config = {
  // Skip Next internals, static files (anything with a dot) and the brand assets.
  matcher: ["/((?!_next|api|brand|favicon.ico|.*\\..*).*)"],
};
