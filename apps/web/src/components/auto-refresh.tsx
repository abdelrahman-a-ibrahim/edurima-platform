"use client";
/**
 * Re-renders the page's server data every `seconds` while it is visible, so a
 * pending order turns into "You're in!" as soon as an admin confirms the
 * transfer, or a Join button appears when a lecture opens. Optionally shows a
 * short note saying so.
 */
import { useRouter } from "next/navigation";
import { useEffect } from "react";

export function AutoRefresh({ seconds, note }: { seconds: number; note?: string }) {
  const router = useRouter();

  // Poll only while the tab is visible (saves the API and the phone's battery).
  useEffect(() => {
    const id = setInterval(() => {
      if (document.visibilityState === "visible") router.refresh();
    }, seconds * 1000);
    return () => clearInterval(id);
  }, [router, seconds]);

  return note ? <p className="text-ink-muted text-xs">{note}</p> : null;
}
