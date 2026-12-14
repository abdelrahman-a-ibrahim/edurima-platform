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
}: {
  label: string;
  busyLabel: string;
  home: string;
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
    <button type="button" onClick={logout} disabled={busy} className={buttonClass("pill", "h-10")}>
      {busy ? busyLabel : label}
    </button>
  );
}
