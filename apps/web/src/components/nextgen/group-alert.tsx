"use client";
/**
 * "Tell me when a group opens" on a course without one (#371).
 *
 * Uses the visitor's account, so there is no address to type or confirm. Like
 * the waitlist, the state loads in the browser: only the browser can refresh
 * the access cookie.
 */
import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button, buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

type View = "loading" | "anonymous" | "on" | "off";

export function GroupAlert({
  courseId,
  path,
  locale,
  t,
}: {
  courseId: string;
  /** This page, to come back to after logging in. */
  path: string;
  locale: Locale;
  t: Pick<Dictionary, "nextgen" | "errors">;
}) {
  const n = t.nextgen;
  const [view, setView] = useState<View>("loading");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  // Load once; 401 after a refresh attempt means logged out.
  useEffect(() => {
    let active = true;
    withRefresh(() =>
      api.GET("/courses/{course_id}/alert", { params: { path: { course_id: courseId } } }),
    ).then(
      ({ data, response }) => {
        if (active) setView(response.status === 401 ? "anonymous" : data?.on ? "on" : "off");
      },
      () => active && setView("off"),
    );
    return () => {
      active = false;
    };
  }, [courseId]);

  async function change(on: boolean) {
    setBusy(true);
    setProblem(null);
    const params = { params: { path: { course_id: courseId } } };
    const { error, response } = await withRefresh(() =>
      on
        ? api.PUT("/courses/{course_id}/alert", params)
        : api.DELETE("/courses/{course_id}/alert", params),
    );
    setBusy(false);
    if (response.status === 401) setView("anonymous");
    else if (response.ok) setView(on ? "on" : "off");
    else setProblem((error as Problem) ?? {});
  }

  // Placeholder with the same height, so the card doesn't jump.
  if (view === "loading") {
    return <div className="bg-surface-2 h-24 animate-pulse rounded-xl" aria-hidden />;
  }
  return (
    <div className="flex flex-col gap-3">
      <div className="border-stroke bg-surface-2 rounded-xl border-2 px-4 py-3" role="status">
        <p className="font-bold">{view === "on" ? n.alertOnTitle : n.alertTitle}</p>
        <p className="text-ink-muted text-sm">{view === "on" ? n.alertOnBody : n.alertBody}</p>
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {view === "anonymous" ? (
        <Link
          href={`/${locale}/login?next=${encodeURIComponent(path)}`}
          className={buttonClass("primary")}
        >
          {n.alertLogin}
        </Link>
      ) : view === "on" ? (
        <Button variant="secondary" disabled={busy} onClick={() => change(false)}>
          {n.alertOff}
        </Button>
      ) : (
        <Button disabled={busy} onClick={() => change(true)}>
          {n.alertOn}
        </Button>
      )}
    </div>
  );
}
