/**
 * Checkout for a recorded course (#30): order summary next to the payment form.
 *
 * Needs a logged-in student. The price shown is for information: the server
 * sets the real one when it creates the order. A course for ages 9 to 17 first
 * asks who the student is (#403), and doesn't wait for the adults' recorded
 * courses to launch.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CheckoutForm } from "@/components/checkout/checkout-form";
import { StudentStep } from "@/components/checkout/student-step";
import { Alert } from "@/components/forms/alert";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getRecordedCourse, getYoungCourse, type Loaded } from "@/lib/catalog";
import { chosenStudent } from "@/lib/checkout-students";
import { getCheckoutStudents } from "@/lib/checkout-students-server";
import { cairoToday } from "@/lib/family";
import { formatMoney, formatNumber, interpolate } from "@/lib/format";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/checkout/course/[slug]">;
type Params = Props["params"];

/** What this page shows of a course, whichever section sells it. */
type Course = {
  id: string;
  title_en: string;
  title_ar: string;
  lessons: number;
  price_egp_minor: number;
};

/** The course from Edurima NextGen, or from the adults' catalog once that is open. */
async function getCourse(slug: string): Promise<Loaded<Course>> {
  const young = await getYoungCourse(slug);
  if (young.ok) {
    const c = young.data;
    if (c.kind !== "recorded" || !c.available) return { ok: false, reason: "missing" };
    return {
      ok: true,
      data: { ...c, lessons: c.lessons?.length ?? 0, price_egp_minor: c.price.egp_minor },
    };
  }
  if (young.reason !== "missing" || !isAvailable("recordedCourses")) return young;
  const adults = await getRecordedCourse(slug);
  if (!adults.ok) return adults;
  return { ok: true, data: { ...adults.data, lessons: adults.data.lesson_count } };
}

/** Private page: titled, but never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.checkout.recorded.title, robots: { index: false } };
}

/** The page body (visitor- and course-specific). */
async function CheckoutView({ params, searchParams }: Pick<Props, "params" | "searchParams">) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang) || !isAvailable("booking")) notFound();
  const locale: Locale = lang;
  const { student: wanted } = await searchParams;
  const back = `/${locale}/checkout/course/${slug}`;
  await requireUser(
    locale,
    typeof wanted === "string" ? `${back}?student=${encodeURIComponent(wanted)}` : back,
  );

  const [t, result] = await Promise.all([getDictionary(locale), getCourse(slug)]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{t.cohort.unavailableBody}</p>;
  const c = result.data;
  const options = await getCheckoutStudents({ course_id: c.id });
  const chosen = options?.young ? chosenStudent(options, wanted) : null;

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_380px]">
      <div>
        <h1 className="font-display text-4xl font-extrabold">{t.checkout.recorded.title}</h1>
        <div className="mt-8 flex flex-col gap-8">
          {options?.young && (
            <StudentStep
              locale={locale}
              path={back}
              item={{ course_id: c.id }}
              options={options}
              chosen={chosen}
              today={cairoToday()}
              t={t}
            />
          )}
          {/* A child's account is for the young section only. */}
          {!options?.young && options?.me.problem === "adult_course" ? (
            <Alert tone="error">{t.errors.not_eligible_adult_course}</Alert>
          ) : options?.young && !chosen ? null : (
            <CheckoutForm
              // Another student is another order: start the form again.
              key={chosen?.id}
              locale={locale}
              item={{
                course_id: c.id,
                seen_minor: c.price_egp_minor,
                ...(chosen && { student_id: chosen.id }),
              }}
              paymobAvailable={isAvailable("paymob")}
              t={{ checkout: t.checkout, errors: t.errors }}
            />
          )}
        </div>
      </div>

      {/* Order summary (sticky on desktop, first on phones via order). */}
      <aside className="-order-1 lg:order-none">
        <div className="border-ink bg-surface rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)] lg:sticky lg:top-24">
          <h2 className="font-display text-lg font-bold">{t.checkout.summaryTitle}</h2>
          <p className="mt-4 font-semibold">{locale === "ar" ? c.title_ar : c.title_en}</p>
          <p className="text-ink-muted mt-1 text-sm">
            {interpolate(t.recordedCourse.lessons, { n: formatNumber(c.lessons, locale) })} ·{" "}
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

export default function CourseCheckoutPage({ params, searchParams }: Props) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-[32rem] animate-pulse rounded-3xl" />}>
        <CheckoutView params={params} searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
