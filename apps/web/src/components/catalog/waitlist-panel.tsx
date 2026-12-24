"use client";
/**
 * Waitlist of a full cohort (#130), shown in the booking card of the course page.
 *
 * Loads the visitor's place in the browser (the access cookie may need a
 * silent refresh, which only the browser can do). States:
 * - logged out: a button to log in and come back here;
 * - not on the list: "Join the waitlist";
 * - waiting: their position, and a way to leave;
 * - offered: a seat is held for them until a deadline, with a button to book it.
 * When a seat frees up the API holds it for the first in line and emails them (#127).
 */
import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { ArrowForwardIcon } from "@/components/icons";
import { Button, ButtonLink, buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

type Place = components["schemas"]["WaitlistOut"];

type Props = {
  locale: Locale;
  cohortId: string;
  slug: string;
  /** Whose place it is: the visitor's child (#374). Missing: the visitor's own. */
  studentId?: string;
  /** The cohort's time zone, for the offer deadline. */
  timezone: string;
  t: Pick<Dictionary, "waitlist" | "errors">;
};

// "loading" until the first answer; "anonymous" when the visitor isn't logged in.
type View = { kind: "loading" } | { kind: "anonymous" } | { kind: "place"; place: Place | null };

export function WaitlistPanel({ locale, cohortId, slug, studentId, timezone, t }: Props) {
  const [view, setView] = useState<View>({ kind: "loading" });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const path = {
    params: { path: { cohort_id: cohortId }, query: { student_id: studentId } },
  };

  // Load the visitor's place once (401 after a refresh attempt = logged out).
  useEffect(() => {
    let active = true;
    withRefresh(() => api.GET("/cohorts/{cohort_id}/waitlist", path)).then(
      ({ data, response }) => {
        if (!active) return;
        if (response.status === 401) setView({ kind: "anonymous" });
        else setView({ kind: "place", place: response.ok ? (data ?? null) : null });
      },
      () => active && setView({ kind: "place", place: null }),
    );
    return () => {
      active = false;
    };
    // The cohort id never changes for a mounted panel.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cohortId]);

  // Join or leave, then show the new state (or the API's reason for refusing).
  async function change(action: "join" | "leave") {
    setBusy(true);
    setProblem(null);
    // Joining answers with the new place; leaving answers 204 (not on the list).
    const { data, error, response } =
      action === "join"
        ? await withRefresh(() => api.POST("/cohorts/{cohort_id}/waitlist", path))
        : {
            ...(await withRefresh(() => api.DELETE("/cohorts/{cohort_id}/waitlist", path))),
            data: null,
          };
    setBusy(false);
    if (response.status === 401) setView({ kind: "anonymous" });
    else if (response.ok) setView({ kind: "place", place: data ?? null });
    else setProblem((error as Problem) ?? {});
  }

  // Placeholder with the same height, so the card doesn't jump.
  if (view.kind === "loading") {
    return <div className="bg-surface-2 h-24 animate-pulse rounded-xl" aria-hidden />;
  }

  const place = view.kind === "place" ? view.place : null;
  return (
    <div className="flex flex-col gap-3">
      {problem && (
        <Alert tone="error">
          <p>{errorMessage(t, problem)}</p>
        </Alert>
      )}

      {place?.status === "offered" && place.offer_expires_at ? (
        <>
          {/* A seat is held for this student: book it before the deadline. */}
          <div className="border-teal bg-teal/10 rounded-xl border-2 px-4 py-3" role="status">
            <p className="font-bold">{t.waitlist.offeredTitle}</p>
            <p className="text-sm">
              {interpolate(t.waitlist.offeredBody, {
                time: formatDateTime(place.offer_expires_at, locale, timezone),
              })}
            </p>
          </div>
          <ButtonLink
            href={`/${locale}/checkout/${slug}${studentId ? `?student=${studentId}` : ""}`}
          >
            {t.waitlist.bookHeld}
            <ArrowForwardIcon />
          </ButtonLink>
          <Button variant="secondary" disabled={busy} onClick={() => change("leave")}>
            {t.waitlist.leave}
          </Button>
        </>
      ) : place?.status === "waiting" ? (
        <>
          {/* In the queue: position, what happens next, and a way out. */}
          <div className="border-sun bg-sun/15 rounded-xl border-2 px-4 py-3" role="status">
            <p className="font-bold">
              {interpolate(t.waitlist.position, { n: formatNumber(place.position ?? 1, locale) })}
            </p>
            <p className="text-sm">{t.waitlist.positionBody}</p>
          </div>
          <Button variant="secondary" disabled={busy} onClick={() => change("leave")}>
            {t.waitlist.leave}
          </Button>
        </>
      ) : (
        <>
          {/* Not on the list yet: explain the waitlist and offer to join. */}
          <div className="border-stroke bg-surface-2 rounded-xl border-2 px-4 py-3">
            <p className="font-bold">{t.waitlist.title}</p>
            <p className="text-ink-muted text-sm">{t.waitlist.body}</p>
          </div>
          {view.kind === "anonymous" ? (
            <Link
              href={`/${locale}/login?next=${encodeURIComponent(`/${locale}/courses/live/${slug}`)}`}
              className={buttonClass("primary")}
            >
              {t.waitlist.loginToJoin}
            </Link>
          ) : (
            <Button disabled={busy} onClick={() => change("join")}>
              {busy ? t.waitlist.joining : t.waitlist.join}
            </Button>
          )}
        </>
      )}
    </div>
  );
}
