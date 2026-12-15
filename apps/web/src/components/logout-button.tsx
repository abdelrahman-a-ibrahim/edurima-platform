"use client";
/** Logs out (ends this device's session on the API), then refreshes the page. */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { buttonClass } from "@/components/ui/button";
import { api } from "@/lib/api/client";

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
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function logout() {
    setBusy(true);
    await api.POST("/auth/logout");
    // Server components re-render without the session (header shows "Log in" again).
    router.replace(home);
    router.refresh();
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
