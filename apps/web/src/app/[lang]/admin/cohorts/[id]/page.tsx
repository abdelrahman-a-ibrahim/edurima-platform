/**
 * Edit a cohort (#113): status and actions, lectures, messages to the students
 * (#433), instructors (#255), a copy for the next run (#447) and the details form.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CohortForm } from "@/components/admin/cohort-form";
import { CohortStatusActions } from "@/components/admin/cohort-status-actions";
import { CohortStatusBadge } from "@/components/admin/cohort-status-badge";
import { CopyCohort } from "@/components/admin/copy-cohort";
import { Instructors } from "@/components/admin/instructors";
import { Lectures } from "@/components/admin/lectures";
import { MoneyToReturn } from "@/components/admin/money-to-return";
import { EarlyPrice } from "@/components/admin/early-price";
import { GiveHomework } from "@/components/homework/give-homework";
import { WriteToGroup } from "@/components/teaching/write-to-group";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getCancellation, getCohort, listCourses } from "@/lib/admin";
import { formatNumber, interpolate } from "@/lib/format";
import { getGroupHomework } from "@/lib/homework";
import { getGroupMessages } from "@/lib/teaching";

type Params = PageProps<"/[lang]/admin/cohorts/[id]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCohorts.edit };
}

/** Everything about one cohort (request-time data). */
async function EditCohort({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const [t, result, courses, messages, homework] = await Promise.all([
    getDictionary(locale),
    getCohort(id),
    listCourses(),
    getGroupMessages(id),
    getGroupHomework(id),
  ]);
  const a = t.adminCohorts;
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok || !courses.ok) return <p className="text-ink-muted">{a.unavailable}</p>;
  const c = result.data;
  const text = {
    adminCohorts: a,
    adminFiles: t.adminFiles,
    cancelGroup: t.cancelGroup,
    errors: t.errors,
  };
  const closed = c.status === "completed" || c.status === "cancelled";

  const cancellation = c.status === "cancelled" ? await getCancellation(id) : null;

  return (
    <div className="flex flex-col gap-10">
      {/* Title, status, seats and the status moves. */}
      <header className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-display text-3xl font-extrabold">
            {locale === "ar" ? c.name_ar : c.name_en}
          </h1>
          <CohortStatusBadge status={c.status} t={t} />
        </div>
        {/* A private group has no public page, and its seats are in the agreement. */}
        {c.status !== "private" && (
          <p className="text-ink-muted text-sm">
            {interpolate(a.seats, {
              taken: formatNumber(c.seats_taken, locale),
              limit: formatNumber(c.seat_limit, locale),
            })}
            {/* A cancelled group left the catalog. */}
            {c.status !== "cancelled" && (
              <>
                {" · "}
                <Link
                  href={`/${locale}/courses/live/${c.slug}`}
                  target="_blank"
                  className="text-accent font-semibold"
                >
                  {a.viewPage}
                </Link>
              </>
            )}
          </p>
        )}
        <CohortStatusActions cohortId={c.id} status={c.status} locale={locale} t={text} />
        {/* Who completed the course (#425); a draft has no students. */}
        {c.status !== "draft" && (
          <Link
            href={`/${locale}/admin/cohorts/${c.id}/certificates`}
            className="text-accent self-start font-semibold"
          >
            {t.adminCertificates.manage}
          </Link>
        )}
      </header>

      {/* A cancelled group: what is left to do for its students (#465). */}
      {c.status === "cancelled" &&
        (cancellation ? (
          <MoneyToReturn
            cancellation={cancellation}
            groupName={locale === "ar" ? c.name_ar : c.name_en}
            locale={locale}
            t={{ adminOrders: t.adminOrders, cancelGroup: t.cancelGroup, errors: t.errors }}
          />
        ) : (
          <p className="text-ink-muted">{t.cancelGroup.unavailable}</p>
        ))}

      {/* Lectures first: they're what changes most. */}
      <section>
        <h2 className="font-display mb-4 text-xl font-bold">{a.lectures}</h2>
        <Lectures
          locale={locale}
          cohortId={c.id}
          timeZone={c.timezone}
          lectures={c.sessions}
          canDelete={c.seats_taken === 0 && c.status !== "private"}
          closed={closed}
          notifies={!closed && c.status !== "draft"}
          t={text}
        />
      </section>

      {/* Messages to all its students (#433). */}
      {c.status !== "draft" && c.status !== "cancelled" && (
        <section className="max-w-3xl">
          <h2 className="font-display mb-4 text-xl font-bold">{t.groupMessages.write}</h2>
          {messages ? (
            <WriteToGroup
              cohortId={c.id}
              initial={messages}
              locale={locale}
              timeZone={c.timezone}
              t={{ groupMessages: t.groupMessages, errors: t.errors }}
            />
          ) : (
            <p className="text-ink-muted">{t.groupMessages.unavailable}</p>
          )}
        </section>
      )}

      {/* Homework of the group (#456). */}
      {c.status !== "draft" && c.status !== "cancelled" && (
        <section className="max-w-3xl">
          <h2 className="font-display mb-4 text-xl font-bold">{t.homework.give}</h2>
          {homework ? (
            <GiveHomework
              cohortId={c.id}
              initial={homework}
              locale={locale}
              t={{ homework: t.homework, errors: t.errors }}
            />
          ) : (
            <p className="text-ink-muted">{t.homework.unavailable}</p>
          )}
        </section>
      )}

      {/* Who teaches this cohort: only they can run its live lectures. */}
      <section className="max-w-3xl">
        <h2 className="font-display mb-4 text-xl font-bold">{a.instructors}</h2>
        <Instructors cohortId={c.id} instructors={c.instructors} t={text} />
      </section>

      {/* A lower price until a moment (#485), while the group is or will be on sale. */}
      {["draft", "open", "full"].includes(c.status) && (
        <section className="max-w-3xl">
          <h2 className="font-display mb-4 text-xl font-bold">{a.earlyTitle}</h2>
          <EarlyPrice
            cohortId={c.id}
            timeZone={c.timezone}
            early={c.early}
            locale={locale}
            t={{ adminCohorts: a, errors: t.errors }}
          />
        </section>
      )}

      {/* The same course again, on other days. */}
      <section className="max-w-3xl">
        <h2 className="font-display mb-4 text-xl font-bold">{a.copy}</h2>
        <CopyCohort
          cohort={c}
          courseSlug={courses.data.find((x) => x.id === c.course_id)?.slug ?? c.slug}
          locale={locale}
          t={text}
        />
      </section>

      <section className="max-w-3xl">
        <h2 className="font-display mb-4 text-xl font-bold">{a.edit}</h2>
        <CohortForm locale={locale} courses={courses.data} cohort={c} t={text} />
      </section>
    </div>
  );
}

export default function EditCohortPage({ params }: PageProps<"/[lang]/admin/cohorts/[id]">) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <EditCohort params={params} />
    </Suspense>
  );
}
