/**
 * Checkout for a recorded course (#30): order summary next to the payment form.
 *
 * Needs a logged-in student. The price shown is for information: the server
 * sets the real one when it creates the order.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CheckoutForm } from "@/components/checkout/checkout-form";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getRecordedCourse } from "@/lib/catalog";
import { formatMoney, formatNumber, interpolate } from "@/lib/format";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/checkout/course/[slug]">["params"];

/** Private page: titled, but never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.checkout.recorded.title, robots: { index: false } };
}

/** The page body (visitor- and course-specific). */
async function CheckoutView({ params }: { params: Params }) {
  await connection();
  const { lang, slug } = await params;
  const open = isAvailable("booking") && isAvailable("recordedCourses");
  if (!isLocale(lang) || !open) notFound();
  const locale: Locale = lang;
  await requireUser(locale, `/${locale}/checkout/course/${slug}`);

  const [t, result] = await Promise.all([getDictionary(locale), getRecordedCourse(slug)]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{t.cohort.unavailableBody}</p>;
  const c = result.data;

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_380px]">
      <div>
        <h1 className="font-display text-4xl font-extrabold">{t.checkout.recorded.title}</h1>
        <div className="mt-8">
          <CheckoutForm
            locale={locale}
            item={{ course_id: c.id }}
            paymobAvailable={isAvailable("paymob")}
            t={{ checkout: t.checkout, errors: t.errors }}
          />
        </div>
      </div>

      {/* Order summary (sticky on desktop, first on phones via order). */}
      <aside className="-order-1 lg:order-none">
        <div className="border-ink bg-surface rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)] lg:sticky lg:top-24">
          <h2 className="font-display text-lg font-bold">{t.checkout.summaryTitle}</h2>
          <p className="mt-4 font-semibold">{locale === "ar" ? c.title_ar : c.title_en}</p>
          <p className="text-ink-muted mt-1 text-sm">
            {interpolate(t.recordedCourse.lessons, { n: formatNumber(c.lesson_count, locale) })} ·{" "}
            {t.checkout.watchAnytime}
          </p>
          <div className="border-stroke mt-5 flex items-baseline justify-between border-t-2 border-dashed pt-4">
            <span className="font-semibold">{t.checkout.total}</span>
            <span className="font-display text-2xl font-extrabold">
              {formatMoney(c.price_egp_minor, "EGP", locale)}
            </span>
          </div>
          <p className="text-ink-muted mt-2 text-xs">{t.checkout.currencyNote}</p>
        </div>
      </aside>
    </div>
  );
}

export default function CourseCheckoutPage({
  params,
}: PageProps<"/[lang]/checkout/course/[slug]">) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-[32rem] animate-pulse rounded-3xl" />}>
        <CheckoutView params={params} />
      </Suspense>
    </section>
  );
}
