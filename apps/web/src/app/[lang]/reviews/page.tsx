/**
 * My reviews (#458): every course the visitor finished, to write a review or take
 * it back. A guardian also sees the courses of their children.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ReviewForm } from "@/components/reviews/review-form";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { getMyReviews } from "@/lib/reviews";
import { requireUser } from "@/lib/session";

/** Private page: titled, never indexed. */
export async function generateMetadata({
  params,
}: PageProps<"/[lang]/reviews">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).reviews.title, robots: { index: false } };
}

/** The courses (request-time data). */
async function MyReviews({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const user = await requireUser(locale, `/${locale}/reviews`);
  const note = "border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6";
  if (user.managed) return <p className={note}>{t.reviews.forGuardians}</p>;
  const result = await getMyReviews();
  if (!result.ok) return <p className={note}>{t.reviews.unavailable}</p>;
  if (result.data.length === 0) return <p className={note}>{t.reviews.empty}</p>;
  return (
    <ul className="flex flex-col gap-5">
      {result.data.map((item) => (
        <li key={`${item.course_id}-${item.child_id}`}>
          <ReviewForm
            item={item}
            fullName={user.full_name}
            locale={locale}
            t={{ reviews: t.reviews, errors: t.errors }}
          />
        </li>
      ))}
    </ul>
  );
}

export default async function ReviewsPage({ params }: PageProps<"/[lang]/reviews">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="font-display text-4xl font-extrabold">{t.reviews.title}</h1>
      <p className="text-ink-muted mt-1 mb-8">{t.reviews.body}</p>
      <Suspense fallback={<div className="bg-surface-2 h-60 animate-pulse rounded-3xl" />}>
        <MyReviews locale={lang} t={t} />
      </Suspense>
    </section>
  );
}
