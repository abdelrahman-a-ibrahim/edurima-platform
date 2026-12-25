/**
 * Admin courses list (#213): every course with its type, status, price and
 * number of groups; a button to create one.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { listCourses } from "@/lib/admin";
import { formatMoney, formatNumber, interpolate } from "@/lib/format";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/courses">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCourses.title };
}

/** Status label and colour. */
const STATUS: Record<string, { label: keyof Dictionary["adminCourses"]; tone: string }> = {
  draft: { label: "statusDraft", tone: "border-stroke bg-surface-2" },
  published: { label: "statusPublished", tone: "border-success/40 bg-success/10 text-success" },
  archived: { label: "statusArchived", tone: "border-stroke bg-surface-2 text-ink-muted" },
};

/** The list (request-time data). */
async function CourseList({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listCourses()]);
  const c = t.adminCourses;
  if (!result.ok) return <p className="text-ink-muted mt-8">{c.unavailable}</p>;
  if (result.data.length === 0) return <p className="text-ink-muted mt-8">{c.empty}</p>;
  const ar = locale === "ar";
  return (
    <ul className="mt-6 flex flex-col gap-3">
      {result.data.map((course) => {
        const s = STATUS[course.status] ?? STATUS.draft!;
        return (
          <li key={course.id}>
            <Link
              href={`/${locale}/admin/courses/${course.id}`}
              className="border-stroke bg-surface hover:border-ink flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4 transition"
            >
              <div>
                <p className="font-semibold">{ar ? course.title_ar : course.title_en}</p>
                <p className="text-ink-muted text-sm">
                  {course.kind === "live" ? c.kindLive : c.kindRecorded} ·{" "}
                  {formatMoney(course.price_egp_minor, "EGP", locale)}
                  {course.audience === "young" && ` · ${c.young}`}
                </p>
              </div>
              <div className="flex items-center gap-3 text-sm">
                <span className="text-ink-muted">
                  {interpolate(c.cohorts, { n: formatNumber(course.cohort_count, locale) })}
                </span>
                <span
                  className={cn("rounded-full border px-2.5 py-0.5 text-xs font-semibold", s.tone)}
                >
                  {c[s.label]}
                </span>
              </div>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export default async function AdminCoursesPage({ params }: PageProps<"/[lang]/admin/courses">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-extrabold">{t.adminCourses.title}</h1>
          <p className="text-ink-muted mt-1 max-w-2xl">{t.adminCourses.body}</p>
        </div>
        <ButtonLink href={`/${lang}/admin/courses/new`}>{t.adminCourses.new}</ButtonLink>
      </div>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <CourseList locale={lang} />
      </Suspense>
    </div>
  );
}
