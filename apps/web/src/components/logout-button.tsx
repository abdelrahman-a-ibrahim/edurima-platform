"use client";
/** Logs out (ends this device's session on the API), then refreshes the page. */
import { useState } from "react";

import { buttonClass } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { replaceWithFullLoad } from "@/lib/full-load";

export function LogoutButton({
  label,
  busyLabel,
  home,
  className,
  children,
}: {
  label: string;
  busyLabel: string;
  home: string;
  /** Override the default pill look (e.g. as a menu item). */
  className?: string;
  /** Optional icon shown before the label. */
  children?: React.ReactNode;
}) {
  const [busy, setBusy] = useState(false);

  async function logout() {
    setBusy(true);
    await api.POST("/auth/logout");
    // A full load renders everything without the session (header shows "Log in" again).
    replaceWithFullLoad(home);
  }

  return (
    <button
      type="button"
      onClick={logout}
      disabled={busy}
      className={className ?? buttonClass("pill", "h-10")}
    >
      {children}
      {busy ? busyLabel : label}
    </button>
  );
}
