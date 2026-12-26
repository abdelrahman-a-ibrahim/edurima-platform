/**
 * Admin reviews (#458): read what students wrote about a course, publish it, or
 * hide it with a reason. Every decision is in the audit log.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ReviewDecision } from "@/components/admin/review-decision";
import { Stars } from "@/components/reviews/stars";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatDateTime, interpolate } from "@/lib/format";
import { listAdminReviews, type ReviewStatus } from "@/lib/reviews";

const STATUSES: ReviewStatus[] = ["waiting", "published", "hidden"];

type Search = PageProps<"/[lang]/admin/reviews">["searchParams"];

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/reviews">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminReviews.title };
}

/** The tabs and the reviews of the chosen one (request-time data). */
async function Reviews({ locale, searchParams }: { locale: Locale; searchParams: Search }) {
  await connection();
  const wanted = (await searchParams).status;
  const status = STATUSES.find((s) => s === wanted) ?? "waiting";
  const [t, result] = await Promise.all([getDictionary(locale), listAdminReviews(status)]);
  const a = t.adminReviews;
  const r = t.reviews;
  return (
    <>
      <nav aria-label={a.title} className="mt-6 flex flex-wrap gap-2">
        {STATUSES.map((s) => (
          <Link
            key={s}
            href={`/${locale}/admin/reviews${s === "waiting" ? "" : `?status=${s}`}`}
            aria-current={s === status ? "page" : undefined}
            className={cn(
              "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold",
              s === status ? "border-ink bg-ink text-page" : "border-stroke hover:border-ink",
            )}
          >
            {a.tabs[s]}
          </Link>
        ))}
      </nav>
      {!result.ok ? (
        <p className="text-ink-muted mt-8">{a.unavailable}</p>
      ) : result.data.length === 0 ? (
        <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
          {a.empty}
        </p>
      ) : (
        <ul className="mt-6 flex flex-col gap-4">
          {result.data.map((x) => (
            // The time is part of the key: a rewritten review starts with a fresh form.
            <li
              key={`${x.id}-${x.updated_at}`}
              className="border-stroke bg-surface flex min-w-0 flex-col gap-3 rounded-2xl border-2 p-5"
            >
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Stars rating={x.rating} label={r.stars} locale={locale} />
                <h2 className="font-semibold">
                  {locale === "ar" ? x.course_title_ar : x.course_title_en}
                </h2>
              </div>
              <p dir="auto" className="[overflow-wrap:anywhere] whitespace-pre-line">
                {x.text}
              </p>
              <p className="text-ink-muted text-sm">
                <Link href={`/${locale}/admin/people/${x.user_id}`} className="underline">
                  <bdi>{x.student}</bdi>
                </Link>
                {" · "}
                {x.by_guardian ? a.byGuardian : a.shown[x.shown_name]}
                {" · "}
                <bdi>{formatDateTime(x.updated_at, locale, "Africa/Cairo")}</bdi>
              </p>
              {x.hidden_reason && (
                <p className="text-sm font-semibold">
                  {interpolate(r.whyHidden, { reason: r.reasons[x.hidden_reason] })}
                </p>
              )}
              <ReviewDecision review={x} t={{ adminReviews: a, reviews: r, errors: t.errors }} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export default async function AdminReviewsPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/reviews">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const a = (await getDictionary(lang)).adminReviews;
  return (
    <div className="max-w-4xl">
      <h1 className="font-display text-3xl font-extrabold">{a.title}</h1>
      <p className="text-ink-muted mt-2 max-w-2xl">{a.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-6 h-60 animate-pulse rounded-2xl" />}>
        <Reviews locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
