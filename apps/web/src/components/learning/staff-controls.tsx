"use client";
/**
 * Lecture controls for the instructor and admins (#133), shown above the live
 * room. "Start" marks the lecture live; "End for everyone" closes joining for
 * all students (after a confirmation) and returns to My learning. The API
 * checks that the caller teaches this cohort; students never see these buttons.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";

type Status = "idle" | "busy" | "started" | "error";

export function StaffControls({
  sessionId,
  locale,
  t,
}: {
  sessionId: string;
  locale: Locale;
  t: Pick<Dictionary, "live">;
}) {
  const router = useRouter();
  const [status, setStatus] = useState<Status>("idle");
  const path = { params: { path: { session_id: sessionId } } };

  // Mark the lecture live (idempotent on the server).
  async function start() {
    setStatus("busy");
    const { error } = await withRefresh(() =>
      api.POST("/instructor/sessions/{session_id}/start", path),
    );
    setStatus(error ? "error" : "started");
  }

  // End the lecture for everyone, then leave the room.
  async function end() {
    if (!window.confirm(t.live.endConfirm)) return;
    setStatus("busy");
    const { error } = await withRefresh(() =>
      api.POST("/instructor/sessions/{session_id}/end", path),
    );
    if (error) {
      setStatus("error");
      return;
    }
    router.push(`/${locale}/dashboard`);
    router.refresh();
  }

  return (
    <div className="border-stroke bg-surface-2 flex flex-wrap items-center gap-3 rounded-2xl border px-4 py-3">
      <span className="text-sm font-semibold">{t.live.staffTitle}</span>
      <Button variant="pill" onClick={start} disabled={status === "busy"}>
        {status === "started" ? t.live.started : t.live.start}
      </Button>
      <Button variant="primary" onClick={end} disabled={status === "busy"}>
        {t.live.end}
      </Button>
      {/* Announced to screen readers when an action fails. */}
      <span role="status" className="text-danger text-sm">
        {status === "error" ? t.live.staffError : ""}
      </span>
    </div>
  );
}
