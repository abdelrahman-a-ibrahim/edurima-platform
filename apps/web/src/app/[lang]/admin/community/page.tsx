/**
 * Admin community (#361): what members reported, who is suspended, and the
 * spaces. Every action here is in the audit log.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { type ReactNode, Suspense } from "react";

import { LiftSuspension, ReportActions } from "@/components/admin/community/report-actions";
import { SpaceControls, SpaceForm } from "@/components/admin/community/space-form";
import { Badge } from "@/components/community/badges";
import { PostImages } from "@/components/community/post-images";
import { RichText } from "@/components/community/rich-text";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import {
  listCommunityReports,
  listCommunitySpaces,
  listCommunitySuspensions,
  listCourses,
} from "@/lib/admin";
import { cn } from "@/lib/cn";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

/** Admin dates are shown in Cairo time, like the other admin pages. */
const ZONE = "Africa/Cairo";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/community">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCommunity.title };
}

/** One titled part of the page. */
function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-10">
      <h2 className="font-display text-2xl font-bold">{title}</h2>
      {children}
    </section>
  );
}

/** A dashed box that says why a list has nothing in it. */
function Note({ children }: { children: ReactNode }) {
  return (
    <p className="border-stroke text-ink-muted mt-4 rounded-2xl border-2 border-dashed p-6 text-center">
      {children}
    </p>
  );
}

