/**
 * One lecture's attendance (#176): who joined, for how long, and a CSV; and what the
 * students said about it (#437), here with their names.
 *
 * Data comes from the Jitsi room events the API records. Enrolled members are
 * listed even when absent; people who joined without an enrollment (staff,
 * a refunded student) are listed after them. Times show in the cohort's time
 * zone. The CSV comes straight from the API (UTF-8 with BOM for Excel).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { buttonClass } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getCohort, getSessionAttendance, getSessionFeedback } from "@/lib/admin";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";
import { publicApiUrl } from "@/lib/runtime-config";

type Route = "/[lang]/admin/cohorts/[id]/lectures/[sessionId]/attendance";
type Params = PageProps<Route>["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminAttendance.title };
}

/** Header, summary and table (request-time data). */
async function Attendance({ params }: { params: Params }) {
  await connection();
  const { lang, id, sessionId } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const [t, cohort, rows, feedback] = await Promise.all([
    getDictionary(locale),
    getCohort(id),
    getSessionAttendance(sessionId),
    getSessionFeedback(sessionId),
  ]);
  const e = t.adminAttendance;

  // The lecture must belong to this cohort; anything else is a bad link.
  if (!cohort.ok && cohort.reason === "missing") notFound();
  if (!rows.ok && rows.reason === "missing") notFound();
  const lecture = cohort.ok ? cohort.data.sessions.find((s) => s.id === sessionId) : undefined;
  if (cohort.ok && !lecture) notFound();
  if (!cohort.ok || !rows.ok || !lecture) {
    return <p className="text-ink-muted mt-8">{e.unavailable}</p>;
  }

  const c = cohort.data;
  const ar = locale === "ar";
  const when = (iso: string | null | undefined) =>
    iso ? formatDateTime(iso, locale, c.timezone) : "—";
  const enrolled = rows.data.filter((r) => r.enrolled);
  const present = enrolled.filter((r) => r.attended);

  return (
    <>
      {/* Which lecture, back link and the CSV download. */}
      <header className="flex flex-col gap-3">
        <Link
          href={`/${locale}/admin/cohorts/${c.id}`}
          className="text-accent text-sm font-semibold"
        >
          {e.back}
        </Link>
        <h1 className="font-display text-3xl font-extrabold">
          {e.title}: {ar ? lecture.title_ar : lecture.title_en}
        </h1>
        <p className="text-ink-muted max-w-2xl">
          {ar ? c.name_ar : c.name_en} · {when(lecture.starts_at)}
        </p>
        <p className="text-ink-muted max-w-2xl text-sm">{e.body}</p>
        <div>
          <a
            href={`${publicApiUrl()}/admin/sessions/${lecture.id}/attendance.csv`}
            className={buttonClass("primary")}
          >
            {e.download}
          </a>
        </div>
      </header>

      {rows.data.length === 0 ? (
        <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
          {e.empty}
        </p>
      ) : (
        <>
          <p className="text-ink-muted mt-6 text-sm">
            {interpolate(e.summary, {
              present: formatNumber(present.length, locale),
              enrolled: formatNumber(enrolled.length, locale),
            })}
          </p>
          {/* Scrolls sideways on phones. */}
          <div className="border-stroke bg-surface mt-2 overflow-x-auto rounded-2xl border-2">
            <table className="w-full min-w-[820px] text-sm">
              <thead className="bg-surface-2 text-ink-muted text-start">
                <tr>
                  {[e.name, e.email, e.attended, e.minutes, e.joins, e.firstJoined, e.lastLeft].map(
                    (h) => (
                      <th key={h} className="px-4 py-3 text-start font-semibold">
                        {h}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {rows.data.map((r) => (
                  <tr key={r.user_id} className="border-stroke border-t">
                    <td className="px-4 py-3">
                      <span className="font-semibold">{r.name}</span>
                      {/* Flags an admin should notice at a glance. */}
                      <span className="text-ink-muted flex flex-wrap gap-x-2 text-xs">
                        {!r.enrolled && <span>{e.notEnrolled}</span>}
                        {r.in_room && <span className="text-accent">{e.inRoom}</span>}
                        {r.overlapping && <span className="text-danger">{e.twoDevices}</span>}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <bdi dir="ltr">{r.email}</bdi>
                    </td>
                    <td className="px-4 py-3">{r.attended ? e.yes : e.no}</td>
                    <td className="px-4 py-3">{formatNumber(r.minutes, locale)}</td>
                    <td className="px-4 py-3">{formatNumber(r.joins, locale)}</td>
                    <td className="px-4 py-3">{when(r.first_joined_at)}</td>
                    <td className="px-4 py-3">{when(r.last_left_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {/* Answers, the lowest rating first: those need somebody to call. */}
      <section className="mt-10">
        <h2 className="font-display text-xl font-extrabold">{t.feedback.title}</h2>
        <p className="text-ink-muted mt-1 max-w-2xl text-sm">{t.feedback.adminBody}</p>
        {!feedback.ok ? (
          <p className="text-ink-muted mt-3">{e.unavailable}</p>
        ) : feedback.data.length === 0 ? (
          <p className="text-ink-muted mt-3">{t.feedback.none}</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-2">
            {feedback.data.map((x) => (
              <li key={x.user_id} className="border-stroke bg-surface rounded-2xl border-2 p-4">
                <p>
                  <Link
                    href={`/${locale}/admin/people/${x.user_id}`}
                    className="text-accent font-semibold"
                  >
                    <bdi>{x.name}</bdi>
                  </Link>{" "}
                  · {interpolate(t.feedback.outOf, { n: formatNumber(x.rating, locale) })}{" "}
                  <span className="text-ink-muted text-sm">· {when(x.updated_at)}</span>
                </p>
                {x.comment && (
                  <p dir="auto" className="mt-1 [overflow-wrap:anywhere] whitespace-pre-line">
                    {x.comment}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

export default function AttendancePage({ params }: PageProps<Route>) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <Attendance params={params} />
    </Suspense>
  );
}
