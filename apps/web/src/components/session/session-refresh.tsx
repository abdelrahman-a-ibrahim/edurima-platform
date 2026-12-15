"use client";
/**
 * Renews an expired 15-minute access token with the 30-day refresh cookie,
 * then returns to the page the visitor asked for. If renewal fails (session
 * revoked or expired) it goes to login with the same `next`.
 */
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";

import type { Locale } from "@/i18n/config";
import { refreshSession } from "@/lib/api/client";
import { safeNext } from "@/lib/format";

export function SessionRefresh({ locale, text }: { locale: Locale; text: string }) {
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"), locale, `/${locale}/dashboard`);

  // Shared refresh (safe under StrictMode's double effects); replace() so Back skips this page.
  useEffect(() => {
    let cancelled = false;
    refreshSession().then((ok) => {
      if (cancelled) return;
      router.replace(ok ? next : `/${locale}/login?next=${encodeURIComponent(next)}`);
      if (ok) router.refresh();
    });
    return () => {
      cancelled = true;
    };
  }, [locale, next, router]);

  return (
    <p role="status" className="text-ink-muted animate-pulse text-center">
      {text}
    </p>
  );
}
