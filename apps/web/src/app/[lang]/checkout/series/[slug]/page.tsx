/**
 * Checkout for a full series (#326): choose a group for each live course, then
 * pay. The order summary lists everything the student gets.
 *
 * Needs a logged-in student. The price shown is for information: the server
 * sets the real one when it creates the order.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { SeriesCheckout } from "@/components/checkout/series-checkout";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getSeries } from "@/lib/catalog";
import { formatMoney } from "@/lib/format";
import { getSeriesQuote } from "@/lib/orders";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/checkout/series/[slug]">["params"];

/** Private page: titled, but never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.checkout.series.title, robots: { index: false } };
}

/** The page body (visitor- and series-specific). */
async function CheckoutView({ params }: { params: Params }) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang) || !isAvailable("booking") || !isAvailable("series")) notFound();
  const locale: Locale = lang;
  await requireUser(locale, `/${locale}/checkout/series/${slug}`);

  const [t, result] = await Promise.all([getDictionary(locale), getSeries(slug)]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{t.cohort.unavailableBody}</p>;
  const x = result.data;
  const s = t.checkout.series;
  const ar = locale === "ar";
  const quote = await getSeriesQuote(x.id);
  if (!quote.ok) return <p className="text-ink-muted">{t.cohort.unavailableBody}</p>;
  const q = quote.data;
  // Only what the student doesn't have yet is bought (#327).
  const missing = x.courses.filter((c) => !q.owned_course_ids.includes(c.id));
  const owned = x.courses.filter((c) => q.owned_course_ids.includes(c.id));
  // Recorded courses can't be bought before they are launched, in a series either.
  const open = missing.every(
    (c) => c.available && (c.kind !== "recorded" || isAvailable("recordedCourses")),
  );

  const notice =
    missing.length === 0
      ? { title: s.ownAllTitle, body: s.ownAllBody }
      : q.bought
        ? { title: s.boughtTitle, body: t.errors.series_bought }
        : !open
          ? { title: s.closedTitle, body: s.closedBody }
          : null;
  if (notice) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h1 className="font-display text-xl font-bold">{notice.title}</h1>
        <p className="text-ink-muted mt-2">{notice.body}</p>
        <Link
          href={`/${locale}/courses/series/${x.slug}`}
          className="text-accent mt-4 inline-block font-semibold"
        >
          {s.back}
        </Link>
      </div>
    );
  }

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_380px]">
      <div>
        <h1 className="font-display text-4xl font-extrabold">{s.title}</h1>
        <div className="mt-8">
          <SeriesCheckout
            locale={locale}
            seriesId={x.id}
            courses={missing.map((c) => ({
              id: c.id,
              title: ar ? c.title_ar : c.title_en,
              recorded: c.kind === "recorded",
              groups: c.groups.map((g) => ({
                id: g.id,
                name: ar ? g.name_ar : g.name_en,
                starts_on: g.starts_on,
                timezone: g.timezone,
                status: g.status,
                seats_left: g.seats_left,
                booking_closes_at: g.booking_closes_at,
              })),
            }))}
            paymobAvailable={isAvailable("paymob")}
            t={{ checkout: t.checkout, errors: t.errors }}
          />
        </div>
      </div>

      {/* Order summary (sticky on desktop, first on phones via order). */}
      <aside className="-order-1 lg:order-none">
        <div className="border-ink bg-surface rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)] lg:sticky lg:top-24">
          <h2 className="font-display text-lg font-bold">{t.checkout.summaryTitle}</h2>
          <p className="mt-4 font-semibold">{ar ? x.title_ar : x.title_en}</p>
          <ul className="text-ink-muted mt-2 list-disc ps-5 text-sm">
            {missing.map((c) => (
              <li key={c.id}>
                {ar ? c.title_ar : c.title_en}
                {c.kind === "recorded" && (
                  <span className="block text-xs">{t.checkout.watchAnytime}</span>
                )}
              </li>
            ))}
          </ul>
          {/* Courses the student already has, and what they paid for them. */}
          {owned.length > 0 && (
            <>
              <p className="mt-4 text-sm font-semibold">{s.ownedTitle}</p>
              <ul className="text-ink-muted mt-1 list-disc ps-5 text-sm">
                {owned.map((c) => (
                  <li key={c.id}>{ar ? c.title_ar : c.title_en}</li>
                ))}
              </ul>
            </>
          )}
          {q.credit_minor > 0 && (
            <dl className="border-stroke mt-5 grid grid-cols-[1fr_auto] gap-y-1 border-t-2 border-dashed pt-4 text-sm">
              <dt>{t.checkout.subtotal}</dt>
              <dd>{formatMoney(q.price_minor, "EGP", locale)}</dd>
              <dt>{t.checkout.paidBefore}</dt>
              <dd className="text-success">−{formatMoney(q.credit_minor, "EGP", locale)}</dd>
            </dl>
          )}
          <div className="border-stroke mt-5 flex items-baseline justify-between border-t-2 border-dashed pt-4">
            <span className="font-semibold">{t.checkout.total}</span>
            <span className="font-display text-2xl font-extrabold">
              {formatMoney(q.amount_minor, "EGP", locale)}
            </span>
          </div>
          <p className="text-ink-muted mt-2 text-xs">{t.checkout.currencyNote}</p>
        </div>
      </aside>
    </div>
  );
}

export default function SeriesCheckoutPage({
  params,
}: PageProps<"/[lang]/checkout/series/[slug]">) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-[32rem] animate-pulse rounded-3xl" />}>
        <CheckoutView params={params} />
      </Suspense>
    </section>
  );
}