/** Reported posts and comments, with what each reporter said. */
async function Reports({ locale, t }: { locale: Locale; t: Dictionary }) {
  const c = t.adminCommunity;
  const reports = await listCommunityReports();
  if (!reports.ok) return <Note>{c.unavailable}</Note>;
  if (reports.data.length === 0) return <Note>{c.reportsEmpty}</Note>;
  return (
    <ul className="mt-4 flex flex-col gap-4">
      {reports.data.map((item) => (
        <li
          key={item.comment_id ?? item.post_id}
          className="border-stroke bg-surface flex min-w-0 flex-col gap-4 rounded-2xl border-2 p-5"
        >
          <div className="flex flex-wrap items-center gap-2">
            <Badge>{item.comment_id ? c.comment : c.post}</Badge>
            {item.hidden && <Badge className="border-danger text-danger">{c.hidden}</Badge>}
            {item.author_suspended && <Badge>{c.suspendedNow}</Badge>}
            <span className="text-ink-muted text-sm">
              {interpolate(c.reportCount, { n: formatNumber(item.reports.length, locale) })}
            </span>
          </div>
          <div>
            <h3 className="font-semibold break-words" dir="auto">
              {item.comment_id
                ? interpolate(c.inPost, { title: item.post_title })
                : item.post_title}
            </h3>
            <p className="text-ink-muted text-sm">
              {interpolate(c.by, {
                name: item.author_name,
                when: formatDateTime(item.created_at, locale, ZONE),
              })}
            </p>
          </div>
          {/* Long texts scroll here, so one report can't fill the page. */}
          <div className="max-h-80 overflow-y-auto" tabIndex={0}>
            <RichText text={item.body} />
            <PostImages images={item.images} locale={locale} t={t.community} />
          </div>
          <ul className="border-stroke flex flex-col gap-1 border-t-2 pt-3 text-sm">
            {item.reports.map((report, i) => (
              <li key={i} dir="auto" className="break-words">
                {interpolate(c.reported, {
                  name: report.reporter_name,
                  reason: t.community.reasons[report.reason],
                })}
                {report.note && <span className="text-ink-muted"> ({report.note})</span>}
              </li>
            ))}
          </ul>
          <Link
            href={`/${locale}/community/${item.post_id}${item.comment_id ? `#comment-${item.comment_id}` : ""}`}
            className="self-start text-sm font-semibold underline"
          >
            {c.view}
          </Link>
          <ReportActions
            target={item.comment_id ? { comment_id: item.comment_id } : { post_id: item.post_id }}
            authorId={item.author_id}
            suspended={item.author_suspended}
            t={{ adminCommunity: c, errors: t.errors }}
          />
        </li>
      ))}
    </ul>
  );
}

/** Who can't write now, until when, and why. */
async function Suspensions({ locale, t }: { locale: Locale; t: Dictionary }) {
  const c = t.adminCommunity;
  const rows = await listCommunitySuspensions();
  if (!rows.ok) return <Note>{c.unavailable}</Note>;
  if (rows.data.length === 0) return <Note>{c.suspensionsEmpty}</Note>;
  return (
    <ul className="mt-4 flex flex-col gap-3">
      {rows.data.map((row) => (
        <li
          key={row.user_id}
          className="border-stroke bg-surface flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 p-4"
        >
          <div className="min-w-0">
            <p className="font-semibold">
              <bdi>{row.name}</bdi>
            </p>
            <p className="text-ink-muted text-sm break-all">
              <bdi dir="ltr">{row.email}</bdi>
            </p>
            <p className="text-sm">
              {row.until
                ? interpolate(c.until, { date: formatDateTime(row.until, locale, ZONE) })
                : c.openEnded}
              {" · "}
              {interpolate(c.since, { date: formatDateTime(row.since, locale, ZONE) })}
            </p>
            {row.reason && (
              <p dir="auto" className="text-ink-muted text-sm break-words">
                {row.reason}
              </p>
            )}
          </div>
          <LiftSuspension userId={row.user_id} t={{ adminCommunity: c, errors: t.errors }} />
        </li>
      ))}
    </ul>
  );
}

/** The spaces in the members' order, then the form for a new one. */
async function Spaces({ locale, t }: { locale: Locale; t: Dictionary }) {
  const c = t.adminCommunity;
  const [spaces, courses] = await Promise.all([listCommunitySpaces(), listCourses()]);
  if (!spaces.ok) return <Note>{c.unavailable}</Note>;
  const ar = locale === "ar";
  const texts = { adminCommunity: c, errors: t.errors };
  const courseNames = new Map(
    (courses.ok ? courses.data : []).map((x) => [x.id, ar ? x.title_ar : x.title_en]),
  );
  // A course has one space at most, so offer only the courses without one.
  const taken = new Set(spaces.data.map((s) => s.course_id));
  const free = [...courseNames].filter(([id]) => !taken.has(id));
  const last = Math.max(-1, ...spaces.data.map((s) => s.position));

  return (
    <>
      <p className="text-ink-muted mt-1">{c.spacesBody}</p>
      <ul className="mt-4 flex flex-col gap-3">
        {spaces.data.map((space) => (
          <li
            key={space.id}
            className={cn(
              "border-stroke bg-surface flex flex-col gap-3 rounded-2xl border-2 p-4",
              space.archived && "border-dashed",
            )}
          >
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-semibold">{ar ? space.title_ar : space.title_en}</h3>
                {space.archived && <Badge>{c.closed}</Badge>}
              </div>
              <p className="text-ink-muted text-sm">
                {interpolate(c.orderIs, { n: formatNumber(space.position, locale) })}
                {" · "}
                {interpolate(c.posts, { n: formatNumber(space.post_count, locale) })}
                {space.course_id &&
                  ` · ${interpolate(c.onlyCourse, { course: courseNames.get(space.course_id) ?? "" })}`}
              </p>
              {space.staff_posts_only && <p className="text-ink-muted text-sm">{c.staffOnly}</p>}
            </div>
            <SpaceControls space={space} t={texts} />
          </li>
        ))}
      </ul>
      <div className="border-ink bg-surface mt-6 rounded-3xl border-2 p-6">
        <h3 className="font-display mb-4 text-xl font-bold">{c.newSpace}</h3>
        <SpaceForm
          courses={free.map(([id, name]) => ({ id, name }))}
          nextPosition={Math.min(last + 1, 1000)}
          t={texts}
        />
      </div>
    </>
  );
}

/** The three parts (request-time data). */
async function Community({ locale }: { locale: Locale }) {
  await connection();
  const t = await getDictionary(locale);
  const c = t.adminCommunity;
  return (
    <>
      <Part title={c.reports}>
        <Reports locale={locale} t={t} />
      </Part>
      <Part title={c.suspensions}>
        <Suspensions locale={locale} t={t} />
      </Part>
      <Part title={c.spaces}>
        <Spaces locale={locale} t={t} />
      </Part>
    </>
  );
}

export default async function AdminCommunityPage({ params }: PageProps<"/[lang]/admin/community">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminCommunity.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminCommunity.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Community locale={lang} />
      </Suspense>
    </div>
  );
}
