/**
 * Checkout for one cohort (#104): order summary next to the payment form.
 *
 * Needs a logged-in student (logged-out visitors go to login and come back).
 * Everything depends on the visitor and the slug, so it renders inside
 * <Suspense>. The price shown is for information: the server sets the real
 * price when it creates the order. A full cohort can still be booked by the
 * student a waitlist seat is held for (#130). A course for ages 9 to 17 first
 * asks who the student is (#374).
 */
import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { GroupPrice } from "@/components/catalog/group-price";
import { CheckoutForm } from "@/components/checkout/checkout-form";
import { StudentStep } from "@/components/checkout/student-step";
import { Alert } from "@/components/forms/alert";
import { ButtonLink } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { bookingState } from "@/lib/booking";
import { getCohort } from "@/lib/catalog";
import { chosenStudent } from "@/lib/checkout-students";
import { getCheckoutStudents } from "@/lib/checkout-students-server";
import { cairoToday } from "@/lib/family";
import { formatDate, formatDateTime, formatNumber, interpolate } from "@/lib/format";
import { requireUser } from "@/lib/session";
import { getWaitlistPlace } from "@/lib/waitlist";

type Props = PageProps<"/[lang]/checkout/[slug]">;
type Params = Props["params"];

/** Private page: titled, but never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.checkout.title, robots: { index: false } };
}

/** The page body (visitor- and cohort-specific). */
async function CheckoutView({ params, searchParams }: Pick<Props, "params" | "searchParams">) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;

  // Booking switched off: send people back to the cohort page.
  if (!isAvailable("booking")) redirect(`/${locale}/courses/live/${slug}`);
  const { student: wanted } = await searchParams;
  const back = `/${locale}/checkout/${slug}`;
  await requireUser(
    locale,
    typeof wanted === "string" ? `${back}?student=${encodeURIComponent(wanted)}` : back,
  );

  const [t, result] = await Promise.all([getDictionary(locale), getCohort(slug)]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h1 className="font-display text-xl font-bold">{t.cohort.unavailableTitle}</h1>
        <p className="text-ink-muted mt-2">{t.cohort.unavailableBody}</p>
      </div>
    );
  }

  const c = result.data;
  const ar = locale === "ar";

  // A full group can still be booked by the student whose waitlist seat is held.
  const state = bookingState(c);
  const options = await getCheckoutStudents({ cohort_id: c.id });
  const chosen = options?.young ? chosenStudent(options, wanted) : null;
  const place = state === "full" ? await getWaitlistPlace(c.id, chosen?.id) : null;
  const heldUntil = place?.status === "offered" ? place.offer_expires_at : null;

  // Full (without a held seat), running or closed groups can't be booked.
  if (state !== "open" && !heldUntil) {
    return (
      <div className="border-ink bg-surface mx-auto max-w-xl rounded-3xl border-2 p-8 text-center">
        <h1 className="font-display text-2xl font-bold">{t.checkout.notOpenTitle}</h1>
        <p className="text-ink-muted mt-2">{t.checkout.notOpenBody}</p>
        <ButtonLink href={`/${locale}/courses`} variant="secondary" className="mt-6">
          {t.cohort.backToCourses}
        </ButtonLink>
      </div>
    );
  }

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_380px]">
      {/* Form column. */}
      <div>
        <h1 className="font-display text-4xl font-extrabold">{t.checkout.title}</h1>
        {/* Waitlist seat held for this student: say until when. */}
        {heldUntil && (
          <p
            className="border-teal bg-teal/10 mt-4 rounded-2xl border-2 px-4 py-3 text-sm font-semibold"
            role="status"
          >
            {interpolate(t.checkout.heldNote, {
              time: formatDateTime(heldUntil, locale, c.timezone),
            })}
          </p>
        )}
        <div className="mt-8 flex flex-col gap-8">
          {options?.young && (
            <StudentStep
              locale={locale}
              path={back}
              item={{ cohort_id: c.id }}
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
                cohort_id: c.id,
                seen_minor: c.price.egp_minor,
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
          <dl className="mt-4 flex flex-col gap-3 text-sm">
            <div>
              <dt className="text-ink-muted">{t.checkout.course}</dt>
              <dd className="font-semibold">{ar ? c.course_title_ar : c.course_title_en}</dd>
            </div>
            <div>
              <dt className="text-ink-muted">{t.checkout.group}</dt>
              <dd className="font-semibold">{ar ? c.name_ar : c.name_en}</dd>
            </div>
            <div>
              <dt className="text-ink-muted">{t.checkout.starts}</dt>
              <dd className="font-semibold">{formatDate(c.starts_on, locale, c.timezone)}</dd>
            </div>
            <div>
              <dt className="text-ink-muted">{t.checkout.lectures}</dt>
              <dd className="font-semibold">{formatNumber(c.sessions.length, locale)}</dd>
            </div>
          </dl>
          <div className="border-stroke mt-5 flex items-baseline justify-between gap-3 border-t-2 border-dashed pt-4">
            <span className="font-semibold">{t.checkout.total}</span>
            <GroupPrice of={c} timeZone={c.timezone} locale={locale} t={t.cohort} />
          </div>
          <p className="text-ink-muted mt-2 text-xs">{t.checkout.currencyNote}</p>
        </div>
      </aside>
    </div>
  );
}

export default function CheckoutPage({ params, searchParams }: Props) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-[32rem] animate-pulse rounded-3xl" />}>
        <CheckoutView params={params} searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
