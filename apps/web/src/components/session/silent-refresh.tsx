"use client";
/**
 * Used by the header when the access token has expired but a refresh session
 * probably exists: renews it in the background and re-renders, so the header
 * shows the account again without the visitor doing anything. Tries at most
 * once a minute per tab (a failed refresh must not loop).
 */
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { refreshSession } from "@/lib/api/client";

const LAST_TRY_KEY = "edurima_silent_refresh_at";

export function SilentRefresh() {
  const router = useRouter();

  useEffect(() => {
    const last = Number(sessionStorage.getItem(LAST_TRY_KEY) ?? 0);
    if (Date.now() - last < 60_000) return;
    sessionStorage.setItem(LAST_TRY_KEY, String(Date.now()));
    refreshSession().then((ok) => {
      if (ok) router.refresh();
    });
  }, [router]);

  return null;
}
